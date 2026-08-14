// TODO(console-wizard-v2): Extract this ~7100-line monolith into ~8 focused
// modules (persona+chat wiring, capability-action dispatch, Cemu lane,
// Dolphin lane, PCSX2 lane, generic emulator lanes, voice/STT plumbing,
// dashboard/tab orchestration). V1 keeps it in one file to avoid churning
// the working surface; the split is a V2 prerequisite for adding tests
// per lane.
import React, {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import './console-wizard.css';
import { EngineeringBaySidebar, ENGINEERING_BAY_EMPTY_CHAT_PLACEHOLDER } from '../_kit/EngineeringBaySidebar';
import '../_kit/EngineeringBaySidebar.css';
import { ExecutionCard } from '../controller/ExecutionCard';
import { assembleWizContext } from './wizContextAssembler';
import {
  isCapabilityStateFresh,
  normalizeWizMode,
  normalizeWizSessionAudience,
  resolveWizTemplate,
  WIZ_CAPABILITY_ACTION_TYPE,
  WIZ_CAPABILITY_REGISTRY,
  WIZ_EXECUTABLE_CONFIG_ACTIONS,
  WIZ_GAMEPAD_INPUT_TEST_CAPABILITY_ID,
  WIZ_GENERIC_PATCH_CAPABILITY_TO_EMULATOR,
  WIZ_PCSX2_CAPABILITY_ID,
  WIZ_STRUCTURED_CAPABILITY_TO_EMULATOR,
} from './wizCapabilityConstitution';
import { WIZ_CHIPS } from './wizChips';
import WizNavSidebar from './WizNavSidebar';
import { getGatewayUrl } from '../../services/gateway';
import { buildStandardHeaders } from '../../utils/identity';
import { generateCorrelationId } from '../../utils/network';
import { useProfileContext } from '../../context/ProfileContext';

const buildWizGreeting = () => (
  'Wiz online. I can help with handheld controllers, gamepads, and console emulator configuration.'
);

/** Wiz persona config for EngineeringBaySidebar.
 *  Console Wizard owns handheld/gamepad and console-emulator configuration, so
 *  this sidebar must use Wiz's own chat brain and voice instead of Chuck's. */
const WIZ_PERSONA = {
  id: 'wiz',
  name: 'WIZ',
  icon: '🧙',
  icon2: '🎮',
  accentColor: '#38bdf8',
  accentGlow: 'rgba(56,189,248,0.32)',
  scannerLabel: 'Configuring.',
  voiceProfile: 'wiz',
  sessionAudience: 'master_prep',
  chatEndpoint: '/api/local/wiz/chat',
  buildGreeting: buildWizGreeting,
  exitMessage: 'Wiz diagnosis mode is closed.',
  emptyHint: ENGINEERING_BAY_EMPTY_CHAT_PLACEHOLDER,
  chips: WIZ_CHIPS,
};
import DashboardTab from './DashboardTab';
import VisualDiffTab from './VisualDiffTab';
import ActivityLogTab from './ActivityLogTab';
import GamepadSetupOverlay from './GamepadSetupOverlay';
import CemuControllerProfileLane from './CemuControllerProfileLane';
import AutoConfigureSection from './AutoConfigureSection';
import { useWizardVoice } from './useWizardVoice';
import { useWizardGamepadDiagnostics } from './useWizardGamepadDiagnostics';
import { useCemuControllerProfile } from './useCemuControllerProfile';

/**
 * Console Wizard Panel - Backend Integration Update
 *
 * This panel was updated to align with the backend API contract defined in
 * backend/routers/console_wizard.py. Key changes:
 *
 * 1. Endpoint URLs updated to match backend routes:
 *    - /emulators/scan ? /emulators
 *    - /configs/preview + /configs/apply ? /generate-configs (with dry_run param)
 *    - /sync_from_chuck/preview + /sync_from_chuck/apply ? /sync-from-chuck
 *    - /restore/all ? /restore-all
 *    - /defaults/set ? /set-defaults
 *
 * 2. Preview/Apply pattern changed to dry_run parameter approach:
 *    - Preview: calls endpoint with dry_run=true
 *    - Apply: calls endpoint with dry_run=false
 *
 * 3. Chuck sync status monitoring is active:
 *    - Backend /status/chuck endpoint is implemented
 *    - Sync banner reflects backend Chuck mapping status
 *
 * 4. Response transformation added:
 *    - Backend returns {results: [...]} format
 *    - Frontend expects {emulators: [...], preview: {...}} format
 *    - Added normalizeEmulator() and inline transformations
 *
 * See: backend/services/console_wizard_manager.py for backend implementation
 */

/**
 * @typedef {Object} ConsoleWizardEmulator
 * @property {string} id
 * @property {string} displayName
 * @property {'retroarch_core' | 'standalone' | 'other'} type
 * @property {string[]} systems
 * @property {'INI' | 'XML' | 'JSON' | 'CFG' | 'PROPRIETARY'} configFormat
 * @property {string} inputNamingConvention
 * @property {'ok' | 'warning' | 'error'} status
 * @property {string} [statusReason]
 */

/**
 * @typedef {Object} EmulatorHealthEntry
 * @property {string} id
 * @property {'ok' | 'corrupted_config' | 'missing_config' | 'no_default_snapshot'} status
 * @property {string} [details]
 */

/**
 * @typedef {Object} ConsoleWizardHealth
 * @property {'healthy' | 'warning' | 'error'} status
 * @property {EmulatorHealthEntry[]} emulators
 */

/**
 * @typedef {Object} ConfigDiffFile
 * @property {string} relativePath
 * @property {'created' | 'modified' | 'deleted'} changeType
 * @property {string} [before]
 * @property {string} [after]
 */

/**
 * @typedef {Object} PreviewEmulatorEntry
 * @property {string} id
 * @property {string} displayName
 * @property {ConfigDiffFile[]} files
 */

/**
 * @typedef {Object} ConfigPreviewResult
 * @property {boolean} dryRun
 * @property {PreviewEmulatorEntry[]} emulators
 * @property {string} summary
 */

/**
 * @typedef {Object} ConfigApplyResult
 * @property {boolean} success
 * @property {ConfigPreviewResult} preview
 * @property {string} backupPath
 * @property {string} [logId]
 * @property {QuirkResult[]} quirks
 * @property {boolean} [requiresRestart]
 */

/**
 * @typedef {Object} QuirkResult
 * @property {string} quirkId
 * @property {string} emulatorId
 * @property {boolean} success
 * @property {'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'} severity
 * @property {string} userMessage
 * @property {string[]} [actionsTaken]
 * @property {string[]} [warnings]
 * @property {string[]} [errors]
 */

/**
 * @typedef {Object} ChuckSyncStatus
 * @property {string} currentMappingHash
 * @property {string | null} lastSyncedHash
 * @property {boolean} isOutOfSync
 */

const API_BASE = getGatewayUrl();
// Wiz's narration and sidebar chat both resolve server-side from the 'wiz'
// voice_profile. Do NOT hardcode a voice_id here or it overrides .env.
const DEFAULT_SCOPE = 'state';
const PREVIEW_SCOPE = 'state';  // Fixed: backend requires 'state' for dry_run=true
const MUTATION_SCOPE = 'config';
const DOLPHIN_GCPADNEW_APPLY_CONFIRMATION = 'APPLY DOLPHIN GCPADNEW';
const DOLPHIN_GCPADNEW_RESTORE_CONFIRMATION = 'RESTORE DOLPHIN GCPADNEW';
const PCSX2_KEYBOARD_APPLY_CONFIRMATION = 'APPLY PCSX2 KEYBOARD';
const PCSX2_KEYBOARD_RESTORE_CONFIRMATION = 'RESTORE PCSX2 KEYBOARD';
const PATH_LIKE_DISPLAY_PATTERN = /(?:[A-Za-z]:[\\/]|\\\\|^\/(?!api\/))/m;
const TENDENCIES_PROFILE_ID_PATTERN = /^[A-Za-z0-9_-]+$/;
const panelHeaders = (scope = DEFAULT_SCOPE) => buildStandardHeaders({
  panel: 'console-wizard',
  scope,
  extraHeaders: { 'Content-Type': 'application/json' },
});

const normalizeTendenciesProfileId = (value) => {
  const candidate = String(value || '').trim();
  return TENDENCIES_PROFILE_ID_PATTERN.test(candidate) ? candidate : 'default';
};

const loadOptionalJsonAsset = async (url) => {
  const response = await fetch(url, { cache: 'no-store' });
  if (!response.ok) {
    return null;
  }

  const contentType = (response.headers.get('content-type') || '').toLowerCase();
  if (!contentType.includes('application/json')) {
    console.debug('[ConsoleWizard] Optional JSON asset skipped', {
      url,
      status: response.status,
      contentType: contentType || 'none',
    });
    return null;
  }

  return response.json();
};

const safeControllerWizardDisplayText = (value, fallback = 'Request failed.') => {
  if (value === null || value === undefined) return fallback;
  const text = typeof value === 'string' ? value : String(value);
  if (!text.trim()) return fallback;
  if (PATH_LIKE_DISPLAY_PATTERN.test(text)) return 'Request failed with a path-containing backend response hidden by the safety UI.';
  return text.trim();
};

const PANEL_STATUS_META = {
  healthy: { label: 'Healthy', tone: 'status-healthy' },
  warning: { label: 'Warnings', tone: 'status-warning' },
  error: { label: 'Errors', tone: 'status-error' },
};

const ENDPOINTS = {
  emulators: '/api/local/console_wizard/emulators',
  generateConfigs: '/api/local/console_wizard/generate-configs',
  syncFromChuck: '/api/local/console_wizard/sync-from-chuck',
  dolphinGcpadNewPreview: '/api/local/console_wizard/dolphin/gcpadnew/preview',
  dolphinGcpadNewApply: '/api/local/console_wizard/dolphin/gcpadnew/apply',
  dolphinGcpadNewRestore: '/api/local/console_wizard/dolphin/gcpadnew/restore',
  pcsx2KeyboardPreview: '/api/local/console_wizard/pcsx2/keyboard/preview',
  pcsx2KeyboardApply: '/api/local/console_wizard/pcsx2/keyboard/apply',
  pcsx2KeyboardRestore: '/api/local/console_wizard/pcsx2/keyboard/restore',
  yuzuControllerConfigPreview: '/api/local/console_wizard/controller-config-preview/yuzu',
  citraControllerConfigPreview: '/api/local/console_wizard/controller-config-preview/citra',
  xeniaControllerConfigPreview: '/api/local/console_wizard/controller-config-preview/xenia',
  vita3kControllerConfigPreview: '/api/local/console_wizard/controller-config-preview/vita3k',
  flycastControllerConfigPreview: '/api/local/console_wizard/controller-config-preview/flycast_dreamcast',
  rpcs3ControllerConfigPreview: '/api/local/console_wizard/controller-config-preview/rpcs3',
  ppssppControllerConfigPreview: '/api/local/console_wizard/controller-config-preview/ppsspp',
  duckstationControllerConfigPreview: '/api/local/console_wizard/controller-config-preview/duckstation',
  redreamControllerConfigPreview: '/api/local/console_wizard/controller-config-preview/redream',
  wizardGenericPreview: '/api/local/console_wizard/controller-config-preview',
  cemuControllerProfilePreview: '/api/local/console_wizard/cemu/controller-profile/preview',
  cemuControllerProfileBackupsList: '/api/local/console_wizard/cemu/controller-profile/backups/list',
  cemuControllerProfileBackupsCreate: '/api/local/console_wizard/cemu/controller-profile/backups/create',
  cemuControllerProfileProposedConfig: '/api/local/console_wizard/cemu/controller-profile/proposed-config',
  cemuControllerProfileApplyPlan: '/api/local/console_wizard/cemu/controller-profile/apply-plan',
  cemuControllerProfileApply: '/api/local/console_wizard/cemu/controller-profile/apply',
  cemuControllerProfileRestore: '/api/local/console_wizard/cemu/controller-profile/restore',
  wizardGenericApply: '/api/local/console_wizard/controller-config-apply',
  wizardGenericRestore: '/api/local/console_wizard/controller-config-restore',
  setDefaults: '/api/local/console_wizard/set-defaults',
  restoreAll: '/api/local/console_wizard/restore-all',
  health: '/api/local/console_wizard/health',
  devices: '/api/local/console_wizard/devices',
  controllers: '/api/local/console_wizard/controllers/all',
  profiles: '/api/local/console/profiles',
  wizardCabinetExclusions: '/api/local/console/gamepad/cabinet-exclusions',
};

const STATUS_LABELS = {
  ok: 'OK',
  warning: 'Warn',
  error: 'Error',
};

const DETAIL_TABS = [
  { id: 'summary', label: 'Summary' },
  { id: 'preview', label: 'Preview' },
  { id: 'quirks', label: 'Quirks' },
];

const severityTone = {
  LOW: 'quirk-low',
  MEDIUM: 'quirk-medium',
  HIGH: 'quirk-high',
  CRITICAL: 'quirk-critical',
};

const statusAttention = new Set(['warning', 'error']);
const healthAttention = new Set([
  'corrupted_config',
  'missing_config',
  'modified',
  'no_default_snapshot',
]);

const describeHealth = (entry) => {
  if (!entry) return 'No issues detected for this emulator.';
  if (entry.details) return entry.details;
  switch (entry.status) {
    case 'modified':
      return 'Wizard snapshot drift detected. Preview and repair recommended.';
    case 'corrupted_config':
      return 'Wizard snapshot appears corrupted. Preview and repair recommended.';
    case 'missing_config':
      return 'Wizard snapshot missing. Console Wizard can preview downstream impact from Chuck mapping.';
    case 'no_default_snapshot':
      return 'No default Wizard snapshot on record. Create one after snapshots look good.';
    case 'ok':
    default:
      return 'Healthy. No drift from the last Wizard snapshot.';
  }
};

const relativeTime = (iso) => {
  if (!iso) return null;
  const then = new Date(iso).getTime();
  const diff = Date.now() - then;
  if (Number.isNaN(diff) || diff < 0) return null;
  const minutes = Math.floor(diff / 60000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} hr${hours > 1 ? 's' : ''} ago`;
  const days = Math.floor(hours / 24);
  return `${days} day${days > 1 ? 's' : ''} ago`;
};

const previewCounts = (preview) => {
  const emulatorCount = preview?.emulators?.length ?? 0;
  const fileCount =
    preview?.emulators?.reduce(
      (total, entry) => total + (entry.files?.length ?? 0),
      0,
    ) ?? 0;
  return { emulatorCount, fileCount };
};

const summarizeUnifiedDiff = (diffText) => {
  if (!diffText) {
    return { additions: 0, removals: 0 };
  }

  return diffText.split(/\r?\n/).reduce(
    (stats, line) => {
      if (line.startsWith('+++') || line.startsWith('---')) {
        return stats;
      }
      if (line.startsWith('+')) {
        stats.additions += 1;
      } else if (line.startsWith('-')) {
        stats.removals += 1;
      }
      return stats;
    },
    { additions: 0, removals: 0 },
  );
};

const getDolphinRollbackReference = (applyRouteResult = null) =>
  applyRouteResult?.rollback_reference
  || applyRouteResult?.apply?.rollback
  || null;

const getDolphinWriteCompleted = (applyRouteResult = null) =>
  Boolean(applyRouteResult?.write_completed ?? applyRouteResult?.apply?.write_completed);

const getDolphinRestoreRollbackReference = (restoreRouteResult = null) =>
  restoreRouteResult?.rollback_reference
  || restoreRouteResult?.restore?.rollback
  || null;

const getDolphinRestoreWriteCompleted = (restoreRouteResult = null) =>
  Boolean(restoreRouteResult?.write_completed ?? restoreRouteResult?.restore?.write_completed);

const getPCSX2BackupReference = (applyRouteResult = null) => {
  const backup = applyRouteResult?.backup || applyRouteResult?.apply?.backup || null;
  if (!backup?.backup_path || !backup?.backup_metadata_path) return null;
  return {
    targetPath: backup.target_relative_path || applyRouteResult?.target_relative_path || null,
    backupPath: backup.backup_path,
    backupMetadataPath: backup.backup_metadata_path,
  };
};

const getPCSX2WriteCompleted = (routeResult = null, action = 'apply') =>
  Boolean(routeResult?.write_completed ?? routeResult?.[action]?.write_completed);

const formatSystems = (systems) =>
  systems?.length ? systems.join(', ') : 'None';

const safeJoin = (list) => (list?.length ? list.join(', ') : 'None');

const CUSTOMER_HIDDEN_EMULATOR_TERMS = [];
const BACKEND_DOMAIN_CLASSIFICATIONS = new Set([
  'live',
  'snapshot_only',
  'preview_only',
  'deferred',
  'excluded',
  'unsupported/dead',
]);
const CHUCK_OWNED_EMULATOR_IDS = new Set([
  'mame',
  'mame_gamepad',
  'model2',
  'supermodel',
  'demul',
  'flycast',
  'hypseus',
  'daphne',
  'daffy',
]);
const WIZARD_HANDHELD_EMULATOR_IDS = new Set([
  'retroarch',
  'dolphin',
  'cemu',
  'pcsx2',
  'rpcs3',
  'redream',
  'duckstation',
  'ppsspp',
  'yuzu',
]);
// Emulators deferred from the default Wizard dashboard view.
// These have no active game library on the cabinet.
const WIZARD_DEFERRED_EMULATOR_IDS = new Set([
  'retroarch_gamepad',
  'vita3k',   // No Vita games on cabinet.
  'xenia',    // No Xbox 360 games on cabinet.
]);
const getEmulatorId = (entry = {}) =>
  String(entry.id || entry.emulator || entry.type || '').toLowerCase();

const getBackendDomainClassification = (entry = {}) => {
  const classification = String(entry.classification || entry.domain_classification || '').toLowerCase();
  return BACKEND_DOMAIN_CLASSIFICATIONS.has(classification) ? classification : '';
};

const getExplicitDefaultVisibility = (entry = {}) => {
  const rawVisibility = entry.visibility || {};
  const value = entry.default_visible_in_wizard
    ?? entry.defaultVisibleInWizard
    ?? rawVisibility.default_visible_in_wizard
    ?? rawVisibility.defaultVisibleInWizard;
  return typeof value === 'boolean' ? value : null;
};

const isCustomerVisibleEmulator = (entry = {}) => {
  if (getBackendDomainClassification(entry)) return true;
  const values = [
    entry.id,
    entry.type,
    entry.name,
    entry.displayName,
    entry.emulator,
    entry.target_file,
    entry.snapshot_file,
    entry.real_config_file,
  ];
  const haystack = values
    .filter(Boolean)
    .map((value) => String(value).toLowerCase())
    .join(' ');
  return !CUSTOMER_HIDDEN_EMULATOR_TERMS.some((term) => haystack.includes(term));
};

const isChuckOwnedEmulator = (entry = {}) =>
  CHUCK_OWNED_EMULATOR_IDS.has(getEmulatorId(entry));

const isWizardDeferredEmulator = (entry = {}) =>
  WIZARD_DEFERRED_EMULATOR_IDS.has(getEmulatorId(entry));

const isDefaultWizardDomain = (entry = {}) => {
  if (isWizardDeferredEmulator(entry)) return false;

  const explicitVisibility = getExplicitDefaultVisibility(entry);
  if (explicitVisibility !== null) return explicitVisibility;

  const classification = getBackendDomainClassification(entry);
  const ownership = String(entry.ownership || entry.ownershipLane || entry.ownership_lane || '').toLowerCase();
  if (!isCustomerVisibleEmulator(entry)) return false;
  if (isChuckOwnedEmulator(entry) || ownership.includes('chuck') || ownership === 'chuck_arcade') return false;
  if (['deferred', 'excluded', 'unsupported/dead'].includes(classification)) return false;
  return WIZARD_HANDHELD_EMULATOR_IDS.has(getEmulatorId(entry));
};

const isWizardHandheldEmulator = isDefaultWizardDomain;

const getOwnershipForEmulator = (entry = {}) => {
  if (entry.ownership) return String(entry.ownership).replaceAll('_', '-');
  const classification = getBackendDomainClassification(entry);
  if (classification === 'excluded' || classification === 'unsupported/dead') return classification;
  if (classification === 'deferred') return 'deferred';
  if (!isCustomerVisibleEmulator(entry)) return 'hidden';
  if (isChuckOwnedEmulator(entry)) return 'controller-chuck';
  if (isWizardDeferredEmulator(entry)) return 'deferred';
  if (isWizardHandheldEmulator(entry)) return 'controller-wizard';
  return 'deferred';
};

const WIZARD_MAPPING_SOURCE_FALLBACK = {
  mapping_source: 'Cabinet/Chuck controls.json',
  mapping_source_path: 'config/mappings/controls.json',
  uses_gamepad_preferences: false,
  gamepad_preferences_path: '.aa/state/controller/gamepad_preferences.json',
  sync_signature_refreshed: false,
};

const ARCADE_ENCODER_DEVICE_PATTERN =
  /(?:arcade[_\s-]?encoder|keyboard[_\s-]?encoder|pactotech|ipac|i-pac|ultimarc|encoder board)/i;
const LED_CONTROLLER_DEVICE_PATTERN =
  /(?:led[_\s-]?controller|led[_\s-]?blinky|led-wiz|ledwiz|fafa[:_ -]?00f[0-7])/i;

const isLightingControllerScanDevice = (device = {}) => {
  const role = String(device.suggested_role || device.role || device.type || '').toLowerCase();
  const domain = String(device.controller_domain || '').toLowerCase();
  const explicitClass = String(device.device_class || device.deviceClass || '').toLowerCase();
  const vidPid = String(device.vid_pid || `${device.vid || ''}:${device.pid || ''}`).toLowerCase();
  const text = [
    role,
    domain,
    explicitClass,
    device.product,
    device.name,
    device.manufacturer,
    device.interface,
    vidPid,
  ].filter(Boolean).join(' ');
  return role === 'led_controller'
    || domain === 'led_blinky'
    || explicitClass === 'led_controller'
    || LED_CONTROLLER_DEVICE_PATTERN.test(text);
};

const isWizardGamepadScanDevice = (device = {}) => {
  if (isLightingControllerScanDevice(device)) return false;
  if (device.selectable_by_wizard === false) return false;
  const role = String(device.suggested_role || device.role || device.type || '').trim();
  const domain = String(device.controller_domain || '').toLowerCase();
  if (domain && domain !== 'controller_wizard') return false;
  const text = [
    role,
    device.product,
    device.name,
    device.manufacturer,
    device.interface,
    device.device_class,
  ].filter(Boolean).join(' ');
  if (role.toLowerCase() === 'arcade_encoder' || ARCADE_ENCODER_DEVICE_PATTERN.test(text)) {
    return false;
  }
  return (
    role.toLowerCase().includes('gamepad')
    || role.toLowerCase().includes('controller')
    || Boolean(device.xinput)
    || /(?:gamepad|controller|xinput|dualshock|8bitdo|switch pro)/i.test(text)
    || Number(device.num_buttons || device.button_count || 0) > 0
  );
};

const getWizardControllerDeviceClass = (device = {}) => {
  const explicitClass = String(device.device_class || device.deviceClass || '').toLowerCase();
  if (isLightingControllerScanDevice(device)) return 'led_controller';
  if (explicitClass) return explicitClass;
  if (!isWizardGamepadScanDevice(device) && ARCADE_ENCODER_DEVICE_PATTERN.test([
    device.suggested_role,
    device.role,
    device.type,
    device.product,
    device.name,
    device.manufacturer,
    device.interface,
  ].filter(Boolean).join(' '))) {
    return 'arcade_encoder';
  }
  if (isWizardGamepadScanDevice(device)) return 'console_gamepad';
  return 'unknown';
};

const normalizeWizardGamepadScanDevice = (device = {}) => ({
  ...device,
  id: device.device_id || device.id || device.name || device.product || '',
  device_id: device.device_id || device.id || '',
  name: device.product || device.name || 'Unknown gamepad',
  manufacturer: device.manufacturer || device.vendor || device.interface || 'Unknown',
  button_count: Number(device.button_count || device.num_buttons || 0),
  has_profile: Boolean(device.has_profile || device.xinput || device.suggested_role === 'gamepad'),
});

const normalizeWizardControllerScanDevice = (device = {}) => {
  const hint = device.hint || {};
  const deviceClass = getWizardControllerDeviceClass(device);
  const buttonCount = Number(device.button_count || device.num_buttons || 0);
  return {
    ...device,
    id: device.device_id || device.id || device.vid_pid || device.name || device.product || '',
    device_id: device.device_id || device.id || '',
    name: device.name || hint.product_name || device.product || 'Unknown controller',
    manufacturer: device.manufacturer || device.vendor || hint.vendor || 'Unknown',
    button_count: buttonCount,
    device_class: deviceClass,
    has_profile: Boolean(
      deviceClass === 'console_gamepad'
      && (device.has_profile || device.xinput || device.suggested_role === 'gamepad')
    ),
  };
};

const WIZARD_BOUNDARY_ACTION_NOTE =
  'This belongs in Controller Chuck or the dedicated Wizard configure flow. Controller Wizard will not queue it as a proposed fix.';
const CHUCK_SOURCE_REVIEW_LABEL = 'Preview from Chuck Mapping';
const CHUCK_SOURCE_REVIEW_REASON =
  'Chuck owns cabinet control truth. Wizard applies only reviewed console-emulator output files through the ExecutionCard.';

const WIZARD_BLOCKED_ACTION_ENDPOINTS = new Set();
const WIZ_WRITE_ACTIONS = new Set(['apply', 'restore']);
const WIZ_EXECUTABLE_ACTIONS = new Set(WIZ_EXECUTABLE_CONFIG_ACTIONS);
const WIZ_GENERIC_CAPABILITY_LABELS = {
  retroarch: 'RetroArch',
  rpcs3: 'RPCS3',
  redream: 'Redream',
  duckstation: 'DuckStation',
  ppsspp: 'PPSSPP',
  yuzu: 'Yuzu',
  xenia: 'Xenia',
  vita3k: 'Vita3K',
};

const getWizardCapabilityPatch = (action = {}) => {
  const patch =
    action.patch
    || action.payload?.patch
    || action.params?.patch
    || action.arguments?.patch
    || null;
  if (!patch || typeof patch !== 'object' || Array.isArray(patch)) return null;
  const entries = Object.entries(patch)
    .map(([key, value]) => [String(key || '').trim(), typeof value === 'string' ? value.trim() : value])
    .filter(([key]) => Boolean(key));
  if (!entries.length) return null;
  return Object.fromEntries(entries);
};

const isCabinetMappingSource = (mappingSource = {}) => {
  const source = String(mappingSource.mapping_source || '').toLowerCase();
  const sourcePath = String(mappingSource.mapping_source_path || '').toLowerCase();
  return (
    source.includes('chuck')
    || source.includes('cabinet')
    || sourcePath.includes('config/mappings/controls.json')
    || mappingSource.uses_gamepad_preferences === false
  );
};

const getPreviewReadOnlyState = (preview = null) => {
  if (!preview) {
    return { isReadOnly: false, label: '', reason: '' };
  }
  const mappingSource = preview.mappingSource || WIZARD_MAPPING_SOURCE_FALLBACK;
  const isReadOnly = false;
  const isCabinetSource = isCabinetMappingSource(mappingSource);
  return {
    isReadOnly,
    label: isCabinetSource ? CHUCK_SOURCE_REVIEW_LABEL : '',
    reason: isCabinetSource ? CHUCK_SOURCE_REVIEW_REASON : '',
  };
};

const filterWizardEngineeringBayAction = (action = {}, meta = {}) => {
  if (action?.type === WIZ_CAPABILITY_ACTION_TYPE) {
    const capabilityId = String(action.capabilityId || '').trim();
    const capability = WIZ_CAPABILITY_REGISTRY[capabilityId];
    const actionName = String(action.action || '').trim().toLowerCase();
    const actionPolicy = capability?.actions?.[actionName] || null;
    const mode = normalizeWizMode(action.mode || meta.mode);
    const sessionAudience = normalizeWizSessionAudience(
      action.sessionAudience || meta.sessionAudience,
      'master_prep',
    );
    if (!capability) {
      return { ok: false, message: 'That capability is not registered for Wiz.' };
    }
    if (!actionPolicy) {
      return { ok: false, message: 'That action is not available for this Wiz capability.' };
    }
    if (WIZ_EXECUTABLE_ACTIONS.has(actionName) && mode === 'voice') {
      return {
        ok: false,
        message: resolveWizTemplate('voice_mode_write_request', {
          mode: 'voice',
          sessionAudience,
        }),
      };
    }
    if (WIZ_WRITE_ACTIONS.has(actionName) && capability.access !== 'writable') {
      return {
        ok: false,
        message: resolveWizTemplate('backend_rejected_voice_write', {
          mode,
          sessionAudience,
        }),
      };
    }
    return {
      ok: true,
      action: {
        ...action,
        capabilityId,
        action: actionName,
        mode,
        sessionAudience,
        display: action.display || action.description || `${capability.name}: ${actionName}`,
      },
    };
  }

  const endpoint = typeof action.endpoint === 'string' ? action.endpoint.trim() : '';
  const actionText = [
    action.description,
    action.display,
    action.title,
    action.label,
  ]
    .filter(Boolean)
    .join(' ')
    .toLowerCase();

  if (endpoint.startsWith('/api/local/controller/')) {
    return { ok: false, message: WIZARD_BOUNDARY_ACTION_NOTE };
  }

  if (WIZARD_BLOCKED_ACTION_ENDPOINTS.has(endpoint)) {
    return { ok: false, message: WIZARD_BOUNDARY_ACTION_NOTE };
  }

  if (endpoint.startsWith('/api/local/console_wizard/')) {
    return { ok: true };
  }

  if (
    actionText.includes('cabinet/chuck')
    || actionText.includes('controller chuck')
    || actionText.includes('controls.json')
    || actionText.includes('cabinet mapping')
    || actionText.includes('control-panel mapping')
  ) {
    return { ok: false, message: WIZARD_BOUNDARY_ACTION_NOTE };
  }

  return { ok: true };
};

const getMappingSourceMeta = (response = {}) => ({
  ...WIZARD_MAPPING_SOURCE_FALLBACK,
  mapping_source: response.mapping_source || WIZARD_MAPPING_SOURCE_FALLBACK.mapping_source,
  mapping_source_path: response.mapping_source_path || WIZARD_MAPPING_SOURCE_FALLBACK.mapping_source_path,
  uses_gamepad_preferences: Boolean(response.uses_gamepad_preferences),
  gamepad_preferences_path: response.gamepad_preferences_path || WIZARD_MAPPING_SOURCE_FALLBACK.gamepad_preferences_path,
  sync_signature_refreshed: Boolean(response.sync_signature_refreshed),
});

const uniqueList = (items) => Array.from(new Set((items || []).filter(Boolean)));

const summarizeGenerateConfigResponse = (response = {}) => {
  const visibleResults = (response.results || []).filter(isCustomerVisibleEmulator);
  const results = visibleResults.filter(isWizardHandheldEmulator);
  const chuckOwnedResults = visibleResults.filter(isChuckOwnedEmulator);
  const deferredResults = visibleResults.filter(isWizardDeferredEmulator);
  const snapshotWritten = results.filter((entry) =>
    (entry.snapshot_status || entry.status) === 'written',
  );
  const liveWritten = results.filter((entry) => entry.real_config_status === 'written');
  const liveNotWritten = results
    .filter((entry) => entry.real_config_status && entry.real_config_status !== 'written')
    .map((entry) => ({
      emulator: entry.emulator,
      status: entry.real_config_status,
      file: entry.real_config_file,
      reason: entry.real_config_reason || 'live emulator config was not written',
    }));
  return {
    ...getMappingSourceMeta(response),
    totalResults: results.length,
    writtenEmulators: snapshotWritten.map((entry) => entry.emulator).filter(Boolean),
    snapshotFiles: uniqueList(
      snapshotWritten.map((entry) => entry.snapshot_file || entry.target_file),
    ),
    realEmulatorFiles: uniqueList(
      liveWritten.map((entry) => entry.real_config_file),
    ),
    liveConfigResults: results.map((entry) => ({
      emulator: entry.emulator,
      snapshotStatus: entry.snapshot_status || entry.status || 'unknown',
      snapshotFile: entry.snapshot_file || entry.target_file,
      realConfigStatus: entry.real_config_status || 'unknown',
      realConfigFile: entry.real_config_file,
      realConfigReason: entry.real_config_reason,
    })),
    liveConfigIssues: liveNotWritten,
    chuckOwnedExcluded: uniqueList(chuckOwnedResults.map((entry) => entry.emulator || entry.id)),
    deferredExcluded: uniqueList(deferredResults.map((entry) => entry.emulator || entry.id)),
    skipped: results
      .filter((entry) => entry.status === 'skipped')
      .map((entry) => ({
        emulator: entry.emulator,
        reason: entry.reason || 'skipped',
      })),
  };
};

const normalizeControllerConfig = (backendEmu = {}) => {
  const raw = backendEmu.controller_config || backendEmu.controllerConfig || {};
  const pathHints = raw.path_hints
    || raw.pathHints
    || backendEmu.controller_config_path_hints
    || backendEmu.controllerConfigPathHints
    || [];
  const normalizedPathHints = Array.isArray(pathHints)
    ? pathHints.filter(Boolean).map((hint) => String(hint))
    : [];
  const fallbackPath = backendEmu.config_path || backendEmu.configPath || backendEmu.path_hint;
  const pathResolution = raw.path_resolution
    || raw.pathResolution
    || backendEmu.controller_config_path_resolution
    || backendEmu.controllerConfigPathResolution
    || null;

  return {
    installPathSource: raw.install_path_source
      || raw.installPathSource
      || backendEmu.install_path_source
      || backendEmu.installPathSource
      || 'unknown',
    pathSource: raw.controller_config_path_source
      || raw.controllerConfigPathSource
      || backendEmu.controller_config_path_source
      || backendEmu.controllerConfigPathSource
      || 'unknown',
    scope: raw.config_scope
      || raw.configScope
      || backendEmu.controller_config_scope
      || backendEmu.controllerConfigScope
      || 'unknown',
    pathHints: normalizedPathHints,
    pathHint: normalizedPathHints[0] || fallbackPath || '',
    readSupport: Boolean(raw.read_support ?? raw.readSupport ?? backendEmu.controller_config_read_support ?? backendEmu.controllerConfigReadSupport),
    previewSupport: Boolean(raw.preview_support ?? raw.previewSupport ?? backendEmu.controller_config_preview_support ?? backendEmu.controllerConfigPreviewSupport),
    writeSupport: Boolean(raw.write_support ?? raw.writeSupport ?? backendEmu.controller_config_write_support ?? backendEmu.controllerConfigWriteSupport),
    actionable: Boolean(raw.actionable ?? raw.actionableConfig ?? backendEmu.controller_config_actionable ?? backendEmu.controllerConfigActionable),
    reason: raw.reason || backendEmu.controller_config_reason || backendEmu.controllerConfigReason || backendEmu.reason || '',
    pathResolution,
  };
};

const normalizeRendererMetadata = (backendEmu = {}) => {
  const raw = backendEmu.renderer || {};

  return {
    hasEmulatorShapedRenderer: Boolean(
      raw.has_emulator_shaped_renderer ?? raw.hasEmulatorShapedRenderer,
    ),
    emulatorShape: raw.emulator_shape ?? raw.emulatorShape ?? null,
    liveConfigSyntax: raw.live_config_syntax ?? raw.liveConfigSyntax ?? null,
    liveWriteAuthority: raw.live_write_authority ?? raw.liveWriteAuthority ?? 'none',
  };
};

const normalizeVisibilityMetadata = (backendEmu = {}) => {
  const raw = backendEmu.visibility || {};
  return {
    ownershipLane: backendEmu.ownership_lane
      || backendEmu.ownershipLane
      || raw.ownership_lane
      || raw.ownershipLane
      || 'audit_only',
    defaultVisibleInWizard: Boolean(
      backendEmu.default_visible_in_wizard
        ?? backendEmu.defaultVisibleInWizard
        ?? raw.default_visible_in_wizard
        ?? raw.defaultVisibleInWizard,
    ),
    operatorActionable: Boolean(
      backendEmu.operator_actionable
        ?? backendEmu.operatorActionable
        ?? raw.operator_actionable
        ?? raw.operatorActionable,
    ),
    hiddenReason: backendEmu.hidden_reason
      || backendEmu.hiddenReason
      || raw.hidden_reason
      || raw.hiddenReason
      || '',
    exclusionReason: backendEmu.exclusion_reason
      || backendEmu.exclusionReason
      || raw.exclusion_reason
      || raw.exclusionReason
      || '',
  };
};

const normalizeCapability = (backendEmu = {}) => {
  const raw = backendEmu.capability || {};
  const diagnosticDetails = raw.diagnostic_details || raw.diagnosticDetails || {};

  return {
    id: raw.id || backendEmu.id || backendEmu.emulator || '',
    detected: Boolean(raw.detected ?? backendEmu.discovered),
    ownership: raw.ownership || backendEmu.ownership || '',
    ownershipLane: raw.ownership_lane || raw.ownershipLane || backendEmu.ownership_lane || backendEmu.ownershipLane || '',
    laneStatus: raw.lane_status || raw.laneStatus || backendEmu.lane_status || backendEmu.laneStatus || '',
    classification: raw.classification || backendEmu.classification || '',
    format: raw.format || backendEmu.config_format || backendEmu.configFormat || 'unknown',
    configPathStatus: raw.config_path_status || raw.configPathStatus || backendEmu.config_path_status || backendEmu.configPathStatus || '',
    configPath: raw.config_path || raw.configPath || backendEmu.config_path || backendEmu.configPath || '',
    readStatus: raw.read_status || raw.readStatus || backendEmu.read_status || backendEmu.readStatus || '',
    previewStatus: raw.preview_status || raw.previewStatus || backendEmu.preview_status || backendEmu.previewStatus || '',
    applyStatus: raw.apply_status || raw.applyStatus || backendEmu.apply_status || backendEmu.applyStatus || '',
    restoreStatus: raw.restore_status || raw.restoreStatus || backendEmu.restore_status || backendEmu.restoreStatus || '',
    snapshotStatus: raw.snapshot_status || raw.snapshotStatus || '',
    liveConfigStatus: raw.live_config_status || raw.liveConfigStatus || '',
    reason: raw.reason || backendEmu.capability_reason || backendEmu.capabilityReason || '',
    standardMessage: raw.standard_message || raw.standardMessage || '',
    diagnosticDetails,
  };
};

/**
 * Transform backend emulator data to match frontend expectations
 */
const normalizeEmulator = (backendEmu) => {
  const controllerConfig = normalizeControllerConfig(backendEmu);
  const visibility = normalizeVisibilityMetadata(backendEmu);
  const capability = normalizeCapability(backendEmu);

  return {
    id: backendEmu.id,
    displayName: backendEmu.name || backendEmu.displayName || backendEmu.id,
    type: backendEmu.type || 'other',
    classification: getBackendDomainClassification(backendEmu),
    classificationReason: backendEmu.reason || backendEmu.classification_reason,
    systems: backendEmu.systems || [],
    configFormat: backendEmu.config_format || backendEmu.configFormat || 'UNKNOWN',
    inputNamingConvention: backendEmu.input_naming_convention || backendEmu.inputNamingConvention || 'Unknown',
    status: backendEmu.status || 'ok',
    statusReason: backendEmu.status_reason || backendEmu.statusReason,
    ownership: backendEmu.ownership || getOwnershipForEmulator(backendEmu),
    ownershipLane: visibility.ownershipLane,
    defaultVisibleInWizard: visibility.defaultVisibleInWizard,
    operatorActionable: visibility.operatorActionable,
    hiddenReason: visibility.hiddenReason,
    exclusionReason: visibility.exclusionReason,
    liveWriteEnabled: Boolean(backendEmu.live_write_enabled ?? backendEmu.liveWriteEnabled),
    snapshotEnabled: Boolean(backendEmu.snapshot_enabled ?? backendEmu.snapshotEnabled),
    previewEnabled: Boolean(backendEmu.preview_enabled ?? backendEmu.previewEnabled),
    installPath: backendEmu.install_path || backendEmu.installPath,
    installPathHints: backendEmu.install_path_hints || backendEmu.installPathHints || [],
    configPath: backendEmu.config_path || backendEmu.configPath || backendEmu.path_hint,
    configPathHints: backendEmu.config_path_hints || backendEmu.configPathHints || [],
    pathHint: backendEmu.path_hint,
    controllerConfig,
    capability,
    laneStatus: capability.laneStatus,
    configPathStatus: capability.configPathStatus,
    readStatus: capability.readStatus,
    previewStatus: capability.previewStatus,
    applyStatus: capability.applyStatus,
    restoreStatus: capability.restoreStatus,
    capabilityReason: capability.reason,
    standardCapabilityMessage: capability.standardMessage,
    renderer: normalizeRendererMetadata(backendEmu),
    controllerConfigPathHint: controllerConfig.pathHint,
    controllerConfigScope: controllerConfig.scope,
    controllerConfigReadSupport: controllerConfig.readSupport,
    controllerConfigPreviewSupport: controllerConfig.previewSupport,
    controllerConfigWriteSupport: controllerConfig.writeSupport,
    controllerConfigActionable: controllerConfig.actionable,
    controllerConfigReason: controllerConfig.reason,
    realConfigStatus: backendEmu.real_config_status || backendEmu.realConfigStatus || backendEmu.live_config_status || backendEmu.liveConfigStatus || '',
    realConfigFile: backendEmu.real_config_file || backendEmu.realConfigFile || backendEmu.live_config_file || backendEmu.liveConfigFile || '',
    realConfigReason: backendEmu.real_config_reason || backendEmu.realConfigReason || backendEmu.reason || '',
  };
};

export default function ConsoleWizardPanel() {
  const { profile: activeProfile } = useProfileContext();
  const activeUserProfileId = useMemo(() => {
    const fallbackId = typeof window !== 'undefined'
      ? (window?.AA_PROFILE_ID || window.localStorage?.getItem('aa_profile_id') || 'guest')
      : 'guest';
    return normalizeTendenciesProfileId(activeProfile?.userId || fallbackId || 'guest');
  }, [activeProfile?.userId]);
  const activeUserDisplayName = activeProfile?.displayName || activeUserProfileId || 'Guest';
  const [emulators, setEmulators] = useState([]);
  const [auditEmulators, setAuditEmulators] = useState([]);
  const [health, setHealth] = useState(/** @type {ConsoleWizardHealth | null} */(null));
  const [healthUnavailable, setHealthUnavailable] = useState(false);
  const [healthMessage, setHealthMessage] = useState(null);
  const [chuckStatus, setChuckStatus] =
    useState(/** @type {ChuckSyncStatus | null} */(null));
  const [selectedEmulatorId, setSelectedEmulatorId] = useState(null);
  const [detailsTab, setDetailsTab] = useState('summary');
  const [statusFilter, setStatusFilter] = useState('all');
  const [initialLoading, setInitialLoading] = useState(true);
  const [scanInFlight, setScanInFlight] = useState(false);
  const [panelError, setPanelError] = useState(null);
  const [previewResult, setPreviewResult] =
    useState(/** @type {ConfigPreviewResult | null} */(null));
  const [previewModalOpen, setPreviewModalOpen] = useState(false);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState(null);
  const previewRequestRef = useRef(/** @type {Record<string, unknown> | null} */(null));
  const previewContextRef = useRef('configs');
  const wizardGenericPreviewTokensRef = useRef({});
  const [applyInFlight, setApplyInFlight] = useState(false);
  const [pendingExecution, setPendingExecution] = useState(null);
  const [quirkResults, setQuirkResults] =
    useState(/** @type {QuirkResult[]} */([]));
  const [requiresRestart, setRequiresRestart] = useState(false);
  const [restoringEmulatorId, setRestoringEmulatorId] = useState(null);
  const [restoringAll, setRestoringAll] = useState(false);
  const [settingDefaults, setSettingDefaults] = useState(false);
  const [toast, setToast] = useState(null);
  const toastTimerRef = useRef(/** @type {ReturnType<typeof setTimeout> | null} */(null));
  const [lastActions, setLastActions] = useState({});
  const [tendenciesData, setTendenciesData] = useState(null);
  const [tendenciesProfileId, setTendenciesProfileId] = useState(null);
  const tableRef = useRef(null);
  const [devErrorDetails, setDevErrorDetails] = useState(null);
  const [activeNav, setActiveNav] = useState('dashboard');
  const [activityLogs, setActivityLogs] = useState([]);
  const [chatOpen, setChatOpen] = useState(false);
  const [chatInitialMessages, setChatInitialMessages] = useState([]);
  const [handoffReady, setHandoffReady] = useState(false);
  const handoffProcessedRef = useRef(null); // Track last processed handoff context
  const [backendDisconnected, setBackendDisconnected] = useState(false);
  const [backendDisconnectMessage, setBackendDisconnectMessage] = useState('');
  const [chuckMappingMissing, setChuckMappingMissing] = useState(false);
  // TODO(console-wizard-v2): wire the UI toggle (chat/diagnostic switch),
  // the STT path, and an intent classifier that flips this flag automatically
  // when the voice request matches diagnostic patterns. V1 keeps the state
  // private to the panel; the toggle and the inbound classifier are V2.
  const [wizDiagnosticModeActive, setWizDiagnosticModeActive] = useState(false);
  const [dolphinPreviewLoading, setDolphinPreviewLoading] = useState(false);
  const [dolphinPreviewState, setDolphinPreviewState] = useState({
    status: 'idle',
    result: null,
    error: null,
    correlationId: null,
    desiredBindingsBySection: null,
    desiredBindingsText: '',
  });
  const [dolphinApplyLoading, setDolphinApplyLoading] = useState(false);
  const [dolphinApplyState, setDolphinApplyState] = useState({
    status: 'idle',
    result: null,
    error: null,
    correlationId: null,
    rollbackReference: null,
    writeCompleted: false,
  });
  const [dolphinRestoreLoading, setDolphinRestoreLoading] = useState(false);
  const [dolphinRestoreState, setDolphinRestoreState] = useState({
    status: 'idle',
    result: null,
    error: null,
    correlationId: null,
    rollbackReference: null,
    writeCompleted: false,
    preRestoreBackupPath: null,
    preRestoreBackupMetadataPath: null,
  });
  const [pcsx2PreviewLoading, setPcsx2PreviewLoading] = useState(false);
  const [pcsx2PreviewState, setPcsx2PreviewState] = useState({
    status: 'idle',
    result: null,
    error: null,
    correlationId: null,
    lastRefreshedAt: null,
  });
  const [pcsx2ApplyLoading, setPcsx2ApplyLoading] = useState(false);
  const [pcsx2ApplyState, setPcsx2ApplyState] = useState({
    status: 'idle',
    result: null,
    error: null,
    correlationId: null,
    backupReference: null,
    writeCompleted: false,
  });
  const [pcsx2RestoreLoading, setPcsx2RestoreLoading] = useState(false);
  const [pcsx2RestoreState, setPcsx2RestoreState] = useState({
    status: 'idle',
    result: null,
    error: null,
    correlationId: null,
    writeCompleted: false,
    preRestoreBackupPath: null,
    preRestoreBackupMetadataPath: null,
  });
  // Yuzu controller config preview  read-only state (INI config, controller_key_preview)
  const [yuzuPreviewLoading, setYuzuPreviewLoading] = useState(false);
  const [yuzuPreviewState, setYuzuPreviewState] = useState({
    status: 'idle', result: null, error: null, correlationId: null, lastRefreshedAt: null,
  });
  // Citra controller config preview  read-only state (INI config, controller_key_preview)
  const [citraPreviewLoading, setCitraPreviewLoading] = useState(false);
  const [citraPreviewState, setCitraPreviewState] = useState({
    status: 'idle', result: null, error: null, correlationId: null, lastRefreshedAt: null,
  });
  // Xenia controller config preview  read-only state (TOML config, raw_text_preview)
  const [xeniaPreviewLoading, setXeniaPreviewLoading] = useState(false);
  const [xeniaPreviewState, setXeniaPreviewState] = useState({
    status: 'idle', result: null, error: null, correlationId: null, lastRefreshedAt: null,
  });
  // Vita3K controller config preview  read-only state (YAML config, raw_text_preview)
  const [vita3kPreviewLoading, setVita3kPreviewLoading] = useState(false);
  const [vita3kPreviewState, setVita3kPreviewState] = useState({
    status: 'idle', result: null, error: null, correlationId: null, lastRefreshedAt: null,
  });
  // Flycast controller config preview  read-only Dreamcast fallback (CFG, controller_key_preview)
  const [flycastPreviewLoading, setFlycastPreviewLoading] = useState(false);
  const [flycastPreviewState, setFlycastPreviewState] = useState({
    status: 'idle', result: null, error: null, correlationId: null, lastRefreshedAt: null,
  });
  // RPCS3 controller config preview  read-only state (YAML config, raw_text_preview strategy)
  const [rpcs3PreviewLoading, setRpcs3PreviewLoading] = useState(false);
  const [rpcs3PreviewState, setRpcs3PreviewState] = useState({
    status: 'idle', result: null, error: null, correlationId: null, lastRefreshedAt: null,
  });
  // PPSSPP controller config preview  read-only state (mirrors DuckStation/Redream pattern)
  const [ppssppPreviewLoading, setPpssppPreviewLoading] = useState(false);
  const [ppssppPreviewState, setPpssppPreviewState] = useState({
    status: 'idle',
    result: null,
    error: null,
    correlationId: null,
    lastRefreshedAt: null,
  });
  // DuckStation controller config preview  read-only state
  const [duckstationPreviewLoading, setDuckstationPreviewLoading] = useState(false);
  const [duckstationPreviewState, setDuckstationPreviewState] = useState({
    status: 'idle',
    result: null,
    error: null,
    correlationId: null,
    lastRefreshedAt: null,
  });
  const [redreamPreviewLoading, setRedreamPreviewLoading] = useState(false);

  //  Generic Wizard apply/restore state (Phase 2b) 
  const [wizardApplyLoading, setWizardApplyLoading] = useState(false);
  const [wizardRestoreLoading, setWizardRestoreLoading] = useState(false);
  const [wizardLastApplyResult, setWizardLastApplyResult] = useState(null);

  const [redreamPreviewState, setRedreamPreviewState] = useState({
    status: 'idle',
    result: null,
    error: null,
    correlationId: null,
    lastRefreshedAt: null,
  });
  const [autoConfigSummary, setAutoConfigSummary] = useState(null);

  useEffect(() => {
    const previews = {
      yuzu: yuzuPreviewState.result,
      citra: citraPreviewState.result,
      xenia: xeniaPreviewState.result,
      vita3k: vita3kPreviewState.result,
      flycast_dreamcast: flycastPreviewState.result,
      rpcs3: rpcs3PreviewState.result,
      ppsspp: ppssppPreviewState.result,
      duckstation: duckstationPreviewState.result,
      redream: redreamPreviewState.result,
    };
    Object.entries(previews).forEach(([emulator, preview]) => {
      if (preview?.preview_id) {
        wizardGenericPreviewTokensRef.current[emulator] = preview.preview_id;
      }
    });
  }, [
    citraPreviewState.result,
    duckstationPreviewState.result,
    flycastPreviewState.result,
    ppssppPreviewState.result,
    redreamPreviewState.result,
    rpcs3PreviewState.result,
    vita3kPreviewState.result,
    xeniaPreviewState.result,
    yuzuPreviewState.result,
  ]);

  // Bridge to EngineeringBaySidebar.sendMessage so mic transcripts land in the
  // same visible Wizard sidebar conversation as typed chat.
  const wizSendRef = useRef(null);

  const logEvent = useCallback((event, payload = {}) => {
    console.info('[ConsoleWizard]', event, payload);
    setActivityLogs(prev => [{
      id: Date.now() + '-' + Math.random().toString(36).slice(2, 6),
      event,
      title: event,
      detail: payload.error || payload.controller || payload.summary || null,
      type: payload.error ? 'error' : (event.includes('fail') ? 'error' : event.includes('complete') ? 'success' : 'info'),
      timestamp: new Date().toISOString(),
    }, ...prev].slice(0, 200));
  }, []);

  const formatDevError = useCallback((err, fallback) => {
    if (!err) return fallback ?? 'No additional error details were provided.';
    const parts = [];
    if (err.status) {
      parts.push(
        `HTTP ${err.status}${err.statusText ? ` ${err.statusText}` : ''}`,
      );
    } else if (err.statusText) {
      parts.push(err.statusText);
    }
    const message = err.message || fallback || 'Request failed.';
    parts.push(`Message: ${message}`);
    if (err.path) {
      parts.push(`Endpoint: ${err.path}`);
    }
    if (err.correlationId) {
      parts.push(`Correlation ID: ${err.correlationId}`);
    }
    return parts.join('\n');
  }, []);

  const showDevErrorDetails = useCallback((title, details) => {
    setDevErrorDetails({ title, details });
  }, []);

  const describeBackendError = useCallback((err, fallback) => {
    if (!err) return fallback;
    const code = err.status ?? err.code;
    if (code === 0 || code === 502 || code === 503 || code === 504) {
      return 'Console Wizard backend is not reachable. Start the normal Arcade Assistant stack (`npm run dev`) or bring the backend service up, then retry through the app.';
    }
    if (code === 404) {
      return 'Console Wizard API endpoint was not found. Ensure the gateway is routing /api/local/console_wizard/* requests.';
    }
    return err.message ?? fallback;
  }, []);

  const showErrorToast = useCallback(
    (summary, err) => {
      const detailSummary = err?.message ?? summary;
      const devDetails = formatDevError(err, summary);
      setToast({
        type: 'error',
        text: detailSummary,
        actionLabel: 'View details',
        actionHandler: () => {
          showDevErrorDetails(summary, devDetails);
          setToast(null);
        },
      });
    },
    [formatDevError, showDevErrorDetails],
  );

  const assembleWizardChatContext = useCallback(async (options) => {
    const context = await assembleWizContext({
      ...options,
      activeUserProfile: {
        id: activeUserProfileId,
        name: activeUserDisplayName,
      },
    });
    const errors = context?.contextStatus?.errors || [];
    if (errors.length) {
      const failedSources = errors.map((entry) => entry.source).join(', ');
      const message = `Wizard context is incomplete (${failedSources}). Hardware/configuration claims may be unavailable until those reads recover.`;
      setPanelError(message);
      setToast({ type: 'error', text: message });
    }
    return context;
  }, [activeUserDisplayName, activeUserProfileId]);


  const {
    cemuPreviewLoading,
    cemuPreviewState,
    cemuBackupsLoading,
    cemuBackupsState,
    cemuBackupCreateLoading,
    cemuBackupCreateState,
    cemuProposedConfigLoading,
    cemuProposedConfigState,
    cemuSelectedBackupMetadataRelativePath,
    cemuApplyPlanLoading,
    cemuApplyPlanState,
    cemuApplyLoading,
    cemuApplyArmed,
    setCemuApplyArmed,
    cemuApplyState,
    cemuRestoreLoading,
    cemuRestoreArmed,
    setCemuRestoreArmed,
    cemuRestoreState,
    cemuIntentAvailable,
    handleCemuControllerProfilePreview,
    handleCemuControllerProfileBackupsList,
    handleCemuControllerProfileBackupCreate,
    handleCemuControllerProfileProposedConfig,
    handleCemuControllerProfileSelectBackup,
    handleCemuControllerProfileApplyPlan,
    handleCemuControllerProfileApply,
    handleCemuControllerProfileRestore,
  } = useCemuControllerProfile({
    userProfileId: activeUserProfileId,
    wizDiagnosticModeActive,
    setPanelError,
    setToast,
    logEvent,
    showErrorToast,
    ENDPOINTS,
  });
  const showVoiceToast = useCallback((text) => {
    setToast({
      type: 'error',
      text,
    });
  }, []);
  const {
    isRecording,
    wsConnected: wizardVoiceWsConnected,
    phase: wizardVoicePhase,
    warning: wizardVoiceWarning,
    toggleMic,
    speechCoordinator,
  } = useWizardVoice({
    wizSendRef, setChatOpen, setChatInitialMessages, showVoiceToast,
  });
  const wizardMicHandlers = useMemo(() => ({
    isRecording,
    onToggle: toggleMic,
    stopSpeaking: speechCoordinator.stopSpeaking,
    wsConnected: wizardVoiceWsConnected,
    phase: wizardVoicePhase,
    warning: wizardVoiceWarning,
  }), [
    isRecording,
    speechCoordinator.stopSpeaking,
    toggleMic,
    wizardVoicePhase,
    wizardVoiceWarning,
    wizardVoiceWsConnected,
  ]);

  const fetchJSON = useCallback(
    async (path, { method = 'GET', scope = DEFAULT_SCOPE, body, signal } = {}) => {
      let response;
      try {
        response = await fetch(`${API_BASE}${path}`, {
          method,
          headers: panelHeaders(scope),
          body: body ? JSON.stringify(body) : undefined,
          signal,
        });
      } catch (networkErr) {
        if (networkErr?.name === 'AbortError') throw networkErr;
        const error = new Error(networkErr?.message || 'Network error');
        error.status = 0;
        error.statusText = 'Network Error';
        error.path = path;
        throw error;
      }

      const text = await response.text();
      let data = null;
      if (text) {
        try {
          data = JSON.parse(text);
        } catch (_err) {
          data = text;
        }
      }

      if (!response.ok) {
        const detail =
          (data &&
            typeof data === 'object' &&
            data !== null &&
            typeof data.detail === 'string' &&
            data.detail) ||
          (typeof data === 'string' && data) ||
          response.statusText ||
          'Request failed';
        const error = new Error(detail);
        error.status = response.status;
        error.statusText = response.statusText;
        error.correlationId = response.headers.get('x-correlation-id');
        error.body = data;
        error.path = path;
        throw error;
      }

      return data ?? {};
    },
    [],
  );


  const {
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
  } = useWizardGamepadDiagnostics({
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
  });
  const handleDolphinGcpadNewPreview = useCallback(
    async (desiredBindingsBySection, desiredBindingsText = '') => {
      const correlationId = generateCorrelationId('dolphin-gcpadnew-preview');
      setDolphinPreviewLoading(true);
      setDolphinPreviewState({
        status: 'previewing',
        result: null,
        error: null,
        correlationId,
        desiredBindingsBySection,
        desiredBindingsText,
      });
      setPanelError(null);
      logEvent('Dolphin GCPadNew.ini preview requested', { correlationId });

      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.dolphinGcpadNewPreview}`, {
          method: 'POST',
          headers: buildStandardHeaders({
            panel: 'console-wizard',
            scope: PREVIEW_SCOPE,
            extraHeaders: {
              'Content-Type': 'application/json',
              'x-diagnostic-mode': 'false',
              'x-corr-id': correlationId,
            },
          }),
          body: JSON.stringify({
            desired_bindings_by_section: desiredBindingsBySection,
            correlation_id: correlationId,
          }),
        });

        const text = await response.text();
        let data = null;
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (_err) {
            data = text;
          }
        }

        if (!response.ok) {
          const detail =
            (data &&
              typeof data === 'object' &&
              data !== null &&
              typeof data.detail === 'string' &&
              data.detail) ||
            (typeof data === 'string' && data) ||
            response.statusText ||
            'Dolphin GCPadNew.ini preview failed.';
          const error = new Error(detail);
          error.status = response.status;
          error.statusText = response.statusText;
          error.body = data;
          throw error;
        }

        const result = data ?? {};
        setDolphinPreviewState({
          status: 'previewed',
          result,
          error: null,
          correlationId: result.correlation_id || correlationId,
          desiredBindingsBySection,
          desiredBindingsText,
        });
        setToast({
          type: 'success',
          text: 'Dolphin GCPadNew.ini preview generated. Review the diff before applying.',
        });
        logEvent('Dolphin GCPadNew.ini preview received', {
          correlationId: result.correlation_id || correlationId,
          serviceStatus: result.service_status,
          previewHash: result.preview_hash,
        });
      } catch (err) {
        const detail = err.message ?? 'Dolphin GCPadNew.ini preview failed.';
        setDolphinPreviewState({
          status: 'error',
          result: null,
          error: detail,
          correlationId,
          desiredBindingsBySection: null,
          desiredBindingsText: '',
        });
        setPanelError(detail);
        showErrorToast('Dolphin preview failed', err);
        logEvent('Dolphin GCPadNew.ini preview failed', {
          correlationId,
          error: detail,
        });
      } finally {
        setDolphinPreviewLoading(false);
      }
    },
    [logEvent, showErrorToast],
  );

  //  RPCS3 Controller Config Preview Handler (Read-Only GET) 
  // This handler fetches RPCS3 controller configuration facts from the backend.
  // It uses a GET request with 'state' scope  no mutation, no request body.
  // RPCS3 uses YAML config files (config.yml, input_configs/Default/Default.yml).
  // The backend reads these via raw_text_preview strategy and returns raw lines.
  // 
  //  Yuzu Controller Config Preview Handler (Read-Only GET) 
  const handleYuzuControllerConfigPreview = useCallback(
    async () => {
      const correlationId = generateCorrelationId('yuzu-controller-config-preview');
      setYuzuPreviewLoading(true);
      setYuzuPreviewState({ status: 'previewing', result: null, error: null, correlationId, lastRefreshedAt: null });
      setPanelError(null);
      logEvent('Yuzu controller config preview requested', { correlationId });
      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.yuzuControllerConfigPreview}`, {
          method: 'GET',
          headers: buildStandardHeaders({ panel: 'console-wizard', scope: PREVIEW_SCOPE, extraHeaders: { 'x-diagnostic-mode': 'false', 'x-corr-id': correlationId } }),
        });
        const text = await response.text();
        let data = null;
        if (text) { try { data = JSON.parse(text); } catch (_err) { data = text; } }
        if (!response.ok) {
          const detail = (data && typeof data === 'object' && data !== null && typeof data.detail === 'string' && data.detail) || (typeof data === 'string' && data) || response.statusText || 'Yuzu controller config preview failed.';
          const error = new Error(detail); error.status = response.status; error.statusText = response.statusText; error.body = data; throw error;
        }
        const result = data && typeof data === 'object' ? data : {};
        setYuzuPreviewState({ status: 'previewed', result, error: null, correlationId: result.correlation_id || correlationId, lastRefreshedAt: new Date().toISOString() });
        setToast({ type: 'success', text: 'Yuzu controller config preview refreshed.' });
        logEvent('Yuzu controller config preview received', { correlationId: result.correlation_id || correlationId, status: result.status, entryCount: result.entry_count });
      } catch (err) {
        const detail = safeControllerWizardDisplayText(err.message, 'Yuzu controller config preview failed.');
        setYuzuPreviewState({ status: 'error', result: null, error: detail, correlationId, lastRefreshedAt: null });
        setPanelError(detail); showErrorToast('Yuzu preview failed', new Error(detail));
        logEvent('Yuzu controller config preview failed', { correlationId, error: detail });
      } finally { setYuzuPreviewLoading(false); }
    },
    [logEvent, showErrorToast],
  );

  //  Citra Controller Config Preview Handler (Read-Only GET) 
  const handleCitraControllerConfigPreview = useCallback(
    async () => {
      const correlationId = generateCorrelationId('citra-controller-config-preview');
      setCitraPreviewLoading(true);
      setCitraPreviewState({ status: 'previewing', result: null, error: null, correlationId, lastRefreshedAt: null });
      setPanelError(null);
      logEvent('Citra controller config preview requested', { correlationId });
      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.citraControllerConfigPreview}`, {
          method: 'GET',
          headers: buildStandardHeaders({ panel: 'console-wizard', scope: PREVIEW_SCOPE, extraHeaders: { 'x-diagnostic-mode': 'false', 'x-corr-id': correlationId } }),
        });
        const text = await response.text();
        let data = null;
        if (text) { try { data = JSON.parse(text); } catch (_err) { data = text; } }
        if (!response.ok) {
          const detail = (data && typeof data === 'object' && data !== null && typeof data.detail === 'string' && data.detail) || (typeof data === 'string' && data) || response.statusText || 'Citra controller config preview failed.';
          const error = new Error(detail); error.status = response.status; error.statusText = response.statusText; error.body = data; throw error;
        }
        const result = data && typeof data === 'object' ? data : {};
        setCitraPreviewState({ status: 'previewed', result, error: null, correlationId: result.correlation_id || correlationId, lastRefreshedAt: new Date().toISOString() });
        setToast({ type: 'success', text: 'Citra controller config preview refreshed.' });
        logEvent('Citra controller config preview received', { correlationId: result.correlation_id || correlationId, status: result.status, entryCount: result.entry_count });
      } catch (err) {
        const detail = safeControllerWizardDisplayText(err.message, 'Citra controller config preview failed.');
        setCitraPreviewState({ status: 'error', result: null, error: detail, correlationId, lastRefreshedAt: null });
        setPanelError(detail); showErrorToast('Citra preview failed', new Error(detail));
        logEvent('Citra controller config preview failed', { correlationId, error: detail });
      } finally { setCitraPreviewLoading(false); }
    },
    [logEvent, showErrorToast],
  );

  //  Xenia Controller Config Preview Handler (Read-Only GET) 
  const handleXeniaControllerConfigPreview = useCallback(
    async () => {
      const correlationId = generateCorrelationId('xenia-controller-config-preview');
      setXeniaPreviewLoading(true);
      setXeniaPreviewState({ status: 'previewing', result: null, error: null, correlationId, lastRefreshedAt: null });
      setPanelError(null);
      logEvent('Xenia controller config preview requested', { correlationId });
      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.xeniaControllerConfigPreview}`, {
          method: 'GET',
          headers: buildStandardHeaders({ panel: 'console-wizard', scope: PREVIEW_SCOPE, extraHeaders: { 'x-diagnostic-mode': 'false', 'x-corr-id': correlationId } }),
        });
        const text = await response.text();
        let data = null;
        if (text) { try { data = JSON.parse(text); } catch (_err) { data = text; } }
        if (!response.ok) {
          const detail = (data && typeof data === 'object' && data !== null && typeof data.detail === 'string' && data.detail) || (typeof data === 'string' && data) || response.statusText || 'Xenia controller config preview failed.';
          const error = new Error(detail); error.status = response.status; error.statusText = response.statusText; error.body = data; throw error;
        }
        const result = data && typeof data === 'object' ? data : {};
        setXeniaPreviewState({ status: 'previewed', result, error: null, correlationId: result.correlation_id || correlationId, lastRefreshedAt: new Date().toISOString() });
        setToast({ type: 'success', text: 'Xenia controller config preview refreshed.' });
        logEvent('Xenia controller config preview received', { correlationId: result.correlation_id || correlationId, status: result.status, entryCount: result.entry_count });
      } catch (err) {
        const detail = safeControllerWizardDisplayText(err.message, 'Xenia controller config preview failed.');
        setXeniaPreviewState({ status: 'error', result: null, error: detail, correlationId, lastRefreshedAt: null });
        setPanelError(detail); showErrorToast('Xenia preview failed', new Error(detail));
        logEvent('Xenia controller config preview failed', { correlationId, error: detail });
      } finally { setXeniaPreviewLoading(false); }
    },
    [logEvent, showErrorToast],
  );

  //  Vita3K Controller Config Preview Handler (Read-Only GET) 
  const handleVita3KControllerConfigPreview = useCallback(
    async () => {
      const correlationId = generateCorrelationId('vita3k-controller-config-preview');
      setVita3kPreviewLoading(true);
      setVita3kPreviewState({ status: 'previewing', result: null, error: null, correlationId, lastRefreshedAt: null });
      setPanelError(null);
      logEvent('Vita3K controller config preview requested', { correlationId });
      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.vita3kControllerConfigPreview}`, {
          method: 'GET',
          headers: buildStandardHeaders({ panel: 'console-wizard', scope: PREVIEW_SCOPE, extraHeaders: { 'x-diagnostic-mode': 'false', 'x-corr-id': correlationId } }),
        });
        const text = await response.text();
        let data = null;
        if (text) { try { data = JSON.parse(text); } catch (_err) { data = text; } }
        if (!response.ok) {
          const detail = (data && typeof data === 'object' && data !== null && typeof data.detail === 'string' && data.detail) || (typeof data === 'string' && data) || response.statusText || 'Vita3K controller config preview failed.';
          const error = new Error(detail); error.status = response.status; error.statusText = response.statusText; error.body = data; throw error;
        }
        const result = data && typeof data === 'object' ? data : {};
        setVita3kPreviewState({ status: 'previewed', result, error: null, correlationId: result.correlation_id || correlationId, lastRefreshedAt: new Date().toISOString() });
        setToast({ type: 'success', text: 'Vita3K controller config preview refreshed.' });
        logEvent('Vita3K controller config preview received', { correlationId: result.correlation_id || correlationId, status: result.status, entryCount: result.entry_count });
      } catch (err) {
        const detail = safeControllerWizardDisplayText(err.message, 'Vita3K controller config preview failed.');
        setVita3kPreviewState({ status: 'error', result: null, error: detail, correlationId, lastRefreshedAt: null });
        setPanelError(detail); showErrorToast('Vita3K preview failed', new Error(detail));
        logEvent('Vita3K controller config preview failed', { correlationId, error: detail });
      } finally { setVita3kPreviewLoading(false); }
    },
    [logEvent, showErrorToast],
  );

  //  Flycast Controller Config Preview Handler (Read-Only GET, Dreamcast fallback) 
  const handleFlycastControllerConfigPreview = useCallback(
    async () => {
      const correlationId = generateCorrelationId('flycast-controller-config-preview');
      setFlycastPreviewLoading(true);
      setFlycastPreviewState({ status: 'previewing', result: null, error: null, correlationId, lastRefreshedAt: null });
      setPanelError(null);
      logEvent('Flycast controller config preview requested', { correlationId });
      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.flycastControllerConfigPreview}`, {
          method: 'GET',
          headers: buildStandardHeaders({ panel: 'console-wizard', scope: PREVIEW_SCOPE, extraHeaders: { 'x-diagnostic-mode': 'false', 'x-corr-id': correlationId } }),
        });
        const text = await response.text();
        let data = null;
        if (text) { try { data = JSON.parse(text); } catch (_err) { data = text; } }
        if (!response.ok) {
          const detail = (data && typeof data === 'object' && data !== null && typeof data.detail === 'string' && data.detail) || (typeof data === 'string' && data) || response.statusText || 'Flycast controller config preview failed.';
          const error = new Error(detail); error.status = response.status; error.statusText = response.statusText; error.body = data; throw error;
        }
        const result = data && typeof data === 'object' ? data : {};
        setFlycastPreviewState({ status: 'previewed', result, error: null, correlationId: result.correlation_id || correlationId, lastRefreshedAt: new Date().toISOString() });
        setToast({ type: 'success', text: 'Flycast controller config preview refreshed.' });
        logEvent('Flycast controller config preview received', { correlationId: result.correlation_id || correlationId, status: result.status, entryCount: result.entry_count });
      } catch (err) {
        const detail = safeControllerWizardDisplayText(err.message, 'Flycast controller config preview failed.');
        setFlycastPreviewState({ status: 'error', result: null, error: detail, correlationId, lastRefreshedAt: null });
        setPanelError(detail); showErrorToast('Flycast preview failed', new Error(detail));
        logEvent('Flycast controller config preview failed', { correlationId, error: detail });
      } finally { setFlycastPreviewLoading(false); }
    },
    [logEvent, showErrorToast],
  );

  //  RPCS3 Controller Config Preview Handler (Read-Only GET) 
  const handleRPCS3ControllerConfigPreview = useCallback(
    async () => {
      const correlationId = generateCorrelationId('rpcs3-controller-config-preview');
      setRpcs3PreviewLoading(true);
      setRpcs3PreviewState({
        status: 'previewing',
        result: null,
        error: null,
        correlationId,
        lastRefreshedAt: null,
      });
      setPanelError(null);
      logEvent('RPCS3 controller config preview requested', { correlationId });

      try {
        // GET-only request  no body, no mutation scope
        const response = await fetch(`${API_BASE}${ENDPOINTS.rpcs3ControllerConfigPreview}`, {
          method: 'GET',
          headers: buildStandardHeaders({
            panel: 'console-wizard',
            scope: PREVIEW_SCOPE,
            extraHeaders: {
              'x-diagnostic-mode': 'false',
              'x-corr-id': correlationId,
            },
          }),
        });

        // Parse the response  handle both JSON and plain text
        const text = await response.text();
        let data = null;
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (_err) {
            data = text;
          }
        }

        // If the backend returned an error status, throw to the catch block
        if (!response.ok) {
          const detail =
            (data &&
              typeof data === 'object' &&
              data !== null &&
              typeof data.detail === 'string' &&
              data.detail) ||
            (typeof data === 'string' && data) ||
            response.statusText ||
            'RPCS3 controller config preview failed.';
          const error = new Error(detail);
          error.status = response.status;
          error.statusText = response.statusText;
          error.body = data;
          throw error;
        }

        // Success  update the preview state with the backend result
        const result = data && typeof data === 'object' ? data : {};
        setRpcs3PreviewState({
          status: 'previewed',
          result,
          error: null,
          correlationId: result.correlation_id || correlationId,
          lastRefreshedAt: new Date().toISOString(),
        });
        setToast({
          type: 'success',
          text: 'RPCS3 controller config preview refreshed.',
        });
        logEvent('RPCS3 controller config preview received', {
          correlationId: result.correlation_id || correlationId,
          status: result.status,
          entryCount: result.entry_count,
        });
      } catch (err) {
        // Error  display a safe message (no raw paths or stack traces)
        const detail = safeControllerWizardDisplayText(
          err.message,
          'RPCS3 controller config preview failed.',
        );
        setRpcs3PreviewState({
          status: 'error',
          result: null,
          error: detail,
          correlationId,
          lastRefreshedAt: null,
        });
        setPanelError(detail);
        showErrorToast('RPCS3 preview failed', new Error(detail));
        logEvent('RPCS3 controller config preview failed', {
          correlationId,
          error: detail,
        });
      } finally {
        setRpcs3PreviewLoading(false);
      }
    },
    [logEvent, showErrorToast],
  );

  //  PPSSPP Controller Config Preview Handler (Read-Only GET) 
  // This handler fetches PPSSPP controller configuration facts from the backend.
  // It uses a GET request with 'state' scope  no mutation, no request body.
  // The backend reads memstick/PSP/SYSTEM/controls.ini and returns extracted entries.
  // 
  const handlePPSSPPControllerConfigPreview = useCallback(
    async () => {
      const correlationId = generateCorrelationId('ppsspp-controller-config-preview');
      setPpssppPreviewLoading(true);
      setPpssppPreviewState({
        status: 'previewing',
        result: null,
        error: null,
        correlationId,
        lastRefreshedAt: null,
      });
      setPanelError(null);
      logEvent('PPSSPP controller config preview requested', { correlationId });

      try {
        // GET-only request  no body, no mutation scope
        const response = await fetch(`${API_BASE}${ENDPOINTS.ppssppControllerConfigPreview}`, {
          method: 'GET',
          headers: buildStandardHeaders({
            panel: 'console-wizard',
            scope: PREVIEW_SCOPE,
            extraHeaders: {
              'x-diagnostic-mode': 'false',
              'x-corr-id': correlationId,
            },
          }),
        });

        // Parse the response  handle both JSON and plain text
        const text = await response.text();
        let data = null;
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (_err) {
            data = text;
          }
        }

        // If the backend returned an error status, throw to the catch block
        if (!response.ok) {
          const detail =
            (data &&
              typeof data === 'object' &&
              data !== null &&
              typeof data.detail === 'string' &&
              data.detail) ||
            (typeof data === 'string' && data) ||
            response.statusText ||
            'PPSSPP controller config preview failed.';
          const error = new Error(detail);
          error.status = response.status;
          error.statusText = response.statusText;
          error.body = data;
          throw error;
        }

        // Success  update the preview state with the backend result
        const result = data && typeof data === 'object' ? data : {};
        setPpssppPreviewState({
          status: 'previewed',
          result,
          error: null,
          correlationId: result.correlation_id || correlationId,
          lastRefreshedAt: new Date().toISOString(),
        });
        setToast({
          type: 'success',
          text: 'PPSSPP controller config preview refreshed.',
        });
        logEvent('PPSSPP controller config preview received', {
          correlationId: result.correlation_id || correlationId,
          status: result.status,
          entryCount: result.entry_count,
        });
      } catch (err) {
        // Error  display a safe message (no raw paths or stack traces)
        const detail = safeControllerWizardDisplayText(
          err.message,
          'PPSSPP controller config preview failed.',
        );
        setPpssppPreviewState({
          status: 'error',
          result: null,
          error: detail,
          correlationId,
          lastRefreshedAt: null,
        });
        setPanelError(detail);
        showErrorToast('PPSSPP preview failed', new Error(detail));
        logEvent('PPSSPP controller config preview failed', {
          correlationId,
          error: detail,
        });
      } finally {
        setPpssppPreviewLoading(false);
      }
    },
    [logEvent, showErrorToast],
  );

  //  DuckStation Controller Config Preview Handler (Read-Only GET) 
  //  Generic Wizard apply/restore handlers (Phase 2b) 
  const handleWizardGenericCapabilityPreview = useCallback(
    async (emulator) => {
      const normalizedEmulator = String(emulator || '').trim().toLowerCase();
      const label = WIZ_GENERIC_CAPABILITY_LABELS[normalizedEmulator] || normalizedEmulator || 'Wizard emulator';
      const correlationId = generateCorrelationId(`${normalizedEmulator || 'wizard'}-capability-preview`);

      if (wizDiagnosticModeActive) {
        const error = 'Switch to regular chat before previewing Wizard emulator config actions.';
        setPanelError(error);
        return { status: 'blocked', reason: error };
      }

      setPanelError(null);
      logEvent('Wizard generic capability preview requested', { emulator: normalizedEmulator, correlationId });

      try {
        const response = await fetch(
          `${API_BASE}${ENDPOINTS.wizardGenericPreview}/${normalizedEmulator}`,
          {
            method: 'GET',
            headers: buildStandardHeaders({
              panel: 'console-wizard',
              scope: PREVIEW_SCOPE,
              extraHeaders: {
                'x-diagnostic-mode': 'false',
                'x-wiz-mode': 'chat',
                'x-corr-id': correlationId,
              },
            }),
          },
        );

        const text = await response.text();
        let data = null;
        if (text) {
          try { data = JSON.parse(text); } catch (_err) { data = text; }
        }
        if (!response.ok) {
          const detail =
            (data && typeof data === 'object' && data !== null && typeof data.detail === 'string' && data.detail) ||
            (typeof data === 'string' && data) ||
            response.statusText ||
            `${label} controller config preview failed.`;
          const error = new Error(detail);
          error.status = response.status;
          error.statusText = response.statusText;
          error.body = data;
          throw error;
        }

        const result = data && typeof data === 'object' ? data : {};
        if (result.preview_id) {
          wizardGenericPreviewTokensRef.current[normalizedEmulator] = result.preview_id;
        }
        setToast({ type: 'success', text: `${label} controller config preview refreshed.` });
        logEvent('Wizard generic capability preview received', {
          emulator: normalizedEmulator,
          correlationId: result.correlation_id || correlationId,
          status: result.status,
          entryCount: result.entry_count,
        });
        return result;
      } catch (err) {
        const detail = safeControllerWizardDisplayText(err.message, `${label} controller config preview failed.`);
        setPanelError(detail);
        showErrorToast(`${label} preview failed`, new Error(detail));
        logEvent('Wizard generic capability preview failed', {
          emulator: normalizedEmulator,
          correlationId,
          error: detail,
        });
        return { status: 'error', reason: detail };
      }
    },
    [logEvent, showErrorToast, wizDiagnosticModeActive],
  );

  const handleWizardGenericApply = useCallback(
    async (emulator, patch) => {
      const normalizedEmulator = String(emulator || '').trim().toLowerCase();
      if (wizDiagnosticModeActive) {
        const error = 'Switch to regular chat before applying Wizard emulator config changes.';
        setWizardLastApplyResult({ status: 'blocked', reason: error });
        setPanelError(error);
        return { status: 'blocked', reason: error };
      }
      const previewId = wizardGenericPreviewTokensRef.current[normalizedEmulator];
      if (!previewId) {
        const reason = 'Refresh and review this emulator preview before applying changes.';
        setWizardLastApplyResult({ status: 'preview_required', reason });
        setPanelError(reason);
        return { status: 'preview_required', reason };
      }
      setWizardApplyLoading(true);
      setWizardLastApplyResult(null);
      logEvent('Wizard generic apply requested', { emulator, keys: Object.keys(patch) });

      try {
        const response = await fetch(
          `${API_BASE}${ENDPOINTS.wizardGenericApply}/${normalizedEmulator}`,
          {
            method: 'POST',
            headers: buildStandardHeaders({
              panel: 'console-wizard',
              scope: MUTATION_SCOPE,
              extraHeaders: {
                'Content-Type': 'application/json',
                'x-wiz-mode': 'chat',
              },
            }),
            body: JSON.stringify({ patch, preview_id: previewId, confirmed: true }),
          }
        );

        const text = await response.text();
        let data = null;
        if (text) {
          try { data = JSON.parse(text); } catch (_err) { data = text; }
        }
        if (!response.ok) {
          const detail =
            (data && typeof data === 'object' && data !== null && typeof data.detail === 'string' && data.detail) ||
            (typeof data === 'string' && data) ||
            response.statusText ||
            'Wizard generic apply failed.';
          throw new Error(detail);
        }
        data = data && typeof data === 'object' ? data : {};
        delete wizardGenericPreviewTokensRef.current[normalizedEmulator];
        if (data.restore_preview_id) {
          wizardGenericPreviewTokensRef.current[normalizedEmulator] = data.restore_preview_id;
        }
        setWizardLastApplyResult(data);
        logEvent('Wizard generic apply result', { emulator, status: data.status });
        return data;
      } catch (err) {
        delete wizardGenericPreviewTokensRef.current[normalizedEmulator];
        const reason = safeControllerWizardDisplayText(err.message || String(err), 'Wizard generic apply failed.');
        const result = { status: 'error', reason };
        setWizardLastApplyResult(result);
        setPanelError(reason);
        logEvent('Wizard generic apply error', { emulator, error: reason });
        return result;
      } finally {
        setWizardApplyLoading(false);
      }
    },
    [logEvent, wizDiagnosticModeActive]
  );

  const handleWizardGenericRestore = useCallback(
    async (emulator) => {
      const normalizedEmulator = String(emulator || '').trim().toLowerCase();
      if (wizDiagnosticModeActive) {
        const error = 'Switch to regular chat before restoring Wizard emulator config changes.';
        setWizardLastApplyResult({ status: 'blocked', reason: error });
        setPanelError(error);
        return { status: 'blocked', reason: error };
      }
      const previewId = wizardGenericPreviewTokensRef.current[normalizedEmulator];
      if (!previewId) {
        const reason = 'Refresh and review this emulator preview before restoring a backup.';
        setWizardLastApplyResult({ status: 'preview_required', reason });
        setPanelError(reason);
        return { status: 'preview_required', reason };
      }
      setWizardRestoreLoading(true);
      logEvent('Wizard generic restore requested', { emulator });

      try {
        const response = await fetch(
          `${API_BASE}${ENDPOINTS.wizardGenericRestore}/${normalizedEmulator}`,
          {
            method: 'POST',
            headers: buildStandardHeaders({
              panel: 'console-wizard',
              scope: MUTATION_SCOPE,
              extraHeaders: {
                'Content-Type': 'application/json',
                'x-wiz-mode': 'chat',
              },
            }),
            body: JSON.stringify({ preview_id: previewId, confirmed: true }),
          }
        );

        const text = await response.text();
        let data = null;
        if (text) {
          try { data = JSON.parse(text); } catch (_err) { data = text; }
        }
        if (!response.ok) {
          const detail =
            (data && typeof data === 'object' && data !== null && typeof data.detail === 'string' && data.detail) ||
            (typeof data === 'string' && data) ||
            response.statusText ||
            'Wizard generic restore failed.';
          throw new Error(detail);
        }
        data = data && typeof data === 'object' ? data : {};
        delete wizardGenericPreviewTokensRef.current[normalizedEmulator];
        setWizardLastApplyResult(data);
        logEvent('Wizard generic restore result', { emulator, status: data.status });
        return data;
      } catch (err) {
        delete wizardGenericPreviewTokensRef.current[normalizedEmulator];
        const reason = safeControllerWizardDisplayText(err.message || String(err), 'Wizard generic restore failed.');
        const result = { status: 'error', reason };
        setWizardLastApplyResult(result);
        setPanelError(reason);
        logEvent('Wizard generic restore error', { emulator, error: reason });
        return result;
      } finally {
        setWizardRestoreLoading(false);
      }
    },
    [logEvent, wizDiagnosticModeActive]
  );

  const handleDuckStationControllerConfigPreview = useCallback(
    async () => {
      const correlationId = generateCorrelationId('duckstation-controller-config-preview');
      setDuckstationPreviewLoading(true);
      setDuckstationPreviewState({
        status: 'previewing',
        result: null,
        error: null,
        correlationId,
        lastRefreshedAt: null,
      });
      setPanelError(null);
      logEvent('DuckStation controller config preview requested', { correlationId });

      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.duckstationControllerConfigPreview}`, {
          method: 'GET',
          headers: buildStandardHeaders({
            panel: 'console-wizard',
            scope: PREVIEW_SCOPE,
            extraHeaders: {
              'x-diagnostic-mode': 'false',
              'x-corr-id': correlationId,
            },
          }),
        });

        const text = await response.text();
        let data = null;
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (_err) {
            data = text;
          }
        }

        if (!response.ok) {
          const detail =
            (data &&
              typeof data === 'object' &&
              data !== null &&
              typeof data.detail === 'string' &&
              data.detail) ||
            (typeof data === 'string' && data) ||
            response.statusText ||
            'DuckStation controller config preview failed.';
          const error = new Error(detail);
          error.status = response.status;
          error.statusText = response.statusText;
          error.body = data;
          throw error;
        }

        const result = data && typeof data === 'object' ? data : {};
        setDuckstationPreviewState({
          status: 'previewed',
          result,
          error: null,
          correlationId: result.correlation_id || correlationId,
          lastRefreshedAt: new Date().toISOString(),
        });
        setToast({
          type: 'success',
          text: 'DuckStation controller config preview refreshed.',
        });
        logEvent('DuckStation controller config preview received', {
          correlationId: result.correlation_id || correlationId,
          status: result.status,
          entryCount: result.entry_count,
        });
      } catch (err) {
        const detail = safeControllerWizardDisplayText(
          err.message,
          'DuckStation controller config preview failed.',
        );
        setDuckstationPreviewState({
          status: 'error',
          result: null,
          error: detail,
          correlationId,
          lastRefreshedAt: null,
        });
        setPanelError(detail);
        showErrorToast('DuckStation preview failed', new Error(detail));
        logEvent('DuckStation controller config preview failed', {
          correlationId,
          error: detail,
        });
      } finally {
        setDuckstationPreviewLoading(false);
      }
    },
    [logEvent, showErrorToast],
  );

  const handleRedreamControllerConfigPreview = useCallback(
    async () => {
      const correlationId = generateCorrelationId('redream-controller-config-preview');
      setRedreamPreviewLoading(true);
      setRedreamPreviewState({
        status: 'previewing',
        result: null,
        error: null,
        correlationId,
        lastRefreshedAt: null,
      });
      setPanelError(null);
      logEvent('Redream controller config preview requested', { correlationId });

      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.redreamControllerConfigPreview}`, {
          method: 'GET',
          headers: buildStandardHeaders({
            panel: 'console-wizard',
            scope: PREVIEW_SCOPE,
            extraHeaders: {
              'x-diagnostic-mode': 'false',
              'x-corr-id': correlationId,
            },
          }),
        });

        const text = await response.text();
        let data = null;
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (_err) {
            data = text;
          }
        }

        if (!response.ok) {
          const detail =
            (data &&
              typeof data === 'object' &&
              data !== null &&
              typeof data.detail === 'string' &&
              data.detail) ||
            (typeof data === 'string' && data) ||
            response.statusText ||
            'Redream controller config preview failed.';
          const error = new Error(detail);
          error.status = response.status;
          error.statusText = response.statusText;
          error.body = data;
          throw error;
        }

        const result = data && typeof data === 'object' ? data : {};
        setRedreamPreviewState({
          status: 'previewed',
          result,
          error: null,
          correlationId: result.correlation_id || correlationId,
          lastRefreshedAt: new Date().toISOString(),
        });
        setToast({
          type: 'success',
          text: 'Redream controller config preview refreshed.',
        });
        logEvent('Redream controller config preview received', {
          correlationId: result.correlation_id || correlationId,
          status: result.status,
          entryCount: result.entry_count,
        });
      } catch (err) {
        const detail = safeControllerWizardDisplayText(
          err.message,
          'Redream controller config preview failed.',
        );
        setRedreamPreviewState({
          status: 'error',
          result: null,
          error: detail,
          correlationId,
          lastRefreshedAt: null,
        });
        setPanelError(detail);
        showErrorToast('Redream preview failed', new Error(detail));
        logEvent('Redream controller config preview failed', {
          correlationId,
          error: detail,
        });
      } finally {
        setRedreamPreviewLoading(false);
      }
    },
    [logEvent, showErrorToast],
  );

  const handleDolphinGcpadNewApply = useCallback(
    async () => {
      const previewResult = dolphinPreviewState.result;
      const desiredBindingsBySection = dolphinPreviewState.desiredBindingsBySection;
      const correlationId =
        previewResult?.correlation_id
        || dolphinPreviewState.correlationId
        || generateCorrelationId('dolphin-gcpadnew-apply');

      const hasRequiredPreview =
        desiredBindingsBySection
        && previewResult?.preview_hash
        && previewResult?.target_hash
        && previewResult?.proposed_hash
        && previewResult?.diff_hash;

      if (wizDiagnosticModeActive) {
        const error = 'Switch to regular chat before applying Dolphin GCPadNew.ini.';
        setDolphinApplyState({
          status: 'blocked',
          result: null,
          error,
          correlationId,
          rollbackReference: null,
          writeCompleted: false,
        });
        setPanelError(error);
        return { status: 'blocked', result: null, writeCompleted: false };
      }

      if (!hasRequiredPreview) {
        const error = 'Preview Dolphin GCPadNew.ini before applying.';
        setDolphinApplyState({
          status: 'blocked',
          result: null,
          error,
          correlationId,
          rollbackReference: null,
          writeCompleted: false,
        });
        setPanelError(error);
        return { status: 'blocked', result: null, writeCompleted: false };
      }

      setDolphinApplyLoading(true);
      setDolphinApplyState({
        status: 'applying',
        result: null,
        error: null,
        correlationId,
        rollbackReference: null,
        writeCompleted: false,
      });
      setPanelError(null);
      logEvent('Dolphin GCPadNew.ini apply requested', { correlationId });

      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.dolphinGcpadNewApply}`, {
          method: 'POST',
          headers: buildStandardHeaders({
            panel: 'console-wizard',
            scope: MUTATION_SCOPE,
            extraHeaders: {
              'Content-Type': 'application/json',
              'x-diagnostic-mode': 'false',
              'x-corr-id': correlationId,
            },
          }),
          body: JSON.stringify({
            desired_bindings_by_section: desiredBindingsBySection,
            confirmation: DOLPHIN_GCPADNEW_APPLY_CONFIRMATION,
            preview_hash: previewResult.preview_hash,
            expected_target_hash: previewResult.target_hash,
            expected_proposed_hash: previewResult.proposed_hash,
            expected_diff_hash: previewResult.diff_hash,
            correlation_id: correlationId,
          }),
        });

        const text = await response.text();
        let data = null;
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (_err) {
            data = text;
          }
        }

        if (response.status === 409) {
          const error = 'The config or desired bindings changed after preview. No write happened. Refresh preview before applying.';
          setDolphinApplyState({
            status: 'stale_preview',
            result: data && typeof data === 'object' ? data : null,
            error,
            correlationId,
            rollbackReference: null,
            writeCompleted: false,
          });
          setPanelError(error);
          showErrorToast('Dolphin apply blocked by stale preview', { message: error, status: 409 });
          logEvent('Dolphin GCPadNew.ini apply stale preview', { correlationId });
          return { status: 'stale_preview', result: data && typeof data === 'object' ? data : null, writeCompleted: false };
        }

        const result = data && typeof data === 'object' ? data : {};
        const rollbackReference = getDolphinRollbackReference(result);
        const writeCompleted = getDolphinWriteCompleted(result);
        const serviceStatus = result.service_status || result.apply?.status || result.route_status || 'unknown';

        if (!response.ok) {
          const detail =
            (result && typeof result.detail === 'string' && result.detail) ||
            (typeof data === 'string' && data) ||
            response.statusText ||
            'Dolphin GCPadNew.ini apply failed.';
          setDolphinApplyState({
            status: serviceStatus,
            result,
            error: detail,
            correlationId: result.correlation_id || correlationId,
            rollbackReference,
            writeCompleted,
          });
          setPanelError(detail);
          showErrorToast('Dolphin apply failed', {
            message: detail,
            status: response.status,
            statusText: response.statusText,
          });
          logEvent('Dolphin GCPadNew.ini apply failed', {
            correlationId: result.correlation_id || correlationId,
            serviceStatus,
            writeCompleted,
          });
          return { status: serviceStatus, result, writeCompleted };
        }

        setDolphinApplyState({
          status: serviceStatus,
          result,
          error: null,
          correlationId: result.correlation_id || correlationId,
          rollbackReference,
          writeCompleted,
        });

        if (serviceStatus === 'applied') {
          setToast({
            type: 'success',
            text: 'Dolphin GCPadNew.ini apply completed. Keep the rollback reference.',
          });
        } else if (writeCompleted) {
          setToast({
            type: 'error',
            text: 'Live write completed, but final status was not successful. Keep the rollback reference.',
          });
        } else {
          setToast({
            type: 'error',
            text: `Dolphin apply returned ${serviceStatus}. Review the result before retrying.`,
          });
        }

        logEvent('Dolphin GCPadNew.ini apply received', {
          correlationId: result.correlation_id || correlationId,
          serviceStatus,
          writeCompleted,
        });
        return { status: serviceStatus, result, writeCompleted };
      } catch (err) {
        const detail = err.message ?? 'Dolphin GCPadNew.ini apply failed.';
        setDolphinApplyState({
          status: 'error',
          result: null,
          error: detail,
          correlationId,
          rollbackReference: null,
          writeCompleted: false,
        });
        setPanelError(detail);
        showErrorToast('Dolphin apply failed', err);
        logEvent('Dolphin GCPadNew.ini apply failed', {
          correlationId,
          error: detail,
        });
        return { status: 'error', result: null, writeCompleted: false };
      } finally {
        setDolphinApplyLoading(false);
      }
    },
    [dolphinPreviewState, logEvent, showErrorToast, wizDiagnosticModeActive],
  );

  const handleDolphinGcpadNewRestore = useCallback(
    async (restoreReference = {}) => {
      const correlationId = generateCorrelationId('dolphin-gcpadnew-restore');
      const targetPath = restoreReference.targetPath;
      const backupPath = restoreReference.backupPath;
      const backupMetadataPath = restoreReference.backupMetadataPath;

      if (wizDiagnosticModeActive) {
        const error = 'Switch to regular chat before restoring Dolphin GCPadNew.ini.';
        setDolphinRestoreState({
          status: 'blocked',
          result: null,
          error,
          correlationId,
          rollbackReference: null,
          writeCompleted: false,
          preRestoreBackupPath: null,
          preRestoreBackupMetadataPath: null,
        });
        setPanelError(error);
        return { status: 'blocked', result: null, writeCompleted: false };
      }

      if (!targetPath || !backupPath || !backupMetadataPath) {
        const error = 'Restore requires backend-returned target_path, backup_path, and backup_metadata_path.';
        setDolphinRestoreState({
          status: 'blocked',
          result: null,
          error,
          correlationId,
          rollbackReference: null,
          writeCompleted: false,
          preRestoreBackupPath: null,
          preRestoreBackupMetadataPath: null,
        });
        setPanelError(error);
        return { status: 'blocked', result: null, writeCompleted: false };
      }

      setDolphinRestoreLoading(true);
      setDolphinRestoreState({
        status: 'restoring',
        result: null,
        error: null,
        correlationId,
        rollbackReference: null,
        writeCompleted: false,
        preRestoreBackupPath: null,
        preRestoreBackupMetadataPath: null,
      });
      setPanelError(null);
      logEvent('Dolphin GCPadNew.ini restore requested', { correlationId });

      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.dolphinGcpadNewRestore}`, {
          method: 'POST',
          headers: buildStandardHeaders({
            panel: 'console-wizard',
            scope: MUTATION_SCOPE,
            extraHeaders: {
              'Content-Type': 'application/json',
              'x-diagnostic-mode': 'false',
              'x-corr-id': correlationId,
            },
          }),
          body: JSON.stringify({
            target_path: targetPath,
            backup_path: backupPath,
            backup_metadata_path: backupMetadataPath,
            confirmation: DOLPHIN_GCPADNEW_RESTORE_CONFIRMATION,
            correlation_id: correlationId,
          }),
        });

        const text = await response.text();
        let data = null;
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (_err) {
            data = text;
          }
        }

        const result = data && typeof data === 'object' ? data : {};
        const rollbackReference = getDolphinRestoreRollbackReference(result);
        const writeCompleted = getDolphinRestoreWriteCompleted(result);
        const serviceStatus = result.service_status || result.restore?.status || result.route_status || 'unknown';
        const preRestoreBackupPath =
          result.pre_restore_backup_path ||
          result.restore?.pre_restore_backup_path ||
          rollbackReference?.backup_path ||
          null;
        const preRestoreBackupMetadataPath =
          result.pre_restore_backup_metadata_path ||
          result.restore?.pre_restore_backup_metadata_path ||
          rollbackReference?.backup_metadata_path ||
          null;

        if (!response.ok) {
          const detail =
            (result && typeof result.detail === 'string' && result.detail) ||
            (typeof data === 'string' && data) ||
            response.statusText ||
            'Dolphin GCPadNew.ini restore failed.';
          setDolphinRestoreState({
            status: serviceStatus,
            result,
            error: detail,
            correlationId: result.correlation_id || correlationId,
            rollbackReference,
            writeCompleted,
            preRestoreBackupPath,
            preRestoreBackupMetadataPath,
          });
          setPanelError(detail);
          showErrorToast('Dolphin restore failed', {
            message: detail,
            status: response.status,
            statusText: response.statusText,
          });
          logEvent('Dolphin GCPadNew.ini restore failed', {
            correlationId: result.correlation_id || correlationId,
            serviceStatus,
            writeCompleted,
          });
          return { status: serviceStatus, result, writeCompleted };
        }

        setDolphinRestoreState({
          status: serviceStatus,
          result,
          error: null,
          correlationId: result.correlation_id || correlationId,
          rollbackReference,
          writeCompleted,
          preRestoreBackupPath,
          preRestoreBackupMetadataPath,
        });

        if (serviceStatus === 'restored') {
          setToast({
            type: 'success',
            text: 'Dolphin GCPadNew.ini restore completed. Keep the pre-restore rollback reference.',
          });
        } else if (writeCompleted) {
          setToast({
            type: 'error',
            text: 'Live restore write completed, but final status was not successful. Keep rollback references.',
          });
        } else {
          setToast({
            type: 'error',
            text: `Dolphin restore returned ${serviceStatus}. Review the result before retrying.`,
          });
        }

        logEvent('Dolphin GCPadNew.ini restore received', {
          correlationId: result.correlation_id || correlationId,
          serviceStatus,
          writeCompleted,
        });
        return { status: serviceStatus, result, writeCompleted };
      } catch (err) {
        const detail = err.message ?? 'Dolphin GCPadNew.ini restore failed.';
        setDolphinRestoreState({
          status: 'error',
          result: null,
          error: detail,
          correlationId,
          rollbackReference: null,
          writeCompleted: false,
          preRestoreBackupPath: null,
          preRestoreBackupMetadataPath: null,
        });
        setPanelError(detail);
        showErrorToast('Dolphin restore failed', err);
        logEvent('Dolphin GCPadNew.ini restore failed', {
          correlationId,
          error: detail,
        });
        return { status: 'error', result: null, writeCompleted: false };
      } finally {
        setDolphinRestoreLoading(false);
      }
    },
    [logEvent, showErrorToast, wizDiagnosticModeActive],
  );

  const handlePCSX2KeyboardPreview = useCallback(
    async ({ mode = 'chat', sessionAudience = 'master_prep', silent = false } = {}) => {
      const wizMode = normalizeWizMode(mode);
      const wizSessionAudience = normalizeWizSessionAudience(sessionAudience, 'master_prep');
      const correlationId = generateCorrelationId('pcsx2-keyboard-preview');
      if (wizMode === 'voice' || wizDiagnosticModeActive) {
        const detail = resolveWizTemplate('voice_mode_write_request', {
          mode: 'voice',
          sessionAudience: wizSessionAudience,
        });
        setPcsx2PreviewState({
          status: 'blocked',
          result: null,
          error: detail,
          correlationId,
          lastRefreshedAt: null,
        });
        setPanelError(detail);
        if (!silent) showErrorToast('PCSX2 preview blocked in WIZ Diagnostic Mode', new Error(detail));
        return null;
      }
      setPcsx2PreviewLoading(true);
      setPcsx2PreviewState({
        status: 'previewing',
        result: null,
        error: null,
        correlationId,
        lastRefreshedAt: null,
      });
      setPanelError(null);
      logEvent('PCSX2 Keyboard INI preview requested', { correlationId });

      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.pcsx2KeyboardPreview}`, {
          method: 'POST',
          headers: buildStandardHeaders({
            panel: 'console-wizard',
            scope: PREVIEW_SCOPE,
            extraHeaders: {
              'Content-Type': 'application/json',
              'x-diagnostic-mode': 'false',
              'x-corr-id': correlationId,
              'x-wiz-mode': wizMode,
              'x-wiz-session-audience': wizSessionAudience,
            },
          }),
          body: JSON.stringify({
            correlation_id: correlationId,
          }),
        });

        const text = await response.text();
        let data = null;
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (_err) {
            data = text;
          }
        }

        if (!response.ok) {
          const detail =
            (data &&
              typeof data === 'object' &&
              data !== null &&
              typeof data.detail === 'string' &&
              data.detail) ||
            (typeof data === 'string' && data) ||
            response.statusText ||
            'PCSX2 Keyboard INI preview failed.';
          const error = new Error(detail);
          error.status = response.status;
          error.statusText = response.statusText;
          error.body = data;
          throw error;
        }

        const result = data && typeof data === 'object' ? data : {};
        setPcsx2PreviewState({
          status: 'previewed',
          result,
          error: null,
          correlationId: result.correlation_id || correlationId,
          lastRefreshedAt: new Date().toISOString(),
        });

        const processLocked = Boolean(result.preview?.process?.pcsx2_running);
        if (!silent) {
          setToast({
            type: processLocked ? 'warning' : 'success',
            text: processLocked
              ? 'PCSX2 preview refreshed. Close PCSX2 before applying or restoring.'
              : 'PCSX2 Keyboard INI preview refreshed.',
          });
        }
        logEvent('PCSX2 Keyboard INI preview received', {
          correlationId: result.correlation_id || correlationId,
          serviceStatus: result.service_status,
          processLocked,
        });
        return result;
      } catch (err) {
        const detail = safeControllerWizardDisplayText(
          err.message,
          'PCSX2 Keyboard INI preview failed.',
        );
        setPcsx2PreviewState({
          status: 'error',
          result: null,
          error: detail,
          correlationId,
          lastRefreshedAt: null,
        });
        setPanelError(detail);
        showErrorToast('PCSX2 preview failed', new Error(detail));
        logEvent('PCSX2 Keyboard INI preview failed', {
          correlationId,
          error: detail,
        });
        return null;
      } finally {
        setPcsx2PreviewLoading(false);
      }
    },
    [logEvent, showErrorToast, wizDiagnosticModeActive],
  );

  const handlePCSX2KeyboardApply = useCallback(
    async ({ previewOverride = null, mode = 'chat', sessionAudience = 'master_prep' } = {}) => {
      const wizMode = normalizeWizMode(mode);
      const wizSessionAudience = normalizeWizSessionAudience(sessionAudience, 'master_prep');
      const previewResult = previewOverride || pcsx2PreviewState.result;
      const correlationId =
        previewResult?.correlation_id
        || pcsx2PreviewState.correlationId
        || generateCorrelationId('pcsx2-keyboard-apply');

      const hasRequiredPreview =
        previewResult?.preview_hash
        && previewResult?.target_hash
        && previewResult?.proposed_hash
        && previewResult?.diff_hash;

      if (wizMode === 'voice' || wizDiagnosticModeActive) {
        const error = 'Switch to regular chat before applying PCSX2 Keyboard INI.';
        setPcsx2ApplyState({
          status: 'blocked',
          result: null,
          error,
          correlationId,
          backupReference: null,
          writeCompleted: false,
        });
        setPanelError(error);
        return;
      }

      if (!hasRequiredPreview) {
        const error = 'Refresh PCSX2 Keyboard INI preview before applying.';
        setPcsx2ApplyState({
          status: 'blocked',
          result: null,
          error,
          correlationId,
          backupReference: null,
          writeCompleted: false,
        });
        setPanelError(error);
        return;
      }

      setPcsx2ApplyLoading(true);
      setPcsx2ApplyState({
        status: 'applying',
        result: null,
        error: null,
        correlationId,
        backupReference: null,
        writeCompleted: false,
      });
      setPanelError(null);
      logEvent('PCSX2 Keyboard INI apply requested', { correlationId });

      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.pcsx2KeyboardApply}`, {
          method: 'POST',
          headers: buildStandardHeaders({
            panel: 'console-wizard',
            scope: MUTATION_SCOPE,
            extraHeaders: {
              'Content-Type': 'application/json',
              'x-diagnostic-mode': 'false',
              'x-corr-id': correlationId,
              'x-wiz-mode': wizMode,
              'x-wiz-session-audience': wizSessionAudience,
            },
          }),
          body: JSON.stringify({
            confirmation: PCSX2_KEYBOARD_APPLY_CONFIRMATION,
            preview_hash: previewResult.preview_hash,
            expected_target_hash: previewResult.target_hash,
            expected_proposed_hash: previewResult.proposed_hash,
            expected_diff_hash: previewResult.diff_hash,
            correlation_id: correlationId,
          }),
        });

        const text = await response.text();
        let data = null;
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (_err) {
            data = text;
          }
        }

        const result = data && typeof data === 'object' ? data : {};
        const serviceStatus = result.service_status || result.apply?.status || result.route_status || 'unknown';
        const backupReference = getPCSX2BackupReference(result);
        const writeCompleted = getPCSX2WriteCompleted(result, 'apply');

        if (response.status === 409) {
          const error = 'The PCSX2 config changed after preview. No write happened. Refresh preview before applying.';
          setPcsx2ApplyState({
            status: 'fingerprint_mismatch',
            result,
            error,
            correlationId: result.correlation_id || correlationId,
            backupReference,
            writeCompleted,
          });
          setPanelError(error);
          showErrorToast('PCSX2 apply blocked by stale preview', { message: error, status: 409 });
          logEvent('PCSX2 Keyboard INI apply stale preview', { correlationId });
          return { status: 'fingerprint_mismatch', result, writeCompleted };
        }

        if (response.status === 423) {
          const error = 'Close PCSX2 before applying the Keyboard INI.';
          setPcsx2ApplyState({
            status: 'blocked_process_running',
            result,
            error,
            correlationId: result.correlation_id || correlationId,
            backupReference,
            writeCompleted,
          });
          setPanelError(error);
          showErrorToast('PCSX2 apply blocked by running process', { message: error, status: 423 });
          logEvent('PCSX2 Keyboard INI apply process blocked', { correlationId });
          return { status: 'blocked_process_running', result, writeCompleted };
        }

        if (!response.ok) {
          const detail =
            (result && typeof result.detail === 'string' && result.detail) ||
            (typeof data === 'string' && data) ||
            response.statusText ||
            'PCSX2 Keyboard INI apply failed.';
          setPcsx2ApplyState({
            status: serviceStatus,
            result,
            error: detail,
            correlationId: result.correlation_id || correlationId,
            backupReference,
            writeCompleted,
          });
          setPanelError(detail);
          showErrorToast('PCSX2 apply failed', {
            message: detail,
            status: response.status,
            statusText: response.statusText,
          });
          logEvent('PCSX2 Keyboard INI apply failed', {
            correlationId: result.correlation_id || correlationId,
            serviceStatus,
            writeCompleted,
          });
          return { status: serviceStatus, result, writeCompleted };
        }

        setPcsx2ApplyState({
          status: serviceStatus,
          result,
          error: null,
          correlationId: result.correlation_id || correlationId,
          backupReference,
          writeCompleted,
        });
        setToast({
          type: serviceStatus === 'applied' || serviceStatus === 'no_changes' ? 'success' : 'warning',
          text: serviceStatus === 'applied'
            ? 'PCSX2 Keyboard INI apply completed. Keep the backup reference.'
            : `PCSX2 apply returned ${serviceStatus}. Review the result before retrying.`,
        });
        logEvent('PCSX2 Keyboard INI apply received', {
          correlationId: result.correlation_id || correlationId,
          serviceStatus,
          writeCompleted,
        });
        return { status: serviceStatus, result, writeCompleted };
      } catch (err) {
        const detail = safeControllerWizardDisplayText(
          err.message,
          'PCSX2 Keyboard INI apply failed.',
        );
        setPcsx2ApplyState({
          status: 'error',
          result: null,
          error: detail,
          correlationId,
          backupReference: null,
          writeCompleted: false,
        });
        setPanelError(detail);
        showErrorToast('PCSX2 apply failed', new Error(detail));
        logEvent('PCSX2 Keyboard INI apply failed', {
          correlationId,
          error: detail,
        });
        return { status: 'error', result: null, writeCompleted: false };
      } finally {
        setPcsx2ApplyLoading(false);
      }
    },
    [logEvent, pcsx2PreviewState, showErrorToast, wizDiagnosticModeActive],
  );

  const handlePCSX2KeyboardRestore = useCallback(
    async (restoreReference = {}, { mode = 'chat', sessionAudience = 'master_prep' } = {}) => {
      const wizMode = normalizeWizMode(mode);
      const wizSessionAudience = normalizeWizSessionAudience(sessionAudience, 'master_prep');
      const correlationId = generateCorrelationId('pcsx2-keyboard-restore');
      const targetPath = restoreReference.targetPath;
      const backupPath = restoreReference.backupPath;
      const backupMetadataPath = restoreReference.backupMetadataPath;

      if (wizMode === 'voice' || wizDiagnosticModeActive) {
        const error = 'Switch to regular chat before restoring PCSX2 Keyboard INI.';
        setPcsx2RestoreState({
          status: 'blocked',
          result: null,
          error,
          correlationId,
          writeCompleted: false,
          preRestoreBackupPath: null,
          preRestoreBackupMetadataPath: null,
        });
        setPanelError(error);
        return;
      }

      if (!targetPath || !backupPath || !backupMetadataPath) {
        const error = 'Restore requires backend-returned target_path, backup_path, and backup_metadata_path.';
        setPcsx2RestoreState({
          status: 'blocked',
          result: null,
          error,
          correlationId,
          writeCompleted: false,
          preRestoreBackupPath: null,
          preRestoreBackupMetadataPath: null,
        });
        setPanelError(error);
        return;
      }

      setPcsx2RestoreLoading(true);
      setPcsx2RestoreState({
        status: 'restoring',
        result: null,
        error: null,
        correlationId,
        writeCompleted: false,
        preRestoreBackupPath: null,
        preRestoreBackupMetadataPath: null,
      });
      setPanelError(null);
      logEvent('PCSX2 Keyboard INI restore requested', { correlationId });

      try {
        const response = await fetch(`${API_BASE}${ENDPOINTS.pcsx2KeyboardRestore}`, {
          method: 'POST',
          headers: buildStandardHeaders({
            panel: 'console-wizard',
            scope: MUTATION_SCOPE,
            extraHeaders: {
              'Content-Type': 'application/json',
              'x-diagnostic-mode': 'false',
              'x-corr-id': correlationId,
              'x-wiz-mode': wizMode,
              'x-wiz-session-audience': wizSessionAudience,
            },
          }),
          body: JSON.stringify({
            target_path: targetPath,
            backup_path: backupPath,
            backup_metadata_path: backupMetadataPath,
            confirmation: PCSX2_KEYBOARD_RESTORE_CONFIRMATION,
            correlation_id: correlationId,
          }),
        });

        const text = await response.text();
        let data = null;
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (_err) {
            data = text;
          }
        }

        const result = data && typeof data === 'object' ? data : {};
        const serviceStatus = result.service_status || result.restore?.status || result.route_status || 'unknown';
        const writeCompleted = getPCSX2WriteCompleted(result, 'restore');
        const preRestoreBackup = result.pre_restore_backup || result.restore?.pre_restore_backup || null;
        const preRestoreBackupPath = preRestoreBackup?.backup_path || null;
        const preRestoreBackupMetadataPath = preRestoreBackup?.backup_metadata_path || null;

        if (response.status === 423) {
          const error = 'Close PCSX2 before restoring the Keyboard INI.';
          setPcsx2RestoreState({
            status: 'blocked_process_running',
            result,
            error,
            correlationId: result.correlation_id || correlationId,
            writeCompleted,
            preRestoreBackupPath,
            preRestoreBackupMetadataPath,
          });
          setPanelError(error);
          showErrorToast('PCSX2 restore blocked by running process', { message: error, status: 423 });
          logEvent('PCSX2 Keyboard INI restore process blocked', { correlationId });
          return;
        }

        if (!response.ok) {
          const detail =
            (result && typeof result.detail === 'string' && result.detail) ||
            (typeof data === 'string' && data) ||
            response.statusText ||
            'PCSX2 Keyboard INI restore failed.';
          setPcsx2RestoreState({
            status: serviceStatus,
            result,
            error: detail,
            correlationId: result.correlation_id || correlationId,
            writeCompleted,
            preRestoreBackupPath,
            preRestoreBackupMetadataPath,
          });
          setPanelError(detail);
          showErrorToast('PCSX2 restore failed', {
            message: detail,
            status: response.status,
            statusText: response.statusText,
          });
          logEvent('PCSX2 Keyboard INI restore failed', {
            correlationId: result.correlation_id || correlationId,
            serviceStatus,
            writeCompleted,
          });
          return;
        }

        setPcsx2RestoreState({
          status: serviceStatus,
          result,
          error: null,
          correlationId: result.correlation_id || correlationId,
          writeCompleted,
          preRestoreBackupPath,
          preRestoreBackupMetadataPath,
        });
        setToast({
          type: serviceStatus === 'restored' ? 'success' : 'warning',
          text: serviceStatus === 'restored'
            ? 'PCSX2 Keyboard INI restore completed. Keep the pre-restore backup reference.'
            : `PCSX2 restore returned ${serviceStatus}. Review the result before retrying.`,
        });
        logEvent('PCSX2 Keyboard INI restore received', {
          correlationId: result.correlation_id || correlationId,
          serviceStatus,
          writeCompleted,
        });
      } catch (err) {
        const detail = safeControllerWizardDisplayText(
          err.message,
          'PCSX2 Keyboard INI restore failed.',
        );
        setPcsx2RestoreState({
          status: 'error',
          result: null,
          error: detail,
          correlationId,
          writeCompleted: false,
          preRestoreBackupPath: null,
          preRestoreBackupMetadataPath: null,
        });
        setPanelError(detail);
        showErrorToast('PCSX2 restore failed', new Error(detail));
        logEvent('PCSX2 Keyboard INI restore failed', {
          correlationId,
          error: detail,
        });
      } finally {
        setPcsx2RestoreLoading(false);
      }
    },
    [logEvent, showErrorToast, wizDiagnosticModeActive],
  );

  const recordActivity = useCallback((ids, description) => {
    if (!ids?.length) return;
    const timestamp = new Date().toISOString();
    setLastActions((prev) => {
      const next = { ...prev };
      ids.forEach((id) => {
        next[id] = { description, timestamp };
      });
      return next;
    });
  }, []);

  const handleWizardCapabilityAction = useCallback(async (action, meta = {}) => {
    const capabilityId = String(action?.capabilityId || '').trim();
    const actionName = String(action?.action || '').trim().toLowerCase();
    const mode = normalizeWizMode(action?.mode || meta.mode);
    const sessionAudience = normalizeWizSessionAudience(
      action?.sessionAudience || meta.sessionAudience,
      'master_prep',
    );
    const capability = WIZ_CAPABILITY_REGISTRY[capabilityId];
    const actionPolicy = capability?.actions?.[actionName] || null;

    if (!capability || !actionPolicy) {
      return { message: 'That capability action is not available for Wiz.' };
    }

    if (WIZ_EXECUTABLE_ACTIONS.has(actionName) && mode === 'voice') {
      return {
        message: resolveWizTemplate('voice_mode_write_request', {
          mode: 'voice',
          sessionAudience,
        }),
      };
    }

    if (WIZ_WRITE_ACTIONS.has(actionName) && capability.access !== 'writable') {
      return {
        message: resolveWizTemplate('backend_rejected_voice_write', {
          mode,
          sessionAudience,
        }),
      };
    }

    if (capabilityId === WIZ_GAMEPAD_INPUT_TEST_CAPABILITY_ID) {
      if (actionName === 'cancel' || actionName === 'stop') {
        return cancelWizardDiagnosticInputTest();
      }
      if (actionName === 'start') {
        return startWizardDiagnosticInputTest(action.payload || {}, mode === 'voice' ? 'voice' : 'chat');
      }
      return { message: 'That Wizard input test action is not available.' };
    }

    if (capabilityId === WIZ_PCSX2_CAPABILITY_ID && actionName === 'preview') {
      await handlePCSX2KeyboardPreview({ mode, sessionAudience });
      return { message: 'PCSX2 preview is ready for review.' };
    }

    if (capabilityId === WIZ_PCSX2_CAPABILITY_ID && actionName === 'apply') {
      if (!isCapabilityStateFresh(pcsx2PreviewState.lastRefreshedAt)) {
        await handlePCSX2KeyboardPreview({ mode: 'chat', sessionAudience, silent: true });
        return {
          message: resolveWizTemplate('stale_preview', {
            mode: 'chat',
            sessionAudience,
          }),
        };
      }
      const applyResult = await handlePCSX2KeyboardApply({ mode: 'chat', sessionAudience });
      if (applyResult?.status === 'applied' || applyResult?.status === 'no_changes') {
        return { message: resolveWizTemplate('apply_success', { mode: 'chat', sessionAudience }) };
      }
      if (applyResult?.status === 'blocked_process_running') {
        return {
          message: resolveWizTemplate('pcsx2_running_write_blocked', {
            mode: 'chat',
            sessionAudience,
          }),
        };
      }
      return { message: 'PCSX2 apply did not complete. Review the lane result before retrying.' };
    }

    if (capabilityId === WIZ_PCSX2_CAPABILITY_ID && actionName === 'restore') {
      const backupReference = pcsx2ApplyState.backupReference;
      if (!backupReference) {
        return { message: 'Restore is available after a PCSX2 apply returns a backup reference.' };
      }
      await handlePCSX2KeyboardRestore(backupReference, { mode: 'chat', sessionAudience });
      return { message: 'PCSX2 restore request completed. Review the restore result in the lane.' };
    }

    const genericEmulator = WIZ_GENERIC_PATCH_CAPABILITY_TO_EMULATOR[capabilityId];
    if (genericEmulator) {
      const label = WIZ_GENERIC_CAPABILITY_LABELS[genericEmulator] || capability.name || genericEmulator;
      const genericPreviewHandlers = {
        yuzu: handleYuzuControllerConfigPreview,
        rpcs3: handleRPCS3ControllerConfigPreview,
        ppsspp: handlePPSSPPControllerConfigPreview,
        duckstation: handleDuckStationControllerConfigPreview,
        redream: handleRedreamControllerConfigPreview,
      };

      if (actionName === 'preview') {
        const previewHandler = genericPreviewHandlers[genericEmulator];
        if (previewHandler) {
          await previewHandler();
        } else {
          await handleWizardGenericCapabilityPreview(genericEmulator);
        }
        return { message: `${label} preview is ready for review.` };
      }

      if (actionName === 'apply') {
        const patch = getWizardCapabilityPatch(action);
        if (!patch) {
          return {
            message: `${label} apply needs an explicit flat key/value patch from a reviewed preview. I did not write anything.`,
          };
        }
        const nonStringKey = Object.entries(patch).find(([, value]) => typeof value !== 'string');
        if (nonStringKey) {
          return {
            message: `${label} apply was blocked because patch values must be strings. I did not write anything.`,
          };
        }
        const result = await handleWizardGenericApply(genericEmulator, patch);
        if (result?.status === 'applied') {
          const validationStatus = result.validation?.status || 'not reported';
          return { message: `${label} apply completed. Validation status: ${validationStatus}; backup is available for restore.` };
        }
        if (result?.status === 'no_changes') {
          return { message: `${label} did not change because the submitted patch keys did not match the live config. Refresh preview and adjust the keys.` };
        }
        return { message: `${label} apply returned ${result?.status || 'unknown'}. ${result?.reason || 'Review the lane result before retrying.'}` };
      }

      if (actionName === 'restore') {
        const result = await handleWizardGenericRestore(genericEmulator);
        if (result?.status === 'restored') {
          return { message: `${label} restore completed from the latest Wizard backup.` };
        }
        return { message: `${label} restore returned ${result?.status || 'unknown'}. ${result?.reason || 'Review the lane result before retrying.'}` };
      }
    }

    const structuredEmulator = WIZ_STRUCTURED_CAPABILITY_TO_EMULATOR[capabilityId];
    if (structuredEmulator === 'dolphin') {
      if (actionName === 'preview') {
        const desiredBindingsBySection =
          action.desiredBindingsBySection ||
          action.desired_bindings_by_section ||
          action.payload?.desiredBindingsBySection ||
          action.payload?.desired_bindings_by_section ||
          null;
        const desiredBindingsText =
          action.desiredBindingsText ||
          action.payload?.desiredBindingsText ||
          action.payload?.desired_bindings_text ||
          '';
        if (!desiredBindingsBySection || typeof desiredBindingsBySection !== 'object') {
          return {
            message: 'Dolphin preview needs explicit desired GCPadNew bindings. Open the Dolphin lane or provide desired_bindings_by_section before writing.',
          };
        }
        await handleDolphinGcpadNewPreview(desiredBindingsBySection, desiredBindingsText);
        return { message: 'Dolphin GCPadNew preview is ready for review.' };
      }

      if (actionName === 'apply') {
        const result = await handleDolphinGcpadNewApply();
        if (result?.status === 'applied') {
          return { message: 'Dolphin GCPadNew apply completed. A rollback reference is available.' };
        }
        return { message: `Dolphin GCPadNew apply returned ${result?.status || 'blocked'}. Review the guarded Dolphin lane before retrying.` };
      }

      if (actionName === 'restore') {
        const restoreReference =
          action.restoreReference ||
          action.payload?.restoreReference ||
          dolphinApplyState.rollbackReference ||
          {};
        const result = await handleDolphinGcpadNewRestore(restoreReference);
        if (result?.status === 'restored') {
          return { message: 'Dolphin GCPadNew restore completed. A pre-restore rollback backup was retained.' };
        }
        return { message: `Dolphin GCPadNew restore returned ${result?.status || 'blocked'}. Review the guarded Dolphin lane before retrying.` };
      }
    }

    if (structuredEmulator === 'cemu') {
      if (actionName === 'preview') {
        await handleCemuControllerProfilePreview();
        return { message: 'Cemu controller profile preview is ready for review.' };
      }
      if (actionName === 'apply') {
        if (!cemuApplyArmed) {
          return {
            message: 'Cemu apply needs the guarded Cemu lane: preview, proposed diff, backup, pre-flight, and the Apply arm checkbox. I did not write anything.',
          };
        }
        await handleCemuControllerProfileApply();
        return { message: 'Cemu apply request was handed to the guarded lane. Review the Cemu result before retrying.' };
      }
      if (actionName === 'restore') {
        if (!cemuRestoreArmed) {
          return {
            message: 'Cemu restore needs a selected eligible backup and the Restore arm checkbox in the Cemu lane. I did not write anything.',
          };
        }
        await handleCemuControllerProfileRestore();
        return { message: 'Cemu restore request was handed to the guarded lane. Review the Cemu result before retrying.' };
      }
    }


    return { message: 'That Wiz capability action is not supported yet.' };
  }, [
    cancelWizardDiagnosticInputTest,
    cemuApplyArmed,
    cemuRestoreArmed,
    dolphinApplyState.rollbackReference,
    handleCemuControllerProfileApply,
    handleCemuControllerProfilePreview,
    handleCemuControllerProfileRestore,
    handleDolphinGcpadNewApply,
    handleDolphinGcpadNewPreview,
    handleDolphinGcpadNewRestore,
    handleDuckStationControllerConfigPreview,
    handlePCSX2KeyboardApply,
    handlePCSX2KeyboardPreview,
    handlePCSX2KeyboardRestore,
    handlePPSSPPControllerConfigPreview,
    handleRPCS3ControllerConfigPreview,
    handleRedreamControllerConfigPreview,
    handleVita3KControllerConfigPreview,
    handleWizardGenericApply,
    handleWizardGenericCapabilityPreview,
    handleWizardGenericRestore,
    handleXeniaControllerConfigPreview,
    handleYuzuControllerConfigPreview,
    pcsx2ApplyState.backupReference,
    pcsx2PreviewState.lastRefreshedAt,
    startWizardDiagnosticInputTest,
  ]);

  const shouldAutoExecuteWizardCapability = useCallback((action = {}, context = {}) => {
    const capabilityId = String(action.capabilityId || '').trim();
    const actionName = String(action.action || '').trim().toLowerCase();
    if (capabilityId !== WIZ_GAMEPAD_INPUT_TEST_CAPABILITY_ID) return false;
    if (!['start', 'cancel', 'stop'].includes(actionName)) return false;
    return context.mode === 'voice' || wizDiagnosticModeActive;
  }, [wizDiagnosticModeActive]);

  useEffect(() => {
    let cancelled = false;

    const checkChuckMapping = async () => {
      try {
        const data = await fetchJSON('/api/local/controller/mapping');
        if (cancelled) return;

        const mappingMissing = Array.isArray(data)
          ? data.length === 0
          : (data && typeof data === 'object'
            ? Object.keys(data).length === 0
            : !data);

        setChuckMappingMissing(mappingMissing);
      } catch (err) {
        if (cancelled) return;
        setChuckMappingMissing(err?.status === 404);
      }
    };

    checkChuckMapping();

    return () => {
      cancelled = true;
    };
  }, [fetchJSON]);

  const refreshAll = useCallback(async () => {
    setPanelError(null);
    setScanInFlight(true);
    setHealthUnavailable(false);
    setHealthMessage(null);
    logEvent('Scan started');

    try {
      const response = await fetchJSON(ENDPOINTS.emulators);
      const rawEmulators = response?.emulators ?? [];
      const normalizedEmulators = Array.isArray(rawEmulators)
        ? rawEmulators.map(normalizeEmulator)
        : [];

      let emulatorsWithWriteStatus = normalizedEmulators;
      try {
        const writeStatusResponse = await fetchJSON(ENDPOINTS.generateConfigs, {
          method: 'POST',
          scope: PREVIEW_SCOPE,
          body: { dry_run: true },
        });
        const writeStatusById = new Map(
          (writeStatusResponse?.results || [])
            .map((entry) => [String(entry.emulator || entry.id || '').toLowerCase(), entry])
            .filter(([id]) => Boolean(id)),
        );
        emulatorsWithWriteStatus = normalizedEmulators.map((emu) => {
          const writeStatus = writeStatusById.get(emu.id);
          if (!writeStatus) return emu;
          return {
            ...emu,
            capability: {
              ...emu.capability,
              liveConfigStatus: writeStatus.real_config_status || emu.capability?.liveConfigStatus || '',
              reason: writeStatus.real_config_reason || emu.capability?.reason || '',
            },
            realConfigStatus: writeStatus.real_config_status || '',
            realConfigFile: writeStatus.real_config_file || '',
            realConfigReason: writeStatus.real_config_reason || '',
          };
        });
      } catch (err) {
        console.warn('[ConsoleWizard] Live config write-status dry run failed', err);
      }

      const uniqueEmulators = emulatorsWithWriteStatus
        .reduce((acc, emu) => {
          if (!acc.find(e => e.id === emu.id)) {
            acc.push(emu);
          }
          return acc;
        }, []);
      const defaultVisibleEmulators = uniqueEmulators.filter(isDefaultWizardDomain);
      const hiddenAuditEmulators = uniqueEmulators.filter(
        (emu) => !isDefaultWizardDomain(emu) && !isWizardDeferredEmulator(emu),
      );

      setEmulators(defaultVisibleEmulators);
      setAuditEmulators(hiddenAuditEmulators);
      logEvent('Emulator scan loaded', {
        count: defaultVisibleEmulators.length,
        auditHiddenCount: hiddenAuditEmulators.length,
        duplicatesRemoved: normalizedEmulators.length - uniqueEmulators.length,
      });
      setBackendDisconnected(false);
      setBackendDisconnectMessage('');
    } catch (err) {
      const friendly = describeBackendError(err, 'Unable to load console emulator list.');
      setPanelError(friendly);
      if (err?.status === 0 || err?.status === 502 || err?.status === 503 || err?.status === 504) {
        setBackendDisconnected(true);
        setBackendDisconnectMessage(friendly);
      } else {
        setBackendDisconnected(false);
        setBackendDisconnectMessage('');
      }
      showErrorToast('Failed to scan emulators', err);
      console.error('[ConsoleWizard] Emulator scan failed', err);
    }

    try {
      const healthData = await fetchJSON(ENDPOINTS.health);
      // Backend returns: { status: [array of emulator health objects] }
      // Transform to frontend format: { status: overall, emulators: [...] }
      const emulatorHealthArray = (healthData?.status ?? []).filter(isWizardHandheldEmulator);

      // Calculate overall status from emulator statuses
      let overallStatus = 'healthy';
      if (emulatorHealthArray.some((e) => e.status === 'corrupted')) {
        overallStatus = 'error';  // Only corrupted configs are errors
      } else if (emulatorHealthArray.some((e) => e.status === 'missing' || e.status === 'modified')) {
        overallStatus = 'warning';  // Missing/modified defaults are warnings (user needs to set defaults)
      }

      const transformedHealth = {
        status: overallStatus,
        emulators: emulatorHealthArray.map((e) => {
          let mappedStatus = 'ok';
          if (e.status === 'modified') mappedStatus = 'modified';
          else if (e.status === 'missing') mappedStatus = 'no_default_snapshot';
          else if (e.status === 'corrupted') mappedStatus = 'corrupted_config';
          else if (e.status === 'pending_defaults') mappedStatus = 'ok';

          return {
            id: e.emulator,
            status: mappedStatus,
            details: e.details,
            currentFile: e.current_file,
            defaultsFile: e.defaults_file,
          };
        }),
      };

      setHealth(transformedHealth);
      setHealthUnavailable(false);
      setHealthMessage(null);
      setBackendDisconnected(false);
      setBackendDisconnectMessage('');
      logEvent('Health loaded', {
        status: overallStatus,
        emulatorCount: transformedHealth.emulators.length,
      });
    } catch (err) {
      const friendly = describeBackendError(err, 'Console Wizard health status is unavailable. Try again shortly.');
      setHealthUnavailable(true);
      setHealthMessage(friendly);
      if (err?.status === 0 || err?.status === 502 || err?.status === 503 || err?.status === 504) {
        setBackendDisconnected(true);
        setBackendDisconnectMessage(friendly);
      } else {
        setBackendDisconnected(false);
        setBackendDisconnectMessage('');
      }
      setHealth((prev) => prev ?? { status: 'warning', emulators: [] });
      showErrorToast('Health check failed', err);
      console.warn('[ConsoleWizard] Health load failed', err);
    }

    // Fetch Chuck sync status
    try {
      const chuckStatusData = await fetchJSON('/api/local/console_wizard/status/chuck');
      setChuckStatus(chuckStatusData);
      logEvent('Chuck status loaded', {
        currentHash: chuckStatusData?.currentMappingHash,
        lastSyncedHash: chuckStatusData?.lastSyncedHash,
        isOutOfSync: chuckStatusData?.isOutOfSync,
      });
    } catch (err) {
      // Chuck status not critical, just log and continue
      setChuckStatus(null);
      console.warn('[ConsoleWizard] Chuck status load failed', err);
    }

    setScanInFlight(false);
    setInitialLoading(false);
  }, [fetchJSON, logEvent, showErrorToast, describeBackendError]);

  const processOperationResult = useCallback(
    (result, description, fallbackIds = []) => {
      if (!result) return;
      if (result.preview) {
        setPreviewResult(result.preview);
      }
      if (Array.isArray(result.quirks)) {
        setQuirkResults(result.quirks);
      }
      if (result.requiresRestart) {
        setRequiresRestart(true);
      }
      const affectedIds =
        result.preview?.emulators?.map((entry) => entry.id) ?? fallbackIds;
      recordActivity(affectedIds, description);

      const toastText = result.backupPath
        ? `Configs updated. Backups saved under ${result.backupPath}`
        : description;

      setToast({
        type: 'success',
        text: toastText,
        actionLabel: result.quirks?.length ? 'View actions & quirks' : null,
        actionHandler: result.quirks?.length
          ? () => {
            if (affectedIds.length) {
              setSelectedEmulatorId(affectedIds[0]);
              setDetailsTab('quirks');
            }
            setToast(null);
          }
          : null,
      });

      refreshAll();
    },
    [recordActivity, refreshAll],
  );

  const handlePreview = useCallback(
    async (request = {}, context = 'configs') => {
      console.log('[ConsoleWizard] handlePreview called', { request, context });
      if (chuckMappingMissing && (context === 'configs' || context === 'chuck')) {
        const detail = 'Waiting for Controller Chuck mapping before config generation. Wizard emulator/domain awareness remains read-only.';
        setPanelError(null);
        setPreviewError(detail);
        setToast({
          type: 'warning',
          text: detail,
        });
        return;
      }
      setPanelError(null);
      setPendingExecution(null);
      setPreviewModalOpen(true);
      console.log('[ConsoleWizard] setPreviewModalOpen(true) called');
      setPreviewLoading(true);
      setPreviewError(null);

      const normalizedRequest = { ...(request ?? {}) };

      previewRequestRef.current = normalizedRequest;
      previewContextRef.current = context;

      logEvent('Preview requested', {
        context,
        emulatorIds: normalizedRequest.emulatorIds ?? 'all',
      });

      try {
        let endpoint, payload;

        if (context === 'configs') {
          endpoint = ENDPOINTS.generateConfigs;
          payload = {
            dry_run: true,
          };
          // Only include emulators if we have specific IDs to target
          if (normalizedRequest.emulatorIds && normalizedRequest.emulatorIds.length > 0) {
            payload.emulators = normalizedRequest.emulatorIds;
          }
        } else if (context === 'chuck') {
          endpoint = ENDPOINTS.syncFromChuck;
          payload = {
            force: false,
            dry_run: true,
          };
          // Only include emulators if we have specific IDs to target
          if (normalizedRequest.emulatorIds && normalizedRequest.emulatorIds.length > 0) {
            payload.emulators = normalizedRequest.emulatorIds;
          }
        }

        const response = await fetchJSON(endpoint, {
          method: 'POST',
          scope: PREVIEW_SCOPE,
          body: payload,
        });

        // Transform backend response to frontend preview format
        const backendResults = (response?.results ?? []).filter(isWizardHandheldEmulator);
        const transformedEmulators = backendResults
          .filter((result) => result.has_changes)
          .map((result) => {
            const relativePath = result.target_file || `${result.emulator}.json`;
            const diffText = result.diff || '';
            const diffStats = summarizeUnifiedDiff(diffText);
            return {
              id: result.emulator,
              displayName: result.emulator,
              files: [
                {
                  relativePath,
                  path: relativePath,
                  changeType: 'modified',
                  before: '', // Backend provides unified diff, not separate before/after
                  after: diffText,
                  diff: diffText,
                  unifiedDiff: diffText,
                  additions: diffStats.additions,
                  removals: diffStats.removals,
                },
              ],
            };
          });

        const mappingSource = getMappingSourceMeta(response);
        const preview = {
          dryRun: response?.dry_run ?? true,
          emulators: transformedEmulators,
          summary: `Preview for ${transformedEmulators.length} Console Wizard snapshot file(s) with changes`,
          mappingSource,
          sourceContext: context,
          previewFingerprint: response?.preview_fingerprint || null,
          ...getPreviewReadOnlyState({ mappingSource, sourceContext: context }),
        };

        setPreviewResult(preview);
        setPreviewError(null);
        logEvent('Preview received', {
          context,
          emulatorCount: preview?.emulators?.length ?? 0,
        });
        if (!preview?.emulators?.length) {
          setToast({
            type: 'info',
            text: 'No config changes detected for the selected scope.',
          });
        }
      } catch (err) {
        let detail = err.message ?? 'Preview failed.';

        // Check for incomplete_mapping error
        if (err.body && typeof err.body === 'object') {
          const errorData = err.body.detail || err.body;
          if (errorData.error === 'incomplete_mapping') {
            const missingKeys = errorData.missing_keys || [];
            detail = `Controller Chuck's mapping is incomplete. Please open Controller Chuck and configure the missing buttons: ${missingKeys.join(', ')}`;
          }
        }

        setPanelError(detail);
        setPreviewError(detail);
        showErrorToast('Preview failed', err);
        console.error('[ConsoleWizard] Preview failed', err);
      } finally {
        setPreviewLoading(false);
      }
    },
    [chuckMappingMissing, fetchJSON, logEvent, showErrorToast],
  );

  const handleClosePreviewModal = useCallback(() => {
    setPreviewModalOpen(false);
    setPreviewError(null);
  }, []);

  const handleApplyPreview = useCallback(() => {
    if (!previewRequestRef.current) {
      const err = new Error('Run a preview before applying changes.');
      setPanelError(err.message);
      showErrorToast('Apply aborted', err);
      return;
    }
    if (!previewResult?.emulators?.length) {
      const err = new Error('No config changes are queued for apply.');
      setPanelError(err.message);
      showErrorToast('Apply aborted', err);
      return;
    }

    const emulatorCount = previewResult.emulators.length;
    const fileCount = previewResult.emulators.reduce(
      (total, entry) => total + (entry.files?.length ?? 0),
      0,
    );
    const names = previewResult.emulators.map((entry) => entry.displayName || entry.id);
    const summaryPrefix =
      previewContextRef.current === 'chuck'
        ? 'Sync Controller Chuck mappings into Wiz emulator configs'
        : 'Apply Console Wizard snapshot changes from cabinet/Chuck controls.json';
    const display = `${summaryPrefix} for ${emulatorCount} emulator${emulatorCount === 1 ? '' : 's'} and ${fileCount} file${fileCount === 1 ? '' : 's'}: ${names.join(', ')}.`;
    const mappingSource = previewResult.mappingSource || WIZARD_MAPPING_SOURCE_FALLBACK;

    setPendingExecution({
      display,
      payload: {
        context: previewContextRef.current,
        emulator_ids:
          previewRequestRef.current.emulatorIds && previewRequestRef.current.emulatorIds.length > 0
            ? previewRequestRef.current.emulatorIds
            : null,
        preview_summary: previewResult.summary || display,
        preview_fingerprint: previewResult.previewFingerprint,
        confirmed: true,
      },
    });
    setToast({
      type: 'info',
      text: 'Config changes staged. Press EXECUTE to write them to disk.',
    });
    logEvent('ExecutionCard queued', {
      context: previewContextRef.current,
      emulatorCount,
      fileCount,
    });
    handleClosePreviewModal();
  }, [
    previewResult,
    handleClosePreviewModal,
    logEvent,
    showErrorToast,
  ]);

  const handleExecutePreviewApply = useCallback(async (payload) => {
    setApplyInFlight(true);
    setPanelError(null);

    try {
      const response = await fetchJSON('/api/local/console/apply-config', {
        method: 'POST',
        scope: MUTATION_SCOPE,
        body: payload,
      });

      if (response?.status !== 'applied') {
        throw new Error(response?.message || 'Apply failed.');
      }

      const applySummary = summarizeGenerateConfigResponse(response);
      setAutoConfigSummary(applySummary);

      const affectedEmulatorIds = uniqueList(
        response?.emulators?.length
          ? response.emulators
          : (previewResult?.emulators?.map((entry) => entry.id) ?? []),
      ).filter((id) => isWizardHandheldEmulator({ id }));

      processOperationResult(
        {
          success: true,
          preview: null,
          quirks: [],
          requiresRestart: false,
          backupPath: null,
        },
        payload.context === 'chuck'
          ? 'Console emulators synced from Controller Chuck.'
          : 'Config changes applied.',
        affectedEmulatorIds,
      );

      setToast({
        type: applySummary.liveConfigIssues.length ? 'warning' : 'success',
        text: `Apply complete from ${applySummary.mapping_source}: ${applySummary.realEmulatorFiles.length} live emulator config file${applySummary.realEmulatorFiles.length === 1 ? '' : 's'} written, ${applySummary.snapshotFiles.length} Wizard snapshot file${applySummary.snapshotFiles.length === 1 ? '' : 's'} written, ${applySummary.liveConfigIssues.length} live target${applySummary.liveConfigIssues.length === 1 ? '' : 's'} not written.`,
      });
      setPendingExecution(null);
      logEvent('Apply finished', {
        context: payload.context,
        success: true,
        written: response?.files?.length ?? 0,
      });
    } catch (err) {
      const detail = err.message ?? 'Apply failed.';
      setPanelError(detail);
      showErrorToast('Apply failed', err);
      logEvent('Apply failed', {
        context: payload?.context ?? previewContextRef.current,
        error: detail,
      });
      throw err;
    } finally {
      setApplyInFlight(false);
    }
  }, [
    fetchJSON,
    previewResult,
    processOperationResult,
    logEvent,
    showErrorToast,
  ]);

  const handleCancelPreviewApply = useCallback(() => {
    setPendingExecution(null);
    setToast({
      type: 'info',
      text: 'Config apply was cancelled before execution.',
    });
    logEvent('ExecutionCard cancelled', {
      context: previewContextRef.current,
    });
  }, [logEvent]);

  const handleRestoreEmulator = useCallback(
    async (emulatorId) => {
      const emulator = emulators.find((entry) => entry.id === emulatorId);
      const label = emulator?.displayName ?? emulatorId;
      logEvent('Restore started', { emulatorId });
      setRestoringEmulatorId(emulatorId);
      setPanelError(null);
      try {
        const preview = await fetchJSON(
          `/api/local/console_wizard/restore/${encodeURIComponent(emulatorId)}`,
          {
            method: 'POST',
            scope: PREVIEW_SCOPE,
            body: { dry_run: true },
          },
        );
        if (!window.confirm(
          `Restore ${label} from its default snapshot? Backend preview: ${preview?.reason || preview?.status || 'ready'}.`,
        )) {
          logEvent('Restore cancelled after preview', { emulatorId });
          return;
        }
        const response = await fetchJSON(
          `/api/local/console_wizard/restore/${encodeURIComponent(emulatorId)}`,
          {
            method: 'POST',
            scope: MUTATION_SCOPE,
            body: {
              dry_run: false,
              preview_fingerprint: preview?.preview_fingerprint,
              confirmed: true,
            },
          },
        );

        // Transform backend response
        const transformedResult = {
          success: response?.restored ?? false,
          preview: null,
          quirks: [],
          requiresRestart: false,
          backupPath: response?.backup_path ?? null,
        };

        processOperationResult(
          transformedResult,
          `Restored ${emulatorId} Wizard snapshot from default snapshot.`,
          [emulatorId],
        );
        logEvent('Restore finished', { emulatorId, success: true });
      } catch (err) {
        setPanelError(err.message ?? 'Restore failed.');
        showErrorToast('Restore failed', err);
        logEvent('Restore failed', { emulatorId, error: err?.message });
      } finally {
        setRestoringEmulatorId(null);
      }
    },
    [emulators, fetchJSON, processOperationResult, logEvent, showErrorToast],
  );

  const handleRestoreAll = useCallback(async () => {
    if (!emulators.length) return;
    logEvent('Restore all started', { count: emulators.length });
    setRestoringAll(true);
    setPanelError(null);
    try {
      const preview = await fetchJSON(ENDPOINTS.restoreAll, {
        method: 'POST',
        scope: PREVIEW_SCOPE,
        body: { dry_run: true },
      });
      if (!window.confirm(
        `Restore all Wizard configs from defaults? Backend preview checked ${preview?.results?.length ?? 0} emulator lanes.`,
      )) {
        logEvent('Restore all cancelled after preview');
        return;
      }
      const response = await fetchJSON(ENDPOINTS.restoreAll, {
        method: 'POST',
        scope: MUTATION_SCOPE,
        body: {
          dry_run: false,
          preview_fingerprint: preview?.preview_fingerprint,
          confirmed: true,
        },
      });

      // Transform backend response
      const backendResults = (response?.results ?? []).filter(isWizardHandheldEmulator);
      const restoredEmulatorIds = backendResults
        .filter((r) => r.restored)
        .map((r) => r.emulator);

      const transformedResult = {
        success: restoredEmulatorIds.length > 0,
        preview: null,
        quirks: [],
        requiresRestart: false,
        backupPath: null,
      };

      processOperationResult(
        transformedResult,
        'All Wizard snapshots restored from default snapshots.',
        restoredEmulatorIds.length > 0 ? restoredEmulatorIds : emulators.map((emu) => emu.id),
      );
      logEvent('Restore all finished', { success: true });
    } catch (err) {
      setPanelError(err.message ?? 'Restore all failed.');
      showErrorToast('Restore all failed', err);
      logEvent('Restore all failed', { error: err?.message });
    } finally {
      setRestoringAll(false);
    }
  }, [emulators, fetchJSON, processOperationResult, logEvent, showErrorToast]);

  const handleSetDefaults = useCallback(async () => {
    if (!emulators.length) return;
    if (!window.confirm('Replace the saved Wizard default snapshots with the current configs?')) return;
    logEvent('Defaults snapshot started', { count: emulators.length });
    setSettingDefaults(true);
    setPanelError(null);
    try {
      const result = await fetchJSON(ENDPOINTS.setDefaults, {
        method: 'POST',
        scope: MUTATION_SCOPE,
        body: { emulators: null, confirmed: true },
      });
      const resultsArray = (result?.results ?? []).filter(isWizardHandheldEmulator);
      setToast({
        type: 'success',
        text: `Snapshot captured for ${resultsArray.length} emulator(s).`,
      });
      refreshAll();
      logEvent('Defaults snapshot finished', { count: resultsArray.length });
    } catch (err) {
      setPanelError(err.message ?? 'Unable to snapshot defaults.');
      showErrorToast('Defaults snapshot failed', err);
      logEvent('Defaults snapshot failed', { error: err?.message });
    } finally {
      setSettingDefaults(false);
    }
  }, [emulators.length, fetchJSON, refreshAll, logEvent, showErrorToast]);

  const handleBannerReview = useCallback(() => {
    setStatusFilter('attention');
    if (tableRef.current) {
      tableRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, []);

  const handlePreviewAll = useCallback(() => {
    handlePreview({}, 'configs');
  }, [handlePreview]);

  const handleRetryPreview = useCallback(() => {
    if (!previewRequestRef.current) return;
    handlePreview(previewRequestRef.current, previewContextRef.current);
  }, [handlePreview]);

  const handlePreviewSingle = useCallback(
    (emulatorId) => {
      console.log('[ConsoleWizard] handlePreviewSingle called with emulatorId:', emulatorId);
      handlePreview({ emulatorIds: [emulatorId] }, 'configs');
    },
    [handlePreview],
  );

  const handleChuckPreview = useCallback(() => {
    handlePreview(
      { fromMappingHash: chuckStatus?.currentMappingHash },
      'chuck',
    );
  }, [chuckStatus, handlePreview]);

  const handleDismissToast = useCallback(() => {
    setToast(null);
  }, []);

  const handleDismissError = useCallback(() => {
    setPanelError(null);
  }, []);

  const handleCloseDevError = useCallback(() => {
    setDevErrorDetails(null);
  }, []);

  useEffect(() => {
    let cancelled = false;
    logEvent('Panel loaded');
    refreshAll();

    const urlParams = new URLSearchParams(window.location.search);
    const handoffContext = (urlParams.get('context') || '').trim();
    const navigationIndicatesHandoff = Boolean(handoffContext) && !urlParams.has('nohandoff');

    const visibleHandoffMessage = (record, sourceWarning = '') => {
      const summary = String(record?.summary || handoffContext || '').trim();
      const structured = record?.handoff && typeof record.handoff === 'object'
        ? record.handoff
        : {};
      const context = {
        ...(record?.topic ? { topic: record.topic } : {}),
        ...(record?.active_subject ? { active_subject: record.active_subject } : {}),
        ...structured,
      };
      return [
        'DEWEY HANDOFF',
        `Summary: ${summary}`,
        `Context: ${JSON.stringify(context)}`,
        sourceWarning,
        'Wizard received this handoff and is ready to continue the console-controller work.',
      ].filter(Boolean).join('\n');
    };

    const loadHandoff = async () => {
      let persistedHandoff = null;
      let sourceWarning = '';
      try {
        const result = await fetchJSON('/api/local/dewey/handoff/console_wizard');
        persistedHandoff = result?.handoff || null;
        if (persistedHandoff && !String(persistedHandoff.summary || '').trim()) {
          throw new Error('Dewey handoff record did not contain a summary.');
        }
      } catch (err) {
        console.error('[ConsoleWizard] Dewey handoff load failed:', err);
        sourceWarning = `Status: ${err?.message || 'Server handoff unavailable.'}`;
      }

      if (cancelled) return;

      const fallbackRecord = navigationIndicatesHandoff
        ? { summary: handoffContext, topic: handoffContext, handoff: {} }
        : null;
      const handoffRecord = persistedHandoff || fallbackRecord;
      if (handoffRecord) {
        const fingerprint = JSON.stringify({
          timestamp: handoffRecord.timestamp || null,
          summary: handoffRecord.summary || handoffContext,
          handoff: handoffRecord.handoff || {},
        });
        if (handoffProcessedRef.current !== fingerprint) {
          handoffProcessedRef.current = fingerprint;
          setChatInitialMessages([{
            id: 'wizard-dewey-handoff',
            role: 'system',
            content: visibleHandoffMessage(handoffRecord, sourceWarning),
            timestamp: handoffRecord.timestamp || new Date().toISOString(),
          }]);
          setChatOpen(true);
        }
      } else if (navigationIndicatesHandoff) {
        setChatInitialMessages([{
          id: 'wizard-dewey-handoff-error',
          role: 'system',
          content: `DEWEY HANDOFF ERROR\n${sourceWarning || 'No handoff summary or context was available.'}`,
          timestamp: new Date().toISOString(),
        }]);
        setChatOpen(true);
      }
      setHandoffReady(true);
    };

    loadHandoff();
    return () => {
      cancelled = true;
      speechCoordinator.stopSpeaking();
    };
  }, [fetchJSON, logEvent, refreshAll, speechCoordinator.stopSpeaking]);

  useEffect(() => {
    let cancelled = false;
    setTendenciesProfileId(activeUserProfileId);
    (async () => {
      try {
        const data = await fetchJSON(
          `/api/local/tendencies/profile/${encodeURIComponent(activeUserProfileId)}/panel/console_wizard`,
          { method: 'GET', scope: DEFAULT_SCOPE },
        );
        if (!cancelled) {
          setTendenciesData(data?.data && typeof data.data === 'object' ? data.data : null);
        }
      } catch (err) {
        if (!cancelled) {
          console.warn('[ConsoleWizard] Tendencies load failed:', err);
          setTendenciesData(null);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [activeUserProfileId, fetchJSON]);

  useEffect(() => {
    if (!emulators.length) {
      setSelectedEmulatorId(null);
      return;
    }
    const exists = emulators.some((emu) => emu.id === selectedEmulatorId);
    if (!exists) {
      setSelectedEmulatorId(emulators[0].id);
      setDetailsTab('summary');
    }
  }, [emulators, selectedEmulatorId]);

  useEffect(() => {
    if (!toast) return undefined;
    if (toastTimerRef.current) {
      clearTimeout(toastTimerRef.current);
    }
    toastTimerRef.current = setTimeout(() => {
      setToast(null);
      toastTimerRef.current = null;
    }, 6000);
    return () => {
      if (toastTimerRef.current) {
        clearTimeout(toastTimerRef.current);
        toastTimerRef.current = null;
      }
    };
  }, [toast]);

  const healthMap = useMemo(() => {
    const map = new Map();
    health?.emulators?.forEach((entry) => map.set(entry.id, entry));
    return map;
  }, [health]);

  const emulatorMap = useMemo(() => {
    const map = new Map();
    emulators.forEach((emu) => map.set(emu.id, emu));
    return map;
  }, [emulators]);

  const attentionEntries = useMemo(
    () =>
      health?.emulators?.filter((entry) =>
        healthAttention.has(entry.status),
      ) ?? [],
    [health],
  );

  const filteredEmulators = useMemo(() => {
    if (statusFilter !== 'attention') return emulators;
    return emulators.filter((emu) => {
      if (statusAttention.has(emu.status)) return true;
      const entry = healthMap.get(emu.id);
      return entry ? healthAttention.has(entry.status) : false;
    });
  }, [emulators, statusFilter, healthMap]);

  const selectedEmulator = selectedEmulatorId
    ? emulatorMap.get(selectedEmulatorId)
    : null;
  const selectedEmulatorKey = String(
    selectedEmulator?.id || selectedEmulator?.emulator || selectedEmulator?.name || selectedEmulatorId || '',
  ).toLowerCase();
  const isCemuSelected = selectedEmulatorKey === 'cemu';
  const selectedHealth = selectedEmulatorId
    ? healthMap.get(selectedEmulatorId)
    : null;

  const previewMap = useMemo(() => {
    const map = new Map();
    previewResult?.emulators?.forEach((entry) => map.set(entry.id, entry));
    return map;
  }, [previewResult]);

  const selectedPreviewEntry = selectedEmulatorId
    ? previewMap.get(selectedEmulatorId)
    : null;
  const previewReadOnlyState = useMemo(
    () => getPreviewReadOnlyState(previewResult),
    [previewResult],
  );

  const selectedQuirks = useMemo(
    () =>
      quirkResults.filter(
        (quirk) => quirk.emulatorId === selectedEmulatorId,
      ),
    [quirkResults, selectedEmulatorId],
  );

  const panelStatus = PANEL_STATUS_META[
    healthUnavailable ? 'warning' : health?.status ?? 'warning'
  ] ?? PANEL_STATUS_META.warning;

  const renderActiveTab = () => {
    switch (activeNav) {
      case 'dashboard':
        return (
          <>
            <DashboardTab
              emulators={emulators}
              auditEmulators={auditEmulators}
              filteredEmulators={filteredEmulators}
              selectedEmulatorId={selectedEmulatorId}
              selectedEmulator={selectedEmulator}
              selectedHealth={selectedHealth}
              selectedPreviewEntry={selectedPreviewEntry}
              selectedQuirks={selectedQuirks}
              healthMap={healthMap}
              healthUnavailable={healthUnavailable}
              healthMessage={healthMessage}
              health={health}
              statusFilter={statusFilter}
              setStatusFilter={setStatusFilter}
              setSelectedEmulatorId={setSelectedEmulatorId}
              setDetailsTab={setDetailsTab}
              detailsTab={detailsTab}
              attentionEntries={attentionEntries}
              panelStatus={panelStatus}
              scanInFlight={scanInFlight}
              refreshAll={refreshAll}
              handlePreviewAll={handlePreviewAll}
              previewLoading={previewLoading}
              previewResult={previewResult}
              previewModalOpen={previewModalOpen}
              handleRestoreEmulator={handleRestoreEmulator}
              handleRestoreAll={handleRestoreAll}
              restoringEmulatorId={restoringEmulatorId}
              restoringAll={restoringAll}
              settingDefaults={settingDefaults}
              lastActions={lastActions}
              detectedControllers={detectedControllers}
              ignoredWizardControllers={ignoredWizardControllers}
              controllerDetectionLoading={controllerDetectionLoading}
              controllerDetectionError={controllerDetectionError}
              wizardDeviceRoutingSaving={wizardDeviceRoutingSaving}
              wizardDeviceRoutingError={wizardDeviceRoutingError}
              onWizardDeviceRoutingChange={handleWizardDeviceRoutingChange}
              autoConfigSummary={autoConfigSummary}
              handleDetectControllers={handleDetectControllers}
              chuckStatus={chuckStatus}
              chuckMappingMissing={chuckMappingMissing}
              requiresRestart={requiresRestart}
              quirkResults={quirkResults}
              tendenciesData={tendenciesData}
              tendenciesProfileId={tendenciesProfileId}
              wizDiagnosticModeActive={wizDiagnosticModeActive}
              dolphinPreviewState={dolphinPreviewState}
              dolphinPreviewLoading={dolphinPreviewLoading}
              dolphinApplyState={dolphinApplyState}
              dolphinApplyLoading={dolphinApplyLoading}
              dolphinRestoreState={dolphinRestoreState}
              dolphinRestoreLoading={dolphinRestoreLoading}
              onPreviewDolphinGcpadNew={handleDolphinGcpadNewPreview}
              onApplyDolphinGcpadNew={handleDolphinGcpadNewApply}
              onRestoreDolphinGcpadNew={handleDolphinGcpadNewRestore}
              pcsx2PreviewState={pcsx2PreviewState}
              pcsx2PreviewLoading={pcsx2PreviewLoading}
              pcsx2ApplyState={pcsx2ApplyState}
              pcsx2ApplyLoading={pcsx2ApplyLoading}
              pcsx2RestoreState={pcsx2RestoreState}
              pcsx2RestoreLoading={pcsx2RestoreLoading}
              onPreviewPCSX2Keyboard={handlePCSX2KeyboardPreview}
              onApplyPCSX2Keyboard={handlePCSX2KeyboardApply}
              onRestorePCSX2Keyboard={handlePCSX2KeyboardRestore}
              yuzuPreviewState={yuzuPreviewState}
              yuzuPreviewLoading={yuzuPreviewLoading}
              onPreviewYuzuControllerConfig={handleYuzuControllerConfigPreview}
              citraPreviewState={citraPreviewState}
              citraPreviewLoading={citraPreviewLoading}
              onPreviewCitraControllerConfig={handleCitraControllerConfigPreview}
              flycastPreviewState={flycastPreviewState}
              flycastPreviewLoading={flycastPreviewLoading}
              onPreviewFlycastControllerConfig={handleFlycastControllerConfigPreview}
              rpcs3PreviewState={rpcs3PreviewState}
              rpcs3PreviewLoading={rpcs3PreviewLoading}
              onPreviewRPCS3ControllerConfig={handleRPCS3ControllerConfigPreview}
              ppssppPreviewState={ppssppPreviewState}
              ppssppPreviewLoading={ppssppPreviewLoading}
              onPreviewPPSSPPControllerConfig={handlePPSSPPControllerConfigPreview}
              duckstationPreviewState={duckstationPreviewState}
              duckstationPreviewLoading={duckstationPreviewLoading}
              onPreviewDuckStationControllerConfig={handleDuckStationControllerConfigPreview}
              redreamPreviewState={redreamPreviewState}
              redreamPreviewLoading={redreamPreviewLoading}
              onPreviewRedreamControllerConfig={handleRedreamControllerConfigPreview}
              describeHealth={describeHealth}
              showDevErrorDetails={showDevErrorDetails}
              onWizardGenericApply={handleWizardGenericApply}
              onWizardGenericRestore={handleWizardGenericRestore}
              wizardApplyLoading={wizardApplyLoading}
              wizardRestoreLoading={wizardRestoreLoading}
              wizardLastApplyResult={wizardLastApplyResult}
              formatSystems={formatSystems}
              relativeTime={relativeTime}
            />
            {isCemuSelected && (
              <CemuControllerProfileLane
                cemuPreviewState={cemuPreviewState}
                cemuPreviewLoading={cemuPreviewLoading}
                onRefreshPreview={handleCemuControllerProfilePreview}
                cemuBackupsState={cemuBackupsState}
                cemuBackupsLoading={cemuBackupsLoading}
                onRefreshBackups={handleCemuControllerProfileBackupsList}
                cemuBackupCreateState={cemuBackupCreateState}
                cemuBackupCreateLoading={cemuBackupCreateLoading}
                onRequestBackupCreate={handleCemuControllerProfileBackupCreate}
                cemuProposedConfigState={cemuProposedConfigState}
                cemuProposedConfigLoading={cemuProposedConfigLoading}
                onRequestProposedConfig={handleCemuControllerProfileProposedConfig}
                cemuApplyPlanState={cemuApplyPlanState}
                cemuApplyPlanLoading={cemuApplyPlanLoading}
                selectedBackupMetadataRelativePath={cemuSelectedBackupMetadataRelativePath}
                onSelectBackup={handleCemuControllerProfileSelectBackup}
                onRequestApplyPlan={handleCemuControllerProfileApplyPlan}
                cemuApplyState={cemuApplyState}
                cemuApplyLoading={cemuApplyLoading}
                cemuApplyArmed={cemuApplyArmed}
                cemuIntentAvailable={cemuIntentAvailable}
                onApplyArmChange={setCemuApplyArmed}
                onRequestApply={handleCemuControllerProfileApply}
                cemuRestoreState={cemuRestoreState}
                cemuRestoreLoading={cemuRestoreLoading}
                cemuRestoreArmed={cemuRestoreArmed}
                onRestoreArmChange={setCemuRestoreArmed}
                onRequestRestore={handleCemuControllerProfileRestore}
              />
            )}
          </>
        )
      case 'diff':
        return (
          <VisualDiffTab
            previewResult={previewResult}
            previewLoading={previewLoading}
            emulatorMap={emulatorMap}
            handlePreviewAll={handlePreviewAll}
            onApply={handleApplyPreview}
            applyInFlight={applyInFlight}
            previewReadOnly={previewReadOnlyState.isReadOnly}
            readOnlyLabel={previewReadOnlyState.label}
            readOnlyReason={previewReadOnlyState.reason}
          />
        )
      case 'logs':
        return <ActivityLogTab logs={activityLogs} />
      case 'controller-setup':
        return (
          <GamepadSetupOverlay
            fetchJSON={fetchJSON}
            userProfileId={activeUserProfileId}
            userDisplayName={activeUserDisplayName}
            speechCoordinator={speechCoordinator}
            onClose={() => setActiveNav('dashboard')}
          />
        )
      default:
        return null
    }
  }

  return (
    <div className="wiz-layout" style={{ display: 'flex', width: '100%', alignItems: 'flex-start' }}>
      <WizNavSidebar activeTab={activeNav} onTabChange={setActiveNav} onChatToggle={() => setChatOpen(v => !v)} />
      <div className="console-wizard-panel" style={{ flex: 1, minWidth: 0 }}>
        <>
          <header className="console-wizard-header">
            <div className="panel-heading">
              <h1>Console Wizard</h1>
              <p>Configure handheld/gamepad emulator controls. Controller Chuck owns arcade cabinet/control-panel mappings.</p>
            </div>
            <div className="panel-actions">
              <button
                type="button"
                className="secondary"
                onClick={speechCoordinator.toggleGuidanceMuted}
                aria-pressed={speechCoordinator.guidanceMuted}
              >
                {speechCoordinator.guidanceMuted ? 'Unmute Guidance' : 'Mute Guidance'}
              </button>
              <button
                type="button"
                className="secondary"
                onClick={() => { void speechCoordinator.replayVoice(); }}
                disabled={speechCoordinator.guidanceMuted || !speechCoordinator.canReplay}
                title={speechCoordinator.guidanceMuted
                  ? 'Unmute guidance to replay the last phrase'
                  : 'Replay the last Wiz phrase'}
              >
                Replay Voice
              </button>
              <button
                type="button"
                className="secondary"
                onClick={() => speechCoordinator.stopSpeaking()}
              >
                Stop Speaking
              </button>
              <span className={`status-pill ${panelStatus.tone}`}>
                {panelStatus.label}
              </span>
            </div>
          </header>

          {speechCoordinator.speechWarning && (
            <div className="panel-banner warning" role="alert">
              <div>
                <span>{speechCoordinator.speechWarning}</span>
              </div>
            </div>
          )}

          {panelError && (
            <div className="panel-banner error">
              <div>
                <strong>Something went wrong.</strong>
                <span>{panelError}</span>
              </div>
              <button type="button" className="text" onClick={handleDismissError}>
                Dismiss
              </button>
            </div>
          )}

          {backendDisconnected && (
            <div className="panel-banner warning">
              <div>
                <strong>Backend offline.</strong>
                <span>{backendDisconnectMessage || 'Start the backend service and retry.'}</span>
              </div>
            </div>
          )}

          {chuckMappingMissing && (
            <div className="panel-banner warning">
              <div>
                <strong>Waiting for Chuck mapping.</strong>
                <span>Wizard can still show read-only emulator/domain awareness. Config generation actions stay disabled until Controller Chuck has a mapping.</span>
              </div>
            </div>
          )}

          {pendingExecution && (
            <ExecutionCard
              proposal={pendingExecution}
              onExecute={handleExecutePreviewApply}
              onCancel={handleCancelPreviewApply}
              loading={applyInFlight}
            />
          )}

          {wizardDiagnosticInputTest.status !== 'idle' && (
            <section className={`wizard-diagnostic-test wizard-diagnostic-test--${wizardDiagnosticInputTest.status}`} aria-live="polite">
              <div className="wizard-diagnostic-test__body">
                <span className="wizard-diagnostic-test__eyebrow">Controller check</span>
                <strong>{wizardDiagnosticStatusLabel}</strong>
                <p>{wizardDiagnosticInputTest.message || 'Ready for a read-only handheld/gamepad input check.'}</p>
                <div className="wizard-diagnostic-test__meta">
                  <span>
                    Live: {wizardLiveControllerLabel || 'not detected'}
                  </span>
                  <span>
                    Saved: {wizardSavedGamepadLabel || 'none'}
                  </span>
                  {ignoredWizardControllers.length > 0 && (
                    <span>Ignored by Wizard: {ignoredWizardControllers.length} cabinet device{ignoredWizardControllers.length === 1 ? '' : 's'}</span>
                  )}
                </div>
              </div>
              <div className="wizard-diagnostic-test__actions">
                <button type="button" className="secondary" onClick={cancelWizardDiagnosticInputTest}>
                  Stop check
                </button>
              </div>
            </section>
          )}

          {/* -- Auto-Configure Section ----------- */}
          <AutoConfigureSection
            fetchJSON={fetchJSON}
            controllerNameOverride={backendControllerLabel}
            userProfileId={activeUserProfileId}
            userDisplayName={activeUserDisplayName}
            speechCoordinator={speechCoordinator}
          />

          {/* -- Tab Content ----------------------- */}
          {renderActiveTab()}

          {/* -- Toasts & Modals (overlay all tabs) -- */}
          {toast && (
            <div className={`action-toast ${toast.type}`}>
              <span>{toast.text}</span>
              <div>
                {toast.actionLabel && toast.actionHandler && (
                  <button type="button" onClick={toast.actionHandler}>
                    {toast.actionLabel}
                  </button>
                )}
                <button type="button" className="text" onClick={handleDismissToast}>
                  Close
                </button>
              </div>
            </div>
          )}

          {previewModalOpen && (
            <PreviewModal
              preview={previewResult}
              error={previewError}
              onClose={handleClosePreviewModal}
              loading={previewLoading}
              onApply={handleApplyPreview}
              applying={applyInFlight}
              emulatorMap={emulatorMap}
              onRetry={handleRetryPreview}
              readOnlyState={previewReadOnlyState}
            />
          )}

          {devErrorDetails && (
            <DevErrorModal error={devErrorDetails} onClose={handleCloseDevError} />
          )}
        </>
      </div>
      <div className={`eb-chat-backdrop ${chatOpen ? 'eb-chat-backdrop--visible' : ''}`} onClick={() => setChatOpen(false)} />
      <div className={`eb-chat-drawer ${chatOpen ? 'eb-chat-drawer--open' : ''}`}>
        <button type='button' className='eb-chat-drawer__close' onClick={() => setChatOpen(false)} aria-label='Close sidebar'>X</button>
        {handoffReady && (
          <EngineeringBaySidebar
            persona={WIZ_PERSONA}
            contextAssembler={assembleWizardChatContext}
            micHandlers={wizardMicHandlers}
            isOpen={chatOpen}
            speechCoordinator={speechCoordinator}
            onSendRef={wizSendRef}
            initialMessages={chatInitialMessages}
            actionFilter={filterWizardEngineeringBayAction}
            onCapabilityAction={handleWizardCapabilityAction}
            autoExecuteCapabilityAction={shouldAutoExecuteWizardCapability}
            onDiagnosticModeChange={setWizDiagnosticModeActive}
          />
        )}
      </div>
    </div>
  );
}


function PreviewModal({
  preview,
  error,
  onClose,
  loading,
  onApply,
  applying,
  emulatorMap,
  onRetry,
  readOnlyState,
}) {
  const [expandedIds, setExpandedIds] = useState([]);

  useEffect(() => {
    if (!preview?.emulators) {
      setExpandedIds([]);
      return;
    }
    setExpandedIds(preview.emulators.map((entry) => entry.id));
  }, [preview]);

  const toggleExpanded = (id) => {
    setExpandedIds((prev) =>
      prev.includes(id) ? prev.filter((entry) => entry !== id) : [...prev, id],
    );
  };

  const hasPreviewData = Boolean(preview);
  const previewHasDiffs = Boolean(preview?.emulators?.length);
  const isReadOnlyPreview = Boolean(readOnlyState?.isReadOnly);
  const { emulatorCount, fileCount } = hasPreviewData
    ? previewCounts(preview)
    : { emulatorCount: 0, fileCount: 0 };

  return (
    <div className="wizard-modal-backdrop" role="dialog" aria-modal="true">
      <div className="wizard-modal">
        <header>
          <h3>{isReadOnlyPreview ? readOnlyState.label : 'Preview Config Changes'}</h3>
          <button type="button" className="text" onClick={onClose}>
            Close
          </button>
        </header>
        <div className="modal-body">
          {error && <div className="modal-error">{error}</div>}
          {loading && <p>Loading preview...</p>}
          {!loading && hasPreviewData && (
            <>
              {isReadOnlyPreview && (
                <div className="wiz-alert wiz-alert--warning">
                  <span className="material-symbols-outlined">lock</span>
                  <span>{readOnlyState.reason}</span>
                </div>
              )}
              <p className="modal-summary">
                {isReadOnlyPreview ? 'Would affect' : 'Will update'} Console Wizard snapshot files for {emulatorCount} emulator
                {emulatorCount === 1 ? '' : 's'}, {fileCount} file
                {fileCount === 1 ? '' : 's'} total.
              </p>
              {preview?.mappingSource && (
                <p className="modal-copy">
                  Mapping source: {preview.mappingSource.mapping_source} ({preview.mappingSource.mapping_source_path}).
                  Saved gamepad preferences are not used by this generate-configs path.
                </p>
              )}
              {preview?.summary && <p className="modal-copy">{preview.summary}</p>}
            </>
          )}
          {!loading && previewHasDiffs && (
            <ul className="preview-groups">
              {preview?.emulators?.map((entry) => {
                const source = emulatorMap.get(entry.id);
                const isExpanded = expandedIds.includes(entry.id);
                return (
                  <li key={entry.id} className="preview-group">
                    <div className="preview-header">
                      <div>
                        <strong>{entry.displayName}</strong>
                        {source?.status && (
                          <span className={`status-chip ${source.status}`}>
                            {STATUS_LABELS[source.status] ?? 'OK'}
                          </span>
                        )}
                      </div>
                      <button
                        type="button"
                        className="text"
                        onClick={() => toggleExpanded(entry.id)}
                      >
                        {isExpanded ? 'Hide files' : 'Show files'} (
                        {entry.files?.length ?? 0})
                      </button>
                    </div>
                    {isExpanded && (
                      <ul className="preview-files">
                        {entry.files?.map((file) => (
                          <li key={file.relativePath}>
                            <div className="diff-heading">
                              <span>{file.relativePath}</span>
                              <span className={`chip ${file.changeType}`}>
                                {file.changeType}
                              </span>
                            </div>
                            {(file.before || file.after) && (
                              <div className="diff-body">
                                <pre>
                                  <strong>Unified diff</strong>
                                  <code>{file.unifiedDiff || file.diff || file.after || file.before}</code>
                                </pre>
                              </div>
                            )}
                          </li>
                        ))}
                      </ul>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
          {!loading && hasPreviewData && !previewHasDiffs && !error && (
            <p className="modal-copy">
              Console Wizard did not detect any config changes for this selection.
            </p>
          )}
          {!loading && !hasPreviewData && !error && (
            <p className="modal-copy">No preview data available yet.</p>
          )}
        </div>
        <footer className="modal-footer">
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          {error && onRetry && (
            <button type="button" className="ghost" onClick={onRetry} disabled={loading}>
              Retry Preview
            </button>
          )}
          {isReadOnlyPreview ? (
            <span className="modal-copy">{readOnlyState.reason}</span>
          ) : (
            <button
              type="button"
              className="primary"
              onClick={onApply}
              disabled={applying || !previewHasDiffs}
            >
              {applying ? 'Applying...' : 'Apply Changes'}
            </button>
          )}
        </footer>
      </div>
    </div>
  );
}

function DevErrorModal({ error, onClose }) {
  if (!error) return null;
  return (
    <div className="wizard-modal-backdrop" role="dialog" aria-modal="true">
      <div className="wizard-modal">
        <header>
          <h3>{error.title ?? 'Error details'}</h3>
          <button type="button" className="text" onClick={onClose}>
            Close
          </button>
        </header>
        <div className="modal-body">
          <pre className="dev-error-body">{error.details}</pre>
        </div>
        <footer className="modal-footer">
          <button type="button" onClick={onClose}>
            Close
          </button>
        </footer>
      </div>
    </div>
  );
}
