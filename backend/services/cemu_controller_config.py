from __future__ import annotations

import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple, Union


PathValue = Union[str, Path]

CEMU_EMULATOR_ID = "cemu"
DISCOVERY_HELPER_ID = "cemu_controller_config_discovery_v1"
CEMU_ENVIRONMENT_DISCOVERY_ID = "cemu_launchbox_environment_discovery_v1"
CEMU_NATIVE_PAIR_SCHEMA = "cemu_native_controller_profile_pair.v1"
CEMU_NATIVE_PAIR_TYPES = {
    "controller0.xml": "Wii U GamePad",
    "controller1.xml": "Wii U Pro Controller",
}
CEMU_NATIVE_MAPPING_IDS = {
    str(mapping_id)
    for mapping_id in (*range(1, 11), *range(12, 26))
}


# Slice A is discovery only. These are deterministic, drive-root-relative Cemu
# controller/config candidates. Controller profile XML is preferred over
# settings.xml because future Cemu parser slices should start with the profile
# files before using global settings as context.
CEMU_INSTALL_ROOTS: Tuple[Path, ...] = (
    Path("LaunchBox") / "Emulators" / "Cemu",
    Path("LaunchBox") / "Emulators" / "cemu_1.26.2",
    Path("Emulators") / "Cemu",
    Path("Emulators") / "cemu_1.26.2",
)

CEMU_CONTROLLER_PROFILE_FILES: Tuple[Path, ...] = tuple(
    Path("controllerProfiles") / f"controller{index}.xml"
    for index in range(4)
)

CEMU_SETTINGS_FILE = Path("settings.xml")
CEMU_GAME_PROFILES_DIR = Path("gameProfiles")
LAUNCHBOX_WII_U_PLATFORM_FILE = Path("Data") / "Platforms" / "Nintendo Wii U.xml"
LAUNCHBOX_EMULATORS_FILE = Path("Data") / "Emulators.xml"
LAUNCHBOX_MASTER_FILE = Path("Data") / "LaunchBox.xml"
LAUNCHBOX_PLUGINS_DIR = Path("Plugins")
EXPECTED_LAUNCHBOX_CEMU_COMMAND = '-g "%romfile%" -f'

USER_PROFILE_PATH_MARKERS = {
    "~",
    "%appdata%",
    "%localappdata%",
    "%userprofile%",
    "appdata",
    "documents",
    "users",
}


def discover_cemu_controller_environment(
    drive_root: PathValue,
    *,
    additional_candidates: Optional[Iterable[PathValue]] = None,
    running_process_names: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Return read-only Cemu and LaunchBox controller environment metadata.

    Slice 0A is environmental discovery only. It reads known Cemu and
    LaunchBox metadata files, checks for Cemu process state, and reports
    warnings a future operator-gated Apply flow must honor. It does not write
    files, create directories, call adapters, call generation paths, or expose
    a route.
    """

    root = Path(drive_root).resolve()
    candidate_discovery = find_cemu_controller_config_candidates(
        root,
        additional_candidates=additional_candidates,
    )
    launchbox_root = (root / "LaunchBox").resolve()
    launchbox_metadata = _discover_launchbox_metadata(root, launchbox_root)
    executable_candidates = _discover_cemu_executable_candidates(
        root,
        launchbox_metadata,
    )
    resolved_cemu_root = _choose_resolved_cemu_root(
        root,
        executable_candidates,
        candidate_discovery,
        launchbox_metadata,
    )
    settings_xml = _settings_xml_summary(root, resolved_cemu_root)
    controller_profiles = _controller_profiles_summary(root, resolved_cemu_root)
    game_profiles = _game_profiles_summary(root, resolved_cemu_root)
    cemu_process = _cemu_process_summary(running_process_names)
    conflict_vectors = _conflict_vector_summary(launchbox_metadata)
    warnings = _environment_warnings(
        candidate_discovery=candidate_discovery,
        resolved_cemu_root=resolved_cemu_root,
        settings_xml=settings_xml,
        controller_profiles=controller_profiles,
        game_profiles=game_profiles,
        cemu_process=cemu_process,
        conflict_vectors=conflict_vectors,
        launchbox_metadata=launchbox_metadata,
    )

    return {
        "status": "found" if resolved_cemu_root else "missing",
        "emulator": CEMU_EMULATOR_ID,
        "drive_root": str(root),
        "resolved_cemu_root": str(resolved_cemu_root) if resolved_cemu_root else None,
        "resolved_cemu_root_relative": (
            _relative_path_text(root, resolved_cemu_root)
            if resolved_cemu_root
            else None
        ),
        "cemu_process": cemu_process,
        "executable_candidates": executable_candidates,
        "settings_xml": settings_xml,
        "controller_profiles": controller_profiles,
        "game_profiles": game_profiles,
        "launchbox": launchbox_metadata,
        "conflict_vectors": conflict_vectors,
        "controller_config_candidates": candidate_discovery,
        "warnings": warnings,
        "operator_rules": {
            "future_apply_requires_cemu_exe_dead": True,
            "future_restore_requires_cemu_exe_dead": True,
            "launchbox_or_bigbox_may_remain_open_if_idle": True,
            "no_visible_game_session_is_not_sufficient": True,
            "reason": (
                "Cemu may lock or flush controller XML while running; future "
                "write slices must require the Cemu.exe process to be fully dead."
            ),
        },
        "safety": {
            "read_only": True,
            "reads_files": True,
            "writes_files": False,
            "creates_directories": False,
            "creates_backups": False,
            "appends_audit_log": False,
            "calls_emulator_adapters": False,
            "calls_config_generation": False,
            "reads_chuck_controls_json": False,
            "reads_gamepad_preferences_json": False,
            "adds_routes": False,
            "touches_ui_files": False,
            "live_write_authority": "none",
        },
        "provenance": {
            "generated_by": CEMU_ENVIRONMENT_DISCOVERY_ID,
            "candidate_source": DISCOVERY_HELPER_ID,
            "scope": "read_only_cemu_launchbox_environment_discovery",
            "notes": [
                "Cemu Slice 0A discovers environment facts only.",
                "controllerProfiles/*.xml remains the primary future write target.",
                "settings.xml is reported for proof and backup context, not treated as apply-ready.",
                "LaunchBox metadata is inspected to prove handoff assumptions before any Apply design.",
            ],
        },
    }


def find_cemu_controller_config_candidates(
    drive_root: PathValue,
    additional_candidates: Optional[Iterable[PathValue]] = None,
) -> Dict[str, Any]:
    """Return read-only Cemu controller profile discovery metadata.

    The helper evaluates known portable Cemu paths under ``drive_root`` and any
    caller-supplied candidates through the same root/safety checks. It does not
    parse XML, create directories, write files, create backups, call emulator
    adapters, or read Controller Chuck/gamepad preference files.
    """

    root = Path(drive_root).resolve()
    candidates: List[Dict[str, Any]] = []
    seen_paths: set[str] = set()

    for candidate in _known_candidate_paths():
        _append_candidate(candidates, seen_paths, root, candidate, "known_cemu_candidate")

    for candidate in additional_candidates or ():
        _append_candidate(candidates, seen_paths, root, Path(candidate), "additional_candidate")

    chosen_candidate = _choose_candidate(candidates)

    return {
        "status": "found" if chosen_candidate else "missing",
        "emulator": CEMU_EMULATOR_ID,
        "candidates": candidates,
        "chosen_candidate": chosen_candidate,
        "warnings": _warnings_for(candidates, chosen_candidate),
        "safety": {
            "read_only": True,
            "writes_files": False,
            "creates_directories": False,
            "creates_backups": False,
            "reads_chuck_controls_json": False,
            "reads_gamepad_preferences_json": False,
            "calls_emulator_adapters": False,
            "live_write_authority": "none",
        },
        "provenance": {
            "generated_by": DISCOVERY_HELPER_ID,
            "drive_root": str(root),
            "source": "static_portable_cemu_candidate_paths",
            "notes": [
                "Cemu Slice A discovers controller/config candidates only.",
                "controllerProfiles/controller*.xml is preferred over settings.xml when present.",
                "All candidates are resolved, root-gated, and classified before selection.",
            ],
        },
    }


def resolve_cemu_native_controller_profile_pair(
    drive_root: PathValue,
    *,
    additional_candidates: Optional[Iterable[PathValue]] = None,
) -> Dict[str, Any]:
    """Resolve one exact, same-root native controller0/controller1 pair.

    This resolver is deliberately read-only and fail-closed. It does not use
    the legacy first-candidate selection, and it never treats settings.xml as
    a controller target.
    """

    root = Path(drive_root).resolve()
    discovery = find_cemu_controller_config_candidates(
        root,
        additional_candidates=additional_candidates,
    )
    grouped: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for candidate in discovery["candidates"]:
        if not (
            candidate.get("eligible")
            and candidate.get("exists")
            and candidate.get("is_file")
            and candidate.get("config_kind") == "controller_profile_xml"
        ):
            continue
        path = Path(str(candidate["path"])).resolve()
        filename = path.name.casefold()
        if filename not in CEMU_NATIVE_PAIR_TYPES:
            continue
        grouped.setdefault(str(path.parent).casefold(), {})[filename] = {
            **candidate,
            "resolved_path": path,
        }

    complete_groups = [
        profiles
        for profiles in grouped.values()
        if set(profiles) == set(CEMU_NATIVE_PAIR_TYPES)
    ]
    if not complete_groups:
        return _native_pair_resolution_result(
            status="missing",
            root=root,
            profiles=[],
            blockers=["No same-root controller0.xml/controller1.xml pair was found."],
        )
    if len(complete_groups) != 1:
        return _native_pair_resolution_result(
            status="ambiguous",
            root=root,
            profiles=[],
            blockers=["More than one complete Cemu native profile pair exists; selection is ambiguous."],
        )

    selected = complete_groups[0]
    profiles: List[Dict[str, Any]] = []
    blockers: List[str] = []
    for player, filename in ((1, "controller0.xml"), (2, "controller1.xml")):
        candidate = selected[filename]
        path = candidate["resolved_path"]
        raw_bytes = path.read_bytes()
        try:
            xml_text = raw_bytes.decode("utf-8-sig")
            structure = _inspect_native_profile_xml(
                xml_text,
                filename=filename,
                expected_type=CEMU_NATIVE_PAIR_TYPES[filename],
            )
        except (UnicodeDecodeError, ValueError) as exc:
            blockers.append(str(exc))
            continue
        profiles.append(
            {
                "player": player,
                "controller_index": player - 1,
                "profile_id": filename,
                "profile_type": structure["profile_type"],
                "path": str(path),
                "relative_path": candidate["relative_path"],
                "mapping_count": structure["mapping_count"],
                "current_binding": structure["current_binding"],
            }
        )
    if blockers:
        return _native_pair_resolution_result(
            status="blocked",
            root=root,
            profiles=profiles,
            blockers=blockers,
        )

    current_collision = profiles[0]["current_binding"]["slot"] == profiles[1]["current_binding"]["slot"]
    result = _native_pair_resolution_result(
        status="ready",
        root=root,
        profiles=profiles,
        blockers=[],
    )
    result["current_binding_collision"] = current_collision
    result["warnings"] = (
        ["Current Cemu profiles share one XInput slot; paired Apply must replace them with distinct live bindings."]
        if current_collision
        else []
    )
    return result


def _inspect_native_profile_xml(
    xml_text: str,
    *,
    filename: str,
    expected_type: str,
) -> Dict[str, Any]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"{filename} is malformed XML: {exc}.") from exc
    if _local_xml_name(root.tag) != "emulated_controller":
        raise ValueError(f"{filename} must use the emulated_controller root.")

    type_node = next((child for child in list(root) if _local_xml_name(child.tag) == "type"), None)
    if type_node is None or (type_node.text or "").strip() != expected_type:
        raise ValueError(f"{filename} must be exactly type '{expected_type}'.")

    mapping_controllers: List[Tuple[ET.Element, ET.Element]] = []
    for controller in [child for child in list(root) if _local_xml_name(child.tag) == "controller"]:
        mappings = next(
            (child for child in list(controller) if _local_xml_name(child.tag) == "mappings"),
            None,
        )
        if mappings is not None and any(_local_xml_name(child.tag) == "entry" for child in list(mappings)):
            mapping_controllers.append((controller, mappings))
    if len(mapping_controllers) != 1:
        raise ValueError(f"{filename} must contain exactly one mapping-bearing controller.")

    controller, mappings = mapping_controllers[0]
    fields = {
        _local_xml_name(child.tag): (child.text or "").strip()
        for child in list(controller)
        if _local_xml_name(child.tag) in {"api", "uuid", "display_name"}
    }
    if fields.get("api") != "XInput":
        raise ValueError(f"{filename} must use a native XInput controller.")
    raw_slot = fields.get("uuid", "")
    if not raw_slot.isdigit() or int(raw_slot) not in range(4):
        raise ValueError(f"{filename} has an invalid XInput slot.")
    slot = int(raw_slot)
    if fields.get("display_name") != f"Controller {slot + 1}":
        raise ValueError(f"{filename} has inconsistent XInput display evidence.")

    mapping_ids: List[str] = []
    for entry in [child for child in list(mappings) if _local_xml_name(child.tag) == "entry"]:
        values = {
            _local_xml_name(child.tag): (child.text or "").strip()
            for child in list(entry)
        }
        if not values.get("mapping") or not values.get("button"):
            raise ValueError(f"{filename} contains an incomplete native mapping entry.")
        mapping_ids.append(values["mapping"])
    if len(mapping_ids) != len(set(mapping_ids)) or set(mapping_ids) != CEMU_NATIVE_MAPPING_IDS:
        raise ValueError(f"{filename} must expose the exact 24 native mapping IDs.")
    return {
        "profile_type": expected_type,
        "mapping_count": len(mapping_ids),
        "current_binding": {
            "api": "XInput",
            "slot": slot,
            "uuid": str(slot),
            "display_name": f"Controller {slot + 1}",
        },
    }


def _native_pair_resolution_result(
    *,
    status: str,
    root: Path,
    profiles: List[Dict[str, Any]],
    blockers: List[str],
) -> Dict[str, Any]:
    return {
        "status": status,
        "emulator": CEMU_EMULATOR_ID,
        "schema": CEMU_NATIVE_PAIR_SCHEMA,
        "drive_root": str(root),
        "profiles": profiles,
        "target_files": [profile["relative_path"] for profile in profiles],
        "settings_xml_targeted": False,
        "blockers": blockers,
        "warnings": [],
        "safety": {
            "read_only": True,
            "reads_files": True,
            "writes_files": False,
            "creates_directories": False,
            "live_write_authority": "none",
        },
    }


def _known_candidate_paths() -> List[Path]:
    profile_candidates: List[Path] = []
    settings_candidates: List[Path] = []

    for install_root in CEMU_INSTALL_ROOTS:
        for profile_file in CEMU_CONTROLLER_PROFILE_FILES:
            profile_candidates.append(install_root / profile_file)
        settings_candidates.append(install_root / CEMU_SETTINGS_FILE)

    return profile_candidates + settings_candidates


def _append_candidate(
    candidates: List[Dict[str, Any]],
    seen_paths: set[str],
    root: Path,
    raw_candidate: Path,
    source: str,
) -> None:
    evaluated = _evaluate_candidate(root, raw_candidate, source)
    resolved_key = str(evaluated["path"]).casefold()
    if resolved_key in seen_paths:
        return
    seen_paths.add(resolved_key)
    candidates.append(evaluated)


def _evaluate_candidate(root: Path, raw_candidate: Path, source: str) -> Dict[str, Any]:
    raw_text = str(raw_candidate)
    resolved_path = (
        raw_candidate.resolve()
        if raw_candidate.is_absolute()
        else (root / raw_candidate).resolve()
    )
    relative_path = _relative_path_text(root, resolved_path)
    exists = resolved_path.exists()
    is_file = resolved_path.is_file()
    config_kind = _config_kind_for(relative_path)
    eligible, reason = _eligibility_for(
        relative_path=relative_path,
        exists=exists,
        is_file=is_file,
        config_kind=config_kind,
    )

    return {
        "path": str(resolved_path),
        "relative_path": relative_path,
        "exists": exists,
        "is_file": is_file,
        "eligible": eligible,
        "reason": reason,
        "config_kind": config_kind,
        "source": source,
        "input_path": raw_text,
    }


def _eligibility_for(
    *,
    relative_path: Optional[str],
    exists: bool,
    is_file: bool,
    config_kind: Optional[str],
) -> Tuple[bool, str]:
    if relative_path is None:
        return False, "Rejected because the resolved path is outside drive_root."
    if _contains_user_profile_marker(relative_path):
        return False, "Rejected because user-profile paths are outside the portable Cemu contract."
    if not _is_under_cemu_install_root(relative_path):
        return False, "Rejected because the path is not under a known portable Cemu install root."
    if config_kind is None:
        return False, "Rejected because the file is not a Cemu controller profile or settings config."
    if exists and not is_file:
        return False, "Rejected because the candidate exists but is not a file."
    if not exists:
        return True, "Eligible Cemu controller/config path; file is missing."
    return True, "Eligible existing Cemu controller/config file."


def _config_kind_for(relative_path: Optional[str]) -> Optional[str]:
    if not relative_path:
        return None

    parts = _path_parts(relative_path)
    if not parts:
        return None

    filename = parts[-1]
    if filename == "settings.xml":
        return "cemu_settings"
    if len(parts) >= 2 and parts[-2] == "controllerprofiles" and _is_controller_profile_name(filename):
        return "controller_profile_xml"
    return None


def _is_controller_profile_name(filename: str) -> bool:
    if not filename.endswith(".xml"):
        return False
    stem = filename[:-4]
    return bool(stem.startswith("controller") and stem[len("controller") :].isdigit())


def _is_under_cemu_install_root(relative_path: str) -> bool:
    parts = _path_parts(relative_path)
    if len(parts) < 3:
        return False

    if parts[0] == "emulators":
        return len(parts) >= 3 and _is_cemu_folder(parts[1])

    if parts[0] == "launchbox" and len(parts) >= 4 and parts[1] == "emulators":
        return _is_cemu_folder(parts[2])

    return False


def _is_cemu_folder(folder_name: str) -> bool:
    return folder_name == "cemu" or folder_name.startswith("cemu_") or folder_name.startswith("cemu-")


def _contains_user_profile_marker(relative_path: str) -> bool:
    return any(part in USER_PROFILE_PATH_MARKERS for part in _path_parts(relative_path))


def _path_parts(path_text: str) -> List[str]:
    return [
        part.casefold()
        for part in path_text.replace("\\", "/").split("/")
        if part not in {"", "."}
    ]


def _choose_candidate(candidates: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    for config_kind in ("controller_profile_xml", "cemu_settings"):
        for candidate in candidates:
            if candidate["eligible"] and candidate["exists"] and candidate["is_file"] and candidate["config_kind"] == config_kind:
                return candidate
    return None


def _warnings_for(
    candidates: List[Dict[str, Any]],
    chosen_candidate: Optional[Dict[str, Any]],
) -> List[str]:
    warnings: List[str] = []

    if chosen_candidate is None:
        warnings.append("No existing eligible Cemu controller profile or settings candidate was found under drive_root.")
    elif chosen_candidate["config_kind"] == "cemu_settings":
        warnings.append("Only Cemu settings.xml was found; no controller profile XML candidate was selected.")

    if any(candidate["source"] == "additional_candidate" and not candidate["eligible"] for candidate in candidates):
        warnings.append("One or more additional Cemu candidates were rejected by root or safety policy.")

    return warnings


def _relative_path_text(root: Path, path: Path) -> Optional[str]:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return None


def _discover_cemu_executable_candidates(
    root: Path,
    launchbox_metadata: Dict[str, Any],
) -> List[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []
    seen: set[str] = set()

    for install_root in CEMU_INSTALL_ROOTS:
        executable_path = (root / install_root / "Cemu.exe").resolve()
        _append_executable_candidate(
            candidates,
            seen,
            root,
            executable_path,
            "known_cemu_install_root",
            raw_path=str(install_root / "Cemu.exe"),
        )

    for entry in launchbox_metadata.get("cemu_emulator_entries", []):
        resolution = entry.get("executable_path_resolution") or {}
        resolved_path = resolution.get("resolved_path")
        if not resolved_path:
            continue
        _append_executable_candidate(
            candidates,
            seen,
            root,
            Path(str(resolved_path)).resolve(),
            "launchbox_emulator_metadata",
            raw_path=str(entry.get("executable_path") or ""),
            launchbox_entry_name=str(entry.get("name") or ""),
        )

    return candidates


def _append_executable_candidate(
    candidates: List[Dict[str, Any]],
    seen: set[str],
    root: Path,
    executable_path: Path,
    source: str,
    *,
    raw_path: str,
    launchbox_entry_name: str = "",
) -> None:
    key = str(executable_path).casefold()
    if key in seen:
        return
    seen.add(key)

    candidates.append(
        {
            "path": str(executable_path),
            "relative_path": _relative_path_text(root, executable_path),
            "exists": executable_path.exists(),
            "is_file": executable_path.is_file(),
            "filename": executable_path.name,
            "looks_like_cemu_exe": executable_path.name.casefold() == "cemu.exe",
            "source": source,
            "input_path": raw_path,
            "launchbox_entry_name": launchbox_entry_name,
        }
    )


def _choose_resolved_cemu_root(
    root: Path,
    executable_candidates: List[Dict[str, Any]],
    candidate_discovery: Dict[str, Any],
    launchbox_metadata: Dict[str, Any],
) -> Optional[Path]:
    launchbox_entry = launchbox_metadata.get("selected_cemu_emulator")
    if launchbox_entry:
        working_resolution = launchbox_entry.get("working_directory_resolution") or {}
        working_path = working_resolution.get("resolved_path")
        if working_path and working_resolution.get("resolved_under_drive_root"):
            return Path(str(working_path)).resolve()

    for executable in executable_candidates:
        if executable["exists"] and executable["is_file"] and executable["looks_like_cemu_exe"]:
            return Path(str(executable["path"])).resolve().parent

    chosen_candidate = candidate_discovery.get("chosen_candidate")
    if chosen_candidate:
        candidate_root = _cemu_root_from_config_candidate(root, chosen_candidate)
        if candidate_root:
            return candidate_root

    for candidate in candidate_discovery.get("candidates") or []:
        if candidate.get("exists") and candidate.get("eligible"):
            candidate_root = _cemu_root_from_config_candidate(root, candidate)
            if candidate_root:
                return candidate_root

    return None


def _cemu_root_from_config_candidate(
    root: Path,
    candidate: Mapping[str, Any],
) -> Optional[Path]:
    raw_path = candidate.get("path")
    if not raw_path:
        return None

    path = Path(str(raw_path)).resolve()
    relative_path = _relative_path_text(root, path)
    if relative_path is None:
        return None

    parts = _path_parts(relative_path)
    if parts[:2] == ["emulators", "cemu"] or (
        len(parts) >= 2 and parts[0] == "emulators" and _is_cemu_folder(parts[1])
    ):
        return (root / Path(*relative_path.split("/")[:2])).resolve()

    if len(parts) >= 3 and parts[:2] == ["launchbox", "emulators"] and _is_cemu_folder(parts[2]):
        return (root / Path(*relative_path.split("/")[:3])).resolve()

    return None


def _settings_xml_summary(root: Path, cemu_root: Optional[Path]) -> Dict[str, Any]:
    if cemu_root is None:
        return _missing_path_summary("settings.xml", "No resolved Cemu root is available.")
    return _file_summary(root, cemu_root / CEMU_SETTINGS_FILE)


def _controller_profiles_summary(root: Path, cemu_root: Optional[Path]) -> Dict[str, Any]:
    if cemu_root is None:
        return {
            "directory": _missing_path_summary(
                "controllerProfiles",
                "No resolved Cemu root is available.",
            ),
            "xml_files": [],
        }

    directory = (cemu_root / "controllerProfiles").resolve()
    xml_files = []
    if directory.is_dir():
        xml_files = [
            _file_summary(root, profile_path)
            for profile_path in sorted(directory.glob("*.xml"))
            if profile_path.is_file()
        ]

    return {
        "directory": _directory_summary(root, directory),
        "xml_files": xml_files,
    }


def _game_profiles_summary(root: Path, cemu_root: Optional[Path]) -> Dict[str, Any]:
    if cemu_root is None:
        return {
            "directory": _missing_path_summary(
                "gameProfiles",
                "No resolved Cemu root is available.",
            ),
            "ini_files": [],
        }

    directory = (cemu_root / CEMU_GAME_PROFILES_DIR).resolve()
    ini_files = []
    if directory.is_dir():
        ini_files = [
            _file_summary(root, profile_path)
            for profile_path in sorted(directory.glob("*.ini"))
            if profile_path.is_file()
        ]

    return {
        "directory": _directory_summary(root, directory),
        "ini_files": ini_files,
    }


def _file_summary(root: Path, path: Path) -> Dict[str, Any]:
    resolved = path.resolve()
    return {
        "path": str(resolved),
        "relative_path": _relative_path_text(root, resolved),
        "exists": resolved.exists(),
        "is_file": resolved.is_file(),
    }


def _directory_summary(root: Path, path: Path) -> Dict[str, Any]:
    resolved = path.resolve()
    return {
        "path": str(resolved),
        "relative_path": _relative_path_text(root, resolved),
        "exists": resolved.exists(),
        "is_dir": resolved.is_dir(),
    }


def _missing_path_summary(name: str, reason: str) -> Dict[str, Any]:
    return {
        "path": None,
        "relative_path": None,
        "exists": False,
        "is_file": False,
        "is_dir": False,
        "name": name,
        "reason": reason,
    }


def _discover_launchbox_metadata(root: Path, launchbox_root: Path) -> Dict[str, Any]:
    emulators_xml = _read_launchbox_xml_file(root, launchbox_root / LAUNCHBOX_EMULATORS_FILE)
    platform_xml = _read_launchbox_xml_file(root, launchbox_root / LAUNCHBOX_WII_U_PLATFORM_FILE)
    master_xml = _read_launchbox_xml_file(root, launchbox_root / LAUNCHBOX_MASTER_FILE)
    cemu_entries = _parse_cemu_emulator_entries(root, launchbox_root, emulators_xml)
    selected_entry = cemu_entries[0] if cemu_entries else None
    plugins = _launchbox_plugin_dlls(root, launchbox_root)

    return {
        "root": str(launchbox_root),
        "relative_root": _relative_path_text(root, launchbox_root),
        "exists": launchbox_root.exists(),
        "data_dir": _directory_summary(root, launchbox_root / "Data"),
        "emulators_xml": emulators_xml["summary"],
        "wii_u_platform_xml": platform_xml["summary"],
        "launchbox_xml": master_xml["summary"],
        "cemu_emulator_entries": cemu_entries,
        "selected_cemu_emulator": selected_entry,
        "additional_applications": _additional_application_summary(platform_xml, master_xml),
        "per_game_overrides": _per_game_override_summary(platform_xml, master_xml),
        "plugins": plugins,
        "path_resolution": _launchbox_path_resolution_summary(selected_entry),
        "warnings": _launchbox_warnings(emulators_xml, platform_xml, master_xml, selected_entry),
    }


def _read_launchbox_xml_file(root: Path, path: Path) -> Dict[str, Any]:
    summary = _file_summary(root, path)
    if not path.exists() or not path.is_file():
        return {
            "summary": summary,
            "text": "",
            "root": None,
            "parse_error": None,
        }

    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeError as exc:
        return {
            "summary": summary,
            "text": "",
            "root": None,
            "parse_error": f"Could not read XML text: {exc}",
        }

    try:
        parsed_root = ET.fromstring(text)
    except ET.ParseError as exc:
        return {
            "summary": summary,
            "text": text,
            "root": None,
            "parse_error": f"Could not parse XML: {exc}",
        }

    return {
        "summary": summary,
        "text": text,
        "root": parsed_root,
        "parse_error": None,
    }


def _parse_cemu_emulator_entries(
    root: Path,
    launchbox_root: Path,
    emulators_xml: Dict[str, Any],
) -> List[Dict[str, Any]]:
    parsed_root = emulators_xml.get("root")
    if parsed_root is None:
        return []

    entries: List[Dict[str, Any]] = []
    for emulator_element in parsed_root.iter():
        if _normalized_xml_name(emulator_element.tag) != "emulator":
            continue
        name = _first_descendant_text(emulator_element, {"title", "name"})
        executable_path = _first_descendant_text(
            emulator_element,
            {"applicationpath", "executablepath", "path"},
        )
        if not _looks_like_cemu_launchbox_entry(name, executable_path):
            continue
        working_directory = _first_descendant_text(
            emulator_element,
            {"workingfolder", "workingdirectory", "defaultcommandlineworkingdirectory"},
        )
        command_line = _first_descendant_text(
            emulator_element,
            {"commandline", "defaultcommandline", "defaultcommandlineparameters"},
        )
        ahk_scripts = _autohotkey_fields(emulator_element)

        entries.append(
            {
                "name": name,
                "executable_path": executable_path,
                "working_directory": working_directory,
                "command_line": command_line,
                "associated_platforms": _associated_platforms(emulator_element),
                "autohotkey_scripts": ahk_scripts,
                "executable_path_resolution": _resolve_launchbox_path(
                    root,
                    launchbox_root,
                    executable_path,
                ),
                "working_directory_resolution": _resolve_launchbox_path(
                    root,
                    launchbox_root,
                    working_directory,
                ),
                "command_line_contract": _command_line_contract(command_line),
            }
        )

    return entries


def _looks_like_cemu_launchbox_entry(
    name: Optional[str],
    executable_path: Optional[str],
) -> bool:
    name_text = (name or "").casefold()
    executable_text = (executable_path or "").replace("\\", "/").casefold()
    return "cemu" in name_text or executable_text.endswith("/cemu.exe") or executable_text == "cemu.exe"


def _resolve_launchbox_path(
    root: Path,
    launchbox_root: Path,
    raw_path: Optional[str],
) -> Dict[str, Any]:
    if not raw_path:
        return {
            "input_path": raw_path,
            "resolved_path": None,
            "is_relative": False,
            "uses_parent_reference": False,
            "resolved_under_drive_root": False,
            "exists": False,
            "reason": "No LaunchBox path was present.",
        }

    cleaned = raw_path.strip().strip('"')
    candidate = Path(cleaned)
    is_relative = not candidate.is_absolute()
    resolved = (launchbox_root / candidate).resolve() if is_relative else candidate.resolve()
    return {
        "input_path": raw_path,
        "resolved_path": str(resolved),
        "resolved_relative_path": _relative_path_text(root, resolved),
        "is_relative": is_relative,
        "uses_parent_reference": any(part == ".." for part in cleaned.replace("\\", "/").split("/")),
        "resolved_under_drive_root": _relative_path_text(root, resolved) is not None,
        "exists": resolved.exists(),
        "is_file": resolved.is_file(),
        "is_dir": resolved.is_dir(),
        "reason": "Resolved against LaunchBox root." if is_relative else "Path is absolute.",
    }


def _command_line_contract(command_line: Optional[str]) -> Dict[str, Any]:
    normalized = " ".join((command_line or "").split())
    expected = EXPECTED_LAUNCHBOX_CEMU_COMMAND
    suspicious_terms = ("controller", "profile", "config", "settings.xml", "controllerprofiles")
    return {
        "expected_command": expected,
        "actual_command": command_line,
        "matches_expected": normalized == expected,
        "is_custom": bool(normalized and normalized != expected),
        "mentions_controller_or_config": any(term in normalized.casefold() for term in suspicious_terms),
    }


def _autohotkey_fields(emulator_element: ET.Element) -> List[Dict[str, str]]:
    scripts: List[Dict[str, str]] = []
    for element in emulator_element.iter():
        tag_name = _normalized_xml_name(element.tag)
        if "autohotkey" not in tag_name and tag_name != "ahk":
            continue
        text = (element.text or "").strip()
        if not text:
            continue
        scripts.append(
            {
                "tag": _local_xml_name(element.tag),
                "text": text,
            }
        )
    return scripts


def _associated_platforms(emulator_element: ET.Element) -> List[str]:
    platforms: List[str] = []
    for element in emulator_element.iter():
        if _normalized_xml_name(element.tag) not in {"platform", "name"}:
            continue
        text = (element.text or "").strip()
        if text and text not in platforms:
            platforms.append(text)
    return platforms


def _additional_application_summary(
    platform_xml: Dict[str, Any],
    master_xml: Dict[str, Any],
) -> Dict[str, Any]:
    platform_count = _count_elements(platform_xml.get("root"), "additionalapplication")
    master_count = _count_elements(master_xml.get("root"), "additionalapplication")
    return {
        "present": platform_count > 0 or master_count > 0,
        "platform_xml_count": platform_count,
        "launchbox_xml_count": master_count,
    }


def _per_game_override_summary(
    platform_xml: Dict[str, Any],
    master_xml: Dict[str, Any],
) -> Dict[str, Any]:
    platform_hits = _override_hits(platform_xml.get("root"))
    master_hits = _override_hits(master_xml.get("root"))
    return {
        "present": bool(platform_hits or master_hits),
        "platform_xml_hits": platform_hits,
        "launchbox_xml_hits": master_hits,
    }


def _override_hits(root: Optional[ET.Element]) -> List[Dict[str, str]]:
    if root is None:
        return []

    names = {
        "usecustomcommandline",
        "customcommandline",
        "customcommandlineparameters",
        "emulatoroverride",
        "alternateemulator",
        "emulatorpath",
    }
    hits: List[Dict[str, str]] = []
    for element in root.iter():
        tag_name = _normalized_xml_name(element.tag)
        if tag_name not in names:
            continue
        text = (element.text or "").strip()
        if not text or text.casefold() in {"false", "0", "none"}:
            continue
        hits.append(
            {
                "tag": _local_xml_name(element.tag),
                "value": text,
            }
        )
    return hits


def _count_elements(root: Optional[ET.Element], normalized_tag_name: str) -> int:
    if root is None:
        return 0
    return sum(
        1
        for element in root.iter()
        if _normalized_xml_name(element.tag) == normalized_tag_name
    )


def _launchbox_plugin_dlls(root: Path, launchbox_root: Path) -> Dict[str, Any]:
    plugins_root = (launchbox_root / LAUNCHBOX_PLUGINS_DIR).resolve()
    dlls: List[Dict[str, Any]] = []
    if plugins_root.is_dir():
        dlls = [
            _file_summary(root, plugin_path)
            for plugin_path in sorted(plugins_root.glob("**/*.dll"))
            if plugin_path.is_file()
        ]
    return {
        "directory": _directory_summary(root, plugins_root),
        "dll_files": dlls,
        "present": bool(dlls),
    }


def _launchbox_path_resolution_summary(
    selected_entry: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    if not selected_entry:
        return {
            "has_cemu_entry": False,
            "uses_relative_parent_paths": False,
            "resolves_cleanly": False,
            "warnings": ["No Cemu emulator entry was found in LaunchBox metadata."],
        }

    resolutions = [
        selected_entry.get("executable_path_resolution") or {},
        selected_entry.get("working_directory_resolution") or {},
    ]
    uses_parent = any(resolution.get("uses_parent_reference") for resolution in resolutions)
    resolves_cleanly = all(
        not resolution.get("input_path") or resolution.get("resolved_under_drive_root")
        for resolution in resolutions
    )
    warnings = []
    if uses_parent:
        warnings.append("LaunchBox Cemu entry uses relative parent path segments.")
    if not resolves_cleanly:
        warnings.append("One or more LaunchBox Cemu paths did not resolve under drive_root.")
    return {
        "has_cemu_entry": True,
        "uses_relative_parent_paths": uses_parent,
        "resolves_cleanly": resolves_cleanly,
        "warnings": warnings,
    }


def _conflict_vector_summary(launchbox_metadata: Dict[str, Any]) -> List[Dict[str, Any]]:
    selected_entry = launchbox_metadata.get("selected_cemu_emulator") or {}
    command_contract = selected_entry.get("command_line_contract") or {}
    executable_resolution = selected_entry.get("executable_path_resolution") or {}
    executable_path = str(executable_resolution.get("resolved_path") or "")
    executable_name = Path(executable_path).name if executable_path else ""
    plugin_summary = launchbox_metadata.get("plugins") or {}
    additional_apps = launchbox_metadata.get("additional_applications") or {}
    per_game_overrides = launchbox_metadata.get("per_game_overrides") or {}
    path_resolution = launchbox_metadata.get("path_resolution") or {}

    return [
        _conflict_vector(
            "autohotkey_script_blocks",
            bool(selected_entry.get("autohotkey_scripts")),
            "AutoHotkey script fields are configured on the Cemu emulator entry.",
            selected_entry.get("autohotkey_scripts") or [],
        ),
        _conflict_vector(
            "additional_applications",
            bool(additional_apps.get("present")),
            "LaunchBox Additional Applications may run before or after Cemu launch.",
            additional_apps,
        ),
        _conflict_vector(
            "custom_command_line_parameters",
            bool(command_contract.get("is_custom")),
            "Cemu command-line parameters differ from the expected LaunchBox contract.",
            command_contract,
        ),
        _conflict_vector(
            "per_game_emulator_overrides",
            bool(per_game_overrides.get("present")),
            "Per-game LaunchBox metadata can override emulator or command-line behavior.",
            per_game_overrides,
        ),
        _conflict_vector(
            "plugin_dlls",
            bool(plugin_summary.get("present")),
            "LaunchBox plugin DLLs can hook game launch behavior.",
            plugin_summary,
        ),
        _conflict_vector(
            "wrapper_batch_or_exe",
            bool(executable_name and executable_name.casefold() != "cemu.exe"),
            "LaunchBox executable path does not resolve directly to Cemu.exe.",
            {"resolved_executable_name": executable_name},
        ),
        _conflict_vector(
            "portable_relative_path_ambiguity",
            bool(path_resolution.get("uses_relative_parent_paths"))
            or not bool(path_resolution.get("resolves_cleanly")),
            "LaunchBox Cemu paths use relative parent segments or do not resolve cleanly.",
            path_resolution,
        ),
    ]


def _conflict_vector(
    vector_id: str,
    present: bool,
    reason: str,
    evidence: Any,
) -> Dict[str, Any]:
    return {
        "id": vector_id,
        "present": present,
        "reason": reason,
        "evidence": evidence,
    }


def _cemu_process_summary(
    running_process_names: Optional[Iterable[str]],
) -> Dict[str, Any]:
    if running_process_names is not None:
        process_names = [str(name) for name in running_process_names]
        return {
            "process_name": "Cemu.exe",
            "running": any(_is_cemu_process_name(name) for name in process_names),
            "detection_source": "provided_process_names",
            "observed_process_names": process_names,
            "operator_rule": "Future Apply and Restore must require Cemu.exe PID fully dead.",
        }

    running, error = _query_cemu_process_with_tasklist()
    return {
        "process_name": "Cemu.exe",
        "running": running,
        "detection_source": "tasklist",
        "observed_process_names": [],
        "detection_error": error,
        "operator_rule": "Future Apply and Restore must require Cemu.exe PID fully dead.",
    }


def _query_cemu_process_with_tasklist() -> Tuple[Optional[bool], Optional[str]]:
    try:
        completed = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq Cemu.exe", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
    except Exception as exc:
        return None, f"Could not query process list: {type(exc).__name__}: {exc}"

    output = (completed.stdout or "") + "\n" + (completed.stderr or "")
    if completed.returncode not in {0, 1}:
        return None, f"tasklist returned {completed.returncode}: {output.strip()}"
    return "cemu.exe" in output.casefold(), None


def _is_cemu_process_name(process_name: str) -> bool:
    return Path(process_name).name.casefold() == "cemu.exe"


def _environment_warnings(
    *,
    candidate_discovery: Dict[str, Any],
    resolved_cemu_root: Optional[Path],
    settings_xml: Dict[str, Any],
    controller_profiles: Dict[str, Any],
    game_profiles: Dict[str, Any],
    cemu_process: Dict[str, Any],
    conflict_vectors: List[Dict[str, Any]],
    launchbox_metadata: Dict[str, Any],
) -> List[Dict[str, str]]:
    warnings: List[Dict[str, str]] = []

    if resolved_cemu_root is None:
        warnings.append(_warning("cemu_root", "No Cemu root could be resolved from LaunchBox, executable, or config candidates."))
    if not settings_xml.get("exists"):
        warnings.append(_warning("settings_xml", "Cemu settings.xml was not found under the resolved Cemu root."))
    if not controller_profiles.get("directory", {}).get("exists"):
        warnings.append(_warning("controller_profiles", "Cemu controllerProfiles directory was not found."))
    elif not controller_profiles.get("xml_files"):
        warnings.append(_warning("controller_profiles", "Cemu controllerProfiles directory contains no XML files."))
    if not game_profiles.get("directory", {}).get("exists"):
        warnings.append(_warning("game_profiles", "Cemu gameProfiles directory was not found."))
    elif not game_profiles.get("ini_files"):
        warnings.append(_warning("game_profiles", "Cemu gameProfiles directory contains no INI files."))
    if cemu_process.get("running") is True:
        warnings.append(_warning("cemu_process", "Cemu.exe is running; future Apply/Restore must refuse until the PID is fully dead."))
    if cemu_process.get("running") is None:
        warnings.append(_warning("cemu_process", "Cemu.exe running state could not be determined."))
    for vector in conflict_vectors:
        if vector.get("present"):
            warnings.append(_warning(str(vector["id"]), str(vector["reason"])))
    for warning in candidate_discovery.get("warnings") or []:
        warnings.append(_warning("controller_config_candidates", str(warning)))
    for warning in launchbox_metadata.get("warnings") or []:
        warnings.append(_warning("launchbox", str(warning)))

    return warnings


def _launchbox_warnings(
    emulators_xml: Dict[str, Any],
    platform_xml: Dict[str, Any],
    master_xml: Dict[str, Any],
    selected_entry: Optional[Dict[str, Any]],
) -> List[str]:
    warnings: List[str] = []
    if not emulators_xml["summary"]["exists"]:
        warnings.append("LaunchBox Data/Emulators.xml was not found.")
    if emulators_xml.get("parse_error"):
        warnings.append(str(emulators_xml["parse_error"]))
    if not platform_xml["summary"]["exists"]:
        warnings.append("LaunchBox Data/Platforms/Nintendo Wii U.xml was not found.")
    if platform_xml.get("parse_error"):
        warnings.append(str(platform_xml["parse_error"]))
    if not master_xml["summary"]["exists"]:
        warnings.append("LaunchBox Data/LaunchBox.xml was not found.")
    if master_xml.get("parse_error"):
        warnings.append(str(master_xml["parse_error"]))
    if selected_entry is None:
        warnings.append("No Cemu emulator entry was found in LaunchBox Emulators.xml.")
    return warnings


def _warning(source: str, reason: str) -> Dict[str, str]:
    return {
        "source": source,
        "reason": reason,
    }


def _first_descendant_text(element: ET.Element, normalized_names: set[str]) -> Optional[str]:
    for child in element.iter():
        if child is element:
            continue
        if _normalized_xml_name(child.tag) not in normalized_names:
            continue
        text = (child.text or "").strip()
        if text:
            return text
    return None


def _normalized_xml_name(tag: Any) -> str:
    name = _local_xml_name(tag).casefold()
    return "".join(character for character in name if character.isalnum())


def _local_xml_name(tag: Any) -> str:
    text = str(tag)
    if "}" in text:
        return text.rsplit("}", 1)[1]
    return text
