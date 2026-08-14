import asyncio
import json
from datetime import datetime, timedelta

import pytest

from backend.models.game import Game
from backend.routers import launchbox_cache as launchbox_cache_router
from backend.services import launchbox_cache
from backend.services import launchbox_parser as launchbox_parser_module
from backend.services.launchbox_parser import LaunchBoxParser


def _reset_parser(parser: LaunchBoxParser) -> None:
    parser._publish_state({}, [], [], 0, None, False, "")


@pytest.fixture(autouse=True)
def restore_parser_state_after_test():
    parser = LaunchBoxParser()
    with parser._lock:
        original_cache = dict(parser._cache)
        original_platforms = list(parser._platforms)
        original_genres = list(parser._genres)
        original_xml_files_parsed = parser._xml_files_parsed
        original_last_updated = parser._last_updated
        original_loaded_from_disk = parser._loaded_from_disk
        original_xml_signature = parser._xml_signature
        had_parse_start_time = hasattr(parser, "_parse_start_time")
        original_parse_start_time = getattr(parser, "_parse_start_time", None)

    yield

    parser._publish_state(
        original_cache,
        original_platforms,
        original_genres,
        original_xml_files_parsed,
        original_last_updated,
        original_loaded_from_disk,
        original_xml_signature,
    )
    if had_parse_start_time:
        parser._parse_start_time = original_parse_start_time
    elif hasattr(parser, "_parse_start_time"):
        delattr(parser, "_parse_start_time")


def _cache_game() -> dict:
    return {
        "id": "tron-arcade",
        "title": "Tron",
        "platform": "Arcade",
        "genre": "Action",
        "developer": "Bally Midway",
        "publisher": "Midway",
        "year": 1982,
        "region": "",
        "rom_path": "tron.zip",
        "emulator_id": "mame-emulator-id",
        "application_path": "tron.zip",
        "box_front_path": None,
        "screenshot_path": None,
        "clear_logo_path": None,
        "video_snap_path": None,
        "marquee_image_path": None,
    }


def _write_cache(
    cache_file,
    *,
    created_at: datetime,
    xml_signature=None,
    version: str = "1.1",
) -> None:
    payload = {
        "version": version,
        "created_at": created_at.isoformat(),
        "parse_duration_seconds": 362.5,
        "games_count": 1,
        "platforms_count": 1,
        "genres_count": 1,
        "xml_files_parsed": 1,
        "last_updated": created_at.isoformat(),
        "cache": {"tron-arcade": _cache_game()},
        "platforms": ["Arcade"],
        "genres": ["Action"],
    }
    if xml_signature is not None:
        payload["xml_signature"] = xml_signature
    cache_file.write_text(json.dumps(payload), encoding="utf-8")


def _configured_parser(monkeypatch, tmp_path, *, current_signature: str) -> LaunchBoxParser:
    parser = LaunchBoxParser()
    _reset_parser(parser)
    monkeypatch.setattr(parser, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(parser, "PARSER_CACHE_FILE", tmp_path / "launchbox_parser_cache.json")
    monkeypatch.setattr(parser, "_current_xml_signature", lambda: current_signature)
    return parser


def test_matching_signature_loads_cache_without_parsing(monkeypatch, tmp_path):
    parser = _configured_parser(monkeypatch, tmp_path, current_signature="signature-v1")
    parse_calls = []
    monkeypatch.setattr(parser, "reload_from_xml", lambda: parse_calls.append("parse"))
    _write_cache(
        parser.PARSER_CACHE_FILE,
        created_at=datetime.now() - timedelta(days=29),
        xml_signature="signature-v1",
    )

    parser.initialize()

    assert parse_calls == []
    assert parser._loaded_from_disk is True
    assert parser._cache["tron-arcade"].application_path == "tron.zip"


@pytest.mark.parametrize(
    ("current_signature", "cached_signature", "message"),
    [
        ("signature-v2", "signature-v1", "LaunchBox XML signature changed"),
        ("signature-v1", None, "has no LaunchBox XML signature"),
        ("", "signature-v1", "current LaunchBox XML signature is unavailable"),
    ],
)
def test_unverifiable_cache_is_rejected(
    monkeypatch,
    tmp_path,
    caplog,
    current_signature,
    cached_signature,
    message,
):
    parser = _configured_parser(monkeypatch, tmp_path, current_signature=current_signature)
    _write_cache(
        parser.PARSER_CACHE_FILE,
        created_at=datetime.now(),
        xml_signature=cached_signature,
    )

    assert parser._load_parser_cache_from_disk() is False
    assert message in caplog.text
    assert parser._cache == {}


def test_legacy_cache_version_is_rejected(monkeypatch, tmp_path, caplog):
    parser = _configured_parser(monkeypatch, tmp_path, current_signature="signature-v1")
    _write_cache(
        parser.PARSER_CACHE_FILE,
        created_at=datetime.now(),
        xml_signature="signature-v1",
        version="1.0",
    )

    assert parser._load_parser_cache_from_disk() is False
    assert "is not the signed version 1.1" in caplog.text


def test_matching_signature_past_backstop_is_rejected(monkeypatch, tmp_path, caplog):
    parser = _configured_parser(monkeypatch, tmp_path, current_signature="signature-v1")
    _write_cache(
        parser.PARSER_CACHE_FILE,
        created_at=datetime.now() - timedelta(days=31),
        xml_signature="signature-v1",
    )

    assert parser._load_parser_cache_from_disk() is False
    assert "exceeded the 30-day signature backstop" in caplog.text


def test_xml_change_during_cache_loading_rejects_stale_snapshot(monkeypatch, tmp_path, caplog):
    parser = _configured_parser(monkeypatch, tmp_path, current_signature="signature-v1")
    _write_cache(
        parser.PARSER_CACHE_FILE,
        created_at=datetime.now(),
        xml_signature="signature-v1",
    )
    signatures = iter(["signature-v1", "signature-v2"])
    monkeypatch.setattr(parser, "_current_xml_signature", lambda: next(signatures))

    assert parser._load_parser_cache_from_disk() is False
    assert parser._cache == {}
    assert "changed during cache loading" in caplog.text


def test_save_parser_cache_writes_current_xml_signature(monkeypatch, tmp_path):
    parser = LaunchBoxParser()
    _reset_parser(parser)
    monkeypatch.setattr(parser, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(parser, "PARSER_CACHE_FILE", tmp_path / "launchbox_parser_cache.json")
    xml_path = tmp_path / "Arcade.xml"
    xml_path.write_text("<LaunchBox />", encoding="utf-8")
    monkeypatch.setattr(launchbox_cache, "_iter_platform_xmls", lambda: [xml_path])
    monkeypatch.setattr(launchbox_cache, "_compute_signature", lambda: "signature-v1")
    parser._publish_state(
        {"tron-arcade": Game(id="tron-arcade", title="Tron", platform="Arcade", genre="Action")},
        ["Arcade"],
        ["Action"],
        1,
        datetime.now(),
        False,
        "signature-v1",
    )

    assert parser._save_parser_cache_to_disk() is True

    payload = json.loads(parser.PARSER_CACHE_FILE.read_text(encoding="utf-8"))
    assert payload["version"] == "1.1"
    assert payload["xml_signature"] == "signature-v1"


def test_save_refuses_an_unsigned_cache(monkeypatch, tmp_path, caplog):
    parser = _configured_parser(monkeypatch, tmp_path, current_signature="")
    parser._publish_state(
        {"tron-arcade": Game(id="tron-arcade", title="Tron", platform="Arcade")},
        ["Arcade"],
        [],
        1,
        datetime.now(),
        False,
        "",
    )

    assert parser._save_parser_cache_to_disk() is False
    assert not parser.PARSER_CACHE_FILE.exists()
    assert "was not saved" in caplog.text


def test_save_refuses_source_change_during_serialization(monkeypatch, tmp_path, caplog):
    parser = _configured_parser(monkeypatch, tmp_path, current_signature="signature-v1")
    parser._publish_state(
        {"tron-arcade": Game(id="tron-arcade", title="Tron", platform="Arcade")},
        ["Arcade"],
        [],
        1,
        datetime.now(),
        False,
        "signature-v1",
    )
    signatures = iter(["signature-v1", "signature-v2"])
    monkeypatch.setattr(parser, "_current_xml_signature", lambda: next(signatures))

    assert parser._save_parser_cache_to_disk() is False
    assert not parser.PARSER_CACHE_FILE.exists()
    assert "changed during serialization" in caplog.text


def test_cold_start_without_authoritative_source_fails_closed(monkeypatch, tmp_path):
    parser = _configured_parser(monkeypatch, tmp_path, current_signature="")
    monkeypatch.setattr(launchbox_parser_module, "is_on_a_drive", lambda: False)

    with pytest.raises(RuntimeError, match="source identity is unavailable"):
        parser.initialize()

    assert parser._cache == {}


def test_cache_stats_uses_one_snapshot_when_live_cache_changes(monkeypatch, tmp_path):
    parser = LaunchBoxParser()
    _reset_parser(parser)
    monkeypatch.setattr(parser, "PARSER_CACHE_FILE", tmp_path / "missing.json")
    parser._publish_state(
        {"tron-arcade": Game(id="tron-arcade", title="Tron", platform="Arcade", genre="Action")},
        ["Arcade"],
        ["Action"],
        1,
        datetime.now(),
        False,
        "signature-v1",
    )

    def mutate_live_cache(_game):
        parser._cache["pac-man"] = Game(id="pac-man", title="Pac-Man", platform="Arcade", genre="Maze")
        return False

    monkeypatch.setattr(parser, "_is_hidden_missing_ps2_game", mutate_live_cache)

    stats = parser.get_cache_stats()

    assert stats["total_games"] == 1
    assert stats["platforms_count"] == 1


def test_xml_reload_serves_last_good_snapshot_until_publish(monkeypatch, tmp_path):
    parser = LaunchBoxParser()
    _reset_parser(parser)
    parser._publish_state(
        {"old-game": Game(id="old-game", title="Old Game", platform="Arcade", genre="Action")},
        ["Arcade"],
        ["Action"],
        47,
        datetime.now(),
        True,
        "old-signature",
    )
    xml_path = tmp_path / "Arcade.xml"
    xml_path.write_text("<LaunchBox><Game /></LaunchBox>", encoding="utf-8")
    observed_titles = []

    monkeypatch.setattr(launchbox_parser_module, "is_on_a_drive", lambda: True)
    monkeypatch.setattr(launchbox_parser_module.image_scanner, "_ensure_initialized", lambda: None)
    monkeypatch.setattr(launchbox_parser_module.LaunchBoxPaths, "PLATFORMS_DIR", tmp_path)
    monkeypatch.setattr(launchbox_parser_module.LaunchBoxPaths, "get_platform_xml_files", lambda: [xml_path])
    monkeypatch.setattr(parser, "_current_xml_signature", lambda: "new-signature")

    def parse_game(_elem):
        observed_titles.extend(game.title for game in parser.get_all_games())
        return Game(id="new-game", title="New Game", platform="Arcade", genre="Action")

    monkeypatch.setattr(parser, "_parse_game_element", parse_game)

    parser._parse_all_platforms()

    assert observed_titles == ["Old Game"]
    assert parser.get_game_by_id("old-game") is None
    assert parser.get_game_by_id("new-game").title == "New Game"
    assert parser._xml_files_parsed == 1


def test_xml_change_during_reload_retains_last_good_snapshot(monkeypatch, tmp_path):
    parser = LaunchBoxParser()
    _reset_parser(parser)
    parser._publish_state(
        {"old-game": Game(id="old-game", title="Old Game", platform="Arcade")},
        ["Arcade"],
        [],
        47,
        datetime.now(),
        True,
        "old-signature",
    )
    xml_path = tmp_path / "Arcade.xml"
    xml_path.write_text("<LaunchBox><Game /></LaunchBox>", encoding="utf-8")
    signatures = iter(["signature-before", "signature-after"])

    monkeypatch.setattr(launchbox_parser_module, "is_on_a_drive", lambda: True)
    monkeypatch.setattr(launchbox_parser_module.image_scanner, "_ensure_initialized", lambda: None)
    monkeypatch.setattr(launchbox_parser_module.LaunchBoxPaths, "PLATFORMS_DIR", tmp_path)
    monkeypatch.setattr(launchbox_parser_module.LaunchBoxPaths, "get_platform_xml_files", lambda: [xml_path])
    monkeypatch.setattr(parser, "_current_xml_signature", lambda: next(signatures))
    monkeypatch.setattr(
        parser,
        "_parse_game_element",
        lambda _element: Game(id="new-game", title="New Game", platform="Arcade"),
    )

    with pytest.raises(RuntimeError, match="changed during rebuild"):
        parser._parse_all_platforms()

    assert list(parser._cache) == ["old-game"]
    assert parser._xml_signature == "old-signature"


def test_failed_xml_reload_retains_last_good_snapshot(monkeypatch, tmp_path):
    parser = LaunchBoxParser()
    _reset_parser(parser)
    parser._publish_state(
        {"old-game": Game(id="old-game", title="Old Game", platform="Arcade")},
        ["Arcade"],
        [],
        47,
        datetime.now(),
        True,
        "old-signature",
    )
    xml_path = tmp_path / "Broken.xml"
    xml_path.write_text("<LaunchBox>", encoding="utf-8")

    monkeypatch.setattr(launchbox_parser_module, "is_on_a_drive", lambda: True)
    monkeypatch.setattr(launchbox_parser_module.image_scanner, "_ensure_initialized", lambda: None)
    monkeypatch.setattr(launchbox_parser_module.LaunchBoxPaths, "PLATFORMS_DIR", tmp_path)
    monkeypatch.setattr(launchbox_parser_module.LaunchBoxPaths, "get_platform_xml_files", lambda: [xml_path])
    monkeypatch.setattr(parser, "_current_xml_signature", lambda: "new-signature")

    with pytest.raises(RuntimeError, match="Failed to parse LaunchBox XML Broken.xml"):
        parser._parse_all_platforms()

    assert list(parser._cache) == ["old-game"]
    assert parser._xml_files_parsed == 47


def test_failed_game_conversion_retains_last_good_snapshot(monkeypatch, tmp_path):
    parser = LaunchBoxParser()
    _reset_parser(parser)
    parser._publish_state(
        {"old-game": Game(id="old-game", title="Old Game", platform="Arcade")},
        ["Arcade"],
        [],
        47,
        datetime.now(),
        True,
        "old-signature",
    )
    xml_path = tmp_path / "Arcade.xml"
    xml_path.write_text("<LaunchBox><Game /></LaunchBox>", encoding="utf-8")

    monkeypatch.setattr(launchbox_parser_module, "is_on_a_drive", lambda: True)
    monkeypatch.setattr(launchbox_parser_module.image_scanner, "_ensure_initialized", lambda: None)
    monkeypatch.setattr(launchbox_parser_module.LaunchBoxPaths, "PLATFORMS_DIR", tmp_path)
    monkeypatch.setattr(launchbox_parser_module.LaunchBoxPaths, "get_platform_xml_files", lambda: [xml_path])
    monkeypatch.setattr(parser, "_current_xml_signature", lambda: "new-signature")

    def fail_game_conversion(_element):
        raise ValueError("unsupported game record")

    monkeypatch.setattr(parser, "_parse_game_element", fail_game_conversion)

    with pytest.raises(RuntimeError, match="unsupported game record"):
        parser._parse_all_platforms()

    assert list(parser._cache) == ["old-game"]
    assert parser._xml_files_parsed == 47


def test_manual_revalidate_uses_atomic_parser_reload(monkeypatch):
    parser = launchbox_cache_router.parser
    _reset_parser(parser)
    parser._publish_state(
        {"old-game": Game(id="old-game", title="Old Game", platform="Arcade")},
        ["Arcade"],
        [],
        47,
        datetime.now(),
        True,
        "old-signature",
    )
    observed_ids = []

    def reload_from_xml():
        observed_ids.append(list(parser._cache))
        return {"total_games": 1, "platforms_count": 1, "cache_source": "xml_parse"}

    monkeypatch.setattr(parser, "reload_from_xml", reload_from_xml)
    monkeypatch.setattr(launchbox_cache_router.lb, "revalidate", lambda: {"reloaded": False})
    monkeypatch.setattr(launchbox_cache_router.image_scanner, "refresh_cache", lambda: None)
    monkeypatch.setattr(
        launchbox_cache_router.image_scanner,
        "get_cache_stats",
        lambda: {"images_found": 0, "platforms_scanned": 0, "scan_duration": 0},
    )

    result = asyncio.run(launchbox_cache_router.cache_revalidate())

    assert observed_ids == [["old-game"]]
    assert result["details"]["parser_rebuild"]["success"] is True
