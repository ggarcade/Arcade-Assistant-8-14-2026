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
  assert.match(panel, /setActiveTab\('natural-fit'\)/)
  assert.match(panel, /setChatOpen\(false\)/)
  const recoveryHandler = panel.match(/const handleBlinkyPreviewRecovery[\s\S]*?\n  }, \[\]\)/)?.[0] || ''
  assert.doesNotMatch(recoveryHandler, /marry|startCabinet/)
  assert.match(panel, /Unknown logical LED mappings:/)
  assert.match(panel, /Unmapped cabinet controls remain:/)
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
  assert.match(visualizer, /getBlinkyDesignControlIds\(playerCount, \{ includeTrackball \}\)/)
  assert.doesNotMatch(
    visualizer,
    /getBlinkyDesignControlIds\(layoutPlayerCount, \{ includeTrackball \}\)/
  )
})

test('cancelling a focused Blinky design proposal closes its click-blocking chat backdrop', () => {
  const focusHandler = panel.match(
    /const handleBlinkyProposalFocus = useCallback\(\(explain\) => \{[\s\S]*?\n  \}, \[\]\)/
  )?.[0] || ''

  assert.match(focusHandler, /blinkyDesignProposalFocusedRef\.current = true/)
  assert.match(focusHandler, /const shouldCloseChat = blinkyDesignProposalFocusedRef\.current/)
  assert.match(focusHandler, /setTimeout\(\(\) => \{[\s\S]*setChatOpen\(false\)/)
  assert.match(focusHandler, /clearTimeout\(blinkyDesignProposalClearTimerRef\.current\)/)
  assert.doesNotMatch(sidebar, /onPreviewCancel/)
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
