from datetime import datetime, timedelta, timezone
from pathlib import Path


def _fresh_manager(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    BlinkyProcessManager._instance = None
    monkeypatch.setattr(BlinkyProcessManager, "_migrate_settings_ini", lambda self: None)
    manager = BlinkyProcessManager.get_instance()
    manager._is_running = False
    return manager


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
