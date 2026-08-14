/**
 * wizContextAssembler.js - Builds Diagnosis Mode context payload for WIZ AI calls.
 *
 * 3-tier context:
 *   Tier 1 (always):     timestamp, session
 *   Tier 2 (fetched):    emulator health, emulator list, detected controllers
 *   Tier 3 (static):     AI tool availability, panel capability summary
 *
 * Stays under 1500 tokens and keeps context focused on current panel state.
 */

import { buildStandardHeaders } from '../../utils/identity.js';
import {
    capabilityRegistryForContext,
    normalizeWizMode,
    normalizeWizSessionAudience,
    WIZ_CAPABILITY_STATE_TTL_MS,
    WIZ_RECENT_TURNS_LIMIT,
    WIZ_ROUTING_TRIGGERS,
    WIZ_TEMPLATE_LIBRARY,
} from './wizCapabilityConstitution.js';

const ENDPOINTS = {
    health: '/api/local/console_wizard/health',
    emulators: '/api/local/console_wizard/emulators',
    generateConfigs: '/api/local/console_wizard/generate-configs',
    controllers: '/api/local/console_wizard/controllers/all',
    chuckSync: '/api/local/console_wizard/status/chuck',
    cabinetContext: '/api/local/console_wizard/cabinet-context',
};
const PANEL_HEADERS = buildStandardHeaders({
    panel: 'console-wizard',
    scope: 'state',
    extraHeaders: {
        'Content-Type': 'application/json',
    },
});

const CUSTOMER_HIDDEN_EMULATOR_TERMS = ['teknoparrot'];
const BACKEND_DOMAIN_CLASSIFICATIONS = new Set([
    'live',
    'snapshot_only',
    'preview_only',
    'deferred',
    'excluded',
    'unsupported/dead',
]);
const CHUCK_OWNED_EMULATOR_IDS = new Set([
    'mame',
    'mame_gamepad',
    'model2',
    'supermodel',
    'demul',
    'flycast',
    'hypseus',
    'daphne',
    'daffy',
    'teknoparrot',
]);
const WIZARD_HANDHELD_EMULATOR_IDS = new Set([
    'retroarch',
    'dolphin',
    'cemu',
    'pcsx2',
    'rpcs3',
    'redream',
    'duckstation',
    'ppsspp',
    'yuzu',
]);
const WIZARD_DEFERRED_EMULATOR_IDS = new Set(['retroarch_gamepad', 'xenia', 'vita3k']);

function getEmulatorId(entry = {}) {
    return String(entry.id || entry.emulator || entry.type || '').toLowerCase();
}

function getBackendDomainClassification(entry = {}) {
    const classification = String(entry.classification || entry.domain_classification || '').toLowerCase();
    return BACKEND_DOMAIN_CLASSIFICATIONS.has(classification) ? classification : '';
}

function getExplicitDefaultVisibility(entry = {}) {
    const rawVisibility = entry.visibility || {};
    const value = entry.default_visible_in_wizard
        ?? entry.defaultVisibleInWizard
        ?? rawVisibility.default_visible_in_wizard
        ?? rawVisibility.defaultVisibleInWizard;
    return typeof value === 'boolean' ? value : null;
}

function isCustomerVisibleEmulator(entry = {}) {
    const values = [
        entry.id,
        entry.emulator,
        entry.name,
        entry.displayName,
        entry.type,
    ];
    const haystack = values
        .filter(Boolean)
        .map((value) => String(value).toLowerCase())
        .join(' ');
    return !CUSTOMER_HIDDEN_EMULATOR_TERMS.some((term) => haystack.includes(term));
}

function isDefaultWizardDomain(entry = {}) {
    if (WIZARD_DEFERRED_EMULATOR_IDS.has(getEmulatorId(entry))) return false;

    const explicitVisibility = getExplicitDefaultVisibility(entry);
    if (explicitVisibility !== null) return explicitVisibility;

    const classification = getBackendDomainClassification(entry);
    const ownership = String(entry.ownership || entry.ownership_lane || entry.ownershipLane || '').toLowerCase();
    if (!isCustomerVisibleEmulator(entry)) return false;
    if (CHUCK_OWNED_EMULATOR_IDS.has(getEmulatorId(entry)) || ownership.includes('chuck') || ownership === 'chuck_arcade') {
        return false;
    }
    if (['deferred', 'excluded', 'unsupported/dead'].includes(classification)) return false;
    return WIZARD_HANDHELD_EMULATOR_IDS.has(getEmulatorId(entry));
}

const isWizardHandheldEmulator = isDefaultWizardDomain;

function compactControllerConfig(entry = {}) {
    const raw = entry.controller_config || entry.controllerConfig || {};
    const pathHints = raw.path_hints || raw.pathHints || entry.controller_config_path_hints || [];
    const normalizedPathHints = Array.isArray(pathHints) ? pathHints.filter(Boolean) : [];

    return {
        pathHint: normalizedPathHints[0] || entry.config_path || entry.path_hint || null,
        scope: raw.config_scope || entry.controller_config_scope || 'unknown',
        readSupport: Boolean(raw.read_support ?? entry.controller_config_read_support),
        previewSupport: Boolean(raw.preview_support ?? entry.controller_config_preview_support),
        writeSupport: Boolean(raw.write_support ?? entry.controller_config_write_support),
        readStrategy: raw.read_strategy || entry.controller_config_read_strategy || null,
        previewStrategy: raw.preview_strategy || entry.controller_config_preview_strategy || null,
        supportEvidence: raw.support_evidence || entry.controller_config_support_evidence || null,
        pathResolution: raw.path_resolution || entry.controller_config_path_resolution || null,
        actionable: Boolean(raw.actionable ?? entry.controller_config_actionable),
        reason: raw.reason || entry.controller_config_reason || entry.reason || null,
    };
}

function compactRendererMetadata(entry = {}) {
    const raw = entry.renderer || {};
    return {
        hasEmulatorShapedRenderer: Boolean(
            raw.has_emulator_shaped_renderer ?? raw.hasEmulatorShapedRenderer
        ),
        emulatorShape: raw.emulator_shape || raw.emulatorShape || null,
        liveConfigSyntax: raw.live_config_syntax || raw.liveConfigSyntax || null,
        liveWriteAuthority: raw.live_write_authority || raw.liveWriteAuthority || 'none',
    };
}

function compactVisibilityMetadata(entry = {}) {
    const raw = entry.visibility || {};
    return {
        ownershipLane: entry.ownership_lane || entry.ownershipLane || raw.ownership_lane || raw.ownershipLane || null,
        defaultVisibleInWizard: Boolean(
            entry.default_visible_in_wizard
            ?? entry.defaultVisibleInWizard
            ?? raw.default_visible_in_wizard
            ?? raw.defaultVisibleInWizard
        ),
        operatorActionable: Boolean(
            entry.operator_actionable
            ?? entry.operatorActionable
            ?? raw.operator_actionable
            ?? raw.operatorActionable
        ),
        hiddenReason: entry.hidden_reason || entry.hiddenReason || raw.hidden_reason || raw.hiddenReason || null,
        exclusionReason: entry.exclusion_reason || entry.exclusionReason || raw.exclusion_reason || raw.exclusionReason || null,
    };
}

function compactCapability(entry = {}) {
    const raw = entry.capability || {};
    return {
        laneStatus: raw.lane_status || raw.laneStatus || entry.lane_status || entry.laneStatus || null,
        configPathStatus: raw.config_path_status || raw.configPathStatus || entry.config_path_status || entry.configPathStatus || null,
        readStatus: raw.read_status || raw.readStatus || entry.read_status || entry.readStatus || null,
        previewStatus: raw.preview_status || raw.previewStatus || entry.preview_status || entry.previewStatus || null,
        applyStatus: raw.apply_status || raw.applyStatus || entry.apply_status || entry.applyStatus || null,
        restoreStatus: raw.restore_status || raw.restoreStatus || entry.restore_status || entry.restoreStatus || null,
        reason: raw.reason || entry.capability_reason || entry.capabilityReason || null,
        standardMessage: raw.standard_message || raw.standardMessage || null,
    };
}

function firstPresent(...values) {
    return values.find((value) => value !== null && value !== undefined && String(value).trim() !== '') || null;
}

function compactPathResolution(config = {}) {
    const raw = config.pathResolution || {};
    return {
        status: raw.status || raw.path_status || raw.pathStatus || null,
        resolvedPath: raw.resolved_path || raw.resolvedPath || null,
        exists: typeof raw.exists === 'boolean' ? raw.exists : null,
        reason: raw.reason || null,
    };
}

function normalizePortablePath(value) {
    if (!value) return null;
    return String(value).replace(/\\/g, '/').replace(/^\.?\//, '');
}

function compactLaunchBoxTargetProof(entry = {}, config = {}, writeStatus = null) {
    const pathResolution = compactPathResolution(config);
    const path = normalizePortablePath(firstPresent(
        pathResolution.resolvedPath,
        writeStatus?.file,
        entry.live_config_file,
        entry.liveConfigFile,
        entry.config_path,
        entry.configPath,
        config.pathHint,
    ));
    if (!path) {
        return {
            status: pathResolution.status || 'unknown',
            path: null,
            evidence: pathResolution.reason || config.reason || 'No resolved config path was provided by backend context.',
        };
    }

    const launchBoxTarget = path.toLowerCase().startsWith('launchbox/emulators/');
    return {
        status: launchBoxTarget ? 'portable_launchbox_target' : 'resolved_non_launchbox_target',
        path,
        evidence: pathResolution.status || writeStatus?.status || 'backend_context_path',
    };
}

function compactProcessLock(entry = {}, id = '') {
    const raw = entry.process_lock || entry.processLock || entry.process || {};
    if (id === 'pcsx2') {
        return 'PCSX2.exe or pcsx2-qt.exe must be closed before apply or restore.';
    }
    return raw.reason || raw.rule || raw.status || null;
}

function compactBackupRestore(entry = {}, config = {}, capability = {}, id = '') {
    const applyStatus = String(capability.applyStatus || '').toLowerCase();
    const restoreStatus = String(capability.restoreStatus || '').toLowerCase();
    const writeCapable = Boolean(config.writeSupport) || applyStatus === 'ready';
    return {
        backupRequiredBeforeWrite: writeCapable,
        restoreSupport: writeCapable || restoreStatus === 'ready',
        routeOwner: id === 'pcsx2'
            ? 'dedicated_pcsx2_keyboard_sdl_pad1_service'
            : (writeCapable ? 'wizard_backend_policy' : 'none'),
    };
}

function compactKnownLimitations(id = '', config = {}, capability = {}, writeStatus = null) {
    const pathResolution = compactPathResolution(config);
    const limitations = [];
    if (id === 'pcsx2') {
        limitations.push('Pad1 Keyboard/SDL lane only; XInput stays disabled unless SDL failure is proven.');
        limitations.push('Exact portable target only: LaunchBox/Emulators/PCSX2/inis/PCSX2.ini.');
    }
    if (!config.writeSupport) {
        limitations.push('No live-write support unless backend policy marks this lane ready.');
    }
    if (pathResolution.status && pathResolution.status !== 'resolved_existing') {
        limitations.push(pathResolution.reason || `Config path status is ${pathResolution.status}.`);
    }
    if (writeStatus?.reason && limitations.length < 4) {
        limitations.push(writeStatus.reason);
    }
    if (capability.reason && limitations.length < 4) {
        limitations.push(capability.reason);
    }
    return limitations.slice(0, 4);
}

function compactCapabilityCard(entry = {}, writeStatus = null) {
    const id = getEmulatorId(entry);
    const config = compactControllerConfig(entry);
    const renderer = compactRendererMetadata(entry);
    const capability = compactCapability(entry);
    const pathResolution = compactPathResolution(config);
    const configPath = normalizePortablePath(firstPresent(
        pathResolution.resolvedPath,
        writeStatus?.file,
        entry.live_config_file,
        entry.liveConfigFile,
        entry.config_path,
        entry.configPath,
        config.pathHint,
    ));
    const currentBlocker = firstPresent(
        capability.reason,
        config.reason,
        writeStatus?.reason,
        pathResolution.reason,
        entry.reason,
    );

    return {
        id,
        displayName: entry.display_name || entry.name || entry.displayName || entry.id,
        launchBoxTargetProof: compactLaunchBoxTargetProof(entry, config, writeStatus),
        configPath,
        configSyntax: renderer.liveConfigSyntax || entry.config_format || entry.configFormat || null,
        readStrategy: config.readStrategy,
        previewStrategy: config.previewStrategy,
        writeStrategy: id === 'pcsx2' && config.writeSupport
            ? 'dedicated_pcsx2_keyboard_sdl_pad1_service'
            : (config.writeSupport ? 'backend_policy_live_write' : 'none'),
        processLock: compactProcessLock(entry, id),
        backupRestore: compactBackupRestore(entry, config, capability, id),
        knownLimitations: compactKnownLimitations(id, config, capability, writeStatus),
        currentBlocker,
    };
}

function summarizeControllerConfigDomains(entries = []) {
    return entries.reduce((summary, entry) => {
        const classification = String(entry.classification || '').toLowerCase();
        const ownership = String(entry.ownership || '').toLowerCase();
        const config = compactControllerConfig(entry);
        const visibility = compactVisibilityMetadata(entry);
        const capability = compactCapability(entry);
        const applyStatus = String(capability.applyStatus || '').toLowerCase();
        const previewStatus = String(capability.previewStatus || '').toLowerCase();

        if (visibility.defaultVisibleInWizard) summary.defaultVisible += 1;
        if (!visibility.defaultVisibleInWizard) summary.hiddenFromDefault += 1;
        if (applyStatus === 'ready' || config.writeSupport) summary.liveWriteCapable += 1;
        if (
            applyStatus !== 'ready'
            && (previewStatus === 'ready' || config.readSupport || config.previewSupport)
            && !['deferred', 'excluded', 'unsupported/dead'].includes(classification)
        ) {
            summary.readPreviewOnly += 1;
        }
        if (classification === 'deferred') summary.deferred += 1;
        if (classification === 'excluded' || ownership === 'controller_chuck') summary.excludedOrChuckOwned += 1;
        if (classification === 'unsupported/dead') summary.unsupportedDead += 1;
        return summary;
    }, {
        defaultVisible: 0,
        hiddenFromDefault: 0,
        liveWriteCapable: 0,
        readPreviewOnly: 0,
        deferred: 0,
        excludedOrChuckOwned: 0,
        unsupportedDead: 0,
    });
}

function compactCabinetContext(packet = {}) {
    return {
        generatedAt: packet.generated_at,
        deviceId: packet.device_id,
        playerCount: packet.player_count ?? null,
        ownership: packet.ownership,
        domains: Array.isArray(packet.domains)
            ? packet.domains.map((domain) => ({
                id: domain.id,
                displayName: domain.display_name || domain.name || domain.id,
                classification: domain.classification,
                ownership: domain.ownership,
                visibility: compactVisibilityMetadata(domain),
                controllerConfig: compactControllerConfig(domain),
                renderer: compactRendererMetadata(domain),
                capabilityCard: compactCapabilityCard(domain),
                reason: domain.reason,
            }))
            : [],
        mappingSources: packet.mapping_sources,
        chuckSync: packet.chuck_sync,
        targets: Array.isArray(packet.targets)
            ? packet.targets.map((target) => ({
                id: target.id,
                classification: target.classification,
                ownership: target.ownership,
                visibility: compactVisibilityMetadata(target),
                snapshotStatus: target.snapshot_status,
                snapshotFile: target.snapshot_file,
                liveConfigStatus: target.live_config_status,
                liveConfigFile: target.live_config_file,
                controllerConfig: compactControllerConfig(target),
                renderer: compactRendererMetadata(target),
                capabilityCard: compactCapabilityCard(target),
                portable: target.portable,
                sanctioned: target.sanctioned,
                rendererStatus: target.renderer_status,
                reason: target.reason,
                lastWrittenAt: target.last_written_at,
            }))
            : [],
        lastOperations: packet.last_operations,
        nextActionHints: packet.next_action_hints,
    };
}

async function safeFetch(url, { method = 'GET', body = null, scope = 'state' } = {}) {
    try {
        const headers = scope === 'state'
            ? PANEL_HEADERS
            : buildStandardHeaders({
                panel: 'console-wizard',
                scope,
                extraHeaders: {
                    'Content-Type': 'application/json',
                },
            });
        const res = await fetch(url, {
            method,
            headers,
            body: body ? JSON.stringify(body) : undefined,
        });
        if (!res.ok) {
            const detail = await res.text().catch(() => '');
            throw new Error(`${url} returned ${res.status}${detail ? `: ${detail.slice(0, 240)}` : ''}`);
        }
        return await res.json();
    } catch (error) {
        throw new Error(error?.message || `${url} is unavailable.`);
    }
}

/**
 * Assembles the context payload for the current session.
 *
 * @returns {Promise<object>} Context object to pass as extraContext to the AI.
 */
export async function assembleWizContext(options = {}) {
    const mode = normalizeWizMode(options.mode);
    const sessionAudience = normalizeWizSessionAudience(options.sessionAudience, 'master_prep');
    const recentTurns = Array.isArray(options.history)
        ? options.history.slice(-WIZ_RECENT_TURNS_LIMIT)
        : [];
    const capabilityRegistry = capabilityRegistryForContext();
    const chatWritableCapabilityIds = (capabilityRegistry.tools || [])
        .filter((tool) => tool.ownerGem === 'Wiz' && ['apply_restore', 'guarded_apply_restore'].includes(tool.tier))
        .map((tool) => tool.capabilityId);

    // Tier 1 - always present
    const ctx = {
        timestamp: new Date().toISOString(),
        panel: 'console-wizard',
        mode,
        sessionAudience,
        activeUserProfile: options.activeUserProfile || null,
        conversation: {
            mode,
            sessionAudience,
            recentTurns,
            transitionGuidance: {
                voice_then_chat: 'Customer already diagnosed verbally and switched surfaces to act. Skip intake and propose the relevant chat preview.',
                chat_then_voice: 'Customer likely needs hands free for physical verification. Resume at verification and do not queue executable config actions.',
                cold_chat: 'Standard intake.',
                cold_voice: 'Standard intake with no verbal write commitment; tell the customer to switch to chat before preview/apply/restore.',
            },
        },
        capabilityRegistry,
        responseTemplateLibrary: WIZ_TEMPLATE_LIBRARY,
        routingTriggers: WIZ_ROUTING_TRIGGERS,
        behaviorRules: {
            playByPlaySuppression: 'Do not narrate tool calls. Report the result. Only use "One moment - reading the PCSX2 config." when a call is expected to take more than a few seconds.',
            voiceSentenceTarget: '1-2 sentences',
            voiceSentenceHardCap: 3,
            capabilityStateTtlSeconds: WIZ_CAPABILITY_STATE_TTL_MS / 1000,
            greetingAndSmallTalk: 'For greetings or casual acknowledgements, answer conversationally and do not mention Chuck sync, out-of-sync status, health checks, PCSX2, previews, or writes unless the user asks for status or configuration work.',
        },
        readButDontTouchPosture: {
            readable: [
                'LaunchBox XMLs may be mentioned diagnostically but are LoRa-owned for writes.',
                'MAME INIs and arcade platform configs may be mentioned diagnostically but are Chuck-owned for writes.',
                'PCSX2 UI/VM INIs are read-only context unless a future registry tool marks them writable.',
            ],
            writable: chatWritableCapabilityIds,
            routeOnly: ['launchbox.platform_xml', 'mame.arcade_controls'],
        },
        domain: 'default-visible Wizard-owned console/handheld/gamepad emulator config awareness with hidden audit truth for excluded, unsupported, duplicate, and arcade domains',
        ownershipModel: {
            controllerWizardOwns: Array.from(WIZARD_HANDHELD_EMULATOR_IDS),
            // Historical field name: this chat-context list is a broad non-Wizard guard,
            // not exact ownership truth. It can include policy-excluded domains such as
            // TeknoParrot alongside Chuck-owned arcade/cabinet lanes. Backend
            // ownership_lane/domain metadata remains authoritative; the safety goal is
            // keeping non-Wizard targets out of normal Wizard configure guidance.
            controllerChuckOwns: Array.from(CHUCK_OWNED_EMULATOR_IDS),
            deferred: Array.from(WIZARD_DEFERRED_EMULATOR_IDS),
            liveWriteRule: 'Wizard-owned console and handheld domains can be live-write capable only when backend policy marks the lane live and the target path resolves under sanctioned drive-root paths.',
            dolphinGcpadNewRule: 'Dolphin writes target GCPadNew.ini through the guarded Preview -> Apply -> Backup -> Restore contract.',
            rendererPreviewRule: 'PCSX2, Cemu, RPCS3, Redream, DuckStation, PPSSPP, and Yuzu report lane-specific live-write status from backend policy and batch preview results. Xenia and Vita3K are parked for a later cabinet version.',
            note: 'Default Wizard UI hides Chuck-owned arcade/cabinet targets, policy exclusions, unsupported domains, and duplicate variants.',
        },
    };

    // Tier 2 - fetched in parallel
    const contextRequests = [
        ['health', safeFetch(ENDPOINTS.health)],
        ['emulators', safeFetch(ENDPOINTS.emulators)],
        ['controllers', safeFetch(ENDPOINTS.controllers)],
        ['chuckSync', safeFetch(ENDPOINTS.chuckSync)],
        ['cabinetContext', safeFetch(ENDPOINTS.cabinetContext)],
        ['writeStatus', safeFetch(ENDPOINTS.generateConfigs, {
            method: 'POST',
            body: { dry_run: true },
            scope: 'state',
        })],
    ];
    const [healthData, emulatorData, controllerData, chuckSyncData, cabinetContextData, writeStatusData] = await Promise.allSettled(
        contextRequests.map(([, request]) => request),
    );
    const settledContext = [healthData, emulatorData, controllerData, chuckSyncData, cabinetContextData, writeStatusData];
    const contextErrors = settledContext.flatMap((result, index) => (
        result.status === 'rejected'
            ? [{ source: contextRequests[index][0], message: result.reason?.message || 'Context request failed.' }]
            : []
    ));
    ctx.contextStatus = {
        status: contextErrors.length ? 'degraded' : 'ready',
        errors: contextErrors,
    };

    const cabinetContext = cabinetContextData.status === 'fulfilled' ? cabinetContextData.value : null;
    if (cabinetContext?.panel === 'console-wizard') {
        ctx.cabinetContext = compactCabinetContext(cabinetContext);
        ctx.cabinet = { playerCount: cabinetContext.player_count ?? null };
        if (Array.isArray(cabinetContext.domains)) {
            ctx.controllerConfigSummary = summarizeControllerConfigDomains(cabinetContext.domains);
        }
    }

    // Emulator health
    const rawHealth = healthData.status === 'fulfilled' ? healthData.value?.status : null;
    if (Array.isArray(rawHealth)) {
        ctx.emulatorHealth = rawHealth.filter(isWizardHandheldEmulator).map((e) => ({
            id: e.emulator || e.id,
            status: e.status,
            details: e.details || null,
        }));
    }

    const rawWriteResults = writeStatusData.status === 'fulfilled' ? writeStatusData.value?.results : null;
    const writeStatusById = new Map();
    if (Array.isArray(rawWriteResults)) {
        ctx.emulatorWriteStatus = rawWriteResults
            .filter(isWizardHandheldEmulator)
            .map((entry) => {
                const id = entry.emulator || entry.id;
                const compact = {
                    id,
                    status: entry.real_config_status || null,
                    file: entry.real_config_file || null,
                    reason: entry.real_config_reason || null,
                    serviceStatus: entry.service_status || entry.serviceStatus || null,
                };
                writeStatusById.set(String(id || '').toLowerCase(), compact);
                return compact;
            });
    }

    // Emulator list
    const rawEmulators = emulatorData.status === 'fulfilled' ? emulatorData.value?.emulators : null;
    if (Array.isArray(rawEmulators)) {
        const visibleEmulators = rawEmulators.filter(isWizardHandheldEmulator);
        ctx.emulators = visibleEmulators.map((e) => ({
            id: e.id,
            displayName: e.name || e.displayName || e.id,
            classification: e.classification,
            ownership: e.ownership,
            visibility: compactVisibilityMetadata(e),
            controllerConfig: compactControllerConfig(e),
            capability: compactCapability(e),
            writeStatus: writeStatusById.get(getEmulatorId(e)) || null,
            renderer: compactRendererMetadata(e),
            capabilityCard: compactCapabilityCard(e, writeStatusById.get(getEmulatorId(e)) || null),
            reason: e.reason,
            status: e.status || 'ok',
        }));
        ctx.emulatorCapabilityCards = ctx.emulators.map((entry) => entry.capabilityCard);
        ctx.controllerConfigSummary = ctx.controllerConfigSummary || summarizeControllerConfigDomains(visibleEmulators);
    }

    // Detected controllers
    const rawControllers = controllerData.status === 'fulfilled' ? controllerData.value : null;
    const controllerList = rawControllers?.controllers ?? rawControllers?.results ?? [];
    if (Array.isArray(controllerList) && controllerList.length) {
        ctx.detectedControllers = controllerList.slice(0, 4).map((c, i) => ({
            player: c.player ?? i + 1,
            name: c.name || c.displayName || c.id || 'Unknown',
            deviceClass: c.device_class || c.deviceClass || 'unknown',
            owner: c.controller_domain || c.controllerDomain || null,
            selectableByWizard: c.selectable_by_wizard ?? c.selectableByWizard ?? false,
            connected: c.connected ?? true,
        }));
    } else {
        ctx.detectedControllers = [];
    }
    ctx.controllerContextStatus = controllerData.status === 'fulfilled' ? 'ready' : 'unavailable';

    // Chuck sync status - useful only when the user asks for status, preview, or config alignment.
    const chuckSync = chuckSyncData.status === 'fulfilled' ? chuckSyncData.value : null;
    if (chuckSync) {
        ctx.chuckSyncStatus = {
            isOutOfSync: chuckSync.isOutOfSync ?? false,
            currentMappingHash: chuckSync.currentMappingHash ?? null,
            lastSyncedHash: chuckSync.lastSyncedHash ?? null,
        };
    }

    // Tier 3 - static capability hint
    ctx.availableActions = [
        'Explain controller-config path, scope, and read/preview/write support by emulator domain',
        'Explain renderer provenance and live-write status for each Wizard-owned emulator lane',
        'Use backend batch preview results to distinguish ready, unchanged, missing, blocked, failed, and unsupported lanes',
        'Propose registered wizard_capability_action preview/apply/restore blocks only for backend-actionable Wizard targets',
        'For generic patch lanes, emit apply only with an exact reviewed flat key/value patch; otherwise emit preview first',
        'For Dolphin and Cemu, keep apply/restore inside their guarded lane proof state',
        'For normal controller setup, direct the customer to Configure All Wizard Targets; reserve capability previews for an explicit engineering request',
        'Advise when arcade/cabinet targets should move to Controller Chuck',
        'Restore individual or all Wizard-owned emulators to Golden defaults',
    ];
    if (ctx.chuckSyncStatus?.isOutOfSync === true) {
        ctx.availableActions.push('Chuck sync status is out of sync; mention it only when the user asks for health, sync, emulator config drift, preview, or apply alignment');
    } else {
        ctx.availableActions.push('Do not claim Chuck mappings changed or offer Sync from Chuck unless chuckSyncStatus.isOutOfSync is true or the user explicitly asks for Chuck sync');
    }

    return ctx;
}
