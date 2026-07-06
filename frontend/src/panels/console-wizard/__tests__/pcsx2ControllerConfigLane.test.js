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

function pcsx2PreviewHandlerSource(panelSource) {
    return sourceBetween(
        panelSource,
        'const handlePCSX2KeyboardPreview = useCallback',
        'const handlePCSX2KeyboardApply = useCallback',
        'PCSX2 preview handler',
    );
}

function pcsx2ApplyHandlerSource(panelSource) {
    return sourceBetween(
        panelSource,
        'const handlePCSX2KeyboardApply = useCallback',
        'const handlePCSX2KeyboardRestore = useCallback',
        'PCSX2 apply handler',
    );
}

function pcsx2RestoreHandlerSource(panelSource) {
    return sourceBetween(
        panelSource,
        'const handlePCSX2KeyboardRestore = useCallback',
        'const recordActivity = useCallback',
        'PCSX2 restore handler',
    );
}

function requestBodySource(handlerSource) {
    const bodyStart = handlerSource.indexOf('body: JSON.stringify({');
    const bodyEnd = handlerSource.indexOf('}),', bodyStart);

    assert.ok(bodyStart > -1, 'handler must send an explicit JSON request body');
    assert.ok(bodyEnd > bodyStart, 'handler request body must be locally bounded');

    return handlerSource.slice(bodyStart, bodyEnd);
}

function requestBodyFieldNames(bodySource) {
    return [...bodySource.matchAll(/^\s+([a-z_]+):/gm)].map((match) => match[1]);
}

const RAW_CONFIG_WRITE_FIELD_PATTERN =
    /\b(?:raw_ini|ini_text|current_ini|proposed_ini|current_ini_text|proposed_ini_text|pcsx2_ini_text|desired_bindings_by_section|desired_bindings_text|sdl|xinput)\b/i;

test('PCSX2 endpoints are dedicated keyboard routes', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const previewHandler = pcsx2PreviewHandlerSource(panelSource);
    const applyHandler = pcsx2ApplyHandlerSource(panelSource);
    const restoreHandler = pcsx2RestoreHandlerSource(panelSource);

    assert.match(panelSource, /pcsx2KeyboardPreview:\s*'\/api\/local\/console_wizard\/pcsx2\/keyboard\/preview'/);
    assert.match(panelSource, /pcsx2KeyboardApply:\s*'\/api\/local\/console_wizard\/pcsx2\/keyboard\/apply'/);
    assert.match(panelSource, /pcsx2KeyboardRestore:\s*'\/api\/local\/console_wizard\/pcsx2\/keyboard\/restore'/);
    assert.match(previewHandler, /ENDPOINTS\.pcsx2KeyboardPreview/);
    assert.match(applyHandler, /ENDPOINTS\.pcsx2KeyboardApply/);
    assert.match(restoreHandler, /ENDPOINTS\.pcsx2KeyboardRestore/);
    assert.doesNotMatch(previewHandler + applyHandler + restoreHandler, /ENDPOINTS\.wizardGeneric(?:Apply|Restore)/);
    assert.doesNotMatch(previewHandler + applyHandler + restoreHandler, /wizard_config_writer|controller-config-apply|controller-config-restore/);
});

test('PCSX2 Preview uses state scope and sends only correlation metadata', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const previewHandler = pcsx2PreviewHandlerSource(panelSource);
    const bodySource = requestBodySource(previewHandler);

    assert.match(previewHandler, /method:\s*'POST'/);
    assert.match(previewHandler, /scope:\s*PREVIEW_SCOPE/);
    assert.match(previewHandler, /'x-diagnostic-mode':\s*'false'/);
    assert.match(previewHandler, /'x-corr-id':\s*correlationId/);
    assert.deepEqual(requestBodyFieldNames(bodySource), ['correlation_id']);
    assert.doesNotMatch(bodySource, RAW_CONFIG_WRITE_FIELD_PATTERN);
    assert.doesNotMatch(bodySource, /\b(?:target_path|backup_path|backup_metadata_path|operator_path|path_input)\b/);
});

test('PCSX2 Apply body sends exactly fingerprinted confirmation fields', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const applyHandler = pcsx2ApplyHandlerSource(panelSource);
    const bodySource = requestBodySource(applyHandler);

    assert.match(applyHandler, /scope:\s*MUTATION_SCOPE/);
    assert.match(applyHandler, /'x-diagnostic-mode':\s*'false'/);
    assert.deepEqual(requestBodyFieldNames(bodySource), [
        'confirmation',
        'preview_hash',
        'expected_target_hash',
        'expected_proposed_hash',
        'expected_diff_hash',
        'correlation_id',
    ]);
    assert.match(bodySource, /confirmation:\s*PCSX2_KEYBOARD_APPLY_CONFIRMATION/);
    assert.match(bodySource, /preview_hash:\s*previewResult\.preview_hash/);
    assert.match(bodySource, /expected_target_hash:\s*previewResult\.target_hash/);
    assert.match(bodySource, /expected_proposed_hash:\s*previewResult\.proposed_hash/);
    assert.match(bodySource, /expected_diff_hash:\s*previewResult\.diff_hash/);
    assert.match(bodySource, /correlation_id:\s*correlationId/);
    assert.doesNotMatch(bodySource, RAW_CONFIG_WRITE_FIELD_PATTERN);
    assert.doesNotMatch(bodySource, /\b(?:target_path|backup_path|backup_metadata_path|operator_path|operator_typed_path)\b/);
});

test('PCSX2 Restore body sends only backend-returned backup references plus confirmation', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const restoreHandler = pcsx2RestoreHandlerSource(panelSource);
    const bodySource = requestBodySource(restoreHandler);

    assert.match(restoreHandler, /scope:\s*MUTATION_SCOPE/);
    assert.match(restoreHandler, /'x-diagnostic-mode':\s*'false'/);
    assert.deepEqual(requestBodyFieldNames(bodySource), [
        'target_path',
        'backup_path',
        'backup_metadata_path',
        'confirmation',
        'correlation_id',
    ]);
    assert.match(bodySource, /target_path:\s*targetPath/);
    assert.match(bodySource, /backup_path:\s*backupPath/);
    assert.match(bodySource, /backup_metadata_path:\s*backupMetadataPath/);
    assert.match(bodySource, /confirmation:\s*PCSX2_KEYBOARD_RESTORE_CONFIRMATION/);
    assert.match(bodySource, /correlation_id:\s*correlationId/);
    assert.doesNotMatch(bodySource, RAW_CONFIG_WRITE_FIELD_PATTERN);
    assert.doesNotMatch(bodySource, /\b(?:target_path_text|backup_path_text|backup_metadata_path_text|operator_path|operator_typed_path)\b/);
});

test('PCSX2 handlers make process-lock and stale-preview states explicit', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const applyHandler = pcsx2ApplyHandlerSource(panelSource);
    const restoreHandler = pcsx2RestoreHandlerSource(panelSource);

    assert.match(applyHandler, /response\.status === 409/);
    assert.match(applyHandler, /response\.status === 423/);
    assert.match(applyHandler, /blocked_process_running/);
    assert.match(applyHandler, /Close PCSX2 before applying the Keyboard INI\./);
    assert.match(restoreHandler, /response\.status === 423/);
    assert.match(restoreHandler, /blocked_process_running/);
    assert.match(restoreHandler, /Close PCSX2 before restoring the Keyboard INI\./);
});

test('Wiz PCSX2 capability actions route through lane handlers and refresh stale previews', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const sidebarSource = readFileSync(new URL('../../_kit/EngineeringBaySidebar.jsx', import.meta.url), 'utf8');

    assert.match(panelSource, /WIZ_PCSX2_CAPABILITY_ID/);
    assert.match(panelSource, /WIZ_CAPABILITY_ACTION_TYPE/);
    assert.match(panelSource, /handleWizardCapabilityAction/);
    assert.match(panelSource, /onCapabilityAction=\{handleWizardCapabilityAction\}/);
    assert.match(panelSource, /isCapabilityStateFresh\(pcsx2PreviewState\.lastRefreshedAt\)/);
    assert.match(panelSource, /handlePCSX2KeyboardPreview\(\{ mode: 'chat', sessionAudience, silent: true \}\)/);
    assert.match(panelSource, /resolveWizTemplate\('stale_preview'/);
    assert.match(panelSource, /resolveWizTemplate\('voice_mode_write_request'/);
    assert.match(panelSource, /WIZ_EXECUTABLE_ACTIONS\.has\(actionName\) && mode === 'voice'/);
    assert.match(panelSource, /'x-wiz-mode':\s*wizMode/);
    assert.match(panelSource, /'x-wiz-session-audience':\s*wizSessionAudience/);
    assert.match(sidebarSource, /turnMode/);
    assert.match(sidebarSource, /sessionAudience/);
    assert.match(sidebarSource, /onCapabilityAction/);
    assert.match(sidebarSource, /action\.type\.endsWith\('_capability_action'\)/);
    assert.match(sidebarSource, /persona\.id === 'wiz' && diagModeRef\.current/);
});

test('PCSX2 Dashboard lane is dedicated and not wired to generic apply or restore', () => {
    const dashboardSource = readWizardSource('DashboardTab.jsx');
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const pcsx2Block = sourceBetween(
        dashboardSource,
        "getDashboardEmulatorId(selectedEmulator) === 'pcsx2'",
        "getDashboardEmulatorId(selectedEmulator) === 'yuzu'",
        'PCSX2 Dashboard render block',
    );

    assert.match(dashboardSource, /import PCSX2ControllerConfigLane from '\.\/PCSX2ControllerConfigLane'/);
    assert.match(pcsx2Block, /<PCSX2ControllerConfigLane/);
    assert.match(pcsx2Block, /onPreview=\{onPreviewPCSX2Keyboard\}/);
    assert.match(pcsx2Block, /onApply=\{onApplyPCSX2Keyboard\}/);
    assert.match(pcsx2Block, /onRestore=\{onRestorePCSX2Keyboard\}/);
    assert.doesNotMatch(pcsx2Block, /onWizardGenericApply|onWizardGenericRestore/);
    assert.match(panelSource, /pcsx2PreviewState=\{pcsx2PreviewState\}/);
    assert.match(panelSource, /pcsx2ApplyState=\{pcsx2ApplyState\}/);
    assert.match(panelSource, /onPreviewPCSX2Keyboard=\{handlePCSX2KeyboardPreview\}/);
    assert.match(panelSource, /onApplyPCSX2Keyboard=\{handlePCSX2KeyboardApply\}/);
    assert.match(panelSource, /onRestorePCSX2Keyboard=\{handlePCSX2KeyboardRestore\}/);
});

test('PCSX2 lane displays safe relative paths and visible safety gates', () => {
    const laneSource = readWizardSource('PCSX2ControllerConfigLane.jsx');
    const renderSource = laneSource.slice(laneSource.indexOf('return ('));

    assert.match(laneSource, /relativeText\(targetPath\)/);
    assert.match(laneSource, /relativeText\(backupReference\.backupPath\)/);
    assert.match(laneSource, /relativeText\(backupReference\.backupMetadataPath\)/);
    assert.match(laneSource, /Switch to regular chat before previewing PCSX2 Keyboard INI\./);
    assert.match(laneSource, /Close PCSX2 before applying\./);
    assert.match(laneSource, /Close PCSX2 before restoring\./);
    assert.match(laneSource, /PCSX2 process/);
    assert.match(laneSource, /Apply\/restore block/);
    assert.match(laneSource, /Validation/);
    assert.doesNotMatch(renderSource, /<span>\{targetPath\}/);
    assert.doesNotMatch(renderSource, /<span>\{backupReference\.(?:backupPath|backupMetadataPath)\}/);
});

test('PCSX2 source does not introduce SDL XInput or dist references', () => {
    const sources = [
        readWizardSource('ConsoleWizardPanel.jsx'),
        readWizardSource('DashboardTab.jsx'),
        readWizardSource('PCSX2ControllerConfigLane.jsx'),
    ].join('\n');

    assert.doesNotMatch(sources, /\b(?:SDL|XInput)\b/);
    assert.doesNotMatch(sources, /frontend\/dist|dist\/assets|index\.html/);
});
