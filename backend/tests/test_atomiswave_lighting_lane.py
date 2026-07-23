import json
import re
import xml.etree.ElementTree as ET

import pytest

from backend.services.atomiswave_lighting_lane import (
    MAP_SCHEMA,
    OWNERSHIP_MARKER,
    AtomiswaveLaneError,
    apply,
    load_map,
    preview,
    render_section,
    roster_diff,
)


def _map_payload():
    return {
        "schema_version": MAP_SCHEMA,
        "platform": "Sammy Atomiswave",
        "games": [
            {
                "rom": "kofxi",
                "title": "The King of Fighters XI",
                "voice": "King of Fighters Eleven",
                "num_players": 2,
                "alternating": False,
                "joystick": {"voice": "8-Way Joystick", "color": ""},
                "buttons": [
                    {"button": 1, "voice": "Light Punch", "color": "Red"},
                    {"button": 2, "voice": "Light Kick", "color": "Yellow"},
                ],
                "confidence": "confirmed",
            },
            {
                "rom": "aw-force_five_proto-AW00",
                "title": "Force Five",
                "voice": "Force Five",
                "num_players": 2,
                "alternating": False,
                "joystick": {"voice": "8-Way Joystick", "color": ""},
                "buttons": [{"button": 1, "voice": "Attack A", "color": "Red"}],
                "confidence": "provisional",
            },
        ],
    }


def _controls_file(tmp_path, extra_sections=""):
    path = tmp_path / "LEDBlinkyControls.xml"
    path.write_text(
        "<?xml version=\"1.0\"?>\n"
        "<dat>\n"
        "  <emulator emuname=\"MAME\" emuDesc=\"MAME Defaults and Control Overrides\">\n"
        "    <controlGroup groupName=\"qbert\" voice=\"Q beart\" numPlayers=\"2\" alternating=\"1\">\n"
        "      <player number=\"1\">\n"
        "        <control name=\"P1_JOYSTICK_LEFT\" voice=\"Left Up\" color=\"Black\"/>\n"
        "      </player>\n"
        "    </controlGroup>\n"
        "  </emulator>\n"
        "  <emulator emuname=\"OTHER\" emuDesc=\"\">\n"
        "    <controlGroup groupName=\"DEFAULT\" voice=\"\" numPlayers=\"2\" alternating=\"0\">\n"
        "      <player number=\"1\">\n"
        "        <control name=\"P1_BUTTON1\" voice=\"Button 1\" color=\"\"/>\n"
        "      </player>\n"
        "    </controlGroup>\n"
        "  </emulator>\n"
        f"{extra_sections}"
        "  <baseInputCodes>\n"
        "    <inputCode name=\"LIGHTGUN\"/>\n"
        "  </baseInputCodes>\n"
        "</dat>\n",
        encoding="utf-8",
    )
    return path


def _blinky_vocabulary(path):
    """The exact walk blinky_service uses to learn its emulator vocabulary."""
    root = ET.parse(path).getroot()
    return {str(node.get("emuname") or "") for node in root.iter("emulator")}


def test_apply_creates_section_and_blinky_vocabulary_picks_it_up(tmp_path):
    controls = _controls_file(tmp_path)
    receipt = apply(controls, _map_payload(), tmp_path / "backups")

    assert receipt["action"] == "create"
    assert receipt["groups"] == 2
    assert "Atomiswave" in _blinky_vocabulary(controls)
    assert (tmp_path / "backups").exists()
    text = controls.read_text(encoding="utf-8")
    assert OWNERSHIP_MARKER in text
    assert 'groupName="kofxi"' in text
    assert 'name="P2_BUTTON1"' in text  # per-player expansion
    assert text.index("</emulator>\n  <baseInputCodes>") > 0  # inserted before the tail block


def test_reapply_replaces_own_section_exactly_once(tmp_path):
    controls = _controls_file(tmp_path)
    apply(controls, _map_payload(), tmp_path / "backups")
    receipt = apply(controls, _map_payload(), tmp_path / "backups")

    assert receipt["action"] == "replace"
    text = controls.read_text(encoding="utf-8")
    assert len(re.findall(r'emuname="Atomiswave"', text)) == 1
    assert ET.parse(controls) is not None


def test_operator_owned_atomiswave_section_is_refused(tmp_path):
    foreign = (
        "  <emulator emuname=\"Atomiswave\" emuDesc=\"hand built by operator\">\n"
        "    <controlGroup groupName=\"kofxi\" voice=\"custom\" numPlayers=\"2\" alternating=\"0\">\n"
        "      <player number=\"1\"><control name=\"P1_BUTTON1\" voice=\"X\" color=\"Red\"/></player>\n"
        "    </controlGroup>\n"
        "  </emulator>\n"
    )
    controls = _controls_file(tmp_path, extra_sections=foreign)
    before = controls.read_text(encoding="utf-8")

    with pytest.raises(AtomiswaveLaneError, match="operator"):
        apply(controls, _map_payload(), tmp_path / "backups")
    assert controls.read_text(encoding="utf-8") == before
    assert preview(controls, _map_payload())["action"] == "blocked_operator_owned"


def test_roster_diff_flags_both_directions_and_honors_exclusions(tmp_path):
    platform_xml = tmp_path / "Sammy Atomiswave.xml"
    platform_xml.write_text(
        "<LaunchBox>\n"
        "  <Game><Title>The King of Fighters XI</Title>"
        "<ApplicationPath>..\\Roms\\Atomiswave\\kofxi.zip</ApplicationPath></Game>\n"
        "  <Game><Title>Metal Slug 6</Title>"
        "<ApplicationPath>..\\Roms\\Atomiswave\\mslug6.zip</ApplicationPath></Game>\n"
        "  <Game><Title>Faster Than Speed</Title>"
        "<ApplicationPath>..\\Roms\\Atomiswave\\ftspeed.zip</ApplicationPath></Game>\n"
        "</LaunchBox>\n",
        encoding="utf-8",
    )
    payload = _map_payload()
    payload["excluded"] = [{"rom": "ftspeed", "reason": "driving title excluded by operator"}]
    diff = roster_diff(payload, platform_xml)

    assert diff["missing_from_map"] == ["mslug6"]
    assert diff["not_in_roster"] == ["aw-force_five_proto-AW00"]
    assert diff["excluded_in_roster"] == ["ftspeed"]


def test_load_map_rejects_rom_both_mapped_and_excluded(tmp_path):
    payload = _map_payload()
    payload["excluded"] = [{"rom": "kofxi", "reason": "conflict"}]
    bad = tmp_path / "map.json"
    bad.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(AtomiswaveLaneError, match="both mapped and excluded"):
        load_map(bad)


def test_preview_surfaces_provisional_slate(tmp_path):
    controls = _controls_file(tmp_path)
    report = preview(controls, _map_payload())

    assert report["action"] == "create"
    assert report["provisional"] == ["aw-force_five_proto-AW00"]
    assert report["group_count"] == 2


def test_render_escapes_and_matches_vendor_schema():
    payload = _map_payload()
    payload["games"][0]["voice"] = 'King "KOF" & Fighters'
    section = render_section(payload)

    assert 'voice="King &quot;KOF&quot; &amp; Fighters"' in section
    assert '<control name="P1_JOYSTICK_UP" voice="8-Way Joystick" color=""/>' in section
    parsed = ET.fromstring(section)
    assert parsed.get("emuname") == "Atomiswave"


def test_load_map_rejects_duplicates_and_bad_confidence(tmp_path):
    payload = _map_payload()
    payload["games"].append(dict(payload["games"][0]))
    bad = tmp_path / "map.json"
    bad.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(AtomiswaveLaneError, match="more than once"):
        load_map(bad)

    payload = _map_payload()
    payload["games"][0]["confidence"] = "certain"
    bad.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(AtomiswaveLaneError, match="confidence"):
        load_map(bad)


def test_shipped_map_is_valid_and_covers_the_live_roster_shape():
    payload = load_map()

    assert payload["schema_version"] == MAP_SCHEMA
    roms = [game["rom"] for game in payload["games"]]
    assert len(roms) == len(set(roms)) == 16
    assert "mslug6" in roms and "kofxi" in roms and "aw-force_five_proto-AW00" in roms
    # Driving titles are excluded by Greg's 2026-07-23 decision, not forgotten.
    assert "ftspeed" not in roms and "maxspeed" not in roms
    excluded = {entry["rom"] for entry in payload["excluded"]}
    assert excluded == {"ftspeed", "maxspeed"}
    provisional = [g["rom"] for g in payload["games"] if g["confidence"] == "provisional"]
    assert provisional, "slate review list must not be empty until Greg confirms layouts"
