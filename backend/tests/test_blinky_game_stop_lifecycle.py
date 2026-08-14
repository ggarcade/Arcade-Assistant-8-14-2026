from datetime import datetime, timedelta, timezone
from pathlib import Path
import asyncio
import json


def _fresh_manager(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    BlinkyProcessManager._instance = None
    monkeypatch.setattr(BlinkyProcessManager, "_migrate_settings_ini", lambda self: None)
    manager = BlinkyProcessManager.get_instance()
    manager._is_running = False

    async def _noop_ensure():
        return None

    # Session bootstrapping has its own tests below; the lifecycle tests here
    # pin stop/idempotency semantics in isolation (and must never touch the
    # real LEDBlinky install through the auto-ensure path).
    monkeypatch.setattr(manager, "_ensure_frontend_session", _noop_ensure)
    return manager


def test_manager_initialization_does_not_mutate_settings(monkeypatch):
    from backend.services.blinky_service import BlinkyProcessManager

    BlinkyProcessManager._instance = None

    def fail_if_called(_self):
        raise AssertionError("Settings.ini migration must not run during manager construction")

    monkeypatch.setattr(BlinkyProcessManager, "_migrate_settings_ini", fail_if_called)
    manager = BlinkyProcessManager.get_instance()

    assert manager.get_status()["config_migrated"] is False


async def test_system_start_launches_long_lived_primary_without_waiting_for_exit(monkeypatch):
    from backend.services import blinky_service

    manager = _fresh_manager(monkeypatch)
    launches = []
    state = {"launched": False}

    def fake_processes():
        if state["launched"]:
            return [{"pid": 456, "path": str(manager.executable_path)}]
        return []

    monkeypatch.setattr(blinky_service, "find_ledblinky_processes", fake_processes)

    async def fake_launch_primary():
        launches.append("primary")
        state["launched"] = True
        return True, "OK"

    monkeypatch.setattr(manager, "_launch_primary", fake_launch_primary)

    result = await manager.system_start()

    assert result["success"] is True
    assert result["recovery"] is None
    assert launches == ["primary"]
    assert manager._is_running is True


async def test_system_start_replaces_primary_that_cannot_accept_handoffs(monkeypatch):
    from backend.services import blinky_service

    manager = _fresh_manager(monkeypatch)
    calls = []
    monkeypatch.setattr(
        blinky_service,
        "find_ledblinky_processes",
        lambda: [{"pid": 123, "path": str(manager.executable_path)}],
    )

    async def fake_run_cli(*args, timeout=5.0, **_options):
        calls.append(("probe", args))
        return False, blinky_service.command_timeout_message(" ".join(args), timeout)

    async def fake_terminate():
        calls.append(("terminate", 123))
        return {"success": True, "terminated": [123], "failures": []}

    async def fake_launch_primary():
        calls.append(("launch", "1"))
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    monkeypatch.setattr(manager, "_terminate_stale_vendor_processes", fake_terminate)
    monkeypatch.setattr(manager, "_launch_primary", fake_launch_primary)

    result = await manager.system_start()

    assert result["success"] is True
    assert result["recovery"]["terminated"] == [123]
    assert calls == [("probe", ("1",)), ("terminate", 123), ("launch", "1")]


async def test_configuration_restart_replaces_only_exact_vendor_process(monkeypatch):
    from backend.services import blinky_service

    manager = _fresh_manager(monkeypatch)
    state = {"phase": "before"}

    async def no_wait(_delay):
        return None

    def fake_processes():
        if state["phase"] == "before":
            return [{"pid": 123, "path": str(manager.executable_path)}]
        if state["phase"] == "terminated":
            return []
        return [{"pid": 456, "path": str(manager.executable_path)}]

    async def fake_terminate():
        state["phase"] = "terminated"
        return {"success": True, "terminated": [123], "failures": []}

    async def fake_launch():
        state["phase"] = "launched"
        return True, "OK"

    async def fake_run_cli(*args, timeout=5.0, **_options):
        state.setdefault("handoffs", []).append(args)
        return True, "OK"

    monkeypatch.setattr(blinky_service, "find_ledblinky_processes", fake_processes)
    monkeypatch.setattr(blinky_service.asyncio, "sleep", no_wait)
    monkeypatch.setattr(manager, "_terminate_stale_vendor_processes", fake_terminate)
    monkeypatch.setattr(manager, "_launch_primary", fake_launch)
    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)

    result = await manager.restart_configuration()

    assert result["success"] is True
    assert result["old_pids"] == [123]
    assert result["new_pids"] == [456]
    assert result["configuration_reloaded"] is True
    assert result["replacement_stable_ms"] == 1000
    assert result["physical_verified"] is False
    # The restart is only finished once the new resident answers a handoff.
    assert state["handoffs"] == [("1",)]
    assert result["handoff_ready"]["success"] is True


async def test_configuration_restart_waits_for_a_cold_resident_to_answer(monkeypatch):
    """A resident that is visible but not yet ready must be waited for, not raced."""
    from backend.services import blinky_service

    manager = _fresh_manager(monkeypatch)
    state = {"phase": "before", "handoffs": 0}

    async def no_wait(_delay):
        return None

    def fake_processes():
        if state["phase"] == "before":
            return [{"pid": 123, "path": str(manager.executable_path)}]
        if state["phase"] == "terminated":
            return []
        return [{"pid": 456, "path": str(manager.executable_path)}]

    async def fake_terminate():
        state["phase"] = "terminated"
        return {"success": True, "terminated": [123], "failures": []}

    async def fake_launch():
        state["phase"] = "launched"
        return True, "OK"

    async def fake_run_cli(*args, timeout=5.0, **_options):
        state["handoffs"] += 1
        # LEDBlinky is still reading its configuration for the first two tries.
        if state["handoffs"] < 3:
            return False, blinky_service.command_timeout_message(" ".join(args), timeout)
        return True, "OK"

    monkeypatch.setattr(blinky_service, "find_ledblinky_processes", fake_processes)
    monkeypatch.setattr(blinky_service.asyncio, "sleep", no_wait)
    monkeypatch.setattr(manager, "_terminate_stale_vendor_processes", fake_terminate)
    monkeypatch.setattr(manager, "_launch_primary", fake_launch)
    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)

    result = await manager.restart_configuration()

    assert result["success"] is True
    assert state["handoffs"] == 3
    assert manager._is_running is True


async def test_configuration_restart_fails_truthfully_when_no_handoff_is_answered(monkeypatch):
    """A resident that never answers must degrade with a message naming the handoff."""
    from backend.services import blinky_service

    manager = _fresh_manager(monkeypatch)
    manager.HANDOFF_READY_TIMEOUT_SECONDS = 0.0
    state = {"phase": "before"}

    async def no_wait(_delay):
        return None

    def fake_processes():
        if state["phase"] == "before":
            return [{"pid": 123, "path": str(manager.executable_path)}]
        if state["phase"] == "terminated":
            return []
        return [{"pid": 456, "path": str(manager.executable_path)}]

    async def fake_terminate():
        state["phase"] = "terminated"
        return {"success": True, "terminated": [123], "failures": []}

    async def fake_launch():
        state["phase"] = "launched"
        return True, "OK"

    async def fake_run_cli(*args, timeout=5.0, **_options):
        return False, "Timeout"

    monkeypatch.setattr(blinky_service, "find_ledblinky_processes", fake_processes)
    monkeypatch.setattr(blinky_service.asyncio, "sleep", no_wait)
    monkeypatch.setattr(manager, "_terminate_stale_vendor_processes", fake_terminate)
    monkeypatch.setattr(manager, "_launch_primary", fake_launch)
    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)

    result = await manager.restart_configuration()

    assert result["success"] is False
    assert result["configuration_reloaded"] is False
    assert result["handoff_ready"]["success"] is False
    assert "did not acknowledge a command handoff" in result["message"]
    assert manager._is_running is False


def test_command_timeout_message_names_the_command_and_the_cause():
    """The user must never be shown the bare word "Timeout" with no cause."""
    from backend.services import blinky_service

    message = blinky_service.command_timeout_message("15 DEFAULT MAME", 5.0)

    assert message != "Timeout"
    assert "15 DEFAULT MAME" in message
    assert "not accepting commands" in message
    # The one predicate that recognises this outcome, so control flow never
    # depends on matching user-facing prose.
    assert blinky_service.command_timed_out(message) is True
    assert blinky_service.command_timed_out("Exit code 1") is False
    assert blinky_service.command_timed_out(None) is False


async def test_no_command_is_fired_without_a_resident_to_receive_it(monkeypatch):
    """With no session, every command path refuses truthfully instead of hanging."""
    from backend.services import blinky_service

    manager = _fresh_manager(monkeypatch)
    fired = []

    async def refuse_session():
        return {
            "success": False,
            "message": "Refused to use an LEDBlinky frontend process outside the configured vendor executable path.",
            "foreign_processes": [{"pid": 999, "path": "C:/Other/LEDBlinky.exe"}],
        }

    async def fake_run_cli(*args, timeout=5.0, **_options):
        fired.append(args)
        raise AssertionError("a command must not be sent when no resident is listening")

    monkeypatch.setattr(manager, "_ensure_frontend_session", refuse_session)
    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    manager._game_lighting_active = True
    manager._current_game = "mslug"

    results = {
        "all_off": await manager.all_off(),
        "play_animation": await manager.play_animation("x.lwax"),
        "stop_animation": await manager.stop_animation(),
        "game_stop": await manager.game_stop(),
        "set_port": await manager.set_port(1, 48, controller_id=1),
        "show_game_controls": await manager.show_game_controls("mslug", "MAME"),
        "solid_color": await manager.set_mapped_solid_color(
            "#FF0000",
            {"p1.button1.red": {"channel": 1, "device_id": 1}},
        ),
    }

    assert fired == []
    for name, result in results.items():
        assert result["success"] is False, name
        assert "Refused to use an LEDBlinky" in result["message"], name
        assert blinky_service.command_timed_out(result["message"]) is False, name


class _FakeProcess:
    def __init__(self, pid, name, exe=None, exe_error=None):
        self.pid = pid
        self.info = {"name": name}
        self._exe = exe
        self._exe_error = exe_error

    def exe(self):
        if self._exe_error is not None:
            raise self._exe_error
        return self._exe


def _census_over(processes, monkeypatch):
    from backend.services import blinky_service

    monkeypatch.setattr(blinky_service.os, "name", "nt")
    monkeypatch.setattr(
        blinky_service.psutil,
        "process_iter",
        lambda _attrs: list(processes),
    )
    return blinky_service.find_ledblinky_processes()


def test_census_reads_processes_in_process_without_spawning_a_shell(monkeypatch):
    from backend.services import blinky_service

    def fail_if_called(*args, **kwargs):
        raise AssertionError("the process census must not spawn a subprocess")

    monkeypatch.setattr(blinky_service.subprocess, "run", fail_if_called)

    found = _census_over(
        [
            _FakeProcess(1, "explorer.exe", "C:/Windows/explorer.exe"),
            _FakeProcess(456, "LEDBlinky.exe", "W:/LEDBlinky/LEDBlinky.exe"),
        ],
        monkeypatch,
    )

    assert found == [{"pid": 456, "path": "W:/LEDBlinky/LEDBlinky.exe"}]


def test_census_keeps_an_uninspectable_process_foreign(monkeypatch):
    from backend.services import blinky_service

    found = _census_over(
        [
            _FakeProcess(
                999,
                "LEDBlinky.exe",
                exe_error=blinky_service.psutil.AccessDenied(999),
            )
        ],
        monkeypatch,
    )

    assert found == [{"pid": 999, "path": None}]

    canonical, foreign = blinky_service.partition_ledblinky_processes(
        found,
        Path("W:/LEDBlinky/LEDBlinky.exe"),
    )
    assert canonical == []
    assert foreign == found


def test_census_failure_is_not_reported_as_an_idle_cabinet(monkeypatch):
    """An empty census must only ever mean empty, never 'we could not tell'."""
    from backend.services import blinky_service

    def exploding_iter(_attrs):
        raise OSError("process table unavailable")

    monkeypatch.setattr(blinky_service.os, "name", "nt")
    monkeypatch.setattr(blinky_service.psutil, "process_iter", exploding_iter)

    try:
        blinky_service.find_ledblinky_processes()
    except OSError:
        return
    raise AssertionError("a failed census must raise rather than report no processes")


async def test_configuration_restart_refuses_same_name_outside_vendor_path(monkeypatch):
    from backend.services import blinky_service

    manager = _fresh_manager(monkeypatch)
    monkeypatch.setattr(
        blinky_service,
        "find_ledblinky_processes",
        lambda: [{"pid": 999, "path": "C:/Other/LEDBlinky.exe"}],
    )

    async def forbidden_terminate():
        raise AssertionError("restart must not terminate an untrusted process")

    monkeypatch.setattr(manager, "_terminate_stale_vendor_processes", forbidden_terminate)

    result = await manager.restart_configuration()

    assert result["success"] is False
    assert result["refused"][0]["pid"] == 999
    assert result["physical_verified"] is False


async def test_configuration_restart_rejects_replacement_that_does_not_remain_stable(monkeypatch):
    from backend.services import blinky_service

    manager = _fresh_manager(monkeypatch)
    state = {"phase": "before", "replacement_observations": 0}

    def fake_processes():
        if state["phase"] == "before":
            return [{"pid": 123, "path": str(manager.executable_path)}]
        if state["phase"] == "terminated":
            return []
        state["replacement_observations"] += 1
        if state["replacement_observations"] <= 2:
            return [{"pid": 456, "path": str(manager.executable_path)}]
        return []

    async def fake_terminate():
        state["phase"] = "terminated"
        return {"success": True, "terminated": [123], "failures": []}

    async def fake_launch():
        state["phase"] = "launched"
        return True, "OK"

    async def no_wait(_delay):
        return None

    monkeypatch.setattr(blinky_service, "find_ledblinky_processes", fake_processes)
    monkeypatch.setattr(blinky_service.asyncio, "sleep", no_wait)
    monkeypatch.setattr(manager, "_terminate_stale_vendor_processes", fake_terminate)
    monkeypatch.setattr(manager, "_launch_primary", fake_launch)

    result = await manager.restart_configuration()

    assert result["success"] is False
    assert result["configuration_reloaded"] is False
    assert result["replacement_stable_ms"] == 0
    assert manager._is_running is False


def test_status_partitions_processes_and_reconciles_stale_managed_state(monkeypatch):
    from backend.services import blinky_service

    manager = _fresh_manager(monkeypatch)
    foreign = {"pid": 999, "path": "C:/Other/LEDBlinky.exe"}
    state = {"processes": [foreign]}
    manager._is_running = True
    monkeypatch.setattr(
        blinky_service,
        "find_ledblinky_processes",
        lambda: list(state["processes"]),
    )

    stale = manager.get_status()

    assert stale["is_running"] is False
    assert stale["process_running"] is False
    assert stale["managed_is_running"] is False
    assert stale["processes"] == []
    assert stale["canonical_processes"] == []
    assert stale["foreign_processes"] == [foreign]
    assert stale["foreign_process_running"] is True
    assert stale["all_processes"] == [foreign]
    assert stale["expected_path"] == str(manager.executable_path)
    assert stale["stale_managed_state_reconciled"] is True

    canonical = {"pid": 123, "path": str(manager.executable_path)}
    state["processes"] = [canonical, foreign]
    current = manager.get_status()

    assert current["is_running"] is True
    assert current["process_running"] is True
    assert current["processes"] == [canonical]
    assert current["canonical_processes"] == [canonical]
    assert current["foreign_processes"] == [foreign]
    assert current["all_processes"] == [canonical, foreign]
    assert current["stale_managed_state_reconciled"] is False


async def test_frontend_session_refuses_foreign_primary_and_clears_stale_flag(
    monkeypatch,
    tmp_path,
):
    from backend.services import blinky_service

    manager = _vocab_manager(monkeypatch, tmp_path)
    foreign = {"pid": 999, "path": "C:/Other/LEDBlinky.exe"}
    manager._is_running = True
    monkeypatch.setattr(
        blinky_service,
        "find_ledblinky_processes",
        lambda: [foreign],
    )

    async def forbidden_start():
        raise AssertionError("foreign primary must not be adopted or replaced")

    monkeypatch.setattr(manager, "system_start", forbidden_start)

    result = await manager._ensure_frontend_session()

    assert result["success"] is False
    assert result["foreign_processes"] == [foreign]
    assert result["stale_managed_state_reconciled"] is True
    assert manager._is_running is False


def _neutral_default_documents():
    control_ids = [
        *(
            f"p{player}.button{button}"
            for player in (1, 2)
            for button in range(1, 9)
        ),
        *(
            f"p{player}.{control}"
            for player in (1, 2)
            for control in ("start", "coin")
        ),
        "mouse.left",
        "mouse.right",
        "aux.1",
        "aux.2",
    ]
    controls = [
        {
            "control_id": control_id,
            "color": (
                "#9333EA"
                if ".button" in control_id
                else "#06B6D4"
                if control_id.startswith("mouse.")
                else "#F59E0B"
            ),
        }
        for control_id in control_ids
    ]
    registry = {
        "revision": 8,
        "preferences": {
            "global:global": {
                "draft": {
                    "controls": controls,
                }
            }
        },
    }

    channels = {}
    for output_index, control_id in enumerate(
        [*control_ids, "trackball"]
    ):
        for component_index, component in enumerate(
            ("red", "green", "blue")
        ):
            zero_based_endpoint = output_index * 3 + component_index
            controller_index, zero_based_port = divmod(
                zero_based_endpoint,
                32,
            )
            channels[f"{control_id}.{component}"] = {
                "device_id": f"ledwiz_{controller_index}",
                "channel": zero_based_port + 1,
            }
    return (
        json.dumps(registry).encode("utf-8"),
        json.dumps({"channels": channels}).encode("utf-8"),
    )


def _neutral_game_stop_manager(monkeypatch, tmp_path):
    from backend.services.blinky_service import BlinkyProcessManager

    executable = tmp_path / "LEDBlinky" / "LEDBlinky.exe"
    executable.parent.mkdir(parents=True)
    executable.write_bytes(b"test executable")
    monkeypatch.setattr(
        BlinkyProcessManager,
        "executable_path",
        property(lambda _self: executable),
    )
    manager = _fresh_manager(monkeypatch)
    registry_payload, channel_mapping_payload = _neutral_default_documents()
    source_directory = tmp_path / "configs" / "ledblinky"
    source_directory.mkdir(parents=True)
    (source_directory / "commercial_preferences.json").write_bytes(
        registry_payload
    )
    (source_directory / "led_channels.json").write_bytes(
        channel_mapping_payload
    )
    monkeypatch.setattr(
        manager,
        "_process_partitions",
        lambda: ([], [{"pid": 7001}], []),
    )
    return manager


async def test_game_stop_restores_complete_neutral_default_after_game_launch(
    monkeypatch,
    tmp_path,
):
    manager = _neutral_game_stop_manager(monkeypatch, tmp_path)
    calls = []

    async def fake_run_cli(*args, timeout=5.0, **_options):
        calls.append(args)
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)

    launch = await manager.game_launch("sf2", "MAME")
    assert launch["success"] is True
    assert manager._is_running is False
    assert manager.get_status()["game_lighting_active"] is True
    assert calls == [("sf2", "MAME")]

    stop = await manager.game_stop()

    assert stop["success"] is True
    assert stop.get("noop") is not True
    assert [call[0] for call in calls] == ["sf2", "4", "15", "14"]
    assert calls[1] == ("4",)
    assert calls[2] == ("15", "DEFAULT", "MAME")
    overlay = set(calls[3][1].split("|"))
    assert len(overlay) == 75
    assert {
        "LW,3,9,3",
        "LW,3,10,31",
        "LW,3,11,44",
    }.issubset(overlay)
    assert stop["canonical_pid_stable"] is True
    assert stop["neutral_overlay"] == {
        "control_count": 25,
        "mapped_outputs": 75,
    }
    assert manager.get_status()["current_game"] is None
    assert manager.get_status()["game_lighting_active"] is False


async def test_game_stop_failure_attempts_every_restore_step_and_retains_state(
    monkeypatch,
    tmp_path,
):
    manager = _neutral_game_stop_manager(monkeypatch, tmp_path)
    calls = []

    async def fake_run_cli(*args, timeout=5.0, **_options):
        calls.append(args)
        if args == ("15", "DEFAULT", "MAME"):
            return False, "DEFAULT refused"
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    launch = await manager.game_launch("sf2", "MAME")
    assert launch["success"] is True
    manager._pending_game = ("queued", "MAME")
    manager._pending_selection = {"rom": "queued", "emulator": "MAME"}
    state_before = manager.get_status()

    stop = await manager.game_stop()

    assert stop["success"] is False
    assert [call[0] for call in calls] == ["sf2", "4", "15", "14"]
    assert calls[1] == ("4",)
    assert calls[2] == ("15", "DEFAULT", "MAME")
    assert "Command 15 DEFAULT/MAME failed: DEFAULT refused" in stop["message"]
    state_after = manager.get_status()
    assert state_after["current_game"] == state_before["current_game"] == "sf2"
    assert state_after["current_selection"] == state_before["current_selection"]
    assert state_after["game_lighting_active"] is True
    assert manager._pending_game == ("queued", "MAME")
    assert manager._pending_selection == {
        "rom": "queued",
        "emulator": "MAME",
    }


async def test_game_stop_pid_change_retains_game_state_after_all_commands(
    monkeypatch,
    tmp_path,
):
    manager = _neutral_game_stop_manager(monkeypatch, tmp_path)
    process_checks = 0
    calls = []

    def changing_process():
        nonlocal process_checks
        process_checks += 1
        pid = 7001 if process_checks == 1 else 7002
        return [], [{"pid": pid}], []

    async def fake_run_cli(*args, timeout=5.0, **_options):
        calls.append(args)
        return True, "OK"

    monkeypatch.setattr(manager, "_process_partitions", changing_process)
    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    await manager.game_launch("sf2", "MAME")

    stop = await manager.game_stop()

    assert stop["success"] is False
    assert stop["canonical_pid_stable"] is False
    assert [call[0] for call in calls] == ["sf2", "4", "15", "14"]
    assert manager.get_status()["current_game"] == "sf2"
    assert manager.get_status()["game_lighting_active"] is True


async def test_repeated_game_stop_is_idempotent(monkeypatch, tmp_path):
    manager = _neutral_game_stop_manager(monkeypatch, tmp_path)
    calls = []

    async def fake_run_cli(*args, timeout=5.0, **_options):
        calls.append(args)
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)

    await manager.game_launch("sf2", "MAME")
    first = await manager.game_stop()
    second = await manager.game_stop()

    assert first["success"] is True
    assert second["success"] is True
    assert second["noop"] is True
    assert [call[0] for call in calls] == ["sf2", "4", "15", "14"]
    assert manager.get_status()["current_game"] is None
    assert manager.get_status()["game_lighting_active"] is False


async def test_game_stop_no_active_game_does_not_run_vendor_command(monkeypatch):
    manager = _fresh_manager(monkeypatch)
    calls = []

    async def fake_run_cli(*args, timeout=5.0, **_options):
        calls.append(args)
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)

    stop = await manager.game_stop()

    assert stop["success"] is True
    assert stop["noop"] is True
    assert calls == []


async def test_game_stop_already_at_default_is_an_idempotent_noop(monkeypatch):
    manager = _fresh_manager(monkeypatch)
    calls = []

    async def fake_run_cli(*args, timeout=5.0, **_options):
        calls.append(args)
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    manager._current_game = "DEFAULT"
    manager._current_selection = {"rom": "DEFAULT", "emulator": "MAME"}

    stop = await manager.game_stop()

    assert stop["success"] is True
    assert stop["noop"] is True
    assert stop["reason"] == "game_exit"
    assert stop["lighting_mode"] == "default"
    assert stop["restore_state"] == "noop"
    assert calls == []
    assert manager._current_game == "DEFAULT"
    assert manager._current_selection == {
        "rom": "DEFAULT",
        "emulator": "MAME",
    }
    assert manager.has_game_lighting_state() is False


async def test_lighting_mode_transitions_preview_running_default(
    monkeypatch,
    tmp_path,
):
    manager = _neutral_game_stop_manager(monkeypatch, tmp_path)
    calls = []

    async def fake_run_cli(*args, timeout=5.0, **_options):
        calls.append(args)
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    assert manager.get_status()["lighting_mode"] == "default"

    manager._record_restore_failure("stale preview restore error")
    preview = await manager.show_game_controls("sf2", "MAME")

    assert preview["success"] is True
    preview_status = manager.get_status()
    assert preview_status["lighting_mode"] == "preview"
    assert preview_status["last_restore_error"] is None

    manager._record_restore_failure("stale launch restore error")
    launch = await manager.game_launch("sf2", "MAME")

    assert launch["success"] is True
    running_status = manager.get_status()
    assert running_status["lighting_mode"] == "running"
    assert running_status["last_restore_error"] is None

    restored = await manager.game_stop(reason="game_exit")

    assert restored["success"] is True
    assert restored["lighting_mode"] == "default"
    assert restored["restore_state"] == "restored"
    assert manager.get_status()["lighting_mode"] == "default"
    assert [call[0] for call in calls] == ["15", "sf2", "4", "15", "14"]


async def test_selection_clear_restores_default_without_command_4(
    monkeypatch,
    tmp_path,
):
    manager = _neutral_game_stop_manager(monkeypatch, tmp_path)
    manager._current_game = "sf2"
    manager._current_selection = {"rom": "sf2", "emulator": "MAME"}
    calls = []

    async def fake_run_cli(*args, timeout=5.0, **_options):
        calls.append(args)
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)

    result = await manager.game_stop(reason="selection_clear")

    assert result["success"] is True
    assert result["reason"] == "selection_clear"
    assert result["lighting_mode"] == "default"
    assert result["restore_state"] == "restored"
    assert result["restore_control_count"] == 25
    assert [call[0] for call in calls] == ["15", "14"]
    assert calls[0] == ("15", "DEFAULT", "MAME")
    assert len(calls[1][1].split("|")) == 75


async def test_selection_clear_rejects_running_game_without_commands(
    monkeypatch,
    tmp_path,
):
    manager = _neutral_game_stop_manager(monkeypatch, tmp_path)
    manager._current_game = "sf2"
    manager._game_lighting_active = True
    calls = []

    async def fake_run_cli(*args, timeout=5.0, **_options):
        calls.append(args)
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)

    result = await manager.game_stop(reason="selection_clear")

    assert result["success"] is False
    assert result["reason"] == "selection_clear"
    assert result["lighting_mode"] == "running"
    assert result["restore_state"] == "rejected"
    assert calls == []
    assert manager.get_status()["game_lighting_active"] is True


async def test_restore_failure_persists_until_successful_recovery(
    monkeypatch,
    tmp_path,
):
    manager = _neutral_game_stop_manager(monkeypatch, tmp_path)
    manager._current_game = "sf2"
    manager._current_selection = {"rom": "sf2", "emulator": "MAME"}
    calls = []
    fail_default = True

    async def fake_run_cli(*args, timeout=5.0, **_options):
        calls.append(args)
        if fail_default and args == ("15", "DEFAULT", "MAME"):
            return False, "DEFAULT refused"
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)

    failed = await manager.game_stop(reason="selection_clear")

    assert failed["success"] is False
    assert failed["restore_state"] == "restore_failed"
    assert failed["lighting_mode"] == "restore_failed"
    assert "DEFAULT refused" in failed["restore_message"]
    failed_status = manager.get_status()
    assert failed_status["lighting_mode"] == "restore_failed"
    assert "DEFAULT refused" in failed_status["last_restore_error"]
    assert manager._current_game == "sf2"
    assert [call[0] for call in calls] == ["15", "14"]

    fail_default = False
    recovered = await manager.game_stop(reason="selection_clear")

    assert recovered["success"] is True
    assert recovered["restore_state"] == "restored"
    assert recovered["lighting_mode"] == "default"
    recovered_status = manager.get_status()
    assert recovered_status["lighting_mode"] == "default"
    assert recovered_status["last_restore_error"] is None
    assert [call[0] for call in calls] == ["15", "14", "15", "14"]


async def test_stop_effects_sends_all_off_even_when_animation_stop_times_out(monkeypatch):
    from backend.services import blinky_service

    manager = _fresh_manager(monkeypatch)
    calls = []

    async def fake_run_cli(*args, timeout=5.0, **_options):
        calls.append(args)
        if args == ("11",):
            return False, blinky_service.command_timeout_message(" ".join(args), timeout)
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)

    result = await manager.stop_effects()

    timed_out = blinky_service.command_timeout_message("11", 5.0)
    assert result["success"] is True
    assert result["cleared"] is True
    assert result["animation"]["success"] is False
    assert result["warning"] == (
        f"Animation stop reported {timed_out}, but all-off was sent to the LED-Wiz outputs."
    )
    assert [call[0] for call in calls] == ["14", "11", "14"]


async def test_stop_effects_waits_for_one_owner_then_clears_successfully(
    monkeypatch,
    tmp_path,
):
    import json

    from backend.services import blinky_service
    from backend.services.led_mutation_lock import (
        acquire_led_mutation_lease,
        led_mutation_lock_path,
    )

    manager = _fresh_manager(monkeypatch)
    ledblinky_dir = tmp_path / "LEDBlinky"
    ledblinky_dir.mkdir()
    executable = ledblinky_dir / "LEDBlinky.exe"
    executable.write_bytes(b"stub")
    monkeypatch.setattr(
        type(manager),
        "executable_path",
        property(lambda _self: executable),
    )

    competing_lease = acquire_led_mutation_lease(
        tmp_path,
        purpose="deterministic competing worker",
    )
    waits = []

    async def release_after_two_polls(delay):
        waits.append(delay)
        if len(waits) == 2:
            competing_lease.release()

    monkeypatch.setattr(blinky_service.asyncio, "sleep", release_after_two_polls)

    commands = []
    lock_path = led_mutation_lock_path(tmp_path)

    class FakeProcess:
        async def communicate(self):
            self.returncode = 0
            return b"", b""

    async def fake_spawn(*args, **_options):
        command = tuple(args[1:])
        owner = json.loads(lock_path.read_text(encoding="utf-8"))["owner"]
        commands.append((command, owner))
        return FakeProcess()

    monkeypatch.setattr(
        blinky_service.asyncio,
        "create_subprocess_exec",
        fake_spawn,
    )

    try:
        result = await manager.stop_effects()
    finally:
        competing_lease.release()

    assert waits == [0.05, 0.05]
    assert [command[0][0] for command in commands] == ["14", "11", "14"]
    assert len({owner for _command, owner in commands}) == 1
    assert not lock_path.exists()
    assert set(result) == {
        "success",
        "event",
        "cleared",
        "message",
        "warning",
        "pre_clear",
        "animation",
        "all_off",
    }
    assert result["success"] is True
    assert result["cleared"] is True
    assert result["message"] == "Effects stopped and LED outputs cleared."
    assert "Failed to clear LED outputs." not in result["message"]


# =============================================================================
# All-off reaches every board a paint can reach
#
# WHY: Command 14 without an "LW,board" prefix only lands on the default board.
# Painting is board-qualified, so on a multi-board cabinet Stop All Effects
# cleared board 1, left boards 2 and 3 lit, and still reported "LED outputs
# cleared" (2026-07-27).
# =============================================================================


def _record_all_off(monkeypatch, manager):
    calls = []

    async def fake_run_cli(*args, timeout=5.0, **_options):
        calls.append(tuple(args))
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    return calls


async def test_all_off_clears_every_port_on_every_named_board(monkeypatch):
    manager = _fresh_manager(monkeypatch)
    calls = _record_all_off(monkeypatch, manager)

    result = await manager.all_off([1, 2, 3])

    assert result["success"] is True
    assert result["controllers"] == [1, 2, 3]
    entries = calls[0][1].split("|")
    # Whole boards, not just the mapped ports: a light on an unmapped output
    # is still a light the operator has to be able to kill.
    assert len(entries) == 96
    assert entries[0] == "LW,1,1,0"
    assert entries[31] == "LW,1,32,0"
    assert entries[32] == "LW,2,1,0"
    assert entries[-1] == "LW,3,32,0"
    assert all(entry.endswith(",0") for entry in entries)


async def test_all_off_without_a_mapping_keeps_the_unaddressed_form(monkeypatch):
    manager = _fresh_manager(monkeypatch)
    calls = _record_all_off(monkeypatch, manager)

    result = await manager.all_off()

    assert result["controllers"] == []
    entries = calls[0][1].split("|")
    assert entries == [f"{port},0" for port in range(1, 33)]


async def test_all_off_normalizes_and_dedupes_board_ids(monkeypatch):
    manager = _fresh_manager(monkeypatch)
    calls = _record_all_off(monkeypatch, manager)

    result = await manager.all_off(["ledwiz_0", 1, "2", None])

    # ledwiz_0 and 1 are the same board; None is not a board at all.
    assert result["controllers"] == [1, 2]
    assert {entry.split(",")[1] for entry in calls[0][1].split("|")} == {"1", "2"}


async def test_stop_effects_names_the_boards_on_both_clears(monkeypatch):
    manager = _fresh_manager(monkeypatch)
    calls = _record_all_off(monkeypatch, manager)

    result = await manager.stop_effects([1, 2])

    assert result["cleared"] is True
    assert [call[0] for call in calls] == ["14", "11", "14"]
    for clear in (calls[0], calls[2]):
        assert {entry.split(",")[1] for entry in clear[1].split("|")} == {"1", "2"}


async def test_all_off_and_paint_agree_on_the_boards_for_one_channel_map(monkeypatch):
    manager = _fresh_manager(monkeypatch)
    calls = _record_all_off(monkeypatch, manager)
    channels = {
        "p1.button1.red": {"device_id": "1", "channel": 1},
        "p1.button1.green": {"device_id": "ledwiz_1", "channel": 2},
        "p1.button1.blue": {"device_id": "3", "channel": 4},
    }
    boards_from_map = sorted({
        manager.normalize_controller_id(entry["device_id"])
        for entry in channels.values()
    })

    await manager.set_mapped_solid_color("#ffffff", channels)
    await manager.all_off(boards_from_map)

    def boards_in(command):
        return {entry.split(",")[1] for entry in command.split("|")}

    # Whatever a paint can light, the all-off that follows it must clear.
    painted, cleared = boards_in(calls[0][1]), boards_in(calls[1][1])
    assert painted == cleared == {"1", "2", "3"}


async def test_mapped_solid_color_uses_board_qualified_rgb_outputs(monkeypatch):
    manager = _fresh_manager(monkeypatch)
    calls = []

    async def fake_run_cli(*args, timeout=5.0, **_options):
        calls.append((args, timeout))
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)

    result = await manager.set_mapped_solid_color(
        "#8040ff",
        {
            "p1.button1": {"device_id": "1", "channel": 99},
            "p1.button1.red": {"device_id": "ledwiz_0", "channel": 1},
            "p1.button1.green": {"device_id": "ledwiz_0", "channel": 2},
            "p1.button1.blue": {"device_id": "ledwiz_0", "channel": 3},
            "aux.1.blue": {"device_id": "ledwiz_2", "channel": 9},
        },
    )

    assert result["success"] is True
    assert result["event"] == "solid_color"
    assert result["mapped_outputs"] == 4
    assert result["controllers"] == [1, 3]
    assert calls == [
        (
            ("14", "LW,1,1,24|LW,1,2,12|LW,1,3,48|LW,3,9,48"),
            10.0,
        )
    ]


async def test_pid_tracked_game_exit_calls_blinky_game_stop(monkeypatch):
    from backend.services import game_lifecycle as lifecycle
    from backend.services.game_lifecycle import GameLifecycleService, TrackedGame

    class FakeBlinky:
        def __init__(self):
            self.stop_reasons = []
            self.active = True

        def has_game_lighting_state(self):
            return self.active

        async def game_stop(self, *, reason):
            self.stop_reasons.append(reason)
            self.active = False
            return {"success": True, "event": "game_stop"}

    class FakeTrackingService:
        def close_session(self, **_kwargs):
            return None

    fake_blinky = FakeBlinky()
    tracking_service = FakeTrackingService()

    def fail_if_arbiter_is_used():
        raise AssertionError("PID exit must not release the legacy LED arbiter")

    monkeypatch.setattr(lifecycle, "get_led_arbiter", fail_if_arbiter_is_used)
    monkeypatch.setattr(
        lifecycle.BlinkyProcessManager,
        "get_existing_instance",
        staticmethod(lambda: fake_blinky),
    )
    monkeypatch.setattr(lifecycle, "get_drive_root", lambda context=None: Path("W:/Arcade Assistant Master Build"))
    monkeypatch.setattr(lifecycle, "get_score_tracking_service", lambda _root: tracking_service)

    service = GameLifecycleService()

    async def no_vision(_tracked):
        raise AssertionError("missing score session must not trigger Vision")

    async def no_log(_tracked, _duration):
        raise AssertionError("missing score session must not log the PID exit twice")

    monkeypatch.setattr(service, "_trigger_vision_capture", no_vision)
    monkeypatch.setattr(service, "_log_game_session", no_log)

    tracked = TrackedGame(
        game_id="sf2",
        game_title="Street Fighter II",
        platform="Arcade",
        pid=12345,
        emulator="MAME",
        rom_name="sf2",
        started_at=datetime.now(timezone.utc) - timedelta(seconds=60),
    )

    await service._on_game_exit(tracked)
    await service._on_game_exit(tracked)

    assert fake_blinky.stop_reasons == ["game_exit"]


async def test_track_game_launches_blinky_when_process_running_but_manager_flag_false(monkeypatch):
    from backend.services import game_lifecycle as lifecycle
    from backend.services.game_lifecycle import GameLifecycleService

    launched = []
    tasks = []
    original_create_task = asyncio.create_task

    class FakeArbiter:
        async def claim(self, *_args, **_kwargs):
            return None

        def set_fire_callback(self, _callback):
            return None

    class FakeBlinky:
        _is_running = False
        is_available = True

        def get_status(self):
            return {"process_running": True, "is_running": True}

        async def game_launch(self, rom, emulator):
            launched.append((rom, emulator))
            return {"success": True, "event": "game_launch"}

    class FakeTrackingService:
        def record_launch(self, _event):
            return {"session_id": "session-test"}

    def capture_task(coro):
        task = original_create_task(coro)
        tasks.append(task)
        return task

    monkeypatch.setattr(lifecycle.asyncio, "create_task", capture_task)
    monkeypatch.setattr(lifecycle, "get_led_arbiter", lambda: FakeArbiter())
    monkeypatch.setattr(lifecycle.BlinkyProcessManager, "get_instance", staticmethod(lambda: FakeBlinky()))
    monkeypatch.setattr(lifecycle, "get_drive_root", lambda context=None: Path("W:/Arcade Assistant Master Build"))
    monkeypatch.setattr(lifecycle, "get_score_tracking_service", lambda _root: FakeTrackingService())

    service = GameLifecycleService()
    service._led_callback_registered = True
    service.track_game(
        game_id="sf2",
        game_title="Street Fighter II",
        platform="Arcade MAME",
        pid=12345,
        emulator="MAME",
        rom_name="sf2",
    )

    await asyncio.gather(*tasks)

    assert launched == [("sf2", "MAME")]


# =============================================================================
# Emulator vocabulary coercion + FE session self-ensure (LED-IDENTITY-1)
#
# WHY: the wizard configures LEDBlinky with a fixed emulator vocabulary (this
# cabinet: MAME and OTHER). Sending LaunchBox core names like 'Nestopia' or
# 'Stella' landed every non-MAME game in UnknownGames.dat with no lighting,
# and game-launch lighting was silently skipped because nothing ever
# established the FE session (2026-07-19).
# =============================================================================

CONTROLS_XML = """<ledControls>
  <emulator emuname="MAME" emuDesc="MAME Defaults and Control Overrides"></emulator>
  <emulator emuname="OTHER" emuDesc=""></emulator>
</ledControls>
"""


def _vocab_manager(monkeypatch, tmp_path, controls_xml=CONTROLS_XML):
    from backend.services.blinky_service import BlinkyProcessManager

    BlinkyProcessManager._instance = None
    monkeypatch.setattr(BlinkyProcessManager, "_migrate_settings_ini", lambda self: None)

    ledblinky_dir = tmp_path / "LEDBlinky"
    ledblinky_dir.mkdir(parents=True, exist_ok=True)
    exe = ledblinky_dir / "LEDBlinky.exe"
    exe.write_text("stub", encoding="utf-8")
    if controls_xml is not None:
        (ledblinky_dir / "LEDBlinkyControls.xml").write_text(controls_xml, encoding="utf-8")

    monkeypatch.setattr(
        BlinkyProcessManager, "executable_path", property(lambda self: exe)
    )

    manager = BlinkyProcessManager.get_instance()
    manager._is_running = False
    return manager


def _record_run_cli(monkeypatch, manager):
    calls = []

    async def fake_run_cli(*args, timeout=5.0, **_options):
        calls.append(tuple(args))
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    return calls


def _skip_session_ensure(monkeypatch, manager):
    async def _noop():
        return None

    monkeypatch.setattr(manager, "_ensure_frontend_session", _noop)


async def test_game_launch_coerces_unconfigured_emulator_to_other(monkeypatch, tmp_path):
    manager = _vocab_manager(monkeypatch, tmp_path)
    calls = _record_run_cli(monkeypatch, manager)
    _skip_session_ensure(monkeypatch, manager)

    result = await manager.game_launch("10-Yard Fight (USA, Europe)", "Nestopia")

    assert result["success"] is True
    assert result["emulator"] == "OTHER"
    assert calls == [("10-Yard Fight (USA, Europe)", "OTHER")]


async def test_game_launch_keeps_configured_emulator_and_casing(monkeypatch, tmp_path):
    manager = _vocab_manager(monkeypatch, tmp_path)
    calls = _record_run_cli(monkeypatch, manager)
    _skip_session_ensure(monkeypatch, manager)

    result = await manager.game_launch("sf2", "mame")

    assert result["emulator"] == "MAME"
    assert calls == [("sf2", "MAME")]


async def test_missing_vocabulary_passes_emulator_through(monkeypatch, tmp_path):
    manager = _vocab_manager(monkeypatch, tmp_path, controls_xml=None)
    calls = _record_run_cli(monkeypatch, manager)
    _skip_session_ensure(monkeypatch, manager)

    await manager.game_launch("some rom", "Nestopia")

    assert calls == [("some rom", "Nestopia")]


async def test_managed_animation_can_preserve_commercial_led_state(monkeypatch, tmp_path):
    manager = _vocab_manager(monkeypatch, tmp_path)
    calls = _record_run_cli(monkeypatch, manager)
    _skip_session_ensure(monkeypatch, manager)

    result = await manager.play_animation(
        "aa-managed-test.lwax",
        single_loop=True,
        no_clear=True,
    )

    assert result["success"] is True
    assert calls == [("aa-managed-test.lwax", "S", "N")]


async def test_managed_animation_stop_can_preserve_frontend_restore(monkeypatch, tmp_path):
    manager = _vocab_manager(monkeypatch, tmp_path)
    calls = _record_run_cli(monkeypatch, manager)
    _skip_session_ensure(monkeypatch, manager)

    result = await manager.stop_animation(no_clear=True)

    assert result["success"] is True
    assert calls == [("11", "N")]


async def test_game_selected_reports_coerced_emulator(monkeypatch, tmp_path):
    manager = _vocab_manager(monkeypatch, tmp_path)
    _record_run_cli(monkeypatch, manager)

    result = await manager.game_selected("Adventure (USA)", "Stella")

    assert result["emulator"] == "OTHER"
    assert manager._pending_game == ("Adventure (USA)", "OTHER")


async def test_show_game_controls_is_immediate_and_uses_coerced_lane(monkeypatch, tmp_path):
    manager = _vocab_manager(monkeypatch, tmp_path)
    calls = _record_run_cli(monkeypatch, manager)
    _skip_session_ensure(monkeypatch, manager)

    result = await manager.show_game_controls(
        "Adventure (USA)",
        "Stella",
        selection={"title": "Adventure", "source": "launchbox"},
    )

    assert result["success"] is True
    assert result["event"] == "show_game_controls"
    assert result["emulator"] == "OTHER"
    assert result["emulator_lane"] == "OTHER"
    assert result["selection"]["emulator_lane"] == "OTHER"
    assert result["selection"]["title"] == "Adventure"
    assert result["physical_verified"] is False
    assert calls == [("15", "Adventure (USA)", "OTHER")]


async def test_game_launch_establishes_frontend_session_first(monkeypatch, tmp_path):
    from backend.services import blinky_service

    manager = _vocab_manager(monkeypatch, tmp_path)
    order = []

    async def fake_run_cli(*args, timeout=5.0, **_options):
        order.append(("cli", tuple(args)))
        return True, "OK"

    async def fake_system_start():
        order.append(("system_start",))
        manager._is_running = True
        return {"success": True, "event": "system_start", "message": "OK"}

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    monkeypatch.setattr(manager, "system_start", fake_system_start)
    monkeypatch.setattr(blinky_service, "find_ledblinky_processes", lambda: [])

    await manager.game_launch("sf2", "MAME")

    assert order[0] == ("system_start",)
    assert order[1] == ("cli", ("sf2", "MAME"))


async def test_game_launch_reconciles_stale_managed_running_state(monkeypatch, tmp_path):
    from backend.services import blinky_service

    manager = _vocab_manager(monkeypatch, tmp_path)
    manager._is_running = True
    calls = _record_run_cli(monkeypatch, manager)
    starts = []
    state = {"running": False}

    async def fake_system_start():
        starts.append("start")
        state["running"] = True
        manager._is_running = True
        return {"success": True, "event": "system_start", "message": "OK"}

    monkeypatch.setattr(manager, "system_start", fake_system_start)
    monkeypatch.setattr(
        blinky_service,
        "find_ledblinky_processes",
        lambda: (
            [{"pid": 123, "path": str(manager.executable_path)}]
            if state["running"]
            else []
        ),
    )

    await manager.game_launch("sf2", "MAME")

    assert starts == ["start"]
    assert calls == [("sf2", "MAME")]
