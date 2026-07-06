import ast
import inspect
from pathlib import Path

import pytest

import backend.services.cemu_controller_config_preview as cemu_preview
from backend.services.cemu_controller_config_preview import preview_cemu_controller_config
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS


PROFILE_XML = """<?xml version="1.0" encoding="utf-8"?>
<controllerProfile name="Arcade P1">
  <type>Wii U GamePad</type>
  <api>XInput</api>
  <device>Arcade Encoder</device>
  <mappings>
    <button name="ButtonA">button_0</button>
  </mappings>
</controllerProfile>
"""


SETTINGS_XML = """<?xml version="1.0" encoding="utf-8"?>
<CemuConfig>
  <input>
    <controller id="0" profile="controllerProfiles/controller0.xml" />
  </input>
</CemuConfig>
"""


def test_profile_xml_is_discovered_read_parsed_and_returned(tmp_path):
    profile_path = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller0.xml"
    )
    profile_path.parent.mkdir(parents=True)
    profile_path.write_text(PROFILE_XML, encoding="utf-8")

    result = preview_cemu_controller_config(tmp_path)

    assert result["status"] == "preview_ready"
    assert result["emulator"] == "cemu"
    assert result["preview_kind"] == "cemu_controller_preview_v1"
    assert result["chosen_candidate"]["relative_path"] == (
        "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml"
    )
    assert result["parsed"]["status"] == "parsed"
    assert result["parsed"]["config_kind"] == "controller_profile_xml"
    assert result["parsed"]["profile"]["profile_name"] == "Arcade P1"
    assert result["parsed"]["mappings"][0]["name"] == "ButtonA"
    assert "environmental_proof" in result


def test_settings_xml_is_used_when_no_controller_profile_exists(tmp_path):
    settings_path = tmp_path / "LaunchBox" / "Emulators" / "Cemu" / "settings.xml"
    settings_path.parent.mkdir(parents=True)
    settings_path.write_text(SETTINGS_XML, encoding="utf-8")

    result = preview_cemu_controller_config(tmp_path)

    assert result["status"] == "preview_ready"
    assert result["chosen_candidate"]["relative_path"] == (
        "LaunchBox/Emulators/Cemu/settings.xml"
    )
    assert result["parsed"]["config_kind"] == "cemu_settings"
    assert result["parsed"]["profile_references"][0]["value"] == (
        "controllerProfiles/controller0.xml"
    )
    assert any(
        "Only Cemu settings.xml was found" in warning["reason"]
        for warning in result["warnings"]
    )


def test_missing_candidates_return_clear_no_candidate_status_and_warnings(tmp_path):
    result = preview_cemu_controller_config(tmp_path)

    assert result["status"] == "no_candidate"
    assert result["chosen_candidate"] is None
    assert result["parsed"] is None
    assert any(
        "No eligible Cemu controller profile or settings candidate" in warning["reason"]
        for warning in result["warnings"]
    )
    assert result["discovery"]["status"] == "missing"


def test_read_failure_returns_structured_warning_without_writing(tmp_path, monkeypatch):
    profile_path = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller0.xml"
    )
    profile_path.parent.mkdir(parents=True)
    profile_path.write_text(PROFILE_XML, encoding="utf-8")
    original_read_text = Path.read_text

    def fail_for_chosen_candidate(self, *args, **kwargs):
        if Path(self) == profile_path:
            raise PermissionError("simulated read failure")
        return original_read_text(self, *args, **kwargs)

    def fail_if_file_is_written(*args, **kwargs):
        raise AssertionError("Cemu preview must not write files")

    monkeypatch.setattr(Path, "read_text", fail_for_chosen_candidate)
    monkeypatch.setattr(Path, "write_text", fail_if_file_is_written)
    monkeypatch.setattr(Path, "write_bytes", fail_if_file_is_written)
    monkeypatch.setattr(Path, "mkdir", fail_if_file_is_written)

    result = preview_cemu_controller_config(tmp_path)

    assert result["status"] == "read_error"
    assert result["parsed"] is None
    assert any("PermissionError" in warning["reason"] for warning in result["warnings"])
    assert result["safety"]["writes_files"] is False


def test_malformed_xml_is_surfaced_as_parser_parse_error(tmp_path):
    profile_path = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller0.xml"
    )
    profile_path.parent.mkdir(parents=True)
    profile_path.write_text("<controllerProfile><button></controllerProfile>", encoding="utf-8")

    result = preview_cemu_controller_config(tmp_path)

    assert result["status"] == "parse_error"
    assert result["parsed"]["status"] == "parse_error"
    assert any("Malformed XML" in warning["reason"] for warning in result["warnings"])


def test_preview_reads_only_the_chosen_candidate(tmp_path, monkeypatch):
    chosen_path = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller0.xml"
    )
    unchosen_path = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller1.xml"
    )
    settings_path = tmp_path / "LaunchBox" / "Emulators" / "Cemu" / "settings.xml"
    chosen_path.parent.mkdir(parents=True)
    chosen_path.write_text(PROFILE_XML, encoding="utf-8")
    unchosen_path.write_text(PROFILE_XML.replace("Arcade P1", "Arcade P2"), encoding="utf-8")
    settings_path.write_text(SETTINGS_XML, encoding="utf-8")
    original_read_text = Path.read_text
    read_paths = []

    def track_reads(self, *args, **kwargs):
        read_paths.append(Path(self))
        return original_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", track_reads)

    result = preview_cemu_controller_config(tmp_path)

    assert result["status"] == "preview_ready"
    assert read_paths == [chosen_path]
    assert result["chosen_candidate"]["relative_path"] == (
        "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml"
    )


def test_environmental_proof_block_contains_stale_check_inputs(tmp_path):
    profile_path = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller0.xml"
    )
    profile_path.parent.mkdir(parents=True)
    profile_path.write_text(PROFILE_XML, encoding="utf-8")

    result = preview_cemu_controller_config(
        tmp_path,
        running_process_names=[],
    )
    proof = result["environmental_proof"]

    assert proof["proof_schema_version"] == "cemu_environmental_proof.v1"
    assert proof["proof_hash"]
    assert proof["discovery_summary"]["settings_xml_present"] is False
    assert proof["preflight"]["ready_for_future_apply"] is False
    assert proof["operator_rules"]["future_apply_requires_cemu_exe_dead"] is True


def test_environmental_proof_hash_is_deterministic(tmp_path):
    profile_path = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller0.xml"
    )
    profile_path.parent.mkdir(parents=True)
    profile_path.write_text(PROFILE_XML, encoding="utf-8")

    first = preview_cemu_controller_config(
        tmp_path,
        running_process_names=[],
    )
    second = preview_cemu_controller_config(
        tmp_path,
        running_process_names=[],
    )

    assert first["environmental_proof"]["proof_hash"] == second["environmental_proof"]["proof_hash"]


def test_parsed_combined_is_present_for_profile_preview_with_readable_settings(tmp_path):
    profile_path = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller0.xml"
    )
    settings_path = tmp_path / "LaunchBox" / "Emulators" / "Cemu" / "settings.xml"
    profile_path.parent.mkdir(parents=True)
    profile_path.write_text(PROFILE_XML, encoding="utf-8")
    settings_path.write_text(SETTINGS_XML, encoding="utf-8")

    result = preview_cemu_controller_config(
        tmp_path,
        running_process_names=[],
    )

    assert result["status"] == "preview_ready"
    assert result["parsed"]["config_kind"] == "controller_profile_xml"
    assert result["parsed_combined"]["parse_success"] is True
    assert result["parsed_combined"]["settings"]["config_kind"] == "cemu_settings"
    assert result["parsed_combined"]["profile_count"] == 1


def test_parsed_combined_is_absent_when_only_one_side_is_present(tmp_path):
    profile_path = (
        tmp_path
        / "profile_only"
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller0.xml"
    )
    profile_path.parent.mkdir(parents=True)
    profile_path.write_text(PROFILE_XML, encoding="utf-8")

    profile_only = preview_cemu_controller_config(
        tmp_path / "profile_only",
        running_process_names=[],
    )

    settings_path = (
        tmp_path
        / "settings_only"
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "settings.xml"
    )
    settings_path.parent.mkdir(parents=True)
    settings_path.write_text(SETTINGS_XML, encoding="utf-8")
    settings_only = preview_cemu_controller_config(
        tmp_path / "settings_only",
        running_process_names=[],
    )

    assert "parsed_combined" not in profile_only
    assert "parsed_combined" not in settings_only


def test_all_preview_warnings_include_source_code_and_reason(tmp_path):
    result = preview_cemu_controller_config(
        tmp_path,
        running_process_names=[],
    )

    assert result["warnings"]
    assert all(set(warning) == {"source", "code", "reason"} for warning in result["warnings"])


def test_legacy_inbound_warnings_are_mapped_to_legacy_code(tmp_path, monkeypatch):
    def fake_discovery(*args, **kwargs):
        return {
            "status": "missing",
            "emulator": "cemu",
            "candidates": [],
            "chosen_candidate": None,
            "warnings": ["legacy warning text"],
        }

    monkeypatch.setattr(cemu_preview, "find_cemu_controller_config_candidates", fake_discovery)

    result = preview_cemu_controller_config(
        tmp_path,
        running_process_names=[],
    )

    legacy_warning = next(
        warning for warning in result["warnings"] if warning["reason"] == "legacy warning text"
    )
    assert legacy_warning["source"] == "discovery"
    assert legacy_warning["code"] == "legacy"


def test_operator_rules_are_present_on_preview_payload(tmp_path):
    result = preview_cemu_controller_config(
        tmp_path,
        running_process_names=[],
    )

    assert result["operator_rules"] == {
        "future_apply_requires_cemu_exe_dead": True,
        "future_restore_requires_cemu_exe_dead": True,
        "launchbox_or_bigbox_may_remain_open_if_idle": True,
        "no_visible_game_session_is_not_sufficient": True,
    }


def test_preview_does_not_write_create_backups_or_mutate_xml(tmp_path, monkeypatch):
    profile_path = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller0.xml"
    )
    profile_path.parent.mkdir(parents=True)
    profile_path.write_text(PROFILE_XML, encoding="utf-8")
    before = profile_path.read_text(encoding="utf-8")

    def fail_if_file_is_written(*args, **kwargs):
        raise AssertionError("Cemu preview must not write files or create directories")

    monkeypatch.setattr(Path, "write_text", fail_if_file_is_written)
    monkeypatch.setattr(Path, "write_bytes", fail_if_file_is_written)
    monkeypatch.setattr(Path, "mkdir", fail_if_file_is_written)

    result = preview_cemu_controller_config(tmp_path)
    after = profile_path.read_text(encoding="utf-8")

    assert result["status"] == "preview_ready"
    assert after == before
    assert result["safety"]["writes_files"] is False
    assert result["safety"]["creates_backups"] is False
    assert result["safety"]["mutates_xml"] is False


def test_preview_source_does_not_serialize_xml():
    source = inspect.getsource(cemu_preview)

    assert "ElementTree" not in source
    assert ".write(" not in source
    assert "tostring" not in source
    assert "dump(" not in source


def test_preview_has_no_forbidden_coupling_routes_or_frontend_references():
    source = inspect.getsource(cemu_preview)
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

    assert imported_modules == {
        "__future__",
        "pathlib",
        "typing",
        "cemu_controller_config",
        "cemu_controller_config_parser",
        "cemu_environmental_proof",
    }
    assert class_names == []
    assert "chuck" not in source.casefold()
    assert "controls.json" not in source
    assert "gamepad_preferences.json" not in source
    assert "generate-configs" not in source
    assert "generate_configs" not in source
    assert "Configure All" not in source
    assert "configure_all" not in source
    assert "backend.services.adapters" not in source
    assert "backend.services.backup" not in source
    assert "backend.routers.config_ops" not in source
    assert "frontend" not in source.casefold()
    assert "frontend/dist" not in source.casefold()
    assert "APIRouter" not in source
    assert "FastAPI" not in source
    assert "subprocess" not in source
    assert "shell=True" not in source
    assert ".write_text" not in source
    assert ".write_bytes" not in source
    assert ".mkdir" not in source
    assert ".unlink" not in source
    assert ".rmdir" not in source
    assert "apply_cemu" not in source
    assert "backup_cemu" not in source
    assert "restore_cemu" not in source


def test_live_write_domains_remain_retroarch_only(tmp_path):
    result = preview_cemu_controller_config(tmp_path)

    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }
    assert result["safety"]["live_write_authority"] == "none"
    assert result["provenance"]["live_write_authority"] == "none"


def test_preview_returns_required_safety_and_provenance(tmp_path):
    result = preview_cemu_controller_config(tmp_path)

    assert result["safety"] == {
        "read_only": True,
        "reads_files": True,
        "writes_files": False,
        "creates_directories": False,
        "creates_backups": False,
        "mutates_xml": False,
        "live_write_authority": "none",
    }
    assert result["provenance"] == {
        "generated_by": "cemu_controller_config_preview_v1",
        "discovery_source": "cemu_controller_config_discovery_v1",
        "parser_source": "cemu_controller_config_parser_v1",
        "preview_scope": "read_only_file_preview",
        "live_write_authority": "none",
    }


def test_preview_code_remains_boring_explicit_and_audit_ready():
    source = inspect.getsource(cemu_preview)

    assert "preview_cemu_controller_config" in source
    assert "_read_chosen_candidate_text" in source
    assert "_parse_chosen_candidate" in source
    assert "_preview_payload" in source
    assert "PreviewFramework" not in source
    assert "getattr(" not in source
    assert "setattr(" not in source
