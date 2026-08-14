/**
 * GamepadSetupOverlay.jsx
 *
 * Guided controller configuration for external gamepads (8BitDo, Xbox, PS4, Switch Pro).
 * Uses the Browser Gamepad API for real-time input detection — zero backend latency.
 *
 * Sections:
 *  1. Controller Detection & Profile Selection
 *  2. Digital Twin (interactive SVG mirror)
 *  3. Guided Button Mapping Wizard
 *  4. Analog Stick Calibration with deadzone adjustment
 *  5. RetroArch Config Preview / Review
 */
import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react';
import ControllerSVG from './ControllerSVG';
import './gamepad-setup.css';
import { buildStandardHeaders } from '../../utils/identity';

const ENCODER_BOARD_KEYWORDS = [
  'pacdrive', 'pactotech', 'pac-drive',
  'pacdrive 2000', 'pacdrive 4000',
  '2000t', '4000t',
  'ultimarc', 'ipac', 'd209',
  'encoder', 'arcade board'
];

function isEncoderBoard(gamepad) {
  if (!gamepad || !gamepad.id) return false;
  const id = gamepad.id.toLowerCase();
  return ENCODER_BOARD_KEYWORDS.some(keyword => id.includes(keyword));
}

function isWizardRuntimeGamepad(device) {
  if (!device || device.selectable_by_wizard === false) return false;
  if (device.controller_domain && device.controller_domain !== 'controller_wizard') return false;
  const role = String(device.suggested_role || device.device_class || '').toLowerCase();
  return role.includes('gamepad') || role.includes('console') || device.xinput === true;
}

/* ── Wizard sequence: the order in which we ask the user to press buttons ── */
const WIZARD_SEQUENCE = [
  { key: 'up',     label: 'D-Pad UP ↑',      group: 'dpad' },
  { key: 'down',   label: 'D-Pad DOWN ↓',    group: 'dpad' },
  { key: 'left',   label: 'D-Pad LEFT ←',    group: 'dpad' },
  { key: 'right',  label: 'D-Pad RIGHT →',   group: 'dpad' },
  { key: 'a',      label: 'A (South)',        group: 'face' },
  { key: 'b',      label: 'B (East)',         group: 'face' },
  { key: 'x',      label: 'X (West)',         group: 'face' },
  { key: 'y',      label: 'Y (North)',        group: 'face' },
  { key: 'l',      label: 'L1 (Left Bumper)', group: 'shoulder' },
  { key: 'r',      label: 'R1 (Right Bumper)',group: 'shoulder' },
  { key: 'zl',     label: 'L2 (Left Trigger)',group: 'trigger' },
  { key: 'zr',     label: 'R2 (Right Trigger)',group: 'trigger' },
  { key: 'select', label: 'SELECT / MINUS',   group: 'meta' },
  { key: 'start',  label: 'START / PLUS',     group: 'meta' },
  { key: 'l3',     label: 'L3 (Left Stick Click)',  group: 'stick' },
  { key: 'r3',     label: 'R3 (Right Stick Click)', group: 'stick' },
];

const XINPUT_COMPATIBILITY_NOTE =
  'XInput controllers may report as Xbox controllers even when using an 8BitDo/APEX-style profile.';

function getCompatibleAliases(profile) {
  return Array.isArray(profile?.compatible_aliases) ? profile.compatible_aliases : [];
}

function findCompatibleAlias(profile, aliasId) {
  if (!aliasId) return null;
  return getCompatibleAliases(profile).find(alias => alias.id === aliasId) || null;
}

function buildProfileDisplayName(profile, physicalAlias) {
  if (!profile) return '';
  const alias = findCompatibleAlias(profile, physicalAlias);
  if (alias) return `${alias.label} / ${profile.name} layout`;
  return profile.name || profile.profile_id || '';
}

function buildGamepadIdentity({
  profile,
  profileId,
  physicalAlias,
  transportName,
  transportSource,
  profileSource,
  joystickIndex,
  interfaceName,
  deviceId,
}) {
  const identity = {
    transport_name: transportName || null,
    transport_source: transportSource,
    profile_id: profileId || null,
    profile_name: profile?.name || profileId || null,
    profile_source: profileSource,
    physical_alias: physicalAlias || null,
    confidence: transportName && profileId ? 'medium' : 'low',
    notes: '',
    joystick_index: Number.isInteger(joystickIndex) ? joystickIndex : null,
    interface: interfaceName || null,
    device_id: deviceId || null,
    xinput: String(interfaceName || '').toLowerCase().includes('xinput'),
  };

  const lowerTransport = String(transportName || '').toLowerCase();
  if ((lowerTransport.includes('xinput') || lowerTransport.includes('xbox'))
    && (String(profileId || '').startsWith('8bitdo') || physicalAlias === 'apex')) {
    identity.notes = XINPUT_COMPATIBILITY_NOTE;
  }

  return identity;
}

const API_BASE = '';
const WIZARD_PREVIEW_ORDER = [
  'cemu',
  'dolphin',
  'duckstation',
  'pcsx2',
  'ppsspp',
  'redream',
  'retroarch',
  'rpcs3',
  'yuzu',
  'flycast_dreamcast',
  'retroarch_gamepad',
  'vita3k',
  'xenia',
  'mame',
  'model2',
  'supermodel',
  'demul',
  'flycast',
];
const CHUCK_OWNED_TARGET_STATUS = 'chuck_owned_excluded';

const titleCaseTarget = (value = '') =>
  String(value || '')
    .replace(/_/g, ' ')
    .replace(/\b\w/g, char => char.toUpperCase());

const uniqueTargetIds = (lists = []) => {
  const seen = new Set();
  const ordered = [];
  [...WIZARD_PREVIEW_ORDER, ...lists.flat()].forEach((id) => {
    const normalized = String(id || '').trim();
    if (!normalized || seen.has(normalized)) return;
    seen.add(normalized);
    ordered.push(normalized);
  });
  return ordered;
};

const normalizeWizardTargetStatus = ({ id, preview = {}, domain = {}, ownership = {} }) => {
  if ((ownership.chuck_owned || []).includes(id) || preview.ownership === 'controller_chuck' || domain.ownership === 'controller_chuck') {
    return CHUCK_OWNED_TARGET_STATUS;
  }
  const classification = preview.classification || domain.classification || '';
  if (classification === 'deferred') return 'deferred';
  if (classification === 'preview_only' || classification === 'snapshot_only') return 'preview_only';
  if (preview.status === 'unsupported' && (classification === 'excluded' || domain.ownership === 'controller_chuck')) {
    return CHUCK_OWNED_TARGET_STATUS;
  }
  if (preview.status === 'unsupported' && classification === 'deferred') return 'deferred';
  if (preview.status === 'missing') return 'missing';
  if (preview.status === 'ready') return 'ready';
  return preview.status || classification || 'unknown';
};

const getDomainPath = (domain = {}) =>
  domain.controller_config?.path_resolution?.resolved_path
  || domain.controller_config?.path_hints?.[0]
  || domain.path_hint
  || domain.config_path
  || domain.live_config_file
  || '';

const buildCurrentWizardTargets = (cabinetContext = {}, previewResults = {}) => {
  const ownership = cabinetContext.ownership || {};
  const domains = Array.isArray(cabinetContext.domains) ? cabinetContext.domains : [];
  const domainById = Object.fromEntries(domains.map(domain => [domain.id, domain]));
  const ids = uniqueTargetIds([
    ownership.wizard_live || [],
    ownership.wizard_preview_only || [],
    ownership.deferred || [],
    ownership.chuck_owned || [],
  ]);

  return ids.map((id) => {
    const preview = previewResults[id] || {};
    const domain = domainById[id] || {};
    const status = normalizeWizardTargetStatus({ id, preview, domain, ownership });
    const renderer = preview.renderer || domain.renderer || domain.controller_config?.renderer || {};
    const path = preview.path || getDomainPath(domain);
    return {
      target: id,
      name: preview.display_name || domain.display_name || domain.name || titleCaseTarget(id),
      status,
      classification: preview.classification || domain.classification || status,
      target_path: path || 'No portable target path resolved',
      target_exists: preview.status === 'ready' || domain.controller_config?.path_resolution?.exists === true,
      write_support: Boolean(preview.write_support || domain.controller_config?.write_support),
      renderer_ready: Boolean(renderer.has_emulator_shaped_renderer || renderer.live_write_authority),
      reason: preview.reason || domain.controller_config?.reason || domain.reason || '',
    };
  });
};
const HEADERS = (scope = 'state') => buildStandardHeaders({
  panel: 'console-wizard',
  scope,
  extraHeaders: { 'Content-Type': 'application/json' },
});

const preferenceQuery = (userProfileId) =>
  userProfileId ? `?user_profile_id=${encodeURIComponent(userProfileId)}` : '';

const WIZ_GAMEPAD_SETUP_SPEECH_OWNER = 'wiz-gamepad-setup';

export default function GamepadSetupOverlay({
  onClose,
  fetchJSON,
  userProfileId = 'guest',
  userDisplayName = 'Guest',
  speechCoordinator,
}) {
  // ── State ─────────────────────────────────────────────
  const [phase, setPhase]           = useState('detect');  // detect | map | calibrate | review
  const [profiles, setProfiles]     = useState([]);
  const [selectedProfile, setSelectedProfile] = useState(null);
  const [physicalAlias, setPhysicalAlias] = useState(null);
  const [gamepadIdentity, setGamepadIdentity] = useState(null);
  const [usbIdentity, setUsbIdentity] = useState(null);
  const [profileSource, setProfileSource] = useState('user_selected');
  const [gamepadIndex, setGamepadIndex]       = useState(null);
  const [gamepadName, setGamepadName]         = useState('');
  const [connected, setConnected]   = useState(false);
  const [wizardRuntimeDevices, setWizardRuntimeDevices] = useState([]);

  // Wizard state
  const [wizardStep, setWizardStep] = useState(0);
  const [mappings, setMappings]     = useState({});  // { key: buttonIndex }
  const [skippedKeys, setSkippedKeys] = useState(new Set());
  const [pressedButtons, setPressedButtons] = useState(new Set());
  const [confirmedButton, setConfirmedButton] = useState(null);
  const [mappingWarning, setMappingWarning] = useState(null);
  const [workflowError, setWorkflowError] = useState(null);

  // Calibration state
  const [stickPositions, setStickPositions] = useState({ lx: 0, ly: 0, rx: 0, ry: 0 });
  const [deadzone, setDeadzone]             = useState(0.15);

  // Config preview and review
  const [configPreview, setConfigPreview] = useState(null);
  const [configPreviewLoading, setConfigPreviewLoading] = useState(false);
  const [targetPreview, setTargetPreview] = useState(null);
  const [targetPreviewLoading, setTargetPreviewLoading] = useState(false);
  const [targetPreviewError, setTargetPreviewError] = useState(null);
  const [finishing, setFinishing]         = useState(false);
  const [prefsSaved, setPrefsSaved]       = useState(false);
  const [preferenceSource, setPreferenceSource] = useState('none');
  const [preferenceWarning, setPreferenceWarning] = useState(null);

  // Refs
  const rafRef    = useRef(null);
  const prevBtns  = useRef([]);
  const advanceTimerRef = useRef(null);
  const confirmTimerRef = useRef(null);
  const draftRevisionRef = useRef(0);
  const configPreviewRequestRef = useRef(0);
  const targetPreviewRequestRef = useRef(0);
  const preferenceHydrationRequestRef = useRef(0);
  const activeUserProfileRef = useRef(userProfileId);
  const userDraftStartedRef = useRef(false);
  const wizardBaselineRef = useRef(null);
  const activeNarrationAttemptRef = useRef(null);
  const lastAttemptedNarrationDescriptorRef = useRef(null);
  const lastSuccessfulNarrationDescriptorRef = useRef(null);

  const clearMappingTimers = useCallback(() => {
    if (advanceTimerRef.current) {
      clearTimeout(advanceTimerRef.current);
      advanceTimerRef.current = null;
    }
    if (confirmTimerRef.current) {
      clearTimeout(confirmTimerRef.current);
      confirmTimerRef.current = null;
    }
  }, []);

  const invalidateDraftProof = useCallback(() => {
    draftRevisionRef.current += 1;
    configPreviewRequestRef.current += 1;
    targetPreviewRequestRef.current += 1;
    setConfigPreview(null);
    setConfigPreviewLoading(false);
    setTargetPreview(null);
    setTargetPreviewLoading(false);
    setTargetPreviewError(null);
    setFinishing(false);
    setPrefsSaved(false);
  }, []);

  // ── Load profiles from backend ────────────────────────
  useEffect(() => {
    const load = async () => {
      try {
        const fn = fetchJSON || (async (url) => {
          const r = await fetch(`${API_BASE}${url}`, { headers: HEADERS() });
          return r.json();
        });
        const data = await fn('/api/local/console/profiles');
        setProfiles(data?.profiles ?? []);
        const runtimeData = await fn('/api/local/console_wizard/devices');
        setWizardRuntimeDevices(runtimeData?.devices ?? []);
      } catch (err) {
        console.warn('[GamepadSetup] Failed to load profiles or runtime devices:', err);
      }
    };
    load();
  }, [fetchJSON]);

  useEffect(() => () => clearMappingTimers(), [clearMappingTimers]);

  // Selected profile identity stays separate from detected transport identity.
  const selectedProfileInfo = useMemo(
    () => profiles.find(profile => profile.profile_id === selectedProfile) || null,
    [profiles, selectedProfile]
  );

  const transportDisplayName = gamepadName || gamepadIdentity?.transport_name || gamepadIdentity?.transportName || '';
  const runtimeGamepadDevice = useMemo(() => {
    const candidates = wizardRuntimeDevices.filter(isWizardRuntimeGamepad);
    const savedDeviceId = gamepadIdentity?.device_id;
    if (savedDeviceId) {
      const savedMatch = candidates.find(device => device.device_id === savedDeviceId);
      if (savedMatch) return savedMatch;
    }
    const normalizedTransport = transportDisplayName.trim().toLowerCase();
    if (normalizedTransport) {
      const nameMatch = candidates.find(device =>
        String(device.product || device.name || '').trim().toLowerCase() === normalizedTransport
      );
      if (nameMatch) return nameMatch;
    }
    if (candidates.length === 1) return candidates[0];
    return null;
  }, [wizardRuntimeDevices, gamepadIdentity, transportDisplayName]);
  const profileDisplayName = useMemo(
    () => buildProfileDisplayName(selectedProfileInfo, physicalAlias),
    [selectedProfileInfo, physicalAlias]
  );
  const identityCompatibilityNote = gamepadIdentity?.notes || (
    (transportDisplayName && selectedProfile)
      ? buildGamepadIdentity({
        profile: selectedProfileInfo,
        profileId: selectedProfile,
        physicalAlias,
        transportName: transportDisplayName,
        transportSource: gamepadName ? 'browser_gamepad_api' : 'saved_preference',
        profileSource,
        joystickIndex: runtimeGamepadDevice?.joystick_index,
        interfaceName: runtimeGamepadDevice?.interface || gamepadIdentity?.interface || 'browser_gamepad_api',
        deviceId: runtimeGamepadDevice?.device_id || gamepadIdentity?.device_id,
      }).notes
      : ''
  );

  useEffect(() => {
    if (activeUserProfileRef.current === userProfileId) return;
    activeUserProfileRef.current = userProfileId;
    preferenceHydrationRequestRef.current += 1;
    userDraftStartedRef.current = false;
    wizardBaselineRef.current = null;
    clearMappingTimers();
    invalidateDraftProof();
    setPhase('detect');
    setSelectedProfile(null);
    setPhysicalAlias(null);
    setGamepadIdentity(null);
    setUsbIdentity(null);
    setProfileSource('user_selected');
    setMappings({});
    setSkippedKeys(new Set());
    setWizardStep(0);
    setConfirmedButton(null);
    setMappingWarning(null);
    setWorkflowError(null);
    setDeadzone(0.15);
    setFinishing(false);
    setPreferenceSource('none');
    setPreferenceWarning(null);
  }, [userProfileId, clearMappingTimers, invalidateDraftProof]);

  // ── Load saved preferences for the active user ────────
  useEffect(() => {
    const requestId = preferenceHydrationRequestRef.current + 1;
    preferenceHydrationRequestRef.current = requestId;
    let cancelled = false;
    const loadPrefs = async () => {
      try {
        const fn = fetchJSON || (async (url) => {
          const r = await fetch(`${API_BASE}${url}`, { headers: HEADERS() });
          return r.json();
        });
        const data = await fn(`/api/local/console/gamepad/preferences${preferenceQuery(userProfileId)}`);
        if (
          cancelled
          || preferenceHydrationRequestRef.current !== requestId
          || activeUserProfileRef.current !== userProfileId
          || userDraftStartedRef.current
        ) return;
        setPreferenceSource(data?.source || 'none');
        setPreferenceWarning(data?.warning || null);
        if (data?.status === 'ok' && data.preferences) {
          const p = data.preferences;
          invalidateDraftProof();
          if (p.profile_id) setSelectedProfile(p.profile_id);
          setPhysicalAlias(p.physical_alias || p.gamepad_identity?.physical_alias || null);
          setGamepadIdentity(p.gamepad_identity || null);
          setUsbIdentity(p.usb_identity || null);
          setProfileSource('restored_from_preferences');
          if (p.mappings && Object.keys(p.mappings).length > 0) setMappings(p.mappings);
          if (typeof p.deadzone === 'number') setDeadzone(p.deadzone);
          console.log('[GamepadSetup] Loaded saved preferences:', p.profile_id);
        }
      } catch (err) {
        if (cancelled || preferenceHydrationRequestRef.current !== requestId) return;
        console.warn('[GamepadSetup] No saved preferences:', err);
      }
    };
    loadPrefs();
    return () => {
      cancelled = true;
    };
  }, [fetchJSON, userProfileId, invalidateDraftProof]);

  // ── Save preferences helper ───────────────────────────
  const savePreferences = useCallback(async (
    finalMappings,
    finalDeadzone,
    expectedRevision,
    expectedUserProfileId
  ) => {
    if (!selectedProfile) {
      throw new Error('Choose a controller profile before saving setup.');
    }
    if (
      activeUserProfileRef.current !== expectedUserProfileId
      || draftRevisionRef.current !== expectedRevision
    ) {
      throw new Error('The controller setup changed before it could be saved. Review the latest inputs and try again.');
    }
    try {
      const fn = fetchJSON || (async (url, opts) => {
        const r = await fetch(`${API_BASE}${url}`, {
          method: opts?.method ?? 'GET',
          headers: HEADERS(opts?.scope ?? 'state'),
          body: opts?.body ? JSON.stringify(opts.body) : undefined,
        });
        const payload = await r.json();
        if (!r.ok) {
          throw new Error(payload?.detail?.message || payload?.detail || payload?.message || `Request failed (${r.status})`);
        }
        return payload;
      });
      const result = await fn('/api/local/console/gamepad/preferences', {
        method: 'POST',
        scope: 'config',
        body: {
          profile_id: selectedProfile,
          user_profile_id: expectedUserProfileId,
          physical_alias: physicalAlias || null,
          gamepad_name: transportDisplayName || null,
          // Selected profile is separate from detected transport identity.
          gamepad_identity: buildGamepadIdentity({
            profile: selectedProfileInfo,
            profileId: selectedProfile,
            physicalAlias,
            transportName: transportDisplayName,
            transportSource: gamepadName ? 'browser_gamepad_api' : 'saved_preference',
            profileSource,
            joystickIndex: runtimeGamepadDevice?.joystick_index,
            interfaceName: runtimeGamepadDevice?.interface || gamepadIdentity?.interface || 'browser_gamepad_api',
            deviceId: runtimeGamepadDevice?.device_id || gamepadIdentity?.device_id,
          }),
          usb_identity: usbIdentity || null,
          mappings: finalMappings || mappings,
          deadzone: finalDeadzone ?? deadzone,
          calibration: {
            lx_range: [-1.0, 1.0],
            ly_range: [-1.0, 1.0],
            rx_range: [-1.0, 1.0],
            ry_range: [-1.0, 1.0],
          },
        },
      });
      if (result?.status === 'saved') {
        if (activeUserProfileRef.current !== expectedUserProfileId) {
          return { ...result, user_changed: true };
        }
        const draftChanged = draftRevisionRef.current !== expectedRevision;
        setPrefsSaved(true);
        setPreferenceSource(result.source || 'user_tendency');
        setPreferenceWarning(draftChanged
          ? 'Preferences were saved, but the live controller changed before Review was finalized.'
          : null);
        console.log('[GamepadSetup] Preferences saved:', result);
        return { ...result, draft_changed: draftChanged };
      }
      throw new Error(result?.message || 'Controller preferences were not saved.');
    } catch (err) {
      console.error('[GamepadSetup] Failed to save preferences:', err);
      throw err;
    }
  }, [
    selectedProfile,
    physicalAlias,
    transportDisplayName,
    selectedProfileInfo,
    gamepadName,
    profileSource,
    usbIdentity,
    mappings,
    deadzone,
    fetchJSON,
    userProfileId,
    gamepadIndex,
    gamepadIdentity,
    runtimeGamepadDevice,
  ]);

  // ── Browser Gamepad API polling loop ──────────────────
  const pollGamepad = useCallback(() => {
    const gamepads = navigator.getGamepads ? navigator.getGamepads() : [];
    let gp = null;

    // Use selected index, or find first connected
    if (gamepadIndex !== null) {
      gp = gamepads[gamepadIndex];
    } else {
      for (let i = 0; i < gamepads.length; i++) {
        if (isEncoderBoard(gamepads[i])) continue;
        if (gamepads[i]?.connected) {
          gp = gamepads[i];
          invalidateDraftProof();
          setGamepadIndex(i);
          setGamepadName(gp.id);
          setConnected(true);
          break;
        }
      }
    }

    if (!gp) {
      setConnected(false);
      rafRef.current = requestAnimationFrame(pollGamepad);
      return;
    }

    if (!connected) setConnected(true);

    // ─ Track pressed buttons ─
    const nowPressed = new Set();
    gp.buttons.forEach((btn, idx) => {
      if (btn.pressed) nowPressed.add(idx);
    });

    // Also check axes for D-pad (some controllers use axes for dpad)
    // Axis 6/7 or 9 are sometimes used for dpad on some controllers
    const axes = gp.axes;
    const currentStep = phase === 'map' ? WIZARD_SEQUENCE[wizardStep] : null;
    const isDpadStep = currentStep?.group === 'dpad';
    if (axes.length >= 2) {
      const hasDpadAxisInput = axes.length >= 8
        && (Math.abs(axes[6] || 0) > 0.5 || Math.abs(axes[7] || 0) > 0.5);
      const primaryX = isDpadStep && hasDpadAxisInput ? axes[6] : axes[0];
      const primaryY = isDpadStep && hasDpadAxisInput ? axes[7] : axes[1];
      if (primaryX < -0.5) nowPressed.add('axis-0-neg');
      if (primaryX > 0.5) nowPressed.add('axis-0-pos');
      if (primaryY < -0.5) nowPressed.add('axis-1-neg');
      if (primaryY > 0.5) nowPressed.add('axis-1-pos');
    }

    // Detect newly pressed button (rising edge)
    const newPresses = [];
    nowPressed.forEach(idx => {
      if (!prevBtns.current.includes(idx)) newPresses.push(idx);
    });
    prevBtns.current = [...nowPressed];

    // Map button index to SVG button key for pressed-state highlight
    const svgPressed = new Set();
    // Reverse-lookup: if a mapped key has a buttonIndex that's in nowPressed, show it
    Object.entries(mappings).forEach(([key, btnIdx]) => {
      if (nowPressed.has(btnIdx)) svgPressed.add(key);
    });
    setPressedButtons(svgPressed);

    // ─ Stick positions for calibration ─
    if (axes.length >= 4) {
      setStickPositions({
        lx: axes[0] || 0,
        ly: axes[1] || 0,
        rx: axes[2] || 0,
        ry: axes[3] || 0,
      });
    }

    // ─ Wizard: capture button press ─
    if (phase === 'map' && newPresses.length > 0 && !advanceTimerRef.current) {
      const step = WIZARD_SEQUENCE[wizardStep];
      if (step) {
        const capturedIdx = newPresses[0];
        const duplicateEntry = Object.entries(mappings).find(
          ([key, mappedInput]) => key !== step.key && mappedInput === capturedIdx
        );
        if (duplicateEntry) {
          const duplicateStep = WIZARD_SEQUENCE.find(({ key }) => key === duplicateEntry[0]);
          setMappingWarning(
            `That physical input already belongs to ${duplicateStep?.label || duplicateEntry[0]}. Press a different input.`
          );
          rafRef.current = requestAnimationFrame(pollGamepad);
          return;
        }

        const nextMappings = { ...mappings, [step.key]: capturedIdx };
        invalidateDraftProof();
        setMappings(nextMappings);
        setSkippedKeys((current) => {
          const next = new Set(current);
          next.delete(step.key);
          return next;
        });
        setConfirmedButton(step.key);
        setMappingWarning(null);

        if (confirmTimerRef.current) clearTimeout(confirmTimerRef.current);
        confirmTimerRef.current = setTimeout(() => {
          setConfirmedButton((current) => (current === step.key ? null : current));
          confirmTimerRef.current = null;
        }, 600);

        advanceTimerRef.current = setTimeout(() => {
          advanceTimerRef.current = null;
          if (wizardStep < WIZARD_SEQUENCE.length - 1) {
            setWizardStep((s) => s + 1);
          } else {
            setPhase('calibrate');
          }
        }, 650);
      }
    }

    rafRef.current = requestAnimationFrame(pollGamepad);
  }, [gamepadIndex, connected, phase, wizardStep, mappings, invalidateDraftProof]);

  useEffect(() => {
    rafRef.current = requestAnimationFrame(pollGamepad);
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, [pollGamepad]);

  // ── Gamepad connect/disconnect events ─────────────────
  useEffect(() => {
    const handleConnect = (e) => {
      if (isEncoderBoard(e.gamepad)) return;
      console.log('[GamepadSetup] Gamepad connected:', e.gamepad.id);
      invalidateDraftProof();
      setGamepadIndex(e.gamepad.index);
      setGamepadName(e.gamepad.id);
      setConnected(true);
    };
    const handleDisconnect = (e) => {
      console.log('[GamepadSetup] Gamepad disconnected:', e.gamepad.id);
      if (e.gamepad.index === gamepadIndex) {
        invalidateDraftProof();
        setConnected(false);
        setGamepadIndex(null);
      }
    };
    window.addEventListener('gamepadconnected', handleConnect);
    window.addEventListener('gamepaddisconnected', handleDisconnect);
    return () => {
      window.removeEventListener('gamepadconnected', handleConnect);
      window.removeEventListener('gamepaddisconnected', handleDisconnect);
    };
  }, [gamepadIndex, invalidateDraftProof]);

  // ── Derived values ────────────────────────────────────
  const mappedSet = useMemo(() => new Set(Object.keys(mappings)), [mappings]);
  const currentWizStep = WIZARD_SEQUENCE[wizardStep] ?? null;
  const mappedCount = Object.keys(mappings).length;
  const skippedCount = skippedKeys.size;
  const processedCount = mappedCount + skippedCount;
  const progress = (processedCount / WIZARD_SEQUENCE.length) * 100;

  const narrationDescriptorKey = phase === 'map'
    ? (currentWizStep ? `map:${currentWizStep.key}` : '')
    : phase;
  const narrationText = phase === 'detect'
    ? 'Connect your external controller, choose a controller profile, and select Start Guided Wizard when you are ready.'
    : phase === 'map' && currentWizStep
      ? `Press ${currentWizStep.label} on your controller.`
      : phase === 'calibrate'
        ? 'Move both analog sticks to verify tracking. Adjust the deadzone if needed, then select Finish to prepare Review.'
        : phase === 'review'
          ? 'Review is ready. Nothing has been applied to your emulator configurations.'
          : '';
  const narrationSpeakText = speechCoordinator?.speakText;
  const narrationStopSpeaking = speechCoordinator?.stopSpeaking;

  useEffect(() => {
    if (
      !narrationDescriptorKey
      || !narrationText
      || typeof narrationSpeakText !== 'function'
      || typeof narrationStopSpeaking !== 'function'
      || lastAttemptedNarrationDescriptorRef.current === narrationDescriptorKey
    ) {
      return undefined;
    }

    const requestToken = Symbol(`${WIZ_GAMEPAD_SETUP_SPEECH_OWNER}:${narrationDescriptorKey}`);
    const attempt = { descriptorKey: narrationDescriptorKey, requestToken };
    lastAttemptedNarrationDescriptorRef.current = narrationDescriptorKey;
    activeNarrationAttemptRef.current = attempt;
    let cancelled = false;

    void (async () => {
      let outcome = null;
      try {
        outcome = await narrationSpeakText(narrationText, {
          owner: WIZ_GAMEPAD_SETUP_SPEECH_OWNER,
          requestToken,
          allowRapidRepeat: true,
        });
      } catch {
        // The coordinator owns customer-facing voice failure reporting.
      }

      if (cancelled || activeNarrationAttemptRef.current !== attempt) return;
      if (outcome?.status === 'spoken') {
        lastSuccessfulNarrationDescriptorRef.current = narrationDescriptorKey;
      }
      activeNarrationAttemptRef.current = null;
    })();

    return () => {
      cancelled = true;
      if (activeNarrationAttemptRef.current !== attempt) return;
      narrationStopSpeaking(WIZ_GAMEPAD_SETUP_SPEECH_OWNER, requestToken);
      activeNarrationAttemptRef.current = null;
      if (lastAttemptedNarrationDescriptorRef.current === narrationDescriptorKey) {
        lastAttemptedNarrationDescriptorRef.current = null;
      }
    };
  }, [
    narrationDescriptorKey,
    narrationText,
    narrationSpeakText,
    narrationStopSpeaking,
  ]);

  // ── Handlers ──────────────────────────────────────────
  const handleStartWizard = useCallback(() => {
    userDraftStartedRef.current = true;
    wizardBaselineRef.current = {
      mappings: { ...mappings },
      skippedKeys: new Set(skippedKeys),
      deadzone,
      prefsSaved,
    };
    clearMappingTimers();
    invalidateDraftProof();
    setMappings({});
    setSkippedKeys(new Set());
    setWizardStep(0);
    setConfirmedButton(null);
    setMappingWarning(null);
    setWorkflowError(null);
    setPhase('map');
  }, [mappings, skippedKeys, deadzone, prefsSaved, clearMappingTimers, invalidateDraftProof]);

  const handleSkip = useCallback(() => {
    clearMappingTimers();
    invalidateDraftProof();
    const step = WIZARD_SEQUENCE[wizardStep];
    setMappings((current) => {
      const next = { ...current };
      delete next[step.key];
      return next;
    });
    setSkippedKeys((current) => new Set(current).add(step.key));
    setConfirmedButton(null);
    setMappingWarning(null);
    setWorkflowError(null);
    if (wizardStep < WIZARD_SEQUENCE.length - 1) {
      setWizardStep(s => s + 1);
    } else {
      setPhase('calibrate');
    }
  }, [wizardStep, clearMappingTimers, invalidateDraftProof]);

  const handleCancelWizard = useCallback(() => {
    const baseline = wizardBaselineRef.current;
    clearMappingTimers();
    invalidateDraftProof();
    if (baseline) {
      setMappings({ ...baseline.mappings });
      setSkippedKeys(new Set(baseline.skippedKeys));
      setDeadzone(baseline.deadzone);
      setPrefsSaved(baseline.prefsSaved);
    }
    setConfirmedButton(null);
    setMappingWarning(null);
    setWorkflowError(null);
    setPhase('detect');
  }, [clearMappingTimers, invalidateDraftProof]);

  const handleBackMapping = useCallback(() => {
    clearMappingTimers();
    const currentKey = WIZARD_SEQUENCE[wizardStep]?.key;
    const currentHasDecision = Boolean(
      currentKey
      && (Object.prototype.hasOwnProperty.call(mappings, currentKey) || skippedKeys.has(currentKey))
    );
    const targetIndex = currentHasDecision ? wizardStep : wizardStep - 1;
    if (targetIndex < 0) {
      handleCancelWizard();
      return;
    }

    const targetKey = WIZARD_SEQUENCE[targetIndex].key;
    invalidateDraftProof();
    setMappings((current) => {
      const next = { ...current };
      delete next[targetKey];
      return next;
    });
    setSkippedKeys((current) => {
      const next = new Set(current);
      next.delete(targetKey);
      return next;
    });
    setWizardStep(targetIndex);
    setConfirmedButton(null);
    setMappingWarning(null);
    setWorkflowError(null);
  }, [wizardStep, mappings, skippedKeys, clearMappingTimers, handleCancelWizard, invalidateDraftProof]);

  const handleBackFromCalibration = useCallback(() => {
    const finalIndex = WIZARD_SEQUENCE.length - 1;
    const finalKey = WIZARD_SEQUENCE[finalIndex].key;
    invalidateDraftProof();
    setMappings((current) => {
      const next = { ...current };
      delete next[finalKey];
      return next;
    });
    setSkippedKeys((current) => {
      const next = new Set(current);
      next.delete(finalKey);
      return next;
    });
    setWizardStep(finalIndex);
    setWorkflowError(null);
    setPhase('map');
  }, [invalidateDraftProof]);

  const handleProfileSelect = useCallback((profileId, aliasId = null) => {
    userDraftStartedRef.current = true;
    const profileChanged = profileId !== selectedProfile;
    clearMappingTimers();
    invalidateDraftProof();
    if (profileChanged) {
      setMappings({});
      setSkippedKeys(new Set());
      setWizardStep(0);
      setDeadzone(0.15);
      wizardBaselineRef.current = null;
    }
    setSelectedProfile(profileId);
    setPhysicalAlias(aliasId);
    setProfileSource('user_selected');
    setWorkflowError(null);
  }, [selectedProfile, clearMappingTimers, invalidateDraftProof]);

  const createConfigPreview = useCallback(async ({ finalMappings, finalDeadzone, expectedRevision, requestId }) => {
    if (!selectedProfile) {
      throw new Error('Choose a controller profile before creating a preview.');
    }
    if (!runtimeGamepadDevice || runtimeGamepadDevice.joystick_index == null) {
      throw new Error(
        'Wizard could not match this browser controller to one authoritative backend gamepad slot. Reconnect the handheld controller and run Detect Controllers again.'
      );
    }
    const fn = fetchJSON || (async (url, opts) => {
      const r = await fetch(`${API_BASE}${url}`, {
        method: opts?.method ?? 'GET',
        headers: HEADERS(opts?.scope ?? 'state'),
        body: opts?.body ? JSON.stringify(opts.body) : undefined,
      });
      const payload = await r.json();
      if (!r.ok) {
        throw new Error(payload?.detail?.message || payload?.detail || payload?.message || `Request failed (${r.status})`);
      }
      return payload;
    });
    const data = await fn('/api/local/console/retroarch/config/preview', {
      method: 'POST',
      scope: 'config',
      body: {
        profile_id: selectedProfile,
        user_profile_id: userProfileId,
        player: 1,
        mappings: Object.keys(finalMappings).length > 0 ? finalMappings : undefined,
        deadzone: finalDeadzone,
        device_id: runtimeGamepadDevice.device_id,
        joystick_index: runtimeGamepadDevice.joystick_index,
        interface: runtimeGamepadDevice.interface || 'xinput',
      },
    });
    if (!data?.preview_id || data?.status !== 'preview_ready') {
      throw new Error(data?.detail || data?.message || 'RetroArch runtime preview was not created.');
    }
    if (
      configPreviewRequestRef.current !== requestId
      || draftRevisionRef.current !== expectedRevision
    ) {
      throw new Error('The controller setup changed while its preview was being prepared. Review the latest inputs and try again.');
    }
    const stampedPreview = { ...data, draft_revision: expectedRevision };
    setConfigPreview(stampedPreview);
    return stampedPreview;
  }, [selectedProfile, fetchJSON, userProfileId, runtimeGamepadDevice]);

  const handlePreviewConfig = useCallback(async () => {
    userDraftStartedRef.current = true;
    const expectedRevision = draftRevisionRef.current;
    const requestId = configPreviewRequestRef.current + 1;
    configPreviewRequestRef.current = requestId;
    setConfigPreviewLoading(true);
    setWorkflowError(null);
    try {
      return await createConfigPreview({
        finalMappings: { ...mappings },
        finalDeadzone: deadzone,
        expectedRevision,
        requestId,
      });
    } catch (err) {
      if (configPreviewRequestRef.current !== requestId) return null;
      console.error('[GamepadSetup] Preview failed:', err);
      setConfigPreview(null);
      setWorkflowError(err?.message || 'RetroArch preview failed.');
      return null;
    } finally {
      if (configPreviewRequestRef.current === requestId) {
        setConfigPreviewLoading(false);
      }
    }
  }, [createConfigPreview, mappings, deadzone]);

  const handlePreviewWizardTargets = useCallback(async () => {
    if (!selectedProfile) return;
    userDraftStartedRef.current = true;
    const expectedRevision = draftRevisionRef.current;
    const requestId = targetPreviewRequestRef.current + 1;
    targetPreviewRequestRef.current = requestId;
    setTargetPreviewLoading(true);
    setTargetPreviewError(null);
    try {
      const fn = fetchJSON || (async (url, opts) => {
        const r = await fetch(`${API_BASE}${url}`, {
          method: opts?.method ?? 'GET',
          headers: HEADERS(opts?.scope ?? 'state'),
          body: opts?.body ? JSON.stringify(opts.body) : undefined,
        });
        return r.json();
      });
      const cabinetContext = await fn('/api/local/console_wizard/cabinet-context', {
        method: 'GET',
        scope: 'state',
      });
      const ownership = cabinetContext?.ownership || {};
      const targetIds = uniqueTargetIds([
        ownership.wizard_live || [],
        ownership.wizard_preview_only || [],
        ownership.deferred || [],
        ownership.chuck_owned || [],
      ]);
      const previewPairs = await Promise.all(targetIds.map(async (targetId) => {
        try {
          const preview = await fn(`/api/local/console_wizard/controller-config-preview/${encodeURIComponent(targetId)}`, {
            method: 'GET',
            scope: 'state',
          });
          return [targetId, preview];
        } catch (err) {
          return [targetId, { status: 'missing', reason: err?.message || 'Preview route unavailable.' }];
        }
      }));
      const previewResults = Object.fromEntries(previewPairs);
      if (
        targetPreviewRequestRef.current !== requestId
        || draftRevisionRef.current !== expectedRevision
      ) return;
      setTargetPreview({
        status: 'ok',
        generated_from: 'console_wizard_current_backend_truth',
        targets: buildCurrentWizardTargets(cabinetContext, previewResults),
      });
    } catch (err) {
      if (targetPreviewRequestRef.current !== requestId) return;
      console.error('[GamepadSetup] Wizard target preview failed:', err);
      setTargetPreviewError(err?.message || 'Wizard target preview failed.');
    } finally {
      if (targetPreviewRequestRef.current === requestId) {
        setTargetPreviewLoading(false);
      }
    }
  }, [selectedProfile, fetchJSON]);

  const handleFinishCalibration = useCallback(async () => {
    if (finishing) return;
    if (mappedCount === 0) {
      setWorkflowError(
        'Map at least one controller input before preparing Review. Skip keeps that action on the selected profile default; an all-default draft is not saved.'
      );
      return;
    }
    const finalMappings = { ...mappings };
    const finalDeadzone = deadzone;
    const expectedRevision = draftRevisionRef.current;
    const expectedUserProfileId = userProfileId;
    const requestId = configPreviewRequestRef.current + 1;
    configPreviewRequestRef.current = requestId;
    setFinishing(true);
    setConfigPreviewLoading(true);
    setWorkflowError(null);
    setConfigPreview(null);
    try {
      await createConfigPreview({ finalMappings, finalDeadzone, expectedRevision, requestId });
      if (draftRevisionRef.current !== expectedRevision) {
        throw new Error('The controller setup changed before it could be saved. Review the latest inputs and try again.');
      }
      const saveResult = await savePreferences(
        finalMappings,
        finalDeadzone,
        expectedRevision,
        expectedUserProfileId
      );
      if (
        saveResult?.user_changed
        || activeUserProfileRef.current !== expectedUserProfileId
      ) return;
      if (saveResult?.draft_changed) {
        setConfigPreview(null);
        setWorkflowError(
          'Preferences were saved, but Review was not finalized because the live controller changed. Recheck the controller and prepare Review again.'
        );
        setPhase('calibrate');
        return;
      }
      setPhase('review');
    } catch (err) {
      if (activeUserProfileRef.current !== expectedUserProfileId) return;
      console.error('[GamepadSetup] Finish failed:', err);
      setConfigPreview(null);
      setWorkflowError(`Setup is not complete. ${err?.message || 'Review could not be prepared.'}`);
      setPhase('calibrate');
    } finally {
      if (
        configPreviewRequestRef.current === requestId
        && activeUserProfileRef.current === expectedUserProfileId
      ) {
        setConfigPreviewLoading(false);
        setFinishing(false);
      }
    }
  }, [finishing, mappedCount, mappings, deadzone, userProfileId, createConfigPreview, savePreferences]);

  const renderWizardTargetPreview = () => {
    if (targetPreviewError) {
      return (
        <div className="gp-section gp-target-preview">
          <div className="gp-section__title">Wizard Target Preview</div>
          <div className="gp-target-preview__error">{targetPreviewError}</div>
        </div>
      );
    }

    const targets = targetPreview?.targets || [];
    if (!targets.length) return null;

    return (
      <div className="gp-section gp-target-preview">
        <div className="gp-section__title">Wizard Target Preview</div>
        <div className="gp-target-preview__note">
          Preview only. No emulator configs are written from this report.
        </div>
        <div className="gp-target-preview__grid">
          {targets.map(target => (
            <div
              key={target.target}
              className={`gp-target-row gp-target-row--${target.status || 'unknown'}`}
            >
              <div className="gp-target-row__head">
                <span className="gp-target-row__name">{target.name}</span>
                <span className="gp-target-row__status">
                  {(target.status || 'unknown').replace(/_/g, ' ')}
                </span>
              </div>
              <div className="gp-target-row__path">
                {target.target_path || 'No portable target path resolved'}
              </div>
              <div className="gp-target-row__meta">
                <span>{target.classification || 'inventory'}</span>
                <span>{target.target_exists ? 'target exists' : 'target missing'}</span>
                <span>{target.write_support ? 'guarded write support' : 'read/preview only'}</span>
                <span>{target.renderer_ready ? 'renderer ready' : 'renderer pending'}</span>
              </div>
              {target.summary && (
                <div className="gp-target-row__summary">
                  {target.summary.button_count ?? 0} buttons, {target.summary.axis_count ?? 0} axes
                </div>
              )}
              {target.reason && (
                <div className="gp-target-row__reason">{target.reason}</div>
              )}
            </div>
          ))}
        </div>
      </div>
    );
  };

  // ══════════════════════════════════════════════════════
  // RENDER
  // ══════════════════════════════════════════════════════

  // ── Detection / Profile Selection ─────────────────────
  if (phase === 'detect') {
    return (
      <div className="gp-setup">
        <div className="gp-header">
          <span className="gp-header__icon">🎮</span>
          <div className="gp-header__info">
            <div className="gp-header__title">
              Controller Setup
              <span className={`gp-status-dot gp-status-dot--${connected ? 'connected' : 'waiting'}`} />
            </div>
            <div className="gp-header__subtitle">
              {connected ? gamepadName : 'Plug in a controller or press a button to detect…'}
            </div>
          </div>
        </div>

        {connected && (
          <div className="gp-section" style={{ borderColor: 'rgba(34, 197, 94, 0.3)', background: 'linear-gradient(135deg, rgba(34, 197, 94, 0.08), rgba(16, 185, 129, 0.04))' }}>
            <div className="gp-section__title" style={{ color: '#22c55e' }}>
              <span className="material-symbols-outlined" style={{ fontSize: '1rem' }}>check_circle</span>
              Detected as: <strong style={{ color: '#bbf7d0' }}>{gamepadName}</strong>
            </div>
          </div>
        )}

        <div className="gp-section">
          <div className="gp-section__title">
            Select Your Controller Profile
          </div>
          <p style={{ color: '#94a3b8', fontSize: '0.85rem', margin: '0 0 0.75rem' }}>
            {connected
              ? 'Select the profile that matches your connected controller, then start the guided wizard.'
              : 'Choose a profile to preview the controller layout. Plug in your controller for full mapping.'}
          </p>
          <div className="gp-profiles">
            {profiles.map(p => (
              <React.Fragment key={p.profile_id}>
                <button
                  className={`gp-profile-chip ${selectedProfile === p.profile_id && !physicalAlias ? 'gp-profile-chip--active' : ''}`}
                  onClick={() => handleProfileSelect(p.profile_id, null)}
                >
                  {p.name}
                </button>
                {getCompatibleAliases(p).map(alias => (
                  <button
                    key={`${p.profile_id}:${alias.id}`}
                    className={`gp-profile-chip ${selectedProfile === p.profile_id && physicalAlias === alias.id ? 'gp-profile-chip--active' : ''}`}
                    title={alias.note || undefined}
                    onClick={() => handleProfileSelect(p.profile_id, alias.id)}
                  >
                    {alias.label}
                  </button>
                ))}
              </React.Fragment>
            ))}
          </div>
        </div>

        {(selectedProfile || transportDisplayName) && (
          <div className="gp-section">
            <div className="gp-section__title">Controller Identity</div>
            {profileDisplayName && (
              <p style={{ color: '#dbeafe', fontSize: '0.85rem', margin: '0 0 0.35rem' }}>
                Profile: <strong>{profileDisplayName}</strong>
              </p>
            )}
            {transportDisplayName && (
              <p style={{ color: '#cbd5e1', fontSize: '0.85rem', margin: '0 0 0.35rem' }}>
                Detected as: <strong>{transportDisplayName}</strong>
              </p>
            )}
            {identityCompatibilityNote && (
              <p style={{ color: '#fef3c7', fontSize: '0.82rem', margin: 0 }}>
                {identityCompatibilityNote}
              </p>
            )}
            {preferenceSource !== 'none' && (
              <p style={{ color: '#a7f3d0', fontSize: '0.82rem', margin: '0.35rem 0 0' }}>
                {preferenceSource === 'user_tendency'
                  ? `Using ${userDisplayName}'s saved Controller Wizard mapping.`
                  : `No saved Controller Wizard mapping for ${userDisplayName}; using the machine fallback mapping. Save a mapping to make this profile-specific.`}
              </p>
            )}
            {preferenceWarning && (
              <p style={{ color: '#fef3c7', fontSize: '0.82rem', margin: '0.35rem 0 0' }}>
                {preferenceWarning}
              </p>
            )}
          </div>
        )}

        <div className="gp-section" style={{ borderColor: 'rgba(251, 191, 36, 0.28)' }}>
          <div className="gp-section__title" style={{ color: '#fbbf24' }}>
            Mapping Source Note
          </div>
          <p style={{ color: '#fef3c7', fontSize: '0.85rem', margin: 0 }}>
            This setup saves subordinate handheld gamepad preferences and prepares a reviewed
            emulator preview. Controller Chuck remains the source for cabinet controls.
          </p>
        </div>

        {/* Show controller preview when profile selected */}
        {selectedProfile && (
          <div className="gp-twin" style={{ padding: '1rem' }}>
            <div className="gp-twin__svg-wrap" style={{ maxWidth: '420px' }}>
              <ControllerSVG
                activeButton={null}
                confirmedButton={confirmedButton}
                pressedButtons={pressedButtons}
                mappedButtons={mappedSet}
                profileId={selectedProfile}
              />
            </div>
          </div>
        )}

        <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'center' }}>
          <button
            className="gp-btn gp-btn--primary"
            onClick={handleStartWizard}
            disabled={!selectedProfile}
          >
            🧙‍♂️ Start Guided Wizard
          </button>
          {selectedProfile && (
            <button
              className="gp-btn gp-btn--amber"
              onClick={handlePreviewConfig}
              disabled={configPreviewLoading}
              aria-busy={configPreviewLoading}
            >
              Preview RetroArch Config
            </button>
          )}
          {selectedProfile && (
            <button
              className="gp-btn"
              onClick={handlePreviewWizardTargets}
              disabled={targetPreviewLoading}
            >
              {targetPreviewLoading ? 'Previewing...' : 'Preview Wizard Target Configs'}
            </button>
          )}
        </div>

        <div
          className="gp-wizard-warning"
          role={workflowError ? 'alert' : 'status'}
          aria-live={workflowError ? 'assertive' : 'polite'}
        >
          {workflowError}
        </div>

        {renderWizardTargetPreview()}
      </div>
    );
  }

  // ── Wizard Phase ──────────────────────────────────────
  if (phase === 'map') {
    return (
      <div className="gp-setup">
        <div className="gp-header">
          <span className="gp-header__icon">🧙‍♂️</span>
          <div className="gp-header__info">
            <div className="gp-header__title">
              Guided Button Mapping
              <span className={`gp-status-dot gp-status-dot--${connected ? 'connected' : 'disconnected'}`} />
            </div>
            <div className="gp-header__subtitle">{gamepadName}</div>
          </div>
          <div className="gp-header__actions">
            <button className="gp-btn" onClick={handleCancelWizard}>Cancel</button>
          </div>
        </div>

        <div className="gp-body">
          {/* Digital Twin */}
          <div className="gp-twin">
            <div className="gp-twin__svg-wrap">
              <ControllerSVG
                activeButton={currentWizStep?.key}
                confirmedButton={confirmedButton}
                pressedButtons={pressedButtons}
                mappedButtons={mappedSet}
                profileId={selectedProfile}
              />
            </div>

            {currentWizStep && (
              <div className="gp-wizard-prompt">
                <div className="gp-wizard-prompt__text">
                  Press <strong>{currentWizStep.label}</strong> on your controller
                </div>
                <div className="gp-wizard-prompt__progress">
                  <div
                    className="gp-wizard-prompt__bar"
                    role="progressbar"
                    aria-label="Controller mapping progress"
                    aria-valuemin={0}
                    aria-valuemax={WIZARD_SEQUENCE.length}
                    aria-valuenow={processedCount}
                    aria-valuetext={`${mappedCount} mapped, ${skippedCount} skipped capture${skippedCount === 1 ? '' : 's'}; skipped actions retain profile defaults`}
                  >
                    <div className="gp-wizard-prompt__fill" style={{ width: `${progress}%` }} />
                  </div>
                  <span className="gp-wizard-prompt__count">
                    {processedCount} / {WIZARD_SEQUENCE.length}
                  </span>
                </div>
                <div className="gp-wizard-progress-detail">
                  {mappedCount} mapped / {skippedCount} skipped capture{skippedCount === 1 ? '' : 's'}
                </div>
                <div
                  className="gp-wizard-warning"
                  role={mappingWarning ? 'alert' : 'status'}
                  aria-live={mappingWarning ? 'assertive' : 'polite'}
                >
                  {mappingWarning}
                </div>
                <div className="gp-wizard-actions">
                  <button className="gp-btn" onClick={handleBackMapping}>
                    ↩ Back
                  </button>
                  <button className="gp-btn" onClick={handleSkip}>
                    Skip →
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* Sidebar: mapping list */}
          <div className="gp-sidebar">
            <div className="gp-sidebar__title">Button Mappings</div>
            {WIZARD_SEQUENCE.map((step, idx) => {
              const mapped = mappings[step.key];
              const skipped = skippedKeys.has(step.key);
              const isCurrent = idx === wizardStep;
              const isDone = mapped !== undefined || skipped;
              return (
                <div
                  key={step.key}
                  className={`gp-mapping-row ${isCurrent ? 'gp-mapping-row--active' : ''} ${isDone ? 'gp-mapping-row--done' : ''} ${skipped ? 'gp-mapping-row--skipped' : ''} ${confirmedButton === step.key ? 'gp-mapping-row--confirmed' : ''}`}
                >
                  <span className="gp-mapping-row__label">{step.label}</span>
                  {mapped !== undefined ? (
                    <span className="gp-mapping-row__value">btn {mapped}</span>
                  ) : skipped ? (
                    <span className="gp-mapping-row__skipped">profile default</span>
                  ) : isCurrent ? (
                    <span className="gp-mapping-row__pending">⏳ waiting…</span>
                  ) : (
                    <span className="gp-mapping-row__pending">—</span>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>
    );
  }

  // ── Calibration Phase ─────────────────────────────────
  if (phase === 'calibrate') {
    const scopeSize = 100;
    const clamp = (v) => Math.max(-1, Math.min(1, v));
    const toPx = (v) => ((clamp(v) + 1) / 2) * scopeSize;

    return (
      <div className="gp-setup">
        <div className="gp-header">
          <span className="gp-header__icon">🎯</span>
          <div className="gp-header__info">
            <div className="gp-header__title">
              Analog Stick Calibration
              <span className={`gp-status-dot gp-status-dot--${connected ? 'connected' : 'disconnected'}`} />
            </div>
            <div className="gp-header__subtitle">Move both sticks to verify tracking. Adjust deadzone as needed.</div>
          </div>
          <div className="gp-header__actions">
            <button className="gp-btn" onClick={handleBackFromCalibration} disabled={finishing}>
              Back
            </button>
            <button className="gp-btn" onClick={handleCancelWizard} disabled={finishing}>
              Cancel
            </button>
            <button
              className="gp-btn gp-btn--primary gp-finish-review-btn"
              onClick={handleFinishCalibration}
              disabled={finishing}
              aria-busy={finishing}
            >
              {finishing ? 'Preparing Review…' : 'Finish'}
            </button>
          </div>
        </div>

        <div className="gp-body" style={{ gridTemplateColumns: '1fr' }}>
          <div className="gp-twin">
            <div className="gp-twin__svg-wrap" style={{ maxWidth: '400px' }}>
              <ControllerSVG
                activeButton={null}
                confirmedButton={confirmedButton}
                pressedButtons={pressedButtons}
                mappedButtons={mappedSet}
                profileId={selectedProfile}
              />
            </div>

            <div className="gp-calibration">
              <div className="gp-calibration__title">Live Analog Tracking</div>
              <div className="gp-sticks">
                {/* Left Stick */}
                <div className="gp-stick">
                  <div className="gp-stick__label">Left Stick</div>
                  <div className="gp-stick__scope">
                    <div
                      className="gp-stick__deadzone"
                      style={{
                        width: `${deadzone * scopeSize}px`,
                        height: `${deadzone * scopeSize}px`,
                      }}
                    />
                    <div
                      className="gp-stick__dot"
                      style={{
                        left: `${toPx(stickPositions.lx)}px`,
                        top: `${toPx(stickPositions.ly)}px`,
                      }}
                    />
                  </div>
                </div>

                {/* Right Stick */}
                <div className="gp-stick">
                  <div className="gp-stick__label">Right Stick</div>
                  <div className="gp-stick__scope">
                    <div
                      className="gp-stick__deadzone"
                      style={{
                        width: `${deadzone * scopeSize}px`,
                        height: `${deadzone * scopeSize}px`,
                      }}
                    />
                    <div
                      className="gp-stick__dot"
                      style={{
                        left: `${toPx(stickPositions.rx)}px`,
                        top: `${toPx(stickPositions.ry)}px`,
                      }}
                    />
                  </div>
                </div>
              </div>

              <div className="gp-deadzone">
                <span className="gp-deadzone__label">Deadzone</span>
                <input
                  type="range"
                  className="gp-deadzone__slider"
                  min="0"
                  max="50"
                  value={Math.round(deadzone * 100)}
                  aria-label="Controller deadzone percentage"
                  onChange={(event) => {
                    invalidateDraftProof();
                    setWorkflowError(null);
                    setDeadzone(parseInt(event.target.value, 10) / 100);
                  }}
                  disabled={finishing}
                />
                <span className="gp-deadzone__value">{Math.round(deadzone * 100)}%</span>
              </div>
              <div
                className="gp-wizard-warning"
                role={workflowError ? 'alert' : 'status'}
                aria-live={workflowError ? 'assertive' : 'polite'}
              >
                {workflowError}
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // ── Review Phase ──────────────────────────────────────
  // Review is intentionally not completion. Durable completion belongs to the receipt transaction flow.
  if (phase === 'review') {
    return (
      <div className="gp-setup">
        <div className="gp-complete gp-complete--review">
          <div className="gp-complete__icon">📝</div>
          <div className="gp-complete__title">Review Controller Setup</div>
          <div className="gp-complete__sub">
            {mappedCount} mapped · {skippedCount} skipped capture{skippedCount === 1 ? '' : 's'} using profile defaults
            {prefsSaved ? ' · Preferences saved' : ''}
            {configPreview?.preview_id ? ' · Preview ready' : ''}
          </div>
          <div className="gp-complete__note">
            Review the frozen result below. Controller Chuck remains the source for cabinet controls;
            this Wizard draft cannot override cabinet wiring or Blinky lighting.
          </div>
          <div className="gp-complete__actions">
            <button
              className="gp-btn"
              onClick={() => {
                setWorkflowError(null);
                setPhase('calibrate');
              }}
            >
              Back to Calibration
            </button>
            {selectedProfile && (
              <button
                className="gp-btn"
                onClick={handlePreviewWizardTargets}
                disabled={targetPreviewLoading}
              >
                {targetPreviewLoading ? 'Previewing...' : 'Preview Wizard Target Configs'}
              </button>
            )}
            {onClose && (
              <button className="gp-btn" onClick={onClose}>
                Close Review
              </button>
            )}
          </div>
          <div className="gp-wizard-warning gp-wizard-warning--neutral" role="status" aria-live="polite">
            Review is ready. Applying to emulators becomes available after protected Undo is prepared.
          </div>
        </div>

        {/* Show config preview if available */}
        {configPreview?.cfg_content && (
          <div className="gp-section">
            <div className="gp-section__title">RetroArch Config Preview</div>
            <div className="gp-target-preview__note">
              Runtime target: {configPreview.runtime_target || configPreview.target_file}
              {configPreview.runtime_alignment_status === 'repair_required'
                ? ` • ${configPreview.runtime_repairs?.length || 0} stale LaunchBox path(s) will be repaired in the same transaction.`
                : ' • LaunchBox runtime paths are aligned.'}
            </div>
            <pre style={{
              background: 'rgba(15, 23, 42, 0.8)',
              padding: '0.75rem',
              borderRadius: '8px',
              fontSize: '0.72rem',
              color: '#94a3b8',
              overflow: 'auto',
              maxHeight: '240px',
              fontFamily: "'Fira Code', monospace",
            }}>
              {configPreview.cfg_content}
            </pre>
          </div>
        )}

        {renderWizardTargetPreview()}
      </div>
    );
  }

  return null;
}
