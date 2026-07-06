import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { getDriveRoot, getManifestPath, getRuntimePaths, warnIfManifestMissing } from './utils/driveDetection.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Startup state tracking - used to suppress noisy logs during backend startup.
export const startupState = {
  backendReady: false,
  backendReachable: false,
  backendStatus: 'starting',
  backendStartupError: null,
  startedAt: Date.now(),
  gracePeriodMs: 90000,
  lastBackendError: null,
  backendErrorCount: 0
};

function applyBackendHealth(body = {}) {
  const ready = body?.ready === true;
  startupState.backendReachable = true;
  startupState.backendReady = ready;
  startupState.backendStatus = ready
    ? 'ready'
    : (typeof body?.status === 'string' && body.status.trim() ? body.status.trim() : 'warming_up');
  startupState.backendStartupError = startupState.backendStatus === 'error'
    ? (body?.startup_error || body?.error || 'Backend startup failed')
    : null;
  startupState.lastBackendError = startupState.backendStartupError;
}

function applyBackendUnavailable(err) {
  startupState.backendReady = false;
  startupState.backendReachable = false;
  startupState.backendStatus = 'unreachable';
  startupState.backendStartupError = null;
  startupState.lastBackendError = err?.message || String(err || 'Backend unavailable');
}

// Helper to check if we're still in startup grace period.
export function inStartupGracePeriod() {
  return !startupState.backendReady && (Date.now() - startupState.startedAt) < startupState.gracePeriodMs;
}

/**
 * Check if the backend is fully initialized and ready to handle requests.
 * Route handlers should use this to distinguish warmup from normal traffic.
 * @returns {boolean}
 */
export function isBackendFullyReady() {
  return startupState.backendReady;
}

/**
 * Check if the backend is reachable, even if it is still warming up.
 * @returns {boolean}
 */
export function isBackendReachable() {
  return startupState.backendReachable || startupState.backendReady;
}

export function getBackendStartupStatus() {
  return {
    ready: isBackendFullyReady(),
    reachable: isBackendReachable(),
    status: startupState.backendStatus,
    startupError: startupState.backendStartupError,
    elapsedSeconds: Math.max(0, Math.round((Date.now() - startupState.startedAt) / 1000)),
    gracePeriodMs: startupState.gracePeriodMs,
    inGracePeriod: inStartupGracePeriod()
  };
}

export function isDemoModeAllowed() {
  return ['1', 'true', 'yes', 'on'].includes(String(process.env.AA_ALLOW_DEMO_MODE || '').trim().toLowerCase());
}

// Helper to log backend connection errors (suppresses duplicates during startup).
export function logBackendError(context, err) {
  const isEconnRefused = err?.cause?.code === 'ECONNREFUSED' || err?.code === 'ECONNREFUSED';

  if (inStartupGracePeriod() && isEconnRefused) {
    if (startupState.backendErrorCount === 0) {
      console.log(`[${context}] Waiting for backend to start...`);
    }
    startupState.backendErrorCount++;
    return;
  }

  console.error(`[${context}] Error:`, err?.message || err);
}

export async function validateEnvironment() {
  const required = [
    'PORT',
    'FASTAPI_URL'
  ];

  const missing = required.filter(env => !process.env[env]);

  if (missing.length > 0) {
    throw new Error(`Missing required environment variables: ${missing.join(', ')}`);
  }

  // Optional AI provider keys - log warning if missing but don't block boot.
  const optional = ['CLAUDE_API_KEY', 'ANTHROPIC_API_KEY', 'ELEVENLABS_API_KEY', 'OPENAI_API_KEY'];
  const missingOptional = optional.filter(env => !process.env[env]);
  if (missingOptional.length > 0) {
    console.log(`Optional AI provider keys not configured: ${missingOptional.join(', ')}`);
    console.log('   AI chat and TTS features will be unavailable until keys are added to .env');
  }

  // Validate AA_DRIVE_ROOT exists. Appliance startup is fail-loud unless
  // demo mode is explicitly requested.
  const driveRoot = getDriveRoot();
  if (!driveRoot) {
    if (isDemoModeAllowed()) {
      console.warn('AA_DRIVE_ROOT is not set; AA_ALLOW_DEMO_MODE=1 permits demo/read-only mode.');
      return;
    }
    throw new Error('AA_DRIVE_ROOT is not set. Set AA_ALLOW_DEMO_MODE=1 only for explicit demo/read-only startup.');
  }

  if (!fs.existsSync(driveRoot)) {
    if (isDemoModeAllowed()) {
      console.warn(`Configured root does not exist: ${driveRoot}`);
      console.warn('AA_ALLOW_DEMO_MODE=1 permits demo/read-only mode.');
      return;
    }
    throw new Error(`Configured root does not exist: ${driveRoot}`);
  }

  // Validate manifest.json exists and is valid.
  const manifestPath = getManifestPath(driveRoot);
  if (!fs.existsSync(manifestPath)) {
    if (!isDemoModeAllowed()) {
      throw new Error(`Drive manifest missing at ${manifestPath}`);
    }
    warnIfManifestMissing(driveRoot);
    return;
  }

  try {
    const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
    if (!manifest.sanctioned_paths || !Array.isArray(manifest.sanctioned_paths)) {
      throw new Error('manifest.json missing valid sanctioned_paths array');
    }
  } catch (err) {
    throw new Error(`Invalid manifest.json: ${err.message}`);
  }

  console.log('Environment validation passed');
}

export async function initializeApp(app) {
  // Store FastAPI URL in app locals.
  app.locals.fastapiUrl = process.env.FASTAPI_URL || 'http://127.0.0.1:8000';
  console.log('[DEBUG] Using FastAPI URL:', app.locals.fastapiUrl);

  // Store other config.
  app.locals.driveRoot = getDriveRoot();
  app.locals.runtimePaths = getRuntimePaths(app.locals.driveRoot);
  app.locals.isDevelopment = process.env.NODE_ENV === 'development';
  if (!app.locals.driveRoot) {
    if (!isDemoModeAllowed()) {
      throw new Error('Gateway initialized without AA_DRIVE_ROOT. Set AA_ALLOW_DEMO_MODE=1 only for demo/read-only mode.');
    }
    console.warn('Gateway initialized without AA_DRIVE_ROOT; AA_ALLOW_DEMO_MODE=1 permits demo/read-only mode.');
  }

  // Test FastAPI connection.
  try {
    const response = await fetch(`${app.locals.fastapiUrl}/health`);
    if (!response.ok) {
      throw new Error(`FastAPI health check failed: ${response.status}`);
    }
    const body = await response.json().catch(() => ({}));
    applyBackendHealth(body);
    if (startupState.backendReady) {
      console.log('FastAPI connection verified (fully ready)');
    } else {
      console.log(`FastAPI reachable but still warming up (status=${startupState.backendStatus})`);
      pollForBackend(app.locals.fastapiUrl);
    }
  } catch (err) {
    applyBackendUnavailable(err);
    console.log('FastAPI not available yet (this is normal during startup)');
    console.log('   Gateway will start anyway and connect when backend is ready');
    pollForBackend(app.locals.fastapiUrl);
  }

  console.log('Gateway app initialized');
}

// Background poll for backend to become fully ready (non-blocking).
function pollForBackend(fastapiUrl, attempt = 0) {
  if (startupState.backendReady) return;

  const maxAttempts = 120;
  const delayMs = Math.min(1000 * Math.pow(1.2, attempt), 5000);

  const timer = setTimeout(async () => {
    try {
      const response = await fetch(`${fastapiUrl}/health`);
      if (response.ok) {
        const wasReachable = startupState.backendReachable;
        const wasReady = startupState.backendReady;
        const body = await response.json().catch(() => ({}));
        applyBackendHealth(body);

        if (!wasReachable) {
          console.log(`Backend reachable (status=${startupState.backendStatus})`);
        }

        if (startupState.backendReady && !wasReady) {
          const suppressedCount = startupState.backendErrorCount;
          console.log(`Backend fully ready (suppressed ${suppressedCount} startup errors)`);
        } else if (attempt < maxAttempts) {
          pollForBackend(fastapiUrl, attempt + 1);
        }
      } else {
        startupState.backendReady = false;
        startupState.backendReachable = true;
        startupState.backendStatus = `http_${response.status}`;
        startupState.lastBackendError = `FastAPI health check failed: ${response.status}`;
        if (attempt < maxAttempts) pollForBackend(fastapiUrl, attempt + 1);
      }
    } catch (err) {
      applyBackendUnavailable(err);
      if (attempt < maxAttempts) pollForBackend(fastapiUrl, attempt + 1);
    }
  }, delayMs);

  if (typeof timer.unref === 'function') timer.unref();
}
