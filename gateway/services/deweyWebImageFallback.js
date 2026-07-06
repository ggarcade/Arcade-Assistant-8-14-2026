const WEB_IMAGE_CACHE = new Map();
const WIKIMEDIA_API_URL = 'https://commons.wikimedia.org/w/api.php';
const WEB_IMAGE_TIMEOUT_MS = Number.parseInt(process.env.DEWEY_WEB_IMAGE_TIMEOUT_MS || '3500', 10);
const WEB_IMAGE_LIMIT = Number.parseInt(process.env.DEWEY_WEB_IMAGE_LIMIT || '4', 10);

function buildFallbackResult(status, images = [], extra = {}) {
  return {
    status,
    images: Array.isArray(images) ? images : [],
    error: extra.error || null,
    query: extra.query || '',
  };
}

function webFallbackEnabled() {
  return !['0', 'false', 'no', 'off'].includes(String(process.env.DEWEY_WEB_IMAGE_FALLBACK || '1').toLowerCase());
}

function mediaTypeToQueryTerm(mediaType = '') {
  const normalized = String(mediaType || '').toLowerCase();
  if (normalized.includes('control')) return 'control panel';
  if (normalized.includes('marquee')) return 'marquee';
  if (normalized.includes('side')) return 'side art';
  if (normalized.includes('flyer') || normalized.includes('advertisement')) return 'flyer';
  if (normalized.includes('logo')) return 'logo';
  if (normalized.includes('title')) return 'title screen';
  if (normalized.includes('gameplay') || normalized.includes('screenshot')) return 'screenshot';
  if (normalized.includes('cabinet')) return 'arcade cabinet';
  return 'arcade cabinet';
}

function buildWebImageQuery({ title, mediaType, query }) {
  const subject = String(title || '').trim() || String(query || '').trim();
  const visual = mediaTypeToQueryTerm(mediaType || query);
  if (!subject) return '';
  return `${subject} ${visual}`.replace(/\s+/g, ' ').trim();
}

function logWebFallbackWarning(reason, context = {}, detail = {}) {
  console.warn('[Dewey Web Image] Fallback unavailable:', {
    reason,
    title: context.title || '',
    mediaType: context.mediaType || '',
    query: context.query || '',
    url: context.url || '',
    ...detail,
  });
}

function classifyFetchError(error) {
  if (error?.name === 'AbortError') return 'timeout';
  if (error instanceof SyntaxError) return 'parse';
  return 'network';
}

async function fetchJsonWithTimeout(url, timeoutMs, context = {}) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(url, {
      signal: controller.signal,
      headers: {
        'User-Agent': 'ArcadeAssistant/1.0 (Dewey controlled cabinet media fallback)',
        'Accept': 'application/json',
      },
    });
    if (!response.ok) {
      const message = response.statusText || `HTTP ${response.status}`;
      logWebFallbackWarning('http', context, { status: response.status, message });
      return {
        status: 'unavailable',
        data: null,
        error: { type: 'http', status: response.status, message },
      };
    }
    try {
      return {
        status: 'ok',
        data: await response.json(),
        error: null,
      };
    } catch (error) {
      logWebFallbackWarning('parse', context, { message: error?.message || String(error) });
      return {
        status: 'unavailable',
        data: null,
        error: { type: 'parse', message: error?.message || String(error) },
      };
    }
  } catch (error) {
    const type = classifyFetchError(error);
    logWebFallbackWarning(type, context, { message: error?.message || String(error) });
    return {
      status: 'unavailable',
      data: null,
      error: { type, message: error?.message || String(error) },
    };
  } finally {
    clearTimeout(timeout);
  }
}

function decodeHtml(value = '') {
  return String(value || '')
    .replace(/&amp;/g, '&')
    .replace(/&quot;/g, '"')
    .replace(/&#039;/g, "'")
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/<[^>]+>/g, '')
    .trim();
}

function normalizeCommonsImage(page, mediaType) {
  const info = Array.isArray(page?.imageinfo) ? page.imageinfo[0] : null;
  const url = info?.thumburl || info?.url || '';
  const mime = String(info?.thumbmime || info?.mime || '').toLowerCase();
  if (!url || !mime.startsWith('image/')) return null;
  if (mime.includes('svg')) return null;

  const metadata = info?.extmetadata || {};
  const credit = decodeHtml(metadata.Artist?.value || metadata.Credit?.value || '');
  const license = decodeHtml(metadata.LicenseShortName?.value || metadata.License?.value || '');

  return {
    url,
    thumbnail: info?.thumburl || url,
    type: mediaTypeToQueryTerm(mediaType),
    folder: 'Controlled Web Image',
    platform: 'Web',
    source: 'web',
    sourceProvider: 'wikimedia',
    sourceLabel: 'from the web',
    provider: 'wikimedia',
    providerTitle: page?.title || '',
    sourceUrl: info?.descriptionurl || `https://commons.wikimedia.org/wiki/${encodeURIComponent(page?.title || '')}`,
    credit: [credit, license].filter(Boolean).join(' | '),
    kind: 'image',
  };
}

export async function resolveControlledWebImages({ title = '', mediaType = '', query = '', limit = WEB_IMAGE_LIMIT } = {}) {
  if (!webFallbackEnabled()) return buildFallbackResult('disabled');

  const search = buildWebImageQuery({ title, mediaType, query });
  if (!search) return buildFallbackResult('miss');

  const cacheKey = `${search.toLowerCase()}::${limit}`;
  if (WEB_IMAGE_CACHE.has(cacheKey)) return WEB_IMAGE_CACHE.get(cacheKey);

  const params = new URLSearchParams({
    action: 'query',
    generator: 'search',
    gsrnamespace: '6',
    gsrlimit: String(Math.max(limit * 3, 8)),
    gsrsearch: search,
    prop: 'imageinfo',
    iiprop: 'url|mime|extmetadata',
    iiurlwidth: '900',
    format: 'json',
    origin: '*',
  });
  const url = `${WIKIMEDIA_API_URL}?${params.toString()}`;
  const fetchResult = await fetchJsonWithTimeout(url, WEB_IMAGE_TIMEOUT_MS, {
    title,
    mediaType,
    query: search,
    url,
  });
  if (fetchResult.status === 'unavailable') {
    return buildFallbackResult('unavailable', [], { error: fetchResult.error, query: search });
  }

  const data = fetchResult.data;
  const pages = Object.values(data?.query?.pages || {});
  const images = [];
  const seen = new Set();

  for (const page of pages) {
    const image = normalizeCommonsImage(page, mediaType || query);
    if (!image?.url || seen.has(image.url)) continue;
    seen.add(image.url);
    images.push(image);
    if (images.length >= limit) break;
  }

  const result = buildFallbackResult(images.length ? 'ok' : 'miss', images, { query: search });
  WEB_IMAGE_CACHE.set(cacheKey, result);
  return result;
}
