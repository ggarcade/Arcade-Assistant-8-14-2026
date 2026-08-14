import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import game_lifecycle
from backend.services import game_lifecycle as lifecycle_service
from backend.services import launchbox_parser


def _client(drive_root=None):
    app = FastAPI()
    if drive_root is not None:
        app.state.drive_root = drive_root
    app.include_router(game_lifecycle.router)
    return TestClient(app)


def _runtime_state_path(drive_root):
    return drive_root / ".aa" / "state" / "runtime_state.json"


def _read_runtime_state(drive_root):
    return json.loads(_runtime_state_path(drive_root).read_text(encoding="utf-8"))


def _patch_start_side_effects(monkeypatch):
    async def fake_call_ledblinky(*args, **kwargs):
        return "led_ok"

    async def fake_session_update(*args, **kwargs):
        return None

    async def fake_marquee_update(*args, **kwargs):
        return None

    monkeypatch.setattr(game_lifecycle, "_call_ledblinky", fake_call_ledblinky)
    monkeypatch.setattr(game_lifecycle, "_bridge_track_game", lambda *args, **kwargs: "tracked")
    monkeypatch.setattr(game_lifecycle, "_bridge_update_session", fake_session_update)
    monkeypatch.setattr(game_lifecycle, "_push_marquee_game_state", fake_marquee_update)
    monkeypatch.setattr(launchbox_parser.parser, "get_game_by_id", lambda _game_id: None)


def _patch_stop_side_effects(monkeypatch):
    async def fake_led(*args, **kwargs):
        return "ok"

    async def fake_score(*args, **kwargs):
        return "tracked"

    async def fake_bridge(*args, **kwargs):
        return None

    monkeypatch.setattr(game_lifecycle, "_call_ledblinky", fake_led)
    monkeypatch.setattr(game_lifecycle, "_reset_leds_to_idle", fake_led)
    monkeypatch.setattr(game_lifecycle, "_stop_commercial_blinky_if_active", fake_led)
    monkeypatch.setattr(game_lifecycle, "_bridge_on_game_stop", fake_score)
    monkeypatch.setattr(game_lifecycle, "_bridge_clear_session", fake_bridge)
    monkeypatch.setattr(game_lifecycle, "_push_marquee_idle_state", fake_bridge)


def _forbid_game_start_side_effects(monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("blocked game start must not publish new state")

    async def forbidden_async(*_args, **_kwargs):
        forbidden()

    monkeypatch.setattr(game_lifecycle, "_call_ledblinky", forbidden_async)
    monkeypatch.setattr(game_lifecycle, "_bridge_track_game", forbidden)
    monkeypatch.setattr(game_lifecycle, "_bridge_update_session", forbidden_async)
    monkeypatch.setattr(game_lifecycle, "_push_marquee_game_state", forbidden_async)


def test_game_start_stamps_runtime_game_truth(tmp_path, monkeypatch):
    _patch_start_side_effects(monkeypatch)
    client = _client(tmp_path)

    response = client.post(
        "/api/game/start",
        json={
            "game_name": "F-Zero GX",
            "game_id": "gc-fzero-gx",
            "platform": "Nintendo GameCube",
            "rom_name": "F-Zero GX.iso",
            "tags": ["Racing"],
        },
    )

    assert response.status_code == 200
    state = _read_runtime_state(tmp_path)
    assert state["frontend"] == "launchbox"
    assert state["mode"] == "in_game"
    assert state["game_title"] == "F-Zero GX"
    assert state["system_id"] == "Nintendo GameCube"
    assert state["game_id"] == "gc-fzero-gx"
    assert state["last_updated"]


def test_game_start_accepts_verbatim_plugin_title_payload_and_stamps_runtime_truth(tmp_path, monkeypatch):
    _patch_start_side_effects(monkeypatch)
    client = _client(tmp_path)

    response = client.post(
        "/api/game/start",
        json={
            "game_id": "fabae682-75f0-4703-8360-d86c8779531b",
            "platform": "Nintendo GameCube",
            "title": "F-Zero GX",
            "source": "launchbox",
            "timestamp": 1781287942,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["game_name"] == "F-Zero GX"
    state = _read_runtime_state(tmp_path)
    assert state["frontend"] == "launchbox"
    assert state["mode"] == "in_game"
    assert state["game_title"] == "F-Zero GX"
    assert state["system_id"] == "Nintendo GameCube"
    assert state["game_id"] == "fabae682-75f0-4703-8360-d86c8779531b"
    assert state["last_updated"]


def test_game_start_accepts_launchbox_aliases_and_stamps_rom_truth(tmp_path, monkeypatch):
    calls = []

    async def fake_call_ledblinky(*args, **kwargs):
        calls.append((args, kwargs))
        return "led_ok"

    async def fake_session_update(*args, **kwargs):
        return None

    async def fake_marquee_update(*args, **kwargs):
        return None

    monkeypatch.setattr(game_lifecycle, "_call_ledblinky", fake_call_ledblinky)
    monkeypatch.setattr(game_lifecycle, "_bridge_track_game", lambda *args, **kwargs: "tracked")
    monkeypatch.setattr(game_lifecycle, "_bridge_update_session", fake_session_update)
    monkeypatch.setattr(game_lifecycle, "_push_marquee_game_state", fake_marquee_update)

    response = _client(tmp_path).post(
        "/api/game/start",
        json={
            "gameTitle": "Pac Man",
            "gameId": "59979116-35d4-4384-95f9-4e07799696e6",
            "system_id": "Arcade MAME",
            "game_rom": r"W:\Roms\MAME\puckman.zip",
            "emulatorName": "MAME",
        },
    )

    assert response.status_code == 200
    assert calls[0][0][1] == "puckman"
    assert calls[0][1]["emulator"] == "MAME"
    state = _read_runtime_state(tmp_path)
    assert state["game_id"] == "59979116-35d4-4384-95f9-4e07799696e6"
    assert state["launchbox_game_id"] == "59979116-35d4-4384-95f9-4e07799696e6"
    assert state["rom_name"] == "puckman"
    assert state["game_rom"] == "puckman"
    assert state["platform"] == "Arcade MAME"


def test_game_start_recovers_missing_rom_from_launchbox_game_id(tmp_path, monkeypatch):
    calls = []
    game_id = "59979116-35d4-4384-95f9-4e07799696e6"

    async def fake_call_ledblinky(*args, **kwargs):
        calls.append((args, kwargs))
        return "led_ok"

    async def fake_session_update(*args, **kwargs):
        return None

    async def fake_marquee_update(*args, **kwargs):
        return None

    game = SimpleNamespace(
        id=game_id,
        title="Pac Man",
        platform="Arcade MAME",
        rom_path=r"W:\Roms\MAME\puckman.zip",
        application_path=r"W:\Roms\MAME\puckman.zip",
        emulator_id="",
    )
    monkeypatch.setattr(launchbox_parser.parser, "get_game_by_id", lambda requested: game if requested == game_id else None)
    monkeypatch.setattr(game_lifecycle, "_call_ledblinky", fake_call_ledblinky)
    monkeypatch.setattr(game_lifecycle, "_bridge_track_game", lambda *args, **kwargs: "tracked")
    monkeypatch.setattr(game_lifecycle, "_bridge_update_session", fake_session_update)
    monkeypatch.setattr(game_lifecycle, "_push_marquee_game_state", fake_marquee_update)

    response = _client(tmp_path).post(
        "/api/game/start",
        json={"title": "Pac Man", "gameId": game_id, "platform": "Arcade MAME"},
    )

    assert response.status_code == 200
    assert calls[0][0][1] == "puckman"
    assert calls[0][1]["emulator"] == "MAME"
    assert _read_runtime_state(tmp_path)["rom_name"] == "puckman"


def test_game_start_treats_guid_rom_alias_as_launchbox_identity(tmp_path, monkeypatch):
    calls = []
    game_id = "59979116-35d4-4384-95f9-4e07799696e6"
    game = SimpleNamespace(
        id=game_id,
        title="Pac Man",
        platform="Arcade MAME",
        rom_path=r"W:\Roms\MAME\puckman.zip",
        application_path=r"W:\Roms\MAME\puckman.zip",
        emulator_id="",
    )

    async def fake_call_ledblinky(*args, **kwargs):
        calls.append((args, kwargs))
        return "led_ok"

    async def no_op(*args, **kwargs):
        return None

    monkeypatch.setattr(
        launchbox_parser.parser,
        "get_game_by_id",
        lambda requested: game if requested == game_id else None,
    )
    monkeypatch.setattr(game_lifecycle, "_call_ledblinky", fake_call_ledblinky)
    monkeypatch.setattr(game_lifecycle, "_bridge_track_game", lambda *args, **kwargs: "tracked")
    monkeypatch.setattr(game_lifecycle, "_bridge_update_session", no_op)
    monkeypatch.setattr(game_lifecycle, "_push_marquee_game_state", no_op)

    response = _client(tmp_path).post(
        "/api/game/start",
        json={
            "gameTitle": "Pac Man",
            "game_rom": game_id,
            "platformName": "Arcade MAME",
        },
    )

    assert response.status_code == 200
    assert calls[0][0][1] == "puckman"
    state = _read_runtime_state(tmp_path)
    assert state["game_id"] == game_id
    assert state["rom_name"] == "puckman"


def test_call_ledblinky_launches_commercial_manager_once(monkeypatch):
    calls = []

    class Manager:
        async def game_launch(self, rom, emulator):
            calls.append((rom, emulator))
            return {"success": True, "message": "OK"}

    monkeypatch.setattr(
        game_lifecycle.BlinkyProcessManager,
        "get_instance",
        classmethod(lambda _cls: Manager()),
    )

    result = asyncio.run(
        game_lifecycle._call_ledblinky(
            "3",
            r"W:\Roms\MAME\puckman.zip",
            emulator="MAME",
        )
    )

    assert result == "ok"
    assert calls == [("puckman", "MAME")]


def test_call_ledblinky_fails_closed_without_rom(monkeypatch):
    calls = []

    class Manager:
        async def game_launch(self, rom, emulator):
            calls.append((rom, emulator))
            return {"success": True, "message": "unexpected"}

    monkeypatch.setattr(
        game_lifecycle.BlinkyProcessManager,
        "get_instance",
        classmethod(lambda _cls: Manager()),
    )

    result = asyncio.run(game_lifecycle._call_ledblinky("3", None, emulator="MAME"))

    assert result.startswith("error: missing ROM identity")
    assert calls == []


def test_game_start_without_usable_rom_reports_error_without_dispatch(tmp_path, monkeypatch):
    async def no_op(*args, **kwargs):
        return None

    def forbidden_manager():
        raise AssertionError("missing ROM identity must fail before manager dispatch")

    monkeypatch.setattr(
        game_lifecycle.BlinkyProcessManager,
        "get_instance",
        classmethod(lambda _cls: forbidden_manager()),
    )
    monkeypatch.setattr(game_lifecycle, "_bridge_track_game", lambda *args, **kwargs: "tracked")
    monkeypatch.setattr(game_lifecycle, "_bridge_update_session", no_op)
    monkeypatch.setattr(game_lifecycle, "_push_marquee_game_state", no_op)
    monkeypatch.setattr(launchbox_parser.parser, "get_game_by_id", lambda _game_id: None)

    response = _client(tmp_path).post(
        "/api/game/start",
        json={"gameName": "Unresolved Game", "platformName": "Arcade MAME"},
    )

    assert response.status_code == 200
    assert response.json()["ledblinky_status"].startswith("error: missing ROM identity")
    state = _read_runtime_state(tmp_path)
    assert state["game_title"] == "Unresolved Game"
    assert state["rom_name"] is None


def test_call_ledblinky_reports_failure_without_hid_fallback(monkeypatch):
    calls = []

    class Manager:
        async def game_launch(self, rom, emulator):
            calls.append((rom, emulator))
            return {"success": False, "message": "commercial session unavailable"}

    async def forbidden_hid(*args, **kwargs):
        raise AssertionError("native HID fallback must remain unreachable")

    monkeypatch.setattr(
        game_lifecycle.BlinkyProcessManager,
        "get_instance",
        classmethod(lambda _cls: Manager()),
    )
    monkeypatch.setattr(game_lifecycle, "_apply_genre_theme", forbidden_hid)

    result = asyncio.run(
        game_lifecycle._call_ledblinky("3", "sf2", cinema_tag="LED:FIGHTING", emulator="MAME")
    )

    assert result == "error: commercial session unavailable"
    assert calls == [("sf2", "MAME")]


def test_game_start_rejects_payload_without_game_name_or_title(tmp_path, monkeypatch):
    _patch_start_side_effects(monkeypatch)
    response = _client(tmp_path).post(
        "/api/game/start",
        json={
            "game_id": "fabae682-75f0-4703-8360-d86c8779531b",
            "platform": "Nintendo GameCube",
            "source": "launchbox",
        },
    )

    assert response.status_code == 422


def test_game_start_rejects_empty_game_name_without_title(tmp_path, monkeypatch):
    _patch_start_side_effects(monkeypatch)
    response = _client(tmp_path).post("/api/game/start", json={"game_name": ""})

    assert response.status_code == 422


def test_game_stop_clears_runtime_contract_fields(tmp_path, monkeypatch):
    _patch_stop_side_effects(monkeypatch)
    monkeypatch.setattr(
        game_lifecycle,
        "_active_game",
        {
            "session_id": "session-galaga",
            "game_name": "Galaga",
            "game_id": "galaga-id",
            "rom_name": "galaga",
            "platform": "Arcade MAME",
            "emulator": "MAME",
            "pid": 1200,
        },
    )
    path = _runtime_state_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "frontend": "launchbox",
                "mode": "in_game",
                "game_title": "Galaga",
                "system_id": "Arcade",
                "game_id": "arcade-galaga",
                "platform": "Arcade",
                "launchbox_game_id": "arcade-galaga",
                "rom_name": "galaga",
                "game_rom": "galaga",
                "emulator": "MAME",
                "launch_method": "plugin_event",
                "last_updated": datetime.now(timezone.utc).isoformat(),
            }
        ),
        encoding="utf-8",
    )

    response = _client(tmp_path).post("/api/game/stop")

    assert response.status_code == 200
    state = _read_runtime_state(tmp_path)
    assert state["mode"] == "browse"
    assert state["game_title"] is None
    assert state["system_id"] is None
    assert state["game_id"] is None
    assert state["platform"] is None
    assert state["launchbox_game_id"] is None
    assert state["rom_name"] is None
    assert state["game_rom"] is None
    assert state["emulator"] is None
    assert state["launch_method"] is None


async def test_game_start_waits_for_prior_cleanup_before_publishing_new_state(
    tmp_path,
    monkeypatch,
):
    cleanup_started = asyncio.Event()
    release_cleanup = asyncio.Event()
    calls = []

    async def old_cleanup():
        calls.append("old_cleanup_started")
        cleanup_started.set()
        await release_cleanup.wait()
        calls.append("old_cleanup_finished")
        return {"ledblinky_status": "stopped", "score_tracking": "closed"}

    old_cleanup_task = asyncio.create_task(old_cleanup())
    await cleanup_started.wait()
    monkeypatch.setattr(game_lifecycle, "_game_stop_cleanup_task", old_cleanup_task)

    monkeypatch.setattr(
        game_lifecycle,
        "_resolve_commercial_game_identity",
        lambda _payload, _drive_root: {
            "rom": "sf2",
            "emulator": "MAME",
            "platform": "Arcade MAME",
            "game_id": "sf2-id",
        },
    )

    async def fake_commercial_start(*_args, **_kwargs):
        calls.append("new_commercial_start")
        return "started"

    def fake_track(game_name, rom_name, platform, **kwargs):
        calls.append("new_router_claim")
        game_lifecycle._active_game = {
            "session_id": "session-sf2",
            "game_name": game_name,
            "game_id": kwargs.get("game_id"),
            "rom_name": rom_name,
            "platform": platform,
            "emulator": kwargs.get("emulator"),
            "pid": kwargs.get("pid"),
        }
        return "tracked"

    async def fake_session_update(*_args, **_kwargs):
        calls.append("new_session_context")

    async def fake_marquee_update(**_kwargs):
        calls.append("new_game_marquee")

    monkeypatch.setattr(game_lifecycle, "_call_ledblinky", fake_commercial_start)
    monkeypatch.setattr(game_lifecycle, "_bridge_track_game", fake_track)
    monkeypatch.setattr(game_lifecycle, "_bridge_update_session", fake_session_update)
    monkeypatch.setattr(game_lifecycle, "_push_marquee_game_state", fake_marquee_update)

    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(drive_root=tmp_path))
    )
    payload = game_lifecycle.GameStartRequest(
        game_name="Street Fighter II",
        game_id="sf2-id",
        platform="Arcade MAME",
        rom_name="sf2",
        emulator="MAME",
    )

    start_task = asyncio.create_task(game_lifecycle.game_start(payload, request))
    await asyncio.sleep(0)
    assert "new_commercial_start" not in calls

    release_cleanup.set()
    response = await start_task
    await asyncio.sleep(0)

    assert response.success is True
    assert calls.index("old_cleanup_finished") < calls.index("new_commercial_start")
    assert calls[-2:] == ["new_session_context", "new_game_marquee"]
    assert game_lifecycle._active_game["session_id"] == "session-sf2"
    state = _read_runtime_state(tmp_path)
    assert state["mode"] == "in_game"
    assert state["game_title"] == "Street Fighter II"
    assert state["rom_name"] == "sf2"


async def test_game_start_blocks_after_prior_cleanup_failed(tmp_path, monkeypatch):
    async def failed_cleanup(_claimed_game):
        raise RuntimeError("restore transaction failed")

    monkeypatch.setattr(game_lifecycle, "_game_stop_cleanup_task", None)
    monkeypatch.setattr(game_lifecycle, "_active_game", None)
    monkeypatch.setattr(game_lifecycle, "_run_game_stop_cleanup", failed_cleanup)
    failed_task, claimed = game_lifecycle._queue_game_stop_cleanup_with_claim()
    await asyncio.gather(failed_task, return_exceptions=True)
    await asyncio.sleep(0)
    _forbid_game_start_side_effects(monkeypatch)

    assert claimed is False
    assert game_lifecycle._game_stop_cleanup_task is failed_task

    response = await game_lifecycle.game_start(
        game_lifecycle.GameStartRequest(game_name="Street Fighter II"),
        SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(drive_root=tmp_path))),
    )

    assert response.success is False
    assert response.ledblinky_status == "blocked"
    assert response.score_tracking == "blocked"
    assert "cleanup failed" in response.message.lower()
    assert game_lifecycle._active_game is None
    assert not _runtime_state_path(tmp_path).exists()


async def test_game_start_blocks_after_commercial_restore_result_failed(
    tmp_path,
    monkeypatch,
):
    async def failed_restore(_claimed_game):
        return {
            "ledblinky_status": "error: revision-8 neutral restore failed",
            "score_tracking": "closed",
        }

    monkeypatch.setattr(game_lifecycle, "_game_stop_cleanup_task", None)
    monkeypatch.setattr(game_lifecycle, "_active_game", None)
    monkeypatch.setattr(game_lifecycle, "_run_game_stop_cleanup", failed_restore)
    failed_task, claimed = game_lifecycle._queue_game_stop_cleanup_with_claim()
    await failed_task
    await asyncio.sleep(0)
    _forbid_game_start_side_effects(monkeypatch)

    assert claimed is False
    assert game_lifecycle._game_stop_cleanup_task is failed_task

    response = await game_lifecycle.game_start(
        game_lifecycle.GameStartRequest(game_name="Street Fighter II"),
        SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(drive_root=tmp_path))),
    )

    assert response.success is False
    assert "cleanup failed" in response.message.lower()
    assert game_lifecycle._active_game is None
    assert not _runtime_state_path(tmp_path).exists()

    async def recovered_restore(_claimed_game):
        return {"ledblinky_status": "no_state", "score_tracking": "no_active_game"}

    monkeypatch.setattr(game_lifecycle, "_run_game_stop_cleanup", recovered_restore)
    recovery_task, recovery_claimed = (
        game_lifecycle._queue_game_stop_cleanup_with_claim()
    )
    await recovery_task
    await asyncio.sleep(0)

    assert recovery_claimed is False
    assert game_lifecycle._game_stop_cleanup_task is None
    assert await game_lifecycle._wait_for_game_stop_cleanup_before_start() is None


async def test_game_start_blocks_when_prior_cleanup_is_cancelled(tmp_path, monkeypatch):
    cleanup_wait = asyncio.Event()
    cleanup_started = asyncio.Event()

    async def blocked_cleanup(_claimed_game):
        cleanup_started.set()
        await cleanup_wait.wait()

    monkeypatch.setattr(game_lifecycle, "_game_stop_cleanup_task", None)
    monkeypatch.setattr(game_lifecycle, "_active_game", None)
    monkeypatch.setattr(game_lifecycle, "_run_game_stop_cleanup", blocked_cleanup)
    cleanup_task, claimed = game_lifecycle._queue_game_stop_cleanup_with_claim()
    await cleanup_started.wait()
    _forbid_game_start_side_effects(monkeypatch)

    assert claimed is False

    start_task = asyncio.create_task(
        game_lifecycle.game_start(
            game_lifecycle.GameStartRequest(game_name="Street Fighter II"),
            SimpleNamespace(
                app=SimpleNamespace(state=SimpleNamespace(drive_root=tmp_path))
            ),
        )
    )
    await asyncio.sleep(0)
    cleanup_task.cancel()
    response = await start_task
    await asyncio.gather(cleanup_task, return_exceptions=True)
    await asyncio.sleep(0)

    assert response.success is False
    assert "cleanup was interrupted" in response.message.lower()
    assert game_lifecycle._game_stop_cleanup_task is cleanup_task
    assert game_lifecycle._active_game is None
    assert not _runtime_state_path(tmp_path).exists()


async def test_game_start_blocks_without_cancelling_slow_cleanup(tmp_path, monkeypatch):
    cleanup_wait = asyncio.Event()
    cleanup_task = asyncio.create_task(cleanup_wait.wait())
    monkeypatch.setattr(game_lifecycle, "_game_stop_cleanup_task", cleanup_task)
    monkeypatch.setattr(game_lifecycle, "_GAME_STOP_START_WAIT_SECONDS", 0.01)
    monkeypatch.setattr(game_lifecycle, "_active_game", None)
    _forbid_game_start_side_effects(monkeypatch)

    response = await game_lifecycle.game_start(
        game_lifecycle.GameStartRequest(game_name="Street Fighter II"),
        SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(drive_root=tmp_path))),
    )

    assert response.success is False
    assert "cleanup is still running" in response.message.lower()
    assert cleanup_task.done() is False
    assert game_lifecycle._active_game is None
    assert not _runtime_state_path(tmp_path).exists()

    cleanup_task.cancel()
    await asyncio.gather(cleanup_task, return_exceptions=True)


def test_game_start_without_configured_drive_root_skips_runtime_stamp(monkeypatch, caplog):
    _patch_start_side_effects(monkeypatch)
    calls = []

    def fail_if_called(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("RUNTIME-1 must not use runtime_state service fallback")

    monkeypatch.setattr(game_lifecycle, "update_runtime_state", fail_if_called)

    response = _client().post(
        "/api/game/start",
        json={
            "game_name": "F-Zero GX",
            "game_id": "gc-fzero-gx",
            "platform": "Nintendo GameCube",
            "rom_name": "F-Zero GX.iso",
        },
    )

    assert response.status_code == 200
    assert calls == []
    assert "drive_root is missing" in caplog.text


def test_runtime_stamp_failure_does_not_fail_lifecycle_response(tmp_path, monkeypatch, caplog):
    _patch_start_side_effects(monkeypatch)

    def failing_update(*args, **kwargs):
        raise RuntimeError("state disk unavailable")

    monkeypatch.setattr(game_lifecycle, "update_runtime_state", failing_update)

    response = _client(tmp_path).post(
        "/api/game/start",
        json={
            "game_name": "F-Zero GX",
            "game_id": "gc-fzero-gx",
            "platform": "Nintendo GameCube",
            "rom_name": "F-Zero GX.iso",
        },
    )

    assert response.status_code == 200
    assert response.json()["success"] is True
    assert "Failed to stamp lifecycle start event" in caplog.text


def test_router_pid_tracking_suppresses_second_commercial_launch(monkeypatch):
    tracked = []

    class ScoreTracking:
        def record_launch(self, _event):
            return {"session_id": "session-1", "started_at": "now"}

    def fake_track_game_launch(**kwargs):
        tracked.append(kwargs)

    monkeypatch.setattr(game_lifecycle, "get_score_tracking_service", lambda _root: ScoreTracking())
    monkeypatch.setattr(lifecycle_service, "track_game_launch", fake_track_game_launch)

    status = game_lifecycle._bridge_track_game(
        "Pac Man",
        "puckman",
        "Arcade MAME",
        game_id="pacman-id",
        emulator="MAME",
        pid=1234,
    )

    assert status == "tracked"
    assert tracked[0]["dispatch_commercial_lighting"] is False


def test_lifecycle_tracking_keeps_manager_dispatch_for_non_router_callers(monkeypatch):
    launched = []

    class ScoreTracking:
        def record_launch(self, _event):
            return {"session_id": "session-1"}

    class Manager:
        async def game_launch(self, rom, emulator):
            launched.append((rom, emulator))
            return {"success": True}

    monkeypatch.setattr(lifecycle_service, "get_score_tracking_service", lambda _root: ScoreTracking())
    monkeypatch.setattr(
        lifecycle_service.BlinkyProcessManager,
        "get_instance",
        classmethod(lambda _cls: Manager()),
    )

    async def scenario():
        service = lifecycle_service.GameLifecycleService()
        service.track_game(
            game_id="sf2",
            game_title="Street Fighter II",
            platform="Arcade MAME",
            pid=1234,
            emulator="MAME",
            rom_name="sf2",
        )
        await asyncio.sleep(0)

    asyncio.run(scenario())
    assert launched == [("sf2", "MAME")]


def test_lifecycle_tracking_can_suppress_dispatch_without_touching_arbiter(monkeypatch):
    class ScoreTracking:
        def record_launch(self, _event):
            return {"session_id": "session-1"}

    def forbidden_arbiter():
        raise AssertionError("lifecycle tracking must not claim native LED ownership")

    def forbidden_manager():
        raise AssertionError("router-owned launch must not dispatch twice")

    monkeypatch.setattr(lifecycle_service, "get_score_tracking_service", lambda _root: ScoreTracking())
    monkeypatch.setattr(lifecycle_service, "get_led_arbiter", forbidden_arbiter)
    monkeypatch.setattr(
        lifecycle_service.BlinkyProcessManager,
        "get_instance",
        classmethod(lambda _cls: forbidden_manager()),
    )

    lifecycle_service.GameLifecycleService().track_game(
        game_id="sf2",
        game_title="Street Fighter II",
        platform="Arcade MAME",
        pid=1234,
        emulator="MAME",
        rom_name="sf2",
        dispatch_commercial_lighting=False,
    )


def test_shared_game_exit_gate_coalesces_concurrent_pid_exits(monkeypatch):
    class Manager:
        def __init__(self):
            self.active = True
            self.calls = []

        def has_game_lighting_state(self):
            return self.active

        async def game_stop(self, *, reason):
            self.calls.append(reason)
            await asyncio.sleep(0)
            self.active = False
            return {"success": True, "restore_state": "restored"}

    manager = Manager()
    monkeypatch.setattr(
        lifecycle_service.BlinkyProcessManager,
        "get_existing_instance",
        classmethod(lambda _cls: manager),
    )

    async def scenario():
        return await asyncio.gather(
            lifecycle_service.restore_game_lighting_on_exit(),
            lifecycle_service.restore_game_lighting_on_exit(),
        )

    results = asyncio.run(scenario())
    assert manager.calls == ["game_exit"]
    assert results[0]["restore_state"] == "restored"
    assert results[1]["restore_state"] == "noop"


def test_lifecycle_proof_endpoints_record_only_and_never_dispatch(monkeypatch):
    def forbidden_manager():
        raise AssertionError("proof endpoints must not resolve a physical owner")

    monkeypatch.setattr(
        game_lifecycle.BlinkyProcessManager,
        "get_instance",
        classmethod(lambda _cls: forbidden_manager()),
    )
    game_lifecycle._reset_lifecycle_proof_for_tests()
    client = _client()

    start = client.post(
        "/api/game/lifecycle-proof/start",
        json={"gameTitle": "Pac Man", "gameId": "pacman-id", "system_id": "Arcade MAME"},
    )
    exit_response = client.post(
        "/api/game/lifecycle-proof/exit",
        json={"title": "Pac Man", "game_id": "pacman-id"},
    )
    status = client.get("/api/game/lifecycle-proof/status")

    assert start.status_code == 200
    assert exit_response.status_code == 200
    proof = status.json()["plugin_lifecycle"]
    assert proof["start_count"] == 1
    assert proof["exit_count"] == 1
    assert proof["last_start"]["title"] == "Pac Man"
    assert proof["last_exit"]["game_id"] == "pacman-id"
