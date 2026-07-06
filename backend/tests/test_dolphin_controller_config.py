import ast
import inspect
from pathlib import Path

import backend.services.dolphin_controller_config as dolphin_controller_config
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS
from backend.services.dolphin_controller_config import (
    find_dolphin_controller_config_candidates,
)


def test_dolphin_discovery_prefers_portable_gcpadnew_ini(tmp_path):
    gcpad_path = (
        tmp_path
        / "Emulators"
        / "Dolphin Tri-Force"
        / "User"
        / "Config"
        / "GCPadNew.ini"
    )
    dolphin_ini_path = gcpad_path.parent / "Dolphin.ini"
    gcpad_path.parent.mkdir(parents=True)
    dolphin_ini_path.write_text("[Core]\n", encoding="utf-8")
    gcpad_path.write_text("[GCPad1]\nButtons/A = `Button A`\n", encoding="utf-8")

    result = find_dolphin_controller_config_candidates(tmp_path)

    assert result["status"] == "found"
    assert result["domain_id"] == "dolphin"
    assert result["chosen_path"] == (
        "Emulators/Dolphin Tri-Force/User/Config/GCPadNew.ini"
    )
    assert result["chosen_candidate"]["eligible_for_future_apply"] is True
    assert result["chosen_candidate"]["exists"] is True
    assert any(
        candidate["path"] == "Emulators/Dolphin Tri-Force/User/Config/Dolphin.ini"
        and candidate["exists"] is True
        and candidate["eligible_for_future_apply"] is False
        for candidate in result["candidate_paths"]
    )


def test_dolphin_discovery_reports_missing_candidate_without_choosing_path(tmp_path):
    result = find_dolphin_controller_config_candidates(tmp_path)

    assert result["status"] == "missing"
    assert result["chosen_path"] is None
    assert result["chosen_candidate"] is None
    assert result["candidate_paths"]
    assert all(candidate["exists"] is False for candidate in result["candidate_paths"])


def test_dolphin_discovery_rejects_outside_root_candidates(tmp_path):
    outside_root = tmp_path.parent / "outside-dolphin" / "GCPadNew.ini"

    result = find_dolphin_controller_config_candidates(
        tmp_path,
        additional_candidate_paths=[
            outside_root,
            Path("..") / "outside-dolphin" / "GCPadNew.ini",
            "~/Documents/Dolphin Emulator/Config/GCPadNew.ini",
            "Documents/Dolphin Emulator/Config/GCPadNew.ini",
        ],
    )

    rejected_reasons = [item["reason"] for item in result["rejected_paths"]]
    assert any("outside drive_root" in reason for reason in rejected_reasons)
    assert any("user-profile" in reason for reason in rejected_reasons)
    assert all(
        not item["path"].replace("\\", "/").startswith("../")
        for item in result["candidate_paths"]
    )


def test_dolphin_discovery_does_not_create_missing_config(tmp_path, monkeypatch):
    before = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*"))

    def fail_if_directory_is_created(*args, **kwargs):
        raise AssertionError("Dolphin discovery must not create directories")

    def fail_if_file_is_written(*args, **kwargs):
        raise AssertionError("Dolphin discovery must not write files")

    monkeypatch.setattr(Path, "mkdir", fail_if_directory_is_created)
    monkeypatch.setattr(Path, "write_text", fail_if_file_is_written)
    monkeypatch.setattr(Path, "write_bytes", fail_if_file_is_written)

    result = find_dolphin_controller_config_candidates(tmp_path)

    after = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*"))
    assert result["status"] == "missing"
    assert after == before


def test_dolphin_discovery_does_not_read_chuck_controls_json(tmp_path, monkeypatch):
    controls_path = tmp_path / "config" / "mappings" / "controls.json"
    controls_path.parent.mkdir(parents=True)
    original_bytes = b'{"mappings":{"p1.button1":{"pin":"1"}}}\n'
    controls_path.write_bytes(original_bytes)

    original_read_text = Path.read_text
    original_read_bytes = Path.read_bytes

    def fail_if_chuck_controls_are_read(self, *args, **kwargs):
        if Path(self) == controls_path:
            raise AssertionError("Dolphin discovery must not read Chuck controls.json")
        return original_read_text(self, *args, **kwargs)

    def fail_if_chuck_controls_bytes_are_read(self, *args, **kwargs):
        if Path(self) == controls_path:
            raise AssertionError("Dolphin discovery must not read Chuck controls.json")
        return original_read_bytes(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", fail_if_chuck_controls_are_read)
    monkeypatch.setattr(Path, "read_bytes", fail_if_chuck_controls_bytes_are_read)

    result = find_dolphin_controller_config_candidates(tmp_path)

    assert result["safety"]["reads_chuck_controls_json"] is False
    assert original_read_bytes(controls_path) == original_bytes


def test_dolphin_discovery_does_not_import_generate_configs_or_adapters():
    source = inspect.getsource(dolphin_controller_config)
    tree = ast.parse(source)
    imported_modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.add(node.module)

    assert imported_modules == {"__future__", "pathlib", "typing"}


def test_dolphin_discovery_does_not_expand_live_write_domains(tmp_path):
    result = find_dolphin_controller_config_candidates(tmp_path)

    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }
    assert result["safety"]["live_write_authority"] == "none"


def test_dolphin_discovery_safety_and_provenance_are_explicit(tmp_path):
    result = find_dolphin_controller_config_candidates(tmp_path)

    assert result["safety"] == {
        "read_only": True,
        "live_write_authority": "none",
        "writes_files": False,
        "creates_directories": False,
        "reads_chuck_controls_json": False,
        "calls_generate_configs": False,
        "calls_emulator_adapters": False,
    }
    assert result["provenance"]["generated_by"] == (
        "dolphin_controller_config_discovery_v1"
    )
    assert "GCPadNew.ini is preferred" in result["provenance"]["notes"][1]
