import time

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import health


def _client_with_state():
    app = FastAPI()
    app.include_router(health.router, prefix="/health")
    return app, TestClient(app)


def test_health_reports_warming_up_before_ready():
    app, client = _client_with_state()
    app.state.ready = False
    app.state.startup_status = "warming_up"
    app.state.startup_started_at = time.time() - 3
    app.state.warmup_progress = "Loading game library. This may take a few minutes on first boot."
    app.state.startup_library = {
        "loaded": False,
        "game_count": 0,
        "platform_count": 0,
        "cache_source": "loading",
        "mock_data": False,
    }
    app.state.startup_services = {"launchbox_parser": "loading"}

    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["ready"] is False
    assert payload["status"] == "warming_up"
    assert payload["startup_elapsed_s"] >= 0
    assert payload["warmup_progress"] == "Loading game library. This may take a few minutes on first boot."
    assert payload["library"] == app.state.startup_library
    assert payload["services"] == {"launchbox_parser": "loading"}


def test_health_reports_startup_error_without_500():
    app, client = _client_with_state()
    app.state.ready = False
    app.state.startup_status = "error"
    app.state.startup_error = "manifest failed"
    app.state.startup_started_at = time.time() - 5
    app.state.warmup_progress = "Backend startup needs attention."
    app.state.startup_library = {
        "loaded": False,
        "game_count": 0,
        "platform_count": 0,
        "cache_source": "unknown",
        "mock_data": False,
    }
    app.state.startup_services = {"launchbox_parser": "error"}

    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["ready"] is False
    assert payload["status"] == "error"
    assert payload["startup_error"] == "manifest failed"
    assert payload["warmup_progress"] == "Backend startup needs attention."
    assert payload["library"]["loaded"] is False
    assert payload["services"]["launchbox_parser"] == "error"


def test_health_ready_uses_lightweight_payload(monkeypatch):
    app, client = _client_with_state()
    app.state.ready = True
    app.state.warmup_progress = "All systems operational."
    app.state.startup_library = {
        "loaded": True,
        "game_count": 9845,
        "platform_count": 52,
        "cache_source": "signature_cache",
        "mock_data": False,
    }
    app.state.startup_services = {"launchbox_parser": "ready"}

    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("root /health must not run deep Doc diagnostics")

    monkeypatch.setattr(health.health_service, "collect_performance_snapshot", fail_if_called)
    monkeypatch.setattr(health.health_service, "collect_hardware", fail_if_called)
    monkeypatch.setattr(health, "_build_summary_payload", fail_if_called)

    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["ready"] is True
    assert "timestamp" in payload
    assert "hardware_status" not in payload
    assert "dependencies" not in payload
    assert payload["warmup_progress"] == "All systems operational."
    assert payload["library"]["loaded"] is True
    assert payload["library"]["game_count"] == 9845
    assert payload["services"]["launchbox_parser"] == "ready"
