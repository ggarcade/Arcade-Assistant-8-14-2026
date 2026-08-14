// Arcade Assistant - ElevenLabs TTS Proxy Edge Function
// Proxies TTS requests to ElevenLabs API using Supabase secrets
import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { authenticateRequest, corsHeaders } from "../_shared/auth.ts";

// Shared CORS policy is restricted to the configured Arcade Assistant origin.
interface TTSRequest {
  text: string;
  voice_id?: string;
  model_id?: string;
  stability?: number;
  similarity_boost?: number;
}

const TTS_ERROR_CODE_HEADER = "x-aa-tts-error-code";

function withTtsErrorCode(response: Response, code: string): Response {
  const headers = new Headers(response.headers);
  headers.set(TTS_ERROR_CODE_HEADER, code);
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers,
  });
}

async function readUpstreamDetail(response: Response): Promise<string> {
  // Reading drains the upstream body AND lets this function classify the provider's
  // own error code before the detail is replaced with a safe summary. The raw text
  // is never forwarded to the caller. Capped to keep the read bounded.
  try {
    const text = await response.text();
    return typeof text === "string" ? text.slice(0, 2000) : "";
  } catch {
    // The classified status remains useful even if response cleanup fails.
    return "";
  }
}

Deno.serve(async (req) => {
  // Handle CORS preflight
  if (req.method === 'OPTIONS') {
    return new Response(null, { status: 204, headers: corsHeaders });
  }

  // Scoped cabinet authentication also applies the shared per-device rate limit.
  const authError = await authenticateRequest(req, 'ai');
  if (authError) {
    const errorCode = authError.status === 401
      ? "TTS_EDGE_AUTH_FAILED"
      : authError.status === 403
        ? "TTS_EDGE_SCOPE_DENIED"
        : authError.status === 429
          ? "TTS_EDGE_RATE_LIMITED"
          : "TTS_EDGE_AUTH_UNAVAILABLE";
    return withTtsErrorCode(authError, errorCode);
  }

  try {
    // Get ElevenLabs API key from Supabase secrets
    const ELEVENLABS_API_KEY = Deno.env.get("ELEVENLABS_API_KEY");

    if (!ELEVENLABS_API_KEY || ELEVENLABS_API_KEY === 'placeholder-boot-only') {
      return new Response(
        JSON.stringify({
          error: "ElevenLabs API key not configured in Supabase secrets",
          code: "TTS_UPSTREAM_NOT_CONFIGURED"
        }),
        {
          status: 501,
          headers: {
            ...corsHeaders,
            'Content-Type': 'application/json',
            [TTS_ERROR_CODE_HEADER]: "TTS_UPSTREAM_NOT_CONFIGURED",
          }
        }
      );
    }

    // Parse request body
    const body = await req.json() as TTSRequest;

    // Validate required fields
    if (!body?.text || typeof body.text !== 'string' || body.text.trim().length === 0) {
      return new Response(
        JSON.stringify({
          error: "Missing required field: text (non-empty string)"
        }),
        {
          status: 400,
          headers: { ...corsHeaders, 'Content-Type': 'application/json' }
        }
      );
    }

    // Validate text length (ElevenLabs limit)
    if (body.text.length > 5000) {
      return new Response(
        JSON.stringify({
          error: "Text too long (max 5000 characters)"
        }),
        {
          status: 400,
          headers: { ...corsHeaders, 'Content-Type': 'application/json' }
        }
      );
    }

    // Default voice ID (Adam) if not specified
    const voiceId = body.voice_id || "pNInz6obpgDQGcFmaJgB";
    // WHY(TTS-MODEL-DEPRECATED): eleven_monolingual_v1 and eleven_multilingual_v1
    // were retired by ElevenLabs and now hard-fail with a 400 validation_error, so
    // any caller that omitted model_id got no audio at all. Callers that do send a
    // model still win; this default only covers the ones that do not.
    const modelId = body.model_id || "eleven_turbo_v2_5";

    // Prepare ElevenLabs API request
    const elevenLabsRequest = {
      text: body.text,
      model_id: modelId,
      voice_settings: {
        stability: body.stability ?? 0.5,
        similarity_boost: body.similarity_boost ?? 0.75
      }
    };

    console.log(`[ElevenLabs Proxy] Generating speech for ${body.text.length} characters`);

    // Call ElevenLabs API
    const elevenLabsResponse = await fetch(
      `https://api.elevenlabs.io/v1/text-to-speech/${voiceId}`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "xi-api-key": ELEVENLABS_API_KEY
        },
        body: JSON.stringify(elevenLabsRequest)
      }
    );

    if (!elevenLabsResponse.ok) {
      // WHY(TTS-QUOTA-401): ElevenLabs signals credit exhaustion as HTTP 401 with a
      // quota_exceeded code, which on status alone is indistinguishable from a bad
      // API key. Classify it here - once this function replaces the body with a safe
      // summary the gateway can no longer tell the two apart, and an exhausted
      // account gets misreported as an auth failure.
      const upstreamDetail = await readUpstreamDetail(elevenLabsResponse);
      const errorCode = /quota_exceeded|exceeds your quota/i.test(upstreamDetail)
        ? "TTS_UPSTREAM_QUOTA_EXCEEDED"
        : elevenLabsResponse.status === 401 || elevenLabsResponse.status === 403
          ? "TTS_UPSTREAM_AUTH_FAILED"
          : elevenLabsResponse.status === 429
            ? "TTS_UPSTREAM_RATE_LIMITED"
            : "TTS_UPSTREAM_PROVIDER_ERROR";
      console.error("[ElevenLabs Proxy] Upstream request failed", {
        provider_status: elevenLabsResponse.status,
        error_code: errorCode,
      });

      return new Response(
        JSON.stringify({
          error: "Voice provider request failed",
          code: errorCode,
        }),
        {
          status: 502,
          headers: {
            ...corsHeaders,
            'Content-Type': 'application/json',
            [TTS_ERROR_CODE_HEADER]: errorCode,
          }
        }
      );
    }

    // Stream audio response
    const audioData = await elevenLabsResponse.arrayBuffer();

    console.log(`[ElevenLabs Proxy] Success - Generated ${audioData.byteLength} bytes of audio`);

    // Return audio with appropriate headers
    return new Response(audioData, {
      status: 200,
      headers: {
        ...corsHeaders,
        'Content-Type': 'audio/mpeg',
        'Content-Length': audioData.byteLength.toString()
      }
    });

  } catch (error) {
    console.error("[ElevenLabs Proxy] Internal failure", {
      error_type: error instanceof Error ? error.name : "UnknownError",
      error_code: "TTS_PROXY_INTERNAL_ERROR",
    });

    return new Response(
      JSON.stringify({
        error: "Internal voice proxy error",
        code: "TTS_PROXY_INTERNAL_ERROR",
      }),
      {
        status: 500,
        headers: {
          ...corsHeaders,
          'Content-Type': 'application/json',
          [TTS_ERROR_CODE_HEADER]: "TTS_PROXY_INTERNAL_ERROR",
        }
      }
    );
  }
});
