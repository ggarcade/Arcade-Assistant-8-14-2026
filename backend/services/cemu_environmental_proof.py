from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple, Union

from backend.services.cemu_controller_config import discover_cemu_controller_environment


PathValue = Union[str, Path]

PROOF_SCHEMA_VERSION = "cemu_environmental_proof.v1"
PROOF_HELPER_ID = "cemu_environmental_proof_v1"
PLUGIN_METADATA_LIMIT = 25
RELEVANT_TEXT_CONFIG_HASH_SIZE_CAP_BYTES = 67_108_864


def build_cemu_environmental_proof(
    drive_root: PathValue,
    *,
    additional_candidates: Optional[Iterable[PathValue]] = None,
    running_process_names: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Return a read-only proof package for the Cemu/LaunchBox environment.

    Slice 0B collects evidence only. It does not parse Cemu mappings, compute
    config diffs, create previews, create backups, apply changes, or restore
    files. Future write slices can use this proof hash to detect stale
    environmental assumptions before they touch controllerProfiles/*.xml.
    """

    root = Path(drive_root).resolve()
    discovery = discover_cemu_controller_environment(
        root,
        additional_candidates=additional_candidates,
        running_process_names=running_process_names,
    )
    discovery_summary = _build_discovery_summary(discovery)
    file_fingerprints = _fingerprint_relevant_files(root, discovery)
    plugin_proof = _build_plugin_metadata_proof(root, discovery)
    preflight = _build_preflight(discovery, file_fingerprints, plugin_proof)
    proof_hash = _build_stable_proof_hash(
        discovery_summary,
        file_fingerprints,
        plugin_proof,
        preflight,
    )

    return {
        "status": "proof_collected",
        "emulator": "cemu",
        "proof_schema_version": PROOF_SCHEMA_VERSION,
        "proof_hash_algorithm": "sha256",
        "proof_hash": proof_hash,
        "discovery_summary": discovery_summary,
        "file_fingerprints": file_fingerprints,
        "plugin_proof": plugin_proof,
        "preflight": preflight,
        "operator_rules": {
            "future_apply_requires_cemu_exe_dead": True,
            "future_restore_requires_cemu_exe_dead": True,
            "launchbox_or_bigbox_may_remain_open_if_idle": True,
            "no_visible_game_session_is_not_sufficient": True,
        },
        "safety": {
            "read_only": True,
            "reads_files": True,
            "writes_files": False,
            "creates_directories": False,
            "deletes_files": False,
            "creates_backups": False,
            "appends_audit_log": False,
            "mutates_cemu_config": False,
            "launches_cemu": False,
            "launches_launchbox": False,
            "loads_plugins": False,
            "executes_scripts": False,
            "uses_shell_true": False,
            "live_write_authority": "none",
        },
        "provenance": {
            "generated_by": PROOF_HELPER_ID,
            "discovery_source": "cemu_launchbox_environment_discovery_v1",
            "proof_scope": "read_only_environmental_hash_preflight",
            "relevant_text_config_hash_size_cap_bytes": RELEVANT_TEXT_CONFIG_HASH_SIZE_CAP_BYTES,
            "plugin_modified_timestamp_is_intentionally_included": True,
            "plugin_modified_timestamp_reason": (
                "Plugin DLL contents are not content-hashed, but path/name/size/mtime "
                "metadata intentionally invalidates the proof hash when plugin state changes."
            ),
            "stable_hash_excludes": [
                "wall_clock_time",
                "absolute_creation_time",
            ],
            "live_write_authority": "none",
        },
    }


def _build_discovery_summary(discovery: Mapping[str, Any]) -> Dict[str, Any]:
    settings_xml = discovery.get("settings_xml") or {}
    controller_profiles = discovery.get("controller_profiles") or {}
    game_profiles = discovery.get("game_profiles") or {}
    launchbox = discovery.get("launchbox") or {}

    controller_profile_xml_files = controller_profiles.get("xml_files") or []
    game_profile_ini_files = game_profiles.get("ini_files") or []
    cemu_process = discovery.get("cemu_process") or {}
    selected_launchbox_entry = launchbox.get("selected_cemu_emulator")
    conflict_vectors = [
        {
            "id": str(vector.get("id")),
            "present": bool(vector.get("present")),
            "reason": str(vector.get("reason")),
        }
        for vector in discovery.get("conflict_vectors") or []
    ]

    return {
        "cemu_root": discovery.get("resolved_cemu_root"),
        "cemu_root_relative": discovery.get("resolved_cemu_root_relative"),
        "cemu_executable_candidates": _executable_candidate_summary(
            discovery.get("executable_candidates") or []
        ),
        "cemu_process": {
            "running": cemu_process.get("running"),
            "detection_source": cemu_process.get("detection_source"),
            "operator_rule": cemu_process.get("operator_rule"),
        },
        "settings_xml_present": bool(settings_xml.get("exists")),
        "controller_profiles_present": bool((controller_profiles.get("directory") or {}).get("exists")),
        "controller_profile_xml_count": len(controller_profile_xml_files),
        "game_profiles_present": bool((game_profiles.get("directory") or {}).get("exists")),
        "game_profile_ini_count": len(game_profile_ini_files),
        "launchbox_cemu_metadata_present": selected_launchbox_entry is not None,
        "launchbox_path_resolution": launchbox.get("path_resolution"),
        "conflict_vectors": conflict_vectors,
    }


def _executable_candidate_summary(candidates: Iterable[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    return [
        {
            "path": candidate.get("path"),
            "relative_path": candidate.get("relative_path"),
            "exists": bool(candidate.get("exists")),
            "is_file": bool(candidate.get("is_file")),
            "looks_like_cemu_exe": bool(candidate.get("looks_like_cemu_exe")),
            "source": candidate.get("source"),
        }
        for candidate in candidates
    ]


def _fingerprint_relevant_files(
    root: Path,
    discovery: Mapping[str, Any],
) -> List[Dict[str, Any]]:
    fingerprints: List[Dict[str, Any]] = []
    settings_xml = discovery.get("settings_xml") or {}
    controller_profiles = discovery.get("controller_profiles") or {}
    game_profiles = discovery.get("game_profiles") or {}
    launchbox = discovery.get("launchbox") or {}

    fingerprints.append(_fingerprint_file_summary(root, "cemu_settings_xml", settings_xml))

    for profile_summary in controller_profiles.get("xml_files") or []:
        fingerprints.append(
            _fingerprint_file_summary(root, "cemu_controller_profile_xml", profile_summary)
        )

    for game_profile_summary in game_profiles.get("ini_files") or []:
        fingerprints.append(_fingerprint_file_summary(root, "cemu_game_profile_ini", game_profile_summary))

    fingerprints.append(
        _fingerprint_file_summary(root, "launchbox_emulators_xml", launchbox.get("emulators_xml") or {})
    )
    fingerprints.append(
        _fingerprint_file_summary(
            root,
            "launchbox_wii_u_platform_xml",
            launchbox.get("wii_u_platform_xml") or {},
        )
    )
    fingerprints.append(
        _fingerprint_file_summary(root, "launchbox_launchbox_xml", launchbox.get("launchbox_xml") or {})
    )

    return fingerprints


def _fingerprint_file_summary(
    root: Path,
    logical_role: str,
    file_summary: Mapping[str, Any],
) -> Dict[str, Any]:
    raw_path = file_summary.get("path")
    if not raw_path:
        return {
            "logical_role": logical_role,
            "path": None,
            "relative_path": None,
            "exists": False,
            "size_bytes": None,
            "sha256": None,
            "read_error": "No path was available from Cemu discovery.",
            "hash_size_cap_bytes": RELEVANT_TEXT_CONFIG_HASH_SIZE_CAP_BYTES,
            "hash_skipped_reason": "missing_path",
            "resolved_under_drive_root": False,
        }

    path = Path(str(raw_path)).resolve()
    under_root = _path_is_under(root, path)
    result = {
        "logical_role": logical_role,
        "path": str(path),
        "relative_path": _relative_path_text(root, path),
        "exists": path.exists(),
        "size_bytes": None,
        "sha256": None,
        "read_error": None,
        "hash_size_cap_bytes": RELEVANT_TEXT_CONFIG_HASH_SIZE_CAP_BYTES,
        "hash_skipped_reason": None,
        "resolved_under_drive_root": under_root,
    }

    if not under_root:
        result["read_error"] = "Refused to read because the path is outside drive_root."
        result["hash_skipped_reason"] = "outside_drive_root"
        return result
    if not path.exists():
        return result
    if not path.is_file():
        result["read_error"] = "Refused to read because the path is not a file."
        result["hash_skipped_reason"] = "not_a_file"
        return result

    try:
        stat_result = path.stat()
    except OSError as exc:
        result["read_error"] = f"Could not stat file before hashing: {type(exc).__name__}: {exc}"
        result["hash_skipped_reason"] = "stat_error"
        return result

    result["size_bytes"] = stat_result.st_size
    if stat_result.st_size > RELEVANT_TEXT_CONFIG_HASH_SIZE_CAP_BYTES:
        result["read_error"] = (
            "Refused to hash file because it exceeds the "
            f"{RELEVANT_TEXT_CONFIG_HASH_SIZE_CAP_BYTES} byte proof-collection size cap."
        )
        result["hash_skipped_reason"] = "size_cap_exceeded"
        return result

    try:
        file_bytes = path.read_bytes()
    except OSError as exc:
        result["read_error"] = f"Could not read file bytes: {type(exc).__name__}: {exc}"
        result["hash_skipped_reason"] = "read_error"
        return result

    result["sha256"] = hashlib.sha256(file_bytes).hexdigest()
    return result


def _build_plugin_metadata_proof(
    root: Path,
    discovery: Mapping[str, Any],
) -> Dict[str, Any]:
    launchbox = discovery.get("launchbox") or {}
    plugin_summary = launchbox.get("plugins") or {}
    dll_files = plugin_summary.get("dll_files") or []
    capped_files = dll_files[:PLUGIN_METADATA_LIMIT]
    file_metadata = [
        _plugin_file_metadata(root, plugin_file)
        for plugin_file in capped_files
    ]
    metadata_fingerprint = _stable_sha256(
        {
            "total_count": len(dll_files),
            "cap": PLUGIN_METADATA_LIMIT,
            "files": file_metadata,
        }
    )

    return {
        "content_hashed": False,
        "metadata_only": True,
        "count": len(dll_files),
        "cap": PLUGIN_METADATA_LIMIT,
        "returned_count": len(file_metadata),
        "files": file_metadata,
        "metadata_fingerprint_algorithm": "sha256",
        "metadata_fingerprint": metadata_fingerprint,
    }


def _plugin_file_metadata(
    root: Path,
    plugin_file: Mapping[str, Any],
) -> Dict[str, Any]:
    raw_path = plugin_file.get("path")
    if not raw_path:
        return {
            "name": None,
            "path": None,
            "relative_path": None,
            "size_bytes": None,
            "modified_timestamp": None,
            "metadata_fingerprint": None,
            "read_error": "No plugin path was available from Cemu discovery.",
        }

    path = Path(str(raw_path)).resolve()
    result = {
        "name": path.name,
        "path": str(path),
        "relative_path": _relative_path_text(root, path),
        "size_bytes": None,
        "modified_timestamp": None,
        "metadata_fingerprint": None,
        "read_error": None,
    }
    if not _path_is_under(root, path):
        result["read_error"] = "Refused to stat plugin because it is outside drive_root."
        return result

    try:
        stat_result = path.stat()
    except OSError as exc:
        result["read_error"] = f"Could not stat plugin metadata: {type(exc).__name__}: {exc}"
        return result

    result["size_bytes"] = stat_result.st_size
    result["modified_timestamp"] = stat_result.st_mtime
    result["metadata_fingerprint"] = _stable_sha256(
        {
            "name": result["name"],
            "relative_path": result["relative_path"],
            "size_bytes": result["size_bytes"],
            "modified_timestamp": result["modified_timestamp"],
        }
    )
    return result


def _build_preflight(
    discovery: Mapping[str, Any],
    file_fingerprints: List[Mapping[str, Any]],
    plugin_proof: Mapping[str, Any],
) -> Dict[str, Any]:
    blockers = _preflight_blockers(discovery)
    warnings = _preflight_warnings(discovery, file_fingerprints, plugin_proof)
    return {
        "ready_for_future_preview": not blockers,
        "ready_for_future_apply": False,
        "blockers": blockers,
        "warnings": warnings,
        "notes": [
            "Slice 0B is evidence gathering only.",
            "Future Apply and Restore must still require Cemu.exe PID fully dead.",
            "A clean proof package does not grant live-write authority.",
        ],
    }


def _preflight_blockers(discovery: Mapping[str, Any]) -> List[Dict[str, str]]:
    blockers: List[Dict[str, str]] = []
    cemu_process = discovery.get("cemu_process") or {}
    settings_xml = discovery.get("settings_xml") or {}
    controller_profiles = discovery.get("controller_profiles") or {}
    launchbox = discovery.get("launchbox") or {}

    if discovery.get("resolved_cemu_root") is None:
        blockers.append(
            _preflight_item("cemu_root_missing", "Cemu root could not be resolved from discovery.")
        )
    if cemu_process.get("running") is True:
        blockers.append(
            _preflight_item("cemu_process_running", "Cemu.exe is running; future writes must wait for the PID to be fully dead.")
        )
    if cemu_process.get("running") is None:
        blockers.append(
            _preflight_item("cemu_process_unknown", "Cemu.exe running state is unknown.")
        )
    if not settings_xml.get("exists"):
        blockers.append(
            _preflight_item("settings_xml_missing", "Cemu settings.xml is missing; future profile selection proof may depend on it.")
        )
    if not (controller_profiles.get("directory") or {}).get("exists"):
        blockers.append(
            _preflight_item("controller_profiles_missing", "Cemu controllerProfiles directory is missing.")
        )
    elif not controller_profiles.get("xml_files"):
        blockers.append(
            _preflight_item("controller_profiles_empty", "Cemu controllerProfiles directory has no XML profiles.")
        )
    if launchbox.get("selected_cemu_emulator") is None:
        blockers.append(
            _preflight_item("launchbox_cemu_metadata_missing", "LaunchBox Cemu emulator metadata was not found.")
        )

    return blockers


def _preflight_warnings(
    discovery: Mapping[str, Any],
    file_fingerprints: List[Mapping[str, Any]],
    plugin_proof: Mapping[str, Any],
) -> List[Dict[str, str]]:
    warnings: List[Dict[str, str]] = []
    game_profiles = discovery.get("game_profiles") or {}
    launchbox = discovery.get("launchbox") or {}

    if not (game_profiles.get("directory") or {}).get("exists"):
        warnings.append(_preflight_item("game_profiles_missing", "Cemu gameProfiles directory is missing."))
    elif not game_profiles.get("ini_files"):
        warnings.append(_preflight_item("game_profiles_empty", "Cemu gameProfiles directory has no INI files."))

    for vector in discovery.get("conflict_vectors") or []:
        if vector.get("present"):
            warnings.append(
                _preflight_item(
                    f"conflict_vector:{vector.get('id')}",
                    str(vector.get("reason")),
                )
            )

    path_resolution = launchbox.get("path_resolution") or {}
    if path_resolution.get("uses_relative_parent_paths") or not path_resolution.get("resolves_cleanly", True):
        warnings.append(
            _preflight_item(
                "launchbox_path_resolution",
                "LaunchBox Cemu paths use relative parent segments or did not resolve cleanly.",
            )
        )

    for fingerprint in file_fingerprints:
        if fingerprint.get("hash_skipped_reason") == "size_cap_exceeded":
            warnings.append(
                _preflight_item(
                    f"oversized_file:{fingerprint.get('logical_role')}",
                    str(fingerprint.get("read_error")),
                )
            )
        elif fingerprint.get("read_error"):
            warnings.append(
                _preflight_item(
                    f"unreadable_file:{fingerprint.get('logical_role')}",
                    str(fingerprint.get("read_error")),
                )
            )

    if plugin_proof.get("count", 0) > 0:
        warnings.append(
            _preflight_item(
                "plugin_dlls_present",
                "LaunchBox plugin DLLs are present; proof records metadata only and does not load plugin content.",
            )
        )
    if plugin_proof.get("count", 0) > plugin_proof.get("returned_count", 0):
        warnings.append(
            _preflight_item(
                "plugin_list_capped",
                "LaunchBox plugin DLL metadata list was capped for bounded proof collection.",
            )
        )

    return warnings


def _preflight_item(item_id: str, reason: str) -> Dict[str, str]:
    return {
        "id": item_id,
        "reason": reason,
    }


def _build_stable_proof_hash(
    discovery_summary: Mapping[str, Any],
    file_fingerprints: List[Mapping[str, Any]],
    plugin_proof: Mapping[str, Any],
    preflight: Mapping[str, Any],
) -> str:
    stable_input = {
        "proof_schema_version": PROOF_SCHEMA_VERSION,
        "discovery_summary": {
            "cemu_root": discovery_summary.get("cemu_root"),
            "cemu_root_relative": discovery_summary.get("cemu_root_relative"),
            "cemu_process": discovery_summary.get("cemu_process"),
            "settings_xml_present": discovery_summary.get("settings_xml_present"),
            "controller_profiles_present": discovery_summary.get("controller_profiles_present"),
            "controller_profile_xml_count": discovery_summary.get("controller_profile_xml_count"),
            "game_profiles_present": discovery_summary.get("game_profiles_present"),
            "game_profile_ini_count": discovery_summary.get("game_profile_ini_count"),
            "launchbox_cemu_metadata_present": discovery_summary.get("launchbox_cemu_metadata_present"),
            "conflict_vectors": discovery_summary.get("conflict_vectors"),
        },
        "file_fingerprints": [
            _stable_fingerprint_fields(fingerprint)
            for fingerprint in file_fingerprints
        ],
        "plugin_metadata_fingerprint": plugin_proof.get("metadata_fingerprint"),
        "preflight": {
            "blocker_ids": [item.get("id") for item in preflight.get("blockers") or []],
            "warning_ids": [item.get("id") for item in preflight.get("warnings") or []],
        },
    }
    return _stable_sha256(stable_input)


def _stable_fingerprint_fields(fingerprint: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "logical_role": fingerprint.get("logical_role"),
        "path": fingerprint.get("path"),
        "relative_path": fingerprint.get("relative_path"),
        "exists": fingerprint.get("exists"),
        "size_bytes": fingerprint.get("size_bytes"),
        "sha256": fingerprint.get("sha256"),
        "read_error": fingerprint.get("read_error"),
        "hash_size_cap_bytes": fingerprint.get("hash_size_cap_bytes"),
        "hash_skipped_reason": fingerprint.get("hash_skipped_reason"),
        "resolved_under_drive_root": fingerprint.get("resolved_under_drive_root"),
    }


def _stable_sha256(value: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _path_is_under(root: Path, path: Path) -> bool:
    return _relative_path_text(root, path) is not None


def _relative_path_text(root: Path, path: Path) -> Optional[str]:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return None
