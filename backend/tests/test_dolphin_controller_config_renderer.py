import ast
import copy
import inspect
from pathlib import Path

from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS
import backend.services.dolphin_controller_config_renderer as dolphin_renderer
from backend.services.dolphin_controller_config_parser import (
    parse_dolphin_controller_config_text,
)
from backend.services.dolphin_controller_config_renderer import (
    build_dolphin_controller_config_proposal,
)


BASE_GCPAD_CONFIG = (
    "# Dolphin controller config\n"
    "\n"
    "[GCPad1]\n"
    "; player one\n"
    "Buttons/A = `Button A`\n"
    "Buttons/B = `Button B`\n"
    "Profile = Arcade\n"
    "Buttons/X =\n"
)


def _parsed_config(text=BASE_GCPAD_CONFIG):
    return parse_dolphin_controller_config_text(text)


def test_dolphin_renderer_generates_proposed_gcpadnew_text_from_parsed_config():
    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    assert result["status"] == "proposed"
    assert result["emulator"] == "dolphin"
    assert result["config_type"] == "gcpadnew_ini"
    assert result["proposed_text"] == (
        "# Dolphin controller config\n"
        "\n"
        "[GCPad1]\n"
        "; player one\n"
        "Buttons/A = `Button 1`\n"
        "Buttons/B = `Button B`\n"
        "Profile = Arcade\n"
        "Buttons/X =\n"
    )


def test_dolphin_renderer_updates_known_gcpad_binding():
    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"GCPad1": {"Buttons/B": "`Button South`"}},
    )

    assert result["changes"] == [
        {
            "section": "GCPad1",
            "key": "Buttons/B",
            "old_value": "`Button B`",
            "new_value": "`Button South`",
        }
    ]
    assert result["change_summary"] == {
        "changed_sections": ["GCPad1"],
        "changed_keys": [{"section": "GCPad1", "key": "Buttons/B"}],
        "changed_key_count": 1,
    }
    assert "Buttons/B = `Button South`" in result["proposed_text"]


def test_dolphin_renderer_updates_multiple_sections_deterministically():
    parsed = _parsed_config(
        "[GCPad1]\n"
        "Buttons/B = `P1 B`\n"
        "[GCPad2]\n"
        "Buttons/B = `P2 B`\n"
    )

    result = build_dolphin_controller_config_proposal(
        parsed,
        {
            "GCPad2": {"Buttons/A": "`P2 A`", "Buttons/B": "`P2 South`"},
            "GCPad1": {"Buttons/A": "`P1 A`", "Buttons/B": "`P1 South`"},
        },
    )

    assert result["section_order"] == ["GCPad1", "GCPad2"]
    assert result["change_summary"]["changed_sections"] == ["GCPad1", "GCPad2"]
    assert result["changes"] == [
        {
            "section": "GCPad1",
            "key": "Buttons/B",
            "old_value": "`P1 B`",
            "new_value": "`P1 South`",
        },
        {
            "section": "GCPad1",
            "key": "Buttons/A",
            "old_value": None,
            "new_value": "`P1 A`",
        },
        {
            "section": "GCPad2",
            "key": "Buttons/B",
            "old_value": "`P2 B`",
            "new_value": "`P2 South`",
        },
        {
            "section": "GCPad2",
            "key": "Buttons/A",
            "old_value": None,
            "new_value": "`P2 A`",
        },
    ]


def test_dolphin_renderer_preserves_unknown_keys():
    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    assert "Profile = Arcade" in result["proposed_text"]


def test_dolphin_renderer_preserves_empty_bindings_when_untouched():
    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    assert "Buttons/X =\n" in result["proposed_text"]
    assert not any(change["key"] == "Buttons/X" for change in result["changes"])


def test_dolphin_renderer_preserves_header_lines_and_section_order():
    parsed = _parsed_config(
        "# header one\n"
        "; header two\n"
        "[GCPad2]\n"
        "Buttons/A = `P2 A`\n"
        "[GCPad1]\n"
        "Buttons/A = `P1 A`\n"
    )

    result = build_dolphin_controller_config_proposal(
        parsed,
        {"GCPad1": {"Buttons/A": "`P1 New`"}},
    )

    assert result["section_order"] == ["GCPad2", "GCPad1"]
    assert result["proposed_text"].startswith("# header one\n; header two\n[GCPad2]\n")
    assert result["proposed_text"].index("[GCPad2]") < result["proposed_text"].index("[GCPad1]")


def test_dolphin_renderer_reports_unsupported_binding_keys():
    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"GCPad1": {"A": "`Button A`", "Buttons/A": "`Button 1`"}},
    )

    assert result["status"] == "proposed"
    assert any(
        warning["section"] == "GCPad1"
        and warning["key"] == "A"
        and "Unsupported Dolphin GCPad binding key" in warning["reason"]
        for warning in result["warnings"]
    )
    assert all(change["key"] != "A" for change in result["changes"])


def test_dolphin_renderer_rejects_invalid_section_names():
    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"Pad1": {"Buttons/A": "`Button A`"}},
    )

    assert result["status"] == "invalid"
    assert result["proposed_text"] == ""
    assert result["changes"] == []
    assert any("Expected GCPad1 through GCPad4" in warning["reason"] for warning in result["warnings"])


def test_dolphin_renderer_handles_no_requested_changes_cleanly():
    result = build_dolphin_controller_config_proposal(_parsed_config(), {})

    assert result["status"] == "no_changes"
    assert result["changes"] == []
    assert result["change_summary"]["changed_key_count"] == 0
    assert result["proposed_text"] == BASE_GCPAD_CONFIG


def test_dolphin_renderer_rejects_invalid_parsed_config_clearly():
    result = build_dolphin_controller_config_proposal(
        {"emulator": "dolphin", "config_type": "not_gcpad"},
        {"GCPad1": {"Buttons/A": "`Button A`"}},
    )

    assert result["status"] == "invalid"
    assert result["proposed_text"] == ""
    assert any("not a Dolphin GCPadNew.ini parse result" in warning["reason"] for warning in result["warnings"])


def test_dolphin_renderer_does_not_mutate_parsed_input():
    parsed = _parsed_config()
    before = copy.deepcopy(parsed)

    build_dolphin_controller_config_proposal(
        parsed,
        {"GCPad1": {"Buttons/A": "`Button 1`", "Buttons/Y": "`Button Y`"}},
    )

    assert parsed == before


def test_dolphin_renderer_does_not_read_or_write_files(monkeypatch):
    def fail_if_filesystem_is_touched(*args, **kwargs):
        raise AssertionError("Dolphin renderer must not touch the filesystem")

    monkeypatch.setattr("builtins.open", fail_if_filesystem_is_touched)
    monkeypatch.setattr(Path, "read_text", fail_if_filesystem_is_touched)
    monkeypatch.setattr(Path, "read_bytes", fail_if_filesystem_is_touched)
    monkeypatch.setattr(Path, "write_text", fail_if_filesystem_is_touched)
    monkeypatch.setattr(Path, "write_bytes", fail_if_filesystem_is_touched)
    monkeypatch.setattr(Path, "mkdir", fail_if_filesystem_is_touched)

    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    assert result["status"] == "proposed"


def test_dolphin_renderer_does_not_import_adapters_or_generate_configs():
    source = inspect.getsource(dolphin_renderer)
    tree = ast.parse(source)
    imported_modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.add(node.module)

    assert imported_modules == {
        "__future__",
        "typing",
        "dolphin_controller_config_parser",
    }
    assert "config/mappings/controls.json" not in source


def test_dolphin_renderer_does_not_expand_live_write_domains():
    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }
    assert result["safety"]["live_write_authority"] == "none"
    assert result["safety"]["safe_for_apply"] is False


def test_dolphin_renderer_returns_read_only_safety_metadata():
    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    assert result["safety"] == {
        "read_only": True,
        "renders_text_only": True,
        "file_io": False,
        "writes_files": False,
        "creates_directories": False,
        "live_write_authority": "none",
        "safe_for_apply": False,
        "byte_exact_reconstruction": False,
        "calls_emulator_adapters": False,
        "calls_generate_configs": False,
        "reads_chuck_controls_json": False,
    }
    assert result["provenance"]["generated_by"] == (
        "dolphin_controller_config_renderer_v1"
    )
    assert any(
        "does not claim byte-exact reconstruction" in note
        for note in result["provenance"]["notes"]
    )
