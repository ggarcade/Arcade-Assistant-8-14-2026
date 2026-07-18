// Arcade Assistant shared Edge Function utilities.
import { SupabaseClient } from "jsr:@supabase/supabase-js@2";
import { authenticateDevice, corsHeaders, getServiceClient } from "./auth.ts";

export type ProviderName = "gemini" | "anthropic" | "openai" | "grok";

export interface PanelConfig {
  id: string;
  cabinet_id: string | null;
  panel: string;
  provider: ProviderName;
  model: string;
  enabled: boolean;
  max_tokens: number | null;
  temperature: number | null;
  fallback_provider: ProviderName | null;
  fallback_model: string | null;
  grounding: boolean;
  version: number;
}

export interface UnifiedRequest {
  panel: string;
  cabinet_id: string;
  messages: Array<{ role: string; content: unknown }>;
  system?: string;
  max_tokens?: number;
  temperature?: number;
  tools?: unknown[];
  grounding?: boolean;
}

export interface AIUsageRow {
  cabinet_id: string;
  panel: string;
  provider: ProviderName;
  model: string;
  tokens_in: number;
  tokens_out: number;
  latency_ms: number;
  created_at?: string;
}

export { corsHeaders };

export function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { ...corsHeaders, "Content-Type": "application/json" },
  });
}

export function errorResponse(
  message: string,
  status: number,
  code?: string,
  detail?: unknown,
): Response {
  const body: Record<string, unknown> = { error: message };
  if (code) body.code = code;
  if (detail !== undefined) body.detail = detail;
  return jsonResponse(body, status);
}

interface CacheEntry {
  config: PanelConfig | null;
  expiresAt: number;
}

const CACHE_TTL_MS = 30_000;
const cache = new Map<string, CacheEntry>();

function cacheKey(panel: string, cabinetId: string | null): string {
  return `${panel}:${cabinetId ?? "default"}`;
}

function cacheGet(panel: string, cabinetId: string | null): PanelConfig | null | undefined {
  const key = cacheKey(panel, cabinetId);
  const entry = cache.get(key);
  if (!entry) return undefined;
  if (Date.now() > entry.expiresAt) {
    cache.delete(key);
    return undefined;
  }
  return entry.config;
}

function cacheSet(panel: string, cabinetId: string | null, config: PanelConfig | null): void {
  cache.set(cacheKey(panel, cabinetId), {
    config,
    expiresAt: Date.now() + CACHE_TTL_MS,
  });
}

export async function resolvePanelConfig(
  panel: string,
  cabinetId: string,
  client: SupabaseClient = getServiceClient(),
): Promise<PanelConfig | null> {
  const cachedOverride = cacheGet(panel, cabinetId);
  if (cachedOverride !== undefined && cachedOverride) return cachedOverride;

  if (cachedOverride === undefined) {
    const { data, error } = await client
      .from("panel_config")
      .select("*")
      .eq("panel", panel)
      .eq("cabinet_id", cabinetId)
      .maybeSingle();
    if (error) throw new Error(`panel_config override query failed: ${error.message}`);
    if (data) {
      cacheSet(panel, cabinetId, data as PanelConfig);
      return data as PanelConfig;
    }
    cacheSet(panel, cabinetId, null);
  }

  const cachedDefault = cacheGet(panel, null);
  if (cachedDefault !== undefined) return cachedDefault;

  const { data, error } = await client
    .from("panel_config")
    .select("*")
    .eq("panel", panel)
    .is("cabinet_id", null)
    .maybeSingle();
  if (error) throw new Error(`panel_config default query failed: ${error.message}`);
  const result = (data as PanelConfig | null) ?? null;
  cacheSet(panel, null, result);
  return result;
}

export async function writeAIUsage(row: AIUsageRow): Promise<void> {
  try {
    const { error } = await getServiceClient().from("ai_usage").insert({
      cabinet_id: row.cabinet_id,
      panel: row.panel,
      provider: row.provider,
      model: row.model,
      tokens_in: row.tokens_in,
      tokens_out: row.tokens_out,
      latency_ms: row.latency_ms,
    });
    if (error) console.error("[ai_usage] write failed");
  } catch {
    console.error("[ai_usage] write exception");
  }
}

export async function validateAndResolveRequest(
  req: Request,
  expectedProvider: ProviderName,
): Promise<
  | { ok: true; body: UnifiedRequest; config: PanelConfig }
  | { ok: false; response: Response }
> {
  const auth = await authenticateDevice(req);
  if (!auth.authenticated) {
    return {
      ok: false,
      response: errorResponse(auth.error || "Unauthorized", 401, "UNAUTHORIZED"),
    };
  }
  if (!auth.scopes.includes("ai")) {
    return { ok: false, response: errorResponse("Credential scope denied", 403, "SCOPE_DENIED") };
  }

  let body: UnifiedRequest;
  try {
    body = await req.json();
  } catch {
    return { ok: false, response: errorResponse("Invalid JSON body", 400) };
  }

  if (!body?.panel || typeof body.panel !== "string") {
    return { ok: false, response: errorResponse("Missing required field: panel", 400) };
  }
  if (!body?.cabinet_id || typeof body.cabinet_id !== "string") {
    return { ok: false, response: errorResponse("Missing required field: cabinet_id", 400) };
  }
  if (body.cabinet_id !== auth.deviceId) {
    return { ok: false, response: errorResponse("Cabinet identity mismatch", 403, "DEVICE_MISMATCH") };
  }
  if (!Array.isArray(body.messages) || body.messages.length === 0) {
    return {
      ok: false,
      response: errorResponse("Missing required field: messages (array)", 400),
    };
  }

  let config: PanelConfig | null;
  try {
    config = await resolvePanelConfig(body.panel, body.cabinet_id);
  } catch (error) {
    return {
      ok: false,
      response: errorResponse(
        "panel_config resolution failed",
        500,
        "RESOLUTION_ERROR",
        error instanceof Error ? error.message : String(error),
      ),
    };
  }

  if (!config) {
    return {
      ok: false,
      response: errorResponse(
        `No panel_config found for panel='${body.panel}'`,
        404,
        "PANEL_CONFIG_NOT_FOUND",
      ),
    };
  }
  if (!config.enabled) {
    return {
      ok: false,
      response: jsonResponse({
        id: `${config.provider}-disabled-${Date.now()}`,
        type: "message",
        role: "assistant",
        provider: config.provider,
        model: config.model,
        content: [{
          type: "text",
          text: `This panel (${body.panel}) is currently disabled by the operator.`,
        }],
        stop_reason: "end_turn",
        stop_sequence: null,
        usage: { input_tokens: 0, output_tokens: 0 },
        disabled: true,
      }),
    };
  }
  if (config.provider !== expectedProvider) {
    return {
      ok: false,
      response: errorResponse(
        `Panel '${body.panel}' is configured for '${config.provider}', not '${expectedProvider}'`,
        400,
        "PROVIDER_MISMATCH",
      ),
    };
  }
  return { ok: true, body, config };
}
