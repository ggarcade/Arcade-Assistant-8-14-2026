/**
 * Shared voice timeout contract.
 *
 * Dewey and Vicky use useGemSpeech directly. This pins the client/gateway
 * handshake that prevents one overlong MediaRecorder session from producing
 * duplicate user-visible STT failures.
 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from '@jest/globals'

const __filename = fileURLToPath(import.meta.url)
const repoRoot = path.resolve(path.dirname(__filename), '..', '..')
const hookSource = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'src', 'hooks', 'useGemSpeech.js'),
  'utf8',
)
const gatewayAudioSource = fs.readFileSync(
  path.join(repoRoot, 'gateway', 'ws', 'audio.js'),
  'utf8',
)

describe('shared useGemSpeech voice timeout contracts', () => {
  it('stops Dewey/Vicky recordings before the gateway hard limit', () => {
    expect(hookSource).toContain('const DEFAULT_MAX_RECORDING_MS = 28000')
    expect(hookSource).toContain('maxRecordingMs = DEFAULT_MAX_RECORDING_MS')
    expect(hookSource).toContain('const maxRecordingTimerRef = useRef(null)')
    expect(hookSource).toContain('const clearMaxRecordingTimer = useCallback')
    expect(hookSource).toContain('Max recording window reached; stopping before gateway rejects audio')
    expect(hookSource).toContain('stopRecordingRef.current()')
  })

  it('reports one terminal STT result and stops stale browser capture', () => {
    expect(hookSource).toContain('const terminalResultHandledRef = useRef(false)')
    expect(hookSource).toContain('terminalResultHandledRef.current = false')
    expect(hookSource).toContain('Duplicate terminal transcription ignored')
    expect(hookSource).toContain('A gateway terminal result means the session is over')
    expect(hookSource).toContain("if (code === 'AUDIO_TOO_LONG')")
    expect(hookSource).toContain('Recording ran past the voice limit')
  })

  it('keeps the gateway from recreating rejected sessions from late chunks', () => {
    expect(gatewayAudioSource).toContain('STT_MAX_MS || 30000')
    expect(gatewayAudioSource).toContain('STT_MAX_AUDIO_BYTES || 8 * 1024 * 1024')
    expect(gatewayAudioSource).toContain('const rejectedSessions = new Map()')
    expect(gatewayAudioSource).toContain('After AUDIO_TOO_LONG, MediaRecorder can still emit trailing chunks')
    expect(gatewayAudioSource).toContain('rejectedSessions.set(connectionId')
    expect(gatewayAudioSource).toContain('Stop recording acknowledged after rejected session')
    expect(gatewayAudioSource).toContain('rejectedSessions.delete(connectionId)')
  })
})
