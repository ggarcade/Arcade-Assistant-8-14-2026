from pathlib import Path
from types import SimpleNamespace

from backend.models.game import Game
from backend.services.launcher import GameLauncher


def test_build_emulator_command_expands_runtime_placeholders(monkeypatch, tmp_path):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))

    launchbox_root = tmp_path / "LaunchBox"
    emulator_dir = launchbox_root / "Emulators" / "TestEmu"
    emulator_dir.mkdir(parents=True, exist_ok=True)
    emulator_exe = emulator_dir / "emu.exe"
    emulator_exe.write_text("", encoding="utf-8")

    launcher = object.__new__(GameLauncher)
    launcher.emulator_config = SimpleNamespace(launchbox_root=str(launchbox_root))

    game = Game(
        id="tron",
        title="Tron",
        platform="Arcade",
        application_path=r"Games\Arcade\tron.zip",
    )
    emulator = SimpleNamespace(
        resolve_path=lambda _root: emulator_exe,
        command_line='--fallback "${AA_DRIVE_ROOT}\\fallback.cfg"',
    )
    mapping = SimpleNamespace(
        command_line='--appendconfig "${AA_DRIVE_ROOT}\\configs\\emu.cfg" --lb-root "${LAUNCHBOX_ROOT}"',
    )

    command = launcher._build_emulator_command(game, emulator, mapping)

    assert command[0] == str(emulator_exe)
    assert "--appendconfig" in command
    assert str(tmp_path / "configs" / "emu.cfg") in command
    assert "--lb-root" in command
    assert str(launchbox_root) in command
    assert str(launchbox_root / "Games" / "Arcade" / "tron.zip") == command[-1]


def test_build_emulator_command_uses_emulator_level_command_line_when_mapping_is_empty(monkeypatch, tmp_path):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))

    launchbox_root = tmp_path / "LaunchBox"
    emulator_exe = launchbox_root / "Emulators" / "TestEmu" / "emu.exe"
    emulator_exe.parent.mkdir(parents=True, exist_ok=True)
    emulator_exe.write_text("", encoding="utf-8")

    launcher = object.__new__(GameLauncher)
    launcher.emulator_config = SimpleNamespace(launchbox_root=str(launchbox_root))

    game = Game(
        id="tron",
        title="Tron",
        platform="Arcade",
        application_path=str(tmp_path / "roms" / "tron.zip"),
    )
    emulator = SimpleNamespace(
        resolve_path=lambda _root: emulator_exe,
        command_line='--from-emulator "${LAUNCHBOX_ROOT}\\Core"',
    )
    mapping = SimpleNamespace(command_line="")

    command = launcher._build_emulator_command(game, emulator, mapping)

    assert "--from-emulator" in command
    assert str(launchbox_root / "Core") in command
    assert command[-1] == str(tmp_path / "roms" / "tron.zip")
