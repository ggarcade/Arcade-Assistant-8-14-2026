import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import game_lifecycle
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

    async def fake_apply_genre_theme(*args, **kwargs):
        return "theme_ok"

    async def fake_session_update(*args, **kwargs):
        return None

    async def fake_marquee_update(*args, **kwargs):
        return None

    monkeypatch.setattr(game_lifecycle, "_call_ledblinky", fake_call_ledblinky)
    monkeypatch.setattr(game_lifecycle, "_apply_genre_theme", fake_apply_genre_theme)
    monkeypatch.setattr(game_lifecycle, "_bridge_track_game", lambda *args, **kwargs: "tracked")
    monkeypatch.setattr(game_lifecycle, "_bridge_update_session", fake_session_update)
    monkeypatch.setattr(game_lifecycle, "_push_marquee_game_state", fake_marquee_update)
    monkeypatch.setattr(launchbox_parser.parser, "get_game_by_id", lambda _game_id: None)


def _patch_stop_side_effects(monkeypatch):
    def fake_schedule_task(coro):
        coro.close()

    monkeypatch.setattr(game_lifecycle, "_schedule_task", fake_schedule_task)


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

    async def fake_binding(*args, **kwargs):
        return {"status": "skipped"}

    monkeypatch.setattr(game_lifecycle, "_call_ledblinky", fake_call_ledblinky)
    monkeypatch.setattr(game_lifecycle, "_bridge_track_game", lambda *args, **kwargs: "tracked")
    monkeypatch.setattr(game_lifecycle, "_bridge_update_session", fake_session_update)
    monkeypatch.setattr(game_lifecycle, "_push_marquee_game_state", fake_marquee_update)
    monkeypatch.setattr(game_lifecycle, "_apply_bound_led_profile_for_start", fake_binding)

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

    async def fake_binding(*args, **kwargs):
        return {"status": "skipped"}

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
    monkeypatch.setattr(game_lifecycle, "_apply_bound_led_profile_for_start", fake_binding)

    response = _client(tmp_path).post(
        "/api/game/start",
        json={"title": "Pac Man", "gameId": game_id, "platform": "Arcade MAME"},
    )

    assert response.status_code == 200
    assert calls[0][0][1] == "puckman"
    assert calls[0][1]["emulator"] == "MAME"
    assert _read_runtime_state(tmp_path)["rom_name"] == "puckman"


def test_call_ledblinky_game_start_uses_rom_as_first_argument(tmp_path, monkeypatch):
    exe = tmp_path / "LEDBlinky.exe"
    exe.write_text("", encoding="utf-8")
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(game_lifecycle, "LEDBLINKY_EXE", exe)
    monkeypatch.setattr(game_lifecycle.subprocess, "run", fake_run)

    result = asyncio.run(
        game_lifecycle._call_ledblinky(
            "1",
            r"W:\Roms\MAME\puckman.zip",
            emulator="MAME",
            platform="Arcade MAME",
        )
    )

    assert result == "ok"
    assert calls[0][0] == [str(exe), "puckman", "MAME"]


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
