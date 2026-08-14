import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

import {
    capabilityRegistryForContext,
    capabilityTierSummary,
    isCapabilityStateFresh,
    resolveWizTemplate,
    WIZ_CAPABILITY_ACTION_TYPE,
    WIZ_CAPABILITY_REGISTRY,
    WIZ_CAPABILITY_STATE_TTL_MS,
    WIZ_GENERIC_PATCH_CAPABILITY_TO_EMULATOR,
    WIZ_GAMEPAD_INPUT_TEST_CAPABILITY_ID,
    WIZ_PCSX2_CAPABILITY_ID,
    WIZ_ROUTING_TRIGGERS,
    WIZ_STRUCTURED_CAPABILITY_TO_EMULATOR,
    WIZ_TEMPLATE_LIBRARY,
} from '../wizCapabilityConstitution.js';

const REQUIRED_SITUATIONS = [
    'just_fix_it',
    'stale_preview',
    'pcsx2_running_write_blocked',
    'voice_mode_write_request',
    'backend_rejected_voice_write',
    'apply_success',
    'apply_validation_flag',
    'capability_discovery',
    'cold_voice_can_this_be_fixed',
    'all_emulators_check',
];

const BANNED_PLAY_BY_PLAY = [
    /let me check/i,
    /i'?m going to/i,
    /i am going to/i,
    /i'?m now going to/i,
];

function sentenceCount(text) {
    return (text.match(/[.!?]/g) || []).length;
}

function readRepoSource(relativePath) {
    return readFileSync(new URL(`../../../../../${relativePath}`, import.meta.url), 'utf8');
}

test('all required templates have mode and audience variants', () => {
    for (const situation of REQUIRED_SITUATIONS) {
        const entry = WIZ_TEMPLATE_LIBRARY[situation];
        assert.ok(entry, `${situation} exists`);
        for (const mode of ['chat', 'voice']) {
            for (const audience of ['master_prep', 'customer']) {
                assert.equal(typeof entry[mode][audience], 'string', `${situation}.${mode}.${audience}`);
                assert.ok(entry[mode][audience].length > 0, `${situation}.${mode}.${audience} is non-empty`);
            }
        }
    }
});

test('voice template variants respect the three sentence cap', () => {
    for (const situation of REQUIRED_SITUATIONS) {
        for (const audience of ['master_prep', 'customer']) {
            const text = resolveWizTemplate(situation, { mode: 'voice', sessionAudience: audience });
            assert.ok(sentenceCount(text) <= 3, `${situation}.${audience}: ${text}`);
        }
    }
});

test('template library avoids play-by-play announcement phrasing', () => {
    const allTemplates = JSON.stringify(WIZ_TEMPLATE_LIBRARY);
    for (const pattern of BANNED_PLAY_BY_PLAY) {
        assert.doesNotMatch(allTemplates, pattern);
    }
});

test('capability registry exposes PCSX2 writable lane and read-only posture', () => {
    const registry = capabilityRegistryForContext();
    const pcsx2 = WIZ_CAPABILITY_REGISTRY[WIZ_PCSX2_CAPABILITY_ID];
    const inputTest = WIZ_CAPABILITY_REGISTRY[WIZ_GAMEPAD_INPUT_TEST_CAPABILITY_ID];

    assert.equal(WIZ_CAPABILITY_STATE_TTL_MS, 300000);
    assert.equal(registry.capabilityIdNaming, '{emulator}.{domain}_{input_or_adapter}_{profile}');
    assert.equal(pcsx2.access, 'writable');
    assert.equal(pcsx2.tier, 'apply_restore');
    assert.equal(pcsx2.actions.apply.modeAllowed[0], 'chat');
    assert.deepEqual(pcsx2.actions.preview.modeAllowed, ['chat']);
    assert.equal(WIZ_CAPABILITY_REGISTRY['launchbox.platform_xml'].access, 'route_only');
    assert.equal(WIZ_CAPABILITY_REGISTRY['pcsx2.ui_ini'].access, 'readable');
    assert.equal(inputTest.access, 'readable');
    assert.equal(inputTest.tier, 'diagnostic');
    assert.equal(inputTest.safetyStatus, 'read_only_guided_diagnostic_no_config_writes');
    assert.deepEqual(inputTest.actions.start.modeAllowed, ['chat', 'voice']);
    assert.equal(inputTest.actions.start.write, false);
    assert.equal(registry.accessPolicy.voice.includes('must not queue preview/apply/restore'), true);
    assert.equal(registry.accessPolicy.voice.includes('read-only gamepad input tests'), true);
});

test('default Wizard-owned lanes expose v1 preview apply restore actions', () => {
    const genericPatchIds = Object.keys(WIZ_GENERIC_PATCH_CAPABILITY_TO_EMULATOR);
    const structuredIds = Object.keys(WIZ_STRUCTURED_CAPABILITY_TO_EMULATOR);
    const capabilityIds = [...genericPatchIds, ...structuredIds, WIZ_PCSX2_CAPABILITY_ID];

    for (const capabilityId of capabilityIds) {
        const capability = WIZ_CAPABILITY_REGISTRY[capabilityId];
        assert.ok(capability, `${capabilityId} exists`);
        for (const action of ['preview', 'apply', 'restore']) {
            assert.ok(capability.actions[action], `${capabilityId}.${action} exists`);
            assert.deepEqual(capability.actions[action].modeAllowed, ['chat']);
        }
    }

    for (const capabilityId of genericPatchIds) {
        assert.equal(WIZ_CAPABILITY_REGISTRY[capabilityId].actions.apply.requiresPatch, true);
        assert.equal(WIZ_CAPABILITY_REGISTRY[capabilityId].actions.apply.patchFormat, 'flat_key_value');
        assert.equal(WIZ_CAPABILITY_REGISTRY[capabilityId].actions.restore.restoreUsesLatestBackup, true);
    }

    assert.equal(WIZ_CAPABILITY_REGISTRY['dolphin.gcpadnew'].actions.apply.structuredRoute, true);
    assert.equal(WIZ_CAPABILITY_REGISTRY['cemu.controller_profile'].actions.apply.requiresOperatorArm, true);
});

test('capability registry covers default Wizard-owned emulator set by compact tier', () => {
    const registry = capabilityRegistryForContext();
    const ids = new Set(registry.tools.map((tool) => tool.emulatorId).filter(Boolean));
    for (const id of ['retroarch', 'dolphin', 'cemu', 'pcsx2', 'rpcs3', 'redream', 'duckstation', 'ppsspp', 'yuzu']) {
        assert.ok(ids.has(id), `${id} is registry-explicit`);
    }
    assert.equal(ids.has('xenia'), false);
    assert.equal(ids.has('vita3k'), false);

    const tiers = capabilityTierSummary();
    assert.ok(tiers.apply_restore.includes('pcsx2'));
    assert.equal(tiers.apply_restore.includes('xenia'), false);
    assert.equal(tiers.apply_restore.includes('vita3k'), false);
    assert.ok(tiers.guarded_apply_restore.includes('dolphin'));
    assert.ok(tiers.guarded_apply_restore.includes('cemu'));

    for (const tool of registry.tools) {
        assert.equal(typeof tool.tier, 'string', `${tool.capabilityId} has a tier`);
        assert.ok(!tool.description || tool.description.length < 160, `${tool.capabilityId} avoids long prose`);
    }
});

test('routing trigger table covers required Gem handoffs', () => {
    const targets = WIZ_ROUTING_TRIGGERS.map((trigger) => trigger.targetGem);
    for (const gem of ['Chuck', 'Gunner', 'Blinky', 'LoRa', 'Doc']) {
        assert.ok(targets.includes(gem), `${gem} trigger exists`);
    }
    const chuck = WIZ_ROUTING_TRIGGERS.find((trigger) => trigger.targetGem === 'Chuck');
    assert.ok(chuck.keywords.includes('MAME'));
    assert.equal(chuck.templates.voice.customer, "That's Chuck's lane.");
});

test('capability state freshness uses the five minute TTL', () => {
    const now = new Date('2026-05-27T12:05:00Z').getTime();
    assert.equal(isCapabilityStateFresh('2026-05-27T12:00:01Z', now), true);
    assert.equal(isCapabilityStateFresh('2026-05-27T11:59:59Z', now), false);
});

test('prompt contains deterministic constitution rules and no roleplay fallback', () => {
    const prompt = readRepoSource('prompts/controller_wizard.prompt');

    assert.match(prompt, /MODE ARCHITECTURE/);
    assert.match(prompt, /mode=chat` is the action surface/);
    assert.match(prompt, /mode=voice` is diagnostic only/);
    assert.match(prompt, /PLAY-BY-PLAY SUPPRESSION/);
    assert.match(prompt, /Voice responses hard-cap at 3 sentences/);
    assert.match(prompt, /RESPONSE TEMPLATE KEYS/);
    assert.match(prompt, new RegExp(WIZ_CAPABILITY_ACTION_TYPE));
    assert.match(prompt, /gamepad\.input_test/);
    assert.match(prompt, /only voice-allowed action block/);
    assert.doesNotMatch(prompt, /young apprentice/i);
    assert.doesNotMatch(prompt, /ancient scrolls/i);
});

test('ConsoleWizardPanel dispatches non-PCSX2 capability actions through v1 lanes', () => {
    const panelSource = readRepoSource('frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx');

    assert.match(panelSource, /WIZ_GENERIC_PATCH_CAPABILITY_TO_EMULATOR/);
    assert.match(panelSource, /WIZ_STRUCTURED_CAPABILITY_TO_EMULATOR/);
    assert.match(panelSource, /handleWizardGenericCapabilityPreview/);
    assert.match(panelSource, /getWizardCapabilityPatch/);
    assert.match(panelSource, /handleWizardGenericApply\(genericEmulator, patch\)/);
    assert.match(panelSource, /handleWizardGenericRestore\(genericEmulator\)/);
    assert.match(panelSource, /handleDolphinGcpadNewApply\(\)/);
    assert.match(panelSource, /handleCemuControllerProfilePreview\(\)/);
    assert.doesNotMatch(panelSource, /That capability belongs to another Gem and was not executed by Wiz/);
});

test('ConsoleWizardPanel wires read-only diagnostic gamepad input tests', () => {
    const panelSource = readRepoSource('frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx');
    const hookSource = readRepoSource('frontend/src/panels/console-wizard/useWizardGamepadDiagnostics.js');

    assert.match(panelSource, /WIZ_GAMEPAD_INPUT_TEST_CAPABILITY_ID/);
    assert.match(panelSource, /startWizardDiagnosticInputTest/);
    assert.match(hookSource, /readWizardDiagnosticGamepadSnapshot/);
    assert.match(panelSource, /Controller check/);
    assert.doesNotMatch(panelSource, /TEST NEXT GAMEPAD INPUT/);
    assert.doesNotMatch(panelSource, /Wizard Diagnostic Mode/);
    assert.match(panelSource, /autoExecuteCapabilityAction=\{shouldAutoExecuteWizardCapability\}/);
    assert.match(hookSource, /Controller Chuck device detected; not a handheld gamepad/);
    assert.match(hookSource, /No live controller detected; saved/);
});
