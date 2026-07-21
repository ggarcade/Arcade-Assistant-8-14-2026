// Arcade Assistant — Shared Edge Function Auth Guard
// Validates caller identity via Supabase JWT or hashed, revocable cabinet credentials
// Used by all AI proxy and sign_url edge functions
import { createClient } from "npm:@supabase/supabase-js@2";

export interface AuthResult {
  authenticated: boolean;
  deviceId: string | null;
  userId: string | null;
  error: string | null;
}

export interface DeviceAuth {
  authenticated: boolean;
  deviceId: string | null;
  scopes: string[];
  error: string | null;
}

// Rate limiting state (per-function instance, resets on cold start)
const requestCounts: Map<string, { count: number; windowStart: number }> = new Map();
const RATE_LIMIT_WINDOW_MS = 60_000; // 1 minute
const RATE_LIMIT_MAX_REQUESTS = 100; // 100 requests per minute per device
let scopedServiceClient: ReturnType<typeof createClient> | null = null;

function configured(value: string): boolean {
  return value !== "" && value.toLowerCase() !== "placeholder-boot-only";
}

function serviceKey(): string {
  const modern = (Deno.env.get("SUPABASE_SECRET_KEYS") || "").trim();
  if (modern) {
    try {
      const values = Object.values(JSON.parse(modern) as Record<string, string>);
      const key = values.find(configured);
      if (key) return key;
    } catch {
      console.error("[edge-auth] SUPABASE_SECRET_KEYS is invalid JSON");
    }
  }
  return (Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") || "").trim();
}

function publishableKeyAccepted(value: string): boolean {
  if (value.startsWith("sb_publishable_")) return true;
  const configuredKeys = [(Deno.env.get("SUPABASE_ANON_KEY") || "").trim()];
  const modern = (Deno.env.get("SUPABASE_PUBLISHABLE_KEYS") || "").trim();
  if (modern) {
    try {
      configuredKeys.push(...Object.values(JSON.parse(modern) as Record<string, string>));
    } catch {
      console.error("[edge-auth] SUPABASE_PUBLISHABLE_KEYS is invalid JSON");
    }
  }
  return configuredKeys.filter(configured).includes(value);
}

export function getServiceClient(): ReturnType<typeof createClient> {
  if (scopedServiceClient) return scopedServiceClient;
  const url = (Deno.env.get("SUPABASE_URL") || "").trim();
  const key = serviceKey();
  if (!url || !key) throw new Error("Edge Function service client is not configured");
  scopedServiceClient = createClient(url, key, {
    auth: { persistSession: false, autoRefreshToken: false },
  });
  return scopedServiceClient;
}

async function sha256(value: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return Array.from(new Uint8Array(digest))
    .map((byte) => byte.toString(16).padStart(2, "0"))
    .join("");
}

export const corsHeaders = {
  "Access-Control-Allow-Origin": (Deno.env.get("AA_EDGE_ALLOWED_ORIGIN") || "").trim() || "http://127.0.0.1:8787",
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

/**
 * Authenticate an incoming request against Supabase auth.
 * 
 * Strategy (ordered):
 * 1. Check Authorization header for a valid Supabase JWT → extract user_id
 * 2. Check x-device-id + x-device-token against cabinet_credentials
 * 3. If neither passes, reject with 401
 * 
 * This allows both:
 * - Cabinet-to-cloud calls (scoped device ID/token from gateway)
 * - Authenticated user calls (JWT from browser/app)
 */
export function authenticateRequest(req: Request): Promise<AuthResult>;
export function authenticateRequest(req: Request, requiredScope: string): Promise<Response | null>;
export async function authenticateRequest(
  req: Request,
  requiredScope?: string,
): Promise<AuthResult | Response | null> {
  // Newer Edge routes use the response-or-null guard contract. Keep the
  // one-argument AuthResult contract below for older routes until they migrate.
  if (requiredScope !== undefined) {
    try {
      const scoped = await authenticateDevice(req);
      if (!scoped.authenticated) return unauthorizedResponse(corsHeaders, scoped.error || "Unauthorized");
      if (!scoped.scopes.includes(requiredScope)) {
        return new Response(JSON.stringify({ error: "Credential scope denied", code: "SCOPE_DENIED" }), {
          status: 403,
          headers: { ...corsHeaders, "Content-Type": "application/json" },
        });
      }
      return isRateLimited(scoped.deviceId || "unknown") ? rateLimitResponse(corsHeaders) : null;
    } catch {
      return new Response(JSON.stringify({ error: "Scoped cabinet auth unavailable", code: "AUTH_UNAVAILABLE" }), {
        status: 503,
        headers: { ...corsHeaders, "Content-Type": "application/json" },
      });
    }
  }
  const supabaseUrl = Deno.env.get("SUPABASE_URL");
  const supabaseAnonKey = Deno.env.get("SUPABASE_ANON_KEY");
  const supabaseServiceKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");

  if (!supabaseUrl || !supabaseAnonKey) {
    return { authenticated: false, deviceId: null, userId: null, error: "Supabase not configured" };
  }

  // A device-token header opts the request into the scoped cabinet model.
  // Never fall back to device-id-only authentication when a token is wrong,
  // revoked, expired, or missing the AI scope.
  if ((req.headers.get("x-device-token") || "").trim()) {
    try {
      const scoped = await authenticateDevice(req);
      if (!scoped.authenticated || !scoped.scopes.includes("ai")) {
        return {
          authenticated: false,
          deviceId: null,
          userId: null,
          error: scoped.authenticated ? "Cabinet credential scope denied" : scoped.error,
        };
      }
      return { authenticated: true, deviceId: scoped.deviceId, userId: null, error: null };
    } catch {
      return { authenticated: false, deviceId: null, userId: null, error: "Scoped cabinet auth unavailable" };
    }
  }

  // Strategy 0: Supabase-issued API key (new opaque format or legacy JWT)
  //
  // Per Supabase docs, new-format keys (sb_secret_) go in the "apikey" header,
  // NOT in "Authorization: Bearer" (which is reserved for user-session JWTs).
  // We check the apikey header first (new protocol), then fall back to Bearer
  // (legacy protocol) for backward compatibility during the transition.

  const apikeyHeader = req.headers.get("apikey");
  const authHeader = req.headers.get("authorization");

  // 0a: Check apikey header for new-format secret key.
  // SUPABASE_SECRET_KEYS is a JSON dictionary auto-injected by Supabase, e.g.:
  //   {"default":"sb_secret_...","mykey":"sb_secret_..."}
  // Any match authenticates as service_role (all secret keys carry that role).
  if (apikeyHeader) {
    const secretKeysJson = Deno.env.get("SUPABASE_SECRET_KEYS");
    if (secretKeysJson) {
      try {
        const secretKeys: Record<string, string> = JSON.parse(secretKeysJson);
        const isValidSecretKey = Object.values(secretKeys).some(
          (key) => key === apikeyHeader
        );
        if (isValidSecretKey) {
          const deviceId = req.headers.get("x-device-id") || null;
          return { authenticated: true, deviceId, userId: "service_role", error: null };
        }
      } catch {
        console.warn("[auth] Failed to parse SUPABASE_SECRET_KEYS");
      }
    }

    // 0a-fallback: Legacy JWT in apikey header (transition period only).
    // After adapters switch to apikey header but before .env keys are swapped,
    // the legacy JWT arrives here. Exact match against the auto-injected value.
    if (supabaseServiceKey && apikeyHeader === supabaseServiceKey) {
      const deviceId = req.headers.get("x-device-id") || null;
      return { authenticated: true, deviceId, userId: "service_role", error: null };
    }
  }

  // 0b: Legacy JWT in Bearer header (backward compatibility).
  // Preserved during transition; becomes dead code after legacy key revocation
  // and adapter migration. Can be removed in a later cleanup.
  if (authHeader?.startsWith("Bearer ")) {
    const token = authHeader.replace("Bearer ", "");
    try {
      const payloadB64 = token.split(".")[1];
      if (payloadB64) {
        const payload = JSON.parse(atob(payloadB64));
        const isSupabaseServiceKey = (
          payload.iss === "supabase" &&
          payload.role === "service_role"
        );
        if (isSupabaseServiceKey) {
          const deviceId = req.headers.get("x-device-id") || null;
          return { authenticated: true, deviceId, userId: "service_role", error: null };
        }
      }
    } catch {
      // Not a valid JWT — fall through to Strategy 1
    }
  }

  // Strategy 1: User JWT auth via Authorization header
  if (authHeader?.startsWith("Bearer ")) {
    const token = authHeader.replace("Bearer ", "");
    const supabase = createClient(supabaseUrl, supabaseAnonKey, {
      auth: { persistSession: false },
      global: { headers: { Authorization: `Bearer ${token}` } }
    });

    const { data: { user }, error } = await supabase.auth.getUser(token);
    if (user && !error) {
      const deviceId = req.headers.get("x-device-id") || null;
      return { authenticated: true, deviceId, userId: user.id, error: null };
    }
  }

  // Device-id-only authentication is intentionally retired. A cabinet must
  // provide its hashed/revocable scoped token through authenticateDevice.
  return { authenticated: false, deviceId: null, userId: null, error: "Unauthorized: valid JWT or scoped cabinet credential required" };
}

/**
 * Check rate limit for a given caller identity.
 * Returns true if the request should be REJECTED (over limit).
 */
export function isRateLimited(callerId: string): boolean {
  const now = Date.now();
  const entry = requestCounts.get(callerId);

  if (!entry || (now - entry.windowStart) > RATE_LIMIT_WINDOW_MS) {
    // New window
    requestCounts.set(callerId, { count: 1, windowStart: now });
    return false;
  }

  entry.count++;
  if (entry.count > RATE_LIMIT_MAX_REQUESTS) {
    return true; // Over limit
  }

  return false;
}

/**
 * Build a 401 Unauthorized response with CORS headers.
 */
export function unauthorizedResponse(corsHeaders: Record<string, string>, message?: string): Response {
  return new Response(
    JSON.stringify({
      error: message || "Unauthorized",
      code: "AUTH_REQUIRED"
    }),
    {
      status: 401,
      headers: { ...corsHeaders, "Content-Type": "application/json" }
    }
  );
}

/**
 * Build a 429 Too Many Requests response with CORS headers.
 */
export function rateLimitResponse(corsHeaders: Record<string, string>): Response {
  return new Response(
    JSON.stringify({
      error: "Rate limit exceeded. Max 100 requests per minute.",
      code: "RATE_LIMITED"
    }),
    {
      status: 429,
      headers: { ...corsHeaders, "Content-Type": "application/json", "Retry-After": "60" }
    }
  );
}
