import express from 'express';
import { getDriveStatus } from '../utils/driveDetection.js';
import { hasSupabaseProxyAuthConfig } from '../lib/supabaseProxyAuth.js';
import { getVoiceProfiles } from '../lib/ttsVoices.js';
import { getIndexStats } from '../services/launchboxIndex.js';

const router = express.Router();

router.get('/', async (req, res) => {
  try {
    const driveStatus = getDriveStatus();
    const hasDirectTts = Boolean(process.env.ELEVENLABS_API_KEY);
    const hasScopedTtsProxy = hasSupabaseProxyAuthConfig();
    const indexStats = getIndexStats();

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
          available: hasDirectTts || hasScopedTtsProxy,
          provider: hasDirectTts
            ? 'elevenlabs'
            : hasScopedTtsProxy
              ? 'supabase-elevenlabs-proxy'
              : 'unconfigured',
          voices: getVoiceProfiles()
        },
        launchbox_index: {
          ready: indexStats.ready === true,
          source: String(indexStats.source || 'uninitialized'),
          total_entries: Number(indexStats.totalEntries || 0),
          platform_count: Array.isArray(indexStats.platforms) ? indexStats.platforms.length : 0,
          video_files: Number(indexStats.videoManifest?.files || 0),
          backend_library: {}
        },
        plugin_bridge: {
          active: false,
          source: 'unknown',
          startup_service: 'unknown'
        }
      },
      fastapi: {
        url: req.app.locals.fastapiUrl,
        connected: false
      }
    };

    // Test FastAPI connection
    try {
      const fastapiResponse = await fetch(`${req.app.locals.fastapiUrl}/health`);
      if (fastapiResponse.ok) {
        const fastapiHealth = await fastapiResponse.json();
        healthInfo.fastapi.connected = true;
        healthInfo.fastapi.details = fastapiHealth;
        const backendLibrary = fastapiHealth?.library || {};
        const startupService = fastapiHealth?.services?.launchbox_plugin;
        healthInfo.services.launchbox_index.backend_library = backendLibrary;
        healthInfo.services.plugin_bridge = {
          active: backendLibrary?.source === 'plugin_bridge' || startupService === 'ready',
          source: String(backendLibrary?.source || 'unknown'),
          startup_service: typeof startupService === 'string'
            ? startupService
            : String(startupService?.status || 'unknown')
        };
      }
    } catch (err) {
      healthInfo.fastapi.error = err.message;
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
