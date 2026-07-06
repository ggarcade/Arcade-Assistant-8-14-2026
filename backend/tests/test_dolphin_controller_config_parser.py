import ast
import inspect
from pathlib import Path

import pytest

import backend.services.dolphin_controller_config_parser as dolphin_parser
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS
from backend.services.dolphin_controller_config_parser import (
    parse_dolphin_controller_config_text,
)


SIMPLE_GCPAD1_CONFIG = (
    "[GCPad1]\n"
    "Buttons/A = `Button A`\n"
    "Buttons/B = `Button B`\n"
    "Buttons/Start = `Button Start`\n"
    "D-Pad/Up = `Pad N`\n"
    "Main Stick/Up = `Left Y+`\n"
)


def test_dolphin_parser_parses_gcpad_sections():
    result = parse_dolphin_controller_config_text(SIMPLE_GCPAD1_CONFIG)

    assert result["status"] == "parsed"
    assert result["emulator"] == "dolphin"
    assert result["config_type"] == "gcpadnew_ini"
    assert result["section_order"] == ["GCPad1"]

    gcpad1 = result["sections"]["GCPad1"]
    assert gcpad1["section"] == "GCPad1"
    assert gcpad1["player_index"] == 1
    assert gcpad1["bindings"]["Buttons/A"] == "`Button A`"
    assert gcpad1["bindings"]["Buttons/B"] == "`Button B`"
    assert gcpad1["bindings"]["Buttons/Start"] == "`Button Start`"
    assert gcpad1["bindings"]["D-Pad/Up"] == "`Pad N`"
    assert gcpad1["bindings"]["Main Stick/Up"] == "`Left Y+`"
    assert gcpad1["unknown_keys"] == {}
    assert gcpad1["empty_keys"] == []
    assert result["warnings"] == []


def test_dolphin_parser_parses_multiple_sections_in_deterministic_order():
    multi_section_config = (
        "[GCPad1]\n"
        "Buttons/A = `Button A`\n"
        "[GCPad2]\n"
        "Buttons/A = `Button 2A`\n"
        "[GCPad3]\n"
        "Buttons/A = `Button 3A`\n"
        "[GCPad4]\n"
        "Buttons/A = `Button 4A`\n"
    )

    result = parse_dolphin_controller_config_text(multi_section_config)

    assert result["section_order"] == ["GCPad1", "GCPad2", "GCPad3", "GCPad4"]
    assert result["sections"]["GCPad1"]["player_index"] == 1
    assert result["sections"]["GCPad2"]["player_index"] == 2
    assert result["sections"]["GCPad3"]["player_index"] == 3
    assert result["sections"]["GCPad4"]["player_index"] == 4
    assert (
        result["sections"]["GCPad2"]["bindings"]["Buttons/A"] == "`Button 2A`"
    )


def test_dolphin_parser_preserves_unknown_keys():
    config_with_unknown_keys = (
        "[GCPad1]\n"
        "Buttons/A = `Button A`\n"
        "Some/Future/Key = `Custom Value`\n"
        "Profile = MyProfile\n"
    )

    result = parse_dolphin_controller_config_text(config_with_unknown_keys)

    gcpad1 = result["sections"]["GCPad1"]
    assert gcpad1["bindings"] == {"Buttons/A": "`Button A`"}
    assert gcpad1["unknown_keys"] == {
        "Some/Future/Key": "`Custom Value`",
        "Profile": "MyProfile",
    }


def test_dolphin_parser_preserves_empty_bindings():
    config_with_empty_bindings = (
        "[GCPad1]\n"
        "Buttons/A = `Button A`\n"
        "Buttons/B = \n"
        "Buttons/X =\n"
        "Profile =\n"
    )

    result = parse_dolphin_controller_config_text(config_with_empty_bindings)

    gcpad1 = result["sections"]["GCPad1"]
    assert gcpad1["bindings"]["Buttons/A"] == "`Button A`"
    assert gcpad1["bindings"]["Buttons/B"] == ""
    assert gcpad1["bindings"]["Buttons/X"] == ""
    assert gcpad1["unknown_keys"]["Profile"] == ""
    assert gcpad1["empty_keys"] == ["Buttons/B", "Buttons/X", "Profile"]


def test_dolphin_parser_reports_malformed_lines_without_crashing():
    malformed_config = (
        "[GCPad1]\n"
        "Buttons/A = `Button A`\n"
        "this line is malformed\n"
        "= no_key\n"
        "[]\n"
        "Buttons/B = `Button B`\n"
    )

    result = parse_dolphin_controller_config_text(malformed_config)

    # The good bindings before and after the malformed lines are still parsed.
    assert result["sections"]["GCPad1"]["bindings"]["Buttons/A"] == "`Button A`"
    assert result["sections"]["GCPad1"]["bindings"]["Buttons/B"] == "`Button B`"

    warning_reasons = [warning["reason"] for warning in result["warnings"]]
    assert any("Malformed line" in reason for reason in warning_reasons)
    assert any("Missing key" in reason for reason in warning_reasons)
    assert any("Empty section header" in reason for reason in warning_reasons)
    for warning in result["warnings"]:
        assert isinstance(warning["line_number"], int)
        assert isinstance(warning["raw_line"], str)


def test_dolphin_parser_reports_key_value_before_any_section_as_warning():
    config_with_orphan_kv = (
        "Buttons/A = `Button A`\n"
        "[GCPad1]\n"
        "Buttons/B = `Button B`\n"
    )

    result = parse_dolphin_controller_config_text(config_with_orphan_kv)

    assert result["section_order"] == ["GCPad1"]
    assert result["sections"]["GCPad1"]["bindings"] == {"Buttons/B": "`Button B`"}
    assert any(
        "outside of any section" in warning["reason"]
        for warning in result["warnings"]
    )


def test_dolphin_parser_returns_empty_status_for_blank_input():
    result = parse_dolphin_controller_config_text("")

    assert result["status"] == "empty"
    assert result["sections"] == {}
    assert result["section_order"] == []
    assert result["warnings"] == []
    assert result["header_lines"] == []


def test_dolphin_parser_rejects_non_string_input():
    with pytest.raises(TypeError) as exc_info:
        parse_dolphin_controller_config_text(123)  # type: ignore[arg-type]
    assert "requires a string input" in str(exc_info.value)

    with pytest.raises(TypeError):
        parse_dolphin_controller_config_text(None)  # type: ignore[arg-type]

    with pytest.raises(TypeError):
        parse_dolphin_controller_config_text(b"[GCPad1]\n")  # type: ignore[arg-type]


def test_dolphin_parser_preserves_raw_lines_and_header_lines_for_future_diff():
    config_with_comments_and_blanks = (
        "# Generated by Dolphin\n"
        "\n"
        "[GCPad1]\n"
        "; controller for player 1\n"
        "Buttons/A = `Button A`\n"
        "\n"
        "Buttons/B = `Button B`\n"
    )

    result = parse_dolphin_controller_config_text(config_with_comments_and_blanks)

    assert result["header_lines"] == ["# Generated by Dolphin", ""]
    gcpad1 = result["sections"]["GCPad1"]
    assert gcpad1["header_line"] == "[GCPad1]"
    assert gcpad1["raw_lines"] == [
        "; controller for player 1",
        "Buttons/A = `Button A`",
        "",
        "Buttons/B = `Button B`",
    ]


def test_dolphin_parser_does_not_read_or_write_files(monkeypatch):
    def fail_if_filesystem_is_touched(*args, **kwargs):
        raise AssertionError("Dolphin parser must not touch the filesystem")

    monkeypatch.setattr("builtins.open", fail_if_filesystem_is_touched)
    monkeypatch.setattr(Path, "read_text", fail_if_filesystem_is_touched)
    monkeypatch.setattr(Path, "read_bytes", fail_if_filesystem_is_touched)
    monkeypatch.setattr(Path, "write_text", fail_if_filesystem_is_touched)
    monkeypatch.setattr(Path, "write_bytes", fail_if_filesystem_is_touched)
    monkeypatch.setattr(Path, "mkdir", fail_if_filesystem_is_touched)

    result = parse_dolphin_controller_config_text(SIMPLE_GCPAD1_CONFIG)

    assert result["status"] == "parsed"


def test_dolphin_parser_does_not_import_adapters_or_generate_configs():
    source = inspect.getsource(dolphin_parser)
    tree = ast.parse(source)
    imported_modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.add(node.module)

    assert imported_modules == {"__future__", "re", "typing"}


def test_dolphin_parser_does_not_expand_live_write_domains():
    result = parse_dolphin_controller_config_text(SIMPLE_GCPAD1_CONFIG)

    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }
    assert result["safety"]["live_write_authority"] == "none"
    assert result["safety"]["safe_for_apply"] is False


def test_dolphin_parser_returns_read_only_safety_metadata():
    result = parse_dolphin_controller_config_text(SIMPLE_GCPAD1_CONFIG)

    assert result["safety"] == {
        "read_only": True,
        "parses_text_only": True,
        "file_io": False,
        "live_write_authority": "none",
        "safe_for_apply": False,
        "creates_directories": False,
        "writes_files": False,
        "calls_emulator_adapters": False,
        "calls_generate_configs": False,
        "reads_chuck_controls_json": False,
    }
    assert result["provenance"]["generated_by"] == (
        "dolphin_controller_config_parser_v1"
    )
    assert result["provenance"]["source"] == "static_text_input"
    assert any(
        "Unknown keys are preserved" in note
        for note in result["provenance"]["notes"]
    )
