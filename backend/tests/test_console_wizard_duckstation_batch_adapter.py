import json
from pathlib import Path

from backend.constants.sanctioned_paths import DEFAULT_SANCTIONED_PATHS
from backend.services.console_wizard_manager import ConsoleWizardManager


DUCKSTATION_RELATIVE = "Emulators/DuckStation/settings.ini"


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
    return root / DUCKSTATION_RELATIVE


def _write_settings(root: Path, text: str) -> Path:
    path = _target(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _base() -> dict:
    return {
        "emulator": "duckstation",
        "display_name": "DuckStation",
        "config_format": "ini",
        "target_file": DUCKSTATION_RELATIVE,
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


def _matching_settings(manager: ConsoleWizardManager) -> str:
    return manager._patch_duckstation_settings_text("[Hotkeys]\nTogglePause = Keyboard/Space\n")


def test_duckstation_batch_preview_adapter_returns_ready_for_changed_settings(tmp_path):
    _write_settings(
        tmp_path,
        "[InputSources]\nSDL = false\n\n[Pad1]\nCross = OLD\nType = None\n\n[Hotkeys]\nTogglePause = Keyboard/Space\np1.button1 = stale\n",
    )
    manager = _manager(tmp_path)

    result = manager._build_auto_configure_duckstation_entry(_base(), {})

    assert result["status"] == "ready"
    assert result["operation"] == "update"
    assert result["has_changes"] is True
    assert result["safety"]["uses_generic_writer"] is False
    assert result["safety"]["uses_generic_cascade"] is False


def test_duckstation_batch_preview_adapter_returns_unchanged_when_native_sections_match(tmp_path):
    manager = _manager(tmp_path)
    _write_settings(tmp_path, _matching_settings(manager))

    result = manager._build_auto_configure_duckstation_entry(_base(), {})

    assert result["status"] == "unchanged"
    assert result["has_changes"] is False


def test_duckstation_batch_preview_adapter_reports_missing_settings(tmp_path):
    manager = _manager(tmp_path)

    result = manager._build_auto_configure_duckstation_entry(_base(), {})

    assert result["status"] == "missing"
    assert "will not create" in result["reason"]


def test_duckstation_batch_preview_adapter_blocks_duplicate_native_sections(tmp_path):
    _write_settings(
        tmp_path,
        "[InputSources]\nSDL = true\n\n[InputSources]\nSDL = false\n\n[Pad1]\nCross = Keyboard/K\n",
    )
    manager = _manager(tmp_path)

    result = manager._build_auto_configure_duckstation_entry(_base(), {})

    assert result["status"] == "blocked"
    failed_keys = {failure["key"] for failure in result["validation"]["failed"]}
    assert "duplicate_sections/InputSources" in failed_keys


def test_duckstation_batch_apply_adapter_creates_backup_and_removes_stale_generic_keys(tmp_path):
    path = _write_settings(
        tmp_path,
        "[InputSources]\nSDL = false\n\n[Pad1]\nCross = OLD\nType = None\n\n[Hotkeys]\nTogglePause = Keyboard/Space\np1.button1 = stale\n",
    )
    manager = _manager(tmp_path)
    entry = manager._build_auto_configure_duckstation_entry(_base(), {})

    result = manager._apply_auto_configure_duckstation_entry(entry)

    text = path.read_text(encoding="utf-8")
    assert result["status"] == "applied"
    assert result["backup_path"]
    assert result["validation"]["status"] == "pass"
    assert "[InputSources]" in text
    assert "SDL = true" in text
    assert "[Pad1]" in text
    assert "Cross = Keyboard/K" in text
    assert "Type = AnalogController" in text
    assert "p1.button1" not in text
    assert "TogglePause = Keyboard/Space" in text


def test_duckstation_batch_apply_adapter_rolls_back_after_readback_failure(tmp_path, monkeypatch):
    original_text = "[InputSources]\nSDL = false\n\n[Pad1]\nCross = OLD\nType = None\n"
    path = _write_settings(tmp_path, original_text)
    manager = _manager(tmp_path)
    entry = manager._build_auto_configure_duckstation_entry(_base(), {})

    def fake_validation(_target: Path) -> dict:
        return {
            "status": "failed",
            "strategy": "duckstation_settings_ini_readback",
            "verified": [],
            "failed": [{"key": "Pad1/Cross", "expected": "Keyboard/K", "actual": "BROKEN"}],
        }

    monkeypatch.setattr(manager, "_validate_duckstation_settings_file", fake_validation)

    result = manager._apply_auto_configure_duckstation_entry(entry)

    assert result["status"] == "failed"
    assert result["backup_path"]
    assert result["write_completed"] is True
    assert path.read_text(encoding="utf-8") == original_text


def test_duckstation_configure_all_route_applies_dedicated_adapter_and_redream(tmp_path):
    _write_settings(
        tmp_path,
        "[InputSources]\nSDL = false\n\n[Pad1]\nCross = OLD\nType = None\n\np1.button1 = stale\n",
    )
    redream = tmp_path / "LaunchBox" / "Emulators" / "redream.x86_64-windows-v1.5.0" / "redream.cfg"
    redream.parent.mkdir(parents=True, exist_ok=True)
    redream.write_text("profile0=\ninput0=\n", encoding="utf-8")

    manager = _manager(tmp_path)
    preview = manager.preview_auto_configure_all(
        devices=[_device()],
        controls_override=_complete_controls(),
    )

    assert "duckstation" in ConsoleWizardManager.AUTO_CONFIGURE_BATCH_CERTIFIED
    assert "redream" in ConsoleWizardManager.AUTO_CONFIGURE_BATCH_CERTIFIED
    assert preview["results"]["duckstation"]["status"] == "ready"
    assert preview["results"]["redream"]["status"] == "ready"

    applied = manager.apply_auto_configure_all(
        plan_fingerprint=preview["plan_fingerprint"],
        devices=[_device()],
        controls_override=_complete_controls(),
    )

    result = applied["results"]["duckstation"]
    text = _target(tmp_path).read_text(encoding="utf-8")
    assert result["status"] == "applied"
    assert result["backup_path"]
    assert result["safety"]["uses_generic_writer"] is False
    assert result["validation"]["status"] == "pass"
    assert "Cross = Keyboard/K" in text
    assert "p1.button1" not in text
    assert applied["results"]["redream"]["status"] == "applied"
    redream_text = redream.read_text(encoding="utf-8")
    assert 'input0 = "profile0"' in redream_text
    assert 'profile0.btna = "button_5"' in redream_text
    assert set(json.loads((tmp_path / "logs" / "changes.jsonl").read_text(encoding="utf-8").splitlines()[-1])["emulators"]) == {"duckstation", "redream"}
