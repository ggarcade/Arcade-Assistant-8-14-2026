export const WIZ_CAPABILITY_STATE_TTL_MS = 5 * 60 * 1000;
export const WIZ_RECENT_TURNS_LIMIT = 10;
export const WIZ_VALID_MODES = ['chat', 'voice'];
export const WIZ_VALID_SESSION_AUDIENCES = ['master_prep', 'customer'];
export const WIZ_PCSX2_CAPABILITY_ID = 'pcsx2.keyboard_sdl_pad1';
export const WIZ_GAMEPAD_INPUT_TEST_CAPABILITY_ID = 'gamepad.input_test';
export const WIZ_CAPABILITY_ACTION_TYPE = 'wizard_capability_action';
export const WIZ_EXECUTABLE_CONFIG_ACTIONS = ['preview', 'apply', 'restore'];

const wizChatConfigActions = ({
    requiresPatch = false,
    structuredRoute = false,
    requiresPreviewState = false,
    requiresOperatorArm = false,
    restoreUsesLatestBackup = false,
} = {}) => ({
    preview: {
        write: false,
        modeAllowed: ['chat'],
        requiresConfirmation: false,
        ...(structuredRoute ? { structuredRoute: true } : {}),
    },
    apply: {
        write: true,
        modeAllowed: ['chat'],
        requiresConfirmation: true,
        ...(requiresPatch ? { requiresPatch: true, patchFormat: 'flat_key_value' } : {}),
        ...(structuredRoute ? { structuredRoute: true } : {}),
        ...(requiresPreviewState ? { requiresPreviewState: true } : {}),
        ...(requiresOperatorArm ? { requiresOperatorArm: true } : {}),
    },
    restore: {
        write: true,
        modeAllowed: ['chat'],
        requiresConfirmation: true,
        ...(structuredRoute ? { structuredRoute: true } : {}),
        ...(requiresPreviewState ? { requiresPreviewState: true } : {}),
        ...(requiresOperatorArm ? { requiresOperatorArm: true } : {}),
        ...(restoreUsesLatestBackup ? { restoreUsesLatestBackup: true } : {}),
    },
});

const WIZ_GENERIC_PATCH_ACTIONS = wizChatConfigActions({
    requiresPatch: true,
    restoreUsesLatestBackup: true,
});
const WIZ_STRUCTURED_ACTIONS = wizChatConfigActions({
    structuredRoute: true,
    requiresPreviewState: true,
});
const WIZ_CEMU_STRUCTURED_ACTIONS = wizChatConfigActions({
    structuredRoute: true,
    requiresPreviewState: true,
    requiresOperatorArm: true,
});
const WIZ_INPUT_TEST_ACTIONS = Object.freeze({
    start: {
        write: false,
        modeAllowed: ['chat', 'voice'],
        requiresConfirmation: false,
    },
    cancel: {
        write: false,
        modeAllowed: ['chat', 'voice'],
        requiresConfirmation: false,
    },
});

export const WIZ_GENERIC_PATCH_CAPABILITY_TO_EMULATOR = Object.freeze({
    'retroarch.cfg_autoconfig': 'retroarch',
    'rpcs3.pad_yaml': 'rpcs3',
    'redream.controller_cfg': 'redream',
    'duckstation.controller_ini': 'duckstation',
    'ppsspp.controls_ini': 'ppsspp',
    'yuzu.controller_ini': 'yuzu',
});

export const WIZ_STRUCTURED_CAPABILITY_TO_EMULATOR = Object.freeze({
    'dolphin.gcpadnew': 'dolphin',
    'cemu.controller_profile': 'cemu',
});

export function normalizeWizMode(value, fallback = 'chat') {
    const text = String(value || '').trim().toLowerCase();
    return WIZ_VALID_MODES.includes(text) ? text : fallback;
}

export function normalizeWizSessionAudience(value, fallback = 'customer') {
    const text = String(value || '').trim().toLowerCase().replace(/-/g, '_');
    return WIZ_VALID_SESSION_AUDIENCES.includes(text) ? text : fallback;
}

export const WIZ_CAPABILITY_REGISTRY = {
    [WIZ_GAMEPAD_INPUT_TEST_CAPABILITY_ID]: {
        capabilityId: WIZ_GAMEPAD_INPUT_TEST_CAPABILITY_ID,
        name: 'Guided gamepad input test',
        category: 'read-only handheld/gamepad diagnostics',
        tier: 'diagnostic',
        access: 'readable',
        ownerGem: 'Wiz',
        routeOwner: 'console_wizard_panel_local',
        targetHint: 'Browser Gamepad API live handheld/gamepad input',
        safetyStatus: 'read_only_guided_diagnostic_no_config_writes',
        cabinetTruths: [
            'Wizard tests handheld/gamepad input only.',
            'Controller Chuck devices are not handheld gamepads.',
        ],
        actions: WIZ_INPUT_TEST_ACTIONS,
    },
    'retroarch.cfg_autoconfig': {
        capabilityId: 'retroarch.cfg_autoconfig',
        emulatorId: 'retroarch',
        name: 'RetroArch cfg/autoconfig',
        category: 'RetroArch controller configuration',
        tier: 'apply_restore',
        access: 'writable',
        ownerGem: 'Wiz',
        routeOwner: 'wizard_generic_config_writer',
        targetHint: 'portable RetroArch cfg/autoconfig under LaunchBox/Emulators',
        syntax: 'cfg',
        safetyStatus: 'policy_gated',
        cabinetTruths: ['Wizard/Chuck mapping truth decides autoconfig shape.'],
        actions: WIZ_GENERIC_PATCH_ACTIONS,
    },
    'dolphin.gcpadnew': {
        capabilityId: 'dolphin.gcpadnew',
        emulatorId: 'dolphin',
        name: 'Dolphin GCPadNew',
        category: 'Dolphin controller configuration',
        tier: 'guarded_apply_restore',
        access: 'writable',
        ownerGem: 'Wiz',
        routeOwner: 'dolphin_gcpadnew_guarded_lane',
        targetHint: 'portable GCPadNew.ini plus Dolphin.ini controller enablement',
        syntax: 'ini',
        safetyStatus: 'guarded',
        cabinetTruths: ['Dolphin writes use the guarded GCPadNew.ini lane.'],
        actions: WIZ_STRUCTURED_ACTIONS,
    },
    'cemu.controller_profile': {
        capabilityId: 'cemu.controller_profile',
        emulatorId: 'cemu',
        name: 'Cemu controller profile',
        category: 'Cemu controller configuration',
        tier: 'guarded_apply_restore',
        access: 'writable',
        ownerGem: 'Wiz',
        routeOwner: 'cemu_controller_profile_guarded_lane',
        targetHint: 'controllerProfiles/controller0.xml',
        syntax: 'xml',
        safetyStatus: 'process_close_required',
        cabinetTruths: ['Cemu writes require environment proof and process-close gating.'],
        actions: WIZ_CEMU_STRUCTURED_ACTIONS,
    },
    [WIZ_PCSX2_CAPABILITY_ID]: {
        capabilityId: WIZ_PCSX2_CAPABILITY_ID,
        emulatorId: 'pcsx2',
        name: 'PCSX2 Keyboard/SDL Pad1',
        category: 'PCSX2 controller configuration',
        tier: 'apply_restore',
        access: 'writable',
        ownerGem: 'Wiz',
        routeOwner: 'pcsx2_keyboard_sdl_pad1_service',
        target: 'LaunchBox/Emulators/PCSX2/inis/PCSX2.ini',
        targetHint: 'LaunchBox/Emulators/PCSX2/inis/PCSX2.ini',
        syntax: 'qt_unified_ini',
        safetyStatus: 'dedicated_preview_apply_restore',
        cabinetTruths: [
            'Qt unified PCSX2.ini only.',
            'Keyboard/SDL Pad1 lane; XInput remains false.',
            'No PAD.ini, LilyPad, AppData, or Documents target.',
        ],
        stateTtlMs: WIZ_CAPABILITY_STATE_TTL_MS,
        actions: wizChatConfigActions({ requiresPreviewState: true }),
    },
    'rpcs3.pad_yaml': {
        capabilityId: 'rpcs3.pad_yaml',
        emulatorId: 'rpcs3',
        name: 'RPCS3 pad YAML',
        category: 'RPCS3 controller configuration',
        tier: 'apply_restore',
        access: 'writable',
        ownerGem: 'Wiz',
        routeOwner: 'wizard_generic_config_writer',
        targetHint: 'portable RPCS3 YAML controller target',
        syntax: 'yaml',
        safetyStatus: 'policy_gated',
        cabinetTruths: ['Portable YAML targets only.'],
        actions: WIZ_GENERIC_PATCH_ACTIONS,
    },
    'redream.controller_cfg': {
        capabilityId: 'redream.controller_cfg',
        emulatorId: 'redream',
        name: 'Redream Dreamcast controller config',
        category: 'Redream controller configuration',
        tier: 'apply_restore',
        access: 'writable',
        ownerGem: 'Wiz',
        routeOwner: 'wizard_generic_config_writer',
        targetHint: 'portable Redream Dreamcast controller config',
        syntax: 'cfg',
        safetyStatus: 'policy_gated',
        cabinetTruths: ['Redream is the primary Dreamcast lane; Flycast Dreamcast is audit-only fallback.'],
        actions: WIZ_GENERIC_PATCH_ACTIONS,
    },
    'duckstation.controller_ini': {
        capabilityId: 'duckstation.controller_ini',
        emulatorId: 'duckstation',
        name: 'DuckStation controller INI',
        category: 'DuckStation controller configuration',
        tier: 'apply_restore',
        access: 'writable',
        ownerGem: 'Wiz',
        routeOwner: 'wizard_generic_config_writer',
        targetHint: 'portable DuckStation INI target',
        syntax: 'ini',
        safetyStatus: 'policy_gated',
        cabinetTruths: ['Portable INI targets only.'],
        actions: WIZ_GENERIC_PATCH_ACTIONS,
    },
    'ppsspp.controls_ini': {
        capabilityId: 'ppsspp.controls_ini',
        emulatorId: 'ppsspp',
        name: 'PPSSPP controls.ini',
        category: 'PPSSPP controller configuration',
        tier: 'apply_restore',
        access: 'writable',
        ownerGem: 'Wiz',
        routeOwner: 'wizard_generic_config_writer',
        targetHint: 'PPSSPPGold/memstick/PSP/SYSTEM/controls.ini',
        syntax: 'ini',
        safetyStatus: 'policy_gated',
        cabinetTruths: ['Native [ControlMapping] keys; stale generic p1.* keys are cleared.'],
        actions: WIZ_GENERIC_PATCH_ACTIONS,
    },
    'yuzu.controller_ini': {
        capabilityId: 'yuzu.controller_ini',
        emulatorId: 'yuzu',
        name: 'Yuzu controller INI',
        category: 'Yuzu controller configuration',
        tier: 'apply_restore',
        access: 'writable',
        ownerGem: 'Wiz',
        routeOwner: 'wizard_generic_config_writer',
        targetHint: 'portable Yuzu INI target',
        syntax: 'ini',
        safetyStatus: 'policy_gated',
        cabinetTruths: ['Portable INI targets only.'],
        actions: WIZ_GENERIC_PATCH_ACTIONS,
    },
    'launchbox.platform_xml': {
        capabilityId: 'launchbox.platform_xml',
        name: 'LaunchBox platform XML',
        category: 'LaunchBox routing',
        tier: 'route_only',
        access: 'route_only',
        ownerGem: 'LoRa',
        routeOwner: 'LoRa',
        safetyStatus: 'not_wiz_writable',
        blockerReason: 'LaunchBox platform routing belongs to LoRa.',
        actions: {},
    },
    'mame.arcade_controls': {
        capabilityId: 'mame.arcade_controls',
        name: 'MAME arcade controls',
        category: 'arcade control mapping',
        tier: 'route_only',
        access: 'route_only',
        ownerGem: 'Chuck',
        routeOwner: 'Chuck',
        safetyStatus: 'not_wiz_writable',
        blockerReason: 'Arcade/cabinet controls belong to Controller Chuck.',
        actions: {},
    },
    'pcsx2.ui_ini': {
        capabilityId: 'pcsx2.ui_ini',
        emulatorId: 'pcsx2',
        name: 'PCSX2 UI/VM INI context',
        category: 'PCSX2 read-only context',
        tier: 'readable',
        access: 'readable',
        ownerGem: 'Wiz',
        routeOwner: 'read_only_context',
        syntax: 'ini',
        safetyStatus: 'read_only',
        actions: {
            read: {
                write: false,
                modeAllowed: ['chat', 'voice'],
            },
        },
    },
};

export const WIZ_TEMPLATE_LIBRARY = {
    just_fix_it: {
        chat: {
            master_prep: "I'll preview PCSX2 first and show the exact diff before any write. If the file has drifted, I'll refresh against the current ini.",
            customer: "I'll check PCSX2 first and show you the change before anything is written.",
        },
        voice: {
            master_prep: "Switch to chat and I'll preview PCSX2 before anything is written.",
            customer: "Switch to chat and I'll show you the preview before anything is written.",
        },
    },
    stale_preview: {
        chat: {
            master_prep: 'The old preview expired, so I refreshed it against the current PCSX2 ini. This diff is the one eligible for confirmation.',
            customer: 'I refreshed the PCSX2 preview so the change matches the current file.',
        },
        voice: {
            master_prep: 'The preview expired, so I refreshed it. Switch to chat to confirm the current diff.',
            customer: 'I refreshed the preview. Switch to chat to confirm it.',
        },
    },
    pcsx2_running_write_blocked: {
        chat: {
            master_prep: 'PCSX2 is running, so the write is blocked to avoid config overwrite. Close PCSX2, then I can apply the reviewed diff.',
            customer: "PCSX2 is open, so I can't write the config yet. Close PCSX2 and I'll apply the reviewed change.",
        },
        voice: {
            master_prep: "PCSX2 is open, so the write has to wait. Close it and switch to chat - I'll stage the change there.",
            customer: "PCSX2 is open. Close it and switch to chat - I'll set up the change.",
        },
    },
    voice_mode_write_request: {
        chat: {
            master_prep: 'The write is handled in chat after preview and confirmation.',
            customer: 'The write happens in chat after you confirm the preview.',
        },
        voice: {
            master_prep: "Switch to chat and I'll stage the PCSX2 preview there for confirmation.",
            customer: "Switch to the chat panel and I'll have the preview ready for you to confirm.",
        },
    },
    backend_rejected_voice_write: {
        chat: {
            master_prep: "That can't be written from voice. Switch to chat and I'll refresh the preview for confirmation.",
            customer: "That can't be written from voice. Switch to chat and I'll have the preview ready.",
        },
        voice: {
            master_prep: "That can't be written from voice. Switch to chat and I'll refresh the preview for confirmation.",
            customer: "That can't be written from voice. Switch to chat and I'll have the preview ready.",
        },
    },
    apply_success: {
        chat: {
            master_prep: 'Applied. PCSX2 validated cleanly, and the backup reference is ready if we need to restore.',
            customer: 'Applied. The PCSX2 config validated cleanly, and a backup is available.',
        },
        voice: {
            master_prep: 'Applied. PCSX2 validated cleanly, and the backup is ready.',
            customer: 'Applied. PCSX2 validated cleanly, and a backup is available.',
        },
    },
    apply_validation_flag: {
        chat: {
            master_prep: 'The write completed, but validation flagged an issue. I can restore the pre-write backup.',
            customer: 'The change was written, but validation found a problem. I can restore the backup.',
        },
        voice: {
            master_prep: 'The write completed, but validation flagged an issue. Switch to chat to review or restore.',
            customer: 'The change was written, but validation found a problem. Switch to chat to restore.',
        },
    },
    capability_discovery: {
        chat: {
            master_prep: 'Wiz owns the default console and handheld emulator config lanes by registry tier. Chat can stage eligible previews and writes; voice only diagnoses.',
            customer: 'I can help with the default console and handheld emulator config lanes. Chat is where previews and writes happen; voice is only for diagnosis.',
        },
        voice: {
            master_prep: 'I can triage Wiz-owned emulator config lanes here, but actions happen in chat. Switch to chat for previews or writes.',
            customer: 'I can talk through the emulator config problem here. Switch to chat when you want a preview or write.',
        },
    },
    cold_voice_can_this_be_fixed: {
        chat: {
            master_prep: 'Yes. I can preview the PCSX2 fix before anything is written.',
            customer: 'Yes. I can show you the PCSX2 preview before anything is written.',
        },
        voice: {
            master_prep: "Yes. Switch to chat and I'll preview the PCSX2 fix before anything is written.",
            customer: "Yes - switch to chat and I'll show you the preview before anything is written.",
        },
    },
    all_emulators_check: {
        chat: {
            master_prep: 'I can check the Wizard-owned emulator lanes across RetroArch, Dolphin, Cemu, PCSX2, RPCS3, Redream, DuckStation, PPSSPP, and Yuzu. Xenia and Vita3K are parked for a later cabinet version.',
            customer: "I can check the console and handheld emulator config lanes. Start with scan or preview; I won't assume Chuck changed mappings unless the panel says it is out of sync.",
        },
        voice: {
            master_prep: 'I can talk through the all-emulator check here. Switch to chat for scan, preview, or write actions.',
            customer: 'I can talk through the all-emulator check here. Switch to chat for scan or preview.',
        },
    },
};

export const WIZ_ROUTING_TRIGGERS = [
    {
        targetGem: 'Chuck',
        reason: 'arcade_platform_mapping',
        keywords: ['MAME', 'Neo Geo', 'Naomi', 'Atomiswave', 'arcade platform'],
        templates: {
            chat: {
                master_prep: "That's Chuck's lane for arcade control mappings. I'll package the context so Chuck can pick up from here.",
                customer: "That belongs with Chuck. I'll hand it off.",
            },
            voice: {
                master_prep: "That's Chuck's lane. I'll hand it off.",
                customer: "That's Chuck's lane.",
            },
        },
    },
    {
        targetGem: 'Gunner',
        reason: 'light_gun',
        keywords: ['light gun', 'light guns', 'Sinden', 'AimTrak'],
        templates: {
            chat: {
                master_prep: "That's Gunner's lane for light guns. I'll package the context so Gunner can pick up from here.",
                customer: "That belongs with Gunner. I'll hand it off.",
            },
            voice: {
                master_prep: "That's Gunner's lane. I'll hand it off.",
                customer: "That's Gunner's lane.",
            },
        },
    },
    {
        targetGem: 'Blinky',
        reason: 'led_lighting',
        keywords: ['LED', 'LEDs', 'lighting'],
        templates: {
            chat: {
                master_prep: "That's Blinky's lane for LEDs and lighting. I'll package the context so Blinky can pick up from here.",
                customer: "That belongs with Blinky. I'll hand it off.",
            },
            voice: {
                master_prep: "That's Blinky's lane. I'll hand it off.",
                customer: "That's Blinky's lane.",
            },
        },
    },
    {
        targetGem: 'LoRa',
        reason: 'launchbox_platform_routing',
        keywords: ['LaunchBox platform routing', 'LaunchBox platform XML', 'platform XML'],
        templates: {
            chat: {
                master_prep: "That's LoRa's lane for LaunchBox routing and platform XML. I'll package the context so LoRa can pick up from here.",
                customer: "That belongs with LoRa. I'll hand it off.",
            },
            voice: {
                master_prep: "That's LoRa's lane. I'll hand it off.",
                customer: "That's LoRa's lane.",
            },
        },
    },
    {
        targetGem: 'Doc',
        reason: 'cross_cabinet_system_health',
        keywords: ['system health', 'cabinet health', 'cross-cabinet'],
        templates: {
            chat: {
                master_prep: "That's Doc's lane for cross-cabinet system health. I'll package the context so Doc can pick up from here.",
                customer: "That belongs with Doc. I'll hand it off.",
            },
            voice: {
                master_prep: "That's Doc's lane. I'll hand it off.",
                customer: "That's Doc's lane.",
            },
        },
    },
];

export function resolveWizTemplate(situation, { mode = 'chat', sessionAudience = 'customer' } = {}) {
    const normalizedMode = normalizeWizMode(mode);
    const normalizedAudience = normalizeWizSessionAudience(sessionAudience);
    return WIZ_TEMPLATE_LIBRARY[situation]?.[normalizedMode]?.[normalizedAudience] || '';
}

export function isCapabilityStateFresh(isoTimestamp, nowMs = Date.now()) {
    if (!isoTimestamp) return false;
    const then = new Date(isoTimestamp).getTime();
    return Number.isFinite(then) && nowMs - then <= WIZ_CAPABILITY_STATE_TTL_MS;
}

export function capabilityTierSummary() {
    const summary = {};
    for (const capability of Object.values(WIZ_CAPABILITY_REGISTRY)) {
        if (capability.ownerGem !== 'Wiz') continue;
        const tier = capability.tier || capability.access || 'unknown';
        const id = capability.emulatorId || capability.capabilityId;
        if (!id) continue;
        summary[tier] = summary[tier] || [];
        if (!summary[tier].includes(id)) summary[tier].push(id);
    }
    return Object.fromEntries(
        Object.entries(summary).map(([tier, ids]) => [tier, [...ids].sort()]),
    );
}

export function capabilityRegistryForContext() {
    return {
        version: 'wiz_capability_registry_v1',
        capabilityIdNaming: '{emulator}.{domain}_{input_or_adapter}_{profile}',
        stateTtlSeconds: WIZ_CAPABILITY_STATE_TTL_MS / 1000,
        tierSummary: capabilityTierSummary(),
        accessPolicy: {
            readable: 'diagnostic read/context only',
            writable: 'may write only from chat through backend-owned preview/apply/restore policy',
            route_only: 'route to the owning Gem; do not write',
            voice: 'voice/Diagnostic Mode may diagnose, summarize, and start read-only gamepad input tests but must not queue preview/apply/restore actions',
        },
        tools: Object.values(WIZ_CAPABILITY_REGISTRY),
    };
}
