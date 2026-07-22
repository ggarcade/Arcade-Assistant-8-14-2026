import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import controller


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _controller_client(drive_root, *, backup_on_write=False):
    app = FastAPI()
    app.state.drive_root = drive_root
    app.state.manifest = {"sanctioned_paths": ["config", "Emulators", ".aa"]}
    app.state.backup_on_write = backup_on_write
    app.state.writes_allowed = True
    app.include_router(controller.router, prefix="/api/local/controller")
    return TestClient(app)


def _reset_headers():
    return {
        "x-scope": "config",
        "x-panel": "controller-chuck",
        "x-turn-mode": "chat",
        "x-device-id": "test",
    }


def _preview_and_reset(client):
    preview = client.post(
        "/api/local/controller/mapping/reset/preview",
        headers={**_reset_headers(), "x-scope": "state"},
    )
    if preview.status_code != 200:
        return preview
    return client.post(
        "/api/local/controller/mapping/reset",
        headers={
            **_reset_headers(),
            "x-preview-id": preview.json()["preview_id"],
            "x-confirmation": "FACTORY RESET",
        },
    )


def test_factory_reset_replaces_poisoned_identity_with_brook_seed():
    factory = {
        "board": {
            "vid": "0x045E",
            "pid": "0x028E",
            "name": "PacDrive 2000T",
            "detected": False,
            "modes": {"interlock": True},
        },
        "mappings": {"p1.up": {"pin": 10}},
    }
    current = {
        "board": {
            "vid": "0xD209",
            "pid": "0x1601",
            "name": "PacDrive 2000T",
            "detected": False,
        }
    }

    reset_data, source, warning = controller._merge_factory_reset_board_identity(
        factory,
        current,
    )

    assert source == "brook_ufb_factory_identity_seed"
    assert warning
    assert reset_data["board"]["vid"] == "0x0C12"
    assert reset_data["board"]["pid"] == "0x0EF8"
    assert reset_data["board"]["name"] == "Brook Universal Fighting Board"
    assert reset_data["board"]["modes"] == {"interlock": True}
    assert reset_data["mappings"] == factory["mappings"]


def test_factory_reset_preserves_valid_current_identity_over_factory_mapping_seed():
    factory = {
        "board": {
            "vid": "0x045E",
            "pid": "0x028E",
            "name": "PacDrive 2000T",
            "detected": False,
            "modes": {"interlock": True},
        },
        "mappings": {"p1.coin": {"pin": 1}},
    }
    current = {
        "board": {
            "vid": "0x0C12",
            "pid": "0x0EF8",
            "name": "Brook Universal Fighting Board",
            "detected": False,
        }
    }

    reset_data, source, warning = controller._merge_factory_reset_board_identity(
        factory,
        current,
    )

    assert source == "current_controls_json"
    assert warning is None
    assert reset_data["board"]["name"] == "Brook Universal Fighting Board"
    assert reset_data["board"]["modes"] == {"interlock": True}
    assert reset_data["mappings"] == factory["mappings"]


def test_factory_reset_keeps_clean_factory_identity_when_no_current_identity():
    factory = {
        "board": {
            "vid": "0x1209",
            "pid": "0x2000",
            "name": "PactoTech 2000T",
            "detected": False,
        },
        "mappings": {},
    }

    reset_data, source, warning = controller._merge_factory_reset_board_identity(
        factory,
        None,
    )

    assert source == "factory-default.json"
    assert warning is None
    assert reset_data["board"] == factory["board"]


def test_mapping_reset_endpoint_does_not_restore_poisoned_factory_identity(tmp_path, monkeypatch):
    factory = {
        "version": "1.0",
        "board": {
            "vid": "0x045E",
            "pid": "0x028E",
            "name": "PacDrive 2000T",
            "detected": False,
            "modes": {"interlock": True},
        },
        "mappings": {
            "p1.up": {"pin": 10, "type": "joystick", "keycode": "DPAD_UP_JS0"},
            "p1.down": {"pin": 11, "type": "joystick", "keycode": "DPAD_DOWN_JS0"},
            "p1.left": {"pin": 12, "type": "joystick", "keycode": "DPAD_LEFT_JS0"},
            "p1.right": {"pin": 13, "type": "joystick", "keycode": "DPAD_RIGHT_JS0"},
            "p1.coin": {"pin": 1, "type": "button", "keycode": "BTN_6_JS0"},
            "p1.start": {"pin": 2, "type": "button", "keycode": "BTN_7_JS0"},
        },
    }
    controls = {
        "version": "1.0",
        "board": {
            "vid": "0xD209",
            "pid": "0x1601",
            "name": "PacDrive 2000T",
            "detected": False,
        },
        "mappings": {},
    }
    _write_json(tmp_path / "config" / "mappings" / "factory-default.json", factory)
    _write_json(tmp_path / "config" / "mappings" / "controls.json", controls)
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))

    response = _preview_and_reset(_controller_client(tmp_path))

    assert response.status_code == 200
    payload = response.json()
    assert payload["board_identity_source"] == "brook_ufb_factory_identity_seed"
    assert payload["board_identity_warning"]
    assert payload["mapping"]["board"]["name"] == "Brook Universal Fighting Board"

    saved = json.loads(
        (tmp_path / "config" / "mappings" / "controls.json").read_text(
            encoding="utf-8"
        )
    )
    assert saved["board"]["vid"] == "0x0C12"
    assert saved["board"]["pid"] == "0x0EF8"
    assert saved["board"]["name"] == "Brook Universal Fighting Board"


def test_mapping_reset_fails_loud_when_drive_root_env_missing(tmp_path, monkeypatch):
    factory = {
        "version": "1.0",
        "board": {"name": "Brook Universal Fighting Board"},
        "mappings": {"p1.coin": {"type": "button", "keycode": "BTN_6_JS0"}},
    }
    controls = {
        "version": "1.0",
        "board": {"name": "Existing Board"},
        "mappings": {"p1.coin": {"type": "button", "keycode": "OLD"}},
    }
    _write_json(tmp_path / "config" / "mappings" / "factory-default.json", factory)
    _write_json(tmp_path / "config" / "mappings" / "controls.json", controls)
    monkeypatch.delenv("AA_DRIVE_ROOT", raising=False)

    response = _preview_and_reset(_controller_client(tmp_path))

    assert response.status_code == 500
    assert "AA_DRIVE_ROOT" in response.json()["detail"]
    saved = json.loads((tmp_path / "config" / "mappings" / "controls.json").read_text(encoding="utf-8"))
    assert saved == controls


def test_mapping_reset_does_not_cascade_into_mame_regeneration(tmp_path, monkeypatch):
    factory = {
        "version": "1.0",
        "board": {"name": "Brook Universal Fighting Board"},
        "mappings": {"p1.coin": {"type": "button", "keycode": "BTN_6_JS0"}},
    }
    controls = {
        "version": "1.0",
        "board": {"name": "Existing Board"},
        "mappings": {"p1.coin": {"type": "button", "keycode": "OLD"}},
    }
    _write_json(tmp_path / "config" / "mappings" / "factory-default.json", factory)
    _write_json(tmp_path / "config" / "mappings" / "controls.json", controls)
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))

    def fail_regen(_drive_root, _mapping_data):
        return {"success": False, "error": "simulated MAME failure"}

    monkeypatch.setattr(controller, "_regenerate_mame_default_config", fail_regen)

    response = _preview_and_reset(_controller_client(tmp_path, backup_on_write=True))

    assert response.status_code == 200
    assert "Emulator configs were not changed" in response.json()["message"]
    saved = json.loads((tmp_path / "config" / "mappings" / "controls.json").read_text(encoding="utf-8"))
    assert saved["mappings"] == factory["mappings"]
    assert list((tmp_path / ".aa" / "backups").glob("**/*controls.json"))


def test_regenerate_mame_default_config_syncs_mame_gamepad_when_installed(tmp_path):
    (tmp_path / "Emulators" / "MAME" / "cfg").mkdir(parents=True, exist_ok=True)
    (tmp_path / "Emulators" / "MAME Gamepad" / "cfg").mkdir(parents=True, exist_ok=True)
    (tmp_path / "Emulators" / "MAME" / "cfg" / "default.cfg").write_text(
        '<mameconfig version="10"><system name="default" /></mameconfig>\n',
        encoding="utf-8",
    )
    (tmp_path / "Emulators" / "MAME Gamepad" / "cfg" / "default.cfg").write_text(
        '<mameconfig version="10"><system name="default" /></mameconfig>\n',
        encoding="utf-8",
    )

    mapping_data = {
        "encoder_mode": "xinput",
        "mappings": {
            "p1.up": {"pin": 10, "type": "joystick", "keycode": "DPAD_UP_JS0"},
            "p1.down": {"pin": 11, "type": "joystick", "keycode": "DPAD_DOWN_JS0"},
            "p1.left": {"pin": 12, "type": "joystick", "keycode": "DPAD_LEFT_JS0"},
            "p1.right": {"pin": 13, "type": "joystick", "keycode": "DPAD_RIGHT_JS0"},
            "p1.coin": {"pin": 6, "type": "button", "keycode": "BTN_6_JS0"},
            "p1.start": {"pin": 7, "type": "button", "keycode": "BTN_7_JS0"},
            "p1.button1": {"pin": 4, "type": "button", "keycode": "BTN_4_JS0"},
        },
    }

    result = controller._regenerate_mame_default_config(tmp_path, mapping_data)

    assert result["success"] is True
    assert result["targets_written"] == 2
    assert result["paths_relative"] == [
        "Emulators\\MAME\\cfg\\default.cfg",
        "Emulators\\MAME Gamepad\\cfg\\default.cfg",
    ]

    mame_cfg = (tmp_path / "Emulators" / "MAME" / "cfg" / "default.cfg").read_text(
        encoding="utf-8"
    )
    gamepad_cfg = (
        tmp_path / "Emulators" / "MAME Gamepad" / "cfg" / "default.cfg"
    ).read_text(encoding="utf-8")
    assert "JOYCODE_1_HAT1UP" in mame_cfg
    assert "JOYCODE_1_BUTTON5" in mame_cfg
    assert gamepad_cfg == mame_cfg


def test_mame_config_apply_route_syncs_mame_gamepad_when_installed(tmp_path):
    _write_json(
        tmp_path / "config" / "mappings" / "controls.json",
        {
            "version": "1.0",
            "board": {"name": "Brook Universal Fighting Board"},
            "encoder_mode": "xinput",
            "mappings": {
                "p1.up": {"pin": 10, "type": "joystick", "keycode": "DPAD_UP_JS0"},
                "p1.down": {"pin": 11, "type": "joystick", "keycode": "DPAD_DOWN_JS0"},
                "p1.left": {"pin": 12, "type": "joystick", "keycode": "DPAD_LEFT_JS0"},
                "p1.right": {"pin": 13, "type": "joystick", "keycode": "DPAD_RIGHT_JS0"},
                "p1.coin": {"pin": 6, "type": "button", "keycode": "BTN_6_JS0"},
                "p1.start": {"pin": 7, "type": "button", "keycode": "BTN_7_JS0"},
                "p1.button1": {"pin": 4, "type": "button", "keycode": "BTN_4_JS0"},
            },
        },
    )
    (tmp_path / "Emulators" / "MAME" / "cfg").mkdir(parents=True, exist_ok=True)
    (tmp_path / "Emulators" / "MAME Gamepad" / "cfg").mkdir(parents=True, exist_ok=True)
    (tmp_path / "Emulators" / "MAME" / "cfg" / "default.cfg").write_text(
        '<mameconfig version="10"><system name="default" /></mameconfig>\n',
        encoding="utf-8",
    )
    (tmp_path / "Emulators" / "MAME Gamepad" / "cfg" / "default.cfg").write_text(
        '<mameconfig version="10"><system name="default" /></mameconfig>\n',
        encoding="utf-8",
    )

    response = _controller_client(tmp_path).post(
        "/api/local/controller/mame-config/apply",
        headers=_reset_headers(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["targets_written"] == 2
    assert body["target_files"] == [
        "Emulators\\MAME\\cfg\\default.cfg",
        "Emulators\\MAME Gamepad\\cfg\\default.cfg",
    ]

    mame_cfg = (tmp_path / "Emulators" / "MAME" / "cfg" / "default.cfg").read_text(
        encoding="utf-8"
    )
    gamepad_cfg = (
        tmp_path / "Emulators" / "MAME Gamepad" / "cfg" / "default.cfg"
    ).read_text(encoding="utf-8")
    assert "JOYCODE_1_HAT1UP" in mame_cfg
    assert gamepad_cfg == mame_cfg
