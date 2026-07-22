from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple, Union

from backend.services.cemu_environmental_proof import (
    PROOF_HELPER_ID,
    build_cemu_environmental_proof,
)


PathValue = Union[str, Path]

REQUIRED_RESTORE_CONFIRMATION_PHRASE = "RESTORE CEMU CONTROLLER PROFILE"
RESTORE_AUDIT_LOG_RELATIVE = Path(".aa") / "audit" / "cemu" / "restore_log.jsonl"
RESTORE_HELPER_ID = "cemu_controller_config_restore_v1"
RESTORE_SCHEMA_VERSION = "cemu_restore.v1"
BACKUP_SCHEMA = "cemu_controller_config_backup_v1"
BACKUP_ROOT_RELATIVE = Path(".aa") / "backups" / "cemu"
CEMU_EMULATOR_ID = "cemu"
CONTROLLER_PROFILE_CONFIG_KIND = "controller_profile_xml"


def restore_cemu_controller_profile(
    drive_root: PathValue,
    *,
    backup_metadata_path: PathValue,
    operator_consent: bool = False,
    operator_confirmation_phrase: str = "",
    accept_environmental_proof_drift: bool = False,
    running_process_names: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Restore one Cemu controllerProfiles/*.xml from a D2 backup sidecar."""

    root = Path(drive_root).resolve()
    metadata_path = _resolve_path(root, backup_metadata_path)
    metadata_relative_path = _relative_path_or_none(root, metadata_path)
    confirmation_phrase_provided = bool(operator_confirmation_phrase)

    if operator_consent is not True:
        return _result(
            status="operator_consent_missing",
            root=root,
            backup_metadata_path=metadata_path,
            backup_metadata_relative_path=metadata_relative_path,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            accept_environmental_proof_drift=accept_environmental_proof_drift,
            warnings=[
                _warning(
                    "operator",
                    "operator_consent_missing",
                    "Operator consent is required before Cemu controller profile Restore.",
                )
            ],
        )

    if operator_confirmation_phrase != REQUIRED_RESTORE_CONFIRMATION_PHRASE:
        return _result(
            status="operator_confirmation_phrase_mismatch",
            root=root,
            backup_metadata_path=metadata_path,
            backup_metadata_relative_path=metadata_relative_path,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            accept_environmental_proof_drift=accept_environmental_proof_drift,
            warnings=[
                _warning(
                    "operator",
                    "operator_confirmation_phrase_mismatch",
                    "Operator confirmation phrase did not match exactly.",
                )
            ],
        )

    metadata, metadata_warning = _read_backup_metadata(root, metadata_path)
    if metadata_warning is not None:
        return _result(
            status=metadata_warning["code"],
            root=root,
            backup_metadata_path=metadata_path,
            backup_metadata_relative_path=metadata_relative_path,
            backup_metadata=metadata,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            accept_environmental_proof_drift=accept_environmental_proof_drift,
            warnings=[metadata_warning],
        )

    backup_bak_path, backup_bak_relative_path, backup_bytes, backup_hash, backup_warning = _read_verified_backup_bak(root, metadata)
    if backup_warning is not None:
        return _result(
            status="backup_bak_missing_or_corrupt",
            root=root,
            backup_metadata_path=metadata_path,
            backup_metadata_relative_path=metadata_relative_path,
            backup_metadata=metadata,
            backup_bak_path=backup_bak_path,
            backup_bak_relative_path=backup_bak_relative_path,
            sha256_backup_bak=backup_hash,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            accept_environmental_proof_drift=accept_environmental_proof_drift,
            warnings=[backup_warning],
        )

    target_path, target_relative_path, target_warning = _target_from_metadata(root, metadata)
    if target_warning is not None:
        return _result(
            status=target_warning["code"],
            root=root,
            backup_metadata_path=metadata_path,
            backup_metadata_relative_path=metadata_relative_path,
            backup_metadata=metadata,
            backup_bak_path=backup_bak_path,
            backup_bak_relative_path=backup_bak_relative_path,
            sha256_backup_bak=backup_hash,
            target_path=target_path,
            target_relative_path=target_relative_path,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            accept_environmental_proof_drift=accept_environmental_proof_drift,
            warnings=[target_warning],
        )

    environmental_proof_before = build_cemu_environmental_proof(
        root,
        running_process_names=running_process_names,
    )
    proof_warning = _environmental_proof_warning(metadata, environmental_proof_before)
    if proof_warning is not None and proof_warning["code"] == "cemu_process_not_dead":
        return _result(
            status="cemu_process_not_dead",
            root=root,
            backup_metadata_path=metadata_path,
            backup_metadata_relative_path=metadata_relative_path,
            backup_metadata=metadata,
            backup_bak_path=backup_bak_path,
            backup_bak_relative_path=backup_bak_relative_path,
            sha256_backup_bak=backup_hash,
            target_path=target_path,
            target_relative_path=target_relative_path,
            environmental_proof_before=_environmental_proof_result_block(environmental_proof_before),
            environmental_proof_hash_matched_metadata=False,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            accept_environmental_proof_drift=accept_environmental_proof_drift,
            warnings=[proof_warning],
        )

    proof_hash_matched = _proof_hash_matches_metadata(metadata, environmental_proof_before)
    drift_warnings: List[Dict[str, str]] = []
    if not proof_hash_matched:
        drift_warning = _warning(
            "environmental_proof",
            "environmental_proof_drifted",
            "Current environmental proof hash differs from backup metadata.",
        )
        if not accept_environmental_proof_drift:
            return _result(
                status="environmental_proof_drifted",
                root=root,
                backup_metadata_path=metadata_path,
                backup_metadata_relative_path=metadata_relative_path,
                backup_metadata=metadata,
                backup_bak_path=backup_bak_path,
                backup_bak_relative_path=backup_bak_relative_path,
                sha256_backup_bak=backup_hash,
                target_path=target_path,
                target_relative_path=target_relative_path,
                environmental_proof_before=_environmental_proof_result_block(environmental_proof_before),
                environmental_proof_hash_matched_metadata=False,
                operator_consent=operator_consent,
                confirmation_phrase_provided=confirmation_phrase_provided,
                accept_environmental_proof_drift=accept_environmental_proof_drift,
                warnings=[drift_warning],
            )
        drift_warnings.append(drift_warning)

    pre_restore_result = _create_pre_restore_backup(
        root=root,
        target_path=target_path,
        target_relative_path=target_relative_path,
        metadata_path=metadata_path,
        metadata_relative_path=metadata_relative_path,
        metadata=metadata,
    )
    if pre_restore_result["status"] == "failed":
        return _result(
            status="pre_restore_backup_failed",
            root=root,
            backup_metadata_path=metadata_path,
            backup_metadata_relative_path=metadata_relative_path,
            backup_metadata=metadata,
            backup_bak_path=backup_bak_path,
            backup_bak_relative_path=backup_bak_relative_path,
            sha256_backup_bak=backup_hash,
            sha256_before_restore=pre_restore_result["sha256_before_restore"],
            target_path=target_path,
            target_relative_path=target_relative_path,
            pre_restore_backup_path=pre_restore_result["backup_path"],
            pre_restore_backup_relative_path=pre_restore_result["backup_relative_path"],
            pre_restore_metadata_path=pre_restore_result["metadata_path"],
            pre_restore_metadata_relative_path=pre_restore_result["metadata_relative_path"],
            environmental_proof_before=_environmental_proof_result_block(environmental_proof_before),
            environmental_proof_hash_matched_metadata=proof_hash_matched,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            accept_environmental_proof_drift=accept_environmental_proof_drift,
            warnings=drift_warnings + pre_restore_result["warnings"],
        )

    target_existed_before_restore = bool(pre_restore_result.get("backup_written"))
    original_target_bytes = b""
    if target_existed_before_restore:
        try:
            original_target_bytes = Path(str(pre_restore_result["backup_path"])).read_bytes()
        except OSError as exc:
            return _result(
                status="pre_restore_backup_readback_failed",
                root=root,
                backup_metadata_path=metadata_path,
                backup_metadata_relative_path=metadata_relative_path,
                backup_metadata=metadata,
                backup_bak_path=backup_bak_path,
                backup_bak_relative_path=backup_bak_relative_path,
                sha256_backup_bak=backup_hash,
                target_path=target_path,
                target_relative_path=target_relative_path,
                pre_restore_backup_path=pre_restore_result["backup_path"],
                pre_restore_backup_relative_path=pre_restore_result["backup_relative_path"],
                pre_restore_metadata_path=pre_restore_result["metadata_path"],
                pre_restore_metadata_relative_path=pre_restore_result["metadata_relative_path"],
                pre_restore_backup_written=True,
                warnings=drift_warnings + [_warning("pre_restore_backup", "pre_restore_backup_readback_failed", f"Could not read back the pre-restore backup: {type(exc).__name__}: {exc}")],
            )

    temp_path = target_path.parent / f"{target_path.name}.restore.tmp.{_utc_timestamp_for_filename()}"
    temp_relative_path = _relative_path_or_none(root, temp_path)
    temp_warning = _validate_temp_path(root, target_path, temp_path)
    if temp_warning is not None:
        return _result(
            status=temp_warning["code"],
            root=root,
            backup_metadata_path=metadata_path,
            backup_metadata_relative_path=metadata_relative_path,
            backup_metadata=metadata,
            backup_bak_path=backup_bak_path,
            backup_bak_relative_path=backup_bak_relative_path,
            sha256_backup_bak=backup_hash,
            sha256_before_restore=pre_restore_result["sha256_before_restore"],
            target_path=target_path,
            target_relative_path=target_relative_path,
            temp_path=temp_path,
            temp_path_relative=temp_relative_path,
            pre_restore_backup_path=pre_restore_result["backup_path"],
            pre_restore_backup_relative_path=pre_restore_result["backup_relative_path"],
            pre_restore_metadata_path=pre_restore_result["metadata_path"],
            pre_restore_metadata_relative_path=pre_restore_result["metadata_relative_path"],
            pre_restore_backup_written=pre_restore_result["backup_written"],
            environmental_proof_before=_environmental_proof_result_block(environmental_proof_before),
            environmental_proof_hash_matched_metadata=proof_hash_matched,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            accept_environmental_proof_drift=accept_environmental_proof_drift,
            warnings=drift_warnings + [temp_warning] + pre_restore_result["warnings"],
        )

    temp_written = False
    try:
        _write_temp_file(temp_path, backup_bytes)
        temp_written = True
    except Exception as exc:
        cleanup_attempted, cleanup_succeeded = _cleanup_temp_file(temp_path)
        return _result(
            status="temp_write_failed",
            root=root,
            backup_metadata_path=metadata_path,
            backup_metadata_relative_path=metadata_relative_path,
            backup_metadata=metadata,
            backup_bak_path=backup_bak_path,
            backup_bak_relative_path=backup_bak_relative_path,
            sha256_backup_bak=backup_hash,
            sha256_before_restore=pre_restore_result["sha256_before_restore"],
            target_path=target_path,
            target_relative_path=target_relative_path,
            temp_path=temp_path,
            temp_path_relative=temp_relative_path,
            temp_written=temp_written,
            temp_cleanup_attempted=cleanup_attempted,
            temp_cleanup_succeeded=cleanup_succeeded,
            pre_restore_backup_path=pre_restore_result["backup_path"],
            pre_restore_backup_relative_path=pre_restore_result["backup_relative_path"],
            pre_restore_metadata_path=pre_restore_result["metadata_path"],
            pre_restore_metadata_relative_path=pre_restore_result["metadata_relative_path"],
            pre_restore_backup_written=pre_restore_result["backup_written"],
            environmental_proof_before=_environmental_proof_result_block(environmental_proof_before),
            environmental_proof_hash_matched_metadata=proof_hash_matched,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            accept_environmental_proof_drift=accept_environmental_proof_drift,
            warnings=drift_warnings
            + pre_restore_result["warnings"]
            + [_warning("temp_write", "temp_write_failed", f"Failed to write Cemu restore temp file: {type(exc).__name__}: {exc}")],
        )

    environmental_proof_before_replace = build_cemu_environmental_proof(
        root,
        running_process_names=running_process_names,
    )
    if _cemu_running_state(environmental_proof_before_replace) is not False:
        cleanup_attempted, cleanup_succeeded = _cleanup_temp_file(temp_path)
        return _result(
            status="cemu_exe_started_during_restore",
            root=root,
            backup_metadata_path=metadata_path,
            backup_metadata_relative_path=metadata_relative_path,
            backup_metadata=metadata,
            backup_bak_path=backup_bak_path,
            backup_bak_relative_path=backup_bak_relative_path,
            sha256_backup_bak=backup_hash,
            sha256_before_restore=pre_restore_result["sha256_before_restore"],
            target_path=target_path,
            target_relative_path=target_relative_path,
            temp_path=temp_path,
            temp_path_relative=temp_relative_path,
            temp_written=True,
            temp_cleanup_attempted=cleanup_attempted,
            temp_cleanup_succeeded=cleanup_succeeded,
            pre_restore_backup_path=pre_restore_result["backup_path"],
            pre_restore_backup_relative_path=pre_restore_result["backup_relative_path"],
            pre_restore_metadata_path=pre_restore_result["metadata_path"],
            pre_restore_metadata_relative_path=pre_restore_result["metadata_relative_path"],
            pre_restore_backup_written=pre_restore_result["backup_written"],
            environmental_proof_before=_environmental_proof_result_block(environmental_proof_before),
            environmental_proof_after=_environmental_proof_result_block(environmental_proof_before_replace),
            environmental_proof_hash_matched_metadata=proof_hash_matched,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            accept_environmental_proof_drift=accept_environmental_proof_drift,
            warnings=drift_warnings
            + pre_restore_result["warnings"]
            + [_warning("cemu_process", "cemu_exe_started_during_restore", "Cemu.exe process state was no longer verified dead before replace.")],
        )

    try:
        os.replace(temp_path, target_path)
    except Exception as exc:
        cleanup_attempted, cleanup_succeeded = _cleanup_temp_file(temp_path)
        return _result(
            status="replace_failed",
            root=root,
            backup_metadata_path=metadata_path,
            backup_metadata_relative_path=metadata_relative_path,
            backup_metadata=metadata,
            backup_bak_path=backup_bak_path,
            backup_bak_relative_path=backup_bak_relative_path,
            sha256_backup_bak=backup_hash,
            sha256_before_restore=pre_restore_result["sha256_before_restore"],
            target_path=target_path,
            target_relative_path=target_relative_path,
            temp_path=temp_path,
            temp_path_relative=temp_relative_path,
            temp_written=True,
            temp_cleanup_attempted=cleanup_attempted,
            temp_cleanup_succeeded=cleanup_succeeded,
            pre_restore_backup_path=pre_restore_result["backup_path"],
            pre_restore_backup_relative_path=pre_restore_result["backup_relative_path"],
            pre_restore_metadata_path=pre_restore_result["metadata_path"],
            pre_restore_metadata_relative_path=pre_restore_result["metadata_relative_path"],
            pre_restore_backup_written=pre_restore_result["backup_written"],
            environmental_proof_before=_environmental_proof_result_block(environmental_proof_before),
            environmental_proof_after=_environmental_proof_result_block(environmental_proof_before_replace),
            environmental_proof_hash_matched_metadata=proof_hash_matched,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            accept_environmental_proof_drift=accept_environmental_proof_drift,
            warnings=drift_warnings
            + pre_restore_result["warnings"]
            + [_warning("replace", "replace_failed", f"Restore temp file was written but atomic replace failed: {type(exc).__name__}: {exc}")],
        )

    sha256_after_restore = _sha256_for_existing_file(target_path)
    restore_completed_at = _utc_now().isoformat().replace("+00:00", "Z")
    environmental_proof_after = build_cemu_environmental_proof(
        root,
        running_process_names=running_process_names,
    )

    restore_warnings = drift_warnings + pre_restore_result["warnings"]
    if sha256_after_restore != backup_hash:
        rollback_succeeded, rollback_warning = _rollback_restore_target(
            target_path,
            existed_before=target_existed_before_restore,
            original_bytes=original_target_bytes,
        )
        restore_warnings.append(
            _warning(
                "post_restore",
                "post_restore_hash_mismatch",
                "Live target hash after restore did not match the backup .bak hash; the prior state was restored.",
            )
        )
        if rollback_warning is not None:
            restore_warnings.append(rollback_warning)
        return _result(
            status="post_restore_hash_mismatch_rolled_back" if rollback_succeeded else "post_restore_hash_mismatch_rollback_failed",
            root=root,
            backup_metadata_path=metadata_path,
            backup_metadata_relative_path=metadata_relative_path,
            backup_metadata=metadata,
            backup_bak_path=backup_bak_path,
            backup_bak_relative_path=backup_bak_relative_path,
            sha256_backup_bak=backup_hash,
            sha256_before_restore=pre_restore_result["sha256_before_restore"],
            sha256_after_restore=sha256_after_restore,
            target_path=target_path,
            target_relative_path=target_relative_path,
            pre_restore_backup_path=pre_restore_result["backup_path"],
            pre_restore_backup_relative_path=pre_restore_result["backup_relative_path"],
            pre_restore_metadata_path=pre_restore_result["metadata_path"],
            pre_restore_metadata_relative_path=pre_restore_result["metadata_relative_path"],
            pre_restore_backup_written=pre_restore_result["backup_written"],
            rollback_attempted=True,
            rollback_succeeded=rollback_succeeded,
            warnings=restore_warnings,
        )

    audit_written, audit_warning = _try_append_audit_log(
        root=root,
        status="restored",
        target_relative_path=target_relative_path,
        backup_metadata_relative_path=metadata_relative_path,
        backup_bak_relative_path=backup_bak_relative_path,
        sha256_before_restore=pre_restore_result["sha256_before_restore"],
        sha256_after_restore=sha256_after_restore,
        sha256_backup_bak=backup_hash,
        environmental_proof_before=environmental_proof_before,
        environmental_proof_after=environmental_proof_after,
        operator_consent=operator_consent,
        confirmation_phrase_provided=confirmation_phrase_provided,
        accept_environmental_proof_drift=accept_environmental_proof_drift,
    )
    status = "restored"
    rollback_attempted = False
    rollback_succeeded = False
    if audit_warning is not None:
        rollback_attempted = True
        rollback_succeeded, rollback_warning = _rollback_restore_target(
            target_path,
            existed_before=target_existed_before_restore,
            original_bytes=original_target_bytes,
        )
        status = "audit_log_failed_rolled_back" if rollback_succeeded else "audit_log_failed_rollback_failed"
        restore_warnings.append(audit_warning)
        if rollback_warning is not None:
            restore_warnings.append(rollback_warning)

    return _result(
        status=status,
        root=root,
        backup_metadata_path=metadata_path,
        backup_metadata_relative_path=metadata_relative_path,
        backup_metadata=metadata,
        backup_bak_path=backup_bak_path,
        backup_bak_relative_path=backup_bak_relative_path,
        sha256_backup_bak=backup_hash,
        sha256_before_restore=pre_restore_result["sha256_before_restore"],
        sha256_after_restore=sha256_after_restore,
        bytes_written=len(backup_bytes),
        target_path=target_path,
        target_relative_path=target_relative_path,
        temp_path=temp_path,
        temp_path_relative=temp_relative_path,
        temp_written=True,
        replace_succeeded=True,
        pre_restore_backup_path=pre_restore_result["backup_path"],
        pre_restore_backup_relative_path=pre_restore_result["backup_relative_path"],
        pre_restore_metadata_path=pre_restore_result["metadata_path"],
        pre_restore_metadata_relative_path=pre_restore_result["metadata_relative_path"],
        pre_restore_backup_written=pre_restore_result["backup_written"],
        environmental_proof_before=_environmental_proof_result_block(environmental_proof_before),
        environmental_proof_after=_environmental_proof_result_block(environmental_proof_after),
        environmental_proof_hash_matched_metadata=proof_hash_matched,
        operator_consent=operator_consent,
        confirmation_phrase_provided=confirmation_phrase_provided,
        accept_environmental_proof_drift=accept_environmental_proof_drift,
        audit_log_written=audit_written,
        restore_succeeded=(status == "restored"),
        restore_completed_at=restore_completed_at,
        rollback_attempted=rollback_attempted,
        rollback_succeeded=rollback_succeeded,
        warnings=restore_warnings,
    )


def _read_backup_metadata(root: Path, metadata_path: Path) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, str]]]:
    if _relative_path_or_none(root, metadata_path) is None:
        return None, _warning("backup_metadata", "metadata_outside_drive_root", "Backup metadata path resolves outside drive_root.")
    if not metadata_path.exists():
        return None, _warning("backup_metadata", "metadata_missing", "Backup metadata path does not exist.")
    if not metadata_path.is_file():
        return None, _warning("backup_metadata", "metadata_not_file", "Backup metadata path exists but is not a file.")

    try:
        parsed = json.loads(metadata_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return None, _warning("backup_metadata", "metadata_json_error", f"Backup metadata JSON could not be parsed: {exc}.")
    except OSError as exc:
        return None, _warning("backup_metadata", "metadata_read_error", f"Could not read backup metadata: {type(exc).__name__}: {exc}")

    if not isinstance(parsed, dict):
        return None, _warning("backup_metadata", "metadata_not_object", "Backup metadata JSON must be an object.")
    if parsed.get("backup_schema") != BACKUP_SCHEMA:
        return parsed, _warning("backup_metadata", "backup_schema_mismatch", "Backup metadata schema is not cemu_controller_config_backup_v1.")
    if parsed.get("config_kind") != CONTROLLER_PROFILE_CONFIG_KIND:
        return parsed, _warning("backup_metadata", "unsupported_config_kind", "Only controller_profile_xml Restore is supported in this slice.")
    return parsed, None


def _read_verified_backup_bak(
    root: Path,
    metadata: Mapping[str, Any],
) -> Tuple[Optional[Path], Optional[str], bytes, Optional[str], Optional[Dict[str, str]]]:
    raw_backup_path = metadata.get("backup_path")
    if not raw_backup_path:
        return None, None, b"", None, _warning("backup_bak", "backup_path_missing", "Backup metadata does not include backup_path.")

    backup_path = Path(str(raw_backup_path)).resolve()
    backup_relative_path = _relative_path_or_none(root, backup_path)
    if backup_relative_path is None:
        return backup_path, None, b"", None, _warning("backup_bak", "backup_path_outside_drive_root", "Backup .bak path resolves outside drive_root.")
    if not backup_path.exists() or not backup_path.is_file():
        return backup_path, backup_relative_path, b"", None, _warning("backup_bak", "backup_bak_missing_or_corrupt", "Backup .bak file is missing.")

    try:
        backup_bytes = backup_path.read_bytes()
    except OSError as exc:
        return backup_path, backup_relative_path, b"", None, _warning("backup_bak", "backup_bak_read_error", f"Could not read backup .bak bytes: {type(exc).__name__}: {exc}")

    backup_hash = hashlib.sha256(backup_bytes).hexdigest()
    if backup_hash != metadata.get("sha256_before"):
        return backup_path, backup_relative_path, backup_bytes, backup_hash, _warning("backup_bak", "backup_bak_missing_or_corrupt", "Backup .bak hash does not match metadata sha256_before.")
    return backup_path, backup_relative_path, backup_bytes, backup_hash, None


def _target_from_metadata(
    root: Path,
    metadata: Mapping[str, Any],
) -> Tuple[Optional[Path], Optional[str], Optional[Dict[str, str]]]:
    raw_target_path = metadata.get("original_path")
    if not raw_target_path:
        return None, None, _warning("target", "missing_original_path", "Backup metadata does not include original_path.")

    target_path = Path(str(raw_target_path)).resolve()
    target_relative_path = _relative_path_or_none(root, target_path)
    if target_relative_path is None:
        return target_path, None, _warning("target", "target_outside_drive_root", "Original Cemu target path resolves outside drive_root.")
    if not _is_cemu_controller_profile_path(target_relative_path):
        return target_path, target_relative_path, _warning("target", "target_not_cemu_controller_profile", "Original target is not a Cemu controllerProfiles/*.xml file.")
    return target_path, target_relative_path, None


def _create_pre_restore_backup(
    *,
    root: Path,
    target_path: Path,
    target_relative_path: str,
    metadata_path: Path,
    metadata_relative_path: Optional[str],
    metadata: Mapping[str, Any],
) -> Dict[str, Any]:
    if not target_path.exists():
        return {
            "status": "skipped",
            "backup_path": None,
            "backup_relative_path": None,
            "metadata_path": None,
            "metadata_relative_path": None,
            "backup_written": False,
            "sha256_before_restore": None,
            "warnings": [
                _warning(
                    "pre_restore_backup",
                    "pre_restore_skipped_target_missing",
                    "Current Cemu target is missing; pre-restore backup was skipped.",
                )
            ],
        }
    if not target_path.is_file():
        return _pre_restore_failure("Current Cemu target exists but is not a file.")

    try:
        current_bytes = target_path.read_bytes()
    except OSError as exc:
        return _pre_restore_failure(f"Could not read current target before restore: {type(exc).__name__}: {exc}")

    sha256_before_restore = hashlib.sha256(current_bytes).hexdigest()
    timestamp = _utc_timestamp_for_filename()
    date_part = _utc_now().strftime("%Y%m%d")
    config_kind = str(metadata.get("config_kind") or CONTROLLER_PROFILE_CONFIG_KIND)
    backup_dir = (root / BACKUP_ROOT_RELATIVE / config_kind / date_part).resolve()
    base_name = f"{timestamp}-{sha256_before_restore[:12]}-pre"
    backup_path = backup_dir / f"{base_name}.bak"
    metadata_sidecar_path = backup_dir / f"{base_name}.metadata.json"

    try:
        backup_dir.relative_to((root / BACKUP_ROOT_RELATIVE).resolve())
        backup_dir.mkdir(parents=True, exist_ok=True)
        _write_bytes_exclusive(backup_path, current_bytes)
        _write_text_exclusive(
            metadata_sidecar_path,
            json.dumps(
                {
                    "backup_schema": BACKUP_SCHEMA,
                    "emulator": CEMU_EMULATOR_ID,
                    "config_kind": config_kind,
                    "original_path": str(target_path),
                    "original_relative_path": target_relative_path,
                    "backup_path": str(backup_path),
                    "backup_relative_path": _relative_path_or_none(root, backup_path),
                    "metadata_path": str(metadata_sidecar_path),
                    "metadata_relative_path": _relative_path_or_none(root, metadata_sidecar_path),
                    "sha256_before": sha256_before_restore,
                    "bytes_copied": len(current_bytes),
                    "created_at": _utc_now().isoformat().replace("+00:00", "Z"),
                    "generated_by": RESTORE_HELPER_ID,
                    "live_write_authority": "cemu_service_only",
                    "restore_eligible": True,
                    "pre_restore_for_metadata_path": str(metadata_path),
                    "pre_restore_for_metadata_relative_path": metadata_relative_path,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
        )
    except Exception as exc:
        backup_removed = _unlink_if_present(backup_path)
        metadata_removed = _unlink_if_present(metadata_sidecar_path)
        return {
            "status": "failed",
            "backup_path": backup_path,
            "backup_relative_path": _relative_path_or_none(root, backup_path),
            "metadata_path": metadata_sidecar_path,
            "metadata_relative_path": _relative_path_or_none(root, metadata_sidecar_path),
            "backup_written": False,
            "sha256_before_restore": sha256_before_restore,
            "warnings": [
                _warning(
                    "pre_restore_backup",
                    "pre_restore_backup_failed",
                    (
                        "Could not create the complete pre-restore backup pair; "
                        f"partial artifacts removed={backup_removed and metadata_removed}: "
                        f"{type(exc).__name__}: {exc}"
                    ),
                )
            ],
        }

    return {
        "status": "written",
        "backup_path": backup_path,
        "backup_relative_path": _relative_path_or_none(root, backup_path),
        "metadata_path": metadata_sidecar_path,
        "metadata_relative_path": _relative_path_or_none(root, metadata_sidecar_path),
        "backup_written": True,
        "sha256_before_restore": sha256_before_restore,
        "warnings": [],
    }


def _pre_restore_failure(reason: str) -> Dict[str, Any]:
    return {
        "status": "failed",
        "backup_path": None,
        "backup_relative_path": None,
        "metadata_path": None,
        "metadata_relative_path": None,
        "backup_written": False,
        "sha256_before_restore": None,
        "warnings": [_warning("pre_restore_backup", "pre_restore_backup_failed", reason)],
    }


def _environmental_proof_warning(
    metadata: Mapping[str, Any],
    environmental_proof: Mapping[str, Any],
) -> Optional[Dict[str, str]]:
    if _cemu_running_state(environmental_proof) is not False:
        return _warning("cemu_process", "cemu_process_not_dead", "Cemu.exe PID is not verified fully dead; Restore refused.")
    if not _proof_hash_matches_metadata(metadata, environmental_proof):
        return _warning("environmental_proof", "environmental_proof_drifted", "Current environmental proof hash differs from backup metadata.")
    return None


def _proof_hash_matches_metadata(metadata: Mapping[str, Any], environmental_proof: Mapping[str, Any]) -> bool:
    return bool(metadata.get("environmental_proof_hash") and metadata.get("environmental_proof_hash") == environmental_proof.get("proof_hash"))


def _cemu_running_state(environmental_proof: Mapping[str, Any]) -> Any:
    discovery_summary = environmental_proof.get("discovery_summary") or {}
    cemu_process = discovery_summary.get("cemu_process") or {}
    return cemu_process.get("running")


def _validate_temp_path(root: Path, target_path: Path, temp_path: Path) -> Optional[Dict[str, str]]:
    if temp_path.exists():
        return _warning("temp_path", "temp_path_already_exists", "Cemu Restore temp path already exists.")
    if temp_path.parent.resolve() != target_path.parent.resolve():
        return _warning("temp_path", "temp_path_wrong_parent", "Cemu Restore temp path is not a sibling of the target.")
    if _relative_path_or_none(root, temp_path) is None:
        return _warning("temp_path", "temp_path_outside_drive_root", "Cemu Restore temp path resolves outside drive_root.")
    return None


def _write_temp_file(temp_path: Path, backup_bytes: bytes) -> None:
    with temp_path.open("xb") as temp_file:
        temp_file.write(backup_bytes)
        temp_file.flush()
        os.fsync(temp_file.fileno())


def _write_bytes_exclusive(path: Path, value: bytes) -> None:
    with path.open("xb") as backup_file:
        backup_file.write(value)


def _write_text_exclusive(path: Path, value: str) -> None:
    with path.open("x", encoding="utf-8") as metadata_file:
        metadata_file.write(value)


def _cleanup_temp_file(temp_path: Path) -> Tuple[bool, bool]:
    if not temp_path.exists():
        return False, False
    try:
        temp_path.unlink()
        return True, True
    except Exception:
        return True, False


def _rollback_restore_target(
    target_path: Path,
    *,
    existed_before: bool,
    original_bytes: bytes,
) -> Tuple[bool, Optional[Dict[str, str]]]:
    rollback_temp = target_path.parent / f"{target_path.name}.rollback.tmp.{_utc_timestamp_for_filename()}"
    try:
        if existed_before:
            _write_temp_file(rollback_temp, original_bytes)
            os.replace(rollback_temp, target_path)
            if target_path.read_bytes() != original_bytes:
                raise OSError("rollback readback did not match the pre-restore bytes")
        else:
            if target_path.exists():
                target_path.unlink()
            if target_path.exists():
                raise OSError("rollback could not remove the newly created target")
        return True, None
    except Exception as exc:
        _cleanup_temp_file(rollback_temp)
        return False, _warning(
            "rollback",
            "rollback_failed",
            f"Could not restore the pre-restore Cemu state: {type(exc).__name__}: {exc}",
        )


def _unlink_if_present(path: Path) -> bool:
    try:
        if path.exists():
            path.unlink()
        return not path.exists()
    except OSError:
        return False


def _try_append_audit_log(
    *,
    root: Path,
    status: str,
    target_relative_path: Optional[str],
    backup_metadata_relative_path: Optional[str],
    backup_bak_relative_path: Optional[str],
    sha256_before_restore: Optional[str],
    sha256_after_restore: Optional[str],
    sha256_backup_bak: Optional[str],
    environmental_proof_before: Mapping[str, Any],
    environmental_proof_after: Mapping[str, Any],
    operator_consent: bool,
    confirmation_phrase_provided: bool,
    accept_environmental_proof_drift: bool,
) -> Tuple[bool, Optional[Dict[str, str]]]:
    try:
        _append_restore_audit_log_line(
            root,
            _restore_audit_log_line(
                status=status,
                target_relative_path=target_relative_path,
                backup_metadata_relative_path=backup_metadata_relative_path,
                backup_bak_relative_path=backup_bak_relative_path,
                sha256_before_restore=sha256_before_restore,
                sha256_after_restore=sha256_after_restore,
                sha256_backup_bak=sha256_backup_bak,
                environmental_proof_before=environmental_proof_before,
                environmental_proof_after=environmental_proof_after,
                operator_consent=operator_consent,
                confirmation_phrase_provided=confirmation_phrase_provided,
                accept_environmental_proof_drift=accept_environmental_proof_drift,
            ),
        )
        return True, None
    except Exception as exc:
        return False, _warning("audit_log", "audit_log_write_failed", f"Cemu Restore audit append failed: {type(exc).__name__}: {exc}")


def _append_restore_audit_log_line(root: Path, line: Mapping[str, Any]) -> None:
    audit_log_path = (root / RESTORE_AUDIT_LOG_RELATIVE).resolve()
    audit_log_path.parent.mkdir(parents=True, exist_ok=True)
    with audit_log_path.open("a", encoding="utf-8") as audit_file:
        audit_file.write(json.dumps(dict(line), sort_keys=True) + "\n")


def _restore_audit_log_line(
    *,
    status: str,
    target_relative_path: Optional[str],
    backup_metadata_relative_path: Optional[str],
    backup_bak_relative_path: Optional[str],
    sha256_before_restore: Optional[str],
    sha256_after_restore: Optional[str],
    sha256_backup_bak: Optional[str],
    environmental_proof_before: Mapping[str, Any],
    environmental_proof_after: Mapping[str, Any],
    operator_consent: bool,
    confirmation_phrase_provided: bool,
    accept_environmental_proof_drift: bool,
) -> Dict[str, Any]:
    return {
        "utc_iso": _utc_now().isoformat().replace("+00:00", "Z"),
        "target_relative_path": target_relative_path,
        "backup_metadata_relative_path": backup_metadata_relative_path,
        "backup_bak_relative_path": backup_bak_relative_path,
        "sha256_before_restore": sha256_before_restore,
        "sha256_after_restore": sha256_after_restore,
        "sha256_backup_bak": sha256_backup_bak,
        "environmental_proof_hash_before": environmental_proof_before.get("proof_hash"),
        "environmental_proof_hash_after": environmental_proof_after.get("proof_hash"),
        "operator_consent": operator_consent,
        "confirmation_phrase_provided": confirmation_phrase_provided,
        "accept_environmental_proof_drift": accept_environmental_proof_drift,
        "status": status,
        "restore_schema_version": RESTORE_SCHEMA_VERSION,
        "generated_by": RESTORE_HELPER_ID,
    }


def _result(
    *,
    status: str,
    root: Path,
    backup_metadata_path: Path,
    backup_metadata_relative_path: Optional[str],
    backup_metadata: Optional[Mapping[str, Any]] = None,
    restore_succeeded: bool = False,
    restore_completed_at: Optional[str] = None,
    target_path: Optional[Path] = None,
    target_relative_path: Optional[str] = None,
    backup_bak_path: Optional[Path] = None,
    backup_bak_relative_path: Optional[str] = None,
    sha256_backup_bak: Optional[str] = None,
    sha256_before_restore: Optional[str] = None,
    sha256_after_restore: Optional[str] = None,
    bytes_written: int = 0,
    temp_path: Optional[Path] = None,
    temp_path_relative: Optional[str] = None,
    temp_written: bool = False,
    replace_succeeded: bool = False,
    temp_cleanup_attempted: bool = False,
    temp_cleanup_succeeded: bool = False,
    pre_restore_backup_path: Optional[Path] = None,
    pre_restore_backup_relative_path: Optional[str] = None,
    pre_restore_metadata_path: Optional[Path] = None,
    pre_restore_metadata_relative_path: Optional[str] = None,
    pre_restore_backup_written: bool = False,
    environmental_proof_before: Optional[Mapping[str, Any]] = None,
    environmental_proof_after: Optional[Mapping[str, Any]] = None,
    environmental_proof_hash_matched_metadata: Optional[bool] = None,
    operator_consent: bool = False,
    confirmation_phrase_provided: bool = False,
    accept_environmental_proof_drift: bool = False,
    audit_log_written: bool = False,
    rollback_attempted: bool = False,
    rollback_succeeded: bool = False,
    warnings: Optional[List[Mapping[str, str]]] = None,
) -> Dict[str, Any]:
    audit_log_path = (root / RESTORE_AUDIT_LOG_RELATIVE).resolve()
    return {
        "status": status,
        "emulator": CEMU_EMULATOR_ID,
        "restore_schema_version": RESTORE_SCHEMA_VERSION,
        "generated_by": RESTORE_HELPER_ID,
        "restore_succeeded": restore_succeeded,
        "restore_completed_at": restore_completed_at,
        "target_path": str(target_path) if target_path else None,
        "target_relative_path": target_relative_path,
        "backup_metadata_path": str(backup_metadata_path),
        "backup_metadata_relative_path": backup_metadata_relative_path,
        "backup_metadata": dict(backup_metadata) if backup_metadata else None,
        "backup_bak_path": str(backup_bak_path) if backup_bak_path else None,
        "backup_bak_relative_path": backup_bak_relative_path,
        "sha256_backup_bak": sha256_backup_bak,
        "sha256_before_restore": sha256_before_restore,
        "sha256_after_restore": sha256_after_restore,
        "bytes_written": bytes_written,
        "temp_path": str(temp_path) if temp_path else None,
        "temp_path_relative": temp_path_relative,
        "temp_written": temp_written,
        "replace_succeeded": replace_succeeded,
        "temp_cleanup_attempted": temp_cleanup_attempted,
        "temp_cleanup_succeeded": temp_cleanup_succeeded,
        "pre_restore_backup_path": str(pre_restore_backup_path) if pre_restore_backup_path else None,
        "pre_restore_backup_relative_path": pre_restore_backup_relative_path,
        "pre_restore_metadata_path": str(pre_restore_metadata_path) if pre_restore_metadata_path else None,
        "pre_restore_metadata_relative_path": pre_restore_metadata_relative_path,
        "pre_restore_backup_written": pre_restore_backup_written,
        "environmental_proof_before": _environmental_proof_result_block(environmental_proof_before),
        "environmental_proof_after": _environmental_proof_result_block(environmental_proof_after),
        "environmental_proof_hash_matched_metadata": environmental_proof_hash_matched_metadata,
        "operator_consent": operator_consent,
        "confirmation_phrase_provided": confirmation_phrase_provided,
        "accept_environmental_proof_drift": accept_environmental_proof_drift,
        "audit_log_path": str(audit_log_path),
        "audit_log_relative_path": _relative_path_or_none(root, audit_log_path),
        "audit_log_written": audit_log_written,
        "rollback_attempted": rollback_attempted,
        "rollback_succeeded": rollback_succeeded,
        "warnings": [_normalize_warning(warning) for warning in warnings or []],
        "operator_rules": _operator_rules(),
        "safety": _safety_metadata(),
        "provenance": _provenance_metadata(),
    }


def _environmental_proof_result_block(proof: Optional[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    if proof is None:
        return None
    return {
        "proof_schema_version": proof.get("proof_schema_version"),
        "proof_hash_algorithm": proof.get("proof_hash_algorithm"),
        "proof_hash": proof.get("proof_hash"),
        "discovery_summary": proof.get("discovery_summary"),
        "preflight": proof.get("preflight"),
        "operator_rules": proof.get("operator_rules"),
    }


def _sha256_for_existing_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _resolve_path(root: Path, path_value: PathValue) -> Path:
    path = Path(path_value)
    if path.is_absolute():
        return path.resolve()
    return (root / path).resolve()


def _relative_path_or_none(root: Path, path: Path) -> Optional[str]:
    try:
        return path.resolve().relative_to(root).as_posix()
    except ValueError:
        return None


def _is_cemu_controller_profile_path(relative_path: str) -> bool:
    parts = [
        part.casefold()
        for part in relative_path.replace("\\", "/").split("/")
        if part not in {"", "."}
    ]
    if len(parts) < 4:
        return False
    if parts[-2] != "controllerprofiles":
        return False
    if not parts[-1].endswith(".xml"):
        return False
    if parts[0] == "emulators" and _is_cemu_folder(parts[1]):
        return True
    return len(parts) >= 5 and parts[0] == "launchbox" and parts[1] == "emulators" and _is_cemu_folder(parts[2])


def _is_cemu_folder(folder_name: str) -> bool:
    return folder_name == "cemu" or folder_name.startswith("cemu_") or folder_name.startswith("cemu-")


def _safe_filename(filename: str) -> str:
    cleaned = []
    for character in filename:
        if character.isalnum() or character in {".", "-", "_"}:
            cleaned.append(character)
        else:
            cleaned.append("-")
    safe = "".join(cleaned).strip(".-_")
    return safe or "cemu-config.xml"


def _utc_timestamp_for_filename() -> str:
    return _utc_now().strftime("%Y%m%dT%H%M%S%fZ")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_warning(raw_warning: Mapping[str, str]) -> Dict[str, str]:
    return {
        "source": str(raw_warning.get("source") or "restore"),
        "code": str(raw_warning.get("code") or "legacy"),
        "reason": str(raw_warning.get("reason") or raw_warning),
    }


def _warning(source: str, code: str, reason: str) -> Dict[str, str]:
    return {
        "source": source,
        "code": code,
        "reason": reason,
    }


def _operator_rules() -> Dict[str, bool]:
    return {
        "future_apply_requires_cemu_exe_dead": True,
        "future_restore_requires_cemu_exe_dead": True,
        "launchbox_or_bigbox_may_remain_open_if_idle": True,
        "no_visible_game_session_is_not_sufficient": True,
    }


def _safety_metadata() -> Dict[str, Any]:
    return {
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


def _provenance_metadata() -> Dict[str, str]:
    return {
        "generated_by": RESTORE_HELPER_ID,
        "restore_scope": "cemu_controller_profile_restore",
        "backup_source": BACKUP_SCHEMA,
        "environmental_proof_source": PROOF_HELPER_ID,
        "encoding_policy": "restore_backup_bytes_verbatim",
        "live_write_authority": "cemu_service_only",
    }
