import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
    cemuDeviceRequestMatchesCurrent,
    isCurrentWizardCemuDevice,
} from '../useCemuControllerProfile.js';

function readWizardSource(fileName) {
    return readFileSync(new URL(`../${fileName}`, import.meta.url), 'utf8');
}

function cemuReadHandlerSources(panelSource) {
    const previewStart = panelSource.indexOf('const handleCemuControllerProfilePreview');
    const backupsStart = panelSource.indexOf('const handleCemuControllerProfileBackupsList');
    const backupCreateStart = panelSource.indexOf('const handleCemuControllerProfileBackupCreate');
    const proposedConfigStart = panelSource.indexOf('const handleCemuControllerProfileProposedConfig');
    const selectBackupStart = panelSource.indexOf('const handleCemuControllerProfileSelectBackup');
    const applyPlanStart = panelSource.indexOf('const handleCemuControllerProfileApplyPlan');
    const applyStart = panelSource.indexOf('const handleCemuControllerProfileApply = useCallback');

    assert.ok(previewStart > -1, 'Cemu preview handler must exist');
    assert.ok(backupsStart > previewStart, 'Cemu backup-list handler must exist after preview handler');
    assert.ok(backupCreateStart > backupsStart, 'Cemu backup-create handler must exist after backup-list handler');
    assert.ok(proposedConfigStart > backupCreateStart, 'Cemu proposed-config handler must exist after backup-create handler');
    assert.ok(selectBackupStart > proposedConfigStart, 'Cemu backup selection handler must exist after proposed-config handler');
    assert.ok(applyPlanStart > selectBackupStart, 'Cemu apply-plan display handler must exist after backup selection handler');
    assert.ok(applyStart > applyPlanStart, 'Cemu read handlers must end before Cemu apply handler');

    return [
        panelSource.slice(previewStart, backupsStart),
        panelSource.slice(backupsStart, backupCreateStart),
        panelSource.slice(proposedConfigStart, selectBackupStart),
        panelSource.slice(applyPlanStart, applyStart),
    ];
}

function cemuBackupCreateHandlerSource(panelSource) {
    const backupCreateStart = panelSource.indexOf('const handleCemuControllerProfileBackupCreate');
    const proposedConfigStart = panelSource.indexOf('const handleCemuControllerProfileProposedConfig');

    assert.ok(backupCreateStart > -1, 'Cemu backup-create handler must exist');
    assert.ok(proposedConfigStart > backupCreateStart, 'Cemu backup-create handler must end before proposed-config handler');

    return panelSource.slice(backupCreateStart, proposedConfigStart);
}

function cemuApplyHandlerSource(panelSource) {
    const applyStart = panelSource.indexOf('const handleCemuControllerProfileApply = useCallback');
    const nextHandlerStart = panelSource.indexOf('const handleCemuControllerProfileRestore = useCallback');

    assert.ok(applyStart > -1, 'Cemu apply handler must exist');
    assert.ok(nextHandlerStart > applyStart, 'Cemu apply handler must end before Cemu restore handler');

    return panelSource.slice(applyStart, nextHandlerStart);
}

function cemuRestoreHandlerSource(panelSource) {
    const restoreStart = panelSource.indexOf('const handleCemuControllerProfileRestore = useCallback');
    const nextHandlerStart = panelSource.indexOf('const cemuIntentAvailable');

    assert.ok(restoreStart > -1, 'Cemu restore handler must exist');
    assert.ok(nextHandlerStart > restoreStart, 'Cemu restore handler must end before the hook return values');

    return panelSource.slice(restoreStart, nextHandlerStart);
}

function cemuOperatorPhrases() {
    return [
        'APPLY CEMU CONTROLLER PROFILE',
        'BACKUP CEMU CONTROLLER PROFILE',
        'RESTORE CEMU CONTROLLER PROFILE',
    ];
}

test('ConsoleWizardPanel contains the Cemu read endpoint paths', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');

    assert.match(panelSource, /\/cemu\/controller-profile\/preview/);
    assert.match(panelSource, /\/cemu\/controller-profile\/backups\/list/);
    assert.match(panelSource, /\/cemu\/controller-profile\/backups\/create/);
    assert.match(panelSource, /\/cemu\/controller-profile\/proposed-config/);
    assert.match(panelSource, /\/cemu\/controller-profile\/apply-plan/);
    assert.match(panelSource, /\/cemu\/controller-profile\/apply/);
    assert.match(panelSource, /\/cemu\/controller-profile\/restore/);
});

test('ConsoleWizardPanel uses a readable Cemu selected render gate', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');

    assert.match(panelSource, /const selectedEmulatorKey = String\(/);
    assert.match(panelSource, /const isCemuSelected = selectedEmulatorKey === 'cemu';/);
    assert.match(panelSource, /\{isCemuSelected && \(/);
});

test('Cemu read handlers use state scope diagnostic mode and correlation headers', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const handlers = cemuReadHandlerSources(panelSource);

    for (const handlerSource of handlers) {
        assert.match(handlerSource, /scope:\s*'state'/);
        assert.match(handlerSource, /'x-diagnostic-mode':\s*'false'/);
        assert.match(handlerSource, /'x-corr-id':\s*correlationId/);
    }
});

test('Cemu read handlers do not use write scopes or write route paths', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const handlers = cemuReadHandlerSources(panelSource);

    for (const handlerSource of handlers) {
        assert.doesNotMatch(handlerSource, /scope:\s*'config'/);
        assert.doesNotMatch(handlerSource, /MUTATION_SCOPE/);
        assert.doesNotMatch(handlerSource, /\/cemu\/controller-profile\/apply['"]/);
        assert.doesNotMatch(handlerSource, /\/cemu\/controller-profile\/backups\/create/);
        assert.doesNotMatch(handlerSource, /\/cemu\/controller-profile\/restore/);
        assert.doesNotMatch(handlerSource, /desired_bindings/);
        assert.doesNotMatch(handlerSource, /target_path/);
        assert.doesNotMatch(handlerSource, /backup_path/);
        assert.doesNotMatch(handlerSource, /original_path/);
    }
});

test('Cemu backup-create handler prepares rollback backup then refreshes list for safe selection', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const handlerSource = cemuBackupCreateHandlerSource(panelSource);

    assert.match(handlerSource, /ENDPOINTS\.cemuControllerProfileBackupsCreate/);
    assert.match(handlerSource, /scope:\s*'config'/);
    assert.match(handlerSource, /'x-diagnostic-mode':\s*'false'/);
    assert.match(handlerSource, /'x-corr-id':\s*correlationId/);
    assert.match(handlerSource, /preview_fingerprint:\s*previewFingerprint/);
    assert.match(handlerSource, /target_identity_hash:\s*targetIdentityHash/);
    assert.match(handlerSource, /operator_confirmation_phrase:\s*CEMU_BACKUP_CREATE_ROUTE_ACKNOWLEDGEMENT/);
    assert.match(handlerSource, /ENDPOINTS\.cemuControllerProfileBackupsList/);
    assert.match(handlerSource, /scope:\s*'state'/);
    assert.match(handlerSource, /cemuSelectedBackupMetadataRelativePathFromList\(refreshResult, createdMetadataRelativePath\)/);
    assert.match(handlerSource, /setCemuSelectedBackupMetadataRelativePath\(selectedMetadataRelativePath\)/);
    assert.match(handlerSource, /Rollback backup was prepared, but refreshing the backup list failed/);
    assert.doesNotMatch(handlerSource, /proposed_xml_text/);
    assert.doesNotMatch(handlerSource, /current_profile_xml_text/);
    assert.doesNotMatch(handlerSource, /<controllerProfile/);
    assert.doesNotMatch(handlerSource, /ENDPOINTS\.cemuControllerProfileApplyPlan/);
    assert.doesNotMatch(handlerSource, /\/cemu\/controller-profile\/restore/);
});

test('Cemu apply endpoint is used only by the Apply handler', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const endpointSource = readWizardSource('ConsoleWizardPanel.jsx');
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');
    const readHandlers = cemuReadHandlerSources(panelSource);
    const backupCreateHandler = cemuBackupCreateHandlerSource(panelSource);
    const applyHandler = cemuApplyHandlerSource(panelSource);
    const restoreHandler = cemuRestoreHandlerSource(panelSource);

    assert.match(endpointSource, /cemuControllerProfileApply:\s*'\/api\/local\/console_wizard\/cemu\/controller-profile\/apply'/);
    assert.match(applyHandler, /ENDPOINTS\.cemuControllerProfileApply/);
    assert.doesNotMatch(laneSource, /ENDPOINTS\.cemuControllerProfileApply(?!Plan)/);
    assert.doesNotMatch(backupCreateHandler, /ENDPOINTS\.cemuControllerProfileApply(?!Plan)/);
    assert.doesNotMatch(restoreHandler, /ENDPOINTS\.cemuControllerProfileApply(?!Plan)/);
    for (const handlerSource of readHandlers) {
        assert.doesNotMatch(handlerSource, /ENDPOINTS\.cemuControllerProfileApply(?!Plan)/);
        assert.doesNotMatch(handlerSource, /\/cemu\/controller-profile\/apply['"]/);
    }
});

test('Cemu restore endpoint is used only by the Restore handler', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const endpointSource = readWizardSource('ConsoleWizardPanel.jsx');
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');
    const readHandlers = cemuReadHandlerSources(panelSource);
    const backupCreateHandler = cemuBackupCreateHandlerSource(panelSource);
    const applyHandler = cemuApplyHandlerSource(panelSource);
    const restoreHandler = cemuRestoreHandlerSource(panelSource);

    assert.match(endpointSource, /cemuControllerProfileRestore:\s*'\/api\/local\/console_wizard\/cemu\/controller-profile\/restore'/);
    assert.match(restoreHandler, /ENDPOINTS\.cemuControllerProfileRestore/);
    assert.doesNotMatch(laneSource, /ENDPOINTS\.cemuControllerProfileRestore/);
    assert.doesNotMatch(backupCreateHandler, /ENDPOINTS\.cemuControllerProfileRestore/);
    assert.doesNotMatch(applyHandler, /ENDPOINTS\.cemuControllerProfileRestore/);
    for (const handlerSource of readHandlers) {
        assert.doesNotMatch(handlerSource, /ENDPOINTS\.cemuControllerProfileRestore/);
        assert.doesNotMatch(handlerSource, /\/cemu\/controller-profile\/restore['"]/);
    }
});

test('Cemu Apply handler sends exactly the structured seven-field request body', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const handlerSource = cemuApplyHandlerSource(panelSource);
    const bodyStart = handlerSource.indexOf('const applyRequestBody = {');
    const bodyEnd = handlerSource.indexOf('};', bodyStart);
    const bodySource = handlerSource.slice(bodyStart, bodyEnd);
    const fieldNames = [...bodySource.matchAll(/^\s+([a-z_]+):/gm)].map((match) => match[1]);

    assert.ok(bodyStart > -1, 'Apply handler must build an explicit request body');
    assert.deepEqual(fieldNames, [
        'preview_fingerprint',
        'apply_plan_hash',
        'backup_metadata_relative_path',
        'intent',
        'expected_proposed_hash',
        'operator_confirmation_phrase',
        'correlation_id',
    ]);
    assert.match(handlerSource, /scope:\s*'config'/);
    assert.match(handlerSource, /'x-diagnostic-mode':\s*'false'/);
    assert.match(handlerSource, /'x-corr-id':\s*correlationId/);
    assert.match(handlerSource, /JSON\.stringify\(applyRequestBody\)/);
    assert.match(bodySource, /apply_plan_hash:\s*applyPlanHash/);
    assert.match(bodySource, /expected_proposed_hash:\s*proposedHash/);
    assert.match(bodySource, /intent:\s*intent/);
    assert.match(bodySource, /operator_confirmation_phrase:\s*CEMU_APPLY_ROUTE_ACKNOWLEDGEMENT/);
    assert.doesNotMatch(bodySource, /proposed_xml_text/);
    assert.doesNotMatch(bodySource, /current_profile_xml_text/);
    assert.doesNotMatch(bodySource, /generated_proposed_xml/);
    assert.doesNotMatch(bodySource, /proposed_controller_profile_xml/);
    assert.doesNotMatch(bodySource, /proposed_profile_xml/);
    assert.doesNotMatch(bodySource, /<controllerProfile/);
    assert.doesNotMatch(bodySource, /target_path/);
    assert.doesNotMatch(bodySource, /backup_path/);
    assert.doesNotMatch(bodySource, /original_path/);
});

test('Cemu Apply handler gates on structured intent, eligible backup, pre-flight readiness, drift, and arm checkbox', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const renderSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = cemuApplyHandlerSource(panelSource);

    assert.match(handlerSource, /buildCemuProposedConfigIntent\(previewResult, userProfileId\)/);
    assert.match(renderSource, /cemuIntentAvailable=\{cemuIntentAvailable\}/);
    assert.match(handlerSource, /cemuSelectedRestoreEligibleBackupMetadataRelativePathFromList\(/);
    assert.match(handlerSource, /cemuApplyPlanReadyWithoutConsent\(applyPlanResult\)/);
    assert.match(handlerSource, /preflightPreviewFingerprint !== previewFingerprint/);
    assert.match(handlerSource, /preflightProposedHash !== proposedHash/);
    assert.match(handlerSource, /preflightBackupMetadataRelativePath !== backupMetadataRelativePath/);
    assert.match(handlerSource, /if \(!cemuApplyArmed\)/);
    assert.match(handlerSource, /cemuApplyLoading \|\| cemuApplyPlanLoading/);
    assert.match(handlerSource, /Run a successful pre-flight check before applying\./);
    assert.match(handlerSource, /Select a backend-eligible rollback backup first\./);
    assert.match(handlerSource, /Arm the Apply checkbox before writing the live Cemu controller profile\./);
    assert.doesNotMatch(handlerSource, /accept_environmental_proof_drift/);
    assert.doesNotMatch(handlerSource, /\/cemu\/controller-profile\/restore/);
});

test('Cemu Apply handler maps route and service failures to path-free operator messages', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const handlerSource = cemuApplyHandlerSource(panelSource);

    assert.match(panelSource, /operator_confirmation_phrase_mismatch/);
    assert.match(panelSource, /Internal Apply confirmation failed/);
    assert.match(panelSource, /preview_fingerprint_mismatch/);
    assert.match(panelSource, /expected_proposed_hash_mismatch/);
    assert.match(panelSource, /apply_plan_hash_mismatch/);
    assert.match(panelSource, /Cemu state changed since pre-flight/);
    assert.match(panelSource, /cemu_running_apply_refused/);
    assert.match(panelSource, /Close Cemu first/);
    assert.match(panelSource, /backup_metadata_missing/);
    assert.match(panelSource, /selected rollback backup is no longer available/);
    assert.match(panelSource, /post_apply_hash_mismatch/);
    assert.match(panelSource, /temp_written_replace_failed/);
    assert.match(panelSource, /Inspect the live profile/);
    assert.doesNotMatch(handlerSource, /err\.body\.detail/);
});

test('Cemu Restore handler sends exactly the structured three-field request body', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const handlerSource = cemuRestoreHandlerSource(panelSource);
    const bodyStart = handlerSource.indexOf('const restoreRequestBody = {');
    const bodyEnd = handlerSource.indexOf('};', bodyStart);
    const bodySource = handlerSource.slice(bodyStart, bodyEnd);
    const fieldNames = [...bodySource.matchAll(/^\s+([a-z_]+):/gm)].map((match) => match[1]);

    assert.ok(bodyStart > -1, 'Restore handler must build an explicit request body');
    assert.deepEqual(fieldNames, [
        'backup_metadata_relative_path',
        'operator_confirmation_phrase',
        'correlation_id',
    ]);
    assert.match(handlerSource, /scope:\s*'config'/);
    assert.match(handlerSource, /'x-diagnostic-mode':\s*'false'/);
    assert.match(handlerSource, /'x-corr-id':\s*correlationId/);
    assert.match(handlerSource, /JSON\.stringify\(restoreRequestBody\)/);
    assert.match(bodySource, /backup_metadata_relative_path:\s*backupMetadataRelativePath/);
    assert.match(bodySource, /operator_confirmation_phrase:\s*CEMU_RESTORE_ROUTE_ACKNOWLEDGEMENT/);
    assert.match(bodySource, /correlation_id:\s*correlationId/);
    assert.doesNotMatch(bodySource, /accept_environmental_proof_drift/);
    assert.doesNotMatch(bodySource, /proposed_xml_text/);
    assert.doesNotMatch(bodySource, /current_profile_xml_text/);
    assert.doesNotMatch(bodySource, /generated_proposed_xml/);
    assert.doesNotMatch(bodySource, /proposed_controller_profile_xml/);
    assert.doesNotMatch(bodySource, /proposed_profile_xml/);
    assert.doesNotMatch(bodySource, /<controllerProfile/);
    assert.doesNotMatch(bodySource, /target_path/);
    assert.doesNotMatch(bodySource, /backup_path/);
    assert.doesNotMatch(bodySource, /original_path/);
    assert.doesNotMatch(bodySource, /\.\./);
    assert.doesNotMatch(bodySource, /[A-Za-z]:[\\/]/);
});

test('Cemu Restore handler gates on eligible backup, restore arm checkbox, and in-flight write requests', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const handlerSource = cemuRestoreHandlerSource(panelSource);

    assert.match(handlerSource, /cemuSelectedRestoreEligibleBackupMetadataRelativePathFromList\(/);
    assert.match(handlerSource, /if \(!backupMetadataRelativePath\)/);
    assert.match(handlerSource, /if \(!cemuRestoreArmed\)/);
    assert.match(handlerSource, /cemuRestoreLoading \|\| cemuApplyLoading \|\| cemuApplyPlanLoading \|\| cemuBackupsLoading/);
    assert.match(handlerSource, /cemuRestoreState\.status === 'success'/);
    assert.match(handlerSource, /Select a backend-eligible rollback backup first\./);
    assert.match(handlerSource, /Arm the Restore checkbox before restoring the live Cemu controller profile\./);
    assert.doesNotMatch(handlerSource, /buildCemuProposedConfigIntent/);
    assert.doesNotMatch(handlerSource, /previewFingerprint/);
    assert.doesNotMatch(handlerSource, /proposedHash/);
    assert.doesNotMatch(handlerSource, /applyPlanHash/);
    assert.doesNotMatch(handlerSource, /ENDPOINTS\.cemuControllerProfileApply(?!Plan)/);
});

test('Cemu Restore handler success invalidates Apply state and refreshes backups', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const handlerSource = cemuRestoreHandlerSource(panelSource);

    assert.match(handlerSource, /setCemuPreviewState\(\{\s+status:\s*'idle'/);
    assert.match(handlerSource, /setCemuProposedConfigState\(\{\s+status:\s*'idle'/);
    assert.match(handlerSource, /setCemuApplyPlanState\(\{\s+status:\s*'idle'/);
    assert.match(handlerSource, /setCemuApplyState\(\{\s+status:\s*'idle'/);
    assert.match(handlerSource, /setCemuApplyArmed\(false\)/);
    assert.match(handlerSource, /setCemuRestoreArmed\(false\)/);
    assert.match(handlerSource, /ENDPOINTS\.cemuControllerProfileBackupsList/);
    assert.match(handlerSource, /cemuSelectedRestoreEligibleBackupMetadataRelativePathFromList\(refreshResult, currentSelection\)/);
    assert.match(handlerSource, /include_pre_restore:\s*true/);
});

test('Cemu Restore handler maps route and service failures without raw detail passthrough', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const handlerSource = cemuRestoreHandlerSource(panelSource);

    assert.match(panelSource, /operator_confirmation_phrase_mismatch/);
    assert.match(panelSource, /Internal Restore confirmation failed/);
    assert.match(panelSource, /cemu_process_not_dead/);
    assert.match(panelSource, /cemu_exe_started_during_restore/);
    assert.match(panelSource, /Close Cemu, then retry Restore/);
    assert.match(panelSource, /environmental_proof_drifted/);
    assert.match(panelSource, /Drift override is not available in this Restore lane/);
    assert.match(panelSource, /temp_path_already_exists/);
    assert.match(panelSource, /Temporary restore path already exists/);
    assert.match(panelSource, /backup_metadata_missing/);
    assert.match(panelSource, /failed integrity checks/);
    assert.match(panelSource, /post_restore_hash_mismatch/);
    assert.match(panelSource, /backend restored the pre-restore state/);
    assert.match(panelSource, /service_error/);
    assert.match(panelSource, /Restore service failed/);
    assert.doesNotMatch(handlerSource, /result\?\.detail/);
    assert.doesNotMatch(handlerSource, /result\.detail/);
    assert.doesNotMatch(handlerSource, /data\.detail/);
    assert.doesNotMatch(handlerSource, /err\.body\.detail/);
});

test('Cemu proposed-config request sends only structured intent with preview fingerprint', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const proposedStart = panelSource.indexOf('const handleCemuControllerProfileProposedConfig');
    const nextHandlerStart = panelSource.indexOf('const handleCemuControllerProfileSelectBackup');
    const handlerSource = panelSource.slice(proposedStart, nextHandlerStart);

    assert.match(handlerSource, /ENDPOINTS\.cemuControllerProfileProposedConfig/);
    assert.match(handlerSource, /preview_fingerprint:\s*previewFingerprint/);
    assert.match(handlerSource, /\bintent,/);
    assert.match(handlerSource, /correlation_id:\s*correlationId/);
    assert.match(handlerSource, /buildCemuProposedConfigIntent\(previewResult, userProfileId\)/);
    assert.doesNotMatch(handlerSource, /proposed_xml_text/);
    assert.doesNotMatch(handlerSource, /operator_confirmation_phrase/);
    assert.doesNotMatch(handlerSource, /confirmation_phrase/);
    assert.doesNotMatch(handlerSource, /current_profile_xml_text/);
});

test('Cemu proposed-config helper sends only active profile and backend-validated binding identity', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');

    assert.match(panelSource, /const buildCemuProposedConfigIntent = \(previewResult = null, userProfileId = null\)/);
    assert.match(panelSource, /previewResult\?\.safe_to_apply !== true/);
    assert.match(panelSource, /const deviceId = previewResult\?\.device_id/);
    assert.match(panelSource, /user_profile_id:\s*normalizedProfileId/);
    assert.match(panelSource, /device_id:\s*deviceId\.trim\(\)/);
    assert.match(panelSource, /controller_binding_fingerprint:\s*bindingFingerprint\.trim\(\)/);
    assert.doesNotMatch(panelSource, /previewResult\?\.preview\?\.parsed\?\.mappings/);
    assert.doesNotMatch(panelSource, /cemu_controls:\s*cemuControls/);
    assert.doesNotMatch(panelSource, /<controllerProfile/);
});

test('Cemu device scan keeps only current explicitly Wizard-owned selectable devices', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const filterStart = panelSource.indexOf('const isCurrentWizardCemuDevice');
    const filterEnd = panelSource.indexOf('const cemuBindingFailureMessage');
    const filterSource = panelSource.slice(filterStart, filterEnd);

    assert.ok(filterStart > -1, 'current Cemu device filter must exist');
    assert.match(filterSource, /device\.connected === true/);
    assert.match(filterSource, /device\.selectable_by_wizard === true/);
    assert.match(filterSource, /domain === 'controller_wizard'/);
    assert.match(filterSource, /deviceId !== 'saved-gamepad-preferences'/);
    assert.match(filterSource, /saved\|preference\|offline/);
    assert.doesNotMatch(filterSource, /controller_chuck/);
    assert.doesNotMatch(filterSource, /led_blinky/);
});

test('Cemu live-device filter handles zero, one, and multiple eligible controllers without substitution', () => {
    const livePad = (deviceId) => ({
        device_id: deviceId,
        connected: true,
        selectable_by_wizard: true,
        controller_domain: 'controller_wizard',
        source: 'live_device_scan',
    });
    const rejected = [
        { ...livePad('offline'), connected: false },
        { ...livePad('saved-gamepad-preferences'), source: 'saved_gamepad_preferences' },
        { ...livePad('chuck'), controller_domain: 'controller_chuck' },
        { ...livePad('blinky'), controller_domain: 'led_blinky' },
        { ...livePad('blocked'), selectable_by_wizard: false },
        { ...livePad('missing-id'), device_id: '' },
        { ...livePad('missing-connected'), connected: undefined },
    ];

    assert.deepEqual(rejected.filter(isCurrentWizardCemuDevice), []);
    assert.deepEqual([livePad('pad-1')].filter(isCurrentWizardCemuDevice).map(device => device.device_id), ['pad-1']);
    assert.deepEqual(
        [livePad('pad-1'), livePad('pad-2')].filter(isCurrentWizardCemuDevice).map(device => device.device_id),
        ['pad-1', 'pad-2'],
    );
});

test('Cemu device request identity rejects responses after a selection generation or device switch', () => {
    const inFlightRequest = { generation: 4, deviceId: 'pad-1' };

    assert.equal(cemuDeviceRequestMatchesCurrent(inFlightRequest, 4, 'pad-1'), true);
    assert.equal(cemuDeviceRequestMatchesCurrent(inFlightRequest, 5, 'pad-1'), false);
    assert.equal(cemuDeviceRequestMatchesCurrent(inFlightRequest, 4, 'pad-2'), false);
    assert.equal(cemuDeviceRequestMatchesCurrent(inFlightRequest, 5, 'pad-2'), false);
});

test('Cemu preview, proposed, preflight, and Apply handlers ignore stale device responses', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const previewStart = panelSource.indexOf('const handleCemuControllerProfilePreview');
    const proposedStart = panelSource.indexOf('const handleCemuControllerProfileProposedConfig');
    const applyPlanStart = panelSource.indexOf('const handleCemuControllerProfileApplyPlan');
    const applyStart = panelSource.indexOf('const handleCemuControllerProfileApply = useCallback');
    const restoreStart = panelSource.indexOf('const handleCemuControllerProfileRestore = useCallback');
    const handlers = [
        panelSource.slice(previewStart, panelSource.indexOf('const handleCemuControllerProfileBackupsList')),
        panelSource.slice(proposedStart, panelSource.indexOf('const handleCemuControllerProfileSelectBackup')),
        panelSource.slice(applyPlanStart, applyStart),
        panelSource.slice(applyStart, restoreStart),
    ];

    for (const handlerSource of handlers) {
        assert.match(handlerSource, /const requestIdentity = captureCemuDeviceRequest/);
        assert.match(handlerSource, /if \(!cemuDeviceRequestIsCurrent\(requestIdentity\)\) return;/);
        assert.match(handlerSource, /if \(cemuDeviceRequestIsCurrent\(requestIdentity\)\)/);
    }
});

test('Cemu device roster is read-only, blank by default, and never auto-selects the only controller', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const scanStart = panelSource.indexOf('const handleCemuControllerDeviceScan');
    const selectionStart = panelSource.indexOf('const handleCemuControllerDeviceSelection');
    const scanSource = panelSource.slice(scanStart, selectionStart);

    assert.match(panelSource, /useState\(''\)/);
    assert.match(scanSource, /ENDPOINTS\.devices/);
    assert.match(scanSource, /method:\s*'GET'/);
    assert.match(scanSource, /scope:\s*'state'/);
    assert.match(scanSource, /typeof data\?\.error === 'string'/);
    assert.match(scanSource, /replaceCemuSelectedDevice\(''\)/);
    assert.match(scanSource, /const deviceIdCounts = eligibleDevices\.reduce/);
    assert.match(scanSource, /deviceIdCounts\.get\(device\.device_id\.trim\(\)\) === 1/);
    assert.doesNotMatch(scanSource, /devices\[0\]/);
    assert.doesNotMatch(scanSource, /find\(/);
    assert.doesNotMatch(scanSource, /saved-gamepad-preferences/);
});

test('Cemu selection and re-detection invalidate device-bound state but leave Restore independent', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const invalidationStart = panelSource.indexOf('const invalidateCemuDeviceBoundState');
    const scanStart = panelSource.indexOf('const handleCemuControllerDeviceScan');
    const invalidationSource = panelSource.slice(invalidationStart, scanStart);

    assert.match(invalidationSource, /setCemuPreviewState/);
    assert.match(invalidationSource, /setCemuProposedConfigState/);
    assert.match(invalidationSource, /setCemuApplyPlanState/);
    assert.match(invalidationSource, /setCemuApplyArmed\(false\)/);
    assert.match(invalidationSource, /setCemuApplyState/);
    assert.match(panelSource, /setCemuDeviceScanLoading\(false\)/);
    assert.doesNotMatch(invalidationSource, /setCemuRestoreState/);
    assert.doesNotMatch(invalidationSource, /setCemuRestoreArmed/);
});

test('Cemu preview and later guarded intents bind to the explicitly reviewed device', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const previewStart = panelSource.indexOf('const handleCemuControllerProfilePreview');
    const backupsStart = panelSource.indexOf('const handleCemuControllerProfileBackupsList');
    const previewSource = panelSource.slice(previewStart, backupsStart);

    assert.match(previewSource, /const requestIdentity = captureCemuDeviceRequest\(\)/);
    assert.match(previewSource, /if \(!requestIdentity\)/);
    assert.match(previewSource, /device_id:\s*requestIdentity\.deviceId/);
    assert.match(previewSource, /result\.device_id !== requestIdentity\.deviceId/);
    assert.match(panelSource, /The selected controller is no longer the reviewed live device\. Re-detect it and rerun Cemu preview\./);
    assert.match(panelSource, /code\.includes\('controller_device'\)/);
    assert.match(panelSource, /device_id:\s*deviceId\.trim\(\)/);
    assert.doesNotMatch(previewSource, /x-device-id/);
    assert.doesNotMatch(previewSource, /joystick_index/);
    assert.doesNotMatch(previewSource, /interface:/);
});

test('Cemu proposed-config stale fingerprint path asks user to rerun preview', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const proposedStart = panelSource.indexOf('const handleCemuControllerProfileProposedConfig');
    const nextHandlerStart = panelSource.indexOf('const handleCemuControllerProfileSelectBackup');
    const handlerSource = panelSource.slice(proposedStart, nextHandlerStart);

    assert.match(handlerSource, /response\.status === 409/);
    assert.match(handlerSource, /Preview changed; rerun preview\./);
});

test('Cemu apply-plan display request uses structured intent and selected backup metadata', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const applyPlanStart = panelSource.indexOf('const handleCemuControllerProfileApplyPlan');
    const nextHandlerStart = panelSource.indexOf('const handleCemuControllerProfileApply = useCallback');
    const handlerSource = panelSource.slice(applyPlanStart, nextHandlerStart);

    assert.match(handlerSource, /ENDPOINTS\.cemuControllerProfileApplyPlan/);
    assert.match(handlerSource, /preview_fingerprint:\s*previewFingerprint/);
    assert.match(handlerSource, /backup_metadata_relative_path:\s*backupMetadataRelativePath/);
    assert.match(handlerSource, /\bintent,/);
    assert.match(handlerSource, /expected_proposed_hash:\s*proposedHash/);
    assert.match(handlerSource, /correlation_id:\s*correlationId/);
    assert.match(handlerSource, /buildCemuProposedConfigIntent\(previewResult, userProfileId\)/);
    assert.match(handlerSource, /cemuSelectedBackupMetadataRelativePathFromList\(/);
    assert.doesNotMatch(handlerSource, /proposed_xml_text/);
    assert.doesNotMatch(handlerSource, /current_profile_xml_text/);
    assert.doesNotMatch(handlerSource, /operator_confirmation_phrase/);
    assert.doesNotMatch(handlerSource, /confirmation_phrase/);
    assert.doesNotMatch(handlerSource, /apply_plan_hash:/);
    assert.doesNotMatch(handlerSource, /accept_environmental_proof_drift/);
    assert.doesNotMatch(handlerSource, /<controllerProfile/);
});

test('Cemu apply-plan request blocks without proposed hash or selected backup', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const applyPlanStart = panelSource.indexOf('const handleCemuControllerProfileApplyPlan');
    const nextHandlerStart = panelSource.indexOf('const handleCemuControllerProfileApply = useCallback');
    const handlerSource = panelSource.slice(applyPlanStart, nextHandlerStart);

    assert.match(handlerSource, /Generate the proposed diff first\./);
    assert.match(handlerSource, /Select a saved backup first\./);
    assert.match(handlerSource, /Run preview first\./);
    assert.match(handlerSource, /if \(!proposedHash\)/);
    assert.match(handlerSource, /if \(!backupMetadataRelativePath\)/);
});

test('Cemu apply-plan stale and hash mismatch responses use safe read-only messages', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const applyPlanStart = panelSource.indexOf('const handleCemuControllerProfileApplyPlan');
    const nextHandlerStart = panelSource.indexOf('const handleCemuControllerProfileApply = useCallback');
    const handlerSource = panelSource.slice(applyPlanStart, nextHandlerStart);

    assert.match(handlerSource, /response\.status === 409/);
    assert.match(handlerSource, /expected_proposed_hash_mismatch/);
    assert.match(handlerSource, /The proposed change is out of date\. Regenerate the proposed diff and try again\./);
    assert.match(handlerSource, /Your Cemu profile changed since preview\. Rerun preview, then regenerate the diff\./);
});

test('Cemu backup metadata binding is sourced from backup-list rows or refreshed backup-create rows only', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');

    assert.match(panelSource, /const cemuBackupMetadataRelativePath = /);
    assert.match(panelSource, /metadata_relative_path \|\| backup\?\.backup_metadata_relative_path/);
    assert.match(panelSource, /CEMU_METADATA_RELATIVE_PATH_PATTERN/);
    assert.match(panelSource, /cemuSelectedBackupMetadataRelativePathFromList\(/);
    assert.match(panelSource, /cemuSelectedRestoreEligibleBackupMetadataRelativePathFromList\(/);
    assert.match(panelSource, /setCemuSelectedBackupMetadataRelativePath\(selectedPath\)/);
    assert.match(panelSource, /cemuSelectedBackupMetadataRelativePathFromList\(refreshResult, createdMetadataRelativePath\)/);
    assert.doesNotMatch(panelSource, /backup_metadata_relative_path:\s*[^,]*document/);
});

test('frontend Cemu read handlers and lane contain no Cemu operator confirmation phrases', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');
    const readSource = `${cemuReadHandlerSources(panelSource).join('\n')}\n${laneSource}`;

    for (const phrase of cemuOperatorPhrases()) {
        assert.ok(!readSource.includes(phrase), `${phrase} must not appear in Cemu read UI source`);
    }
});

test('Cemu write handlers use explicit programmatic acknowledgement constants only', () => {
    const panelSource = readWizardSource('useCemuControllerProfile.js');
    const backupCreateHandler = cemuBackupCreateHandlerSource(panelSource);
    const applyHandler = cemuApplyHandlerSource(panelSource);
    const restoreHandler = cemuRestoreHandlerSource(panelSource);

    assert.match(panelSource, /const CEMU_BACKUP_CREATE_ROUTE_ACKNOWLEDGEMENT = 'BACKUP CEMU CONTROLLER PROFILE';/);
    assert.match(panelSource, /const CEMU_APPLY_ROUTE_ACKNOWLEDGEMENT = 'APPLY CEMU CONTROLLER PROFILE';/);
    assert.match(panelSource, /const CEMU_RESTORE_ROUTE_ACKNOWLEDGEMENT = 'RESTORE CEMU CONTROLLER PROFILE';/);
    assert.doesNotMatch(panelSource, /CEMU_[A-Z_]*ACKNOWLEDGEMENT[^;]*\.join\(' '\)/);
    assert.match(backupCreateHandler, /operator_confirmation_phrase:\s*CEMU_BACKUP_CREATE_ROUTE_ACKNOWLEDGEMENT/);
    assert.doesNotMatch(backupCreateHandler, /CEMU_APPLY_ROUTE_ACKNOWLEDGEMENT/);
    assert.doesNotMatch(backupCreateHandler, /CEMU_RESTORE_ROUTE_ACKNOWLEDGEMENT/);
    assert.match(applyHandler, /operator_confirmation_phrase:\s*CEMU_APPLY_ROUTE_ACKNOWLEDGEMENT/);
    assert.doesNotMatch(applyHandler, /CEMU_BACKUP_CREATE_ROUTE_ACKNOWLEDGEMENT/);
    assert.doesNotMatch(applyHandler, /CEMU_RESTORE_ROUTE_ACKNOWLEDGEMENT/);
    assert.match(restoreHandler, /operator_confirmation_phrase:\s*CEMU_RESTORE_ROUTE_ACKNOWLEDGEMENT/);
    assert.doesNotMatch(restoreHandler, /CEMU_BACKUP_CREATE_ROUTE_ACKNOWLEDGEMENT/);
    assert.doesNotMatch(restoreHandler, /CEMU_APPLY_ROUTE_ACKNOWLEDGEMENT/);
});

test('Cemu drawer requires explicit current-controller selection and supports safe re-detection', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');

    assert.match(laneSource, /const deviceScanRequestedRef = useRef\(false\)/);
    assert.match(laneSource, /onRefreshPreview\?\.\(\{ action: 'rescan_devices' \}\)/);
    assert.match(laneSource, /value=\{selectedDeviceId\}/);
    assert.match(laneSource, /<option value="">Select a current controller<\/option>/);
    assert.match(laneSource, /action:\s*'select_device'/);
    assert.match(laneSource, /action:\s*'rescan_devices'/);
    assert.match(laneSource, /Re-detect Controllers/);
    assert.match(laneSource, /disabled=\{deviceScanLoading \|\| deviceRequestLocked\}/);
    assert.match(laneSource, /const deviceRequestLocked = deviceScan\.requestLocked === true/);
    assert.match(laneSource, /disabled=\{cemuPreviewLoading \|\| deviceScanLoading \|\| !selectedDeviceId\}/);
    assert.doesNotMatch(laneSource, /liveDevices\[0\]/);
    assert.doesNotMatch(laneSource, /defaultValue=/);
});

test('Cemu drawer shows no-device and scan failures without locking rollback Restore', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');
    const selectorStart = laneSource.indexOf('<div className="wiz-cemu-readonly-actions">');
    const previewGridStart = laneSource.indexOf('<div className="wiz-cemu-readonly-grid">');
    const selectorSource = laneSource.slice(selectorStart, previewGridStart);

    assert.match(selectorSource, /No current Controller Wizard gamepad is eligible for Cemu/);
    assert.match(selectorSource, /deviceScan\.error/);
    assert.match(selectorSource, /Restore remains available from an eligible rollback backup even if that controller disconnects/);
    assert.doesNotMatch(selectorSource, /onRestoreArmChange/);
    assert.doesNotMatch(selectorSource, /onRequestRestore/);
});

test('CemuControllerProfileLane is presentational and avoids absolute-path fields', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');

    assert.doesNotMatch(laneSource, /fetch\s*\(/);
    assert.doesNotMatch(laneSource, /\/api\/local/);
    for (const phrase of cemuOperatorPhrases()) {
        assert.ok(!laneSource.includes(phrase), `${phrase} must not appear in the lane`);
    }
    assert.doesNotMatch(laneSource, /\.metadata_path\b/);
    assert.doesNotMatch(laneSource, /\.backup_path\b/);
    assert.doesNotMatch(laneSource, /\.original_path\b/);
    assert.doesNotMatch(laneSource, /\.chosen_candidate\.path\b/);
    assert.doesNotMatch(laneSource, /Object\.entries/);
    assert.doesNotMatch(laneSource, /JSON\.stringify/);
});

test('CemuControllerProfileLane uses operator-readable labels for read-only data', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');

    assert.match(laneSource, /Profile file/);
    assert.match(laneSource, /Config type/);
    assert.match(laneSource, /Preview fingerprint/);
    assert.match(laneSource, /Current file hash/);
    assert.match(laneSource, /Target identity hash/);
    assert.match(laneSource, /Backup folder/);
    assert.match(laneSource, /Backups found/);
    assert.match(laneSource, /Next safe step/);
});

test('CemuControllerProfileLane frames backup-create as rollback safety preparation', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');

    assert.match(laneSource, /Rollback backup preparation/);
    assert.match(laneSource, /Safety step only\./);
    assert.match(laneSource, /It does not change the live Cemu controller profile\./);
    assert.match(laneSource, /Prepare rollback backup/);
    assert.match(laneSource, /disabled=\{!canRequestBackupCreate\}/);
    assert.match(laneSource, /backupCreateBlockReason/);
    assert.match(laneSource, /Rollback backup preparation is not available in this build\./);
    assert.match(laneSource, /Preview did not return a target identity hash/);
});

test('CemuControllerProfileLane renders backup-create response fields without absolute paths', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');

    assert.match(laneSource, /backupCreateResult\?\.backup_artifact/);
    assert.match(laneSource, /Prepared backup metadata/);
    assert.match(laneSource, /relativeText\(createdBackupMetadataRelativePath\)/);
    assert.match(laneSource, /backupCreateArtifact\?\.backup_relative_path/);
    assert.match(laneSource, /backupCreateArtifact\?\.original_relative_path/);
    assert.match(laneSource, /backupCreateResult\.fingerprints\?\.backup_artifact_hash/);
    assert.match(laneSource, /backupCreateResult\.fingerprints\?\.target_identity_hash/);
    assert.match(laneSource, /Backup list refreshed/);
    assert.match(laneSource, /Selection after refresh/);
    assert.match(laneSource, /backupCreateWarnings\(backupCreateResult\)/);
});

test('CemuControllerProfileLane frames the proposed diff as read-only backend output', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');

    assert.match(laneSource, /Read-only proposed Cemu diff/);
    assert.match(laneSource, /No Cemu files are changed here\./);
    assert.match(laneSource, /Apply stays locked until pre-flight succeeds and the checkbox is armed\./);
    assert.match(laneSource, /The XML is generated by the backend, not edited in the browser\./);
    assert.match(laneSource, /Generate proposed diff/);
    assert.match(laneSource, /disabled=\{cemuProposedConfigLoading \|\| !previewFingerprint \|\| !cemuIntentAvailable\}/);
    assert.match(laneSource, /Run preview first\./);
});

test('CemuControllerProfileLane renders proposed-config response fields read-only', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');

    assert.match(laneSource, /proposedResult\.proposed_hash/);
    assert.match(laneSource, /proposedResult\.preview_fingerprint/);
    assert.match(laneSource, /proposedResult\.target_relative_path/);
    assert.match(laneSource, /proposedResult\.unified_diff_lines/);
    assert.match(laneSource, /proposedResult\.safety\?\.live_write_authority/);
    assert.match(laneSource, /proposedResult\.provenance\?\.source/);
    assert.match(laneSource, /proposedResult\.unified_diff/);
    assert.match(laneSource, /Backend-generated Cemu unified diff/);
});

test('CemuControllerProfileLane renders backend-sourced backup eligibility fields read-only', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');
    const helperStart = laneSource.indexOf('const backupIsRestoreEligible');
    const helperEnd = laneSource.indexOf('const backupEligibilityLabel');
    const restoreEligibilityHelper = laneSource.slice(helperStart, helperEnd);

    assert.match(restoreEligibilityHelper, /backup\?\.restore_eligible === true/);
    assert.doesNotMatch(restoreEligibilityHelper, /backup_exists/);
    assert.doesNotMatch(restoreEligibilityHelper, /backup_sha256_matches_metadata/);
    assert.doesNotMatch(restoreEligibilityHelper, /backupMetadataRelativePath/);
    assert.doesNotMatch(restoreEligibilityHelper, /metadataRelativePath/);

    assert.match(laneSource, /Pre-flight/);
    assert.match(laneSource, /backupEligibilityLabel\(backup\)/);
    assert.match(laneSource, /backupEligibilityDetail\(backup\)/);
    assert.match(laneSource, /formatBackendBooleanLabel\(backup\?\.backup_exists\)/);
    assert.match(laneSource, /Hash matches metadata/);
    assert.match(laneSource, /formatBackendBooleanLabel\(backup\?\.backup_sha256_matches_metadata\)/);
    assert.match(laneSource, /backup\?\.config_kind \|\| 'not reported'/);
});

test('CemuControllerProfileLane blocks ineligible backups from selection and pre-flight', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');

    assert.match(laneSource, /const canSelectBackup = backupIsRestoreEligible\(backup\) && Boolean\(metadataRelativePath\);/);
    assert.match(laneSource, /disabled=\{!canSelectBackup\}/);
    assert.match(
        laneSource,
        /if \(canSelectBackup\) \{\s+onSelectBackup\?\.\(metadataRelativePath\);\s+\}/,
    );
    assert.match(laneSource, /const selectedBackupRestoreEligible = backupIsRestoreEligible\(selectedBackupFromList\);/);
    assert.match(laneSource, /&& selectedBackupRestoreEligible/);
    assert.match(laneSource, /disabled=\{!canRequestApplyPlan\}/);
});

test('CemuControllerProfileLane shows a read-only blocker for selected ineligible backups', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');

    assert.match(laneSource, /selectedBackupEligibilityBlocker/);
    assert.match(laneSource, /The selected backup is not restore eligible according to the backend\./);
    assert.match(laneSource, /Select a backup marked eligible before running this read-only pre-flight check\./);
    assert.match(laneSource, /const applyPlanBlockReason = selectedBackupEligibilityBlocker/);
});

test('CemuControllerProfileLane exposes Apply and Restore without raw XML, endpoints, or typed phrases', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');

    assert.doesNotMatch(laneSource, /operator_confirmation_phrase/);
    assert.doesNotMatch(laneSource, /confirmation_phrase/);
    assert.doesNotMatch(laneSource, /proposed_xml_text/);
    assert.doesNotMatch(laneSource, /current_profile_xml_text/);
    assert.doesNotMatch(laneSource, /apply_plan_hash:/);
    assert.doesNotMatch(laneSource, /accept_environmental_proof_drift/);
    assert.doesNotMatch(laneSource, /\btarget_path\b/);
    assert.doesNotMatch(laneSource, /\bbackup_path\b/);
    assert.doesNotMatch(laneSource, /\boriginal_path\b/);
    assert.doesNotMatch(laneSource, /\bmetadata_path\b/);
    assert.doesNotMatch(laneSource, /scope:\s*['"]config['"]/);
    assert.doesNotMatch(laneSource, /MUTATION_SCOPE/);
    assert.doesNotMatch(laneSource, /\/cemu\/controller-profile\/backups\/create/);
    assert.doesNotMatch(laneSource, /\/cemu\/controller-profile\/apply/);
    assert.doesNotMatch(laneSource, /\/cemu\/controller-profile\/restore/);
    assert.match(laneSource, /Apply controller profile/);
    assert.match(laneSource, /Restore controller profile/);
    assert.doesNotMatch(laneSource, />\s*Save\s*</);
    assert.doesNotMatch(laneSource, />\s*Write\s*</);
    assert.doesNotMatch(laneSource, />\s*Create backup\s*</);
    assert.doesNotMatch(laneSource, /<textarea/);
    assert.doesNotMatch(laneSource, /type="text"/);
});

test('CemuControllerProfileLane frames apply-plan display as a pre-flight gate', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');

    assert.match(laneSource, /Pre-flight check/);
    assert.match(laneSource, /Run pre-flight check/);
    assert.match(laneSource, /This confirms your selected backup matches, the proposed hash is current, and Cemu is closed before the Apply lane can write\./);
    assert.match(laneSource, /This is a pre-flight check only\. Nothing was written\./);
    assert.match(laneSource, /Select or prepare a backend-eligible rollback backup before running the pre-flight check\./);
    assert.match(laneSource, /disabled=\{!canRequestApplyPlan\}/);
});

test('CemuControllerProfileLane renders apply-plan hashes readiness and blockers read-only', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');

    assert.match(laneSource, /applyPlanHash\(applyPlanResult\)/);
    assert.match(laneSource, /applyPlanProposedHash\(applyPlanResult\)/);
    assert.match(laneSource, /applyPlanPreviewFingerprint\(applyPlanResult\)/);
    assert.match(laneSource, /readinessLabel\(applyPlanResult\)/);
    assert.match(laneSource, /blockerLabel\(blocker\)/);
    assert.match(laneSource, /ready_to_apply_without_consent_synthetic/);
    assert.match(laneSource, /Apply arm step:/);
    assert.match(laneSource, /Pre-flight blockers/);
    assert.match(laneSource, /live_write_authority/);
    assert.match(laneSource, /This is a pre-flight check only\. Nothing was written\./);
});

test('CemuControllerProfileLane Apply lane gates on ready pre-flight, eligible backup, drift checks, and arm checkbox', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');

    assert.match(laneSource, /Apply controller profile/);
    assert.match(laneSource, /wiz-cemu-apply-danger/);
    assert.match(laneSource, /const showApplyActionButton = Boolean\(canRequestApply \|\| cemuApplyLoading\)/);
    assert.match(laneSource, /showApplyActionButton \? \(/);
    assert.match(laneSource, /wiz-cemu-action-standby/);
    assert.match(laneSource, /The write button appears only after the action is armed\./);
    assert.match(laneSource, /type="checkbox"/);
    assert.match(laneSource, /checked=\{Boolean\(cemuApplyArmed\)\}/);
    assert.match(laneSource, /disabled=\{!canArmApply\}/);
    assert.match(laneSource, /disabled=\{!canRequestApply\}/);
    assert.match(laneSource, /applyPlanReadyWithoutConsent/);
    assert.match(laneSource, /cemuIntentAvailable/);
    assert.match(laneSource, /selectedBackupRestoreEligible/);
    assert.match(laneSource, /currentApplyPlanPreviewFingerprint === previewFingerprint/);
    assert.match(laneSource, /currentApplyPlanProposedHash === proposedHash/);
    assert.match(laneSource, /currentApplyPlanBackupMetadataPath === selectedBackupPath/);
    assert.match(laneSource, /!cemuApplyArmed/);
    assert.match(laneSource, /Ready but not armed\./);
    assert.match(laneSource, /armed/);
    assert.match(laneSource, /applying/);
    assert.match(laneSource, /success/);
    assert.match(laneSource, /failure/);
    assert.doesNotMatch(laneSource, /placeholder=/);
});

test('CemuControllerProfileLane renders Apply success and failure fields through safe display helpers', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');

    assert.match(laneSource, /Live Cemu controller profile was applied\. The rollback backup is retained\./);
    assert.match(laneSource, /applyResult\.route_status/);
    assert.match(laneSource, /applyResult\.service_status/);
    assert.match(laneSource, /applyResultApplyPlanHash\(applyResult\)/);
    assert.match(laneSource, /relativeText\(applyBackupMetadataPath\)/);
    assert.match(laneSource, /relativeText\(applyResult\.audit_log_ref\)/);
    assert.match(laneSource, /safeDisplayText\(cemuApplyState\.error\)/);
    assert.match(laneSource, /applyWarnings\(applyResult\)/);
});

test('CemuControllerProfileLane Restore lane gates on eligible backup and restore arm checkbox only', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');
    const restoreGateStart = laneSource.indexOf('const restoreAlreadySucceeded');
    const restoreGateEnd = laneSource.indexOf('const restoreBackupReference');
    const restoreMarkupStart = laneSource.indexOf('wiz-cemu-restore-danger');
    const restoreMarkupEnd = laneSource.indexOf('<div className="wiz-cemu-readonly-backups">');
    const restoreLaneSource = [
        laneSource.slice(restoreGateStart, restoreGateEnd),
        laneSource.slice(restoreMarkupStart, restoreMarkupEnd),
    ].join('\n');

    assert.ok(restoreGateStart > -1, 'Restore gate calculations must exist');
    assert.ok(restoreGateEnd > restoreGateStart, 'Restore gate calculations must end before result references');
    assert.ok(restoreMarkupStart > -1, 'Restore lane markup must exist');
    assert.ok(restoreMarkupEnd > restoreMarkupStart, 'Restore lane markup must end before backup list');

    assert.match(restoreLaneSource, /Restore controller profile/);
    assert.match(restoreLaneSource, /wiz-cemu-restore-danger/);
    assert.match(restoreLaneSource, /const showRestoreActionButton = Boolean\(canRequestRestore \|\| cemuRestoreLoading\)/);
    assert.match(restoreLaneSource, /showRestoreActionButton \? \(/);
    assert.match(restoreLaneSource, /wiz-cemu-action-standby/);
    assert.match(restoreLaneSource, /The restore button appears only after the action is armed\./);
    assert.match(restoreLaneSource, /checked=\{Boolean\(cemuRestoreArmed\)\}/);
    assert.match(restoreLaneSource, /disabled=\{!canArmRestore\}/);
    assert.match(restoreLaneSource, /disabled=\{!canRequestRestore\}/);
    assert.match(restoreLaneSource, /selectedBackupRestoreEligible/);
    assert.match(restoreLaneSource, /!cemuRestoreLoading/);
    assert.match(restoreLaneSource, /!cemuApplyLoading/);
    assert.match(restoreLaneSource, /!cemuApplyPlanLoading/);
    assert.match(restoreLaneSource, /!cemuBackupsLoading/);
    assert.match(restoreLaneSource, /restoreAlreadySucceeded/);
    assert.match(restoreLaneSource, /Ready but not armed\./);
    assert.match(restoreLaneSource, /restoring/);
    assert.match(restoreLaneSource, /success/);
    assert.match(restoreLaneSource, /failure/);
    assert.doesNotMatch(restoreLaneSource, /previewFingerprint\s+&&\s+selectedBackupPath/);
    assert.doesNotMatch(restoreLaneSource, /proposedHash\s+&&\s+selectedBackupPath/);
    assert.doesNotMatch(restoreLaneSource, /applyPlanReadyWithoutConsent\s+&&\s+selectedBackupPath/);
    assert.doesNotMatch(restoreLaneSource, /placeholder=/);
});

test('CemuControllerProfileLane renders Restore success and failure fields through safe display helpers', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');

    assert.match(laneSource, /Live Cemu controller profile was restored from the selected backup\. A pre-restore backup was created and retained\./);
    assert.match(laneSource, /restoreResult\.route_status/);
    assert.match(laneSource, /restoreResult\.service_status/);
    assert.match(laneSource, /relativeText\(restoreBackupMetadataPath\)/);
    assert.match(laneSource, /relativeText\(restoreBackupFilePath\)/);
    assert.match(laneSource, /relativeText\(restorePreRestoreBackupPath\)/);
    assert.match(laneSource, /relativeText\(restorePreRestoreMetadataPath\)/);
    assert.match(laneSource, /relativeText\(restoreResult\.audit_log_ref\)/);
    assert.match(laneSource, /safeDisplayText\(cemuRestoreState\.error\)/);
    assert.match(laneSource, /restoreWarnings\(restoreResult\)/);
});

test('CemuControllerProfileLane selects backup metadata from table rows without text input', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');

    assert.match(laneSource, /backupMetadataRelativePath\(backup\)/);
    assert.match(laneSource, /onSelectBackup\?\.\(metadataRelativePath\)/);
    assert.match(laneSource, /selectedBackupMetadataRelativePath/);
    assert.match(laneSource, /Selected backup/);
    assert.match(laneSource, /type="checkbox"/);
    assert.doesNotMatch(laneSource, /type="text"/);
    assert.doesNotMatch(laneSource, /fetch\s*\(/);
    assert.doesNotMatch(laneSource, /\/api\/local/);
    assert.doesNotMatch(laneSource, /ENDPOINTS\./);
});

test('CemuControllerProfileLane displays only relative Cemu path fields', () => {
    const laneSource = readWizardSource('CemuControllerProfileLane.jsx');

    assert.match(laneSource, /chosen_candidate_relative_path/);
    assert.match(laneSource, /backup_relative_path/);
    assert.match(laneSource, /metadata_relative_path/);
    assert.match(laneSource, /original_relative_path/);
});

test('existing wizContextAssembler static invariants remain present', () => {
    const contextTestSource = readFileSync(
        new URL('./wizContextAssembler.test.js', import.meta.url),
        'utf8',
    );

    assert.match(contextTestSource, /chat context only exposes default-visible Wizard-owned emulator targets/);
    assert.match(contextTestSource, /live-write rule describes policy-gated Wizard lanes/);
    assert.match(contextTestSource, /Dolphin E5C source keeps preview\/apply\/restore Dolphin-specific and chat gated/);
});
