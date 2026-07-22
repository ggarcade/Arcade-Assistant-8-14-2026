import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.services.chuck_constitution import (
    CHUCK_CAPABILITY_REGISTRY,
    CHUCK_TEMPLATE_LIBRARY,
    ChuckCapabilityFault,
    detect_direct_template,
    enforce_capability_action,
    resolve_template,
    route_for_text,
)


def test_template_resolver_selects_session_audience_variant():
    master = resolve_template(
        "capability_discovery",
        mode="chat",
        session_audience="master_prep",
    )
    customer = resolve_template(
        "capability_discovery",
        mode="chat",
        session_audience="customer",
    )

    assert "controls.json" in master
    assert "cabinet controls" in customer
    assert master != customer


@pytest.mark.parametrize(
    ("text", "target_gem"),
    [
        ("make the LED buttons match player one", "Blinky"),
        ("fix my light gun aim", "Gunner"),
        ("my PCSX2 controller is wrong", "Wiz"),
        ("LaunchBox platform XML looks off", "LoRa"),
        ("show me system health logs", "Doc"),
        ("high score is missing", "Sam"),
        ("change the voice identity", "Vicky"),
    ],
)
def test_routing_triggers_map_to_owner_gems(text, target_gem):
    routed = route_for_text(text, mode="voice", session_audience="customer")

    assert routed is not None
    assert routed["targetGem"] == target_gem
    assert "belongs" in routed["message"] or "lane" in routed["message"]


@pytest.mark.parametrize(
    ("text", "mode", "session_audience"),
    [
        ("configure Demul controls", "chat", "master_prep"),
        ("fix Flycast controller config", "voice", "customer"),
        ("Naomi gun calibration is off", "chat", "customer"),
        ("Atomiswave shooter trigger config", "voice", "master_prep"),
    ],
)
def test_d7_demul_flycast_and_gun_config_asks_route_to_gunner(text, mode, session_audience):
    routed = route_for_text(text, mode=mode, session_audience=session_audience)

    assert routed is not None
    assert routed["targetGem"] == "Gunner"
    assert routed["reason"] == "light_gun"
    assert "Gunner" in routed["message"] or "light-gun" in routed["message"] or "light guns" in routed["message"]


@pytest.mark.parametrize(
    "text",
    [
        "configure mame controls",
        "configure mame gamepad controls",
        "configure model2 buttons",
        "configure supermodel inputs",
    ],
)
def test_chuck_owned_arcade_lane_asks_do_not_handoff(text):
    assert route_for_text(text, mode="chat", session_audience="customer") is None


@pytest.mark.parametrize(
    "text",
    [
        "configure RetroArch for SNES console games",
        "fix the handheld RetroArch gamepad profile",
    ],
)
def test_console_retroarch_asks_still_route_to_wiz(text):
    routed = route_for_text(text, mode="chat", session_audience="customer")

    assert routed is not None
    assert routed["targetGem"] == "Wiz"


def test_retroarch_arcade_is_not_claimed_as_a_fifth_chuck_lane():
    routed = route_for_text(
        "preview RetroArch-Arcade controls",
        mode="chat",
        session_audience="customer",
    )

    assert routed is not None
    assert routed["targetGem"] == "Wiz"


def test_direct_capability_discovery_uses_template_without_ai():
    direct = detect_direct_template(
        "what can you do?",
        mode="chat",
        session_audience="master_prep",
    )

    assert direct is not None
    assert direct["situation"] == "capability_discovery"
    assert "controls.cabinet_mapping_global" in direct["message"]
    assert "mame" in direct["message"]
    assert "demul" not in direct["message"].lower()
    assert "flycast_arcade" not in direct["message"]


def test_registry_keeps_exactly_four_native_arcade_lanes():
    assert CHUCK_CAPABILITY_REGISTRY["controls.configure_all"]["targetHint"] == (
        "mame, mame_gamepad, model2, supermodel"
    )
    for lane_id in ["mame", "mame_gamepad", "model2", "supermodel"]:
        assert lane_id in CHUCK_CAPABILITY_REGISTRY
    assert "retroarch_arcade" not in CHUCK_CAPABILITY_REGISTRY
    assert "demul" not in CHUCK_CAPABILITY_REGISTRY
    assert "flycast_arcade" not in CHUCK_CAPABILITY_REGISTRY


def test_voice_input_test_uses_structured_read_only_action():
    direct = detect_direct_template(
        "test P1 button 1",
        mode="voice",
        session_audience="customer",
    )

    assert direct is not None
    assert direct["situation"] == "input_test"
    assert "controls.input_test" in direct["message"]
    assert '"expected_control_key": "p1.button1"' in direct["message"]
    assert "Listening. Press P1 Button 1 now." in direct["message"]


def test_chat_input_test_does_not_auto_template():
    direct = detect_direct_template(
        "test P1 button 1",
        mode="chat",
        session_audience="customer",
    )

    assert direct is None


def test_voice_mode_rejects_write_actions():
    with pytest.raises(ChuckCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="controls.cabinet_mapping_global",
            action="apply",
            mode="voice",
            session_audience="customer",
        )

    assert exc_info.value.code == "voice_mode_write_rejected"
    assert "Switch to chat" in exc_info.value.message


def test_input_test_capability_is_read_only_and_voice_allowed():
    capability = CHUCK_CAPABILITY_REGISTRY["controls.input_test"]

    assert capability["access"] == "readable"
    assert capability["safetyStatus"] == "read_only_guided_diagnostic_no_config_writes"
    enforce_capability_action(
        capability_id="controls.input_test",
        action="start",
        mode="voice",
        session_audience="customer",
    )
    enforce_capability_action(
        capability_id="controls.input_test",
        action="cancel",
        mode="voice",
        session_audience="customer",
    )


def test_chat_mode_allows_registered_write_actions():
    enforce_capability_action(
        capability_id="controls.cabinet_mapping_global",
        action="apply",
        mode="chat",
        session_audience="customer",
    )


def test_readable_and_route_only_capabilities_reject_writes():
    for capability_id in ["mame", "controls.input_test", "led.blinky"]:
        with pytest.raises(ChuckCapabilityFault) as exc_info:
            enforce_capability_action(
                capability_id=capability_id,
                action="apply",
                mode="chat",
                session_audience="customer",
            )
        assert exc_info.value.code == "write_not_allowed_for_capability"


def test_all_templates_exist_for_modes_and_audiences():
    for situation, mode_map in CHUCK_TEMPLATE_LIBRARY.items():
        assert set(mode_map) == {"chat", "voice"}, situation
        for mode in ["chat", "voice"]:
            assert set(mode_map[mode]) == {"master_prep", "customer"}, f"{situation}.{mode}"
            for audience in ["master_prep", "customer"]:
                assert mode_map[mode][audience].strip()
