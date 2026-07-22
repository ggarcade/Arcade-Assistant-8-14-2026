from pathlib import Path

import pytest

from backend.services import console_wizard_manager as manager_module
from backend.services.console_wizard_manager import ConsoleWizardManager
from backend.services.emulator_discovery import EmulatorInfo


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


def test_auto_configure_all_rolls_back_earlier_lane_when_later_lane_fails(tmp_path: Path, monkeypatch) -> None:
    first = tmp_path / "Emulators/Redream/redream.cfg"
    second = tmp_path / "Emulators/Yuzu/qt-config.ini"
    first.parent.mkdir(parents=True)
    second.parent.mkdir(parents=True)
    first.write_bytes(b"first-original")
    second.write_bytes(b"second-original")
    manager = _manager(tmp_path)
    results = {
        "redream": {"emulator": "redream", "status": "ready", "target_file": "Emulators/Redream/redream.cfg"},
        "yuzu": {"emulator": "yuzu", "status": "ready", "target_file": "Emulators/Yuzu/qt-config.ini"},
    }
    _prepare(manager, monkeypatch, results)

    def apply(entry, _mapping):
        if entry["emulator"] == "redream":
            first.write_bytes(b"first-mutated")
            return {**entry, "status": "applied", "target_file": entry["target_file"]}
        return {**entry, "status": "failed", "reason": "injected second-lane failure"}

    monkeypatch.setattr(manager, "_apply_auto_configure_ready_entry", apply)
    response = manager.apply_auto_configure_all(plan_fingerprint="approved-plan")

    assert response["status"] == "rolled_back"
    assert response["results"]["redream"]["status"] == "rolled_back"
    assert response["results"]["yuzu"]["status"] == "failed"
    assert first.read_bytes() == b"first-original"
    assert second.read_bytes() == b"second-original"


def test_auto_configure_all_rolls_back_when_strict_batch_audit_fails(tmp_path: Path, monkeypatch) -> None:
    target = tmp_path / "Emulators/Redream/redream.cfg"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"original")
    manager = _manager(tmp_path)
    results = {
        "redream": {"emulator": "redream", "status": "ready", "target_file": "Emulators/Redream/redream.cfg"},
    }
    _prepare(manager, monkeypatch, results)

    def apply(entry, _mapping):
        target.write_bytes(b"mutated")
        return {**entry, "status": "applied", "target_file": entry["target_file"]}

    monkeypatch.setattr(manager, "_apply_auto_configure_ready_entry", apply)
    monkeypatch.setattr(
        manager_module.audit_log,
        "append_strict",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("audit unavailable")),
    )
    response = manager.apply_auto_configure_all(plan_fingerprint="approved-plan")

    assert response["status"] == "audit_failed_rolled_back"
    assert response["results"]["redream"]["status"] == "rolled_back"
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
