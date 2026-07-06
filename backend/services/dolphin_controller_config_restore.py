from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple, Union

from .dolphin_controller_config_backup import (
    append_dolphin_gcpadnew_apply_log,
    create_dolphin_gcpadnew_backup,
)
from .dolphin_controller_config_parser import parse_dolphin_controller_config_text


PathValue = Union[str, Path]

RESTORE_HELPER_ID = "dolphin_controller_config_restore_v1"
BACKUP_HELPER_ID = "dolphin_controller_config_backup_v1"
GCPADNEW_SUFFIX = "user/config/gcpadnew.ini"
BACKUP_ROOT_PARTS = (".aa", "backups", "dolphin", "gcpadnew")


def restore_dolphin_gcpadnew_backup(
    drive_root: PathValue,
    *,
    target_path: PathValue,
    backup_path: PathValue,
    backup_metadata_path: Optional[PathValue] = None,
    correlation_id: Optional[str] = None,
    operator_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Restore a validated Dolphin GCPadNew.ini backup to one live target."""

    root = Path(drive_root).resolve()
    safe_correlation_id = _safe_correlation_id(correlation_id)
    safe_operator_id = str(operator_id).strip() if operator_id not in (None, "") else None

    target_error, resolved_target, target_relative_path = _resolve_restore_target(
        root,
        target_path,
    )
    if target_error:
        return _restore_envelope(
            status="rejected",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            target_path=resolved_target,
            target_relative_path=target_relative_path,
            warnings=[{"reason": target_error}],
        )

    backup_error, resolved_backup, backup_relative_path = _resolve_backup_path(
        root,
        backup_path,
    )
    if backup_error:
        return _restore_envelope(
            status="rejected",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            target_path=resolved_target,
            target_relative_path=target_relative_path,
            backup_path=resolved_backup,
            backup_relative_path=backup_relative_path,
            warnings=[{"reason": backup_error}],
        )

    if not resolved_backup or not resolved_backup.exists():
        return _restore_envelope(
            status="backup_missing",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            target_path=resolved_target,
            target_relative_path=target_relative_path,
            backup_path=resolved_backup,
            backup_relative_path=backup_relative_path,
            warnings=[{"reason": "Dolphin restore backup file is missing."}],
        )

    metadata_error, resolved_metadata, metadata_relative_path = _resolve_metadata_path(
        root,
        resolved_backup,
        backup_metadata_path,
    )
    if metadata_error:
        return _restore_envelope(
            status="metadata_mismatch",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            target_path=resolved_target,
            target_relative_path=target_relative_path,
            backup_path=resolved_backup,
            backup_relative_path=backup_relative_path,
            backup_metadata_path=resolved_metadata,
            backup_metadata_relative_path=metadata_relative_path,
            warnings=[{"reason": metadata_error}],
        )

    try:
        backup_bytes = _read_bytes(resolved_backup)
    except OSError as exc:
        return _restore_envelope(
            status="backup_missing",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            target_path=resolved_target,
            target_relative_path=target_relative_path,
            backup_path=resolved_backup,
            backup_relative_path=backup_relative_path,
            backup_metadata_path=resolved_metadata,
            backup_metadata_relative_path=metadata_relative_path,
            warnings=[{"reason": f"Could not read Dolphin restore backup: {exc}"}],
        )

    metadata, metadata_warnings = _load_backup_metadata(resolved_metadata)
    if metadata is None:
        return _restore_envelope(
            status="metadata_mismatch",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            target_path=resolved_target,
            target_relative_path=target_relative_path,
            backup_path=resolved_backup,
            backup_relative_path=backup_relative_path,
            backup_metadata_path=resolved_metadata,
            backup_metadata_relative_path=metadata_relative_path,
            warnings=metadata_warnings,
        )

    backup_hash = _sha256_bytes(backup_bytes)
    metadata_failures = _metadata_mismatch_reasons(
        root=root,
        metadata=metadata,
        target_path=resolved_target,
        target_relative_path=target_relative_path,
        backup_path=resolved_backup,
        backup_relative_path=backup_relative_path,
        backup_hash=backup_hash,
    )
    if metadata_failures:
        return _restore_envelope(
            status="metadata_mismatch",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            target_path=resolved_target,
            target_relative_path=target_relative_path,
            backup_path=resolved_backup,
            backup_relative_path=backup_relative_path,
            backup_metadata_path=resolved_metadata,
            backup_metadata_relative_path=metadata_relative_path,
            backup_hash=backup_hash,
            warnings=[{"reason": reason} for reason in metadata_failures],
        )

    pre_restore_backup = create_dolphin_gcpadnew_backup(
        root,
        _pre_restore_candidate(root, resolved_target),
        correlation_id=safe_correlation_id,
    )
    if pre_restore_backup.get("status") != "backed_up":
        return _restore_envelope(
            status="pre_restore_backup_failed",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            target_path=resolved_target,
            target_relative_path=target_relative_path,
            backup_path=resolved_backup,
            backup_relative_path=backup_relative_path,
            backup_metadata_path=resolved_metadata,
            backup_metadata_relative_path=metadata_relative_path,
            backup_hash=backup_hash,
            pre_restore_backup=pre_restore_backup,
            warnings=[
                {"reason": "Dolphin restore rejected because pre-restore backup failed."}
            ],
        )

    try:
        _write_backup_bytes(resolved_target, backup_bytes)
    except OSError as exc:
        return _restore_envelope(
            status="write_failed",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            target_path=resolved_target,
            target_relative_path=target_relative_path,
            backup_path=resolved_backup,
            backup_relative_path=backup_relative_path,
            backup_metadata_path=resolved_metadata,
            backup_metadata_relative_path=metadata_relative_path,
            pre_restore_backup=pre_restore_backup,
            pre_restore_hash=pre_restore_backup.get("pre_write_hash"),
            backup_hash=backup_hash,
            warnings=[{"reason": f"Could not restore Dolphin GCPadNew.ini: {exc}"}],
        )

    validation = _validate_restored_file(
        root=root,
        target_path=resolved_target,
        target_relative_path=target_relative_path,
        backup_path=resolved_backup,
        backup_relative_path=backup_relative_path,
        metadata_path=resolved_metadata,
        metadata_relative_path=metadata_relative_path,
        metadata=metadata,
        backup_hash=backup_hash,
        pre_restore_backup=pre_restore_backup,
    )

    if validation["status"] != "passed":
        log_result = _append_restore_log(
            root=root,
            status="validation_failed",
            target_relative_path=target_relative_path,
            backup_relative_path=backup_relative_path,
            pre_restore_backup=pre_restore_backup,
            pre_restore_hash=pre_restore_backup.get("pre_write_hash"),
            backup_hash=backup_hash,
            restored_hash=validation.get("restored_hash"),
            validation=validation,
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            success=False,
        )
        warnings = [{"reason": "Dolphin restore validation failed after live write."}]
        if log_result.get("status") != "logged":
            warnings.extend(log_result.get("warnings") or [])
        return _restore_envelope(
            status="validation_failed",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            target_path=resolved_target,
            target_relative_path=target_relative_path,
            backup_path=resolved_backup,
            backup_relative_path=backup_relative_path,
            backup_metadata_path=resolved_metadata,
            backup_metadata_relative_path=metadata_relative_path,
            pre_restore_backup=pre_restore_backup,
            pre_restore_hash=pre_restore_backup.get("pre_write_hash"),
            backup_hash=backup_hash,
            restored_hash=validation.get("restored_hash"),
            write_completed=True,
            validation=validation,
            warnings=warnings,
        )

    log_result = _append_restore_log(
        root=root,
        status="restored",
        target_relative_path=target_relative_path,
        backup_relative_path=backup_relative_path,
        pre_restore_backup=pre_restore_backup,
        pre_restore_hash=pre_restore_backup.get("pre_write_hash"),
        backup_hash=backup_hash,
        restored_hash=validation.get("restored_hash"),
        validation=validation,
        correlation_id=safe_correlation_id,
        operator_id=safe_operator_id,
        success=True,
    )

    if log_result.get("status") != "logged":
        return _restore_envelope(
            status="log_failed",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            target_path=resolved_target,
            target_relative_path=target_relative_path,
            backup_path=resolved_backup,
            backup_relative_path=backup_relative_path,
            backup_metadata_path=resolved_metadata,
            backup_metadata_relative_path=metadata_relative_path,
            pre_restore_backup=pre_restore_backup,
            pre_restore_hash=pre_restore_backup.get("pre_write_hash"),
            backup_hash=backup_hash,
            restored_hash=validation.get("restored_hash"),
            write_completed=True,
            validation=validation,
            warnings=list(log_result.get("warnings") or []),
        )

    return _restore_envelope(
        status="restored",
        correlation_id=safe_correlation_id,
        operator_id=safe_operator_id,
        target_path=resolved_target,
        target_relative_path=target_relative_path,
        backup_path=resolved_backup,
        backup_relative_path=backup_relative_path,
        backup_metadata_path=resolved_metadata,
        backup_metadata_relative_path=metadata_relative_path,
        pre_restore_backup=pre_restore_backup,
        pre_restore_hash=pre_restore_backup.get("pre_write_hash"),
        backup_hash=backup_hash,
        restored_hash=validation.get("restored_hash"),
        write_completed=True,
        validation=validation,
    )


def _resolve_restore_target(
    root: Path,
    target_path: PathValue,
) -> Tuple[Optional[str], Optional[Path], Optional[str]]:
    resolved_target = Path(target_path).resolve()
    try:
        resolved_target.relative_to(root)
    except ValueError:
        return "Dolphin restore target resolves outside drive_root.", resolved_target, None

    target_relative_path = _relative_path_text(root, resolved_target)
    if not target_relative_path.casefold().endswith(GCPADNEW_SUFFIX):
        return (
            "Dolphin restore may only write User/Config/GCPadNew.ini.",
            resolved_target,
            target_relative_path,
        )

    return None, resolved_target, target_relative_path


def _resolve_backup_path(
    root: Path,
    backup_path: PathValue,
) -> Tuple[Optional[str], Optional[Path], Optional[str]]:
    resolved_backup = Path(backup_path).resolve()
    try:
        resolved_backup.relative_to(root)
    except ValueError:
        return "Dolphin restore backup resolves outside drive_root.", resolved_backup, None

    backup_relative_path = _relative_path_text(root, resolved_backup)
    if not _is_allowed_backup_relative_path(backup_relative_path):
        return (
            "Dolphin restore backup must be under .aa/backups/dolphin/gcpadnew/YYYYMMDD/.",
            resolved_backup,
            backup_relative_path,
        )

    return None, resolved_backup, backup_relative_path


def _resolve_metadata_path(
    root: Path,
    backup_path: Path,
    backup_metadata_path: Optional[PathValue],
) -> Tuple[Optional[str], Optional[Path], Optional[str]]:
    raw_metadata_path = (
        Path(backup_metadata_path)
        if backup_metadata_path is not None
        else backup_path.with_suffix(backup_path.suffix + ".metadata.json")
    )
    resolved_metadata = raw_metadata_path.resolve()
    metadata_relative_path: Optional[str] = None

    try:
        resolved_metadata.relative_to(root)
        metadata_relative_path = _relative_path_text(root, resolved_metadata)
    except ValueError:
        return "Dolphin restore metadata resolves outside drive_root.", resolved_metadata, None

    if resolved_metadata.parent != backup_path.parent:
        return (
            "Dolphin restore metadata must be in the same directory as the backup.",
            resolved_metadata,
            metadata_relative_path,
        )
    if not metadata_relative_path.casefold().endswith(".metadata.json"):
        return (
            "Dolphin restore metadata must be a .metadata.json sidecar.",
            resolved_metadata,
            metadata_relative_path,
        )
    if not resolved_metadata.exists():
        return "Dolphin restore metadata sidecar is missing.", resolved_metadata, metadata_relative_path

    return None, resolved_metadata, metadata_relative_path


def _is_allowed_backup_relative_path(backup_relative_path: str) -> bool:
    parts = backup_relative_path.replace("\\", "/").split("/")
    if len(parts) != len(BACKUP_ROOT_PARTS) + 2:
        return False
    if tuple(part.casefold() for part in parts[:4]) != BACKUP_ROOT_PARTS:
        return False
    date_part = parts[4]
    if not (len(date_part) == 8 and date_part.isdigit()):
        return False
    file_name = parts[5]
    return file_name.casefold().endswith(".bak") and "gcpadnew.ini" in file_name.casefold()


def _load_backup_metadata(metadata_path: Path) -> Tuple[Optional[Mapping[str, Any]], list[Dict[str, Any]]]:
    try:
        payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, [{"reason": f"Could not read Dolphin restore metadata: {exc}"}]
    if not isinstance(payload, Mapping):
        return None, [{"reason": "Dolphin restore metadata must be a JSON object."}]
    return payload, []


def _metadata_mismatch_reasons(
    *,
    root: Path,
    metadata: Mapping[str, Any],
    target_path: Path,
    target_relative_path: str,
    backup_path: Path,
    backup_relative_path: str,
    backup_hash: str,
) -> list[str]:
    failures: list[str] = []

    if metadata.get("emulator") != "dolphin":
        failures.append("metadata_emulator_mismatch")
    if metadata.get("config_type") != "gcpadnew_ini":
        failures.append("metadata_config_type_mismatch")
    if not _metadata_path_matches(
        root=root,
        metadata=metadata,
        absolute_key="target_path",
        relative_key="target_relative_path",
        expected_path=target_path,
        expected_relative_path=target_relative_path,
    ):
        failures.append("metadata_target_path_mismatch")
    if not _metadata_path_matches(
        root=root,
        metadata=metadata,
        absolute_key="backup_path",
        relative_key="backup_relative_path",
        expected_path=backup_path,
        expected_relative_path=backup_relative_path,
    ):
        failures.append("metadata_backup_path_mismatch")
    if metadata.get("pre_write_hash") != backup_hash:
        failures.append("metadata_pre_write_hash_mismatch")

    return failures


def _metadata_path_matches(
    *,
    root: Path,
    metadata: Mapping[str, Any],
    absolute_key: str,
    relative_key: str,
    expected_path: Path,
    expected_relative_path: str,
) -> bool:
    absolute_matches = False
    raw_absolute = metadata.get(absolute_key)
    if raw_absolute:
        try:
            absolute_matches = Path(str(raw_absolute)).resolve() == expected_path.resolve()
        except OSError:
            absolute_matches = False

    relative_matches = False
    raw_relative = metadata.get(relative_key)
    if raw_relative:
        expected = expected_relative_path.casefold()
        supplied = str(raw_relative).replace("\\", "/").strip("/").casefold()
        relative_matches = supplied == expected
        if not relative_matches:
            try:
                resolved_relative = Path(str(raw_relative)).resolve().relative_to(root)
                relative_matches = resolved_relative.as_posix().casefold() == expected
            except ValueError:
                relative_matches = False

    return absolute_matches or relative_matches


def _pre_restore_candidate(root: Path, target_path: Path) -> Dict[str, Any]:
    return {
        "path": _relative_path_text(root, target_path),
        "absolute_path": str(target_path),
        "exists": target_path.exists(),
        "eligible_for_future_apply": True,
        "label": "Dolphin restore pre-restore backup target",
        "purpose": "pre_restore_backup",
    }


def _write_backup_bytes(target_path: Path, backup_bytes: bytes) -> None:
    target_path.write_bytes(backup_bytes)


def _validate_restored_file(
    *,
    root: Path,
    target_path: Path,
    target_relative_path: str,
    backup_path: Path,
    backup_relative_path: str,
    metadata_path: Path,
    metadata_relative_path: str,
    metadata: Mapping[str, Any],
    backup_hash: str,
    pre_restore_backup: Mapping[str, Any],
) -> Dict[str, Any]:
    failures: list[str] = []
    parser_status: Optional[str] = None
    restored_hash: Optional[str] = None

    target_exists = target_path.exists()
    if not target_exists:
        failures.append("target_missing_after_restore")

    target_error, resolved_target, resolved_target_relative = _resolve_restore_target(
        root,
        target_path,
    )
    if target_error:
        failures.append("target_boundary_failed_after_restore")
    if resolved_target != target_path or resolved_target_relative != target_relative_path:
        failures.append("target_path_changed_after_restore")

    backup_error, resolved_backup, resolved_backup_relative = _resolve_backup_path(
        root,
        backup_path,
    )
    if backup_error or resolved_backup != backup_path or resolved_backup_relative != backup_relative_path:
        failures.append("backup_boundary_failed_after_restore")

    metadata_error, resolved_metadata, resolved_metadata_relative = _resolve_metadata_path(
        root,
        backup_path,
        metadata_path,
    )
    if (
        metadata_error
        or resolved_metadata != metadata_path
        or resolved_metadata_relative != metadata_relative_path
    ):
        failures.append("metadata_boundary_failed_after_restore")

    backup_hash_matches_metadata = False
    try:
        current_backup_hash = _sha256_bytes(_read_bytes(backup_path))
        backup_hash_matches_metadata = (
            current_backup_hash == backup_hash
            and metadata.get("pre_write_hash") == current_backup_hash
        )
    except OSError as exc:
        failures.append(f"backup_unreadable_after_restore: {exc}")
    if not backup_hash_matches_metadata:
        failures.append("backup_hash_does_not_match_metadata_after_restore")

    pre_restore_backup_valid = _pre_restore_backup_is_valid(pre_restore_backup)
    if not pre_restore_backup_valid:
        failures.append("pre_restore_backup_invalid_after_restore")

    restored_text: Optional[str] = None
    if target_exists:
        try:
            restored_bytes = _read_bytes(target_path)
            restored_hash = _sha256_bytes(restored_bytes)
            restored_text = restored_bytes.decode("utf-8")
        except (OSError, UnicodeError) as exc:
            failures.append(f"target_unreadable_after_restore: {exc}")

    restored_hash_matches_backup = restored_hash == backup_hash
    if not restored_hash_matches_backup:
        failures.append("restored_hash_does_not_match_backup")

    if restored_text is not None:
        try:
            parsed_config = parse_dolphin_controller_config_text(restored_text)
            parser_status = str(parsed_config.get("status"))
            if parser_status != "parsed":
                failures.append(f"parser_status_not_parsed: {parser_status}")
        except Exception as exc:
            failures.append(f"parser_failed_after_restore: {exc}")

    return {
        "status": "passed" if not failures else "failed",
        "target_exists": target_exists,
        "backup_hash_matches_metadata": backup_hash_matches_metadata,
        "restored_hash_matches_backup": restored_hash_matches_backup,
        "parser_status": parser_status,
        "pre_restore_backup_valid": pre_restore_backup_valid,
        "failures": failures,
        "restored_hash": restored_hash,
    }


def _pre_restore_backup_is_valid(pre_restore_backup: Mapping[str, Any]) -> bool:
    backup_path = pre_restore_backup.get("backup_path")
    pre_restore_hash = pre_restore_backup.get("pre_write_hash")
    if not backup_path or not pre_restore_hash:
        return False
    path = Path(str(backup_path))
    if not path.exists():
        return False
    try:
        return _sha256_bytes(_read_bytes(path)) == str(pre_restore_hash)
    except OSError:
        return False


def _append_restore_log(
    *,
    root: Path,
    status: str,
    target_relative_path: str,
    backup_relative_path: str,
    pre_restore_backup: Mapping[str, Any],
    pre_restore_hash: Any,
    backup_hash: str,
    restored_hash: Any,
    validation: Mapping[str, Any],
    correlation_id: str,
    operator_id: Optional[str],
    success: bool,
) -> Dict[str, Any]:
    entry = {
        "timestamp": _log_timestamp(),
        "correlation_id": correlation_id,
        "scope": "console_wizard",
        "action": "dolphin_gcpadnew_restore",
        "panel": "console_wizard",
        "persona": "wizard",
        "emulator": "dolphin",
        "config_type": "gcpadnew_ini",
        "target_path": target_relative_path,
        "backup_path": backup_relative_path,
        "pre_restore_backup_path": pre_restore_backup.get("backup_relative_path"),
        "pre_restore_hash": pre_restore_hash,
        "backup_hash": backup_hash,
        "restored_hash": restored_hash,
        "validation_status": validation.get("status"),
        "success": success,
        "result": status,
    }
    if operator_id is not None:
        entry["operator_id"] = operator_id
    return append_dolphin_gcpadnew_apply_log(root, entry)


def _restore_envelope(
    *,
    status: str,
    correlation_id: str,
    operator_id: Optional[str],
    target_path: Optional[Path] = None,
    target_relative_path: Optional[str] = None,
    backup_path: Optional[Path] = None,
    backup_relative_path: Optional[str] = None,
    backup_metadata_path: Optional[Path] = None,
    backup_metadata_relative_path: Optional[str] = None,
    pre_restore_backup: Optional[Mapping[str, Any]] = None,
    pre_restore_hash: Optional[Any] = None,
    backup_hash: Optional[str] = None,
    restored_hash: Optional[str] = None,
    write_completed: bool = False,
    validation: Optional[Mapping[str, Any]] = None,
    warnings: Optional[list[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    pre_restore_payload = pre_restore_backup if isinstance(pre_restore_backup, Mapping) else {}
    merged_warnings = list(pre_restore_payload.get("warnings") or [])
    merged_warnings.extend(warnings or [])

    pre_restore_backup_path = pre_restore_payload.get("backup_path")
    pre_restore_backup_metadata_path = pre_restore_payload.get("metadata_path")
    resolved_pre_restore_hash = pre_restore_hash or pre_restore_payload.get("pre_write_hash")
    target_path_text = str(target_path) if target_path else None

    return {
        "status": status,
        "emulator": "dolphin",
        "config_type": "gcpadnew_ini",
        "target_path": target_path_text,
        "target_relative_path": target_relative_path,
        "backup_path": str(backup_path) if backup_path else None,
        "backup_relative_path": backup_relative_path,
        "backup_metadata_path": str(backup_metadata_path) if backup_metadata_path else None,
        "backup_metadata_relative_path": backup_metadata_relative_path,
        "pre_restore_backup_path": pre_restore_backup_path,
        "pre_restore_backup_metadata_path": pre_restore_backup_metadata_path,
        "pre_restore_hash": resolved_pre_restore_hash,
        "backup_hash": backup_hash,
        "restored_hash": restored_hash,
        "write_completed": write_completed,
        "validation": dict(validation or _not_run_validation()),
        "warnings": merged_warnings,
        "safety": _safety_metadata(write_completed=write_completed),
        "provenance": {
            "generated_by": RESTORE_HELPER_ID,
            "backup_helper": BACKUP_HELPER_ID,
            "correlation_id": correlation_id,
            "operator_id": operator_id,
        },
        "rollback": _rollback_reference(
            pre_restore_backup_path=pre_restore_backup_path,
            pre_restore_backup_metadata_path=pre_restore_backup_metadata_path,
            target_path=target_path_text,
        ),
    }


def _not_run_validation() -> Dict[str, Any]:
    return {
        "status": "not_run",
        "target_exists": False,
        "backup_hash_matches_metadata": False,
        "restored_hash_matches_backup": False,
        "parser_status": None,
        "pre_restore_backup_valid": False,
        "failures": [],
    }


def _safety_metadata(*, write_completed: bool) -> Dict[str, Any]:
    return {
        "live_write_authority": "dolphin_gcpadnew_restore_only",
        "writes_live_config": write_completed,
        "writes_only_validated_gcpadnew_target": True,
        "reads_only_dolphin_backup_root": True,
        "requires_metadata_sidecar": True,
        "creates_pre_restore_backup": True,
        "uses_operator_route_gate": False,
        "safe_for_apply": False,
        "expands_live_write_domain_ids": False,
        "calls_emulator_adapters": False,
        "calls_generate_configs": False,
        "reads_chuck_controls_json": False,
        "references_controls_json": False,
    }


def _rollback_reference(
    *,
    pre_restore_backup_path: Any,
    pre_restore_backup_metadata_path: Any,
    target_path: Optional[str],
) -> Dict[str, Any]:
    available = bool(pre_restore_backup_path and pre_restore_backup_metadata_path and target_path)
    return {
        "available": available,
        "backup_path": pre_restore_backup_path if pre_restore_backup_path else None,
        "backup_metadata_path": (
            pre_restore_backup_metadata_path if pre_restore_backup_metadata_path else None
        ),
        "target_path": target_path,
        "instruction": (
            "Restore pre_restore_backup_path to target_path after revalidating both paths."
            if available
            else None
        ),
    }


def _safe_correlation_id(correlation_id: Optional[str]) -> str:
    raw = str(correlation_id).strip() if correlation_id else uuid.uuid4().hex
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", raw).strip("-._")
    return safe or uuid.uuid4().hex


def _log_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _read_bytes(path: Path) -> bytes:
    return path.read_bytes()


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _relative_path_text(root: Path, path: Path) -> str:
    return str(path.relative_to(root)).replace("\\", "/")
