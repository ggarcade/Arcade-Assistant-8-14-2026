import React from 'react'
import DolphinGcpadNewLane from './DolphinGcpadNewLane'
import DuckStationControllerConfigLane from './DuckStationControllerConfigLane'
import FlycastControllerConfigLane from './FlycastControllerConfigLane'
import PCSX2ControllerConfigLane from './PCSX2ControllerConfigLane'
import PPSSPPControllerConfigLane from './PPSSPPControllerConfigLane'
import RPCS3ControllerConfigLane from './RPCS3ControllerConfigLane'
import RedreamControllerConfigLane from './RedreamControllerConfigLane'
import YuzuControllerConfigLane from './YuzuControllerConfigLane'

/**
 * DashboardTab - Overview tab for Console Wizard V2.
 * Displays: health status, controller detection, emulator table, quick actions.
 * All state is owned by ConsoleWizardPanel and passed as props.
 */
const CLASSIFICATION_LABELS = {
    live: 'Live Write',
    snapshot_only: 'Snapshot / Read',
    preview_only: 'Read/Preview Only',
    deferred: 'Deferred',
    excluded: 'Excluded',
    'unsupported/dead': 'Unsupported',
}

const SCOPE_LABELS = {
    global: 'Global',
    profile: 'Profile',
    'per-game': 'Per-game',
    'user-profile': 'User profile',
    generated_snapshot: 'Generated snapshot',
    unknown: 'Unknown',
}

const WIZARD_DEVICE_ROUTING_OPTIONS = [
    { value: 'use_gamepad', label: 'Use as gamepad' },
    { value: 'ignore_pacto_paxco', label: 'Ignore: Pacto/Paxco Tech encoder board' },
    { value: 'ignore_cabinet_encoder', label: 'Ignore: cabinet encoder board' },
]

function getWizardDeviceRoutingValue(controller = {}) {
    return controller?.wizard_ignore?.action || 'use_gamepad'
}

function getWizardIgnoredLabel(controller = {}) {
    return controller?.wizard_ignore_label
        || controller?.wizard_ignore?.label
        || 'Ignored by Wizard: cabinet encoder board'
}

function getControllerDeviceClass(controller = {}) {
    return String(controller.device_class || controller.deviceClass || '').toLowerCase()
}

function getControllerDeviceClassLabel(controller = {}) {
    const deviceClass = getControllerDeviceClass(controller)
    if (deviceClass === 'console_gamepad') return 'Console gamepad'
    if (deviceClass === 'arcade_encoder') return 'Arcade encoder'
    return 'Unknown device'
}

function getControllerDeviceIcon(controller = {}) {
    const deviceClass = getControllerDeviceClass(controller)
    if (deviceClass === 'arcade_encoder') return 'settings_input_component'
    if (deviceClass === 'unknown') return 'help'
    return 'sports_esports'
}

function formatOwnershipLabel(value = '') {
    const normalized = String(value || '').toLowerCase()
    if (normalized === 'controller_chuck') return 'Chuck-owned arcade controls'
    if (normalized === 'controller_wizard') return 'Controller Wizard'
    if (normalized === 'controller_wizard_read_only') return 'Controller Wizard read-only'
    if (normalized === 'deferred_explicit_exclusion') return 'Excluded by policy'
    if (normalized === 'outside_controller_wizard_v1') return 'Outside Wizard V1'
    return normalized ? normalized.replaceAll('_', ' ') : 'Unassigned'
}

function formatOwnershipLaneLabel(value = '') {
    const normalized = String(value || '').toLowerCase()
    if (normalized === 'wizard_console') return 'Wizard console/gamepad'
    if (normalized === 'wizard_handheld') return 'Wizard handheld/gamepad'
    if (normalized === 'chuck_arcade') return 'Chuck-owned arcade controls'
    if (normalized === 'policy_excluded') return 'Policy excluded'
    if (normalized === 'unsupported') return 'Unsupported'
    if (normalized === 'audit_only') return 'Audit only'
    return normalized ? normalized.replaceAll('_', ' ') : 'Audit only'
}

function getHiddenReason(emu = {}) {
    const domain = emu || {}
    return domain.hiddenReason || domain.exclusionReason || domain.controllerConfigReason || domain.classificationReason || domain.statusReason || 'Hidden from the default Wizard workflow.'
}

function getControllerConfig(emu = {}) {
    return emu?.controllerConfig || {}
}

function getCapability(emu = {}) {
    return emu?.capability || {}
}

function getDashboardEmulatorId(emu = {}) {
    return String(emu.id || emu.emulator || emu.type || '').toLowerCase()
}

function getRenderer(emu = {}) {
    const raw = emu?.renderer || {}
    return {
        hasEmulatorShapedRenderer: Boolean(
            raw.hasEmulatorShapedRenderer ?? raw.has_emulator_shaped_renderer
        ),
        emulatorShape: raw.emulatorShape || raw.emulator_shape || null,
        liveConfigSyntax: raw.liveConfigSyntax || raw.live_config_syntax || null,
        liveWriteAuthority: raw.liveWriteAuthority || raw.live_write_authority || 'none',
    }
}

function getRendererLabel(emu = {}) {
    const renderer = getRenderer(emu)
    const controllerConfig = getControllerConfig(emu)
    const classification = String(emu?.classification || '').toLowerCase()

    if (renderer.liveWriteAuthority && renderer.liveWriteAuthority !== 'none') {
        return `Live ${renderer.liveWriteAuthority} config writer`
    }
    if (renderer.hasEmulatorShapedRenderer && renderer.emulatorShape) {
        return `Emulator-shaped preview: ${renderer.emulatorShape}`
    }
    if (
        controllerConfig.previewSupport
        && !['deferred', 'excluded', 'unsupported/dead'].includes(classification)
    ) {
        return 'Generic preview only'
    }
    return 'No renderer'
}

function getClassificationLabel(emu = {}) {
    const domain = emu || {}
    const classification = String(domain.classification || '').toLowerCase()
    const ownership = String(domain.ownership || '').toLowerCase()
    const reason = String(domain.controllerConfigReason || domain.classificationReason || '').toLowerCase()

    if (classification === 'deferred' && reason.includes('portable')) {
        return 'Deferred: portable path not proven'
    }
    if (classification === 'excluded' && ownership === 'controller_chuck') {
        return 'Chuck-owned arcade controls'
    }
    if (classification === 'excluded') {
        return 'Excluded by policy'
    }
    return CLASSIFICATION_LABELS[classification] || classification.replaceAll('_', ' ') || 'Unknown'
}

function getCapabilityTone(emu = {}) {
    const domain = emu || {}
    const classification = String(domain.classification || '').toLowerCase()
    const applyStatus = String(getCapability(domain).applyStatus || domain.applyStatus || '').toLowerCase()
    if (applyStatus === 'ready' || getControllerConfig(domain).writeSupport) return 'live'
    if (classification === 'deferred') return 'deferred'
    if (classification === 'excluded') return 'excluded'
    if (classification === 'unsupported/dead') return 'unsupported'
    return 'preview'
}

function getControllerPathHint(emu = {}) {
    const domain = emu || {}
    const controllerConfig = getControllerConfig(domain)
    return controllerConfig.pathHint || domain.configPath || domain.pathHint || 'No path contract'
}

function formatScope(scope = 'unknown') {
    return SCOPE_LABELS[scope] || String(scope).replaceAll('_', ' ')
}

function getPathResolution(controllerConfig = {}) {
    const config = controllerConfig || {}
    return config.pathResolution || config.path_resolution || {}
}

function getRealConfigStatus(domain = {}) {
    const current = domain || {}
    return String(current.realConfigStatus || current.real_config_status || current.liveConfigStatus || current.live_config_status || '').toLowerCase()
}

function getRealConfigFile(domain = {}) {
    const current = domain || {}
    return current.realConfigFile || current.real_config_file || current.liveConfigFile || current.live_config_file || ''
}

function getWriteStatusLabel(domain = {}) {
    const current = domain || {}
    const controllerConfig = getControllerConfig(current)
    const capability = getCapability(current)
    const applyStatus = String(capability.applyStatus || current.applyStatus || '').toLowerCase()
    const readStatus = String(capability.readStatus || current.readStatus || '').toLowerCase()
    const configPathStatus = String(capability.configPathStatus || current.configPathStatus || '').toLowerCase()
    const status = getRealConfigStatus(current)
    if (readStatus === 'blocked' && configPathStatus === 'blocked_unsanctioned') return 'Not Sanctioned'
    if (readStatus === 'blocked') return 'Blocked'
    if (applyStatus === 'ready') return 'Apply Ready'
    if (applyStatus === 'snapshot_only') return 'Snapshot Only'
    if (applyStatus === 'preview_only') return 'Preview Only'
    if (applyStatus === 'blocked') return 'Blocked'
    if (applyStatus === 'deferred') return 'Deferred'
    if (applyStatus === 'excluded') return 'Excluded'
    if (applyStatus === 'unsupported') return 'Unsupported'
    if (status === 'path_not_found') return 'Config Missing'
    if (status === 'not_sanctioned') return 'Not Sanctioned'
    if (status === 'no_writer') return 'No Writer'
    if (controllerConfig.writeSupport || status === 'written') return 'Write OK'
    if (status === 'write_available') return 'Write Ready'
    return 'No Write'
}

function getWriteReason(domain = {}) {
    const current = domain || {}
    const controllerConfig = getControllerConfig(current)
    const capability = getCapability(current)
    const status = getRealConfigStatus(current)
    const file = getRealConfigFile(current)
    const backendReason = current.realConfigReason || current.real_config_reason || ''
    if (status === 'written') return 'Latest backend run reported a live config write.'
    if (status === 'path_not_found') return `Config not found at ${file || getControllerPathHint(current)}. Verify emulator installation.`
    if (status === 'not_sanctioned') return 'Path not in sanctioned list.'
    if (status === 'no_writer') return backendReason || 'No live config writer is available for this file format.'
    if (backendReason) return backendReason
    if (capability.reason) return capability.reason

    const pathResolution = getPathResolution(controllerConfig)
    if (pathResolution.status === 'candidate_missing') {
        return `Config not found at ${pathResolution.resolved_path || getControllerPathHint(current)}. Verify emulator installation.`
    }
    if (pathResolution.status === 'ambiguous_existing') return 'Multiple portable config candidates exist; choose one before previewing.'
    if (pathResolution.status === 'blocked_unsanctioned') return 'Resolved controller config path is not sanctioned by manifest.'
    if (pathResolution.status === 'outside_root') return 'Discovered path is outside the configured arcade root.'
    if (pathResolution.status === 'user_profile_not_portable') return 'Known config path is under a user profile, not the portable arcade root.'
    if (pathResolution.reason) return pathResolution.reason
    return controllerConfig.reason || current.classificationReason || current.statusReason || '-'
}

function SupportBadge({ enabled, children, live = false, title = '' }) {
    return (
        <span
            className={`wiz-support-badge ${enabled ? 'wiz-support-badge--on' : 'wiz-support-badge--off'} ${live ? 'wiz-support-badge--live' : ''}`}
            title={title}
        >
            {children}
        </span>
    )
}

function buildKnowledgeCounts(emulators = []) {
    return emulators.reduce((counts, emu) => {
        const domain = emu || {}
        const classification = String(domain.classification || '').toLowerCase()
        const controllerConfig = getControllerConfig(domain)
        const capability = getCapability(domain)
        const applyStatus = String(capability.applyStatus || domain.applyStatus || '').toLowerCase()
        const previewStatus = String(capability.previewStatus || domain.previewStatus || '').toLowerCase()

        counts.total += 1
        if (applyStatus === 'ready') counts.liveWrite += 1
        if (
            applyStatus !== 'ready'
            && (previewStatus === 'ready' || controllerConfig.readSupport || controllerConfig.previewSupport)
            && !['deferred', 'excluded', 'unsupported/dead'].includes(classification)
        ) {
            counts.readPreviewOnly += 1
        }
        if (domain.snapshotEnabled || domain.liveWriteEnabled) counts.backendActionable += 1
        return counts
    }, {
        total: 0,
        liveWrite: 0,
        readPreviewOnly: 0,
        backendActionable: 0,
    })
}

export default function DashboardTab({
    emulators,
    auditEmulators = [],
    filteredEmulators,
    selectedEmulatorId,
    selectedEmulator,
    selectedHealth,
    selectedPreviewEntry,
    selectedQuirks,
    healthMap,
    healthUnavailable,
    healthMessage,
    health,
    statusFilter,
    setStatusFilter,
    setSelectedEmulatorId,
    setDetailsTab,
    detailsTab,
    attentionEntries,
    panelStatus,
    scanInFlight,
    refreshAll,
    handlePreviewAll,
    previewLoading,
    previewResult,
    previewModalOpen,
    handleRestoreEmulator,
    handleRestoreAll,
    restoringEmulatorId,
    restoringAll,
    settingDefaults,
    lastActions,
    detectedControllers,
    ignoredWizardControllers = [],
    controllerDetectionLoading,
    controllerDetectionError,
    wizardDeviceRoutingSaving = false,
    wizardDeviceRoutingError = null,
    onWizardDeviceRoutingChange,
    autoConfigSummary,
    handleDetectControllers,
    chuckStatus,
    chuckMappingMissing = false,
    requiresRestart,
    quirkResults,
    tendenciesData,
    tendenciesProfileId,
    wizDiagnosticModeActive = false,
    dolphinPreviewState = null,
    dolphinPreviewLoading = false,
    dolphinApplyState = null,
    dolphinApplyLoading = false,
    dolphinRestoreState = null,
    dolphinRestoreLoading = false,
    onPreviewDolphinGcpadNew,
    onApplyDolphinGcpadNew,
    onRestoreDolphinGcpadNew,
    pcsx2PreviewState = null,
    pcsx2PreviewLoading = false,
    pcsx2ApplyState = null,
    pcsx2ApplyLoading = false,
    pcsx2RestoreState = null,
    pcsx2RestoreLoading = false,
    onPreviewPCSX2Keyboard,
    onApplyPCSX2Keyboard,
    onRestorePCSX2Keyboard,
    yuzuPreviewState = null,
    yuzuPreviewLoading = false,
    onPreviewYuzuControllerConfig,
    citraPreviewState = null,
    citraPreviewLoading = false,
    onPreviewCitraControllerConfig,
    flycastPreviewState = null,
    flycastPreviewLoading = false,
    onPreviewFlycastControllerConfig,
    rpcs3PreviewState = null,
    rpcs3PreviewLoading = false,
    onPreviewRPCS3ControllerConfig,
    ppssppPreviewState = null,
    ppssppPreviewLoading = false,
    onPreviewPPSSPPControllerConfig,
    duckstationPreviewState = null,
    duckstationPreviewLoading = false,
    onPreviewDuckStationControllerConfig,
    redreamPreviewState = null,
    redreamPreviewLoading = false,
    onPreviewRedreamControllerConfig,
    describeHealth,
    showDevErrorDetails,
    onWizardGenericApply,
    onWizardGenericRestore,
    wizardApplyLoading = false,
    wizardRestoreLoading = false,
    wizardLastApplyResult = null,
    formatSystems,
    relativeTime,
}) {
    const knowledgeCounts = buildKnowledgeCounts(emulators)
    const selectedControllerConfig = getControllerConfig(selectedEmulator)
    const selectedCapability = getCapability(selectedEmulator)
    const selectedWriteLabel = getWriteStatusLabel(selectedEmulator)
    const selectedWriteOk = ['Apply Ready', 'Write OK', 'Write Ready'].includes(selectedWriteLabel)
    const selectedReadReady = String(selectedCapability.readStatus || selectedEmulator?.readStatus || '').toLowerCase() === 'ready'
    const selectedPreviewReady = String(selectedCapability.previewStatus || selectedEmulator?.previewStatus || '').toLowerCase() === 'ready'
    const selectedRendererLabel = getRendererLabel(selectedEmulator)

    return (
        <div className="wiz-tab-dashboard" role="tabpanel" aria-label="Dashboard">
            {/* Status cards */}
            <div className="wiz-status-row">
                <div className="wiz-status-card">
                    <span className="wiz-status-card__icon material-symbols-outlined">monitoring</span>
                    <div className="wiz-status-card__body">
                        <span className="wiz-status-card__value">{knowledgeCounts.total}</span>
                        <span className="wiz-status-card__label">Wizard Targets</span>
                    </div>
                </div>
                <div className="wiz-status-card">
                    <span className="wiz-status-card__icon material-symbols-outlined">edit_note</span>
                    <div className="wiz-status-card__body">
                        <span className="wiz-status-card__value">{knowledgeCounts.liveWrite}</span>
                        <span className="wiz-status-card__label">Live Write Capable</span>
                    </div>
                </div>
                <div className="wiz-status-card">
                    <span className="wiz-status-card__icon material-symbols-outlined">visibility</span>
                    <div className="wiz-status-card__body">
                        <span className="wiz-status-card__value">{knowledgeCounts.readPreviewOnly}</span>
                        <span className="wiz-status-card__label">Read/Preview Only</span>
                    </div>
                </div>
                <div className="wiz-status-card">
                    <span className="wiz-status-card__icon material-symbols-outlined">fact_check</span>
                    <div className="wiz-status-card__body">
                        <span className="wiz-status-card__value">{knowledgeCounts.backendActionable}</span>
                        <span className="wiz-status-card__label">Snapshot Targets</span>
                    </div>
                </div>
            </div>

            {/* Controller detection */}
            <section className="wiz-section">
                <div className="wiz-section__header">
                    <h2>Wizard Gamepad Devices</h2>
                    <p>Controller Wizard scans handheld/gamepad devices. Controller Chuck handles arcade cabinet/control-panel mappings.</p>
                </div>

                <div className="wiz-alert wiz-alert--info">
                    <span className="material-symbols-outlined">info</span>
                    <span>
                        Default view shows Wizard-owned console, handheld, and gamepad emulator targets only.
                        Live-write lanes use guarded Preview - Apply - Backup - Restore flows. Missing emulator folders are reported instead of guessed.
                    </span>
                </div>

                <div className="wiz-alert wiz-alert--neutral">
                    <span className="material-symbols-outlined">joystick</span>
                    <span>
                        Controller Chuck handles arcade/cabinet targets. Wizard keeps those domains in backend audit truth without promoting them in the normal configure list.
                    </span>
                </div>

                {chuckMappingMissing && (
                    <div className="wiz-alert wiz-alert--warning">
                        <span className="material-symbols-outlined">sync_problem</span>
                        <span>
                            Waiting for Chuck mapping before config generation. Emulator/domain awareness remains read-only.
                        </span>
                    </div>
                )}

                {chuckStatus?.isOutOfSync && (
                    <div className="wiz-alert wiz-alert--warning">
                        <span className="material-symbols-outlined">sync_problem</span>
                        <span>
                            Wizard outputs are older than Controller Chuck's current controls.json; run Generate Configs or Sync from Chuck to refresh the full render.
                        </span>
                    </div>
                )}

                <div className="wiz-section__actions">
                    <button
                        type="button"
                        className="wiz-btn wiz-btn--ghost"
                        onClick={handleDetectControllers}
                        disabled={controllerDetectionLoading}
                    >
                        <span className="material-symbols-outlined">gamepad</span>
                        {controllerDetectionLoading ? 'Scanning...' : 'Detect Controllers'}
                    </button>
                </div>

                {controllerDetectionError && (
                    <div className="wiz-alert wiz-alert--error">
                        <span className="material-symbols-outlined">error</span>
                        {controllerDetectionError}
                    </div>
                )}

                {wizardDeviceRoutingError && (
                    <div className="wiz-alert wiz-alert--error">
                        <span className="material-symbols-outlined">error</span>
                        {wizardDeviceRoutingError}
                    </div>
                )}

                {detectedControllers.length > 0 && (
                    <div className="wiz-controller-grid">
                        {detectedControllers.map((controller, idx) => (
                            <div key={controller.device_id || controller.id || idx} className="wiz-controller-card">
                                <div className="wiz-controller-card__icon">
                                    <span className="material-symbols-outlined">{getControllerDeviceIcon(controller)}</span>
                                </div>
                                <div className="wiz-controller-card__info">
                                    <span className="wiz-controller-card__name">{controller.name}</span>
                                    <span className="wiz-controller-card__details">
                                        {controller.manufacturer} - {controller.button_count} buttons
                                        <span className="wiz-badge">
                                            {getControllerDeviceClassLabel(controller)}
                                        </span>
                                        {controller.has_profile && (
                                            <span className="wiz-badge wiz-badge--success">
                                                <span className="material-symbols-outlined">check_circle</span>
                                                Profile
                                            </span>
                                        )}
                                    </span>
                                </div>
                                <div className="wiz-controller-card__routing">
                                    <select
                                        className="wiz-device-routing-select"
                                        value="use_gamepad"
                                        disabled={wizardDeviceRoutingSaving}
                                        aria-label={`Wizard routing for ${controller.name}`}
                                        onChange={(event) => onWizardDeviceRoutingChange?.(controller, event.target.value)}
                                    >
                                        {WIZARD_DEVICE_ROUTING_OPTIONS.map((option) => (
                                            <option key={option.value} value={option.value}>
                                                {option.label}
                                            </option>
                                        ))}
                                    </select>
                                </div>
                            </div>
                        ))}
                    </div>
                )}

                {ignoredWizardControllers.length > 0 && (
                    <div className="wiz-controller-grid wiz-controller-grid--ignored">
                        {ignoredWizardControllers.map((controller, idx) => (
                            <div key={controller.device_id || controller.id || `ignored-${idx}`} className="wiz-controller-card wiz-controller-card--ignored">
                                <div className="wiz-controller-card__icon">
                                    <span className="material-symbols-outlined">block</span>
                                </div>
                                <div className="wiz-controller-card__info">
                                    <span className="wiz-controller-card__name">{controller.name}</span>
                                    <span className="wiz-controller-card__details">
                                        {controller.manufacturer} - {controller.button_count} buttons
                                    </span>
                                    <span className="wiz-controller-card__ignored">
                                        {getWizardIgnoredLabel(controller)}
                                    </span>
                                </div>
                                <div className="wiz-controller-card__routing">
                                    <select
                                        className="wiz-device-routing-select"
                                        value={getWizardDeviceRoutingValue(controller)}
                                        disabled={wizardDeviceRoutingSaving}
                                        aria-label={`Wizard routing for ignored ${controller.name}`}
                                        onChange={(event) => onWizardDeviceRoutingChange?.(controller, event.target.value)}
                                    >
                                        {WIZARD_DEVICE_ROUTING_OPTIONS.map((option) => (
                                            <option key={option.value} value={option.value}>
                                                {option.label}
                                            </option>
                                        ))}
                                    </select>
                                </div>
                            </div>
                        ))}
                    </div>
                )}

                {autoConfigSummary && (
                    <div className="wiz-config-summary">
                        <div className="wiz-config-summary__row">
                            <strong>Mapping source</strong>
                            <span>{autoConfigSummary.mapping_source} ({autoConfigSummary.mapping_source_path})</span>
                        </div>
                        <div className="wiz-config-summary__row">
                            <strong>Result counts</strong>
                            <span>
                                {autoConfigSummary.realEmulatorFiles.length} live config write
                                {autoConfigSummary.realEmulatorFiles.length === 1 ? '' : 's'};{' '}
                                {autoConfigSummary.snapshotFiles.length} Wizard snapshot
                                {autoConfigSummary.snapshotFiles.length === 1 ? '' : 's'};{' '}
                                {autoConfigSummary.liveConfigIssues?.length ?? 0} live target
                                {(autoConfigSummary.liveConfigIssues?.length ?? 0) === 1 ? '' : 's'} not written
                                {autoConfigSummary.notInstalled?.length > 0
                                    ? `; ${autoConfigSummary.notInstalled.length} not installed on this drive`
                                    : ''}
                            </span>
                        </div>
                        {(autoConfigSummary.chuckOwnedExcluded?.length > 0 || autoConfigSummary.deferredExcluded?.length > 0) && (
                            <div className="wiz-config-summary__row">
                                <strong>Excluded from Wizard score</strong>
                                <span>
                                    {autoConfigSummary.chuckOwnedExcluded?.length > 0
                                        ? `Chuck-owned: ${autoConfigSummary.chuckOwnedExcluded.join(', ')}. `
                                        : ''}
                                    {autoConfigSummary.deferredExcluded?.length > 0
                                        ? `Deferred: ${autoConfigSummary.deferredExcluded.join(', ')}.`
                                        : ''}
                                </span>
                            </div>
                        )}
                        <div className="wiz-config-summary__row">
                            <strong>Live emulator config writes</strong>
                            <span>
                                {autoConfigSummary.realEmulatorFiles.length
                                    ? autoConfigSummary.realEmulatorFiles.join(', ')
                                    : 'None reported by backend'}
                            </span>
                        </div>
                        <div className="wiz-config-summary__row">
                            <strong>Console Wizard snapshots</strong>
                            <span>
                                {autoConfigSummary.snapshotFiles.length
                                    ? autoConfigSummary.snapshotFiles.join(', ')
                                    : 'None'}
                            </span>
                        </div>
                        {autoConfigSummary.liveConfigIssues?.length > 0 && (
                            <div className="wiz-config-summary__row wiz-config-summary__row--warning">
                                <strong>Live config not written</strong>
                                <span>
                                    {autoConfigSummary.liveConfigIssues
                                        .map((entry) => `${entry.emulator}: ${entry.status}${entry.reason ? ` - ${entry.reason}` : ''}`)
                                        .join('; ')}
                                </span>
                            </div>
                        )}
                        {autoConfigSummary.notInstalled?.length > 0 && (
                            <div className="wiz-config-summary__row">
                                <strong>Not installed on this drive</strong>
                                <span>
                                    {autoConfigSummary.notInstalled
                                        .map((entry) => `${entry.emulator}: ${entry.reason}`)
                                        .join('; ')}
                                </span>
                            </div>
                        )}
                        {autoConfigSummary.skipped.length > 0 && (
                            <div className="wiz-config-summary__row">
                                <strong>Skipped</strong>
                                <span>
                                    {autoConfigSummary.skipped
                                        .map((entry) => `${entry.emulator}: ${entry.reason}`)
                                        .join(', ')}
                                </span>
                            </div>
                        )}
                    </div>
                )}
            </section>

            {/* Emulator table */}
            <section className="wiz-section">
                <div className="wiz-section__header">
                    <div>
                        <h2>Wizard Controller Domains</h2>
                        <p>Default list includes Wizard-owned console, handheld, and gamepad targets only.</p>
                    </div>
                    <div className="wiz-section__filter">
                        <button
                            className={`wiz-tab-btn ${statusFilter === 'all' ? 'wiz-tab-btn--active' : ''}`}
                            onClick={() => setStatusFilter('all')}
                        >
                            Domains ({emulators.length})
                        </button>
                        <button
                            className={`wiz-tab-btn ${statusFilter === 'attention' ? 'wiz-tab-btn--active' : ''}`}
                            onClick={() => setStatusFilter('attention')}
                        >
                            Attention ({attentionEntries.length})
                        </button>
                    </div>
                </div>

                <div className="wiz-emulator-list">
                    <div className="wiz-emulator-row wiz-emulator-row--header">
                        <div>Domain</div>
                        <div>Ownership</div>
                        <div>Controller config path hint</div>
                        <div>Scope</div>
                        <div>Support</div>
                        <div>Reason / blocker</div>
                    </div>
                    {!filteredEmulators.length && (
                        <div className="wiz-empty-state">
                            No default-visible Wizard domains found. Scan emulators or check backend audit truth below.
                        </div>
                    )}
                    {filteredEmulators.map((emu) => {
                        const hEntry = healthMap.get(emu.id)
                        const isSelected = emu.id === selectedEmulatorId
                        const capabilityText = getClassificationLabel(emu)
                        const capabilityTone = getCapabilityTone(emu)
                        const controllerConfig = getControllerConfig(emu)
                        const capability = getCapability(emu)
                        const renderer = getRenderer(emu)
                        const pathHint = getControllerPathHint(emu)
                        const scopeText = formatScope(controllerConfig.scope || emu.controllerConfigScope)
                        const writeStatusLabel = getWriteStatusLabel(emu)
                        const writeOk = ['Apply Ready', 'Write OK', 'Write Ready'].includes(writeStatusLabel)
                        const reasonText = getWriteReason(emu)
                        const readReady = String(capability.readStatus || emu.readStatus || '').toLowerCase() === 'ready'
                        const previewReady = String(capability.previewStatus || emu.previewStatus || '').toLowerCase() === 'ready'
                        const healthText = hEntry
                            ? describeHealth(hEntry)
                            : (emu.classificationReason || emu.statusReason || '-')
                        return (
                            <div
                                key={emu.id}
                                className={`wiz-emulator-row ${isSelected ? 'wiz-emulator-row--selected' : ''}`}
                                onClick={() => {
                                    setSelectedEmulatorId(emu.id)
                                    setDetailsTab('summary')
                                }}
                                role="button"
                                tabIndex={0}
                            >
                                <div className="wiz-emulator-row__name">
                                    <span className={`wiz-dot wiz-dot--${emu.status || 'unknown'}`} />
                                    <span>{emu.displayName}</span>
                                    <span className={`wiz-domain-pill wiz-domain-pill--${capabilityTone}`}>
                                        {capabilityText}
                                    </span>
                                    {renderer.hasEmulatorShapedRenderer && renderer.liveWriteAuthority === 'none' && (
                                        <span className="wiz-renderer-badge">emulator-shaped</span>
                                    )}
                                </div>
                                <div className="wiz-emulator-row__ownership" title={formatOwnershipLabel(emu.ownership)}>
                                    {formatOwnershipLabel(emu.ownership)}
                                </div>
                                <div className="wiz-emulator-row__path" title={pathHint}>
                                    {pathHint}
                                </div>
                                <div className="wiz-emulator-row__scope" title={scopeText}>
                                    {scopeText}
                                </div>
                                <div className="wiz-emulator-row__support" title="Read / Preview / Write support">
                                    <SupportBadge enabled={readReady} title={reasonText}>Read</SupportBadge>
                                    <SupportBadge enabled={previewReady} title={reasonText}>Preview</SupportBadge>
                                    <SupportBadge enabled={writeOk} live={writeOk} title={reasonText}>
                                        {writeStatusLabel}
                                    </SupportBadge>
                                </div>
                                <div className="wiz-emulator-row__reason" title={`${reasonText} ${healthText}`}>
                                    {reasonText}
                                </div>
                            </div>
                        )
                    })}
                </div>

                {auditEmulators.length > 0 && (
                    <details className="wiz-audit-domains">
                        <summary>
                            <span>Advanced / Audit domains</span>
                            <span>{auditEmulators.length} hidden from default Wizard view</span>
                        </summary>
                        <div className="wiz-audit-domain-list">
                            <div className="wiz-audit-domain-row wiz-audit-domain-row--header">
                                <div>Domain</div>
                                <div>Lane</div>
                                <div>Reason hidden</div>
                                <div>Actionability</div>
                            </div>
                            {auditEmulators.map((emu) => (
                                <div key={emu.id} className="wiz-audit-domain-row">
                                    <div className="wiz-audit-domain-row__name">
                                        <span>{emu.displayName}</span>
                                        <span className={`wiz-domain-pill wiz-domain-pill--${getCapabilityTone(emu)}`}>
                                            {getClassificationLabel(emu)}
                                        </span>
                                    </div>
                                    <div>{formatOwnershipLaneLabel(emu.ownershipLane)}</div>
                                    <div title={getHiddenReason(emu)}>{getHiddenReason(emu)}</div>
                                    <div>
                                        <span className="wiz-support-badge wiz-support-badge--off">
                                            Not in default configure list
                                        </span>
                                    </div>
                                </div>
                            ))}
                        </div>
                    </details>
                )}

                {selectedEmulator && (
                    <div className="wiz-domain-detail">
                        <div className="wiz-domain-detail__header">
                            <div>
                                <h3>{selectedEmulator.displayName}</h3>
                                <p>{getClassificationLabel(selectedEmulator)}</p>
                            </div>
                            <span className={`wiz-domain-pill wiz-domain-pill--${getCapabilityTone(selectedEmulator)}`}>
                                {selectedWriteLabel}
                            </span>
                        </div>
                        <div className="wiz-domain-detail__grid">
                            <div>
                                <label>Controller config path</label>
                                <span>{getControllerPathHint(selectedEmulator)}</span>
                            </div>
                            <div>
                                <label>Config scope</label>
                                <span>{formatScope(selectedControllerConfig.scope || selectedEmulator.controllerConfigScope)}</span>
                            </div>
                            <div>
                                <label>Ownership</label>
                                <span>{formatOwnershipLabel(selectedEmulator.ownership)}</span>
                            </div>
                            <div>
                                <label>Path source</label>
                                <span>{selectedControllerConfig.pathSource || 'unknown'}</span>
                            </div>
                            <div>
                                <label>Backend actionable</label>
                                <span>{selectedEmulator.snapshotEnabled || selectedEmulator.liveWriteEnabled ? 'Snapshot/write target' : 'No backend apply target'}</span>
                            </div>
                            <div>
                                <label>Snapshot health</label>
                                <span>{selectedHealth ? describeHealth(selectedHealth) : 'No snapshot health record'}</span>
                            </div>
                            <div>
                                <label>Renderer</label>
                                <span>{selectedRendererLabel}</span>
                            </div>
                        </div>
                        <div className="wiz-domain-detail__support">
                            <SupportBadge enabled={selectedReadReady} title={getWriteReason(selectedEmulator)}>Read</SupportBadge>
                            <SupportBadge enabled={selectedPreviewReady} title={getWriteReason(selectedEmulator)}>Preview</SupportBadge>
                            <SupportBadge enabled={selectedWriteOk} live={selectedWriteOk} title={getWriteReason(selectedEmulator)}>
                                {selectedWriteLabel}
                            </SupportBadge>
                        </div>
                        <p className="wiz-domain-detail__reason">
                            {selectedCapability.standardMessage || getWriteReason(selectedEmulator) || selectedControllerConfig.reason || selectedEmulator.classificationReason || 'No blocker recorded.'}
                        </p>
                    </div>
                )}

                {selectedEmulator && getDashboardEmulatorId(selectedEmulator) === 'dolphin' && (
                    <DolphinGcpadNewLane
                        diagnosticModeActive={wizDiagnosticModeActive}
                        previewState={dolphinPreviewState}
                        previewLoading={dolphinPreviewLoading}
                        applyState={dolphinApplyState}
                        applyLoading={dolphinApplyLoading}
                        restoreState={dolphinRestoreState}
                        restoreLoading={dolphinRestoreLoading}
                        onPreview={onPreviewDolphinGcpadNew}
                        onApply={onApplyDolphinGcpadNew}
                        onRestore={onRestoreDolphinGcpadNew}
                    />
                )}

                {selectedEmulator && getDashboardEmulatorId(selectedEmulator) === 'pcsx2' && (
                    <PCSX2ControllerConfigLane
                        diagnosticModeActive={wizDiagnosticModeActive}
                        previewState={pcsx2PreviewState}
                        previewLoading={pcsx2PreviewLoading}
                        applyState={pcsx2ApplyState}
                        applyLoading={pcsx2ApplyLoading}
                        restoreState={pcsx2RestoreState}
                        restoreLoading={pcsx2RestoreLoading}
                        onPreview={onPreviewPCSX2Keyboard}
                        onApply={onApplyPCSX2Keyboard}
                        onRestore={onRestorePCSX2Keyboard}
                    />
                )}

                {selectedEmulator && getDashboardEmulatorId(selectedEmulator) === 'yuzu' && (
                    <YuzuControllerConfigLane
                        previewState={yuzuPreviewState}
                        previewLoading={yuzuPreviewLoading}
                        onPreview={onPreviewYuzuControllerConfig}
                        onApply={onWizardGenericApply}
                        onRestore={onWizardGenericRestore}
                        applyLoading={wizardApplyLoading}
                        restoreLoading={wizardRestoreLoading}
                        lastApplyResult={wizardLastApplyResult}
                    />
                )}

                {selectedEmulator && getDashboardEmulatorId(selectedEmulator) === 'flycast_dreamcast' && (
                    <FlycastControllerConfigLane
                        previewState={flycastPreviewState}
                        previewLoading={flycastPreviewLoading}
                        onPreview={onPreviewFlycastControllerConfig}
                    />
                )}

                {selectedEmulator && getDashboardEmulatorId(selectedEmulator) === 'rpcs3' && (
                    <RPCS3ControllerConfigLane
                        previewState={rpcs3PreviewState}
                        previewLoading={rpcs3PreviewLoading}
                        onPreview={onPreviewRPCS3ControllerConfig}
                        onApply={onWizardGenericApply}
                        onRestore={onWizardGenericRestore}
                        applyLoading={wizardApplyLoading}
                        restoreLoading={wizardRestoreLoading}
                        lastApplyResult={wizardLastApplyResult}
                    />
                )}

                {selectedEmulator && getDashboardEmulatorId(selectedEmulator) === 'ppsspp' && (
                    <PPSSPPControllerConfigLane
                        previewState={ppssppPreviewState}
                        previewLoading={ppssppPreviewLoading}
                        onPreview={onPreviewPPSSPPControllerConfig}
                        onApply={onWizardGenericApply}
                        onRestore={onWizardGenericRestore}
                        applyLoading={wizardApplyLoading}
                        restoreLoading={wizardRestoreLoading}
                        lastApplyResult={wizardLastApplyResult}
                    />
                )}

                {selectedEmulator && getDashboardEmulatorId(selectedEmulator) === 'duckstation' && (
                    <DuckStationControllerConfigLane
                        previewState={duckstationPreviewState}
                        previewLoading={duckstationPreviewLoading}
                        onPreview={onPreviewDuckStationControllerConfig}
                        onApply={onWizardGenericApply}
                        onRestore={onWizardGenericRestore}
                        applyLoading={wizardApplyLoading}
                        restoreLoading={wizardRestoreLoading}
                        lastApplyResult={wizardLastApplyResult}
                    />
                )}

                {selectedEmulator && getDashboardEmulatorId(selectedEmulator) === 'redream' && (
                    <RedreamControllerConfigLane
                        previewState={redreamPreviewState}
                        previewLoading={redreamPreviewLoading}
                        onPreview={onPreviewRedreamControllerConfig}
                        onApply={onWizardGenericApply}
                        onRestore={onWizardGenericRestore}
                        applyLoading={wizardApplyLoading}
                        restoreLoading={wizardRestoreLoading}
                        lastApplyResult={wizardLastApplyResult}
                    />
                )}
            </section>

            {/* Quick actions */}
            <section className="wiz-section wiz-section--actions">
                <button
                    type="button"
                    className="wiz-btn wiz-btn--ghost"
                    onClick={refreshAll}
                    disabled={scanInFlight}
                >
                    <span className="material-symbols-outlined">refresh</span>
                    {scanInFlight ? 'Scanning...' : 'Scan Emulators'}
                </button>
                <button
                    type="button"
                    className="wiz-btn wiz-btn--primary"
                    onClick={handlePreviewAll}
                    disabled={previewLoading || chuckMappingMissing}
                    title={chuckMappingMissing ? 'Waiting for Chuck mapping before config generation.' : undefined}
                >
                    <span className="material-symbols-outlined">preview</span>
                    {previewLoading ? 'Generating...' : 'Preview from Chuck Mapping'}
                </button>
                <button
                    type="button"
                    className="wiz-btn wiz-btn--ghost"
                    onClick={handleRestoreAll}
                    disabled={restoringAll}
                >
                    <span className="material-symbols-outlined">restore</span>
                    {restoringAll ? 'Repairing...' : 'Repair All Configs'}
                </button>
            </section>
        </div>
    )
}
