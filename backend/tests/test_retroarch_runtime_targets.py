from __future__ import annotations

from pathlib import Path

import pytest

from backend.services import audit_log
from backend.services.console_wizard_manager import ConsoleWizardManager
from backend.services.retroarch_runtime_targets import RetroArchRuntimeTargetService


def _runtime_fixture(tmp_path: Path, *, missing_append: bool = False) -> tuple[Path, bytes, bytes]:
    executable_dir = (
        tmp_path / "LaunchBox" / "Emulators" / "RetroArch" / "RetroArch-Controller"
    )
    executable_dir.mkdir(parents=True)
    (executable_dir / "retroarch.exe").write_bytes(b"fixture")
    base_bytes = (
        b'video_fullscreen = "true"\r\n'
        b'input_player1_a_btn = "nul"\r\n'
        b'input_player1_joypad_index = "9"\r\n'
    )
    (executable_dir / "retroarch.cfg").write_bytes(base_bytes)
    (executable_dir / "overlays").mkdir()
    (executable_dir / "overlays" / "Atari-2600.cfg").write_text("overlays = 1\n")
    (executable_dir / "overlays" / "NEC-TurboGrafx-16.cfg").write_text("overlays = 1\n")

    state_dir = tmp_path / ".aa" / "state" / "wiz" / "canonical_configs"
    state_dir.mkdir(parents=True)
    if not missing_append:
        (state_dir / "atari_2600.cfg").write_text('input_overlay_enable = "true"\n')

    stale_atari = r"C:\donor\Arcade Assistant Local\.aa\state\wiz\canonical_configs\atari_2600.cfg"
    xml_text = f'''<?xml version="1.0" encoding="utf-8"?>\r
<LaunchBox>\r
  <!-- preserve-this-comment -->\r
  <Emulator><ID>wiz-retro</ID><Title>Retroarch-Controller</Title><ApplicationPath>Emulators\\RetroArch\\RetroArch-Controller\\retroarch.exe</ApplicationPath></Emulator>\r
  <EmulatorPlatform><Emulator>wiz-retro</Emulator><Platform>Atari 2600</Platform><Default>true</Default><CommandLine>-L "cores\\stella_libretro.dll" --appendconfig "{stale_atari}"</CommandLine></EmulatorPlatform>\r
  <EmulatorPlatform><Emulator>wiz-retro</Emulator><Platform>Nintendo Entertainment System</Platform><Default>true</Default><CommandLine>-L "cores\\nestopia_libretro.dll"</CommandLine></EmulatorPlatform>\r
</LaunchBox>\r
'''
    xml_path = tmp_path / "LaunchBox" / "Data" / "Emulators.xml"
    xml_path.parent.mkdir(parents=True)
    xml_bytes = xml_text.encode("utf-8")
    xml_path.write_bytes(xml_bytes)
    return executable_dir / "retroarch.cfg", base_bytes, xml_bytes


def _manager(tmp_path: Path) -> ConsoleWizardManager:
    return ConsoleWizardManager(
        tmp_path,
        {
            "sanctioned_paths": [
                ".aa",
                "config/mappings",
                "LaunchBox/Emulators/RetroArch",
            ]
        },
    )


def test_resolver_finds_launchbox_runtime_and_preserves_xml_layout(tmp_path: Path):
    _target, _base_bytes, xml_bytes = _runtime_fixture(tmp_path)
    service = RetroArchRuntimeTargetService(tmp_path)

    inspection = service.inspect()

    assert inspection["status"] == "ready"
    assert inspection["runtime_alignment_status"] == "repair_required"
    assert inspection["base_config_relative"] == (
        "LaunchBox/Emulators/RetroArch/RetroArch-Controller/retroarch.cfg"
    )
    assert len(inspection["repairs"]) == 1
    assert len(inspection["runtime_consumers"]) == 2
    rendered = service.rendered_payloads(inspection)[service.emulators_xml]
    assert b"preserve-this-comment" in rendered
    assert rendered.count(b"\r\n") == xml_bytes.count(b"\r\n")
    assert str(tmp_path / ".aa" / "state" / "wiz" / "canonical_configs") \
        .encode("utf-8") in rendered
    assert b"C:\\donor" not in rendered


def test_missing_known_append_config_is_generated_in_preview(tmp_path: Path):
    _runtime_fixture(tmp_path, missing_append=True)
    service = RetroArchRuntimeTargetService(tmp_path)

    inspection = service.inspect()

    generated = inspection["generated_append_configs"]
    assert inspection["status"] == "ready"
    assert len(generated) == 1
    assert generated[0]["relative_path"].endswith("atari_2600.cfg")
    assert 'input_overlay_enable = "true"' in generated[0]["content"]


def test_guided_apply_updates_runtime_target_and_launchbox_transaction(tmp_path: Path, monkeypatch):
    target, _base_bytes, _xml_bytes = _runtime_fixture(tmp_path)
    manager = _manager(tmp_path)
    monkeypatch.setattr(manager._retroarch_targets, "is_runtime_running", lambda: False)
    mapping = {"input_player1_a_btn": "0", "input_player1_b_btn": "1"}
    device = {
        "device_id": r"XINPUT\JOYSTICK_0\CONTROLLER_(8BITDO)",
        "joystick_index": 0,
        "interface": "xinput",
        "identity_contract": "controller_identity.v1",
        "physical_device_id": f"controller-physical-v1:{0:032x}",
    }

    preview = manager.preview_retroarch_runtime_config(mapping, device=device)
    result = manager.apply_retroarch_runtime_config(
        mapping,
        device=device,
        preview_fingerprint=preview["preview_fingerprint"],
        operator_id="pytest",
    )

    assert result["status"] == "applied"
    assert result["target_file"].endswith("RetroArch-Controller/retroarch.cfg")
    text = target.read_text(encoding="utf-8")
    assert 'input_player1_a_btn = "0"' in text
    assert 'input_player1_b_btn = "1"' in text
    assert 'input_player1_joypad_index = "0"' not in text
    assert 'video_fullscreen = "true"' in text
    assert manager._retroarch_targets.inspect()["runtime_alignment_status"] == "aligned"
    assert result["validation"]["status"] == "pass"
    assert result["backup_paths"]


def test_strict_audit_failure_rolls_back_every_runtime_file(tmp_path: Path, monkeypatch):
    target, base_bytes, xml_bytes = _runtime_fixture(tmp_path, missing_append=True)
    manager = _manager(tmp_path)
    monkeypatch.setattr(manager._retroarch_targets, "is_runtime_running", lambda: False)
    monkeypatch.setattr(audit_log, "append_strict", lambda *args, **kwargs: (_ for _ in ()).throw(OSError("audit disk full")))
    mapping = {"input_player1_a_btn": "0"}
    device = {
        "device_id": "pad",
        "joystick_index": 0,
        "interface": "xinput",
        "identity_contract": "controller_identity.v1",
        "physical_device_id": f"controller-physical-v1:{0:032x}",
    }
    preview = manager.preview_retroarch_runtime_config(mapping, device=device)

    with pytest.raises(RuntimeError, match="original files restored=True"):
        manager.apply_retroarch_runtime_config(
            mapping,
            device=device,
            preview_fingerprint=preview["preview_fingerprint"],
        )

    assert target.read_bytes() == base_bytes
    assert (tmp_path / "LaunchBox" / "Data" / "Emulators.xml").read_bytes() == xml_bytes
    assert not (tmp_path / ".aa" / "state" / "wiz" / "canonical_configs" / "atari_2600.cfg").exists()


def test_preview_refuses_missing_physical_slot(tmp_path: Path, monkeypatch):
    _runtime_fixture(tmp_path)
    manager = _manager(tmp_path)
    monkeypatch.setattr(manager._retroarch_targets, "is_runtime_running", lambda: False)

    with pytest.raises(ValueError, match="physical controller identity"):
        manager.preview_retroarch_runtime_config(
            {"input_player1_a_btn": "0"},
            device={"device_id": "saved-gamepad-preferences"},
        )


def test_auto_configure_uses_same_runtime_target_and_physical_slot(tmp_path: Path, monkeypatch):
    target, _base_bytes, _xml_bytes = _runtime_fixture(tmp_path)
    manager = _manager(tmp_path)
    monkeypatch.setattr(manager._retroarch_targets, "is_runtime_running", lambda: False)
    controls = {
        "p1.up": {"pin": "h0up"},
        "p1.down": {"pin": "h0down"},
        "p1.left": {"pin": "h0left"},
        "p1.right": {"pin": "h0right"},
        "p1.button1": {"pin": "0"},
    }
    device = {
        "device_id": r"XINPUT\JOYSTICK_1\PAD",
        "joystick_index": 1,
        "identity_contract": "controller_identity.v1",
        "physical_device_id": f"controller-physical-v1:{1:032x}",
    }
    domain = {
        "id": "retroarch",
        "display_name": "RetroArch",
        "classification": "live",
        "config_format": "cfg",
        "capability": {"lane_status": "live", "config_path": None},
    }

    entry = manager._build_auto_configure_plan_entry(
        domain,
        controls,
        device=device,
    )
    expected_mapping = manager._retroarch_mapping_for_device(
        manager._build_mapping_for_emulator("retroarch", controls),
        device,
    )

    assert entry["status"] == "ready"
    assert entry["target_file"] == manager._relative_or_none(target)
    assert entry["runtime_alignment_status"] == "repair_required"
    assert entry["intended_hash"] == manager._stable_hash(expected_mapping)
    assert "input_player1_joypad_index" not in expected_mapping
