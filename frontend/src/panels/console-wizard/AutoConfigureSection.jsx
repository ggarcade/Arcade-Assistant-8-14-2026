/**
 * AutoConfigureSection - Console Wizard auto-configure UI
 *
 * Provides one guarded Configure All transaction and a contextual controller-pairing flow.
 */
import { useState, useEffect, useRef } from 'react';
import useControllerPresenceSetup from './useControllerPresenceSetup';
import './auto-configure.css';

const API_BASE = '/api/local/console_wizard';
const WIZ_AUTO_CONFIGURE_SPEECH_OWNER = 'wiz-auto-configure';

const PRIMARY_CONFIGURE_PAIRING_REASON_CODES = new Set([
  'controller_ownership_ambiguous',
  'external_controller_count_ambiguous',
  'cabinet_topology_unverified',
  'live_binding_changed',
  'golden_pair_unrecognized',
  'controller_mapping_not_uniform',
]);
const PRIMARY_CONFIGURE_PAIRING_MESSAGE =
  'I need to pair the two handheld controllers once before setup can continue. Nothing was changed.';

// Customer-facing Configure All copy stays separate from pairing implementation details.
const PRIMARY_CONFIGURE_IDLE_MESSAGE =
  'Connect or wake both handheld controllers, then press Configure All.';
const PRIMARY_CONFIGURE_WORKING_MESSAGE =
  'Finding and setting up your controllers. This usually finishes in about three minutes.';
const PRIMARY_CONFIGURE_REASON_MESSAGES = Object.freeze({
  controllers_missing:
    "I couldn't find both handheld controllers. Connect or wake them, then press Configure All again. Nothing was changed.",
  external_controllers_missing:
    "I couldn't find both handheld controllers. Connect or wake them, then press Configure All again. Nothing was changed.",
  native_xinput_unavailable:
    "I couldn't find both handheld controllers. Connect or wake them, then press Configure All again. Nothing was changed.",
  one_controller_found:
    'I found one handheld controller. Connect or wake the second, then press Configure All again. Nothing was changed.',
  controller_roster_still_settling:
    'Controllers are still connecting. Wait a few seconds, then press Configure All again. Nothing was changed.',
  controller_ownership_ambiguous: PRIMARY_CONFIGURE_PAIRING_MESSAGE,
  external_controller_count_ambiguous: PRIMARY_CONFIGURE_PAIRING_MESSAGE,
  cabinet_topology_unverified: PRIMARY_CONFIGURE_PAIRING_MESSAGE,
  live_binding_changed: PRIMARY_CONFIGURE_PAIRING_MESSAGE,
  golden_pair_unrecognized: PRIMARY_CONFIGURE_PAIRING_MESSAGE,
  controller_mapping_not_uniform: PRIMARY_CONFIGURE_PAIRING_MESSAGE,
  game_system_setup_pending:
    "One or more installed game systems need a compatibility check before I can safely change anything. Nothing was changed.",
  no_installed_targets:
    'No supported game systems were found. Nothing was changed.',
  setup_in_progress:
    'Controller setup is still running. Wait a moment, then check again.',
  setup_timed_out:
    'Setup could not finish within three minutes. Previous settings were restored.',
  request_failed:
    'Controller setup could not reach the arcade service. Make sure Arcade Assistant is running, then press Configure All again. Nothing was changed.',
});
const PRIMARY_CONFIGURE_GENERIC_ATTENTION_MESSAGE =
  'Setup needs attention before it can safely continue. Nothing was changed.';
const PRIMARY_CONFIGURE_ROLLBACK_MESSAGE =
  'Setup could not be verified, so the previous settings were restored. Nothing was left half-configured.';
const PRIMARY_CONFIGURE_RECOVERY_MESSAGE =
  'Setup is locked until a previous setup attempt is checked. No further changes were made.';

const newConfigureAllIdempotencyKey = () => {
  if (typeof globalThis.crypto?.randomUUID === 'function') {
    return globalThis.crypto.randomUUID();
  }

  const bytes = new Uint8Array(16);
  if (typeof globalThis.crypto?.getRandomValues === 'function') {
    globalThis.crypto.getRandomValues(bytes);
  } else {
    for (let index = 0; index < bytes.length; index += 1) {
      bytes[index] = Math.floor(Math.random() * 256);
    }
  }
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
};

const primaryInstalledTargetCount = (result = {}) => {
  if (Array.isArray(result.installed_domains)) return result.installed_domains.length;
  return new Set([
    ...(Array.isArray(result.configured_domains) ? result.configured_domains : []),
    ...(Array.isArray(result.unchanged_domains) ? result.unchanged_domains : []),
  ]).size;
};

const primaryConfigureMessage = (result) => {
  if (!result) return PRIMARY_CONFIGURE_IDLE_MESSAGE;
  const status = String(result.status || '').toLowerCase();
  const reasonCode = String(result.reason_code || '').toLowerCase();
  const installedCount = primaryInstalledTargetCount(result);
  const installedLabel = installedCount === 1 ? 'game system' : 'game systems';

  if (status === 'ready') {
    return `Controllers are ready for ${installedCount} installed ${installedLabel}.`;
  }
  if (status === 'already_ready') {
    return `Controllers are already ready for ${installedCount} installed ${installedLabel}.`;
  }
  if (reasonCode === 'setup_timed_out') {
    return PRIMARY_CONFIGURE_REASON_MESSAGES.setup_timed_out;
  }
  if (status === 'rolled_back' || reasonCode === 'verification_failed_rolled_back') {
    return PRIMARY_CONFIGURE_ROLLBACK_MESSAGE;
  }
  if (status === 'recovery_required' || reasonCode === 'recovery_required') {
    return PRIMARY_CONFIGURE_RECOVERY_MESSAGE;
  }
  if (reasonCode === 'emulator_running') {
    const systemName = String(result.system_name || '').trim();
    return systemName
      ? `Close ${systemName}, then press Configure All again. Nothing was changed.`
      : 'Close the open game system, then press Configure All again. Nothing was changed.';
  }
  return PRIMARY_CONFIGURE_REASON_MESSAGES[reasonCode]
    || PRIMARY_CONFIGURE_GENERIC_ATTENTION_MESSAGE;
};

const primaryConfigureTone = (result) => {
  if (!result) return 'info';
  const status = String(result?.status || '').toLowerCase();
  if (status === 'ready' || status === 'already_ready') return 'success';
  if (status === 'recovery_required') return 'error';
  return 'warning';
};

function PairControllersCard({ setup, speechCoordinator }) {
  const instruction = setup.captureState?.instruction
    || (setup.captureState?.status === 'complete'
      ? 'The controllers are paired. Press Configure All again.'
      : setup.captureNeedsReset
        ? 'Pairing needs to start over. Turn both handheld controllers off, then restart pairing.'
        : 'Turn both handheld controllers off. Leave their USB receivers connected, then start pairing.');

  // Pairing guidance is only mounted after the primary door requests a relearn.
  let narrationText = instruction;
  let narrationDescriptorKey = `instruction:${instruction}`;
  if (setup.recoveryRequired) {
    narrationText = 'Controller setup is locked until a previous setup attempt is checked. No changes can be made here.';
    narrationDescriptorKey = 'status:recovery';
  } else if (setup.error) {
    narrationText = `Controller pairing: ${setup.error}`;
    narrationDescriptorKey = `status:error:${setup.error}`;
  }

  const narrationSpeakText = speechCoordinator?.speakText;
  const narrationStopSpeaking = speechCoordinator?.stopSpeaking;
  const activeNarrationAttemptRef = useRef(null);
  const lastAttemptedNarrationDescriptorRef = useRef(null);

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

    const requestToken = Symbol(`${WIZ_AUTO_CONFIGURE_SPEECH_OWNER}:${narrationDescriptorKey}`);
    const attempt = { descriptorKey: narrationDescriptorKey, requestToken };
    lastAttemptedNarrationDescriptorRef.current = narrationDescriptorKey;
    activeNarrationAttemptRef.current = attempt;
    let cancelled = false;

    void (async () => {
      try {
        await narrationSpeakText(narrationText, {
          owner: WIZ_AUTO_CONFIGURE_SPEECH_OWNER,
          requestToken,
          allowRapidRepeat: true,
        });
      } catch {
        // The coordinator owns customer-facing voice failure reporting.
      }

      if (cancelled || activeNarrationAttemptRef.current !== attempt) return;
      activeNarrationAttemptRef.current = null;
    })();

    return () => {
      cancelled = true;
      if (activeNarrationAttemptRef.current !== attempt) return;
      narrationStopSpeaking(WIZ_AUTO_CONFIGURE_SPEECH_OWNER, requestToken);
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

  return (
    <section
      id="controller-wizard-pair-controllers"
      className="auto-configure-status info"
      aria-labelledby="controller-wizard-pair-title"
    >
      <div className="auto-configure-header">
        <div>
          <h3 id="controller-wizard-pair-title">Pair controllers</h3>
          <p>
            Tell Control-A-Wizard which handheld is Player 1 and Player 2, then press Configure All again.
          </p>
        </div>
      </div>

      <div className="auto-configure-status info" role="status" aria-live="polite">
        <strong>Next: </strong>
        {instruction}
      </div>

      {setup.recoveryRequired && (
        <div className="auto-configure-status error" role="alert">
          Controller setup is locked until a previous setup attempt is checked. No changes can be made here.
        </div>
      )}
      {setup.error && (
        <div className="auto-configure-status error" role="alert">
          <strong>Controller pairing needs attention:</strong> {setup.error}
        </div>
      )}

      <label>
        <input
          type="checkbox"
          checked={setup.bothOffAcknowledged}
          onChange={(event) => setup.setBothOffAcknowledged(event.target.checked)}
          disabled={setup.captureActive || Boolean(setup.busyAction)}
        />{' '}
        Both handheld controllers are powered off; their USB receivers and arcade controls remain connected.
      </label>

      <div className="auto-configure-actions">
        <button
          type="button"
          className="auto-config-btn primary"
          onClick={setup.startCapture}
          disabled={
            !setup.bothOffAcknowledged
            || setup.captureActive
            || setup.captureNeedsReset
            || setup.recoveryRequired
            || setup.captureState?.status === 'complete'
            || Boolean(setup.busyAction)
          }
        >
          {setup.busyAction === 'capture-start' ? 'STARTING...' : 'START PAIRING'}
        </button>
        {(setup.captureActive || setup.captureNeedsReset) && (
          <button
            type="button"
            className="auto-config-btn"
            onClick={setup.resetCapture}
            disabled={Boolean(setup.busyAction)}
          >
            {setup.busyAction === 'capture-reset' ? 'RESETTING...' : 'RESET PAIRING'}
          </button>
        )}
      </div>
    </section>
  );
}

export default function AutoConfigureSection({
  fetchJSON,
  userProfileId = 'guest',
  speechCoordinator,
}) {
  const rpcs3Setup = useControllerPresenceSetup({ fetchJSON, userProfileId });
  const [primaryConfiguring, setPrimaryConfiguring] = useState(false);
  const [primaryConfigResult, setPrimaryConfigResult] = useState(null);
  const primaryConfigureRequestRef = useRef(null);
  const primaryConfigureRetryRef = useRef(null);

  // A duplicate click shares the active request; an uncertain network result keeps the same key.
  const handlePrimaryConfigureAll = () => {
    if (primaryConfigureRequestRef.current) {
      return primaryConfigureRequestRef.current.promise;
    }

    const retry = primaryConfigureRetryRef.current;
    const idempotencyKey = retry?.userProfileId === userProfileId
      ? retry.idempotencyKey
      : newConfigureAllIdempotencyKey();
    setPrimaryConfiguring(true);
    setPrimaryConfigResult(null);

    const request = fetchJSON(`${API_BASE}/setup/configure-all`, {
      method: 'POST',
      scope: 'config',
      body: {
        user_profile_id: userProfileId,
        idempotency_key: idempotencyKey,
      },
    })
      .then((response) => {
        if (String(response?.reason_code || '').toLowerCase() === 'setup_in_progress') {
          primaryConfigureRetryRef.current = { userProfileId, idempotencyKey };
        } else if (primaryConfigureRetryRef.current?.idempotencyKey === idempotencyKey) {
          primaryConfigureRetryRef.current = null;
        }
        setPrimaryConfigResult(response);
        return response;
      })
      .catch(() => {
        primaryConfigureRetryRef.current = { userProfileId, idempotencyKey };
        const safeResult = { status: 'needs_attention', reason_code: 'request_failed' };
        setPrimaryConfigResult(safeResult);
        return safeResult;
      })
      .finally(() => {
        if (primaryConfigureRequestRef.current?.promise === request) {
          primaryConfigureRequestRef.current = null;
        }
        setPrimaryConfiguring(false);
      });

    primaryConfigureRequestRef.current = { idempotencyKey, promise: request };
    return request;
  };

  const primaryReasonCode = String(primaryConfigResult?.reason_code || '').toLowerCase();
  const shouldShowPairControllers = (
    PRIMARY_CONFIGURE_PAIRING_REASON_CODES.has(primaryReasonCode)
    || rpcs3Setup.captureActive
    || rpcs3Setup.captureNeedsReset
  );

  return (
    <section className="auto-configure-section">
      <section
        className="auto-configure-status info"
        aria-labelledby="controller-wizard-primary-setup-title"
      >
        <div className="auto-configure-header">
          <div>
            <h3 id="controller-wizard-primary-setup-title">Set up handheld controllers</h3>
            <p>Set up the connected handheld controllers for every installed game system.</p>
          </div>
          <div className="auto-configure-actions">
            <button
              type="button"
              className="auto-config-btn primary"
              onClick={handlePrimaryConfigureAll}
              disabled={primaryConfiguring}
              title="Set up connected handheld controllers for installed game systems"
            >
              <span className="material-symbols-outlined">
                {primaryConfiguring ? 'hourglass_empty' : 'bolt'}
              </span>
              {primaryConfiguring ? 'SETTING UP CONTROLLERS...' : 'CONFIGURE ALL WIZARD TARGETS'}
            </button>
          </div>
        </div>
        <div
          className={`auto-configure-status ${primaryConfiguring ? 'info' : primaryConfigureTone(primaryConfigResult)}`}
          role="status"
          aria-live="polite"
        >
          {primaryConfiguring
            ? PRIMARY_CONFIGURE_WORKING_MESSAGE
            : primaryConfigureMessage(primaryConfigResult)}
        </div>
      </section>

      {shouldShowPairControllers && (
        <PairControllersCard setup={rpcs3Setup} speechCoordinator={speechCoordinator} />
      )}
    </section>
  );
}
