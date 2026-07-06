from backend.services.encoder_board_registry import (
    build_board_candidates,
    get_encoder_board_profile,
    match_encoder_board_candidates,
    select_primary_authority,
)


def test_pactotech_2000t_registry_topology_is_cabinet_authoritative():
    candidates = match_encoder_board_candidates(
        {
            "vid": "0x045e",
            "pid": "0x028e",
            "name": "Xbox 360 Controller for Windows",
            "xinput_interfaces": ["IG_00", "IG_01"],
            "detection_source": "windows_pnp_xinput_topology",
        },
        include_fallback=True,
    )

    candidate = candidates[0]
    assert candidate["registry_id"] == "pactotech_2000t"
    assert candidate["board_class"] == "cabinet_encoder"
    assert candidate["players_supported"] == 2
    assert candidate["confidence"] == 0.98
    assert candidate["authority_status"] == "cabinet_authoritative"
    assert candidate["evidence"]["vid_pid"] == "045e:028e"


def test_pactotech_4000t_registry_topology_rule_is_represented():
    candidates = match_encoder_board_candidates(
        {
            "vid_pid": "045e:028e",
            "xinput_interfaces": ["IG_00", "IG_01", "IG_02", "IG_03"],
            "detection_source": "windows_pnp_xinput_topology",
        },
        include_fallback=True,
    )

    candidate = candidates[0]
    assert candidate["registry_id"] == "pactotech_4000t"
    assert candidate["players_supported"] == 4
    assert candidate["authority_status"] == "cabinet_authoritative"


def test_brook_profile_is_fight_stick_not_cabinet_authoritative_by_default():
    profile = get_encoder_board_profile("brook_generic_fighting_board")

    assert profile["board_class"] == "fight_stick_encoder"
    assert profile["operator_declaration_required"] is True
    assert profile["cabinet_authoritative"] == "declaration_required"


def test_brook_hint_candidate_requires_declaration():
    candidates = match_encoder_board_candidates(
        {
            "vid_pid": "0c12:0ef8",
            "name": "Brook Universal Fighting Board",
            "manufacturer": "Brook",
        },
        include_fallback=True,
    )

    candidate = candidates[0]
    assert candidate["family"] == "Brook"
    assert candidate["board_class"] == "fight_stick_encoder"
    assert candidate["authority_status"] == "declaration_required"
    assert candidate["requires_operator_declaration"] is True


def test_zero_delay_generic_encoder_requires_declaration():
    candidates = match_encoder_board_candidates(
        {
            "name": "DragonRise Inc. Generic USB Joystick",
            "manufacturer": "DragonRise",
            "interface": "hid",
        },
        include_fallback=True,
    )

    candidate = candidates[0]
    assert candidate["registry_id"] == "zero_delay_generic_usb_encoder"
    assert candidate["authority_status"] == "declaration_required"
    assert candidate["requires_operator_declaration"] is True


def test_unknown_hid_fallback_is_never_authoritative_automatically():
    candidates = match_encoder_board_candidates(
        {
            "name": "Mystery HID Board",
            "manufacturer": "Unknown",
            "device_id": r"HID\VID_1111&PID_2222\ABC",
        },
        include_fallback=True,
    )

    candidate = candidates[0]
    assert candidate["registry_id"] == "unknown_arcade_encoder_fallback"
    assert candidate["authority_status"] == "declaration_required"
    assert candidate["cabinet_authoritative"] == "never_automatic"


def test_board_candidates_include_shape_and_primary_authority():
    candidates = build_board_candidates(
        [
            {
                "vid": "0x045e",
                "pid": "0x028e",
                "name": "PactoTech 2000T",
                "xinput_interfaces": ["IG_00", "IG_01"],
                "detection_source": "windows_pnp_xinput_topology",
            }
        ]
    )
    selected = select_primary_authority(candidates)

    assert selected["registry_id"] == "pactotech_2000t"
    assert selected["evidence"]["xinput_interfaces"] == ["IG_00", "IG_01"]
    assert "confidence" in selected
    assert "raw_descriptor_details" in selected
    assert selected["authority_status"] == "cabinet_authoritative"


def test_raw_hid_peripherals_do_not_create_unknown_encoder_candidates():
    candidates = build_board_candidates(
        [],
        [
            {
                "vid": "0x046d",
                "pid": "0x0ab7",
                "product": "Blue Microphones",
                "manufacturer": "Generic",
                "interface": "hid",
            }
        ],
    )

    assert candidates == []


def test_chuck_candidate_raw_hid_can_create_unknown_declaration_candidate():
    candidates = build_board_candidates(
        [],
        [
            {
                "vid": "0x3554",
                "pid": "0xfa09",
                "product": "USB Input Device",
                "manufacturer": "Windows",
                "interface": "windows_pnp_hid",
                "requires_operator_declaration": True,
            }
        ],
    )

    assert candidates
    assert candidates[0]["registry_id"] == "unknown_arcade_encoder_fallback"
    assert candidates[0]["authority_status"] == "declaration_required"
