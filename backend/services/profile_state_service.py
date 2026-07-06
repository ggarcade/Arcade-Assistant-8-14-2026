"""Profile and active-actor state service for Vicky Voice.

The profile router has legacy endpoints that write separate files. This service
owns the appliance-grade path: normalize one profile bundle, write every local
truth file with atomic JSON replaces, and resolve the active cabinet actor for
other panels.
"""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from backend.services.backup import create_backup
from backend.services.policies import is_allowed_file


PROFILE_SCHEMA_VERSION = 1
DEFAULT_ACTIVE_ACTOR_TTL_HOURS = 12


@dataclass(frozen=True)
class ProfileStateError(Exception):
    code: str
    message: str
    status_code: int = 400

    def __str__(self) -> str:
        return self.message


def profile_dir(drive_root: Path) -> Path:
    return Path(drive_root) / ".aa" / "state" / "profile"


def profile_file(drive_root: Path) -> Path:
    return profile_dir(drive_root) / "user.json"


def consent_file(drive_root: Path) -> Path:
    return profile_dir(drive_root) / "consent.json"


def primary_profile_file(drive_root: Path) -> Path:
    return profile_dir(drive_root) / "primary_user.json"


def active_actor_file(drive_root: Path) -> Path:
    return profile_dir(drive_root) / "active_actor.json"


def scorekeeper_session_file(drive_root: Path) -> Path:
    return Path(drive_root) / ".aa" / "state" / "scorekeeper" / "active_session.json"


def _now_iso() -> str:
    return datetime.now().isoformat()


def _parse_datetime(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        return None


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    return data if isinstance(data, dict) else None


def _atomic_write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def _sanitize_profile_id(value: Any, fallback: str = "guest") -> str:
    text = str(value or "").strip().lower().replace(" ", "_")
    cleaned = "".join(ch for ch in text if ch.isalnum() or ch in {"-", "_"})
    cleaned = cleaned.strip("_-")
    return cleaned[:64] or fallback


def _initials_from_name(value: str) -> str:
    words = [part for part in str(value or "").replace("_", " ").split() if part]
    if not words:
        return "GST"
    if len(words) == 1:
        return words[0][:3].upper()
    return "".join(word[0] for word in words)[:3].upper()


def _seat_from_value(value: Any, fallback: str = "P1") -> str:
    text = str(value or "").strip().upper()
    if text in {"1", "2", "3", "4"}:
        text = f"P{text}"
    return text if text in {"P1", "P2", "P3", "P4"} else fallback


def _list_from_value(value: Any) -> List[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        return [line.strip() for line in value.splitlines() if line.strip()]
    return []


def _dict_from_value(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _normalize_roster(players: Iterable[Any], primary_display_name: str, seat: str) -> List[Dict[str, Any]]:
    roster: List[Dict[str, Any]] = []
    for index, raw in enumerate(list(players or [])[:4]):
        item = raw if isinstance(raw, dict) else {}
        position = index + 1
        slot = f"P{position}"
        raw_name = item.get("displayName") or item.get("name") or item.get("user") or ""
        name = str(raw_name or "").strip()
        occupied = bool(name and name.lower() not in {"none", "open", "open seat"})
        display_name = name if occupied else f"Open Seat {position}"
        roster.append({
            "seat": slot,
            "position": position,
            "display_name": display_name,
            "profile_id": _sanitize_profile_id(item.get("userId") or item.get("id") or name, f"guest_p{position}"),
            "initials": str(item.get("initials") or _initials_from_name(display_name)).upper()[:8],
            "controller": item.get("controller") or f"Joystick {position}",
            "occupied": occupied,
        })

    while len(roster) < 4:
        position = len(roster) + 1
        roster.append({
            "seat": f"P{position}",
            "position": position,
            "display_name": f"Open Seat {position}",
            "profile_id": f"guest_p{position}",
            "initials": "GST",
            "controller": f"Joystick {position}",
            "occupied": False,
        })

    requested_index = int(seat[-1]) - 1
    if 0 <= requested_index < len(roster):
        roster[requested_index].update({
            "display_name": primary_display_name,
            "occupied": True,
        })
    return roster


def _consent_from_payload(payload: Dict[str, Any], profile_id: str) -> Dict[str, Any]:
    consent_payload = payload.get("consent")
    if isinstance(consent_payload, dict):
        accepted = bool(consent_payload.get("accepted") or consent_payload.get("consent_active"))
        version = str(consent_payload.get("consentVersion") or consent_payload.get("version") or "2.0")[:16]
        scopes = _list_from_value(consent_payload.get("scopes"))
    else:
        accepted = bool(consent_payload if consent_payload is not None else payload.get("consent_active"))
        version = str(payload.get("consentVersion") or "2.0")[:16]
        scopes = _list_from_value(payload.get("consent_scopes") or payload.get("scopes"))

    return {
        "accepted": accepted,
        "consentVersion": version,
        "scopes": scopes,
        "userId": profile_id,
        "timestamp": _now_iso(),
    }


def normalize_profile_bundle(payload: Dict[str, Any], headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    headers = headers or {}
    display_name = str(
        payload.get("display_name")
        or payload.get("displayName")
        or payload.get("name")
        or "Guest"
    ).strip()[:80] or "Guest"
    profile_id = _sanitize_profile_id(
        payload.get("profile_id")
        or payload.get("user_id")
        or payload.get("userId")
        or display_name
    )
    initials = str(payload.get("initials") or _initials_from_name(display_name)).strip().upper()[:8] or "GST"
    seat = _seat_from_value(payload.get("player_position") or payload.get("seat") or payload.get("playerPosition"))
    vocabulary = _list_from_value(payload.get("vocabulary") or payload.get("custom_vocabulary"))
    voice_prefs = _dict_from_value(payload.get("voice_prefs") or payload.get("voiceAssignments"))
    players = payload.get("players") if isinstance(payload.get("players"), list) else []
    roster = _normalize_roster(players, display_name, seat)
    consent = _consent_from_payload(payload, profile_id)
    now = _now_iso()

    return {
        "profile_id": profile_id,
        "display_name": display_name,
        "initials": initials,
        "voice_prefs": voice_prefs,
        "vocabulary": vocabulary,
        "training_phrases": _list_from_value(payload.get("training_phrases")),
        "player_position": seat,
        "controller_assignment": payload.get("controller_assignment") or roster[int(seat[-1]) - 1]["controller"],
        "players": players,
        "roster": roster,
        "consent": consent,
        "consent_active": consent["accepted"],
        "custom_vocabulary": vocabulary,
        "device_id": headers.get("x-device-id") or headers.get("X-Device-Id") or "unknown",
        "panel": headers.get("x-panel") or headers.get("X-Panel") or "voice",
        "updated_at": now,
    }


def _ensure_allowed(paths: Iterable[Path], drive_root: Path, sanctioned_paths: Optional[List[str]]) -> None:
    if not sanctioned_paths:
        return
    for path in paths:
        if not is_allowed_file(path, drive_root, sanctioned_paths):
            raise ProfileStateError(
                code="path_not_sanctioned",
                message=f"File is outside sanctioned profile state paths: {path}",
                status_code=403,
            )


def _backup_existing(path: Path, drive_root: Path, backup_on_write: bool) -> Optional[str]:
    if not backup_on_write or not path.exists():
        return None
    return str(create_backup(path, drive_root))


def _append_change_log(drive_root: Path, headers: Dict[str, str], action: str, details: Dict[str, Any]) -> None:
    log_file = Path(drive_root) / ".aa" / "logs" / "changes.jsonl"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": _now_iso(),
        "scope": "profile",
        "action": action,
        "details": details,
        "device": headers.get("x-device-id", "unknown"),
        "panel": headers.get("x-panel", "voice"),
        "turn_mode": headers.get("x-turn-mode", "chat"),
    }
    with open(log_file, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def build_profile_objects(bundle: Dict[str, Any], drive_root: Path) -> Dict[str, Dict[str, Any]]:
    primary_path = primary_profile_file(drive_root)
    legacy_path = profile_file(drive_root)
    existing_primary = _read_json(primary_path) or {}
    existing_legacy = _read_json(legacy_path) or {}
    now = bundle["updated_at"]

    primary = {
        "user_id": bundle["profile_id"],
        "display_name": bundle["display_name"],
        "initials": bundle["initials"],
        "voice_prefs": bundle["voice_prefs"],
        "vocabulary": bundle["vocabulary"],
        "training_phrases": bundle["training_phrases"],
        "player_position": bundle["player_position"],
        "controller_assignment": bundle["controller_assignment"],
        "players": bundle["players"],
        "custom_vocabulary": bundle["custom_vocabulary"],
        "consent": bundle["consent"]["accepted"],
        "consent_active": bundle["consent_active"],
        "last_updated": now,
        "created_at": existing_primary.get("created_at") or now,
    }
    legacy = {
        **existing_legacy,
        "displayName": bundle["display_name"],
        "initials": bundle["initials"],
        "userId": bundle["profile_id"],
        "consent": bundle["consent"]["accepted"],
        "preferences": {
            **_dict_from_value(existing_legacy.get("preferences")),
            "voiceAssignments": bundle["voice_prefs"],
            "vocabulary": "\n".join(bundle["vocabulary"]),
            "players": bundle["players"],
            "playerPosition": bundle["player_position"],
        },
        "lastUpdated": now,
        "createdAt": existing_legacy.get("createdAt") or now,
    }
    active_actor = {
        "schema_version": PROFILE_SCHEMA_VERSION,
        "profile_id": bundle["profile_id"],
        "display_name": bundle["display_name"],
        "initials": bundle["initials"],
        "seat": bundle["player_position"],
        "source": "vicky_profile",
        "consent": bundle["consent"]["accepted"],
        "consent_scopes": bundle["consent"]["scopes"],
        "session_started_at": now,
        "expires_at": None,
        "updated_at": now,
        "device_id": bundle["device_id"],
        "panel": bundle["panel"],
        "roster": bundle["roster"],
    }
    return {
        "consent": bundle["consent"],
        "primary_profile": primary,
        "profile": legacy,
        "active_actor": active_actor,
    }


def save_profile_bundle(
    *,
    drive_root: Path,
    payload: Dict[str, Any],
    headers: Optional[Dict[str, str]] = None,
    sanctioned_paths: Optional[List[str]] = None,
    backup_on_write: bool = False,
) -> Dict[str, Any]:
    headers = {str(k).lower(): str(v) for k, v in (headers or {}).items() if v is not None}
    bundle = normalize_profile_bundle(payload, headers)
    objects = build_profile_objects(bundle, drive_root)
    targets = {
        "consent": consent_file(drive_root),
        "primary_profile": primary_profile_file(drive_root),
        "profile": profile_file(drive_root),
        "active_actor": active_actor_file(drive_root),
    }
    _ensure_allowed(targets.values(), drive_root, sanctioned_paths)

    backups: Dict[str, Optional[str]] = {}
    for key, path in targets.items():
        backups[key] = _backup_existing(path, drive_root, backup_on_write)
    for key, path in targets.items():
        _atomic_write_json(path, objects[key])

    _append_change_log(
        drive_root,
        headers,
        "profile_save_and_broadcast",
        {
            "profile_id": bundle["profile_id"],
            "display_name": bundle["display_name"],
            "targets": {key: str(path) for key, path in targets.items()},
        },
    )

    broadcast_event = {
        "type": "profile_updated",
        "user_id": bundle["profile_id"],
        "display_name": bundle["display_name"],
        "initials": bundle["initials"],
        "active_actor": objects["active_actor"],
        "profile": objects["primary_profile"],
        "source": "vicky_profile_state_service",
    }
    return {
        "status": "saved",
        "written_targets": {key: str(path) for key, path in targets.items()},
        "backup_paths": backups,
        "consent": objects["consent"],
        "primary_profile": objects["primary_profile"],
        "profile": objects["profile"],
        "active_actor": objects["active_actor"],
        "broadcast_event": broadcast_event,
    }


def _actor_is_stale(actor: Dict[str, Any], now: Optional[datetime] = None) -> bool:
    expires_at = _parse_datetime(actor.get("expires_at"))
    if not expires_at:
        return False
    return expires_at <= (now or datetime.now())


def _actor_from_scorekeeper_session(drive_root: Path, now: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    raw = _read_json(scorekeeper_session_file(drive_root))
    if not raw:
        return None
    expires_at = _parse_datetime(raw.get("expires_at"))
    if expires_at and expires_at <= (now or datetime.now()):
        return None
    display_name = str(raw.get("player_name") or raw.get("display_name") or "Guest").strip() or "Guest"
    profile_id = _sanitize_profile_id(raw.get("player_id") or raw.get("user_id") or display_name)
    players = raw.get("players") if isinstance(raw.get("players"), list) else []
    seat = "P1"
    for item in players:
        if not isinstance(item, dict):
            continue
        if str(item.get("id") or item.get("userId") or "").strip() == profile_id:
            seat = _seat_from_value(item.get("seat") or item.get("position"), "P1")
            break
    return {
        "schema_version": PROFILE_SCHEMA_VERSION,
        "profile_id": profile_id,
        "display_name": display_name,
        "initials": _initials_from_name(display_name),
        "seat": seat,
        "source": "scorekeeper_session",
        "consent": False,
        "consent_scopes": [],
        "session_started_at": raw.get("started_at") or raw.get("start_time"),
        "expires_at": raw.get("expires_at"),
        "updated_at": raw.get("last_activity") or raw.get("updated_at") or _now_iso(),
        "device_id": raw.get("device_id") or "unknown",
        "panel": raw.get("panel") or "scorekeeper",
        "roster": _normalize_roster(players, display_name, seat),
    }


def _actor_from_primary(drive_root: Path) -> Optional[Dict[str, Any]]:
    raw = _read_json(primary_profile_file(drive_root))
    if not raw:
        return None
    display_name = str(raw.get("display_name") or raw.get("displayName") or "Guest").strip() or "Guest"
    profile_id = _sanitize_profile_id(raw.get("user_id") or raw.get("userId") or display_name)
    seat = _seat_from_value(raw.get("player_position") or raw.get("playerPosition"), "P1")
    consent = bool(raw.get("consent") if "consent" in raw else raw.get("consent_active"))
    return {
        "schema_version": PROFILE_SCHEMA_VERSION,
        "profile_id": profile_id,
        "display_name": display_name,
        "initials": str(raw.get("initials") or _initials_from_name(display_name)).upper()[:8],
        "seat": seat,
        "source": "fallback_primary",
        "consent": consent,
        "consent_scopes": [],
        "session_started_at": raw.get("created_at"),
        "expires_at": None,
        "updated_at": raw.get("last_updated") or _now_iso(),
        "device_id": "unknown",
        "panel": "profile",
        "roster": _normalize_roster(raw.get("players") if isinstance(raw.get("players"), list) else [], display_name, seat),
    }


def _actor_from_user_profile(drive_root: Path) -> Optional[Dict[str, Any]]:
    raw = _read_json(profile_file(drive_root))
    if not raw:
        return None
    display_name = str(raw.get("displayName") or raw.get("display_name") or "Guest").strip() or "Guest"
    profile_id = _sanitize_profile_id(raw.get("userId") or raw.get("user_id") or display_name)
    seat = _seat_from_value(_dict_from_value(raw.get("preferences")).get("playerPosition"), "P1")
    return {
        "schema_version": PROFILE_SCHEMA_VERSION,
        "profile_id": profile_id,
        "display_name": display_name,
        "initials": str(raw.get("initials") or _initials_from_name(display_name)).upper()[:8],
        "seat": seat,
        "source": "fallback_primary",
        "consent": bool(raw.get("consent")),
        "consent_scopes": [],
        "session_started_at": raw.get("createdAt"),
        "expires_at": None,
        "updated_at": raw.get("lastUpdated") or _now_iso(),
        "device_id": "unknown",
        "panel": "profile",
        "roster": _normalize_roster(_dict_from_value(raw.get("preferences")).get("players") or [], display_name, seat),
    }


def _guest_actor() -> Dict[str, Any]:
    now = datetime.now()
    return {
        "schema_version": PROFILE_SCHEMA_VERSION,
        "profile_id": "guest",
        "display_name": "Guest",
        "initials": "GST",
        "seat": "P1",
        "source": "guest_session",
        "consent": False,
        "consent_scopes": [],
        "session_started_at": now.isoformat(),
        "expires_at": (now + timedelta(hours=DEFAULT_ACTIVE_ACTOR_TTL_HOURS)).isoformat(),
        "updated_at": now.isoformat(),
        "device_id": "unknown",
        "panel": "profile",
        "roster": _normalize_roster([], "Guest", "P1"),
    }


def resolve_active_actor(drive_root: Path, now: Optional[datetime] = None) -> Dict[str, Any]:
    actor_path = active_actor_file(drive_root)
    stored_actor = _read_json(actor_path)
    if stored_actor and not _actor_is_stale(stored_actor, now):
        return {
            "active_actor": stored_actor,
            "source": stored_actor.get("source") or "active_actor",
            "exists": True,
            "stale": False,
            "fallback_used": False,
        }

    for builder in (
        _actor_from_scorekeeper_session,
        _actor_from_primary,
        _actor_from_user_profile,
    ):
        actor = builder(drive_root) if builder is not _actor_from_scorekeeper_session else builder(drive_root, now)
        if actor:
            return {
                "active_actor": actor,
                "source": actor["source"],
                "exists": actor_path.exists(),
                "stale": bool(stored_actor),
                "fallback_used": True,
            }

    actor = _guest_actor()
    return {
        "active_actor": actor,
        "source": actor["source"],
        "exists": actor_path.exists(),
        "stale": bool(stored_actor),
        "fallback_used": True,
    }
