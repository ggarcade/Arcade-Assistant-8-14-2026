"""Controller Wizard gamepad preference persistence.

Reads per-user Console Wizard memory from tendency files first, with the legacy
machine-wide gamepad preference file as fallback.
"""

from __future__ import annotations

import base64
import copy
import json
import hashlib
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .gamepad_detector import get_profile_details
from .tendency_service import TendencyService

GAMEPAD_PREFERENCES_RELATIVE = Path(".aa") / "state" / "controller" / "gamepad_preferences.json"
GAMEPAD_PREFERENCES_SCHEMA_V3 = "console_wizard_gamepad_preferences.v3"
GAMEPAD_PREFERENCE_SNAPSHOT_SCHEMA_V1 = "console_wizard_gamepad_preference_snapshot.v1"
CONTROLLER_PHYSICAL_DEVICE_ID_RE = re.compile(
    r"^controller-physical-v1:[0-9a-f]{32}$"
)
GAMEPAD_PREFERENCES_AUTHORITY_V3: Dict[str, Any] = {
    "scope": "external_gamepad_projection",
    "cabinet_encoder_authority": False,
    "lighting_authority": False,
    "cabinet_encoder_source": "controller_chuck.controls_json",
    "lighting_source": "blinky.durable_overrides",
}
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


class GamepadPreferenceRestoreError(RuntimeError):
    """Raised when an exact preference restore cannot recover every location."""

    def __init__(self, failures: Dict[str, str]):
        self.failures = dict(failures)
        self.failed_locations = sorted(self.failures)
        super().__init__(
            "Controller Wizard preference recovery is incomplete: "
            + ", ".join(sorted(self.failures))
        )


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

    The persisted physical identity (controller-physical-v1) is the identity
    when present; device_id is the instance-scoped fallback. A joystick index
    is a boot-time slot lookup and is never part of the stored identity, and
    this never stores a global VID/PID-only rule.
    """
    current = device if isinstance(device, dict) else {}
    physical_id = current.get("physical_device_id")
    if (
        isinstance(physical_id, str)
        and CONTROLLER_PHYSICAL_DEVICE_ID_RE.fullmatch(physical_id) is not None
    ):
        return f"physical_device_id={physical_id}"
    device_id = current.get("device_id") or current.get("id")
    if device_id not in (None, ""):
        return f"device_id={str(device_id).strip()}"
    parts = [
        ("source", current.get("source") or current.get("scan_source")),
        ("interface", current.get("interface")),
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


def _require_exact_keys(
    value: Any,
    *,
    allowed: set[str],
    required: set[str],
    label: str,
) -> Dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object")
    unknown = set(value) - allowed
    missing = required - set(value)
    if unknown:
        raise ValueError(f"{label} contains unsupported fields: {', '.join(sorted(unknown))}")
    if missing:
        raise ValueError(f"{label} is missing required fields: {', '.join(sorted(missing))}")
    return value


def _require_nonempty_string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    return value.strip()


def _require_iso_timestamp(value: Any, label: str) -> str:
    timestamp = _require_nonempty_string(value, label)
    try:
        datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} must be an ISO-8601 timestamp") from exc
    return timestamp


def _require_player_number(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value not in {1, 2}:
        raise ValueError("Preference v3 supports only integer players 1 and 2")
    return value


def _require_deadzone(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("deadzone must be numeric")
    deadzone = float(value)
    if not 0.0 <= deadzone <= 0.5:
        raise ValueError("deadzone must be between 0.0 and 0.5")
    return deadzone


def _v3_device_fingerprint(device: Dict[str, Any]) -> str:
    """Hash the persisted physical identity. A this-boot XInput slot is not identity."""
    basis = json.dumps(
        {
            "physical_device_id": device["physical_device_id"],
            "interface": device["interface"],
            "transport_name": device["transport_name"],
            "xinput": device["xinput"],
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def build_gamepad_preferences_v3(
    *,
    cabinet_id: str,
    players: List[Dict[str, Any]],
    saved_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Build the exact subordinate v3 document from server-resolved live devices."""
    resolved_cabinet_id = _require_nonempty_string(cabinet_id, "cabinet_id")
    timestamp = _require_iso_timestamp(
        saved_at or datetime.now(timezone.utc).isoformat(),
        "saved_at",
    )
    if not isinstance(players, list):
        raise ValueError("players must be a list")

    built_players: List[Dict[str, Any]] = []
    live_device_ids = set()
    allowed_player = {
        "player",
        "profile_id",
        "physical_alias",
        "mappings",
        "deadzone",
        "calibration",
        "live_device",
    }
    required_player = allowed_player - {"physical_alias"}
    allowed_device = {
        "device_id",
        "interface",
        "joystick_index",
        "xinput",
        "name",
        "product",
        "physical_device_id",
    }
    # physical_device_id is the persisted identity; joystick_index is only a
    # boot-time slot lookup and is never required identity.
    required_device = {"device_id", "interface", "xinput", "physical_device_id"}

    for raw_player in players:
        player = _require_exact_keys(
            raw_player,
            allowed=allowed_player,
            required=required_player,
            label="player",
        )
        player_number = _require_player_number(player["player"])
        profile_id = _require_nonempty_string(player["profile_id"], "profile_id")
        if not isinstance(player["mappings"], dict):
            raise ValueError("mappings must be an object")
        if not isinstance(player["calibration"], dict):
            raise ValueError("calibration must be an object")

        live_device = _require_exact_keys(
            player["live_device"],
            allowed=allowed_device,
            required=required_device,
            label="live_device",
        )
        device_id = _require_nonempty_string(live_device["device_id"], "device_id")
        if device_id in live_device_ids:
            raise ValueError("Each player must use a distinct live device identifier")
        live_device_ids.add(device_id)
        interface = _require_nonempty_string(live_device["interface"], "interface")
        joystick_index = live_device.get("joystick_index")
        if joystick_index is not None and (
            isinstance(joystick_index, bool)
            or not isinstance(joystick_index, int)
            or joystick_index < 0
        ):
            raise ValueError("joystick_index must be a non-negative integer")
        if not isinstance(live_device["xinput"], bool):
            raise ValueError("xinput must be a boolean")
        transport_name = live_device.get("name") or live_device.get("product")
        transport_name = _require_nonempty_string(transport_name, "transport_name")

        physical_device_id = _require_nonempty_string(
            live_device["physical_device_id"],
            "physical_device_id",
        )
        if CONTROLLER_PHYSICAL_DEVICE_ID_RE.fullmatch(physical_device_id) is None:
            raise ValueError("physical_device_id must be an opaque controller physical identifier")
        fingerprint_source = {
            "physical_device_id": physical_device_id,
            "interface": interface,
            "transport_name": transport_name,
            "xinput": live_device["xinput"],
        }
        built_player: Dict[str, Any] = {
            "player": player_number,
            "profile_id": profile_id,
            "mappings": copy.deepcopy(player["mappings"]),
            "deadzone": _require_deadzone(player["deadzone"]),
            "calibration": copy.deepcopy(player["calibration"]),
            "device_binding": {
                "binding_scope": "cabinet_local",
                "cabinet_id": resolved_cabinet_id,
                "device_fingerprint": _v3_device_fingerprint(fingerprint_source),
                "transport_name": transport_name,
                "interface": interface,
                "xinput": live_device["xinput"],
                "verified_at": timestamp,
                "source": "live_device_scan",
                "physical_device_id": physical_device_id,
            },
        }
        # ponytail: joystick_index is accepted on the live scan as a this-boot
        # lookup only. It is never persisted as preference identity.
        physical_alias = player.get("physical_alias")
        if physical_alias not in (None, ""):
            built_player["physical_alias"] = _require_nonempty_string(
                physical_alias,
                "physical_alias",
            )
        built_players.append(built_player)

    document = {
        "schema": GAMEPAD_PREFERENCES_SCHEMA_V3,
        "version": 3,
        "authority": copy.deepcopy(GAMEPAD_PREFERENCES_AUTHORITY_V3),
        "saved_at": timestamp,
        "players": sorted(built_players, key=lambda item: item["player"]),
    }
    return validate_gamepad_preferences_v3(document)


def validate_gamepad_preferences_v3(document: Dict[str, Any]) -> Dict[str, Any]:
    """Validate and return a defensive copy of an exact persisted v3 document."""
    value = _require_exact_keys(
        document,
        allowed={"schema", "version", "authority", "saved_at", "players"},
        required={"schema", "version", "authority", "saved_at", "players"},
        label="Preference v3",
    )
    if value["schema"] != GAMEPAD_PREFERENCES_SCHEMA_V3:
        raise ValueError("Unsupported gamepad preference schema")
    if type(value["version"]) is not int or value["version"] != 3:
        raise ValueError("Preference v3 version must be 3")
    authority = _require_exact_keys(
        value["authority"],
        allowed=set(GAMEPAD_PREFERENCES_AUTHORITY_V3),
        required=set(GAMEPAD_PREFERENCES_AUTHORITY_V3),
        label="Preference v3 authority",
    )
    if any(
        type(authority[key]) is not type(expected) or authority[key] != expected
        for key, expected in GAMEPAD_PREFERENCES_AUTHORITY_V3.items()
    ):
        raise ValueError("Preference v3 authority is fixed and subordinate")
    _require_iso_timestamp(value["saved_at"], "saved_at")

    players = value["players"]
    if not isinstance(players, list) or len(players) not in {1, 2}:
        raise ValueError("Preference v3 requires P1 and permits one optional P2")

    player_numbers: List[int] = []
    fingerprints = set()
    live_slots = set()
    cabinet_ids = set()
    physical_device_ids = set()
    physical_identity_count = 0
    allowed_player = {
        "player",
        "profile_id",
        "physical_alias",
        "mappings",
        "deadzone",
        "calibration",
        "device_binding",
    }
    required_player = allowed_player - {"physical_alias"}
    allowed_binding = {
        "binding_scope",
        "cabinet_id",
        "device_fingerprint",
        "transport_name",
        "interface",
        "joystick_index",
        "xinput",
        "verified_at",
        "source",
        "physical_device_id",
    }

    for raw_player in players:
        player = _require_exact_keys(
            raw_player,
            allowed=allowed_player,
            required=required_player,
            label="Preference v3 player",
        )
        player_number = _require_player_number(player["player"])
        player_numbers.append(player_number)
        _require_nonempty_string(player["profile_id"], "profile_id")
        if "physical_alias" in player:
            _require_nonempty_string(player["physical_alias"], "physical_alias")
        if not isinstance(player["mappings"], dict):
            raise ValueError("mappings must be an object")
        if not isinstance(player["calibration"], dict):
            raise ValueError("calibration must be an object")
        _require_deadzone(player["deadzone"])

        binding = _require_exact_keys(
            player["device_binding"],
            allowed=allowed_binding,
            required=allowed_binding - {"physical_device_id", "joystick_index"},
            label="Preference v3 device_binding",
        )
        if binding["binding_scope"] != "cabinet_local":
            raise ValueError("device_binding.binding_scope must be cabinet_local")
        cabinet_id = _require_nonempty_string(binding["cabinet_id"], "cabinet_id")
        fingerprint = _require_nonempty_string(
            binding["device_fingerprint"],
            "device_fingerprint",
        )
        if len(fingerprint) != 64 or any(ch not in "0123456789abcdef" for ch in fingerprint):
            raise ValueError("device_fingerprint must be a lowercase SHA-256 digest")
        _require_nonempty_string(binding["transport_name"], "transport_name")
        interface = _require_nonempty_string(binding["interface"], "interface")
        joystick_index = binding.get("joystick_index")
        if joystick_index is not None and (
            isinstance(joystick_index, bool)
            or not isinstance(joystick_index, int)
            or joystick_index < 0
        ):
            raise ValueError("joystick_index must be a non-negative integer")
        if not isinstance(binding["xinput"], bool):
            raise ValueError("xinput must be a boolean")
        _require_iso_timestamp(binding["verified_at"], "verified_at")
        if binding["source"] != "live_device_scan":
            raise ValueError("device_binding.source must be live_device_scan")
        if "physical_device_id" in binding:
            physical_device_id = _require_nonempty_string(
                binding["physical_device_id"],
                "device_binding.physical_device_id",
            )
            if CONTROLLER_PHYSICAL_DEVICE_ID_RE.fullmatch(physical_device_id) is None:
                raise ValueError(
                    "device_binding.physical_device_id must be an opaque controller physical identifier"
                )
            if physical_device_id in physical_device_ids:
                raise ValueError("Each player must use a distinct physical controller identity")
            physical_device_ids.add(physical_device_id)
            physical_identity_count += 1

        if fingerprint in fingerprints:
            raise ValueError("Each player must use a distinct live device fingerprint")
        if joystick_index is not None:
            live_slot = (interface, joystick_index)
            if live_slot in live_slots:
                raise ValueError("Each player must use a distinct live interface/index")
            live_slots.add(live_slot)
        fingerprints.add(fingerprint)
        cabinet_ids.add(cabinet_id)

    if player_numbers not in ([1], [1, 2]):
        raise ValueError("Preference v3 players must be canonical P1 then optional P2")
    if len(player_numbers) == 2 and physical_identity_count not in {0, 2}:
        raise ValueError("P1/P2 physical controller identity must be persisted together")
    if len(cabinet_ids) != 1:
        raise ValueError("All player bindings must belong to one cabinet")
    try:
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("Preference v3 must be JSON serializable") from exc
    return copy.deepcopy(value)


def _v3_to_legacy_p1_projection(document: Dict[str, Any]) -> Dict[str, Any]:
    validated = validate_gamepad_preferences_v3(document)
    player = validated["players"][0]
    binding = player["device_binding"]
    profile_id = player["profile_id"]
    physical_alias = player.get("physical_alias")
    transport_name = binding["transport_name"]
    return {
        "version": 2,
        "saved_at": validated["saved_at"],
        "profile_id": profile_id,
        "physical_alias": physical_alias,
        "gamepad_name": transport_name,
        "gamepad_identity": {
            "transport_name": transport_name,
            "transport_source": "saved_preference",
            "profile_id": profile_id,
            "profile_name": _profile_name_for_preferences(profile_id) or profile_id,
            "profile_source": "restored_from_preferences",
            "physical_alias": physical_alias,
            "confidence": "low",
            "notes": "Saved binding evidence requires a current live-device scan.",
        },
        "usb_identity": None,
        "mappings": copy.deepcopy(player["mappings"]),
        "deadzone": player["deadzone"],
        "calibration": copy.deepcopy(player["calibration"]),
        "rebind_required": True,
    }


def normalize_gamepad_preferences(
    preferences: Dict[str, Any],
    *,
    saved_at: Optional[str] = None,
    transport_source: str = "saved_preference",
    profile_source: str = "restored_from_preferences",
) -> Dict[str, Any]:
    """Normalize legacy gamepad preferences to V2 without changing mappings."""
    if isinstance(preferences, dict) and (
        preferences.get("schema") == GAMEPAD_PREFERENCES_SCHEMA_V3
        or preferences.get("version") == 3
    ):
        return _v3_to_legacy_p1_projection(preferences)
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


def _strict_user_profile_id(value: Optional[str]) -> str:
    candidate = str(value or "").strip()
    if len(candidate) > 128 or any(
        not ch.isascii() or (not ch.isalnum() and ch not in "-_")
        for ch in candidate
    ):
        raise ValueError("user_profile_id contains unsupported characters")
    return candidate.lower() or "guest"


def _strict_tendency_path(drive_root: Path, user_profile_id: str) -> Path:
    resolved_root = drive_root.resolve()
    expected_profiles_root = resolved_root / "Arcade Assistant" / "profiles"
    profiles_root = expected_profiles_root.resolve(strict=False)
    if profiles_root != expected_profiles_root:
        raise ValueError("Tendency profiles root cannot use links or aliases")
    expected_path = profiles_root / user_profile_id / "tendencies.json"
    path = expected_path.resolve(strict=False)
    if path != expected_path:
        raise ValueError("Selected tendency profile path cannot use links or aliases")
    try:
        path.relative_to(profiles_root)
    except ValueError as exc:
        raise ValueError("Selected tendency profile escapes the profiles root") from exc
    return path


def _strict_global_preferences_path(drive_root: Path) -> Path:
    resolved_root = drive_root.resolve()
    expected_path = resolved_root / GAMEPAD_PREFERENCES_RELATIVE
    path = expected_path.resolve(strict=False)
    if path != expected_path:
        raise ValueError("Global preference path cannot use links or aliases")
    try:
        path.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError("Global preference path escapes the drive root") from exc
    return path


def _legacy_v3_draft(preferences: Dict[str, Any]) -> Dict[str, Any]:
    normalized = normalize_gamepad_preferences(preferences)
    player: Dict[str, Any] = {
        "player": 1,
        "profile_id": normalized.get("profile_id") or "",
        "mappings": copy.deepcopy(normalized.get("mappings") or {}),
        "deadzone": normalized.get("deadzone", 0.15),
        "calibration": copy.deepcopy(normalized.get("calibration") or {}),
    }
    if normalized.get("physical_alias") not in (None, ""):
        player["physical_alias"] = normalized["physical_alias"]

    identity = normalized.get("gamepad_identity")
    identity = identity if isinstance(identity, dict) else {}
    evidence: Dict[str, Any] = {}
    evidence_sources = {
        "transport_name": (
            identity.get("transport_name") or normalized.get("gamepad_name")
        ),
        "device_id": identity.get("device_id") or normalized.get("device_id"),
        "interface": identity.get("interface") or normalized.get("interface"),
        "joystick_index": (
            identity["joystick_index"]
            if "joystick_index" in identity
            else normalized.get("joystick_index")
        ),
        "xinput": (
            identity["xinput"]
            if "xinput" in identity
            else normalized.get("xinput")
        ),
    }
    for key, value in evidence_sources.items():
        if value is not None and value != "":
            evidence[key] = value

    draft: Dict[str, Any] = {"players": [player]}
    if evidence:
        draft["saved_binding_evidence"] = evidence
    return draft


def read_gamepad_preferences_v3(
    drive_root: Path,
    *,
    user_profile_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Read native v3 or return a non-persisted P1 draft that requires rebind."""
    safe_user = _strict_user_profile_id(user_profile_id)
    warnings: List[str] = []

    def result_for(raw: Dict[str, Any], *, source: str, path: str) -> Dict[str, Any]:
        if raw.get("schema") == GAMEPAD_PREFERENCES_SCHEMA_V3 or raw.get("version") == 3:
            preferences = validate_gamepad_preferences_v3(raw)
        else:
            preferences = _legacy_v3_draft(raw)
        return {
            "status": "ok",
            "source": source,
            "user_profile_id": safe_user,
            "preferences": preferences,
            "path": path,
            "connected": False,
            "rebind_required": True,
            "warning": warnings[0] if warnings else None,
        }

    if user_profile_id is not None:
        try:
            service = TendencyService(profiles_root=tendency_profiles_root(drive_root))
            panel = service.get_existing_panel_data(safe_user, CONSOLE_WIZARD_PANEL)
            raw = panel.get("gamepad_preferences") if isinstance(panel, dict) else None
            if isinstance(raw, dict):
                return result_for(
                    raw,
                    source="user_tendency",
                    path=f"Arcade Assistant/profiles/{safe_user}/tendencies.json",
                )
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            warnings.append(f"User tendency gamepad preferences were unreadable: {exc}")

    global_path = _strict_global_preferences_path(drive_root)
    try:
        if global_path.exists():
            raw = _read_json_file(global_path)
            if isinstance(raw, dict):
                return result_for(
                    raw,
                    source="global_fallback",
                    path=GAMEPAD_PREFERENCES_RELATIVE.as_posix(),
                )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        warnings.append(f"Global gamepad preferences were unreadable: {exc}")

    return {
        "status": "none",
        "source": "none",
        "user_profile_id": safe_user,
        "preferences": None,
        "path": None,
        "connected": False,
        "rebind_required": True,
        "warning": warnings[0] if warnings else None,
    }


def _location_snapshot(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {"exists": False, "sha256": None, "content_b64": None}
    content = path.read_bytes()
    return {
        "exists": True,
        "sha256": hashlib.sha256(content).hexdigest(),
        "content_b64": base64.b64encode(content).decode("ascii"),
    }


def snapshot_gamepad_preference_locations(
    drive_root: Path,
    *,
    user_profile_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Capture exact bytes and file presence for both preference locations."""
    safe_user = _strict_user_profile_id(user_profile_id)
    return {
        "schema": GAMEPAD_PREFERENCE_SNAPSHOT_SCHEMA_V1,
        "user_profile_id": safe_user,
        "locations": {
            "global": _location_snapshot(_strict_global_preferences_path(drive_root)),
            "user_tendency": _location_snapshot(
                _strict_tendency_path(drive_root, safe_user)
            ),
        },
    }


def _decode_location_snapshot(value: Any, label: str) -> Optional[bytes]:
    record = _require_exact_keys(
        value,
        allowed={"exists", "sha256", "content_b64"},
        required={"exists", "sha256", "content_b64"},
        label=label,
    )
    if not isinstance(record["exists"], bool):
        raise ValueError(f"{label}.exists must be a boolean")
    if not record["exists"]:
        if record["sha256"] is not None or record["content_b64"] is not None:
            raise ValueError(f"{label} absent snapshots cannot contain bytes or a hash")
        return None
    digest = _require_nonempty_string(record["sha256"], f"{label}.sha256")
    encoded = _require_nonempty_string(record["content_b64"], f"{label}.content_b64")
    try:
        content = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"{label}.content_b64 is invalid") from exc
    if hashlib.sha256(content).hexdigest() != digest:
        raise ValueError(f"{label} content does not match its SHA-256 digest")
    return content


def _atomic_write_bytes(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
    except Exception:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise


def restore_gamepad_preference_locations(
    drive_root: Path,
    snapshot: Dict[str, Any],
) -> Dict[str, Any]:
    """Restore exact bytes/presence without trusting any caller-supplied path."""
    value = _require_exact_keys(
        snapshot,
        allowed={"schema", "user_profile_id", "locations"},
        required={"schema", "user_profile_id", "locations"},
        label="Preference snapshot",
    )
    if value["schema"] != GAMEPAD_PREFERENCE_SNAPSHOT_SCHEMA_V1:
        raise ValueError("Unsupported gamepad preference snapshot schema")
    safe_user = _strict_user_profile_id(value["user_profile_id"])
    locations = _require_exact_keys(
        value["locations"],
        allowed={"global", "user_tendency"},
        required={"global", "user_tendency"},
        label="Preference snapshot locations",
    )

    # Decode and verify every payload before the first filesystem mutation.
    decoded = {
        "global": _decode_location_snapshot(locations["global"], "global"),
        "user_tendency": _decode_location_snapshot(
            locations["user_tendency"],
            "user_tendency",
        ),
    }
    targets = {
        "global": _strict_global_preferences_path(drive_root),
        "user_tendency": _strict_tendency_path(drive_root, safe_user),
    }
    failures: Dict[str, str] = {}
    service = TendencyService(profiles_root=tendency_profiles_root(drive_root))
    with service.mutation_lock(safe_user):
        for label in ("global", "user_tendency"):
            try:
                content = decoded[label]
                if content is None:
                    targets[label].unlink(missing_ok=True)
                else:
                    _atomic_write_bytes(targets[label], content)
            except Exception as exc:
                failures[label] = type(exc).__name__
    if failures:
        raise GamepadPreferenceRestoreError(failures)
    return {
        "status": "restored",
        "user_profile_id": safe_user,
        "locations": {label: "restored" for label in targets},
    }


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
        except (OSError, json.JSONDecodeError, ValueError) as exc:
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
    except (OSError, json.JSONDecodeError, ValueError) as exc:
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
