/**
 * ControllerChuckPanel.jsx
 * Visual arcade cabinet controller layout for Chuck persona.
 *
 * BUTTON LAW (doctrine — do not change):
 *   Top row:    1  2  3  7      (P1/P2: 8-button)
 *   Bottom row: 4  5  6  8
 *   P3/P4: 4-button only → top: 1  2  |  bottom: 4  5
 *
 * PHYSICAL LAYOUT (matches cabinet top-to-bottom):
 *   Row 1: Player 3 | Player 4   ← 4-button (back players)
 *   Row 2: Player 1 | Player 2   ← 8-button (front players)
 */

import React, {
  useState, useEffect, useCallback, useMemo, useRef, useReducer, memo
} from 'react';
import { useInputDetection } from '../../hooks/useInputDetection';
import { useProfileContext } from '../../context/ProfileContext';
import { getGatewayWsUrl } from '../../services/gateway';
import { speak as speakTTS, stopSpeaking as stopTTS } from '../../services/ttsClient';
import { buildStandardHeaders, resolveDeviceId } from '../../utils/identity';
import { EngineeringBaySidebar, ENGINEERING_BAY_EMPTY_CHAT_PLACEHOLDER, deriveMicHandlersPhase } from '../_kit/EngineeringBaySidebar';
import useGemSpeech from '../../hooks/useGemSpeech';
import { chuckContextAssembler, buildChuckGreeting } from './chuckContextAssembler';
import { buildFixPulseMap, normalizeExplain } from './chuckProposedFix';
import { chuckChips } from './chuckChips';
import CabinetControlStatus from './CabinetControlStatus';
import ChuckReadinessStrip from './ChuckReadinessStrip';
import {
  fetchBaseline,
  fetchCascadeStatus,
  requestCascade,
} from './apiHelpers';
import {
  buildChuckTeachReview,
  chuckSetupWorkflowReducer,
  CHUCK_SETUP_STATES,
  createInitialChuckSetupWorkflowState,
  formatWorkflowStateLabel,
  getChuckTeachTarget,
  mappingKeyForTarget,
} from './chuckSetupWorkflow';
import { refreshControllerDevices } from '../../services/deviceClient';
import MameControllerConfigLane from './MameControllerConfigLane';
import MameGamepadControllerConfigLane from './MameGamepadControllerConfigLane';
import Model2ControllerConfigLane from './Model2ControllerConfigLane';
import SupermodelControllerConfigLane from './SupermodelControllerConfigLane';
import './controller-chuck.css';
import './chuck-layout.css';
import './chuck-sidebar.css';
import '../_kit/EngineeringBaySidebar.css';


// ── Constants ───────────────────────────────────────────────────────────────
const API_BASE = '/api/local/controller';
const HARDWARE_API = '/api/local/hardware';
const CHUCK_API = '/api/local/chuck';
const DIAG_INPUT_FIRST_MISS_MS = 5000;
const DIAG_INPUT_SECOND_MISS_MS = 6500;
const DIAG_SPEAK_COOLDOWN_MS = 1200;
const DIAG_INPUT_TEST_IDLE = {
  status: 'idle',
  expectedControlKey: null,
  expectedLabel: '',
  message: '',
  missCount: 0,
  lastEventTimestamp: null,
  latestInput: null,
  startedAt: null,
  startedBy: null,
};
const INPUT_PROOF_IDLE = {
  status: 'not_started',
  message: 'No accepted controller input proof yet.',
  accepted_proof: null,
};
const TEACH_STALE_EVENT_GRACE_MS = 100;
const TEACH_LISTENER_STATES = new Set([
  CHUCK_SETUP_STATES.INPUT_PROVEN,
  CHUCK_SETUP_STATES.TEACHING,
  CHUCK_SETUP_STATES.REVIEW,
  CHUCK_SETUP_STATES.SAVE_PREVIEWED,
]);
// Chuck's TTS voice is resolved server-side from the 'chuck' voice_profile
// (.env CHUCK_VOICE_ID — currently "Paulie", OBLxU3DhFiBOh33EeRvi). That .env
// value is the single source of truth: do NOT hardcode a voiceId on the persona
// or it overrides the profile and silently wins (CODE_STANDARD Rule 2).

/** CHUCK-2/D7: Chuck presents only the four native cabinet config lanes. */
const CHUCK_PREVIEW_EMULATORS = [
  'mame', 'mame_gamepad', 'model2', 'supermodel',
];
const MAME_FIRST_TARGETS = ['mame'];

function previewMatchesTargets(preview, targets) {
  const actual = Array.isArray(preview?.target_ids) ? preview.target_ids : [];
  if (actual.length !== targets.length) return false;
  return targets.every((target, index) => actual[index] === target);
}

/** Chuck persona config for EngineeringBaySidebar */
const CHUCK_PERSONA = {
  agentName: 'Chuck',
  title: 'CONTROLLER CHUCK',
  subtitle: 'Arcade Encoder Board Mapping',
  chatEndpoint: '/api/local/chuck/chat',
  diagnosisMode: true,
  diagnosisPrompt: 'CHUCK DIAG - what needs fixing?',
  chatPrompt: 'Ask Chuck about controller mappings, GPIO, or arcade setup.',
  quickChips: [
    'Scan encoder board',
    'Fix button mapping',
    'Controller not detected',
  ],
  id: 'chuck',
  name: 'CHUCK',
  icon: '⚙️',
  icon2: '🕹️',
  accentColor: '#22c55e',
  accentGlow: 'rgba(34,197,94,0.35)',
  scannerLabel: 'Analyzing.',
  voiceProfile: 'chuck',
  buildGreeting: buildChuckGreeting,
  exitMessage: 'Chuck diagnosis mode is closed.',
  emptyHint: ENGINEERING_BAY_EMPTY_CHAT_PLACEHOLDER,
  chips: chuckChips,
};

/** Flame SVG background — matches the physical panel aesthetic */
const FlameSVG = memo(() => (
  <div className="chuck-flames" aria-hidden="true">
    <svg viewBox="0 0 1200 80" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="fg1" x1="0" y1="1" x2="0" y2="0">
          <stop offset="0%" stopColor="#ff6600" stopOpacity="0.9" />
          <stop offset="100%" stopColor="#ff2200" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="fg2" x1="0" y1="1" x2="0" y2="0">
          <stop offset="0%" stopColor="#ff4400" stopOpacity="0.7" />
          <stop offset="100%" stopColor="#ff8800" stopOpacity="0" />
        </linearGradient>
      </defs>
      {/* Flame tongues across the bottom */}
      <path d="M0,80 C30,50 50,30 80,60 C100,80 120,20 150,55 C170,75 200,10 230,50 C255,80 280,30 310,60 L310,80Z" fill="url(#fg1)" />
      <path d="M280,80 C310,45 340,20 370,55 C395,78 420,15 450,50 C475,78 510,25 540,58 C565,78 590,30 620,60 L620,80Z" fill="url(#fg2)" />
      <path d="M580,80 C615,42 645,18 680,52 C705,75 735,12 765,48 C792,76 820,22 855,56 C878,76 905,28 935,62 L935,80Z" fill="url(#fg1)" />
      <path d="M880,80 C920,40 950,15 990,50 C1015,74 1045,10 1075,46 C1100,72 1130,20 1160,55 C1180,70 1200,40 1200,60 L1200,80Z" fill="url(#fg2)" />
    </svg>
  </div>
));
FlameSVG.displayName = 'FlameSVG';

/** Button layout per player type */
const LAYOUT_8BTN = {
  topRow: [1, 2, 3, 7],
  bottomRow: [4, 5, 6, 8],
};
const LAYOUT_4BTN = {
  topRow: [1, 2],
  bottomRow: [3, 4],
};

/** Player meta — visual order top→bottom = back→front of cabinet */
const PLAYERS_4P = [
  { id: 'p3', label: 'PLAYER 3', cls: 'p3', layout: LAYOUT_4BTN },
  { id: 'p4', label: 'PLAYER 4', cls: 'p4', layout: LAYOUT_4BTN },
  { id: 'p1', label: 'PLAYER 1', cls: 'p1', layout: LAYOUT_8BTN },
  { id: 'p2', label: 'PLAYER 2', cls: 'p2', layout: LAYOUT_8BTN },
];

const PLAYERS_2P = [
  { id: 'p1', label: 'PLAYER 1', cls: 'p1', layout: LAYOUT_8BTN },
  { id: 'p2', label: 'PLAYER 2', cls: 'p2', layout: LAYOUT_8BTN },
];

const resolveChuckDeviceId = () => resolveDeviceId();

const chuckHeaders = (scope = 'state', json = false, turnMode = 'chat') => buildStandardHeaders({
  panel: 'controller-chuck',
  scope,
  turnMode,
  extraHeaders: json ? { 'Content-Type': 'application/json' } : {},
});

function inferControlType(controlKey) {
  if (controlKey?.includes('.button') || controlKey?.endsWith('.coin') || controlKey?.endsWith('.start')) {
    return 'button';
  }
  if (controlKey?.includes('.up') || controlKey?.includes('.down') || controlKey?.includes('.left') || controlKey?.includes('.right')) {
    return 'joystick';
  }
  return 'button';
}

function extractErrorMessage(error, fallback) {
  if (!error) return fallback;
  if (typeof error === 'string') return error;
  if (error?.message) return error.message;
  if (typeof error?.detail === 'string') return error.detail;
  if (typeof error?.detail?.message === 'string') return error.detail.message;
  return fallback;
}

function normalizeBoardStatus(board) {
  if (!board) return 'offline';
  const status = String(board.status || '').toLowerCase();
  if (status === 'ready' || status === 'connected' || board.detected) {
    return 'ready';
  }
  if (status === 'error') {
    return 'error';
  }
  if (status === 'scanning') {
    return 'scanning';
  }
  return 'offline';
}

function normalizeDeviceScanPayload(payload) {
  return {
    status: payload?.status || 'unknown',
    controllers: Array.isArray(payload?.controllers) ? payload.controllers : [],
    board_candidates: Array.isArray(payload?.board_candidates) ? payload.board_candidates : [],
    selected_authority: payload?.selected_authority || null,
    hints: Array.isArray(payload?.hints) ? payload.hints : [],
    errors: Array.isArray(payload?.errors) ? payload.errors : [],
  };
}

function formatControlLabel(controlKey) {
  if (!controlKey) return 'No control captured';
  return controlKey
    .replace(/\./g, ' ')
    .replace(/\bbutton(\d+)\b/gi, 'Button $1')
    .replace(/\bcoin\b/gi, 'Coin')
    .replace(/\bstart\b/gi, 'Start')
    .replace(/\bup\b/gi, 'Up')
    .replace(/\bdown\b/gi, 'Down')
    .replace(/\bleft\b/gi, 'Left')
    .replace(/\bright\b/gi, 'Right')
    .replace(/\bp(\d)\b/gi, 'P$1')
    .replace(/\s+/g, ' ')
    .trim();
}

function normalizeControlKey(controlKey) {
  const text = String(controlKey || '').trim().toLowerCase();
  return text || null;
}

function normalizeDiagnosticPayload(payload = {}) {
  const expectedControlKey = normalizeControlKey(
    payload.expected_control_key
    || payload.expectedControlKey
    || payload.control_key
    || payload.controlKey
    || payload.expected
  );
  const expectedLabel = String(
    payload.expected_label
    || payload.expectedLabel
    || (expectedControlKey ? formatControlLabel(expectedControlKey) : '')
  ).trim();

  return {
    expectedControlKey,
    expectedLabel,
  };
}

function formatInputEvidence(input) {
  if (!input) return '?';
  const raw = input.raw_input || {};
  const js = raw.joystick_index != null ? ` JS${raw.joystick_index}` : '';
  if (raw.button != null) return `BTN ${raw.button}${js}`;
  if (raw.dpad) return `DPAD ${String(raw.dpad).toUpperCase()}${js}`;
  if (raw.axis != null) {
    const direction = raw.axis_direction ? ` ${raw.axis_direction}` : '';
    return `AXIS ${raw.axis}${direction}${js}`;
  }
  if (raw.trigger != null) return `TRIGGER ${raw.trigger}${js}`;
  if (input.keycode) return input.keycode;
  if (input.pin != null) return `GPIO ${input.pin}`;
  return '?';
}

function eventTimestampToMs(timestamp) {
  const numeric = Number(timestamp);
  if (Number.isFinite(numeric)) {
    return numeric > 1000000000000 ? numeric : numeric * 1000;
  }
  const parsed = Date.parse(String(timestamp || ''));
  return Number.isFinite(parsed) ? parsed : null;
}

function eventIsOlderThanTeachTarget(timestamp, armedAtMs) {
  const eventMs = eventTimestampToMs(timestamp);
  if (!eventMs || !armedAtMs) return false;
  return eventMs + TEACH_STALE_EVENT_GRACE_MS < armedAtMs;
}

function formatCapturedInputMessage(input) {
  const evidence = formatInputEvidence(input);
  if (input?.source_matches_cabinet === false) {
    return 'Captured input from another controller, not the cabinet encoder.';
  }
  const expectedName = input?.expected_source?.logical_name || input?.expected_source?.name;
  if (expectedName) {
    return `Captured ${evidence} from ${expectedName}`;
  }
  return `Captured ${evidence}`;
}

function compactWindowsDescriptor(board) {
  const descriptor = board?.usb_descriptor || board?.raw_descriptor || null;
  if (!descriptor) return null;
  return {
    product_string: descriptor.product_string || descriptor.windows_descriptor || null,
    windows_descriptor: descriptor.windows_descriptor || descriptor.product_string || null,
    vid: descriptor.vid || board?.vid || null,
    pid: descriptor.pid || board?.pid || null,
    vid_pid: descriptor.vid_pid || null,
    label: descriptor.label || null,
  };
}

function buildExpectedLearnSource(board) {
  const boardReadyForLearn = board?.detected !== false
    || board?.status === 'connected'
    || board?.ready_for_input_learn === true;
  // Live Brook boards can arrive as status=connected without detected=true;
  // keep their expected-source guard so keyboard noise cannot steal captures.
  if (!board || !boardReadyForLearn) return null;
  const descriptor = compactWindowsDescriptor(board);
  const interfaces = Array.isArray(board.xinput_interfaces) ? board.xinput_interfaces : [];
  const selectedAuthority = board.selected_authority
    || (Array.isArray(board.board_candidates) ? board.board_candidates[0] : null);
  const expectedJoystickIndices = interfaces
    .map((entry) => String(entry).match(/IG_(\d{2})/i))
    .filter(Boolean)
    .map((match) => Number(match[1]));

  return {
    board_type: board.board_type || null,
    logical_name: board.name || board.board_name || null,
    logical_vid: board.vid || null,
    logical_pid: board.pid || null,
    interfaces,
    descriptor,
    detection_source: board.detection_source || board.source || null,
    expected_joystick_indices: expectedJoystickIndices,
    players: board.players || null,
    registry_id: board.registry_id || selectedAuthority?.registry_id || null,
    family: selectedAuthority?.family || null,
    model: selectedAuthority?.model || null,
    board_class: board.board_class || selectedAuthority?.board_class || null,
    authority_status: board.authority_status || selectedAuthority?.authority_status || null,
    cabinet_authoritative: board.cabinet_authoritative || selectedAuthority?.cabinet_authoritative || null,
    arcade_stick_authoritative: board.arcade_stick_authoritative || selectedAuthority?.arcade_stick_authoritative || null,
    requires_operator_declaration: board.requires_operator_declaration ?? selectedAuthority?.requires_operator_declaration ?? null,
    selected_authority: selectedAuthority,
  };
}

function buildLearnedMappingEntry(controlKey, input, existingEntry, boardEvidence) {
  const event = (input && typeof input === 'object') ? input : { pin: input, keycode: String(input ?? '') };
  const rawInput = event.raw_input || {
    type: event.input_mode || 'unknown',
    keycode: event.keycode || String(event.pin ?? ''),
  };
  const normalizedPin = Number(event.pin);
  const existingPin = Number(existingEntry?.pin);
  // Learn-mode captures on unmapped keys arrive as pin 0; keep the factory pin
  // in that case so saving a capture never erases known wiring data.
  const resolvedPin = Number.isFinite(normalizedPin) && normalizedPin > 0
    ? normalizedPin
    : (Number.isFinite(existingPin) ? existingPin : 0);
  const entry = {
    ...(existingEntry || {}),
    pin: resolvedPin,
    type: existingEntry?.type || inferControlType(controlKey),
    label: existingEntry?.label || formatControlLabel(controlKey),
    raw_input: rawInput,
    keycode: event.keycode || rawInput.keycode || null,
    input_mode: event.input_mode || rawInput.input_mode || 'unknown',
    device_id: event.device_id || rawInput.device_id || 1,
    device_identity: event.device_identity || null,
    expected_source: event.expected_source || buildExpectedLearnSource(boardEvidence),
    source_matches_cabinet: event.source_matches_cabinet ?? null,
    source_warning: event.source_warning || null,
    learned: true,
    timestamp: event.timestamp || new Date().toISOString(),
    control_key: controlKey,
  };

  ['button', 'axis', 'axis_direction', 'trigger', 'dpad', 'joystick_index'].forEach((field) => {
    if (rawInput[field] !== undefined) {
      entry[field] = rawInput[field];
    }
  });

  const windowsDescriptor = compactWindowsDescriptor(boardEvidence);
  if (windowsDescriptor) {
    entry.windows_descriptor = windowsDescriptor;
  }

  return entry;
}

// ── Sub-components ───────────────────────────────────────────────────────────

/** 8-way joystick graphic with ↑↓←→ mapping overlay */
function formatRawMonitorControl(control) {
  if (!control) return 'no movement';
  return control.code || control.keycode || control.type || 'movement seen';
}

function firstRawMonitorMovement(status) {
  const rows = Array.isArray(status?.truth_table) ? status.truth_table : [];
  for (const row of rows) {
    const controls = Array.isArray(row.active_controls) ? row.active_controls : [];
    if (controls.length) {
      return { row, control: controls[0] };
    }
  }
  return null;
}

function formatRawMonitorDevices(row) {
  const devices = Array.isArray(row?.connected_devices) ? row.connected_devices : [];
  if (!devices.length) return 'no devices';
  const first = devices[0] || {};
  const label = first.name || first.product || first.product_string || first.path || 'device';
  return devices.length === 1 ? label : `${devices.length} devices, first ${label}`;
}

const RawInputTruthTable = memo(({ status }) => {
  const rows = Array.isArray(status?.truth_table) ? status.truth_table : [];
  if (!rows.length) return null;
  const detected = status?.detected_backend || null;
  return (
    <section className={`chuck-raw-monitor chuck-raw-monitor--${status?.status || 'idle'}`} aria-label="Raw input monitor">
      <div className="chuck-raw-monitor__header">
        <div>
          <span>Raw input monitor</span>
          <strong>{status?.message || 'Watching backend input paths.'}</strong>
        </div>
        <em>{detected ? `Detected: ${detected.control_code || detected.backend}` : status?.status || 'idle'}</em>
      </div>
      <div className="chuck-raw-monitor__rows">
        {rows.map((row) => {
          const active = Array.isArray(row.active_controls) ? row.active_controls : [];
          const firstActive = active[0] || null;
          return (
            <div
              key={row.backend}
              className={`chuck-raw-monitor__row${row.changed && active.length ? ' moved' : ''}${row.available ? '' : ' unavailable'}`}
            >
              <span>{row.label || row.backend}</span>
              <strong>{row.available ? formatRawMonitorDevices(row) : 'unavailable'}</strong>
              <em>{formatRawMonitorControl(firstActive)}</em>
            </div>
          );
        })}
      </div>
    </section>
  );
});
RawInputTruthTable.displayName = 'RawInputTruthTable';

const CaptureReceiptPanel = memo(({ receipt }) => {
  if (!receipt) return null;
  return (
    <section
      className={`chuck-capture-receipt chuck-capture-receipt--${receipt.status || 'idle'}`}
      aria-live="polite"
    >
      <span>{receipt.title || 'Input receipt'}</span>
      <strong>{receipt.message || 'Waiting for cabinet input.'}</strong>
      {receipt.detail && <em>{receipt.detail}</em>}
    </section>
  );
});
CaptureReceiptPanel.displayName = 'CaptureReceiptPanel';

const DIRS = ['up', 'down', 'left', 'right'];
const DIR_PATHS = {
  up: 'M18,5 L25,17 H11 Z',
  down: 'M18,31 L25,19 H11 Z',
  left: 'M5,18 L17,11 V25 Z',
  right: 'M31,18 L19,11 V25 Z',
};

const JoystickGraphic = memo(({ onDirClick, mappingDir, confirmedDir, pressedDir, pulseDirs }) => (
  <div className="chuck-joystick-wrap">
    <div className="chuck-joystick">
      <div className="chuck-joystick-diag" />
      <div className="chuck-joystick-inner" />

      {/* Directional arrow overlay — clickable SVG zones */}
      <svg
        className="chuck-dir-overlay"
        viewBox="0 0 36 36"
        xmlns="http://www.w3.org/2000/svg"
        onClick={(e) => e.stopPropagation()}
      >
        {DIRS.map((dir) => (
          <path
            key={dir}
            d={DIR_PATHS[dir]}
            data-dir={dir}
            className={
              `chuck-dir-arrow`
              + (pressedDir === dir ? ' pressed' : '')
              + (mappingDir === dir ? ' waiting' : '')
              + (confirmedDir?.dir === dir ? ' confirmed' : '')
              + (pulseDirs?.[dir] ? ` fix-${pulseDirs[dir]}` : '')
            }
            onClick={(e) => { e.stopPropagation(); onDirClick?.(dir); }}
          />
        ))}
      </svg>

      {/* Confirmation badge for confirmed direction */}
      {confirmedDir && (
        <div className="chuck-mapped-badge dir">
          {confirmedDir.pin}
        </div>
      )}
    </div>
    <span className="chuck-joystick-label">8-WAY</span>
  </div>
));
JoystickGraphic.displayName = 'JoystickGraphic';


/** Single arcade button circle */
const ArcadeButton = memo(({ num, pinLabel, pressed, waiting, confirmed, pulse, onClick }) => (
  <div
    className="chuck-btn-circle"
    data-btn={String(num)}
    onClick={onClick}
    title={`Button ${num}${pinLabel ? ` — Pin ${pinLabel}` : ''}`}
  >
    <div className={`chuck-btn-circle-face${pressed ? ' pressed' : ''}${waiting ? ' waiting' : ''}${confirmed ? ' confirmed' : ''}${pulse ? ` fix-${pulse}` : ''}`}>
      {num}
    </div>
    {confirmed && (
      <div className="chuck-mapped-badge">{confirmed.pin}</div>
    )}
    <span className={`chuck-btn-pin ${pinLabel ? 'mapped' : ''}`}>
      {pinLabel || '—'}
    </span>
  </div>
));
ArcadeButton.displayName = 'ArcadeButton';


/** START / SELECT utility button */
const UtilButton = memo(({ label, pinLabel, pressed, waiting, confirmed, pulse, onClick }) => (
  <div
    className="chuck-util-btn"
    style={{ position: 'relative' }}
    onClick={onClick}
    role="button"
    tabIndex={0}
    onKeyDown={(e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        onClick?.(e);
      }
    }}
  >
    <div className={`chuck-util-btn-face chuck-btn-circle-face${pressed ? ' pressed' : ''}${waiting ? ' waiting' : ''}${confirmed ? ' confirmed' : ''}${pulse ? ` fix-${pulse}` : ''}`}>{label}</div>
    <span className="chuck-util-label">{pinLabel || '—'}</span>
    {confirmed && (
      <div className="chuck-mapped-badge">{confirmed.pin}</div>
    )}
  </div>
));
UtilButton.displayName = 'UtilButton';

/** One player card (joystick + button grid + utilities) */
const PlayerCard = memo(({
  player,
  mapping,
  pressedKeys,
  playerMode,
  activePlayer,
  focusOrigin,
  isReturning,
  onReturnEnd,
  onFocus,
  teachTarget,
  confirmedTarget,
  rejectedTargetId,
  onTargetSelect,
  onTargetCancel,
  fixPulse,
}) => {
  const { id, label, cls, layout } = player;
  const cardRef = useRef(null);
  const hasFixPulse = fixPulse && Object.keys(fixPulse).length > 0;

  // Determine focus state
  const isFocused = activePlayer === id;
  const isDimmed = activePlayer !== null && activePlayer !== id && !isReturning;
  const focusClass = isFocused
    ? ' focus-active'
    : isReturning
      ? ' focus-returning'
      : isDimmed
        ? ' focus-dimmed'
        : '';

  const getPin = useCallback((controlKey) => {
    const entry = mapping?.[`${id}.${controlKey}`]
      || (controlKey === 'select' ? mapping?.[`${id}.coin`] : null);
    return entry?.pin != null ? String(entry.pin) : null;
  }, [id, mapping]);

  const isPressed = useCallback((controlKey) => {
    return (pressedKeys?.has(`${id}.${controlKey}`)
      || (controlKey === 'select' && pressedKeys?.has(`${id}.coin`))) ?? false;
  }, [id, pressedKeys]);

  const activeTargetForCard = teachTarget?.playerId === id ? teachTarget : null;
  const confirmedTargetForCard = confirmedTarget?.target?.playerId === id ? confirmedTarget : null;
  const rejectedTargetForCard = rejectedTargetId && activeTargetForCard?.id === rejectedTargetId
    ? activeTargetForCard
    : null;

  const targetForControl = useCallback(
    (controlKey) => getChuckTeachTarget(`${id}.${controlKey}`),
    [id],
  );

  const isWaiting = useCallback(
    (controlKey) => activeTargetForCard?.controlKey === controlKey,
    [activeTargetForCard],
  );

  const confirmedForControl = useCallback((controlKey) => {
    if (confirmedTargetForCard?.target?.controlKey !== controlKey) return null;
    return { pin: confirmedTargetForCard.evidenceLabel || 'MAPPED' };
  }, [confirmedTargetForCard]);

  const mappedBadgeForControl = useCallback((controlKey) => {
    const transient = confirmedForControl(controlKey);
    if (transient) return transient;
    const mappingKey = controlKey === 'select' ? `${id}.coin` : `${id}.${controlKey}`;
    const entry = mapping?.[mappingKey];
    if (!entry?.learned && !entry?.keycode && !entry?.raw_input) return null;
    return {
      pin: formatInputEvidence(entry) || entry.keycode || entry.pin || 'MAPPED',
    };
  }, [confirmedForControl, id, mapping]);
  const durableConfirmedDir = useMemo(() => {
    const confirmedDir = DIRS.find((dir) => mappedBadgeForControl(dir));
    if (!confirmedDir) return null;
    return {
      dir: confirmedDir,
      pin: mappedBadgeForControl(confirmedDir)?.pin || 'MAPPED',
    };
  }, [mappedBadgeForControl]);

  const selectTarget = useCallback((target, e) => {
    e?.stopPropagation?.();
    if (!target) return;
    if (activeTargetForCard?.id === target.id) {
      onTargetCancel?.();
      return;
    }
    onTargetSelect?.(target);
    onFocus?.(id, cardRef.current?.getBoundingClientRect());
  }, [activeTargetForCard?.id, id, onFocus, onTargetCancel, onTargetSelect]);

  const handleDirClick = useCallback((dir) => {
    selectTarget(targetForControl(dir));
  }, [selectTarget, targetForControl]);

  const handleMapBtn = useCallback((num, e) => {
    selectTarget(targetForControl(`button${num}`), e);
  }, [selectTarget, targetForControl]);

  const handleMapUtility = useCallback((controlKey, e) => {
    selectTarget(targetForControl(controlKey), e);
  }, [selectTarget, targetForControl]);

  // CSS vars for FLIP entry + return-to-grid exit — apply to both active & returning
  const flipStyle = (isFocused || isReturning) && focusOrigin ? {
    '--flip-x': `${focusOrigin.dx}px`,
    '--flip-y': `${focusOrigin.dy}px`,
    '--flip-w': `${focusOrigin.w}px`,
  } : {};

  return (
    <div
      ref={cardRef}
      className={`chuck-player-card ${cls}${playerMode === '2p' ? ' mode-2p' : ''}${focusClass}${hasFixPulse ? ' fix-focus' : ''}`}
      style={flipStyle}
      onAnimationEnd={(e) => {
        if (e.animationName === 'return-to-grid') onReturnEnd?.();
      }}
      onClick={(e) => {
        if (activeTargetForCard && e.target === e.currentTarget) {
          onTargetCancel?.();
          return;
        }
        onFocus?.(isFocused ? null : id, isFocused ? null : cardRef.current?.getBoundingClientRect());
      }}
    >
      <div className="chuck-player-header">
        <span className="chuck-player-badge">{label}</span>
        <span className="chuck-player-status">GPIO BANK {cls.toUpperCase()}</span>
      </div>

      <div className="chuck-controller-layout">
        <JoystickGraphic
          onDirClick={handleDirClick}
          mappingDir={DIRS.includes(activeTargetForCard?.controlKey) ? activeTargetForCard.controlKey : null}
          confirmedDir={DIRS.includes(confirmedTargetForCard?.target?.controlKey)
            ? { dir: confirmedTargetForCard.target.controlKey, pin: confirmedTargetForCard.evidenceLabel || 'MAPPED' }
            : durableConfirmedDir}
          pressedDir={DIRS.find((dir) => isPressed(dir)) ?? null}
          pulseDirs={fixPulse || null}
        />

        <div className="chuck-button-area">
          {rejectedTargetForCard && (
            <div className="chuck-teach-rejected">
              Try {rejectedTargetForCard.label} again.
            </div>
          )}
          {/* Top row */}
          <div className="chuck-button-row">
            {layout.topRow.map((n) => (
          <ArcadeButton
                key={n}
                num={n}
                pinLabel={getPin(`button${n}`)}
                pressed={isPressed(`button${n}`)}
                waiting={isWaiting(`button${n}`)}
                confirmed={mappedBadgeForControl(`button${n}`)}
                pulse={fixPulse?.[`button${n}`] || null}
                onClick={(e) => handleMapBtn(n, e)}
              />
            ))}
          </div>
          {/* Bottom row */}
          <div className="chuck-button-row">
            {layout.bottomRow.map((n) => (
              <ArcadeButton
                key={n}
                num={n}
                pinLabel={getPin(`button${n}`)}
                pressed={isPressed(`button${n}`)}
                waiting={isWaiting(`button${n}`)}
                confirmed={mappedBadgeForControl(`button${n}`)}
                pulse={fixPulse?.[`button${n}`] || null}
                onClick={(e) => handleMapBtn(n, e)}
              />
            ))}
          </div>

          {/* START / SELECT */}
          <div className="chuck-utility-row">
            <UtilButton
              label="SEL"
              pinLabel={getPin('select')}
              pressed={isPressed('select')}
              waiting={isWaiting('select')}
              confirmed={mappedBadgeForControl('select')}
              pulse={fixPulse?.select || null}
              onClick={(e) => handleMapUtility('select', e)}
            />
            <UtilButton
              label="START"
              pinLabel={getPin('start')}
              pressed={isPressed('start')}
              waiting={isWaiting('start')}
              confirmed={mappedBadgeForControl('start')}
              pulse={fixPulse?.start || null}
              onClick={(e) => handleMapUtility('start', e)}
            />
          </div>
        </div>
      </div>
    </div>
  );
});
PlayerCard.displayName = 'PlayerCard';

const FIX_OVERLAY_PANEL_STYLE = {
  position: 'absolute',
  top: 64,
  right: 24,
  zIndex: 12,
  width: 'min(340px, calc(100% - 48px))',
  pointerEvents: 'none',
  border: '1px solid rgba(0, 255, 65, 0.45)',
  borderRadius: 8,
  padding: '10px 12px',
  background: 'rgba(4, 12, 9, 0.88)',
  boxShadow: '0 12px 30px rgba(0, 0, 0, 0.35), 0 0 20px rgba(0, 255, 65, 0.12)',
  color: '#e8fff0',
  backdropFilter: 'blur(4px)',
};

const FIX_OVERLAY_LABEL_STYLE = {
  display: 'block',
  marginBottom: 6,
  color: '#00ff41',
  fontSize: 11,
  fontWeight: 700,
  letterSpacing: '0.08em',
  textTransform: 'uppercase',
};

const FIX_OVERLAY_SUMMARY_STYLE = {
  margin: 0,
  fontSize: 13,
  fontWeight: 700,
  lineHeight: 1.35,
};

const FIX_OVERLAY_WHY_STYLE = {
  margin: '4px 0 0',
  color: 'rgba(232, 255, 240, 0.78)',
  fontSize: 12,
  lineHeight: 1.35,
};

const FIX_OVERLAY_CHIP_ROW_STYLE = {
  display: 'flex',
  flexWrap: 'wrap',
  gap: 6,
  marginTop: 10,
};

const FIX_OVERLAY_CABINET_STYLE = {
  display: 'flex',
  gap: 6,
  alignItems: 'center',
  marginTop: 10,
  padding: 8,
  border: '1px solid rgba(255, 255, 255, 0.12)',
  borderRadius: 6,
  background: 'rgba(255, 255, 255, 0.05)',
};

function flattenFixPulseEntries(fixPulseByPlayer) {
  return Object.entries(fixPulseByPlayer || {})
    .flatMap(([player, controls]) => Object.entries(controls || {})
      .map(([control, phase]) => ({ player, control, phase })));
}

const ChuckLayoutExampleOverlay = memo(({ explain, fixPulseByPlayer }) => {
  const pulseEntries = flattenFixPulseEntries(fixPulseByPlayer);
  const shouldRender = Boolean(explain?.summary || explain?.why || pulseEntries.length);
  if (!shouldRender) return null;

  return (
    <aside
      aria-label="Chuck proposed fix overlay"
      style={FIX_OVERLAY_PANEL_STYLE}
    >
      <span style={FIX_OVERLAY_LABEL_STYLE}>Proposed fix map</span>
      {explain?.summary && (
        <p style={FIX_OVERLAY_SUMMARY_STYLE}>{explain.summary}</p>
      )}
      {explain?.why && (
        <p style={FIX_OVERLAY_WHY_STYLE}>{explain.why}</p>
      )}
      <div style={FIX_OVERLAY_CABINET_STYLE} aria-hidden="true">
        {(pulseEntries.length ? pulseEntries : [{ phase: 'to', player: 'p1', control: 'button1' }])
          .slice(0, 8)
          .map((entry, index) => {
            const buttonFill = entry.phase === 'from'
              ? 'radial-gradient(circle at 36% 30%, #fbbf24, #78350f)'
              : 'radial-gradient(circle at 36% 30%, #00f050, #005a1e)';
            return (
              <span
                className={`chuck-btn-circle-face fix-${entry.phase}`}
                key={`${entry.player}-${entry.control}-${entry.phase}-${index}`}
                style={{
                  width: 20,
                  height: 20,
                  minWidth: 20,
                  borderWidth: 2,
                  background: buttonFill,
                  fontSize: 0,
                }}
              />
            );
          })}
      </div>
      {pulseEntries.length > 0 && (
        <div style={FIX_OVERLAY_CHIP_ROW_STYLE}>
          {pulseEntries.slice(0, 6).map((entry) => {
            const color = entry.phase === 'from' ? '#f59e0b' : '#00ff41';
            const playerLabel = entry.player.toUpperCase();
            const controlLabel = entry.control === 'select'
              ? 'SEL'
              : formatControlLabel(`${entry.player}.${entry.control}`).replace(`${playerLabel} `, '');
            return (
              <span
                key={`${entry.player}-${entry.control}-${entry.phase}`}
                style={{
                  border: `1px solid ${color}99`,
                  borderRadius: 999,
                  padding: '3px 7px',
                  color,
                  background: `${color}1f`,
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 5,
                  fontSize: 11,
                  fontWeight: 700,
                }}
              >
                <span
                  className={`chuck-btn-circle-face fix-${entry.phase}`}
                  aria-hidden="true"
                  style={{
                    width: 10,
                    height: 10,
                    minWidth: 10,
                    borderWidth: 1,
                    background: entry.phase === 'from'
                      ? 'radial-gradient(circle at 36% 30%, #fbbf24, #78350f)'
                      : 'radial-gradient(circle at 36% 30%, #00f050, #005a1e)',
                    fontSize: 0,
                  }}
                />
                {playerLabel} {controlLabel}
              </span>
            );
          })}
        </div>
      )}
    </aside>
  );
});
ChuckLayoutExampleOverlay.displayName = 'ChuckLayoutExampleOverlay';

// ── Main Panel Component ─────────────────────────────────────────────────────
export default function ControllerChuckPanel() {
  const { currentUser, profile: activeProfile } = useProfileContext();
  const deviceId = resolveChuckDeviceId();
  const handoffProcessedRef = useRef(null);

  // ── State ──────────────────────────────────────────────────────────────────
  const [mapping, setMapping] = useState({});
  const [pendingMappings, setPendingMappings] = useState({});
  const [hasPending, setHasPending] = useState(false);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [setupWorkflow, dispatchSetupWorkflow] = useReducer(
    chuckSetupWorkflowReducer,
    undefined,
    createInitialChuckSetupWorkflowState,
  );
  const [confirmedTeachTarget, setConfirmedTeachTarget] = useState(null);
  // WHY(CHUCK-FIXCARD-01): while Chuck's proposal card is open in the
  // sidebar, the referenced controls pulse on the player grid so the
  // operator can SEE which player and buttons the change touches.
  const [proposedFixExplain, setProposedFixExplain] = useState(null);
  const [proposedFixChanges, setProposedFixChanges] = useState(null);
  const handleProposedFixFocus = useCallback((explainPayload) => {
    const explain = normalizeExplain(explainPayload);
    setProposedFixExplain(explain);
    setProposedFixChanges(explain?.changes?.length ? explain.changes : null);
  }, []);
  const fixPulseByPlayer = useMemo(
    () => buildFixPulseMap(proposedFixChanges || []),
    [proposedFixChanges],
  );
  const proposedFixOverlayVisible = useMemo(
    () => Boolean(
      proposedFixExplain
      || Object.values(fixPulseByPlayer).some((controls) => Object.keys(controls || {}).length > 0),
    ),
    [fixPulseByPlayer, proposedFixExplain],
  );
  const [rejectedTeachTargetId, setRejectedTeachTargetId] = useState(null);
  const [teachListenerNotice, setTeachListenerNotice] = useState('');
  const [teachPromptedTargetId, setTeachPromptedTargetId] = useState(null);
  const [lastCaptureReceipt, setLastCaptureReceipt] = useState(null);
  const lastTeachInputTimestampRef = useRef(null);
  const teachTargetArmedAtRef = useRef(0);
  const lastStaleTeachEventRef = useRef(null);
  const clearConfirmedTeachTargetRef = useRef(null);
  const activeTeachTarget = setupWorkflow.activeTarget;

  // Board / device scan
  const [board, setBoard] = useState(null);
  const [scanLoading, setScanLoading] = useState(false);
  const [deviceScan, setDeviceScan] = useState({ status: 'idle', controllers: [], hints: [], errors: [] });
  const [mappingMeta, setMappingMeta] = useState({
    status: 'unknown',
    message: '',
    filePath: 'config/mappings/controls.json',
    factoryDefaultsAvailable: false,
    seedSource: null,
  });

  // Input detection
  const [detectionMode, setDetectionMode] = useState(false);
  const [pressedKeys, setPressedKeys] = useState(new Set());
  const [chuckDiagnosticModeActive, setChuckDiagnosticModeActive] = useState(false);
  const [diagnosticInputTest, setDiagnosticInputTest] = useState(() => ({ ...DIAG_INPUT_TEST_IDLE }));
  const [inputProof, setInputProof] = useState(() => ({ ...INPUT_PROOF_IDLE }));
  const [rawMonitorStatus, setRawMonitorStatus] = useState(null);
  const [inputProofLoading, setInputProofLoading] = useState(false);
  const [inputProofAccepting, setInputProofAccepting] = useState(false);
  const diagnosticSpeakCooldownRef = useRef(0);
  const expectedLearnSource = useMemo(() => buildExpectedLearnSource(board), [board]);
  const acceptedInputProof = inputProof?.accepted_proof?.status === 'accepted'
    ? inputProof.accepted_proof
    : (inputProof?.status === 'accepted' ? inputProof?.accepted_proof : null);
  const inputProofAccepted = Boolean(acceptedInputProof);
  const expectedLearnSourceWithProof = useMemo(() => {
    if (!expectedLearnSource) return expectedLearnSource;
    if (!acceptedInputProof) return expectedLearnSource;
    return {
      ...expectedLearnSource,
      accepted_input_proof: acceptedInputProof,
    };
  }, [acceptedInputProof, expectedLearnSource]);
  const diagnosticInputListening = diagnosticInputTest.status === 'listening';
  const teachListenerEnabled = inputProofAccepted && TEACH_LISTENER_STATES.has(setupWorkflow.state);
  const diagnosticInputDetectionEnabled = teachListenerEnabled || detectionMode || diagnosticInputListening;
  const {
    latestInput,
    isActive: detectionActive,
    error: detectionError,
  } = useInputDetection(diagnosticInputDetectionEnabled, expectedLearnSourceWithProof);

  useEffect(() => {
    if (expectedLearnSource) {
      dispatchSetupWorkflow({ type: 'BOARD_DETECTED' });
    }
  }, [expectedLearnSource]);

  useEffect(() => {
    if (inputProofAccepted) {
      dispatchSetupWorkflow({ type: 'INPUT_PROVEN' });
      return;
    }
    if (inputProof?.status === 'not_readable') {
      dispatchSetupWorkflow({
        type: 'INPUT_NOT_READABLE',
        message: inputProof?.message || 'Board detected, but input is not readable yet.',
      });
    }
  }, [inputProof?.message, inputProof?.status, inputProofAccepted]);

  // Player mode: '2p' or '4p'
  const [playerMode, setPlayerMode] = useState('4p');

  // Chat drawer
  const [chatOpen, setChatOpen] = useState(false);
  const [initialChatMessages, setInitialChatMessages] = useState([]);
  const [handoffReady, setHandoffReady] = useState(false);
  const chuckSendRef = useRef(null);
  // F-10: live turn mode lifted from the chat sidebar so panel-owned writes can
  // send the real x-turn-mode header (the backend voice-write guard only rejects
  // when it sees 'voice'). Defaults to 'chat'; updated via the sidebar's
  // onModeChange callback.
  const [turnMode, setTurnMode] = useState('chat');
  // Diagnostics panel — collapsed by default so the controller stage is the hero


  // Focus mode: which player card is active for mapping (null = all equal)
  const [activePlayer, setActivePlayer] = useState(null);
  const [returningPlayer, setReturningPlayer] = useState(null); // plays exit animation
  // FLIP origin: where the focused card came from (for direction-aware animation)
  const [focusOrigin, setFocusOrigin] = useState(null);
  const mainRef = useRef(null);

  // FLIP focus handler — computes delta from card pos to panel center
  const handleFocus = useCallback((playerId, rect) => {
    if (!playerId || !rect) {
      // Dismiss: hand off to return animation — keep focusOrigin until animation ends
      setReturningPlayer(prev => prev ?? activePlayer);
      setActivePlayer(null);
      return;
    }
    if (playerId === activePlayer) {
      return;
    }
    // Cancel any in-flight return animation
    setReturningPlayer(null);
    setFocusOrigin(null);

    const mainEl = mainRef.current;
    if (mainEl) {
      const mainRect = mainEl.getBoundingClientRect();
      setFocusOrigin({
        dx: (rect.left + rect.width / 2) - (mainRect.left + mainRect.width / 2),
        dy: (rect.top + rect.height / 2) - (mainRect.top + mainRect.height / 2),
        w: rect.width,
      });
    }
    setActivePlayer(playerId);
  }, [activePlayer]);

  // Called by PlayerCard when its return-to-grid animation ends
  const handleReturnEnd = useCallback(() => {
    setReturningPlayer(null);
    setFocusOrigin(null);
  }, []);

  useEffect(() => {
    let cancelled = false;
    const url = new URL(window.location.href);
    const handoffContext = (url.searchParams.get('context') || '').trim();
    const noHandoff = url.searchParams.has('nohandoff');
    let navigationHandoff = null;

    try {
      navigationHandoff = JSON.parse(url.searchParams.get('handoff') || 'null');
    } catch {
      navigationHandoff = null;
    }

    if (noHandoff) {
      setHandoffReady(true);
      return undefined;
    }
    const navigationExpected = Boolean(handoffContext || navigationHandoff?.summary || navigationHandoff?.topic);

    const visibleHandoffMessage = (record, sourceWarning = '') => {
      const structured = record?.handoff || navigationHandoff || {};
      const activeSubject = record?.active_subject || structured?.active_subject || null;
      const summary = String(record?.summary || structured?.summary || handoffContext).trim();
      const context = {
        topic: record?.topic || structured?.topic || handoffContext || undefined,
        title: structured?.title || activeSubject?.title || undefined,
        platform: structured?.platform || activeSubject?.platform || undefined,
        visual_intent: structured?.visual_intent || activeSubject?.visual_intent || undefined,
        active_subject: activeSubject || undefined,
      };
      const visibleContext = Object.fromEntries(
        Object.entries(context).filter(([, value]) => value !== undefined && value !== null && value !== '')
      );
      return [
        'DEWEY HANDOFF',
        `Summary: ${summary}`,
        `Context: ${JSON.stringify(visibleContext)}`,
        sourceWarning,
        'Chuck received this handoff and is ready to continue the controller work.',
      ].filter(Boolean).join('\n');
    };

    const loadHandoff = async () => {
      let persistedHandoff = null;
      let sourceWarning = '';
      try {
        const response = await fetch('/api/local/dewey/handoff/controller_chuck', {
          headers: chuckHeaders('state'),
          cache: 'no-store',
        });
        if (!response.ok) {
          throw new Error(`Dewey handoff load failed (${response.status}).`);
        }
        const payload = await response.json();
        persistedHandoff = payload?.handoff || null;
        if (persistedHandoff && !persistedHandoff?.summary) {
          throw new Error('Dewey handoff record did not contain a summary.');
        }
      } catch (error) {
        console.error('[ControllerChuck] Dewey handoff load failed:', error);
        sourceWarning = `Status: ${error?.message || 'Server handoff unavailable; using navigation context.'}`;
      }

      if (cancelled) return;

      const fallbackRecord = navigationHandoff || (handoffContext
        ? { summary: handoffContext, topic: handoffContext }
        : null);
      const handoffRecord = persistedHandoff || fallbackRecord;
      const timestamp = new Date().toISOString();
      const handoffKey = handoffRecord
        ? `${handoffRecord?.timestamp || ''}:${handoffRecord?.summary || ''}`
        : null;
      if (handoffRecord && handoffProcessedRef.current !== handoffKey) {
        setInitialChatMessages([{
          id: `chuck-dewey-handoff-${handoffRecord?.timestamp || 'latest'}`,
          role: 'system',
          content: visibleHandoffMessage(handoffRecord, sourceWarning),
          timestamp,
        }]);
        handoffProcessedRef.current = handoffKey;
        setChatOpen(true);
      } else if (navigationExpected && !handoffRecord) {
        setInitialChatMessages([{
          id: 'chuck-dewey-handoff-error',
          role: 'system',
          content: `DEWEY HANDOFF ERROR\n${sourceWarning || 'No handoff summary or context was available.'}`,
          timestamp,
        }]);
        setChatOpen(true);
      }
      setHandoffReady(true);

      url.searchParams.delete('context');
      url.searchParams.delete('handoff');
      const nextSearch = url.searchParams.toString();
      window.history.replaceState({}, '', `${url.pathname}${nextSearch ? `?${nextSearch}` : ''}${url.hash}`);
    };

    loadHandoff();
    return () => {
      cancelled = true;
    };
  }, []);

  // Logo image — auto-loads from /gg-logo.png, falls back to text badge
  const [logoLoaded, setLogoLoaded] = useState(true);
  const logoPath = '/gg-logo.png';

  // Pending changes flash
  const [flashMsg, setFlashMsg] = useState(null);
  const [hardwareState, setHardwareState] = useState(null);
  const [cabinetSnapshot, setCabinetSnapshot] = useState(null);
  const [hardwareReconnecting, setHardwareReconnecting] = useState(false);
  const [hardwareError, setHardwareError] = useState(null);
  const [previewState, setPreviewState] = useState(null);
  const [baselineState, setBaselineState] = useState(null);
  const [cascadeState, setCascadeState] = useState(null);
  const [cascadeSubmitting, setCascadeSubmitting] = useState(false);
  const [configureAllPreview, setConfigureAllPreview] = useState(null);
  const [configureAllResult, setConfigureAllResult] = useState(null);
  const [configureAllLoading, setConfigureAllLoading] = useState(false);
  const [configureAllApplying, setConfigureAllApplying] = useState(false);
  const [overridePreview, setOverridePreview] = useState(null);
  const [overrideDeletePreview, setOverrideDeletePreview] = useState(null);
  const [statusRefreshKey, setStatusRefreshKey] = useState(0);
  // Prioritized always-visible Full Arcade + Assistant Override section (tweak)
  const [fullArcadeRemapInput, setFullArcadeRemapInput] = useState('');
  const bumpStatusRefresh = useCallback(() => setStatusRefreshKey((n) => n + 1), []);
  const statusHeaders = useMemo(() => chuckHeaders('state'), []);
  const activeUserProfileId = useMemo(
    () => String(activeProfile?.userId || 'guest').trim().toLowerCase() || 'guest',
    [activeProfile?.userId],
  );
  const activeUserDisplayName = activeProfile?.displayName || currentUser || 'Guest';

  // ── Config preview lanes ─────────────────────────────────────────────────
  const [configPreviews, setConfigPreviews] = useState({});
  const [configPreviewLoading, setConfigPreviewLoading] = useState({});
  const [configPreviewOpen, setConfigPreviewOpen] = useState(false);
  // WHY(CHUCK-UI-REORG): FACTORY moved off the toolbar into the left-rail
  // Maintenance section behind a typed confirmation. A one-click factory
  // reset on the main toolbar wiped the live board identity on 2026-07-01;
  // destructive actions must cost a deliberate phrase.
  const [factoryConfirmText, setFactoryConfirmText] = useState('');

  const handleRefreshConfigPreview = useCallback(async (emulatorId) => {
    setConfigPreviewLoading((prev) => ({ ...prev, [emulatorId]: true }));
    try {
      const res = await fetch(
        `${CHUCK_API}/controller-config-preview/${emulatorId}`,
        { headers: chuckHeaders('state') },
      );
      if (!res.ok) throw new Error(`Preview failed (${res.status})`);
      const data = await res.json();
      setConfigPreviews((prev) => ({ ...prev, [emulatorId]: data }));
    } catch (err) {
      console.error(`[Chuck] config preview error (${emulatorId}):`, err);
      setConfigPreviews((prev) => ({
        ...prev,
        [emulatorId]: { emulator: emulatorId, status: 'error', entries: [], reason: err.message },
      }));
    } finally {
      setConfigPreviewLoading((prev) => ({ ...prev, [emulatorId]: false }));
    }
  }, []);

  const handleRefreshAllConfigPreviews = useCallback(() => {
    CHUCK_PREVIEW_EMULATORS.forEach((id) => handleRefreshConfigPreview(id));
  }, [handleRefreshConfigPreview]);

  // -- Config apply/restore handlers ------------------------------------------
  const [configApplyLoading, setConfigApplyLoading] = useState({});
  const [configRestoreLoading, setConfigRestoreLoading] = useState({});
  const [lastApplyResult, setLastApplyResult] = useState({});

  // F-10: mode-aware header builder for panel-owned writes. Reuses the module
  // chuckHeaders factory but threads the live turn mode so reject_voice_write can
  // actually evaluate voice turns on these routes instead of always seeing 'chat'.
  const getChuckHeaders = useCallback(
    (scope = 'state', json = false) => chuckHeaders(scope, json, turnMode),
    [turnMode],
  );

  const handleApplyConfigPatch = useCallback(async (emulatorId, patch) => {
    setConfigApplyLoading((prev) => ({ ...prev, [emulatorId]: true }));
    try {
      const res = await fetch(
        `${CHUCK_API}/controller-config-apply/${emulatorId}`,
        {
          method: 'POST',
          headers: { ...getChuckHeaders('config'), 'Content-Type': 'application/json' },
          body: JSON.stringify({ patch }),
        },
      );
      if (!res.ok) throw new Error(`Apply failed (${res.status})`);
      const data = await res.json();
      setLastApplyResult((prev) => ({ ...prev, [emulatorId]: data }));
      if (data.status === 'applied') {
        handleRefreshConfigPreview(emulatorId);
      }
    } catch (err) {
      console.error(`[Chuck] config apply error (${emulatorId}):`, err);
      setLastApplyResult((prev) => ({
        ...prev,
        [emulatorId]: { status: 'error', reason: err.message },
      }));
    } finally {
      setConfigApplyLoading((prev) => ({ ...prev, [emulatorId]: false }));
    }
  }, [handleRefreshConfigPreview, getChuckHeaders]);

  const handleRestoreConfig = useCallback(async (emulatorId) => {
    setConfigRestoreLoading((prev) => ({ ...prev, [emulatorId]: true }));
    try {
      const res = await fetch(
        `${CHUCK_API}/controller-config-restore/${emulatorId}`,
        {
          method: 'POST',
          headers: getChuckHeaders('config'),
        },
      );
      if (!res.ok) throw new Error(`Restore failed (${res.status})`);
      const data = await res.json();
      setLastApplyResult((prev) => ({ ...prev, [emulatorId]: data }));
      if (data.status === 'restored') {
        handleRefreshConfigPreview(emulatorId);
      }
    } catch (err) {
      console.error(`[Chuck] config restore error (${emulatorId}):`, err);
      setLastApplyResult((prev) => ({
        ...prev,
        [emulatorId]: { status: 'error', reason: err.message },
      }));
    } finally {
      setConfigRestoreLoading((prev) => ({ ...prev, [emulatorId]: false }));
    }
  }, [handleRefreshConfigPreview, getChuckHeaders]);


  // Scroll to top on mount — prevents stale scroll offset from previous panel
  // causing the 4P layout to appear clipped without a full page refresh
  useEffect(() => {
    window.scrollTo(0, 0);
    document.documentElement.style.overflow = 'hidden';
    return () => { document.documentElement.style.overflow = ''; };
  }, []);

  // ── Load mapping ────────────────────────────────────────────────────────────
  const loadMapping = useCallback(async ({ showFlash = true } = {}) => {
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/mapping`, {
        headers: chuckHeaders('state'),
      });
      if (!res.ok) {
        throw new Error(`Mapping load failed (${res.status})`);
      }
      const data = await res.json();
      const mappingStatus = data?.status || 'success';
      const factoryDefaultsAvailable = Boolean(data?.factory_defaults_available);
      setMappingMeta({
        status: mappingStatus,
        message: data?.message || '',
        filePath: data?.file_path || 'config/mappings/controls.json',
        factoryDefaultsAvailable,
        seedSource: data?.seed_source || null,
      });
      setMapping(data?.mapping?.mappings || data?.mappings || {});
      setPendingMappings({});
      setHasPending(false);
      setPreviewState(null);
      // TRUTH-LANE: Do NOT seed board state from saved mapping data.
      // saved-mapping board identity (data?.mapping?.board || data?.board) tells us
      // what controls.json is configured as — not what is live on the wire.
      // Board state is owned exclusively by scanDevices() via the canonical
      // hardware lane. loadMapping is mapping-dictionary state only.
      if (showFlash) {
        setFlashMsg({
          msg: mappingStatus === 'missing'
            ? (
              factoryDefaultsAvailable
                ? 'No saved mapping yet. Chuck will start from factory defaults until you save controls.json.'
                : (data?.message || 'No saved mapping yet.')
            )
            : 'Mappings loaded.',
          type: mappingStatus === 'missing' ? 'info' : 'success',
        });
        setTimeout(() => setFlashMsg(null), 3000);
      }
    } catch (err) {
      console.error('[Chuck] mapping load error:', err);
      setMappingMeta((prev) => ({
        ...prev,
        status: 'error',
        message: extractErrorMessage(err, 'Could not load mappings.'),
      }));
      setFlashMsg({ msg: 'Could not load mappings.', type: 'error' });
      setTimeout(() => setFlashMsg(null), 3000);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadMapping();
  }, [loadMapping]);

  const refreshControllerState = useCallback(async () => {
    const [baselineResult, cascadeResult, statusResult] = await Promise.allSettled([
      fetchBaseline(),
      fetchCascadeStatus(),
      fetch(`${API_BASE}/status`, { headers: chuckHeaders('state'), cache: 'no-store' }).then(async (response) => {
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(extractErrorMessage(payload, `Controller status failed (${response.status})`));
        return payload;
      }),
    ]);

    if (baselineResult.status === 'fulfilled') {
      setBaselineState(baselineResult.value);
    }
    if (cascadeResult.status === 'fulfilled') {
      setCascadeState(cascadeResult.value);
    }
    if (statusResult.status === 'fulfilled') {
      const snapshot = statusResult.value?.cabinet_snapshot || null;
      setCabinetSnapshot(snapshot);
      const canonicalMode = snapshot?.topology?.player_mode;
      if (canonicalMode === '2p' || canonicalMode === '4p') {
        setPlayerMode(canonicalMode);
      }
    }
    bumpStatusRefresh();
  }, [bumpStatusRefresh]);

  useEffect(() => {
    refreshControllerState();
  }, [refreshControllerState]);

  const speakDiagnostic = useCallback((message, { force = false } = {}) => {
    const text = String(message || '').trim();
    if (!text) return;
    const now = Date.now();
    if (!force && now - diagnosticSpeakCooldownRef.current < DIAG_SPEAK_COOLDOWN_MS) {
      return;
    }
    diagnosticSpeakCooldownRef.current = now;
    try {
      stopTTS();
      speakTTS(text, { voice_profile: 'chuck' }).catch((err) => {
        console.warn('[Chuck] diagnostic TTS failed:', err);
      });
    } catch (err) {
      console.warn('[Chuck] diagnostic TTS failed:', err);
    }
  }, []);

  const resetDiagnosticInputTest = useCallback(() => {
    setDiagnosticInputTest({ ...DIAG_INPUT_TEST_IDLE });
  }, []);

  const cancelDiagnosticInputTest = useCallback(() => {
    const message = 'Input test cancelled.';
    setDiagnosticInputTest({
      ...DIAG_INPUT_TEST_IDLE,
      status: 'complete',
      message,
    });
    return {
      role: 'system',
      message,
      suppressAssistantSpeech: true,
    };
  }, []);

  const startDiagnosticInputTest = useCallback((payload = {}, startedBy = 'ui') => {
    const { expectedControlKey, expectedLabel } = normalizeDiagnosticPayload(payload);
    const message = expectedLabel
      ? `Listening. Press ${expectedLabel} now.`
      : 'Listening. Press any cabinet control now.';
    setChuckDiagnosticModeActive(true);
    setDiagnosticInputTest({
      ...DIAG_INPUT_TEST_IDLE,
      status: 'listening',
      expectedControlKey,
      expectedLabel,
      message,
      startedAt: new Date().toISOString(),
      startedBy,
    });
    speakDiagnostic(message, { force: true });
    return {
      role: 'system',
      message,
      suppressAssistantSpeech: true,
    };
  }, [speakDiagnostic]);

  // ── Scan connected encoder board ────────────────────────────────────────────
  const scanDevices = useCallback(async () => {
    setScanLoading(true);
    try {
      // Force a backend hot-plug refresh BEFORE re-fetching board status so a
      // physically reconnected board can actually appear in Chuck's canonical
      // board lane. Failure here must not block the rest of the scan — the
      // refresh route is best-effort and older backends may not expose it.
      try {
        await refreshControllerDevices();
      } catch (refreshErr) {
        console.warn('[Chuck] controller refresh failed (continuing):', refreshErr);
      }
      const [boardRes, deviceRes] = await Promise.all([
        fetch(`${HARDWARE_API}/arcade/boards`, {
          headers: chuckHeaders('state'),
        }),
        fetch(`${API_BASE}/devices`, {
          headers: chuckHeaders('state'),
        }),
      ]);
      const boardData = await boardRes.json().catch(() => ({}));
      const deviceData = await deviceRes.json().catch(() => ({}));
      setDeviceScan(
        deviceRes.ok
          ? normalizeDeviceScanPayload(deviceData)
          : {
            status: 'error',
            controllers: [],
            hints: [],
            errors: [{ message: extractErrorMessage(deviceData, `Device scan failed (${deviceRes.status})`) }],
          }
      );
      const boards = Array.isArray(boardData?.boards) ? boardData.boards : [];
      if (!boardRes.ok) {
        throw new Error(extractErrorMessage(boardData, `Board scan failed (${boardRes.status})`));
      }
      if (boards.length > 0) {
        const boardNames = boards.map((entry) => entry.name || entry.board_name || 'Unknown Board');
        const primaryBoard = boards[0] || {};
        setBoard({
          ...primaryBoard,
          name: boardNames.join(', '),
          vid: boards.length === 1 ? (primaryBoard.vid || '—') : `${boards.length} boards`,
          pid: boards.length === 1 ? (primaryBoard.pid || '—') : 'detected',
          detected: true,
          status: normalizeBoardStatus(primaryBoard),
        });
        setHardwareError(null);
      } else {
        setBoard({
          name: 'No encoder boards detected.',
          vid: '—',
          pid: '—',
          detected: false,
          status: 'offline',
        });
      }
    } catch (err) {
      console.error('[Chuck] device scan error:', err);
      setBoard({
        name: 'No encoder boards detected.',
        vid: '—',
        pid: '—',
        detected: false,
        status: 'offline',
      });
      setHardwareError(extractErrorMessage(err, 'Board scan failed.'));
    } finally {
      setScanLoading(false);
      bumpStatusRefresh();
    }
  }, [bumpStatusRefresh]);

  // Run scan on mount
  useEffect(() => { scanDevices(); }, [scanDevices]);

  // ── Input detection — highlight pressed button ─────────────────────────────
  useEffect(() => {
    if (!latestInput?.control_key) return;
    const key = latestInput.control_key;
    setPressedKeys((prev) => new Set([...prev, key]));
    const t = setTimeout(() => {
      setPressedKeys((prev) => {
        const next = new Set(prev);
        next.delete(key);
        return next;
      });
    }, 600);
    return () => clearTimeout(t);
  }, [latestInput]);

  useEffect(() => {
    if (diagnosticInputTest.status !== 'listening') return undefined;

    const missCount = diagnosticInputTest.missCount || 0;
    const delay = missCount === 0 ? DIAG_INPUT_FIRST_MISS_MS : DIAG_INPUT_SECOND_MISS_MS;
    const timer = window.setTimeout(() => {
      if (missCount === 0) {
        const message = 'I did not see that press. Try once more and hold it for a second.';
        setDiagnosticInputTest((prev) => (
          prev.status === 'listening'
            ? { ...prev, missCount: 1, message }
            : prev
        ));
        speakDiagnostic(message, { force: true });
        return;
      }

      const message = 'Still nothing. Check the button wiring, encoder input, or USB connection.';
      setDiagnosticInputTest((prev) => (
        prev.status === 'listening'
          ? { ...prev, status: 'missed', message }
          : prev
      ));
      speakDiagnostic(message, { force: true });
    }, delay);

    return () => window.clearTimeout(timer);
  }, [diagnosticInputTest.missCount, diagnosticInputTest.status, speakDiagnostic]);

  useEffect(() => {
    if (diagnosticInputTest.status !== 'listening' || !latestInput?.timestamp) return;

    const eventTimestamp = String(latestInput.timestamp);
    if (eventTimestamp === diagnosticInputTest.lastEventTimestamp) return;

    const expectedKey = diagnosticInputTest.expectedControlKey;
    const expectedLabel = diagnosticInputTest.expectedLabel || formatControlLabel(expectedKey);
    const detectedKey = normalizeControlKey(latestInput.control_key);
    const detectedLabel = formatControlLabel(detectedKey);
    let message;

    if (latestInput.source_matches_cabinet === false) {
      message = 'I saw input, but it came from another device.';
    } else if (expectedKey && detectedKey === expectedKey) {
      message = `I see it. ${expectedLabel} registered.`;
    } else if (expectedKey) {
      message = `I saw input, but it came through as ${detectedLabel}.`;
    } else {
      message = `I see it. ${detectedLabel} registered.`;
    }

    setDiagnosticInputTest((prev) => (
      prev.status === 'listening'
        ? {
          ...prev,
          status: 'detected',
          message,
          latestInput,
          lastEventTimestamp: eventTimestamp,
        }
        : prev
    ));
    speakDiagnostic(message, { force: true });
  }, [
    diagnosticInputTest.expectedControlKey,
    diagnosticInputTest.expectedLabel,
    diagnosticInputTest.lastEventTimestamp,
    diagnosticInputTest.status,
    latestInput,
    speakDiagnostic,
  ]);

  useEffect(() => {
    if (chuckDiagnosticModeActive || diagnosticInputTest.status === 'idle') return;
    resetDiagnosticInputTest();
  }, [chuckDiagnosticModeActive, diagnosticInputTest.status, resetDiagnosticInputTest]);

  useEffect(() => {
    const params = new URLSearchParams({
      device: deviceId,
      panel: 'controller-chuck',
      corr_id: `controller-chuck-${Date.now()}`,
    });
    const ws = new WebSocket(
      getGatewayWsUrl(`/api/local/hardware/ws/encoder-events?${params.toString()}`)
    );

    ws.onopen = () => {
      setHardwareReconnecting(false);
      setHardwareError(null);
    };

    ws.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data);
        if (payload.event === 'HARDWARE_STATE_UPDATE') {
          setHardwareState(payload.data);
          setHardwareReconnecting(false);
          setHardwareError(null);
          return;
        }
        if (payload.event === 'HARDWARE_HEARTBEAT') {
          setHardwareReconnecting(false);
          return;
        }
        if (payload.event === 'HARDWARE_ERROR') {
          console.warn('Chuck hardware error:', payload.message);
          setHardwareError(payload.message || 'Hardware feed reported an error.');
          setHardwareReconnecting(false);
          return;
        }
        if (payload.type === 'gateway_error') {
          setHardwareError(payload.message || 'Gateway could not proxy the hardware feed.');
          setHardwareReconnecting(true);
          return;
        }
        if (payload.type === 'gateway_notice' && payload.status === 'proxy_closed') {
          setHardwareReconnecting(true);
        }
      } catch (e) {
        console.error('Chuck WS parse error:', e);
      }
    };

    ws.onclose = () => setHardwareReconnecting(true);
    ws.onerror = () => {
      setHardwareReconnecting(true);
      setHardwareError('Live hardware feed dropped. Trying to reconnect.');
    };

    return () => {
      ws.close();
    };
  }, [deviceId]);

  // ── Flash message ───────────────────────────────────────────────────────────
  const flash = useCallback((msg, type = 'info') => {
    setFlashMsg({ msg, type });
    setTimeout(() => setFlashMsg(null), 3000);
  }, []);

  const loadInputProofStatus = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/input/proof/status`, {
        headers: chuckHeaders('state'),
        cache: 'no-store',
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(extractErrorMessage(data, `Input proof status failed (${res.status}).`));
      }
      setInputProof(data || { ...INPUT_PROOF_IDLE });
      if (data?.raw_monitor_status) {
        setRawMonitorStatus(data.raw_monitor_status);
      }
      return data;
    } catch (err) {
      const message = extractErrorMessage(err, 'Input proof status unavailable.');
      setInputProof({
        status: 'error',
        message,
        accepted_proof: null,
      });
      setRawMonitorStatus((prev) => prev || {
        status: 'error',
        message: 'Raw input monitor status unavailable because proof status failed.',
        truth_table: [],
      });
      return null;
    }
  }, []);

  useEffect(() => {
    loadInputProofStatus();
  }, [loadInputProofStatus, statusRefreshKey]);

  useEffect(() => {
    if (inputProof?.status !== 'listening') return undefined;
    let cancelled = false;
    const intervalId = window.setInterval(async () => {
      const data = await loadInputProofStatus();
      if (cancelled || !data) return;
      if (data.status === 'proof_detected') {
        const rawStatus = data.raw_monitor_status || null;
        const detected = rawStatus?.detected_backend || data.detected_backend || null;
        if (detected) {
          setLastCaptureReceipt({
            status: 'confirmed',
            title: 'Input received',
            message: `${detected.label || detected.backend || 'Input backend'} received ${detected.control_code || 'cabinet input'}.`,
            detail: 'Accept input proof to use this backend for learning controls.',
          });
        }
        const message = data.message || 'Input readable. Accept this source to use it for learning.';
        flash(message, 'success');
        speakDiagnostic(message, { force: true });
      }
      if (data.status === 'not_readable') {
        const message = data.message || 'Board detected, but input is not readable. Hold one cabinet control and try again.';
        setLastCaptureReceipt({
          status: 'rejected',
          title: 'No input received',
          message,
          detail: 'Hold one cabinet control while proof is listening.',
        });
        flash(message, 'error');
        speakDiagnostic(message, { force: true });
      }
    }, 300);
    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
    };
  }, [flash, inputProof?.status, loadInputProofStatus, speakDiagnostic]);

  const startInputProof = useCallback(async () => {
    setInputProofLoading(true);
    setDetectionMode(false);
    try {
      const res = await fetch(`${API_BASE}/input/proof/start`, {
        method: 'POST',
        headers: { ...getChuckHeaders('state', true) },
        body: JSON.stringify({
          persona: 'controller-chuck',
          expected_source: expectedLearnSource,
          timeout_ms: 20000,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(extractErrorMessage(data, `Input proof start failed (${res.status}).`));
      }
      setInputProof(data);
      setRawMonitorStatus(data?.raw_monitor_status || null);
      const message = data?.message || 'Press and hold any cabinet direction or button for two seconds.';
      setLastCaptureReceipt({
        status: 'waiting',
        title: 'Waiting for proof',
        message: 'Press and hold one cabinet direction or button.',
        detail: 'Chuck will show the backend and raw control when it is received.',
      });
      flash(message, 'info');
      speakDiagnostic(message, { force: true });
      return data;
    } catch (err) {
      const message = extractErrorMessage(err, 'Could not start controller input proof.');
      setInputProof((prev) => ({ ...prev, status: 'error', message }));
      setRawMonitorStatus((prev) => prev || {
        status: 'error',
        message: 'Raw input monitor could not start with proof.',
        truth_table: [],
      });
      flash(message, 'error');
      throw err;
    } finally {
      setInputProofLoading(false);
    }
  }, [expectedLearnSource, flash, getChuckHeaders, speakDiagnostic]);

  const acceptInputProof = useCallback(async () => {
    const sessionId = inputProof?.session_id || inputProof?.proof?.session_id || null;
    setInputProofAccepting(true);
    try {
      const res = await fetch(`${API_BASE}/input/proof/accept`, {
        method: 'POST',
        headers: { ...getChuckHeaders('config', true) },
        body: JSON.stringify({ session_id: sessionId }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(extractErrorMessage(data, `Input proof accept failed (${res.status}).`));
      }
      setInputProof(data);
      if (data?.raw_monitor_status) {
        setRawMonitorStatus(data.raw_monitor_status);
      }
      bumpStatusRefresh();
      setLastCaptureReceipt({
        status: 'confirmed',
        title: 'Input proof accepted',
        message: 'Chuck can now learn controls from the proven backend.',
        detail: data?.accepted_proof?.first_changed_control || inputProof?.detected_backend?.control_code || '',
      });
      flash('Input proof accepted. Chuck can learn controls from this board.', 'success');
      return data;
    } catch (err) {
      const message = extractErrorMessage(err, 'Could not accept controller input proof.');
      flash(message, 'error');
      throw err;
    } finally {
      setInputProofAccepting(false);
    }
  }, [bumpStatusRefresh, flash, getChuckHeaders, inputProof]);

  const setDetectionModeGuarded = useCallback((valueOrUpdater) => {
    setDetectionMode((current) => {
      const requested = typeof valueOrUpdater === 'function'
        ? valueOrUpdater(current)
        : valueOrUpdater;
      if (requested && !inputProofAccepted) {
        flash('Prove board input first so Chuck knows Windows can read the cabinet.', 'error');
        return false;
      }
      return requested;
    });
  }, [flash, inputProofAccepted]);

  const handleTeachTargetSelect = useCallback((target) => {
    if (!target) return;
    if (!inputProofAccepted) {
      const message = 'Prove board input first so Chuck knows Windows can read the cabinet.';
      flash(message, 'error');
      speakDiagnostic(message, { force: true });
      return;
    }
    if (clearConfirmedTeachTargetRef.current) {
      window.clearTimeout(clearConfirmedTeachTargetRef.current);
      clearConfirmedTeachTargetRef.current = null;
    }
    teachTargetArmedAtRef.current = 0;
    lastTeachInputTimestampRef.current = null;
    lastStaleTeachEventRef.current = null;
    setTeachPromptedTargetId(null);
    setTeachListenerNotice(`Arming the input listener for ${target.label}. Wait for Chuck to say press now.`);
    setConfirmedTeachTarget(null);
    setRejectedTeachTargetId(null);
    setLastCaptureReceipt({
      status: 'waiting',
      title: 'Arming listener',
      message: `Getting ready for ${target.label}.`,
      detail: 'Do not press yet. Chuck will say when the listener is armed.',
    });
    dispatchSetupWorkflow({ type: 'SELECT_TARGET', target });
    setDetectionModeGuarded(true);
    const message = `Arming input listener for ${target.label}.`;
    flash(message, 'info');
    speakDiagnostic(message, { force: true });
  }, [flash, inputProofAccepted, setDetectionModeGuarded, speakDiagnostic]);

  const handleTeachTargetCancel = useCallback(() => {
    setRejectedTeachTargetId(null);
    setTeachListenerNotice(inputProofAccepted ? 'Input listener is still armed. Click another control to teach it.' : '');
    teachTargetArmedAtRef.current = 0;
    setTeachPromptedTargetId(null);
    dispatchSetupWorkflow(inputProofAccepted ? { type: 'INPUT_PROVEN' } : { type: 'START_SETUP', boardDetected: Boolean(expectedLearnSource) });
  }, [expectedLearnSource, inputProofAccepted]);

  const handleStartControlSetup = useCallback(() => {
    const boardDetected = Boolean(expectedLearnSource);
    dispatchSetupWorkflow({ type: 'START_SETUP', boardDetected });
    if (!boardDetected) {
      const message = 'Scan or connect the cabinet board before setup.';
      flash(message, 'error');
      speakDiagnostic(message, { force: true });
      return;
    }
    if (!inputProofAccepted) {
      const message = 'Board detected. Prove input before teaching controls.';
      flash(message, 'info');
      speakDiagnostic(message, { force: true });
      return;
    }
    dispatchSetupWorkflow({ type: 'INPUT_PROVEN' });
    setDetectionMode(true);
    setTeachListenerNotice('Input listener is armed. Click a control on the panel to teach it.');
    const message = 'Input proven. Click a control on the panel to teach it.';
    flash(message, 'success');
    speakDiagnostic(message, { force: true });
  }, [expectedLearnSource, flash, inputProofAccepted, speakDiagnostic]);

  const handleChuckVoiceTranscript = useCallback((text) => {
    const transcript = String(text || '').trim();
    if (!transcript) return;
    setChatOpen(true);
    if (chuckSendRef.current) {
      chuckSendRef.current(transcript, { turnMode: 'voice' });
      return;
    }
    flash('Chuck chat is opening. Try the mic again once the drawer is ready.', 'error');
  }, [flash]);

  const {
    isRecording: chuckVoiceRecording,
    wsConnected: chuckVoiceWsConnected,
    warning: chuckVoiceWarning,
    toggleMic: toggleChuckMic,
  } = useGemSpeech({
    panelName: 'controller-chuck',
    autoStopEnabled: true,
    silenceDurationMs: 1200,
    minSpeechMs: 350,
    maxRecordingMs: 28000,
    // Greg's bench report 2026-07-03: the first words after clicking the mic on were
    // clipped while Windows opened the mic device. Keep the stream warm so
    // capture starts the instant the click-toggle turn begins.
    keepStreamWarm: true,
    onTranscript: handleChuckVoiceTranscript,
    onError: (message) => flash(message || 'Chuck voice transcription failed.', 'error'),
    onNoAudio: () => flash('Chuck did not hear speech. Try again closer to the mic.', 'error'),
  });

  const chuckMicHandlers = useMemo(() => {
    const handlers = {
      isRecording: chuckVoiceRecording,
      onToggle: toggleChuckMic,
      stopSpeaking: stopTTS,
      wsConnected: chuckVoiceWsConnected,
      warning: chuckVoiceWarning,
    };
    return {
      ...handlers,
      phase: deriveMicHandlersPhase(handlers),
    };
  }, [
    chuckVoiceRecording,
    chuckVoiceWarning,
    chuckVoiceWsConnected,
    toggleChuckMic,
  ]);

  const buildConfigureAllBody = useCallback((payload = {}) => ({
    user_profile_id: activeUserProfileId,
    ...(payload.game ? { game: payload.game } : {}),
    ...(payload.preview_id ? { preview_id: payload.preview_id } : {}),
    ...(Array.isArray(payload.targets) && payload.targets.length ? { targets: payload.targets } : {}),
  }), [activeUserProfileId]);

  const handleConfigureAllPreview = useCallback(async (payload = {}) => {
    setConfigureAllLoading(true);
    try {
      const res = await fetch(`${CHUCK_API}/configure-all/preview`, {
        method: 'POST',
        headers: { ...getChuckHeaders('state', true) },
        body: JSON.stringify(buildConfigureAllBody(payload)),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(extractErrorMessage(data, `Chuck configure-all preview failed (${res.status}).`));
      }
      setConfigureAllPreview(data);
      setConfigureAllResult(null);
      const summary = data?.summary || {};
      flash(
        `Chuck preview ready: ${summary.ready ?? 0} ready, ${summary.changed ?? 0} changed, ${summary.not_installed ?? 0} not installed.`,
        'success',
      );
      return data;
    } catch (err) {
      const message = extractErrorMessage(err, 'Chuck configure-all preview failed.');
      flash(message, 'error');
      throw err;
    } finally {
      setConfigureAllLoading(false);
    }
  }, [buildConfigureAllBody, flash, getChuckHeaders]);

  const handleConfigureAllApply = useCallback(async (payload = {}, mode = turnMode) => {
    const previewId = payload.preview_id || configureAllPreview?.preview_id;
    if (!previewId) {
      throw new Error('Run Preview Save All Controls before saving.');
    }
    setConfigureAllApplying(true);
    try {
      const res = await fetch(`${CHUCK_API}/configure-all/apply`, {
        method: 'POST',
        headers: { ...chuckHeaders('config', true, mode) },
        body: JSON.stringify(buildConfigureAllBody({ ...payload, preview_id: previewId })),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(extractErrorMessage(data, `Chuck configure-all apply failed (${res.status}).`));
      }
      setConfigureAllResult(data);
      setConfigureAllPreview(null);
      handleRefreshAllConfigPreviews();
      bumpStatusRefresh();
      const summary = data?.summary || {};
      flash(
        `Save All Controls complete: ${summary.applied ?? 0} applied, ${summary.skipped ?? 0} skipped, ${summary.failed ?? 0} failed.`,
        summary.failed ? 'error' : 'success',
      );
      return data;
    } catch (err) {
      const message = extractErrorMessage(err, 'Chuck configure-all apply failed.');
      flash(message, 'error');
      throw err;
    } finally {
      setConfigureAllApplying(false);
    }
  }, [
    buildConfigureAllBody,
    bumpStatusRefresh,
    configureAllPreview?.preview_id,
    flash,
    handleRefreshAllConfigPreviews,
    turnMode,
  ]);

  const buildOverrideBody = useCallback((payload = {}) => {
    const remaps = payload.remaps || payload.logical_remaps || payload.logicalRemaps
      || payload.changes || (payload.swap ? { swap: payload.swap } : null);
    if (!remaps) {
      throw new Error('A Chuck override needs logical remaps, for example { "swap": ["p1.button1", "p1.button2"] }.');
    }
    return {
      user_profile_id: activeUserProfileId,
      remaps,
      ...(payload.game ? { game: payload.game } : {}),
      ...(payload.preview_id ? { preview_id: payload.preview_id } : {}),
      ...(payload.reason ? { reason: payload.reason } : {}),
      source: payload.source || 'ai',
    };
  }, [activeUserProfileId]);

  const handleOverridePreview = useCallback(async (payload = {}) => {
    const body = buildOverrideBody(payload);
    const res = await fetch(`${CHUCK_API}/overrides/preview`, {
      method: 'POST',
      headers: { ...getChuckHeaders('state', true) },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(extractErrorMessage(data, `Chuck override preview failed (${res.status}).`));
    }
    setOverridePreview(data);
    flash(
      data?.status === 'needs_game'
        ? 'Chuck needs a confirmed game before saving a game-specific override.'
        : 'Chuck override preview ready. Review before applying.',
      data?.status === 'needs_game' ? 'info' : 'success',
    );
    return data;
  }, [buildOverrideBody, flash, getChuckHeaders]);

  const handleOverrideApply = useCallback(async (payload = {}, mode = turnMode) => {
    const previewId = payload.preview_id || overridePreview?.preview_id;
    if (!previewId) {
      throw new Error('Run the Chuck override preview before applying.');
    }
    const body = buildOverrideBody({ ...payload, preview_id: previewId });
    const res = await fetch(`${CHUCK_API}/overrides/apply`, {
      method: 'POST',
      headers: { ...chuckHeaders('config', true, mode) },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(extractErrorMessage(data, `Chuck override apply failed (${res.status}).`));
    }
    setOverridePreview(data);
    if (data?.apply_result) {
      setConfigureAllResult(data.apply_result);
      setConfigureAllPreview(null);
    }
    handleRefreshAllConfigPreviews();
    bumpStatusRefresh();
    flash('Chuck override applied. Base controls.json was not changed.', 'success');
    return data;
  }, [
    buildOverrideBody,
    bumpStatusRefresh,
    flash,
    handleRefreshAllConfigPreviews,
    overridePreview?.preview_id,
    turnMode,
  ]);

  const handleOverrideDelete = useCallback(async (payload = {}, mode = turnMode) => {
    const overrideId = payload.override_id || payload.overrideId || overridePreview?.override?.override_id;
    if (!overrideId) {
      throw new Error('No Chuck override id was supplied.');
    }
    const previewId = payload.preview_id || (
      overrideDeletePreview?.override_id === overrideId
        ? overrideDeletePreview.preview_id
        : null
    );
    if (!previewId) {
      const previewRes = await fetch(
        `${CHUCK_API}/overrides/${encodeURIComponent(overrideId)}/delete-preview?user_profile_id=${encodeURIComponent(activeUserProfileId)}`,
        {
          method: 'POST',
          headers: { ...getChuckHeaders('state', true) },
        },
      );
      const previewData = await previewRes.json().catch(() => ({}));
      if (!previewRes.ok) {
        throw new Error(extractErrorMessage(previewData, `Chuck override removal preview failed (${previewRes.status}).`));
      }
      setOverrideDeletePreview(previewData);
      flash(previewData?.message || 'Override removal preview ready. Confirm removal again.', 'info');
      return previewData;
    }
    const res = await fetch(
      `${CHUCK_API}/overrides/${encodeURIComponent(overrideId)}?user_profile_id=${encodeURIComponent(activeUserProfileId)}&preview_id=${encodeURIComponent(previewId)}`,
      {
        method: 'DELETE',
        headers: { ...chuckHeaders('config', false, mode) },
      },
    );
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(extractErrorMessage(data, `Chuck override removal failed (${res.status}).`));
    }
    setOverrideDeletePreview(null);
    setOverridePreview(null);
    setConfigureAllPreview(null);
    flash(data?.message || 'Chuck override removed. Run Apply All to render the base mapping.', 'success');
    return data;
  }, [
    activeUserProfileId,
    flash,
    getChuckHeaders,
    overrideDeletePreview,
    overridePreview?.override?.override_id,
    turnMode,
  ]);

  // ── AI Chat ─────────────────────────────────────────────────────────────────
  // ── Preview / Apply / Reset ─────────────────────────────────────────────────
  const handleMappedControl = useCallback((controlKey, inputEvent) => {
    if (!controlKey) {
      return;
    }
    const boardEvidence = hardwareState?.primary_board || board;
    const existingEntry = mapping[controlKey];
    const learnedEntry = buildLearnedMappingEntry(controlKey, inputEvent, existingEntry, boardEvidence);

    setMapping((prev) => ({
      ...prev,
      [controlKey]: {
        ...(prev[controlKey] || {}),
        ...learnedEntry,
      },
    }));

    setPendingMappings((prev) => ({
      ...prev,
      [controlKey]: {
        ...(mapping[controlKey] || prev[controlKey] || {}),
        ...learnedEntry,
        type: learnedEntry.type || mapping[controlKey]?.type || prev[controlKey]?.type || inferControlType(controlKey),
      },
    }));
    setHasPending(true);
    setPreviewState(null);
  }, [board, hardwareState, mapping]);

  useEffect(() => {
    if (!activeTeachTarget) {
      if (teachPromptedTargetId !== null) {
        setTeachPromptedTargetId(null);
      }
      return;
    }

    if (!detectionMode) {
      return;
    }

    if (detectionError) {
      const message = `Input listener failed before ${activeTeachTarget.label}: ${detectionError}`;
      setTeachListenerNotice(message);
      setLastCaptureReceipt({
        status: 'rejected',
        title: 'Listener unavailable',
        message,
        detail: 'No mapping was staged. Try the target again after the listener recovers.',
      });
      return;
    }

    if (!detectionActive) {
      setTeachListenerNotice(`Arming the input listener for ${activeTeachTarget.label}.`);
      return;
    }

    if (teachPromptedTargetId === activeTeachTarget.id) {
      return;
    }

    // WHY(CHUCK-GUI-05): a mouse click selects the virtual target before the
    // backend listener is guaranteed active. Arm the freshness gate only after
    // /input/start succeeds so the operator's first physical press is not lost.
    teachTargetArmedAtRef.current = Date.now();
    lastTeachInputTimestampRef.current = null;
    lastStaleTeachEventRef.current = null;
    setTeachPromptedTargetId(activeTeachTarget.id);
    const message = `Press the real ${activeTeachTarget.label} control now.`;
    setTeachListenerNotice(`Listener armed. ${message}`);
    setLastCaptureReceipt({
      status: 'waiting',
      title: 'Ready for input',
      message,
      detail: 'Nothing is staged until Chuck says Input received.',
    });
    flash(message, 'info');
    speakDiagnostic(message, { force: true });
  }, [
    activeTeachTarget,
    detectionActive,
    detectionError,
    detectionMode,
    flash,
    speakDiagnostic,
    teachPromptedTargetId,
  ]);

  useEffect(() => {
    if (!activeTeachTarget || !latestInput?.timestamp) return;
    if (!detectionActive || !teachTargetArmedAtRef.current) {
      setTeachListenerNotice(`Arming the input listener for ${activeTeachTarget.label}.`);
      return;
    }

    const eventTimestamp = String(latestInput.timestamp);
    if (eventIsOlderThanTeachTarget(latestInput.timestamp, teachTargetArmedAtRef.current)) {
      if (lastStaleTeachEventRef.current !== eventTimestamp) {
        lastStaleTeachEventRef.current = eventTimestamp;
        setTeachListenerNotice(`Waiting for a fresh press for ${activeTeachTarget.label}.`);
      }
      return;
    }
    if (eventTimestamp === lastTeachInputTimestampRef.current) return;
    lastTeachInputTimestampRef.current = eventTimestamp;
    setTeachListenerNotice('');

    if (latestInput.source_matches_cabinet === false) {
      const message = latestInput.source_warning || 'That input came from another device. Try the same target again.';
      setRejectedTeachTargetId(activeTeachTarget.id);
      setTeachListenerNotice(message);
      setLastCaptureReceipt({
        status: 'rejected',
        title: 'Input ignored',
        message,
        detail: `Still waiting for ${activeTeachTarget.label}.`,
      });
      dispatchSetupWorkflow({ type: 'CAPTURE_REJECTED', message });
      flash(message, 'error');
      speakDiagnostic(message, { force: true });
      return;
    }

    const mappingKey = mappingKeyForTarget(activeTeachTarget);
    if (!mappingKey) {
      const message = `Chuck cannot map ${activeTeachTarget.label || 'that target'} because its mapping key is missing.`;
      setRejectedTeachTargetId(activeTeachTarget.id);
      setLastCaptureReceipt({
        status: 'rejected',
        title: 'Input rejected',
        message,
        detail: 'The target metadata is incomplete.',
      });
      dispatchSetupWorkflow({ type: 'CAPTURE_REJECTED', message });
      flash(message, 'error');
      speakDiagnostic(message, { force: true });
      return;
    }

    handleMappedControl(mappingKey, latestInput);
    const evidenceLabel = formatCapturedInputMessage(latestInput);
    setConfirmedTeachTarget({ target: activeTeachTarget, evidenceLabel, timestamp: eventTimestamp });
    setRejectedTeachTargetId(null);
      setLastCaptureReceipt({
        status: 'confirmed',
        title: 'Input received',
        message: `${activeTeachTarget.label} is staged.`,
        detail: `${evidenceLabel}. Use Save MAME Config or Save All Controls to write controls.json and emulator configs.`,
      });
    dispatchSetupWorkflow({ type: 'CAPTURE_ACCEPTED', target: activeTeachTarget });
    setTeachListenerNotice('Input received. Click the next control, or use Save MAME Config when the required controls are mapped.');
    teachTargetArmedAtRef.current = 0;
    setTeachPromptedTargetId(null);
    const message = `Input received. ${activeTeachTarget.label} is set.`;
    flash(message, 'success');
    speakDiagnostic(message, { force: true });
    if (clearConfirmedTeachTargetRef.current) {
      window.clearTimeout(clearConfirmedTeachTargetRef.current);
    }
    clearConfirmedTeachTargetRef.current = window.setTimeout(() => {
      setConfirmedTeachTarget(null);
      clearConfirmedTeachTargetRef.current = null;
    }, 1800);
  }, [activeTeachTarget, detectionActive, flash, handleMappedControl, latestInput, speakDiagnostic]);

  useEffect(() => () => {
    if (clearConfirmedTeachTargetRef.current) {
      window.clearTimeout(clearConfirmedTeachTargetRef.current);
    }
  }, []);

  const handlePreview = useCallback(async () => {
    if (!hasPending) {
      flash('No pending mapping changes to preview.', 'info');
      return null;
    }
    try {
      const res = await fetch(`${API_BASE}/mapping/preview`, {
        method: 'POST',
        headers: chuckHeaders('state', true),
        body: JSON.stringify({
          mappings: {
            mappings: pendingMappings,
            board: cabinetSnapshot?.board || {},
            player_mode: playerMode,
            schema_version: 'controller_chuck.mapping.v3',
          },
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(extractErrorMessage(data, `Preview failed (${res.status})`));
      }
      setPreviewState(data);
      const changeCount = Array.isArray(data?.cascade_preview?.changed_controls)
        ? data.cascade_preview.changed_controls.length
        : Object.keys(pendingMappings).length;
      const errorCount = data?.validation?.errors?.length || 0;
      const warningCount = data?.validation?.warnings?.length || 0;
      if (errorCount > 0) {
        flash(`Preview blocked: ${errorCount} validation issue(s) found.`, 'error');
        throw new Error(`Preview blocked: ${errorCount} validation issue(s) found.`);
      }
      flash(
        `Preview ready: ${changeCount} control change(s)${warningCount ? `, ${warningCount} warning(s)` : ''}.`,
        'info'
      );
      return data;
    } catch (err) {
      flash(extractErrorMessage(err, 'Preview failed.'), 'error');
      throw err;
    }
  }, [cabinetSnapshot?.board, flash, hasPending, pendingMappings, playerMode]);

  const handleCabinetMappingPreview = useCallback(async () => {
    setConfigPreviewOpen(true);
    let pendingPreview = null;

    if (hasPending) {
      pendingPreview = await handlePreview();
    } else {
      // WHY: Chuck can promise a current mapping preview from chat even when
      // no new teach edits are staged. Show controls.json instead of returning
      // a fake "preview requested" system message.
      setPreviewState({
        target_file: mappingMeta.filePath || 'config/mappings/controls.json',
        has_changes: false,
        current_mapping_preview: true,
        validation: {
          valid: true,
          errors: [],
          warnings: [],
        },
        preview_mapping: {
          mappings: mapping || {},
        },
        cascade_preview: {
          needs_cascade: false,
          changed_controls: [],
        },
      });
      flash('Current controls.json preview is open. Checking the MAME render preview now.', 'info');
    }

    const mamePreview = await handleConfigureAllPreview({ targets: MAME_FIRST_TARGETS });
    return { pendingPreview, mamePreview };
  }, [flash, handleConfigureAllPreview, handlePreview, hasPending, mapping, mappingMeta.filePath]);

  const handleApply = useCallback(async () => {
    const mismatchedControls = Object.entries(pendingMappings)
      .filter(([, value]) => value?.source_matches_cabinet === false)
      .map(([key]) => key);
    if (mismatchedControls.length) {
      const message = `Apply blocked: ${mismatchedControls.join(', ')} was captured from another controller.`;
      flash(message, 'error');
      throw new Error(message);
    }

    setSubmitting(true);
    try {
      const confirmedPreview = previewState?.preview_id ? previewState : await handlePreview();
      if (!confirmedPreview?.preview_id) {
        throw new Error('A current mapping preview is required before saving controls.json.');
      }
      const res = await fetch(`${API_BASE}/mapping/apply`, {
        method: 'POST',
        headers: getChuckHeaders('config', true),
        body: JSON.stringify({
          mappings: {
            mappings: pendingMappings,
            board: cabinetSnapshot?.board || {},
            player_mode: playerMode,
            schema_version: 'controller_chuck.mapping.v3',
          },
          preview_id: confirmedPreview.preview_id,
          confirmed: true,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        const mameConfig = data?.mame_config;
        setMapping(data?.mapping?.mappings || data?.mapping || mapping);
        setPendingMappings({});
        setHasPending(false);
        setPreviewState(null);
        setMappingMeta({
          status: 'success',
          message: '',
          filePath: data?.target_file || 'config/mappings/controls.json',
          factoryDefaultsAvailable: false,
          seedSource: data?.seed_source || null,
        });
        await refreshControllerState();
        if (mameConfig?.success === false && mameConfig?.status !== 'not_applied') {
          const detail = mameConfig?.error || 'the backend reported an unexpected emulator write failure';
          throw new Error(`Mappings saved to controls.json, but the explicit emulator stage failed: ${detail}`);
        }
        const fileCheck = data?.file_check;
        // Write proof for the operator console: what changed, what landed on
        // disk, and where the rollback copies live.
        console.info('[Chuck] controls.json write proof', {
          target_file: data?.target_file,
          learned_count: fileCheck?.learned_count ?? null,
          learned_controls: fileCheck?.learned_controls ?? null,
          changed_controls: data?.cascade_preview?.changed_controls ?? null,
          controls_backup: data?.backup_path ?? null,
          emulator_configs: mameConfig?.status || 'not_applied',
        });
        const cascadeCallout = data?.cascade_callout ? ` ${data.cascade_callout}` : '';
        // A backend that predates file_check cannot vouch for disk content, so
        // only claim a learned count when the disk re-read actually reported one.
        const savedSummary = fileCheck
          ? `controls.json updated: ${fileCheck.learned_count} learned input${fileCheck.learned_count === 1 ? '' : 's'}. Emulator configs were not changed.`
          : 'Mappings applied to controls.json. Emulator configs were not changed.';
        flash(
          `${savedSummary}${cascadeCallout}`,
          data?.cascade_prompt ? 'info' : 'success'
        );
        return data;
      } else {
        throw new Error(extractErrorMessage(data, `Apply failed (${res.status}).`));
      }
    } catch (err) {
      flash(extractErrorMessage(err, 'Apply failed.'), 'error');
      throw err;
    }
    finally { setSubmitting(false); }
  }, [cabinetSnapshot?.board, flash, getChuckHeaders, handlePreview, mapping, pendingMappings, playerMode, previewState, refreshControllerState]);

  const handleGuidedSavePreview = useCallback(async () => {
    if (!inputProofAccepted) {
      const message = 'Prove board input before previewing Save All Controls.';
      flash(message, 'error');
      speakDiagnostic(message, { force: true });
      throw new Error(message);
    }
    dispatchSetupWorkflow({ type: 'ENTER_REVIEW' });
    if (hasPending) {
      const pendingPreview = await handlePreview();
      // WHY(CHUCK-MAME-01): configure-all previews read saved controls.json.
      // Pending teach edits are still in panel memory, so showing an emulator
      // preview here would be a stale render from the previous saved mapping.
      setConfigureAllPreview(null);
      setConfigureAllResult(null);
      const message = 'Pending controls previewed. Use Save All Controls to write controls.json, then Chuck will render every emulator lane from the saved mapping.';
      setTeachListenerNotice(message);
      flash(message, 'info');
      return pendingPreview;
    }
    const preview = await handleConfigureAllPreview({ targets: CHUCK_PREVIEW_EMULATORS });
    dispatchSetupWorkflow({ type: 'SAVE_PREVIEWED' });
    return preview;
  }, [flash, handleConfigureAllPreview, handlePreview, hasPending, inputProofAccepted, speakDiagnostic]);

  const handleMameFirstSavePreview = useCallback(async () => {
    if (!inputProofAccepted) {
      const message = 'Prove board input before previewing the MAME save.';
      flash(message, 'error');
      speakDiagnostic(message, { force: true });
      throw new Error(message);
    }
    dispatchSetupWorkflow({ type: 'ENTER_REVIEW' });
    if (hasPending) {
      const pendingPreview = await handlePreview();
      // WHY(CHUCK-MAME-01): MAME previews must come from the saved master
      // controls.json, not unsaved teach state held only in the browser.
      setConfigureAllPreview(null);
      setConfigureAllResult(null);
      const message = 'Pending controls previewed. Use Save MAME Config to write controls.json and regenerate MAME from those inputs.';
      setTeachListenerNotice(message);
      flash(message, 'info');
      return pendingPreview;
    }
    const preview = await handleConfigureAllPreview({ targets: MAME_FIRST_TARGETS });
    dispatchSetupWorkflow({ type: 'SAVE_PREVIEWED' });
    flash('MAME save preview ready. Review it, then use Save MAME Config.', 'success');
    return preview;
  }, [flash, handleConfigureAllPreview, handlePreview, hasPending, inputProofAccepted, speakDiagnostic]);

  const handleGuidedSaveConfirm = useCallback(async () => {
    if (!inputProofAccepted) {
      const message = 'Prove board input before saving controls.';
      flash(message, 'error');
      speakDiagnostic(message, { force: true });
      throw new Error(message);
    }

    const hadPending = hasPending;

    if (hadPending) {
      await handleApply();
    }

    const allLanePreviewReady = previewMatchesTargets(configureAllPreview, CHUCK_PREVIEW_EMULATORS);
    const preview = hadPending || !allLanePreviewReady
      ? await handleConfigureAllPreview({ targets: CHUCK_PREVIEW_EMULATORS })
      : configureAllPreview;
    const result = await handleConfigureAllApply({ preview_id: preview.preview_id, targets: CHUCK_PREVIEW_EMULATORS }, turnMode);
    dispatchSetupWorkflow({ type: 'SAVED' });
    setDetectionMode(false);
    setTeachListenerNotice('Controls saved. Reopen setup to teach more controls.');
    teachTargetArmedAtRef.current = 0;
    if (!(result?.summary?.failed > 0)) {
      dispatchSetupWorkflow({ type: 'VERIFIED' });
    }
    return result;
  }, [
    configureAllPreview,
    flash,
    handleApply,
    handleConfigureAllApply,
    handleConfigureAllPreview,
    hasPending,
    inputProofAccepted,
    speakDiagnostic,
    turnMode,
  ]);

  const handleMameFirstSaveConfirm = useCallback(async () => {
    if (!inputProofAccepted) {
      const message = 'Prove board input before saving the MAME config.';
      flash(message, 'error');
      speakDiagnostic(message, { force: true });
      throw new Error(message);
    }

    const hadPending = hasPending;

    if (hadPending) {
      await handleApply();
    }

    const mamePreviewReady = previewMatchesTargets(configureAllPreview, MAME_FIRST_TARGETS);
    const preview = hadPending || !mamePreviewReady
      ? await handleConfigureAllPreview({ targets: MAME_FIRST_TARGETS })
      : configureAllPreview;
    const result = await handleConfigureAllApply({ preview_id: preview.preview_id, targets: MAME_FIRST_TARGETS }, turnMode);
    dispatchSetupWorkflow({ type: 'SAVED' });
    setDetectionMode(false);
    setTeachListenerNotice('MAME config saved. Test Pac-Man, then Save All Controls when the MAME flow is proven.');
    teachTargetArmedAtRef.current = 0;
    if (!(result?.summary?.failed > 0)) {
      dispatchSetupWorkflow({ type: 'VERIFIED' });
    }
    return result;
  }, [
    configureAllPreview,
    flash,
    handleApply,
    handleConfigureAllApply,
    handleConfigureAllPreview,
    hasPending,
    inputProofAccepted,
    speakDiagnostic,
    turnMode,
  ]);

  const handleRestoreSaved = useCallback(async () => {
    await loadMapping({ showFlash: false });
    flash('Restored the last saved mapping from controls.json.', 'info');
  }, [flash, loadMapping]);

  const handleReset = useCallback(async () => {
    if (factoryConfirmText.trim().toUpperCase() !== 'FACTORY RESET') {
      flash('Type FACTORY RESET before previewing this destructive action.', 'error');
      return;
    }
    try {
      const previewRes = await fetch(`${API_BASE}/mapping/reset/preview`, {
        method: 'POST',
        headers: getChuckHeaders('state'),
      });
      const resetPreview = await previewRes.json().catch(() => ({}));
      if (!previewRes.ok || !resetPreview?.preview_id) {
        throw new Error(extractErrorMessage(resetPreview, `Factory reset preview failed (${previewRes.status}).`));
      }
      if (!window.confirm('Factory reset preview is ready. Overwrite controls.json now?')) return;
      const res = await fetch(`${API_BASE}/mapping/reset`, {
        method: 'POST',
        headers: {
          ...getChuckHeaders('config'),
          'x-preview-id': resetPreview.preview_id,
          'x-confirmation': 'FACTORY RESET',
        },
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setMapping(data?.mapping?.mappings || data?.mappings || {});
        setPendingMappings({});
        setHasPending(false);
        setPreviewState(null);
        setMappingMeta({
          status: 'success',
          message: data?.message || '',
          filePath: data?.target_file || 'config/mappings/controls.json',
          factoryDefaultsAvailable: true,
          seedSource: data?.restored_from || 'config/mappings/factory-default.json',
        });
        await refreshControllerState();
        flash(data?.message || 'Mappings reset to factory defaults.', 'success');
      } else {
        flash(extractErrorMessage(data, `Factory reset failed (${res.status}).`), 'error');
      }
    } catch (err) {
      flash(extractErrorMessage(err, 'Factory reset failed.'), 'error');
    }
  }, [factoryConfirmText, flash, refreshControllerState, getChuckHeaders]);

  const handleCascadeApply = useCallback(async ({ turnMode = 'chat' } = {}) => {
    setCascadeSubmitting(true);
    try {
      const response = await requestCascade({
        metadata: {
          source: 'controller-chuck',
          requested_from: 'panel',
        },
        turnMode,
      });
      await refreshControllerState();
      flash(
        response?.job?.job_id
          ? `Cascade queued. Job ${response.job.job_id} is now syncing controller changes.`
          : 'Cascade queued.',
        'success'
      );
      return { ok: true };
    } catch (err) {
      const message = extractErrorMessage(err, 'Cascade apply failed.');
      flash(message, 'error');
      return { ok: false, message };
    } finally {
      setCascadeSubmitting(false);
    }
  }, [flash, refreshControllerState]);

  // ── Render ──────────────────────────────────────────────────────────────────
  const handleCascadePreview = useCallback(async () => {
    const res = await fetch(`${API_BASE}/cascade/preview`, {
      method: 'POST',
      headers: chuckHeaders('config', true),
      body: JSON.stringify({
        skip_led: false,
        skip_emulators: [],
        metadata: {
          source: 'controller-chuck',
          requested_from: 'ai_capability_action',
          dry_run: true,
        },
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(extractErrorMessage(data, `Cascade preview failed (${res.status}).`));
    }
    setCascadeState((prev) => ({ ...(prev || {}), last_preview: data }));
    return data;
  }, []);

  // WHY(Greg bench 2026-07-03): chat-driven previews landed in the collapsed
  // "Arcade Emulator Config Previews" block far down the left rail, so "Show
  // me first" looked like it silently did nothing. Open the block AND bring
  // it on screen whenever a preview is staged from the sidebar.
  const revealConfigPreviews = useCallback(() => {
    setConfigPreviewOpen(true);
    window.setTimeout(() => {
      document.querySelector('.chuck-config-previews')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 150);
  }, []);

  const handleCapabilityAction = useCallback(async (action, context = {}) => {
    const capabilityId = String(action?.capabilityId || '').trim();
    const actionName = String(action?.action || 'preview').trim().toLowerCase();
    const payload = action?.payload || {};
    // Turn mode ('chat' | 'voice') is forwarded to write calls as x-turn-mode so the
    // BACKEND voice-write guard is the authoritative boundary (not a client-only block).
    // Mapping / config-lane branches below are previews; cascade apply is the only real
    // write, and it carries `mode` so a voice turn is rejected server-side (403).
    const mode = String(context?.mode || 'chat').trim().toLowerCase();

    if (capabilityId === 'controls.input_test' || capabilityId === 'controller_chuck.input_test') {
      if (actionName === 'cancel' || actionName === 'stop') {
        return cancelDiagnosticInputTest();
      }
      return startDiagnosticInputTest(payload, mode === 'voice' ? 'voice' : 'chat');
    }

    if (capabilityId === 'controls.cabinet_mapping' || capabilityId === 'controls.cabinet_mapping_global') {
      const result = await handleCabinetMappingPreview();
      revealConfigPreviews();
      return {
        role: 'system',
        message: result?.pendingPreview
          ? 'Preview is open on the panel under "Arcade Emulator Config Previews" — it shows the pending changes and the MAME render.'
          : 'Preview is open on the panel under "Arcade Emulator Config Previews" — it shows the saved mapping and the MAME render.',
      };
    }

    if (capabilityId === 'cascade.trigger') {
      if (actionName === 'apply') {
        const result = await handleCascadeApply({ turnMode: mode });
        return {
          role: 'system',
          message: result?.ok
            ? 'Cascade apply requested.'
            : (result?.message || 'Cascade apply was rejected. Switch to chat to confirm.'),
        };
      }
      await handleCascadePreview();
      flash('Cascade preview ready. Review the queued controller sync before applying.', 'info');
      return {
        role: 'system',
        message: 'Cascade preview requested. Review it before applying.',
      };
    }

    if (capabilityId === 'config_lane.preview') {
      const emulatorId = String(
        payload.emulatorId || payload.emulator || payload.lane || payload.target || ''
      ).trim().toLowerCase();
      if (!CHUCK_PREVIEW_EMULATORS.includes(emulatorId)) {
        throw new Error(`Unknown Chuck config lane: ${emulatorId || 'missing'}`);
      }
      revealConfigPreviews();
      await handleRefreshConfigPreview(emulatorId);
      return {
        role: 'system',
        message: `Config preview requested for ${emulatorId}.`,
      };
    }

    if (capabilityId === 'controls.configure_all' || capabilityId === 'controller_chuck.configure_all') {
      if (actionName === 'apply') {
        const result = await handleConfigureAllApply(payload, mode);
        return {
          role: 'system',
          message: result?.status === 'partial'
            ? 'Chuck apply completed with one or more lane issues. Review the lane summary.'
            : 'Chuck apply completed for all available Chuck targets.',
        };
      }
      await handleConfigureAllPreview(payload);
      revealConfigPreviews();
      return {
        role: 'system',
        message: 'Preview is open on the panel under "Arcade Emulator Config Previews". Review it before applying.',
      };
    }

    if (
      capabilityId === 'controls.profile_game_override'
      || capabilityId === 'controller_chuck.profile_game_override'
    ) {
      if (actionName === 'apply') {
        const result = await handleOverrideApply(payload, mode);
        return {
          role: 'system',
          message: result?.status === 'applied'
            ? 'Chuck profile/game override applied and rendered to Chuck targets.'
            : 'Chuck override needs a confirmed game before it can be saved.',
        };
      }
      if (actionName === 'delete' || actionName === 'remove' || actionName === 'reset') {
        const result = await handleOverrideDelete(payload, mode);
        return {
          role: 'system',
          message: result?.message || 'Chuck profile/game override removed.',
        };
      }
      const result = await handleOverridePreview(payload);
      return {
        role: 'system',
        message: result?.status === 'needs_game'
          ? 'Chuck needs a confirmed game before saving this override.'
          : 'Chuck override preview requested. Review it before applying.',
      };
    }

    throw new Error(`Unsupported Chuck capability action: ${capabilityId || 'missing capability'}`);
  }, [
    flash,
    handleCascadeApply,
    handleCascadePreview,
    handleCabinetMappingPreview,
    cancelDiagnosticInputTest,
    handleConfigureAllApply,
    handleConfigureAllPreview,
    handleOverrideApply,
    handleOverrideDelete,
    handleOverridePreview,
    handlePreview,
    handleRefreshConfigPreview,
    revealConfigPreviews,
    startDiagnosticInputTest,
  ]);

  const shouldAutoExecuteChuckCapability = useCallback((action) => {
    const capabilityId = String(action?.capabilityId || '').trim();
    const actionName = String(action?.action || '').trim().toLowerCase();
    const actionMode = String(action?.mode || '').trim().toLowerCase();
    return (
      (capabilityId === 'controls.input_test' || capabilityId === 'controller_chuck.input_test')
      && (actionName === 'start' || actionName === 'cancel' || actionName === 'stop')
      && (actionMode === 'voice' || chuckDiagnosticModeActive)
    );
  }, [chuckDiagnosticModeActive]);

  const detectedArcadeBoard = useMemo(() => {
    const controllers = Array.isArray(deviceScan.controllers) ? deviceScan.controllers : [];
    return controllers.find((entry) => entry?.type === 'arcade_board' && entry?.detected !== false) || null;
  }, [deviceScan]);
  const liveBoard = useMemo(() => {
    // Priority: WS live state > canonical scan result (board?.detected=true) > USB scan result
    // Do NOT fall back to bare `board` when board.detected is false — that would be stale
    // saved-mapping identity masquerading as a live board.
    if (hardwareState?.primary_board) return hardwareState.primary_board;
    if (board?.detected) return board;
    if (detectedArcadeBoard) return detectedArcadeBoard;
    return null;  // No live board confirmed. Return null, not the stale board object.
  }, [board, detectedArcadeBoard, hardwareState]);
  const boardStatus = scanLoading
    ? 'scanning'
    : hardwareReconnecting
      ? 'scanning'
      : normalizeBoardStatus(liveBoard);
  const boardName = liveBoard?.name || board?.name || (scanLoading ? 'Scanning...' : 'No device');
  // TRUTH-LANE: Distinguish "no encoder board found" from a genuine signal-loss
  // so the header pill accurately reflects hardware state, not a panel-offline message.
  const boardStatusLabel = (() => {
    if (boardStatus === 'scanning') return 'SCANNING';
    if (boardStatus === 'ready') return 'READY';
    if (boardStatus === 'error') return 'ERROR';
    // boardStatus is 'offline' — "not detected" vs "detected but lost signal"
    const notDetected = liveBoard ? liveBoard.detected === false : true;
    return notDetected ? 'NO BOARD' : 'NO SIGNAL';
  })();
  const inputProofStatus = inputProof?.status || 'not_started';
  const inputProofLabel = (() => {
    if (inputProofStatus === 'accepted' || inputProofAccepted) return 'Input proven';
    if (inputProofStatus === 'proof_detected') return 'Input detected';
    if (inputProofStatus === 'listening') return 'Proving input';
    if (inputProofStatus === 'not_readable') return 'Input not readable';
    if (inputProofStatus === 'error') return 'Proof error';
    return boardStatus === 'ready' ? 'Input not proven' : 'Board not detected';
  })();
  const inputProofHelp = inputProof?.message
    || acceptedInputProof?.first_changed_control
    || 'Use Prove Board Input before learning controls.';
  const displayedRawMonitorStatus = rawMonitorStatus || inputProof?.raw_monitor_status || null;
  const liveRawMovement = firstRawMonitorMovement(displayedRawMonitorStatus);
  const liveCaptureReceipt = (() => {
    if (inputProofStatus === 'proof_detected') {
      const detected = displayedRawMonitorStatus?.detected_backend || inputProof?.detected_backend || null;
      if (detected) {
        return {
          status: 'confirmed',
          title: 'Input received',
          message: `${detected.label || detected.backend || 'Input backend'} received ${detected.control_code || 'cabinet input'}.`,
          detail: 'Accept input proof to use this backend for learning controls.',
        };
      }
    }
    if (!inputProofAccepted && inputProofStatus === 'listening' && liveRawMovement) {
      return {
        status: 'detected',
        title: 'Input seen',
        message: `${liveRawMovement.row?.label || liveRawMovement.row?.backend || 'Input backend'} is showing ${formatRawMonitorControl(liveRawMovement.control)}.`,
        detail: 'Keep holding until Chuck confirms the proof.',
      };
    }
    return null;
  })();
  const visibleCaptureReceipt = liveCaptureReceipt || lastCaptureReceipt;
  const pendingCount = Object.keys(pendingMappings).length;
  const mamePreviewReady = previewMatchesTargets(configureAllPreview, MAME_FIRST_TARGETS);
  const allLanePreviewReady = previewMatchesTargets(configureAllPreview, CHUCK_PREVIEW_EMULATORS);
  const canSaveMameConfig = inputProofAccepted && (pendingCount > 0 || mamePreviewReady);
  const canSaveAllControls = inputProofAccepted && (pendingCount > 0 || allLanePreviewReady);
  const configureTargetsLabel = Array.isArray(configureAllPreview?.target_ids)
    ? configureAllPreview.target_ids.join(', ')
    : 'none';
  const displayedMapping = useMemo(
    () => ({ ...mapping, ...pendingMappings }),
    [mapping, pendingMappings],
  );
  const teachReview = useMemo(
    () => buildChuckTeachReview({ mapping, pendingMappings, playerMode }),
    [mapping, pendingMappings, playerMode],
  );
  const workflowLabel = formatWorkflowStateLabel(setupWorkflow.state);
  const workflowMessage = setupWorkflow.lastMessage || 'Start Control Setup when you are ready.';
  const activeTeachTargetLabel = activeTeachTarget?.label || 'No target selected';

  // WHY(CHUCK-UI-REORG): the one-narrator rule. The old layout let the guided
  // flow, the input-proof banner, and the input-learn banner each narrate the
  // workflow separately, and they contradicted each other on screen (a stale
  // "accept input proof" prompt next to "Teaching"). Every status sentence now
  // derives from this single composition, so two components can never disagree.
  const coachHeadline = (() => {
    if (!inputProofAccepted) return inputProofLabel;
    if (setupWorkflow.rejectedCapture) return setupWorkflow.rejectedCapture;
    if (activeTeachTarget) return `Press the real ${activeTeachTarget.label} control.`;
    if (detectionMode) return 'Click a virtual control, then press the physical input to map it.';
    return workflowMessage;
  })();
  const coachDetail = (() => {
    if (!inputProofAccepted) return inputProofHelp;
    if (detectionError) return `Listener unavailable: ${detectionError}`;
    if (latestInput?.source_matches_cabinet === false) {
      return latestInput.source_warning
        || 'That input came from another device, so Chuck will not map it.';
    }
    if (activeTeachTarget) {
      return detectionActive ? 'Listener active.' : 'Listener starting.';
    }
    if (detectionMode) return teachListenerNotice || null;
    return null;
  })();
  // Compact echo of the most recent physical input, so the operator does not
  // have to scroll to the raw input monitor to confirm the cabinet was heard.
  const coachEcho = latestInput
    ? formatCapturedInputMessage(latestInput)
    : (liveRawMovement ? formatRawMonitorControl(liveRawMovement.control) : null);

  // WHY(CHUCK-UI-REORG): the header exposes ONE next-step action instead of a
  // ten-button toolbar. The setup reducer already knows the journey order
  // (scan, prove, accept, teach); the button just renders the current step.
  const primaryAction = (() => {
    if (scanLoading) {
      return { label: 'SCANNING...', onClick: null, disabled: true, title: 'Scanning for connected encoder boards' };
    }
    if (!inputProofAccepted) {
      if (inputProofStatus === 'proof_detected') {
        return {
          label: inputProofAccepting ? 'ACCEPTING...' : 'ACCEPT INPUT PROOF',
          onClick: () => { acceptInputProof().catch(() => {}); },
          disabled: inputProofAccepting,
          title: 'Accept this detected input source for Chuck learning',
        };
      }
      if (inputProofLoading || inputProofStatus === 'listening') {
        return { label: 'PROVING...', onClick: null, disabled: true, title: 'Press any cabinet control now' };
      }
      if (setupWorkflow.state === CHUCK_SETUP_STATES.IDLE) {
        return {
          label: 'START CONTROL SETUP',
          onClick: handleStartControlSetup,
          disabled: false,
          title: 'Start the guided proof, teach, review, and save workflow',
        };
      }
      return {
        label: 'PROVE BOARD INPUT',
        onClick: () => { startInputProof().catch(() => {}); },
        disabled: false,
        title: 'Prove that Arcade Assistant can read a real physical cabinet press',
      };
    }
    if (activeTeachTarget) {
      return {
        label: 'CANCEL TARGET',
        onClick: handleTeachTargetCancel,
        disabled: false,
        title: `Stop waiting for ${activeTeachTarget.label} input`,
      };
    }
    if (!detectionMode) {
      return {
        label: 'TEACH CONTROLS',
        onClick: handleStartControlSetup,
        disabled: false,
        title: 'Arm the input listener, then click a virtual control to teach it',
      };
    }
    // Listener armed, no target selected: the coach bar tells the operator to
    // click a control. A dead button here would only invite confusion.
    return null;
  })();

  // The save dock only earns screen space when there is something to preview,
  // save, or review. Before that moment it does not render at all.
  const saveDockVisible = inputProofAccepted && (
    pendingCount > 0
    || mamePreviewReady
    || allLanePreviewReady
    || configureAllLoading
    || configureAllApplying
    || hasPending
    || setupWorkflow.state === CHUCK_SETUP_STATES.REVIEW
    || setupWorkflow.state === CHUCK_SETUP_STATES.SAVE_PREVIEWED
    || setupWorkflow.state === CHUCK_SETUP_STATES.SAVED
  );
  const requiredMissingLabels = teachReview.requiredMissing
    .slice(0, 6)
    .map((item) => item.target.label);
  const duplicateGroups = teachReview.duplicates.slice(0, 3).map((group) => (
    group.map((item) => item.target.label).join(' / ')
  ));
  const mismatchLabels = teachReview.mismatches
    .slice(0, 5)
    .map((item) => item.target.label);
  // WHY(CHUCK-UI-REORG): the old input-learn banner's message derivations
  // moved into the coach bar composition above; the banner itself is gone.
  const diagnosticStatusLabel = diagnosticInputTest.message
    || (chuckDiagnosticModeActive
      ? 'Diagnostic Mode ready. Start a test and press a cabinet control.'
      : 'Diagnostic Mode idle.');
  const diagnosticExpectedLabel = diagnosticInputTest.expectedLabel
    || (diagnosticInputTest.expectedControlKey ? formatControlLabel(diagnosticInputTest.expectedControlKey) : 'Any cabinet control');
  const cascadeJob = cascadeState?.job;
  const cascadeHistoryCount = Array.isArray(cascadeState?.history) ? cascadeState.history.length : 0;
  const previewWarnings = previewState?.validation?.warnings || [];
  const previewErrors = previewState?.validation?.errors || [];
  const previewChangedControls = previewState?.cascade_preview?.changed_controls || [];
  const previewMappedCount = Object.keys(previewState?.preview_mapping?.mappings || {}).length;
  const previewChangeCount = previewChangedControls.length || (previewState?.has_changes ? pendingCount : 0);
  const emulatorStates = baselineState?.emulators ? Object.entries(baselineState.emulators) : [];
  const detectedControllers = Array.isArray(deviceScan.controllers) ? deviceScan.controllers : [];
  const arcadeDevices = detectedControllers.filter((entry) => entry.type === 'arcade_board');
  const nonArcadeDevices = detectedControllers.filter((entry) => entry.type !== 'arcade_board');
  const deviceInventoryLabel = detectedControllers.length
    ? `${arcadeDevices.length} arcade board(s), ${nonArcadeDevices.length} other device(s)`
    : 'No devices reported';
  const deviceInventoryHelp = deviceScan.errors?.[0]?.message
    || deviceScan.hints?.[0]
    || (
      detectedControllers.length
        ? detectedControllers
          .slice(0, 3)
          .map((entry) => `${entry.name || 'Unknown device'} (${entry.status || 'unknown'})`)
          .join(' • ')
        : 'Scan to list encoder boards, configured hardware, and any secondary controllers.'
    );
  const mappingDictionaryLabel = mappingMeta.status === 'missing'
    ? 'No saved controls.json yet'
    : mappingMeta.filePath;
  const mappingDictionaryHelp = mappingMeta.message
    || (
      mappingMeta.status === 'missing' && mappingMeta.factoryDefaultsAvailable
        ? 'Preview and apply will start from factory-default.json until the first save.'
        : 'Chuck is using the saved mapping dictionary.'
    );
  const applianceState = configureAllPreview || configureAllResult || overridePreview?.configure_preview || null;
  const applianceSummary = applianceState?.summary || configureAllResult?.summary || {};
  const applianceGame = applianceState?.game || configureAllResult?.game || overridePreview?.game || null;
  const overrideNeedsGameWarning = overridePreview?.status === 'needs_game'
    ? overridePreview?.game_context?.warning
      || 'No fresh current game context; choose a game before saving a game-specific Chuck override.'
    : '';
  // WHY(CHUCK-OVERRIDE-01): global Save All previews intentionally have no
  // game context. Do not render the profile/game override warning there.
  const applianceWarning = overrideNeedsGameWarning;
  const activeOverrideId = applianceState?.override?.override_id
    || applianceState?.override_id
    || overridePreview?.override?.override_id
    || configureAllResult?.override_id
    || null;
  const mappingSourceLabel = (() => {
    const source = applianceState?.mapping_source || configureAllResult?.mapping_source || (
      activeOverrideId ? 'profile_game_override' : 'controls_json'
    );
    if (source === 'profile_game_override') return 'Profile/game override';
    if (source === 'controls_json') return 'Base controls.json';
    return source || 'Base controls.json';
  })();
  const applianceGameLabel = applianceGame?.title
    ? `${applianceGame.title}${applianceGame.platform ? ` (${applianceGame.platform})` : ''}`
    : 'No current game confirmed';

  // Active player set based on mode
  const activePlayers4P = playerMode === '4p' ? PLAYERS_4P : null;
  const activePlayers2P = playerMode === '2p'
    ? PLAYERS_2P
    : PLAYERS_4P.filter((p) => p.id === 'p1' || p.id === 'p2');
  const topRowPlayers = playerMode === '4p'
    ? PLAYERS_4P.filter((p) => p.id === 'p3' || p.id === 'p4')
    : null;

  if (loading) {
    return (
      <div className="chuck-loading">
        <div className="chuck-spinner" />
        <span>Loading Chuck's Workshop...</span>
      </div>
    );
  }

  return (
    <div className="chuck-shell" data-mode={playerMode}>
      {/* ── Header ── */}
      <header className="chuck-header">
        <div className="chuck-header-left">
          <div
            className={`chuck-status-dot ${boardStatus !== 'ready' ? 'offline' : ''}`}
            title={boardStatusLabel.toLowerCase()}
          />
          <div>
            <h1 className="chuck-title">CONTROLLER CHUCK</h1>
            <p className="chuck-subtitle">
              Arcade Encoder Board Mapping&nbsp;•&nbsp;{currentUser || 'Guest'}
            </p>
          </div>
        </div>

        {/* 2P / 4P Mode Switcher */}
        <div className="chuck-mode-switcher" title="Switch between 2-player and 4-player mode">
          <button
            className={`chuck-mode-btn ${playerMode === '2p' ? 'active' : ''}`}
            onClick={() => setPlayerMode('2p')}
          >
            2P
          </button>
          <button
            className={`chuck-mode-btn ${playerMode === '4p' ? 'active' : ''}`}
            onClick={() => setPlayerMode('4p')}
            disabled={(cabinetSnapshot?.topology?.player_capacity || 0) < 4}
            title={(cabinetSnapshot?.topology?.player_capacity || 0) < 4
              ? 'The detected encoder supports two players.'
              : 'Use the four-player cabinet topology.'}
          >
            4P
          </button>
        </div>

        {/* WHY(CHUCK-UI-REORG): the header holds ONE state-driven next-step
            button instead of the old ten-button bar. Save actions live in the
            bottom save dock, FACTORY lives in the left-rail Maintenance
            section behind a typed confirmation, and the diagnostic test
            button lives with the diagnostics below the player grid. */}
        <div className="chuck-header-actions">
          <button
            className="chuck-strip-btn"
            onClick={scanDevices}
            disabled={scanLoading}
            title="Scan for connected encoder boards"
          >
            {scanLoading ? 'SCANNING...' : 'SCAN'}
          </button>
          {primaryAction && (
            <button
              className="chuck-strip-btn workflow active"
              onClick={primaryAction.onClick || undefined}
              disabled={primaryAction.disabled}
              title={primaryAction.title}
            >
              {primaryAction.label}
            </button>
          )}
          <button
            className={`chuck-strip-btn ${chatOpen ? 'active' : ''}`}
            onClick={() => setChatOpen(v => !v)}
            title="Chat with Chuck"
          >
            CHUCK
          </button>
        </div>
      </header>

      {/* ── Body ── */}
      <div className="chuck-body">
        {/* Left rail: status + config previews */}
        <div className="chuck-left-rail">
          {/* WHY(CHUCK-UI-REORG): the profile/game/mapping/proof/targets strip
              moved here from above the player grid. These are reference facts,
              not workflow steps, and the row they occupied was part of the
              chrome stack that pushed P1/P2 off the bottom of the screen. */}
          <div className="chuck-appliance-status chuck-appliance-status--rail" aria-label="Chuck appliance mapping status">
            <div className="chuck-appliance-status__item">
              <span>Profile</span>
              <strong>{activeUserDisplayName}</strong>
              <em>{activeUserProfileId}</em>
            </div>
            <div className="chuck-appliance-status__item">
              <span>Game</span>
              <strong>{applianceGameLabel}</strong>
            </div>
            <div className="chuck-appliance-status__item">
              <span>Mapping</span>
              <strong>{mappingSourceLabel}</strong>
              {activeOverrideId && <em>{activeOverrideId}</em>}
            </div>
            <div className="chuck-appliance-status__item">
              <span>Input proof</span>
              <strong>{inputProofLabel}</strong>
              <em>{acceptedInputProof?.first_changed_control || inputProofStatus}</em>
            </div>
            <div className="chuck-appliance-status__item">
              <span>Targets</span>
              <strong>
                {applianceSummary.ready ?? 0} ready / {applianceSummary.changed ?? 0} changed
              </strong>
              <em>{applianceSummary.not_installed ?? 0} not installed</em>
            </div>
          </div>

          {/* Cabinet Control Status — single coherent truth surface */}
          <ChuckReadinessStrip
            headers={statusHeaders}
            refreshKey={statusRefreshKey}
          />

          <CabinetControlStatus
            headers={statusHeaders}
            refreshKey={statusRefreshKey}
          />

          {/* ── Emulator Config Previews (collapsible, non-intrusive) ── */}
          <details
            className="chuck-config-previews"
            open={configPreviewOpen}
            onToggle={(e) => {
              setConfigPreviewOpen(e.target.open);
              if (e.target.open && Object.keys(configPreviews).length === 0) {
                handleRefreshAllConfigPreviews();
              }
            }}
          >
            <summary className="chuck-config-previews-toggle">
              Arcade Emulator Config Previews ({CHUCK_PREVIEW_EMULATORS.length} domains)
            </summary>
            <div className="chuck-config-lanes">
              <MameControllerConfigLane
                result={configPreviews.mame}
                loading={configPreviewLoading.mame}
                onApply={handleApplyConfigPatch}
                onRestore={handleRestoreConfig}
                applyLoading={configApplyLoading.mame}
                restoreLoading={configRestoreLoading.mame}
                lastApplyResult={lastApplyResult.mame}
              />
              <MameGamepadControllerConfigLane
                result={configPreviews.mame_gamepad}
                loading={configPreviewLoading.mame_gamepad}
                onApply={handleApplyConfigPatch}
                onRestore={handleRestoreConfig}
                applyLoading={configApplyLoading.mame_gamepad}
                restoreLoading={configRestoreLoading.mame_gamepad}
                lastApplyResult={lastApplyResult.mame_gamepad}
              />
              <Model2ControllerConfigLane
                result={configPreviews.model2}
                loading={configPreviewLoading.model2}
                onApply={handleApplyConfigPatch}
                onRestore={handleRestoreConfig}
                applyLoading={configApplyLoading.model2}
                restoreLoading={configRestoreLoading.model2}
                lastApplyResult={lastApplyResult.model2}
              />
              <SupermodelControllerConfigLane
                result={configPreviews.supermodel}
                loading={configPreviewLoading.supermodel}
                onApply={handleApplyConfigPatch}
                onRestore={handleRestoreConfig}
                applyLoading={configApplyLoading.supermodel}
                restoreLoading={configRestoreLoading.supermodel}
                lastApplyResult={lastApplyResult.supermodel}
              />
              <button
                type="button"
                className="chuck-refresh-previews-btn"
                onClick={handleRefreshAllConfigPreviews}
              >
                Refresh All Previews
              </button>
            </div>
          </details>

          {/* PRIORITIZED: always-visible Full Arcade + Assistant Override section (button + remap input) */}
          <div className="chuck-full-arcade-override" style={{ border: '2px solid #22c55e', padding: '8px', margin: '8px 0', background: 'rgba(34,197,94,0.1)' }}>
            <h4>🎮 Full Arcade + Assistant Override</h4>
            <button
              type="button"
              className="chuck-strip-btn"
              onClick={() => handleConfigureAllPreview({ targets: ['mame', 'mame_gamepad', 'model2', 'supermodel'] })}
            >
              Preview Full Arcade
            </button>
            <input
              type="text"
              value={fullArcadeRemapInput}
              onChange={(e) => setFullArcadeRemapInput(e.target.value)}
              placeholder="Remap e.g. p1.button1:p1.button2"
              style={{ margin: '0 8px', width: '200px' }}
            />
            <button
              type="button"
              className="chuck-strip-btn"
              onClick={() => handleOverridePreview({ remaps: fullArcadeRemapInput ? { swap: fullArcadeRemapInput.split(':') } : null })}
              disabled={!fullArcadeRemapInput}
            >
              Preview Remap Override
            </button>
            <button
              type="button"
              className="chuck-strip-btn"
              onClick={() => {
                if (configureAllPreview) handleConfigureAllApply({ preview_id: configureAllPreview.preview_id });
                if (overridePreview) handleOverrideApply({ preview_id: overridePreview.preview_id, remaps: fullArcadeRemapInput ? { swap: fullArcadeRemapInput.split(':') } : null });
              }}
            >
              Apply Full + Override
            </button>
          </div>

          {/* WHY(CHUCK-UI-REORG): destructive actions live here, off the main
              toolbar, behind a typed phrase. FACTORY on the toolbar caused a
              one-click identity wipe mid-session on 2026-07-01. The browser
              confirm inside handleReset remains as a second gate. */}
          <details className="chuck-maintenance">
            <summary className="chuck-config-previews-toggle">Maintenance</summary>
            <div className="chuck-maintenance__body">
              <p className="chuck-maintenance__warning">
                Factory reset overwrites controls.json with factory-default.json
                and regenerates the MAME config. Type FACTORY RESET to enable
                the button.
              </p>
              <input
                type="text"
                className="chuck-maintenance__confirm"
                value={factoryConfirmText}
                onChange={(e) => setFactoryConfirmText(e.target.value)}
                placeholder="Type FACTORY RESET"
                aria-label="Type FACTORY RESET to enable the factory reset button"
              />
              <button
                type="button"
                className="chuck-strip-btn reset"
                disabled={factoryConfirmText.trim().toUpperCase() !== 'FACTORY RESET'}
                onClick={() => {
                  setFactoryConfirmText('');
                  handleReset();
                }}
                title="Restore factory-default.json into controls.json"
              >
                FACTORY RESET
              </button>
            </div>
          </details>
        </div>


        {/* ── Horizontal layout: main grid + AI sidebar ── */}
        <div className="chuck-layout">

          {/* Main grid — two rows, each has 2 player cards */}
          <main ref={mainRef} className="chuck-main" data-mode={playerMode}>
            <FlameSVG />

            {/* WHY(CHUCK-UI-REORG): one-line coach bar. This is the ONLY
                narrator on the panel. It replaces the guided-setup block, the
                input-proof banner, and the input-learn banner, whose stacked
                height pushed P1/P2 off screen and whose three separate voices
                contradicted each other. The proof/accept actions it used to
                duplicate live in the header primary button. */}
            <div className={`chuck-coach-bar chuck-coach-bar--${setupWorkflow.state}`} aria-label="Guided controller setup workflow" aria-live="polite">
              <div className="chuck-coach-bar__copy">
                <span>{workflowLabel}</span>
                <strong>{coachHeadline}</strong>
                {coachDetail && <em>{coachDetail}</em>}
              </div>
              <div className="chuck-coach-bar__chips">
                {activeTeachTarget && <span className="chuck-coach-bar__chip">Target: {activeTeachTargetLabel}</span>}
                {inputProofAccepted && (
                  <span className="chuck-coach-bar__chip">{teachReview.completed.length} mapped</span>
                )}
                {teachReview.requiredMissing.length > 0 && (
                  <span className="chuck-coach-bar__chip warn">{teachReview.requiredMissing.length} required missing</span>
                )}
                {teachReview.duplicates.length > 0 && (
                  <span className="chuck-coach-bar__chip warn">{teachReview.duplicates.length} duplicate input(s)</span>
                )}
                {teachReview.mismatches.length > 0 && (
                  <span className="chuck-coach-bar__chip warn">{teachReview.mismatches.length} source mismatch(es)</span>
                )}
                {pendingCount > 0 && (
                  <span className="chuck-coach-bar__chip pending">{pendingCount} pending save</span>
                )}
              </div>
              <div className="chuck-coach-bar__echo">
                {inputProofAccepted && (
                  <span
                    className={`chuck-strip-detect-dot ${detectionActive ? 'on' : ''}`}
                    title={detectionActive ? 'Input listener active' : 'Input listener idle'}
                  />
                )}
                {coachEcho && <em>Detected: {coachEcho}</em>}
              </div>
            </div>

            {proposedFixOverlayVisible && (
              <ChuckLayoutExampleOverlay
                key={proposedFixExplain?.summary || 'fix-pulse'}
                explain={proposedFixExplain}
                fixPulseByPlayer={fixPulseByPlayer}
              />
            )}

            {applianceWarning && (
              <div className="chuck-appliance-warning">
                {applianceWarning}
              </div>
            )}

            {overridePreview?.status === 'preview_ready' && overridePreview?.override && (
              <div className="chuck-override-review">
                <div>
                  <span>Override preview</span>
                  <strong>
                    {(overridePreview.override.remaps || [])
                      .map((entry) => `${entry.target} <- ${entry.source}`)
                      .join(', ')}
                  </strong>
                  <em>{overridePreview.game?.title || 'Confirmed game context required'}</em>
                </div>
                <button
                  type="button"
                  className="chuck-strip-btn appliance apply"
                  onClick={() => {
                    handleOverrideApply({
                      game: overridePreview.game,
                      remaps: overridePreview.override.remaps,
                      preview_id: overridePreview.preview_id,
                      reason: overridePreview.override.reason,
                      source: overridePreview.override.source,
                    }).catch(() => {});
                  }}
                >
                  APPLY OVERRIDE
                </button>
                <button
                  type="button"
                  className="chuck-strip-btn"
                  onClick={() => setOverridePreview(null)}
                >
                  DISCARD
                </button>
              </div>
            )}

            {flashMsg && (
              <div className={`chuck-flash-banner ${flashMsg.type || 'info'}`}>
                {flashMsg.msg}
              </div>
            )}

            {/* Top row — only in 4P mode: P3 | P4 (back players) */}
            {playerMode === '4p' && (
              <div className="chuck-player-row">
                {PLAYERS_4P.filter((p) => p.id === 'p3' || p.id === 'p4').map((p) => (
                  <PlayerCard
                    key={p.id}
                    player={p}
                    mapping={displayedMapping}
                    pressedKeys={pressedKeys}
                    playerMode={playerMode}
                    activePlayer={activePlayer}
                    focusOrigin={activePlayer === p.id || returningPlayer === p.id ? focusOrigin : null}
                    isReturning={returningPlayer === p.id}
                    onReturnEnd={handleReturnEnd}
                    onFocus={handleFocus}
                    teachTarget={activeTeachTarget}
                    confirmedTarget={confirmedTeachTarget}
                    rejectedTargetId={rejectedTeachTargetId}
                    onTargetSelect={handleTeachTargetSelect}
                    onTargetCancel={handleTeachTargetCancel}
                    fixPulse={fixPulseByPlayer[p.id] || null}
                  />
                ))}
              </div>
            )}

            {/* Center logo zone — sits between P3/P4 and P1/P2 */}
            <div className="chuck-center-logo">
              <div className="chuck-logo-badge">
                {logoLoaded ? (
                  <img
                    src={logoPath}
                    alt="G&amp;G Arcade"
                    onError={() => setLogoLoaded(false)}
                    style={{ filter: 'drop-shadow(0 0 6px rgba(0,255,65,0.4))' }}
                  />
                ) : (
                  <>
                    <span className="chuck-logo-text">GG</span>
                    <span className="chuck-logo-sub">ARCADE</span>
                  </>
                )}
              </div>
            </div>

            {/* Bottom row — always visible: P1 | P2 (front players) */}
            <div className="chuck-player-row">
              {(playerMode === '4p' ? PLAYERS_4P : PLAYERS_2P)
                .filter((p) => p.id === 'p1' || p.id === 'p2')
                .map((p) => (
                  <PlayerCard
                    key={p.id}
                    player={p}
                    mapping={displayedMapping}
                    pressedKeys={pressedKeys}
                    playerMode={playerMode}
                    activePlayer={activePlayer}
                    focusOrigin={activePlayer === p.id || returningPlayer === p.id ? focusOrigin : null}
                    isReturning={returningPlayer === p.id}
                    onReturnEnd={handleReturnEnd}
                    onFocus={handleFocus}
                    teachTarget={activeTeachTarget}
                    confirmedTarget={confirmedTeachTarget}
                    rejectedTargetId={rejectedTeachTargetId}
                    onTargetSelect={handleTeachTargetSelect}
                    onTargetCancel={handleTeachTargetCancel}
                    fixPulse={fixPulseByPlayer[p.id] || null}
                  />
                ))}
            </div>

            {/* WHY(CHUCK-UI-REORG): the save dock renders only when there is
                something to preview, save, or discard. It sticks to the bottom
                of the scrolling column so save actions are reachable without
                hunting, but it never taxes the player grid's height before
                the operator has staged anything. */}
            {saveDockVisible && (
              <div className="chuck-save-dock" aria-label="Save controller configuration">
                <div className="chuck-save-dock__copy">
                  <span>Save configuration</span>
                  <strong>MAME first, then all lanes</strong>
                  <em>
                    Save MAME first to prove Pac-Man movement and Select-as-coin.
                    After MAME works, Save All writes MAME Gamepad, Model 2, and Supermodel too.
                  </em>
                </div>
                <div className="chuck-save-dock__actions">
                  <button
                    type="button"
                    className="chuck-strip-btn appliance"
                    onClick={() => { handleMameFirstSavePreview().catch(() => {}); }}
                    disabled={!inputProofAccepted || configureAllLoading || configureAllApplying}
                  >
                    PREVIEW MAME SAVE
                  </button>
                  <button
                    type="button"
                    className="chuck-strip-btn appliance apply"
                    onClick={() => { handleMameFirstSaveConfirm().catch(() => {}); }}
                    disabled={!canSaveMameConfig || configureAllApplying || configureAllLoading}
                  >
                    SAVE MAME CONFIG
                  </button>
                  <button
                    type="button"
                    className="chuck-strip-btn appliance"
                    onClick={() => { handleGuidedSavePreview().catch(() => {}); }}
                    disabled={!inputProofAccepted || configureAllLoading || configureAllApplying}
                  >
                    PREVIEW SAVE ALL
                  </button>
                  <button
                    type="button"
                    className="chuck-strip-btn appliance apply"
                    onClick={() => { handleGuidedSaveConfirm().catch(() => {}); }}
                    disabled={!canSaveAllControls || configureAllApplying || configureAllLoading}
                  >
                    SAVE ALL CONTROLS
                  </button>
                  <button
                    type="button"
                    className="chuck-strip-btn"
                    onClick={handleRestoreSaved}
                    disabled={!hasPending || submitting}
                    title="Discard pending edits and reload the saved mapping"
                  >
                    RESTORE SAVED
                  </button>
                </div>
                <div className="chuck-save-dock__status">
                  <span>{pendingCount} pending save</span>
                  <span>MAME preview: {mamePreviewReady ? 'ready' : 'not ready'}</span>
                  <span>All-lane preview: {allLanePreviewReady ? 'ready' : 'not ready'}</span>
                  <span>Current preview: {configureTargetsLabel}</span>
                </div>
                {(requiredMissingLabels.length > 0 || duplicateGroups.length > 0 || mismatchLabels.length > 0) && (
                  <div className="chuck-save-dock__review">
                    {requiredMissingLabels.length > 0 && (
                      <span>Missing: {requiredMissingLabels.join(', ')}</span>
                    )}
                    {duplicateGroups.length > 0 && (
                      <span>Duplicates: {duplicateGroups.join('; ')}</span>
                    )}
                    {mismatchLabels.length > 0 && (
                      <span>Wrong source: {mismatchLabels.join(', ')}</span>
                    )}
                  </div>
                )}
              </div>
            )}

            {/* WHY(CHUCK-UI-REORG): diagnostics live below the player grid.
                They are reachable by scrolling and expand during diagnostic
                mode, but they no longer occupy the prime space that pushed
                P1/P2 off screen. The coach bar echoes the last detected input
                so the common glance does not require scrolling. */}
            <section className="chuck-below-fold" aria-label="Input diagnostics and raw monitor">
              <div className="chuck-below-fold__title">Diagnostics and raw input</div>

              <CaptureReceiptPanel receipt={visibleCaptureReceipt} />
              <RawInputTruthTable status={displayedRawMonitorStatus} />

              {(chuckDiagnosticModeActive || diagnosticInputTest.status !== 'idle') && (
                <div
                  className={`chuck-diagnostic-test chuck-diagnostic-test--${diagnosticInputTest.status}`}
                  aria-live="polite"
                >
                  <div className="chuck-diagnostic-test__copy">
                    <span>Diagnostic input test</span>
                    <strong>{diagnosticStatusLabel}</strong>
                    <em>
                      Target: {diagnosticExpectedLabel} | Listener: {detectionError ? 'Unavailable' : (diagnosticInputListening ? (detectionActive ? 'Active' : 'Starting') : 'Idle')}
                    </em>
                  </div>
                  <div className="chuck-diagnostic-test__actions">
                    <button
                      type="button"
                      className="chuck-strip-btn diagnostic"
                      onClick={() => startDiagnosticInputTest({}, 'ui')}
                      disabled={diagnosticInputListening}
                    >
                      TEST NEXT INPUT
                    </button>
                    {diagnosticInputTest.status !== 'idle' && (
                      <button
                        type="button"
                        className="chuck-strip-btn"
                        onClick={cancelDiagnosticInputTest}
                      >
                        CANCEL TEST
                      </button>
                    )}
                  </div>
                </div>
              )}

              {previewState && (
                <div
                  className={`chuck-diagnostic-test chuck-diagnostic-test--${previewErrors.length ? 'missed' : 'detected'}`}
                  aria-label="Cabinet mapping preview"
                >
                  <div className="chuck-diagnostic-test__copy">
                    <span>Mapping preview</span>
                    <strong>
                      {previewState.current_mapping_preview
                        ? `${previewMappedCount} saved controls loaded from controls.json`
                        : `${previewChangeCount} pending control change${previewChangeCount === 1 ? '' : 's'} ready for review`}
                    </strong>
                    <em>
                      {previewState.target_file || 'config/mappings/controls.json'}
                      {previewWarnings.length ? ` | ${previewWarnings.length} warning(s)` : ''}
                      {previewErrors.length ? ` | ${previewErrors.length} error(s)` : ''}
                    </em>
                  </div>
                </div>
              )}
            </section>

          </main>


          {/* ── Chuck AI Sidebar (Slide-out Drawer) ── */}
          <div
            className={`chuck-sidebar-backdrop ${chatOpen ? 'chuck-sidebar-backdrop--visible' : ''}`}
            onClick={() => setChatOpen(false)}
          />
          <div className={`chuck-drawer ${chatOpen ? 'chuck-drawer--open' : ''}`}>
            <button
              type="button"
              className="chuck-drawer__close"
              onClick={() => setChatOpen(false)}
              aria-label="Close sidebar"
            >
              ✕
            </button>
            {handoffReady ? (
              <EngineeringBaySidebar
                persona={CHUCK_PERSONA}
                contextAssembler={chuckContextAssembler}
                initialMessages={initialChatMessages}
                micHandlers={chuckMicHandlers}
                onSendRef={chuckSendRef}
                onCapabilityAction={handleCapabilityAction}
                autoExecuteCapabilityAction={shouldAutoExecuteChuckCapability}
                onDiagnosticModeChange={setChuckDiagnosticModeActive}
                onModeChange={setTurnMode}
                onProposedFixFocus={handleProposedFixFocus}
              />
            ) : (
              <div role="status" aria-live="polite">Loading Dewey handoff...</div>
            )}
          </div>

        </div>{/* end chuck-layout */}




      </div >
    </div>
  );
}
