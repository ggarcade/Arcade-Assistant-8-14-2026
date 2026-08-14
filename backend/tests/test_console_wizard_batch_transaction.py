import hashlib
import json
import os
import subprocess
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path

import pytest

from backend.services import console_wizard_manager as manager_module
from backend.services import console_wizard_setup_transaction as setup_transaction_module
from backend.services import gamepad_preferences
from backend.services.console_wizard_manager import ConsoleWizardManager
from backend.services.console_wizard_setup_transaction import (
    APPLY_CONFIRMATION,
    RECEIPT_SCHEMA,
    ConsoleWizardSetupTransactionService,
    SetupTransactionError,
)
from backend.services.emulator_discovery import EmulatorInfo
from backend.services.tendency_service import TendencyService


def _manager(tmp_path: Path) -> ConsoleWizardManager:
    return ConsoleWizardManager(
        tmp_path,
        {"sanctioned_paths": ["Emulators", "config/mappings"]},
    )


def _prepare(manager: ConsoleWizardManager, monkeypatch, results: dict) -> None:
    monkeypatch.setattr(
        manager,
        "preview_auto_configure_all",
        lambda **_kwargs: {
            "status": "preview_ready",
            "plan_fingerprint": "approved-plan",
            "device": {"device_id": "gamepad-1"},
            "results": results,
        },
    )
    monkeypatch.setattr(
        manager,
        "_auto_configure_control_source",
        lambda **_kwargs: ({}, {"mapping_source": "test", "mapping_source_path": "fixture"}),
    )
    monkeypatch.setattr(manager, "_build_mapping_for_emulator", lambda *_args: {})


def test_auto_configure_all_subset_writer_is_retired_and_never_writes(tmp_path: Path, monkeypatch) -> None:
    """The legacy 'only ready lanes' batch door hard-fails before any I/O."""

    from fastapi import HTTPException

    target = tmp_path / "Emulators/Redream/redream.cfg"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"original")
    manager = _manager(tmp_path)
    results = {
        "redream": {"emulator": "redream", "status": "ready", "target_file": "Emulators/Redream/redream.cfg"},
    }
    _prepare(manager, monkeypatch, results)

    def apply(entry, _mapping):  # pragma: no cover - must never run
        raise AssertionError("The retired subset writer dispatched an apply.")

    monkeypatch.setattr(manager, "_apply_auto_configure_ready_entry", apply)
    with pytest.raises(HTTPException) as refusal:
        manager.apply_auto_configure_all(plan_fingerprint="approved-plan")

    assert refusal.value.status_code == 409
    assert refusal.value.detail["code"] == "legacy_batch_disabled"
    assert target.read_bytes() == b"original"


def _execution_card_fixture(tmp_path: Path, monkeypatch):
    manager = ConsoleWizardManager(
        tmp_path,
        {
            "sanctioned_paths": [
                "Emulators",
                "config/mappings",
                "configs/console_wizard",
                "state/console_wizard",
                "backups",
                "logs",
            ]
        },
    )
    info = EmulatorInfo(
        name="RetroArch",
        type="retroarch",
        path=tmp_path / "Emulators/RetroArch",
        executable=None,
        config_path=tmp_path / "Emulators/RetroArch/retroarch.cfg",
        config_format="cfg",
        enabled=True,
        priority=20,
    )
    live = Path(info.config_path)
    mirror = tmp_path / manager.CURRENT_ROOT / "retroarch" / "mapping.json"
    live.parent.mkdir(parents=True)
    mirror.parent.mkdir(parents=True)
    live.write_bytes(b"live-original")
    mirror.write_bytes(b'{"mirror": "original"}')
    monkeypatch.setattr(manager, "_filter_emulators", lambda _filter: [info])
    monkeypatch.setattr(manager, "_build_mapping_for_emulator", lambda *_args: {"input_player1_a": "0"})
    monkeypatch.setattr(manager, "_validate_auto_configure_write", lambda *_args, **_kwargs: {"status": "pass"})
    monkeypatch.setattr(manager, "_sidecar_config_matches", lambda *_args, **_kwargs: True)
    controls = {key: {} for key in manager.REQUIRED_LOGICAL_KEYS}
    return manager, info, live, mirror, controls


def test_execution_card_rolls_back_and_does_not_publish_mirror_when_native_write_fails(
    tmp_path: Path,
    monkeypatch,
) -> None:
    manager, _info, live, mirror, controls = _execution_card_fixture(tmp_path, monkeypatch)

    def native_write(_emulator, _mapping, _info, *, dry_run, **_kwargs):
        if dry_run:
            return manager._real_config_result(
                "write_available",
                file="Emulators/RetroArch/retroarch.cfg",
            )
        live.write_bytes(b"partial-native-write")
        return manager._real_config_result("failed", reason="injected native failure")

    monkeypatch.setattr(manager, "_apply_to_emulator_config", native_write)

    with pytest.raises(RuntimeError, match="original files restored=True"):
        manager.generate_configs(controls_override=controls, dry_run=False)

    assert live.read_bytes() == b"live-original"
    assert mirror.read_bytes() == b'{"mirror": "original"}'


def test_execution_card_rolls_back_native_and_mirror_when_strict_audit_fails(
    tmp_path: Path,
    monkeypatch,
) -> None:
    manager, _info, live, mirror, controls = _execution_card_fixture(tmp_path, monkeypatch)

    def native_write(_emulator, _mapping, _info, *, dry_run, **_kwargs):
        if dry_run:
            return manager._real_config_result(
                "write_available",
                file="Emulators/RetroArch/retroarch.cfg",
            )
        live.write_bytes(b"valid-native-write")
        return manager._real_config_result(
            "written",
            file="Emulators/RetroArch/retroarch.cfg",
        )

    monkeypatch.setattr(manager, "_apply_to_emulator_config", native_write)
    monkeypatch.setattr(
        manager_module.audit_log,
        "append_strict",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("audit unavailable")),
    )

    with pytest.raises(RuntimeError, match="original files restored=True"):
        manager.generate_configs(controls_override=controls, dry_run=False)

    assert live.read_bytes() == b"live-original"
    assert mirror.read_bytes() == b'{"mirror": "original"}'


def test_execution_card_success_does_not_redefine_operator_defaults(
    tmp_path: Path,
    monkeypatch,
) -> None:
    manager, _info, live, _mirror, controls = _execution_card_fixture(tmp_path, monkeypatch)

    def native_write(_emulator, _mapping, _info, *, dry_run, **_kwargs):
        if dry_run:
            return manager._real_config_result(
                "write_available",
                file="Emulators/RetroArch/retroarch.cfg",
            )
        live.write_bytes(b"valid-native-write")
        return manager._real_config_result(
            "written",
            file="Emulators/RetroArch/retroarch.cfg",
        )

    monkeypatch.setattr(manager, "_apply_to_emulator_config", native_write)

    result = manager.generate_configs(controls_override=controls, dry_run=False)

    assert result[0]["status"] == "written"
    assert not (tmp_path / manager.DEFAULTS_ROOT / "retroarch" / "mapping.json").exists()


def _snapshot_restore_manager(tmp_path: Path, monkeypatch):
    manager = ConsoleWizardManager(
        tmp_path,
        {
            "sanctioned_paths": [
                "config/mappings",
                "configs/console_wizard",
                "state/console_wizard",
                "backups",
                "logs",
            ]
        },
    )
    infos = [
        EmulatorInfo(
            name=name.title(),
            type=name,
            path=tmp_path,
            executable=None,
            config_path=None,
            config_format="json",
            enabled=True,
            priority=index,
        )
        for index, name in enumerate(("retroarch", "dolphin"), start=1)
    ]
    monkeypatch.setattr(manager, "_filter_emulators", lambda _filter: infos)
    return manager, infos


def test_set_defaults_rolls_back_every_default_when_strict_audit_fails(
    tmp_path: Path,
    monkeypatch,
) -> None:
    manager, infos = _snapshot_restore_manager(tmp_path, monkeypatch)
    originals = {}
    for info in infos:
        current = tmp_path / manager.CURRENT_ROOT / info.type / "mapping.json"
        default = tmp_path / manager.DEFAULTS_ROOT / info.type / "mapping.json"
        current.parent.mkdir(parents=True, exist_ok=True)
        default.parent.mkdir(parents=True, exist_ok=True)
        current.write_bytes(f"{info.type}-new".encode())
        originals[default] = f"{info.type}-golden".encode()
        default.write_bytes(originals[default])
    monkeypatch.setattr(
        manager_module.audit_log,
        "append_strict",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("audit unavailable")),
    )

    with pytest.raises(RuntimeError, match="original files restored=True"):
        manager.snapshot_defaults()

    assert all(path.read_bytes() == payload for path, payload in originals.items())


def test_restore_all_rolls_back_every_current_file_when_strict_audit_fails(
    tmp_path: Path,
    monkeypatch,
) -> None:
    manager, infos = _snapshot_restore_manager(tmp_path, monkeypatch)
    originals = {}
    for info in infos:
        current = tmp_path / manager.CURRENT_ROOT / info.type / "mapping.json"
        default = tmp_path / manager.DEFAULTS_ROOT / info.type / "mapping.json"
        current.parent.mkdir(parents=True, exist_ok=True)
        default.parent.mkdir(parents=True, exist_ok=True)
        originals[current] = f"{info.type}-modified".encode()
        current.write_bytes(originals[current])
        default.write_bytes(f"{info.type}-golden".encode())
    monkeypatch.setattr(
        manager_module.audit_log,
        "append_strict",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("audit unavailable")),
    )

    with pytest.raises(RuntimeError, match="original files restored=True"):
        manager.restore_all(dry_run=False)

    assert all(path.read_bytes() == payload for path, payload in originals.items())


class _SetupTransactionAdapter:
    """Small filesystem adapter proving the coordinator uses manager-owned hooks."""

    def __init__(self, drive_root: Path) -> None:
        self.drive_root = drive_root
        self.calls: list[tuple[str, str | None]] = []
        self.outcomes: dict[str, str] = {}
        self.restore_allowed = True
        self.restore_process_states: dict[str, bool | None | list[bool | None]] = {}
        self.restore_write_calls = 0
        self.revalidation = "ready"

    def setup_transaction_revalidate_preview(self, record):
        self.calls.append(("revalidate", None))
        if self.revalidation != "ready":
            return {
                "status": "blocked",
                "resolved_roster": [],
                "blockers": [{"code": "live_rebind_required"}],
            }
        return {
            "status": "ready",
            "resolved_roster": record["resolved_roster"],
            "blockers": [],
        }

    def setup_transaction_snapshot_lane(self, lane):
        domain = lane["domain_id"]
        self.calls.append(("snapshot", domain))
        entry = lane["adapter_entry"]
        relatives = entry.get("managed_files") or [entry["target_file"]]
        return {
            self.drive_root / relative: (
                (self.drive_root / relative).read_bytes()
                if (self.drive_root / relative).exists()
                else None
            )
            for relative in relatives
        }

    def setup_transaction_apply_lane(self, lane):
        domain = lane["domain_id"]
        self.calls.append(("apply", domain))
        outcome = self.outcomes.get(domain, "applied")
        entry = lane["adapter_entry"]
        relatives = entry.get("managed_files") or [entry["target_file"]]
        if outcome in {"applied", "failed", "unchanged_mutated"}:
            for index, relative in enumerate(relatives):
                target = self.drive_root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(f"{domain}-applied-{index}".encode())
        return {
            "status": "unchanged" if outcome == "unchanged_mutated" else outcome,
            "domain_id": domain,
        }

    def _restore_process_preflight(self, payload):
        assert set(payload) == {"domain_id", "files"}
        domain = payload["domain_id"]
        state = self.restore_process_states.get(domain, False)
        if isinstance(state, list):
            state = state.pop(0) if len(state) > 1 else state[0]
        if state is False:
            return {"status": "ready", "emulator": domain}
        return {
            "status": "blocked",
            "emulator": domain,
            "failure_code": (
                f"{domain}_process_running"
                if state is True
                else f"{domain}_process_state_unverified"
            ),
            "reason": "injected unsafe restore process state",
        }

    def setup_transaction_preflight_restore_lane(self, payload):
        return self._restore_process_preflight(payload)

    def setup_transaction_restore_lane(self, payload):
        domain = payload["domain_id"]
        self.calls.append(("restore", domain))
        process = self._restore_process_preflight(payload)
        if process["status"] != "ready":
            return {
                "verified": False,
                "failure_code": process["failure_code"],
                "errors": [process["reason"]],
            }
        if not self.restore_allowed:
            return {"verified": False, "errors": ["injected restore failure"]}
        self.restore_write_calls += 1
        for path, content in payload["files"].items():
            if content is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
        return {"verified": True, "errors": []}

    def setup_transaction_restore_lane_snapshot(self, snapshot):
        """Compatibility hook for tests that call the old adapter surface directly."""

        self.calls.append(("restore", None))
        if not self.restore_allowed:
            return {"verified": False, "errors": ["injected restore failure"]}
        self.restore_write_calls += 1
        for path, content in snapshot.items():
            if content is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
        return {"verified": True, "errors": []}


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _transaction_preference_document(
    *,
    device_id: str = "pad-one",
    physical_device_id: str = f"controller-physical-v1:{1:032x}",
) -> dict:
    return gamepad_preferences.build_gamepad_preferences_v3(
        cabinet_id="cabinet-test",
        saved_at="2026-08-04T12:00:00+00:00",
        players=[
            {
                "player": 1,
                "profile_id": "8bitdo_ultimate",
                "mappings": {"button1": "button_0"},
                "deadzone": 0.15,
                "calibration": {"left_stick": "verified"},
                "live_device": {
                    "device_id": device_id,
                    "interface": "xinput",
                    "joystick_index": 1,
                    "xinput": True,
                    "name": "Test Gamepad",
                    "physical_device_id": physical_device_id,
                },
            }
        ],
    )


def _resolved_roster(*, connected: bool | None = True) -> list[dict]:
    live_device = {
        "device_id": "pad-one",
        "product": "Test Gamepad",
        "name": "Test Gamepad",
        "interface": "xinput",
        "joystick_index": 1,
        "xinput": True,
        "source": "live_device_scan",
        "controller_domain": "controller_wizard",
        "identity_contract": "controller_identity.v1",
        "physical_device_id": f"controller-physical-v1:{1:032x}",
    }
    if connected is not None:
        live_device["connected"] = connected
    return [
        {
            "player": 1,
            "live_device": live_device,
            "binding_evidence": {
                "source": "live_device_scan",
                "ownership_proof": "controller_wizard_domain",
                "controller_domain": "controller_wizard",
            },
        }
    ]


def _lane(domain: str, *relative_paths: str) -> dict:
    return {
        "domain_id": domain,
        "status": "ready",
        "players": [1],
        "requested_players": [1],
        "certified_players": [1, 2],
        "planned_players": [1],
        "rollback_ready": True,
        "adapter_entry": {
            "emulator": domain,
            "status": "ready",
            "target_file": relative_paths[0],
            "managed_files": list(relative_paths),
        },
        "mapping": {"button1": "button_0"},
    }


def _stage(
    service: ConsoleWizardSetupTransactionService,
    lanes: list[dict],
    *,
    connected: bool | None = True,
    source_revision: str = "one",
) -> dict:
    return service.stage_preview(
        cabinet_id="cabinet-test",
        user_profile_id="owner",
        players=[
            {
                "player": 1,
                "profile_id": "8bitdo_ultimate",
                "device_id": "pad-one",
            }
        ],
        resolved_roster=_resolved_roster(connected=connected),
        preference_document=_transaction_preference_document(),
        lanes=lanes,
        source_digests={"revision": source_revision},
        confirmation_text="Apply one reviewed controller setup.",
    )


def _apply(
    service: ConsoleWizardSetupTransactionService,
    preview: dict,
    *,
    key: str | None = None,
) -> dict:
    return service.apply(
        preview_id=preview["preview_id"],
        preview_digest=preview["preview_digest"],
        idempotency_key=key or str(uuid.uuid4()),
        confirmation=APPLY_CONFIRMATION,
    )


def _seed_preferences(drive_root: Path) -> tuple[bytes, bytes]:
    global_path = gamepad_preferences.global_preferences_path(drive_root)
    global_path.parent.mkdir(parents=True, exist_ok=True)
    global_path.write_bytes(b'{"version":2,"legacy":"keep"}\n')

    service = TendencyService(
        profiles_root=gamepad_preferences.tendency_profiles_root(drive_root)
    )
    tendency = service.load("owner")
    tendency["unrelated_customer_memory"] = {"favorite_game": "Galaga"}
    tendency.setdefault("panels", {}).setdefault("scorekeeper", {})["theme"] = "neon"
    service.save("owner", tendency)
    tendency_path = gamepad_preferences.tendency_path(drive_root, "owner")
    return global_path.read_bytes(), tendency_path.read_bytes()


def test_setup_transaction_public_preview_is_exact_and_requires_live_revalidation(
    tmp_path: Path,
) -> None:
    adapter = _SetupTransactionAdapter(tmp_path)
    service = ConsoleWizardSetupTransactionService(tmp_path, adapter)
    preview = _stage(
        service,
        [_lane("retroarch", "Emulators/RetroArch/retroarch.cfg")],
    )

    assert set(preview) == {
        "status",
        "preview_id",
        "preview_digest",
        "inventory_version",
        "players",
        "lanes",
        "confirmation_text",
    }
    assert preview["status"] == "preview_ready"
    assert set(preview["lanes"][0]) == {
        "domain_id",
        "requested_players",
        "certified_players",
        "planned_players",
        "status",
        "target_files",
        "rollback_ready",
    }
    assert preview["lanes"][0]["target_files"] == [
        "Emulators/RetroArch/retroarch.cfg"
    ]
    assert "adapter_entry" not in json.dumps(preview)

    adapter.revalidation = "blocked"
    with pytest.raises(SetupTransactionError) as failure:
        _apply(service, preview)
    assert failure.value.code == "stale_preview"
    assert not any(name == "apply" for name, _domain in adapter.calls)

    with pytest.raises(SetupTransactionError) as failure:
        _stage(
            ConsoleWizardSetupTransactionService(
                tmp_path / "missing-connected-evidence",
                _SetupTransactionAdapter(tmp_path),
            ),
            [_lane("retroarch", "Emulators/RetroArch/retroarch.cfg")],
            connected=None,
        )
    assert failure.value.code == "live_rebind_required"


def test_setup_transaction_rejects_aliased_state_child_without_external_write(
    tmp_path: Path,
) -> None:
    adapter = _SetupTransactionAdapter(tmp_path)
    service = ConsoleWizardSetupTransactionService(tmp_path, adapter)
    service.root.mkdir(parents=True)
    outside = tmp_path / "outside-transaction-state"
    outside.mkdir()
    try:
        service.previews.symlink_to(outside, target_is_directory=True)
    except OSError as exc:
        if os.name != "nt":
            pytest.skip(f"directory links are unavailable on this platform: {exc}")
        junction = subprocess.run(
            [
                "cmd.exe",
                "/d",
                "/c",
                "mklink",
                "/J",
                str(service.previews),
                str(outside),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if junction.returncode != 0:
            pytest.skip(
                "directory links and junctions are unavailable on this platform: "
                f"{junction.stderr.strip() or junction.stdout.strip()}"
            )

    try:
        with pytest.raises(SetupTransactionError) as failure:
            _stage(
                service,
                [_lane("retroarch", "Emulators/RetroArch/retroarch.cfg")],
            )

        assert failure.value.code == "invalid_state_path"
        assert list(outside.iterdir()) == []
    finally:
        if os.path.lexists(service.previews):
            if service.previews.is_symlink():
                service.previews.unlink()
            else:
                os.rmdir(service.previews)

    mismatched_service = ConsoleWizardSetupTransactionService(
        tmp_path / "mismatched-device-proof",
        _SetupTransactionAdapter(tmp_path),
    )
    with pytest.raises(SetupTransactionError) as failure:
        mismatched_service.stage_preview(
            cabinet_id="cabinet-test",
            user_profile_id="owner",
            players=[
                {
                    "player": 1,
                    "profile_id": "8bitdo_ultimate",
                    "device_id": "pad-one",
                }
            ],
            resolved_roster=_resolved_roster(),
            preference_document=_transaction_preference_document(
                physical_device_id=f"controller-physical-v1:{9:032x}",
            ),
            lanes=[_lane("retroarch", "Emulators/RetroArch/retroarch.cfg")],
        )
    assert failure.value.code == "live_rebind_required"


def test_setup_transaction_receipt_is_durable_exact_redacted_and_journals_preferences(
    tmp_path: Path,
) -> None:
    original_global, original_tendency = _seed_preferences(tmp_path)
    existing = tmp_path / "Emulators/RetroArch/retroarch.cfg"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"retroarch-before")
    absent = tmp_path / "Emulators/RetroArch/retroarch-core-options.cfg"
    adapter = _SetupTransactionAdapter(tmp_path)
    service = ConsoleWizardSetupTransactionService(tmp_path, adapter)
    preview = _stage(
        service,
        [
            _lane(
                "retroarch",
                "Emulators/RetroArch/retroarch.cfg",
                "Emulators/RetroArch/retroarch-core-options.cfg",
            )
        ],
    )

    receipt = _apply(service, preview)

    assert set(receipt) == {
        "schema",
        "receipt_id",
        "preview_digest",
        "inventory_version",
        "cabinet_id",
        "user_profile_id",
        "created_at",
        "status",
        "preferences",
        "lanes",
        "undo",
        "recovery_required",
    }
    assert receipt["schema"] == RECEIPT_SCHEMA
    assert receipt["status"] == "completed"
    assert receipt["preferences"]["status"] == "applied"
    assert set(receipt["preferences"]) == {
        "status",
        "before_hash",
        "after_hash",
        "rollback_ready",
    }
    assert receipt["lanes"][0]["status"] == "applied"
    targets = {
        target["relative_path"]: target
        for target in receipt["lanes"][0]["target_files"]
    }
    assert targets == {
        "Emulators/RetroArch/retroarch.cfg": {
            "relative_path": "Emulators/RetroArch/retroarch.cfg",
            "before_exists": True,
            "before_hash": _sha256(b"retroarch-before"),
            "after_exists": True,
            "after_hash": _sha256(b"retroarch-applied-0"),
        },
        "Emulators/RetroArch/retroarch-core-options.cfg": {
            "relative_path": "Emulators/RetroArch/retroarch-core-options.cfg",
            "before_exists": False,
            "before_hash": None,
            "after_exists": True,
            "after_hash": _sha256(b"retroarch-applied-1"),
        },
    }
    persisted = json.loads(
        (service.receipts / f"{receipt['receipt_id']}.json").read_text(encoding="utf-8")
    )
    assert persisted == receipt
    serialized = json.dumps(receipt, sort_keys=True)
    assert "content_b64" not in serialized
    assert str(tmp_path) not in serialized
    assert original_global not in serialized.encode()
    assert original_tendency not in serialized.encode()

    expected_v3 = _transaction_preference_document()
    assert json.loads(
        gamepad_preferences.global_preferences_path(tmp_path).read_text(encoding="utf-8")
    ) == expected_v3
    tendency = json.loads(
        gamepad_preferences.tendency_path(tmp_path, "owner").read_text(encoding="utf-8")
    )
    assert tendency["unrelated_customer_memory"] == {"favorite_game": "Galaga"}
    assert tendency["panels"]["scorekeeper"]["theme"] == "neon"
    assert tendency["panels"][gamepad_preferences.CONSOLE_WIZARD_PANEL][
        "gamepad_preferences"
    ] == expected_v3
    assert ("revalidate", None) in adapter.calls
    assert ("snapshot", "retroarch") in adapter.calls
    assert ("apply", "retroarch") in adapter.calls


def test_setup_transaction_idempotency_replays_exact_receipt_and_rejects_conflict(
    tmp_path: Path,
) -> None:
    _seed_preferences(tmp_path)
    adapter = _SetupTransactionAdapter(tmp_path)
    service = ConsoleWizardSetupTransactionService(tmp_path, adapter)
    lane = _lane("retroarch", "Emulators/RetroArch/retroarch.cfg")
    preview = _stage(service, [lane], source_revision="first")
    key = str(uuid.uuid4())
    receipt = _apply(service, preview, key=key)
    apply_count = adapter.calls.count(("apply", "retroarch"))

    assert _apply(service, preview, key=key) == receipt
    assert adapter.calls.count(("apply", "retroarch")) == apply_count

    different = _stage(service, [lane], source_revision="second")
    with pytest.raises(SetupTransactionError) as failure:
        _apply(service, different, key=key)
    assert failure.value.code == "idempotency_conflict"
    assert adapter.calls.count(("apply", "retroarch")) == apply_count


def test_setup_transaction_committing_journal_blocks_replay_until_recover_finalizes(
    tmp_path: Path,
) -> None:
    _seed_preferences(tmp_path)
    adapter = _SetupTransactionAdapter(tmp_path)
    service = ConsoleWizardSetupTransactionService(tmp_path, adapter)
    preview = _stage(
        service,
        [_lane("retroarch", "Emulators/RetroArch/retroarch.cfg")],
    )
    key = str(uuid.uuid4())
    receipt = _apply(service, preview, key=key)
    apply_count = adapter.calls.count(("apply", "retroarch"))
    archive = json.loads(
        (service.snapshots / f"{receipt['receipt_id']}.json").read_text(
            encoding="utf-8"
        )
    )
    journal = {
        "schema": "console_wizard_setup_journal.v1",
        "operation": "apply",
        "stage": "committing",
        "receipt_id": receipt["receipt_id"],
        "preview_id": preview["preview_id"],
        "preview_digest": preview["preview_digest"],
        "idempotency_hash": archive["idempotency_hash"],
        "preview": archive["preview"],
        "preference_snapshot": archive["preference_snapshot"],
        "lane_snapshots": archive["lane_snapshots"],
        "lane_results": receipt["lanes"],
        "preference_result": receipt["preferences"],
        "created_at": receipt["created_at"],
    }
    service.journal_path.write_text(json.dumps(journal), encoding="utf-8")

    with pytest.raises(SetupTransactionError) as failure:
        _apply(service, preview, key=key)

    assert failure.value.code == "recovery_required"
    assert adapter.calls.count(("apply", "retroarch")) == apply_count
    assert service.recover() == receipt
    assert not service.journal_path.exists()
    assert _apply(service, preview, key=key) == receipt
    assert adapter.calls.count(("apply", "retroarch")) == apply_count


def test_setup_transaction_shared_root_consumes_preview_exactly_once_across_threads(
    tmp_path: Path,
) -> None:
    _seed_preferences(tmp_path)
    adapter = _SetupTransactionAdapter(tmp_path)
    first_service = ConsoleWizardSetupTransactionService(tmp_path, adapter)
    second_service = ConsoleWizardSetupTransactionService(tmp_path, adapter)
    preview = _stage(
        first_service,
        [_lane("retroarch", "Emulators/RetroArch/retroarch.cfg")],
    )
    barrier = threading.Barrier(3)
    results: list[dict] = []
    failures: list[Exception] = []

    def run(service: ConsoleWizardSetupTransactionService, key: str) -> None:
        barrier.wait()
        try:
            results.append(_apply(service, preview, key=key))
        except Exception as exc:  # pragma: no cover - asserted below
            failures.append(exc)

    workers = [
        threading.Thread(
            target=run,
            args=(first_service, str(uuid.uuid4())),
            daemon=True,
        ),
        threading.Thread(
            target=run,
            args=(second_service, str(uuid.uuid4())),
            daemon=True,
        ),
    ]
    for worker in workers:
        worker.start()
    barrier.wait()
    for worker in workers:
        worker.join(timeout=10)

    assert all(not worker.is_alive() for worker in workers)
    assert failures == []
    assert len(results) == 2
    assert results[0] == results[1]
    assert adapter.calls.count(("apply", "retroarch")) == 1
    assert len(list(first_service.receipts.glob("*.json"))) == 1
    assert len(list(first_service.idempotency.glob("*.json"))) == 2


def test_setup_transaction_undo_restores_exact_bytes_and_file_absence(
    tmp_path: Path,
) -> None:
    original_global, original_tendency = _seed_preferences(tmp_path)
    existing = tmp_path / "Emulators/RetroArch/retroarch.cfg"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"retroarch-before")
    absent = tmp_path / "Emulators/RetroArch/new.cfg"
    adapter = _SetupTransactionAdapter(tmp_path)
    service = ConsoleWizardSetupTransactionService(tmp_path, adapter)
    receipt = _apply(
        service,
        _stage(
            service,
            [
                _lane(
                    "retroarch",
                    "Emulators/RetroArch/retroarch.cfg",
                    "Emulators/RetroArch/new.cfg",
                )
            ],
        ),
    )

    undone = service.undo(receipt_id=receipt["receipt_id"])

    assert undone["status"] == "rolled_back"
    assert undone["undo"] == {"eligible": False, "latest_receipt_only": True}
    assert existing.read_bytes() == b"retroarch-before"
    assert not absent.exists()
    assert gamepad_preferences.global_preferences_path(tmp_path).read_bytes() == original_global
    assert gamepad_preferences.tendency_path(tmp_path, "owner").read_bytes() == original_tendency
    assert not service.latest_path.exists()
    assert ("restore", "retroarch") in adapter.calls


def test_setup_transaction_undo_rejects_a_non_latest_receipt_without_mutation(
    tmp_path: Path,
) -> None:
    _seed_preferences(tmp_path)
    target = tmp_path / "Emulators/RetroArch/retroarch.cfg"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"before")
    adapter = _SetupTransactionAdapter(tmp_path)
    service = ConsoleWizardSetupTransactionService(tmp_path, adapter)
    lane = _lane("retroarch", "Emulators/RetroArch/retroarch.cfg")
    first = _apply(service, _stage(service, [lane], source_revision="first"))
    second = _apply(service, _stage(service, [lane], source_revision="second"))
    state_before = target.read_bytes()

    with pytest.raises(SetupTransactionError) as failure:
        service.undo(receipt_id=first["receipt_id"])

    assert failure.value.code == "undo_not_latest"
    assert target.read_bytes() == state_before
    assert service.status()["latest_receipt_id"] == second["receipt_id"]


def test_setup_transaction_undo_drift_is_zero_mutation(tmp_path: Path) -> None:
    _seed_preferences(tmp_path)
    target = tmp_path / "Emulators/RetroArch/retroarch.cfg"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"before")
    adapter = _SetupTransactionAdapter(tmp_path)
    service = ConsoleWizardSetupTransactionService(tmp_path, adapter)
    receipt = _apply(
        service,
        _stage(service, [_lane("retroarch", "Emulators/RetroArch/retroarch.cfg")]),
    )
    target.write_bytes(b"operator-change")
    preference_before = gamepad_preferences.global_preferences_path(tmp_path).read_bytes()

    with pytest.raises(SetupTransactionError) as failure:
        service.undo(receipt_id=receipt["receipt_id"])

    assert failure.value.code == "undo_drift"
    assert target.read_bytes() == b"operator-change"
    assert gamepad_preferences.global_preferences_path(tmp_path).read_bytes() == preference_before
    assert not any(name == "restore" for name, _domain in adapter.calls)


def test_setup_transaction_contained_failure_rolls_back_the_whole_batch(
    tmp_path: Path,
) -> None:
    """A contained lane failure can never leave a partial batch behind."""

    original_global, original_tendency = _seed_preferences(tmp_path)
    first = tmp_path / "Emulators/RetroArch/retroarch.cfg"
    second = tmp_path / "Emulators/Yuzu/qt-config.ini"
    first.parent.mkdir(parents=True)
    second.parent.mkdir(parents=True)
    first.write_bytes(b"first-before")
    second.write_bytes(b"second-before")
    adapter = _SetupTransactionAdapter(tmp_path)
    adapter.outcomes["yuzu"] = "failed_rolled_back"
    service = ConsoleWizardSetupTransactionService(tmp_path, adapter)

    receipt = _apply(
        service,
        _stage(
            service,
            [
                _lane("retroarch", "Emulators/RetroArch/retroarch.cfg"),
                _lane("yuzu", "Emulators/Yuzu/qt-config.ini"),
            ],
        ),
    )

    assert receipt["status"] == "rolled_back"
    assert {lane["domain_id"]: lane["status"] for lane in receipt["lanes"]} == {
        "retroarch": "rolled_back",
        "yuzu": "rolled_back",
    }
    assert receipt["undo"]["eligible"] is False
    assert first.read_bytes() == b"first-before"
    assert second.read_bytes() == b"second-before"
    assert ("restore", "retroarch") in adapter.calls
    assert gamepad_preferences.global_preferences_path(tmp_path).read_bytes() == original_global
    assert gamepad_preferences.tendency_path(tmp_path, "owner").read_bytes() == original_tendency


def test_setup_transaction_restores_an_adapter_that_mutates_while_reporting_unchanged(
    tmp_path: Path,
) -> None:
    _seed_preferences(tmp_path)
    target = tmp_path / "Emulators/RetroArch/retroarch.cfg"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"before")
    adapter = _SetupTransactionAdapter(tmp_path)
    adapter.outcomes["retroarch"] = "unchanged_mutated"
    service = ConsoleWizardSetupTransactionService(tmp_path, adapter)

    receipt = _apply(
        service,
        _stage(service, [_lane("retroarch", "Emulators/RetroArch/retroarch.cfg")]),
    )

    assert receipt["status"] == "rolled_back"
    assert receipt["lanes"][0]["status"] == "rolled_back"
    assert target.read_bytes() == b"before"
    # Once for the lying lane itself, once in the final atomic batch restore.
    assert adapter.calls.count(("restore", "retroarch")) == 2


def test_setup_transaction_incomplete_rollback_locks_apply_until_exact_recovery(
    tmp_path: Path,
) -> None:
    original_global, original_tendency = _seed_preferences(tmp_path)
    target = tmp_path / "Emulators/RetroArch/retroarch.cfg"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"before")
    adapter = _SetupTransactionAdapter(tmp_path)
    adapter.outcomes["retroarch"] = "failed"
    adapter.restore_allowed = False
    service = ConsoleWizardSetupTransactionService(tmp_path, adapter)
    preview = _stage(
        service,
        [_lane("retroarch", "Emulators/RetroArch/retroarch.cfg")],
    )

    receipt = _apply(service, preview)

    assert receipt["status"] == "recovery_required"
    assert receipt["recovery_required"] is True
    assert service.status()["status"] == "recovery_required"
    restarted = ConsoleWizardSetupTransactionService(tmp_path, adapter)
    assert restarted.status()["status"] == "recovery_required"
    with pytest.raises(SetupTransactionError) as failure:
        _apply(restarted, preview)
    assert failure.value.code == "recovery_required"

    still_locked = restarted.recover()
    assert still_locked["status"] == "recovery_required"
    assert restarted.status()["recovery_required"] is True

    adapter.restore_allowed = True
    recovered = restarted.recover()
    assert recovered["status"] == "rolled_back"
    assert recovered["recovery_required"] is False
    assert restarted.status()["status"] == "ready"
    assert target.read_bytes() == b"before"
    assert gamepad_preferences.global_preferences_path(tmp_path).read_bytes() == original_global
    assert gamepad_preferences.tendency_path(tmp_path, "owner").read_bytes() == original_tendency


def test_setup_transaction_recovering_b_preserves_a_as_latest_undo_receipt(
    tmp_path: Path,
) -> None:
    _seed_preferences(tmp_path)
    first_target = tmp_path / "Emulators/RetroArch/retroarch.cfg"
    second_target = tmp_path / "Emulators/Yuzu/qt-config.ini"
    first_target.parent.mkdir(parents=True)
    second_target.parent.mkdir(parents=True)
    first_target.write_bytes(b"first-before")
    second_target.write_bytes(b"second-before")
    adapter = _SetupTransactionAdapter(tmp_path)
    service = ConsoleWizardSetupTransactionService(tmp_path, adapter)
    first_receipt = _apply(
        service,
        _stage(
            service,
            [_lane("retroarch", "Emulators/RetroArch/retroarch.cfg")],
            source_revision="receipt-a",
        ),
    )
    assert json.loads(service.latest_path.read_text(encoding="utf-8")) == {
        "receipt_id": first_receipt["receipt_id"]
    }

    adapter.outcomes["yuzu"] = "failed"
    adapter.restore_allowed = False
    second_receipt = _apply(
        service,
        _stage(
            service,
            [_lane("yuzu", "Emulators/Yuzu/qt-config.ini")],
            source_revision="receipt-b",
        ),
    )
    assert second_receipt["status"] == "recovery_required"
    assert json.loads(service.latest_path.read_text(encoding="utf-8")) == {
        "receipt_id": first_receipt["receipt_id"]
    }

    adapter.restore_allowed = True
    recovered = service.recover()

    assert recovered["status"] == "rolled_back"
    assert second_target.read_bytes() == b"second-before"
    assert json.loads(service.latest_path.read_text(encoding="utf-8")) == {
        "receipt_id": first_receipt["receipt_id"]
    }
    persisted_first = json.loads(
        (service.receipts / f"{first_receipt['receipt_id']}.json").read_text(
            encoding="utf-8"
        )
    )
    assert persisted_first["undo"] == {
        "eligible": True,
        "latest_receipt_only": True,
    }
    assert service.undo(receipt_id=first_receipt["receipt_id"])["status"] == "rolled_back"
    assert first_target.read_bytes() == b"first-before"


def test_setup_transaction_undoing_b_restores_a_as_latest_undo_receipt(
    tmp_path: Path,
) -> None:
    _seed_preferences(tmp_path)
    first_target = tmp_path / "Emulators/RetroArch/retroarch.cfg"
    second_target = tmp_path / "Emulators/Yuzu/qt-config.ini"
    first_target.parent.mkdir(parents=True)
    second_target.parent.mkdir(parents=True)
    first_target.write_bytes(b"first-before")
    second_target.write_bytes(b"second-before")
    adapter = _SetupTransactionAdapter(tmp_path)
    service = ConsoleWizardSetupTransactionService(tmp_path, adapter)
    first_receipt = _apply(
        service,
        _stage(
            service,
            [_lane("retroarch", "Emulators/RetroArch/retroarch.cfg")],
            source_revision="receipt-a",
        ),
    )
    second_receipt = _apply(
        service,
        _stage(
            service,
            [_lane("yuzu", "Emulators/Yuzu/qt-config.ini")],
            source_revision="receipt-b",
        ),
    )
    assert json.loads(service.latest_path.read_text(encoding="utf-8")) == {
        "receipt_id": second_receipt["receipt_id"]
    }

    assert service.undo(receipt_id=second_receipt["receipt_id"])["status"] == "rolled_back"

    assert second_target.read_bytes() == b"second-before"
    assert json.loads(service.latest_path.read_text(encoding="utf-8")) == {
        "receipt_id": first_receipt["receipt_id"]
    }
    assert service.undo(receipt_id=first_receipt["receipt_id"])["status"] == "rolled_back"
    assert first_target.read_bytes() == b"first-before"


def test_manager_setup_transaction_public_methods_delegate_to_the_durable_owner(
    tmp_path: Path,
    monkeypatch,
) -> None:
    manager = _manager(tmp_path)
    calls = []

    class StubService:
        def stage_preview(self, **kwargs):
            calls.append(("preview", kwargs))
            return {"status": "preview_ready"}

        def apply(self, **kwargs):
            calls.append(("apply", kwargs))
            return {"status": "completed"}

        def undo(self, **kwargs):
            calls.append(("undo", kwargs))
            return {"status": "rolled_back"}

        def status(self):
            calls.append(("status", {}))
            return {"status": "ready"}

        def recover(self):
            calls.append(("recover", {}))
            return {"status": "rolled_back"}

    monkeypatch.setattr(manager, "_get_setup_transaction_service", lambda: StubService())

    assert manager.stage_setup_transaction_preview(example="value")["status"] == "preview_ready"
    assert manager.apply_setup_transaction(
        preview_id="preview",
        preview_digest="a" * 64,
        idempotency_key=str(uuid.uuid4()),
        confirmation=APPLY_CONFIRMATION,
    )["status"] == "completed"
    assert manager.undo_setup_transaction("receipt")["status"] == "rolled_back"
    assert manager.get_setup_transaction_status()["status"] == "ready"
    assert manager.recover_setup_transaction()["status"] == "rolled_back"
    assert [name for name, _payload in calls] == [
        "preview",
        "apply",
        "undo",
        "status",
        "recover",
    ]


def test_uncertified_unchanged_lane_snapshots_exact_bytes_but_cannot_dispatch_apply(
    tmp_path: Path,
    monkeypatch,
) -> None:
    manager = _manager(tmp_path)
    target = tmp_path / "Emulators/Yuzu/qt-config.ini"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"operator-owned-yuzu-bytes")
    lane = {
        "domain_id": "yuzu",
        "adapter_entry": {
            "emulator": "yuzu",
            "status": "unchanged",
            "target_file": "Emulators/Yuzu/qt-config.ini",
        },
        "mapping": {},
    }
    monkeypatch.setattr(
        manager,
        "_apply_auto_configure_ready_entry",
        lambda *_args, **_kwargs: pytest.fail(
            "an unchanged setup lane must not dispatch a native adapter write"
        ),
    )
    monkeypatch.setattr(
        manager,
        "_windows_process_state",
        lambda _images: {"running": False},
    )

    snapshot = manager.setup_transaction_snapshot_lane(lane)
    result = manager.setup_transaction_apply_lane(lane)

    assert snapshot == {target.resolve(): b"operator-owned-yuzu-bytes"}
    assert result["status"] == "blocked"
    assert result["failure_code"] == "setup_transaction_apply_contract_unverified"
    assert target.read_bytes() == b"operator-owned-yuzu-bytes"


class _AutomaticSetupAdapter(_SetupTransactionAdapter):
    def __init__(self, drive_root: Path, installed_domains: list[str]) -> None:
        super().__init__(drive_root)
        self.installed_domains = installed_domains
        self.roster_calls = 0
        self.player_build_calls = 0
        self.compile_calls = 0
        self.compiler_ready = True

    @staticmethod
    def _domains() -> list[str]:
        from backend.services.console_wizard_domains import GOLDEN_REFERENCE_WIZARD_LANES_V1

        return [
            *GOLDEN_REFERENCE_WIZARD_LANES_V1["multiplayer"],
            *GOLDEN_REFERENCE_WIZARD_LANES_V1["single_player"],
        ]

    def get_golden_reference_wizard_capabilities(self):
        from backend.services.console_wizard_domains import (
            GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
            GOLDEN_REFERENCE_WIZARD_LANES_V1,
        )

        multiplayer = set(GOLDEN_REFERENCE_WIZARD_LANES_V1["multiplayer"])
        return [
            {
                "domain_id": domain,
                "certification_inventory": GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
                "ownership_lane": "wizard_console",
                "installed": domain in self.installed_domains,
                "player_contract": "p1_p2" if domain in multiplayer else "p1_only_inherent",
                "required_external_gamepad_players": [1, 2] if domain in multiplayer else [1],
                # Static discovery intentionally has no live-player authority.
                "certified_external_gamepad_players": [],
                "certification_status": "pending_native_proof",
                "binding_mode": "server_resolved_live",
                "requires_live_rebind": True,
                "clone_safe": True,
            }
            for domain in self._domains()
        ]

    def resolve_automatic_live_device_roster(self, *, user_profile_id=None):
        self.roster_calls += 1
        assert user_profile_id == "owner"
        return {
            "status": "ready",
            "binding_mode": "controlled_presence",
            "authority_scope": "controlled_presence",
            "physical_identity_joined": True,
            "players": [
                {
                    "player": player,
                    "live_device": {
                        "device_id": f"xinput-session-{player + 1}",
                        "name": "8BitDo Ultimate",
                        "product": "8BitDo Ultimate",
                        "interface": "xinput",
                        "joystick_index": player + 1,
                        "xinput": True,
                        "connected": True,
                        "source": "live_device_scan",
                        "controller_domain": "controller_wizard",
                        "identity_contract": "controller_identity.v1",
                        "physical_device_id": f"controller-physical-v1:{player:032x}",
                    },
                    "binding_evidence": {
                        "ownership_proof": "chuck_topology_exclusion",
                        "binding_digest": "a" * 64,
                    },
                }
                for player in (1, 2)
            ],
            "blockers": [],
        }

    def build_automatic_setup_players(self, *, resolved_roster, user_profile_id=None):
        self.player_build_calls += 1
        assert user_profile_id == "owner"
        return [
            {
                "player": row["player"],
                "profile_id": "8bitdo_ultimate",
                "device_id": row["live_device"]["device_id"],
                "mappings": {"a": 1, "b": 0},
                "deadzone": 0.15,
                "calibration": {"lx_range": [-1, 1]},
            }
            for row in resolved_roster
        ]

    def setup_transaction_compile_api_lanes(
        self,
        *,
        players,
        capabilities,
        roster_mode=None,
        **_kwargs,
    ):
        self.compile_calls += 1
        assert roster_mode == "controlled_presence"
        assert [row["domain_id"] for row in capabilities] == self._domains()
        installed = [row for row in capabilities if row["installed"]]
        assert all(
            row["certified_external_gamepad_players"]
            == ([1, 2] if row["player_contract"] == "p1_p2" else [1])
            for row in installed
        )
        if not self.compiler_ready:
            return {
                "status": "native_certification_pending",
                "lanes": [],
                "source_digests": {},
                "pending_domains": [row["domain_id"] for row in installed],
                "blockers": [{"code": "compiler_missing"}],
            }
        selected = [row["player"] for row in players]
        lanes = []
        sources = {}
        for capability in installed:
            domain = capability["domain_id"]
            certified = capability["certified_external_gamepad_players"]
            planned = [player for player in selected if player in certified]
            lanes.append(
                {
                    "domain_id": domain,
                    "status": "ready",
                    "players": planned,
                    "requested_players": selected,
                    "certified_players": certified,
                    "planned_players": planned,
                    "rollback_ready": True,
                    "adapter_entry": {
                        "emulator": domain,
                        "status": "ready",
                        "target_file": f"configs/wizard/{domain}.cfg",
                        "managed_files": [f"configs/wizard/{domain}.cfg"],
                    },
                    "mapping": {"a": 1, "b": 0},
                }
            )
            sources[domain] = hashlib.sha256(domain.encode()).hexdigest()
        return {
            "status": "ready",
            "lanes": lanes,
            "source_digests": sources,
            "confirmation_text": "Configure every installed Wizard target.",
        }


def _automatic_setup_service(
    tmp_path: Path,
    installed_domains: list[str],
) -> tuple[ConsoleWizardSetupTransactionService, _AutomaticSetupAdapter]:
    identity = tmp_path / ".aa/device_id.txt"
    identity.parent.mkdir(parents=True, exist_ok=True)
    identity.write_text("f5b14b54-e3f0-4e74-8711-a03405342d0d\n", encoding="utf-8")
    adapter = _AutomaticSetupAdapter(tmp_path, installed_domains)
    return ConsoleWizardSetupTransactionService(tmp_path, adapter), adapter


def test_configure_all_api_is_one_locked_atomic_operation_with_exact_request_replay(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        setup_transaction_module,
        "_utc_now",
        lambda: "2026-08-07T12:00:00+00:00",
    )
    installed = ["retroarch", "dolphin"]
    service, adapter = _automatic_setup_service(tmp_path, installed)
    key = "86f7065d-81aa-4fe3-bae8-775cad21fe5a"

    result = service.configure_all_api(user_profile_id="owner", idempotency_key=key)

    assert result == {
        "schema": "console_wizard_configure_all_result.v1",
        "status": "ready",
        "reason_code": "configured",
        "installed_domains": installed,
        "configured_domains": installed,
        "unchanged_domains": [],
        "receipt_id": result["receipt_id"],
    }
    # Configure All takes two matching initial roster samples, then revalidates
    # the locked proof before it can write any emulator configuration.
    assert adapter.roster_calls == 3
    assert adapter.player_build_calls == adapter.compile_calls == 2
    assert [call for call in adapter.calls if call[0] == "apply"] == [
        ("apply", "retroarch"),
        ("apply", "dolphin"),
    ]
    stored_preview = next(service.previews.glob("*.json"))
    private = json.loads(stored_preview.read_text(encoding="utf-8"))["api_private"]
    assert private["roster_mode"] == "controlled_presence"
    assert private["atomic_batch"] is True
    assert private["installed_domains"] == installed
    record = json.loads(next(service.idempotency.glob("*.json")).read_text(encoding="utf-8"))
    assert len(record["configure_request_digest"]) == 64
    assert record["configure_result"] == result

    calls_before_replay = list(adapter.calls)
    assert service.configure_all_api(user_profile_id="owner", idempotency_key=key) == result
    assert adapter.calls == calls_before_replay
    with pytest.raises(SetupTransactionError) as conflict:
        service.configure_all_api(user_profile_id="different", idempotency_key=key)
    assert conflict.value.code == "idempotency_conflict"

    already_ready = service.configure_all_api(
        user_profile_id="owner",
        idempotency_key="e19d3c4e-97c4-41e9-aa45-680609731eaa",
    )
    assert already_ready["status"] == "already_ready"
    assert already_ready["reason_code"] == "already_ready"
    assert already_ready["configured_domains"] == []
    assert already_ready["unchanged_domains"] == installed


def test_configure_all_api_rolls_back_every_lane_and_stops_after_first_failure(
    tmp_path: Path,
) -> None:
    installed = ["retroarch", "dolphin", "pcsx2"]
    service, adapter = _automatic_setup_service(tmp_path, installed)
    original_preferences = _seed_preferences(tmp_path)
    originals = {}
    for domain in installed:
        target = tmp_path / f"configs/wizard/{domain}.cfg"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(f"{domain}-before".encode())
        originals[target] = target.read_bytes()
    adapter.outcomes["dolphin"] = "failed"

    result = service.configure_all_api(
        user_profile_id="owner",
        idempotency_key="43fcb5c5-f292-4c90-8c81-bc59eeb96b62",
    )

    assert result["status"] == "rolled_back"
    assert result["reason_code"] == "verification_failed_rolled_back"
    assert result["configured_domains"] == result["unchanged_domains"] == []
    assert [call for call in adapter.calls if call[0] == "apply"] == [
        ("apply", "retroarch"),
        ("apply", "dolphin"),
    ]
    assert {path: path.read_bytes() for path in originals} == originals
    global_path = gamepad_preferences.global_preferences_path(tmp_path)
    tendency_path = gamepad_preferences.tendency_path(tmp_path, "owner")
    assert (global_path.read_bytes(), tendency_path.read_bytes()) == original_preferences
    receipt = service._read_receipt(result["receipt_id"])
    assert receipt["status"] == "rolled_back"
    assert [row["status"] for row in receipt["lanes"]] == [
        "rolled_back",
        "rolled_back",
        "rolled_back",
    ]


def test_configure_all_deadline_includes_exclusive_wait(
    tmp_path: Path,
    monkeypatch,
) -> None:
    service, adapter = _automatic_setup_service(tmp_path, ["retroarch"])
    clock = {"now": 0.0}

    @contextmanager
    def delayed_exclusive(*, deadline=None):
        assert deadline == 180.0
        clock["now"] = 181.0
        yield

    monkeypatch.setattr(setup_transaction_module, "_monotonic", lambda: clock["now"])
    monkeypatch.setattr(service, "_exclusive", delayed_exclusive)

    with pytest.raises(SetupTransactionError) as failure:
        service.configure_all_api(
            user_profile_id="owner",
            idempotency_key="9cf51aac-48f5-44fb-b390-b8ed3976ed5e",
        )

    assert failure.value.code == "setup_timed_out"
    assert adapter.roster_calls == adapter.compile_calls == 0
    assert [call for call in adapter.calls if call[0] == "apply"] == []


def test_exclusive_bounds_in_process_lock_wait(tmp_path: Path, monkeypatch) -> None:
    service, _adapter = _automatic_setup_service(tmp_path, ["retroarch"])
    observed = {}

    class BusyLock:
        def acquire(self, *, timeout):
            observed["timeout"] = timeout
            return False

        def release(self):
            pytest.fail("an unacquired lock must not be released")

    service._lock = BusyLock()
    monkeypatch.setattr(setup_transaction_module, "_monotonic", lambda: 10.0)

    with pytest.raises(SetupTransactionError) as failure:
        with service._exclusive(deadline=25.0):
            pytest.fail("a busy lock must not enter the protected section")

    assert failure.value.code == "transaction_busy"
    assert observed["timeout"] == pytest.approx(15.0)


def test_configure_all_api_timeout_rolls_back_and_missing_compiler_stages_nothing(
    tmp_path: Path,
    monkeypatch,
) -> None:
    timed_service, timed_adapter = _automatic_setup_service(
        tmp_path,
        ["retroarch", "dolphin"],
    )
    clock = {"now": 0.0}
    original_apply = timed_adapter.setup_transaction_apply_lane

    def apply_then_expire(lane):
        result = original_apply(lane)
        clock["now"] = 181.0
        return result

    monkeypatch.setattr(setup_transaction_module, "_monotonic", lambda: clock["now"])
    monkeypatch.setattr(timed_adapter, "setup_transaction_apply_lane", apply_then_expire)

    timed = timed_service.configure_all_api(
        user_profile_id="owner",
        idempotency_key="31fd7885-0a69-4a1d-a58f-e8dd266e2a6b",
    )

    assert timed["status"] == "rolled_back"
    assert timed["reason_code"] == "setup_timed_out"
    assert [call for call in timed_adapter.calls if call[0] == "apply"] == [
        ("apply", "retroarch")
    ]
    assert not (tmp_path / "configs/wizard/retroarch.cfg").exists()
    assert not (tmp_path / "configs/wizard/dolphin.cfg").exists()

    monkeypatch.undo()
    pending_service, pending_adapter = _automatic_setup_service(
        tmp_path / "p",
        ["retroarch"],
    )
    pending_adapter.compiler_ready = False
    with pytest.raises(SetupTransactionError) as pending:
        pending_service.configure_all_api(
            user_profile_id="owner",
            idempotency_key="59630678-c730-49c9-81f8-42d6c3cd9c75",
        )
    assert pending.value.code == "native_certification_pending"
    assert list(pending_service.previews.glob("*.json")) == []
    assert list(pending_service.idempotency.glob("*.json")) == []
    assert not gamepad_preferences.global_preferences_path(tmp_path / "p").exists()

    empty_service, empty_adapter = _automatic_setup_service(tmp_path / "n", [])
    with pytest.raises(SetupTransactionError) as empty:
        empty_service.configure_all_api(
            user_profile_id="owner",
            idempotency_key="4f07db65-f1c5-4c7c-80dc-8f96516d499e",
        )
    assert empty.value.code == "no_installed_targets"
    assert empty_adapter.compile_calls == 0
    assert list(empty_service.previews.glob("*.json")) == []

    for index, domain in enumerate(("redream", "yuzu"), start=1):
        uncertified_service, uncertified_adapter = _automatic_setup_service(
            tmp_path / f"u-{domain}",
            [domain],
        )
        with pytest.raises(SetupTransactionError) as uncertified:
            uncertified_service.configure_all_api(
                user_profile_id="owner",
                idempotency_key=f"b4fc5ab0-2f74-4afd-b30f-741e96a757f{index}",
            )
        assert uncertified.value.code == "no_installed_targets"
        assert uncertified_adapter.compile_calls == 0
        assert list(uncertified_service.previews.glob("*.json")) == []


def test_configure_all_api_recovery_required_when_atomic_restore_cannot_verify(
    tmp_path: Path,
) -> None:
    service, adapter = _automatic_setup_service(tmp_path, ["retroarch", "dolphin"])
    adapter.outcomes["dolphin"] = "failed"
    adapter.restore_allowed = False

    result = service.configure_all_api(
        user_profile_id="owner",
        idempotency_key="f937c73a-340a-4a05-b157-c1f8bdf19584",
    )

    assert result["status"] == "recovery_required"
    assert result["reason_code"] == "recovery_required"
    assert result["configured_domains"] == result["unchanged_domains"] == []
    assert service.journal_path.exists()


_NATIVE_RESTORE_DOMAINS = (
    "retroarch",
    "dolphin",
    "pcsx2",
    "cemu",
    "rpcs3",
    "duckstation",
)


_SINGLETON_RESTORE_LAYOUTS = {
    "redream": (
        Path("LaunchBox/Emulators/redream.x86_64-windows-v1.5.0/redream.cfg"),
        (Path("LaunchBox/Emulators/redream.x86_64-windows-v1.5.0/redream.exe"),),
    ),
    "yuzu": (
        Path("LaunchBox/Emulators/yuzu/user/config/qt-config.ini"),
        (Path("LaunchBox/Emulators/yuzu/yuzu.exe"),),
    ),
    "ppsspp": (
        Path("LaunchBox/Emulators/PPSSPPGold/memstick/PSP/SYSTEM/controls.ini"),
        (
            Path("LaunchBox/Emulators/PPSSPPGold/PPSSPPWindows.exe"),
            Path("LaunchBox/Emulators/PPSSPPGold/PPSSPPWindows64.exe"),
        ),
    ),
}


def _singleton_restore_paths(tmp_path: Path, domain: str) -> tuple[Path, tuple[Path, ...]]:
    target_relative, executable_relatives = _SINGLETON_RESTORE_LAYOUTS[domain]
    return (
        tmp_path / target_relative,
        tuple(tmp_path / relative for relative in executable_relatives),
    )


def _install_singleton_restore_executable(
    tmp_path: Path,
    domain: str,
) -> tuple[Path, tuple[Path, ...]]:
    target, executables = _singleton_restore_paths(tmp_path, domain)
    executables[0].parent.mkdir(parents=True, exist_ok=True)
    executables[0].write_bytes(b"verified-executable")
    return target, executables


@pytest.mark.parametrize(
    "domain,expected_images",
    (
        ("redream", ("redream.exe",)),
        ("yuzu", ("yuzu.exe",)),
        ("ppsspp", ("PPSSPPWindows.exe", "PPSSPPWindows64.exe")),
    ),
)
def test_new_native_restore_domains_have_exact_fail_closed_process_images(
    tmp_path: Path,
    monkeypatch,
    domain: str,
    expected_images: tuple[str, ...],
) -> None:
    manager = _manager(tmp_path)
    observed = []

    def stopped(images):
        observed.append(tuple(images))
        return {"running": False}

    monkeypatch.setattr(manager, "_windows_process_state", stopped)

    result = manager._setup_transaction_process_preflight(domain, "apply")

    assert result == {"status": "ready", "emulator": domain}
    assert observed == [expected_images]


def test_setup_transaction_apply_registry_is_exactly_the_existing_seven_compilers(
    tmp_path: Path,
    monkeypatch,
) -> None:
    manager = _manager(tmp_path)
    assert set(manager.SETUP_TRANSACTION_CERTIFIED_APPLY_CONTRACTS) == {
        "retroarch",
        "dolphin",
        "pcsx2",
        "cemu",
        "rpcs3",
        "duckstation",
        "ppsspp",
    }
    checked = []
    monkeypatch.setattr(
        manager,
        "_setup_transaction_process_preflight",
        lambda domain, operation: (
            checked.append((domain, operation))
            or {"status": "ready", "emulator": domain}
        ),
    )
    lanes = []
    for domain, (adapter, schema) in (
        manager.SETUP_TRANSACTION_CERTIFIED_APPLY_CONTRACTS.items()
    ):
        lanes.append(
            {
                "domain_id": domain,
                "adapter_entry": {
                    "emulator": domain,
                    "adapter": adapter,
                },
                "mapping": {"schema": schema} if schema is not None else {},
            }
        )

    result = manager.setup_transaction_preflight_apply(lanes)

    assert result == {"status": "ready"}
    assert checked == [
        (domain, "apply")
        for domain in manager.SETUP_TRANSACTION_CERTIFIED_APPLY_CONTRACTS
    ]


@pytest.mark.parametrize("domain", tuple(_SINGLETON_RESTORE_LAYOUTS))
@pytest.mark.parametrize("boundary", ("preflight", "apply"))
def test_stopped_future_native_lane_has_no_transaction_apply_authority(
    tmp_path: Path,
    monkeypatch,
    domain: str,
    boundary: str,
) -> None:
    manager = _manager(tmp_path)
    writes = []
    monkeypatch.setattr(
        manager,
        "_windows_process_state",
        lambda _images: {"running": False},
    )
    monkeypatch.setattr(
        manager,
        "_apply_auto_configure_ready_entry",
        lambda *_args, **_kwargs: writes.append(True),
    )
    lane = {
        "domain_id": domain,
        "adapter_entry": {
            "emulator": domain,
            "adapter": f"{domain}_uncertified.v1",
            "status": "ready",
        },
        "mapping": {"schema": f"{domain}_uncertified.v1"},
    }

    result = (
        manager.setup_transaction_preflight_apply([lane])
        if boundary == "preflight"
        else manager.setup_transaction_apply_lane(lane)
    )

    assert result["status"] == "blocked"
    assert result["failure_code"] == "setup_transaction_apply_contract_unverified"
    assert writes == []


@pytest.mark.parametrize(
    "domain",
    ("retroarch", "dolphin", "pcsx2", "cemu", "rpcs3", "duckstation"),
)
def test_stopped_existing_domain_rejects_uncertified_adapter_or_schema(
    tmp_path: Path,
    monkeypatch,
    domain: str,
) -> None:
    manager = _manager(tmp_path)
    expected_adapter, expected_schema = manager.SETUP_TRANSACTION_CERTIFIED_APPLY_CONTRACTS[
        domain
    ]
    monkeypatch.setattr(
        manager,
        "_setup_transaction_process_preflight",
        lambda selected, _operation: {"status": "ready", "emulator": selected},
    )
    lane = {
        "domain_id": domain,
        "adapter_entry": {
            "emulator": domain,
            "adapter": expected_adapter,
        },
        "mapping": (
            {"schema": f"wrong-{expected_schema}"}
            if expected_schema is not None
            else {"schema": "unexpected-schema"}
        ),
    }

    result = manager.setup_transaction_preflight_apply([lane])

    assert result["status"] == "blocked"
    assert result["failure_code"] == "setup_transaction_apply_contract_unverified"


@pytest.mark.parametrize("variant", ("blank", "duplicate-spoof"))
def test_apply_preflight_does_not_skip_an_uncertified_lane(
    tmp_path: Path,
    monkeypatch,
    variant: str,
) -> None:
    manager = _manager(tmp_path)
    adapter, _schema = manager.SETUP_TRANSACTION_CERTIFIED_APPLY_CONTRACTS[
        "retroarch"
    ]
    valid = {
        "domain_id": "retroarch",
        "adapter_entry": {
            "emulator": "retroarch",
            "adapter": adapter,
        },
        "mapping": {},
    }
    invalid = (
        {"domain_id": "", "adapter_entry": {}, "mapping": {}}
        if variant == "blank"
        else {
            "domain_id": "retroarch",
            "adapter_entry": {
                "emulator": "retroarch",
                "adapter": "spoofed-adapter.v1",
            },
            "mapping": {},
        }
    )
    monkeypatch.setattr(
        manager,
        "_setup_transaction_process_preflight",
        lambda domain, _operation: {"status": "ready", "emulator": domain},
    )

    result = manager.setup_transaction_preflight_apply([valid, invalid])

    assert result["status"] == "blocked"
    assert result["failure_code"] == "setup_transaction_apply_contract_unverified"


@pytest.mark.parametrize("boundary", ("preflight", "apply"))
def test_unknown_transaction_domain_fails_closed_before_any_apply_writer(
    tmp_path: Path,
    monkeypatch,
    boundary: str,
) -> None:
    manager = _manager(tmp_path)
    writes = []
    monkeypatch.setattr(
        manager,
        "_windows_process_state",
        lambda _images: pytest.fail("an unregistered domain must not query a guessed process"),
    )
    monkeypatch.setattr(
        manager,
        "_apply_auto_configure_ready_entry",
        lambda *_args, **_kwargs: writes.append(True),
    )
    lane = {
        "domain_id": "future-emulator",
        "adapter_entry": {
            "emulator": "future-emulator",
            "status": "ready",
        },
        "mapping": {},
    }

    result = (
        manager.setup_transaction_preflight_apply([lane])
        if boundary == "preflight"
        else manager.setup_transaction_apply_lane(lane)
    )

    assert result["status"] == "blocked"
    assert result["failure_code"] == "setup_transaction_domain_unregistered"
    assert writes == []


@pytest.mark.parametrize("domain", tuple(_SINGLETON_RESTORE_LAYOUTS))
@pytest.mark.parametrize("process_state", (True, None), ids=("running", "unknown"))
@pytest.mark.parametrize("boundary", ("preflight", "apply", "restore"))
def test_new_native_domains_block_every_process_boundary_without_writing(
    tmp_path: Path,
    monkeypatch,
    domain: str,
    process_state: bool | None,
    boundary: str,
) -> None:
    manager = _manager(tmp_path)
    writes = []
    monkeypatch.setattr(
        manager,
        "_windows_process_state",
        lambda _images: {"running": process_state},
    )
    monkeypatch.setattr(
        manager,
        "_apply_auto_configure_ready_entry",
        lambda *_args, **_kwargs: writes.append("apply"),
    )
    monkeypatch.setattr(
        manager,
        "_restore_auto_configure_snapshot",
        lambda _snapshot: writes.append("restore"),
    )
    lane = {
        "domain_id": domain,
        "adapter_entry": {"emulator": domain, "status": "ready"},
        "mapping": {},
    }

    if boundary == "preflight":
        result = manager.setup_transaction_preflight_apply([lane])
    elif boundary == "apply":
        result = manager.setup_transaction_apply_lane(lane)
    else:
        target, _executables = _install_singleton_restore_executable(tmp_path, domain)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"mutated")
        result = manager.setup_transaction_restore_lane(
            {"domain_id": domain, "files": {target: b"before"}}
        )
        assert result["verified"] is False
        assert target.read_bytes() == b"mutated"

    assert result["failure_code"] == (
        f"{domain}_process_running"
        if process_state is True
        else f"{domain}_process_state_unverified"
    )
    assert writes == []


@pytest.mark.parametrize("domain", tuple(_SINGLETON_RESTORE_LAYOUTS))
@pytest.mark.parametrize(
    "original,current,mutation_required",
    (
        (None, None, False),
        (None, b"mutated", True),
        (b"before", b"mutated", True),
    ),
    ids=("absent-unchanged", "restore-prior-absence", "restore-prior-bytes"),
)
def test_new_native_restore_ownership_accepts_only_the_exact_singleton_target(
    tmp_path: Path,
    monkeypatch,
    domain: str,
    original: bytes | None,
    current: bytes | None,
    mutation_required: bool,
) -> None:
    manager = _manager(tmp_path)
    target, _executables = _install_singleton_restore_executable(tmp_path, domain)
    if current is not None:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(current)
    monkeypatch.setattr(
        manager,
        "_windows_process_state",
        lambda _images: {"running": False},
    )

    result = manager.setup_transaction_preflight_restore_lane(
        {"domain_id": domain, "files": {target: original}}
    )

    assert result == {
        "status": "ready",
        "mutation_required": mutation_required,
        "domain_id": domain,
    }
    assert (target.read_bytes() if target.exists() else None) == current


@pytest.mark.parametrize("domain", tuple(_SINGLETON_RESTORE_LAYOUTS))
@pytest.mark.parametrize("variant", ("extra", "mismatch", "alias"))
def test_new_native_restore_ownership_rejects_extra_or_mismatched_targets_without_writing(
    tmp_path: Path,
    monkeypatch,
    domain: str,
    variant: str,
) -> None:
    manager = _manager(tmp_path)
    target, _executables = _install_singleton_restore_executable(tmp_path, domain)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"mutated")
    wrong = target.with_name("not-the-native-config.ini")
    wrong.write_bytes(b"wrong-mutated")
    alias = target.parent / ".." / target.parent.name / target.name
    if variant == "extra":
        files = {target: b"before", wrong: b"wrong-before"}
    elif variant == "alias":
        files = {alias: b"before"}
    else:
        files = {wrong: b"wrong-before"}
    monkeypatch.setattr(
        manager,
        "_restore_auto_configure_snapshot",
        lambda _snapshot: pytest.fail("an invalid restore target reached the writer"),
    )

    result = manager.setup_transaction_restore_lane(
        {"domain_id": domain, "files": files}
    )

    assert result["verified"] is False
    assert result["failure_code"] == "restore_target_mismatch"
    assert target.read_bytes() == b"mutated"
    assert wrong.read_bytes() == b"wrong-mutated"


@pytest.mark.parametrize("domain", tuple(_SINGLETON_RESTORE_LAYOUTS))
def test_new_native_restore_ownership_requires_one_real_executable(
    tmp_path: Path,
    monkeypatch,
    domain: str,
) -> None:
    manager = _manager(tmp_path)
    target, _executables = _singleton_restore_paths(tmp_path, domain)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"mutated")
    monkeypatch.setattr(
        manager,
        "_restore_auto_configure_snapshot",
        lambda _snapshot: pytest.fail("a restore without an executable reached the writer"),
    )

    result = manager.setup_transaction_restore_lane(
        {"domain_id": domain, "files": {target: b"before"}}
    )

    assert result["verified"] is False
    assert result["failure_code"] == "restore_target_mismatch"
    assert target.read_bytes() == b"mutated"


def test_ppsspp_restore_ownership_rejects_multiple_executable_candidates(
    tmp_path: Path,
    monkeypatch,
) -> None:
    manager = _manager(tmp_path)
    target, executables = _singleton_restore_paths(tmp_path, "ppsspp")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"mutated")
    for executable in executables:
        executable.parent.mkdir(parents=True, exist_ok=True)
        executable.write_bytes(b"duplicate-build")
    monkeypatch.setattr(
        manager,
        "_restore_auto_configure_snapshot",
        lambda _snapshot: pytest.fail("an ambiguous PPSSPP install reached the writer"),
    )

    result = manager.setup_transaction_restore_lane(
        {"domain_id": "ppsspp", "files": {target: b"before"}}
    )

    assert result["verified"] is False
    assert result["failure_code"] == "restore_target_mismatch"
    assert target.read_bytes() == b"mutated"


def test_ppsspp_restore_ownership_accepts_the_64_bit_executable_as_the_single_candidate(
    tmp_path: Path,
    monkeypatch,
) -> None:
    manager = _manager(tmp_path)
    target, executables = _singleton_restore_paths(tmp_path, "ppsspp")
    executables[1].parent.mkdir(parents=True, exist_ok=True)
    executables[1].write_bytes(b"verified-64-bit-executable")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"mutated")
    monkeypatch.setattr(
        manager,
        "_windows_process_state",
        lambda _images: {"running": False},
    )

    result = manager.setup_transaction_preflight_restore_lane(
        {"domain_id": "ppsspp", "files": {target: b"before"}}
    )

    assert result == {
        "status": "ready",
        "mutation_required": True,
        "domain_id": "ppsspp",
    }


def test_new_native_restore_rejects_outside_root_without_writing(
    tmp_path: Path,
    monkeypatch,
) -> None:
    manager = _manager(tmp_path)
    outside = tmp_path.parent / f"outside-{uuid.uuid4()}.cfg"
    monkeypatch.setattr(
        manager,
        "_restore_auto_configure_snapshot",
        lambda _snapshot: pytest.fail("an outside restore target reached the writer"),
    )

    result = manager.setup_transaction_restore_lane(
        {"domain_id": "redream", "files": {outside: b"before"}}
    )

    assert result["verified"] is False
    assert result["failure_code"] in {"invalid_snapshot", "path_outside_drive_root"}
    assert not outside.exists()


def test_restore_reparse_check_observes_unresolved_incoming_path(
    tmp_path: Path,
    monkeypatch,
) -> None:
    manager = _manager(tmp_path)
    target, _executables = _install_singleton_restore_executable(tmp_path, "redream")
    incoming = target.parent / ".." / target.parent.name / target.name
    observed = []

    def blocked_reparse(_root, path, *, source, allow_missing_components):
        observed.append((path, source, allow_missing_components))
        return {
            "code": "reparse_point_forbidden",
            "reason": "injected reparse warning",
        }

    monkeypatch.setattr(manager_module, "_native_pair_reparse_path_warning", blocked_reparse)
    monkeypatch.setattr(
        manager,
        "_restore_auto_configure_snapshot",
        lambda _snapshot: pytest.fail("a reparse restore target reached the writer"),
    )

    result = manager.setup_transaction_restore_lane(
        {"domain_id": "redream", "files": {incoming: b"before"}}
    )

    assert result["verified"] is False
    assert result["failure_code"] == "reparse_point_forbidden"
    assert observed == [(incoming, "setup_restore_target", True)]


def test_new_native_restore_rejects_real_symlink_component_when_supported(
    tmp_path: Path,
    monkeypatch,
) -> None:
    manager = _manager(tmp_path)
    real_install = tmp_path / "real-redream-install"
    real_install.mkdir()
    (real_install / "redream.exe").write_bytes(b"verified-executable")
    (real_install / "redream.cfg").write_bytes(b"mutated")
    linked_install = tmp_path / "LaunchBox/Emulators/redream.x86_64-windows-v1.5.0"
    linked_install.parent.mkdir(parents=True)
    try:
        linked_install.symlink_to(real_install, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"directory symlinks are unavailable: {exc}")
    target = linked_install / "redream.cfg"
    monkeypatch.setattr(
        manager,
        "_restore_auto_configure_snapshot",
        lambda _snapshot: pytest.fail("a symlinked restore target reached the writer"),
    )

    result = manager.setup_transaction_restore_lane(
        {"domain_id": "redream", "files": {target: b"before"}}
    )

    assert result["verified"] is False
    assert result["failure_code"] == "reparse_point_forbidden"
    assert (real_install / "redream.cfg").read_bytes() == b"mutated"


def test_real_manager_rejects_extra_dolphin_duplicate_basename_without_restore_write(
    tmp_path: Path,
    monkeypatch,
) -> None:
    manager = _manager(tmp_path)
    config_root = tmp_path / "Emulators/Dolphin/User/Config"
    targets = (
        config_root / "GCPadNew.ini",
        config_root / "Dolphin.ini",
        tmp_path / "duplicate/Dolphin.ini",
    )
    for target in targets:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"mutated")
    monkeypatch.setattr(
        manager,
        "_restore_auto_configure_snapshot",
        lambda _snapshot: pytest.fail("invalid Dolphin target set reached restore writer"),
    )

    result = manager.setup_transaction_restore_lane(
        {"domain_id": "dolphin", "files": {target: b"before" for target in targets}}
    )

    assert result["verified"] is False
    assert result["failure_code"] == "restore_target_mismatch"
    assert all(target.read_bytes() == b"mutated" for target in targets)


def test_real_manager_rejects_extra_cemu_duplicate_basename_without_restore_write(
    tmp_path: Path,
    monkeypatch,
) -> None:
    manager = _manager(tmp_path)
    profile_root = tmp_path / "LaunchBox/Emulators/cemu-2/controllerProfiles"
    targets = (
        profile_root / "controller0.xml",
        profile_root / "controller1.xml",
        tmp_path / "duplicate/controller1.xml",
    )
    for target in targets:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"mutated")
    monkeypatch.setattr(
        manager,
        "_restore_auto_configure_snapshot",
        lambda _snapshot: pytest.fail("invalid Cemu target set reached restore writer"),
    )

    result = manager.setup_transaction_restore_lane(
        {"domain_id": "cemu", "files": {target: b"before" for target in targets}}
    )

    assert result["verified"] is False
    assert result["failure_code"] == "restore_target_mismatch"
    assert all(target.read_bytes() == b"mutated" for target in targets)


@pytest.mark.parametrize("domain", _NATIVE_RESTORE_DOMAINS)
@pytest.mark.parametrize("process_state", [True, None], ids=["running", "unknown"])
def test_undo_rechecks_each_native_process_before_restore_and_keeps_recovery_lock(
    tmp_path: Path,
    domain: str,
    process_state: bool | None,
) -> None:
    target = tmp_path / f"configs/wizard/{domain}.cfg"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"before")
    adapter = _SetupTransactionAdapter(tmp_path)
    service = ConsoleWizardSetupTransactionService(tmp_path, adapter)
    receipt = _apply(service, _stage(service, [_lane(domain, f"configs/wizard/{domain}.cfg")]))
    applied = target.read_bytes()
    writes_before = adapter.restore_write_calls
    # First check lets Undo create its durable journal; the immediate check at
    # the writer boundary observes the process that started in between.
    adapter.restore_process_states[domain] = [False, process_state]

    result = service.undo(receipt_id=receipt["receipt_id"])

    assert result["status"] == "recovery_required"
    assert service.journal_path.exists()
    assert target.read_bytes() == applied
    assert adapter.restore_write_calls == writes_before


@pytest.mark.parametrize("domain", _NATIVE_RESTORE_DOMAINS)
@pytest.mark.parametrize("process_state", [True, None], ids=["running", "unknown"])
def test_atomic_failed_apply_never_restores_while_native_process_is_unsafe(
    tmp_path: Path,
    monkeypatch,
    domain: str,
    process_state: bool | None,
) -> None:
    monkeypatch.setattr(
        setup_transaction_module,
        "AUTOMATIC_STRICT_CERTIFIED_DOMAINS",
        frozenset(_NATIVE_RESTORE_DOMAINS),
    )
    target = tmp_path / f"configs/wizard/{domain}.cfg"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"before")
    service, adapter = _automatic_setup_service(tmp_path, [domain])
    adapter.outcomes[domain] = "failed"
    adapter.restore_process_states[domain] = process_state

    result = service.configure_all_api(
        user_profile_id="owner",
        idempotency_key=str(uuid.uuid4()),
    )

    assert result["status"] == "recovery_required"
    assert service.journal_path.exists()
    assert target.read_bytes() == f"{domain}-applied-0".encode()
    assert adapter.restore_write_calls == 0


@pytest.mark.parametrize("domain", _NATIVE_RESTORE_DOMAINS)
@pytest.mark.parametrize("process_state", [True, None], ids=["running", "unknown"])
def test_restart_recovery_keeps_journal_when_each_native_process_is_unsafe(
    tmp_path: Path,
    monkeypatch,
    domain: str,
    process_state: bool | None,
) -> None:
    monkeypatch.setattr(
        setup_transaction_module,
        "AUTOMATIC_STRICT_CERTIFIED_DOMAINS",
        frozenset(_NATIVE_RESTORE_DOMAINS),
    )
    target = tmp_path / f"configs/wizard/{domain}.cfg"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"before")
    service, adapter = _automatic_setup_service(tmp_path, [domain])
    adapter.outcomes[domain] = "failed"
    adapter.restore_allowed = False
    first = service.configure_all_api(
        user_profile_id="owner",
        idempotency_key=str(uuid.uuid4()),
    )
    assert first["status"] == "recovery_required"
    applied = target.read_bytes()
    writes_before = adapter.restore_write_calls

    adapter.restore_allowed = True
    adapter.restore_process_states[domain] = process_state
    restarted = ConsoleWizardSetupTransactionService(tmp_path, adapter)
    result = restarted.recover()

    assert result["status"] == "recovery_required"
    assert restarted.journal_path.exists()
    assert target.read_bytes() == applied
    assert adapter.restore_write_calls == writes_before
