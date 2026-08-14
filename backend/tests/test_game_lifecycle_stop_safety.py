import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import game_lifecycle


def _client():
    app = FastAPI()
    app.include_router(game_lifecycle.router)
    return TestClient(app)


def test_game_stop_returns_queued_without_inline_cleanup(monkeypatch):
    queued = []

    def fake_queue_cleanup():
        queued.append("cleanup")
        return None, True

    monkeypatch.setattr(
        game_lifecycle,
        "_queue_game_stop_cleanup_with_claim",
        fake_queue_cleanup,
    )

    response = _client().post("/api/game/stop")

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["event"] == "game_stop"
    assert data["ledblinky_status"] == "queued"
    assert data["score_tracking"] == "queued"
    assert queued == ["cleanup"]


def test_game_stop_does_not_inspect_commercial_state_inline(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    def fail_if_called():
        raise AssertionError("commercial state must be inspected by queued cleanup")

    monkeypatch.setattr(
        BlinkyProcessManager,
        "get_existing_instance",
        staticmethod(fail_if_called),
    )
    monkeypatch.setattr(
        game_lifecycle,
        "_queue_game_stop_cleanup_with_claim",
        lambda: (None, False),
    )

    response = _client().post("/api/game/stop")

    assert response.status_code == 200


async def test_shooter_code_without_rom_fails_closed_before_manager_dispatch(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    def fail_if_called():
        raise AssertionError("missing ROM must not dispatch legacy command 2")

    monkeypatch.setattr(
        BlinkyProcessManager,
        "get_instance",
        staticmethod(fail_if_called),
    )

    result = await game_lifecycle._call_ledblinky(
        "2",
        rom_name=None,
        cinema_tag="LED:SHOOTER",
        genre="shooter",
        emulator="MAME",
    )

    assert result == (
        "error: missing ROM identity; commercial lighting was not dispatched"
    )


def test_lifecycle_proof_status_still_responds_after_stop(monkeypatch):
    monkeypatch.setattr(
        game_lifecycle,
        "_queue_game_stop_cleanup_with_claim",
        lambda: (None, False),
    )
    client = _client()

    stop = client.post("/api/game/stop")
    status = client.get("/api/game/lifecycle-proof/status")

    assert stop.status_code == 200
    assert status.status_code == 200
    assert "plugin_lifecycle" in status.json()


async def test_commercial_stop_uses_shared_gate_once_for_active_state(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    class FakeBlinky:
        def __init__(self):
            self.active = True
            self.stop_reasons = []

        def has_game_lighting_state(self):
            return self.active

        async def game_stop(self, *, reason):
            self.stop_reasons.append(reason)
            self.active = False
            return {"success": True, "event": "game_stop"}

    fake = FakeBlinky()
    monkeypatch.setattr(
        BlinkyProcessManager,
        "get_existing_instance",
        staticmethod(lambda: fake),
    )

    result = await game_lifecycle._stop_commercial_blinky_if_active()

    assert result == "stopped"
    assert fake.stop_reasons == ["game_exit"]


async def test_commercial_stop_noops_without_manager(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    monkeypatch.setattr(
        BlinkyProcessManager,
        "get_existing_instance",
        staticmethod(lambda: None),
    )

    result = await game_lifecycle._stop_commercial_blinky_if_active()

    assert result == "no_state"


async def test_commercial_stop_noops_without_active_state(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    class FakeBlinky:
        def has_game_lighting_state(self):
            return False

        async def game_stop(self, *, reason):
            raise AssertionError(f"unexpected commercial stop: {reason}")

    monkeypatch.setattr(
        BlinkyProcessManager,
        "get_existing_instance",
        staticmethod(lambda: FakeBlinky()),
    )

    result = await game_lifecycle._stop_commercial_blinky_if_active()

    assert result == "no_state"


async def test_commercial_failure_is_human_readable_without_hid_fallback(monkeypatch):
    async def failed_restore():
        return {
            "success": False,
            "restore_state": "restore_failed",
            "restore_message": "revision-8 neutral restore failed",
        }

    monkeypatch.setattr(game_lifecycle, "restore_game_lighting_on_exit", failed_restore)

    result = await game_lifecycle._stop_commercial_blinky_if_active()

    assert result == "error: revision-8 neutral restore failed"


async def test_repeated_stop_after_success_issues_no_second_command(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    class FakeBlinky:
        def __init__(self):
            self.active = True
            self.stop_reasons = []

        def has_game_lighting_state(self):
            return self.active

        async def game_stop(self, *, reason):
            self.stop_reasons.append(reason)
            self.active = False
            return {"success": True, "event": "game_stop"}

    fake = FakeBlinky()
    monkeypatch.setattr(
        BlinkyProcessManager,
        "get_existing_instance",
        staticmethod(lambda: fake),
    )

    first = await game_lifecycle._stop_commercial_blinky_if_active()
    second = await game_lifecycle._stop_commercial_blinky_if_active()

    assert first == "stopped"
    assert second == "no_state"
    assert fake.stop_reasons == ["game_exit"]


async def test_concurrent_shared_gate_stops_commercial_lighting_once(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    started = asyncio.Event()
    release = asyncio.Event()

    class FakeBlinky:
        def __init__(self):
            self.active = True
            self.stop_reasons = []

        def has_game_lighting_state(self):
            return self.active

        async def game_stop(self, *, reason):
            self.stop_reasons.append(reason)
            started.set()
            await release.wait()
            self.active = False
            return {"success": True, "event": "game_stop"}

    fake = FakeBlinky()
    monkeypatch.setattr(
        BlinkyProcessManager,
        "get_existing_instance",
        staticmethod(lambda: fake),
    )

    first = asyncio.create_task(game_lifecycle._stop_commercial_blinky_if_active())
    await started.wait()
    second = asyncio.create_task(game_lifecycle._stop_commercial_blinky_if_active())
    await asyncio.sleep(0)
    assert fake.stop_reasons == ["game_exit"]

    release.set()
    results = await asyncio.gather(first, second)

    assert results == ["stopped", "no_state"]
    assert fake.stop_reasons == ["game_exit"]


async def test_plugin_stop_notifications_coalesce_while_cleanup_is_running(monkeypatch):
    started = asyncio.Event()
    release = asyncio.Event()
    cleanup_calls = []

    async def fake_cleanup(claimed_game):
        cleanup_calls.append(claimed_game)
        started.set()
        await release.wait()
        return {"ledblinky_status": "stopped", "score_tracking": "closed"}

    monkeypatch.setattr(game_lifecycle, "_game_stop_cleanup_task", None)
    monkeypatch.setattr(
        game_lifecycle,
        "_active_game",
        {"game_name": "Street Fighter II", "session_id": "session-1"},
    )
    monkeypatch.setattr(game_lifecycle, "_run_game_stop_cleanup", fake_cleanup)

    first, first_claimed = game_lifecycle._queue_game_stop_cleanup_with_claim()
    await started.wait()
    second, second_claimed = game_lifecycle._queue_game_stop_cleanup_with_claim()

    assert first is second
    assert first_claimed is True
    assert second_claimed is False
    assert cleanup_calls == [
        {"game_name": "Street Fighter II", "session_id": "session-1"}
    ]

    release.set()
    await first
    await asyncio.sleep(0)
    assert game_lifecycle._game_stop_cleanup_task is None


def test_queue_helper_preserves_task_or_none_contract(monkeypatch):
    queued_task = object()
    monkeypatch.setattr(
        game_lifecycle,
        "_queue_game_stop_cleanup_with_claim",
        lambda: (queued_task, True),
    )

    assert game_lifecycle._queue_game_stop_cleanup() is queued_task


def test_queue_failure_restores_router_claim(monkeypatch):
    active_game = {
        "game_name": "Street Fighter II",
        "session_id": "session-1",
        "pid": 1200,
    }
    monkeypatch.setattr(game_lifecycle, "_game_stop_cleanup_task", None)
    monkeypatch.setattr(game_lifecycle, "_active_game", dict(active_game))
    monkeypatch.setattr(game_lifecycle, "_schedule_task", lambda _coroutine: None)

    task, claimed = game_lifecycle._queue_game_stop_cleanup_with_claim()

    assert task is None
    assert claimed is False
    assert game_lifecycle._active_game == active_game


async def test_cleanup_orders_commercial_score_then_deferred_work(monkeypatch):
    calls = []
    claimed_game = {"game_name": "Street Fighter II", "session_id": "session-1"}

    async def fake_commercial_stop():
        calls.append("commercial")
        return "error: vendor reset failed"

    async def fake_score(game_info):
        assert game_info == claimed_game
        calls.append("score")
        return "closed"

    async def fake_clear_session():
        calls.append("session_clear")

    async def fake_marquee_idle(_source):
        calls.append("marquee_idle")

    async def fail_legacy(*_args, **_kwargs):
        raise AssertionError("legacy LED/HID writer must be unreachable")

    monkeypatch.setattr(
        game_lifecycle,
        "_stop_commercial_blinky_if_active",
        fake_commercial_stop,
    )
    monkeypatch.setattr(game_lifecycle, "_bridge_on_game_stop", fake_score)
    monkeypatch.setattr(game_lifecycle, "_call_ledblinky", fail_legacy)
    monkeypatch.setattr(game_lifecycle, "_reset_leds_to_idle", fail_legacy)
    monkeypatch.setattr(game_lifecycle, "_bridge_clear_session", fake_clear_session)
    monkeypatch.setattr(game_lifecycle, "_push_marquee_idle_state", fake_marquee_idle)

    result = await game_lifecycle._run_game_stop_cleanup(claimed_game)

    assert result == {
        "ledblinky_status": "error: vendor reset failed",
        "score_tracking": "closed",
    }
    assert calls == [
        "commercial",
        "score",
        "session_clear",
        "marquee_idle",
    ]


async def test_sequential_and_inflight_plugin_stops_share_one_router_cleanup(monkeypatch):
    clear_started = asyncio.Event()
    marquee_started = asyncio.Event()
    release_followups = asyncio.Event()
    calls = []
    lighting = {"active": True}

    async def fake_commercial_stop():
        calls.append("commercial_check")
        if not lighting["active"]:
            return "no_state"
        lighting["active"] = False
        calls.append("commercial_command")
        return "stopped"

    async def fake_score(game_info):
        calls.append(("score", game_info["session_id"]))
        return "already_closed"

    async def fake_clear_session():
        calls.append("session_clear")
        clear_started.set()
        await release_followups.wait()

    async def fake_marquee_idle(_source):
        calls.append("marquee_idle")
        marquee_started.set()
        await release_followups.wait()

    monkeypatch.setattr(game_lifecycle, "_game_stop_cleanup_task", None)
    monkeypatch.setattr(
        game_lifecycle,
        "_active_game",
        {"game_name": "Galaga", "session_id": "session-galaga", "pid": 1200},
    )
    monkeypatch.setattr(game_lifecycle, "_stop_commercial_blinky_if_active", fake_commercial_stop)
    monkeypatch.setattr(game_lifecycle, "_bridge_on_game_stop", fake_score)
    monkeypatch.setattr(game_lifecycle, "_bridge_clear_session", fake_clear_session)
    monkeypatch.setattr(game_lifecycle, "_push_marquee_idle_state", fake_marquee_idle)

    first, first_claimed = game_lifecycle._queue_game_stop_cleanup_with_claim()
    await clear_started.wait()
    await marquee_started.wait()
    inflight_duplicate, inflight_claimed = (
        game_lifecycle._queue_game_stop_cleanup_with_claim()
    )

    assert inflight_duplicate is first
    assert first_claimed is True
    assert inflight_claimed is False

    release_followups.set()
    first_result = await first
    await asyncio.sleep(0)
    assert game_lifecycle._game_stop_cleanup_task is None

    sequential_duplicate, sequential_claimed = (
        game_lifecycle._queue_game_stop_cleanup_with_claim()
    )
    sequential_result = await sequential_duplicate
    await asyncio.sleep(0)

    assert sequential_claimed is False
    assert first_result["score_tracking"] == "already_closed"
    assert sequential_result == {
        "ledblinky_status": "no_state",
        "score_tracking": "no_active_game",
    }
    assert calls == [
        "commercial_check",
        "commercial_command",
        ("score", "session-galaga"),
        "session_clear",
        "marquee_idle",
        "commercial_check",
    ]


async def test_claimed_cleanup_attempts_marquee_when_session_clear_fails(monkeypatch):
    calls = []

    async def fake_commercial_stop():
        return "stopped"

    async def fake_score(_game_info):
        return "closed"

    async def failed_clear():
        calls.append("session_clear")
        raise RuntimeError("session bridge unavailable")

    async def successful_marquee(_source):
        calls.append("marquee_idle")

    monkeypatch.setattr(game_lifecycle, "_stop_commercial_blinky_if_active", fake_commercial_stop)
    monkeypatch.setattr(game_lifecycle, "_bridge_on_game_stop", fake_score)
    monkeypatch.setattr(game_lifecycle, "_bridge_clear_session", failed_clear)
    monkeypatch.setattr(game_lifecycle, "_push_marquee_idle_state", successful_marquee)

    result = await game_lifecycle._run_game_stop_cleanup(
        {"game_name": "Galaga", "session_id": "session-galaga"}
    )

    assert result == {"ledblinky_status": "stopped", "score_tracking": "closed"}
    assert calls == ["session_clear", "marquee_idle"]
