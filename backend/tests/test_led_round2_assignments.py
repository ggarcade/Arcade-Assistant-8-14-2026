import json

import pytest

from backend.services.led_lighting_assignments import (
    LEDLightingAssignmentError,
    LEDLightingAssignmentService,
    _PREVIEWS,
)


VENDOR_XML = (
    '<?xml version="1.0"?>\r\n<dat>\r\n'
    '  <emulator emuname="MAME" emuDesc="MAME">\r\n  </emulator>\r\n'
    '  <emulator emuname="OTHER" emuDesc="">\r\n'
    '    <controlGroup groupName="DEFAULT" voice="" numPlayers="2" alternating="0">\r\n'
    '    </controlGroup>\r\n'
    '  </emulator>\r\n</dat>\r\n'
)


def _service(tmp_path):
    root = tmp_path / "drive"
    (root / "config" / "mappings").mkdir(parents=True)
    (root / "configs" / "ledblinky" / "profiles").mkdir(parents=True)
    (root / "LEDBlinky").mkdir(parents=True)
    (root / "LaunchBox" / "Data" / "Platforms").mkdir(parents=True)
    (root / "config" / "mappings" / "controls.json").write_text(
        json.dumps({"mappings": {"p1.button1": {"pin": 1}}}), encoding="utf-8"
    )
    (root / "configs" / "ledblinky" / "led_channels.json").write_text(
        json.dumps({"channels": {"p1.button1": {"device_id": "fixture", "channel": 1}}}),
        encoding="utf-8",
    )
    (root / "configs" / "ledblinky" / "profiles" / "red.json").write_text(
        json.dumps(
            {
                "profile_name": "red",
                "scope": "profile",
                "buttons": {"p1.button1": {"color": "#FF0000"}},
            }
        ),
        encoding="utf-8",
    )
    (root / "LEDBlinky" / "LEDBlinkyControls.xml").write_bytes(VENDOR_XML.encode("utf-8"))
    manifest = {"sanctioned_paths": ["config", "configs", ".aa"]}
    return root, LEDLightingAssignmentService(root, manifest)


def test_game_preview_confirm_is_profile_scoped_and_atomic(tmp_path):
    root, service = _service(tmp_path)
    game = {"id": "galaga-id", "title": "Galaga", "platform": "Arcade MAME", "rom": "galaga"}
    preview = service.create_game_preview(
        game=game,
        profile_name="red",
        user_profile_id="bobby",
        user_profile_name="Bobby",
    )
    assert preview["ready"] is True
    assert preview["vendor_lane"] == "MAME"
    assert len(preview["writes"]) == 2

    result = service.apply_preview(
        preview_id=preview["preview_id"],
        confirmed=True,
        updated_by="cabinet-test",
        expected_kind="game",
    )
    assert result["status"] == "published"
    controls = (root / "LEDBlinky" / "LEDBlinkyControls.xml").read_text(encoding="utf-8")
    assert 'groupName="galaga"' in controls
    assert 'color="48,0,0"' in controls
    state = json.loads((root / "configs" / "ledblinky" / "game_profiles.json").read_text())
    assert state["bindings"][0]["user_profile_id"] == "bobby"
    assert state["bindings"][0]["publication_state"] == "published"
    assert state["published_groups"]["MAME::galaga"]["owner_type"] == "game"


def test_game_apply_rejects_expired_and_stale_previews(tmp_path):
    root, service = _service(tmp_path)
    game = {"id": "galaga-id", "title": "Galaga", "platform": "Arcade", "rom": "galaga"}
    expired = service.create_game_preview(
        game=game,
        profile_name="red",
        user_profile_id="bobby",
        user_profile_name="Bobby",
    )
    _PREVIEWS[expired["preview_id"]]["created_at"] = 0
    with pytest.raises(LEDLightingAssignmentError, match="expired"):
        service.apply_preview(
            preview_id=expired["preview_id"], confirmed=True, updated_by="test", expected_kind="game"
        )

    stale = service.create_game_preview(
        game=game,
        profile_name="red",
        user_profile_id="bobby",
        user_profile_name="Bobby",
    )
    vendor_path = root / "LEDBlinky" / "LEDBlinkyControls.xml"
    vendor_path.write_bytes(vendor_path.read_bytes() + b"<!-- external edit -->")
    with pytest.raises(LEDLightingAssignmentError, match="stale"):
        service.apply_preview(
            preview_id=stale["preview_id"], confirmed=True, updated_by="test", expected_kind="game"
        )
    assert not (root / "configs" / "ledblinky" / "game_profiles.json").exists()


def test_game_apply_rejects_mismatched_profile_identity(tmp_path):
    _root, service = _service(tmp_path)
    preview = service.create_game_preview(
        game={"id": "galaga-id", "title": "Galaga", "platform": "Arcade", "rom": "galaga"},
        profile_name="red",
        user_profile_id="bobby",
        user_profile_name="Bobby",
    )
    with pytest.raises(LEDLightingAssignmentError, match="identity mismatch"):
        service.apply_preview(
            preview_id=preview["preview_id"],
            confirmed=True,
            updated_by="test",
            expected_kind="game",
            expected_identity={"game_id": "galaga-id", "user_profile_id": "sarah"},
        )


def test_platform_preview_enumerates_other_roms_and_skips_game_override(tmp_path):
    root, service = _service(tmp_path)
    platform_xml = root / "LaunchBox" / "Data" / "Platforms" / "Super Nintendo.xml"
    platform_xml.write_text(
        "<LaunchBox>"
        "<Game><ID>one</ID><Title>One</Title><ApplicationPath>Games\\One.sfc</ApplicationPath></Game>"
        "<Game><ID>two</ID><Title>Two</Title><ApplicationPath>Games\\Two.sfc</ApplicationPath></Game>"
        "</LaunchBox>",
        encoding="utf-8",
    )
    state_path = root / "configs" / "ledblinky" / "game_profiles.json"
    state_path.write_text(
        json.dumps(
            {
                "version": 2,
                "bindings": [
                    {
                        "game_id": "one",
                        "profile_name": "red",
                        "user_profile_id": "bobby",
                    }
                ],
                "platform_schemes": [],
                "published_groups": {},
            }
        ),
        encoding="utf-8",
    )

    preview = service.create_platform_preview(
        platform="Super Nintendo",
        profile_name="red",
        user_profile_id="bobby",
        user_profile_name="Bobby",
        operation="apply",
    )
    assert preview["ready"] is True
    assert preview["games_requested"] == 2
    assert preview["games_changed"] == 1
    assert preview["skipped"][0]["id"] == "one"
    assert preview["vendor_lane"] == "OTHER"
    assert any(item["rom"] == "Two" for item in preview["conversions"])

    service.apply_preview(
        preview_id=preview["preview_id"], confirmed=True, updated_by="test", expected_kind="platform"
    )
    controls = (root / "LEDBlinky" / "LEDBlinkyControls.xml").read_text(encoding="utf-8")
    assert 'groupName="Two"' in controls
    assert 'inputCodes="|KEYCODE_LCONTROL|JOYCODE_1_BUTTON1"' in controls
    assert 'groupName="One"' not in controls


def test_platform_operator_collision_blocks_entire_preview(tmp_path):
    root, service = _service(tmp_path)
    (root / "LaunchBox" / "Data" / "Platforms" / "Nintendo.xml").write_text(
        "<LaunchBox><Game><ID>one</ID><Title>One</Title>"
        "<ApplicationPath>Games\\One.nes</ApplicationPath></Game></LaunchBox>",
        encoding="utf-8",
    )
    vendor = root / "LEDBlinky" / "LEDBlinkyControls.xml"
    operator_group = (
        '<controlGroup groupName="One" voice="Operator" numPlayers="1" alternating="0">'
        '<player number="1"><control name="P1_BUTTON1" voice="Fire" color="Red" '
        'inputCodes="|KEYCODE_LCONTROL"/></player></controlGroup>'
    )
    vendor.write_text(
        service.vendor._replace_or_insert(VENDOR_XML, "OTHER", "One", operator_group),
        encoding="utf-8",
        newline="",
    )
    preview = service.create_platform_preview(
        platform="Nintendo",
        profile_name="red",
        user_profile_id="bobby",
        user_profile_name="Bobby",
        operation="apply",
    )
    assert preview["ready"] is False
    assert preview["writes"] == []
    assert "operator-owned" in preview["blockers"][0]


def test_game_override_removal_restores_same_profile_platform_scheme(tmp_path):
    root, service = _service(tmp_path)
    (root / "configs" / "ledblinky" / "profiles" / "blue.json").write_text(
        json.dumps(
            {
                "profile_name": "blue",
                "scope": "profile",
                "buttons": {"p1.button1": {"color": "#0000FF"}},
            }
        ),
        encoding="utf-8",
    )
    (root / "LaunchBox" / "Data" / "Platforms" / "Nintendo.xml").write_text(
        "<LaunchBox><Game><ID>one</ID><Title>One</Title>"
        "<ApplicationPath>Games\\One.nes</ApplicationPath></Game></LaunchBox>",
        encoding="utf-8",
    )

    platform = service.create_platform_preview(
        platform="Nintendo",
        profile_name="red",
        user_profile_id="bobby",
        user_profile_name="Bobby",
        operation="apply",
    )
    service.apply_preview(
        preview_id=platform["preview_id"],
        confirmed=True,
        updated_by="test",
        expected_kind="platform",
    )
    game = {"id": "one", "title": "One", "platform": "Nintendo", "rom": "One"}
    override = service.create_game_preview(
        game=game,
        profile_name="blue",
        user_profile_id="bobby",
        user_profile_name="Bobby",
    )
    service.apply_preview(
        preview_id=override["preview_id"],
        confirmed=True,
        updated_by="test",
        expected_kind="game",
    )
    assert 'color="0,0,48"' in (root / "LEDBlinky" / "LEDBlinkyControls.xml").read_text()

    removal = service.create_game_preview(
        game=game,
        profile_name=None,
        user_profile_id="bobby",
        user_profile_name="Bobby",
        operation="remove",
    )
    service.apply_preview(
        preview_id=removal["preview_id"],
        confirmed=True,
        updated_by="test",
        expected_kind="game",
    )
    controls = (root / "LEDBlinky" / "LEDBlinkyControls.xml").read_text()
    state = json.loads((root / "configs" / "ledblinky" / "game_profiles.json").read_text())
    assert 'color="48,0,0"' in controls
    assert state["published_groups"]["OTHER::one"]["owner_type"] == "platform"
