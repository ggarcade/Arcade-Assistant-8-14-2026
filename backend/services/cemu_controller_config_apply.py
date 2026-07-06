from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple, Union

from backend.services.cemu_controller_config_apply_plan import (
    BACKUP_SCHEMA,
    PLAN_HELPER_ID,
    plan_cemu_controller_profile_apply,
)
from backend.services.cemu_controller_config_parser import PARSER_ID
from backend.services.cemu_environmental_proof import (
    PROOF_HELPER_ID,
    build_cemu_environmental_proof,
)


PathValue = Union[str, Path]

APPLY_HELPER_ID = "cemu_controller_config_apply_v1"
APPLY_SCHEMA_VERSION = "cemu_apply.v1"
APPLY_AUDIT_LOG_RELATIVE = Path(".aa") / "audit" / "cemu" / "apply_log.jsonl"
REQUIRED_CONFIRMATION_PHRASE = "APPLY CEMU CONTROLLER PROFILE"
CEMU_EMULATOR_ID = "cemu"
CONTROLLER_PROFILE_CONFIG_KIND = "controller_profile_xml"


def apply_cemu_controller_profile(
    drive_root: PathValue,
    *,
    backup_metadata_path: PathValue,
    proposed_xml_text: str,
    operator_consent: bool = False,
    operator_confirmation_phrase: str = "",
    running_process_names: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Apply one Cemu controllerProfiles/*.xml file after strict rechecks."""

    root = Path(drive_root).resolve()
    backup_path = _resolve_path(root, backup_metadata_path)
    backup_relative_path = _relative_path_or_none(root, backup_path)
    confirmation_phrase_provided = bool(operator_confirmation_phrase)

    if operator_consent is not True:
        return _result(
            status="operator_consent_missing",
            root=root,
            backup_metadata_path=backup_path,
            backup_metadata_relative_path=backup_relative_path,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            warnings=[
                _warning(
                    "operator",
                    "operator_consent_missing",
                    "Operator consent is required before Cemu controller profile Apply.",
                )
            ],
        )

    if operator_confirmation_phrase != REQUIRED_CONFIRMATION_PHRASE:
        return _result(
            status="operator_confirmation_phrase_mismatch",
            root=root,
            backup_metadata_path=backup_path,
            backup_metadata_relative_path=backup_relative_path,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            warnings=[
                _warning(
                    "operator",
                    "operator_confirmation_phrase_mismatch",
                    "Operator confirmation phrase did not match exactly.",
                )
            ],
        )

    plan = plan_cemu_controller_profile_apply(
        root,
        backup_metadata_path=backup_path,
        proposed_xml_text=proposed_xml_text,
        running_process_names=running_process_names,
        operator_consent=True,
    )
    backup_metadata = plan.get("backup_metadata")

    if plan.get("ready_to_apply") is not True:
        return _result(
            status="plan_not_ready",
            root=root,
            backup_metadata_path=backup_path,
            backup_metadata_relative_path=backup_relative_path,
            backup_metadata=backup_metadata,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            environmental_proof_before=plan.get("environmental_proof"),
            plan=plan,
            warnings=_warnings_from_plan_blockers(plan),
        )

    target_path, target_relative_path, target_warning = _target_from_plan(root, plan)
    if target_warning is not None:
        return _result(
            status=target_warning["code"],
            root=root,
            backup_metadata_path=backup_path,
            backup_metadata_relative_path=backup_relative_path,
            backup_metadata=backup_metadata,
            target_path=target_path,
            target_relative_path=target_relative_path,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            environmental_proof_before=plan.get("environmental_proof"),
            plan=plan,
            warnings=[target_warning],
        )

    target_bytes, target_read_warning = _read_target_bytes(target_path)
    if target_read_warning is not None:
        return _result(
            status="target_recheck_failed",
            root=root,
            backup_metadata_path=backup_path,
            backup_metadata_relative_path=backup_relative_path,
            backup_metadata=backup_metadata,
            target_path=target_path,
            target_relative_path=target_relative_path,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            environmental_proof_before=plan.get("environmental_proof"),
            plan=plan,
            warnings=[target_read_warning],
        )

    sha256_before = str((backup_metadata or {}).get("sha256_before") or "")
    sha256_recheck = hashlib.sha256(target_bytes).hexdigest()
    if sha256_recheck != sha256_before:
        return _result(
            status="target_drifted_between_plan_and_apply",
            root=root,
            backup_metadata_path=backup_path,
            backup_metadata_relative_path=backup_relative_path,
            backup_metadata=backup_metadata,
            target_path=target_path,
            target_relative_path=target_relative_path,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            sha256_before=sha256_before,
            environmental_proof_before=plan.get("environmental_proof"),
            plan=plan,
            warnings=[
                _warning(
                    "target",
                    "target_drifted_between_plan_and_apply",
                    "Live Cemu target hash changed after planning; Apply refused.",
                )
            ],
        )

    environmental_proof_before_write = build_cemu_environmental_proof(
        root,
        running_process_names=running_process_names,
    )
    proof_refusal = _environmental_proof_refusal(backup_metadata, environmental_proof_before_write)
    if proof_refusal is not None:
        return _result(
            status=proof_refusal["code"],
            root=root,
            backup_metadata_path=backup_path,
            backup_metadata_relative_path=backup_relative_path,
            backup_metadata=backup_metadata,
            target_path=target_path,
            target_relative_path=target_relative_path,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            sha256_before=sha256_before,
            environmental_proof_before=plan.get("environmental_proof"),
            environmental_proof_after=_environmental_proof_result_block(environmental_proof_before_write),
            plan=plan,
            warnings=[proof_refusal],
        )

    proposed_bytes = proposed_xml_text.encode("utf-8")
    proposed_sha256 = hashlib.sha256(proposed_bytes).hexdigest()
    temp_path = _temp_path_for_target(target_path, _utc_timestamp_for_filename())
    temp_relative_path = _relative_path_or_none(root, temp_path)
    temp_warning = _validate_temp_path(root, target_path, temp_path)
    if temp_warning is not None:
        return _result(
            status=temp_warning["code"],
            root=root,
            backup_metadata_path=backup_path,
            backup_metadata_relative_path=backup_relative_path,
            backup_metadata=backup_metadata,
            target_path=target_path,
            target_relative_path=target_relative_path,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            proposed_sha256=proposed_sha256,
            proposed_bytes_count=len(proposed_bytes),
            sha256_before=sha256_before,
            temp_path=temp_path,
            temp_path_relative=temp_relative_path,
            environmental_proof_before=plan.get("environmental_proof"),
            environmental_proof_after=_environmental_proof_result_block(environmental_proof_before_write),
            plan=plan,
            warnings=[temp_warning],
        )

    temp_written = False
    try:
        _write_temp_file(temp_path, proposed_bytes)
        temp_written = True
    except Exception as exc:
        cleanup_attempted, cleanup_succeeded = _cleanup_temp_file(temp_path)
        return _result(
            status="temp_write_failed",
            root=root,
            backup_metadata_path=backup_path,
            backup_metadata_relative_path=backup_relative_path,
            backup_metadata=backup_metadata,
            target_path=target_path,
            target_relative_path=target_relative_path,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            proposed_sha256=proposed_sha256,
            proposed_bytes_count=len(proposed_bytes),
            sha256_before=sha256_before,
            temp_path=temp_path,
            temp_path_relative=temp_relative_path,
            temp_written=temp_written,
            temp_cleanup_attempted=cleanup_attempted,
            temp_cleanup_succeeded=cleanup_succeeded,
            environmental_proof_before=plan.get("environmental_proof"),
            environmental_proof_after=_environmental_proof_result_block(environmental_proof_before_write),
            plan=plan,
            warnings=[
                _warning(
                    "temp_write",
                    "temp_write_failed",
                    f"Failed to write Cemu temp profile: {type(exc).__name__}: {exc}",
                )
            ],
        )

    try:
        os.replace(temp_path, target_path)
    except Exception as exc:
        cleanup_attempted, cleanup_succeeded = _cleanup_temp_file(temp_path)
        return _result(
            status="temp_written_replace_failed",
            root=root,
            backup_metadata_path=backup_path,
            backup_metadata_relative_path=backup_relative_path,
            backup_metadata=backup_metadata,
            target_path=target_path,
            target_relative_path=target_relative_path,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            proposed_sha256=proposed_sha256,
            proposed_bytes_count=len(proposed_bytes),
            sha256_before=sha256_before,
            temp_path=temp_path,
            temp_path_relative=temp_relative_path,
            temp_written=True,
            temp_cleanup_attempted=cleanup_attempted,
            temp_cleanup_succeeded=cleanup_succeeded,
            environmental_proof_before=plan.get("environmental_proof"),
            environmental_proof_after=_environmental_proof_result_block(environmental_proof_before_write),
            plan=plan,
            warnings=[
                _warning(
                    "replace",
                    "temp_written_replace_failed",
                    f"Temp profile was written but atomic replace failed: {type(exc).__name__}: {exc}",
                )
            ],
        )

    sha256_after = _sha256_for_existing_file(target_path)
    apply_completed_at = _utc_now().isoformat().replace("+00:00", "Z")
    environmental_proof_after = build_cemu_environmental_proof(
        root,
        running_process_names=running_process_names,
    )

    if sha256_after != proposed_sha256:
        status = "post_apply_hash_mismatch"
        audit_written, audit_warning = _try_append_audit_log(
            root=root,
            status=status,
            target_relative_path=target_relative_path,
            backup_metadata_relative_path=backup_relative_path,
            sha256_before=sha256_before,
            sha256_after=sha256_after,
            proposed_sha256=proposed_sha256,
            environmental_proof_before=environmental_proof_before_write,
            environmental_proof_after=environmental_proof_after,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
        )
        warnings = [_warning("post_apply", "post_apply_hash_mismatch", "Live target hash after replace did not match proposed hash.")]
        if audit_warning is not None:
            warnings.append(audit_warning)
        return _result(
            status=status,
            root=root,
            backup_metadata_path=backup_path,
            backup_metadata_relative_path=backup_relative_path,
            backup_metadata=backup_metadata,
            target_path=target_path,
            target_relative_path=target_relative_path,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            apply_succeeded=True,
            apply_completed_at=apply_completed_at,
            proposed_sha256=proposed_sha256,
            proposed_bytes_count=len(proposed_bytes),
            sha256_before=sha256_before,
            sha256_after=sha256_after,
            bytes_written=len(proposed_bytes),
            temp_path=temp_path,
            temp_path_relative=temp_relative_path,
            temp_written=True,
            replace_succeeded=True,
            environmental_proof_before=plan.get("environmental_proof"),
            environmental_proof_after=_environmental_proof_result_block(environmental_proof_after),
            audit_log_written=audit_written,
            plan=plan,
            warnings=warnings,
        )

    audit_written, audit_warning = _try_append_audit_log(
        root=root,
        status="applied",
        target_relative_path=target_relative_path,
        backup_metadata_relative_path=backup_relative_path,
        sha256_before=sha256_before,
        sha256_after=sha256_after,
        proposed_sha256=proposed_sha256,
        environmental_proof_before=environmental_proof_before_write,
        environmental_proof_after=environmental_proof_after,
        operator_consent=operator_consent,
        confirmation_phrase_provided=confirmation_phrase_provided,
    )
    if audit_warning is not None:
        return _result(
            status="applied_but_audit_log_failed",
            root=root,
            backup_metadata_path=backup_path,
            backup_metadata_relative_path=backup_relative_path,
            backup_metadata=backup_metadata,
            target_path=target_path,
            target_relative_path=target_relative_path,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            apply_succeeded=True,
            apply_completed_at=apply_completed_at,
            proposed_sha256=proposed_sha256,
            proposed_bytes_count=len(proposed_bytes),
            sha256_before=sha256_before,
            sha256_after=sha256_after,
            bytes_written=len(proposed_bytes),
            temp_path=temp_path,
            temp_path_relative=temp_relative_path,
            temp_written=True,
            replace_succeeded=True,
            environmental_proof_before=plan.get("environmental_proof"),
            environmental_proof_after=_environmental_proof_result_block(environmental_proof_after),
            audit_log_written=False,
            plan=plan,
            warnings=[audit_warning],
        )

    return _result(
        status="applied",
        root=root,
        backup_metadata_path=backup_path,
        backup_metadata_relative_path=backup_relative_path,
        backup_metadata=backup_metadata,
        target_path=target_path,
        target_relative_path=target_relative_path,
        operator_consent=operator_consent,
        confirmation_phrase_provided=confirmation_phrase_provided,
        apply_succeeded=True,
        apply_completed_at=apply_completed_at,
        proposed_sha256=proposed_sha256,
        proposed_bytes_count=len(proposed_bytes),
        sha256_before=sha256_before,
        sha256_after=sha256_after,
        bytes_written=len(proposed_bytes),
        temp_path=temp_path,
        temp_path_relative=temp_relative_path,
        temp_written=True,
        replace_succeeded=True,
        environmental_proof_before=plan.get("environmental_proof"),
        environmental_proof_after=_environmental_proof_result_block(environmental_proof_after),
        audit_log_written=audit_written,
        plan=plan,
    )


def _target_from_plan(
    root: Path,
    plan: Mapping[str, Any],
) -> Tuple[Optional[Path], Optional[str], Optional[Dict[str, str]]]:
    raw_target_path = plan.get("target_path")
    if not raw_target_path:
        return None, None, _warning("target", "target_path_missing", "Apply plan does not include target_path.")

    target_path = Path(str(raw_target_path)).resolve()
    target_relative_path = _relative_path_or_none(root, target_path)
    if target_relative_path is None:
        return target_path, None, _warning("target", "target_outside_drive_root", "Target path resolves outside drive_root.")
    if not _is_cemu_controller_profile_path(target_relative_path):
        return target_path, target_relative_path, _warning(
            "target",
            "target_not_cemu_controller_profile",
            "Target path is not a Cemu controllerProfiles/*.xml file.",
        )

    return target_path, target_relative_path, None


def _read_target_bytes(target_path: Optional[Path]) -> Tuple[bytes, Optional[Dict[str, str]]]:
    if target_path is None:
        return b"", _warning("target", "target_path_missing", "Cannot read target because no target path is available.")
    try:
        return target_path.read_bytes(), None
    except Exception as exc:
        return b"", _warning("target", "target_read_failed", f"Could not re-read Cemu target: {type(exc).__name__}: {exc}")


def _environmental_proof_refusal(
    backup_metadata: Optional[Mapping[str, Any]],
    environmental_proof: Mapping[str, Any],
) -> Optional[Dict[str, str]]:
    metadata_proof_hash = (backup_metadata or {}).get("environmental_proof_hash")
    current_proof_hash = environmental_proof.get("proof_hash")
    if metadata_proof_hash != current_proof_hash:
        return _warning(
            "environmental_proof",
            "environmental_proof_drifted_between_plan_and_apply",
            "Environmental proof hash changed after planning; Apply refused.",
        )

    discovery_summary = environmental_proof.get("discovery_summary") or {}
    cemu_process = discovery_summary.get("cemu_process") or {}
    if cemu_process.get("running") is not False:
        return _warning(
            "cemu_process",
            "cemu_process_no_longer_dead",
            "Cemu.exe process state is no longer verified dead; Apply refused.",
        )
    return None


def _validate_temp_path(root: Path, target_path: Path, temp_path: Path) -> Optional[Dict[str, str]]:
    if temp_path.exists():
        return _warning("temp_path", "temp_path_already_exists", "Cemu Apply temp path already exists.")
    if temp_path.parent.resolve() != target_path.parent.resolve():
        return _warning("temp_path", "temp_path_wrong_parent", "Cemu Apply temp path is not a sibling of the target.")
    if _relative_path_or_none(root, temp_path) is None:
        return _warning("temp_path", "temp_path_outside_drive_root", "Cemu Apply temp path resolves outside drive_root.")
    return None


def _write_temp_file(temp_path: Path, proposed_bytes: bytes) -> None:
    with temp_path.open("xb") as temp_file:
        temp_file.write(proposed_bytes)
        temp_file.flush()
        os.fsync(temp_file.fileno())


def _cleanup_temp_file(temp_path: Path) -> Tuple[bool, bool]:
    if not temp_path.exists():
        return False, False
    try:
        temp_path.unlink()
        return True, True
    except Exception:
        return True, False


def _try_append_audit_log(
    *,
    root: Path,
    status: str,
    target_relative_path: Optional[str],
    backup_metadata_relative_path: Optional[str],
    sha256_before: Optional[str],
    sha256_after: Optional[str],
    proposed_sha256: Optional[str],
    environmental_proof_before: Mapping[str, Any],
    environmental_proof_after: Mapping[str, Any],
    operator_consent: bool,
    confirmation_phrase_provided: bool,
) -> Tuple[bool, Optional[Dict[str, str]]]:
    try:
        _append_audit_log_line(
            root,
            _audit_log_line(
                status=status,
                target_relative_path=target_relative_path,
                backup_metadata_relative_path=backup_metadata_relative_path,
                sha256_before=sha256_before,
                sha256_after=sha256_after,
                proposed_sha256=proposed_sha256,
                environmental_proof_before=environmental_proof_before,
                environmental_proof_after=environmental_proof_after,
                operator_consent=operator_consent,
                confirmation_phrase_provided=confirmation_phrase_provided,
            ),
        )
        return True, None
    except Exception as exc:
        return False, _warning("audit_log", "audit_log_write_failed", f"Cemu Apply completed but audit log append failed: {type(exc).__name__}: {exc}")


def _append_audit_log_line(root: Path, line: Mapping[str, Any]) -> None:
    audit_log_path = (root / APPLY_AUDIT_LOG_RELATIVE).resolve()
    audit_log_path.parent.mkdir(parents=True, exist_ok=True)
    with audit_log_path.open("a", encoding="utf-8") as audit_file:
        audit_file.write(json.dumps(dict(line), sort_keys=True) + "\n")


def _audit_log_line(
    *,
    status: str,
    target_relative_path: Optional[str],
    backup_metadata_relative_path: Optional[str],
    sha256_before: Optional[str],
    sha256_after: Optional[str],
    proposed_sha256: Optional[str],
    environmental_proof_before: Mapping[str, Any],
    environmental_proof_after: Mapping[str, Any],
    operator_consent: bool,
    confirmation_phrase_provided: bool,
) -> Dict[str, Any]:
    return {
        "utc_iso": _utc_now().isoformat().replace("+00:00", "Z"),
        "target_relative_path": target_relative_path,
        "backup_metadata_relative_path": backup_metadata_relative_path,
        "sha256_before": sha256_before,
        "sha256_after": sha256_after,
        "proposed_sha256": proposed_sha256,
        "environmental_proof_hash_before": environmental_proof_before.get("proof_hash"),
        "environmental_proof_hash_after": environmental_proof_after.get("proof_hash"),
        "operator_consent": operator_consent,
        "confirmation_phrase_provided": confirmation_phrase_provided,
        "status": status,
        "apply_schema_version": APPLY_SCHEMA_VERSION,
        "generated_by": APPLY_HELPER_ID,
    }


def _result(
    *,
    status: str,
    root: Path,
    backup_metadata_path: Path,
    backup_metadata_relative_path: Optional[str],
    backup_metadata: Optional[Mapping[str, Any]] = None,
    apply_succeeded: bool = False,
    apply_completed_at: Optional[str] = None,
    target_path: Optional[Path] = None,
    target_relative_path: Optional[str] = None,
    proposed_sha256: Optional[str] = None,
    proposed_bytes_count: int = 0,
    sha256_before: Optional[str] = None,
    sha256_after: Optional[str] = None,
    bytes_written: int = 0,
    temp_path: Optional[Path] = None,
    temp_path_relative: Optional[str] = None,
    temp_written: bool = False,
    replace_succeeded: bool = False,
    temp_cleanup_attempted: bool = False,
    temp_cleanup_succeeded: bool = False,
    environmental_proof_before: Optional[Mapping[str, Any]] = None,
    environmental_proof_after: Optional[Mapping[str, Any]] = None,
    operator_consent: bool = False,
    confirmation_phrase_provided: bool = False,
    audit_log_written: bool = False,
    plan: Optional[Mapping[str, Any]] = None,
    warnings: Optional[List[Mapping[str, str]]] = None,
) -> Dict[str, Any]:
    audit_log_path = (root / APPLY_AUDIT_LOG_RELATIVE).resolve()
    return {
        "status": status,
        "emulator": CEMU_EMULATOR_ID,
        "apply_schema_version": APPLY_SCHEMA_VERSION,
        "generated_by": APPLY_HELPER_ID,
        "apply_succeeded": apply_succeeded,
        "apply_completed_at": apply_completed_at,
        "target_path": str(target_path) if target_path else None,
        "target_relative_path": target_relative_path,
        "backup_metadata_path": str(backup_metadata_path),
        "backup_metadata_relative_path": backup_metadata_relative_path,
        "backup_metadata": dict(backup_metadata) if backup_metadata else None,
        "proposed_sha256": proposed_sha256,
        "proposed_bytes_count": proposed_bytes_count,
        "sha256_before": sha256_before,
        "sha256_after": sha256_after,
        "bytes_written": bytes_written,
        "temp_path": str(temp_path) if temp_path else None,
        "temp_path_relative": temp_path_relative,
        "temp_written": temp_written,
        "replace_succeeded": replace_succeeded,
        "temp_cleanup_attempted": temp_cleanup_attempted,
        "temp_cleanup_succeeded": temp_cleanup_succeeded,
        "environmental_proof_before": _environmental_proof_result_block(environmental_proof_before),
        "environmental_proof_after": _environmental_proof_result_block(environmental_proof_after),
        "operator_consent": operator_consent,
        "confirmation_phrase_provided": confirmation_phrase_provided,
        "audit_log_path": str(audit_log_path),
        "audit_log_relative_path": _relative_path_or_none(root, audit_log_path),
        "audit_log_written": audit_log_written,
        "plan": dict(plan) if plan else None,
        "warnings": [_normalize_warning(warning) for warning in warnings or []],
        "operator_rules": _operator_rules(),
        "safety": _safety_metadata(),
        "provenance": _provenance_metadata(),
    }


def _warnings_from_plan_blockers(plan: Mapping[str, Any]) -> List[Dict[str, str]]:
    warnings: List[Dict[str, str]] = []
    for blocker in plan.get("blockers") or []:
        warnings.append(
            _warning(
                "apply_plan",
                str(blocker.get("id") or "plan_blocker"),
                str(blocker.get("reason") or blocker),
            )
        )
    return warnings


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


def _temp_path_for_target(target_path: Path, timestamp: str) -> Path:
    return target_path.parent / f"{target_path.name}.tmp.{timestamp}"


def _utc_timestamp_for_filename() -> str:
    return _utc_now().strftime("%Y%m%dT%H%M%S%fZ")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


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


def _normalize_warning(raw_warning: Mapping[str, str]) -> Dict[str, str]:
    return {
        "source": str(raw_warning.get("source") or "apply"),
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
        "applies_config": True,
        "restores_config": False,
        "creates_directories": True,
        "creates_backups": False,
        "appends_audit_log": True,
        "mutates_xml": False,
        "deletes_files": True,
        "service_only": True,
        "route_exposed": False,
        "live_write_authority": "cemu_service_only",
    }


def _provenance_metadata() -> Dict[str, str]:
    return {
        "generated_by": APPLY_HELPER_ID,
        "apply_scope": "cemu_controller_profile_apply",
        "plan_source": PLAN_HELPER_ID,
        "backup_source": BACKUP_SCHEMA,
        "parser_source": PARSER_ID,
        "environmental_proof_source": PROOF_HELPER_ID,
        "encoding_policy": "utf8_verbatim_no_bom_no_normalization",
        "live_write_authority": "cemu_service_only",
    }
