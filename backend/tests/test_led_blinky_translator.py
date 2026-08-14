import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import backend.services.led_blinky_translator as translator_module
from backend.services.led_blinky_translator import (
    GENRE_ANIMATION_CODES,
    LEDBlinkyTranslator,
    SharedLegendError,
    normalize_genre,
    resolve_animation_code,
    resolve_genre_key,
)
from backend.services.led_transaction import LEDTransactionError


def _write_active_chuck_profile(
    drive_root: Path,
    overrides=None,
    *,
    player_count: int = 2,
) -> Path:
    players = tuple(range(1, player_count + 1))
    sequences = {
        **{
            f"P{player}_BUTTON{button}": f"JOYCODE_{player}_BUTTON{button}"
            for player in players
            for button in range(1, 9 if player <= 2 else 5)
        },
        **{
            f"START{player}": f"JOYCODE_{player}_START"
            for player in players
        },
        **{
            f"COIN{player}": f"JOYCODE_{player}_SELECT"
            for player in players
        },
        **(overrides or {}),
    }
    mame = drive_root / "Emulators" / "MAME"
    profile = mame / "ctrlr" / "arcadeassistant_chuck.cfg"
    profile.parent.mkdir(parents=True, exist_ok=True)
    (mame / "mame.ini").write_text(
        "ctrlrpath                 ctrlr\nctrlr                     arcadeassistant_chuck\n",
        encoding="utf-8",
    )
    ports = "\n".join(
        f'      <port type="{control}"><newseq type="standard">{code}</newseq></port>'
        for control, code in sequences.items()
    )
    profile.write_text(
        '<?xml version="1.0"?>\n<mameconfig version="10">\n'
        f'  <system name="default"><input>\n{ports}\n  </input></system>\n'
        "</mameconfig>\n",
        encoding="utf-8",
    )
    return profile


def _write_shared_legend_fixture(drive_root: Path) -> Path:
    actual = {
        "P1_BUTTON1": "JOYCODE_1_BUTTON2",
        "P1_BUTTON2": "JOYCODE_1_BUTTON4",
        "P1_BUTTON3": "JOYCODE_1_SLIDER1_NEG_SWITCH",
        "P1_BUTTON4": "JOYCODE_1_BUTTON1",
        "P1_BUTTON5": "JOYCODE_1_BUTTON3",
        "P1_BUTTON6": "JOYCODE_1_BUTTON6",
        "P1_BUTTON7": "JOYCODE_1_SLIDER2_NEG_SWITCH",
        "P1_BUTTON8": "JOYCODE_1_BUTTON5",
        "P2_BUTTON1": "JOYCODE_2_BUTTON2",
        "P2_BUTTON2": "JOYCODE_2_BUTTON4",
        "P2_BUTTON3": "JOYCODE_2_BUTTON5",
        "P2_BUTTON4": "JOYCODE_2_BUTTON1",
        "P2_BUTTON5": "JOYCODE_2_BUTTON3",
        "P2_BUTTON6": "JOYCODE_2_SLIDER2_NEG_SWITCH",
        "P2_BUTTON7": "JOYCODE_2_BUTTON6",
        "P2_BUTTON8": "JOYCODE_2_SLIDER1_NEG_SWITCH",
    }
    profile = _write_active_chuck_profile(drive_root, actual)
    ledblinky = drive_root / "LEDBlinky"
    ledblinky.mkdir(parents=True, exist_ok=True)
    labels = [
        *(f"P{player}_BUTTON{button}" for player in (1, 2) for button in range(1, 9)),
        "START1",
        "COIN1",
        "START2",
        "COIN2",
    ]
    ports = []
    port_number = 1
    for label in labels:
        if label.startswith("P1_BUTTON"):
            default_code = f"JOYCODE_1_BUTTON{label.rsplit('BUTTON', 1)[1]}"
        elif label.startswith("P2_BUTTON"):
            default_code = f"JOYCODE_2_BUTTON{label.rsplit('BUTTON', 1)[1]}"
        elif label == "START1":
            default_code = "JOYCODE_1_START"
        elif label == "COIN1":
            default_code = "JOYCODE_1_SELECT"
        elif label == "START2":
            default_code = "JOYCODE_2_START"
        else:
            default_code = "JOYCODE_2_SELECT"
        input_codes = f"|KEYCODE_A|{default_code}|MOUSECODE_1_BUTTON1"
        ports.append(
            f'    <port number="{port_number}" label="{label}" type="S" '
            f'inputCodes="{input_codes}" colorAdjust="0"/>'
        )
        port_number += 1
    (ledblinky / "LEDBlinkyInputMap.xml").write_text(
        '<?xml version="1.0"?>\n<LEDBlinkyInputMap>\n'
        '  <ledController type="1" id="1">\n'
        + "\n".join(ports)
        + "\n  </ledController>\n</LEDBlinkyInputMap>\n",
        encoding="utf-8",
    )
    (ledblinky / "Settings.ini").write_text(
        "[MAME]\nMameControllerFile=\nLoadMameFilesAtStartup=1\n",
        encoding="utf-8",
    )
    return profile


def _write_vendor_only_channel_map(drive_root: Path, *, channel: int) -> Path:
    mapping_path = drive_root / "configs" / "ledblinky" / "led_channels.json"
    mapping_path.parent.mkdir(parents=True, exist_ok=True)
    mapping_path.write_text(
        json.dumps(
            {
                "channels": {
                    "mouse.left.red": {
                        "device_id": "ledwiz_0",
                        "channel": channel,
                    }
                }
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return mapping_path


def _track_transactional_writes(monkeypatch):
    calls = []
    real_transaction = translator_module.transactional_write_text

    def track_transaction(*args, **kwargs):
        calls.append((args, kwargs))
        return real_transaction(*args, **kwargs)

    monkeypatch.setattr(translator_module, "transactional_write_text", track_transaction)
    return calls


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
    _write_active_chuck_profile(drive_root)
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


def test_translator_preserves_exact_bytes_when_only_generated_at_changes(tmp_path, monkeypatch):
    drive_root = tmp_path / "drive"
    _write_vendor_only_channel_map(drive_root, channel=1)
    initial = LEDBlinkyTranslator.translate(drive_root=drive_root)
    assert initial["success"] is True

    xml_path = drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml"
    generated_at = ET.fromstring(xml_path.read_bytes()).get("generatedAt")
    assert generated_at
    sentinel = xml_path.read_bytes().replace(
        f'generatedAt="{generated_at}"'.encode("utf-8"),
        b'generatedAt="2000-01-01T00:00:00"',
        1,
    )
    xml_path.write_bytes(sentinel)
    before = xml_path.read_bytes()
    transaction_calls = []

    def reject_transaction(*args, **kwargs):
        transaction_calls.append((args, kwargs))
        raise AssertionError("timestamp-only translation must not write")

    monkeypatch.setattr(translator_module, "transactional_write_text", reject_transaction)

    result = LEDBlinkyTranslator.translate(drive_root=drive_root)

    assert result["success"] is True
    assert result["status"] == "no_changes"
    assert result["translated_count"] == 1
    assert result["exported_count"] == 1
    assert result["skipped_count"] == 0
    assert result["backup_path"] is None
    assert result["readback_verified"] is True
    assert result["audit_log_written"] is False
    assert transaction_calls == []
    assert xml_path.read_bytes() == before


def test_translator_preserves_exact_bytes_for_formatting_only_whitespace(tmp_path, monkeypatch):
    drive_root = tmp_path / "drive"
    _write_vendor_only_channel_map(drive_root, channel=1)
    assert LEDBlinkyTranslator.translate(drive_root=drive_root)["success"] is True

    xml_path = drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml"
    existing = xml_path.read_bytes()
    formatted = existing.replace(
        b"\n  <ledController",
        b"\n\n        <ledController",
        1,
    ).replace(
        b"\n    <port",
        b"\n          <port",
        1,
    )
    assert formatted != existing
    xml_path.write_bytes(formatted)
    before = xml_path.read_bytes()
    transaction_calls = []

    def reject_transaction(*args, **kwargs):
        transaction_calls.append((args, kwargs))
        raise AssertionError("formatting-only translation must not write")

    monkeypatch.setattr(translator_module, "transactional_write_text", reject_transaction)

    result = LEDBlinkyTranslator.translate(drive_root=drive_root)

    assert result["status"] == "no_changes"
    assert transaction_calls == []
    assert xml_path.read_bytes() == before


def test_translator_rewrites_transactionally_for_real_mapping_change(tmp_path, monkeypatch):
    drive_root = tmp_path / "drive"
    mapping_path = _write_vendor_only_channel_map(drive_root, channel=1)
    initial = LEDBlinkyTranslator.translate(drive_root=drive_root)
    assert initial["success"] is True

    xml_path = drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml"
    before = xml_path.read_bytes()
    _write_vendor_only_channel_map(drive_root, channel=2)
    assert mapping_path.exists()

    transaction_calls = []
    real_transaction = translator_module.transactional_write_text

    def track_transaction(*args, **kwargs):
        transaction_calls.append((args, kwargs))
        return real_transaction(*args, **kwargs)

    monkeypatch.setattr(translator_module, "transactional_write_text", track_transaction)

    result = LEDBlinkyTranslator.translate(drive_root=drive_root)

    assert result["success"] is True
    assert result.get("status") != "no_changes"
    assert len(transaction_calls) == 1
    assert result["readback_verified"] is True
    assert result["audit_log_written"] is True
    assert result["backup_path"]
    assert xml_path.read_bytes() != before
    assert ET.parse(xml_path).find(".//port").get("number") == "2"


@pytest.mark.parametrize(
    "outer_marker",
    [b"<!--operator-owned-document-comment-->", b"<?operator proof-required?>"],
    ids=["outer-comment", "outer-processing-instruction"],
)
@pytest.mark.parametrize("position", ["before", "after"])
def test_translator_rewrites_for_document_level_comment_or_pi_difference(
    tmp_path,
    monkeypatch,
    outer_marker,
    position,
):
    drive_root = tmp_path / "drive"
    _write_vendor_only_channel_map(drive_root, channel=1)
    assert LEDBlinkyTranslator.translate(drive_root=drive_root)["success"] is True

    xml_path = drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml"
    existing = xml_path.read_bytes()
    if position == "before":
        marker_offset = existing.index(b"<LEDBlinkyInputMap")
        changed = existing[:marker_offset] + outer_marker + b"\n" + existing[marker_offset:]
    else:
        closing_tag = b"</LEDBlinkyInputMap>"
        marker_offset = existing.index(closing_tag) + len(closing_tag)
        changed = existing[:marker_offset] + b"\n" + outer_marker + existing[marker_offset:]
    xml_path.write_bytes(changed)
    transaction_calls = _track_transactional_writes(monkeypatch)

    result = LEDBlinkyTranslator.translate(drive_root=drive_root)

    assert result["success"] is True
    assert result.get("status") != "no_changes"
    assert len(transaction_calls) == 1
    assert outer_marker not in xml_path.read_bytes()


@pytest.mark.parametrize(
    "nested_marker",
    [b"<!--nested-operator-comment-->", b"<?nested operator-proof?>"],
    ids=["nested-comment", "nested-processing-instruction"],
)
def test_translator_rewrites_for_nested_comment_or_pi_difference(
    tmp_path,
    monkeypatch,
    nested_marker,
):
    drive_root = tmp_path / "drive"
    _write_vendor_only_channel_map(drive_root, channel=1)
    assert LEDBlinkyTranslator.translate(drive_root=drive_root)["success"] is True

    xml_path = drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml"
    existing = xml_path.read_bytes()
    controller_offset = existing.index(b"<ledController")
    xml_path.write_bytes(
        existing[:controller_offset] + nested_marker + b"\n  " + existing[controller_offset:]
    )
    transaction_calls = _track_transactional_writes(monkeypatch)

    result = LEDBlinkyTranslator.translate(drive_root=drive_root)

    assert result["success"] is True
    assert result.get("status") != "no_changes"
    assert len(transaction_calls) == 1
    assert nested_marker not in xml_path.read_bytes()


def test_translator_rewrites_when_existing_xml_is_malformed(tmp_path, monkeypatch):
    drive_root = tmp_path / "drive"
    _write_vendor_only_channel_map(drive_root, channel=1)
    assert LEDBlinkyTranslator.translate(drive_root=drive_root)["success"] is True

    xml_path = drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml"
    xml_path.write_bytes(b"<LEDBlinkyInputMap")
    transaction_calls = _track_transactional_writes(monkeypatch)

    result = LEDBlinkyTranslator.translate(drive_root=drive_root)

    assert result["success"] is True
    assert result.get("status") != "no_changes"
    assert len(transaction_calls) == 1
    assert ET.parse(xml_path).getroot().tag == "LEDBlinkyInputMap"


def test_translator_rewrites_for_xml_declaration_difference(tmp_path, monkeypatch):
    drive_root = tmp_path / "drive"
    _write_vendor_only_channel_map(drive_root, channel=1)
    assert LEDBlinkyTranslator.translate(drive_root=drive_root)["success"] is True

    xml_path = drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml"
    existing = xml_path.read_bytes()
    declaration_end = existing.index(b"\n") + 1
    changed = b'<?xml version="1.0" encoding="UTF-8"?>\n' + existing[declaration_end:]
    assert changed != existing
    xml_path.write_bytes(changed)
    transaction_calls = _track_transactional_writes(monkeypatch)

    result = LEDBlinkyTranslator.translate(drive_root=drive_root)

    assert result["success"] is True
    assert result.get("status") != "no_changes"
    assert len(transaction_calls) == 1
    assert xml_path.read_bytes().startswith(b'<?xml version="1.0" ?>')


@pytest.mark.parametrize("doctype_kind", ["internal", "external"])
def test_translator_fails_closed_for_dtd_declarations(tmp_path, monkeypatch, doctype_kind):
    drive_root = tmp_path / "drive"
    _write_vendor_only_channel_map(drive_root, channel=1)
    assert LEDBlinkyTranslator.translate(drive_root=drive_root)["success"] is True

    xml_path = drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml"
    existing = xml_path.read_bytes()
    declaration_end = existing.index(b"\n") + 1
    body = existing[declaration_end:]
    if doctype_kind == "internal":
        doctype = (
            b'<!DOCTYPE LEDBlinkyInputMap [<!ENTITY format "vendor-compatible">]>\n'
        )
        body = body.replace(
            b'format="vendor-compatible"',
            b'format="&format;"',
            1,
        )
    else:
        doctype = b'<!DOCTYPE LEDBlinkyInputMap SYSTEM "https://invalid.example/input-map.dtd">\n'
    xml_path.write_bytes(existing[:declaration_end] + doctype + body)
    transaction_calls = _track_transactional_writes(monkeypatch)

    result = LEDBlinkyTranslator.translate(drive_root=drive_root)

    assert result["success"] is True
    assert result.get("status") != "no_changes"
    assert len(transaction_calls) == 1
    assert b"<!DOCTYPE" not in xml_path.read_bytes()


def test_translator_rewrites_for_existing_xml_attribute_difference(tmp_path, monkeypatch):
    drive_root = tmp_path / "drive"
    _write_vendor_only_channel_map(drive_root, channel=1)
    assert LEDBlinkyTranslator.translate(drive_root=drive_root)["success"] is True

    xml_path = drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml"
    existing = xml_path.read_bytes()
    changed = existing.replace(
        b'format="vendor-compatible"',
        b'format="operator-modified"',
        1,
    )
    assert changed != existing
    xml_path.write_bytes(changed)
    transaction_calls = _track_transactional_writes(monkeypatch)

    result = LEDBlinkyTranslator.translate(drive_root=drive_root)

    assert result["success"] is True
    assert result.get("status") != "no_changes"
    assert len(transaction_calls) == 1
    assert ET.parse(xml_path).getroot().get("format") == "vendor-compatible"


def test_translator_rewrites_for_meaningful_xml_text_difference(tmp_path, monkeypatch):
    drive_root = tmp_path / "drive"
    _write_vendor_only_channel_map(drive_root, channel=1)
    assert LEDBlinkyTranslator.translate(drive_root=drive_root)["success"] is True

    xml_path = drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml"
    existing = xml_path.read_bytes()
    changed = existing.replace(b"<ledController", b"operator-owned-text<ledController", 1)
    assert changed != existing
    xml_path.write_bytes(changed)
    transaction_calls = _track_transactional_writes(monkeypatch)

    result = LEDBlinkyTranslator.translate(drive_root=drive_root)

    assert result["success"] is True
    assert result.get("status") != "no_changes"
    assert len(transaction_calls) == 1
    assert "operator-owned-text" not in "".join(ET.parse(xml_path).getroot().itertext())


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
    _write_active_chuck_profile(drive_root, player_count=4)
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
    _write_active_chuck_profile(drive_root)
    xml_dir = drive_root / "LEDBlinky"
    xml_dir.mkdir(parents=True)
    (xml_dir / "LEDBlinkyInputMap.xml").write_text(
        """<?xml version="1.0" ?>
<LEDBlinkyInputMap>
  <ledController type="1" id="1">
    <port number="1" label="P1_BUTTON1" type="S" inputCodes="|KEYCODE_LCONTROL|JOYCODE_1_BUTTON1" colorAdjust="0"/>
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
    _write_active_chuck_profile(drive_root)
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


def test_shared_legend_preview_and_apply_repairs_nonordinal_codes_transactionally(tmp_path):
    drive_root = tmp_path / "drive"
    profile = _write_shared_legend_fixture(drive_root)

    preview = LEDBlinkyTranslator.preview_shared_legend(drive_root)

    assert preview["ready"] is True
    assert preview["has_changes"] is True
    assert preview["mismatch_count"] == 15
    assert preview["settings_mismatch"] is True
    assert set(preview["targets"]) == {
        "LEDBlinky/LEDBlinkyInputMap.xml",
        "LEDBlinky/Settings.ini",
    }
    p1_button1 = next(
        entry for entry in preview["mismatches"] if entry["control"] == "P1_BUTTON1"
    )
    assert p1_button1["authoritative_code"] == "JOYCODE_1_BUTTON2"
    assert "KEYCODE_A" in p1_button1["after"]
    assert "MOUSECODE_1_BUTTON1" in p1_button1["after"]

    result = LEDBlinkyTranslator.apply_shared_legend(
        preview["preview_id"],
        drive_root=drive_root,
        updated_by="test",
    )

    assert result["status"] == "applied"
    assert result["physical_verified"] is False
    assert result["transaction"]["readback_verified"] is True
    assert result["transaction"]["audit_log_written"] is True
    assert LEDBlinkyTranslator.shared_legend_status(drive_root)["ready"] is True
    settings = (drive_root / "LEDBlinky" / "Settings.ini").read_text(encoding="utf-8")
    assert f"MameControllerFile={profile}" in settings
    root = ET.parse(drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml").getroot()
    p1_ports = [
        port
        for port in root.findall(".//port")
        if port.get("label") == "P1_BUTTON1"
    ]
    assert len(p1_ports) == 1
    assert (
        p1_ports[0].get("inputCodes")
        == "|KEYCODE_A|JOYCODE_1_BUTTON2|MOUSECODE_1_BUTTON1"
    )


def test_shared_legend_apply_rejects_stale_vendor_file(tmp_path):
    drive_root = tmp_path / "drive"
    _write_shared_legend_fixture(drive_root)
    preview = LEDBlinkyTranslator.preview_shared_legend(drive_root)
    settings = drive_root / "LEDBlinky" / "Settings.ini"
    settings.write_text(settings.read_text(encoding="utf-8") + "ExternalChange=1\n", encoding="utf-8")

    with pytest.raises(SharedLegendError, match="preview is stale"):
        LEDBlinkyTranslator.apply_shared_legend(
            preview["preview_id"],
            drive_root=drive_root,
            updated_by="test",
        )


def test_shared_legend_preview_blocks_ambiguous_controller_profile(tmp_path):
    drive_root = tmp_path / "drive"
    _write_shared_legend_fixture(drive_root)
    mame = drive_root / "Emulators" / "MAME"
    second = mame / "ctrlr" / "operator.cfg"
    second.write_text(
        (mame / "ctrlr" / "arcadeassistant_chuck.cfg").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (mame / "mame.ini").write_text(
        "ctrlrpath ctrlr\nctrlr arcadeassistant_chuck\nctrlr operator\n",
        encoding="utf-8",
    )

    preview = LEDBlinkyTranslator.preview_shared_legend(drive_root)

    assert preview["status"] == "blocked"
    assert preview["ready"] is False
    assert preview["blocker_codes"] == ["controller_profile_not_ready"]
