import ast
from pathlib import Path

import pytest

import backend.services.dolphin_controller_config_preview as dolphin_preview
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS
from backend.services.dolphin_controller_config_preview import (
    preview_dolphin_controller_config_changes,
)


BASE_GCPAD_TEXT = (
    "# Dolphin controller config\n"
    "\n"
    "[GCPad1]\n"
    "Buttons/A = `Button A`\n"
    "Buttons/B = `Button B`\n"
)


def _gcpad_path(drive_root: Path) -> Path:
    return (
        drive_root
        / "Emulators"
        / "Dolphin Tri-Force"
        / "User"
        / "Config"
        / "GCPadNew.ini"
    )


def _write_gcpad(drive_root: Path, text: str = BASE_GCPAD_TEXT) -> Path:
    path = _gcpad_path(drive_root)
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_dolphin_preview_reads_only_eligible_gcpadnew_and_returns_full_envelope(
    tmp_path,
    monkeypatch,
):
    gcpad_path = _write_gcpad(tmp_path)
    read_paths = []
    original_read_text = Path.read_text

    def track_only_gcpad_read(self, *args, **kwargs):
        resolved = Path(self).resolve()
        if resolved != gcpad_path.resolve():
            raise AssertionError(f"Slice D read an unexpected file: {resolved}")
        read_paths.append(resolved)
        return original_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", track_only_gcpad_read)

    result = preview_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    assert read_paths == [gcpad_path.resolve()]
    assert result["status"] == "proposed"
    assert result["available"] is True
    assert result["preview_kind"] == "dolphin_gcpadnew_preview_diff"
    assert result["chosen_path"] == "Emulators/Dolphin Tri-Force/User/Config/GCPadNew.ini"
    assert result["source_file"]["read_attempted"] is True
    assert result["source_file"]["read_encoding"] == "utf-8"
    assert result["source_file"]["character_count"] == len(BASE_GCPAD_TEXT)
    assert result["source_file"]["content_sha256"]
    assert result["parse"]["status"] == "parsed"
    assert result["parse"]["section_order"] == ["GCPad1"]
    assert result["proposal"]["status"] == "proposed"
    assert result["proposal"]["change_summary"]["changed_key_count"] == 1
    assert result["proposal"]["changes"] == [
        {
            "section": "GCPad1",
            "key": "Buttons/A",
            "old_value": "`Button A`",
            "new_value": "`Button 1`",
        }
    ]
    assert "-Buttons/A = `Button A`" in result["diff"]["text"]
    assert "+Buttons/A = `Button 1`" in result["diff"]["text"]
    assert result["diff"]["summary"] == {"added_lines": 1, "removed_lines": 1}
    assert result["safety"] == {
        "read_only": True,
        "reads_files": True,
        "allowed_read_boundary": "slice_a_chosen_eligible_dolphin_gcpadnew_ini_only",
        "writes_files": False,
        "creates_directories": False,
        "creates_backups": False,
        "validates_live_written_config": False,
        "live_write_authority": "none",
        "safe_for_apply": False,
        "calls_emulator_adapters": False,
        "calls_generate_configs": False,
        "reads_chuck_controls_json": False,
        "references_controls_json": False,
        "expands_live_write_domain_ids": False,
        "byte_exact_reconstruction": False,
    }
    assert result["provenance"]["generated_by"] == "dolphin_controller_config_preview_v1"
    assert result["provenance"]["composed_helpers"] == {
        "discovery": "dolphin_controller_config_discovery_v1",
        "parser": "dolphin_controller_config_parser_v1",
        "renderer": "dolphin_controller_config_renderer_v1",
    }


def test_dolphin_preview_missing_config_returns_missing_without_read(
    tmp_path,
    monkeypatch,
):
    def fail_if_read(*args, **kwargs):
        raise AssertionError("Slice D must not read when Slice A has no chosen candidate")

    monkeypatch.setattr(Path, "read_text", fail_if_read)

    result = preview_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    assert result["status"] == "missing"
    assert result["available"] is False
    assert result["source_file"]["read_attempted"] is False
    assert result["safety"]["reads_files"] is False
    assert result["discovery"]["status"] == "missing"


def test_dolphin_preview_does_not_read_dolphin_ini_without_gcpadnew(
    tmp_path,
    monkeypatch,
):
    dolphin_ini = (
        tmp_path
        / "Emulators"
        / "Dolphin Tri-Force"
        / "User"
        / "Config"
        / "Dolphin.ini"
    )
    dolphin_ini.parent.mkdir(parents=True)
    dolphin_ini.write_text("[Core]\n", encoding="utf-8")

    def fail_if_read(*args, **kwargs):
        raise AssertionError("Slice D must not read Dolphin.ini")

    monkeypatch.setattr(Path, "read_text", fail_if_read)

    result = preview_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    assert result["status"] == "missing"
    assert result["source_file"]["read_attempted"] is False
    assert result["chosen_candidate"] is None
    assert result["safety"]["reads_files"] is False


def test_dolphin_preview_rejects_outside_root_and_user_profile_candidates_before_read(
    tmp_path,
    monkeypatch,
):
    outside_path = tmp_path.parent / "outside-dolphin-preview" / "GCPadNew.ini"
    outside_path.parent.mkdir(parents=True, exist_ok=True)
    outside_path.write_text("[GCPad1]\nButtons/A = `Outside`\n", encoding="utf-8")

    def fail_if_read(*args, **kwargs):
        raise AssertionError("Slice D must not read rejected candidates")

    monkeypatch.setattr(Path, "read_text", fail_if_read)

    result = preview_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
        additional_candidate_paths=[
            outside_path,
            Path("..") / outside_path.parent.name / "GCPadNew.ini",
            "~/Documents/Dolphin Emulator/Config/GCPadNew.ini",
            "Documents/Dolphin Emulator/Config/GCPadNew.ini",
        ],
    )

    assert result["status"] == "missing"
    assert result["source_file"]["read_attempted"] is False
    assert result["discovery"]["rejected_count"] >= 4
    assert result["safety"]["reads_files"] is False


def test_dolphin_preview_rejects_non_gcpadnew_candidate_before_read(
    tmp_path,
    monkeypatch,
):
    non_gcpad_path = tmp_path / "Emulators" / "Dolphin" / "User" / "Config" / "Other.ini"
    non_gcpad_path.parent.mkdir(parents=True)
    non_gcpad_path.write_text("[GCPad1]\nButtons/A = `Wrong File`\n", encoding="utf-8")

    def fail_if_read(*args, **kwargs):
        raise AssertionError("Slice D must not read non-GCPadNew candidates")

    monkeypatch.setattr(Path, "read_text", fail_if_read)

    result = preview_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
        additional_candidate_paths=[
            Path("Emulators") / "Dolphin" / "User" / "Config" / "Other.ini"
        ],
    )

    assert result["status"] == "invalid"
    assert result["available"] is False
    assert result["source_file"]["read_attempted"] is False
    assert "GCPadNew.ini" in result["warnings"][0]["reason"]
    assert result["safety"]["reads_files"] is False


def test_dolphin_preview_surfaces_invalid_section_and_key_warnings(tmp_path):
    _write_gcpad(tmp_path)

    invalid_section = preview_dolphin_controller_config_changes(
        tmp_path,
        {"Pad1": {"Buttons/A": "`Button 1`"}},
    )

    assert invalid_section["status"] == "invalid"
    assert invalid_section["proposal"]["status"] == "invalid"
    assert any(
        "Expected GCPad1 through GCPad4" in warning["reason"]
        for warning in invalid_section["proposal"]["warnings"]
    )
    assert invalid_section["diff"]["text"] == ""

    unsupported_key = preview_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"A": "`Button 1`"}},
    )

    assert unsupported_key["status"] == "no_changes"
    assert unsupported_key["proposal"]["status"] == "no_changes"
    assert any(
        "Unsupported Dolphin GCPad binding key" in warning["reason"]
        for warning in unsupported_key["proposal"]["warnings"]
    )


def test_dolphin_preview_no_change_returns_empty_diff(tmp_path):
    _write_gcpad(tmp_path)

    result = preview_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button A`"}},
    )

    assert result["status"] == "no_changes"
    assert result["proposal"]["change_summary"]["changed_key_count"] == 0
    assert result["diff"]["text"] == ""
    assert result["diff"]["has_text_changes"] is False
    assert result["diff"]["summary"] == {"added_lines": 0, "removed_lines": 0}


def test_dolphin_preview_preserves_parser_warnings(tmp_path):
    _write_gcpad(
        tmp_path,
        "[GCPad1]\n"
        "Buttons/A = `Button A`\n"
        "this line is malformed\n"
        "Buttons/B = `Button B`\n",
    )

    result = preview_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    assert any(
        "Malformed line" in warning["reason"]
        for warning in result["parse"]["warnings"]
    )
    assert any(
        warning.get("source") == "parser" and "Malformed line" in warning["reason"]
        for warning in result["warnings"]
    )
    assert any(
        warning.get("source") == "renderer" and "Malformed line" in warning["reason"]
        for warning in result["warnings"]
    )


def test_dolphin_preview_does_not_write_create_backup_or_apply(tmp_path, monkeypatch):
    _write_gcpad(tmp_path)

    def fail_if_write_or_create(*args, **kwargs):
        raise AssertionError("Slice D must not write files or create directories")

    monkeypatch.setattr(Path, "write_text", fail_if_write_or_create)
    monkeypatch.setattr(Path, "write_bytes", fail_if_write_or_create)
    monkeypatch.setattr(Path, "mkdir", fail_if_write_or_create)

    result = preview_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    assert result["status"] == "proposed"
    assert result["safety"]["writes_files"] is False
    assert result["safety"]["creates_directories"] is False
    assert result["safety"]["creates_backups"] is False
    assert result["safety"]["safe_for_apply"] is False


def test_dolphin_preview_source_has_no_forbidden_imports_or_mutation_paths():
    source_path = Path(dolphin_preview.__file__)
    source = source_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported_modules = set()
    forbidden_names = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.add(node.module)
        elif isinstance(node, ast.Name) and node.id in {"generate_configs", "LIVE_WRITE_DOMAIN_IDS"}:
            forbidden_names.add(node.id)
        elif isinstance(node, ast.Attribute) and node.attr in {
            "write_text",
            "write_bytes",
            "mkdir",
            "unlink",
            "generate_configs",
        }:
            forbidden_names.add(node.attr)

    assert imported_modules == {
        "__future__",
        "difflib",
        "hashlib",
        "pathlib",
        "typing",
        "dolphin_controller_config",
        "dolphin_controller_config_parser",
        "dolphin_controller_config_renderer",
    }
    assert not any("adapter" in module for module in imported_modules)
    assert not any("chuck" in module for module in imported_modules)
    assert not any("backup" in module for module in imported_modules)
    assert forbidden_names == set()
    assert "controls.json" not in source
    assert "gamepad_preferences.json" not in source
    assert "generate_configs(" not in source


def test_dolphin_preview_does_not_expand_live_write_domains(tmp_path):
    _write_gcpad(tmp_path)

    result = preview_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    assert result["status"] == "proposed"
    assert result["safety"]["live_write_authority"] == "none"
    assert result["safety"]["expands_live_write_domain_ids"] is False
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }
