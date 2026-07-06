import ast
import inspect
from pathlib import Path

import backend.services.cemu_controller_config as cemu_controller_config
from backend.services.cemu_controller_config import (
    discover_cemu_controller_environment,
    find_cemu_controller_config_candidates,
)
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS


def _candidate_by_relative_path(result, relative_path):
    return next(
        candidate
        for candidate in result["candidates"]
        if candidate["relative_path"] == relative_path
    )


def _write_launchbox_cemu_emulator_xml(
    root: Path,
    *,
    application_path: str = r"..\Emulators\Cemu\Cemu.exe",
    working_folder: str = r"..\Emulators\Cemu",
    command_line: str = r'-g "%romfile%" -f',
    autohotkey_script: str = "",
) -> Path:
    path = root / "LaunchBox" / "Data" / "Emulators.xml"
    path.parent.mkdir(parents=True)
    path.write_text(
        (
            "<LaunchBox>\n"
            "  <Emulator>\n"
            "    <Title>Cemu</Title>\n"
            f"    <ApplicationPath>{application_path}</ApplicationPath>\n"
            f"    <WorkingFolder>{working_folder}</WorkingFolder>\n"
            f"    <CommandLine>{command_line}</CommandLine>\n"
            f"    <AutoHotkeyScript>{autohotkey_script}</AutoHotkeyScript>\n"
            "    <AssociatedPlatforms>\n"
            "      <AssociatedPlatform>\n"
            "        <Platform>Nintendo Wii U</Platform>\n"
            "      </AssociatedPlatform>\n"
            "    </AssociatedPlatforms>\n"
            "  </Emulator>\n"
            "</LaunchBox>\n"
        ),
        encoding="utf-8",
    )
    return path


def _write_launchbox_platform_xml(root: Path, text: str = "<LaunchBox />\n") -> Path:
    path = root / "LaunchBox" / "Data" / "Platforms" / "Nintendo Wii U.xml"
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    return path


def _write_launchbox_master_xml(root: Path, text: str = "<LaunchBox />\n") -> Path:
    path = root / "LaunchBox" / "Data" / "LaunchBox.xml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _write_cemu_environment(root: Path) -> Path:
    cemu_root = root / "Emulators" / "Cemu"
    (cemu_root / "controllerProfiles").mkdir(parents=True)
    (cemu_root / "gameProfiles").mkdir()
    (cemu_root / "Cemu.exe").write_text("", encoding="utf-8")
    (cemu_root / "settings.xml").write_text("<settings />\n", encoding="utf-8")
    (cemu_root / "controllerProfiles" / "controller0.xml").write_text(
        "<controllerProfile />\n",
        encoding="utf-8",
    )
    (cemu_root / "gameProfiles" / "0005000012345678.ini").write_text(
        "[Controller]\n",
        encoding="utf-8",
    )
    return cemu_root


def test_cemu_controller_profile_xml_under_drive_root_is_discovered_and_chosen(tmp_path):
    profile_path = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller0.xml"
    )
    profile_path.parent.mkdir(parents=True)
    profile_path.write_text("<controllerProfile />\n", encoding="utf-8")

    result = find_cemu_controller_config_candidates(tmp_path)

    assert result["status"] == "found"
    assert result["emulator"] == "cemu"
    assert result["chosen_candidate"]["relative_path"] == (
        "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml"
    )
    assert result["chosen_candidate"]["config_kind"] == "controller_profile_xml"
    assert result["chosen_candidate"]["exists"] is True
    assert result["chosen_candidate"]["is_file"] is True
    assert result["chosen_candidate"]["eligible"] is True


def test_cemu_settings_candidate_under_drive_root_is_discovered(tmp_path):
    settings_path = tmp_path / "LaunchBox" / "Emulators" / "Cemu" / "settings.xml"
    settings_path.parent.mkdir(parents=True)
    settings_path.write_text("<settings />\n", encoding="utf-8")

    result = find_cemu_controller_config_candidates(tmp_path)
    candidate = _candidate_by_relative_path(
        result,
        "LaunchBox/Emulators/Cemu/settings.xml",
    )

    assert candidate["config_kind"] == "cemu_settings"
    assert candidate["exists"] is True
    assert candidate["is_file"] is True
    assert candidate["eligible"] is True
    assert result["chosen_candidate"]["relative_path"] == (
        "LaunchBox/Emulators/Cemu/settings.xml"
    )


def test_missing_cemu_config_returns_no_chosen_candidate_and_clear_warning(tmp_path):
    result = find_cemu_controller_config_candidates(tmp_path)

    assert result["status"] == "missing"
    assert result["chosen_candidate"] is None
    assert result["candidates"]
    assert all(candidate["exists"] is False for candidate in result["candidates"])
    assert any(
        "No existing eligible Cemu controller profile or settings candidate" in warning
        for warning in result["warnings"]
    )


def test_outside_root_additional_candidate_is_marked_ineligible(tmp_path):
    outside_path = tmp_path.parent / "outside-cemu" / "controllerProfiles" / "controller0.xml"

    result = find_cemu_controller_config_candidates(
        tmp_path,
        additional_candidates=[outside_path],
    )

    outside_candidate = next(
        candidate
        for candidate in result["candidates"]
        if candidate["input_path"] == str(outside_path)
    )
    assert outside_candidate["relative_path"] is None
    assert outside_candidate["eligible"] is False
    assert "outside drive_root" in outside_candidate["reason"]


def test_non_cemu_xml_is_marked_ineligible(tmp_path):
    non_cemu_xml = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "RetroArch"
        / "controllerProfiles"
        / "controller0.xml"
    )

    result = find_cemu_controller_config_candidates(
        tmp_path,
        additional_candidates=[non_cemu_xml],
    )

    candidate = _candidate_by_relative_path(
        result,
        "LaunchBox/Emulators/RetroArch/controllerProfiles/controller0.xml",
    )
    assert candidate["exists"] is False
    assert candidate["eligible"] is False
    assert "not under a known portable Cemu install root" in candidate["reason"]


def test_non_controller_or_config_file_is_marked_ineligible(tmp_path):
    readme_path = tmp_path / "LaunchBox" / "Emulators" / "Cemu" / "readme.txt"

    result = find_cemu_controller_config_candidates(
        tmp_path,
        additional_candidates=[readme_path],
    )

    candidate = _candidate_by_relative_path(
        result,
        "LaunchBox/Emulators/Cemu/readme.txt",
    )
    assert candidate["config_kind"] is None
    assert candidate["eligible"] is False
    assert "not a Cemu controller profile or settings config" in candidate["reason"]


def test_cemu_discovery_does_not_write_or_create_backups(tmp_path, monkeypatch):
    before = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*"))

    def fail_if_directory_is_created(*args, **kwargs):
        raise AssertionError("Cemu discovery must not create directories")

    def fail_if_file_is_written(*args, **kwargs):
        raise AssertionError("Cemu discovery must not write files")

    monkeypatch.setattr(Path, "mkdir", fail_if_directory_is_created)
    monkeypatch.setattr(Path, "write_text", fail_if_file_is_written)
    monkeypatch.setattr(Path, "write_bytes", fail_if_file_is_written)

    result = find_cemu_controller_config_candidates(tmp_path)

    after = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*"))
    assert after == before
    assert result["safety"]["read_only"] is True
    assert result["safety"]["writes_files"] is False
    assert result["safety"]["creates_directories"] is False
    assert result["safety"]["creates_backups"] is False


def test_cemu_discovery_has_no_forbidden_coupling_or_routes():
    source = inspect.getsource(cemu_controller_config)
    tree = ast.parse(source)
    imported_modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.add(node.module)

    assert imported_modules == {
        "__future__",
        "pathlib",
        "subprocess",
        "typing",
        "xml.etree.ElementTree",
    }
    assert "chuck" not in imported_modules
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


def test_cemu_discovery_does_not_expand_live_write_domains(tmp_path):
    result = find_cemu_controller_config_candidates(tmp_path)

    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }
    assert result["safety"]["live_write_authority"] == "none"


def test_cemu_discovery_safety_and_provenance_are_explicit(tmp_path):
    result = find_cemu_controller_config_candidates(tmp_path)

    assert result["safety"] == {
        "read_only": True,
        "writes_files": False,
        "creates_directories": False,
        "creates_backups": False,
        "reads_chuck_controls_json": False,
        "reads_gamepad_preferences_json": False,
        "calls_emulator_adapters": False,
        "live_write_authority": "none",
    }
    assert result["provenance"]["generated_by"] == "cemu_controller_config_discovery_v1"
    assert result["provenance"]["source"] == "static_portable_cemu_candidate_paths"


def test_cemu_environment_discovery_resolves_launchbox_relative_paths(tmp_path):
    cemu_root = _write_cemu_environment(tmp_path)
    _write_launchbox_cemu_emulator_xml(tmp_path)
    _write_launchbox_platform_xml(tmp_path)
    _write_launchbox_master_xml(tmp_path)

    result = discover_cemu_controller_environment(
        tmp_path,
        running_process_names=[],
    )

    assert result["status"] == "found"
    assert result["resolved_cemu_root"] == str(cemu_root.resolve())
    assert result["settings_xml"]["relative_path"] == "Emulators/Cemu/settings.xml"
    assert result["controller_profiles"]["directory"]["relative_path"] == (
        "Emulators/Cemu/controllerProfiles"
    )
    assert result["controller_profiles"]["xml_files"][0]["relative_path"] == (
        "Emulators/Cemu/controllerProfiles/controller0.xml"
    )
    assert result["game_profiles"]["ini_files"][0]["relative_path"] == (
        "Emulators/Cemu/gameProfiles/0005000012345678.ini"
    )

    selected = result["launchbox"]["selected_cemu_emulator"]
    executable_resolution = selected["executable_path_resolution"]
    assert executable_resolution["input_path"] == r"..\Emulators\Cemu\Cemu.exe"
    assert executable_resolution["uses_parent_reference"] is True
    assert executable_resolution["resolved_path"] == str((cemu_root / "Cemu.exe").resolve())
    assert executable_resolution["resolved_under_drive_root"] is True
    assert result["launchbox"]["path_resolution"]["uses_relative_parent_paths"] is True
    assert result["launchbox"]["path_resolution"]["resolves_cleanly"] is True


def test_cemu_environment_discovery_surfaces_cemu_process_running_state(tmp_path):
    _write_cemu_environment(tmp_path)
    _write_launchbox_cemu_emulator_xml(tmp_path)
    _write_launchbox_platform_xml(tmp_path)
    _write_launchbox_master_xml(tmp_path)

    result = discover_cemu_controller_environment(
        tmp_path,
        running_process_names=["explorer.exe", "Cemu.exe"],
    )

    assert result["cemu_process"]["running"] is True
    assert result["cemu_process"]["detection_source"] == "provided_process_names"
    assert result["operator_rules"]["future_apply_requires_cemu_exe_dead"] is True
    assert result["operator_rules"]["future_restore_requires_cemu_exe_dead"] is True
    assert result["operator_rules"]["no_visible_game_session_is_not_sufficient"] is True
    assert any(
        warning["source"] == "cemu_process" and "fully dead" in warning["reason"]
        for warning in result["warnings"]
    )


def test_cemu_environment_discovery_reports_missing_files_as_warnings(tmp_path):
    cemu_root = tmp_path / "Emulators" / "Cemu"
    cemu_root.mkdir(parents=True)
    (cemu_root / "Cemu.exe").write_text("", encoding="utf-8")
    _write_launchbox_cemu_emulator_xml(tmp_path)
    _write_launchbox_platform_xml(tmp_path)
    _write_launchbox_master_xml(tmp_path)

    result = discover_cemu_controller_environment(
        tmp_path,
        running_process_names=[],
    )

    warning_sources = {warning["source"] for warning in result["warnings"]}
    assert "settings_xml" in warning_sources
    assert "controller_profiles" in warning_sources
    assert "game_profiles" in warning_sources
    assert result["settings_xml"]["exists"] is False
    assert result["controller_profiles"]["directory"]["exists"] is False
    assert result["game_profiles"]["directory"]["exists"] is False


def test_cemu_environment_discovery_reports_conflict_vectors_specifically(tmp_path):
    tools_root = tmp_path / "Tools"
    tools_root.mkdir()
    (tools_root / "launch_cemu.bat").write_text("@echo off\n", encoding="utf-8")
    _write_cemu_environment(tmp_path)
    _write_launchbox_cemu_emulator_xml(
        tmp_path,
        application_path=r"..\Tools\launch_cemu.bat",
        command_line=r'-g "%romfile%" -f --profile ArcadeAssistant',
        autohotkey_script="Run, swap_profiles.ahk",
    )
    _write_launchbox_platform_xml(
        tmp_path,
        (
            "<LaunchBox>\n"
            "  <Game>\n"
            "    <Title>Test Wii U Game</Title>\n"
            "    <UseCustomCommandLine>true</UseCustomCommandLine>\n"
            "    <AdditionalApplication>\n"
            "      <ApplicationPath>before_launch.ahk</ApplicationPath>\n"
            "    </AdditionalApplication>\n"
            "  </Game>\n"
            "</LaunchBox>\n"
        ),
    )
    _write_launchbox_master_xml(tmp_path)
    plugin_path = tmp_path / "LaunchBox" / "Plugins" / "Hook" / "Hook.dll"
    plugin_path.parent.mkdir(parents=True)
    plugin_path.write_text("", encoding="utf-8")

    result = discover_cemu_controller_environment(
        tmp_path,
        running_process_names=[],
    )

    vectors = {vector["id"]: vector for vector in result["conflict_vectors"]}
    assert vectors["autohotkey_script_blocks"]["present"] is True
    assert vectors["additional_applications"]["present"] is True
    assert vectors["custom_command_line_parameters"]["present"] is True
    assert vectors["per_game_emulator_overrides"]["present"] is True
    assert vectors["plugin_dlls"]["present"] is True
    assert vectors["wrapper_batch_or_exe"]["present"] is True
    assert vectors["portable_relative_path_ambiguity"]["present"] is True
    assert any(warning["source"] == "autohotkey_script_blocks" for warning in result["warnings"])
    assert any(warning["source"] == "additional_applications" for warning in result["warnings"])
    assert any(warning["source"] == "plugin_dlls" for warning in result["warnings"])


def test_cemu_environment_discovery_is_read_only(tmp_path, monkeypatch):
    _write_cemu_environment(tmp_path)
    _write_launchbox_cemu_emulator_xml(tmp_path)
    _write_launchbox_platform_xml(tmp_path)
    _write_launchbox_master_xml(tmp_path)

    before = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*"))

    def fail_if_write_or_delete_is_attempted(*args, **kwargs):
        raise AssertionError("Cemu environment discovery must not write, create, or delete files")

    monkeypatch.setattr(Path, "mkdir", fail_if_write_or_delete_is_attempted)
    monkeypatch.setattr(Path, "write_text", fail_if_write_or_delete_is_attempted)
    monkeypatch.setattr(Path, "write_bytes", fail_if_write_or_delete_is_attempted)
    monkeypatch.setattr(Path, "unlink", fail_if_write_or_delete_is_attempted)
    monkeypatch.setattr(Path, "rmdir", fail_if_write_or_delete_is_attempted)

    result = discover_cemu_controller_environment(
        tmp_path,
        running_process_names=[],
    )

    after = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*"))
    assert result["safety"]["read_only"] is True
    assert result["safety"]["writes_files"] is False
    assert result["safety"]["creates_directories"] is False
    assert result["safety"]["creates_backups"] is False
    assert after == before


def test_cemu_environment_discovery_no_forbidden_imports_or_generic_coupling():
    source = inspect.getsource(cemu_controller_config)
    tree = ast.parse(source)
    imported_modules = set()
    forbidden_imports = set()
    class_names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.add(node.module)
        elif isinstance(node, ast.ClassDef):
            class_names.append(node.name)

    for module in imported_modules:
        if any(name in module for name in ("dolphin", "retroarch", "chuck", "adapter", "backup", "config_ops")):
            forbidden_imports.add(module)

    assert imported_modules == {
        "__future__",
        "pathlib",
        "subprocess",
        "typing",
        "xml.etree.ElementTree",
    }
    assert forbidden_imports == set()
    assert class_names == []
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
    assert "EmulatorRegistry" not in source
    assert "Generic" not in source


def test_cemu_environment_discovery_keeps_live_write_domains_unchanged(tmp_path):
    result = discover_cemu_controller_environment(
        tmp_path,
        running_process_names=[],
    )

    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }
    assert result["safety"]["live_write_authority"] == "none"
    assert result["provenance"]["scope"] == "read_only_cemu_launchbox_environment_discovery"
