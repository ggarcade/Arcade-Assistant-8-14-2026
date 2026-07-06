"""ScoreKeeper Sam player context.

Sam should attribute scores and tournament outcomes to the local cabinet truth:
the active Vicky session when present, then the primary profile, then a Guest
fallback. This service keeps that resolution out of route handlers so tournament
records stay readable and consistent.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


GUEST_PLAYER_RECORD: Dict[str, Any] = {
    "displayName": "Guest",
    "userId": "guest",
    "initials": "GST",
    "source": "guest",
    "seat": None,
    "consent": {"accepted": False, "scopes": []},
}


def initials_from_name(name: Optional[str]) -> str:
    """Build a stable three-letter arcade initial from a display name."""
    text = str(name or "").strip()
    if not text:
        return "GST"

    words = [part for part in re.split(r"[^A-Za-z0-9]+", text.upper()) if part]
    if len(words) >= 3:
        return "".join(word[0] for word in words[:3])[:3]
    if len(words) == 2:
        return (words[0][0] + words[1][:2]).ljust(3, "X")[:3]
    compact = re.sub(r"[^A-Z0-9]", "", text.upper())
    return (compact[:3] or "GST").ljust(3, "X")


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _session_is_fresh(session: Dict[str, Any]) -> bool:
    expires_at = session.get("expires_at")
    if not expires_at:
        return True
    try:
        return datetime.now() <= datetime.fromisoformat(str(expires_at))
    except Exception:
        return True


def _normalize_seat(raw: Any, fallback_index: Optional[int] = None) -> Optional[str]:
    if isinstance(raw, str) and raw.strip():
        text = raw.strip().upper()
        if re.fullmatch(r"P[1-4]", text):
            return text
        if text.isdigit():
            return f"P{max(1, min(4, int(text)))}"
    try:
        value = int(raw)
        if 1 <= value <= 4:
            return f"P{value}"
    except Exception:
        pass
    if fallback_index is not None:
        return f"P{fallback_index + 1}"
    return None


class SamPlayerContextService:
    """Resolve active player and tournament roster records for Sam."""

    def __init__(self, drive_root: Path):
        self.drive_root = Path(drive_root)
        self.profile_dir = self.drive_root / ".aa" / "state" / "profile"
        self.active_actor_file = self.profile_dir / "active_actor.json"
        self.session_file = self.drive_root / ".aa" / "state" / "scorekeeper" / "active_session.json"

    def get_active_context(self) -> Dict[str, Any]:
        """Return the active cabinet player context with a Guest fallback."""
        active_actor = _read_json(self.active_actor_file)
        if active_actor and _session_is_fresh(active_actor):
            record = self._record_from_active_actor(active_actor)
            if record:
                return record

        session = _read_json(self.session_file)
        if session and _session_is_fresh(session):
            record = self._record_from_session(session)
            if record:
                return record

        primary = _read_json(self.profile_dir / "primary_user.json")
        if primary:
            record = self._record_from_profile(primary, source="primary_profile")
            if record:
                return record

        user = _read_json(self.profile_dir / "user.json")
        if user:
            record = self._record_from_profile(user, source="profile")
            if record:
                return record

        return dict(GUEST_PLAYER_RECORD)

    def get_roster_records(self, player_names: List[str]) -> List[Dict[str, Any]]:
        """Return readable player records matching the bracket player order."""
        active = self.get_active_context()
        session = _read_json(self.session_file) or {}
        session_players = session.get("players") if isinstance(session, dict) else []

        session_records: List[Dict[str, Any]] = []
        if isinstance(session_players, list):
            for index, raw in enumerate(session_players):
                if isinstance(raw, dict):
                    session_records.append(self._record_from_session_player(raw, index))

        records: List[Dict[str, Any]] = []
        for index, name in enumerate(player_names):
            display_name = str(name or "").strip() or f"Player {index + 1}"
            matched = self._find_session_record(display_name, session_records)
            if matched:
                record = dict(matched)
                record["seat"] = record.get("seat") or _normalize_seat(index + 1)
                records.append(record)
                continue

            if display_name.casefold() == str(active.get("displayName", "")).casefold():
                record = dict(active)
                record["seat"] = record.get("seat") or _normalize_seat(index + 1)
                records.append(record)
                continue

            records.append({
                "displayName": display_name,
                "userId": None,
                "initials": initials_from_name(display_name),
                "source": "manual",
                "seat": _normalize_seat(index + 1),
                "consent": {"accepted": False, "scopes": []},
            })
        return records

    def _profile_consent(self) -> Dict[str, Any]:
        consent = _read_json(self.profile_dir / "consent.json") or {}
        accepted = bool(consent.get("accepted") or consent.get("consent_active"))
        scopes = consent.get("scopes") if isinstance(consent.get("scopes"), list) else []
        return {"accepted": accepted, "scopes": scopes}

    def _record_from_profile(self, profile: Dict[str, Any], *, source: str) -> Optional[Dict[str, Any]]:
        display_name = (
            profile.get("display_name")
            or profile.get("displayName")
            or profile.get("name")
            or profile.get("player_name")
        )
        if not display_name:
            return None
        initials = profile.get("initials") or initials_from_name(str(display_name))
        seat = _normalize_seat(profile.get("player_position") or profile.get("seat"))
        return {
            "displayName": str(display_name).strip(),
            "userId": profile.get("user_id") or profile.get("userId") or profile.get("player_id"),
            "initials": str(initials).strip().upper()[:3] or initials_from_name(str(display_name)),
            "source": source,
            "seat": seat,
            "consent": profile.get("consent") if isinstance(profile.get("consent"), dict) else self._profile_consent(),
        }

    def _record_from_active_actor(self, actor: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        display_name = actor.get("display_name") or actor.get("displayName")
        if not display_name:
            return None
        consent = {
            "accepted": bool(actor.get("consent")),
            "scopes": actor.get("consent_scopes") if isinstance(actor.get("consent_scopes"), list) else [],
        }
        return {
            "displayName": str(display_name).strip(),
            "userId": actor.get("profile_id") or actor.get("user_id") or actor.get("userId"),
            "initials": str(actor.get("initials") or initials_from_name(str(display_name))).strip().upper()[:3],
            "source": actor.get("source") or "active_actor",
            "seat": _normalize_seat(actor.get("seat")),
            "consent": consent,
        }

    def _record_from_session(self, session: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        display_name = session.get("player_name") or session.get("displayName")
        if not display_name:
            return None

        session_players = session.get("players")
        seat = None
        if isinstance(session_players, list):
            matched = self._find_session_record(
                str(display_name),
                [
                    self._record_from_session_player(raw, index)
                    for index, raw in enumerate(session_players)
                    if isinstance(raw, dict)
                ],
            )
            if matched:
                seat = matched.get("seat")

        return {
            "displayName": str(display_name).strip(),
            "userId": session.get("player_id") or session.get("user_id") or session.get("userId"),
            "initials": initials_from_name(str(display_name)),
            "source": session.get("source") or "session",
            "seat": seat,
            "consent": self._profile_consent(),
        }

    def _record_from_session_player(self, raw: Dict[str, Any], index: int) -> Dict[str, Any]:
        display_name = raw.get("name") or raw.get("user") or f"Player {index + 1}"
        return {
            "displayName": str(display_name).strip() or f"Player {index + 1}",
            "userId": raw.get("id") or raw.get("player_id") or raw.get("user_id"),
            "initials": raw.get("initials") or initials_from_name(str(display_name)),
            "source": "session_roster",
            "seat": _normalize_seat(raw.get("seat") or raw.get("position"), index),
            "consent": self._profile_consent(),
        }

    @staticmethod
    def _find_session_record(display_name: str, records: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        target = str(display_name or "").strip().casefold()
        if not target:
            return None
        for record in records:
            if str(record.get("displayName") or "").strip().casefold() == target:
                return record
        return None
