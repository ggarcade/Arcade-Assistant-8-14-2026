import ast
import json
from pathlib import Path

import pytest

import backend.services.dolphin_controller_config_restore as dolphin_restore
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS
from backend.services.dolphin_controller_config_backup import create_dolphin_gcpadnew_backup
from backend.services.dolphin_controller_config_restore import restore_dolphin_gcpadnew_backup


ORIGINAL_GCPAD_TEXT = (
    "[GCPad1]\n"
    "Buttons/A = `Button A`\n"
    "Buttons/B = `Button B`\n"
)
CURRENT_GCPAD_TEXT = (
    "[GCPad1]\n"
    "Buttons/A = `Button 1`\n"
    "Buttons/B = `Button B`\n"
)


def _gcpad_path(root: Path) -> Path:
    return (
        root
        / "Emulators"
        / "Dolphin Tri-Force"
        / "User"
        / "Config"
        / "GCPadNew.ini"
    )


def _write_gcpad(root: Path, text: str = ORIGINAL_GCPAD_TEXT) -> Path:
    path = _gcpad_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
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


def _make_restore_fixture(root: Path) -> tuple[Path, dict]:
    gcpad_path = _write_gcpad(root, ORIGINAL_GCPAD_TEXT)
    backup = create_dolphin_gcpadnew_backup(
        root,
        _candidate(root, gcpad_path),
        correlation_id="original-backup",
    )
    assert backup["status"] == "backed_up"
    gcpad_path.write_text(CURRENT_GCPAD_TEXT, encoding="utf-8")
    return gcpad_path, backup


def _restore(root: Path, gcpad_path: Path, backup: dict, **kwargs) -> dict:
    return restore_dolphin_gcpadnew_backup(
        root,
        target_path=gcpad_path,
        backup_path=backup["backup_path"],
        backup_metadata_path=backup["metadata_path"],
        correlation_id="restore-one",
        **kwargs,
    )


def _rewrite_metadata(metadata_path: Path, **updates) -> None:
    payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    payload.update(updates)
    metadata_path.write_text(json.dumps(payload), encoding="utf-8")


def test_restore_writes_only_validated_gcpadnew(tmp_path):
    gcpad_path, backup = _make_restore_fixture(tmp_path)
    dolphin_ini = gcpad_path.parent / "Dolphin.ini"
    dolphin_ini.write_text("[Core]\n", encoding="utf-8")

    result = restore_dolphin_gcpadnew_backup(
        tmp_path,
        target_path=gcpad_path,
        backup_path=backup["backup_path"],
        backup_metadata_path=backup["metadata_path"],
        correlation_id="restore-success",
        operator_id="operator-1",
    )

    assert result["status"] == "restored"
    assert result["write_completed"] is True
    assert gcpad_path.read_text(encoding="utf-8") == ORIGINAL_GCPAD_TEXT
    assert dolphin_ini.read_text(encoding="utf-8") == "[Core]\n"
    assert result["target_relative_path"] == (
        "Emulators/Dolphin Tri-Force/User/Config/GCPadNew.ini"
    )
    assert result["validation"]["status"] == "passed"
    assert result["rollback"]["available"] is True
    assert Path(result["pre_restore_backup_path"]).exists()
    assert Path(result["pre_restore_backup_metadata_path"]).exists()
    assert result["safety"]["writes_live_config"] is True
    assert result["safety"]["live_write_authority"] == "dolphin_gcpadnew_restore_only"


def test_restore_rejects_outside_root_target(tmp_path, monkeypatch):
    gcpad_path, backup = _make_restore_fixture(tmp_path)
    outside = tmp_path.parent / "outside-e3b" / "User" / "Config" / "GCPadNew.ini"
    outside.parent.mkdir(parents=True, exist_ok=True)
    outside.write_text(CURRENT_GCPAD_TEXT, encoding="utf-8")

    def fail_if_write(*args, **kwargs):
        raise AssertionError("outside-root target must not be written")

    monkeypatch.setattr(dolphin_restore, "_write_backup_bytes", fail_if_write)

    result = restore_dolphin_gcpadnew_backup(
        tmp_path,
        target_path=outside,
        backup_path=backup["backup_path"],
        backup_metadata_path=backup["metadata_path"],
        correlation_id="outside-target",
    )

    assert result["status"] == "rejected"
    assert result["write_completed"] is False
    assert gcpad_path.read_text(encoding="utf-8") == CURRENT_GCPAD_TEXT
    assert "outside drive_root" in result["warnings"][0]["reason"]


@pytest.mark.parametrize("file_name", ["Dolphin.ini", "Other.ini"])
def test_restore_rejects_dolphin_ini_and_non_gcpadnew_targets(tmp_path, monkeypatch, file_name):
    _gcpad_path(tmp_path).parent.mkdir(parents=True)
    blocked_target = _gcpad_path(tmp_path).parent / file_name
    blocked_target.write_text("[Core]\n", encoding="utf-8")
    _, backup = _make_restore_fixture(tmp_path)

    def fail_if_write(*args, **kwargs):
        raise AssertionError("non-GCPadNew target must not be written")

    monkeypatch.setattr(dolphin_restore, "_write_backup_bytes", fail_if_write)

    result = restore_dolphin_gcpadnew_backup(
        tmp_path,
        target_path=blocked_target,
        backup_path=backup["backup_path"],
        backup_metadata_path=backup["metadata_path"],
        correlation_id="blocked-target",
    )

    assert result["status"] == "rejected"
    assert result["write_completed"] is False
    assert "GCPadNew.ini" in result["warnings"][0]["reason"]
    assert blocked_target.read_text(encoding="utf-8") == "[Core]\n"


def test_restore_rejects_backup_outside_dolphin_backup_root(tmp_path, monkeypatch):
    gcpad_path = _write_gcpad(tmp_path, CURRENT_GCPAD_TEXT)
    backup_path = tmp_path / ".aa" / "backups" / "other" / "20260517" / "GCPadNew.ini.bak"
    backup_path.parent.mkdir(parents=True)
    backup_path.write_text(ORIGINAL_GCPAD_TEXT, encoding="utf-8")
    metadata_path = backup_path.with_suffix(backup_path.suffix + ".metadata.json")
    metadata_path.write_text("{}", encoding="utf-8")

    def fail_if_write(*args, **kwargs):
        raise AssertionError("backup outside Dolphin backup root must not be restored")

    monkeypatch.setattr(dolphin_restore, "_write_backup_bytes", fail_if_write)

    result = restore_dolphin_gcpadnew_backup(
        tmp_path,
        target_path=gcpad_path,
        backup_path=backup_path,
        backup_metadata_path=metadata_path,
        correlation_id="outside-backup-root",
    )

    assert result["status"] == "rejected"
    assert result["write_completed"] is False
    assert "dolphin/gcpadnew" in result["warnings"][0]["reason"]


def test_restore_rejects_missing_backup(tmp_path):
    gcpad_path = _write_gcpad(tmp_path, CURRENT_GCPAD_TEXT)
    missing_backup = (
        tmp_path
        / ".aa"
        / "backups"
        / "dolphin"
        / "gcpadnew"
        / "20260517"
        / "missing_GCPadNew.ini.bak"
    )

    result = restore_dolphin_gcpadnew_backup(
        tmp_path,
        target_path=gcpad_path,
        backup_path=missing_backup,
        backup_metadata_path=missing_backup.with_suffix(".bak.metadata.json"),
        correlation_id="missing-backup",
    )

    assert result["status"] == "backup_missing"
    assert result["write_completed"] is False
    assert gcpad_path.read_text(encoding="utf-8") == CURRENT_GCPAD_TEXT


def test_restore_rejects_missing_metadata(tmp_path):
    gcpad_path, backup = _make_restore_fixture(tmp_path)
    metadata_path = Path(backup["metadata_path"])
    metadata_path.unlink()

    result = restore_dolphin_gcpadnew_backup(
        tmp_path,
        target_path=gcpad_path,
        backup_path=backup["backup_path"],
        backup_metadata_path=metadata_path,
        correlation_id="missing-metadata",
    )

    assert result["status"] == "metadata_mismatch"
    assert result["write_completed"] is False
    assert "metadata sidecar is missing" in result["warnings"][0]["reason"]
    assert gcpad_path.read_text(encoding="utf-8") == CURRENT_GCPAD_TEXT


def test_restore_rejects_metadata_target_mismatch(tmp_path):
    gcpad_path, backup = _make_restore_fixture(tmp_path)
    metadata_path = Path(backup["metadata_path"])
    _rewrite_metadata(
        metadata_path,
        target_path=str(gcpad_path.parent / "Dolphin.ini"),
        target_relative_path="Emulators/Dolphin Tri-Force/User/Config/Dolphin.ini",
    )

    result = _restore(tmp_path, gcpad_path, backup)

    assert result["status"] == "metadata_mismatch"
    assert result["write_completed"] is False
    assert any("metadata_target_path_mismatch" in item["reason"] for item in result["warnings"])


def test_restore_rejects_metadata_backup_mismatch(tmp_path):
    gcpad_path, backup = _make_restore_fixture(tmp_path)
    metadata_path = Path(backup["metadata_path"])
    other_backup = metadata_path.parent / "other_GCPadNew.ini.bak"
    _rewrite_metadata(
        metadata_path,
        backup_path=str(other_backup),
        backup_relative_path=".aa/backups/dolphin/gcpadnew/20260517/other_GCPadNew.ini.bak",
    )

    result = _restore(tmp_path, gcpad_path, backup)

    assert result["status"] == "metadata_mismatch"
    assert result["write_completed"] is False
    assert any("metadata_backup_path_mismatch" in item["reason"] for item in result["warnings"])


def test_restore_rejects_metadata_hash_mismatch(tmp_path):
    gcpad_path, backup = _make_restore_fixture(tmp_path)
    _rewrite_metadata(Path(backup["metadata_path"]), pre_write_hash="wrong")

    result = _restore(tmp_path, gcpad_path, backup)

    assert result["status"] == "metadata_mismatch"
    assert result["write_completed"] is False
    assert any("metadata_pre_write_hash_mismatch" in item["reason"] for item in result["warnings"])


def test_restore_creates_pre_restore_backup_before_live_write(tmp_path, monkeypatch):
    gcpad_path, backup = _make_restore_fixture(tmp_path)
    events = []
    original_backup = dolphin_restore.create_dolphin_gcpadnew_backup
    original_write = dolphin_restore._write_backup_bytes

    def track_backup(*args, **kwargs):
        events.append("pre_restore_backup")
        return original_backup(*args, **kwargs)

    def track_write(*args, **kwargs):
        events.append("write")
        return original_write(*args, **kwargs)

    monkeypatch.setattr(dolphin_restore, "create_dolphin_gcpadnew_backup", track_backup)
    monkeypatch.setattr(dolphin_restore, "_write_backup_bytes", track_write)

    result = _restore(tmp_path, gcpad_path, backup)

    assert result["status"] == "restored"
    assert events[:2] == ["pre_restore_backup", "write"]
    assert Path(result["pre_restore_backup_path"]).read_text(encoding="utf-8") == CURRENT_GCPAD_TEXT
    assert gcpad_path.read_text(encoding="utf-8") == ORIGINAL_GCPAD_TEXT


def test_write_failure_preserves_pre_restore_rollback_reference(tmp_path, monkeypatch):
    gcpad_path, backup = _make_restore_fixture(tmp_path)

    def fail_write(*args, **kwargs):
        raise OSError("restore denied")

    monkeypatch.setattr(dolphin_restore, "_write_backup_bytes", fail_write)

    result = _restore(tmp_path, gcpad_path, backup)

    assert result["status"] == "write_failed"
    assert result["write_completed"] is False
    assert result["rollback"]["available"] is True
    assert Path(result["rollback"]["backup_path"]).exists()
    assert result["rollback"]["backup_path"] == result["pre_restore_backup_path"]
    assert "restore denied" in result["warnings"][-1]["reason"]


def test_restored_hash_mismatch_returns_validation_failed(tmp_path, monkeypatch):
    gcpad_path, backup = _make_restore_fixture(tmp_path)

    def corrupt_write(path, value):
        path.write_bytes(value)
        path.write_text("[GCPad1]\nButtons/A = `Wrong`\n", encoding="utf-8")

    monkeypatch.setattr(dolphin_restore, "_write_backup_bytes", corrupt_write)

    result = _restore(tmp_path, gcpad_path, backup)

    assert result["status"] == "validation_failed"
    assert result["write_completed"] is True
    assert result["rollback"]["available"] is True
    assert "restored_hash_does_not_match_backup" in result["validation"]["failures"]


def test_parser_failure_returns_validation_failed(tmp_path, monkeypatch):
    gcpad_path, backup = _make_restore_fixture(tmp_path)

    def parser_returns_empty(text):
        return {
            "status": "empty",
            "sections": {},
            "section_order": [],
            "warnings": [],
        }

    monkeypatch.setattr(dolphin_restore, "parse_dolphin_controller_config_text", parser_returns_empty)

    result = _restore(tmp_path, gcpad_path, backup)

    assert result["status"] == "validation_failed"
    assert result["write_completed"] is True
    assert result["validation"]["parser_status"] == "empty"
    assert any("parser_status_not_parsed" in failure for failure in result["validation"]["failures"])


def test_successful_restore_writes_one_jsonl_log_entry(tmp_path):
    gcpad_path, backup = _make_restore_fixture(tmp_path)

    result = restore_dolphin_gcpadnew_backup(
        tmp_path,
        target_path=gcpad_path,
        backup_path=backup["backup_path"],
        backup_metadata_path=backup["metadata_path"],
        correlation_id="log-restore",
        operator_id="dad",
    )

    assert result["status"] == "restored"
    log_path = tmp_path / ".aa" / "logs" / "changes.jsonl"
    entries = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["correlation_id"] == "log-restore"
    assert entry["operator_id"] == "dad"
    assert entry["action"] == "dolphin_gcpadnew_restore"
    assert entry["emulator"] == "dolphin"
    assert entry["config_type"] == "gcpadnew_ini"
    assert entry["target_path"] == result["target_relative_path"]
    assert entry["backup_path"] == result["backup_relative_path"]
    assert entry["pre_restore_backup_path"] == Path(
        result["pre_restore_backup_path"]
    ).relative_to(tmp_path).as_posix()
    assert entry["pre_restore_hash"] == result["pre_restore_hash"]
    assert entry["restored_hash"] == result["restored_hash"]
    assert entry["validation_status"] == "passed"
    assert entry["success"] is True
    assert entry["result"] == "restored"


def test_log_failure_returns_log_failed_with_write_completed(tmp_path, monkeypatch):
    gcpad_path, backup = _make_restore_fixture(tmp_path)

    monkeypatch.setattr(
        dolphin_restore,
        "append_dolphin_gcpadnew_apply_log",
        lambda *args, **kwargs: {
            "status": "log_failed",
            "warnings": [{"reason": "log denied"}],
        },
    )

    result = _restore(tmp_path, gcpad_path, backup)

    assert result["status"] == "log_failed"
    assert result["write_completed"] is True
    assert result["validation"]["status"] == "passed"
    assert result["rollback"]["available"] is True
    assert "log denied" in result["warnings"][-1]["reason"]


def test_dolphin_restore_source_has_no_forbidden_imports_or_coupling():
    source_path = Path(dolphin_restore.__file__)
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
        "dolphin_controller_config_backup",
        "dolphin_controller_config_parser",
    }
    assert "backend.routers" not in imported_modules
    assert not any("adapter" in module for module in imported_modules)
    assert not any("chuck" in module for module in imported_modules)
    assert not any("frontend" in module for module in imported_modules)
    assert "config_ops" not in source
    assert "backend/services/backup.py" not in source
    assert "controls.json" not in source
    assert "gamepad_preferences.json" not in source
    assert "generate_configs(" not in source
    assert forbidden_names == set()


def test_dolphin_restore_does_not_expand_live_write_domains(tmp_path):
    gcpad_path, backup = _make_restore_fixture(tmp_path)

    result = _restore(tmp_path, gcpad_path, backup)

    assert result["status"] == "restored"
    assert result["safety"]["expands_live_write_domain_ids"] is False
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }
