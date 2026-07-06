import json
import os
import time
from datetime import datetime
import xml.etree.ElementTree as ET

import pytest

from backend.models.game import Game
from backend.services import embedding_engine as embedding_engine_module
from backend.services import launchbox_search
from backend.services import launchbox_parser
from backend.services.launchbox_parser import LaunchBoxParser
from backend.services.launchbox_search import (
    BM25Index,
    hybrid_search,
    reciprocal_rank_fusion,
    search_index,
)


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


def _configure_search_cache(monkeypatch, index: BM25Index, tmp_path) -> None:
    monkeypatch.setattr(index, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(index, "SEARCH_CACHE_FILE", tmp_path / "launchbox_search_cache.json")
    monkeypatch.setattr(index, "PARSER_CACHE_FILE", tmp_path / "launchbox_parser_cache.json")
    if not index.PARSER_CACHE_FILE.exists():
        index.PARSER_CACHE_FILE.write_text("{}", encoding="utf-8")


def test_bm25_cache_round_trip_preserves_search_results(monkeypatch, tmp_path):
    documents = {
        "tron": "Title: Tron | Platform: Arcade | Genre: Action",
        "galaga": "Title: Galaga | Platform: Arcade | Genre: Shooter",
    }
    index = BM25Index()
    _configure_search_cache(monkeypatch, index, tmp_path)
    index.build(documents)
    expected_results = index.search("arcade shooter")

    cached_index = BM25Index()
    _configure_search_cache(monkeypatch, cached_index, tmp_path)

    def fail_if_rebuilt(_documents):
        raise AssertionError("BM25 cache should load without rebuilding")

    monkeypatch.setattr(cached_index, "_build_in_memory", fail_if_rebuilt)
    cached_index.build(documents)

    assert cached_index.search("arcade shooter") == expected_results


def test_bm25_cache_invalidates_when_parser_cache_is_newer(monkeypatch, tmp_path):
    documents = {
        "tron": "Title: Tron | Platform: Arcade | Genre: Action",
        "galaga": "Title: Galaga | Platform: Arcade | Genre: Shooter",
    }
    index = BM25Index()
    _configure_search_cache(monkeypatch, index, tmp_path)
    index.build(documents)

    older_time = time.time() - 20
    newer_time = time.time()
    os.utime(index.SEARCH_CACHE_FILE, (older_time, older_time))
    os.utime(index.PARSER_CACHE_FILE, (newer_time, newer_time))

    cached_index = BM25Index()
    _configure_search_cache(monkeypatch, cached_index, tmp_path)
    original_build = cached_index._build_in_memory
    rebuild_calls = []

    def record_rebuild(rebuild_documents):
        rebuild_calls.append("rebuilt")
        original_build(rebuild_documents)

    monkeypatch.setattr(cached_index, "_build_in_memory", record_rebuild)
    cached_index.build(documents)

    assert rebuild_calls == ["rebuilt"]
    assert cached_index.search("Tron")[0][0] == "tron"


def test_bm25_corrupt_cache_falls_back_to_rebuild(monkeypatch, tmp_path):
    documents = {"tron": "Title: Tron | Platform: Arcade | Genre: Action"}
    index = BM25Index()
    _configure_search_cache(monkeypatch, index, tmp_path)
    index.SEARCH_CACHE_FILE.write_text("{not valid json", encoding="utf-8")
    rebuild_calls = []
    original_build = index._build_in_memory

    def record_rebuild(rebuild_documents):
        rebuild_calls.append("rebuilt")
        original_build(rebuild_documents)

    monkeypatch.setattr(index, "_build_in_memory", record_rebuild)
    index.build(documents)

    assert rebuild_calls == ["rebuilt"]
    assert index.search("Tron")[0][0] == "tron"


def test_embedding_vector_cache_load_skips_onnx_initialization(monkeypatch, tmp_path):
    np = pytest.importorskip("numpy")
    vectors_file = tmp_path / "launchbox_vectors.npy"
    ids_file = tmp_path / "launchbox_vector_ids.npy"
    np.save(vectors_file, np.array([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32))
    np.save(ids_file, np.array(["tron", "galaga"], dtype=object))
    monkeypatch.setattr(embedding_engine_module, "VECTOR_CACHE_DIR", tmp_path)
    monkeypatch.setattr(embedding_engine_module, "VECTOR_CACHE_FILE", vectors_file)
    monkeypatch.setattr(embedding_engine_module, "VECTOR_IDS_FILE", ids_file)
    engine = embedding_engine_module.EmbeddingEngine()

    def fail_if_initialized():
        raise AssertionError("valid vector cache should not initialize ONNX")

    monkeypatch.setattr(engine, "_ensure_initialized", fail_if_initialized)

    assert engine.build_library_vectors(["tron", "galaga"], ["Title: Tron", "Title: Galaga"]) is True
    assert engine.has_vectors is True
    assert engine._session is None


def test_bm25_token_search_avoids_substring_false_positive():
    idx = BM25Index()
    idx.build({
        "1": "Title: Street Fighter II | Platform: Arcade | Genre: Fighting",
        "2": "Title: Pac-Man | Platform: Arcade | Genre: Maze",
        "3": "Title: Tron | Platform: Arcade | Genre: Action",
        "4": "Title: Electronic Arts Demo | Platform: PC | Genre: Demo",
    })

    tron_results = idx.search("Tron")
    assert tron_results[0][0] == "3"
    assert "4" not in {game_id for game_id, _ in tron_results}

    fighting_results = idx.search("fighting arcade")
    assert fighting_results[0][0] == "1"


def test_reciprocal_rank_fusion_rewards_overlap():
    fused = reciprocal_rank_fusion(
        bm25_results=[("tron", 2.0), ("galaga", 1.0)],
        dense_results=[("galaga", 0.8), ("asteroids", 0.7)],
        top_n=3,
    )

    assert fused[0][0] == "galaga"
    assert [game_id for game_id, _score in fused] == ["galaga", "tron", "asteroids"]


def test_hybrid_search_falls_back_to_bm25(monkeypatch):
    class NoDenseVectors:
        has_vectors = False

    monkeypatch.setattr(embedding_engine_module, "embedding_engine", NoDenseVectors())
    search_index.build({
        "tron": "Title: Tron | Platform: Arcade",
        "galaga": "Title: Galaga | Platform: Arcade | Genre: Shooter",
    })

    results = hybrid_search("Tron", top_k=1)

    assert results == search_index.search("Tron", top_k=1)


def test_hybrid_search_falls_back_to_dense(monkeypatch):
    class DenseOnly:
        has_vectors = True

        def search_similar(self, query, top_k=100):
            return [("semantic-ship", 0.82), ("semantic-bugs", 0.72)]

    monkeypatch.setattr(launchbox_search, "search_index", BM25Index())
    monkeypatch.setattr(embedding_engine_module, "embedding_engine", DenseOnly())

    assert hybrid_search("fly a ship and shoot bugs", top_k=1) == [("semantic-ship", 0.82)]


def test_hybrid_search_fuses_bm25_and_dense(monkeypatch):
    class DenseVectors:
        has_vectors = True

        def search_similar(self, query, top_k=100):
            return [("galaga", 0.9), ("asteroids", 0.7)]

    search_index.build({
        "tron": "Title: Tron | Platform: Arcade",
        "galaga": "Title: Galaga | Platform: Arcade | Genre: Shooter",
    })
    monkeypatch.setattr(embedding_engine_module, "embedding_engine", DenseVectors())

    results = hybrid_search("arcade shooter", top_k=3)

    assert results[0][0] == "galaga"


def test_game_search_fields_are_internal_serialization_fields():
    game = Game(
        id="1",
        title="Tron",
        platform="Arcade",
        notes="Light cycle combat",
        search_text="Title: Tron | Details: Light cycle combat",
    )

    dumped = game.model_dump()
    assert "notes" not in dumped
    assert "search_text" not in dumped


def test_parser_extracts_notes_and_builds_search_text(monkeypatch, tmp_path):
    parser = LaunchBoxParser()
    _reset_parser(parser)
    monkeypatch.setattr(launchbox_parser.LaunchBoxPaths, "_get_launchbox_root_dynamic", lambda: tmp_path)
    monkeypatch.setattr(launchbox_parser.image_scanner, "get_image_path", lambda *args, **kwargs: None)
    monkeypatch.setattr(launchbox_parser, "_resolve_video_snap_path", lambda *args, **kwargs: None)
    monkeypatch.setattr(launchbox_parser, "_resolve_marquee_image_path", lambda *args, **kwargs: None)

    elem = ET.fromstring(
        """
        <Game>
          <ID>tron-arcade</ID>
          <Title>Tron</Title>
          <Platform>Arcade</Platform>
          <Genre>Action</Genre>
          <Developer>Bally Midway</Developer>
          <Publisher>Midway</Publisher>
          <Notes>Light cycle combat and arcade arenas.</Notes>
          <ReleaseDate>1982-01-01T00:00:00</ReleaseDate>
        </Game>
        """
    )

    game = parser._parse_game_element(elem)

    assert game.notes == "Light cycle combat and arcade arenas."
    assert "Title: Tron" in game.search_text
    assert "Developer: Bally Midway" in game.search_text
    assert "Publisher: Midway" in game.search_text
    assert "Details: Light cycle combat and arcade arenas." in game.search_text


def test_v1_cache_load_backfills_search_text_and_builds_index(monkeypatch, tmp_path):
    parser = LaunchBoxParser()
    _reset_parser(parser)
    cache_file = tmp_path / "launchbox_parser_cache.json"
    monkeypatch.setattr(parser, "PARSER_CACHE_FILE", cache_file)

    cache_file.write_text(
        json.dumps({
            "version": "1.0",
            "created_at": datetime.now().isoformat(),
            "games_count": 1,
            "platforms_count": 1,
            "genres_count": 1,
            "xml_files_parsed": 1,
            "last_updated": datetime.now().isoformat(),
            "platforms": ["Arcade"],
            "genres": ["Action"],
            "cache": {
                "tron-arcade": {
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
            },
        }),
        encoding="utf-8",
    )

    assert parser._load_parser_cache_from_disk() is True
    loaded = parser._cache["tron-arcade"]
    assert loaded.search_text
    assert search_index.is_built
    assert search_index.search("Tron")[0][0] == "tron-arcade"


def test_paginated_games_uses_bm25_rank_and_avoids_substring_match():
    parser = LaunchBoxParser()
    _reset_parser(parser)
    parser._cache = {
        "sf2": Game(id="sf2", title="Street Fighter II", platform="Arcade", genre="Fighting"),
        "tron": Game(id="tron", title="Tron", platform="Arcade", genre="Action"),
        "electronic": Game(id="electronic", title="Electronic Arts Demo", platform="PC", genre="Demo"),
    }
    parser._platforms = ["Arcade", "PC"]
    parser._genres = ["Action", "Demo", "Fighting"]
    parser._build_search_index()

    tron_page = parser.get_paginated_games(search="Tron")
    assert tron_page["total"] == 1
    assert [game.id for game in tron_page["games"]] == ["tron"]

    fighting_page = parser.get_paginated_games(search="fighting arcade")
    assert fighting_page["games"][0].id == "sf2"


def test_search_falls_back_when_bm25_index_is_not_built(monkeypatch):
    parser = LaunchBoxParser()
    _reset_parser(parser)
    parser._cache = {
        "mk": Game(id="mk", title="Mortal Kombat", platform="Arcade", publisher="Midway"),
        "sf2": Game(id="sf2", title="Street Fighter II", platform="Arcade", publisher="Capcom"),
    }
    parser._platforms = ["Arcade"]
    parser._genres = ["Fighting"]
    monkeypatch.setattr(launchbox_parser, "search_index", BM25Index())

    results = parser.filter_games(search="midway")

    assert [game.id for game in results] == ["mk"]


def test_parser_search_uses_substring_fallback_when_hybrid_has_no_results(monkeypatch):
    parser = LaunchBoxParser()
    _reset_parser(parser)
    parser._cache = {
        "mk": Game(id="mk", title="Mortal Kombat", platform="Arcade", publisher="Midway"),
        "sf2": Game(id="sf2", title="Street Fighter II", platform="Arcade", publisher="Capcom"),
    }
    parser._platforms = ["Arcade"]
    parser._genres = ["Fighting"]
    monkeypatch.setattr(launchbox_parser, "hybrid_search", lambda *args, **kwargs: [])

    results = parser.filter_games(search="midway")

    assert [game.id for game in results] == ["mk"]


def test_embedding_engine_missing_model_gracefully_degrades(monkeypatch, tmp_path):
    monkeypatch.setattr(embedding_engine_module, "MODEL_DIR", tmp_path / "missing-model")
    engine = embedding_engine_module.EmbeddingEngine()

    assert engine.is_available is False
    assert engine.embed_single("space shooter") is None
