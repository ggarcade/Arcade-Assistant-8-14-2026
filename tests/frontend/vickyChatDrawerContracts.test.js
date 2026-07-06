import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from '@jest/globals';

const __filename = fileURLToPath(import.meta.url);
const repoRoot = path.resolve(path.dirname(__filename), '..', '..');
const voicePanel = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'src', 'panels', 'voice', 'VoicePanel.jsx'),
  'utf8',
);
const voiceCss = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'src', 'panels', 'voice', 'voice.css'),
  'utf8',
);

describe('Vicky chat drawer source contracts', () => {
  it("keeps the header chat button as Vicky voice panel's only chat toggle", () => {
    const headerToggleIndex = voicePanel.indexOf('className="chat-toggle-btn"');
    const panelShellEnd = voicePanel.indexOf('</PanelShell>');
    const drawerIndex = voicePanel.indexOf('{/* Vicky AI Chat Sidebar */}');

    expect(headerToggleIndex).toBeGreaterThan(-1);
    expect(panelShellEnd).toBeGreaterThan(headerToggleIndex);
    expect(drawerIndex).toBeGreaterThan(panelShellEnd);
    expect(voicePanel).toContain('setChatOpen(prev => !prev)');
    expect(voicePanel).toContain('aria-pressed={chatOpen}');
    expect(voicePanel).not.toContain('voice-chat-fab');
    expect(voicePanel).not.toContain('vicky-chat-fab');
    expect(voiceCss).not.toContain('voice-chat-fab');
    expect(voiceCss).not.toContain('vicky-chat-fab');
  });

  it('keeps Vicky drawer composer visible below the readiness card', () => {
    const readinessIndex = voicePanel.indexOf('vicky-readiness-card');
    const sidebarIndex = voicePanel.indexOf('<EngineeringBaySidebar');

    expect(readinessIndex).toBeGreaterThan(-1);
    expect(sidebarIndex).toBeGreaterThan(readinessIndex);
    expect(voiceCss).toContain('.eb-chat-drawer .vicky-readiness-card + .eb-sidebar {');
    expect(voiceCss).toContain('flex: 1 1 auto;');
    expect(voiceCss).toContain('height: auto;');
    expect(voiceCss).toContain('min-height: 0;');
    expect(voiceCss).toContain('.eb-chat-drawer .vicky-readiness-card + .eb-sidebar .eb-messages');
  });
});
