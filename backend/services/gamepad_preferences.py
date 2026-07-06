"""Controller Wizard gamepad preference persistence.

Reads per-user Console Wizard memory from tendency files first, with the legacy
machine-wide gamepad preference file as fallback.
"""

from __future__ import annotations

import json
import hashlib
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .gamepad_detector import get_profile_details
from .tendency_service import TendencyService

GAMEPAD_PREFERENCES_RELATIVE = Path(".aa") / "state" / "controller" / "gamepad_preferences.json"
CONSOLE_WIZARD_PANEL = "console_wizard"
WIZARD_CABINET_EXCLUSIONS_KEY = "cabinet_device_exclusions"
WIZARD_DEVICE_ROUTING_CHOICES: Dict[str, str] = {
    "use_gamepad": "Use as gamepad",
    "ignore_pacto_paxco": "Ignored by Wizard: Pacto/Paxco Tech encoder board",
    "ignore_cabinet_encoder": "Ignored by Wizard: cabinet encoder board",
}
WIZARD_IGNORE_CHOICES = {
    key for key in WIZARD_DEVICE_ROUTING_CHOICES
    if key != "use_gamepad"
}


def sanitize_user_profile_id(value: Optional[str]) -> str:
    candidate = str(value or "").strip()
    safe = "".join(ch for ch in candidate if ch.isalnum() or ch in "-_").lower()
    return safe or "guest"


def global_preferences_path(drive_root: Path) -> Path:
    return drive_root / GAMEPAD_PREFERENCES_RELATIVE


def tendency_profiles_root(drive_root: Path) -> Path:
    return drive_root / "Arcade Assistant" / "profiles"


def tendency_path(drive_root: Path, user_profile_id: str) -> Path:
    safe_id = sanitize_user_profile_id(user_profile_id)
    return tendency_profiles_root(drive_root) / safe_id / "tendencies.json"


def wizard_device_identity_basis(device: Dict[str, Any]) -> str:
    """Return a per-device basis string for Wizard routing memory.

    This deliberately includes instance-ish fields such as device_id/source/index
    and never stores a global VID/PID-only rule.
    """
    current = device if isinstance(device, dict) else {}
    device_id = current.get("device_id") or current.get("id")
    if device_id not in (None, ""):
        return f"device_id={str(device_id).strip()}"
    parts = [
        ("source", current.get("source") or current.get("scan_source")),
        ("interface", current.get("interface")),
        ("index", current.get("joystick_index") or current.get("index")),
        ("name", current.get("name") or current.get("product")),
        ("manufacturer", current.get("manufacturer") or current.get("vendor")),
        ("vid", current.get("vid")),
        ("pid", current.get("pid")),
    ]
    return "|".join(f"{key}={str(value or '').strip()}" for key, value in parts)


def wizard_device_fingerprint(device: Dict[str, Any]) -> str:
    basis = wizard_device_identity_basis(device)
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:24]


def _wizard_device_snapshot(device: Dict[str, Any]) -> Dict[str, Any]:
    current = device if isinstance(device, dict) else {}
    allowed = (
        "device_id",
        "id",
        "name",
        "product",
        "manufacturer",
        "vendor",
        "vid",
        "pid",
        "vid_pid",
        "interface",
        "source",
        "scan_source",
        "suggested_role",
        "role",
        "type",
        "device_class",
        "joystick_index",
        "index",
        "button_count",
        "num_buttons",
        "axis_count",
        "num_axes",
        "num_hats",
        "xinput",
    )
    return {
        key: current.get(key)
        for key in allowed
        if current.get(key) not in (None, "")
    }


def _normalize_wizard_cabinet_exclusions(value: Any) -> List[Dict[str, Any]]:
    raw_entries = []
    if isinstance(value, dict):
        raw_entries = list(value.values())
    elif isinstance(value, list):
        raw_entries = value

    entries: List[Dict[str, Any]] = []
    seen = set()
    for raw in raw_entries:
        if not isinstance(raw, dict):
            continue
        action = str(raw.get("action") or "").strip()
        fingerprint = str(raw.get("fingerprint") or "").strip()
        if action not in WIZARD_IGNORE_CHOICES or not fingerprint or fingerprint in seen:
            continue
        seen.add(fingerprint)
        entries.append({
            "fingerprint": fingerprint,
            "identity_basis": str(raw.get("identity_basis") or ""),
            "action": action,
            "label": WIZARD_DEVICE_ROUTING_CHOICES[action],
            "saved_at": str(raw.get("saved_at") or ""),
            "device": raw.get("device") if isinstance(raw.get("device"), dict) else {},
        })
    return entries


def _profile_name_for_preferences(profile_id: Optional[str]) -> Optional[str]:
    if not profile_id:
        return None
    try:
        profile = get_profile_details(profile_id)
    except Exception:
        return None
    if isinstance(profile, dict):
        return profile.get("name")
    return None


def _normalize_usb_identity(value: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(value, dict):
        return None
    allowed = ("vid", "pid", "vid_pid", "manufacturer", "product", "source")
    normalized = {key: value.get(key) for key in allowed if value.get(key) not in (None, "")}
    return normalized or None


def _identity_confidence(identity: Dict[str, Any], usb_identity: Optional[Dict[str, Any]]) -> str:
    existing = identity.get("confidence")
    if existing in {"low", "medium", "high"}:
        return existing
    if usb_identity:
        return "high"
    if identity.get("profile_id") and identity.get("transport_name"):
        return "medium"
    return "low"


def _identity_note(identity: Dict[str, Any]) -> str:
    existing = identity.get("notes")
    if existing:
        return str(existing)
    transport_name = str(identity.get("transport_name") or "").lower()
    profile_id = str(identity.get("profile_id") or "").lower()
    physical_alias = str(identity.get("physical_alias") or "").lower()
    if "xinput" in transport_name or "xbox" in transport_name:
        if profile_id.startswith("8bitdo") or physical_alias == "apex":
            return (
                "XInput may report compatible controllers as Xbox controllers even when "
                "using an 8BitDo/APEX-style profile."
            )
    return ""


def normalize_gamepad_preferences(
    preferences: Dict[str, Any],
    *,
    saved_at: Optional[str] = None,
    transport_source: str = "saved_preference",
    profile_source: str = "restored_from_preferences",
) -> Dict[str, Any]:
    """Normalize legacy gamepad preferences to V2 without changing mappings."""
    normalized: Dict[str, Any] = dict(preferences or {})
    if saved_at is not None:
        normalized["saved_at"] = saved_at
    normalized["version"] = 2

    profile_id = normalized.get("profile_id")
    profile_id = str(profile_id).strip() if profile_id not in (None, "") else ""
    normalized["profile_id"] = profile_id

    identity = normalized.get("gamepad_identity")
    identity = dict(identity) if isinstance(identity, dict) else {}

    physical_alias = normalized.get("physical_alias")
    if physical_alias in ("", None):
        physical_alias = identity.get("physical_alias")
    physical_alias = str(physical_alias).strip() if physical_alias not in ("", None) else None
    normalized["physical_alias"] = physical_alias

    legacy_gamepad_name = normalized.get("gamepad_name")
    transport_name = identity.get("transport_name") or legacy_gamepad_name
    transport_name = str(transport_name).strip() if transport_name not in (None, "") else None
    normalized["gamepad_name"] = transport_name

    profile_name = identity.get("profile_name") or _profile_name_for_preferences(profile_id)
    usb_identity = _normalize_usb_identity(normalized.get("usb_identity"))
    normalized["usb_identity"] = usb_identity

    identity["transport_name"] = transport_name
    identity["transport_source"] = identity.get("transport_source") or transport_source
    identity["profile_id"] = profile_id
    identity["profile_name"] = profile_name or profile_id or None
    identity["profile_source"] = identity.get("profile_source") or profile_source
    identity["physical_alias"] = physical_alias
    identity["confidence"] = _identity_confidence(identity, usb_identity)
    identity["notes"] = _identity_note(identity)
    normalized["gamepad_identity"] = identity

    if not isinstance(normalized.get("mappings"), dict):
        normalized["mappings"] = {}

    return normalized


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_fd, tmp_path = tempfile.mkstemp(
        dir=str(path.parent), suffix=".tmp", prefix=f"{path.stem}_"
    )
    try:
        import os as _os

        with _os.fdopen(tmp_fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        Path(tmp_path).replace(path)
    except Exception:
        try:
            Path(tmp_path).unlink(missing_ok=True)
        except Exception:
            pass
        raise


def _read_json_file(path: Path) -> Optional[Dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else None


def _read_tendency_panel(drive_root: Path, user_profile_id: str) -> Dict[str, Any]:
    path = tendency_path(drive_root, user_profile_id)
    data = _read_json_file(path)
    panels = data.get("panels") if isinstance(data, dict) else None
    panel = panels.get(CONSOLE_WIZARD_PANEL) if isinstance(panels, dict) else None
    return panel if isinstance(panel, dict) else {}


def read_gamepad_preferences(
    drive_root: Path,
    *,
    user_profile_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Read per-user preferences first, then global fallback, without mutating."""
    safe_user = sanitize_user_profile_id(user_profile_id)
    warnings = []

    if user_profile_id is not None:
        try:
            panel = _read_tendency_panel(drive_root, safe_user)
            prefs = panel.get("gamepad_preferences")
            if isinstance(prefs, dict):
                normalized = normalize_gamepad_preferences(
                    prefs,
                    transport_source="saved_preference",
                    profile_source="restored_from_user_tendency",
                )
                return {
                    "status": "ok",
                    "source": "user_tendency",
                    "user_profile_id": safe_user,
                    "preferences": normalized,
                    "path": f"Arcade Assistant/profiles/{safe_user}/tendencies.json",
                    "connected": False,
                    "warning": None,
                }
        except FileNotFoundError:
            pass
        except (OSError, json.JSONDecodeError) as exc:
            warnings.append(f"User tendency gamepad preferences were unreadable: {exc}")

    global_path = global_preferences_path(drive_root)
    try:
        if global_path.exists():
            prefs = _read_json_file(global_path)
            if isinstance(prefs, dict):
                normalized = normalize_gamepad_preferences(
                    prefs,
                    transport_source="saved_preference",
                    profile_source="restored_from_preferences",
                )
                return {
                    "status": "ok",
                    "source": "global_fallback",
                    "user_profile_id": safe_user,
                    "preferences": normalized,
                    "path": GAMEPAD_PREFERENCES_RELATIVE.as_posix(),
                    "connected": False,
                    "warning": (
                        warnings[0]
                        if warnings
                        else (
                            f"No saved Controller Wizard mapping exists for profile {safe_user.upper()}; "
                            "using the machine fallback mapping. Save a mapping for this profile to "
                            "make it profile-specific."
                        )
                    ),
                }
    except (OSError, json.JSONDecodeError) as exc:
        warnings.append(f"Global gamepad preferences were unreadable: {exc}")

    return {
        "status": "none",
        "source": "none",
        "user_profile_id": safe_user,
        "preferences": None,
        "path": None,
        "connected": False,
        "warning": warnings[0] if warnings else None,
    }


def save_gamepad_preferences(
    drive_root: Path,
    preferences: Dict[str, Any],
    *,
    user_profile_id: Optional[str] = None,
    saved_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Save preferences to per-user tendencies and the legacy global fallback."""
    safe_user = sanitize_user_profile_id(user_profile_id)
    timestamp = saved_at or datetime.now().isoformat()
    payload = normalize_gamepad_preferences(
        preferences,
        saved_at=timestamp,
        transport_source="browser_gamepad_api",
        profile_source="user_selected",
    )

    _atomic_write_json(global_preferences_path(drive_root), payload)

    service = TendencyService(profiles_root=tendency_profiles_root(drive_root))
    data = service.load(safe_user)
    panels = data.setdefault("panels", {})
    panel = panels.setdefault(CONSOLE_WIZARD_PANEL, {})
    panel["gamepad_preferences"] = payload
    panel["gamepad_preferences_source"] = "user_tendency"
    panel["gamepad_preferences_updated_at"] = timestamp
    service.save(safe_user, data)

    return {
        "status": "saved",
        "source": "user_tendency",
        "user_profile_id": safe_user,
        "path": f"Arcade Assistant/profiles/{safe_user}/tendencies.json",
        "global_path": GAMEPAD_PREFERENCES_RELATIVE.as_posix(),
        "preferences": payload,
    }


def save_last_known_good(
    drive_root: Path,
    *,
    user_profile_id: Optional[str],
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    safe_user = sanitize_user_profile_id(user_profile_id)
    timestamp = datetime.now().isoformat()
    service = TendencyService(profiles_root=tendency_profiles_root(drive_root))
    data = service.load(safe_user)
    panels = data.setdefault("panels", {})
    panel = panels.setdefault(CONSOLE_WIZARD_PANEL, {})
    panel["last_known_good"] = {
        "saved_at": timestamp,
        **payload,
    }
    service.save(safe_user, data)
    return {
        "status": "saved",
        "source": "user_tendency",
        "user_profile_id": safe_user,
        "path": f"Arcade Assistant/profiles/{safe_user}/tendencies.json",
        "saved_at": timestamp,
    }


def read_wizard_cabinet_exclusions(
    drive_root: Path,
    *,
    user_profile_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Read Wizard-only cabinet exclusions from the active user's tendencies."""
    safe_user = sanitize_user_profile_id(user_profile_id)
    warnings: List[str] = []
    entries: List[Dict[str, Any]] = []

    if user_profile_id is not None:
        try:
            panel = _read_tendency_panel(drive_root, safe_user)
            entries = _normalize_wizard_cabinet_exclusions(
                panel.get(WIZARD_CABINET_EXCLUSIONS_KEY)
            )
        except FileNotFoundError:
            entries = []
        except (OSError, json.JSONDecodeError) as exc:
            warnings.append(f"Wizard cabinet exclusions were unreadable: {exc}")

    return {
        "status": "ok",
        "source": "user_tendency" if entries else "none",
        "user_profile_id": safe_user,
        "exclusions": entries,
        "choices": WIZARD_DEVICE_ROUTING_CHOICES,
        "warning": warnings[0] if warnings else None,
    }


def set_wizard_device_routing(
    drive_root: Path,
    *,
    user_profile_id: Optional[str],
    action: str,
    device: Dict[str, Any],
) -> Dict[str, Any]:
    """Persist one Wizard device routing decision under console_wizard memory."""
    safe_user = sanitize_user_profile_id(user_profile_id)
    normalized_action = str(action or "").strip()
    if normalized_action not in WIZARD_DEVICE_ROUTING_CHOICES:
        raise ValueError(f"Unsupported Wizard device routing action: {action}")

    fingerprint = wizard_device_fingerprint(device)
    identity_basis = wizard_device_identity_basis(device)

    service = TendencyService(profiles_root=tendency_profiles_root(drive_root))
    data = service.load(safe_user)
    panels = data.setdefault("panels", {})
    panel = panels.setdefault(CONSOLE_WIZARD_PANEL, {})
    current_entries = _normalize_wizard_cabinet_exclusions(
        panel.get(WIZARD_CABINET_EXCLUSIONS_KEY)
    )
    current_entries = [
        entry for entry in current_entries
        if entry.get("fingerprint") != fingerprint
    ]

    saved_entry = None
    if normalized_action in WIZARD_IGNORE_CHOICES:
        saved_entry = {
            "fingerprint": fingerprint,
            "identity_basis": identity_basis,
            "action": normalized_action,
            "label": WIZARD_DEVICE_ROUTING_CHOICES[normalized_action],
            "saved_at": datetime.now().isoformat(),
            "device": _wizard_device_snapshot(device),
        }
        current_entries.append(saved_entry)

    panel[WIZARD_CABINET_EXCLUSIONS_KEY] = current_entries
    panel["cabinet_device_exclusions_updated_at"] = datetime.now().isoformat()
    service.save(safe_user, data)

    return {
        "status": "saved" if saved_entry else "cleared",
        "source": "user_tendency",
        "user_profile_id": safe_user,
        "fingerprint": fingerprint,
        "action": normalized_action,
        "label": WIZARD_DEVICE_ROUTING_CHOICES[normalized_action],
        "entry": saved_entry,
        "exclusions": current_entries,
    }


def wizard_device_is_excluded(
    device: Dict[str, Any],
    exclusions: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    fingerprint = wizard_device_fingerprint(device)
    for entry in exclusions or []:
        if entry.get("fingerprint") == fingerprint:
            return entry
    return None
