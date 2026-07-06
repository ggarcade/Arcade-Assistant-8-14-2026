import json
import os
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.routers import chuck  # noqa: E402
from backend.services import chuck_appliance_mapping as appliance_mapping  # noqa: E402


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
    assert preview_body["summary"]["ready"] == 4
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
    apply_body = applied.json()
    assert apply_body["summary"]["applied"] == 4
    assert apply_body["summary"]["skipped"] == 0
    assert apply_body["summary"]["failed"] == 0

    mame_text = (drive_root / "Emulators" / "MAME" / "cfg" / "default.cfg").read_text(encoding="utf-8")
    model2_text = (drive_root / "Emulators" / "Sega Model 2" / "EMULATOR.INI").read_text(encoding="utf-8")
    supermodel_text = (drive_root / "Emulators" / "Super Model" / "Config" / "Supermodel.ini").read_text(encoding="utf-8")
    assert "P1_BUTTON1" in mame_text
    assert "BEGIN CONTROLLER CHUCK GENERATED" in model2_text
    assert 'InputP1Button1 = "JOY1_BUTTON1"' in model2_text
    assert "BEGIN CONTROLLER CHUCK GENERATED" in supermodel_text
    assert 'InputGuard = "JOY1_BUTTON1"' in supermodel_text
    assert list((drive_root / ".aa" / "backups").glob("*/*default.cfg"))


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

    applied = appliance_mapping.apply_configure_all(
        drive_root,
        manifest={"sanctioned_paths": ["config", "Emulators", "Arcade Assistant", ".aa"]},
        user_profile_id="dad",
        preview_id=preview["preview_id"],
        targets=None,
    )

    assert applied["status"] == "applied"
    assert applied["target_ids"] == expected_targets
    assert applied["summary"]["applied"] == 4
    assert applied["summary"]["failed"] == 0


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
    assert applied_body["target_ids"] == expected_targets
    assert applied_body["summary"]["applied"] == 4
    assert applied_body["summary"]["failed"] == 0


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


def test_configure_all_readback_failure_restores_original_and_reports_backup(tmp_path, monkeypatch):
    drive_root = _prepare_drive(tmp_path, monkeypatch)
    target_path = drive_root / "Emulators" / "MAME" / "cfg" / "default.cfg"
    original = target_path.read_text(encoding="utf-8")
    preview = appliance_mapping.preview_configure_all(drive_root, user_profile_id="dad", targets=["mame"])

    def write_corrupt_readback(path: Path, text: str) -> None:
        path.write_text("corrupt readback", encoding="utf-8")

    monkeypatch.setattr(appliance_mapping, "_atomic_write_text", write_corrupt_readback)

    result = appliance_mapping.apply_configure_all(
        drive_root,
        manifest={"sanctioned_paths": ["config", "Emulators", "Arcade Assistant", ".aa"]},
        user_profile_id="dad",
        preview_id=preview["preview_id"],
        targets=["mame"],
    )

    lane = result["lanes"][0]
    assert result["status"] == "partial"
    assert result["summary"]["failed"] == 1
    assert result["summary"]["rolled_back"] == 1
    assert lane["status"] == "failed"
    assert lane["backup_path"]
    assert lane["rollback_status"] == "restored"
    assert target_path.read_text(encoding="utf-8") == original


def test_configure_all_rollback_continues_when_one_restore_fails(tmp_path, monkeypatch):
    drive_root = _prepare_drive(tmp_path, monkeypatch)
    mame_path = drive_root / "Emulators" / "MAME" / "cfg" / "default.cfg"
    model2_path = drive_root / "Emulators" / "Sega Model 2" / "EMULATOR.INI"
    mame_original = mame_path.read_text(encoding="utf-8")
    model2_original = model2_path.read_text(encoding="utf-8")
    preview = appliance_mapping.preview_configure_all(
        drive_root,
        user_profile_id="dad",
        targets=["mame", "model2"],
    )

    def fail_audit(entry: dict) -> None:
        raise RuntimeError("audit offline")

    original_restore = appliance_mapping.restore_from_backup
    restored_targets = []

    def fail_mame_restore_once(backup_path: Path, target_path: Path) -> bool:
        restored_targets.append(target_path.name)
        if target_path.name == "default.cfg":
            raise OSError("simulated restore failure")
        return original_restore(backup_path, target_path)

    monkeypatch.setattr(appliance_mapping.audit_log, "append_strict", fail_audit)
    monkeypatch.setattr(appliance_mapping, "restore_from_backup", fail_mame_restore_once)

    result = appliance_mapping.apply_configure_all(
        drive_root,
        manifest={"sanctioned_paths": ["config", "Emulators", "Arcade Assistant", ".aa"]},
        user_profile_id="dad",
        preview_id=preview["preview_id"],
        targets=["mame", "model2"],
    )

    assert result["status"] == "failed"
    assert result["summary"]["rollback_failed"] == 1
    assert result["summary"]["rollback_complete"] is False
    assert "default.cfg" in restored_targets
    assert "EMULATOR.INI" in restored_targets
    assert mame_path.read_text(encoding="utf-8") != mame_original
    assert model2_path.read_text(encoding="utf-8") == model2_original


def test_configure_all_audit_failure_rolls_back_and_blocks_success_state(tmp_path, monkeypatch):
    drive_root = _prepare_drive(tmp_path, monkeypatch)
    target_path = drive_root / "Emulators" / "MAME" / "cfg" / "default.cfg"
    original = target_path.read_text(encoding="utf-8")
    preview = appliance_mapping.preview_configure_all(drive_root, user_profile_id="dad", targets=["mame"])

    def fail_audit(entry: dict) -> None:
        raise RuntimeError("audit offline")

    monkeypatch.setattr(appliance_mapping.audit_log, "append_strict", fail_audit)

    result = appliance_mapping.apply_configure_all(
        drive_root,
        manifest={"sanctioned_paths": ["config", "Emulators", "Arcade Assistant", ".aa"]},
        user_profile_id="dad",
        preview_id=preview["preview_id"],
        targets=["mame"],
    )

    lane = result["lanes"][0]
    assert result["status"] == "failed"
    assert result["audit_log_written"] is False
    assert "audit offline" in result["audit_error"]
    assert result["summary"]["audit_failed"] == 1
    assert result["summary"]["rolled_back"] == 1
    assert lane["status"] == "rolled_back"
    assert lane["backup_path"]
    assert lane["rollback_status"] == "restored"
    assert target_path.read_text(encoding="utf-8") == original

    tendency_path = drive_root / "Arcade Assistant" / "profiles" / "dad" / "tendencies.json"
    if tendency_path.exists():
        tendency = json.loads(tendency_path.read_text(encoding="utf-8"))
        panel = tendency.get("panels", {}).get("controller_chuck", {})
        assert "last_configure_all" not in panel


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
    assert "Preview confirmation is required" in wrong_scope.json()["detail"]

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

    mame_text = (drive_root / "Emulators" / "MAME" / "cfg" / "default.cfg").read_text(encoding="utf-8")
    model2_text = (drive_root / "Emulators" / "Sega Model 2" / "EMULATOR.INI").read_text(encoding="utf-8")
    assert "P1_BUTTON1" in mame_text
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
    assert 'InputP1Button1 = "JOY1_BUTTON2"' in model2_text

    removed = client.delete(
        f"/api/local/chuck/overrides/{body['override']['override_id']}?user_profile_id=dad",
        headers=_headers("config"),
    )
    assert removed.status_code == 200
    assert removed.json()["status"] == "removed"

    next_preview = client.post(
        "/api/local/chuck/configure-all/preview",
        headers=_headers("state"),
        json={"user_profile_id": "dad", "game": game},
    )
    assert next_preview.status_code == 200
    assert next_preview.json()["mapping_source"] == "controls_json"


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
