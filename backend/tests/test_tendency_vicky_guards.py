import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import tendencies
from backend.services.tendency_service import TendencyService


def test_tendency_service_migrates_legacy_vicky_profile_path(tmp_path):
    legacy = tmp_path / ".aa" / "state" / "voice" / "profiles" / "dad" / "tendencies.json"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text(
        json.dumps({
            "favorite_game": "Robotron",
            "total_sessions": 3,
        }),
        encoding="utf-8",
    )

    service = TendencyService(tmp_path / "Arcade Assistant" / "profiles")
    data = service.load("dad")

    assert data["preferences"]["favorite_games"] == ["Robotron"]
    assert data["stats"]["total_sessions"] == 3
    assert data["meta"]["migrated_from"] == str(legacy)
    assert (tmp_path / "Arcade Assistant" / "profiles" / "dad" / "tendencies.json").exists()


def test_tendency_write_routes_require_scope_and_reject_voice(tmp_path, monkeypatch):
    service = TendencyService(tmp_path / "Arcade Assistant" / "profiles")
    monkeypatch.setattr(tendencies, "get_tendency_service", lambda: service)

    app = FastAPI()
    app.include_router(tendencies.router)
    client = TestClient(app)

    payload = {"favorite_genres": ["Fighting"]}
    missing_scope = client.put("/api/local/tendencies/profile/dad/preferences", json=payload)
    assert missing_scope.status_code == 400

    voice = client.put(
        "/api/local/tendencies/profile/dad/preferences",
        json=payload,
        headers={"x-scope": "state", "x-turn-mode": "voice"},
    )
    assert voice.status_code == 403

    chat = client.put(
        "/api/local/tendencies/profile/dad/preferences",
        json=payload,
        headers={"x-scope": "state", "x-turn-mode": "chat"},
    )
    assert chat.status_code == 200
