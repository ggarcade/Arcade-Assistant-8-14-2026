import inspect
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from backend.routers import led
from backend.services import led_diagnostic_proof_service as proof_module
from backend.services.blinky_service import BlinkyService
from backend.services.led_diagnostic_proof_service import (
    LEDDiagnosticProofService,
    PULSE_BLOCK_DETAIL,
)


def _manifest():
    return {
        "sanctioned_paths": [
            "configs",
            "configs/ledblinky",
            "logs",
            "backups",
        ]
    }


def _write_channels(drive_root: Path, *, include_scalar_fossil: bool = False) -> Path:
    path = drive_root / "configs" / "ledblinky" / "led_channels.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    channels = {}
    if include_scalar_fossil:
        channels["p2.button4"] = {"device_id": "1", "channel": 14}
    channels.update(
        {
            "p2.button4.red": {"device_id": "ledwiz_1", "channel": 1},
            "p2.button4.green": {"device_id": "ledwiz_1", "channel": 2},
            "p2.button4.blue": {"device_id": "ledwiz_1", "channel": 3},
            "p1.button1.red": {"device_id": "ledwiz_0", "channel": 23},
            "p1.button1.green": {"device_id": "ledwiz_0", "channel": 24},
            "p1.button1.blue": {"device_id": "ledwiz_0", "channel": 25},
            "aux.1.red": {"device_id": "ledwiz_2", "channel": 7},
            "aux.1.green": {"device_id": "ledwiz_2", "channel": 8},
            "aux.1.blue": {"device_id": "ledwiz_2", "channel": 9},
        }
    )
    path.write_text(
        json.dumps({"channels": channels}, indent=2),
        encoding="utf-8",
    )
    return path


def _forbid_physical_commands(monkeypatch):
    calls = []

    async def unexpected_flash_port(*, port, intensity, duration_ms, controller_id):
        calls.append(
            {
                "controller_id": controller_id,
                "port": port,
                "intensity": intensity,
                "duration_ms": duration_ms,
            }
        )
        raise AssertionError("Blocked diagnostic pulse attempted a physical command")

    monkeypatch.setattr(BlinkyService, "flash_port", unexpected_flash_port)
    return calls


def _patch_manager(monkeypatch, *, available=True, active_game=False):
    manager = SimpleNamespace(
        is_available=available,
        executable_path=Path("W:/LEDBlinky/LEDBlinky.exe"),
        get_status=lambda: {
            "game_lighting_active": active_game,
            "current_game": "pacman" if active_game else None,
            "pending_selection": None,
        },
    )
    monkeypatch.setattr(
        proof_module.BlinkyProcessManager,
        "get_instance",
        classmethod(lambda cls: manager),
    )
    return manager


def _record_physical_commands(monkeypatch, *, failed_endpoints=None, cleanup_success=True):
    calls = []
    clear_calls = []
    failed = set(failed_endpoints or [])

    async def fake_flash_port(*, port, intensity, duration_ms, controller_id):
        calls.append(
            {
                "controller_id": controller_id,
                "port": port,
                "intensity": intensity,
                "duration_ms": duration_ms,
            }
        )
        success = (controller_id, port) not in failed
        return {"success": success, "message": "qualified test command" if success else "test failure"}

    async def fake_all_off(controller_ids):
        clear_calls.append(list(controller_ids))
        return {
            "success": cleanup_success,
            "message": "qualified test clear" if cleanup_success else "test cleanup failure",
        }

    monkeypatch.setattr(BlinkyService, "flash_port", fake_flash_port)
    monkeypatch.setattr(BlinkyService, "all_off", fake_all_off)
    return calls, clear_calls


def _forbid_proof_identifiers(monkeypatch):
    def unexpected_proof_identifier():
        raise AssertionError("Blocked diagnostic pulse attempted to create a proof identifier")

    monkeypatch.setattr(proof_module, "uuid4", unexpected_proof_identifier)


def _build_app(tmp_path: Path):
    app = FastAPI()
    drive_root = tmp_path / "drive"
    drive_root.mkdir()
    _write_channels(drive_root)
    app.state.drive_root = drive_root
    app.state.manifest = _manifest()
    app.state.backup_on_write = True
    app.state.dry_run_default = True
    app.include_router(led.router, prefix="/api/local/led")
    return app, drive_root


@pytest.mark.asyncio
async def test_dual_map_reproduces_scalar_resolution_but_blocks_the_pulse(monkeypatch, tmp_path):
    drive_root = tmp_path / "drive"
    drive_root.mkdir()
    _write_channels(drive_root, include_scalar_fossil=True)
    calls = _forbid_physical_commands(monkeypatch)
    _forbid_proof_identifiers(monkeypatch)

    service = LEDDiagnosticProofService(drive_root, _manifest())
    target = service.resolve_target("P2 Button 4")

    assert target.device_id == "1"
    assert target.channel == 14

    with pytest.raises(HTTPException) as exc:
        await service.pulse("P2 Button 4", duration_ms=800, intensity=24)

    assert exc.value.status_code == 409
    assert exc.value.detail == PULSE_BLOCK_DETAIL
    assert calls == []
    assert not (drive_root / ".aa" / "diagnostics").exists()


@pytest.mark.asyncio
async def test_rgb_only_map_blocks_an_unsuffixed_request(monkeypatch, tmp_path):
    drive_root = tmp_path / "drive"
    drive_root.mkdir()
    mapping_path = _write_channels(drive_root)
    calls = _forbid_physical_commands(monkeypatch)
    _forbid_proof_identifiers(monkeypatch)

    channels = json.loads(mapping_path.read_text(encoding="utf-8"))["channels"]
    assert "p2.button4" not in channels
    assert all(f"p2.button4.{component}" in channels for component in ("red", "green", "blue"))

    service = LEDDiagnosticProofService(drive_root, _manifest())
    with pytest.raises(HTTPException) as exc:
        await service.pulse("P2 Button 4")

    assert exc.value.status_code == 409
    assert exc.value.detail == PULSE_BLOCK_DETAIL
    assert calls == []
    assert not (drive_root / ".aa" / "diagnostics").exists()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("logical_button", "controller_id", "port"),
    [
        ("p1.button1.red", 1, 23),
        ("p2.button4.green", 2, 2),
        ("aux.1.blue", 3, 9),
    ],
)
async def test_direct_rgb_component_uses_its_mapped_controller(
    monkeypatch,
    tmp_path,
    logical_button,
    controller_id,
    port,
):
    drive_root = tmp_path / "drive"
    drive_root.mkdir()
    _write_channels(drive_root)
    _patch_manager(monkeypatch)
    calls, clear_calls = _record_physical_commands(monkeypatch)

    service = LEDDiagnosticProofService(drive_root, _manifest())
    result = await service.pulse(logical_button, duration_ms=800, intensity=24)

    endpoint = {"controller_id": controller_id, "port": port}
    assert result["status"] == "pulsed"
    assert result["controller_id"] == controller_id
    assert result["port"] == port
    assert result["attempted_endpoints"] == [endpoint]
    assert result["exercised_endpoints"] == [endpoint]
    assert calls == [
        {
            "controller_id": controller_id,
            "port": port,
            "intensity": 24,
            "duration_ms": 800,
        }
    ]
    assert clear_calls == []
    assert not (drive_root / ".aa" / "diagnostics").exists()


@pytest.mark.asyncio
async def test_failed_rgb_component_command_records_no_exercised_endpoint(monkeypatch, tmp_path):
    drive_root = tmp_path / "drive"
    drive_root.mkdir()
    _write_channels(drive_root)
    _patch_manager(monkeypatch)
    calls, _clear_calls = _record_physical_commands(
        monkeypatch,
        failed_endpoints={(2, 1)},
    )

    service = LEDDiagnosticProofService(drive_root, _manifest())
    result = await service.pulse("p2.button4.red")

    endpoint = {"controller_id": 2, "port": 1}
    assert result["status"] == "command_failed"
    assert result["command_success"] is False
    assert result["attempted_endpoints"] == [endpoint]
    assert result["exercised_endpoints"] == []
    assert calls[0]["controller_id"] == 2
    assert not (drive_root / ".aa" / "diagnostics").exists()


@pytest.mark.asyncio
async def test_rgb_component_rejects_missing_runtime_without_a_command(monkeypatch, tmp_path):
    drive_root = tmp_path / "drive"
    drive_root.mkdir()
    _write_channels(drive_root)
    _patch_manager(monkeypatch, available=False)
    calls = _forbid_physical_commands(monkeypatch)
    _forbid_proof_identifiers(monkeypatch)

    service = LEDDiagnosticProofService(drive_root, _manifest())
    with pytest.raises(HTTPException) as exc:
        await service.pulse("p2.button4.red")

    assert exc.value.status_code == 503
    assert calls == []
    assert not (drive_root / ".aa" / "diagnostics").exists()


@pytest.mark.asyncio
async def test_rgb_component_rejects_active_game_without_a_command(monkeypatch, tmp_path):
    drive_root = tmp_path / "drive"
    drive_root.mkdir()
    _write_channels(drive_root)
    _patch_manager(monkeypatch, active_game=True)
    calls = _forbid_physical_commands(monkeypatch)
    _forbid_proof_identifiers(monkeypatch)

    service = LEDDiagnosticProofService(drive_root, _manifest())
    with pytest.raises(HTTPException) as exc:
        await service.pulse("p2.button4.red")

    assert exc.value.status_code == 409
    assert "game lighting session is active" in str(exc.value.detail)
    assert calls == []
    assert not (drive_root / ".aa" / "diagnostics").exists()


@pytest.mark.asyncio
async def test_proof_pulse_rejects_unmapped_button(monkeypatch, tmp_path):
    drive_root = tmp_path / "drive"
    drive_root.mkdir()
    _write_channels(drive_root)
    calls = _forbid_physical_commands(monkeypatch)
    _forbid_proof_identifiers(monkeypatch)

    service = LEDDiagnosticProofService(drive_root, _manifest())
    with pytest.raises(HTTPException) as exc:
        await service.pulse("p9.button9")

    assert exc.value.status_code == 404
    assert calls == []
    assert not (drive_root / ".aa" / "diagnostics").exists()


def test_proof_result_records_jsonl_without_changing_mapping(tmp_path):
    drive_root = tmp_path / "drive"
    drive_root.mkdir()
    mapping_path = _write_channels(drive_root)
    before = mapping_path.read_text(encoding="utf-8")

    service = LEDDiagnosticProofService(drive_root, _manifest())
    result = service.record_result(
        proof_id="proof-1",
        logical_button="p2.button4",
        expected_label="P2 Button 4",
        device_id="ledwiz_1",
        channel=1,
        command_success=True,
        observed_result="not_lit",
        spoken_phrase="no",
    )

    assert result["status"] == "recorded"
    assert "loose LED wire" in result["message"]
    assert mapping_path.read_text(encoding="utf-8") == before

    log_path = drive_root / ".aa" / "diagnostics" / "ledblinky" / "led_proof_log.jsonl"
    record = json.loads(log_path.read_text(encoding="utf-8").splitlines()[-1])
    assert record["proof_id"] == "proof-1"
    assert record["logical_button"] == "p2.button4"
    assert record["observed_result"] == "not_lit"
    assert record["controller_id"] == 2
    assert record["port"] == 1
    assert record["channel"] == 1
    assert record["attempted_endpoints"] == [{"controller_id": 2, "port": 1}]
    assert record["exercised_endpoints"] == [{"controller_id": 2, "port": 1}]


def test_proof_history_filters_recent_records(tmp_path):
    drive_root = tmp_path / "drive"
    drive_root.mkdir()
    _write_channels(drive_root)
    service = LEDDiagnosticProofService(drive_root, _manifest())

    service.record_result(
        proof_id="proof-1",
        logical_button="p2.button4",
        expected_label="P2 Button 4 Red",
        device_id="ledwiz_1",
        channel=1,
        observed_result="lit",
        command_success=True,
    )
    service.record_result(
        proof_id="proof-2",
        logical_button="p1.button1",
        expected_label="P1 Button 1 Red",
        device_id="ledwiz_0",
        channel=23,
        observed_result="wrong_led",
        command_success=True,
    )
    service.record_result(
        proof_id="proof-3",
        logical_button="p2.button4",
        expected_label="P2 Button 4 Red",
        device_id="ledwiz_1",
        channel=1,
        observed_result="dim",
        command_success=True,
    )

    history = service.history(logical_button="p2.button4", limit=5)

    assert [record["proof_id"] for record in history["records"]] == ["proof-1", "proof-3"]
    assert history["log_path"] == ".aa/diagnostics/ledblinky/led_proof_log.jsonl"


def test_proof_pulse_route_is_blocked_without_creating_false_proof(monkeypatch, tmp_path):
    app, drive_root = _build_app(tmp_path)
    calls = _forbid_physical_commands(monkeypatch)
    _forbid_proof_identifiers(monkeypatch)
    client = TestClient(app)
    headers = {"x-device-id": "CAB-TEST", "x-panel": "led-blinky", "x-scope": "state"}

    pulse = client.post(
        "/api/local/led/diagnostics/proof/pulse",
        json={"logical_button": "p2.button4", "duration_ms": 100, "intensity": 12},
        headers=headers,
    )
    assert pulse.status_code == 409
    pulse_data = pulse.json()
    assert pulse_data == {"detail": PULSE_BLOCK_DETAIL}
    assert "proof_id" not in pulse_data
    assert "status" not in pulse_data
    assert calls == []
    assert not (drive_root / ".aa" / "diagnostics").exists()


def test_proof_pulse_route_returns_the_qualified_endpoint(monkeypatch, tmp_path):
    app, drive_root = _build_app(tmp_path)
    _patch_manager(monkeypatch)
    calls, clear_calls = _record_physical_commands(monkeypatch)
    client = TestClient(app)
    headers = {"x-device-id": "CAB-TEST", "x-panel": "led-blinky", "x-scope": "state"}

    pulse = client.post(
        "/api/local/led/diagnostics/proof/pulse",
        json={"logical_button": "p2.button4.red", "duration_ms": 100, "intensity": 12},
        headers=headers,
    )

    assert pulse.status_code == 200
    pulse_data = pulse.json()
    endpoint = {"controller_id": 2, "port": 1}
    assert pulse_data["status"] == "pulsed"
    assert pulse_data["controller_id"] == 2
    assert pulse_data["port"] == 1
    assert pulse_data["attempted_endpoints"] == [endpoint]
    assert pulse_data["exercised_endpoints"] == [endpoint]
    assert calls == [
        {"controller_id": 2, "port": 1, "intensity": 12, "duration_ms": 100}
    ]
    assert clear_calls == []
    assert not (drive_root / ".aa" / "diagnostics").exists()


def test_roll_call_enumerates_every_mapped_controller_and_port(monkeypatch, tmp_path):
    app, drive_root = _build_app(tmp_path)
    _patch_manager(monkeypatch)
    calls, clear_calls = _record_physical_commands(monkeypatch)
    client = TestClient(app)
    headers = {"x-device-id": "CAB-TEST", "x-panel": "led-blinky", "x-scope": "state"}

    response = client.post(
        "/api/local/led/diagnostics/roll-call",
        json={"max_channels": 2, "dwell_ms": 50, "intensity": 12},
        headers=headers,
    )

    expected_pairs = [(1, 1), (1, 2), (2, 1), (2, 2), (3, 1), (3, 2)]
    expected_endpoints = [
        {"controller_id": controller_id, "port": port}
        for controller_id, port in expected_pairs
    ]
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "complete"
    assert result["command_success"] is True
    assert result["controller_ids"] == [1, 2, 3]
    assert result["controllers_tested"] == 3
    assert result["ports_per_controller"] == 2
    assert result["channels_tested"] == 6
    assert result["attempted_endpoints"] == expected_endpoints
    assert result["exercised_endpoints"] == expected_endpoints
    assert result["cleanup"] == {
        "controller_ids": [1, 2, 3],
        "success": True,
        "message": "qualified test clear",
    }
    assert [
        (call["controller_id"], call["port"])
        for call in calls
    ] == expected_pairs
    assert all(event["controller_id"] is not None for event in result["events"])
    assert clear_calls == [[1, 2, 3]]
    assert not (drive_root / ".aa" / "diagnostics").exists()


def test_roll_call_does_not_claim_a_failed_endpoint_was_exercised(monkeypatch, tmp_path):
    app, _drive_root = _build_app(tmp_path)
    _patch_manager(monkeypatch)
    calls, clear_calls = _record_physical_commands(
        monkeypatch,
        failed_endpoints={(2, 2)},
    )
    client = TestClient(app)
    headers = {"x-device-id": "CAB-TEST", "x-panel": "led-blinky", "x-scope": "state"}

    response = client.post(
        "/api/local/led/diagnostics/roll-call",
        json={"max_channels": 2, "dwell_ms": 50, "intensity": 12},
        headers=headers,
    )

    result = response.json()
    assert response.status_code == 200
    assert result["status"] == "command_failed"
    assert result["command_success"] is False
    assert result["channels_tested"] == 6
    assert {"controller_id": 2, "port": 2} in result["attempted_endpoints"]
    assert {"controller_id": 2, "port": 2} not in result["exercised_endpoints"]
    assert len(calls) == 6
    assert clear_calls == [[1, 2, 3]]


def test_roll_call_does_not_report_complete_when_cleanup_fails(monkeypatch, tmp_path):
    app, _drive_root = _build_app(tmp_path)
    _patch_manager(monkeypatch)
    calls, clear_calls = _record_physical_commands(
        monkeypatch,
        cleanup_success=False,
    )
    client = TestClient(app)
    headers = {"x-device-id": "CAB-TEST", "x-panel": "led-blinky", "x-scope": "state"}

    response = client.post(
        "/api/local/led/diagnostics/roll-call",
        json={"max_channels": 2, "dwell_ms": 50, "intensity": 12},
        headers=headers,
    )

    result = response.json()
    assert response.status_code == 200
    assert result["status"] == "command_failed"
    assert result["command_success"] is False
    assert len(result["exercised_endpoints"]) == 6
    assert result["cleanup"] == {
        "controller_ids": [1, 2, 3],
        "success": False,
        "message": "test cleanup failure",
    }
    assert len(calls) == 6
    assert clear_calls == [[1, 2, 3]]


def test_roll_call_rejects_an_empty_controller_map_before_any_command(monkeypatch, tmp_path):
    app, drive_root = _build_app(tmp_path)
    monkeypatch.setattr(led, "_mapped_controller_ids", lambda _request: [])
    calls = _forbid_physical_commands(monkeypatch)
    client = TestClient(app)
    headers = {"x-device-id": "CAB-TEST", "x-panel": "led-blinky", "x-scope": "state"}

    response = client.post(
        "/api/local/led/diagnostics/roll-call",
        json={"max_channels": 2, "dwell_ms": 50, "intensity": 12},
        headers=headers,
    )

    assert response.status_code == 409
    assert "No mapped LED controllers" in response.json()["detail"]
    assert calls == []
    assert not (drive_root / ".aa" / "diagnostics").exists()


def test_proof_service_does_not_import_control_input_or_camera():
    service_text = Path("backend/services/led_diagnostic_proof_service.py").read_text(encoding="utf-8")
    forbidden = [
        "controller_shared",
        "chuck",
        "InputDetectionService",
        "controls.json",
        "camera",
        "current_sense",
    ]
    for token in forbidden:
        assert token not in service_text


def test_targeted_physical_paths_always_supply_a_controller_id():
    for function in (LEDDiagnosticProofService.pulse, led.run_led_roll_call):
        source = inspect.getsource(function)
        assert source.count("BlinkyService.flash_port(") == 1
        flash_arguments = source.split("BlinkyService.flash_port(", 1)[1].split(")", 1)[0]
        assert "controller_id=" in flash_arguments
