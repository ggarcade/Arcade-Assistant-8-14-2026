from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple, Union

from .cemu_controller_config_preview import (
    PREVIEW_HELPER_ID,
    preview_cemu_controller_config,
)
from .cemu_environmental_proof import build_cemu_environmental_proof


PathValue = Union[str, Path]

BACKUP_HELPER_ID = "cemu_controller_config_backup_v1"
CEMU_EMULATOR_ID = "cemu"
BACKUP_ROOT_RELATIVE = Path(".aa") / "backups" / "cemu"
ALLOWED_CONFIG_KINDS = {"controller_profile_xml", "cemu_settings"}
MAX_SUFFIX_ATTEMPTS = 3


def backup_cemu_controller_config(
    drive_root: PathValue,
    *,
    additional_candidates: Optional[List[PathValue]] = None,
    running_process_names: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Back up the chosen Cemu controller/config file.

    The flow is intentionally direct: run preview, validate the chosen
    candidate, read bytes from that exact file, write a backup under
    .aa/backups/cemu, then write a metadata sidecar. This helper does not write
    to Cemu config files and does not apply or restore anything.
    """

    root = Path(drive_root).resolve()
    environmental_proof = build_cemu_environmental_proof(
        root,
        additional_candidates=additional_candidates,
        running_process_names=running_process_names,
    )
    process_refusal = _process_state_refusal(environmental_proof)
    if process_refusal is not None:
        status, warning = process_refusal
        return _result(
            status=status,
            root=root,
            preview={},
            environmental_proof=environmental_proof,
            chosen_candidate=None,
            warnings=[warning],
        )

    preview = preview_cemu_controller_config(
        root,
        additional_candidates=additional_candidates,
    )
    chosen_candidate = preview.get("chosen_candidate")

    if chosen_candidate is None:
        return _result(
            status="no_candidate",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=None,
            warnings=[
                _warning("candidate", "no_candidate", "Cemu backup requires a chosen preview candidate.")
            ],
        )

    if preview.get("status") != "preview_ready":
        return _result(
            status="preview_not_ready",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            warnings=[
                _warning(
                    "preview",
                    "preview_not_ready",
                    f"Cemu preview status must be preview_ready; got {preview.get('status')}.",
                )
            ],
        )

    validation_warning = _candidate_validation_warning(chosen_candidate)
    if validation_warning is not None:
        return _result(
            status="ineligible_candidate",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            warnings=[validation_warning],
        )

    target_path = _target_path_from_candidate(root, chosen_candidate)
    target_relative_path = _relative_path_or_none(root, target_path)
    if target_relative_path is None:
        return _result(
            status="outside_drive_root",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            original_path=target_path,
            warnings=[
                _warning(
                    "safety",
                    "outside_drive_root",
                    "Rejected Cemu backup target because it resolves outside drive_root.",
                )
            ],
        )

    try:
        source_bytes = target_path.read_bytes()
    except Exception as exc:
        return _result(
            status="read_error",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            original_path=target_path,
            original_relative_path=target_relative_path,
            warnings=[
                _warning(
                    "file_read",
                    "read_error",
                    f"Could not read chosen Cemu target bytes: {type(exc).__name__}: {exc}",
                )
            ],
        )

    sha256_before = hashlib.sha256(source_bytes).hexdigest()
    created_at, timestamp, date_part = _timestamp_values()
    backup_pair, backup_warning = _first_available_backup_pair(
        root=root,
        config_kind=str(chosen_candidate["config_kind"]),
        original_filename=target_path.name,
        timestamp=timestamp,
        date_part=date_part,
        short_sha256=sha256_before[:12],
    )
    if backup_warning is not None:
        return _result(
            status="backup_conflict",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            original_path=target_path,
            original_relative_path=target_relative_path,
            sha256_before=sha256_before,
            bytes_copied=len(source_bytes),
            warnings=[backup_warning],
        )

    backup_path, metadata_path = backup_pair
    backup_relative_path = _relative_path_or_none(root, backup_path)
    metadata_relative_path = _relative_path_or_none(root, metadata_path)
    if backup_relative_path is None or metadata_relative_path is None:
        return _result(
            status="outside_drive_root",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            original_path=target_path,
            original_relative_path=target_relative_path,
            sha256_before=sha256_before,
            bytes_copied=len(source_bytes),
            warnings=[
                _warning(
                    "safety",
                    "outside_backup_root",
                    "Rejected Cemu backup destination because it resolves outside drive_root.",
                )
            ],
        )

    metadata = _metadata_sidecar(
        config_kind=str(chosen_candidate["config_kind"]),
        target_path=target_path,
        target_relative_path=target_relative_path,
        backup_path=backup_path,
        backup_relative_path=backup_relative_path,
        metadata_path=metadata_path,
        metadata_relative_path=metadata_relative_path,
        sha256_before=sha256_before,
        bytes_copied=len(source_bytes),
        created_at=created_at,
        preview=preview,
        environmental_proof=environmental_proof,
    )

    try:
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        _write_bytes_exclusive(backup_path, source_bytes)
    except FileExistsError:
        return _result(
            status="backup_conflict",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            original_path=target_path,
            original_relative_path=target_relative_path,
            backup_path=backup_path,
            backup_relative_path=backup_relative_path,
            metadata_path=metadata_path,
            metadata_relative_path=metadata_relative_path,
            sha256_before=sha256_before,
            bytes_copied=len(source_bytes),
            warnings=[_warning("backup", "backup_conflict", "Backup file already exists.")],
        )
    except Exception as exc:
        return _result(
            status="backup_write_error",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            original_path=target_path,
            original_relative_path=target_relative_path,
            backup_path=backup_path,
            backup_relative_path=backup_relative_path,
            metadata_path=metadata_path,
            metadata_relative_path=metadata_relative_path,
            sha256_before=sha256_before,
            bytes_copied=len(source_bytes),
            warnings=[
                _warning(
                    "backup",
                    "backup_write_error",
                    f"Could not write Cemu backup bytes: {type(exc).__name__}: {exc}",
                )
            ],
        )

    try:
        _write_text_exclusive(
            metadata_path,
            json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        )
    except Exception as exc:
        cleanup_succeeded = _unlink_if_present(backup_path)
        return _result(
            status="metadata_write_error",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            original_path=target_path,
            original_relative_path=target_relative_path,
            backup_path=backup_path,
            backup_relative_path=backup_relative_path,
            metadata_path=metadata_path,
            metadata_relative_path=metadata_relative_path,
            sha256_before=sha256_before,
            bytes_copied=len(source_bytes),
            backup_written=False,
            metadata_written=False,
            warnings=[
                _warning(
                    "metadata",
                    "metadata_write_error",
                    (
                        "Backup metadata sidecar failed; the incomplete backup pair was "
                        f"{'removed' if cleanup_succeeded else 'not removable'}: "
                        f"{type(exc).__name__}: {exc}"
                    ),
                )
            ],
        )

    return _result(
        status="backed_up",
        root=root,
        preview=preview,
        environmental_proof=environmental_proof,
        chosen_candidate=chosen_candidate,
        original_path=target_path,
        original_relative_path=target_relative_path,
        backup_path=backup_path,
        backup_relative_path=backup_relative_path,
        metadata_path=metadata_path,
        metadata_relative_path=metadata_relative_path,
        sha256_before=sha256_before,
        bytes_copied=len(source_bytes),
        backup_written=True,
        metadata_written=True,
    )


def _process_state_refusal(
    environmental_proof: Mapping[str, Any],
) -> Optional[Tuple[str, Dict[str, str]]]:
    discovery_summary = environmental_proof.get("discovery_summary") or {}
    cemu_process = discovery_summary.get("cemu_process") or {}
    running_state = cemu_process.get("running")

    if running_state is True:
        return (
            "cemu_process_running",
            _warning(
                "cemu_process",
                "cemu_process_running",
                "Cemu.exe is running; backup refused until the PID is fully dead.",
            ),
        )
    if running_state is None:
        return (
            "cemu_process_unknown",
            _warning(
                "cemu_process",
                "cemu_process_unknown",
                "Cemu.exe running state could not be verified; backup refused conservatively.",
            ),
        )
    return None


def _candidate_validation_warning(candidate: Any) -> Optional[Dict[str, str]]:
    if not isinstance(candidate, Mapping):
        return _warning("candidate", "Chosen Cemu candidate must be a mapping.")
    if candidate.get("eligible") is not True:
        return _warning("candidate", "Chosen Cemu candidate must be eligible.")
    if candidate.get("exists") is not True:
        return _warning("candidate", "Chosen Cemu candidate must exist.")
    if candidate.get("is_file") is not True:
        return _warning("candidate", "Chosen Cemu candidate must be a file.")
    if not candidate.get("path"):
        return _warning("candidate", "Chosen Cemu candidate must include a path.")
    if candidate.get("config_kind") not in ALLOWED_CONFIG_KINDS:
        return _warning(
            "candidate",
            "Chosen Cemu candidate config_kind is not allowed for backup.",
        )
    return None


def _target_path_from_candidate(root: Path, candidate: Mapping[str, Any]) -> Path:
    raw_path = Path(str(candidate["path"]))
    if raw_path.is_absolute():
        return raw_path.resolve()
    return (root / raw_path).resolve()


def _first_available_backup_pair(
    *,
    root: Path,
    config_kind: str,
    original_filename: str,
    timestamp: str,
    date_part: str,
    short_sha256: str,
) -> Tuple[Optional[Tuple[Path, Path]], Optional[Dict[str, str]]]:
    backup_root = (root / BACKUP_ROOT_RELATIVE).resolve()
    backup_dir = (backup_root / config_kind / date_part).resolve()
    try:
        backup_dir.relative_to(backup_root)
    except ValueError:
        return None, _warning(
            "safety",
            "Rejected Cemu backup directory because it resolves outside the Cemu backup root.",
        )

    # Keep the descriptive target name in metadata, not in both artifact names.
    # The former name exceeded MAX_PATH on ordinary Windows test/workspace roots.
    base_name = f"{timestamp}-{short_sha256}"
    suffixes = [""] + [f"-{suffix_number:02d}" for suffix_number in range(1, MAX_SUFFIX_ATTEMPTS + 1)]

    for suffix in suffixes:
        backup_path = backup_dir / f"{base_name}{suffix}.bak"
        metadata_path = backup_dir / f"{base_name}{suffix}.metadata.json"
        if not backup_path.exists() and not metadata_path.exists():
            return (backup_path, metadata_path), None

    return None, _warning(
        "backup",
        "All Cemu backup filename attempts already exist; refusing to overwrite.",
    )


def _metadata_sidecar(
    *,
    config_kind: str,
    target_path: Path,
    target_relative_path: str,
    backup_path: Path,
    backup_relative_path: str,
    metadata_path: Path,
    metadata_relative_path: str,
    sha256_before: str,
    bytes_copied: int,
    created_at: str,
    preview: Mapping[str, Any],
    environmental_proof: Mapping[str, Any],
) -> Dict[str, Any]:
    proof_discovery_summary = environmental_proof.get("discovery_summary") or {}
    return {
        "backup_schema": BACKUP_HELPER_ID,
        "emulator": CEMU_EMULATOR_ID,
        "config_kind": config_kind,
        "original_path": str(target_path),
        "original_relative_path": target_relative_path,
        "backup_path": str(backup_path),
        "backup_relative_path": backup_relative_path,
        "metadata_path": str(metadata_path),
        "metadata_relative_path": metadata_relative_path,
        "sha256_before": sha256_before,
        "bytes_copied": bytes_copied,
        "created_at": created_at,
        "generated_by": BACKUP_HELPER_ID,
        "live_write_authority": "none",
        "restore_eligible": True,
        "preview_status": preview.get("status"),
        "preview_provenance": dict(preview.get("provenance") or {}),
        "environmental_proof_hash": environmental_proof.get("proof_hash"),
        "environmental_proof_schema_version": environmental_proof.get("proof_schema_version"),
        "proof_hash_algorithm": environmental_proof.get("proof_hash_algorithm"),
        "environmental_proof_preflight": environmental_proof.get("preflight"),
        "environmental_discovery_summary": proof_discovery_summary,
        "conflict_vectors": proof_discovery_summary.get("conflict_vectors") or [],
        "operator_rules": _operator_rules(),
        "safety": _safety_metadata(),
    }


def _result(
    *,
    status: str,
    root: Path,
    preview: Mapping[str, Any],
    environmental_proof: Mapping[str, Any],
    chosen_candidate: Optional[Mapping[str, Any]],
    original_path: Optional[Path] = None,
    original_relative_path: Optional[str] = None,
    backup_path: Optional[Path] = None,
    backup_relative_path: Optional[str] = None,
    metadata_path: Optional[Path] = None,
    metadata_relative_path: Optional[str] = None,
    sha256_before: Optional[str] = None,
    bytes_copied: int = 0,
    backup_written: bool = False,
    metadata_written: bool = False,
    warnings: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    return {
        "status": status,
        "emulator": CEMU_EMULATOR_ID,
        "chosen_candidate": dict(chosen_candidate) if chosen_candidate else None,
        "preview": dict(preview),
        "environmental_proof": _environmental_proof_result_block(environmental_proof),
        "original_path": str(original_path) if original_path else None,
        "original_relative_path": original_relative_path,
        "backup_path": str(backup_path) if backup_path else None,
        "backup_relative_path": backup_relative_path,
        "metadata_path": str(metadata_path) if metadata_path else None,
        "metadata_relative_path": metadata_relative_path,
        "sha256_before": sha256_before,
        "bytes_copied": bytes_copied,
        "backup_written": backup_written,
        "metadata_written": metadata_written,
        "warnings": [_normalize_warning(warning, "backup") for warning in warnings or []],
        "operator_rules": _operator_rules(),
        "safety": _safety_metadata(),
        "provenance": _provenance_metadata(),
        "backup_root_relative": _relative_path_text(root, root / BACKUP_ROOT_RELATIVE),
    }


def _environmental_proof_result_block(environmental_proof: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "proof_schema_version": environmental_proof.get("proof_schema_version"),
        "proof_hash_algorithm": environmental_proof.get("proof_hash_algorithm"),
        "proof_hash": environmental_proof.get("proof_hash"),
        "discovery_summary": environmental_proof.get("discovery_summary"),
        "preflight": environmental_proof.get("preflight"),
        "operator_rules": environmental_proof.get("operator_rules"),
    }


def _timestamp_values() -> Tuple[str, str, str]:
    value = _utc_now()
    created_at = value.isoformat().replace("+00:00", "Z")
    timestamp = value.strftime("%Y%m%dT%H%M%S%fZ")
    date_part = value.strftime("%Y%m%d")
    return created_at, timestamp, date_part


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _safe_filename(filename: str) -> str:
    cleaned = []
    for character in filename:
        if character.isalnum() or character in {".", "-", "_"}:
            cleaned.append(character)
        else:
            cleaned.append("-")
    safe = "".join(cleaned).strip(".-_")
    return safe or "cemu-config.xml"


def _write_bytes_exclusive(path: Path, value: bytes) -> None:
    with path.open("xb") as backup_file:
        backup_file.write(value)


def _write_text_exclusive(path: Path, value: str) -> None:
    with path.open("x", encoding="utf-8") as metadata_file:
        metadata_file.write(value)


def _unlink_if_present(path: Path) -> bool:
    try:
        if path.exists():
            path.unlink()
        return not path.exists()
    except OSError:
        return False


def _relative_path_or_none(root: Path, path: Path) -> Optional[str]:
    try:
        return _relative_path_text(root, path)
    except ValueError:
        return None


def _relative_path_text(root: Path, path: Path) -> str:
    return str(path.resolve().relative_to(root)).replace("\\", "/")


def _normalize_warning(raw_warning: Any, fallback_source: str) -> Dict[str, str]:
    if isinstance(raw_warning, Mapping):
        return {
            "source": str(raw_warning.get("source") or fallback_source),
            "code": str(raw_warning.get("code") or "legacy"),
            "reason": str(raw_warning.get("reason") or raw_warning),
        }

    return _warning(fallback_source, "legacy", str(raw_warning))


def _warning(source: str, code: str, reason: Optional[str] = None) -> Dict[str, str]:
    if reason is None:
        return {
            "source": source,
            "code": "legacy",
            "reason": code,
        }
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
        "creates_directories": True,
        "creates_backups": True,
        "mutates_xml": False,
        "writes_live_config": False,
        "applies_config": False,
        "restores_config": False,
        "live_write_authority": "none",
    }


def _provenance_metadata() -> Dict[str, str]:
    return {
        "generated_by": BACKUP_HELPER_ID,
        "preview_source": PREVIEW_HELPER_ID,
        "backup_scope": "backup_only",
        "live_write_authority": "none",
    }
