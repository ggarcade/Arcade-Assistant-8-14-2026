from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple, Union


PathValue = Union[str, Path]

BACKUP_HELPER_ID = "dolphin_controller_config_backup_v1"
LOG_HELPER_ID = "dolphin_controller_config_apply_log_v1"
GCPADNEW_SUFFIX = "user/config/gcpadnew.ini"
BACKUP_ROOT_PARTS = (".aa", "backups", "dolphin", "gcpadnew")
LOG_RELATIVE_PATH = Path(".aa") / "logs" / "changes.jsonl"
MAX_COLLISION_SUFFIX = 3


def build_dolphin_gcpadnew_backup_paths(
    drive_root: PathValue,
    chosen_candidate: Mapping[str, Any],
    correlation_id: Optional[str] = None,
    timestamp_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Plan Dolphin GCPadNew.ini backup and metadata paths.

    This helper does not create directories, read files, copy files, or write
    metadata. It only repeats the Slice D target boundary checks and returns
    deterministic paths for the backup helper to use.
    """

    root = Path(drive_root).resolve()
    boundary_error, target_path, target_relative_path = _resolve_allowed_target(
        root,
        chosen_candidate,
    )
    safe_correlation_id = _safe_correlation_id(correlation_id)
    timestamp = _utc_timestamp(timestamp_utc)

    if boundary_error:
        return _path_plan_envelope(
            status="rejected",
            root=root,
            target_path=target_path,
            target_relative_path=target_relative_path,
            backup_path=None,
            metadata_path=None,
            timestamp=timestamp,
            correlation_id=safe_correlation_id,
            warnings=[{"reason": boundary_error}],
        )

    backup_path, metadata_path = _first_available_backup_pair(
        root,
        timestamp,
        safe_correlation_id,
    )

    return _path_plan_envelope(
        status="planned",
        root=root,
        target_path=target_path,
        target_relative_path=target_relative_path,
        backup_path=backup_path,
        metadata_path=metadata_path,
        timestamp=timestamp,
        correlation_id=safe_correlation_id,
        warnings=[],
    )


def create_dolphin_gcpadnew_backup(
    drive_root: PathValue,
    chosen_candidate: Mapping[str, Any],
    correlation_id: Optional[str] = None,
    timestamp_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Create a Dolphin GCPadNew.ini backup and metadata sidecar.

    Slice E2 creates only backup artifacts. It never writes the live Dolphin
    config file and never applies proposed config text.
    """

    path_plan = build_dolphin_gcpadnew_backup_paths(
        drive_root,
        chosen_candidate,
        correlation_id=correlation_id,
        timestamp_utc=timestamp_utc,
    )
    if path_plan["status"] == "rejected":
        return _backup_result_from_plan("rejected", path_plan)

    root = Path(drive_root).resolve()
    target_path = Path(str(path_plan["target_path"]))
    backup_path = Path(str(path_plan["backup_path"]))
    metadata_path = Path(str(path_plan["metadata_path"]))

    try:
        source_bytes = target_path.read_bytes()
    except (OSError, UnicodeError) as exc:
        return _backup_result_from_plan(
            "unreadable",
            path_plan,
            warnings=[{"reason": f"Could not read Dolphin GCPadNew.ini for backup: {exc}"}],
        )

    try:
        backup_metadata = _backup_metadata(
            root=root,
            target_path=target_path,
            backup_path=backup_path,
            metadata_path=metadata_path,
            timestamp=str(path_plan["timestamp"]),
            correlation_id=str(path_plan["correlation_id"]),
            source_bytes=source_bytes,
        )
    except UnicodeError as exc:
        return _backup_result_from_plan(
            "unreadable",
            path_plan,
            warnings=[{"reason": f"Dolphin GCPadNew.ini is not valid utf-8: {exc}"}],
        )

    try:
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        _write_bytes_exclusive(backup_path, source_bytes)
        _write_text_exclusive(
            metadata_path,
            json.dumps(backup_metadata, indent=2, sort_keys=True) + "\n",
        )
    except OSError as exc:
        return _backup_result_from_plan(
            "backup_failed",
            path_plan,
            warnings=[{"reason": f"Could not create Dolphin backup artifacts: {exc}"}],
        )

    return {
        **_backup_result_from_plan("backed_up", path_plan),
        "pre_write_hash": backup_metadata["pre_write_hash"],
        "byte_count": backup_metadata["byte_count"],
        "line_count": backup_metadata["line_count"],
    }


def append_dolphin_gcpadnew_apply_log(
    drive_root: PathValue,
    log_entry: Mapping[str, Any],
) -> Dict[str, Any]:
    """Append a Dolphin GCPadNew.ini JSONL audit record.

    Logging failures are returned to the caller. They are not swallowed.
    """

    root = Path(drive_root).resolve()
    log_path = (root / LOG_RELATIVE_PATH).resolve()
    warnings = []

    try:
        log_path.relative_to(root)
    except ValueError:
        return _log_envelope(
            status="log_failed",
            root=root,
            log_path=log_path,
            warnings=[{"reason": "Dolphin apply log path resolved outside drive_root."}],
        )

    entry = dict(log_entry)
    if not entry.get("timestamp"):
        entry["timestamp"] = _log_timestamp()

    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(entry, sort_keys=True) + "\n")
    except OSError as exc:
        warnings.append({"reason": f"Could not append Dolphin apply log entry: {exc}"})
        return _log_envelope(
            status="log_failed",
            root=root,
            log_path=log_path,
            warnings=warnings,
        )

    return _log_envelope(
        status="logged",
        root=root,
        log_path=log_path,
        warnings=warnings,
    )


def _resolve_allowed_target(
    root: Path,
    chosen_candidate: Mapping[str, Any],
) -> Tuple[Optional[str], Optional[Path], Optional[str]]:
    if not isinstance(chosen_candidate, Mapping):
        return "Chosen Dolphin candidate must be a mapping.", None, None
    if chosen_candidate.get("exists") is not True:
        return "Chosen Dolphin candidate must exist before backup.", None, None
    if chosen_candidate.get("eligible_for_future_apply") is not True:
        return "Chosen Dolphin candidate is not eligible for future apply.", None, None
    if not chosen_candidate.get("absolute_path"):
        return "Chosen Dolphin candidate is missing an absolute_path.", None, None

    target_path = Path(str(chosen_candidate["absolute_path"])).resolve()

    try:
        target_path.relative_to(root)
    except ValueError:
        return "Rejected Dolphin backup target because it resolves outside drive_root.", target_path, None

    target_relative_path = _relative_path_text(root, target_path)
    if not target_relative_path.casefold().endswith(GCPADNEW_SUFFIX):
        return (
            "Rejected Dolphin backup target because Slice E2 may only back up "
            "a User/Config/GCPadNew.ini file chosen by Slice A.",
            target_path,
            target_relative_path,
        )

    return None, target_path, target_relative_path


def _first_available_backup_pair(
    root: Path,
    timestamp: str,
    correlation_id: str,
) -> Tuple[Path, Path]:
    date_part = timestamp[:8]
    backup_dir = root.joinpath(*BACKUP_ROOT_PARTS, date_part)
    backup_name = f"{timestamp}_{correlation_id}_GCPadNew.ini.bak"
    backup_path = backup_dir / backup_name
    metadata_path = backup_path.with_suffix(backup_path.suffix + ".metadata.json")
    if not backup_path.exists() and not metadata_path.exists():
        return backup_path, metadata_path

    stem = backup_name.removesuffix(".bak")
    for suffix_number in range(1, MAX_COLLISION_SUFFIX + 1):
        suffixed_backup = backup_dir / f"{stem}-{suffix_number:02d}.bak"
        suffixed_metadata = suffixed_backup.with_suffix(
            suffixed_backup.suffix + ".metadata.json"
        )
        if not suffixed_backup.exists() and not suffixed_metadata.exists():
            return suffixed_backup, suffixed_metadata

    return backup_path, metadata_path


def _backup_metadata(
    *,
    root: Path,
    target_path: Path,
    backup_path: Path,
    metadata_path: Path,
    timestamp: str,
    correlation_id: str,
    source_bytes: bytes,
) -> Dict[str, Any]:
    return {
        "timestamp": timestamp,
        "correlation_id": correlation_id,
        "generated_by": BACKUP_HELPER_ID,
        "emulator": "dolphin",
        "config_type": "gcpadnew_ini",
        "target_path": str(target_path),
        "target_relative_path": _relative_path_text(root, target_path),
        "backup_path": str(backup_path),
        "backup_relative_path": _relative_path_text(root, backup_path),
        "metadata_path": str(metadata_path),
        "metadata_relative_path": _relative_path_text(root, metadata_path),
        "pre_write_hash": _sha256_bytes(source_bytes),
        "byte_count": len(source_bytes),
        "line_count": len(source_bytes.decode("utf-8").splitlines()),
        "read_encoding": "utf-8",
        "safety": _safety_metadata(),
    }


def _path_plan_envelope(
    *,
    status: str,
    root: Path,
    target_path: Optional[Path],
    target_relative_path: Optional[str],
    backup_path: Optional[Path],
    metadata_path: Optional[Path],
    timestamp: str,
    correlation_id: str,
    warnings: list[Dict[str, Any]],
) -> Dict[str, Any]:
    return {
        "status": status,
        "target_path": str(target_path) if target_path else None,
        "target_relative_path": target_relative_path,
        "backup_path": str(backup_path) if backup_path else None,
        "backup_relative_path": _relative_path_text(root, backup_path) if backup_path else None,
        "metadata_path": str(metadata_path) if metadata_path else None,
        "metadata_relative_path": _relative_path_text(root, metadata_path) if metadata_path else None,
        "timestamp": timestamp,
        "correlation_id": correlation_id,
        "warnings": warnings,
        "safety": _safety_metadata(),
        "provenance": _provenance_metadata(BACKUP_HELPER_ID),
    }


def _backup_result_from_plan(
    status: str,
    path_plan: Mapping[str, Any],
    *,
    warnings: Optional[list[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    merged_warnings = list(path_plan.get("warnings") or [])
    merged_warnings.extend(warnings or [])
    return {
        "status": status,
        "target_path": path_plan.get("target_path"),
        "target_relative_path": path_plan.get("target_relative_path"),
        "backup_path": path_plan.get("backup_path"),
        "backup_relative_path": path_plan.get("backup_relative_path"),
        "metadata_path": path_plan.get("metadata_path"),
        "metadata_relative_path": path_plan.get("metadata_relative_path"),
        "pre_write_hash": None,
        "byte_count": 0,
        "line_count": 0,
        "warnings": merged_warnings,
        "safety": _safety_metadata(),
        "provenance": _provenance_metadata(BACKUP_HELPER_ID),
        "correlation_id": path_plan.get("correlation_id"),
    }


def _log_envelope(
    *,
    status: str,
    root: Path,
    log_path: Path,
    warnings: list[Dict[str, Any]],
) -> Dict[str, Any]:
    return {
        "status": status,
        "log_path": str(log_path),
        "log_relative_path": _relative_path_text(root, log_path),
        "warnings": warnings,
        "safety": _log_safety_metadata(),
        "provenance": _provenance_metadata(LOG_HELPER_ID),
    }


def _safe_correlation_id(correlation_id: Optional[str]) -> str:
    raw = str(correlation_id).strip() if correlation_id else uuid.uuid4().hex
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", raw).strip("-._")
    return safe or uuid.uuid4().hex


def _utc_timestamp(timestamp_utc: Optional[datetime]) -> str:
    if timestamp_utc is None:
        value = datetime.now(timezone.utc)
    elif timestamp_utc.tzinfo is None:
        value = timestamp_utc.replace(tzinfo=timezone.utc)
    else:
        value = timestamp_utc.astimezone(timezone.utc)
    return value.strftime("%Y%m%dT%H%M%S%fZ")


def _log_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _write_bytes_exclusive(path: Path, value: bytes) -> None:
    with path.open("xb") as backup_file:
        backup_file.write(value)


def _write_text_exclusive(path: Path, value: str) -> None:
    with path.open("x", encoding="utf-8") as metadata_file:
        metadata_file.write(value)


def _safety_metadata() -> Dict[str, Any]:
    return {
        "read_only": False,
        "backup_only": True,
        "reads_live_config": True,
        "writes_live_config": False,
        "applies_live_config": False,
        "validates_live_written_config": False,
        "creates_backup": True,
        "creates_metadata_sidecar": True,
        "backup_root": "/".join(BACKUP_ROOT_PARTS),
        "allowed_target_boundary": "slice_a_chosen_eligible_dolphin_gcpadnew_ini_only",
        "live_write_authority": "none",
        "safe_for_apply": False,
        "calls_emulator_adapters": False,
        "calls_generate_configs": False,
        "reads_chuck_controls_json": False,
        "references_controls_json": False,
        "expands_live_write_domain_ids": False,
    }


def _log_safety_metadata() -> Dict[str, Any]:
    return {
        "read_only": False,
        "log_only": True,
        "writes_live_config": False,
        "applies_live_config": False,
        "log_path": str(LOG_RELATIVE_PATH).replace("\\", "/"),
        "live_write_authority": "none",
        "safe_for_apply": False,
        "calls_emulator_adapters": False,
        "calls_generate_configs": False,
        "reads_chuck_controls_json": False,
        "references_controls_json": False,
        "expands_live_write_domain_ids": False,
    }


def _provenance_metadata(generated_by: str) -> Dict[str, Any]:
    return {
        "generated_by": generated_by,
        "source": "slice_a_chosen_dolphin_gcpadnew_ini",
        "access_mode": "backup_and_audit_log_only",
        "notes": [
            "Slice E2 creates Dolphin GCPadNew.ini backup artifacts only.",
            "Slice E2 does not write proposed Dolphin config text to the live target.",
            "Slice E2 does not add routes, frontend, adapters, or generation calls.",
        ],
    }


def _relative_path_text(root: Path, path: Path) -> str:
    return str(path.relative_to(root)).replace("\\", "/")
