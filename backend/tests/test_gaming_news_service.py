import pytest

from backend.services import gaming_news_service as news


@pytest.fixture(autouse=True)
def clean_news_cache():
    news.reset_news_cache()
    yield
    news.reset_news_cache()


def test_sanitize_summary_strips_markup_and_decodes_entities():
    raw = "<p>Robotron &amp; arcade news<br>with <strong>markup</strong>.</p>"

    assert news.sanitize_summary(raw) == "Robotron & arcade news with markup."


def test_make_article_id_is_stable_and_source_prefixed():
    first = news.make_article_id("ign", "Robotron Returns", "https://example.test/r", "2026-06-03")
    second = news.make_article_id("ign", "Robotron Returns", "https://example.test/r", "2026-06-03")

    assert first == second
    assert first.startswith("ign-")


@pytest.mark.asyncio
async def test_fetch_all_headlines_tracks_partial_source_failure(monkeypatch):
    monkeypatch.setattr(
        news,
        "RSS_FEEDS",
        {
            "ok": {"name": "OK Source", "url": "https://example.test/ok.xml"},
            "bad": {"name": "Bad Source", "url": "https://example.test/bad.xml"},
        },
    )

    async def fake_fetch_feed(source_key, feed_info, client):
        if source_key == "bad":
            return [], {
                "key": source_key,
                "name": feed_info["name"],
                "url": feed_info["url"],
                "status": "error",
                "count": 0,
                "error": "timeout",
                "fetched_at": "2026-06-03T16:00:00+00:00",
            }
        return [
            {
                "article_id": "ok-1",
                "id": "ok-1",
                "source": feed_info["name"],
                "source_key": source_key,
                "title": "A new arcade story",
                "url": "https://example.test/story",
                "published": "2026-06-03T16:00:00+00:00",
                "published_relative": "Just now",
                "summary": "Plain text.",
                "author": "",
                "categories": [],
            }
        ], {
            "key": source_key,
            "name": feed_info["name"],
            "url": feed_info["url"],
            "status": "ok",
            "count": 1,
            "error": None,
            "fetched_at": "2026-06-03T16:00:00+00:00",
        }

    monkeypatch.setattr(news, "fetch_feed", fake_fetch_feed)

    headlines = await news.fetch_all_headlines(force_refresh=True)
    source_health = news.get_source_health()

    assert [headline["article_id"] for headline in headlines] == ["ok-1"]
    assert source_health["ok"]["status"] == "ok"
    assert source_health["bad"]["status"] == "error"
    assert source_health["bad"]["error"] == "timeout"


def test_filter_headlines_searches_title_and_summary():
    headlines = [
        {"title": "Robotron returns", "summary": "Williams arcade context", "source_key": "one"},
        {"title": "Console patch", "summary": "No cabinet angle", "source_key": "two"},
    ]

    filtered = news.filter_headlines(headlines, search="williams")

    assert filtered == [headlines[0]]
