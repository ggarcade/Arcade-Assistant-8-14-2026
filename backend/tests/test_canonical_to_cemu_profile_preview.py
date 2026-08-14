import copy
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

from backend.services.canonical_to_cemu_profile_preview import (
    render_canonical_to_cemu_profile_preview,
    render_canonical_to_cemu_profile_pair_preview,
)
from backend.services.cemu_controller_config import (
    resolve_cemu_native_controller_profile_pair,
)
from backend.services.cemu_controller_config_parser import (
    parse_cemu_controller_profile_xml_text,
)
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS


PROFILE_XML = """<?xml version="1.0" encoding="utf-8"?>
<controllerProfile name="Arcade P1" uuid="profile-uuid-1" customRoot="root-kept">
  <type>Wii U GamePad</type>
  <api>XInput</api>
  <device>Arcade Encoder</device>
  <mappings profileUnknownAttr="mapping-kept">
    <button name="ButtonB" customAttr="south-kept">button_9</button>
    <button name="ButtonA" value="button_8" vendorAttr="east-kept" />
    <button name="ButtonPlus">button_7</button>
    <button name="DPadUp">button_12</button>
    <axis name="LeftStickX" input="axis_9" deadzone="0.20" />
  </mappings>
  <futureControllerMapping enabled="yes">
    <childSetting custom="kept">kept for audit</childSetting>
  </futureControllerMapping>
</controllerProfile>
"""

EMULATED_CONTROLLER_XML = """<?xml version="1.0" encoding="utf-8"?>
<emulated_controller>
  <type>Wii U GamePad</type>
  <controller>
    <api>XInput</api>
    <uuid>0</uuid>
    <display_name>Controller 1</display_name>
    <rumble>0.4</rumble>
    <mappings>
      <entry><mapping>1</mapping><button>12</button></entry>
      <entry><mapping>2</mapping><button>13</button></entry>
      <entry><mapping>3</mapping><button>14</button></entry>
      <entry><mapping>4</mapping><button>15</button></entry>
      <entry><mapping>5</mapping><button>8</button></entry>
      <entry><mapping>6</mapping><button>9</button></entry>
      <entry><mapping>7</mapping><button>42</button></entry>
      <entry><mapping>8</mapping><button>43</button></entry>
      <entry><mapping>9</mapping><button>4</button></entry>
      <entry><mapping>10</mapping><button>5</button></entry>
      <entry><mapping>12</mapping><button>0</button></entry>
      <entry><mapping>13</mapping><button>1</button></entry>
      <entry><mapping>14</mapping><button>2</button></entry>
      <entry><mapping>15</mapping><button>3</button></entry>
    </mappings>
  </controller>
  <controller>
    <api>SDLController</api>
    <uuid>0_030000005e0400008e02000000007200</uuid>
    <display_name>Xbox 360 Controller</display_name>
    <mappings />
  </controller>
  <cemu_preview>
    <schema>wizard_snapshot_mapping</schema>
    <live_write_authority>cemu</live_write_authority>
  </cemu_preview>
  <controller0>
    <mapping_kind>cemu_controller_profile_live_intent</mapping_kind>
    <controls><ButtonA>old</ButtonA></controls>
  </controller0>
</emulated_controller>
"""


def _canonical_mapping(**overrides):
    mapping = {
        "schema_version": "1.0.0",
        "mapping_kind": "wizard_gamepad",
        "live_write_authority": "none",
        "authoritative_for": [],
        "selected_profile": {
            "profile_id": "xbox_360",
            "profile_name": "Xbox 360 Controller",
        },
        "players": [
            {
                "player_index": 1,
                "digital_controls": {
                    "south": {"input_kind": "button", "button_index": 0},
                    "east": {"input_kind": "button", "button_index": 1},
                    "start": {"input_kind": "button", "button_index": 9},
                },
                "dpad": {
                    "dpad_up": {"input_kind": "button", "button_index": 12},
                },
                "analog_controls": {
                    "left_stick_x": {"input_kind": "axis", "axis_index": 0},
                },
                "triggers": {},
            }
        ],
    }
    for key, value in overrides.items():
        mapping[key] = value
    return mapping


def _root(xml_text):
    return ET.fromstring(xml_text)


def _complete_native_canonical_mapping():
    button_controls = {
        "south": 0,
        "east": 1,
        "west": 2,
        "north": 3,
        "left_shoulder": 4,
        "right_shoulder": 5,
        "select": 8,
        "start": 9,
        "left_stick_press": 10,
        "right_stick_press": 11,
    }
    return {
        "schema_version": "1.0.0",
        "mapping_kind": "wizard_gamepad",
        "players": [{
            "player_index": 1,
            "digital_controls": {
                key: {"input_kind": "button", "button_index": value}
                for key, value in button_controls.items()
            },
            "dpad": {
                f"dpad_{direction}": {
                    "input_kind": "hat",
                    "hat_index": 0,
                    "hat_direction": direction,
                }
                for direction in ("up", "down", "left", "right")
            },
            "analog_controls": {
                "left_stick_x": {"input_kind": "axis", "axis_index": 0},
                "left_stick_y": {"input_kind": "axis", "axis_index": 1},
                "right_stick_x": {"input_kind": "axis", "axis_index": 3},
                "right_stick_y": {"input_kind": "axis", "axis_index": 4},
            },
            "triggers": {
                "left_trigger": {"input_kind": "axis", "axis_index": 2},
                "right_trigger": {"input_kind": "axis", "axis_index": 5},
            },
        }],
    }


def _complete_native_emulated_xml():
    entries = "\n".join(
        f"      <entry><mapping>{mapping_id}</mapping><button>99</button></entry>"
        for mapping_id in list(range(1, 11)) + list(range(12, 26))
    )
    return f"""<?xml version="1.0" encoding="utf-8"?>
<emulated_controller>
  <type>Wii U GamePad</type>
  <controller>
    <api>XInput</api><uuid>0</uuid><display_name>Controller 1</display_name>
    <mappings>
{entries}
    </mappings>
  </controller>
</emulated_controller>
"""


def _native_pair_profile_xml(profile_type, slot, *, newline="\n", declaration=True):
    xml_text = _complete_native_emulated_xml()
    xml_text = xml_text.replace("Wii U GamePad", profile_type, 1)
    xml_text = xml_text.replace("<uuid>0</uuid>", f"<uuid>{slot}</uuid>", 1)
    xml_text = xml_text.replace(
        "<display_name>Controller 1</display_name>",
        f"<display_name>Controller {slot + 1}</display_name>",
        1,
    )
    xml_text = xml_text.replace(
        "  </controller>\n</emulated_controller>",
        "  </controller>\n"
        "  <controller vendor=\"preserved\">\n"
        "    <api>SDLController</api><uuid>secondary</uuid>\n"
        "    <display_name>Preserve Me</display_name><mappings />\n"
        "  </controller>\n"
        "  <futureSetting enabled=\"yes\">unchanged</futureSetting>\n"
        "</emulated_controller>",
    )
    if not declaration:
        xml_text = xml_text.split("\n", 1)[1]
    if newline != "\n":
        xml_text = xml_text.replace("\n", newline)
    return xml_text


def _native_pair_intent(player, slot):
    intent = _complete_native_canonical_mapping()
    intent["players"][0]["player_index"] = player
    intent["controller_binding"] = {
        "api": "XInput",
        "slot": slot,
        "source": "live_device_scan",
        "connected": True,
    }
    return intent


def _mapping_values(xml_text):
    values = {}
    for element in _root(xml_text).iter():
        name = element.attrib.get("name")
        if not name:
            continue
        values[name] = (element.text or element.attrib.get("value") or element.attrib.get("input") or "").strip()
    return values


def _emulated_mapping_values(xml_text):
    values = {}
    for entry in _root(xml_text).findall("./controller/mappings/entry"):
        mapping = entry.find("mapping")
        button = entry.find("button")
        if mapping is not None and button is not None:
            values[(mapping.text or "").strip()] = (button.text or "").strip()
    return values


def test_renderer_is_pure_and_does_not_perform_file_io(monkeypatch):
    def fail_if_file_io_is_attempted(*args, **kwargs):
        raise AssertionError("Cemu proposed-config renderer must not perform file I/O")

    monkeypatch.setattr("builtins.open", fail_if_file_io_is_attempted)
    monkeypatch.setattr(Path, "read_text", fail_if_file_io_is_attempted)
    monkeypatch.setattr(Path, "read_bytes", fail_if_file_io_is_attempted)
    monkeypatch.setattr(Path, "write_text", fail_if_file_io_is_attempted)
    monkeypatch.setattr(Path, "write_bytes", fail_if_file_io_is_attempted)
    monkeypatch.setattr(Path, "mkdir", fail_if_file_io_is_attempted)
    monkeypatch.setattr(Path, "unlink", fail_if_file_io_is_attempted)
    monkeypatch.setattr(Path, "rmdir", fail_if_file_io_is_attempted)

    result = render_canonical_to_cemu_profile_preview(PROFILE_XML, _canonical_mapping())

    assert result["status"] == "preview_ready"
    assert result["safety"]["reads_files"] is False
    assert result["safety"]["writes_files"] is False


def test_valid_controller_profile_xml_produces_parseable_proposed_xml():
    result = render_canonical_to_cemu_profile_preview(PROFILE_XML, _canonical_mapping())

    proposed_root = _root(result["proposed_xml_text"])

    assert proposed_root.tag == "controllerProfile"
    assert result["parse_validation"]["parse_success"] is True
    assert result["parse_validation"]["valid"] is True


def test_output_root_remains_controller_profile():
    result = render_canonical_to_cemu_profile_preview(PROFILE_XML, _canonical_mapping())

    assert result["parse_validation"]["root_tag"] == "controllerProfile"
    assert result["parse_validation"]["root_is_controller_profile"] is True


def test_unknown_cemu_specific_nodes_are_preserved():
    result = render_canonical_to_cemu_profile_preview(PROFILE_XML, _canonical_mapping())
    root = _root(result["proposed_xml_text"])

    future_node = root.find("futureControllerMapping")
    child = root.find("futureControllerMapping/childSetting")

    assert future_node is not None
    assert future_node.attrib["enabled"] == "yes"
    assert child is not None
    assert child.text == "kept for audit"
    assert result["parse_validation"]["unknown_nodes_preserved"] is True


def test_unknown_attributes_are_preserved():
    result = render_canonical_to_cemu_profile_preview(PROFILE_XML, _canonical_mapping())
    root = _root(result["proposed_xml_text"])
    button_b = root.find("./mappings/button[@name='ButtonB']")
    button_a = root.find("./mappings/button[@name='ButtonA']")
    left_stick_x = root.find("./mappings/axis[@name='LeftStickX']")

    assert root.attrib["customRoot"] == "root-kept"
    assert root.find("mappings").attrib["profileUnknownAttr"] == "mapping-kept"
    assert button_b.attrib["customAttr"] == "south-kept"
    assert button_a.attrib["vendorAttr"] == "east-kept"
    assert left_stick_x.attrib["deadzone"] == "0.20"
    assert result["parse_validation"]["unknown_attributes_preserved"] is True


def test_renderer_does_not_introduce_absolute_paths():
    result = render_canonical_to_cemu_profile_preview(PROFILE_XML, _canonical_mapping())

    assert "C:\\" not in result["proposed_xml_text"]
    assert "W:\\" not in result["proposed_xml_text"]
    assert result["parse_validation"]["absolute_paths_introduced"] is False
    assert result["parse_validation"]["introduced_absolute_paths"] == []


def test_renderer_does_not_include_confirmation_phrases():
    result = render_canonical_to_cemu_profile_preview(PROFILE_XML, _canonical_mapping())
    proposed_lower = result["proposed_xml_text"].casefold()

    assert "apply cemu" not in proposed_lower
    assert "restore cemu" not in proposed_lower
    assert "backup cemu" not in proposed_lower
    assert result["parse_validation"]["confirmation_phrase_present"] is False


def test_renderer_returns_no_live_write_authority():
    result = render_canonical_to_cemu_profile_preview(PROFILE_XML, _canonical_mapping())

    assert result["live_write_authority"] == "none"
    assert result["safety"]["live_write_authority"] == "none"
    assert result["provenance"]["live_write_authority"] == "none"
    assert result["renderer_scope"] == "preview_only"
    assert result["source"] == "backend_generated"
    assert result["frontend_xml_allowed"] is False
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }


def test_renderer_is_deterministic_for_same_input():
    first = render_canonical_to_cemu_profile_preview(PROFILE_XML, _canonical_mapping())
    second = render_canonical_to_cemu_profile_preview(PROFILE_XML, _canonical_mapping())

    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_noop_incomplete_mapping_returns_warning_instead_of_invented_data():
    incomplete = _canonical_mapping(
        players=[
            {
                "player_index": 1,
                "mapping_status": "missing_mappings",
                "digital_controls": {},
                "dpad": {},
                "analog_controls": {},
                "triggers": {},
            }
        ]
    )

    result = render_canonical_to_cemu_profile_preview(PROFILE_XML, incomplete)

    assert result["changed_controls"] == []
    assert result["changed_keys"] == []
    assert _mapping_values(result["proposed_xml_text"]) == _mapping_values(PROFILE_XML)
    assert any(warning["code"] == "missing_mappings" for warning in result["warnings"])


def test_proposed_hash_changes_when_known_mapping_changes():
    first_mapping = _canonical_mapping()
    second_mapping = copy.deepcopy(first_mapping)
    second_mapping["players"][0]["digital_controls"]["south"]["button_index"] = 2

    first = render_canonical_to_cemu_profile_preview(PROFILE_XML, first_mapping)
    second = render_canonical_to_cemu_profile_preview(PROFILE_XML, second_mapping)

    assert first["proposed_hash"] != second["proposed_hash"]
    assert _mapping_values(first["proposed_xml_text"])["ButtonB"] == "button_0"
    assert _mapping_values(second["proposed_xml_text"])["ButtonB"] == "button_2"


def test_output_can_be_parsed_by_existing_cemu_parser():
    result = render_canonical_to_cemu_profile_preview(PROFILE_XML, _canonical_mapping())
    parser_result = parse_cemu_controller_profile_xml_text(result["proposed_xml_text"])
    mapping_values = {mapping["name"]: mapping["value"] for mapping in parser_result["mappings"]}

    assert parser_result["parse_success"] is True
    assert parser_result["root_tag"] == "controllerProfile"
    assert mapping_values["ButtonB"] == "button_0"
    assert mapping_values["ButtonA"] == "button_1"
    assert mapping_values["ButtonPlus"] == "button_9"
    assert mapping_values["LeftStickX"] == "axis_0"


def test_emulated_controller_root_updates_native_mapping_entries():
    result = render_canonical_to_cemu_profile_preview(
        EMULATED_CONTROLLER_XML,
        {
            "cemu_controls": {
                "ButtonA": "5",
                "ButtonB": "button_6",
                "ButtonPlus": "9",
                "DPadUp": "10",
            }
        },
    )
    mapping_values = _emulated_mapping_values(result["proposed_xml_text"])

    assert result["status"] == "preview_ready"
    assert result["parse_validation"]["valid"] is True
    assert result["parse_validation"]["root_is_emulated_controller"] is True
    assert mapping_values["1"] == "5"
    assert mapping_values["2"] == "6"
    assert mapping_values["9"] == "9"
    assert mapping_values["12"] == "10"


def test_emulated_controller_removes_stale_wizard_snapshot_nodes_only():
    result = render_canonical_to_cemu_profile_preview(
        EMULATED_CONTROLLER_XML,
        {"cemu_controls": {"ButtonA": "5"}},
    )
    root = _root(result["proposed_xml_text"])

    assert root.find("cemu_preview") is None
    assert root.find("controller0") is None
    assert root.find("./controller/rumble").text == "0.4"
    assert root.find("./controller[2]/display_name").text == "Xbox 360 Controller"
    assert any(warning["code"] == "stale_wizard_snapshot_removed" for warning in result["warnings"])
    assert result["parse_validation"]["unknown_nodes_preserved"] is True


def test_complete_native_xinput_mapping_uses_cemu_126_ids_with_24_of_24_coverage():
    result = render_canonical_to_cemu_profile_preview(
        _complete_native_emulated_xml(),
        _complete_native_canonical_mapping(),
    )

    assert result["status"] == "preview_ready"
    assert result["mapping_coverage"]["complete"] is True
    assert result["mapping_coverage"]["mapped_count"] == 24
    assert result["mapping_coverage"]["required_count"] == 24
    assert _emulated_mapping_values(result["proposed_xml_text"]) == {
        "1": "13", "2": "12", "3": "15", "4": "14",
        "5": "8", "6": "9", "7": "42", "8": "43",
        "9": "4", "10": "5", "12": "0", "13": "1",
        "14": "2", "15": "3", "16": "6", "17": "7",
        "18": "39", "19": "45", "20": "44", "21": "38",
        "22": "41", "23": "47", "24": "46", "25": "40",
    }


def test_native_mapping_updates_the_verified_live_xinput_slot():
    intent = _complete_native_canonical_mapping()
    intent["controller_binding"] = {
        "api": "XInput",
        "slot": 1,
        "uuid": "1",
        "display_name": "Controller 2",
    }

    result = render_canonical_to_cemu_profile_preview(
        _complete_native_emulated_xml(),
        intent,
    )
    root = _root(result["proposed_xml_text"])

    assert result["status"] == "preview_ready"
    assert root.find("./controller/uuid").text == "1"
    assert root.find("./controller/display_name").text == "Controller 2"
    assert {change["cemu_control"] for change in result["changed_controls"]} >= {
        "ControllerUuid",
        "ControllerDisplayName",
    }


def test_old_contiguous_mapping_schema_is_completed_without_skipping_a_control():
    entries = "\n".join(
        f"<entry><mapping>{mapping_id}</mapping><button>99</button></entry>"
        for mapping_id in range(1, 25)
    )
    old_xml = (
        "<emulated_controller><type>Wii U GamePad</type><controller>"
        "<api>XInput</api><uuid>0</uuid><display_name>Controller 1</display_name>"
        f"<mappings>{entries}</mappings></controller></emulated_controller>"
    )

    result = render_canonical_to_cemu_profile_preview(
        old_xml,
        _complete_native_canonical_mapping(),
    )
    values = _emulated_mapping_values(result["proposed_xml_text"])

    assert result["status"] == "preview_ready"
    assert result["mapping_coverage"]["complete"] is True
    assert "11" not in values
    assert values["25"] == "40"
    assert any(
        change["cemu_control"] == "RightStickRightMappingId"
        for change in result["changed_controls"]
    )


def test_native_xinput_mapping_fails_loudly_when_required_controls_are_missing():
    result = render_canonical_to_cemu_profile_preview(
        _complete_native_emulated_xml(),
        _canonical_mapping(),
    )

    assert result["status"] == "incomplete_mapping"
    assert result["mapping_coverage"]["complete"] is False
    assert any(warning["code"] == "incomplete_required_mapping" for warning in result["warnings"])


def test_native_pair_renders_distinct_controller0_and_controller1_profiles():
    profiles = {
        1: _native_pair_profile_xml("Wii U GamePad", 1, declaration=False),
        2: _native_pair_profile_xml("Wii U Pro Controller", 1, newline="\r\n"),
    }

    result = render_canonical_to_cemu_profile_pair_preview(
        profiles,
        {1: _native_pair_intent(1, 0), 2: _native_pair_intent(2, 1)},
    )

    assert result["status"] == "preview_ready"
    assert result["target_profile_ids"] == ["controller0.xml", "controller1.xml"]
    assert result["settings_xml_targeted"] is False
    assert result["current_binding_collision"] is True
    assert result["safety"]["writes_files"] is False
    for player, expected_type, slot in (
        (1, "Wii U GamePad", 0),
        (2, "Wii U Pro Controller", 1),
    ):
        profile = result["profiles"][player - 1]
        proposed = profile["preview"]["proposed_xml_text"]
        root = _root(proposed)
        assert profile["player"] == player
        assert profile["expected_type"] == expected_type
        assert root.find("type").text == expected_type
        assert root.find("./controller/uuid").text == str(slot)
        assert root.find("./controller/display_name").text == f"Controller {slot + 1}"
        assert root.find("./controller[2]").attrib["vendor"] == "preserved"
        assert root.find("futureSetting").text == "unchanged"
        assert profile["preview"]["mapping_coverage"]["complete"] is True
        assert len(_emulated_mapping_values(proposed)) == 24
    assert not result["profiles"][0]["preview"]["proposed_xml_text"].startswith("<?xml")
    assert result["profiles"][1]["preview"]["proposed_xml_text"].startswith("<?xml")
    assert "\r\n" in result["profiles"][1]["preview"]["proposed_xml_text"]


@pytest.mark.parametrize(
    "intent_update, error_text",
    [
        ({"slot": 0}, "distinct live XInput slots"),
        ({"source": "saved_preference"}, "server live device scan"),
        ({"connected": False}, "currently connected"),
    ],
)
def test_native_pair_rejects_unproven_or_duplicate_bindings(intent_update, error_text):
    p1 = _native_pair_intent(1, 0)
    p2 = _native_pair_intent(2, 1)
    p2["controller_binding"].update(intent_update)
    profiles = {
        1: _native_pair_profile_xml("Wii U GamePad", 0),
        2: _native_pair_profile_xml("Wii U Pro Controller", 1),
    }

    with pytest.raises(ValueError, match=error_text):
        render_canonical_to_cemu_profile_pair_preview(profiles, {1: p1, 2: p2})


def test_native_pair_rejects_missing_player_wrong_type_and_duplicate_mapping_id():
    valid_profiles = {
        1: _native_pair_profile_xml("Wii U GamePad", 0),
        2: _native_pair_profile_xml("Wii U Pro Controller", 1),
    }
    intents = {1: _native_pair_intent(1, 0), 2: _native_pair_intent(2, 1)}

    with pytest.raises(ValueError, match="exactly controller0 and controller1"):
        render_canonical_to_cemu_profile_pair_preview({1: valid_profiles[1]}, intents)

    wrong_type = dict(valid_profiles)
    wrong_type[2] = wrong_type[2].replace("Wii U Pro Controller", "Wii U GamePad", 1)
    with pytest.raises(ValueError, match="Wii U Pro Controller"):
        render_canonical_to_cemu_profile_pair_preview(wrong_type, intents)

    duplicate_id = dict(valid_profiles)
    duplicate_id[1] = duplicate_id[1].replace("<mapping>25</mapping>", "<mapping>24</mapping>", 1)
    with pytest.raises(ValueError, match="exact 24 native mapping IDs"):
        render_canonical_to_cemu_profile_pair_preview(duplicate_id, intents)


def test_native_pair_renderer_is_pure_and_deterministic(monkeypatch):
    def fail_file_io(*_args, **_kwargs):
        raise AssertionError("Native Cemu pair renderer must remain pure")

    monkeypatch.setattr("builtins.open", fail_file_io)
    monkeypatch.setattr(Path, "read_text", fail_file_io)
    monkeypatch.setattr(Path, "read_bytes", fail_file_io)
    monkeypatch.setattr(Path, "write_text", fail_file_io)
    monkeypatch.setattr(Path, "write_bytes", fail_file_io)
    profiles = {
        1: _native_pair_profile_xml("Wii U GamePad", 0),
        2: _native_pair_profile_xml("Wii U Pro Controller", 1),
    }
    intents = {1: _native_pair_intent(1, 0), 2: _native_pair_intent(2, 1)}

    first = render_canonical_to_cemu_profile_pair_preview(profiles, intents)
    second = render_canonical_to_cemu_profile_pair_preview(profiles, intents)

    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_read_only_pair_resolver_selects_one_same_root_pair_and_never_settings(tmp_path):
    profiles_root = tmp_path / "LaunchBox" / "Emulators" / "cemu_1.26.2" / "controllerProfiles"
    profiles_root.mkdir(parents=True)
    (profiles_root / "controller0.xml").write_text(
        _native_pair_profile_xml("Wii U GamePad", 1), encoding="utf-8"
    )
    (profiles_root / "controller1.xml").write_text(
        _native_pair_profile_xml("Wii U Pro Controller", 1), encoding="utf-8"
    )
    (profiles_root.parent / "settings.xml").write_text("<content />", encoding="utf-8")

    result = resolve_cemu_native_controller_profile_pair(tmp_path)

    assert result["status"] == "ready"
    assert result["current_binding_collision"] is True
    assert [profile["profile_id"] for profile in result["profiles"]] == [
        "controller0.xml",
        "controller1.xml",
    ]
    assert result["target_files"] == [
        "LaunchBox/Emulators/cemu_1.26.2/controllerProfiles/controller0.xml",
        "LaunchBox/Emulators/cemu_1.26.2/controllerProfiles/controller1.xml",
    ]
    assert result["settings_xml_targeted"] is False
    assert not any(path.endswith("settings.xml") for path in result["target_files"])
    assert result["safety"]["writes_files"] is False


def test_read_only_pair_resolver_fails_closed_for_missing_or_ambiguous_pair(tmp_path):
    first_root = tmp_path / "LaunchBox" / "Emulators" / "cemu_1.26.2" / "controllerProfiles"
    first_root.mkdir(parents=True)
    (first_root / "controller0.xml").write_text(
        _native_pair_profile_xml("Wii U GamePad", 0), encoding="utf-8"
    )
    assert resolve_cemu_native_controller_profile_pair(tmp_path)["status"] == "missing"

    (first_root / "controller1.xml").write_text(
        _native_pair_profile_xml("Wii U Pro Controller", 1), encoding="utf-8"
    )
    second_root = tmp_path / "LaunchBox" / "Emulators" / "Cemu" / "controllerProfiles"
    second_root.mkdir(parents=True)
    (second_root / "controller0.xml").write_text(
        _native_pair_profile_xml("Wii U GamePad", 2), encoding="utf-8"
    )
    (second_root / "controller1.xml").write_text(
        _native_pair_profile_xml("Wii U Pro Controller", 3), encoding="utf-8"
    )

    ambiguous = resolve_cemu_native_controller_profile_pair(tmp_path)
    assert ambiguous["status"] == "ambiguous"
    assert ambiguous["target_files"] == []
