function hasConfiguredValue(value) {
  const normalized = String(value ?? '').trim();
  return normalized !== '' && normalized.toLowerCase() !== 'placeholder-boot-only';
}

export function looksLikeJwt(value) {
  const normalized = String(value ?? '').trim();
  const parts = normalized.split('.');
  return parts.length === 3 && parts[0].startsWith('eyJ');
}

export function getSupabaseServiceKey() {
  return process.env.SUPABASE_SERVICE_ROLE_KEY || process.env.SUPABASE_SERVICE_KEY || '';
}

export function hasSupabaseProxyAuthConfig() {
  const serviceKey = getSupabaseServiceKey();
  if (!hasConfiguredValue(process.env.SUPABASE_URL) || !hasConfiguredValue(serviceKey)) {
    return false;
  }
  return looksLikeJwt(serviceKey) || looksLikeJwt(process.env.SUPABASE_ANON_KEY);
}

export function buildSupabaseProxyHeaders(extraHeaders = {}) {
  const serviceKey = getSupabaseServiceKey();
  const anonKey = process.env.SUPABASE_ANON_KEY || '';
  const deviceId = process.env.AA_DEVICE_ID || process.env.AA_CABINET_ID || '';

  if (!hasConfiguredValue(serviceKey)) {
    throw new Error('Supabase proxy service key is not configured');
  }

  const bearerKey = looksLikeJwt(serviceKey) ? serviceKey : anonKey;
  if (!looksLikeJwt(bearerKey)) {
    throw new Error('Supabase anon JWT is required when using an opaque service key');
  }

  return {
    ...extraHeaders,
    apikey: serviceKey,
    Authorization: `Bearer ${bearerKey}`,
    ...(deviceId ? { 'x-device-id': deviceId } : {}),
  };
}

export function buildSupabaseRestHeaders(extraHeaders = {}) {
  const serviceKey = getSupabaseServiceKey();
  const deviceId = process.env.AA_DEVICE_ID || process.env.AA_CABINET_ID || '';

  if (!hasConfiguredValue(serviceKey)) {
    throw new Error('Supabase REST service key is not configured');
  }

  return {
    ...extraHeaders,
    apikey: serviceKey,
    // WHY(LORA-SONNET5-CONFIG): panel_config is RLS-protected; using the anon
    // JWT bearer with an opaque service key can make the real fleet row invisible.
    Authorization: `Bearer ${serviceKey}`,
    ...(deviceId ? { 'x-device-id': deviceId } : {}),
  };
}
