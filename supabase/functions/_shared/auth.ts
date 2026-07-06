import "jsr:@supabase/functions-js/edge-runtime.d.ts";

type RateBucket = {
  windowStart: number;
  count: number;
};

const DEFAULT_ALLOWED_ORIGIN = "http://127.0.0.1:8787";
const DEFAULT_RATE_WINDOW_MS = 60_000;
const DEFAULT_RATE_LIMIT = 120;
const rateBuckets = new Map<string, RateBucket>();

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

function trustedProxyKeys(): string[] {
  return [
    envValue("AA_EDGE_PROXY_KEY"),
    envValue("EDGE_PROXY_KEY"),
    envValue("SUPABASE_SERVICE_KEY"),
    envValue("SUPABASE_SERVICE_ROLE_KEY"),
  ].filter(configured);
}

function bearerToken(req: Request): string {
  const header = req.headers.get("authorization") || "";
  const match = header.match(/^Bearer\s+(.+)$/i);
  return match ? match[1].trim() : "";
}

function requireDeviceId(): boolean {
  const raw = envValue("AA_EDGE_REQUIRE_DEVICE_ID").toLowerCase();
  return !["0", "false", "no", "off"].includes(raw);
}

function jsonResponse(status: number, body: Record<string, unknown>): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      ...corsHeaders,
      "Content-Type": "application/json",
    },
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
  if (current.count <= limit) {
    return null;
  }

  const retryAfterMs = Math.max(0, windowMs - (now - current.windowStart));
  return new Response(
    JSON.stringify({
      error: "Rate limit exceeded",
      code: "RATE_LIMITED",
    }),
    {
      status: 429,
      headers: {
        ...corsHeaders,
        "Content-Type": "application/json",
        "Retry-After": String(Math.ceil(retryAfterMs / 1000)),
        "Retry-After-Ms": String(retryAfterMs),
      },
    },
  );
}

export const corsHeaders = {
  "Access-Control-Allow-Origin": envValue("AA_EDGE_ALLOWED_ORIGIN") || DEFAULT_ALLOWED_ORIGIN,
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type, x-scope, x-device-id",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
  "Vary": "Origin",
};

export async function authenticateRequest(req: Request): Promise<Response | null> {
  const token = bearerToken(req);
  const apiKey = (req.headers.get("apikey") || "").trim();
  const deviceId = (req.headers.get("x-device-id") || "").trim();

  if (!token) {
    return jsonResponse(401, {
      error: "Missing Authorization bearer token",
      code: "UNAUTHORIZED",
    });
  }

  if (requireDeviceId() && !deviceId) {
    return jsonResponse(401, {
      error: "Missing x-device-id",
      code: "DEVICE_ID_REQUIRED",
    });
  }

  const trusted = trustedProxyKeys();
  if (trusted.length === 0) {
    return jsonResponse(503, {
      error: "Edge proxy auth is not configured",
      code: "AUTH_NOT_CONFIGURED",
    });
  }

  if (!trusted.includes(apiKey) && !trusted.includes(token)) {
    return jsonResponse(401, {
      error: "Invalid edge proxy credentials",
      code: "UNAUTHORIZED",
    });
  }

  const rateKey = deviceId || token.slice(0, 24);
  return checkRateLimit(rateKey);
}
