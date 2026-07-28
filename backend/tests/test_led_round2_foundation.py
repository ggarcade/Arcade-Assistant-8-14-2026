import json

import pytest

from backend.services.led_game_profiles import LEDGameProfileStore
from backend.services.led_vendor_control_groups import (
    LEDVendorControlGroupBridge,
    LEDVendorControlGroupError,
)


VENDOR_XML = (
    '<?xml version="1.0"?>\r\n'
    '<dat>\r\n'
    '  <emulator emuname="MAME" emuDesc="MAME">\r\n'
    '  </emulator>\r\n'
    '  <emulator emuname="OTHER" emuDesc="">\r\n'
    '    <controlGroup groupName="DEFAULT" voice="" numPlayers="2" alternating="0">\r\n'
    '    </controlGroup>\r\n'
    '  </emulator>\r\n'
    '</dat>\r\n'
)


def _bridge(tmp_path):
    drive_root = tmp_path / "drive"
    vendor = drive_root / "LEDBlinky" / "LEDBlinkyControls.xml"
    vendor.parent.mkdir(parents=True)
    vendor.write_bytes(VENDOR_XML.encode("utf-8"))
    return drive_root, LEDVendorControlGroupBridge(drive_root)


def test_profile_scoping_isolates_users_and_preserves_legacy_fallback(tmp_path):
    drive_root = tmp_path / "drive"
    store_path = drive_root / LEDGameProfileStore.STORE_RELATIVE
    store_path.parent.mkdir(parents=True)
    legacy = {
        "version": 1,
        "bindings": [{"game_id": "galaga-id", "profile_name": "legacy", "title": "Galaga"}],
    }
    original = json.dumps(legacy)
    store_path.write_text(original, encoding="utf-8")
    store = LEDGameProfileStore(drive_root, {"sanctioned_paths": ["configs", ".aa"]})

    fallback = store.get_binding("galaga-id", "bobby")
    assert fallback["profile_name"] == "legacy"
    assert fallback["legacy_fallback"] is True
    assert store_path.read_text(encoding="utf-8") == original

    store.set_binding(
        game_id="galaga-id",
        platform="Arcade",
        title="Galaga",
        profile_name="bobby-red",
        user_profile_id="bobby",
        user_profile_name="Bobby",
    )
    store.set_binding(
        game_id="galaga-id",
        platform="Arcade",
        title="Galaga",
        profile_name="sarah-blue",
        user_profile_id="sarah",
        user_profile_name="Sarah",
    )

    assert store.get_binding("galaga-id", "bobby")["profile_name"] == "bobby-red"
    assert store.get_binding("galaga-id", "sarah")["profile_name"] == "sarah-blue"
    document = store.read_document()
    assert document["version"] == 2
    assert len(document["bindings"]) == 3


def test_bridge_renders_mame_and_other_with_vendor_rgb_and_input_codes(tmp_path):
    _root, bridge = _bridge(tmp_path)
    buttons = {
        "p1.button1": {"color": "#FF0000", "brightness": 100},
        "p1.button2": {"color": "#0080FF", "brightness": 50},
    }

    mame = bridge.render_group(rom="galaga", title="Galaga", lane="MAME", buttons=buttons)
    assert 'color="48,0,0"' in mame["group"]
    # MAME groups must carry explicit codes too: LEDBlinky's controlDefaults
    # have no CUSTOM/MOUSECODE names and stock joystick codes miss ports this
    # cabinet wired differently, so codeless controls never lit at Set Game.
    assert 'inputCodes="|KEYCODE_LCONTROL|JOYCODE_1_BUTTON1"' in mame["group"]
    assert mame["conversions"][1]["vendor_rgb_0_48"] == [0, 12, 24]

    other = bridge.render_group(rom="10-Yard Fight (USA, Europe)", title="10-Yard Fight", lane="OTHER", buttons=buttons)
    assert 'inputCodes="|KEYCODE_LCONTROL|JOYCODE_1_BUTTON1"' in other["group"]
    assert other["lane"] == "OTHER"


def test_bridge_quotes_generated_input_map_codes_over_stock_defaults(tmp_path):
    drive_root, bridge = _bridge(tmp_path)
    input_map = (
        '<?xml version="1.0" ?>\n'
        '<LEDBlinkyInputMap generatedBy="ArcadeAssistant">\n'
        '  <ledController type="1" id="1">\n'
        '    <port number="23" label="P1_BUTTON1" type="R" '
        'inputCodes="|KEYCODE_LCONTROL|JOYCODE_1_BUTTON2|MOUSECODE_1_BUTTON1" colorAdjust="0"/>\n'
        '  </ledController>\n'
        '  <ledController type="1" id="3">\n'
        '    <port number="7" label="CUSTOM1" type="R" inputCodes="|KEYCODE_F1" colorAdjust="0"/>\n'
        '  </ledController>\n'
        '</LEDBlinkyInputMap>\n'
    )
    (drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml").write_text(input_map, encoding="utf-8")
    buttons = {
        "p1.button1": {"color": "#FF0000"},
        "aux.1": {"color": "#F59E0B"},
    }

    for lane in ("MAME", "OTHER"):
        rendered = bridge.render_group(rom="DEFAULT", title="Cabinet", lane=lane, buttons=buttons)
        # The wizard-derived port codes are the join LEDBlinky actually
        # performs; the stock JOYCODE_1_BUTTON1 would miss this cabinet.
        assert (
            'name="P1_BUTTON1" voice="P1 Button1" color="48,0,0" '
            'inputCodes="|KEYCODE_LCONTROL|JOYCODE_1_BUTTON2|MOUSECODE_1_BUTTON1"'
        ) in rendered["group"]
        assert 'name="CUSTOM1"' in rendered["group"]
        assert 'inputCodes="|KEYCODE_F1"' in rendered["group"]


def test_bridge_preserves_crlf_and_refuses_operator_owned_group(tmp_path):
    _root, bridge = _bridge(tmp_path)
    rendered = bridge.render_group(
        rom="galaga",
        title="Galaga",
        lane="MAME",
        buttons={"p1.button1": {"color": "#FF0000"}},
    )
    updated, state = bridge.publish(
        text=VENDOR_XML,
        state={"version": 1, "bindings": []},
        lane="MAME",
        rom="galaga",
        group=rendered["group"],
        owner_type="game",
        owner_profile_id="bobby",
        owner_key="galaga-id",
    )
    assert "\r\n" in updated
    assert "\n" not in updated.replace("\r\n", "")
    assert bridge.find_group(updated, "MAME", "galaga") == state["published_groups"]["MAME::galaga"]["group_xml"]

    external = updated.replace('color="48,0,0"', 'color="0,48,0"')
    with pytest.raises(LEDVendorControlGroupError, match="operator-owned"):
        bridge.publish(
            text=external,
            state={"version": 2, "published_groups": {}},
            lane="MAME",
            rom="galaga",
            group=rendered["group"],
            owner_type="game",
            owner_profile_id="bobby",
            owner_key="galaga-id",
        )


def test_bridge_round_trips_xml_escaped_rom_identity(tmp_path):
    _root, bridge = _bridge(tmp_path)
    rom = "Tetris & Dr. Mario (USA)"
    rendered = bridge.render_group(
        rom=rom,
        title="Tetris & Dr. Mario",
        lane="OTHER",
        buttons={"p1.button1": {"color": "#FF0000"}},
    )
    updated, state = bridge.publish(
        text=VENDOR_XML,
        state={"version": 2, "bindings": [], "published_groups": {}},
        lane="OTHER",
        rom=rom,
        group=rendered["group"],
        owner_type="platform",
        owner_profile_id="bobby",
        owner_key="Super Nintendo Entertainment System",
    )

    assert 'groupName="Tetris &amp; Dr. Mario (USA)"' in updated
    assert bridge.find_group(updated, "OTHER", rom) == state["published_groups"][
        "OTHER::tetris & dr. mario (usa)"
    ]["group_xml"]


def test_removal_restores_exact_natural_fit_snapshot(tmp_path):
    drive_root, bridge = _bridge(tmp_path)
    natural_group = (
        '<controlGroup groupName="galaga" voice="Galaga" numPlayers="1" alternating="1">\r\n'
        '  <player number="1">\r\n'
        '    <control name="P1_BUTTON1" voice="Fire" color="Red"/>\r\n'
        '  </player>\r\n'
        '</controlGroup>'
    )
    natural_text = bridge._replace_or_insert(VENDOR_XML, "MAME", "galaga", natural_group)
    exact_natural_group = bridge.find_group(natural_text, "MAME", "galaga")
    natural_path = drive_root / bridge.NATURAL_FIT_RELATIVE
    natural_path.parent.mkdir(parents=True)
    natural_path.write_text(
        json.dumps({"applied": {"galaga": {"led_group": exact_natural_group}}}),
        encoding="utf-8",
    )
    rendered = bridge.render_group(
        rom="galaga",
        title="Galaga",
        lane="MAME",
        buttons={"p1.button1": {"color": "#0000FF"}},
    )
    published_text, state = bridge.publish(
        text=natural_text,
        state={"version": 2, "published_groups": {}},
        lane="MAME",
        rom="galaga",
        group=rendered["group"],
        owner_type="game",
        owner_profile_id="bobby",
        owner_key="galaga-id",
    )
    restored, next_state = bridge.remove_published(
        text=published_text,
        state=state,
        lane="MAME",
        rom="galaga",
    )
    assert bridge.find_group(restored, "MAME", "galaga") == exact_natural_group
    assert next_state["published_groups"] == {}
