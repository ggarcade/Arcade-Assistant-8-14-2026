import fs from 'fs';
import { hasSupabaseProxyAuthConfig } from './lib/supabaseProxyAuth.js';
import path from 'path';
import { fileURLToPath } from 'url';
import { getDriveRoot, getManifestPath, getRuntimePaths, warnIfManifestMissing } from './utils/driveDetection.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Startup state tracking - used to suppress noisy logs during backend startup
export const startupState = {
  backendReady: false,
  backendReachable: false,
  backendStatus: 'starting',
  backendStartupError: null,
  startedAt: Date.now(),
  gracePeriodMs: 180000,  // 3 minutes — gives LaunchBox XML, Dewey catalog, and RSS feeds time to fully load
  lastBackendError: null,
  backendErrorCount: 0
};

// Helper to check if we're still in startup grace period
export function inStartupGracePeriod() {
  return !startupState.backendReady && (Date.now() - startupState.startedAt) < startupState.gracePeriodMs;
}

// Helper to log backend connection errors (suppresses duplicates during startup)
export function logBackendError(context, err) {
  const isEconnRefused = err?.cause?.code === 'ECONNREFUSED' || err?.code === 'ECONNREFUSED';

  if (inStartupGracePeriod() && isEconnRefused) {
    // During startup, only log the first ECONNREFUSED and then suppress
    if (startupState.backendErrorCount === 0) {
      console.log(`â³ [${context}] Waiting for backend to start...`);
    }
    startupState.backendErrorCount++;
    return; // Suppress the full stack trace
  }

  // After grace period or for non-connection errors, log normally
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

  // Optional AI provider keys - log warning if missing but don't block boot
  const optional = ['CLAUDE_API_KEY', 'ANTHROPIC_API_KEY', 'ELEVENLABS_API_KEY', 'OPENAI_API_KEY'];
  const missingOptional = optional.filter(env => !process.env[env]);
  if (missingOptional.length > 0 && !hasSupabaseProxyAuthConfig()) {
    console.log(`âš ï¸  Optional AI provider keys not configured: ${missingOptional.join(', ')}`);
    console.log('   AI chat and TTS features will be unavailable until keys are added to .env');
  } else if (missingOptional.length > 0) {
    console.log('Scoped cabinet proxy auth is active; direct provider keys are optional.');
  }

  // Validate AA_DRIVE_ROOT exists (warn only, don't block startup)
  const driveRoot = getDriveRoot();
  if (!driveRoot) {
    console.warn('⚠️  AA_DRIVE_ROOT is not set; gateway will continue in demo/read-only mode until configured.');
    return;
  }

  if (!fs.existsSync(driveRoot)) {
    console.warn(`âš ï¸  Configured root does not exist: ${driveRoot}`);
    console.warn('   Some features may not work correctly without access to the drive.');
    return;
  }

  // Validate manifest.json exists and is valid
  const manifestPath = getManifestPath(driveRoot);
  if (!fs.existsSync(manifestPath)) {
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

  console.log('âœ… Environment validation passed');
}

export async function initializeApp(app) {
  // Store FastAPI URL in app locals
  app.locals.fastapiUrl = process.env.FASTAPI_URL || 'http://127.0.0.1:8000';
  console.log('[DEBUG] Using FastAPI URL:', app.locals.fastapiUrl);

  // Store other config
  app.locals.driveRoot = getDriveRoot();
  app.locals.runtimePaths = getRuntimePaths(app.locals.driveRoot);
  app.locals.isDevelopment = process.env.NODE_ENV === 'development';
  if (!app.locals.driveRoot) {
    console.warn('⚠️  Gateway initialized without AA_DRIVE_ROOT; cabinet file-backed features stay in demo/read-only mode.');
  }

  // Test FastAPI connection
  // WHY(STARTUP-READY-2): this probe had no time bound, so a backend that
  // accepts TCP but answers /health slowly during warmup (5.8s measured on a
  // cold boot) stalled createServer() before server.listen(). Bound the wait;
  // the timeout rejection lands in the existing catch, which already falls
  // back to the non-blocking pollForBackend loop. Promise.race (instead of an
  // abort signal) keeps the fetch call shape unchanged; a raced-out request
  // just resolves harmlessly later.
  try {
    const healthTimeoutMs = Math.max(1000, Number(process.env.AA_GATEWAY_STARTUP_HEALTH_TIMEOUT_MS) || 5000);
    let healthTimer;
    const response = await Promise.race([
      fetch(`${process.env.FASTAPI_URL}/health`),
      new Promise((_, reject) => {
        healthTimer = setTimeout(
          () => reject(new Error(`FastAPI /health did not answer within ${healthTimeoutMs}ms`)),
          healthTimeoutMs
        );
      })
    ]).finally(() => clearTimeout(healthTimer));
    if (!response.ok) {
      throw new Error(`FastAPI health check failed: ${response.status}`);
    }
    const body = await response.json().catch(() => ({}));
    startupState.backendReachable = true;
    if (body.ready === true) {
      startupState.backendReady = true;
      startupState.backendStatus = 'ready';
      console.log('✅ FastAPI connection verified (fully ready)');
    } else {
      startupState.backendStatus = body.status || 'warming_up';
      console.log('⏳ FastAPI reachable but still warming up');
      pollForBackend(app.locals.fastapiUrl);
    }
  } catch (err) {
    console.log(`âš ï¸ FastAPI not available yet (this is normal during startup)`);
    console.log('   Gateway will start anyway and connect when backend is ready');
    pollForBackend(app.locals.fastapiUrl);
  }

  console.log('âœ… Gateway app initialized');
}

function pollForBackend(fastapiUrl, attempt = 0) {
  if (startupState.backendReady) return;

  const maxAttempts = 120; // ~2 minutes with backoff
  const delayMs = Math.min(1000 * Math.pow(1.2, attempt), 5000);

  setTimeout(async () => {
    try {
      const response = await fetch(`${fastapiUrl}/health`);
      if (response.ok) {
        const body = await response.json().catch(() => ({}));
        if (!startupState.backendReachable) {
          startupState.backendReachable = true;
          console.log(`⏳ Backend reachable (warming up...)`);
        }
        if (body.ready === true) {
          startupState.backendReady = true;
          startupState.backendStatus = 'ready';
          const suppressedCount = startupState.backendErrorCount;
          console.log(`✅ Backend fully ready (suppressed ${suppressedCount} startup errors)`);
        } else {
          startupState.backendStatus = body.status || 'warming_up';
          if (body.startup_error) startupState.backendStartupError = body.startup_error;
          if (attempt < maxAttempts) pollForBackend(fastapiUrl, attempt + 1);
        }
      } else {
        if (attempt < maxAttempts) pollForBackend(fastapiUrl, attempt + 1);
      }
    } catch {
      if (attempt < maxAttempts) pollForBackend(fastapiUrl, attempt + 1);
    }
  }, delayMs);
}

/**
 * Check if the backend is fully initialized and ready to handle requests.
 * @returns {boolean}
 */
export function isBackendFullyReady() {
  return startupState.backendReady;
}

/**
 * Check if the backend is at least reachable (TCP up, /health returns 200).
 * @returns {boolean}
 */
export function isBackendReachable() {
  return startupState.backendReachable || startupState.backendReady;
}

/**
 * Get structured backend startup status for route handlers.
 * @returns {{ ready: boolean, reachable: boolean, status: string, error: string|null }}
 */
export function getBackendStartupStatus() {
  return {
    ready: startupState.backendReady,
    reachable: startupState.backendReachable || startupState.backendReady,
    status: startupState.backendReady ? 'ready' : startupState.backendStatus,
    error: startupState.backendStartupError
  };
}
