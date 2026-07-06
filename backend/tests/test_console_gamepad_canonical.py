import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import console
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS


UNKNOWN_USB_IDENTITY = {
    "vid": None,
    "pid": None,
    "vid_pid": None,
    "manufacturer": None,
    "product": None,
    "source": "unknown",
    "is_present": False,
}


def _client(drive_root):
    app = FastAPI()
    app.state.drive_root = drive_root
    app.state.manifest = {"sanctioned_paths": ["config", "configs", "state", "backups", "logs"]}
    app.state.backup_on_write = False
    app.include_router(console.router, prefix="/api/local/console")
    return TestClient(app)


def _prefs_path(drive_root):
    return drive_root / ".aa" / "state" / "controller" / "gamepad_preferences.json"


def _write_preferences(drive_root, preferences):
    path = _prefs_path(drive_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(preferences, indent=2), encoding="utf-8")
    return path


def _xbox_preferences():
    return {
        "version": 2,
        "profile_id": "xbox_360",
        "gamepad_name": "Xbox 360 Controller (XInput STANDARD GAMEPAD)",
        "usb_identity": {
            "vid": "045e",
            "pid": "028e",
            "vid_pid": "045e:028e",
            "manufacturer": "Microsoft",
            "product": "Xbox 360 Wired Controller",
            "source": "usb_detector",
        },
        "mappings": {
            "a": 0,
            "b": 1,
            "x": 2,
            "y": 3,
            "lb": 4,
            "rb": 5,
            "back": 6,
            "start": 7,
            "ls": 8,
            "rs": 9,
            "guide": 10,
            "up": 12,
            "down": 13,
            "left": 14,
            "right": 15,
        },
        "deadzone": 0.15,
        "calibration": {
            "left_stick_x": [-1, 1],
            "left_stick_y": [-1, 1],
            "right_stick_x": [-1, 1],
            "right_stick_y": [-1, 1],
        },
    }


def _apex_preferences():
    return {
        "version": 2,
        "profile_id": "8bitdo_ultimate",
        "physical_alias": "apex",
        "gamepad_name": "Xbox 360 Controller (XInput STANDARD GAMEPAD)",
        "usb_identity": None,
        "mappings": {
            "a": 1,
            "b": 0,
            "x": 2,
            "y": 3,
            "l": 4,
            "r": 5,
            "zl": 6,
            "zr": 7,
            "select": 8,
            "start": 9,
            "l3": 10,
            "r3": 11,
            "home": 12,
            "up": "h0up",
            "down": "h0down",
            "left": "h0left",
            "right": "h0right",
        },
        "deadzone": 0.15,
        "calibration": {
            "left_stick_x": [-1, 1],
            "left_stick_y": [-1, 1],
            "right_stick_x": [-1, 1],
            "right_stick_y": [-1, 1],
        },
    }


def test_canonical_endpoint_returns_mapping_from_saved_preferences(tmp_path):
    _write_preferences(tmp_path, _xbox_preferences())

    response = _client(tmp_path).get("/api/local/console/gamepad/canonical")

    assert response.status_code == 200
    body = response.json()
    canonical = body["canonical"]
    assert body["status"] == "ok"
    assert body["available"] is True
    assert canonical["schema_version"] == "1.0.0"
    assert canonical["mapping_kind"] == "wizard_gamepad"
    assert canonical["selected_profile"]["profile_id"] == "xbox_360"
    assert canonical["usb_identity"]["vid_pid"] == "045e:028e"
    assert canonical["usb_identity"]["is_present"] is True
    assert canonical["players"][0]["digital_controls"]["south"]["button_index"] == 0


def test_canonical_endpoint_does_not_mutate_gamepad_preferences_file(tmp_path):
    path = _write_preferences(tmp_path, _xbox_preferences())
    before = path.read_text(encoding="utf-8")

    response = _client(tmp_path).get("/api/local/console/gamepad/canonical")

    assert response.status_code == 200
    assert path.read_text(encoding="utf-8") == before


def test_canonical_endpoint_missing_preferences_returns_safe_empty_envelope(tmp_path):
    path = _prefs_path(tmp_path)

    response = _client(tmp_path).get("/api/local/console/gamepad/canonical")

    assert response.status_code == 200
    body = response.json()
    canonical = body["canonical"]
    assert body["status"] == "none"
    assert body["available"] is False
    assert path.exists() is False
    assert canonical["selected_profile"]["profile_id"] is None
    assert canonical["usb_identity"] == UNKNOWN_USB_IDENTITY
    assert canonical["players"][0]["mapping_status"] == "missing_mappings"
    assert canonical["live_write_authority"] == "none"
    assert canonical["authoritative_for"] == []


def test_canonical_endpoint_missing_profile_returns_explicit_incomplete_mapping(tmp_path):
    preferences = _xbox_preferences()
    preferences["profile_id"] = "missing_profile"
    _write_preferences(tmp_path, preferences)

    response = _client(tmp_path).get("/api/local/console/gamepad/canonical")

    assert response.status_code == 200
    body = response.json()
    canonical = body["canonical"]
    assert body["status"] == "profile_missing"
    assert body["available"] is True
    assert body["profile_id"] == "missing_profile"
    assert "missing_profile" in body["warning"]
    assert canonical["selected_profile"]["profile_id"] == "missing_profile"
    assert canonical["selected_profile"]["profile_name"] == "missing_profile"
    assert canonical["players"][0]["mapping_status"] == "missing_mappings"


def test_canonical_endpoint_apex_alias_remains_manual(tmp_path):
    _write_preferences(tmp_path, _apex_preferences())

    response = _client(tmp_path).get("/api/local/console/gamepad/canonical")

    assert response.status_code == 200
    canonical = response.json()["canonical"]
    assert canonical["selected_profile"]["profile_id"] == "8bitdo_ultimate"
    assert canonical["transport_identity"]["transport_name"] == (
        "Xbox 360 Controller (XInput STANDARD GAMEPAD)"
    )
    assert canonical["physical_alias"] == {
        "id": "apex",
        "label": "APEX compatible",
        "is_hardware_detected": False,
        "note": "Manual compatibility label; not VID/PID hardware detection.",
    }


def test_canonical_endpoint_unknown_usb_identity_is_stable(tmp_path):
    _write_preferences(tmp_path, _apex_preferences())

    response = _client(tmp_path).get("/api/local/console/gamepad/canonical")

    assert response.status_code == 200
    assert response.json()["canonical"]["usb_identity"] == UNKNOWN_USB_IDENTITY


def test_canonical_endpoint_safety_envelope_denies_live_writes_generate_configs_and_chuck(tmp_path):
    _write_preferences(tmp_path, _xbox_preferences())

    response = _client(tmp_path).get("/api/local/console/gamepad/canonical")

    assert response.status_code == 200
    canonical = response.json()["canonical"]
    assert canonical["live_write_authority"] == "none"
    assert canonical["authoritative_for"] == []
    assert canonical["safety"]["live_write_authority"] == "none"
    assert canonical["safety"]["current_consumers"] == []
    assert "generate_configs" in canonical["safety"]["do_not_feed_into"]
    assert "chuck_controls_json" in canonical["safety"]["do_not_feed_into"]
    assert canonical["safety"]["no_live_emulator_write_authority"] is True
    assert canonical["safety"]["no_chuck_write_authority"] is True


def test_canonical_endpoint_does_not_call_generate_configs_chuck_or_hardware_detection(
    tmp_path,
    monkeypatch,
):
    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("canonical gamepad endpoint must remain read-only")

    monkeypatch.setattr(console, "enqueue_cascade_job", fail_if_called)
    monkeypatch.setattr(console, "run_cascade_job", fail_if_called)
    monkeypatch.setattr(console, "_console_wizard_manager", fail_if_called)
    monkeypatch.setattr(console, "detect_controllers", fail_if_called)
    monkeypatch.setattr(console, "get_controller_by_profile_id", fail_if_called)
    _write_preferences(tmp_path, _xbox_preferences())

    response = _client(tmp_path).get("/api/local/console/gamepad/canonical")

    assert response.status_code == 200
    assert not (tmp_path / "config" / "mappings" / "controls.json").exists()
    assert not (tmp_path / "configs" / "console_wizard").exists()


def test_canonical_endpoint_does_not_change_live_write_domains(tmp_path):
    _write_preferences(tmp_path, _xbox_preferences())

    response = _client(tmp_path).get("/api/local/console/gamepad/canonical")

    assert response.status_code == 200
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary;
    # Xenia/Vita3K are parked from default Wizard apply.)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "duckstation", "pcsx2", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }


def test_retroarch_preview_endpoint_returns_preview_from_current_canonical_mapping(tmp_path):
    _write_preferences(tmp_path, _xbox_preferences())

    response = _client(tmp_path).get("/api/local/console/gamepad/canonical/retroarch-preview")

    assert response.status_code == 200
    body = response.json()
    preview = body["preview"]
    assert body["status"] == "ok"
    assert body["available"] is True
    assert preview["preview_kind"] == "retroarch_cfg_preview"
    assert preview["selected_profile"]["profile_id"] == "xbox_360"
    assert preview["retroarch_key_values"]["input_player1_b_btn"] == "0"
    assert preview["retroarch_key_values"]["input_player1_a_btn"] == "1"
    assert preview["retroarch_key_values"]["input_player1_l2_axis"] == "+4"
    assert preview["retroarch_key_values"]["input_player1_r2_axis"] == "+5"
    assert preview["live_write_authority"] == "none"
    assert preview["safety"]["can_write_live_emulator_config"] is False
    assert preview["safety"]["can_call_generate_configs"] is False
    assert body["provenance"] == {
        "canonical_source": "derived_from_saved_wizard_gamepad_preferences",
        "translator": "canonical_to_retroarch_preview_v1",
        "access_mode": "read_only",
        "live_write_authority": "none",
    }


def test_retroarch_preview_endpoint_does_not_create_gamepad_preferences_when_missing(tmp_path):
    path = _prefs_path(tmp_path)

    response = _client(tmp_path).get("/api/local/console/gamepad/canonical/retroarch-preview")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "none"
    assert body["available"] is False
    assert path.exists() is False
    assert body["preview"]["retroarch_key_values"] == {}
    assert body["preview"]["live_write_authority"] == "none"


def test_retroarch_preview_endpoint_does_not_create_chuck_controls_json(tmp_path):
    _write_preferences(tmp_path, _xbox_preferences())

    response = _client(tmp_path).get("/api/local/console/gamepad/canonical/retroarch-preview")

    assert response.status_code == 200
    assert not (tmp_path / "config" / "mappings" / "controls.json").exists()
    assert not (tmp_path / "configs" / "console_wizard").exists()


def test_retroarch_preview_endpoint_does_not_call_generate_configs_or_adapters(
    tmp_path,
    monkeypatch,
):
    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("RetroArch preview endpoint must stay read-only")

    monkeypatch.setattr(console, "enqueue_cascade_job", fail_if_called)
    monkeypatch.setattr(console, "run_cascade_job", fail_if_called)
    monkeypatch.setattr(console, "_console_wizard_manager", fail_if_called)
    monkeypatch.setattr(console, "generate_retroarch_config", fail_if_called)
    monkeypatch.setattr(console, "validate_retroarch_config", fail_if_called)
    monkeypatch.setattr(console, "get_retroarch_config_summary", fail_if_called)
    _write_preferences(tmp_path, _xbox_preferences())

    response = _client(tmp_path).get("/api/local/console/gamepad/canonical/retroarch-preview")

    assert response.status_code == 200


def test_retroarch_preview_endpoint_does_not_expand_live_write_domains(tmp_path):
    _write_preferences(tmp_path, _xbox_preferences())

    response = _client(tmp_path).get("/api/local/console/gamepad/canonical/retroarch-preview")

    assert response.status_code == 200
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary;
    # Xenia/Vita3K are parked from default Wizard apply.)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "duckstation", "pcsx2", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }


def test_retroarch_preview_endpoint_is_get_only(tmp_path):
    client = _client(tmp_path)
    path = "/api/local/console/gamepad/canonical/retroarch-preview"

    assert client.get(path).status_code == 200
    assert client.post(path).status_code == 405
    assert client.put(path).status_code == 405
    assert client.patch(path).status_code == 405
    assert client.delete(path).status_code == 405
