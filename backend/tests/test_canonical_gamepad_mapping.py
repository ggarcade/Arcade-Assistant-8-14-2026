import ast
import copy
import json
from pathlib import Path

from backend.services import canonical_gamepad_mapping
from backend.services.canonical_gamepad_mapping import (
    GENERATED_BY,
    normalize_to_canonical_gamepad_mapping,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_DIR = REPO_ROOT / "docs" / "examples" / "canonical_gamepad_mapping_v1"
PROFILE_DIR = REPO_ROOT / "backend" / "data" / "controller_profiles"
FIXTURE_GENERATED_AT = "2026-05-16T00:00:00Z"

FIXTURE_NAMES = [
    "xbox_360_detected_usb.json",
    "apex_manual_alias_unknown_usb.json",
    "ps4_unknown_usb.json",
    "switch_pro_hat_dpad.json",
    "missing_transport_identity.json",
    "missing_mappings_minimal.json",
]

CANONICAL_TO_WIZARD_KEY = {
    "south": "a",
    "east": "b",
    "west": "x",
    "north": "y",
    "left_shoulder": "l",
    "right_shoulder": "r",
    "left_trigger_digital": "zl",
    "right_trigger_digital": "zr",
    "select": "select",
    "start": "start",
    "left_stick_press": "l3",
    "right_stick_press": "r3",
    "guide": "home",
    "dpad_up": "up",
    "dpad_down": "down",
    "dpad_left": "left",
    "dpad_right": "right",
}

ALLOWED_CONTROL_KEYS = {
    "digital_controls": {
        "south",
        "east",
        "west",
        "north",
        "left_shoulder",
        "right_shoulder",
        "left_trigger_digital",
        "right_trigger_digital",
        "select",
        "start",
        "left_stick_press",
        "right_stick_press",
        "guide",
    },
    "dpad": {"dpad_up", "dpad_down", "dpad_left", "dpad_right"},
    "analog_controls": {
        "left_stick_x",
        "left_stick_y",
        "right_stick_x",
        "right_stick_y",
    },
    "triggers": {"left_trigger", "right_trigger"},
}


def _json_file(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _fixture(name):
    return _json_file(FIXTURE_DIR / name)


def _profile(profile_id):
    if not profile_id:
        return None
    return _json_file(PROFILE_DIR / f"{profile_id}.json")


def _expected_runtime_output(fixture):
    expected = copy.deepcopy(fixture)
    expected["generated_by"] = GENERATED_BY
    expected["provenance"]["normalizer_status"] = "implemented_in_slice_2"
    expected["provenance"]["fixture_status"] = "normalizer_output"
    return expected


def _preferences_from_fixture(fixture):
    profile = fixture["selected_profile"]
    profile_id = profile["profile_id"]
    preferences = {
        "version": fixture["source_preference_version"],
        "profile_id": profile_id or "",
        "mappings": _wizard_mappings_from_fixture(fixture),
    }

    physical_alias = fixture.get("physical_alias")
    if physical_alias:
        preferences["physical_alias"] = physical_alias["id"]

    transport = fixture["transport_identity"]
    if transport.get("transport_name"):
        preferences["gamepad_name"] = transport["transport_name"]
        preferences["gamepad_identity"] = {
            "transport_name": transport["transport_name"],
            "transport_source": transport["transport_source"],
            "reported_layout": transport["reported_layout"],
            "profile_id": profile_id,
            "profile_name": profile["profile_name"],
            "profile_source": profile["profile_source"],
            "physical_alias": physical_alias["id"] if physical_alias else None,
            "confidence": transport["confidence"],
            "notes": transport["notes"],
        }

    usb_identity = fixture["usb_identity"]
    preferences["usb_identity"] = usb_identity if usb_identity.get("is_present") else None

    calibration = fixture["calibration"]
    if calibration.get("default_deadzone") is not None:
        preferences["deadzone"] = calibration["default_deadzone"]
    if calibration.get("axis_ranges"):
        preferences["calibration"] = {
            axis_name: [axis_range["minimum"], axis_range["maximum"]]
            for axis_name, axis_range in calibration["axis_ranges"].items()
        }

    return preferences


def _wizard_mappings_from_fixture(fixture):
    player = fixture["players"][0]
    if player.get("mapping_status") == "missing_mappings":
        return {}

    mappings = {}
    for canonical_key, control in player["digital_controls"].items():
        if control["input_kind"] != "button":
            continue
        mappings[CANONICAL_TO_WIZARD_KEY[canonical_key]] = control["button_index"]

    for canonical_key, control in player["dpad"].items():
        wizard_key = CANONICAL_TO_WIZARD_KEY[canonical_key]
        if control["input_kind"] == "hat":
            mappings[wizard_key] = f"h{control['hat_index']}{control['hat_direction']}"
        else:
            mappings[wizard_key] = control["button_index"]

    return mappings


def test_all_six_slice_1_fixtures_have_normalizer_scenarios():
    assert sorted(path.name for path in FIXTURE_DIR.glob("*.json")) == sorted(FIXTURE_NAMES)


def test_normalizer_matches_documented_fixture_scenarios():
    for fixture_name in FIXTURE_NAMES:
        fixture = _fixture(fixture_name)
        profile_id = fixture["selected_profile"]["profile_id"]
        result = normalize_to_canonical_gamepad_mapping(
            _preferences_from_fixture(fixture),
            _profile(profile_id),
            generated_at=FIXTURE_GENERATED_AT,
        )

        expected = _expected_runtime_output(fixture)
        assert list(result.keys()) == list(expected.keys())
        assert result == expected


def test_stable_unknown_usb_identity_shape_is_preserved():
    result = normalize_to_canonical_gamepad_mapping(
        {"version": 2, "mappings": {}},
        None,
        generated_at=FIXTURE_GENERATED_AT,
    )

    assert result["usb_identity"] == {
        "vid": None,
        "pid": None,
        "vid_pid": None,
        "manufacturer": None,
        "product": None,
        "source": "unknown",
        "is_present": False,
    }


def test_selected_profile_and_transport_identity_remain_separate():
    result = normalize_to_canonical_gamepad_mapping(
        _preferences_from_fixture(_fixture("apex_manual_alias_unknown_usb.json")),
        _profile("8bitdo_ultimate"),
        generated_at=FIXTURE_GENERATED_AT,
    )

    assert result["selected_profile"]["profile_id"] == "8bitdo_ultimate"
    assert result["transport_identity"]["transport_name"] == (
        "Xbox 360 Controller (XInput STANDARD GAMEPAD)"
    )
    assert result["physical_alias"] == {
        "id": "apex",
        "label": "APEX compatible",
        "is_hardware_detected": False,
        "note": "Manual compatibility label; not VID/PID hardware detection.",
    }


def test_apex_is_never_hardware_detected():
    result = normalize_to_canonical_gamepad_mapping(
        _preferences_from_fixture(_fixture("apex_manual_alias_unknown_usb.json")),
        _profile("8bitdo_ultimate"),
        generated_at=FIXTURE_GENERATED_AT,
    )

    assert result["physical_alias"]["id"] == "apex"
    assert result["physical_alias"]["is_hardware_detected"] is False
    assert result["usb_identity"]["is_present"] is False


def test_safety_envelope_denies_live_writes_generate_configs_and_chuck():
    result = normalize_to_canonical_gamepad_mapping(
        _preferences_from_fixture(_fixture("xbox_360_detected_usb.json")),
        _profile("xbox_360"),
        generated_at=FIXTURE_GENERATED_AT,
    )

    assert result["live_write_authority"] == "none"
    assert result["authoritative_for"] == []
    assert result["safety"]["live_write_authority"] == "none"
    assert result["safety"]["current_consumers"] == []
    assert "generate_configs" in result["safety"]["do_not_feed_into"]
    assert "chuck_controls_json" in result["safety"]["do_not_feed_into"]
    assert result["safety"]["no_live_emulator_write_authority"] is True
    assert result["safety"]["no_chuck_write_authority"] is True


def test_control_maps_use_only_canonical_control_keys():
    for fixture_name in FIXTURE_NAMES:
        fixture = _fixture(fixture_name)
        result = normalize_to_canonical_gamepad_mapping(
            _preferences_from_fixture(fixture),
            _profile(fixture["selected_profile"]["profile_id"]),
            generated_at=FIXTURE_GENERATED_AT,
        )

        player = result["players"][0]
        for group_name, allowed_keys in ALLOWED_CONTROL_KEYS.items():
            assert set(player[group_name]) <= allowed_keys
            assert not any(key.startswith("input_") for key in player[group_name])
            assert not any(key.startswith("p1.") for key in player[group_name])


def test_normalizer_does_not_mutate_input_dictionaries():
    preferences = _preferences_from_fixture(_fixture("xbox_360_detected_usb.json"))
    profile = _profile("xbox_360")
    original_preferences = copy.deepcopy(preferences)
    original_profile = copy.deepcopy(profile)

    normalize_to_canonical_gamepad_mapping(
        preferences,
        profile,
        generated_at=FIXTURE_GENERATED_AT,
    )

    assert preferences == original_preferences
    assert profile == original_profile


def test_helper_module_has_no_runtime_wiring_imports():
    source_path = Path(canonical_gamepad_mapping.__file__)
    module = ast.parse(source_path.read_text(encoding="utf-8"))
    imported_modules = set()
    for node in ast.walk(module):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported_modules.add(node.module or "")

    assert imported_modules <= {"__future__", "datetime", "typing"}
