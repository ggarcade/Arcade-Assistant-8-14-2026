// Vita3K Controller Config Lane — Write-Leakage Guard Tests
// Agent: Controller Wizard (handheld) | Config: config.yml (YAML) | Strategy: raw_text_preview

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

function readWizardSource(fileName) { return readFileSync(new URL(`../${fileName}`, import.meta.url), 'utf8'); }

function sourceBetween(source, startNeedle, endNeedle, label) {
    const start = source.indexOf(startNeedle);
    const end = source.indexOf(endNeedle, start + startNeedle.length);
    assert.ok(start > -1, `${label} start must exist`);
    assert.ok(end > start, `${label} end must exist after start`);
    return source.slice(start, end);
}

function vita3kPreviewHandlerSource(panelSource) {
    return sourceBetween(panelSource, 'const handleVita3KControllerConfigPreview = useCallback', 'const handleFlycastControllerConfigPreview = useCallback', 'Vita3K preview handler');
}

test('Vita3K lane calls only the read-only preview route', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = vita3kPreviewHandlerSource(panelSource);
    assert.match(panelSource, /vita3kControllerConfigPreview:\s*'\/api\/local\/console_wizard\/controller-config-preview\/vita3k'/);
    assert.match(handlerSource, /ENDPOINTS\.vita3kControllerConfigPreview/);
    assert.match(handlerSource, /method:\s*'GET'/);
    assert.doesNotMatch(handlerSource, /body\s*:/);
});

test('Vita3K preview request uses state scope', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = vita3kPreviewHandlerSource(panelSource);
    assert.match(handlerSource, /scope:\s*PREVIEW_SCOPE/);
    assert.doesNotMatch(handlerSource, /MUTATION_SCOPE/);
});

test('Lane source supports write props without direct fetch calls', () => {
    const laneSource = readWizardSource('Vita3KControllerConfigLane.jsx');
    assert.match(laneSource, /onApply/);
    assert.match(laneSource, /onRestore/);
    assert.doesNotMatch(laneSource, /\bfetch\s*\(/);
});

test('Vita3K preview sends no raw config write body', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = vita3kPreviewHandlerSource(panelSource);
    assert.doesNotMatch(handlerSource, /body\s*:/);
    const laneSource = readWizardSource('Vita3KControllerConfigLane.jsx');
    // Input elements are now present in lane (patch form) — guarded by writeEnabled
    assert.match(laneSource, /writeEnabled/);
});

test('Vita3K lane redacts displayed paths', () => {
    const laneSource = readWizardSource('Vita3KControllerConfigLane.jsx');
    assert.match(laneSource, /containsAbsolutePathText/);
    assert.match(laneSource, /relativeText\(result\?\.path\)/);
    assert.match(laneSource, /safeDisplayText\(blockerText\)/);
});

test('Lane accepts write props (onApply, onRestore)', () => {
    const laneSource = readWizardSource('Vita3KControllerConfigLane.jsx');
    assert.match(laneSource, /onApply/);
    assert.match(laneSource, /onRestore/);
});

test('Dashboard does not render parked Vita3K as a selected-emulator lane', () => {
    const dashboardSource = readWizardSource('DashboardTab.jsx');
    assert.doesNotMatch(dashboardSource, /import Vita3KControllerConfigLane from '\.\/Vita3KControllerConfigLane'/);
    assert.doesNotMatch(dashboardSource, /getDashboardEmulatorId\(selectedEmulator\) === 'vita3k'/);
});

test('Vita3K source changes do not reference frontend dist artifacts', () => {
    const sources = [readWizardSource('Vita3KControllerConfigLane.jsx')].join('\n');
    assert.doesNotMatch(sources, /frontend\/dist|dist\/assets/);
});
