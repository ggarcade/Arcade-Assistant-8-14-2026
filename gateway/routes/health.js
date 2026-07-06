import express from 'express';
import { getDriveStatus } from '../utils/driveDetection.js';
import { hasSupabaseProxyAuthConfig } from '../lib/supabaseProxyAuth.js';
import { getVoiceProfiles } from '../lib/ttsVoices.js';
import { getIndexStats } from '../services/launchboxIndex.js';

const router = express.Router();

function hasConfiguredValue(value) {
  const normalized = String(value ?? '').trim();
  return normalized !== '' && normalized.toLowerCase() !== 'placeholder-boot-only';
}

function getLaunchboxIndexHealth() {
  try {
    const stats = getIndexStats();
    const platforms = Array.isArray(stats.platforms) ? stats.platforms : [];
    return {
      ready: Boolean(stats.ready),
      source: stats.source || 'unknown',
      backend_snapshot: stats.backendSnapshot || null,
      error: stats.error || '',
      total_entries: Number(stats.totalEntries || 0),
      platform_count: platforms.length,
      video_files: Number(stats.videoManifest?.files || 0)
    };
  } catch (error) {
    return {
      ready: false,
      error: error?.message || String(error)
    };
  }
}

router.get('/', async (req, res) => {
  try {
    const driveStatus = getDriveStatus();
    const hasElevenLabsKey = hasConfiguredValue(process.env.ELEVENLABS_API_KEY);
    const hasSupabaseTtsProxy = hasSupabaseProxyAuthConfig();
    const ttsAvailable = hasElevenLabsKey || hasSupabaseTtsProxy;
    const ttsProvider = hasElevenLabsKey
      ? 'elevenlabs'
      : hasSupabaseTtsProxy
        ? 'supabase-elevenlabs-proxy'
        : 'unconfigured';

    const healthInfo = {
      status: 'ok',
      gateway: {
        uptime: process.uptime(),
        memory: process.memoryUsage(),
        version: process.version,
        env: process.env.NODE_ENV || 'development'
      },
      drive: driveStatus,
      services: {
        tts: {
          available: ttsAvailable,
          provider: ttsProvider,
          voices: getVoiceProfiles()
        },
        launchbox_index: getLaunchboxIndexHealth()
      },
      fastapi: {
        url: req.app.locals.fastapiUrl,
        connected: false
      }
    };

    // Test FastAPI connection. This route is used by the launcher as the
    // gateway readiness gate, so the backend sub-check must never hang boot.
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);
    try {
      const fastapiResponse = await fetch(`${req.app.locals.fastapiUrl}/health`, {
        signal: controller.signal
      });
      if (fastapiResponse.ok) {
        const fastapiHealth = await fastapiResponse.json();
        healthInfo.fastapi.connected = true;
        healthInfo.fastapi.details = fastapiHealth;
        const backendLibrary = fastapiHealth?.library || {};
        const backendServices = fastapiHealth?.services || {};
        const backendLibrarySource = backendLibrary.source || backendLibrary.cache_source || 'unknown';
        healthInfo.services.launchbox_index.backend_library = {
          loaded: Boolean(backendLibrary.loaded),
          source: backendLibrarySource,
          game_count: Number(backendLibrary.game_count || 0),
          platform_count: Number(backendLibrary.platform_count || 0)
        };
        healthInfo.services.plugin_bridge = {
          active: backendLibrarySource === 'plugin_bridge' || backendLibrarySource === 'plugin_cache',
          source: backendLibrarySource,
          startup_service: String(backendServices.launchbox_plugin || 'unknown')
        };
      }
    } catch (err) {
      healthInfo.fastapi.error = err.name === 'AbortError'
        ? 'FastAPI health check timed out'
        : err.message;
    } finally {
      clearTimeout(timeout);
    }

    res.json(healthInfo);
  } catch (err) {
    res.status(500).json({
      status: 'error',
      error: err.message
    });
  }
});

export default router;
