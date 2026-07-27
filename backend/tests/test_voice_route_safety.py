from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import voice, voice_advanced


def test_voice_lighting_route_requires_state_scope_before_hardware_service():
    app = FastAPI()
    app.include_router(voice.router, prefix="/api")

    response = TestClient(app).post(
        "/api/voice/lighting-command",
        json={"transcript": "make player one red"},
    )

    assert response.status_code == 400
    assert "x-scope" in response.json()["detail"]


def test_advanced_voice_lighting_requires_state_scope_before_pipeline(monkeypatch):
    calls = {"pipeline": 0, "arbiter": 0}

    async def fail_if_pipeline_is_resolved():
        calls["pipeline"] += 1
        raise AssertionError("advanced voice pipeline must not resolve before scope validation")

    def fail_if_arbiter_is_resolved():
        calls["arbiter"] += 1
        raise AssertionError("LED arbiter must not resolve before scope validation")

    monkeypatch.setattr(voice_advanced, "get_parsing_pipeline", fail_if_pipeline_is_resolved)
    monkeypatch.setattr(voice_advanced, "get_led_arbiter", fail_if_arbiter_is_resolved)

    app = FastAPI()
    app.include_router(voice_advanced.router, prefix="/api")

    response = TestClient(app).post(
        "/api/voice/lighting-command-advanced",
        json={"transcript": "make player one red"},
    )

    assert response.status_code == 400
    assert "x-scope" in response.json()["detail"]
    assert calls["pipeline"] == 0
    assert calls["arbiter"] == 0
