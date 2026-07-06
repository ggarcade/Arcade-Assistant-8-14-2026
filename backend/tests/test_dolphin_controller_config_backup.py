import ast
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

import backend.services.dolphin_controller_config_backup as dolphin_backup
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS
from backend.services.dolphin_controller_config_backup import (
    append_dolphin_gcpadnew_apply_log,
    build_dolphin_gcpadnew_backup_paths,
    create_dolphin_gcpadnew_backup,
)


GCPAD_TEXT = (
    "[GCPad1]\n"
    "Buttons/A = `Button A`\n"
    "Buttons/B = `Button B`\n"
)
FIXED_TIME = datetime(2026, 5, 17, 12, 34, 56, 123456, tzinfo=timezone.utc)
FIXED_STAMP = "20260517T123456123456Z"


def _gcpad_path(root: Path) -> Path:
    return (
        root
        / "Emulators"
        / "Dolphin Tri-Force"
        / "User"
        / "Config"
        / "GCPadNew.ini"
    )


def _write_gcpad(root: Path, text: str = GCPAD_TEXT) -> Path:
    path = _gcpad_path(root)
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    return path


def _candidate(root: Path, path: Path | None = None, *, eligible: bool = True) -> dict:
    target = path or _gcpad_path(root)
    return {
        "path": str(target.relative_to(root)).replace("\\", "/")
        if _is_under_root(root, target)
        else str(target),
        "absolute_path": str(target.resolve()),
        "exists": target.exists(),
        "eligible_for_future_apply": eligible,
        "label": "test candidate",
        "purpose": "test",
    }


def _is_under_root(root: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def test_backup_path_format_is_under_dolphin_backup_root(tmp_path):
    gcpad_path = _write_gcpad(tmp_path)

    result = build_dolphin_gcpadnew_backup_paths(
        tmp_path,
        _candidate(tmp_path, gcpad_path),
        correlation_id="audit id",
        timestamp_utc=FIXED_TIME,
    )

    assert result["status"] == "planned"
    assert result["correlation_id"] == "audit-id"
    assert result["backup_relative_path"] == (
        ".aa/backups/dolphin/gcpadnew/20260517/"
        "20260517T123456123456Z_audit-id_GCPadNew.ini.bak"
    )
    assert result["metadata_relative_path"] == (
        ".aa/backups/dolphin/gcpadnew/20260517/"
        "20260517T123456123456Z_audit-id_GCPadNew.ini.bak.metadata.json"
    )
    assert Path(result["backup_path"]).parent == (
        tmp_path / ".aa" / "backups" / "dolphin" / "gcpadnew" / "20260517"
    )


def test_backup_creates_metadata_sidecar_with_audit_fields(tmp_path):
    gcpad_path = _write_gcpad(tmp_path)

    result = create_dolphin_gcpadnew_backup(
        tmp_path,
        _candidate(tmp_path, gcpad_path),
        correlation_id="slice-e2",
        timestamp_utc=FIXED_TIME,
    )

    assert result["status"] == "backed_up"
    backup_path = Path(result["backup_path"])
    metadata_path = Path(result["metadata_path"])
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))

    assert backup_path.read_text(encoding="utf-8") == GCPAD_TEXT
    assert metadata["target_path"] == str(gcpad_path.resolve())
    assert metadata["target_relative_path"] == (
        "Emulators/Dolphin Tri-Force/User/Config/GCPadNew.ini"
    )
    assert metadata["backup_path"] == str(backup_path)
    assert metadata["backup_relative_path"] == result["backup_relative_path"]
    assert metadata["correlation_id"] == "slice-e2"
    assert metadata["timestamp"] == FIXED_STAMP
    assert metadata["generated_by"] == "dolphin_controller_config_backup_v1"
    assert metadata["pre_write_hash"] == result["pre_write_hash"]
    assert metadata["byte_count"] == len(gcpad_path.read_bytes())
    assert metadata["line_count"] == 3
    assert metadata["read_encoding"] == "utf-8"
    assert metadata["safety"]["backup_only"] is True
    assert metadata["safety"]["writes_live_config"] is False
    assert metadata["safety"]["applies_live_config"] is False


def test_backup_uses_exclusive_creation_and_does_not_overwrite_existing_backup(tmp_path):
    gcpad_path = _write_gcpad(tmp_path)
    first = create_dolphin_gcpadnew_backup(
        tmp_path,
        _candidate(tmp_path, gcpad_path),
        correlation_id="same",
        timestamp_utc=FIXED_TIME,
    )
    Path(first["backup_path"]).write_text("existing backup remains\n", encoding="utf-8")

    second = create_dolphin_gcpadnew_backup(
        tmp_path,
        _candidate(tmp_path, gcpad_path),
        correlation_id="same",
        timestamp_utc=FIXED_TIME,
    )

    assert second["status"] == "backed_up"
    assert second["backup_path"] != first["backup_path"]
    assert second["backup_relative_path"].endswith("-01.bak")
    assert Path(first["backup_path"]).read_text(encoding="utf-8") == "existing backup remains\n"


def test_backup_rejects_outside_root_before_backup(tmp_path, monkeypatch):
    outside = tmp_path.parent / "outside-dolphin-e2" / "GCPadNew.ini"
    outside.parent.mkdir(parents=True, exist_ok=True)
    outside.write_text(GCPAD_TEXT, encoding="utf-8")

    def fail_if_read(*args, **kwargs):
        raise AssertionError("Outside-root target must not be read")

    monkeypatch.setattr(Path, "read_bytes", fail_if_read)

    result = create_dolphin_gcpadnew_backup(
        tmp_path,
        {
            "path": str(outside),
            "absolute_path": str(outside.resolve()),
            "exists": True,
            "eligible_for_future_apply": True,
        },
        correlation_id="outside",
        timestamp_utc=FIXED_TIME,
    )

    assert result["status"] == "rejected"
    assert result["backup_path"] is None
    assert "outside drive_root" in result["warnings"][0]["reason"]


def test_backup_rejects_dolphin_ini(tmp_path, monkeypatch):
    dolphin_ini = _gcpad_path(tmp_path).parent / "Dolphin.ini"
    dolphin_ini.parent.mkdir(parents=True)
    dolphin_ini.write_text("[Core]\n", encoding="utf-8")

    def fail_if_read(*args, **kwargs):
        raise AssertionError("Dolphin.ini must not be read")

    monkeypatch.setattr(Path, "read_bytes", fail_if_read)

    result = create_dolphin_gcpadnew_backup(
        tmp_path,
        _candidate(tmp_path, dolphin_ini),
        correlation_id="dolphin-ini",
        timestamp_utc=FIXED_TIME,
    )

    assert result["status"] == "rejected"
    assert "GCPadNew.ini" in result["warnings"][0]["reason"]


def test_backup_rejects_non_gcpadnew_ini(tmp_path, monkeypatch):
    other_ini = _gcpad_path(tmp_path).parent / "Other.ini"
    other_ini.parent.mkdir(parents=True)
    other_ini.write_text("[GCPad1]\n", encoding="utf-8")

    def fail_if_read(*args, **kwargs):
        raise AssertionError("Non-GCPadNew.ini must not be read")

    monkeypatch.setattr(Path, "read_bytes", fail_if_read)

    result = create_dolphin_gcpadnew_backup(
        tmp_path,
        _candidate(tmp_path, other_ini),
        correlation_id="other",
        timestamp_utc=FIXED_TIME,
    )

    assert result["status"] == "rejected"
    assert result["backup_path"] is None
    assert "GCPadNew.ini" in result["warnings"][0]["reason"]


def test_backup_missing_source_returns_safe_failure(tmp_path):
    missing = _gcpad_path(tmp_path)

    result = create_dolphin_gcpadnew_backup(
        tmp_path,
        {
            "path": "Emulators/Dolphin Tri-Force/User/Config/GCPadNew.ini",
            "absolute_path": str(missing.resolve()),
            "exists": False,
            "eligible_for_future_apply": True,
        },
        correlation_id="missing",
        timestamp_utc=FIXED_TIME,
    )

    assert result["status"] == "rejected"
    assert result["pre_write_hash"] is None
    assert result["safety"]["writes_live_config"] is False


def test_backup_unreadable_source_returns_safe_failure(tmp_path, monkeypatch):
    gcpad_path = _write_gcpad(tmp_path)

    def fail_if_read(*args, **kwargs):
        raise OSError("read denied")

    monkeypatch.setattr(Path, "read_bytes", fail_if_read)

    result = create_dolphin_gcpadnew_backup(
        tmp_path,
        _candidate(tmp_path, gcpad_path),
        correlation_id="unreadable",
        timestamp_utc=FIXED_TIME,
    )

    assert result["status"] == "unreadable"
    assert result["pre_write_hash"] is None
    assert "read denied" in result["warnings"][0]["reason"]
    assert not (tmp_path / ".aa" / "backups").exists()


def test_backup_reads_only_allowed_gcpadnew(tmp_path, monkeypatch):
    gcpad_path = _write_gcpad(tmp_path)
    read_paths = []
    original_read_bytes = Path.read_bytes

    def track_read(self, *args, **kwargs):
        resolved = Path(self).resolve()
        if resolved != gcpad_path.resolve():
            raise AssertionError(f"Unexpected read: {resolved}")
        read_paths.append(resolved)
        return original_read_bytes(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_bytes", track_read)

    result = create_dolphin_gcpadnew_backup(
        tmp_path,
        _candidate(tmp_path, gcpad_path),
        correlation_id="read-boundary",
        timestamp_utc=FIXED_TIME,
    )

    assert result["status"] == "backed_up"
    assert read_paths == [gcpad_path.resolve()]


def test_backup_does_not_write_live_target_file(tmp_path):
    gcpad_path = _write_gcpad(tmp_path)
    before = gcpad_path.read_text(encoding="utf-8")

    result = create_dolphin_gcpadnew_backup(
        tmp_path,
        _candidate(tmp_path, gcpad_path),
        correlation_id="no-live-write",
        timestamp_utc=FIXED_TIME,
    )

    assert result["status"] == "backed_up"
    assert gcpad_path.read_text(encoding="utf-8") == before


def test_log_helper_appends_one_jsonl_entry(tmp_path):
    entry = {
        "timestamp": "2026-05-17T12:34:56.123456Z",
        "correlation_id": "log-correlation",
        "scope": "console_wizard",
        "action": "dolphin_gcpadnew_apply",
        "panel": "console_wizard",
        "persona": "wizard",
        "emulator": "dolphin",
        "config_type": "gcpadnew_ini",
        "target_path": "Emulators/Dolphin Tri-Force/User/Config/GCPadNew.ini",
        "backup_path": ".aa/backups/dolphin/gcpadnew/example.bak",
        "pre_hash": "pre",
        "post_hash": "post",
        "diff_summary": {"changed_key_count": 2, "changed_sections": ["GCPad1"]},
        "validation_status": "not_applicable_for_e2",
        "success": True,
        "result": "backup_created",
    }

    result = append_dolphin_gcpadnew_apply_log(tmp_path, entry)

    assert result["status"] == "logged"
    assert result["log_relative_path"] == ".aa/logs/changes.jsonl"
    log_lines = (tmp_path / ".aa" / "logs" / "changes.jsonl").read_text(
        encoding="utf-8"
    ).splitlines()
    assert len(log_lines) == 1
    assert json.loads(log_lines[0]) == entry


def test_log_helper_preserves_correlation_id_and_hash_fields(tmp_path):
    entry = {
        "correlation_id": "keep-me",
        "pre_hash": "abc",
        "post_hash": "def",
    }

    result = append_dolphin_gcpadnew_apply_log(tmp_path, entry)

    assert result["status"] == "logged"
    written = json.loads(
        (tmp_path / ".aa" / "logs" / "changes.jsonl").read_text(encoding="utf-8")
    )
    assert written["correlation_id"] == "keep-me"
    assert written["pre_hash"] == "abc"
    assert written["post_hash"] == "def"
    assert "timestamp" in written


def test_dolphin_backup_source_has_no_forbidden_imports_or_coupling():
    source_path = Path(dolphin_backup.__file__)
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
            "unlink",
            "generate_configs",
        }:
            forbidden_names.add(node.attr)

    assert imported_modules == {
        "__future__",
        "hashlib",
        "json",
        "re",
        "uuid",
        "datetime",
        "pathlib",
        "typing",
    }
    assert not any("adapter" in module for module in imported_modules)
    assert not any("chuck" in module for module in imported_modules)
    assert not any("frontend" in module for module in imported_modules)
    assert not any("router" in module for module in imported_modules)
    assert forbidden_names == set()
    assert "controls.json" not in source
    assert "gamepad_preferences.json" not in source
    assert "generate_configs(" not in source
    assert "LIVE_WRITE_DOMAIN_IDS" not in source


def test_dolphin_backup_does_not_expand_live_write_domains(tmp_path):
    gcpad_path = _write_gcpad(tmp_path)

    result = create_dolphin_gcpadnew_backup(
        tmp_path,
        _candidate(tmp_path, gcpad_path),
        correlation_id="live-write-boundary",
        timestamp_utc=FIXED_TIME,
    )

    assert result["status"] == "backed_up"
    assert result["safety"]["live_write_authority"] == "none"
    assert result["safety"]["expands_live_write_domain_ids"] is False
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }
