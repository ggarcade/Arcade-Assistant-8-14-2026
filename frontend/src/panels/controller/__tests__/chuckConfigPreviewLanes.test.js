// Controller Chuck Config Preview Lanes — Write-Authority Guard Tests (Phase 2b)
// Agent: Controller Chuck (arcade cabinet controls) | 4 domains | All write-enabled
//
// These tests verify write-authority safety for ALL 4 Chuck lanes:
//   - MAME, MAME Gamepad, Model 2, Supermodel
//
// All 4 lanes are now write-enabled. Each lane:
//   - Imports shared previewLaneSafety.jsx
//   - Does NOT make its own fetch calls (parent handles all network)
//   - Accepts onApply/onRestore props from parent
//   - Conditionally renders write controls based on write_support
//   - Does NOT reference ConsoleWizard in executable code
//
// Convention: node:assert/strict + global test() to match the 12 Wizard suites

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

function readChuckSource(fileName) {
    return readFileSync(new URL(`../${fileName}`, import.meta.url), 'utf8');
}

function readChuckPanelSource() {
    return readChuckSource('ControllerChuckPanel.jsx');
}

function readPanelKitSource(fileName) {
    return readFileSync(new URL(`../../_kit/${fileName}`, import.meta.url), 'utf8');
}

function readHookSource(fileName) {
    return readFileSync(new URL(`../../../hooks/${fileName}`, import.meta.url), 'utf8');
}

function readComponentSource(fileName) {
    return readFileSync(new URL(`../../../components/${fileName}`, import.meta.url), 'utf8');
}

function readChuckReadinessSource() {
    return readChuckSource('ChuckReadinessStrip.jsx');
}

function readChuckPromptSource() {
    return readFileSync(new URL('../../../../../prompts/controller_chuck.prompt', import.meta.url), 'utf8');
}

// ── Lane file list ────────────────────────────────────────────────────────

const LANE_FILES = [
    { file: 'MameControllerConfigLane.jsx',         emulator: 'mame',           label: 'MAME' },
    { file: 'MameGamepadControllerConfigLane.jsx',   emulator: 'mame_gamepad',   label: 'MAME Gamepad' },
    { file: 'Model2ControllerConfigLane.jsx',        emulator: 'model2',         label: 'Model 2' },
    { file: 'SupermodelControllerConfigLane.jsx',    emulator: 'supermodel',     label: 'Supermodel' },
];

// ── Per-lane tests (all write-enabled) ────────────────────────────────────

for (const { file, emulator, label } of LANE_FILES) {
    const source = readChuckSource(file);

    test(`${label} lane imports from shared previewLaneSafety.jsx`, () => {
        assert.match(source, /from\s+['"]\.\.\/console-wizard\/previewLaneSafety\.jsx['"]/);
    });

    test(`${label} lane does NOT make its own fetch calls`, () => {
        assert.doesNotMatch(source, /\bfetch\s*\(/);
    });

    test(`${label} lane accepts write props from parent (onApply, onRestore)`, () => {
        assert.match(source, /onApply/);
        assert.match(source, /onRestore/);
    });

    test(`${label} lane conditionally renders write controls based on write_support`, () => {
        assert.match(source, /writeEnabled/);
        assert.match(source, /write_support/);
    });

    test(`${label} lane does NOT reference ConsoleWizard in executable code`, () => {
        const nonCommentLines = source.split('\n').filter(
            (line) => !line.trim().startsWith('*') && !line.trim().startsWith('//')
        );
        const codeOnly = nonCommentLines.join('\n');
        assert.doesNotMatch(codeOnly, /ConsoleWizard/);
    });

    test(`${label} lane uses data-emulator="${emulator}" attribute`, () => {
        assert.match(source, new RegExp(`data-emulator="${emulator}"`));
    });
}

// ── Panel wiring tests ────────────────────────────────────────────────────

test('Chuck panel uses CHUCK_API endpoint, not Wizard endpoint', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /CHUCK_API.*controller-config-preview/);
    assert.doesNotMatch(panelSource, /console_wizard\/controller-config-preview/);
});

test('Chuck panel uses GET + state scope for preview fetches', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /chuckHeaders\(['"]state['"]\)/);
    const handlerStart = panelSource.indexOf('handleRefreshConfigPreview');
    const handlerEnd = panelSource.indexOf('handleRefreshAllConfigPreviews', handlerStart + 1);
    if (handlerStart > -1 && handlerEnd > handlerStart) {
        const handler = panelSource.slice(handlerStart, handlerEnd);
        assert.doesNotMatch(handler, /method\s*:/);
        assert.doesNotMatch(handler, /body\s*:/);
    }
});

test('Chuck panel imports all 4 lane components', () => {
    const panelSource = readChuckPanelSource();
    for (const { file } of LANE_FILES) {
        const componentName = file.replace('.jsx', '');
        assert.match(panelSource, new RegExp(`import\\s+${componentName}\\s+from`));
    }
});

test('Chuck panel renders all 4 lanes with result, loading, and write props', () => {
    const panelSource = readChuckPanelSource();
    for (const { emulator } of LANE_FILES) {
        assert.match(panelSource, new RegExp(`result=\\{configPreviews\\.${emulator}\\}`));
        assert.match(panelSource, new RegExp(`loading=\\{configPreviewLoading\\.${emulator}\\}`));
        assert.match(panelSource, new RegExp(`onApply=\\{handleApplyConfigPatch\\}`));
        assert.match(panelSource, new RegExp(`onRestore=\\{handleRestoreConfig\\}`));
    }
});

test('Config preview section is inside a collapsible details element', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /chuck-config-previews/);
    assert.match(panelSource, /<details/);
    assert.match(panelSource, /<summary/);
});

test('Previews do NOT auto-load on mount (lazy load on toggle)', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /onToggle/);
    assert.match(panelSource, /handleRefreshAllConfigPreviews/);
});

test('Chuck panel source does not reference frontend dist artifacts', () => {
    const panelSource = readChuckPanelSource();
    assert.doesNotMatch(panelSource, /frontend\/dist|dist\/assets/);
});

// ── Phase 2: Write-authority tests ────────────────────────────────────────

test('Chuck panel has apply handler using POST + config scope', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /handleApplyConfigPatch/);
    assert.match(panelSource, /controller-config-apply/);
    const applyHandler = panelSource.slice(
        panelSource.indexOf('handleApplyConfigPatch'),
        panelSource.indexOf('handleRestoreConfig')
    );
    assert.match(applyHandler, /method:\s*'POST'/);
    assert.match(applyHandler, /getChuckHeaders\(['"]config['"]\)/);
    assert.match(applyHandler, /body:\s*JSON\.stringify/);
});

test('Chuck panel has restore handler using POST + config scope', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /handleRestoreConfig/);
    assert.match(panelSource, /controller-config-restore/);
    const restoreStart = panelSource.indexOf('handleRestoreConfig');
    const restoreHandler = panelSource.slice(
        restoreStart,
        panelSource.indexOf('// Scroll to top on mount', restoreStart)
    );
    assert.match(restoreHandler, /method:\s*'POST'/);
    assert.match(restoreHandler, /getChuckHeaders\(['"]config['"]\)/);
});

test('Chuck panel exposes configure-all preview/apply appliance controls', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /configure-all\/preview/);
    assert.match(panelSource, /configure-all\/apply/);
    assert.match(panelSource, /PREVIEW SAVE ALL/);
    assert.match(panelSource, /SAVE ALL CONTROLS/);
    assert.match(panelSource, /handleGuidedSavePreview/);
    assert.match(panelSource, /handleGuidedSaveConfirm/);
    assert.match(panelSource, /configureAllPreview\?\.preview_id/);
});

test('Chuck panel wires profile-game override capability actions separately from controls.json', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /overrides\/preview/);
    assert.match(panelSource, /overrides\/apply/);
    assert.match(panelSource, /controls\.profile_game_override/);
    assert.match(panelSource, /Base controls\.json was not changed/);
});

test('Chuck hides game-specific override warnings during global Save All previews', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /overrideNeedsGameWarning/);
    assert.match(panelSource, /overridePreview\?\.status === 'needs_game'/);
    assert.match(panelSource, /global Save All previews intentionally have no/);
    assert.doesNotMatch(panelSource, /const applianceWarning = applianceState\?\.game_context\?\.warning/);
});

test('Chuck panel wires read-only diagnostic input test mode', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /controls\.input_test/);
    assert.match(panelSource, /onDiagnosticModeChange=\{setChuckDiagnosticModeActive\}/);
    assert.match(panelSource, /autoExecuteCapabilityAction=\{shouldAutoExecuteChuckCapability\}/);
    assert.match(panelSource, /useInputDetection\(\s*diagnosticInputDetectionEnabled,\s*expectedLearnSourceWithProof\s*\)/);
    assert.match(panelSource, /TEST NEXT INPUT/);
    assert.match(panelSource, /I see it\. \$\{expectedLabel\} registered\./);
    assert.match(panelSource, /I saw input, but it came from another device\./);
    assert.match(panelSource, /Still nothing\. Check the button wiring, encoder input, or USB connection\./);
});

test('Chuck input learn shows raw capture feedback before a target is mapped', () => {
    // CHUCK-UI-REORG: the input-learn banner merged into the one-line coach
    // bar. The guarantee is unchanged: raw capture feedback is visible while
    // teaching, before any target is mapped.
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /chuck-coach-bar__echo/);
    assert.match(panelSource, /Detected: \{coachEcho\}/);
    assert.match(panelSource, /Click a virtual control, then press the physical input to map it\./);
    assert.match(panelSource, /source_matches_cabinet === false/);
});

test('Chuck panel exposes guided board input proof before learning controls', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /\/input\/proof\/status/);
    assert.match(panelSource, /\/input\/proof\/start/);
    assert.match(panelSource, /\/input\/proof\/accept/);
    assert.match(panelSource, /PROVE BOARD INPUT/);
    assert.match(panelSource, /ACCEPT INPUT PROOF/);
    assert.match(panelSource, /setDetectionModeGuarded/);
    // CHUCK-UI-REORG: the proof gate now lives in the header primary-action
    // composition (prove/accept render before any teach action is offered).
    assert.match(panelSource, /if \(!inputProofAccepted\)/);
});

test('Chuck panel renders raw input backend truth table during proof', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /RawInputTruthTable/);
    assert.match(panelSource, /raw_monitor_status/);
    assert.match(panelSource, /truth_table/);
    assert.match(panelSource, /detected_backend/);
    assert.match(panelSource, /Raw input monitor/);
    assert.match(panelSource, /formatRawMonitorDevices/);
});

test('Chuck panel renders a durable capture receipt after proof or teach input', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /CaptureReceiptPanel/);
    assert.match(panelSource, /lastCaptureReceipt/);
    assert.match(panelSource, /visibleCaptureReceipt/);
    assert.match(panelSource, /Input seen/);
    assert.match(panelSource, /Input received/);
    assert.match(panelSource, /Nothing is staged until Chuck says Input received/);
    assert.match(panelSource, /write controls\.json and emulator configs/);
});

test('Chuck raw input monitor CSS exposes moved and unavailable backend states', () => {
    const cssSource = readChuckSource('controller-chuck.css');
    assert.match(cssSource, /\.chuck-raw-monitor/);
    assert.match(cssSource, /\.chuck-raw-monitor__row\.moved/);
    assert.match(cssSource, /\.chuck-raw-monitor__row\.unavailable/);
    assert.match(cssSource, /\.chuck-capture-receipt--confirmed/);
    assert.match(cssSource, /\.chuck-capture-receipt--rejected/);
});

test('Chuck Save All Controls is gated until physical input proof is accepted', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /!inputProofAccepted/);
    assert.match(panelSource, /CHUCK_SETUP_STATES\.SAVE_PREVIEWED/);
    assert.match(panelSource, /Input proof/);
    assert.match(panelSource, /Prove board input first so Chuck knows Windows can read the cabinet/);
});

test('Chuck guided teach flow is parent-owned and target-first', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /from ['"]\.\/chuckSetupWorkflow['"]/);
    assert.match(panelSource, /useReducer\(\s*chuckSetupWorkflowReducer/);
    assert.match(panelSource, /START CONTROL SETUP/);
    assert.match(panelSource, /Arming input listener for \$\{target\.label\}/);
    assert.match(panelSource, /Press the real \$\{activeTeachTarget\.label\} control now\./);
    assert.match(panelSource, /detectionActive/);
    assert.match(panelSource, /teachPromptedTargetId/);
    assert.match(panelSource, /Input received\. \$\{activeTeachTarget\.label\} is set\./);
    assert.match(panelSource, /mappingKeyForTarget\(activeTeachTarget\)/);
    assert.match(panelSource, /teachTarget=\{activeTeachTarget\}/);
    assert.match(panelSource, /onTargetSelect=\{handleTeachTargetSelect\}/);
    assert.doesNotMatch(panelSource, /latestInput=\{latestInput\}/);
    assert.doesNotMatch(panelSource, /onMapped=\{handleMappedControl\}/);
});

test('Chuck guided review exposes missing, duplicate, wrong-source, and pending state', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /buildChuckTeachReview/);
    assert.match(panelSource, /requiredMissingLabels/);
    assert.match(panelSource, /duplicateGroups/);
    assert.match(panelSource, /mismatchLabels/);
    assert.match(panelSource, /Wrong source:/);
    assert.match(panelSource, /pendingCount/);
    assert.match(panelSource, /pending save/);
    // CHUCK-UI-REORG: the staged-changes warning lives in the bottom save
    // dock now; the operator is still told saves are required to reach the
    // emulator lanes.
    assert.match(panelSource, /chuck-save-dock/);
    assert.match(panelSource, /MAME Gamepad, Model 2, and Supermodel/);
});

test('Chuck guided save panel provides a MAME-first proof path before Save All', () => {
    const panelSource = readChuckPanelSource();
    const cssSource = readChuckSource('controller-chuck.css');
    assert.match(panelSource, /MAME_FIRST_TARGETS/);
    assert.match(panelSource, /targets: MAME_FIRST_TARGETS/);
    assert.match(panelSource, /PREVIEW MAME SAVE/);
    assert.match(panelSource, /SAVE MAME CONFIG/);
    assert.match(panelSource, /Save MAME first to prove Pac-Man movement/);
    assert.match(panelSource, /previewMatchesTargets\(configureAllPreview, MAME_FIRST_TARGETS\)/);
    assert.match(panelSource, /previewMatchesTargets\(configureAllPreview, CHUCK_PREVIEW_EMULATORS\)/);
    assert.match(panelSource, /canSaveMameConfig/);
    assert.match(panelSource, /canSaveAllControls/);
    assert.match(cssSource, /\.chuck-guided-save/);
});

test('Chuck MAME-first save cannot preview emulator lanes from unsaved teach edits', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /Pending controls previewed\. Use Save MAME Config to write controls\.json and regenerate MAME/);
    assert.match(panelSource, /Pending controls previewed\. Use Save All Controls to write controls\.json/);
    assert.match(panelSource, /configure-all previews read saved controls\.json/);
    assert.match(panelSource, /const hadPending = hasPending/);
    assert.match(panelSource, /Emulator configs were not changed/);
    assert.match(panelSource, /handleConfigureAllPreview\(\{ targets: MAME_FIRST_TARGETS \}\)/);
    assert.doesNotMatch(panelSource, /Mappings applied to controls\.json and MAME default\.cfg/);
});

test('Chuck chat mapping preview action opens a visible current mapping and MAME render preview', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /handleCabinetMappingPreview/);
    assert.match(panelSource, /current_mapping_preview/);
    assert.match(panelSource, /aria-label="Cabinet mapping preview"/);
    assert.match(panelSource, /handleConfigureAllPreview\(\{ targets: MAME_FIRST_TARGETS \}\)/);
    // Greg bench 2026-07-03: the preview must be brought on screen, not just
    // loaded into the collapsed left-rail block, and the chat reply must say
    // where it lives.
    assert.match(panelSource, /const revealConfigPreviews = useCallback/);
    assert.match(panelSource, /scrollIntoView\(\{ behavior: 'smooth', block: 'start' \}\)/);
    assert.match(panelSource, /Preview is open on the panel under "Arcade Emulator Config Previews"/);
});

test('Chuck prompt routes config-health questions to MAME-first configure-all preview', () => {
    const promptSource = readChuckPromptSource();
    assert.match(promptSource, /will this configuration work\?/);
    assert.match(promptSource, /payload: \{ "targets": \["mame"\] \}/);
    assert.match(promptSource, /Use `controls\.cabinet_mapping` only when unsaved teach edits/);
    assert.match(promptSource, /RetroArch-Arcade lane used by Chuck-owned arcade platforms/);
    assert.match(promptSource, /console\/handheld RetroArch configuration\. Route those to Wiz/);
    assert.doesNotMatch(promptSource, /MUST NEVER touch RetroArch/);
    assert.doesNotMatch(promptSource, /six Chuck-owned arcade emulator lanes/);
});

test('Controller Wizard consumes shared input proof status read-only', () => {
    const wizardSource = readComponentSource('ControllerWizardPanel.jsx');
    assert.match(wizardSource, /\/input\/proof\/status/);
    assert.match(wizardSource, /Input Proof/);
    assert.match(wizardSource, /shared input proof status/);
    assert.doesNotMatch(wizardSource, /\/input\/proof\/accept/);
});

test('Chuck input detection keeps one stable listener for the same expected board source', () => {
    const hookSource = readHookSource('useInputDetection.js');
    assert.match(hookSource, /const INPUT_POLL_MS = 250/);
    assert.match(hookSource, /CHUCK_INPUT_OWNER/);
    assert.match(hookSource, /controller-chuck-input-listener/);
    assert.match(hookSource, /expectedSourceRequest/);
    assert.match(hookSource, /\[enabled,\s*expectedSourceRequest\.error,\s*expectedSourceRequest\.key\]/);
    assert.match(hookSource, /ownerRef/);
    assert.match(hookSource, /method:\s*'POST'/);
    assert.match(hookSource, /owner:\s*ownerRef\.current/);
    assert.match(hookSource, /takeover_stale:\s*true/);
    assert.match(hookSource, /body:\s*JSON\.stringify\(\{\s*owner:\s*ownerRef\.current\s*\}\)/);
    assert.match(hookSource, /Failed to read latest input/);
    assert.match(hookSource, /Chuck input detection stop failed/);
});

test('Chuck guided teach flow keeps the listener armed and rejects only stale captured input', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /TEACH_LISTENER_STATES/);
    assert.match(panelSource, /teachListenerEnabled/);
    assert.match(panelSource, /eventIsOlderThanTeachTarget/);
    assert.match(panelSource, /teachTargetArmedAtRef\.current = Date\.now\(\)/);
    assert.match(panelSource, /Waiting for a fresh press for \$\{activeTeachTarget\.label\}/);
    assert.match(panelSource, /Input listener is still armed\. Click another control to teach it\./);
    assert.doesNotMatch(panelSource, /lastTeachInputTimestampRef\.current = latestInput\?\.timestamp/);
});

test('Chuck mapped badges are durable and read pending mappings, not only transient timers', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /mappedBadgeForControl/);
    assert.match(panelSource, /displayedMapping/);
    assert.match(panelSource, /mapping=\{displayedMapping\}/);
    assert.match(panelSource, /durableConfirmedDir/);
    assert.match(panelSource, /!entry\?\.learned && !entry\?\.keycode && !entry\?\.raw_input/);
});

test('Chuck guided flow surfaces listener and rejection status in the main workflow panel', () => {
    // CHUCK-UI-REORG: listener and rejection status render in the coach bar
    // (the panel's single narrator) instead of the old guided-flow footer.
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /teachListenerNotice/);
    assert.match(panelSource, /chuck-coach-bar/);
    assert.match(panelSource, /That input came from another device/);
    assert.match(panelSource, /setTeachListenerNotice\(message\)/);
});

test('Chuck panel renders the appliance readiness strip before detailed status', () => {
    const panelSource = readChuckPanelSource();
    assert.match(panelSource, /import\s+ChuckReadinessStrip\s+from/);
    const readinessIndex = panelSource.indexOf('<ChuckReadinessStrip');
    const statusIndex = panelSource.indexOf('<CabinetControlStatus');
    assert.ok(readinessIndex > -1, 'ChuckReadinessStrip render missing');
    assert.ok(statusIndex > -1, 'CabinetControlStatus render missing');
    assert.ok(readinessIndex < statusIndex, 'readiness verdict should render before detailed status');
});

test('Chuck readiness strip uses read-only readiness and diagnosis endpoints', () => {
    const source = readChuckReadinessSource();
    assert.match(source, /\/api\/local\/chuck\/readiness/);
    assert.match(source, /\/api\/local\/chuck\/diagnose/);
    assert.match(source, /method:\s*'POST'/);
    assert.match(source, /What's wrong\?/);
    assert.doesNotMatch(source, /apply|restore|delete|save|repair/i);
});

test('EngineeringBaySidebar auto-exec support is explicit and optional', () => {
    const sidebarSource = readPanelKitSource('EngineeringBaySidebar.jsx');
    assert.match(sidebarSource, /autoExecuteCapabilityAction/);
    assert.match(sidebarSource, /autoExecuteCapabilityAction\(capabilityAction/);
    assert.match(sidebarSource, /await onCapabilityAction\(capabilityAction/);
    assert.match(sidebarSource, /setPendingAction\(capabilityAction\)/);
});

test('Controller Chuck Overlay Minor Cleanup keeps overlay anchored, conditional, and grid-styled', () => {
    const panelSource = readChuckPanelSource();
    const layoutSource = readFileSync(new URL('../chuck-layout.css', import.meta.url), 'utf8');

    assert.match(layoutSource, /\.chuck-layout \.chuck-main\s*\{[\s\S]*position:\s*relative/);
    assert.match(panelSource, /proposedFixOverlayVisible && \(/);
    assert.match(panelSource, /<ChuckLayoutExampleOverlay/);
    assert.match(panelSource, /className=\{`chuck-btn-circle-face fix-\$\{entry\.phase\}`\}/);
});

test('Chuck panel passes write props to ALL 4 lanes', () => {
    const panelSource = readChuckPanelSource();
    for (const { file } of LANE_FILES) {
        const componentName = file.replace('.jsx', '');
        const laneStart = panelSource.indexOf(`<${componentName}`);
        assert.ok(laneStart > -1, `${componentName} not found in panel`);
        const laneEnd = panelSource.indexOf('/>', laneStart) + 2;
        const laneRender = panelSource.slice(laneStart, laneEnd);
        assert.match(laneRender, /onApply/, `${componentName} missing onApply`);
        assert.match(laneRender, /onRestore/, `${componentName} missing onRestore`);
    }
});
