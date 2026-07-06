from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple, Union

from backend.services.cemu_controller_config_parser import (
    PARSER_ID,
    parse_cemu_controller_profile_xml_text,
)
from backend.services.cemu_environmental_proof import (
    PROOF_HELPER_ID,
    RELEVANT_TEXT_CONFIG_HASH_SIZE_CAP_BYTES,
    build_cemu_environmental_proof,
)


PathValue = Union[str, Path]

CEMU_EMULATOR_ID = "cemu"
PLAN_SCHEMA_VERSION = "cemu_apply_plan.v1"
PLAN_HELPER_ID = "cemu_controller_config_apply_plan_v1"
BACKUP_SCHEMA = "cemu_controller_config_backup_v1"
CONTROLLER_PROFILE_CONFIG_KIND = "controller_profile_xml"
SUPPORTED_CEMU_PROFILE_ROOT_TAGS = frozenset({"controllerProfile", "emulated_controller"})


def plan_cemu_controller_profile_apply(
    drive_root: PathValue,
    *,
    backup_metadata_path: PathValue,
    proposed_xml_text: str,
    running_process_names: Optional[Iterable[str]] = None,
    operator_consent: bool = False,
) -> Dict[str, Any]:
    """Return a read-only decision plan for a future Cemu profile Apply.

    This helper reads backup metadata, re-checks the live target, parses the
    proposed profile XML text, and reports whether a later write-capable slice
    may proceed. It never writes live config, metadata, backup, temp, route, UI,
    or audit-log files.
    """

    root = Path(drive_root).resolve()
    proposed_bytes = proposed_xml_text.encode("utf-8")
    proposed_sha256 = hashlib.sha256(proposed_bytes).hexdigest()
    proposed_parse = parse_cemu_controller_profile_xml_text(proposed_xml_text)
    environmental_proof = build_cemu_environmental_proof(
        root,
        running_process_names=running_process_names,
    )

    metadata, metadata_warning = _read_backup_metadata(root, backup_metadata_path)
    target_path, target_relative_path, target_warning = _target_from_metadata(root, metadata)
    target_sha256, target_hash_warning = _target_sha256(target_path)

    preconditions = _build_preconditions(
        operator_consent=operator_consent,
        environmental_proof=environmental_proof,
        metadata=metadata,
        metadata_warning=metadata_warning,
        target_path=target_path,
        target_relative_path=target_relative_path,
        target_sha256=target_sha256,
        target_warning=target_warning,
        target_hash_warning=target_hash_warning,
        proposed_parse=proposed_parse,
        proposed_bytes_count=len(proposed_bytes),
    )
    blockers = _blockers_from_preconditions(preconditions)
    warnings = _plan_warnings(metadata_warning, target_warning, target_hash_warning)
    ready_to_apply = not blockers

    return {
        "status": "ready" if ready_to_apply else "not_ready",
        "emulator": CEMU_EMULATOR_ID,
        "plan_schema_version": PLAN_SCHEMA_VERSION,
        "generated_by": PLAN_HELPER_ID,
        "ready_to_apply": ready_to_apply,
        "preconditions": preconditions,
        "blockers": blockers,
        "backup_metadata": metadata,
        "proposed_sha256": proposed_sha256,
        "proposed_bytes_count": len(proposed_bytes),
        "target_path": str(target_path) if target_path else None,
        "target_relative_path": target_relative_path,
        "environmental_proof": _environmental_proof_plan_block(environmental_proof),
        "proposed_parse": proposed_parse,
        "operator_rules": _operator_rules(),
        "warnings": warnings,
        "safety": _safety_metadata(),
        "provenance": _provenance_metadata(),
    }


def _read_backup_metadata(
    root: Path,
    backup_metadata_path: PathValue,
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, str]]]:
    metadata_path = Path(backup_metadata_path)
    resolved_path = metadata_path.resolve() if metadata_path.is_absolute() else (root / metadata_path).resolve()

    if _relative_path_or_none(root, resolved_path) is None:
        return None, _warning(
            "backup_metadata",
            "metadata_outside_drive_root",
            "Backup metadata path resolves outside drive_root.",
        )
    if not resolved_path.exists():
        return None, _warning(
            "backup_metadata",
            "metadata_missing",
            "Backup metadata path does not exist.",
        )
    if not resolved_path.is_file():
        return None, _warning(
            "backup_metadata",
            "metadata_not_file",
            "Backup metadata path exists but is not a file.",
        )

    try:
        metadata_text = resolved_path.read_text(encoding="utf-8")
    except OSError as exc:
        return None, _warning(
            "backup_metadata",
            "metadata_read_error",
            f"Could not read backup metadata: {type(exc).__name__}: {exc}",
        )

    try:
        parsed = json.loads(metadata_text)
    except json.JSONDecodeError as exc:
        return None, _warning(
            "backup_metadata",
            "metadata_json_error",
            f"Backup metadata JSON could not be parsed: {exc}.",
        )

    if not isinstance(parsed, dict):
        return None, _warning(
            "backup_metadata",
            "metadata_not_object",
            "Backup metadata JSON must be an object.",
        )

    if parsed.get("backup_schema") != BACKUP_SCHEMA:
        return parsed, _warning(
            "backup_metadata",
            "backup_schema_mismatch",
            "Backup metadata schema is not cemu_controller_config_backup_v1.",
        )

    if parsed.get("config_kind") != CONTROLLER_PROFILE_CONFIG_KIND:
        return parsed, _warning(
            "backup_metadata",
            "settings_apply_out_of_scope",
            "Only controller_profile_xml Apply planning is supported in this slice.",
        )

    return parsed, None


def _target_from_metadata(
    root: Path,
    metadata: Optional[Mapping[str, Any]],
) -> Tuple[Optional[Path], Optional[str], Optional[Dict[str, str]]]:
    if metadata is None:
        return None, None, _warning(
            "target",
            "missing_metadata",
            "Cannot resolve target path because backup metadata is unavailable.",
        )

    raw_target_path = metadata.get("original_path")
    if not raw_target_path:
        return None, None, _warning(
            "target",
            "missing_original_path",
            "Backup metadata does not include original_path.",
        )

    target_path = Path(str(raw_target_path)).resolve()
    target_relative_path = _relative_path_or_none(root, target_path)
    if target_relative_path is None:
        return target_path, None, _warning(
            "target",
            "target_outside_drive_root",
            "Original Cemu target path resolves outside drive_root.",
        )

    if not _is_cemu_controller_profile_path(target_relative_path):
        return target_path, target_relative_path, _warning(
            "target",
            "target_not_cemu_controller_profile",
            "Original target is not a Cemu controllerProfiles/*.xml file.",
        )

    return target_path, target_relative_path, None


def _target_sha256(target_path: Optional[Path]) -> Tuple[Optional[str], Optional[Dict[str, str]]]:
    if target_path is None:
        return None, _warning(
            "target",
            "target_missing_path",
            "Cannot hash target because no target path is available.",
        )
    if not target_path.exists():
        return None, _warning(
            "target",
            "target_missing",
            "Original Cemu target path does not exist.",
        )
    if not target_path.is_file():
        return None, _warning(
            "target",
            "target_not_file",
            "Original Cemu target path is not a file.",
        )

    try:
        target_bytes = target_path.read_bytes()
    except OSError as exc:
        return None, _warning(
            "target",
            "target_read_error",
            f"Could not read original Cemu target bytes: {type(exc).__name__}: {exc}",
        )

    return hashlib.sha256(target_bytes).hexdigest(), None


def _build_preconditions(
    *,
    operator_consent: bool,
    environmental_proof: Mapping[str, Any],
    metadata: Optional[Mapping[str, Any]],
    metadata_warning: Optional[Mapping[str, str]],
    target_path: Optional[Path],
    target_relative_path: Optional[str],
    target_sha256: Optional[str],
    target_warning: Optional[Mapping[str, str]],
    target_hash_warning: Optional[Mapping[str, str]],
    proposed_parse: Mapping[str, Any],
    proposed_bytes_count: int,
) -> List[Dict[str, Any]]:
    running_state = _cemu_running_state(environmental_proof)
    metadata_proof_hash = metadata.get("environmental_proof_hash") if metadata else None
    current_proof_hash = environmental_proof.get("proof_hash")
    metadata_target_hash = metadata.get("sha256_before") if metadata else None

    return [
        _precondition(
            "operator_consent",
            operator_consent is True,
            "Operator consent is required before any future write-capable Apply.",
        ),
        _precondition(
            "cemu_process_dead",
            running_state is False,
            _cemu_process_reason(running_state),
        ),
        _precondition(
            "env_proof_unchanged",
            bool(metadata_proof_hash and current_proof_hash and metadata_proof_hash == current_proof_hash),
            "Current environmental proof hash must match the backup metadata proof hash.",
        ),
        _precondition(
            "target_unchanged",
            bool(metadata_target_hash and target_sha256 and metadata_target_hash == target_sha256),
            "Live Cemu target hash must match sha256_before from backup metadata.",
        ),
        _precondition(
            "target_under_drive_root_and_cemu_install",
            target_path is not None
            and target_relative_path is not None
            and target_warning is None
            and target_hash_warning is None,
            "Target must resolve under drive_root as Cemu controllerProfiles/*.xml.",
        ),
        _precondition(
            "proposed_text_parses_clean",
            proposed_parse.get("parse_success") is True,
            "Proposed XML text must parse as Cemu controller profile XML.",
        ),
        _precondition(
            "proposed_text_root_is_supported_cemu_profile",
            proposed_parse.get("root_tag") in SUPPORTED_CEMU_PROFILE_ROOT_TAGS,
            "Proposed XML root tag must be controllerProfile or emulated_controller.",
        ),
        _precondition(
            "proposed_text_within_size_cap",
            proposed_bytes_count <= RELEVANT_TEXT_CONFIG_HASH_SIZE_CAP_BYTES,
            (
                "Proposed XML UTF-8 byte count must not exceed "
                f"{RELEVANT_TEXT_CONFIG_HASH_SIZE_CAP_BYTES}."
            ),
        ),
        _precondition(
            "backup_metadata_valid",
            metadata is not None and metadata_warning is None,
            "Backup metadata must exist, parse as JSON, use the Cemu backup schema, and describe controller_profile_xml.",
        ),
    ]


def _cemu_running_state(environmental_proof: Mapping[str, Any]) -> Any:
    discovery_summary = environmental_proof.get("discovery_summary") or {}
    cemu_process = discovery_summary.get("cemu_process") or {}
    return cemu_process.get("running")


def _cemu_process_reason(running_state: Any) -> str:
    if running_state is False:
        return "Cemu.exe is not running."
    if running_state is True:
        return "Cemu.exe is running; future Apply must wait until the PID is fully dead."
    return "Cemu.exe running state could not be verified."


def _precondition(precondition_id: str, satisfied: bool, reason: str) -> Dict[str, Any]:
    return {
        "id": precondition_id,
        "satisfied": satisfied,
        "reason": reason,
    }


def _blockers_from_preconditions(preconditions: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    return [
        {
            "id": str(precondition["id"]),
            "reason": str(precondition["reason"]),
        }
        for precondition in preconditions
        if precondition["satisfied"] is not True
    ]


def _plan_warnings(
    metadata_warning: Optional[Mapping[str, str]],
    target_warning: Optional[Mapping[str, str]],
    target_hash_warning: Optional[Mapping[str, str]],
) -> List[Dict[str, str]]:
    warnings: List[Dict[str, str]] = []
    for warning in (metadata_warning, target_warning, target_hash_warning):
        if warning is not None:
            warnings.append(_normalize_warning(warning))
    return warnings


def _environmental_proof_plan_block(environmental_proof: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "proof_schema_version": environmental_proof.get("proof_schema_version"),
        "proof_hash_algorithm": environmental_proof.get("proof_hash_algorithm"),
        "proof_hash": environmental_proof.get("proof_hash"),
        "discovery_summary": environmental_proof.get("discovery_summary"),
        "preflight": environmental_proof.get("preflight"),
        "operator_rules": environmental_proof.get("operator_rules"),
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
    if len(parts) >= 5 and parts[0] == "launchbox" and parts[1] == "emulators" and _is_cemu_folder(parts[2]):
        return True
    return False


def _is_cemu_folder(folder_name: str) -> bool:
    return folder_name == "cemu" or folder_name.startswith("cemu_") or folder_name.startswith("cemu-")


def _relative_path_or_none(root: Path, path: Path) -> Optional[str]:
    try:
        return path.resolve().relative_to(root).as_posix()
    except ValueError:
        return None


def _normalize_warning(raw_warning: Mapping[str, str]) -> Dict[str, str]:
    return {
        "source": str(raw_warning.get("source") or "apply_plan"),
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
        "read_only": True,
        "reads_files": True,
        "writes_files": False,
        "creates_directories": False,
        "deletes_files": False,
        "creates_backups": False,
        "mutates_xml": False,
        "writes_live_config": False,
        "applies_config": False,
        "restores_config": False,
        "live_write_authority": "none",
    }


def _provenance_metadata() -> Dict[str, str]:
    return {
        "generated_by": PLAN_HELPER_ID,
        "plan_scope": "read_only_apply_planning",
        "backup_source": BACKUP_SCHEMA,
        "parser_source": PARSER_ID,
        "environmental_proof_source": PROOF_HELPER_ID,
        "live_write_authority": "none",
    }
