from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple, Union
import xml.etree.ElementTree as ET

from backend.services.canonical_to_cemu_profile_preview import (
    CEMU_EMULATED_CONTROLLER_ID_TO_CONTROL,
    CEMU_NATIVE_PROFILE_PAIR_SCHEMA,
)
from backend.services.cemu_controller_config import (
    CEMU_NATIVE_PAIR_SCHEMA,
    resolve_cemu_native_controller_profile_pair,
)
from backend.services.cemu_controller_config_backup import (
    NATIVE_PAIR_BACKUP_HELPER_ID,
    NATIVE_PAIR_BACKUP_ROOT_RELATIVE,
    NATIVE_PAIR_BACKUP_SCHEMA,
    NATIVE_PAIR_PROFILE_CONTRACT,
    _native_pair_reparse_path_warning,
    backup_cemu_native_controller_profile_pair,
)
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
NATIVE_PAIR_APPLY_HELPER_ID = "cemu_native_controller_profile_pair_apply_v1"
NATIVE_PAIR_APPLY_SCHEMA_VERSION = "cemu_native_controller_profile_pair_apply.v1"
NATIVE_PAIR_MANIFEST_MAX_BYTES = 128 * 1024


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

    settings_cleanup = _prepare_settings_cleanup(root, target_path)
    if settings_cleanup.get("status") == "failed":
        return _result(
            status="settings_cleanup_backup_failed",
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
            settings_cleanup=settings_cleanup,
            plan=plan,
            warnings=list(settings_cleanup.get("warnings") or []),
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
        rollback_succeeded, rollback_warning = _rollback_target_bytes(target_path, target_bytes)
        warnings = [_warning("post_apply", "post_apply_hash_mismatch", "Live target hash after replace did not match proposed hash; the original bytes were restored.")]
        if rollback_warning is not None:
            warnings.append(rollback_warning)
        return _result(
            status="post_apply_hash_mismatch_rolled_back" if rollback_succeeded else "post_apply_hash_mismatch_rollback_failed",
            root=root,
            backup_metadata_path=backup_path,
            backup_metadata_relative_path=backup_relative_path,
            backup_metadata=backup_metadata,
            target_path=target_path,
            target_relative_path=target_relative_path,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            apply_succeeded=False,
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
            rollback_attempted=True,
            rollback_succeeded=rollback_succeeded,
            settings_cleanup=settings_cleanup,
            plan=plan,
            warnings=warnings,
        )

    settings_warning = _apply_settings_cleanup(settings_cleanup)
    if settings_warning is not None:
        target_rollback, target_rollback_warning = _rollback_target_bytes(target_path, target_bytes)
        settings_rollback, settings_rollback_warning = _rollback_settings_cleanup(settings_cleanup)
        warnings = [settings_warning]
        if target_rollback_warning is not None:
            warnings.append(target_rollback_warning)
        if settings_rollback_warning is not None:
            warnings.append(settings_rollback_warning)
        rolled_back = target_rollback and settings_rollback
        return _result(
            status="settings_cleanup_failed_rolled_back" if rolled_back else "settings_cleanup_failed_rollback_failed",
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
            sha256_after=sha256_after,
            settings_cleanup=settings_cleanup,
            rollback_attempted=True,
            rollback_succeeded=rolled_back,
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
        settings_cleanup=settings_cleanup,
    )
    if audit_warning is not None:
        rollback_succeeded, rollback_warning = _rollback_target_bytes(target_path, target_bytes)
        settings_rollback_succeeded, settings_rollback_warning = _rollback_settings_cleanup(settings_cleanup)
        warnings = [audit_warning]
        if rollback_warning is not None:
            warnings.append(rollback_warning)
        if settings_rollback_warning is not None:
            warnings.append(settings_rollback_warning)
        rollback_succeeded = rollback_succeeded and settings_rollback_succeeded
        return _result(
            status="audit_log_failed_rolled_back" if rollback_succeeded else "audit_log_failed_rollback_failed",
            root=root,
            backup_metadata_path=backup_path,
            backup_metadata_relative_path=backup_relative_path,
            backup_metadata=backup_metadata,
            target_path=target_path,
            target_relative_path=target_relative_path,
            operator_consent=operator_consent,
            confirmation_phrase_provided=confirmation_phrase_provided,
            apply_succeeded=False,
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
            rollback_attempted=True,
            rollback_succeeded=rollback_succeeded,
            settings_cleanup=settings_cleanup,
            plan=plan,
            warnings=warnings,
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
        settings_cleanup=settings_cleanup,
        plan=plan,
    )


def apply_cemu_native_controller_profile_pair(
    drive_root: PathValue,
    *,
    pair_preview: Mapping[str, Any],
    expected_sha256_by_profile: Mapping[str, str],
    setup_transaction_authorized: bool = False,
    running_process_names: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Apply Cemu controller0/controller1 as one service-only transaction.

    ConsoleWizardSetupTransaction remains the durable journal and idempotency
    owner. This helper owns only the bounded Cemu file mutation: it validates
    the server preview, creates the sealed pair backup, stages every changed
    profile before replacing either, and restores every replaced target when a
    post-mutation step cannot be proven.
    """

    root = Path(drive_root).resolve()
    process_names = (
        None if running_process_names is None else tuple(running_process_names)
    )
    if setup_transaction_authorized is not True:
        return _native_pair_apply_result(
            status="blocked",
            failure_code="setup_transaction_authorization_missing",
            root=root,
            warnings=[
                _warning(
                    "authorization",
                    "setup_transaction_authorization_missing",
                    "The confirmed Console Wizard setup transaction did not authorize Cemu pair Apply.",
                )
            ],
        )

    expected_hashes, expected_warning = _validated_native_pair_expected_hashes(
        expected_sha256_by_profile
    )
    if expected_warning is not None:
        return _native_pair_apply_result(
            status="blocked",
            failure_code="pair_preview_invalid",
            root=root,
            warnings=[expected_warning],
        )

    preview_rows, changed_profiles, preview_warning = _validated_native_pair_preview(
        pair_preview
    )
    if preview_warning is not None:
        return _native_pair_apply_result(
            status="blocked",
            failure_code="pair_preview_invalid",
            root=root,
            warnings=[preview_warning],
        )

    live_rows, live_warning = _resolved_native_pair_live_rows(root, expected_hashes)
    if live_warning is not None:
        return _native_pair_apply_result(
            status="blocked",
            failure_code=str(live_warning.get("code") or "target_pair_invalid"),
            root=root,
            warnings=[live_warning],
        )

    target_states = _native_pair_target_states(
        live_rows=live_rows,
        preview_rows=preview_rows,
        changed_profiles=changed_profiles,
    )
    if not changed_profiles:
        return _native_pair_apply_result(
            status="unchanged",
            root=root,
            target_states=target_states,
        )

    try:
        backup_result = backup_cemu_native_controller_profile_pair(
            root,
            expected_sha256_by_profile=expected_hashes,
            running_process_names=process_names,
        )
    except Exception as exc:
        return _native_pair_apply_result(
            status="blocked",
            failure_code="pair_backup_failed",
            root=root,
            target_states=target_states,
            warnings=[
                _warning(
                    "pair_backup",
                    "pair_backup_failed",
                    f"The bounded Cemu pair backup failed ({type(exc).__name__}).",
                )
            ],
    )
    if backup_result.get("status") != "backed_up":
        backup_status = _native_pair_safe_status_token(backup_result.get("status"))
        return _native_pair_apply_result(
            status="blocked",
            failure_code="pair_backup_failed",
            root=root,
            target_states=target_states,
            backup_result=backup_result,
            warnings=[
                _warning(
                    "pair_backup",
                    "pair_backup_failed",
                    f"The bounded Cemu pair backup did not complete ({backup_status}).",
                )
            ],
        )

    manifest_context, manifest_warning = _validated_native_pair_backup_manifest(
        root=root,
        backup_result=backup_result,
        live_rows=live_rows,
    )
    if manifest_warning is not None:
        return _native_pair_apply_result(
            status="blocked",
            failure_code=str(manifest_warning.get("code") or "backup_manifest_invalid"),
            root=root,
            target_states=target_states,
            backup_result=backup_result,
            warnings=[manifest_warning],
        )

    backup_rows = manifest_context["targets_by_profile"]
    for state in target_states:
        backup_row = backup_rows[state["profile_id"]]
        state["backup_bytes"] = backup_row["backup_bytes"]

    temp_paths: List[Path] = []
    transaction_id = str(manifest_context["manifest"]["transaction_id"])
    for state in target_states:
        if state["action"] != "changed":
            continue
        temp_path = state["path"].parent / f".{state['profile_id']}.{transaction_id}.aa-pair.tmp"
        state["temp_path"] = temp_path
        state["temp_relative_path"] = _relative_path_or_none(root, temp_path)
        temp_paths.append(temp_path)
        temp_warning = _native_pair_reparse_path_warning(
            root,
            state["path"],
            source=f"{state['profile_id']}_live_target",
            allow_missing_components=False,
        ) or _native_pair_reparse_path_warning(
            root,
            temp_path,
            source=f"{state['profile_id']}_temp_sibling",
            allow_missing_components=True,
        ) or _validate_temp_path(root, state["path"], temp_path)
        if temp_warning is not None:
            _cleanup_native_pair_temp_paths(temp_paths)
            return _native_pair_apply_result(
                status="blocked",
                failure_code=str(temp_warning.get("code") or "temp_stage_failed"),
                root=root,
                target_states=target_states,
                backup_result=backup_result,
                manifest_context=manifest_context,
                warnings=[temp_warning],
            )
        try:
            _write_temp_file(temp_path, state["proposed_bytes"])
            state["staged"] = True
            if hashlib.sha256(temp_path.read_bytes()).hexdigest() != state["proposed_sha256"]:
                raise OSError("staged hash mismatch")
            state["stage_verified"] = True
        except Exception as exc:
            _cleanup_native_pair_temp_paths(temp_paths)
            return _native_pair_apply_result(
                status="blocked",
                failure_code="temp_stage_failed",
                root=root,
                target_states=target_states,
                backup_result=backup_result,
                manifest_context=manifest_context,
                warnings=[
                    _warning(
                        "temp_stage",
                        "temp_stage_failed",
                        f"Could not durably stage {state['profile_id']} ({type(exc).__name__}).",
                    )
                ],
            )

    preproof, settings_fingerprint, preproof_warning = _native_pair_pre_replace_guard(
        root=root,
        expected_hashes=expected_hashes,
        expected_proof_hash=str(
            manifest_context["manifest"].get("environmental_proof_hash") or ""
        ),
        running_process_names=process_names,
    )
    if preproof_warning is not None:
        _cleanup_native_pair_temp_paths(temp_paths)
        return _native_pair_apply_result(
            status="blocked",
            failure_code=str(preproof_warning.get("code") or "environmental_proof_drifted"),
            root=root,
            target_states=target_states,
            backup_result=backup_result,
            manifest_context=manifest_context,
            environmental_proof_before=preproof,
            warnings=[preproof_warning],
        )

    replaced_states: List[Dict[str, Any]] = []
    changed_states = [state for state in target_states if state["action"] == "changed"]
    for index, state in enumerate(changed_states):
        replace_guard_warning = _native_pair_staged_replace_guard(root, state)
        if replace_guard_warning is not None:
            _cleanup_native_pair_temp_paths(temp_paths)
            if not replaced_states:
                return _native_pair_apply_result(
                    status="blocked",
                    failure_code=str(replace_guard_warning.get("code") or "replace_guard_failed"),
                    root=root,
                    target_states=target_states,
                    backup_result=backup_result,
                    manifest_context=manifest_context,
                    environmental_proof_before=preproof,
                    warnings=[replace_guard_warning],
                )
            return _native_pair_apply_failure_after_mutation(
                root=root,
                failure_code=str(replace_guard_warning.get("code") or "replace_guard_failed"),
                target_states=target_states,
                replaced_states=replaced_states,
                backup_result=backup_result,
                manifest_context=manifest_context,
                environmental_proof_before=preproof,
                warnings=[replace_guard_warning],
            )
        try:
            os.replace(state["temp_path"], state["path"])
            state["replaced"] = True
            replaced_states.append(state)
        except Exception as exc:
            _cleanup_native_pair_temp_paths(temp_paths)
            warning = _warning(
                "replace",
                "replace_failed",
                f"Could not replace {state['profile_id']} ({type(exc).__name__}).",
            )
            if not replaced_states:
                try:
                    first_target_unchanged = state["path"].read_bytes() == state["backup_bytes"]
                except Exception:
                    first_target_unchanged = False
                if first_target_unchanged:
                    return _native_pair_apply_result(
                        status="blocked",
                        failure_code="replace_failed",
                        root=root,
                        target_states=target_states,
                        backup_result=backup_result,
                        manifest_context=manifest_context,
                        environmental_proof_before=preproof,
                        warnings=[warning],
                    )
                state["replaced"] = True
                replaced_states.append(state)
            return _native_pair_apply_failure_after_mutation(
                root=root,
                failure_code="replace_failed",
                target_states=target_states,
                replaced_states=replaced_states,
                backup_result=backup_result,
                manifest_context=manifest_context,
                environmental_proof_before=preproof,
                warnings=[warning],
            )

        if index < len(changed_states) - 1:
            between_proof, between_warning = _native_pair_runtime_guard(
                root=root,
                expected_paths={
                    row["profile_id"]: row["relative_path"] for row in live_rows
                },
                expected_target_hashes={
                    row["profile_id"]: (
                        row["proposed_sha256"]
                        if row["replaced"]
                        else row["sha256_before"]
                    )
                    for row in target_states
                },
                settings_fingerprint=settings_fingerprint,
                running_process_names=process_names,
            )
            if between_warning is not None:
                _cleanup_native_pair_temp_paths(temp_paths)
                return _native_pair_apply_failure_after_mutation(
                    root=root,
                    failure_code=str(
                        between_warning.get("code") or "environmental_proof_drifted"
                    ),
                    target_states=target_states,
                    replaced_states=replaced_states,
                    backup_result=backup_result,
                    manifest_context=manifest_context,
                    environmental_proof_before=preproof,
                    environmental_proof_after=between_proof,
                    warnings=[between_warning],
                )

    _cleanup_native_pair_temp_paths(temp_paths)
    readback_warning = _native_pair_verify_final_targets(target_states)
    if readback_warning is not None:
        return _native_pair_apply_failure_after_mutation(
            root=root,
            failure_code="readback_failed",
            target_states=target_states,
            replaced_states=replaced_states,
            backup_result=backup_result,
            manifest_context=manifest_context,
            environmental_proof_before=preproof,
            warnings=[readback_warning],
        )

    postproof, postproof_warning = _native_pair_runtime_guard(
        root=root,
        expected_paths={row["profile_id"]: row["relative_path"] for row in live_rows},
        expected_target_hashes={
            row["profile_id"]: (
                row["proposed_sha256"]
                if row["action"] == "changed"
                else row["sha256_before"]
            )
            for row in target_states
        },
        settings_fingerprint=settings_fingerprint,
        running_process_names=process_names,
    )
    if postproof_warning is not None:
        return _native_pair_apply_failure_after_mutation(
            root=root,
            failure_code="post_apply_proof_failed",
            target_states=target_states,
            replaced_states=replaced_states,
            backup_result=backup_result,
            manifest_context=manifest_context,
            environmental_proof_before=preproof,
            environmental_proof_after=postproof,
            warnings=[postproof_warning],
        )

    audit_written, audit_warning = _try_append_native_pair_audit_log(
        root=root,
        target_states=target_states,
        manifest_context=manifest_context,
        environmental_proof_before=preproof,
        environmental_proof_after=postproof,
    )
    if audit_warning is not None:
        return _native_pair_apply_failure_after_mutation(
            root=root,
            failure_code=str(audit_warning.get("code") or "audit_log_failed"),
            target_states=target_states,
            replaced_states=replaced_states,
            backup_result=backup_result,
            manifest_context=manifest_context,
            environmental_proof_before=preproof,
            environmental_proof_after=postproof,
            warnings=[audit_warning],
            recovery_incomplete=(
                audit_warning.get("code") == "audit_log_cleanup_failed"
            ),
        )

    return _native_pair_apply_result(
        status="applied",
        root=root,
        target_states=target_states,
        backup_result=backup_result,
        manifest_context=manifest_context,
        environmental_proof_before=preproof,
        environmental_proof_after=postproof,
        apply_succeeded=True,
        live_mutation_started=True,
        audit_log_written=audit_written,
    )


def _validated_native_pair_expected_hashes(
    raw_hashes: Any,
) -> Tuple[Dict[str, str], Optional[Dict[str, str]]]:
    if not isinstance(raw_hashes, Mapping) or set(raw_hashes) != set(
        NATIVE_PAIR_PROFILE_CONTRACT
    ):
        return {}, _warning(
            "pair_preview",
            "pair_preview_invalid",
            "Cemu pair Apply requires exact expected hashes for controller0.xml and controller1.xml.",
        )
    normalized: Dict[str, str] = {}
    for profile_id in NATIVE_PAIR_PROFILE_CONTRACT:
        value = raw_hashes.get(profile_id)
        if not isinstance(value, str):
            return {}, _warning(
                "pair_preview",
                "pair_preview_invalid",
                f"Expected hash for {profile_id} is not a SHA-256 string.",
            )
        cleaned = value.strip().lower()
        if len(cleaned) != 64 or any(character not in "0123456789abcdef" for character in cleaned):
            return {}, _warning(
                "pair_preview",
                "pair_preview_invalid",
                f"Expected hash for {profile_id} is not exactly 64 hexadecimal characters.",
            )
        normalized[profile_id] = cleaned
    return normalized, None


def _validated_native_pair_preview(
    pair_preview: Any,
) -> Tuple[Dict[str, Dict[str, Any]], set[str], Optional[Dict[str, str]]]:
    invalid = lambda reason: ({}, set(), _warning("pair_preview", "pair_preview_invalid", reason))
    if not isinstance(pair_preview, Mapping):
        return invalid("Cemu pair preview must be a server-generated mapping.")
    if (
        pair_preview.get("schema") != CEMU_NATIVE_PROFILE_PAIR_SCHEMA
        or pair_preview.get("emulator") != CEMU_EMULATOR_ID
        or pair_preview.get("status") not in {"preview_ready", "no_changes"}
        or pair_preview.get("players") != [1, 2]
        or pair_preview.get("target_profile_ids") != ["controller0.xml", "controller1.xml"]
        or pair_preview.get("settings_xml_targeted") is not False
    ):
        return invalid("Cemu pair preview did not match the locked two-profile contract.")
    safety = pair_preview.get("safety")
    if not isinstance(safety, Mapping) or (
        safety.get("pure_function") is not True
        or safety.get("writes_files") is not False
        or safety.get("writes_live_config") is not False
        or safety.get("live_write_authority") != "none"
    ):
        return invalid("Cemu pair preview did not retain its read-only authority contract.")

    profiles = pair_preview.get("profiles")
    if not isinstance(profiles, list) or len(profiles) != 2:
        return invalid("Cemu pair preview must contain exactly two profile rows.")
    rows_by_id = {
        str(row.get("profile_id")): row
        for row in profiles
        if isinstance(row, Mapping)
    }
    if set(rows_by_id) != set(NATIVE_PAIR_PROFILE_CONTRACT):
        return invalid("Cemu pair preview must contain controller0.xml and controller1.xml exactly once.")

    changed_players = pair_preview.get("changed_players")
    if (
        not isinstance(changed_players, list)
        or any(type(player) is not int or player not in {1, 2} for player in changed_players)
        or len(changed_players) != len(set(changed_players))
    ):
        return invalid("Cemu pair preview changed_players is invalid.")
    changed_profiles = {f"controller{player - 1}.xml" for player in changed_players}

    validated: Dict[str, Dict[str, Any]] = {}
    desired_slots: List[int] = []
    for profile_id, contract in NATIVE_PAIR_PROFILE_CONTRACT.items():
        row = rows_by_id[profile_id]
        player = contract["player"]
        if (
            row.get("player") != player
            or row.get("controller_index") != contract["controller_index"]
            or row.get("expected_type") != contract["profile_type"]
        ):
            return invalid(f"{profile_id} did not match its locked player/type contract.")
        desired_binding = row.get("desired_binding")
        if not isinstance(desired_binding, Mapping):
            return invalid(f"{profile_id} is missing a server-resolved live binding.")
        slot = desired_binding.get("slot")
        if (
            isinstance(slot, bool)
            or not isinstance(slot, int)
            or slot not in range(4)
            or desired_binding.get("api") != "XInput"
            or desired_binding.get("source") != "live_device_scan"
            or desired_binding.get("connected") is not True
            or desired_binding.get("uuid") != str(slot)
            or desired_binding.get("display_name") != f"Controller {slot + 1}"
        ):
            return invalid(f"{profile_id} does not contain a verified live XInput binding.")

        nested = row.get("preview")
        if not isinstance(nested, Mapping):
            return invalid(f"{profile_id} is missing its rendered preview.")
        proposed_xml = nested.get("proposed_xml_text")
        proposed_hash = nested.get("proposed_hash")
        if not isinstance(proposed_xml, str) or not proposed_xml:
            return invalid(f"{profile_id} proposed XML is missing.")
        proposed_bytes = proposed_xml.encode("utf-8")
        if (
            nested.get("status") not in {"preview_ready", "no_changes"}
            or not isinstance(proposed_hash, str)
            or hashlib.sha256(proposed_bytes).hexdigest() != proposed_hash
            or not isinstance(nested.get("mapping_coverage"), Mapping)
            or nested["mapping_coverage"].get("complete") is not True
            or not isinstance(nested.get("parse_validation"), Mapping)
            or nested["parse_validation"].get("valid") is not True
        ):
            return invalid(f"{profile_id} proposed XML did not pass the sealed renderer proof.")
        xml_warning = _validate_native_pair_proposed_xml(
            proposed_xml,
            profile_id=profile_id,
            expected_type=str(contract["profile_type"]),
            expected_slot=slot,
        )
        if xml_warning is not None:
            return {}, set(), xml_warning

        changed_controls = nested.get("changed_controls")
        if not isinstance(changed_controls, list):
            return invalid(f"{profile_id} changed-controls proof is missing.")
        if bool(changed_controls) != (profile_id in changed_profiles):
            return invalid(f"{profile_id} changed-controls proof disagrees with changed_players.")
        desired_slots.append(slot)
        validated[profile_id] = {
            "player": player,
            "controller_index": contract["controller_index"],
            "profile_id": profile_id,
            "profile_type": contract["profile_type"],
            "proposed_bytes": proposed_bytes,
            "proposed_sha256": proposed_hash,
        }

    if len(set(desired_slots)) != 2:
        return invalid("Cemu P1 and P2 require distinct live XInput slots.")
    if pair_preview.get("status") == "no_changes" and changed_profiles:
        return invalid("Cemu no_changes preview cannot contain changed profiles.")
    if pair_preview.get("status") == "preview_ready" and not changed_profiles:
        return invalid("Cemu preview_ready must identify at least one changed profile.")
    return validated, changed_profiles, None


def _validate_native_pair_proposed_xml(
    xml_text: str,
    *,
    profile_id: str,
    expected_type: str,
    expected_slot: int,
) -> Optional[Dict[str, str]]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return _warning(
            "pair_preview",
            "pair_preview_invalid",
            f"{profile_id} proposed XML is malformed.",
        )
    if _local_xml_tag(root) != "emulated_controller":
        return _warning("pair_preview", "pair_preview_invalid", f"{profile_id} root is invalid.")
    type_node = next((child for child in list(root) if _local_xml_tag(child) == "type"), None)
    if type_node is None or (type_node.text or "").strip() != expected_type:
        return _warning("pair_preview", "pair_preview_invalid", f"{profile_id} type is invalid.")

    mapping_controllers: List[Tuple[ET.Element, ET.Element]] = []
    for controller in [child for child in list(root) if _local_xml_tag(child) == "controller"]:
        mappings = next(
            (child for child in list(controller) if _local_xml_tag(child) == "mappings"),
            None,
        )
        if mappings is not None and any(_local_xml_tag(child) == "entry" for child in list(mappings)):
            mapping_controllers.append((controller, mappings))
    if len(mapping_controllers) != 1:
        return _warning(
            "pair_preview",
            "pair_preview_invalid",
            f"{profile_id} must contain exactly one mapping-bearing controller.",
        )
    controller, mappings = mapping_controllers[0]
    fields = {
        _local_xml_tag(child): (child.text or "").strip()
        for child in list(controller)
        if _local_xml_tag(child) in {"api", "uuid", "display_name"}
    }
    if (
        fields.get("api") != "XInput"
        or fields.get("uuid") != str(expected_slot)
        or fields.get("display_name") != f"Controller {expected_slot + 1}"
    ):
        return _warning(
            "pair_preview",
            "pair_preview_invalid",
            f"{profile_id} binding does not match its verified live slot.",
        )
    mapping_ids: List[str] = []
    for entry in [child for child in list(mappings) if _local_xml_tag(child) == "entry"]:
        values = {
            _local_xml_tag(child): (child.text or "").strip()
            for child in list(entry)
        }
        if not values.get("mapping") or not values.get("button"):
            return _warning(
                "pair_preview",
                "pair_preview_invalid",
                f"{profile_id} contains an incomplete native mapping entry.",
            )
        mapping_ids.append(values["mapping"])
    required_ids = set(CEMU_EMULATED_CONTROLLER_ID_TO_CONTROL)
    if len(mapping_ids) != len(set(mapping_ids)) or set(mapping_ids) != required_ids:
        return _warning(
            "pair_preview",
            "pair_preview_invalid",
            f"{profile_id} does not contain the exact 24 native mapping IDs.",
        )
    return None


def _local_xml_tag(element: ET.Element) -> str:
    tag = str(element.tag)
    return tag.rsplit("}", 1)[-1].casefold()


def _resolved_native_pair_live_rows(
    root: Path,
    expected_hashes: Mapping[str, str],
) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, str]]]:
    try:
        resolution = resolve_cemu_native_controller_profile_pair(root)
    except Exception as exc:
        return [], _warning(
            "pair_resolution",
            "pair_resolution_failed",
            f"Could not resolve the Cemu native profile pair ({type(exc).__name__}).",
        )
    if (
        resolution.get("status") != "ready"
        or resolution.get("schema") != CEMU_NATIVE_PAIR_SCHEMA
        or resolution.get("settings_xml_targeted") is not False
    ):
        return [], _warning(
            "pair_resolution",
            "pair_not_ready",
            "The Cemu native pair resolver did not return the locked ready contract.",
        )
    profiles = resolution.get("profiles")
    if not isinstance(profiles, list) or len(profiles) != 2:
        return [], _warning(
            "pair_resolution",
            "pair_not_ready",
            "The Cemu native pair resolver did not return exactly two profiles.",
        )
    rows_by_id = {
        str(row.get("profile_id")): row
        for row in profiles
        if isinstance(row, Mapping)
    }
    if set(rows_by_id) != set(NATIVE_PAIR_PROFILE_CONTRACT):
        return [], _warning(
            "pair_resolution",
            "pair_not_ready",
            "The Cemu native pair is not exactly controller0.xml and controller1.xml.",
        )

    rows: List[Dict[str, Any]] = []
    parents: set[Path] = set()
    for profile_id, contract in NATIVE_PAIR_PROFILE_CONTRACT.items():
        source = rows_by_id[profile_id]
        if any(source.get(key) != value for key, value in contract.items()):
            return [], _warning(
                "pair_resolution",
                "pair_target_invalid",
                f"{profile_id} did not match its locked player/type contract.",
            )
        raw_path = source.get("path")
        if not raw_path:
            return [], _warning(
                "pair_resolution",
                "pair_target_invalid",
                f"{profile_id} did not include a server-resolved path.",
            )
        raw_target = Path(str(raw_path))
        reparse_warning = _native_pair_reparse_path_warning(
            root,
            raw_target,
            source=profile_id,
            allow_missing_components=False,
        )
        if reparse_warning is not None:
            return [], reparse_warning
        path = raw_target.resolve()
        relative_path = _relative_path_or_none(root, path)
        if (
            relative_path is None
            or relative_path != source.get("relative_path")
            or path.name != profile_id
            or path.parent.name.casefold() != "controllerprofiles"
            or not path.is_file()
        ):
            return [], _warning(
                "pair_resolution",
                "pair_target_invalid",
                f"{profile_id} did not resolve to its exact root-gated controllerProfiles target.",
            )
        try:
            original_bytes = path.read_bytes()
        except Exception as exc:
            return [], _warning(
                "target_read",
                "target_read_failed",
                f"Could not read {profile_id} ({type(exc).__name__}).",
            )
        sha256_before = hashlib.sha256(original_bytes).hexdigest()
        if sha256_before != expected_hashes.get(profile_id):
            return [], _warning(
                "target_hash",
                "target_drifted_before_backup",
                f"{profile_id} changed after preview; no live configuration was changed.",
            )
        parents.add(path.parent.resolve())
        rows.append(
            {
                **contract,
                "profile_id": profile_id,
                "path": path,
                "relative_path": relative_path,
                "original_bytes": original_bytes,
                "sha256_before": sha256_before,
            }
        )
    if len(parents) != 1:
        return [], _warning(
            "pair_resolution",
            "pair_target_invalid",
            "Cemu controller0.xml and controller1.xml must share one controllerProfiles directory.",
        )
    return rows, None


def _native_pair_target_states(
    *,
    live_rows: Iterable[Mapping[str, Any]],
    preview_rows: Mapping[str, Mapping[str, Any]],
    changed_profiles: set[str],
) -> List[Dict[str, Any]]:
    live_by_id = {str(row["profile_id"]): row for row in live_rows}
    states: List[Dict[str, Any]] = []
    for profile_id in NATIVE_PAIR_PROFILE_CONTRACT:
        live = live_by_id[profile_id]
        preview = preview_rows[profile_id]
        action = "changed" if profile_id in changed_profiles else "unchanged"
        states.append(
            {
                "player": live["player"],
                "controller_index": live["controller_index"],
                "profile_id": profile_id,
                "profile_type": live["profile_type"],
                "path": live["path"],
                "relative_path": live["relative_path"],
                "original_bytes": live["original_bytes"],
                "sha256_before": live["sha256_before"],
                "proposed_bytes": preview["proposed_bytes"],
                "proposed_sha256": preview["proposed_sha256"],
                "action": action,
                "staged": False,
                "stage_verified": False,
                "replaced": False,
                "readback_verified": False,
                "rollback_attempted": False,
                "rollback_verified": False,
                "sha256_after": live["sha256_before"] if action == "unchanged" else None,
            }
        )
    return states


def _recomputed_native_pair_digest(
    *,
    environmental_proof_hash: str,
    live_rows: Iterable[Mapping[str, Any]],
) -> str:
    rows_by_id = {str(row["profile_id"]): row for row in live_rows}
    payload = {
        "resolver_schema": CEMU_NATIVE_PAIR_SCHEMA,
        "environmental_proof_hash": environmental_proof_hash,
        "targets": [
            {
                "player": rows_by_id[profile_id]["player"],
                "controller_index": rows_by_id[profile_id]["controller_index"],
                "profile_id": profile_id,
                "profile_type": rows_by_id[profile_id]["profile_type"],
                "original_relative_path": rows_by_id[profile_id]["relative_path"],
                "before_exists": True,
                "sha256_before": rows_by_id[profile_id]["sha256_before"],
                "bytes_copied": len(rows_by_id[profile_id]["original_bytes"]),
            }
            for profile_id in NATIVE_PAIR_PROFILE_CONTRACT
        ],
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _validated_native_pair_backup_manifest(
    *,
    root: Path,
    backup_result: Mapping[str, Any],
    live_rows: Iterable[Mapping[str, Any]],
) -> Tuple[Dict[str, Any], Optional[Dict[str, str]]]:
    live_rows = list(live_rows)
    invalid = lambda reason: (
        {},
        _warning("pair_backup", "backup_manifest_invalid", reason),
    )
    manifest_relative = backup_result.get("manifest_relative_path")
    manifest_sha256 = backup_result.get("manifest_sha256")
    transaction_relative = backup_result.get("transaction_relative_path")
    if not all(isinstance(value, str) and value for value in (
        manifest_relative,
        manifest_sha256,
        transaction_relative,
    )):
        return invalid("The Cemu pair backup result omitted its sealed manifest identity.")
    manifest_candidate = root / str(manifest_relative)
    transaction_candidate = root / str(transaction_relative)
    backup_root_candidate = root / NATIVE_PAIR_BACKUP_ROOT_RELATIVE
    for source, candidate in (
        ("pair_backup_root", backup_root_candidate),
        ("pair_backup_transaction", transaction_candidate),
        ("pair_backup_manifest", manifest_candidate),
    ):
        reparse_warning = _native_pair_reparse_path_warning(
            root,
            candidate,
            source=source,
            allow_missing_components=False,
        )
        if reparse_warning is not None:
            return {}, reparse_warning
    manifest_path = manifest_candidate.resolve()
    transaction_path = transaction_candidate.resolve()
    backup_root = backup_root_candidate.resolve()
    try:
        manifest_path.relative_to(backup_root)
        transaction_path.relative_to(backup_root)
    except ValueError:
        return invalid("The Cemu pair backup manifest resolved outside the bounded backup root.")
    if manifest_path.parent != transaction_path or manifest_path.name != "manifest.json":
        return invalid("The Cemu pair backup manifest did not remain inside its transaction directory.")
    try:
        manifest_size = manifest_path.stat().st_size
        if manifest_size <= 0 or manifest_size > NATIVE_PAIR_MANIFEST_MAX_BYTES:
            return invalid("The Cemu pair backup manifest exceeded the locked 128 KiB size limit.")
        with manifest_path.open("rb") as manifest_file:
            manifest_bytes = manifest_file.read(NATIVE_PAIR_MANIFEST_MAX_BYTES + 1)
        if len(manifest_bytes) > NATIVE_PAIR_MANIFEST_MAX_BYTES:
            return invalid("The Cemu pair backup manifest exceeded the locked 128 KiB size limit.")
        if hashlib.sha256(manifest_bytes).hexdigest() != manifest_sha256:
            return invalid("The Cemu pair backup manifest hash changed before Apply.")
        manifest = json.loads(manifest_bytes.decode("utf-8"))
    except Exception as exc:
        return invalid(f"The Cemu pair backup manifest could not be verified ({type(exc).__name__}).")
    if not isinstance(manifest, Mapping):
        return invalid("The Cemu pair backup manifest is not a mapping.")
    if (
        manifest.get("backup_schema") != NATIVE_PAIR_BACKUP_SCHEMA
        or manifest.get("emulator") != CEMU_EMULATOR_ID
        or manifest.get("config_kind") != "controller_profile_pair_xml"
        or manifest.get("resolver_schema") != CEMU_NATIVE_PAIR_SCHEMA
        or manifest.get("generated_by") != NATIVE_PAIR_BACKUP_HELPER_ID
        or manifest.get("restore_eligible") is not True
        or manifest.get("live_write_authority") != "none"
        or manifest.get("settings_xml_targeted") is not False
        or manifest.get("cemu_process_running") is not False
        or manifest.get("manifest_relative_path") != manifest_relative
        or manifest.get("transaction_relative_path") != transaction_relative
        or manifest.get("transaction_id") != transaction_path.name
        or not isinstance(manifest.get("environmental_proof_hash"), str)
        or not manifest.get("environmental_proof_hash")
    ):
        return invalid("The Cemu pair backup manifest did not match its locked schema and safety contract.")
    if (
        backup_result.get("backup_schema") != NATIVE_PAIR_BACKUP_SCHEMA
        or backup_result.get("pair_digest") != manifest.get("pair_digest")
        or backup_result.get("transaction_relative_path") != manifest.get("transaction_relative_path")
        or (backup_result.get("environmental_proof") or {}).get("proof_hash")
        != manifest.get("environmental_proof_hash")
    ):
        return invalid("The Cemu pair backup result disagreed with its sealed manifest.")
    recomputed_pair_digest = _recomputed_native_pair_digest(
        environmental_proof_hash=str(manifest["environmental_proof_hash"]),
        live_rows=live_rows,
    )
    if manifest.get("pair_digest") != recomputed_pair_digest:
        return invalid("The Cemu pair backup digest did not match the authoritative live checkpoint.")

    live_by_id = {str(row["profile_id"]): row for row in live_rows}
    manifest_targets = manifest.get("targets")
    result_targets = backup_result.get("targets")
    if not isinstance(manifest_targets, list) or not isinstance(result_targets, list):
        return invalid("The Cemu pair backup target manifest is missing.")
    if len(manifest_targets) != 2 or result_targets != manifest_targets:
        return invalid("The Cemu pair backup result did not exactly match its two manifest targets.")

    targets_by_profile: Dict[str, Dict[str, Any]] = {}
    for index, (profile_id, contract) in enumerate(NATIVE_PAIR_PROFILE_CONTRACT.items()):
        row = manifest_targets[index]
        live = live_by_id[profile_id]
        if not isinstance(row, Mapping) or (
            row.get("profile_id") != profile_id
            or row.get("player") != contract["player"]
            or row.get("controller_index") != contract["controller_index"]
            or row.get("profile_type") != contract["profile_type"]
            or row.get("config_kind") != "controller_profile_xml"
            or row.get("original_relative_path") != live["relative_path"]
            or row.get("before_exists") is not True
            or row.get("sha256_before") != live["sha256_before"]
            or row.get("backup_sha256") != live["sha256_before"]
            or row.get("bytes_copied") != len(live["original_bytes"])
        ):
            return invalid(f"The sealed backup row for {profile_id} is invalid.")
        backup_relative = row.get("backup_relative_path")
        if not isinstance(backup_relative, str) or not backup_relative:
            return invalid(f"The sealed backup path for {profile_id} is missing.")
        backup_candidate = root / backup_relative
        reparse_warning = _native_pair_reparse_path_warning(
            root,
            backup_candidate,
            source=f"{profile_id}_backup_artifact",
            allow_missing_components=False,
        )
        if reparse_warning is not None:
            return {}, reparse_warning
        backup_path = backup_candidate.resolve()
        try:
            backup_path.relative_to(transaction_path)
        except ValueError:
            return invalid(f"The sealed backup path for {profile_id} escaped its transaction.")
        if backup_path.parent != transaction_path or backup_path.name != f"{profile_id}.bak":
            return invalid(f"The sealed backup artifact for {profile_id} has an unexpected name.")
        try:
            backup_bytes = backup_path.read_bytes()
        except Exception as exc:
            return invalid(f"The sealed backup for {profile_id} could not be read ({type(exc).__name__}).")
        if (
            backup_bytes != live["original_bytes"]
            or hashlib.sha256(backup_bytes).hexdigest() != row.get("backup_sha256")
        ):
            return invalid(f"The sealed backup bytes for {profile_id} no longer match the live checkpoint.")
        targets_by_profile[profile_id] = {"backup_bytes": backup_bytes}
    return {
        "manifest": dict(manifest),
        "manifest_relative_path": manifest_relative,
        "manifest_sha256": manifest_sha256,
        "targets_by_profile": targets_by_profile,
    }, None


def _cleanup_native_pair_temp_paths(paths: Iterable[Path]) -> None:
    for path in reversed(list(paths)):
        _cleanup_temp_file(path)


def _native_pair_staged_replace_guard(
    root: Path,
    state: Mapping[str, Any],
) -> Optional[Dict[str, str]]:
    for source, path in (
        (f"{state['profile_id']}_live_target", Path(state["path"])),
        (f"{state['profile_id']}_temp_sibling", Path(state["temp_path"])),
    ):
        warning = _native_pair_reparse_path_warning(
            root,
            path,
            source=source,
            allow_missing_components=False,
        )
        if warning is not None:
            return warning
    try:
        staged_hash = hashlib.sha256(Path(state["temp_path"]).read_bytes()).hexdigest()
    except Exception as exc:
        return _warning(
            "temp_stage",
            "temp_stage_readback_failed",
            f"Could not re-read staged {state['profile_id']} ({type(exc).__name__}).",
        )
    if staged_hash != state.get("proposed_sha256"):
        return _warning(
            "temp_stage",
            "temp_stage_drifted",
            f"Staged {state['profile_id']} changed before atomic replacement.",
        )
    return None


def _native_pair_settings_fingerprint(
    proof: Mapping[str, Any],
) -> Optional[Dict[str, Any]]:
    fingerprints = proof.get("file_fingerprints")
    if not isinstance(fingerprints, list):
        return None
    settings_rows = [
        row
        for row in fingerprints
        if isinstance(row, Mapping) and row.get("logical_role") == "cemu_settings_xml"
    ]
    if len(settings_rows) != 1:
        return None
    row = settings_rows[0]
    return {
        "relative_path": row.get("relative_path"),
        "exists": row.get("exists") is True,
        "sha256": row.get("sha256"),
    }


def _native_pair_pre_replace_guard(
    *,
    root: Path,
    expected_hashes: Mapping[str, str],
    expected_proof_hash: str,
    running_process_names: Optional[Iterable[str]],
) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]], Optional[Dict[str, str]]]:
    _, live_warning = _resolved_native_pair_live_rows(root, expected_hashes)
    if live_warning is not None:
        return {}, None, live_warning
    try:
        proof = build_cemu_environmental_proof(
            root,
            running_process_names=running_process_names,
        )
    except Exception as exc:
        return {}, None, _warning(
            "environmental_proof",
            "environmental_proof_failed",
            f"Could not refresh Cemu environmental proof ({type(exc).__name__}).",
        )
    cemu_process = (proof.get("discovery_summary") or {}).get("cemu_process") or {}
    if cemu_process.get("running") is not False:
        return proof, None, _warning(
            "cemu_process",
            "cemu_process_no_longer_dead",
            "Cemu.exe process state is not verified dead; pair Apply was refused.",
        )
    if not expected_proof_hash or proof.get("proof_hash") != expected_proof_hash:
        return proof, None, _warning(
            "environmental_proof",
            "environmental_proof_drifted_before_replace",
            "The Cemu environment changed after pair backup; no live profile was changed.",
        )
    settings_fingerprint = _native_pair_settings_fingerprint(proof)
    if (
        settings_fingerprint is None
        or settings_fingerprint.get("exists") is not True
        or not isinstance(settings_fingerprint.get("relative_path"), str)
        or not isinstance(settings_fingerprint.get("sha256"), str)
    ):
        return proof, None, _warning(
            "environmental_proof",
            "settings_fingerprint_missing",
            "Cemu settings.xml could not be fingerprinted before pair Apply.",
        )
    return proof, settings_fingerprint, None


def _native_pair_runtime_guard(
    *,
    root: Path,
    expected_paths: Mapping[str, str],
    expected_target_hashes: Mapping[str, str],
    settings_fingerprint: Mapping[str, Any],
    running_process_names: Optional[Iterable[str]],
) -> Tuple[Dict[str, Any], Optional[Dict[str, str]]]:
    try:
        resolution = resolve_cemu_native_controller_profile_pair(root)
        proof = build_cemu_environmental_proof(
            root,
            running_process_names=running_process_names,
        )
    except Exception as exc:
        return {}, _warning(
            "runtime_guard",
            "runtime_guard_failed",
            f"Could not revalidate the Cemu pair environment ({type(exc).__name__}).",
        )
    if (
        resolution.get("status") != "ready"
        or resolution.get("schema") != CEMU_NATIVE_PAIR_SCHEMA
        or resolution.get("settings_xml_targeted") is not False
    ):
        return proof, _warning(
            "runtime_guard",
            "pair_resolution_drifted",
            "The server-resolved Cemu profile pair changed during Apply.",
        )
    profiles = resolution.get("profiles")
    rows_by_id = {
        str(row.get("profile_id")): row
        for row in profiles or []
        if isinstance(row, Mapping)
    }
    if set(rows_by_id) != set(NATIVE_PAIR_PROFILE_CONTRACT) or any(
        rows_by_id[profile_id].get("relative_path") != expected_paths.get(profile_id)
        for profile_id in NATIVE_PAIR_PROFILE_CONTRACT
    ):
        return proof, _warning(
            "runtime_guard",
            "pair_resolution_drifted",
            "The server-resolved Cemu profile paths changed during Apply.",
        )
    for profile_id in NATIVE_PAIR_PROFILE_CONTRACT:
        path = Path(str(rows_by_id[profile_id].get("path") or "")).resolve()
        try:
            actual_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        except Exception as exc:
            return proof, _warning(
                "runtime_guard",
                "target_read_failed",
                f"Could not re-read {profile_id} during pair Apply ({type(exc).__name__}).",
            )
        if actual_hash != expected_target_hashes.get(profile_id):
            return proof, _warning(
                "runtime_guard",
                "target_drifted_during_apply",
                f"{profile_id} changed unexpectedly during pair Apply.",
            )
    cemu_process = (proof.get("discovery_summary") or {}).get("cemu_process") or {}
    if cemu_process.get("running") is not False:
        return proof, _warning(
            "cemu_process",
            "cemu_process_no_longer_dead",
            "Cemu.exe process state changed during pair Apply.",
        )
    if _native_pair_settings_fingerprint(proof) != dict(settings_fingerprint):
        return proof, _warning(
            "runtime_guard",
            "settings_xml_drifted",
            "Cemu settings.xml changed during pair Apply; both profiles must be restored.",
        )
    return proof, None


def _native_pair_verify_final_targets(
    target_states: Iterable[Dict[str, Any]],
) -> Optional[Dict[str, str]]:
    for state in target_states:
        expected_bytes = (
            state["proposed_bytes"] if state["action"] == "changed" else state["original_bytes"]
        )
        try:
            actual_bytes = state["path"].read_bytes()
        except Exception as exc:
            return _warning(
                "readback",
                "readback_failed",
                f"Could not read back {state['profile_id']} ({type(exc).__name__}).",
            )
        state["sha256_after"] = hashlib.sha256(actual_bytes).hexdigest()
        state["readback_verified"] = actual_bytes == expected_bytes
        if not state["readback_verified"]:
            return _warning(
                "readback",
                "readback_failed",
                f"{state['profile_id']} did not match the exact intended bytes after Apply.",
            )
    return None


def _rollback_native_pair_targets(
    root: Path,
    target_states: Iterable[Dict[str, Any]],
    replaced_states: Iterable[Dict[str, Any]],
) -> Tuple[bool, List[Dict[str, str]]]:
    warnings: List[Dict[str, str]] = []
    for state in reversed(list(replaced_states)):
        state["rollback_attempted"] = True
        restored, _ = _rollback_native_pair_target(root, state)
        if not restored:
            warnings.append(
                _warning(
                    "rollback",
                    "rollback_failed",
                    f"Could not restore {state['profile_id']} from its sealed pair backup.",
                )
            )
    all_verified = True
    for state in target_states:
        try:
            actual_bytes = state["path"].read_bytes()
            state["sha256_after"] = hashlib.sha256(actual_bytes).hexdigest()
            state["rollback_verified"] = actual_bytes == state["backup_bytes"]
        except Exception:
            state["rollback_verified"] = False
        if not state["rollback_verified"]:
            all_verified = False
            if not any(
                warning.get("reason", "").startswith(f"Could not restore {state['profile_id']}")
                for warning in warnings
            ):
                warnings.append(
                    _warning(
                        "rollback",
                        "rollback_verification_failed",
                        f"Could not verify exact restored bytes for {state['profile_id']}.",
                    )
                )
    return all_verified, warnings


def _rollback_native_pair_target(
    root: Path,
    state: Mapping[str, Any],
) -> Tuple[bool, Optional[Dict[str, str]]]:
    target_path = Path(state["path"])
    rollback_temp = target_path.parent / (
        f".{state['profile_id']}.pair-rollback.{_utc_timestamp_for_filename()}.tmp"
    )
    for source, path, allow_missing in (
        (f"{state['profile_id']}_live_target", target_path, False),
        (f"{state['profile_id']}_rollback_temp", rollback_temp, True),
    ):
        warning = _native_pair_reparse_path_warning(
            root,
            path,
            source=source,
            allow_missing_components=allow_missing,
        )
        if warning is not None:
            return False, warning
    try:
        _write_temp_file(rollback_temp, bytes(state["backup_bytes"]))
        for source, path in (
            (f"{state['profile_id']}_live_target", target_path),
            (f"{state['profile_id']}_rollback_temp", rollback_temp),
        ):
            warning = _native_pair_reparse_path_warning(
                root,
                path,
                source=source,
                allow_missing_components=False,
            )
            if warning is not None:
                raise OSError("rollback path safety changed")
        if hashlib.sha256(rollback_temp.read_bytes()).hexdigest() != state["sha256_before"]:
            raise OSError("rollback temp hash mismatch")
        os.replace(rollback_temp, target_path)
        if target_path.read_bytes() != state["backup_bytes"]:
            raise OSError("rollback readback mismatch")
        return True, None
    except Exception as exc:
        _cleanup_temp_file(rollback_temp)
        return False, _warning(
            "rollback",
            "rollback_failed",
            f"Could not restore {state['profile_id']} from its sealed pair backup ({type(exc).__name__}).",
        )


def _native_pair_apply_failure_after_mutation(
    *,
    root: Path,
    failure_code: str,
    target_states: List[Dict[str, Any]],
    replaced_states: List[Dict[str, Any]],
    backup_result: Mapping[str, Any],
    manifest_context: Mapping[str, Any],
    environmental_proof_before: Optional[Mapping[str, Any]] = None,
    environmental_proof_after: Optional[Mapping[str, Any]] = None,
    warnings: Optional[List[Dict[str, str]]] = None,
    recovery_incomplete: bool = False,
) -> Dict[str, Any]:
    targets_restored, rollback_warnings = _rollback_native_pair_targets(
        root,
        target_states,
        replaced_states,
    )
    rollback_succeeded = targets_restored and not recovery_incomplete
    return _native_pair_apply_result(
        status="failed_rolled_back" if rollback_succeeded else "rollback_failed",
        failure_code=failure_code,
        root=root,
        target_states=target_states,
        backup_result=backup_result,
        manifest_context=manifest_context,
        environmental_proof_before=environmental_proof_before,
        environmental_proof_after=environmental_proof_after,
        live_mutation_started=True,
        rollback_attempted=True,
        rollback_succeeded=rollback_succeeded,
        warnings=list(warnings or []) + rollback_warnings,
    )


def _try_append_native_pair_audit_log(
    *,
    root: Path,
    target_states: Iterable[Mapping[str, Any]],
    manifest_context: Mapping[str, Any],
    environmental_proof_before: Mapping[str, Any],
    environmental_proof_after: Mapping[str, Any],
) -> Tuple[bool, Optional[Dict[str, str]]]:
    manifest = manifest_context.get("manifest") or {}
    line = {
        "utc_iso": _utc_now().isoformat().replace("+00:00", "Z"),
        "status": "applied",
        "emulator": CEMU_EMULATOR_ID,
        "apply_schema_version": NATIVE_PAIR_APPLY_SCHEMA_VERSION,
        "generated_by": NATIVE_PAIR_APPLY_HELPER_ID,
        "transaction_id": manifest.get("transaction_id"),
        "backup_manifest_relative_path": manifest_context.get("manifest_relative_path"),
        "backup_manifest_sha256": manifest_context.get("manifest_sha256"),
        "environmental_proof_hash_before": environmental_proof_before.get("proof_hash"),
        "environmental_proof_hash_after": environmental_proof_after.get("proof_hash"),
        "setup_transaction_authorized": True,
        "settings_xml_targeted": False,
        "targets": [
            {
                "player": state.get("player"),
                "controller_index": state.get("controller_index"),
                "profile_id": state.get("profile_id"),
                "profile_type": state.get("profile_type"),
                "target_relative_path": state.get("relative_path"),
                "action": state.get("action"),
                "sha256_before": state.get("sha256_before"),
                "proposed_sha256": state.get("proposed_sha256"),
                "sha256_after": state.get("sha256_after"),
            }
            for state in target_states
        ],
    }
    audit_candidate = root / APPLY_AUDIT_LOG_RELATIVE
    audit_reparse_warning = _native_pair_reparse_path_warning(
        root,
        audit_candidate,
        source="pair_audit_log",
        allow_missing_components=True,
    )
    if audit_reparse_warning is not None:
        return False, audit_reparse_warning
    try:
        audit_path = audit_candidate.resolve()
        audit_path.relative_to(root)
        audit_path.parent.mkdir(parents=True, exist_ok=True)
        audit_reparse_warning = _native_pair_reparse_path_warning(
            root,
            audit_candidate,
            source="pair_audit_log",
            allow_missing_components=True,
        )
        if audit_reparse_warning is not None:
            return False, audit_reparse_warning
        audit_existed = audit_path.is_file()
        original_size = audit_path.stat().st_size if audit_existed else 0
    except Exception as exc:
        return False, _warning(
            "audit_log",
            "audit_log_cleanup_failed",
            f"Could not establish the Cemu pair audit checkpoint ({type(exc).__name__}); recovery is required.",
        )
    try:
        with audit_path.open("a", encoding="utf-8") as audit_file:
            audit_file.write(json.dumps(line, sort_keys=True, separators=(",", ":")) + "\n")
            _sync_native_pair_audit_file(audit_file)
        return True, None
    except Exception as exc:
        cleanup_succeeded = False
        try:
            cleanup_reparse_warning = _native_pair_reparse_path_warning(
                root,
                audit_candidate,
                source="pair_audit_log",
                allow_missing_components=True,
            )
            if cleanup_reparse_warning is not None:
                raise OSError("audit path safety changed")
            if audit_path.is_file():
                with audit_path.open("r+b") as audit_file:
                    audit_file.truncate(original_size)
                    _sync_native_pair_audit_file(audit_file)
                if audit_existed:
                    cleanup_succeeded = audit_path.stat().st_size == original_size
                else:
                    audit_path.unlink()
                    cleanup_succeeded = not audit_path.exists()
            else:
                cleanup_succeeded = not audit_existed and original_size == 0
        except Exception:
            cleanup_succeeded = False
        if not cleanup_succeeded:
            return False, _warning(
                "audit_log",
                "audit_log_cleanup_failed",
                "The Cemu pair audit append failed and its starting bytes could not be restored; recovery is required.",
            )
        return False, _warning(
            "audit_log",
            "audit_log_failed",
            f"Could not durably append the Cemu pair audit record ({type(exc).__name__}).",
        )


def _sync_native_pair_audit_file(audit_file: Any) -> None:
    audit_file.flush()
    os.fsync(audit_file.fileno())


def _native_pair_public_target(state: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "player": state.get("player"),
        "controller_index": state.get("controller_index"),
        "profile_id": state.get("profile_id"),
        "profile_type": state.get("profile_type"),
        "target_relative_path": state.get("relative_path"),
        "action": state.get("action"),
        "sha256_before": state.get("sha256_before"),
        "proposed_sha256": state.get("proposed_sha256"),
        "sha256_after": state.get("sha256_after"),
        "bytes_written": len(state.get("proposed_bytes") or b"") if state.get("replaced") else 0,
        "temp_relative_path": state.get("temp_relative_path"),
        "staged": state.get("staged") is True,
        "stage_verified": state.get("stage_verified") is True,
        "replaced": state.get("replaced") is True,
        "readback_verified": state.get("readback_verified") is True,
        "rollback_attempted": state.get("rollback_attempted") is True,
        "rollback_verified": state.get("rollback_verified") is True,
    }


def _native_pair_apply_result(
    *,
    status: str,
    root: Path,
    failure_code: Optional[str] = None,
    target_states: Optional[Iterable[Mapping[str, Any]]] = None,
    backup_result: Optional[Mapping[str, Any]] = None,
    manifest_context: Optional[Mapping[str, Any]] = None,
    environmental_proof_before: Optional[Mapping[str, Any]] = None,
    environmental_proof_after: Optional[Mapping[str, Any]] = None,
    apply_succeeded: bool = False,
    live_mutation_started: bool = False,
    audit_log_written: bool = False,
    rollback_attempted: bool = False,
    rollback_succeeded: Optional[bool] = None,
    warnings: Optional[Iterable[Mapping[str, str]]] = None,
) -> Dict[str, Any]:
    del root  # Pair results intentionally expose relative paths only.
    backup = backup_result or {}
    manifest = manifest_context or {}
    return {
        "status": status,
        "failure_code": failure_code,
        "emulator": CEMU_EMULATOR_ID,
        "pair_schema": CEMU_NATIVE_PROFILE_PAIR_SCHEMA,
        "apply_schema_version": NATIVE_PAIR_APPLY_SCHEMA_VERSION,
        "generated_by": NATIVE_PAIR_APPLY_HELPER_ID,
        "apply_succeeded": apply_succeeded,
        "live_mutation_started": live_mutation_started,
        "transaction_id": (manifest.get("manifest") or {}).get("transaction_id"),
        "backup": {
            "status": _native_pair_safe_status_token(backup.get("status")),
            "pair_digest": (manifest.get("manifest") or {}).get("pair_digest"),
            "transaction_relative_path": (manifest.get("manifest") or {}).get(
                "transaction_relative_path"
            ),
            "manifest_relative_path": manifest.get("manifest_relative_path"),
            "manifest_sha256": manifest.get("manifest_sha256"),
        },
        "environmental_proof_before": _native_pair_environmental_proof_result_block(
            environmental_proof_before
        ),
        "environmental_proof_after": _native_pair_environmental_proof_result_block(
            environmental_proof_after
        ),
        "targets": [_native_pair_public_target(state) for state in target_states or []],
        "audit_log_relative_path": APPLY_AUDIT_LOG_RELATIVE.as_posix(),
        "audit_log_written": audit_log_written,
        "rollback_attempted": rollback_attempted,
        "rollback_succeeded": rollback_succeeded,
        "recovery_required": status == "rollback_failed",
        "settings_xml_targeted": False,
        "warnings": [_normalize_warning(warning) for warning in warnings or []],
        "safety": {
            "setup_transaction_authorization_required": True,
            "server_resolved_targets_only": True,
            "stages_all_changed_profiles_before_replace": True,
            "exact_pair_readback_required": True,
            "rollback_all_replaced_targets_on_failure": True,
            "settings_xml_targeted": False,
            "relative_paths_only": True,
        },
        "provenance": {
            "generated_by": NATIVE_PAIR_APPLY_HELPER_ID,
            "preview_source": CEMU_NATIVE_PROFILE_PAIR_SCHEMA,
            "resolver_source": CEMU_NATIVE_PAIR_SCHEMA,
            "backup_source": NATIVE_PAIR_BACKUP_SCHEMA,
            "transaction_owner": "console_wizard_setup_transaction",
            "idempotency_owner": "console_wizard_setup_transaction",
            "live_write_scope": "cemu_native_controller_profile_pair_only",
        },
    }


def _native_pair_environmental_proof_result_block(
    proof: Optional[Mapping[str, Any]],
) -> Optional[Dict[str, Any]]:
    if proof is None:
        return None
    cemu_process = (proof.get("discovery_summary") or {}).get("cemu_process") or {}
    return {
        "proof_schema_version": proof.get("proof_schema_version"),
        "proof_hash_algorithm": proof.get("proof_hash_algorithm"),
        "proof_hash": proof.get("proof_hash"),
        "cemu_process_running": cemu_process.get("running"),
    }


def _native_pair_safe_status_token(value: Any) -> str:
    candidate = str(value or "unknown")
    if len(candidate) <= 64 and re.fullmatch(r"[a-z][a-z0-9_]*", candidate):
        return candidate
    return "invalid"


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


def _rollback_target_bytes(target_path: Path, original_bytes: bytes) -> Tuple[bool, Optional[Dict[str, str]]]:
    rollback_temp = target_path.parent / f"{target_path.name}.rollback.tmp.{_utc_timestamp_for_filename()}"
    try:
        _write_temp_file(rollback_temp, original_bytes)
        os.replace(rollback_temp, target_path)
        if target_path.read_bytes() != original_bytes:
            raise OSError("rollback readback did not match the original bytes")
        return True, None
    except Exception as exc:
        _cleanup_temp_file(rollback_temp)
        return False, _warning(
            "rollback",
            "rollback_failed",
            f"Could not restore original Cemu bytes after transaction failure: {type(exc).__name__}: {exc}",
        )


def _prepare_settings_cleanup(root: Path, target_path: Path) -> Dict[str, Any]:
    settings_path = (target_path.parent.parent / "settings.xml").resolve()
    settings_relative_path = _relative_path_or_none(root, settings_path)
    result: Dict[str, Any] = {
        "status": "not_needed",
        "changed": False,
        "settings_path": settings_path,
        "settings_relative_path": settings_relative_path,
        "removed_nodes": 0,
        "warnings": [],
    }
    if settings_relative_path is None or not settings_path.is_file():
        return result

    try:
        original_bytes = settings_path.read_bytes()
        ET.fromstring(original_bytes)
    except Exception as exc:
        result.update(
            status="failed",
            warnings=[
                _warning(
                    "settings_cleanup",
                    "settings_xml_invalid",
                    f"Cemu settings.xml could not be verified before migration cleanup: {type(exc).__name__}: {exc}",
                )
            ],
        )
        return result

    proposed_bytes = original_bytes
    removed_nodes = 0
    patterns = (
        rb"<cemu_preview\b[^>]*>.*?wizard_snapshot_mapping.*?</cemu_preview\s*>",
        rb"<(controller\d+)\b[^>]*>.*?cemu_controller_profile_live_intent.*?</\1\s*>",
    )
    for pattern in patterns:
        proposed_bytes, removed = re.subn(
            pattern,
            b"",
            proposed_bytes,
            flags=re.IGNORECASE | re.DOTALL,
        )
        removed_nodes += removed

    if proposed_bytes == original_bytes:
        return result

    try:
        ET.fromstring(proposed_bytes)
    except Exception as exc:
        result.update(
            status="failed",
            warnings=[
                _warning(
                    "settings_cleanup",
                    "settings_cleanup_invalid_xml",
                    f"Removing legacy Wizard nodes would invalidate settings.xml: {type(exc).__name__}: {exc}",
                )
            ],
        )
        return result

    original_sha256 = hashlib.sha256(original_bytes).hexdigest()
    proposed_sha256 = hashlib.sha256(proposed_bytes).hexdigest()
    timestamp = _utc_timestamp_for_filename()
    backup_dir = (
        root
        / ".aa"
        / "backups"
        / "cemu-settings-migration"
        / _utc_now().strftime("%Y%m%d")
    ).resolve()
    backup_root = (root / ".aa" / "backups" / "cemu-settings-migration").resolve()
    try:
        backup_dir.relative_to(backup_root)
        backup_dir.mkdir(parents=True, exist_ok=True)
        artifact_base = f"{timestamp}-{original_sha256[:12]}-migration"
        backup_path = backup_dir / f"{artifact_base}.bak"
        metadata_path = backup_dir / f"{artifact_base}.metadata.json"
        if backup_path.exists() or metadata_path.exists():
            raise FileExistsError("settings cleanup backup artifact already exists")
        metadata = {
            "backup_schema": "cemu_settings_cleanup_backup.v1",
            "original_relative_path": settings_relative_path,
            "backup_relative_path": _relative_path_or_none(root, backup_path),
            "sha256_before": original_sha256,
            "proposed_sha256": proposed_sha256,
            "removed_nodes": removed_nodes,
            "created_at": _utc_now().isoformat().replace("+00:00", "Z"),
            "generated_by": APPLY_HELPER_ID,
        }
        _write_temp_file(backup_path, original_bytes)
        try:
            _write_temp_file(
                metadata_path,
                (json.dumps(metadata, indent=2, sort_keys=True) + "\n").encode("utf-8"),
            )
        except Exception:
            _cleanup_temp_file(backup_path)
            raise
    except Exception as exc:
        if "backup_path" in locals():
            _cleanup_temp_file(backup_path)
        if "metadata_path" in locals():
            _cleanup_temp_file(metadata_path)
        result.update(
            status="failed",
            warnings=[
                _warning(
                    "settings_cleanup",
                    "settings_cleanup_backup_failed",
                    f"Could not create the all-or-nothing settings.xml migration backup: {type(exc).__name__}: {exc}",
                )
            ],
        )
        return result

    result.update(
        status="prepared",
        changed=True,
        original_bytes=original_bytes,
        proposed_bytes=proposed_bytes,
        sha256_before=original_sha256,
        proposed_sha256=proposed_sha256,
        removed_nodes=removed_nodes,
        backup_path=backup_path,
        backup_relative_path=_relative_path_or_none(root, backup_path),
        metadata_path=metadata_path,
        metadata_relative_path=_relative_path_or_none(root, metadata_path),
        replace_succeeded=False,
    )
    return result


def _apply_settings_cleanup(settings_cleanup: Dict[str, Any]) -> Optional[Dict[str, str]]:
    if settings_cleanup.get("changed") is not True:
        return None
    settings_path = Path(settings_cleanup["settings_path"])
    proposed_bytes = bytes(settings_cleanup["proposed_bytes"])
    temp_path = settings_path.parent / f"{settings_path.name}.tmp.{_utc_timestamp_for_filename()}"
    try:
        _write_temp_file(temp_path, proposed_bytes)
        os.replace(temp_path, settings_path)
        settings_cleanup["replace_succeeded"] = True
        readback = settings_path.read_bytes()
        if readback != proposed_bytes:
            raise OSError("settings.xml migration readback did not match proposed bytes")
        ET.fromstring(readback)
        settings_cleanup["sha256_after"] = hashlib.sha256(readback).hexdigest()
        settings_cleanup["status"] = "applied"
        return None
    except Exception as exc:
        _cleanup_temp_file(temp_path)
        settings_cleanup["status"] = "failed"
        return _warning(
            "settings_cleanup",
            "settings_cleanup_apply_failed",
            f"Legacy Wizard settings.xml cleanup failed: {type(exc).__name__}: {exc}",
        )


def _rollback_settings_cleanup(settings_cleanup: Mapping[str, Any]) -> Tuple[bool, Optional[Dict[str, str]]]:
    if settings_cleanup.get("changed") is not True or settings_cleanup.get("replace_succeeded") is not True:
        return True, None
    settings_path = Path(settings_cleanup["settings_path"])
    return _rollback_target_bytes(settings_path, bytes(settings_cleanup["original_bytes"]))


def _public_settings_cleanup(settings_cleanup: Optional[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    if settings_cleanup is None:
        return None
    return {
        "status": settings_cleanup.get("status"),
        "changed": settings_cleanup.get("changed") is True,
        "settings_relative_path": settings_cleanup.get("settings_relative_path"),
        "removed_nodes": int(settings_cleanup.get("removed_nodes") or 0),
        "sha256_before": settings_cleanup.get("sha256_before"),
        "sha256_after": settings_cleanup.get("sha256_after"),
        "proposed_sha256": settings_cleanup.get("proposed_sha256"),
        "backup_relative_path": settings_cleanup.get("backup_relative_path"),
        "metadata_relative_path": settings_cleanup.get("metadata_relative_path"),
        "replace_succeeded": settings_cleanup.get("replace_succeeded") is True,
    }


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
    settings_cleanup: Optional[Mapping[str, Any]] = None,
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
                settings_cleanup=settings_cleanup,
            ),
        )
        return True, None
    except Exception as exc:
        return False, _warning("audit_log", "audit_log_write_failed", f"Cemu Apply audit append failed: {type(exc).__name__}: {exc}")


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
    settings_cleanup: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    line = {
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
    if settings_cleanup and settings_cleanup.get("changed") is True:
        line["settings_cleanup"] = _public_settings_cleanup(settings_cleanup)
    return line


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
    rollback_attempted: bool = False,
    rollback_succeeded: bool = False,
    settings_cleanup: Optional[Mapping[str, Any]] = None,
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
        "rollback_attempted": rollback_attempted,
        "rollback_succeeded": rollback_succeeded,
        "settings_cleanup": _public_settings_cleanup(settings_cleanup),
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
        "creates_backups": True,
        "appends_audit_log": True,
        "mutates_xml": True,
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
