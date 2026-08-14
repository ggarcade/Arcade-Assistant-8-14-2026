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
        def note_selection(self, resolution):
            calls.append(("noted", resolution["rom"], resolution["emulator"]))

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
        json={
            "gameId": GAME_ID,
            "rom": "invented_pacman",
            "title": "Pac Man",
            "emulator": "Caller MAME",
            "emulatorId": "invented-emulator-id",
        },
        headers=_headers(),
    )

    assert response.status_code == 200
    assert calls == [("noted", "puckman", "MAME"), ("launch", "puckman", "MAME")]
    body = response.json()
    assert body["resolution"]["source"] == "launchbox_game_id"
    assert body["resolution"]["rom"] == "puckman"
    assert body["resolution"]["emulator_id"] == "mame-emulator-id"


def test_blinky_game_launch_treats_guid_rom_as_game_id(tmp_path, monkeypatch):
    _patch_game_lookup(monkeypatch)
    calls = _patch_blinky_manager(monkeypatch)

    response = _client(tmp_path).post(
        "/api/local/led/blinky/game-launch",
        json={"rom": GAME_ID, "title": "Pac Man", "emulator": "MAME"},
        headers=_headers(),
    )

    assert response.status_code == 200
    assert calls == [("noted", "puckman", "MAME"), ("launch", "puckman", "MAME")]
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
    assert calls == [("noted", "puckman", "MAME"), ("selected", "puckman", "MAME")]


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
    assert calls == [("noted", "crazy_taxi", "Flycast"), ("launch", "crazy_taxi", "Flycast")]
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


def test_blinky_rejects_missing_game_id_without_using_fallback_rom(tmp_path, monkeypatch):
    monkeypatch.setattr(led.parser, "get_game_by_id", lambda requested: None)
    calls = _patch_blinky_manager(monkeypatch)

    response = _client(tmp_path).post(
        "/api/local/led/blinky/game-selected",
        json={"gameId": GAME_ID, "rom": "plausible_but_wrong", "emulator": "MAME"},
        headers=_headers(),
    )

    assert response.status_code == 422
    assert "will not guess a ROM alias" in response.json()["detail"]
    assert calls == []


def test_blinky_rejects_game_lookup_failure_without_using_fallback_rom(tmp_path, monkeypatch):
    def fail_lookup(requested):
        raise RuntimeError(f"Could not read {requested}")

    monkeypatch.setattr(led.parser, "get_game_by_id", fail_lookup)
    calls = _patch_blinky_manager(monkeypatch)

    response = _client(tmp_path).post(
        "/api/local/led/blinky/game-launch",
        json={"gameId": GAME_ID, "rom": "plausible_but_wrong", "emulator": "MAME"},
        headers=_headers(),
    )

    assert response.status_code == 422
    assert "will not guess a ROM alias" in response.json()["detail"]
    assert calls == []


def test_blinky_rejects_game_without_usable_rom_path(tmp_path, monkeypatch):
    game = _patch_game_lookup(monkeypatch)
    game.rom_path = ""
    game.application_path = ""
    calls = _patch_blinky_manager(monkeypatch)

    response = _client(tmp_path).post(
        "/api/local/led/blinky/game-launch",
        json={"gameId": GAME_ID, "rom": "plausible_but_wrong", "emulator": "MAME"},
        headers=_headers(),
    )

    assert response.status_code == 422
    assert "usable ROM path" in response.json()["detail"]
    assert calls == []


def test_blinky_rejects_caller_emulator_id_for_authoritative_game(tmp_path, monkeypatch):
    game = _patch_game_lookup(monkeypatch)
    game.platform = "Unknown Console"
    game.emulator_id = None
    data_dir = tmp_path / "LaunchBox" / "Data"
    data_dir.mkdir(parents=True)
    (data_dir / "Emulators.xml").write_text(
        "<LaunchBox><Emulator><ID>caller-emulator-id</ID><Title>MAME</Title>"
        "<ApplicationPath>mame.exe</ApplicationPath></Emulator></LaunchBox>",
        encoding="utf-8",
    )
    calls = _patch_blinky_manager(monkeypatch)

    response = _client(tmp_path).post(
        "/api/local/led/blinky/game-launch",
        json={"gameId": GAME_ID, "emulatorId": "caller-emulator-id"},
        headers=_headers(),
    )

    assert response.status_code == 422
    assert calls == []


def test_blinky_rejects_caller_emulator_name_for_authoritative_game(tmp_path, monkeypatch):
    game = _patch_game_lookup(monkeypatch)
    game.platform = "Unknown Console"
    game.emulator_id = None
    calls = _patch_blinky_manager(monkeypatch)

    response = _client(tmp_path).post(
        "/api/local/led/blinky/game-launch",
        json={"gameId": GAME_ID, "emulator": "MAME"},
        headers=_headers(),
    )

    assert response.status_code == 422
    assert calls == []


def test_blinky_does_not_record_caller_emulator_id_for_authoritative_game(
    tmp_path,
    monkeypatch,
):
    game = _patch_game_lookup(monkeypatch)
    game.emulator_id = None
    calls = _patch_blinky_manager(monkeypatch)

    response = _client(tmp_path).post(
        "/api/local/led/blinky/game-launch",
        json={"gameId": GAME_ID, "emulatorId": "invented-emulator-id"},
        headers=_headers(),
    )

    assert response.status_code == 200
    assert calls == [("noted", "puckman", "MAME"), ("launch", "puckman", "MAME")]
    assert response.json()["resolution"]["emulator_id"] is None


def test_blinky_rejects_unresolved_guid_rom_as_raw_alias(tmp_path, monkeypatch):
    monkeypatch.setattr(led.parser, "get_game_by_id", lambda requested: None)
    calls = _patch_blinky_manager(monkeypatch)

    response = _client(tmp_path).post(
        "/api/local/led/blinky/game-launch",
        json={"rom": GAME_ID, "title": "Pac Man", "emulator": "MAME"},
        headers=_headers(),
    )

    assert response.status_code == 422
    assert "will not guess a ROM alias" in response.json()["detail"]
    assert calls == []


def test_blinky_retains_raw_rom_compatibility_without_game_id(tmp_path, monkeypatch):
    calls = _patch_blinky_manager(monkeypatch)

    response = _client(tmp_path).post(
        "/api/local/led/blinky/game-launch",
        json={"rom": "sf2", "emulator": "MAME"},
        headers=_headers(),
    )

    assert response.status_code == 200
    assert calls == [("noted", "sf2", "MAME"), ("launch", "sf2", "MAME")]
    assert response.json()["resolution"]["source"] == "payload_rom"
