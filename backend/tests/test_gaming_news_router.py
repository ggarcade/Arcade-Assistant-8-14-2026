from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import gaming_news


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(gaming_news.router, prefix="/api/local/news")
    return TestClient(app)


def test_refresh_requires_state_scope():
    response = _client().post("/api/local/news/refresh")

    assert response.status_code == 400
    assert "x-scope" in response.json()["detail"]


def test_refresh_returns_source_health_with_state_scope(monkeypatch):
    async def fake_refresh():
        return [{"article_id": "story-1"}]

    monkeypatch.setattr(gaming_news, "refresh_headlines_cache", fake_refresh)
    monkeypatch.setattr(
        gaming_news,
        "get_cache_metadata",
        lambda: {"cache_timestamp": "2026-06-03T16:00:00+00:00"},
    )
    monkeypatch.setattr(
        gaming_news,
        "get_source_health",
        lambda: {"ign": {"status": "ok", "count": 1}},
    )

    response = _client().post("/api/local/news/refresh", headers={"x-scope": "state"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["headlines_count"] == 1
    assert payload["source_health"]["ign"]["status"] == "ok"
