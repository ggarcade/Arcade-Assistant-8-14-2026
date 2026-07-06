import time

from backend.services.chuck.raw_input_monitor import RawInputMonitorService


def _wait_for_status(service, status):
    deadline = time.time() + 1.0
    while time.time() < deadline:
        payload = service.status()
        if payload.get("status") == status:
            return payload
        time.sleep(0.01)
    return service.status()


def test_raw_monitor_detects_backend_movement_without_mapping_writes(tmp_path):
    state = {"active": []}

    def sampler():
        return [
            {
                "backend": "winmm",
                "label": "Windows WinMM joystick",
                "available": True,
                "connected_devices": [{"index": 0, "name": "Brook UFB"}],
                "current_state": {"buttons_bitmask": 1 if state["active"] else 0},
                "active_controls": list(state["active"]),
                "errors": [],
            },
            {
                "backend": "xinput",
                "label": "Windows XInput",
                "available": True,
                "connected_devices": [{"index": 0, "name": "XInput slot 0"}],
                "current_state": {"button_bitmask": 0},
                "active_controls": [],
                "errors": [],
            },
        ]

    service = RawInputMonitorService(sampler=sampler, poll_interval_seconds=0.005)
    service.minimum_timeout_seconds = 0.01
    service.start(timeout_ms=50)

    state["active"] = [{
        "code": "WINMM_0_BTN_0",
        "type": "button",
        "backend_id": 0,
        "device": {"index": 0, "name": "Brook UFB"},
    }]

    detected = _wait_for_status(service, "input_detected")
    assert detected["detected_backend"]["backend"] == "winmm"
    assert detected["detected_backend"]["control_code"] == "WINMM_0_BTN_0"
    assert not (tmp_path / "config" / "mappings" / "controls.json").exists()


def test_raw_monitor_accepts_sustained_active_control_seen_at_baseline():
    def sampler():
        return [{
            "backend": "pygame",
            "label": "pygame joystick",
            "available": True,
            "connected_devices": [{"index": 0, "name": "Controller (XBOX 360 For Windows)"}],
            "current_state": {"axis": -1.0},
            "active_controls": [{
                "code": "AXIS_0-_JS0",
                "type": "axis",
                "backend_id": 0,
                "value": -1.0,
                "device": {"index": 0, "name": "Controller (XBOX 360 For Windows)"},
            }],
            "errors": [],
        }]

    service = RawInputMonitorService(sampler=sampler, poll_interval_seconds=0.005)
    service.minimum_timeout_seconds = 0.35
    service.start(timeout_ms=400)

    detected = _wait_for_status(service, "input_detected")
    assert detected["status"] == "input_detected"
    assert detected["detected_backend"]["backend"] == "pygame"
    assert detected["detected_backend"]["control_code"] == "AXIS_0-_JS0"
    assert detected["detected_backend"]["detection_reason"] == "sustained_active_control"


def test_raw_monitor_ignores_idle_winmm_non_stick_axes():
    def sampler():
        return [{
            "backend": "winmm",
            "label": "Windows WinMM joystick",
            "available": True,
            "connected_devices": [{"index": 0, "name": "Microsoft PC-joystick driver"}],
            "current_state": {"axes": {"v": 0}},
            "active_controls": [{
                "code": "WINMM_0_V_NEGATIVE",
                "type": "axis",
                "backend_id": 0,
                "axis": "v",
                "device": {"index": 0, "name": "Microsoft PC-joystick driver"},
            }],
            "errors": [],
        }]

    service = RawInputMonitorService(sampler=sampler, poll_interval_seconds=0.005)
    service.minimum_timeout_seconds = 0.05
    service.start(timeout_ms=50)

    status = _wait_for_status(service, "not_readable")
    assert status["status"] == "not_readable"
    assert status["detected_backend"] is None


def test_raw_monitor_times_out_loudly_when_no_backend_moves():
    def sampler():
        return [{
            "backend": "pygame",
            "label": "pygame joystick",
            "available": True,
            "connected_devices": [{"index": 0, "name": "Brook UFB"}],
            "current_state": {"buttons": []},
            "active_controls": [],
            "errors": [],
        }]

    service = RawInputMonitorService(sampler=sampler, poll_interval_seconds=0.005)
    service.minimum_timeout_seconds = 0.01
    service.start(timeout_ms=10)

    status = _wait_for_status(service, "not_readable")
    assert status["status"] == "not_readable"
    assert "no backend saw movement" in status["message"].lower()
    assert status["truth_table"][0]["backend"] == "pygame"
