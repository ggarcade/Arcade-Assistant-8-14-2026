// Xenia Controller Config Lane — Write-Leakage Guard Tests
// Agent: Controller Wizard | Config: xenia.config.toml (TOML) | Strategy: raw_text_preview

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

function xeniaPreviewHandlerSource(panelSource) {
    return sourceBetween(panelSource, 'const handleXeniaControllerConfigPreview = useCallback', 'const handleVita3KControllerConfigPreview = useCallback', 'Xenia preview handler');
}

test('Xenia lane calls only the read-only preview route', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = xeniaPreviewHandlerSource(panelSource);
    assert.match(panelSource, /xeniaControllerConfigPreview:\s*'\/api\/local\/console_wizard\/controller-config-preview\/xenia'/);
    assert.match(handlerSource, /ENDPOINTS\.xeniaControllerConfigPreview/);
    assert.match(handlerSource, /method:\s*'GET'/);
    assert.doesNotMatch(handlerSource, /body\s*:/);
});

test('Xenia preview request uses state scope', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = xeniaPreviewHandlerSource(panelSource);
    assert.match(handlerSource, /scope:\s*PREVIEW_SCOPE/);
    assert.doesNotMatch(handlerSource, /MUTATION_SCOPE/);
});

test('Lane source supports write props without direct fetch calls', () => {
    const laneSource = readWizardSource('XeniaControllerConfigLane.jsx');
    assert.match(laneSource, /onApply/);
    assert.match(laneSource, /onRestore/);
    assert.doesNotMatch(laneSource, /\bfetch\s*\(/);
});

test('Xenia preview sends no raw config write body', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = xeniaPreviewHandlerSource(panelSource);
    assert.doesNotMatch(handlerSource, /body\s*:/);
    const laneSource = readWizardSource('XeniaControllerConfigLane.jsx');
    // Input elements are now present in lane (patch form) — guarded by writeEnabled
    assert.match(laneSource, /writeEnabled/);
});

test('Xenia lane redacts displayed paths', () => {
    const laneSource = readWizardSource('XeniaControllerConfigLane.jsx');
    assert.match(laneSource, /containsAbsolutePathText/);
    assert.match(laneSource, /relativeText\(result\?\.path\)/);
    assert.match(laneSource, /safeDisplayText\(blockerText\)/);
});

test('Lane accepts write props (onApply, onRestore)', () => {
    const laneSource = readWizardSource('XeniaControllerConfigLane.jsx');
    assert.match(laneSource, /onApply/);
    assert.match(laneSource, /onRestore/);
});

test('Dashboard does not render parked Xenia as a selected-emulator lane', () => {
    const dashboardSource = readWizardSource('DashboardTab.jsx');
    assert.doesNotMatch(dashboardSource, /import XeniaControllerConfigLane from '\.\/XeniaControllerConfigLane'/);
    assert.doesNotMatch(dashboardSource, /getDashboardEmulatorId\(selectedEmulator\) === 'xenia'/);
});

test('Xenia source changes do not reference frontend dist artifacts', () => {
    const sources = [readWizardSource('XeniaControllerConfigLane.jsx')].join('\n');
    assert.doesNotMatch(sources, /frontend\/dist|dist\/assets/);
});
