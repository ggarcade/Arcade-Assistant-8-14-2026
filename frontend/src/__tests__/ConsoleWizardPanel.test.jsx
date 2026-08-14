import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, jest, test } from '@jest/globals';
import { readFileSync } from 'node:fs';
import ConsoleWizardPanel from '../panels/console-wizard/ConsoleWizardPanel';
import AutoConfigureSection from '../panels/console-wizard/AutoConfigureSection';
import GamepadSetupOverlay from '../panels/console-wizard/GamepadSetupOverlay';

const PROFILE_RESPONSE = {
  profiles: [
    {
      profile_id: '8bitdo_ultimate',
      name: '8BitDo Ultimate',
      compatible_aliases: [],
    },
    {
      profile_id: 'xbox_360',
      name: 'Xbox 360',
      compatible_aliases: [],
    },
  ],
};

const DEVICE_RESPONSE = {
  devices: [
    {
      device_id: 'test-gamepad-1',
      product: '8BitDo Ultimate',
      transport_name: '8BitDo Ultimate',
      controller_domain: 'controller_wizard',
      selectable_by_wizard: true,
      suggested_role: 'gamepad',
      joystick_index: 0,
      interface: 'xinput',
      xinput: true,
    },
  ],
};

const PREVIEW_RESPONSE = {
  status: 'preview_ready',
  preview_id: 'preview-test-1',
  runtime_target: 'portable/retroarch.cfg',
  runtime_alignment_status: 'aligned',
  cfg_content: 'input_player1_joypad_index = "0"',
};

const SPOKEN_OUTCOME = Object.freeze({
  status: 'spoken',
  code: 'TTS_SPOKEN',
  message: 'Voice guidance played',
});

const PROVIDER_FAILED_OUTCOME = Object.freeze({
  status: 'provider_failed',
  code: 'TTS_PROVIDER_ERROR',
  message: 'Provider detail must remain private',
});

const payloadFor = (requestUrl, options = {}) => {
  const url = String(requestUrl);
  const method = String(options.method || 'GET').toUpperCase();
  if (url.includes('/api/local/console/profiles')) return PROFILE_RESPONSE;
  if (url.includes('/api/local/console_wizard/devices')) return DEVICE_RESPONSE;
  if (url.includes('/api/local/console/gamepad/preferences')) {
    return method === 'POST'
      ? { status: 'saved', source: 'user_tendency' }
      : { status: 'none', source: 'none' };
  }
  if (url.includes('/api/local/console/retroarch/config/preview')) return PREVIEW_RESPONSE;
  if (url.includes('/emulators')) return { emulators: [] };
  if (url.includes('/health')) return { status: [] };
  if (url.includes('/chuck')) {
    return {
      currentMappingHash: 'test-hash',
      lastSyncedHash: 'test-hash',
      isOutOfSync: false,
    };
  }
  return {};
};

const jsonResponse = (payload, { ok = true, status = 200, statusText = 'OK' } = {}) => ({
  ok,
  status,
  statusText,
  headers: new Headers({ 'content-type': 'application/json' }),
  json: async () => payload,
  text: async () => JSON.stringify(payload),
});

const deferred = () => {
  let resolve;
  let reject;
  const promise = new Promise((resolvePromise, rejectPromise) => {
    resolve = resolvePromise;
    reject = rejectPromise;
  });
  return { promise, resolve, reject };
};

const findButton = (label) => Array.from(document.querySelectorAll('button'))
  .find((button) => button.textContent.replace(/\s+/g, ' ').trim().includes(label));

const waitForDom = async (assertion, timeoutMs = 3000) => {
  const deadline = Date.now() + timeoutMs;
  let lastError;

  while (Date.now() < deadline) {
    try {
      return assertion();
    } catch (error) {
      lastError = error;
      await act(async () => {
        await new Promise((resolve) => setTimeout(resolve, 10));
      });
    }
  }

  throw lastError || new Error('Timed out waiting for rendered DOM state.');
};

describe('ConsoleWizardPanel rendered setup flow', () => {
  let animationFrames;
  let container;
  let fetchOverride;
  let gamepads;
  let nextAnimationFrameId;
  let root;
  let speechCoordinator;

  beforeEach(() => {
    global.IS_REACT_ACT_ENVIRONMENT = true;
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1280 });
    Object.defineProperty(window, 'innerHeight', { configurable: true, value: 720 });
    document.body.innerHTML = '';
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);

    animationFrames = new Map();
    fetchOverride = null;
    gamepads = [];
    nextAnimationFrameId = 1;
    speechCoordinator = {
      speakText: jest.fn().mockResolvedValue(SPOKEN_OUTCOME),
      stopSpeaking: jest.fn().mockReturnValue(true),
      replayVoice: jest.fn().mockResolvedValue(SPOKEN_OUTCOME),
      toggleGuidanceMuted: jest.fn(),
      guidanceMuted: false,
      canReplay: true,
    };
    Object.defineProperty(navigator, 'getGamepads', {
      configurable: true,
      value: jest.fn(() => gamepads),
    });
    global.requestAnimationFrame = jest.fn((callback) => {
      const id = nextAnimationFrameId;
      nextAnimationFrameId += 1;
      animationFrames.set(id, callback);
      return id;
    });
    global.cancelAnimationFrame = jest.fn((id) => animationFrames.delete(id));
    Element.prototype.scrollIntoView = jest.fn();
    global.WebSocket = class TestWebSocket {
      static CONNECTING = 0;
      static OPEN = 1;

      readyState = TestWebSocket.CONNECTING;

      send() {}

      close() {
        this.readyState = 3;
      }
    };
    global.fetch = jest.fn(async (input, options = {}) => {
      const override = fetchOverride?.(input, options);
      if (override !== undefined) return override;
      return jsonResponse(payloadFor(input, options));
    });
  });

  afterEach(async () => {
    jest.useRealTimers();
    await act(async () => {
      root.unmount();
    });
    document.body.innerHTML = '';
    delete global.IS_REACT_ACT_ENVIRONMENT;
  });

  const clickButton = async (label) => {
    const button = findButton(label);
    expect(button).toBeTruthy();
    await act(async () => {
      button.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    return button;
  };

  const renderPanel = async () => {
    await act(async () => {
      root.render(<ConsoleWizardPanel />);
    });
    await waitForDom(() => {
      expect(container.querySelector('h1')?.textContent).toBe('Console Wizard');
      expect(findButton('Controller')).toBeTruthy();
    });
  };

  const renderStandaloneSetup = async () => {
    await act(async () => {
      root.render(
        <GamepadSetupOverlay
          userProfileId="voice-test-user"
          userDisplayName="Voice Test User"
          speechCoordinator={speechCoordinator}
        />,
      );
    });
    await waitForDom(() => {
      expect(container.textContent).toContain('Controller Setup');
      expect(findButton('8BitDo Ultimate')).toBeTruthy();
      expect(findButton('Start Guided Wizard')).toBeTruthy();
    });
  };

  const openControllerSetup = async () => {
    await renderPanel();
    await clickButton('Controller');
    await waitForDom(() => {
      expect(container.textContent).toContain('Controller Setup');
      expect(findButton('8BitDo Ultimate')).toBeTruthy();
      expect(findButton('Start Guided Wizard')).toBeTruthy();
      expect(findButton('Mute Guidance')).toBeTruthy();
      expect(findButton('Replay Voice')).toBeTruthy();
      expect(findButton('Stop Speaking')).toBeTruthy();
    });
  };

  const startGuidedWizard = async () => {
    await openControllerSetup();
    if (findButton('Start Guided Wizard')?.disabled) {
      await clickButton('8BitDo Ultimate');
    }
    expect(findButton('Start Guided Wizard')?.disabled).toBe(false);
    await clickButton('Start Guided Wizard');
    await waitForDom(() => {
      expect(container.textContent).toContain('Guided Button Mapping');
      expect(container.textContent).toContain('D-Pad UP');
      expect(container.textContent).toContain('0 / 16');
    });
  };

  const skipToCalibration = async () => {
    for (let index = 0; index < 16; index += 1) {
      await clickButton('Skip');
    }
    await waitForDom(() => {
      expect(container.textContent).toContain('Analog Stick Calibration');
      expect(findButton('Back')).toBeTruthy();
      expect(findButton('Cancel')).toBeTruthy();
      expect(findButton('Finish')).toBeTruthy();
    });
  };

  const runLatestAnimationFrame = async () => {
    const entry = Array.from(animationFrames.entries()).at(-1);
    expect(entry).toBeTruthy();
    animationFrames.delete(entry[0]);
    await act(async () => {
      entry[1](performance.now());
    });
  };

  const mapFirstInputThenSkipToCalibration = async () => {
    const buttons = Array.from({ length: 16 }, () => ({ pressed: false, value: 0 }));
    const gamepad = {
      axes: [0, 0, 0, 0, 0, 0, 0, 0],
      buttons,
      connected: true,
      id: '8BitDo Ultimate Test Controller',
      index: 0,
    };
    gamepads = [gamepad];
    buttons[0] = { pressed: true, value: 1 };
    await runLatestAnimationFrame();
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 700));
    });
    await waitForDom(() => {
      expect(container.textContent).toContain('D-Pad DOWN');
      expect(container.textContent).toContain('1 / 16');
    });
    buttons[0] = { pressed: false, value: 0 };
    await runLatestAnimationFrame();
    for (let index = 1; index < 16; index += 1) {
      await clickButton('Skip');
    }
    await waitForDom(() => {
      expect(container.textContent).toContain('Analog Stick Calibration');
    });
    return gamepad;
  };

  test('wires the shared coordinator into the rendered setup overlay', () => {
    const panelSource = readFileSync(
      new URL('../panels/console-wizard/ConsoleWizardPanel.jsx', import.meta.url),
      'utf8',
    );
    expect(panelSource).toMatch(/<GamepadSetupOverlay[\s\S]*?speechCoordinator=\{speechCoordinator\}/);
  });

  test('wires the shared coordinator into AutoConfigureSection', () => {
    const panelSource = readFileSync(
      new URL('../panels/console-wizard/ConsoleWizardPanel.jsx', import.meta.url),
      'utf8',
    );
    expect(panelSource).toMatch(/<AutoConfigureSection[\s\S]*?speechCoordinator=\{speechCoordinator\}/);
  });

  test('narrates each active instruction once and replays legitimate Back and restart visits', async () => {
    await renderStandaloneSetup();
    await waitForDom(() => {
      expect(speechCoordinator.speakText).toHaveBeenCalledTimes(1);
    });
    expect(speechCoordinator.speakText.mock.calls[0][0]).toContain('controller profile');

    await act(async () => {
      root.render(
        <GamepadSetupOverlay
          userProfileId="voice-test-user"
          userDisplayName="Voice Test User"
          speechCoordinator={speechCoordinator}
        />,
      );
      await Promise.resolve();
    });
    expect(speechCoordinator.speakText).toHaveBeenCalledTimes(1);

    await clickButton('8BitDo Ultimate');
    await clickButton('Start Guided Wizard');
    await waitForDom(() => {
      expect(speechCoordinator.speakText).toHaveBeenCalledTimes(2);
      expect(speechCoordinator.speakText.mock.calls[1][0]).toContain('D-Pad UP');
    });

    await clickButton('Skip');
    await waitForDom(() => {
      expect(speechCoordinator.speakText).toHaveBeenCalledTimes(3);
      expect(speechCoordinator.speakText.mock.calls[2][0]).toContain('D-Pad DOWN');
    });

    await clickButton('Back');
    await waitForDom(() => {
      expect(speechCoordinator.speakText).toHaveBeenCalledTimes(4);
      expect(speechCoordinator.speakText.mock.calls[3][0]).toContain('D-Pad UP');
    });

    await clickButton('Cancel');
    await waitForDom(() => {
      expect(speechCoordinator.speakText).toHaveBeenCalledTimes(5);
      expect(speechCoordinator.speakText.mock.calls[4][0]).toContain('controller profile');
    });
    await clickButton('Start Guided Wizard');
    await waitForDom(() => {
      expect(speechCoordinator.speakText).toHaveBeenCalledTimes(6);
      expect(speechCoordinator.speakText.mock.calls[5][0]).toContain('D-Pad UP');
    });

    speechCoordinator.speakText.mock.calls.forEach(([, options]) => {
      expect(options.owner).toBe('wiz-gamepad-setup');
      expect(typeof options.requestToken).toBe('symbol');
      expect(options.allowRapidRepeat).toBe(true);
    });
  });

  test('does not loop after a provider failure and retries only after genuine re-entry', async () => {
    speechCoordinator.speakText
      .mockResolvedValueOnce(SPOKEN_OUTCOME)
      .mockResolvedValueOnce(SPOKEN_OUTCOME)
      .mockResolvedValueOnce(PROVIDER_FAILED_OUTCOME)
      .mockResolvedValue(SPOKEN_OUTCOME);
    await renderStandaloneSetup();
    await waitForDom(() => {
      expect(speechCoordinator.speakText).toHaveBeenCalledTimes(1);
    });

    await act(async () => {
      root.render(
        <GamepadSetupOverlay
          userProfileId="voice-test-user"
          userDisplayName="Voice Test User"
          speechCoordinator={speechCoordinator}
        />,
      );
      await Promise.resolve();
    });
    expect(speechCoordinator.speakText).toHaveBeenCalledTimes(1);

    await clickButton('8BitDo Ultimate');
    await clickButton('Start Guided Wizard');
    await waitForDom(() => {
      expect(speechCoordinator.speakText).toHaveBeenCalledTimes(2);
    });

    await clickButton('Skip');
    await waitForDom(() => {
      expect(speechCoordinator.speakText).toHaveBeenCalledTimes(3);
      expect(speechCoordinator.speakText.mock.calls[2][0]).toContain('D-Pad DOWN');
    });

    await act(async () => {
      root.render(
        <GamepadSetupOverlay
          userProfileId="voice-test-user"
          userDisplayName="Voice Test User"
          speechCoordinator={speechCoordinator}
        />,
      );
      await Promise.resolve();
    });
    expect(speechCoordinator.speakText).toHaveBeenCalledTimes(3);

    await clickButton('Back');
    await waitForDom(() => {
      expect(speechCoordinator.speakText).toHaveBeenCalledTimes(4);
      expect(speechCoordinator.speakText.mock.calls[3][0]).toContain('D-Pad UP');
    });
  });

  test('uses exact owner-token cleanup when an active instruction is superseded', async () => {
    const detectSpeech = deferred();
    speechCoordinator.speakText
      .mockReturnValueOnce(detectSpeech.promise)
      .mockResolvedValue(SPOKEN_OUTCOME);
    await renderStandaloneSetup();
    await waitForDom(() => {
      expect(speechCoordinator.speakText).toHaveBeenCalledTimes(1);
    });
    const detectToken = speechCoordinator.speakText.mock.calls[0][1].requestToken;

    await clickButton('8BitDo Ultimate');
    await clickButton('Start Guided Wizard');
    await waitForDom(() => {
      expect(speechCoordinator.stopSpeaking).toHaveBeenCalledWith(
        'wiz-gamepad-setup',
        detectToken,
      );
      expect(speechCoordinator.speakText).toHaveBeenCalledTimes(2);
    });

    await act(async () => {
      detectSpeech.resolve(PROVIDER_FAILED_OUTCOME);
      await detectSpeech.promise;
    });
    expect(speechCoordinator.speakText).toHaveBeenCalledTimes(2);
  });

  test('narrates Calibration and pre-apply Review only after preview and preference finalization', async () => {
    await renderStandaloneSetup();
    await clickButton('8BitDo Ultimate');
    await clickButton('Start Guided Wizard');
    await mapFirstInputThenSkipToCalibration();
    await waitForDom(() => {
      expect(speechCoordinator.speakText.mock.calls.some(([text]) => (
        String(text).includes('analog sticks')
      ))).toBe(true);
    });

    const previewRequest = deferred();
    const saveRequest = deferred();
    fetchOverride = (input, options = {}) => {
      const url = String(input);
      const method = String(options.method || 'GET').toUpperCase();
      if (url.includes('/retroarch/config/preview') && method === 'POST') return previewRequest.promise;
      if (url.includes('/gamepad/preferences') && method === 'POST') return saveRequest.promise;
      return undefined;
    };

    await clickButton('Finish');
    expect(speechCoordinator.speakText.mock.calls.some(([text]) => (
      String(text).includes('Review is ready')
    ))).toBe(false);

    await act(async () => {
      previewRequest.resolve(jsonResponse(PREVIEW_RESPONSE));
      await Promise.resolve();
    });
    await waitForDom(() => {
      expect(global.fetch.mock.calls.some(([url, options = {}]) => (
        String(url).includes('/gamepad/preferences')
        && String(options.method || 'GET').toUpperCase() === 'POST'
      ))).toBe(true);
    });
    expect(speechCoordinator.speakText.mock.calls.some(([text]) => (
      String(text).includes('Review is ready')
    ))).toBe(false);

    await act(async () => {
      saveRequest.resolve(jsonResponse({ status: 'saved', source: 'user_tendency' }));
      await Promise.resolve();
    });
    await waitForDom(() => {
      expect(container.textContent).toContain('Review Controller Setup');
      expect(speechCoordinator.speakText.mock.calls.some(([text]) => (
        String(text).includes('Review is ready')
        && String(text).includes('Nothing has been applied')
      ))).toBe(true);
    });

    const reviewNarration = speechCoordinator.speakText.mock.calls
      .map(([text]) => String(text))
      .find((text) => text.includes('Review is ready'));
    expect(reviewNarration).not.toMatch(/setup complete|successfully applied|configuration complete/i);
  });

  test('keeps reserved mapping regions mounted while Skip, Back, and Cancel update honest progress', async () => {
    await startGuidedWizard();

    const body = container.querySelector('.gp-body');
    const prompt = container.querySelector('.gp-wizard-prompt');
    const warning = container.querySelector('.gp-wizard-warning');
    const actions = container.querySelector('.gp-wizard-actions');
    const progressBar = container.querySelector('[role="progressbar"]');
    expect(body).toBeTruthy();
    expect(prompt).toBeTruthy();
    expect(warning).toBeTruthy();
    expect(actions).toBeTruthy();
    expect(progressBar?.getAttribute('aria-label')).toBe('Controller mapping progress');
    expect(progressBar?.getAttribute('aria-valuenow')).toBe('0');

    await clickButton('Skip');
    await waitForDom(() => {
      expect(container.textContent).toContain('D-Pad DOWN');
      expect(container.textContent).toContain('1 / 16');
      expect(container.textContent).toContain('0 mapped / 1 skipped capture');
      expect(container.textContent).toContain('profile default');
    });
    expect(progressBar?.getAttribute('aria-valuenow')).toBe('1');
    expect(progressBar?.getAttribute('aria-valuetext')).toContain('1 skipped capture');
    expect(container.querySelector('.gp-body')).toBe(body);
    expect(container.querySelector('.gp-wizard-prompt')).toBe(prompt);
    expect(container.querySelector('.gp-wizard-warning')).toBe(warning);
    expect(container.querySelector('.gp-wizard-actions')).toBe(actions);

    await clickButton('Back');
    await waitForDom(() => {
      expect(container.textContent).toContain('D-Pad UP');
      expect(container.textContent).toContain('0 / 16');
      expect(container.textContent).toContain('0 mapped / 0 skipped');
    });

    await clickButton('Cancel');
    await waitForDom(() => {
      expect(container.textContent).toContain('Controller Setup');
      expect(container.textContent).not.toContain('Guided Button Mapping');
      expect(container.textContent).not.toContain('Controller Setup Complete');
    });
  });

  test('Calibration Back reopens the last decision and Cancel restores the baseline without saving', async () => {
    fetchOverride = (input, options = {}) => {
      const url = String(input);
      const method = String(options.method || 'GET').toUpperCase();
      if (url.includes('/gamepad/preferences') && method === 'GET') {
        return jsonResponse({
          status: 'ok',
          source: 'user_tendency',
          preferences: {
            profile_id: '8bitdo_ultimate',
            mappings: { up: 7 },
            deadzone: 0.22,
          },
        });
      }
      return undefined;
    };
    await startGuidedWizard();
    await skipToCalibration();

    await clickButton('Back');
    await waitForDom(() => {
      expect(container.textContent).toContain('R3 (Right Stick Click)');
      expect(container.textContent).toContain('15 / 16');
      expect(container.textContent).toContain('0 mapped / 15 skipped captures');
    });

    await clickButton('Skip');
    await waitForDom(() => {
      expect(container.textContent).toContain('Analog Stick Calibration');
    });
    await clickButton('Cancel');
    await waitForDom(() => {
      expect(container.textContent).toContain('Controller Setup');
      expect(container.textContent).not.toContain('Analog Stick Calibration');
    });
    await clickButton('Preview RetroArch Config');
    await waitForDom(() => {
      const previewCall = global.fetch.mock.calls.find(([url]) => String(url).includes('/retroarch/config/preview'));
      const body = JSON.parse(previewCall[1].body);
      expect(body.mappings).toEqual({ up: 7 });
      expect(body.deadzone).toBe(0.22);
    });
    expect(global.fetch.mock.calls.some(([url, options = {}]) => (
      String(url).includes('/gamepad/preferences')
      && String(options.method || 'GET').toUpperCase() === 'POST'
    ))).toBe(false);
  });

  test('an all-skipped draft stays in Calibration and never saves an empty mapping', async () => {
    await startGuidedWizard();
    await skipToCalibration();
    expect(container.querySelector('.gp-deadzone__slider')?.getAttribute('aria-label'))
      .toBe('Controller deadzone percentage');
    await clickButton('Finish');

    await waitForDom(() => {
      expect(container.textContent).toContain('Map at least one controller input before preparing Review.');
      expect(container.textContent).toContain('all-default draft is not saved');
      expect(container.textContent).toContain('Analog Stick Calibration');
      expect(container.textContent).not.toContain('Review Controller Setup');
      expect(container.textContent).not.toContain('Controller Setup Complete');
    });
    expect(global.fetch.mock.calls.some(([url, options = {}]) => (
      String(url).includes('/gamepad/preferences')
      && String(options.method || 'GET').toUpperCase() === 'POST'
    ))).toBe(false);
  });

  test('changing profiles clears the prior profile mapping and deadzone before a fresh preview', async () => {
    fetchOverride = (input, options = {}) => {
      const url = String(input);
      const method = String(options.method || 'GET').toUpperCase();
      if (url.includes('/gamepad/preferences') && method === 'GET') {
        return jsonResponse({
          status: 'ok',
          source: 'user_tendency',
          preferences: {
            profile_id: '8bitdo_ultimate',
            mappings: { up: 7 },
            deadzone: 0.22,
          },
        });
      }
      return undefined;
    };
    await openControllerSetup();
    await waitForDom(() => {
      expect(findButton('8BitDo Ultimate')?.className).toContain('gp-profile-chip--active');
    });

    await clickButton('Preview RetroArch Config');
    await waitForDom(() => {
      const calls = global.fetch.mock.calls.filter(([url]) => String(url).includes('/retroarch/config/preview'));
      expect(calls).toHaveLength(1);
      expect(JSON.parse(calls[0][1].body).mappings).toEqual({ up: 7 });
      expect(JSON.parse(calls[0][1].body).deadzone).toBe(0.22);
    });

    await clickButton('Xbox 360');
    await clickButton('Preview RetroArch Config');
    await waitForDom(() => {
      const calls = global.fetch.mock.calls.filter(([url]) => String(url).includes('/retroarch/config/preview'));
      expect(calls).toHaveLength(2);
      const body = JSON.parse(calls[1][1].body);
      expect(body.profile_id).toBe('xbox_360');
      expect(body).not.toHaveProperty('mappings');
      expect(body.deadzone).toBe(0.15);
    });
  });

  test('a stale Wizard-target preview cannot repopulate after the profile changes', async () => {
    await openControllerSetup();
    await clickButton('8BitDo Ultimate');
    const cabinetContextRequest = deferred();
    fetchOverride = (input) => (
      String(input).includes('/console_wizard/cabinet-context')
        ? cabinetContextRequest.promise
        : undefined
    );

    await clickButton('Preview Wizard Target Configs');
    expect(findButton('Previewing')).toBeTruthy();
    await clickButton('Xbox 360');
    await act(async () => {
      cabinetContextRequest.resolve(jsonResponse({ ownership: { wizard_live: ['retroarch'] } }));
      await Promise.resolve();
    });
    await waitForDom(() => {
      expect(findButton('Preview Wizard Target Configs')).toBeTruthy();
      expect(container.textContent).not.toContain('Wizard Target Preview');
    });
  });

  test('late saved-preference hydration cannot overwrite a user-owned mapping draft', async () => {
    const preferencesRequest = deferred();
    fetchOverride = (input, options = {}) => {
      const url = String(input);
      const method = String(options.method || 'GET').toUpperCase();
      if (url.includes('/gamepad/preferences') && method === 'GET') return preferencesRequest.promise;
      return undefined;
    };
    await startGuidedWizard();
    await clickButton('Skip');
    await act(async () => {
      preferencesRequest.resolve(jsonResponse({
        status: 'ok',
        source: 'user_tendency',
        preferences: {
          profile_id: 'xbox_360',
          mappings: { up: 7 },
          deadzone: 0.22,
        },
      }));
      await Promise.resolve();
    });
    await waitForDom(() => {
      expect(container.textContent).toContain('D-Pad DOWN');
      expect(container.textContent).toContain('0 mapped / 1 skipped capture');
      expect(container.textContent).not.toContain('1 mapped / 1 skipped capture');
    });
  });

  test('switching active users rejects out-of-order hydration and cannot save the prior user draft', async () => {
    const userARequest = deferred();
    const userBRequest = deferred();
    fetchOverride = (input, options = {}) => {
      const url = String(input);
      const method = String(options.method || 'GET').toUpperCase();
      if (url.includes('/gamepad/preferences') && method === 'GET') {
        if (url.includes('user_profile_id=user-a')) return userARequest.promise;
        if (url.includes('user_profile_id=user-b')) return userBRequest.promise;
      }
      return undefined;
    };

    await act(async () => {
      root.render(<GamepadSetupOverlay userProfileId="user-a" userDisplayName="User A" />);
    });
    await waitForDom(() => {
      expect(findButton('8BitDo Ultimate')).toBeTruthy();
    });
    await clickButton('8BitDo Ultimate');
    await clickButton('Start Guided Wizard');
    await clickButton('Skip');
    expect(container.textContent).toContain('0 mapped / 1 skipped capture');

    await act(async () => {
      root.render(<GamepadSetupOverlay userProfileId="user-b" userDisplayName="User B" />);
    });
    await waitForDom(() => {
      expect(container.textContent).toContain('Controller Setup');
      expect(findButton('Start Guided Wizard')?.disabled).toBe(true);
      expect(container.textContent).not.toContain('Guided Button Mapping');
    });

    await act(async () => {
      userBRequest.resolve(jsonResponse({
        status: 'ok',
        source: 'user_tendency',
        preferences: {
          profile_id: 'xbox_360',
          mappings: { down: 9 },
          deadzone: 0.33,
        },
      }));
      await Promise.resolve();
    });
    await waitForDom(() => {
      expect(findButton('Xbox 360')?.className).toContain('gp-profile-chip--active');
    });

    await act(async () => {
      userARequest.resolve(jsonResponse({
        status: 'ok',
        source: 'user_tendency',
        preferences: {
          profile_id: '8bitdo_ultimate',
          mappings: { up: 7 },
          deadzone: 0.22,
        },
      }));
      await Promise.resolve();
    });
    expect(findButton('Xbox 360')?.className).toContain('gp-profile-chip--active');

    await clickButton('Start Guided Wizard');
    await mapFirstInputThenSkipToCalibration();
    await clickButton('Finish');
    await waitForDom(() => {
      expect(container.textContent).toContain('Review Controller Setup');
    });
    const saveCall = global.fetch.mock.calls.find(([url, options = {}]) => (
      String(url).includes('/gamepad/preferences')
      && String(options.method || 'GET').toUpperCase() === 'POST'
    ));
    const saved = JSON.parse(saveCall[1].body);
    expect(saved.user_profile_id).toBe('user-b');
    expect(saved.profile_id).toBe('xbox_360');
    expect(saved.mappings).toEqual({ up: 0 });
    expect(saved.mappings).not.toEqual({ up: 7 });
  });

  test('a prior user Finish cannot unlock the current user while Review preparation is still running', async () => {
    await act(async () => {
      root.render(<GamepadSetupOverlay userProfileId="user-a" userDisplayName="User A" />);
    });
    await waitForDom(() => {
      expect(findButton('8BitDo Ultimate')).toBeTruthy();
    });
    await clickButton('8BitDo Ultimate');
    await clickButton('Start Guided Wizard');
    await mapFirstInputThenSkipToCalibration();

    const userAPreview = deferred();
    const userBPreview = deferred();
    fetchOverride = (input, options = {}) => {
      const url = String(input);
      const method = String(options.method || 'GET').toUpperCase();
      if (url.includes('/retroarch/config/preview') && method === 'POST') {
        const body = JSON.parse(options.body);
        if (body.user_profile_id === 'user-a') return userAPreview.promise;
        if (body.user_profile_id === 'user-b') return userBPreview.promise;
      }
      return undefined;
    };
    await clickButton('Finish');
    expect(findButton('Preparing Review')?.disabled).toBe(true);

    await act(async () => {
      root.render(<GamepadSetupOverlay userProfileId="user-b" userDisplayName="User B" />);
    });
    await waitForDom(() => {
      expect(container.textContent).toContain('Controller Setup');
    });
    await clickButton('8BitDo Ultimate');
    await clickButton('Start Guided Wizard');
    await mapFirstInputThenSkipToCalibration();
    await clickButton('Finish');
    expect(findButton('Preparing Review')?.disabled).toBe(true);
    expect(findButton('Preparing Review')?.getAttribute('aria-busy')).toBe('true');

    await act(async () => {
      userAPreview.resolve(jsonResponse(PREVIEW_RESPONSE));
      await Promise.resolve();
    });
    await waitForDom(() => {
      expect(findButton('Preparing Review')?.disabled).toBe(true);
      expect(findButton('Preparing Review')?.getAttribute('aria-busy')).toBe('true');
      expect(container.textContent).not.toContain('Review Controller Setup');
    });

    await act(async () => {
      userBPreview.resolve(jsonResponse(PREVIEW_RESPONSE));
      await Promise.resolve();
    });
    await waitForDom(() => {
      expect(container.textContent).toContain('Review Controller Setup');
    });
  });

  test('an older config-preview failure cannot erase a newer profile preview', async () => {
    await openControllerSetup();
    await clickButton('8BitDo Ultimate');
    const firstPreviewRequest = deferred();
    let previewRequestCount = 0;
    fetchOverride = (input, options = {}) => {
      const url = String(input);
      const method = String(options.method || 'GET').toUpperCase();
      if (url.includes('/retroarch/config/preview') && method === 'POST') {
        previewRequestCount += 1;
        if (previewRequestCount === 1) return firstPreviewRequest.promise;
      }
      return undefined;
    };

    await clickButton('Preview RetroArch Config');
    expect(findButton('Preview RetroArch Config')?.disabled).toBe(true);
    await clickButton('Xbox 360');
    await clickButton('Preview RetroArch Config');
    await waitForDom(() => {
      expect(previewRequestCount).toBe(2);
      expect(findButton('Preview RetroArch Config')).toBeTruthy();
    });
    await act(async () => {
      firstPreviewRequest.reject(new Error('old preview failed'));
      await Promise.resolve();
    });
    await waitForDom(() => {
      expect(container.textContent).not.toContain('old preview failed');
      expect(findButton('Preview RetroArch Config')).toBeTruthy();
    });
  });

  test('awaits preview and preference save, persists the final deadzone, and enters Review only', async () => {
    await startGuidedWizard();
    await mapFirstInputThenSkipToCalibration();

    const slider = container.querySelector('.gp-deadzone__slider');
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(slider, '27');
      slider.dispatchEvent(new Event('input', { bubbles: true }));
    });
    expect(container.querySelector('.gp-deadzone__value')?.textContent).toBe('27%');

    const previewRequest = deferred();
    const saveRequest = deferred();
    fetchOverride = (input, options = {}) => {
      const url = String(input);
      const method = String(options.method || 'GET').toUpperCase();
      if (url.includes('/retroarch/config/preview') && method === 'POST') return previewRequest.promise;
      if (url.includes('/gamepad/preferences') && method === 'POST') return saveRequest.promise;
      return undefined;
    };

    await clickButton('Finish');
    expect(findButton('Preparing Review')).toBeTruthy();
    expect(container.textContent).not.toContain('Review Controller Setup');
    expect(container.textContent).not.toContain('Controller Setup Complete');

    await act(async () => {
      previewRequest.resolve(jsonResponse(PREVIEW_RESPONSE));
      await Promise.resolve();
    });
    await waitForDom(() => {
      const saveCall = global.fetch.mock.calls.find(([url, options = {}]) => (
        String(url).includes('/gamepad/preferences')
        && String(options.method || 'GET').toUpperCase() === 'POST'
      ));
      expect(saveCall).toBeTruthy();
      expect(container.textContent).not.toContain('Review Controller Setup');
    });

    await act(async () => {
      saveRequest.resolve(jsonResponse({ status: 'saved', source: 'user_tendency' }));
      await Promise.resolve();
    });
    await waitForDom(() => {
      expect(container.textContent).toContain('Review Controller Setup');
      expect(container.textContent).not.toContain('Controller Setup Complete');
      expect(container.textContent).toContain('Applying to emulators becomes available after protected Undo is prepared.');
      expect(findButton('Apply Requires Receipt')).toBeFalsy();
    });

    const previewCall = global.fetch.mock.calls.find(([url]) => String(url).includes('/retroarch/config/preview'));
    const saveCall = global.fetch.mock.calls.find(([url, options = {}]) => (
      String(url).includes('/gamepad/preferences')
      && String(options.method || 'GET').toUpperCase() === 'POST'
    ));
    expect(JSON.parse(previewCall[1].body).deadzone).toBe(0.27);
    expect(JSON.parse(saveCall[1].body).deadzone).toBe(0.27);
    expect(global.fetch.mock.calls.some(([url]) => String(url).includes('/retroarch/config/apply'))).toBe(false);
  });

  test('reports a saved preference truthfully when the live device changes before Review finalizes', async () => {
    await startGuidedWizard();
    const gamepad = await mapFirstInputThenSkipToCalibration();
    const saveRequest = deferred();
    fetchOverride = (input, options = {}) => {
      const url = String(input);
      const method = String(options.method || 'GET').toUpperCase();
      if (url.includes('/gamepad/preferences') && method === 'POST') return saveRequest.promise;
      return undefined;
    };

    await clickButton('Finish');
    await waitForDom(() => {
      const saveCall = global.fetch.mock.calls.find(([url, options = {}]) => (
        String(url).includes('/gamepad/preferences')
        && String(options.method || 'GET').toUpperCase() === 'POST'
      ));
      expect(saveCall).toBeTruthy();
    });

    const disconnectEvent = new Event('gamepaddisconnected');
    Object.defineProperty(disconnectEvent, 'gamepad', { value: gamepad });
    await act(async () => {
      window.dispatchEvent(disconnectEvent);
      saveRequest.resolve(jsonResponse({ status: 'saved', source: 'user_tendency' }));
      await Promise.resolve();
    });
    await waitForDom(() => {
      expect(container.textContent).toContain('Preferences were saved, but Review was not finalized');
      expect(container.textContent).toContain('Analog Stick Calibration');
      expect(container.textContent).not.toContain('Review Controller Setup');
      expect(container.textContent).not.toContain('Controller Setup Complete');
    });
  });

  test.each(['preview', 'save'])('%s failure remains visible in Calibration and never announces Complete', async (failurePoint) => {
    jest.spyOn(console, 'error').mockImplementation(() => {});
    await startGuidedWizard();
    await mapFirstInputThenSkipToCalibration();
    fetchOverride = (input, options = {}) => {
      const url = String(input);
      const method = String(options.method || 'GET').toUpperCase();
      if (failurePoint === 'preview' && url.includes('/retroarch/config/preview')) {
        return jsonResponse({ detail: 'Preview unavailable' }, { ok: false, status: 503, statusText: 'Unavailable' });
      }
      if (failurePoint === 'save' && url.includes('/gamepad/preferences') && method === 'POST') {
        return jsonResponse({ detail: 'Save unavailable' }, { ok: false, status: 500, statusText: 'Error' });
      }
      return undefined;
    };

    await clickButton('Finish');
    await waitForDom(() => {
      expect(container.textContent).toContain('Analog Stick Calibration');
      expect(container.textContent).toContain('Setup is not complete.');
      expect(container.textContent).not.toContain('Review Controller Setup');
      expect(container.textContent).not.toContain('Controller Setup Complete');
    });
    if (failurePoint === 'preview') {
      expect(global.fetch.mock.calls.some(([url, options = {}]) => (
        String(url).includes('/gamepad/preferences')
        && String(options.method || 'GET').toUpperCase() === 'POST'
      ))).toBe(false);
    }
  });

  test('rejects a duplicate physical input without advancing the next mapping instruction', async () => {
    await startGuidedWizard();
    const buttons = Array.from({ length: 16 }, () => ({ pressed: false, value: 0 }));
    const gamepad = {
      axes: [0, 0, 0, 0, 0, 0, 0, 0],
      buttons,
      connected: true,
      id: '8BitDo Ultimate Test Controller',
      index: 0,
    };
    gamepads = [gamepad];

    buttons[0] = { pressed: true, value: 1 };
    await runLatestAnimationFrame();
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 700));
    });
    await waitForDom(() => {
      expect(container.textContent).toContain('D-Pad DOWN');
      expect(container.textContent).toContain('1 / 16');
    });

    buttons[0] = { pressed: false, value: 0 };
    await runLatestAnimationFrame();
    buttons[0] = { pressed: true, value: 1 };
    await runLatestAnimationFrame();

    await waitForDom(() => {
      expect(container.textContent).toContain('already belongs to D-Pad UP');
      expect(container.textContent).toContain('D-Pad DOWN');
      expect(container.textContent).toContain('1 / 16');
    });
  });
});

const RPCS3_STANDARD_PREFERENCES = {
  status: 'ok',
  source: 'global_fallback',
  preferences: {
    profile_id: '8bitdo_ultimate',
    mappings: {
      up: 12,
      down: 13,
      left: 14,
      right: 15,
      b: 0,
      a: 1,
      y: 2,
      x: 3,
      l: 4,
      r: 5,
      zl: 6,
      zr: 7,
      select: 8,
      start: 9,
      l3: 10,
      r3: 11,
    },
    deadzone: 0.15,
    calibration: {
      lx_range: [-1, 1],
      ly_range: [-1, 1],
      rx_range: [-1, 1],
      ry_range: [-1, 1],
    },
  },
};

const rpcS3Presence = ({ proven = false, topology = 4, activeCapture = null } = {}) => ({
  contract: 'controller_hotplug_presence.v1',
  candidate_transport_present_count: 2,
  endpoint_awake_count: proven ? 4 : 2,
  identity_proven_count: proven ? 2 : 0,
  topology_generation: topology,
  active_capture: activeCapture,
  proofs: proven
    ? [
        { player: 1, device_id: 'opaque-left', identity_proven: true, expires_in_seconds: 240 },
        { player: 2, device_id: 'opaque-right', identity_proven: true, expires_in_seconds: 240 },
      ]
    : [],
});

const rpcS3Devices = (proven = false) => ({
  devices: [
    {
      device_id: 'opaque-left',
      controller_domain: proven ? 'controller_wizard' : 'identity_unresolved',
      selectable_by_wizard: proven,
      identity_proven: proven,
      endpoint_awake: proven,
      presence_contract: proven ? 'controller_hotplug_presence.v1' : undefined,
      presence_proof_method: proven ? 'controlled_endpoint_cycle.v1' : undefined,
      presence_proof_player: proven ? 1 : undefined,
      presence_proof_expires_in_seconds: proven ? 240 : undefined,
      xinput: true,
      suggested_role: 'gamepad',
    },
    {
      device_id: 'opaque-right',
      controller_domain: proven ? 'controller_wizard' : 'identity_unresolved',
      selectable_by_wizard: proven,
      identity_proven: proven,
      endpoint_awake: proven,
      presence_contract: proven ? 'controller_hotplug_presence.v1' : undefined,
      presence_proof_method: proven ? 'controlled_endpoint_cycle.v1' : undefined,
      presence_proof_player: proven ? 2 : undefined,
      presence_proof_expires_in_seconds: proven ? 240 : undefined,
      xinput: true,
      suggested_role: 'gamepad',
    },
    {
      device_id: 'opaque-pacto',
      controller_domain: 'controller_chuck',
      selectable_by_wizard: false,
      xinput: true,
      suggested_role: 'arcade_encoder',
    },
  ],
  ignored_devices: [],
});

const RPCS3_SETUP_PREVIEW = {
  status: 'preview_ready',
  preview_id: 'b'.repeat(32),
  preview_digest: 'd'.repeat(64),
  inventory_version: 'console_wizard_certified_inventory.v1',
  players: [
    { player: 1, profile_id: '8bitdo_ultimate', device_id: 'opaque-left' },
    { player: 2, profile_id: '8bitdo_ultimate', device_id: 'opaque-right' },
  ],
  lanes: [
    {
      domain_id: 'rpcs3',
      status: 'ready',
      requested_players: [1, 2],
      certified_players: [1, 2],
      planned_players: [1, 2],
      rollback_ready: true,
      target_files: [
        'LaunchBox/Emulators/rpcs3/config/input_configs/active_profiles.yml',
        'LaunchBox/Emulators/rpcs3/config/input_configs/global/Default.yml',
        'LaunchBox/Emulators/rpcs3/config/config.yml',
      ],
    },
  ],
  confirmation_text: 'Apply this external-controller setup to 1 reviewed emulator lane.',
};

const RPCS3_SETUP_RECEIPT = {
  schema: 'console_wizard_setup_receipt.v1',
  receipt_id: 'a'.repeat(32),
  preview_digest: 'd'.repeat(64),
  inventory_version: 'console_wizard_certified_inventory.v1',
  cabinet_id: 'cabinet-test',
  user_profile_id: 'guest',
  created_at: '2026-08-06T12:00:00Z',
  status: 'completed',
  preferences: {
    status: 'applied',
    before_hash: '1'.repeat(64),
    after_hash: '2'.repeat(64),
    rollback_ready: true,
  },
  lanes: [
    {
      domain_id: 'rpcs3',
      status: 'applied',
      players: [1, 2],
      target_files: [
        {
          relative_path: 'LaunchBox/Emulators/rpcs3/config/input_configs/active_profiles.yml',
          before_exists: true,
          before_hash: '6'.repeat(64),
          after_exists: true,
          after_hash: '3'.repeat(64),
        },
        {
          relative_path: 'LaunchBox/Emulators/rpcs3/config/input_configs/global/Default.yml',
          before_exists: true,
          before_hash: '7'.repeat(64),
          after_exists: true,
          after_hash: '4'.repeat(64),
        },
        {
          relative_path: 'LaunchBox/Emulators/rpcs3/config/config.yml',
          before_exists: true,
          before_hash: '8'.repeat(64),
          after_exists: true,
          after_hash: '5'.repeat(64),
        },
      ],
    },
  ],
  undo: { eligible: true, latest_receipt_only: true },
  recovery_required: false,
};

const rpcS3RolledBackReceipt = () => ({
  ...RPCS3_SETUP_RECEIPT,
  status: 'rolled_back',
  preferences: {
    ...RPCS3_SETUP_RECEIPT.preferences,
    status: 'rolled_back',
    after_hash: RPCS3_SETUP_RECEIPT.preferences.before_hash,
  },
  lanes: RPCS3_SETUP_RECEIPT.lanes.map((lane) => ({
    ...lane,
    status: 'rolled_back',
    target_files: lane.target_files.map((target) => ({
      ...target,
      after_exists: target.before_exists,
      after_hash: target.before_hash,
    })),
  })),
  undo: { eligible: false, latest_receipt_only: true },
});

const rpcS3NothingChangedReceipt = () => ({
  ...RPCS3_SETUP_RECEIPT,
  status: 'nothing_changed',
  preferences: {
    ...RPCS3_SETUP_RECEIPT.preferences,
    status: 'unchanged',
    after_hash: RPCS3_SETUP_RECEIPT.preferences.before_hash,
  },
  lanes: RPCS3_SETUP_RECEIPT.lanes.map((lane) => ({
    ...lane,
    status: 'unchanged',
    target_files: lane.target_files.map((target) => ({
      ...target,
      after_exists: target.before_exists,
      after_hash: target.before_hash,
    })),
  })),
  undo: { eligible: false, latest_receipt_only: true },
});

const RPCS3_CANONICAL_TARGETS = RPCS3_SETUP_PREVIEW.lanes[0].target_files;
const RPCS3_INVALID_TARGET_CASES = [
  ['absolute target', [`C:/${RPCS3_CANONICAL_TARGETS[0]}`, ...RPCS3_CANONICAL_TARGETS.slice(1)]],
  ['parent traversal target', [`../${RPCS3_CANONICAL_TARGETS[0]}`, ...RPCS3_CANONICAL_TARGETS.slice(1)]],
  ['arbitrary prefix target', [`unsafe/${RPCS3_CANONICAL_TARGETS[0]}`, ...RPCS3_CANONICAL_TARGETS.slice(1)]],
  ['duplicate target', [RPCS3_CANONICAL_TARGETS[0], RPCS3_CANONICAL_TARGETS[0], RPCS3_CANONICAL_TARGETS[2]]],
];

describe('RPCS3 controller identity transaction card', () => {
  let container;
  let root;
  let visibilityStateDescriptor;

  const flushRpcS3Ui = async () => {
    await act(async () => {
      for (let index = 0; index < 12; index += 1) await Promise.resolve();
    });
  };

  const clickRpcS3Button = async (label) => {
    const button = Array.from(container.querySelectorAll('button'))
      .find((candidate) => candidate.textContent.replace(/\s+/g, ' ').includes(label));
    expect(button).toBeTruthy();
    await act(async () => {
      button.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    await flushRpcS3Ui();
    return button;
  };

  const renderRpcS3Card = async (fetchJSON, userProfileId = 'guest', speechCoordinator) => {
    await act(async () => {
      root.render(
        <AutoConfigureSection
          fetchJSON={fetchJSON}
          userProfileId={userProfileId}
          userDisplayName="Guest"
          speechCoordinator={speechCoordinator}
        />,
      );
    });
    await act(async () => {
      jest.advanceTimersByTime(0);
      await Promise.resolve();
    });
    await flushRpcS3Ui();
  };

  const rerenderRpcS3Card = async (fetchJSON, userProfileId, speechCoordinator) => {
    await act(async () => {
      root.render(
        <AutoConfigureSection
          fetchJSON={fetchJSON}
          userProfileId={userProfileId}
          userDisplayName="Guest"
          speechCoordinator={speechCoordinator}
        />,
      );
      await Promise.resolve();
    });
    await flushRpcS3Ui();
  };

  const setDocumentVisibility = async (value) => {
    Object.defineProperty(document, 'visibilityState', {
      configurable: true,
      value,
    });
    await act(async () => {
      document.dispatchEvent(new Event('visibilitychange'));
      await Promise.resolve();
    });
  };

  beforeEach(() => {
    global.IS_REACT_ACT_ENVIRONMENT = true;
    jest.useFakeTimers();
    document.body.innerHTML = '';
    visibilityStateDescriptor = Object.getOwnPropertyDescriptor(document, 'visibilityState');
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(async () => {
    if (root) {
      await act(async () => {
        root.unmount();
      });
    }
    jest.clearAllTimers();
    jest.useRealTimers();
    if (visibilityStateDescriptor) {
      Object.defineProperty(document, 'visibilityState', visibilityStateDescriptor);
    } else {
      delete document.visibilityState;
    }
    document.body.innerHTML = '';
    delete global.IS_REACT_ACT_ENVIRONMENT;
  });

  test('renders authoritative presence, visibly excludes Pacto, and never overlaps idle polls', async () => {
    const secondPresence = deferred();
    let presenceCalls = 0;
    const fetchJSON = jest.fn(async (path) => {
      if (path.endsWith('/devices/presence')) {
        presenceCalls += 1;
        if (presenceCalls === 2) return secondPresence.promise;
        return rpcS3Presence();
      }
      if (path.includes('/console_wizard/devices?')) return rpcS3Devices(false);
      if (path.endsWith('/setup/status')) return { status: 'ready', recovery_required: false };
      if (path.includes('/gamepad/preferences')) return RPCS3_STANDARD_PREFERENCES;
      return {};
    });

    await renderRpcS3Card(fetchJSON);
    expect(container.textContent).toContain('Controller identity and RPCS3 setup');
    expect(container.textContent).toContain('Receivers: 2');
    expect(container.textContent).toContain('Awake XInput endpoints: 2');
    expect(container.textContent).toContain('Pacto / Controller Chuck: detected and excluded');
    expect(container.textContent).toContain('P1-left: not proven');

    await act(async () => {
      jest.advanceTimersByTime(2000);
      await Promise.resolve();
    });
    expect(presenceCalls).toBe(2);
    await act(async () => {
      jest.advanceTimersByTime(10000);
      await Promise.resolve();
    });
    expect(presenceCalls).toBe(2);

    await act(async () => {
      secondPresence.resolve(rpcS3Presence());
      await Promise.resolve();
    });
    await flushRpcS3Ui();
    expect(fetchJSON.mock.calls.some(([path]) => path.endsWith('/auto-configure-all'))).toBe(false);
  });

  test.each([
    ['missing proof expiry', (presence) => { delete presence.proofs[0].expires_in_seconds; }],
    ['NaN proof expiry', (presence) => { presence.proofs[0].expires_in_seconds = Number.NaN; }],
    ['zero proof expiry', (presence) => { presence.proofs[0].expires_in_seconds = 0; }],
    ['negative proof expiry', (presence) => { presence.proofs[0].expires_in_seconds = -1; }],
    ['numeric-string proof expiry', (presence) => { presence.proofs[0].expires_in_seconds = '240'; }],
    ['missing live-device expiry', (_presence, devices) => { delete devices.devices[0].presence_proof_expires_in_seconds; }],
    ['NaN live-device expiry', (_presence, devices) => { devices.devices[0].presence_proof_expires_in_seconds = Number.NaN; }],
    ['zero live-device expiry', (_presence, devices) => { devices.devices[0].presence_proof_expires_in_seconds = 0; }],
    ['negative live-device expiry', (_presence, devices) => { devices.devices[0].presence_proof_expires_in_seconds = -1; }],
    ['numeric-string live-device expiry', (_presence, devices) => { devices.devices[0].presence_proof_expires_in_seconds = '240'; }],
    ['numeric-string proof player', (presence) => { presence.proofs[0].player = '1'; }],
    ['numeric-string live-device proof player', (_presence, devices) => { devices.devices[0].presence_proof_player = '1'; }],
  ])('fails closed before Preview for %s', async (_label, mutate) => {
    const presence = rpcS3Presence({ proven: true });
    const devices = rpcS3Devices(true);
    mutate(presence, devices);
    const fetchJSON = jest.fn(async (path) => {
      if (path.endsWith('/devices/presence')) return presence;
      if (path.includes('/console_wizard/devices?')) return devices;
      if (path.endsWith('/setup/status')) return { status: 'ready', recovery_required: false };
      if (path.includes('/gamepad/preferences')) return RPCS3_STANDARD_PREFERENCES;
      if (path.endsWith('/setup/preview')) return RPCS3_SETUP_PREVIEW;
      return {};
    });

    await renderRpcS3Card(fetchJSON);
    const previewButton = Array.from(container.querySelectorAll('button'))
      .find((button) => button.textContent.includes('PREVIEW RPCS3 ONLY'));
    expect(previewButton).toBeTruthy();
    expect(previewButton.disabled).toBe(true);
    await act(async () => {
      previewButton.click();
      await Promise.resolve();
    });
    expect(fetchJSON.mock.calls.filter(([path]) => path.endsWith('/setup/preview'))).toHaveLength(0);
    expect(container.textContent).toContain('P1-left: not proven');
  });

  test.each(['unmount', 'profile change', 'visibility hide'])(
    'aborts an in-flight idle presence request on %s',
    async (transition) => {
      const pendingPresence = deferred();
      let presenceCalls = 0;
      let idleSignal = null;
      const fetchJSON = jest.fn(async (path, options = {}) => {
        if (path.endsWith('/devices/presence')) {
          presenceCalls += 1;
          if (presenceCalls === 1) {
            idleSignal = options.signal;
            idleSignal.addEventListener('abort', () => {
              const abortError = new Error('Idle presence request aborted');
              abortError.name = 'AbortError';
              pendingPresence.reject(abortError);
            }, { once: true });
            return pendingPresence.promise;
          }
          return rpcS3Presence();
        }
        if (path.includes('/console_wizard/devices?')) return rpcS3Devices(false);
        if (path.endsWith('/setup/status')) return { status: 'ready', recovery_required: false };
        if (path.includes('/gamepad/preferences')) return RPCS3_STANDARD_PREFERENCES;
        return {};
      });

      await renderRpcS3Card(fetchJSON);
      expect(idleSignal).toBeInstanceOf(AbortSignal);
      expect(idleSignal.aborted).toBe(false);

      if (transition === 'unmount') {
        await act(async () => {
          root.unmount();
          await Promise.resolve();
        });
        root = null;
      } else if (transition === 'profile change') {
        await rerenderRpcS3Card(fetchJSON, 'other-profile');
      } else {
        await setDocumentVisibility('hidden');
      }

      expect(idleSignal.aborted).toBe(true);
      await flushRpcS3Ui();
      expect(container.textContent).not.toContain('Controller presence is temporarily unavailable');
    },
  );

  test('keeps capture observe serialized and aborts the in-flight observe when hidden', async () => {
    const pendingObserve = deferred();
    let observeSignal = null;
    const fetchJSON = jest.fn(async (path, options = {}) => {
      if (path.endsWith('/devices/presence')) return rpcS3Presence();
      if (path.includes('/console_wizard/devices?')) return rpcS3Devices(false);
      if (path.endsWith('/setup/status')) return { status: 'ready', recovery_required: false };
      if (path.includes('/gamepad/preferences')) return RPCS3_STANDARD_PREFERENCES;
      if (path.endsWith('/presence-capture/start')) {
        return {
          status: 'stabilizing_baseline',
          capture_id: 'capture-token-serialized',
          next_player: 1,
        };
      }
      if (path.endsWith('/presence-capture/observe')) {
        observeSignal = options.signal;
        observeSignal.addEventListener('abort', () => {
          const abortError = new Error('Capture observe aborted');
          abortError.name = 'AbortError';
          pendingObserve.reject(abortError);
        }, { once: true });
        return pendingObserve.promise;
      }
      return {};
    });

    await renderRpcS3Card(fetchJSON);
    const acknowledgement = container.querySelector('input[type="checkbox"]');
    await act(async () => {
      acknowledgement.click();
      await Promise.resolve();
    });
    await clickRpcS3Button('START P1-LEFT / P2-RIGHT CAPTURE');
    await act(async () => {
      jest.advanceTimersByTime(1000);
      await Promise.resolve();
    });
    expect(fetchJSON.mock.calls.filter(([path]) => path.endsWith('/presence-capture/observe'))).toHaveLength(1);
    await act(async () => {
      jest.advanceTimersByTime(10000);
      await Promise.resolve();
    });
    expect(fetchJSON.mock.calls.filter(([path]) => path.endsWith('/presence-capture/observe'))).toHaveLength(1);
    expect(observeSignal.aborted).toBe(false);

    await setDocumentVisibility('hidden');
    expect(observeSignal.aborted).toBe(true);
    await flushRpcS3Ui();
  });

  test('guides P1 then P2 and previews two distinct controllers with cloned standard mappings', async () => {
    let captureComplete = false;
    const observeResponses = [
      { status: 'baseline_ready', capture_id: 'capture-token-1234567890', next_player: 1, instruction: 'Wake only player 1.' },
      { status: 'candidate_detected', capture_id: 'capture-token-1234567890', next_player: 1, instruction: 'Power player 1 off.' },
      { status: 'candidate_off_verified', capture_id: 'capture-token-1234567890', next_player: 1, instruction: 'Power player 1 back on.' },
      { status: 'stabilizing', capture_id: 'capture-token-1234567890', next_player: 1, instruction: 'Keep player 1 awake.' },
      { status: 'player_verified', capture_id: 'capture-token-1234567890', verified_player: 1, next_player: 2, instruction: 'Keep P1 awake before waking player 2.' },
      { status: 'baseline_ready', capture_id: 'capture-token-1234567890', next_player: 2, instruction: 'Wake only player 2.' },
      { status: 'candidate_detected', capture_id: 'capture-token-1234567890', next_player: 2, instruction: 'Power player 2 off.' },
      { status: 'candidate_off_verified', capture_id: 'capture-token-1234567890', next_player: 2, instruction: 'Power player 2 back on.' },
      { status: 'stabilizing', capture_id: 'capture-token-1234567890', next_player: 2, instruction: 'Keep player 2 awake.' },
      { status: 'complete', capture_id: 'capture-token-1234567890', verified_player: 2, verified_players: 2 },
    ];
    const fetchJSON = jest.fn(async (path, options = {}) => {
      if (path.endsWith('/devices/presence')) return rpcS3Presence({ proven: captureComplete });
      if (path.includes('/console_wizard/devices?')) return rpcS3Devices(captureComplete);
      if (path.endsWith('/setup/status')) return { status: 'ready', recovery_required: false };
      if (path.includes('/gamepad/preferences')) return RPCS3_STANDARD_PREFERENCES;
      if (path.endsWith('/presence-capture/start')) {
        expect(options).toMatchObject({ method: 'POST', scope: 'config', body: { players: 2 } });
        return {
          status: 'stabilizing_baseline',
          capture_id: 'capture-token-1234567890',
          next_player: 1,
          instruction: 'Keep both handhelds asleep.',
        };
      }
      if (path.endsWith('/presence-capture/observe')) {
        const response = observeResponses.shift();
        if (response.status === 'complete') captureComplete = true;
        return response;
      }
      if (path.endsWith('/setup/preview')) return RPCS3_SETUP_PREVIEW;
      return {};
    });

    await renderRpcS3Card(fetchJSON);
    const acknowledgement = container.querySelector('input[type="checkbox"]');
    await act(async () => {
      acknowledgement.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    const startButton = Array.from(container.querySelectorAll('button'))
      .find((button) => button.textContent.includes('START P1-LEFT / P2-RIGHT CAPTURE'));
    await act(async () => {
      startButton.dispatchEvent(new MouseEvent('click', { bubbles: true }));
      startButton.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    await flushRpcS3Ui();
    expect(fetchJSON.mock.calls.filter(([path]) => path.endsWith('/presence-capture/start'))).toHaveLength(1);

    for (let index = 0; index < 10; index += 1) {
      await act(async () => {
        jest.advanceTimersByTime(1000);
        await Promise.resolve();
      });
      await flushRpcS3Ui();
    }
    expect(container.textContent).toContain('P1-left: proven');
    expect(container.textContent).toContain('P2-right: proven');

    const previewButton = Array.from(container.querySelectorAll('button'))
      .find((button) => button.textContent.includes('PREVIEW RPCS3 ONLY'));
    await act(async () => {
      previewButton.dispatchEvent(new MouseEvent('click', { bubbles: true }));
      previewButton.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    await flushRpcS3Ui();
    const previewCalls = fetchJSON.mock.calls.filter(([path]) => path.endsWith('/setup/preview'));
    expect(previewCalls).toHaveLength(1);
    const previewCall = previewCalls[0];
    expect(previewCall).toBeTruthy();
    expect(previewCall[1]).toMatchObject({ method: 'POST', scope: 'state' });
    const body = previewCall[1].body;
    expect(body.target_domain).toBe('rpcs3');
    expect(body.players.map((player) => player.player)).toEqual([1, 2]);
    expect(body.players.map((player) => player.device_id)).toEqual(['opaque-left', 'opaque-right']);
    expect(body.players[0].mappings).toEqual(RPCS3_STANDARD_PREFERENCES.preferences.mappings);
    expect(body.players[0].mappings).not.toBe(body.players[1].mappings);
    expect(body.players[0].calibration).not.toBe(body.players[1].calibration);
    expect(container.textContent).toContain('RPCS3-only preview ready');
    expect(fetchJSON.mock.calls.some(([path]) => path.endsWith('/auto-configure-all'))).toBe(false);
  });

  test.each([
    [
      'swapped player identities',
      [
        { player: 1, profile_id: '8bitdo_ultimate', device_id: 'opaque-right' },
        { player: 2, profile_id: '8bitdo_ultimate', device_id: 'opaque-left' },
      ],
    ],
    [
      'a stale foreign device identity',
      [
        { player: 1, profile_id: '8bitdo_ultimate', device_id: 'opaque-left' },
        { player: 2, profile_id: '8bitdo_ultimate', device_id: 'opaque-stale' },
      ],
    ],
  ])('rejects an RPCS3 preview with %s', async (_label, players) => {
    const invalidPreview = { ...RPCS3_SETUP_PREVIEW, players };
    const fetchJSON = jest.fn(async (path) => {
      if (path.endsWith('/devices/presence')) return rpcS3Presence({ proven: true });
      if (path.includes('/console_wizard/devices?')) return rpcS3Devices(true);
      if (path.endsWith('/setup/status')) return { status: 'ready', recovery_required: false };
      if (path.includes('/gamepad/preferences')) return RPCS3_STANDARD_PREFERENCES;
      if (path.endsWith('/setup/preview')) return invalidPreview;
      return {};
    });

    await renderRpcS3Card(fetchJSON);
    await clickRpcS3Button('PREVIEW RPCS3 ONLY');

    expect(container.textContent).toContain('RPCS3 preview did not return one rollback-ready P1/P2 lane');
    expect(container.textContent).not.toContain('RPCS3-only preview ready');
    expect(container.textContent).not.toContain('APPLY REVIEWED RPCS3 CONFIG');
  });

  test.each(RPCS3_INVALID_TARGET_CASES)('rejects a preview containing an %s', async (_label, targetFiles) => {
    const invalidPreview = {
      ...RPCS3_SETUP_PREVIEW,
      lanes: RPCS3_SETUP_PREVIEW.lanes.map((lane) => ({ ...lane, target_files: targetFiles })),
    };
    const fetchJSON = jest.fn(async (path) => {
      if (path.endsWith('/devices/presence')) return rpcS3Presence({ proven: true });
      if (path.includes('/console_wizard/devices?')) return rpcS3Devices(true);
      if (path.endsWith('/setup/status')) return { status: 'ready', recovery_required: false };
      if (path.includes('/gamepad/preferences')) return RPCS3_STANDARD_PREFERENCES;
      if (path.endsWith('/setup/preview')) return invalidPreview;
      return {};
    });

    await renderRpcS3Card(fetchJSON);
    await clickRpcS3Button('PREVIEW RPCS3 ONLY');

    expect(container.textContent).toContain('RPCS3 preview did not return one rollback-ready P1/P2 lane');
    expect(container.textContent).not.toContain('RPCS3-only preview ready');
    expect(container.textContent).not.toContain('APPLY REVIEWED RPCS3 CONFIG');
  });

  test.each(RPCS3_INVALID_TARGET_CASES)('never trusts an Apply receipt containing an %s', async (_label, targetFiles) => {
    const invalidReceipt = {
      ...RPCS3_SETUP_RECEIPT,
      lanes: RPCS3_SETUP_RECEIPT.lanes.map((lane) => ({
        ...lane,
        target_files: lane.target_files.map((target, index) => ({
          ...target,
          relative_path: targetFiles[index],
        })),
      })),
    };
    const fetchJSON = jest.fn(async (path) => {
      if (path.endsWith('/devices/presence')) return rpcS3Presence({ proven: true });
      if (path.includes('/console_wizard/devices?')) return rpcS3Devices(true);
      if (path.endsWith('/setup/status')) return {
        status: 'ready',
        recovery_required: false,
        latest_receipt_id: null,
      };
      if (path.includes('/gamepad/preferences')) return RPCS3_STANDARD_PREFERENCES;
      if (path.endsWith('/setup/preview')) return RPCS3_SETUP_PREVIEW;
      if (path.endsWith('/setup/apply')) return invalidReceipt;
      return {};
    });

    await renderRpcS3Card(fetchJSON);
    await clickRpcS3Button('PREVIEW RPCS3 ONLY');
    await clickRpcS3Button('APPLY REVIEWED RPCS3 CONFIG');

    expect(container.textContent).toContain('three-file native readback receipt');
    expect(container.textContent).not.toContain('RPCS3 Apply and native readback verified');
    expect(container.textContent).not.toContain('UNDO RPCS3 APPLY');
  });

  test.each([
    ['completed_with_failures', { ...RPCS3_SETUP_RECEIPT, status: 'completed_with_failures' }],
    [
      'recovery-required',
      {
        ...RPCS3_SETUP_RECEIPT,
        status: 'recovery_required',
        recovery_required: true,
        undo: { eligible: false, latest_receipt_only: true },
      },
    ],
    ['malformed', { status: 'completed', receipt_id: RPCS3_SETUP_RECEIPT.receipt_id }],
  ])('never renders a %s Apply response as trusted success', async (_label, invalidReceipt) => {
    const fetchJSON = jest.fn(async (path) => {
      if (path.endsWith('/devices/presence')) return rpcS3Presence({ proven: true });
      if (path.includes('/console_wizard/devices?')) return rpcS3Devices(true);
      if (path.endsWith('/setup/status')) return {
        status: 'ready',
        recovery_required: false,
        latest_receipt_id: null,
      };
      if (path.includes('/gamepad/preferences')) return RPCS3_STANDARD_PREFERENCES;
      if (path.endsWith('/setup/preview')) return RPCS3_SETUP_PREVIEW;
      if (path.endsWith('/setup/apply')) return invalidReceipt;
      return {};
    });

    await renderRpcS3Card(fetchJSON);
    await clickRpcS3Button('PREVIEW RPCS3 ONLY');
    await clickRpcS3Button('APPLY REVIEWED RPCS3 CONFIG');

    expect(container.textContent).toContain('three-file native readback receipt');
    expect(container.textContent).not.toContain('RPCS3 Apply and native readback verified');
    expect(container.textContent).not.toContain('UNDO RPCS3 APPLY');
  });

  test('a profile change during Apply status reconciliation cannot publish the old failure', async () => {
    const reconciliation = deferred();
    let applyReturned = false;
    let reconciliationStarted = false;
    const fetchJSON = jest.fn(async (path, options = {}) => {
      if (path.endsWith('/devices/presence')) return rpcS3Presence({ proven: true });
      if (path.includes('/console_wizard/devices?')) return rpcS3Devices(true);
      if (path.endsWith('/setup/status')) {
        if (applyReturned && !reconciliationStarted) {
          reconciliationStarted = true;
          expect(options.signal).toBeUndefined();
          return reconciliation.promise;
        }
        return { status: 'ready', recovery_required: false, latest_receipt_id: null };
      }
      if (path.includes('/gamepad/preferences')) return RPCS3_STANDARD_PREFERENCES;
      if (path.endsWith('/setup/preview')) return RPCS3_SETUP_PREVIEW;
      if (path.endsWith('/setup/apply')) {
        applyReturned = true;
        return { status: 'completed', receipt_id: RPCS3_SETUP_RECEIPT.receipt_id };
      }
      return {};
    });

    await renderRpcS3Card(fetchJSON);
    await clickRpcS3Button('PREVIEW RPCS3 ONLY');
    await clickRpcS3Button('APPLY REVIEWED RPCS3 CONFIG');
    expect(reconciliationStarted).toBe(true);

    await rerenderRpcS3Card(fetchJSON, 'other-profile');
    reconciliation.resolve({ status: 'ready', recovery_required: false, latest_receipt_id: null });
    await flushRpcS3Ui();

    expect(container.textContent).not.toContain('three-file native readback receipt');
    expect(container.textContent).not.toContain('RPCS3 Apply and native readback verified');
    expect(container.textContent).not.toContain('UNDO RPCS3 APPLY');
  });

  test('a profile change during Undo status reconciliation cannot restore the old receipt or error', async () => {
    const reconciliation = deferred();
    let applied = false;
    let revertFailed = false;
    let reconciliationStarted = false;
    const fetchJSON = jest.fn(async (path, options = {}) => {
      if (path.endsWith('/devices/presence')) return rpcS3Presence({ proven: true });
      if (path.includes('/console_wizard/devices?')) return rpcS3Devices(true);
      if (path.endsWith('/setup/status')) {
        if (revertFailed && !reconciliationStarted) {
          reconciliationStarted = true;
          expect(options.signal).toBeUndefined();
          return reconciliation.promise;
        }
        return {
          status: 'ready',
          recovery_required: false,
          latest_receipt_id: applied ? RPCS3_SETUP_RECEIPT.receipt_id : null,
        };
      }
      if (path.includes('/gamepad/preferences')) return RPCS3_STANDARD_PREFERENCES;
      if (path.endsWith('/setup/preview')) return RPCS3_SETUP_PREVIEW;
      if (path.endsWith('/setup/apply')) {
        applied = true;
        return RPCS3_SETUP_RECEIPT;
      }
      if (path.endsWith('/setup/revert')) {
        revertFailed = true;
        throw new Error('Old-profile Undo transport outcome is unknown');
      }
      return {};
    });

    await renderRpcS3Card(fetchJSON);
    await clickRpcS3Button('PREVIEW RPCS3 ONLY');
    await clickRpcS3Button('APPLY REVIEWED RPCS3 CONFIG');
    await clickRpcS3Button('UNDO RPCS3 APPLY');
    expect(reconciliationStarted).toBe(true);

    await rerenderRpcS3Card(fetchJSON, 'other-profile');
    reconciliation.resolve({
      status: 'ready',
      recovery_required: false,
      latest_receipt_id: RPCS3_SETUP_RECEIPT.receipt_id,
    });
    await flushRpcS3Ui();

    expect(container.textContent).not.toContain('Old-profile Undo transport outcome is unknown');
    expect(container.textContent).not.toContain('RPCS3 Apply and native readback verified');
    expect(container.textContent).not.toContain('UNDO RPCS3 APPLY');
  });

  test('invalidates a reviewed preview when proof expires or topology changes', async () => {
    let proven = true;
    let topology = 4;
    const fetchJSON = jest.fn(async (path) => {
      if (path.endsWith('/devices/presence')) return rpcS3Presence({ proven, topology });
      if (path.includes('/console_wizard/devices?')) return rpcS3Devices(proven);
      if (path.endsWith('/setup/status')) return { status: 'ready', recovery_required: false };
      if (path.includes('/gamepad/preferences')) return RPCS3_STANDARD_PREFERENCES;
      if (path.endsWith('/setup/preview')) return RPCS3_SETUP_PREVIEW;
      return {};
    });

    await renderRpcS3Card(fetchJSON);
    await clickRpcS3Button('PREVIEW RPCS3 ONLY');
    expect(container.textContent).toContain('RPCS3-only preview ready');
    proven = false;
    topology = 5;
    await act(async () => {
      jest.advanceTimersByTime(2000);
      await Promise.resolve();
    });
    await flushRpcS3Ui();
    expect(container.textContent).toContain('preview expired because controller proof or topology changed');
    expect(container.textContent).not.toContain('APPLY REVIEWED RPCS3 CONFIG');
  });

  test('applies with one stable UUID, renders native readback, and undoes the latest receipt', async () => {
    let applied = false;
    const rolledBackReceipt = rpcS3RolledBackReceipt();
    const fetchJSON = jest.fn(async (path) => {
      if (path.endsWith('/devices/presence')) return rpcS3Presence({ proven: true });
      if (path.includes('/console_wizard/devices?')) return rpcS3Devices(true);
      if (path.endsWith('/setup/status')) {
        return {
          status: 'ready',
          recovery_required: false,
          latest_receipt_id: applied ? RPCS3_SETUP_RECEIPT.receipt_id : null,
        };
      }
      if (path.includes('/gamepad/preferences')) return RPCS3_STANDARD_PREFERENCES;
      if (path.endsWith('/setup/preview')) return RPCS3_SETUP_PREVIEW;
      if (path.endsWith('/setup/apply')) {
        applied = true;
        return RPCS3_SETUP_RECEIPT;
      }
      if (path.endsWith('/setup/revert')) {
        applied = false;
        return rolledBackReceipt;
      }
      return {};
    });

    await renderRpcS3Card(fetchJSON);
    await clickRpcS3Button('PREVIEW RPCS3 ONLY');
    const applyButton = Array.from(container.querySelectorAll('button'))
      .find((button) => button.textContent.includes('APPLY REVIEWED RPCS3 CONFIG'));
    await act(async () => {
      applyButton.dispatchEvent(new MouseEvent('click', { bubbles: true }));
      applyButton.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    await flushRpcS3Ui();
    const applyCalls = fetchJSON.mock.calls.filter(([path]) => path.endsWith('/setup/apply'));
    expect(applyCalls).toHaveLength(1);
    expect(applyCalls[0][1]).toMatchObject({
      method: 'POST',
      scope: 'config',
      body: {
        preview_id: RPCS3_SETUP_PREVIEW.preview_id,
        preview_digest: RPCS3_SETUP_PREVIEW.preview_digest,
        confirmation: 'APPLY CONSOLE CONTROLLER SETUP',
      },
    });
    expect(applyCalls[0][1].body.idempotency_key).toMatch(/^[0-9a-f-]{36}$/i);
    expect(container.textContent).toContain('RPCS3 Apply and native readback verified');
    expect(container.textContent).toContain('global/Default.yml');

    const undoButton = Array.from(container.querySelectorAll('button'))
      .find((button) => button.textContent.includes('UNDO RPCS3 APPLY'));
    await act(async () => {
      undoButton.dispatchEvent(new MouseEvent('click', { bubbles: true }));
      undoButton.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    await flushRpcS3Ui();
    const undoCalls = fetchJSON.mock.calls.filter(([path]) => path.endsWith('/setup/revert'));
    expect(undoCalls).toHaveLength(1);
    const undoCall = undoCalls[0];
    expect(undoCall[1]).toMatchObject({
      method: 'POST',
      scope: 'config',
      body: { receipt_id: RPCS3_SETUP_RECEIPT.receipt_id },
    });
    expect(container.textContent).toContain('Exact RPCS3 state restored');
    expect(fetchJSON.mock.calls.some(([path]) => path.endsWith('/auto-configure-all'))).toBe(false);
  });

  test('refreshes and binds mapping preferences so drift blocks Apply before mutation', async () => {
    let currentPreferences = RPCS3_STANDARD_PREFERENCES;
    const fetchJSON = jest.fn(async (path) => {
      if (path.endsWith('/devices/presence')) return rpcS3Presence({ proven: true });
      if (path.includes('/console_wizard/devices?')) return rpcS3Devices(true);
      if (path.endsWith('/setup/status')) return { status: 'ready', recovery_required: false };
      if (path.includes('/gamepad/preferences')) return currentPreferences;
      if (path.endsWith('/setup/preview')) return RPCS3_SETUP_PREVIEW;
      if (path.endsWith('/setup/apply')) return RPCS3_SETUP_RECEIPT;
      return {};
    });

    await renderRpcS3Card(fetchJSON);
    await clickRpcS3Button('PREVIEW RPCS3 ONLY');
    currentPreferences = {
      ...RPCS3_STANDARD_PREFERENCES,
      preferences: {
        ...RPCS3_STANDARD_PREFERENCES.preferences,
        mappings: {
          ...RPCS3_STANDARD_PREFERENCES.preferences.mappings,
          x: 2,
        },
      },
    };
    await clickRpcS3Button('APPLY REVIEWED RPCS3 CONFIG');

    expect(fetchJSON.mock.calls.filter(([path]) => path.endsWith('/setup/apply'))).toHaveLength(0);
    expect(container.textContent).toContain('mapping preferences changed after review; Apply was not sent');
    expect(container.textContent).not.toContain('APPLY REVIEWED RPCS3 CONFIG');
  });

  test('accepts a nothing-changed native readback receipt without offering Undo', async () => {
    const nothingChangedReceipt = rpcS3NothingChangedReceipt();
    const fetchJSON = jest.fn(async (path) => {
      if (path.endsWith('/devices/presence')) return rpcS3Presence({ proven: true });
      if (path.includes('/console_wizard/devices?')) return rpcS3Devices(true);
      if (path.endsWith('/setup/status')) return { status: 'ready', recovery_required: false };
      if (path.includes('/gamepad/preferences')) return RPCS3_STANDARD_PREFERENCES;
      if (path.endsWith('/setup/preview')) return RPCS3_SETUP_PREVIEW;
      if (path.endsWith('/setup/apply')) return nothingChangedReceipt;
      return {};
    });

    await renderRpcS3Card(fetchJSON);
    await clickRpcS3Button('PREVIEW RPCS3 ONLY');
    await clickRpcS3Button('APPLY REVIEWED RPCS3 CONFIG');

    expect(container.textContent).toContain('RPCS3 Apply and native readback verified');
    expect(container.textContent).not.toContain('UNDO RPCS3 APPLY');
    expect(container.textContent).not.toContain('three-file native readback receipt');
  });

  test('narrates each distinct RPCS3 instruction once and cancels the prior owner token', async () => {
    const firstSpeech = deferred();
    const speechCoordinator = {
      speakText: jest.fn()
        .mockReturnValueOnce(firstSpeech.promise)
        .mockResolvedValue(SPOKEN_OUTCOME),
      stopSpeaking: jest.fn().mockReturnValue(true),
      replayVoice: jest.fn().mockResolvedValue(SPOKEN_OUTCOME),
      toggleGuidanceMuted: jest.fn(),
      guidanceMuted: false,
      canReplay: true,
    };
    const observeResponses = [
      {
        status: 'baseline_ready',
        capture_id: 'capture-token-voice-1',
        next_player: 1,
        instruction: 'Wake only player 1.',
      },
      {
        status: 'candidate_detected',
        capture_id: 'capture-token-voice-1',
        next_player: 1,
        instruction: 'Power player 1 off.',
      },
    ];
    const fetchJSON = jest.fn(async (path) => {
      if (path.endsWith('/devices/presence')) return rpcS3Presence();
      if (path.includes('/console_wizard/devices?')) return rpcS3Devices(false);
      if (path.endsWith('/setup/status')) return { status: 'ready', recovery_required: false };
      if (path.includes('/gamepad/preferences')) return RPCS3_STANDARD_PREFERENCES;
      if (path.endsWith('/presence-capture/start')) {
        return {
          status: 'stabilizing_baseline',
          capture_id: 'capture-token-voice-1',
          next_player: 1,
          instruction: 'Keep both handhelds asleep.',
        };
      }
      if (path.endsWith('/presence-capture/observe')) {
        return observeResponses.shift() || {
          status: 'candidate_detected',
          capture_id: 'capture-token-voice-1',
          next_player: 1,
          instruction: 'Power player 1 off.',
        };
      }
      return {};
    });

    await renderRpcS3Card(fetchJSON, 'guest', speechCoordinator);
    await act(async () => {
      for (let index = 0; index < 8; index += 1) await Promise.resolve();
    });
    expect(speechCoordinator.speakText).toHaveBeenCalledTimes(1);
    expect(speechCoordinator.speakText.mock.calls[0][0]).toContain('No live handheld controllers detected yet');
    expect(speechCoordinator.speakText.mock.calls[0][1]).toEqual(expect.objectContaining({
      owner: 'wiz-auto-configure',
      allowRapidRepeat: true,
    }));
    expect(typeof speechCoordinator.speakText.mock.calls[0][1].requestToken).toBe('symbol');
    const firstToken = speechCoordinator.speakText.mock.calls[0][1].requestToken;

    // Same instruction stays mounted: no second speak for the identical descriptor.
    await act(async () => {
      jest.advanceTimersByTime(2000);
      for (let index = 0; index < 8; index += 1) await Promise.resolve();
    });
    expect(speechCoordinator.speakText).toHaveBeenCalledTimes(1);

    const acknowledgement = container.querySelector('input[type="checkbox"]');
    await act(async () => {
      acknowledgement.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    await clickRpcS3Button('START P1-LEFT / P2-RIGHT CAPTURE');
    await act(async () => {
      for (let index = 0; index < 8; index += 1) await Promise.resolve();
    });
    expect(speechCoordinator.stopSpeaking).toHaveBeenCalledWith('wiz-auto-configure', firstToken);
    expect(speechCoordinator.speakText).toHaveBeenCalledTimes(2);
    expect(speechCoordinator.speakText.mock.calls[1][0]).toContain('Keep both handhelds asleep.');

    await act(async () => {
      firstSpeech.resolve(SPOKEN_OUTCOME);
      await firstSpeech.promise;
    });

    await act(async () => {
      jest.advanceTimersByTime(1000);
      for (let index = 0; index < 8; index += 1) await Promise.resolve();
    });
    expect(speechCoordinator.speakText).toHaveBeenCalledTimes(3);
    expect(speechCoordinator.speakText.mock.calls[2][0]).toContain('Wake only player 1.');

    await act(async () => {
      jest.advanceTimersByTime(1000);
      for (let index = 0; index < 8; index += 1) await Promise.resolve();
    });
    expect(speechCoordinator.speakText).toHaveBeenCalledTimes(4);
    expect(speechCoordinator.speakText.mock.calls[3][0]).toContain('Power player 1 off.');

    speechCoordinator.speakText.mock.calls.forEach(([, options]) => {
      expect(options.owner).toBe('wiz-auto-configure');
      expect(typeof options.requestToken).toBe('symbol');
    });
  });
});
