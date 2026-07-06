"""DEWEY-COACH-SHAPE-01 contracts: trigger matrix, fixed reply rhythm, advising-blind honesty.

Coaching stays explicit-ask-only (a screenshot + Gemini Vision call costs money
and privacy), but the ask vocabulary covers natural help phrasings, the reply
follows one fixed rhythm, and a failed screen look is disclosed - never worn as
fake screen authority.
"""

import asyncio
from types import SimpleNamespace

import pytest

from backend.routers import dewey_chat
from backend.services import dewey_intent_classifier as classifier
from backend.services.dewey_vision_service import DeweyVisionResult


# --- 1. Trigger matrix -------------------------------------------------------


@pytest.mark.parametrize(
    "utterance",
    [
        "Help me with this boss.",
        "How do I beat this?",
        "Any tips for Robotron?",
        "Coach me.",
        "I keep dying.",
        "I can't beat this boss.",
        "I can't get past the second stage.",
        "What am I doing wrong?",
        "This level is too hard.",
        "The boss is killing me.",
        "I'm stuck.",
    ],
)
def test_explicit_help_asks_reach_the_coach(utterance):
    assert classifier.classify(utterance)["intent"] == "coach_request"


@pytest.mark.parametrize(
    ("utterance", "unexpected_intent_note"),
    [
        ("Players keep dying in Sinistar all the time.", "third-person lore, not a help ask"),
        ("Tell me about Robotron.", "lore stays lore"),
        ("The cabinet looks great tonight.", "casual mention stays open chat"),
        ("Dying was permanent in old arcades.", "no first-person help ask"),
    ],
)
def test_non_help_utterances_do_not_pay_for_vision(utterance, unexpected_intent_note):
    assert classifier.classify(utterance)["intent"] != "coach_request", unexpected_intent_note


def test_coach_priority_still_yields_to_media_and_screen_look():
    # Existing front-door priority: route -> media -> screen_look -> coach.
    assert classifier.classify("Show me Pac-Man gameplay screenshots.")["intent"] == "media_request"
    assert classifier.classify("What do you see?")["intent"] == "screen_look"


# --- 2. Reply rhythm (prompt-shape contract) ---------------------------------


def test_sighted_coaching_context_carries_the_fixed_rhythm():
    context = dewey_chat._sighted_coaching_context(
        "Mario is standing at the edge of a pit with a Goomba approaching.",
        "from a coaching look at your screen just now",
    )

    assert "Mario is standing at the edge of a pit" in context
    assert "1. One concrete observation from the screen" in context
    assert "2. The single most useful tactic" in context
    assert "3. One practice cue" in context
    assert "three short sentences" in context  # voice cap


def test_blind_coaching_context_demands_disclosure():
    context = dewey_chat._blind_coaching_context("the screen capture was unavailable", "Robotron: 2084")

    assert "could NOT see the screen" in context
    assert "advising blind" in context
    assert "for Robotron: 2084" in context
    assert "NEVER invent anything" in context


# --- 3. Wrapper honesty: deflection/failure surfaces as blind, never silent ---


def _fake_request(tmp_path):
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(drive_root=str(tmp_path))))


def _vision_result(**overrides):
    defaults = dict(
        description="You are cornered by two Grunts on the left wall.",
        source="screenshot",
        captured_at=None,
        provenance="from a coaching look at your screen just now",
    )
    defaults.update(overrides)
    return DeweyVisionResult(**defaults)


def test_deflected_screen_look_returns_blind_context(monkeypatch, tmp_path):
    async def _deflected(title, platform):
        return _vision_result(
            description="I tried to look, but my optics couldn't grab the frame right now.",
            source="deflection",
            provenance="vision_unavailable",
        )

    monkeypatch.setattr(dewey_chat, "coach_describe_screen_result", _deflected)

    context = asyncio.run(dewey_chat._build_coaching_context_for_prompt(_fake_request(tmp_path)))

    assert "NO IMAGE" in context
    assert "advising blind" in context
    # The canned deflection apology must not be presented as screen analysis.
    assert "my optics" not in context


def test_failed_screen_look_returns_blind_context_not_empty(monkeypatch, tmp_path):
    async def _boom(title, platform):
        raise RuntimeError("capture pipeline exploded")

    monkeypatch.setattr(dewey_chat, "coach_describe_screen_result", _boom)

    context = asyncio.run(dewey_chat._build_coaching_context_for_prompt(_fake_request(tmp_path)))

    assert context != ""
    assert "NO IMAGE" in context
    assert "the screen look failed" in context


def test_sighted_screen_look_returns_analysis_context(monkeypatch, tmp_path):
    async def _sighted(title, platform):
        return _vision_result()

    monkeypatch.setattr(dewey_chat, "coach_describe_screen_result", _sighted)

    context = asyncio.run(dewey_chat._build_coaching_context_for_prompt(_fake_request(tmp_path)))

    assert "LIVE COACHING LOOK" in context
    assert "NO IMAGE" not in context
    assert "cornered by two Grunts" in context
    assert "1. One concrete observation" in context
