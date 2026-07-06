import json
import os
from datetime import datetime, timezone

import pytest

from backend.routers import launchbox_cache as cache_router
from backend.services.launchbox_json_cache import LaunchBoxJSONCache


def _reset_json_cache(cache: LaunchBoxJSONCache) -> None:
    cache._games = []
    cache._games_by_id = {}
    cache._platforms = []
    cache._genres = []
    cache._metadata = {}
    cache._loaded = False


def _write_json_cache(cache_path, *, generated_at: str) -> None:
    cache_path.write_text(
        json.dumps({
            "metadata": {
                "version": "test",
                "generated_at": generated_at,
            },
            "platforms": ["Arcade"],
            "genres": ["Action"],
            "games": [
                {
                    "id": "tron-arcade",
                    "title": "Tron",
                    "platform": "Arcade",
                    "genre": "Action",
                }
            ],
        }),
        encoding="utf-8",
    )


def test_cache_status_route_is_read_only(monkeypatch):
    monkeypatch.setattr(
        cache_router.parser,
        "get_runtime_status",
        lambda: {"size": 1, "initialized": True, "source": "disk"},
    )
    monkeypatch.setattr(
        cache_router.json_cache,
        "get_status",
        lambda: {
            "cache_path": "W:/Arcade Assistant Master Build/.aa/launchbox_games.json",
            "loaded": False,
            "stale": True,
            "generated_at": "2026-06-01T18:03:13-04:00",
            "cache_mtime": "2026-06-01T18:03:13-04:00",
        },
    )
    monkeypatch.setattr(
        cache_router.json_cache,
        "get_cache_stats",
        pytest.fail,
    )

    status = cache_router.cache_status()

    assert status["parser"]["size"] == 1
    assert status["json_cache"]["loaded"] is False
    assert status["stale"] is True


def test_stale_json_cache_loads_without_parser_rebuild(monkeypatch, tmp_path):
    cache = LaunchBoxJSONCache()
    _reset_json_cache(cache)
    cache_path = tmp_path / "launchbox_games.json"
    xml_path = tmp_path / "Arcade.xml"
    xml_path.write_text("<LaunchBox />", encoding="utf-8")
    _write_json_cache(cache_path, generated_at="2026-06-01T18:03:13-04:00")

    cache_mtime = datetime(2026, 6, 1, tzinfo=timezone.utc).timestamp()
    newest_xml_mtime = datetime(2026, 6, 13, tzinfo=timezone.utc).timestamp()
    os.utime(cache_path, (cache_mtime, cache_mtime))

    monkeypatch.setattr(cache, "_get_cache_path", lambda: cache_path)
    monkeypatch.setattr(cache, "_get_newest_platform_xml_mtime", lambda: (xml_path, newest_xml_mtime))
    monkeypatch.setattr(cache, "_current_xml_signature", lambda: "signature-v1")

    def fail_parser_fallback(*_args, **_kwargs):
        raise AssertionError("stale JSON status/load must not rebuild from parser")

    monkeypatch.setattr(cache, "_load_from_parser", fail_parser_fallback)

    status_before_load = cache.get_status()
    stats = cache.get_cache_stats()

    assert status_before_load["loaded"] is False
    assert status_before_load["stale"] is True
    assert status_before_load["staleness_reason"] == "cache_older_than_platform_xml"
    assert stats["total_games"] == 1
    assert stats["source"] == "json_cache"
    assert stats["stale"] is True
    _reset_json_cache(cache)
