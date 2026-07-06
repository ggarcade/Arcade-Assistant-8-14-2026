import json

import pytest

from backend.services import wiz_service
from backend.services.wiz_constitution import (
    CAPABILITY_STATE_TTL_SECONDS,
    RECENT_TURNS_LIMIT,
    WIZ_CAPABILITY_REGISTRY,
    WizCapabilityFault,
    build_handoff_payload,
    capability_registry_for_prompt,
    detect_direct_template,
    enforce_capability_action,
    resolve_template,
    route_for_text,
    utc_now_iso,
    validate_handoff_payload,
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

    assert "registry tier" in master
    assert "default console and handheld emulator config lanes" in customer
    assert master != customer


def test_simple_greeting_uses_deterministic_reply_without_diagnostics():
    direct = detect_direct_template(
        "Hello.",
        mode="chat",
        session_audience="master_prep",
    )

    assert direct is not None
    assert direct["situation"] == "greeting"
    assert "handheld controllers" in direct["message"]
    assert "PCSX2" not in direct["message"]
    assert "Chuck" not in direct["message"]
    assert "out of sync" not in direct["message"]


def test_chat_with_wiz_greeting_does_not_call_ai_even_with_drift_context(monkeypatch):
    class ExplodingSecureAIClient:
        cabinet_id = "cabinet-test"

        def call_ai(self, **kwargs):
            raise AssertionError("simple greeting should not call the AI provider")

    monkeypatch.setattr(wiz_service, "SecureAIClient", ExplodingSecureAIClient)

    result = wiz_service.chat_with_wiz(
        message="Hello.",
        history=[],
        cabinet_id="cabinet-test",
        extra_context={"chuckSyncStatus": {"isOutOfSync": True}},
        is_diagnosis_mode=False,
        turn_mode="chat",
        session_audience="master_prep",
    )

    assert result["provider"] == "deterministic"
    assert result["model"] == "wiz_constitution"
    assert "handheld controllers" in result["reply"]
    assert "out of sync" not in result["reply"]


def test_routing_trigger_sends_mame_to_chuck_with_scripted_language():
    routed = route_for_text(
        "MAME controls are not responding",
        mode="chat",
        session_audience="customer",
    )

    assert routed is not None
    assert routed["targetGem"] == "Chuck"
    assert routed["reason"] == "arcade_platform_mapping"
    assert routed["message"] == "That belongs with Chuck. I'll hand it off."


def test_direct_capability_discovery_uses_template_without_ai():
    direct = detect_direct_template(
        "what can you do?",
        mode="voice",
        session_audience="customer",
    )

    assert direct is not None
    assert direct["situation"] == "capability_discovery"
    assert "retroarch" in direct["message"]
    assert "dolphin" in direct["message"]
    assert "Switch to chat" in direct["message"]


def test_direct_just_fix_it_in_chat_queues_preview_action():
    direct = detect_direct_template(
        "just fix it",
        mode="chat",
        session_audience="customer",
    )

    assert direct is not None
    assert direct["situation"] == "just_fix_it"
    assert "```action" in direct["message"]
    assert '"type": "wizard_capability_action"' in direct["message"]
    assert '"action": "preview"' in direct["message"]


def test_direct_all_emulators_check_does_not_invent_chuck_drift_or_queue_sync():
    direct = detect_direct_template(
        "I need to make sure that all emulators",
        mode="chat",
        session_audience="customer",
    )

    assert direct is not None
    assert direct["situation"] == "all_emulators_check"
    assert "scan or preview" in direct["message"]
    assert "unless the panel says it is out of sync" in direct["message"]
    assert "```action" not in direct["message"]
    assert "recently changed" not in direct["message"]


def test_direct_just_fix_it_in_voice_routes_to_chat_without_action():
    direct = detect_direct_template(
        "just fix it",
        mode="voice",
        session_audience="customer",
    )

    assert direct is not None
    assert direct["situation"] == "voice_mode_write_request"
    assert "Switch to the chat panel" in direct["message"]
    assert "```action" not in direct["message"]


def test_direct_voice_input_test_starts_read_only_gamepad_action():
    direct = detect_direct_template(
        "test A button",
        mode="voice",
        session_audience="customer",
    )

    assert direct is not None
    assert direct["situation"] == "input_test"
    assert "Listening. Press A now." in direct["message"]
    action_json = direct["message"].split("```action\n", 1)[1].split("\n```", 1)[0]
    action = json.loads(action_json)
    assert action["type"] == "wizard_capability_action"
    assert action["capabilityId"] == "gamepad.input_test"
    assert action["action"] == "start"
    assert action["payload"]["expected_control_key"] == "a"
    assert action["payload"]["expected_label"] == "A"


def test_direct_input_test_is_voice_only():
    direct = detect_direct_template(
        "test A button",
        mode="chat",
        session_audience="customer",
    )

    assert direct is None


def test_voice_templates_stay_within_three_sentence_cap():
    for situation in [
        "just_fix_it",
        "stale_preview",
        "pcsx2_running_write_blocked",
        "voice_mode_write_request",
        "backend_rejected_voice_write",
        "apply_success",
        "apply_validation_flag",
        "capability_discovery",
        "cold_voice_can_this_be_fixed",
        "all_emulators_check",
        "greeting",
    ]:
        for audience in ["master_prep", "customer"]:
            text = resolve_template(situation, mode="voice", session_audience=audience)
            sentence_count = sum(text.count(mark) for mark in ".!?")
            assert sentence_count <= 3, f"{situation}.{audience}: {text}"


def test_registered_readable_and_route_only_capabilities_reject_writes():
    for capability_id in ["pcsx2.ui_ini", "gamepad.input_test", "launchbox.platform_xml", "mame.arcade_controls"]:
        with pytest.raises(WizCapabilityFault) as exc_info:
            enforce_capability_action(
                capability_id=capability_id,
                action="apply",
                mode="chat",
                session_audience="customer",
            )
        assert exc_info.value.code == "write_not_allowed_for_capability"
        assert exc_info.value.template_key == "backend_rejected_voice_write"


def test_gamepad_input_test_is_read_only_and_voice_allowed():
    capability = WIZ_CAPABILITY_REGISTRY["gamepad.input_test"]

    assert capability["access"] == "readable"
    assert capability["tier"] == "diagnostic"
    assert capability["safetyStatus"] == "read_only_guided_diagnostic_no_config_writes"
    for action in ["start", "cancel"]:
        enforce_capability_action(
            capability_id="gamepad.input_test",
            action=action,
            mode="voice",
            session_audience="customer",
        )
        enforce_capability_action(
            capability_id="gamepad.input_test",
            action=action,
            mode="chat",
            session_audience="customer",
        )
        assert capability["actions"][action]["write"] is False


def test_voice_mode_rejects_preview_apply_restore_config_actions():
    default_capability_ids = [
        "retroarch.cfg_autoconfig",
        "dolphin.gcpadnew",
        "cemu.controller_profile",
        "pcsx2.keyboard_sdl_pad1",
        "rpcs3.pad_yaml",
        "redream.controller_cfg",
        "duckstation.controller_ini",
        "ppsspp.controls_ini",
        "yuzu.controller_ini",
    ]
    for capability_id in default_capability_ids:
        for action in ["preview", "apply", "restore"]:
            with pytest.raises(WizCapabilityFault) as exc_info:
                enforce_capability_action(
                    capability_id=capability_id,
                    action=action,
                    mode="voice",
                    session_audience="customer",
                )
            assert exc_info.value.code == "voice_mode_write_rejected"
            assert "Switch to chat" in exc_info.value.message


def test_default_wizard_capabilities_expose_v1_preview_apply_restore_contracts():
    generic_patch_ids = [
        "retroarch.cfg_autoconfig",
        "rpcs3.pad_yaml",
        "redream.controller_cfg",
        "duckstation.controller_ini",
        "ppsspp.controls_ini",
        "yuzu.controller_ini",
    ]
    structured_ids = ["dolphin.gcpadnew", "cemu.controller_profile"]
    default_capability_ids = generic_patch_ids + structured_ids + ["pcsx2.keyboard_sdl_pad1"]

    for capability_id in default_capability_ids:
        actions = WIZ_CAPABILITY_REGISTRY[capability_id]["actions"]
        assert set(["preview", "apply", "restore"]).issubset(actions)
        for action in ["preview", "apply", "restore"]:
            enforce_capability_action(
                capability_id=capability_id,
                action=action,
                mode="chat",
                session_audience="customer",
            )
            assert actions[action]["modeAllowed"] == ["chat"]

    for capability_id in generic_patch_ids:
        assert WIZ_CAPABILITY_REGISTRY[capability_id]["actions"]["apply"]["requiresPatch"] is True
        assert WIZ_CAPABILITY_REGISTRY[capability_id]["actions"]["restore"]["restoreUsesLatestBackup"] is True

    assert WIZ_CAPABILITY_REGISTRY["dolphin.gcpadnew"]["actions"]["apply"]["structuredRoute"] is True
    assert WIZ_CAPABILITY_REGISTRY["cemu.controller_profile"]["actions"]["apply"]["requiresOperatorArm"] is True


def test_capability_registry_expands_default_wizard_owned_emulators_by_tier():
    registry = capability_registry_for_prompt()
    tools = {tool["emulatorId"] for tool in registry["tools"] if tool.get("ownerGem") == "Wiz" and tool.get("emulatorId")}

    assert {
        "retroarch",
        "dolphin",
        "cemu",
        "pcsx2",
        "rpcs3",
        "redream",
        "duckstation",
        "ppsspp",
        "yuzu",
    }.issubset(tools)
    assert "xenia" not in tools
    assert "vita3k" not in tools
    assert "apply_restore" in registry["tierSummary"]
    assert "guarded_apply_restore" in registry["tierSummary"]
    assert "voice/Diagnostic Mode" in registry["accessPolicy"]["voice"]


def test_handoff_payload_schema_caps_recent_turns_and_shapes_arrays():
    turns = [
        {
            "turnId": f"turn-{index}",
            "mode": "chat",
            "sessionAudience": "customer",
            "timestamp": "2026-05-27T12:00:00Z",
            "role": "user" if index % 2 else "assistant",
            "content": f"turn {index}",
            "capabilityActions": [],
        }
        for index in range(12)
    ]

    payload = build_handoff_payload(
        source_gem="Wiz",
        target_gem="Chuck",
        reason="arcade_platform_mapping",
        session_audience="customer",
        conversation_mode="chat",
        recent_turns=turns,
        detected_artifacts=[
            {
                "type": "config_file",
                "id": "LaunchBox/Emulators/PCSX2/inis/PCSX2.ini",
                "observedState": {"status": "read"},
                "source": "wiz",
            }
        ],
        blocked_actions=[
            {
                "capabilityId": "pcsx2.keyboard_sdl_pad1",
                "reason": "voice_mode_write_rejected",
                "requestedAt": utc_now_iso(),
            }
        ],
        current_diagnosis="MAME mapping request belongs with Chuck.",
        recommended_next_action="Open Chuck with the packaged context.",
    )

    assert len(payload["recentTurns"]) == RECENT_TURNS_LIMIT
    assert payload["recentTurns"][0]["turnId"] == "turn-2"
    validate_handoff_payload(payload)


def test_handoff_payload_rejects_unshaped_artifact():
    payload = {
        "sourceGem": "Wiz",
        "targetGem": "Chuck",
        "reason": "arcade_platform_mapping",
        "sessionAudience": "customer",
        "conversationMode": "chat",
        "recentTurns": [],
        "detectedArtifacts": [{"type": "config_file"}],
        "blockedActions": [],
        "currentDiagnosis": "",
        "recommendedNextAction": "",
    }

    with pytest.raises(ValueError):
        validate_handoff_payload(payload)


def test_chat_with_wiz_preserves_mode_tagged_history_for_model(monkeypatch):
    captured = {}

    class FakeSecureAIClient:
        cabinet_id = "cabinet-test"

        def call_ai(self, **kwargs):
            captured.update(kwargs)
            return {"text": "ok"}

    monkeypatch.setattr(wiz_service, "SecureAIClient", FakeSecureAIClient)

    result = wiz_service.chat_with_wiz(
        message="continue PCSX2 review",
        history=[
            {
                "role": "user",
                "content": "I checked it by voice.",
                "mode": "voice",
                "sessionAudience": "customer",
                "timestamp": "2026-05-27T12:00:00Z",
            }
        ],
        cabinet_id="cabinet-test",
        extra_context={"conversation": {"mode": "chat", "sessionAudience": "customer"}},
        is_diagnosis_mode=False,
        turn_mode="chat",
        session_audience="customer",
    )

    assert result["reply"] == "ok"
    assert captured["messages"][0]["content"].startswith(
        "[mode=voice; sessionAudience=customer; timestamp=2026-05-27T12:00:00Z]"
    )
    assert captured["messages"][-1]["content"].startswith("[mode=chat; sessionAudience=customer]")


def test_capability_ttl_is_five_minutes():
    assert CAPABILITY_STATE_TTL_SECONDS == 300
