/**
 * HardwareTab.jsx
 * ─────────────────────────────────────────────────────────────
 * Extracted from LEDBlinkyPanel.jsx (L4014–4463)
 *
 * Renders the "Hardware" tab:
 *   • WebSocket connection panel (connect / disconnect)
 *   • Connection log
 *   • LED Engine diagnostics
 *   • Detected LED Devices list
 *   • Channel Test controls
 *   • Hardware Test buttons (All On / Off, Chase, Rainbow)
 *
 * All state and callbacks received via props.
 * ─────────────────────────────────────────────────────────────
 */

import React from 'react'
import ComingSoonTag from './ComingSoonTag'

const HardwareTab = ({
    // Connection
    connectionStatus,
    toggleWebSocketConnection,
    isRefreshingStatus,
    gatewaySocketUrl,
    hardwareStatus,
    ownershipStatus,
    // Refresh
    refreshHardwareStatus,
    // Connection log
    connectionLog,
    // Engine diagnostics
    engineDiagnostics,
    simulationMode,
    queueDepth,
    pendingCommands,
    wsConnectionCount,
    activePatternName,
    registryMessage,
    engineEvents,
    formatTimestampValue,
    // Devices
    connectedDevices,
    // Channel test
    registryDevices,
    channelTestDevice,
    setChannelTestDevice,
    channelTestChannel,
    setChannelTestChannel,
    handleChannelTest,
    isTestingChannel,
    channelTestResult,
    // Hardware test
    triggerHardwareTest,
    runRollCall,
    isRunningRollCall,
    rollCallResult,
    applianceReadiness,
    exportStatus,
    deviceDoctorStatus,
    isLoadingDeviceDoctor,
    refreshDeviceDoctor,
    repairDeviceDoctor,
    isRepairingDeviceDoctor,
    deviceDoctorRepairResult,
    ComingSoonTagOverride
}) => {
    const Tag = ComingSoonTagOverride || ComingSoonTag
    const ownership = ownershipStatus || {}
    const conflictLevel = ownership.conflict_risk?.level || 'unknown'
    const conflictColor = conflictLevel === 'high'
        ? '#f87171'
        : conflictLevel === 'medium'
            ? '#fbbf24'
            : conflictLevel === 'low'
                ? '#10b981'
                : '#9ca3af'
    const boolLabel = (value) => {
        if (value === true) return 'Yes'
        if (value === false) return 'No'
        return 'Unknown'
    }
    const textValue = (value) => {
        if (value === null || value === undefined || value === '') return 'None'
        return String(value)
    }
    const statusColor = (status) => {
        if (status === true || status === 'ok' || status === 'ready' || status === 'software_ready_physical_pending') return '#10b981'
        if (status === false || status === 'error' || status === 'blocked' || status === 'failed') return '#f87171'
        if (String(status || '').includes('pending') || String(status || '').includes('missing') || status === 'warning' || status === 'needs_repair') return '#fbbf24'
        return '#9ca3af'
    }
    const customEngine = ownership.custom_engine || {}
    const commercialBlinky = ownership.commercial_blinky || {}
    const vendorTool = ownership.vendor_tool || {}
    const arbiter = ownership.arbiter || {}
    const runtimeStatus = hardwareStatus?.runtime || {}
    const registry = runtimeStatus.registry || {}
    const logicalDeviceCount = registry.logical_device_count ?? connectedDevices.length
    const channelsPerLogicalDevice = registry.channels_per_logical_device ?? connectedDevices[0]?.channels ?? null
    const logicalChannelCapacity = registry.logical_channel_capacity ??
        connectedDevices.reduce((total, device) => total + (Number(device.channels) || 0), 0)
    const physicalBoardCount = registry.physical_board_count
    const physicalBoardLabel = typeof physicalBoardCount === 'number' ? String(physicalBoardCount) : 'Unknown'
    const physicalBoardSource = registry.physical_board_count_source || 'unknown'
    const shimStatus = registry.shim_status || runtimeStatus.engine?.shim_status || 'unknown'
    const shimAvailable = registry.shim_available ?? runtimeStatus.engine?.shim_available ?? null
    const deviceSemantics = registry.device_semantics || runtimeStatus.engine?.device_semantics || 'unknown'
    const registrySummary = registryMessage ||
        (simulationMode
            ? 'Simulation mode - no LED hardware detected.'
            : deviceSemantics === 'logical_ledwiz_addresses'
                ? 'Logical LED-Wiz address space is available.'
                : 'LED hardware runtime is reporting active devices.')
    const deviceDoctorLayers = Array.isArray(deviceDoctorStatus?.layers) ? deviceDoctorStatus.layers : []
    const doctorSeverityColor = (status) => {
        if (status === 'ok' || status === 'ready') return '#10b981'
        if (status === 'warning' || status === 'needs_repair') return '#fbbf24'
        if (status === 'error' || status === 'blocked' || status === 'repair_failed') return '#f87171'
        return '#9ca3af'
    }
    const repairDisabled = !deviceDoctorStatus?.repair_available || isRepairingDeviceDoctor || isLoadingDeviceDoctor
    const readinessStatus = applianceReadiness?.status || 'not checked'
    const readinessColor = statusColor(readinessStatus)
    const physicalValidationStatus = applianceReadiness?.physical_validation_status || 'unknown'
    const softwareReady = applianceReadiness?.software_ready
    const readinessLedWiz = applianceReadiness?.ledwiz || {}
    const readinessShim = applianceReadiness?.shim || {}
    const readinessCommercial = applianceReadiness?.commercial_ledblinky || {}
    const readinessProcess = applianceReadiness?.commercial_process || {}
    const channelSource = applianceReadiness?.channel_source || {}
    const exportTruth = exportStatus || applianceReadiness?.ledblinky_export?.status || {}
    const exportValidation = exportTruth.validation || applianceReadiness?.ledblinky_export?.validation || {}
    const channelMapExists = exportTruth.json_exists ?? channelSource.json_exists
    const xmlExists = exportTruth.xml_exists ?? applianceReadiness?.ledblinky_export?.xml_exists
    const processRunning = readinessProcess.running ?? commercialBlinky.process_running ?? commercialBlinky.is_running
    const processCount = Array.isArray(readinessProcess.processes)
        ? readinessProcess.processes.length
        : Array.isArray(commercialBlinky.processes)
            ? commercialBlinky.processes.length
            : 0

    return (
        <div style={{ padding: '24px', overflowY: 'auto' }}>
            <div style={{
                padding: '24px',
                background: '#000000',
                borderRadius: '12px',
                marginBottom: '20px',
                border: '1px solid #7c3aed'
            }}>
                {/* Section Title */}
                <div style={{
                    fontSize: '18px',
                    fontWeight: '700',
                    color: '#9333ea',
                    marginBottom: '20px',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '10px'
                }}>
                    <span>🔧</span>
                    <span>Office Hardware Validation</span>
                </div>
                <div style={{ color: '#9ca3af', fontSize: '13px', marginBottom: '16px' }}>
                    Read-only status checks plus short, non-persistent LED tests for pre-duplication hardware proof.
                </div>

                <div style={{
                    padding: '16px',
                    borderRadius: '8px',
                    border: `1px solid ${doctorSeverityColor(deviceDoctorStatus?.status)}`,
                    background: '#050505',
                    marginBottom: '20px'
                }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: '12px', alignItems: 'flex-start', marginBottom: '12px' }}>
                        <div>
                            <div style={{ color: '#d1d5db', fontSize: '16px', fontWeight: '700' }}>LED-Wiz Device Doctor</div>
                            <div style={{ color: '#9ca3af', fontSize: '12px', marginTop: '4px' }}>
                                {deviceDoctorStatus?.summary || 'Checks whether Windows, Arcade Assistant, and LEDBlinky agree about the LED-Wiz board.'}
                            </div>
                        </div>
                        <div style={{ color: doctorSeverityColor(deviceDoctorStatus?.status), fontSize: '12px', fontWeight: '700', textTransform: 'uppercase' }}>
                            {deviceDoctorStatus?.status || 'not checked'}
                        </div>
                    </div>

                    {deviceDoctorStatus?.next_action && (
                        <div style={{ color: '#d1d5db', fontSize: '13px', marginBottom: '12px' }}>
                            Next: {deviceDoctorStatus.next_action}
                        </div>
                    )}

                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '10px', marginBottom: '12px' }}>
                        {deviceDoctorLayers.length > 0 ? deviceDoctorLayers.map((layer) => (
                            <div key={layer.id} style={{
                                border: '1px solid #1f2937',
                                borderRadius: '6px',
                                padding: '10px',
                                background: '#000000'
                            }}>
                                <div style={{ display: 'flex', justifyContent: 'space-between', gap: '8px', marginBottom: '6px' }}>
                                    <span style={{ color: '#d1d5db', fontSize: '12px', fontWeight: '700' }}>{layer.label}</span>
                                    <span style={{ color: doctorSeverityColor(layer.status), fontSize: '11px', fontWeight: '700', textTransform: 'uppercase' }}>{layer.status}</span>
                                </div>
                                <div style={{ color: '#9ca3af', fontSize: '11px', lineHeight: 1.4 }}>{layer.message}</div>
                            </div>
                        )) : (
                            <div style={{ color: '#6b7280', fontSize: '12px' }}>
                                Run Device Doctor to check LED-Wiz detection.
                            </div>
                        )}
                    </div>

                    {deviceDoctorStatus?.detected_boards?.length > 0 && (
                        <div style={{ color: '#9ca3af', fontSize: '12px', marginBottom: '12px' }}>
                            Board: {deviceDoctorStatus.detected_boards.map((board) => `Unit ${board.unit} ${board.vid_pid}`).join(', ')}
                        </div>
                    )}

                    {deviceDoctorRepairResult && (
                        <div style={{ color: deviceDoctorRepairResult.success ? '#10b981' : '#f87171', fontSize: '12px', marginBottom: '12px' }}>
                            Repair result: {deviceDoctorRepairResult.status}. Backup: {deviceDoctorRepairResult.backup_path || 'none'}
                        </div>
                    )}

                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '10px' }}>
                        <button
                            onClick={refreshDeviceDoctor}
                            disabled={isLoadingDeviceDoctor}
                            style={{
                                padding: '10px 14px',
                                borderRadius: '6px',
                                border: '1px solid #7c3aed',
                                background: '#000000',
                                color: '#d1d5db',
                                cursor: isLoadingDeviceDoctor ? 'not-allowed' : 'pointer',
                                fontSize: '13px',
                                fontWeight: '600',
                                opacity: isLoadingDeviceDoctor ? 0.65 : 1
                            }}
                        >
                            {isLoadingDeviceDoctor ? 'Checking...' : 'Refresh Device Doctor'}
                        </button>
                        <button
                            onClick={repairDeviceDoctor}
                            disabled={repairDisabled}
                            title={deviceDoctorStatus?.repair_blockers?.[0] || undefined}
                            style={{
                                padding: '10px 14px',
                                borderRadius: '6px',
                                border: '1px solid #10b981',
                                background: repairDisabled ? '#0f172a' : '#065f46',
                                color: '#ffffff',
                                cursor: repairDisabled ? 'not-allowed' : 'pointer',
                                fontSize: '13px',
                                fontWeight: '700',
                                opacity: repairDisabled ? 0.6 : 1
                            }}
                        >
                            {isRepairingDeviceDoctor ? 'Repairing...' : 'Repair LEDBlinky Detection'}
                        </button>
                    </div>
                </div>

                {/* ─── Ownership Status ─── */}
                <div style={{
                    padding: '16px',
                    borderRadius: '8px',
                    border: '1px solid #1f2937',
                    background: '#050505',
                    marginBottom: '20px'
                }}>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '12px', marginBottom: '12px' }}>
                        <div>
                            <div style={{ fontSize: '16px', fontWeight: '700', color: '#9333ea' }}>LED Ownership Status</div>
                            <div style={{ color: '#9ca3af', fontSize: '12px', marginTop: '4px' }}>Diagnostic/read-only. No ownership enforcement is active.</div>
                            <div style={{ marginTop: '12px', padding: '12px', borderRadius: '8px', border: `1px solid ${readinessColor}`, background: '#000000' }}>
                                <div style={{ color: readinessColor, fontSize: '12px', fontWeight: '700', textTransform: 'uppercase', marginBottom: '8px' }}>
                                    Software Readiness / Physical Proof: {readinessStatus}
                                </div>
                                <div style={{ color: '#d1d5db', fontSize: '12px', lineHeight: 1.5 }}>
                                    Software ready: {boolLabel(softwareReady)}. Physical validation: {physicalValidationStatus}.
                                    LED-Wiz detected: {boolLabel(readinessLedWiz.detected)} ({readinessLedWiz.board_count ?? physicalBoardLabel} board(s)).
                                    LEDBlinky.exe available: {boolLabel(readinessCommercial.exists ?? commercialBlinky.available)}, OS process: {boolLabel(processRunning)} ({processCount}).
                                    AA engine: {textValue(applianceReadiness?.engine_mode || (simulationMode ? 'simulation' : 'hardware'))}; logical devices: {applianceReadiness?.logical_device_count ?? logicalDeviceCount}.
                                    Shim built: {boolLabel(readinessShim.daemon_exists ?? shimAvailable)}.
                                    Channel map: {channelMapExists ? 'present' : 'missing'}; InputMap XML: {xmlExists ? 'present' : 'missing'}; XML valid: {boolLabel(exportValidation.valid)}.
                                </div>
                                {(applianceReadiness?.next_action || exportTruth.next_action || exportValidation.next_action) && (
                                    <div style={{ color: '#fbbf24', fontSize: '12px', marginTop: '8px' }}>
                                        Next: {applianceReadiness?.next_action || exportTruth.next_action || exportValidation.next_action}
                                    </div>
                                )}
                            </div>
                        </div>
                        <div style={{ color: conflictColor, fontSize: '13px', fontWeight: '700', textTransform: 'uppercase' }}>
                            {conflictLevel}
                        </div>
                    </div>
                    {ownershipStatus ? (
                        <>
                            <div style={{
                                display: 'grid',
                                gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))',
                                gap: '12px',
                                marginBottom: '12px'
                            }}>
                                <div style={{ border: '1px solid #1f2937', borderRadius: '6px', padding: '10px', background: '#000000' }}>
                                    <div style={{ color: '#d1d5db', fontSize: '13px', fontWeight: '700', marginBottom: '6px' }}>Custom Engine</div>
                                    <div style={{ color: '#9ca3af', fontSize: '12px' }}>Available: {boolLabel(customEngine.available)}</div>
                                    <div style={{ color: '#9ca3af', fontSize: '12px' }}>Running: {boolLabel(customEngine.running)}</div>
                                    <div style={{ color: '#9ca3af', fontSize: '12px' }}>Mode: {textValue(customEngine.mode)}</div>
                                    <div style={{ color: '#9ca3af', fontSize: '12px' }}>Pattern: {textValue(customEngine.active_pattern)}</div>
                                </div>
                                <div style={{ border: '1px solid #1f2937', borderRadius: '6px', padding: '10px', background: '#000000' }}>
                                    <div style={{ color: '#d1d5db', fontSize: '13px', fontWeight: '700', marginBottom: '6px' }}>Commercial LEDBlinky</div>
                                    <div style={{ color: '#9ca3af', fontSize: '12px' }}>Available: {boolLabel(commercialBlinky.available)}</div>
                                    <div style={{ color: '#9ca3af', fontSize: '12px' }}>Running: {boolLabel(commercialBlinky.is_running)}</div>
                                    <div style={{ color: '#9ca3af', fontSize: '12px' }}>Game: {textValue(commercialBlinky.current_game)}</div>
                                    <div style={{ color: '#9ca3af', fontSize: '12px' }}>Pending: {textValue(commercialBlinky.pending_selection)}</div>
                                </div>
                                <div style={{ border: '1px solid #1f2937', borderRadius: '6px', padding: '10px', background: '#000000' }}>
                                    <div style={{ color: '#d1d5db', fontSize: '13px', fontWeight: '700', marginBottom: '6px' }}>Vendor Tool</div>
                                    <div style={{ color: '#9ca3af', fontSize: '12px' }}>Recently launched: {boolLabel(vendorTool.recently_launched)}</div>
                                    <div style={{ color: '#9ca3af', fontSize: '12px' }}>Tool: {textValue(vendorTool.last_tool)}</div>
                                    <div style={{ color: '#9ca3af', fontSize: '12px' }}>Last launch: {textValue(vendorTool.last_launched_at)}</div>
                                </div>
                                <div style={{ border: '1px solid #1f2937', borderRadius: '6px', padding: '10px', background: '#000000' }}>
                                    <div style={{ color: '#d1d5db', fontSize: '13px', fontWeight: '700', marginBottom: '6px' }}>Priority Arbiter</div>
                                    <div style={{ color: '#9ca3af', fontSize: '12px' }}>Available: {boolLabel(arbiter.available)}</div>
                                    <div style={{ color: '#9ca3af', fontSize: '12px' }}>Owner: {textValue(arbiter.current_owner)}</div>
                                    <div style={{ color: '#9ca3af', fontSize: '12px' }}>Stack: {Array.isArray(arbiter.stack) ? arbiter.stack.length : 0}</div>
                                </div>
                            </div>
                            {ownership.conflict_risk?.reasons?.length > 0 && (
                                <div style={{ color: '#fbbf24', fontSize: '12px', marginBottom: '8px' }}>
                                    {ownership.conflict_risk.reasons.join(' ')}
                                </div>
                            )}
                            {ownership.warnings?.length > 0 && (
                                <div style={{ color: '#9ca3af', fontSize: '12px' }}>
                                    {ownership.warnings.join(' ')}
                                </div>
                            )}
                        </>
                    ) : (
                        <div style={{ color: '#6b7280', fontSize: '12px' }}>Ownership diagnostics will appear after the next status refresh.</div>
                    )}
                </div>

                {/* ─── Connection Status Card ─── */}
                <div style={{
                    background: '#000000',
                    border: '1px solid #9333ea',
                    borderRadius: '12px',
                    padding: '20px',
                    marginBottom: '20px'
                }}>
                    <div style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        marginBottom: '16px'
                    }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                            <div style={{
                                width: '8px',
                                height: '8px',
                                borderRadius: '50%',
                                background: connectionStatus === 'connected' ? '#9333ea' : '#ef4444'
                            }} />
                            <span>{connectionStatus === 'connected' ? 'Connected' : 'Disconnected'}</span>
                        </div>
                        <button
                            onClick={toggleWebSocketConnection}
                            disabled={isRefreshingStatus}
                            title={isRefreshingStatus ? 'Refreshing hardware status...' : undefined}
                            style={{
                                background: connectionStatus === 'connected' ? '#ef4444' : '#10b981',
                                border: 'none',
                                color: '#000000',
                                padding: '8px 16px',
                                borderRadius: '6px',
                                cursor: isRefreshingStatus ? 'not-allowed' : 'pointer',
                                fontSize: '13px',
                                fontWeight: '600',
                                opacity: isRefreshingStatus ? 0.6 : 1
                            }}
                        >
                            {connectionStatus === 'connected' ? 'Disconnect' : 'Connect'}
                        </button>
                    </div>

                    <div style={{ marginBottom: '10px' }}>
                        <label style={{ display: 'block', marginBottom: '6px', fontSize: '13px', color: '#d1d5db' }}>Gateway Endpoint</label>
                        <div style={{
                            width: '100%',
                            padding: '10px 14px',
                            background: '#0a0a0a',
                            border: '1px solid #7c3aed',
                            borderRadius: '6px',
                            color: '#ffffff',
                            fontSize: '13px',
                            fontFamily: 'monospace'
                        }}>
                            {gatewaySocketUrl}
                        </div>
                    </div>

                    <div style={{ fontSize: '12px', color: '#6b7280', marginTop: '10px' }}>
                        <div>Connections now route through the gateway endpoint (/api/local/led/ws) so headers stay intact.</div>
                        {hardwareStatus?.ws?.target ? (
                            <div>Hardware proxy target: <span style={{ color: '#d1d5db' }}>{hardwareStatus.ws.target}</span></div>
                        ) : (
                            <div>The gateway is currently running in mock mode (no hardware target configured).</div>
                        )}
                        {hardwareStatus?.updated_at && (
                            <div>Last updated: {new Date(hardwareStatus.updated_at).toLocaleTimeString()}</div>
                        )}
                    </div>
                </div>

                {/* ─── Connection Log ─── */}
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '8px' }}>
                    <span style={{ color: '#9ca3af', fontSize: '13px' }}>Connection Log</span>
                    <button
                        onClick={refreshHardwareStatus}
                        disabled={isRefreshingStatus}
                        style={{
                            padding: '6px 12px',
                            borderRadius: '6px',
                            border: '1px solid #7c3aed',
                            background: '#0a0a0a',
                            color: '#e5e7eb',
                            fontSize: '12px',
                            cursor: isRefreshingStatus ? 'not-allowed' : 'pointer',
                            opacity: isRefreshingStatus ? 0.6 : 1
                        }}
                    >
                        Refresh
                    </button>
                </div>

                <div style={{
                    background: '#000000',
                    border: '1px solid #7c3aed',
                    borderRadius: '8px',
                    padding: '16px',
                    fontFamily: 'monospace',
                    fontSize: '12px',
                    maxHeight: '200px',
                    overflowY: 'auto',
                    marginBottom: '20px'
                }}>
                    {connectionLog.length > 0 ? (
                        connectionLog.map((entry, index) => (
                            <div key={index} style={{
                                color: entry.type === 'success' ? '#10b981' : entry.type === 'error' ? '#ef4444' : entry.type === 'warning' ? '#f59e0b' : '#9333ea',
                                marginBottom: '3px'
                            }}>
                                [{entry.timestamp}] {entry.message}
                            </div>
                        ))
                    ) : (
                        <div style={{ color: '#6b7280' }}>Connection log will appear here...</div>
                    )}
                </div>

                {/* ─── LED Engine Status ─── */}
                <div style={{
                    padding: '16px',
                    borderRadius: '8px',
                    border: '1px solid #1f2937',
                    background: '#050505',
                    marginBottom: '20px'
                }}>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '12px' }}>
                        <span style={{ color: '#9ca3af', fontSize: '13px' }}>LED Engine Status</span>
                        <button
                            onClick={refreshHardwareStatus}
                            disabled={isRefreshingStatus}
                            style={{
                                padding: '6px 12px',
                                borderRadius: '6px',
                                border: '1px solid #7c3aed',
                                background: '#0a0a0a',
                                color: '#e5e7eb',
                                fontSize: '12px',
                                cursor: isRefreshingStatus ? 'not-allowed' : 'pointer',
                                opacity: isRefreshingStatus ? 0.6 : 1
                            }}
                        >
                            Refresh
                        </button>
                    </div>
                    {engineDiagnostics ? (
                        <>
                            <div style={{
                                display: 'grid',
                                gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
                                gap: '12px',
                                marginBottom: '12px'
                            }}>
                                <div style={{ color: '#d1d5db', fontSize: '13px' }}>
                                    <div style={{ color: '#9ca3af', fontSize: '11px' }}>Loop</div>
                                    <div>{engineDiagnostics.running ? 'Running' : 'Stopped'}</div>
                                </div>
                                <div style={{ color: '#d1d5db', fontSize: '13px' }}>
                                    <div style={{ color: '#9ca3af', fontSize: '11px' }}>Mode</div>
                                    <div>{simulationMode ? 'Simulation' : 'Hardware'}</div>
                                </div>
                                <div style={{ color: '#d1d5db', fontSize: '13px' }}>
                                    <div style={{ color: '#9ca3af', fontSize: '11px' }}>Tick Interval</div>
                                    <div>{engineDiagnostics.tick_ms ? `${(Number(engineDiagnostics.tick_ms) || 0).toFixed(2)} ms` : 'Unknown'}</div>
                                </div>
                                <div style={{ color: '#d1d5db', fontSize: '13px' }}>
                                    <div style={{ color: '#9ca3af', fontSize: '11px' }}>Last HID Write</div>
                                    <div>{formatTimestampValue(engineDiagnostics.last_hid_write)}</div>
                                </div>
                                <div style={{ color: '#d1d5db', fontSize: '13px' }}>
                                    <div style={{ color: '#9ca3af', fontSize: '11px' }}>Queue Depth</div>
                                    <div>{queueDepth}</div>
                                </div>
                                <div style={{ color: '#d1d5db', fontSize: '13px' }}>
                                    <div style={{ color: '#9ca3af', fontSize: '11px' }}>Pending Commands</div>
                                    <div>{pendingCommands}</div>
                                </div>
                                <div style={{ color: '#d1d5db', fontSize: '13px' }}>
                                    <div style={{ color: '#9ca3af', fontSize: '11px' }}>WS Connections</div>
                                    <div>{wsConnectionCount}</div>
                                </div>
                                <div style={{ color: '#d1d5db', fontSize: '13px' }}>
                                    <div style={{ color: '#9ca3af', fontSize: '11px' }}>Active Pattern</div>
                                    <div>{activePatternName || 'None'}</div>
                                </div>
                            </div>
                            <div style={{ color: '#9ca3af', fontSize: '12px', marginBottom: '12px' }}>
                                {registrySummary}
                            </div>
                            <div style={{
                                display: 'grid',
                                gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
                                gap: '12px',
                                marginBottom: '12px'
                            }}>
                                <div style={{ color: '#d1d5db', fontSize: '13px' }}>
                                    <div style={{ color: '#9ca3af', fontSize: '11px' }}>Logical LED-Wiz Addresses</div>
                                    <div>{logicalDeviceCount}</div>
                                </div>
                                <div style={{ color: '#d1d5db', fontSize: '13px' }}>
                                    <div style={{ color: '#9ca3af', fontSize: '11px' }}>Channels per Address</div>
                                    <div>{channelsPerLogicalDevice ?? 'Unknown'}</div>
                                </div>
                                <div style={{ color: '#d1d5db', fontSize: '13px' }}>
                                    <div style={{ color: '#9ca3af', fontSize: '11px' }}>Logical Channel Capacity</div>
                                    <div>{logicalChannelCapacity || 'Unknown'}</div>
                                </div>
                                <div style={{ color: '#d1d5db', fontSize: '13px' }}>
                                    <div style={{ color: '#9ca3af', fontSize: '11px' }}>Physical Board Count</div>
                                    <div>{physicalBoardLabel}</div>
                                    <div style={{ color: '#6b7280', fontSize: '11px' }}>Source: {physicalBoardSource}</div>
                                </div>
                                <div style={{ color: '#d1d5db', fontSize: '13px' }}>
                                    <div style={{ color: '#9ca3af', fontSize: '11px' }}>Shim Pipe</div>
                                    <div>{shimStatus}</div>
                                    <div style={{ color: '#6b7280', fontSize: '11px' }}>Available: {boolLabel(shimAvailable)}</div>
                                </div>
                                <div style={{ color: '#d1d5db', fontSize: '13px' }}>
                                    <div style={{ color: '#9ca3af', fontSize: '11px' }}>LEDBlinky.exe</div>
                                    <div>{boolLabel(commercialBlinky.available)}, {commercialBlinky.is_running ? 'running' : 'not running'}</div>
                                </div>
                            </div>
                            {engineDiagnostics.last_error && (
                                <div style={{ color: '#f87171', fontSize: '12px', marginBottom: '12px' }}>
                                    Last error: {engineDiagnostics.last_error}
                                </div>
                            )}
                            <div>
                                <div style={{ color: '#9ca3af', fontSize: '12px', marginBottom: '6px' }}>Engine Log</div>
                                <div style={{
                                    background: '#000000',
                                    border: '1px solid #1f2937',
                                    borderRadius: '6px',
                                    padding: '10px',
                                    fontFamily: 'monospace',
                                    fontSize: '11px',
                                    maxHeight: '140px',
                                    overflowY: 'auto'
                                }}>
                                    {engineEvents.length > 0 ? engineEvents.map((entry, index) => (
                                        <div key={index} style={{ color: '#d1d5db', marginBottom: '4px' }}>
                                            [{formatTimestampValue(entry.timestamp)}] {entry.action}
                                            {entry.pattern && ` ${entry.pattern}`}
                                            {entry.message && ` - ${entry.message}`}
                                        </div>
                                    )) : (
                                        <div style={{ color: '#6b7280' }}>Engine activity will appear here.</div>
                                    )}
                                </div>
                            </div>
                        </>
                    ) : (
                        <div style={{ color: '#6b7280', fontSize: '12px' }}>Diagnostics will appear once the backend runtime reports its status.</div>
                    )}
                </div>

                {/* ─── Detected LED Devices ─── */}
                <div style={{
                    padding: '16px',
                    borderRadius: '8px',
                    border: '1px solid #1f2937',
                    background: '#050505',
                    marginBottom: '20px'
                }}>
                    <div style={{ fontSize: '16px', fontWeight: '700', color: '#9333ea', marginBottom: '12px' }}>
                        Logical LED-Wiz Addresses
                    </div>
                    <div style={{ color: '#9ca3af', fontSize: '12px', marginBottom: '12px' }}>
                        These entries are logical LED-Wiz unit addresses exposed by the shim, not a physical board count.
                    </div>
                    {connectedDevices.length > 0 ? (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                            {connectedDevices.map((device, index) => (
                                <div key={device.device_id || `active-device-${index}`} style={{
                                    border: '1px solid #1f2937',
                                    borderRadius: '6px',
                                    padding: '10px',
                                    background: '#000000'
                                }}>
                                    <div style={{ color: '#d1d5db', fontSize: '13px', marginBottom: '4px' }}>{device.device_id}</div>
                                    <div style={{ color: '#9ca3af', fontSize: '11px', display: 'flex', gap: '12px', flexWrap: 'wrap' }}>
                                        <span>Channels per address: {device.channels}</span>
                                        {device.logical_unit_id && <span>Logical unit: {device.logical_unit_id}</span>}
                                        {device.vendor_id && device.product_id && <span>VID: {device.vendor_id} PID: {device.product_id}</span>}
                                        {device.serial && <span>Serial: {device.serial}</span>}
                                        {device.product && <span>{device.product}</span>}
                                    </div>
                                </div>
                            ))}
                        </div>
                    ) : (
                        <div style={{ color: '#6b7280', fontSize: '12px' }}>
                            {simulationMode
                                ? 'Simulation mode - no LED hardware detected.'
                                : 'No logical LED-Wiz addresses reported yet.'}
                        </div>
                    )}
                </div>

                {/* ─── Channel Test ─── */}
                <div style={{
                    padding: '16px',
                    borderRadius: '8px',
                    border: '1px solid #1f2937',
                    background: '#050505',
                    marginBottom: '20px'
                }}>
                    <div style={{ fontSize: '16px', fontWeight: '700', color: '#9333ea', marginBottom: '12px' }}>
                        Channel Test
                    </div>
                    <div style={{ color: '#9ca3af', fontSize: '12px', marginBottom: '12px' }}>
                        Flash a single channel on the selected logical LED-Wiz address to verify the runtime.
                    </div>
                    {registryDevices.length > 0 ? (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                            <div>
                                <label style={{ display: 'block', color: '#d1d5db', fontSize: '13px', marginBottom: '4px' }}>Device</label>
                                <select
                                    value={channelTestDevice}
                                    onChange={(event) => setChannelTestDevice(event.target.value)}
                                    style={{
                                        width: '100%',
                                        padding: '10px',
                                        borderRadius: '6px',
                                        border: '1px solid #7c3aed',
                                        background: '#000000',
                                        color: '#d1d5db',
                                        fontSize: '13px'
                                    }}
                                >
                                    {registryDevices.map((device, index) => (
                                        <option key={device.device_id || `device-${index}`} value={device.device_id}>
                                            {device.device_id} {device.simulation ? '(simulation)' : ''}
                                        </option>
                                    ))}
                                </select>
                            </div>
                            <div>
                                <label style={{ display: 'block', color: '#d1d5db', fontSize: '13px', marginBottom: '4px' }}>Channel (0-31)</label>
                                <input
                                    type="number"
                                    min="0"
                                    max="31"
                                    value={channelTestChannel}
                                    onChange={(event) => setChannelTestChannel(event.target.value)}
                                    style={{
                                        width: '100%',
                                        padding: '10px',
                                        borderRadius: '6px',
                                        border: '1px solid #7c3aed',
                                        background: '#000000',
                                        color: '#d1d5db',
                                        fontSize: '13px'
                                    }}
                                />
                            </div>
                            <button
                                onClick={handleChannelTest}
                                disabled={isTestingChannel}
                                style={{
                                    padding: '10px 14px',
                                    borderRadius: '6px',
                                    border: '1px solid #7c3aed',
                                    background: isTestingChannel ? '#4c1d95' : '#9333ea',
                                    color: '#ffffff',
                                    fontSize: '13px',
                                    fontWeight: '600',
                                    cursor: isTestingChannel ? 'not-allowed' : 'pointer',
                                    opacity: isTestingChannel ? 0.7 : 1
                                }}
                            >
                                {isTestingChannel ? 'Testing...' : 'Test Channel'}
                            </button>
                            {channelTestResult && (
                                <div style={{
                                    marginTop: '4px',
                                    fontSize: '12px',
                                    color: channelTestResult.status === 'error' ? '#f87171' : '#10b981'
                                }}>
                                    {channelTestResult.status === 'error'
                                        ? channelTestResult.message
                                        : `Channel ${channelTestResult.payload?.channel} acknowledged (${channelTestResult.payload?.mode})`}
                                </div>
                            )}
                        </div>
                    ) : (
                        <div style={{ color: '#6b7280', fontSize: '12px' }}>No devices available for channel diagnostics.</div>
                    )}
                </div>

                {/* ─── Hardware Test ─── */}
                <div style={{ marginBottom: '20px' }}>
                    <div style={{
                        fontSize: '16px',
                        fontWeight: '700',
                        color: '#9333ea',
                        marginBottom: '16px',
                        display: 'flex',
                        alignItems: 'center',
                        gap: '10px'
                    }}>
                        <span>🔥</span>
                        <span>Safe Hardware Test</span>
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: '10px' }}>
                        <button onClick={() => triggerHardwareTest({ durationMs: 1000 })} style={{ padding: '12px', background: '#000000', border: '1px solid #7c3aed', color: '#d1d5db', borderRadius: '8px', cursor: 'pointer', fontSize: '13px', fontWeight: '600' }}>Run Short All-Channel Test</button>
                        <button
                            onClick={runRollCall}
                            disabled={isRunningRollCall}
                            style={{
                                padding: '12px',
                                background: '#000000',
                                border: '1px solid #10b981',
                                color: '#d1d5db',
                                borderRadius: '8px',
                                cursor: isRunningRollCall ? 'not-allowed' : 'pointer',
                                fontSize: '13px',
                                fontWeight: '600',
                                opacity: isRunningRollCall ? 0.65 : 1
                            }}
                        >
                            {isRunningRollCall ? 'Running Roll Call...' : 'Run LED Roll Call'}
                        </button>
                        {rollCallResult && (
                            <div style={{ color: '#10b981', fontSize: '12px' }}>
                                Roll Call pulsed {rollCallResult.channels_tested || 0} output(s) via LEDBlinky.exe.
                            </div>
                        )}
                        <button
                            disabled
                            title="Chase diagnostics will be enabled once the backend LED pattern runner lands."
                            style={{ padding: '12px', background: '#000000', border: '1px solid #7c3aed', color: '#d1d5db', borderRadius: '8px', cursor: 'not-allowed', fontSize: '13px', fontWeight: '600', opacity: 0.5 }}
                        >
                            <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', alignItems: 'center' }}>
                                <span>Chase Pattern</span>
                                <Tag />
                            </div>
                        </button>
                        <button
                            disabled
                            title="Rainbow test requires backend support; coming soon."
                            style={{ padding: '12px', background: '#000000', border: '1px solid #7c3aed', color: '#d1d5db', borderRadius: '8px', cursor: 'not-allowed', fontSize: '13px', fontWeight: '600', opacity: 0.5 }}
                        >
                            <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', alignItems: 'center' }}>
                                <span>Rainbow Test</span>
                                <Tag />
                            </div>
                        </button>
                    </div>
                </div>
            </div>
        </div>
    )
}

export default HardwareTab
