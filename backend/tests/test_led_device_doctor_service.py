import json
from pathlib import Path

import pytest

from backend.services.led_device_doctor_service import (
    LEDDeviceDoctorError,
    LEDDeviceDoctorService,
    LEDWizBoard,
)


def _make_ledblinky_root(tmp_path: Path, *, override: str = "", no_leds: str = "0") -> Path:
    ledblinky = tmp_path / "LEDBlinky"
    ledblinky.mkdir(parents=True)
    (ledblinky / "LEDBlinky.exe").write_text("stub", encoding="utf-8")
    (ledblinky / "Settings.ini").write_text(
        "\n".join(
            [
                "[General]",
                "PreserveMe=1",
                "",
                "[OtherSettings]",
                f"LEDControllersOverride={override}",
                f"NoLEDs={no_leds}",
                "DetectJoysticks=1",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (ledblinky / "LEDBlinky.log").write_text(
        "[06/03/2026 11:09:37] No LED Controllers Detected\n",
        encoding="utf-8",
    )
    return ledblinky


def _board(source: str = "hid") -> LEDWizBoard:
    return LEDWizBoard(
        unit=1,
        vendor_id=0xFAFA,
        product_id=0x00F0,
        manufacturer="GGG",
        product="LED-Wiz",
        path="HID\\VID_FAFA&PID_00F0",
        source=source,
    )


def _patch_detected_board(monkeypatch):
    async def hid_boards(self):
        return [_board("hid")]

    async def direct_boards(self):
        return [_board("direct")]

    async def pnp_boards(self):
        return []

    monkeypatch.setattr(LEDDeviceDoctorService, "_detect_hid_boards", hid_boards)
    monkeypatch.setattr(LEDDeviceDoctorService, "_detect_direct_boards", direct_boards)
    monkeypatch.setattr(LEDDeviceDoctorService, "_detect_pnp_boards", pnp_boards)
    monkeypatch.setattr(LEDDeviceDoctorService, "_find_ledblinky_processes", lambda self: [])
    monkeypatch.setattr(LEDDeviceDoctorService, "_registry_install_locations", lambda self: [])
    monkeypatch.delenv("SystemDrive", raising=False)
    monkeypatch.setattr(
        LEDDeviceDoctorService,
        "_shim_snapshot",
        lambda self: {
            "shim_status": "unavailable",
            "daemon_exists": False,
            "daemon_path": str(self.led_engine_dir / "ledwiz_daemon.exe"),
        },
    )
    monkeypatch.setattr(
        LEDDeviceDoctorService,
        "_manager_snapshot",
        lambda self: {
            "initialized": False,
            "game_lighting_active": False,
            "current_game": None,
            "pending_selection": None,
        },
    )


@pytest.mark.asyncio
async def test_device_doctor_reports_ledwiz_and_ledblinky_mismatch(monkeypatch, tmp_path):
    _make_ledblinky_root(tmp_path)
    _patch_detected_board(monkeypatch)

    service = LEDDeviceDoctorService(tmp_path)
    status = await service.status()

    assert status["status"] == "needs_repair"
    assert status["repair_available"] is True
    assert status["detected_boards"][0]["vid_pid"] == "FAFA:00F0"
    assert status["commercial_ledblinky"]["recent_log_no_controller"] is True
    assert status["settings"]["led_controllers_override"] == ""
    assert "Click Repair LEDBlinky Detection" in status["next_action"]


@pytest.mark.asyncio
async def test_device_doctor_repair_backs_up_settings_and_logs(monkeypatch, tmp_path):
    ledblinky = _make_ledblinky_root(tmp_path, override="", no_leds="1")
    _patch_detected_board(monkeypatch)

    async def skip_build(self):
        return {"status": "manual_required", "message": "compiler unavailable"}

    async def restart(self):
        return {"status": "ok"}

    async def cli(self, args, *, timeout):
        return {"success": True, "args": list(args), "message": "OK"}

    monkeypatch.setattr(LEDDeviceDoctorService, "_ensure_shim_daemon", skip_build)
    monkeypatch.setattr(LEDDeviceDoctorService, "_restart_ledblinky", restart)
    monkeypatch.setattr(LEDDeviceDoctorService, "_run_ledblinky_cli", cli)

    service = LEDDeviceDoctorService(tmp_path)
    result = await service.repair()

    settings = (ledblinky / "Settings.ini").read_text(encoding="utf-8")
    assert result["status"] == "repaired"
    assert "LEDControllersOverride=" in settings
    assert "LEDControllersOverride=LW" not in settings
    assert "NoLEDs=0" in settings
    assert "PreserveMe=1" in settings

    backup_path = Path(result["backup_path"])
    assert backup_path.exists()
    assert backup_path.parent == tmp_path / ".aa" / "backups" / "ledblinky" / "settings"
    assert "LEDControllersOverride=" in backup_path.read_text(encoding="utf-8")

    change_log = tmp_path / ".aa" / "logs" / "changes.jsonl"
    records = [json.loads(line) for line in change_log.read_text(encoding="utf-8").splitlines()]
    assert records[-1]["action"] == "device_doctor_repair"
    assert records[-1]["success"] is True


@pytest.mark.asyncio
async def test_device_doctor_repair_refuses_active_game(monkeypatch, tmp_path):
    _make_ledblinky_root(tmp_path)
    _patch_detected_board(monkeypatch)
    monkeypatch.setattr(
        LEDDeviceDoctorService,
        "_manager_snapshot",
        lambda self: {
            "initialized": True,
            "game_lighting_active": True,
            "current_game": "pacman",
            "pending_selection": None,
        },
    )

    service = LEDDeviceDoctorService(tmp_path)
    with pytest.raises(LEDDeviceDoctorError) as error:
        await service.repair()

    assert error.value.code == "repair_not_available"
    assert "game lighting session is active" in error.value.message


@pytest.mark.asyncio
async def test_device_doctor_warns_about_bounded_alternate_install_without_adopting_it(
    monkeypatch,
    tmp_path,
):
    canonical = _make_ledblinky_root(tmp_path)
    (canonical / "LEDBlinky.log").write_text("", encoding="utf-8")
    _patch_detected_board(monkeypatch)

    system_drive = tmp_path / "system-drive"
    alternate = system_drive / "LEDBlinky"
    alternate.mkdir(parents=True)
    alternate_exe = alternate / "LEDBlinky.exe"
    alternate_exe.write_text("alternate", encoding="utf-8")
    monkeypatch.setenv("SystemDrive", str(system_drive))

    service = LEDDeviceDoctorService(tmp_path)
    status = await service.status()

    assert status["status"] == "warning"
    assert status["commercial_ledblinky"]["executable_path"] == str(
        canonical / "LEDBlinky.exe"
    )
    assert status["install_discovery"]["canonical"]["path"] == str(
        canonical / "LEDBlinky.exe"
    )
    assert status["alternate_installations"] == [
        {
            "path": str(alternate_exe),
            "root": str(alternate),
            "sources": ["system_drive"],
            "exists": True,
            "running": False,
            "processes": [],
            "canonical": False,
        }
    ]
    assert "W:\\LEDBlinky remains canonical" in status["install_warnings"][0]
    assert alternate_exe.read_text(encoding="utf-8") == "alternate"


@pytest.mark.asyncio
async def test_device_doctor_blocks_foreign_running_install_and_reports_all_sources(
    monkeypatch,
    tmp_path,
):
    canonical = _make_ledblinky_root(tmp_path)
    (canonical / "LEDBlinky.log").write_text("", encoding="utf-8")
    _patch_detected_board(monkeypatch)

    system_drive = tmp_path / "system-drive"
    system_alternate = system_drive / "LEDBlinky"
    system_alternate.mkdir(parents=True)
    (system_alternate / "LEDBlinky.exe").write_text("system", encoding="utf-8")
    monkeypatch.setenv("SystemDrive", str(system_drive))

    registry_alternate = tmp_path / "registry-install"
    registry_alternate.mkdir()
    (registry_alternate / "LEDBlinky.exe").write_text("registry", encoding="utf-8")
    monkeypatch.setattr(
        LEDDeviceDoctorService,
        "_registry_install_locations",
        lambda self: [str(registry_alternate)],
    )

    running_alternate = tmp_path / "running-install"
    running_alternate.mkdir()
    running_exe = running_alternate / "LEDBlinky.exe"
    running_exe.write_text("running", encoding="utf-8")
    foreign = {"pid": 999, "path": str(running_exe)}
    monkeypatch.setattr(
        LEDDeviceDoctorService,
        "_find_ledblinky_processes",
        lambda self: [foreign],
    )

    service = LEDDeviceDoctorService(tmp_path)
    status = await service.status()

    assert status["status"] == "blocked"
    assert status["severity"] == "error"
    assert status["repair_available"] is False
    assert any("foreign LEDBlinky.exe process" in item for item in status["repair_blockers"])
    assert status["process"]["running"] is False
    assert status["process"]["processes"] == []
    assert status["process"]["foreign_running"] is True
    assert status["process"]["foreign_processes"] == [foreign]
    assert status["process"]["all_processes"] == [foreign]

    alternates = {record["path"]: record for record in status["alternate_installations"]}
    assert alternates[str(system_alternate / "LEDBlinky.exe")]["sources"] == [
        "system_drive"
    ]
    assert alternates[str(registry_alternate / "LEDBlinky.exe")]["sources"] == [
        "registry_install_location"
    ]
    assert alternates[str(running_exe)]["sources"] == ["running_process"]
    assert alternates[str(running_exe)]["running"] is True
    assert status["install_discovery"]["canonical"]["path"] == str(
        canonical / "LEDBlinky.exe"
    )
    assert running_exe.read_text(encoding="utf-8") == "running"


def test_device_doctor_service_does_not_import_chuck_or_inputs():
    root = Path(__file__).resolve().parents[1]
    service_text = (root / "services" / "led_device_doctor_service.py").read_text(encoding="utf-8")
    forbidden = [
        "controller_shared",
        "chuck",
        "InputDetectionService",
        "controls.json",
        "captured_input",
    ]
    for token in forbidden:
        assert token not in service_text
