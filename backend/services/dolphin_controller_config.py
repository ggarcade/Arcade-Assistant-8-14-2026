from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple, Union


PathValue = Union[str, Path]

DOLPHIN_DOMAIN_ID = "dolphin"
DISCOVERY_HELPER_ID = "dolphin_controller_config_discovery_v1"


# Slice A is discovery only. These are portable, drive-root-relative candidates
# for Dolphin's GameCube pad controller file. Dolphin.ini is kept as context so
# reviewers can see why it is not selected as the future controller-write target.
DOLPHIN_CONTROLLER_CONFIG_CANDIDATES: Tuple[Dict[str, Any], ...] = (
    {
        "relative_path": Path("LaunchBox") / "Emulators" / "dolphin-2412-x64" / "Dolphin-x64" / "User" / "Config" / "GCPadNew.ini",
        "label": "LaunchBox Dolphin-Controller GCPadNew.ini",
        "purpose": "Preferred GameCube pad controller config for the LaunchBox Nintendo GameCube default emulator.",
        "eligible_for_future_apply": True,
    },
    {
        "relative_path": Path("LaunchBox") / "Emulators" / "dolphin-emu" / "dolphin-emu" / "User" / "Config" / "GCPadNew.ini",
        "label": "LaunchBox dolphin-emu GCPadNew.ini",
        "purpose": "Portable Dolphin config for alternate LaunchBox Dolphin installs.",
        "eligible_for_future_apply": True,
    },
    {
        "relative_path": Path("Emulators") / "Dolphin Tri-Force" / "User" / "Config" / "GCPadNew.ini",
        "label": "Dolphin Tri-Force portable GCPadNew.ini",
        "purpose": "GameCube pad controller config for the in-drive Dolphin Tri-Force install.",
        "eligible_for_future_apply": True,
    },
    {
        "relative_path": Path("Emulators") / "Dolphin" / "User" / "Config" / "GCPadNew.ini",
        "label": "Dolphin portable GCPadNew.ini",
        "purpose": "Preferred GameCube pad controller config for a generic in-drive Dolphin install.",
        "eligible_for_future_apply": True,
    },
    {
        "relative_path": Path("LaunchBox") / "Emulators" / "Dolphin Tri-Force" / "User" / "Config" / "GCPadNew.ini",
        "label": "LaunchBox Dolphin Tri-Force portable GCPadNew.ini",
        "purpose": "Preferred GameCube pad controller config when Dolphin is installed under LaunchBox.",
        "eligible_for_future_apply": True,
    },
    {
        "relative_path": Path("LaunchBox") / "Emulators" / "Dolphin" / "User" / "Config" / "GCPadNew.ini",
        "label": "LaunchBox Dolphin portable GCPadNew.ini",
        "purpose": "Preferred GameCube pad controller config for a generic LaunchBox Dolphin install.",
        "eligible_for_future_apply": True,
    },
    {
        "relative_path": Path("Emulators") / "Dolphin Tri-Force" / "User" / "Config" / "Dolphin.ini",
        "label": "Dolphin Tri-Force portable Dolphin.ini",
        "purpose": "Dolphin application config context. It is not the preferred GameCube pad config target.",
        "eligible_for_future_apply": False,
    },
)

USER_PROFILE_PATH_MARKERS = (
    "~",
    "%userprofile%",
    "%appdata%",
    "appdata/",
    "users/",
    "documents/",
    "library/application support/",
)


def find_dolphin_controller_config_candidates(
    drive_root: Path,
    *,
    additional_candidate_paths: Optional[Iterable[PathValue]] = None,
) -> Dict[str, Any]:
    """Return read-only Dolphin controller config discovery metadata.

    The helper only evaluates deterministic candidate paths. It does not open
    config files, parse INI text, create folders, write files, call adapters,
    call generate-configs, or inspect Chuck's controls.json.
    """

    root = Path(drive_root).resolve()
    candidate_paths: List[Dict[str, Any]] = []
    rejected_paths: List[Dict[str, Any]] = []
    seen_paths: set[str] = set()

    for candidate in _candidate_definitions(additional_candidate_paths):
        evaluated = _evaluate_candidate(root, candidate)
        if evaluated.get("accepted"):
            resolved_key = str(evaluated["resolved_path"]).casefold()
            if resolved_key in seen_paths:
                continue
            seen_paths.add(resolved_key)
            candidate_paths.append(_candidate_payload(root, evaluated))
        else:
            rejected_paths.append(_rejected_payload(evaluated))

    chosen = _choose_candidate(candidate_paths)
    status = "found" if chosen else "missing"

    return {
        "status": status,
        "emulator": DOLPHIN_DOMAIN_ID,
        "domain_id": DOLPHIN_DOMAIN_ID,
        "display_name": "Dolphin",
        "chosen_path": chosen["path"] if chosen else None,
        "chosen_candidate": chosen,
        "candidate_paths": candidate_paths,
        "rejected_paths": rejected_paths,
        "safety": {
            "read_only": True,
            "live_write_authority": "none",
            "writes_files": False,
            "creates_directories": False,
            "reads_chuck_controls_json": False,
            "calls_generate_configs": False,
            "calls_emulator_adapters": False,
        },
        "provenance": {
            "generated_by": DISCOVERY_HELPER_ID,
            "source": "static_portable_dolphin_candidate_paths",
            "notes": [
                "Slice A discovers Dolphin controller config candidates only.",
                "GCPadNew.ini is preferred over Dolphin.ini for future GameCube pad work.",
                "No parser, renderer, diff, apply, adapter, generate-configs, or Chuck coupling is present.",
            ],
        },
    }


def _candidate_definitions(
    additional_candidate_paths: Optional[Iterable[PathValue]],
) -> List[Dict[str, Any]]:
    candidates = [dict(candidate) for candidate in DOLPHIN_CONTROLLER_CONFIG_CANDIDATES]
    for path in additional_candidate_paths or ():
        candidates.append(
            {
                "relative_path": path,
                "label": "Additional Dolphin controller config candidate",
                "purpose": "Additional candidate supplied by a future discovery layer or a focused test.",
                "eligible_for_future_apply": True,
            }
        )
    return candidates


def _evaluate_candidate(root: Path, candidate: Dict[str, Any]) -> Dict[str, Any]:
    raw_path = candidate["relative_path"]
    raw_text = str(raw_path)
    if _looks_like_user_profile_or_global_path(raw_text):
        return {
            **candidate,
            "accepted": False,
            "path": raw_text,
            "reason": "Rejected because user-profile and global OS paths are outside the portable Dolphin contract.",
        }

    path = Path(raw_path)
    resolved_path = path.resolve() if path.is_absolute() else (root / path).resolve()

    try:
        resolved_path.relative_to(root)
    except ValueError:
        return {
            **candidate,
            "accepted": False,
            "path": raw_text,
            "reason": "Rejected because the resolved path is outside drive_root.",
        }

    return {
        **candidate,
        "accepted": True,
        "resolved_path": resolved_path,
    }


def _looks_like_user_profile_or_global_path(raw_path: str) -> bool:
    normalized = raw_path.strip().replace("\\", "/").lower()
    return any(
        normalized == marker.rstrip("/")
        or normalized.startswith(marker)
        or f"/{marker}" in normalized
        for marker in USER_PROFILE_PATH_MARKERS
    )


def _candidate_payload(root: Path, evaluated: Dict[str, Any]) -> Dict[str, Any]:
    resolved_path = Path(evaluated["resolved_path"])
    relative_path = _relative_path_text(root, resolved_path)
    return {
        "path": relative_path,
        "absolute_path": str(resolved_path),
        "label": str(evaluated["label"]),
        "purpose": str(evaluated["purpose"]),
        "exists": resolved_path.exists(),
        "eligible_for_future_apply": bool(evaluated["eligible_for_future_apply"]),
    }


def _rejected_payload(evaluated: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "path": str(evaluated.get("path") or evaluated.get("relative_path") or ""),
        "label": str(evaluated.get("label") or ""),
        "reason": str(evaluated.get("reason") or "Rejected by Dolphin discovery safety policy."),
    }


def _choose_candidate(candidate_paths: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    for candidate in candidate_paths:
        if candidate["exists"] and candidate["eligible_for_future_apply"]:
            return candidate
    return None


def _relative_path_text(root: Path, path: Path) -> str:
    return str(path.relative_to(root)).replace("\\", "/")
