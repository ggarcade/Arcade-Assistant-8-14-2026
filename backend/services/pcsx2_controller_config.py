from __future__ import annotations

import difflib
import hashlib
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple, Union

from .policies import is_allowed_file


PathValue = Union[str, Path]

PREVIEW_HELPER_ID = "pcsx2_keyboard_preview_v1"
APPLY_HELPER_ID = "pcsx2_keyboard_apply_v1"
RESTORE_HELPER_ID = "pcsx2_keyboard_restore_v1"
BACKUP_HELPER_ID = "pcsx2_keyboard_backup_v1"

PCSX2_TARGET_RELATIVE_PATH = (
    Path("LaunchBox") / "Emulators" / "PCSX2" / "inis" / "PCSX2.ini"
)
PCSX2_TARGET_RELATIVE_TEXT = PCSX2_TARGET_RELATIVE_PATH.as_posix()
PCSX2_BACKUP_ROOT = Path(".aa") / "backups" / "pcsx2" / "keyboard"

PCSX2_APPLY_CONFIRMATION = "APPLY PCSX2 KEYBOARD"
PCSX2_RESTORE_CONFIRMATION = "RESTORE PCSX2 KEYBOARD"

PCSX2_INPUT_SOURCE_UPDATES = {
    "Keyboard": "true",
    "SDL": "true",
}

# V1 is copied from PCSX2's built-in keyboard generic mapping.
# V2 adds SDL-0 generic gamepad mappings while keeping keyboard fallback entries.
# PCSX2 stores stacked bindings as repeated INI keys and reads them via string lists.
PCSX2_PAD1_KEYBOARD_BINDINGS = {
    "Up": "Keyboard/Up",
    "Right": "Keyboard/Right",
    "Down": "Keyboard/Down",
    "Left": "Keyboard/Left",
    "Triangle": "Keyboard/I",
    "Circle": "Keyboard/L",
    "Cross": "Keyboard/K",
    "Square": "Keyboard/J",
    "Select": "Keyboard/Backspace",
    "Start": "Keyboard/Return",
    "L1": "Keyboard/Q",
    "L2": "Keyboard/1",
    "R1": "Keyboard/E",
    "R2": "Keyboard/3",
    "L3": "Keyboard/2",
    "R3": "Keyboard/4",
    "LUp": "Keyboard/W",
    "LRight": "Keyboard/D",
    "LDown": "Keyboard/S",
    "LLeft": "Keyboard/A",
    "RUp": "Keyboard/T",
    "RRight": "Keyboard/H",
    "RDown": "Keyboard/G",
    "RLeft": "Keyboard/F",
}
PCSX2_PAD1_SDL_BINDINGS = {
    "Up": "SDL-0/DPadUp",
    "Right": "SDL-0/DPadRight",
    "Down": "SDL-0/DPadDown",
    "Left": "SDL-0/DPadLeft",
    "Triangle": "SDL-0/Y",
    "Circle": "SDL-0/B",
    "Cross": "SDL-0/A",
    "Square": "SDL-0/X",
    "Select": "SDL-0/Back",
    "Start": "SDL-0/Start",
    "L1": "SDL-0/LeftShoulder",
    "L2": "SDL-0/+LeftTrigger",
    "R1": "SDL-0/RightShoulder",
    "R2": "SDL-0/+RightTrigger",
    "L3": "SDL-0/LeftStick",
    "R3": "SDL-0/RightStick",
    "LUp": "SDL-0/-LeftY",
    "LRight": "SDL-0/+LeftX",
    "LDown": "SDL-0/+LeftY",
    "LLeft": "SDL-0/-LeftX",
    "RUp": "SDL-0/-RightY",
    "RRight": "SDL-0/+RightX",
    "RDown": "SDL-0/+RightY",
    "RLeft": "SDL-0/-RightX",
    "Analog": "SDL-0/Guide",
    "LargeMotor": "SDL-0/LargeMotor",
    "SmallMotor": "SDL-0/SmallMotor",
}
PCSX2_PAD1_BINDING_VALUES = {
    key: [keyboard_binding, PCSX2_PAD1_SDL_BINDINGS[key]]
    for key, keyboard_binding in PCSX2_PAD1_KEYBOARD_BINDINGS.items()
}
PCSX2_PAD1_BINDING_VALUES.update(
    {
        key: [value]
        for key, value in PCSX2_PAD1_SDL_BINDINGS.items()
        if key not in PCSX2_PAD1_BINDING_VALUES
    }
)

PCSX2_MANAGED_SECTIONS = ("InputSources", "Pad1")
PCSX2_PROCESS_NAMES = {"pcsx2.exe", "pcsx2-qt.exe", "pcsx2", "pcsx2-qt"}


def preview_pcsx2_keyboard_config(
    drive_root: PathValue,
    *,
    manifest: Optional[Mapping[str, Any]] = None,
    process_names: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Return a read-only PCSX2 Keyboard/Pad1 preview.

    This function reads only the exact portable PCSX2.ini under AA_DRIVE_ROOT.
    It never writes and never considers Documents, AppData, or other guessed
    PCSX2 locations.
    """

    root = Path(drive_root).resolve()
    process = _process_status(process_names)
    resolution = resolve_pcsx2_keyboard_target(root, manifest=manifest)
    if resolution["status"] != "ready":
        return _preview_envelope(
            status=resolution["status"],
            available=False,
            resolution=resolution,
            process=process,
            warnings=[{"reason": resolution["reason"]}],
        )

    target_path = Path(str(resolution["target_path"]))
    try:
        current_bytes = target_path.read_bytes()
    except OSError as exc:
        return _preview_envelope(
            status="unreadable",
            available=False,
            resolution=resolution,
            process=process,
            warnings=[{"reason": f"Could not read PCSX2.ini: {exc}"}],
        )

    current_text = _decode_ini_bytes(current_bytes)
    parse = parse_pcsx2_keyboard_ini(current_text)
    duplicate_warnings = _duplicate_section_warnings(parse)
    if duplicate_warnings:
        return _preview_envelope(
            status="invalid",
            available=True,
            resolution=resolution,
            process=process,
            source_file=_source_file_summary(current_bytes, current_text),
            parse=parse,
            proposal=_empty_proposal(),
            diff=_empty_diff(resolution["target_relative_path"]),
            warnings=duplicate_warnings,
        )

    proposed_text = build_pcsx2_keyboard_proposed_text(current_text)
    proposal = _proposal_summary(current_text, proposed_text)
    diff = _unified_diff(
        current_text,
        proposed_text,
        resolution["target_relative_path"],
    )
    status = "no_changes" if proposal["change_count"] == 0 else "proposed"
    fingerprint = _preview_fingerprint(
        status=status,
        target_relative_path=resolution["target_relative_path"],
        target_hash=_sha256_bytes(current_bytes),
        proposed_text=proposed_text,
        diff_text=diff["text"],
    )

    return _preview_envelope(
        status=status,
        available=True,
        resolution=resolution,
        process=process,
        source_file=_source_file_summary(current_bytes, current_text),
        parse=parse,
        proposal=proposal,
        diff=diff,
        fingerprints=fingerprint,
    )


def apply_pcsx2_keyboard_config(
    drive_root: PathValue,
    *,
    manifest: Optional[Mapping[str, Any]] = None,
    preview_hash: str,
    expected_target_hash: str,
    expected_proposed_hash: str,
    expected_diff_hash: str,
    correlation_id: Optional[str] = None,
    operator_id: Optional[str] = None,
    process_names: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Apply the V1 Keyboard/Pad1 proposal after preview fingerprint checks."""

    root = Path(drive_root).resolve()
    safe_correlation_id = _safe_id(correlation_id, "pcsx2-apply")
    safe_operator_id = str(operator_id).strip() if operator_id not in (None, "") else None
    process = _process_status(process_names)
    if process["pcsx2_running"]:
        return _apply_envelope(
            status="blocked_process_running",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            process=process,
            warnings=[{"reason": process["reason"]}],
        )

    preview = preview_pcsx2_keyboard_config(
        root,
        manifest=manifest,
        process_names=process_names,
    )
    if preview["status"] not in {"proposed", "no_changes"} or preview.get("available") is not True:
        return _apply_envelope(
            status="rejected",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            preview=preview,
            process=process,
            warnings=[{"reason": "PCSX2 apply requires a valid preview first."}],
        )

    conflict = _fingerprint_conflict(
        supplied={
            "preview_hash": preview_hash,
            "target_hash": expected_target_hash,
            "proposed_hash": expected_proposed_hash,
            "diff_hash": expected_diff_hash,
        },
        computed=preview["fingerprints"],
    )
    if conflict:
        return _apply_envelope(
            status="fingerprint_mismatch",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            preview=preview,
            process=process,
            fingerprint=conflict,
            warnings=[{"reason": "PCSX2 apply rejected because the preview fingerprint changed."}],
        )

    resolution = resolve_pcsx2_keyboard_target(root, manifest=manifest)
    if resolution["status"] != "ready":
        return _apply_envelope(
            status="rejected",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            preview=preview,
            process=process,
            warnings=[{"reason": resolution["reason"]}],
        )

    target_path = Path(str(resolution["target_path"]))
    original_bytes = target_path.read_bytes()
    proposed_text = build_pcsx2_keyboard_proposed_text(_decode_ini_bytes(original_bytes))
    proposed_bytes = proposed_text.encode("utf-8")

    backup = create_pcsx2_keyboard_backup(
        root,
        target_path,
        operation="apply",
        correlation_id=safe_correlation_id,
    )
    if backup["status"] != "backed_up":
        return _apply_envelope(
            status="backup_failed",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            preview=preview,
            process=process,
            backup=backup,
            warnings=[{"reason": "PCSX2 apply rejected because backup creation failed."}],
        )

    if preview["status"] == "no_changes":
        validation = validate_pcsx2_keyboard_file(target_path)
        return _apply_envelope(
            status="no_changes",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            preview=preview,
            process=process,
            backup=backup,
            validation=validation,
            target_relative_path=resolution["target_relative_path"],
            write_completed=False,
        )

    try:
        target_path.write_bytes(proposed_bytes)
    except OSError as exc:
        return _apply_envelope(
            status="write_failed",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            preview=preview,
            process=process,
            backup=backup,
            target_relative_path=resolution["target_relative_path"],
            warnings=[{"reason": f"Could not write PCSX2.ini: {exc}"}],
        )

    validation = validate_pcsx2_keyboard_file(target_path)
    if validation["status"] != "passed":
        rollback = _restore_original_bytes(target_path, original_bytes)
        return _apply_envelope(
            status="validation_failed",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            preview=preview,
            process=process,
            backup=backup,
            validation=validation,
            rollback=rollback,
            target_relative_path=resolution["target_relative_path"],
            write_completed=True,
            warnings=[{"reason": "PCSX2 apply validation failed; original bytes were restored."}],
        )

    return _apply_envelope(
        status="applied",
        correlation_id=safe_correlation_id,
        operator_id=safe_operator_id,
        preview=preview,
        process=process,
        backup=backup,
        validation=validation,
        target_relative_path=resolution["target_relative_path"],
        write_completed=True,
        post_write_hash=validation.get("file_sha256"),
    )


def restore_pcsx2_keyboard_backup(
    drive_root: PathValue,
    *,
    manifest: Optional[Mapping[str, Any]] = None,
    backup_metadata_path: PathValue,
    backup_path: Optional[PathValue] = None,
    target_path: Optional[PathValue] = None,
    correlation_id: Optional[str] = None,
    operator_id: Optional[str] = None,
    process_names: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Restore a PCSX2 Keyboard/Pad1 backup using explicit metadata."""

    root = Path(drive_root).resolve()
    safe_correlation_id = _safe_id(correlation_id, "pcsx2-restore")
    safe_operator_id = str(operator_id).strip() if operator_id not in (None, "") else None
    process = _process_status(process_names)
    if process["pcsx2_running"]:
        return _restore_envelope(
            status="blocked_process_running",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            process=process,
            warnings=[{"reason": process["reason"]}],
        )

    resolution = resolve_pcsx2_keyboard_target(root, manifest=manifest)
    if resolution["status"] != "ready":
        return _restore_envelope(
            status="rejected",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            process=process,
            warnings=[{"reason": resolution["reason"]}],
        )

    if target_path not in (None, ""):
        target_rel = _safe_relative_request_path(str(target_path))
        if target_rel != PCSX2_TARGET_RELATIVE_TEXT:
            return _restore_envelope(
                status="rejected",
                correlation_id=safe_correlation_id,
                operator_id=safe_operator_id,
                process=process,
                warnings=[{"reason": "PCSX2 restore target_path must be the exact portable PCSX2.ini."}],
            )

    metadata_error, metadata_file = _resolve_backup_metadata_path(root, backup_metadata_path)
    if metadata_error:
        return _restore_envelope(
            status="metadata_mismatch",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            process=process,
            warnings=[{"reason": metadata_error}],
        )

    metadata, metadata_error = _load_backup_metadata(metadata_file)
    if metadata_error:
        return _restore_envelope(
            status="metadata_mismatch",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            process=process,
            backup_metadata_path=_relative_path_text(root, metadata_file),
            warnings=[{"reason": metadata_error}],
        )

    metadata_error, backup_file = _backup_path_from_metadata(
        root,
        metadata,
        supplied_backup_path=backup_path,
    )
    if metadata_error:
        return _restore_envelope(
            status="metadata_mismatch",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            process=process,
            backup_metadata_path=_relative_path_text(root, metadata_file),
            warnings=[{"reason": metadata_error}],
        )
    if not backup_file.exists():
        return _restore_envelope(
            status="backup_missing",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            process=process,
            backup_metadata_path=_relative_path_text(root, metadata_file),
            backup_path=_relative_path_text(root, backup_file),
            warnings=[{"reason": "PCSX2 backup file is missing."}],
        )

    target = Path(str(resolution["target_path"]))
    pre_restore_bytes = target.read_bytes()
    pre_restore_backup = create_pcsx2_keyboard_backup(
        root,
        target,
        operation="pre_restore",
        correlation_id=safe_correlation_id,
    )
    if pre_restore_backup["status"] != "backed_up":
        return _restore_envelope(
            status="pre_restore_backup_failed",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            process=process,
            backup_metadata_path=_relative_path_text(root, metadata_file),
            backup_path=_relative_path_text(root, backup_file),
            pre_restore_backup=pre_restore_backup,
            warnings=[{"reason": "PCSX2 restore rejected because pre-restore backup failed."}],
        )

    backup_bytes = backup_file.read_bytes()
    try:
        target.write_bytes(backup_bytes)
    except OSError as exc:
        return _restore_envelope(
            status="write_failed",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            process=process,
            backup_metadata_path=_relative_path_text(root, metadata_file),
            backup_path=_relative_path_text(root, backup_file),
            pre_restore_backup=pre_restore_backup,
            warnings=[{"reason": f"Could not restore PCSX2.ini: {exc}"}],
        )

    validation = validate_pcsx2_keyboard_file(
        target,
        expected_file_sha256=str(metadata.get("backup_sha256") or ""),
        require_v1_bindings=False,
    )
    if validation["status"] != "passed":
        rollback = _restore_original_bytes(target, pre_restore_bytes)
        return _restore_envelope(
            status="validation_failed",
            correlation_id=safe_correlation_id,
            operator_id=safe_operator_id,
            process=process,
            backup_metadata_path=_relative_path_text(root, metadata_file),
            backup_path=_relative_path_text(root, backup_file),
            pre_restore_backup=pre_restore_backup,
            validation=validation,
            rollback=rollback,
            write_completed=True,
            warnings=[{"reason": "PCSX2 restore validation failed; pre-restore bytes were restored."}],
        )

    return _restore_envelope(
        status="restored",
        correlation_id=safe_correlation_id,
        operator_id=safe_operator_id,
        process=process,
        backup_metadata_path=_relative_path_text(root, metadata_file),
        backup_path=_relative_path_text(root, backup_file),
        pre_restore_backup=pre_restore_backup,
        validation=validation,
        write_completed=True,
    )


def resolve_pcsx2_keyboard_target(
    drive_root: PathValue,
    *,
    manifest: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    root = Path(drive_root).resolve()
    target = root / PCSX2_TARGET_RELATIVE_PATH
    resolved_target = target.resolve()

    try:
        resolved_relative = _relative_path_text(root, resolved_target)
    except ValueError:
        return _resolution(
            "outside_root",
            reason="Portable PCSX2.ini resolves outside AA_DRIVE_ROOT.",
        )

    if resolved_relative.casefold() != PCSX2_TARGET_RELATIVE_TEXT.casefold():
        return _resolution(
            "outside_exact_target",
            reason="PCSX2 V1 accepts only LaunchBox/Emulators/PCSX2/inis/PCSX2.ini.",
        )
    if not target.exists():
        return _resolution(
            "missing",
            reason="Portable PCSX2.ini is missing at the exact supported path.",
            target_relative_path=PCSX2_TARGET_RELATIVE_TEXT,
        )
    if not target.is_file():
        return _resolution(
            "invalid_target",
            reason="Portable PCSX2.ini target is not a file.",
            target_relative_path=PCSX2_TARGET_RELATIVE_TEXT,
        )

    sanctioned_paths = list((manifest or {}).get("sanctioned_paths") or [])
    if not _manifest_sanctions_exact_target(sanctioned_paths) or not is_allowed_file(target, root, sanctioned_paths):
        return _resolution(
            "blocked_unsanctioned",
            reason="Portable PCSX2.ini is not sanctioned by manifest.",
            target_relative_path=PCSX2_TARGET_RELATIVE_TEXT,
        )

    return _resolution(
        "ready",
        reason="Portable PCSX2.ini resolved to the exact sanctioned root-relative target.",
        target_path=target,
        target_relative_path=PCSX2_TARGET_RELATIVE_TEXT,
    )


def _manifest_sanctions_exact_target(sanctioned_paths: Iterable[Any]) -> bool:
    expected = PCSX2_TARGET_RELATIVE_TEXT.casefold()
    for raw_path in sanctioned_paths:
        candidate = str(raw_path or "").replace("\\", "/").strip().strip("/")
        if candidate.casefold() == expected:
            return True
    return False


def parse_pcsx2_keyboard_ini(text: str) -> Dict[str, Any]:
    section_counts = {section: 0 for section in PCSX2_MANAGED_SECTIONS}
    values: Dict[str, Dict[str, str]] = {section: {} for section in PCSX2_MANAGED_SECTIONS}
    value_lists: Dict[str, Dict[str, List[str]]] = {
        section: {} for section in PCSX2_MANAGED_SECTIONS
    }
    current_section = ""

    for raw_line in text.splitlines():
        stripped = raw_line.strip().lstrip("\ufeff")
        if not stripped or stripped.startswith(("#", ";", "//")):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            current_section = stripped[1:-1].strip()
            for section in PCSX2_MANAGED_SECTIONS:
                if current_section.casefold() == section.casefold():
                    section_counts[section] += 1
                    current_section = section
                    break
            continue
        if current_section not in PCSX2_MANAGED_SECTIONS or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        if key:
            normalized_value = value.strip().strip('"')
            values[current_section][key] = normalized_value
            value_lists[current_section].setdefault(key, []).append(normalized_value)

    return {
        "section_counts": section_counts,
        "input_sources": values["InputSources"],
        "pad1": values["Pad1"],
        "input_source_values": value_lists["InputSources"],
        "pad1_values": value_lists["Pad1"],
    }


def build_pcsx2_keyboard_proposed_text(current_text: str) -> str:
    return _patch_ini_sections(
        current_text,
        {
            "InputSources": PCSX2_INPUT_SOURCE_UPDATES,
            "Pad1": PCSX2_PAD1_BINDING_VALUES,
        },
    )


def validate_pcsx2_keyboard_file(
    target_path: Path,
    *,
    expected_file_sha256: Optional[str] = None,
    require_v1_bindings: bool = True,
) -> Dict[str, Any]:
    try:
        current_bytes = target_path.read_bytes()
    except OSError as exc:
        return {
            "status": "failed",
            "strategy": "pcsx2_keyboard_ini_readback",
            "verified": [],
            "failed": [{"key": "file", "expected": "readable", "actual": str(exc)}],
        }

    current_hash = _sha256_bytes(current_bytes)
    text = _decode_ini_bytes(current_bytes)
    parsed = parse_pcsx2_keyboard_ini(text)
    failed: List[Dict[str, str]] = []
    verified: List[str] = []

    for section in PCSX2_MANAGED_SECTIONS:
        count = int(parsed["section_counts"].get(section) or 0)
        if count != 1:
            failed.append(
                {
                    "key": f"duplicate_sections/{section}",
                    "expected": "exactly one section",
                    "actual": str(count),
                }
            )

    if require_v1_bindings:
        for key, expected in PCSX2_INPUT_SOURCE_UPDATES.items():
            actual_values = parsed["input_source_values"].get(key, [])
            readback_key = f"InputSources/{key}"
            if actual_values == [expected]:
                verified.append(readback_key)
            else:
                failed.append(
                    {
                        "key": readback_key,
                        "expected": str([expected]),
                        "actual": str(actual_values),
                    }
                )

        for key, expected_values in PCSX2_PAD1_BINDING_VALUES.items():
            actual_values = parsed["pad1_values"].get(key, [])
            readback_key = f"Pad1/{key}"
            if actual_values == expected_values:
                verified.append(readback_key)
            else:
                failed.append(
                    {
                        "key": readback_key,
                        "expected": str(expected_values),
                        "actual": str(actual_values),
                    }
                )

    if expected_file_sha256 and current_hash != expected_file_sha256:
        failed.append(
            {
                "key": "file_sha256",
                "expected": expected_file_sha256,
                "actual": current_hash,
            }
        )

    return {
        "status": "passed" if not failed else "failed",
        "strategy": "pcsx2_keyboard_ini_readback",
        "file_sha256": current_hash,
        "verified": verified,
        "failed": failed,
    }


def create_pcsx2_keyboard_backup(
    drive_root: Path,
    target_path: Path,
    *,
    operation: str,
    correlation_id: Optional[str],
) -> Dict[str, Any]:
    root = Path(drive_root).resolve()
    try:
        target_relative = _relative_path_text(root, target_path)
    except ValueError:
        return {"status": "rejected", "warnings": [{"reason": "Backup target is outside drive root."}]}
    if target_relative.casefold() != PCSX2_TARGET_RELATIVE_TEXT.casefold():
        return {"status": "rejected", "warnings": [{"reason": "Backup target is not the exact PCSX2.ini."}]}
    if not target_path.exists():
        return {"status": "missing", "warnings": [{"reason": "Backup target is missing."}]}

    try:
        source_bytes = target_path.read_bytes()
        now = datetime.now(timezone.utc)
        timestamp = now.strftime("%Y%m%dT%H%M%S%fZ")
        date_dir = now.strftime("%Y%m%d")
        backup_dir = root / PCSX2_BACKUP_ROOT / date_dir
        backup_dir.mkdir(parents=True, exist_ok=True)
        safe_operation = _safe_filename_part(operation)
        backup_path = backup_dir / f"{timestamp}_{safe_operation}_PCSX2.ini.bak"
        metadata_path = backup_path.with_name(f"{backup_path.name}.metadata.json")
        shutil.copy2(target_path, backup_path)
        backup_hash = _sha256_bytes(source_bytes)
        metadata = {
            "helper_id": BACKUP_HELPER_ID,
            "emulator": "pcsx2",
            "config_type": "keyboard_pad1_ini",
            "operation": operation,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "correlation_id": correlation_id,
            "target_relative_path": target_relative,
            "backup_relative_path": _relative_path_text(root, backup_path),
            "backup_sha256": backup_hash,
            "source_size_bytes": len(source_bytes),
        }
        metadata_path.write_text(
            json.dumps(metadata, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        return {
            "status": "failed",
            "warnings": [{"reason": f"Could not create PCSX2 backup: {exc}"}],
        }

    return {
        "status": "backed_up",
        "helper_id": BACKUP_HELPER_ID,
        "target_relative_path": target_relative,
        "backup_path": _relative_path_text(root, backup_path),
        "backup_metadata_path": _relative_path_text(root, metadata_path),
        "backup_sha256": backup_hash,
    }


def is_pcsx2_running(process_names: Optional[Iterable[str]] = None) -> bool:
    if process_names is not None:
        return _names_include_pcsx2(process_names)

    try:
        import psutil  # type: ignore

        names = []
        for process in psutil.process_iter(["name"]):
            try:
                names.append(str(process.info.get("name") or ""))
            except (psutil.Error, OSError):
                continue
        return _names_include_pcsx2(names)
    except Exception:
        return _fallback_process_scan()


def _process_status(process_names: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    running = is_pcsx2_running(process_names)
    reason = (
        "PCSX2.exe is running; close PCSX2 before apply or restore."
        if running
        else None
    )
    return {
        "pcsx2_running": running,
        "apply_restore_blocked": running,
        "reason": reason,
    }


def _names_include_pcsx2(process_names: Iterable[str]) -> bool:
    for name in process_names:
        normalized = str(name or "").strip().casefold()
        if normalized in PCSX2_PROCESS_NAMES:
            return True
        for process_name in PCSX2_PROCESS_NAMES:
            if f'"{process_name}"' in normalized:
                return True
    return False


def _fallback_process_scan() -> bool:
    commands = [
        ["tasklist", "/FO", "CSV", "/NH"],
        ["ps", "-A", "-o", "comm="],
    ]
    for command in commands:
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if completed.returncode == 0 and _names_include_pcsx2(completed.stdout.splitlines()):
            return True
    return False


def _patch_ini_sections(
    current_text: str,
    section_updates: Mapping[str, Mapping[str, Union[str, List[str]]]],
) -> str:
    lines = current_text.splitlines()
    pending = {
        section: {key: _ini_update_values(value) for key, value in updates.items()}
        for section, updates in section_updates.items()
    }
    seen_sections: set[str] = set()
    current_section = ""
    output: List[str] = []

    def canonical_section(name: str) -> str:
        for section in section_updates:
            if name.casefold() == section.casefold():
                return section
        return name

    def flush_missing(section: str) -> None:
        updates = pending.get(section)
        if not updates:
            return
        for key, values in updates.items():
            for value in values:
                output.append(f"{key} = {value}")
        updates.clear()

    for raw_line in lines:
        stripped = raw_line.strip().lstrip("\ufeff")
        if stripped.startswith("[") and stripped.endswith("]"):
            flush_missing(current_section)
            current_section = canonical_section(stripped[1:-1].strip())
            seen_sections.add(current_section)
            output.append(raw_line)
            continue

        key = _ini_line_key(stripped)
        updates = pending.get(current_section)
        if key and updates is not None and key in updates:
            for value in updates.pop(key):
                output.append(f"{key} = {value}")
            continue
        if key and current_section in section_updates and key in section_updates[current_section]:
            continue
        output.append(raw_line)

    flush_missing(current_section)

    for section, updates in pending.items():
        if section in seen_sections or not updates:
            continue
        if output and output[-1].strip():
            output.append("")
        output.append(f"[{section}]")
        for key, values in updates.items():
            for value in values:
                output.append(f"{key} = {value}")

    return "\n".join(output).rstrip() + "\n"


def _ini_update_values(value: Union[str, List[str]]) -> List[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    return [str(value)]


def _ini_line_key(stripped_line: str) -> Optional[str]:
    if not stripped_line or stripped_line.startswith(("#", ";", "//", "[")):
        return None
    if "=" not in stripped_line:
        return None
    key, _value = stripped_line.split("=", 1)
    return key.strip() or None


def _preview_envelope(
    *,
    status: str,
    available: bool,
    resolution: Mapping[str, Any],
    process: Mapping[str, Any],
    source_file: Optional[Mapping[str, Any]] = None,
    parse: Optional[Mapping[str, Any]] = None,
    proposal: Optional[Mapping[str, Any]] = None,
    diff: Optional[Mapping[str, Any]] = None,
    fingerprints: Optional[Mapping[str, Any]] = None,
    warnings: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    target_relative_path = resolution.get("target_relative_path") or PCSX2_TARGET_RELATIVE_TEXT
    return {
        "status": status,
        "available": available,
        "preview_kind": "pcsx2_keyboard_pad1_preview_diff",
        "emulator": "pcsx2",
        "display_name": "PCSX2",
        "config_type": "keyboard_pad1_ini",
        "target_relative_path": target_relative_path,
        "path": target_relative_path,
        "source_file": dict(source_file or _source_file_not_read(target_relative_path)),
        "parse": dict(parse or _empty_parse()),
        "proposal": dict(proposal or _empty_proposal()),
        "diff": dict(diff or _empty_diff(target_relative_path)),
        "fingerprints": dict(fingerprints or _empty_fingerprints()),
        "warnings": list(warnings or []),
        "process": dict(process),
        "apply_restore_blocked": bool(process.get("apply_restore_blocked")) or status not in {"proposed", "no_changes"},
        "apply_restore_block_reason": process.get("reason") if process.get("apply_restore_blocked") else None,
        "safety": {
            "reads_files": bool(source_file),
            "writes_live_config": False,
            "uses_generic_writer": False,
            "uses_generic_cascade": False,
            "user_profile_paths_allowed": False,
            "target_must_be_root_relative": True,
        },
        "provenance": {
            "mapping_source": "pcsx2_generic_keyboard_plus_sdl0",
            "mapping_scope": "Keyboard fallback plus SDL-0 Pad1",
            "uses_chuck_pin_values": False,
            "implements_sdl_or_xinput": True,
            "helper_id": PREVIEW_HELPER_ID,
        },
    }


def _apply_envelope(
    *,
    status: str,
    correlation_id: str,
    operator_id: Optional[str],
    process: Mapping[str, Any],
    preview: Optional[Mapping[str, Any]] = None,
    backup: Optional[Mapping[str, Any]] = None,
    validation: Optional[Mapping[str, Any]] = None,
    rollback: Optional[Mapping[str, Any]] = None,
    fingerprint: Optional[Mapping[str, Any]] = None,
    target_relative_path: Optional[str] = None,
    write_completed: bool = False,
    post_write_hash: Optional[str] = None,
    warnings: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    return {
        "status": status,
        "emulator": "pcsx2",
        "config_type": "keyboard_pad1_ini",
        "correlation_id": correlation_id,
        "operator_id": operator_id,
        "target_relative_path": target_relative_path or PCSX2_TARGET_RELATIVE_TEXT,
        "preview": dict(preview) if isinstance(preview, Mapping) else None,
        "backup": dict(backup) if isinstance(backup, Mapping) else None,
        "validation": dict(validation or {"status": "not_run"}),
        "rollback": dict(rollback or {"available": False}),
        "fingerprint": dict(fingerprint) if isinstance(fingerprint, Mapping) else None,
        "process": dict(process),
        "write_completed": write_completed,
        "post_write_hash": post_write_hash,
        "warnings": list(warnings or []),
        "safety": {
            "writes_live_config": write_completed,
            "creates_backup": bool(backup and backup.get("status") == "backed_up"),
            "uses_generic_writer": False,
            "uses_generic_cascade": False,
            "requires_pcsx2_closed": True,
        },
    }


def _restore_envelope(
    *,
    status: str,
    correlation_id: str,
    operator_id: Optional[str],
    process: Mapping[str, Any],
    backup_metadata_path: Optional[str] = None,
    backup_path: Optional[str] = None,
    pre_restore_backup: Optional[Mapping[str, Any]] = None,
    validation: Optional[Mapping[str, Any]] = None,
    rollback: Optional[Mapping[str, Any]] = None,
    write_completed: bool = False,
    warnings: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    return {
        "status": status,
        "emulator": "pcsx2",
        "config_type": "keyboard_pad1_ini",
        "correlation_id": correlation_id,
        "operator_id": operator_id,
        "target_relative_path": PCSX2_TARGET_RELATIVE_TEXT,
        "backup_metadata_path": backup_metadata_path,
        "backup_path": backup_path,
        "pre_restore_backup": dict(pre_restore_backup) if isinstance(pre_restore_backup, Mapping) else None,
        "validation": dict(validation or {"status": "not_run"}),
        "rollback": dict(rollback or {"available": False}),
        "process": dict(process),
        "write_completed": write_completed,
        "warnings": list(warnings or []),
        "safety": {
            "writes_live_config": write_completed,
            "creates_pre_restore_backup": bool(pre_restore_backup and pre_restore_backup.get("status") == "backed_up"),
            "uses_generic_writer": False,
            "uses_generic_cascade": False,
            "requires_pcsx2_closed": True,
        },
    }


def _resolution(
    status: str,
    *,
    reason: str,
    target_path: Optional[Path] = None,
    target_relative_path: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "status": status,
        "reason": reason,
        "target_path": str(target_path) if target_path else None,
        "target_relative_path": target_relative_path,
    }


def _source_file_not_read(path: str) -> Dict[str, Any]:
    return {
        "read_attempted": False,
        "path": path,
        "read_encoding": None,
        "byte_count": 0,
        "line_count": 0,
        "content_sha256": None,
    }


def _source_file_summary(current_bytes: bytes, current_text: str) -> Dict[str, Any]:
    return {
        "read_attempted": True,
        "path": PCSX2_TARGET_RELATIVE_TEXT,
        "read_encoding": "utf-8",
        "byte_count": len(current_bytes),
        "line_count": len(current_text.splitlines()),
        "content_sha256": _sha256_bytes(current_bytes),
    }


def _empty_parse() -> Dict[str, Any]:
    return {
        "section_counts": {section: 0 for section in PCSX2_MANAGED_SECTIONS},
        "input_sources": {},
        "pad1": {},
        "input_source_values": {},
        "pad1_values": {},
    }


def _empty_proposal() -> Dict[str, Any]:
    return {
        "status": "not_available",
        "binding_authority": "keyboard_sdl_ini",
        "player_scope": "Pad1",
        "map_source": "pcsx2_generic_keyboard_plus_sdl0",
        "change_count": 0,
        "changes": [],
        "pad1_bindings": dict(PCSX2_PAD1_KEYBOARD_BINDINGS),
        "pad1_binding_values": {
            key: list(values) for key, values in PCSX2_PAD1_BINDING_VALUES.items()
        },
        "input_source_updates": dict(PCSX2_INPUT_SOURCE_UPDATES),
    }


def _proposal_summary(current_text: str, proposed_text: str) -> Dict[str, Any]:
    current = parse_pcsx2_keyboard_ini(current_text)
    proposed = parse_pcsx2_keyboard_ini(proposed_text)
    changes: List[Dict[str, str]] = []

    for key, value in PCSX2_INPUT_SOURCE_UPDATES.items():
        before = current["input_source_values"].get(key, [])
        after = proposed["input_source_values"].get(key, [])
        if before != after:
            changes.append({"section": "InputSources", "key": key, "before": str(before), "after": after})

    for key, value in PCSX2_PAD1_BINDING_VALUES.items():
        before = current["pad1_values"].get(key, [])
        after = proposed["pad1_values"].get(key, [])
        if before != after:
            changes.append({"section": "Pad1", "key": key, "before": str(before), "after": after})

    return {
        "status": "no_changes" if not changes else "proposed",
        "binding_authority": "keyboard_sdl_ini",
        "player_scope": "Pad1",
        "map_source": "pcsx2_generic_keyboard_plus_sdl0",
        "change_count": len(changes),
        "changes": changes,
        "pad1_bindings": dict(PCSX2_PAD1_KEYBOARD_BINDINGS),
        "pad1_sdl_bindings": dict(PCSX2_PAD1_SDL_BINDINGS),
        "pad1_binding_values": {
            key: list(values) for key, values in PCSX2_PAD1_BINDING_VALUES.items()
        },
        "input_source_updates": dict(PCSX2_INPUT_SOURCE_UPDATES),
    }


def _empty_diff(path: Optional[str]) -> Dict[str, Any]:
    return {"path": path, "has_changes": False, "text": "", "line_count": 0}


def _unified_diff(current_text: str, proposed_text: str, path: str) -> Dict[str, Any]:
    diff_lines = list(
        difflib.unified_diff(
            current_text.splitlines(),
            proposed_text.splitlines(),
            fromfile=f"{path} (current)",
            tofile=f"{path} (proposed)",
            lineterm="",
        )
    )
    diff_text = "\n".join(diff_lines)
    return {
        "path": path,
        "has_changes": bool(diff_lines),
        "text": diff_text,
        "line_count": len(diff_lines),
    }


def _preview_fingerprint(
    *,
    status: str,
    target_relative_path: str,
    target_hash: str,
    proposed_text: str,
    diff_text: str,
) -> Dict[str, str]:
    proposed_hash = _sha256_text(proposed_text)
    diff_hash = _sha256_text(diff_text)
    preview_hash = _stable_hash(
        {
            "status": status,
            "target_relative_path": target_relative_path,
            "target_hash": target_hash,
            "proposed_hash": proposed_hash,
            "diff_hash": diff_hash,
            "pad1_binding_values": PCSX2_PAD1_BINDING_VALUES,
            "input_source_updates": PCSX2_INPUT_SOURCE_UPDATES,
        }
    )
    return {
        "preview_hash": preview_hash,
        "target_hash": target_hash,
        "proposed_hash": proposed_hash,
        "diff_hash": diff_hash,
    }


def _empty_fingerprints() -> Dict[str, Optional[str]]:
    return {
        "preview_hash": None,
        "target_hash": None,
        "proposed_hash": None,
        "diff_hash": None,
    }


def _fingerprint_conflict(
    *,
    supplied: Mapping[str, str],
    computed: Mapping[str, str],
) -> Optional[Dict[str, Any]]:
    mismatches = [
        key
        for key in ("preview_hash", "target_hash", "proposed_hash", "diff_hash")
        if supplied.get(key) != computed.get(key)
    ]
    if not mismatches:
        return None
    return {
        "supplied": dict(supplied),
        "computed": dict(computed),
        "mismatches": mismatches,
    }


def _duplicate_section_warnings(parse: Mapping[str, Any]) -> List[Dict[str, str]]:
    warnings: List[Dict[str, str]] = []
    counts = parse.get("section_counts") if isinstance(parse, Mapping) else {}
    for section in PCSX2_MANAGED_SECTIONS:
        count = int((counts or {}).get(section) or 0)
        if count != 1:
            warnings.append(
                {
                    "reason": f"PCSX2.ini must contain exactly one [{section}] section; found {count}."
                }
            )
    return warnings


def _restore_original_bytes(target_path: Path, original_bytes: bytes) -> Dict[str, Any]:
    expected_hash = _sha256_bytes(original_bytes)
    try:
        target_path.write_bytes(original_bytes)
        restored_hash = _sha256_bytes(target_path.read_bytes())
    except OSError as exc:
        return {
            "available": False,
            "status": "failed",
            "reason": f"Rollback write failed: {exc}",
            "expected_sha256": expected_hash,
            "restored_sha256": None,
        }
    return {
        "available": True,
        "status": "restored" if restored_hash == expected_hash else "hash_mismatch",
        "reason": None if restored_hash == expected_hash else "Rollback bytes hash mismatch.",
        "expected_sha256": expected_hash,
        "restored_sha256": restored_hash,
    }


def _resolve_backup_metadata_path(
    root: Path,
    metadata_path: PathValue,
) -> Tuple[Optional[str], Optional[Path]]:
    raw = str(metadata_path or "").strip()
    rel = _safe_relative_request_path(raw)
    if not rel:
        return "backup_metadata_path must be a root-relative path.", None
    if not rel.startswith(PCSX2_BACKUP_ROOT.as_posix() + "/") or not rel.endswith(".metadata.json"):
        return "backup_metadata_path must point under .aa/backups/pcsx2/keyboard.", None
    candidate = (root / rel).resolve()
    try:
        _relative_path_text(root, candidate)
    except ValueError:
        return "backup_metadata_path resolves outside AA_DRIVE_ROOT.", candidate
    return None, candidate


def _load_backup_metadata(metadata_path: Optional[Path]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    if metadata_path is None or not metadata_path.exists():
        return None, "PCSX2 backup metadata file is missing."
    try:
        payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"PCSX2 backup metadata is unreadable: {exc}"
    if not isinstance(payload, dict):
        return None, "PCSX2 backup metadata must be a JSON object."
    if payload.get("helper_id") != BACKUP_HELPER_ID:
        return None, "PCSX2 backup metadata helper_id is not recognized."
    if payload.get("target_relative_path") != PCSX2_TARGET_RELATIVE_TEXT:
        return None, "PCSX2 backup metadata does not target the portable PCSX2.ini."
    if not payload.get("backup_relative_path") or not payload.get("backup_sha256"):
        return None, "PCSX2 backup metadata is missing backup path or hash."
    return payload, None


def _backup_path_from_metadata(
    root: Path,
    metadata: Mapping[str, Any],
    *,
    supplied_backup_path: Optional[PathValue],
) -> Tuple[Optional[str], Optional[Path]]:
    metadata_backup_rel = _safe_relative_request_path(str(metadata.get("backup_relative_path") or ""))
    if not metadata_backup_rel:
        return "PCSX2 backup metadata contains an invalid backup path.", None
    if not metadata_backup_rel.startswith(PCSX2_BACKUP_ROOT.as_posix() + "/"):
        return "PCSX2 backup file must be under .aa/backups/pcsx2/keyboard.", None

    if supplied_backup_path not in (None, ""):
        supplied_rel = _safe_relative_request_path(str(supplied_backup_path))
        if supplied_rel != metadata_backup_rel:
            return "Supplied backup_path does not match PCSX2 backup metadata.", None

    candidate = (root / metadata_backup_rel).resolve()
    try:
        _relative_path_text(root, candidate)
    except ValueError:
        return "PCSX2 backup path resolves outside AA_DRIVE_ROOT.", candidate

    return None, candidate


def _safe_relative_request_path(raw: str) -> Optional[str]:
    text = raw.replace("\\", "/").strip()
    if not text or text.startswith("/") or ":" in text or text.startswith("//"):
        return None
    parts = []
    for part in text.split("/"):
        if part in {"", ".", ".."}:
            return None
        parts.append(part)
    return "/".join(parts)


def _decode_ini_bytes(data: bytes) -> str:
    return data.decode("utf-8-sig", errors="replace")


def _relative_path_text(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _stable_hash(payload: Any) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _safe_id(value: Optional[str], fallback: str) -> str:
    text = str(value or "").strip()
    if not text:
        return fallback
    safe = "".join(char for char in text if char.isalnum() or char in "-_.")
    return safe[:96] or fallback


def _safe_filename_part(value: str) -> str:
    text = "".join(char if char.isalnum() or char in "-_" else "_" for char in value)
    return text[:48] or "backup"
