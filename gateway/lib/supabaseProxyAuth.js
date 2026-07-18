function hasConfiguredValue(value) {
  const normalized = String(value ?? '').trim();
  return normalized !== '' && normalized.toLowerCase() !== 'placeholder-boot-only';
}

export function getSupabasePublishableKey() {
  return process.env.SUPABASE_PUBLISHABLE_KEY || process.env.SUPABASE_ANON_KEY || '';
}

export function getCabinetDeviceToken() {
  return process.env.AA_DEVICE_TOKEN || process.env.AA_SERVICE_TOKEN || '';
}

export function hasSupabaseProxyAuthConfig() {
  const deviceId = process.env.AA_DEVICE_ID || process.env.AA_CABINET_ID || '';
  return hasConfiguredValue(process.env.SUPABASE_URL)
    && hasConfiguredValue(getSupabasePublishableKey())
    && hasConfiguredValue(deviceId)
    && hasConfiguredValue(getCabinetDeviceToken());
}

export function buildSupabaseProxyHeaders(extraHeaders = {}) {
  const publishableKey = getSupabasePublishableKey();
  const deviceId = process.env.AA_DEVICE_ID || process.env.AA_CABINET_ID || '';
  const deviceToken = getCabinetDeviceToken();

  if (!hasConfiguredValue(publishableKey)) {
    throw new Error('Supabase publishable key is not configured');
  }
  if (!hasConfiguredValue(deviceId) || !hasConfiguredValue(deviceToken)) {
    throw new Error('Scoped cabinet identity and token are not configured');
  }

  return {
    ...extraHeaders,
    apikey: publishableKey,
    'x-device-id': deviceId,
    'x-device-token': deviceToken,
  };
}
