// Arcade Assistant — Whisper Audio Transcription Proxy (v1, new)
// Handles ONLY audio transcription via OpenAI Whisper.
// Dedicated function — not part of the chat proxy set.
// Does not use panel_config (transcription is not AI reasoning).
// Does not write ai_usage (no meaningful token accounting for STT).

import 'jsr:@supabase/functions-js/edge-runtime.d.ts';
import { authenticateRequest, corsHeaders } from '../_shared/auth.ts';

function decodeBase64ToUint8Array(base64: string): Uint8Array {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

Deno.serve(async (req) => {
  if (req.method === 'OPTIONS') {
    return new Response('ok', { headers: corsHeaders });
  }

  const authError = await authenticateRequest(req, 'ai');
  if (authError) return authError;

  try {
    const OPENAI_API_KEY = Deno.env.get('OPENAI_API_KEY');
    if (!OPENAI_API_KEY || OPENAI_API_KEY === 'placeholder-boot-only') {
      return new Response(
        JSON.stringify({
          error: 'OpenAI API key not configured in Supabase secrets',
          code: 'NOT_CONFIGURED',
        }),
        { status: 501, headers: { ...corsHeaders, 'Content-Type': 'application/json' } },
      );
    }

    let body;
    try {
      body = await req.json();
    } catch {
      return new Response(JSON.stringify({ error: 'Invalid JSON body' }), {
        status: 400,
        headers: { ...corsHeaders, 'Content-Type': 'application/json' },
      });
    }

    const {
      file,
      model = 'whisper-1',
      language = 'en',
      filename = 'audio.webm',
      mime = 'audio/webm',
    } = body as {
      file?: string;
      model?: string;
      language?: string;
      filename?: string;
      mime?: string;
    };

    if (typeof file !== 'string' || file.length === 0) {
      return new Response(
        JSON.stringify({ error: "Missing 'file' (base64 string) in request body" }),
        { status: 400, headers: { ...corsHeaders, 'Content-Type': 'application/json' } },
      );
    }

    const bytes = decodeBase64ToUint8Array(file);
    const audioBlob = new Blob([bytes], { type: mime });

    const formData = new FormData();
    formData.append('file', audioBlob, filename);
    formData.append('model', model);
    if (language) formData.append('language', language);

    console.log(`[whisper-proxy] transcribing ${bytes.length} bytes, lang=${language}`);

    const upstream = await fetch('https://api.openai.com/v1/audio/transcriptions', {
      method: 'POST',
      headers: { Authorization: `Bearer ${OPENAI_API_KEY}` },
      body: formData,
    });

    if (!upstream.ok) {
      const errText = await upstream.text();
      console.error(`[whisper-proxy] upstream ${upstream.status}:`, errText);
      return new Response(JSON.stringify({ error: `Whisper API error: ${upstream.status}`, detail: errText }), {
        status: upstream.status,
        headers: { ...corsHeaders, 'Content-Type': 'application/json' },
      });
    }

    const isJson = upstream.headers.get('content-type')?.includes('application/json');
    const payload = isJson ? await upstream.json() : await upstream.text();

    return new Response(
      JSON.stringify(isJson ? payload : { text: payload }),
      { status: 200, headers: { ...corsHeaders, 'Content-Type': 'application/json' } },
    );
  } catch (err) {
    console.error('[whisper-proxy] error:', err);
    return new Response(
      JSON.stringify({ error: err instanceof Error ? err.message : 'Internal server error' }),
      { status: 500, headers: { ...corsHeaders, 'Content-Type': 'application/json' } },
    );
  }
});
