from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import hiscore, tournament_router


def _client_with_router(router):
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_hiscore_write_routes_require_state_scope_before_work():
    client = _client_with_router(hiscore.router)

    refresh = client.post("/api/local/hiscore/refresh")
    assert refresh.status_code == 400

    capture = client.post("/api/local/hiscore/vision/capture", json={"rom_name": "pacman"})
    assert capture.status_code == 400

    manual = client.post(
        "/api/local/hiscore/vision/manual",
        json={"rom_name": "pacman", "score": 1000, "initials": "DAD"},
    )
    assert manual.status_code == 400


def test_hiscore_write_routes_reject_voice_mode():
    client = _client_with_router(hiscore.router)
    headers = {"x-scope": "state", "x-turn-mode": "voice"}

    response = client.post("/api/local/hiscore/refresh", headers=headers)

    assert response.status_code == 403
    assert "Voice mode cannot perform" in response.json()["detail"]


def test_tournament_plugin_write_routes_require_state_scope_before_work():
    client = _client_with_router(tournament_router.router)

    set_match = client.post(
        "/api/tournament/match/set",
        json={"p1_name": "Dad", "p2_name": "Mike"},
    )
    assert set_match.status_code == 400

    clear_match = client.delete("/api/tournament/match/clear")
    assert clear_match.status_code == 400

    start_watcher = client.post("/api/tournament/watcher/start")
    assert start_watcher.status_code == 400

    stop_watcher = client.post("/api/tournament/watcher/stop")
    assert stop_watcher.status_code == 400


def test_tournament_plugin_write_routes_reject_voice_mode():
    client = _client_with_router(tournament_router.router)
    headers = {"x-scope": "state", "x-turn-mode": "voice"}

    response = client.post(
        "/api/tournament/match/set",
        headers=headers,
        json={"p1_name": "Dad", "p2_name": "Mike"},
    )

    assert response.status_code == 403
    assert "Voice mode cannot perform" in response.json()["detail"]
