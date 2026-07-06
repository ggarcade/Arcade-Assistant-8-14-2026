import json
import importlib
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.services.doc_constitution import (
    CAPABILITY_REGISTRY,
    DOC_CAPABILITY_REGISTRY,
    DocCapabilityFault,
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
    # The handoff verification imports CAPABILITY_REGISTRY; it must be the Doc
    # registry, not a separate copy that could drift.
    assert CAPABILITY_REGISTRY is DOC_CAPABILITY_REGISTRY


def test_registry_covers_all_three_owned_tiers():
    owned_tiers = {
        entry["access"]
        for entry in DOC_CAPABILITY_REGISTRY.values()
        if entry["ownerGem"] == "Doc"
    }
    # Doc owns readable, writable, and one route_only (the health-event
    # WebSocket). It has no ephemeral or session tier (3-tier model).
    assert owned_tiers == {"readable", "writable", "route_only"}


def test_no_ephemeral_or_session_tier():
    # Doc is a 3-tier persona; ephemeral/session must never appear.
    accesses = {entry["access"] for entry in DOC_CAPABILITY_REGISTRY.values()}
    assert "ephemeral" not in accesses
    assert "session" not in accesses


def test_every_capability_key_matches_its_capability_id():
    for capability_id, entry in DOC_CAPABILITY_REGISTRY.items():
        assert entry["capabilityId"] == capability_id


def test_every_capability_has_the_required_fields():
    for entry in DOC_CAPABILITY_REGISTRY.values():
        assert entry["capabilityId"]
        assert entry["name"]
        assert entry["access"] in {"readable", "writable", "route_only"}
        assert entry["ownerGem"]
        assert isinstance(entry["actions"], dict)


# ---------------------------------------------------------------------------
# Tier classification: who may act by voice
# ---------------------------------------------------------------------------

def _owned_capabilities_in_tier(tier):
    return [
        entry
        for entry in DOC_CAPABILITY_REGISTRY.values()
        if entry["ownerGem"] == "Doc" and entry["access"] == tier
    ]


def test_readable_actions_are_allowed_by_voice():
    readable = _owned_capabilities_in_tier("readable")
    assert readable, "Doc must own readable capabilities"
    for entry in readable:
        for action_name, action_spec in entry["actions"].items():
            assert action_spec["write"] is False, f"{entry['capabilityId']}.{action_name}"
            assert "voice" in action_spec["modeAllowed"], f"{entry['capabilityId']}.{action_name}"


def test_writable_write_actions_are_blocked_for_voice():
    # Every persistent write verb on a writable capability must be chat-only.
    writable = _owned_capabilities_in_tier("writable")
    assert writable, "Doc must own writable capabilities"
    for entry in writable:
        for action_name, action_spec in entry["actions"].items():
            if action_spec["write"] is True:
                assert action_spec["modeAllowed"] == ["chat"], f"{entry['capabilityId']}.{action_name}"


# ---------------------------------------------------------------------------
# Tier summary: membership and counts
# ---------------------------------------------------------------------------

def test_capability_tier_summary_lists_known_members():
    tiers = capability_tier_summary()
    assert {"readable", "writable", "route_only"}.issubset(set(tiers))
    assert "doc.appliance_readiness" in tiers["readable"]
    assert "doc.vitals" in tiers["readable"]
    assert "doc.diagnose" in tiers["readable"]
    assert "doc.alert_dismiss" in tiers["writable"]
    assert "doc.optimize" in tiers["writable"]
    assert "doc.events_ws" in tiers["route_only"]
    assert "controls.cabinet_mapping" in tiers["route_only"]


def test_capability_tier_summary_returns_correct_tier_counts():
    tiers = capability_tier_summary()
    # 15 reads across both routers, 2 writes (dismiss + optimize), and 9
    # route_only (the health-event WebSocket plus 8 cross-persona handoff lanes).
    assert len(tiers["readable"]) == 15
    assert len(tiers["writable"]) == 2
    assert len(tiers["route_only"]) == 9
    total = sum(len(members) for members in tiers.values())
    assert total == len(DOC_CAPABILITY_REGISTRY)


# ---------------------------------------------------------------------------
# reject_voice_write: the blanket guard used by the HTTP write routes
# ---------------------------------------------------------------------------

def test_reject_voice_write_helper_blocks_voice():
    with pytest.raises(DocCapabilityFault) as exc_info:
        reject_voice_write("voice", "doc.alert_dismiss")
    assert exc_info.value.code == "voice_mode_write_rejected"
    assert "Switch to chat" in exc_info.value.message


def test_reject_voice_write_helper_allows_chat():
    # Chat mode must pass through without raising.
    reject_voice_write("chat", "doc.alert_dismiss")


def test_reject_voice_write_missing_mode_fails_open_to_chat():
    # An absent x-turn-mode resolves to chat, mirroring controller_shared.
    reject_voice_write(None, "doc.alert_dismiss")


# ---------------------------------------------------------------------------
# enforce_capability_action: the tier-aware in-app dispatch guard
# ---------------------------------------------------------------------------

def test_voice_mode_rejects_alert_dismiss():
    with pytest.raises(DocCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="doc.alert_dismiss",
            action="dismiss",
            mode="voice",
        )
    assert exc_info.value.code == "voice_mode_write_rejected"
    assert "Switch to chat" in exc_info.value.message


def test_voice_mode_rejects_optimize():
    with pytest.raises(DocCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="doc.optimize",
            action="optimize",
            mode="voice",
        )
    assert exc_info.value.code == "voice_mode_write_rejected"


def test_voice_mode_allows_vitals_read():
    enforce_capability_action(
        capability_id="doc.vitals",
        action="read",
        mode="voice",
    )


def test_voice_mode_allows_diagnose_read():
    enforce_capability_action(
        capability_id="doc.diagnose",
        action="read",
        mode="voice",
    )


def test_voice_mode_allows_appliance_readiness_read():
    enforce_capability_action(
        capability_id="doc.appliance_readiness",
        action="read",
        mode="voice",
    )


def test_voice_mode_allows_bio_read():
    enforce_capability_action(
        capability_id="doc.bio",
        action="read",
        mode="voice",
    )


def test_chat_mode_allows_alert_dismiss():
    enforce_capability_action(
        capability_id="doc.alert_dismiss",
        action="dismiss",
        mode="chat",
    )


def test_chat_mode_allows_optimize():
    enforce_capability_action(
        capability_id="doc.optimize",
        action="optimize",
        mode="chat",
    )


def test_writable_capabilities_reject_the_other_write_verb():
    with pytest.raises(DocCapabilityFault) as dismiss_exc:
        enforce_capability_action(
            capability_id="doc.alert_dismiss",
            action="optimize",
            mode="chat",
        )
    assert dismiss_exc.value.code == "unknown_capability_action"

    with pytest.raises(DocCapabilityFault) as optimize_exc:
        enforce_capability_action(
            capability_id="doc.optimize",
            action="dismiss",
            mode="chat",
        )
    assert optimize_exc.value.code == "unknown_capability_action"


def test_readable_capability_rejects_writes():
    with pytest.raises(DocCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="doc.vitals",
            action="dismiss",
            mode="chat",
        )
    assert exc_info.value.code == "write_not_allowed_for_capability"


def test_route_only_websocket_rejects_writes():
    with pytest.raises(DocCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="doc.events_ws",
            action="dismiss",
            mode="chat",
        )
    assert exc_info.value.code == "write_not_allowed_for_capability"


def test_route_only_handoff_rejects_writes():
    with pytest.raises(DocCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="controls.cabinet_mapping",
            action="dismiss",
            mode="chat",
        )
    assert exc_info.value.code == "write_not_allowed_for_capability"


def test_unknown_capability_raises():
    with pytest.raises(DocCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="doc.does_not_exist",
            action="dismiss",
            mode="chat",
        )
    assert exc_info.value.code == "unknown_capability"


def test_unknown_action_on_known_capability_raises():
    with pytest.raises(DocCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="doc.vitals",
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
    with pytest.raises(DocCapabilityFault) as exc_info:
        enforce_capability_action(
            capability_id="doc.alert_dismiss",
            action="  DISMISS  ",
            mode="voice",
        )
    assert exc_info.value.code == "voice_mode_write_rejected"


# ---------------------------------------------------------------------------
# Prompt-facing view
# ---------------------------------------------------------------------------

def test_capability_registry_for_prompt_exposes_mode_rules_and_capabilities():
    prompt_view = capability_registry_for_prompt()
    assert set(prompt_view["modeRules"]) == {"chat", "voice"}
    assert prompt_view["capabilities"] is DOC_CAPABILITY_REGISTRY
    assert "readable" in prompt_view["tierSummary"]
    assert "writable" in prompt_view["tierSummary"]


def test_capability_registry_for_prompt_is_json_serializable():
    # The prompt view is embedded into Doc's system prompt context, so it must
    # round-trip through JSON without raising.
    payload = capability_registry_for_prompt()
    encoded = json.dumps(payload)
    assert isinstance(encoded, str)
    decoded = json.loads(encoded)
    assert decoded["capabilities"]["doc.vitals"]["access"] == "readable"


def test_doc_prompt_exposes_read_only_action_contract():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    prompt = open(os.path.join(root, "prompts", "doc.prompt"), encoding="utf-8").read()

    assert '"type": "doc_capability_action"' in prompt
    assert "doc.appliance_readiness" in prompt
    assert "Allowed read capability IDs" in prompt


def test_doc_prompt_keeps_repair_ownership_boundary():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    prompt = open(os.path.join(root, "prompts", "doc.prompt"), encoding="utf-8").read()

    assert "Do not emit repair action blocks" in prompt
    assert "Controller inputs, encoder boards, and cabinet buttons: Chuck" in prompt
    assert "LED-Wiz, LEDBlinky setup, lighting profiles, and LED proof diagnostics: Blinky" in prompt


# ---------------------------------------------------------------------------
# Clone-readiness guards
# ---------------------------------------------------------------------------

def test_doc_service_loads_repo_prompt_without_drive_root(monkeypatch):
    # Clone first boot can reach Doc chat before AA_DRIVE_ROOT has been provisioned.
    monkeypatch.delenv("AA_DRIVE_ROOT", raising=False)

    import backend.services.doc_service as doc_service

    reloaded = importlib.reload(doc_service)
    reloaded._PROMPT_CACHE = None

    prompt = reloaded._load_prompt()
    candidates = reloaded._prompt_candidates()

    assert "You are Doc" in prompt
    assert candidates[0].name == "doc.prompt"
    assert all("<AA_DRIVE_ROOT" not in str(candidate) for candidate in candidates)


def test_doc_dependency_checks_use_relative_runtime_paths(tmp_path, monkeypatch):
    from backend.routers import health

    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.setattr(
        health.EmulatorDetector,
        "get_or_detect_config",
        lambda: SimpleNamespace(emulators={}),
    )
    monkeypatch.setattr(
        health,
        "get_plugin_client",
        lambda: SimpleNamespace(is_available=lambda: False, base_url=None),
    )

    (tmp_path / ".aa").mkdir()
    (tmp_path / ".aa" / "manifest.json").write_text("{}", encoding="utf-8")
    (tmp_path / "LaunchBox" / "Data" / "Platforms").mkdir(parents=True)
    (tmp_path / "LaunchBox" / "LaunchBox.exe").write_text("", encoding="utf-8")
    (tmp_path / "LaunchBox" / "Data" / "Emulators.xml").write_text("<Emulators />", encoding="utf-8")
    (tmp_path / "Emulators").mkdir()
    (tmp_path / "Roms" / "MAME").mkdir(parents=True)
    (tmp_path / "Console ROMs").mkdir()
    (tmp_path / "Bios" / "system").mkdir(parents=True)
    (tmp_path / "Bios" / "system" / "bios.bin").write_text("", encoding="utf-8")

    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                drive_root=tmp_path,
                manifest={"drive_root": str(tmp_path), "sanctioned_paths": ["LaunchBox"]},
                startup_errors=[],
                write_block_reason=None,
            )
        )
    )

    payload = health._build_dependency_checks(request)
    serialized = json.dumps(payload)

    assert str(tmp_path) not in serialized
    assert payload["checks"]["configured_root"]["path"] == "."
    assert payload["checks"]["manifest"]["path"] == os.path.join(".aa", "manifest.json")
    assert payload["checks"]["launchbox"]["path"] == "LaunchBox"
