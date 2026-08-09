// Arcade Assistant — Cabinet Commands Edge Function
//
// Scoped-token command surface for the Fleet Command Agent. A cabinet polls its
// own pending command_queue rows and reports status/result using ONLY its scoped
// device token (x-device-id + x-device-token + publishable apikey) — the exact
// auth model heartbeats use. The service-role client is created and used ONLY
// inside this function (see _shared/auth.ts::getServiceClient); it never leaves
// the cloud. This is a SIBLING to cabinet-api so the live heartbeat path is
// untouched.
//
// Actions (POST body { "action": ... }):
//   "poll"   -> returns this cabinet's pending commands and marks them "sent"
//               (acknowledged) so they are not redelivered next cycle.
//   "report" -> { command_id, status, result? } updates one of THIS cabinet's
//               commands. status must be in_progress | completed | failed.
import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import {
  authenticateDevice,
  corsHeaders,
  getServiceClient,
} from "../_shared/auth.ts";

type JsonRecord = Record<string, unknown>;

const NULL_BYTE = String.fromCharCode(0);

function jsonResponse(status: number, body: JsonRecord): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...corsHeaders, "Content-Type": "application/json" },
  });
}

function boundedText(value: unknown, maxLength: number): string | null {
  if (typeof value !== "string") return null;
  const clean = value.split(NULL_BYTE).join("").trim();
  return clean ? clean.slice(0, maxLength) : null;
}

function boundedObject(value: unknown): JsonRecord {
  if (!value || typeof value !== "object" || Array.isArray(value)) return {};
  const serialized = JSON.stringify(value);
  if (serialized.length > 16_384) return { truncated: true };
  return value as JsonRecord;
}

const REPORTABLE_STATUSES = new Set(["in_progress", "completed", "failed"]);
const TERMINAL_STATUSES = new Set(["completed", "failed"]);

const COMMAND_COLUMNS =
  "id, cabinet_id, command_type, payload, status, created_at, acknowledged_at, completed_at, result, created_by";

async function pollCommands(deviceId: string): Promise<Response> {
  const client = getServiceClient();
  const { data, error } = await client
    .from("command_queue")
    .select(COMMAND_COLUMNS)
    .eq("cabinet_id", deviceId)
    .eq("status", "pending")
    .order("created_at", { ascending: true })
    .limit(20);
  if (error) {
    console.error("[cabinet-commands] poll read failed");
    return jsonResponse(503, { error: "Command poll failed", code: "READ_FAILED" });
  }

  const commands = data || [];
  if (commands.length > 0) {
    const now = new Date().toISOString();
    const ids = commands.map((row) => (row as JsonRecord).id);
    // Only flip rows that are still pending, so a concurrent poll cannot double-deliver.
    const { error: ackError } = await client
      .from("command_queue")
      .update({ status: "sent", acknowledged_at: now })
      .in("id", ids)
      .eq("status", "pending");
    if (ackError) console.error("[cabinet-commands] ack update failed");
  }

  return jsonResponse(200, { commands });
}

async function reportCommand(deviceId: string, body: JsonRecord): Promise<Response> {
  const commandId = boundedText(body.command_id, 64);
  const status = boundedText(body.status, 32);
  if (!commandId || !status || !REPORTABLE_STATUSES.has(status)) {
    return jsonResponse(400, {
      error: "command_id and a valid status (in_progress|completed|failed) are required",
      code: "INVALID_REQUEST",
    });
  }

  const patch: JsonRecord = { status };
  if (body.result !== undefined) patch.result = boundedObject(body.result);
  if (TERMINAL_STATUSES.has(status)) patch.completed_at = new Date().toISOString();

  // The cabinet_id filter is the authorization boundary: a device may only
  // report on its OWN commands, even though the token is already validated.
  const { data, error } = await getServiceClient()
    .from("command_queue")
    .update(patch)
    .eq("id", commandId)
    .eq("cabinet_id", deviceId)
    .select("id")
    .maybeSingle();
  if (error) {
    console.error("[cabinet-commands] report write failed");
    return jsonResponse(503, { error: "Command update failed", code: "WRITE_FAILED" });
  }
  if (!data) {
    return jsonResponse(404, { error: "Command not found for this cabinet", code: "NOT_FOUND" });
  }
  return jsonResponse(200, { ok: true, id: (data as JsonRecord).id });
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
  // Fleet command access rides the same scope heartbeats use — every enrolled
  // cabinet already carries it, so no credential re-issue is required.
  if (!auth.scopes.includes("heartbeat")) {
    return jsonResponse(403, { error: "Credential scope denied", code: "SCOPE_DENIED" });
  }

  let body: JsonRecord;
  try {
    body = await req.json();
  } catch {
    return jsonResponse(400, { error: "Invalid JSON body", code: "INVALID_REQUEST" });
  }

  const action = boundedText(body.action, 32);
  try {
    if (action === "poll") return await pollCommands(auth.deviceId);
    if (action === "report") return await reportCommand(auth.deviceId, body);
    return jsonResponse(400, { error: "Unknown action", code: "INVALID_ACTION" });
  } catch {
    console.error("[cabinet-commands] unhandled request failure");
    return jsonResponse(500, { error: "Cabinet commands failed", code: "INTERNAL_ERROR" });
  }
});
