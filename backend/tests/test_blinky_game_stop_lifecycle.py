from datetime import datetime, timedelta, timezone
from pathlib import Path
import asyncio


def _fresh_manager(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    BlinkyProcessManager._instance = None
    monkeypatch.setattr(BlinkyProcessManager, "_migrate_settings_ini", lambda self: None)
    manager = BlinkyProcessManager.get_instance()
    manager._is_running = False

    async def _noop_ensure():
        return None

    # Session bootstrapping has its own tests below; the lifecycle tests here
    # pin stop/idempotency semantics in isolation (and must never touch the
    # real LEDBlinky install through the auto-ensure path).
    monkeypatch.setattr(manager, "_ensure_frontend_session", _noop_ensure)
    return manager


def test_manager_initialization_does_not_mutate_settings(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    BlinkyProcessManager._instance = None

    def fail_if_called(_self):
        raise AssertionError("Settings.ini migration must not run during manager construction")

    monkeypatch.setattr(BlinkyProcessManager, "_migrate_settings_ini", fail_if_called)
    manager = BlinkyProcessManager.get_instance()

    assert manager.get_status()["config_migrated"] is False


async def test_system_start_launches_long_lived_primary_without_waiting_for_exit(monkeypatch):
    from backend.services import blinky_service

    manager = _fresh_manager(monkeypatch)
    launches = []
    monkeypatch.setattr(blinky_service, "find_ledblinky_processes", lambda: [])

    async def fake_launch_primary():
        launches.append("primary")
        return True, "OK"

    monkeypatch.setattr(manager, "_launch_primary", fake_launch_primary)

    result = await manager.system_start()

    assert result["success"] is True
    assert result["recovery"] is None
    assert launches == ["primary"]
    assert manager._is_running is True


async def test_system_start_replaces_primary_that_cannot_accept_handoffs(monkeypatch):
    from backend.services import blinky_service

    manager = _fresh_manager(monkeypatch)
    calls = []
    monkeypatch.setattr(
        blinky_service,
        "find_ledblinky_processes",
        lambda: [{"pid": 123, "path": str(manager.executable_path)}],
    )

    async def fake_run_cli(*args, timeout=5.0):
        calls.append(("probe", args))
        return False, "Timeout"

    async def fake_terminate():
        calls.append(("terminate", 123))
        return {"success": True, "terminated": [123], "failures": []}

    async def fake_launch_primary():
        calls.append(("launch", "1"))
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    monkeypatch.setattr(manager, "_terminate_stale_vendor_processes", fake_terminate)
    monkeypatch.setattr(manager, "_launch_primary", fake_launch_primary)

    result = await manager.system_start()

    assert result["success"] is True
    assert result["recovery"]["terminated"] == [123]
    assert calls == [("probe", ("1",)), ("terminate", 123), ("launch", "1")]


async def test_game_stop_invokes_command_4_after_game_launch_without_frontend_running(monkeypatch):
    manager = _fresh_manager(monkeypatch)
    calls = []

    async def fake_run_cli(*args, timeout=5.0):
        calls.append(args)
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)

    launch = await manager.game_launch("sf2", "MAME")
    assert launch["success"] is True
    assert manager._is_running is False
    assert manager.get_status()["game_lighting_active"] is True
    assert calls == [("sf2", "MAME")]

    stop = await manager.game_stop()

    assert stop["success"] is True
    assert stop.get("noop") is not True
    assert calls[-1] == ("4",)
    assert manager.get_status()["current_game"] is None
    assert manager.get_status()["game_lighting_active"] is False


async def test_repeated_game_stop_is_idempotent(monkeypatch):
    manager = _fresh_manager(monkeypatch)
    calls = []

    async def fake_run_cli(*args, timeout=5.0):
        calls.append(args)
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)

    await manager.game_launch("sf2", "MAME")
    first = await manager.game_stop()
    second = await manager.game_stop()

    assert first["success"] is True
    assert second["success"] is True
    assert second["noop"] is True
    assert calls == [("sf2", "MAME"), ("4",)]
    assert manager.get_status()["current_game"] is None
    assert manager.get_status()["game_lighting_active"] is False


async def test_game_stop_no_active_game_does_not_run_vendor_command(monkeypatch):
    manager = _fresh_manager(monkeypatch)
    calls = []

    async def fake_run_cli(*args, timeout=5.0):
        calls.append(args)
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)

    stop = await manager.game_stop()

    assert stop["success"] is True
    assert stop["noop"] is True
    assert calls == []


async def test_stop_effects_sends_all_off_even_when_animation_stop_times_out(monkeypatch):
    manager = _fresh_manager(monkeypatch)
    calls = []

    async def fake_run_cli(*args, timeout=5.0):
        calls.append(args)
        if args == ("11",):
            return False, "Timeout"
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)

    result = await manager.stop_effects()

    assert result["success"] is True
    assert result["cleared"] is True
    assert result["animation"]["success"] is False
    assert result["warning"] == "Animation stop reported Timeout, but all-off was sent to the LED-Wiz outputs."
    assert [call[0] for call in calls] == ["14", "11", "14"]


async def test_mapped_solid_color_uses_board_qualified_rgb_outputs(monkeypatch):
    manager = _fresh_manager(monkeypatch)
    calls = []

    async def fake_run_cli(*args, timeout=5.0):
        calls.append((args, timeout))
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)

    result = await manager.set_mapped_solid_color(
        "#8040ff",
        {
            "p1.button1": {"device_id": "1", "channel": 99},
            "p1.button1.red": {"device_id": "ledwiz_0", "channel": 1},
            "p1.button1.green": {"device_id": "ledwiz_0", "channel": 2},
            "p1.button1.blue": {"device_id": "ledwiz_0", "channel": 3},
            "aux.1.blue": {"device_id": "ledwiz_2", "channel": 9},
        },
    )

    assert result["success"] is True
    assert result["event"] == "solid_color"
    assert result["mapped_outputs"] == 4
    assert result["controllers"] == [1, 3]
    assert calls == [
        (
            ("14", "LW,1,1,24|LW,1,2,12|LW,1,3,48|LW,3,9,48"),
            10.0,
        )
    ]


async def test_pid_tracked_game_exit_calls_blinky_game_stop(monkeypatch):
    from backend.services import game_lifecycle as lifecycle
    from backend.services.game_lifecycle import GameLifecycleService, TrackedGame

    class FakeArbiter:
        def __init__(self):
            self.released = []

        async def release(self, priority):
            self.released.append(priority)

    class FakeBlinky:
        def __init__(self):
            self.stop_calls = 0

        def has_game_lighting_state(self):
            return True

        async def game_stop(self):
            self.stop_calls += 1
            return {"success": True, "event": "game_stop"}

    class FakeTrackingService:
        def close_session(self, **_kwargs):
            return None

    fake_arbiter = FakeArbiter()
    fake_blinky = FakeBlinky()

    monkeypatch.setattr(lifecycle, "get_led_arbiter", lambda: fake_arbiter)
    monkeypatch.setattr(lifecycle.BlinkyProcessManager, "get_instance", staticmethod(lambda: fake_blinky))
    monkeypatch.setattr(lifecycle, "get_drive_root", lambda context=None: Path("W:/Arcade Assistant Master Build"))
    monkeypatch.setattr(lifecycle, "get_score_tracking_service", lambda _root: FakeTrackingService())

    service = GameLifecycleService()

    async def no_vision(_tracked):
        return None

    async def no_log(_tracked, _duration):
        return None

    monkeypatch.setattr(service, "_trigger_vision_capture", no_vision)
    monkeypatch.setattr(service, "_log_game_session", no_log)

    tracked = TrackedGame(
        game_id="sf2",
        game_title="Street Fighter II",
        platform="Arcade",
        pid=12345,
        emulator="MAME",
        rom_name="sf2",
        started_at=datetime.now(timezone.utc) - timedelta(seconds=60),
    )

    await service._on_game_exit(tracked)

    assert fake_arbiter.released == [lifecycle.LEDPriority.GAME]
    assert fake_blinky.stop_calls == 1


async def test_track_game_launches_blinky_when_process_running_but_manager_flag_false(monkeypatch):
    from backend.services import game_lifecycle as lifecycle
    from backend.services.game_lifecycle import GameLifecycleService

    launched = []
    tasks = []
    original_create_task = asyncio.create_task

    class FakeArbiter:
        async def claim(self, *_args, **_kwargs):
            return None

        def set_fire_callback(self, _callback):
            return None

    class FakeBlinky:
        _is_running = False
        is_available = True

        def get_status(self):
            return {"process_running": True, "is_running": True}

        async def game_launch(self, rom, emulator):
            launched.append((rom, emulator))
            return {"success": True, "event": "game_launch"}

    class FakeTrackingService:
        def record_launch(self, _event):
            return {"session_id": "session-test"}

    def capture_task(coro):
        task = original_create_task(coro)
        tasks.append(task)
        return task

    monkeypatch.setattr(lifecycle.asyncio, "create_task", capture_task)
    monkeypatch.setattr(lifecycle, "get_led_arbiter", lambda: FakeArbiter())
    monkeypatch.setattr(lifecycle.BlinkyProcessManager, "get_instance", staticmethod(lambda: FakeBlinky()))
    monkeypatch.setattr(lifecycle, "get_drive_root", lambda context=None: Path("W:/Arcade Assistant Master Build"))
    monkeypatch.setattr(lifecycle, "get_score_tracking_service", lambda _root: FakeTrackingService())

    service = GameLifecycleService()
    service._led_callback_registered = True
    service.track_game(
        game_id="sf2",
        game_title="Street Fighter II",
        platform="Arcade MAME",
        pid=12345,
        emulator="MAME",
        rom_name="sf2",
    )

    await asyncio.gather(*tasks)

    assert launched == [("sf2", "MAME")]


# =============================================================================
# Emulator vocabulary coercion + FE session self-ensure (LED-IDENTITY-1)
#
# WHY: the wizard configures LEDBlinky with a fixed emulator vocabulary (this
# cabinet: MAME and OTHER). Sending LaunchBox core names like 'Nestopia' or
# 'Stella' landed every non-MAME game in UnknownGames.dat with no lighting,
# and game-launch lighting was silently skipped because nothing ever
# established the FE session (2026-07-19).
# =============================================================================

CONTROLS_XML = """<ledControls>
  <emulator emuname="MAME" emuDesc="MAME Defaults and Control Overrides"></emulator>
  <emulator emuname="OTHER" emuDesc=""></emulator>
</ledControls>
"""


def _vocab_manager(monkeypatch, tmp_path, controls_xml=CONTROLS_XML):
    from backend.services.blinky_service import BlinkyProcessManager

    BlinkyProcessManager._instance = None
    monkeypatch.setattr(BlinkyProcessManager, "_migrate_settings_ini", lambda self: None)

    ledblinky_dir = tmp_path / "LEDBlinky"
    ledblinky_dir.mkdir(parents=True, exist_ok=True)
    exe = ledblinky_dir / "LEDBlinky.exe"
    exe.write_text("stub", encoding="utf-8")
    if controls_xml is not None:
        (ledblinky_dir / "LEDBlinkyControls.xml").write_text(controls_xml, encoding="utf-8")

    monkeypatch.setattr(
        BlinkyProcessManager, "executable_path", property(lambda self: exe)
    )

    manager = BlinkyProcessManager.get_instance()
    manager._is_running = False
    return manager


def _record_run_cli(monkeypatch, manager):
    calls = []

    async def fake_run_cli(*args, timeout=5.0):
        calls.append(tuple(args))
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    return calls


def _skip_session_ensure(monkeypatch, manager):
    async def _noop():
        return None

    monkeypatch.setattr(manager, "_ensure_frontend_session", _noop)


async def test_game_launch_coerces_unconfigured_emulator_to_other(monkeypatch, tmp_path):
    manager = _vocab_manager(monkeypatch, tmp_path)
    calls = _record_run_cli(monkeypatch, manager)
    _skip_session_ensure(monkeypatch, manager)

    result = await manager.game_launch("10-Yard Fight (USA, Europe)", "Nestopia")

    assert result["success"] is True
    assert result["emulator"] == "OTHER"
    assert calls == [("10-Yard Fight (USA, Europe)", "OTHER")]


async def test_game_launch_keeps_configured_emulator_and_casing(monkeypatch, tmp_path):
    manager = _vocab_manager(monkeypatch, tmp_path)
    calls = _record_run_cli(monkeypatch, manager)
    _skip_session_ensure(monkeypatch, manager)

    result = await manager.game_launch("sf2", "mame")

    assert result["emulator"] == "MAME"
    assert calls == [("sf2", "MAME")]


async def test_missing_vocabulary_passes_emulator_through(monkeypatch, tmp_path):
    manager = _vocab_manager(monkeypatch, tmp_path, controls_xml=None)
    calls = _record_run_cli(monkeypatch, manager)
    _skip_session_ensure(monkeypatch, manager)

    await manager.game_launch("some rom", "Nestopia")

    assert calls == [("some rom", "Nestopia")]


async def test_game_selected_reports_coerced_emulator(monkeypatch, tmp_path):
    manager = _vocab_manager(monkeypatch, tmp_path)
    _record_run_cli(monkeypatch, manager)

    result = await manager.game_selected("Adventure (USA)", "Stella")

    assert result["emulator"] == "OTHER"
    assert manager._pending_game == ("Adventure (USA)", "OTHER")


async def test_game_launch_establishes_frontend_session_first(monkeypatch, tmp_path):
    from backend.services import blinky_service

    manager = _vocab_manager(monkeypatch, tmp_path)
    order = []

    async def fake_run_cli(*args, timeout=5.0):
        order.append(("cli", tuple(args)))
        return True, "OK"

    async def fake_system_start():
        order.append(("system_start",))
        manager._is_running = True
        return {"success": True, "event": "system_start", "message": "OK"}

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    monkeypatch.setattr(manager, "system_start", fake_system_start)
    monkeypatch.setattr(blinky_service, "find_ledblinky_processes", lambda: [])

    await manager.game_launch("sf2", "MAME")

    assert order[0] == ("system_start",)
    assert order[1] == ("cli", ("sf2", "MAME"))


async def test_game_launch_skips_session_start_when_already_running(monkeypatch, tmp_path):
    from backend.services import blinky_service

    manager = _vocab_manager(monkeypatch, tmp_path)
    manager._is_running = True
    calls = _record_run_cli(monkeypatch, manager)

    async def fail_system_start():
        raise AssertionError("system_start must not run when the FE session is active")

    monkeypatch.setattr(manager, "system_start", fail_system_start)
    monkeypatch.setattr(blinky_service, "find_ledblinky_processes", lambda: [])

    await manager.game_launch("sf2", "MAME")

    assert calls == [("sf2", "MAME")]
