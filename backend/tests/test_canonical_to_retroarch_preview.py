import ast
import copy
import json
from pathlib import Path

import pytest

from backend.services import canonical_to_retroarch_preview
from backend.services.canonical_to_retroarch_preview import (
    translate_canonical_to_retroarch_preview,
)
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS
from backend.services.console_wizard_manager import ConsoleWizardManager
from backend.services.gamepad_detector import get_profile_details
from backend.services.retroarch_config_generator import (
    RetroArchValidationError,
    build_retroarch_player_mapping,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_DIR = REPO_ROOT / "docs" / "examples" / "canonical_gamepad_mapping_v1"

FIXTURE_NAMES = [
    "xbox_360_detected_usb.json",
    "apex_manual_alias_unknown_usb.json",
    "ps4_unknown_usb.json",
    "switch_pro_hat_dpad.json",
    "missing_transport_identity.json",
    "missing_mappings_minimal.json",
]


def _fixture(name):
    return json.loads((FIXTURE_DIR / name).read_text(encoding="utf-8"))


def _warning_text(result):
    return "\n".join(result["warnings"])


def _native_runtime_fixture(tmp_path: Path, *, driver: str = "xinput") -> tuple[Path, bytes]:
    executable_dir = (
        tmp_path / "LaunchBox" / "Emulators" / "RetroArch" / "RetroArch-Controller"
    )
    executable_dir.mkdir(parents=True)
    (executable_dir / "retroarch.exe").write_bytes(b"fixture")
    original = (
        b"\xef\xbb\xbf"
        b'video_fullscreen = "true"\r\n'
        + f'input_joypad_driver = "{driver}"\r\n'.encode("utf-8")
        + b'input_a_btn = "91"\r\n'
        + b'input_player1_a_btn = "90"\r\n'
        + b'input_player1_a_btn = "89"\r\n'
        + b'input_player2_a_btn = "88"\r\n'
        + b'input_player2_a_axis = "+9"\r\n'
    )
    target = executable_dir / "retroarch.cfg"
    target.write_bytes(original)

    emulators_xml = tmp_path / "LaunchBox" / "Data" / "Emulators.xml"
    emulators_xml.parent.mkdir(parents=True)
    emulators_xml.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<LaunchBox>
  <Emulator>
    <ID>wiz-retro</ID>
    <Title>Retroarch-Controller</Title>
    <ApplicationPath>Emulators\\RetroArch\\RetroArch-Controller\\retroarch.exe</ApplicationPath>
  </Emulator>
</LaunchBox>
""",
        encoding="utf-8",
    )
    return target, original


def _native_manager(tmp_path: Path, monkeypatch) -> ConsoleWizardManager:
    manager = ConsoleWizardManager(
        tmp_path,
        {
            "sanctioned_paths": [
                ".aa",
                "config/mappings",
                "LaunchBox/Emulators/RetroArch",
            ]
        },
    )
    monkeypatch.setattr(manager._retroarch_targets, "is_runtime_running", lambda: False)
    monkeypatch.setattr(
        manager,
        "_domain_for_preview",
        lambda _domain_id: {
            "id": "retroarch",
            "display_name": "RetroArch",
            "classification": "live",
            "config_format": "cfg",
            "capability": {"lane_status": "live", "config_path": None},
        },
    )
    return manager


def _native_players() -> list[dict]:
    return [
        {
            "player": 1,
            "profile_id": "8bitdo_ultimate",
            "mappings": {"a": 12, "zl": "axis-6-pos"},
            "deadzone": 0.11,
            "calibration": {"left_stick": "centered"},
            "joystick_index": 99,
        },
        {
            "player": 2,
            "profile_id": "8bitdo_ultimate",
            "mappings": {"a": 22, "zl": "axis-7-pos"},
            "deadzone": 0.22,
            "calibration": {"left_stick": "centered"},
            "joystick_index": 98,
        },
    ]


def _native_roster(*, duplicate_index: bool = False) -> list[dict]:
    return [
        {
            "player": player,
            "device_id": f"live-pad-{player}",
            "live_device": {
                "device_id": f"live-pad-{player}",
                "joystick_index": 3 if duplicate_index else player + 2,
                "interface": "xinput",
                "xinput": True,
                "connected": True,
                "source": "live_device_scan",
                "identity_contract": "controller_identity.v1",
                "physical_device_id": f"controller-physical-v1:{player:032x}",
            },
        }
        for player in (1, 2)
    ]


def _native_preferences(players: list[dict]) -> dict:
    return {
        "schema": "console_wizard_gamepad_preferences.v3",
        "version": 3,
        "players": [
            {
                **{
                    key: copy.deepcopy(value)
                    for key, value in player.items()
                    if key in {"player", "profile_id", "mappings", "deadzone", "calibration"}
                },
                "device_binding": {
                    "physical_device_id": f"controller-physical-v1:{player['player']:032x}",
                },
            }
            for player in players
        ],
    }


def _native_capabilities(manager: ConsoleWizardManager) -> list[dict]:
    capabilities = [
        {"domain_id": domain_id}
        for domain_id in manager._setup_transaction_inventory_domains()
    ]
    capabilities[0] = {
        "domain_id": "retroarch",
        "certification_inventory": "golden_reference_wizard_lanes.v1",
        "ownership_lane": "wizard_console",
        "installed": True,
        "player_contract": "p1_p2",
        "required_external_gamepad_players": [1, 2],
        "certified_external_gamepad_players": [],
        "binding_mode": "server_resolved_live",
        "requires_live_rebind": True,
        "clone_safe": True,
    }
    return capabilities


def _compile_native_lane(manager: ConsoleWizardManager, players: list[dict], roster: list[dict]):
    return manager.setup_transaction_compile_api_lanes(
        cabinet_id="server-cabinet",
        user_profile_id="profile",
        players=players,
        resolved_roster=roster,
        preference_document=_native_preferences(players),
        capabilities=_native_capabilities(manager),
        inventory_version="golden_reference_wizard_lanes.v1",
    )


def test_xbox_360_fixture_translates_to_retroarch_preview_keys():
    result = translate_canonical_to_retroarch_preview(_fixture("xbox_360_detected_usb.json"))

    assert result["preview_kind"] == "retroarch_cfg_preview"
    assert result["live_write_authority"] == "none"
    assert result["authoritative_for"] == []
    assert result["retroarch_key_values"] == {
        "input_player1_b_btn": "0",
        "input_player1_a_btn": "1",
        "input_player1_y_btn": "2",
        "input_player1_x_btn": "3",
        "input_player1_l_btn": "4",
        "input_player1_r_btn": "5",
        "input_player1_select_btn": "6",
        "input_player1_start_btn": "7",
        "input_player1_l3_btn": "8",
        "input_player1_r3_btn": "9",
        "input_player1_up_btn": "12",
        "input_player1_down_btn": "13",
        "input_player1_left_btn": "14",
        "input_player1_right_btn": "15",
        "input_player1_l_x_minus_axis": "-0",
        "input_player1_l_x_plus_axis": "+0",
        "input_player1_l_x_deadzone": "0.15",
        "input_player1_l_y_minus_axis": "-1",
        "input_player1_l_y_plus_axis": "+1",
        "input_player1_l_y_deadzone": "0.15",
        "input_player1_r_x_minus_axis": "-2",
        "input_player1_r_x_plus_axis": "+2",
        "input_player1_r_x_deadzone": "0.15",
        "input_player1_r_y_minus_axis": "-3",
        "input_player1_r_y_plus_axis": "+3",
        "input_player1_r_y_deadzone": "0.15",
        "input_player1_analog_dpad_mode": "0",
        "input_player1_l2_axis": "+4",
        "input_player1_r2_axis": "+5",
    }
    assert 'input_player1_b_btn = "0"' in result["preview_cfg_text"]
    assert "menu_toggle" not in result["retroarch_key_values"]


def test_all_slice_1_fixtures_produce_stable_preview_or_safe_empty_output():
    for fixture_name in FIXTURE_NAMES:
        result = translate_canonical_to_retroarch_preview(_fixture(fixture_name))

        assert list(result.keys()) == [
            "preview_kind",
            "source_schema_version",
            "mapping_kind",
            "live_write_authority",
            "authoritative_for",
            "current_consumers",
            "generated_by",
            "selected_profile",
            "physical_alias",
            "retroarch_key_values",
            "preview_cfg_text",
            "warnings",
            "safety",
        ]
        assert result["source_schema_version"] == "1.0.0"
        assert result["mapping_kind"] == "wizard_gamepad"
        assert result["safety"]["can_write_live_emulator_config"] is False
        if fixture_name == "missing_mappings_minimal.json":
            assert result["retroarch_key_values"] == {}
            assert "# No RetroArch input keys were produced." in result["preview_cfg_text"]
        else:
            assert result["retroarch_key_values"]


def test_wrong_schema_version_is_rejected():
    fixture = _fixture("xbox_360_detected_usb.json")
    fixture["schema_version"] = "2.0.0"

    with pytest.raises(ValueError, match="schema_version"):
        translate_canonical_to_retroarch_preview(fixture)


def test_wrong_mapping_kind_is_rejected():
    fixture = _fixture("xbox_360_detected_usb.json")
    fixture["mapping_kind"] = "chuck_controls_json"

    with pytest.raises(ValueError, match="mapping_kind"):
        translate_canonical_to_retroarch_preview(fixture)


def test_missing_mappings_returns_comment_only_preview():
    result = translate_canonical_to_retroarch_preview(_fixture("missing_mappings_minimal.json"))

    assert result["retroarch_key_values"] == {}
    assert result["live_write_authority"] == "none"
    assert result["safety"]["can_call_generate_configs"] is False
    assert "missing_mappings" in _warning_text(result)
    assert "input_player1" not in result["preview_cfg_text"]


def test_unknown_usb_identity_does_not_affect_preview_keys():
    fixture = _fixture("ps4_unknown_usb.json")
    with_usb = copy.deepcopy(fixture)
    with_usb["usb_identity"] = {
        "vid": "ffff",
        "pid": "eeee",
        "vid_pid": "ffff:eeee",
        "manufacturer": "Ignored",
        "product": "Ignored",
        "source": "test",
        "is_present": True,
    }

    unknown_usb_result = translate_canonical_to_retroarch_preview(fixture)
    present_usb_result = translate_canonical_to_retroarch_preview(with_usb)

    assert unknown_usb_result["retroarch_key_values"] == present_usb_result["retroarch_key_values"]
    assert "vid" not in unknown_usb_result["preview_cfg_text"].lower()
    assert "pid" not in unknown_usb_result["preview_cfg_text"].lower()


def test_apex_alias_is_comment_only_and_not_config_syntax():
    result = translate_canonical_to_retroarch_preview(_fixture("apex_manual_alias_unknown_usb.json"))

    assert result["physical_alias"] == {
        "id": "apex",
        "label": "APEX compatible",
        "is_hardware_detected": False,
    }
    assert "APEX compatible" in result["preview_cfg_text"]
    assert "APEX compatible alias is preserved" in _warning_text(result)
    assert all("apex" not in key.lower() for key in result["retroarch_key_values"])
    assert all("apex" not in value.lower() for value in result["retroarch_key_values"].values())


def test_guide_is_omitted_until_hotkey_policy_is_confirmed():
    result = translate_canonical_to_retroarch_preview(_fixture("xbox_360_detected_usb.json"))

    assert "input_player1_menu_toggle_btn" not in result["retroarch_key_values"]
    assert "input_menu_toggle_btn" not in result["retroarch_key_values"]
    assert "guide control is present but omitted" in _warning_text(result)


def test_hat_dpad_uses_retroarch_h0_direction_syntax():
    result = translate_canonical_to_retroarch_preview(_fixture("switch_pro_hat_dpad.json"))

    assert result["retroarch_key_values"]["input_player1_up_btn"] == "h0up"
    assert result["retroarch_key_values"]["input_player1_down_btn"] == "h0down"
    assert result["retroarch_key_values"]["input_player1_left_btn"] == "h0left"
    assert result["retroarch_key_values"]["input_player1_right_btn"] == "h0right"


def test_trigger_axes_use_positive_axis_syntax_when_unambiguous():
    xbox_result = translate_canonical_to_retroarch_preview(_fixture("xbox_360_detected_usb.json"))
    switch_result = translate_canonical_to_retroarch_preview(_fixture("switch_pro_hat_dpad.json"))

    assert xbox_result["retroarch_key_values"]["input_player1_l2_axis"] == "+4"
    assert xbox_result["retroarch_key_values"]["input_player1_r2_axis"] == "+5"
    assert "input_player1_l2_btn" not in xbox_result["retroarch_key_values"]
    assert "input_player1_r2_btn" not in xbox_result["retroarch_key_values"]
    assert switch_result["retroarch_key_values"]["input_player1_l2_btn"] == "6"
    assert switch_result["retroarch_key_values"]["input_player1_r2_btn"] == "7"
    assert "input_player1_l2_axis" not in switch_result["retroarch_key_values"]
    assert "input_player1_r2_axis" not in switch_result["retroarch_key_values"]


def test_translator_has_no_file_writes_or_runtime_wiring_imports():
    source_path = Path(canonical_to_retroarch_preview.__file__)
    source = source_path.read_text(encoding="utf-8")
    module = ast.parse(source)
    imported_modules = set()
    for node in ast.walk(module):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported_modules.add(node.module or "")

    assert imported_modules <= {"__future__", "typing"}
    assert "open(" not in source
    assert ".read_text" not in source
    assert ".write_text" not in source
    assert "retroarch_adapter" not in source
    assert "generate_configs(" not in source


def test_adapters_and_generate_configs_do_not_import_translator():
    translator_name = "canonical_to_retroarch_preview"
    checked_paths = [
        REPO_ROOT / "backend" / "services" / "adapters" / "retroarch_adapter.py",
        REPO_ROOT / "backend" / "services" / "console_wizard_manager.py",
        REPO_ROOT / "backend" / "routers" / "console_wizard.py",
    ]

    for path in checked_paths:
        assert translator_name not in path.read_text(encoding="utf-8")


def test_live_write_domains_remain_retroarch_only():
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }


def test_native_generator_scopes_complete_distinct_p1_p2_mappings():
    profile = get_profile_details("8bitdo_ultimate")
    assert profile is not None

    p1 = build_retroarch_player_mapping(
        profile,
        player=1,
        mappings={"a": 12, "zl": "axis-6-pos"},
        deadzone=0.11,
        joystick_index=3,
    )
    p2 = build_retroarch_player_mapping(
        profile,
        player=2,
        mappings={"a": 22, "zl": "axis-7-pos"},
        deadzone=0.22,
        joystick_index=4,
    )

    assert p1["input_player1_a_btn"] == "12"
    assert p2["input_player2_a_btn"] == "22"
    assert p1["input_player1_l2_axis"] == "+6"
    assert p2["input_player2_l2_axis"] == "+7"
    assert p1["input_player1_l2_btn"] == "nul"
    assert p2["input_player2_l2_btn"] == "nul"
    assert p1["input_player1_l_x_minus_axis"] == "-0"
    assert p1["input_player1_r_y_plus_axis"] == "+4"
    assert p1["input_player1_l_x_deadzone"] == "0.11"
    assert p2["input_player2_l_x_deadzone"] == "0.22"
    assert p1["input_player1_joypad_index"] == "3"
    assert p2["input_player2_joypad_index"] == "4"
    assert all(key.startswith("input_player1_") for key in p1)
    assert all(key.startswith("input_player2_") for key in p2)
    assert not any(key.endswith(("_minus_btn", "_plus_btn")) for key in p1 | p2)
    assert not ({"input_device", "input_menu_toggle_btn"} & (set(p1) | set(p2)))


@pytest.mark.parametrize(
    "invalid_value",
    [
        "garbage", None, True, -1, 2.7, {"button": 1},
        "²", "١", "axis-١-pos", "axis-²-neg",
    ],
)
def test_native_generator_rejects_malformed_captured_values(invalid_value):
    profile = get_profile_details("8bitdo_ultimate")
    assert profile is not None

    with pytest.raises(RetroArchValidationError, match="Mapping a"):
        build_retroarch_player_mapping(
            profile,
            player=1,
            mappings={"a": invalid_value},
            deadzone=0.15,
            joystick_index=0,
        )

    with pytest.raises(RetroArchValidationError, match="unsupported controls"):
        build_retroarch_player_mapping(
            profile,
            player=1,
            mappings={"guide": 12},
            deadzone=0.15,
            joystick_index=0,
        )


def test_native_compiler_uses_live_roster_and_stays_private_until_full_inventory(
    tmp_path: Path,
    monkeypatch,
):
    _native_runtime_fixture(tmp_path)
    manager = _native_manager(tmp_path, monkeypatch)
    players = _native_players()

    compiled = _compile_native_lane(manager, players, _native_roster())

    assert compiled["status"] == "native_certification_pending"
    assert compiled["pending_domains"] == [
        "dolphin", "pcsx2", "cemu", "rpcs3", "redream",
        "duckstation", "yuzu", "ppsspp",
    ]
    assert len(compiled["lanes"]) == 1
    lane = compiled["lanes"][0]
    assert lane["domain_id"] == "retroarch"
    assert lane["players"] == [1, 2]
    assert lane["certified_players"] == [1, 2]
    assert lane["mapping"]["input_player1_joypad_index"] == "3"
    assert lane["mapping"]["input_player2_joypad_index"] == "4"
    assert lane["mapping"]["input_player1_joypad_index"] != str(players[0]["joystick_index"])
    assert lane["mapping"]["input_player2_joypad_index"] != str(players[1]["joystick_index"])
    assert sorted(compiled["source_digests"]) == [
        "retroarch:player1:profile:8bitdo_ultimate:bytes",
        "retroarch:player1:profile:8bitdo_ultimate:normalized",
        "retroarch:player2:profile:8bitdo_ultimate:bytes",
        "retroarch:player2:profile:8bitdo_ultimate:normalized",
    ]


def test_native_compiler_rejects_duplicate_live_slots_and_wrong_active_driver(
    tmp_path: Path,
    monkeypatch,
):
    _native_runtime_fixture(tmp_path)
    manager = _native_manager(tmp_path, monkeypatch)
    players = _native_players()

    duplicate = _compile_native_lane(manager, players, _native_roster(duplicate_index=True))
    assert duplicate["lanes"] == []
    assert duplicate["blockers"] == [{
        "code": "retroarch_native_plan_blocked",
        "reason": "RetroArch P1 and P2 must use distinct this-boot XInput slots.",
    }]

    target = tmp_path / "LaunchBox" / "Emulators" / "RetroArch" / "RetroArch-Controller" / "retroarch.cfg"
    target.write_bytes(target.read_bytes().replace(b'input_joypad_driver = "xinput"', b'input_joypad_driver = "dinput"'))
    wrong_driver = _compile_native_lane(manager, players, _native_roster())
    assert wrong_driver["lanes"] == []
    assert wrong_driver["blockers"] == [{
        "code": "retroarch_native_plan_blocked",
        "reason": "RetroArch native setup currently requires the installed XInput joypad driver.",
    }]


def test_native_compiler_does_not_mislabel_a_p1_only_draft_as_p1_p2(
    tmp_path: Path,
    monkeypatch,
):
    _native_runtime_fixture(tmp_path)
    manager = _native_manager(tmp_path, monkeypatch)

    result = _compile_native_lane(manager, _native_players()[:1], _native_roster()[:1])

    assert result["lanes"] == []
    assert result["blockers"] == [{
        "code": "retroarch_native_plan_blocked",
        "reason": "RetroArch native certification requires distinct live P1 and P2 controllers.",
    }]


def test_native_lane_apply_readback_and_exact_rollback(
    tmp_path: Path,
    monkeypatch,
):
    target, original = _native_runtime_fixture(tmp_path)
    manager = _native_manager(tmp_path, monkeypatch)
    compiled = _compile_native_lane(manager, _native_players(), _native_roster())
    lane = compiled["lanes"][0]

    snapshot = manager.setup_transaction_snapshot_lane(lane)
    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "applied"
    assert result["validation"]["status"] == "pass"
    payload = target.read_bytes()
    assert payload.startswith(b"\xef\xbb\xbf")
    assert b'video_fullscreen = "true"\r\n' in payload
    assert b'input_joypad_driver = "xinput"\r\n' in payload
    assert payload.count(b'input_player1_a_btn = "12"') == 1
    assert payload.count(b'input_player2_a_btn = "22"') == 1
    assert payload.count(b'input_player1_joypad_index = "3"') == 1
    assert payload.count(b'input_player2_joypad_index = "4"') == 1
    assert b'input_a_btn = "91"' not in payload
    assert b'input_player2_a_axis = "+9"' not in payload
    assert b"\n" not in payload.replace(b"\r\n", b"")

    restored = manager.setup_transaction_restore_lane_snapshot(snapshot)
    assert restored == {"verified": True, "errors": []}
    assert target.read_bytes() == original
