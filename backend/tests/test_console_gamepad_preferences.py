import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import console


def _client(drive_root):
    app = FastAPI()
    app.state.drive_root = drive_root
    app.state.manifest = {"sanctioned_paths": ["config", "configs", "state", "backups", "logs"]}
    app.state.backup_on_write = False
    app.include_router(console.router, prefix="/api/local/console")
    return TestClient(app)


def _prefs_path(drive_root):
    return drive_root / ".aa" / "state" / "controller" / "gamepad_preferences.json"


def _tendency_path(drive_root, user_id="dad"):
    return drive_root / "Arcade Assistant" / "profiles" / user_id / "tendencies.json"


def test_v1_preferences_load_as_v2_without_dropping_mapping_state(tmp_path):
    path = _prefs_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    v1_preferences = {
        "version": 1,
        "saved_at": "2026-05-16T13:40:17.214398",
        "profile_id": "8bitdo_ultimate",
        "gamepad_name": "Xbox 360 Controller (XInput STANDARD GAMEPAD)",
        "mappings": {"a": 1, "b": 0, "up": 12},
        "deadzone": 0.15,
        "calibration": {"lx_range": [-1, 1]},
        "future_safe_field": {"kept": True},
    }
    path.write_text(json.dumps(v1_preferences), encoding="utf-8")

    response = _client(tmp_path).get("/api/local/console/gamepad/preferences")

    assert response.status_code == 200
    preferences = response.json()["preferences"]
    assert preferences["version"] == 2
    assert preferences["profile_id"] == "8bitdo_ultimate"
    assert preferences["gamepad_name"] == "Xbox 360 Controller (XInput STANDARD GAMEPAD)"
    assert preferences["mappings"] == v1_preferences["mappings"]
    assert preferences["deadzone"] == v1_preferences["deadzone"]
    assert preferences["calibration"] == v1_preferences["calibration"]
    assert preferences["future_safe_field"] == {"kept": True}
    assert preferences["gamepad_identity"]["transport_name"] == v1_preferences["gamepad_name"]
    assert preferences["gamepad_identity"]["transport_source"] == "saved_preference"
    assert preferences["gamepad_identity"]["profile_source"] == "restored_from_preferences"
    assert preferences["gamepad_identity"]["profile_id"] == "8bitdo_ultimate"
    assert preferences["usb_identity"] is None


def test_v2_save_preserves_identity_fields_and_apex_alias(tmp_path):
    payload = {
        "version": 2,
        "profile_id": "8bitdo_ultimate",
        "physical_alias": "apex",
        "gamepad_name": "Xbox 360 Controller (XInput STANDARD GAMEPAD)",
        "gamepad_identity": {
            "transport_name": "Xbox 360 Controller (XInput STANDARD GAMEPAD)",
            "transport_source": "browser_gamepad_api",
            "profile_id": "8bitdo_ultimate",
            "profile_name": "8BitDo Ultimate",
            "profile_source": "user_selected",
            "physical_alias": "apex",
            "confidence": "medium",
            "notes": "XInput may report compatible controllers as Xbox controllers even when using an 8BitDo/APEX-style profile.",
        },
        "usb_identity": None,
        "mappings": {"a": 1, "b": 0, "up": 12},
        "deadzone": 0.2,
        "calibration": {"lx_range": [-1, 1], "ly_range": [-1, 1]},
    }

    response = _client(tmp_path).post("/api/local/console/gamepad/preferences", json=payload)

    assert response.status_code == 200
    assert response.json()["status"] == "saved"
    saved = json.loads(_prefs_path(tmp_path).read_text(encoding="utf-8"))
    assert saved["version"] == 2
    assert saved["profile_id"] == "8bitdo_ultimate"
    assert saved["physical_alias"] == "apex"
    assert saved["gamepad_identity"] == payload["gamepad_identity"]
    assert saved["usb_identity"] is None
    assert saved["mappings"] == payload["mappings"]
    assert saved["deadzone"] == payload["deadzone"]
    assert saved["calibration"] == payload["calibration"]
    tendency = json.loads(_tendency_path(tmp_path, "guest").read_text(encoding="utf-8"))
    panel = tendency["panels"]["console_wizard"]
    assert panel["gamepad_preferences"]["profile_id"] == "8bitdo_ultimate"
    assert panel["gamepad_preferences"]["physical_alias"] == "apex"


def test_user_profile_save_writes_tendency_and_global_fallback(tmp_path):
    payload = {
        "version": 2,
        "user_profile_id": "Dad",
        "profile_id": "8bitdo_ultimate",
        "gamepad_name": "Xbox 360 Controller (XInput STANDARD GAMEPAD)",
        "mappings": {"a": 1, "b": 0, "up": 12},
        "deadzone": 0.15,
    }

    response = _client(tmp_path).post("/api/local/console/gamepad/preferences", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "user_tendency"
    assert body["user_profile_id"] == "dad"
    assert _prefs_path(tmp_path).exists()
    tendency = json.loads(_tendency_path(tmp_path, "dad").read_text(encoding="utf-8"))
    panel = tendency["panels"]["console_wizard"]
    assert panel["gamepad_preferences"]["profile_id"] == "8bitdo_ultimate"
    assert panel["gamepad_preferences"]["mappings"] == payload["mappings"]


def test_user_profile_preferences_win_over_global_fallback(tmp_path):
    _prefs_path(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    _prefs_path(tmp_path).write_text(json.dumps({
        "version": 2,
        "profile_id": "xbox_360",
        "gamepad_name": "Global Xbox",
        "mappings": {"a": 0},
    }), encoding="utf-8")
    tendency = {
        "panels": {
            "console_wizard": {
                "gamepad_preferences": {
                    "version": 2,
                    "profile_id": "8bitdo_ultimate",
                    "gamepad_name": "Dad 8BitDo",
                    "mappings": {"a": 1},
                }
            }
        }
    }
    path = _tendency_path(tmp_path, "dad")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(tendency), encoding="utf-8")

    response = _client(tmp_path).get("/api/local/console/gamepad/preferences?user_profile_id=dad")

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "user_tendency"
    assert body["user_profile_id"] == "dad"
    assert body["warning"] is None
    assert body["preferences"]["profile_id"] == "8bitdo_ultimate"
    assert body["preferences"]["gamepad_name"] == "Dad 8BitDo"


def test_missing_user_preferences_fall_back_to_global_without_seeding_tendency(tmp_path):
    _prefs_path(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    _prefs_path(tmp_path).write_text(json.dumps({
        "version": 2,
        "profile_id": "xbox_360",
        "gamepad_name": "Global Xbox",
        "mappings": {"a": 0},
    }), encoding="utf-8")

    response = _client(tmp_path).get("/api/local/console/gamepad/preferences?user_profile_id=dad")

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "global_fallback"
    assert body["preferences"]["profile_id"] == "xbox_360"
    assert "profile DAD" in body["warning"]
    assert "machine fallback mapping" in body["warning"]
    assert "profile-specific" in body["warning"]
    assert not _tendency_path(tmp_path, "dad").exists()


def test_corrupt_user_tendency_falls_back_to_global(tmp_path):
    path = _tendency_path(tmp_path, "dad")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not-json", encoding="utf-8")
    _prefs_path(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    _prefs_path(tmp_path).write_text(json.dumps({
        "version": 2,
        "profile_id": "xbox_360",
        "gamepad_name": "Global Xbox",
        "mappings": {"a": 0},
    }), encoding="utf-8")

    response = _client(tmp_path).get("/api/local/console/gamepad/preferences?user_profile_id=dad")

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "global_fallback"
    assert "unreadable" in body["warning"]


def test_gamepad_preference_save_does_not_touch_chuck_or_trigger_writes(tmp_path, monkeypatch):
    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("gamepad preference save must not trigger downstream writes")

    monkeypatch.setattr(console, "enqueue_cascade_job", fail_if_called)
    monkeypatch.setattr(console, "run_cascade_job", fail_if_called)
    monkeypatch.setattr(console, "_console_wizard_manager", fail_if_called)

    response = _client(tmp_path).post(
        "/api/local/console/gamepad/preferences",
        json={
            "profile_id": "8bitdo_ultimate",
            "physical_alias": "apex",
            "gamepad_name": "Xbox 360 Controller (XInput STANDARD GAMEPAD)",
            "mappings": {"a": 1},
            "deadzone": 0.15,
            "calibration": None,
        },
    )

    assert response.status_code == 200
    assert not (tmp_path / "config" / "mappings" / "controls.json").exists()
    assert not (tmp_path / "configs" / "console_wizard").exists()
