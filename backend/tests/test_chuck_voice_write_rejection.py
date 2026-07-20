import os
import sys

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.routers import chuck, controller  # noqa: E402


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(controller.router, prefix="/api/local/controller")
    app.include_router(chuck.router, prefix="/api/local/chuck")
    return TestClient(app)


def _voice_config_headers() -> dict:
    return {
        "x-scope": "config",
        "x-panel": "controller-chuck",
        "x-turn-mode": "voice",
    }


@pytest.mark.parametrize(
    ("path", "payload", "expected_action"),
    [
        (
            "/api/local/controller/mapping/apply",
            {"mappings": {"p1.button1": {"pin": 1}}},
            "controller mapping apply",
        ),
        (
            "/api/local/controller/cascade/apply",
            {},
            "controller cascade apply",
        ),
        (
            "/api/local/chuck/controller-config-apply/mame",
            {"patch": {"P1_BUTTON1": "KEYCODE_A"}},
            "mame controller config apply",
        ),
        (
            "/api/local/controller/profiles/mapping-override",
            {"control_key": "p1.button3", "pin": 3},
            "controller mapping override",
        ),
        (
            "/api/local/controller/admin/golden-reset",
            {"confirm": True},
            "golden drive reset",
        ),
        (
            "/api/local/controller/mame-config/apply",
            {},
            "MAME config apply",
        ),
        (
            "/api/local/controller/mame-config/hot-swap",
            {},
            "MAME hot-swap apply",
        ),
        (
            "/api/local/controller/cabinet-bindings/apply",
            {"preview_id": "a" * 64, "confirmed": True},
            "cabinet binding reconciliation",
        ),
        (
            "/api/local/controller/natural-fit/apply",
            {"preview_id": "a" * 64, "confirmed": True},
            "Natural Fit apply",
        ),
        (
            "/api/local/controller/natural-fit/revert",
            {"scope": "all", "confirmed": True},
            "Natural Fit revert",
        ),
    ],
)
def test_voice_mode_rejects_write_routes_with_json_payload(path, payload, expected_action):
    response = _client().post(path, headers=_voice_config_headers(), json=payload)

    assert response.status_code == 403
    detail = response.json()["detail"]
    assert expected_action in detail
    assert "Switch to chat" in detail


@pytest.mark.parametrize(
    ("path", "expected_action"),
    [
        ("/api/local/controller/mapping/reset", "controller mapping reset"),
        ("/api/local/chuck/controller-config-restore/mame", "mame controller config restore"),
    ],
)
def test_voice_mode_rejects_write_routes_without_payload(path, expected_action):
    response = _client().post(path, headers=_voice_config_headers())

    assert response.status_code == 403
    detail = response.json()["detail"]
    assert expected_action in detail
    assert "Switch to chat" in detail


def test_voice_mode_rejects_delete_hot_swap():
    response = _client().delete(
        "/api/local/controller/mame-config/hot-swap",
        headers=_voice_config_headers(),
    )

    assert response.status_code == 403
    detail = response.json()["detail"]
    assert "MAME hot-swap clear" in detail
    assert "Switch to chat" in detail


def test_missing_turn_mode_header_is_not_rejected_by_the_guard():
    """Fail-open by design: with no x-turn-mode header the voice guard must NOT
    fire (it resolves to 'chat'). The request still fails for an unrelated
    reason (no app.state / payload), but it must NOT be the 403 voice rejection.
    """
    response = _client().post(
        "/api/local/controller/mame-config/apply",
        headers={"x-scope": "config", "x-panel": "controller-chuck"},
    )

    if response.status_code == 403:
        assert "Switch to chat" not in response.json().get("detail", "")
