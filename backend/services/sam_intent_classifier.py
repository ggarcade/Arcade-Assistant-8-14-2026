"""Deterministic front-door classifier for ScoreKeeper Sam.

SAM-6 R1 keeps this beside the live flow first, so parity can be pinned before
Sam's chat route starts depending on the verdicts.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional

from backend.services.sam_constitution import (
    ROUTING_TRIGGERS,
    detect_direct_template,
    normalize_mode,
    normalize_session_audience,
    resolve_template,
)
from backend.services.sam_tournament_history import normalize_text


Verdict = Dict[str, Any]


def normalize(text: str) -> str:
    """Normalize a spoken Sam turn for deterministic intent checks."""
    return normalize_text(text)


def _verdict(intent: str, **slots: Any) -> Verdict:
    return {
        "intent": intent,
        "slots": {key: value for key, value in slots.items() if value is not None},
    }


def _routing_handoff(text: str, *, mode: str, session_audience: str) -> Optional[Verdict]:
    for trigger in ROUTING_TRIGGERS:
        patterns = trigger.get("patterns") or []
        if not any(re.search(pattern, str(text or ""), flags=re.IGNORECASE) for pattern in patterns):
            continue
        situation = str(trigger["template"])
        return _verdict(
            "route_handoff",
            targetGem=trigger["targetGem"],
            situation=situation,
            reason=trigger["reason"],
            message=resolve_template(situation, mode=mode, session_audience=session_audience),
        )
    return None


def _direct_template(
    text: str,
    *,
    mode: str,
    session_audience: str,
    has_prior_turns: bool,
) -> Optional[Verdict]:
    direct = detect_direct_template(
        text,
        mode=mode,
        session_audience=session_audience,
        has_prior_turns=has_prior_turns,
    )
    if not direct:
        return None

    situation = str(direct["situation"])
    intent_by_situation = {
        "capability_discovery": "capability_discovery",
        "live_score_truth": "live_score_truth",
        "voice_mode_write_request": "voice_write_request",
    }
    return _verdict(
        intent_by_situation.get(situation, "open_chat"),
        situation=situation,
        message=direct["message"],
    )


def _is_tournament_history_intent(text: str) -> bool:
    normalized = normalize(text)
    if not normalized:
        return False
    words = set(normalized.split())
    # SAM-6 R1: mirror the existing tournament-history gate without calling it, so R4 can remove the old router hook cleanly.
    has_tournament_word = bool(words & {"tournament", "tournaments", "championship", "bracket"})
    has_bracket_round_word = bool(words & {"final", "finals", "semifinal", "semifinals"})
    has_outcome_word = bool(words & {"won", "winner", "champion", "beat", "defeated"})
    asks_who_beat = "who beat" in normalized or "who defeated" in normalized
    return (
        (has_tournament_word and (has_outcome_word or has_bracket_round_word))
        or (has_bracket_round_word and has_outcome_word)
        or asks_who_beat
    )


_CURRENT_GAME_REFERENCE_RE = re.compile(
    r"\b(?:this|that|current|active|playing|the)\s+(?:game|one|machine)\b|\bwhat am i playing\b",
    flags=re.IGNORECASE,
)

_SCORE_WORD_RE = re.compile(
    r"\b(?:high score|top score|leaderboard|record|score to beat|points to beat)\b",
    flags=re.IGNORECASE,
)


def _score_lookup_current(text: str) -> Optional[Verdict]:
    if _SCORE_WORD_RE.search(text) and _CURRENT_GAME_REFERENCE_RE.search(text):
        return _verdict("score_lookup_current")
    if re.search(r"\bwhat (?:do i|should i) need to beat\b", text, flags=re.IGNORECASE):
        return _verdict("score_lookup_current")
    return None


_NAMED_SCORE_PATTERNS = [
    # Example: "what's the high score on Galaga?"
    re.compile(
        r"\b(?:what(?:'s| is)|show|tell me|who has|who's got).{0,40}?"
        r"(?:high score|top score|leaderboard|record)\s+(?:on|for|in)\s+(?P<title>.+)$",
        flags=re.IGNORECASE,
    ),
    # Example: "high score for Tecmo Bowl"
    re.compile(
        r"\b(?:high score|top score|leaderboard|record)\s+(?:on|for|in)\s+(?P<title>.+)$",
        flags=re.IGNORECASE,
    ),
    # Example: "score to beat for Pac-Man"
    re.compile(
        r"\b(?:score|points)\s+to\s+beat\s+(?:on|for|in)\s+(?P<title>.+)$",
        flags=re.IGNORECASE,
    ),
]


def _clean_raw_title(value: str) -> str:
    return str(value or "").strip(" \t\r\n?.!,;:\"'")


def _score_lookup_named_game(text: str) -> Optional[Verdict]:
    for pattern in _NAMED_SCORE_PATTERNS:
        match = pattern.search(str(text or ""))
        if not match:
            continue
        raw_title = _clean_raw_title(match.group("title"))
        if not raw_title or _CURRENT_GAME_REFERENCE_RE.search(raw_title):
            continue
        return _verdict("score_lookup_named_game", rawTitle=raw_title)
    return None


def classify(
    text: str,
    *,
    mode: Optional[str] = None,
    session_audience: Optional[str] = None,
    has_prior_turns: bool = False,
) -> Verdict:
    """Classify one Sam turn into the single verdict consumed by later rungs."""
    normalized_mode = normalize_mode(mode)
    audience = normalize_session_audience(session_audience)
    raw_text = str(text or "")

    for detector in (
        lambda: _routing_handoff(raw_text, mode=normalized_mode, session_audience=audience),
        lambda: _direct_template(
            raw_text,
            mode=normalized_mode,
            session_audience=audience,
            has_prior_turns=has_prior_turns,
        ),
        lambda: _verdict("tournament_history") if _is_tournament_history_intent(raw_text) else None,
        lambda: _score_lookup_named_game(raw_text),
        lambda: _score_lookup_current(raw_text),
    ):
        verdict = detector()
        if verdict:
            return verdict

    return _verdict("open_chat")
