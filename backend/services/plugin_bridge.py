"""LaunchBox plugin bridge library snapshot client."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import httpx
import structlog

from backend.constants.drive_root import get_aa_root
from backend.models.game import Game

logger = structlog.get_logger("aa.plugin_bridge")

PLUGIN_LIBRARY_CACHE_VERSION = 1
PLUGIN_LIBRARY_TIMEOUT_SECONDS = 10.0


class PluginBridgeUnavailable(RuntimeError):
    """Raised when the LaunchBox plugin bridge is offline or not ready."""


class PluginLibrarySnapshotError(RuntimeError):
    """Raised when the plugin library payload is present but unusable."""


@dataclass(frozen=True)
class PluginLibrarySnapshot:
    """Normalized library snapshot loaded from plugin bridge or cache."""

    source: str
    games: List[Game]
    total: int
    platform_count: int
    timestamp: str
    cache_path: Path


def get_plugin_library_cache_path() -> Path:
    """Return the durable plugin library cache path."""

    return get_aa_root() / "cache" / "plugin_library.json"


def get_plugin_base_urls() -> List[str]:
    """Return plugin bridge URLs, including the bridge fallback port."""

    override = os.getenv("AA_PLUGIN_BRIDGE_URL", "").strip()
    if override:
        return [override.rstrip("/")]

    host = os.getenv("LB_PLUGIN_HOST", "127.0.0.1").strip() or "127.0.0.1"
    primary_port = int(os.getenv("LB_PLUGIN_PORT", "9999"))
    fallback_port = int(os.getenv("LB_PLUGIN_FALLBACK_PORT", "10099"))
    urls = [f"http://{host}:{primary_port}"]
    if fallback_port != primary_port:
        urls.append(f"http://{host}:{fallback_port}")
    return urls


async def fetch_plugin_library_snapshot() -> PluginLibrarySnapshot:
    """Fetch and cache the full LaunchBox library from the plugin bridge."""

    errors: List[str] = []
    for base_url in get_plugin_base_urls():
        try:
            snapshot = await _fetch_from_base_url(base_url)
            _write_cache(snapshot.raw_payload)
            logger.info("plugin_library_fetch_succeeded", source="plugin_bridge", total=snapshot.total, base_url=base_url)
            return snapshot.normalized
        except PluginBridgeUnavailable as exc:
            errors.append(f"{base_url}: {exc}")
            logger.info("plugin_library_bridge_unavailable", base_url=base_url, error=str(exc))
        except (httpx.HTTPError, ValueError, OSError, PluginLibrarySnapshotError) as exc:
            errors.append(f"{base_url}: {type(exc).__name__}: {exc}")
            logger.warning("plugin_library_fetch_failed", base_url=base_url, error_type=type(exc).__name__, error=str(exc))

    raise PluginBridgeUnavailable("; ".join(errors) or "Plugin bridge unavailable")


def load_cached_plugin_library_snapshot() -> PluginLibrarySnapshot:
    """Load the most recent plugin library snapshot from disk."""

    cache_path = get_plugin_library_cache_path()
    if not cache_path.exists():
        raise PluginBridgeUnavailable(f"Plugin library cache missing: {cache_path}")

    try:
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PluginLibrarySnapshotError(f"Plugin library cache is invalid JSON: {exc}") from exc
    except OSError as exc:
        raise PluginLibrarySnapshotError(f"Plugin library cache could not be read: {exc}") from exc

    snapshot = _normalize_payload(payload, "plugin_cache")
    logger.info("plugin_library_cache_loaded", total=snapshot.total, cache_path=str(cache_path))
    return snapshot


def serialize_game_for_snapshot(game: Game) -> Dict[str, Any]:
    """Serialize a Game while preserving fields hidden from normal API output."""

    return {
        "id": game.id,
        "title": game.title,
        "platform": game.platform,
        "genre": game.genre,
        "developer": game.developer,
        "publisher": game.publisher,
        "year": game.year,
        "region": game.region,
        "notes": game.notes,
        "search_text": game.search_text,
        "rom_path": game.rom_path,
        "emulator_id": game.emulator_id,
        "application_path": game.application_path,
        "box_front_path": game.box_front_path,
        "screenshot_path": game.screenshot_path,
        "clear_logo_path": game.clear_logo_path,
        "video_snap_path": game.video_snap_path,
        "marquee_image_path": game.marquee_image_path,
        "categories": game.categories,
    }


@dataclass(frozen=True)
class _FetchedPayload:
    raw_payload: Dict[str, Any]
    normalized: PluginLibrarySnapshot
    total: int


async def _fetch_from_base_url(base_url: str) -> _FetchedPayload:
    timeout = httpx.Timeout(PLUGIN_LIBRARY_TIMEOUT_SECONDS)
    async with httpx.AsyncClient(timeout=timeout) as client:
        ready = await client.get(f"{base_url}/ready")
        if ready.status_code >= 500:
            raise PluginBridgeUnavailable(f"/ready returned HTTP {ready.status_code}")
        ready.raise_for_status()
        ready_payload = ready.json()
        if ready_payload.get("ready") is not True:
            raise PluginBridgeUnavailable("plugin bridge reports not ready")

        response = await client.get(f"{base_url}/games/all")
        if response.status_code == 503:
            raise PluginBridgeUnavailable("/games/all returned HTTP 503")
        response.raise_for_status()
        payload = response.json()

    normalized = _normalize_payload(payload, "plugin_bridge")
    return _FetchedPayload(raw_payload=payload, normalized=normalized, total=normalized.total)


def _write_cache(payload: Dict[str, Any]) -> None:
    cache_path = get_plugin_library_cache_path()
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_payload = {
        "cacheVersion": PLUGIN_LIBRARY_CACHE_VERSION,
        "cachedAt": datetime.utcnow().isoformat() + "Z",
        **payload,
    }
    temp_path = cache_path.with_suffix(".json.tmp")
    temp_path.write_text(json.dumps(cache_payload, separators=(",", ":")), encoding="utf-8")
    temp_path.replace(cache_path)


def _normalize_payload(payload: Dict[str, Any], source: str) -> PluginLibrarySnapshot:
    raw_games = payload.get("games")
    if not isinstance(raw_games, list):
        raise PluginLibrarySnapshotError("Plugin library payload did not contain a games array")

    games = list(_iter_normalized_games(raw_games))
    if not games:
        raise PluginLibrarySnapshotError("Plugin library payload contained no usable games")

    platforms = {game.platform for game in games if game.platform}
    timestamp = str(payload.get("timestamp") or payload.get("cachedAt") or datetime.utcnow().isoformat() + "Z")
    return PluginLibrarySnapshot(
        source=source,
        games=games,
        total=len(games),
        platform_count=len(platforms),
        timestamp=timestamp,
        cache_path=get_plugin_library_cache_path(),
    )


def _iter_normalized_games(raw_games: Iterable[Dict[str, Any]]) -> Iterable[Game]:
    skipped = 0
    for raw in raw_games:
        if not isinstance(raw, dict):
            skipped += 1
            continue
        game = _normalize_game(raw)
        if game is None:
            skipped += 1
            continue
        yield game
    if skipped:
        logger.warning("plugin_library_skipped_malformed_games", skipped=skipped)


def _normalize_game(raw: Dict[str, Any]) -> Optional[Game]:
    game_id = _read_string(raw, "id", "Id")
    title = _read_string(raw, "title", "Title")
    platform = _read_string(raw, "platform", "Platform") or "Unknown"
    if not game_id or not title:
        return None

    return Game(
        id=game_id,
        title=title,
        platform=platform,
        genre=_read_string(raw, "genre", "Genre"),
        developer=_read_string(raw, "developer", "Developer"),
        publisher=_read_string(raw, "publisher", "Publisher"),
        year=_read_year(raw),
        notes=_read_string(raw, "notes", "Notes"),
        search_text=None,
        rom_path=_read_string(raw, "application_path", "ApplicationPath"),
        emulator_id=_read_string(raw, "emulator_id", "EmulatorId"),
        application_path=_read_string(raw, "application_path", "ApplicationPath"),
        box_front_path=_read_string(raw, "box_front_path", "FrontImagePath"),
        screenshot_path=_read_string(raw, "screenshot_path", "ScreenshotImagePath"),
        clear_logo_path=_read_string(raw, "clear_logo_path", "ClearLogoImagePath"),
        video_snap_path=_read_string(raw, "video_snap_path", "VideoPath", "VideoUrl"),
        marquee_image_path=_read_string(raw, "marquee_image_path", "MarqueeImagePath"),
        categories=None,
    )


def _read_string(raw: Dict[str, Any], *keys: str) -> Optional[str]:
    for key in keys:
        value = raw.get(key)
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return None


def _read_year(raw: Dict[str, Any]) -> Optional[int]:
    value = raw.get("year") or raw.get("ReleaseYear")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())

    release_date = _read_string(raw, "release_date", "ReleaseDate")
    if release_date and len(release_date) >= 4 and release_date[:4].isdigit():
        return int(release_date[:4])
    return None
