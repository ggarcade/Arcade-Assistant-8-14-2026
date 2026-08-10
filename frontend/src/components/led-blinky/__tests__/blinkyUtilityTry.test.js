import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

import {
  buildBlinkyRenderState,
  buildBlinkyVisualizerState,
  captureBlinkyDesignDraft,
} from '../blinkyLayoutPreference.js'
import {
  BLINKY_TRACKBALL_CONTROL,
  getAvailableBlinkyEffectTargets,
  getBlinkyDesignControlIds,
  normalizeBlinkyDesignControlId,
  resolveBlinkyControlColor,
} from '../blinkyControlGeometry.js'
import { editableColorsOnly } from '../../../hooks/useDesignMode.js'

const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')

const panel = read('../LEDBlinkyPanelNew.jsx')
const visualizer = read('../ButtonVisualizer.jsx')
const palette = read('../ColorPalette.jsx')
const styles = read('../LEDBlinkyPanel.css')
const designMode = read('../../../hooks/useDesignMode.js')
const panelState = read('../../../hooks/useLEDPanelState.js')
const contextAssembler = read('../blinkyContextAssembler.js')
const client = read('../../../services/ledBlinkyClient.js')

const frozenUtilityDraft = () => captureBlinkyDesignDraft({
  playerCount: 2,
  draftId: 'try_utility_design',
  includeTrackball: false,
  colors: {
    'p1.button4': '#010203',
    'mouse.left': '#112233',
    'mouse.right': '#445566',
    'aux.1': '#778899',
    'aux.2': '#AABBCC',
    trackball: '#FFFFFF',
    'unknown.control': '#FFFFFF',
  },
})

test('authoritative control colors stay exact and missing controls stay dark', () => {
  const authoritativeColors = {
    'p1.start': '#100001',
    'p1.coin': '#100002',
    'p2.button7': '#200007',
    'p2.button8': '#200008',
    'aux.1': '#A10001',
    'aux.2': '#A20002',
    'mouse.left': '#1E0001',
    'mouse.right': '#1E0002',
    trackball: '#700001',
  }

  for (const [controlId, color] of Object.entries(authoritativeColors)) {
    assert.equal(resolveBlinkyControlColor(authoritativeColors, controlId), color)
  }
  for (const controlId of Object.keys(authoritativeColors)) {
    assert.equal(resolveBlinkyControlColor({}, controlId), '#333')
  }
  assert.equal(resolveBlinkyControlColor({ trackball: '' }, 'trackball'), '#333')
  assert.equal(resolveBlinkyControlColor({ 'aux.1': '   ' }, 'aux.1'), '#333')
})

test('utility controls use the same editable color path as player buttons', () => {
  assert.deepEqual(
    getBlinkyDesignControlIds(2).slice(-4).map(normalizeBlinkyDesignControlId),
    ['mouse.left', 'mouse.right', 'aux.1', 'aux.2']
  )
  assert.equal(normalizeBlinkyDesignControlId('trackball'), 'trackball')
  assert.equal(normalizeBlinkyDesignControlId('unknown.control'), null)
  assert.match(designMode, /normalizeBlinkyDesignControlId/)
  assert.match(designMode, /paintLogicalButton/)
  assert.match(designMode, /editableColorsOnly/)
  assert.deepEqual(
    editableColorsOnly({
      'p1.button1': '#010203',
      trackball: '#123456',
      'unknown.control': '#FFFFFF',
    }, 2),
    {
      'p1.button1': '#010203',
      trackball: '#123456',
    }
  )
  assert.match(
    designMode,
    /fillAll[\s\S]{0,350}getBlinkyDesignControlIds\(playerCount\)\.map\(controlId => \[controlId, selectedColor\]\)/
  )
  assert.doesNotMatch(designMode, /trackball['"]?\s*:\s*selectedColor/)

  assert.match(visualizer, /const isClickable = mode === 'calibration' \|\| mode === 'design'/)
  assert.match(
    visualizer,
    /onClick=\{isClickable && onAuxiliaryControlClick[\s\S]{0,120}onAuxiliaryControlClick\(control\.id\)/
  )
  assert.match(visualizer, /designControl=\{designControls\?\.\[control\.id\]\}/)
  assert.match(visualizer, /data-control-id=\{controlId\}/)
  assert.match(visualizer, /data-design-state=/)
  assert.match(
    visualizer,
    /mode === 'saved-design'[\s\S]{0,180}'saved'[\s\S]{0,180}mode === 'preview-design'[\s\S]{0,180}'preview'[\s\S]{0,180}'proposed'/
  )
  assert.match(visualizer, /designControl\.legendLabel[\s\S]{0,80}designControl\.color/)
  assert.match(visualizer, /aria-label=\{completeAriaLabel\}/)
  assert.match(
    visualizer,
    /color=\{resolveBlinkyControlColor\(buttonColors, control\.id\)\}/
  )
  assert.match(
    visualizer,
    /return resolveBlinkyControlColor\(buttonColors, key\)/
  )
  assert.doesNotMatch(visualizer, /control\.defaultColor/)
})

test('utility controls survive capture, preview indexing, and proposed/saved visual modes', () => {
  const draft = frozenUtilityDraft()
  const utilityControls = draft.controls.filter(control => control.kind === 'utility')

  assert.deepEqual(
    utilityControls.map(control => [
      control.control_id,
      control.color,
      control.player,
      control.physical_button,
    ]),
    [
      ['mouse.left', '#112233', null, null],
      ['mouse.right', '#445566', null, null],
      ['aux.1', '#778899', null, null],
      ['aux.2', '#AABBCC', null, null],
    ]
  )
  assert.equal(draft.controls.some(control => control.control_id === 'trackball'), false)
  assert.equal(draft.controls.some(control => control.control_id === 'unknown.control'), false)

  for (const mode of ['proposed-design', 'saved-design']) {
    const proposal = {
      schema_version: 1,
      preference_id: 'utility_game_design',
      scope: { kind: 'game', id: 'game-1', label: 'Utility Test' },
      draft,
    }
    const renderState = buildBlinkyRenderState({
      focusedDesignProposal: mode === 'proposed-design' ? proposal : null,
      savedDesignProposal: mode === 'saved-design' ? proposal : null,
    })
    assert.equal(renderState.mode, mode)
    assert.deepEqual(
      renderState.designProposal.draft.controls.slice(-4),
      utilityControls
    )
  }
})

test('Trackball joins new drafts only when the commercial capability is complete', () => {
  const withoutTrackball = frozenUtilityDraft()
  const withTrackball = captureBlinkyDesignDraft({
    playerCount: 2,
    draftId: 'try_trackball_design',
    includeTrackball: true,
    colors: { trackball: '#123456' },
  })
  const visualizerState = buildBlinkyVisualizerState({
    renderState: {
      mode: 'design',
      designProposal: null,
      designDraft: withTrackball,
    },
    paintedControlIds: ['trackball'],
    visibleDraft: withTrackball,
  })

  assert.equal(withoutTrackball.controls.length, 24)
  assert.equal(withoutTrackball.controls.some(control => control.control_id === 'trackball'), false)
  assert.equal(withTrackball.controls.length, 25)
  assert.deepEqual(withTrackball.controls.at(-1), {
    control_id: BLINKY_TRACKBALL_CONTROL.id,
    player: null,
    kind: 'utility',
    physical_button: null,
    legend_label: BLINKY_TRACKBALL_CONTROL.title,
    color: '#123456',
  })
  assert.deepEqual(
    getBlinkyDesignControlIds(2, { includeTrackball: true }).slice(-5),
    ['mouse.left', 'mouse.right', 'aux.1', 'aux.2', 'trackball']
  )
  assert.equal(
    getAvailableBlinkyEffectTargets(2)
      .find(target => target.id === 'left_utilities').label,
    'ML / MR / A1 / A2'
  )
  assert.equal(
    getAvailableBlinkyEffectTargets(2, { includeTrackball: true })
      .find(target => target.id === 'left_utilities').label,
    'ML / MR / A1 / A2 / Trackball'
  )
  assert.deepEqual(visualizerState.painted_control_ids, ['trackball'])

  assert.match(panel, /available_utility_controls/)
  assert.match(panel, /available_utility_controls\.includes\(BLINKY_TRACKBALL_CONTROL\.id\)/)
  assert.match(panel, /includeTrackball=\{includeTrackball\}/)
  assert.match(panel, /captureBlinkyDesignDraft\(\{[\s\S]{0,220}includeTrackball/)
  assert.match(
    panelState,
    /mode === 'calibration'[\s\S]{0,120}wizard\.confirmTrackball\(\)[\s\S]{0,120}mode === 'design'[\s\S]{0,120}design\.paintLogicalButton\(BLINKY_TRACKBALL_CONTROL\.id\)/
  )
  assert.match(
    visualizer,
    /mode === 'calibration'[\s\S]{0,120}mode === 'design' && includeTrackball[\s\S]{0,80}\? onTrackballClick/
  )
  assert.doesNotMatch(visualizer, /onAuxiliaryControlClick\(BLINKY_TRACKBALL_CONTROL\.id\)/)
  assert.match(visualizer, /background: `radial-gradient[\s\S]{0,100}\$\{color\}/)
  assert.match(
    visualizer,
    /const trackballColorEligible = \([\s\S]{0,180}includeTrackball[\s\S]{0,180}mode === 'calibration'[\s\S]{0,120}blinkingButton === BLINKY_TRACKBALL_CONTROL\.id/
  )
  assert.match(
    visualizer,
    /const trackballColor = resolveBlinkyControlColor\([\s\S]{0,100}trackballColorEligible \? resolvedColors : \{\}[\s\S]{0,80}BLINKY_TRACKBALL_CONTROL\.id/
  )
  assert.match(
    visualizer,
    /getBlinkyDesignControlIds\([\s\S]{0,80}playerCount,[\s\S]{0,80}\{ includeTrackball: trackballColorEligible \}/
  )
  assert.equal((visualizer.match(/color=\{trackballColor\}/g) || []).length, 2)
  assert.doesNotMatch(
    visualizer,
    /color\s*=\s*BLINKY_TRACKBALL_CONTROL\.defaultColor/
  )
})

test('Try is a transient read-only mode with no preference or writable draft', () => {
  const draft = frozenUtilityDraft()
  const before = JSON.stringify(draft)
  const renderState = buildBlinkyRenderState({
    panelMode: 'design',
    previewDesignDraft: draft,
  })
  const visualizerState = buildBlinkyVisualizerState({
    renderState,
    selectedColor: '#FF0000',
    paintedControlIds: ['p1.button4', 'mouse.left'],
    visibleDraft: draft,
  })

  assert.equal(renderState.mode, 'preview-design')
  assert.equal(renderState.designProposal, null)
  assert.deepEqual(renderState.designDraft, draft)
  assert.equal(visualizerState.mode, 'preview-design')
  assert.equal(visualizerState.active_preference, null)
  assert.equal(visualizerState.selected_color, null)
  assert.deepEqual(visualizerState.painted_control_ids, [])
  assert.equal(JSON.stringify(visualizerState.visible_draft), before)

  const tryHandler = panel.match(
    /const handleTryDesign = useCallback\(\(\) => \{[\s\S]*?\n  \}, \[[^\]]+\]\)/
  )?.[0] || ''
  assert.match(tryHandler, /captureBlinkyDesignDraft/)
  assert.match(tryHandler, /setPreviewDesignDraft\(draft\)/)
  assert.match(tryHandler, /setPreviewDesignRevision\(designRevision\)/)
  assert.doesNotMatch(
    tryHandler,
    /saveBlinkyDesignPreference|localStorage|sessionStorage|fetch|safeFetch|runLED|clearLED|speaking|speak|tts|controller|USB/i
  )
})

test('Back and Cancel preserve the exact editable paint while Use promotes the frozen Try draft', () => {
  const backHandler = panel.match(
    /const handleBackToEditing = useCallback\(\(\) => \{[\s\S]*?\n  \}, \[[^\]]*\]\)/
  )?.[0] || ''
  const useHandler = panel.match(
    /const handleUseWithBlinky = useCallback\(\(\) => \{[\s\S]*?\n  \}, \[[^\]]+\]\)/
  )?.[0] || ''

  assert.match(backHandler, /setPreviewDesignDraft\(null\)/)
  assert.match(backHandler, /setPreviewDesignRevision\(null\)/)
  assert.doesNotMatch(backHandler, /replaceCustomColors|setCustomColors|clearAll|saveBlinkyDesignPreference/)

  assert.match(useHandler, /previewDesignDraft/)
  assert.match(useHandler, /setCapturedDesignDraft\((?:draft|previewDesignDraft)\)/)
  assert.doesNotMatch(useHandler, /captureBlinkyDesignDraft/)
  assert.match(panel, /handleBlinkyProposalFocus[\s\S]*setFocusedDesignProposal\(null\)/)
  assert.doesNotMatch(
    panel.match(/const handleBlinkyProposalFocus[\s\S]*?\n  \}, \[\]\)/)?.[0] || '',
    /replaceCustomColors|setCustomColors|clearAll/
  )
})

test('Try and Try-to-Use remain hardware-free and only Use exposes a writable frozen draft', () => {
  assert.match(palette, /Try this design/)
  assert.match(visualizer, /PREVIEW \\u2014 NOT SAVED/)
  assert.match(palette, /Back to editing/)
  assert.match(palette, /Use with Blinky/)
  assert.match(panel, /cabinet lights were not changed/i)
  assert.match(panel, /previewDesignDraft/)
  assert.match(panel, /designDraft: designDraftReady \? capturedDesignDraft : null/)
  assert.match(
    panel,
    /\['design', 'preview-design', 'proposed-design', 'saved-design'\]\.includes\(renderState\.mode\)/
  )

  const designContextAssembler = contextAssembler.match(
    /export function assembleBlinkyDesignContext[\s\S]*?\n\}\n\nexport async function assembleBlinkyContext/
  )?.[0] || ''
  assert.doesNotMatch(
    designContextAssembler,
    /safeFetch\(|fetch\(|runLED\(|clearLED\(|signalSpeaking|speakAs|ttsClient/i
  )
})

test('cabinet Try is a separate bounded workflow that restores neutral DEFAULT without publishing', () => {
  const actionErrorFormatter = panel.match(
    /const blinkyActionError = \(error,[\s\S]*?\n\}/
  )?.[0] || ''
  const screenTryHandler = panel.match(
    /const handleTryDesign = useCallback\(\(\) => \{[\s\S]*?\n  \}, \[[^\]]+\]\)/
  )?.[0] || ''
  const cabinetStartHandler = panel.match(
    /const handleStartCabinetTry = useCallback\(async \(\) => \{[\s\S]*?\n  \}, \[[^\]]+\]\)/
  )?.[0] || ''
  const cabinetStopHandler = panel.match(
    /const handleStopCabinetTry = useCallback\(async \(\) => \{[\s\S]*?\n  \}, \[[^\]]+\]\)/
  )?.[0] || ''

  assert.match(palette, /Try on cabinet \\u2014 15s/)
  assert.match(palette, /Cabinet Try active \\u2014 \$\{cabinetTrySeconds\}s remaining/)
  assert.match(palette, /Returning to DEFAULT/)
  assert.match(
    palette,
    /cabinetTryStatus === 'error' && cabinetTryCanStop[\s\S]{0,100}'Retry return to DEFAULT'/
  )
  assert.match(palette, /role=\{cabinetTryStatus === 'error' \? 'alert' : 'status'\}/)
  assert.match(palette, /This does not publish the design/)
  assert.match(
    panel,
    /const cabinetTryDraft = renderState\.mode === 'preview-design'[\s\S]{0,180}previewDesignDraft[\s\S]{0,180}editableDesignDraft/
  )
  assert.match(panel, /cabinetTryReady=\{cabinetTryReady\}/)
  assert.match(panel, /cabinetTryCanStop=\{Boolean\(cabinetTry\.tryId\)\}/)
  assert.match(cabinetStartHandler, /draft: cabinetTryDraft/)
  assert.match(cabinetStartHandler, /durationSeconds: BLINKY_DESIGN_PHYSICAL_TRY_SECONDS/)
  assert.match(
    cabinetStartHandler,
    /catch \(startError\)[\s\S]*getBlinkyDesignPhysicalTryStatus\(\)[\s\S]*recoveredState/
  )
  assert.match(cabinetStartHandler, /startError\?\.payload/)
  assert.match(
    actionErrorFormatter,
    /const primaryMessage = detailMessage[\s\S]{0,180}payload\?\.error[\s\S]{0,80}error\?\.error[\s\S]{0,80}error\?\.message/
  )
  assert.match(
    actionErrorFormatter,
    /const restoreMessage = error\?\.restore_message[\s\S]{0,160}`\$\{primaryMessage\} Restore: \$\{restoreMessage\}`/
  )
  assert.ok(
    actionErrorFormatter.indexOf('const primaryMessage')
      < actionErrorFormatter.indexOf('const restoreMessage'),
    'the semantic Try failure remains primary and restore outcome is cleanup context'
  )
  const acceptedStateGuard = cabinetStartHandler.indexOf('!nextState.tryId')
  const acceptedStateWrite = cabinetStartHandler.indexOf('setCabinetTry(nextState)')
  const startedToast = cabinetStartHandler.indexOf('Cabinet Try started for 15 seconds.')
  const rejectedStartCatch = cabinetStartHandler.indexOf('catch (startError)')
  assert.ok(
    acceptedStateGuard >= 0
      && acceptedStateWrite > acceptedStateGuard
      && startedToast > acceptedStateWrite
      && rejectedStartCatch > startedToast,
    'a rejected semantic start cannot reach running state or the started toast'
  )
  assert.match(cabinetStopHandler, /stopBlinkyDesignPhysicalTry\(tryId\)/)
  assert.match(
    cabinetStopHandler,
    /nextState\.status === 'idle'[\s\S]*no neutral DEFAULT restore is claimed/
  )
  assert.match(panel, /getBlinkyDesignPhysicalTryStatus\(\)/)
  assert.match(panel, /BLINKY_DESIGN_PHYSICAL_TRY_POLL_MS = 1000/)
  assert.match(
    panel,
    /\['starting', 'running', 'restoring', 'error'\]\.includes\(cabinetTry\.status\)/
  )
  assert.match(
    panel,
    /status === 'preparing' \|\| status === 'starting'[\s\S]{0,460}status: 'starting'/
  )
  assert.match(panel, /status === 'restoring'[\s\S]{0,460}status: 'restoring'/)
  assert.match(
    panel,
    /status === 'restore_failed'[\s\S]{0,120}status: 'error'[\s\S]{0,80}tryId/
  )
  assert.match(panel, /restore_message/)
  assert.doesNotMatch(
    screenTryHandler,
    /PhysicalTry|stopLEDEffects|previewBlinkyDesignPublication|applyBlinkyDesignPublication/
  )
  assert.doesNotMatch(
    `${cabinetStartHandler}\n${cabinetStopHandler}`,
    /previewBlinkyDesignPublication|applyBlinkyDesignPublication|saveBlinkyDesignPreference/
  )

  assert.match(
    client,
    /getBlinkyDesignPhysicalTryStatus[\s\S]{0,160}\/design\/physical-try\/status/
  )
  assert.match(
    client,
    /startBlinkyDesignPhysicalTry[\s\S]{0,260}\/design\/physical-try\/start[\s\S]{0,180}duration_seconds: durationSeconds/
  )
  assert.match(
    client,
    /stopBlinkyDesignPhysicalTry[\s\S]{0,220}\/design\/physical-try\/stop[\s\S]{0,160}try_id: tryId/
  )
  assert.doesNotMatch(
    client.match(
      /startBlinkyDesignPhysicalTry[\s\S]*?stopBlinkyDesignPhysicalTry[\s\S]*?\n\)/
    )?.[0] || '',
    /design\/publication|effects\/stop/
  )
})

test('cabinet Try and calibration errors lock only the inputs they own', () => {
  assert.match(
    panel,
    /const cabinetTryLocksDesign = Boolean\([\s\S]{0,100}cabinetTry\.tryId[\s\S]{0,140}\['starting', 'running', 'restoring', 'error'\]\.includes\(cabinetTry\.status\)/
  )
  assert.match(
    panel,
    /const cabinetTryReplacesLiveOutput = Boolean\([\s\S]{0,100}cabinetTry\.tryId[\s\S]{0,100}cabinetTry\.status === 'restored'/
  )
  assert.match(
    panel,
    /if \(cabinetTryReplacesLiveOutput\) setLiveOutputColor\(null\)/
  )
  assert.match(
    panel,
    /const calibrationInputBlocked = \([\s\S]{0,80}panel\.mode === 'calibration'[\s\S]{0,80}Boolean\(panel\.wizard\.hardwareError\)/
  )
  assert.match(
    panel,
    /onButtonClick=\{cabinetTryLocksDesign \|\| calibrationInputBlocked \? undefined : panel\.handleButtonClick\}/
  )
  assert.match(
    panel,
    /onTrackballClick=\{cabinetTryLocksDesign \|\| calibrationInputBlocked \? undefined : panel\.handleTrackballClick\}/
  )
  assert.match(
    panel,
    /cabinetTryLocksDesign \|\| calibrationInputBlocked \? undefined : panel\.handleLogicalButtonClick/
  )
  assert.doesNotMatch(
    panel,
    /cabinetTryLocksDesign \|\| panel\.wizard\.hardwareError/
  )
  assert.match(panel, /editingLocked=\{cabinetTryLocksDesign\}/)
  assert.ok(
    (palette.match(/disabled=\{editingLocked/g) || []).length >= 8,
    'palette, effects, and local-draft editing stay disabled while the Try owns the cabinet'
  )

  const cabinetTryButton = palette.match(
    /onClick=\{cabinetTryCanStop \? onStopCabinetTry : onStartCabinetTry\}[\s\S]{0,180}disabled=\{cabinetTryBusy \|\| \(!cabinetTryCanStop && !cabinetTryReady\)\}/
  )?.[0] || ''
  assert.ok(cabinetTryButton)
  assert.doesNotMatch(cabinetTryButton, /editingLocked/)
})

test('the integrated Try review remains compact at the cabinet 1280x720 viewport', () => {
  assert.equal((panel.match(/<ButtonVisualizer/g) || []).length, 1)
  assert.doesNotMatch(panel, /ArcadePanelPreview|led-panel__design-workspace|led-panel__design-sidecar/)
  assert.match(palette, /color-palette--preview/)
  assert.match(palette, /color-palette__preview-note/)
  assert.match(styles, /@media \(max-height: 800px\)/)
  assert.match(styles, /\.color-palette[\s\S]{0,220}flex-direction: row/)
  assert.match(styles, /\.color-palette__actions[\s\S]{0,220}flex-wrap: nowrap/)
  assert.doesNotMatch(styles, /\.led-panel__tab-content--advanced,[\s\S]*display: none !important/)
})
