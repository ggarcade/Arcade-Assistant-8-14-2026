import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from '@jest/globals';

const __filename = fileURLToPath(import.meta.url);
const repoRoot = path.resolve(path.dirname(__filename), '..', '..');

function readSource(...segments) {
  return fs.readFileSync(path.join(repoRoot, ...segments), 'utf8');
}

describe('Vicky active actor frontend contracts', () => {
  const voicePanel = readSource('frontend', 'src', 'panels', 'voice', 'VoicePanel.jsx');
  const profileClient = readSource('frontend', 'src', 'services', 'profileClient.js');
  const profileContext = readSource('frontend', 'src', 'context', 'ProfileContext.jsx');
  const sidebar = readSource('frontend', 'src', 'panels', '_kit', 'EngineeringBaySidebar.jsx');
  const deweyPanel = readSource('frontend', 'src', 'panels', 'dewey', 'DeweyPanel.jsx');

  it('saves Vicky profile state through the bundled active actor route', () => {
    expect(profileClient).toContain('profile/save-and-broadcast');
    expect(profileClient).toContain('profile/active-actor');
    expect(voicePanel).toContain('saveAndBroadcastProfile');
    expect(voicePanel).not.toContain("fetch(`${GATEWAY}/api/local/profile/primary`");
  });

  it('routes Vicky mic transcripts through the visible sidebar thread as voice turns', () => {
    expect(voicePanel).toContain('onSendRef={vickySendRef}');
    expect(voicePanel).toContain('handleVisibleVoiceTranscript');
    expect(voicePanel).toContain("turnMode: 'voice'");
    expect(sidebar).toContain('options?.turnMode');
    expect(sidebar).toContain('assistantReply');
  });

  it('surfaces Vicky read-only diagnostic readiness in the visible drawer', () => {
    const contextAssembler = readSource('frontend', 'src', 'panels', 'voice', 'vickyContextAssembler.js');
    expect(contextAssembler).toContain('/api/local/vicky/readiness');
    expect(contextAssembler).toContain('/api/local/vicky/diagnose');
    expect(voicePanel).toContain('vicky-readiness-card');
    expect(voicePanel).toContain('diagnosticControlsRef={vickyDiagnosticControlsRef}');
    expect(voicePanel).toContain('isVickyDiagnosticIntent');
  });

  it('loads active actor before legacy profile fallbacks', () => {
    const activeActorIndex = profileContext.indexOf('getActiveActor');
    const primaryIndex = profileContext.indexOf('getPrimaryProfile');
    expect(activeActorIndex).toBeGreaterThan(-1);
    expect(primaryIndex).toBeGreaterThan(activeActorIndex);
    expect(profileContext).toContain('activeActor');
  });

  it('keeps Dewey from persisting active profile identity', () => {
    expect(deweyPanel).toContain('Vicky owns active actor persistence');
    expect(deweyPanel).not.toContain("fetch('/api/local/profile/primary'");
  });
});
