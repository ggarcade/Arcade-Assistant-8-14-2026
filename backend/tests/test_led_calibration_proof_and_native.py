import json

from backend.services.led_calibration_proof import LEDCalibrationProofService
from backend.services.led_native_integration import LEDNativeIntegrationService


def _write_mapping_files(drive_root):
    mapping = drive_root / "configs" / "ledblinky" / "led_channels.json"
    input_map = drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml"
    mapping.parent.mkdir(parents=True)
    input_map.parent.mkdir(parents=True)
    mapping.write_text(
        json.dumps({"channels": {"p1.button1.red": {"device_id": "ledwiz_0", "channel": 1}}}),
        encoding="utf-8",
    )
    input_map.write_text(
        '<LEDBlinkyInputMap><ledController type="0" id="1"><port number="1" /></ledController></LEDBlinkyInputMap>',
        encoding="utf-8",
    )
    return mapping


def test_calibration_proof_is_cabinet_and_mapping_bound(tmp_path):
    drive_root = tmp_path / "drive"
    mapping = _write_mapping_files(drive_root)
    boards = [{"unit": 1, "vid_pid": "FAFA:00F0", "serial_number": "cabinet-board"}]
    service = LEDCalibrationProofService(drive_root, "cabinet-a")

    assert service.status(boards)["status"] == "calibration_required"
    assert service.confirm(boards, observed=True)["ready"] is True
    assert service.status(boards)["ready"] is True
    assert LEDCalibrationProofService(drive_root, "cabinet-b").status(boards)["ready"] is False

    mapping.write_text(json.dumps({"channels": {}}), encoding="utf-8")
    changed = service.status(boards)
    assert changed["ready"] is False
    assert "changed after proof" in changed["next_action"]


def test_clone_cleared_state_requires_new_calibration_proof(tmp_path):
    drive_root = tmp_path / "drive"
    _write_mapping_files(drive_root)
    boards = [{"unit": 1, "vid_pid": "FAFA:00F0"}]
    service = LEDCalibrationProofService(drive_root, "cabinet-a")
    service.confirm(boards, observed=True)
    service.proof_path.unlink()

    assert service.status(boards)["status"] == "calibration_required"


def test_native_launchbox_integration_is_transactional(tmp_path):
    drive_root = tmp_path / "drive"
    settings = drive_root / "LaunchBox" / "Data" / "Settings.xml"
    executable = drive_root / "LEDBlinky" / "LEDBlinky.exe"
    settings.parent.mkdir(parents=True)
    executable.parent.mkdir(parents=True)
    executable.write_bytes(b"fixture")
    settings.write_text(
        "<Settings><EnableLedBlinky>false</EnableLedBlinky>"
        "<LedBlinkyPath />"
        "<LedBlinkyUseAdvanced>false</LedBlinkyUseAdvanced></Settings>",
        encoding="utf-8",
    )

    result = LEDNativeIntegrationService(drive_root).ensure_launchbox_integration()

    assert result["ready"] is True
    assert result["transaction"]["readback_verified"] is True
    assert result["transaction"]["audit_log_written"] is True
    assert result["transaction"]["backup_path"]
    assert "<EnableLedBlinky>true</EnableLedBlinky>" in settings.read_text(encoding="utf-8")
    assert str(executable) in settings.read_text(encoding="utf-8")
