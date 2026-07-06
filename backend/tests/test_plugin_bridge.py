from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.models.game import Game
from backend.routers import launchbox as launchbox_router
from backend.services import plugin_bridge


def _plugin_payload() -> Dict[str, Any]:
    """Return the plugin snapshot shape produced by the C# bridge."""

    return {
        "timestamp": "2026-06-14T12:00:00Z",
        "total": 1,
        "platformCount": 1,
        "games": [
            {
                "Id": "mk",
                "Title": "Mortal Kombat",
                "Platform": "Arcade MAME",
                "Developer": "Midway",
                "Publisher": "Midway",
                "Genre": "Fighting",
                "ReleaseDate": "1992-10-08T00:00:00",
                "Notes": "Digitized actors and a famous arcade control panel.",
                "MaxPlayers": "2",
                "Series": "Mortal Kombat",
                "VideoUrl": "Videos/Arcade/Mortal Kombat.mp4",
                "ApplicationPath": "Roms/Arcade/mk.zip",
                "CommandLine": "",
                "EmulatorId": "mame",
                "FrontImagePath": "Images/Arcade/Box - Front/mk.png",
                "ScreenshotImagePath": "Images/Arcade/Screenshot - Gameplay/mk.png",
                "MarqueeImagePath": "Images/Arcade/Marquee/mk.png",
                "ClearLogoImagePath": "Images/Arcade/Clear Logo/mk.png",
                "VideoPath": "Videos/Arcade/Mortal Kombat.mp4",
            }
        ],
    }


def _cache_path(tmp_path: Path) -> Path:
    """Return the per-test plugin snapshot cache path."""

    return tmp_path / ".aa" / "cache" / "plugin_library.json"


@pytest.mark.asyncio
async def test_plugin_bridge_fetch_normalizes_and_writes_cache(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A live plugin snapshot becomes parser-ready games and durable cache."""

    cache_path = _cache_path(tmp_path)
    payload = _plugin_payload()

    async def fake_fetch_from_base_url(base_url: str) -> plugin_bridge._FetchedPayload:
        assert base_url == "http://127.0.0.1:9999"
        normalized = plugin_bridge._normalize_payload(payload, "plugin_bridge")
        return plugin_bridge._FetchedPayload(raw_payload=payload, normalized=normalized, total=normalized.total)

    monkeypatch.setattr(plugin_bridge, "get_plugin_base_urls", lambda: ["http://127.0.0.1:9999"])
    monkeypatch.setattr(plugin_bridge, "get_plugin_library_cache_path", lambda: cache_path)
    monkeypatch.setattr(plugin_bridge, "_fetch_from_base_url", fake_fetch_from_base_url)

    snapshot = await plugin_bridge.fetch_plugin_library_snapshot()

    assert snapshot.source == "plugin_bridge"
    assert snapshot.total == 1
    assert snapshot.platform_count == 1
    game = snapshot.games[0]
    assert game.title == "Mortal Kombat"
    assert game.platform == "Arcade MAME"
    assert game.notes == "Digitized actors and a famous arcade control panel."
    assert game.application_path == "Roms/Arcade/mk.zip"
    assert game.emulator_id == "mame"
    assert game.video_snap_path == "Videos/Arcade/Mortal Kombat.mp4"
    assert cache_path.exists()


def test_plugin_bridge_loads_cached_snapshot(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """FastAPI can start from the last verified plugin snapshot offline."""

    cache_path = _cache_path(tmp_path)
    cache_path.parent.mkdir(parents=True)
    cache_path.write_text(
        '{"cacheVersion":1,"cachedAt":"2026-06-14T12:01:00Z",'
        '"timestamp":"2026-06-14T12:00:00Z","games":[{"id":"dl",'
        '"title":"Dragon\'s Lair","platform":"Daphne","notes":"LaserDisc classic",'
        '"application_path":"Roms/Daphne/dl.zip","emulator_id":"daphne",'
        '"video_snap_path":"Videos/Daphne/Dragon.mp4"}]}',
        encoding="utf-8",
    )
    monkeypatch.setattr(plugin_bridge, "get_plugin_library_cache_path", lambda: cache_path)

    snapshot = plugin_bridge.load_cached_plugin_library_snapshot()

    assert snapshot.source == "plugin_cache"
    assert snapshot.total == 1
    assert snapshot.games[0].title == "Dragon's Lair"
    assert snapshot.games[0].notes == "LaserDisc classic"
    assert snapshot.games[0].application_path == "Roms/Daphne/dl.zip"


@pytest.mark.asyncio
async def test_startup_prefers_plugin_then_marks_library_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Startup uses the plugin snapshot before cache or XML fallback."""

    from backend import app as app_module

    startup_app = SimpleNamespace(state=SimpleNamespace())
    app_module._initialize_readiness_state(startup_app)
    game = Game(id="sf2", title="Street Fighter II", platform="Arcade", notes="World Warrior")
    snapshot = plugin_bridge.PluginLibrarySnapshot(
        source="plugin_bridge",
        games=[game],
        total=1,
        platform_count=1,
        timestamp="2026-06-14T12:00:00Z",
        cache_path=Path("plugin_library.json"),
    )

    async def fake_fetch() -> plugin_bridge.PluginLibrarySnapshot:
        return snapshot

    def fake_load_external_games(games: List[Game], source: str) -> Dict[str, Any]:
        assert games == [game]
        assert source == "plugin_bridge"
        return {
            "total_games": 1,
            "platforms_count": 1,
            "cache_source": source,
            "is_mock_data": False,
        }

    monkeypatch.setattr(app_module.plugin_bridge, "fetch_plugin_library_snapshot", fake_fetch)
    monkeypatch.setattr(app_module.launchbox.parser, "load_external_games", fake_load_external_games)
    monkeypatch.setattr(
        app_module.plugin_bridge,
        "load_cached_plugin_library_snapshot",
        lambda: pytest.fail("cache fallback should not run after plugin success"),
    )
    monkeypatch.setattr(
        app_module.launchbox.parser,
        "get_cache_stats",
        lambda: pytest.fail("XML fallback should not run after plugin success"),
    )

    await app_module._load_launchbox_library_for_startup(startup_app)

    assert startup_app.state.startup_library["loaded"] is True
    assert startup_app.state.startup_library["source"] == "plugin_bridge"
    assert startup_app.state.startup_services["launchbox_parser"] == "ready"


def test_library_snapshot_endpoint_preserves_hidden_library_fields() -> None:
    """Gateway index snapshots include notes, launch fields, and media paths."""

    game = Game(
        id="mk",
        title="Mortal Kombat",
        platform="Arcade MAME",
        notes="Digitized actors and a famous arcade control panel.",
        application_path="Roms/Arcade/mk.zip",
        emulator_id="mame",
        video_snap_path="Videos/Arcade/Mortal Kombat.mp4",
        marquee_image_path="Images/Arcade/Marquee/mk.png",
    )
    fake_services = SimpleNamespace(
        parser=SimpleNamespace(
            get_all_games=lambda: [game],
            get_cache_stats=lambda: {
                "total_games": 1,
                "platforms_count": 1,
                "cache_source": "plugin_bridge",
                "last_updated": "2026-06-14T12:00:00",
            },
        )
    )
    app = FastAPI()
    app.dependency_overrides[launchbox_router.get_launchbox_services] = lambda: fake_services
    app.include_router(launchbox_router.router)

    response = TestClient(app).get("/api/launchbox/library-snapshot")

    assert response.status_code == 200
    payload = response.json()
    assert payload["source"] == "plugin_bridge"
    assert payload["total"] == 1
    assert payload["platformCount"] == 1
    assert payload["games"][0]["notes"] == "Digitized actors and a famous arcade control panel."
    assert payload["games"][0]["application_path"] == "Roms/Arcade/mk.zip"
    assert payload["games"][0]["emulator_id"] == "mame"
    assert payload["games"][0]["video_snap_path"] == "Videos/Arcade/Mortal Kombat.mp4"
