"""Tests for LaunchBox Router Optimizations

Tests timeout wrappers, dependency injection, performance logging,
and the service container pattern.

Target coverage: >85%
"""

import pytest
import asyncio
import logging
import json
from unittest.mock import Mock, patch, AsyncMock
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pathlib import Path, PureWindowsPath

from backend.routers.launchbox import (
    with_timeout,
    LaunchBoxServices,
    get_launchbox_services,
    get_games,
    launch_game,
    launch_launchbox_app,
    _coerce_panel_launch_response,
    _canonical_direct_emulator_label,
    _launchbox_prefers_direct,
    _launchbox_requires_canonical_direct,
    _parse_command_info,
)
from backend.models.game import Game, LaunchResponse
from backend.services.launcher_registry import REGISTERED as LAUNCH_ADAPTERS


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def mock_request():
    """Create mock FastAPI Request."""
    request = Mock()
    request.app = Mock()
    request.app.state = Mock()
    request.app.state.drive_root = Path("/tmp")
    request.headers = {"x-panel": "launchbox", "x-corr-id": "test-123"}
    return request


@pytest.fixture
def mock_services():
    """Create mock LaunchBoxServices."""
    services = Mock(spec=LaunchBoxServices)

    # Mock parser
    services.parser = Mock()
    services.parser.get_game_by_id = Mock(return_value=None)
    services.parser.get_cache_stats = Mock(return_value={"is_mock_data": False})
    # GET /games delegates to the parser's server-side pagination, which returns
    # a {"games": [...], "total": N} payload. Provide a real dict by default so the
    # endpoint's count-logging line stays subscriptable.
    services.parser.get_paginated_games = Mock(return_value={"games": [], "total": 0})

    # Mock cache
    services.cache = Mock()
    services.cache.get_games = Mock(return_value=[])

    # Mock launcher
    services.launcher = Mock()

    # Mock plugin client
    services.plugin_client = Mock()
    services.plugin_client.is_available = Mock(return_value=False)

    return services


@pytest.fixture
def sample_game():
    """Create a sample Game instance."""
    return Game(
        id="test-game-123",
        title="Test Game",
        platform="Arcade",
        year=2000,
        genre="Action",
    )


def _reset_launch_game_guards(launchbox_router):
    for attr in ("_last_launch", "_inflight", "_last_ahk_launch"):
        if hasattr(launchbox_router.launch_game, attr):
            delattr(launchbox_router.launch_game, attr)


async def _immediate_threadpool(func, *args, **kwargs):
    return func(*args, **kwargs)


def _patch_current_game_context_deps(monkeypatch, launchbox_router, game):
    parser_mock = Mock()
    parser_mock.get_cache_stats = Mock(return_value={"is_mock_data": False})
    parser_mock.get_game_by_id = Mock(return_value=game)

    update_runtime_mock = Mock()
    tracking_service = Mock()

    monkeypatch.setenv("AA_LAUNCH_THROTTLE_SEC", "0")
    monkeypatch.setattr(launchbox_router, "parser", parser_mock)
    monkeypatch.setattr(launchbox_router, "_apply_led_profile_binding_for_launch", AsyncMock(return_value=None))
    monkeypatch.setattr(launchbox_router, "_ensure_controller_config_for_game", AsyncMock(return_value=None))
    monkeypatch.setattr(launchbox_router.marquee_router, "persist_preview_game", Mock())
    monkeypatch.setattr(launchbox_router.marquee_router, "persist_current_game", Mock())
    monkeypatch.setattr(launchbox_router, "_log_launch_event", Mock())
    monkeypatch.setattr(launchbox_router, "log_decision", Mock())
    monkeypatch.setattr(launchbox_router, "_log_launch_phase", Mock())
    monkeypatch.setattr(launchbox_router, "_best_effort_find_pid", Mock(return_value=None))
    monkeypatch.setattr(launchbox_router, "update_runtime_state", update_runtime_mock)
    monkeypatch.setattr(launchbox_router, "get_score_tracking_service", Mock(return_value=tracking_service))
    monkeypatch.setattr(launchbox_router, "run_in_threadpool", _immediate_threadpool)
    _reset_launch_game_guards(launchbox_router)

    return update_runtime_mock, tracking_service


def _assert_current_game_context(update_runtime_mock, tracking_service, tmp_path, game, method):
    update_runtime_mock.assert_called_once()
    runtime_payload, runtime_drive_root = update_runtime_mock.call_args.args

    assert runtime_drive_root == tmp_path
    assert runtime_payload["frontend"] == "launchbox"
    assert runtime_payload["panel"] == "launchbox"
    assert runtime_payload["mode"] == "in_game"
    assert runtime_payload["game_id"] == game.id
    assert runtime_payload["launchbox_game_id"] == game.id
    assert runtime_payload["game_title"] == game.title
    assert runtime_payload["system_id"] == game.platform
    assert runtime_payload["platform"] == game.platform
    assert runtime_payload["launch_method"] == method
    assert runtime_payload["player_id"] == "profile-7"
    assert runtime_payload["player_name"] == "Dad"
    assert runtime_payload["session_owner"] == "profile-7"
    assert runtime_payload["player"] == "Dad"
    assert runtime_payload["launched_at"]
    rom_alias = PureWindowsPath(game.rom_path).stem if game.rom_path else None
    if rom_alias:
        assert runtime_payload["game_rom"] == rom_alias
        assert runtime_payload["rom_name"] == rom_alias
    else:
        assert "game_rom" not in runtime_payload
        assert "rom_name" not in runtime_payload

    tracking_service.record_launch.assert_called_once()
    event = tracking_service.record_launch.call_args.args[0]
    assert event.source == "launchbox_router"
    assert event.game_id == game.id
    assert event.title == game.title
    assert event.platform == game.platform
    assert event.launch_method == method
    assert event.player == "Dad"
    assert event.started_at == runtime_payload["launched_at"]
    assert event.metadata["frontend"] == "launchbox"
    assert event.metadata["panel"] == "launchbox"
    assert event.metadata["launchbox_game_id"] == game.id
    assert event.metadata["player_id"] == "profile-7"
    assert event.rom_name == rom_alias
    assert event.metadata["game_rom"] == rom_alias
    assert event.metadata["rom_name"] == rom_alias


def _assert_no_current_game_context(update_runtime_mock, tracking_service):
    update_runtime_mock.assert_not_called()
    tracking_service.record_launch.assert_not_called()


def test_launchbox_lora_prefers_direct_for_game_boy():
    game = Game(
        id="gb-ducktales",
        title="DuckTales",
        platform="Nintendo Game Boy",
    )

    assert _launchbox_prefers_direct(game) is True


def test_parse_command_info_handles_unquoted_mame_path_with_spaces():
    command = (
        r"W:\Arcade Assistant Master Build\Emulators\MAME\mame.exe "
        r"-rompath W:\Arcade Assistant Master Build\Roms\MAME puckman -skip_gameinfo"
    )

    exe_path, emulator, profile = _parse_command_info(command)

    assert exe_path == r"W:\Arcade Assistant Master Build\Emulators\MAME\mame.exe"
    assert exe_path != r"W:\Arcade"
    assert emulator == "MAME"
    assert profile is None


def test_parse_command_info_keeps_quoted_executable_path():
    command = (
        r'"W:\Arcade Assistant Master Build\Emulators\MAME\mame.exe" '
        r'-rompath "W:\Arcade Assistant Master Build\Roms\MAME" puckman'
    )

    exe_path, emulator, profile = _parse_command_info(command)

    assert exe_path == r"W:\Arcade Assistant Master Build\Emulators\MAME\mame.exe"
    assert emulator == "MAME"
    assert profile is None


def test_parse_command_info_identifies_pcsx2_qt():
    command = (
        r'"W:\Arcade Assistant Master Build\LaunchBox\Emulators\PCSX2\pcsx2-qt.exe" '
        r'-fullscreen -batch "W:\Arcade Assistant Master Build\Roms\Sony PlayStation 2\Gran Turismo 4.iso"'
    )

    exe_path, emulator, profile = _parse_command_info(command)

    assert exe_path == r"W:\Arcade Assistant Master Build\LaunchBox\Emulators\PCSX2\pcsx2-qt.exe"
    assert emulator == "PCSX2"
    assert profile is None


def test_panel_confirmation_matches_mame_when_exe_path_is_parsed(monkeypatch):
    from backend.routers import launchbox as launchbox_router

    game = Game(id="pac-man-mame", title="Pac Man", platform="Arcade MAME")
    command = (
        r"W:\Arcade Assistant Master Build\Emulators\MAME\mame.exe "
        r"-rompath W:\Arcade Assistant Master Build\Roms\MAME puckman -skip_gameinfo"
    )
    result = LaunchResponse(
        success=True,
        game_id=game.id,
        method_used="direct",
        message="Launched Pac Man via direct",
        command=command,
    )

    expected_exe = r"W:\Arcade Assistant Master Build\Emulators\MAME\mame.exe"
    finder = Mock(return_value=18184)
    monkeypatch.setattr(launchbox_router, "_best_effort_find_pid", finder)

    coerced = _coerce_panel_launch_response(result, game, "launchbox")

    finder.assert_called_once_with(expected_exe)
    assert coerced.success is True
    assert coerced.method_used == "direct"
    assert coerced.pid == 18184


def test_panel_confirmation_reports_unconfirmed_when_mame_process_is_missing(monkeypatch):
    from backend.routers import launchbox as launchbox_router

    game = Game(id="pac-man-mame", title="Pac Man", platform="Arcade MAME")
    result = LaunchResponse(
        success=True,
        game_id=game.id,
        method_used="direct",
        message="Launched Pac Man via direct",
        command=(
            r"W:\Arcade Assistant Master Build\Emulators\MAME\mame.exe "
            r"-rompath W:\Arcade Assistant Master Build\Roms\MAME puckman -skip_gameinfo"
        ),
    )

    monkeypatch.setattr(launchbox_router, "_best_effort_find_pid", Mock(return_value=None))

    coerced = _coerce_panel_launch_response(result, game, "launchbox")

    assert coerced.success is True
    assert coerced.method_used == "direct_unconfirmed"
    assert "could not be confirmed" in coerced.message.lower()


def test_launchbox_lora_prefers_direct_for_game_boy_advance():
    game = Game(
        id="gba-pokemon-emerald",
        title="Pokemon - Emerald Version",
        platform="Nintendo Game Boy Advance",
    )

    assert _launchbox_prefers_direct(game) is True


def test_launchbox_lora_prefers_direct_for_game_boy_color():
    game = Game(
        id="gbc-test-game",
        title="Test Game",
        platform="Nintendo Game Boy Color",
    )

    assert _launchbox_prefers_direct(game) is True


def test_launchbox_lora_prefers_direct_for_atari_2600():
    game = Game(
        id="a2600-adventure",
        title="Adventure",
        platform="Atari 2600",
    )

    assert _launchbox_prefers_direct(game) is True


def test_launchbox_lora_prefers_direct_for_atari_7800():
    game = Game(
        id="a7800-impossible-mission",
        title="Impossible Mission",
        platform="Atari 7800",
    )

    assert _launchbox_prefers_direct(game) is True


def test_launchbox_lora_prefers_direct_for_atari_jaguar():
    game = Game(
        id="jaguar-doom",
        title="DOOM",
        platform="Atari Jaguar",
    )

    assert _launchbox_prefers_direct(game) is True


def test_launchbox_lora_prefers_direct_for_nintendo_entertainment_system():
    game = Game(
        id="nes-super-mario-bros",
        title="Super Mario Bros.",
        platform="Nintendo Entertainment System",
    )

    assert _launchbox_prefers_direct(game) is True


def test_launchbox_lora_prefers_direct_for_controller_playstation():
    game = Game(
        id="ps1-crash-bandicoot",
        title="Crash Bandicoot",
        platform="Sony Playstation",
    )

    assert _launchbox_prefers_direct(game) is True


def test_launchbox_lora_does_not_force_playstation_gun_lane_direct():
    game = Game(
        id="psx-guncon-test",
        title="GunCon Test",
        platform="PSX Gun Games",
        categories=["Light Gun"],
    )

    assert _launchbox_prefers_direct(game) is False


def test_launchbox_lora_preserves_wii_gun_games_metadata_lane():
    game = Game(
        id="wii-gun-ghost-squad",
        title="Ghost Squad",
        platform="Wii Gun Games",
        genre="Shooter",
        application_path=r"..\Gun Build\Roms\WII\Ghost Squad (USA).rvz",
    )

    assert _launchbox_prefers_direct(game) is False
    assert _launchbox_requires_canonical_direct(game) is False


def test_launchbox_lora_preserves_pinball_fx_metadata_lane():
    game = Game(
        id="fx3-fish-tales",
        title="Fish Tales",
        platform="Pinball FX3",
        genre="",
        application_path=r"..\Roms\PINBALL-FX3\data\steam\WMS_Fish_Tales.pxp",
    )

    assert _launchbox_prefers_direct(game) is False
    assert _launchbox_requires_canonical_direct(game) is False


def test_game_launcher_skips_direct_fallback_for_wii_gun_games(monkeypatch):
    from backend.services.launcher import GameLauncher

    launcher = object.__new__(GameLauncher)
    launcher._launch_methods = [
        ("plugin", Mock()),
        ("detected_emulator", Mock()),
        ("direct", Mock()),
        ("launchbox", Mock()),
    ]
    launcher._direct_is_healthy = Mock(return_value=True)
    launcher._get_routing_policy = Mock(return_value={})
    launcher._should_prefer_retroarch_direct = Mock(return_value=False)

    attempted_methods = []

    def try_launch_method(game, method_name, method_func, profile_hint):
        attempted_methods.append(method_name)
        if method_name == "launchbox":
            return LaunchResponse(
                success=True,
                game_id=game.id,
                game_title=game.title,
                method_used="launchbox",
                message="Wii Gun Games metadata path stayed in LaunchBox.",
            ), None
        return None, "forced test miss"

    launcher._try_launch_method = Mock(side_effect=try_launch_method)
    monkeypatch.setenv("AA_DEV_MODE", "false")

    game = Game(
        id="wii-gun-ghost-squad",
        title="Ghost Squad",
        platform="Wii Gun Games",
        genre="Shooter",
        application_path=r"..\Gun Build\Roms\WII\Ghost Squad (USA).rvz",
    )

    result = launcher.launch(game)

    assert result.success is True
    assert attempted_methods == ["plugin", "detected_emulator", "launchbox"]
    assert "direct" not in attempted_methods


def test_controller_playstation_direct_policy_selects_duckstation_first():
    game = Game(
        id="ps1-crash-bandicoot",
        title="Crash Bandicoot",
        platform="Sony Playstation",
    )
    handlers = [adapter for adapter in LAUNCH_ADAPTERS if adapter.can_handle(game, {})]

    assert _launchbox_prefers_direct(game) is True
    assert _launchbox_requires_canonical_direct(game) is True
    assert _canonical_direct_emulator_label(game) == "DuckStation"
    assert handlers
    assert handlers[0].__name__.endswith("duckstation_adapter")


def test_playstation_gun_lane_is_not_selected_by_duckstation():
    game = Game(
        id="psx-guncon-test",
        title="Time Crisis",
        platform="PSX Gun Games",
        categories=["Light Gun"],
    )

    duckstation_handlers = [
        adapter
        for adapter in LAUNCH_ADAPTERS
        if adapter.__name__.endswith("duckstation_adapter") and adapter.can_handle(game, {})
    ]

    assert _launchbox_prefers_direct(game) is False
    assert duckstation_handlers == []


def test_launchbox_lora_prefers_direct_for_nintendo_ds():
    game = Game(
        id="nds-nostalgia",
        title="Nostalgia",
        platform="Nintendo DS",
    )

    assert _launchbox_prefers_direct(game) is True


def test_launchbox_lora_prefers_direct_for_nec_turbografx_16():
    game = Game(
        id="tg16-blazing-lazers",
        title="Blazing Lazers",
        platform="NEC TurboGrafx-16",
    )

    assert _launchbox_prefers_direct(game) is True


def test_launchbox_lora_prefers_direct_for_sega_genesis():
    game = Game(
        id="genesis-sonic",
        title="Sonic The Hedgehog",
        platform="Sega Genesis",
    )

    assert _launchbox_prefers_direct(game) is True


def test_launchbox_lora_prefers_direct_for_sega_master_system():
    game = Game(
        id="sms-test-game",
        title="Test Game",
        platform="Sega Master System",
    )

    assert _launchbox_prefers_direct(game) is True


def test_launchbox_lora_prefers_direct_for_sega_32x():
    game = Game(
        id="32x-mortal-kombat-ii",
        title="Mortal Kombat II",
        platform="Sega 32X",
    )

    assert _launchbox_prefers_direct(game) is True


def test_launchbox_lora_requires_retroarch_flycast_direct_for_base_naomi():
    game = Game(
        id="naomi-marvel-vs-capcom-2",
        title="Marvel vs. Capcom 2: New Age of Heroes",
        platform="Sega Naomi",
        application_path=r"..\Games\Sega Naomi\mvsc2.zip",
    )

    assert _launchbox_prefers_direct(game) is True
    assert _launchbox_requires_canonical_direct(game) is True
    assert _canonical_direct_emulator_label(game) == "RetroArch Flycast"


def test_launchbox_lora_does_not_capture_naomi_gun_games_as_base_naomi():
    game = Game(
        id="naomi-gun-confidential-mission",
        title="Confidential Mission",
        platform="Naomi Gun Games",
        categories=["Light Gun"],
        application_path=r"..\Gun Build\Roms\NAOMI\confmiss.zip",
    )

    assert _launchbox_prefers_direct(game) is False
    assert _launchbox_requires_canonical_direct(game) is False


def test_launchbox_lora_prefers_direct_for_super_nintendo():
    game = Game(
        id="snes-mlbpa-baseball",
        title="MLBPA Baseball",
        platform="Super Nintendo Entertainment System",
    )

    assert _launchbox_prefers_direct(game) is True


# =============================================================================
# Tests: Timeout Decorator
# =============================================================================


@pytest.mark.asyncio
async def test_with_timeout_success():
    """Test timeout decorator allows fast functions to complete."""

    @with_timeout(1.0)
    async def fast_function():
        await asyncio.sleep(0.1)
        return "success"

    result = await fast_function()

    assert result == "success"


@pytest.mark.asyncio
async def test_with_timeout_raises_http_exception():
    """Test timeout decorator raises HTTPException on timeout."""

    @with_timeout(0.1)
    async def slow_function():
        await asyncio.sleep(1.0)
        return "should not reach"

    with pytest.raises(HTTPException) as exc_info:
        await slow_function()

    assert exc_info.value.status_code == 504
    assert "timeout" in exc_info.value.detail.lower()


@pytest.mark.asyncio
async def test_with_timeout_preserves_function_metadata():
    """Test timeout decorator preserves original function metadata."""

    @with_timeout(1.0)
    async def documented_function():
        """This function has documentation."""
        pass

    assert documented_function.__name__ == "documented_function"
    assert documented_function.__doc__ == "This function has documentation."


# =============================================================================
# Tests: LaunchBoxServices Container
# =============================================================================


def test_launchbox_services_initialization():
    """Test LaunchBoxServices initializes with all dependencies."""
    services = LaunchBoxServices()

    assert services.parser is not None
    assert services.cache is not None
    assert services.launcher is not None
    assert services.plugin_client is not None
    assert services.image_scanner is not None


def test_launchbox_services_invalidate_caches():
    """Test cache invalidation method."""
    services = LaunchBoxServices()

    # Should not raise
    services.invalidate_caches()


def test_get_launchbox_services_singleton():
    """Test get_launchbox_services creates service container."""
    services = get_launchbox_services()

    assert isinstance(services, LaunchBoxServices)


@pytest.mark.asyncio
async def test_get_cache_stats_runs_parser_in_threadpool(monkeypatch):
    from backend.routers import launchbox as launchbox_router

    parser_mock = Mock()
    parser_mock.get_cache_stats = Mock(return_value={
        "total_games": 12,
        "platforms_count": 3,
        "genres_count": 4,
        "xml_files_parsed": 5,
        "is_mock_data": False,
        "a_drive_status": "ready",
    })
    threadpool_calls = []

    async def fake_threadpool(func, *args, **kwargs):
        threadpool_calls.append((func, args, kwargs))
        return func(*args, **kwargs)

    monkeypatch.setattr(launchbox_router, "parser", parser_mock)
    monkeypatch.setattr(launchbox_router, "run_in_threadpool", fake_threadpool)

    result = await launchbox_router.get_cache_stats(exclude_lora_specialized=True)

    assert threadpool_calls
    assert threadpool_calls[0][2] == {"exclude_lora_specialized": True}
    parser_mock.get_cache_stats.assert_called_once_with(exclude_lora_specialized=True)
    assert result.total_games == 12


# =============================================================================
# Tests: GET /games Endpoint (with timeout and DI)
# =============================================================================


@pytest.mark.asyncio
async def test_get_games_with_dependency_injection(mock_services):
    """Test /games endpoint uses injected services and returns the paginated payload."""
    games = [
        Game(id="1", title="Game A", platform="Arcade", year=1990, genre="Action"),
        Game(id="2", title="Game B", platform="NES", year=1992, genre="Puzzle"),
    ]
    mock_services.parser.get_paginated_games.return_value = {"games": games, "total": 2}

    result = await get_games(services=mock_services)

    assert result["total"] == 2
    assert len(result["games"]) == 2
    assert result["games"][0].title == "Game A"
    mock_services.parser.get_paginated_games.assert_called_once()


@pytest.mark.asyncio
async def test_get_games_platform_filter(mock_services):
    """Test /games endpoint forwards the platform filter to the parser."""
    arcade = [Game(id="1", title="Arcade Game", platform="Arcade", year=1990, genre="Action")]
    mock_services.parser.get_paginated_games.return_value = {"games": arcade, "total": 1}

    result = await get_games(platform="Arcade", services=mock_services)

    assert result["total"] == 1
    assert result["games"][0].platform == "Arcade"
    assert mock_services.parser.get_paginated_games.call_args.kwargs["platform"] == "Arcade"


@pytest.mark.asyncio
async def test_get_games_genre_filter(mock_services):
    """Test /games endpoint forwards the genre filter to the parser."""
    action = [Game(id="1", title="Game A", platform="Arcade", year=1990, genre="Action")]
    mock_services.parser.get_paginated_games.return_value = {"games": action, "total": 1}

    result = await get_games(genre="Action", services=mock_services)

    assert result["games"][0].genre == "Action"
    assert mock_services.parser.get_paginated_games.call_args.kwargs["genre"] == "Action"


@pytest.mark.asyncio
async def test_get_games_year_range_filter(mock_services):
    """Test /games endpoint forwards the year-range filter (replaces the old decade filter)."""
    eighties = [Game(id="1", title="80s Game", platform="Arcade", year=1985, genre="Action")]
    mock_services.parser.get_paginated_games.return_value = {"games": eighties, "total": 1}

    result = await get_games(year_min=1980, year_max=1989, services=mock_services)

    assert result["games"][0].year == 1985
    kwargs = mock_services.parser.get_paginated_games.call_args.kwargs
    assert kwargs["year_min"] == 1980
    assert kwargs["year_max"] == 1989


@pytest.mark.asyncio
async def test_get_games_search_filter(mock_services):
    """Test /games endpoint forwards the search term to the parser."""
    pac = [Game(id="1", title="Pac-Man", platform="Arcade", year=1980, genre="Action")]
    mock_services.parser.get_paginated_games.return_value = {"games": pac, "total": 1}

    result = await get_games(search="pac", services=mock_services)

    assert "pac" in result["games"][0].title.lower()
    assert mock_services.parser.get_paginated_games.call_args.kwargs["search"] == "pac"


@pytest.mark.asyncio
async def test_get_games_pagination(mock_services):
    """Test /games endpoint forwards pagination args and returns the page payload."""
    page_two = [
        Game(id=f"{i}", title=f"Game {i}", platform="Arcade", year=1980, genre="Action")
        for i in range(10, 20)
    ]
    mock_services.parser.get_paginated_games.return_value = {"games": page_two, "total": 100}

    result = await get_games(page=2, limit=10, services=mock_services)

    assert result["total"] == 100
    assert len(result["games"]) == 10
    assert result["games"][0].title == "Game 10"
    kwargs = mock_services.parser.get_paginated_games.call_args.kwargs
    assert kwargs["page"] == 2
    assert kwargs["limit"] == 10


@pytest.mark.asyncio
async def test_get_games_exclude_lora_specialized(mock_services):
    """Test /games endpoint forwards the exclude_lora_specialized flag to the parser."""
    mock_services.parser.get_paginated_games.return_value = {"games": [], "total": 0}

    await get_games(exclude_lora_specialized=True, services=mock_services)

    assert mock_services.parser.get_paginated_games.call_args.kwargs["exclude_lora_specialized"] is True


@pytest.mark.asyncio
async def test_get_games_performance_logging(mock_services, caplog):
    """Test /games endpoint logs performance metrics."""
    import logging

    caplog.set_level(logging.INFO)

    mock_services.parser.get_paginated_games.return_value = {"games": [], "total": 0}

    await get_games(services=mock_services)

    # Check that performance log was written
    assert any("GET /games:" in record.message for record in caplog.records)


def test_resolve_accepts_gateway_game_name_body():
    """Gateway LoRa tool callers may still send game_name instead of title."""
    from backend.routers import launchbox as launchbox_router

    services = Mock(spec=LaunchBoxServices)
    services.parser = Mock()
    services.parser.get_all_games = Mock(return_value=[
        Game(
            id="ps1-crash-1",
            title="Crash Bandicoot",
            platform="Sony Playstation",
            year=1996,
            genre="Platform",
        )
    ])

    app = FastAPI()
    app.include_router(launchbox_router.router)
    app.dependency_overrides[launchbox_router.get_launchbox_services] = lambda: services

    response = TestClient(app).post(
        "/api/launchbox/resolve",
        json={"game_name": "Crash Bandicoot", "platform": "Sony Playstation", "limit": 5},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "resolved"
    assert payload["game"]["id"] == "ps1-crash-1"


def test_resolve_exact_sony_playstation_filter_does_not_bleed_into_ps2_or_ps3():
    """Exact PS1 filters must not substring-match Sony Playstation 2/3."""
    from backend.routers import launchbox as launchbox_router

    services = Mock(spec=LaunchBoxServices)
    services.parser = Mock()
    services.plugin_client = None
    services.parser.get_all_games = Mock(return_value=[
        Game(id="ps1-sotn", title="Castlevania: Symphony of the Night", platform="Sony Playstation", year=1997),
        Game(id="ps2-curse", title="Castlevania: Curse of Darkness", platform="Sony Playstation 2", year=2005),
        Game(id="ps3-los2", title="Castlevania: Lords of Shadow 2", platform="Sony Playstation 3", year=2014),
    ])

    app = FastAPI()
    app.include_router(launchbox_router.router)
    app.dependency_overrides[launchbox_router.get_launchbox_services] = lambda: services

    response = TestClient(app).post(
        "/api/launchbox/resolve",
        json={"game_name": "Castlevania", "platform": "Sony Playstation", "limit": 5},
    )

    assert response.status_code == 200
    payload = response.json()
    candidate_platforms = [
        payload.get("game", {}).get("platform"),
        *[candidate.get("platform") for candidate in payload.get("suggestions", [])],
    ]
    assert "Sony Playstation" in candidate_platforms
    assert "Sony Playstation 2" not in candidate_platforms
    assert "Sony Playstation 3" not in candidate_platforms


@pytest.mark.parametrize(
    ("game_name", "expected_status", "expected_title"),
    [
        ("Tekken 3", "resolved", "Tekken 3"),
        ("Tony Hawk 2", "resolved", "Tony Hawk's Pro Skater 2"),
        ("Metal Gear Solid", "multiple_matches", "Metal Gear Solid"),
        ("Time Crisis", "not_found", None),
    ],
)
def test_resolve_ps1_requests_stay_inside_base_playstation_lane(
    game_name,
    expected_status,
    expected_title,
):
    """PS1 platform filters must stay away from PSX Gun Games and newer Sony lanes."""
    from backend.routers import launchbox as launchbox_router

    services = Mock(spec=LaunchBoxServices)
    services.parser = Mock()
    services.plugin_client = None
    services.parser.get_all_games = Mock(return_value=[
        Game(id="ps1-tekken-3", title="Tekken 3", platform="Sony Playstation", year=1998),
        Game(id="ps1-tony-hawk-2", title="Tony Hawk's Pro Skater 2", platform="Sony Playstation", year=2000),
        Game(id="ps2-tony-hawk-3", title="Tony Hawk's Pro Skater 3", platform="Sony Playstation 2", year=2001),
        Game(id="ps1-metal-gear-disc-1", title="Metal Gear Solid", platform="Sony Playstation", year=1998),
        Game(id="ps1-metal-gear-disc-2", title="Metal Gear Solid", platform="Sony Playstation", year=1998),
        Game(id="psx-gun-time-crisis", title="Time Crisis", platform="PSX Gun Games", year=1997),
    ])

    app = FastAPI()
    app.include_router(launchbox_router.router)
    app.dependency_overrides[launchbox_router.get_launchbox_services] = lambda: services

    response = TestClient(app).post(
        "/api/launchbox/resolve",
        json={"game_name": game_name, "platform": "Sony Playstation", "limit": 5},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == expected_status
    all_candidates = []
    if payload.get("game"):
        all_candidates.append(payload["game"])
    all_candidates.extend(payload.get("suggestions", []))
    assert all(candidate.get("platform") == "Sony Playstation" for candidate in all_candidates)
    assert all(candidate.get("platform") != "PSX Gun Games" for candidate in all_candidates)
    if expected_title:
        assert any(candidate.get("title") == expected_title for candidate in all_candidates)


def test_resolve_normalizes_spoken_ready_to_rumble_dreamcast_aliases():
    """Dreamcast voice requests should bridge STT's "to" into LaunchBox's "2" title."""
    from backend.routers import launchbox as launchbox_router

    base_game = Game(
        id="dreamcast-ready-2-rumble-boxing",
        title="Ready 2 Rumble Boxing",
        platform="Sega Dreamcast",
        year=1999,
        genre="Sports",
    )
    round_two = Game(
        id="dreamcast-ready-2-rumble-boxing-round-2",
        title="Ready 2 Rumble Boxing: Round 2",
        platform="Sega Dreamcast",
        year=2000,
        genre="Sports",
    )
    services = Mock(spec=LaunchBoxServices)
    services.parser = Mock()
    services.parser.get_all_games = Mock(return_value=[base_game, round_two])

    app = FastAPI()
    app.include_router(launchbox_router.router)
    app.dependency_overrides[launchbox_router.get_launchbox_services] = lambda: services
    client = TestClient(app)

    round_two_response = client.post(
        "/api/launchbox/resolve",
        json={"game_name": "Ready to Rumble 2", "platform": "Sega Dreamcast", "limit": 5},
    )
    base_response = client.post(
        "/api/launchbox/resolve",
        json={"game_name": "Ready to Rumble Boxing", "platform": "Sega Dreamcast", "limit": 5},
    )

    assert round_two_response.status_code == 200
    assert round_two_response.json()["status"] == "resolved"
    assert round_two_response.json()["game"]["id"] == "dreamcast-ready-2-rumble-boxing-round-2"
    assert base_response.status_code == 200
    assert base_response.json()["status"] == "resolved"
    assert base_response.json()["game"]["id"] == "dreamcast-ready-2-rumble-boxing"


def test_game_detail_routes_support_plural_and_singular_lora_paths(monkeypatch):
    """Keep LoRa's plural hydration path and the singular backend alias working."""
    from backend.routers import launchbox as launchbox_router

    game = Game(
        id="ps1-crash-1",
        title="Crash Bandicoot",
        platform="Sony Playstation",
        year=1996,
        genre="Platform",
    )
    parser_mock = Mock()
    parser_mock.get_game_by_id = Mock(return_value=game)
    monkeypatch.setattr(launchbox_router, "parser", parser_mock)

    app = FastAPI()
    app.include_router(launchbox_router.router)
    client = TestClient(app)

    plural_response = client.get("/api/launchbox/games/ps1-crash-1")
    singular_response = client.get("/api/launchbox/game/ps1-crash-1")

    assert plural_response.status_code == 200
    assert singular_response.status_code == 200
    assert plural_response.json()["id"] == "ps1-crash-1"
    assert singular_response.json()["id"] == "ps1-crash-1"


def _launchbox_frontend_request(tmp_path):
    request = Mock()
    request.app = Mock()
    request.app.state = Mock()
    request.app.state.drive_root = tmp_path
    return request


def _json_response_payload(response):
    return json.loads(response.body.decode("utf-8"))


def _install_fake_psutil(monkeypatch, process_iter):
    import sys

    fake_psutil = Mock()
    fake_psutil.process_iter = process_iter
    monkeypatch.setitem(sys.modules, "psutil", fake_psutil)
    return fake_psutil


@pytest.mark.asyncio
async def test_launchbox_frontend_launch_already_running_short_circuits_spawn(tmp_path, monkeypatch):
    from backend.routers import launchbox as launchbox_router

    bigbox = tmp_path / "LaunchBox" / "BigBox.exe"
    bigbox.parent.mkdir(parents=True)
    bigbox.write_text("", encoding="utf-8")

    process = Mock()
    process.info = {"pid": 42, "name": "BigBox.exe", "exe": str(bigbox)}
    _install_fake_psutil(monkeypatch, Mock(return_value=[process]))
    popen = Mock()
    monkeypatch.setattr(launchbox_router.subprocess, "Popen", popen)

    response = await launch_launchbox_app(_launchbox_frontend_request(tmp_path))
    payload = _json_response_payload(response)

    assert response.status_code == 200
    assert payload["success"] is True
    assert payload["already_running"] is True
    assert payload["message"] == "Big Box is already open."
    popen.assert_not_called()


@pytest.mark.asyncio
async def test_launchbox_frontend_launch_process_scan_fails_open_to_spawn(tmp_path, monkeypatch):
    from backend.routers import launchbox as launchbox_router

    bigbox = tmp_path / "LaunchBox" / "BigBox.exe"
    bigbox.parent.mkdir(parents=True)
    bigbox.write_text("", encoding="utf-8")

    _install_fake_psutil(monkeypatch, Mock(side_effect=RuntimeError("process scan failed")))
    popen = Mock()
    monkeypatch.setattr(launchbox_router.subprocess, "Popen", popen)
    monkeypatch.setattr(launchbox_router, "update_runtime_state", Mock())

    response = await launch_launchbox_app(_launchbox_frontend_request(tmp_path))
    payload = _json_response_payload(response)

    assert response.status_code == 200
    assert payload["success"] is True
    assert payload["message"].startswith("LaunchBox launched from")
    assert "already_running" not in payload
    popen.assert_called_once()


@pytest.mark.asyncio
async def test_launchbox_frontend_launch_normal_response_shape_stays_compatible(tmp_path, monkeypatch):
    from backend.routers import launchbox as launchbox_router

    bigbox = tmp_path / "LaunchBox" / "BigBox.exe"
    bigbox.parent.mkdir(parents=True)
    bigbox.write_text("", encoding="utf-8")

    _install_fake_psutil(monkeypatch, Mock(return_value=[]))
    popen = Mock()
    monkeypatch.setattr(launchbox_router.subprocess, "Popen", popen)
    monkeypatch.setattr(launchbox_router, "update_runtime_state", Mock())

    response = await launch_launchbox_app(_launchbox_frontend_request(tmp_path))
    payload = _json_response_payload(response)

    assert response.status_code == 200
    assert payload["success"] is True
    assert payload["message"].startswith("LaunchBox launched from")
    assert payload["overlay_started"] is False
    assert payload["overlay_note"] == "not triggered for direct LaunchBox launch"
    assert "already_running" not in payload
    popen.assert_called_once()


def test_platform_aliases_emit_live_validated_families_and_nicknames(monkeypatch, caplog):
    """The LoRa resolver consumes /platform-aliases as live family buckets plus validated nicknames."""
    from backend.routers import launchbox as launchbox_router
    from backend.services import platform_names

    live_platforms = [
        "Arcade MAME",
        "Atari 2600",
        "Atari 7800",
        "Genesis Gun Games",
        "NEC TurboGrafx-16",
        "Nintendo 64",
        "Nintendo Entertainment System",
        "Nintendo GameCube",
        "Nintendo Wii U",
        "Sega Dreamcast",
        "Sega Naomi",
        "Naomi Gun Games",
        "Sammy Atomiswave",
        "Sega 32X",
        "Sega Genesis",
        "Sega Model 2",
        "Sega Model 3",
        "SNK Neo Geo AES",
        "Sony Playstation",
        "Sony Playstation 2",
        "Sony Playstation 3",
        "PS2 Gun Games",
        "PS3 Gun Games",
        "Sony PSP",
        "Sony PSP Minis",
        "Wii Gun Games",
        "Pinball FX2",
        "Pinball FX3",
    ]
    parser_mock = Mock()
    parser_mock.get_platforms = Mock(return_value=live_platforms)
    monkeypatch.setattr(launchbox_router, "parser", parser_mock)
    monkeypatch.setattr(
        platform_names,
        "CURATED_PLATFORM_ALIAS_TARGETS",
        {
            **platform_names.CURATED_PLATFORM_ALIAS_TARGETS,
            "dead-alias-test": "Definitely Missing Platform",
        },
    )

    app = FastAPI()
    app.include_router(launchbox_router.router)
    caplog.set_level(logging.WARNING)

    response = TestClient(app).get("/api/launchbox/platform-aliases")

    assert response.status_code == 200
    aliases = response.json()
    assert aliases["mega drive"] == ["Sega Genesis"]
    assert aliases["psx"] == ["Sony Playstation"]
    assert aliases["ps1"] == ["Sony Playstation"]
    assert aliases["playstation 1"] == ["Sony Playstation"]
    assert aliases["sony playstation"] == ["Sony Playstation"]
    assert "PSX Gun Games" not in aliases["ps1"]
    assert "PSX Gun Games" not in aliases["psx"]
    assert "PSX Gun Games" not in aliases["sony playstation"]
    assert aliases["ps2"] == ["Sony Playstation 2"]
    assert aliases["playstation 2"] == ["Sony Playstation 2"]
    assert aliases["playstation2"] == ["Sony Playstation 2"]
    assert aliases["sony ps2"] == ["Sony Playstation 2"]
    assert aliases["sony playstation 2"] == ["Sony Playstation 2"]
    assert aliases["sony playstation2"] == ["Sony Playstation 2"]
    assert "PS2 Gun Games" not in aliases["ps2"]
    assert aliases["ps3"] == ["Sony Playstation 3"]
    assert aliases["playstation 3"] == ["Sony Playstation 3"]
    assert aliases["playstation3"] == ["Sony Playstation 3"]
    assert aliases["sony ps3"] == ["Sony Playstation 3"]
    assert aliases["sony playstation 3"] == ["Sony Playstation 3"]
    assert aliases["sony playstation3"] == ["Sony Playstation 3"]
    assert aliases["rpcs3"] == ["Sony Playstation 3"]
    assert "PS3 Gun Games" not in aliases["ps3"]
    assert aliases["gamecube"] == ["Nintendo GameCube"]
    assert aliases["game cube"] == ["Nintendo GameCube"]
    assert aliases["gcn"] == ["Nintendo GameCube"]
    assert aliases["wii u"] == ["Nintendo Wii U"]
    assert aliases["wiiu"] == ["Nintendo Wii U"]
    assert aliases["nintendo wii u"] == ["Nintendo Wii U"]
    assert aliases["wii gun games"] == ["Wii Gun Games"]
    assert aliases["wii gun"] == ["Wii Gun Games"]
    assert aliases["wii guns"] == ["Wii Gun Games"]
    assert aliases["wii light gun"] == ["Wii Gun Games"]
    assert aliases["wii light guns"] == ["Wii Gun Games"]
    assert aliases["wii shooter"] == ["Wii Gun Games"]
    assert aliases["wii shooters"] == ["Wii Gun Games"]
    assert aliases["wii"] == ["Wii Gun Games"]
    assert aliases["nintendo wii"] == ["Wii Gun Games"]
    assert "Nintendo Wii U" not in aliases["wii"]
    assert "Nintendo GameCube" not in aliases["wii"]
    assert aliases["dreamcast"] == ["Sega Dreamcast"]
    assert aliases["sega dreamcast"] == ["Sega Dreamcast"]
    assert aliases["dc"] == ["Sega Dreamcast"]
    assert aliases["naomi"] == ["Sega Naomi"]
    assert aliases["sega naomi"] == ["Sega Naomi"]
    assert "Naomi Gun Games" not in aliases["naomi"]
    assert "Sega Dreamcast" not in aliases["naomi"]
    assert "Sammy Atomiswave" not in aliases["naomi"]
    assert "Sega Model 2" not in aliases["naomi"]
    assert "Sega Model 3" not in aliases["naomi"]
    assert aliases["fx2"] == ["Pinball FX2"]
    assert aliases["pinball fx2"] == ["Pinball FX2"]
    assert aliases["pinball fx 2"] == ["Pinball FX2"]
    assert aliases["pinball fx two"] == ["Pinball FX2"]
    assert aliases["fx3"] == ["Pinball FX3"]
    assert aliases["pinball fx3"] == ["Pinball FX3"]
    assert aliases["pinball fx 3"] == ["Pinball FX3"]
    assert aliases["pinball fx three"] == ["Pinball FX3"]
    assert "pinball" not in aliases
    assert "pinball table" not in aliases
    assert aliases["psp"] == ["Sony PSP"]
    assert aliases["sony psp"] == ["Sony PSP"]
    assert aliases["playstation portable"] == ["Sony PSP"]
    assert aliases["psp minis"] == ["Sony PSP Minis"]
    assert aliases["playstation minis"] == ["Sony PSP Minis"]
    assert aliases["tg16"] == ["NEC TurboGrafx-16"]
    assert aliases["pc engine"] == ["NEC TurboGrafx-16"]
    assert aliases["neo geo"] == ["SNK Neo Geo AES"]
    assert aliases["2600"] == ["Atari 2600"]
    assert aliases["atari 2600"] == ["Atari 2600"]
    assert aliases["vcs"] == ["Atari 2600"]
    assert aliases["atari vcs"] == ["Atari 2600"]
    assert aliases["7800"] == ["Atari 7800"]
    assert aliases["atari 7800"] == ["Atari 7800"]
    assert "Sega 32X" in aliases["sega"]
    assert "Sega Genesis" in aliases["sega"]
    assert "Genesis Gun Games" in aliases["sega"]
    assert "Genesis Gun Games" not in aliases.get("nintendo", [])
    assert "dead-alias-test" not in aliases
    assert {
        platform
        for targets in aliases.values()
        for platform in targets
    }.issubset(set(live_platforms))
    assert any(
        "dead-alias-test" in record.message and "Definitely Missing Platform" in record.message
        for record in caplog.records
    )


def test_platform_aliases_prefer_base_wii_when_it_exists():
    """Bare Wii only falls back to Wii Gun Games while base Nintendo Wii is absent."""
    from backend.services.platform_names import build_platform_alias_contract

    aliases = build_platform_alias_contract([
        "Nintendo GameCube",
        "Nintendo Wii",
        "Nintendo Wii U",
        "Wii Gun Games",
    ])

    assert aliases["wii"] == ["Nintendo Wii"]
    assert aliases["nintendo wii"] == ["Nintendo Wii"]
    assert aliases["wii gun games"] == ["Wii Gun Games"]
    assert aliases["wii gun"] == ["Wii Gun Games"]


# =============================================================================
# Tests: POST /launch/{game_id} Endpoint (with timeout and DI)
# =============================================================================


@pytest.mark.asyncio
async def test_launch_game_forbidden_panel(mock_request, mock_services, sample_game):
    """Test /launch endpoint rejects non-LaunchBox panels."""
    mock_request.headers = {"x-panel": "scorekeeper"}  # Wrong panel

    response = await launch_game("test-id", mock_request, services=mock_services)

    assert response.success is False
    assert "Forbidden" in response.message


@pytest.mark.asyncio
async def test_launch_game_throttle(mock_request, mock_services, sample_game, monkeypatch):
    """Test /launch endpoint throttles rapid requests."""
    from backend.routers import launchbox as launchbox_router

    mock_services.parser.get_game_by_id.return_value = sample_game
    mock_services.parser.get_cache_stats.return_value = {"is_mock_data": False}
    parser_mock = Mock()
    parser_mock.get_cache_stats = Mock(return_value={"is_mock_data": False})
    parser_mock.get_game_by_id = Mock(return_value=sample_game)
    launcher_mock = Mock()
    launcher_mock.launch = Mock(return_value=LaunchResponse(
        success=True,
        game_id=sample_game.id,
        game_title=sample_game.title,
        method_used="test",
        message="launched",
    ))
    monkeypatch.setattr(launchbox_router, "parser", parser_mock)
    monkeypatch.setattr(launchbox_router, "launcher", launcher_mock)
    _reset_launch_game_guards(launchbox_router)

    # First launch
    response1 = await launch_game("test-id", mock_request, services=mock_services)

    # Immediate second launch (should be throttled)
    response2 = await launch_game("test-id", mock_request, services=mock_services)

    # Second response should indicate throttling
    assert "wait" in response2.message.lower() or response2.method_used == "throttled"


@pytest.mark.asyncio
async def test_launch_game_mock_mode_rejected(mock_request, mock_services, sample_game, monkeypatch):
    """Test /launch endpoint rejects launches in mock mode."""
    from backend.routers import launchbox as launchbox_router

    # The mock-mode guard reads the module-level parser's cache stats, so patch it
    # there. Disable throttling and clear guard state so this case isn't masked by
    # a leftover throttle window from an earlier launch test using the same game id.
    parser_mock = Mock()
    parser_mock.get_cache_stats = Mock(return_value={"is_mock_data": True})
    parser_mock.get_game_by_id = Mock(return_value=sample_game)
    monkeypatch.setenv("AA_LAUNCH_THROTTLE_SEC", "0")
    monkeypatch.setattr(launchbox_router, "parser", parser_mock)
    _reset_launch_game_guards(launchbox_router)

    response = await launch_game("test-id", mock_request, services=mock_services)

    assert response.success is False
    assert "mock" in response.message.lower()


@pytest.mark.asyncio
async def test_launch_game_not_found(mock_request, mock_services, monkeypatch):
    """Test /launch endpoint handles game not found."""
    from backend.routers import launchbox as launchbox_router

    parser_mock = Mock()
    parser_mock.get_cache_stats = Mock(return_value={"is_mock_data": False})
    parser_mock.get_game_by_id = Mock(return_value=None)
    monkeypatch.setenv("AA_LAUNCH_THROTTLE_SEC", "0")
    monkeypatch.setattr(launchbox_router, "parser", parser_mock)
    _reset_launch_game_guards(launchbox_router)

    mock_services.parser.get_game_by_id.return_value = None
    mock_services.parser.get_cache_stats.return_value = {"is_mock_data": False}

    response = await launch_game("nonexistent-id", mock_request, services=mock_services)

    assert response.success is False
    assert "not found" in response.message.lower()


@pytest.mark.asyncio
async def test_launch_game_unconfirmed_policy_success_skips_current_game_context(
    mock_request,
    mock_services,
    monkeypatch,
    tmp_path,
):
    """Forced policy/direct unconfirmed success should not publish Sam context."""
    from backend.routers import launchbox as launchbox_router

    game = Game(id="policy-game-1", title="Policy Game", platform="Arcade", genre="Action")
    mock_request.app.state.drive_root = tmp_path
    mock_request.headers = {
        "x-panel": "launchbox",
        "x-corr-id": "corr-policy",
        "x-user-profile": "profile-7",
        "x-user-name": "Dad",
        "x-session-owner": "profile-7",
    }
    update_runtime_mock, tracking_service = _patch_current_game_context_deps(
        monkeypatch,
        launchbox_router,
        game,
    )

    launcher_mock = Mock()
    launcher_mock.launch = Mock(return_value=launchbox_router.LaunchResponse(
        success=True,
        game_id=game.id,
        method_used="direct",
        message="direct launch issued",
        game_title=game.title,
    ))
    monkeypatch.setattr(launchbox_router, "launcher", launcher_mock)
    monkeypatch.setattr(
        launchbox_router,
        "_read_routing_policy",
        Mock(return_value={"force_launch_method": {"by_game_id": {game.id: "direct"}}}),
    )
    monkeypatch.setattr(
        launchbox_router,
        "get_plugin_client",
        Mock(return_value=Mock(is_available=Mock(return_value=False))),
    )

    response = await launchbox_router.launch_game(game.id, mock_request, services=mock_services)

    assert response.success is True
    assert response.game_id == game.id
    assert response.method_used == "direct_unconfirmed"
    launcher_mock.launch.assert_called_once_with(game, "direct", None)
    _assert_no_current_game_context(update_runtime_mock, tracking_service)


@pytest.mark.asyncio
async def test_launch_game_plugin_bridge_success_updates_current_game_context(
    mock_request,
    mock_services,
    monkeypatch,
    tmp_path,
):
    """Plugin bridge success should publish LaunchBox identity to Sam context."""
    from backend.routers import launchbox as launchbox_router

    game = Game(id="plugin-game-1", title="Plugin Game", platform="Nintendo Wii U", genre="Party")
    mock_request.app.state.drive_root = tmp_path
    mock_request.headers = {
        "x-panel": "launchbox",
        "x-corr-id": "corr-plugin",
        "x-user-profile": "profile-7",
        "x-user-name": "Dad",
        "x-session-owner": "profile-7",
    }
    update_runtime_mock, tracking_service = _patch_current_game_context_deps(
        monkeypatch,
        launchbox_router,
        game,
    )

    launcher_mock = Mock()
    plugin_mock = Mock()
    plugin_mock.is_available = Mock(return_value=True)
    plugin_mock.launch_game = Mock(return_value={"success": True, "message": "plugin launched"})

    monkeypatch.setattr(launchbox_router, "launcher", launcher_mock)
    monkeypatch.setattr(launchbox_router, "_read_routing_policy", Mock(return_value={}))
    monkeypatch.setattr(launchbox_router, "get_plugin_client", Mock(return_value=plugin_mock))

    response = await launchbox_router.launch_game(game.id, mock_request, services=mock_services)

    assert response.success is True
    assert response.game_id == game.id
    assert response.method_used == "plugin_bridge"
    plugin_mock.launch_game.assert_called_once_with(game.id)
    launcher_mock.launch.assert_not_called()
    _assert_current_game_context(update_runtime_mock, tracking_service, tmp_path, game, "plugin_bridge")


@pytest.mark.asyncio
async def test_launch_game_fallback_success_updates_current_game_context(
    mock_request,
    mock_services,
    monkeypatch,
    tmp_path,
):
    """Fallback launcher success should publish LaunchBox identity to Sam context."""
    from backend.routers import launchbox as launchbox_router

    game = Game(id="fallback-game-1", title="Fallback Game", platform="Nintendo Wii U", genre="Party")
    mock_request.app.state.drive_root = tmp_path
    mock_request.headers = {
        "x-panel": "launchbox",
        "x-corr-id": "corr-fallback",
        "x-user-profile": "profile-7",
        "x-user-name": "Dad",
        "x-session-owner": "profile-7",
    }
    update_runtime_mock, tracking_service = _patch_current_game_context_deps(
        monkeypatch,
        launchbox_router,
        game,
    )

    launcher_mock = Mock()
    launcher_mock.launch = Mock(return_value=launchbox_router.LaunchResponse(
        success=True,
        game_id=game.id,
        method_used="cli_launcher",
        message="fallback launched",
        game_title=game.title,
    ))
    plugin_mock = Mock()
    plugin_mock.is_available = Mock(return_value=False)

    monkeypatch.setattr(launchbox_router, "launcher", launcher_mock)
    monkeypatch.setattr(launchbox_router, "_read_routing_policy", Mock(return_value={}))
    monkeypatch.setattr(launchbox_router, "get_plugin_client", Mock(return_value=plugin_mock))

    response = await launchbox_router.launch_game(game.id, mock_request, services=mock_services)

    assert response.success is True
    assert response.game_id == game.id
    assert response.method_used == "cli_launcher"
    launcher_mock.launch.assert_called_once_with(game, None, None)
    _assert_current_game_context(update_runtime_mock, tracking_service, tmp_path, game, "cli_launcher")


@pytest.mark.asyncio
async def test_launch_game_detected_emulator_fallback_success_updates_current_game_context(
    mock_request,
    mock_services,
    monkeypatch,
    tmp_path,
):
    """Direct-only detected-emulator fallback success should publish LaunchBox identity."""
    from backend.routers import launchbox as launchbox_router

    game = Game(
        id="detected-game-1",
        title="Detected Game",
        platform="Arcade",
        genre="Action",
        rom_path=r"W:\Arcade Assistant Master Build\Roms\MAME\detectedgame.zip",
    )
    mock_request.app.state.drive_root = tmp_path
    mock_request.headers = {
        "x-panel": "launchbox",
        "x-corr-id": "corr-detected",
        "x-user-profile": "profile-7",
        "x-user-name": "Dad",
        "x-session-owner": "profile-7",
    }
    update_runtime_mock, tracking_service = _patch_current_game_context_deps(
        monkeypatch,
        launchbox_router,
        game,
    )

    launcher_mock = Mock()
    launcher_mock.launch = Mock(side_effect=[
        launchbox_router.LaunchResponse(
            success=False,
            game_id=game.id,
            method_used="direct",
            message="direct did not claim",
            game_title=game.title,
        ),
        launchbox_router.LaunchResponse(
            success=True,
            game_id=game.id,
            method_used="detected_emulator",
            message="detected emulator launched",
            game_title=game.title,
            command="A:/Emulators/MAME/mame.exe detectedgame",
        ),
    ])
    plugin_mock = Mock()
    plugin_mock.is_available = Mock(return_value=True)

    monkeypatch.setattr(launchbox_router, "launcher", launcher_mock)
    monkeypatch.setattr(launchbox_router, "_read_routing_policy", Mock(return_value={}))
    monkeypatch.setattr(launchbox_router, "get_plugin_client", Mock(return_value=plugin_mock))
    monkeypatch.setattr(launchbox_router, "_best_effort_find_pid", Mock(return_value=9876))

    response = await launchbox_router.launch_game(game.id, mock_request, services=mock_services)

    assert response.success is True
    assert response.game_id == game.id
    assert response.method_used == "detected_emulator"
    assert response.pid == 9876
    launcher_mock.launch.assert_any_call(game, "direct", None)
    launcher_mock.launch.assert_any_call(game, "detected_emulator", None)
    plugin_mock.launch_game.assert_not_called()
    _assert_current_game_context(update_runtime_mock, tracking_service, tmp_path, game, "detected_emulator")


# =============================================================================
# Tests: Performance Monitoring
# =============================================================================


@pytest.mark.asyncio
async def test_slow_request_warning(mock_services, caplog, monkeypatch):
    """Test slow /games requests trigger a performance warning."""
    import logging
    from backend.routers import launchbox as launchbox_router

    caplog.set_level(logging.WARNING)

    mock_services.parser.get_paginated_games.return_value = {"games": [], "total": 0}

    # Force the measured duration above the 1000ms slow-request threshold without
    # sleeping. get_games() calls time.time() once at entry and once after the parser
    # returns; replace only the module's `time` reference so the global clock is
    # untouched for the rest of the suite.
    clock = iter([1000.0, 1002.5])
    fake_time = Mock()
    fake_time.time = Mock(side_effect=lambda: next(clock, 1002.5))
    monkeypatch.setattr(launchbox_router, "time", fake_time)
    monkeypatch.setattr(
        launchbox_router,
        "run_in_threadpool",
        AsyncMock(side_effect=lambda func, *args, **kwargs: func(*args, **kwargs)),
    )

    await get_games(services=mock_services)

    assert any(
        "Slow /games request" in record.message and record.levelno == logging.WARNING
        for record in caplog.records
    )


# =============================================================================
# Tests: Dependency Override (for testing)
# =============================================================================


@pytest.mark.asyncio
async def test_dependency_override_in_tests():
    """Test that LaunchBoxServices can be overridden in tests."""
    from fastapi import FastAPI, Depends
    from fastapi.testclient import TestClient

    app = FastAPI()

    # Mock endpoint using dependency
    @app.get("/test")
    async def test_endpoint(services: LaunchBoxServices = Depends(get_launchbox_services)):
        return {"parser": services.parser is not None}

    # Override dependency with mock
    mock_services = Mock(spec=LaunchBoxServices)
    mock_services.parser = Mock()

    app.dependency_overrides[get_launchbox_services] = lambda: mock_services

    client = TestClient(app)
    response = client.get("/test")

    assert response.status_code == 200
    assert response.json()["parser"] is True


# =============================================================================
# Edge Cases
# =============================================================================


@pytest.mark.asyncio
async def test_get_games_empty_results(mock_services):
    """Test /games handles an empty library gracefully."""
    mock_services.parser.get_paginated_games.return_value = {"games": [], "total": 0}

    result = await get_games(services=mock_services)

    assert result == {"games": [], "total": 0}


@pytest.mark.asyncio
async def test_get_games_platform_normalization_failure_is_graceful(mock_services, monkeypatch):
    """Test /games still serves results when platform normalization raises."""
    from backend.routers import launchbox as launchbox_router

    mock_services.parser.get_paginated_games.return_value = {"games": [], "total": 0}
    monkeypatch.setattr(
        launchbox_router, "normalize_platform", Mock(side_effect=ValueError("bad platform"))
    )

    # The endpoint swallows normalization errors and forwards the raw platform value.
    result = await get_games(platform="Arcade", services=mock_services)

    assert result == {"games": [], "total": 0}
    assert mock_services.parser.get_paginated_games.call_args.kwargs["platform"] == "Arcade"


@pytest.mark.asyncio
async def test_concurrent_launch_requests(mock_request, mock_services, sample_game, monkeypatch):
    """Test concurrent launch requests are handled correctly (inflight guard)."""
    from backend.routers import launchbox as launchbox_router

    mock_services.parser.get_game_by_id.return_value = sample_game
    mock_services.parser.get_cache_stats.return_value = {"is_mock_data": False}
    parser_mock = Mock()
    parser_mock.get_cache_stats = Mock(return_value={"is_mock_data": False})
    parser_mock.get_game_by_id = Mock(return_value=sample_game)
    launcher_mock = Mock()
    launcher_mock.launch = Mock(return_value=LaunchResponse(
        success=True,
        game_id=sample_game.id,
        game_title=sample_game.title,
        method_used="test",
        message="launched",
    ))
    monkeypatch.setattr(launchbox_router, "parser", parser_mock)
    monkeypatch.setattr(launchbox_router, "launcher", launcher_mock)
    _reset_launch_game_guards(launchbox_router)

    # Simulate concurrent requests
    tasks = [launch_game("test-id", mock_request, services=mock_services) for _ in range(3)]

    results = await asyncio.gather(*tasks)

    # At least one should be throttled or in-flight
    throttled = sum(
        1 for r in results if r.method_used in ("throttled", "inflight") or not r.success
    )
    assert throttled >= 1  # Some requests should be rejected


@pytest.mark.asyncio
async def test_launchbox_panel_prefers_direct_for_type_x_records_current_game_context(mock_request, mock_services, monkeypatch):
    """LaunchBox panel should still use direct launch for Type X games when a PID is confirmed."""
    from backend.routers import launchbox as launchbox_router

    game = Game(
        id="typex-1",
        title="Type X Test",
        platform="Taito Type X",
        year=2007,
        genre="Action",
        application_path="Games/TypeX/TestGame.exe",
    )
    parser_mock = Mock()
    parser_mock.get_cache_stats = Mock(return_value={"is_mock_data": False})
    parser_mock.get_game_by_id = Mock(return_value=game)
    mock_request.headers = {
        "x-panel": "launchbox",
        "x-corr-id": "corr-direct",
        "x-user-profile": "profile-7",
        "x-user-name": "Dad",
        "x-session-owner": "profile-7",
    }

    launcher_mock = Mock()
    launcher_mock.launch = Mock(return_value=launchbox_router.LaunchResponse(
        success=True,
        game_id=game.id,
        method_used="direct",
        message="Launched Type X Test via direct",
        game_title=game.title,
        command="A:/Emulators/TeknoParrot/TeknoParrotUi.exe --profile=TypeX.xml",
    ))

    plugin_mock = Mock()
    plugin_mock.is_available = Mock(return_value=True)
    plugin_mock.launch_game = Mock(return_value={"success": True, "message": "plugin launch should be bypassed"})

    monkeypatch.setenv("AA_LAUNCH_THROTTLE_SEC", "0")
    monkeypatch.setattr(launchbox_router, "parser", parser_mock)
    monkeypatch.setattr(launchbox_router, "launcher", launcher_mock)
    monkeypatch.setattr(launchbox_router, "get_plugin_client", Mock(return_value=plugin_mock))
    monkeypatch.setattr(launchbox_router, "_read_routing_policy", Mock(return_value={}))
    monkeypatch.setattr(launchbox_router, "_log_launch_event", Mock())
    monkeypatch.setattr(launchbox_router, "log_decision", Mock())
    update_runtime_mock = Mock()
    tracking_service = Mock()
    monkeypatch.setattr(launchbox_router, "update_runtime_state", update_runtime_mock)
    monkeypatch.setattr(launchbox_router, "get_score_tracking_service", Mock(return_value=tracking_service))
    monkeypatch.setattr(launchbox_router, "_best_effort_find_pid", Mock(return_value=4321))
    from backend.services import game_lifecycle
    monkeypatch.setattr(game_lifecycle, "track_game_launch", Mock())
    monkeypatch.setattr(
        launchbox_router,
        "run_in_threadpool",
        AsyncMock(side_effect=lambda func, *args, **kwargs: func(*args, **kwargs)),
    )

    for attr in ("_last_launch", "_inflight", "_last_ahk_launch"):
        if hasattr(launchbox_router.launch_game, attr):
            delattr(launchbox_router.launch_game, attr)

    response = await launchbox_router.launch_game(game.id, mock_request, services=mock_services)

    assert response.success is True
    assert response.method_used == "direct"
    assert response.pid == 4321
    launcher_mock.launch.assert_called_once_with(game, "direct", None)
    plugin_mock.launch_game.assert_not_called()
    _assert_current_game_context(update_runtime_mock, tracking_service, Path("/tmp"), game, "direct")


@pytest.mark.asyncio
async def test_launchbox_panel_downgrades_unverified_direct_launch_skips_current_game_context(mock_request, mock_services, monkeypatch):
    """LoRa should not announce a launch when the backend cannot confirm the spawned process."""
    from backend.routers import launchbox as launchbox_router

    game = Game(
        id="mvc-dc-1",
        title="Marvel vs. Capcom",
        platform="Sega Dreamcast",
        year=1999,
        genre="Fighting",
        application_path="Games/Dreamcast/MarvelVsCapcom.chd",
    )
    parser_mock = Mock()
    parser_mock.get_cache_stats = Mock(return_value={"is_mock_data": False})
    parser_mock.get_game_by_id = Mock(return_value=game)

    launcher_mock = Mock()
    launcher_mock.launch = Mock(return_value=launchbox_router.LaunchResponse(
        success=True,
        game_id=game.id,
        method_used="direct",
        message="Launched Marvel vs. Capcom via direct",
        game_title=game.title,
        command="W:/Emulators/redream/redream.exe W:/Roms/Dreamcast/MarvelVsCapcom.chd",
    ))

    monkeypatch.setenv("AA_LAUNCH_THROTTLE_SEC", "0")
    monkeypatch.setattr(launchbox_router, "parser", parser_mock)
    monkeypatch.setattr(launchbox_router, "launcher", launcher_mock)
    monkeypatch.setattr(launchbox_router, "get_plugin_client", Mock(return_value=Mock(is_available=Mock(return_value=False))))
    monkeypatch.setattr(launchbox_router, "_read_routing_policy", Mock(return_value={}))
    monkeypatch.setattr(launchbox_router, "_log_launch_event", Mock())
    monkeypatch.setattr(launchbox_router, "log_decision", Mock())
    update_runtime_mock = Mock()
    tracking_service = Mock()
    monkeypatch.setattr(launchbox_router, "update_runtime_state", update_runtime_mock)
    monkeypatch.setattr(launchbox_router, "get_score_tracking_service", Mock(return_value=tracking_service))
    monkeypatch.setattr(launchbox_router, "_best_effort_find_pid", Mock(return_value=None))
    monkeypatch.setattr(
        launchbox_router,
        "run_in_threadpool",
        AsyncMock(side_effect=lambda func, *args, **kwargs: func(*args, **kwargs)),
    )

    for attr in ("_last_launch", "_inflight", "_last_ahk_launch"):
        if hasattr(launchbox_router.launch_game, attr):
            delattr(launchbox_router.launch_game, attr)

    response = await launchbox_router.launch_game(game.id, mock_request, services=mock_services)

    assert response.success is True
    assert response.method_used == "direct_unconfirmed"
    assert "could not be confirmed" in response.message.lower()
    _assert_no_current_game_context(update_runtime_mock, tracking_service)


@pytest.mark.asyncio
async def test_launchbox_panel_gamecube_stops_after_direct_failure(mock_request, mock_services, monkeypatch):
    """GameCube/Wii should never fan out past the canonical Dolphin direct path."""
    from backend.routers import launchbox as launchbox_router

    game = Game(
        id="gc-1",
        title="Mario Kart: Double Dash!!",
        platform="Nintendo GameCube",
        year=2003,
        genre="Racing",
        application_path="Games/GameCube/Mario Kart - Double Dash!!.gcz",
    )
    parser_mock = Mock()
    parser_mock.get_cache_stats = Mock(return_value={"is_mock_data": False})
    parser_mock.get_game_by_id = Mock(return_value=game)

    launcher_mock = Mock()
    launcher_mock.launch = Mock(return_value=launchbox_router.LaunchResponse(
        success=False,
        game_id=game.id,
        method_used="none",
        message="direct: MISSING-EMU: Dolphin not found",
        game_title=game.title,
    ))

    plugin_mock = Mock()
    plugin_mock.is_available = Mock(return_value=True)
    plugin_mock.launch_game = Mock(return_value={"success": True, "message": "should not run"})

    monkeypatch.setenv("AA_LAUNCH_THROTTLE_SEC", "0")
    monkeypatch.setattr(launchbox_router, "parser", parser_mock)
    monkeypatch.setattr(launchbox_router, "launcher", launcher_mock)
    monkeypatch.setattr(launchbox_router, "get_plugin_client", Mock(return_value=plugin_mock))
    monkeypatch.setattr(launchbox_router, "_read_routing_policy", Mock(return_value={}))
    monkeypatch.setattr(launchbox_router, "_log_launch_event", Mock())
    monkeypatch.setattr(launchbox_router, "log_decision", Mock())
    monkeypatch.setattr(launchbox_router, "update_runtime_state", Mock())
    monkeypatch.setattr(
        launchbox_router,
        "run_in_threadpool",
        AsyncMock(side_effect=lambda func, *args, **kwargs: func(*args, **kwargs)),
    )

    for attr in ("_last_launch", "_inflight", "_last_ahk_launch"):
        if hasattr(launchbox_router.launch_game, attr):
            delattr(launchbox_router.launch_game, attr)

    response = await launchbox_router.launch_game(game.id, mock_request, services=mock_services)

    assert response.success is False
    assert response.method_used == "direct_failed"
    assert "direct dolphin launch failed" in response.message.lower()
    launcher_mock.launch.assert_called_once_with(game, "direct", None)
    plugin_mock.launch_game.assert_not_called()


@pytest.mark.asyncio
async def test_launchbox_panel_ps2_stops_after_direct_failure(mock_request, mock_services, monkeypatch):
    """PS2 must stay on the direct PCSX2 lane and never fall through to plugin launch."""
    from backend.routers import launchbox as launchbox_router

    game = Game(
        id="ps2-1",
        title="Gran Turismo 4",
        platform="Sony PlayStation 2",
        year=2004,
        genre="Racing",
        application_path="Games/Sony PlayStation 2/Gran Turismo 4.iso",
    )
    parser_mock = Mock()
    parser_mock.get_cache_stats = Mock(return_value={"is_mock_data": False})
    parser_mock.get_game_by_id = Mock(return_value=game)

    launcher_mock = Mock()
    launcher_mock.launch = Mock(return_value=launchbox_router.LaunchResponse(
        success=False,
        game_id=game.id,
        method_used="none",
        message="direct: MISSING-EMU: PCSX2 not found",
        game_title=game.title,
    ))

    plugin_mock = Mock()
    plugin_mock.is_available = Mock(return_value=True)
    plugin_mock.launch_game = Mock(return_value={"success": True, "message": "should not run"})

    monkeypatch.setenv("AA_LAUNCH_THROTTLE_SEC", "0")
    monkeypatch.setattr(launchbox_router, "parser", parser_mock)
    monkeypatch.setattr(launchbox_router, "launcher", launcher_mock)
    monkeypatch.setattr(launchbox_router, "get_plugin_client", Mock(return_value=plugin_mock))
    monkeypatch.setattr(launchbox_router, "_read_routing_policy", Mock(return_value={}))
    monkeypatch.setattr(launchbox_router, "_log_launch_event", Mock())
    monkeypatch.setattr(launchbox_router, "log_decision", Mock())
    monkeypatch.setattr(launchbox_router, "update_runtime_state", Mock())
    monkeypatch.setattr(
        launchbox_router,
        "run_in_threadpool",
        AsyncMock(side_effect=lambda func, *args, **kwargs: func(*args, **kwargs)),
    )

    for attr in ("_last_launch", "_inflight", "_last_ahk_launch"):
        if hasattr(launchbox_router.launch_game, attr):
            delattr(launchbox_router.launch_game, attr)

    response = await launchbox_router.launch_game(game.id, mock_request, services=mock_services)

    assert _launchbox_prefers_direct(game) is True
    assert _launchbox_requires_canonical_direct(game) is True
    assert response.success is False
    assert response.method_used == "direct_failed"
    assert "direct pcsx2 launch failed" in response.message.lower()
    launcher_mock.launch.assert_called_once_with(game, "direct", None)
    plugin_mock.launch_game.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("platform", "title", "message_fragment"),
    [
        ("Sony PSP", "Tekken 6", "direct ppsspp launch failed"),
        ("Sony PSP Minis", "History: Ice Road Truckers", "direct ppsspp launch failed"),
        ("Sega Dreamcast", "Crazy Taxi", "direct redream launch failed"),
        ("Nintendo Wii U", "Mario Kart 8", "direct cemu launch failed"),
        ("Sony Playstation", "Tekken 3", "direct duckstation launch failed"),
        ("Sony Playstation 3", "God of War III", "direct rpcs3 launch failed"),
        ("Sega Naomi", "Marvel vs. Capcom 2: New Age of Heroes", "direct retroarch flycast launch failed"),
    ],
)
async def test_launchbox_panel_canonical_direct_platforms_stop_after_direct_failure(
    mock_request,
    mock_services,
    monkeypatch,
    platform,
    title,
    message_fragment,
):
    """Canonical direct lanes must fail loud instead of falling into plugin launch."""
    from backend.routers import launchbox as launchbox_router

    game = Game(
        id=f"{platform.lower().replace(' ', '-')}-1",
        title=title,
        platform=platform,
        year=2009,
        genre="Action",
        application_path=f"Games/{platform}/{title}.iso",
    )
    parser_mock = Mock()
    parser_mock.get_cache_stats = Mock(return_value={"is_mock_data": False})
    parser_mock.get_game_by_id = Mock(return_value=game)

    launcher_mock = Mock()
    launcher_mock.launch = Mock(return_value=launchbox_router.LaunchResponse(
        success=False,
        game_id=game.id,
        method_used="none",
        message="direct: MISSING-EMU: PPSSPP not found",
        game_title=game.title,
    ))

    plugin_mock = Mock()
    plugin_mock.is_available = Mock(return_value=True)
    plugin_mock.launch_game = Mock(return_value={"success": True, "message": "should not run"})

    monkeypatch.setenv("AA_LAUNCH_THROTTLE_SEC", "0")
    monkeypatch.setattr(launchbox_router, "parser", parser_mock)
    monkeypatch.setattr(launchbox_router, "launcher", launcher_mock)
    monkeypatch.setattr(launchbox_router, "get_plugin_client", Mock(return_value=plugin_mock))
    monkeypatch.setattr(launchbox_router, "_read_routing_policy", Mock(return_value={}))
    monkeypatch.setattr(launchbox_router, "_log_launch_event", Mock())
    monkeypatch.setattr(launchbox_router, "log_decision", Mock())
    monkeypatch.setattr(launchbox_router, "update_runtime_state", Mock())
    monkeypatch.setattr(
        launchbox_router,
        "run_in_threadpool",
        AsyncMock(side_effect=lambda func, *args, **kwargs: func(*args, **kwargs)),
    )

    for attr in ("_last_launch", "_inflight", "_last_ahk_launch"):
        if hasattr(launchbox_router.launch_game, attr):
            delattr(launchbox_router.launch_game, attr)

    response = await launchbox_router.launch_game(game.id, mock_request, services=mock_services)

    assert _launchbox_prefers_direct(game) is True
    assert _launchbox_requires_canonical_direct(game) is True
    assert response.success is False
    assert response.method_used == "direct_failed"
    assert message_fragment in response.message.lower()
    launcher_mock.launch.assert_called_once_with(game, "direct", None)
    plugin_mock.launch_game.assert_not_called()


def test_pcsx2_adapter_is_registered_for_direct_ps2_launch():
    """PCSX2 must be available to the direct launcher without cabinet env toggles."""
    adapter_names = {getattr(adapter, "__name__", "") for adapter in LAUNCH_ADAPTERS}
    assert "backend.services.adapters.pcsx2_adapter" in adapter_names


def test_ppsspp_adapter_is_registered_for_direct_psp_launch():
    """PPSSPP must be available to the direct launcher for PSP and PSP Minis."""
    adapter_names = {getattr(adapter, "__name__", "") for adapter in LAUNCH_ADAPTERS}
    assert "backend.services.adapters.ppsspp_adapter" in adapter_names


def test_cemu_adapter_is_registered_for_direct_wii_u_launch():
    """Cemu must be available to the direct launcher for Nintendo Wii U."""
    adapter_names = {getattr(adapter, "__name__", "") for adapter in LAUNCH_ADAPTERS}
    assert "backend.services.adapters.cemu_adapter" in adapter_names


def test_rpcs3_adapter_is_registered_for_direct_ps3_launch():
    """RPCS3 must be available to the direct launcher for base PS3 games."""
    adapter_names = {getattr(adapter, "__name__", "") for adapter in LAUNCH_ADAPTERS}
    assert "backend.services.adapters.rpcs3_adapter" in adapter_names


def test_cemu_adapter_manifest_game_flag_is_not_duplicated(tmp_path, monkeypatch):
    """LaunchBox Cemu flags may include -g, but the adapter must own the ROM value."""
    from backend.services.adapters import cemu_adapter

    cemu_exe = tmp_path / "Cemu.exe"
    cemu_exe.write_text("", encoding="utf-8")
    rom_path = tmp_path / "Turbo.rpx"
    rom_path.write_text("", encoding="utf-8")
    game = Game(
        id="wiiu-mario-kart-8",
        title="Mario Kart 8",
        platform="Nintendo Wii U",
        application_path=str(rom_path),
    )

    monkeypatch.setattr(cemu_adapter, "resolve_runtime_path", Mock(return_value=cemu_exe))

    cfg = cemu_adapter.resolve(
        game,
        {"emulators": {"cemu": {"exe": "${AA_DRIVE_ROOT}/LaunchBox/Emulators/cemu_1.26.2/Cemu.exe", "flags": ["-f", "-g"]}}},
    )

    assert cfg["exe"] == str(cemu_exe)
    assert cfg["args"].count("-g") == 1
    assert cfg["args"] == ["-f", "-g", str(rom_path)]


def test_game_launcher_routes_ps2_direct_without_global_direct_toggle(monkeypatch):
    """PS2 direct-only routing must not depend on the global direct flag."""
    from backend.services.launcher import GameLauncher

    game = Game(
        id="ps2-direct-1",
        title="Gran Turismo 4",
        platform="Sony PlayStation 2",
        application_path="Games/Sony PlayStation 2/Gran Turismo 4.iso",
    )
    launcher = object.__new__(GameLauncher)
    fallback_method = Mock(return_value={"success": True, "message": "should not run"})

    monkeypatch.setenv("AA_DEV_MODE", "false")
    launcher._get_launch_methods = Mock(return_value=[
        ("plugin", fallback_method),
        ("launchbox", fallback_method),
    ])
    launcher._get_routing_policy = Mock(return_value={})
    launcher._should_prefer_retroarch_direct = Mock(return_value=False)
    launcher._launch_direct = Mock(return_value={
        "success": True,
        "command": "pcsx2-qt.exe -batch game.iso",
        "pid": 4242,
    })

    response = launcher.launch(game)

    assert response.success is True
    assert response.method_used == "direct"
    assert "pcsx2-qt.exe" in response.command
    launcher._launch_direct.assert_called_once_with(game, None)
    fallback_method.assert_not_called()


def test_game_launcher_routes_ps3_direct_without_global_direct_toggle(monkeypatch):
    """PS3 direct-only routing must not depend on the global direct flag."""
    from backend.services.launcher import GameLauncher

    game = Game(
        id="ps3-direct-1",
        title="God of War III",
        platform="Sony Playstation 3",
        application_path="Games/Sony Playstation 3/God Of War 3/PS3_GAME/USRDIR/EBOOT.BIN",
    )
    launcher = object.__new__(GameLauncher)
    fallback_method = Mock(return_value={"success": True, "message": "should not run"})

    monkeypatch.setenv("AA_DEV_MODE", "false")
    launcher._get_launch_methods = Mock(return_value=[
        ("plugin", fallback_method),
        ("launchbox", fallback_method),
    ])
    launcher._get_routing_policy = Mock(return_value={})
    launcher._should_prefer_retroarch_direct = Mock(return_value=False)
    launcher._should_preserve_launchbox_metadata_lane = Mock(return_value=False)
    launcher._launch_direct = Mock(return_value={
        "success": True,
        "command": "rpcs3.exe EBOOT.BIN",
        "pid": 4333,
    })

    response = launcher.launch(game)

    assert response.success is True
    assert response.method_used == "direct"
    assert "rpcs3.exe" in response.command
    launcher._launch_direct.assert_called_once_with(game, None)
    fallback_method.assert_not_called()


@pytest.mark.asyncio
async def test_launchbox_only_platform_is_not_reported_as_launch(mock_request, mock_services, monkeypatch):
    """LaunchBox-only platforms should not return a success signal to the LoRa panel."""
    from backend.routers import launchbox as launchbox_router

    game = Game(
        id="daphne-native-1",
        title="Dragon's Lair",
        platform="Daphne",
        year=1983,
        genre="Laserdisc",
        application_path="Games/Daphne/dragonslair.txt",
    )
    parser_mock = Mock()
    parser_mock.get_cache_stats = Mock(return_value={"is_mock_data": False})
    parser_mock.get_game_by_id = Mock(return_value=game)

    monkeypatch.setenv("AA_LAUNCH_THROTTLE_SEC", "0")
    monkeypatch.setattr(launchbox_router, "parser", parser_mock)
    monkeypatch.setattr(launchbox_router, "log_decision", Mock())

    for attr in ("_last_launch", "_inflight", "_last_ahk_launch"):
        if hasattr(launchbox_router.launch_game, attr):
            delattr(launchbox_router.launch_game, attr)

    response = await launchbox_router.launch_game(game.id, mock_request, services=mock_services)

    assert response.success is False
    assert response.method_used == "launchbox_only"
    assert "native launchbox frontend" in response.message.lower()
