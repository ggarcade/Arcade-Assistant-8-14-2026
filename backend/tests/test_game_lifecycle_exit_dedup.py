from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.routers import game_lifecycle as lifecycle_router
from backend.services import game_lifecycle as lifecycle_service
from backend.services.game_lifecycle import GameLifecycleService, TrackedGame


class SharedTrackingService:
    def __init__(self):
        self.session = {
            "session_id": "shared-session",
            "game_id": "game-1",
            "title": "Nintendo Land",
            "platform": "Nintendo Wii U",
            "rom_name": "nintendoland",
            "strategy": {"primary": "vision", "fallback": "manual_only"},
        }
        self.close_calls = 0
        self.auto_capture_calls = 0
        self.pending_review_calls = 0
        self.failure_calls = 0

    def close_session(self, **_kwargs):
        self.close_calls += 1
        if self.session is None:
            return None
        session = self.session
        self.session = None
        return session

    def record_auto_capture(self, *_args, **_kwargs):
        self.auto_capture_calls += 1

    def record_pending_review(self, *_args, **_kwargs):
        self.pending_review_calls += 1

    def record_failure(self, *_args, **_kwargs):
        self.failure_calls += 1


class FakeArbiter:
    async def release(self, _priority):
        return None


class FakeBlinky:
    def has_game_lighting_state(self):
        return False

    async def game_stop(self):
        raise AssertionError("game_stop should not run without active lighting state")


def _tracked_game(*, is_mame=False):
    return TrackedGame(
        game_id="game-1",
        game_title="Nintendo Land",
        platform="Nintendo Wii U",
        pid=12345,
        emulator="cemu",
        rom_name="nintendoland",
        session_id="shared-session",
        started_at=datetime.now(timezone.utc) - timedelta(minutes=5),
        is_mame=is_mame,
    )


async def _prepare_pid_service(monkeypatch, tracking_service, calls, *, lighting_active=True):
    service = GameLifecycleService()
    lighting_state = {"active": lighting_active}

    monkeypatch.setattr(lifecycle_service, "get_led_arbiter", lambda: FakeArbiter())
    monkeypatch.setattr(lifecycle_service.BlinkyProcessManager, "get_instance", staticmethod(lambda: FakeBlinky()))
    monkeypatch.setattr(lifecycle_service, "get_drive_root", lambda context=None: Path("W:/Arcade Assistant Master Build"))
    monkeypatch.setattr(lifecycle_service, "get_score_tracking_service", lambda _root: tracking_service)

    async def fake_restore():
        if not lighting_state["active"]:
            return {"success": True, "event": "game_stop", "noop": True}
        lighting_state["active"] = False
        calls.append("pid_restore")
        return {"success": True, "event": "game_stop"}

    async def fake_vision(_tracked):
        calls.append("pid_vision")
        await service._submit_score_to_scorekeeper(_tracked, {"score": 4321})
        await service._announce_score(_tracked, {"score": 4321})
        return {"score": 4321, "confidence": 0.91, "screen_type": "game_over"}

    async def fake_submit(_tracked, _score_data):
        calls.append("pid_submit")

    async def fake_announce(_tracked, _score_data):
        calls.append("pid_announce")

    async def fake_mame(_tracked):
        calls.append("pid_mame")
        return {"score": 9999, "strategy_name": "mame_hiscore"}

    async def fake_log(_tracked, _duration):
        calls.append("pid_log")

    monkeypatch.setattr(service, "_trigger_vision_capture", fake_vision)
    monkeypatch.setattr(service, "_submit_score_to_scorekeeper", fake_submit)
    monkeypatch.setattr(service, "_announce_score", fake_announce)
    monkeypatch.setattr(service, "_sync_mame_hiscores", fake_mame)
    monkeypatch.setattr(service, "_log_game_session", fake_log)
    monkeypatch.setattr(lifecycle_service, "restore_game_lighting_on_exit", fake_restore)
    return service


async def test_plugin_stop_first_then_pid_exit_skips_pid_score_side_effects(monkeypatch):
    tracking = SharedTrackingService()
    calls = []

    lifecycle_router._active_game = {
        "session_id": "shared-session",
        "game_name": "Nintendo Land",
        "game_id": "game-1",
        "rom_name": "nintendoland",
        "platform": "Nintendo Wii U",
        "pid": 12345,
    }
    monkeypatch.setattr(lifecycle_router, "get_score_tracking_service", lambda _root: tracking)

    class FakeVisionService:
        async def process_game_exit(self, **_kwargs):
            calls.append("plugin_vision")
            return {"score": 1234, "confidence": 0.9, "screen_type": "game_over"}

    monkeypatch.setattr(
        "backend.services.vision_score_service.get_vision_score_service",
        lambda: FakeVisionService(),
    )

    plugin_result = await lifecycle_router._bridge_on_game_stop()
    pid_service = await _prepare_pid_service(
        monkeypatch,
        tracking,
        calls,
        lighting_active=False,
    )
    await pid_service._on_game_exit(_tracked_game())

    assert plugin_result == "captured_auto"
    assert calls == ["plugin_vision"]
    assert tracking.close_calls == 2
    assert tracking.auto_capture_calls == 1
    assert tracking.pending_review_calls == 0
    assert tracking.failure_calls == 0


async def test_pid_exit_first_then_plugin_stop_does_not_repeat_score_side_effects(monkeypatch):
    tracking = SharedTrackingService()
    calls = []
    pid_service = await _prepare_pid_service(monkeypatch, tracking, calls)

    await pid_service._on_game_exit(_tracked_game())

    lifecycle_router._active_game = {
        "session_id": "shared-session",
        "game_name": "Nintendo Land",
        "game_id": "game-1",
        "rom_name": "nintendoland",
        "platform": "Nintendo Wii U",
        "pid": 12345,
    }
    monkeypatch.setattr(lifecycle_router, "get_score_tracking_service", lambda _root: tracking)

    class FailingVisionService:
        async def process_game_exit(self, **_kwargs):
            raise AssertionError("plugin stop should not run vision after PID finalized the session")

    monkeypatch.setattr(
        "backend.services.vision_score_service.get_vision_score_service",
        lambda: FailingVisionService(),
    )

    plugin_result = await lifecycle_router._bridge_on_game_stop()

    assert calls == ["pid_restore", "pid_vision", "pid_submit", "pid_announce", "pid_log"]
    assert plugin_result == "already_closed"
    assert tracking.close_calls == 2
    assert tracking.auto_capture_calls == 1
    assert tracking.pending_review_calls == 0
    assert tracking.failure_calls == 0


async def test_pid_exit_active_mame_session_still_runs_mame_sync(monkeypatch):
    tracking = SharedTrackingService()
    calls = []
    pid_service = await _prepare_pid_service(monkeypatch, tracking, calls)

    await pid_service._on_game_exit(_tracked_game(is_mame=True))

    assert calls == ["pid_restore", "pid_mame", "pid_log"]
    assert tracking.close_calls == 1
    assert tracking.auto_capture_calls == 1
    assert tracking.pending_review_calls == 0
    assert tracking.failure_calls == 0


async def test_pid_exit_already_closed_skips_mame_sync_and_vision(monkeypatch):
    tracking = SharedTrackingService()
    tracking.session = None
    calls = []
    pid_service = await _prepare_pid_service(monkeypatch, tracking, calls)

    await pid_service._on_game_exit(_tracked_game())
    await pid_service._on_game_exit(_tracked_game(is_mame=True))

    assert calls == ["pid_restore"]
    assert tracking.close_calls == 2
    assert tracking.auto_capture_calls == 0
    assert tracking.pending_review_calls == 0
    assert tracking.failure_calls == 0


async def test_mame_hiscore_sync_uses_targeted_rom_extraction(monkeypatch):
    service = GameLifecycleService()
    calls = []

    class FakeWatcher:
        def extract_for_rom(self, rom_name):
            calls.append(("extract", rom_name))
            return {
                "rom": rom_name,
                "entries": [{"rank": 1, "score": 9999, "name": "DAD", "source": "hi2txt"}],
            }

        def sync_all(self):
            calls.append(("sync_all", None))
            return {}

        def get_game_scores(self, _rom_name):
            return []

    monkeypatch.setattr("backend.services.hiscore_watcher.get_watcher", lambda: FakeWatcher())
    monkeypatch.setattr(lifecycle_service.httpx, "post", lambda *args, **kwargs: None)

    result = await service._sync_mame_hiscores(_tracked_game(is_mame=True))

    assert calls == [("extract", "nintendoland")]
    assert result["score"] == 9999
    assert result["strategy_name"] == "mame_hiscore"


async def test_mame_hiscore_sync_falls_back_to_full_sync(monkeypatch):
    service = GameLifecycleService()
    calls = []

    class FakeWatcher:
        _lua_scores_path = None

        def extract_for_rom(self, rom_name):
            calls.append(("extract", rom_name))
            return None

        def sync_all(self):
            calls.append(("sync_all", None))
            return {"nintendoland": [{"rank": 1, "score": 7777, "name": "MOM", "source": "hi2txt"}]}

        def get_game_scores(self, rom_name):
            calls.append(("get_game_scores", rom_name))
            return [{"rank": 1, "score": 7777, "name": "MOM", "source": "hi2txt"}]

    monkeypatch.setattr("backend.services.hiscore_watcher.get_watcher", lambda: FakeWatcher())
    monkeypatch.setattr(lifecycle_service.httpx, "post", lambda *args, **kwargs: None)

    result = await service._sync_mame_hiscores(_tracked_game(is_mame=True))

    assert calls == [
        ("extract", "nintendoland"),
        ("sync_all", None),
        ("get_game_scores", "nintendoland"),
    ]
    assert result["score"] == 7777
    assert result["strategy_name"] == "mame_hiscore"
