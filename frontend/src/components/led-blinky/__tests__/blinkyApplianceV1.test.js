import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { classifyCommercialInstallState } from '../blinkyHardwareStatus.js'

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf-8')

test('Blinky capability actions are executable by the shared sidebar', () => {
  const sidebar = read('../../../panels/_kit/EngineeringBaySidebar.jsx')
  const panel = read('../LEDBlinkyPanelNew.jsx')

  assert.match(sidebar, /endsWith\('_capability_action'\)/)
  assert.match(panel, /type !== 'blinky_capability_action'/)
  assert.match(panel, /autoExecuteCapabilityAction=\{shouldAutoExecuteBlinkyCapability\}/)
})

test('Blinky cold-load does not write the default brightness to hardware', () => {
  const panel = read('../LEDBlinkyPanelNew.jsx')

  assert.match(panel, /const brightnessInitialized = useRef\(false\)/)
  assert.match(
    panel,
    /if \(!brightnessInitialized\.current\) \{\s*brightnessInitialized\.current = true\s*return undefined\s*\}[\s\S]*setLEDBrightness\(brightness\)/
  )
})

test('Blinky retains only authoritative Trackball colors in the visible projection', () => {
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const editorColors = panel.match(
    /const editorColors = useMemo\(\(\) => \{[\s\S]*?\n  \}, \[[\s\S]*?\n  \]\)/
  )?.[0] || ''

  assert.ok(editorColors)
  assert.match(editorColors, /if \(includeTrackball\) return colors/)
  assert.match(
    editorColors,
    /Object\.entries\(colors\)\.filter\(\(\[controlId\]\) => controlId !== BLINKY_TRACKBALL_CONTROL\.id\)/
  )
  assert.doesNotMatch(editorColors, /BLINKY_TRACKBALL_CONTROL\.defaultColor/)
})

test('LED orientation wizard uses GUI selection without controller input capture', () => {
  const hook = read('../../../hooks/useLEDCalibrationWizard.js')
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const calibrationTab = read('../CalibrationTab.jsx')
  const visualizer = read('../ButtonVisualizer.jsx')
  const preview = read('../ArcadePanelPreview.jsx')

  const combined = `${hook}\n${panel}\n${calibrationTab}\n${visualizer}\n${preview}`
  assert.match(combined, /click (?:its )?matching on-screen control/i)
  assert.match(combined, /intentionally does not capture controller input/i)
  assert.doesNotMatch(combined, /\/api\/local\/controller\/input\/start/)
  assert.doesNotMatch(combined, /\/api\/local\/controller\/input\/latest/)
  assert.match(panel, /\}, \[panel\.loadChannelMappings\]\)/)
  assert.doesNotMatch(hook, /UNCONFIRMED_OUTPUT_AUTO_SKIP_SECONDS|autoSkipSeconds|advancing automatically/)
  assert.match(hook, /CALIBRATION_GUI_GUIDANCE/)
  assert.match(panel, /This output waits for you[\s\S]*use Skip Output explicitly/)
  assert.match(combined, /confirmTrackball/)
  assert.match(combined, /onTrackballClick/)
  assert.match(panel, /RGB repeats red → green → blue/)
  assert.match(combined, /TOP_PANEL_CONTROLS/)
  assert.match(combined, /mouse\.left/)
  assert.match(combined, /mouse\.right/)
  assert.match(combined, /aux\.1/)
  assert.match(combined, /aux\.2/)
  assert.match(combined, /onAuxiliaryControlClick/)
  assert.match(combined, /handleLogicalButtonClick/)
})

test('LED Device Doctor is wired as a user-triggered repair flow', () => {
  const client = read('../../../services/ledBlinkyClient.js')
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const hardwareTab = read('../HardwareTab.jsx')
  const context = read('../blinkyContextAssembler.js')

  assert.match(client, /device-doctor\/status/)
  assert.match(client, /device-doctor\/repair/)
  assert.match(panel, /getLEDDeviceDoctorStatus/)
  assert.match(panel, /repairLEDDeviceDoctor/)
  assert.match(hardwareTab, /LED-Wiz Device Doctor/)
  assert.match(hardwareTab, /Repair LEDBlinky Detection/)
  assert.match(hardwareTab, /repair_available/)
  assert.match(context, /Windows sees LED-Wiz Unit/)
})

test('Blinky appliance actions use mounted local LED routes and one capability schema', () => {
  const prompt = read('../../../../../prompts/blinky.prompt')
  const knowledge = read('../../../../../prompts/blinky_knowledge.md')
  const constitution = read('../../../../../backend/services/blinky_constitution.py')

  const combined = `${prompt}\n${knowledge}\n${constitution}`
  assert.match(combined, /blinky_capability_action/)
  assert.match(combined, /led\.game_profile\.read/)
  assert.match(combined, /led\.roll_call/)
  assert.match(combined, /led\.blinky_export\.status/)
  assert.match(combined, /led\.blinky_export\.sync/)
  assert.match(combined, /led\.device_doctor\.repair/)
  assert.match(combined, /led\.diagnostic_proof\.start/)
  assert.match(combined, /led\.diagnostic_proof\.record/)
  assert.match(combined, /led\.diagnostic_proof\.history/)
  assert.match(combined, /\/api\/local\/led\/appliance-readiness/)
  assert.match(combined, /\/api\/local\/led\/diagnostics\/proof\/pulse/)
  assert.doesNotMatch(combined, /\/api\/led\//)
  assert.doesNotMatch(combined, /"endpoint"\s*:/)
  assert.doesNotMatch(combined, /"type"\s*:\s*"led_config_fix"/)
  assert.doesNotMatch(combined, /Allowed LED action-card endpoints/)
})

test('LED effects use a visible commercial stop backed by the canonical all-off route', () => {
  const client = read('../../../services/ledBlinkyClient.js')
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const router = read('../../../../../backend/routers/led.py')
  const service = read('../../../../../backend/services/blinky_service.py')

  assert.match(client, /stopLEDEffects/)
  assert.match(client, /BLINKY_BASE = '\/api\/local\/blinky'/)
  assert.match(client, /BLINKY_BASE\}\/effects\/stop/)
  assert.doesNotMatch(client, /\/blinky\/animation\/stop/)
  assert.doesNotMatch(client, /\/blinky\/all-off/)
  assert.match(panel, /Stop All Effects/)
  assert.match(panel, /color: panel\.design\.selectedColor/)
  assert.match(panel, /result\?\.warning/)
  assert.match(router, /@router\.post\("\/blinky\/effects\/stop"\)/)
  assert.match(router, /@router\.post\("\/pattern\/clear"\)[\s\S]*stop_effects/)
  assert.match(router, /effect == "solid"[\s\S]*set_mapped_solid_color/)
  assert.match(service, /async def set_mapped_solid_color/)
})

test('the visualizer draws what the boards are really outputting, not just the design', () => {
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const visualizer = read('../ButtonVisualizer.jsx')

  // A solid paint and a stop both change the cabinet, so both report it.
  assert.match(panel, /setLiveOutputColor\(nextColor\)/)
  assert.match(panel, /setLiveOutputColor\(LED_OUTPUT_OFF_COLOR\)/)
  // An effect and a published design are not flat output, so they release it.
  assert.match(panel, /setLiveOutputColor\(null\)/)
  assert.match(panel, /liveOutputColor=\{liveOutputColor\}/)

  // Live output outranks the design everywhere except the draft surfaces,
  // which are showing intent rather than the cabinet.
  assert.match(visualizer, /showsLiveOutput/)
  assert.match(visualizer, /mode !== 'design'[\s\S]{0,80}mode !== 'preview-design'/)
  assert.match(
    visualizer,
    /getBlinkyDesignControlIds\(\s*playerCount,\s*\{ includeTrackball: trackballColorEligible \}\s*\)[\s\S]{0,80}\.map\(id => \[id, liveOutputColor\]\)/
  )
})

test('Stop All Effects stays reachable and clears every mapped board', () => {
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const styles = read('../LEDBlinkyPanel.css')
  const router = read('../../../../../backend/routers/led.py')
  const service = read('../../../../../backend/services/blinky_service.py')

  // The button is a sibling of the controls fieldset, so neither a disabled
  // fieldset nor the design-mode gate can take the way back to zero away.
  assert.match(panel, /<\/fieldset>[\s\S]{0,600}led-panel__preset-btn--stop/)
  assert.match(styles, /\.led-panel__controls-row/)
  assert.match(styles, /\.led-panel__preset-btn--stop/)

  // All-off names the same boards a paint does.
  assert.match(service, /LW,\{board\},\{port\},0/)
  assert.match(router, /def _controller_ids_from_channels/)
  assert.match(router, /stop_effects\(\s*_mapped_controller_ids\(request\)\s*\)/)
})

test('Blinky solid color controls send live mapped output instead of brush-only edits', () => {
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const styles = read('../LEDBlinkyPanel.css')
  const designMode = read('../../../hooks/useDesignMode.js')

  assert.match(panel, /const \[isApplyingSolidColor, setIsApplyingSolidColor\] = useState\(false\)/)
  assert.match(panel, /HARDWARE_SOLID_COLOR_OPTIONS/)
  assert.match(panel, /hex: '#FF0000'/)
  assert.match(panel, /'#ef4444': '#FF0000'/)
  assert.match(panel, /normalizeHardwareSolidColor/)
  assert.match(panel, /const applySolidColor = useCallback/)
  assert.match(panel, /effect: 'solid'/)
  assert.match(panel, /setTestEffect\('solid'\)/)
  assert.match(panel, /Solid color is still using the old animation route/)
  assert.match(panel, /led-panel__solid-swatches/)
  assert.match(panel, /disabled=\{isRunningEffect \|\| isApplyingSolidColor\}/)
  assert.match(panel, /onColorSelect=\{handlePaletteColorSelect\}/)
  assert.match(panel, /if \(panel\.mode === 'design'\)[\s\S]*setSelectedColor\(normalizeHardwareSolidColor\(color\)\)[\s\S]*return[\s\S]*if \(testEffect === 'solid'\)/)
  assert.match(panel, /\}, \[applySolidColor, panel\.design, panel\.mode, testEffect\]\)/)
  assert.match(designMode, /id: 'red', hex: '#FF0000'/)
  assert.match(designMode, /id: 'blue', hex: '#0000FF'/)
  assert.match(designMode, /id: 'off', hex: '#000000'/)
  assert.match(styles, /\.led-panel__solid-colors/)
  assert.match(styles, /\.led-panel__solid-swatch--active/)
})

test('Blinky designer tries visually before promoting a hardware-free persona draft', () => {
  const sidebar = read('../../../panels/_kit/EngineeringBaySidebar.jsx')
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const palette = read('../ColorPalette.jsx')
  const context = read('../blinkyContextAssembler.js')
  const client = read('../../../services/ledBlinkyClient.js')
  const router = read('../../../../../backend/routers/led.py')
  const constitution = read('../../../../../backend/services/blinky_constitution.py')

  assert.match(panel, /captureBlinkyDesignDraft/)
  assert.match(panel, /assembleBlinkyDesignContext/)
  assert.match(panel, /const handleTryDesign = useCallback/)
  assert.match(panel, /const handleBackToEditing = useCallback/)
  assert.match(panel, /const handleUseWithBlinky = useCallback/)
  assert.match(panel, /onTryDesign=\{handleTryDesign\}/)
  assert.match(panel, /onBackToEditing=\{handleBackToEditing\}/)
  assert.match(panel, /onUseWithBlinky=\{handleUseWithBlinky\}/)
  assert.match(panel, /capabilityId === 'led\.design\.commercial\.publish'/)
  assert.match(panel, /previewBlinkyDesignPublication/)
  assert.match(panel, /applyBlinkyDesignPublication/)
  assert.match(panel, /savedDesignProposal: serverSavedDesignProposal/)
  assert.doesNotMatch(panel, /capabilityId === 'led\.design\.preference\.apply'/)
  assert.doesNotMatch(panel, /saveBlinkyDesignPreference/)
  assert.doesNotMatch(panel, /loadBlinkyDesignPreferences/)
  assert.doesNotMatch(panel, /getActiveDesignPreference/)
  assert.doesNotMatch(panel, /const \[savedDesignProposal/)
  assert.doesNotMatch(panel, /Blinky-local design preferences/)
  const persistentCapabilities = sidebar.match(
    /const BLINKY_PERSISTENT_PREVIEW_CAPABILITIES = new Set\(\[([\s\S]*?)\]\);/
  )?.[1] || ''
  assert.doesNotMatch(persistentCapabilities, /led\.design\.preference\.apply/)
  assert.match(sidebar, /BLINKY_RETIRED_PREVIEW_CAPABILITIES\.has\(requestedCapabilityId\)/)
  assert.match(sidebar, /saveActivePreview\(persona\.id, userId, null\)/)
  assert.match(palette, /Use with Blinky…/)
  assert.match(palette, /draftReady/)
  assert.match(palette, /Try this design/)
  assert.match(palette, /DESIGN PREVIEW/)
  assert.match(palette, /Back to editing/)
  assert.doesNotMatch(palette, /Remember Game/)
  assert.match(context, /designDraft/)
  assert.match(constitution, /led\.design\.preference\.apply/)

  // Keep the older chat/API contract available without exposing a competing GUI.
  assert.match(panel, /runtimeStateToGame/)
  assert.match(panel, /buildGameDesignProfileName/)
  assert.match(panel, /rememberCurrentDesignForGame/)
  assert.match(panel, /rememberLEDDesignForGame/)
  assert.match(panel, /getRuntimeState/)
  assert.match(panel, /capabilityId === 'led\.design\.remember_game'/)
  assert.match(client, /\/api\/local\/runtime\/state/)
  assert.match(client, /\$\{BASE\}\/design\/remember-game/)
  assert.match(router, /class LEDDesignRememberGamePayload/)
  assert.match(router, /@router\.post\("\/design\/remember-game"\)/)
  assert.match(router, /remember_game_design_binding/)
  assert.match(constitution, /led\.design\.remember_game/)
})

test('LED client exposes appliance readiness, export sync, and confirmed voice headers', () => {
  const client = read('../../../services/ledBlinkyClient.js')

  assert.match(client, /getLEDApplianceReadiness/)
  assert.match(client, /appliance-readiness/)
  assert.match(client, /getLEDBlinkyExportStatus/)
  assert.match(client, /BLINKY_BASE = '\/api\/local\/blinky'/)
  assert.match(client, /BLINKY_BASE\}\/translator-status/)
  assert.match(client, /syncLEDBlinkyExport/)
  assert.match(client, /BLINKY_BASE\}\/translate/)
  assert.match(client, /x-aa-voice-confirmed/)
  assert.match(client, /pulseLEDDiagnosticProof/)
  assert.match(client, /recordLEDDiagnosticProofResult/)
  assert.match(client, /getLEDDiagnosticProofHistory/)
  assert.match(client, /diagnostics\/proof\/pulse/)
  assert.match(client, /diagnostics\/proof\/result/)
  assert.match(client, /diagnostics\/proof\/history/)
})

test('LED panel dispatcher handles easy-win appliance capabilities', () => {
  const panel = read('../LEDBlinkyPanelNew.jsx')

  assert.match(panel, /led\.appliance_readiness/)
  assert.match(panel, /led\.game_profile\.read/)
  assert.match(panel, /led\.roll_call/)
  assert.match(panel, /led\.blinky_export\.status/)
  assert.match(panel, /led\.blinky_export\.sync/)
  assert.match(panel, /led\.device_doctor\.repair/)
  assert.match(panel, /led\.diagnostic_proof\.start/)
  assert.match(panel, /led\.diagnostic_proof\.record/)
  assert.match(panel, /led\.diagnostic_proof\.history/)
  assert.match(panel, /pendingAction/)
  assert.match(panel, /voiceConfirmed/)
  assert.match(panel, /mode === 'voice' && !voiceConfirmed/)
})

test('Blinky panel separates software readiness from physical LED proof', () => {
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const hardwareTab = read('../HardwareTab.jsx')
  const context = read('../blinkyContextAssembler.js')
  const hardwareStatus = read('../blinkyHardwareStatus.js')
  const connectionHook = read('../../../hooks/useLEDConnection.js')

  const combined = `${panel}\n${hardwareTab}\n${context}\n${hardwareStatus}\n${connectionHook}`
  assert.match(combined, /LED-Wiz Detected/)
  assert.match(combined, /commercialPhysicalReady/)
  assert.match(combined, /commercial_ledblinky_ready/)
  assert.match(combined, /LEDBlinky Live/)
  assert.match(combined, /LEDBlinky Ready/)
  assert.match(hardwareStatus, /commercialRunning[\s\S]*LEDBlinky Live[\s\S]*LEDBlinky Ready/)
  assert.match(panel, /alternate_installations/)
  assert.match(panel, /alternate_installs/)
  assert.match(panel, /install_warnings/)
  assert.match(panel, /install_warning/)
  assert.match(panel, /foreign_process_running/)
  assert.match(panel, /install_discovery\?\.foreign_running/)
  assert.match(panel, /Warning: \$\{alternateInstallWarning\}/)
  assert.match(combined, /physical output proof remains pending downstairs/i)
  assert.match(combined, /Software Readiness \/ Physical Proof/)
  assert.match(combined, /physicalValidationStatus/)
  assert.match(combined, /software_ready_physical_pending/)
  assert.doesNotMatch(combined, /No physical LED controller is attached\. Preview and tests stay honest but virtual\./)
})

test('a canonical and foreign LEDBlinky process is blocked instead of shown Live', () => {
  assert.deepEqual(
    classifyCommercialInstallState({
      commercialReady: true,
      commercialRunning: true,
      gameLightingActive: true,
      foreignProcessRunning: true,
    }),
    {
      kind: 'conflict',
      label: 'LEDBlinky Install Conflict',
      color: '#ef4444',
    },
  )

  assert.equal(
    classifyCommercialInstallState({
      commercialReady: true,
      commercialRunning: true,
      foreignProcessRunning: false,
    })?.label,
    'LEDBlinky Live',
  )
})

test('Blinky diagnostic proof mode records spoken visual evidence without GUI changes', () => {
  const sidebar = read('../../../panels/_kit/EngineeringBaySidebar.jsx')
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const context = read('../blinkyContextAssembler.js')
  const prompt = read('../../../../../prompts/blinky.prompt')
  const knowledge = read('../../../../../prompts/blinky_knowledge.md')

  const combined = `${sidebar}\n${panel}\n${context}\n${prompt}\n${knowledge}`
  assert.match(sidebar, /BLINKY_PROOF_RESULT_PHRASES/)
  assert.match(sidebar, /resolveBlinkyProofObservedResult/)
  assert.match(sidebar, /led\.diagnostic_proof\.record/)
  assert.match(sidebar, /observedResult/)
  assert.match(sidebar, /spokenPhrase/)
  assert.match(context, /diagnostics\/proof\/history\?limit=8/)
  assert.match(prompt, /operator visually confirmed/)
  assert.match(knowledge, /does not edit mappings, profiles, or LEDBlinky configuration/)
  assert.doesNotMatch(combined, /\bcamera\b/i)
  assert.doesNotMatch(combined, /current[-_ ]sense/i)
})

test('Blinky voice confirmation is phrase-based and does not add keyboard shortcuts', () => {
  const sidebar = read('../../../panels/_kit/EngineeringBaySidebar.jsx')
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const client = read('../../../services/ledBlinkyClient.js')
  const context = read('../blinkyContextAssembler.js')
  const prompt = read('../../../../../prompts/blinky.prompt')

  const combined = `${sidebar}\n${panel}\n${client}\n${context}\n${prompt}`
  assert.match(sidebar, /BLINKY_CONFIRM_PHRASES/)
  assert.match(sidebar, /BLINKY_CANCEL_PHRASES/)
  assert.match(sidebar, /confirmed: true/)
  assert.match(sidebar, /voiceConfirmed: true/)
  assert.match(sidebar, /persona\.id === 'blinky'/)
  assert.doesNotMatch(combined, /addEventListener\(['"]key(?:down|up)/i)
  assert.doesNotMatch(combined, /accessKey\s*=/i)
  assert.doesNotMatch(combined, /\b(?:shortcut|hotkey|accelerator)\b/i)
})

test('Blinky connects calibration, cabinet proof, and native per-game editing', () => {
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const client = read('../../../services/ledBlinkyClient.js')
  const wizard = read('../../../hooks/useLEDCalibrationWizard.js')
  const router = read('../../../../../backend/routers/led.py')

  assert.match(panel, /Per-Game Lighting/)
  assert.match(panel, /launchLEDBlinkyControlsEditor/)
  assert.match(panel, /confirmLEDCalibrationProof/)
  assert.match(panel, /window\.confirm\('Did the intended cabinet LEDs visibly pulse/)
  assert.match(client, /BLINKY_BASE\}\/tools\/controls-editor/)
  assert.match(client, /calibration-proof\/confirm/)
  assert.match(wizard, /LaunchBox LEDBlinky integration failed/)
  assert.match(router, /native-integration\/configure/)
})

test('Blinky keeps cabinet coordination contracts behind the enabled coordination flag', () => {
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const naturalFit = read('../NaturalFitTab.jsx')
  const client = read('../../../services/ledBlinkyClient.js')

  assert.match(panel, /const BLINKY_CABINET_COORDINATION_ENABLED = true/)
  assert.match(
    panel,
    /const BLINKY_COORDINATION_ENABLED = BLINKY_CABINET_COORDINATION_ENABLED/
  )
  assert.match(panel, /Cabinet Coordination/)
  assert.match(panel, /coordinationOpen/)
  assert.match(
    panel,
    /\{BLINKY_COORDINATION_ENABLED && coordinationOpen && \([\s\S]*?<NaturalFitTab[\s\S]*?showToast=\{showToast\}/
  )
  assert.match(
    panel,
    /\{BLINKY_COORDINATION_ENABLED && activeTab === 'natural-fit' && \([\s\S]*?<NaturalFitTab/
  )
  assert.equal((panel.match(/<NaturalFitTab/g) || []).length, 2)
  assert.match(panel, /designerButtons=\{currentButtons\}/)
  assert.match(panel, /resolveTargetGame=\{resolveDesignTargetGame\}/)
  assert.match(client, /\/marry\/start/)
  assert.match(client, /targeted_repair: Boolean\(targetedRepair\)/)
  assert.match(client, /const COORDINATION_BASE = '\/api\/local\/cabinet-coordination'/)
  assert.match(client, /\$\{COORDINATION_BASE\}\/layout\/preview/)
  assert.match(client, /\$\{COORDINATION_BASE\}\/layout\/apply/)
  assert.match(client, /\$\{COORDINATION_BASE\}\/layout\/revert/)
  assert.doesNotMatch(client, /cabinet-bindings\/(?:preview|apply)/)
  assert.match(client, /natural-fit\/apply/)
  assert.match(client, /\$\{BLINKY_BASE\}\/shared-legend\/status/)
  assert.match(client, /\$\{BLINKY_BASE\}\/shared-legend\/preview/)
  assert.match(client, /\$\{BLINKY_BASE\}\/shared-legend\/apply/)
  assert.match(client, /const BLINKY_BASE = '\/api\/local\/blinky'/)
  assert.doesNotMatch(client, /\/api\/local\/led\/blinky\/shared-legend/)
  assert.doesNotMatch(client, /\$\{BASE\}\/blinky\/shared-legend/)
  assert.match(naturalFit, /Controller Chuck remains the input authority/)
  assert.match(naturalFit, /LED Blinky remains the lighting authority/)
  assert.match(naturalFit, /Use Current Designer/)
  assert.match(naturalFit, /Lighting Only/)
  assert.match(naturalFit, /Gameplay \+ Lighting/)
  assert.match(naturalFit, /Preview Owner-Separated Changes/)
  assert.match(naturalFit, /Repair Only Changed Controls/)
  assert.match(naturalFit, /aria-live="polite"/)
  assert.match(naturalFit, /onSpeak/)
  assert.match(naturalFit, /Neo Geo 4\/5\/6\/8/)
  assert.match(naturalFit, /Missile Command 5\/6\/8/)
  assert.match(naturalFit, /Confirm Exact Apply/)
  assert.doesNotMatch(naturalFit, /controls\.json Update|Preview Reconciliation/)
  assert.match(naturalFit, /window\.confirm/)
})

test('Blinky game launch payload does not use LaunchBox id as rom fallback', () => {
  const hook = read('../../../hooks/useBlinkyGameSelection.js')
  const fallbackBlock = hook.match(/const fallbackIdentity =([\s\S]*?)const rom =/)?.[1] || ''

  assert.match(hook, /gameId: cleanText\(game\.gameId \|\| game\.id\)/)
  assert.match(hook, /blinkyBaseUrl\}\/system-start/)
  assert.match(hook, /await ensureFrontendSession\(\)/)
  assert.doesNotMatch(fallbackBlock, /game\.gameId/)
  assert.doesNotMatch(fallbackBlock, /game\.id/)
})

test('opening LaunchBox does not start a Blinky hardware session', () => {
  const hook = read('../../../hooks/useBlinkyGameSelection.js')
  const mountEffect = hook.match(/useEffect\(\(\) => \{([\s\S]*?)\n    \}, \[\]\)/)?.[1] || ''

  assert.doesNotMatch(mountEffect, /ensureFrontendSession/)
  assert.match(hook, /const postBlinkyEvent = useCallback\(async/)
  assert.match(hook, /await ensureFrontendSession\(\)/)
})

test('Blinky consumes Dewey handoff before conversation restore can mount', () => {
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const client = read('../../../services/ledBlinkyClient.js')

  assert.match(client, /\/api\/local\/dewey\/handoff\/\$\{safeTarget\}/)
  assert.match(panel, /getDeweyHandoff\('led-blinky'/)
  assert.match(panel, /Dewey handoff\\nSummary: \$\{summary\}\\nStructured context:/)
  assert.match(panel, /JSON\.stringify\(structuredContext, null, 2\)/)
  assert.match(panel, /handoffResolved \? \(/)
  assert.match(panel, /initialMessages=\{handoffMessages\}/)
  assert.match(panel, /setChatOpen\(true\)/)
})
