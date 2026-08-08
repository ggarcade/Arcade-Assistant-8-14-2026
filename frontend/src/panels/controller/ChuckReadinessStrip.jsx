import React, { useCallback, useEffect, useMemo, useState } from 'react';

const READINESS_ENDPOINT = '/api/local/chuck/readiness';
const DIAGNOSE_ENDPOINT = '/api/local/chuck/diagnose';

const STATUS_LABELS = {
  ready: 'Controls Ready',
  degraded: 'Degraded',
  blocked: 'Blocked',
  needs_setup: 'Needs Setup',
};

// Marry evidence (cabinet_bindings.json) is owned by the LED Blinky side; the
// strip only reports its state. "Drifted" means a Chuck mapping change
// invalidated a previously recorded marry.
const MARRY_STATE_LABELS = {
  ready: 'Attested',
  missing: 'Not created',
  drifted: 'Drifted',
  blocked: 'Blocked',
  unknown: 'Unknown',
};

function labelForStatus(status) {
  return STATUS_LABELS[status] || 'Unknown';
}

function evidenceLine(value) {
  if (!value) return null;
  if (typeof value === 'string') return value;
  if (Array.isArray(value)) {
    return value.slice(0, 2).map((item) => (
      typeof item === 'string' ? item : item?.summary || item?.code || JSON.stringify(item)
    )).filter(Boolean).join(' | ');
  }
  if (typeof value === 'object') {
    if (value.summary) return value.summary;
    if (value.status) return `Evidence status: ${value.status}`;
    if (value.verdict) return `Control proof: ${value.verdict}`;
  }
  return null;
}

export default function ChuckReadinessStrip({ headers, refreshKey = 0 }) {
  const [readiness, setReadiness] = useState(null);
  const [diagnosis, setDiagnosis] = useState(null);
  const [loading, setLoading] = useState(true);
  const [diagnosing, setDiagnosing] = useState(false);
  const [error, setError] = useState(null);

  const loadReadiness = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch(READINESS_ENDPOINT, {
        headers,
        cache: 'no-store',
      });
      if (!response.ok) {
        throw new Error(`Readiness load failed (${response.status})`);
      }
      const payload = await response.json();
      setReadiness(payload);
    } catch (err) {
      setError(err?.message || 'Chuck readiness is unavailable.');
    } finally {
      setLoading(false);
    }
  }, [headers]);

  const runDiagnosis = useCallback(async () => {
    setDiagnosing(true);
    setError(null);
    try {
      const response = await fetch(DIAGNOSE_ENDPOINT, {
        method: 'POST',
        headers,
        cache: 'no-store',
      });
      if (!response.ok) {
        throw new Error(`Diagnosis failed (${response.status})`);
      }
      const payload = await response.json();
      setDiagnosis(payload);
    } catch (err) {
      setError(err?.message || 'Chuck diagnosis is unavailable.');
    } finally {
      setDiagnosing(false);
    }
  }, [headers]);

  useEffect(() => {
    loadReadiness();
  }, [loadReadiness, refreshKey]);

  const status = readiness?.status || (error ? 'blocked' : 'unknown');
  const controlProof = readiness?.evidence?.control_proof?.verdict || 'Not measured';
  const marryEvidence = readiness?.evidence?.cabinet_binding || null;
  const marryLabel = MARRY_STATE_LABELS[marryEvidence?.state] || MARRY_STATE_LABELS.unknown;
  const issue = diagnosis?.issue || null;
  const issueEvidence = useMemo(() => evidenceLine(issue?.evidence), [issue]);

  return (
    <section
      className={`chuck-readiness chuck-readiness--${status}`}
      aria-label="Controller Chuck readiness"
    >
      <header className="chuck-readiness__header">
        <div>
          <span>Chuck Readiness</span>
          <strong>{loading && !readiness ? 'Reading...' : labelForStatus(status)}</strong>
        </div>
        <div className="chuck-readiness__actions">
          <button
            type="button"
            className="chuck-strip-btn"
            onClick={loadReadiness}
            disabled={loading || diagnosing}
          >
            {loading ? '...' : 'Refresh'}
          </button>
          <button
            type="button"
            className="chuck-strip-btn diagnostic"
            onClick={runDiagnosis}
            disabled={loading || diagnosing}
          >
            {diagnosing ? 'Checking...' : "What's wrong?"}
          </button>
        </div>
      </header>

      <div className="chuck-readiness__body">
        <p>{error || readiness?.summary || 'No local readiness evidence yet.'}</p>
        <dl>
          <div>
            <dt>Proof</dt>
            <dd>{controlProof}</dd>
          </div>
          <div>
            <dt>Owner</dt>
            <dd>{readiness?.owner_panel || 'Chuck'}</dd>
          </div>
          <div>
            <dt>Marry</dt>
            <dd title={marryEvidence?.summary || undefined}>{marryLabel}</dd>
          </div>
        </dl>
        {readiness?.next_action && (
          <div className="chuck-readiness__next">
            <span>Next</span>
            <strong>{readiness.next_action}</strong>
          </div>
        )}
      </div>

      {issue && (
        <div className="chuck-readiness__diagnosis" aria-live="polite">
          <span>{issue.severity || 'issue'} | {issue.code || 'diagnosis'}</span>
          <strong>{issue.summary}</strong>
          {issueEvidence && <em>{issueEvidence}</em>}
          {diagnosis?.next_action && <p>{diagnosis.next_action}</p>}
        </div>
      )}
    </section>
  );
}
