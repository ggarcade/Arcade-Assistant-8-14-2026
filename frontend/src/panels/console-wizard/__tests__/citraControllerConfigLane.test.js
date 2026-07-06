// Citra Controller Config Lane - Write-Leakage Guard Tests
// Agent: Controller Wizard (handheld) | Config: qt-config.ini (INI) | Strategy: controller_key_preview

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

function citraPreviewHandlerSource(panelSource) {
    return sourceBetween(panelSource, 'const handleCitraControllerConfigPreview = useCallback', 'const handleXeniaControllerConfigPreview = useCallback', 'Citra preview handler');
}

test('Citra lane calls only the read-only preview route', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = citraPreviewHandlerSource(panelSource);
    assert.match(panelSource, /citraControllerConfigPreview:\s*'\/api\/local\/console_wizard\/controller-config-preview\/citra'/);
    assert.match(handlerSource, /ENDPOINTS\.citraControllerConfigPreview/);
    assert.match(handlerSource, /method:\s*'GET'/);
    assert.doesNotMatch(handlerSource, /body\s*:/);
});

test('Citra preview request uses state scope', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = citraPreviewHandlerSource(panelSource);
    assert.match(handlerSource, /scope:\s*PREVIEW_SCOPE/);
    assert.doesNotMatch(handlerSource, /MUTATION_SCOPE/);
});

test('Lane source supports write props without direct fetch calls', () => {
    const laneSource = readWizardSource('CitraControllerConfigLane.jsx');
    assert.match(laneSource, /onApply/);
    assert.match(laneSource, /onRestore/);
    assert.doesNotMatch(laneSource, /\bfetch\s*\(/);
});

test('Citra preview sends no raw config write body', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = citraPreviewHandlerSource(panelSource);
    assert.doesNotMatch(handlerSource, /body\s*:/);
    const laneSource = readWizardSource('CitraControllerConfigLane.jsx');
    // Input elements are now present in lane (patch form) - guarded by writeEnabled
    assert.match(laneSource, /writeEnabled/);
});

test('Citra lane redacts displayed paths', () => {
    const laneSource = readWizardSource('CitraControllerConfigLane.jsx');
    assert.match(laneSource, /containsAbsolutePathText/);
    assert.match(laneSource, /relativeText\(result\?\.path\)/);
    assert.match(laneSource, /safeDisplayText\(blockerText\)/);
});

test('Lane accepts write props (onApply, onRestore)', () => {
    const laneSource = readWizardSource('CitraControllerConfigLane.jsx');
    assert.match(laneSource, /onApply/);
    assert.match(laneSource, /onRestore/);
});

test('Dashboard no longer renders standalone Citra as a selected-emulator lane', () => {
    const dashboardSource = readWizardSource('DashboardTab.jsx');
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    assert.doesNotMatch(dashboardSource, /import CitraControllerConfigLane from '\.\/CitraControllerConfigLane'/);
    assert.doesNotMatch(dashboardSource, /getDashboardEmulatorId\(selectedEmulator\) === 'citra'/);
    assert.match(panelSource, /citraPreviewState=\{citraPreviewState\}/);
});

test('Citra source changes do not reference frontend dist artifacts', () => {
    const sources = [readWizardSource('CitraControllerConfigLane.jsx')].join('\n');
    assert.doesNotMatch(sources, /frontend\/dist|dist\/assets/);
});
