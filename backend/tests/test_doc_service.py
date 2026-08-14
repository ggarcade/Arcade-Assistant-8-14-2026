import logging

import pytest
import requests

from backend.services import doc_service


class _FakeAIClient:
    cabinet_id = "client-cabinet"

    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.calls = []

    def call_ai(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.result


def _chat(monkeypatch, client):
    monkeypatch.setattr(doc_service, "SecureAIClient", lambda: client)
    monkeypatch.setattr(
        doc_service,
        "_build_system_prompt",
        lambda extra_context: "doc prompt",
    )
    return doc_service.chat_with_doc(
        message="  Check the cabinet health.  ",
        history=[
            {"role": "user", "content": "  Previous question.  "},
            {"role": "assistant", "content": "  Previous answer.  "},
        ],
        cabinet_id="cabinet-test",
        extra_context={"status": "online"},
    )


def test_completed_response_preserves_reply_and_exact_request(monkeypatch):
    client = _FakeAIClient(
        {
            "content": [{"type": "text", "text": " Cabinet health is stable. "}],
            "provider": "google",
            "model": "gemini-test",
            "stop_reason": "end_turn",
        }
    )

    response = _chat(monkeypatch, client)

    assert response == {
        "reply": "Cabinet health is stable.",
        "provider": "google",
        "model": "gemini-test",
        "cabinet_id": "cabinet-test",
        "isDiagnosisMode": True,
    }
    assert client.calls == [
        {
            "panel": "doc",
            "messages": [
                {"role": "user", "content": "Previous question."},
                {"role": "assistant", "content": "Previous answer."},
                {"role": "user", "content": "Check the cabinet health."},
            ],
            "cabinet_id": "cabinet-test",
            "system": "doc prompt",
            "max_tokens": 1024,
            "temperature": 0.4,
        }
    ]


def test_max_tokens_discards_partial_reply_for_stable_retry_message(
    monkeypatch, caplog
):
    partial_reply = "I am Doc, the System Health Monitor for"
    client = _FakeAIClient(
        {
            "content": [{"type": "text", "text": partial_reply}],
            "provider": "google",
            "model": "gemini-test",
            "stop_reason": " MAX_TOKENS ",
            "usage": {"input_tokens": 321, "output_tokens": 1024},
        }
    )

    with caplog.at_level(logging.WARNING, logger=doc_service.__name__):
        response = _chat(monkeypatch, client)

    assert response == {
        "reply": (
            "I couldn't complete that response within the safe length limit. "
            "Please retry with a narrower question."
        ),
        "provider": "google",
        "model": "gemini-test",
        "cabinet_id": "cabinet-test",
        "isDiagnosisMode": True,
    }
    assert partial_reply not in response["reply"]
    assert partial_reply not in caplog.text
    assert "Check the cabinet health." not in caplog.text
    assert response["reply"] not in caplog.text
    assert "provider=google" in caplog.text
    assert "model=gemini-test" in caplog.text
    assert "stop_reason=max_tokens" in caplog.text
    assert "input_tokens=321" in caplog.text
    assert "output_tokens=1024" in caplog.text


def test_empty_completed_response_raises_value_error(monkeypatch):
    client = _FakeAIClient(
        {
            "content": [],
            "provider": "google",
            "model": "gemini-test",
            "stop_reason": "end_turn",
        }
    )

    with pytest.raises(
        ValueError,
        match="panel=doc SecureAIClient returned an empty response",
    ):
        _chat(monkeypatch, client)


def test_requests_http_error_propagates_exactly(monkeypatch):
    error = requests.HTTPError("provider unavailable")
    client = _FakeAIClient(error=error)

    with pytest.raises(requests.HTTPError) as exc_info:
        _chat(monkeypatch, client)

    assert exc_info.value is error
