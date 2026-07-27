import requests

from backend.services import blinky_chat_service, chuck_service


class _FailingAIClient:
    cabinet_id = "cabinet-test"

    def call_ai(self, **kwargs):
        raise requests.HTTPError("429 rate limited")


def test_chuck_chat_returns_local_readiness_when_ai_provider_is_exhausted(monkeypatch):
    monkeypatch.setattr(chuck_service, "SecureAIClient", lambda: _FailingAIClient())
    monkeypatch.setattr(
        chuck_service,
        "_build_system_prompt",
        lambda extra_context, is_diagnosis_mode, turn_mode, session_audience: "chuck prompt",
    )
    monkeypatch.setattr(
        chuck_service,
        "build_chuck_readiness",
        lambda drive_root: {
            "status": "needs_setup",
            "summary": "Chuck needs an encoder board scan or declaration before controls can be trusted.",
            "next_action": "Connect the encoder board, then run Test controls in Chuck.",
        },
    )

    result = chuck_service.chat_with_chuck(
        message="status",
        history=[],
        cabinet_id="cabinet-test",
    )

    assert result["provider"] == "local"
    assert result["model"] == "provider-unavailable"
    assert "Status: needs setup." in result["reply"]
    assert "encoder board scan or declaration" in result["reply"]
    assert "run Test controls" in result["reply"]


def test_blinky_chat_returns_local_readiness_when_ai_provider_is_exhausted(monkeypatch):
    monkeypatch.setattr(blinky_chat_service, "SecureAIClient", lambda: _FailingAIClient())
    monkeypatch.setattr(
        blinky_chat_service,
        "_build_system_prompt",
        lambda extra_context, is_diagnosis_mode, turn_mode, session_audience: "blinky prompt",
    )

    result = blinky_chat_service.chat_with_blinky(
        message="status",
        history=[],
        cabinet_id="cabinet-test",
    )

    assert result["provider"] == "local"
    assert result["model"] == "provider-unavailable"
    assert "Status: degraded." in result["reply"]
    assert "physical LED proof still requires" in result["reply"]
    assert "Device Doctor or Roll Call" in result["reply"]
    assert "action_error" not in result


def test_blinky_provider_failure_blocks_persistent_change(monkeypatch):
    monkeypatch.setattr(blinky_chat_service, "SecureAIClient", lambda: _FailingAIClient())
    monkeypatch.setattr(
        blinky_chat_service,
        "_build_system_prompt",
        lambda extra_context, is_diagnosis_mode, turn_mode, session_audience: "blinky prompt",
    )

    result = blinky_chat_service.chat_with_blinky(
        message="Change the LED layout to blue",
        history=[],
        cabinet_id="cabinet-test",
    )

    assert result["action_error"]["code"] == "provider_unavailable"
    assert "action_request" not in result
