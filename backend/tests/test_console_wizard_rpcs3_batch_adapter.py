import json
from pathlib import Path

from backend.constants.sanctioned_paths import DEFAULT_SANCTIONED_PATHS
from backend.services.console_wizard_manager import ConsoleWizardManager


RPCS3_ACTIVE_RELATIVE = "LaunchBox/Emulators/rpcs3/config/input_configs/active_profiles.yml"
RPCS3_PROFILE_RELATIVE = "LaunchBox/Emulators/rpcs3/config/input_configs/global/Default.yml"
RPCS3_MAIN_RELATIVE = "LaunchBox/Emulators/rpcs3/config/config.yml"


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


def _write_file(root: Path, relative_path: str, text: str) -> Path:
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _write_active_profiles(root: Path, profile_name: str = "Default") -> Path:
    return _write_file(root, RPCS3_ACTIVE_RELATIVE, f"Active Profiles:\n  global: {profile_name}\n")


def _profile_text(*, matching: bool = False) -> str:
    cross = "A" if matching else "OLD"
    return (
        "# local comment stays\n"
        "Player 1 Input:\n"
        "  Handler: Null\n"
        "  Device: Keyboard\n"
        "  Config:\n"
        "    Cross: " + cross + "\n"
        "    Circle: OLD\n"
        "    Square: OLD\n"
        "    Triangle: OLD\n"
        "    Start: OLD\n"
        "    Select: OLD\n"
        "    Left: OLD\n"
        "    Right: OLD\n"
        "    Up: OLD\n"
        "    Down: OLD\n"
        "    R1: OLD\n"
        "    R2: OLD\n"
        "    R3: OLD\n"
        "    L1: OLD\n"
        "    L2: OLD\n"
        "    L3: OLD\n"
        "    Pressure Intensity Percent: 50\n"
        "  Buddy Device: \"\"\n"
        "Player 2 Input:\n"
        "  Handler: Null\n"
        "  Config: {}\n"
    )


def _matching_profile_text(manager: ConsoleWizardManager) -> str:
    return manager._patch_rpcs3_profile_text(_profile_text(matching=True))


def _stale_main_config_text() -> str:
    return (
        "Miscellaneous:\n"
        "  Start games in fullscreen mode: true\n"
        "rpcs3_preview:\n"
        "  schema: wizard_snapshot_mapping\n"
        "  live_write_authority: rpcs3\n"
        "pad0:\n"
        "  player: p1\n"
        "  mapping_kind: rpcs3_pad_profile_live_intent\n"
        "  controls:\n"
        "    Cross: '4'\n"
        "pad1:\n"
        "  player: p2\n"
        "  mapping_kind: rpcs3_pad_profile_live_intent\n"
        "  controls:\n"
        "    Cross: '20'\n"
        "Log: {}\n"
    )


def _base() -> dict:
    return {
        "emulator": "rpcs3",
        "display_name": "RPCS3",
        "config_format": "yaml",
        "target_file": RPCS3_PROFILE_RELATIVE,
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


def _device() -> dict:
    return {
        "device_id": "device-1",
        "product": "8BitDo Ultimate Wireless Controller",
        "manufacturer": "8BitDo",
        "num_buttons": 10,
        "num_axes": 4,
        "num_hats": 1,
        "xinput": True,
    }


def test_rpcs3_active_profile_resolution_uses_global_default(tmp_path):
    _write_active_profiles(tmp_path)
    _write_file(tmp_path, RPCS3_PROFILE_RELATIVE, _profile_text())
    manager = _manager(tmp_path)

    resolution = manager._rpcs3_active_profile_resolution()

    assert resolution["status"] == "ready"
    assert resolution["target_relative_path"] == RPCS3_PROFILE_RELATIVE
    assert resolution["active_profile_name"] == "Default"


def test_rpcs3_active_profile_resolution_blocks_missing_active_profile(tmp_path):
    manager = _manager(tmp_path)

    resolution = manager._rpcs3_active_profile_resolution()

    assert resolution["status"] == "missing"
    assert "active_profiles.yml is missing" in resolution["reason"]


def test_rpcs3_batch_preview_blocks_malformed_profile_shape(tmp_path):
    _write_active_profiles(tmp_path)
    _write_file(tmp_path, RPCS3_PROFILE_RELATIVE, "Not Player Input:\n  Config: {}\n")
    manager = _manager(tmp_path)

    result = manager._build_auto_configure_rpcs3_entry(_base(), {})

    assert result["status"] == "blocked"
    failed_keys = {failure["key"] for failure in result["validation"]["failed"]}
    assert "Player 1 Input" in failed_keys


def test_rpcs3_batch_preview_ready_when_profile_or_stale_main_config_needs_work(tmp_path):
    _write_active_profiles(tmp_path)
    _write_file(tmp_path, RPCS3_PROFILE_RELATIVE, _profile_text())
    _write_file(tmp_path, RPCS3_MAIN_RELATIVE, _stale_main_config_text())
    manager = _manager(tmp_path)

    result = manager._build_auto_configure_rpcs3_entry(_base(), {})

    assert result["status"] == "ready"
    assert result["operation"] == "update"
    assert result["has_changes"] is True
    assert result["safety"]["uses_generic_writer"] is False
    assert result["safety"]["uses_generic_cascade"] is False
    assert result["stale_config_keys"] == ["rpcs3_preview", "pad0", "pad1"]


def test_rpcs3_batch_preview_unchanged_when_profile_matches_and_main_config_is_clean(tmp_path):
    _write_active_profiles(tmp_path)
    manager = _manager(tmp_path)
    _write_file(tmp_path, RPCS3_PROFILE_RELATIVE, _matching_profile_text(manager))
    _write_file(tmp_path, RPCS3_MAIN_RELATIVE, "Miscellaneous:\n  Start games in fullscreen mode: true\n")

    result = manager._build_auto_configure_rpcs3_entry(_base(), {})

    assert result["status"] == "unchanged"
    assert result["has_changes"] is False


def test_rpcs3_batch_apply_creates_backup_patches_profile_and_removes_stale_main_block(tmp_path):
    _write_active_profiles(tmp_path)
    profile_path = _write_file(tmp_path, RPCS3_PROFILE_RELATIVE, _profile_text())
    main_path = _write_file(tmp_path, RPCS3_MAIN_RELATIVE, _stale_main_config_text())
    manager = _manager(tmp_path)
    entry = manager._build_auto_configure_rpcs3_entry(_base(), {})

    result = manager._apply_auto_configure_rpcs3_entry(entry)

    profile_text = profile_path.read_text(encoding="utf-8")
    main_text = main_path.read_text(encoding="utf-8")
    assert result["status"] == "applied"
    assert len(result["backup_paths"]) == 3
    assert result["validation"]["status"] == "pass"
    assert "Handler: XInput" in profile_text
    assert 'Device: "XInput Pad #1"' in profile_text
    assert "Cross: A" in profile_text
    assert "Select: Back" in profile_text
    assert "Pressure Intensity Percent: 50" in profile_text
    assert "rpcs3_preview" not in main_text
    assert "mapping_kind: rpcs3_pad_profile_live_intent" not in main_text
    assert "Miscellaneous:" in main_text
    assert "Log: {}" in main_text


def test_rpcs3_batch_apply_rolls_back_after_readback_failure(tmp_path, monkeypatch):
    _write_active_profiles(tmp_path)
    original_profile = _profile_text()
    profile_path = _write_file(tmp_path, RPCS3_PROFILE_RELATIVE, original_profile)
    main_path = _write_file(tmp_path, RPCS3_MAIN_RELATIVE, _stale_main_config_text())
    original_main = main_path.read_text(encoding="utf-8")
    manager = _manager(tmp_path)
    entry = manager._build_auto_configure_rpcs3_entry(_base(), {})

    def fake_validation(_target: Path, *, main_config_path: Path | None = None) -> dict:
        return {
            "status": "failed",
            "strategy": "rpcs3_active_profile_readback",
            "verified": [],
            "failed": [{"key": "Player 1 Input/Config/Cross", "expected": "A", "actual": "BROKEN"}],
        }

    monkeypatch.setattr(manager, "_validate_rpcs3_active_profile", fake_validation)

    result = manager._apply_auto_configure_rpcs3_entry(entry)

    assert result["status"] == "failed"
    assert result["backup_path"]
    assert result["write_completed"] is True
    assert profile_path.read_text(encoding="utf-8") == original_profile
    assert main_path.read_text(encoding="utf-8") == original_main


def test_rpcs3_configure_all_route_applies_active_profile_and_redream(tmp_path):
    _write_active_profiles(tmp_path)
    _write_file(tmp_path, RPCS3_PROFILE_RELATIVE, _profile_text())
    _write_file(tmp_path, RPCS3_MAIN_RELATIVE, _stale_main_config_text())
    redream = tmp_path / "LaunchBox" / "Emulators" / "redream.x86_64-windows-v1.5.0" / "redream.cfg"
    redream.parent.mkdir(parents=True, exist_ok=True)
    redream.write_text("profile0=\ninput0=\n", encoding="utf-8")

    manager = _manager(tmp_path)
    preview = manager.preview_auto_configure_all(
        devices=[_device()],
        controls_override=_complete_controls(),
    )

    assert "rpcs3" in ConsoleWizardManager.AUTO_CONFIGURE_BATCH_CERTIFIED
    assert "redream" in ConsoleWizardManager.AUTO_CONFIGURE_BATCH_CERTIFIED
    assert preview["results"]["rpcs3"]["status"] == "ready"
    assert preview["results"]["rpcs3"]["target_file"] == RPCS3_PROFILE_RELATIVE
    assert preview["results"]["redream"]["status"] == "ready"

    applied = manager.apply_auto_configure_all(
        plan_fingerprint=preview["plan_fingerprint"],
        devices=[_device()],
        controls_override=_complete_controls(),
    )

    result = applied["results"]["rpcs3"]
    profile_text = (tmp_path / RPCS3_PROFILE_RELATIVE).read_text(encoding="utf-8")
    assert result["status"] == "applied"
    assert result["safety"]["uses_generic_writer"] is False
    assert result["validation"]["status"] == "pass"
    assert "Cross: A" in profile_text
    assert applied["results"]["redream"]["status"] == "applied"
    assert set(json.loads((tmp_path / "logs" / "changes.jsonl").read_text(encoding="utf-8").splitlines()[-1])["emulators"]) == {"rpcs3", "redream"}
