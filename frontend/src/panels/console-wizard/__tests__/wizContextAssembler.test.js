/**
 * Regression lock-in for the Controller Wizard default-GUI scope cleanup.
 *
 * This protects the customer/operator boundary: Console Wizard owns
 * console, handheld, and gamepad emulator configuration awareness. Controller
 * Chuck owns arcade/cabinet controls. Policy-excluded and audit-only domains
 * must stay visible to backend audit paths without returning to Wizard's normal
 * configure-target list or chat guidance.
 *
 * Runs with the repo's Jest command and avoids JSX so it does not require any
 * frontend test-toolchain changes:
 *   npm test -- frontend/src/panels/console-wizard/__tests__/wizContextAssembler.test.js
 */

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const ENDPOINTS = {
    health: '/api/local/console_wizard/health',
    emulators: '/api/local/console_wizard/emulators',
    generateConfigs: '/api/local/console_wizard/generate-configs',
    controllers: '/api/local/console_wizard/controllers/all',
    chuckSync: '/api/local/console_wizard/status/chuck',
    cabinetContext: '/api/local/console_wizard/cabinet-context',
};

const WIZARD_DEFAULT_VISIBLE = [
    { id: 'retroarch', name: 'RetroArch', classification: 'live', ownership: 'controller_wizard', default_visible_in_wizard: true, operator_actionable: true, ownership_lane: 'wizard_console' },
    { id: 'dolphin', name: 'Dolphin', classification: 'live', ownership: 'controller_wizard', default_visible_in_wizard: true, operator_actionable: true, ownership_lane: 'wizard_console' },
    { id: 'cemu', name: 'Cemu', classification: 'live', ownership: 'controller_wizard', default_visible_in_wizard: true, operator_actionable: true, ownership_lane: 'wizard_console' },
    {
        id: 'pcsx2',
        name: 'PCSX2',
        classification: 'live',
        ownership: 'controller_wizard',
        default_visible_in_wizard: true,
        operator_actionable: true,
        ownership_lane: 'wizard_console',
        controller_config: {
            read_support: true,
            preview_support: true,
            write_support: true,
            actionable: true,
            read_strategy: 'line_config_reader',
            preview_strategy: 'pcsx2_keyboard_pad1_preview',
            path_resolution: {
                status: 'resolved_existing',
                resolved_path: 'LaunchBox/Emulators/PCSX2/inis/PCSX2.ini',
            },
        },
        capability: {
            read_status: 'ready',
            preview_status: 'ready',
            apply_status: 'ready',
            restore_status: 'ready',
            config_path_status: 'resolved_existing',
        },
        renderer: {
            live_config_syntax: 'pcsx2_ini',
            live_write_authority: 'pcsx2',
            emulator_shape: 'pcsx2_keyboard_pad1_ini',
        },
    },
    { id: 'rpcs3', name: 'RPCS3', classification: 'live', ownership: 'controller_wizard', default_visible_in_wizard: true, operator_actionable: true, ownership_lane: 'wizard_console' },
    { id: 'redream', name: 'Redream', classification: 'live', ownership: 'controller_wizard', default_visible_in_wizard: true, operator_actionable: true, ownership_lane: 'wizard_console' },
    { id: 'duckstation', name: 'DuckStation', classification: 'live', ownership: 'controller_wizard', default_visible_in_wizard: true, operator_actionable: true, ownership_lane: 'wizard_console' },
    { id: 'ppsspp', name: 'PPSSPP', classification: 'live', ownership: 'controller_wizard', default_visible_in_wizard: true, operator_actionable: true, ownership_lane: 'wizard_console' },
    { id: 'yuzu', name: 'Yuzu', classification: 'live', ownership: 'controller_wizard', default_visible_in_wizard: true, operator_actionable: true, ownership_lane: 'wizard_console' },
];

const WIZARD_PARKED_AUDIT_ONLY = [
    { id: 'xenia', name: 'Xenia', classification: 'deferred', ownership: 'controller_wizard', default_visible_in_wizard: false, operator_actionable: false, ownership_lane: 'wizard_console', hidden_reason: 'Xenia is parked for V2 because Xbox 360/Xenia is not installed in this release.' },
    { id: 'vita3k', name: 'Vita3K', classification: 'deferred', ownership: 'controller_wizard', default_visible_in_wizard: false, operator_actionable: false, ownership_lane: 'wizard_handheld', hidden_reason: 'Vita3K is parked for V2 because PS Vita/Vita3K is not installed in this release.' },
];

const CHUCK_OWNED_ARCADE = [
    { id: 'mame', name: 'MAME arcade controls', classification: 'excluded', ownership: 'controller_chuck', default_visible_in_wizard: false, operator_actionable: false, ownership_lane: 'chuck_arcade', hidden_reason: 'Chuck-owned arcade/cabinet controls are handled by Controller Chuck, not Console Wizard.' },
    { id: 'model2', name: 'Sega Model 2 arcade controls', classification: 'excluded', ownership: 'controller_chuck', default_visible_in_wizard: false, operator_actionable: false, ownership_lane: 'chuck_arcade', hidden_reason: 'Chuck-owned arcade/cabinet controls are handled by Controller Chuck, not Console Wizard.' },
];

const POLICY_EXCLUDED_AUDIT_ONLY = [
    { id: 'teknoparrot', name: 'TeknoParrot arcade profiles (policy excluded)', classification: 'excluded', ownership: 'deferred_explicit_exclusion', default_visible_in_wizard: false, operator_actionable: false, ownership_lane: 'policy_excluded', hidden_reason: 'Policy-excluded domain is retained for audit truth but hidden from the default Wizard workflow.' },
];

const ALL_BACKEND_DOMAINS = [
    ...WIZARD_DEFAULT_VISIBLE,
    ...WIZARD_PARKED_AUDIT_ONLY,
    ...CHUCK_OWNED_ARCADE,
    ...POLICY_EXCLUDED_AUDIT_ONLY,
];

let restoreFetch = null;

function jsonResponse(payload) {
    return {
        ok: true,
        status: 200,
        json: async () => payload,
    };
}

function installFetchStub({
    chuckSync = { currentMappingHash: 'h1', lastSyncedHash: 'h1', isOutOfSync: false },
    controllers = [],
} = {}) {
    const originalFetch = globalThis.fetch;
    globalThis.fetch = async (url) => {
        const path = typeof url === 'string' ? url : String(url);
        if (path === ENDPOINTS.emulators) {
            return jsonResponse({ emulators: ALL_BACKEND_DOMAINS });
        }
        if (path === ENDPOINTS.generateConfigs) {
            return jsonResponse({
                results: [
                    {
                        emulator: 'pcsx2',
                        real_config_status: 'no_changes',
                        real_config_file: 'LaunchBox/Emulators/PCSX2/inis/PCSX2.ini',
                        real_config_reason: 'Dedicated PCSX2 Keyboard/SDL INI service verified the file.',
                    },
                ],
            });
        }
        if (path === ENDPOINTS.health) {
            return jsonResponse({ status: ALL_BACKEND_DOMAINS.map((d) => ({ emulator: d.id, status: 'ok' })) });
        }
        if (path === ENDPOINTS.controllers) {
            return jsonResponse({ controllers });
        }
        if (path === ENDPOINTS.chuckSync) {
            return jsonResponse(chuckSync);
        }
        if (path === ENDPOINTS.cabinetContext) {
            return jsonResponse({
                panel: 'console-wizard',
                generated_at: '2026-05-16T00:00:00Z',
                domains: ALL_BACKEND_DOMAINS,
                targets: [],
                ownership: {},
                mapping_sources: {},
                chuck_sync: {},
                last_operations: {},
                next_action_hints: [],
            });
        }
        return { ok: false, status: 404, json: async () => ({}) };
    };
    return () => {
        globalThis.fetch = originalFetch;
    };
}

async function loadAssembler() {
    const mod = await import('../wizContextAssembler.js');
    return mod.assembleWizContext;
}

function readWizardSource(fileName) {
    return readFileSync(new URL(`../${fileName}`, import.meta.url), 'utf8');
}

function readRepoSource(relativePath) {
    return readFileSync(new URL(`../../../../../${relativePath}`, import.meta.url), 'utf8');
}

beforeEach(() => {
    restoreFetch = installFetchStub();
});

afterEach(() => {
    if (restoreFetch) restoreFetch();
    restoreFetch = null;
});

test('chat context only exposes default-visible Wizard-owned emulator targets', async () => {
    const assembleWizContext = await loadAssembler();
    const ctx = await assembleWizContext();

    assert.ok(Array.isArray(ctx.emulators), 'ctx.emulators is an array');
    const ids = ctx.emulators.map((e) => e.id);

    for (const id of ['retroarch', 'dolphin', 'cemu', 'pcsx2', 'rpcs3', 'redream', 'duckstation', 'ppsspp', 'yuzu']) {
        assert.ok(ids.includes(id), `ctx.emulators should include Wizard-owned ${id}`);
    }

    for (const id of ['mame', 'model2', 'teknoparrot', 'xenia', 'vita3k']) {
        assert.ok(!ids.includes(id), `ctx.emulators must NOT include hidden domain ${id}`);
    }
});

test('PCSX2 is visible as a dedicated live Keyboard INI lane when backend marks it ready', async () => {
    const assembleWizContext = await loadAssembler();
    const ctx = await assembleWizContext();

    const pcsx2 = ctx.emulators.find((entry) => entry.id === 'pcsx2');
    assert.ok(pcsx2, 'PCSX2 should be present when backend marks it default-visible');
    assert.equal(pcsx2.classification, 'live');
    assert.equal(pcsx2.visibility.operatorActionable, true);
    assert.equal(pcsx2.controllerConfig.writeSupport, true);
    assert.equal(pcsx2.controllerConfig.actionable, true);
    assert.equal(pcsx2.capability.applyStatus, 'ready');
    assert.equal(pcsx2.capability.configPathStatus, 'resolved_existing');
    assert.equal(pcsx2.capabilityCard.configPath, 'LaunchBox/Emulators/PCSX2/inis/PCSX2.ini');
    assert.equal(pcsx2.capabilityCard.configSyntax, 'pcsx2_ini');
    assert.equal(
        pcsx2.capabilityCard.launchBoxTargetProof.status,
        'portable_launchbox_target',
    );
    assert.equal(
        pcsx2.capabilityCard.writeStrategy,
        'dedicated_pcsx2_keyboard_sdl_pad1_service',
    );
    assert.match(pcsx2.capabilityCard.processLock, /pcsx2-qt\.exe/i);
    assert.equal(pcsx2.capabilityCard.backupRestore.backupRequiredBeforeWrite, true);
    assert.ok(
        pcsx2.capabilityCard.knownLimitations.some((item) => /Keyboard\/SDL lane/.test(item)),
        'PCSX2 capability card should preserve the current Keyboard/SDL limitation.',
    );
});

test('context exposes per-emulator capability cards for Wizard guidance', async () => {
    const assembleWizContext = await loadAssembler();
    const ctx = await assembleWizContext();

    assert.ok(Array.isArray(ctx.emulatorCapabilityCards), 'capability cards are present');
    const ids = ctx.emulatorCapabilityCards.map((card) => card.id);
    for (const id of ['retroarch', 'dolphin', 'cemu', 'pcsx2']) {
        assert.ok(ids.includes(id), `capability cards should include ${id}`);
    }
    assert.ok(!ids.includes('teknoparrot'), 'capability cards should not promote hidden TeknoParrot');

    const pcsx2Card = ctx.emulatorCapabilityCards.find((card) => card.id === 'pcsx2');
    assert.equal(pcsx2Card.launchBoxTargetProof.path, 'LaunchBox/Emulators/PCSX2/inis/PCSX2.ini');
    assert.equal(pcsx2Card.readStrategy, 'line_config_reader');
    assert.equal(pcsx2Card.previewStrategy, 'pcsx2_keyboard_pad1_preview');
    assert.equal(pcsx2Card.backupRestore.routeOwner, 'dedicated_pcsx2_keyboard_sdl_pad1_service');
});

test('controller scan uses unified gamepad and encoder endpoint', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const dashboardSource = readWizardSource('DashboardTab.jsx');
    const contextSource = readWizardSource('wizContextAssembler.js');

    assert.match(
        panelSource,
        /controllers:\s*'\/api\/local\/console_wizard\/controllers\/all'/,
    );
    assert.match(
        contextSource,
        /controllers:\s*'\/api\/local\/console_wizard\/controllers\/all'/,
    );
    assert.match(dashboardSource, /Detect Controllers/);
    assert.doesNotMatch(dashboardSource, /Scan Gamepads/);
    assert.match(dashboardSource, /Arcade encoder/);
    assert.match(dashboardSource, /Console gamepad/);
});

test('chat context preserves Wizard and Chuck controller ownership', async () => {
    restoreFetch();
    restoreFetch = installFetchStub({
        controllers: [
            {
                name: 'Xbox 360 Controller',
                device_class: 'console_gamepad',
                controller_domain: 'controller_wizard',
                selectable_by_wizard: true,
            },
            {
                name: 'PactoTech 2000T',
                device_class: 'arcade_encoder',
                controller_domain: 'controller_chuck',
                selectable_by_wizard: false,
            },
        ],
    });
    const assembleWizContext = await loadAssembler();

    const ctx = await assembleWizContext();

    assert.deepEqual(ctx.detectedControllers.map((controller) => ({
        name: controller.name,
        owner: controller.owner,
        selectableByWizard: controller.selectableByWizard,
    })), [
        {
            name: 'Xbox 360 Controller',
            owner: 'controller_wizard',
            selectableByWizard: true,
        },
        {
            name: 'PactoTech 2000T',
            owner: 'controller_chuck',
            selectableByWizard: false,
        },
    ]);
});

test('context includes mode-tagged conversation and Wiz capability registry', async () => {
    const assembleWizContext = await loadAssembler();
    const ctx = await assembleWizContext({
        mode: 'voice',
        sessionAudience: 'customer',
        history: [
            {
                turnId: 'turn-1',
                role: 'user',
                content: 'Can this be fixed?',
                mode: 'voice',
                sessionAudience: 'customer',
                timestamp: '2026-05-27T12:00:00Z',
            },
        ],
    });

    assert.equal(ctx.mode, 'voice');
    assert.equal(ctx.sessionAudience, 'customer');
    assert.equal(ctx.conversation.recentTurns[0].mode, 'voice');
    assert.equal(ctx.capabilityRegistry.stateTtlSeconds, 300);
    assert.ok(
        ctx.capabilityRegistry.tools.some((tool) => tool.capabilityId === 'pcsx2.keyboard_sdl_pad1'),
        'registry should expose the PCSX2 capability by lookup id',
    );
    assert.equal(ctx.capabilityRegistry.tierSummary.apply_restore.includes('xenia'), false);
    assert.equal(ctx.capabilityRegistry.tierSummary.apply_restore.includes('vita3k'), false);
    assert.equal(ctx.behaviorRules.voiceSentenceHardCap, 3);
    assert.ok(ctx.readButDontTouchPosture.routeOnly.includes('launchbox.platform_xml'));
    assert.ok(ctx.readButDontTouchPosture.writable.includes('dolphin.gcpadnew'));
});

test('ownership model keeps Wizard and non-Wizard lane boundaries explicit', async () => {
    const assembleWizContext = await loadAssembler();
    const ctx = await assembleWizContext();

    assert.ok(ctx.ownershipModel, 'ctx.ownershipModel is present');

    const wizardOwns = ctx.ownershipModel.controllerWizardOwns || [];
    const nonWizardGuardList = ctx.ownershipModel.controllerChuckOwns || [];
    for (const id of ['retroarch', 'dolphin', 'cemu', 'pcsx2', 'rpcs3', 'redream', 'duckstation', 'ppsspp', 'yuzu']) {
        assert.ok(wizardOwns.includes(id), `controllerWizardOwns should include ${id}`);
    }
    for (const id of ['mame', 'model2', 'teknoparrot']) {
        assert.ok(nonWizardGuardList.includes(id), `non-Wizard guard list should include ${id}`);
    }
});

test('live-write rule describes policy-gated Wizard lanes', async () => {
    const assembleWizContext = await loadAssembler();
    const ctx = await assembleWizContext();

    assert.equal(
        ctx.ownershipModel?.liveWriteRule,
        'Wizard-owned console and handheld domains can be live-write capable only when backend policy marks the lane live and the target path resolves under sanctioned drive-root paths.',
    );
    assert.equal(
        ctx.ownershipModel?.dolphinGcpadNewRule,
        'Dolphin writes target GCPadNew.ini through the guarded Preview -> Apply -> Backup -> Restore contract.',
    );
    assert.match(
        ctx.ownershipModel?.dolphinGcpadNewRule,
        /Preview -> Apply -> Backup -> Restore/,
        'Dolphin context must describe the current guarded lane.',
    );
    assert.match(
        ctx.ownershipModel?.liveWriteRule,
        /backend policy marks the lane live/,
        'Live-write context must point to backend policy, not frontend inference.',
    );
    assert.match(
        ctx.ownershipModel?.rendererPreviewRule,
        /PCSX2, Cemu, RPCS3, Redream, DuckStation, PPSSPP, and Yuzu report lane-specific live-write status/,
    );
    assert.match(ctx.ownershipModel?.rendererPreviewRule, /Xenia and Vita3K are parked/);
    assert.ok(
        (ctx.availableActions || []).some((action) => /live-write status for each Wizard-owned emulator lane/.test(action)),
        'availableActions should mention expanded live-write lane status.',
    );
    assert.ok(
        (ctx.availableActions || []).some((action) => /backend batch preview results/.test(action)),
        'availableActions should steer Wiz to backend batch preview truth.',
    );
    assert.ok(
        (ctx.availableActions || []).some((action) => /Do not claim Chuck mappings changed/.test(action)),
        'availableActions should prevent unproven Chuck drift claims.',
    );
    assert.ok(
        !(ctx.availableActions || []).some((action) => /^Trigger sync-from-chuck/.test(action)),
        'availableActions should not nudge Wiz toward casual sync triggering.',
    );
});

test('out-of-sync Chuck status is context, not a casual greeting action', async () => {
    restoreFetch();
    restoreFetch = installFetchStub({
        chuckSync: {
            currentMappingHash: 'new-layout',
            lastSyncedHash: 'old-layout',
            isOutOfSync: true,
        },
    });

    const assembleWizContext = await loadAssembler();
    const ctx = await assembleWizContext();

    assert.equal(ctx.chuckSyncStatus?.isOutOfSync, true);
    assert.match(
        ctx.behaviorRules?.greetingAndSmallTalk || '',
        /do not mention Chuck sync/i,
    );
    assert.ok(
        (ctx.availableActions || []).some((action) => /mention it only when the user asks/.test(action)),
        'out-of-sync status should be gated behind a user status/config request.',
    );
    assert.ok(
        !(ctx.availableActions || []).some((action) => /^Offer Sync from Chuck/.test(action)),
        'out-of-sync status should not be framed as a proactive greeting action.',
    );
});

test('Wiz prompt, setup route, and Engineering Bay action boundaries stay current', () => {
    const prompt = readRepoSource('prompts/controller_wizard.prompt');
    const knowledge = readRepoSource('prompts/wiz_knowledge.md');
    const sidebarSource = readFileSync(new URL('../../_kit/EngineeringBaySidebar.jsx', import.meta.url), 'utf8');
    const contextSource = readWizardSource('wizContextAssembler.js');
    const autoConfigureSource = readWizardSource('AutoConfigureSection.jsx');

    assert.match(prompt, /\/api\/local\/wiz\/chat/);
    assert.match(prompt, /LaunchBox\/Emulators\/PCSX2\/inis\/PCSX2\.ini/);
    assert.match(prompt, /Keyboard\/SDL Pad1/);
    assert.match(prompt, /XInput = false/);
    assert.match(prompt, /APPLY AUTO-CONFIGURE ALL/);
    assert.doesNotMatch(prompt, /confirmation":\s*"AUTO-CONFIGURE ALL"/);
    assert.doesNotMatch(
        prompt,
        /\/api\/local\/console_wizard\/pcsx2\/keyboard\/apply/,
        'prompt should not ask the shared ExecutionCard to call dedicated PCSX2 apply directly',
    );

    assert.match(knowledge, /\/api\/local\/wiz\/chat/);
    assert.match(knowledge, /LaunchBox\/Emulators\/PCSX2\/inis\/PCSX2\.ini/);
    assert.match(knowledge, /XInput = false/);
    assert.match(knowledge, /Do not generate `PAD\.ini`/);
    assert.doesNotMatch(
        knowledge,
        /teknoparrot|tekno parrot/i,
        'active Wiz knowledge should not describe TeknoParrot as supported',
    );

    assert.doesNotMatch(sidebarSource, /auto-configure-all/);
    assert.doesNotMatch(contextSource, /auto-configure-all/);
    assert.match(contextSource, /Configure All Wizard Targets/);
    assert.doesNotMatch(contextSource, /Guide user through Scan \/ Preview \/ Apply flow/);
    assert.match(autoConfigureSource, /\$\{API_BASE\}\/setup\/configure-all/);
    assert.match(
        sidebarSource,
        /const rule = ACTION_ENDPOINT_RULES\.find\(entry => entry\.pattern\.test\(pathname\)\);\s*if \(!rule\) \{\s*return \{ ok: false, reason: `Action endpoint is not on the Diagnostic Mode allowlist: \$\{pathname\}` \};/,
        'unlisted endpoints, including the retired legacy route, must be rejected',
    );
});

test('cabinet-context keeps hidden domain audit truth without making it actionable', async () => {
    const assembleWizContext = await loadAssembler();
    const ctx = await assembleWizContext();

    assert.ok(ctx.cabinetContext, 'cabinet-context still attached for audit awareness');
    const cabinetIds = (ctx.cabinetContext.domains || []).map((d) => d.id);
    for (const id of ['mame', 'model2', 'teknoparrot']) {
        assert.ok(
            cabinetIds.includes(id),
            `cabinetContext.domains must preserve audit-truth row for ${id}`,
        );
    }

    for (const id of ['mame', 'model2', 'teknoparrot']) {
        const domain = ctx.cabinetContext.domains.find((d) => d.id === id);
        assert.equal(domain.visibility.defaultVisibleInWizard, false, `${id} must be hidden from default Wizard`);
        assert.equal(domain.visibility.operatorActionable, false, `${id} must not be operator-actionable`);
        assert.ok(domain.visibility.hiddenReason, `${id} must explain why it is hidden`);
    }

    assert.equal(
        ctx.cabinetContext.domains.find((d) => d.id === 'mame').visibility.ownershipLane,
        'chuck_arcade',
        'MAME must remain explicitly classified as Chuck-owned arcade work',
    );
    assert.equal(
        ctx.cabinetContext.domains.find((d) => d.id === 'teknoparrot').visibility.ownershipLane,
        'policy_excluded',
        'TeknoParrot must remain explicitly classified as policy-excluded audit truth',
    );
});

test('Dolphin E5C source keeps preview/apply/restore Dolphin-specific and chat gated', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const laneSource = readWizardSource('DolphinGcpadNewLane.jsx');

    assert.match(
        panelSource,
        /dolphinGcpadNewPreview:\s*'\/api\/local\/console_wizard\/dolphin\/gcpadnew\/preview'/,
        'Console Wizard must call the Dolphin preview endpoint',
    );
    assert.match(
        panelSource,
        /dolphinGcpadNewApply:\s*'\/api\/local\/console_wizard\/dolphin\/gcpadnew\/apply'/,
        'Console Wizard must call the Dolphin apply endpoint',
    );
    assert.match(
        panelSource,
        /dolphinGcpadNewRestore:\s*'\/api\/local\/console_wizard\/dolphin\/gcpadnew\/restore'/,
        'Console Wizard must call the Dolphin restore endpoint',
    );
    assert.match(panelSource, /scope:\s*PREVIEW_SCOPE/, 'preview request must use the state preview scope');
    assert.match(panelSource, /scope:\s*MUTATION_SCOPE/, 'apply request must use the config mutation scope');
    assert.ok(
        (panelSource.match(/'x-diagnostic-mode':\s*'false'/g) || []).length >= 3,
        'preview, apply, and restore requests must identify regular chat action mode',
    );
    assert.ok(
        (panelSource.match(/'x-corr-id':\s*correlationId/g) || []).length >= 3,
        'preview, apply, and restore requests must send a correlation id header',
    );
    assert.match(panelSource, /desired_bindings_by_section:\s*desiredBindingsBySection/, 'preview body must include explicit desired bindings');
    assert.match(panelSource, /correlation_id:\s*correlationId/, 'preview body must include the correlation id');
    assert.match(panelSource, /confirmation:\s*DOLPHIN_GCPADNEW_APPLY_CONFIRMATION/);
    assert.match(panelSource, /preview_hash:\s*previewResult\.preview_hash/);
    assert.match(panelSource, /expected_target_hash:\s*previewResult\.target_hash/);
    assert.match(panelSource, /expected_proposed_hash:\s*previewResult\.proposed_hash/);
    assert.match(panelSource, /expected_diff_hash:\s*previewResult\.diff_hash/);
    assert.match(panelSource, /desired_bindings_by_section:\s*desiredBindingsBySection/);
    assert.match(panelSource, /confirmation:\s*DOLPHIN_GCPADNEW_RESTORE_CONFIRMATION/);
    assert.match(panelSource, /target_path:\s*targetPath/);
    assert.match(panelSource, /backup_path:\s*backupPath/);
    assert.match(panelSource, /backup_metadata_path:\s*backupMetadataPath/);
    assert.match(panelSource, /generateCorrelationId\('dolphin-gcpadnew-restore'\)/);

    assert.match(laneSource, /Switch to regular chat before previewing Dolphin GCPadNew\.ini\./);
    assert.match(laneSource, /JSON\.parse\(desiredText\)/, 'lane must parse operator-provided JSON locally');
    assert.match(laneSource, /DOLPHIN_APPLY_CONFIRMATION\s*=\s*'APPLY DOLPHIN GCPADNEW'/);
    assert.match(laneSource, /applyConfirmationText\.trim\(\)\s*===\s*DOLPHIN_APPLY_CONFIRMATION/);
    assert.match(laneSource, /Refresh preview before applying\./);
    assert.match(laneSource, /The config or desired bindings changed after preview\. No write happened\. Refresh preview before applying\./);
    assert.match(laneSource, /Live write completed, but final status was not successful\. Keep the rollback reference\./);
    assert.match(laneSource, /rollback_reference/);
    assert.match(laneSource, /backup_metadata_path/);
    assert.match(laneSource, /DOLPHIN_RESTORE_CONFIRMATION\s*=\s*'RESTORE DOLPHIN GCPADNEW'/);
    assert.match(laneSource, /restoreConfirmationText\.trim\(\)\s*===\s*DOLPHIN_RESTORE_CONFIRMATION/);
    assert.match(laneSource, /Restore remains hidden until Apply returns explicit rollback references\./);
    assert.match(laneSource, /Restore uses the exact backend-provided backup and metadata references\. The UI does not choose or edit backups\./);
    assert.match(laneSource, /Live restore write completed, but final status was not successful\. Keep rollback references\./);
    assert.match(laneSource, /pre_restore_backup_path/);
    assert.match(laneSource, /pre_restore_backup_metadata_path/);
    assert.match(laneSource, /getRestoreReferenceFromApply/);
    assert.doesNotMatch(laneSource, /fetch\s*\(/, 'lane component must not call backend routes directly');
    assert.doesNotMatch(laneSource, /\/api\/local\/console_wizard\/dolphin\/gcpadnew\/(?:preview|apply|restore)/);
});

test('Dolphin E5C source avoids forbidden integration lanes', () => {
    const laneSource = readWizardSource('DolphinGcpadNewLane.jsx');
    const contextSource = readWizardSource('wizContextAssembler.js');

    for (const forbidden of [
        'controls.json',
        'gamepad_preferences.json',
        'generate-configs',
        'Configure All',
    ]) {
        assert.ok(!laneSource.includes(forbidden), `E5C Dolphin lane must not introduce ${forbidden}`);
    }
    assert.ok(!contextSource.includes('LIVE_WRITE_DOMAIN_IDS.add'), 'E5C must not expand LIVE_WRITE_DOMAIN_IDS');
    assert.doesNotMatch(
        contextSource,
        /Dolphin[^.]*broad live-write/i,
        'Dolphin must not be described as broad live-write capable.',
    );
});
