import time
from pathlib import Path

from backend.services.chuck.input_detector import InputDetectionService, InputEvent
from backend.services.chuck.input_proof import (
    ControllerInputProofService,
    accepted_proof_matches_expected,
    load_accepted_input_proof,
)


EXPECTED_BROOK = {
    "logical_name": "Brook Universal Fighting Board",
    "logical_vid": "0x0c12",
    "logical_pid": "0x0ef8",
    "board_type": "brook_ufb",
}


class FakeInputService:
    def __init__(self):
        self.handlers = []
        self.learn_mode = False
        self.expected_source = None
        self.started = False
        self.stopped = False
        self.proven_input_backend = None
        self.diagnostics_calls = 0
        self.active_input_codes = []

    def set_learn_mode(self, enabled):
        self.learn_mode = enabled

    def set_expected_learn_source(self, source):
        self.expected_source = source

    def set_proven_input_backend(self, proof):
        self.proven_input_backend = proof

    def register_handler(self, handler):
        self.handlers.append(handler)

    def unregister_handler(self, handler):
        if handler in self.handlers:
            self.handlers.remove(handler)

    def start_listening(self):
        self.started = True

    def stop_listening(self):
        self.stopped = True

    def diagnostics_snapshot(self):
        self.diagnostics_calls += 1
        return {
            "listener_active": self.started and not self.stopped,
            "learn_mode": self.learn_mode,
            "last_raw_code": None,
            "last_event_time": None,
            "capture_loop_error": None,
            "pygame_available": True,
            "joystick_count": 1,
            "last_state_change_seen": None,
            "poll_iterations": self.diagnostics_calls,
            "xinput_available": True,
            "xinput_connected_indexes": [0],
            "xinput_last_state_change_seen": None,
            "xinput_poll_iterations": self.diagnostics_calls,
            "winmm_available": True,
            "winmm_connected_indexes": [0],
            "winmm_last_state_change_seen": None,
            "winmm_poll_iterations": self.diagnostics_calls,
        }

    def current_active_input_codes(self):
        return list(self.active_input_codes)

    def emit_current_active_inputs(self):
        for code in self.current_active_input_codes():
            self.emit(_event(keycode=code))
        return self.current_active_input_codes()

    def emit(self, event):
        for handler in list(self.handlers):
            handler(event)


class FakeRawMonitorService:
    def __init__(self, candidate=None):
        self.started = False
        self.stopped = False
        self.candidate = candidate or {
            "backend": "winmm",
            "label": "Windows WinMM joystick",
            "backend_id": 0,
            "control_code": "WINMM_0_BTN_0",
            "control_type": "button",
            "device": {"index": 0, "name": "Brook UFB"},
            "raw_control": {
                "code": "WINMM_0_BTN_0",
                "type": "button",
                "backend_id": 0,
            },
            "confidence": "operator_observed_press",
        }

    def start(self, **kwargs):
        self.started = True
        return self.status()

    def status(self):
        if not self.started:
            return {"status": "not_started", "truth_table": [], "detected_backend": None}
        return {
            "status": "input_detected",
            "truth_table": [{
                "backend": self.candidate["backend"],
                "label": self.candidate["label"],
                "available": True,
                "connected_devices": [self.candidate["device"]],
                "active_controls": [self.candidate["raw_control"]],
                "changed": True,
            }],
            "detected_backend": self.candidate,
        }

    def stop(self):
        self.stopped = True
        return self.status()


def _event(source_matches=True, keycode="WINMM_0_BTN_0"):
    return InputEvent(
        timestamp=time.time(),
        keycode=keycode,
        pin=0,
        control_key="unmapped",
        player=0,
        control_type="unknown",
        input_mode="xinput",
        raw_input={
            "keycode": keycode,
            "input_mode": "xinput",
            "type": "button",
            "backend": "winmm",
            "button": 0,
            "joystick_index": 0,
            "winmm_device_index": 0,
            "device_id": 1,
        },
        device_identity={
            "input_mode": "xinput",
            "device_id": 1,
            "joystick_index": 0,
            "name": "Controller (XBOX 360 For Windows)",
            "interface": "winmm",
        },
        expected_source=EXPECTED_BROOK,
        source_matches_cabinet=source_matches,
        source_warning=None if source_matches else "Captured input came from another controller.",
    )


def _wait_for_status(service, root: Path, status: str):
    deadline = time.time() + 1.0
    while time.time() < deadline:
        payload = service.status(root)
        if payload.get("status") == status:
            return payload
        time.sleep(0.01)
    return service.status(root)


def test_input_proof_detects_and_persists_accepted_backend(tmp_path):
    proof_service = ControllerInputProofService()
    proof_service.minimum_timeout_seconds = 0.01
    input_service = FakeInputService()

    proof_service.start(
        drive_root=tmp_path,
        input_service=input_service,
        persona="controller-chuck",
        expected_source=EXPECTED_BROOK,
        timeout_ms=50,
    )
    input_service.emit(_event())

    detected = _wait_for_status(proof_service, tmp_path, "proof_detected")
    assert detected["proof"]["backend"] == "winmm"
    assert detected["proof"]["first_changed_control"] == "WINMM_0_BTN_0"

    accepted = proof_service.accept(tmp_path, session_id=detected["session_id"])
    assert accepted["accepted_proof"]["status"] == "accepted"
    assert load_accepted_input_proof(tmp_path)["backend"] == "winmm"
    assert accepted_proof_matches_expected(accepted["accepted_proof"], EXPECTED_BROOK)
    assert not (tmp_path / "config" / "mappings" / "controls.json").exists()


def test_input_proof_accepts_held_input_without_edge_transition(tmp_path):
    proof_service = ControllerInputProofService()
    proof_service.minimum_timeout_seconds = 0.01
    input_service = FakeInputService()
    input_service.active_input_codes = ["WINMM_0_BTN_0"]

    proof_service.start(
        drive_root=tmp_path,
        input_service=input_service,
        persona="controller-chuck",
        expected_source=EXPECTED_BROOK,
        timeout_ms=200,
    )

    detected = _wait_for_status(proof_service, tmp_path, "proof_detected")
    assert detected["status"] == "proof_detected"
    assert detected["held_input_candidates"] == ["WINMM_0_BTN_0"]
    assert detected["proof"]["first_changed_control"] == "WINMM_0_BTN_0"


def test_input_proof_accepts_raw_monitor_backend_evidence(tmp_path):
    proof_service = ControllerInputProofService()
    proof_service.minimum_timeout_seconds = 0.01
    input_service = FakeInputService()
    raw_monitor = FakeRawMonitorService()

    proof_service.start(
        drive_root=tmp_path,
        input_service=input_service,
        raw_monitor_service=raw_monitor,
        persona="controller-chuck",
        expected_source=EXPECTED_BROOK,
        timeout_ms=100,
    )

    detected = _wait_for_status(proof_service, tmp_path, "proof_detected")
    assert raw_monitor.started is True
    assert detected["proof"]["backend"] == "winmm"
    assert detected["proof"]["backend_id"] == 0
    assert detected["proof"]["first_changed_control"] == "WINMM_0_BTN_0"

    accepted = proof_service.accept(tmp_path, session_id=detected["session_id"])
    assert accepted["accepted_proof"]["backend"] == "winmm"
    assert not (tmp_path / "config" / "mappings" / "controls.json").exists()


def test_input_proof_rejects_wrong_source_and_times_out_loudly(tmp_path):
    proof_service = ControllerInputProofService()
    proof_service.minimum_timeout_seconds = 0.01
    input_service = FakeInputService()

    proof_service.start(
        drive_root=tmp_path,
        input_service=input_service,
        persona="controller-chuck",
        expected_source=EXPECTED_BROOK,
        timeout_ms=20,
    )
    input_service.emit(_event(source_matches=False))

    timed_out = _wait_for_status(proof_service, tmp_path, "not_readable")
    assert timed_out["status"] == "not_readable"
    assert "no readable input changed" in timed_out["message"].lower()
    assert timed_out["attempts"][0]["status"] == "rejected_source"
    assert input_service.stopped is True


def test_stale_accepted_proof_does_not_match_new_board(tmp_path):
    proof_service = ControllerInputProofService()
    proof_service.minimum_timeout_seconds = 0.01
    input_service = FakeInputService()

    proof_service.start(
        drive_root=tmp_path,
        input_service=input_service,
        persona="controller-chuck",
        expected_source=EXPECTED_BROOK,
        timeout_ms=50,
    )
    input_service.emit(_event())
    detected = _wait_for_status(proof_service, tmp_path, "proof_detected")
    proof_service.accept(tmp_path, session_id=detected["session_id"])

    stale_target = {
        "logical_name": "Another Encoder",
        "logical_vid": "0x1234",
        "logical_pid": "0xabcd",
        "board_type": "other",
    }
    assert not accepted_proof_matches_expected(load_accepted_input_proof(tmp_path), stale_target)


def test_learn_mode_rejects_input_from_unproven_backend(tmp_path):
    service = InputDetectionService("generic", tmp_path)
    service.set_learn_mode(True)
    service.set_expected_learn_source(EXPECTED_BROOK)
    service.set_proven_input_backend({
        "status": "accepted",
        "backend": "winmm",
        "backend_id": 0,
    })

    event = service.on_input_detected("XINPUT_0_A")

    assert event.source_matches_cabinet is False
    assert "accepted proof requires winmm" in event.source_warning
