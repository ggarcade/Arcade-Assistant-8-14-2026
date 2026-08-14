import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

function readWizardSource(fileName) {
    return readFileSync(new URL(`../${fileName}`, import.meta.url), 'utf8');
}

test('AutoConfigureSection sends one guarded one-click request with a minimal server-owned payload', () => {
    const source = readWizardSource('AutoConfigureSection.jsx');
    const handlerStart = source.indexOf('const handlePrimaryConfigureAll = () =>');
    const handlerEnd = source.indexOf('const primaryReasonCode =', handlerStart);
    const handlerSource = source.slice(handlerStart, handlerEnd);
    const keyFactoryStart = source.indexOf('const newConfigureAllIdempotencyKey = () =>');
    const keyFactoryEnd = source.indexOf('const primaryInstalledTargetCount', keyFactoryStart);
    const keyFactorySource = source.slice(keyFactoryStart, keyFactoryEnd)
      .replaceAll('globalThis.crypto', 'runtimeCrypto');
    const fallbackKeyFactory = new Function(
      'runtimeCrypto',
      `${keyFactorySource}; return newConfigureAllIdempotencyKey;`,
    )({});

    assert.ok(handlerStart > -1, 'primary Configure All handler exists');
    assert.ok(handlerEnd > handlerStart, 'primary handler slice is bounded');
    assert.equal((source.match(/CONFIGURE ALL WIZARD TARGETS/g) || []).length, 1);
    assert.equal((handlerSource.match(/fetchJSON\(/g) || []).length, 1);
    assert.doesNotMatch(source, /\/auto-configure-all/);
    assert.match(handlerSource, /if \(primaryConfigureRequestRef\.current\)/);
    assert.match(handlerSource, /return primaryConfigureRequestRef\.current\.promise/);
    assert.match(handlerSource, /\/setup\/configure-all/);
    assert.match(
      handlerSource,
      /body:\s*{\s*user_profile_id:\s*userProfileId,\s*idempotency_key:\s*idempotencyKey,\s*}/,
    );
    assert.doesNotMatch(handlerSource, /device_id|dry_run|confirmation|plan_fingerprint/);
    assert.match(source, /disabled={primaryConfiguring}/);
    assert.match(source, /primaryConfigureRequestRef\.current = { idempotencyKey, promise: request }/);
    assert.match(handlerSource, /primaryConfigureRetryRef\.current/);
    assert.match(handlerSource, /retry\?\.userProfileId === userProfileId/);
    assert.match(handlerSource, /primaryConfigureRetryRef\.current = { userProfileId, idempotencyKey }/);
    assert.match(handlerSource, /reason_code \|\| ''\)\.toLowerCase\(\) === 'setup_in_progress'/);
    assert.match(handlerSource, /primaryConfigureRetryRef\.current = null/);
    assert.match(
      fallbackKeyFactory(),
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/,
    );
});

test('AutoConfigureSection maps simple results to plain language without exposing pairing internals', () => {
    const source = readWizardSource('AutoConfigureSection.jsx');
    const copyStart = source.indexOf('const PRIMARY_CONFIGURE_PAIRING_REASON_CODES');
    const copyEnd = source.indexOf('function PairControllersCard', copyStart);
    const primaryCopySource = source.slice(copyStart, copyEnd);
    const inProgressStart = primaryCopySource.indexOf('setup_in_progress:');
    const inProgressEnd = primaryCopySource.indexOf('setup_timed_out:', inProgressStart);
    const inProgressCopy = primaryCopySource.slice(inProgressStart, inProgressEnd);
    const messageFor = new Function(
      `${primaryCopySource}; return primaryConfigureMessage;`,
    )();

    assert.ok(copyStart > -1, 'primary copy section exists');
    assert.ok(copyEnd > copyStart, 'primary copy slice is bounded');
    assert.match(primaryCopySource, /Controllers are ready for/);
    assert.match(primaryCopySource, /Controllers are already ready for/);
    assert.match(primaryCopySource, /usually finishes in about three minutes/);
    assert.doesNotMatch(primaryCopySource, /up to three minutes/);
    assert.match(primaryCopySource, /controllers_missing:/);
    assert.match(primaryCopySource, /one_controller_found:/);
    assert.match(primaryCopySource, /controller_roster_still_settling:/);
    assert.match(primaryCopySource, /controller_ownership_ambiguous:/);
    assert.match(primaryCopySource, /golden_pair_unrecognized:/);
    assert.match(primaryCopySource, /game_system_setup_pending:/);
    assert.match(primaryCopySource, /emulator_running/);
    assert.match(primaryCopySource, /setup_in_progress:/);
    assert.match(primaryCopySource, /setup_timed_out:/);
    assert.match(primaryCopySource, /verification_failed_rolled_back/);
    assert.match(primaryCopySource, /recovery_required/);
    assert.match(primaryCopySource, /I found one handheld controller/);
    assert.match(primaryCopySource, /Controllers are still connecting/);
    assert.match(primaryCopySource, /Close \$\{systemName}/);
    assert.match(primaryCopySource, /No supported game systems were found/);
    assert.match(primaryCopySource, /installed game systems need a compatibility check/);
    assert.match(primaryCopySource, /previous settings were restored/);
    assert.match(primaryCopySource, /I need to pair the two handheld controllers once/);
    assert.doesNotMatch(primaryCopySource, /Open Advanced Controller Tools|technical attention/i);
    assert.match(inProgressCopy, /Controller setup is still running\. Wait a moment, then check again\./);
    assert.doesNotMatch(inProgressCopy, /nothing was changed|restored/i);
    assert.equal(
      messageFor({ status: 'rolled_back', reason_code: 'setup_timed_out' }),
      'Setup could not finish within three minutes. Previous settings were restored.',
    );
    assert.equal(
      messageFor({ status: 'needs_attention', reason_code: 'controller_ownership_ambiguous' }),
      'I need to pair the two handheld controllers once before setup can continue. Nothing was changed.',
    );
    assert.doesNotMatch(primaryCopySource, /VID|PID|ContainerID|not proven|power.?cycle/i);
    assert.doesNotMatch(primaryCopySource, /result\.message|result\.error/);
});

test('AutoConfigureSection keeps pairing contextual and removes the legacy technical batch surface', () => {
    const source = readWizardSource('AutoConfigureSection.jsx');

    assert.match(source, /const shouldShowPairControllers = \(/);
    assert.match(source, /PRIMARY_CONFIGURE_PAIRING_REASON_CODES\.has\(primaryReasonCode\)/);
    assert.match(source, /\{shouldShowPairControllers && \(/);
    assert.match(source, /<PairControllersCard/);
    assert.match(source, />Pair controllers</);
    assert.match(source, /START PAIRING/);
    assert.match(source, /RESET PAIRING/);
    assert.doesNotMatch(source, /Advanced Controller Tools|PREVIEW ADVANCED BATCH|APPLY READY LANES/);
    assert.doesNotMatch(source, /Rpcs3ControllerSetupCard|previewRpcs3|applyRpcs3|undoRpcs3/);
    assert.doesNotMatch(source, /\/auto-configure-all/);
});

test('Console Wizard dashboard detects gamepads and encoder boards together', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const hookSource = readWizardSource('useWizardGamepadDiagnostics.js');
    const dashboardSource = readWizardSource('DashboardTab.jsx');
    const scanStart = hookSource.indexOf('const handleDetectControllers = useCallback');
    const scanEnd = hookSource.indexOf('const handleWizardDeviceRoutingChange', scanStart);
    const scanSource = hookSource.slice(scanStart, scanEnd);

    assert.ok(scanStart > -1, 'handleDetectControllers exists');
    assert.ok(scanEnd > scanStart, 'handleDetectControllers slice is bounded');
    assert.match(panelSource, /controllers:\s*'\/api\/local\/console_wizard\/controllers\/all'/);
    assert.match(scanSource, /normalizeWizardControllerScanDevice/);
    assert.doesNotMatch(scanSource, /\/api\/local\/console\/encoder-boards/);
    assert.match(dashboardSource, /Detect Controllers/);
    assert.doesNotMatch(dashboardSource, /Scan Gamepads/);
    assert.match(dashboardSource, /Arcade encoder/);
    assert.doesNotMatch(dashboardSource, /Configure Wizard Targets/);
});

test('AutoConfigureSection leaves encoder and lighting diagnostics out of the customer path', () => {
    const source = readWizardSource('AutoConfigureSection.jsx');

    assert.doesNotMatch(source, /Controller Chuck device detected|LEDBlinky lighting hardware detected/);
    assert.doesNotMatch(source, /Rescan connected devices|No live controller detected|Saved mapping:/);
});

test('Console Wizard label selection ignores LED-Wiz and only chooses Wizard gamepads', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const hookSource = readWizardSource('useWizardGamepadDiagnostics.js');

    assert.match(panelSource, /const isLightingControllerScanDevice = \(device = \{\}\) =>/);
    assert.match(panelSource, /domain === 'led_blinky'/);
    assert.match(panelSource, /return 'led_controller'/);
    assert.match(hookSource, /primaryWizardGamepad/);
    assert.match(hookSource, /isWizardGamepadScanDevice\(device\)/);
    assert.doesNotMatch(hookSource, /setBackendControllerLabel\(controllers\.find\(device => device\.device_class === 'console_gamepad'\)\?\.name \|\| controllers\[0\]\?\.name \|\| ''\)/);
});

test('GamepadSetupOverlay target preview uses current Wizard backend truth', () => {
    const source = readWizardSource('GamepadSetupOverlay.jsx');

    assert.match(source, /console_wizard_current_backend_truth/);
    assert.match(source, /\/api\/local\/console_wizard\/cabinet-context/);
    assert.match(source, /\/api\/local\/console_wizard\/controller-config-preview/);
    assert.match(source, /chuck_owned_excluded/);
    assert.doesNotMatch(source, /\/api\/local\/console\/gamepad\/wizard-targets\/preview/);
    assert.doesNotMatch(source, /Stage 1/);
    assert.doesNotMatch(source, /not sanctioned/);
});

test('GamepadSetupOverlay previews the LaunchBox runtime and seals direct apply until protected Undo exists', () => {
    const source = readWizardSource('GamepadSetupOverlay.jsx');

    assert.match(source, /runtime_target/);
    assert.match(source, /runtime_alignment_status/);
    assert.match(source, /\/api\/local\/console_wizard\/devices/);
    assert.match(source, /\/api\/local\/console\/retroarch\/config\/preview/);
    assert.match(source, /joystick_index:\s*runtimeGamepadDevice\.joystick_index/);
    assert.match(source, /selectable_by_wizard === false/);
    assert.match(source, /user_profile_id:\s*userProfileId/);
    assert.match(source, /Review Controller Setup/);
    assert.match(source, /Applying to emulators becomes available after protected Undo is prepared/);
    assert.doesNotMatch(source, /\/api\/local\/console\/retroarch\/config\/apply/);
    assert.doesNotMatch(source, /confirmed:\s*true/);
    assert.doesNotMatch(source, /Confirm & Apply RetroArch Config/);
    assert.doesNotMatch(source, /setPhase\(['"]complete['"]\)/);
    assert.doesNotMatch(source, /config\/retroarch\/\$\{filename\}/);
});
