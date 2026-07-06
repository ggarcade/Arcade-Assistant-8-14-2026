from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import sam as sam_router_module
from backend.services import sam_service


@pytest.fixture
def sam_client(tmp_path):
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.include_router(sam_router_module.router, prefix="/api/local/sam")
    return TestClient(app)


def _state_headers():
    return {
        "x-scope": "state",
        "x-device-id": "cabinet-test",
        "x-panel": "scorekeeper",
    }


def test_sam_chat_returns_text_only_response_and_caps_route_history(sam_client, monkeypatch):
    captured = {}

    def fake_chat_with_sam(**kwargs):
        captured.update(kwargs)
        return {
            "reply": "Use the visible tournament controls.",
            "provider": "test",
            "model": "fake",
            "action": {"type": "create_tournament"},
        }

    monkeypatch.setattr(sam_router_module, "chat_with_sam", fake_chat_with_sam)
    messages = [
        {"role": "user" if index % 2 == 0 else "assistant", "content": f"message {index}"}
        for index in range(30)
    ]

    response = sam_client.post(
        "/api/local/sam/chat",
        headers=_state_headers(),
        json={"messages": messages, "cabinet_id": "cabinet-test"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body == {
        "reply": "Use the visible tournament controls.",
        "persona": "sam",
        "provider": "test",
        "model": "fake",
    }
    assert "action" not in body
    assert "tool_action" not in body
    assert len(captured["messages"]) == sam_service.SAM_CHAT_HISTORY_LIMIT
    assert captured["messages"][0]["content"] == "message 18"
    assert captured["messages"][-1]["content"] == "message 29"


@pytest.mark.parametrize(
    "prompt",
    [
        "How do I start a tournament?",
        "If I want to start a tournament, how would I do that?",
        "So if I were to",
    ],
)
def test_sam_chat_canary_prompts_do_not_create_tournament_files(sam_client, tmp_path, monkeypatch, prompt):
    def fake_chat_with_sam(**_kwargs):
        return {
            "reply": "I can explain the visible tournament steps without creating anything.",
            "provider": "test",
            "model": "fake",
        }

    monkeypatch.setattr(sam_router_module, "chat_with_sam", fake_chat_with_sam)

    response = sam_client.post(
        "/api/local/sam/chat",
        headers=_state_headers(),
        json={"messages": [{"role": "user", "content": prompt}], "cabinet_id": "cabinet-test"},
    )

    assert response.status_code == 200
    tournaments_dir = Path(tmp_path) / ".aa" / "state" / "scorekeeper" / "tournaments"
    assert not tournaments_dir.exists() or not list(tournaments_dir.glob("*.json"))


def test_sam_chat_injects_local_tournament_history_context(sam_client, tmp_path, monkeypatch):
    captured = {}
    tournaments_dir = Path(tmp_path) / ".aa" / "state" / "scorekeeper" / "tournaments"
    tournaments_dir.mkdir(parents=True, exist_ok=True)
    tournaments_dir.joinpath("sf2.json").write_text(
        """
{
  "id": "sf2",
  "name": "Street Fighter II Friday",
  "game": "Street Fighter II",
  "players": ["Dad", "Mike"],
  "created_at": "2026-06-03T20:00:00",
  "status": "completed",
  "winner": "Dad",
  "champion": "Dad",
  "matches": [
    {
      "match_index": 0,
      "round": 1,
      "player1": "Dad",
      "player2": "Mike",
      "winner": "Dad",
      "status": "completed"
    }
  ]
}
""".strip(),
        encoding="utf-8",
    )

    def fake_chat_with_sam(**kwargs):
        captured.update(kwargs)
        return {
            "reply": "Dad won the Street Fighter II tournament.",
            "provider": "test",
            "model": "fake",
        }

    monkeypatch.setattr(sam_router_module, "chat_with_sam", fake_chat_with_sam)

    response = sam_client.post(
        "/api/local/sam/chat",
        headers=_state_headers(),
        json={
            "messages": [{"role": "user", "content": "Who won the Street Fighter II tournament?"}],
            "cabinet_id": "cabinet-test",
        },
    )

    assert response.status_code == 200
    context = captured["extra_context"]
    assert context["samCapabilities"]["modeRules"]["voice"]
    assert context["activePlayer"]["displayName"] == "Guest"
    assert context["tournamentHistory"]["count"] == 1
    assert context["tournamentHistory"]["tournaments"][0]["champion"] == "Dad"


def test_sam_service_caps_oversized_history_before_ai_client(monkeypatch):
    captured = {}

    class FakeSecureAIClient:
        cabinet_id = "cabinet-test"

        def call_ai(self, **kwargs):
            captured.update(kwargs)
            return {"text": "Capped history received.", "provider": "test", "model": "fake"}

    monkeypatch.setattr(sam_service, "SecureAIClient", FakeSecureAIClient)
    messages = [
        {"role": "user" if index % 2 == 0 else "assistant", "content": f"message {index}"}
        for index in range(50)
    ]

    result = sam_service.chat_with_sam(
        messages=messages,
        cabinet_id="cabinet-test",
        extra_context=None,
    )

    assert result["reply"] == "Capped history received."
    assert len(captured["messages"]) == sam_service.SAM_CHAT_HISTORY_LIMIT
    assert captured["messages"][0]["content"] == "message 38"
    assert captured["messages"][-1]["content"] == "message 49"
