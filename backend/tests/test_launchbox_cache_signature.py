import json
from datetime import datetime, timedelta

from backend.models.game import Game
from backend.services import embedding_engine as embedding_engine_module
from backend.services import launchbox_cache
from backend.services import launchbox_parser as launchbox_parser_module
from backend.services.launchbox_parser import LaunchBoxParser
from backend.services.launchbox_search import search_index


def _reset_parser(parser: LaunchBoxParser) -> None:
    parser._cache = {}
    parser._platforms = []
    parser._genres = []
    parser._xml_files_parsed = 0
    parser._last_updated = None
    parser._loaded_from_disk = False
    search_index.build({})
    embedding_engine_module.embedding_engine._vectors = None
    embedding_engine_module.embedding_engine._vector_ids = None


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
        "emulator_id": "",
        "application_path": "tron.zip",
        "box_front_path": None,
        "screenshot_path": None,
        "clear_logo_path": None,
        "video_snap_path": None,
        "marquee_image_path": None,
    }


def _write_cache(cache_file, *, created_at: datetime, xml_signature=None) -> None:
    payload = {
        "version": "1.1",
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
    monkeypatch.setattr(parser, "_build_search_index", lambda: None)
    monkeypatch.setattr(parser, "_build_search_index_for_cache", lambda cache: None)
    monkeypatch.setattr(parser, "_load_or_build_vector_index", lambda: None)
    monkeypatch.setattr(parser, "_load_or_build_vector_index_for_cache", lambda cache: None)
    return parser


def test_matching_signature_loads_cache_without_parsing(monkeypatch, tmp_path):
    parser = _configured_parser(monkeypatch, tmp_path, current_signature="signature-v1")
    parse_calls = []
    monkeypatch.setattr(parser, "_parse_all_platforms", lambda: parse_calls.append("parse"))
    _write_cache(
        parser.PARSER_CACHE_FILE,
        created_at=datetime.now() - timedelta(days=29),
        xml_signature="signature-v1",
    )

    parser.initialize()

    assert parse_calls == []
    assert parser._loaded_from_disk is True
    assert parser._cache["tron-arcade"].title == "Tron"


def test_changed_signature_returns_false_to_force_reparse(monkeypatch, tmp_path):
    parser = _configured_parser(monkeypatch, tmp_path, current_signature="signature-v2")
    _write_cache(
        parser.PARSER_CACHE_FILE,
        created_at=datetime.now(),
        xml_signature="signature-v1",
    )

    assert parser._load_parser_cache_from_disk() is False


def test_matching_signature_past_backstop_returns_false(monkeypatch, tmp_path):
    parser = _configured_parser(monkeypatch, tmp_path, current_signature="signature-v1")
    _write_cache(
        parser.PARSER_CACHE_FILE,
        created_at=datetime.now() - timedelta(days=31),
        xml_signature="signature-v1",
    )

    assert parser._load_parser_cache_from_disk() is False


def test_legacy_cache_without_signature_uses_original_seven_day_load(monkeypatch, tmp_path):
    parser = _configured_parser(monkeypatch, tmp_path, current_signature="signature-v1")
    _write_cache(
        parser.PARSER_CACHE_FILE,
        created_at=datetime.now() - timedelta(days=1),
    )

    assert parser._load_parser_cache_from_disk() is True
    assert parser._cache["tron-arcade"].title == "Tron"


def test_legacy_cache_without_signature_expires_after_seven_days(monkeypatch, tmp_path):
    parser = _configured_parser(monkeypatch, tmp_path, current_signature="signature-v1")
    _write_cache(
        parser.PARSER_CACHE_FILE,
        created_at=datetime.now() - timedelta(days=8),
    )

    assert parser._load_parser_cache_from_disk() is False


def test_save_parser_cache_writes_current_xml_signature(monkeypatch, tmp_path):
    parser = LaunchBoxParser()
    _reset_parser(parser)
    monkeypatch.setattr(parser, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(parser, "PARSER_CACHE_FILE", tmp_path / "launchbox_parser_cache.json")
    monkeypatch.setattr(launchbox_cache, "_iter_platform_xmls", lambda: [tmp_path / "Arcade.xml"])
    monkeypatch.setattr(launchbox_cache, "_compute_signature", lambda: "signature-v1")
    parser._cache = {
        "tron-arcade": Game(id="tron-arcade", title="Tron", platform="Arcade", genre="Action")
    }
    parser._platforms = ["Arcade"]
    parser._genres = ["Action"]
    parser._xml_files_parsed = 1
    parser._last_updated = datetime.now()

    parser._save_parser_cache_to_disk()

    payload = json.loads(parser.PARSER_CACHE_FILE.read_text(encoding="utf-8"))
    assert payload["version"] == "1.1"
    assert payload["xml_signature"] == "signature-v1"


def test_cache_stats_uses_snapshot_when_live_cache_mutates(monkeypatch):
    parser = LaunchBoxParser()
    _reset_parser(parser)
    parser._publish_state(
        {"tron-arcade": Game(id="tron-arcade", title="Tron", platform="Arcade", genre="Action")},
        ["Arcade"],
        ["Action"],
        1,
        datetime.now(),
        False,
        "xml_parse",
    )

    def mutate_live_cache(_game):
        # WHY [LORA-LOAD-MENU-01]: reproduces the stats 500 class where another thread mutates the live dict.
        parser._cache["pac-man"] = Game(id="pac-man", title="Pac-Man", platform="Arcade", genre="Maze")
        return False

    monkeypatch.setattr(parser, "_is_hidden_missing_ps2_game", mutate_live_cache)

    stats = parser.get_cache_stats()

    assert stats["total_games"] == 1
    assert stats["platforms_count"] == 1
    _reset_parser(parser)


def test_xml_reload_serves_last_good_snapshot_until_publish(monkeypatch, tmp_path):
    parser = LaunchBoxParser()
    _reset_parser(parser)
    parser._publish_state(
        {"old-game": Game(id="old-game", title="Old Game", platform="Arcade", genre="Action")},
        ["Arcade"],
        ["Action"],
        1,
        datetime.now(),
        True,
        "disk",
    )
    xml_path = tmp_path / "Arcade.xml"
    xml_path.write_text("<LaunchBox><Game /></LaunchBox>", encoding="utf-8")
    observed_titles = []

    monkeypatch.setattr(launchbox_parser_module, "is_on_a_drive", lambda: True)
    monkeypatch.setattr(launchbox_parser_module.image_scanner, "_ensure_initialized", lambda: None)
    monkeypatch.setattr(launchbox_parser_module.LaunchBoxPaths, "PLATFORMS_DIR", tmp_path)
    monkeypatch.setattr(launchbox_parser_module.LaunchBoxPaths, "get_platform_xml_files", lambda: [xml_path])
    monkeypatch.setattr(parser, "_build_search_index_for_cache", lambda cache: None)
    monkeypatch.setattr(parser, "_build_vector_index_for_cache", lambda cache: None)

    def parse_game(_elem):
        observed_titles.extend(game.title for game in parser.get_all_games())
        return Game(id="new-game", title="New Game", platform="Arcade", genre="Action")

    monkeypatch.setattr(parser, "_parse_game_element", parse_game)

    parser._parse_all_platforms()

    assert observed_titles == ["Old Game"]
    assert [game.title for game in parser.get_all_games()] == ["New Game"]
    _reset_parser(parser)
