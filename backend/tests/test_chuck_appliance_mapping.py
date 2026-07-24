import json
import os
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.routers import chuck  # noqa: E402
from backend.services import chuck_appliance_mapping as appliance_mapping  # noqa: E402
from backend.services import chuck_transaction  # noqa: E402
from backend.services.mame_config_generator import (  # noqa: E402
    MAMEConfigError,
    _convert_captured_to_mame_joycode,
    generate_mame_config,
)


def _headers(scope: str = "state", mode: str = "chat") -> dict:
    return {
        "x-scope": scope,
        "x-panel": "controller-chuck",
        "x-turn-mode": mode,
    }


def _control(keycode: str, label: str) -> dict:
    return {
        "keycode": keycode,
        "label": label,
        "type": "joystick" if any(part in label.lower() for part in ("up", "down", "left", "right")) else "button",
    }


def _sample_controls() -> dict:
    mappings = {
        "p1.up": _control("DPAD_UP_JS0", "P1 Up"),
        "p1.down": _control("DPAD_DOWN_JS0", "P1 Down"),
        "p1.left": _control("DPAD_LEFT_JS0", "P1 Left"),
        "p1.right": _control("DPAD_RIGHT_JS0", "P1 Right"),
        "p1.start": _control("BTN_7_JS0", "P1 Start"),
        "p1.coin": _control("BTN_6_JS0", "P1 Coin"),
        "p1.button1": _control("BTN_0_JS0", "P1 Button 1"),
        "p1.button2": _control("BTN_1_JS0", "P1 Button 2"),
        "p1.button3": _control("BTN_2_JS0", "P1 Button 3"),
        "p1.button4": _control("BTN_3_JS0", "P1 Button 4"),
        "p2.up": _control("DPAD_UP_JS1", "P2 Up"),
        "p2.down": _control("DPAD_DOWN_JS1", "P2 Down"),
        "p2.left": _control("DPAD_LEFT_JS1", "P2 Left"),
        "p2.right": _control("DPAD_RIGHT_JS1", "P2 Right"),
        "p2.start": _control("BTN_7_JS1", "P2 Start"),
        "p2.coin": _control("BTN_6_JS1", "P2 Coin"),
        "p2.button1": _control("BTN_0_JS1", "P2 Button 1"),
        "p2.button2": _control("BTN_1_JS1", "P2 Button 2"),
        "p2.button3": _control("BTN_2_JS1", "P2 Button 3"),
        "p2.button4": _control("BTN_3_JS1", "P2 Button 4"),
    }
    return {
        "version": 2,
        "board": {"name": "Pacto/Paxco Tech 4000T encoder board"},
        "mappings": mappings,
    }


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _prepare_drive(tmp_path: Path, monkeypatch) -> Path:
    drive_root = tmp_path / "drive"
    _write(
        drive_root / "config" / "mappings" / "controls.json",
        json.dumps(_sample_controls(), indent=2),
    )
    _write(
        drive_root / "Emulators" / "MAME" / "cfg" / "default.cfg",
        '<mameconfig version="10"><system name="default" /></mameconfig>\n',
    )
    _write(
        drive_root / "Emulators" / "MAME Gamepad" / "cfg" / "default.cfg",
        '<mameconfig version="10"><system name="default" /></mameconfig>\n',
    )
    _write(
        drive_root / "Emulators" / "Sega Model 2" / "EMULATOR.INI",
        "[Input]\nXInput=0\n",
    )
    _write(
        drive_root / "Emulators" / "Super Model" / "Config" / "Supermodel.ini",
        'InputStart1 = "OLD"\n',
    )
    monkeypatch.setenv("AA_DRIVE_ROOT", str(drive_root))
    monkeypatch.setattr(
        appliance_mapping,
        "build_chuck_cabinet_snapshot",
        lambda _root: {
            "ready": True,
            "board": {"fingerprint": "fixture-pacto"},
            "mapping": {"sha256": "fixture-controls"},
            "topology": {"player_mode": "2p", "player_capacity": 2},
            "input_proof": {"status": "ready"},
            "blockers": [],
        },
    )
    return drive_root


def _client(drive_root: Path) -> TestClient:
    app = FastAPI()
    app.state.drive_root = drive_root
    app.state.manifest = {
        "sanctioned_paths": [
            "config",
            "Emulators",
            "Arcade Assistant",
            ".aa",
        ]
    }
    app.include_router(chuck.router, prefix="/api/local/chuck")
    return TestClient(app)


def test_strict_mame_renderer_uses_real_xinput_trigger_and_device_tokens():
    controls = {
        "encoder_mode": "xinput",
        "mappings": {
            "p1.button1": _control("XINPUT_0_A", "P1 Button 1"),
            "p1.button7": _control("XINPUT_0_LEFT_TRIGGER", "P1 Button 7"),
            "p1.button8": _control("XINPUT_0_RIGHT_TRIGGER", "P1 Button 8"),
        },
    }

    xml = generate_mame_config(
        controls,
        strict_captures=True,
        device_bindings=[{"device": "XInput Player 1", "controller": "JOYCODE_1"}],
    )

    assert 'device="XInput Player 1" controller="JOYCODE_1"' in xml
    assert "JOYCODE_1_BUTTON1" in xml
    assert "JOYCODE_1_SLIDER1_POS_SWITCH" in xml
    assert "JOYCODE_1_SLIDER2_POS_SWITCH" in xml


def test_strict_mame_renderer_refuses_unknown_capture_instead_of_guessing():
    with pytest.raises(MAMEConfigError, match="Unsupported captured input"):
        generate_mame_config(
            {
                "encoder_mode": "xinput",
                "mappings": {"p1.button1": _control("MYSTERY_INPUT", "P1 Button 1")},
            },
            strict_captures=True,
        )


def test_configure_all_preview_and_apply_render_installed_chuck_lanes(tmp_path, monkeypatch):
    drive_root = _prepare_drive(tmp_path, monkeypatch)
    client = _client(drive_root)

    preview = client.post(
        "/api/local/chuck/configure-all/preview",
        headers=_headers("state"),
        json={"user_profile_id": "dad"},
    )
    assert preview.status_code == 200
    preview_body = preview.json()
    assert preview_body["user_profile_id"] == "dad"
    assert preview_body["mapping_source"] == "controls_json"
    assert preview_body["summary"]["targets"] == 4
    assert preview_body["summary"]["ready"] == 3
    assert preview_body["summary"]["blocked"] == 0
    assert preview_body["summary"]["deferred_blocked"] == 1
    assert preview_body["can_apply"] is True
    assert preview_body["summary"]["not_installed"] == 0
    assert {lane["emulator"] for lane in preview_body["lanes"]} == {
        "mame",
        "mame_gamepad",
        "model2",
        "supermodel",
    }

    missing_confirmation = client.post(
        "/api/local/chuck/configure-all/apply",
        headers=_headers("config"),
        json={"user_profile_id": "dad"},
    )
    assert missing_confirmation.status_code == 409
    assert "Preview confirmation is required" in missing_confirmation.json()["detail"]

    applied = client.post(
        "/api/local/chuck/configure-all/apply",
        headers=_headers("config"),
        json={"user_profile_id": "dad", "preview_id": preview_body["preview_id"]},
    )
    assert applied.status_code == 200
    applied_body = applied.json()
    assert applied_body["status"] == "applied"
    lane_status = {lane["emulator"]: lane["status"] for lane in applied_body["lanes"]}
    assert lane_status["model2"] == "no_changes"
    assert lane_status["supermodel"] == "applied"

    mame_text = (drive_root / "Emulators" / "MAME" / "cfg" / "default.cfg").read_text(encoding="utf-8")
    model2_text = (drive_root / "Emulators" / "Sega Model 2" / "EMULATOR.INI").read_text(encoding="utf-8")
    supermodel_text = (drive_root / "Emulators" / "Super Model" / "Config" / "Supermodel.ini").read_text(encoding="utf-8")
    assert "P1_BUTTON1" not in mame_text
    assert "BEGIN CONTROLLER CHUCK GENERATED" not in model2_text
    assert "BEGIN CONTROLLER CHUCK GENERATED" in supermodel_text
    assert (drive_root / "Emulators" / "MAME" / "ctrlr" / "arcadeassistant_chuck.cfg").exists()


def test_configure_all_targets_none_uses_default_four_targets(tmp_path, monkeypatch):
    drive_root = _prepare_drive(tmp_path, monkeypatch)
    expected_targets = ["mame", "mame_gamepad", "model2", "supermodel"]

    preview = appliance_mapping.preview_configure_all(
        drive_root,
        user_profile_id="dad",
        targets=None,
    )

    assert preview["target_ids"] == expected_targets
    assert preview["summary"]["targets"] == 4
    assert [lane["emulator"] for lane in preview["lanes"]] == expected_targets

    assert preview["can_apply"] is True
    model2_lane = next(lane for lane in preview["lanes"] if lane["emulator"] == "model2")
    assert model2_lane["status"] == "blocked"
    assert model2_lane["deferred"] is True
    assert preview["summary"]["blocked"] == 0
    assert preview["summary"]["deferred_blocked"] == 1


def test_configure_all_route_targets_none_end_to_end(tmp_path, monkeypatch):
    drive_root = _prepare_drive(tmp_path, monkeypatch)
    client = _client(drive_root)
    expected_targets = ["mame", "mame_gamepad", "model2", "supermodel"]

    preview = client.post(
        "/api/local/chuck/configure-all/preview",
        headers=_headers("state"),
        json={"user_profile_id": "dad"},
    )
    assert preview.status_code == 200
    preview_body = preview.json()
    assert preview_body["target_ids"] == expected_targets

    applied = client.post(
        "/api/local/chuck/configure-all/apply",
        headers=_headers("config"),
        json={"user_profile_id": "dad", "preview_id": preview_body["preview_id"]},
    )
    assert applied.status_code == 200
    applied_body = applied.json()
    assert applied_body["status"] == "applied"
    assert {lane["emulator"] for lane in applied_body["lanes"]} == set(expected_targets)
    model2_result = next(lane for lane in applied_body["lanes"] if lane["emulator"] == "model2")
    assert model2_result["status"] == "no_changes"
    model2_text = (drive_root / "Emulators" / "Sega Model 2" / "EMULATOR.INI").read_text(encoding="utf-8")
    assert "BEGIN CONTROLLER CHUCK GENERATED" not in model2_text


def test_joy_binding_translates_winmm_dialect_for_native_lanes():
    cases = {
        "WINMM_0_BTN_7": ("p1.start", "JOY1_BUTTON8"),
        "WINMM_1_BTN_6": ("p2.coin", "JOY2_BUTTON7"),
        "WINMM_0_Z_POSITIVE": ("p1.button7", "JOY1_ZAXIS_POS"),
        "WINMM_0_Z_NEGATIVE": ("p1.button3", "JOY1_RZAXIS_POS"),
        "WINMM_0_X_NEGATIVE": ("p1.left", "JOY1_XAXIS_NEG"),
        "WINMM_0_X_POSITIVE": ("p1.right", "JOY1_XAXIS_POS"),
        "WINMM_1_Y_NEGATIVE": ("p2.up", "JOY2_YAXIS_NEG"),
        "WINMM_1_Y_POSITIVE": ("p2.down", "JOY2_YAXIS_POS"),
    }
    for keycode, (control_key, expected) in cases.items():
        assert appliance_mapping._joy_binding(control_key, {"keycode": keycode}) == expected


def test_joy_binding_translates_xinput_stick_directions():
    assert appliance_mapping._joy_binding("p1.up", {"keycode": "XINPUT_0_LEFT_STICK_UP"}) == "JOY1_YAXIS_NEG"
    assert appliance_mapping._joy_binding("p2.right", {"keycode": "XINPUT_1_LEFT_STICK_RIGHT"}) == "JOY2_XAXIS_POS"
    assert appliance_mapping._joy_binding("p1.button2", {"keycode": "XINPUT_0_RIGHT_STICK_DOWN"}) == "JOY1_RYAXIS_POS"


def test_joy_binding_still_refuses_unknown_winmm_capture():
    with pytest.raises(appliance_mapping.ChuckApplianceError, match="Unsupported captured input"):
        appliance_mapping._joy_binding("p1.button1", {"keycode": "WINMM_0_R_POSITIVE"})


def test_configure_all_rejects_wiz_owned_cemu_target(tmp_path, monkeypatch):
    drive_root = _prepare_drive(tmp_path, monkeypatch)
    client = _client(drive_root)

    response = client.post(
        "/api/local/chuck/configure-all/preview",
        headers=_headers("state"),
        json={"user_profile_id": "dad", "targets": ["cemu"]},
    )

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert "CEMU/Wii U is Wiz-owned" in detail
    assert "Route this request to Wiz" in detail


def test_controller_config_write_routes_reject_wiz_owned_cemu_target(tmp_path, monkeypatch):
    drive_root = _prepare_drive(tmp_path, monkeypatch)
    client = _client(drive_root)

    apply_response = client.post(
        "/api/local/chuck/controller-config-apply/cemu",
        headers=_headers("config"),
        json={"patch": {"P1_BUTTON1": "KEYCODE_A"}},
    )
    restore_response = client.post(
        "/api/local/chuck/controller-config-restore/cemu",
        headers=_headers("config"),
    )

    for response in (apply_response, restore_response):
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "forbidden_domain"
        assert "CEMU/Wii U is Wiz-owned" in body["reason"]
    assert not (drive_root / "Emulators" / "Cemu").exists()


def test_chuck_routes_fail_loud_when_drive_root_env_missing(tmp_path, monkeypatch):
    drive_root = _prepare_drive(tmp_path, monkeypatch)
    monkeypatch.delenv("AA_DRIVE_ROOT", raising=False)
    client = _client(drive_root)

    response = client.post(
        "/api/local/chuck/configure-all/preview",
        headers=_headers("state"),
        json={"user_profile_id": "dad"},
    )

    assert response.status_code == 500
    assert "AA_DRIVE_ROOT" in response.json()["detail"]


def test_drive_root_not_set_blocks_controller_config_routes(tmp_path, monkeypatch):
    drive_root = _prepare_drive(tmp_path, monkeypatch)
    monkeypatch.delenv("AA_DRIVE_ROOT", raising=False)
    client = _client(drive_root)

    preview = client.get(
        "/api/local/chuck/controller-config-preview/mame",
        headers=_headers("state"),
    )
    apply = client.post(
        "/api/local/chuck/controller-config-apply/mame",
        headers=_headers("config"),
        json={"patch": {"P1_BUTTON1": "KEYCODE_A"}},
    )
    restore = client.post(
        "/api/local/chuck/controller-config-restore/mame",
        headers=_headers("config"),
    )

    for response in (preview, apply, restore):
        assert response.status_code == 500
        assert "AA_DRIVE_ROOT" in response.json()["detail"]


def test_configure_all_audit_failure_rolls_back_and_blocks_success_state(tmp_path, monkeypatch):
    drive_root = _prepare_drive(tmp_path, monkeypatch)
    ctrlr_path = drive_root / "Emulators" / "MAME" / "ctrlr" / "arcadeassistant_chuck.cfg"
    ini_path = drive_root / "Emulators" / "MAME" / "mame.ini"
    preview = appliance_mapping.preview_configure_all(drive_root, user_profile_id="dad", targets=["mame"])

    def fail_audit(entry: dict, **_kwargs) -> None:
        raise RuntimeError("audit offline")

    monkeypatch.setattr(chuck_transaction.audit_log, "append_strict", fail_audit)

    try:
        appliance_mapping.apply_configure_all(
            drive_root,
            manifest={"sanctioned_paths": ["config", "Emulators", "Arcade Assistant", ".aa"]},
            user_profile_id="dad",
            preview_id=preview["preview_id"],
            targets=["mame"],
        )
        raise AssertionError("audit failure should fail the transaction")
    except appliance_mapping.ChuckApplianceError as exc:
        assert "rolled back" in str(exc)

    assert not ctrlr_path.exists()
    assert not ini_path.exists()


def test_configure_all_can_preview_and_apply_mame_first(tmp_path, monkeypatch):
    drive_root = _prepare_drive(tmp_path, monkeypatch)
    client = _client(drive_root)

    preview = client.post(
        "/api/local/chuck/configure-all/preview",
        headers=_headers("state"),
        json={"user_profile_id": "dad", "targets": ["mame"]},
    )
    assert preview.status_code == 200
    preview_body = preview.json()
    assert preview_body["target_ids"] == ["mame"]
    assert preview_body["summary"]["targets"] == 1
    assert [lane["emulator"] for lane in preview_body["lanes"]] == ["mame"]

    all_preview = client.post(
        "/api/local/chuck/configure-all/preview",
        headers=_headers("state"),
        json={"user_profile_id": "dad"},
    ).json()
    assert all_preview["preview_id"] != preview_body["preview_id"]

    wrong_scope = client.post(
        "/api/local/chuck/configure-all/apply",
        headers=_headers("config"),
        json={"user_profile_id": "dad", "preview_id": preview_body["preview_id"]},
    )
    assert wrong_scope.status_code == 409
    assert "does not match" in wrong_scope.json()["detail"]

    applied = client.post(
        "/api/local/chuck/configure-all/apply",
        headers=_headers("config"),
        json={"user_profile_id": "dad", "targets": ["mame"], "preview_id": preview_body["preview_id"]},
    )
    assert applied.status_code == 200
    apply_body = applied.json()
    assert apply_body["target_ids"] == ["mame"]
    assert apply_body["summary"]["targets"] == 1
    assert apply_body["summary"]["applied"] == 1

    mame_text = (drive_root / "Emulators" / "MAME" / "ctrlr" / "arcadeassistant_chuck.cfg").read_text(encoding="utf-8")
    mame_ini = (drive_root / "Emulators" / "MAME" / "mame.ini").read_text(encoding="utf-8")
    model2_text = (drive_root / "Emulators" / "Sega Model 2" / "EMULATOR.INI").read_text(encoding="utf-8")
    assert "P1_BUTTON1" in mame_text
    assert 'device="XInput Player 1" controller="JOYCODE_1"' in mame_text
    assert "ctrlr arcadeassistant_chuck" in mame_ini
    assert "BEGIN CONTROLLER CHUCK GENERATED" not in model2_text


def test_profile_game_override_is_saved_to_tendency_and_leaves_controls_json_unchanged(tmp_path, monkeypatch):
    drive_root = _prepare_drive(tmp_path, monkeypatch)
    client = _client(drive_root)
    controls_before = (drive_root / "config" / "mappings" / "controls.json").read_text(encoding="utf-8")
    game = {"game_id": "dkong", "title": "Donkey Kong", "platform": "Arcade MAME"}
    remaps = {"swap": ["p1.button1", "p1.button2"]}

    preview = client.post(
        "/api/local/chuck/overrides/preview",
        headers=_headers("state"),
        json={"user_profile_id": "dad", "game": game, "remaps": remaps, "reason": "reverse buttons"},
    )
    assert preview.status_code == 200
    preview_body = preview.json()
    assert preview_body["status"] == "preview_ready"
    assert preview_body["override"]["game"]["key"] == "id:dkong"

    applied = client.post(
        "/api/local/chuck/overrides/apply",
        headers=_headers("config"),
        json={
            "user_profile_id": "dad",
            "game": game,
            "remaps": remaps,
            "preview_id": preview_body["preview_id"],
            "reason": "reverse buttons",
        },
    )
    assert applied.status_code == 200
    body = applied.json()
    assert body["status"] == "applied"
    assert body["apply_result"]["mapping_source"] == "profile_game_override"

    controls_after = (drive_root / "config" / "mappings" / "controls.json").read_text(encoding="utf-8")
    assert controls_after == controls_before

    tendency_path = drive_root / "Arcade Assistant" / "profiles" / "dad" / "tendencies.json"
    tendency = json.loads(tendency_path.read_text(encoding="utf-8"))
    overrides = tendency["panels"]["controller_chuck"]["overrides"]
    assert len(overrides) == 1
    assert overrides[0]["game"]["title"] == "Donkey Kong"
    assert overrides[0]["remaps"] == [
        {"target": "p1.button1", "source": "p1.button2"},
        {"target": "p1.button2", "source": "p1.button1"},
    ]

    model2_text = (drive_root / "Emulators" / "Sega Model 2" / "EMULATOR.INI").read_text(encoding="utf-8")
    assert "BEGIN CONTROLLER CHUCK GENERATED" not in model2_text
    mame_text = (drive_root / "Emulators" / "MAME" / "ctrlr" / "arcadeassistant_chuck.cfg").read_text(encoding="utf-8")
    assert "JOYCODE_1_BUTTON2" in mame_text

    override_id = body["override"]["override_id"]
    missing_delete_preview = client.delete(
        f"/api/local/chuck/overrides/{override_id}?user_profile_id=dad",
        headers=_headers("config"),
    )
    assert missing_delete_preview.status_code == 409
    assert "preview confirmation" in missing_delete_preview.json()["detail"]

    delete_preview = client.post(
        f"/api/local/chuck/overrides/{override_id}/delete-preview?user_profile_id=dad",
        headers=_headers("state"),
    )
    assert delete_preview.status_code == 200
    assert delete_preview.json()["status"] == "preview_ready"

    removed = client.delete(
        f"/api/local/chuck/overrides/{override_id}?user_profile_id=dad"
        f"&preview_id={delete_preview.json()['preview_id']}",
        headers=_headers("config"),
    )
    assert removed.status_code == 200
    assert removed.json()["status"] == "removed"
    assert removed.json()["apply_result"]["transaction"]["readback_verified"] is True

    next_preview = client.post(
        "/api/local/chuck/configure-all/preview",
        headers=_headers("state"),
        json={"user_profile_id": "dad", "game": game},
    )
    assert next_preview.status_code == 200
    assert next_preview.json()["mapping_source"] == "controls_json"


def test_supermodel_maps_supported_digital_game_families_and_preserves_specialty_inputs(tmp_path, monkeypatch):
    drive_root = _prepare_drive(tmp_path, monkeypatch)
    path = drive_root / "Emulators" / "Super Model" / "Config" / "Supermodel.ini"
    path.write_text(
        'InputSteering = "JOY9_XAXIS"\nInputTrigger = "MOUSE1_LEFT_BUTTON"\n',
        encoding="utf-8",
    )

    preview = appliance_mapping.preview_configure_all(
        drive_root,
        user_profile_id="dad",
        targets=["supermodel"],
    )
    result = appliance_mapping.apply_configure_all(
        drive_root,
        manifest={"sanctioned_paths": ["config", "Emulators", "Arcade Assistant", ".aa"]},
        user_profile_id="dad",
        preview_id=preview["preview_id"],
        targets=["supermodel"],
    )

    assert result["status"] == "applied"
    written = path.read_text(encoding="utf-8")
    assert 'InputGuard = "JOY1_BUTTON1"' in written
    assert 'InputShift = "JOY1_BUTTON1"' in written
    assert 'InputShortPass = "JOY1_BUTTON1"' in written
    assert 'InputJump = "JOY1_BUTTON4"' in written
    assert 'InputShoot2 = "JOY2_BUTTON3"' in written
    assert 'InputSteering = "JOY9_XAXIS"' in written
    assert 'InputTrigger = "MOUSE1_LEFT_BUTTON"' in written


def test_override_preview_requires_fresh_or_explicit_game_context(tmp_path, monkeypatch):
    drive_root = _prepare_drive(tmp_path, monkeypatch)
    client = _client(drive_root)

    response = client.post(
        "/api/local/chuck/overrides/preview",
        headers=_headers("state"),
        json={"user_profile_id": "dad", "remaps": {"swap": ["p1.button1", "p1.button2"]}},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "needs_game"
    assert "No fresh current game context" in body["game_context"]["warning"]


def test_voice_mode_rejects_chuck_appliance_writes(tmp_path, monkeypatch):
    drive_root = _prepare_drive(tmp_path, monkeypatch)
    client = _client(drive_root)

    preview = client.post(
        "/api/local/chuck/configure-all/preview",
        headers=_headers("state", "voice"),
        json={"user_profile_id": "dad"},
    )
    assert preview.status_code == 200

    apply_response = client.post(
        "/api/local/chuck/configure-all/apply",
        headers=_headers("config", "voice"),
        json={"user_profile_id": "dad", "preview_id": preview.json()["preview_id"]},
    )
    assert apply_response.status_code == 403
    assert "Switch to chat" in apply_response.json()["detail"]

    delete_response = client.delete(
        "/api/local/chuck/overrides/chuckovr_missing?user_profile_id=dad",
        headers=_headers("config", "voice"),
    )
    assert delete_response.status_code == 403
    assert "Switch to chat" in delete_response.json()["detail"]


def test_winmm_trigger_axis_translates_to_mame_sliders():
    """The 360-family driver exposes both triggers as one shared Z axis via
    WinMM (LT positive, RT negative). Field truth from the golden cabinet,
    2026-07-24: MAME 0.256's own Tab > Input capture (persisted to
    cfg/missile.cfg) resolved the Z_NEGATIVE face as SLIDER1_NEG_SWITCH, so
    the pair maps SLIDER1/SLIDER2 with pressed direction NEG — not the
    SLIDER*_POS guesses that shipped first and left p1.button3 dead."""
    assert _convert_captured_to_mame_joycode(
        "WINMM_0_Z_NEGATIVE", "p1.button3", strict=True
    ) == "JOYCODE_1_SLIDER1_NEG_SWITCH"
    assert _convert_captured_to_mame_joycode(
        "WINMM_0_Z_POSITIVE", "p1.button7", strict=True
    ) == "JOYCODE_1_SLIDER2_NEG_SWITCH"
    assert _convert_captured_to_mame_joycode(
        "WINMM_1_Z_NEGATIVE", "p2.button8", strict=True
    ) == "JOYCODE_2_SLIDER1_NEG_SWITCH"
    assert _convert_captured_to_mame_joycode(
        "WINMM_1_Z_POSITIVE", "p2.button6", strict=True
    ) == "JOYCODE_2_SLIDER2_NEG_SWITCH"


def test_unknown_winmm_axis_still_fails_strict():
    """Only the verified Z-trigger pair is translated; any other WinMM axis
    vocabulary must keep failing loud instead of guessing a binding."""
    with pytest.raises(MAMEConfigError):
        _convert_captured_to_mame_joycode("WINMM_0_R_NEGATIVE", "p1.button5", strict=True)


def test_strict_render_skips_uncaptured_placeholder_rows():
    """Teach writes empty rows for every player slot, so a 2-player cabinet
    carries p3/p4 placeholders with no captured input. Strict render must skip
    them (the cabinet snapshot enforces active-mode completeness upstream)
    instead of refusing the whole lane — golden-cabinet finding 2026-07-22."""
    controls = {
        "encoder_mode": "xinput",
        "mappings": {
            "p1.button1": _control("XINPUT_0_A", "P1 Button 1"),
            "p3.coin": {"keycode": "", "label": "P3 Coin", "type": "button"},
            "p4.start": {"keycode": "", "label": "P4 Start", "type": "button"},
        },
    }

    xml = generate_mame_config(controls, strict_captures=True)

    assert "JOYCODE_1_BUTTON1" in xml
    assert "COIN3" not in xml
    assert "START4" not in xml


def test_render_mame_ini_claims_blank_ctrlr_slot_without_reading_next_line():
    """A value-less `ctrlr` line is a FREE slot. The old `\s+` separator
    crossed the newline and read the next option name ('mouse') as an
    operator-owned profile — golden-cabinet false refusal, 2026-07-22."""
    ini = (
        "ctrlrpath                 ctrlr\n"
        "ctrlr                     \n"
        "mouse                     0\n"
    )
    out = appliance_mapping._render_mame_ini(ini)
    assert "arcadeassistant_chuck" in out
    assert "mouse                     0" in out
    assert "arcadeassistant_chuck 0" not in out


def test_render_mame_ini_still_refuses_real_operator_profile():
    with pytest.raises(appliance_mapping.ChuckApplianceError):
        appliance_mapping._render_mame_ini("ctrlr xarcade\n")


def test_render_mame_ini_replaces_none_and_appends_when_absent():
    assert "ctrlr arcadeassistant_chuck" in appliance_mapping._render_mame_ini("ctrlr none\n")
    assert appliance_mapping._render_mame_ini("").strip() == "ctrlr arcadeassistant_chuck"


def test_render_mame_ini_claims_blank_ctrlr_slot_with_crlf_endings():
    """Windows inis use CRLF; the blank-slot claim must substitute in place
    instead of appending a duplicate line (live-cabinet finding #4)."""
    ini = "ctrlrpath                 ctrlr\r\nctrlr                     \r\nmouse                     0\r\n"
    out = appliance_mapping._render_mame_ini(ini)
    assert out.count("ctrlr arcadeassistant_chuck") == 1
    assert "\r\nmouse                     0\r\n" in out
    ctrlr_lines = [l for l in out.replace("\r\n", "\n").splitlines() if l.startswith("ctrlr ") and "ctrlrpath" not in l]
    assert ctrlr_lines == ["ctrlr arcadeassistant_chuck"]
