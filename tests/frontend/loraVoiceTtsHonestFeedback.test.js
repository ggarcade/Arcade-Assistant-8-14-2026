/**
 * LORA-12 R1 honest feedback contract.
 *
 * TEST STYLE NOTE: The existing LoRa frontend tests are source-contract pins,
 * not mounted React tests. These assertions pin the R1 failure-surface shape so
 * the cabinet cannot regress to "Listening..." or dead TTS with no durable clue.
 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from '@jest/globals'

const __filename = fileURLToPath(import.meta.url)
const repoRoot = path.resolve(path.dirname(__filename), '..', '..')
const voiceHookSource = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'src', 'panels', 'launchbox', 'hooks', 'useVoiceRecording.js'),
  'utf8',
)
const launchBoxPanelSource = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'src', 'panels', 'launchbox', 'LaunchBoxPanel.jsx'),
  'utf8',
)

describe('LORA-12 R1: voice and TTS honest feedback', () => {
  it('defines bounded MediaRecorder fallback timers', () => {
    expect(voiceHookSource).toContain('const FALLBACK_NO_SPEECH_HINT_MS = 6000')
    expect(voiceHookSource).toContain('const FALLBACK_MAX_RECORDING_MS = 18000')
    expect(voiceHookSource).toContain('const FALLBACK_TRANSCRIPT_RESPONSE_TIMEOUT_MS = 12000')
    expect(voiceHookSource).toContain('const FALLBACK_SILENCE_DURATION_MS = 350')
    expect(voiceHookSource).toContain('const FALLBACK_POST_SPEECH_AUTO_SEND_MS = 900')
    expect(voiceHookSource).toContain('const noSpeechHintTimerRef = useRef(null)')
    expect(voiceHookSource).toContain('const maxRecordingTimerRef = useRef(null)')
    expect(voiceHookSource).toContain('const postSpeechFinalizeTimerRef = useRef(null)')
    expect(voiceHookSource).toContain('const transcriptionWatchdogTimerRef = useRef(null)')
  })

  it('clears all R1 timers from named cleanup helpers', () => {
    expect(voiceHookSource).toContain('const clearFallbackDeadAirTimers = useCallback')
    expect(voiceHookSource).toContain('clearVoiceTimer(noSpeechHintTimerRef)')
    expect(voiceHookSource).toContain('clearVoiceTimer(maxRecordingTimerRef)')
    expect(voiceHookSource).toContain('clearVoiceTimer(postSpeechFinalizeTimerRef)')
    expect(voiceHookSource).toContain('const clearTranscriptionWatchdog = useCallback')
    expect(voiceHookSource).toContain('clearVoiceTimer(transcriptionWatchdogTimerRef)')
    expect(voiceHookSource).toContain('clearTranscriptionWatchdog()')
  })

  it('finalizes fallback recording when VAD hears no confident speech', () => {
    expect(voiceHookSource).toContain('const finalizeFallbackRecording = (reason, options = {}) => {')
    expect(voiceHookSource).toContain("finalizeFallbackRecording('no_speech_gate_timeout'")
    expect(voiceHookSource).toContain("showToast(options.toast, 4500)")
    expect(voiceHookSource).not.toContain("message: 'LoRa is sending what I heard now so the microphone does not stay open.'")
    expect(voiceHookSource).not.toContain('Speak closer to the mic or press the mic button again to cancel.')
    expect(voiceHookSource).toContain('fallbackSpeechDetectedRef.current = true')
    expect(voiceHookSource).toContain('clearVoiceTimer(noSpeechHintTimerRef)')
  })

  it('uses adaptive fallback VAD thresholds instead of one hard cabinet-mic gate', () => {
    expect(voiceHookSource).toContain('const FALLBACK_MIN_SPEECH_VOLUME = 4')
    expect(voiceHookSource).toContain('const FALLBACK_SPEECH_ABOVE_FLOOR = 3')
    expect(voiceHookSource).toContain('const fallbackVolumeStats = {')
    expect(voiceHookSource).toContain('const getAdaptiveSpeechGate = () => {')
    expect(voiceHookSource).toContain('Math.ceil(ambientFloor + FALLBACK_SPEECH_ABOVE_FLOOR)')
    expect(voiceHookSource).toContain('const getAdaptiveSilenceThreshold = () => {')
    expect(voiceHookSource).not.toContain('const SPEECH_GATE = 8')
    expect(voiceHookSource).not.toContain('const SILENCE_THRESHOLD = 6')
  })

  it('has a bounded post-speech finalize path when room noise hides silence', () => {
    expect(voiceHookSource).toContain('postSpeechFinalizeTimerRef.current = window.setTimeout')
    expect(voiceHookSource).toContain("finalizeFallbackRecording('post_speech_window_elapsed'")
    expect(voiceHookSource).toContain("finalizeFallbackRecording('silence_after_speech')")
    expect(voiceHookSource).toContain('peakVolume: fallbackVolumeStats.peakVolume')
    expect(voiceHookSource).toContain('chunkCount: chunkSequenceRef.current || 0')
  })

  it('flushes sequenced fallback audio chunks before requesting transcription', () => {
    expect(voiceHookSource).toContain('const arrayBufferToBase64 = (buffer) => {')
    expect(voiceHookSource).toContain('const pendingVoiceChunkPromisesRef = useRef(new Set())')
    expect(voiceHookSource).toContain('const voiceStopSignalPendingRef = useRef(false)')
    expect(voiceHookSource).toContain("sendVoiceMessage({ type: 'audio_chunk', chunk, data: chunk, sequence })")
    expect(voiceHookSource).toContain('recorder.onstop = async () => {')
    expect(voiceHookSource).toContain('await Promise.allSettled(pendingChunks)')
    expect(voiceHookSource).toContain('requestGatewayTranscription(silentStop)')
    expect(voiceHookSource).not.toContain('ws.send(event.data)')
  })

  it('finalizes long fallback recordings and watches for missing transcript responses', () => {
    expect(voiceHookSource).not.toContain("message: 'LoRa is sending what I heard now so the microphone does not stay open.'")
    expect(voiceHookSource).toContain("finalizeFallbackRecording('max_recording_window'")
    expect(voiceHookSource).toContain('stopVoiceRecording()')
    expect(voiceHookSource).toContain("console.error('[LaunchBox Voice] Transcription response timed out after stop_recording')")
    expect(voiceHookSource).toContain("addMessage('LoRa stopped recording, but the voice service did not return text.")
    expect(voiceHookSource).toContain("showToast('Voice transcription timed out.', 4500)")
  })

  it('has explicit NO_AUDIO user feedback instead of generic STT failure copy', () => {
    expect(voiceHookSource).toContain("if (payload.code === 'NO_AUDIO')")
    expect(voiceHookSource).toContain("addMessage('LoRa did not receive microphone audio. Check the cabinet mic input level, move closer, and try again.', 'assistant')")
    expect(voiceHookSource).toContain("showToast('No microphone audio received.', 4500)")
  })

  it('keeps overlong recordings visible and clears the transcript watchdog', () => {
    expect(voiceHookSource).toContain("if (payload.code === 'AUDIO_TOO_LONG')")
    expect(voiceHookSource).toContain("addMessage('LoRa received a recording that was too long to transcribe. Try a shorter phrase.', 'assistant')")
    expect(voiceHookSource).toContain("showToast('Recording too long - try a shorter phrase.', 4500)")
    expect(voiceHookSource).toContain('clearTranscriptionWatchdog()')
  })

  it('uses TTS diagnostics and code-specific durable LoRa voice messages', () => {
    expect(launchBoxPanelSource).toContain("import { getTtsDiagnostics, speakAsLora, stopSpeaking } from '../../services/ttsClient'")
    expect(launchBoxPanelSource).toContain('const buildLoraVoiceFailureCopy = (err, diagnostics = null) => {')
    expect(launchBoxPanelSource).toContain("if (code === 'TTS_CIRCUIT_OPEN')")
    expect(launchBoxPanelSource).toContain("if (code === 'NOT_CONFIGURED' || code === 'TTS_NOT_CONFIGURED')")
    expect(launchBoxPanelSource).toContain("if (code === 'TTS_PROVIDER_ERROR')")
    expect(launchBoxPanelSource).toContain("if (code === 'TTS_PLAYBACK_FAILED')")
    expect(launchBoxPanelSource).toContain("if (code === 'TTS_REQUEST_FAILED')")
    expect(launchBoxPanelSource).toContain("addMessage(copy.assistant, 'assistant')")
    expect(launchBoxPanelSource).toContain('showToast(copy.toast, 4500)')
  })

  it('documents non-obvious R1 timer and durable-notice decisions', () => {
    const voiceWhy = voiceHookSource.match(/WHY\(LORA-12 R1\)/g) || []
    const panelWhy = launchBoxPanelSource.match(/WHY\(LORA-12 R1\)/g) || []
    expect(voiceWhy.length).toBeGreaterThanOrEqual(3)
    expect(panelWhy.length).toBeGreaterThanOrEqual(2)
  })
})
