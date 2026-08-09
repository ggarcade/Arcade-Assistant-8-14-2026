"""Tests for the Fleet Command Agent.

These tests exercise config validation, handler behavior, HTTP client safety,
and supervisor restart logic without requiring a live Fleet Console backend.
"""

from __future__ import annotations

import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import pytest

from fleet.agent import run_supervised
from fleet.client import FleetApiClient
from fleet.config import load_config
from fleet.handlers import HandlerContext, dispatch_command, handle_ping, handle_sync_config
from fleet.models import AgentConfig, EffectivePanelConfig, FleetCommand


def _config(tmp_path: Path) -> AgentConfig:
    """Create a minimal valid config because most tests do not need real env files."""
    device_id_path = tmp_path / ".aa" / "device_id.txt"
    device_id_path.parent.mkdir(parents=True, exist_ok=True)
    device_id_path.write_text("cabinet-test\n", encoding="utf-8")
    return AgentConfig(
        supabase_url="https://example.supabase.co",
        device_id_path=device_id_path,
        log_file_path=tmp_path / "logs" / "fleet_agent.log",
        project_root=tmp_path,
        drive_root=tmp_path,
        poll_interval_seconds=1,
        supervisor_cooldown_seconds=1,
        supervisor_max_restarts=1,
    )


def _command(command_type: str, payload: dict[str, Any] | None = None) -> FleetCommand:
    """Build a Fleet command object so handler tests stay focused on behavior."""
    return FleetCommand(
        id=f"cmd-{command_type}",
        cabinet_id="cabinet-test",
        command_type=command_type,
        payload=payload or {},
        status="pending",
        created_at="2026-06-08T20:00:00Z",
    )


class _PanelConfigClient:
    """Fake client used to prove SYNC_CONFIG writes the merged payload."""

    def get_effective_panel_config(self, cabinet_id: str) -> EffectivePanelConfig:
        """Return deterministic panel config because no live backend is needed."""
        return EffectivePanelConfig(
            cabinet_id=cabinet_id,
            generated_at="2026-06-08T20:00:00Z",
            panels={"dewey": {"provider": "gemini", "model": "gemini-2.5-flash"}},
            defaults_count=1,
            overrides_count=0,
        )


def test_load_config_no_longer_requires_fleet_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The scoped-token agent starts without FLEET_API_URL / FLEET_API_KEY."""
    monkeypatch.delenv("FLEET_API_URL", raising=False)
    monkeypatch.delenv("FLEET_API_KEY", raising=False)
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    loaded_config = load_config(tmp_path)
    assert loaded_config.supabase_url == "https://example.supabase.co"


def test_load_config_parses_env_values(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify config values come from environment variables and resolve local paths."""
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co/")
    monkeypatch.setenv("AA_DEVICE_ID_PATH", ".aa/device_id.txt")
    monkeypatch.setenv("FLEET_POLL_INTERVAL", "12")
    loaded_config = load_config(tmp_path)
    assert loaded_config.supabase_url == "https://example.supabase.co"
    assert loaded_config.poll_interval_seconds == 12
    assert loaded_config.device_id_path == tmp_path / ".aa" / "device_id.txt"


def test_client_poll_commands_handles_connection_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify Fleet API outages are logged and do not crash command polling."""
    config = _config(tmp_path)
    client = FleetApiClient(config)

    import backend.services.supabase_proxy_auth as proxy_auth

    monkeypatch.setattr(
        proxy_auth,
        "build_supabase_proxy_headers",
        lambda extra=None: {"apikey": "k", "x-device-id": "d", "x-device-token": "t", **(extra or {})},
    )

    def failing_post(*_args: Any, **_kwargs: Any) -> httpx.Response:
        """Raise a connection error because the client should retry then return safely."""
        raise httpx.ConnectError("network unavailable")

    monkeypatch.setattr(httpx, "post", failing_post)
    caplog.set_level(logging.WARNING)
    assert client.poll_commands("cabinet-test") == []
    assert "cabinet-commands unreachable" in caplog.text


def test_ping_returns_system_info(tmp_path: Path) -> None:
    """Verify PING produces the visible proof-of-life fields Fleet Console shows Greg."""
    config = _config(tmp_path)
    context = HandlerContext(
        config=config,
        client=FleetApiClient(config),
        agent_started_at=datetime.now(timezone.utc),
    )
    result = handle_ping(_command("PING"), context)
    assert result.status == "completed"
    assert "uptime_seconds" in result.result
    assert "python_version" in result.result
    assert "disk_free_gb" in result.result


def test_unknown_command_fails_with_plain_error(tmp_path: Path) -> None:
    """Verify unsupported commands produce a human-readable Fleet Console result."""
    config = _config(tmp_path)
    context = HandlerContext(
        config=config,
        client=FleetApiClient(config),
        agent_started_at=datetime.now(timezone.utc),
    )
    result = dispatch_command(_command("NOT_A_COMMAND"), context)
    assert result.status == "failed"
    assert result.result == {"error": "Unknown command type: NOT_A_COMMAND"}


def test_sync_config_writes_panel_config(tmp_path: Path) -> None:
    """Verify SYNC_CONFIG writes ``.aa/panel_config.json`` on the cabinet side."""
    config = _config(tmp_path)
    context = HandlerContext(
        config=config,
        client=_PanelConfigClient(),  # type: ignore[arg-type]
        agent_started_at=datetime.now(timezone.utc),
    )
    result = handle_sync_config(_command("SYNC_CONFIG"), context)
    output_path = tmp_path / ".aa" / "panel_config.json"
    assert result.status == "completed"
    assert output_path.exists()
    assert "dewey" in output_path.read_text(encoding="utf-8")


def test_supervisor_restarts_after_runtime_crash(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify the process-level supervisor restarts once after a daemon crash."""
    config = _config(tmp_path)
    call_count = {"polling_loop": 0}

    def fake_load_config(_project_root: Path) -> AgentConfig:
        """Return a test config so the supervisor does not read the real environment."""
        return config

    def fake_configure_logging(_log_file_path: Path) -> None:
        """Skip file logging because the test only cares about supervisor behavior."""
        return None

    def fake_read_device_id(_device_id_path: Path) -> str:
        """Return a deterministic cabinet id for the supervised loop."""
        return "cabinet-test"

    def fake_install_shutdown_handlers(_shutdown_event: threading.Event) -> None:
        """Avoid mutating process signal handlers during tests."""
        return None

    def fake_run_polling_loop(
        _config: AgentConfig,
        _client: FleetApiClient,
        _cabinet_id: str,
        _shutdown_event: threading.Event,
    ) -> None:
        """Crash once, then return normally so the supervisor proves restart behavior."""
        call_count["polling_loop"] += 1
        if call_count["polling_loop"] == 1:
            raise RuntimeError("simulated crash")

    import fleet.agent as fleet_agent

    monkeypatch.setattr(fleet_agent, "load_config", fake_load_config)
    monkeypatch.setattr(fleet_agent, "configure_logging", fake_configure_logging)
    monkeypatch.setattr(fleet_agent, "read_device_id", fake_read_device_id)
    monkeypatch.setattr(fleet_agent, "install_shutdown_handlers", fake_install_shutdown_handlers)
    monkeypatch.setattr(fleet_agent, "run_polling_loop", fake_run_polling_loop)
    assert run_supervised() == 0
    assert call_count["polling_loop"] == 2
