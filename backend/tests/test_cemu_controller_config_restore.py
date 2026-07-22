import ast
from datetime import datetime, timezone
import hashlib
import inspect
import json
import os
from pathlib import Path

import pytest

import backend.services.cemu_controller_config_restore as cemu_restore
from backend.services.cemu_controller_config_restore import (
    REQUIRED_RESTORE_CONFIRMATION_PHRASE,
    restore_cemu_controller_profile,
)
from backend.services.cemu_environmental_proof import build_cemu_environmental_proof
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS


BACKUP_XML = """<?xml version="1.0" encoding="utf-8"?>
<controllerProfile name="Arcade P1">
  <type>Wii U GamePad</type>
  <api>XInput</api>
  <device>Arcade Encoder</device>
  <mappings>
    <button name="ButtonA">button_0</button>
  </mappings>
</controllerProfile>
"""

LIVE_XML = BACKUP_XML.replace("button_0", "button_9")
FIXED_NOW = datetime(2026, 5, 18, 15, 30, 12, 123456, tzinfo=timezone.utc)
FIXED_STAMP = "20260518T153012123456Z"


def _target_path(root: Path) -> Path:
    return (
        root
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller0.xml"
    )


def _backup_bak_path(root: Path) -> Path:
    return (
        root
        / ".aa"
        / "backups"
        / "cemu"
        / "controller_profile_xml"
        / "20260518"
        / "controller0.xml.bak"
    )


def _metadata_path(root: Path) -> Path:
    return _backup_bak_path(root).with_name("controller0.xml.bak.metadata.json")


def _restore_audit_log_path(root: Path) -> Path:
    return root / ".aa" / "audit" / "cemu" / "restore_log.jsonl"


def _apply_audit_log_path(root: Path) -> Path:
    return root / ".aa" / "audit" / "cemu" / "apply_log.jsonl"


def _write_cemu_environment(
    root: Path,
    *,
    target_text: str = LIVE_XML,
    target_exists: bool = True,
) -> Path:
    cemu_root = root / "LaunchBox" / "Emulators" / "Cemu"
    target_path = cemu_root / "controllerProfiles" / "controller0.xml"
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if target_exists:
        target_path.write_text(target_text, encoding="utf-8")

    (cemu_root / "Cemu.exe").write_bytes(b"")
    (cemu_root / "settings.xml").write_text("<settings />\n", encoding="utf-8")
    game_profiles = cemu_root / "gameProfiles"
    game_profiles.mkdir(parents=True, exist_ok=True)
    (game_profiles / "0005000010100000.ini").write_text("[Controller]\n", encoding="utf-8")

    launchbox_data = root / "LaunchBox" / "Data"
    launchbox_data.mkdir(parents=True, exist_ok=True)
    (launchbox_data / "Emulators.xml").write_text(
        """<LaunchBox>
  <Emulator>
    <Title>Cemu</Title>
    <ApplicationPath>Emulators\\Cemu\\Cemu.exe</ApplicationPath>
    <WorkingFolder>Emulators\\Cemu</WorkingFolder>
    <CommandLine>-g "%romfile%" -f</CommandLine>
  </Emulator>
</LaunchBox>
""",
        encoding="utf-8",
    )
    (launchbox_data / "LaunchBox.xml").write_text("<LaunchBox />\n", encoding="utf-8")
    platforms = launchbox_data / "Platforms"
    platforms.mkdir(parents=True, exist_ok=True)
    (platforms / "Nintendo Wii U.xml").write_text("<LaunchBox />\n", encoding="utf-8")
    return target_path


def _write_backup_metadata(
    root: Path,
    *,
    target_path: Path,
    backup_bytes: bytes = BACKUP_XML.encode("utf-8"),
    config_kind: str = "controller_profile_xml",
    backup_schema: str = "cemu_controller_config_backup_v1",
    proof_hash: str | None = None,
    sha256_before: str | None = None,
    backup_path: Path | None = None,
    metadata_path: Path | None = None,
) -> Path:
    if proof_hash is None:
        proof_hash = build_cemu_environmental_proof(root, running_process_names=[])["proof_hash"]
    if sha256_before is None:
        sha256_before = hashlib.sha256(backup_bytes).hexdigest()

    backup_path = backup_path or _backup_bak_path(root)
    metadata_path = metadata_path or _metadata_path(root)
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    backup_path.write_bytes(backup_bytes)
    metadata_path.write_text(
        json.dumps(
            {
                "backup_schema": backup_schema,
                "emulator": "cemu",
                "config_kind": config_kind,
                "original_path": str(target_path.resolve()),
                "original_relative_path": target_path.resolve().relative_to(root).as_posix(),
                "backup_path": str(backup_path.resolve()),
                "backup_relative_path": backup_path.resolve().relative_to(root).as_posix(),
                "metadata_path": str(metadata_path.resolve()),
                "metadata_relative_path": metadata_path.resolve().relative_to(root).as_posix(),
                "sha256_before": sha256_before,
                "bytes_copied": len(backup_bytes),
                "created_at": "2026-05-18T15:00:00Z",
                "generated_by": "cemu_controller_config_backup_v1",
                "live_write_authority": "none",
                "restore_eligible": True,
                "environmental_proof_hash": proof_hash,
                "environmental_proof_schema_version": "cemu_environmental_proof.v1",
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return metadata_path


def _write_happy_path_fixture(root: Path) -> tuple[Path, Path]:
    target_path = _write_cemu_environment(root)
    metadata_path = _write_backup_metadata(root, target_path=target_path)
    return target_path, metadata_path


def _restore(root: Path, metadata_path: Path, **kwargs):
    return restore_cemu_controller_profile(
        root,
        backup_metadata_path=metadata_path,
        operator_consent=kwargs.pop("operator_consent", True),
        operator_confirmation_phrase=kwargs.pop(
            "operator_confirmation_phrase",
            REQUIRED_RESTORE_CONFIRMATION_PHRASE,
        ),
        accept_environmental_proof_drift=kwargs.pop("accept_environmental_proof_drift", False),
        running_process_names=kwargs.pop("running_process_names", []),
        **kwargs,
    )


def _audit_lines(root: Path):
    return [
        json.loads(line)
        for line in _restore_audit_log_path(root).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def test_happy_path_restores_target_writes_pre_restore_backup_and_audit_log(tmp_path):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    metadata_before = metadata_path.read_bytes()
    live_before = target_path.read_bytes()

    result = _restore(tmp_path, metadata_path)

    assert result["status"] == "restored"
    assert result["restore_succeeded"] is True
    assert target_path.read_bytes() == BACKUP_XML.encode("utf-8")
    assert result["sha256_before_restore"] == hashlib.sha256(live_before).hexdigest()
    assert result["sha256_backup_bak"] == hashlib.sha256(BACKUP_XML.encode("utf-8")).hexdigest()
    assert result["sha256_after_restore"] == result["sha256_backup_bak"]
    assert result["bytes_written"] == len(BACKUP_XML.encode("utf-8"))
    assert result["pre_restore_backup_written"] is True
    assert Path(result["pre_restore_backup_path"]).read_bytes() == live_before
    pre_restore_metadata = json.loads(Path(result["pre_restore_metadata_path"]).read_text(encoding="utf-8"))
    assert pre_restore_metadata["backup_schema"] == "cemu_controller_config_backup_v1"
    assert pre_restore_metadata["pre_restore_for_metadata_path"] == str(metadata_path.resolve())
    assert result["audit_log_written"] is True
    assert _restore_audit_log_path(tmp_path).exists()
    assert not _apply_audit_log_path(tmp_path).exists()
    assert metadata_path.read_bytes() == metadata_before


def test_refuses_when_operator_consent_missing(tmp_path):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    before = target_path.read_bytes()

    result = _restore(tmp_path, metadata_path, operator_consent=False)

    assert result["status"] == "operator_consent_missing"
    assert result["restore_succeeded"] is False
    assert target_path.read_bytes() == before
    assert not _restore_audit_log_path(tmp_path).exists()


def test_refuses_when_confirmation_phrase_wrong(tmp_path):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    before = target_path.read_bytes()

    result = _restore(tmp_path, metadata_path, operator_confirmation_phrase="WRONG")

    assert result["status"] == "operator_confirmation_phrase_mismatch"
    assert result["confirmation_phrase_provided"] is True
    assert REQUIRED_RESTORE_CONFIRMATION_PHRASE not in json.dumps(result, default=str)
    assert target_path.read_bytes() == before


def test_refuses_when_confirmation_phrase_empty(tmp_path):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)

    result = _restore(tmp_path, metadata_path, operator_confirmation_phrase="")

    assert result["status"] == "operator_confirmation_phrase_mismatch"
    assert result["confirmation_phrase_provided"] is False
    assert target_path.read_text(encoding="utf-8") == LIVE_XML


def test_refuses_when_confirmation_phrase_wrong_case(tmp_path):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)

    result = _restore(
        tmp_path,
        metadata_path,
        operator_confirmation_phrase=REQUIRED_RESTORE_CONFIRMATION_PHRASE.lower(),
    )

    assert result["status"] == "operator_confirmation_phrase_mismatch"
    assert target_path.read_text(encoding="utf-8") == LIVE_XML


def test_refuses_when_cemu_exe_is_running(tmp_path):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)

    result = _restore(tmp_path, metadata_path, running_process_names=["Cemu.exe"])

    assert result["status"] == "cemu_process_not_dead"
    assert any(warning["code"] == "cemu_process_not_dead" for warning in result["warnings"])
    assert target_path.read_text(encoding="utf-8") == LIVE_XML


def test_refuses_when_backup_metadata_is_settings_xml(tmp_path):
    settings_path = tmp_path / "LaunchBox" / "Emulators" / "Cemu" / "settings.xml"
    _write_cemu_environment(tmp_path)
    metadata_path = _write_backup_metadata(
        tmp_path,
        target_path=settings_path,
        backup_bytes=b"<settings />\n",
        config_kind="cemu_settings",
    )

    result = _restore(tmp_path, metadata_path)

    assert result["status"] == "unsupported_config_kind"
    assert result["restore_succeeded"] is False


def test_refuses_when_backup_metadata_path_is_outside_drive_root(tmp_path):
    _write_cemu_environment(tmp_path)
    outside = tmp_path.parent / "outside-cemu-restore.metadata.json"
    outside.write_text("{}\n", encoding="utf-8")

    result = _restore(tmp_path, outside)

    assert result["status"] == "metadata_outside_drive_root"
    assert result["restore_succeeded"] is False


def test_refuses_when_backup_metadata_schema_is_unknown(tmp_path):
    target_path = _write_cemu_environment(tmp_path)
    metadata_path = _write_backup_metadata(
        tmp_path,
        target_path=target_path,
        backup_schema="unknown_schema",
    )

    result = _restore(tmp_path, metadata_path)

    assert result["status"] == "backup_schema_mismatch"
    assert target_path.read_text(encoding="utf-8") == LIVE_XML


def test_refuses_when_backup_bak_is_missing(tmp_path):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    _backup_bak_path(tmp_path).unlink()

    result = _restore(tmp_path, metadata_path)

    assert result["status"] == "backup_bak_missing_or_corrupt"
    assert target_path.read_text(encoding="utf-8") == LIVE_XML


def test_refuses_when_backup_bak_hash_mismatches_metadata(tmp_path):
    target_path = _write_cemu_environment(tmp_path)
    metadata_path = _write_backup_metadata(
        tmp_path,
        target_path=target_path,
        backup_bytes=b"corrupt backup\n",
        sha256_before=hashlib.sha256(BACKUP_XML.encode("utf-8")).hexdigest(),
    )

    result = _restore(tmp_path, metadata_path)

    assert result["status"] == "backup_bak_missing_or_corrupt"
    assert target_path.read_text(encoding="utf-8") == LIVE_XML


def test_refuses_when_environmental_proof_drifted_without_operator_acceptance(tmp_path):
    target_path = _write_cemu_environment(tmp_path)
    metadata_path = _write_backup_metadata(
        tmp_path,
        target_path=target_path,
        proof_hash="stale-proof-hash",
    )

    result = _restore(tmp_path, metadata_path)

    assert result["status"] == "environmental_proof_drifted"
    assert result["environmental_proof_hash_matched_metadata"] is False
    assert target_path.read_text(encoding="utf-8") == LIVE_XML


def test_proceeds_when_environmental_proof_drift_is_accepted(tmp_path):
    target_path = _write_cemu_environment(tmp_path)
    metadata_path = _write_backup_metadata(
        tmp_path,
        target_path=target_path,
        proof_hash="stale-proof-hash",
    )

    result = _restore(tmp_path, metadata_path, accept_environmental_proof_drift=True)

    assert result["status"] == "restored"
    assert result["restore_succeeded"] is True
    assert target_path.read_text(encoding="utf-8") == BACKUP_XML
    assert any(warning["code"] == "environmental_proof_drifted" for warning in result["warnings"])


def test_refuses_when_pre_restore_backup_write_fails(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    before = target_path.read_bytes()

    def fail_pre_restore_backup(path, value):
        raise OSError("pre-restore backup denied")

    monkeypatch.setattr(cemu_restore, "_write_bytes_exclusive", fail_pre_restore_backup)

    result = _restore(tmp_path, metadata_path)

    assert result["status"] == "pre_restore_backup_failed"
    assert result["restore_succeeded"] is False
    assert target_path.read_bytes() == before
    assert any("pre-restore backup denied" in warning["reason"] for warning in result["warnings"])


def test_refuses_when_temp_path_already_exists(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    monkeypatch.setattr(cemu_restore, "_utc_now", lambda: FIXED_NOW)
    temp_path = target_path.parent / f"{target_path.name}.restore.tmp.{FIXED_STAMP}"
    temp_path.write_text("occupied\n", encoding="utf-8")

    result = _restore(tmp_path, metadata_path)

    assert result["status"] == "temp_path_already_exists"
    assert target_path.read_text(encoding="utf-8") == LIVE_XML
    assert temp_path.read_text(encoding="utf-8") == "occupied\n"


def test_fsync_failure_cleans_temp_and_keeps_target_unchanged(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    before = target_path.read_bytes()

    def fail_fsync(*args, **kwargs):
        raise OSError("fsync denied")

    monkeypatch.setattr(cemu_restore.os, "fsync", fail_fsync)

    result = _restore(tmp_path, metadata_path)

    assert result["status"] == "temp_write_failed"
    assert result["temp_cleanup_attempted"] is True
    assert result["temp_cleanup_succeeded"] is True
    assert not Path(result["temp_path"]).exists()
    assert target_path.read_bytes() == before


def test_replace_failure_cleans_temp_and_keeps_target_unchanged(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    before = target_path.read_bytes()

    def fail_replace(*args, **kwargs):
        raise OSError("replace denied")

    monkeypatch.setattr(cemu_restore.os, "replace", fail_replace)

    result = _restore(tmp_path, metadata_path)

    assert result["status"] == "replace_failed"
    assert result["temp_cleanup_attempted"] is True
    assert result["temp_cleanup_succeeded"] is True
    assert not Path(result["temp_path"]).exists()
    assert target_path.read_bytes() == before


def test_atomicity_target_changes_only_at_replace(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    old_bytes = target_path.read_bytes()
    backup_bytes = BACKUP_XML.encode("utf-8")
    original_replace = os.replace
    observations = []

    def observing_replace(src, dst):
        observations.append(("before", Path(dst).read_bytes()))
        original_replace(src, dst)
        observations.append(("after", Path(dst).read_bytes()))

    monkeypatch.setattr(cemu_restore.os, "replace", observing_replace)

    result = _restore(tmp_path, metadata_path)

    assert result["status"] == "restored"
    assert observations == [("before", old_bytes), ("after", backup_bytes)]


def test_original_backup_metadata_immutable_on_happy_path_and_refusal(tmp_path):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    happy_before = metadata_path.read_bytes()
    happy = _restore(tmp_path, metadata_path)
    happy_after = metadata_path.read_bytes()

    target_path.write_text(LIVE_XML, encoding="utf-8")
    refusal_metadata = _write_backup_metadata(tmp_path, target_path=target_path)
    refusal_before = refusal_metadata.read_bytes()
    refusal = _restore(tmp_path, refusal_metadata, operator_confirmation_phrase="WRONG")
    refusal_after = refusal_metadata.read_bytes()

    assert happy["status"] == "restored"
    assert happy_after == happy_before
    assert refusal["status"] == "operator_confirmation_phrase_mismatch"
    assert refusal_after == refusal_before


def test_original_target_path_is_never_opened_for_direct_write(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    original_open = Path.open

    def fail_if_target_is_opened_for_write(self, mode="r", *args, **kwargs):
        if Path(self).resolve() == target_path.resolve() and any(flag in mode for flag in ("w", "a", "x", "+")):
            raise AssertionError("Target file must not be opened directly for write")
        return original_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_if_target_is_opened_for_write)

    result = _restore(tmp_path, metadata_path)

    assert result["status"] == "restored"
    assert target_path.read_text(encoding="utf-8") == BACKUP_XML


def test_restore_audit_log_line_shape_timestamp_and_separate_file(tmp_path):
    _, metadata_path = _write_happy_path_fixture(tmp_path)

    result = _restore(tmp_path, metadata_path)
    audit_line = _audit_lines(tmp_path)[0]

    assert result["status"] == "restored"
    assert set(audit_line) == {
        "utc_iso",
        "target_relative_path",
        "backup_metadata_relative_path",
        "backup_bak_relative_path",
        "sha256_before_restore",
        "sha256_after_restore",
        "sha256_backup_bak",
        "environmental_proof_hash_before",
        "environmental_proof_hash_after",
        "operator_consent",
        "confirmation_phrase_provided",
        "accept_environmental_proof_drift",
        "status",
        "restore_schema_version",
        "generated_by",
    }
    assert audit_line["utc_iso"].endswith("Z")
    datetime.fromisoformat(audit_line["utc_iso"].replace("Z", "+00:00"))
    assert isinstance(audit_line["confirmation_phrase_provided"], bool)
    assert REQUIRED_RESTORE_CONFIRMATION_PHRASE not in json.dumps(audit_line)
    assert _restore_audit_log_path(tmp_path).name == "restore_log.jsonl"
    assert not _apply_audit_log_path(tmp_path).exists()


def test_audit_log_failure_after_replace_reports_truth(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)

    def fail_audit(*args, **kwargs):
        raise OSError("audit denied")

    monkeypatch.setattr(cemu_restore, "_append_restore_audit_log_line", fail_audit)

    result = _restore(tmp_path, metadata_path)

    assert result["status"] == "audit_log_failed_rolled_back"
    assert result["restore_succeeded"] is False
    assert result["rollback_succeeded"] is True
    assert target_path.read_text(encoding="utf-8") == LIVE_XML
    assert result["audit_log_written"] is False
    assert any("audit denied" in warning["reason"] for warning in result["warnings"])


def test_post_restore_hash_mismatch_rolls_back_prior_bytes(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)

    monkeypatch.setattr(cemu_restore, "_sha256_for_existing_file", lambda path: "not-the-restored-hash")

    result = _restore(tmp_path, metadata_path)

    assert result["status"] == "post_restore_hash_mismatch_rolled_back"
    assert result["restore_succeeded"] is False
    assert result["rollback_succeeded"] is True
    assert target_path.read_text(encoding="utf-8") == LIVE_XML
    assert result["sha256_after_restore"] == "not-the-restored-hash"


def test_restore_recreates_missing_target_and_skips_pre_restore_backup(tmp_path):
    target_path = _write_cemu_environment(tmp_path, target_exists=False)
    metadata_path = _write_backup_metadata(tmp_path, target_path=target_path)

    result = _restore(tmp_path, metadata_path)

    assert result["status"] == "restored"
    assert result["restore_succeeded"] is True
    assert target_path.read_text(encoding="utf-8") == BACKUP_XML
    assert result["pre_restore_backup_written"] is False
    assert any(warning["code"] == "pre_restore_skipped_target_missing" for warning in result["warnings"])


def test_live_write_domains_remain_retroarch_only(tmp_path):
    _, metadata_path = _write_happy_path_fixture(tmp_path)

    result = _restore(tmp_path, metadata_path)

    assert result["status"] == "restored"
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }


def test_source_guard_for_service_only_restore_symbols():
    source = inspect.getsource(cemu_restore)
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
        "backend.services.cemu_environmental_proof",
        "datetime",
        "hashlib",
        "json",
        "os",
        "pathlib",
        "typing",
    }
    assert class_names == []
    assert forbidden_names == set()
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
    assert "Popen" not in source
    assert "LIVE_WRITE_DOMAIN_IDS" not in source
    assert "apply_cemu" not in source
    assert "os.replace" in source
    assert "os.fsync" in source
    assert ".write_text" not in source
    assert ".write_bytes" not in source


def test_safety_and_provenance_strict_contract(tmp_path):
    _, metadata_path = _write_happy_path_fixture(tmp_path)

    result = _restore(tmp_path, metadata_path)

    assert result["safety"] == {
        "read_only": False,
        "reads_files": True,
        "writes_files": True,
        "writes_live_config": True,
        "applies_config": False,
        "restores_config": True,
        "creates_directories": True,
        "creates_backups": True,
        "appends_audit_log": True,
        "mutates_xml": False,
        "deletes_files": True,
        "service_only": True,
        "route_exposed": False,
        "live_write_authority": "cemu_service_only",
    }
    assert result["provenance"] == {
        "generated_by": "cemu_controller_config_restore_v1",
        "restore_scope": "cemu_controller_profile_restore",
        "backup_source": "cemu_controller_config_backup_v1",
        "environmental_proof_source": "cemu_environmental_proof_v1",
        "encoding_policy": "restore_backup_bytes_verbatim",
        "live_write_authority": "cemu_service_only",
    }
