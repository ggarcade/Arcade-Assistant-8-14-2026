import time

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import game_lifecycle


def _client():
    app = FastAPI()
    app.include_router(game_lifecycle.router)
    return TestClient(app)


def test_game_stop_returns_queued_without_inline_cleanup(monkeypatch):
    calls = []

    async def fail_if_called():
        raise AssertionError("cleanup should be queued, not awaited inline")

    def fake_schedule_task(coro):
        calls.append(coro)
        coro.close()

    monkeypatch.setattr(game_lifecycle, "_run_game_stop_cleanup", fail_if_called)
    monkeypatch.setattr(game_lifecycle, "_schedule_task", fake_schedule_task)

    response = _client().post("/api/game/stop")

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["event"] == "game_stop"
    assert data["ledblinky_status"] == "queued"
    assert data["score_tracking"] == "queued"
    assert calls


async def test_hid_idle_reset_timeout_does_not_block_event_loop(monkeypatch):
    monkeypatch.setattr(game_lifecycle, "_LED_RESET_TIMEOUT_SECONDS", 0.05)

    def blocking_reset():
        time.sleep(2)
        return "reset"

    monkeypatch.setattr(game_lifecycle, "_reset_leds_to_idle_sync", blocking_reset)

    started = time.perf_counter()
    result = await game_lifecycle._reset_leds_to_idle()

    assert result == "timeout"
    assert time.perf_counter() - started < 0.5


async def test_hid_idle_reset_exception_is_nonfatal(monkeypatch):
    def failing_reset():
        raise RuntimeError("hardware unavailable")

    monkeypatch.setattr(game_lifecycle, "_reset_leds_to_idle_sync", failing_reset)

    result = await game_lifecycle._reset_leds_to_idle()

    assert result == "hid_unavailable"


def test_game_stop_does_not_call_commercial_blinky_inline(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    def fail_if_called():
        raise AssertionError("commercial LEDBlinky state should not be inspected inline")

    def fake_schedule_task(coro):
        coro.close()

    monkeypatch.setattr(BlinkyProcessManager, "get_existing_instance", staticmethod(fail_if_called))
    monkeypatch.setattr(game_lifecycle, "_schedule_task", fake_schedule_task)

    response = _client().post("/api/game/stop")

    assert response.status_code == 200


def test_lifecycle_proof_status_still_responds_after_stop(monkeypatch):
    def fake_schedule_task(coro):
        coro.close()

    monkeypatch.setattr(game_lifecycle, "_schedule_task", fake_schedule_task)
    client = _client()

    stop = client.post("/api/game/stop")
    status = client.get("/api/game/lifecycle-proof/status")

    assert stop.status_code == 200
    assert status.status_code == 200
    assert "plugin_lifecycle" in status.json()


async def test_commercial_blinky_stop_runs_when_game_lighting_state_exists(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    class FakeBlinky:
        def __init__(self):
            self.stop_calls = 0

        def has_game_lighting_state(self):
            return True

        async def game_stop(self):
            self.stop_calls += 1
            return {"success": True, "event": "game_stop"}

    fake = FakeBlinky()
    monkeypatch.setattr(BlinkyProcessManager, "get_existing_instance", staticmethod(lambda: fake))

    result = await game_lifecycle._stop_commercial_blinky_if_active()

    assert result == "stopped"
    assert fake.stop_calls == 1


async def test_commercial_blinky_stop_noops_without_game_lighting_state(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    class FakeBlinky:
        def __init__(self):
            self.stop_calls = 0

        def has_game_lighting_state(self):
            return False

        async def game_stop(self):
            self.stop_calls += 1
            raise AssertionError("game_stop should not run without commercial state")

    fake = FakeBlinky()
    monkeypatch.setattr(BlinkyProcessManager, "get_existing_instance", staticmethod(lambda: fake))

    result = await game_lifecycle._stop_commercial_blinky_if_active()

    assert result == "no_state"
    assert fake.stop_calls == 0


async def test_commercial_blinky_stop_exception_is_nonfatal(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    class FakeBlinky:
        def has_game_lighting_state(self):
            return True

        async def game_stop(self):
            raise RuntimeError("vendor reset failed")

    monkeypatch.setattr(BlinkyProcessManager, "get_existing_instance", staticmethod(lambda: FakeBlinky()))

    result = await game_lifecycle._stop_commercial_blinky_if_active()

    assert result == "error: vendor reset failed"


async def test_repeated_commercial_blinky_stop_does_not_repeat_after_state_clears(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    class FakeBlinky:
        def __init__(self):
            self.active = True
            self.stop_calls = 0

        def has_game_lighting_state(self):
            return self.active

        async def game_stop(self):
            self.stop_calls += 1
            self.active = False
            return {"success": True, "event": "game_stop"}

    fake = FakeBlinky()
    monkeypatch.setattr(BlinkyProcessManager, "get_existing_instance", staticmethod(lambda: fake))

    first = await game_lifecycle._stop_commercial_blinky_if_active()
    second = await game_lifecycle._stop_commercial_blinky_if_active()

    assert first == "stopped"
    assert second == "no_state"
    assert fake.stop_calls == 1


async def test_game_stop_cleanup_includes_commercial_blinky_before_legacy_cleanup(monkeypatch):
    calls = []

    async def fake_commercial_stop():
        calls.append("commercial")
        return "stopped"

    async def fake_call_ledblinky(command):
        calls.append(f"legacy:{command}")
        return "ok"

    async def fake_reset():
        calls.append("hid")
        return "reset"

    async def fake_score():
        calls.append("score")
        return "closed"

    def fake_schedule_task(coro):
        calls.append("deferred")
        coro.close()

    monkeypatch.setattr(game_lifecycle, "_stop_commercial_blinky_if_active", fake_commercial_stop)
    monkeypatch.setattr(game_lifecycle, "_call_ledblinky", fake_call_ledblinky)
    monkeypatch.setattr(game_lifecycle, "_reset_leds_to_idle", fake_reset)
    monkeypatch.setattr(game_lifecycle, "_bridge_on_game_stop", fake_score)
    monkeypatch.setattr(game_lifecycle, "_schedule_task", fake_schedule_task)

    await game_lifecycle._run_game_stop_cleanup()

    assert calls[:4] == ["commercial", "legacy:2", "hid", "score"]
