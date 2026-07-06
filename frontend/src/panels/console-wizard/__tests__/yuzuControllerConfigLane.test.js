// ---------------------------------------------------------------------------
// Yuzu Controller Config Lane — Write-Leakage Guard Tests
// ---------------------------------------------------------------------------
// Guards against accidental introduction of write authority in the Yuzu lane.
// Agent: Controller Wizard | Config: qt-config.ini (INI) | Strategy: controller_key_preview
// ---------------------------------------------------------------------------

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

function readWizardSource(fileName) {
    return readFileSync(new URL(`../${fileName}`, import.meta.url), 'utf8');
}

function sourceBetween(source, startNeedle, endNeedle, label) {
    const start = source.indexOf(startNeedle);
    const end = source.indexOf(endNeedle, start + startNeedle.length);
    assert.ok(start > -1, `${label} start must exist`);
    assert.ok(end > start, `${label} end must exist after start`);
    return source.slice(start, end);
}

function yuzuPreviewHandlerSource(panelSource) {
    return sourceBetween(panelSource, 'const handleYuzuControllerConfigPreview = useCallback', 'const handleCitraControllerConfigPreview = useCallback', 'Yuzu preview handler');
}

const RAW_CONFIG_WRITE_FIELD_PATTERN = /\b(?:raw_cfg|cfg_text|config_text|current_config_text|proposed_config_text)\b/;

test('Yuzu lane calls only the read-only preview route', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = yuzuPreviewHandlerSource(panelSource);
    assert.match(panelSource, /yuzuControllerConfigPreview:\s*'\/api\/local\/console_wizard\/controller-config-preview\/yuzu'/);
    assert.match(handlerSource, /ENDPOINTS\.yuzuControllerConfigPreview/);
    assert.match(handlerSource, /method:\s*'GET'/);
    assert.doesNotMatch(handlerSource, /body\s*:/);
    assert.doesNotMatch(handlerSource, /JSON\.stringify/);
});

test('Yuzu preview request uses state scope', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = yuzuPreviewHandlerSource(panelSource);
    assert.match(panelSource, /const PREVIEW_SCOPE = 'state'/);
    assert.match(handlerSource, /scope:\s*PREVIEW_SCOPE/);
    assert.doesNotMatch(handlerSource, /MUTATION_SCOPE/);
    assert.doesNotMatch(handlerSource, /scope:\s*'config'/);
});

test('Lane source supports write props without direct fetch calls', () => {
    const laneSource = readWizardSource('YuzuControllerConfigLane.jsx');
    assert.match(laneSource, /onApply/);
    assert.match(laneSource, /onRestore/);
    assert.doesNotMatch(laneSource, /\bfetch\s*\(/);
});

test('Yuzu preview sends no raw config write body', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = yuzuPreviewHandlerSource(panelSource);
    assert.doesNotMatch(handlerSource, /body\s*:/);
    assert.doesNotMatch(handlerSource, RAW_CONFIG_WRITE_FIELD_PATTERN);
    const laneSource = readWizardSource('YuzuControllerConfigLane.jsx');
    // Input elements are now present in lane (patch form) — guarded by writeEnabled
    assert.match(laneSource, /writeEnabled/);
});

test('Yuzu lane redacts displayed paths', () => {
    const laneSource = readWizardSource('YuzuControllerConfigLane.jsx');
    assert.match(laneSource, /containsAbsolutePathText/);
    assert.match(laneSource, /relativeText/);
    assert.match(laneSource, /safeDisplayText/);
    assert.match(laneSource, /relativeText\(result\?\.path\)/);
    assert.match(laneSource, /safeDisplayText\(blockerText\)/);
});

test('Lane accepts write props (onApply, onRestore)', () => {
    const laneSource = readWizardSource('YuzuControllerConfigLane.jsx');
    assert.match(laneSource, /onApply/);
    assert.match(laneSource, /onRestore/);
});

test('Dashboard renders Yuzu as a dedicated selected-emulator lane', () => {
    const dashboardSource = readWizardSource('DashboardTab.jsx');
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    assert.match(dashboardSource, /import YuzuControllerConfigLane from '\.\/YuzuControllerConfigLane'/);
    assert.match(dashboardSource, /getDashboardEmulatorId\(selectedEmulator\) === 'yuzu'/);
    assert.match(dashboardSource, /<YuzuControllerConfigLane/);
    assert.match(panelSource, /yuzuPreviewState=\{yuzuPreviewState\}/);
});

test('Yuzu source changes do not reference frontend dist artifacts', () => {
    const sources = [readWizardSource('YuzuControllerConfigLane.jsx'), readWizardSource('ConsoleWizardPanel.jsx')].join('\n');
    assert.doesNotMatch(sources, /frontend\/dist|dist\/assets/);
});
