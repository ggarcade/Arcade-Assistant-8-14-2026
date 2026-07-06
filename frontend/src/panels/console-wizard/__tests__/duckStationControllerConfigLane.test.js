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

function duckstationPreviewHandlerSource(panelSource) {
    return sourceBetween(
        panelSource,
        'const handleDuckStationControllerConfigPreview = useCallback',
        'const handleRedreamControllerConfigPreview = useCallback',
        'DuckStation preview handler',
    );
}

const RAW_CONFIG_WRITE_FIELD_PATTERN =
    /\b(?:raw_cfg|cfg_text|config_text|current_config_text|proposed_config_text|current_cfg_text|proposed_cfg_text|desired_bindings_by_section|desired_bindings_text)\b/;

test('DuckStation lane calls only the read-only preview route', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = duckstationPreviewHandlerSource(panelSource);

    assert.match(
        panelSource,
        /duckstationControllerConfigPreview:\s*'\/api\/local\/console_wizard\/controller-config-preview\/duckstation'/,
    );
    assert.match(handlerSource, /ENDPOINTS\.duckstationControllerConfigPreview/);
    assert.match(handlerSource, /method:\s*'GET'/);
    assert.doesNotMatch(handlerSource, /body\s*:/);
    assert.doesNotMatch(handlerSource, /JSON\.stringify/);
    assert.doesNotMatch(handlerSource, /\/api\/local\/console_wizard\/(?!controller-config-preview\/duckstation)/);
});

test('DuckStation preview request uses state scope and diagnostic correlation headers', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = duckstationPreviewHandlerSource(panelSource);

    assert.match(panelSource, /const PREVIEW_SCOPE = 'state'/);
    assert.match(handlerSource, /scope:\s*PREVIEW_SCOPE/);
    assert.match(handlerSource, /'x-diagnostic-mode':\s*'false'/);
    assert.match(handlerSource, /'x-corr-id':\s*correlationId/);
    assert.match(handlerSource, /generateCorrelationId\('duckstation-controller-config-preview'\)/);
    assert.doesNotMatch(handlerSource, /MUTATION_SCOPE/);
    assert.doesNotMatch(handlerSource, /scope:\s*'config'/);
});

test('Lane source supports write props without direct fetch calls', () => {
    const laneSource = readWizardSource('DuckStationControllerConfigLane.jsx');
    assert.match(laneSource, /onApply/);
    assert.match(laneSource, /onRestore/);
    assert.doesNotMatch(laneSource, /\bfetch\s*\(/);
});

test('DuckStation preview sends no raw config write body or operator path authority', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const laneSource = readWizardSource('DuckStationControllerConfigLane.jsx');
    const handlerSource = duckstationPreviewHandlerSource(panelSource);

    assert.doesNotMatch(handlerSource, /body\s*:/);
    assert.doesNotMatch(handlerSource, /JSON\.stringify/);
    assert.doesNotMatch(handlerSource, RAW_CONFIG_WRITE_FIELD_PATTERN);
    assert.doesNotMatch(handlerSource, /\b(?:path_input|operator_path|operator_typed_path|target_path|backup_path|backup_metadata_path)\b/);
    // Input elements are now present in lane (patch form) — guarded by writeEnabled
    assert.match(laneSource, /writeEnabled/);
});

test('DuckStation lane redacts displayed paths and path-like backend text', () => {
    const laneSource = readWizardSource('DuckStationControllerConfigLane.jsx');
    const renderSource = laneSource.slice(laneSource.indexOf('return ('));

    // Safety functions must be available in the lane (imported from shared module)
    assert.match(laneSource, /containsAbsolutePathText/);
    assert.match(laneSource, /relativeText/);
    assert.match(laneSource, /safeDisplayText/);
    assert.match(laneSource, /relativeText\(result\?\.path\)/);
    assert.match(laneSource, /safeDisplayText\(blockerText\)/);
    assert.match(laneSource, /safeDisplayText\(entry\.key\)/);
    assert.match(laneSource, /safeDisplayText\(entry\.value, 'empty'\)/);
    assert.doesNotMatch(renderSource, /\{result\?\.path\}/);
    assert.doesNotMatch(renderSource, /\{entry\.(?:line|section|key|value)\}/);
});

test('Lane accepts write props (onApply, onRestore)', () => {
    const laneSource = readWizardSource('DuckStationControllerConfigLane.jsx');
    assert.match(laneSource, /onApply/);
    assert.match(laneSource, /onRestore/);
});

test('Dashboard renders DuckStation as a dedicated selected-emulator lane', () => {
    const dashboardSource = readWizardSource('DashboardTab.jsx');
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');

    assert.match(dashboardSource, /import DuckStationControllerConfigLane from '\.\/DuckStationControllerConfigLane'/);
    assert.match(dashboardSource, /getDashboardEmulatorId\(selectedEmulator\) === 'duckstation'/);
    assert.match(dashboardSource, /<DuckStationControllerConfigLane/);
    assert.match(panelSource, /duckstationPreviewState=\{duckstationPreviewState\}/);
    assert.match(panelSource, /duckstationPreviewLoading=\{duckstationPreviewLoading\}/);
    assert.match(panelSource, /onPreviewDuckStationControllerConfig=\{handleDuckStationControllerConfigPreview\}/);
});

test('DuckStation source changes do not reference frontend dist artifacts', () => {
    const sources = [
        readWizardSource('ConsoleWizardPanel.jsx'),
        readWizardSource('DashboardTab.jsx'),
        readWizardSource('DuckStationControllerConfigLane.jsx'),
    ].join('\n');

    assert.doesNotMatch(sources, /frontend\/dist|dist\/assets|index\.html/);
});
