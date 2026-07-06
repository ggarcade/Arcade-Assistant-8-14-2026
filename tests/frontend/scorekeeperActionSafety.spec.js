import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import {
  SAM_ACTION_CLASSIFICATIONS,
  classifySamFreeformIntent,
  normalizeSamAIAction,
} from '../../frontend/src/panels/scorekeeper/samActionSafety.js'

const rootDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const panelSource = fs.readFileSync(
  path.join(rootDir, 'frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx'),
  'utf8'
)
const samVoiceSource = fs.readFileSync(
  path.join(rootDir, 'frontend/src/panels/scorekeeper/useSamVoice.js'),
  'utf8'
)
const samKnowledge = fs.readFileSync(
  path.join(rootDir, 'prompts/sam_knowledge.md'),
  'utf8'
)

describe('ScoreKeeper Sam action safety', () => {
  test('unknown Sam AI action is rejected as a no-op', () => {
    const result = normalizeSamAIAction({ action: 'factory_reset', target: 'scorekeeper' })

    expect(result.ok).toBe(false)
    expect(result.classification).toBe(SAM_ACTION_CLASSIFICATIONS.DISALLOWED)
    expect(result.message).toContain('No changes were made')
  })

  test('malformed Sam AI action payload is rejected as a no-op', () => {
    expect(normalizeSamAIAction(null).ok).toBe(false)
    expect(normalizeSamAIAction({ payload: { target: 'scorekeeper' } }).ok).toBe(false)
  })

  test('voice transcript auto-sends through chat path without auto-clicking execute', () => {
    expect(samVoiceSource).toContain("submitChatMessageRef.current?.(transcript, { source: 'voice', sessionId })")
    expect(samVoiceSource).toContain('lastAutoSentTranscriptRef')
    expect(samVoiceSource).toContain('voiceAutoSendInFlightRef')
    expect(panelSource).toContain('useSamVoice')
    expect(panelSource).not.toContain("document.querySelector('.panel-chat-sidebar .execute-btn')?.click()")
  })

  test('score-changing chat intent requires preview/apply instead of direct write', () => {
    const result = classifySamFreeformIntent('Log score 41000 points for 1942')

    expect(result).toMatchObject({
      ok: true,
      type: 'score_submit',
      classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_PREVIEW,
      confirmable: false,
    })
    expect(panelSource).toContain('handleManualScorePreview')
    expect(panelSource).toContain('handleManualScoreApply')
  })

  test('instructional tournament questions do not queue or create actions', () => {
    expect(classifySamFreeformIntent('How do I start a tournament?')).toBeNull()
    expect(classifySamFreeformIntent('If I want to start a tournament how would I do that?')).toBeNull()
    expect(classifySamFreeformIntent('Can you explain how tournaments work?')).toBeNull()
    expect(classifySamFreeformIntent('What happens if I start a tournament?')).toBeNull()
  })

  test('incomplete voice-style fragments do not queue actions', () => {
    expect(classifySamFreeformIntent('So if I were to')).toBeNull()
    expect(classifySamFreeformIntent('If I wanted to start a tournament')).toBeNull()
    expect(classifySamFreeformIntent('Can I')).toBeNull()
    expect(classifySamFreeformIntent('What if')).toBeNull()
  })

  test('explicit tournament, undo, and restore intents require explicit confirmation', () => {
    expect(classifySamFreeformIntent('Reset the tournament')).toMatchObject({
      type: 'reset_tournament',
      classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM,
      confirmable: true,
    })
    expect(classifySamFreeformIntent('Create a new tournament bracket')).toMatchObject({
      type: 'create_tournament',
      classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM,
      confirmable: true,
    })
    expect(classifySamFreeformIntent('Undo the last scorekeeper change')).toMatchObject({
      type: 'undo_scorekeeper',
      classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM,
      confirmable: true,
    })
    expect(classifySamFreeformIntent('Restore the scorekeeper backup')).toMatchObject({
      type: 'restore_scorekeeper',
      classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM,
      confirmable: true,
    })
  })

  test('explicit tournament create still follows guarded confirmation', () => {
    expect(classifySamFreeformIntent('Create an 8-player tournament')).toMatchObject({
      type: 'create_tournament',
      classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM,
      confirmable: true,
    })
    expect(classifySamFreeformIntent('Start a tournament with 8 players')).toMatchObject({
      type: 'create_tournament',
      classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM,
      confirmable: true,
    })
  })

  test('safe view-only actions can still switch Sam view', () => {
    expect(classifySamFreeformIntent('Show tournament view')).toMatchObject({
      type: 'switch_view',
      classification: SAM_ACTION_CLASSIFICATIONS.VIEW_ONLY,
      payload: { view: 'tournament' },
    })
    expect(classifySamFreeformIntent('Open leaderboard')).toMatchObject({
      type: 'switch_view',
      classification: SAM_ACTION_CLASSIFICATIONS.VIEW_ONLY,
      payload: { view: 'highscores' },
    })
  })

  test('Sam no longer executes AI response text as tournament create or reset', () => {
    expect(panelSource).toContain('normalizeSamAIAction(rawAction)')
    expect(panelSource).toContain('samActionIntent')
    expect(panelSource).not.toContain('setTimeout(() => createCustomBracket(), 500)')
    expect(panelSource).not.toContain("processCommand('reset')")
  })

  test('Sam chat request caps outgoing history before backend call', () => {
    expect(panelSource).toContain('const SAM_CHAT_HISTORY_LIMIT = 12')
    expect(panelSource).toContain('const recentChatHistory = chatMessages')
    expect(panelSource).toContain('.slice(-(SAM_CHAT_HISTORY_LIMIT - 1))')
    expect(panelSource).toContain("{ role: 'user', content: userMessage }")
  })

  test('Sam score-reading prompt avoids broad automatic capture claims', () => {
    expect(samKnowledge).toContain('My reliable source of truth is the local ScoreKeeper data')
    expect(samKnowledge).toContain('Do not say "I primarily watch all MAME .hi files"')
    expect(samKnowledge).toContain('Do not claim `hi2txt.exe`, MAME Lua, OCR, or any platform strategy path is active')
    expect(samKnowledge).toContain('Strategy resolver defaults in the current code. These are not proof')
  })
})
