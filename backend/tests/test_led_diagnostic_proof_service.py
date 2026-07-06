import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import led
from backend.services import led_diagnostic_proof_service as proof_module
from backend.services.led_diagnostic_proof_service import LEDDiagnosticProofService


def _manifest():
    return {
        "sanctioned_paths": [
            "configs",
            "configs/ledblinky",
            "logs",
            "backups",
        ]
    }


def _write_channels(drive_root: Path) -> Path:
    path = drive_root / "configs" / "ledblinky" / "led_channels.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "channels": {
                    "p2.button4": {"device_id": "ledwiz_1", "channel": 14},
                    "p1.button1": {"device_id": "ledwiz_1", "channel": 1},
                }
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return path


def _fake_manager(*, available=True, active_game=False):
    return SimpleNamespace(
        is_available=available,
        executable_path=Path("W:/LEDBlinky/LEDBlinky.exe"),
        get_status=lambda: {
            "game_lighting_active": active_game,
            "current_game": "pacman" if active_game else None,
            "pending_selection": None,
        },
    )


def _patch_runtime(monkeypatch, *, available=True, active_game=False, calls=None):
    fake_manager = _fake_manager(available=available, active_game=active_game)
    monkeypatch.setattr(
        proof_module.BlinkyProcessManager,
        "get_instance",
        classmethod(lambda cls: fake_manager),
    )

    async def fake_flash_port(port, intensity=48, duration_ms=500):
        if calls is not None:
            calls.append({"port": port, "intensity": intensity, "duration_ms": duration_ms})
        return {"success": True, "message": "flashed"}

    monkeypatch.setattr(proof_module.BlinkyService, "flash_port", fake_flash_port)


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
async def test_proof_pulse_resolves_mapped_led_and_pulses_output(monkeypatch, tmp_path):
    drive_root = tmp_path / "drive"
    drive_root.mkdir()
    _write_channels(drive_root)
    calls = []
    _patch_runtime(monkeypatch, calls=calls)

    service = LEDDiagnosticProofService(drive_root, _manifest())
    result = await service.pulse("P2 Button 4", duration_ms=800, intensity=24)

    assert result["status"] == "pulsed"
    assert result["logical_button"] == "p2.button4"
    assert result["expected_label"] == "P2 Button 4"
    assert result["device_id"] == "ledwiz_1"
    assert result["channel"] == 14
    assert calls == [{"port": 14, "intensity": 24, "duration_ms": 800}]
    assert "Did it light" in result["prompt"]


@pytest.mark.asyncio
async def test_proof_pulse_rejects_unmapped_button(monkeypatch, tmp_path):
    drive_root = tmp_path / "drive"
    drive_root.mkdir()
    _write_channels(drive_root)
    _patch_runtime(monkeypatch)

    service = LEDDiagnosticProofService(drive_root, _manifest())
    with pytest.raises(Exception) as exc:
        await service.pulse("p9.button9")

    assert getattr(exc.value, "status_code", None) == 404


@pytest.mark.asyncio
async def test_proof_pulse_rejects_missing_runtime(monkeypatch, tmp_path):
    drive_root = tmp_path / "drive"
    drive_root.mkdir()
    _write_channels(drive_root)
    _patch_runtime(monkeypatch, available=False)

    service = LEDDiagnosticProofService(drive_root, _manifest())
    with pytest.raises(Exception) as exc:
        await service.pulse("p2.button4")

    assert getattr(exc.value, "status_code", None) == 503


@pytest.mark.asyncio
async def test_proof_pulse_rejects_active_game(monkeypatch, tmp_path):
    drive_root = tmp_path / "drive"
    drive_root.mkdir()
    _write_channels(drive_root)
    _patch_runtime(monkeypatch, active_game=True)

    service = LEDDiagnosticProofService(drive_root, _manifest())
    with pytest.raises(Exception) as exc:
        await service.pulse("p2.button4")

    assert getattr(exc.value, "status_code", None) == 409
    assert "game lighting session is active" in str(exc.value.detail)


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
        channel=14,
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
    assert record["channel"] == 14


def test_proof_history_filters_recent_records(tmp_path):
    drive_root = tmp_path / "drive"
    drive_root.mkdir()
    _write_channels(drive_root)
    service = LEDDiagnosticProofService(drive_root, _manifest())

    service.record_result(proof_id="proof-1", logical_button="p2.button4", observed_result="lit", command_success=True)
    service.record_result(proof_id="proof-2", logical_button="p1.button1", observed_result="wrong_led", command_success=True)
    service.record_result(proof_id="proof-3", logical_button="p2.button4", observed_result="dim", command_success=True)

    history = service.history(logical_button="p2.button4", limit=5)

    assert [record["proof_id"] for record in history["records"]] == ["proof-1", "proof-3"]
    assert history["log_path"] == ".aa/diagnostics/ledblinky/led_proof_log.jsonl"


def test_proof_routes_pulse_record_and_history(monkeypatch, tmp_path):
    app, drive_root = _build_app(tmp_path)
    calls = []
    _patch_runtime(monkeypatch, calls=calls)
    client = TestClient(app)
    headers = {"x-device-id": "CAB-TEST", "x-panel": "led-blinky", "x-scope": "state"}

    pulse = client.post(
        "/api/local/led/diagnostics/proof/pulse",
        json={"logical_button": "p2.button4", "duration_ms": 100, "intensity": 12},
        headers=headers,
    )
    assert pulse.status_code == 200
    pulse_data = pulse.json()
    assert pulse_data["channel"] == 14
    assert calls[0]["port"] == 14

    result = client.post(
        "/api/local/led/diagnostics/proof/result",
        json={
            "proof_id": pulse_data["proof_id"],
            "logical_button": "p2.button4",
            "expected_label": pulse_data["expected_label"],
            "device_id": pulse_data["device_id"],
            "channel": pulse_data["channel"],
            "command_success": True,
            "observed_result": "wrong_led",
            "spoken_phrase": "wrong button",
        },
        headers=headers,
    )
    assert result.status_code == 200
    assert "wrong LED lit" in result.json()["message"]

    history = client.get(
        "/api/local/led/diagnostics/proof/history?logical_button=p2.button4",
        headers=headers,
    )
    assert history.status_code == 200
    assert history.json()["records"][0]["observed_result"] == "wrong_led"

    assert (drive_root / ".aa" / "diagnostics" / "ledblinky" / "led_proof_log.jsonl").exists()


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
