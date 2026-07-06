from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import chuck, chuck_hardware


def make_app(tmp_path):
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {"sanctioned_paths": ["config", ".aa/state"]}
    app.include_router(chuck.router, prefix="/api/local/chuck")
    app.include_router(chuck_hardware.router, prefix="/api/local/controller")
    return app


def test_chuck_readiness_route_returns_appliance_payload(tmp_path, monkeypatch):
    monkeypatch.setattr(chuck, "build_chuck_readiness", lambda drive_root, latest_input_event=None: {
        "status": "ready",
        "summary": "Chuck controls are ready.",
        "blockers": [],
        "warnings": [],
        "evidence": {"control_proof": {"verdict": "Controls Ready"}},
        "next_action": "No action needed.",
        "owner_panel": "Chuck",
        "timestamp": "2026-06-04T12:00:00Z",
    })
    client = TestClient(make_app(tmp_path))

    response = client.get("/api/local/chuck/readiness", headers={"x-scope": "state"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["owner_panel"] == "Chuck"
    assert payload["evidence"]["control_proof"]["verdict"] == "Controls Ready"


def test_chuck_diagnose_route_returns_one_issue(tmp_path, monkeypatch):
    readiness = {
        "status": "needs_setup",
        "summary": "No board detected.",
        "blockers": [],
        "warnings": [{
            "code": "board_not_detected",
            "summary": "No live encoder board or Chuck declaration is available.",
            "evidence": {"detected": False},
            "next_action": "Check USB, then run Test controls.",
        }],
        "evidence": {},
        "next_action": "Check USB, then run Test controls.",
        "owner_panel": "Chuck",
        "timestamp": "2026-06-04T12:00:00Z",
    }
    monkeypatch.setattr(chuck, "build_chuck_readiness", lambda drive_root, latest_input_event=None: readiness)
    client = TestClient(make_app(tmp_path))

    response = client.post("/api/local/chuck/diagnose", headers={"x-scope": "state"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["issue"]["code"] == "board_not_detected"
    assert payload["next_action"] == "Check USB, then run Test controls."


def test_chuck_config_write_routes_reject_voice_origin(tmp_path):
    client = TestClient(make_app(tmp_path))
    headers = {"x-scope": "config", "x-turn-mode": "voice"}

    cases = [
        ("post", "/api/local/chuck/controller-config-apply/mame", {"patch": {"P1_BUTTON1": "KEYCODE_A"}}),
        ("post", "/api/local/chuck/controller-config-restore/mame", None),
        ("post", "/api/local/chuck/configure-all/apply", {}),
        ("post", "/api/local/chuck/overrides/apply", {"remaps": [{"target": "p1.button1", "source": "p1.button2"}]}),
        ("delete", "/api/local/chuck/overrides/test-override", None),
    ]

    for method, path, body in cases:
        response = client.request(method.upper(), path, headers=headers, json=body)
        assert response.status_code == 403, path
        assert "Voice mode cannot" in response.text


def test_chuck_hardware_write_routes_reject_voice_origin(tmp_path):
    client = TestClient(make_app(tmp_path))
    config_headers = {"x-scope": "config", "x-turn-mode": "voice", "x-panel": "controller"}
    state_headers = {"x-scope": "state", "x-turn-mode": "voice", "x-panel": "controller"}

    cases = [
        ("post", "/api/local/controller/board/repair", config_headers, {"actions": ["scan"], "dry_run": False}),
        ("post", "/api/local/controller/ipac/mode-switch", config_headers, {"target_mode": "keyboard", "config_file_path": "ipac.ipc"}),
        ("post", "/api/local/controller/board/firmware/apply", config_headers, {"firmware_file": "firmware.bin", "confirm": True}),
        ("post", "/api/local/controller/board/mapping/apply", config_headers, {"mapping": {"p1.button1": "KEYCODE_A"}, "dry_run": False}),
        ("post", "/api/local/controller/encoder-declarations", state_headers, {"action": "cabinet_encoder", "device": {"device_id": "dev-1"}}),
        ("post", "/api/local/controller/api/local/hardware/apply-config", config_headers, {"target_path": "config/test.cfg", "content": "x", "dry_run": False}),
    ]

    for method, path, headers, body in cases:
        response = client.request(method.upper(), path, headers=headers, json=body)
        assert response.status_code == 403, path
        assert "Voice mode cannot" in response.text
