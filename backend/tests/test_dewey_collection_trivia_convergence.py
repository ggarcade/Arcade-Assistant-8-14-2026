from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import dewey, dewey_chat
from backend.services.dewey import trivia_generator


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(dewey.router)
    app.include_router(dewey_chat.router)
    return TestClient(app)


def _generated_questions():
    return [
        {
            "question": "Which game is a fighting classic?",
            "choices": ["Robotron", "Street Fighter II", "Pac-Man", "Galaga"],
            "correct_answer": "Street Fighter II",
            "difficulty": "easy",
            "game_title": "Street Fighter II",
        },
        {
            "question": "Which title uses twin-stick shooting?",
            "options": ["Pac-Man", "Galaga", "Robotron", "Q*bert"],
            "answer": "C",
            "difficulty": "medium",
            "game_title": "Robotron",
        },
    ]


def test_get_and_post_collection_trivia_share_generated_question_source(monkeypatch):
    games = [
        {"title": "Street Fighter II", "platform": "Arcade"},
        {"title": "Robotron", "platform": "Arcade"},
    ]

    monkeypatch.setattr(dewey, "get_collection_sample", lambda count: games)
    monkeypatch.setattr(dewey_chat, "_load_launchbox_games", lambda: games)
    monkeypatch.setattr(dewey, "generate_collection_trivia", lambda games_arg, count: _generated_questions())
    monkeypatch.setattr(dewey_chat, "generate_collection_trivia", lambda games_arg, count: _generated_questions())

    client = _client()
    get_payload = client.get(
        "/api/local/dewey/trivia/collection-questions?limit=2",
        headers={"x-scope": "state"},
    ).json()
    post_payload = client.post(
        "/api/local/dewey/trivia/collection",
        headers={"x-scope": "state"},
        json={"count": 2},
    ).json()

    assert get_payload["questions"] == post_payload["questions"]
    assert post_payload["source"] == "launchbox_ai"
    assert get_payload["questions"][1]["correct_index"] == 2


def test_collection_post_keeps_static_fallback_when_generation_fails(monkeypatch):
    monkeypatch.setattr(dewey_chat, "_load_launchbox_games", lambda: [{"title": "Robotron"}])

    def fail_generation(games_arg, count):
        raise RuntimeError("AI unavailable")

    monkeypatch.setattr(dewey_chat, "generate_collection_trivia", fail_generation)
    monkeypatch.setattr(
        dewey_chat,
        "_load_static_collection_questions",
        lambda count: [
            {
                "id": "static_001",
                "category": ["collection"],
                "difficulty": "easy",
                "question": "Fallback?",
                "choices": ["A", "B", "C", "D"],
                "correct_index": 0,
                "metadata": {"generated": False},
            }
        ],
    )

    response = _client().post(
        "/api/local/dewey/trivia/collection",
        headers={"x-scope": "state"},
        json={"count": 1},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["source"] == "static_fallback"
    assert payload["questions"][0]["id"] == "static_001"


def test_trivia_expiry_remains_thirty_days_under_cadence():
    assert trivia_generator.TRIVIA_EXPIRY_DAYS == 30
