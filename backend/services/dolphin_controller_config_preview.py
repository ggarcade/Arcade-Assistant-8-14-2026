from __future__ import annotations

import difflib
import hashlib
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple, Union

from .dolphin_controller_config import find_dolphin_controller_config_candidates
from .dolphin_controller_config_parser import parse_dolphin_controller_config_text
from .dolphin_controller_config_renderer import build_dolphin_controller_config_proposal


PathValue = Union[str, Path]

PREVIEW_HELPER_ID = "dolphin_controller_config_preview_v1"
PREVIEW_KIND = "dolphin_gcpadnew_preview_diff"
READ_BOUNDARY_ID = "slice_a_chosen_eligible_dolphin_gcpadnew_ini_only"
GCPADNEW_SUFFIX = "user/config/gcpadnew.ini"


def preview_dolphin_controller_config_changes(
    drive_root: PathValue,
    desired_bindings_by_section: Mapping[str, Mapping[str, Any]],
    *,
    additional_candidate_paths: Optional[Iterable[PathValue]] = None,
) -> Dict[str, Any]:
    """Return a read-only Dolphin GCPadNew.ini preview and diff.

    Slice D composes discovery, parsing, and proposal rendering. It reads only
    the eligible GCPadNew.ini chosen by Slice A after repeating the path safety
    checks locally. It has no apply, backup, route, or live-write authority.
    """

    root = Path(drive_root).resolve()
    discovery = find_dolphin_controller_config_candidates(
        root,
        additional_candidate_paths=additional_candidate_paths,
    )
    chosen_candidate = discovery.get("chosen_candidate")

    if not _candidate_is_readable_by_slice_d(chosen_candidate):
        return _preview_envelope(
            status="missing",
            available=False,
            discovery=discovery,
            chosen_candidate=chosen_candidate,
            source_file=_source_file_not_read(chosen_candidate),
            warnings=[
                {
                    "reason": (
                        "No existing eligible Slice A Dolphin GCPadNew.ini "
                        "candidate was available for preview."
                    )
                }
            ],
        )

    boundary_error, source_path = _resolve_allowed_source_path(root, chosen_candidate)
    if boundary_error:
        return _preview_envelope(
            status="invalid",
            available=False,
            discovery=discovery,
            chosen_candidate=chosen_candidate,
            source_file=_source_file_not_read(chosen_candidate),
            warnings=[{"reason": boundary_error}],
        )

    try:
        current_text = source_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        return _preview_envelope(
            status="unreadable",
            available=False,
            discovery=discovery,
            chosen_candidate=chosen_candidate,
            source_file=_source_file_read_attempted(root, source_path),
            warnings=[
                {
                    "reason": (
                        "The chosen Dolphin GCPadNew.ini could not be read "
                        f"for preview: {exc}"
                    )
                }
            ],
        )

    parsed_config = parse_dolphin_controller_config_text(current_text)
    proposal = build_dolphin_controller_config_proposal(
        parsed_config,
        desired_bindings_by_section,
    )

    if proposal.get("status") == "invalid":
        diff_result = _empty_diff(_relative_path_text(root, source_path))
        status = "invalid"
    else:
        diff_result = _unified_diff(
            current_text,
            str(proposal.get("proposed_text") or ""),
            _relative_path_text(root, source_path),
        )
        status = str(proposal.get("status") or "invalid")

    return _preview_envelope(
        status=status,
        available=True,
        discovery=discovery,
        chosen_candidate=chosen_candidate,
        source_file=_source_file_read(root, source_path, current_text),
        parse=_parse_summary(parsed_config),
        proposal=_proposal_summary(proposal),
        diff=diff_result,
        warnings=_combined_warnings(parsed_config, proposal),
    )


def _candidate_is_readable_by_slice_d(candidate: Any) -> bool:
    if not isinstance(candidate, Mapping):
        return False
    return (
        candidate.get("exists") is True
        and candidate.get("eligible_for_future_apply") is True
        and bool(candidate.get("absolute_path"))
    )


def _resolve_allowed_source_path(
    root: Path,
    chosen_candidate: Mapping[str, Any],
) -> Tuple[Optional[str], Path]:
    source_path = Path(str(chosen_candidate.get("absolute_path") or "")).resolve()

    try:
        source_path.relative_to(root)
    except ValueError:
        return "Rejected chosen Dolphin preview path because it resolves outside drive_root.", source_path

    normalized_path = _relative_path_text(root, source_path).casefold()
    if not normalized_path.endswith(GCPADNEW_SUFFIX):
        return (
            "Rejected chosen Dolphin preview path because Slice D may only read "
            "a User/Config/GCPadNew.ini file chosen by Slice A.",
            source_path,
        )

    return None, source_path


def _preview_envelope(
    *,
    status: str,
    available: bool,
    discovery: Mapping[str, Any],
    chosen_candidate: Any,
    source_file: Mapping[str, Any],
    parse: Optional[Mapping[str, Any]] = None,
    proposal: Optional[Mapping[str, Any]] = None,
    diff: Optional[Mapping[str, Any]] = None,
    warnings: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    return {
        "status": status,
        "available": available,
        "preview_kind": PREVIEW_KIND,
        "emulator": "dolphin",
        "config_type": "gcpadnew_ini",
        "chosen_path": discovery.get("chosen_path"),
        "chosen_candidate": chosen_candidate if isinstance(chosen_candidate, Mapping) else None,
        "source_file": dict(source_file),
        "discovery": _discovery_summary(discovery),
        "parse": dict(parse or _empty_parse_summary()),
        "proposal": dict(proposal or _empty_proposal_summary()),
        "diff": dict(diff or _empty_diff(None)),
        "warnings": list(warnings or []),
        "safety": _safety_metadata(reads_files=bool(source_file.get("read_attempted"))),
        "provenance": _provenance_metadata(),
    }


def _discovery_summary(discovery: Mapping[str, Any]) -> Dict[str, Any]:
    candidate_paths = discovery.get("candidate_paths")
    rejected_paths = discovery.get("rejected_paths")
    return {
        "status": discovery.get("status"),
        "candidate_count": len(candidate_paths) if isinstance(candidate_paths, list) else 0,
        "rejected_count": len(rejected_paths) if isinstance(rejected_paths, list) else 0,
    }


def _source_file_not_read(chosen_candidate: Any) -> Dict[str, Any]:
    path = None
    absolute_path = None
    if isinstance(chosen_candidate, Mapping):
        path = chosen_candidate.get("path")
        absolute_path = chosen_candidate.get("absolute_path")
    return {
        "read_attempted": False,
        "path": path,
        "absolute_path": absolute_path,
        "read_encoding": None,
        "character_count": 0,
        "line_count": 0,
        "content_sha256": None,
    }


def _source_file_read_attempted(root: Path, source_path: Path) -> Dict[str, Any]:
    return {
        "read_attempted": True,
        "path": _relative_path_text(root, source_path),
        "absolute_path": str(source_path),
        "read_encoding": "utf-8",
        "character_count": 0,
        "line_count": 0,
        "content_sha256": None,
    }


def _source_file_read(root: Path, source_path: Path, current_text: str) -> Dict[str, Any]:
    return {
        "read_attempted": True,
        "path": _relative_path_text(root, source_path),
        "absolute_path": str(source_path),
        "read_encoding": "utf-8",
        "character_count": len(current_text),
        "line_count": len(current_text.splitlines()),
        "content_sha256": hashlib.sha256(current_text.encode("utf-8")).hexdigest(),
    }


def _parse_summary(parsed_config: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "status": parsed_config.get("status"),
        "section_order": list(parsed_config.get("section_order") or []),
        "sections": dict(parsed_config.get("sections") or {}),
        "warnings": list(parsed_config.get("warnings") or []),
    }


def _empty_parse_summary() -> Dict[str, Any]:
    return {
        "status": None,
        "section_order": [],
        "sections": {},
        "warnings": [],
    }


def _proposal_summary(proposal: Mapping[str, Any]) -> Dict[str, Any]:
    changes = list(proposal.get("changes") or [])
    return {
        "status": proposal.get("status"),
        "proposed_text": str(proposal.get("proposed_text") or ""),
        "changes": changes,
        "change_summary": dict(proposal.get("change_summary") or _empty_change_summary()),
        "change_summary_text": _change_summary_text(changes),
        "warnings": list(proposal.get("warnings") or []),
    }


def _empty_proposal_summary() -> Dict[str, Any]:
    return {
        "status": None,
        "proposed_text": "",
        "changes": [],
        "change_summary": _empty_change_summary(),
        "change_summary_text": [],
        "warnings": [],
    }


def _empty_change_summary() -> Dict[str, Any]:
    return {
        "changed_sections": [],
        "changed_keys": [],
        "changed_key_count": 0,
    }


def _change_summary_text(changes: List[Dict[str, Any]]) -> List[str]:
    if not changes:
        return ["No Dolphin GCPadNew.ini binding changes are proposed."]

    lines: List[str] = []
    for change in changes:
        section = change.get("section")
        key = change.get("key")
        old_value = _display_value(change.get("old_value"))
        new_value = _display_value(change.get("new_value"))
        lines.append(f"{section} {key}: {old_value} -> {new_value}")
    return lines


def _display_value(value: Any) -> str:
    if value is None:
        return "(missing)"
    if value == "":
        return "(empty)"
    return str(value)


def _combined_warnings(
    parsed_config: Mapping[str, Any],
    proposal: Mapping[str, Any],
) -> List[Dict[str, Any]]:
    warnings: List[Dict[str, Any]] = []
    for warning in parsed_config.get("warnings") or []:
        if isinstance(warning, Mapping):
            warnings.append({"source": "parser", **dict(warning)})
    for warning in proposal.get("warnings") or []:
        if isinstance(warning, Mapping):
            warnings.append({**dict(warning), "source": "renderer"})
    return warnings


def _unified_diff(old_text: str, new_text: str, relative_path: str) -> Dict[str, Any]:
    diff_lines = list(
        difflib.unified_diff(
            old_text.splitlines(),
            new_text.splitlines(),
            fromfile=f"a/{relative_path}",
            tofile=f"b/{relative_path}",
            lineterm="",
        )
    )
    diff_text = "\n".join(diff_lines)
    if diff_text:
        diff_text += "\n"
    return {
        "format": "unified",
        "fromfile": f"a/{relative_path}",
        "tofile": f"b/{relative_path}",
        "text": diff_text,
        "line_count": len(diff_lines),
        "has_text_changes": bool(diff_text),
        "summary": {
            "added_lines": _count_changed_lines(diff_lines, "+", "+++"),
            "removed_lines": _count_changed_lines(diff_lines, "-", "---"),
        },
    }


def _empty_diff(relative_path: Optional[str]) -> Dict[str, Any]:
    fromfile = f"a/{relative_path}" if relative_path else None
    tofile = f"b/{relative_path}" if relative_path else None
    return {
        "format": "unified",
        "fromfile": fromfile,
        "tofile": tofile,
        "text": "",
        "line_count": 0,
        "has_text_changes": False,
        "summary": {
            "added_lines": 0,
            "removed_lines": 0,
        },
    }


def _count_changed_lines(diff_lines: List[str], prefix: str, header_prefix: str) -> int:
    return sum(
        1
        for line in diff_lines
        if line.startswith(prefix) and not line.startswith(header_prefix)
    )


def _safety_metadata(*, reads_files: bool) -> Dict[str, Any]:
    return {
        "read_only": True,
        "reads_files": reads_files,
        "allowed_read_boundary": READ_BOUNDARY_ID,
        "writes_files": False,
        "creates_directories": False,
        "creates_backups": False,
        "validates_live_written_config": False,
        "live_write_authority": "none",
        "safe_for_apply": False,
        "calls_emulator_adapters": False,
        "calls_generate_configs": False,
        "reads_chuck_controls_json": False,
        "references_controls_json": False,
        "expands_live_write_domain_ids": False,
        "byte_exact_reconstruction": False,
    }


def _provenance_metadata() -> Dict[str, Any]:
    return {
        "generated_by": PREVIEW_HELPER_ID,
        "source": "slice_a_chosen_dolphin_gcpadnew_ini",
        "access_mode": "read_only_preview",
        "composed_helpers": {
            "discovery": "dolphin_controller_config_discovery_v1",
            "parser": "dolphin_controller_config_parser_v1",
            "renderer": "dolphin_controller_config_renderer_v1",
        },
        "notes": [
            "Slice D previews Dolphin GCPadNew.ini changes only.",
            "The only permitted file read is the Slice A chosen eligible GCPadNew.ini.",
            "The proposed text is normalized by Slice C and is not byte-exact reconstruction.",
            "This helper has no write, backup, apply, route, adapter, or generation authority.",
        ],
    }


def _relative_path_text(root: Path, path: Path) -> str:
    return str(path.relative_to(root)).replace("\\", "/")
