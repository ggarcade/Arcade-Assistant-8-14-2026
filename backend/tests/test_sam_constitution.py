import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.services.sam_constitution import (
    SAM_TEMPLATE_LIBRARY,
    SamCapabilityFault,
    capability_tier_summary,
    detect_direct_template,
    enforce_capability_action,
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

    assert "scores" in master.lower()
    assert "tournaments" in customer.lower()
    assert master != customer


@pytest.mark.parametrize(
    ("text", "target_gem"),
    [
        ("my encoder board for controls.json is broken", "Chuck"),
        ("my dolphin gamepad config is wrong", "Wiz"),
        ("fix my light gun aim", "Gunner"),
        ("LaunchBox platform XML looks off", "LoRa"),
        ("the button lights are wrong", "Blinky"),
        ("change the voice identity", "Vicky"),
        ("show me system health", "Doc"),
        ("who made this game, some trivia please", "Dewey"),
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
    assert "sam.score_submit" in direct["message"]
    assert "sam.leaderboard" in direct["message"]
    assert "sam.player_session" in direct["message"]


def test_live_score_question_returns_live_truth_template():
    direct = detect_direct_template(
        "is the score live?",
        mode="chat",
        session_audience="customer",
    )

    assert direct is not None
    assert direct["situation"] == "live_score_truth"
    assert "live" in direct["message"].lower()


def test_voice_save_request_returns_chat_only_template():
    direct = detect_direct_template(
        "just save that score",
        mode="voice",
        session_audience="customer",
    )

    assert direct is not None
    assert direct["situation"] == "voice_mode_write_request"
    assert "chat" in direct["message"].lower()


def test_voice_mode_rejects_writable_apply():
    with pytest.raises(SamCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="sam.score_submit",
            action="apply",
            mode="voice",
            session_audience="customer",
        )

    assert exc_info.value.code == "voice_mode_write_rejected"
    assert "Switch to chat" in exc_info.value.message


def test_voice_mode_rejects_hidden_score_delete():
    with pytest.raises(SamCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="sam.hidden_scores",
            action="delete",
            mode="voice",
            session_audience="master_prep",
        )

    assert exc_info.value.code == "voice_mode_write_rejected"


def test_voice_mode_allows_session_start():
    # A play session is operational state, not score truth, so voice is allowed.
    enforce_capability_action(
        capability_id="sam.player_session",
        action="start",
        mode="voice",
        session_audience="customer",
    )


def test_voice_mode_allows_session_end():
    enforce_capability_action(
        capability_id="sam.player_session",
        action="end",
        mode="voice",
        session_audience="master_prep",
    )


def test_voice_mode_allows_readable_read():
    enforce_capability_action(
        capability_id="sam.leaderboard",
        action="read",
        mode="voice",
        session_audience="customer",
    )


def test_voice_mode_allows_writable_preview():
    # Preview never writes, so voice may stage it before a chat confirmation.
    enforce_capability_action(
        capability_id="sam.score_submit",
        action="preview",
        mode="voice",
        session_audience="customer",
    )


def test_chat_mode_allows_writable_apply():
    enforce_capability_action(
        capability_id="sam.tournament_create",
        action="apply",
        mode="chat",
        session_audience="master_prep",
    )


def test_readable_capability_rejects_writes():
    with pytest.raises(SamCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="sam.leaderboard",
            action="apply",
            mode="chat",
            session_audience="customer",
        )
    assert exc_info.value.code == "write_not_allowed_for_capability"


def test_session_capability_rejects_persistent_write_action():
    with pytest.raises(SamCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="sam.player_session",
            action="apply",
            mode="chat",
            session_audience="customer",
        )
    assert exc_info.value.code == "write_not_allowed_for_capability"


def test_route_only_capability_rejects_writes():
    with pytest.raises(SamCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="sam.autosubmit",
            action="apply",
            mode="chat",
            session_audience="customer",
        )
    assert exc_info.value.code == "write_not_allowed_for_capability"


def test_unknown_capability_raises():
    with pytest.raises(SamCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="sam.does_not_exist",
            action="apply",
            mode="chat",
            session_audience="customer",
        )
    assert exc_info.value.code == "unknown_capability"


def test_reject_voice_write_helper_blocks_voice():
    with pytest.raises(SamCapabilityFault) as exc_info:
        reject_voice_write("voice", "sam.score_submit.apply")
    assert exc_info.value.code == "voice_mode_write_rejected"


def test_reject_voice_write_helper_allows_chat():
    reject_voice_write("chat", "sam.score_submit.apply")


def test_capability_tier_summary_has_four_classes():
    tiers = capability_tier_summary()
    assert set(["readable", "session", "writable", "route_only"]).issubset(set(tiers))
    assert "sam.score_submit" in tiers["writable"]
    assert "sam.leaderboard" in tiers["readable"]
    assert "sam.player_session" in tiers["session"]
    assert "sam.autosubmit" in tiers["route_only"]
    assert "controls.cabinet_mapping" in tiers["route_only"]


def test_all_templates_exist_for_modes_and_audiences():
    for situation, mode_map in SAM_TEMPLATE_LIBRARY.items():
        assert set(mode_map) == {"chat", "voice"}, situation
        for mode in ["chat", "voice"]:
            assert set(mode_map[mode]) == {"master_prep", "customer"}, f"{situation}.{mode}"
            for audience in ["master_prep", "customer"]:
                assert mode_map[mode][audience].strip()


def test_eight_handoff_templates_present():
    expected = {
        "handoff_chuck",
        "handoff_wiz",
        "handoff_gunner",
        "handoff_lora",
        "handoff_blinky",
        "handoff_vicky",
        "handoff_doc",
        "handoff_dewey",
    }
    assert expected.issubset(set(SAM_TEMPLATE_LIBRARY.keys()))
