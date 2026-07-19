// Arcade Assistant — Shared Edge Function Auth Guard
// Validates caller identity via Supabase JWT or x-device-id + cabinet_config lookup
// Used by all AI proxy and sign_url edge functions
import { createClient } from "npm:@supabase/supabase-js@2";

export interface AuthResult {
  authenticated: boolean;
  deviceId: string | null;
  userId: string | null;
  error: string | null;
}

// Rate limiting state (per-function instance, resets on cold start)
const requestCounts: Map<string, { count: number; windowStart: number }> = new Map();
const RATE_LIMIT_WINDOW_MS = 60_000; // 1 minute
const RATE_LIMIT_MAX_REQUESTS = 100; // 100 requests per minute per device

/**
 * Authenticate an incoming request against Supabase auth.
 * 
 * Strategy (ordered):
 * 1. Check Authorization header for a valid Supabase JWT → extract user_id
 * 2. Check x-device-id header → verify it exists in cabinet_config table
 * 3. If neither passes, reject with 401
 * 
 * This allows both:
 * - Cabinet-to-cloud calls (x-device-id from gateway)
 * - Authenticated user calls (JWT from browser/app)
 */
export async function authenticateRequest(req: Request): Promise<AuthResult> {
  const supabaseUrl = Deno.env.get("SUPABASE_URL");
  const supabaseAnonKey = Deno.env.get("SUPABASE_ANON_KEY");
  const supabaseServiceKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");

  if (!supabaseUrl || !supabaseAnonKey) {
    return { authenticated: false, deviceId: null, userId: null, error: "Supabase not configured" };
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

  // Strategy 2: x-device-id verification against cabinet_config
  const deviceId = req.headers.get("x-device-id");
  if (deviceId && deviceId !== "unknown" && supabaseServiceKey) {
    const admin = createClient(supabaseUrl, supabaseServiceKey, {
      auth: { persistSession: false }
    });

    const { data, error } = await admin
      .from("cabinet_config")
      .select("device_id")
      .eq("device_id", deviceId)
      .maybeSingle();

    if (data && !error) {
      return { authenticated: true, deviceId, userId: null, error: null };
    }
  }

  // Neither strategy passed
  return { authenticated: false, deviceId: null, userId: null, error: "Unauthorized: valid JWT or registered device_id required" };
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
