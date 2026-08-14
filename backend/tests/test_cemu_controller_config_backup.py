import ast
from datetime import datetime, timezone
import hashlib
import inspect
import json
from pathlib import Path

import backend.services.cemu_controller_config_backup as cemu_backup
from backend.services.cemu_controller_config_backup import (
    backup_cemu_controller_config,
    backup_cemu_native_controller_profile_pair,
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


SETTINGS_XML = """<?xml version="1.0" encoding="utf-8"?>
<CemuConfig>
  <input>
    <controller id="0" profile="controllerProfiles/controller0.xml" />
  </input>
</CemuConfig>
"""


FIXED_NOW = datetime(2026, 5, 18, 15, 30, 12, 123456, tzinfo=timezone.utc)
FIXED_STAMP = "20260518T153012123456Z"


def _profile_path(root: Path) -> Path:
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


def _write_profile(root: Path, text: str = PROFILE_XML) -> Path:
    path = _profile_path(root)
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    return path


def _write_settings(root: Path, text: str = SETTINGS_XML) -> Path:
    path = _settings_path(root)
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    return path


def _native_profile_xml(profile_type: str, slot: int) -> str:
    entries = "\n".join(
        f"      <entry><mapping>{mapping_id}</mapping><button>{mapping_id}</button></entry>"
        for mapping_id in (*range(1, 11), *range(12, 26))
    )
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<emulated_controller>\n"
        f"  <type>{profile_type}</type>\n"
        "  <controller>\n"
        "    <api>XInput</api>\n"
        f"    <uuid>{slot}</uuid>\n"
        f"    <display_name>Controller {slot + 1}</display_name>\n"
        "    <mappings>\n"
        f"{entries}\n"
        "    </mappings>\n"
        "  </controller>\n"
        "</emulated_controller>\n"
    )


def _write_native_pair(root: Path) -> dict[str, Path]:
    profile_root = root / "LaunchBox" / "Emulators" / "Cemu" / "controllerProfiles"
    profile_root.mkdir(parents=True, exist_ok=True)
    paths = {
        "controller0.xml": profile_root / "controller0.xml",
        "controller1.xml": profile_root / "controller1.xml",
    }
    paths["controller0.xml"].write_text(
        _native_profile_xml("Wii U GamePad", 0),
        encoding="utf-8",
    )
    paths["controller1.xml"].write_text(
        _native_profile_xml("Wii U Pro Controller", 1),
        encoding="utf-8",
    )
    return paths


def _expected_native_pair_hashes(paths: dict[str, Path]) -> dict[str, str]:
    return {
        profile_id: hashlib.sha256(path.read_bytes()).hexdigest()
        for profile_id, path in paths.items()
    }


def _backup_native_pair(root: Path, paths: dict[str, Path], **kwargs):
    return backup_cemu_native_controller_profile_pair(
        root,
        expected_sha256_by_profile=kwargs.pop(
            "expected_sha256_by_profile",
            _expected_native_pair_hashes(paths),
        ),
        running_process_names=kwargs.pop("running_process_names", []),
        **kwargs,
    )


def _freeze_time(monkeypatch) -> None:
    monkeypatch.setattr(cemu_backup, "_utc_now", lambda: FIXED_NOW)


def _metadata(result: dict) -> dict:
    return json.loads(Path(result["metadata_path"]).read_text(encoding="utf-8"))


def _environmental_proof_with_process_state(running_state):
    return {
        "proof_schema_version": "cemu_environmental_proof.v1",
        "proof_hash_algorithm": "sha256",
        "proof_hash": "proof-hash-for-test",
        "discovery_summary": {
            "cemu_root": "W:/Example/Emulators/Cemu",
            "cemu_process": {
                "running": running_state,
                "detection_source": "test",
            },
            "conflict_vectors": [
                {
                    "id": "plugin_dlls",
                    "present": False,
                    "reason": "No LaunchBox plugin DLLs were discovered.",
                }
            ],
        },
        "preflight": {
            "ready_for_future_preview": running_state is False,
            "ready_for_future_apply": False,
            "blockers": [],
            "warnings": [],
            "notes": [],
        },
        "operator_rules": {
            "future_apply_requires_cemu_exe_dead": True,
            "future_restore_requires_cemu_exe_dead": True,
            "launchbox_or_bigbox_may_remain_open_if_idle": True,
            "no_visible_game_session_is_not_sufficient": True,
        },
    }


def test_successful_backup_from_preview_ready_controller_profile(tmp_path, monkeypatch):
    _freeze_time(monkeypatch)
    profile_path = _write_profile(tmp_path)
    original_bytes = profile_path.read_bytes()

    result = backup_cemu_controller_config(tmp_path)

    assert result["status"] == "backed_up"
    assert result["backup_written"] is True
    assert result["metadata_written"] is True
    assert result["chosen_candidate"]["config_kind"] == "controller_profile_xml"
    assert Path(result["backup_path"]).read_bytes() == original_bytes
    assert result["backup_relative_path"] == (
        ".aa/backups/cemu/controller_profile_xml/20260518/"
        f"{FIXED_STAMP}-{hashlib.sha256(original_bytes).hexdigest()[:12]}.bak"
    )


def test_successful_backup_from_preview_ready_settings_xml(tmp_path, monkeypatch):
    _freeze_time(monkeypatch)
    settings_path = _write_settings(tmp_path)

    result = backup_cemu_controller_config(tmp_path)

    assert result["status"] == "backed_up"
    assert result["chosen_candidate"]["config_kind"] == "cemu_settings"
    assert Path(result["backup_path"]).read_bytes() == settings_path.read_bytes()
    assert "/cemu_settings/20260518/" in result["backup_relative_path"]
    assert result["backup_relative_path"].endswith(".bak")


def test_backup_accepts_running_process_names_and_succeeds_when_cemu_is_not_running(tmp_path):
    _write_profile(tmp_path)

    result = backup_cemu_controller_config(
        tmp_path,
        running_process_names=[],
    )

    assert result["status"] == "backed_up"
    assert result["backup_written"] is True
    assert result["environmental_proof"]["discovery_summary"]["cemu_process"]["running"] is False


def test_refuses_backup_when_cemu_exe_is_running(tmp_path):
    _write_profile(tmp_path)

    result = backup_cemu_controller_config(
        tmp_path,
        running_process_names=["explorer.exe", "Cemu.exe"],
    )

    assert result["status"] == "cemu_process_running"
    assert result["backup_written"] is False
    assert result["metadata_written"] is False
    assert result["backup_path"] is None
    assert result["metadata_path"] is None
    assert not (tmp_path / ".aa" / "backups" / "cemu").exists()
    assert any(
        warning["code"] == "cemu_process_running"
        and "PID is fully dead" in warning["reason"]
        for warning in result["warnings"]
    )


def test_refuses_backup_when_cemu_process_state_is_unknown(tmp_path, monkeypatch):
    _write_profile(tmp_path)
    monkeypatch.setattr(
        cemu_backup,
        "build_cemu_environmental_proof",
        lambda *args, **kwargs: _environmental_proof_with_process_state(None),
    )

    def fail_if_preview_is_called(*args, **kwargs):
        raise AssertionError("Backup must refuse unknown process state before preview")

    monkeypatch.setattr(cemu_backup, "preview_cemu_controller_config", fail_if_preview_is_called)

    result = backup_cemu_controller_config(tmp_path)

    assert result["status"] == "cemu_process_unknown"
    assert result["backup_written"] is False
    assert result["metadata_written"] is False
    assert result["backup_path"] is None
    assert result["metadata_path"] is None
    assert not (tmp_path / ".aa" / "backups" / "cemu").exists()
    assert any(
        warning["code"] == "cemu_process_unknown"
        and "could not be verified" in warning["reason"]
        for warning in result["warnings"]
    )


def test_refuses_when_preview_is_not_preview_ready(tmp_path):
    _write_profile(tmp_path, "<controllerProfile><button></controllerProfile>")

    result = backup_cemu_controller_config(tmp_path)

    assert result["status"] == "preview_not_ready"
    assert result["backup_written"] is False
    assert result["metadata_written"] is False
    assert any("preview_ready" in warning["reason"] for warning in result["warnings"])


def test_refuses_when_chosen_candidate_is_missing(tmp_path):
    result = backup_cemu_controller_config(tmp_path)

    assert result["status"] == "no_candidate"
    assert result["chosen_candidate"] is None
    assert result["backup_path"] is None
    assert any("chosen preview candidate" in warning["reason"] for warning in result["warnings"])


def test_refuses_when_chosen_candidate_is_ineligible(tmp_path, monkeypatch):
    preview = {
        "status": "preview_ready",
        "chosen_candidate": {
            "path": str(_profile_path(tmp_path)),
            "relative_path": "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml",
            "exists": True,
            "is_file": True,
            "eligible": False,
            "config_kind": "controller_profile_xml",
        },
        "provenance": {"generated_by": "cemu_controller_config_preview_v1"},
    }
    monkeypatch.setattr(cemu_backup, "preview_cemu_controller_config", lambda *args, **kwargs: preview)

    result = backup_cemu_controller_config(tmp_path)

    assert result["status"] == "ineligible_candidate"
    assert result["backup_written"] is False
    assert any("must be eligible" in warning["reason"] for warning in result["warnings"])


def test_refuses_outside_drive_root_target(tmp_path, monkeypatch):
    outside_path = tmp_path.parent / "outside-cemu-backup" / "controller0.xml"
    outside_path.parent.mkdir(parents=True, exist_ok=True)
    outside_path.write_text(PROFILE_XML, encoding="utf-8")
    preview = {
        "status": "preview_ready",
        "chosen_candidate": {
            "path": str(outside_path),
            "relative_path": None,
            "exists": True,
            "is_file": True,
            "eligible": True,
            "config_kind": "controller_profile_xml",
        },
        "provenance": {"generated_by": "cemu_controller_config_preview_v1"},
    }
    monkeypatch.setattr(cemu_backup, "preview_cemu_controller_config", lambda *args, **kwargs: preview)

    result = backup_cemu_controller_config(tmp_path)

    assert result["status"] == "outside_drive_root"
    assert result["backup_written"] is False
    assert any("outside drive_root" in warning["reason"] for warning in result["warnings"])


def test_surfaces_target_read_failure(tmp_path, monkeypatch):
    profile_path = _write_profile(tmp_path)
    original_read_bytes = Path.read_bytes

    def fail_for_target(self, *args, **kwargs):
        if Path(self).resolve() == profile_path.resolve():
            raise PermissionError("read denied")
        return original_read_bytes(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_bytes", fail_for_target)

    result = backup_cemu_controller_config(tmp_path)

    assert result["status"] == "read_error"
    assert result["backup_written"] is False
    assert any("read denied" in warning["reason"] for warning in result["warnings"])
    assert not (tmp_path / ".aa" / "backups" / "cemu").exists()


def test_uses_suffix_fallback_without_overwriting_existing_backup_and_metadata(tmp_path, monkeypatch):
    _freeze_time(monkeypatch)
    profile_path = _write_profile(tmp_path)
    source_bytes = profile_path.read_bytes()
    short_hash = hashlib.sha256(source_bytes).hexdigest()[:12]
    backup_dir = tmp_path / ".aa" / "backups" / "cemu" / "controller_profile_xml" / "20260518"
    backup_dir.mkdir(parents=True)
    preferred = backup_dir / f"{FIXED_STAMP}-{short_hash}.bak"
    preferred_metadata = backup_dir / f"{FIXED_STAMP}-{short_hash}.metadata.json"
    preferred.write_text("existing backup remains\n", encoding="utf-8")
    preferred_metadata.write_text("{}\n", encoding="utf-8")

    result = backup_cemu_controller_config(tmp_path)

    assert result["status"] == "backed_up"
    assert result["backup_path"] != str(preferred)
    assert result["backup_relative_path"].endswith(f"{short_hash}-01.bak")
    assert preferred.read_text(encoding="utf-8") == "existing backup remains\n"
    assert preferred_metadata.read_text(encoding="utf-8") == "{}\n"


def test_refuses_when_backup_filename_attempts_are_exhausted(tmp_path, monkeypatch):
    _freeze_time(monkeypatch)
    profile_path = _write_profile(tmp_path)
    source_bytes = profile_path.read_bytes()
    short_hash = hashlib.sha256(source_bytes).hexdigest()[:12]
    backup_dir = tmp_path / ".aa" / "backups" / "cemu" / "controller_profile_xml" / "20260518"
    backup_dir.mkdir(parents=True)
    base_name = f"{FIXED_STAMP}-{short_hash}"
    for suffix in ["", "-01", "-02", "-03"]:
        backup_path = backup_dir / f"{base_name}{suffix}.bak"
        backup_path.write_text("occupied\n", encoding="utf-8")
        (backup_dir / f"{base_name}{suffix}.metadata.json").write_text("{}\n", encoding="utf-8")

    result = backup_cemu_controller_config(tmp_path)

    assert result["status"] == "backup_conflict"
    assert result["backup_written"] is False
    assert any("refusing to overwrite" in warning["reason"] for warning in result["warnings"])


def test_metadata_sidecar_contains_required_schema_fields(tmp_path, monkeypatch):
    _freeze_time(monkeypatch)
    profile_path = _write_profile(tmp_path)

    result = backup_cemu_controller_config(tmp_path)
    metadata = _metadata(result)

    assert metadata["backup_schema"] == "cemu_controller_config_backup_v1"
    assert metadata["emulator"] == "cemu"
    assert metadata["config_kind"] == "controller_profile_xml"
    assert metadata["original_path"] == str(profile_path.resolve())
    assert metadata["original_relative_path"] == "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml"
    assert metadata["backup_path"] == result["backup_path"]
    assert metadata["backup_relative_path"] == result["backup_relative_path"]
    assert metadata["metadata_path"] == result["metadata_path"]
    assert metadata["metadata_relative_path"] == result["metadata_relative_path"]
    assert metadata["created_at"] == "2026-05-18T15:30:12.123456Z"
    assert metadata["generated_by"] == "cemu_controller_config_backup_v1"
    assert metadata["live_write_authority"] == "none"
    assert metadata["restore_eligible"] is True
    assert metadata["preview_status"] == "preview_ready"
    assert metadata["preview_provenance"]["generated_by"] == "cemu_controller_config_preview_v1"
    assert metadata["environmental_proof_hash"]
    assert metadata["environmental_proof_schema_version"] == "cemu_environmental_proof.v1"
    assert metadata["proof_hash_algorithm"] == "sha256"
    assert metadata["environmental_proof_preflight"]["ready_for_future_apply"] is False
    assert metadata["environmental_discovery_summary"]["cemu_process"]["running"] in {False, None}
    assert "conflict_vectors" in metadata
    assert metadata["operator_rules"]["future_apply_requires_cemu_exe_dead"] is True
    assert metadata["safety"]["writes_live_config"] is False


def test_successful_backup_result_includes_environmental_proof_and_operator_rules(tmp_path):
    _write_profile(tmp_path)

    result = backup_cemu_controller_config(
        tmp_path,
        running_process_names=[],
    )

    assert result["status"] == "backed_up"
    assert result["environmental_proof"]["proof_hash"]
    assert result["environmental_proof"]["proof_schema_version"] == "cemu_environmental_proof.v1"
    assert result["environmental_proof"]["preflight"]["ready_for_future_apply"] is False
    assert result["operator_rules"] == {
        "future_apply_requires_cemu_exe_dead": True,
        "future_restore_requires_cemu_exe_dead": True,
        "launchbox_or_bigbox_may_remain_open_if_idle": True,
        "no_visible_game_session_is_not_sufficient": True,
    }


def test_all_backup_warnings_use_source_code_reason_shape(tmp_path):
    result = backup_cemu_controller_config(
        tmp_path,
        running_process_names=[],
    )

    assert result["warnings"]
    assert all(set(warning) == {"source", "code", "reason"} for warning in result["warnings"])


def test_backup_hash_and_byte_count_match_original_bytes(tmp_path):
    profile_path = _write_profile(tmp_path)
    original_bytes = profile_path.read_bytes()

    result = backup_cemu_controller_config(tmp_path)

    assert Path(result["backup_path"]).read_bytes() == original_bytes
    assert result["sha256_before"] == hashlib.sha256(original_bytes).hexdigest()
    assert result["bytes_copied"] == len(original_bytes)
    metadata = _metadata(result)
    assert metadata["sha256_before"] == result["sha256_before"]
    assert metadata["bytes_copied"] == len(original_bytes)


def test_backup_destination_is_under_drive_root_aa_backups_cemu(tmp_path):
    _write_profile(tmp_path)

    result = backup_cemu_controller_config(tmp_path)

    backup_path = Path(result["backup_path"]).resolve()
    backup_path.relative_to((tmp_path / ".aa" / "backups" / "cemu").resolve())
    assert result["backup_relative_path"].startswith(".aa/backups/cemu/")


def test_no_xml_mutation_or_serialization(tmp_path):
    profile_path = _write_profile(tmp_path)
    before = profile_path.read_text(encoding="utf-8")

    result = backup_cemu_controller_config(tmp_path)
    after = profile_path.read_text(encoding="utf-8")

    assert result["status"] == "backed_up"
    assert after == before
    source = inspect.getsource(cemu_backup)
    assert "ElementTree" not in source
    assert "tostring" not in source
    assert "dump(" not in source


def test_no_live_config_write_to_original_path(tmp_path, monkeypatch):
    profile_path = _write_profile(tmp_path)
    before = profile_path.read_text(encoding="utf-8")
    original_open = Path.open

    def fail_if_original_is_opened_for_write(self, mode="r", *args, **kwargs):
        if Path(self).resolve() == profile_path.resolve() and any(flag in mode for flag in ("w", "a", "x", "+")):
            raise AssertionError("Cemu backup must not write the original live config")
        return original_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_if_original_is_opened_for_write)

    result = backup_cemu_controller_config(tmp_path)

    assert result["status"] == "backed_up"
    assert profile_path.read_text(encoding="utf-8") == before
    assert result["safety"]["writes_live_config"] is False


def test_metadata_write_error_removes_incomplete_backup_pair(tmp_path, monkeypatch):
    _write_profile(tmp_path)
    original_write_text_exclusive = cemu_backup._write_text_exclusive

    def fail_metadata_write(path, value):
        raise OSError("metadata denied")

    monkeypatch.setattr(cemu_backup, "_write_text_exclusive", fail_metadata_write)

    result = backup_cemu_controller_config(tmp_path)

    assert result["status"] == "metadata_write_error"
    assert result["backup_written"] is False
    assert result["metadata_written"] is False
    assert not Path(result["backup_path"]).exists()
    assert not Path(result["metadata_path"]).exists()
    assert any("metadata denied" in warning["reason"] for warning in result["warnings"])
    monkeypatch.setattr(cemu_backup, "_write_text_exclusive", original_write_text_exclusive)


def test_no_apply_or_restore_behavior(tmp_path):
    _write_profile(tmp_path)

    result = backup_cemu_controller_config(tmp_path)

    assert result["status"] == "backed_up"
    assert result["safety"]["applies_config"] is False
    assert result["safety"]["restores_config"] is False
    public_names = [name for name in dir(cemu_backup) if not name.startswith("_")]
    assert "backup_cemu_controller_config" in public_names
    assert not any(name.startswith("apply") for name in public_names)
    assert not any(name.startswith("restore") for name in public_names)


def test_native_pair_backup_is_durable_private_and_manifest_last(tmp_path, monkeypatch):
    _freeze_time(monkeypatch)
    settings_path = _write_settings(tmp_path)
    settings_before = settings_path.read_bytes()
    paths = _write_native_pair(tmp_path)
    source_bytes = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
    writes = []
    fsync_calls = []
    original_write = cemu_backup._write_bytes_exclusive_durable
    original_fsync = cemu_backup.os.fsync

    def observe_write(path, value):
        writes.append(Path(path).name)
        return original_write(path, value)

    def observe_fsync(file_descriptor):
        fsync_calls.append(file_descriptor)
        return original_fsync(file_descriptor)

    monkeypatch.setattr(cemu_backup, "_write_bytes_exclusive_durable", observe_write)
    monkeypatch.setattr(cemu_backup.os, "fsync", observe_fsync)

    result = _backup_native_pair(tmp_path, paths)

    assert result["status"] == "backed_up"
    assert result["backup_written"] is True
    assert result["manifest_written"] is True
    assert result["settings_xml_targeted"] is False
    assert writes == ["controller0.xml.bak", "controller1.xml.bak", "manifest.json"]
    assert len(fsync_calls) == 3
    assert settings_path.read_bytes() == settings_before

    manifest_path = tmp_path / result["manifest_relative_path"]
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    assert result["manifest_sha256"] == hashlib.sha256(manifest_bytes).hexdigest()
    assert manifest["backup_schema"] == "cemu_native_controller_profile_pair_backup.v1"
    assert manifest["resolver_schema"] == "cemu_native_controller_profile_pair.v1"
    assert manifest["settings_xml_targeted"] is False
    assert manifest["cemu_process_running"] is False
    assert manifest["pair_digest"] == result["pair_digest"]
    assert manifest["targets"] == result["targets"]
    assert [target["profile_id"] for target in manifest["targets"]] == [
        "controller0.xml",
        "controller1.xml",
    ]
    assert [target["profile_type"] for target in manifest["targets"]] == [
        "Wii U GamePad",
        "Wii U Pro Controller",
    ]
    assert [target["player"] for target in manifest["targets"]] == [1, 2]
    assert str(tmp_path.resolve()) not in manifest_bytes.decode("utf-8")
    assert settings_path.relative_to(tmp_path).as_posix() not in manifest_bytes.decode("utf-8")

    for target in manifest["targets"]:
        backup_path = tmp_path / target["backup_relative_path"]
        assert backup_path.read_bytes() == source_bytes[target["profile_id"]]
        assert target["backup_sha256"] == target["sha256_before"]
        assert target["before_exists"] is True


def test_native_pair_backup_requires_exact_expected_hash_contract(tmp_path):
    paths = _write_native_pair(tmp_path)
    invalid_contracts = (
        {},
        {"controller0.xml": "0" * 64},
        {"controller0.xml": "not-a-hash", "controller1.xml": "1" * 64},
        {
            "controller0.xml": "0" * 64,
            "controller1.xml": "1" * 64,
            "controller2.xml": "2" * 64,
        },
    )

    for invalid_contract in invalid_contracts:
        result = _backup_native_pair(
            tmp_path,
            paths,
            expected_sha256_by_profile=invalid_contract,
        )
        assert result["status"] == "expected_hashes_invalid"
        assert result["backup_written"] is False
    assert not (tmp_path / ".aa" / "backups" / "cemu" / "native_controller_profile_pair").exists()


def test_native_pair_backup_rejects_source_drift_before_creating_artifacts(tmp_path):
    paths = _write_native_pair(tmp_path)
    expected = _expected_native_pair_hashes(paths)
    paths["controller1.xml"].write_text(
        _native_profile_xml("Wii U Pro Controller", 2),
        encoding="utf-8",
    )

    result = _backup_native_pair(
        tmp_path,
        paths,
        expected_sha256_by_profile=expected,
    )

    assert result["status"] == "source_hash_mismatch"
    assert result["backup_written"] is False
    assert not (tmp_path / ".aa" / "backups" / "cemu" / "native_controller_profile_pair").exists()


def test_native_pair_backup_fails_closed_when_pair_is_missing(tmp_path):
    paths = _write_native_pair(tmp_path)
    expected = _expected_native_pair_hashes(paths)
    paths["controller1.xml"].unlink()

    result = backup_cemu_native_controller_profile_pair(
        tmp_path,
        expected_sha256_by_profile=expected,
        running_process_names=[],
    )

    assert result["status"] == "pair_not_ready"
    assert result["backup_written"] is False
    assert result["settings_xml_targeted"] is False


def test_native_pair_backup_refuses_while_cemu_is_running(tmp_path):
    paths = _write_native_pair(tmp_path)

    result = _backup_native_pair(
        tmp_path,
        paths,
        running_process_names=["Cemu.exe"],
    )

    assert result["status"] == "cemu_process_running"
    assert result["backup_written"] is False
    assert not (tmp_path / ".aa" / "backups" / "cemu" / "native_controller_profile_pair").exists()


def test_native_pair_backup_rejects_backup_root_escape(tmp_path, monkeypatch):
    paths = _write_native_pair(tmp_path)
    outside_name = f"outside-{tmp_path.name}"
    monkeypatch.setattr(
        cemu_backup,
        "NATIVE_PAIR_BACKUP_ROOT_RELATIVE",
        Path("..") / outside_name,
    )

    result = _backup_native_pair(tmp_path, paths)

    assert result["status"] == "outside_backup_root"
    assert result["backup_written"] is False
    assert not (tmp_path.parent / outside_name).exists()


def test_native_pair_second_artifact_write_failure_cleans_the_transaction(tmp_path, monkeypatch):
    paths = _write_native_pair(tmp_path)
    original_write = cemu_backup._write_bytes_exclusive_durable

    def fail_second_profile(path, value):
        if Path(path).name == "controller1.xml.bak":
            raise OSError("P2 backup denied")
        return original_write(path, value)

    monkeypatch.setattr(cemu_backup, "_write_bytes_exclusive_durable", fail_second_profile)

    result = _backup_native_pair(tmp_path, paths)

    assert result["status"] == "backup_write_failed"
    assert result["cleanup_attempted"] is True
    assert result["cleanup_succeeded"] is True
    assert not (tmp_path / result["transaction_relative_path"]).exists()
    assert not list(tmp_path.rglob("*.bak"))
    assert not list(tmp_path.rglob("manifest.json"))


def test_native_pair_second_artifact_fsync_failure_cleans_the_transaction(tmp_path, monkeypatch):
    paths = _write_native_pair(tmp_path)
    calls = 0
    original_fsync = cemu_backup.os.fsync

    def fail_second_fsync(file_descriptor):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("P2 fsync denied")
        return original_fsync(file_descriptor)

    monkeypatch.setattr(cemu_backup.os, "fsync", fail_second_fsync)

    result = _backup_native_pair(tmp_path, paths)

    assert result["status"] == "backup_write_failed"
    assert result["cleanup_succeeded"] is True
    assert not (tmp_path / result["transaction_relative_path"]).exists()


def test_native_pair_backup_readback_failure_cleans_both_artifacts(tmp_path, monkeypatch):
    paths = _write_native_pair(tmp_path)
    original_hash = cemu_backup._sha256_for_existing_file

    def corrupt_p2_readback(path):
        if Path(path).name == "controller1.xml.bak":
            return "0" * 64
        return original_hash(path)

    monkeypatch.setattr(cemu_backup, "_sha256_for_existing_file", corrupt_p2_readback)

    result = _backup_native_pair(tmp_path, paths)

    assert result["status"] == "backup_readback_failed"
    assert result["cleanup_succeeded"] is True
    assert not (tmp_path / result["transaction_relative_path"]).exists()


def test_native_pair_manifest_failure_removes_both_verified_backups(tmp_path, monkeypatch):
    paths = _write_native_pair(tmp_path)
    original_write = cemu_backup._write_bytes_exclusive_durable

    def fail_manifest(path, value):
        if Path(path).name == "manifest.json":
            raise OSError("manifest denied")
        return original_write(path, value)

    monkeypatch.setattr(cemu_backup, "_write_bytes_exclusive_durable", fail_manifest)

    result = _backup_native_pair(tmp_path, paths)

    assert result["status"] == "manifest_write_failed"
    assert result["cleanup_succeeded"] is True
    assert not (tmp_path / result["transaction_relative_path"]).exists()
    assert not list(tmp_path.rglob("*.bak"))


def test_native_pair_incomplete_cleanup_is_reported_and_blocks_apply(tmp_path, monkeypatch):
    paths = _write_native_pair(tmp_path)
    original_write = cemu_backup._write_bytes_exclusive_durable

    def fail_p2(path, value):
        if Path(path).name == "controller1.xml.bak":
            raise OSError("P2 backup denied")
        return original_write(path, value)

    monkeypatch.setattr(cemu_backup, "_write_bytes_exclusive_durable", fail_p2)
    monkeypatch.setattr(cemu_backup, "_cleanup_native_pair_artifacts", lambda *args: False)

    result = _backup_native_pair(tmp_path, paths)

    assert result["status"] == "backup_cleanup_failed"
    assert result["backup_written"] is False
    assert result["cleanup_attempted"] is True
    assert result["cleanup_succeeded"] is False
    assert any(warning["code"] == "backup_cleanup_failed" for warning in result["warnings"])


def test_native_pair_backup_never_opens_live_profiles_for_write(tmp_path, monkeypatch):
    paths = _write_native_pair(tmp_path)
    live_targets = {path.resolve() for path in paths.values()}
    original_open = Path.open

    def reject_live_write(self, mode="r", *args, **kwargs):
        if Path(self).resolve() in live_targets and any(flag in mode for flag in ("w", "a", "x", "+")):
            raise AssertionError("Native Cemu profiles must remain read-only during backup")
        return original_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", reject_live_write)

    result = _backup_native_pair(tmp_path, paths)

    assert result["status"] == "backed_up"
    assert result["safety"]["writes_live_config"] is False


def test_no_forbidden_coupling_routes_or_frontend_references():
    source = inspect.getsource(cemu_backup)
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

    assert imported_modules == {
        "__future__",
        "datetime",
        "hashlib",
        "json",
        "os",
        "pathlib",
        "typing",
        "cemu_controller_config",
        "cemu_controller_config_preview",
        "cemu_environmental_proof",
    }
    assert forbidden_names == set()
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
    assert "apply_cemu" not in source
    assert "restore_cemu" not in source
    assert ".write_text" not in source
    assert ".write_bytes" not in source
    assert "Dolphin" not in source


def test_live_write_domains_remain_retroarch_only(tmp_path):
    _write_profile(tmp_path)

    result = backup_cemu_controller_config(tmp_path)

    assert result["status"] == "backed_up"
    assert result["safety"]["live_write_authority"] == "none"
    assert result["provenance"]["live_write_authority"] == "none"
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }


def test_code_remains_boring_explicit_and_audit_ready():
    source = inspect.getsource(cemu_backup)

    assert "backup_cemu_controller_config" in source
    assert "backup_cemu_native_controller_profile_pair" in source
    assert "_candidate_validation_warning" in source
    assert "_target_path_from_candidate" in source
    assert "_first_available_backup_pair" in source
    assert "_metadata_sidecar" in source
    assert "BackupFramework" not in source
    assert "setattr(" not in source
    assert "eval(" not in source
    assert "exec(" not in source
