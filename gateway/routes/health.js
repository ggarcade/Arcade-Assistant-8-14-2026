import express from 'express';
import { getDriveStatus } from '../utils/driveDetection.js';
import { getVoiceProfiles } from '../lib/ttsVoices.js';
import { getIndexStats } from '../services/launchboxIndex.js';
import { getEffectiveTtsConfiguration } from './tts.js';

const router = express.Router();

router.get('/', async (req, res) => {
  try {
    const driveStatus = getDriveStatus();
    const ttsConfiguration = getEffectiveTtsConfiguration({
      fastapiUrl: req.app.locals.fastapiUrl
    });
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
          configured: ttsConfiguration.configured,
          available: null,
          status: ttsConfiguration.configured ? 'configured_unverified' : 'unconfigured',
          provider: ttsConfiguration.provider,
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
      const fastapiResponse = req.app.locals.fastapiUrl
        ? await fetch(`${req.app.locals.fastapiUrl}/health`)
        : null;
      if (fastapiResponse?.ok) {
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
