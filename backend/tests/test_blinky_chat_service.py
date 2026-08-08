import asyncio
from copy import deepcopy
import json
from types import SimpleNamespace

import requests

from backend.routers import blinky_chat as blinky_chat_router
from backend.services import blinky_chat_service
from backend.services.blinky_chat_service import _extract_reply
from backend.services.blinky_constitution import route_for_text
from backend.routers.blinky_chat import (
    BLINKY_ACTION_CONTRACT_VERSION,
    BlinkyChatResponse,
)


class _FakeAIClient:
    cabinet_id = "cabinet-test"

    def __init__(self, result):
        self.result = result
        self.calls = []

    def call_ai(self, **kwargs):
        self.calls.append(kwargs)
        return self.result


def test_chat_response_requires_the_current_action_contract_version():
    response = BlinkyChatResponse(
        reply="Status only.",
        persona="blinky",
        isDiagnosisMode=False,
        action_contract_version=BLINKY_ACTION_CONTRACT_VERSION,
    )

    assert response.action_contract_version == BLINKY_ACTION_CONTRACT_VERSION


def _chat_from_result(
    monkeypatch,
    result,
    *,
    message="Please change my LED layout",
    natural_fit_status=None,
    layout_controls_mapping=None,
):
    if layout_controls_mapping is None:
        layout_controls_mapping = _complete_layout_controls_mapping()
    client = _FakeAIClient(result)
    monkeypatch.setattr(blinky_chat_service, "SecureAIClient", lambda: client)
    monkeypatch.setattr(blinky_chat_service, "route_for_text", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        blinky_chat_service,
        "detect_direct_template",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        blinky_chat_service,
        "_build_system_prompt",
        lambda **kwargs: "blinky prompt",
    )
    response = blinky_chat_service.chat_with_blinky(
        message=message,
        history=[],
        cabinet_id="cabinet-test",
        natural_fit_status=natural_fit_status,
        layout_controls_mapping=layout_controls_mapping,
    )
    return response, client


def _validate_natural_fit_candidate(*, message, payload, phase="preview"):
    return blinky_chat_service._validate_preview_candidate(
        {
            "capability_id": "led.natural_fit.collection.apply",
            "phase": phase,
            "title": "Preview Neo Geo Natural Fit",
            "payload": payload,
        },
        message=message,
        mode="chat",
        session_audience="customer",
        legacy=False,
    )


def _neo_geo_layout_preference_payload():
    return {
        "operation": "save_layout_preference",
        "layout_proposal": {
            "schema_version": 1,
            "preference_id": "neo_geo_mvs_4568",
            "scope": {
                "kind": "platform",
                "id": "neo_geo",
                "label": "Neo Geo games",
            },
            "players": [1, 2],
            "bindings": [
                {
                    "logical_button": 1,
                    "control_label": "A",
                    "from_physical_button": 4,
                    "to_physical_button": 4,
                },
                {
                    "logical_button": 2,
                    "control_label": "B",
                    "from_physical_button": 1,
                    "to_physical_button": 5,
                },
                {
                    "logical_button": 3,
                    "control_label": "C",
                    "from_physical_button": 2,
                    "to_physical_button": 6,
                },
                {
                    "logical_button": 4,
                    "control_label": "D",
                    "from_physical_button": 3,
                    "to_physical_button": 8,
                },
            ],
        },
    }


def _complete_layout_controls_mapping():
    return {
        "mappings": {
            f"p{player}.button{button}": {
                "pin": (player * 10) + button,
                "type": "button",
                "label": f"P{player} Button {button}",
            }
            for player in (1, 2)
            for button in range(1, 9)
        }
    }


def _complete_design_led_channels_mapping():
    channels = {}
    channel = 1
    for control_id in ("mouse.left", "mouse.right", "aux.1", "aux.2"):
        for component in ("red", "green", "blue"):
            channels[f"{control_id}.{component}"] = {
                "device_id": "ledwiz-test",
                "channel": channel,
            }
            channel += 1
    return {"channels": channels}


def test_build_system_prompt_loads_base_prompt(monkeypatch, tmp_path):
    base_prompt = tmp_path / "blinky.prompt"
    base_prompt.write_text("Chat base\n---DIAGNOSIS---\nDiagnosis base", encoding="utf-8")

    monkeypatch.setattr(blinky_chat_service, "_PROMPT_CACHE", {})
    monkeypatch.setattr(blinky_chat_service, "_prompt_candidates", lambda: [base_prompt])
    monkeypatch.setattr(blinky_chat_service, "_knowledge_candidates", lambda: [])

    prompt = blinky_chat_service._build_system_prompt(
        extra_context=None,
        is_diagnosis_mode=True,
    )

    assert "Diagnosis base" in prompt
    assert "Chat base" not in prompt
    assert "VERIFIED LAYOUT SHORTHAND KNOWLEDGE V1" in prompt
    assert "Metal Slug uses A shoot" in prompt
    assert "common Capcom six-button convention" in prompt
    assert "visualizerState is read-only" in prompt
    assert "explicitly says Natural Fit or preset" in prompt


def test_build_system_prompt_appends_blinky_knowledge_pack(monkeypatch, tmp_path):
    base_prompt = tmp_path / "blinky.prompt"
    knowledge_pack = tmp_path / "blinky_knowledge.md"
    base_prompt.write_text("Chat base\n---DIAGNOSIS---\nDiagnosis base", encoding="utf-8")
    knowledge_pack.write_text("Knowledge pack truth", encoding="utf-8")

    monkeypatch.setattr(blinky_chat_service, "_PROMPT_CACHE", {})
    monkeypatch.setattr(blinky_chat_service, "_prompt_candidates", lambda: [base_prompt])
    monkeypatch.setattr(blinky_chat_service, "_knowledge_candidates", lambda: [knowledge_pack])

    prompt = blinky_chat_service._build_system_prompt(
        extra_context={"hardwareStatus": "detected"},
        is_diagnosis_mode=True,
    )

    assert "Diagnosis base" in prompt
    assert "--- BLINKY DIAGNOSTIC KNOWLEDGE PACK ---" in prompt
    assert "Knowledge pack truth" in prompt
    assert '"hardwareStatus": "detected"' in prompt


def test_missing_blinky_knowledge_pack_does_not_crash(monkeypatch, tmp_path):
    base_prompt = tmp_path / "blinky.prompt"
    missing_knowledge = tmp_path / "missing_blinky_knowledge.md"
    base_prompt.write_text("Chat base\n---DIAGNOSIS---\nDiagnosis base", encoding="utf-8")

    monkeypatch.setattr(blinky_chat_service, "_PROMPT_CACHE", {})
    monkeypatch.setattr(blinky_chat_service, "_prompt_candidates", lambda: [base_prompt])
    monkeypatch.setattr(
        blinky_chat_service,
        "_knowledge_candidates",
        lambda: [missing_knowledge],
    )

    prompt = blinky_chat_service._build_system_prompt(
        extra_context=None,
        is_diagnosis_mode=True,
    )

    assert "Diagnosis base" in prompt
    assert "BLINKY DIAGNOSTIC KNOWLEDGE PACK" not in prompt


def test_extract_reply_merges_candidate_text_parts():
    result = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"text": "Hardware is detected.\n\n```action\n{"},
                        {"text": '\n  "description": "Refresh LED hardware status",'},
                        {"text": '\n  "endpoint": "/api/local/led/refresh",\n  "payload": {}\n}\n```'},
                    ]
                }
            }
        ]
    }

    reply = _extract_reply(result)

    assert "Hardware is detected." in reply
    assert '"endpoint": "/api/local/led/refresh"' in reply
    assert reply.rstrip().endswith("```")


def test_native_tool_call_returns_validated_preview_contract(monkeypatch):
    result = {
        "provider": "anthropic",
        "model": "test-model",
        "content": [
            {
                "type": "tool_use",
                "name": "propose_blinky_preview",
                "input": {
                    "capability_id": "led.profile.apply",
                    "phase": "preview",
                    "title": "Preview cabinet profile",
                    "payload": {
                        "profile": {
                            "profile_name": "night",
                            "buttons": {"p1.button1": {"color": "#00E5FF"}},
                        }
                    },
                },
            },
            {"type": "text", "text": "I've staged the preview and applied nothing yet."},
        ],
    }

    response, client = _chat_from_result(monkeypatch, result)

    assert response["action_request"]["capability_id"] == "led.profile.apply"
    assert response["action_request"]["phase"] == "preview"
    assert response["action_request"]["payload"]["profile"]["profile_name"] == "night"
    assert response["action_request"]["title"] == "Preview LED profile night"
    assert response["action_request"]["request_id"]
    assert "staged" not in response["reply"].lower()
    assert "applied" not in response["reply"].lower()
    assert "propose_blinky_preview" == client.calls[0]["tools"][0]["name"]
    assert "apply" not in client.calls[0]["tools"][0]["input_schema"]["properties"]["phase"]["enum"]


def test_gemini_tool_call_shape_returns_preview_contract(monkeypatch):
    result = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "functionCall": {
                                "name": "propose_blinky_preview",
                                "args": {
                                    "capability_id": "led.game_profile.apply",
                                    "phase": "preview",
                                    "title": "Preview game lighting",
                                    "payload": {
                                        "gameId": "missile-command",
                                        "profileName": "night",
                                    },
                                },
                            }
                        }
                    ]
                }
            }
        ]
    }

    response, _client = _chat_from_result(monkeypatch, result)

    assert response["action_request"]["capability_id"] == "led.game_profile.apply"
    assert response["action_request"]["title"] == "Preview game lighting for missile-command"


def test_legacy_fenced_action_is_blocked_and_removed(monkeypatch):
    result = {
        "text": (
            "I can prepare that safely.\n"
            "```action\n"
            '{"type":"blinky_capability_action","capabilityId":"led.channel.apply",'
            '"action":"preview","display":"Preview channel mapping","payload":'
            '{"updates":[{"logicalButton":"p1.button1","deviceId":"ledwiz-1","channel":1}]}}\n'
            "```"
        )
    }

    response, _client = _chat_from_result(monkeypatch, result)

    assert "action_request" not in response
    assert response["action_error"]["code"] == "legacy_action_unsupported"
    assert "```action" not in response["reply"]


def test_direct_apply_tool_request_is_rejected(monkeypatch):
    result = {
        "content": [
            {
                "type": "tool_use",
                "name": "propose_blinky_preview",
                "input": {
                    "capability_id": "led.profile.apply",
                    "phase": "apply",
                    "title": "Apply cabinet profile",
                    "payload": {},
                },
            }
        ]
    }

    response, _client = _chat_from_result(monkeypatch, result)

    assert "action_request" not in response
    assert response["action_error"]["code"] == "direct_apply_rejected"
    assert "direct apply" in response["action_error"]["message"].lower()


def test_malformed_legacy_action_fails_closed(monkeypatch):
    response, _client = _chat_from_result(
        monkeypatch,
        {"text": "```action\n{not-json}\n```"},
    )

    assert "action_request" not in response
    assert response["action_error"]["code"] == "legacy_action_unsupported"


def test_non_writable_preview_capability_is_rejected(monkeypatch):
    result = {
        "content": [
            {
                "type": "tool_use",
                "name": "propose_blinky_preview",
                "input": {
                    "capability_id": "led.status",
                    "phase": "preview",
                    "title": "Preview status",
                    "payload": {},
                },
            }
        ]
    }

    response, _client = _chat_from_result(monkeypatch, result)

    assert response["action_error"]["code"] == "preview_not_persistent"
    assert "action_request" not in response


def test_unverified_success_claim_becomes_structured_error(monkeypatch):
    response, _client = _chat_from_result(
        monkeypatch,
        {"text": "The preview is ready and your layout has been applied."},
        message="What happened earlier?",
    )

    assert response["action_error"]["code"] == "unverified_action_claim"
    assert "ready" not in response["reply"].lower()
    assert "has been applied" not in response["reply"].lower()


def test_unverified_preview_card_claim_becomes_structured_error(monkeypatch):
    response, _client = _chat_from_result(
        monkeypatch,
        {"text": "I've provided a preview card. Please review the preview card above."},
        message="What happened earlier?",
    )

    assert response["action_error"]["code"] == "unverified_action_claim"
    assert "preview card above" not in response["reply"].lower()


def test_unverified_physical_confirmation_claim_becomes_structured_error(monkeypatch):
    response, _client = _chat_from_result(
        monkeypatch,
        {"text": "The new layout was physically verified and the glow worked."},
        message="What happened with the cabinet earlier?",
    )

    assert response["action_error"]["code"] == "unverified_action_claim"
    assert "physically verified" not in response["reply"].lower()


def test_truth_guard_preserves_explicit_non_success_statement(monkeypatch):
    response, _client = _chat_from_result(
        monkeypatch,
        {"text": "I haven't applied it. A successful preview is still required."},
        message="Did anything happen?",
    )

    assert "action_error" not in response
    assert response["reply"] == "I haven't applied it. A successful preview is still required."


def test_persistent_change_request_without_action_fails_closed(monkeypatch):
    response, _client = _chat_from_result(
        monkeypatch,
        {"text": "Done — your new lighting settings are live."},
        message="Please change the LED layout",
    )

    assert response["action_error"]["code"] == "missing_action_request"
    assert "action_request" not in response
    assert "settings are live" not in response["reply"].lower()


def test_exact_neo_geo_layout_request_routes_to_design_first_workflow(monkeypatch):
    for message in (
        "For Neo Geo games, change the button order from 4, 1, 2, 3 to 4, 5, 6, 8.",
        "Can you remap Neo-Geo buttons 4/1/2/3 -> 4/5/6/8?",
    ):
        response, client = _chat_from_result(
            monkeypatch,
            {"text": "Provider output must not be used."},
            message=message,
        )

        assert client.calls == [], message
        assert response["provider"] == "deterministic"
        assert response["model"] == "legacy_numeric_layout_retired"
        assert "action_request" not in response
        assert "action_error" not in response
        assert "open design" in response["reply"].lower()
        assert "use with blinky" in response["reply"].lower()


def test_model_cannot_reintroduce_the_retired_numeric_layout_capability(monkeypatch):
    result = {
        "provider": "anthropic",
        "model": "test-model",
        "content": [
            {
                "type": "tool_use",
                "name": "propose_blinky_preview",
                "input": {
                    "capability_id": "led.layout.preference.apply",
                    "phase": "preview",
                    "title": "Preview Neo Geo layout",
                    "payload": _neo_geo_layout_preference_payload(),
                },
            }
        ],
    }

    response, client = _chat_from_result(
        monkeypatch,
        result,
        message="Use the structured layout proposal exactly as supplied.",
    )

    assert len(client.calls) == 1
    assert "action_request" not in response
    assert response["action_error"]["code"] == "unknown_capability"


def test_retired_numeric_layout_capability_is_not_advertised_or_validated():
    capability_id = "led.layout.preference.apply"
    normalized, error = blinky_chat_service._validated_preview_payload(capability_id, {})

    assert normalized is None
    assert error is not None
    assert capability_id not in blinky_chat_service._writable_preview_capability_ids()
    assert capability_id not in blinky_chat_service.BLINKY_CAPABILITY_REGISTRY


def test_bare_numeric_layout_variants_stay_in_retired_design_first_lane(monkeypatch):
    retired_messages = (
        "Change all Neo Geo games from buttons 1, 2, 3, 4 to 4, 5, 6, 8.",
        (
            "Change Neo Geo buttons 4, 1, 2, 3 to 4, 5, 6, 8 "
            "with red, yellow, green, and blue lighting."
        ),
        "Please change the Neo Geo layout to buttons 4 5 6 8.",
        "Remap the MVS layout from 1/2/3/4 to 4/5/6/8.",
    )
    for message in retired_messages:
        response, client = _chat_from_result(
            monkeypatch,
            {"text": "Provider output must not be used."},
            message=message,
        )

        assert client.calls == [], message
        assert response["model"] == "legacy_numeric_layout_retired"
        assert "open design" in response["reply"].lower()
        assert "action_request" not in response
        assert "action_error" not in response


def test_pure_color_request_does_not_enter_retired_numeric_layout_lane():
    assert (
        blinky_chat_service.classify_neo_geo_layout_preference_intent(
            "Change Neo Geo button colors to red."
        )
        == "none"
    )


def test_explicit_natural_fit_numeric_request_still_uses_server_preset(monkeypatch):
    response, client = _chat_from_result(
        monkeypatch,
        {"text": "Provider output must not be used."},
        message=(
            "Use Natural Fit to change Neo Geo from 4, 1, 2, 3 "
            "to 4, 5, 6, 8."
        ),
    )

    assert client.calls == []
    assert response["action_request"]["capability_id"] == (
        "led.natural_fit.collection.apply"
    )
    assert response["action_request"]["payload"] == {
        "preset_id": "neo_geo_mvs_4568"
    }


def test_natural_fit_preset_request_without_tool_uses_server_owned_preview(monkeypatch):
    for message in (
        "Apply the Neo Geo preset",
        "Apply Natural Fit to Neo Geo MVS",
        "Apply the MVS Natural Fit preset",
        "Could you apply the Neo Geo preset?",
    ):
        response, _client = _chat_from_result(
            monkeypatch,
            {"text": "I can take care of that."},
            message=message,
        )

        assert "action_error" not in response
        assert response["action_request"]["capability_id"] == (
            "led.natural_fit.collection.apply"
        )
        assert response["action_request"]["phase"] == "preview"
        assert response["action_request"]["payload"] == {
            "preset_id": "neo_geo_mvs_4568"
        }
        assert _client.calls == []


def test_natural_fit_preview_phrasings_are_deterministic_without_provider(monkeypatch):
    for message in (
        "Apply the Neo Geo preset",
        "Change the Neo Geo Natural Fit preset",
        "Prepare the Neo Geo preset",
        "Preview the Neo Geo Natural Fit preset",
        "Apply the Natural Fit configuration to the Neo Geo games.",
        "Change the Natural Fit configuration for the Neo Geo games.",
        "Prepare the Natural Fit configuration for the Neo Geo games.",
        "Preview the Natural Fit configuration for the Neo Geo games.",
        "Apply the Natural Fit configuration to Neo Geo.",
        "Show me a preview of the Neo Geo preset",
        "Could you please preview the Neo Geo Natural Fit preset?",
        "Can I preview the Neo Geo Natural Fit preset?",
        "I would like the Neo Geo games to be comfort fit.",
        "Comfort fit the Neo Geo games.",
        "Make the Neo Geo games comfort fit.",
        "I need to make a natural fit for the",
    ):
        response, client = _chat_from_result(
            monkeypatch,
            {"text": "Provider output must not be used."},
            message=message,
        )

        assert client.calls == [], message
        assert response["provider"] == "deterministic"
        assert response["action_request"]["capability_id"] == "led.natural_fit.collection.apply"
        assert response["action_request"]["phase"] == "preview"
        assert response["action_request"]["payload"] == {"preset_id": "neo_geo_mvs_4568"}
        assert "action_error" not in response


def test_natural_fit_status_is_authoritative_and_never_uses_general_applied_count(monkeypatch):
    status = {
        "neo_geo_enabled": True,
        "applied_count": 999,
        "presets": {
            "neo_geo_mvs_4568": {
                "matching_game_count": 12,
                "ready": False,
                "blockers": ["Cabinet binding record is missing"],
                "blocker_codes": ["cabinet_binding_missing"],
            }
        },
    }
    response, client = _chat_from_result(
        monkeypatch,
        {"text": "Provider output must not be used."},
        message="Is the Neo Geo Natural Fit preset active?",
        natural_fit_status=status,
    )

    assert client.calls == []
    assert response["provider"] == "deterministic"
    assert "transactional state is enabled" in response["reply"]
    assert "12" in response["reply"]
    assert "Cabinet binding record is missing" in response["reply"]
    assert "Physical verification has not been recorded" in response["reply"]
    assert "999" not in response["reply"]
    assert "action_request" not in response
    assert "action_error" not in response

    for message in (
        "Were you able to apply the Natural Fit configuration to the Neo Geo games?",
        "Did you apply the Neo Geo preset?",
        "Were the Natural Fit changes applied to the Neo Geo games?",
        "Is comfort fit applied to the Neo Geo games?",
    ):
        screenshot_response, screenshot_client = _chat_from_result(
            monkeypatch,
            {"text": "Provider output must not be used."},
            message=message,
            natural_fit_status=status,
        )
        assert screenshot_client.calls == [], message
        assert screenshot_response["model"] == "natural_fit_status"
        assert "transactional state is enabled" in screenshot_response["reply"]
        assert "action_request" not in screenshot_response
        assert "action_error" not in screenshot_response


def test_natural_fit_read_only_and_negative_turns_do_not_synthesize_preview(
    monkeypatch,
):
    for message in (
        "What is the Neo Geo preset?",
        "Show me the Neo Geo Natural Fit preset",
        "Explain Natural Fit for Neo Geo",
        "Is Neo Geo Natural Fit active?",
        "Which Neo Geo buttons are 4, 5, 6, and 8?",
        "Did you apply the Neo Geo preset?",
        "Why did you say apply the Neo Geo preset?",
        "Do not apply the Neo Geo preset",
    ):
        response, _client = _chat_from_result(
            monkeypatch,
            {"text": "I can explain that without changing anything."},
            message=message,
        )

        assert "action_request" not in response, message


def test_comfort_fit_wording_reaches_the_lane_without_naming_neo_geo():
    classify = blinky_chat_service.classify_neo_geo_natural_fit_intent

    for phrasing in (
        "I need to make a natural fit for the",
        "I would like the games to be comfort fit.",
        "Comfort fit please",
        "turn on comfort fit",
        "enable comfort fit",
        "put comfort fit on",
        "can you comfort fit the neo geo games",
        "can we get comfort fit going",
        "hey blinky comfort fit the games",
        "okay comfort fit the neo geo stuff",
        "lets do comfort fit",
        "we want comfort fit",
        "would you mind applying comfort fit",
        "do the comfort fit thing",
        "give me the comfort fit",
        "gimme the comfort fit",
        "fire up the comfort fit",
        "throw the comfort fit on",
    ):
        assert classify(phrasing) == "preview", phrasing

    for phrasing in (
        "comfort fit off",
        "turn comfort fit off",
        "turn comfort fit back off",
        "take comfort fit off",
        "get rid of comfort fit",
        "shut off comfort fit",
        "shut down comfort fit",
        "kill the comfort fit",
        "comfort fit sucks take it off",
        "put it back the way it was before comfort fit",
        "no more comfort fit",
    ):
        assert classify(phrasing) == "inverse", phrasing

    for phrasing in (
        "is comfort fit on?",
        "is natural fit currently running",
        "do we have comfort fit on right now",
    ):
        assert classify(phrasing) == "status", phrasing

    for phrasing in (
        "Make Missile Command comfort fit",
        "comfort fit missiles",
        "natural fit missle command",
        "make galaga a natural fit",
        "comfort fit street fighter",
        "use the neo geo shader preset in retroarch",
        "use the neo geo preset for the gunner crosshair",
        "set the neo geo preset marquee image",
        "chuck set up street fighter and neo geo natural fit is next",
        "comfort fit neo geo but not metal slug",
        "comfort fit needs to go",
        "why would i want a natural fit?",
        "What is comfort fit?",
    ):
        assert classify(phrasing) == "none", phrasing


class _FailingAIClient:
    cabinet_id = "cabinet-test"

    def __init__(self):
        self.calls = []

    def call_ai(self, **kwargs):
        self.calls.append(kwargs)
        raise requests.RequestException("proxy unreachable")


def _chat_from_provider_failure(monkeypatch, *, message):
    client = _FailingAIClient()
    monkeypatch.setattr(blinky_chat_service, "SecureAIClient", lambda: client)
    monkeypatch.setattr(blinky_chat_service, "route_for_text", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        blinky_chat_service,
        "detect_direct_template",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        blinky_chat_service,
        "_build_system_prompt",
        lambda **kwargs: "blinky prompt",
    )
    response = blinky_chat_service.chat_with_blinky(
        message=message,
        history=[],
        cabinet_id="cabinet-test",
        layout_controls_mapping=_complete_layout_controls_mapping(),
    )
    return response, client


def test_provider_failure_fallback_knows_the_comfort_fit_program(monkeypatch):
    response, client = _chat_from_provider_failure(
        monkeypatch,
        message="Turn the neo geo buttons blue",
    )

    assert len(client.calls) == 1
    assert response["model"] == "provider-unavailable"
    assert "comfort-fit program" in response["reply"]
    assert "4/5/6/8" in response["reply"]
    assert "Device Doctor" not in response["reply"]
    assert response["action_error"]["code"] == "provider_unavailable"
    assert "comfort fit" in response["action_error"]["message"].lower()


def test_provider_failure_fallback_answers_comfort_fit_questions(monkeypatch):
    response, _client = _chat_from_provider_failure(
        monkeypatch,
        message="What is comfort fit?",
    )

    assert response["model"] == "provider-unavailable"
    assert "comfort-fit program" in response["reply"]
    assert "Cabinet Coordination" in response["reply"]


def test_provider_failure_fallback_stays_generic_without_program_wording(monkeypatch):
    response, _client = _chat_from_provider_failure(
        monkeypatch,
        message="Why are my marquee lights flickering?",
    )

    assert response["model"] == "provider-unavailable"
    assert "Device Doctor" in response["reply"]
    assert "comfort-fit program" not in response["reply"]


def test_natural_fit_inverse_mutations_are_visibly_blocked(monkeypatch):
    for message in (
        "Remove the Neo Geo preset",
        "Disable Natural Fit for Neo Geo",
        "Revert the Neo Geo Natural Fit preset",
        "Reset the Neo Geo preset",
        "Do not apply the Neo Geo preset",
        "Don't comfort fit the Neo Geo games",
    ):
        response, _client = _chat_from_result(
            monkeypatch,
            {"text": "I can take care of that."},
            message=message,
        )

        assert "action_request" not in response, message
        assert response["action_error"]["code"] == (
            "unsupported_natural_fit_operation"
        ), message


def test_unfamiliar_persistent_change_wording_still_fails_closed(monkeypatch):
    for message in (
        "Turn the buttons blue",
        "Put the LEDs in rainbow mode",
        "Give this game the night profile",
        "The bottom row should be blue",
    ):
        response, _client = _chat_from_result(
            monkeypatch,
            {"text": "Sure, I'll take care of that."},
            message=message,
        )
        assert response["action_error"]["code"] == "missing_action_request", message


def test_clear_read_only_led_turns_remain_text_compatible(monkeypatch):
    for message in (
        "Show my current LED profile",
        "What is the LED status?",
        "My lights are flickering",
    ):
        response, _client = _chat_from_result(
            monkeypatch,
            {"text": "Here is the requested status."},
            message=message,
        )
        assert "action_error" not in response, message


def test_unprompted_done_and_live_claim_is_truth_guarded(monkeypatch):
    response, _client = _chat_from_result(
        monkeypatch,
        {"text": "Done — your new lighting settings are live."},
        message="Hello Blinky",
    )

    assert response["action_error"]["code"] == "unverified_action_claim"
    assert "settings are live" not in response["reply"].lower()


def test_preview_payload_rejects_unknown_identity_fields(monkeypatch):
    result = {
        "content": [
            {
                "type": "tool_use",
                "name": "propose_blinky_preview",
                "input": {
                    "capability_id": "led.game_profile.apply",
                    "phase": "preview",
                    "title": "Preview game lighting",
                    "payload": {
                        "game_id": "missile-command",
                        "profile_name": "night",
                        "user_profile_id": "other-user",
                    },
                },
            }
        ]
    }

    response, _client = _chat_from_result(monkeypatch, result)

    assert response["action_error"]["code"] == "invalid_preview_payload"
    assert "user_profile_id" in response["action_error"]["message"]


def test_preview_payload_rejects_wrong_types(monkeypatch):
    result = {
        "content": [
            {
                "type": "tool_use",
                "name": "propose_blinky_preview",
                "input": {
                    "capability_id": "led.channel.apply",
                    "phase": "preview",
                    "title": "Preview channel mapping",
                    "payload": {
                        "updates": [
                            {
                                "logical_button": "p1.button1",
                                "device_id": "ledwiz-1",
                                "channel": "1",
                            }
                        ]
                    },
                },
            }
        ]
    }

    response, _client = _chat_from_result(monkeypatch, result)

    assert response["action_error"]["code"] == "invalid_preview_payload"
    assert "channel" in response["action_error"]["message"]


def test_preview_payload_rejects_oversized_values(monkeypatch):
    result = {
        "content": [
            {
                "type": "tool_use",
                "name": "propose_blinky_preview",
                "input": {
                    "capability_id": "led.platform_scheme.apply",
                    "phase": "preview",
                    "title": "Preview platform lighting",
                    "payload": {
                        "platform": "S" * 200,
                        "profile_name": "night",
                    },
                },
            }
        ]
    }

    response, _client = _chat_from_result(monkeypatch, result)

    assert response["action_error"]["code"] == "invalid_preview_payload"
    assert "platform" in response["action_error"]["message"]


def test_malformed_provider_shapes_fail_without_attribute_error(monkeypatch):
    response, client = _chat_from_result(
        monkeypatch,
        {
            "candidates": [{"content": "not-an-object"}],
            "content": {"unexpected": True},
            "choices": [{"message": "not-an-object"}],
        },
        message="Hello Blinky",
    )

    assert response["action_error"]["code"] == "empty_model_response"
    assert len(client.calls) == 2


def test_neo_geo_bulk_platform_layout_is_redirected_to_design_first(monkeypatch):
    result = {
        "content": [
            {
                "type": "tool_use",
                "name": "propose_blinky_preview",
                "input": {
                    "capability_id": "led.platform_scheme.apply",
                    "phase": "preview",
                    "title": "Preview Neo Geo platform layout",
                    "payload": {"platform": "OTHER", "profile_name": "fergdaddy"},
                },
            }
        ]
    }

    response, _client = _chat_from_result(
        monkeypatch,
        result,
        message="Change every Neo Geo game to this layout",
    )

    assert response["model"] == "legacy_numeric_layout_retired"
    assert "action_request" not in response
    assert "action_error" not in response


def test_neo_geo_mapping_request_cannot_select_natural_fit_without_name(monkeypatch):
    result = {
        "content": [
            {
                "type": "tool_use",
                "name": "propose_blinky_preview",
                "input": {
                    "capability_id": "led.natural_fit.collection.apply",
                    "phase": "preview",
                    "title": "Map every Neo Geo game",
                    "payload": {"preset_id": "neo_geo_mvs_4568"},
                },
            }
        ]
    }

    response, client = _chat_from_result(
        monkeypatch,
        result,
        message="Change all Neo Geo games from buttons 1, 2, 3, 4 to 4, 5, 6, 8.",
    )

    assert response["model"] == "legacy_numeric_layout_retired"
    assert "action_request" not in response
    assert "action_error" not in response
    assert client.calls == []


def test_neo_geo_mapping_request_cannot_select_old_platform_tool(monkeypatch):
    result = {
        "content": [
            {
                "type": "tool_use",
                "name": "propose_blinky_preview",
                "input": {
                    "capability_id": "led.platform_scheme.apply",
                    "phase": "preview",
                    "title": "Preview Neo Geo platform layout",
                    "payload": {"platform": "Arcade MAME"},
                },
            }
        ]
    }

    response, _client = _chat_from_result(
        monkeypatch,
        result,
        message=(
            "For all Neo Geo games, change the four action button mappings from "
            "1, 2, 3, 4 to physical buttons 4, 5, 6, and 8 for both players."
        ),
    )

    assert response["model"] == "legacy_numeric_layout_retired"
    assert "action_request" not in response
    assert "action_error" not in response


def test_neo_geo_collection_button_mapping_stays_in_blinkys_coupled_lane():
    assert route_for_text(
        "Change the button mapping for all Neo Geo games from 1, 2, 3, 4 to 4, 5, 6, 8."
    ) is None
    assert route_for_text("Remap a button on my cabinet encoder")["targetGem"] == "Controls"


def test_provider_cannot_select_natural_fit_without_explicit_current_intent(
    monkeypatch,
):
    result = {
        "content": [
            {
                "type": "tool_use",
                "name": "propose_blinky_preview",
                "input": {
                    "capability_id": "led.natural_fit.collection.apply",
                    "phase": "preview",
                    "title": "Preview collection",
                    "payload": {"preset_id": "neo_geo_mvs_4568"},
                },
            }
        ]
    }

    for message in (
        "Use the structured collection proposal exactly as supplied.",
        "Explain Natural Fit for Neo Geo.",
    ):
        response, client = _chat_from_result(
            monkeypatch,
            result,
            message=message,
        )

        assert len(client.calls) == 1
        assert "action_request" not in response
        assert response["action_error"]["code"] == (
            "natural_fit_explicit_intent_required"
        )


def test_neo_geo_natural_fit_rejects_model_supplied_rom_list():
    action, error = _validate_natural_fit_candidate(
        message="Preview the Neo Geo Natural Fit preset.",
        payload={
            "preset_id": "neo_geo_mvs_4568",
            "roms": ["mslug"],
        },
    )

    assert action is None
    assert error["code"] == "invalid_preview_payload"
    assert "roms" in error["message"]


def test_native_natural_fit_empty_payload_normalizes_for_explicit_preview():
    action, error = _validate_natural_fit_candidate(
        message="Preview the Neo Geo Natural Fit preset.",
        payload={},
    )

    assert error is None
    assert action["payload"] == {"preset_id": "neo_geo_mvs_4568"}


def test_native_natural_fit_wrong_preset_and_non_preview_phase_are_rejected():
    action, error = _validate_natural_fit_candidate(
        message="Preview the Neo Geo Natural Fit preset.",
        payload={"preset_id": "different_preset"},
    )
    assert action is None
    assert error["code"] == "invalid_preview_payload"

    action, error = _validate_natural_fit_candidate(
        message="Preview the Neo Geo Natural Fit preset.",
        payload={},
        phase="apply",
    )
    assert action is None
    assert error["code"] == "direct_apply_rejected"


def test_blinky_router_reads_natural_fit_status_only_for_status_intent(monkeypatch, tmp_path):
    service_calls = []
    chat_statuses = []

    class FakeNaturalFitService:
        def __init__(self, drive_root):
            service_calls.append(("init", drive_root))

        def status(self, *, cabinet_id):
            service_calls.append(("status", cabinet_id))
            return {
                "neo_geo_enabled": False,
                "presets": {
                    "neo_geo_mvs_4568": {
                        "matching_game_count": 3,
                        "ready": True,
                        "blockers": [],
                    }
                },
            }

    def fake_chat_with_blinky(**kwargs):
        chat_statuses.append(kwargs["natural_fit_status"])
        return {
            "reply": "Truthful response",
            "isDiagnosisMode": False,
            "provider": "deterministic",
            "model": "test",
        }

    monkeypatch.setattr(blinky_chat_router, "require_scope", lambda *args, **kwargs: None)
    monkeypatch.setattr(blinky_chat_router, "NaturalFitService", FakeNaturalFitService)
    monkeypatch.setattr(blinky_chat_router, "chat_with_blinky", fake_chat_with_blinky)
    request = SimpleNamespace(
        headers={"x-device-id": "cabinet-test"},
        app=SimpleNamespace(state=SimpleNamespace(drive_root=tmp_path)),
    )

    asyncio.run(
        blinky_chat_router.blinky_chat(
            request,
            blinky_chat_router.BlinkyChatRequest(
                message="What is the Neo Geo Natural Fit status?"
            ),
        )
    )
    asyncio.run(
        blinky_chat_router.blinky_chat(
            request,
            blinky_chat_router.BlinkyChatRequest(
                message="Preview the Neo Geo Natural Fit preset"
            ),
        )
    )

    assert service_calls == [("init", tmp_path), ("status", "cabinet-test")]
    assert chat_statuses[0]["presets"]["neo_geo_mvs_4568"]["matching_game_count"] == 3
    assert chat_statuses[1] is None


def test_blinky_router_passes_the_file_only_cabinet_legend(monkeypatch, tmp_path):
    controls_mapping = _complete_layout_controls_mapping()
    led_channels_mapping = _complete_design_led_channels_mapping()
    mapping_calls = []
    chat_calls = []

    class FakeLEDMappingService:
        def __init__(self, drive_root, manifest):
            mapping_calls.append(("init", drive_root, manifest))

        def load_controls_mapping(self):
            mapping_calls.append(("load",))
            return controls_mapping

    def fake_chat_with_blinky(**kwargs):
        chat_calls.append(kwargs)
        return {
            "reply": "Preparing preview.",
            "isDiagnosisMode": False,
            "provider": "deterministic",
            "model": "design_preference_preview",
        }

    monkeypatch.setattr(blinky_chat_router, "require_scope", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        blinky_chat_router,
        "LEDMappingService",
        FakeLEDMappingService,
    )
    monkeypatch.setattr(blinky_chat_router, "chat_with_blinky", fake_chat_with_blinky)
    channels_path = tmp_path / "configs" / "ledblinky" / "led_channels.json"
    channels_path.parent.mkdir(parents=True)
    channels_path.write_text(json.dumps(led_channels_mapping), encoding="utf-8")
    request = SimpleNamespace(
        headers={"x-device-id": "cabinet-test"},
        app=SimpleNamespace(
            state=SimpleNamespace(
                drive_root=tmp_path,
                manifest={"sanctioned_paths": ["config/mappings"]},
            )
        ),
    )

    asyncio.run(
        blinky_chat_router.blinky_chat(
            request,
            blinky_chat_router.BlinkyChatRequest(
                message=(
                    "For all the Neo Geo games change it from 4, 1, 2, 3 "
                    "to 4, 5, 6, and 8."
                )
            ),
        )
    )

    assert mapping_calls == [
        ("init", tmp_path, {"sanctioned_paths": ["config/mappings"]}),
        ("load",),
    ]
    assert chat_calls[0]["layout_controls_mapping"] == controls_mapping
    assert chat_calls[0]["design_led_channels_mapping"] == led_channels_mapping


def test_blinky_router_soft_fails_corrupt_utility_led_bindings(
    monkeypatch,
    tmp_path,
):
    chat_calls = []

    class FakeLEDMappingService:
        def __init__(self, drive_root, manifest):
            self.drive_root = drive_root

        def load_controls_mapping(self):
            return _complete_layout_controls_mapping()

    def fake_chat_with_blinky(**kwargs):
        chat_calls.append(kwargs)
        return {
            "reply": "Read-only response.",
            "isDiagnosisMode": False,
            "provider": "deterministic",
            "model": "test",
        }

    channels_path = tmp_path / "configs" / "ledblinky" / "led_channels.json"
    channels_path.parent.mkdir(parents=True)
    channels_path.write_text("{not-json", encoding="utf-8")
    monkeypatch.setattr(blinky_chat_router, "require_scope", lambda *args, **kwargs: None)
    monkeypatch.setattr(blinky_chat_router, "LEDMappingService", FakeLEDMappingService)
    monkeypatch.setattr(blinky_chat_router, "chat_with_blinky", fake_chat_with_blinky)
    request = SimpleNamespace(
        headers={"x-device-id": "cabinet-test"},
        app=SimpleNamespace(
            state=SimpleNamespace(
                drive_root=tmp_path,
                manifest={},
            )
        ),
    )

    response = asyncio.run(
        blinky_chat_router.blinky_chat(
            request,
            blinky_chat_router.BlinkyChatRequest(message="What is visible?"),
        )
    )

    assert response.reply == "Read-only response."
    assert "status_error" in chat_calls[0]["design_led_channels_mapping"]


def test_blinky_router_status_read_failure_is_reply_only(monkeypatch, tmp_path):
    class FailingNaturalFitService:
        def __init__(self, drive_root):
            self.drive_root = drive_root

        def status(self, *, cabinet_id):
            raise OSError("catalog offline")

    def fake_chat_with_blinky(**kwargs):
        return {
            "reply": blinky_chat_service._natural_fit_status_reply(
                kwargs["natural_fit_status"]
            ),
            "isDiagnosisMode": False,
            "provider": "deterministic",
            "model": "natural_fit_status",
        }

    monkeypatch.setattr(blinky_chat_router, "require_scope", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        blinky_chat_router,
        "NaturalFitService",
        FailingNaturalFitService,
    )
    monkeypatch.setattr(blinky_chat_router, "chat_with_blinky", fake_chat_with_blinky)
    request = SimpleNamespace(
        headers={"x-device-id": "cabinet-test"},
        app=SimpleNamespace(state=SimpleNamespace(drive_root=tmp_path)),
    )

    response = asyncio.run(
        blinky_chat_router.blinky_chat(
            request,
            blinky_chat_router.BlinkyChatRequest(
                message=(
                    "Were you able to apply the Natural Fit configuration "
                    "to the Neo Geo games?"
                )
            ),
        )
    )

    assert "transactional status could not be read" in response.reply
    assert "catalog offline" in response.reply
    assert "Physical verification has not been recorded" in response.reply
    assert response.action_request is None
    assert response.action_error is None


def test_multiple_preview_requests_fail_closed(monkeypatch):
    call = {
        "type": "tool_use",
        "name": "propose_blinky_preview",
        "input": {
            "capability_id": "led.profile.apply",
            "phase": "preview",
            "title": "Preview profile",
            "payload": {},
        },
    }
    response, _client = _chat_from_result(
        monkeypatch,
        {"content": [call, call]},
    )

    assert response["action_error"]["code"] == "multiple_action_requests"
    assert "action_request" not in response


def test_deterministic_unsupported_change_returns_blocked_card(monkeypatch):
    client = _FakeAIClient({})
    monkeypatch.setattr(blinky_chat_service, "SecureAIClient", lambda: client)

    response = blinky_chat_service.chat_with_blinky(
        message="Can I have a different color for each player?",
        history=[],
        cabinet_id="cabinet-test",
    )

    assert response["directTemplate"] == "profile_specific_lighting_request"
    assert response["action_error"]["code"] == "profile_specific_lighting_request_blocked"
    assert client.calls == []


def test_deterministic_voice_write_returns_blocked_card(monkeypatch):
    client = _FakeAIClient({})
    monkeypatch.setattr(blinky_chat_service, "SecureAIClient", lambda: client)

    response = blinky_chat_service.chat_with_blinky(
        message="Apply the profile",
        history=[],
        cabinet_id="cabinet-test",
        turn_mode="voice",
    )

    assert response["directTemplate"] == "voice_mode_write_request"
    assert response["action_error"]["code"] == "voice_mode_write_request_blocked"
    assert client.calls == []


def test_deterministic_routed_change_returns_blocked_card(monkeypatch):
    client = _FakeAIClient({})
    monkeypatch.setattr(blinky_chat_service, "SecureAIClient", lambda: client)

    response = blinky_chat_service.chat_with_blinky(
        message="Change the button mapping",
        history=[],
        cabinet_id="cabinet-test",
    )

    assert response["routed"]
    assert response["action_error"]["code"] == "routed_change_not_owned"
    assert client.calls == []
