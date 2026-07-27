import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.services.blinky_constitution import (
    BLINKY_CAPABILITY_REGISTRY,
    BLINKY_TEMPLATE_LIBRARY,
    BlinkyCapabilityFault,
    detect_direct_template,
    enforce_capability_action,
    capability_tier_summary,
    reject_voice_write,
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

    assert "channel mapping" in master.lower() or "ledblinky" in master.lower()
    assert "button lights" in customer.lower()
    assert master != customer


@pytest.mark.parametrize(
    ("text", "target_gem"),
    [
        ("my encoder board input is broken", "Controls"),
        ("fix my light gun aim", "Gunner"),
        ("my PCSX2 gamepad config is wrong", "Wiz"),
        ("LaunchBox platform XML looks off", "LoRa"),
        ("show me system health logs", "Doc"),
        ("change the voice identity", "Vicky"),
    ],
)
def test_routing_triggers_map_to_owner_gems(text, target_gem):
    routed = route_for_text(text, mode="voice", session_audience="customer")

    assert routed is not None
    assert routed["targetGem"] == target_gem
    assert "belongs" in routed["message"] or "lane" in routed["message"]


def test_capability_discovery_direct_template_lists_registry():
    direct = detect_direct_template(
        "what can you do?",
        mode="chat",
        session_audience="master_prep",
    )

    assert direct is not None
    assert direct["situation"] == "capability_discovery"
    assert "led.profile.apply" in direct["message"]
    assert "led.test_pattern" in direct["message"]
    assert "led.status" in direct["message"]


def test_per_player_lighting_request_returns_v1_boundary_template():
    direct = detect_direct_template(
        "can I have a different color for each player?",
        mode="chat",
        session_audience="customer",
    )

    assert direct is not None
    assert direct["situation"] == "profile_specific_lighting_request"
    assert "one lighting setup" in direct["message"].lower() or "roadmap" in direct["message"].lower()


def test_voice_mode_rejects_writable_apply():
    with pytest.raises(BlinkyCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="led.profile.apply",
            action="apply",
            mode="voice",
            session_audience="customer",
        )

    assert exc_info.value.code == "voice_mode_write_rejected"
    assert "confirm" in exc_info.value.message.lower()


def test_confirmed_voice_mode_allows_writable_apply():
    enforce_capability_action(
        capability_id="led.profile.apply",
        action="apply",
        mode="voice",
        session_audience="customer",
        confirmed=True,
    )


def test_voice_mode_rejects_writable_delete():
    with pytest.raises(BlinkyCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="led.channel.apply",
            action="delete",
            mode="voice",
            session_audience="master_prep",
        )

    assert exc_info.value.code == "voice_mode_write_rejected"


def test_voice_mode_allows_ephemeral_test_pattern():
    enforce_capability_action(
        capability_id="led.test_pattern",
        action="test",
        mode="voice",
        session_audience="customer",
    )


def test_voice_mode_allows_ephemeral_brightness():
    enforce_capability_action(
        capability_id="led.brightness",
        action="set",
        mode="voice",
        session_audience="master_prep",
    )


def test_voice_mode_allows_ephemeral_voice_amplitude():
    enforce_capability_action(
        capability_id="led.voice_amplitude",
        action="set",
        mode="voice",
        session_audience="customer",
    )


def test_voice_mode_allows_pattern_run():
    enforce_capability_action(
        capability_id="led.pattern_run",
        action="run",
        mode="voice",
        session_audience="customer",
    )


def test_voice_mode_allows_roll_call():
    enforce_capability_action(
        capability_id="led.roll_call",
        action="run",
        mode="voice",
        session_audience="customer",
    )


def test_voice_mode_allows_led_proof_start_and_record():
    enforce_capability_action(
        capability_id="led.diagnostic_proof.start",
        action="start",
        mode="voice",
        session_audience="customer",
    )
    enforce_capability_action(
        capability_id="led.diagnostic_proof.record",
        action="record",
        mode="voice",
        session_audience="customer",
    )


def test_chat_mode_allows_writable_apply():
    enforce_capability_action(
        capability_id="led.profile.apply",
        action="apply",
        mode="chat",
        session_audience="customer",
    )


def test_chat_mode_allows_game_profile_apply():
    enforce_capability_action(
        capability_id="led.game_profile.apply",
        action="apply",
        mode="chat",
        session_audience="master_prep",
    )


def test_chat_mode_allows_remember_game_design_apply():
    enforce_capability_action(
        capability_id="led.design.remember_game",
        action="apply",
        mode="chat",
        session_audience="master_prep",
    )


def test_readable_capability_rejects_writes():
    with pytest.raises(BlinkyCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="led.status",
            action="apply",
            mode="chat",
            session_audience="customer",
        )
    assert exc_info.value.code == "write_not_allowed_for_capability"


def test_ephemeral_capability_rejects_persistent_write_action():
    with pytest.raises(BlinkyCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="led.test_pattern",
            action="apply",
            mode="chat",
            session_audience="customer",
        )
    assert exc_info.value.code == "write_not_allowed_for_capability"


def test_route_only_capability_rejects_writes():
    with pytest.raises(BlinkyCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="controls.cabinet_mapping",
            action="apply",
            mode="chat",
            session_audience="customer",
        )
    assert exc_info.value.code == "write_not_allowed_for_capability"


def test_unknown_capability_raises():
    with pytest.raises(BlinkyCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="led.does_not_exist",
            action="apply",
            mode="chat",
            session_audience="customer",
        )
    assert exc_info.value.code == "unknown_capability"


def test_reject_voice_write_helper_blocks_voice():
    with pytest.raises(BlinkyCapabilityFault) as exc_info:
        reject_voice_write("voice", "profile.apply")
    assert exc_info.value.code == "voice_mode_write_rejected"


def test_reject_voice_write_helper_allows_confirmed_voice():
    reject_voice_write("voice", "profile.apply", confirmed=True)


def test_reject_voice_write_helper_allows_chat():
    reject_voice_write("chat", "profile.apply")


def test_capability_tier_summary_has_four_classes():
    tiers = capability_tier_summary()
    assert "writable" in tiers
    assert "ephemeral" in tiers
    assert "readable" in tiers
    assert "route_only" in tiers
    assert "diagnostic_evidence" in tiers
    assert "led.profile.apply" in tiers["writable"]
    assert "led.design.remember_game" in tiers["writable"]
    assert "led.device_doctor.repair" in tiers["writable"]
    assert "led.blinky_export.sync" in tiers["writable"]
    assert "led.test_pattern" in tiers["ephemeral"]
    assert "led.roll_call" in tiers["ephemeral"]
    assert "led.diagnostic_proof.start" in tiers["ephemeral"]
    assert "led.diagnostic_proof.record" in tiers["diagnostic_evidence"]
    assert "led.status" in tiers["readable"]
    assert "led.appliance_readiness" in tiers["readable"]
    assert "led.blinky_export.status" in tiers["readable"]
    assert "led.diagnostic_proof.history" in tiers["readable"]
    assert "controls.cabinet_mapping" in tiers["route_only"]


def test_blinky_target_hints_use_mounted_local_gateway_routes():
    natural_fit_target = (
        BLINKY_CAPABILITY_REGISTRY["led.natural_fit.collection.apply"]["targetHint"]
    )
    assert (
        natural_fit_target
        == "POST /api/local/controller/natural-fit/preview then /apply"
    )

    for capability_id, capability in BLINKY_CAPABILITY_REGISTRY.items():
        target_hint = capability.get("targetHint")
        if not target_hint:
            continue
        assert "/api/led/" not in target_hint, capability_id
        assert (
            "/api/local/led/" in target_hint
            or "/api/local/blinky/" in target_hint
            or target_hint == natural_fit_target
        ), capability_id


def test_all_templates_exist_for_modes_and_audiences():
    for situation, mode_map in BLINKY_TEMPLATE_LIBRARY.items():
        assert set(mode_map) == {"chat", "voice"}, situation
        for mode in ["chat", "voice"]:
            assert set(mode_map[mode]) == {"master_prep", "customer"}, f"{situation}.{mode}"
            for audience in ["master_prep", "customer"]:
                assert mode_map[mode][audience].strip()


def test_six_handoff_templates_present():
    expected = {
        "handoff_controls",
        "handoff_wiz",
        "handoff_gunner",
        "handoff_lora",
        "handoff_vicky",
        "handoff_doc",
    }
    assert expected.issubset(set(BLINKY_TEMPLATE_LIBRARY.keys()))
