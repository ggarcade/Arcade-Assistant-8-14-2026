"""Validation for Chuck's encoder-board catalog.

``backend/data/known_encoders.json`` is the USB detection source of truth used
by ``usb_detector``.  Chuck readiness depends on that file being honest enough
for appliance use: no duplicate VID/PID pairs, no placeholder IDs, and no
XInput-spoofed board being treated as a specific arcade encoder without
operator declaration or topology proof.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

KNOWN_ENCODERS_PATH = Path(__file__).parent.parent / "data" / "known_encoders.json"

ALLOWED_BOARD_TYPES = {"keyboard_encoder", "led_controller", "gamepad", "unknown"}
ALLOWED_EVIDENCE_LEVELS = {
    "vendor_documented",
    "observed_cabinet",
    "legacy_catalog",
    "compatibility_hint",
    "operator_declared",
}
AUTHORITATIVE_EVIDENCE_LEVELS = {"vendor_documented", "observed_cabinet"}
XINPUT_SPOOFED_VID_PIDS = {"045e:028e", "045e:02ea"}
PLACEHOLDER_VID_PIDS = {"0000:0000", "1234:5678", "ffff:ffff"}

REQUIRED_FIELDS = (
    "vid",
    "pid",
    "vendor",
    "product_name",
    "board_type",
    "category",
    "confidence",
    "modes",
    "registry_id",
    "evidence_level",
    "evidence_source",
    "recommended_for_chuck",
    "requires_operator_declaration",
)


def normalize_hex_token(value: Any) -> Optional[str]:
    """Normalize a VID/PID token to four lowercase hex digits."""

    if not isinstance(value, str):
        return None
    token = value.strip().lower().replace("0x", "")
    if not re.fullmatch(r"[0-9a-f]{4}", token):
        return None
    return token


def _entry_label(index: int, entry: Dict[str, Any]) -> str:
    name = entry.get("registry_id") or entry.get("product_name") or f"entry_{index}"
    return f"entry {index} ({name})"


def _missing_fields(entry: Dict[str, Any]) -> List[str]:
    return [
        field for field in REQUIRED_FIELDS
        if field not in entry or entry.get(field) in (None, "")
    ]


def _bool_field(value: Any) -> Optional[bool]:
    return value if isinstance(value, bool) else None


def _confidence(value: Any) -> Optional[float]:
    try:
        confidence = float(value)
    except (TypeError, ValueError):
        return None
    if confidence < 0 or confidence > 1:
        return None
    return confidence


def _is_stub_text(value: Any) -> bool:
    text = str(value or "").strip().lower()
    return any(token in text for token in ("placeholder", "stub", "todo"))


def _normalized_entry(
    index: int,
    entry: Dict[str, Any],
    errors: List[str],
    warnings: List[str],
) -> Optional[Dict[str, Any]]:
    label = _entry_label(index, entry)
    missing = _missing_fields(entry)
    if missing:
        errors.append(f"{label}: missing required field(s): {', '.join(missing)}")
        return None

    vid = normalize_hex_token(entry.get("vid"))
    pid = normalize_hex_token(entry.get("pid"))
    if vid is None or pid is None:
        errors.append(f"{label}: VID/PID must be four-digit hex strings.")
        return None

    vid_pid = f"{vid}:{pid}"
    if vid_pid in PLACEHOLDER_VID_PIDS:
        errors.append(f"{label}: placeholder VID/PID {vid_pid} is not appliance-grade catalog data.")

    board_type = str(entry.get("board_type") or "").strip().lower()
    if board_type not in ALLOWED_BOARD_TYPES:
        errors.append(f"{label}: unsupported board_type {entry.get('board_type')!r}.")

    confidence = _confidence(entry.get("confidence"))
    if confidence is None:
        errors.append(f"{label}: confidence must be a number from 0.0 to 1.0.")

    evidence_level = str(entry.get("evidence_level") or "").strip().lower()
    if evidence_level not in ALLOWED_EVIDENCE_LEVELS:
        errors.append(f"{label}: unsupported evidence_level {entry.get('evidence_level')!r}.")

    evidence_source = str(entry.get("evidence_source") or "").strip()
    if len(evidence_source) < 8:
        errors.append(f"{label}: evidence_source must explain where the catalog claim came from.")

    recommended = _bool_field(entry.get("recommended_for_chuck"))
    if recommended is None:
        errors.append(f"{label}: recommended_for_chuck must be true or false.")
        recommended = False

    requires_declaration = _bool_field(entry.get("requires_operator_declaration"))
    if requires_declaration is None:
        errors.append(f"{label}: requires_operator_declaration must be true or false.")
        requires_declaration = True

    if recommended and board_type == "unknown":
        errors.append(f"{label}: unknown board_type cannot be recommended for Chuck.")

    if vid_pid in XINPUT_SPOOFED_VID_PIDS and recommended and not requires_declaration:
        errors.append(
            f"{label}: XInput-spoofed encoder VID/PID requires topology proof or operator declaration."
        )

    if recommended and evidence_level == "compatibility_hint" and not requires_declaration:
        errors.append(f"{label}: compatibility hints must require operator declaration before use.")

    if _is_stub_text(entry.get("vendor")) or _is_stub_text(entry.get("product_name")):
        if recommended:
            errors.append(f"{label}: placeholder/stub catalog text cannot be recommended.")
        else:
            warnings.append(f"{label}: placeholder/stub catalog text is non-authoritative.")

    modes = entry.get("modes")
    if not isinstance(modes, dict):
        errors.append(f"{label}: modes must be an object.")
        modes = {}

    return {
        "index": index,
        "registry_id": str(entry.get("registry_id") or "").strip(),
        "vid": vid,
        "pid": pid,
        "vid_pid": vid_pid,
        "vendor": str(entry.get("vendor") or "").strip(),
        "product_name": str(entry.get("product_name") or "").strip(),
        "board_type": board_type,
        "category": str(entry.get("category") or "").strip(),
        "confidence": confidence if confidence is not None else 0.0,
        "evidence_level": evidence_level,
        "evidence_source": evidence_source,
        "recommended_for_chuck": bool(recommended),
        "requires_operator_declaration": bool(requires_declaration),
        "authoritative": (
            evidence_level in AUTHORITATIVE_EVIDENCE_LEVELS
            and not requires_declaration
        ),
    }


def validate_encoder_catalog_entries(entries: Iterable[Any]) -> Dict[str, Any]:
    """Validate raw known-encoder catalog entries."""

    errors: List[str] = []
    warnings: List[str] = []
    normalized: List[Dict[str, Any]] = []
    seen_vid_pid: Dict[str, str] = {}
    seen_registry_ids: Dict[str, str] = {}

    for index, raw in enumerate(entries, start=1):
        if not isinstance(raw, dict):
            errors.append(f"entry {index}: catalog entry must be an object.")
            continue
        if any(str(key).startswith("_todo") for key in raw):
            errors.append(f"{_entry_label(index, raw)}: todo catalog entries are not allowed.")
            continue

        item = _normalized_entry(index, raw, errors, warnings)
        if item is None:
            continue

        previous = seen_vid_pid.get(item["vid_pid"])
        if previous:
            errors.append(
                f"{_entry_label(index, raw)}: duplicate VID/PID {item['vid_pid']} already used by {previous}."
            )
        else:
            seen_vid_pid[item["vid_pid"]] = item["registry_id"] or item["product_name"]

        registry_id = item["registry_id"]
        previous_registry = seen_registry_ids.get(registry_id)
        if registry_id and previous_registry:
            errors.append(
                f"{_entry_label(index, raw)}: duplicate registry_id {registry_id!r} already used by {previous_registry}."
            )
        elif registry_id:
            seen_registry_ids[registry_id] = item["vid_pid"]

        normalized.append(item)

    status = "blocked" if errors else ("degraded" if warnings else "ready")
    return {
        "status": status,
        "count": len(normalized),
        "authoritative_count": sum(1 for item in normalized if item["authoritative"]),
        "recommended_count": sum(1 for item in normalized if item["recommended_for_chuck"]),
        "requires_declaration_count": sum(
            1 for item in normalized if item["requires_operator_declaration"]
        ),
        "errors": errors,
        "warnings": warnings,
        "entries": normalized,
    }


def load_encoder_catalog(path: Path = KNOWN_ENCODERS_PATH) -> Dict[str, Any]:
    """Load and validate the JSON catalog used by Chuck/USB detection."""

    if not path.exists():
        return {
            "status": "blocked",
            "count": 0,
            "authoritative_count": 0,
            "recommended_count": 0,
            "requires_declaration_count": 0,
            "errors": [f"Known encoder catalog is missing: {path}"],
            "warnings": [],
            "entries": [],
        }

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {
            "status": "blocked",
            "count": 0,
            "authoritative_count": 0,
            "recommended_count": 0,
            "requires_declaration_count": 0,
            "errors": [f"Known encoder catalog is invalid JSON: {exc}"],
            "warnings": [],
            "entries": [],
        }
    except OSError as exc:
        return {
            "status": "blocked",
            "count": 0,
            "authoritative_count": 0,
            "recommended_count": 0,
            "requires_declaration_count": 0,
            "errors": [f"Known encoder catalog could not be read: {exc}"],
            "warnings": [],
            "entries": [],
        }

    if not isinstance(payload, list):
        return {
            "status": "blocked",
            "count": 0,
            "authoritative_count": 0,
            "recommended_count": 0,
            "requires_declaration_count": 0,
            "errors": ["Known encoder catalog root must be a JSON array."],
            "warnings": [],
            "entries": [],
        }

    result = validate_encoder_catalog_entries(payload)
    result["path"] = (
        "backend/data/known_encoders.json"
        if path == KNOWN_ENCODERS_PATH
        else str(path)
    )
    return result
