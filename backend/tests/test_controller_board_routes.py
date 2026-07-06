import os
import sys

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.app import app  # type: ignore  # noqa: E402
import backend.routers.chuck_hardware as chuck_hardware_module  # type: ignore  # noqa: E402
from backend.services.board_sanity import (  # type: ignore  # noqa: E402
    Issue,
    ModeFlags,
    PinStability,
    SanityReport,
)
from backend.services.chuck.detection import BoardInfo  # type: ignore  # noqa: E402


def _build_board_info() -> BoardInfo:
    return BoardInfo(
        vid="0x1209",
        pid="0x2000",
        vid_pid="1209:2000",
        name="PactoTech 2000T",
        manufacturer="PactoTech",
        product_string="PactoTech 2000T",
        manufacturer_string="PactoTech",
    )


def _build_report(with_issue: bool = False) -> SanityReport:
    board = _build_board_info()
    flags = ModeFlags(turbo=False, analog=False, twinstick=False, xinput=False, player_count=2, source="test")
    pin = PinStability(status="stable", sample_window_ms=10, transitions=2, ghost_pulses=0)
    issues = []
    if with_issue:
        issues.append(Issue(type="dual_mode_conflict", severity="high", description="Analog and turbo enabled"))
    return SanityReport(
        board_detected=True,
        board_info=board,
        firmware_version="1.2.3",
        mode_flags=flags,
        issues_detected=issues,
        pin_stability=pin,
        ghost_pulses_detected=False,
        recommendations=["Disable conflicting modes"] if with_issue else ["Board looks healthy"],
    )


class FakeScanner:
    def __init__(self, report: SanityReport):
        self.report = report
        self.calls = 0

    def scan(self):
        self.calls += 1
        return self.report


class FakeInputDetectionService:
    def __init__(self):
        self.board_type = "brook_ufb"
        self._learn_mode = False
        self.expected_source = None
        self.proven_input_backend = None
        self.started = False
        self.stopped = False

    def diagnostics_snapshot(self):
        return {
            "listener_active": self.started and not self.stopped,
            "learn_mode": self._learn_mode,
        }

    def set_expected_learn_source(self, source):
        self.expected_source = source

    def set_proven_input_backend(self, proof):
        self.proven_input_backend = proof

    def set_learn_mode(self, enabled):
        self._learn_mode = bool(enabled)

    def start_listening(self):
        self.started = True
        self.stopped = False

    def stop_listening(self):
        self.stopped = True


def _headers():
    return {
        "x-device-id": "USB\\VID_1209&PID_2000",
        "x-scope": "state",
        "x-panel": "controller",
    }


def _degraded_scanner_caps():
    return {
        "platform": "Windows",
        "hid_import_ok": False,
        "hid_import_error": "hidapi DLL missing",
        "hid_enumeration_ok": False,
        "hid_enumeration_error": "hidapi DLL missing",
        "hid_device_count": None,
        "pyusb_import_ok": True,
        "pyusb_backend_ok": False,
        "pyusb_backend": None,
        "pyusb_backend_error": "No libusb backend found",
        "pygame_ok": True,
        "pygame_error": None,
        "windows_pnp_available": True,
        "windows_pnp_error": None,
        "windows_pnp_device_count": None,
        "inventory_available": True,
        "warnings": [
            {
                "code": "hid_import_unavailable",
                "summary": "Python HID import failed; using Windows PnP fallback where available.",
                "detail": "hidapi DLL missing",
            },
            {
                "code": "pyusb_backend_unavailable",
                "summary": "PyUSB has no usable libusb backend; Chuck will rely on HID/PnP evidence.",
                "detail": "No libusb backend found",
            },
        ],
    }


def test_board_sanity_route_success(monkeypatch, tmp_path):
    report = _build_report()
    scanner = FakeScanner(report)
    monkeypatch.setattr(chuck_hardware_module, "BoardSanityScanner", lambda *args, **kwargs: scanner)
    client = TestClient(app)
    app.state.drive_root = tmp_path

    resp = client.get("/api/local/controller/board/sanity", headers=_headers())

    assert resp.status_code == 200
    payload = resp.json()
    assert payload["success"] is True
    assert payload["report"]["board_detected"] is True
    assert "healthy" in payload["summary"].lower()
    assert scanner.calls == 1


def test_board_sanity_missing_headers(tmp_path):
    client = TestClient(app)
    app.state.drive_root = tmp_path

    resp = client.get("/api/local/controller/board/sanity", headers={"x-scope": "state", "x-panel": "controller"})

    assert resp.status_code == 400
    assert "x-device-id" in resp.json()["detail"]


def test_input_diagnostics_route_is_read_only(monkeypatch, tmp_path):
    client = TestClient(app)
    app.state.drive_root = tmp_path
    monkeypatch.setattr(chuck_hardware_module, "_input_detection_service", None)
    monkeypatch.setattr(chuck_hardware_module, "_latest_input_event", None)

    resp = client.get("/api/local/controller/input/diagnostics", headers=_headers())

    assert resp.status_code == 200
    payload = resp.json()
    assert payload["status"] == "ok"
    assert payload["listener_active"] is False
    assert payload["learn_mode"] is False
    assert "joystick_count" in payload
    assert "pygame_available" in payload


def test_input_detection_post_owner_lock_prevents_gui_listener_theft(monkeypatch, tmp_path):
    client = TestClient(app)
    app.state.drive_root = tmp_path
    service = FakeInputDetectionService()
    monkeypatch.setattr(chuck_hardware_module, "_input_listener_owner", None)
    monkeypatch.setattr(chuck_hardware_module, "_input_detection_service", service)
    monkeypatch.setattr(chuck_hardware_module, "get_input_detection_service", lambda *args, **kwargs: service)

    first = client.post(
        "/api/local/controller/input/start",
        headers=_headers(),
        json={"learn_mode": True, "owner": "chuck-teach-flow"},
    )
    assert first.status_code == 200
    assert first.json()["owner"] == "chuck-teach-flow"

    stolen = client.post(
        "/api/local/controller/input/start",
        headers=_headers(),
        json={"learn_mode": True, "owner": "diagnostics-flow"},
    )
    assert stolen.status_code == 409
    assert stolen.json()["detail"]["code"] == "input_listener_owned"
    assert stolen.json()["detail"]["owner"] == "chuck-teach-flow"

    wrong_stop = client.post(
        "/api/local/controller/input/stop",
        headers=_headers(),
        json={"owner": "diagnostics-flow"},
    )
    assert wrong_stop.status_code == 409
    assert service.stopped is False

    stopped = client.post(
        "/api/local/controller/input/stop",
        headers=_headers(),
        json={"owner": "chuck-teach-flow"},
    )
    assert stopped.status_code == 200
    assert stopped.json()["previous_owner"] == "chuck-teach-flow"
    assert service.stopped is True


def test_input_detection_stable_chuck_owner_reclaims_legacy_browser_owner(monkeypatch, tmp_path):
    client = TestClient(app)
    app.state.drive_root = tmp_path
    service = FakeInputDetectionService()
    service.started = True
    monkeypatch.setattr(chuck_hardware_module, "_input_listener_owner", "input-detection-old-browser")
    monkeypatch.setattr(chuck_hardware_module, "_input_detection_service", service)
    monkeypatch.setattr(chuck_hardware_module, "get_input_detection_service", lambda *args, **kwargs: service)

    resp = client.post(
        "/api/local/controller/input/start",
        headers=_headers(),
        json={
            "learn_mode": True,
            "owner": "controller-chuck-input-listener",
            "takeover_stale": True,
        },
    )

    assert resp.status_code == 200
    payload = resp.json()
    assert payload["owner"] == "controller-chuck-input-listener"
    assert payload["reclaimed_owner"] == "input-detection-old-browser"
    assert service.started is True
    assert service.stopped is False


def test_controller_health_reports_scanner_degraded(monkeypatch, tmp_path):
    client = TestClient(app)
    app.state.drive_root = tmp_path
    monkeypatch.setattr(
        chuck_hardware_module,
        "get_scanner_capabilities",
        lambda include_counts=False: _degraded_scanner_caps(),
    )
    monkeypatch.setattr(
        "backend.services.usb_detector.detect_usb_devices",
        lambda include_unknown=False, use_cache=False: [],
    )

    resp = client.get("/api/local/controller/health", headers=_headers())

    assert resp.status_code == 200
    payload = resp.json()
    assert payload["overall_status"] == "degraded"
    assert payload["hid_import_ok"] is False
    assert payload["pyusb_backend_ok"] is False
    assert any(item["code"] == "hid_import_unavailable" for item in payload["scanner_warnings"])


def test_controller_devices_surfaces_scanner_warnings_when_empty(monkeypatch, tmp_path):
    client = TestClient(app)
    app.state.drive_root = tmp_path
    app.state.manifest = {"sanctioned_paths": ["config", "state", "logs"]}
    monkeypatch.setattr(
        chuck_hardware_module,
        "get_scanner_capabilities",
        lambda include_counts=False: _degraded_scanner_caps(),
    )
    monkeypatch.setattr(chuck_hardware_module, "scan_devices", lambda: [])
    monkeypatch.setattr(chuck_hardware_module, "detect_arcade_boards", lambda: [])
    monkeypatch.setattr(chuck_hardware_module.device_registry, "list_classifications", lambda *args, **kwargs: [])
    monkeypatch.setattr(chuck_hardware_module.chuck_declarations, "read_chuck_encoder_declarations", lambda drive_root: {
        "status": "ok",
        "declarations": [],
    })

    resp = client.get("/api/local/controller/devices", headers=_headers())

    assert resp.status_code == 200
    payload = resp.json()
    assert payload["status"] == "empty"
    assert payload["scanner_capabilities"]["hid_import_ok"] is False
    assert any(item["code"] == "pyusb_backend_unavailable" for item in payload["scanner_warnings"])


def test_user_override_board_is_not_reported_as_live_connected(monkeypatch):
    monkeypatch.setattr(chuck_hardware_module, "_probe_live_detection_failure", lambda: None)
    saved_mapping = {
        "status": "saved",
        "name": "PacDrive 2000T",
        "vid": "0x045E",
        "pid": "0x028E",
    }
    board_status = {
        "source": "none",
        "detected": False,
        "configured_board": {
            "name": "PacDrive 2000T",
            "vid": "0x045E",
            "pid": "0x028E",
            "detected": False,
        },
    }

    connected = chuck_hardware_module._build_connected_board(board_status, saved_mapping)

    assert connected["status"] == "not_detected"
    assert connected["name"] == "PacDrive 2000T"
    assert connected["source"] == "user_override"
    assert "No live USB confirmation" in connected["summary"]


def test_board_diagnostics_stream(monkeypatch, tmp_path):
    report = _build_report(with_issue=True)
    scanners = []

    def factory(*args, **kwargs):
        scanner = FakeScanner(report)
        scanners.append(scanner)
        return scanner

    monkeypatch.setattr(chuck_hardware_module, "BoardSanityScanner", factory)
    client = TestClient(app)
    app.state.drive_root = tmp_path

    resp = client.get("/api/local/controller/board/sanity", headers=_headers())

    assert resp.status_code == 200
    payload = resp.json()
    assert payload["success"] is True
    assert "mode_flags" in payload["report"]
    assert "turbo" in payload["report"]["mode_flags"]
    assert payload["report"]["issues_detected"][0]["type"] == "dual_mode_conflict"
    assert scanners
    assert scanners[0].calls >= 1
