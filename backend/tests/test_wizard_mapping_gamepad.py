import json
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import wizard_mapping
from backend.services.console_wizard_manager import ConsoleWizardManager
from backend.services.mame_config_generator import generate_mame_config


XBOX_PROFILE = {
    "profile_id": "xbox_360",
    "name": "Xbox 360 Controller",
    "retroarch_defaults": {
        "input_device": "Xbox 360 Controller",
        "input_player1_up_btn": "h0up",
        "input_player1_down_btn": "h0down",
        "input_player1_left_btn": "h0left",
        "input_player1_right_btn": "h0right",
        "input_player1_b_btn": "0",
        "input_player1_a_btn": "1",
        "input_player1_y_btn": "2",
        "input_player1_x_btn": "3",
        "input_player1_l_btn": "4",
        "input_player1_r_btn": "5",
        "input_player1_select_btn": "6",
        "input_player1_start_btn": "7",
    },
    "axes": {
        "left_stick_x": {"index": 0, "deadzone": 0.15},
        "left_stick_y": {"index": 1, "deadzone": 0.15},
        "right_stick_x": {"index": 2, "deadzone": 0.15},
        "right_stick_y": {"index": 3, "deadzone": 0.15},
    },
}


def _config_headers() -> dict:
    return {
        "x-scope": "config",
        "x-panel": "controller",
        "x-device-id": "pytest-chuck",
    }


class _FakeInputDetectionService:
    def __init__(self) -> None:
        self.learn_mode = True
        self.expected_source = None
        self._raw_handlers = {"dummy"}
        self.stopped = False

    def set_learn_mode(self, enabled: bool) -> None:
        self.learn_mode = enabled

    def set_expected_learn_source(self, source) -> None:
        self.expected_source = source

    def stop_listening(self) -> None:
        self.stopped = True


def _wizard_client(drive_root, monkeypatch) -> TestClient:
    app = FastAPI()
    app.state.drive_root = drive_root
    app.state.manifest = {
        "sanctioned_paths": ["config", "Emulators", ".aa", "state", "backups", "logs"]
    }
    app.state.backup_on_write = False
    app.state.writes_allowed = True
    app.include_router(wizard_mapping.router, prefix="/api/local/controller")

    monkeypatch.setattr(
        wizard_mapping,
        "get_input_detection_service",
        lambda _request: _FakeInputDetectionService(),
    )
    return TestClient(app)


def _write_json(path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def test_build_gamepad_controls_from_preferences_adds_aliases_and_axes():
    preferences = {
        "mappings": {
            "up": 12,
            "down": 13,
            "left": 14,
            "right": 15,
            "a": 0,
            "b": 1,
            "x": 2,
            "y": 3,
            "l": 4,
            "r": 5,
            "select": 6,
            "start": 7,
            "l3": 8,
            "r3": 9,
        }
    }

    controls = wizard_mapping._build_gamepad_controls_from_preferences(preferences, XBOX_PROFILE)

    assert controls["p1.button1"]["pin"] == "0"
    assert controls["p1.button6"]["pin"] == "5"
    assert controls["p1.coin"]["pin"] == "6"
    assert controls["p1.start"]["pin"] == "7"
    assert controls["p1.lstick_left"]["pin"] == "-0"
    assert controls["p1.lstick_down"]["pin"] == "+1"
    assert controls["p1.rstick_right"]["pin"] == "+2"
    assert controls["p1.cstick_up"]["pin"] == "-3"


def test_console_wizard_manager_uses_analog_mapping(tmp_path):
    manager = ConsoleWizardManager(tmp_path, {"sanctioned_paths": ["config", "configs", "state", "backups", "logs"]})
    controls = {
        "p1.lstick_up": {"pin": "-0"},
        "p1.lstick_down": {"pin": "+0"},
        "p1.rstick_left": {"pin": "-2"},
    }
    profile = {
        "button_mapping": {},
        "special_controls": {},
        "analog_mapping": {
            "lstick_up": "LUp",
            "lstick_down": "LDown",
            "rstick_left": "RLeft",
        },
        "supported_players": 1,
    }

    mapping = manager._build_mapping_from_profile("pcsx2", controls, profile)

    assert mapping["Pad1/LUp"] == "-0"
    assert mapping["Pad1/LDown"] == "+0"
    assert mapping["Pad1/RLeft"] == "-2"


def test_sync_gamepad_preferences_to_cascade_state_updates_baseline(tmp_path, monkeypatch):
    prefs_path = tmp_path / ".aa" / "state" / "controller" / "gamepad_preferences.json"
    prefs_path.parent.mkdir(parents=True, exist_ok=True)
    prefs_path.write_text(
        json.dumps(
            {
                "profile_id": "xbox_360",
                "mappings": {
                    "up": 12,
                    "down": 13,
                    "left": 14,
                    "right": 15,
                    "a": 0,
                    "b": 1,
                    "select": 6,
                    "start": 7,
                },
                "deadzone": 0.2,
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(wizard_mapping, "get_profile_details", lambda profile_id: XBOX_PROFILE)

    class FakeManager:
        def __init__(self, drive_root, manifest):
            self.discovery = SimpleNamespace(
                discover_emulators=lambda console_only=True: [
                    SimpleNamespace(type="retroarch"),
                    SimpleNamespace(type="dolphin"),
                ]
            )

        def _build_mapping_for_emulator(self, emulator, controls):
            assert emulator == "dolphin"
            assert controls["p1.button1"]["pin"] == "0"
            assert controls["p1.lstick_left"]["pin"] == "-0"
            return {
                "GCPad1/Buttons/A": controls["p1.button1"]["pin"],
                "GCPad1/Main Stick/Left": controls["p1.lstick_left"]["pin"],
            }

    monkeypatch.setattr(wizard_mapping, "ConsoleWizardManager", FakeManager)

    result = wizard_mapping._sync_gamepad_preferences_to_cascade_state(tmp_path, {})

    assert result is not None
    assert result["profile_id"] == "xbox_360"
    assert result["emulators_synced"] == 2

    baseline = json.loads((tmp_path / "state" / "controller" / "baseline.json").read_text(encoding="utf-8"))
    assert baseline["emulators"]["retroarch"]["mapping"]["input_player1_up_btn"] == "h0up"
    assert baseline["emulators"]["retroarch"]["mapping"]["input_player1_l_x_deadzone"] == "0.2"
    assert baseline["emulators"]["dolphin"]["mapping"]["GCPad1/Buttons/A"] == "0"
    assert baseline["emulators"]["dolphin"]["mapping"]["GCPad1/Main Stick/Left"] == "-0"


def test_learn_wizard_save_promotes_capture_to_controls_mame_and_baseline(tmp_path, monkeypatch):
    controls_path = tmp_path / "config" / "mappings" / "controls.json"
    _write_json(
        controls_path,
        {
            "version": 2,
            "board": {"vid": "0xD209", "pid": "0x1601", "name": "PactoTech 2000T"},
            "mappings": {
                "p1.button1": {
                    "pin": 4,
                    "type": "button",
                    "label": "P1 Button 1",
                    "keycode": "BTN_0_JS0",
                    "key_name": "btn_0_js0",
                }
            },
        },
    )
    (tmp_path / "Emulators" / "MAME" / "cfg").mkdir(parents=True, exist_ok=True)
    (tmp_path / "Emulators" / "MAME Gamepad" / "cfg").mkdir(parents=True, exist_ok=True)
    wizard_mapping._learn_wizard_state = {
        "captures": {
            "p1.button1": {"keycode": "BTN_4_JS0", "key_name": "btn_4_js0"}
        }
    }
    monkeypatch.setattr(wizard_mapping, "_write_teknoparrot_configs", lambda *_args, **_kwargs: [])

    client = _wizard_client(tmp_path, monkeypatch)
    response = client.post("/api/local/controller/learn-wizard/save", headers=_config_headers())

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "saved"
    assert body["target_file"] == "config/mappings/controls.json"
    assert body["mame_config"]["status"] == "success"
    assert body["cascade_prompt"] is True
    assert body["baseline"]["encoder"]["mapping"]["p1.button1"]["keycode"] == "BTN_4_JS0"

    controls = json.loads(controls_path.read_text(encoding="utf-8"))
    assert controls["mappings"]["p1.button1"]["pin"] == 4
    assert controls["mappings"]["p1.button1"]["keycode"] == "BTN_4_JS0"
    assert controls["encoder_mode"] == "xinput"

    mame_cfg = (tmp_path / "Emulators" / "MAME" / "cfg" / "default.cfg").read_text(encoding="utf-8")
    gamepad_cfg = (
        tmp_path / "Emulators" / "MAME Gamepad" / "cfg" / "default.cfg"
    ).read_text(encoding="utf-8")
    assert "JOYCODE_1_BUTTON5" in mame_cfg
    assert gamepad_cfg == mame_cfg
    assert wizard_mapping._learn_wizard_state == {}


def test_mame_generator_uses_hat_for_dpad_and_select_for_coin():
    mame_cfg = generate_mame_config(
        {
            "encoder_mode": "xinput",
            "mappings": {
                "p1.up": {"pin": 10, "type": "joystick", "keycode": "DPAD_UP_JS0"},
                "p1.down": {"pin": 11, "type": "joystick", "keycode": "DPAD_DOWN_JS0"},
                "p1.left": {"pin": 12, "type": "joystick", "keycode": "DPAD_LEFT_JS0"},
                "p1.right": {"pin": 13, "type": "joystick", "keycode": "DPAD_RIGHT_JS0"},
                "p1.coin": {"pin": 6, "type": "button", "keycode": "BTN_6_JS0"},
                "p1.start": {"pin": 7, "type": "button", "keycode": "BTN_7_JS0"},
            },
        }
    )

    assert "JOYCODE_1_HAT1UP" in mame_cfg
    assert "JOYCODE_1_HAT1DOWN" in mame_cfg
    assert "JOYCODE_1_HAT1LEFT" in mame_cfg
    assert "JOYCODE_1_HAT1RIGHT" in mame_cfg
    assert "JOYCODE_1_SELECT" in mame_cfg
    assert "JOYCODE_1_START" in mame_cfg
    assert 'tag="START1" type="START1"' in mame_cfg
    assert 'tag="COIN1" type="COIN1"' in mame_cfg
    assert "JOYCODE_1_YAXIS_UP_SWITCH" not in mame_cfg
    assert "JOYCODE_1_BUTTON7" not in mame_cfg


def test_mame_generator_defaults_xinput_directions_to_hat_tokens():
    mame_cfg = generate_mame_config(
        {
            "encoder_mode": "xinput",
            "mappings": {
                "p1.up": {"pin": 10, "type": "joystick"},
                "p1.down": {"pin": 11, "type": "joystick"},
                "p1.left": {"pin": 12, "type": "joystick"},
                "p1.right": {"pin": 13, "type": "joystick"},
                "p1.coin": {"pin": 6, "type": "button"},
                "p1.start": {"pin": 7, "type": "button"},
            },
        }
    )

    assert "JOYCODE_1_HAT1UP" in mame_cfg
    assert "JOYCODE_1_HAT1DOWN" in mame_cfg
    assert "JOYCODE_1_HAT1LEFT" in mame_cfg
    assert "JOYCODE_1_HAT1RIGHT" in mame_cfg
    assert "JOYCODE_1_YAXIS_UP_SWITCH" not in mame_cfg
    assert "JOYCODE_1_XAXIS_LEFT_SWITCH" not in mame_cfg
    assert 'tag="START1" type="START1"' in mame_cfg
    assert 'tag="COIN1" type="COIN1"' in mame_cfg


def test_visual_wizard_apply_preserves_pins_and_regenerates_mame(tmp_path, monkeypatch):
    controls_path = tmp_path / "config" / "mappings" / "controls.json"
    _write_json(
        controls_path,
        {
            "version": 2,
            "board": {"vid": "0xD209", "pid": "0x1601", "name": "PactoTech 2000T"},
            "mappings": {
                "p1.up": {"pin": 20, "type": "joystick", "label": "Player 1 Up"},
                "p1.down": {"pin": 21, "type": "joystick", "label": "Player 1 Down"},
                "p1.coin": {"pin": 6, "type": "button", "label": "Player 1 Coin"},
                "p1.start": {"pin": 7, "type": "button", "label": "Player 1 Start"},
            },
        },
    )
    (tmp_path / "Emulators" / "MAME" / "cfg").mkdir(parents=True, exist_ok=True)
    (tmp_path / "Emulators" / "MAME Gamepad" / "cfg").mkdir(parents=True, exist_ok=True)

    session_id = "session-pacman"
    wizard_mapping._wizard_states = {
        session_id: {
            "session_id": session_id,
            "captures": {
                "p1.up": {"pin": 0, "type": "joystick", "keycode": "DPAD_UP_JS0", "input_mode": "xinput"},
                "p1.down": {"pin": 0, "type": "joystick", "keycode": "DPAD_DOWN_JS0", "input_mode": "xinput"},
                "p1.coin": {"pin": 0, "type": "button", "keycode": "BTN_6_JS0", "input_mode": "xinput"},
                "p1.start": {"pin": 0, "type": "button", "keycode": "BTN_7_JS0", "input_mode": "xinput"},
            },
            "capture_order": ["p1.up", "p1.down", "p1.coin", "p1.start"],
            "sequence": ["p1.up", "p1.down", "p1.coin", "p1.start"],
            "detected_board_info": {"name": "PactoTech 2000T", "modes": {"xinput": True}},
            "detected_mode": "xinput",
        }
    }
    monkeypatch.setattr(
        wizard_mapping,
        "_detect_live_wizard_board",
        lambda: ({"name": "PactoTech 2000T", "modes": {"xinput": True}}, None),
    )

    client = _wizard_client(tmp_path, monkeypatch)
    response = client.post(
        "/api/local/controller/wizard/apply",
        headers=_config_headers(),
        json={"session_id": session_id},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "committed"
    assert body["controls_mapped"] == 4
    assert body["mame_config"]["status"] == "success"

    controls = json.loads(controls_path.read_text(encoding="utf-8"))
    assert controls["encoder_mode"] == "xinput"
    assert controls["mappings"]["p1.up"]["pin"] == 20
    assert controls["mappings"]["p1.down"]["pin"] == 21
    assert controls["mappings"]["p1.coin"]["pin"] == 6
    assert controls["mappings"]["p1.start"]["pin"] == 7
    assert controls["mappings"]["p1.up"]["keycode"] == "DPAD_UP_JS0"

    mame_cfg = (tmp_path / "Emulators" / "MAME" / "cfg" / "default.cfg").read_text(encoding="utf-8")
    gamepad_cfg = (
        tmp_path / "Emulators" / "MAME Gamepad" / "cfg" / "default.cfg"
    ).read_text(encoding="utf-8")
    assert "JOYCODE_1_HAT1UP" in mame_cfg
    assert "JOYCODE_1_HAT1DOWN" in mame_cfg
    assert "JOYCODE_1_SELECT" in mame_cfg
    assert "JOYCODE_1_START" in mame_cfg
    assert gamepad_cfg == mame_cfg
    assert session_id not in wizard_mapping._wizard_states
