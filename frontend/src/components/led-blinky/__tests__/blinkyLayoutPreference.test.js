import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

import {
  BLINKY_DESIGN_EFFECTS,
  BLINKY_DESIGN_PREFERENCES_KEY,
  applyBlinkyDesignEffect,
  buildBlinkyRenderState,
  buildBlinkyVisualizerState,
  buildDesignDraftIndex,
  buildDesignProposalIndex,
  captureBlinkyDesignDraft,
  getActiveDesignPreference,
  loadBlinkyDesignPreferences,
  normalizeBlinkyDesignEffectCatalog,
  normalizeDesignDraft,
  normalizeDesignEffectAssignments,
  normalizeDesignProposal,
  reconcileDesignEffectAssignments,
  saveBlinkyDesignPreference,
} from '../blinkyLayoutPreference.js'
import {
  BLINKY_PLAYER_GEOMETRY,
  BLINKY_TRACKBALL_CONTROL,
  BLINKY_UTILITY_CONTROLS,
  getBlinkyDesignControlIds,
} from '../blinkyControlGeometry.js'
import {
  assembleBlinkyContext,
  assembleBlinkyDesignContext,
} from '../blinkyContextAssembler.js'

const designDraft = (playerCount = 2) => captureBlinkyDesignDraft({
  playerCount,
  draftId: `draft_${playerCount}p`,
  colors: {
    'p1.button1': '#FF0000',
    'p1_button2': '#00ff00',
    'p2.button8': '#0000FF',
    'p3.button1': '#FF00FF',
    'mouse.left': '#112233',
    'mouse.right': '#445566',
    'aux.1': '#778899',
    'aux.2': '#AABBCC',
  },
  legend: {
    mappings: {
      'p1.button1': { label: 'P1 Button 1 Custom' },
    },
  },
})

const designProposal = (playerCount = 2) => ({
  schema_version: 1,
  preference_id: playerCount === 2 ? 'design_game_metal_slug' : 'design_platform_neo_geo',
  scope: playerCount === 2
    ? { kind: 'game', id: 'launchbox-guid-123', label: 'Metal Slug' }
    : { kind: 'platform', id: 'neo_geo', label: 'Neo Geo games' },
  draft: designDraft(playerCount),
})

const legacyDesignDraft = (playerCount = 2) => {
  const current = designDraft(playerCount)
  const { effect_assignments: _effects, ...legacy } = current
  return {
    ...legacy,
    layout_id: 'cabinet_controls_v1',
    controls: current.controls.filter(control => control.kind === 'button'),
  }
}

const legacyDesignProposal = (playerCount = 2) => ({
  ...designProposal(playerCount),
  draft: legacyDesignDraft(playerCount),
})

const memoryStorage = () => {
  const records = new Map()
  return {
    getItem: key => records.get(key) ?? null,
    setItem: (key, value) => records.set(key, String(value)),
  }
}

const visualizerSource = readFileSync(
  new URL('../ButtonVisualizer.jsx', import.meta.url),
  'utf8'
)
const panelSource = readFileSync(
  new URL('../LEDBlinkyPanelNew.jsx', import.meta.url),
  'utf8'
)

test('one canonical geometry defines visual rows and frozen draft order', () => {
  assert.deepEqual(BLINKY_PLAYER_GEOMETRY[1].actionRows, [
    ['button1', 'button2', 'button3', 'button7'],
    ['button4', 'button5', 'button6', 'button8'],
  ])
  assert.deepEqual(BLINKY_PLAYER_GEOMETRY[3].actionRows, [
    ['button1', 'button2'],
    ['button3', 'button4'],
  ])
  assert.deepEqual(BLINKY_PLAYER_GEOMETRY[3].utilityControls, ['start', 'coin'])
  assert.deepEqual(BLINKY_PLAYER_GEOMETRY[4].utilityControls, ['start', 'coin'])
  assert.deepEqual(getBlinkyDesignControlIds(2).slice(0, 10), [
    'p1.button1',
    'p1.button2',
    'p1.button3',
    'p1.button7',
    'p1.button4',
    'p1.button5',
    'p1.button6',
    'p1.button8',
    'p1.start',
    'p1.coin',
  ])
  assert.deepEqual(
    BLINKY_UTILITY_CONTROLS.map(control => [control.id, control.label]),
    [
      ['mouse.left', 'ML'],
      ['mouse.right', 'MR'],
      ['aux.1', 'A1'],
      ['aux.2', 'A2'],
    ]
  )
  assert.equal(getBlinkyDesignControlIds(2).length, 24)
  assert.equal(getBlinkyDesignControlIds(4).length, 36)
  assert.equal(getBlinkyDesignControlIds(2, { includeTrackball: true }).length, 25)
  assert.deepEqual(
    getBlinkyDesignControlIds(2).slice(-4),
    ['mouse.left', 'mouse.right', 'aux.1', 'aux.2']
  )
  assert.deepEqual(
    designDraft().controls.map(control => control.control_id),
    getBlinkyDesignControlIds(2)
  )
})

test('captures every cabinet-grounded player and utility control with exact colors and labels', () => {
  const draft = designDraft()

  assert.equal(draft.layout_id, 'cabinet_controls_v3')
  assert.deepEqual(draft.players, [1, 2])
  assert.equal(draft.controls.length, 24)
  assert.deepEqual(draft.controls[0], {
    control_id: 'p1.button1',
    player: 1,
    kind: 'button',
    physical_button: 1,
    legend_label: 'P1 Button 1 Custom',
    color: '#FF0000',
  })
  assert.equal(
    draft.controls.find(control => control.control_id === 'p1.button2').color,
    '#00ff00'
  )
  assert.deepEqual(
    draft.controls
      .filter(control => control.kind === 'utility')
      .map(({ control_id, player, kind, physical_button, color }) => ({
        control_id,
        player,
        kind,
        physical_button,
        color,
      })),
    [
      {
        control_id: 'mouse.left',
        player: null,
        kind: 'utility',
        physical_button: null,
        color: '#112233',
      },
      {
        control_id: 'mouse.right',
        player: null,
        kind: 'utility',
        physical_button: null,
        color: '#445566',
      },
      {
        control_id: 'aux.1',
        player: null,
        kind: 'utility',
        physical_button: null,
        color: '#778899',
      },
      {
        control_id: 'aux.2',
        player: null,
        kind: 'utility',
        physical_button: null,
        color: '#AABBCC',
      },
    ]
  )
  assert.ok(
    draft.controls
      .filter(control => control.kind === 'utility')
      .every(control => typeof control.legend_label === 'string' && control.legend_label.length > 0)
  )
})

test('optional Trackball drafts coexist with the current 24-control commercial revision', () => {
  const currentRevision = designDraft()
  const nextDraft = captureBlinkyDesignDraft({
    playerCount: 2,
    draftId: 'draft_trackball',
    includeTrackball: true,
    colors: { trackball: '#123456' },
  })
  const wholeDesign = applyBlinkyDesignEffect([], {
    effectId: 'slow_fade',
    targetId: 'whole_design',
    playerCount: 2,
    assignmentId: 'effect_trackball_whole',
    includeTrackball: true,
  })
  const effectDraft = captureBlinkyDesignDraft({
    playerCount: 2,
    draftId: 'draft_trackball_effect',
    includeTrackball: true,
    effectAssignments: wholeDesign,
  })

  assert.equal(normalizeDesignDraft(currentRevision).controls.length, 24)
  assert.equal(normalizeDesignDraft(nextDraft).controls.length, 25)
  assert.deepEqual(nextDraft.controls.at(-1), {
    control_id: BLINKY_TRACKBALL_CONTROL.id,
    player: null,
    kind: 'utility',
    physical_button: null,
    legend_label: BLINKY_TRACKBALL_CONTROL.title,
    color: '#123456',
  })
  assert.equal(wholeDesign[0].control_ids.at(-1), BLINKY_TRACKBALL_CONTROL.id)
  assert.equal(buildDesignDraftIndex(effectDraft).effects.trackball.effectId, 'slow_fade')
})

test('whole-design and row effects compose against canonical cabinet controls', () => {
  const whole = applyBlinkyDesignEffect([], {
    effectId: 'knight_rider',
    targetId: 'whole_design',
    playerCount: 2,
    assignmentId: 'effect_whole',
  })
  const composed = applyBlinkyDesignEffect(whole, {
    effectId: 'slow_fade',
    targetId: 'top_row',
    playerCount: 2,
    assignmentId: 'effect_top',
  })
  const draft = captureBlinkyDesignDraft({
    playerCount: 2,
    draftId: 'draft_effects',
    effectAssignments: composed,
  })
  const index = buildDesignDraftIndex(draft)

  assert.equal(composed.length, 2)
  assert.ok(composed[0].control_ids.every(controlId => (
    !composed[1].control_ids.includes(controlId)
  )))
  assert.deepEqual(draft.effect_assignments, composed)
  assert.equal(index.effects['p1.button1'].effectId, 'slow_fade')
  assert.equal(index.effects['p1.button4'].effectId, 'knight_rider')
  assert.equal(index.effects['mouse.left'].effectId, 'knight_rider')
  assert.equal(
    normalizeDesignEffectAssignments(composed, 2)?.length,
    2
  )
})

test('reconciles 4P effect groups before a 2P layout render', () => {
  let assignments = applyBlinkyDesignEffect([], {
    effectId: 'knight_rider',
    targetId: 'whole_design',
    playerCount: 4,
    assignmentId: 'effect_whole',
  })
  assignments = applyBlinkyDesignEffect(assignments, {
    effectId: 'slow_fade',
    targetId: 'top_row',
    playerCount: 4,
    assignmentId: 'effect_top',
  })
  assignments = applyBlinkyDesignEffect(assignments, {
    effectId: 'curtain',
    targetId: 'player_3',
    playerCount: 4,
    assignmentId: 'effect_player_3',
  })

  const reconciled = reconcileDesignEffectAssignments(assignments, 2)
  const draft = captureBlinkyDesignDraft({
    playerCount: 2,
    draftId: 'draft_reconciled_2p',
    effectAssignments: reconciled,
  })

  assert.equal(reconciled.some(assignment => assignment.target_id === 'player_3'), false)
  assert.equal(reconciled.some(assignment => assignment.target_id === 'whole_design'), true)
  assert.equal(reconciled.some(assignment => assignment.target_id === 'top_row'), true)
  assert.ok(reconciled.every(assignment => (
    assignment.control_ids.every(controlId => !/^p[34]\./.test(controlId))
  )))
  assert.deepEqual(draft.effect_assignments, reconciled)
})

test('installed effect catalog is strict and renderer-safe', () => {
  const catalog = {
    schema_version: 1,
    effects: BLINKY_DESIGN_EFFECTS.map(effect => ({
      ...effect,
      allowed_targets: ['whole_design', 'top_row', 'left_utilities'],
    })),
  }
  const normalized = normalizeBlinkyDesignEffectCatalog(catalog)

  assert.equal(normalized.length, BLINKY_DESIGN_EFFECTS.length)
  assert.equal(normalized[0].effect_id, 'knight_rider')
  assert.equal(
    normalizeBlinkyDesignEffectCatalog({
      ...catalog,
      effects: [{ ...catalog.effects[0], vendor_filename: 'secret.lwax' }],
    }),
    null
  )
})

test('normalizes complete 2P/4P proposals and rejects incomplete or unsafe drafts', () => {
  const twoPlayer = designProposal()
  const fourPlayer = designProposal(4)

  assert.deepEqual(normalizeDesignProposal(twoPlayer), twoPlayer)
  assert.equal(normalizeDesignProposal(fourPlayer).draft.controls.length, 36)
  assert.deepEqual(normalizeDesignDraft(fourPlayer.draft).players, [1, 2, 3, 4])

  const extra = designProposal()
  extra.draft.unexpected = true
  assert.equal(normalizeDesignProposal(extra), null)

  const missingControl = designProposal()
  missingControl.draft.controls.pop()
  assert.equal(normalizeDesignProposal(missingControl), null)

  const nonArrayControls = designProposal()
  nonArrayControls.draft.controls = {}
  assert.equal(normalizeDesignProposal(nonArrayControls), null)

  const duplicateControl = designProposal()
  duplicateControl.draft.controls[1] = { ...duplicateControl.draft.controls[0] }
  assert.equal(normalizeDesignProposal(duplicateControl), null)

  const mismatchedPhysicalButton = designProposal()
  mismatchedPhysicalButton.draft.controls[0].physical_button = 8
  assert.equal(normalizeDesignProposal(mismatchedPhysicalButton), null)

  const malformedUtility = designProposal()
  Object.assign(malformedUtility.draft.controls.at(-1), {
    player: 1,
    kind: 'button',
    physical_button: 1,
  })
  assert.equal(normalizeDesignProposal(malformedUtility), null)

  const extraUtilityField = designProposal()
  extraUtilityField.draft.controls.at(-1).pin = 99
  assert.equal(normalizeDesignProposal(extraUtilityField), null)

  const missingUtilityLabel = designProposal()
  missingUtilityLabel.draft.controls.at(-1).legend_label = ''
  assert.equal(normalizeDesignProposal(missingUtilityLabel), null)

  for (const unknownId of ['aux.3', 'mouse.middle']) {
    const unknownControl = designProposal()
    unknownControl.draft.controls.at(-1).control_id = unknownId
    assert.equal(normalizeDesignProposal(unknownControl), null)
  }
})

test('commercial proposal v2 preserves the frozen draft proof', () => {
  const draft = captureBlinkyDesignDraft({
    playerCount: 2,
    draftId: 'draft_commercial',
    effectAssignments: applyBlinkyDesignEffect([], {
      effectId: 'forward_sweep',
      targetId: 'bottom_row',
      playerCount: 2,
      assignmentId: 'effect_bottom',
    }),
  })
  const proposal = {
    schema_version: 2,
    preference_id: 'design_game_59979116_35d4_4384_95f9_4e07799696e6',
    scope: {
      kind: 'game',
      id: '59979116-35d4-4384-95f9-4e07799696e6',
      label: 'Metal Slug',
    },
    draft_digest: 'a'.repeat(64),
    draft,
  }

  assert.deepEqual(normalizeDesignProposal(proposal), proposal)
  assert.equal(
    normalizeDesignProposal({ ...proposal, draft_digest: 'not-a-digest' }),
    null
  )
})

test('strict legacy v1 drafts hydrate in memory with canonical utility defaults', () => {
  for (const playerCount of [2, 4]) {
    const legacy = legacyDesignDraft(playerCount)
    assert.equal(legacy.controls.length, playerCount === 2 ? 20 : 32)
    assert.equal(legacy.controls.some(control => control.kind === 'utility'), false)

    const normalized = normalizeDesignDraft(legacy)
    assert.equal(normalized.layout_id, 'cabinet_controls_v3')
    assert.equal(normalized.controls.length, playerCount === 2 ? 24 : 36)
    assert.deepEqual(
      normalized.controls.slice(-4).map(control => control.control_id),
      BLINKY_UTILITY_CONTROLS.map(control => control.id)
    )
    assert.deepEqual(
      normalized.controls.slice(-4).map(control => control.color),
      BLINKY_UTILITY_CONTROLS.map(control => control.defaultColor)
    )
  }
})

test('render state retains the full proposal while wire visualizerState stays strict in every mode', () => {
  const editable = designDraft()
  const preview = designDraft(4)
  const proposed = designProposal(4)
  const saved = designProposal()
  const idleRender = buildBlinkyRenderState({ panelMode: 'active' })
  const designRender = buildBlinkyRenderState({
    panelMode: 'design',
    savedDesignProposal: saved,
  })
  const proposedRender = buildBlinkyRenderState({
    panelMode: 'design',
    previewDesignDraft: preview,
    focusedDesignProposal: proposed,
    savedDesignProposal: saved,
  })
  const previewRender = buildBlinkyRenderState({
    panelMode: 'design',
    previewDesignDraft: preview,
    savedDesignProposal: saved,
  })
  const savedRender = buildBlinkyRenderState({ savedDesignProposal: saved })
  const calibrationRender = buildBlinkyRenderState({
    panelMode: 'calibration',
    focusedDesignProposal: proposed,
    savedDesignProposal: saved,
  })

  assert.equal(idleRender.mode, 'active')
  assert.equal(idleRender.designProposal, null)
  assert.equal(idleRender.designDraft, null)
  assert.equal(designRender.mode, 'design')
  assert.equal(designRender.designProposal, null)
  assert.equal(designRender.designDraft, null)
  assert.equal(proposedRender.mode, 'proposed-design')
  assert.deepEqual(proposedRender.designProposal, proposed)
  assert.deepEqual(proposedRender.designDraft, proposed.draft)
  assert.equal(previewRender.mode, 'preview-design')
  assert.equal(previewRender.designProposal, null)
  assert.deepEqual(previewRender.designDraft, preview)
  assert.equal(savedRender.mode, 'saved-design')
  assert.deepEqual(savedRender.designProposal, saved)
  assert.deepEqual(savedRender.designDraft, saved.draft)
  assert.equal(calibrationRender.mode, 'calibration')
  assert.equal(calibrationRender.designProposal, null)
  assert.equal(calibrationRender.designDraft, null)

  const idle = buildBlinkyVisualizerState({
    renderState: idleRender,
    selectedColor: '#FF0000',
    paintedControlIds: ['p1.button1'],
    visibleDraft: editable,
  })
  const design = buildBlinkyVisualizerState({
    renderState: designRender,
    selectedColor: '#FF0000',
    paintedControlIds: ['p1.button1', 'aux.1', 'p1.button4'],
    visibleDraft: editable,
  })
  const proposedState = buildBlinkyVisualizerState({
    renderState: proposedRender,
    visibleDraft: editable,
  })
  const previewState = buildBlinkyVisualizerState({
    renderState: previewRender,
    selectedColor: '#FF0000',
    paintedControlIds: ['mouse.left', 'p1.button1'],
    visibleDraft: editable,
  })
  const savedState = buildBlinkyVisualizerState({
    renderState: savedRender,
    visibleDraft: editable,
  })
  const calibration = buildBlinkyVisualizerState({
    renderState: calibrationRender,
    visibleDraft: editable,
  })

  for (const state of [idle, design, previewState, proposedState, savedState, calibration]) {
    assert.deepEqual(Object.keys(state).sort(), [
      'active_preference',
      'mode',
      'painted_control_ids',
      'saved_preferences',
      'schema_version',
      'selected_color',
      'visible_draft',
    ])
    assert.equal(state.schema_version, 1)
    assert.ok(normalizeDesignDraft(state.visible_draft))
  }

  assert.equal(idle.mode, 'idle')
  assert.equal(idle.selected_color, null)
  assert.deepEqual(idle.painted_control_ids, [])
  assert.equal(idle.active_preference, null)

  assert.equal(design.mode, 'design')
  assert.equal(design.selected_color, '#FF0000')
  assert.deepEqual(design.painted_control_ids, ['p1.button1', 'p1.button4', 'aux.1'])
  assert.equal(design.active_preference, null)

  assert.equal(previewState.mode, 'preview-design')
  assert.equal(previewState.selected_color, null)
  assert.deepEqual(previewState.painted_control_ids, [])
  assert.deepEqual(previewState.visible_draft, preview)
  assert.equal(previewState.active_preference, null)

  assert.equal(proposedState.mode, 'proposed-design')
  assert.deepEqual(proposedState.visible_draft, proposed.draft)
  assert.deepEqual(proposedState.painted_control_ids, [])
  assert.deepEqual(proposedState.active_preference, {
    status: 'proposed',
    preference_id: proposed.preference_id,
    scope: proposed.scope,
  })
  assert.deepEqual(Object.keys(proposedState.active_preference).sort(), [
    'preference_id',
    'scope',
    'status',
  ])
  assert.equal('draft' in proposedState.active_preference, false)

  assert.equal(savedState.mode, 'saved-design')
  assert.equal(savedState.active_preference.status, 'saved')
  assert.equal(calibration.mode, 'idle')
  assert.equal(calibration.active_preference, null)

  assert.throws(
    () => buildBlinkyVisualizerState({
      renderState: designRender,
      selectedColor: 'red',
      visibleDraft: editable,
    }),
    /selected_color/
  )
})

test('read-only visualizerState never becomes writable designDraft', async () => {
  const draft = designDraft()
  const visualizerState = buildBlinkyVisualizerState({
    renderState: buildBlinkyRenderState({ panelMode: 'design' }),
    selectedColor: '#FF0000',
    paintedControlIds: ['p1.button1'],
    visibleDraft: draft,
  })

  const designContext = assembleBlinkyDesignContext({ visualizerState, playerCount: 2 })
  assert.equal(designContext.tier2.panelState.designDraft, null)
  assert.deepEqual(designContext.tier2.panelState.visualizerState, visualizerState)

  const capturedContext = assembleBlinkyDesignContext({
    visualizerState,
    designDraft: draft,
    playerCount: 2,
  })
  assert.equal(
    JSON.stringify(capturedContext.tier2.panelState.designDraft),
    JSON.stringify(draft)
  )

  const originalFetch = globalThis.fetch
  globalThis.fetch = async () => ({ ok: false })
  try {
    const idleContext = await assembleBlinkyContext({
      visualizerState: {
        ...visualizerState,
        mode: 'idle',
        selected_color: null,
        painted_control_ids: [],
      },
      playerCount: 2,
    })
    assert.equal(idleContext.tier2.panelState.designDraft, null)
    assert.equal(idleContext.tier2.panelState.visualizerState.mode, 'idle')
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('a captured draft stays on the hardware-free context after exiting Design', async () => {
  const draft = designDraft()
  const exitedRender = buildBlinkyRenderState({ panelMode: 'active' })
  const designDraftReady = Boolean(draft)
  const usesDesignContext = designDraftReady
    || ['design', 'preview-design', 'proposed-design', 'saved-design'].includes(exitedRender.mode)

  assert.equal(exitedRender.mode, 'active')
  assert.equal(usesDesignContext, true)
  assert.match(
    panelSource,
    /const usesDesignContext = designDraftReady[\s\S]{0,140}\|\| \['design', 'preview-design', 'proposed-design', 'saved-design'\]\.includes\(renderState\.mode\)/
  )

  const originalFetch = globalThis.fetch
  let hardwareFetches = 0
  globalThis.fetch = async () => {
    hardwareFetches += 1
    throw new Error('captured design scope must not fetch hardware')
  }
  try {
    const scopeContext = usesDesignContext
      ? assembleBlinkyDesignContext({
        designDraft: draft,
        playerCount: 2,
        visualizerState: buildBlinkyVisualizerState({
          renderState: exitedRender,
          visibleDraft: draft,
        }),
      })
      : await assembleBlinkyContext({ designDraft: draft, playerCount: 2 })

    assert.equal(hardwareFetches, 0)
    assert.deepEqual(scopeContext.tier2.panelState.designDraft, draft)
    assert.match(scopeContext.tier3.safety, /do not request .*preview hardware output/i)
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('derives exact frozen visualizer colors and cabinet control metadata', () => {
  const draftIndex = buildDesignDraftIndex(designDraft())
  const index = buildDesignProposalIndex(designProposal())

  assert.deepEqual(draftIndex.colors, index.colors)
  assert.equal(index.colors['p1.button1'], '#FF0000')
  assert.equal(index.colors['p1.button2'], '#00ff00')
  assert.equal(index.colors['mouse.left'], '#112233')
  assert.deepEqual(index.controls['p1.button1'], {
    controlId: 'p1.button1',
    player: 1,
    physicalButton: 1,
    legendLabel: 'P1 Button 1 Custom',
    color: '#FF0000',
  })
  assert.deepEqual(index.controls['aux.2'], {
    controlId: 'aux.2',
    player: null,
    physicalButton: null,
    legendLabel: designDraft().controls.find(control => control.control_id === 'aux.2').legend_label,
    color: '#AABBCC',
  })
})

test('confirmed design storage round-trips and a failed write never claims success', () => {
  const storage = memoryStorage()
  const confirmedAt = '2026-07-26T12:00:00.000Z'
  const saved = saveBlinkyDesignPreference(designProposal(), { storage, now: confirmedAt })

  assert.equal(saved.activePreferenceId, 'design_game_metal_slug')
  assert.equal(saved.updatedAt, confirmedAt)
  assert.deepEqual(
    getActiveDesignPreference(loadBlinkyDesignPreferences({ storage })),
    designProposal()
  )
  assert.match(storage.getItem(BLINKY_DESIGN_PREFERENCES_KEY), /design_game_metal_slug/)

  storage.setItem(BLINKY_DESIGN_PREFERENCES_KEY, '{"schemaVersion":')
  assert.equal(getActiveDesignPreference(loadBlinkyDesignPreferences({ storage })), null)

  const failing = {
    getItem: () => null,
    setItem: () => {
      throw new Error('quota exceeded')
    },
  }
  assert.throws(
    () => saveBlinkyDesignPreference(designProposal(), { storage: failing }),
    /could not be saved/
  )
  assert.equal(getActiveDesignPreference(loadBlinkyDesignPreferences({ storage: failing })), null)
})

test('legacy saved preferences hydrate utilities without rewriting storage', () => {
  const storage = memoryStorage()
  const confirmedAt = '2026-07-26T12:00:00.000Z'
  const proposal = legacyDesignProposal()
  const raw = JSON.stringify({
    schemaVersion: 1,
    activePreferenceId: proposal.preference_id,
    updatedAt: confirmedAt,
    preferences: {
      [proposal.preference_id]: {
        proposal,
        confirmedAt,
      },
    },
  })
  storage.setItem(BLINKY_DESIGN_PREFERENCES_KEY, raw)

  const hydrated = getActiveDesignPreference(loadBlinkyDesignPreferences({ storage }))
  assert.equal(hydrated.draft.layout_id, 'cabinet_controls_v3')
  assert.equal(hydrated.draft.controls.length, 24)
  assert.deepEqual(
    hydrated.draft.controls.slice(-4).map(control => control.control_id),
    ['mouse.left', 'mouse.right', 'aux.1', 'aux.2']
  )
  assert.equal(storage.getItem(BLINKY_DESIGN_PREFERENCES_KEY), raw)
})

test('the single visualizer renders design Try/proposals and gates Trackball editing by capability', () => {
  assert.match(visualizerSource, /BLINKY_PLAYER_GEOMETRY/)
  assert.match(visualizerSource, /mode === 'proposed-design' \|\| mode === 'saved-design'/)
  assert.match(visualizerSource, /designIndex \? \{ \.\.\.colors, \.\.\.designIndex\.colors \} : colors/)
  assert.match(visualizerSource, /preview-design/)
  assert.match(visualizerSource, /PREVIEW \\u2014 NOT SAVED/)
  assert.match(visualizerSource, /data-design-preference-id=/)
  assert.match(visualizerSource, /data-design-state=/)
  assert.match(visualizerSource, /PROPOSED \\u2014 NOT SAVED/)
  assert.match(visualizerSource, /const isClickable = mode === 'calibration' \|\| mode === 'design'/)
  assert.match(
    visualizerSource,
    /onClick=\{isClickable && onAuxiliaryControlClick \? \(\) => onAuxiliaryControlClick\(control\.id\) : undefined\}/
  )
  assert.match(visualizerSource, /designControls\?\.\[control\.id\]/)
  assert.match(visualizerSource, /ariaLabel=\{`Top panel \$\{control\.title\}`\}/)
  assert.match(visualizerSource, /data-control-id=\{BLINKY_TRACKBALL_CONTROL\.id\}/)
  assert.match(
    visualizerSource,
    /mode === 'calibration'[\s\S]{0,120}mode === 'design' && includeTrackball[\s\S]{0,80}\? onTrackballClick/
  )
  assert.doesNotMatch(
    visualizerSource,
    /onAuxiliaryControlClick\(BLINKY_TRACKBALL_CONTROL\.id\)/
  )
  assert.match(visualizerSource, /designIndex\?\.controls\?\.\[BLINKY_TRACKBALL_CONTROL\.id\]/)
  assert.doesNotMatch(visualizerSource, /layoutProposal|proposed-layout|saved-layout|buildLayoutProposalIndex/)
})
