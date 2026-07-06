import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.routers import gunner, lightguns
from backend.services import gunner_readiness_service as readiness_module
from backend.services.gunner_config import gunner_config


def _client(tmp_path: Path) -> TestClient:
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {
        "sanctioned_paths": [
            ".aa/state/gunner",
            ".aa/state/lightguns",
            ".aa/logs",
            ".aa/backups/lightguns",
            "configs/lightguns",
            "profiles",
        ]
    }
    app.state.backup_on_write = True
    app.include_router(gunner.router, prefix="/api/local")
    app.include_router(lightguns.router, prefix="/api/local/lightguns")
    return TestClient(app)


def _headers(scope="state", mode="voice"):
    return {
        "x-scope": scope,
        "x-turn-mode": mode,
        "x-device-id": "cabinet-1",
        "x-panel": "gunner",
    }


def _points():
    return [{"x": x, "y": y} for y in (0.1, 0.5, 0.9) for x in (0.1, 0.5, 0.9)]


def _calib_points():
    return [{**point, "confidence": 1.0} for point in _points()]


def test_gunner_write_routes_reject_voice_origin(tmp_path):
    client = _client(tmp_path)
    cases = [
        ("post", "/api/local/gunner/profile/save", {"user_id": "dad", "game": "default", "points": _points()}),
        ("post", "/api/local/gunner/profile/apply", {"profile": "default", "dry_run": False}),
        ("post", "/api/local/gunner/calibrate", {"device_id": "retro-p1", "user_id": "dad", "points": _calib_points()}),
        ("post", "/api/local/gunner/tendencies/apply", {"profile_id": "dad", "handedness": "right"}),
        ("post", "/api/local/lightguns/calibrate/apply", {"device_id": "retro-p1", "points": _points()}),
        ("post", "/api/local/lightguns/profile/apply", {"profile_name": "default", "device_id": "retro-p1"}),
        ("post", "/api/local/lightguns/profile/restore", {"backup_path": "bad.json"}),
        ("post", "/api/local/lightguns/test/apply", {"device_id": "retro-p1", "scenario": "targets"}),
    ]

    for method, path, payload in cases:
        response = getattr(client, method)(path, headers=_headers(), json=payload)
        assert response.status_code == 403, path
        assert "Voice mode cannot" in response.text


def test_gunner_profile_apply_requires_scope_and_reports_no_hardware_sync(tmp_path):
    client = _client(tmp_path)

    missing_scope = client.post(
        "/api/local/gunner/profile/apply",
        headers={"x-turn-mode": "chat", "x-device-id": "cabinet-1"},
        json={"profile": "default"},
    )
    assert missing_scope.status_code == 400

    allowed = client.post(
        "/api/local/gunner/profile/apply",
        headers=_headers(scope="config", mode="chat"),
        json={"profile": "default"},
    )
    assert allowed.status_code == 200
    assert allowed.json()["hardware_synced"] is False


def test_gunner_readiness_and_diagnose_routes_are_read_only_voice_safe(tmp_path, monkeypatch):
    store = tmp_path / ".aa" / "state" / "gunner" / "calibration_profiles"
    store.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(gunner_config, "local_storage_path", store)
    monkeypatch.setattr(gunner_config, "legacy_storage_path", tmp_path / ".aa" / "state" / "gun_profiles")
    (store / "dad_default.json").write_text(json.dumps({
        "user_id": "dad",
        "game": "default",
        "points": _points(),
        "updated_at": datetime.utcnow().isoformat(),
    }), encoding="utf-8")
    active_actor = tmp_path / ".aa" / "state" / "profile" / "active_actor.json"
    active_actor.parent.mkdir(parents=True, exist_ok=True)
    active_actor.write_text(json.dumps({
        "profile_id": "dad",
        "display_name": "Dad",
        "seat": "P1",
        "source": "vicky_profile",
        "expires_at": (datetime.utcnow() + timedelta(hours=4)).isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
    }), encoding="utf-8")
    monkeypatch.setattr(readiness_module, "scan_gunner_devices", lambda: {
        "devices": [{
            "id": "retro-p1",
            "name": "Retro Shooter Receiver",
            "vendor": "Retro Shooter",
            "device_family": "retro_shooter",
            "player": "P1",
            "features": {"ir": True},
            "retro_shooter_match": True,
            "recommended": True,
            "connected": True,
        }],
        "count": 1,
        "mock_mode": False,
        "detector_status": {"authority": "registry", "registry_usb_available": True},
        "last_scan": {"timestamp": datetime.utcnow().isoformat() + "Z", "duration_ms": 1.0, "error": None},
    })
    monkeypatch.setattr(readiness_module, "get_recent_gunner_errors", lambda: [])

    client = _client(tmp_path)
    readiness = client.get("/api/local/gunner/readiness", headers=_headers(scope="local", mode="voice"))
    assert readiness.status_code == 200
    assert readiness.json()["status"] == "ready"

    diagnosis = client.post(
        "/api/local/gunner/diagnose",
        headers=_headers(scope="local", mode="voice"),
        json={"context": {}},
    )
    assert diagnosis.status_code == 200
    assert diagnosis.json()["issue"] is None
    assert diagnosis.json()["owner_panel"] == "Gunner"
