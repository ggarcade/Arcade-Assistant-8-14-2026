"""
Unified Tendency Service for Arcade Assistant
Manages the per-profile tendency file that ALL panels read/write.

The tendency file is the "long-term memory" of each user - their preferences,
play history, controller settings, and panel-specific data. This service
implements the TENDENCIES_CONTRACT.md specification.
"""

import json
import logging
import os
import tempfile
import copy
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from collections import Counter

from backend.constants.drive_root import get_drive_root
logger = logging.getLogger(__name__)

_TENDENCY_LOCKS: Dict[str, threading.RLock] = {}
_TENDENCY_LOCKS_GUARD = threading.Lock()


def _tendency_lock(path: Path) -> threading.RLock:
    """Share one in-process transaction lock across every canonical service instance."""
    # Path.resolve() changes spelling on Windows when an 8.3 path becomes a
    # long path, so use a stable absolute spelling for the process lock key.
    key = os.path.normcase(os.path.abspath(str(path)))
    with _TENDENCY_LOCKS_GUARD:
        return _TENDENCY_LOCKS.setdefault(key, threading.RLock())

# Default tendency file structure (v2 - human-readable)
DEFAULT_TENDENCY_SCHEMA = {
    "profile_id": "",
    
    # Core identity - WHO is this person?
    "core": {
        "display_name": "",
        "initials": "",
        "age_group": "adult",  # kid, teen, adult, senior
        "preferred_language": "en",
        "avatar": None
    },
    
    # Gaming preferences - WHAT do they like?
    "preferences": {
        "favorite_genres": [],         # ["Fighting", "Platformer", "Shmup"]
        "favorite_platforms": [],       # ["Arcade", "SNES", "PlayStation"]
        "favorite_eras": [],           # ["80s", "90s", "2000s"]
        "favorite_games": [],          # Top 10 games by play count
        "disliked_genres": [],         # Genres to avoid in recommendations
        "difficulty_preference": "medium",  # easy, medium, hard, expert
        "session_length_preference": "medium",  # quick (15m), medium (30m), long (60m+)
        "multiplayer_preference": "both"  # solo, coop, versus, both
    },
    
    # Play statistics - HOW do they play?
    "stats": {
        "total_sessions": 0,
        "total_play_time_minutes": 0,
        "games_played_count": 0,
        "avg_session_minutes": 0,
        "longest_session_minutes": 0,
        "first_session": None,
        "last_session": None,
        "peak_play_time": "evening",    # morning, afternoon, evening, night
        "most_active_day": "saturday"   # day of week
    },
    
    # Recent activity - WHAT have they done lately?
    "recent": {
        "last_10_games": [],  # [{game_id, title, platform, played_at, duration_mins}]
        "last_genre": None,
        "last_platform": None,
        "current_streak_days": 0
    },
    
    # Panel-specific namespaces - each panel owns its section
    "panels": {
        "vicky_voice": {
            "voice_id": None,           # ElevenLabs voice clone ID
            "wake_word_enabled": True,
            "tts_speed": 1.0,
            "custom_vocabulary": [],    # Custom words for STT
            "greeting_style": "friendly"  # friendly, formal, playful
        },

        "controller_chuck": {
            "preferred_layout": "default",
            "owned_controllers": [],    # [{type, name, player_slot}]
            "button_remap_profile": None,
            "sensitivity": 1.0,
            "invert_y_axis": False
        },
        
        "console_wizard": {
            "auto_config_enabled": True,
            "preferred_emulators": {},  # {platform: emulator_name}
            "shader_preference": "crt"  # none, crt, lcd, custom
        },
        
        "launchbox_lora": {
            "show_favorites_first": True,
            "hide_played_recently": False,
            "recommendation_style": "adventurous"  # safe, balanced, adventurous
        },
        
        "scorekeeper_sam": {
            "display_on_leaderboard": True,
            "initials_for_hiscore": "",
            "tournament_wins": 0,
            "elo_rating": 1200
        },
        
        "gunner": {
            "handedness": "right",      # left, right
            "gun_sensitivity": 1.0,
            "calibration_profile": None,
            "preferred_reticle": "crosshair"
        },
        
        "led_blinky": {
            "brightness": 0.8,
            "theme": "default",
            "reactive_mode": True
        },
        
        "dewey": {
            "trivia_difficulty": "medium",
            "trivia_categories": ["arcade", "console", "mixed"],
            "trivia_best_streak": 0
        },
        
        "doc": {
            "explanation_style": "concise",  # concise, detailed, eli5
            "show_technical_details": False
        }
    },
    
    # AI context - summary for LLM prompts
    "ai_summary": "",
    
    # Metadata
    "meta": {
        "version": 2,
        "storage_revision": 0,
        "created_at": None,
        "last_modified": None,
        "schema_version": "2.0"
    }
}


class TendencyService:
    """
    Unified service for reading/writing tendency files.
    
    All panels should use this service to access user preferences.
    Each panel can only write to its own namespace under 'panels'.
    """
    
    def __init__(self, profiles_root: Optional[Path] = None):
        """
        Initialize the tendency service.
        
        Args:
            profiles_root: Root directory for profiles. Defaults to A:/Arcade Assistant/profiles
        """
        if profiles_root:
            self.profiles_root = Path(profiles_root)
        else:
            self.profiles_root = get_drive_root(context="tendency_service") / "Arcade Assistant" / "profiles"
        
        self.profiles_root.mkdir(parents=True, exist_ok=True)
    
    def _get_tendency_path(self, profile_id: str) -> Path:
        """Get the path to a profile's tendency file."""
        profile_dir = self._canonical_tendency_path(profile_id).parent
        profile_dir.mkdir(parents=True, exist_ok=True)
        resolved_root = self.profiles_root.resolve()
        resolved_profile_dir = profile_dir.resolve()
        if resolved_profile_dir.parent != resolved_root:
            raise ValueError(f"Canonical tendency profile '{profile_id}' escapes the profiles root")
        return resolved_profile_dir / "tendencies.json"

    @classmethod
    def _validated_profile_id(cls, profile_id: str) -> str:
        value = str(profile_id or "").strip()
        if not value or value in {".", ".."} or "/" in value or "\\" in value:
            raise ValueError("profile_id must be one non-empty path segment")
        if cls._normalize_profile_id(value) == "guest" and value.casefold() != "guest":
            raise ValueError("profile_id cannot alias the Guest profile")
        return value

    @staticmethod
    def _normalize_profile_id(profile_id: str) -> str:
        """Preserve the service's legacy normalization contract for internal callers."""
        safe_id = "".join(c for c in str(profile_id) if c.isalnum() or c in "-_").lower()
        return safe_id or "guest"

    def _canonical_tendency_path(self, profile_id: str) -> Path:
        """Resolve the canonical file without creating profile storage."""
        profile_id = self._validated_profile_id(profile_id)
        return self.profiles_root / self._normalize_profile_id(profile_id) / "tendencies.json"

    def mutation_lock(self, profile_id: str) -> threading.RLock:
        """Return the canonical per-profile read-modify-write lock."""
        return _tendency_lock(self._canonical_tendency_path(profile_id))

    @staticmethod
    def _assert_profile_identity(profile_id: str, data: Dict[str, Any]) -> None:
        """Fail closed when two distinct names normalize onto one canonical file."""
        stored_profile_id = data.get("profile_id")
        if stored_profile_id in (None, ""):
            return
        if str(stored_profile_id).strip().casefold() != str(profile_id).strip().casefold():
            raise ValueError(
                f"Canonical tendency identity collision: requested '{profile_id}' but file belongs to "
                f"'{stored_profile_id}'"
            )

    def _legacy_tendency_path(self, profile_id: str) -> Optional[Path]:
        """Resolve Vicky's pre-canonical profile location when roots prove the layout."""
        root = self.profiles_root
        if root.name.casefold() != "profiles" or root.parent.name.casefold() != "arcade assistant":
            return None
        drive_root = root.parent.parent
        legacy_root = drive_root / ".aa" / "state" / "voice" / "profiles"
        normalized_id = self._normalize_profile_id(profile_id)
        matches: List[Path] = []

        if legacy_root.is_dir():
            resolved_root = legacy_root.resolve()
            for child in legacy_root.iterdir():
                if not child.is_dir() or self._normalize_profile_id(child.name) != normalized_id:
                    continue
                candidate = (child / "tendencies.json").resolve()
                if candidate.parent.parent != resolved_root:
                    raise ValueError(
                        f"Legacy tendency profile '{child.name}' escapes the legacy profiles root"
                    )
                if candidate.is_file():
                    matches.append(candidate)

        if len(matches) > 1:
            names = ", ".join(sorted(path.parent.name for path in matches))
            raise ValueError(f"Ambiguous legacy tendency profiles for '{profile_id}': {names}")
        if matches:
            return matches[0]
        return None
    
    def load(self, profile_id: str) -> Dict[str, Any]:
        """Load under the canonical per-profile transaction lock."""
        profile_id = self._validated_profile_id(profile_id)
        with self.mutation_lock(profile_id):
            return self._load_locked(profile_id)

    def _load_locked(self, profile_id: str) -> Dict[str, Any]:
        """
        Load a profile's tendency file, creating if needed.
        
        Args:
            profile_id: Unique profile identifier

        Returns:
            The tendency data dictionary
        """
        path = self._canonical_tendency_path(profile_id)
        if path.parent.exists():
            resolved_parent = path.parent.resolve()
            if resolved_parent.parent != self.profiles_root.resolve():
                raise ValueError(f"Canonical tendency profile '{profile_id}' escapes the profiles root")
            path = resolved_parent / path.name
        
        if path.exists():
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    data = json.load(f)

                if not isinstance(data, dict):
                    raise ValueError("Canonical tendency content must be a JSON object")
                # Validate the identity carried by the stored bytes before a
                # migration can normalize or replace profile_id.
                self._assert_profile_identity(profile_id, data)

                # Migrate if needed
                data = self._migrate_schema(data, profile_id)
                self._assert_profile_identity(profile_id, data)
                if self._adopt_archived_player_analytics(data, profile_id):
                    self.save(profile_id, data)
                return data
                
            except json.JSONDecodeError:
                logger.warning(f"Corrupt tendency file for {profile_id}, creating new")

        else:
            legacy_path = self._legacy_tendency_path(profile_id)
            if legacy_path is not None and legacy_path.is_file():
                try:
                    with open(legacy_path, "r", encoding="utf-8") as legacy_file:
                        legacy_data = json.load(legacy_file)
                    if not isinstance(legacy_data, dict):
                        raise ValueError("legacy tendency content must be a JSON object")
                    self._assert_profile_identity(profile_id, legacy_data)
                    data = self._migrate_schema(legacy_data, profile_id)
                    if not isinstance(data, dict) or not isinstance(data.get("meta"), dict):
                        raise ValueError("legacy tendency content has invalid metadata")
                except (OSError, json.JSONDecodeError, TypeError, AttributeError, KeyError, ValueError) as exc:
                    raise ValueError(
                        f"Legacy tendency file for '{profile_id}' could not be migrated; "
                        "canonical state was not changed"
                    ) from exc

                data["meta"]["migrated_from"] = str(legacy_path)
                self.save(profile_id, data)
                return data
        
        # Create new tendency file
        data = self._create_default(profile_id)
        self.save(profile_id, data)
        return data
    
    def save(self, profile_id: str, data: Dict[str, Any]) -> None:
        """Save under the canonical per-profile transaction lock."""
        profile_id = self._validated_profile_id(profile_id)
        with self.mutation_lock(profile_id):
            self._save_locked(profile_id, data)

    def _save_locked(self, profile_id: str, data: Dict[str, Any]) -> None:
        """
        Save a profile's tendency file.
        
        Args:
            profile_id: Unique profile identifier
            data: The tendency data to save
        """
        path = self._get_tendency_path(profile_id)
        self._assert_profile_identity(profile_id, data)

        current_revision = 0
        if path.exists():
            try:
                with open(path, "r", encoding="utf-8") as current_file:
                    current = json.load(current_file)
            except json.JSONDecodeError:
                current = None
            if isinstance(current, dict):
                self._assert_profile_identity(profile_id, current)
                try:
                    current_revision = max(0, int(current.get("meta", {}).get("storage_revision", 0)))
                    incoming_revision = max(0, int(data.get("meta", {}).get("storage_revision", 0)))
                except (AttributeError, TypeError, ValueError) as exc:
                    raise ValueError("Canonical tendency storage revision is invalid") from exc
                if incoming_revision != current_revision:
                    raise RuntimeError(
                        f"Canonical tendency profile '{profile_id}' changed after it was read; reload and retry"
                    )

        payload = copy.deepcopy(data)
        payload.setdefault("meta", {})["storage_revision"] = current_revision + 1
        payload["meta"]["last_modified"] = datetime.now(timezone.utc).isoformat()
        payload["ai_summary"] = self._generate_ai_summary(payload)

        temporary_path: Optional[Path] = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                json.dump(payload, temporary_file, indent=2, ensure_ascii=False)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
            os.replace(temporary_path, path)
        except Exception:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
            raise

        data.clear()
        data.update(payload)
        
        logger.debug(f"Saved tendency file for {profile_id}")

    def _apply_player_analytics(self, data: Dict[str, Any], analytics: Dict[str, Any]) -> None:
        """Store Scorekeeper's flat contract and refresh shared read projections."""
        if not isinstance(analytics, dict):
            raise ValueError("player tendency analytics must be an object")

        favorite_genres = analytics.get("favorite_genres", [])
        favorite_platforms = analytics.get("favorite_platforms", [])
        recent_games = analytics.get("recent_games", [])
        play_patterns = analytics.get("play_patterns", {})
        if not isinstance(favorite_genres, list) or not all(isinstance(item, str) for item in favorite_genres):
            raise ValueError("favorite_genres must be a list of strings")
        if not isinstance(favorite_platforms, list) or not all(isinstance(item, str) for item in favorite_platforms):
            raise ValueError("favorite_platforms must be a list of strings")
        if not isinstance(recent_games, list) or not all(isinstance(item, dict) for item in recent_games):
            raise ValueError("recent_games must be a list of objects")
        if not isinstance(play_patterns, dict):
            raise ValueError("play_patterns must be an object")

        scorekeeper = data.setdefault("panels", {}).setdefault("scorekeeper_sam", {})
        stored_analytics = scorekeeper.get("player_tendencies")
        stored_analytics = stored_analytics if isinstance(stored_analytics, dict) else None

        try:
            total_sessions = max(0, int(analytics.get("total_sessions", 0)))
            projected_games = []
            total_duration = 0.0
            for game in recent_games:
                play_count = max(0, int(game.get("play_count", 1)))
                duration = max(0.0, float(game.get("total_duration_minutes", 0) or 0))
                total_duration += duration
                projected_games.append({
                    "game_id": game.get("game_id"),
                    "title": game.get("title"),
                    "platform": game.get("platform"),
                    "genre": game.get("genre"),
                    "played_at": game.get("last_played"),
                    "duration_mins": duration,
                    "play_count": play_count,
                })
            average_duration = max(0, int(play_patterns.get("avg_session_duration", 0) or 0))
            prior_recent_games = stored_analytics.get("recent_games", []) if stored_analytics else []
            if not isinstance(prior_recent_games, list) or not all(
                isinstance(item, dict) for item in prior_recent_games
            ):
                raise ValueError("stored player tendency recent_games must be a list of objects")
            prior_duration_by_game = {
                game.get("game_id"): max(0.0, float(game.get("total_duration_minutes", 0) or 0))
                for game in prior_recent_games
                if game.get("game_id") is not None
            }
            measured_duration_delta = sum(
                max(0.0, game["duration_mins"] - prior_duration_by_game.get(game.get("game_id"), 0.0))
                for game in projected_games
                if game.get("game_id") is not None
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("player tendency analytics contain invalid numeric values") from exc

        favorite_games = [
            game.get("title")
            for game in sorted(
                projected_games,
                key=lambda game: game["play_count"],
                reverse=True,
            )[:10]
            if game.get("title")
        ]
        prior_favorite_games = [
            game.get("title")
            for game in sorted(
                prior_recent_games,
                key=lambda game: max(0, int(game.get("play_count", 1))),
                reverse=True,
            )[:10]
            if game.get("title")
        ]

        compatibility_payload = {
            "player_name": analytics.get("player_name"),
            "created_at": analytics.get("created_at"),
            "total_sessions": total_sessions,
            "favorite_genres": copy.deepcopy(favorite_genres),
            "favorite_platforms": copy.deepcopy(favorite_platforms),
            "recent_games": copy.deepcopy(recent_games),
            "play_patterns": copy.deepcopy(play_patterns),
        }
        scorekeeper["player_tendencies"] = compatibility_payload

        preferences = data.setdefault("preferences", {})
        prior_genres = stored_analytics.get("favorite_genres", []) if stored_analytics else []
        prior_platforms = stored_analytics.get("favorite_platforms", []) if stored_analytics else []
        if not preferences.get("favorite_genres") or (
            stored_analytics and preferences.get("favorite_genres") == prior_genres
        ):
            preferences["favorite_genres"] = copy.deepcopy(favorite_genres)
        if not preferences.get("favorite_platforms") or (
            stored_analytics and preferences.get("favorite_platforms") == prior_platforms
        ):
            preferences["favorite_platforms"] = copy.deepcopy(favorite_platforms)
        if not preferences.get("favorite_games") or (
            stored_analytics and preferences.get("favorite_games") == prior_favorite_games
        ):
            preferences["favorite_games"] = favorite_games

        stats = data.setdefault("stats", {})
        existing_total_duration = max(0.0, float(stats.get("total_play_time_minutes", 0) or 0))
        stats["total_sessions"] = total_sessions
        stats["games_played_count"] = total_sessions
        if stored_analytics:
            stats["total_play_time_minutes"] = max(
                0.0,
                existing_total_duration + measured_duration_delta,
            )
        else:
            stats["total_play_time_minutes"] = max(existing_total_duration, total_duration)
        stats["avg_session_minutes"] = average_duration
        stats["last_session"] = projected_games[0].get("played_at") if projected_games else stats.get("last_session")
        stats["peak_play_time"] = play_patterns.get("preferred_time", "unknown")
        stats["most_active_day"] = str(play_patterns.get("most_active_day", "unknown")).lower()

        recent = data.setdefault("recent", {})
        recent["last_10_games"] = projected_games[:10]
        recent["last_genre"] = projected_games[0].get("genre") if projected_games else None
        recent["last_platform"] = projected_games[0].get("platform") if projected_games else None

    def _adopt_archived_player_analytics(self, data: Dict[str, Any], profile_id: str) -> bool:
        """Upgrade the prior canonical `legacy.legacy` shape exactly once."""
        scorekeeper = data.get("panels", {}).get("scorekeeper_sam", {})
        if isinstance(scorekeeper.get("player_tendencies"), dict):
            return False

        legacy_container = data.get("legacy")
        archived = legacy_container.get("legacy") if isinstance(legacy_container, dict) else None
        if not isinstance(archived, dict) or not any(
            key in archived
            for key in ("player_name", "favorite_genres", "favorite_platforms", "recent_games", "play_patterns")
        ):
            return False

        analytics = {
            "player_name": archived.get("player_name", profile_id),
            "created_at": archived.get("created_at") or data.get("meta", {}).get("created_at"),
            "total_sessions": archived.get("total_sessions", data.get("stats", {}).get("total_sessions", 0)),
            "favorite_genres": archived.get("favorite_genres", []),
            "favorite_platforms": archived.get("favorite_platforms", []),
            "recent_games": archived.get("recent_games", []),
            "play_patterns": archived.get("play_patterns", {}),
        }
        self._apply_player_analytics(data, analytics)
        data.setdefault("meta", {})["player_analytics_adopted_from"] = "legacy.legacy"
        return True

    def save_player_analytics(self, profile_id: str, analytics: Dict[str, Any]) -> None:
        """Merge Scorekeeper analytics into the canonical profile atomically."""
        with self.mutation_lock(profile_id):
            data = self.load(profile_id)
            self._apply_player_analytics(data, analytics)
            self.save(profile_id, data)
    
    def _create_default(self, profile_id: str) -> Dict[str, Any]:
        """Create a new tendency file with defaults."""
        import copy
        data = copy.deepcopy(DEFAULT_TENDENCY_SCHEMA)
        
        data["profile_id"] = profile_id
        data["core"]["display_name"] = profile_id.title()
        data["core"]["initials"] = profile_id[:3].upper()
        data["meta"]["created_at"] = datetime.now(timezone.utc).isoformat()
        data["meta"]["last_modified"] = datetime.now(timezone.utc).isoformat()
        
        return data
    
    def _migrate_schema(self, data: Dict[str, Any], profile_id: str) -> Dict[str, Any]:
        """Migrate old schema to new version if needed."""
        version = data.get("meta", {}).get("version", 1)
        
        if version < 2:
            # Migrate v1 flat structure to v2 namespaced structure
            logger.info(f"Migrating tendency file for {profile_id} from v{version} to v2")

            new_data = self._create_default(profile_id)

            # A legacy Dewey writer could downgrade only meta.version while
            # leaving valid v2 namespaces in place. Preserve those namespaces
            # before applying any newer top-level legacy values.
            for section in ("core", "preferences", "stats", "recent"):
                existing_section = data.get(section)
                if isinstance(existing_section, dict):
                    new_data[section].update(copy.deepcopy(existing_section))

            existing_panels = data.get("panels")
            if isinstance(existing_panels, dict):
                for panel, panel_data in existing_panels.items():
                    if isinstance(panel_data, dict):
                        new_data["panels"].setdefault(panel, {}).update(copy.deepcopy(panel_data))

            existing_meta = data.get("meta")
            if isinstance(existing_meta, dict):
                new_data["meta"].update(copy.deepcopy(existing_meta))
            new_data["meta"]["version"] = 2
            new_data["meta"]["schema_version"] = "2.0"
            
            # Migrate flat fields to new structure
            if "favorite_game" in data:
                new_data["preferences"]["favorite_games"] = [data["favorite_game"]]
            if "favorite_genre" in data:
                new_data["preferences"]["favorite_genres"] = [data["favorite_genre"]]
            if "total_sessions" in data:
                new_data["stats"]["total_sessions"] = data["total_sessions"]
            if "peak_play_time" in data:
                new_data["stats"]["peak_play_time"] = data["peak_play_time"]
            if "most_used_platform" in data:
                new_data["preferences"]["favorite_platforms"] = [data["most_used_platform"]]
            if "top_3_games" in data:
                new_data["preferences"]["favorite_games"] = data["top_3_games"]
            if "top_10_games" in data:
                new_data["preferences"]["favorite_games"] = data["top_10_games"][:10]
            if "preferred_difficulty" in data:
                new_data["preferences"]["difficulty_preference"] = data["preferred_difficulty"].lower()
            if "average_session_duration" in data:
                # Parse "45 minutes" -> 45
                try:
                    mins = int(data["average_session_duration"].split()[0])
                    new_data["stats"]["avg_session_minutes"] = mins
                except:
                    pass

            if any(
                key in data
                for key in (
                    "player_name",
                    "favorite_genres",
                    "favorite_platforms",
                    "recent_games",
                    "play_patterns",
                )
            ):
                self._apply_player_analytics(new_data, data)
            
            # Preserve panel-specific data if it exists
            for panel in ["vicky_voice", "controller_chuck", "gunner", "dewey", "scorekeeper_sam"]:
                if panel in data:
                    new_data["panels"][panel].update(data[panel])
            
            # Preserve any custom fields under 'legacy'
            legacy_data = copy.deepcopy(data.get("legacy")) if isinstance(data.get("legacy"), dict) else {}
            legacy_keys = set(data.keys()) - set(DEFAULT_TENDENCY_SCHEMA.keys()) - {"legacy", "favorite_game", "favorite_genre", "total_sessions", "peak_play_time", "most_used_platform", "top_3_games", "top_10_games", "preferred_difficulty", "average_session_duration"}
            legacy_data.update({k: copy.deepcopy(data[k]) for k in legacy_keys if k in data})
            if legacy_data:
                new_data["legacy"] = legacy_data
            
            return new_data
        
        return data
    
    def _generate_ai_summary(self, data: Dict[str, Any]) -> str:
        """
        Generate a concise summary for AI prompts.
        
        This is what panels can inject into their LLM context to understand
        the user without sending the entire tendency file.
        """
        parts = []
        
        name = data.get("core", {}).get("display_name", "Guest")
        parts.append(f"{name}")
        
        # Age/type
        age = data.get("core", {}).get("age_group", "adult")
        if age == "kid":
            parts.append("(kid-friendly mode)")
        
        # Favorites
        genres = data.get("preferences", {}).get("favorite_genres", [])
        if genres:
            parts.append(f"loves {', '.join(genres[:3])}")
        
        platforms = data.get("preferences", {}).get("favorite_platforms", [])
        if platforms:
            parts.append(f"plays {', '.join(platforms[:2])}")
        
        games = data.get("preferences", {}).get("favorite_games", [])
        if games:
            parts.append(f"favorites: {', '.join(games[:3])}")
        
        # Experience level
        sessions = data.get("stats", {}).get("total_sessions", 0)
        if sessions > 100:
            parts.append("veteran player")
        elif sessions > 20:
            parts.append("regular player")
        elif sessions > 0:
            parts.append("newer player")
        
        # Difficulty
        diff = data.get("preferences", {}).get("difficulty_preference", "medium")
        if diff in ("hard", "expert"):
            parts.append("prefers challenge")
        elif diff == "easy":
            parts.append("prefers casual")
        
        return "; ".join(parts)
    
    # =========================================================================
    # Convenience methods for common operations
    # =========================================================================
    
    def get_ai_context(self, profile_id: str) -> str:
        """Get the AI summary for injection into prompts."""
        data = self.load(profile_id)
        return data.get("ai_summary", f"User: {profile_id}")
    
    def get_panel_data(self, profile_id: str, panel: str) -> Dict[str, Any]:
        """Get a specific panel's namespace data."""
        data = self.load(profile_id)
        return data.get("panels", {}).get(panel, {})

    def get_existing_panel_data(self, profile_id: str, panel: str) -> Dict[str, Any]:
        """Read a panel namespace without creating or updating profile state."""
        profile_id = self._validated_profile_id(profile_id)
        with self.mutation_lock(profile_id):
            path = self._canonical_tendency_path(profile_id)
            if not path.is_file():
                return {}
            resolved_parent = path.parent.resolve()
            if resolved_parent.parent != self.profiles_root.resolve():
                raise ValueError(f"Canonical tendency profile '{profile_id}' escapes the profiles root")
            path = resolved_parent / path.name

            try:
                with open(path, "r", encoding="utf-8") as tendency_file:
                    data = json.load(tendency_file)
            except (OSError, json.JSONDecodeError) as exc:
                raise ValueError(
                    f"Canonical tendency profile '{profile_id}' could not be read"
                ) from exc
            if not isinstance(data, dict):
                raise ValueError("Canonical tendency content must be a JSON object")

            self._assert_profile_identity(profile_id, data)
            data = self._migrate_schema(data, profile_id)
            self._assert_profile_identity(profile_id, data)
            panels = data.get("panels", {})
            if not isinstance(panels, dict):
                raise ValueError("Canonical tendency panels namespace is invalid")
            panel_data = panels.get(panel, {})
            if not isinstance(panel_data, dict):
                raise ValueError(f"Canonical tendency panel '{panel}' is invalid")
            return panel_data
    
    def update_panel_data(self, profile_id: str, panel: str, updates: Dict[str, Any]) -> None:
        """Update a specific panel's namespace data."""
        with self.mutation_lock(profile_id):
            data = self.load(profile_id)

            if "panels" not in data:
                data["panels"] = {}
            if panel not in data["panels"]:
                data["panels"][panel] = {}

            data["panels"][panel].update(updates)
            self.save(profile_id, data)
    
    def track_game_launch(
        self,
        profile_id: str,
        game_id: str,
        title: str,
        platform: str,
        genre: Optional[str] = None
    ) -> None:
        """Track a launch as one canonical read-modify-write transaction."""
        with self.mutation_lock(profile_id):
            self._track_game_launch_locked(profile_id, game_id, title, platform, genre)

    def _track_game_launch_locked(
        self,
        profile_id: str,
        game_id: str,
        title: str,
        platform: str,
        genre: Optional[str] = None
    ) -> None:
        """
        Track a game launch and update statistics.
        
        Called by LaunchBox/LoRa when a game is launched.
        """
        data = self.load(profile_id)
        now = datetime.now(timezone.utc)
        
        # Update stats
        data["stats"]["total_sessions"] = data["stats"].get("total_sessions", 0) + 1
        data["stats"]["games_played_count"] = data["stats"].get("games_played_count", 0) + 1
        data["stats"]["last_session"] = now.isoformat()
        
        if not data["stats"].get("first_session"):
            data["stats"]["first_session"] = now.isoformat()
        
        # Update play time patterns
        hour = now.hour
        if 6 <= hour < 12:
            data["stats"]["peak_play_time"] = "morning"
        elif 12 <= hour < 17:
            data["stats"]["peak_play_time"] = "afternoon"
        elif 17 <= hour < 21:
            data["stats"]["peak_play_time"] = "evening"
        else:
            data["stats"]["peak_play_time"] = "night"
        
        data["stats"]["most_active_day"] = now.strftime("%A").lower()
        
        # Update recent games
        recent = data.get("recent", {}).get("last_10_games", [])
        recent.insert(0, {
            "game_id": game_id,
            "title": title,
            "platform": platform,
            "genre": genre,
            "played_at": now.isoformat(),
            "duration_mins": 0  # Updated on completion
        })
        data["recent"]["last_10_games"] = recent[:10]
        data["recent"]["last_genre"] = genre
        data["recent"]["last_platform"] = platform
        
        # Update favorite platforms/genres based on frequency
        all_platforms = [g["platform"] for g in recent if g.get("platform")]
        if all_platforms:
            platform_counts = Counter(all_platforms)
            data["preferences"]["favorite_platforms"] = [p for p, _ in platform_counts.most_common(5)]
        
        if genre:
            all_genres = [g["genre"] for g in recent if g.get("genre")]
            if all_genres:
                genre_counts = Counter(all_genres)
                data["preferences"]["favorite_genres"] = [g for g, _ in genre_counts.most_common(5)]
        
        self.save(profile_id, data)
        logger.info(f"Tracked game launch for {profile_id}: {title}")
    
    def track_session_end(
        self,
        profile_id: str,
        game_id: str,
        duration_minutes: int,
        score: Optional[int] = None
    ) -> None:
        """Track a session end as one canonical read-modify-write transaction."""
        with self.mutation_lock(profile_id):
            self._track_session_end_locked(profile_id, game_id, duration_minutes, score)

    def _track_session_end_locked(
        self,
        profile_id: str,
        game_id: str,
        duration_minutes: int,
        score: Optional[int] = None
    ) -> None:
        """
        Track session completion and update duration.
        
        Called when a game session ends.
        """
        data = self.load(profile_id)
        
        # Update total play time
        data["stats"]["total_play_time_minutes"] = data["stats"].get("total_play_time_minutes", 0) + duration_minutes
        
        # Update average session
        sessions = max(1, data["stats"].get("total_sessions", 1))
        total_time = data["stats"].get("total_play_time_minutes", duration_minutes)
        data["stats"]["avg_session_minutes"] = int(total_time / sessions)
        
        # Update longest session
        if duration_minutes > data["stats"].get("longest_session_minutes", 0):
            data["stats"]["longest_session_minutes"] = duration_minutes
        
        # Update duration in recent games
        for game in data.get("recent", {}).get("last_10_games", []):
            if game.get("game_id") == game_id and game.get("duration_mins", 0) == 0:
                game["duration_mins"] = duration_minutes
                break
        
        self.save(profile_id, data)
        logger.info(f"Tracked session end for {profile_id}: {game_id} ({duration_minutes}m)")
    
    def list_profiles(self) -> List[str]:
        """List all profile IDs."""
        profiles = []
        for item in self.profiles_root.iterdir():
            if item.is_dir() and (item / "tendencies.json").exists():
                profiles.append(item.name)
        return sorted(profiles)


# Global service instance
_service: Optional[TendencyService] = None


def get_tendency_service() -> TendencyService:
    """Get the global tendency service instance."""
    global _service
    if _service is None:
        _service = TendencyService()
    return _service
