import ast
import json
from pathlib import Path

import pytest

import backend.services.dolphin_controller_config_apply as dolphin_apply
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS
from backend.services.dolphin_controller_config_apply import (
    apply_dolphin_controller_config_changes,
)


BASE_GCPAD_TEXT = (
    "[GCPad1]\n"
    "Buttons/A = `Button A`\n"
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


def _write_gcpad(root: Path, text: str = BASE_GCPAD_TEXT) -> Path:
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


def _fake_preview(root: Path, target: Path, *, status="proposed", proposed_text=None) -> dict:
    text = proposed_text or (
        "[GCPad1]\n"
        "Buttons/A = `Button 1`\n"
        "Buttons/B = `Button B`\n"
    )
    return {
        "status": status,
        "available": True,
        "chosen_path": str(target.relative_to(root)).replace("\\", "/")
        if _is_under_root(root, target)
        else str(target),
        "chosen_candidate": _candidate(root, target),
        "proposal": {
            "status": status,
            "proposed_text": text,
            "changes": [
                {
                    "section": "GCPad1",
                    "key": "Buttons/A",
                    "old_value": "`Button A`",
                    "new_value": "`Button 1`",
                }
            ],
            "change_summary": {
                "changed_sections": ["GCPad1"],
                "changed_keys": [{"section": "GCPad1", "key": "Buttons/A"}],
                "changed_key_count": 1,
            },
            "warnings": [],
        },
        "warnings": [],
    }


def test_apply_writes_only_chosen_eligible_gcpadnew(tmp_path):
    gcpad_path = _write_gcpad(tmp_path)
    dolphin_ini = gcpad_path.parent / "Dolphin.ini"
    dolphin_ini.write_text("[Core]\n", encoding="utf-8")

    result = apply_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
        correlation_id="apply-one",
        operator_id="operator-1",
    )

    assert result["status"] == "applied"
    assert result["write_completed"] is True
    assert "Buttons/A = `Button 1`" in gcpad_path.read_text(encoding="utf-8")
    assert dolphin_ini.read_text(encoding="utf-8") == "[Core]\n"
    assert result["chosen_relative_path"] == (
        "Emulators/Dolphin Tri-Force/User/Config/GCPadNew.ini"
    )
    assert result["validation"]["status"] == "passed"
    assert result["rollback"]["available"] is True
    assert Path(result["backup_path"]).exists()
    assert Path(result["backup_metadata_path"]).exists()
    assert result["safety"]["writes_live_config"] is True
    assert result["safety"]["writes_only_slice_a_chosen_gcpadnew"] is True


def test_apply_creates_backup_before_live_write(tmp_path, monkeypatch):
    gcpad_path = _write_gcpad(tmp_path)
    events = []
    original_backup = dolphin_apply.create_dolphin_gcpadnew_backup
    original_write = dolphin_apply._write_proposed_text

    def track_backup(*args, **kwargs):
        events.append("backup")
        return original_backup(*args, **kwargs)

    def track_write(*args, **kwargs):
        events.append("write")
        return original_write(*args, **kwargs)

    monkeypatch.setattr(dolphin_apply, "create_dolphin_gcpadnew_backup", track_backup)
    monkeypatch.setattr(dolphin_apply, "_write_proposed_text", track_write)

    result = apply_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
        correlation_id="order",
    )

    assert result["status"] == "applied"
    assert events[:2] == ["backup", "write"]
    assert Path(result["backup_path"]).read_text(encoding="utf-8") == BASE_GCPAD_TEXT
    assert "Buttons/A = `Button 1`" in gcpad_path.read_text(encoding="utf-8")


def test_no_changes_does_not_backup_write_or_log(tmp_path, monkeypatch):
    gcpad_path = _write_gcpad(tmp_path)
    before = gcpad_path.read_text(encoding="utf-8")

    def fail_if_called(*args, **kwargs):
        raise AssertionError("no_changes must not backup, write, or log")

    monkeypatch.setattr(dolphin_apply, "create_dolphin_gcpadnew_backup", fail_if_called)
    monkeypatch.setattr(dolphin_apply, "_write_proposed_text", fail_if_called)
    monkeypatch.setattr(dolphin_apply, "append_dolphin_gcpadnew_apply_log", fail_if_called)

    result = apply_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button A`"}},
        correlation_id="no-change",
    )

    assert result["status"] == "no_changes"
    assert result["write_completed"] is False
    assert result["rollback"]["available"] is False
    assert gcpad_path.read_text(encoding="utf-8") == before
    assert not (tmp_path / ".aa").exists()


def test_apply_rejects_outside_root_chosen_path(tmp_path, monkeypatch):
    outside = tmp_path.parent / "outside-e3a" / "GCPadNew.ini"
    outside.parent.mkdir(parents=True, exist_ok=True)
    outside.write_text(BASE_GCPAD_TEXT, encoding="utf-8")

    monkeypatch.setattr(
        dolphin_apply,
        "preview_dolphin_controller_config_changes",
        lambda *args, **kwargs: _fake_preview(tmp_path, outside),
    )

    result = apply_dolphin_controller_config_changes(tmp_path, {"GCPad1": {"Buttons/A": "`Button 1`"}})

    assert result["status"] == "rejected"
    assert result["write_completed"] is False
    assert "outside drive_root" in result["warnings"][-1]["reason"]


def test_apply_rejects_dolphin_ini(tmp_path, monkeypatch):
    dolphin_ini = _gcpad_path(tmp_path).parent / "Dolphin.ini"
    dolphin_ini.parent.mkdir(parents=True)
    dolphin_ini.write_text("[Core]\n", encoding="utf-8")

    monkeypatch.setattr(
        dolphin_apply,
        "preview_dolphin_controller_config_changes",
        lambda *args, **kwargs: _fake_preview(tmp_path, dolphin_ini),
    )

    result = apply_dolphin_controller_config_changes(tmp_path, {"GCPad1": {"Buttons/A": "`Button 1`"}})

    assert result["status"] == "rejected"
    assert "GCPadNew.ini" in result["warnings"][-1]["reason"]
    assert dolphin_ini.read_text(encoding="utf-8") == "[Core]\n"


@pytest.mark.parametrize("preview_status", ["missing", "unreadable", "invalid", "rejected"])
def test_apply_rejects_missing_unreadable_invalid_preview(tmp_path, monkeypatch, preview_status):
    monkeypatch.setattr(
        dolphin_apply,
        "preview_dolphin_controller_config_changes",
        lambda *args, **kwargs: {
            "status": preview_status,
            "available": False,
            "chosen_path": None,
            "chosen_candidate": None,
            "proposal": {},
            "warnings": [{"reason": preview_status}],
        },
    )

    result = apply_dolphin_controller_config_changes(tmp_path, {"GCPad1": {"Buttons/A": "`Button 1`"}})

    assert result["status"] == "rejected"
    assert result["write_completed"] is False
    assert result["rollback"]["available"] is False


def test_write_failure_returns_write_failed_with_rollback_reference(tmp_path, monkeypatch):
    _write_gcpad(tmp_path)

    def fail_write(*args, **kwargs):
        raise OSError("disk denied")

    monkeypatch.setattr(dolphin_apply, "_write_proposed_text", fail_write)

    result = apply_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
        correlation_id="write-fails",
    )

    assert result["status"] == "write_failed"
    assert result["write_completed"] is False
    assert result["rollback"]["available"] is True
    assert Path(result["backup_path"]).exists()
    assert "disk denied" in result["warnings"][-1]["reason"]


def test_post_write_hash_mismatch_returns_validation_failed(tmp_path, monkeypatch):
    _write_gcpad(tmp_path)

    monkeypatch.setattr(
        dolphin_apply,
        "_read_target_text",
        lambda path: "[GCPad1]\nButtons/A = `Wrong`\n",
    )

    result = apply_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
        correlation_id="hash-mismatch",
    )

    assert result["status"] == "validation_failed"
    assert result["write_completed"] is True
    assert "post_write_hash_does_not_match_intended_text" in result["validation"]["failures"]
    assert result["rollback"]["available"] is True


def test_parser_validation_failure_returns_validation_failed(tmp_path, monkeypatch):
    _write_gcpad(tmp_path)

    def parser_returns_empty(text):
        return {
            "status": "empty",
            "sections": {},
            "section_order": [],
            "warnings": [],
        }

    monkeypatch.setattr(dolphin_apply, "parse_dolphin_controller_config_text", parser_returns_empty)

    result = apply_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
        correlation_id="parser-fails",
    )

    assert result["status"] == "validation_failed"
    assert result["validation"]["parser_status"] == "empty"
    assert any("parser_status_not_parsed" in failure for failure in result["validation"]["failures"])


def test_expected_changed_keys_are_validated_after_write(tmp_path):
    _write_gcpad(tmp_path)

    result = apply_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`", "Buttons/X": "`Button X`"}},
        correlation_id="changed-keys",
    )

    assert result["status"] == "applied"
    assert result["validation"]["expected_changed_keys_present"] is True
    assert result["diff_summary"]["changed_key_count"] == 2


def test_log_entry_is_written_after_successful_apply(tmp_path):
    _write_gcpad(tmp_path)

    result = apply_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
        correlation_id="log-success",
        operator_id="dad",
    )

    assert result["status"] == "applied"
    log_path = tmp_path / ".aa" / "logs" / "changes.jsonl"
    entries = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["correlation_id"] == "log-success"
    assert entry["operator_id"] == "dad"
    assert entry["action"] == "dolphin_gcpadnew_apply"
    assert entry["emulator"] == "dolphin"
    assert entry["config_type"] == "gcpadnew_ini"
    assert entry["validation_status"] == "passed"
    assert entry["success"] is True
    assert entry["result"] == "applied"
    assert entry["pre_hash"] == result["pre_write_hash"]
    assert entry["post_hash"] == result["post_write_hash"]


def test_log_failure_returns_log_failed_with_rollback_reference(tmp_path, monkeypatch):
    _write_gcpad(tmp_path)

    monkeypatch.setattr(
        dolphin_apply,
        "append_dolphin_gcpadnew_apply_log",
        lambda *args, **kwargs: {
            "status": "log_failed",
            "warnings": [{"reason": "log denied"}],
        },
    )

    result = apply_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
        correlation_id="log-fails",
    )

    assert result["status"] == "log_failed"
    assert result["write_completed"] is True
    assert result["validation"]["status"] == "passed"
    assert result["rollback"]["available"] is True
    assert "log denied" in result["warnings"][-1]["reason"]


def test_rollback_reference_preserved_on_validation_failure(tmp_path, monkeypatch):
    _write_gcpad(tmp_path)
    monkeypatch.setattr(
        dolphin_apply,
        "_read_target_text",
        lambda path: "[GCPad1]\nButtons/A = `Wrong`\n",
    )

    result = apply_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
        correlation_id="rollback-validation",
    )

    assert result["status"] == "validation_failed"
    assert result["rollback"] == {
        "available": True,
        "backup_path": result["backup_path"],
        "backup_metadata_path": result["backup_metadata_path"],
        "target_path": result["rollback"]["target_path"],
        "instruction": "Restore backup_path to target_path after revalidating both paths.",
    }
    assert Path(result["rollback"]["backup_path"]).exists()


def test_dolphin_apply_source_has_no_forbidden_imports_or_coupling():
    source_path = Path(dolphin_apply.__file__)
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
        "re",
        "uuid",
        "datetime",
        "pathlib",
        "typing",
        "dolphin_controller_config_backup",
        "dolphin_controller_config_parser",
        "dolphin_controller_config_preview",
    }
    assert "backend.routers" not in imported_modules
    assert not any("chuck" in module for module in imported_modules)
    assert not any("frontend" in module for module in imported_modules)
    assert not any("adapter" in module for module in imported_modules)
    assert "config_ops" not in source
    assert "controls.json" not in source
    assert "gamepad_preferences.json" not in source
    assert "generate_configs(" not in source
    assert forbidden_names == set()


def test_dolphin_apply_does_not_expand_live_write_domains(tmp_path):
    _write_gcpad(tmp_path)

    result = apply_dolphin_controller_config_changes(
        tmp_path,
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
        correlation_id="live-write-boundary",
    )

    assert result["status"] == "applied"
    assert result["safety"]["live_write_authority"] == "dolphin_gcpadnew_only"
    assert result["safety"]["expands_live_write_domain_ids"] is False
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }
