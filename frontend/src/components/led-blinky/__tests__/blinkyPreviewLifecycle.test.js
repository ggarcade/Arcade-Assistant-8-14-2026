import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { runInNewContext } from 'node:vm'

const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')

const sidebar = read('../../../panels/_kit/EngineeringBaySidebar.jsx')
const sidebarStyles = read('../../../panels/_kit/EngineeringBaySidebar.css')
const card = read('../../../panels/controller/ExecutionCard.jsx')
const panel = read('../LEDBlinkyPanelNew.jsx')
const panelStyles = read('../LEDBlinkyPanel.css')
const calibrationWizard = read('../../../hooks/useLEDCalibrationWizard.js')
const panelState = read('../../../hooks/useLEDPanelState.js')
const context = read('../blinkyContextAssembler.js')
const visualizer = read('../ButtonVisualizer.jsx')
const client = read('../../../services/ledBlinkyClient.js')
const tts = read('../../../services/ttsClient.js')
const signalSpeakingModeSource = tts.match(
  /function signalSpeakingMode\(enabled\) \{[\s\S]*?\n\}/
)?.[0]

const flushPromises = () => new Promise(resolve => setImmediate(resolve))

function createSpeakingModeHarness(responses) {
  const calls = []
  const context = {
    buildStandardHeaders: () => ({}),
    console: { warn: () => {} },
    fetch: (_url, options) => {
      calls.push(JSON.parse(options.body).enabled)
      const next = responses.shift()
      if (next instanceof Error) return Promise.reject(next)
      return Promise.resolve({
        ok: true,
        json: async () => ({ success: true }),
        status: 200,
      })
    },
    gatewayEndpoint: endpoint => endpoint,
    SPEAKING_LIGHT_ENDPOINT: '/api/cabinet/lighting/speaking',
  }

  runInNewContext(
    `
      let speakingModeRequested = false
      ${signalSpeakingModeSource}
      globalThis.speakingHarness = {
        signal: signalSpeakingMode,
        requested: () => speakingModeRequested,
      }
    `,
    context
  )

  return { calls, ...context.speakingHarness }
}

test('Blinky consumes the structured action contract and no longer parses its prose', () => {
  assert.match(sidebar, /chatResult\?\.action_request/)
  assert.match(sidebar, /chatResult\?\.action_error/)
  assert.match(sidebar, /persona\.id === 'blinky'[\s\S]*cleanText: contractCompatible \? reply : ''/)
  assert.match(sidebar, /normalizeBlinkyActionRequest/)
  assert.match(sidebar, /BLINKY_ACTION_CONTRACT_VERSION = 1/)
  assert.match(sidebar, /action_contract_mismatch/)
})

test('preview cards are pinned, persistent, and survive ordinary messages', () => {
  assert.match(sidebar, /className="eb-preview-dock"/)
  assert.match(sidebarStyles, /\.eb-preview-dock[\s\S]*max-height: 42vh[\s\S]*overflow-y: auto/)
  assert.match(sidebar, /loadActivePreview/)
  assert.match(sidebar, /saveActivePreview/)
  assert.match(sidebar, /needsRefresh: Boolean\(refreshAction\)/)
  assert.match(sidebar, /activePreviewRestoreKeyRef/)
  assert.match(sidebar, /buildConversationKey\(userId, persona\.id\)/)
  assert.match(sidebar, /const livePreview = pendingActionRef\.current\?\.preview[\s\S]*if \(livePreview\)[\s\S]*return/)
  assert.match(sidebar, /const externalPreview = loadActivePreview/)
  assert.match(sidebar, /setPendingAction\(synchronizedPreview\)/)
  assert.match(sidebar, /BLINKY_PERSISTENT_PREVIEW_CAPABILITIES\.has\(restoredCapabilityId\)/)
  assert.match(sidebar, /BLINKY_PERSISTENT_PREVIEW_CAPABILITIES\.has\([\s\S]*externalCapabilityId/)
  assert.match(sidebar, /localPreview[\s\S]*localRequestId !== externalRequestId[\s\S]*return/)
  assert.match(sidebar, /saveActivePreview\(persona\.id, userId, null\)/)
  assert.doesNotMatch(sidebar, /setLoading\(true\);\s*setPendingAction\(null\)/)
})

test('preview lifecycle fails closed and keeps recovery controls usable', () => {
  assert.match(card, /previewing: 'Preparing Preview'/)
  assert.match(card, /ready: 'Preview Ready'/)
  assert.match(card, /blocked: 'Preview Blocked'/)
  assert.match(card, /error: 'Preview Error'/)
  assert.match(card, /expired: 'Preview Expired'/)
  assert.match(card, /previewStatus !== 'ready' \|\| !preview\.previewId/)
  assert.match(card, /REFRESH PREVIEW/)
  assert.match(card, /preview\.recoveryAction/)
  assert.match(card, /onRecovery/)
  assert.match(card, /aria-live=/)
  assert.match(card, /Review details/)
  assert.match(card, /preview\.warnings/)
  assert.match(card, /preview\.diff/)
  assert.match(sidebar, /throw new Error\(message\)/)
  assert.match(sidebar, /readableActionError/)
  assert.match(sidebar, /onPreviewRecovery/)
  assert.match(sidebar, /handlePreviewRecovery/)
})

test('Blinky adapters auto-stage reviewable cards and visibly block arcade bulk schemes', () => {
  assert.match(panel, /buildBlinkyPreviewAction/)
  assert.match(panel, /BLINKY_PREVIEW_TTL_SECONDS = 10 \* 60/)
  assert.match(panel, /requireReadyPreview/)
  assert.match(panel, /isBlockedArcadePlatform/)
  assert.match(panel, /Neo Geo and MAME bulk platform previews are blocked/)
  assert.match(panel, /led\.natural_fit\.collection\.apply/)
  assert.match(panel, /previewNaturalFit\(\{ presetId \}\)/)
  assert.match(panel, /A\/B\/C\/D to buttons 4\/5\/6\/8 with red\/yellow\/green\/blue lighting/)
  assert.match(panel, /Physical verification is still required/)
  assert.match(panel, /message: data\?\.warning \|\| data\?\.message/)
  assert.match(panel, /status = normalizedBlockers\.length > 0 \|\| data\?\.ready === false \? 'blocked' : 'ready'/)
  assert.match(panel, /cabinet_binding_missing/)
  assert.match(panel, /cabinet_binding_not_ready/)
  assert.match(panel, /type: 'open_natural_fit'/)
  assert.match(panel, /label: 'OPEN NATURAL FIT'/)
  assert.match(panel, /setCoordinationOpen\(true\)/)
  assert.match(panel, /Cabinet Coordination/)
  assert.match(panel, /setChatOpen\(false\)/)
  const recoveryHandler = panel.match(/const handleBlinkyPreviewRecovery[\s\S]*?\n  }, \[\]\)/)?.[0] || ''
  assert.doesNotMatch(recoveryHandler, /marry|startCabinet/)
  assert.match(panel, /Unknown logical LED mappings:/)
  assert.match(panel, /Unmapped cabinet controls remain:/)
})

test('Cabinet Coordination is released behind its own flag while advanced tabs stay dark', () => {
  assert.match(panel, /const BLINKY_ADVANCED_TABS_ENABLED = false/)
  assert.match(panel, /const BLINKY_CABINET_COORDINATION_ENABLED = true/)
  assert.match(
    panel,
    /const BLINKY_COORDINATION_ENABLED = BLINKY_CABINET_COORDINATION_ENABLED/
  )
  assert.match(
    panel,
    /\.\.\.\(BLINKY_COORDINATION_ENABLED[\s\S]{0,180}Natural Fit status/
  )
  assert.match(
    panel,
    /\{BLINKY_COORDINATION_ENABLED && \(\s*<div className="led-panel__control-group">[\s\S]{0,500}Cabinet Coordination/
  )
  assert.match(
    panel,
    /\{BLINKY_COORDINATION_ENABLED && coordinationOpen && \([\s\S]{0,220}<NaturalFitTab/
  )

  const naturalFitBranch = panel.slice(
    panel.indexOf("if (capabilityId === 'led.natural_fit.collection.apply')"),
    panel.indexOf("if (capabilityId === 'led.blinky_export.sync')")
  )
  const dispatcherGuard = naturalFitBranch.indexOf('if (!BLINKY_COORDINATION_ENABLED)')
  assert.notEqual(dispatcherGuard, -1)
  assert.ok(dispatcherGuard < naturalFitBranch.indexOf('previewNaturalFit({ presetId })'))
  assert.ok(dispatcherGuard < naturalFitBranch.indexOf('applyNaturalFit('))

  const recoveryHandler = panel.match(/const handleBlinkyPreviewRecovery[\s\S]*?\n  }, \[\]\)/)?.[0] || ''
  const recoveryGuard = recoveryHandler.indexOf('if (!BLINKY_COORDINATION_ENABLED)')
  assert.notEqual(recoveryGuard, -1)
  assert.ok(recoveryGuard < recoveryHandler.indexOf('setCoordinationOpen(true)'))

  const autoExecute = panel.match(/const shouldAutoExecuteBlinkyCapability[\s\S]*?\n  }, \[\]\)/)?.[0] || ''
  assert.match(
    autoExecute,
    /capabilityId === 'led\.natural_fit\.collection\.apply' && !BLINKY_COORDINATION_ENABLED[\s\S]{0,80}return false/
  )

  assert.match(panel, /onClick=\{handleDesignToggle\}/)
  assert.match(panel, /onClick=\{handleVisibleCalibrationAction\}/)
  assert.match(panel, /Replay Voice/)
  assert.match(panel, /<ButtonVisualizer/)
})

test('Blinky applies only the reviewed payload and explicit server preview token', () => {
  assert.match(sidebar, /delete payload\.previewId/)
  assert.match(sidebar, /delete payload\.preview_id/)
  assert.match(sidebar, /action: 'preview'/)
  assert.match(panel, /preview_id: payload\?\.previewId \|\| payload\?\.preview_id/)
  assert.match(panel, /dry_run: false/)
  assert.match(panel, /previewRequired: true/)
  assert.match(client, /x-aa-preview-required/)
  assert.match(panel, /rememberRequest: request/)
  assert.match(panel, /requestOverride: payload\?\.rememberRequest/)
  assert.match(panel, /data\?\.success === false/)
  assert.match(sidebar, /status: 'applying'/)
  assert.match(sidebar, /Apply failed:/)
  assert.match(sidebar, /capabilityId: 'led\.preview\.unavailable'/)
  assert.match(sidebar, /Preview failed:/)
  assert.match(sidebar, /Cancelled preview:/)
  assert.match(sidebar, /allowTypedPreviewCancel = false/)
  assert.match(
    sidebar,
    /allowTypedPreviewCancel[\s\S]{0,180}turnMode === 'chat'[\s\S]{0,180}Boolean\(pendingAction\.preview\)[\s\S]{0,180}BLINKY_CANCEL_PHRASES/
  )
  assert.match(panel, /allowTypedPreviewCancel/)
})

test('commercial painted-design proposals own the persistent gate and main ButtonVisualizer', () => {
  const persistentCapabilities = sidebar.match(
    /const BLINKY_PERSISTENT_PREVIEW_CAPABILITIES = new Set\(\[([\s\S]*?)\]\);/
  )?.[1] || ''

  assert.doesNotMatch(sidebar, /'led\.layout\.preference\.apply'/)
  assert.match(sidebar, /'led\.design\.preference\.apply'/)
  assert.doesNotMatch(persistentCapabilities, /led\.design\.preference\.apply/)
  assert.match(persistentCapabilities, /led\.design\.commercial\.publish/)
  assert.match(sidebar, /BLINKY_RETIRED_PREVIEW_CAPABILITIES/)
  assert.match(sidebar, /Browser-local design saving is retired/)
  assert.doesNotMatch(panel, /capabilityId === 'led\.layout\.preference\.apply'/)
  assert.doesNotMatch(panel, /capabilityId === 'led\.design\.preference\.apply'/)
  assert.match(panel, /capabilityId === 'led\.design\.commercial\.publish'/)
  assert.match(panel, /operation !== 'publish_design_commercial'/)
  assert.doesNotMatch(panel, /operation !== 'save_design_preference'/)
  assert.match(panel, /onProposedFixFocus=\{handleBlinkyProposalFocus\}/)
  assert.match(panel, /buildBlinkyRenderState/)
  assert.match(panel, /buildBlinkyVisualizerState/)
  assert.doesNotMatch(panel, /getActiveLayoutPreference\(loadBlinkyLayoutPreferences\(\)\)/)
  assert.match(panel, /getBlinkyDesignPreferences/)
  assert.match(panel, /serverSavedDesignProposal/)
  assert.doesNotMatch(panel, /saveBlinkyLayoutPreference\(proposal\)/)
  assert.match(panel, /previewBlinkyDesignPublication/)
  assert.match(panel, /applyBlinkyDesignPublication/)
  assert.match(panel, /result\?\.next_action/)
  assert.match(panel, /result\?\.status === 'applied_degraded' \? 'warning' : 'success'/)
  assert.match(panel, /mode=\{renderState\.mode\}/)
  assert.doesNotMatch(panel, /layoutProposal=/)
  assert.match(panel, /designProposal=\{renderState\.designProposal\}/)
  assert.equal((panel.match(/designProposal=\{/g) || []).length, 1)
  assert.doesNotMatch(panel, /<ArcadePanelPreview[\s\S]{0,500}layoutProposal=/)
  assert.match(visualizer, /PROPOSED \\u2014 NOT SAVED/)
  assert.match(visualizer, /'saved-design'/)
  assert.match(visualizer, /data-control-id=\{controlId\}/)
  assert.match(visualizer, /data-design-state=/)
  assert.match(visualizer, /ariaLabel: `Player \$\{player\} \$\{physicalLabel\}`/)
})

test('commercial colors and effects use reviewed publication without a second visual surface', () => {
  assert.match(client, /BLINKY_BASE\}\/effects\/catalog/)
  assert.match(client, /BLINKY_BASE\}\/design\/preferences/)
  assert.match(client, /BLINKY_BASE\}\/design\/publication\/preview/)
  assert.match(client, /BLINKY_BASE\}\/design\/publication\/apply/)
  assert.match(panel, /effectAssignments: compatibleDesignEffectAssignments/)
  assert.match(panel, /reconcileDesignEffectAssignments\(current, nextPlayerCount, \{ includeTrackball \}\)/)
  assert.match(panel, /onApplyEffect=\{handleApplyDesignEffect\}/)
  assert.match(panel, /preview_token: data\.preview_token/)
  assert.match(panel, /confirmation_token: data\.confirmation_token/)
  assert.match(panel, /idempotency_key: createBlinkyIdempotencyKey\(\)/)
  assert.match(panel, /suppressAssistantSpeech: true/)
  assert.match(visualizer, /designEffect: designEffects\?\.\[controlId\]/)
  assert.match(visualizer, /button-visualizer__effect-summary/)
  assert.match(visualizer, /DESIGN_EFFECT_TARGET_LABELS/)
  assert.match(panelStyles, /led-btn--effect-knight_rider/)
  assert.equal((panel.match(/<ButtonVisualizer/g) || []).length, 1)
})

test('the original Design workspace captures locally, stays responsive, and has no competing profile GUI', () => {
  assert.match(panel, /const handleTryDesign = useCallback/)
  assert.match(panel, /const handleBackToEditing = useCallback/)
  assert.match(panel, /const handleUseWithBlinky = useCallback/)
  assert.match(panel, /previewDesignDraft/)
  assert.match(panel, /captureBlinkyDesignDraft\(\{[\s\S]*colors: editorColors,[\s\S]*playerCount/)
  assert.match(panel, /onTryDesign=\{handleTryDesign\}/)
  assert.match(panel, /onBackToEditing=\{handleBackToEditing\}/)
  assert.match(panel, /onUseWithBlinky=\{handleUseWithBlinky\}/)
  assert.match(panel, /contextNotice=\{designDraftReady/)
  assert.match(panel, /focusComposerSignal=\{designDraftReady/)
  assert.match(panel, /preferFreshContext=\{usesDesignContext\}/)
  assert.match(sidebar, /preferFreshContext = false/)
  assert.match(
    sidebar,
    /let extraContext = preferFreshContext \? null : \(diag\.context \?\? null\)/
  )
  assert.match(sidebar, /diagnosisContextAssemblerRef\.current = contextAssembler/)
  assert.match(sidebar, /contextAssembler: diagnosisContextAssembler/)
  assert.match(sidebar, /if \(!preferFreshContext \|\| !diag\.diagMode\) return/)
  assert.doesNotMatch(panel, /Profile Preview & Apply/)
  assert.doesNotMatch(panel, /Apply and Save/)

  const captureHandler = panel.match(
    /const handleTryDesign = useCallback\(\(\) => \{[\s\S]*?\n  \}, \[[^\]]+\]\)/
  )?.[0] || ''
  assert.doesNotMatch(captureHandler, /fetch|runLED|testLED|speak|controller|USB/i)

  const useHandler = panel.match(
    /const handleUseWithBlinky = useCallback\(\(\) => \{[\s\S]*?\n  \}, \[[^\]]+\]\)/
  )?.[0] || ''
  assert.match(useHandler, /previewDesignDraft/)
  assert.doesNotMatch(useHandler, /captureBlinkyDesignDraft/)

  const designContext = context.match(
    /export function assembleBlinkyDesignContext[\s\S]*?\n\}\n\nexport async function assembleBlinkyContext/
  )?.[0] || ''
  assert.doesNotMatch(designContext, /safeFetch\(/)

  assert.match(panel, /<ButtonVisualizer[\s\S]*?<fieldset[\s\S]*?<ColorPalette/)
  assert.match(
    panel,
    /<fieldset[\s\S]{0,150}className="led-panel__controls"[\s\S]{0,180}disabled=\{renderState\.mode === 'proposed-design'\}/
  )
  assert.match(panel, /aria-label="Player layout"/)
  assert.match(panel, /compact=\{\['design', 'preview-design', 'proposed-design', 'saved-design'\]\.includes\(renderState\.mode\)\}/)
  assert.doesNotMatch(panel, /led-panel__design-workspace|led-panel__design-sidecar/)
  assert.match(panelStyles, /\.led-panel__design-tools/)
  assert.doesNotMatch(panelStyles, /\.led-panel__design-workspace|\.led-panel__design-sidecar/)
  assert.match(panelStyles, /@media \(max-height: 800px\)/)
  assert.doesNotMatch(panelStyles, /\.led-panel__tab-content--advanced,[\s\S]*display: none !important/)
  assert.match(panel, /const BLINKY_ADVANCED_TABS_ENABLED = false/)
  assert.match(panel, /const BLINKY_HARDWARE_VALIDATION_ENABLED = false/)
  assert.doesNotMatch(panel, /import ArcadePanelPreview|from '\.\/GameProfilesTab'|from '\.\/RealtimeControlTab'/)
  assert.match(panel, /\{panel\.mode !== 'design' && \([\s\S]*handleVisibleCalibrationAction/)
  assert.match(panel, /if \(saved\) setPlayerCount\(saved\.draft\.player_count\)/)
  assert.match(panel, /replaceCustomColors\(savedColors, null, \{ silent: true \}\)/)
  assert.match(visualizer, /const isClickable = mode === 'calibration' \|\| mode === 'design'/)
  assert.match(context, /visualizerState/)
  assert.match(context, /designDraft: snapshot\.designDraft \|\| null/)
  assert.doesNotMatch(context, /designDraft: visibleDraft/)
  assert.match(panel, /designDraft: designDraftReady \? capturedDesignDraft : null/)
})

test('frozen preview locks Layout but leaves Exit Design to the cabinet Try gate', () => {
  const controlsFieldsetTag = panel.match(
    /<fieldset\s+className="led-panel__controls"[\s\S]*?>/
  )?.[0] || ''
  const playerLayoutSelect = panel.match(
    /<select\s+className="led-panel__select"\s+aria-label="Player layout"[\s\S]*?<\/select>/
  )?.[0] || ''
  const designControl = panel.match(
    /<div className="led-panel__control-group">\s*<button[\s\S]*?onClick=\{handleDesignToggle\}[\s\S]*?<\/button>\s*<\/div>/
  )?.[0] || ''

  assert.match(
    controlsFieldsetTag,
    /disabled=\{renderState\.mode === 'proposed-design'\}/
  )
  assert.doesNotMatch(controlsFieldsetTag, /preview-design/)
  assert.match(
    playerLayoutSelect,
    /disabled=\{renderState\.mode === 'preview-design'\}/
  )
  assert.match(designControl, /disabled=\{cabinetTryLocksDesign\}/)
  assert.doesNotMatch(designControl, /preview-design|proposed-design/)
  assert.match(designControl, /Exit Design/)
})

test('screen layout is view-only outside Design while frozen and authoring layouts keep their contracts', () => {
  const layoutHandler = panel.match(
    /const handlePlayerLayoutChange = useCallback\(\(event\) => \{[\s\S]*?\n  \}, \[[^\]]+\]\)/
  )?.[0] || ''
  const viewOnlyBranch = layoutHandler.match(
    /if \(!layoutEditsAuthoring\) \{[\s\S]*?\n    \}/
  )?.[0] || ''

  assert.match(panel, /const \[screenPlayerCount, setScreenPlayerCount\] = useState\(2\)/)
  assert.match(panel, /const screenPlayerCountWasChosenRef = useRef\(false\)/)
  assert.match(
    panel,
    /const layoutIsFrozen = \['preview-design', 'proposed-design'\]\.includes\(renderState\.mode\)/
  )
  assert.match(
    panel,
    /const visiblePlayerCount = layoutIsFrozen[\s\S]*?renderState\.designDraft\?\.player_count[\s\S]*?screenPlayerCount/
  )
  assert.match(layoutHandler, /if \(layoutIsFrozen\) return/)
  assert.match(viewOnlyBranch, /screenPlayerCountWasChosenRef\.current = true/)
  assert.match(viewOnlyBranch, /setScreenPlayerCount\(nextPlayerCount\)/)
  assert.match(viewOnlyBranch, /return/)
  assert.doesNotMatch(
    viewOnlyBranch,
    /reconcileDesignEffectAssignments|setCapturedDesignDraft|setPreviewDesignDraft|setPlayerCount|fetch|LED|PhysicalTry/
  )
  assert.match(layoutHandler, /reconcileDesignEffectAssignments/)
  assert.match(layoutHandler, /setCapturedDesignDraft\(null\)/)
  assert.match(layoutHandler, /setPreviewDesignDraft\(null\)/)
  assert.match(layoutHandler, /setPlayerCount\(nextPlayerCount\)/)

  assert.match(panel, /Screen layout \(view only\):/)
  assert.match(panel, /value=\{visiblePlayerCount\}/)
  assert.match(
    panel,
    /<ButtonVisualizer[\s\S]*?playerCount=\{playerCount\}[\s\S]*?layoutPlayerCount=\{visiblePlayerCount\}/
  )
  assert.match(
    panel,
    /if \(saved && !screenPlayerCountWasChosenRef\.current\) \{[\s\S]*?setScreenPlayerCount\(saved\.draft\.player_count\)/
  )

  assert.match(
    visualizer,
    /const frozenDraftOwnsLayout = mode === 'preview-design' \|\| mode === 'proposed-design'/
  )
  assert.match(
    visualizer,
    /const effectivePlayerCount = frozenDraftOwnsLayout[\s\S]*?indexedDraft\?\.player_count \|\| layoutPlayerCount \|\| playerCount[\s\S]*?: layoutPlayerCount \|\| playerCount/
  )
  assert.doesNotMatch(
    visualizer,
    /const effectivePlayerCount = indexedDraft\?\.player_count \|\| playerCount/
  )
  assert.match(
    visualizer,
    /mode === 'saved-design' && !designControls\?\.\[key\][\s\S]*?return '#333'/
  )
  assert.match(
    visualizer,
    /getBlinkyDesignControlIds\(\s*playerCount,\s*\{ includeTrackball: trackballColorEligible \}\s*\)/
  )
  assert.doesNotMatch(
    visualizer,
    /getBlinkyDesignControlIds\(\s*layoutPlayerCount,\s*\{ includeTrackball: trackballColorEligible \}\s*\)/
  )
})

test('open Blinky chat keeps cabinet controls clickable and retains an explicit close control', () => {
  assert.doesNotMatch(panel, /blinky-sidebar-backdrop/)
  assert.doesNotMatch(panelStyles, /\.blinky-sidebar-backdrop/)
  assert.match(panel, /className="blinky-drawer__close"[\s\S]*onClick=\{\(\) => setChatOpen\(false\)\}/)
  assert.match(panel, /aria-label="Close Blinky chat"/)
})

test('calibration waits for explicit GUI input and blocks visibly on hardware errors', () => {
  assert.doesNotMatch(calibrationWizard, /UNCONFIRMED_OUTPUT_AUTO_SKIP_SECONDS|autoSkipSeconds|advancing automatically/)
  assert.doesNotMatch(calibrationWizard, /const timer = setTimeout|skipPort\(\)\.catch/)
  assert.match(calibrationWizard, /CALIBRATION_GUI_GUIDANCE/)
  assert.match(calibrationWizard, /Do not press a physical cabinet button/)
  assert.match(calibrationWizard, /setInterval\(refreshStatus, 750\)/)
  assert.match(calibrationWizard, /setHardwareError\(nextHardwareError\)/)
  assert.match(calibrationWizard, /setHardwareError\(err\.message\)[\s\S]{0,100}setIsActive\(true\)[\s\S]{0,180}Failed to cancel:/)
  assert.match(panelState, /catch \{[\s\S]{0,160}Stay on this output[\s\S]{0,160}return[\s\S]{0,160}setMode\('idle'\)/)
  assert.match(panel, /LOOK at the illuminated cabinet control/)
  assert.match(panel, /DO NOT press the physical cabinet button/)
  assert.match(panel, /red → green → blue/)
  assert.match(panel, /this output will not advance on its own/)
  assert.match(panel, /role="alert" aria-live="assertive"/)
  assert.match(panel, /Skip Output/)
  assert.match(panel, /Boolean\(panel\.wizard\.hardwareError\)[\s\S]{0,120}panel\.wizard\.readyToFinish/)
  assert.match(panel, /const BLINKY_LEGACY_TABS_MOUNTED = false/)
})

test('calibration status changes cannot move the cabinet target grid', () => {
  const visibleCalibrationHandler = panel.slice(
    panel.indexOf('const handleVisibleCalibrationAction'),
    panel.indexOf('const handleFinishCalibration')
  )
  const calibrationMarkup = panel.slice(
    panel.indexOf('Calibration Bar (visible during calibration)'),
    panel.indexOf('ButtonVisualizer (always visible)')
  )

  assert.match(panel, /\(panelMessage \|\| panel\.mode === 'calibration'\)/)
  assert.match(panel, /led-panel__ops-banner--calibration-status/)
  assert.match(panel, /led-panel__calibration-toggle/)
  assert.match(visibleCalibrationHandler, /if \(panel\.mode === 'calibration'\)[\s\S]*await panel\.wizard\.cancelWizard\(\)[\s\S]*panel\.enterIdle\(\)/)
  assert.doesNotMatch(visibleCalibrationHandler, /if \(panel\.mode === 'calibration'\)[\s\S]*finishWizard\(\)/)
  assert.match(panel, /panel\.mode === 'calibration'[\s\S]*\? 'Cancel Calibration'/)
  assert.match(calibrationMarkup, /led-panel__calibration-footer/)
  assert.match(calibrationMarkup, /led-panel__calibration-feedback/)
  assert.match(calibrationMarkup, /panel\.wizard\.voiceWarning[\s\S]*led-panel__calibration-feedback--voice/)
  assert.match(calibrationMarkup, /panel\.wizard\.hardwareError[\s\S]*led-panel__calibration-feedback--hardware/)
  assert.match(panelStyles, /\.led-panel__calibration-toggle\s*\{[\s\S]*?inline-size:\s*132px;[\s\S]*?min-inline-size:\s*132px;/)
  assert.match(panelStyles, /\.led-panel__calibration-feedback\s*\{[\s\S]*?block-size:\s*32px;[\s\S]*?max-block-size:\s*32px;[\s\S]*?overflow-y:\s*auto;/)
  assert.match(panelStyles, /\.led-panel__ops-banner--calibration-status\s*\{[\s\S]*?block-size:\s*48px;[\s\S]*?max-block-size:\s*48px;[\s\S]*?overflow-y:\s*auto;/)
})

test('calibration rewind is replay-safe and final persistence requires explicit review', () => {
  const backHandler = calibrationWizard.slice(
    calibrationWizard.indexOf('const backOneOutput'),
    calibrationWizard.indexOf('const previewWizard')
  )
  const confirmHandler = calibrationWizard.slice(
    calibrationWizard.indexOf('const confirmLogicalId'),
    calibrationWizard.indexOf('const startWizard')
  )
  const skipHandler = calibrationWizard.slice(
    calibrationWizard.indexOf('const skipPort'),
    calibrationWizard.indexOf('const backOneOutput')
  )
  const finishHandler = calibrationWizard.slice(
    calibrationWizard.indexOf('const finishWizard'),
    calibrationWizard.indexOf('const cancelWizard')
  )
  const calibrationMarkup = panel.slice(
    panel.indexOf('Calibration Bar (visible during calibration)'),
    panel.indexOf('ButtonVisualizer (always visible)')
  )
  const narrationEffect = panel.slice(
    panel.indexOf("if (panel.mode !== 'calibration')"),
    panel.indexOf('// Hidden advanced tabs stay inert')
  )

  assert.match(calibrationWizard, /const \[readyToFinish, setReadyToFinish\] = useState\(false\)/)
  assert.match(calibrationWizard, /const \[stepRevision, setStepRevision\] = useState\(0\)/)
  assert.match(calibrationWizard, /const backInFlightRef = useRef\(false\)/)
  assert.match(backHandler, /backInFlightRef\.current \|\| !isActive \|\| !token/)
  assert.match(backHandler, /wizard\/back/)
  assert.match(backHandler, /token,[\s\S]{0,100}expected_current_port: currentPort,[\s\S]{0,100}expected_ready_to_finish: readyToFinish/)
  assert.match(backHandler, /setStepRevision\(value => value \+ 1\)/)
  assert.match(confirmHandler, /data\.status === 'review_ready'/)
  assert.match(skipHandler, /data\.status === 'review_ready'/)
  assert.doesNotMatch(confirmHandler, /data\.status === 'complete'/)
  assert.doesNotMatch(skipHandler, /data\.status === 'complete'/)
  assert.match(finishHandler, /if \(!readyToFinish\)[\s\S]*Finish & Save becomes available/)
  assert.match(calibrationMarkup, /Back One Output/)
  assert.match(calibrationMarkup, /Finish & Save/)
  assert.match(calibrationMarkup, /currentPort <= 1 && !panel\.wizard\.readyToFinish/)
  assert.match(calibrationMarkup, /!panel\.wizard\.readyToFinish/)
  assert.match(panel, /const calibrationInputBlocked = \([\s\S]{0,180}panel\.wizard\.readyToFinish/)
  assert.match(narrationEffect, /if \(panel\.wizard\.readyToFinish\)[\s\S]{0,220}setCalibrationNarration\(null\)/)
  assert.match(narrationEffect, /revision-\$\{panel\.wizard\.stepRevision\}:output:/)
})

test('calibration narration is retryable, session-scoped, and never gates wizard controls', () => {
  const narrationHandler = panel.slice(
    panel.indexOf('const speakCalibrationNarration'),
    panel.indexOf('const handleCalibrationGuidanceMute')
  )
  const narrationEffect = panel.slice(
    panel.indexOf("if (panel.mode !== 'calibration')"),
    panel.indexOf('// Hidden advanced tabs stay inert')
  )
  const skipHandler = calibrationWizard.slice(
    calibrationWizard.indexOf('const skipPort'),
    calibrationWizard.indexOf('const previewWizard')
  )
  const cancelHandler = calibrationWizard.slice(
    calibrationWizard.indexOf('const cancelWizard'),
    calibrationWizard.indexOf('const refreshStatus')
  )

  assert.match(calibrationWizard, /const \[voiceWarning, setVoiceWarning\] = useState\(''\)/)
  assert.match(calibrationWizard, /voiceWarning,[\s\S]{0,80}setVoiceWarning,/)
  assert.match(calibrationWizard, /setVoiceWarning\(''\)[\s\S]{0,80}setToken\(null\)[\s\S]*?wizard\/start/)
  assert.match(calibrationWizard, /wizard\/finish[\s\S]{0,160}setToken\(null\)/)
  assert.match(calibrationWizard, /wizard\/cancel[\s\S]{0,400}setToken\(null\)/)
  assert.doesNotMatch(panel, /setVoiceWarning\?\./)
  assert.match(panel, /pendingNarrationKeyRef/)
  assert.match(panel, /successfulNarrationKeysRef/)
  assert.match(panel, /failedNarrationKeysRef/)
  assert.match(panel, /calibrationNarrationPhaseRef/)
  assert.match(narrationHandler, /pendingNarrationKeyRef\.current === key/)
  assert.match(narrationHandler, /successfulNarrationKeysRef\.current\.has\(key\)/)
  assert.match(narrationHandler, /failedNarrationKeysRef\.current\.has\(key\)/)
  assert.ok(
    narrationHandler.indexOf('successfulNarrationKeysRef.current.add(key)')
      > narrationHandler.indexOf('return speakAsBlinky')
  )
  assert.match(narrationHandler, /manageSpeakingSignal: false/)
  assert.match(
    narrationHandler,
    /calibrationNarrationAttemptRef\.current !== attempt[\s\S]*activeCalibrationNarrationRef\.current\?\.key !== key[\s\S]*successfulNarrationKeysRef\.current\.add\(key\)/
  )
  assert.equal((narrationHandler.match(/calibrationNarrationAttemptRef\.current !== attempt/g) || []).length, 2)
  assert.equal((narrationHandler.match(/activeCalibrationNarrationRef\.current\?\.key !== key/g) || []).length, 2)
  assert.match(narrationHandler, /if \(!narration \|\| calibrationGuidanceMuted\) return Promise\.resolve\(\)/)
  assert.doesNotMatch(narrationHandler, /setHardwareError|LEDHardware|runLED|PhysicalTry/)
  assert.match(narrationHandler, /setVoiceWarning\(warning\)/)
  assert.match(narrationHandler, /Voice guidance is unavailable\. Your controller and lighting state was not affected\./)
  assert.match(narrationEffect, /calibrationNarrationWasActiveRef\.current = false[\s\S]*resetCalibrationNarration\(true\)/)
  assert.match(narrationEffect, /calibrationNarrationWasActiveRef\.current = true[\s\S]*resetCalibrationNarration\(\)/)
  assert.match(narrationEffect, /sessionIdentity = panel\.wizard\.token \|\| `local-\$\{session\}`/)
  assert.match(narrationEffect, /hardwareError !== hardwareError[\s\S]*sequence \+= 1/)
  assert.match(narrationEffect, /hardware-error:/)
  assert.match(narrationEffect, /Calibration started\. Output 1/)
  assert.match(narrationEffect, /Click the on-screen control that matches the illuminated cabinet control/)
  assert.equal((narrationEffect.match(/For RGB, repeat/g) || []).length, 1)
  assert.match(panel, /Mute Guidance/)
  assert.match(panel, /Replay Voice/)
  assert.match(panel, /Stop Speaking/)
  assert.match(panel, /const stopCalibrationNarrationAttempt[\s\S]{0,180}calibrationNarrationAttemptRef\.current \+= 1[\s\S]{0,120}pendingNarrationKeyRef\.current = ''[\s\S]{0,120}stopBlinkySpeaking\(\)/)
  assert.match(panel, /if \(nextMuted\) stopCalibrationNarrationAttempt\(\)/)
  assert.match(panel, /const handleStopCalibrationVoice[\s\S]{0,120}stopCalibrationNarrationAttempt\(\)/)
  assert.match(panel, /useEffect\(\(\) => \(\) => \{[\s\S]{0,220}calibrationNarrationAttemptRef\.current \+= 1[\s\S]{0,160}stopBlinkySpeaking\(\)/)
  assert.match(panel, /setCalibrationGuidanceMuted\(false\)/)
  assert.match(panel, /disabled=\{!calibrationNarration \|\| calibrationGuidanceMuted\}/)
  assert.match(panel, /panel\.wizard\.voiceWarning[\s\S]{0,180}role="alert" aria-live="polite"/)
  assert.match(panel, /role="alert" aria-live="assertive"/)
  assert.match(panel, /const calibrationInputBlocked = \([\s\S]{0,100}panel\.mode === 'calibration'[\s\S]{0,100}Boolean\(panel\.wizard\.hardwareError\)/)
  assert.doesNotMatch(skipHandler, /voiceWarning|Guidance|Narration/)
  assert.doesNotMatch(cancelHandler, /if \([^)]*voice/)
})

test('speaking glow failures are visible and never use the custom shim path', () => {
  assert.match(tts, /aa:blinky-effect-error/)
  assert.match(tts, /Commercial LEDBlinky speaking effect/)
  assert.match(sidebar, /Speaking light unavailable:/)
  assert.doesNotMatch(tts, /ArcadeLED/)
})

test('commercial painted-design previews and retired legacy replies never enter the TTS speaking-light path', () => {
  assert.doesNotMatch(sidebar, /led\.layout\.preference\.apply/)
  assert.match(
    sidebar,
    /structuredAction\?\.capabilityId === 'led\.design\.commercial\.publish'/
  )
  assert.match(
    sidebar,
    /structuredError\?\.capability_id === 'led\.design\.commercial\.publish'/
  )
  assert.doesNotMatch(
    sidebar,
    /structuredAction\?\.capabilityId === 'led\.design\.preference\.apply'/
  )
  assert.match(
    sidebar,
    /let suppressCleanTextSpeech = isPurePreferencePreviewReply \|\| responseCapabilityRetired/
  )
  assert.match(tts, /let speakingModeRequested = false/)
  assert.match(tts, /if \(requested === speakingModeRequested\) return/)
})

test('speaking-light cleanup survives an ambiguous ON timeout', async () => {
  const harness = createSpeakingModeHarness([
    new Error('Timeout'),
    { success: true },
  ])

  harness.signal(true)
  await flushPromises()
  assert.equal(harness.requested(), true)

  harness.signal(false)
  await flushPromises()
  assert.deepEqual(harness.calls, [true, false])
  assert.equal(harness.requested(), false)
})

test('failed speaking-light OFF stays retryable without orphan clears', async () => {
  const harness = createSpeakingModeHarness([
    { success: true },
    new Error('clear failed'),
    { success: true },
  ])

  harness.signal(false)
  assert.deepEqual(harness.calls, [])

  harness.signal(true)
  await flushPromises()
  harness.signal(false)
  await flushPromises()
  assert.equal(harness.requested(), true)

  harness.signal(false)
  await flushPromises()
  assert.deepEqual(harness.calls, [true, false, false])
  assert.equal(harness.requested(), false)
})
