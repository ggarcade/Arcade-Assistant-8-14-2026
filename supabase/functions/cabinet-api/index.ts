import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import {
  authenticateDevice,
  corsHeaders,
  getServiceClient,
} from "../_shared/auth.ts";
import { resolvePanelConfig } from "../_shared/panel_config.ts";

type JsonRecord = Record<string, unknown>;

function jsonResponse(status: number, body: JsonRecord): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...corsHeaders, "Content-Type": "application/json" },
  });
}

function finiteNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function boundedText(value: unknown, maxLength: number): string | null {
  if (typeof value !== "string") return null;
  const clean = value.replaceAll("\u0000", "").trim();
  return clean ? clean.slice(0, maxLength) : null;
}

function boundedObject(value: unknown): JsonRecord {
  if (!value || typeof value !== "object" || Array.isArray(value)) return {};
  const serialized = JSON.stringify(value);
  if (serialized.length > 16_384) return { truncated: true };
  return value as JsonRecord;
}

function isUuid(value: string): boolean {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(value);
}

async function stableGameId(value: string): Promise<string> {
  if (isUuid(value)) return value.toLowerCase();

  const namespace = new Uint8Array([
    0x6b, 0xa7, 0xb8, 0x10, 0x9d, 0xad, 0x11, 0xd1,
    0x80, 0xb4, 0x00, 0xc0, 0x4f, 0xd4, 0x30, 0xc8,
  ]);
  const name = new TextEncoder().encode(value.trim().toLowerCase());
  const input = new Uint8Array(namespace.length + name.length);
  input.set(namespace);
  input.set(name, namespace.length);
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-1", input)).slice(0, 16);
  digest[6] = (digest[6] & 0x0f) | 0x50;
  digest[8] = (digest[8] & 0x3f) | 0x80;
  const hex = Array.from(digest).map((byte) => byte.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

async function panelConfig(deviceId: string, body: JsonRecord): Promise<Response> {
  const panel = boundedText(body.panel, 64);
  if (!panel) return jsonResponse(400, { error: "panel is required", code: "INVALID_REQUEST" });

  const config = await resolvePanelConfig(panel, deviceId);
  if (!config) {
    return jsonResponse(404, { error: "Panel configuration not found", code: "NOT_FOUND" });
  }
  return jsonResponse(200, { config });
}

async function cabinetStatus(deviceId: string): Promise<Response> {
  const { data, error } = await getServiceClient()
    .from("cabinet")
    .select("id, cabinet_id, name, status, last_seen_at, version_arcade_assistant")
    .eq("id", deviceId)
    .maybeSingle();
  if (error) return jsonResponse(503, { error: "Cabinet status lookup failed", code: "READ_FAILED" });
  if (!data) return jsonResponse(404, { error: "Cabinet not found", code: "NOT_FOUND" });
  return jsonResponse(200, { cabinet: data });
}

async function heartbeat(deviceId: string, body: JsonRecord): Promise<Response> {
  const client = getServiceClient();
  const now = new Date().toISOString();
  const payload = boundedObject(body.payload);
  const row = {
    cabinet_id: deviceId,
    observed_at: now,
    status: boundedText(body.status, 32) || "online",
    payload,
    cpu_usage: finiteNumber(body.cpu_usage),
    memory_usage: finiteNumber(body.memory_usage),
    disk_usage: finiteNumber(body.disk_usage),
    current_game: boundedText(body.current_game, 256),
    players_active: finiteNumber(body.players_active),
    uptime_hours: finiteNumber(body.uptime_hours),
    version: boundedText(body.version, 64),
    ip_address: boundedText(body.ip_address, 64),
    detected_conflict: body.detected_conflict === true,
  };

  const { error: heartbeatError } = await client.from("cabinet_heartbeat").insert(row);
  if (heartbeatError) {
    console.error("[cabinet-api] heartbeat insert failed");
    return jsonResponse(503, { error: "Heartbeat write failed", code: "WRITE_FAILED" });
  }

  const cabinetPatch: JsonRecord = {
    status: row.status,
    last_seen_at: now,
    last_seen: now,
  };
  const hostname = boundedText(body.hostname, 255);
  if (hostname) cabinetPatch.hostname = hostname;
  const version = boundedText(body.version, 64);
  if (version) cabinetPatch.version_arcade_assistant = version;

  const { error: cabinetError } = await client
    .from("cabinet")
    .update(cabinetPatch)
    .eq("id", deviceId);
  if (cabinetError) console.error("[cabinet-api] cabinet last-seen update failed");

  return jsonResponse(201, { accepted: true, observed_at: now });
}

async function telemetry(deviceId: string, body: JsonRecord): Promise<Response> {
  const message = boundedText(body.message, 2_048);
  if (!message) {
    return jsonResponse(400, { error: "message is required", code: "INVALID_REQUEST" });
  }

  const row = {
    cabinet_id: deviceId,
    occurred_at: new Date().toISOString(),
    level: boundedText(body.level, 16) || "INFO",
    message,
    panel: boundedText(body.panel, 64),
    payload: boundedObject(body.payload),
  };
  const { error } = await getServiceClient().from("cabinet_telemetry").insert(row);
  if (error) {
    console.error("[cabinet-api] telemetry insert failed");
    return jsonResponse(503, { error: "Telemetry write failed", code: "WRITE_FAILED" });
  }
  return jsonResponse(201, { accepted: true, occurred_at: row.occurred_at });
}

async function scoreInsert(deviceId: string, body: JsonRecord): Promise<Response> {
  const rawGameId = boundedText(body.game_id, 256);
  const player = boundedText(body.player, 64);
  const score = finiteNumber(body.score);
  if (!rawGameId || !player || score === null || !Number.isInteger(score) || score < 0) {
    return jsonResponse(400, { error: "game_id, player, and a non-negative integer score are required", code: "INVALID_REQUEST" });
  }

  const gameId = await stableGameId(rawGameId);
  const client = getServiceClient();
  const fiveMinutesAgo = new Date(Date.now() - 5 * 60_000).toISOString();
  const { data: duplicates, error: duplicateError } = await client
    .from("cabinet_game_score")
    .select("id, achieved_at")
    .eq("cabinet_id", deviceId)
    .eq("game_id", gameId)
    .eq("player", player)
    .eq("score", score)
    .gte("achieved_at", fiveMinutesAgo)
    .limit(1);
  if (duplicateError) {
    console.error("[cabinet-api] score duplicate lookup failed");
    return jsonResponse(503, { error: "Score deduplication failed", code: "READ_FAILED" });
  }
  if (duplicates && duplicates.length > 0) {
    return jsonResponse(200, { accepted: true, duplicate: true, score_id: duplicates[0].id });
  }

  const row = {
    cabinet_id: deviceId,
    game_id: gameId,
    player,
    score,
    achieved_at: new Date().toISOString(),
    game_title: boundedText(body.game_title, 256) || rawGameId,
    source: boundedText(body.source, 64) || "cabinet",
  };
  const { data, error } = await client
    .from("cabinet_game_score")
    .insert(row)
    .select("id, achieved_at")
    .single();
  if (error || !data) {
    console.error("[cabinet-api] score insert failed");
    return jsonResponse(503, { error: "Score write failed", code: "WRITE_FAILED" });
  }
  return jsonResponse(201, { accepted: true, duplicate: false, score_id: data.id, achieved_at: data.achieved_at });
}

async function scoreTop(deviceId: string, body: JsonRecord): Promise<Response> {
  let query = getServiceClient()
    .from("cabinet_game_score")
    .select("id, game_id, player, score, achieved_at, game_title, source")
    .eq("cabinet_id", deviceId)
    .order("score", { ascending: false })
    .limit(1);
  const rawGameId = boundedText(body.game_id, 256);
  if (rawGameId) query = query.eq("game_id", await stableGameId(rawGameId));

  const { data, error } = await query.maybeSingle();
  if (error) return jsonResponse(503, { error: "Score lookup failed", code: "READ_FAILED" });
  return jsonResponse(200, { score: data || null });
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: corsHeaders });
  if (req.method !== "POST") {
    return jsonResponse(405, { error: "Method not allowed", code: "METHOD_NOT_ALLOWED" });
  }

  const auth = await authenticateDevice(req);
  if (!auth.authenticated || !auth.deviceId) {
    return jsonResponse(401, { error: auth.error || "Unauthorized", code: "UNAUTHORIZED" });
  }

  let body: JsonRecord;
  try {
    body = await req.json();
  } catch {
    return jsonResponse(400, { error: "Invalid JSON body", code: "INVALID_REQUEST" });
  }

  const action = boundedText(body.action, 32);
  const requiredScope = action === "panel_config"
    ? "ai"
    : action === "status"
    ? "heartbeat"
    : action === "score_insert" || action === "score_top"
    ? "scores"
    : action;
  if (!requiredScope || !auth.scopes.includes(requiredScope)) {
    return jsonResponse(403, { error: "Credential scope denied", code: "SCOPE_DENIED" });
  }

  try {
    if (action === "panel_config") return await panelConfig(auth.deviceId, body);
    if (action === "status") return await cabinetStatus(auth.deviceId);
    if (action === "heartbeat") return await heartbeat(auth.deviceId, body);
    if (action === "telemetry") return await telemetry(auth.deviceId, body);
    if (action === "score_insert") return await scoreInsert(auth.deviceId, body);
    if (action === "score_top") return await scoreTop(auth.deviceId, body);
    return jsonResponse(400, { error: "Unknown action", code: "INVALID_ACTION" });
  } catch {
    console.error("[cabinet-api] unhandled request failure");
    return jsonResponse(500, { error: "Cabinet API failed", code: "INTERNAL_ERROR" });
  }
});
