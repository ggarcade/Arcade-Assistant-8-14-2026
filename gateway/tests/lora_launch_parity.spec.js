import { beforeAll, describe, expect, it } from '@jest/globals';

import { classifyTurn, LORA_INTENTS } from '../gems/aa-lora/intent_classifier.js';
import { createCandidateEnvelope } from '../gems/aa-lora/conversation_engine.js';
import { getPlatformMetadata } from '../services/platformResolver.js';

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' }
  });
}

describe('LoRa launch intent parity with the corridor', () => {
  beforeAll(async () => {
    const originalFetch = global.fetch;
    global.fetch = async (url) => {
      const parsed = new URL(String(url));
      if (parsed.pathname === '/api/launchbox/platforms') {
        return jsonResponse([
          'Arcade MAME',
          'Atari 7800',
          'Nintendo Entertainment System',
          'Sega Genesis'
        ]);
      }
      if (parsed.pathname === '/api/launchbox/platform-aliases') {
        return jsonResponse({
          arcade: ['Arcade MAME'],
          mame: ['Arcade MAME'],
          nes: ['Nintendo Entertainment System']
        });
      }
      return jsonResponse({}, 404);
    };

    try {
      await getPlatformMetadata('http://lora-launch-parity.test');
    } finally {
      global.fetch = originalFetch;
    }
  });

  it.each([
    ['bare launch command', 'Launch Football Champ', 'Football Champ'],
    ['explicit arcade title', 'Launch Galaga Arcade', 'Galaga'],
    ['modal launch command', 'could you launch Pac-Man arcade', 'Pac-Man'],
    ['modal play command', 'can you play Donkey Kong arcade', 'Donkey Kong'],
    ['desire launch command', 'I would like to launch Galaga arcade version', 'Galaga'],
    ['desire play command', 'I want to play 88 games', '88 games'],
    ['spoken want command', 'Want to play Galaga', 'Galaga'],
    ['gratitude-prefixed fresh title', 'That was awesome now I want to play Pac-Man', 'Pac-Man'],
    ['mood command', "I'm in the mood for Pac-Man", 'Pac-Man'],
    ['how-about command', 'How about Pac-Man', 'Pac-Man'],
    ['title plus platform cold follow-up', 'galaga arcade', 'Galaga'],
    ['wrong-platform cold follow-up', 'Techno Bowl arcade', 'Tecmo Bowl']
  ])('classifies %s as launch', async (_label, text, expectedTitle) => {
    const verdict = await classifyTurn(text);

    expect(verdict.intent).toBe(LORA_INTENTS.LAUNCH);
    expect(verdict.payload.title).toBe(expectedTitle);
  });

  it.each([
    ['general library question', 'What games do you have with Mario?'],
    ['recommendation', 'What should I play?'],
    ['conceptual football request', 'I want to play a football game'],
    ['conceptual pinball request', 'play a pinball game'],
    ['generic retro request', 'I want to play retro games'],
    ['platform browse request', 'I want to launch arcade games'],
    ['platform browse imperative', 'show me arcade games'],
    ['football browse', 'Tell me all the football games that you have'],
    ['football count', 'How many football games do you have'],
    ['football pick', 'Pick a football game for me'],
    ['fresh possession', "Don't you have Super Mario Bros"],
    ['plain chat', 'That was awesome'],
    ['undo phrase', 'wrong game']
  ])('does not classify %s as launch', async (_label, text) => {
    const verdict = await classifyTurn(text);

    expect(verdict.intent).not.toBe(LORA_INTENTS.LAUNCH);
  });

  it('keeps pending controls out of launch classification', async () => {
    const now = Date.now();
    const sessionSnapshot = {
      pendingLaunch: createCandidateEnvelope({
        candidates: [{ id: 'galaga-arcade', title: 'Galaga', platform: 'Arcade MAME' }],
        createdAt: now
      })
    };

    await expect(classifyTurn('yes', sessionSnapshot, { now })).resolves.toMatchObject({
      intent: LORA_INTENTS.REFINEMENT_ANSWER
    });
    await expect(classifyTurn('1', sessionSnapshot, { now })).resolves.toMatchObject({
      intent: LORA_INTENTS.REFINEMENT_ANSWER,
      payload: { choice: 1 }
    });
  });
});
