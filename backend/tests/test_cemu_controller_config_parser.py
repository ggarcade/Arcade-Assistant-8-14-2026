import ast
import inspect
from pathlib import Path

import pytest

import backend.services.cemu_controller_config_parser as cemu_parser
from backend.services.cemu_controller_config_parser import (
    parse_cemu_controller_config_texts,
    parse_cemu_controller_profile_xml,
    parse_cemu_controller_profile_xml_text,
    parse_cemu_settings_xml,
    parse_cemu_settings_xml_text,
)
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS


CONTROLLER_PROFILE_XML = """<?xml version="1.0" encoding="utf-8"?>
<controllerProfile name="Arcade P1" uuid="profile-uuid-1" playerIndex="0">
  <type>Wii U GamePad</type>
  <api>XInput</api>
  <device>Arcade Encoder</device>
  <mappings>
    <button name="ButtonA">button_0</button>
    <button name="ButtonB" value="button_1" />
    <axis name="LeftStickX" input="axis_0" deadzone="0.20" />
    <motion name="Gyro" input="motion_0" />
  </mappings>
  <deadzone>0.15</deadzone>
  <futureControllerMapping enabled="yes">
    <childSetting>kept for audit</childSetting>
  </futureControllerMapping>
</controllerProfile>
"""


SETTINGS_XML = """<?xml version="1.0" encoding="utf-8"?>
<CemuConfig>
  <input>
    <controller id="0" profile="controllerProfiles/controller0.xml">
      <api>XInput</api>
      <backend>SDLController</backend>
      <device>Arcade Encoder</device>
      <experimentalControllerNode foo="bar">kept for audit</experimentalControllerNode>
    </controller>
    <defaultControllerProfile>controllerProfiles/controller1.xml</defaultControllerProfile>
  </input>
  <graphics>
    <fullscreen>true</fullscreen>
  </graphics>
</CemuConfig>
"""


def test_settings_xml_valid_text_parses_successfully():
    result = parse_cemu_settings_xml_text(SETTINGS_XML)

    assert result["parse_success"] is True
    assert result["status"] == "parsed"
    assert result["emulator"] == "cemu"
    assert result["config_kind"] == "cemu_settings"
    assert result["parser_schema_version"] == "cemu_controller_parser.v1"
    assert result["root_tag"] == "CemuConfig"
    assert result["parse_error"] is None
    assert result["raw_text_preserved"] is True
    assert result["warnings"] == []

    reference_values = {
        reference["value"] for reference in result["profile_references"]
    }
    assert reference_values == {
        "controllerProfiles/controller0.xml",
        "controllerProfiles/controller1.xml",
    }
    assert any(section["tag"] == "input" for section in result["input_sections"])
    assert any(section["tag"] == "controller" for section in result["input_sections"])
    assert any(node["tag"] == "backend" for node in result["backend_nodes"])
    assert any(node["tag"] == "api" for node in result["relevant_settings"])


def test_malformed_settings_xml_returns_parse_error_without_raising():
    result = parse_cemu_settings_xml_text("<CemuConfig><input></CemuConfig>")

    assert result["parse_success"] is False
    assert result["status"] == "parse_error"
    assert result["root_tag"] is None
    assert "Malformed XML" in result["parse_error"]
    assert result["warnings"][0]["source"] == "settings.xml"
    assert result["warnings"][0]["code"] == "parse_error"
    assert result["safety"]["read_only"] is True


def test_controller_profile_xml_valid_text_parses_successfully():
    result = parse_cemu_controller_profile_xml_text(
        CONTROLLER_PROFILE_XML,
        profile_name="controller0.xml",
    )

    assert result["parse_success"] is True
    assert result["status"] == "parsed"
    assert result["emulator"] == "cemu"
    assert result["config_kind"] == "controller_profile_xml"
    assert result["root_tag"] == "controllerProfile"
    assert result["profile_name"] == "Arcade P1"
    assert result["player_index"] == "0"
    assert result["raw_text_preserved"] is True
    assert result["warnings"] == []

    assert result["profile"] == {
        "profile_name": "Arcade P1",
        "controller_name": None,
        "controller_type": "Wii U GamePad",
        "controller_mode": None,
        "input_api": "XInput",
        "input_device": "Arcade Encoder",
        "player_index": "0",
    }
    identifier_values = {
        identifier["value"] for identifier in result["profile_identifiers"]
    }
    assert {"Arcade P1", "profile-uuid-1"}.issubset(identifier_values)

    mapping_names = {mapping["name"]: mapping for mapping in result["mappings"]}
    assert mapping_names["ButtonA"]["mapping_type"] == "button"
    assert mapping_names["ButtonA"]["value"] == "button_0"
    assert mapping_names["ButtonB"]["value"] == "button_1"
    assert mapping_names["LeftStickX"]["mapping_type"] == "axis"
    assert mapping_names["LeftStickX"]["attributes"]["deadzone"] == "0.20"
    assert mapping_names["Gyro"]["mapping_type"] == "motion"
    assert result["button_mappings"]
    assert result["axis_mappings"]
    assert result["motion_mappings"]
    assert result["deadzone_fields"]


def test_malformed_controller_profile_xml_returns_parse_error_without_raising():
    result = parse_cemu_controller_profile_xml_text(
        "<controllerProfile><button></controllerProfile>",
        profile_name="controller0.xml",
    )

    assert result["parse_success"] is False
    assert result["status"] == "parse_error"
    assert result["profile_name"] == "controller0.xml"
    assert result["root_tag"] is None
    assert "Malformed XML" in result["parse_error"]
    assert result["warnings"][0]["source"] == "profile:controller0.xml"
    assert result["warnings"][0]["code"] == "parse_error"


def test_parser_extracts_obvious_profile_and_mapping_fields_from_wrappers():
    profile_result = parse_cemu_controller_profile_xml(CONTROLLER_PROFILE_XML)
    settings_result = parse_cemu_settings_xml(SETTINGS_XML)

    assert profile_result["parse_success"] is True
    assert profile_result["profile"]["controller_type"] == "Wii U GamePad"
    assert profile_result["profile"]["input_api"] == "XInput"
    assert profile_result["profile"]["input_device"] == "Arcade Encoder"
    assert {mapping["mapping_type"] for mapping in profile_result["mappings"]} >= {
        "button",
        "axis",
        "motion",
    }
    assert settings_result["parse_success"] is True
    assert settings_result["profile_references"]


def test_unknown_controller_related_nodes_are_preserved_for_audit():
    profile_result = parse_cemu_controller_profile_xml_text(CONTROLLER_PROFILE_XML)
    profile_unknown = {
        field["path"]: field for field in profile_result["unknown_fields"]
    }
    assert "controllerProfile/futureControllerMapping" in profile_unknown
    assert profile_unknown["controllerProfile/futureControllerMapping"]["attributes"] == {
        "enabled": "yes"
    }
    assert "controllerProfile/futureControllerMapping/childSetting" in profile_unknown
    assert profile_result["unsupported_mapping_nodes"] == profile_result["unknown_fields"]

    settings_result = parse_cemu_settings_xml_text(SETTINGS_XML)
    settings_unknown = {
        field["path"]: field for field in settings_result["unknown_fields"]
    }
    assert "CemuConfig/input/controller/experimentalControllerNode" in settings_unknown
    assert "CemuConfig/input/defaultControllerProfile" in settings_unknown
    related_paths = {
        field["path"] for field in settings_result["unsupported_controller_related_nodes"]
    }
    assert "CemuConfig/input/controller/experimentalControllerNode" in related_paths
    assert "CemuConfig/graphics" in settings_unknown


def test_combined_parser_aggregates_settings_and_multiple_profiles():
    result = parse_cemu_controller_config_texts(
        SETTINGS_XML,
        {
            "controller1.xml": CONTROLLER_PROFILE_XML.replace("Arcade P1", "Arcade P2"),
            "controller0.xml": CONTROLLER_PROFILE_XML,
        },
    )

    assert result["parse_success"] is True
    assert result["status"] == "parsed"
    assert result["parser_schema_version"] == "cemu_controller_parser.v1"
    assert result["settings"]["parse_success"] is True
    assert result["profile_count"] == 2
    assert [profile["profile_name"] for profile in result["profiles"]] == [
        "Arcade P1",
        "Arcade P2",
    ]
    assert result["warnings"] == []
    assert result["safety"]["parses_text_only"] is True


def test_combined_parser_fails_if_any_profile_fails_and_keeps_warning_source():
    result = parse_cemu_controller_config_texts(
        SETTINGS_XML,
        {
            "controller0.xml": CONTROLLER_PROFILE_XML,
            "controller1.xml": "<controllerProfile><button></controllerProfile>",
        },
    )

    assert result["parse_success"] is False
    assert result["status"] == "partial_or_failed"
    assert result["profile_count"] == 2
    assert any(profile["parse_success"] is False for profile in result["profiles"])
    assert any(
        warning["source"] == "profile:controller1.xml"
        and warning["code"] == "parse_error"
        for warning in result["warnings"]
    )


def test_parser_warnings_include_source_identifiers_for_missing_sections():
    settings_without_input = "<CemuConfig><graphics /></CemuConfig>"
    profile_without_mappings = "<controllerProfile name=\"Arcade P1\"><type>Pro</type></controllerProfile>"

    result = parse_cemu_controller_config_texts(
        settings_without_input,
        {"controller0.xml": profile_without_mappings},
    )

    assert result["parse_success"] is True
    assert {
        (warning["source"], warning["code"])
        for warning in result["warnings"]
    } == {
        ("settings.xml", "missing_input_sections"),
        ("settings.xml", "missing_profile_references"),
        ("profile:Arcade P1", "missing_mappings"),
    }


def test_parser_is_text_only_and_does_not_read_files_from_disk(monkeypatch):
    def fail_if_filesystem_is_read(*args, **kwargs):
        raise AssertionError("Cemu parser must not read files from disk")

    monkeypatch.setattr("builtins.open", fail_if_filesystem_is_read)
    monkeypatch.setattr(Path, "read_text", fail_if_filesystem_is_read)
    monkeypatch.setattr(Path, "read_bytes", fail_if_filesystem_is_read)

    assert parse_cemu_controller_profile_xml_text(CONTROLLER_PROFILE_XML)["parse_success"] is True
    assert parse_cemu_settings_xml_text(SETTINGS_XML)["parse_success"] is True
    combined = parse_cemu_controller_config_texts(
        SETTINGS_XML,
        {"controller0.xml": CONTROLLER_PROFILE_XML},
    )
    assert combined["parse_success"] is True


def test_parser_does_not_write_files_or_create_directories(monkeypatch):
    def fail_if_filesystem_is_written(*args, **kwargs):
        raise AssertionError("Cemu parser must not write files or create directories")

    monkeypatch.setattr("builtins.open", fail_if_filesystem_is_written)
    monkeypatch.setattr(Path, "write_text", fail_if_filesystem_is_written)
    monkeypatch.setattr(Path, "write_bytes", fail_if_filesystem_is_written)
    monkeypatch.setattr(Path, "mkdir", fail_if_filesystem_is_written)
    monkeypatch.setattr(Path, "unlink", fail_if_filesystem_is_written)
    monkeypatch.setattr(Path, "rmdir", fail_if_filesystem_is_written)

    result = parse_cemu_controller_profile_xml_text(CONTROLLER_PROFILE_XML)

    assert result["parse_success"] is True
    assert result["safety"]["writes_files"] is False
    assert result["safety"]["creates_directories"] is False
    assert result["safety"]["deletes_files"] is False
    assert result["safety"]["creates_backups"] is False


def test_parser_rejects_non_string_input_clearly():
    with pytest.raises(TypeError) as profile_error:
        parse_cemu_controller_profile_xml_text(123)  # type: ignore[arg-type]
    assert "requires XML content as a string" in str(profile_error.value)

    with pytest.raises(TypeError) as settings_error:
        parse_cemu_settings_xml_text(None)  # type: ignore[arg-type]
    assert "requires XML content as a string" in str(settings_error.value)

    with pytest.raises(TypeError) as combined_error:
        parse_cemu_controller_config_texts(SETTINGS_XML, [])  # type: ignore[arg-type]
    assert "profile_xml_texts must be a dictionary" in str(combined_error.value)


def test_parser_has_no_forbidden_coupling_routes_or_filesystem_calls():
    source = inspect.getsource(cemu_parser)
    tree = ast.parse(source)
    imported_modules = set()
    class_names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.add(node.module)
        elif isinstance(node, ast.ClassDef):
            class_names.append(node.name)

    assert imported_modules == {"__future__", "typing", "xml.etree.ElementTree"}
    assert class_names == []
    assert "Dolphin" not in source
    assert "RetroArch" not in source
    assert "Chuck" not in source
    assert "controls.json" not in source
    assert "gamepad_preferences.json" not in source
    assert "generate-configs" not in source
    assert "generate_configs" not in source
    assert "backend.services.backup" not in source
    assert "backend.routers.config_ops" not in source
    assert "backend.services.adapters" not in source
    assert "APIRouter" not in source
    assert "FastAPI" not in source
    assert "frontend" not in source.casefold()
    assert "subprocess" not in source
    assert "shell=True" not in source
    assert "open(" not in source
    assert ".read_text" not in source
    assert ".read_bytes" not in source
    assert ".write_text" not in source
    assert ".write_bytes" not in source
    assert ".mkdir" not in source
    assert ".unlink" not in source
    assert ".rmdir" not in source


def test_parser_keeps_live_write_domains_unchanged():
    result = parse_cemu_settings_xml_text(SETTINGS_XML)

    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }
    assert result["safety"]["live_write_authority"] == "none"
    assert result["provenance"]["live_write_authority"] == "none"


def test_parser_returns_required_safety_and_provenance_metadata():
    result = parse_cemu_controller_profile_xml_text(CONTROLLER_PROFILE_XML)

    assert result["safety"] == {
        "read_only": True,
        "parses_text_only": True,
        "reads_files": False,
        "writes_files": False,
        "creates_directories": False,
        "deletes_files": False,
        "creates_backups": False,
        "appends_audit_log": False,
        "mutates_xml": False,
        "renders_xml": False,
        "generates_diffs": False,
        "launches_cemu": False,
        "launches_launchbox": False,
        "loads_plugins": False,
        "live_write_authority": "none",
    }
    assert result["provenance"] == {
        "generated_by": "cemu_controller_config_parser_v1",
        "parser_schema_version": "cemu_controller_parser.v1",
        "parser_scope": "xml_text_only",
        "live_config_syntax": "parsed_for_read_only_summary",
        "live_write_authority": "none",
    }


def test_parser_uses_boring_cemu_specific_helpers():
    source = inspect.getsource(cemu_parser)

    assert "lxml" not in source
    assert "BeautifulSoup" not in source
    assert "xmltodict" not in source
    assert "eval(" not in source
    assert "exec(" not in source
    assert "parse_cemu_controller_profile_xml_text" in source
    assert "parse_cemu_settings_xml_text" in source
    assert "parse_cemu_controller_config_texts" in source
    assert "_controller_profile_summary" in source
    assert "_settings_profile_references" in source
