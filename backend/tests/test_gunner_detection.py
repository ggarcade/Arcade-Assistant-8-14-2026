import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.services.gunner_detection import scan_gunner_devices


class FakeDetector:
    def __init__(self, devices):
        self._devices = devices

    def get_devices(self):
        return self._devices


def test_retro_shooter_vid_pid_maps_p1_to_p4():
    scan = scan_gunner_devices(FakeDetector([
        {"id": "rs-p1", "name": "Retro Shooter Receiver", "vendor": "Retro Shooter", "vid": "0x0483", "pid": "0x5750"},
        {"id": "rs-p2", "name": "Retro Shooter Receiver", "vendor": "Retro Shooter", "vid": "0x0483", "pid": "0x5751"},
        {"id": "rs-p3", "name": "Retro Shooter Receiver", "vendor": "Retro Shooter", "vid": "0x1A86", "pid": "0x5752"},
        {"id": "rs-p4", "name": "Retro Shooter Receiver", "vendor": "Retro Shooter", "vid": "0x1A86", "pid": "0x5753"},
    ]))

    players = [device["player"] for device in scan["devices"]]
    assert players == ["P1", "P2", "P3", "P4"]
    assert scan["retro_shooter_detected"] is True
    assert scan["retro_shooter_match_count"] == 4
    assert all(device["recommended"] is True for device in scan["devices"])


def test_secondary_gun_families_are_recognized_but_not_recommended():
    scan = scan_gunner_devices(FakeDetector([
        {"id": "sinden", "name": "Sinden Light Gun", "vendor": "Sinden", "vid": "0x16C0", "pid": "0x0F38"},
        {"id": "aimtrak", "name": "AimTrak", "vendor": "Ultimarc", "vid": "0xD209", "pid": "0x1601"},
        {"id": "gun4ir", "name": "Gun4IR", "vendor": "DIY Gun4IR", "vid": "0x2341", "pid": "0x8036"},
    ]))

    families = [device["device_family"] for device in scan["devices"]]
    assert families == ["sinden", "aimtrak", "gun4ir"]
    assert scan["retro_shooter_detected"] is False
    assert all(device["recommended"] is False for device in scan["devices"])


def test_unknown_device_keeps_response_compatible():
    scan = scan_gunner_devices(FakeDetector([
        {"name": "Unknown HID", "vendor": "Other", "connected": True},
    ]))

    assert scan["count"] == 1
    assert scan["devices"][0]["id"] == "gun-1"
    assert scan["devices"][0]["device_family"] == "unknown"
    assert scan["devices"][0]["connected"] is True
    assert "devices" in scan
    assert "mock_mode" in scan
