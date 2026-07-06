import ast
from datetime import datetime
import hashlib
import inspect
import json
from pathlib import Path

import backend.services.cemu_controller_config_backup_list as backup_list
from backend.services.cemu_controller_config_backup_list import (
    list_cemu_controller_config_backups,
)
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


def _target_path(root: Path) -> Path:
    return (
        root
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller0.xml"
    )


def _settings_path(root: Path) -> Path:
    return root / "LaunchBox" / "Emulators" / "Cemu" / "settings.xml"


def _backup_root(root: Path) -> Path:
    return root / ".aa" / "backups" / "cemu"


def _write_backup_pair(
    root: Path,
    *,
    name: str = "controller0",
    config_kind: str = "controller_profile_xml",
    original_path: Path | None = None,
    backup_bytes: bytes = PROFILE_XML.encode("utf-8"),
    sha256_before: str | None = None,
    created_at: str = "2026-05-18T15:00:00Z",
    pre_restore_for_metadata_path: str | None = None,
    backup_schema: str = "cemu_controller_config_backup_v1",
) -> tuple[Path, Path]:
    original_path = original_path or _target_path(root)
    backup_dir = _backup_root(root) / config_kind / "20260518"
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup_path = backup_dir / f"{name}.bak"
    metadata_path = backup_dir / f"{name}.bak.metadata.json"
    backup_path.write_bytes(backup_bytes)
    if sha256_before is None:
        sha256_before = hashlib.sha256(backup_bytes).hexdigest()

    metadata = {
        "backup_schema": backup_schema,
        "emulator": "cemu",
        "config_kind": config_kind,
        "original_path": str(original_path.resolve()),
        "original_relative_path": _relative_to_root_or_text(root, original_path),
        "backup_path": str(backup_path.resolve()),
        "backup_relative_path": backup_path.resolve().relative_to(root).as_posix(),
        "metadata_path": str(metadata_path.resolve()),
        "metadata_relative_path": metadata_path.resolve().relative_to(root).as_posix(),
        "sha256_before": sha256_before,
        "bytes_copied": len(backup_bytes),
        "created_at": created_at,
        "generated_by": "cemu_controller_config_backup_v1",
        "restore_eligible": True,
        "environmental_proof_hash": "proof-hash",
        "environmental_proof_schema_version": "cemu_environmental_proof.v1",
        "conflict_vectors": [{"id": "plugin_dlls", "present": False}],
    }
    if pre_restore_for_metadata_path is not None:
        metadata["pre_restore_for_metadata_path"] = pre_restore_for_metadata_path

    metadata_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return backup_path, metadata_path


def _relative_to_root_or_text(root: Path, path: Path) -> str | None:
    try:
        return path.resolve().relative_to(root).as_posix()
    except ValueError:
        return None


def test_happy_path_lists_normal_d2_backup_as_restore_eligible(tmp_path):
    backup_path, metadata_path = _write_backup_pair(tmp_path)

    result = list_cemu_controller_config_backups(tmp_path)

    assert result["status"] == "ok"
    assert result["total_found"] == 1
    assert result["returned_count"] == 1
    backup = result["backups"][0]
    assert backup["metadata_path"] == str(metadata_path.resolve())
    assert backup["metadata_relative_path"] == ".aa/backups/cemu/controller_profile_xml/20260518/controller0.bak.metadata.json"
    assert backup["backup_path"] == str(backup_path.resolve())
    assert backup["backup_exists"] is True
    assert backup["backup_sha256_matches_metadata"] is True
    assert backup["backup_schema"] == "cemu_controller_config_backup_v1"
    assert backup["config_kind"] == "controller_profile_xml"
    assert backup["restore_eligible"] is True
    assert backup["is_pre_restore_backup"] is False
    assert backup["environmental_proof_hash"] == "proof-hash"
    assert backup["conflict_vectors"] == [{"id": "plugin_dlls", "present": False}]


def test_lists_pre_restore_backup_with_source_metadata_path(tmp_path):
    source_metadata_path = str((_backup_root(tmp_path) / "controller_profile_xml" / "older.metadata.json").resolve())
    _, metadata_path = _write_backup_pair(
        tmp_path,
        name="controller0.pre_restore",
        pre_restore_for_metadata_path=source_metadata_path,
    )

    result = list_cemu_controller_config_backups(tmp_path)

    backup = result["backups"][0]
    assert backup["metadata_path"] == str(metadata_path.resolve())
    assert backup["is_pre_restore_backup"] is True
    assert backup["pre_restore_for_metadata_path"] == source_metadata_path


def test_include_pre_restore_false_excludes_pre_restore_backups(tmp_path):
    _write_backup_pair(tmp_path, name="normal")
    _write_backup_pair(
        tmp_path,
        name="pre",
        pre_restore_for_metadata_path=str((_backup_root(tmp_path) / "source.metadata.json").resolve()),
    )

    result = list_cemu_controller_config_backups(tmp_path, include_pre_restore=False)

    assert result["total_found"] == 1
    assert result["returned_count"] == 1
    assert result["backups"][0]["is_pre_restore_backup"] is False


def test_missing_backup_bak_marks_not_restore_eligible_and_warns(tmp_path):
    backup_path, _ = _write_backup_pair(tmp_path)
    backup_path.unlink()

    result = list_cemu_controller_config_backups(tmp_path)

    backup = result["backups"][0]
    assert backup["backup_exists"] is False
    assert backup["restore_eligible"] is False
    assert any(warning["code"] == "backup_bak_missing" for warning in backup["warnings"])


def test_corrupt_backup_hash_marks_not_restore_eligible(tmp_path):
    _write_backup_pair(
        tmp_path,
        backup_bytes=b"corrupt backup\n",
        sha256_before=hashlib.sha256(PROFILE_XML.encode("utf-8")).hexdigest(),
    )

    result = list_cemu_controller_config_backups(tmp_path)

    backup = result["backups"][0]
    assert backup["backup_exists"] is True
    assert backup["backup_sha256_matches_metadata"] is False
    assert backup["restore_eligible"] is False
    assert any(warning["code"] == "backup_sha256_mismatch" for warning in backup["warnings"])


def test_corrupt_metadata_json_is_reported_without_crashing(tmp_path):
    metadata_path = _backup_root(tmp_path) / "controller_profile_xml" / "20260518" / "bad.metadata.json"
    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    metadata_path.write_text("{not-json", encoding="utf-8")

    result = list_cemu_controller_config_backups(tmp_path)

    assert result["status"] == "ok"
    assert result["total_found"] == 0
    assert result["returned_count"] == 0
    assert any(warning["code"] == "metadata_json_error" for warning in result["warnings"])


def test_metadata_path_outside_backup_root_is_refused_by_summary_reader(tmp_path):
    outside_metadata = tmp_path / "outside.metadata.json"
    outside_metadata.write_text("{}\n", encoding="utf-8")

    summary, warning = backup_list._read_metadata_summary(
        tmp_path,
        _backup_root(tmp_path).resolve(),
        outside_metadata,
    )

    assert summary is None
    assert warning["code"] == "metadata_outside_cemu_backup_root"


def test_original_path_outside_drive_root_marks_not_restore_eligible(tmp_path):
    outside_original = tmp_path.parent / "outside-controller0.xml"
    _write_backup_pair(tmp_path, original_path=outside_original)

    result = list_cemu_controller_config_backups(tmp_path)

    backup = result["backups"][0]
    assert backup["restore_eligible"] is False
    assert any(warning["code"] == "original_path_outside_drive_root" for warning in backup["warnings"])


def test_cemu_settings_metadata_is_listed_but_not_restore_eligible(tmp_path):
    _write_backup_pair(
        tmp_path,
        config_kind="cemu_settings",
        original_path=_settings_path(tmp_path),
        backup_bytes=b"<settings />\n",
    )

    result = list_cemu_controller_config_backups(tmp_path)

    backup = result["backups"][0]
    assert backup["config_kind"] == "cemu_settings"
    assert backup["backup_sha256_matches_metadata"] is True
    assert backup["restore_eligible"] is False
    assert any(warning["code"] == "unsupported_restore_config_kind" for warning in backup["warnings"])


def test_config_kind_filter_includes_matching_kind_only(tmp_path):
    _write_backup_pair(tmp_path, name="profile", config_kind="controller_profile_xml")
    _write_backup_pair(
        tmp_path,
        name="settings",
        config_kind="cemu_settings",
        original_path=_settings_path(tmp_path),
        backup_bytes=b"<settings />\n",
    )

    result = list_cemu_controller_config_backups(tmp_path, config_kind="cemu_settings")

    assert result["total_found"] == 1
    assert result["backups"][0]["config_kind"] == "cemu_settings"


def test_unknown_config_kind_filter_returns_empty_list_with_warning(tmp_path):
    _write_backup_pair(tmp_path)

    result = list_cemu_controller_config_backups(tmp_path, config_kind="unknown_kind")

    assert result["total_found"] == 0
    assert result["returned_count"] == 0
    assert result["backups"] == []
    assert any(warning["code"] == "unknown_config_kind_filter" for warning in result["warnings"])


def test_newest_first_sorting_uses_created_at(tmp_path):
    _write_backup_pair(tmp_path, name="old", created_at="2026-05-18T10:00:00Z")
    _write_backup_pair(tmp_path, name="new", created_at="2026-05-19T10:00:00Z")

    result = list_cemu_controller_config_backups(tmp_path)

    assert result["backups"][0]["metadata_relative_path"].endswith("new.bak.metadata.json")
    assert result["backups"][1]["metadata_relative_path"].endswith("old.bak.metadata.json")


def test_limit_caps_returned_entries_and_reports_total_found(tmp_path):
    _write_backup_pair(tmp_path, name="one", created_at="2026-05-19T10:00:00Z")
    _write_backup_pair(tmp_path, name="two", created_at="2026-05-18T10:00:00Z")
    _write_backup_pair(tmp_path, name="three", created_at="2026-05-17T10:00:00Z")

    result = list_cemu_controller_config_backups(tmp_path, limit=2)

    assert result["total_found"] == 3
    assert result["returned_count"] == 2
    assert len(result["backups"]) == 2


def test_runtime_guard_no_write_delete_or_mkdir_calls_during_listing(tmp_path, monkeypatch):
    _write_backup_pair(tmp_path)

    def forbidden_write(*args, **kwargs):
        raise AssertionError("Backup list must not write files")

    monkeypatch.setattr(Path, "write_text", forbidden_write)
    monkeypatch.setattr(Path, "write_bytes", forbidden_write)
    monkeypatch.setattr(Path, "mkdir", forbidden_write)
    monkeypatch.setattr(Path, "unlink", forbidden_write)
    monkeypatch.setattr(Path, "rmdir", forbidden_write)

    result = list_cemu_controller_config_backups(tmp_path)

    assert result["status"] == "ok"
    assert result["returned_count"] == 1
    assert result["backups"][0]["restore_eligible"] is True


def test_source_guard_for_read_only_backup_list_symbols():
    source = inspect.getsource(backup_list)
    tree = ast.parse(source)
    imported_modules = set()
    class_names = []
    forbidden_names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.add(node.module)
        elif isinstance(node, ast.ClassDef):
            class_names.append(node.name)
        elif isinstance(node, ast.Name) and node.id == "LIVE_WRITE_DOMAIN_IDS":
            forbidden_names.add(node.id)

    assert imported_modules == {
        "__future__",
        "datetime",
        "hashlib",
        "json",
        "pathlib",
        "typing",
    }
    assert class_names == []
    assert forbidden_names == set()
    assert "APIRouter" not in source
    assert "FastAPI" not in source
    assert "frontend" not in source.casefold()
    assert "subprocess" not in source
    assert "shell=True" not in source
    assert "Popen" not in source
    assert "os.replace" not in source
    assert "apply_cemu" not in source
    assert "restore_cemu" not in source
    assert "Path.write_text" not in source
    assert "Path.write_bytes" not in source
    assert "Path.mkdir" not in source
    assert "Path.unlink" not in source
    assert "Path.rmdir" not in source
    assert ".write_text" not in source
    assert ".write_bytes" not in source
    assert ".mkdir" not in source
    assert ".unlink" not in source
    assert ".rmdir" not in source
    assert "LIVE_WRITE_DOMAIN_IDS" not in source
    assert "config_ops" not in source
    assert "backend.services.backup" not in source
    assert "adapters" not in source
    assert "Chuck" not in source
    assert "controls.json" not in source
    assert "gamepad_preferences.json" not in source
    assert "RetroArch" not in source
    assert "Dolphin" not in source


def test_live_write_domains_remain_retroarch_only(tmp_path):
    _write_backup_pair(tmp_path)

    result = list_cemu_controller_config_backups(tmp_path)

    assert result["status"] == "ok"
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }


def test_safety_and_provenance_strict_contract(tmp_path):
    _write_backup_pair(tmp_path)

    result = list_cemu_controller_config_backups(tmp_path)

    assert result["safety"] == {
        "read_only": True,
        "reads_files": True,
        "writes_files": False,
        "creates_directories": False,
        "deletes_files": False,
        "creates_backups": False,
        "applies_config": False,
        "restores_config": False,
        "live_write_authority": "none",
        "service_only": True,
        "route_exposed": False,
    }
    assert result["provenance"] == {
        "generated_by": "cemu_controller_config_backup_list_v1",
        "list_scope": "read_only_backup_enumeration",
        "backup_source": "cemu_controller_config_backup_v1",
        "restore_source": "cemu_controller_config_restore_v1",
        "live_write_authority": "none",
    }
