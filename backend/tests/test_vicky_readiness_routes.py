from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import vicky


def _client(tmp_path: Path) -> TestClient:
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.include_router(vicky.router, prefix="/vicky")
    return TestClient(app)


def _headers():
    return {
        "x-scope": "state",
        "x-device-id": "cabinet-1",
        "x-panel": "vicky",
        "x-turn-mode": "voice",
    }


def test_vicky_readiness_route_returns_read_only_verdict(tmp_path):
    response = _client(tmp_path).get("/vicky/readiness", headers=_headers())

    assert response.status_code == 200
    payload = response.json()
    assert payload["owner_panel"] == "Vicky"
    assert payload["status"] in {"ready", "degraded", "blocked"}
    assert "evidence" in payload
    assert "next_action" in payload


def test_vicky_diagnose_route_accepts_browser_context_and_returns_one_action(tmp_path):
    response = _client(tmp_path).post(
        "/vicky/diagnose",
        headers=_headers(),
        json={"context": {"speech": {"websocketConnected": False}}},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "blocked"
    assert payload["issue"]["id"] == "voice.stt"
    assert payload["owner_panel"] == "Vicky"
    assert payload["next_action"] == "Refresh the Vicky voice connection or restart the gateway speech socket."


def test_vicky_readiness_requires_state_scope(tmp_path):
    headers = _headers()
    headers["x-scope"] = "config"

    response = _client(tmp_path).get("/vicky/readiness", headers=headers)

    assert response.status_code == 400
