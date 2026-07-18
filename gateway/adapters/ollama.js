/**
 * Ollama Local AI Adapter — Arcade Assistant
 * 
 * Last-resort fallback for when all cloud providers are unavailable.
 * Serves responses from a local Gemma 4 model via Ollama.
 * 
 * Only serves activated cabinets (cloud-gated anti-piracy).
 * Only serves specific panels: controller, console_wizard, led-blinky.
 * Selects model based on game state: 12B when idle, E4B during gameplay.
 */

import fs from 'fs';
import path from 'path';
import crypto from 'crypto';

// ── Configuration ──────────────────────────────────────────────────────────────

const OLLAMA_HOST = process.env.OLLAMA_HOST || 'http://127.0.0.1:11434';
const PRIMARY_MODEL = process.env.AA_OLLAMA_PRIMARY_MODEL || 'gemma3:4b';
const LIGHTWEIGHT_MODEL = process.env.AA_OLLAMA_LIGHTWEIGHT_MODEL || 'gemma3:4b';
const OLLAMA_TIMEOUT_MS = Number.parseInt(process.env.OLLAMA_TIMEOUT_MS || '180000', 10);
const OLLAMA_CONTEXT_TOKENS = Number.parseInt(process.env.AA_OLLAMA_CONTEXT_TOKENS || '2048', 10);
const OLLAMA_PERSONA_MAX_CHARS = Number.parseInt(process.env.AA_OLLAMA_PERSONA_MAX_CHARS || '6000', 10);
const OLLAMA_MAX_RESPONSE_TOKENS = 256;

// Panels that support offline fallback
const OFFLINE_PANELS = new Set([
  'chuck', 'controller',
  'wiz', 'console_wizard',
  'blinky', 'led-blinky',
]);

// Panels that require internet — shown a graceful decline message
const ONLINE_ONLY_PANELS = new Set([
  'dewey', 'launchbox', 'scorekeeper', 'gunner', 'vicky', 'doc'
]);

// Persona knowledge mapping: panel_id -> { prompt, knowledge }
const PERSONA_FILES = {
  'chuck':          { prompt: 'controller_chuck.prompt', knowledge: 'chuck_knowledge.md' },
  'controller':     { prompt: 'controller_chuck.prompt', knowledge: 'chuck_knowledge.md' },
  'wiz':            { prompt: 'controller_wizard.prompt', knowledge: 'wiz_knowledge.md' },
  'console_wizard': { prompt: 'controller_wizard.prompt', knowledge: 'wiz_knowledge.md' },
  'blinky':         { prompt: 'blinky.prompt', knowledge: 'blinky_knowledge.md' },
  'led-blinky':     { prompt: 'blinky.prompt', knowledge: 'blinky_knowledge.md' }
};

// Cache for loaded persona knowledge (loaded once at first use)
const _knowledgeCache = new Map();

/**
 * Load persona knowledge from the local-ai/knowledge directory.
 * Returns the system prompt + knowledge context as a single string.
 */
function loadPersonaKnowledge(panel) {
  if (_knowledgeCache.has(panel)) return _knowledgeCache.get(panel);

  const files = PERSONA_FILES[panel];
  if (!files) return null;

  try {
    const driveRoot = process.env.AA_DRIVE_ROOT || process.cwd();
    const knowledgeDir = path.join(driveRoot, 'local-ai', 'knowledge');
    
    let prompt = '';
    let knowledge = '';
    
    // Load the .prompt file
    const promptPath = path.join(knowledgeDir, files.prompt);
    if (fs.existsSync(promptPath)) {
      prompt = fs.readFileSync(promptPath, 'utf-8').trim();
    }
    
    // Append knowledge context
    const knowledgePath = path.join(knowledgeDir, files.knowledge);
    if (fs.existsSync(knowledgePath)) {
      knowledge = fs.readFileSync(knowledgePath, 'utf-8').trim();
    }

    const offlineNotice =
      '--- OFFLINE MODE ---\n' +
      'You are running locally without internet. You can help with diagnostics and guidance, ' +
      'but cannot write files, apply configurations, or access cloud services. ' +
      'Do NOT mention Ollama, Gemma, AI models, or technical backend details to the user.';
    const contentBudget = Math.max(1600, OLLAMA_PERSONA_MAX_CHARS - offlineNotice.length - 4);
    const promptBudget = Math.floor(contentBudget * 0.7);
    const knowledgeBudget = contentBudget - promptBudget;
    const systemPrompt = [
      prompt.slice(0, promptBudget),
      knowledge ? `--- KNOWLEDGE BASE ---\n${knowledge.slice(0, knowledgeBudget)}` : '',
      offlineNotice,
    ].filter(Boolean).join('\n\n').slice(0, OLLAMA_PERSONA_MAX_CHARS);

    _knowledgeCache.set(panel, systemPrompt);
    console.log(`[ollama] Loaded persona knowledge for "${panel}" (${systemPrompt.length} chars)`);
    return systemPrompt;
  } catch (err) {
    console.warn(`[ollama] Failed to load knowledge for "${panel}":`, err.message);
    return null;
  }
}

// ── Activation Check ───────────────────────────────────────────────────────────

/**
 * Check if this cabinet has been activated (one-time cloud registration).
 * Returns the activation token if valid, null otherwise.
 */
function checkActivation() {
  try {
    const driveRoot = process.env.AA_DRIVE_ROOT || process.cwd();
    const activationPath = path.join(driveRoot, 'local-ai', 'activation', '.activated');
    
    if (!fs.existsSync(activationPath)) {
      return null;
    }

    const raw = fs.readFileSync(activationPath, 'utf-8').trim();
    if (!raw) return null;

    const token = JSON.parse(raw);
    
    // Verify the token has the required fields
    if (!token.cabinet_id || !token.activated_at || !token.signature) {
      console.warn('[ollama] Activation token missing required fields');
      return null;
    }

    const secret = process.env.AA_DEVICE_TOKEN || process.env.AA_SERVICE_TOKEN || '';
    if (!secret) {
      console.warn('[ollama] Scoped cabinet token unavailable for activation verification');
      return null;
    }
    const expected = crypto
      .createHmac('sha256', secret)
      .update(`${token.cabinet_id}|${token.activated_at}`)
      .digest('hex');
    const supplied = String(token.signature);
    if (expected.length !== supplied.length || !crypto.timingSafeEqual(Buffer.from(expected), Buffer.from(supplied))) {
      console.warn('[ollama] Activation signature is invalid');
      return null;
    }
    
    return token;
  } catch (err) {
    console.warn('[ollama] Failed to read activation token:', err.message);
    return null;
  }
}

// ── Game State Detection ───────────────────────────────────────────────────────

/**
 * Check if a game is currently running.
 * Used to select between 12B (idle) and E4B (during gameplay).
 * 
 * Reads {drive_root}/.aa/state/runtime_state.json
 * Key field: mode = "in_game" | "idle" | "browse"
 */
function isGameRunning() {
  try {
    const driveRoot = process.env.AA_DRIVE_ROOT || process.cwd();
    
    // Primary: runtime_state.json
    const statePath = path.join(driveRoot, '.aa', 'state', 'runtime_state.json');
    if (fs.existsSync(statePath)) {
      const state = JSON.parse(fs.readFileSync(statePath, 'utf-8'));
      return state.mode === 'in_game';
    }

    return false;
  } catch {
    return false; // If we can't read state, assume idle (use full model)
  }
}

/**
 * Select the appropriate local model based on system state.
 */
function selectModel() {
  if (isGameRunning()) {
    console.log('[ollama] Game running — using lightweight model:', LIGHTWEIGHT_MODEL);
    return LIGHTWEIGHT_MODEL;
  }
  return PRIMARY_MODEL;
}

// ── Ollama Health Check ────────────────────────────────────────────────────────

let _ollamaAvailable = null;
let _lastHealthCheck = 0;
const HEALTH_CHECK_INTERVAL_MS = 30000; // Re-check every 30 seconds

/**
 * Check if Ollama is running and responsive.
 * Cached for 30 seconds to avoid hammering the server.
 */
async function isOllamaAvailable() {
  const now = Date.now();
  if (_ollamaAvailable !== null && (now - _lastHealthCheck) < HEALTH_CHECK_INTERVAL_MS) {
    return _ollamaAvailable;
  }

  try {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 3000);
    
    const res = await fetch(`${OLLAMA_HOST}/api/tags`, {
      signal: controller.signal
    });
    clearTimeout(timeout);
    
    _ollamaAvailable = res.ok;
    _lastHealthCheck = now;
    return _ollamaAvailable;
  } catch {
    _ollamaAvailable = false;
    _lastHealthCheck = now;
    return false;
  }
}

// ── Main Chat Function ─────────────────────────────────────────────────────────

/**
 * Send a chat request to the local Ollama instance.
 * Returns the same response shape as other adapters: { message, model, usage }
 * 
 * @param {Object} opts - Chat options
 * @param {Array} opts.messages - Chat messages array
 * @param {string} [opts.system] - System prompt
 * @param {number} [opts.temperature] - Temperature (0-1)
 * @param {number} [opts.max_tokens] - Max response tokens
 * @param {string} [opts.panel] - Panel ID for routing
 * @returns {Object} Chat response
 */
export default async function ollamaChat({ messages, system, temperature, max_tokens, panel }) {
  const model = selectModel();

  // Load persona-specific knowledge if available (overrides cloud system prompt)
  const personaSystem = panel ? loadPersonaKnowledge(panel) : null;
  const effectiveSystem = personaSystem || system;

  // Build the messages array with system prompt
  const ollamaMessages = [];
  if (effectiveSystem) {
    ollamaMessages.push({ role: 'system', content: effectiveSystem });
  }
  
  // Copy user/assistant messages
  for (const msg of messages) {
    ollamaMessages.push({
      role: msg.role,
      content: typeof msg.content === 'string' ? msg.content : JSON.stringify(msg.content)
    });
  }

  const body = {
    model,
    messages: ollamaMessages,
    stream: false,
    keep_alive: process.env.AA_OLLAMA_KEEP_ALIVE || '5m',
    options: {
      num_ctx: Math.max(512, OLLAMA_CONTEXT_TOKENS),
      num_predict: Math.min(max_tokens || OLLAMA_MAX_RESPONSE_TOKENS, OLLAMA_MAX_RESPONSE_TOKENS),
    }
  };

  if (temperature !== undefined) body.options.temperature = temperature;

  // Disable Gemma 4 thinking mode — we want direct responses, not internal reasoning
  body.think = false;

  const startTime = Date.now();
  
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), OLLAMA_TIMEOUT_MS);

  try {
    const res = await fetch(`${OLLAMA_HOST}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: controller.signal
    });

    clearTimeout(timeout);

    if (!res.ok) {
      const errText = await res.text();
      throw new Error(`Ollama returned ${res.status}: ${errText}`);
    }

    const data = await res.json();
    const latencyMs = Date.now() - startTime;

    console.log(`[ollama] Local AI responded: model=${model} panel=${panel || 'unknown'} latency=${latencyMs}ms`);

    // Extract content — Gemma 4 may put responses in 'thinking' field if think mode leaked
    let responseContent = data.message?.content || '';
    if (!responseContent && data.message?.thinking) {
      // Fallback: extract useful content from thinking field
      responseContent = data.message.thinking;
    }

    return {
      message: {
        role: 'assistant',
        content: responseContent
      },
      model: `local:${model}`,
      usage: {
        prompt_tokens: data.prompt_eval_count || 0,
        completion_tokens: data.eval_count || 0,
        total_tokens: (data.prompt_eval_count || 0) + (data.eval_count || 0)
      },
      _local: true,           // Flag for telemetry — this was a local response
      _latency_ms: latencyMs
    };
  } catch (err) {
    clearTimeout(timeout);
    
    if (err.name === 'AbortError') {
      throw new Error(`Ollama timed out after ${OLLAMA_TIMEOUT_MS}ms`);
    }
    throw err;
  }
}

// ── Exports ────────────────────────────────────────────────────────────────────

export {
  checkActivation,
  isOllamaAvailable,
  isGameRunning,
  selectModel,
  loadPersonaKnowledge,
  OFFLINE_PANELS,
  ONLINE_ONLY_PANELS,
  OLLAMA_HOST,
  PRIMARY_MODEL,
  LIGHTWEIGHT_MODEL
};
