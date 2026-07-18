from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import led


GAME_ID = "59979116-35d4-4384-95f9-4e07799696e6"


def _client(tmp_path):
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {
        "sanctioned_paths": [
            "configs",
            "configs/ledblinky",
            "configs/ledblinky/profiles",
            "backups",
        ]
    }
    app.include_router(led.router, prefix="/api/local/led")
    return TestClient(app)


def _headers():
    return {"x-scope": "config"}


def _patch_game_lookup(monkeypatch, game_id=GAME_ID):
    game = SimpleNamespace(
        id=game_id,
        title="Pac Man",
        platform="Arcade MAME",
        rom_path=r"W:\Roms\MAME\puckman.zip",
        application_path=r"W:\Roms\MAME\puckman.zip",
    )
    monkeypatch.setattr(led.parser, "get_game_by_id", lambda requested: game if requested == game_id else None)
    return game


def _patch_blinky_manager(monkeypatch):
    calls = []

    class FakeManager:
        async def game_selected(self, rom, emulator):
            calls.append(("selected", rom, emulator))
            return {"success": True, "event": "game_selected", "rom": rom, "emulator": emulator}

        async def game_launch(self, rom, emulator):
            calls.append(("launch", rom, emulator))
            return {"success": True, "event": "game_launch", "rom": rom, "emulator": emulator}

    monkeypatch.setattr(led.BlinkyProcessManager, "get_instance", classmethod(lambda cls: FakeManager()))
    return calls


def test_blinky_game_launch_resolves_game_id_to_mame_rom(tmp_path, monkeypatch):
    _patch_game_lookup(monkeypatch)
    calls = _patch_blinky_manager(monkeypatch)

    response = _client(tmp_path).post(
        "/api/local/led/blinky/game-launch",
        json={"gameId": GAME_ID, "title": "Pac Man", "emulator": "MAME"},
        headers=_headers(),
    )

    assert response.status_code == 200
    assert calls == [("launch", "puckman", "MAME")]
    body = response.json()
    assert body["resolution"]["source"] == "launchbox_game_id"
    assert body["resolution"]["rom"] == "puckman"


def test_blinky_game_launch_treats_guid_rom_as_game_id(tmp_path, monkeypatch):
    _patch_game_lookup(monkeypatch)
    calls = _patch_blinky_manager(monkeypatch)

    response = _client(tmp_path).post(
        "/api/local/led/blinky/game-launch",
        json={"rom": GAME_ID, "title": "Pac Man", "emulator": "MAME"},
        headers=_headers(),
    )

    assert response.status_code == 200
    assert calls == [("launch", "puckman", "MAME")]
    assert response.json()["resolution"]["game_id"] == GAME_ID


def test_blinky_game_selected_resolves_game_id_before_debounce(tmp_path, monkeypatch):
    _patch_game_lookup(monkeypatch)
    calls = _patch_blinky_manager(monkeypatch)

    response = _client(tmp_path).post(
        "/api/local/led/blinky/game-selected",
        json={"game_id": GAME_ID, "title": "Pac Man", "emulator": "MAME"},
        headers=_headers(),
    )

    assert response.status_code == 200
    assert calls == [("selected", "puckman", "MAME")]
