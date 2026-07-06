/**
 * CabinetControlStatus.jsx
 *
 * One coherent "cabinet control truth" surface for Controller Chuck.
 * Pulls the unified payload from /api/local/controller/status and
 * presents five plain-language sections:
 *   1. Connected Board   (live canonical hardware)
 *   2. Saved Cabinet Mapping (controls.json)
 *   3. Runtime Endpoints (Windows/HID children)
 *   4. Downstream Sync   (cascade/baseline)
 *   5. Warnings & Drift  (reconciliation diffs)
 *
 * The backend already does the truth reconciliation; this component is
 * intentionally just rendering — no logic that competes with chuck/ai.
 */

import React, { useCallback, useEffect, useState } from 'react';
import './cabinet-control-status.css';

const STATUS_ENDPOINT = '/api/local/controller/status';
const INPUT_DIAGNOSTICS_ENDPOINT = '/api/local/controller/input/diagnostics';
const ENCODER_DECLARATIONS_ENDPOINT = '/api/local/controller/encoder-declarations';

const CHUCK_ENCODER_DECLARATION_OPTIONS = [
  { value: 'not_encoder', label: 'Not an encoder' },
  { value: 'pacto_paxco_2000t', label: 'Pacto/Paxco Tech 2000T encoder board' },
  { value: 'pacto_paxco_4000t', label: 'Pacto/Paxco Tech 4000T encoder board' },
  { value: 'cabinet_encoder', label: 'Cabinet encoder board' },
];

function formatVidPid(vid, pid) {
  if (!vid || !pid) return null;
  return `${vid}:${pid}`;
}

function buildBoardLabel(entry) {
  if (!entry?.name) return null;
  const ids = formatVidPid(entry.vid, entry.pid);
  return ids ? `${entry.name} (${ids})` : entry.name;
}

function formatWindowsVidPid(descriptor, connected) {
  const raw = descriptor?.vid_pid || formatVidPid(descriptor?.vid || connected?.vid, descriptor?.pid || connected?.pid);
  if (!raw) return null;
  return raw
    .replace(/0x/gi, '')
    .split(':')
    .map((part) => part.padStart(4, '0').toUpperCase())
    .join(':');
}

function getChuckDeclarationValue(device = {}) {
  return device?.chuck_declaration?.action || 'not_encoder';
}

function getChuckDeclarationLabel(device = {}) {
  return device?.chuck_declaration_label
    || device?.chuck_declaration?.label
    || null;
}

function buildDeviceKey(device = {}, fallback = 'device') {
  return device.device_id
    || device.id
    || `${fallback}-${device.name || device.product || 'unknown'}-${device.vid || 'na'}-${device.pid || 'na'}`;
}

export default function CabinetControlStatus({ headers, refreshKey = 0 }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [savingDeclaration, setSavingDeclaration] = useState(false);
  const [inputDiagnostics, setInputDiagnostics] = useState(null);
  const [diagnosticsLoading, setDiagnosticsLoading] = useState(false);
  const [diagnosticsError, setDiagnosticsError] = useState(null);

  const handleDeclaration = async (device, action) => {
    if (!device || !action) return;

    setSavingDeclaration(true);
    setError(null);

    try {
      const res = await fetch(ENCODER_DECLARATIONS_ENDPOINT, {
        method: 'POST',
        headers: {
          ...headers,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          action,
          device,
        })
      });

      if (!res.ok) throw new Error('Failed to save encoder declaration');

      await refresh();
    } catch (err) {
      setError(err?.message || 'Encoder declaration failed.');
    } finally {
      setSavingDeclaration(false);
    }
  };

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(STATUS_ENDPOINT, { headers });
      if (!res.ok) {
        throw new Error(`Status load failed (${res.status})`);
      }
      const payload = await res.json();
      setData(payload);
    } catch (err) {
      setError(err?.message || 'Could not load cabinet control status.');
    } finally {
      setLoading(false);
    }
  }, [headers]);

  const refreshInputDiagnostics = useCallback(async () => {
    setDiagnosticsLoading(true);
    setDiagnosticsError(null);
    try {
      const res = await fetch(INPUT_DIAGNOSTICS_ENDPOINT, { headers, cache: 'no-store' });
      if (!res.ok) {
        throw new Error(`Diagnostics load failed (${res.status})`);
      }
      const payload = await res.json();
      setInputDiagnostics(payload);
    } catch (err) {
      setDiagnosticsError(err?.message || 'Could not load input diagnostics.');
    } finally {
      setDiagnosticsLoading(false);
    }
  }, [headers]);

  useEffect(() => {
    refresh();
    refreshInputDiagnostics();
  }, [refresh, refreshInputDiagnostics, refreshKey]);

  if (loading && !data) {
    return (
      <section className="cabinet-status" aria-label="Cabinet control status">
        <header className="cabinet-status__header">
          <h2>Cabinet Control Status</h2>
        </header>
        <p className="cabinet-status__placeholder">Reading the cabinet…</p>
      </section>
    );
  }

  if (error && !data) {
    return (
      <section className="cabinet-status" aria-label="Cabinet control status">
        <header className="cabinet-status__header">
          <h2>Cabinet Control Status</h2>
          <button type="button" className="cabinet-status__refresh" onClick={refresh}>
            Retry
          </button>
        </header>
        <p className="cabinet-status__error">{error}</p>
      </section>
    );
  }

  const connected = data?.connected_board || {};
  const saved = data?.saved_mapping || {};
  const runtime = data?.runtime || {};
  const cascade = data?.cascade || {};
  const warnings = Array.isArray(data?.warnings) ? data.warnings : [];
  const detectedDevices = Array.isArray(data?.detected_devices)
    ? data.detected_devices
    : [];

  // Wave 1 #11: keep the friendly board name as the main truth. The raw
  // VID/PID (and any spoofed-XInput USB descriptor) become subordinate
  // detail lines so a promoted Pacto board never looks like an Xbox.
  const connectedName = connected.name || 'No live encoder board';
  const connectedVidPid = formatVidPid(connected.vid, connected.pid);
  const usbDescriptor = connected.usb_descriptor || null;
  const connectedDetectedLabel = connected.status === 'connected' && connected.name
    ? `${connected.name} detected`
    : connectedName;
  const descriptorName = usbDescriptor?.windows_descriptor || usbDescriptor?.product_string || null;
  const descriptorVidPid = formatWindowsVidPid(usbDescriptor, connected);
  const interfaceList = Array.isArray(connected.xinput_interfaces)
    ? connected.xinput_interfaces
    : [];
  const selectedAuthority = connected.selected_authority || null;
  const candidateList = Array.isArray(connected.board_candidates)
    ? connected.board_candidates
    : [];
  const detectionFailure = connected.detection_failure || null;
  const connectedDeclarationLabel = getChuckDeclarationLabel(connected);
  const savedLabel = buildBoardLabel(saved) || (saved.name || 'No saved mapping');
  const joystickNames = Array.isArray(inputDiagnostics?.joystick_names)
    ? inputDiagnostics.joystick_names
    : [];
  const declarationRows = runtime.endpoints?.length
    ? runtime.endpoints
    : detectedDevices.slice(0, 4);

  return (
    <section className="cabinet-status" aria-label="Cabinet control status">
      <header className="cabinet-status__header">
        <div>
          <h2>Cabinet Control Status</h2>
          <p>One coherent view of what Chuck believes your cabinet currently is.</p>
        </div>
        <button
          type="button"
          className="cabinet-status__refresh"
          onClick={() => {
            refresh();
            refreshInputDiagnostics();
          }}
          disabled={loading || diagnosticsLoading}
        >
          {loading ? 'Refreshing…' : 'Refresh'}
        </button>
      </header>

      <div className="cabinet-status__grid">
        <article className={`cabinet-status__card cabinet-status__card--${connected.status || 'unknown'}`}>
          <span className="cabinet-status__label">Connected Board</span>
          <strong className="cabinet-status__value">{connectedDetectedLabel}</strong>
          {(connected.name || connected.vid || connected.pid || connected.device_id) && (
          <div className="cabinet-status__declaration">
            <select
              onChange={(event) => handleDeclaration(connected, event.target.value)}
              disabled={savingDeclaration || loading}
              value={getChuckDeclarationValue(connected)}
              aria-label="Declare connected board type in Chuck"
            >
              {CHUCK_ENCODER_DECLARATION_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
            {connectedDeclarationLabel && (
              <span className="cabinet-status__declared">{connectedDeclarationLabel}</span>
            )}
            {savingDeclaration && <span className="cabinet-status__source">Saving declaration...</span>}
          </div>
          )}
          <p className="cabinet-status__detail">{connected.summary}</p>
          {connectedVidPid && !usbDescriptor && (
            <span className="cabinet-status__source">VID/PID: {connectedVidPid}</span>
          )}
          {usbDescriptor && (
            <span
              className="cabinet-status__source"
              title={usbDescriptor.explanation || ''}
            >
              Windows descriptor: {descriptorName || 'XInput Controller'}
              {descriptorVidPid ? ` / ${descriptorVidPid}` : ''}
            </span>
          )}
          {!!interfaceList.length && (
            <span className="cabinet-status__source">
              Interfaces: {interfaceList.join(', ')}
            </span>
          )}
          {selectedAuthority?.authority_status && (
            <span className="cabinet-status__source">
              Authority: {selectedAuthority.authority_status}
            </span>
          )}
          {!!candidateList.length && (
            <span className="cabinet-status__source">
              Candidates: {candidateList
                .slice(0, 3)
                .map((candidate) => `${candidate.family || 'Unknown'} ${candidate.model || ''}`.trim())
                .join(', ')}
            </span>
          )}
          {connected.requires_operator_declaration && (
            <span className="cabinet-status__source">Declaration required before cabinet authority</span>
          )}
          {connected.ready_for_input_learn && (
            <span className="cabinet-status__source">Ready for input learn</span>
          )}
          {connected.source && (
            <span className="cabinet-status__source">Source: {connected.source}</span>
          )}
          {detectionFailure?.code && (
            <span className="cabinet-status__source">
              Failure: {detectionFailure.code}
            </span>
          )}
        </article>

        <article className={`cabinet-status__card cabinet-status__card--${saved.status || 'unknown'}`}>
          <span className="cabinet-status__label">Saved Cabinet Mapping</span>
          <strong className="cabinet-status__value">{savedLabel}</strong>
          <p className="cabinet-status__detail">{saved.summary}</p>
          {saved.last_modified && (
            <span className="cabinet-status__source">Saved: {saved.last_modified}</span>
          )}
          {saved.file_path && (
            <span className="cabinet-status__source">File: {saved.file_path}</span>
          )}
        </article>

        <article className="cabinet-status__card cabinet-status__card--runtime">
          <span className="cabinet-status__label">Runtime Endpoints</span>
          <strong className="cabinet-status__value">
            {runtime.endpoints?.length
              ? `${runtime.endpoints.length} child endpoint(s) visible`
              : detectedDevices.length
                ? `${detectedDevices.length} detected device(s) visible`
                : 'No child controllers visible'}
          </strong>
          <p className="cabinet-status__detail">{runtime.explanation}</p>
          {!!declarationRows.length && (
            <ul className="cabinet-status__list">
              {declarationRows.slice(0, 4).map((ep, idx) => {
                const ids = formatVidPid(ep.vid, ep.pid);
                const declarationLabel = getChuckDeclarationLabel(ep);
                return (
                  <li key={buildDeviceKey(ep, `runtime-${idx}`)}>
                    <span>{ep.name || ep.product || 'Unknown endpoint'}{ids ? ` - ${ids}` : ''}</span>
                    <select
                      className="cabinet-status__declaration-select"
                      value={getChuckDeclarationValue(ep)}
                      disabled={savingDeclaration || loading}
                      aria-label={`Declare ${ep.name || ep.product || 'endpoint'} in Chuck`}
                      onChange={(event) => handleDeclaration(ep, event.target.value)}
                    >
                      {CHUCK_ENCODER_DECLARATION_OPTIONS.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                    {declarationLabel && (
                      <span className="cabinet-status__declared">{declarationLabel}</span>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </article>

        <article className="cabinet-status__card cabinet-status__card--runtime">
          <span className="cabinet-status__label">Input Diagnostics</span>
          <strong className="cabinet-status__value">
            {inputDiagnostics
              ? `${inputDiagnostics.joystick_count ?? 0} pygame joystick(s)`
              : 'Diagnostics not loaded'}
          </strong>
          <p className="cabinet-status__detail">
            {inputDiagnostics?.listener_active
              ? 'Input listener is active.'
              : 'Input listener is idle until Input Learn is armed.'}
          </p>
          {inputDiagnostics && (
            <>
              <span className="cabinet-status__source">
                pygame: {inputDiagnostics.pygame_available ? 'available' : 'unavailable'}
                {inputDiagnostics.pygame_joystick_initialized ? ' / joystick ready' : ' / joystick not initialized'}
              </span>
              <span className="cabinet-status__source">
                Learn mode: {inputDiagnostics.learn_mode ? 'on' : 'off'}
              </span>
              <span className="cabinet-status__source">
                Polling loop: {inputDiagnostics.gamepad_polling_active ? 'active' : 'idle'}
              </span>
              {inputDiagnostics.last_raw_code && (
                <span className="cabinet-status__source">
                  Last raw code: {inputDiagnostics.last_raw_code}
                </span>
              )}
              {!!joystickNames.length && (
                <ul className="cabinet-status__list">
                  {joystickNames.slice(0, 4).map((joystick) => (
                    <li key={`${joystick.index}-${joystick.name || 'joystick'}`}>
                      JS{joystick.index}: {joystick.name || 'Unnamed joystick'}
                    </li>
                  ))}
                </ul>
              )}
              {inputDiagnostics.capture_loop_error && (
                <span className="cabinet-status__source">
                  Capture loop error: {inputDiagnostics.capture_loop_error}
                </span>
              )}
            </>
          )}
          {diagnosticsError && (
            <span className="cabinet-status__source">{diagnosticsError}</span>
          )}
        </article>

        <article className={`cabinet-status__card cabinet-status__card--${cascade.status || 'unknown'}`}>
          <span className="cabinet-status__label">Downstream Sync</span>
          <strong className="cabinet-status__value">
            {cascade.status ? `Cascade ${cascade.status}` : 'Cascade status unknown'}
          </strong>
          <p className="cabinet-status__detail">{cascade.summary}</p>
          {cascade.led?.status && (
            <span className="cabinet-status__source">
              LED baseline: {cascade.led.status}
              {cascade.led.last_synced ? ` • synced ${cascade.led.last_synced}` : ''}
            </span>
          )}
          {cascade.updated_at && (
            <span className="cabinet-status__source">Baseline: {cascade.updated_at}</span>
          )}
        </article>
      </div>

      <div className="cabinet-status__warnings">
        <h3>Warnings &amp; Drift</h3>
        {warnings.length ? (
          <ul>
            {warnings.map((w, idx) => (
              <li
                key={`${w.code || 'warn'}-${idx}`}
                className={`cabinet-status__warning cabinet-status__warning--${w.severity || 'info'}`}
              >
                <strong>{w.title}</strong>
                <span>{w.detail}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="cabinet-status__healthy">No drift detected. Chuck is happy.</p>
        )}
      </div>
    </section>
  );
}
