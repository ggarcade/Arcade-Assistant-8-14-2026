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
        emulator_id="mame-emulator-id",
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


def test_blinky_resolves_retroarch_core_instead_of_platform_name(tmp_path, monkeypatch):
    game = _patch_game_lookup(monkeypatch)
    game.platform = "Sega Dreamcast"
    game.rom_path = r"W:\Roms\Dreamcast\crazy_taxi.chd"
    game.application_path = game.rom_path
    game.emulator_id = "retroarch-id"
    data_dir = tmp_path / "LaunchBox" / "Data"
    data_dir.mkdir(parents=True)
    (data_dir / "Emulators.xml").write_text(
        "<LaunchBox><Emulator><ID>retroarch-id</ID><Title>RetroArch</Title>"
        "<ApplicationPath>..\\Emulators\\RetroArch\\retroarch.exe</ApplicationPath></Emulator>"
        "<EmulatorPlatform><Emulator>retroarch-id</Emulator><Platform>Sega Dreamcast</Platform>"
        "<Default>true</Default><CommandLine>-L &quot;cores\\flycast_libretro.dll&quot;</CommandLine>"
        "</EmulatorPlatform></LaunchBox>",
        encoding="utf-8",
    )
    calls = _patch_blinky_manager(monkeypatch)

    response = _client(tmp_path).post(
        "/api/local/led/blinky/game-launch",
        json={"gameId": GAME_ID, "title": "Crazy Taxi", "emulator": "Sega Dreamcast"},
        headers=_headers(),
    )

    assert response.status_code == 200
    assert calls == [("launch", "crazy_taxi", "Flycast")]
    assert response.json()["resolution"]["emulator"] == "Flycast"


def test_blinky_rejects_unresolved_platform_as_emulator(tmp_path, monkeypatch):
    game = _patch_game_lookup(monkeypatch)
    game.platform = "Unknown Console"
    game.emulator_id = "missing-emulator-id"
    calls = _patch_blinky_manager(monkeypatch)

    response = _client(tmp_path).post(
        "/api/local/led/blinky/game-launch",
        json={"gameId": GAME_ID, "emulator": "Unknown Console"},
        headers=_headers(),
    )

    assert response.status_code == 422
    assert calls == []
