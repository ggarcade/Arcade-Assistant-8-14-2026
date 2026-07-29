from __future__ import annotations

import asyncio
import hashlib
import json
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


def _neutral_documents() -> tuple[bytes, bytes]:
    control_ids = [
        *(
            f"p{player}.button{button}"
            for player in (1, 2)
            for button in range(1, 9)
        ),
        *(f"p{player}.{control}" for player in (1, 2) for control in ("start", "coin")),
        "mouse.left",
        "mouse.right",
        "aux.1",
        "aux.2",
    ]
    controls = []
    for control_id in control_ids:
        if ".button" in control_id:
            color = "#9333EA"
        elif control_id.startswith("mouse."):
            color = "#06B6D4"
        else:
            color = "#F59E0B"
        controls.append({"control_id": control_id, "color": color})
    registry = {
        "schema_version": 1,
        "revision": 8,
        "preferences": {
            "global:global": {
                "draft": {
                    "draft_id": "cabinet-default-neutral-20260727",
                    "controls": controls,
                }
            }
        },
    }

    reserved = {
        (2, 7),
        (2, 8),
        (2, 9),
        (2, 10),
        (2, 11),
        (2, 12),
        (3, 13),
        (3, 14),
        (3, 15),
    }
    available = []
    for controller in (1, 2, 3):
        for first_port in range(1, 31, 3):
            candidate = tuple(
                (controller, port)
                for port in range(first_port, first_port + 3)
            )
            if not reserved.intersection(candidate):
                available.append(candidate)

    special = {
        "p2.button6": ((2, 7), (2, 8), (2, 9)),
        "p2.button8": ((2, 10), (2, 11), (2, 12)),
    }
    channels = {}
    for control_id in control_ids:
        endpoints = special.get(control_id) or available.pop(0)
        for component, (controller, port) in zip(
            ("red", "green", "blue"),
            endpoints,
        ):
            channels[f"{control_id}.{component}"] = {
                "device_id": f"ledwiz_{controller - 1}",
                "channel": port,
            }
    for component, port in zip(("red", "green", "blue"), (13, 14, 15)):
        channels[f"trackball.{component}"] = {
            "device_id": "ledwiz_2",
            "channel": port,
        }
    return (
        (json.dumps(registry, sort_keys=True) + "\n").encode("utf-8"),
        (json.dumps({"channels": channels}, sort_keys=True) + "\n").encode(
            "utf-8"
        ),
    )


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
    registry_payload, channel_mapping_payload = _neutral_documents()
    registry_path.write_bytes(registry_payload)
    channel_mapping_path = tmp_path / "configs/ledblinky/led_channels.json"
    channel_mapping_path.write_bytes(channel_mapping_payload)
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
        baseline_channel_mapping_sha256=hashlib.sha256(
            channel_mapping_payload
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


def test_restore_refuses_changed_channel_law_before_commands(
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
    channel_path = tmp_path / "configs/ledblinky/led_channels.json"
    channel_path.write_bytes(channel_path.read_bytes() + b" ")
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
    assert commands[:2] == [
        (("11",), {"physical_try_owner": guard["owner_token"]}),
        (
            ("15", "DEFAULT", "MAME"),
            {"physical_try_owner": guard["owner_token"]},
        ),
    ]
    assert commands[2][0][0] == "14"
    assert commands[2][1] == {"physical_try_owner": guard["owner_token"]}
    overlay = set(commands[2][0][1].split("|"))
    assert len(overlay) == 75
    assert {
        "LW,2,7,28",
        "LW,2,8,10",
        "LW,2,9,44",
        "LW,2,10,28",
        "LW,2,11,10",
        "LW,2,12,44",
        "LW,3,13,3",
        "LW,3,14,31",
        "LW,3,15,44",
    }.issubset(overlay)
    assert manager.read_physical_try_guard() is None
    assert not asset.exists()
    assert "wizard-legend neutral palette to 25 RGB controls" in result[
        "restore_message"
    ]


def test_restore_final_command_reapplies_complete_revision8_neutral_palette(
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
    result = asyncio.run(
        manager.restore_physical_try(
            try_id=guard["try_id"],
            owner_token=guard["owner_token"],
            reason="test",
        )
    )

    assert result["status"] == "restored"
    assert [args[0] for args, _kwargs in commands] == ["11", "15", "14"]
    assert commands[1][0] == ("15", "DEFAULT", "MAME")
    assert commands[-1][1] == {
        "physical_try_owner": guard["owner_token"]
    }

    raw_writes = commands[-1][0][1].split("|")
    writes = {}
    for raw_write in raw_writes:
        prefix, controller, port, intensity = raw_write.split(",")
        assert prefix == "LW"
        endpoint = (int(controller), int(port))
        assert endpoint not in writes
        writes[endpoint] = int(intensity)
    assert len(raw_writes) == len(writes) == 75

    registry_payload, channel_mapping_payload = _neutral_documents()
    registry = json.loads(registry_payload)
    channels = json.loads(channel_mapping_payload)["channels"]
    colors = {
        control["control_id"]: control["color"]
        for control in registry["preferences"]["global:global"]["draft"][
            "controls"
        ]
    }
    expected_control_ids = set(colors) | {"trackball"}
    assert registry["revision"] == 8
    assert len(expected_control_ids) == 25

    def mapped_triplet(control_id):
        return tuple(
            (
                channels[f"{control_id}.{component}"]["device_id"],
                channels[f"{control_id}.{component}"]["channel"],
            )
            for component in ("red", "green", "blue")
        )

    def command_triplet(control_id):
        return tuple(
            writes[(int(device_id.rsplit("_", 1)[1]) + 1, port)]
            for device_id, port in mapped_triplet(control_id)
        )

    mapped_endpoints = {
        (int(device_id.rsplit("_", 1)[1]) + 1, port)
        for control_id in expected_control_ids
        for device_id, port in mapped_triplet(control_id)
    }
    assert len(mapped_endpoints) == 75
    assert set(writes) == mapped_endpoints

    action_controls = {
        f"p{player}.button{button}"
        for player in (1, 2)
        for button in range(1, 9)
    }
    assert {colors[control_id] for control_id in action_controls} == {
        "#9333EA"
    }
    assert {command_triplet(control_id) for control_id in action_controls} == {
        (28, 10, 44)
    }

    start_coin_controls = {
        f"p{player}.{control}"
        for player in (1, 2)
        for control in ("start", "coin")
    }
    assert {colors[control_id] for control_id in start_coin_controls} == {
        "#F59E0B"
    }
    assert {
        command_triplet(control_id) for control_id in start_coin_controls
    } == {(46, 30, 2)}

    assert mapped_triplet("p2.button6") == (
        ("ledwiz_1", 7),
        ("ledwiz_1", 8),
        ("ledwiz_1", 9),
    )
    assert mapped_triplet("p2.button8") == (
        ("ledwiz_1", 10),
        ("ledwiz_1", 11),
        ("ledwiz_1", 12),
    )
    assert mapped_triplet("trackball") == (
        ("ledwiz_2", 13),
        ("ledwiz_2", 14),
        ("ledwiz_2", 15),
    )
    assert command_triplet("trackball") == (3, 31, 44)  # #0EA5E9


def test_neutral_overlay_omits_incomplete_trackball_triplet(tmp_path):
    manager = _manager(tmp_path)
    registry_payload, channel_mapping_payload = _neutral_documents()
    channel_document = json.loads(channel_mapping_payload)
    channel_document["channels"].pop("trackball.blue")

    overlay = manager._physical_try_neutral_overlay(
        registry_payload,
        (json.dumps(channel_document) + "\n").encode("utf-8"),
    )

    commands = set(overlay["commands"].split("|"))
    assert overlay["control_count"] == 24
    assert overlay["mapped_outputs"] == 72
    assert not {"LW,3,13,3", "LW,3,14,31", "LW,3,15,44"}.intersection(
        commands
    )


def test_neutral_overlay_failure_keeps_restore_guard_and_asset(
    tmp_path,
    monkeypatch,
):
    manager, guard, asset = _guarded_manager(tmp_path)
    monkeypatch.setattr(
        manager,
        "_process_partitions",
        lambda: ([], [{"pid": guard["canonical_pid"]}], []),
    )

    async def fake_run_cli(*args, **kwargs):
        if args[0] == "14":
            return False, "overlay refused"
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
    assert manager.read_physical_try_guard() is not None
    assert asset.exists()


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
