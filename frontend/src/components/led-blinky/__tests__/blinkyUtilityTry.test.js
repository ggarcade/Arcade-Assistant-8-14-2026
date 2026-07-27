import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

import {
  buildBlinkyRenderState,
  buildBlinkyVisualizerState,
  captureBlinkyDesignDraft,
} from '../blinkyLayoutPreference.js'
import {
  getBlinkyDesignControlIds,
  normalizeBlinkyDesignControlId,
} from '../blinkyControlGeometry.js'

const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')

const panel = read('../LEDBlinkyPanelNew.jsx')
const visualizer = read('../ButtonVisualizer.jsx')
const palette = read('../ColorPalette.jsx')
const styles = read('../LEDBlinkyPanel.css')
const designMode = read('../../../hooks/useDesignMode.js')
const contextAssembler = read('../blinkyContextAssembler.js')

const frozenUtilityDraft = () => captureBlinkyDesignDraft({
  playerCount: 2,
  draftId: 'try_utility_design',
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

test('ML, MR, A1, and A2 use the same editable color path as player buttons', () => {
  assert.deepEqual(
    getBlinkyDesignControlIds(2).slice(-4).map(normalizeBlinkyDesignControlId),
    ['mouse.left', 'mouse.right', 'aux.1', 'aux.2']
  )
  assert.equal(normalizeBlinkyDesignControlId('trackball'), null)
  assert.equal(normalizeBlinkyDesignControlId('unknown.control'), null)
  assert.match(designMode, /normalizeBlinkyDesignControlId/)
  assert.match(designMode, /paintLogicalButton/)
  assert.match(designMode, /editableColorsOnly/)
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
