import hashlib
import json
from pathlib import Path

import pytest

from backend.constants.sanctioned_paths import DEFAULT_SANCTIONED_PATHS
from backend.services import device_scanner
from backend.services.console_wizard_manager import ConsoleWizardManager


YUZU_RELATIVE = "LaunchBox/Emulators/yuzu/user/config/qt-config.ini"
GUID = "03000000c82d00000631000000007200"


def _manifest() -> dict:
    return {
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
    }


def _manager(root: Path) -> ConsoleWizardManager:
    return ConsoleWizardManager(root, _manifest())


def _target(root: Path) -> Path:
    return root / YUZU_RELATIVE


def _write_yuzu(root: Path, text: str) -> Path:
    path = _target(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _template(button: int) -> str:
    return f'"engine:sdl,guid:{GUID},port:0,pad:0,button:{button}"'


def _axis(axis: int) -> str:
    return f'"engine:sdl,guid:{GUID},axis:{axis},port:0,pad:0,threshold:0.500000"'


def _hat(direction: str) -> str:
    return f'"engine:sdl,guid:{GUID},port:0,pad:0,hat:0,direction:{direction}"'


def _valid_yuzu_text(*, defaults_false: bool = False) -> str:
    default_value = "false" if defaults_false else "true"
    return (
        "[Controls]\n"
        "player_0_type\\default=true\n"
        "player_0_type=1\n"
        "player_0_connected\\default=true\n"
        "player_0_connected=false\n"
        "player_0_vibration_enabled\\default=true\n"
        "player_0_vibration_enabled=false\n"
        "player_0_vibration_strength\\default=true\n"
        "player_0_vibration_strength=50\n"
        f"player_0_button_a\\default={default_value}\n"
        f"player_0_button_a={_template(1)}\n"
        f"player_0_button_b\\default={default_value}\n"
        f"player_0_button_b={_template(0)}\n"
        f"player_0_button_x\\default={default_value}\n"
        f"player_0_button_x={_template(3)}\n"
        f"player_0_button_y\\default={default_value}\n"
        f"player_0_button_y={_template(2)}\n"
        f"player_0_button_l\\default={default_value}\n"
        f"player_0_button_l={_template(4)}\n"
        f"player_0_button_r\\default={default_value}\n"
        f"player_0_button_r={_template(5)}\n"
        f"player_0_button_zl\\default={default_value}\n"
        f"player_0_button_zl={_axis(4)}\n"
        f"player_0_button_zr\\default={default_value}\n"
        f"player_0_button_zr={_axis(5)}\n"
        f"player_0_button_plus\\default={default_value}\n"
        f"player_0_button_plus={_template(7)}\n"
        f"player_0_button_minus\\default={default_value}\n"
        f"player_0_button_minus={_template(6)}\n"
        f"player_0_button_dleft\\default={default_value}\n"
        f"player_0_button_dleft={_hat('left')}\n"
        f"player_0_button_dup\\default={default_value}\n"
        f"player_0_button_dup={_hat('up')}\n"
        f"player_0_button_dright\\default={default_value}\n"
        f"player_0_button_dright={_hat('right')}\n"
        f"player_0_button_ddown\\default={default_value}\n"
        f"player_0_button_ddown={_hat('down')}\n"
        f"player_0_lstick\\default={default_value}\n"
        f"player_0_lstick=\"axis_x:1,engine:sdl,guid:{GUID},port:0,range:0.950000,pad:0,axis_y:0,threshold:0.500000,deadzone:0.150000,invert_x:-\"\n"
        f"player_0_rstick\\default={default_value}\n"
        f"player_0_rstick=\"axis_x:2,engine:sdl,guid:{GUID},port:0,range:0.950000,pad:0,axis_y:3,threshold:0.500000,deadzone:0.150000\"\n"
        "\n[UI]\n"
        "theme=colorful\n"
    )


def _base() -> dict:
    return {
        "emulator": "yuzu",
        "display_name": "Yuzu",
        "config_format": "ini",
        "target_file": YUZU_RELATIVE,
        "status": "pending",
        "operation": "none",
        "has_changes": False,
        "backup_path": None,
        "validation": None,
    }


def _complete_controls() -> dict:
    controls = {}
    value = 1
    for player in (1, 2):
        for control in (
            "up",
            "down",
            "left",
            "right",
            "button1",
            "button2",
            "button3",
            "button4",
            "start",
            "coin",
        ):
            controls[f"p{player}.{control}"] = {"pin": f"button_{value}", "type": "button"}
            value += 1
    return controls


def _opaque_controller_id(kind: str, label: str) -> str:
    digest = hashlib.sha256(
        f"controller_identity.v1\0{kind}\0{label}".encode("utf-8")
    ).hexdigest()
    return f"{kind}-v1:{digest[:32]}"


def _device() -> dict:
    label = "yuzu-player-one"
    physical_device_id = _opaque_controller_id("controller-physical", label)
    controller_interface_id = _opaque_controller_id(
        "controller-interface", f"{label}\0xinput"
    )
    presence_proof_digest = hashlib.sha256(
        f"controller_hotplug_presence.v1\0{label}\0player-1".encode("utf-8")
    ).hexdigest()
    device = device_scanner._ScannedDevice(
        {
            "device_id": controller_interface_id,
            "physical_device_id": physical_device_id,
            "controller_interface_id": controller_interface_id,
            "identity_contract": "controller_identity.v1",
            "identity_quality": "session_only",
            "product": "8BitDo Ultimate Wireless Controller",
            "name": "8BitDo Ultimate Wireless Controller",
            "manufacturer": "8BitDo",
            "connected": True,
            "identity_proven": True,
            "endpoint_awake": True,
            "presence_contract": "controller_hotplug_presence.v1",
            "presence_proof_method": "controlled_endpoint_cycle.v1",
            "presence_proof_player": 1,
            "presence_proof_expires_in_seconds": 1800,
            "source": "live_device_scan",
            "interface": "xinput",
            "joystick_index": 0,
            "controller_domain": "controller_wizard",
            "suggested_role": "gamepad",
            "num_buttons": 10,
            "num_axes": 4,
            "num_hats": 1,
            "xinput": True,
        }
    )
    device._controller_identity = {
        "fixture_physical_basis": f"private-physical:{label}",
        "fixture_interface_basis": f"private-interface:{label}:xinput",
        "presence_contract": "controller_hotplug_presence.v1",
        "presence_proof_method": "controlled_endpoint_cycle.v1",
        "presence_proof_player": 1,
        "presence_proof_digest": presence_proof_digest,
    }
    device._wizard_sdl_identity = {
        "sdl_guid": GUID,
        "sdl_instance_id": 0,
        "sdl_attached": True,
    }
    return device


def test_yuzu_batch_preview_adapter_returns_ready_for_changed_qt_controls(tmp_path):
    _write_yuzu(tmp_path, _valid_yuzu_text(defaults_false=False))
    manager = _manager(tmp_path)

    result = manager._build_auto_configure_yuzu_entry(_base(), {})

    assert result["status"] == "ready"
    assert result["operation"] == "update"
    assert result["has_changes"] is True
    assert result["safety"]["uses_generic_writer"] is False
    assert result["safety"]["uses_generic_cascade"] is False


def test_yuzu_batch_preview_adapter_returns_unchanged_when_controls_match(tmp_path):
    path = _write_yuzu(tmp_path, _valid_yuzu_text(defaults_false=True))
    manager = _manager(tmp_path)
    manager._write_yuzu_qt_config_ini(path)

    result = manager._build_auto_configure_yuzu_entry(_base(), {})

    assert result["status"] == "unchanged"
    assert result["has_changes"] is False


def test_yuzu_batch_preview_blocks_missing_controls_section(tmp_path):
    _write_yuzu(tmp_path, "[UI]\ntheme=colorful\n")
    manager = _manager(tmp_path)

    result = manager._build_auto_configure_yuzu_entry(_base(), {})

    assert result["status"] == "blocked"
    assert result["validation"]["failed"][0]["key"] == "duplicate_sections/Controls"


def test_yuzu_batch_preview_blocks_missing_default_companion(tmp_path):
    text = _valid_yuzu_text().replace("player_0_button_a\\default=true\n", "")
    _write_yuzu(tmp_path, text)
    manager = _manager(tmp_path)

    result = manager._build_auto_configure_yuzu_entry(_base(), {})

    assert result["status"] == "blocked"
    failed_keys = {failure["key"] for failure in result["validation"]["failed"]}
    assert "Controls/player_0_button_a\\default" in failed_keys


def test_yuzu_batch_preview_blocks_non_sdl_template(tmp_path):
    text = _valid_yuzu_text().replace(
        f"player_0_button_a={_template(1)}",
        "player_0_button_a=engine:keyboard,code:65",
    )
    _write_yuzu(tmp_path, text)
    manager = _manager(tmp_path)

    result = manager._build_auto_configure_yuzu_entry(_base(), {})

    assert result["status"] == "blocked"
    failed_keys = {failure["key"] for failure in result["validation"]["failed"]}
    assert "Controls/player_0_button_a" in failed_keys


def test_yuzu_batch_apply_creates_backup_and_preserves_sdl_templates(tmp_path):
    path = _write_yuzu(tmp_path, _valid_yuzu_text(defaults_false=False))
    manager = _manager(tmp_path)
    entry = manager._build_auto_configure_yuzu_entry(_base(), {})
    before_values = manager._yuzu_controls_values(path)

    result = manager._apply_auto_configure_yuzu_entry(entry)

    after_values = manager._yuzu_controls_values(path)
    assert result["status"] == "applied"
    assert result["backup_path"]
    assert result["validation"]["status"] == "pass"
    assert after_values["player_0_type"] == "0"
    assert after_values["player_0_connected"] == "true"
    assert after_values["player_0_button_a"] == before_values["player_0_button_a"]
    assert after_values["player_0_button_a\\default"] == "false"
    assert after_values["player_0_lstick"] == before_values["player_0_lstick"]
    assert "theme=colorful" in path.read_text(encoding="utf-8")


def test_yuzu_batch_apply_rolls_back_after_readback_failure(tmp_path, monkeypatch):
    original_text = _valid_yuzu_text(defaults_false=False)
    path = _write_yuzu(tmp_path, original_text)
    manager = _manager(tmp_path)
    entry = manager._build_auto_configure_yuzu_entry(_base(), {})

    def fake_validation(_target: Path, *, expected_templates: dict | None = None) -> dict:
        return {
            "status": "failed",
            "strategy": "yuzu_qt_controls_readback",
            "verified": [],
            "failed": [{"key": "Controls/player_0_button_a", "expected": "template", "actual": "BROKEN"}],
        }

    monkeypatch.setattr(manager, "_validate_yuzu_qt_config", fake_validation)

    result = manager._apply_auto_configure_yuzu_entry(entry)

    assert result["status"] == "failed"
    assert result["backup_path"]
    assert result["write_completed"] is True
    assert path.read_text(encoding="utf-8") == original_text


def test_yuzu_configure_all_route_previews_but_never_applies_the_legacy_batch(tmp_path):
    """Preview stays a dry run; the legacy batch apply door is retired."""

    from fastapi import HTTPException

    original_yuzu_text = _valid_yuzu_text(defaults_false=False)
    yuzu_path = _write_yuzu(tmp_path, original_yuzu_text)
    redream = tmp_path / "LaunchBox" / "Emulators" / "redream.x86_64-windows-v1.5.0" / "redream.cfg"
    redream.parent.mkdir(parents=True, exist_ok=True)
    redream.write_text("profile0=\ninput0=\n", encoding="utf-8")

    manager = _manager(tmp_path)
    device = _device()
    with pytest.raises(HTTPException) as preview_refusal:
        manager.preview_auto_configure_all(
            device_id=device["device_id"],
            devices=[device],
            controls_override=_complete_controls(),
        )

    assert preview_refusal.value.status_code == 409
    assert preview_refusal.value.detail["code"] == "legacy_batch_disabled"
    assert "yuzu" not in ConsoleWizardManager.SETUP_TRANSACTION_CERTIFIED_APPLY_CONTRACTS
    assert "redream" not in ConsoleWizardManager.SETUP_TRANSACTION_CERTIFIED_APPLY_CONTRACTS

    with pytest.raises(HTTPException) as refusal:
        manager.apply_auto_configure_all(
            plan_fingerprint="retired-subset-plan",
            device_id=device["device_id"],
            devices=[device],
            controls_override=_complete_controls(),
        )

    assert refusal.value.status_code == 409
    assert refusal.value.detail["code"] == "legacy_batch_disabled"
    assert yuzu_path.read_text(encoding="utf-8") == original_yuzu_text
    assert redream.read_text(encoding="utf-8") == "profile0=\ninput0=\n"
    assert not (tmp_path / "logs" / "changes.jsonl").exists()
