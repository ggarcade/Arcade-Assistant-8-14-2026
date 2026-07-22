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
 *  5. RetroArch Config Preview / Apply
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

export default function GamepadSetupOverlay({
  onClose,
  fetchJSON,
  userProfileId = 'guest',
  userDisplayName = 'Guest',
}) {
  // ── State ─────────────────────────────────────────────
  const [phase, setPhase]           = useState('detect');  // detect | wizard | calibrate | complete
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
  const [pressedButtons, setPressedButtons] = useState(new Set());
  const [confirmedButton, setConfirmedButton] = useState(null);

  // Calibration state
  const [stickPositions, setStickPositions] = useState({ lx: 0, ly: 0, rx: 0, ry: 0 });
  const [deadzone, setDeadzone]             = useState(0.15);

  // Config apply
  const [configPreview, setConfigPreview] = useState(null);
  const [targetPreview, setTargetPreview] = useState(null);
  const [targetPreviewLoading, setTargetPreviewLoading] = useState(false);
  const [targetPreviewError, setTargetPreviewError] = useState(null);
  const [applying, setApplying]           = useState(false);
  const [applyResult, setApplyResult]     = useState(null);
  const [applyError, setApplyError]       = useState(null);
  const [prefsSaved, setPrefsSaved]       = useState(false);
  const [preferenceSource, setPreferenceSource] = useState('none');
  const [preferenceWarning, setPreferenceWarning] = useState(null);

  // Refs
  const rafRef    = useRef(null);
  const prevBtns  = useRef([]);
  const advanceTimerRef = useRef(null);
  const confirmTimerRef = useRef(null);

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

  useEffect(() => () => {
    if (advanceTimerRef.current) clearTimeout(advanceTimerRef.current);
    if (confirmTimerRef.current) clearTimeout(confirmTimerRef.current);
  }, []);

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

  // ── Load saved preferences on mount ───────────────────
  useEffect(() => {
    const loadPrefs = async () => {
      try {
        const fn = fetchJSON || (async (url) => {
          const r = await fetch(`${API_BASE}${url}`, { headers: HEADERS() });
          return r.json();
        });
        const data = await fn(`/api/local/console/gamepad/preferences${preferenceQuery(userProfileId)}`);
        setPreferenceSource(data?.source || 'none');
        setPreferenceWarning(data?.warning || null);
        if (data?.status === 'ok' && data.preferences) {
          const p = data.preferences;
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
        console.warn('[GamepadSetup] No saved preferences:', err);
      }
    };
    loadPrefs();
  }, [fetchJSON, userProfileId]);

  // ── Save preferences helper ───────────────────────────
  const savePreferences = useCallback(async (finalMappings, finalDeadzone) => {
    if (!selectedProfile) return;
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
          user_profile_id: userProfileId,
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
        setPrefsSaved(true);
        setPreferenceSource(result.source || 'user_tendency');
        setPreferenceWarning(null);
        console.log('[GamepadSetup] Preferences saved:', result);
      }
    } catch (err) {
      console.error('[GamepadSetup] Failed to save preferences:', err);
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
    const currentStep = phase === 'wizard' ? WIZARD_SEQUENCE[wizardStep] : null;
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
    if (phase === 'wizard' && newPresses.length > 0 && !advanceTimerRef.current) {
      const step = WIZARD_SEQUENCE[wizardStep];
      if (step) {
        const capturedIdx = newPresses[0];
        const nextMappings = { ...mappings, [step.key]: capturedIdx };
        setMappings(nextMappings);
        setConfirmedButton(step.key);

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
            savePreferences(nextMappings, deadzone);
          }
        }, 650);
      }
    }

    rafRef.current = requestAnimationFrame(pollGamepad);
  }, [gamepadIndex, connected, phase, wizardStep, mappings, savePreferences, deadzone]);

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
      setGamepadIndex(e.gamepad.index);
      setGamepadName(e.gamepad.id);
      setConnected(true);
    };
    const handleDisconnect = (e) => {
      console.log('[GamepadSetup] Gamepad disconnected:', e.gamepad.id);
      if (e.gamepad.index === gamepadIndex) {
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
  }, [gamepadIndex]);

  // ── Derived values ────────────────────────────────────
  const mappedSet = useMemo(() => new Set(Object.keys(mappings)), [mappings]);
  const currentWizStep = WIZARD_SEQUENCE[wizardStep] ?? null;
  const progress = (Object.keys(mappings).length / WIZARD_SEQUENCE.length) * 100;

  // ── Handlers ──────────────────────────────────────────
  const handleStartWizard = useCallback(() => {
    if (advanceTimerRef.current) clearTimeout(advanceTimerRef.current);
    if (confirmTimerRef.current) clearTimeout(confirmTimerRef.current);
    setMappings({});
    setWizardStep(0);
    setConfirmedButton(null);
    setPhase('wizard');
  }, []);

  const handleSkip = useCallback(() => {
    if (advanceTimerRef.current) {
      clearTimeout(advanceTimerRef.current);
      advanceTimerRef.current = null;
    }
    if (confirmTimerRef.current) {
      clearTimeout(confirmTimerRef.current);
      confirmTimerRef.current = null;
    }
    setConfirmedButton(null);
    if (wizardStep < WIZARD_SEQUENCE.length - 1) {
      setWizardStep(s => s + 1);
    } else {
      setPhase('calibrate');
    }
  }, [wizardStep]);

  const handleUndo = useCallback(() => {
    if (advanceTimerRef.current) {
      clearTimeout(advanceTimerRef.current);
      advanceTimerRef.current = null;
    }
    if (confirmTimerRef.current) {
      clearTimeout(confirmTimerRef.current);
      confirmTimerRef.current = null;
    }
    setConfirmedButton(null);
    if (wizardStep > 0) {
      const prevStep = WIZARD_SEQUENCE[wizardStep - 1];
      setMappings(prev => {
        const next = { ...prev };
        delete next[prevStep.key];
        return next;
      });
      setWizardStep(s => s - 1);
    }
  }, [wizardStep]);

  const handleProfileSelect = useCallback((profileId, aliasId = null) => {
    setSelectedProfile(profileId);
    setPhysicalAlias(aliasId);
    setProfileSource('user_selected');
  }, []);

  const handleCancelWizard = useCallback(() => {
    if (advanceTimerRef.current) {
      clearTimeout(advanceTimerRef.current);
      advanceTimerRef.current = null;
    }
    if (confirmTimerRef.current) {
      clearTimeout(confirmTimerRef.current);
      confirmTimerRef.current = null;
    }
    setConfirmedButton(null);
    setPhase('detect');
  }, []);

  const handlePreviewConfig = useCallback(async () => {
    if (!selectedProfile) return;
    if (!runtimeGamepadDevice || runtimeGamepadDevice.joystick_index == null) {
      setApplyError(
        'Wizard could not match this browser controller to one authoritative backend gamepad slot. Reconnect the handheld controller and run Detect Controllers again.'
      );
      return;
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
      const data = await fn('/api/local/console/retroarch/config/preview', {
        method: 'POST',
        scope: 'config',
        body: {
          profile_id: selectedProfile,
          user_profile_id: userProfileId,
          player: 1,
          mappings: Object.keys(mappings).length > 0 ? mappings : undefined,
          deadzone,
          device_id: runtimeGamepadDevice.device_id,
          joystick_index: runtimeGamepadDevice.joystick_index,
          interface: runtimeGamepadDevice.interface || 'xinput',
        },
      });
      if (!data?.preview_id || data?.status !== 'preview_ready') {
        throw new Error(data?.detail || data?.message || 'RetroArch runtime preview was not created.');
      }
      setConfigPreview(data);
      setApplyError(null);
    } catch (err) {
      console.error('[GamepadSetup] Preview failed:', err);
      setApplyError(err?.message || 'RetroArch preview failed.');
    }
  }, [selectedProfile, mappings, deadzone, fetchJSON, userProfileId, runtimeGamepadDevice]);

  const handlePreviewWizardTargets = useCallback(async () => {
    if (!selectedProfile) return;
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
      setTargetPreview({
        status: 'ok',
        generated_from: 'console_wizard_current_backend_truth',
        targets: buildCurrentWizardTargets(cabinetContext, previewResults),
      });
    } catch (err) {
      console.error('[GamepadSetup] Wizard target preview failed:', err);
      setTargetPreviewError(err?.message || 'Wizard target preview failed.');
    } finally {
      setTargetPreviewLoading(false);
    }
  }, [selectedProfile, fetchJSON]);

  const handleApplyConfig = useCallback(async () => {
    if (!selectedProfile) return;
    if (!configPreview?.preview_id) {
      await handlePreviewConfig();
      setApplyError('Preview created. Review the runtime target, then confirm Apply again.');
      return;
    }
    setApplying(true);
    setApplyError(null);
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
      const data = await fn('/api/local/console/retroarch/config/apply', {
        method: 'POST',
        scope: 'config',
        body: {
          profile_id: selectedProfile,
          user_profile_id: userProfileId,
          player: 1,
          mappings: Object.keys(mappings).length > 0 ? mappings : undefined,
          deadzone,
          device_id: runtimeGamepadDevice?.device_id,
          joystick_index: runtimeGamepadDevice?.joystick_index,
          interface: runtimeGamepadDevice?.interface || 'xinput',
          preview_id: configPreview.preview_id,
          confirmed: true,
        },
      });
      if (data?.status !== 'applied') {
        throw new Error(data?.detail || data?.message || 'RetroArch runtime apply did not complete.');
      }
      setApplyResult(data);
      setPhase('complete');
    } catch (err) {
      console.error('[GamepadSetup] Apply failed:', err);
      setApplyError(err?.message || 'RetroArch apply failed.');
      setConfigPreview(null);
    } finally {
      setApplying(false);
    }
  }, [selectedProfile, mappings, deadzone, fetchJSON, userProfileId, runtimeGamepadDevice, configPreview, handlePreviewConfig]);

  const handleFinishCalibration = useCallback(() => {
    if (selectedProfile) {
      handlePreviewConfig();
    }
    setPhase('complete');
  }, [selectedProfile, handlePreviewConfig]);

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
            This setup saves handheld gamepad preferences for RetroArch preview/apply and
            Console Wizard configure-all. Controller Chuck remains the source for cabinet controls.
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
          >
            🧙‍♂️ Start Guided Wizard
          </button>
          {selectedProfile && (
            <button className="gp-btn gp-btn--amber" onClick={handlePreviewConfig}>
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

        {renderWizardTargetPreview()}
      </div>
    );
  }

  // ── Wizard Phase ──────────────────────────────────────
  if (phase === 'wizard') {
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
                  <div className="gp-wizard-prompt__bar">
                    <div className="gp-wizard-prompt__fill" style={{ width: `${progress}%` }} />
                  </div>
                  <span className="gp-wizard-prompt__count">
                    {Object.keys(mappings).length} / {WIZARD_SEQUENCE.length}
                  </span>
                </div>
                <div className="gp-wizard-actions">
                  <button className="gp-btn" onClick={handleUndo} disabled={wizardStep === 0}>
                    ↩ Undo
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
              const isCurrent = idx === wizardStep;
              const isDone = mapped !== undefined;
              return (
                <div
                  key={step.key}
                  className={`gp-mapping-row ${isCurrent ? 'gp-mapping-row--active' : ''} ${isDone ? 'gp-mapping-row--done' : ''} ${confirmedButton === step.key ? 'gp-mapping-row--confirmed' : ''}`}
                >
                  <span className="gp-mapping-row__label">{step.label}</span>
                  {isDone ? (
                    <span className="gp-mapping-row__value">btn {mapped}</span>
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
            <button className="gp-btn gp-btn--primary" onClick={handleFinishCalibration}>
              ✅ Finish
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
                  onChange={e => setDeadzone(parseInt(e.target.value, 10) / 100)}
                />
                <span className="gp-deadzone__value">{Math.round(deadzone * 100)}%</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // ── Complete Phase ────────────────────────────────────
  if (phase === 'complete') {
    return (
      <div className="gp-setup">
        <div className="gp-complete">
          <div className="gp-complete__icon">✅</div>
          <div className="gp-complete__title">Controller Setup Complete!</div>
          <div className="gp-complete__sub">
            {Object.keys(mappings).length} of {WIZARD_SEQUENCE.length} buttons mapped
            {prefsSaved ? ' • Preferences saved' : ''}
            {applyResult?.status === 'applied' ? ' • LaunchBox RetroArch config verified' : ''}
          </div>
          <div className="gp-complete__note">
            Preferences saved here are the source for Console Wizard configure-all.
            Controller Chuck remains the source for cabinet/control-panel mappings.
          </div>
          <div className="gp-complete__actions">
            <button className="gp-btn" onClick={handleStartWizard}>
              🔄 Re-Map
            </button>
            {selectedProfile && !applyResult && (
              <button
                className="gp-btn gp-btn--primary"
                onClick={handleApplyConfig}
                disabled={applying}
              >
                {applying ? 'Applying…' : '📝 Confirm & Apply RetroArch Config'}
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
            {onClose && (
              <button className="gp-btn" onClick={onClose}>
                Done
              </button>
            )}
          </div>
        </div>

        {applyError && (
          <div className="gp-section">
            <div className="gp-section__title">RetroArch Configuration Needs Attention</div>
            <div className="gp-target-preview__error">{applyError}</div>
          </div>
        )}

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
