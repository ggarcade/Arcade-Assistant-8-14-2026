import json
import os
import sys
from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.routers import sam as sam_router_module
from backend.routers.scorekeeper import get_high_scores_index_file, get_runtime_state_file
from backend.services.sam_constitution import detect_direct_template, route_for_text
from backend.services.sam_intent_classifier import classify
from backend.services.sam_title_resolution import apply_title_alias, load_title_aliases
from backend.services.sam_tournament_history import looks_like_tournament_history_query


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


def _write_high_scores_index(tmp_path, games):
    index_file = get_high_scores_index_file(tmp_path)
    index_file.parent.mkdir(parents=True, exist_ok=True)
    index_file.write_text(
        json.dumps({"version": 1, "last_updated": "2026-06-11T12:00:00", "games": games}),
        encoding="utf-8",
    )
    return index_file


@pytest.mark.parametrize(
    ("text", "target_gem", "situation"),
    [
        ("my encoder board for controls.json is broken", "Chuck", "handoff_chuck"),
        ("my dolphin gamepad config is wrong", "Wiz", "handoff_wiz"),
        ("fix my light gun aim", "Gunner", "handoff_gunner"),
        ("LaunchBox platform XML looks off", "LoRa", "handoff_lora"),
        ("the button lights are wrong", "Blinky", "handoff_blinky"),
        ("change the voice identity", "Vicky", "handoff_vicky"),
        ("show me system health", "Doc", "handoff_doc"),
        ("who made this game, some trivia please", "Dewey", "handoff_dewey"),
    ],
)
def test_classifier_matches_existing_route_handoffs(text, target_gem, situation):
    assert route_for_text(text, mode="voice", session_audience="customer") is not None

    verdict = classify(text, mode="voice", session_audience="customer")

    assert verdict["intent"] == "route_handoff"
    assert verdict["slots"]["targetGem"] == target_gem
    assert verdict["slots"]["situation"] == situation
    assert verdict["slots"]["message"]


@pytest.mark.parametrize(
    ("text", "mode", "expected_intent", "expected_situation"),
    [
        ("what can you do?", "chat", "capability_discovery", "capability_discovery"),
        ("is the score live?", "chat", "live_score_truth", "live_score_truth"),
        ("just save that score", "voice", "voice_write_request", "voice_mode_write_request"),
    ],
)
def test_classifier_reuses_existing_direct_templates(text, mode, expected_intent, expected_situation):
    assert detect_direct_template(text, mode=mode, session_audience="customer") is not None

    verdict = classify(text, mode=mode, session_audience="customer")

    assert verdict["intent"] == expected_intent
    assert verdict["slots"]["situation"] == expected_situation
    assert verdict["slots"]["message"]


@pytest.mark.parametrize(
    "text",
    [
        "Who won the Street Fighter II tournament?",
        "Who beat me in the semifinals?",
        "Who won the finals?",
        "Which player was the champion in that bracket?",
    ],
)
def test_classifier_matches_tournament_history_gate(text):
    assert looks_like_tournament_history_query(text)

    verdict = classify(text)

    assert verdict == {"intent": "tournament_history", "slots": {}}


@pytest.mark.parametrize(
    ("text", "raw_title"),
    [
        ("what's the high score on Galaga?", "Galaga"),
        ("show the top score for Street Fighter II", "Street Fighter II"),
        ("leaderboard for Pac-Man", "Pac-Man"),
        ("score to beat for technoble", "technoble"),
        ("high score on techno bowel", "techno bowel"),
        ("who has the record in galaga arcade", "galaga arcade"),
    ],
)
def test_classifier_detects_named_game_score_lookup(text, raw_title):
    verdict = classify(text)

    assert verdict["intent"] == "score_lookup_named_game"
    assert verdict["slots"]["rawTitle"] == raw_title


@pytest.mark.parametrize(
    "text",
    [
        "what's the high score for this game?",
        "show me the top score on the current game",
        "what do I need to beat?",
        "points to beat on the active machine",
    ],
)
def test_classifier_detects_current_game_score_lookup(text):
    verdict = classify(text)

    assert verdict == {"intent": "score_lookup_current", "slots": {}}


@pytest.mark.parametrize(
    "text",
    [
        "How do I start a tournament?",
        "Tell me a joke about scores.",
        "Thanks Sam, that helped.",
    ],
)
def test_classifier_defaults_to_open_chat(text):
    verdict = classify(text)

    assert verdict == {"intent": "open_chat", "slots": {}}


@pytest.mark.parametrize(
    ("payload", "expected_template"),
    [
        (
            {"messages": [{"role": "user", "content": "what can you do?"}]},
            "capability_discovery",
        ),
        (
            {"messages": [{"role": "user", "content": "is the score live?"}]},
            "live_score_truth",
        ),
        (
            {
                "messages": [{"role": "user", "content": "just save that score"}],
                "turnMode": "voice",
            },
            "voice_mode_write_request",
        ),
    ],
)
def test_sam_chat_direct_templates_are_deterministic(sam_client, monkeypatch, payload, expected_template):
    def fail_if_model_path_runs(**_kwargs):
        raise AssertionError("SAM-6 R2 deterministic direct templates must bypass the LLM path")

    monkeypatch.setattr(sam_router_module, "chat_with_sam", fail_if_model_path_runs)

    response = sam_client.post("/api/local/sam/chat", headers=_state_headers(), json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "deterministic"
    assert body["model"] == "sam_constitution"
    assert body["directTemplate"] == expected_template
    assert body["turnMode"] == payload.get("turnMode", "chat")
    assert body["sessionAudience"] == "customer"
    assert "routed" not in body


def test_sam_chat_route_handoff_is_deterministic(sam_client, monkeypatch):
    def fail_if_model_path_runs(**_kwargs):
        raise AssertionError("SAM-6 R2 route handoffs must bypass the LLM path")

    monkeypatch.setattr(sam_router_module, "chat_with_sam", fail_if_model_path_runs)

    response = sam_client.post(
        "/api/local/sam/chat",
        headers=_state_headers(),
        json={"messages": [{"role": "user", "content": "show me system health"}]},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "deterministic"
    assert body["model"] == "sam_constitution"
    assert body["routed"]["targetGem"] == "Doc"
    assert body["routed"]["situation"] == "handoff_doc"
    assert "directTemplate" not in body


def test_sam_chat_open_chat_still_reaches_llm_path(sam_client, monkeypatch):
    captured = {}

    def fake_chat_with_sam(**kwargs):
        captured.update(kwargs)
        return {"reply": "Open chat reached the model path.", "provider": "test", "model": "fake"}

    monkeypatch.setattr(sam_router_module, "chat_with_sam", fake_chat_with_sam)

    response = sam_client.post(
        "/api/local/sam/chat",
        headers=_state_headers(),
        json={"messages": [{"role": "user", "content": "How do I start a tournament?"}]},
    )

    assert response.status_code == 200
    assert response.json() == {
        "reply": "Open chat reached the model path.",
        "persona": "sam",
        "provider": "test",
        "model": "fake",
    }
    assert captured["messages"][-1]["content"] == "How do I start a tournament?"


def test_python_title_alias_reader_pins_gateway_file_contract():
    aliases = load_title_aliases()

    assert aliases["technoble"] == "Tecmo Bowl"
    assert apply_title_alias("technoble", aliases=aliases) == "Tecmo Bowl"


def test_named_game_score_lookup_loads_targeted_context(sam_client, tmp_path, monkeypatch):
    captured = {}
    _write_high_scores_index(
        tmp_path,
        [
            {
                "game_title": "Galaga",
                "game_id": "mame_galaga",
                "system": "Arcade",
                "top_scores": [{"player": "AAA", "score": 50000}],
            }
        ],
    )

    def fake_chat_with_sam(**kwargs):
        captured.update(kwargs)
        return {"reply": "Galaga score context loaded.", "provider": "test", "model": "fake"}

    monkeypatch.setattr(sam_router_module, "chat_with_sam", fake_chat_with_sam)

    response = sam_client.post(
        "/api/local/sam/chat",
        headers=_state_headers(),
        json={"messages": [{"role": "user", "content": "what's the high score on Galaga?"}]},
    )

    assert response.status_code == 200
    score_lookup = captured["extra_context"]["scoreLookup"]
    assert score_lookup["status"] == "ok"
    assert score_lookup["game"]["gameTitle"] == "Galaga"
    assert score_lookup["indexGeneratedAt"] == "2026-06-11T12:00:00"
    assert score_lookup["topScores"] == [{"player": "AAA", "score": 50000}]


def test_named_game_score_lookup_resolves_stt_garble_alias(sam_client, tmp_path, monkeypatch):
    captured = {}
    _write_high_scores_index(
        tmp_path,
        [
            {
                "game_title": "Tecmo Bowl",
                "game_id": "nes_tecmobowl",
                "system": "NES",
                "top_scores": [{"player": "TBO", "score": 21000}],
            }
        ],
    )

    def fake_chat_with_sam(**kwargs):
        captured.update(kwargs)
        return {"reply": "Tecmo Bowl score context loaded.", "provider": "test", "model": "fake"}

    monkeypatch.setattr(sam_router_module, "chat_with_sam", fake_chat_with_sam)

    response = sam_client.post(
        "/api/local/sam/chat",
        headers=_state_headers(),
        json={"messages": [{"role": "user", "content": "high score on technoble"}]},
    )

    assert response.status_code == 200
    score_lookup = captured["extra_context"]["scoreLookup"]
    assert score_lookup["status"] == "ok"
    assert score_lookup["game"]["requestedTitle"] == "technoble"
    assert score_lookup["game"]["resolvedTitle"] == "Tecmo Bowl"
    assert score_lookup["game"]["matchType"] == "alias"
    assert score_lookup["topScores"][0]["player"] == "TBO"


def test_named_game_score_lookup_unknown_title_is_honest_miss(sam_client, tmp_path, monkeypatch):
    captured = {}
    _write_high_scores_index(
        tmp_path,
        [{"game_title": "Galaga", "game_id": "mame_galaga", "system": "Arcade", "top_scores": []}],
    )

    def fake_chat_with_sam(**kwargs):
        captured.update(kwargs)
        return {"reply": "No score recorded.", "provider": "test", "model": "fake"}

    monkeypatch.setattr(sam_router_module, "chat_with_sam", fake_chat_with_sam)

    response = sam_client.post(
        "/api/local/sam/chat",
        headers=_state_headers(),
        json={"messages": [{"role": "user", "content": "high score on Moon Patrol 99"}]},
    )

    assert response.status_code == 200
    score_lookup = captured["extra_context"]["scoreLookup"]
    assert score_lookup["status"] == "miss"
    assert score_lookup["game"]["requestedTitle"] == "Moon Patrol 99"
    assert score_lookup["topScores"] == []


def test_named_game_score_lookup_missing_index_is_honest_unavailable(sam_client, monkeypatch):
    captured = {}

    def fake_chat_with_sam(**kwargs):
        captured.update(kwargs)
        return {"reply": "Score index unavailable.", "provider": "test", "model": "fake"}

    monkeypatch.setattr(sam_router_module, "chat_with_sam", fake_chat_with_sam)

    response = sam_client.post(
        "/api/local/sam/chat",
        headers=_state_headers(),
        json={"messages": [{"role": "user", "content": "high score on Galaga"}]},
    )

    assert response.status_code == 200
    score_lookup = captured["extra_context"]["scoreLookup"]
    assert score_lookup["status"] == "unavailable"
    assert score_lookup["reason"] == "high_scores_index_missing"
    assert score_lookup["topScores"] == []


def test_current_game_score_lookup_reuses_existing_context_loader(sam_client, tmp_path, monkeypatch):
    captured = {}
    get_runtime_state_file(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    get_runtime_state_file(tmp_path).write_text(
        json.dumps(
            {
                "mode": "in_game",
                "game_title": "Galaga",
                "platform": "Arcade",
                "last_updated": datetime.now(timezone.utc).isoformat(),
            }
        ),
        encoding="utf-8",
    )
    _write_high_scores_index(
        tmp_path,
        [
            {
                "game_title": "Galaga",
                "game_id": "mame_galaga",
                "system": "Arcade",
                "top_scores": [{"player": "CUR", "score": 42000}],
            }
        ],
    )

    def fake_chat_with_sam(**kwargs):
        captured.update(kwargs)
        return {"reply": "Current score context loaded.", "provider": "test", "model": "fake"}

    monkeypatch.setattr(sam_router_module, "chat_with_sam", fake_chat_with_sam)

    response = sam_client.post(
        "/api/local/sam/chat",
        headers=_state_headers(),
        json={"messages": [{"role": "user", "content": "what's the high score for this game?"}]},
    )

    assert response.status_code == 200
    current_game_score = captured["extra_context"]["currentGameScore"]
    assert current_game_score["has_current_game"] is True
    assert current_game_score["top_score"]["player"] == "CUR"
    assert current_game_score["top_score"]["score"] == 42000
