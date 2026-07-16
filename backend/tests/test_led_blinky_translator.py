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
        ("0", "1"),
    ]
    assert [(port.get("number"), port.get("label"), port.get("type"), port.get("inputCodes")) for port in ports] == [
        ("7", "P2 Button 4", "S", "|KEYCODE_W|JOYCODE_2_BUTTON4"),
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
