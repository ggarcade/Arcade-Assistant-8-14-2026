/*
Arcade Assistant Human Index
Owner: ScoreKeeper Sam / LaunchBox score compatibility surface
Panel: sam
Layer: Node/Express gateway route
Purpose: Gateway bridge for LaunchBox-facing score routes consumed by Sam and
LaunchBox score surfaces while preserving browser-to-gateway mediation.
Owns: /api/launchbox/scores/by-game, /api/launchbox/scores/leaderboard,
/api/launchbox/scores/submit, and launch score event proxying to backend
/api/local/scorekeeper routes.
Does not own: Backend score persistence, frontend panel state, emulator score
extraction, LaunchBox launching, Supabase writes, hardware actions, or AI calls.
Backend targets: /api/local/scorekeeper/by-game, /leaderboard, /submit/apply,
/events/launch-start, and /events/launch-end.
Caller panels: ScoreKeeper Sam frontend client and LaunchBox score surfaces.
Safety: READ_ONLY for by-game and leaderboard; STATE_WRITE for submit and launch
event proxy routes. Route status: LIVE compatibility bridge. Do not add direct
frontend-to-backend bypasses or expand this into plugin-first persistence.
Related files: frontend/src/services/scorekeeperClient.js,
backend/routers/scorekeeper.py, tests/frontend/scorekeeperClient.spec.js.
*/
import express from 'express';
import {
  injectPlayerIdentity,
  checkScoreDuplicate,
  recordScoreAfterWrite
} from '../middleware/scoringMiddleware.js';
import { resolveRequestDeviceId } from '../utils/cabinetIdentity.js';

const router = express.Router();

async function proxyToBackend(req, res, path) {
  try {
    const fastapiUrl = req.app.locals.fastapiUrl || 'http://127.0.0.1:8000';
    const url = `${fastapiUrl}/api/local/scorekeeper${path}`;

    const headers = {
      'x-device-id': resolveRequestDeviceId(req) || 'UNPROVISIONED',
      'x-panel': req.headers['x-panel'] || 'scorekeeper',
      'x-scope': req.headers['x-scope'] || 'state',
      'x-turn-mode': req.headers['x-turn-mode'] || 'chat',
      'content-type': 'application/json'
    };

    const opts = { method: req.method, headers };
    if (req.method !== 'GET' && req.body) {
      opts.body = JSON.stringify(req.body);
    }

    const response = await fetch(url, opts);
    const contentType = response.headers.get('content-type');

    res.status(response.status);

    if (contentType && contentType.includes('application/json')) {
      const data = await response.json();
      res.json(data);
    } else {
      const text = await response.text();
      res.send(text);
    }
  } catch (err) {
    console.error('[scores-proxy] Backend error:', err);
    res.status(503).json({
      success: false,
      error: 'backend_unavailable',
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
  return proxyToBackend(req, res, '/events/launch-start');
});

router.post('/events/launch-end', async (req, res) => {
  return proxyToBackend(req, res, '/events/launch-end');
});

export default router;
