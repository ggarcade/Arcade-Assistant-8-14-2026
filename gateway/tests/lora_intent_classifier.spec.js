import { describe, expect, it, jest } from '@jest/globals';

import { createCandidateEnvelope } from '../gems/aa-lora/conversation_engine.js';
import { classifyTurn, LORA_INTENTS } from '../gems/aa-lora/intent_classifier.js';
import { getPlatformMetadata } from '../services/platformResolver.js';

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' }
  });
}

describe('LoRa intent classifier foundation module', () => {
  it('classifies greetings and reset turns before pending state', async () => {
    await expect(classifyTurn('Hi LoRa')).resolves.toMatchObject({ intent: LORA_INTENTS.GREETING });
    await expect(classifyTurn('start over')).resolves.toMatchObject({ intent: LORA_INTENTS.RESET });
  });

  it('keeps count, browse, possession, and launch intents distinct', async () => {
    await expect(classifyTurn('How many football games do you have')).resolves.toMatchObject({
      intent: LORA_INTENTS.COUNT,
      payload: { subject: 'football' }
    });
    await expect(classifyTurn('Tell me all the football games that you have')).resolves.toMatchObject({
      intent: LORA_INTENTS.BROWSE
    });
    await expect(classifyTurn("Don't you have Super Mario Bros")).resolves.toMatchObject({
      intent: LORA_INTENTS.POSSESSION,
      payload: { title: 'Super Mario Bros' }
    });
    await expect(classifyTurn('Launch Galaga arcade')).resolves.toMatchObject({
      intent: LORA_INTENTS.LAUNCH,
      payload: { title: 'Galaga' }
    });
  });

  it('does not treat a leading Super title word as an SNES possession platform hint', async () => {
    const originalFetch = global.fetch;
    global.fetch = jest.fn(async (url) => {
      const parsed = new URL(String(url));
      if (parsed.pathname === '/api/launchbox/platforms') {
        return jsonResponse(['Super Nintendo Entertainment System', 'Nintendo Entertainment System']);
      }
      if (parsed.pathname === '/api/launchbox/platform-aliases') {
        return jsonResponse({ nes: ['Nintendo Entertainment System'] });
      }
      return jsonResponse({}, 404);
    });

    try {
      await getPlatformMetadata('http://classifier-super-title.test');
      await expect(classifyTurn("Don't you have Super Mario Bros")).resolves.toMatchObject({
        intent: LORA_INTENTS.POSSESSION,
        payload: {
          title: 'Super Mario Bros',
          platform: null
        }
      });
    } finally {
      global.fetch = originalFetch;
    }
  });

  it('classifies pending control utterances as refinement answers', async () => {
    const now = Date.now();
    const sessionSnapshot = {
      pendingLaunch: createCandidateEnvelope({
        candidates: [
          { id: 'galaga-arcade', title: 'Galaga', platform: 'Arcade MAME' },
          { id: 'galaga-7800', title: 'Galaga', platform: 'Atari 7800' }
        ],
        createdAt: now
      })
    };

    await expect(classifyTurn('2', sessionSnapshot, { now })).resolves.toMatchObject({
      intent: LORA_INTENTS.REFINEMENT_ANSWER,
      payload: { choice: 2 }
    });
  });

  it('runs pending supersession before ordinary refinement', async () => {
    const now = Date.now();
    const sessionSnapshot = {
      pendingLaunch: createCandidateEnvelope({
        candidates: [{ id: 'galaga-arcade', title: 'Galaga', platform: 'Arcade MAME' }],
        createdAt: now
      })
    };
    const resolverApi = {
      now,
      resolveFreshTitle: async () => ({
        requestedTitle: 'Pac-Man',
        dominant: { id: 'pacman-arcade', title: 'Pac-Man', platform: 'Arcade MAME' },
        confidence: 1
      })
    };

    await expect(classifyTurn('Launch Pac-Man arcade', sessionSnapshot, resolverApi)).resolves.toMatchObject({
      intent: LORA_INTENTS.LAUNCH,
      payload: {
        title: 'Pac-Man',
        supersedesPending: true
      },
      source: 'pending_supersession'
    });
  });

  it('classifies undo phrases outside pending selection as undo', async () => {
    await expect(classifyTurn('wrong game')).resolves.toMatchObject({ intent: LORA_INTENTS.UNDO });
  });

  it('classifies undo phrases in the post-launch window as undo, not refinement', async () => {
    await expect(classifyTurn('wrong game', {
      lastLaunchedAt: Date.now()
    })).resolves.toMatchObject({ intent: LORA_INTENTS.UNDO });
  });
});
