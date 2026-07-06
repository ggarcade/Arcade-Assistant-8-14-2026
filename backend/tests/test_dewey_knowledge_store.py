import json

from backend.services.dewey.knowledge_store import DeweyKnowledgeStore


def _write_catalog(path, games, summary=None):
    summary = summary or {
        "totalGames": len(games),
        "gamesWithArtwork": len([game for game in games if game.get("hasArtwork")]),
        "totalImages": sum(int(game.get("imageCount") or 0) for game in games),
        "totalVideos": sum(int(game.get("videoCount") or 0) for game in games),
        "totalPlatforms": 2,
    }
    payload = {
        "schemaVersion": 1,
        "summary": summary,
        "platforms": [
            {"name": "Arcade", "gameCount": 1, "imageCount": 5},
            {"name": "Sega Genesis", "gameCount": 1, "imageCount": 3},
        ],
        "genres": [{"name": "Shooter", "gameCount": 1}],
        "games": games,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_knowledge_store_loads_catalog_and_searches(tmp_path):
    catalog_path = tmp_path / "dewey_knowledge_index.json"
    _write_catalog(
        catalog_path,
        [
            {
                "title": "Galaga",
                "platform": "Arcade",
                "developer": "Namco",
                "publisher": "Namco",
                "genre": "Shooter",
                "releaseYear": "1981",
                "notes": "Fixed shooter with tractor-beam capture and dual-fighter risk reward.",
                "hasArtwork": True,
                "flags": {"HasCabinet": True, "HasMarquee": True},
                "imageCount": 5,
                "videoCount": 1,
            },
            {
                "title": "Sonic the Hedgehog",
                "platform": "Sega Genesis",
                "developer": "Sega",
                "genre": "Platform",
                "releaseYear": "1991",
                "notes": "Fast side-scrolling platform game.",
                "imageCount": 3,
            },
        ],
    )

    store = DeweyKnowledgeStore(catalog_path)

    assert store.is_ready() is True
    assert store.game_count() == 2
    assert store.search("tractor beam shooter", top_k=1)[0].title == "Galaga"
    assert (catalog_path.parent / "dewey_knowledge_search_cache.json").exists()


def test_search_by_title_honors_platform_and_prefers_arcade(tmp_path):
    catalog_path = tmp_path / "dewey_knowledge_index.json"
    _write_catalog(
        catalog_path,
        [
            {"title": "Sonic the Hedgehog", "platform": "Arcade", "notes": "Arcade cabinet version."},
            {"title": "Sonic the Hedgehog", "platform": "Sega Genesis", "notes": "Home Genesis version."},
        ],
    )
    store = DeweyKnowledgeStore(catalog_path)

    assert store.search_by_title("Sonic the Hedgehog").platform == "Arcade"
    assert store.search_by_title("Sonic the Hedgehog", platform="Genesis").platform == "Sega Genesis"


def test_collection_stats_are_loaded_from_summary(tmp_path):
    catalog_path = tmp_path / "dewey_knowledge_index.json"
    _write_catalog(
        catalog_path,
        [{"title": "Robotron: 2084", "platform": "Arcade", "imageCount": 4, "videoCount": 1}],
    )

    stats = DeweyKnowledgeStore(catalog_path).get_collection_stats()

    assert stats.total_games == 1
    assert stats.total_images == 4
    assert stats.total_videos == 1
    assert stats.top_platforms[0]["name"] == "Arcade"
    assert stats.top_genres[0]["name"] == "Shooter"


def test_search_disambiguates_duplicate_titles_by_developer_and_year(tmp_path):
    catalog_path = tmp_path / "dewey_knowledge_index.json"
    _write_catalog(
        catalog_path,
        [
            {
                "title": "Avengers",
                "platform": "Arcade",
                "developer": "Data East",
                "publisher": "Data East",
                "releaseYear": "1987",
                "notes": "Data East arcade shooter.",
                "flags": {"HasCabinet": True},
            },
            {
                "title": "Captain America and the Avengers",
                "platform": "Arcade",
                "developer": "Data East",
                "publisher": "Data East",
                "releaseYear": "1991",
                "notes": "Marvel beat-em-up cabinet.",
                "flags": {"HasCabinet": True, "HasControlPanel": True},
            },
        ],
    )
    store = DeweyKnowledgeStore(catalog_path)

    hits = store.search("Avengers Data East 1987", top_k=2)

    assert hits
    assert hits[0].title == "Avengers"
    assert hits[0].developer == "Data East"
    assert hits[0].release_year == "1987"


def test_invalid_or_missing_catalog_is_not_ready(tmp_path):
    missing_store = DeweyKnowledgeStore(tmp_path / "missing")
    assert missing_store.is_ready() is False
    assert missing_store.search("Galaga") == []

    bad_catalog = tmp_path / "bad" / "dewey_knowledge_index.json"
    _write_catalog(
        bad_catalog,
        [{"title": "Galaga", "platform": "Arcade"}],
        summary={"totalGames": 999},
    )
    bad_store = DeweyKnowledgeStore(bad_catalog)

    assert bad_store.is_ready() is False
    assert bad_store.game_count() == 0
