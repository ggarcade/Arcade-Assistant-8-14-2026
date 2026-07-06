"""Local Glicko-2 bridge for ScoreKeeper high-score events."""

from __future__ import annotations

import asyncio
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from threading import Thread
from typing import Any, Dict, Iterable, List, Optional, Tuple

import structlog

from backend.constants.drive_root import get_drive_root
from backend.services.scorekeeper.service import Glicko2Calculator, MatchResult

logger = structlog.get_logger(__name__)

DEFAULT_RATING = 1500.0
DEFAULT_DEVIATION = 350.0
DEFAULT_VOLATILITY = 0.06
DEFAULT_RATING_TUPLE = (DEFAULT_RATING, DEFAULT_DEVIATION, DEFAULT_VOLATILITY)


def rating_state_path(drive_root: Optional[str | Path] = None) -> Path:
    """Return the local ScoreKeeper ratings file path."""
    root = Path(drive_root) if drive_root is not None else get_drive_root(context="scorekeeper rating_bridge")
    return root / ".aa" / "state" / "scorekeeper" / "ratings.json"


def normalize_player_id(value: Any) -> str:
    """Normalize a score entry player identifier for local rating keys."""
    text = str(value or "").strip()
    return text or "Unknown"


def entry_player(entry: Any) -> str:
    """Extract a player id from common MAME/ScoreKeeper entry shapes."""
    if not isinstance(entry, dict):
        return "Unknown"
    for key in ("player_id", "player_userId", "player_user_id", "player", "name", "initials"):
        value = entry.get(key)
        if value is not None and str(value).strip():
            return normalize_player_id(value)
    return "Unknown"


def entry_score(entry: Any) -> Optional[int]:
    """Extract an integer score from a score entry, returning None when invalid."""
    if not isinstance(entry, dict):
        return None
    value = entry.get("score")
    try:
        return int(value)
    except Exception:
        return None


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def default_rating_record(player_id: str, *, exists: bool = True) -> Dict[str, Any]:
    return {
        "player_id": normalize_player_id(player_id),
        "rating": DEFAULT_RATING,
        "deviation": DEFAULT_DEVIATION,
        "volatility": DEFAULT_VOLATILITY,
        "games": 0,
        "updated_at": None,
        "exists": exists,
    }


def _record_to_tuple(record: Dict[str, Any]) -> Tuple[float, float, float]:
    try:
        rating = float(record.get("rating", DEFAULT_RATING))
    except Exception:
        rating = DEFAULT_RATING
    try:
        deviation = float(record.get("deviation", DEFAULT_DEVIATION))
    except Exception:
        deviation = DEFAULT_DEVIATION
    try:
        volatility = float(record.get("volatility", DEFAULT_VOLATILITY))
    except Exception:
        volatility = DEFAULT_VOLATILITY
    return rating, deviation, volatility


def _normalize_record(player_id: str, raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        record = default_rating_record(raw.get("player_id") or player_id)
        record.update({
            "rating": raw.get("rating", record["rating"]),
            "deviation": raw.get("deviation", record["deviation"]),
            "volatility": raw.get("volatility", record["volatility"]),
            "games": raw.get("games", record["games"]),
            "updated_at": raw.get("updated_at", record["updated_at"]),
            "exists": True,
        })
        return record
    if isinstance(raw, (list, tuple)) and len(raw) >= 3:
        record = default_rating_record(player_id)
        record["rating"] = raw[0]
        record["deviation"] = raw[1]
        record["volatility"] = raw[2]
        return record
    return default_rating_record(player_id)


def load_rating_records(drive_root: Optional[str | Path] = None) -> Dict[str, Dict[str, Any]]:
    """Load local rating records keyed by player id."""
    path = rating_state_path(drive_root)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("rating_bridge_load_failed", path=str(path), error=str(exc))
        return {}
    if isinstance(data, dict) and isinstance(data.get("ratings"), dict):
        data = data["ratings"]
    if not isinstance(data, dict):
        return {}
    return {
        normalize_player_id(player_id): _normalize_record(str(player_id), raw)
        for player_id, raw in data.items()
    }


def load_ratings(drive_root: Optional[str | Path] = None) -> Dict[str, Tuple[float, float, float]]:
    """Load ratings as tuples accepted by Glicko2Calculator."""
    return {
        player_id: _record_to_tuple(record)
        for player_id, record in load_rating_records(drive_root).items()
    }


def save_rating_records(records: Dict[str, Dict[str, Any]], drive_root: Optional[str | Path] = None) -> Path:
    """Persist rating records atomically."""
    path = rating_state_path(drive_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = {
        normalize_player_id(player_id): _normalize_record(player_id, record)
        for player_id, record in records.items()
    }
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(normalized, indent=2, sort_keys=True), encoding="utf-8")
    tmp_path.replace(path)
    return path


def save_ratings(
    ratings: Dict[str, Tuple[float, float, float]],
    drive_root: Optional[str | Path] = None,
    *,
    existing_records: Optional[Dict[str, Dict[str, Any]]] = None,
    game_counts: Optional[Counter[str]] = None,
) -> Path:
    """Persist rating tuples while preserving local metadata."""
    now = _utc_now()
    records = existing_records.copy() if existing_records else {}
    counts = game_counts or Counter()
    for player_id, rating_tuple in ratings.items():
        normalized_id = normalize_player_id(player_id)
        previous = records.get(normalized_id, default_rating_record(normalized_id))
        record = default_rating_record(normalized_id)
        record.update(previous)
        record["rating"], record["deviation"], record["volatility"] = rating_tuple
        if counts.get(normalized_id):
            try:
                record["games"] = int(record.get("games") or 0) + int(counts[normalized_id])
            except Exception:
                record["games"] = int(counts[normalized_id])
            record["updated_at"] = now
        records[normalized_id] = record
    return save_rating_records(records, drive_root)


def score_to_virtual_matches(
    player_id: str,
    new_score: Any,
    historical_entries: Iterable[Any],
) -> List[MatchResult]:
    """Convert a high score into virtual matches against existing entries."""
    player = normalize_player_id(player_id)
    try:
        score = int(new_score)
    except Exception:
        return []

    matches: List[MatchResult] = []
    for entry in historical_entries or []:
        opponent_score = entry_score(entry)
        if opponent_score is None:
            continue
        opponent = entry_player(entry)
        if opponent == player:
            continue
        if score > opponent_score:
            score_a = 1.0
        elif score < opponent_score:
            score_a = 0.0
        else:
            score_a = 0.5
        matches.append(MatchResult(player_a=player, player_b=opponent, score_a=score_a))
    return matches


def _run_async_update(
    calculator: Glicko2Calculator,
    matches: List[MatchResult],
    ratings: Dict[str, Tuple[float, float, float]],
) -> Dict[str, Tuple[float, float, float]]:
    coro = calculator.update_ratings(matches, ratings)
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    result: Dict[str, Tuple[float, float, float]] = {}
    error: List[BaseException] = []

    def _runner() -> None:
        try:
            result.update(asyncio.run(coro))
        except BaseException as exc:
            error.append(exc)

    thread = Thread(target=_runner, daemon=True)
    thread.start()
    thread.join()
    if error:
        raise error[0]
    return result


def process_score_event(
    *,
    rom: str,
    player_id: str,
    score: Any,
    historical_scores: Iterable[Any],
    drive_root: Optional[str | Path] = None,
) -> Dict[str, Any]:
    """Apply a MAME score event to local Glicko-2 ratings."""
    try:
        player = normalize_player_id(player_id)
        matches = score_to_virtual_matches(player, score, historical_scores)
        if not matches:
            return {
                "updated": False,
                "reason": "no_virtual_matches",
                "rom": rom,
                "player_id": player,
                "matches": 0,
            }

        records = load_rating_records(drive_root)
        ratings = {
            player_id: _record_to_tuple(record)
            for player_id, record in records.items()
        }
        game_counts: Counter[str] = Counter()
        for match in matches:
            ratings.setdefault(match.player_a, DEFAULT_RATING_TUPLE)
            ratings.setdefault(match.player_b, DEFAULT_RATING_TUPLE)
            game_counts[match.player_a] += 1
            game_counts[match.player_b] += 1

        updated = _run_async_update(Glicko2Calculator(), matches, ratings)
        save_ratings(
            updated,
            drive_root,
            existing_records=records,
            game_counts=game_counts,
        )
        logger.info(
            "rating_bridge_updated",
            rom=rom,
            player_id=player,
            matches=len(matches),
            players=len(game_counts),
        )
        return {
            "updated": True,
            "rom": rom,
            "player_id": player,
            "matches": len(matches),
            "players": sorted(game_counts),
        }
    except Exception as exc:
        logger.warning(
            "rating_bridge_update_failed",
            rom=rom,
            player_id=player_id,
            error=str(exc),
        )
        return {
            "updated": False,
            "reason": "error",
            "rom": rom,
            "player_id": normalize_player_id(player_id),
            "matches": 0,
            "error": str(exc),
        }
