/**
 * Gateway-side panel_config resolver
 * Queries Supabase panel_config table for provider/model configuration.
 * 60s cache with graceful .env fallback.
 *
 * Part of: Option A — LoRa panel_config migration (2026-05-07)
 */

import { buildSupabaseProxyHeaders, getSupabaseServiceKey } from '../lib/supabaseProxyAuth.js';

const CACHE_TTL_MS = 60_000;       // Normal cache lifetime
const FALLBACK_TTL_MS = 15_000;    // Shorter cache for .env fallback (retry sooner)
const _cache = new Map();
// Runtime authority is Supabase panel_config plus GEMINI_MODEL; this is only the last-resort hardcoded fallback.
export const DEFAULT_GEMINI_MODEL = 'gemini-3.5-flash';

function _resolveGeminiModel(panel = 'unknown') {
  const envModel = String(process.env.GEMINI_MODEL || '').trim();
  if (envModel) {
    // Env overrides are allowed, but non-fleet values must be visible so model split-brain is not silent.
    if (envModel !== DEFAULT_GEMINI_MODEL) {
      console.warn(
        `[PanelConfig] panel=${panel} using GEMINI_MODEL env override=${envModel}; ` +
        `hardcoded fallback remains ${DEFAULT_GEMINI_MODEL}`
      );
    }
    return { model: envModel, source: 'env' };
  }

  console.warn(
    `[PanelConfig] panel=${panel} using hardcoded model fallback=${DEFAULT_GEMINI_MODEL}; ` +
    'runtime authority missing Supabase panel_config model and GEMINI_MODEL env var'
  );
  return { model: DEFAULT_GEMINI_MODEL, source: 'hardcoded' };
}

export function getGeminiModelFallback(panel = 'unknown') {
  return _resolveGeminiModel(panel);
}

export function getEnvGeminiModel(panel = 'unknown') {
  return getGeminiModelFallback(panel).model;
}

export function getEnvAnthropicModel() {
  return process.env.ANTHROPIC_MODEL || null;
}

/**
 * Query Supabase REST API for panel_config row.
 * Prefers cabinet-specific row over fleet default.
 * @param {string} panel
 * @param {string|null} cabinetId
 * @returns {Promise<object|null>}
 */
async function _queryPanelConfig(panel, cabinetId) {
  const supabaseUrl = process.env.SUPABASE_URL;
  const serviceKey = getSupabaseServiceKey();

  if (!supabaseUrl || !serviceKey) {
    return null;
  }

  const select = 'provider,model,enabled,fallback_provider,fallback_model,cabinet_id';
  let url = `${supabaseUrl}/rest/v1/panel_config?panel=eq.${encodeURIComponent(panel)}&select=${select}`;

  if (cabinetId) {
    // Fetch both cabinet-specific and fleet-default; prefer cabinet-specific
    url += `&or=(cabinet_id.eq.${encodeURIComponent(cabinetId)},cabinet_id.is.null)`;
  } else {
    url += `&cabinet_id=is.null`;
  }

  // cabinet_id DESC NULLS LAST ensures cabinet-specific row sorts first
  url += `&order=cabinet_id.desc.nullslast&limit=1`;

  const response = await fetch(url, {
    method: 'GET',
    headers: {
      ...buildSupabaseProxyHeaders(),
      'Accept': 'application/json',
    },
  });

  if (!response.ok) {
    const errorText = await response.text().catch(() => '');
    throw new Error(`panel_config query HTTP ${response.status}: ${errorText.slice(0, 200)}`);
  }

  const rows = await response.json();
  return Array.isArray(rows) && rows.length > 0 ? rows[0] : null;
}

/**
 * Build fallback config from GEMINI_MODEL, then the hardcoded default if the env var is absent.
 * @param {string} panel
 * @returns {object}
 */
function _envFallback(panel) {
  const resolvedModel = getGeminiModelFallback(panel);
  return {
    provider: 'gemini',
    model: resolvedModel.model,
    enabled: true,
    fallback_provider: null,
    fallback_model: null,
    source: resolvedModel.source === 'hardcoded' ? 'hardcoded-fallback' : 'env-fallback',
  };
}

/**
 * Resolve provider/model for a panel from Supabase panel_config.
 * Cached for CACHE_TTL_MS.  Falls back to .env on any error.
 *
 * @param {string} panel - e.g. 'lora'
 * @param {string|null} cabinetId - device id, or null for fleet default
 * @returns {Promise<{provider:string, model:string, enabled:boolean,
 *           fallback_provider:string|null, fallback_model:string|null, source:string}>}
 */
export async function resolvePanelConfig(panel, cabinetId) {
  const cacheKey = `${panel}::${cabinetId || 'fleet'}`;
  const cached = _cache.get(cacheKey);

  if (cached && Date.now() - cached.ts < cached.ttl) {
    return cached.value;
  }

  try {
    const row = await _queryPanelConfig(panel, cabinetId);

    if (!row) {
      const fb = _envFallback(panel);
      console.log(
        `[PanelConfig] No row for panel=${panel} cabinet=${cabinetId || 'fleet'}, ` +
        `using ${fb.source}: provider=${fb.provider} model=${fb.model}`
      );
      _cache.set(cacheKey, { ts: Date.now(), ttl: FALLBACK_TTL_MS, value: fb });
      return fb;
    }

    const rowModel = typeof row.model === 'string' && row.model.trim()
      ? row.model.trim()
      : getEnvGeminiModel(panel);
    const result = {
      provider: row.provider || 'gemini',
      model: rowModel,
      enabled: row.enabled !== false,
      fallback_provider: row.fallback_provider || null,
      fallback_model: row.fallback_model || null,
      source: 'supabase',
    };

    // Sanitized log — never prints secrets, only provider/model/panel/cabinet
    console.log(
      `[PanelConfig] Resolved panel=${panel} cabinet=${cabinetId || 'fleet'}: ` +
      `provider=${result.provider} model=${result.model} enabled=${result.enabled} source=supabase`
    );

    _cache.set(cacheKey, { ts: Date.now(), ttl: CACHE_TTL_MS, value: result });
    return result;
  } catch (err) {
    console.warn(
      `[PanelConfig] Query failed for panel=${panel}: ${err.message}. Using configured fallback.`
    );
    const fb = _envFallback(panel);
    // Cache with shorter TTL so we retry sooner
    _cache.set(cacheKey, { ts: Date.now(), ttl: FALLBACK_TTL_MS, value: fb });
    return fb;
  }
}

/**
 * Invalidate cached config for a specific panel/cabinet.
 * @param {string} panel
 * @param {string|null} cabinetId
 */
export function invalidateCache(panel, cabinetId) {
  _cache.delete(`${panel}::${cabinetId || 'fleet'}`);
}

/** Invalidate all cached panel configs. */
export function invalidateAllCache() {
  _cache.clear();
}
