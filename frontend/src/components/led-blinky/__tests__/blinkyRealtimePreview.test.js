import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

import {
  buildButtonsFromForm,
  buildFormFromButtons,
} from '../../../utils/buttonMapping.js'

const panel = readFileSync(new URL('../LEDBlinkyPanelNew.jsx', import.meta.url), 'utf8')

test('the realtime color grid round-trips every rendered player button', () => {
  const buttons = {}

  for (const player of [1, 2]) {
    for (let button = 1; button <= 8; button += 1) {
      buttons[`p${player}.button${button}`] = { color: '#123456' }
    }
  }

  for (const player of [3, 4]) {
    for (let button = 1; button <= 4; button += 1) {
      buttons[`p${player}.button${button}`] = { color: '#abcdef' }
    }
  }

  const form = buildFormFromButtons(buttons)
  assert.equal(form.p1_button8, '#123456')
  assert.equal(form.p2_button7, '#123456')
  assert.equal(form.p3_button4, '#abcdef')
  assert.equal(form.p4_button4, '#abcdef')
  assert.deepEqual(buildButtonsFromForm(form), buttons)
})

test('mapping conversion stays sparse and rejects controls outside the color grid', () => {
  const form = buildFormFromButtons({
    'p1.button8': { color: '#111111' },
    'p4.button4': { color: '#444444' },
    'p1.start': { color: '#aaaaaa' },
    'mouse.left': { color: '#bbbbbb' },
    'p3.button5': { color: '#cccccc' },
    'p5.button1': { color: '#dddddd' },
  })

  assert.deepEqual(form, {
    p1_button8: '#111111',
    p4_button4: '#444444',
  })
  assert.deepEqual(buildButtonsFromForm({
    ...form,
    p2_button9: '#999999',
    p5_button1: '#555555',
  }), {
    'p1.button8': { color: '#111111' },
    'p4.button4': { color: '#444444' },
  })
})

test('LEDBlinkyPanel uses the shared mapping bridge and one visible preview surface', () => {
  assert.match(panel, /buildButtonsFromForm,[\s\S]*buildFormFromButtons,[\s\S]*extractButtonsFromPayload/)
  assert.match(
    panel,
    /const colors = panel\.design\.hasChanges[\s\S]{0,100}\? \{ \.\.\.panel\.IDLE_COLORS, \.\.\.panel\.design\.customColors \}[\s\S]{0,60}: panel\.resolvedColors/
  )
  assert.match(
    panel,
    /const currentButtons = useMemo\([\s\S]{0,120}buildButtons\(editorColors, playerCount\)/
  )
  assert.match(
    panel,
    /const runtimeVisibleColors = useMemo\([\s\S]{0,300}panel\.resolvedColors[\s\S]{0,300}\[includeTrackball, panel\.resolvedColors\]/
  )
  assert.match(
    panel,
    /const runtimeVisibleButtons = useMemo\([\s\S]{0,120}buildButtons\(runtimeVisibleColors, playerCount\)/
  )
  assert.match(
    panel,
    /const mappingPreviewColors = useMemo\([\s\S]{0,120}colorsFromButtons\(runtimeVisibleButtons\)[\s\S]{0,80}\[runtimeVisibleButtons\]/
  )
  assert.ok(
    panel.indexOf('const runtimeVisibleButtons = useMemo(')
      < panel.indexOf('const mappingPreviewColors = useMemo('),
    'the authoritative runtime button set must exist before the visible idle preview is derived'
  )
  assert.doesNotMatch(panel, /colorsFromButtons\(buildButtonsFromForm\(mappingForm\)\)/)
  assert.match(panel, /setMappingForm\(buildFormFromButtons\(currentButtons\)\)/)
  assert.match(panel, /designerButtons=\{currentButtons\}/)
  assert.match(
    panel,
    /renderState\.mode === 'design' \|\| renderState\.mode === 'preview-design'\) return editorColors/
  )
  assert.match(panel, /colors: mappingPreviewColors,[\s\S]*draftId: 'visible_idle_v1'/)
  assert.match(panel, /buttonColors=\{previewButtonColors\}/)
  assert.equal((panel.match(/<ButtonVisualizer/g) || []).length, 1)
  assert.match(panel, /const BLINKY_ADVANCED_TABS_ENABLED = false/)
  assert.doesNotMatch(panel, /from '\.\/RealtimeControlTab'/)
  assert.doesNotMatch(panel, /TABS\.filter\(tab => tab\.id === 'realtime'\)\.map/)
  assert.doesNotMatch(panel, /const buildButtonsFromForm =/)
  assert.doesNotMatch(panel, /const buildFormFromButtons =/)
})
