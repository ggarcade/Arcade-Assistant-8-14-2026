import asyncio
from types import SimpleNamespace
from typing import Any, Dict

import pytest


def _fake_app() -> SimpleNamespace:
    """Build the minimal FastAPI-like app object used by startup helpers."""
    return SimpleNamespace(state=SimpleNamespace())


def _real_library_stats() -> Dict[str, Any]:
    """Return parser stats that represent a real production LaunchBox library."""
    return {
        "total_games": 9845,
        "platforms_count": 52,
        "cache_source": "signature_cache",
        "is_mock_data": False,
    }


@pytest.mark.asyncio
async def test_launchbox_library_startup_step_records_real_library(monkeypatch: pytest.MonkeyPatch) -> None:
    """The startup gate opens only after parser stats show real game data."""
    from backend import app as app_module

    app = _fake_app()
    app_module._initialize_readiness_state(app)
    monkeypatch.setattr(app_module, "_try_load_plugin_library_snapshot", _return_none_async)
    monkeypatch.setattr(app_module, "_try_load_cached_plugin_library_snapshot", _return_none_async)
    monkeypatch.setattr(app_module.launchbox.parser, "get_cache_stats", _real_library_stats)

    await app_module._load_launchbox_library_for_startup(app)

    assert app.state.startup_library == {
        "loaded": True,
        "game_count": 9845,
        "platform_count": 52,
        "source": "signature_cache",
        "cache_source": "signature_cache",
        "mock_data": False,
    }
    assert app.state.startup_services["launchbox_parser"] == "ready"
    assert app.state.warmup_progress == "Game library loaded: 9845 games across 52 platforms."


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "stats",
    [
        {"total_games": 0, "platforms_count": 52, "cache_source": "signature_cache", "is_mock_data": False},
        {"total_games": 9845, "platforms_count": 0, "cache_source": "signature_cache", "is_mock_data": False},
        {"total_games": 10, "platforms_count": 1, "cache_source": "mock", "is_mock_data": True},
    ],
)
async def test_launchbox_library_startup_step_fails_loud_for_empty_or_mock_data(
    monkeypatch: pytest.MonkeyPatch,
    stats: Dict[str, Any],
) -> None:
    """Empty or mock data is not a usable first screen and must keep startup closed."""
    from backend import app as app_module

    app = _fake_app()
    app_module._initialize_readiness_state(app)
    monkeypatch.setattr(app_module, "_try_load_plugin_library_snapshot", _return_none_async)
    monkeypatch.setattr(app_module, "_try_load_cached_plugin_library_snapshot", _return_none_async)
    monkeypatch.setattr(app_module.launchbox.parser, "get_cache_stats", lambda: stats)

    with pytest.raises(RuntimeError, match="LaunchBox game library did not load real game data"):
        await app_module._load_launchbox_library_for_startup(app)

    assert app.state.ready is False
    assert app.state.startup_library["loaded"] is False
    assert app.state.startup_services["launchbox_parser"] == "error"


async def _noop_async(*_args: Any, **_kwargs: Any) -> None:
    """Async no-op used to isolate the startup readiness ordering."""


async def _return_none_async(*_args: Any, **_kwargs: Any) -> None:
    """Async None used to bypass plugin/cache paths in XML-fallback tests."""


def _install_fast_startup_dependencies(monkeypatch: pytest.MonkeyPatch, app_module: Any) -> None:
    """Patch unrelated startup services so the test measures only readiness ordering."""
    monkeypatch.setenv("AA_STARTUP_WARMUP_DELAY_SECONDS", "0")
    monkeypatch.setenv("AA_DEFERRED_STARTUP_DELAY_SECONDS", "0")
    monkeypatch.setattr(app_module, "validate_on_startup", lambda _app: None)
    monkeypatch.setattr(app_module, "validate_environment", _noop_async)
    monkeypatch.setattr(app_module, "initialize_app_state", _noop_async)
    monkeypatch.setattr(app_module, "_initialize_scorekeeper_services", _noop_async)
    monkeypatch.setattr(app_module, "_start_blinky_resolver_task", lambda: None)
    monkeypatch.setattr(app_module, "_start_hotkey_service", _noop_async)
    monkeypatch.setattr(app_module, "_start_launchbox_auto_revalidate", lambda: None)
    monkeypatch.setattr(app_module, "_run_plugin_preflight", _noop_async)
    monkeypatch.setattr(app_module, "_start_cabinet_registration_and_heartbeat", _noop_async)
    monkeypatch.setattr(app_module, "_run_dewey_maintenance_background", _noop_async)
    monkeypatch.setattr(app_module, "_start_panel_config_sync", lambda _app: None)
    monkeypatch.setattr(app_module, "_start_dewey_trivia_scheduler", lambda: None)
    monkeypatch.setattr(app_module, "_warn_if_wsl_usb_constraints", lambda: None)
    monkeypatch.setattr(app_module, "_write_startup_timing", lambda *_args, **_kwargs: None)


@pytest.mark.asyncio
async def test_startup_does_not_mark_ready_until_library_step_completes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ready=True must wait for the blocking LaunchBox parser load to finish."""
    from backend import app as app_module

    app = _fake_app()
    library_started = asyncio.Event()
    release_library = asyncio.Event()
    _install_fast_startup_dependencies(monkeypatch, app_module)

    async def delayed_library_load(startup_app: SimpleNamespace) -> None:
        """Hold the parser step open so the test can observe ready=False."""
        library_started.set()
        app_module._set_startup_service_status(startup_app, "launchbox_parser", "loading")
        await release_library.wait()
        app_module._set_startup_library_status(
            startup_app,
            {
                "loaded": True,
                "game_count": 9845,
                "platform_count": 52,
                "cache_source": "signature_cache",
                "mock_data": False,
            },
        )
        app_module._set_startup_service_status(startup_app, "launchbox_parser", "ready")

    monkeypatch.setattr(app_module, "_load_launchbox_library_for_startup", delayed_library_load)

    task = asyncio.create_task(app_module._run_startup_warmup(app))
    await asyncio.wait_for(library_started.wait(), timeout=1)
    await asyncio.sleep(0)

    assert app.state.ready is False
    assert app.state.startup_services["launchbox_parser"] == "loading"

    release_library.set()
    await asyncio.wait_for(task, timeout=1)

    assert app.state.ready is True
    assert app.state.startup_status == "ready"
    assert app.state.startup_library["loaded"] is True


@pytest.mark.asyncio
async def test_startup_failure_from_empty_library_keeps_ready_false(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed library load becomes a visible startup error, not a soft-open UI."""
    from backend import app as app_module

    app = _fake_app()
    _install_fast_startup_dependencies(monkeypatch, app_module)

    async def failed_library_load(startup_app: SimpleNamespace) -> None:
        """Simulate the parser refusing empty or mock production data."""
        app_module._set_startup_library_status(
            startup_app,
            {
                "loaded": False,
                "game_count": 0,
                "platform_count": 0,
                "cache_source": "signature_cache",
                "mock_data": False,
            },
        )
        app_module._set_startup_service_status(startup_app, "launchbox_parser", "error")
        raise RuntimeError("LaunchBox game library did not load real game data.")

    monkeypatch.setattr(app_module, "_load_launchbox_library_for_startup", failed_library_load)

    await app_module._run_startup_warmup(app)

    assert app.state.ready is False
    assert app.state.startup_status == "error"
    assert app.state.startup_error == "LaunchBox game library did not load real game data."
    assert app.state.warmup_progress == "Backend startup needs attention."
