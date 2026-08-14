/**
 * @jest-environment jsdom
 */

/**
 * Regression coverage for Wizard voice capture.
 *
 * Runs with the repo's Jest command and uses source assertions to avoid adding
 * browser MediaRecorder mocks to the test stack:
 *   npm test -- frontend/src/panels/console-wizard/__tests__/wizardVoiceCapture.test.js
 */

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, jest } from '@jest/globals';

const ttsSpeakMock = jest.fn();
const stopTtsMock = jest.fn();

jest.unstable_mockModule('../../../services/ttsClient.js', () => ({
  speak: ttsSpeakMock,
  stopSpeaking: stopTtsMock,
}));

const { useWizardVoice } = await import('../useWizardVoice.js');
const { useWizardGamepadDiagnostics } = await import('../useWizardGamepadDiagnostics.js');

function readSource(fileName) {
  return readFileSync(new URL(`../${fileName}`, import.meta.url), 'utf8');
}

function readKitSource(fileName) {
  return readFileSync(new URL(`../../_kit/${fileName}`, import.meta.url), 'utf8');
}

test('Wiz-owned mic handler is preferred over the shared gateway mic', () => {
  const sidebarSource = readKitSource('EngineeringBaySidebar.jsx');
  assert.match(
    sidebarSource,
    /const activeMicHandlers = micHandlers \|\| defaultMic;/,
    'EngineeringBaySidebar must use Wizard micHandlers before its shared /ws/audio handler',
  );
  assert.doesNotMatch(
    sidebarSource,
    /startListeningRef\.current\?\.\(\)/,
    'EngineeringBaySidebar must not retain a competing Web Speech listener',
  );
});

test('Wizard voice recorder tolerates natural pauses before auto-stop', () => {
  const panelSource = readSource('useWizardVoice.js');

  assert.match(panelSource, /const WIZ_VOICE_MIN_CAPTURE_MS = 2500;/);
  assert.match(panelSource, /const WIZ_VOICE_SILENCE_DURATION_MS = 3500;/);
  assert.match(panelSource, /const WIZ_VOICE_HARD_STOP_MS = 20000;/);
  assert.match(panelSource, /const WIZ_VOICE_SILENCE_THRESHOLD = 0\.006;/);
  assert.match(
    panelSource,
    /elapsed > WIZ_VOICE_MIN_CAPTURE_MS && silenceMs > WIZ_VOICE_SILENCE_DURATION_MS/,
    'auto-stop must require both minimum capture time and a longer silence window',
  );
});

test('Wizard voice stop waits for pending chunks before final transcription signal', () => {
  const panelSource = readSource('useWizardVoice.js');

  assert.match(panelSource, /pendingVoiceChunkPromisesRef = useRef\(new Set\(\)\)/);
  assert.match(panelSource, /recorder\.onstop = async \(\) =>/);
  assert.match(panelSource, /await Promise\.allSettled\(pendingChunks\);/);
  assert.match(
    panelSource,
    /sendVoiceMessage\(\{ type: 'stop_recording', lastSequence: chunkSequenceRef\.current \}\);/,
    'stop_recording must include the last emitted chunk sequence',
  );
  assert.doesNotMatch(
    panelSource,
    /sendVoiceMessage\(\{ type: 'stop_recording' \}\);/,
    'stopVoiceRecording must not finalize STT before MediaRecorder emits its final dataavailable chunk',
  );
});

test('Wizard microphone transcripts are explicitly marked as voice turns', () => {
  const panelSource = readSource('useWizardVoice.js');

  assert.match(
    panelSource,
    /wizSendRef\.current\(text, \{ turnMode: 'voice' \}\)/,
    'the authoritative backend voice-write guard depends on the microphone path carrying x-turn-mode=voice',
  );
});

const spokenOutcome = Object.freeze({
  status: 'spoken',
  code: 'TTS_SPOKEN',
  message: 'Voice guidance played',
});

const cancelledOutcome = Object.freeze({
  status: 'cancelled',
  code: 'TTS_CANCELLED',
  message: 'Voice guidance was cancelled',
});

const deferred = () => {
  let resolve;
  const promise = new Promise((resolvePromise) => {
    resolve = resolvePromise;
  });
  return { promise, resolve };
};

describe('Wiz speech coordinator', () => {
  let container;
  let currentHook;
  let root;
  let showVoiceToast;

  function Harness() {
    currentHook = useWizardVoice({
      wizSendRef: { current: jest.fn() },
      setChatOpen: jest.fn(),
      setChatInitialMessages: jest.fn(),
      showVoiceToast,
    });
    return null;
  }

  beforeEach(async () => {
    globalThis.IS_REACT_ACT_ENVIRONMENT = true;
    ttsSpeakMock.mockReset();
    stopTtsMock.mockReset();
    ttsSpeakMock.mockResolvedValue(spokenOutcome);
    showVoiceToast = jest.fn();
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);
    await act(async () => {
      root.render(React.createElement(Harness));
    });
  });

  afterEach(async () => {
    await act(async () => {
      root.unmount();
    });
    container.remove();
    delete globalThis.IS_REACT_ACT_ENVIRONMENT;
  });

  test('keeps playback failures visible until current Wiz playback succeeds', async () => {
    ttsSpeakMock
      .mockResolvedValueOnce({
        status: 'provider_failed',
        code: 'TTS_PROVIDER_ERROR',
        message: 'provider detail must not be shown',
      })
      .mockResolvedValueOnce(cancelledOutcome)
      .mockResolvedValueOnce(spokenOutcome);

    let outcome;
    await act(async () => {
      outcome = await currentHook.speechCoordinator.speakText('Check your controller.', {
        owner: 'wiz-chat',
      });
    });

    expect(outcome.status).toBe('provider_failed');
    expect(currentHook.speechCoordinator.speechWarning).toBe(
      'Voice guidance is unavailable. Your controller and emulator settings were not affected.',
    );
    expect(showVoiceToast).toHaveBeenCalledWith(
      'Voice guidance is unavailable. Your controller and emulator settings were not affected.',
    );

    await act(async () => {
      await currentHook.speechCoordinator.speakText('Check your controller.', {
        owner: 'wiz-chat',
      });
    });
    expect(currentHook.speechCoordinator.speechWarning).not.toBe('');

    await act(async () => {
      await currentHook.speechCoordinator.speakText('Check your controller.', {
        owner: 'wiz-chat',
      });
    });
    expect(currentHook.speechCoordinator.speechWarning).toBe('');
  });

  test('ignores a stale failure after a newer phrase succeeds', async () => {
    const stale = deferred();
    ttsSpeakMock
      .mockImplementationOnce(() => stale.promise)
      .mockResolvedValueOnce(spokenOutcome);

    let staleRequest;
    await act(async () => {
      staleRequest = currentHook.speechCoordinator.speakText('Old diagnostic prompt.', {
        owner: 'wiz-gamepad-diagnostic',
      });
      await Promise.resolve();
    });

    await act(async () => {
      await currentHook.speechCoordinator.speakText('Current chat response.', {
        owner: 'wiz-chat',
      });
    });

    stale.resolve({
      status: 'playback_failed',
      code: 'TTS_PLAYBACK_FAILED',
      message: 'stale failure',
    });
    await act(async () => {
      await staleRequest;
    });

    expect(currentHook.speechCoordinator.speechWarning).toBe('');
    expect(showVoiceToast).not.toHaveBeenCalled();
  });

  test('supports owner-aware stop without cancelling a newer owner', async () => {
    const pending = deferred();
    ttsSpeakMock.mockImplementationOnce(() => pending.promise);
    const diagnosticToken = Symbol('diagnostic-request');

    let speechRequest;
    await act(async () => {
      speechRequest = currentHook.speechCoordinator.speakText('Listening for A.', {
        owner: 'wiz-gamepad-diagnostic',
        requestToken: diagnosticToken,
      });
      await Promise.resolve();
    });

    expect(currentHook.speechCoordinator.stopSpeaking('wiz-chat', Symbol('chat-request'))).toBe(false);
    expect(stopTtsMock).not.toHaveBeenCalled();
    expect(currentHook.speechCoordinator.stopSpeaking('wiz-gamepad-diagnostic', diagnosticToken)).toBe(true);
    expect(stopTtsMock).toHaveBeenCalledTimes(1);

    pending.resolve(cancelledOutcome);
    await act(async () => {
      await speechRequest;
    });
  });

  test('a stale same-owner cleanup cannot cancel the newer request', async () => {
    const first = deferred();
    const second = deferred();
    const firstToken = Symbol('diagnostic-a');
    const secondToken = Symbol('diagnostic-b');
    ttsSpeakMock
      .mockImplementationOnce(() => first.promise)
      .mockImplementationOnce(() => second.promise);

    let firstRequest;
    let secondRequest;
    await act(async () => {
      firstRequest = currentHook.speechCoordinator.speakText('First diagnostic.', {
        owner: 'wiz-gamepad-diagnostic',
        requestToken: firstToken,
      });
      await Promise.resolve();
      secondRequest = currentHook.speechCoordinator.speakText('Second diagnostic.', {
        owner: 'wiz-gamepad-diagnostic',
        requestToken: secondToken,
      });
      await Promise.resolve();
    });

    expect(currentHook.speechCoordinator.stopSpeaking('wiz-gamepad-diagnostic', firstToken)).toBe(false);
    expect(stopTtsMock).not.toHaveBeenCalled();
    expect(currentHook.speechCoordinator.stopSpeaking('wiz-gamepad-diagnostic', secondToken)).toBe(true);
    expect(stopTtsMock).toHaveBeenCalledTimes(1);

    first.resolve(cancelledOutcome);
    second.resolve(cancelledOutcome);
    await act(async () => {
      await Promise.all([firstRequest, secondRequest]);
    });
  });

  test('redacts exceptional provider details from the coordinator log and warning', async () => {
    const providerError = new Error('narration and credential detail must stay private');
    providerError.code = 'SK_LIVE_SECRET123';
    const warnSpy = jest.spyOn(console, 'warn').mockImplementation(() => {});
    ttsSpeakMock.mockRejectedValueOnce(providerError);

    let outcome;
    await act(async () => {
      outcome = await currentHook.speechCoordinator.speakText('Private narration.', {
        owner: 'wiz-chat',
      });
    });

    expect(outcome).toMatchObject({
      status: 'provider_failed',
      code: 'TTS_UNEXPECTED_FAILURE',
    });
    expect(JSON.stringify(warnSpy.mock.calls)).not.toContain('SK_LIVE_SECRET123');
    expect(JSON.stringify(warnSpy.mock.calls)).not.toContain('Private narration.');
    expect(currentHook.speechCoordinator.speechWarning).toBe(
      'Voice guidance is unavailable. Your controller and emulator settings were not affected.',
    );
    warnSpy.mockRestore();
  });

  test('never logs or displays raw STT gateway payload fields', () => {
    const panelSource = readSource('useWizardVoice.js');
    const secretSentinels = ['api_key', 'authorization', 'msg.message', 'msg.detail'];

    assert.doesNotMatch(panelSource, /console\.warn\([^\n]*payload\)/);
    assert.doesNotMatch(panelSource, /console\.error\([^\n]*,\s*msg\)/);
    assert.doesNotMatch(panelSource, /Voice socket parse error',\s*err/);
    secretSentinels.forEach((sentinel) => {
      assert.doesNotMatch(
        panelSource,
        new RegExp(`surfaceInputWarning\\([^\\n]*${sentinel.replace('.', '\\.')}`),
      );
    });
    assert.match(panelSource, /code: 'STT_TRANSCRIPTION_ERROR'/);
    assert.match(panelSource, /code: 'STT_GATEWAY_ERROR'/);
    assert.match(panelSource, /code: 'STT_PAYLOAD_PARSE_ERROR'/);
  });

  test('replays explicitly, and mute stops without clearing warning or auto-replaying', async () => {
    await act(async () => {
      await currentHook.speechCoordinator.speakText('Press Start now.', { owner: 'wiz-chat' });
    });
    await act(async () => {
      await currentHook.speechCoordinator.replayVoice();
    });

    expect(ttsSpeakMock).toHaveBeenLastCalledWith(
      'Press Start now.',
      expect.objectContaining({
        allowRapidRepeat: true,
        muted: false,
        voice_profile: 'wiz',
      }),
    );

    await act(async () => {
      currentHook.speechCoordinator.toggleGuidanceMuted();
    });
    expect(currentHook.speechCoordinator.guidanceMuted).toBe(true);
    expect(stopTtsMock).toHaveBeenCalled();

    ttsSpeakMock.mockResolvedValueOnce({
      status: 'muted',
      code: 'TTS_MUTED',
      message: 'Voice guidance is muted',
    });
    await act(async () => {
      await currentHook.speechCoordinator.speakText('Muted phrase.', { owner: 'wiz-chat' });
    });
    expect(ttsSpeakMock).toHaveBeenLastCalledWith(
      'Muted phrase.',
      expect.objectContaining({ muted: true, voice_profile: 'wiz' }),
    );
  });
});

test('Wiz sidebar and diagnostics have no direct voice-provider bypass', () => {
  const sidebarSource = readKitSource('EngineeringBaySidebar.jsx');
  const diagnosticsSource = readSource('useWizardGamepadDiagnostics.js');

  assert.match(sidebarSource, /const WIZ_CHAT_SPEECH_OWNER = 'wiz-chat';/);
  assert.match(sidebarSource, /const WIZ_DIAGNOSIS_SPEECH_OWNER = 'wiz-diagnosis';/);
  assert.match(sidebarSource, /const coordinatorSpeakText = speechCoordinator\?\.speakText;/);
  assert.match(sidebarSource, /ttsSpeak: speakDiagnosisText,/);
  assert.match(sidebarSource, /ttsStop: stopDiagnosisSpeech,/);
  assert.match(sidebarSource, /return await speak\(text, ttsOptions\);/);
  assert.match(
    sidebarSource,
    /Voice guidance is unavailable\. Your controller and emulator settings were not affected\./,
  );
  assert.doesNotMatch(sidebarSource, /ttsSpeak: speak,/);
  assert.doesNotMatch(sidebarSource, /ttsStop: stopSpeaking,/);
  assert.doesNotMatch(sidebarSource, /allowRapidRepeat/);
  assert.doesNotMatch(sidebarSource, /outcome\.message/);
  assert.doesNotMatch(sidebarSource, /console\.warn\([^\n]*ttsErr/);
  assert.doesNotMatch(sidebarSource, /TTS failed:/);

  assert.match(diagnosticsSource, /const WIZ_DIAG_SPEECH_OWNER = 'wiz-gamepad-diagnostic';/);
  assert.match(diagnosticsSource, /coordinatorSpeakText\(String\(text\), \{/);
  assert.match(diagnosticsSource, /owner: WIZ_DIAG_SPEECH_OWNER,/);
  assert.match(diagnosticsSource, /requestToken,/);
  assert.doesNotMatch(diagnosticsSource, /ttsClient/);
  assert.doesNotMatch(diagnosticsSource, /voice_profile|model_id/);
  assert.doesNotMatch(diagnosticsSource, /speechSynthesis|SAPI/i);
  assert.doesNotMatch(diagnosticsSource, /allowRapidRepeat/);
  assert.doesNotMatch(diagnosticsSource, /outcome\.message/);
});

describe('Wiz diagnostic speech consumer', () => {
  let container;
  let currentDiagnostics;
  let fetchJSON;
  let root;
  let setWizDiagnosticModeActive;
  let speechCoordinator;

  const endpoints = Object.freeze({
    controllers: '/controllers',
    wizardCabinetExclusions: '/wizard-cabinet-exclusions',
  });
  const isWizardGamepadScanDevice = () => false;
  const normalizeWizardControllerScanDevice = (device) => device;

  function Harness({ coordinator = speechCoordinator, modeActive = true }) {
    currentDiagnostics = useWizardGamepadDiagnostics({
      speechCoordinator: coordinator,
      tendenciesData: null,
      wizDiagnosticModeActive: modeActive,
      setWizDiagnosticModeActive,
      fetchJSON,
      logEvent: jest.fn(),
      showErrorToast: jest.fn(),
      setToast: jest.fn(),
      activeUserProfileId: 'test-profile',
      ENDPOINTS: endpoints,
      DEFAULT_SCOPE: 'state',
      normalizeWizardControllerScanDevice,
      isWizardGamepadScanDevice,
    });
    return null;
  }

  beforeEach(async () => {
    globalThis.IS_REACT_ACT_ENVIRONMENT = true;
    window.requestAnimationFrame = jest.fn(() => 1);
    window.cancelAnimationFrame = jest.fn();
    fetchJSON = jest.fn();
    setWizDiagnosticModeActive = jest.fn();
    speechCoordinator = {
      speakText: jest.fn().mockResolvedValue(spokenOutcome),
      stopSpeaking: jest.fn().mockReturnValue(true),
    };
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);
    await act(async () => {
      root.render(React.createElement(Harness));
    });
  });

  afterEach(async () => {
    await act(async () => {
      root.unmount();
    });
    container.remove();
    delete window.requestAnimationFrame;
    delete window.cancelAnimationFrame;
    delete globalThis.IS_REACT_ACT_ENVIRONMENT;
  });

  test('uses one exact diagnostic owner/token and cancellation cannot mutate controller state', async () => {
    const pending = deferred();
    speechCoordinator.speakText.mockReturnValueOnce(pending.promise);

    await act(async () => {
      currentDiagnostics.startWizardDiagnosticInputTest({ expected_control_key: 'a' }, 'ui');
      await Promise.resolve();
    });

    expect(currentDiagnostics.wizardDiagnosticInputTest.status).toBe('listening');
    expect(setWizDiagnosticModeActive).toHaveBeenCalledWith(true);
    expect(speechCoordinator.speakText).toHaveBeenCalledTimes(1);
    const speechOptions = speechCoordinator.speakText.mock.calls[0][1];
    expect(speechOptions.owner).toBe('wiz-gamepad-diagnostic');
    expect(typeof speechOptions.requestToken).toBe('symbol');
    expect(speechOptions).not.toHaveProperty('allowRapidRepeat');
    expect(fetchJSON).not.toHaveBeenCalled();

    await act(async () => {
      currentDiagnostics.cancelWizardDiagnosticInputTest();
    });
    expect(speechCoordinator.stopSpeaking).toHaveBeenCalledWith(
      'wiz-gamepad-diagnostic',
      speechOptions.requestToken,
    );
    expect(currentDiagnostics.wizardDiagnosticInputTest.status).toBe('idle');
    expect(fetchJSON).not.toHaveBeenCalled();

    pending.resolve(cancelledOutcome);
    await act(async () => {
      await pending.promise;
    });
  });

  test('stale same-owner completion cannot clear or stop the newer diagnostic phrase', async () => {
    const first = deferred();
    const second = deferred();
    speechCoordinator.speakText
      .mockReturnValueOnce(first.promise)
      .mockReturnValueOnce(second.promise);

    await act(async () => {
      currentDiagnostics.startWizardDiagnosticInputTest({ expected_label: 'A' }, 'ui');
      await Promise.resolve();
    });
    const firstToken = speechCoordinator.speakText.mock.calls[0][1].requestToken;

    await act(async () => {
      currentDiagnostics.startWizardDiagnosticInputTest({ expected_label: 'B' }, 'ui');
      await Promise.resolve();
    });
    const secondToken = speechCoordinator.speakText.mock.calls[1][1].requestToken;

    expect(secondToken).not.toBe(firstToken);
    expect(speechCoordinator.stopSpeaking).toHaveBeenCalledWith(
      'wiz-gamepad-diagnostic',
      firstToken,
    );

    first.resolve(cancelledOutcome);
    await act(async () => {
      await first.promise;
    });

    await act(async () => {
      currentDiagnostics.cancelWizardDiagnosticInputTest();
    });
    expect(speechCoordinator.stopSpeaking).toHaveBeenLastCalledWith(
      'wiz-gamepad-diagnostic',
      secondToken,
    );
    expect(fetchJSON).not.toHaveBeenCalled();

    second.resolve(cancelledOutcome);
    await act(async () => {
      await second.promise;
    });
  });

  test('provider failure and a missing coordinator remain non-mutating and fail closed', async () => {
    const warnSpy = jest.spyOn(console, 'warn').mockImplementation(() => {});
    const errorSpy = jest.spyOn(console, 'error').mockImplementation(() => {});
    speechCoordinator.speakText.mockRejectedValueOnce(new Error('private provider detail'));

    await act(async () => {
      currentDiagnostics.startWizardDiagnosticInputTest({ expected_label: 'Start' }, 'ui');
      await Promise.resolve();
    });
    expect(currentDiagnostics.wizardDiagnosticInputTest.status).toBe('listening');
    expect(fetchJSON).not.toHaveBeenCalled();
    expect(warnSpy).not.toHaveBeenCalled();
    expect(errorSpy).not.toHaveBeenCalled();

    await act(async () => {
      currentDiagnostics.cancelWizardDiagnosticInputTest();
      root.render(React.createElement(Harness, { coordinator: null }));
    });
    await act(async () => {
      currentDiagnostics.startWizardDiagnosticInputTest({ expected_label: 'Select' }, 'ui');
    });
    expect(currentDiagnostics.wizardDiagnosticInputTest.status).toBe('listening');
    expect(fetchJSON).not.toHaveBeenCalled();
    expect(warnSpy).not.toHaveBeenCalled();
    expect(errorSpy).not.toHaveBeenCalled();

    warnSpy.mockRestore();
    errorSpy.mockRestore();
  });
});

test('Console Wizard exposes one persistent coordinator control surface', () => {
  const panelSource = readSource('ConsoleWizardPanel.jsx');

  assert.doesNotMatch(panelSource, /import \{ stopSpeaking as stopTTS \}/);
  assert.doesNotMatch(panelSource, /\bspeakReplies\b/);
  assert.match(panelSource, /speechCoordinator=\{speechCoordinator\}/);
  assert.match(panelSource, /isOpen=\{chatOpen\}/);
  assert.match(panelSource, /role="alert"/);
  assert.match(panelSource, /Mute Guidance/);
  assert.match(panelSource, /Replay Voice/);
  assert.match(panelSource, /Stop Speaking/);
});
