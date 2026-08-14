"""Read-only raw input monitor for Controller Chuck.

Board identity tells us a Brook or other encoder is connected. It does not prove
that the Windows input APIs feeding Chuck can see a physical press. This service
builds the missing truth table before proof or teaching trusts any backend.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional
from uuid import uuid4

from . import input_detector
from ..pygame_runtime import run_on_sdl_thread

logger = logging.getLogger(__name__)

RAW_MONITOR_SCHEMA_VERSION = "controller_raw_input_monitor.v1"
_POLL_INTERVAL_SECONDS = 0.05
_PYGAME_AXIS_THRESHOLD = 0.5
_XINPUT_TRIGGER_THRESHOLD = 30
_XINPUT_THUMB_THRESHOLD = 12000
_WINMM_AXIS_THRESHOLD_RATIO = 0.35
_WINMM_POV_CENTERED = 0xFFFF
_SUSTAINED_ACTIVE_SECONDS = 0.20
_WINMM_PROOF_AXES = {"x", "y"}


def _utc_now() -> str:
    return datetime.utcnow().isoformat() + "Z"


def _stable_signature(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _status_from_rows(rows: List[Dict[str, Any]]) -> str:
    if any(
        (row.get("changed") or row.get("sustained_active"))
        and row.get("active_controls")
        for row in rows
    ):
        return "input_detected"
    if any(row.get("available") for row in rows):
        return "listening"
    return "unavailable"


class RawInputMonitorService:
    """Poll every available input backend and report which one actually moves."""

    def __init__(
        self,
        sampler: Optional[Callable[[], List[Dict[str, Any]]]] = None,
        poll_interval_seconds: float = _POLL_INTERVAL_SECONDS,
    ) -> None:
        self._sampler = sampler
        self._poll_interval_seconds = poll_interval_seconds
        self._lock = threading.Lock()
        self._active: Optional[Dict[str, Any]] = None
        self._active_stop_event: Optional[threading.Event] = None
        self._keyboard_listener: Optional[Any] = None
        self.minimum_timeout_seconds = 5.0

    def start(
        self,
        *,
        persona: str = "controller-chuck",
        expected_source: Optional[Dict[str, Any]] = None,
        timeout_ms: int = 10000,
    ) -> Dict[str, Any]:
        timeout_seconds = max(
            self.minimum_timeout_seconds,
            min(float(timeout_ms or 10000) / 1000.0, 30.0),
        )
        session_id = f"rawinput-{uuid4().hex[:12]}"
        stop_event = threading.Event()
        keyboard_events: List[Dict[str, Any]] = []
        baseline_rows = self._sample_rows(keyboard_events=keyboard_events)
        session: Dict[str, Any] = {
            "schema_version": RAW_MONITOR_SCHEMA_VERSION,
            "session_id": session_id,
            "status": _status_from_rows(baseline_rows),
            "persona": persona or "controller-chuck",
            "started_at": _utc_now(),
            "timeout_ms": int(timeout_seconds * 1000),
            "expected_source": expected_source,
            "message": "Press one cabinet direction or button to show which backend moves.",
            "truth_table": baseline_rows,
            "detected_backend": None,
        }
        baseline_signatures = {
            row["backend"]: row.get("active_signature", "")
            for row in baseline_rows
        }

        with self._lock:
            self._stop_active_locked()
            self._active = session
            self._active_stop_event = stop_event

        self._start_keyboard_listener(keyboard_events)
        thread = threading.Thread(
            target=self._watch_session,
            kwargs={
                "session_id": session_id,
                "stop_event": stop_event,
                "timeout_seconds": timeout_seconds,
                "baseline_signatures": baseline_signatures,
                "keyboard_events": keyboard_events,
            },
            daemon=True,
            name=f"ChuckRawInputMonitor-{session_id}",
        )
        thread.start()
        return self.status()

    def status(self) -> Dict[str, Any]:
        with self._lock:
            if self._active is None:
                return {
                    "schema_version": RAW_MONITOR_SCHEMA_VERSION,
                    "status": "not_started",
                    "message": "Raw input monitor has not been started.",
                    "truth_table": [],
                    "detected_backend": None,
                }
            return dict(self._active)

    def stop(self) -> Dict[str, Any]:
        with self._lock:
            if self._active_stop_event is not None:
                self._active_stop_event.set()
            if self._active and self._active.get("status") == "listening":
                self._active["status"] = "stopped"
                self._active["stopped_at"] = _utc_now()
                self._active["message"] = "Raw input monitor stopped."
            self._stop_keyboard_listener()
            if self._active:
                return dict(self._active)
            return {
                "schema_version": RAW_MONITOR_SCHEMA_VERSION,
                "status": "not_started",
                "message": "Raw input monitor has not been started.",
                "truth_table": [],
                "detected_backend": None,
            }

    def _stop_active_locked(self) -> None:
        if self._active_stop_event is not None:
            self._active_stop_event.set()
        self._stop_keyboard_listener()

    def _watch_session(
        self,
        *,
        session_id: str,
        stop_event: threading.Event,
        timeout_seconds: float,
        baseline_signatures: Dict[str, str],
        keyboard_events: List[Dict[str, Any]],
    ) -> None:
        deadline = time.time() + timeout_seconds
        active_since_by_backend: Dict[str, tuple[str, float]] = {}
        try:
            while time.time() < deadline and not stop_event.is_set():
                polled_at = time.time()
                rows = self._sample_rows(
                    keyboard_events=keyboard_events,
                    baseline_signatures=baseline_signatures,
                    active_since_by_backend=active_since_by_backend,
                    polled_at=polled_at,
                )
                detected = self._first_detected_backend(rows)
                with self._lock:
                    if not self._active or self._active.get("session_id") != session_id:
                        return
                    self._active["truth_table"] = rows
                    self._active["polled_at"] = _utc_now()
                    if detected:
                        self._active["status"] = "input_detected"
                        self._active["detected_at"] = _utc_now()
                        self._active["detected_backend"] = detected
                        self._active["message"] = (
                            f"{detected.get('label') or detected.get('backend')} moved: "
                            f"{detected.get('control_code')}."
                        )
                        return
                time.sleep(self._poll_interval_seconds)

            with self._lock:
                if (
                    self._active
                    and self._active.get("session_id") == session_id
                    and self._active.get("status") == "listening"
                ):
                    self._active["status"] = "not_readable"
                    self._active["timed_out_at"] = _utc_now()
                    self._active["message"] = (
                        "Board detected, but no backend saw movement. Open the raw "
                        "input monitor, press a control, and compare pygame, XInput, "
                        "WinMM, keyboard, and raw HID rows."
                    )
        except Exception as exc:  # pragma: no cover - unexpected worker failure must be visible
            logger.exception("Controller raw input monitor failed")
            with self._lock:
                if self._active and self._active.get("session_id") == session_id:
                    self._active["status"] = "error"
                    self._active["message"] = f"Raw input monitor failed: {exc}"
                    self._active["error"] = str(exc)
        finally:
            self._stop_keyboard_listener()

    def _sample_rows(
        self,
        *,
        keyboard_events: Optional[List[Dict[str, Any]]] = None,
        baseline_signatures: Optional[Dict[str, str]] = None,
        active_since_by_backend: Optional[Dict[str, tuple[str, float]]] = None,
        polled_at: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        rows = self._sampler() if self._sampler else [
            self._pygame_row(),
            self._xinput_row(),
            self._winmm_row(),
            self._keyboard_row(keyboard_events or []),
            self._raw_hid_row(),
        ]
        normalized: List[Dict[str, Any]] = []
        for row in rows:
            active_controls = self._filter_active_controls(
                row.get("backend"),
                list(row.get("active_controls") or []),
            )
            row = {
                **row,
                "active_controls": active_controls,
                "active_signature": _stable_signature(active_controls),
            }
            baseline = (baseline_signatures or {}).get(row["backend"])
            row["changed"] = bool(
                baseline is not None
                and row["active_signature"] != baseline
            )
            row["sustained_active"] = False
            if active_since_by_backend is not None and active_controls:
                now = polled_at if polled_at is not None else time.time()
                backend_key = str(row["backend"])
                prior = active_since_by_backend.get(backend_key)
                if prior is None or prior[0] != row["active_signature"]:
                    active_since_by_backend[backend_key] = (row["active_signature"], now)
                else:
                    row["sustained_active"] = (
                        now - prior[1]
                    ) >= _SUSTAINED_ACTIVE_SECONDS
            elif active_since_by_backend is not None:
                active_since_by_backend.pop(str(row["backend"]), None)
            normalized.append(row)
        return normalized

    def _filter_active_controls(
        self,
        backend: Any,
        active_controls: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        if backend != "winmm":
            return active_controls
        filtered: List[Dict[str, Any]] = []
        for control in active_controls:
            code = str(control.get("code") or "")
            axis_name = str(control.get("axis") or "").lower()
            if not axis_name and code.startswith("WINMM_"):
                parts = code.split("_")
                if len(parts) >= 4:
                    axis_name = parts[2].lower()
            if control.get("type") == "axis" and axis_name not in _WINMM_PROOF_AXES:
                continue
            filtered.append(control)
        return filtered

    def _first_detected_backend(self, rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        for row in rows:
            controls = row.get("active_controls") or []
            reason = None
            if row.get("changed"):
                reason = "changed_from_baseline"
            elif row.get("sustained_active"):
                # WHY(CHUCK-RAW-PROOF): cabinet operators often press/hold while
                # the monitor is arming. If the truth table visibly shows a held
                # physical control, requiring a baseline transition makes Chuck
                # call real input "not readable." Acceptance is still explicit.
                reason = "sustained_active_control"
            if not reason or not controls:
                continue
            first = controls[0]
            return {
                "backend": row.get("backend"),
                "label": row.get("label"),
                "backend_id": first.get("backend_id"),
                "control_code": first.get("code"),
                "control_type": first.get("type"),
                "device": first.get("device") or row.get("connected_devices", [None])[0],
                "raw_control": first,
                "detection_reason": reason,
                "confidence": "operator_observed_press",
            }
        return None

    def _pygame_row(self) -> Dict[str, Any]:
        return run_on_sdl_thread(self._pygame_row_unlocked)

    def _pygame_row_unlocked(self) -> Dict[str, Any]:
        pygame = input_detector.pygame
        if pygame is None:
            return {
                "backend": "pygame",
                "label": "pygame joystick",
                "available": False,
                "connected_devices": [],
                "baseline_state": None,
                "current_state": None,
                "active_controls": [],
                "errors": [input_detector._PYGAME_IMPORT_ERROR or "pygame unavailable"],
            }
        try:
            if not pygame.get_init():
                pygame.init()
            if not pygame.joystick.get_init():
                pygame.joystick.init()
            pygame.event.pump()
            devices: List[Dict[str, Any]] = []
            active: List[Dict[str, Any]] = []
            for index in range(pygame.joystick.get_count()):
                js = pygame.joystick.Joystick(index)
                if not js.get_init():
                    js.init()
                buttons = [bool(js.get_button(i)) for i in range(js.get_numbuttons())]
                axes = [round(float(js.get_axis(i)), 3) for i in range(js.get_numaxes())]
                hats = [tuple(js.get_hat(i)) for i in range(js.get_numhats())]
                device = {
                    "index": index,
                    "name": js.get_name(),
                    "num_buttons": js.get_numbuttons(),
                    "num_axes": js.get_numaxes(),
                    "num_hats": js.get_numhats(),
                }
                devices.append(device)
                for button_index, pressed in enumerate(buttons):
                    if pressed:
                        active.append({
                            "code": f"BTN_{button_index}_JS{index}",
                            "type": "button",
                            "backend_id": index,
                            "device": device,
                        })
                for axis_index, value in enumerate(axes):
                    if abs(value) > _PYGAME_AXIS_THRESHOLD:
                        active.append({
                            "code": f"AXIS_{axis_index}{'+' if value > 0 else '-'}_JS{index}",
                            "type": "axis",
                            "backend_id": index,
                            "value": value,
                            "device": device,
                        })
                for hat_index, hat in enumerate(hats):
                    x_value, y_value = hat
                    direction = None
                    if y_value == 1:
                        direction = "UP"
                    elif y_value == -1:
                        direction = "DOWN"
                    elif x_value == -1:
                        direction = "LEFT"
                    elif x_value == 1:
                        direction = "RIGHT"
                    if direction:
                        active.append({
                            "code": f"DPAD_{direction}_JS{index}",
                            "type": "dpad",
                            "backend_id": index,
                            "device": device,
                            "hat_index": hat_index,
                        })
            return {
                "backend": "pygame",
                "label": "pygame joystick",
                "available": True,
                "connected_devices": devices,
                "baseline_state": None,
                "current_state": {"devices": devices},
                "active_controls": active,
                "errors": [],
            }
        except Exception as exc:
            logger.warning("pygame raw monitor sample failed: %s", exc)
            return {
                "backend": "pygame",
                "label": "pygame joystick",
                "available": False,
                "connected_devices": [],
                "baseline_state": None,
                "current_state": None,
                "active_controls": [],
                "errors": [str(exc)],
            }

    def _xinput_row(self) -> Dict[str, Any]:
        snapshot = input_detector.get_xinput_diagnostics_snapshot()
        active: List[Dict[str, Any]] = []
        devices = [slot for slot in snapshot.get("xinput_slots") or [] if slot.get("connected")]
        for slot in devices:
            index = int(slot.get("index") or 0)
            mask = int(slot.get("button_bitmask") or 0)
            for bit, label in input_detector._XINPUT_BUTTONS.items():
                if mask & bit:
                    active.append({
                        "code": f"XINPUT_{index}_{label}",
                        "type": "button",
                        "backend_id": index,
                        "device": slot,
                    })
            if int(slot.get("left_trigger") or 0) >= _XINPUT_TRIGGER_THRESHOLD:
                active.append({"code": f"XINPUT_{index}_LEFT_TRIGGER", "type": "axis", "backend_id": index, "device": slot})
            if int(slot.get("right_trigger") or 0) >= _XINPUT_TRIGGER_THRESHOLD:
                active.append({"code": f"XINPUT_{index}_RIGHT_TRIGGER", "type": "axis", "backend_id": index, "device": slot})
            self._append_xinput_thumb_controls(active, slot, index)
        return {
            "backend": "xinput",
            "label": "Windows XInput",
            "available": bool(snapshot.get("xinput_available")),
            "connected_devices": devices,
            "baseline_state": None,
            "current_state": {"slots": devices},
            "active_controls": active,
            "errors": [snapshot["xinput_error"]] if snapshot.get("xinput_error") else [],
        }

    def _append_xinput_thumb_controls(
        self,
        active: List[Dict[str, Any]],
        slot: Dict[str, Any],
        index: int,
    ) -> None:
        axes = (
            ("thumb_lx", "LEFT_STICK_RIGHT", "LEFT_STICK_LEFT"),
            ("thumb_ly", "LEFT_STICK_UP", "LEFT_STICK_DOWN"),
            ("thumb_rx", "RIGHT_STICK_RIGHT", "RIGHT_STICK_LEFT"),
            ("thumb_ry", "RIGHT_STICK_UP", "RIGHT_STICK_DOWN"),
        )
        for field, positive_label, negative_label in axes:
            value = int(slot.get(field) or 0)
            if value >= _XINPUT_THUMB_THRESHOLD:
                active.append({"code": f"XINPUT_{index}_{positive_label}", "type": "axis", "backend_id": index, "device": slot, "value": value})
            elif value <= -_XINPUT_THUMB_THRESHOLD:
                active.append({"code": f"XINPUT_{index}_{negative_label}", "type": "axis", "backend_id": index, "device": slot, "value": value})

    def _winmm_row(self) -> Dict[str, Any]:
        snapshot = input_detector.get_winmm_diagnostics_snapshot()
        devices = [device for device in snapshot.get("winmm_devices") or [] if device.get("connected")]
        active: List[Dict[str, Any]] = []
        for device in devices:
            index = int(device.get("index") or 0)
            button_mask = int(device.get("buttons_bitmask") or 0)
            for button_index in range(32):
                if button_mask & (1 << button_index):
                    active.append({
                        "code": f"WINMM_{index}_BTN_{button_index}",
                        "type": "button",
                        "backend_id": index,
                        "device": device,
                    })
            pov_direction = self._winmm_pov_direction(device.get("pov"))
            if pov_direction:
                active.append({"code": f"WINMM_{index}_POV_{pov_direction}", "type": "dpad", "backend_id": index, "device": device})
            ranges = device.get("axis_ranges") or {}
            axes = device.get("axes") or {}
            for axis_name in ("x", "y", "z", "r", "u", "v"):
                if axis_name not in _WINMM_PROOF_AXES:
                    # WHY(CHUCK-WINMM-NOISE): this Brook/XInput-style device
                    # reports unused WinMM axes such as V at an endpoint while
                    # idle. X/Y are the cabinet stick axes; buttons and POV are
                    # still handled separately.
                    continue
                zone = self._winmm_axis_zone(axis_name, axes.get(axis_name), ranges)
                if zone != "neutral":
                    active.append({
                        "code": f"WINMM_{index}_{axis_name.upper()}_{zone.upper()}",
                        "type": "axis",
                        "backend_id": index,
                        "device": device,
                    })
        return {
            "backend": "winmm",
            "label": "Windows WinMM joystick",
            "available": bool(snapshot.get("winmm_available")),
            "connected_devices": devices,
            "baseline_state": None,
            "current_state": {"devices": devices},
            "active_controls": active,
            "errors": [snapshot["winmm_error"]] if snapshot.get("winmm_error") else [],
        }

    def _keyboard_row(self, keyboard_events: List[Dict[str, Any]]) -> Dict[str, Any]:
        return {
            "backend": "keyboard",
            "label": "Keyboard fallback",
            "available": input_detector.keyboard is not None,
            "connected_devices": [{"name": "pynput keyboard"}] if input_detector.keyboard is not None else [],
            "baseline_state": None,
            "current_state": {"events": list(keyboard_events[-5:])},
            "active_controls": list(keyboard_events[-5:]),
            "errors": [] if input_detector.keyboard is not None else ["pynput keyboard unavailable"],
        }

    def _raw_hid_row(self) -> Dict[str, Any]:
        try:
            import hid  # type: ignore
        except ImportError:
            return {
                "backend": "raw_hid",
                "label": "Raw HID / DirectInput",
                "available": False,
                "connected_devices": [],
                "baseline_state": None,
                "current_state": None,
                "active_controls": [],
                "errors": ["hidapi unavailable; pygame/WinMM are the active DirectInput-style probes."],
            }
        try:
            devices = hid.enumerate()
        except Exception as exc:
            logger.warning("Raw HID inventory failed: %s", exc)
            return {
                "backend": "raw_hid",
                "label": "Raw HID / DirectInput",
                "available": False,
                "connected_devices": [],
                "baseline_state": None,
                "current_state": None,
                "active_controls": [],
                "errors": [str(exc)],
            }
        return {
            "backend": "raw_hid",
            "label": "Raw HID / DirectInput",
            "available": True,
            "connected_devices": [
                {
                    "vendor_id": item.get("vendor_id"),
                    "product_id": item.get("product_id"),
                    "product_string": item.get("product_string"),
                    "path": str(item.get("path") or ""),
                }
                for item in devices
            ],
            "baseline_state": None,
            "current_state": {"device_count": len(devices)},
            "active_controls": [],
            "errors": ["Raw HID state polling is inventory-only in this pass."],
        }

    def _start_keyboard_listener(self, keyboard_events: List[Dict[str, Any]]) -> None:
        if input_detector.keyboard is None:
            return

        def _on_press(key: Any) -> None:
            try:
                name = getattr(key, "char", None) or getattr(key, "name", None) or str(key)
                code = f"KEY_{str(name).replace('Key.', '').upper()}"
                keyboard_events.append({
                    "code": code,
                    "type": "keyboard",
                    "backend_id": "keyboard",
                    "device": {"name": "pynput keyboard"},
                    "timestamp": time.time(),
                })
            except Exception:
                logger.exception("Raw monitor keyboard capture failed")

        try:
            self._keyboard_listener = input_detector.keyboard.Listener(on_press=_on_press)
            self._keyboard_listener.daemon = True
            self._keyboard_listener.start()
        except Exception as exc:
            logger.warning("Raw monitor keyboard listener unavailable: %s", exc)
            self._keyboard_listener = None

    def _stop_keyboard_listener(self) -> None:
        listener = self._keyboard_listener
        self._keyboard_listener = None
        if listener is None:
            return
        try:
            listener.stop()
        except Exception:
            logger.debug("Raw monitor keyboard listener stop failed", exc_info=True)

    def _winmm_axis_zone(self, axis_name: str, value: Any, ranges: Dict[str, Any]) -> str:
        try:
            minimum, maximum = ranges.get(axis_name) or [0, 65535]
            minimum = int(minimum)
            maximum = int(maximum)
            current = int(value)
        except Exception:
            return "neutral"
        span = max(maximum - minimum, 1)
        low_cutoff = minimum + int(span * _WINMM_AXIS_THRESHOLD_RATIO)
        high_cutoff = maximum - int(span * _WINMM_AXIS_THRESHOLD_RATIO)
        if current <= low_cutoff:
            return "negative"
        if current >= high_cutoff:
            return "positive"
        return "neutral"

    def _winmm_pov_direction(self, pov: Any) -> Optional[str]:
        try:
            value = int(pov)
        except Exception:
            return None
        if value == _WINMM_POV_CENTERED:
            return None
        if value >= 31500 or value < 4500:
            return "UP"
        if 4500 <= value < 13500:
            return "RIGHT"
        if 13500 <= value < 22500:
            return "DOWN"
        if 22500 <= value < 31500:
            return "LEFT"
        return None


_RAW_INPUT_MONITOR_SERVICE = RawInputMonitorService()


def get_raw_input_monitor_service() -> RawInputMonitorService:
    return _RAW_INPUT_MONITOR_SERVICE
