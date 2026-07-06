import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import backend.services.chuck_service as chuck_service


class _NoLlmClient:
    cabinet_id = "test-cabinet"

    def call_ai(self, *args, **kwargs):
        raise AssertionError("deterministic Chuck constitution path should skip the LLM")


class _ProviderOkClient:
    cabinet_id = "test-cabinet"

    def call_ai(self, *args, **kwargs):
        return {
            "provider": "anthropic",
            "model": "claude-sonnet-5",
            "text": "Chuck is online and ready to help with the controls.",
        }


def test_chuck_service_routes_out_of_lane_before_llm(monkeypatch):
    monkeypatch.setattr(chuck_service, "SecureAIClient", lambda: _NoLlmClient())

    result = chuck_service.chat_with_chuck(
        message="fix my light gun calibration",
        history=[],
        cabinet_id="test-cabinet",
        turn_mode="voice",
        session_audience="customer",
    )

    assert result["provider"] == "deterministic"
    assert result["model"] == "chuck_constitution"
    assert result["routed"]["targetGem"] == "Gunner"
    assert "Gunner" in result["reply"]


def test_chuck_service_direct_capability_template_before_llm(monkeypatch):
    monkeypatch.setattr(chuck_service, "SecureAIClient", lambda: _NoLlmClient())

    result = chuck_service.chat_with_chuck(
        message="what can you do?",
        history=[],
        cabinet_id="test-cabinet",
        turn_mode="chat",
        session_audience="master_prep",
    )

    assert result["provider"] == "deterministic"
    assert result["directTemplate"] == "capability_discovery"
    assert "controls.cabinet_mapping_global" in result["reply"]


def test_chuck_service_uses_provider_response_without_local_fallback(monkeypatch):
    monkeypatch.setattr(chuck_service, "SecureAIClient", lambda: _ProviderOkClient())

    result = chuck_service.chat_with_chuck(
        message="Hello Chuck, check in with me.",
        history=[],
        cabinet_id="test-cabinet",
        turn_mode="chat",
        session_audience="master_prep",
    )

    assert result["provider"] == "anthropic"
    assert result["model"] == "claude-sonnet-5"
    assert "ready to help" in result["reply"]
