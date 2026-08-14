from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path

import pytest

from backend.services.blinky_service import BlinkyProcessManager
from backend.services import led_native_integration as native_module
from backend.services.led_native_integration import LEDNativeIntegrationService
from backend.services.led_mutation_lock import (
    LEDMutationLockError,
    acquire_led_mutation_lease,
    led_mutation_lock_path,
    led_mutation_scope,
)


class _IsolatedManager(BlinkyProcessManager):
    @property
    def executable_path(self) -> Path:
        return self._test_executable


def _manager(tmp_path: Path) -> _IsolatedManager:
    executable = tmp_path / "LEDBlinky" / "LEDBlinky.exe"
    executable.parent.mkdir(parents=True)
    executable.write_bytes(b"test executable")
    manager = object.__new__(_IsolatedManager)
    manager._initialized = False
    manager._test_executable = executable
    manager.__init__()
    return manager


class _SuccessfulVendorCommand:
    returncode = 0

    def __init__(self, on_communicate=None):
        self._on_communicate = on_communicate

    async def communicate(self):
        if self._on_communicate is not None:
            self._on_communicate()
        return b"", b""


def _managed_asset(
    manager: _IsolatedManager,
    *,
    preview: bool,
) -> tuple[str, str, str]:
    payload = b"reviewed managed animation"
    digest = hashlib.sha256(payload).hexdigest()
    if preview:
        filename = f"aa_try_{'a' * 32}_{digest[:16]}.lwax"
        directory = "ArcadeAssistantPreview"
    else:
        filename = f"aa_{digest[:24]}.lwax"
        directory = "ArcadeAssistant"
    storage_path = f"lwa/{directory}/{filename}"
    target = manager.working_directory.joinpath(*storage_path.split("/"))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)
    return storage_path, f"{directory}/{filename}", digest


def test_cross_worker_mutation_lease_is_exclusive_and_recoverable(tmp_path):
    first_worker = acquire_led_mutation_lease(
        tmp_path,
        purpose="worker one",
    )
    try:
        with pytest.raises(LEDMutationLockError, match="mutation is active"):
            with led_mutation_scope(tmp_path, purpose="worker two"):
                pass
    finally:
        first_worker.release()

    with led_mutation_scope(tmp_path, purpose="worker two"):
        assert led_mutation_lock_path(tmp_path).exists()
    assert not led_mutation_lock_path(tmp_path).exists()


def test_nested_command_scope_reuses_the_owned_cross_process_lease(tmp_path):
    with led_mutation_scope(tmp_path, purpose="outer") as outer_owner:
        with led_mutation_scope(tmp_path, purpose="inner") as inner_owner:
            assert inner_owner == outer_owner
    assert not led_mutation_lock_path(tmp_path).exists()


def test_spawned_task_cannot_inherit_parent_lease_reentrancy(tmp_path):
    async def run_interleaving():
        with led_mutation_scope(tmp_path, purpose="parent"):
            async def competing_task():
                with pytest.raises(
                    LEDMutationLockError,
                    match="mutation is active",
                ):
                    with led_mutation_scope(tmp_path, purpose="child"):
                        pass

            await asyncio.create_task(competing_task())

    asyncio.run(run_interleaving())
    assert not led_mutation_lock_path(tmp_path).exists()


def test_other_worker_mutex_blocks_cli_before_process_spawn(
    tmp_path,
    monkeypatch,
):
    manager = _manager(tmp_path)
    spawned = []

    async def forbidden_spawn(*args, **kwargs):
        spawned.append((args, kwargs))
        raise AssertionError("vendor process must not start")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", forbidden_spawn)
    first_worker = acquire_led_mutation_lease(
        tmp_path,
        purpose="other worker",
    )
    try:
        success, message = asyncio.run(manager._run_cli("14", "1,48"))
    finally:
        first_worker.release()

    assert success is False
    assert "mutation is active" in message
    assert spawned == []


@pytest.mark.parametrize("preview", [False, True])
def test_managed_animation_uses_cli_path_beneath_lwa_and_ignores_stale_or_unrelated_errors(
    tmp_path,
    monkeypatch,
    preview,
):
    manager = _manager(tmp_path)
    storage_path, cli_path, digest = _managed_asset(manager, preview=preview)
    log_path = manager.working_directory / "LEDBlinky.log"
    log_path.write_text(
        f"LWAX File Not Found [{cli_path}]\n",
        encoding="utf-8",
    )
    spawned = []

    async def fake_spawn(*args, **kwargs):
        spawned.append((args, kwargs))

        def append_unrelated_error():
            with log_path.open("a", encoding="utf-8") as stream:
                stream.write(
                    "Unable to load [ArcadeAssistant/unrelated.lwax].\n"
                )
                stream.write(
                    f"LWAX File Not Found [{cli_path}.backup].\n"
                )

        return _SuccessfulVendorCommand(append_unrelated_error)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_spawn)

    success, message = asyncio.run(
        manager._run_cli(
            storage_path,
            "S",
            managed_asset_sha256=digest,
        )
    )

    assert success is True
    assert message == "OK"
    assert spawned[0][0][1:] == (cli_path, "S")
    assert not spawned[0][0][1].startswith("lwa/")


@pytest.mark.parametrize(
    "storage_path",
    [
        "C:/LEDBlinky/lwa/ArcadeAssistant/aa_deadbeef.lwax",
        "//server/share/aa_deadbeef.lwax",
        "lwa/ArcadeAssistant/../ArcadeAssistant/aa_deadbeef.lwax",
        r"lwa\ArcadeAssistant/aa_deadbeef.lwax",
        "lwa/lwa/ArcadeAssistant/aa_deadbeef.lwax",
        "lwa/Other/aa_deadbeef.lwax",
        "lwa/ArcadeAssistant/not-managed.lwax",
    ],
)
def test_managed_animation_rejects_noncanonical_storage_paths_before_spawn(
    tmp_path,
    monkeypatch,
    storage_path,
):
    manager = _manager(tmp_path)
    (manager.working_directory / "LEDBlinky.log").write_text(
        "",
        encoding="utf-8",
    )
    spawned = []

    async def forbidden_spawn(*args, **kwargs):
        spawned.append((args, kwargs))
        raise AssertionError("invalid managed path must not reach LEDBlinky")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", forbidden_spawn)

    success, message = asyncio.run(
        manager._run_cli(
            storage_path,
            managed_asset_sha256="b" * 64,
        )
    )

    assert success is False
    assert "identity is invalid" in message
    assert spawned == []


@pytest.mark.parametrize("marker", ["LWAX File Not Found", "Unable to load"])
def test_managed_animation_fails_on_fresh_exact_asset_vendor_log_error(
    tmp_path,
    monkeypatch,
    marker,
):
    manager = _manager(tmp_path)
    storage_path, cli_path, digest = _managed_asset(manager, preview=True)
    log_path = manager.working_directory / "LEDBlinky.log"
    log_path.write_text("existing vendor log\n", encoding="utf-8")
    original_read = manager._vendor_log_since

    def read_while_locked(checkpoint):
        assert led_mutation_lock_path(tmp_path).exists()
        return original_read(checkpoint)

    async def fake_spawn(*_args, **_kwargs):
        def append_exact_error():
            with log_path.open("a", encoding="utf-8") as stream:
                stream.write(f"{marker} [{cli_path}].\n")

        return _SuccessfulVendorCommand(append_exact_error)

    monkeypatch.setattr(manager, "_vendor_log_since", read_while_locked)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_spawn)

    success, message = asyncio.run(
        manager._run_cli(
            storage_path,
            managed_asset_sha256=digest,
        )
    )

    assert success is False
    assert marker.casefold() in message
    assert cli_path in message
    assert not led_mutation_lock_path(tmp_path).exists()


def test_managed_animation_succeeds_when_vendor_log_remains_absent(
    tmp_path,
    monkeypatch,
):
    manager = _manager(tmp_path)
    storage_path, cli_path, digest = _managed_asset(manager, preview=True)
    spawned = []

    async def session_available(_event):
        return None

    async def fake_spawn(*args, **kwargs):
        spawned.append((args, kwargs))
        return _SuccessfulVendorCommand()

    monkeypatch.setattr(manager, "_session_unavailable", session_available)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_spawn)

    result = asyncio.run(
        manager.play_animation(
            storage_path,
            single_loop=True,
            managed_asset_sha256=digest,
        )
    )

    assert result["success"] is True
    assert result["command_dispatched"] is True
    assert spawned[0][0][1:] == (cli_path, "S")
    assert not (manager.working_directory / "LEDBlinky.log").exists()


@pytest.mark.parametrize("marker", ["LWAX File Not Found", "Unable to load"])
def test_managed_animation_detects_exact_error_when_vendor_log_appears(
    tmp_path,
    monkeypatch,
    marker,
):
    manager = _manager(tmp_path)
    storage_path, cli_path, digest = _managed_asset(manager, preview=True)
    log_path = manager.working_directory / "LEDBlinky.log"

    async def session_available(_event):
        return None

    async def fake_spawn(*_args, **_kwargs):
        def create_error_log():
            log_path.write_text(f"{marker} [{cli_path}].\n", encoding="utf-8")

        return _SuccessfulVendorCommand(create_error_log)

    monkeypatch.setattr(manager, "_session_unavailable", session_available)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_spawn)

    result = asyncio.run(
        manager.play_animation(
            storage_path,
            managed_asset_sha256=digest,
        )
    )

    assert result["success"] is False
    assert result["command_dispatched"] is True
    assert marker.casefold() in result["message"]
    assert cli_path in result["message"]


def test_managed_animation_reports_not_dispatched_on_preflight_rejection(
    tmp_path,
    monkeypatch,
):
    manager = _manager(tmp_path)
    storage_path, _cli_path, digest = _managed_asset(manager, preview=True)
    manager.working_directory.joinpath(*storage_path.split("/")).write_bytes(
        b"tampered"
    )
    spawned = []

    async def session_available(_event):
        return None

    async def forbidden_spawn(*args, **kwargs):
        spawned.append((args, kwargs))
        raise AssertionError("unverified managed asset must not reach LEDBlinky")

    monkeypatch.setattr(manager, "_session_unavailable", session_available)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", forbidden_spawn)

    result = asyncio.run(
        manager.play_animation(
            storage_path,
            managed_asset_sha256=digest,
        )
    )

    assert result["success"] is False
    assert result["command_dispatched"] is False
    assert "readback verification" in result["message"]
    assert spawned == []


@pytest.mark.parametrize("rewrite", ["truncate", "replace"])
def test_managed_animation_detects_exact_error_after_log_rewrite(
    tmp_path,
    monkeypatch,
    rewrite,
):
    manager = _manager(tmp_path)
    storage_path, cli_path, digest = _managed_asset(manager, preview=False)
    log_path = manager.working_directory / "LEDBlinky.log"
    log_path.write_text("old log content that must not set the offset\n", encoding="utf-8")

    async def fake_spawn(*_args, **_kwargs):
        def rewrite_log():
            content = f"Unable to load [{cli_path}].\n"
            if rewrite == "truncate":
                log_path.write_text(content, encoding="utf-8")
            else:
                replacement = log_path.with_suffix(".replacement")
                replacement.write_text(content, encoding="utf-8")
                replacement.replace(log_path)

        return _SuccessfulVendorCommand(rewrite_log)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_spawn)

    success, message = asyncio.run(
        manager._run_cli(
            storage_path,
            managed_asset_sha256=digest,
        )
    )

    assert success is False
    assert "unable to load" in message


def test_managed_animation_fails_closed_when_new_vendor_log_is_oversize(
    tmp_path,
    monkeypatch,
):
    from backend.services import blinky_service

    manager = _manager(tmp_path)
    storage_path, _cli_path, digest = _managed_asset(manager, preview=False)
    log_path = manager.working_directory / "LEDBlinky.log"
    log_path.write_text("", encoding="utf-8")

    async def fake_spawn(*_args, **_kwargs):
        def append_oversize_log():
            with log_path.open("ab") as stream:
                stream.write(
                    b"x" * (blinky_service.MANAGED_ANIMATION_LOG_READ_LIMIT + 1)
                )

        return _SuccessfulVendorCommand(append_oversize_log)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_spawn)

    success, message = asyncio.run(
        manager._run_cli(
            storage_path,
            managed_asset_sha256=digest,
        )
    )

    assert success is False
    assert "verification limit" in message


def test_managed_animation_fails_closed_before_spawn_when_asset_digest_is_unverifiable(
    tmp_path,
    monkeypatch,
):
    manager = _manager(tmp_path)
    storage_path, _cli_path, digest = _managed_asset(manager, preview=True)
    log_path = manager.working_directory / "LEDBlinky.log"
    manager.working_directory.joinpath(*storage_path.split("/")).write_bytes(
        b"tampered"
    )
    log_path.write_text("", encoding="utf-8")
    spawned = []

    async def forbidden_spawn(*args, **kwargs):
        spawned.append((args, kwargs))
        raise AssertionError("unverified managed asset must not reach LEDBlinky")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", forbidden_spawn)

    success, message = asyncio.run(
        manager._run_cli(
            storage_path,
            managed_asset_sha256=digest,
        )
    )

    assert success is False
    assert "readback verification" in message
    assert spawned == []


def test_controls_editor_keeps_lease_through_post_exit_validation(
    tmp_path,
    monkeypatch,
):
    controls = tmp_path / "LEDBlinky" / "LEDBlinkyControls.xml"
    controls.parent.mkdir(parents=True)
    controls.write_text("<controls />\n", encoding="utf-8")
    released = []

    class Process:
        @staticmethod
        def wait():
            return 0

    class Lease:
        @staticmethod
        def release():
            released.append(True)

    monkeypatch.setattr(
        native_module.audit_log,
        "append_strict",
        lambda *args, **kwargs: None,
    )
    service = LEDNativeIntegrationService(tmp_path)

    asyncio.run(
        service._monitor_controls_editor(
            Process(),
            None,
            mutation_lease=Lease(),
        )
    )

    assert released == [True]
