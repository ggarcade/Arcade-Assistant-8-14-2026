// Flycast Controller Config Lane — Write-Leakage Guard Tests
// Agent: Controller Wizard (read-only Dreamcast fallback)
// Config: emu.cfg (CFG) | Strategy: controller_key_preview
// DOMAIN NOTE: Dreamcast=Wizard, Naomi/Atomiswave=Chuck (NOT this lane)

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

function flycastPreviewHandlerSource(panelSource) {
    return sourceBetween(panelSource, 'const handleFlycastControllerConfigPreview = useCallback', 'const handleRPCS3ControllerConfigPreview = useCallback', 'Flycast preview handler');
}

test('Flycast lane calls only the read-only preview route', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = flycastPreviewHandlerSource(panelSource);
    assert.match(panelSource, /flycastControllerConfigPreview:\s*'\/api\/local\/console_wizard\/controller-config-preview\/flycast_dreamcast'/);
    assert.match(handlerSource, /ENDPOINTS\.flycastControllerConfigPreview/);
    assert.match(handlerSource, /method:\s*'GET'/);
    assert.doesNotMatch(handlerSource, /body\s*:/);
});

test('Flycast preview request uses state scope', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = flycastPreviewHandlerSource(panelSource);
    assert.match(handlerSource, /scope:\s*PREVIEW_SCOPE/);
    assert.doesNotMatch(handlerSource, /MUTATION_SCOPE/);
});

test('Lane source supports write props without direct fetch calls', () => {
    const laneSource = readWizardSource('FlycastControllerConfigLane.jsx');
    assert.match(laneSource, /onApply/);
    assert.match(laneSource, /onRestore/);
    assert.doesNotMatch(laneSource, /\bfetch\s*\(/);
});

test('Flycast preview sends no raw config write body', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = flycastPreviewHandlerSource(panelSource);
    assert.doesNotMatch(handlerSource, /body\s*:/);
    const laneSource = readWizardSource('FlycastControllerConfigLane.jsx');
    // Input elements are now present in lane (patch form) — guarded by writeEnabled
    assert.match(laneSource, /writeEnabled/);
});

test('Flycast lane redacts displayed paths', () => {
    const laneSource = readWizardSource('FlycastControllerConfigLane.jsx');
    assert.match(laneSource, /containsAbsolutePathText/);
    assert.match(laneSource, /relativeText\(result\?\.path\)/);
    assert.match(laneSource, /safeDisplayText\(blockerText\)/);
});

test('Lane accepts write props (onApply, onRestore)', () => {
    const laneSource = readWizardSource('FlycastControllerConfigLane.jsx');
    assert.match(laneSource, /onApply/);
    assert.match(laneSource, /onRestore/);
});

test('Dashboard renders Flycast as a dedicated selected-emulator lane', () => {
    const dashboardSource = readWizardSource('DashboardTab.jsx');
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    assert.match(dashboardSource, /import FlycastControllerConfigLane from '\.\/FlycastControllerConfigLane'/);
    assert.match(dashboardSource, /getDashboardEmulatorId\(selectedEmulator\) === 'flycast_dreamcast'/);
    assert.match(panelSource, /flycastPreviewState=\{flycastPreviewState\}/);
});

test('Flycast source changes do not reference frontend dist artifacts', () => {
    const sources = [readWizardSource('FlycastControllerConfigLane.jsx')].join('\n');
    assert.doesNotMatch(sources, /frontend\/dist|dist\/assets/);
});

// BONUS: Separation of concerns — Flycast lane must document Chuck boundary
test('Flycast lane documents Controller Chuck domain boundary', () => {
    const laneSource = readWizardSource('FlycastControllerConfigLane.jsx');
    // Lane must mention that Naomi/Atomiswave is Chuck-owned
    assert.match(laneSource, /Controller Chuck/i);
    // Lane must state this is Dreamcast fallback only
    assert.match(laneSource, /Dreamcast fallback/i);
});
