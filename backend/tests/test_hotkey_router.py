from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import hotkey
from backend.services import hotkey_manager as hotkey_manager_module


class _FakeHotkeyManager:
    """Minimal hotkey manager used to avoid real keyboard hooks in tests."""

    hotkey = "\\"
    is_active = True

    def register_callback(self, _callback: Any) -> None:
        """Accept a callback registration without side effects."""

    async def start(self) -> None:
        """Start no real keyboard listener."""

    def stop(self) -> None:
        """Stop no real keyboard listener."""


class _FakeWebSocket:
    """Small async WebSocket double that can simulate send failures."""

    def __init__(self, *, fail_send: bool = False) -> None:
        self.fail_send = fail_send
        self.sent_payloads: list[str] = []

    async def send_text(self, payload: str) -> None:
        """Record sent payloads or raise to mimic a dead connection."""
        if self.fail_send:
            raise RuntimeError("socket closed")
        self.sent_payloads.append(payload)


@pytest.fixture(autouse=True)
def _reset_hotkey_state(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reset mutable hotkey router globals before every test."""
    hotkey.active_connections.clear()
    hotkey._last_overlay_boot_ms = 0
    hotkey._hotkey_event_count = 0
    hotkey._last_hotkey_event_at = ""
    hotkey._last_overlay_boot_note = ""
    hotkey._last_overlay_boot_at = ""
    hotkey._last_overlay_boot_success = False
    hotkey._last_block_reason = ""
    monkeypatch.delenv("HOTKEY_ENFORCE_ACTIVITY_GUARD", raising=False)
    monkeypatch.setattr(hotkey, "get_hotkey_manager", lambda: _FakeHotkeyManager())
    monkeypatch.setattr(hotkey, "_ensure_dewey_overlay_sidecar", lambda: (False, "test disabled"))


def _client() -> TestClient:
    """Create a FastAPI test client with only the hotkey router mounted."""
    app = FastAPI()
    app.include_router(hotkey.router)
    return TestClient(app)


def test_health_endpoint_returns_expected_fields() -> None:
    """GET /health returns the existing health contract fields."""
    response = _client().get("/api/hotkey/health")

    assert response.status_code == 200
    payload = response.json()
    for field_name in ("enabled", "key", "ws_clients", "event_count", "status"):
        assert field_name in payload
    assert payload["enabled"] is True
    assert payload["key"] == "\\"
    assert payload["ws_clients"] == 0
    assert payload["status"] == "active"


def test_trigger_endpoint_fires_event() -> None:
    """POST /trigger broadcasts a diagnostic event and reports success."""
    response = _client().post("/api/hotkey/trigger")

    assert response.status_code == 200
    payload = response.json()
    assert payload["trigger_broadcasted"] is True
    assert payload["event_count"] == 1
    assert payload["last_overlay_boot_note"] == "test disabled"


async def test_broadcast_with_zero_connections() -> None:
    """Broadcasting with no connected WebSockets completes cleanly."""
    result = await hotkey._emit_hotkey_event(apply_activity_guard=False)

    assert result is True
    assert hotkey.active_connections == []
    assert hotkey._hotkey_event_count == 1


async def test_dead_connection_pruned_on_broadcast() -> None:
    """A WebSocket that fails during broadcast is removed from active clients."""
    live_connection = _FakeWebSocket()
    dead_connection = _FakeWebSocket(fail_send=True)
    hotkey.active_connections.extend([live_connection, dead_connection])

    result = await hotkey._emit_hotkey_event(apply_activity_guard=False)

    assert result is True
    assert hotkey.active_connections == [live_connection]
    assert len(live_connection.sent_payloads) == 1
    event = json.loads(live_connection.sent_payloads[0])
    assert event["type"] == "hotkey_pressed"
    assert event["key"] == "\\"


def test_prune_endpoint_removes_dead() -> None:
    """GET /prune sends ping probes and removes dead WebSocket clients."""
    live_connection = _FakeWebSocket()
    dead_connection = _FakeWebSocket(fail_send=True)
    hotkey.active_connections.extend([live_connection, dead_connection])

    response = _client().get("/api/hotkey/prune")

    assert response.status_code == 200
    assert response.json() == {"initial": 2, "pruned": 1, "remaining": 1}
    assert hotkey.active_connections == [live_connection]
    assert live_connection.sent_payloads == ['{"type":"ping"}']


def test_guard_disabled_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """The activity guard remains disabled unless the environment flag is set."""
    monkeypatch.delenv("HOTKEY_ENFORCE_ACTIVITY_GUARD", raising=False)

    assert hotkey._guard_enabled() is False


def test_hotkey_manager_defaults_to_backslash_not_f9(monkeypatch: pytest.MonkeyPatch) -> None:
    """SUMMON-2 R2 default returns F9 to emulators unless an operator overrides it."""
    monkeypatch.delenv("HOTKEY_OVERLAY", raising=False)

    manager = hotkey_manager_module.HotkeyManager()

    assert manager.hotkey == "\\"
    assert manager.hotkey != "f9"


def test_hotkey_manager_env_override_still_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    """The existing HOTKEY_OVERLAY knob remains the explicit operator override."""
    monkeypatch.setenv("HOTKEY_OVERLAY", "F10")

    manager = hotkey_manager_module.HotkeyManager()

    assert manager.hotkey == "f10"


async def test_hotkey_manager_start_registers_default_backslash(monkeypatch: pytest.MonkeyPatch) -> None:
    """The default listener registers backslash with keyboard, not F9."""
    captured: dict[str, Any] = {}

    def fake_on_release_key(key: str, callback: Any, *, suppress: bool) -> None:
        captured["key"] = key
        captured["callback"] = callback
        captured["suppress"] = suppress

    monkeypatch.delenv("HOTKEY_OVERLAY", raising=False)
    monkeypatch.setenv("HOTKEY_TRIGGER", "release")
    monkeypatch.setenv("HOTKEY_METHOD", "keyevent")
    monkeypatch.setattr(hotkey_manager_module.keyboard, "on_release_key", fake_on_release_key)

    manager = hotkey_manager_module.HotkeyManager()
    await manager.start()

    assert captured["key"] == "\\"
    assert captured["key"] != "f9"
    assert captured["suppress"] is False
