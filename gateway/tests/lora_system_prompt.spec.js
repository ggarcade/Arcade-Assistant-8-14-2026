import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from '@jest/globals';

import { buildSystemPrompt } from '../gems/aa-lora/system_prompt.js';

const __filename = fileURLToPath(import.meta.url);
const repoRoot = path.resolve(path.dirname(__filename), '..', '..');
const staticPrompt = fs.readFileSync(path.join(repoRoot, 'prompts', 'lora.prompt'), 'utf8');

function buildPrompt() {
  return buildSystemPrompt({
    stats: { total_games: 9260, platforms_count: 28, genres_count: 42, is_mock_data: false },
    platformInventory: {
      count: 4,
      platforms: ['Sony Playstation', 'Sega Dreamcast', 'Pinball FX3', 'Sega Naomi']
    }
  }, 'fergdaddy');
}

describe('LoRa arcade host prompt contract', () => {
  it('frames LoRa as an arcade host with a clear purpose', () => {
    const prompt = buildPrompt();

    expect(prompt).toContain('You are LoRa, the Arcade Host');
    expect(prompt).toContain('Get guests into the right game quickly.');
    expect(prompt).toContain('Keep the arcade session moving with one useful next nudge.');
    expect(staticPrompt).toContain('You are LoRa, the Arcade Host');
    expect(staticPrompt).toContain('Make the cabinet feel guided, not mechanical.');
  });

  it('keeps Dewey, Sam, and Daphne boundaries explicit', () => {
    const prompt = buildPrompt();

    expect(prompt).toContain("long-form game lore (that's Dewey's job)");
    expect(prompt).toContain('Sam the ScoreKeeper owns scores, tournaments, and competitive tracking.');
    expect(prompt).toContain('Daphne and American Laser Games are intentionally excluded from normal LoRa shelves');
    expect(staticPrompt).toContain('Daphne and American Laser Games stay in native LaunchBox');
  });

  it('removes old hype and emoji examples that conflict with TTS', () => {
    const prompt = buildPrompt();

    // WHY(LORA-ARCADE-HOST): prompt examples are copied by models, so old emoji-heavy examples regress spoken output.
    expect(prompt).not.toContain('absolute banger');
    expect(prompt).not.toContain('absolute bangers');
    expect(prompt).not.toContain('throw hands');
    expect(prompt).not.toContain('hadoukens');
    expect(prompt).not.toContain('ðŸ');
    expect(prompt).not.toMatch(/[\u{1F1E6}-\u{1FAFF}]/u);
  });

  it('keeps launch tool obligations while making recommendations non-launching by default', () => {
    const prompt = buildPrompt();

    expect(prompt).toContain('To launch a game, you MUST call the launch_game function with the game_id.');
    expect(prompt).toContain('Use get_random_game OR filter by platform if specified, then give one guided pitch');
    expect(prompt).toContain('Want me to launch it?');
  });
});
