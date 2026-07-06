import { describe, expect, it } from '@jest/globals'
import {
  shouldArmOverlayVoiceOnReveal,
  shouldDisarmOverlayVoiceOnHide,
} from '../../frontend/src/panels/dewey/deweyOverlayVoiceArm.js'

const READY_TO_ARM = {
  isOverlayMode: true,
  voiceEnabled: true,
  speechSupported: true,
  wsConnected: true,
  isRecording: false,
  voiceInputState: 'idle',
  isDeweyResponding: false,
}

describe('dewey overlay voice arm/disarm helpers', () => {
  it('arms voice capture for an overlay reveal when voice is ready', () => {
    expect(shouldArmOverlayVoiceOnReveal(READY_TO_ARM)).toBe(true)
  })

  it('does not arm outside overlay mode or while capture cannot safely start', () => {
    expect(shouldArmOverlayVoiceOnReveal({ ...READY_TO_ARM, isOverlayMode: false })).toBe(false)
    expect(shouldArmOverlayVoiceOnReveal({ ...READY_TO_ARM, wsConnected: false })).toBe(false)
    expect(shouldArmOverlayVoiceOnReveal({ ...READY_TO_ARM, isRecording: true })).toBe(false)
    expect(shouldArmOverlayVoiceOnReveal({ ...READY_TO_ARM, voiceInputState: 'transcribing' })).toBe(false)
    expect(shouldArmOverlayVoiceOnReveal({ ...READY_TO_ARM, isDeweyResponding: true })).toBe(false)
  })

  it('disarms active overlay capture on hide', () => {
    expect(shouldDisarmOverlayVoiceOnHide({
      isOverlayMode: true,
      isRecording: true,
      voiceInputState: 'listening',
      autoArmActive: false,
    })).toBe(true)
    expect(shouldDisarmOverlayVoiceOnHide({
      isOverlayMode: true,
      isRecording: false,
      voiceInputState: 'idle',
      autoArmActive: true,
    })).toBe(true)
  })

  it('does not disarm browser-tab mode', () => {
    expect(shouldDisarmOverlayVoiceOnHide({
      isOverlayMode: false,
      isRecording: true,
      voiceInputState: 'listening',
      autoArmActive: true,
    })).toBe(false)
  })
})
