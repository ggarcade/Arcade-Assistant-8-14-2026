import json
import xml.etree.ElementTree as ET
from pathlib import Path

from backend.services.led_blinky_translator import (
    GENRE_ANIMATION_CODES,
    LEDBlinkyTranslator,
    normalize_genre,
    resolve_animation_code,
    resolve_genre_key,
)


def test_normalize_genre_variants():
    assert normalize_genre("FIGHTING") == "fighting"
    assert normalize_genre("Beat 'Em Up") == "fighting"
    assert normalize_genre("beat-em-up") == "fighting"
    assert normalize_genre("Driving/Racing") == "racing"
    assert normalize_genre("Shoot 'Em Up") == "shooter"
    assert normalize_genre("Shmup") == "shooter"


def test_resolve_genre_key_prefers_explicit_genre():
    assert (
        resolve_genre_key(
            "Racing",
            tags=["LED:FIGHTING", "Beat 'Em Up"],
            cinema_tag="LED:FIGHTING",
        )
        == "racing"
    )


def test_resolve_animation_code_uses_tags_and_cinema_tag():
    assert resolve_animation_code(tags=["LED:FIGHTING"]) == GENRE_ANIMATION_CODES["fighting"]
    assert resolve_animation_code(cinema_tag="LED:RACING") == GENRE_ANIMATION_CODES["racing"]
    assert resolve_animation_code(tags=["Shooter / Flying Vertical"]) == GENRE_ANIMATION_CODES["shooter"]


def test_resolve_animation_code_defaults_to_static_on():
    assert resolve_animation_code() == GENRE_ANIMATION_CODES["default"]
    assert resolve_animation_code("Unknown Genre") == GENRE_ANIMATION_CODES["default"]


def test_translator_generates_ledblinky_xml_from_led_channels_json(tmp_path):
    drive_root = tmp_path / "drive"
    source_dir = drive_root / "configs" / "ledblinky"
    source_dir.mkdir(parents=True)
    (source_dir / "led_channels.json").write_text(
        json.dumps(
            {
                "channels": {
                    "p2.button4": {"device_id": "ledwiz_0", "channel": 7},
                    "custom.service": {"device_id": "ledwiz_1", "channel": 8},
                }
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    result = LEDBlinkyTranslator.translate(drive_root=drive_root)

    assert result["success"] is True
    assert Path(result["json_path"]).parts[-3:] == ("configs", "ledblinky", "led_channels.json")
    assert result["translated_count"] == 1
    assert result["exported_count"] == 1
    assert result["skipped_count"] == 1
    assert result["warnings"]["unknown_logical_ids"] == ["custom.service"]

    xml_path = drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml"
    tree = ET.parse(xml_path)
    root = tree.getroot()
    controllers = root.findall("ledController")
    ports = root.findall(".//port")
    assert [(controller.get("type"), controller.get("id")) for controller in controllers] == [
        ("1", "1"),
    ]
    assert [(port.get("number"), port.get("label"), port.get("type"), port.get("inputCodes")) for port in ports] == [
        ("7", "P2_BUTTON4", "S", "|KEYCODE_W|JOYCODE_2_BUTTON4"),
    ]
    assert LEDBlinkyTranslator.validate_xml(drive_root=drive_root)["valid"] is True


def test_translator_reports_missing_channel_map_as_downstairs_calibration(tmp_path):
    drive_root = tmp_path / "drive"
    status = LEDBlinkyTranslator.get_status(drive_root=drive_root)
    validation = LEDBlinkyTranslator.validate_xml(drive_root=drive_root)

    assert status["json_exists"] is False
    assert status["xml_exists"] is False
    assert status["ready"] is False
    assert status["physical_validation_status"] == "mapping_calibration_required_downstairs"
    assert status["next_action"] == "Mapping calibration required downstairs."
    assert validation["valid"] is False
    assert validation["source_json_exists"] is False
    assert validation["next_action"] == "Mapping calibration required downstairs."
    assert "led_channels.json is missing" in validation["error"]


def test_translator_exports_top_panel_rgb_controls(tmp_path):
    drive_root = tmp_path / "drive"
    source_dir = drive_root / "configs" / "ledblinky"
    source_dir.mkdir(parents=True)
    (source_dir / "led_channels.json").write_text(
        json.dumps(
            {
                "channels": {
                    "mouse.left.red": {"device_id": "ledwiz_0", "channel": 1},
                    "mouse.right.green": {"device_id": "ledwiz_0", "channel": 2},
                    "aux.1.blue": {"device_id": "ledwiz_0", "channel": 3},
                    "aux.2.red": {"device_id": "ledwiz_0", "channel": 4},
                }
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    result = LEDBlinkyTranslator.translate(drive_root=drive_root)

    assert result["success"] is True
    assert result["translated_count"] == 4
    root = ET.parse(drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml").getroot()
    ports = root.findall(".//port")
    assert [(port.get("number"), port.get("label"), port.get("type"), port.get("inputCodes")) for port in ports] == [
        ("1", "MOUSECODE_1_BUTTON1", "R", "|MOUSECODE_1_BUTTON1"),
        ("2", "MOUSECODE_1_BUTTON2", "G", "|MOUSECODE_1_BUTTON2"),
        ("3", "CUSTOM1", "B", "|KEYCODE_F1"),
        ("4", "CUSTOM2", "R", "|KEYCODE_F2"),
    ]


def test_translator_preserves_three_ledwiz_controller_boundaries(tmp_path):
    drive_root = tmp_path / "drive"
    source_dir = drive_root / "configs" / "ledblinky"
    source_dir.mkdir(parents=True)
    (source_dir / "led_channels.json").write_text(
        json.dumps(
            {
                "channels": {
                    "p1.button1": {"device_id": "ledwiz_0", "channel": 32},
                    "p2.button1": {"device_id": "ledwiz_1", "channel": 1},
                    "p3.button1": {"device_id": "ledwiz_2", "channel": 16},
                }
            }
        ),
        encoding="utf-8",
    )

    result = LEDBlinkyTranslator.translate(drive_root=drive_root)
    validation = LEDBlinkyTranslator.validate_xml(drive_root=drive_root)

    assert result["success"] is True
    assert validation["valid"] is True
    assert validation["controller_count"] == 3
    root = ET.parse(drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml").getroot()
    controllers = {
        node.get("id"): [port.get("number") for port in node.findall("port")]
        for node in root.findall("ledController")
    }
    assert controllers == {"1": ["32"], "2": ["1"], "3": ["16"]}
    assert {node.get("type") for node in root.findall("ledController")} == {"1"}


def test_translator_validation_accepts_ledwiz_numeric_controller_type(tmp_path):
    drive_root = tmp_path / "drive"
    xml_dir = drive_root / "LEDBlinky"
    xml_dir.mkdir(parents=True)
    (xml_dir / "LEDBlinkyInputMap.xml").write_text(
        """<?xml version="1.0" ?>
<LEDBlinkyInputMap>
  <ledController type="1" id="1">
    <port number="1" label="P1_BUTTON1" type="S" inputCodes="|KEYCODE_LCONTROL" colorAdjust="0"/>
  </ledController>
</LEDBlinkyInputMap>
""",
        encoding="utf-8",
    )

    validation = LEDBlinkyTranslator.validate_xml(drive_root=drive_root)

    assert validation["valid"] is True


def test_translator_validation_rejects_unknown_named_controller_type(tmp_path):
    drive_root = tmp_path / "drive"
    xml_dir = drive_root / "LEDBlinky"
    xml_dir.mkdir(parents=True)
    (xml_dir / "LEDBlinkyInputMap.xml").write_text(
        """<?xml version="1.0" ?>
<LEDBlinkyInputMap>
  <ledController type="LEDWiz" id="1">
    <port number="33" label="P1 Button 1" type="S" inputCodes="|KEYCODE_LCONTROL" colorAdjust="0"/>
  </ledController>
</LEDBlinkyInputMap>
""",
        encoding="utf-8",
    )

    validation = LEDBlinkyTranslator.validate_xml(drive_root=drive_root)

    assert validation["valid"] is False
    assert "Unsupported LEDBlinky controller type" in validation["error"]


def test_translator_validation_rejects_humanized_port_labels(tmp_path):
    drive_root = tmp_path / "drive"
    xml_dir = drive_root / "LEDBlinky"
    xml_dir.mkdir(parents=True)
    (xml_dir / "LEDBlinkyInputMap.xml").write_text(
        """<?xml version="1.0" ?>
<LEDBlinkyInputMap>
  <ledController type="1" id="1">
    <port number="1" label="P1 Button 7" type="R" inputCodes="|KEYCODE_C|JOYCODE_1_BUTTON7" colorAdjust="0"/>
  </ledController>
</LEDBlinkyInputMap>
""",
        encoding="utf-8",
    )

    validation = LEDBlinkyTranslator.validate_xml(drive_root=drive_root)

    assert validation["valid"] is False
    assert "Non-canonical LEDBlinky port label" in validation["error"]


def test_translator_validation_rejects_numeric_ledwiz_ports_outside_vendor_range(tmp_path):
    drive_root = tmp_path / "drive"
    xml_dir = drive_root / "LEDBlinky"
    xml_dir.mkdir(parents=True)
    (xml_dir / "LEDBlinkyInputMap.xml").write_text(
        """<?xml version="1.0" ?>
<LEDBlinkyInputMap>
  <ledController type="1" id="1">
    <port number="33" label="P1 Button 1" type="S" inputCodes="|KEYCODE_LCONTROL" colorAdjust="0"/>
  </ledController>
</LEDBlinkyInputMap>
""",
        encoding="utf-8",
    )

    validation = LEDBlinkyTranslator.validate_xml(drive_root=drive_root)

    assert validation["valid"] is False
    assert "Invalid LEDBlinky 1 port number: 33" in validation["error"]


def test_translator_prefers_calibrated_rgb_rows_over_stale_scalar_rows(tmp_path):
    drive_root = tmp_path / "drive"
    source_dir = drive_root / "configs" / "ledblinky"
    source_dir.mkdir(parents=True)
    (source_dir / "led_channels.json").write_text(
        json.dumps(
            {
                "channels": {
                    "p1.button1": {"device_id": "1", "channel": 1},
                    "p1.button1.red": {"device_id": "ledwiz_0", "channel": 23},
                    "p1.button1.green": {"device_id": "ledwiz_0", "channel": 24},
                    "p1.button1.blue": {"device_id": "ledwiz_0", "channel": 25},
                    "p2.button1": {"device_id": "ledwiz_1", "channel": 11},
                }
            }
        ),
        encoding="utf-8",
    )

    result = LEDBlinkyTranslator.translate(drive_root=drive_root)

    assert result["success"] is True
    assert result["translated_count"] == 4
    root = ET.parse(drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml").getroot()
    controllers = root.findall("ledController")
    assert [controller.get("id") for controller in controllers] == ["1", "2"]
    ports_by_controller = {
        controller.get("id"): [
            (port.get("number"), port.get("label"), port.get("type"))
            for port in controller.findall("port")
        ]
        for controller in controllers
    }
    assert ports_by_controller["1"] == [
        ("23", "P1_BUTTON1", "R"),
        ("24", "P1_BUTTON1", "G"),
        ("25", "P1_BUTTON1", "B"),
    ]
    assert ports_by_controller["2"] == [("11", "P2_BUTTON1", "S")]
