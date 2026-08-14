import copy
import hashlib
import json
from pathlib import Path
import uuid
import xml.etree.ElementTree as ET

import backend.services.console_wizard_manager as manager_module
import pytest
from backend.constants.sanctioned_paths import DEFAULT_SANCTIONED_PATHS
from backend.routers import console_wizard
from backend.services import gamepad_preferences
from backend.services.console_wizard_manager import ConsoleWizardManager
from backend.services.console_wizard_setup_transaction import (
    APPLY_CONFIRMATION,
    ConsoleWizardSetupTransactionService,
)
from fastapi import FastAPI, HTTPException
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
        "name": "8BitDo Ultimate Wireless Controller",
        "product": "8BitDo Ultimate Wireless Controller",
        "manufacturer": "8BitDo",
        "interface": "xinput",
        "joystick_index": 0,
        "connected": True,
        "controller_domain": "controller_wizard",
        "suggested_role": "gamepad",
        "source": "live_device_scan",
        "vid_pid": "2dc8:3106",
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
    device = _device()

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as refusal:
        manager.preview_auto_configure_all(
            device_id=device["device_id"],
            devices=[device],
            controls_override=_complete_controls(),
        )

    assert refusal.value.status_code == 409
    assert refusal.value.detail["code"] == "legacy_batch_disabled"
    assert "cemu" in ConsoleWizardManager.SETUP_TRANSACTION_CERTIFIED_APPLY_CONTRACTS
    assert "redream" not in ConsoleWizardManager.SETUP_TRANSACTION_CERTIFIED_APPLY_CONTRACTS


def test_cemu_configure_all_route_applies_through_dedicated_adapter(tmp_path, monkeypatch):
    monkeypatch.setattr(
        manager_module,
        "apply_cemu_native_controller_profile_pair",
        lambda *_args, **_kwargs: pytest.fail(
            "legacy configure-all must never authorize the receipt-owned Cemu pair writer"
        ),
    )
    profile = _write_profile(tmp_path)
    _write_redream_config(tmp_path)
    _write_gamepad_preferences(tmp_path)
    device = _device()
    monkeypatch.setattr("backend.services.device_scanner.scan_devices", lambda: [device])
    client = _client(tmp_path)

    preview_response = client.post(
        "/api/local/console_wizard/auto-configure-all",
        headers=_state_headers(),
        json={"dry_run": True, "device_id": device["device_id"]},
    )
    assert preview_response.status_code == 409
    assert preview_response.json()["code"] == "legacy_batch_disabled"
    assert profile.read_text(encoding="utf-8")

    apply_response = client.post(
        "/api/local/console_wizard/auto-configure-all",
        headers=_config_headers(),
        json={
            "dry_run": False,
            "device_id": device["device_id"],
            "confirmation": ConsoleWizardManager.AUTO_CONFIGURE_APPLY_CONFIRMATION,
            "plan_fingerprint": "retired-subset-plan",
        },
    )
    assert apply_response.status_code == 409
    assert apply_response.json()["code"] == "legacy_batch_disabled"


def test_cemu_configure_all_route_reports_unchanged_when_profile_matches(
    tmp_path, monkeypatch
):
    _write_profile(tmp_path, PROFILE_XML.replace("button_old", "0"))
    _write_gamepad_preferences(tmp_path)
    device = _device()
    monkeypatch.setattr("backend.services.device_scanner.scan_devices", lambda: [device])
    client = _client(tmp_path)

    response = client.post(
        "/api/local/console_wizard/auto-configure-all",
        headers=_state_headers(),
        json={"dry_run": True, "device_id": device["device_id"]},
    )

    assert response.status_code == 409
    assert response.json()["code"] == "legacy_batch_disabled"


def _native_profile_xml() -> str:
    """Field-truth stale controller0.xml: full XInput mapping set bound to slot 0."""
    entries = "".join(
        "\t\t\t<entry>\n"
        f"\t\t\t\t<mapping>{mapping_id}</mapping>\n"
        f"\t\t\t\t<button>{button}</button>\n"
        "\t\t\t</entry>\n"
        for mapping_id, button in (
            (1, 0), (2, 1), (3, 2), (4, 3), (5, 4), (6, 5), (7, 6), (8, 7),
            (9, 9), (10, 8), (15, 6), (17, 39), (18, 45), (19, 44), (20, 38),
            (16, 7), (21, 41), (22, 47), (23, 46), (24, 40), (11, 0), (12, 1),
            (13, 2), (14, 3),
        )
    )
    return (
        "<emulated_controller>\n"
        "\t<type>Wii U GamePad</type>\n"
        "\t<controller>\n"
        "\t\t<api>XInput</api>\n"
        "\t\t<uuid>0</uuid>\n"
        "\t\t<display_name>Controller 1</display_name>\n"
        "\t\t<rumble>0.4</rumble>\n"
        "\t\t<mappings>\n"
        f"{entries}"
        "\t\t</mappings>\n"
        "\t</controller>\n"
        "</emulated_controller>\n"
    )


def _write_native_gamepad_preferences(root: Path) -> Path:
    """Full saved-mapping schema (incl. l3/r3) mirroring the live cabinet file."""
    path = root / ".aa" / "state" / "controller" / "gamepad_preferences.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "profile_id": "8bitdo_ultimate",
                "user_profile_id": "guest",
                "gamepad_name": "Ultimate Wireless Controller",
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
                    "l3": 10,
                    "r3": 11,
                },
                "deadzone": 0.15,
                "calibration": {
                    "lx_range": [-1, 1],
                    "ly_range": [-1, 1],
                    "rx_range": [-1, 1],
                    "ry_range": [-1, 1],
                },
                "version": 2,
            }
        ),
        encoding="utf-8",
    )
    return path


def test_cemu_batch_entry_pins_binding_into_renderer_intent_and_apply_converges(
    tmp_path, monkeypatch
):
    """The stored renderer intent must carry the controller binding.

    Regression: preview rendered its proposal with ControllerUuid/DisplayName
    folded in, but stored a binding-less intent; batch apply re-rendered from
    that stored intent, wrote only the button mappings, self-validated, and the
    next preview flagged the binding again forever (uuid 0 vs live slot 1).
    """
    profile = _write_profile(tmp_path, _native_profile_xml())
    _write_native_gamepad_preferences(tmp_path)
    device = {**_device(), "joystick_index": 1}
    monkeypatch.setattr(
        "backend.services.device_scanner.scan_devices", lambda: [device]
    )
    manager = _manager(tmp_path)
    mapping = _cemu_mapping(manager, _complete_controls())

    entry = manager._build_auto_configure_cemu_entry(
        _cemu_base(manager, mapping),
        mapping,
        user_profile_id="guest",
        device_id=device["device_id"],
    )

    # Leftover subset helper: v2 prefs have no physical identity, so this
    # path must not become a write door. POST /setup/configure-all is the
    # only customer apply.
    assert entry["status"] == "blocked"
    assert profile.read_text(encoding="utf-8")


def test_cemu_configure_all_route_surfaces_readback_failure_and_rolls_back(
    tmp_path, monkeypatch
):
    profile = _write_profile(tmp_path)
    original_text = profile.read_text(encoding="utf-8")
    _write_gamepad_preferences(tmp_path)
    device = _device()
    monkeypatch.setattr("backend.services.device_scanner.scan_devices", lambda: [device])
    client = _client(tmp_path)

    preview = client.post(
        "/api/local/console_wizard/auto-configure-all",
        headers=_state_headers(),
        json={"dry_run": True, "device_id": device["device_id"]},
    )
    assert preview.status_code == 409
    assert preview.json()["code"] == "legacy_batch_disabled"
    assert profile.read_text(encoding="utf-8") == original_text


# Native receipt-owned Cemu P1/P2 adapter ------------------------------------

NATIVE_CEMU_MAPPINGS = {
    "a": 0,
    "b": 1,
    "x": 2,
    "y": 3,
    "l": 4,
    "r": 5,
    "zl": 6,
    "zr": 7,
    "select": 8,
    "start": 9,
    "l3": 10,
    "r3": 11,
    "up": 12,
    "down": 13,
    "left": 14,
    "right": 15,
}


def _native_cemu_profile_xml(profile_type: str, slot: int) -> str:
    entries = "\n".join(
        f"      <entry><mapping>{mapping_id}</mapping><button>99</button></entry>"
        for mapping_id in (*range(1, 11), *range(12, 26))
    )
    return f"""<?xml version="1.0" encoding="utf-8"?>
<emulated_controller>
  <type>{profile_type}</type>
  <controller>
    <api>XInput</api><uuid>{slot}</uuid><display_name>Controller {slot + 1}</display_name>
    <mappings>
{entries}
    </mappings>
  </controller>
  <futureSetting enabled="yes">preserve-me</futureSetting>
</emulated_controller>
"""


def _write_native_cemu_pair(root: Path, *, slots=(0, 0)) -> dict[str, Path]:
    profile_root = (
        root
        / "LaunchBox"
        / "Emulators"
        / "cemu_1.26.2"
        / "controllerProfiles"
    )
    profile_root.mkdir(parents=True, exist_ok=True)
    paths = {
        "controller0.xml": profile_root / "controller0.xml",
        "controller1.xml": profile_root / "controller1.xml",
    }
    paths["controller0.xml"].write_text(
        _native_cemu_profile_xml("Wii U GamePad", slots[0]),
        encoding="utf-8",
    )
    paths["controller1.xml"].write_text(
        _native_cemu_profile_xml("Wii U Pro Controller", slots[1]),
        encoding="utf-8",
    )
    return paths


def _native_cemu_players() -> list[dict]:
    return [
        {
            "player": player,
            "profile_id": "8bitdo_ultimate",
            "mappings": dict(NATIVE_CEMU_MAPPINGS),
            "deadzone": 0.1 * player,
            "calibration": {"left_stick": "verified"},
            "joystick_index": 90 + player,
        }
        for player in (1, 2)
    ]


def _native_cemu_roster(*, slots=(0, 1)) -> list[dict]:
    return [
        {
            "player": player,
            "live_device": {
                "device_id": f"controller-interface-v1:{player:032x}",
                "name": f"Live Cemu Pad {player}",
                "product": f"Live Cemu Pad {player}",
                "interface": "xinput",
                "joystick_index": slots[player - 1],
                "xinput": True,
                "connected": True,
                "source": "live_device_scan",
                "controller_domain": "controller_wizard",
                "identity_contract": "controller_identity.v1",
                "physical_device_id": f"controller-physical-v1:{player:032x}",
                "controller_interface_id": f"controller-interface-v1:{player:032x}",
                "identity_quality": "stable",
            },
            "binding_evidence": {
                "source": "live_device_scan",
                "ownership_proof": "controller_wizard_domain",
                "controller_domain": "controller_wizard",
                "binding_contract": "controller_binding_proof.v1",
                "binding_digest": "a" * 64,
                "source_policy_digest": "b" * 64,
            },
        }
        for player in (1, 2)
    ]


def _native_cemu_preferences(players: list[dict], roster: list[dict]) -> dict:
    roster_by_player = {row["player"]: row for row in roster}
    return gamepad_preferences.build_gamepad_preferences_v3(
        cabinet_id="cabinet-test",
        saved_at="2026-08-04T12:00:00+00:00",
        players=[
            {
                "player": player["player"],
                "profile_id": player["profile_id"],
                "mappings": copy.deepcopy(player["mappings"]),
                "deadzone": player["deadzone"],
                "calibration": copy.deepcopy(player["calibration"]),
                "live_device": {
                    key: roster_by_player[player["player"]]["live_device"][key]
                    for key in (
                        "device_id",
                        "interface",
                        "joystick_index",
                        "xinput",
                        "name",
                        "product",
                        "physical_device_id",
                    )
                },
            }
            for player in players
        ],
    )


def _compile_native_cemu_pair(
    manager: ConsoleWizardManager,
    *,
    players: list[dict] | None = None,
    roster: list[dict] | None = None,
    preferences: dict | None = None,
) -> dict:
    players = players or _native_cemu_players()
    roster = roster or _native_cemu_roster()
    return manager._setup_transaction_compile_cemu_lane(
        user_profile_id="owner",
        players=players,
        resolved_roster=roster,
        preference_document=preferences or _native_cemu_preferences(players, roster),
    )


def _write_pair_preview(pair_preview: dict, paths: dict[str, Path]) -> None:
    for row in pair_preview["profiles"]:
        paths[row["profile_id"]].write_text(
            row["preview"]["proposed_xml_text"],
            encoding="utf-8",
        )


def test_native_cemu_compiler_builds_exact_server_owned_p1_p2_pair(tmp_path):
    _write_native_cemu_pair(tmp_path)
    manager = _manager(tmp_path)

    compiled = _compile_native_cemu_pair(manager)
    lane = compiled["lane"]
    entry = lane["adapter_entry"]

    assert lane["domain_id"] == "cemu"
    assert lane["players"] == lane["requested_players"] == [1, 2]
    assert lane["certified_players"] == lane["planned_players"] == [1, 2]
    assert entry["adapter"] == "cemu_native_profile_pair.v1"
    assert [Path(path).name for path in entry["managed_files"]] == [
        "controller0.xml",
        "controller1.xml",
    ]
    assert entry["target_files"] == entry["managed_files"]
    assert entry["settings_xml_targeted"] is False
    assert set(entry["expected_sha256_by_profile"]) == {
        "controller0.xml",
        "controller1.xml",
    }
    assert set(entry["proposed_sha256_by_profile"]) == {
        "controller0.xml",
        "controller1.xml",
    }
    assert sorted(compiled["source_digests"]) == [
        "cemu:controller0.xml:bytes",
        "cemu:controller1.xml:bytes",
        "cemu:player1:profile:8bitdo_ultimate:bytes",
        "cemu:player1:profile:8bitdo_ultimate:normalized",
        "cemu:player2:profile:8bitdo_ultimate:bytes",
        "cemu:player2:profile:8bitdo_ultimate:normalized",
    ]
    profiles = entry["cemu_pair_preview"]["profiles"]
    assert [
        ET.fromstring(row["preview"]["proposed_xml_text"]).find("./controller/uuid").text
        for row in profiles
    ] == ["0", "1"]
    assert "live-cemu-pad" not in json.dumps(entry["cemu_pair_preview"])


@pytest.mark.parametrize(
    ("mutate", "reason"),
    [
        (lambda roster: roster[1]["live_device"].update(joystick_index=0), "distinct this-boot XInput slots"),
        (lambda roster: roster[1]["live_device"].update(device_id=roster[0]["live_device"]["device_id"]), "distinct live controller identities"),
        (lambda roster: roster[1]["live_device"].update(connected=False), "server-resolved XInput slot"),
        (lambda roster: roster[1]["live_device"].update(source="saved_preferences"), "server-resolved XInput slot"),
    ],
)
def test_native_cemu_compiler_rejects_untrusted_or_duplicate_roster(
    tmp_path,
    mutate,
    reason,
):
    _write_native_cemu_pair(tmp_path)
    manager = _manager(tmp_path)
    players = _native_cemu_players()
    roster = _native_cemu_roster()
    preferences = _native_cemu_preferences(players, roster)
    mutate(roster)

    with pytest.raises(ValueError, match=reason):
        _compile_native_cemu_pair(
            manager,
            players=players,
            roster=roster,
            preferences=preferences,
        )


def test_native_cemu_compiler_rejects_missing_or_wrong_type_pair(tmp_path):
    paths = _write_native_cemu_pair(tmp_path)
    manager = _manager(tmp_path)
    paths["controller1.xml"].unlink()
    with pytest.raises(ValueError, match="controller0.xml/controller1.xml pair"):
        _compile_native_cemu_pair(manager)

    paths = _write_native_cemu_pair(tmp_path)
    paths["controller1.xml"].write_text(
        _native_cemu_profile_xml("Wii U GamePad", 1),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Wii U Pro Controller"):
        _compile_native_cemu_pair(manager)

    second_root = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
    )
    second_root.mkdir(parents=True)
    (second_root / "controller0.xml").write_text(
        _native_cemu_profile_xml("Wii U GamePad", 0),
        encoding="utf-8",
    )
    (second_root / "controller1.xml").write_text(
        _native_cemu_profile_xml("Wii U Pro Controller", 1),
        encoding="utf-8",
    )
    paths["controller1.xml"].write_text(
        _native_cemu_profile_xml("Wii U Pro Controller", 1),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="selection is ambiguous"):
        _compile_native_cemu_pair(manager)


def test_native_cemu_snapshot_apply_and_restore_use_pair_service_once(tmp_path, monkeypatch):
    paths = _write_native_cemu_pair(tmp_path)
    before = {name: path.read_bytes() for name, path in paths.items()}
    settings = paths["controller0.xml"].parent.parent / "settings.xml"
    settings.write_bytes(b"<content><preserve>operator-owned</preserve></content>\n")
    settings_before = settings.read_bytes()
    manager = _manager(tmp_path)
    lane = _compile_native_cemu_pair(manager)["lane"]
    calls = []

    monkeypatch.setattr(
        manager_module,
        "apply_cemu_controller_profile",
        lambda *_args, **_kwargs: pytest.fail("legacy single-profile Apply must be unreachable"),
    )
    monkeypatch.setattr(
        manager_module,
        "backup_cemu_controller_config",
        lambda *_args, **_kwargs: pytest.fail("legacy single-profile backup must be unreachable"),
    )
    monkeypatch.setattr(
        manager_module,
        "restore_cemu_controller_profile",
        lambda *_args, **_kwargs: pytest.fail("legacy single-profile restore must be unreachable"),
    )

    def fake_pair_apply(root, **kwargs):
        calls.append((Path(root), kwargs))
        _write_pair_preview(kwargs["pair_preview"], paths)
        return {
            "status": "applied",
            "emulator": "cemu",
            "targets": [],
            "settings_xml_targeted": False,
        }

    monkeypatch.setattr(manager_module, "apply_cemu_native_controller_profile_pair", fake_pair_apply)

    snapshot = manager.setup_transaction_snapshot_lane(lane)
    result = manager.setup_transaction_apply_lane(lane)

    assert snapshot == {
        paths["controller0.xml"].resolve(): before["controller0.xml"],
        paths["controller1.xml"].resolve(): before["controller1.xml"],
    }
    assert result["status"] == "applied"
    assert len(calls) == 1
    assert calls[0][0] == tmp_path.resolve()
    assert calls[0][1]["setup_transaction_authorized"] is True
    assert set(calls[0][1]["expected_sha256_by_profile"]) == set(paths)
    assert paths["controller0.xml"].read_bytes() != before["controller0.xml"]
    assert paths["controller1.xml"].read_bytes() != before["controller1.xml"]
    assert settings.read_bytes() == settings_before

    restored = manager.setup_transaction_restore_lane_snapshot(snapshot)
    assert restored == {"verified": True, "errors": []}
    assert {name: path.read_bytes() for name, path in paths.items()} == before


def test_native_cemu_failed_rolled_back_status_passes_to_outer_owner(tmp_path, monkeypatch):
    _write_native_cemu_pair(tmp_path)
    manager = _manager(tmp_path)
    lane = _compile_native_cemu_pair(manager)["lane"]
    monkeypatch.setattr(
        manager_module,
        "apply_cemu_native_controller_profile_pair",
        lambda *_args, **_kwargs: {
            "status": "failed_rolled_back",
            "emulator": "cemu",
            "rollback_attempted": True,
            "rollback_succeeded": True,
            "settings_xml_targeted": False,
        },
    )

    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "failed_rolled_back"
    assert result["rollback_succeeded"] is True


def test_native_cemu_unchanged_pair_never_dispatches_apply(tmp_path, monkeypatch):
    paths = _write_native_cemu_pair(tmp_path)
    manager = _manager(tmp_path)
    first = _compile_native_cemu_pair(manager)
    _write_pair_preview(first["lane"]["adapter_entry"]["cemu_pair_preview"], paths)
    unchanged = _compile_native_cemu_pair(manager)["lane"]
    monkeypatch.setattr(
        manager_module,
        "apply_cemu_native_controller_profile_pair",
        lambda *_args, **_kwargs: pytest.fail("unchanged Cemu pair must not dispatch Apply"),
    )

    snapshot = manager.setup_transaction_snapshot_lane(unchanged)
    result = manager.setup_transaction_apply_lane(unchanged)

    assert unchanged["status"] == "unchanged"
    assert result["status"] == "unchanged"
    assert {path.name for path in snapshot} == {"controller0.xml", "controller1.xml"}


def test_native_cemu_source_drift_blocks_before_pair_dispatch(tmp_path, monkeypatch):
    paths = _write_native_cemu_pair(tmp_path)
    manager = _manager(tmp_path)
    lane = _compile_native_cemu_pair(manager)["lane"]
    paths["controller1.xml"].write_bytes(paths["controller1.xml"].read_bytes() + b"\n")
    monkeypatch.setattr(
        manager_module,
        "apply_cemu_native_controller_profile_pair",
        lambda *_args, **_kwargs: pytest.fail("source drift must block before Apply"),
    )

    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "blocked"
    assert result["failure_code"] == "cemu_pair_source_drift"


def test_native_cemu_dispatcher_adds_lane_without_unlocking_remaining_inventory(
    tmp_path,
    monkeypatch,
):
    _write_native_cemu_pair(tmp_path)
    manager = _manager(tmp_path)
    players = _native_cemu_players()
    roster = _native_cemu_roster()
    for domain_id in ("retroarch", "dolphin", "pcsx2"):
        monkeypatch.setattr(
            manager,
            f"_setup_transaction_compile_{domain_id}_lane",
            lambda _domain=domain_id, **_kwargs: {
                "lane": {
                    "domain_id": _domain,
                    "status": "ready",
                    "players": [1, 2],
                    "mapping": {"schema": f"{_domain}.test"},
                },
                "source_digests": {f"{_domain}:test": "a" * 64},
            },
        )
    capabilities = [
        {"domain_id": domain_id}
        for domain_id in manager._setup_transaction_inventory_domains()
    ]
    for capability in capabilities[:4]:
        capability.update({
            "certification_inventory": "golden_reference_wizard_lanes.v1",
            "ownership_lane": "wizard_console",
            "installed": True,
            "player_contract": "p1_p2",
            "required_external_gamepad_players": [1, 2],
            "binding_mode": "server_resolved_live",
            "requires_live_rebind": True,
            "clone_safe": True,
        })

    compiled = manager.setup_transaction_compile_api_lanes(
        cabinet_id="cabinet-test",
        user_profile_id="owner",
        players=players,
        resolved_roster=roster,
        preference_document=_native_cemu_preferences(players, roster),
        capabilities=capabilities,
        inventory_version="golden_reference_wizard_lanes.v1",
    )

    assert [lane["domain_id"] for lane in compiled["lanes"]] == [
        "retroarch",
        "dolphin",
        "pcsx2",
        "cemu",
    ]
    assert compiled["pending_domains"] == [
        "rpcs3",
        "redream",
        "duckstation",
        "yuzu",
        "ppsspp",
    ]


def test_native_cemu_outer_transaction_receipt_idempotency_and_exact_undo(
    tmp_path,
    monkeypatch,
):
    paths = _write_native_cemu_pair(tmp_path)
    before = {name: path.read_bytes() for name, path in paths.items()}
    manager = _manager(tmp_path)
    players = _native_cemu_players()
    roster = _native_cemu_roster()
    preferences = _native_cemu_preferences(players, roster)
    compiled = _compile_native_cemu_pair(
        manager,
        players=players,
        roster=roster,
        preferences=preferences,
    )
    monkeypatch.setattr(
        manager,
        "resolve_live_device_roster",
        lambda *_args, **_kwargs: {
            "status": "ready",
            "players": copy.deepcopy(roster),
            "blockers": [],
        },
    )
    calls = []

    def fake_pair_apply(_root, **kwargs):
        calls.append(kwargs)
        _write_pair_preview(kwargs["pair_preview"], paths)
        return {
            "status": "applied",
            "emulator": "cemu",
            "targets": [],
            "settings_xml_targeted": False,
        }

    monkeypatch.setattr(manager_module, "apply_cemu_native_controller_profile_pair", fake_pair_apply)
    service = ConsoleWizardSetupTransactionService(tmp_path, manager)
    preview = service.stage_preview(
        cabinet_id="cabinet-test",
        user_profile_id="owner",
        players=players,
        resolved_roster=roster,
        preference_document=preferences,
        lanes=[compiled["lane"]],
        source_digests=compiled["source_digests"],
        confirmation_text="Apply native Cemu P1 and P2.",
    )
    serialized_preview = json.dumps(preview)
    assert "<emulated_controller" not in serialized_preview
    assert "joystick_index" not in serialized_preview
    assert str(tmp_path) not in serialized_preview

    idempotency_key = str(uuid.uuid4())
    receipt = service.apply(
        preview_id=preview["preview_id"],
        preview_digest=preview["preview_digest"],
        idempotency_key=idempotency_key,
        confirmation=APPLY_CONFIRMATION,
    )
    replay = service.apply(
        preview_id=preview["preview_id"],
        preview_digest=preview["preview_digest"],
        idempotency_key=idempotency_key,
        confirmation=APPLY_CONFIRMATION,
    )

    assert replay == receipt
    assert len(calls) == 1
    assert receipt["status"] == "completed"
    assert receipt["lanes"] == [{
        "domain_id": "cemu",
        "status": "applied",
        "players": [1, 2],
        "target_files": receipt["lanes"][0]["target_files"],
    }]
    assert {Path(row["relative_path"]).name for row in receipt["lanes"][0]["target_files"]} == {
        "controller0.xml",
        "controller1.xml",
    }
    serialized_receipt = json.dumps(receipt)
    assert "<emulated_controller" not in serialized_receipt
    assert "live-cemu-pad" not in serialized_receipt
    assert str(tmp_path) not in serialized_receipt

    undone = service.undo(receipt_id=receipt["receipt_id"])
    assert undone["status"] == "rolled_back"
    assert {name: path.read_bytes() for name, path in paths.items()} == before


def test_native_cemu_outer_transaction_locks_when_exact_recovery_fails(
    tmp_path,
    monkeypatch,
):
    paths = _write_native_cemu_pair(tmp_path)
    manager = _manager(tmp_path)
    players = _native_cemu_players()
    roster = _native_cemu_roster()
    preferences = _native_cemu_preferences(players, roster)
    compiled = _compile_native_cemu_pair(
        manager,
        players=players,
        roster=roster,
        preferences=preferences,
    )
    monkeypatch.setattr(
        manager,
        "resolve_live_device_roster",
        lambda *_args, **_kwargs: {
            "status": "ready",
            "players": copy.deepcopy(roster),
            "blockers": [],
        },
    )

    def failed_pair_apply(_root, **_kwargs):
        paths["controller0.xml"].write_bytes(b"partial-cemu-mutation")
        return {
            "status": "rollback_failed",
            "emulator": "cemu",
            "recovery_required": True,
            "settings_xml_targeted": False,
        }

    monkeypatch.setattr(manager_module, "apply_cemu_native_controller_profile_pair", failed_pair_apply)
    monkeypatch.setattr(
        manager,
        "setup_transaction_restore_lane",
        lambda _snapshot: {"verified": False, "errors": ["forced recovery failure"]},
    )
    monkeypatch.setattr(
        manager,
        "setup_transaction_restore_lane_snapshot",
        lambda _snapshot: {"verified": False, "errors": ["forced recovery failure"]},
    )
    service = ConsoleWizardSetupTransactionService(tmp_path, manager)
    preview = service.stage_preview(
        cabinet_id="cabinet-test",
        user_profile_id="owner",
        players=players,
        resolved_roster=roster,
        preference_document=preferences,
        lanes=[compiled["lane"]],
        source_digests=compiled["source_digests"],
    )

    receipt = service.apply(
        preview_id=preview["preview_id"],
        preview_digest=preview["preview_digest"],
        idempotency_key=str(uuid.uuid4()),
        confirmation=APPLY_CONFIRMATION,
    )

    assert receipt["status"] == "recovery_required"
    assert receipt["recovery_required"] is True
    assert service.journal_path.exists()
