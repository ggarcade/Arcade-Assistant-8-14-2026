from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple, Union

from .dolphin_controller_config_backup import (
    append_dolphin_gcpadnew_apply_log,
    create_dolphin_gcpadnew_backup,
)
from .dolphin_controller_config_parser import parse_dolphin_controller_config_text
from .dolphin_controller_config_preview import preview_dolphin_controller_config_changes


PathValue = Union[str, Path]

APPLY_HELPER_ID = "dolphin_controller_config_apply_v1"
GCPADNEW_SUFFIX = "user/config/gcpadnew.ini"
ACCEPTED_PREVIEW_STATUSES = {"proposed", "no_changes"}


def apply_dolphin_controller_config_changes(
    drive_root: PathValue,
    desired_bindings_by_section: Mapping[str, Mapping[str, Any]],
    *,
    additional_candidate_paths: Optional[Iterable[PathValue]] = None,
    correlation_id: Optional[str] = None,
    operator_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Apply Slice D proposed Dolphin GCPadNew.ini text to one live file.

    Slice E3A is service-only. It creates a backup before writing, writes only
    the Slice A chosen eligible GCPadNew.ini, validates the write, and appends
    an audit log. It does not add routes or broaden domain write authority.
    """

    root = Path(drive_root).resolve()
    safe_correlation_id = _safe_correlation_id(correlation_id)
    safe_operator_id = str(operator_id).strip() if operator_id not in (None, "") else None

    preview = preview_dolphin_controller_config_changes(
        root,
        desired_bindings_by_section,
        additional_candidate_paths=additional_candidate_paths,
    )

    preview_status = str(preview.get("status") or "")
    if (
        preview_status not in ACCEPTED_PREVIEW_STATUSES
        or preview.get("available") is not True
    ):
        return _apply_envelope(
            status="rejected",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            preview=preview,
            warnings=[
                {
                    "reason": (
                        "Dolphin apply rejected because Slice D preview did "
                        f"not return an applicable status: {preview_status or 'unknown'}."
                    )
                }
            ],
        )

    boundary_error, target_path, target_relative_path = _resolve_allowed_apply_target(
        root,
        preview,
    )
    if boundary_error:
        return _apply_envelope(
            status="rejected",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            preview=preview,
            target_path=target_path,
            target_relative_path=target_relative_path,
            warnings=[{"reason": boundary_error}],
        )

    if preview_status == "no_changes":
        return _apply_envelope(
            status="no_changes",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            preview=preview,
            target_path=target_path,
            target_relative_path=target_relative_path,
            validation=_not_run_validation(),
        )

    proposed_text = str(preview.get("proposal", {}).get("proposed_text") or "")
    intended_post_hash = _sha256_text(proposed_text)

    backup = create_dolphin_gcpadnew_backup(
        root,
        preview["chosen_candidate"],
        correlation_id=safe_correlation_id,
    )
    if backup.get("status") != "backed_up":
        return _apply_envelope(
            status="backup_failed",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            preview=preview,
            target_path=target_path,
            target_relative_path=target_relative_path,
            backup=backup,
            intended_post_write_hash=intended_post_hash,
            warnings=[{"reason": "Dolphin apply rejected because backup creation failed."}],
        )

    try:
        _write_proposed_text(target_path, proposed_text)
    except OSError as exc:
        return _apply_envelope(
            status="write_failed",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            preview=preview,
            target_path=target_path,
            target_relative_path=target_relative_path,
            backup=backup,
            intended_post_write_hash=intended_post_hash,
            warnings=[{"reason": f"Could not write Dolphin GCPadNew.ini: {exc}"}],
        )

    validation = _validate_written_config(
        root=root,
        target_path=target_path,
        target_relative_path=target_relative_path,
        proposed_text=proposed_text,
        changes=list(preview.get("proposal", {}).get("changes") or []),
        backup=backup,
        intended_post_hash=intended_post_hash,
    )

    if validation["status"] != "passed":
        log_result = _append_apply_log(
            root=root,
            status="validation_failed",
            preview=preview,
            backup=backup,
            validation=validation,
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            target_relative_path=target_relative_path,
            intended_post_hash=intended_post_hash,
            success=False,
        )
        warnings = [{"reason": "Dolphin apply validation failed after live write."}]
        if log_result.get("status") != "logged":
            warnings.extend(log_result.get("warnings") or [])
        return _apply_envelope(
            status="validation_failed",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            preview=preview,
            target_path=target_path,
            target_relative_path=target_relative_path,
            backup=backup,
            intended_post_write_hash=intended_post_hash,
            post_write_hash=validation.get("post_write_hash"),
            write_completed=True,
            validation=validation,
            warnings=warnings,
        )

    log_result = _append_apply_log(
        root=root,
        status="applied",
        preview=preview,
        backup=backup,
        validation=validation,
        correlation_id=safe_correlation_id,
        operator_id=safe_operator_id,
        target_relative_path=target_relative_path,
        intended_post_hash=intended_post_hash,
        success=True,
    )

    if log_result.get("status") != "logged":
        return _apply_envelope(
            status="log_failed",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            preview=preview,
            target_path=target_path,
            target_relative_path=target_relative_path,
            backup=backup,
            intended_post_write_hash=intended_post_hash,
            post_write_hash=validation.get("post_write_hash"),
            write_completed=True,
            validation=validation,
            warnings=list(log_result.get("warnings") or []),
        )

    return _apply_envelope(
        status="applied",
        correlation_id=safe_correlation_id,
        operator_id=safe_operator_id,
        preview=preview,
        target_path=target_path,
        target_relative_path=target_relative_path,
        backup=backup,
        intended_post_write_hash=intended_post_hash,
        post_write_hash=validation.get("post_write_hash"),
        write_completed=True,
        validation=validation,
    )


def _resolve_allowed_apply_target(
    root: Path,
    preview: Mapping[str, Any],
) -> Tuple[Optional[str], Optional[Path], Optional[str]]:
    chosen_candidate = preview.get("chosen_candidate")
    if not isinstance(chosen_candidate, Mapping):
        return "Dolphin apply requires a Slice A chosen candidate.", None, None
    if chosen_candidate.get("exists") is not True:
        return "Dolphin apply requires an existing chosen GCPadNew.ini candidate.", None, None
    if chosen_candidate.get("eligible_for_future_apply") is not True:
        return "Dolphin apply requires a chosen candidate eligible for future apply.", None, None
    if not chosen_candidate.get("absolute_path"):
        return "Dolphin apply chosen candidate is missing absolute_path.", None, None

    target_path = Path(str(chosen_candidate["absolute_path"])).resolve()
    try:
        target_path.relative_to(root)
    except ValueError:
        return "Dolphin apply rejected because the target resolves outside drive_root.", target_path, None

    target_relative_path = _relative_path_text(root, target_path)
    if not target_relative_path.casefold().endswith(GCPADNEW_SUFFIX):
        return (
            "Dolphin apply rejected because only User/Config/GCPadNew.ini may be written.",
            target_path,
            target_relative_path,
        )

    return None, target_path, target_relative_path


def _write_proposed_text(target_path: Path, proposed_text: str) -> None:
    target_path.write_text(proposed_text, encoding="utf-8", newline="\n")


def _validate_written_config(
    *,
    root: Path,
    target_path: Path,
    target_relative_path: str,
    proposed_text: str,
    changes: List[Mapping[str, Any]],
    backup: Mapping[str, Any],
    intended_post_hash: str,
) -> Dict[str, Any]:
    failures: List[str] = []
    parser_status: Optional[str] = None
    written_text = ""
    post_write_hash: Optional[str] = None

    try:
        resolved_target = target_path.resolve()
        resolved_target.relative_to(root)
    except ValueError:
        failures.append("target_path_outside_drive_root_after_write")
        resolved_target = target_path

    resolved_relative = None
    try:
        resolved_relative = _relative_path_text(root, resolved_target)
    except ValueError:
        pass
    if resolved_relative != target_relative_path:
        failures.append("target_path_changed_after_write")
    if not (resolved_relative or "").casefold().endswith(GCPADNEW_SUFFIX):
        failures.append("target_suffix_not_gcpadnew_after_write")

    target_exists = target_path.exists()
    if not target_exists:
        failures.append("target_missing_after_write")
    else:
        try:
            written_text = _read_target_text(target_path)
            post_write_hash = _sha256_text(written_text)
        except (OSError, UnicodeError) as exc:
            failures.append(f"target_unreadable_after_write: {exc}")

    post_hash_matches_intended = post_write_hash == intended_post_hash
    if not post_hash_matches_intended:
        failures.append("post_write_hash_does_not_match_intended_text")

    parsed_config: Optional[Mapping[str, Any]] = None
    if written_text:
        try:
            parsed_config = parse_dolphin_controller_config_text(written_text)
            parser_status = str(parsed_config.get("status"))
            if parser_status != "parsed":
                failures.append(f"parser_status_not_parsed: {parser_status}")
        except Exception as exc:
            failures.append(f"parser_failed_after_write: {exc}")

    expected_changed_keys_present = _expected_changed_keys_present(
        parsed_config,
        changes,
        failures,
    )

    backup_hash_matches_pre_write = _backup_hash_matches_pre_write(backup)
    if not backup_hash_matches_pre_write:
        failures.append("backup_hash_does_not_match_pre_write_hash")

    return {
        "status": "passed" if not failures else "failed",
        "target_exists": target_exists,
        "post_hash_matches_intended": post_hash_matches_intended,
        "parser_status": parser_status,
        "expected_changed_keys_present": expected_changed_keys_present,
        "backup_hash_matches_pre_write": backup_hash_matches_pre_write,
        "failures": failures,
        "post_write_hash": post_write_hash,
    }


def _expected_changed_keys_present(
    parsed_config: Optional[Mapping[str, Any]],
    changes: List[Mapping[str, Any]],
    failures: List[str],
) -> bool:
    if not changes:
        return True
    if not isinstance(parsed_config, Mapping):
        failures.append("parsed_config_missing_for_changed_key_validation")
        return False

    sections = parsed_config.get("sections")
    if not isinstance(sections, Mapping):
        failures.append("parsed_sections_missing_for_changed_key_validation")
        return False

    all_present = True
    for change in changes:
        section_name = str(change.get("section") or "")
        key = str(change.get("key") or "")
        expected_value = "" if change.get("new_value") is None else str(change.get("new_value"))
        section = sections.get(section_name)
        if not isinstance(section, Mapping):
            failures.append(f"missing_changed_section: {section_name}")
            all_present = False
            continue
        actual_value = _binding_value(section, key)
        if actual_value != expected_value:
            failures.append(f"changed_key_mismatch: {section_name} {key}")
            all_present = False

    return all_present


def _binding_value(section: Mapping[str, Any], key: str) -> Optional[str]:
    bindings = section.get("bindings")
    if isinstance(bindings, Mapping) and key in bindings:
        return str(bindings[key])
    unknown_keys = section.get("unknown_keys")
    if isinstance(unknown_keys, Mapping) and key in unknown_keys:
        return str(unknown_keys[key])
    return None


def _backup_hash_matches_pre_write(backup: Mapping[str, Any]) -> bool:
    backup_path = backup.get("backup_path")
    pre_write_hash = backup.get("pre_write_hash")
    if not backup_path or not pre_write_hash:
        return False
    path = Path(str(backup_path))
    if not path.exists():
        return False
    try:
        return _sha256_bytes(path.read_bytes()) == str(pre_write_hash)
    except OSError:
        return False


def _append_apply_log(
    *,
    root: Path,
    status: str,
    preview: Mapping[str, Any],
    backup: Mapping[str, Any],
    validation: Mapping[str, Any],
    correlation_id: str,
    operator_id: Optional[str],
    target_relative_path: str,
    intended_post_hash: str,
    success: bool,
) -> Dict[str, Any]:
    entry = {
        "timestamp": _log_timestamp(),
        "correlation_id": correlation_id,
        "scope": "console_wizard",
        "action": "dolphin_gcpadnew_apply",
        "panel": "console_wizard",
        "persona": "wizard",
        "emulator": "dolphin",
        "config_type": "gcpadnew_ini",
        "target_path": target_relative_path,
        "backup_path": backup.get("backup_relative_path"),
        "pre_hash": backup.get("pre_write_hash"),
        "post_hash": validation.get("post_write_hash") or intended_post_hash,
        "diff_summary": _diff_summary(preview),
        "validation_status": validation.get("status"),
        "success": success,
        "result": status,
    }
    if operator_id is not None:
        entry["operator_id"] = operator_id
    return append_dolphin_gcpadnew_apply_log(root, entry)


def _apply_envelope(
    *,
    status: str,
    correlation_id: str,
    operator_id: Optional[str],
    preview: Optional[Mapping[str, Any]] = None,
    target_path: Optional[Path] = None,
    target_relative_path: Optional[str] = None,
    backup: Optional[Mapping[str, Any]] = None,
    intended_post_write_hash: Optional[str] = None,
    post_write_hash: Optional[str] = None,
    write_completed: bool = False,
    validation: Optional[Mapping[str, Any]] = None,
    warnings: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    backup_payload = backup if isinstance(backup, Mapping) else {}
    preview_payload = preview if isinstance(preview, Mapping) else {}
    merged_warnings = list(preview_payload.get("warnings") or [])
    merged_warnings.extend(backup_payload.get("warnings") or [])
    merged_warnings.extend(warnings or [])

    backup_path = backup_payload.get("backup_path")
    backup_metadata_path = backup_payload.get("metadata_path")
    target_path_text = str(target_path) if target_path else None

    return {
        "status": status,
        "emulator": "dolphin",
        "config_type": "gcpadnew_ini",
        "chosen_path": preview_payload.get("chosen_path"),
        "chosen_relative_path": target_relative_path,
        "backup_path": backup_path,
        "backup_metadata_path": backup_metadata_path,
        "pre_write_hash": backup_payload.get("pre_write_hash"),
        "intended_post_write_hash": intended_post_write_hash,
        "post_write_hash": post_write_hash,
        "write_completed": write_completed,
        "validation": dict(validation or _not_run_validation()),
        "diff_summary": _diff_summary(preview_payload),
        "warnings": merged_warnings,
        "safety": _safety_metadata(
            writes_live_config=write_completed,
            creates_backup=bool(backup_path),
        ),
        "provenance": {
            "generated_by": APPLY_HELPER_ID,
            "preview_helper": "dolphin_controller_config_preview_v1",
            "backup_helper": "dolphin_controller_config_backup_v1",
            "correlation_id": correlation_id,
            "operator_id": operator_id,
        },
        "rollback": _rollback_reference(
            backup_path=backup_path,
            backup_metadata_path=backup_metadata_path,
            target_path=target_path_text,
        ),
    }


def _diff_summary(preview: Mapping[str, Any]) -> Dict[str, Any]:
    proposal = preview.get("proposal")
    if isinstance(proposal, Mapping):
        change_summary = proposal.get("change_summary")
        if isinstance(change_summary, Mapping):
            return dict(change_summary)
    return {
        "changed_sections": [],
        "changed_keys": [],
        "changed_key_count": 0,
    }


def _rollback_reference(
    *,
    backup_path: Any,
    backup_metadata_path: Any,
    target_path: Optional[str],
) -> Dict[str, Any]:
    available = bool(backup_path and backup_metadata_path and target_path)
    return {
        "available": available,
        "backup_path": backup_path if backup_path else None,
        "backup_metadata_path": backup_metadata_path if backup_metadata_path else None,
        "target_path": target_path,
        "instruction": (
            "Restore backup_path to target_path after revalidating both paths."
            if available
            else None
        ),
    }


def _not_run_validation() -> Dict[str, Any]:
    return {
        "status": "not_run",
        "target_exists": False,
        "post_hash_matches_intended": False,
        "parser_status": None,
        "expected_changed_keys_present": False,
        "backup_hash_matches_pre_write": False,
        "failures": [],
    }


def _safety_metadata(
    *,
    writes_live_config: bool,
    creates_backup: bool,
) -> Dict[str, Any]:
    return {
        "live_write_authority": "dolphin_gcpadnew_only",
        "writes_live_config": writes_live_config,
        "writes_only_slice_a_chosen_gcpadnew": True,
        "creates_backup": creates_backup,
        "uses_operator_route_gate": False,
        "safe_for_apply": False,
        "expands_live_write_domain_ids": False,
        "calls_emulator_adapters": False,
        "calls_generate_configs": False,
        "reads_chuck_controls_json": False,
        "references_controls_json": False,
    }


def _safe_correlation_id(correlation_id: Optional[str]) -> str:
    raw = str(correlation_id).strip() if correlation_id else uuid.uuid4().hex
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", raw).strip("-._")
    return safe or uuid.uuid4().hex


def _log_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _read_target_text(target_path: Path) -> str:
    return target_path.read_text(encoding="utf-8")


def _relative_path_text(root: Path, path: Path) -> str:
    return str(path.relative_to(root)).replace("\\", "/")
