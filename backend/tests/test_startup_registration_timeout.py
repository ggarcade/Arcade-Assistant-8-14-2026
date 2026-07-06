import asyncio
from types import SimpleNamespace
from typing import Any, Dict, List

import pytest


def _fake_app() -> SimpleNamespace:
    """Build the minimal FastAPI-like app object used by startup helpers."""
    return SimpleNamespace(state=SimpleNamespace())


def _fake_structured_logger(events: List[Dict[str, Any]]) -> SimpleNamespace:
    """Capture structlog events without depending on logging configuration."""
    def record_error(event: str, **fields: Any) -> None:
        """Record an error-level structured startup event."""
        events.append({"level": "error", "event": event, "fields": fields})

    def record_warning(event: str, **fields: Any) -> None:
        """Record a warning-level structured startup event."""
        events.append({"level": "warning", "event": event, "fields": fields})

    def record_info(event: str, **fields: Any) -> None:
        """Record an info-level structured startup event."""
        events.append({"level": "info", "event": event, "fields": fields})

    return SimpleNamespace(error=record_error, warning=record_warning, info=record_info)


@pytest.mark.asyncio
async def test_registration_timeout_records_warning_and_starts_heartbeat(monkeypatch: pytest.MonkeyPatch) -> None:
    """A hung Supabase registration must not block startup past the timeout."""
    from backend import app as app_module
    from backend.services import cabinet_registration, heartbeat

    app = _fake_app()
    events: List[Dict[str, Any]] = []
    heartbeat_marker = object()

    async def hanging_registration() -> Dict[str, Any]:
        """Simulate a Supabase call that never finishes before the timeout."""
        await asyncio.sleep(1)
        return {"success": True}

    def fake_start_heartbeat_task() -> object:
        """Return a sentinel heartbeat task after registration degrades."""
        return heartbeat_marker

    monkeypatch.setattr(app_module, "CABINET_REGISTRATION_TIMEOUT_SECONDS", 0.01)
    monkeypatch.setattr(app_module, "structured_startup_logger", _fake_structured_logger(events))
    monkeypatch.setattr(cabinet_registration, "register_cabinet_async", hanging_registration)
    monkeypatch.setattr(heartbeat, "start_heartbeat_task", fake_start_heartbeat_task)

    await app_module._start_cabinet_registration_and_heartbeat(app)

    assert app.state._hb_task is heartbeat_marker
    assert app.state.startup_warnings == [
        {
            "component": "cabinet_registration",
            "message": "Cabinet registration timed out. The cabinet will retry on the next heartbeat.",
            "severity": "warning",
        }
    ]
    assert events[0]["level"] == "error"
    assert events[0]["event"] == "cabinet_registration_timeout"
    assert events[0]["fields"]["action"] == "registration_skipped_startup_continues"


@pytest.mark.asyncio
async def test_registration_degraded_result_records_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    """A success=False registration result is degraded, not fatal."""
    from backend import app as app_module
    from backend.services import cabinet_registration, heartbeat

    app = _fake_app()
    events: List[Dict[str, Any]] = []
    heartbeat_marker = object()

    async def skipped_registration() -> Dict[str, Any]:
        """Simulate a completed registration call that reports degradation."""
        return {"success": False, "error": "Supabase unavailable", "status": "check_failed"}

    def fake_start_heartbeat_task() -> object:
        """Return a sentinel heartbeat task after degraded registration."""
        return heartbeat_marker

    monkeypatch.setattr(app_module, "structured_startup_logger", _fake_structured_logger(events))
    monkeypatch.setattr(cabinet_registration, "register_cabinet_async", skipped_registration)
    monkeypatch.setattr(heartbeat, "start_heartbeat_task", fake_start_heartbeat_task)

    await app_module._start_cabinet_registration_and_heartbeat(app)

    assert app.state._hb_task is heartbeat_marker
    assert app.state.startup_warnings == [
        {
            "component": "cabinet_registration",
            "message": "Cabinet registration did not complete. The cabinet will retry on the next heartbeat.",
            "severity": "warning",
        }
    ]
    assert events[0]["level"] == "warning"
    assert events[0]["event"] == "cabinet_registration_degraded"
    assert events[0]["fields"]["status"] == "check_failed"
