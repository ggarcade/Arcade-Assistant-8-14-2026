from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import game_lifecycle


def _client():
    game_lifecycle._reset_lifecycle_proof_for_tests()
    app = FastAPI()
    app.include_router(game_lifecycle.router)
    return TestClient(app)


def test_lifecycle_proof_start_accepts_title_payload():
    client = _client()

    response = client.post(
        "/api/game/lifecycle-proof/start",
        json={
            "game_id": "game-123",
            "title": "Street Fighter II",
            "platform": "Arcade",
            "source": "launchbox",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["recorded"]["game_id"] == "game-123"
    assert data["recorded"]["title"] == "Street Fighter II"
    assert data["plugin_lifecycle"]["start_count"] == 1
    assert data["plugin_lifecycle"]["exit_count"] == 0


def test_lifecycle_proof_exit_records_event():
    client = _client()

    response = client.post(
        "/api/game/lifecycle-proof/exit",
        json={
            "game_id": "game-123",
            "title": "Street Fighter II",
            "source": "launchbox",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["recorded"]["title"] == "Street Fighter II"
    assert data["plugin_lifecycle"]["last_exit"]["game_id"] == "game-123"
    assert data["plugin_lifecycle"]["exit_count"] == 1


def test_lifecycle_proof_status_returns_last_events_and_counts():
    client = _client()

    client.post("/api/game/lifecycle-proof/start", json={"game_name": "Pac-Man"})
    client.post("/api/game/lifecycle-proof/exit", json={"title": "Pac-Man"})
    response = client.get("/api/game/lifecycle-proof/status")

    assert response.status_code == 200
    data = response.json()
    assert data["plugin_lifecycle"]["last_start"]["title"] == "Pac-Man"
    assert data["plugin_lifecycle"]["last_exit"]["title"] == "Pac-Man"
    assert data["plugin_lifecycle"]["start_count"] == 1
    assert data["plugin_lifecycle"]["exit_count"] == 1
    assert "Proof only. Does not stop LEDBlinky." in data["notes"]


def test_lifecycle_proof_endpoints_do_not_call_blinky_game_stop(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    def fail_if_called():
        raise AssertionError("BlinkyProcessManager.get_instance should not be called")

    monkeypatch.setattr(BlinkyProcessManager, "get_instance", staticmethod(fail_if_called))
    client = _client()

    start = client.post("/api/game/lifecycle-proof/start", json={"title": "Proof Start"})
    exit_response = client.post("/api/game/lifecycle-proof/exit", json={"title": "Proof Exit"})

    assert start.status_code == 200
    assert exit_response.status_code == 200
