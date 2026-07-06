import asyncio
import logging
import threading
from types import SimpleNamespace

import pytest


def _fake_app():
    return SimpleNamespace(state=SimpleNamespace())


def _patch_deferred_startup_dependencies(monkeypatch, app_module) -> None:
    monkeypatch.setenv("AA_DEFERRED_STARTUP_DELAY_SECONDS", "0")

    async def async_noop(*_args, **_kwargs):
        return None

    def sync_noop(*_args, **_kwargs):
        return None

    monkeypatch.setattr(app_module, "_initialize_scorekeeper_services", async_noop)
    monkeypatch.setattr(app_module, "_load_launchbox_library_for_startup", async_noop)
    monkeypatch.setattr(app_module, "_start_blinky_resolver_task", sync_noop)
    monkeypatch.setattr(app_module, "_start_hotkey_service", async_noop)
    monkeypatch.setattr(app_module, "_start_launchbox_auto_revalidate", sync_noop)
    monkeypatch.setattr(app_module, "_run_plugin_preflight", async_noop)
    monkeypatch.setattr(app_module, "_start_cabinet_registration_and_heartbeat", async_noop)
    monkeypatch.setattr(app_module, "_start_panel_config_sync", sync_noop)
    monkeypatch.setattr(app_module, "_start_dewey_trivia_scheduler", sync_noop)


@pytest.mark.asyncio
async def test_deferred_startup_does_not_wait_for_dewey_maintenance(monkeypatch):
    from backend import app as app_module

    app = _fake_app()
    entered = threading.Event()
    release = threading.Event()
    finished = threading.Event()
    calls = []

    def blocking_maintenance(app_arg):
        calls.append(app_arg)
        entered.set()
        release.wait(timeout=2)
        finished.set()

    _patch_deferred_startup_dependencies(monkeypatch, app_module)
    monkeypatch.setattr(app_module, "start_dewey_image_index_maintenance", blocking_maintenance)

    await app_module._run_deferred_startup(app)

    try:
        started = await asyncio.to_thread(entered.wait, 1)
        assert started is True
        assert calls == [app]
        assert finished.is_set() is False
    finally:
        release.set()
        await asyncio.to_thread(finished.wait, 1)


@pytest.mark.asyncio
async def test_dewey_maintenance_background_calls_maintenance_once(monkeypatch):
    from backend import app as app_module

    app = _fake_app()
    calls = []

    def fake_maintenance(app_arg):
        calls.append(app_arg)

    monkeypatch.setattr(app_module, "start_dewey_image_index_maintenance", fake_maintenance)

    await app_module._run_dewey_maintenance_background(app)

    assert calls == [app]


@pytest.mark.asyncio
async def test_dewey_maintenance_background_logs_and_suppresses_failure(monkeypatch, caplog):
    from backend import app as app_module

    def fail_maintenance(_app):
        raise RuntimeError("drift walk failed")

    monkeypatch.setattr(app_module, "start_dewey_image_index_maintenance", fail_maintenance)
    caplog.set_level(logging.WARNING, logger="aa.startup")

    await app_module._run_dewey_maintenance_background(_fake_app())

    assert "Dewey image index maintenance failed (non-fatal): drift walk failed" in caplog.text
