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
