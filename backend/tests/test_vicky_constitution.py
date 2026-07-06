import pytest

from backend.services.vicky_constitution import (
    CAPABILITY_REGISTRY,
    VICKY_CAPABILITY_REGISTRY,
    VickyCapabilityFault,
    capability_registry_for_prompt,
    capability_tier_summary,
    enforce_capability_action,
    reject_voice_write,
)


def test_registry_alias_points_at_vicky_registry():
    assert CAPABILITY_REGISTRY is VICKY_CAPABILITY_REGISTRY


def test_registry_has_expected_access_tiers():
    tiers = capability_tier_summary()
    assert "voice.active_actor" in tiers["readable"]
    assert "voice.readiness" in tiers["readable"]
    assert "voice.diagnose" in tiers["readable"]
    assert "voice.profile_preview" in tiers["previewable"]
    assert "voice.profile_save" in tiers["writable"]
    assert "lighting.temporary_voice_command" in tiers["route_only"]


def test_prompt_registry_states_voice_write_boundary():
    prompt_registry = capability_registry_for_prompt()
    assert prompt_registry["voiceSafety"]["readsAllowedByVoice"] is True
    assert prompt_registry["voiceSafety"]["persistentWritesAllowedByVoice"] is False


@pytest.mark.parametrize(
    "capability_id,action",
    [
        ("voice.profile_save", "save"),
        ("voice.consent_apply", "apply"),
        ("voice.vocab_update", "update"),
        ("voice.active_actor_write", "write"),
        ("voice.tendency_write", "update"),
    ],
)
def test_voice_rejects_persistent_vicky_writes(capability_id, action):
    with pytest.raises(VickyCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id=capability_id,
            action=action,
            mode="voice",
        )
    assert exc_info.value.code == "voice_mode_write_rejected"


def test_voice_can_read_active_actor():
    enforce_capability_action(
        capability_id="voice.active_actor",
        action="read",
        mode="voice",
    )


@pytest.mark.parametrize("capability_id", ["voice.readiness", "voice.diagnose"])
def test_voice_can_read_diagnostic_capabilities(capability_id):
    enforce_capability_action(
        capability_id=capability_id,
        action="read",
        mode="voice",
    )


def test_chat_allows_profile_save():
    enforce_capability_action(
        capability_id="voice.profile_save",
        action="save",
        mode="chat",
    )


def test_blanket_voice_write_guard_blocks_voice_and_allows_chat():
    with pytest.raises(VickyCapabilityFault):
        reject_voice_write("voice", "voice.profile_save")
    reject_voice_write("chat", "voice.profile_save")
    reject_voice_write(None, "voice.profile_save")
