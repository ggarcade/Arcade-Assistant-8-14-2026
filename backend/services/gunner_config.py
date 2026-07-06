"""Gunner configuration service for calibration profile management."""

import json
import logging
import os
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from backend.constants.drive_root import get_drive_root
logger = logging.getLogger(__name__)

DEFAULT_PROFILE = {
    "points": [
        {"x": 0.1, "y": 0.1},
        {"x": 0.5, "y": 0.1},
        {"x": 0.9, "y": 0.1},
        {"x": 0.1, "y": 0.5},
        {"x": 0.5, "y": 0.5},
        {"x": 0.9, "y": 0.5},
        {"x": 0.1, "y": 0.9},
        {"x": 0.5, "y": 0.9},
        {"x": 0.9, "y": 0.9},
    ],
    "sensitivity": 85,
    "deadzone": 2,
    "offset_x": 0,
    "offset_y": 0,
}


def _fallback_storage_path() -> Path:
    return Path(tempfile.gettempdir()) / "arcade-assistant" / "state" / "gun_profiles"


def _ensure_storage_path(candidate: Path) -> Path:
    try:
        candidate.mkdir(parents=True, exist_ok=True)
        return candidate
    except Exception as exc:
        fallback = _fallback_storage_path()
        fallback.mkdir(parents=True, exist_ok=True)
        logger.warning(
            "Failed to initialize gunner storage at %s: %s. Falling back to %s",
            candidate,
            exc,
            fallback,
        )
        return fallback


class GunnerConfigService:
    """Calibration profile management backed by local JSON files."""

    def __init__(self, local_storage_path: Optional[Path] = None, legacy_storage_path: Optional[Path] = None):
        if local_storage_path is None:
            drive_root = get_drive_root(context="gunner_config")
            local_storage_path = drive_root / '.aa' / 'state' / 'gunner' / 'calibration_profiles'
            legacy_storage_path = legacy_storage_path or drive_root / '.aa' / 'state' / 'gun_profiles'

        self.local_storage_path = _ensure_storage_path(Path(local_storage_path))
        self.legacy_storage_path = Path(legacy_storage_path) if legacy_storage_path else self.local_storage_path
        logger.info("Local gunner storage: %s", self.local_storage_path)

    def save_profile(
        self,
        user_id: str,
        game: str,
        points: List[Dict],
        sensitivity: int = 85,
        deadzone: int = 2,
        offset_x: int = 0,
        offset_y: int = 0
    ) -> bool:
        if len(points) != 9:
            logger.error("Invalid points count: %s (expected 9)", len(points))
            return False

        for point in points:
            if not (0.0 <= point.get('x', -1) <= 1.0 and 0.0 <= point.get('y', -1) <= 1.0):
                logger.error("Invalid point coordinates: %s", point)
                return False

        profile = {
            "schema_version": 1,
            "user_id": user_id,
            "game": game,
            "points": points,
            "sensitivity": sensitivity,
            "deadzone": deadzone,
            "offset_x": offset_x,
            "offset_y": offset_y,
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
            "source": "gunner_guided_calibration",
        }
        return self._save_local(user_id, game, profile)

    def load_profile(self, user_id: str, game: str) -> List[Dict]:
        local_profile = self._load_local(user_id, game)
        if local_profile:
            logger.info("Profile loaded from local storage: %s/%s", user_id, game)
            return local_profile.get('points', DEFAULT_PROFILE['points'])

        logger.info("Using default profile for %s/%s", user_id, game)
        return DEFAULT_PROFILE['points']

    def list_profiles(self, user_id: str) -> List[Dict]:
        return self._list_local(user_id)

    def delete_profile(self, user_id: str, game: str) -> bool:
        return self._delete_local(user_id, game)

    def _get_profile_path(self, user_id: str, game: str) -> Path:
        safe_user = user_id.replace('/', '_').replace('\\', '_')
        safe_game = game.replace('/', '_').replace('\\', '_')
        return self.local_storage_path / f"{safe_user}_{safe_game}.json"

    def _save_local(self, user_id: str, game: str, profile: Dict) -> bool:
        try:
            profile_path = self._get_profile_path(user_id, game)
            existing = self._load_local(user_id, game) or {}
            merged = {**existing, **profile}
            self._atomic_write_json(profile_path, merged)
            self._append_event("calibration_profile_saved", {
                "user_id": user_id,
                "game": game,
                "target_file": str(profile_path),
                "points_count": len(profile.get("points") or []),
            })
            logger.info("Profile saved locally: %s", profile_path)
            return True
        except Exception as e:
            logger.error("Local save failed: %s", e, exc_info=True)
            self._append_event("calibration_profile_save_failed", {
                "user_id": user_id,
                "game": game,
                "error": str(e),
            })
            return False

    def _load_local(self, user_id: str, game: str) -> Optional[Dict]:
        try:
            for profile_path in self._candidate_profile_paths(user_id, game):
                if profile_path.exists():
                    return json.loads(profile_path.read_text(encoding='utf-8'))
        except Exception as e:
            logger.error("Local load failed: %s", e, exc_info=True)
        return None

    def _list_local(self, user_id: str) -> List[Dict]:
        profiles = []
        seen_games = set()
        try:
            safe_user = user_id.replace('/', '_').replace('\\', '_')
            pattern = f"{safe_user}_*.json"

            for profile_file in self._iter_profile_files(pattern):
                try:
                    profile = json.loads(profile_file.read_text(encoding='utf-8'))
                    game = profile.get('game', 'unknown')
                    if game in seen_games:
                        continue
                    seen_games.add(game)
                    profiles.append({
                        'user_id': profile.get('user_id', user_id),
                        'game': game,
                        'created_at': profile.get('created_at', ''),
                        'updated_at': profile.get('updated_at') or profile.get('created_at', ''),
                        'source': 'canonical' if profile_file.parent == self.local_storage_path else 'legacy',
                    })
                except Exception as e:
                    logger.error("Failed to read %s: %s", profile_file, e)
        except Exception as e:
            logger.error("Local list failed: %s", e, exc_info=True)

        return profiles

    def _delete_local(self, user_id: str, game: str) -> bool:
        try:
            profile_path = self._get_profile_path(user_id, game)
            if profile_path.exists():
                profile_path.unlink()
                logger.info("Profile deleted locally: %s", profile_path)
                self._append_event("calibration_profile_deleted", {
                    "user_id": user_id,
                    "game": game,
                    "target_file": str(profile_path),
                })
                return True
        except Exception as e:
            logger.error("Local delete failed: %s", e, exc_info=True)
        return False

    def _candidate_profile_paths(self, user_id: str, game: str) -> List[Path]:
        canonical = self._get_profile_path(user_id, game)
        safe_user = user_id.replace('/', '_').replace('\\', '_')
        safe_game = game.replace('/', '_').replace('\\', '_')
        legacy = self.legacy_storage_path / f"{safe_user}_{safe_game}.json"
        return [canonical] if legacy == canonical else [canonical, legacy]

    def _iter_profile_files(self, pattern: str):
        if self.local_storage_path.exists():
            yield from self.local_storage_path.glob(pattern)
        if self.legacy_storage_path != self.local_storage_path and self.legacy_storage_path.exists():
            yield from self.legacy_storage_path.glob(pattern)

    def _atomic_write_json(self, path: Path, payload: Dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        try:
            tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            os.replace(tmp_path, path)
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    def _append_event(self, event: str, payload: Dict) -> None:
        try:
            state_root = self.local_storage_path.parent
            event_path = state_root / "events.jsonl"
            event_path.parent.mkdir(parents=True, exist_ok=True)
            entry = {
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "event": event,
                **payload,
            }
            with open(event_path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry) + "\n")
        except Exception:
            logger.debug("Failed to append Gunner event", exc_info=True)


gunner_config = GunnerConfigService()
