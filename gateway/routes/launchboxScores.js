import express from 'express';
import {
  injectPlayerIdentity,
  checkScoreDuplicate,
  recordScoreAfterWrite
} from '../middleware/scoringMiddleware.js';
import { resolveRequestDeviceId } from '../utils/cabinetIdentity.js';

const router = express.Router();

// In-memory cache for successful GET responses (by subpath+query).
// Used only to restore friendly 200+{cached:true} on subsequent failure.
const _scoreGetCache = new Map();

async function proxyToBackend(req, res, path, { systemEvent = false } = {}) {
  const isGet = req.method === 'GET';
  const cacheKey = isGet ? path : null;
  const inboundTurnMode = String(req.headers['x-turn-mode'] || '').trim().toLowerCase();

  if (systemEvent && inboundTurnMode && inboundTurnMode !== 'system') {
    res.status(403).json({
      success: false,
      error: 'system_event_required',
      message: 'Launch events are accepted only from the cabinet game lifecycle'
    });
    return;
  }

  try {
    const fastapiUrl = req.app.locals.fastapiUrl || 'http://127.0.0.1:8000';
    const url = `${fastapiUrl}/api/local/scorekeeper${path}`;

    const headers = {
      'x-device-id': resolveRequestDeviceId(req) || 'UNPROVISIONED',
      'x-panel': req.headers['x-panel'] || (systemEvent ? 'launchbox' : 'scorekeeper'),
      'x-scope': systemEvent ? 'state' : (req.headers['x-scope'] || 'local'),
      'x-turn-mode': systemEvent ? 'system' : (req.headers['x-turn-mode'] || 'chat'),
      ...(systemEvent ? { 'x-aa-system-origin': 'launchbox-scores' } : {}),
      'content-type': 'application/json'
    };

    const opts = { method: req.method, headers };
    if (req.method !== 'GET' && req.body) {
      opts.body = JSON.stringify(req.body);
    }

    const response = await fetch(url, opts);

    // Robust headers.get for test mocks that may omit headers or the method
    let contentType = '';
    if (response.headers && typeof response.headers.get === 'function') {
      try { contentType = response.headers.get('content-type') || ''; } catch (_) { contentType = ''; }
    }

    res.status(response.status);

    const hasJson = typeof response.json === 'function';
    const treatAsJson = (contentType && contentType.includes('application/json')) || hasJson;
    if (treatAsJson) {
      const data = await response.json();
      if (isGet && response.status >= 200 && response.status < 300 && cacheKey) {
        _scoreGetCache.set(cacheKey, data);
      }
      res.json(data);
    } else if (typeof response.text === 'function') {
      const text = await response.text();
      res.send(text);
    } else {
      res.send('');
    }
  } catch (err) {
    console.error('[scores-proxy] Backend error:', err);
    if (isGet && cacheKey && _scoreGetCache.has(cacheKey)) {
      const cached = _scoreGetCache.get(cacheKey);
      res.status(200).json({ ...cached, cached: true });
      return;
    }
    res.status(503).json({
      success: false,
      error: 'plugin_unavailable',
      message: 'Scorekeeper service temporarily unavailable'
    });
  }
}

router.get('/by-game', async (req, res) => {
  const q = req.originalUrl.split('?')[1] || '';
  return proxyToBackend(req, res, `/by-game?${q}`);
});

router.get('/leaderboard', async (req, res) => {
  const q = req.originalUrl.split('?')[1] || '';
  return proxyToBackend(req, res, `/leaderboard?${q}`);
});

router.post('/submit',
  injectPlayerIdentity,
  checkScoreDuplicate,
  recordScoreAfterWrite,
  async (req, res) => {
    if (req.samPlayer && req.body) {
      const playerName = (req.body.player || '').trim().toLowerCase();
      if (!playerName || ['', '??', '???', 'unknown'].includes(playerName)) {
        req.body.player = req.samPlayer.player_name;
        req.body.player_userId = req.samPlayer.player_id;
        req.body.player_source = req.samPlayer.source;
      }
    }
    return proxyToBackend(req, res, '/submit/apply');
  }
);

router.post('/events/launch-start', async (req, res) => {
  return proxyToBackend(req, res, '/events/launch-start', { systemEvent: true });
});

router.post('/events/launch-end', async (req, res) => {
  return proxyToBackend(req, res, '/events/launch-end', { systemEvent: true });
});

export default router;
