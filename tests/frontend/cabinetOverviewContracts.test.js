import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from '@jest/globals';

const __filename = fileURLToPath(import.meta.url);
const repoRoot = path.resolve(path.dirname(__filename), '..', '..');

function readSource(...segments) {
  return fs.readFileSync(path.join(repoRoot, ...segments), 'utf8');
}

describe('Doc cabinet overview frontend contract', () => {
  const api = readSource('frontend', 'src', 'services', 'systemHealthApi.js');
  const panel = readSource('frontend', 'src', 'panels', 'system-health', 'SystemHealthPanel.jsx');
  const context = readSource('frontend', 'src', 'panels', 'system-health', 'docContextAssembler.js');
  const css = readSource('frontend', 'src', 'panels', 'system-health', 'system-health.css');

  it('uses the read-only cabinet overview endpoint', () => {
    expect(api).toContain('getCabinetOverview');
    expect(api).toContain('/cabinet-overview');
    expect(context).toContain('/cabinet-overview');
    expect(context).toContain('golden_drive_warnings');
    expect(context).toContain('validation_summary');
  });

  it('renders a compact Cabinet Status strip with owner routing', () => {
    expect(panel).toContain('Cabinet Status');
    expect(panel).toContain('doc-cabinet-overview');
    expect(panel).toContain('handleOpenOwnerPanel');
    expect(panel).toContain('/assistants?agent=');
    expect(panel).toContain('Physical Validation');
    expect(panel).toContain('buildCabinetValidationSummary');
    expect(css).toContain('.doc-cabinet-overview__issue');
    expect(css).toContain('.doc-cabinet-overview__validation');
  });

  it('does not expose repair buttons or voice-write shortcuts from overview UI', () => {
    const overviewSection = panel.slice(panel.indexOf('doc-cabinet-overview'), panel.indexOf('{/* Status Cards */}'));
    expect(overviewSection).not.toMatch(/repair/i);
    expect(overviewSection).not.toMatch(/apply/i);
    expect(overviewSection).not.toMatch(/x-turn-mode.*voice/i);
  });
});
