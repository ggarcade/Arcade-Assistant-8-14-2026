import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.services.lora_constitution import (
    CAPABILITY_REGISTRY,
    LORA_CAPABILITY_REGISTRY,
    LoraCapabilityFault,
    capability_registry_for_prompt,
    capability_tier_summary,
    enforce_capability_action,
    normalize_mode,
    reject_voice_write,
)


# ---------------------------------------------------------------------------
# Registry shape and completeness
# ---------------------------------------------------------------------------

def test_capability_registry_alias_points_at_the_same_object():
    # The handoff verification imports CAPABILITY_REGISTRY; it must be the LoRa
    # registry, not a separate copy that could drift.
    assert CAPABILITY_REGISTRY is LORA_CAPABILITY_REGISTRY


def test_registry_covers_all_three_owned_tiers():
    owned_tiers = {
        entry["access"]
        for entry in LORA_CAPABILITY_REGISTRY.values()
        if entry["ownerGem"] == "LoRa"
    }
    assert owned_tiers == {"readable", "ephemeral", "writable"}


def test_every_capability_key_matches_its_capability_id():
    for capability_id, entry in LORA_CAPABILITY_REGISTRY.items():
        assert entry["capabilityId"] == capability_id


def test_every_capability_has_the_required_fields():
    # Required fields mirror the Sam and Chuck constitutions: an id, a
    # human-readable name, an access tier, the owning gem, and an actions map.
    for entry in LORA_CAPABILITY_REGISTRY.values():
        assert entry["capabilityId"]
        assert entry["name"]
        assert entry["access"] in {"readable", "ephemeral", "writable", "route_only"}
        assert entry["ownerGem"]
        assert isinstance(entry["actions"], dict)


# ---------------------------------------------------------------------------
# Tier classification: who may act by voice
# ---------------------------------------------------------------------------

def _owned_capabilities_in_tier(tier):
    return [
        entry
        for entry in LORA_CAPABILITY_REGISTRY.values()
        if entry["ownerGem"] == "LoRa" and entry["access"] == tier
    ]


def test_readable_actions_are_allowed_by_voice():
    for entry in _owned_capabilities_in_tier("readable"):
        for action_name, action_spec in entry["actions"].items():
            assert action_spec["write"] is False, f"{entry['capabilityId']}.{action_name}"
            assert "voice" in action_spec["modeAllowed"], f"{entry['capabilityId']}.{action_name}"


def test_ephemeral_actions_are_allowed_by_voice():
    # Launching and playing a game is reversible (the user can exit), so voice is
    # allowed — this is LoRa's core feature.
    for entry in _owned_capabilities_in_tier("ephemeral"):
        for action_name, action_spec in entry["actions"].items():
            assert action_spec["write"] is False, f"{entry['capabilityId']}.{action_name}"
            assert "voice" in action_spec["modeAllowed"], f"{entry['capabilityId']}.{action_name}"


def test_writable_write_actions_are_blocked_for_voice():
    # Every persistent write verb on a writable capability must be chat-only.
    for entry in _owned_capabilities_in_tier("writable"):
        for action_name, action_spec in entry["actions"].items():
            if action_spec["write"] is True:
                assert action_spec["modeAllowed"] == ["chat"], f"{entry['capabilityId']}.{action_name}"


def test_writable_preview_action_is_allowed_by_voice():
    # Preview never writes, so voice may stage it before a chat confirmation.
    for entry in _owned_capabilities_in_tier("writable"):
        preview = entry["actions"].get("preview")
        assert preview is not None, entry["capabilityId"]
        assert preview["write"] is False
        assert "voice" in preview["modeAllowed"]


def test_capability_tier_summary_lists_known_members():
    tiers = capability_tier_summary()
    assert {"readable", "ephemeral", "writable", "route_only"}.issubset(set(tiers))
    assert "lora.shader_apply" in tiers["writable"]
    assert "lora.launch" in tiers["ephemeral"]
    assert "lora.library_browse" in tiers["readable"]
    assert "controls.cabinet_mapping" in tiers["route_only"]


# ---------------------------------------------------------------------------
# reject_voice_write: the blanket guard used by the HTTP write routes
# ---------------------------------------------------------------------------

def test_reject_voice_write_helper_blocks_voice():
    with pytest.raises(LoraCapabilityFault) as exc_info:
        reject_voice_write("voice", "launchbox.shader.apply")
    assert exc_info.value.code == "voice_mode_write_rejected"
    assert "Switch to chat" in exc_info.value.message


def test_reject_voice_write_helper_allows_chat():
    # Chat mode must pass through without raising.
    reject_voice_write("chat", "launchbox.shader.apply")


# ---------------------------------------------------------------------------
# enforce_capability_action: the tier-aware in-app dispatch guard
# ---------------------------------------------------------------------------

def test_voice_mode_rejects_shader_apply():
    with pytest.raises(LoraCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="lora.shader_apply",
            action="apply",
            mode="voice",
        )
    assert exc_info.value.code == "voice_mode_write_rejected"
    assert "Switch to chat" in exc_info.value.message


def test_voice_mode_rejects_shader_delete():
    with pytest.raises(LoraCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="lora.shader_delete",
            action="delete",
            mode="voice",
        )
    assert exc_info.value.code == "voice_mode_write_rejected"


def test_voice_mode_allows_library_read():
    enforce_capability_action(
        capability_id="lora.library_browse",
        action="read",
        mode="voice",
    )


def test_voice_mode_allows_game_launch():
    # Launching a game by voice is the whole point of LoRa.
    enforce_capability_action(
        capability_id="lora.launch",
        action="launch",
        mode="voice",
    )


def test_voice_mode_allows_local_play():
    enforce_capability_action(
        capability_id="lora.local_play",
        action="play",
        mode="voice",
    )


def test_voice_mode_allows_writable_preview():
    enforce_capability_action(
        capability_id="lora.shader_apply",
        action="preview",
        mode="voice",
    )


def test_chat_mode_allows_shader_apply():
    enforce_capability_action(
        capability_id="lora.shader_apply",
        action="apply",
        mode="chat",
    )


def test_readable_capability_rejects_writes():
    with pytest.raises(LoraCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="lora.library_browse",
            action="apply",
            mode="chat",
        )
    assert exc_info.value.code == "write_not_allowed_for_capability"


def test_ephemeral_capability_rejects_persistent_write_action():
    with pytest.raises(LoraCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="lora.launch",
            action="apply",
            mode="chat",
        )
    assert exc_info.value.code == "write_not_allowed_for_capability"


def test_route_only_capability_rejects_writes():
    with pytest.raises(LoraCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="controls.cabinet_mapping",
            action="apply",
            mode="chat",
        )
    assert exc_info.value.code == "write_not_allowed_for_capability"


def test_unknown_capability_raises():
    with pytest.raises(LoraCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="lora.does_not_exist",
            action="apply",
            mode="chat",
        )
    assert exc_info.value.code == "unknown_capability"


def test_unknown_action_on_known_capability_raises():
    with pytest.raises(LoraCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="lora.library_browse",
            action="frobnicate",
            mode="chat",
        )
    assert exc_info.value.code == "unknown_capability_action"


# ---------------------------------------------------------------------------
# Edge cases: mode normalization and action-string hygiene
# ---------------------------------------------------------------------------

def test_normalize_mode_defaults_missing_values_to_chat():
    assert normalize_mode(None) == "chat"
    assert normalize_mode("") == "chat"
    assert normalize_mode("   ") == "chat"


def test_normalize_mode_is_case_insensitive():
    assert normalize_mode("voice") == "voice"
    assert normalize_mode("VOICE") == "voice"
    assert normalize_mode("Voice") == "voice"
    assert normalize_mode("chat") == "chat"
    assert normalize_mode("CHAT") == "chat"


def test_normalize_mode_unknown_value_defaults_to_chat():
    assert normalize_mode("banana") == "chat"


def test_enforce_strips_and_lowercases_action_whitespace():
    # A padded, upper-case write verb must still be recognized and blocked by voice.
    with pytest.raises(LoraCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="lora.shader_apply",
            action="  APPLY  ",
            mode="voice",
        )
    assert exc_info.value.code == "voice_mode_write_rejected"


# ---------------------------------------------------------------------------
# Prompt-facing view
# ---------------------------------------------------------------------------

def test_capability_registry_for_prompt_exposes_mode_rules_and_capabilities():
    prompt_view = capability_registry_for_prompt()
    assert set(prompt_view["modeRules"]) == {"chat", "voice"}
    assert prompt_view["capabilities"] is LORA_CAPABILITY_REGISTRY
    assert "readable" in prompt_view["tierSummary"]
