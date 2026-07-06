import { useEffect, useMemo, useRef, useState } from 'react';
import { buildStandardHeaders } from '../utils/identity';

const STATE_HEADERS = buildStandardHeaders({ panel: 'input-detection', scope: 'state' });
const INPUT_POLL_MS = 250;
const CHUCK_INPUT_OWNER = 'controller-chuck-input-listener';

async function inputDetectionStartError(response) {
  const payload = await response.json().catch(() => ({}));
  const detail = payload?.detail || payload;
  const message = typeof detail === 'string'
    ? detail
    : detail?.message || payload?.message || `Failed to start detection (${response.status})`;
  return new Error(`${message} (${response.status})`);
}

export function useInputDetection(enabled = false, expectedSource = null) {
  const [latestInput, setLatestInput] = useState(null);
  const [isActive, setIsActive] = useState(false);
  const [error, setError] = useState(null);
  const mountedRef = useRef(false);
  const lastTimestampRef = useRef(null);
  const ownerRef = useRef(CHUCK_INPUT_OWNER);
  const expectedSourceRequest = useMemo(() => {
    if (!expectedSource) return { key: '', error: null };
    try {
      return { key: JSON.stringify(expectedSource), error: null };
    } catch (err) {
      return {
        key: '',
        error: err?.message || 'Expected input source could not be serialized',
      };
    }
  }, [expectedSource]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    if (!enabled) {
      setIsActive(false);
      setLatestInput(null);
      setError(null);
      lastTimestampRef.current = null;
      return undefined;
    }

    let cancelled = false;
    let pollId = null;

    if (expectedSourceRequest.error) {
      setIsActive(false);
      setError(`Expected input source is invalid: ${expectedSourceRequest.error}`);
      return undefined;
    }

    let expectedSourcePayload = null;
    if (expectedSourceRequest.key) {
      try {
        expectedSourcePayload = JSON.parse(expectedSourceRequest.key);
      } catch (err) {
        setIsActive(false);
        setError(`Expected input source is invalid: ${err?.message || err}`);
        return undefined;
      }
    }

    const pollLatest = () => {
      fetch('/api/local/controller/input/latest', { headers: STATE_HEADERS, cache: 'no-store' })
        .then((res) => {
          if (!res.ok) {
            throw new Error(`Failed to read latest input (${res.status})`);
          }
          return res.json();
        })
        .then((data) => {
          if (!mountedRef.current || cancelled) return;
          setError(null);
          if (data?.event && data.event.timestamp !== lastTimestampRef.current) {
            lastTimestampRef.current = data.event.timestamp;
            setLatestInput(data.event);
          }
        })
        .catch((err) => {
          if (!cancelled && mountedRef.current) {
            setError(err?.message || 'Failed to read latest input');
          }
        });
    };

    const boardType = expectedSourcePayload?.board_type || null;
    fetch('/api/local/controller/input/start', {
      method: 'POST',
      headers: { ...STATE_HEADERS, 'Content-Type': 'application/json' },
      body: JSON.stringify({
        learn_mode: true,
        board_type: boardType,
        expected_source: expectedSourcePayload,
        owner: ownerRef.current,
        takeover_stale: true,
      }),
    })
      .then(async (response) => {
        if (!response.ok) {
          throw await inputDetectionStartError(response);
        }
        if (!cancelled && mountedRef.current) {
          setIsActive(true);
          setError(null);
          pollLatest();
          pollId = window.setInterval(pollLatest, INPUT_POLL_MS);
        }
      })
      .catch((err) => {
        if (!cancelled && mountedRef.current) {
          setIsActive(false);
          setError(err.message || 'Failed to start detection');
        }
      });

    return () => {
      cancelled = true;
      if (pollId) {
        window.clearInterval(pollId);
      }
      fetch('/api/local/controller/input/stop', {
        method: 'POST',
        headers: { ...STATE_HEADERS, 'Content-Type': 'application/json' },
        body: JSON.stringify({ owner: ownerRef.current }),
      })
        .catch((err) => {
          // Stop failures are visible in DevTools so a stuck listener is traceable.
          console.warn('Chuck input detection stop failed', err);
        })
        .finally(() => {
          if (mountedRef.current) {
            setIsActive(false);
          }
        });
    };
  }, [enabled, expectedSourceRequest.error, expectedSourceRequest.key]);

  return { latestInput, isActive, error };
}
