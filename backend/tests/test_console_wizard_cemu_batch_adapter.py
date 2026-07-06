import hashlib
import json
from pathlib import Path

import backend.services.console_wizard_manager as manager_module
from backend.constants.sanctioned_paths import DEFAULT_SANCTIONED_PATHS
from backend.routers import console_wizard
from backend.services.console_wizard_manager import ConsoleWizardManager
from fastapi import FastAPI
from fastapi.testclient import TestClient


PROFILE_XML = """<?xml version="1.0" encoding="utf-8"?>
<controllerProfile name="Arcade P1">
  <type>Wii U GamePad</type>
  <api>XInput</api>
  <device>Arcade Encoder</device>
  <mappings>
    <button name="ButtonA">button_old</button>
  </mappings>
</controllerProfile>
"""


def _manifest() -> dict:
    return {
        "sanctioned_paths": list(
            dict.fromkeys(
                [
                    "config/mappings",
                    "configs/console_wizard",
                    "state",
                    "state/console_wizard",
                    "backups",
                    "logs",
                    *DEFAULT_SANCTIONED_PATHS,
                ]
            )
        )
    }


def _profile_path(root: Path) -> Path:
    return (
        root
        / "LaunchBox"
        / "Emulators"
        / "cemu_1.26.2"
        / "controllerProfiles"
        / "controller0.xml"
    )


def _write_profile(root: Path, text: str = PROFILE_XML) -> Path:
    path = _profile_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _write_yuzu_config(root: Path) -> Path:
    path = root / "LaunchBox" / "Emulators" / "yuzu" / "user" / "config" / "qt-config.ini"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("[Controls]\nplayer_0_button_a=old\n", encoding="utf-8")
    return path


def _write_redream_config(root: Path) -> Path:
    path = root / "LaunchBox" / "Emulators" / "redream.x86_64-windows-v1.5.0" / "redream.cfg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("profile0=\ninput0=\n", encoding="utf-8")
    return path


def _controls(button_value: str = "button_1") -> dict:
    return {"p1.button1": {"pin": button_value, "type": "button"}}


def _complete_controls() -> dict:
    controls = {}
    value = 1
    for player in (1, 2):
        for control in (
            "up",
            "down",
            "left",
            "right",
            "button1",
            "button2",
            "button3",
            "button4",
            "start",
            "coin",
        ):
            controls[f"p{player}.{control}"] = {"pin": f"button_{value}", "type": "button"}
            value += 1
    return controls


def _manager(root: Path) -> ConsoleWizardManager:
    return ConsoleWizardManager(root, _manifest())


def _client(root: Path) -> TestClient:
    app = FastAPI()
    app.state.drive_root = root
    app.state.manifest = _manifest()
    app.include_router(console_wizard.router, prefix="/api")
    return TestClient(app)


def _state_headers() -> dict:
    return {"x-scope": "state", "x-panel": "console-wizard"}


def _config_headers() -> dict:
    return {"x-scope": "config", "x-panel": "console-wizard"}


def _device() -> dict:
    return {
        "device_id": "device-1",
        "product": "8BitDo Ultimate Wireless Controller",
        "manufacturer": "8BitDo",
        "num_buttons": 10,
        "num_axes": 4,
        "num_hats": 1,
        "xinput": True,
    }


def _write_gamepad_preferences(root: Path) -> Path:
    path = root / ".aa" / "state" / "controller" / "gamepad_preferences.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "profile_id": "8bitdo_ultimate",
                "gamepad_name": "8BitDo Ultimate Wireless Controller",
                "mappings": {
                    "up": 12,
                    "down": 13,
                    "left": 14,
                    "right": 15,
                    "a": 1,
                    "b": 0,
                    "x": 3,
                    "y": 2,
                    "l": 4,
                    "r": 5,
                    "zl": 6,
                    "zr": 7,
                    "select": 8,
                    "start": 9,
                },
            }
        ),
        encoding="utf-8",
    )
    return path


def _cemu_base(manager: ConsoleWizardManager, mapping: dict) -> dict:
    return {
        "emulator": "cemu",
        "display_name": "Cemu",
        "lane_status": "live",
        "classification": "live",
        "config_format": "xml",
        "target_file": None,
        "operation": "skip",
        "has_changes": False,
        "current_hash": None,
        "intended_hash": manager._stable_hash(mapping),
        "backup_path": None,
        "validation": None,
    }


def _cemu_mapping(manager: ConsoleWizardManager, controls: dict | None = None) -> dict:
    return manager._build_mapping_for_emulator("cemu", controls or _controls())


def test_cemu_batch_preview_adapter_returns_ready_for_valid_profile(tmp_path):
    profile = _write_profile(tmp_path)
    manager = _manager(tmp_path)
    mapping = _cemu_mapping(manager)

    result = manager._build_auto_configure_cemu_entry(_cemu_base(manager, mapping), mapping)

    assert result["status"] == "ready"
    assert result["operation"] == "update"
    assert result["has_changes"] is True
    assert result["target_file"] == "LaunchBox/Emulators/cemu_1.26.2/controllerProfiles/controller0.xml"
    assert result["managed_files"] == [result["target_file"]]
    assert result["current_hash"] == hashlib.sha256(profile.read_bytes()).hexdigest()
    assert result["proposed_hash"]
    assert result["safety"]["uses_generic_writer"] is False
    assert result["safety"]["uses_generic_cascade"] is False


def test_cemu_batch_preview_adapter_returns_unchanged_when_profile_matches(tmp_path):
    _write_profile(tmp_path, PROFILE_XML.replace("button_old", "button_1"))
    manager = _manager(tmp_path)
    mapping = _cemu_mapping(manager)

    result = manager._build_auto_configure_cemu_entry(_cemu_base(manager, mapping), mapping)

    assert result["status"] == "unchanged"
    assert result["operation"] == "verify"
    assert result["has_changes"] is False


def test_cemu_batch_preview_adapter_reports_missing_controller0(tmp_path):
    manager = _manager(tmp_path)
    mapping = _cemu_mapping(manager)

    result = manager._build_auto_configure_cemu_entry(_cemu_base(manager, mapping), mapping)

    assert result["status"] == "missing"
    assert "controllerProfiles/controller0.xml" in result["reason"]


def test_cemu_batch_preview_adapter_blocks_malformed_profile_xml(tmp_path):
    _write_profile(tmp_path, "<controllerProfile><mappings>")
    manager = _manager(tmp_path)
    mapping = _cemu_mapping(manager)

    result = manager._build_auto_configure_cemu_entry(_cemu_base(manager, mapping), mapping)

    assert result["status"] == "blocked"
    assert result["service_status"] == "parse_error"
    assert _profile_path(tmp_path).read_text(encoding="utf-8") == "<controllerProfile><mappings>"


def test_cemu_batch_apply_adapter_creates_backup_and_uses_guarded_apply(tmp_path):
    profile = _write_profile(tmp_path)
    manager = _manager(tmp_path)
    mapping = _cemu_mapping(manager)
    entry = manager._build_auto_configure_cemu_entry(_cemu_base(manager, mapping), mapping)

    result = manager._apply_auto_configure_cemu_entry(entry, mapping)

    assert result["status"] == "applied"
    assert result["service_status"] == "applied"
    assert result["backup_path"].startswith(".aa/backups/cemu/controller_profile_xml/")
    assert result["backup_metadata_path"].startswith(".aa/backups/cemu/controller_profile_xml/")
    assert result["validation"]["status"] == "pass"
    assert result["safety"]["uses_generic_writer"] is False
    assert result["safety"]["uses_generic_cascade"] is False
    assert "<button name=\"ButtonA\">button_1</button>" in profile.read_text(encoding="utf-8")


def test_cemu_batch_apply_adapter_restores_after_write_completed_hash_failure(
    tmp_path, monkeypatch
):
    profile = _write_profile(tmp_path)
    original_text = profile.read_text(encoding="utf-8")
    manager = _manager(tmp_path)
    mapping = _cemu_mapping(manager)
    entry = manager._build_auto_configure_cemu_entry(_cemu_base(manager, mapping), mapping)

    def fake_apply(*args, **kwargs):
        bad_text = PROFILE_XML.replace("button_old", "button_bad")
        profile.write_text(bad_text, encoding="utf-8")
        return {
            "status": "post_apply_hash_mismatch",
            "apply_succeeded": True,
            "target_path": str(profile),
            "target_relative_path": "LaunchBox/Emulators/cemu_1.26.2/controllerProfiles/controller0.xml",
            "sha256_after": hashlib.sha256(bad_text.encode("utf-8")).hexdigest(),
            "warnings": [{"source": "test", "code": "forced", "reason": "forced mismatch"}],
            "safety": {},
        }

    monkeypatch.setattr(manager_module, "apply_cemu_controller_profile", fake_apply)

    result = manager._apply_auto_configure_cemu_entry(entry, mapping)

    assert result["status"] == "failed"
    assert result["service_status"] == "post_apply_hash_mismatch"
    assert result["rollback"]["status"] == "restored"
    assert profile.read_text(encoding="utf-8") == original_text


def test_redream_is_certified_after_cemu_certification(tmp_path):
    _write_profile(tmp_path)
    _write_redream_config(tmp_path)
    manager = _manager(tmp_path)

    preview = manager.preview_auto_configure_all(
        devices=[_device()],
        controls_override=_complete_controls(),
    )

    assert "cemu" in ConsoleWizardManager.AUTO_CONFIGURE_BATCH_CERTIFIED
    assert "redream" in ConsoleWizardManager.AUTO_CONFIGURE_BATCH_CERTIFIED
    assert preview["results"]["cemu"]["status"] == "ready"
    assert preview["results"]["redream"]["status"] == "ready"


def test_cemu_configure_all_route_applies_through_dedicated_adapter(tmp_path, monkeypatch):
    profile = _write_profile(tmp_path)
    _write_redream_config(tmp_path)
    _write_gamepad_preferences(tmp_path)
    monkeypatch.setattr("backend.services.device_scanner.scan_devices", lambda: [_device()])
    client = _client(tmp_path)

    preview_response = client.post(
        "/api/local/console_wizard/auto-configure-all",
        headers=_state_headers(),
        json={"dry_run": True},
    )
    assert preview_response.status_code == 200
    preview = preview_response.json()
    assert preview["results"]["cemu"]["status"] == "ready"
    assert preview["results"]["cemu"]["has_changes"] is True
    assert preview["results"]["redream"]["status"] == "ready"

    apply_response = client.post(
        "/api/local/console_wizard/auto-configure-all",
        headers=_config_headers(),
        json={
            "dry_run": False,
            "confirmation": ConsoleWizardManager.AUTO_CONFIGURE_APPLY_CONFIRMATION,
            "plan_fingerprint": preview["plan_fingerprint"],
        },
    )
    assert apply_response.status_code == 200
    applied = apply_response.json()
    result = applied["results"]["cemu"]

    assert result["status"] == "applied"
    assert result["service_status"] == "applied"
    assert result["backup_path"].startswith(".aa/backups/cemu/controller_profile_xml/")
    assert result["validation"]["status"] == "pass"
    assert result["safety"]["uses_generic_writer"] is False
    assert result["safety"]["uses_generic_cascade"] is False
    assert "<button name=\"ButtonA\">0</button>" in profile.read_text(encoding="utf-8")


def test_cemu_configure_all_route_reports_unchanged_when_profile_matches(
    tmp_path, monkeypatch
):
    _write_profile(tmp_path, PROFILE_XML.replace("button_old", "0"))
    _write_gamepad_preferences(tmp_path)
    monkeypatch.setattr("backend.services.device_scanner.scan_devices", lambda: [_device()])
    client = _client(tmp_path)

    response = client.post(
        "/api/local/console_wizard/auto-configure-all",
        headers=_state_headers(),
        json={"dry_run": True},
    )

    assert response.status_code == 200
    result = response.json()["results"]["cemu"]
    assert result["status"] == "unchanged"
    assert result["operation"] == "verify"
    assert result["has_changes"] is False


def test_cemu_configure_all_route_surfaces_readback_failure_and_rolls_back(
    tmp_path, monkeypatch
):
    profile = _write_profile(tmp_path)
    original_text = profile.read_text(encoding="utf-8")
    _write_gamepad_preferences(tmp_path)
    monkeypatch.setattr("backend.services.device_scanner.scan_devices", lambda: [_device()])
    client = _client(tmp_path)

    preview = client.post(
        "/api/local/console_wizard/auto-configure-all",
        headers=_state_headers(),
        json={"dry_run": True},
    ).json()

    def fake_apply(*args, **kwargs):
        bad_text = PROFILE_XML.replace("button_old", "button_bad")
        profile.write_text(bad_text, encoding="utf-8")
        return {
            "status": "post_apply_hash_mismatch",
            "apply_succeeded": True,
            "target_path": str(profile),
            "target_relative_path": "LaunchBox/Emulators/cemu_1.26.2/controllerProfiles/controller0.xml",
            "sha256_after": hashlib.sha256(bad_text.encode("utf-8")).hexdigest(),
            "warnings": [{"source": "test", "code": "forced", "reason": "forced mismatch"}],
            "safety": {},
        }

    monkeypatch.setattr(manager_module, "apply_cemu_controller_profile", fake_apply)

    response = client.post(
        "/api/local/console_wizard/auto-configure-all",
        headers=_config_headers(),
        json={
            "dry_run": False,
            "confirmation": ConsoleWizardManager.AUTO_CONFIGURE_APPLY_CONFIRMATION,
            "plan_fingerprint": preview["plan_fingerprint"],
        },
    )
    result = response.json()["results"]["cemu"]

    assert response.status_code == 200
    assert result["status"] == "failed"
    assert result["service_status"] == "post_apply_hash_mismatch"
    assert result["rollback"]["status"] == "restored"
    assert profile.read_text(encoding="utf-8") == original_text
