from types import SimpleNamespace
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from backend.services.adapters import duckstation_adapter


def test_duckstation_handles_sony_playstation_controller_lane():
    game = SimpleNamespace(platform="Sony Playstation")

    ok, reason = duckstation_adapter.can_handle(game, {}, return_reason=True)

    assert ok is True
    assert "platform_key=sony playstation" in reason
    assert "rejected_gun_lane=False" in reason


def test_duckstation_rejects_psx_gun_games_even_after_normalization():
    game = SimpleNamespace(platform="PSX Gun Games")

    ok, reason = duckstation_adapter.can_handle(game, {}, return_reason=True)

    assert ok is False
    assert "platform_key=sony playstation" in reason
    assert "rejected_gun_lane=True" in reason


def test_duckstation_rejects_raw_gun_platform_aliases():
    for platform in (
        "Sony Playstation Gun Games",
        "Sony Playstation Light Gun Games",
        "PSX Lightgun",
        "Playstation (Light Guns)",
    ):
        game = SimpleNamespace(platform=platform)

        ok, reason = duckstation_adapter.can_handle(game, {}, return_reason=True)

        assert ok is False, platform
        assert "rejected_gun_lane=True" in reason


def test_duckstation_command_uses_batch_fullscreen_separator_and_no_portable(tmp_path, monkeypatch):
    exe = tmp_path / "Emulators" / "Duckstation" / "duckstation-qt-x64-ReleaseLTCG.exe"
    rom = tmp_path / "Console ROMs" / "playstation" / "Castlevania - Symphony of the Night (USA).chd"
    exe.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    rom.write_text("", encoding="utf-8")
    monkeypatch.setattr(duckstation_adapter, "find_emulator_exe", lambda hint: exe)

    game = SimpleNamespace(platform="Sony Playstation", application_path=str(rom))

    resolved = duckstation_adapter.resolve(game, {})

    assert resolved["exe"] == str(exe)
    assert resolved["cwd"] == str(exe.parent)
    assert resolved["args"] == ["-batch", "-fullscreen", "--", str(rom)]
    assert "-portable" not in resolved["args"]


def test_duckstation_resolves_launchbox_relative_chd_to_absolute_path(tmp_path, monkeypatch):
    launchbox = tmp_path / "LaunchBox"
    exe = tmp_path / "Emulators" / "Duckstation" / "duckstation-qt-x64-ReleaseLTCG.exe"
    rom = tmp_path / "Console ROMs" / "playstation" / "Castlevania - Symphony of the Night (USA).chd"
    exe.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    launchbox.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    rom.write_text("", encoding="utf-8")
    monkeypatch.setattr(duckstation_adapter, "find_emulator_exe", lambda hint: exe)
    monkeypatch.setattr(duckstation_adapter.LaunchBoxPaths, "LAUNCHBOX_ROOT", launchbox)
    monkeypatch.setattr(duckstation_adapter.LaunchBoxPaths, "AA_DRIVE_ROOT", str(tmp_path))

    game = SimpleNamespace(
        platform="Sony Playstation",
        application_path=r"..\Console ROMs\playstation\Castlevania - Symphony of the Night (USA).chd",
    )

    resolved = duckstation_adapter.resolve(game, {})

    assert resolved["args"] == ["-batch", "-fullscreen", "--", str(rom.resolve())]
    assert "-portable" not in resolved["args"]


def test_duckstation_adapter_is_registered_without_environment_flag(monkeypatch):
    monkeypatch.delenv("AA_ENABLE_ADAPTER_DUCKSTATION", raising=False)

    from backend.services import launcher_registry

    assert launcher_registry.ADAPTER_STATUS.get("duckstation") == "ok"
    assert any(
        getattr(adapter, "__name__", "").endswith("duckstation_adapter")
        for adapter in launcher_registry.REGISTERED
    )


def test_launchbox_playstation_lane_split_maps_controller_to_duckstation_and_guns_to_retroarch_gun():
    master_root = Path(__file__).resolve().parents[3]
    xml_path = master_root / "LaunchBox" / "Data" / "Emulators.xml"
    if not xml_path.exists():
        pytest.skip("LaunchBox Emulators.xml is not present in this test environment")

    root = ET.parse(xml_path).getroot()
    emulator_titles = {
        (emu.findtext("ID") or "").strip(): (emu.findtext("Title") or "").strip()
        for emu in root.findall(".//Emulator")
    }
    mappings = []
    for platform in root.findall(".//EmulatorPlatform"):
        mappings.append(
            {
                "emulator": (platform.findtext("Emulator") or "").strip(),
                "platform": (platform.findtext("Platform") or "").strip(),
                "command": (platform.findtext("CommandLine") or "").strip(),
                "default": (platform.findtext("Default") or "").strip().lower(),
            }
        )

    controller_default = [
        mapping
        for mapping in mappings
        if mapping["platform"] == "Sony Playstation" and mapping["default"] == "true"
    ]
    gun_default = [
        mapping
        for mapping in mappings
        if mapping["platform"] == "PSX Gun Games" and mapping["default"] == "true"
    ]

    assert len(controller_default) == 1
    assert emulator_titles[controller_default[0]["emulator"]] == "DuckStation"
    assert controller_default[0]["command"] == "-batch -fullscreen --"
    assert len(gun_default) == 1
    assert emulator_titles[gun_default[0]["emulator"]] == "Retroarch Gun"
    assert gun_default[0]["command"] == '-L "cores\\mednafen_psx_libretro.dll"'


def test_sony_playstation_platform_xml_migrates_all_controller_games_to_duckstation():
    master_root = Path(__file__).resolve().parents[3]
    xml_path = master_root / "LaunchBox" / "Data" / "Platforms" / "Sony Playstation.xml"
    if not xml_path.exists():
        pytest.skip("LaunchBox Sony Playstation.xml is not present in this test environment")

    root = ET.parse(xml_path).getroot()
    games = root.findall(".//Game")
    emulator_ids = [(game.findtext("Emulator") or "").strip() for game in games]

    assert len(games) == 71
    assert set(emulator_ids) == {"3cff7d1b-2973-43f8-9c0f-219bb98b7b51"}


def test_psx_gun_games_platform_xml_remains_on_retroarch_gun():
    master_root = Path(__file__).resolve().parents[3]
    xml_path = master_root / "LaunchBox" / "Data" / "Platforms" / "PSX Gun Games.xml"
    if not xml_path.exists():
        pytest.skip("LaunchBox PSX Gun Games.xml is not present in this test environment")

    root = ET.parse(xml_path).getroot()
    games = root.findall(".//Game")
    emulator_ids = [(game.findtext("Emulator") or "").strip() for game in games]

    assert len(games) == 25
    assert set(emulator_ids) == {"31fe838b-c294-46fb-8631-67e505e01bd2"}
