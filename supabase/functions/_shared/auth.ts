import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient, SupabaseClient } from "jsr:@supabase/supabase-js@2";

export type DeviceAuth = {
  authenticated: boolean;
  deviceId: string | null;
  scopes: string[];
  error: string | null;
};

type RateBucket = { windowStart: number; count: number };

const DEFAULT_ALLOWED_ORIGIN = "http://127.0.0.1:8787";
const DEFAULT_RATE_WINDOW_MS = 60_000;
const DEFAULT_RATE_LIMIT = 120;
const rateBuckets = new Map<string, RateBucket>();
let serviceClient: SupabaseClient | null = null;

function envValue(name: string): string {
  return (Deno.env.get(name) || "").trim();
}

function configured(value: string): boolean {
  return value !== "" && value.toLowerCase() !== "placeholder-boot-only";
}

function parsePositiveInt(value: string, fallback: number): number {
  const parsed = Number.parseInt(value, 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

function serviceKey(): string {
  const modern = envValue("SUPABASE_SECRET_KEYS");
  if (modern) {
    try {
      const keys = JSON.parse(modern) as Record<string, string>;
      const first = Object.values(keys).find(configured);
      if (first) return first;
    } catch {
      console.error("[edge-auth] SUPABASE_SECRET_KEYS is invalid JSON");
    }
  }
  return envValue("SUPABASE_SERVICE_ROLE_KEY");
}

function publishableKeys(): string[] {
  const values: string[] = [];
  const modern = envValue("SUPABASE_PUBLISHABLE_KEYS");
  if (modern) {
    try {
      values.push(...Object.values(JSON.parse(modern) as Record<string, string>));
    } catch {
      console.error("[edge-auth] SUPABASE_PUBLISHABLE_KEYS is invalid JSON");
    }
  }
  values.push(envValue("SUPABASE_ANON_KEY"));
  return values.filter(configured);
}

function publishableKeyAccepted(value: string): boolean {
  // The Supabase gateway validates apikey before invoking this function.
  // Modern publishable keys are intentionally opaque and safe to distribute.
  return value.startsWith("sb_publishable_") || publishableKeys().includes(value);
}

export function getServiceClient(): SupabaseClient {
  if (serviceClient) return serviceClient;
  const url = envValue("SUPABASE_URL");
  const key = serviceKey();
  if (!url || !key) throw new Error("Edge Function service client is not configured");
  serviceClient = createClient(url, key, {
    auth: { persistSession: false, autoRefreshToken: false },
  });
  return serviceClient;
}

async function sha256(value: string): Promise<string> {
  const bytes = new TextEncoder().encode(value);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest))
    .map((byte) => byte.toString(16).padStart(2, "0"))
    .join("");
}

function jsonResponse(status: number, body: Record<string, unknown>): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...corsHeaders, "Content-Type": "application/json" },
  });
}

function checkRateLimit(key: string): Response | null {
  const limit = parsePositiveInt(envValue("AA_EDGE_RATE_LIMIT_PER_MINUTE"), DEFAULT_RATE_LIMIT);
  const windowMs = parsePositiveInt(envValue("AA_EDGE_RATE_WINDOW_MS"), DEFAULT_RATE_WINDOW_MS);
  const now = Date.now();
  const current = rateBuckets.get(key);
  if (!current || now - current.windowStart >= windowMs) {
    rateBuckets.set(key, { windowStart: now, count: 1 });
    return null;
  }
  current.count += 1;
  if (current.count <= limit) return null;
  return new Response(JSON.stringify({ error: "Rate limit exceeded", code: "RATE_LIMITED" }), {
    status: 429,
    headers: {
      ...corsHeaders,
      "Content-Type": "application/json",
      "Retry-After": String(Math.ceil((windowMs - (now - current.windowStart)) / 1000)),
    },
  });
}

export const corsHeaders = {
  "Access-Control-Allow-Origin": envValue("AA_EDGE_ALLOWED_ORIGIN") || DEFAULT_ALLOWED_ORIGIN,
  "Access-Control-Allow-Headers":
    "authorization, x-client-info, apikey, content-type, x-scope, x-device-id, x-device-token",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
  "Vary": "Origin",
};

export async function authenticateDevice(req: Request): Promise<DeviceAuth> {
  const apiKey = (req.headers.get("apikey") || "").trim();
  const deviceId = (req.headers.get("x-device-id") || "").trim();
  const deviceToken = (req.headers.get("x-device-token") || "").trim();

  if (!publishableKeyAccepted(apiKey)) {
    return { authenticated: false, deviceId: null, scopes: [], error: "Invalid publishable key" };
  }
  if (!deviceId || !deviceToken) {
    return { authenticated: false, deviceId: null, scopes: [], error: "Device ID and token are required" };
  }

  const tokenHash = await sha256(deviceToken);
  const { data, error } = await getServiceClient()
    .from("cabinet_credentials")
    .select("cabinet_id, scopes, expires_at, revoked_at")
    .eq("cabinet_id", deviceId)
    .eq("token_hash", tokenHash)
    .maybeSingle();

  if (error || !data) {
    return { authenticated: false, deviceId: null, scopes: [], error: "Invalid cabinet credential" };
  }
  if (data.revoked_at || (data.expires_at && Date.parse(data.expires_at) <= Date.now())) {
    return { authenticated: false, deviceId: null, scopes: [], error: "Cabinet credential is inactive" };
  }

  const usedAt = new Date().toISOString();
  const { error: updateError } = await getServiceClient()
    .from("cabinet_credentials")
    .update({ last_used_at: usedAt, updated_at: usedAt })
    .eq("cabinet_id", deviceId)
    .eq("token_hash", tokenHash);
  if (updateError) console.error("[edge-auth] credential usage update failed");

  return {
    authenticated: true,
    deviceId,
    scopes: Array.isArray(data.scopes) ? data.scopes : [],
    error: null,
  };
}

export async function authenticateRequest(req: Request, requiredScope?: string): Promise<Response | null> {
  let auth: DeviceAuth;
  try {
    auth = await authenticateDevice(req);
  } catch {
    return jsonResponse(503, { error: "Edge proxy auth is unavailable", code: "AUTH_UNAVAILABLE" });
  }
  if (!auth.authenticated) {
    return jsonResponse(401, { error: auth.error || "Unauthorized", code: "UNAUTHORIZED" });
  }
  if (requiredScope && !auth.scopes.includes(requiredScope)) {
    return jsonResponse(403, { error: "Credential scope denied", code: "SCOPE_DENIED" });
  }
  return checkRateLimit(auth.deviceId || "unknown");
}
