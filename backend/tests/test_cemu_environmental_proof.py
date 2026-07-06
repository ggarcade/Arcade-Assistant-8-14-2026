import ast
import hashlib
import inspect
from pathlib import Path

import backend.services.cemu_environmental_proof as cemu_environmental_proof
from backend.services.cemu_environmental_proof import build_cemu_environmental_proof
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS


def _write_cemu_environment(root: Path) -> Path:
    cemu_root = root / "Emulators" / "Cemu"
    (cemu_root / "controllerProfiles").mkdir(parents=True, exist_ok=True)
    (cemu_root / "gameProfiles").mkdir(parents=True, exist_ok=True)
    (cemu_root / "Cemu.exe").write_text("", encoding="utf-8")
    (cemu_root / "settings.xml").write_text("<settings />\n", encoding="utf-8")
    (cemu_root / "controllerProfiles" / "controller0.xml").write_text(
        "<controllerProfile><button>A</button></controllerProfile>\n",
        encoding="utf-8",
    )
    (cemu_root / "gameProfiles" / "0005000012345678.ini").write_text(
        "[Controller]\nprofile = controller0\n",
        encoding="utf-8",
    )
    return cemu_root


def _write_launchbox_cemu_metadata(
    root: Path,
    *,
    application_path: str = r"..\Emulators\Cemu\Cemu.exe",
    working_folder: str = r"..\Emulators\Cemu",
    command_line: str = r'-g "%romfile%" -f',
    autohotkey_script: str = "",
    platform_xml_text: str = "<LaunchBox />\n",
    launchbox_xml_text: str = "<LaunchBox />\n",
) -> None:
    emulators_xml = root / "LaunchBox" / "Data" / "Emulators.xml"
    emulators_xml.parent.mkdir(parents=True, exist_ok=True)
    emulators_xml.write_text(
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

    platform_xml = root / "LaunchBox" / "Data" / "Platforms" / "Nintendo Wii U.xml"
    platform_xml.parent.mkdir(parents=True, exist_ok=True)
    platform_xml.write_text(platform_xml_text, encoding="utf-8")

    launchbox_xml = root / "LaunchBox" / "Data" / "LaunchBox.xml"
    launchbox_xml.write_text(launchbox_xml_text, encoding="utf-8")


def _fingerprint_by_role(proof, role):
    return next(
        fingerprint
        for fingerprint in proof["file_fingerprints"]
        if fingerprint["logical_role"] == role
    )


def _warning_ids(proof):
    return {warning["id"] for warning in proof["preflight"]["warnings"]}


def _blocker_ids(proof):
    return {blocker["id"] for blocker in proof["preflight"]["blockers"]}


def test_cemu_environmental_proof_is_read_only(tmp_path, monkeypatch):
    _write_cemu_environment(tmp_path)
    _write_launchbox_cemu_metadata(tmp_path)
    before = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*"))

    def fail_if_write_or_delete_is_attempted(*args, **kwargs):
        raise AssertionError("Cemu environmental proof must not write, create, or delete files")

    monkeypatch.setattr(Path, "mkdir", fail_if_write_or_delete_is_attempted)
    monkeypatch.setattr(Path, "write_text", fail_if_write_or_delete_is_attempted)
    monkeypatch.setattr(Path, "write_bytes", fail_if_write_or_delete_is_attempted)
    monkeypatch.setattr(Path, "unlink", fail_if_write_or_delete_is_attempted)
    monkeypatch.setattr(Path, "rmdir", fail_if_write_or_delete_is_attempted)

    proof = build_cemu_environmental_proof(
        tmp_path,
        running_process_names=[],
    )

    after = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*"))
    assert after == before
    assert proof["safety"]["read_only"] is True
    assert proof["safety"]["writes_files"] is False
    assert proof["safety"]["creates_directories"] is False
    assert proof["safety"]["deletes_files"] is False
    assert proof["safety"]["creates_backups"] is False


def test_cemu_text_config_files_receive_sha256_fingerprints(tmp_path):
    cemu_root = _write_cemu_environment(tmp_path)
    _write_launchbox_cemu_metadata(tmp_path)

    proof = build_cemu_environmental_proof(
        tmp_path,
        running_process_names=[],
    )

    settings = _fingerprint_by_role(proof, "cemu_settings_xml")
    profile = _fingerprint_by_role(proof, "cemu_controller_profile_xml")
    game_profile = _fingerprint_by_role(proof, "cemu_game_profile_ini")

    assert settings["sha256"] == hashlib.sha256((cemu_root / "settings.xml").read_bytes()).hexdigest()
    assert profile["sha256"] == hashlib.sha256(
        (cemu_root / "controllerProfiles" / "controller0.xml").read_bytes()
    ).hexdigest()
    assert game_profile["sha256"] == hashlib.sha256(
        (cemu_root / "gameProfiles" / "0005000012345678.ini").read_bytes()
    ).hexdigest()
    assert settings["resolved_under_drive_root"] is True
    assert profile["size_bytes"] > 0
    assert game_profile["read_error"] is None


def test_launchbox_xml_files_are_fingerprinted_when_present(tmp_path):
    _write_cemu_environment(tmp_path)
    _write_launchbox_cemu_metadata(tmp_path)

    proof = build_cemu_environmental_proof(
        tmp_path,
        running_process_names=[],
    )

    launchbox_roles = {
        "launchbox_emulators_xml",
        "launchbox_wii_u_platform_xml",
        "launchbox_launchbox_xml",
    }
    fingerprints = {
        fingerprint["logical_role"]: fingerprint
        for fingerprint in proof["file_fingerprints"]
        if fingerprint["logical_role"] in launchbox_roles
    }
    assert set(fingerprints) == launchbox_roles
    assert all(fingerprint["exists"] is True for fingerprint in fingerprints.values())
    assert all(fingerprint["sha256"] for fingerprint in fingerprints.values())


def test_plugin_dlls_use_bounded_metadata_and_are_not_content_hashed(tmp_path, monkeypatch):
    _write_cemu_environment(tmp_path)
    _write_launchbox_cemu_metadata(tmp_path)
    plugins_root = tmp_path / "LaunchBox" / "Plugins"
    for index in range(30):
        plugin_path = plugins_root / f"Plugin{index}" / f"Plugin{index}.dll"
        plugin_path.parent.mkdir(parents=True, exist_ok=True)
        plugin_path.write_bytes(f"plugin bytes {index}".encode("utf-8"))

    original_read_bytes = Path.read_bytes

    def fail_if_plugin_content_is_read(path):
        if path.suffix.casefold() == ".dll":
            raise AssertionError("Plugin DLL content must not be hashed by Slice 0B")
        return original_read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", fail_if_plugin_content_is_read)

    proof = build_cemu_environmental_proof(
        tmp_path,
        running_process_names=[],
    )

    plugin_proof = proof["plugin_proof"]
    assert plugin_proof["content_hashed"] is False
    assert plugin_proof["metadata_only"] is True
    assert plugin_proof["count"] == 30
    assert plugin_proof["returned_count"] == 25
    assert plugin_proof["metadata_fingerprint"]
    assert all("sha256" not in plugin_file for plugin_file in plugin_proof["files"])
    assert "plugin_dlls_present" in _warning_ids(proof)
    assert "plugin_list_capped" in _warning_ids(proof)


def test_plugin_modified_timestamp_hash_policy_is_documented(tmp_path):
    _write_cemu_environment(tmp_path)
    _write_launchbox_cemu_metadata(tmp_path)

    proof = build_cemu_environmental_proof(
        tmp_path,
        running_process_names=[],
    )

    assert proof["provenance"]["plugin_modified_timestamp_is_intentionally_included"] is True
    assert "path/name/size/mtime" in proof["provenance"]["plugin_modified_timestamp_reason"]
    assert proof["provenance"]["relevant_text_config_hash_size_cap_bytes"] == 67_108_864


def test_proof_hash_is_deterministic_for_same_inputs(tmp_path):
    _write_cemu_environment(tmp_path)
    _write_launchbox_cemu_metadata(tmp_path)

    first = build_cemu_environmental_proof(
        tmp_path,
        running_process_names=[],
    )
    second = build_cemu_environmental_proof(
        tmp_path,
        running_process_names=[],
    )

    assert first["proof_hash"] == second["proof_hash"]
    assert first["proof_hash_algorithm"] == "sha256"
    assert first["proof_schema_version"] == "cemu_environmental_proof.v1"


def test_changing_controller_profile_xml_changes_proof_hash(tmp_path):
    cemu_root = _write_cemu_environment(tmp_path)
    _write_launchbox_cemu_metadata(tmp_path)

    first = build_cemu_environmental_proof(
        tmp_path,
        running_process_names=[],
    )
    (cemu_root / "controllerProfiles" / "controller0.xml").write_text(
        "<controllerProfile><button>B</button></controllerProfile>\n",
        encoding="utf-8",
    )
    second = build_cemu_environmental_proof(
        tmp_path,
        running_process_names=[],
    )

    assert first["proof_hash"] != second["proof_hash"]


def test_oversized_relevant_file_is_not_read_and_is_reported(tmp_path, monkeypatch):
    cemu_root = _write_cemu_environment(tmp_path)
    _write_launchbox_cemu_metadata(tmp_path)
    target = (cemu_root / "settings.xml").resolve()
    monkeypatch.setattr(
        cemu_environmental_proof,
        "RELEVANT_TEXT_CONFIG_HASH_SIZE_CAP_BYTES",
        4,
    )
    original_read_bytes = Path.read_bytes

    def fail_if_oversized_target_is_read(path):
        if path.resolve() == target:
            raise AssertionError("Oversized relevant file must not be read for hashing")
        return original_read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", fail_if_oversized_target_is_read)

    first = build_cemu_environmental_proof(
        tmp_path,
        running_process_names=[],
    )
    second = build_cemu_environmental_proof(
        tmp_path,
        running_process_names=[],
    )

    settings = _fingerprint_by_role(first, "cemu_settings_xml")
    assert settings["size_bytes"] == (cemu_root / "settings.xml").stat().st_size
    assert settings["sha256"] is None
    assert settings["hash_size_cap_bytes"] == 4
    assert settings["hash_skipped_reason"] == "size_cap_exceeded"
    assert "exceeds the 4 byte proof-collection size cap" in settings["read_error"]
    assert "oversized_file:cemu_settings_xml" in _warning_ids(first)
    assert first["proof_hash"] == second["proof_hash"]


def test_cemu_running_state_blocks_future_apply_preflight(tmp_path):
    _write_cemu_environment(tmp_path)
    _write_launchbox_cemu_metadata(tmp_path)

    proof = build_cemu_environmental_proof(
        tmp_path,
        running_process_names=["explorer.exe", "Cemu.exe"],
    )

    assert proof["discovery_summary"]["cemu_process"]["running"] is True
    assert "cemu_process_running" in _blocker_ids(proof)
    assert proof["preflight"]["ready_for_future_preview"] is False
    assert proof["preflight"]["ready_for_future_apply"] is False
    assert proof["operator_rules"]["no_visible_game_session_is_not_sufficient"] is True


def test_missing_cemu_files_are_blockers_or_warnings_without_crashing(tmp_path):
    _write_launchbox_cemu_metadata(tmp_path)

    proof = build_cemu_environmental_proof(
        tmp_path,
        running_process_names=[],
    )

    blockers = _blocker_ids(proof)
    warnings = _warning_ids(proof)
    assert "settings_xml_missing" in blockers
    assert "controller_profiles_missing" in blockers
    assert "game_profiles_missing" in warnings
    assert proof["preflight"]["ready_for_future_preview"] is False
    assert proof["preflight"]["ready_for_future_apply"] is False


def test_conflict_vectors_flow_into_proof_package_specifically(tmp_path):
    _write_cemu_environment(tmp_path)
    wrapper_path = tmp_path / "Tools" / "launch_cemu.bat"
    wrapper_path.parent.mkdir(parents=True, exist_ok=True)
    wrapper_path.write_text("@echo off\n", encoding="utf-8")
    _write_launchbox_cemu_metadata(
        tmp_path,
        application_path=r"..\Tools\launch_cemu.bat",
        command_line=r'-g "%romfile%" -f --profile ArcadeAssistant',
        autohotkey_script="Run, swap_profiles.ahk",
        platform_xml_text=(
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
    plugin_path = tmp_path / "LaunchBox" / "Plugins" / "Hook" / "Hook.dll"
    plugin_path.parent.mkdir(parents=True, exist_ok=True)
    plugin_path.write_bytes(b"plugin")

    proof = build_cemu_environmental_proof(
        tmp_path,
        running_process_names=[],
    )

    vectors = {
        vector["id"]: vector
        for vector in proof["discovery_summary"]["conflict_vectors"]
    }
    assert vectors["autohotkey_script_blocks"]["present"] is True
    assert vectors["additional_applications"]["present"] is True
    assert vectors["custom_command_line_parameters"]["present"] is True
    assert vectors["per_game_emulator_overrides"]["present"] is True
    assert vectors["plugin_dlls"]["present"] is True
    assert vectors["wrapper_batch_or_exe"]["present"] is True
    assert vectors["portable_relative_path_ambiguity"]["present"] is True

    warnings = _warning_ids(proof)
    assert "conflict_vector:autohotkey_script_blocks" in warnings
    assert "conflict_vector:additional_applications" in warnings
    assert "conflict_vector:custom_command_line_parameters" in warnings
    assert "conflict_vector:per_game_emulator_overrides" in warnings
    assert "conflict_vector:plugin_dlls" in warnings
    assert "conflict_vector:wrapper_batch_or_exe" in warnings
    assert "conflict_vector:portable_relative_path_ambiguity" in warnings


def test_unreadable_relevant_file_is_reported_as_warning(tmp_path, monkeypatch):
    cemu_root = _write_cemu_environment(tmp_path)
    _write_launchbox_cemu_metadata(tmp_path)
    target = (cemu_root / "settings.xml").resolve()
    original_read_bytes = Path.read_bytes

    def fail_for_settings_xml(path):
        if path.resolve() == target:
            raise OSError("simulated unreadable settings")
        return original_read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", fail_for_settings_xml)

    proof = build_cemu_environmental_proof(
        tmp_path,
        running_process_names=[],
    )

    settings = _fingerprint_by_role(proof, "cemu_settings_xml")
    assert settings["sha256"] is None
    assert "simulated unreadable settings" in settings["read_error"]
    assert "unreadable_file:cemu_settings_xml" in _warning_ids(proof)


def test_cemu_environmental_proof_has_no_forbidden_imports_or_routes():
    source = inspect.getsource(cemu_environmental_proof)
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
        "backend.services.cemu_controller_config",
        "hashlib",
        "json",
        "pathlib",
        "typing",
    }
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
    assert "APIRouter" not in source
    assert "FastAPI" not in source
    assert "frontend" not in source.casefold()
    assert "subprocess" not in source
    assert "shell=True" not in source
    assert "Popen" not in source
    assert "EmulatorRegistry" not in source
    assert "Generic" not in source


def test_cemu_environmental_proof_keeps_live_write_domains_unchanged(tmp_path):
    _write_cemu_environment(tmp_path)
    _write_launchbox_cemu_metadata(tmp_path)

    proof = build_cemu_environmental_proof(
        tmp_path,
        running_process_names=[],
    )

    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }
    assert proof["safety"]["live_write_authority"] == "none"
    assert proof["preflight"]["ready_for_future_apply"] is False
