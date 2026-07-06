from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import dewey


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(dewey.router)
    return TestClient(app)


def test_collection_questions_generates_from_launchbox_sample(monkeypatch):
    monkeypatch.setattr(
        dewey,
        "get_collection_sample",
        lambda count: [
            {"title": "Street Fighter II", "platform": "Arcade"},
            {"title": "Robotron", "platform": "Arcade"},
        ],
    )
    monkeypatch.setattr(
        dewey,
        "generate_collection_trivia",
        lambda games, count: [
            {
                "question": "Which game is a fighting classic?",
                "choices": ["Robotron", "Street Fighter II", "Pac-Man", "Galaga"],
                "correct_answer": "Street Fighter II",
                "difficulty": "easy",
                "metadata": {"game_title": "Street Fighter II"},
            },
            {
                "question": "Which title uses twin-stick shooting?",
                "options": ["Pac-Man", "Galaga", "Robotron", "Q*bert"],
                "answer": "C",
                "difficulty": "medium",
                "game_title": "Robotron",
            },
        ],
    )

    response = _client().get(
        "/api/local/dewey/trivia/collection-questions?limit=2",
        headers={"x-scope": "state"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 2
    assert payload["questions"][0]["choices"][1] == "Street Fighter II"
    assert payload["questions"][0]["correct_index"] == 1
    assert payload["questions"][1]["correct_index"] == 2
    assert payload["questions"][1]["metadata"]["game_title"] == "Robotron"


def test_collection_questions_returns_empty_when_launchbox_unavailable(monkeypatch):
    monkeypatch.setattr(dewey, "get_collection_sample", lambda count: [])

    response = _client().get(
        "/api/local/dewey/trivia/collection-questions",
        headers={"x-scope": "state"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["questions"] == []
    assert payload["count"] == 0
    assert "unavailable" in payload["note"].lower()


def test_collection_questions_generation_failure_is_empty_200(monkeypatch):
    monkeypatch.setattr(dewey, "get_collection_sample", lambda count: [{"title": "Robotron"}])

    def fail_generation(games, count):
        raise RuntimeError("AI unavailable")

    monkeypatch.setattr(dewey, "generate_collection_trivia", fail_generation)

    response = _client().get(
        "/api/local/dewey/trivia/collection-questions",
        headers={"x-scope": "state"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["questions"] == []
    assert payload["count"] == 0
    assert "failed" in payload["note"].lower()


def test_collection_questions_requires_state_scope(monkeypatch):
    monkeypatch.setattr(dewey, "get_collection_sample", lambda count: [])

    response = _client().get("/api/local/dewey/trivia/collection-questions")

    assert response.status_code == 400
