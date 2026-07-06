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
