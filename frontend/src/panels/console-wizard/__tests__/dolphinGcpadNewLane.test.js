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

function dolphinPreviewHandlerSource(panelSource) {
    return sourceBetween(
        panelSource,
        'const handleDolphinGcpadNewPreview = useCallback',
        'const handleYuzuControllerConfigPreview = useCallback',
        'Dolphin preview handler',
    );
}

function dolphinApplyHandlerSource(panelSource) {
    return sourceBetween(
        panelSource,
        'const handleDolphinGcpadNewApply = useCallback',
        'const handleDolphinGcpadNewRestore = useCallback',
        'Dolphin apply handler',
    );
}

function dolphinRestoreHandlerSource(panelSource) {
    return sourceBetween(
        panelSource,
        'const handleDolphinGcpadNewRestore = useCallback',
        'const handleRestoreEmulator = useCallback',
        'Dolphin restore handler',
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

const RAW_INI_FIELD_PATTERN =
    /\b(?:raw_ini|ini_text|current_ini|proposed_ini|current_ini_text|proposed_ini_text|gcpadnew_ini_text|gcpadnew_text|desired_bindings_text|desiredText)\b/;

test('Dolphin Apply body sends exactly the current structured fields', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const applyHandler = dolphinApplyHandlerSource(panelSource);
    const bodySource = requestBodySource(applyHandler);

    assert.deepEqual(requestBodyFieldNames(bodySource), [
        'desired_bindings_by_section',
        'confirmation',
        'preview_hash',
        'expected_target_hash',
        'expected_proposed_hash',
        'expected_diff_hash',
        'correlation_id',
    ]);
    assert.match(bodySource, /desired_bindings_by_section:\s*desiredBindingsBySection/);
    assert.match(bodySource, /confirmation:\s*DOLPHIN_GCPADNEW_APPLY_CONFIRMATION/);
    assert.match(bodySource, /preview_hash:\s*previewResult\.preview_hash/);
    assert.match(bodySource, /expected_target_hash:\s*previewResult\.target_hash/);
    assert.match(bodySource, /expected_proposed_hash:\s*previewResult\.proposed_hash/);
    assert.match(bodySource, /expected_diff_hash:\s*previewResult\.diff_hash/);
    assert.match(bodySource, /correlation_id:\s*correlationId/);
    assert.doesNotMatch(bodySource, RAW_INI_FIELD_PATTERN);
    assert.doesNotMatch(bodySource, /\b(?:target_path|backup_path|backup_metadata_path|path_text|operator_path)\b/);
});

test('Dolphin Restore body sends exactly backend-returned path references plus confirmation', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const restoreHandler = dolphinRestoreHandlerSource(panelSource);
    const bodySource = requestBodySource(restoreHandler);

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
    assert.match(bodySource, /confirmation:\s*DOLPHIN_GCPADNEW_RESTORE_CONFIRMATION/);
    assert.match(bodySource, /correlation_id:\s*correlationId/);
    assert.doesNotMatch(bodySource, RAW_INI_FIELD_PATTERN);
    assert.doesNotMatch(bodySource, /\b(?:target_path_text|backup_path_text|backup_metadata_path_text|operator_path|operator_typed_path)\b/);
});

test('Dolphin Preview Apply and Restore use the intended scopes and chat action headers', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const previewHandler = dolphinPreviewHandlerSource(panelSource);
    const applyHandler = dolphinApplyHandlerSource(panelSource);
    const restoreHandler = dolphinRestoreHandlerSource(panelSource);

    assert.match(panelSource, /const PREVIEW_SCOPE = 'state'/);
    assert.match(panelSource, /const MUTATION_SCOPE = 'config'/);
    assert.match(previewHandler, /scope:\s*PREVIEW_SCOPE/);
    assert.match(applyHandler, /scope:\s*MUTATION_SCOPE/);
    assert.match(restoreHandler, /scope:\s*MUTATION_SCOPE/);

    for (const handlerSource of [previewHandler, applyHandler, restoreHandler]) {
        assert.match(handlerSource, /'x-diagnostic-mode':\s*'false'/);
        assert.match(handlerSource, /'x-corr-id':\s*correlationId/);
    }
});

test('Dolphin request bodies do not send raw INI text or operator path input fields', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const bodies = [
        requestBodySource(dolphinPreviewHandlerSource(panelSource)),
        requestBodySource(dolphinApplyHandlerSource(panelSource)),
        requestBodySource(dolphinRestoreHandlerSource(panelSource)),
    ].join('\n');

    assert.doesNotMatch(bodies, RAW_INI_FIELD_PATTERN);
    assert.doesNotMatch(bodies, /\b(?:target_path_text|backup_path_text|backup_metadata_path_text|path_input|operator_path|operator_typed_path)\b/);
    assert.doesNotMatch(bodies, /\b(?:current_profile_ini_text|proposed_profile_ini_text|current_config_text|proposed_config_text)\b/);
});

test('Dolphin Restore reference comes from Apply rollback data, never operator path input', () => {
    const laneSource = readWizardSource('DolphinGcpadNewLane.jsx');

    assert.match(laneSource, /const getRestoreReferenceFromApply = \(applyRouteResult, storedRollbackReference = null\) =>/);
    assert.match(laneSource, /const restoreReference = getRestoreReferenceFromApply\(applyResult, rollbackReference\)/);
    assert.match(laneSource, /onRestore\?\.\(restoreReference\)/);
    assert.doesNotMatch(laneSource, /setRestoreReference/);
    assert.doesNotMatch(laneSource, /setTargetPath/);
    assert.doesNotMatch(laneSource, /setBackupPath/);
    assert.doesNotMatch(laneSource, /setBackupMetadataPath/);
    assert.doesNotMatch(laneSource, /targetPathText|backupPathText|backupMetadataPathText|operatorPath/);
});

test('Dolphin Apply remains gated by regular chat mode and editor freshness', () => {
    const laneSource = readWizardSource('DolphinGcpadNewLane.jsx');
    const canApplySource = sourceBetween(
        laneSource,
        'const canApply = Boolean(',
        'const partialWrite = Boolean',
        'Dolphin canApply gate',
    );

    assert.match(laneSource, /const editorChangedAfterPreview = Boolean\(/);
    assert.match(canApplySource, /!diagnosticModeActive/);
    assert.match(canApplySource, /!editorChangedAfterPreview/);
    assert.match(laneSource, /if \(diagnosticModeActive\) return 'Switch to regular chat before applying Dolphin GCPadNew\.ini\.'/);
    assert.match(laneSource, /if \(editorChangedAfterPreview\) return 'Refresh preview before applying\.'/);
});

test('Dolphin Preview and Restore also keep regular chat gates visible', () => {
    const laneSource = readWizardSource('DolphinGcpadNewLane.jsx');
    const canRestoreSource = sourceBetween(
        laneSource,
        'const canRestore = Boolean(',
        'const applyBlockReason =',
        'Dolphin canRestore gate',
    );

    assert.match(laneSource, /Switch to regular chat before previewing Dolphin GCPadNew\.ini\./);
    assert.match(canRestoreSource, /!diagnosticModeActive/);
    assert.match(laneSource, /if \(diagnosticModeActive\) return 'Switch to regular chat before restoring Dolphin GCPadNew\.ini\.'/);
});

test('Dolphin displayed path and path-like text fields use redaction helpers', () => {
    const laneSource = readWizardSource('DolphinGcpadNewLane.jsx');

    assert.match(laneSource, /const containsAbsolutePathText = \(value\) =>/);
    assert.match(laneSource, /const relativeText = \(value, fallback = 'not reported'\) =>/);
    assert.match(laneSource, /const safeDisplayText = \(value, fallback = 'not reported'\) =>/);
    assert.match(laneSource, /relativeText\(targetPath, 'No eligible target reported'\)/);
    assert.match(laneSource, /relativeText\(applyTargetPath\)/);
    assert.match(laneSource, /relativeText\(backupPath \|\| rollbackReference\?\.backup_path\)/);
    assert.match(laneSource, /relativeText\(backupMetadataPath \|\| rollbackReference\?\.backup_metadata_path\)/);
    assert.match(laneSource, /relativeText\(rollbackReference\?\.target_path \|\| applyTargetPath\)/);
    assert.match(laneSource, /relativeText\(restoreReference\.targetPath\)/);
    assert.match(laneSource, /relativeText\(restoreReference\.backupPath\)/);
    assert.match(laneSource, /relativeText\(restoreReference\.backupMetadataPath\)/);
    assert.match(laneSource, /relativeText\(restoreTargetPath \|\| restoreReference\.targetPath\)/);
    assert.match(laneSource, /relativeText\(preRestoreBackupPath \|\| restoreRollbackReference\?\.backup_path\)/);
    assert.match(laneSource, /relativeText\(preRestoreBackupMetadataPath \|\| restoreRollbackReference\?\.backup_metadata_path\)/);
    assert.match(laneSource, /relativeText\(restoreRollbackReference\?\.target_path \|\| restoreTargetPath \|\| restoreReference\.targetPath\)/);
    assert.match(laneSource, /safeDisplayText\(localError \|\| previewState\.error\)/);
    assert.match(laneSource, /safeDisplayText\(stalePreview \? STALE_PREVIEW_MESSAGE : applyState\.error\)/);
    assert.match(laneSource, /safeDisplayText\(restoreState\.error\)/);
    assert.match(laneSource, /safeDisplayText\(warning\.reason \|\| warning\.message \|\| String\(warning\)\)/);
});

test('Dolphin render output has no bare path interpolation for backend references', () => {
    const laneSource = readWizardSource('DolphinGcpadNewLane.jsx');
    const renderSource = laneSource.slice(laneSource.indexOf('return ('));

    assert.doesNotMatch(renderSource, /target_path:\s*\{(?!relativeText\()/);
    assert.doesNotMatch(renderSource, /backup_path:\s*\{(?!relativeText\()/);
    assert.doesNotMatch(renderSource, /backup_metadata_path:\s*\{(?!relativeText\()/);
    assert.doesNotMatch(renderSource, /pre_restore_backup_path:\s*\{(?!relativeText\()/);
    assert.doesNotMatch(renderSource, /pre_restore_backup_metadata_path:\s*\{(?!relativeText\()/);
    assert.doesNotMatch(renderSource, /<span>\{(?:targetPath|backupPath|backupMetadataPath|applyTargetPath|restoreTargetPath|preRestoreBackupPath|preRestoreBackupMetadataPath)/);
});
