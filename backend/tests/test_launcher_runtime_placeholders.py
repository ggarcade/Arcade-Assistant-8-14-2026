from pathlib import Path
from types import SimpleNamespace

import pytest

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


def test_expand_runtime_placeholders_rehomes_stale_identity_state(monkeypatch, tmp_path):
    from backend.constants.drive_root import expand_runtime_placeholders

    identity_root = tmp_path / "Arcade Assistant Local"
    monkeypatch.setenv("AA_IDENTITY_ROOT", str(identity_root))

    expanded = expand_runtime_placeholders(
        r'-f --appendconfig "W:\Arcade Assistant Master Build\Arcade Assistant Local\.aa\state\wiz\canonical_configs\nes.cfg"'
    )

    assert str(identity_root / ".aa" / "state" / "wiz" / "canonical_configs" / "nes.cfg") in expanded
    assert "Arcade Assistant Master Build" not in expanded


def _launch_test_game(platform="Arcade"):
    return Game(
        id="pid-test",
        title="PID Test",
        platform=platform,
        application_path="Games/Test/game.zip",
    )


def test_try_launch_method_preserves_direct_mame_pid():
    launcher = object.__new__(GameLauncher)
    launcher._launch_direct = lambda _game, _profile: {
        "success": True,
        "command": "mame.exe game",
        "pid": 4321,
    }

    response, failure = launcher._try_launch_method(
        _launch_test_game(),
        "direct",
        lambda _game: pytest.fail("direct launch must use _launch_direct"),
    )

    assert failure is None
    assert response.success is True
    assert response.method_used == "direct"
    assert response.pid == 4321


def test_real_direct_mame_branch_returns_stderr_trap_pid(monkeypatch, tmp_path):
    monkeypatch.setenv("AA_ADAPTER_DRY_RUN", "0")
    launcher = object.__new__(GameLauncher)
    launcher._direct_sem = SimpleNamespace(acquire=lambda: None, release=lambda: None)
    launcher._resolve_rom_path = lambda _game: tmp_path / "galaga.zip"
    launcher._build_mame_command = lambda _rom: [
        str(tmp_path / "mame.exe"),
        "galaga",
    ]
    launcher._launch_with_stderr_trap = lambda _command, cwd=None: {
        "success": True,
        "command": "mame.exe galaga",
        "return_code": None,
        "stderr": "",
        "timestamp": "2026-07-29T00:00:00+00:00",
        "pid": 4321,
    }

    result = launcher._launch_direct(_launch_test_game())

    assert result["success"] is True
    assert result["pid"] == 4321


def test_try_launch_method_preserves_other_emulator_pid():
    launcher = object.__new__(GameLauncher)

    response, failure = launcher._try_launch_method(
        _launch_test_game("Sega Dreamcast"),
        "detected_emulator",
        lambda _game: {
            "success": True,
            "command": "redream.exe game.chd",
            "pid": 8765,
        },
    )

    assert failure is None
    assert response.success is True
    assert response.method_used == "detected_emulator"
    assert response.pid == 8765


def test_detected_emulator_returns_spawned_pid(tmp_path):
    emulator_exe = tmp_path / "emu.exe"
    emulator_exe.write_text("", encoding="utf-8")
    emulator = SimpleNamespace(
        title="Test Emulator",
        resolve_path=lambda _root: emulator_exe,
        working_directory=str(tmp_path),
    )
    mapping = SimpleNamespace(command_line="")
    launcher = object.__new__(GameLauncher)
    launcher.emulator_config = SimpleNamespace(
        emulators={"test": emulator},
        get_emulator_for_platform=lambda _platform: (emulator, mapping),
    )
    launcher._get_launchbox_root = lambda: tmp_path
    launcher._build_emulator_command = lambda _game, _emulator, _mapping: [
        str(emulator_exe),
        "game.rom",
    ]
    launcher._execute_emulator = lambda _command, _emulator: 8765

    result = launcher._launch_via_detected_emulator(
        _launch_test_game("Test Platform")
    )

    assert result["success"] is True
    assert result["pid"] == 8765


def test_execute_emulator_returns_popen_pid(monkeypatch, tmp_path):
    launcher = object.__new__(GameLauncher)
    emulator = SimpleNamespace(
        title="Test Emulator",
        working_directory=str(tmp_path),
    )
    monkeypatch.setattr(
        "backend.services.launcher.subprocess.Popen",
        lambda *_args, **_kwargs: SimpleNamespace(pid=2468),
    )

    pid = launcher._execute_emulator(
        [str(tmp_path / "emu.exe"), "game.rom"],
        emulator,
    )

    assert pid == 2468


@pytest.mark.parametrize(
    "launch_result",
    [
        {"success": True, "command": "emu.exe game"},
        {"success": True, "command": "emu.exe game", "pid": None},
        {"success": True, "command": "emu.exe game", "pid": True},
        {"success": True, "command": "emu.exe game", "pid": "4321"},
        {"success": True, "command": "emu.exe game", "pid": 0},
        {"success": True, "command": "emu.exe game", "pid": -1},
    ],
)
def test_try_launch_method_ignores_missing_or_invalid_pid(launch_result):
    launcher = object.__new__(GameLauncher)

    response, failure = launcher._try_launch_method(
        _launch_test_game("Sega Dreamcast"),
        "detected_emulator",
        lambda _game: launch_result,
    )

    assert failure is None
    assert response.success is True
    assert response.pid is None
