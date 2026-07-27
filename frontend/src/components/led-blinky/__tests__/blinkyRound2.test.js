import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const panel = readFileSync(new URL('../LEDBlinkyPanelNew.jsx', import.meta.url), 'utf8')
const context = readFileSync(new URL('../blinkyContextAssembler.js', import.meta.url), 'utf8')
const profileSelector = readFileSync(new URL('../UserProfileSelector.jsx', import.meta.url), 'utf8')
const hook = readFileSync(new URL('../../../hooks/useLEDGameBindings.js', import.meta.url), 'utf8')
const client = readFileSync(new URL('../../../services/ledBlinkyClient.js', import.meta.url), 'utf8')

test('Blinky context carries game, active panel profile, Natural Fit, and player count', () => {
  assert.match(context, /managerStatus\?\.current_selection/)
  assert.match(context, /pending_selection_record/)
  assert.match(context, /last_selection/)
  assert.match(context, /activeUserProfile/)
  assert.match(context, /natural-fit\/status/)
  assert.match(context, /cabinet: \{ playerCount:/)
  assert.match(panel, /activeUserProfile/)
  assert.match(profileSelector, /getLEDUserProfile/)
})

test('profile scoped game permanence is a preview then confirmed publish', () => {
  assert.match(client, /user_profile_id: userProfileId/)
  assert.match(client, /preview_id: previewId/)
  assert.match(client, /confirmed: true/)
  assert.match(hook, /bindingPreviewId/)
  assert.match(hook, /clearPreviewId/)
  assert.match(panel, /led\.design\.commercial\.publish/)
  assert.match(panel, /previewBlinkyDesignPublication/)
  assert.match(panel, /applyBlinkyDesignPublication/)
  assert.doesNotMatch(panel, /led\.design\.preference\.apply/)
  assert.doesNotMatch(panel, /saveBlinkyDesignPreference/)
  assert.match(panel, /rememberGamePreview\?\.preview_id/)
  assert.match(panel, /buildGameDesignProfileName\(targetGame, profileName, activeUserProfile\.id\)/)
})

test('Round 2 discovery chips and playbook/platform dispatch are visible', () => {
  for (const label of [
    'Light Galaga my way',
    'Sunset mode',
    'Why is button 5 dark?',
    'Run technician playbook',
    'Remember this game',
    'Natural Fit status',
  ]) {
    assert.match(panel, new RegExp(label.replace(/[?]/g, '\\?')))
  }
  assert.match(panel, /led\.technician_playbook/)
  assert.match(panel, /led\.platform_scheme\.read/)
  assert.match(panel, /led\.platform_scheme\.apply/)
  assert.match(client, /diagnostics\/playbook/)
  assert.match(client, /platform-scheme\/preview/)
  assert.match(client, /platform-scheme\/apply/)
})

test('new mutation results use descriptive copy', () => {
  assert.match(panel, /published to commercial LEDBlinky/)
  assert.match(panel, /Platform lighting was published/)
  assert.doesNotMatch(panel, /message:\s*['"]OK['"]/) 
})
