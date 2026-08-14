import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

const WIZARD_API = '/api/local/console_wizard';
const PREFERENCES_API = '/api/local/console/gamepad/preferences';
const CAPTURE_RESET_CONFIRMATION = 'RESET CONTROLLER IDENTITY CAPTURE';
const SETUP_APPLY_CONFIRMATION = 'APPLY CONSOLE CONTROLLER SETUP';
const IDLE_POLL_MS = 2000;
const CAPTURE_POLL_MS = 1000;
const PRESENCE_CONTRACT = 'controller_hotplug_presence.v1';
const PRESENCE_PROOF_METHOD = 'controlled_endpoint_cycle.v1';
const SETUP_RECEIPT_SCHEMA = 'console_wizard_setup_receipt.v1';

const REQUIRED_MAPPINGS = Object.freeze({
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
});

const REQUIRED_CALIBRATION = Object.freeze({
  lx_range: [-1, 1],
  ly_range: [-1, 1],
  rx_range: [-1, 1],
  ry_range: [-1, 1],
});

const RPCS3_TARGET_PATHS = Object.freeze([
  'LaunchBox/Emulators/rpcs3/config/input_configs/active_profiles.yml',
  'LaunchBox/Emulators/rpcs3/config/input_configs/global/Default.yml',
  'LaunchBox/Emulators/rpcs3/config/config.yml',
]);

const cloneJson = (value) => JSON.parse(JSON.stringify(value));

const hasPlayersOneAndTwo = (values) => {
  return Array.isArray(values)
    && values.length === 2
    && values[0] === 1
    && values[1] === 2;
};

const normalizedRelativeTarget = (target) => {
  const raw = typeof target === 'string' ? target : target?.relative_path;
  if (typeof raw !== 'string' || !raw || raw.trim() !== raw) return null;
  const normalized = raw.replaceAll('\\', '/');
  const segments = normalized.split('/');
  if (
    normalized.startsWith('/')
    || /^[A-Za-z][A-Za-z0-9+.-]*:/.test(normalized)
    || segments.some((segment) => !segment || segment === '.' || segment === '..')
  ) {
    return null;
  }
  return normalized;
};

const hasExactRpcs3Targets = (targets) => {
  if (!Array.isArray(targets) || targets.length !== RPCS3_TARGET_PATHS.length) return false;
  const normalized = targets.map(normalizedRelativeTarget);
  return normalized.every(Boolean)
    && new Set(normalized).size === RPCS3_TARGET_PATHS.length
    && RPCS3_TARGET_PATHS.every((path) => normalized.includes(path));
};

const preferenceIsReady = (preferenceResponse) => {
  const preferences = preferenceResponse?.preferences;
  if (preferenceResponse?.status !== 'ok' || preferences?.profile_id !== '8bitdo_ultimate') {
    return false;
  }
  if (Number(preferences.deadzone) !== 0.15) return false;
  if (!preferences.mappings || !preferences.calibration) return false;

  const mappingEntries = Object.entries(preferences.mappings);
  if (mappingEntries.length !== Object.keys(REQUIRED_MAPPINGS).length) return false;
  if (Object.entries(REQUIRED_MAPPINGS).some(([key, value]) => preferences.mappings[key] !== value)) {
    return false;
  }
  return Object.entries(REQUIRED_CALIBRATION).every(([key, expected]) => {
    const actual = preferences.calibration[key];
    return Array.isArray(actual)
      && actual.length === expected.length
      && actual.every((value, index) => value === expected[index]);
  });
};

const preferenceFingerprint = (preferenceResponse) => {
  if (!preferenceIsReady(preferenceResponse)) return null;
  const preferences = preferenceResponse.preferences;
  return JSON.stringify({
    profile_id: preferences.profile_id,
    mappings: Object.fromEntries(
      Object.keys(REQUIRED_MAPPINGS).map((key) => [key, preferences.mappings[key]]),
    ),
    deadzone: preferences.deadzone,
    calibration: Object.fromEntries(
      Object.keys(REQUIRED_CALIBRATION).map((key) => [key, preferences.calibration[key]]),
    ),
  });
};

const controllerRows = (deviceResponse) => [
  ...(Array.isArray(deviceResponse?.devices) ? deviceResponse.devices : []),
  ...(Array.isArray(deviceResponse?.ignored_devices) ? deviceResponse.ignored_devices : []),
];

const provenProofRows = (presence, deviceResponse) => {
  if (presence?.contract !== PRESENCE_CONTRACT) return [];
  const proofs = Array.isArray(presence?.proofs) ? presence.proofs : [];
  const byPlayer = new Map();
  for (const proof of proofs) {
    const player = proof?.player;
    const expiresInSeconds = proof?.expires_in_seconds;
    if (![1, 2].includes(player) || proof?.identity_proven !== true) continue;
    if (!Number.isFinite(expiresInSeconds) || expiresInSeconds <= 0) continue;
    if (byPlayer.has(player)) return [];
    byPlayer.set(player, proof);
  }

  const activeDevices = Array.isArray(deviceResponse?.devices) ? deviceResponse.devices : [];
  const ignoredDevices = Array.isArray(deviceResponse?.ignored_devices)
    ? deviceResponse.ignored_devices
    : [];
  const ignoredDeviceIds = new Set(
    ignoredDevices
      .map((device) => device?.device_id)
      .filter((deviceId) => typeof deviceId === 'string' && deviceId),
  );
  const byDeviceId = new Map();
  for (const device of activeDevices) {
    const deviceId = device?.device_id;
    if (typeof deviceId !== 'string' || !deviceId) continue;
    if (byDeviceId.has(deviceId)) return [];
    byDeviceId.set(deviceId, device);
  }

  const rows = [1, 2].flatMap((player) => {
    const proof = byPlayer.get(player);
    if (!proof || typeof proof.device_id !== 'string' || !proof.device_id) return [];
    const device = byDeviceId.get(proof?.device_id);
    if (
      !device
      || ignoredDeviceIds.has(proof.device_id)
      || device.wizard_ignored === true
      || device.identity_proven !== true
      || device.endpoint_awake !== true
      || device.presence_contract !== PRESENCE_CONTRACT
      || device.presence_proof_method !== PRESENCE_PROOF_METHOD
      || !Number.isFinite(device.presence_proof_expires_in_seconds)
      || device.presence_proof_expires_in_seconds <= 0
      || device.presence_proof_player !== player
      || device.controller_domain !== 'controller_wizard'
      || device.selectable_by_wizard !== true
      || device.xinput !== true
    ) {
      return [];
    }
    return [{ player, proof, device }];
  });
  if (new Set(rows.map((row) => row.device.device_id)).size !== rows.length) return [];
  return rows;
};

const reviewedRoster = (presence, deviceResponse) => {
  const roster = provenProofRows(presence, deviceResponse);
  if (roster.length !== 2 || roster[0]?.player !== 1 || roster[1]?.player !== 2) return [];
  if (new Set(roster.map((row) => row.device.device_id)).size !== 2) return [];
  return roster;
};

const proofFingerprint = (roster) => roster
  .map(({ player, device }) => `${player}:${device.device_id}`)
  .join('|');

const buildPlayers = (roster, preferenceResponse) => roster.map(({ player, device }) => ({
  player,
  profile_id: '8bitdo_ultimate',
  device_id: device.device_id,
  mappings: cloneJson(preferenceResponse.preferences.mappings),
  deadzone: preferenceResponse.preferences.deadzone,
  calibration: cloneJson(preferenceResponse.preferences.calibration),
}));

const previewPlayersMatchRoster = (players, roster) => (
  Array.isArray(players)
  && Array.isArray(roster)
  && players.length === roster.length
  && roster.length === 2
  && players.every((player, index) => (
    player?.player === roster[index].player
    && player?.device_id === roster[index].device.device_id
  ))
);

const isSha256 = (value) => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);
const isOpaqueId = (value) => typeof value === 'string' && /^[a-f0-9]{32}$/.test(value);

const validRpcs3Preview = (preview, roster) => {
  const lane = Array.isArray(preview?.lanes) && preview.lanes.length === 1
    ? preview.lanes[0]
    : null;
  const players = Array.isArray(preview?.players) ? preview.players : [];
  return preview?.status === 'preview_ready'
    && isOpaqueId(preview.preview_id)
    && isSha256(preview.preview_digest)
    && previewPlayersMatchRoster(players, roster)
    && preview?.recovery_required !== true
    && (!Array.isArray(preview?.blockers) || preview.blockers.length === 0)
    && lane?.domain_id === 'rpcs3'
    && ['ready', 'unchanged'].includes(lane?.status)
    && lane.rollback_ready === true
    && hasPlayersOneAndTwo(lane.requested_players)
    && hasPlayersOneAndTwo(lane.certified_players)
    && hasPlayersOneAndTwo(lane.planned_players)
    && (!Array.isArray(lane?.blockers) || lane.blockers.length === 0)
    && hasExactRpcs3Targets(lane.target_files);
};

const targetBeforeStateIsValid = (target) => (
  typeof target?.before_exists === 'boolean'
  && (target.before_exists ? isSha256(target.before_hash) : target.before_hash === null)
);

const validRpcs3Receipt = (receipt, expectedPreviewDigest = null) => {
  const lane = Array.isArray(receipt?.lanes) && receipt.lanes.length === 1
    ? receipt.lanes[0]
    : null;
  const targets = Array.isArray(lane?.target_files) ? lane.target_files : [];
  const nothingChanged = receipt?.status === 'nothing_changed';
  const transactionComplete = receipt?.status === 'completed' || nothingChanged;
  const preferences = receipt?.preferences;
  const laneComplete = nothingChanged
    ? lane?.status === 'unchanged'
    : ['applied', 'unchanged'].includes(lane?.status);
  const undoContract = nothingChanged
    ? receipt?.undo?.eligible === false
    : receipt?.undo?.eligible === true;
  const preferenceChanged = preferences?.status === 'applied'
    && preferences?.after_hash !== preferences?.before_hash;
  const laneChanged = lane?.status === 'applied'
    && targets.some((target) => (
      target?.after_exists !== target?.before_exists
      || target?.after_hash !== target?.before_hash
    ));
  return receipt?.schema === SETUP_RECEIPT_SCHEMA
    && transactionComplete
    && receipt.recovery_required === false
    && isOpaqueId(receipt.receipt_id)
    && isSha256(receipt.preview_digest)
    && (expectedPreviewDigest === null || receipt.preview_digest === expectedPreviewDigest)
    && undoContract
    && receipt?.undo?.latest_receipt_only === true
    && preferences?.rollback_ready === true
    && isSha256(preferences?.before_hash)
    && isSha256(preferences?.after_hash)
    && (nothingChanged
      ? preferences?.status === 'unchanged'
      : ['applied', 'unchanged'].includes(preferences?.status))
    && (preferences?.status === 'applied'
      ? preferenceChanged
      : preferences?.after_hash === preferences?.before_hash)
    && lane?.domain_id === 'rpcs3'
    && laneComplete
    && (nothingChanged || preferenceChanged || laneChanged)
    && (lane?.status !== 'applied' || laneChanged)
    && hasPlayersOneAndTwo(lane.players)
    && hasExactRpcs3Targets(targets)
    && targets.every((target) => (
      targetBeforeStateIsValid(target)
      && target?.after_exists === true
      && isSha256(target.after_hash)
      && (lane.status !== 'unchanged'
        || (target.after_exists === target.before_exists && target.after_hash === target.before_hash))
    ));
};

const validRpcs3UndoReceipt = (receipt, appliedReceipt) => {
  const lane = Array.isArray(receipt?.lanes) && receipt.lanes.length === 1
    ? receipt.lanes[0]
    : null;
  const targets = Array.isArray(lane?.target_files) ? lane.target_files : [];
  return receipt?.schema === SETUP_RECEIPT_SCHEMA
    && receipt?.status === 'rolled_back'
    && receipt?.recovery_required === false
    && receipt?.receipt_id === appliedReceipt?.receipt_id
    && receipt?.preview_digest === appliedReceipt?.preview_digest
    && receipt?.undo?.eligible === false
    && receipt?.undo?.latest_receipt_only === true
    && receipt?.preferences?.status === 'rolled_back'
    && receipt?.preferences?.rollback_ready === true
    && isSha256(receipt?.preferences?.before_hash)
    && isSha256(receipt?.preferences?.after_hash)
    && receipt?.preferences?.after_hash === receipt?.preferences?.before_hash
    && lane?.domain_id === 'rpcs3'
    && lane?.status === 'rolled_back'
    && hasPlayersOneAndTwo(lane.players)
    && hasExactRpcs3Targets(targets)
    && targets.every((target) => (
      targetBeforeStateIsValid(target)
      && target?.after_exists === target.before_exists
      && target?.after_hash === target.before_hash
    ));
};

const errorDetail = (error, fallback) => {
  const body = error?.body;
  if (body && typeof body === 'object') {
    return body.reason || body.detail || body.message || fallback;
  }
  return error?.message || fallback;
};

const captureBodyFromError = (error) => (
  error?.body && typeof error.body === 'object' ? error.body : null
);

const isAbortError = (error) => error?.name === 'AbortError';

const makeIdempotencyKey = () => {
  if (typeof globalThis.crypto?.randomUUID !== 'function') {
    throw new Error('This browser cannot create the required protected Apply identifier.');
  }
  return globalThis.crypto.randomUUID();
};

export default function useControllerPresenceSetup({ fetchJSON, userProfileId }) {
  const [presence, setPresence] = useState(null);
  const [deviceResponse, setDeviceResponse] = useState({ devices: [], ignored_devices: [] });
  const [preferenceResponse, setPreferenceResponse] = useState(null);
  const [setupStatus, setSetupStatus] = useState(null);
  const [captureState, setCaptureState] = useState(null);
  const [captureActive, setCaptureActive] = useState(false);
  const [bothOffAcknowledged, setBothOffAcknowledged] = useState(false);
  const [preview, setPreview] = useState(null);
  const [receipt, setReceipt] = useState(null);
  const [undoResult, setUndoResult] = useState(null);
  const [busyAction, setBusyAction] = useState(null);
  const [polling, setPolling] = useState(false);
  const [error, setError] = useState(null);
  const [reviewNotice, setReviewNotice] = useState(null);

  const presenceRef = useRef(null);
  const deviceResponseRef = useRef({ devices: [], ignored_devices: [] });
  const preferenceResponseRef = useRef(null);
  const preferenceProfileRef = useRef(null);
  const setupStatusRef = useRef(null);
  const captureIdRef = useRef(null);
  const capturePlayerRef = useRef(1);
  const previewRef = useRef(null);
  const previewProofRef = useRef(null);
  const previewTopologyRef = useRef(null);
  const previewPreferenceRef = useRef(null);
  const idempotencyKeyRef = useRef(null);
  const busyActionRef = useRef(null);
  const generationRef = useRef(0);
  const queueRef = useRef(Promise.resolve());
  const pollKickRef = useRef(null);
  const pollAbortRef = useRef(null);

  const abortPolling = useCallback(() => {
    const controller = pollAbortRef.current;
    pollAbortRef.current = null;
    controller?.abort();
  }, []);

  const advanceGeneration = useCallback(() => {
    generationRef.current += 1;
    abortPolling();
    return generationRef.current;
  }, [abortPolling]);

  const serialize = useCallback((work) => {
    const queued = queueRef.current.catch(() => {}).then(work);
    queueRef.current = queued.catch(() => {});
    return queued;
  }, []);

  const beginAction = useCallback((label) => {
    if (busyActionRef.current) return null;
    const token = Symbol(label);
    busyActionRef.current = token;
    setBusyAction(label);
    return token;
  }, []);

  const finishAction = useCallback((token, generation) => {
    if (busyActionRef.current !== token) return;
    busyActionRef.current = null;
    if (generation === generationRef.current) setBusyAction(null);
  }, []);

  const clearPreview = useCallback((notice = null) => {
    previewRef.current = null;
    previewProofRef.current = null;
    previewTopologyRef.current = null;
    previewPreferenceRef.current = null;
    idempotencyKeyRef.current = null;
    setPreview(null);
    setReviewNotice(notice);
  }, []);

  const commitSnapshot = useCallback((snapshot, generation) => {
    if (generation !== generationRef.current) return false;
    presenceRef.current = snapshot.presence;
    deviceResponseRef.current = snapshot.devices;
    setupStatusRef.current = snapshot.setupStatus;
    setPresence(snapshot.presence);
    setDeviceResponse(snapshot.devices);
    setSetupStatus(snapshot.setupStatus);
    if (snapshot.preferences) {
      preferenceResponseRef.current = snapshot.preferences;
      preferenceProfileRef.current = userProfileId;
      setPreferenceResponse(snapshot.preferences);
    }

    if (previewRef.current) {
      const roster = reviewedRoster(snapshot.presence, snapshot.devices);
      const fingerprint = proofFingerprint(roster);
      const topology = Number(snapshot.presence?.topology_generation);
      if (
        roster.length !== 2
        || fingerprint !== previewProofRef.current
        || topology !== previewTopologyRef.current
        || snapshot.setupStatus?.recovery_required === true
      ) {
        clearPreview('The reviewed RPCS3 preview expired because controller proof or topology changed. Preview again.');
      }
    }
    return true;
  }, [clearPreview, userProfileId]);

  const fetchSnapshot = useCallback(async ({ refreshPreferences = false, signal } = {}) => {
    const query = userProfileId
      ? `?user_profile_id=${encodeURIComponent(userProfileId)}`
      : '';
    const needsPreferences = refreshPreferences
      || preferenceProfileRef.current !== userProfileId
      || !preferenceResponseRef.current;
    // These calls share live controller topology. Keep them strictly ordered so a
    // second scan cannot interleave with presence proof or capture observation.
    const nextPresence = await fetchJSON(`${WIZARD_API}/devices/presence`, { signal });
    const nextDevices = await fetchJSON(`${WIZARD_API}/devices${query}`, { signal });
    const nextSetupStatus = await fetchJSON(`${WIZARD_API}/setup/status`, { signal });
    const nextPreferences = needsPreferences
      ? await fetchJSON(`${PREFERENCES_API}${query}`, { signal })
      : null;
    return {
      presence: nextPresence,
      devices: nextDevices,
      setupStatus: nextSetupStatus,
      preferences: nextPreferences,
    };
  }, [fetchJSON, userProfileId]);

  const refreshDurableStatus = useCallback(async (generation) => {
    try {
      const status = await fetchJSON(`${WIZARD_API}/setup/status`);
      if (generation === generationRef.current) {
        setupStatusRef.current = status;
        setSetupStatus(status);
      }
      return status;
    } catch (_statusError) {
      return null;
    }
  }, [fetchJSON]);

  const observeCapture = useCallback(async (generation, signal) => {
    const captureId = captureIdRef.current;
    if (!captureId) return;
    try {
      const response = await fetchJSON(`${WIZARD_API}/devices/presence-capture/observe`, {
        method: 'POST',
        scope: 'config',
        body: {
          capture_id: captureId,
          player: capturePlayerRef.current,
        },
        signal,
      });
      if (generation !== generationRef.current) return;
      setCaptureState(response);
      setError(null);
      if (Number(response?.next_player) === 1 || Number(response?.next_player) === 2) {
        capturePlayerRef.current = Number(response.next_player);
      }
      if (response?.status === 'complete') {
        captureIdRef.current = null;
        setCaptureActive(false);
        const snapshot = await fetchSnapshot({ signal });
        commitSnapshot(snapshot, generation);
      }
    } catch (captureError) {
      if (isAbortError(captureError)) return;
      if (generation !== generationRef.current) return;
      const blocked = captureBodyFromError(captureError);
      if (blocked?.status === 'blocked') setCaptureState(blocked);
      if (blocked?.restart_required === true || blocked?.code === 'capture_not_found') {
        captureIdRef.current = null;
        setCaptureActive(false);
        clearPreview('Controller identity capture must be restarted before RPCS3 can be reviewed.');
      }
      setError(errorDetail(captureError, 'Controller identity capture failed.'));
    }
  }, [clearPreview, commitSnapshot, fetchJSON, fetchSnapshot]);

  useEffect(() => {
    advanceGeneration();
    preferenceProfileRef.current = null;
    preferenceResponseRef.current = null;
    captureIdRef.current = null;
    capturePlayerRef.current = 1;
    busyActionRef.current = null;
    setPreferenceResponse(null);
    setCaptureState(null);
    setCaptureActive(false);
    setBothOffAcknowledged(false);
    setReceipt(null);
    setUndoResult(null);
    setBusyAction(null);
    setError(null);
    clearPreview(null);

    let stopped = false;
    let timerId = null;
    let running = false;
    let requestedDelay = null;

    const isVisible = () => typeof document === 'undefined'
      || document.visibilityState !== 'hidden';

    const schedule = (delay) => {
      if (stopped || !isVisible()) return;
      if (timerId !== null) clearTimeout(timerId);
      timerId = setTimeout(run, delay);
    };

    const kick = (delay = 0) => {
      if (stopped || !isVisible()) return;
      if (running) {
        requestedDelay = requestedDelay === null
          ? delay
          : Math.min(requestedDelay, delay);
        return;
      }
      schedule(delay);
    };

    const run = async () => {
      timerId = null;
      if (stopped || !isVisible()) return;
      running = true;
      setPolling(true);
      const requestGeneration = generationRef.current;
      const requestController = new AbortController();
      abortPolling();
      pollAbortRef.current = requestController;
      try {
        await serialize(async () => {
          if (captureIdRef.current) {
            await observeCapture(requestGeneration, requestController.signal);
            return;
          }
          const snapshot = await fetchSnapshot({ signal: requestController.signal });
          commitSnapshot(snapshot, requestGeneration);
          if (requestGeneration === generationRef.current) setError(null);
        });
      } catch (pollError) {
        if (!isAbortError(pollError) && requestGeneration === generationRef.current) {
          setError(errorDetail(pollError, 'Controller presence is temporarily unavailable.'));
        }
      } finally {
        if (pollAbortRef.current === requestController) pollAbortRef.current = null;
        running = false;
        if (!stopped) setPolling(false);
        if (!stopped) {
          const delay = requestedDelay ?? (
            captureIdRef.current ? CAPTURE_POLL_MS : IDLE_POLL_MS
          );
          requestedDelay = null;
          schedule(delay);
        }
      }
    };

    const onVisibilityChange = () => {
      if (!isVisible()) {
        if (timerId !== null) clearTimeout(timerId);
        timerId = null;
        abortPolling();
        return;
      }
      kick(0);
    };

    pollKickRef.current = kick;
    document.addEventListener('visibilitychange', onVisibilityChange);
    kick(0);
    return () => {
      stopped = true;
      advanceGeneration();
      if (timerId !== null) clearTimeout(timerId);
      document.removeEventListener('visibilitychange', onVisibilityChange);
      if (pollKickRef.current === kick) pollKickRef.current = null;
    };
  }, [abortPolling, advanceGeneration, clearPreview, commitSnapshot, fetchSnapshot, observeCapture, serialize]);

  const startCapture = useCallback(async () => {
    if (!bothOffAcknowledged) return;
    const actionToken = beginAction('capture-start');
    if (!actionToken) return;
    const generation = advanceGeneration();
    clearPreview(null);
    setReceipt(null);
    setUndoResult(null);
    setError(null);
    try {
      await serialize(async () => {
        const response = await fetchJSON(`${WIZARD_API}/devices/presence-capture/start`, {
          method: 'POST',
          scope: 'config',
          body: { players: 2 },
        });
        if (generation !== generationRef.current) return;
        if (typeof response?.capture_id !== 'string' || !response.capture_id) {
          throw new Error('The backend did not return a protected controller capture token.');
        }
        captureIdRef.current = response.capture_id;
        capturePlayerRef.current = Number(response.next_player) || 1;
        setCaptureState(response);
        setCaptureActive(true);
        pollKickRef.current?.(CAPTURE_POLL_MS);
      });
    } catch (captureError) {
      if (generation === generationRef.current) {
        const blocked = captureBodyFromError(captureError);
        if (blocked?.status === 'blocked') setCaptureState(blocked);
        setError(errorDetail(captureError, 'Controller identity capture could not start.'));
      }
    } finally {
      finishAction(actionToken, generation);
    }
  }, [advanceGeneration, beginAction, bothOffAcknowledged, clearPreview, fetchJSON, finishAction, serialize]);

  const resetCapture = useCallback(async () => {
    const actionToken = beginAction('capture-reset');
    if (!actionToken) return;
    const generation = advanceGeneration();
    setError(null);
    clearPreview(null);
    try {
      await serialize(async () => {
        const response = await fetchJSON(`${WIZARD_API}/devices/presence-capture/reset`, {
          method: 'POST',
          scope: 'config',
          body: { confirmation: CAPTURE_RESET_CONFIRMATION },
        });
        if (generation !== generationRef.current) return;
        captureIdRef.current = null;
        capturePlayerRef.current = 1;
        setCaptureActive(false);
        setCaptureState(response);
        setBothOffAcknowledged(false);
        const snapshot = await fetchSnapshot();
        commitSnapshot(snapshot, generation);
        pollKickRef.current?.(0);
      });
    } catch (resetError) {
      if (generation === generationRef.current) {
        setError(errorDetail(resetError, 'Controller identity capture could not be reset.'));
      }
    } finally {
      finishAction(actionToken, generation);
    }
  }, [advanceGeneration, beginAction, clearPreview, commitSnapshot, fetchJSON, fetchSnapshot, finishAction, serialize]);

  const previewRpcs3 = useCallback(async () => {
    const actionToken = beginAction('preview');
    if (!actionToken) return;
    const generation = advanceGeneration();
    clearPreview(null);
    setError(null);
    try {
      await serialize(async () => {
        const snapshot = await fetchSnapshot({ refreshPreferences: true });
        if (!commitSnapshot(snapshot, generation)) return;
        const roster = reviewedRoster(snapshot.presence, snapshot.devices);
        const preferences = snapshot.preferences || preferenceResponseRef.current;
        if (snapshot.setupStatus?.recovery_required === true) {
          throw new Error('Controller setup recovery must be cleared before RPCS3 preview.');
        }
        if (roster.length !== 2) {
          throw new Error('Fresh, distinct P1-left and P2-right controller proofs are required.');
        }
        if (!preferenceIsReady(preferences)) {
          throw new Error('The complete standard 8BitDo 16-control mapping is unavailable.');
        }
        const topology = Number(snapshot.presence?.topology_generation);
        const fingerprint = proofFingerprint(roster);
        const response = await fetchJSON(`${WIZARD_API}/setup/preview`, {
          method: 'POST',
          scope: 'state',
          body: {
            target_domain: 'rpcs3',
            user_profile_id: userProfileId || 'guest',
            players: buildPlayers(roster, preferences),
          },
        });
        if (generation !== generationRef.current) return;
        if (!validRpcs3Preview(response, roster)) {
          throw new Error('RPCS3 preview did not return one rollback-ready P1/P2 lane and all three managed files.');
        }
        previewRef.current = response;
        previewProofRef.current = fingerprint;
        previewTopologyRef.current = topology;
        previewPreferenceRef.current = preferenceFingerprint(preferences);
        idempotencyKeyRef.current = makeIdempotencyKey();
        setPreview(response);
        setReviewNotice('RPCS3-only preview is ready. Configure All remains locked and unchanged.');
      });
    } catch (previewError) {
      if (generation === generationRef.current) {
        setError(errorDetail(previewError, 'RPCS3 preview failed.'));
      }
    } finally {
      finishAction(actionToken, generation);
    }
  }, [advanceGeneration, beginAction, clearPreview, commitSnapshot, fetchJSON, fetchSnapshot, finishAction, serialize, userProfileId]);

  const applyRpcs3 = useCallback(async () => {
    const reviewedPreview = previewRef.current;
    if (!reviewedPreview) return;
    const actionToken = beginAction('apply');
    if (!actionToken) return;
    const generation = advanceGeneration();
    setError(null);
    try {
      await serialize(async () => {
        const snapshot = await fetchSnapshot({ refreshPreferences: true });
        if (!commitSnapshot(snapshot, generation)) return;
        const roster = reviewedRoster(snapshot.presence, snapshot.devices);
        const freshPreferences = snapshot.preferences || preferenceResponseRef.current;
        if (
          roster.length !== 2
          || !validRpcs3Preview(reviewedPreview, roster)
          || proofFingerprint(roster) !== previewProofRef.current
          || Number(snapshot.presence?.topology_generation) !== previewTopologyRef.current
          || preferenceFingerprint(freshPreferences) !== previewPreferenceRef.current
          || snapshot.setupStatus?.recovery_required === true
        ) {
          clearPreview('The reviewed RPCS3 preview is stale. Controller proof, topology, or mapping preferences changed. Preview again.');
          throw new Error('Controller proof, topology, or mapping preferences changed after review; Apply was not sent.');
        }
        setReceipt(null);
        setUndoResult(null);
        const response = await fetchJSON(`${WIZARD_API}/setup/apply`, {
          method: 'POST',
          scope: 'config',
          body: {
            preview_id: reviewedPreview.preview_id,
            preview_digest: reviewedPreview.preview_digest,
            idempotency_key: idempotencyKeyRef.current,
            confirmation: SETUP_APPLY_CONFIRMATION,
          },
        });
        if (generation !== generationRef.current) return;
        if (!validRpcs3Receipt(response, reviewedPreview.preview_digest)) {
          clearPreview(null);
          throw new Error('RPCS3 Apply did not return a complete three-file native readback receipt.');
        }
        setReceipt(response);
        setUndoResult(null);
        clearPreview('RPCS3 Apply and native three-file readback completed.');
        const latestStatus = await refreshDurableStatus(generation);
        if (
          response.undo.eligible === true
          && (
            latestStatus?.recovery_required !== false
            || latestStatus?.latest_receipt_id !== response.receipt_id
          )
          && generation === generationRef.current
        ) {
          setError('RPCS3 Apply readback is verified, but latest-receipt status reconciliation is required before Undo.');
        }
      });
    } catch (applyError) {
      if (generation === generationRef.current) {
        await refreshDurableStatus(generation);
        if (generation === generationRef.current) {
          setError(errorDetail(applyError, 'RPCS3 Apply failed.'));
        }
      }
    } finally {
      finishAction(actionToken, generation);
    }
  }, [advanceGeneration, beginAction, clearPreview, commitSnapshot, fetchJSON, fetchSnapshot, finishAction, refreshDurableStatus, serialize]);

  const undoRpcs3 = useCallback(async () => {
    const appliedReceipt = receipt;
    if (!validRpcs3Receipt(appliedReceipt, appliedReceipt?.preview_digest)) {
      setReceipt(null);
      setError('Undo requires a complete, current RPCS3 receipt with exact P1/P2 and managed targets.');
      return;
    }
    const actionToken = beginAction('undo');
    if (!actionToken) return;
    const generation = advanceGeneration();
    let undoDispatched = false;
    setError(null);
    try {
      await serialize(async () => {
        const status = await fetchJSON(`${WIZARD_API}/setup/status`);
        if (status?.recovery_required !== false) {
          throw new Error('Controller setup recovery must be cleared before Undo.');
        }
        if (status?.latest_receipt_id !== appliedReceipt.receipt_id) {
          throw new Error('Only the latest eligible Controller Wizard receipt can be undone.');
        }
        setReceipt(null);
        setUndoResult(null);
        undoDispatched = true;
        const response = await fetchJSON(`${WIZARD_API}/setup/revert`, {
          method: 'POST',
          scope: 'config',
          body: { receipt_id: appliedReceipt.receipt_id },
        });
        if (generation !== generationRef.current) return;
        if (!validRpcs3UndoReceipt(response, appliedReceipt)) {
          throw new Error('RPCS3 Undo did not prove exact restoration.');
        }
        setReceipt(response);
        setUndoResult(response);
        await refreshDurableStatus(generation);
        if (generation === generationRef.current) {
          setReviewNotice('RPCS3 Undo restored the exact pre-Apply preference and file state.');
        }
      });
    } catch (undoError) {
      if (generation === generationRef.current) {
        const latestStatus = await refreshDurableStatus(generation);
        if (generation === generationRef.current) {
          if (
            undoDispatched
            && latestStatus?.recovery_required === false
            && latestStatus?.latest_receipt_id === appliedReceipt.receipt_id
          ) {
            setReceipt(appliedReceipt);
          }
          setError(errorDetail(undoError, 'RPCS3 Undo failed.'));
        }
      }
    } finally {
      finishAction(actionToken, generation);
    }
  }, [advanceGeneration, beginAction, fetchJSON, finishAction, receipt, refreshDurableStatus, serialize]);

  const roster = useMemo(
    () => reviewedRoster(presence, deviceResponse),
    [deviceResponse, presence],
  );
  const proofsByPlayer = useMemo(() => new Map(
    provenProofRows(presence, deviceResponse)
      .map((row) => [row.player, row.proof]),
  ), [deviceResponse, presence]);
  const chuckDetected = controllerRows(deviceResponse).some((device) => (
    device?.controller_domain === 'controller_chuck'
    && device?.selectable_by_wizard === false
  ));
  const mappingReady = preferenceIsReady(preferenceResponse);
  const recoveryRequired = setupStatus?.recovery_required === true;
  const captureNeedsReset = Boolean(
    presence?.active_capture && !captureActive,
  ) || Boolean(captureState?.restart_required);
  const canPreview = roster.length === 2
    && mappingReady
    && !captureActive
    && !captureNeedsReset
    && !recoveryRequired
    && !busyAction;
  const canApply = Boolean(
    preview
    && validRpcs3Preview(preview, roster)
    && roster.length === 2
    && proofFingerprint(roster) === previewProofRef.current
    && Number(presence?.topology_generation) === previewTopologyRef.current
    && !recoveryRequired
    && !busyAction,
  );
  const canUndo = Boolean(
    validRpcs3Receipt(receipt, receipt?.preview_digest)
    && setupStatus?.recovery_required === false
    && setupStatus?.latest_receipt_id === receipt?.receipt_id
    && !busyAction
  );

  const refreshPresence = useCallback(() => {
    pollKickRef.current?.(0);
  }, []);

  return {
    presence,
    deviceResponse,
    setupStatus,
    captureState,
    captureActive,
    captureNeedsReset,
    bothOffAcknowledged,
    setBothOffAcknowledged,
    proofsByPlayer,
    chuckDetected,
    mappingReady,
    recoveryRequired,
    preview,
    receipt,
    undoResult,
    busyAction,
    polling,
    error,
    reviewNotice,
    canPreview,
    canApply,
    canUndo,
    refreshPresence,
    startCapture,
    resetCapture,
    previewRpcs3,
    applyRpcs3,
    undoRpcs3,
  };
}
