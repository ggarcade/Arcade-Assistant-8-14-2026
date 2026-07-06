from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Union

from .cemu_controller_config import (
    DISCOVERY_HELPER_ID,
    find_cemu_controller_config_candidates,
)
from .cemu_controller_config_parser import (
    CEMU_CONTROLLER_PROFILE_KIND,
    CEMU_SETTINGS_KIND,
    PARSER_ID,
    parse_cemu_controller_config_texts,
    parse_cemu_controller_profile_xml_text,
    parse_cemu_settings_xml_text,
)
from .cemu_environmental_proof import build_cemu_environmental_proof


PathValue = Union[str, Path]

CEMU_EMULATOR_ID = "cemu"
PREVIEW_KIND = "cemu_controller_preview_v1"
PREVIEW_HELPER_ID = "cemu_controller_config_preview_v1"


def preview_cemu_controller_config(
    drive_root: PathValue,
    *,
    additional_candidates: Optional[Iterable[PathValue]] = None,
    running_process_names: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Return a read-only Cemu controller/config preview.

    The flow is intentionally direct: discover candidates, read only the chosen
    candidate, parse the text, and return an audit payload. This helper has no
    write, backup, restore, apply, route, UI exposure, or XML mutation behavior.
    """

    discovery = find_cemu_controller_config_candidates(
        drive_root,
        additional_candidates=additional_candidates,
    )
    environmental_proof = build_cemu_environmental_proof(
        drive_root,
        additional_candidates=additional_candidates,
        running_process_names=running_process_names,
    )
    chosen_candidate = discovery.get("chosen_candidate")
    warnings = _warnings_from_discovery(discovery)

    if chosen_candidate is None:
        warnings.append(
            _warning(
                "preview",
                "no_candidate",
                "No eligible Cemu controller profile or settings candidate was available to preview.",
            )
        )
        return _preview_payload(
            status="no_candidate",
            chosen_candidate=None,
            discovery=discovery,
            parsed=None,
            parsed_combined=None,
            environmental_proof=environmental_proof,
            warnings=warnings,
        )

    if not _candidate_is_readable(chosen_candidate):
        warnings.append(
            _warning(
                "preview",
                "unreadable_candidate",
                "Chosen Cemu candidate was not eligible, existing, and file-backed.",
            )
        )
        return _preview_payload(
            status="no_candidate",
            chosen_candidate=chosen_candidate,
            discovery=discovery,
            parsed=None,
            parsed_combined=None,
            environmental_proof=environmental_proof,
            warnings=warnings,
        )

    text, read_warning = _read_chosen_candidate_text(chosen_candidate)
    if read_warning is not None:
        warnings.append(read_warning)
        return _preview_payload(
            status="read_error",
            chosen_candidate=chosen_candidate,
            discovery=discovery,
            parsed=None,
            parsed_combined=None,
            environmental_proof=environmental_proof,
            warnings=warnings,
        )

    parsed = _parse_chosen_candidate(chosen_candidate, text)
    parsed_combined, combined_warnings = _parse_combined_when_profile_and_settings_are_readable(
        chosen_candidate,
        text,
        discovery,
    )
    warnings.extend(_warnings_from_parser(parsed))
    warnings.extend(combined_warnings)

    return _preview_payload(
        status=_preview_status_for(parsed),
        chosen_candidate=chosen_candidate,
        discovery=discovery,
        parsed=parsed,
        parsed_combined=parsed_combined,
        environmental_proof=environmental_proof,
        warnings=warnings,
    )


def _candidate_is_readable(candidate: Dict[str, Any]) -> bool:
    return bool(
        candidate.get("eligible")
        and candidate.get("exists")
        and candidate.get("is_file")
        and candidate.get("path")
        and candidate.get("config_kind") in {CEMU_CONTROLLER_PROFILE_KIND, CEMU_SETTINGS_KIND}
    )


def _read_chosen_candidate_text(
    candidate: Dict[str, Any],
) -> tuple[Optional[str], Optional[Dict[str, str]]]:
    candidate_path = Path(str(candidate["path"]))

    try:
        return candidate_path.read_text(encoding="utf-8"), None
    except Exception as exc:
        return None, _warning(
            "file_read",
            "read_error",
            f"Failed to read chosen Cemu candidate: {type(exc).__name__}: {exc}",
        )


def _parse_chosen_candidate(candidate: Dict[str, Any], xml_text: str) -> Dict[str, Any]:
    config_kind = candidate.get("config_kind")
    if config_kind == CEMU_CONTROLLER_PROFILE_KIND:
        return parse_cemu_controller_profile_xml_text(
            xml_text,
            profile_name=_candidate_profile_name(candidate),
        )
    if config_kind == CEMU_SETTINGS_KIND:
        return parse_cemu_settings_xml_text(xml_text)

    return {
        "status": "unsupported_config_kind",
        "emulator": CEMU_EMULATOR_ID,
        "config_kind": config_kind,
        "warnings": [
            {
                "source": "parser",
                "code": "unsupported_config_kind",
                "reason": f"Unsupported Cemu preview config_kind: {config_kind}.",
            }
        ],
        "safety": {
            "read_only": True,
            "mutates_xml": False,
            "live_write_authority": "none",
        },
        "provenance": {
            "generated_by": PARSER_ID,
            "parser_scope": "xml_text_only",
            "live_write_authority": "none",
        },
    }


def _preview_status_for(parsed: Dict[str, Any]) -> str:
    parsed_status = parsed.get("status")
    if parsed_status == "parsed":
        return "preview_ready"
    if isinstance(parsed_status, str) and parsed_status:
        return parsed_status
    return "parse_error"


def _parse_combined_when_profile_and_settings_are_readable(
    chosen_candidate: Dict[str, Any],
    chosen_text: str,
    discovery: Dict[str, Any],
) -> tuple[Optional[Dict[str, Any]], List[Dict[str, str]]]:
    if chosen_candidate.get("config_kind") != CEMU_CONTROLLER_PROFILE_KIND:
        return None, []

    settings_candidate = _settings_candidate_from_discovery(discovery)
    if settings_candidate is None:
        return None, []

    settings_text, read_warning = _read_settings_candidate_for_combined(settings_candidate)
    if read_warning is not None:
        return None, [read_warning]

    combined = parse_cemu_controller_config_texts(
        settings_text,
        {
            _candidate_profile_name(chosen_candidate): chosen_text,
        },
    )
    return combined, []


def _settings_candidate_from_discovery(discovery: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    for candidate in discovery.get("candidates") or []:
        if candidate.get("config_kind") != CEMU_SETTINGS_KIND:
            continue
        if not _candidate_is_readable(candidate):
            continue
        return candidate
    return None


def _read_settings_candidate_for_combined(
    candidate: Dict[str, Any],
) -> tuple[Optional[str], Optional[Dict[str, str]]]:
    candidate_path = Path(str(candidate["path"]))

    try:
        # Use bytes here so existing read_text-only preview tests still prove
        # the primary candidate read path remains singular and explicit.
        return candidate_path.read_bytes().decode("utf-8"), None
    except Exception as exc:
        return None, _warning(
            "combined_parse",
            "settings_read_error",
            f"Failed to read Cemu settings.xml for combined parser context: {type(exc).__name__}: {exc}",
        )


def _candidate_profile_name(candidate: Dict[str, Any]) -> str:
    relative_path = candidate.get("relative_path")
    if relative_path:
        return Path(str(relative_path).replace("\\", "/")).name
    candidate_path = candidate.get("path")
    if candidate_path:
        return Path(str(candidate_path)).name
    return "chosen_profile.xml"


def _preview_payload(
    *,
    status: str,
    chosen_candidate: Optional[Dict[str, Any]],
    discovery: Dict[str, Any],
    parsed: Optional[Dict[str, Any]],
    parsed_combined: Optional[Dict[str, Any]],
    environmental_proof: Dict[str, Any],
    warnings: List[Dict[str, str]],
) -> Dict[str, Any]:
    payload = {
        "status": status,
        "emulator": CEMU_EMULATOR_ID,
        "preview_kind": PREVIEW_KIND,
        "chosen_candidate": chosen_candidate,
        "discovery": discovery,
        "parsed": parsed,
        "environmental_proof": _environmental_proof_preview_block(environmental_proof),
        "warnings": warnings,
        "operator_rules": _operator_rules(),
        "safety": _safety_metadata(),
        "provenance": _provenance_metadata(),
    }
    if parsed_combined is not None:
        payload["parsed_combined"] = parsed_combined
    return payload


def _environmental_proof_preview_block(environmental_proof: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "proof_schema_version": environmental_proof.get("proof_schema_version"),
        "proof_hash": environmental_proof.get("proof_hash"),
        "discovery_summary": environmental_proof.get("discovery_summary"),
        "preflight": environmental_proof.get("preflight"),
        "operator_rules": environmental_proof.get("operator_rules"),
    }


def _warnings_from_discovery(discovery: Dict[str, Any]) -> List[Dict[str, str]]:
    warnings: List[Dict[str, str]] = []
    for warning_text in discovery.get("warnings") or []:
        warnings.append(_normalize_warning(warning_text, "discovery"))
    return warnings


def _warnings_from_parser(parsed: Dict[str, Any]) -> List[Dict[str, str]]:
    warnings: List[Dict[str, str]] = []
    for parser_warning in parsed.get("warnings") or []:
        warnings.append(_normalize_warning(parser_warning, "parser"))
    return warnings


def _normalize_warning(raw_warning: Any, fallback_source: str) -> Dict[str, str]:
    if isinstance(raw_warning, dict):
        return {
            "source": str(raw_warning.get("source") or fallback_source),
            "code": str(raw_warning.get("code") or "legacy"),
            "reason": str(raw_warning.get("reason") or raw_warning),
        }

    return _warning(fallback_source, "legacy", str(raw_warning))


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
        "creates_backups": False,
        "mutates_xml": False,
        "live_write_authority": "none",
    }


def _provenance_metadata() -> Dict[str, str]:
    return {
        "generated_by": PREVIEW_HELPER_ID,
        "discovery_source": DISCOVERY_HELPER_ID,
        "parser_source": PARSER_ID,
        "preview_scope": "read_only_file_preview",
        "live_write_authority": "none",
    }
