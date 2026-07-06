"""Tests for the universal Arcade Assistant launch route."""

from unittest.mock import Mock

import pytest

from backend.models.game import Game
from backend.routers import aa_launch
from backend.services.adapters import pcsx2_adapter


@pytest.mark.parametrize(
    "platform",
    [
        "Sony PlayStation 2",
        "Sony Playstation 2",
        "PlayStation 2",
        "Playstation 2",
        "PS2",
    ],
)
def test_aa_launch_routes_ps2_platforms_to_pcsx2(platform):
    assert aa_launch._get_adapter_for_platform(platform) == "pcsx2"


def test_pcsx2_adapter_resolves_against_supplied_drive_root(monkeypatch, tmp_path):
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)

    exe = tmp_path / "LaunchBox" / "Emulators" / "PCSX2" / "pcsx2-qt.exe"
    bios = exe.parent / "bios" / "scph39001.bin"
    rom = tmp_path / "LaunchBox" / "Games" / "Sony PlayStation 2" / "Gran Turismo 4.iso"
    exe.parent.mkdir(parents=True)
    bios.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    bios.write_bytes(b"0" * (4 * 1024 * 1024))
    rom.write_text("", encoding="utf-8")
    game = Game(
        id="ps2-adapter-1",
        title="Gran Turismo 4",
        platform="Sony PlayStation 2",
        application_path="Games/Sony PlayStation 2/Gran Turismo 4.iso",
    )

    cfg = pcsx2_adapter.resolve(game, {"drive_root": str(tmp_path)})

    assert cfg["exe"] == str(exe)
    assert cfg["cwd"] == str(exe.parent)
    assert cfg["romfile"] == str(rom.resolve())
    assert "-batch" in cfg["args"]


def test_pcsx2_adapter_reports_missing_bios(monkeypatch, tmp_path):
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)

    exe = tmp_path / "LaunchBox" / "Emulators" / "PCSX2" / "pcsx2-qt.exe"
    rom = tmp_path / "LaunchBox" / "Games" / "Sony PlayStation 2" / "SSX Tricky.gz"
    exe.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    rom.write_text("", encoding="utf-8")
    game = Game(
        id="ps2-adapter-missing-bios",
        title="SSX Tricky",
        platform="Sony PlayStation 2",
        application_path="Games/Sony PlayStation 2/SSX Tricky.gz",
    )

    cfg = pcsx2_adapter.resolve(game, {"drive_root": str(tmp_path)})

    assert cfg["success"] is False
    assert cfg["error_code"] == "missing_bios"
    assert cfg["message"].startswith("MISSING-BIOS:")


@pytest.mark.asyncio
async def test_aa_launch_uses_pcsx2_adapter_for_ps2(monkeypatch, tmp_path):
    game = Game(
        id="ps2-aa-1",
        title="Gran Turismo 4",
        platform="Sony PlayStation 2",
        application_path="Games/Sony PlayStation 2/Gran Turismo 4.iso",
    )
    request = Mock()
    request.app = Mock()
    request.app.state = Mock()
    request.app.state.drive_root = tmp_path
    request.headers = {"x-panel": "pegasus"}

    resolved = {
        "exe": str(tmp_path / "LaunchBox" / "Emulators" / "PCSX2" / "pcsx2-qt.exe"),
        "args": ["-fullscreen", "-batch", str(tmp_path / "Roms" / "Sony PlayStation 2" / "Gran Turismo 4.iso")],
        "cwd": str(tmp_path / "LaunchBox" / "Emulators" / "PCSX2"),
        "romfile": str(tmp_path / "Roms" / "Sony PlayStation 2" / "Gran Turismo 4.iso"),
    }

    tracking_service = Mock()
    tracking_service.record_launch = Mock(return_value={"session_id": "session-1"})

    monkeypatch.setattr(aa_launch.parser, "get_game_by_id", Mock(return_value=game))
    monkeypatch.setattr(aa_launch.pcsx2_adapter, "resolve", Mock(return_value=resolved))
    monkeypatch.setattr(aa_launch, "_run_command", Mock(return_value={"success": True, "pid": 4321}))
    monkeypatch.setattr(aa_launch.marquee_router, "persist_current_game", Mock())
    monkeypatch.setattr(aa_launch, "update_runtime_state", Mock())
    monkeypatch.setattr(aa_launch, "get_score_tracking_service", Mock(return_value=tracking_service))
    monkeypatch.setattr("backend.services.game_lifecycle.track_game_launch", Mock())

    response = await aa_launch.launch_game(
        request,
        aa_launch.LaunchRequest(id=game.id),
    )

    assert response.success is True
    assert response.adapter == "pcsx2"
    assert response.emulator == "PCSX2"
    assert response.game_id == game.id
    assert "pcsx2-qt.exe" in response.command
    assert "-batch" in response.command
    aa_launch.pcsx2_adapter.resolve.assert_called_once_with(game, {"drive_root": str(tmp_path)})
    aa_launch._run_command.assert_called_once_with(response.command, resolved["cwd"])
