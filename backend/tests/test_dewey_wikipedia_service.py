import json
from datetime import datetime, timedelta, timezone

from backend.services.dewey.knowledge_retriever import DeweyKnowledgeRetriever
from backend.services.dewey.knowledge_store import DeweyKnowledgeStore
from backend.services.dewey.wikipedia_service import (
    WikipediaFallbackService,
    WikipediaSummary,
)


class _FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class _FakeSession:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def get(self, *args, **kwargs):
        self.calls.append(kwargs)
        return _FakeResponse(self.payload)


class _FakeWikipediaService:
    def __init__(self):
        self.queries = []

    def lookup(self, title):
        self.queries.append(title)
        return WikipediaSummary(
            query=title,
            title="Chrono Trigger",
            page_url="https://en.wikipedia.org/wiki/Chrono_Trigger",
            summary="Chrono Trigger is a role-playing video game developed and published by Square.",
        )


def _write_catalog(path, games):
    payload = {
        "schemaVersion": 1,
        "summary": {
            "totalGames": len(games),
            "gamesWithArtwork": 0,
            "totalImages": 0,
            "totalVideos": 0,
            "totalPlatforms": 1,
        },
        "platforms": [{"name": "Arcade", "gameCount": len(games)}],
        "genres": [],
        "games": games,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_wikipedia_service_fetches_and_caches_summary(tmp_path):
    payload = {
        "query": {
            "pages": [
                {
                    "title": "Chrono Trigger",
                    "extract": "Chrono Trigger is a role-playing video game developed and published by Square.",
                    "fullurl": "https://en.wikipedia.org/wiki/Chrono_Trigger",
                    "thumbnail": {"source": "https://example.test/chrono.jpg"},
                }
            ]
        }
    }
    session = _FakeSession(payload)
    service = WikipediaFallbackService(tmp_path, session=session)

    summary = service.lookup("Chrono Trigger")

    assert summary.title == "Chrono Trigger"
    assert summary.page_url == "https://en.wikipedia.org/wiki/Chrono_Trigger"
    assert summary.thumbnail_url == "https://example.test/chrono.jpg"
    assert summary.from_cache is False
    assert len(session.calls) == 1

    cached = service.lookup("Chrono Trigger")

    assert cached.from_cache is True
    assert len(session.calls) == 1


def test_wikipedia_service_refetches_expired_cache(tmp_path):
    service = WikipediaFallbackService(tmp_path, session=_FakeSession({
        "query": {
            "pages": [
                {
                    "title": "Chrono Trigger",
                    "extract": "Fresh summary.",
                    "fullurl": "https://en.wikipedia.org/wiki/Chrono_Trigger",
                }
            ]
        }
    }))
    cache_path = service._cache_path("Chrono Trigger")
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(
        json.dumps({
            "cachedAt": (datetime.now(timezone.utc) - timedelta(days=90)).isoformat(),
            "query": "Chrono Trigger",
            "title": "Chrono Trigger",
            "pageUrl": "https://old.example.test",
            "summary": "Expired summary.",
        }),
        encoding="utf-8",
    )

    summary = service.lookup("Chrono Trigger")

    assert summary.summary == "Fresh summary."
    assert summary.from_cache is False


def test_retriever_marks_wikipedia_context_as_not_in_local_catalog(tmp_path):
    catalog_path = tmp_path / "dewey_knowledge_index.json"
    _write_catalog(catalog_path, [{"title": "Galaga", "platform": "Arcade", "notes": "Fixed shooter."}])
    retriever = DeweyKnowledgeRetriever(
        DeweyKnowledgeStore(catalog_path),
        wikipedia_service=_FakeWikipediaService(),
    )

    context = retriever.retrieve_context("Tell me about Chrono Trigger.")

    assert "DEWEY EXTERNAL KNOWLEDGE" in context
    assert 'no matching Dewey library record was found for "Chrono Trigger"' in context
    assert "not confirmed in the cabinet library" in context
    assert "Chrono Trigger is a role-playing video game" in context


def test_retriever_includes_media_available_flags_in_library_context(tmp_path):
    catalog_path = tmp_path / "dewey_knowledge_index.json"
    _write_catalog(
        catalog_path,
        [
            {
                "title": "Galaga",
                "platform": "Arcade",
                "developer": "Namco",
                "notes": "Fixed shooter.",
                "flags": {
                    "HasCabinet": True,
                    "HasControlPanel": True,
                    "HasScreenshots": True,
                    "HasBoxArt": True,
                },
                "videoCount": 1,
            }
        ],
    )
    retriever = DeweyKnowledgeRetriever(DeweyKnowledgeStore(catalog_path))

    context = retriever.retrieve_context("Tell me about Galaga.")

    assert "Media available: cabinet photos, control panel, screenshots, box art, video snap" in context


def test_retriever_does_not_use_wikipedia_when_local_catalog_matches(tmp_path):
    catalog_path = tmp_path / "dewey_knowledge_index.json"
    _write_catalog(
        catalog_path,
        [{"title": "Chrono Trigger", "platform": "Super Nintendo", "notes": "Local catalog record."}],
    )
    wiki = _FakeWikipediaService()
    retriever = DeweyKnowledgeRetriever(DeweyKnowledgeStore(catalog_path), wikipedia_service=wiki)

    context = retriever.retrieve_context("Tell me about Chrono Trigger.")

    assert "DEWEY LIBRARY KNOWLEDGE" in context
    assert "DEWEY EXTERNAL KNOWLEDGE" not in context
    assert wiki.queries == []


def test_retriever_pins_displayed_media_subject_over_bm25_ranking(tmp_path):
    catalog_path = tmp_path / "dewey_knowledge_index.json"
    _write_catalog(
        catalog_path,
        [
            {
                "title": "Star Wars Arcade",
                "platform": "Arcade",
                "developer": "Sega",
                "publisher": "Sega",
                "releaseYear": "1993",
                "notes": "Sega Model 1 Star Wars game.",
            },
            {
                "title": "Star Wars",
                "platform": "Arcade",
                "developer": "Midway",
                "publisher": "Atari",
                "releaseYear": "1983",
                "notes": "Atari vector arcade game.",
            },
            {
                "title": "Night Star",
                "platform": "Arcade",
                "releaseYear": "1983",
                "notes": "Unrelated shooter.",
            },
        ],
    )
    wiki = _FakeWikipediaService()
    retriever = DeweyKnowledgeRetriever(DeweyKnowledgeStore(catalog_path), wikipedia_service=wiki)

    context = retriever.retrieve_context(
        "Show me the arcade panel for Star Wars 1983.",
        media_evidence={
            "title": "Star Wars",
            "platform": "Arcade MAME",
            "year": "1983",
            "developer": "Midway",
            "publisher": "Atari",
            "local_media_found": True,
        },
    )

    assert context.index("GAME 1: Star Wars") < context.find("Star Wars Arcade")
    assert "Developer: Midway | Publisher: Atari | Year: 1983" in context
    assert "DEWEY EXTERNAL KNOWLEDGE" not in context
    assert wiki.queries == []


def test_retriever_suppresses_wikipedia_when_displayed_local_media_has_no_metadata_match(tmp_path):
    catalog_path = tmp_path / "dewey_knowledge_index.json"
    _write_catalog(catalog_path, [{"title": "Galaga", "platform": "Arcade", "notes": "Fixed shooter."}])
    wiki = _FakeWikipediaService()
    retriever = DeweyKnowledgeRetriever(DeweyKnowledgeStore(catalog_path), wikipedia_service=wiki)

    context = retriever.retrieve_context(
        "Tell me about Local Cabinet Only.",
        media_evidence={
            "title": "Local Cabinet Only",
            "platform": "Arcade",
            "year": "1984",
            "local_media_found": True,
        },
    )

    assert "LaunchBox media resolver found local archive media, but Dewey knowledge metadata did not match cleanly." in context
    assert "DISPLAYED MEDIA TRUTH" in context
    assert "DEWEY EXTERNAL KNOWLEDGE" not in context
    assert wiki.queries == []
