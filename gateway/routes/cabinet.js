/**
 * Cabinet Config API Routes
 * Part of: Phase 5.5 - Dynamic Config Exposure
 *
 * Exposes cabinet configuration to the frontend, including:
 * - num_players (from remote_config.js / Supabase)
 * - LED channel mapping status
 * - Wiring wizard state
 */

import express from 'express';
import { getConfig } from '../services/remote_config.js';
import wizard, { getLedChannelsPath } from '../services/wiring_wizard.js';
import { resolveRequestDeviceId } from '../utils/cabinetIdentity.js';
import fs from 'fs';

const router = express.Router();
let speakingModeActive = false;
const isSpeakingLightEnabled = () => (
    ['1', 'true', 'yes', 'on'].includes(
        String(process.env.AA_TTS_SPEAKING_LIGHT_ENABLED || '').trim().toLowerCase()
    )
);

router.get('/config', async (req, res) => {
    try {
        const deviceId = resolveRequestDeviceId(req) || 'UNPROVISIONED';
        const config = await getConfig(deviceId);
        const ledChannelsPath = getLedChannelsPath();
        const ledChannelsExists = fs.existsSync(ledChannelsPath);
        const wizardState = wizard.getState();

        res.json({
            success: true,
            config: {
                num_players: config.num_players || 2,
                device_id: deviceId,
                model: config.model,
                fallback_models: config.fallback_models,
                feature_flags: config.feature_flags || {}
            },
            led: {
                channels_path: ledChannelsPath,
                channels_exists: ledChannelsExists,
                wizard_active: wizardState.isActive,
                wizard_session: wizardState.sessionId
            }
        });

    } catch (error) {
        console.error('[cabinet-config] Error fetching config:', error);
        res.status(500).json({
            success: false,
            error: error.message,
            config: {
                num_players: 2,
                device_id: resolveRequestDeviceId(req) || 'UNPROVISIONED'
            }
        });
    }
});

router.get('/num_players', async (req, res) => {
    try {
        const deviceId = resolveRequestDeviceId(req) || 'UNPROVISIONED';
        const config = await getConfig(deviceId);

        res.json({
            num_players: config.num_players || 2
        });

    } catch (error) {
        res.json({
            num_players: 2
        });
    }
});

router.post('/wizard/start', async (req, res) => {
    try {
        const { buttons, numPlayers } = req.body || {};
        const result = await wizard.start({ buttons, numPlayers });

        if (result.error) {
            return res.status(400).json({ success: false, error: result.error, ...result });
        }

        res.json({ success: true, ...result });

    } catch (error) {
        res.status(500).json({ success: false, error: error.message });
    }
});

router.post('/wizard/blink', async (req, res) => {
    try {
        const result = await wizard.blinkNext();

        if (result.error) {
            return res.status(400).json({ success: false, ...result });
        }

        res.json({ success: true, ...result });

    } catch (error) {
        res.status(500).json({ success: false, error: error.message });
    }
});

router.post('/wizard/map', (req, res) => {
    try {
        const { buttonId, portOverride } = req.body || {};

        if (!buttonId) {
            return res.status(400).json({ success: false, error: 'buttonId required' });
        }

        const result = wizard.recordButtonPress(buttonId, portOverride);

        if (result.error) {
            return res.status(400).json({ success: false, ...result });
        }

        res.json({ success: true, ...result });

    } catch (error) {
        res.status(500).json({ success: false, error: error.message });
    }
});

router.post('/wizard/skip', (req, res) => {
    try {
        const result = wizard.skip();

        if (result.error) {
            return res.status(400).json({ success: false, ...result });
        }

        res.json({ success: true, ...result });

    } catch (error) {
        res.status(500).json({ success: false, error: error.message });
    }
});

router.get('/wizard/state', (req, res) => {
    res.json({
        success: true,
        ...wizard.getState()
    });
});

router.post('/wizard/finish', async (req, res) => {
    try {
        const result = await wizard.finish();

        if (result.error) {
            return res.status(400).json({ success: false, ...result });
        }

        res.json({ success: true, ...result });

    } catch (error) {
        res.status(500).json({ success: false, error: error.message });
    }
});

router.post('/wizard/cancel', (req, res) => {
    try {
        const result = wizard.cancel();
        res.json({ success: true, ...result });
    } catch (error) {
        res.status(500).json({ success: false, error: error.message });
    }
});

router.get('/wizard/speaking', (req, res) => {
    res.json({ success: true, speaking: speakingModeActive });
});

router.post('/lighting/speaking', async (req, res) => {
    const enabled = Boolean(req.body?.enabled);
    if (!isSpeakingLightEnabled()) {
        speakingModeActive = false;
        return res.json({
            success: true,
            status: 'disabled',
            speaking: false,
            authority: 'gateway',
            effect: 'disabled',
            hardware_effects: false
        });
    }
    if (!enabled && !speakingModeActive) {
        return res.json({
            success: true,
            status: 'idle',
            speaking: false,
            authority: 'commercial_ledblinky',
            effect: 'none',
            hardware_effects: false
        });
    }
    try {
        const backendBase = String(
            req.app?.locals?.fastapiUrl
            || process.env.FASTAPI_URL
            || 'http://127.0.0.1:8000'
        ).replace(/\/+$/, '');
        const endpoint = enabled
            ? '/api/local/led/pattern/run'
            : '/api/local/led/pattern/clear';
        const upstream = await fetch(`${backendBase}${endpoint}`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'x-device-id': resolveRequestDeviceId(req) || 'UNPROVISIONED',
                'x-panel': 'voice',
                'x-scope': 'state',
                ...(req.headers['x-corr-id']
                    ? { 'x-corr-id': String(req.headers['x-corr-id']) }
                    : {})
            },
            ...(enabled
                ? { body: JSON.stringify({ pattern: 'breathe', params: { source: 'tts' } }) }
                : {})
        });
        const payload = await upstream.json().catch(() => ({}));
        if (!upstream.ok) {
            const detail = typeof payload?.detail === 'string'
                ? payload.detail
                : payload?.detail?.message || payload?.error || payload?.message;
            return res.status(502).json({
                success: false,
                status: 'blocked',
                speaking: speakingModeActive,
                authority: 'commercial_ledblinky',
                error: detail || `Commercial LEDBlinky rejected the speaking effect (${upstream.status})`
            });
        }
        speakingModeActive = enabled;
        return res.json({
            success: true,
            speaking: speakingModeActive,
            authority: 'commercial_ledblinky',
            effect: enabled ? 'breathe' : 'clear',
            hardware_effects: true,
            upstream: payload
        });
    } catch (error) {
        return res.status(502).json({
            success: false,
            status: 'error',
            speaking: speakingModeActive,
            authority: 'commercial_ledblinky',
            error: error?.message || 'Commercial LEDBlinky speaking effect is unavailable'
        });
    }
});

export default router;
