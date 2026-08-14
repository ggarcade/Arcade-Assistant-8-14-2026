from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import hiscore, scorekeeper, tournament_router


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


def test_scorekeeper_cold_read_builds_in_memory_without_writing_cache(tmp_path):
    scores_file = scorekeeper.get_scores_file(tmp_path)
    scores_file.parent.mkdir(parents=True, exist_ok=True)
    scores_file.write_text(
        '{"game":"Pac-Man","game_id":"pacman","player":"AAA","score":12345}\n',
        encoding="utf-8",
    )

    app = FastAPI()
    app.state.drive_root = tmp_path
    app.include_router(scorekeeper.router)
    response = TestClient(app).get("/by-game")

    assert response.status_code == 200
    assert response.json()["games"][0]["game_id"] == "pacman"
    assert not scorekeeper.get_high_scores_index_file(tmp_path).exists()


def test_scorekeeper_launch_events_fail_closed_before_service_access():
    client = _client_with_router(scorekeeper.router)
    events = (
        ("/events/launch-start", {"game_id": "pacman", "game_title": "Pac-Man", "platform": "MAME"}),
        ("/events/launch-end", {"game_id": "pacman", "duration_seconds": 60}),
    )

    for path, payload in events:
        assert client.post(path, json=payload).status_code == 400
        assert client.post(path, headers={"x-scope": "local"}, json=payload).status_code == 400
        voice = client.post(
            path,
            headers={
                "x-scope": "state",
                "x-panel": "launchbox",
                "x-turn-mode": "voice",
                "x-aa-system-origin": "launchbox-scores",
            },
            json=payload,
        )
        assert voice.status_code == 403
        assert "Voice mode cannot perform" in voice.json()["detail"]
        chat = client.post(
            path,
            headers={
                "x-scope": "state",
                "x-panel": "launchbox",
                "x-turn-mode": "chat",
                "x-aa-system-origin": "launchbox-scores",
            },
            json=payload,
        )
        assert chat.status_code == 403
        assert chat.json()["detail"] == "Launch events require system turn mode"
        wrong_panel = client.post(
            path,
            headers={
                "x-scope": "state",
                "x-panel": "scorekeeper",
                "x-turn-mode": "system",
                "x-aa-system-origin": "launchbox-scores",
            },
            json=payload,
        )
        assert wrong_panel.status_code == 403
        assert "LaunchBox, RetroFE, or Pegasus" in wrong_panel.json()["detail"]
        missing_origin = client.post(
            path,
            headers={"x-scope": "state", "x-panel": "launchbox", "x-turn-mode": "system"},
            json=payload,
        )
        assert missing_origin.status_code == 403
        assert missing_origin.json()["detail"] == "Launch event system origin is missing or invalid"


def test_scorekeeper_launch_events_preserve_response_contract(monkeypatch, tmp_path):
    class TrackingService:
        def record_launch(self, event):
            self.launch = event

        def close_session(self, *, game_id):
            return {"game_id": game_id, "title": "Pac-Man", "platform": "MAME"}

    tracking_service = TrackingService()
    runtime_updates = []
    monkeypatch.setattr(scorekeeper, "_is_tracking_opted_in", lambda _root: False)
    monkeypatch.setattr(scorekeeper, "get_active_player", lambda: "Dad")
    monkeypatch.setattr(scorekeeper, "get_score_tracking_service", lambda _root: tracking_service)
    monkeypatch.setattr(scorekeeper, "update_runtime_state", lambda state, _root: runtime_updates.append(state))

    app = FastAPI()
    app.state.drive_root = tmp_path
    app.include_router(scorekeeper.router)
    client = TestClient(app)
    headers = {
        "x-scope": "state",
        "x-panel": "launchbox",
        "x-turn-mode": "system",
        "x-aa-system-origin": "launchbox-scores",
    }

    start = client.post(
        "/events/launch-start",
        headers=headers,
        json={"game_id": "pacman", "game_title": "Pac-Man", "platform": "MAME"},
    )
    end = client.post(
        "/events/launch-end",
        headers=headers,
        json={"game_id": "pacman", "duration_seconds": 60},
    )

    assert start.status_code == 200
    assert start.json() == {
        "status": "skipped",
        "player": "Dad",
        "game_id": "pacman",
        "reason": "tracking_not_opted_in",
    }
    assert end.status_code == 200
    assert end.json() == {
        "status": "skipped",
        "player": "Dad",
        "game_id": "pacman",
        "duration_seconds": 60,
        "reason": "tracking_not_opted_in",
    }
    assert tracking_service.launch.source == "launchbox"
    assert [state["mode"] for state in runtime_updates] == ["in_game", "idle"]


def test_static_current_tendencies_route_precedes_player_route(monkeypatch, tmp_path):
    class TendencyService:
        def __init__(self, _root):
            pass

        def load_tendencies(self, player_name):
            return {"loaded_for": player_name}

    monkeypatch.setattr(scorekeeper, "PlayerTendencyService", TendencyService)
    monkeypatch.setattr(scorekeeper, "get_active_player", lambda: "Dad")
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.include_router(scorekeeper.router)
    client = TestClient(app)

    assert client.get("/tendencies/current").json() == {
        "player": "Dad",
        "tendencies": {"loaded_for": "Dad"},
    }
    assert client.get("/tendencies/Alice").json() == {"loaded_for": "Alice"}


def test_launchbox_score_gateway_preserves_provenance_for_system_events():
    source = (
        Path(__file__).resolve().parents[2] / "gateway" / "routes" / "launchboxScores.js"
    ).read_text(encoding="utf-8")

    assert "inboundTurnMode !== 'system'" in source
    assert "'x-turn-mode': systemEvent ? 'system'" in source
    assert "'x-scope': systemEvent ? 'state'" in source
    assert "'x-aa-system-origin': 'launchbox-scores'" in source
    assert source.count("{ systemEvent: true }") == 2
