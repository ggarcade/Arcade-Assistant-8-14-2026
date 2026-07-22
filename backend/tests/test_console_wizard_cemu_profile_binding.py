import json
from pathlib import Path

from backend.constants.sanctioned_paths import DEFAULT_SANCTIONED_PATHS
from backend.services.console_wizard_manager import ConsoleWizardManager


def _manager(root: Path) -> ConsoleWizardManager:
    return ConsoleWizardManager(
        root,
        {
            "sanctioned_paths": list(
                dict.fromkeys(
                    [
                        "config/mappings",
                        "configs/console_wizard",
                        "state",
                        "state/console_wizard",
                        "backups",
                        "logs",
                        *DEFAULT_SANCTIONED_PATHS,
                    ]
                )
            )
        },
    )


def _write_native_profile(root: Path) -> Path:
    mapping_entries = "\n".join(
        f"<entry><mapping>{mapping_id}</mapping><button>0</button></entry>"
        for mapping_id in [*range(1, 11), *range(12, 26)]
    )
    path = (
        root
        / "LaunchBox"
        / "Emulators"
        / "cemu_1.26.2"
        / "controllerProfiles"
        / "controller0.xml"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "<emulated_controller><type>Wii U GamePad</type><controller>"
        "<api>XInput</api><uuid>0</uuid><display_name>Controller 1</display_name>"
        f"<mappings>{mapping_entries}</mappings>"
        "</controller></emulated_controller>",
        encoding="utf-8",
    )
    return path


def _write_preferences(root: Path, *, omit: str | None = None) -> None:
    mappings = {
        "up": 12,
        "down": 13,
        "left": 14,
        "right": 15,
        "a": 1,
        "b": 0,
        "x": 3,
        "y": 2,
        "l": 4,
        "r": 5,
        "zl": 6,
        "zr": 7,
        "select": 8,
        "start": 9,
        "l3": 10,
        "r3": 11,
    }
    if omit:
        mappings.pop(omit)
    path = root / ".aa" / "state" / "controller" / "gamepad_preferences.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "profile_id": "8bitdo_ultimate",
                "user_profile_id": "fergdaddy",
                "gamepad_name": "Ultimate Wireless Controller",
                "mappings": mappings,
            }
        ),
        encoding="utf-8",
    )


def _live_slot_one_selection() -> dict:
    return {
        "status": "selected",
        "device": {
            "device_id": "XINPUT\\JOYSTICK_1\\XBOX_360_CONTROLLER",
            "product": "Xbox 360 Controller",
            "device_class": "xinput_gamepad",
            "interface": "xinput",
            "xinput": True,
            "connected": True,
            "joystick_index": 1,
            "source": "live_device_scan",
        },
    }


def test_profile_binding_accepts_the_live_nonzero_xinput_slot_and_is_stable(tmp_path, monkeypatch):
    _write_native_profile(tmp_path)
    _write_preferences(tmp_path)
    manager = _manager(tmp_path)
    monkeypatch.setattr(manager, "_select_auto_configure_device", lambda **_kwargs: _live_slot_one_selection())

    first = manager.cemu_profile_binding(user_profile_id="fergdaddy")
    second = manager.cemu_profile_binding(user_profile_id="fergdaddy")

    assert first["status"] == "ready"
    assert first["safe_to_apply"] is True
    assert first["controller_binding"]["api"] == "XInput"
    assert first["controller_binding"]["slot"] == 1
    assert first["controller_binding"]["uuid"] == "1"
    assert first["controller_binding"]["display_name"] == "Controller 2"
    assert first["mapping_coverage"]["complete"] is True
    assert first["mapping_coverage"]["mapped_count"] == 24
    assert first["controller_binding_fingerprint"] == second["controller_binding_fingerprint"]


def test_profile_binding_rejects_a_saved_but_disconnected_controller(tmp_path, monkeypatch):
    _write_native_profile(tmp_path)
    _write_preferences(tmp_path)
    manager = _manager(tmp_path)
    monkeypatch.setattr(
        manager,
        "_select_auto_configure_device",
        lambda **_kwargs: {
            "status": "selected",
            "device": {
                "device_id": "saved-gamepad-preferences",
                "product": "Ultimate Wireless Controller",
                "source": "saved_gamepad_preferences",
                "connected": False,
            },
        },
    )

    result = manager.cemu_profile_binding(user_profile_id="fergdaddy")

    assert result["safe_to_apply"] is False
    assert any(blocker["code"] == "controller_not_connected" for blocker in result["blockers"])


def test_profile_binding_rejects_an_incomplete_saved_mapping(tmp_path, monkeypatch):
    _write_native_profile(tmp_path)
    _write_preferences(tmp_path, omit="r3")
    manager = _manager(tmp_path)
    monkeypatch.setattr(manager, "_select_auto_configure_device", lambda **_kwargs: _live_slot_one_selection())

    result = manager.cemu_profile_binding(user_profile_id="fergdaddy")

    assert result["safe_to_apply"] is False
    assert result["mapping_coverage"]["complete"] is False
    assert "ButtonRStick" in result["mapping_coverage"]["missing_from_intent"]
    assert any(blocker["code"] == "cemu_mapping_incomplete" for blocker in result["blockers"])


def test_profile_binding_surfaces_per_game_controller_overrides(tmp_path, monkeypatch):
    _write_native_profile(tmp_path)
    _write_preferences(tmp_path)
    override = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "cemu_1.26.2"
        / "gameProfiles"
        / "0005000010101d00.ini"
    )
    override.parent.mkdir(parents=True, exist_ok=True)
    override.write_text("[Controller]\ncontroller0=controller1.xml\n", encoding="utf-8")
    manager = _manager(tmp_path)
    monkeypatch.setattr(manager, "_select_auto_configure_device", lambda **_kwargs: _live_slot_one_selection())

    result = manager.cemu_profile_binding(user_profile_id="fergdaddy")

    assert result["safe_to_apply"] is True
    assert result["game_profile_overrides"] == [
        {
            "relative_path": "LaunchBox/Emulators/cemu_1.26.2/gameProfiles/0005000010101d00.ini",
            "controller_keys": "controller0",
            "reason": "This per-game Cemu profile can supersede the global controller0.xml binding.",
        }
    ]
