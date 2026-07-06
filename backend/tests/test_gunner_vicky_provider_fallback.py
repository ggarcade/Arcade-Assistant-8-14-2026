import requests

from backend.services import gunner_chat_service, vicky_service


class _FailingAIClient:
    cabinet_id = "cabinet-test"

    def call_ai(self, **kwargs):
        raise requests.HTTPError("429 rate limited")


class _FakeReadinessService:
    def __init__(self, payload):
        self.payload = payload

    def build(self, drive_root, runtime_context=None):
        return self.payload


def test_gunner_chat_returns_local_readiness_when_ai_provider_is_exhausted(monkeypatch):
    monkeypatch.setattr(gunner_chat_service, "SecureAIClient", lambda: _FailingAIClient())
    monkeypatch.setattr(
        gunner_chat_service,
        "_build_system_prompt",
        lambda extra_context, is_diagnosis_mode: "gunner prompt",
    )
    monkeypatch.setattr(
        gunner_chat_service,
        "GunnerReadinessService",
        lambda: _FakeReadinessService(
            {
                "status": "blocked",
                "summary": "No Retro Shooter light gun is detected.",
                "next_action": "Connect the Retro Shooter gun or receiver.",
            }
        ),
    )

    result = gunner_chat_service.chat_with_gunner(
        messages=[{"role": "user", "content": "status"}],
        cabinet_id="cabinet-test",
    )

    assert result["provider"] == "local"
    assert result["model"] == "provider-unavailable"
    assert "Status: blocked." in result["reply"]
    assert "No Retro Shooter light gun is detected." in result["reply"]
    assert "Connect the Retro Shooter gun or receiver." in result["reply"]


def test_vicky_chat_returns_local_readiness_when_ai_provider_is_exhausted(monkeypatch):
    monkeypatch.setattr(vicky_service, "SecureAIClient", lambda: _FailingAIClient())
    monkeypatch.setattr(
        vicky_service,
        "_build_system_prompt",
        lambda extra_context, is_diagnosis_mode: "vicky prompt",
    )
    monkeypatch.setattr(
        vicky_service,
        "VickyReadinessService",
        lambda: _FakeReadinessService(
            {
                "status": "ready",
                "summary": "Voice, TTS, and active actor evidence show no current blockers.",
                "next_action": "Vicky can listen, speak, and identify the active cabinet actor.",
            }
        ),
    )

    result = vicky_service.chat_with_vicky(
        messages=[{"role": "user", "content": "status"}],
        cabinet_id="cabinet-test",
    )

    assert result["provider"] == "local"
    assert result["model"] == "provider-unavailable"
    assert "Status: ready." in result["reply"]
    assert "Voice, TTS, and active actor evidence show no current blockers." in result["reply"]
    assert "Vicky can listen, speak, and identify the active cabinet actor." in result["reply"]
