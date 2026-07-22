from pathlib import Path

from backend.services import wizard_config_writer as writer


def _fixture(tmp_path: Path) -> tuple[Path, Path, dict]:
    target = tmp_path / "qt-config.ini"
    target.write_bytes(b"[Controls]\r\nplayer_0_a = old\r\nkeep = yes\r\n")
    manifest = {"sanctioned_paths": ["qt-config.ini"]}
    return tmp_path, target, manifest


def test_apply_is_backup_atomic_readback_and_strict_audit(tmp_path: Path) -> None:
    drive_root, target, manifest = _fixture(tmp_path)

    result = writer.apply_wizard_config_patch(
        drive_root,
        "yuzu",
        {"player_0_a": "new"},
        manifest=manifest,
    )

    assert result["status"] == "applied"
    assert result["transactional"] is True
    assert result["readback_verified"] is True
    assert result["audit_log_written"] is True
    assert b"player_0_a = new" in target.read_bytes()
    assert (drive_root / result["backup_path"]).is_file()
    assert (drive_root / ".aa/logs/audit/changes.jsonl").is_file()


def test_apply_rolls_back_exact_bytes_when_strict_audit_fails(tmp_path: Path, monkeypatch) -> None:
    drive_root, target, manifest = _fixture(tmp_path)
    original = target.read_bytes()

    def fail_audit(*_args, **_kwargs):
        raise OSError("audit disk unavailable")

    monkeypatch.setattr(writer.audit_log, "append_strict", fail_audit)
    result = writer.apply_wizard_config_patch(
        drive_root,
        "yuzu",
        {"player_0_a": "new"},
        manifest=manifest,
    )

    assert result["status"] == "transaction_failed"
    assert result["rollback_verified"] is True
    assert target.read_bytes() == original
    assert "audit disk unavailable" in result["reason"]


def test_restore_keeps_distinct_pre_restore_backup_and_audits(tmp_path: Path) -> None:
    drive_root, target, manifest = _fixture(tmp_path)
    original = target.read_bytes()
    applied = writer.apply_wizard_config_patch(
        drive_root,
        "yuzu",
        {"player_0_a": "new"},
        manifest=manifest,
    )
    assert applied["status"] == "applied"

    result = writer.restore_wizard_config(
        drive_root,
        "yuzu",
        manifest=manifest,
    )

    assert result["status"] == "restored"
    assert result["transactional"] is True
    assert result["readback_verified"] is True
    assert result["audit_log_written"] is True
    assert result["restored_from"] != result["pre_restore_backup"]
    assert target.read_bytes() == original

def test_restore_rolls_back_exact_bytes_when_strict_audit_fails(tmp_path: Path, monkeypatch) -> None:
    drive_root, target, manifest = _fixture(tmp_path)
    applied = writer.apply_wizard_config_patch(
        drive_root,
        "yuzu",
        {"player_0_a": "new"},
        manifest=manifest,
    )
    assert applied["status"] == "applied"
    current = target.read_bytes()

    def fail_audit(*_args, **_kwargs):
        raise OSError("audit disk unavailable")

    monkeypatch.setattr(writer.audit_log, "append_strict", fail_audit)
    result = writer.restore_wizard_config(
        drive_root,
        "yuzu",
        manifest=manifest,
    )

    assert result["status"] == "transaction_failed"
    assert result["rollback_verified"] is True
    assert target.read_bytes() == current
