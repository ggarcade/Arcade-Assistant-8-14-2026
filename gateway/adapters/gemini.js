import { env } from '../config/env.js';
import { fetchWithRetry } from '../lib/http.js';
import { errors } from '../lib/errors.js';
import { getAARoot } from '../utils/driveDetection.js';
import fs from 'fs';
import path from 'path';
import { sendTelemetry } from '../services/supabase_client.js';
import { getEnvGeminiModel } from '../services/panel_config_resolver.js';
import { buildSupabaseProxyHeaders, hasSupabaseProxyAuthConfig } from '../lib/supabaseProxyAuth.js';

const UNKNOWN_MODEL = 'unknown';

function resolveReturnedModel(data, requestedModel, panel) {
    const returnedModel = typeof data?.model === 'string' ? data.model.trim() : '';
    if (returnedModel) {
        return returnedModel;
    }

    console.warn(
        `[Gemini] panel=${panel || 'gateway-gemini-adapter'} response missing model; ` +
        `requested_model=${requestedModel || UNKNOWN_MODEL} reporting model=${UNKNOWN_MODEL}`
    );
    return UNKNOWN_MODEL;
}

// Helper function to read cabinet ID
function readCabinetId() {
    try {
        const deviceIdPath = path.join(getAARoot(), 'device_id.txt');
        return fs.readFileSync(deviceIdPath, 'utf-8').trim();
    } catch (e) {
        console.warn('Warning: Could not read cabinet_id:', e.message);
        return 'unknown-cabinet';
    }
}

export default async function geminiChat({
    messages,
    temperature,
    max_tokens,
    timeout_ms,
    system,
    tools,
    panel,
    cabinet_id,
    grounding,
    response_mime_type,
}) {
    // Supabase Edge Function URL
    const API = `${process.env.SUPABASE_URL}/functions/v1/gemini-proxy`;

    // Check for Supabase configuration
    if (!hasSupabaseProxyAuthConfig()) {
        throw errors.notConfigured('Supabase Edge Functions (SUPABASE_URL and Supabase proxy auth required)');
    }

    const body = {
        // Runtime authority is panel_config plus GEMINI_MODEL; this is the gateway hardcoded fallback only if both are absent.
        model: getEnvGeminiModel(panel || 'gateway-gemini-adapter'),
        messages,
        temperature: temperature ?? 0.7,
        max_tokens: max_tokens ?? env.AI_MAX_TOKENS,
    };

    // Add system prompt if provided
    if (system) {
        body.system = system;
    }

    // Add tools for function calling (critical for LoRa)
    if (tools && Array.isArray(tools) && tools.length > 0) {
        body.tools = tools;
    }

    if (grounding === true) {
        // WHY(DEWEY-HYBRID): Gemini proxy only enables Google Search when callers explicitly opt in.
        body.grounding = true;
    }

    if (response_mime_type) {
        body.response_mime_type = response_mime_type;
    }

    if (panel) {
        body.panel = panel;
    }

    if (cabinet_id) {
        body.cabinet_id = cabinet_id;
    }

    const startTime = Date.now();
    const res = await fetchWithRetry(API, {
        method: 'POST',
        headers: buildSupabaseProxyHeaders({
            'content-type': 'application/json',
        }),
        body: JSON.stringify(body),
    }, { timeoutMs: clampTimeout(timeout_ms) });

    if (!res.ok) {
        const txt = await safeText(res);
        if (res.status === 401) throw errors.unauthorized();
        if (res.status === 429) {
            const ra = res.headers.get('retry-after');
            const raMsHeader = res.headers.get('retry-after-ms');
            const retryAfterMs = raMsHeader && !Number.isNaN(Number(raMsHeader))
                ? Number(raMsHeader)
                : (ra && !Number.isNaN(Number(ra)) ? Number(ra) * 1000 : undefined);
            throw errors.rateLimited('Gemini rate limited', retryAfterMs);
        }
        throw errors.providerError(`Gemini ${res.status}: ${txt?.slice(0, 200)}`);
    }

    const data = await res.json();

    // Preserve full content array for tool-use flows
    // The proxy returns Claude-compatible format with type='text' and type='tool_use' blocks
    const content = data.content || [];
    const textBlock = content.find?.(c => c.type === 'text');
    const text = textBlock?.text ?? '';
    const hasToolUse = content.some(c => c.type === 'tool_use');

    const usage = data.usage || {};
    const latencyMs = Date.now() - startTime;
    const modelUsed = resolveReturnedModel(data, body.model, panel);

    // Send AI telemetry (fire-and-forget)
    const cabinetId = readCabinetId();
    sendTelemetry(cabinetId, 'INFO', 'AI_CALL', `gemini ${modelUsed}: ${latencyMs}ms`, {
        provider: 'gemini',
        model: modelUsed,
        requested_model: body.model,
        latency_ms: latencyMs,
        input_tokens: usage.input_tokens || null,
        output_tokens: usage.output_tokens || null
    }, 'adapter').catch((telemetryError) => {
        console.warn('[Gemini] telemetry send failed:', telemetryError?.message || telemetryError);
    });

    return {
        id: data.id,
        provider: 'gemini',
        model: modelUsed,
        created: Math.floor(Date.now() / 1000),
        // For tool-use responses, return full content array; otherwise use simple text
        message: hasToolUse
            ? { role: 'assistant', content }
            : { role: 'assistant', content: text },
        content,  // Always expose raw content array for executeToolCallingLoop
        stop_reason: data.stop_reason,
        usage: {
            prompt_tokens: usage.input_tokens ?? 0,
            completion_tokens: usage.output_tokens ?? 0,
            total_tokens: (usage.input_tokens ?? 0) + (usage.output_tokens ?? 0)
        },
        grounding_metadata: data.grounding_metadata || null,
    };
}

// Back-compat wrapper for code paths expecting { id, content, usage }
export async function chatWithGemini({ messages, temperature, max_tokens, timeoutMs }) {
    const r = await geminiChat({ messages, temperature, max_tokens, timeout_ms: timeoutMs });
    return { id: r.id, content: r.message?.content || '', usage: r.usage, stop_reason: undefined };
}

// Minimal streaming shim: emits word chunks via onToken, built on top of non-streaming API.
export async function chat({
    prompt,
    messages,
    stream = false,
    onToken,
    temperature,
    max_tokens,
    timeout_ms,
    system,
    tools,
    panel,
    grounding,
    cabinet_id,
}) {
    // Build minimal messages array if only prompt provided
    if (!messages && prompt) {
        messages = [{ role: 'user', content: String(prompt) }];
    }

    // Streaming path: call Supabase Edge Function with stream=true
    if (stream && typeof onToken === 'function') {
        // Supabase Edge Function URL
        const API = `${process.env.SUPABASE_URL}/functions/v1/gemini-proxy`;

        if (!hasSupabaseProxyAuthConfig()) {
            throw errors.notConfigured('Supabase Edge Functions');
        }
        const body = {
            // Runtime authority is panel_config plus GEMINI_MODEL; streaming uses the same gateway fallback path.
            model: getEnvGeminiModel(panel || 'gateway-gemini-stream'),
            max_tokens: max_tokens ?? env.AI_MAX_TOKENS,
            temperature: temperature ?? 0.7,
            messages,
            stream: true,
        };

        if (system) {
            body.system = system;
        }

        // Forward tools for function calling (streaming mode)
        if (tools && Array.isArray(tools) && tools.length > 0) {
            body.tools = tools;
        }

        if (grounding === true) {
            // WHY(DEWEY-HYBRID): streaming callers should use the same explicit grounding switch as normal calls.
            body.grounding = true;
        }

        const r = await fetch(API, {
            method: 'POST',
            headers: buildSupabaseProxyHeaders({
                'content-type': 'application/json',
            }),
            body: JSON.stringify(body),
        });
        if (!r.ok) throw errors.providerError(`Supabase Edge Function ${r.status}`);

        // For now, Gemini proxy doesn't support streaming - fall back to non-streaming
        // and emit the full response as a single token
        const data = await r.json();
        const modelUsed = resolveReturnedModel(data, body.model, panel || 'gateway-gemini-stream');
        const text = data.content?.[0]?.text || '';
        if (text) {
            try { onToken(text); } catch { }
        }
        return { text, model: modelUsed };
    }

    // Non-streaming path: reuse existing chat
    const result = await geminiChat({
        messages,
        temperature,
        max_tokens,
        timeout_ms,
        system,
        tools,
        panel,
        grounding,
        cabinet_id,
    });
    const text = result?.message?.content || '';
    return { text, usage: result?.usage };
}

async function safeText(res) { try { return await res.text(); } catch { return ''; } }

function clampTimeout(v) {
    const n = parseInt(v ?? env.AI_TIMEOUT_MS, 10);
    return Math.max(3000, Math.min(env.AI_TIMEOUT_MS_MAX ?? 60000, isNaN(n) ? env.AI_TIMEOUT_MS : n));
}
