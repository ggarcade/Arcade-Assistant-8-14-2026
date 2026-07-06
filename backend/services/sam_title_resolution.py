"""Title normalization and alias resolution for ScoreKeeper Sam."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

logger = logging.getLogger(__name__)


def normalize_game_name(value: Optional[str]) -> str:
    """Return the compact scorekeeper key used by existing high-score lookups."""
    if not value:
        return ""
    return re.sub(r"[^a-z0-9]+", "", str(value).lower())


def normalize_alias_key(value: str) -> str:
    """Mirror the LORA-8 alias-file key contract used by the gateway resolver."""
    return (
        str(value or "")
        .lower()
        .replace("'", "")
        .replace("'", "")
    )


def _gateway_alias_key(value: str) -> str:
    cleaned = normalize_alias_key(value)
    cleaned = re.sub(r"[^a-z0-9]+", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def title_aliases_path() -> Path:
    return Path(__file__).resolve().parents[2] / "configs" / "title_aliases.json"


def load_title_aliases(path: Optional[Path] = None) -> Dict[str, str]:
    alias_path = path or title_aliases_path()
    if not alias_path.exists():
        return {}
    try:
        data = json.loads(alias_path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("panel=sam title_aliases_load_failed path=%s error=%s", alias_path, exc)
        return {}
    aliases = data.get("aliases") if isinstance(data, dict) else None
    if not isinstance(aliases, dict):
        logger.warning("panel=sam title_aliases_invalid_shape path=%s", alias_path)
        return {}
    return {
        str(alias): str(canonical)
        for alias, canonical in aliases.items()
        if str(alias).strip() and str(canonical).strip()
    }


def apply_title_alias(title: str, *, aliases: Optional[Dict[str, str]] = None) -> str:
    text = str(title or "").strip()
    if not text:
        return text

    normalized_text = _gateway_alias_key(text)
    for alias, canonical in sorted(
        (aliases or load_title_aliases()).items(),
        key=lambda item: len(_gateway_alias_key(item[0])),
        reverse=True,
    ):
        if normalized_text == _gateway_alias_key(alias):
            return canonical
    return text


def _game_title(game: Dict[str, Any]) -> str:
    return str(game.get("game_title") or game.get("game") or game.get("title") or "")


def resolve_title_for_high_scores(
    raw_title: str,
    games: Iterable[Dict[str, Any]],
    *,
    aliases: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    requested_title = str(raw_title or "").strip()
    resolved_title = apply_title_alias(requested_title, aliases=aliases)
    requested_key = normalize_game_name(requested_title)
    resolved_key = normalize_game_name(resolved_title)

    for game in games:
        if not isinstance(game, dict):
            continue
        game_title = _game_title(game)
        game_key = normalize_game_name(game_title)
        if game_key and game_key in {requested_key, resolved_key}:
            return {
                "requestedTitle": requested_title,
                "resolvedTitle": resolved_title,
                "indexKey": game_key,
                "matchType": "alias" if resolved_key != requested_key else "normalized_title",
                "indexGame": game,
            }

    return {
        "requestedTitle": requested_title,
        "resolvedTitle": resolved_title,
        "indexKey": resolved_key or requested_key,
        "matchType": "alias" if resolved_key != requested_key else "none",
        "indexGame": None,
    }
