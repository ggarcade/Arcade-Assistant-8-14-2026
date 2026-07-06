import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.services import gunner_readiness_service as readiness_module
from backend.services.gunner_config import gunner_config
from backend.services.gunner_readiness_service import GunnerReadinessService


def _scan(devices, *, mock_mode=False, error=None, usb=True):
    return {
        "devices": devices,
        "count": len(devices),
        "mock_mode": mock_mode,
        "detector_status": {
            "authority": "registry",
            "mode": "mock" if mock_mode else "usb",
            "registry_usb_available": usb,
        },
        "last_scan": {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "duration_ms": 1.2,
            "error": error,
        },
        "retro_shooter_detected": any(d.get("retro_shooter_match") for d in devices),
        "recommended_hardware": "Retro Shooter",
        "retro_shooter_match_count": sum(1 for d in devices if d.get("retro_shooter_match")),
    }


def _retro_player(player="P1"):
    return {
        "id": f"retro-{player.lower()}",
        "name": "Retro Shooter Receiver",
        "vendor": "Retro Shooter",
        "device_family": "retro_shooter",
        "player": player,
        "connected": True,
        "features": {"ir": True, "recoil": True},
        "retro_shooter_match": True,
        "recommended": True,
        "mock": False,
    }


def _write_active_actor(root: Path):
    actor_path = root / ".aa" / "state" / "profile" / "active_actor.json"
    actor_path.parent.mkdir(parents=True, exist_ok=True)
    actor_path.write_text(json.dumps({
        "schema_version": 1,
        "profile_id": "dad",
        "display_name": "Dad",
        "initials": "DAD",
        "seat": "P1",
        "source": "vicky_profile",
        "consent": True,
        "consent_scopes": ["profile"],
        "expires_at": (datetime.utcnow() + timedelta(hours=4)).isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
    }), encoding="utf-8")


def _write_profile(path: Path, *, days_old=0):
    path.mkdir(parents=True, exist_ok=True)
    updated_at = datetime.utcnow() - timedelta(days=days_old)
    (path / "dad_default.json").write_text(json.dumps({
        "user_id": "dad",
        "game": "default",
        "points": [{"x": 0.5, "y": 0.5} for _ in range(9)],
        "updated_at": updated_at.isoformat(),
    }), encoding="utf-8")


def _configure_store(monkeypatch, tmp_path):
    canonical = tmp_path / ".aa" / "state" / "gunner" / "calibration_profiles"
    legacy = tmp_path / ".aa" / "state" / "gun_profiles"
    monkeypatch.setattr(gunner_config, "local_storage_path", canonical)
    monkeypatch.setattr(gunner_config, "legacy_storage_path", legacy)
    return canonical


def test_gunner_readiness_ready_when_retro_shooter_and_fresh_profile_exist(tmp_path, monkeypatch):
    store = _configure_store(monkeypatch, tmp_path)
    _write_profile(store)
    _write_active_actor(tmp_path)
    monkeypatch.setattr(readiness_module, "scan_gunner_devices", lambda: _scan([_retro_player("P1")]))
    monkeypatch.setattr(readiness_module, "get_recent_gunner_errors", lambda: [])

    readiness = GunnerReadinessService().build(tmp_path)

    assert readiness["status"] == "ready"
    assert readiness["owner_panel"] == "Gunner"
    assert readiness["blockers"] == []
    assert readiness["warnings"] == []


def test_gunner_readiness_blocks_when_no_retro_shooter_is_detected(tmp_path, monkeypatch):
    store = _configure_store(monkeypatch, tmp_path)
    _write_profile(store)
    _write_active_actor(tmp_path)
    monkeypatch.setattr(readiness_module, "scan_gunner_devices", lambda: _scan([]))
    monkeypatch.setattr(readiness_module, "get_recent_gunner_errors", lambda: [])

    readiness = GunnerReadinessService().build(tmp_path)

    assert readiness["status"] == "blocked"
    assert "No Retro Shooter light gun is detected." in readiness["blockers"]
    assert readiness["next_action"] == "Connect the Retro Shooter gun or receiver, then press Scan Hardware."


def test_gunner_readiness_degrades_on_mock_mode(tmp_path, monkeypatch):
    store = _configure_store(monkeypatch, tmp_path)
    _write_profile(store)
    _write_active_actor(tmp_path)
    mock_device = {**_retro_player("P1"), "mock": True, "type": "mock"}
    monkeypatch.setattr(readiness_module, "scan_gunner_devices", lambda: _scan([mock_device], mock_mode=True))
    monkeypatch.setattr(readiness_module, "get_recent_gunner_errors", lambda: [])

    readiness = GunnerReadinessService().build(tmp_path)

    assert readiness["status"] == "degraded"
    assert any("mock light-gun data" in warning for warning in readiness["warnings"])


def test_gunner_diagnose_returns_one_highest_impact_issue(tmp_path, monkeypatch):
    _configure_store(monkeypatch, tmp_path)
    monkeypatch.setattr(readiness_module, "scan_gunner_devices", lambda: _scan([], usb=False))
    monkeypatch.setattr(readiness_module, "get_recent_gunner_errors", lambda: [])

    diagnosis = GunnerReadinessService().diagnose(tmp_path)

    assert diagnosis["status"] == "blocked"
    assert diagnosis["issue"]["id"] == "gunner.detector"
    assert diagnosis["owner_panel"] == "Gunner"
    assert diagnosis["next_action"] == "Check HID/USB support and reconnect the Retro Shooter receiver, then scan again."
