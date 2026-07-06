"""Controller input proof service.

This service separates "Windows sees a board" from "Arcade Assistant can read
physical presses from that board." Proof never writes mappings; it only records
which input backend produced a real operator press after the operator accepts it.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional
from uuid import uuid4

from backend.services.controller_shared import serialize_input_event

from .input_detector import InputDetectionService, InputEvent

logger = logging.getLogger(__name__)

PROOF_SCHEMA_VERSION = "controller_input_proof.v1"
PROOF_RELATIVE_PATH = Path("state") / "controller" / "input_proof.json"


def _utc_now() -> str:
    return datetime.utcnow().isoformat() + "Z"


def _proof_path(drive_root: Path) -> Path:
    return Path(drive_root) / PROOF_RELATIVE_PATH


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    tmp_path.replace(path)


def build_board_fingerprint(expected_source: Optional[Dict[str, Any]]) -> Optional[str]:
    """Build a stable proof key from the declared cabinet source."""
    if not expected_source:
        return None
    parts = [
        expected_source.get("registry_id"),
        expected_source.get("logical_vid") or expected_source.get("vid"),
        expected_source.get("logical_pid") or expected_source.get("pid"),
        expected_source.get("logical_name") or expected_source.get("name"),
        expected_source.get("board_type"),
    ]
    normalized = "|".join(str(part).strip().lower() for part in parts if part)
    return normalized or None


def load_accepted_input_proof(drive_root: Path) -> Optional[Dict[str, Any]]:
    path = _proof_path(drive_root)
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Controller input proof state is unreadable: %s", exc)
        return {
            "status": "unreadable",
            "error": str(exc),
            "path": str(path),
        }
    if payload.get("schema_version") != PROOF_SCHEMA_VERSION:
        return {
            "status": "unreadable",
            "error": "unsupported proof schema",
            "path": str(path),
        }
    return payload


def accepted_proof_matches_expected(
    proof: Optional[Dict[str, Any]],
    expected_source: Optional[Dict[str, Any]],
) -> bool:
    if not proof or proof.get("status") != "accepted":
        return False
    expected_fingerprint = build_board_fingerprint(expected_source)
    if not expected_fingerprint:
        return True
    proof_fingerprint = proof.get("board_fingerprint")
    return bool(proof_fingerprint and proof_fingerprint == expected_fingerprint)


class ControllerInputProofService:
    """Run one operator-guided proof session at a time."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active: Optional[Dict[str, Any]] = None
        self._active_stop_event: Optional[threading.Event] = None
        self._active_raw_monitor_service: Optional[Any] = None
        self.minimum_timeout_seconds = 20.0

    def start(
        self,
        *,
        drive_root: Path,
        input_service: InputDetectionService,
        raw_monitor_service: Optional[Any] = None,
        persona: str,
        expected_source: Optional[Dict[str, Any]],
        timeout_ms: int = 10000,
    ) -> Dict[str, Any]:
        timeout_seconds = max(self.minimum_timeout_seconds, min(float(timeout_ms) / 1000.0, 30.0))
        session_id = f"inputproof-{uuid4().hex[:12]}"
        stop_event = threading.Event()
        detected_event = threading.Event()
        board_fingerprint = build_board_fingerprint(expected_source)
        session: Dict[str, Any] = {
            "schema_version": PROOF_SCHEMA_VERSION,
            "session_id": session_id,
            "status": "listening",
            "persona": persona or "controller-chuck",
            "started_at": _utc_now(),
            "timeout_ms": int(timeout_seconds * 1000),
            "expected_source": expected_source,
            "board_fingerprint": board_fingerprint,
            "message": "Press and hold any cabinet direction or button for two seconds.",
            "attempts": [],
            "detected_event": None,
            "accepted_proof": load_accepted_input_proof(drive_root),
            "raw_monitor_status": None,
        }
        if raw_monitor_service is not None:
            session["raw_monitor_status"] = raw_monitor_service.start(
                persona=persona,
                expected_source=expected_source,
                timeout_ms=int(timeout_seconds * 1000),
            )

        def proof_handler(event: InputEvent) -> None:
            payload = serialize_input_event(event)
            if payload.get("source_matches_cabinet") is False:
                with self._lock:
                    session["attempts"].append({
                        "timestamp": _utc_now(),
                        "status": "rejected_source",
                        "event": payload,
                        "message": payload.get("source_warning")
                        or "Input came from another device.",
                    })
                return

            proof_payload = self._build_proof_payload(
                session=session,
                event_payload=payload,
            )
            with self._lock:
                session["status"] = "proof_detected"
                session["detected_at"] = _utc_now()
                session["detected_event"] = payload
                session["proof"] = proof_payload
                session["message"] = "Input readable. Accept this source to use it for learning."
            detected_event.set()

        with self._lock:
            if self._active_stop_event is not None:
                self._active_stop_event.set()
            if self._active_raw_monitor_service is not None:
                self._active_raw_monitor_service.stop()
            self._active = session
            self._active_stop_event = stop_event
            self._active_raw_monitor_service = raw_monitor_service

        input_service.set_learn_mode(True)
        input_service.set_expected_learn_source(expected_source)
        input_service.register_handler(proof_handler)
        input_service.start_listening()

        thread = threading.Thread(
            target=self._watch_session,
            kwargs={
                "drive_root": drive_root,
                "input_service": input_service,
                "proof_handler": proof_handler,
                "session_id": session_id,
                "stop_event": stop_event,
                "detected_event": detected_event,
                "timeout_seconds": timeout_seconds,
                "raw_monitor_service": raw_monitor_service,
            },
            daemon=True,
            name=f"ControllerInputProof-{session_id}",
        )
        thread.start()
        return self.status(drive_root)

    def status(self, drive_root: Path) -> Dict[str, Any]:
        accepted = load_accepted_input_proof(drive_root)
        with self._lock:
            active = dict(self._active) if self._active else None
            raw_monitor_service = self._active_raw_monitor_service
        if active and raw_monitor_service is not None:
            active["raw_monitor_status"] = raw_monitor_service.status()
        if active:
            active["accepted_proof"] = accepted
            return active
        return {
            "schema_version": PROOF_SCHEMA_VERSION,
            "status": "accepted" if accepted and accepted.get("status") == "accepted" else "not_started",
            "accepted_proof": accepted,
            "message": (
                "Input proof accepted."
                if accepted and accepted.get("status") == "accepted"
                else "No accepted controller input proof yet."
            ),
        }

    def stop(self, drive_root: Path) -> Dict[str, Any]:
        with self._lock:
            if self._active_stop_event is not None:
                self._active_stop_event.set()
            if self._active_raw_monitor_service is not None:
                self._active_raw_monitor_service.stop()
            if self._active is not None and self._active.get("status") == "listening":
                self._active["status"] = "stopped"
                self._active["message"] = "Input proof stopped."
                self._active["stopped_at"] = _utc_now()
        return self.status(drive_root)

    def accept(self, drive_root: Path, session_id: Optional[str] = None) -> Dict[str, Any]:
        with self._lock:
            if not self._active or self._active.get("status") != "proof_detected":
                raise ValueError("No detected controller input proof is ready to accept.")
            if session_id and self._active.get("session_id") != session_id:
                raise ValueError("Detected controller input proof session id does not match.")
            proof = dict(self._active.get("proof") or {})
            proof["status"] = "accepted"
            proof["accepted_at"] = _utc_now()
            self._active["status"] = "accepted"
            self._active["accepted_proof"] = proof
            self._active["message"] = "Input proof accepted."

        try:
            _atomic_write_json(_proof_path(drive_root), proof)
        except Exception as exc:
            logger.exception("Failed to persist controller input proof")
            raise RuntimeError(f"input_proof_persist_failed: {exc}") from exc
        return self.status(drive_root)

    def _watch_session(
        self,
        *,
        drive_root: Path,
        input_service: InputDetectionService,
        proof_handler: Any,
        session_id: str,
        stop_event: threading.Event,
            detected_event: threading.Event,
            timeout_seconds: float,
            raw_monitor_service: Optional[Any] = None,
    ) -> None:
        deadline = time.time() + timeout_seconds
        try:
            while time.time() < deadline and not stop_event.is_set():
                if detected_event.wait(timeout=0.1):
                    return
                diagnostics = input_service.diagnostics_snapshot()
                raw_status = raw_monitor_service.status() if raw_monitor_service is not None else None
                with self._lock:
                    if self._active and self._active.get("session_id") == session_id:
                        self._active["last_diagnostics"] = self._compact_diagnostics(diagnostics)
                        self._active["raw_monitor_status"] = raw_status
                candidate = (raw_status or {}).get("detected_backend")
                if candidate:
                    proof_payload = self._build_proof_payload_from_raw_candidate(
                        session=self._active or {},
                        candidate=candidate,
                    )
                    with self._lock:
                        if self._active and self._active.get("session_id") == session_id:
                            self._active["status"] = "proof_detected"
                            self._active["detected_at"] = _utc_now()
                            self._active["detected_event"] = proof_payload["raw_event"]
                            self._active["proof"] = proof_payload
                            self._active["message"] = (
                                "Input readable. Accept this proven backend to use it for learning."
                            )
                    detected_event.set()
                    return
                emitted_codes = input_service.emit_current_active_inputs()
                if emitted_codes:
                    with self._lock:
                        if self._active and self._active.get("session_id") == session_id:
                            self._active["held_input_candidates"] = emitted_codes
                    if detected_event.wait(timeout=0.01):
                        return

            with self._lock:
                if (
                    self._active
                    and self._active.get("session_id") == session_id
                    and self._active.get("status") == "listening"
                ):
                    self._active["status"] = "not_readable"
                    self._active["timed_out_at"] = _utc_now()
                    self._active["message"] = (
                        "Board detected, but no readable input changed through "
                        "XInput, pygame, WinMM, or keyboard. Hold a control during proof; "
                        "if joy.cpl also stays still, Windows is not receiving cabinet input."
                    )
        except Exception as exc:  # pragma: no cover - unexpected worker failure must be visible
            logger.exception("Controller input proof worker failed")
            with self._lock:
                if self._active and self._active.get("session_id") == session_id:
                    self._active["status"] = "error"
                    self._active["message"] = f"Input proof failed: {exc}"
                    self._active["error"] = str(exc)
        finally:
            input_service.unregister_handler(proof_handler)
            input_service.set_learn_mode(False)
            input_service.set_expected_learn_source(None)
            input_service.stop_listening()
            if raw_monitor_service is not None:
                raw_monitor_service.stop()

    def _build_proof_payload(
        self,
        *,
        session: Dict[str, Any],
        event_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        raw_input = event_payload.get("raw_input") or {}
        backend = (
            raw_input.get("backend")
            or raw_input.get("type")
            or event_payload.get("input_mode")
            or "unknown"
        )
        device_identity = event_payload.get("device_identity") or {}
        return {
            "schema_version": PROOF_SCHEMA_VERSION,
            "status": "detected",
            "session_id": session.get("session_id"),
            "persona": session.get("persona"),
            "board_fingerprint": session.get("board_fingerprint"),
            "expected_source": session.get("expected_source"),
            "backend": backend,
            "backend_id": raw_input.get("winmm_device_index")
            if backend == "winmm"
            else raw_input.get("xinput_index", raw_input.get("joystick_index")),
            "first_changed_control": event_payload.get("keycode"),
            "raw_event": event_payload,
            "board_name": (
                device_identity.get("name")
                or device_identity.get("product")
                or (session.get("expected_source") or {}).get("logical_name")
            ),
            "source_identity": device_identity,
            "proven_at": _utc_now(),
            "confidence": "operator_observed_press",
            "proof_path": str(PROOF_RELATIVE_PATH),
        }

    def _build_proof_payload_from_raw_candidate(
        self,
        *,
        session: Dict[str, Any],
        candidate: Dict[str, Any],
    ) -> Dict[str, Any]:
        raw_event = {
            "timestamp": time.time(),
            "keycode": candidate.get("control_code"),
            "control_key": "unmapped",
            "input_mode": candidate.get("backend") or "unknown",
            "raw_input": candidate.get("raw_control") or {},
            "device_identity": candidate.get("device") or {},
            "source_matches_cabinet": True,
        }
        return {
            "schema_version": PROOF_SCHEMA_VERSION,
            "status": "detected",
            "session_id": session.get("session_id"),
            "persona": session.get("persona"),
            "board_fingerprint": session.get("board_fingerprint"),
            "expected_source": session.get("expected_source"),
            "backend": candidate.get("backend") or "unknown",
            "backend_id": candidate.get("backend_id"),
            "first_changed_control": candidate.get("control_code"),
            "raw_event": raw_event,
            "board_name": (
                (candidate.get("device") or {}).get("name")
                or (candidate.get("device") or {}).get("product")
                or (session.get("expected_source") or {}).get("logical_name")
            ),
            "source_identity": candidate.get("device") or {},
            "proven_at": _utc_now(),
            "confidence": candidate.get("confidence") or "operator_observed_press",
            "proof_path": str(PROOF_RELATIVE_PATH),
        }

    def _compact_diagnostics(self, diagnostics: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "listener_active": diagnostics.get("listener_active"),
            "learn_mode": diagnostics.get("learn_mode"),
            "last_raw_code": diagnostics.get("last_raw_code"),
            "last_event_time": diagnostics.get("last_event_time"),
            "capture_loop_error": diagnostics.get("capture_loop_error"),
            "pygame": {
                "available": diagnostics.get("pygame_available"),
                "joystick_count": diagnostics.get("joystick_count"),
                "last_state_change_seen": diagnostics.get("last_state_change_seen"),
                "poll_iterations": diagnostics.get("poll_iterations"),
            },
            "xinput": {
                "available": diagnostics.get("xinput_available"),
                "connected_indexes": diagnostics.get("xinput_connected_indexes"),
                "last_state_change_seen": diagnostics.get("xinput_last_state_change_seen"),
                "poll_iterations": diagnostics.get("xinput_poll_iterations"),
            },
            "winmm": {
                "available": diagnostics.get("winmm_available"),
                "connected_indexes": diagnostics.get("winmm_connected_indexes"),
                "last_state_change_seen": diagnostics.get("winmm_last_state_change_seen"),
                "poll_iterations": diagnostics.get("winmm_poll_iterations"),
            },
        }


_INPUT_PROOF_SERVICE = ControllerInputProofService()


def get_input_proof_service() -> ControllerInputProofService:
    return _INPUT_PROOF_SERVICE
