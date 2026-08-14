import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

const WIZ_DIAG_INPUT_FIRST_MISS_MS = 5000;
const WIZ_DIAG_INPUT_SECOND_MISS_MS = 6500;
const WIZ_DIAG_SPEAK_COOLDOWN_MS = 1200;
const WIZ_DIAG_SPEECH_OWNER = 'wiz-gamepad-diagnostic';
const WIZ_DIAG_AXIS_THRESHOLD = 0.55;
const WIZ_DIAG_INPUT_TEST_IDLE = Object.freeze({
  status: 'idle',
  missCount: 0,
  expectedControlKey: '',
  expectedLabel: '',
  message: '',
  latestInput: null,
  startedAt: 0,
  updatedAt: 0,
});

const WIZ_DIAG_ENCODER_BOARD_KEYWORDS = [
  'pactotech',
  'pacto',
  'paxco',
  'pacdrive',
  'pac-drive',
  '2000t',
  '4000t',
  'ultimarc',
  'ipac',
  'i-pac',
  'encoder',
  'arcade board',
  'cabinet',
];

const WIZ_DIAG_BUTTON_CONTROLS = [
  ['a', 'A'],
  ['b', 'B'],
  ['x', 'X'],
  ['y', 'Y'],
  ['l', 'L1'],
  ['r', 'R1'],
  ['zl', 'L2'],
  ['zr', 'R2'],
  ['select', 'Select'],
  ['start', 'Start'],
  ['l3', 'L3'],
  ['r3', 'R3'],
  ['up', 'D-pad Up'],
  ['down', 'D-pad Down'],
  ['left', 'D-pad Left'],
  ['right', 'D-pad Right'],
];

const WIZ_DIAG_AXIS_CONTROLS = [
  { axis: 0, negativeKey: 'left_stick_left', negativeLabel: 'Left Stick Left', positiveKey: 'left_stick_right', positiveLabel: 'Left Stick Right' },
  { axis: 1, negativeKey: 'left_stick_up', negativeLabel: 'Left Stick Up', positiveKey: 'left_stick_down', positiveLabel: 'Left Stick Down' },
  { axis: 2, negativeKey: 'right_stick_left', negativeLabel: 'Right Stick Left', positiveKey: 'right_stick_right', positiveLabel: 'Right Stick Right' },
  { axis: 3, negativeKey: 'right_stick_up', negativeLabel: 'Right Stick Up', positiveKey: 'right_stick_down', positiveLabel: 'Right Stick Down' },
  { axis: 6, negativeKey: 'left', negativeLabel: 'D-pad Left', positiveKey: 'right', positiveLabel: 'D-pad Right' },
  { axis: 7, negativeKey: 'up', negativeLabel: 'D-pad Up', positiveKey: 'down', positiveLabel: 'D-pad Down' },
];

const WIZ_DIAG_CONTROL_ALIASES = Object.freeze({
  a: 'a',
  button_a: 'a',
  south: 'a',
  b: 'b',
  button_b: 'b',
  east: 'b',
  x: 'x',
  button_x: 'x',
  west: 'x',
  y: 'y',
  button_y: 'y',
  north: 'y',
  up: 'up',
  dpad_up: 'up',
  d_pad_up: 'up',
  down: 'down',
  dpad_down: 'down',
  d_pad_down: 'down',
  left: 'left',
  dpad_left: 'left',
  d_pad_left: 'left',
  right: 'right',
  dpad_right: 'right',
  d_pad_right: 'right',
  l: 'l',
  l1: 'l',
  lb: 'l',
  left_bumper: 'l',
  left_shoulder: 'l',
  r: 'r',
  r1: 'r',
  rb: 'r',
  right_bumper: 'r',
  right_shoulder: 'r',
  zl: 'zl',
  l2: 'zl',
  lt: 'zl',
  left_trigger: 'zl',
  zr: 'zr',
  r2: 'zr',
  rt: 'zr',
  right_trigger: 'zr',
  select: 'select',
  back: 'select',
  minus: 'select',
  start: 'start',
  plus: 'start',
  l3: 'l3',
  left_stick_button: 'l3',
  r3: 'r3',
  right_stick_button: 'r3',
});

function normalizeWizardDiagnosticControlKey(value) {
  const text = String(value || '')
    .trim()
    .toLowerCase()
    .replace(/^gamepad[._:-]+/, '')
    .replace(/[.\s-]+/g, '_');
  return WIZ_DIAG_CONTROL_ALIASES[text] || text;
}

function formatWizardDiagnosticControlLabel(value) {
  const key = normalizeWizardDiagnosticControlKey(value);
  const button = WIZ_DIAG_BUTTON_CONTROLS.find(([candidate]) => candidate === key);
  if (button) return button[1];
  const axis = WIZ_DIAG_AXIS_CONTROLS.find((entry) => (
    entry.negativeKey === key || entry.positiveKey === key
  ));
  if (!axis) return String(value || 'input').trim() || 'input';
  return axis.negativeKey === key ? axis.negativeLabel : axis.positiveLabel;
}

function isWizardDiagnosticEncoderGamepad(gamepad = {}) {
  const id = String(gamepad.id || '').toLowerCase();
  return WIZ_DIAG_ENCODER_BOARD_KEYWORDS.some((keyword) => id.includes(keyword));
}

function collectWizardDiagnosticPressedInputs(gamepad = {}) {
  const inputs = [];
  const buttons = Array.isArray(gamepad.buttons) ? gamepad.buttons : [];
  WIZ_DIAG_BUTTON_CONTROLS.forEach(([key, label], index) => {
    const button = buttons[index];
    if (button && (button.pressed || Number(button.value || 0) > 0.75)) {
      inputs.push({ key, label, sourceType: 'button', sourceIndex: index });
    }
  });
  const axes = Array.isArray(gamepad.axes) ? gamepad.axes : [];
  WIZ_DIAG_AXIS_CONTROLS.forEach((control) => {
    const value = Number(axes[control.axis] || 0);
    if (value <= -WIZ_DIAG_AXIS_THRESHOLD) {
      inputs.push({
        key: control.negativeKey,
        label: control.negativeLabel,
        sourceType: 'axis',
        sourceIndex: control.axis,
      });
    }
    if (value >= WIZ_DIAG_AXIS_THRESHOLD) {
      inputs.push({
        key: control.positiveKey,
        label: control.positiveLabel,
        sourceType: 'axis',
        sourceIndex: control.axis,
      });
    }
  });
  return inputs;
}

function readWizardDiagnosticGamepadSnapshot(previousPressed = new Set()) {
  if (typeof navigator === 'undefined' || typeof navigator.getGamepads !== 'function') {
    return {
      supported: false,
      liveGamepadCount: 0,
      encoderGamepadCount: 0,
      pressedInput: null,
      encoderInput: null,
      nextPressedSet: new Set(),
    };
  }

  const gamepads = Array.from(navigator.getGamepads() || []).filter(Boolean);
  const nextPressedSet = new Set();
  let liveGamepadCount = 0;
  let encoderGamepadCount = 0;
  let pressedInput = null;
  let encoderInput = null;

  gamepads.forEach((gamepad) => {
    const isEncoder = isWizardDiagnosticEncoderGamepad(gamepad);
    if (isEncoder) {
      encoderGamepadCount += 1;
    } else {
      liveGamepadCount += 1;
    }

    const inputs = collectWizardDiagnosticPressedInputs(gamepad);
    inputs.forEach((input) => {
      const eventId = `${gamepad.index}:${input.sourceType}:${input.sourceIndex}:${input.key}`;
      nextPressedSet.add(eventId);
      if (previousPressed.has(eventId)) return;
      const payload = {
        ...input,
        controlKey: normalizeWizardDiagnosticControlKey(input.key),
        gamepadId: gamepad.id || `Gamepad ${gamepad.index}`,
        gamepadIndex: gamepad.index,
        eventId,
      };
      if (isEncoder && !encoderInput) {
        encoderInput = payload;
      }
      if (!isEncoder && !pressedInput) {
        pressedInput = payload;
      }
    });
  });

  return {
    supported: true,
    liveGamepadCount,
    encoderGamepadCount,
    pressedInput,
    encoderInput,
    nextPressedSet,
  };
}

export function useWizardGamepadDiagnostics({
  speechCoordinator,
  tendenciesData,
  wizDiagnosticModeActive,
  setWizDiagnosticModeActive,
  fetchJSON,
  logEvent,
  showErrorToast,
  setToast,
  activeUserProfileId,
  ENDPOINTS,
  DEFAULT_SCOPE,
  normalizeWizardControllerScanDevice,
  isWizardGamepadScanDevice,
}) {
  const [wizardDiagnosticInputTest, setWizardDiagnosticInputTest] = useState(() => ({
    ...WIZ_DIAG_INPUT_TEST_IDLE,
  }));
  const wizardDiagnosticPrevPressedRef = useRef(new Set());
  const wizardDiagnosticSpeakCooldownRef = useRef(0);
  const wizardDiagnosticSpeechTokenRef = useRef(null);
  const coordinatorSpeakText = speechCoordinator?.speakText;
  const coordinatorStopSpeaking = speechCoordinator?.stopSpeaking;

  // Controller detection state
  const [detectedControllers, setDetectedControllers] = useState([]);
  const [ignoredWizardControllers, setIgnoredWizardControllers] = useState([]);
  const [wizardDeviceRoutingSaving, setWizardDeviceRoutingSaving] = useState(false);
  const [wizardDeviceRoutingError, setWizardDeviceRoutingError] = useState(null);
  const [backendControllerLabel, setBackendControllerLabel] = useState('');
  const [controllerDetectionLoading, setControllerDetectionLoading] = useState(false);
  const [controllerDetectionError, setControllerDetectionError] = useState(null);

  const wizardSavedGamepadLabel = useMemo(() => {
    const wizardMemory = tendenciesData?.panels?.console_wizard || tendenciesData?.console_wizard || {};
    const preferences = wizardMemory?.gamepad_preferences || wizardMemory?.gamepadPreferences || {};
    const profile = preferences.controller_profile || preferences.controllerProfile || preferences.profile || {};
    if (typeof profile === 'string' && profile.trim()) {
      return profile.trim();
    }
    const label =
      profile.label ||
      profile.name ||
      preferences.controller_label ||
      preferences.controllerLabel ||
      preferences.physical_alias ||
      preferences.physicalAlias ||
      preferences.controller_name ||
      preferences.controllerName ||
      '';
    return String(label || '').trim();
  }, [tendenciesData]);

  const wizardLiveControllerLabel = useMemo(() => {
    const liveWizardGamepad = detectedControllers.find(isWizardGamepadScanDevice);
    return String(backendControllerLabel || liveWizardGamepad?.name || '').trim();
  }, [backendControllerLabel, detectedControllers]);

  const wizardDiagnosticStatusLabel = useMemo(() => {
    if (wizardDiagnosticInputTest.status === 'listening') {
      return wizardDiagnosticInputTest.expectedLabel
        ? `Listening for ${wizardDiagnosticInputTest.expectedLabel}`
        : 'Listening for any gamepad input';
    }
    if (wizardDiagnosticInputTest.status === 'missed') {
      return wizardDiagnosticInputTest.expectedLabel
        ? `Still listening for ${wizardDiagnosticInputTest.expectedLabel}`
        : 'Still listening for input';
    }
    if (wizardDiagnosticInputTest.status === 'detected') {
      return 'Input detected';
    }
    if (wizardDiagnosticInputTest.status === 'complete') {
      return 'Input test complete';
    }
    return 'Ready';
  }, [wizardDiagnosticInputTest]);

  const stopWizardDiagnosticSpeech = useCallback(() => {
    const requestToken = wizardDiagnosticSpeechTokenRef.current;
    if (!requestToken) return false;
    wizardDiagnosticSpeechTokenRef.current = null;
    if (typeof coordinatorStopSpeaking !== 'function') return false;
    try {
      return coordinatorStopSpeaking(WIZ_DIAG_SPEECH_OWNER, requestToken);
    } catch {
      return false;
    }
  }, [coordinatorStopSpeaking]);

  const speakWizardDiagnosticMessage = useCallback((text, options = {}) => {
    if (!text || typeof coordinatorSpeakText !== 'function') return;
    const now = Date.now();
    if (!options.force && now - wizardDiagnosticSpeakCooldownRef.current < WIZ_DIAG_SPEAK_COOLDOWN_MS) return;

    stopWizardDiagnosticSpeech();
    wizardDiagnosticSpeakCooldownRef.current = now;
    const requestToken = Symbol(WIZ_DIAG_SPEECH_OWNER);
    wizardDiagnosticSpeechTokenRef.current = requestToken;

    let pendingSpeech;
    try {
      pendingSpeech = coordinatorSpeakText(String(text), {
        owner: WIZ_DIAG_SPEECH_OWNER,
        requestToken,
      });
    } catch {
      if (wizardDiagnosticSpeechTokenRef.current === requestToken) {
        wizardDiagnosticSpeechTokenRef.current = null;
      }
      return;
    }

    Promise.resolve(pendingSpeech)
      .catch(() => undefined)
      .finally(() => {
        if (wizardDiagnosticSpeechTokenRef.current === requestToken) {
          wizardDiagnosticSpeechTokenRef.current = null;
        }
      });
  }, [coordinatorSpeakText, stopWizardDiagnosticSpeech]);

  const startWizardDiagnosticInputTest = useCallback(
    (payload = {}, source = 'ui') => {
      const expectedControlKey = normalizeWizardDiagnosticControlKey(
        payload.expected_control_key ||
        payload.expectedControlKey ||
        payload.control_key ||
        payload.controlKey ||
        '',
      );
      const expectedLabel = String(
        payload.expected_label ||
        payload.expectedLabel ||
        (expectedControlKey ? formatWizardDiagnosticControlLabel(expectedControlKey) : ''),
      ).trim();
      const message = expectedLabel
        ? `Listening. Press ${expectedLabel} now.`
        : 'Listening. Press any gamepad control now.';
      const snapshot = readWizardDiagnosticGamepadSnapshot(new Set());
      wizardDiagnosticPrevPressedRef.current = snapshot.nextPressedSet || new Set();
      setWizDiagnosticModeActive(true);
      setWizardDiagnosticInputTest({
        status: 'listening',
        missCount: 0,
        expectedControlKey,
        expectedLabel,
        message,
        latestInput: null,
        startedAt: Date.now(),
        updatedAt: Date.now(),
        source,
      });
      speakWizardDiagnosticMessage(message, { force: true });
      return {
        role: 'system',
        message,
        suppressAssistantSpeech: true,
      };
    },
    [speakWizardDiagnosticMessage],
  );

  const cancelWizardDiagnosticInputTest = useCallback(() => {
    stopWizardDiagnosticSpeech();
    wizardDiagnosticSpeakCooldownRef.current = 0;
    wizardDiagnosticPrevPressedRef.current = new Set();
    setWizardDiagnosticInputTest({ ...WIZ_DIAG_INPUT_TEST_IDLE });
    return {
      role: 'system',
      message: 'Wizard input test cancelled.',
      suppressAssistantSpeech: true,
    };
  }, [stopWizardDiagnosticSpeech]);

  useEffect(() => () => {
    stopWizardDiagnosticSpeech();
  }, [stopWizardDiagnosticSpeech]);

  useEffect(() => {
    if (!wizDiagnosticModeActive && wizardDiagnosticInputTest.status !== 'idle') {
      cancelWizardDiagnosticInputTest();
    }
  }, [cancelWizardDiagnosticInputTest, wizDiagnosticModeActive, wizardDiagnosticInputTest.status]);

  useEffect(() => {
    const status = wizardDiagnosticInputTest.status;
    if (status !== 'listening' && status !== 'missed') return undefined;

    let frameId = null;
    let cancelled = false;
    const poll = () => {
      if (cancelled) return;
      const snapshot = readWizardDiagnosticGamepadSnapshot(wizardDiagnosticPrevPressedRef.current);
      wizardDiagnosticPrevPressedRef.current = snapshot.nextPressedSet || new Set();
      const encoderInput = snapshot.encoderInput;
      const input = snapshot.pressedInput;

      if (encoderInput) {
        const message = 'Controller Chuck device detected; not a handheld gamepad.';
        setWizardDiagnosticInputTest((current) => {
          if (current.status !== 'listening' && current.status !== 'missed') return current;
          return {
            ...current,
            status: 'detected',
            message,
            latestInput: { ...encoderInput, sourceMismatch: true },
            updatedAt: Date.now(),
          };
        });
        speakWizardDiagnosticMessage(message, { force: true });
        return;
      }

      if (input) {
        const expectedKey = normalizeWizardDiagnosticControlKey(wizardDiagnosticInputTest.expectedControlKey);
        const inputKey = normalizeWizardDiagnosticControlKey(input.controlKey || input.key);
        const expectedLabel = wizardDiagnosticInputTest.expectedLabel || formatWizardDiagnosticControlLabel(expectedKey);
        const inputLabel = input.label || formatWizardDiagnosticControlLabel(inputKey);
        const message = expectedKey
          ? (expectedKey === inputKey
              ? `I see it. ${expectedLabel} registered.`
              : `I saw input, but it came through as ${inputLabel}.`)
          : `I see it. ${inputLabel} registered.`;
        setWizardDiagnosticInputTest((current) => {
          if (current.status !== 'listening' && current.status !== 'missed') return current;
          return {
            ...current,
            status: 'detected',
            message,
            latestInput: { ...input, sourceMismatch: false },
            updatedAt: Date.now(),
          };
        });
        speakWizardDiagnosticMessage(message, { force: true });
        return;
      }

      frameId = window.requestAnimationFrame(poll);
    };

    frameId = window.requestAnimationFrame(poll);
    return () => {
      cancelled = true;
      if (frameId !== null) {
        window.cancelAnimationFrame(frameId);
      }
    };
  }, [
    speakWizardDiagnosticMessage,
    wizardDiagnosticInputTest.expectedControlKey,
    wizardDiagnosticInputTest.expectedLabel,
    wizardDiagnosticInputTest.status,
  ]);

  useEffect(() => {
    const status = wizardDiagnosticInputTest.status;
    if (status !== 'listening' && status !== 'missed') return undefined;

    const delay = wizardDiagnosticInputTest.missCount === 0
      ? WIZ_DIAG_INPUT_FIRST_MISS_MS
      : WIZ_DIAG_INPUT_SECOND_MISS_MS;

    const timer = window.setTimeout(() => {
      const snapshot = readWizardDiagnosticGamepadSnapshot(wizardDiagnosticPrevPressedRef.current);
      const firstMiss = wizardDiagnosticInputTest.missCount === 0;
      let message;
      if (!snapshot.supported) {
        message = 'Gamepad input detection is not available in this browser.';
      } else if (snapshot.liveGamepadCount === 0 && snapshot.encoderGamepadCount > 0) {
        message = 'Controller Chuck device detected; not a handheld gamepad.';
      } else if (snapshot.liveGamepadCount === 0 && wizardSavedGamepadLabel) {
        message = `No live controller detected; saved ${wizardSavedGamepadLabel} mapping is available.`;
      } else if (snapshot.liveGamepadCount === 0) {
        message = 'No live controller detected. Wake or connect the controller, then try once more.';
      } else if (firstMiss) {
        message = 'I did not see that press. Try once more and hold it for a second.';
      } else {
        message = 'Still nothing. Check the controller connection, battery, input mode, or USB/Bluetooth pairing.';
      }

      setWizardDiagnosticInputTest((current) => {
        if (current.status !== 'listening' && current.status !== 'missed') return current;
        const nextStatus = firstMiss ? 'missed' : 'complete';
        return {
          ...current,
          status: nextStatus,
          missCount: current.missCount + 1,
          message,
          updatedAt: Date.now(),
        };
      });
      speakWizardDiagnosticMessage(message, { force: true });
    }, delay);

    return () => window.clearTimeout(timer);
  }, [
    speakWizardDiagnosticMessage,
    wizardDiagnosticInputTest.missCount,
    wizardDiagnosticInputTest.status,
    wizardSavedGamepadLabel,
  ]);

  const handleDetectControllers = useCallback(async () => {
    setControllerDetectionLoading(true);
    setControllerDetectionError(null);
    logEvent('Wizard controller scan started');

    try {
      const response = await fetchJSON(ENDPOINTS.controllers, {
        method: 'GET',
        scope: DEFAULT_SCOPE,
      });

      const controllers = (response?.controllers ?? [])
        .map(normalizeWizardControllerScanDevice);
      const gamepadCount = controllers.filter(device => device.device_class === 'console_gamepad').length;
      const encoderCount = controllers.filter(device => device.device_class === 'arcade_encoder').length;
      setDetectedControllers(controllers);
      setIgnoredWizardControllers([]);
      const primaryWizardGamepad = controllers.find(device =>
        device.device_class === 'console_gamepad' && isWizardGamepadScanDevice(device)
      ) || controllers.find(isWizardGamepadScanDevice);
      setBackendControllerLabel(primaryWizardGamepad?.name || '');
      logEvent('Wizard controller scan complete', {
        scanned: response?.count ?? controllers.length,
        count: controllers.length,
        gamepadCount,
        encoderCount,
        devices: controllers.map(device => device.name),
      });

      if (controllers.length === 0) {
        setToast({
          type: 'info',
          text: response?.hints?.[0] || 'No controllers or encoder boards detected.',
        });
      } else {
        setToast({
          type: 'success',
          text: `Detected ${controllers.length} controller device${controllers.length > 1 ? 's' : ''}: ${controllers.map(device => device.name).join(', ')}`,
        });
      }
    } catch (err) {
      const errorMsg = err.message ?? 'Failed to detect controllers';
      setControllerDetectionError(errorMsg);
      setIgnoredWizardControllers([]);
      showErrorToast('Controller detection failed', err);
      logEvent('Wizard controller scan failed', { error: err?.message });
    } finally {
      setControllerDetectionLoading(false);
    }
  }, [fetchJSON, logEvent, showErrorToast]);

  const handleWizardDeviceRoutingChange = useCallback(async (device, action) => {
    setWizardDeviceRoutingSaving(true);
    setWizardDeviceRoutingError(null);
    try {
      const result = await fetchJSON(ENDPOINTS.wizardCabinetExclusions, {
        method: 'POST',
        scope: DEFAULT_SCOPE,
        body: {
          user_profile_id: activeUserProfileId,
          action,
          device,
        },
      });
      await handleDetectControllers();
      setToast({
        type: action === 'use_gamepad' ? 'success' : 'info',
        text: result?.label || 'Wizard device routing updated.',
      });
      logEvent('Wizard device routing updated', {
        action,
        device: device?.name || device?.product || device?.device_id,
        result: result?.status,
      });
    } catch (err) {
      const errorMsg = err.message ?? 'Failed to update Wizard device routing';
      setWizardDeviceRoutingError(errorMsg);
      showErrorToast('Wizard device routing failed', err);
      logEvent('Wizard device routing failed', { action, error: err?.message });
    } finally {
      setWizardDeviceRoutingSaving(false);
    }
  }, [
    activeUserProfileId,
    fetchJSON,
    handleDetectControllers,
    logEvent,
    showErrorToast,
  ]);

  return {
    wizardDiagnosticInputTest,
    wizardDiagnosticStatusLabel,
    wizardSavedGamepadLabel,
    wizardLiveControllerLabel,
    startWizardDiagnosticInputTest,
    cancelWizardDiagnosticInputTest,
    detectedControllers,
    ignoredWizardControllers,
    controllerDetectionLoading,
    controllerDetectionError,
    wizardDeviceRoutingSaving,
    wizardDeviceRoutingError,
    backendControllerLabel,
    handleDetectControllers,
    handleWizardDeviceRoutingChange,
  };
}
