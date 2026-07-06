from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import profile as profile_router


def _client(tmp_path):
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {
        "sanctioned_paths": [
            ".aa/state/profile",
            ".aa/logs",
            ".aa/backups",
        ]
    }
    app.state.backup_on_write = False
    app.include_router(profile_router.router, prefix="/api/local")
    return TestClient(app)


def _payload():
    return {
        "user_id": "dad",
        "display_name": "Dad",
        "initials": "DAD",
        "player_position": "P1",
        "players": [{"user": "Dad", "controller": "Joystick 1"}],
        "consent": {
            "accepted": True,
            "consentVersion": "2.0",
            "scopes": ["activity_tracking"],
        },
    }


def test_save_and_broadcast_requires_state_scope(tmp_path):
    client = _client(tmp_path)
    response = client.post("/api/local/profile/save-and-broadcast", json=_payload())
    assert response.status_code == 400


def test_save_and_broadcast_rejects_voice_origin(tmp_path):
    client = _client(tmp_path)
    response = client.post(
        "/api/local/profile/save-and-broadcast",
        json=_payload(),
        headers={"x-scope": "state", "x-turn-mode": "voice"},
    )
    assert response.status_code == 403
    assert "voice cannot" in response.text.lower() or "blocked" in response.text.lower()


def test_save_and_broadcast_writes_active_actor_and_route_reads_it(tmp_path):
    client = _client(tmp_path)
    response = client.post(
        "/api/local/profile/save-and-broadcast",
        json=_payload(),
        headers={"x-scope": "state", "x-turn-mode": "chat", "x-device-id": "cabinet-1"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["active_actor"]["display_name"] == "Dad"
    assert body["broadcast"]["attempted"] is True

    active = client.get("/api/local/profile/active-actor")
    assert active.status_code == 200
    assert active.json()["active_actor"]["profile_id"] == "dad"


def test_legacy_profile_writes_reject_voice_origin(tmp_path):
    client = _client(tmp_path)
    response = client.post(
        "/api/local/consent/apply",
        json={"accepted": True, "consentVersion": "2.0", "scopes": []},
        headers={"x-scope": "state", "x-turn-mode": "voice"},
    )
    assert response.status_code == 403
