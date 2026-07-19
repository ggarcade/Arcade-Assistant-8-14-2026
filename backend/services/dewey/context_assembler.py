"""Dewey prompt context assembler.

This module builds a read-only, compact player context block for Dewey chat
turns. It bridges the cabinet active-actor state and existing tendency files
without creating, migrating, or modifying profile data.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import structlog

from backend.services.profile_state_service import resolve_active_actor

logger = structlog.get_logger(__name__)

MAX_LIST_ITEMS = 4


class ContextAssembler:
    """Assembles Dewey's hidden player context from local cabinet state.

    Args:
        drive_root: Root of the Arcade Assistant drive/state tree.

    The assembler is intentionally read-only. Missing files, stale active
    actors, corrupt tendency JSON, or profile resolver errors degrade to an
    empty context string instead of interrupting chat.
    """

    def __init__(self, drive_root: Path) -> None:
        self.drive_root = Path(drive_root)

    def assemble(self, user_id: Optional[str] = None) -> str:
        """Build a prompt-ready context string for a Dewey chat turn.

        Args:
            user_id: Optional caller-supplied user/display name used only as a
                fallback when active-actor state is unavailable.

        Returns:
            A compact multi-line context string, or an empty string when no
            meaningful local identity or preference data is available.
        """
        identity = self._tier1_identity(user_id)
        preferences = self._tier2_preferences(identity.get("profile_id"))
        guardrails = self._tier3_guardrails(identity, preferences)
        return self._format_context(identity, preferences, guardrails)

    def _tier1_identity(self, user_id: Optional[str]) -> Dict[str, Any]:
        """Resolve the active cabinet actor from local profile state."""
        fallback_id = _sanitize_profile_id(user_id)
        fallback_name = str(user_id or "").strip() or "Guest"
        try:
            resolved = resolve_active_actor(self.drive_root)
        except Exception as exc:
            logger.debug("dewey_context_active_actor_failed", error=str(exc))
            resolved = {}

        actor = resolved.get("active_actor") if isinstance(resolved, dict) else {}
        actor = actor if isinstance(actor, dict) else {}
        profile_id = _sanitize_profile_id(actor.get("profile_id"))
        source = str(resolved.get("source") or actor.get("source") or "").strip()
        is_request_fallback = False
        if profile_id == "guest" and fallback_id != "guest":
            profile_id = fallback_id
            is_request_fallback = True
        display_name = str(actor.get("display_name") or fallback_name).strip() or "Guest"
        if is_request_fallback:
            display_name = fallback_name

        return {
            "profile_id": profile_id,
            "display_name": display_name,
            "initials": str(actor.get("initials") or "").strip(),
            "seat": str(actor.get("seat") or "").strip(),
            "source": source or ("request_user" if is_request_fallback else "guest_session"),
            "consent": bool(actor.get("consent")),
            "fallback_used": bool(resolved.get("fallback_used")) if isinstance(resolved, dict) else True,
            "is_request_fallback": is_request_fallback,
        }

    def _tier2_preferences(self, profile_id: Optional[str]) -> Dict[str, Any]:
        """Read the selected profile's tendency data without creating files."""
        safe_profile_id = _sanitize_profile_id(profile_id)
        for path in self._tendency_candidates(safe_profile_id):
            data = _read_json(path)
            if data:
                data["_source_path"] = str(path)
                return data
        return {}

    def _tier3_guardrails(self, identity: Dict[str, Any], preferences: Dict[str, Any]) -> Dict[str, Any]:
        """Derive Dewey guardrails from identity and tendency data."""
        core = preferences.get("core") if isinstance(preferences.get("core"), dict) else {}
        pref = preferences.get("preferences") if isinstance(preferences.get("preferences"), dict) else {}
        metadata = pref.get("metadata") if isinstance(pref.get("metadata"), dict) else {}
        kid_mode = bool(
            identity.get("kid_mode")
            or str(core.get("age_group") or "").lower() == "kid"
            or pref.get("kid_mode")
            or metadata.get("kid_mode")
        )
        family_safe = bool(kid_mode or pref.get("family_safe") or metadata.get("family_safe"))
        return {
            "kid_mode": kid_mode,
            "family_safe": family_safe,
            "consent": bool(identity.get("consent")),
        }

    def _format_context(
        self,
        identity: Dict[str, Any],
        preferences: Dict[str, Any],
        guardrails: Dict[str, Any],
    ) -> str:
        """Format identity, preference metrics, and guardrails for a prompt."""
        if not preferences and (identity.get("profile_id") == "guest" or identity.get("is_request_fallback")):
            # still surface artwork facts even for guests (static knowledge for LLM)
            artwork_ctx = _dewey_artwork_facts()
            return artwork_ctx if artwork_ctx else ""

        lines: List[str] = []
        display_name = str(identity.get("display_name") or "Guest").strip()
        profile_id = str(identity.get("profile_id") or "guest").strip()
        seat = str(identity.get("seat") or "").strip()
        seat_suffix = f", seat {seat}" if seat else ""
        lines.append(f"Player: {display_name} (profile_id: {profile_id}{seat_suffix})")

        summary = str(preferences.get("ai_summary") or "").strip()
        if summary:
            lines.append(f"Profile summary: {summary}")

        lines.extend(_format_preference_lines(preferences))
        lines.append(
            "Guardrails: "
            f"kid_mode={str(bool(guardrails.get('kid_mode'))).lower()}, "
            f"family_safe={str(bool(guardrails.get('family_safe'))).lower()}, "
            f"consent={str(bool(guardrails.get('consent'))).lower()}"
        )

        # Surface Dewey custom artwork platform list and media facts higher in the prompt context.
        # WHY (3rd file slice): So Gemini knows upfront the exact platforms and available media
        # types in the custom 'Dewey Images Artwork' repo (especially consoles). Enables
        # accurate responses like "I have 17 box arts for NES in my archive" and proper
        # tool use without hallucination. Static, small, always available.
        artwork_ctx = _dewey_artwork_facts()
        if artwork_ctx:
            lines.append("")
            lines.append(artwork_ctx)

        return "\n".join(line for line in lines if line.strip())

    def _tendency_candidates(self, profile_id: str) -> List[Path]:
        """Return canonical and legacy tendency file candidates."""
        return [
            self.drive_root / "Arcade Assistant" / "profiles" / profile_id / "tendencies.json",
            self.drive_root / ".aa" / "state" / "voice" / "profiles" / profile_id / "tendencies.json",
        ]


def _sanitize_profile_id(value: Any) -> str:
    text = str(value or "").strip().lower().replace(" ", "_")
    cleaned = "".join(ch for ch in text if ch.isalnum() or ch in {"-", "_"})
    return cleaned.strip("_-")[:64] or "guest"


def _read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        logger.debug("dewey_context_tendency_json_invalid", path=str(path), error=str(exc))
        return {}
    except OSError as exc:
        logger.debug("dewey_context_tendency_read_failed", path=str(path), error=str(exc))
        return {}
    return data if isinstance(data, dict) else {}


def _list_values(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()][:MAX_LIST_ITEMS]


def _format_preference_lines(preferences: Dict[str, Any]) -> List[str]:
    pref = preferences.get("preferences") if isinstance(preferences.get("preferences"), dict) else {}
    stats = preferences.get("stats") if isinstance(preferences.get("stats"), dict) else {}
    recent = preferences.get("recent") if isinstance(preferences.get("recent"), dict) else {}

    lines: List[str] = []
    favorites = []
    for label, key in (
        ("genres", "favorite_genres"),
        ("platforms", "favorite_platforms"),
        ("games", "favorite_games"),
    ):
        values = _list_values(pref.get(key))
        if values:
            favorites.append(f"{label}: {', '.join(values)}")
    if favorites:
        lines.append(f"Favorites: {'; '.join(favorites)}")

    stats_parts = []
    for label, key in (
        ("sessions", "total_sessions"),
        ("play_time_minutes", "total_play_time_minutes"),
        ("games_played", "games_played_count"),
        ("peak_play_time", "peak_play_time"),
    ):
        value = stats.get(key)
        if value not in (None, "", 0):
            stats_parts.append(f"{label}: {value}")
    if stats_parts:
        lines.append(f"Play stats: {'; '.join(stats_parts)}")

    last_games = recent.get("last_10_games")
    if isinstance(last_games, list) and last_games:
        titles = _list_values([
            item.get("title") if isinstance(item, dict) else item
            for item in last_games
        ])
        if titles:
            lines.append(f"Recent games: {', '.join(titles)}")
    return lines


def _dewey_artwork_facts() -> str:
    """Load compact summary of custom Dewey artwork repository for prompt grounding.

    WHY: Surfaces the list of platforms and media facts from the precomputed
    dewey_platform_registry.json (generated by the build script from the actual
    'Dewey Images Artwork for Arcade Assistant General Questions' folder).
    This lets the LLM (Gemini) know exactly what exists ('I have X box arts for NES')
    without hallucinating, and encourages correct use of show_game_media with platform.
    Keeps prompt small by limiting to top platforms and samples.
    """
    try:
        # Path relative to this module: .../backend/services/dewey/context_assembler.py
        # -> .../backend/data/dewey_platform_registry.json
        here = Path(__file__).resolve()
        reg_path = here.parents[3] / "backend" / "data" / "dewey_platform_registry.json"
        if not reg_path.exists():
            # fallback for dev runs from project root
            reg_path = Path.cwd() / "backend" / "data" / "dewey_platform_registry.json"
        if not reg_path.exists():
            return ""
        with reg_path.open("r", encoding="utf-8") as f:
            reg = json.load(f)
        platforms = reg.get("platforms", [])
        if not platforms:
            return ""
        lines = ["DEWEY CUSTOM ARTWORK ARCHIVE (use for console game visuals):"]
        for p in platforms[:6]:  # limit size
            folder = str(p.get("folder", ""))
            count = p.get("item_count", 0)
            samples = ", ".join(p.get("media_types_sample", [])[:3])
            lines.append(f"  - {folder}: {count} items (sample: {samples})")
        if len(platforms) > 6:
            lines.append(f"  ... +{len(platforms)-6} more platforms in archive.")
        lines.append("Simple lookup rule for you (Gemini): When user asks about console game art (even obscure titles), use platform from above + game_title in show_game_media tool. The resolver does fuzzy matching on title_key for obscure names. It returns paths from this archive only.")
        lines.append("You can state 'I have X items for Y on Z in my custom archive' using the counts above.")
        return "\n".join(lines)
    except Exception as exc:
        logger.debug("dewey_artwork_registry_load_failed", error=str(exc))
        return ""
