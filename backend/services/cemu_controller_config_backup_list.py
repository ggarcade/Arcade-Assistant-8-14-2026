from __future__ import annotations

from datetime import datetime
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple, Union


PathValue = Union[str, Path]

BACKUP_LIST_HELPER_ID = "cemu_controller_config_backup_list_v1"
BACKUP_LIST_SCHEMA_VERSION = "cemu_backup_list.v1"
BACKUP_SOURCE_ID = "cemu_controller_config_backup_v1"
RESTORE_SOURCE_ID = "cemu_controller_config_restore_v1"
CEMU_EMULATOR_ID = "cemu"
CEMU_BACKUP_ROOT_RELATIVE = Path(".aa") / "backups" / "cemu"
CONTROLLER_PROFILE_CONFIG_KIND = "controller_profile_xml"
KNOWN_CONFIG_KINDS = {"controller_profile_xml", "cemu_settings"}
DEFAULT_LIMIT = 100
MAX_LIMIT = 500


def list_cemu_controller_config_backups(
    drive_root: PathValue,
    *,
    config_kind: Optional[str] = None,
    include_pre_restore: bool = True,
    limit: int = DEFAULT_LIMIT,
) -> Dict[str, Any]:
    """Return read-only summaries for Cemu backup metadata sidecars."""

    root = Path(drive_root).resolve()
    backup_root = (root / CEMU_BACKUP_ROOT_RELATIVE).resolve()
    backup_root_relative = _relative_path_or_none(root, backup_root)
    warnings: List[Dict[str, str]] = []

    if config_kind is not None and config_kind not in KNOWN_CONFIG_KINDS:
        warnings.append(
            _warning(
                "config_kind",
                "unknown_config_kind_filter",
                f"Unknown Cemu backup config_kind filter: {config_kind}.",
            )
        )
        return _result(
            root=root,
            backup_root=backup_root,
            backup_root_relative=backup_root_relative,
            total_found=0,
            returned_backups=[],
            warnings=warnings,
        )

    summaries: List[Dict[str, Any]] = []
    if backup_root_relative is None:
        warnings.append(
            _warning(
                "backup_root",
                "backup_root_outside_drive_root",
                "Cemu backup root resolved outside drive_root; enumeration refused.",
            )
        )
        return _result(
            root=root,
            backup_root=backup_root,
            backup_root_relative=backup_root_relative,
            total_found=0,
            returned_backups=[],
            warnings=warnings,
        )

    if not backup_root.exists():
        warnings.append(
            _warning(
                "backup_root",
                "backup_root_missing",
                "Cemu backup root does not exist; no backups were found.",
            )
        )
        return _result(
            root=root,
            backup_root=backup_root,
            backup_root_relative=backup_root_relative,
            total_found=0,
            returned_backups=[],
            warnings=warnings,
        )

    if not backup_root.is_dir():
        warnings.append(
            _warning(
                "backup_root",
                "backup_root_not_directory",
                "Cemu backup root exists but is not a directory.",
            )
        )
        return _result(
            root=root,
            backup_root=backup_root,
            backup_root_relative=backup_root_relative,
            total_found=0,
            returned_backups=[],
            warnings=warnings,
        )

    for metadata_path in sorted(backup_root.rglob("*.metadata.json")):
        summary, summary_warning = _read_metadata_summary(root, backup_root, metadata_path)
        if summary_warning is not None:
            warnings.append(summary_warning)
        if summary is None:
            continue
        if config_kind is not None and summary.get("config_kind") != config_kind:
            continue
        if include_pre_restore is False and summary.get("is_pre_restore_backup") is True:
            continue
        summaries.append(summary)

    ordered_summaries = sorted(summaries, key=_sort_key_for_summary)
    capped_limit = _normalized_limit(limit)
    if limit > MAX_LIMIT:
        warnings.append(
            _warning(
                "limit",
                "limit_capped",
                f"Cemu backup list limit was capped at {MAX_LIMIT}.",
            )
        )
    returned = ordered_summaries[:capped_limit]

    return _result(
        root=root,
        backup_root=backup_root,
        backup_root_relative=backup_root_relative,
        total_found=len(ordered_summaries),
        returned_backups=returned,
        warnings=warnings,
    )


def _read_metadata_summary(
    root: Path,
    backup_root: Path,
    metadata_path: Path,
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, str]]]:
    metadata_path = metadata_path.resolve()
    metadata_relative_path = _relative_path_or_none(root, metadata_path)
    backup_root_relative = _relative_path_or_none(backup_root, metadata_path)
    if metadata_relative_path is None or backup_root_relative is None:
        return None, _warning(
            "metadata",
            "metadata_outside_cemu_backup_root",
            f"Refused Cemu backup metadata outside the backup root: {metadata_path}.",
        )

    try:
        parsed = json.loads(metadata_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return None, _warning(
            "metadata",
            "metadata_json_error",
            f"Could not parse Cemu backup metadata {metadata_relative_path}: {exc}.",
        )
    except OSError as exc:
        return None, _warning(
            "metadata",
            "metadata_read_error",
            f"Could not read Cemu backup metadata {metadata_relative_path}: {type(exc).__name__}: {exc}",
        )

    if not isinstance(parsed, dict):
        return None, _warning(
            "metadata",
            "metadata_not_object",
            f"Cemu backup metadata {metadata_relative_path} is not a JSON object.",
        )

    return _metadata_summary(root, metadata_path, metadata_relative_path, parsed), None


def _metadata_summary(
    root: Path,
    metadata_path: Path,
    metadata_relative_path: str,
    metadata: Mapping[str, Any],
) -> Dict[str, Any]:
    warnings: List[Dict[str, str]] = []
    backup_path = _path_from_metadata_value(metadata.get("backup_path"))
    backup_relative_path = _relative_path_or_none(root, backup_path) if backup_path else None
    backup_exists = bool(backup_path and backup_path.exists() and backup_path.is_file())
    backup_hash = None
    backup_sha256_matches_metadata = False

    if backup_path is None:
        warnings.append(_warning("backup", "backup_path_missing", "Backup metadata does not include backup_path."))
    elif backup_relative_path is None:
        warnings.append(_warning("backup", "backup_path_outside_drive_root", "Backup .bak path resolves outside drive_root."))
    elif not backup_exists:
        warnings.append(_warning("backup", "backup_bak_missing", "Backup .bak file is missing."))
    else:
        backup_hash, read_warning = _sha256_for_backup_file(backup_path)
        if read_warning is not None:
            warnings.append(read_warning)
        backup_sha256_matches_metadata = bool(
            backup_hash and backup_hash == metadata.get("sha256_before")
        )
        if not backup_sha256_matches_metadata:
            warnings.append(
                _warning(
                    "backup",
                    "backup_sha256_mismatch",
                    "Backup .bak SHA-256 does not match metadata sha256_before.",
                )
            )

    original_path = _path_from_metadata_value(metadata.get("original_path"))
    original_relative_path = _relative_path_or_none(root, original_path) if original_path else None
    original_is_cemu_profile = bool(
        original_relative_path and _is_cemu_controller_profile_path(original_relative_path)
    )
    if original_path is None:
        warnings.append(_warning("original", "original_path_missing", "Backup metadata does not include original_path."))
    elif original_relative_path is None:
        warnings.append(_warning("original", "original_path_outside_drive_root", "Original Cemu target path resolves outside drive_root."))
    elif not original_is_cemu_profile:
        warnings.append(
            _warning(
                "original",
                "original_not_cemu_controller_profile",
                "Original path is not a Cemu controllerProfiles/*.xml target.",
            )
        )

    backup_schema = metadata.get("backup_schema")
    config_kind = metadata.get("config_kind")
    metadata_valid = backup_schema == BACKUP_SOURCE_ID and isinstance(config_kind, str)
    restore_eligible = bool(
        metadata_valid
        and config_kind == CONTROLLER_PROFILE_CONFIG_KIND
        and backup_exists
        and backup_sha256_matches_metadata
        and backup_relative_path is not None
        and original_relative_path is not None
        and original_is_cemu_profile
    )

    if backup_schema != BACKUP_SOURCE_ID:
        warnings.append(
            _warning(
                "metadata",
                "backup_schema_mismatch",
                "Backup metadata schema is not cemu_controller_config_backup_v1.",
            )
        )
    if config_kind != CONTROLLER_PROFILE_CONFIG_KIND:
        warnings.append(
            _warning(
                "metadata",
                "unsupported_restore_config_kind",
                "Only controller_profile_xml backups are restore-eligible in the Cemu lane.",
            )
        )

    return {
        "metadata_path": str(metadata_path),
        "metadata_relative_path": metadata_relative_path,
        "backup_path": str(backup_path) if backup_path else None,
        "backup_relative_path": backup_relative_path,
        "backup_exists": backup_exists,
        "backup_sha256_matches_metadata": backup_sha256_matches_metadata,
        "backup_schema": backup_schema,
        "config_kind": config_kind,
        "original_path": str(original_path) if original_path else None,
        "original_relative_path": metadata.get("original_relative_path") or original_relative_path,
        "sha256_before": metadata.get("sha256_before"),
        "bytes_copied": metadata.get("bytes_copied"),
        "created_at": metadata.get("created_at"),
        "generated_by": metadata.get("generated_by"),
        "restore_eligible": restore_eligible,
        "is_pre_restore_backup": bool(metadata.get("pre_restore_for_metadata_path")),
        "pre_restore_for_metadata_path": metadata.get("pre_restore_for_metadata_path"),
        "environmental_proof_hash": metadata.get("environmental_proof_hash"),
        "environmental_proof_schema_version": metadata.get("environmental_proof_schema_version"),
        "conflict_vectors": metadata.get("conflict_vectors") or [],
        "warnings": warnings,
    }


def _sha256_for_backup_file(backup_path: Path) -> Tuple[Optional[str], Optional[Dict[str, str]]]:
    try:
        backup_bytes = backup_path.read_bytes()
    except OSError as exc:
        return None, _warning(
            "backup",
            "backup_read_error",
            f"Could not read backup .bak bytes: {type(exc).__name__}: {exc}",
        )
    return hashlib.sha256(backup_bytes).hexdigest(), None


def _path_from_metadata_value(value: Any) -> Optional[Path]:
    if not value:
        return None
    return Path(str(value)).resolve()


def _sort_key_for_summary(summary: Mapping[str, Any]) -> Tuple[int, float, str]:
    parsed_created_at = _parse_created_at(summary.get("created_at"))
    if parsed_created_at is not None:
        # Negative timestamp keeps newest parseable backups first.
        return (0, -parsed_created_at.timestamp(), str(summary.get("metadata_path") or ""))
    return (1, 0.0, str(summary.get("metadata_path") or ""))


def _parse_created_at(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _normalized_limit(limit: int) -> int:
    try:
        numeric_limit = int(limit)
    except (TypeError, ValueError):
        numeric_limit = DEFAULT_LIMIT
    if numeric_limit < 0:
        return 0
    return min(numeric_limit, MAX_LIMIT)


def _result(
    *,
    root: Path,
    backup_root: Path,
    backup_root_relative: Optional[str],
    total_found: int,
    returned_backups: List[Mapping[str, Any]],
    warnings: List[Mapping[str, str]],
) -> Dict[str, Any]:
    return {
        "status": "ok",
        "emulator": CEMU_EMULATOR_ID,
        "list_schema_version": BACKUP_LIST_SCHEMA_VERSION,
        "generated_by": BACKUP_LIST_HELPER_ID,
        "backup_root": str(backup_root),
        "backup_root_relative": backup_root_relative,
        "total_found": total_found,
        "returned_count": len(returned_backups),
        "backups": [dict(backup) for backup in returned_backups],
        "warnings": [_normalize_warning(warning) for warning in warnings],
        "safety": _safety_metadata(),
        "provenance": _provenance_metadata(),
    }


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


def _relative_path_or_none(root: Path, path: Path) -> Optional[str]:
    try:
        return path.resolve().relative_to(root).as_posix()
    except ValueError:
        return None


def _normalize_warning(raw_warning: Mapping[str, str]) -> Dict[str, str]:
    return {
        "source": str(raw_warning.get("source") or "backup_list"),
        "code": str(raw_warning.get("code") or "legacy"),
        "reason": str(raw_warning.get("reason") or raw_warning),
    }


def _warning(source: str, code: str, reason: str) -> Dict[str, str]:
    return {
        "source": source,
        "code": code,
        "reason": reason,
    }


def _safety_metadata() -> Dict[str, Any]:
    return {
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


def _provenance_metadata() -> Dict[str, str]:
    return {
        "generated_by": BACKUP_LIST_HELPER_ID,
        "list_scope": "read_only_backup_enumeration",
        "backup_source": BACKUP_SOURCE_ID,
        "restore_source": RESTORE_SOURCE_ID,
        "live_write_authority": "none",
    }
