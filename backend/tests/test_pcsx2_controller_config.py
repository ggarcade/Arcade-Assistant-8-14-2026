from pathlib import Path

import pytest

from backend.services import pcsx2_controller_config as pcsx2


FIXTURE_INI = """[InputSources]
Keyboard = false
Mouse = true
SDL = true
DInput = false
XInput = false

[Hotkeys]
ToggleFullscreen = Keyboard/Alt & Keyboard/Return

[Pad1]
Type = DualShock2
Cross = Keyboard/Z
Circle = Keyboard/X
Start = Keyboard/Space

[Pad2]
Type = DualShock2
Cross = Keyboard/C
"""


def _manifest() -> dict:
    return {
        "sanctioned_paths": [
            "LaunchBox/Emulators/PCSX2/inis/PCSX2.ini",
            ".aa",
        ]
    }


def _target(root: Path) -> Path:
    return root / pcsx2.PCSX2_TARGET_RELATIVE_PATH


def _write_fixture(root: Path, text: str = FIXTURE_INI) -> Path:
    target = _target(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def _apply_from_preview(root: Path, **overrides):
    preview = pcsx2.preview_pcsx2_keyboard_config(
        root,
        manifest=_manifest(),
        process_names=[],
    )
    payload = {
        "preview_hash": preview["fingerprints"]["preview_hash"],
        "expected_target_hash": preview["fingerprints"]["target_hash"],
        "expected_proposed_hash": preview["fingerprints"]["proposed_hash"],
        "expected_diff_hash": preview["fingerprints"]["diff_hash"],
        "correlation_id": "test-apply",
        "operator_id": "pytest",
        "process_names": [],
    }
    payload.update(overrides)
    return pcsx2.apply_pcsx2_keyboard_config(
        root,
        manifest=_manifest(),
        **payload,
    )


def test_preview_uses_exact_root_relative_target_and_current_ini_map(tmp_path):
    _write_fixture(tmp_path)

    preview = pcsx2.preview_pcsx2_keyboard_config(
        tmp_path,
        manifest=_manifest(),
        process_names=[],
    )

    assert preview["status"] == "proposed"
    assert preview["target_relative_path"] == "LaunchBox/Emulators/PCSX2/inis/PCSX2.ini"
    assert ":" not in preview["target_relative_path"]
    assert preview["provenance"]["mapping_source"] == "pcsx2_generic_keyboard_plus_sdl0"
    assert preview["provenance"]["uses_chuck_pin_values"] is False
    assert preview["provenance"]["implements_sdl_or_xinput"] is True
    assert preview["proposal"]["pad1_bindings"]["Cross"] == "Keyboard/K"
    assert preview["proposal"]["pad1_sdl_bindings"]["Cross"] == "SDL-0/A"
    assert preview["proposal"]["pad1_binding_values"]["Cross"] == ["Keyboard/K", "SDL-0/A"]
    assert preview["proposal"]["input_source_updates"] == {"Keyboard": "true", "SDL": "true"}


def test_preview_reports_process_lock_without_blocking_read(tmp_path):
    _write_fixture(tmp_path)

    preview = pcsx2.preview_pcsx2_keyboard_config(
        tmp_path,
        manifest=_manifest(),
        process_names=["PCSX2.exe"],
    )

    assert preview["status"] == "proposed"
    assert preview["process"]["pcsx2_running"] is True
    assert preview["apply_restore_blocked"] is True
    assert "close PCSX2" in preview["process"]["reason"]


def test_broad_pcsx2_folder_sanction_is_not_enough(tmp_path):
    _write_fixture(tmp_path)

    preview = pcsx2.preview_pcsx2_keyboard_config(
        tmp_path,
        manifest={"sanctioned_paths": ["LaunchBox/Emulators/PCSX2", ".aa"]},
        process_names=[],
    )

    assert preview["status"] == "blocked_unsanctioned"
    assert preview["target_relative_path"] == "LaunchBox/Emulators/PCSX2/inis/PCSX2.ini"
    assert "not sanctioned" in preview["warnings"][0]["reason"]


def test_apply_refuses_when_pcsx2_is_running_and_preserves_file(tmp_path):
    target = _write_fixture(tmp_path)
    original = target.read_bytes()

    result = _apply_from_preview(tmp_path, process_names=["PCSX2.exe"])

    assert result["status"] == "blocked_process_running"
    assert target.read_bytes() == original
    assert result["write_completed"] is False


def test_apply_writes_keyboard_and_sdl_pad1_and_leaves_pad2_untouched(tmp_path):
    target = _write_fixture(tmp_path)

    result = _apply_from_preview(tmp_path)

    assert result["status"] == "applied"
    assert result["backup"]["status"] == "backed_up"
    assert result["validation"]["status"] == "passed"
    text = target.read_text(encoding="utf-8")
    assert "Keyboard = true" in text
    assert "Cross = Keyboard/K" in text
    assert "Cross = SDL-0/A" in text
    assert "LUp = SDL-0/-LeftY" in text
    assert "SmallMotor = SDL-0/SmallMotor" in text
    assert "RLeft = Keyboard/F" in text
    assert "RLeft = SDL-0/-RightX" in text
    assert "[Pad2]\nType = DualShock2\nCross = Keyboard/C" in text


def test_restore_uses_metadata_and_restores_backup_bytes(tmp_path):
    target = _write_fixture(tmp_path)
    original = target.read_bytes()
    apply_result = _apply_from_preview(tmp_path)
    assert target.read_bytes() != original

    restore_result = pcsx2.restore_pcsx2_keyboard_backup(
        tmp_path,
        manifest=_manifest(),
        backup_metadata_path=apply_result["backup"]["backup_metadata_path"],
        backup_path=apply_result["backup"]["backup_path"],
        target_path=pcsx2.PCSX2_TARGET_RELATIVE_TEXT,
        correlation_id="test-restore",
        operator_id="pytest",
        process_names=[],
    )

    assert restore_result["status"] == "restored"
    assert restore_result["validation"]["status"] == "passed"
    assert target.read_bytes() == original


def test_duplicate_inputsources_or_pad1_sections_fail_validation(tmp_path):
    target = _write_fixture(
        tmp_path,
        """[InputSources]
Keyboard = true

[InputSources]
Keyboard = true

[Pad1]
Cross = Keyboard/K

[Pad1]
Cross = Keyboard/K
""",
    )

    preview = pcsx2.preview_pcsx2_keyboard_config(
        tmp_path,
        manifest=_manifest(),
        process_names=[],
    )
    validation = pcsx2.validate_pcsx2_keyboard_file(target)

    assert preview["status"] == "invalid"
    assert validation["status"] == "failed"
    failed_keys = {entry["key"] for entry in validation["failed"]}
    assert "duplicate_sections/InputSources" in failed_keys
    assert "duplicate_sections/Pad1" in failed_keys


def test_apply_validation_failure_rolls_back_original_bytes(monkeypatch, tmp_path):
    target = _write_fixture(tmp_path)
    original = target.read_bytes()

    def fail_validation(*_args, **_kwargs):
        return {
            "status": "failed",
            "strategy": "forced_failure",
            "verified": [],
            "failed": [{"key": "forced", "expected": "pass", "actual": "fail"}],
        }

    monkeypatch.setattr(pcsx2, "validate_pcsx2_keyboard_file", fail_validation)

    result = _apply_from_preview(tmp_path)

    assert result["status"] == "validation_failed"
    assert result["rollback"]["status"] == "restored"
    assert target.read_bytes() == original
