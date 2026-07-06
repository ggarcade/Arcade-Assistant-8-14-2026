import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from '@jest/globals';

const __filename = fileURLToPath(import.meta.url);
const repoRoot = path.resolve(path.dirname(__filename), '..', '..');

const electronMainSource = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'electron', 'main.cjs'),
  'utf8',
);
const startScriptSource = fs.readFileSync(
  path.join(repoRoot, 'start-aa.bat'),
  'utf8',
);

function sourceBetween(source, startMarker, endMarker) {
  const start = source.indexOf(startMarker);
  const end = source.indexOf(endMarker, start + startMarker.length);
  expect(start).toBeGreaterThanOrEqual(0);
  expect(end).toBeGreaterThan(start);
  return source.slice(start, end);
}

const loraWindowSource = sourceBetween(
  electronMainSource,
  'function createLoraWindow()',
  'function registerLoraDisplayListeners()',
);
const loraDisplaySource = sourceBetween(
  electronMainSource,
  'function getLoraDisplay()',
  'function applyLoraBounds()',
);

describe('Electron sidecar persistent window contracts', () => {
  it('keeps Electron window state per assistant while hotkey bridge state stays shared', () => {
    expect(electronMainSource).toContain('const windows = {');
    expect(electronMainSource).toContain('dewey: {');
    expect(electronMainSource).toContain('lora: {');
    expect(electronMainSource).toContain('let lastGlobalShortcutAt = 0;');
    expect(electronMainSource).toContain('let lastBackendWsAt = 0;');
    expect(electronMainSource).not.toMatch(/\nlet win = null;/);
    expect(electronMainSource).not.toMatch(/\nlet isVisible = false;/);
    expect(electronMainSource).not.toMatch(/\nlet isExpanded = false;/);
    expect(electronMainSource).not.toMatch(/\nlet pendingShowTimer = null;/);
  });

  it('loads the full Arcade Assistant persona chooser (all 9 panels), not a single agent', () => {
    // WHY: bare /assistants renders the 9-card chooser grid. Adding ?agent=X
    // would skip straight to one panel and hide the other 8 (regression).
    const loraUrlLine = "const LORA_URL = 'http://127.0.0.1:8787/assistants';";
    expect(electronMainSource).toContain(loraUrlLine);
    expect(loraUrlLine).not.toContain('mode=overlay');
    expect(loraUrlLine).not.toContain('?agent=');
    expect(loraWindowSource).toContain('state.win.loadURL(LORA_URL)');
  });

  it('creates LoRa as a normal persistent app window, not a Dewey overlay clone', () => {
    expect(loraWindowSource).toContain('frame: true');
    expect(loraWindowSource).toContain('transparent: false');
    expect(loraWindowSource).toContain('alwaysOnTop: false');
    expect(loraWindowSource).toContain('skipTaskbar: false');
    expect(loraWindowSource).toContain('resizable: true');
    expect(loraWindowSource).toContain('hasShadow: true');
    expect(loraWindowSource).toContain('opacity: 1.0');
    expect(loraWindowSource).toContain('show: false');
    expect(loraWindowSource).toContain('backgroundThrottling: false');
    expect(loraWindowSource).not.toContain('setAlwaysOnTop');
    expect(loraWindowSource).not.toContain('setIgnoreMouseEvents');
    expect(loraWindowSource).not.toContain('setVisibleOnAllWorkspaces');
    expect(loraWindowSource).not.toContain('setFullScreen');
  });

  it('targets LoRa to a work-area display with an explicit AA_LORA_DISPLAY override', () => {
    expect(loraDisplaySource).toContain('process.env.AA_LORA_DISPLAY');
    expect(loraDisplaySource).toContain("process.env.AA_LORA_DISPLAY || '0'");
    expect(loraDisplaySource).toContain('screen.getAllDisplays()');
    expect(loraDisplaySource).toContain('screen.getPrimaryDisplay()');
    expect(loraDisplaySource).toContain('Invalid AA_LORA_DISPLAY');
    expect(electronMainSource).toContain('const area = getLoraDisplay().workArea');
    expect(electronMainSource).toContain('state.win.setBounds({ x: area.x, y: area.y, width: area.width, height: area.height }, true)');
  });

  it('shows LoRa only after the first successful load and retries failed top-level loads', () => {
    expect(loraWindowSource).toContain('did-finish-load');
    expect(loraWindowSource).toContain('if (didShowInitialLoad) return');
    expect(loraWindowSource).toContain('state.win.show()');
    expect(loraWindowSource).toContain('state.isVisible = true');
    expect(loraWindowSource).toContain('did-fail-load');
    expect(loraWindowSource).toContain('if (isMainFrame === false) return');
    expect(loraWindowSource).toContain('[LoRa] Load failed:');
    expect(loraWindowSource).toContain('state.win.loadURL(LORA_URL)');
    expect(loraWindowSource).toContain('}, 3000)');
  });

  it('keeps LoRa bounds current when Windows display topology changes', () => {
    expect(electronMainSource).toContain("screen.on('display-metrics-changed', applyLoraBounds)");
    expect(electronMainSource).toContain("screen.on('display-added', applyLoraBounds)");
    expect(electronMainSource).toContain("screen.on('display-removed', applyLoraBounds)");
    expect(electronMainSource).toContain('registerLoraDisplayListeners()');
  });

  it('removes the throwaway browser tab from the production launcher', () => {
    expect(startScriptSource).toContain('call :ensure_dewey_overlay');
    expect(startScriptSource).toContain('echo [INFO] Arcade Assistant window hosted by Electron sidecar (no browser tab).');
    expect(startScriptSource).not.toContain('echo [INFO] Opening Arcade Assistant UI...');
    expect(startScriptSource).not.toContain('start "" "http://127.0.0.1:8787/assistants"');
  });
});
