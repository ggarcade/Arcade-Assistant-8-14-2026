import { env, ensureConfigured, clamp } from '../config/env.js';
import { errors, toJson } from '../lib/errors.js';
import anthropicChat, { chat as streamAnthropic } from '../adapters/anthropic.js';
import openaiChat, { chat as streamOpenAI } from '../adapters/openai.js';
import geminiChat from '../adapters/gemini.js';
import ollamaChat, { checkActivation, isOllamaAvailable, OFFLINE_PANELS } from '../adapters/ollama.js';
import { sendTelemetry } from '../services/supabase_client.js';

function legacyRouteDisabledBody() {
  return {
    code: 'LEGACY_AI_CHAT_DISABLED',
    message: 'Legacy AI chat route is disabled.',
    guidance: {
      dewey: '/api/local/dewey/chat',
      chuck: '/api/local/chuck/chat',
      vicky: '/api/local/vicky/chat',
    },
  };
}

function legacyAiChatEnabled() {
  return String(process.env.AA_LEGACY_AI_CHAT_ENABLED || '').toLowerCase() === 'true';
}

// Function-style registration per spec
export default function registerAIRoutes(app) {
  /**
   * Try local Ollama as last-resort fallback.
   * Returns response object if successful, null if local AI unavailable/not applicable.
   */
  async function tryLocalOllama(input, req) {
    const panel = input.panel || req.body?.panel || req.headers['x-panel'] || 'unknown';

    // 1. Check if Ollama is even running
    const ollamaUp = await isOllamaAvailable();
    if (!ollamaUp) {
      console.log('[AI] Local Ollama not available');
      return null;
    }

    // 2. Check activation (anti-piracy)
    const activation = checkActivation();
    if (!activation) {
      console.log('[AI] Cabinet not activated for local AI');
      return null;
    }

    // 3. Check if this panel supports offline mode
    if (!OFFLINE_PANELS.has(panel)) {
      console.log(`[AI] Panel "${panel}" is online-only, returning graceful decline`);
      return {
        message: {
          role: 'assistant',
          content: "I'm sorry, I need an internet connection to help you with that right now. " +
                   "The games still work perfectly \u2014 feel free to keep playing! " +
                   "I'll be back to full power once the connection is restored."
        },
        model: 'offline-decline',
        usage: { prompt_tokens: 0, completion_tokens: 0, total_tokens: 0 },
        _local: true,
        _offline_decline: true
      };
    }

    // 4. Call local Ollama
    try {
      console.log(`[AI] Attempting local Ollama fallback for panel="${panel}"`);
      const result = await ollamaChat({
        messages: input.messages,
        system: input.system,
        temperature: input.temperature,
        max_tokens: input.max_tokens,
        panel
      });
      return result;
    } catch (localErr) {
      console.error(`[AI] Local Ollama failed: ${localErr.message}`);
      return null;
    }
  }

  // Legacy generic AI compatibility endpoint.
  // Current panel traffic should use FastAPI persona routes such as /api/local/{persona}/chat.
  // Keep this surface only for tests, external/manual clients, and older bridge callers until
  // those consumers are retired deliberately.
  app.post('/api/ai/chat', async (req, res) => {
    if (!legacyAiChatEnabled()) {
      return res.status(410).json(legacyRouteDisabledBody());
    }

    try {
      // x-scope is preferred but not required (legacy clients may omit it)
      const scope = req.header('x-scope') || 'state';

      let { provider = env.AI_DEFAULT_PROVIDER, messages, message, systemPrompt, temperature, max_tokens, timeout_ms, metadata, tools, system, panel: explicitPanel, agentId, deviceId: bodyDeviceId, cabinet_id: explicitCabinetId } = req.body || {};

      // Support legacy clients that send { message: "text" } instead of { messages: [...] }
      if (!Array.isArray(messages) || messages.length === 0) {
        const singleMsg = message || (typeof req.body?.prompt === 'string' ? req.body.prompt : null);
        if (singleMsg && typeof singleMsg === 'string') {
          messages = [{ role: 'user', content: singleMsg }];
          // Also pick up systemPrompt if system wasn't set
          if (!system && systemPrompt) system = systemPrompt;
        } else {
          throw errors.badRequest('messages[] or message required');
        }
      }

      // Golden Drive: Auto-fallback to Gemini when Claude/GPT not configured
      // This allows cabinets to use Gemini as primary brain via Supabase secrets
      if ((provider === 'claude' || provider === 'anthropic') && !process.env.ANTHROPIC_API_KEY) {
        console.log('[AI] Claude key not in local .env, using Supabase proxy (Gemini fallback available)');
      }

      if (!ensureConfigured(provider)) {
        // Try Gemini as fallback
        console.log(`[AI] Provider ${provider} not configured, attempting Gemini fallback`);
        provider = 'gemini';
        if (!ensureConfigured(provider)) throw errors.notConfigured(provider);
      }

      const panel = explicitPanel || metadata?.panel || agentId || 'legacy_api';
      const cabinet_id = explicitCabinetId || bodyDeviceId || req.headers['x-device-id'] || process.env.AA_DEVICE_ID || null;
      const input = { messages, temperature, max_tokens, timeout_ms, metadata, tools, system, panel, cabinet_id };
      let out;
      const startTime = Date.now();

      // Helper to call the right provider
      const callProvider = async (p, inp) => {
        if (p === 'gpt' || p === 'openai') return openaiChat(inp);
        if (p === 'gemini' || p === 'google') return geminiChat(inp);
        return anthropicChat(inp); // Claude / default
      };

      try {
        out = await callProvider(provider, input);
      } catch (providerErr) {
        // Auto-fallback to Gemini if primary provider fails
        if (provider !== 'gemini' && provider !== 'google' && ensureConfigured('gemini')) {
          console.log(`[AI] Provider ${provider} failed (${providerErr.message}), falling back to Gemini`);
          provider = 'gemini';
          try {
            out = await callProvider('gemini', input);
          } catch (geminiErr) {
            // Gemini also failed — try local Ollama as last resort
            console.log(`[AI] Gemini fallback also failed (${geminiErr.message}), trying local Ollama`);
            out = await tryLocalOllama(input, req);
            if (!out) throw geminiErr; // Re-throw if local also failed
            provider = 'local-ollama';
          }
        } else {
          // Primary was already Gemini and it failed — try local Ollama
          console.log(`[AI] Provider ${provider} failed (${providerErr.message}), trying local Ollama`);
          out = await tryLocalOllama(input, req);
          if (!out) throw providerErr;
          provider = 'local-ollama';
        }
      }
      const latencyMs = Date.now() - startTime;

      // Send AI telemetry (fire-and-forget)
      const cabinetId = cabinet_id;
      if (cabinetId) {
        sendTelemetry(cabinetId, 'INFO', 'AI_CALL', `${provider} chat: ${latencyMs}ms`, {
          provider,
          model: out.model || out.message?.model || 'unknown',
          latency_ms: latencyMs,
          input_tokens: out.usage?.prompt_tokens || out.usage?.input_tokens || null,
          output_tokens: out.usage?.completion_tokens || out.usage?.output_tokens || null
        }, panel).catch(() => { });
      }

      res.status(200).json(out);
    } catch (err) {
      const { status, body } = toJson(err);
      res.status(status).json(body);
    }
  });


  // Legacy alias for backward compatibility: /api/local/claude/chat
  // Returns { response, model, usage } format for older clients
  app.post('/api/local/claude/chat', async (req, res) => {
    try {
      const scope = req.header('x-scope') || 'state'; // default if missing
      const body = req.body || {};
      let { messages, temperature, max_tokens, timeout_ms, metadata } = body;

      if (!Array.isArray(messages)) {
        const prompt = typeof body.prompt === 'string' ? body.prompt : undefined;
        const system = typeof body.system === 'string' ? body.system : undefined;
        if (prompt && prompt.trim().length > 0) {
          messages = [];
          if (system && system.trim().length > 0) {
            messages.push({ role: 'system', content: system.trim() });
          }
          messages.push({ role: 'user', content: prompt.trim() });
        }
      }

      if (!Array.isArray(messages) || messages.length === 0) {
        throw errors.badRequest('messages[] required');
      }
      if (!ensureConfigured('claude')) throw errors.notConfigured('claude');

      const effectiveTimeout = clamp(parseInt(timeout_ms || env.AI_TIMEOUT_MS, 10), 3000, env.AI_TIMEOUT_MS_MAX);
      const startTime = Date.now();
      const out = await anthropicChat({ messages, temperature, max_tokens, timeout_ms: effectiveTimeout, metadata });
      const latencyMs = Date.now() - startTime;

      // Send AI telemetry (fire-and-forget)
      const cabinetId = req.headers['x-device-id'] || process.env.AA_DEVICE_ID;
      const modelUsed = process.env.ANTHROPIC_MODEL || 'claude-3-7-sonnet-latest';
      if (cabinetId) {
        sendTelemetry(cabinetId, 'INFO', 'AI_CALL', `anthropic ${modelUsed}: ${latencyMs}ms`, {
          provider: 'anthropic',
          model: modelUsed,
          latency_ms: latencyMs,
          input_tokens: out.usage?.prompt_tokens || null,
          output_tokens: out.usage?.completion_tokens || null
        }, 'legacy_api').catch(() => { });
      }

      return res.status(200).json({
        response: out.message?.content || '',
        model: modelUsed,
        usage: out.usage || { prompt_tokens: 0, completion_tokens: 0, total_tokens: 0 }
      });
    } catch (err) {
      const { status, body } = toJson(err);
      return res.status(status).json(body);
    }
  });

  // Legacy generic SSE compatibility endpoint.
  // Current persona traffic does not use this; preserve it only for older/demo callers.
  app.get('/api/ai/chat/stream', async (req, res) => {
    if (!legacyAiChatEnabled()) {
      return res.status(410).json(legacyRouteDisabledBody());
    }

    const configured = !!(process.env.ANTHROPIC_API_KEY || process.env.OPENAI_API_KEY);
    if (!configured) {
      res.status(501).json({ code: 'NOT_CONFIGURED' });
      return;
    }

    res.writeHead(200, {
      'Content-Type': 'text/event-stream',
      'Cache-Control': 'no-cache',
      'Connection': 'keep-alive'
    });

    const write = (t) => res.write(`data: ${JSON.stringify({ chunk: t })}\n\n`);
    const end = () => { try { res.write('event: end\n'); res.write('data: {}\n\n'); } catch { } try { res.end(); } catch { } };

    // Abort if client disconnects
    req.on('close', () => { try { end(); } catch { } });

    // Safety: cap stream duration
    const killer = setTimeout(() => {
      try { res.write(`data: ${JSON.stringify({ error: 'timeout' })}\n\n`); } catch { }
      end();
    }, Number(process.env.SSE_MAX_MS || 60000));

    try {
      const provider = process.env.ANTHROPIC_API_KEY ? 'anthropic' : 'openai';
      const prompt = (req.query.q ?? '').toString();
      const streamFn = provider === 'anthropic' ? streamAnthropic : streamOpenAI;
      await streamFn({ prompt, stream: true, onToken: write });
      end();
    } catch (e) {
      res.write(`data: ${JSON.stringify({ error: String(e) })}\n\n`);
      end();
    } finally {
      clearTimeout(killer);
    }
  });
}
