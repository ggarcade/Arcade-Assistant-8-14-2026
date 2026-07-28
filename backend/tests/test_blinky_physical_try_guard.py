from __future__ import annotations

import asyncio
import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.services.blinky_service import BlinkyProcessManager
from backend.services.led_mutation_lock import (
    ExclusiveLEDBlinkyLease,
    physical_try_restore_lock_path,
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


def _guarded_manager(
    tmp_path: Path,
    *,
    pid: int = 7001,
) -> tuple[_IsolatedManager, dict, Path]:
    manager = _manager(tmp_path)
    registry_path = (
        tmp_path / "configs/ledblinky/commercial_preferences.json"
    )
    registry_path.parent.mkdir(parents=True)
    registry_payload = b'{"revision":8}\n'
    registry_path.write_bytes(registry_payload)
    controls_path = tmp_path / "LEDBlinky/LEDBlinkyControls.xml"
    controls_payload = b"<controls />\n"
    controls_path.write_bytes(controls_payload)
    settings_path = tmp_path / "LEDBlinky/Settings.ini"
    settings_payload = b"[Settings]\nLightPlayerStartCoin=1\n"
    settings_path.write_bytes(settings_payload)

    try_id = "a" * 32
    owner_token = "b" * 64
    asset_payload = b"<LEDAnimation />\n"
    asset_sha256 = hashlib.sha256(asset_payload).hexdigest()
    relative_path = (
        "lwa/ArcadeAssistantPreview/"
        f"aa_try_{try_id}_{asset_sha256[:16]}.lwax"
    )
    asset_path = tmp_path / "LEDBlinky" / relative_path
    asset_path.parent.mkdir(parents=True)
    asset_path.write_bytes(asset_payload)
    started_at = datetime.now(timezone.utc)
    guard = manager.acquire_physical_try_guard(
        try_id=try_id,
        owner_token=owner_token,
        canonical_pid=pid,
        asset_relative_path=relative_path,
        asset_sha256=asset_sha256,
        baseline_revision=8,
        baseline_registry_sha256=hashlib.sha256(
            registry_payload
        ).hexdigest(),
        baseline_controls_sha256=hashlib.sha256(
            controls_payload
        ).hexdigest(),
        baseline_settings_sha256=hashlib.sha256(
            settings_payload
        ).hexdigest(),
        started_at=started_at,
        expires_at=started_at + timedelta(seconds=15),
    )
    return manager, guard, asset_path


def test_active_guard_refuses_unowned_cli_before_process_launch(tmp_path):
    manager, _guard, _asset = _guarded_manager(tmp_path)

    success, message = asyncio.run(manager._run_cli("14", "1,48"))

    assert success is False
    assert "physical Try is active" in message
    assert manager.read_physical_try_guard() is not None


def test_restore_refuses_pid_change_before_any_hardware_command(
    tmp_path,
    monkeypatch,
):
    manager, guard, _asset = _guarded_manager(tmp_path)
    commands = []

    monkeypatch.setattr(
        manager,
        "_process_partitions",
        lambda: ([], [{"pid": 9999}], []),
    )

    async def fake_run_cli(*args, **kwargs):
        commands.append((args, kwargs))
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    result = asyncio.run(
        manager.restore_physical_try(
            try_id=guard["try_id"],
            owner_token=guard["owner_token"],
            reason="test",
        )
    )

    assert result["status"] == "restore_failed"
    assert commands == []
    persisted = manager.read_physical_try_guard(include_owner=True)
    assert persisted["status"] == "restore_failed"


def test_cross_worker_restore_lease_blocks_duplicate_restore_commands(
    tmp_path,
    monkeypatch,
):
    manager, guard, _asset = _guarded_manager(tmp_path)
    commands = []

    async def fake_run_cli(*args, **kwargs):
        commands.append((args, kwargs))
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    first_worker = ExclusiveLEDBlinkyLease(
        physical_try_restore_lock_path(tmp_path),
        purpose="first restore worker",
    ).acquire()
    try:
        result = asyncio.run(
            manager.restore_physical_try(
                try_id=guard["try_id"],
                owner_token=guard["owner_token"],
                reason="duplicate_worker",
            )
        )
    finally:
        first_worker.release()

    assert result["status"] == "restoring"
    assert commands == []
    assert manager.read_physical_try_guard() is not None


def test_restore_refuses_changed_registry_or_default_source_before_commands(
    tmp_path,
    monkeypatch,
):
    manager, guard, _asset = _guarded_manager(tmp_path)
    commands = []
    monkeypatch.setattr(
        manager,
        "_process_partitions",
        lambda: ([], [{"pid": guard["canonical_pid"]}], []),
    )

    async def fake_run_cli(*args, **kwargs):
        commands.append((args, kwargs))
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    (tmp_path / "LEDBlinky/LEDBlinkyControls.xml").write_bytes(
        b"<controls changed='true' />\n"
    )
    result = asyncio.run(
        manager.restore_physical_try(
            try_id=guard["try_id"],
            owner_token=guard["owner_token"],
            reason="test",
        )
    )

    assert result["status"] == "restore_failed"
    assert commands == []


def test_restore_refuses_changed_settings_before_commands(
    tmp_path,
    monkeypatch,
):
    manager, guard, _asset = _guarded_manager(tmp_path)
    commands = []
    monkeypatch.setattr(
        manager,
        "_process_partitions",
        lambda: ([], [{"pid": guard["canonical_pid"]}], []),
    )

    async def fake_run_cli(*args, **kwargs):
        commands.append((args, kwargs))
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    (tmp_path / "LEDBlinky/Settings.ini").write_bytes(
        b"[Settings]\nLightPlayerStartCoin=0\n"
    )
    result = asyncio.run(
        manager.restore_physical_try(
            try_id=guard["try_id"],
            owner_token=guard["owner_token"],
            reason="test",
        )
    )

    assert result["status"] == "restore_failed"
    assert commands == []


def test_successful_restore_uses_command_11_then_default_and_cleans_up(
    tmp_path,
    monkeypatch,
):
    manager, guard, asset = _guarded_manager(tmp_path)
    commands = []
    monkeypatch.setattr(
        manager,
        "_process_partitions",
        lambda: ([], [{"pid": guard["canonical_pid"]}], []),
    )

    async def fake_run_cli(*args, **kwargs):
        commands.append((args, kwargs))
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    result = asyncio.run(
        manager.restore_physical_try(
            try_id=guard["try_id"],
            owner_token=guard["owner_token"],
            reason="test",
        )
    )

    assert result["status"] == "restored"
    assert commands == [
        (("11",), {"physical_try_owner": guard["owner_token"]}),
        (
            ("15", "DEFAULT", "MAME"),
            {"physical_try_owner": guard["owner_token"]},
        ),
    ]
    assert manager.read_physical_try_guard() is None
    assert not asset.exists()
    assert "intent-equivalent" in result["restore_message"]


def test_restore_cleanup_treats_already_removed_matching_asset_as_idempotent(
    tmp_path,
    monkeypatch,
):
    manager, guard, asset = _guarded_manager(tmp_path)
    asset.unlink()
    monkeypatch.setattr(
        manager,
        "_process_partitions",
        lambda: ([], [{"pid": guard["canonical_pid"]}], []),
    )

    async def fake_run_cli(*args, **kwargs):
        return True, "OK"

    monkeypatch.setattr(manager, "_run_cli", fake_run_cli)
    result = asyncio.run(
        manager.restore_physical_try(
            try_id=guard["try_id"],
            owner_token=guard["owner_token"],
            reason="cross_worker_cleanup",
        )
    )

    assert result["status"] == "restored"
    assert manager.read_physical_try_guard() is None
