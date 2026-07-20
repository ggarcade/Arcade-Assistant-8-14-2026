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


class _CapturingProviderClient:
    cabinet_id = "test-cabinet"

    def __init__(self):
        self.kwargs = None

    def call_ai(self, *args, **kwargs):
        self.kwargs = kwargs
        return {
            "provider": "anthropic",
            "model": "claude-sonnet-5",
            "text": "PactoTech 2000T is connected.",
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


def test_chuck_service_injects_authoritative_live_board_context(monkeypatch):
    client = _CapturingProviderClient()
    monkeypatch.setattr(chuck_service, "SecureAIClient", lambda: client)
    monkeypatch.setattr(
        chuck_service,
        "detect_arcade_boards",
        lambda: [
            {
                "name": "USB Input Device",
                "vid": "0xd209",
                "pid": "0x15a1",
                "detected": True,
                "source": "device_scanner",
            },
            {
                "name": "PactoTech 2000T",
                "vid": "0x045e",
                "pid": "0x028e",
                "vid_pid": "045e:028e",
                "board_type": "Pacto_2000T",
                "players": 2,
                "xinput_interfaces": ["IG_00", "IG_01"],
                "confidence": 0.98,
                "authority_status": "cabinet_authoritative",
                "detected": True,
                "source": "encoder_detector_pnp_topology",
            },
        ],
    )

    result = chuck_service.chat_with_chuck(
        message="What board is physically connected?",
        history=[],
        cabinet_id="test-cabinet",
        turn_mode="chat",
        session_audience="master_prep",
        extra_context={"live_hardware": {"connected_board": {"name": "stale browser value"}}},
    )

    assert result["reply"] == "PactoTech 2000T is connected."
    assert client.kwargs is not None
    system_prompt = client.kwargs["system"]
    assert '"name": "PactoTech 2000T"' in system_prompt
    assert '"vid": "0x045e"' in system_prompt
    assert '"pid": "0x028e"' in system_prompt
    assert '"players": 2' in system_prompt
    assert '"xinput_interfaces": [' in system_prompt
    assert "stale browser value" not in system_prompt
