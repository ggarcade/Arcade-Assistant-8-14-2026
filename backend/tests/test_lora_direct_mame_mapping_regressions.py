from pathlib import Path

from backend.services.mame_config_generator import _convert_captured_to_mame_joycode
from backend.services.mame_config_targets import write_mame_default_cfg_targets


def test_chuck_converts_xinput_stick_directions_for_mame() -> None:
    expected = {
        "XINPUT_0_LEFT_STICK_UP": "JOYCODE_1_YAXIS_UP_SWITCH",
        "XINPUT_0_LEFT_STICK_DOWN": "JOYCODE_1_YAXIS_DOWN_SWITCH",
        "XINPUT_0_LEFT_STICK_LEFT": "JOYCODE_1_XAXIS_LEFT_SWITCH",
        "XINPUT_0_LEFT_STICK_RIGHT": "JOYCODE_1_XAXIS_RIGHT_SWITCH",
    }

    for captured_code, mame_code in expected.items():
        assert _convert_captured_to_mame_joycode(captured_code, "p1.up") == mame_code


def test_prelaunch_mame_write_keeps_installed_runtimes_identical(tmp_path: Path) -> None:
    primary = tmp_path / "Emulators" / "MAME" / "cfg" / "default.cfg"
    gamepad = tmp_path / "Emulators" / "MAME Gamepad" / "cfg" / "default.cfg"
    primary.parent.mkdir(parents=True)
    gamepad.parent.mkdir(parents=True)
    primary.write_text("old-primary", encoding="utf-8")
    gamepad.write_text("old-gamepad", encoding="utf-8")

    written = write_mame_default_cfg_targets(tmp_path, "new-shared-config")

    assert set(written) == {primary, gamepad}
    assert primary.read_text(encoding="utf-8") == "new-shared-config"
    assert gamepad.read_text(encoding="utf-8") == "new-shared-config"


def test_lora_route_does_not_restore_plugin_first_policy() -> None:
    route_source = Path("backend/routers/launchbox.py").read_text(encoding="utf-8")
    lora_policy = route_source.split('elif panel == "launchbox":', 1)[1].split(
        "# Policy-based forced launch method", 1
    )[0]

    assert 'policy_mode = "direct_only"' in lora_policy
    assert 'policy_mode = "plugin_first"' not in lora_policy
