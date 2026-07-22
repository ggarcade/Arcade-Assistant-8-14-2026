import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

function readWizardSource(fileName) {
    return readFileSync(new URL(`../${fileName}`, import.meta.url), 'utf8');
}

test('AutoConfigureSection keeps one primary Wizard batch configure action', () => {
    const source = readWizardSource('AutoConfigureSection.jsx');

    assert.match(source, /CONFIGURE ALL WIZARD TARGETS/);
    assert.match(source, /APPLY READY LANES/);
    assert.doesNotMatch(source, /auto-configure\/dolphin/);
    assert.doesNotMatch(source, /auto-configure\/cemu/);
    assert.doesNotMatch(source, />DOLPHIN</);
    assert.doesNotMatch(source, />CEMU</);
    assert.match(source, /PARKED_WIZARD_TARGET_IDS = new Set\(\['xenia', 'vita3k'\]\)/);
    assert.match(source, /PARKED_WIZARD_TARGET_IDS\.has/);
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

test('AutoConfigureSection does not mask encoder boards with saved gamepad fallback', () => {
    const source = readWizardSource('AutoConfigureSection.jsx');

    assert.match(source, /const encoderDevices = devices\.filter\(isArcadeEncoderDevice\)/);
    assert.match(source, /devices\.length === 0 && controllerNameOverride/);
    assert.match(source, /Controller Chuck device detected/);
    assert.match(source, /arcade\/cabinet encoder, not a handheld gamepad/);
});

test('AutoConfigureSection excludes LEDBlinky lighting hardware from Wizard primary device', () => {
    const source = readWizardSource('AutoConfigureSection.jsx');

    assert.match(source, /const isLightingDevice = \(device = \{\}\) =>/);
    assert.match(source, /domain === 'led_blinky'/);
    assert.match(source, /role === 'led_controller'/);
    assert.match(source, /selectable_by_wizard === false/);
    assert.doesNotMatch(source, /devices\.find\(d => !isArcadeEncoderDevice\(d\) && \(d\.num_buttons \|\| 0\) > 0\)/);
    assert.match(source, /LEDBlinky lighting hardware detected/);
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

test('GamepadSetupOverlay applies the proven LaunchBox RetroArch runtime preview', () => {
    const source = readWizardSource('GamepadSetupOverlay.jsx');

    assert.match(source, /runtime_target/);
    assert.match(source, /runtime_alignment_status/);
    assert.match(source, /\/api\/local\/console_wizard\/devices/);
    assert.match(source, /joystick_index:\s*runtimeGamepadDevice\.joystick_index/);
    assert.match(source, /selectable_by_wizard === false/);
    assert.match(source, /user_profile_id:\s*userProfileId/);
    assert.match(source, /preview_id:\s*configPreview\.preview_id/);
    assert.match(source, /confirmed:\s*true/);
    assert.match(source, /Confirm & Apply RetroArch Config/);
    assert.match(source, /RetroArch Configuration Needs Attention/);
    assert.doesNotMatch(source, /config\/retroarch\/\$\{filename\}/);
});
