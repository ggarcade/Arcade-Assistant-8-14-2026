from backend.services.chuck_encoder_catalog import (
    load_encoder_catalog,
    validate_encoder_catalog_entries,
)


def valid_entry(**overrides):
    entry = {
        "vid": "0xD209",
        "pid": "0x0501",
        "vendor": "Ultimarc",
        "product_name": "Ultimarc I-PAC2",
        "board_type": "keyboard_encoder",
        "category": "arcade_encoder",
        "confidence": 0.95,
        "modes": {"shift": True},
        "registry_id": "ultimarc_ipac2_test",
        "evidence_level": "legacy_catalog",
        "evidence_source": "Test fixture migrated from the known Chuck catalog.",
        "recommended_for_chuck": True,
        "requires_operator_declaration": False,
    }
    entry.update(overrides)
    return entry


def test_current_encoder_catalog_loads_as_ready():
    result = load_encoder_catalog()

    assert result["status"] == "ready"
    assert result["count"] >= 10
    assert not result["errors"]


def test_invalid_vid_pid_blocks_catalog():
    result = validate_encoder_catalog_entries([
        valid_entry(vid="not-hex"),
    ])

    assert result["status"] == "blocked"
    assert any("VID/PID" in error for error in result["errors"])


def test_duplicate_vid_pid_blocks_catalog():
    result = validate_encoder_catalog_entries([
        valid_entry(registry_id="board_one"),
        valid_entry(registry_id="board_two", product_name="Duplicate I-PAC"),
    ])

    assert result["status"] == "blocked"
    assert any("duplicate VID/PID" in error for error in result["errors"])


def test_placeholder_stub_entries_are_not_authoritative():
    result = validate_encoder_catalog_entries([
        valid_entry(
            vid="0x1234",
            pid="0x5678",
            vendor="Placeholder",
            product_name="Stub Encoder",
            registry_id="placeholder_stub",
            recommended_for_chuck=True,
        ),
    ])

    assert result["status"] == "blocked"
    assert any("placeholder" in error.lower() or "stub" in error.lower() for error in result["errors"])


def test_xinput_spoofed_entries_require_operator_declaration():
    result = validate_encoder_catalog_entries([
        valid_entry(
            vid="0x045E",
            pid="0x028E",
            vendor="Microsoft / Pacto",
            product_name="Xbox 360 / XInput-Spoofed Arcade Encoder",
            registry_id="xinput_spoofed_without_declaration",
            evidence_level="compatibility_hint",
            evidence_source="XInput compatibility fixture that needs topology proof.",
            recommended_for_chuck=True,
            requires_operator_declaration=False,
        ),
    ])

    assert result["status"] == "blocked"
    assert any("XInput-spoofed" in error for error in result["errors"])
