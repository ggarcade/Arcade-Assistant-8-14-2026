import threading
from pathlib import Path
from unittest.mock import patch

from backend.models.game import Game
from backend.services.launcher import GameLauncher


def _launcher_without_init():
    launcher = GameLauncher.__new__(GameLauncher)
    launcher._direct_sem = threading.Semaphore(1)
    return launcher


def _mame_game():
    return Game(
        id="dkong",
        title="Donkey Kong",
        platform="Arcade MAME",
        genre="Platform",
        application_path="C:/Roms/MAME/dkong.zip",
    )


def test_run_adapter_process_routes_redream_no_pipe_through_agent():
    with patch("backend.services.launcher._launch_via_agent", return_value={"ok": True, "pid": 4242}) as launch_via_agent:
        with patch("backend.services.launcher.subprocess.Popen") as popen:
            GameLauncher._run_adapter_process(
                exe=r"W:\Arcade Assistant Master Build\LaunchBox\Emulators\redream.x86_64-windows-v1.5.0\redream.exe",
                args=[r"W:\Arcade Assistant Master Build\Console ROMs\Sega Dreamcast\roms\Capcom vs. SNK (USA).chd"],
                cwd=r"W:\Arcade Assistant Master Build\LaunchBox\Emulators\redream.x86_64-windows-v1.5.0",
                on_exit=None,
                no_pipe=True,
                skip_agent=True,
            )

    launch_via_agent.assert_called_once()
    popen.assert_not_called()


def test_run_adapter_process_routes_supermodel_no_pipe_through_agent():
    with patch("backend.services.launcher._launch_via_agent", return_value={"ok": True, "pid": 5151}) as launch_via_agent:
        with patch("backend.services.launcher.subprocess.Popen") as popen:
            GameLauncher._run_adapter_process(
                exe=r"W:\Arcade Assistant Master Build\Emulators\Super Model\Supermodel.exe",
                args=[r"W:\Arcade Assistant Master Build\Roms\MODEL3\skichamp.zip"],
                cwd=r"W:\Arcade Assistant Master Build\Emulators\Super Model",
                on_exit=None,
                no_pipe=True,
                skip_agent=True,
            )

    launch_via_agent.assert_called_once()
    popen.assert_not_called()


def test_mame_direct_routes_through_launcher_agent():
    launcher = _launcher_without_init()
    command = ["C:/MAME/mame.exe", "-rompath", "C:/Roms/MAME", "dkong", "-skip_gameinfo"]

    with patch("backend.services.launcher.dry_run_enabled", return_value=False):
        with patch.object(GameLauncher, "_resolve_rom_path", return_value=Path("C:/Roms/MAME/dkong.zip")):
            with patch.object(GameLauncher, "_build_mame_command", return_value=command):
                with patch("backend.services.launcher._launch_via_agent", return_value={"ok": True, "pid": 6262}) as launch_via_agent:
                    with patch("backend.services.launcher.subprocess.Popen") as popen:
                        result = launcher._launch_direct(_mame_game())

    assert result["success"] is True
    assert result["pid"] == 6262
    assert "Launcher Agent" in result["message"]
    launch_via_agent.assert_called_once_with(command, cwd=str(Path("C:/MAME")))
    popen.assert_not_called()


def test_mame_direct_agent_failure_does_not_fall_back_to_popen_by_default():
    launcher = _launcher_without_init()
    command = ["C:/MAME/mame.exe", "-rompath", "C:/Roms/MAME", "dkong", "-skip_gameinfo"]

    with patch.dict("os.environ", {"AA_MAME_DIRECT_POPEN_FALLBACK": "0"}, clear=False):
        with patch("backend.services.launcher.dry_run_enabled", return_value=False):
            with patch.object(GameLauncher, "_resolve_rom_path", return_value=Path("C:/Roms/MAME/dkong.zip")):
                with patch.object(GameLauncher, "_build_mame_command", return_value=command):
                    with patch("backend.services.launcher._launch_via_agent", return_value={"ok": False, "error": "agent down"}) as launch_via_agent:
                        with patch("backend.services.launcher.subprocess.Popen") as popen:
                            result = launcher._launch_direct(_mame_game())

    assert result["success"] is False
    assert "Launcher Agent failed for MAME: agent down" in result["message"]
    assert "start-aa.bat" in result["message"]
    launch_via_agent.assert_called_once_with(command, cwd=str(Path("C:/MAME")))
    popen.assert_not_called()


def test_mame_direct_agent_timeout_suppresses_detached_fallback_when_process_is_observed():
    launcher = _launcher_without_init()
    command = ["C:/MAME/mame.exe", "-rompath", "C:/Roms/MAME", "ridgerac", "-skip_gameinfo"]

    with patch.dict("os.environ", {"AA_MAME_DIRECT_POPEN_FALLBACK": "1"}, clear=False):
        with patch("backend.services.launcher.dry_run_enabled", return_value=False):
            with patch.object(GameLauncher, "_resolve_rom_path", return_value=Path("C:/Roms/MAME/ridgerac.zip")):
                with patch.object(GameLauncher, "_build_mame_command", return_value=command):
                    with patch(
                        "backend.services.launcher._launch_via_agent",
                        return_value={"ok": False, "error": "timed out", "timeout": True},
                    ) as launch_via_agent:
                        with patch(
                            "backend.services.launcher._find_recent_process_pid_for_command",
                            return_value=7777,
                        ) as find_pid:
                            with patch("backend.services.launcher.subprocess.Popen") as popen:
                                result = launcher._launch_direct(_mame_game())

    assert result["success"] is True
    assert result["pid"] == 7777
    assert "process observed after timeout" in result["message"]
    launch_via_agent.assert_called_once_with(command, cwd=str(Path("C:/MAME")))
    find_pid.assert_called_once_with(Path("C:/MAME/mame.exe"), "ridgerac")
    popen.assert_not_called()


def test_mame_direct_agent_timeout_falls_back_when_no_process_is_observed():
    launcher = _launcher_without_init()
    command = ["C:/MAME/mame.exe", "-rompath", "C:/Roms/MAME", "ridgerac", "-skip_gameinfo"]

    with patch.dict("os.environ", {"AA_MAME_DIRECT_POPEN_FALLBACK": "1"}, clear=False):
        with patch("backend.services.launcher.dry_run_enabled", return_value=False):
            with patch.object(GameLauncher, "_resolve_rom_path", return_value=Path("C:/Roms/MAME/ridgerac.zip")):
                with patch.object(GameLauncher, "_build_mame_command", return_value=command):
                    with patch(
                        "backend.services.launcher._launch_via_agent",
                        return_value={"ok": False, "error": "timed out", "timeout": True},
                    ) as launch_via_agent:
                        with patch(
                            "backend.services.launcher._find_recent_process_pid_for_command",
                            return_value=None,
                        ) as find_pid:
                            with patch("backend.services.launcher.subprocess.Popen") as popen:
                                popen.return_value.pid = 8888
                                result = launcher._launch_direct(_mame_game())

    assert result["success"] is True
    assert result["pid"] == 8888
    assert result["message"] == "MAME direct launch detached fallback"
    launch_via_agent.assert_called_once_with(command, cwd=str(Path("C:/MAME")))
    find_pid.assert_called_once_with(Path("C:/MAME/mame.exe"), "ridgerac")
    popen.assert_called_once()


def test_mame_direct_agent_timeout_without_process_reports_failure_when_fallback_disabled():
    launcher = _launcher_without_init()
    command = ["C:/MAME/mame.exe", "-rompath", "C:/Roms/MAME", "ridgerac", "-skip_gameinfo"]

    with patch.dict("os.environ", {"AA_MAME_DIRECT_POPEN_FALLBACK": "0"}, clear=False):
        with patch("backend.services.launcher.dry_run_enabled", return_value=False):
            with patch.object(GameLauncher, "_resolve_rom_path", return_value=Path("C:/Roms/MAME/ridgerac.zip")):
                with patch.object(GameLauncher, "_build_mame_command", return_value=command):
                    with patch(
                        "backend.services.launcher._launch_via_agent",
                        return_value={"ok": False, "error": "timed out", "timeout": True},
                    ) as launch_via_agent:
                        with patch(
                            "backend.services.launcher._find_recent_process_pid_for_command",
                            return_value=None,
                        ) as find_pid:
                            with patch("backend.services.launcher.subprocess.Popen") as popen:
                                result = launcher._launch_direct(_mame_game())

    assert result["success"] is False
    assert "timed out" in result["message"]
    assert "no mame.exe process was observed" in result["message"]
    launch_via_agent.assert_called_once_with(command, cwd=str(Path("C:/MAME")))
    find_pid.assert_called_once_with(Path("C:/MAME/mame.exe"), "ridgerac")
    popen.assert_not_called()
