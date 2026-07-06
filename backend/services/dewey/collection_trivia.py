"""Shared Dewey collection-trivia contract from DEWEY-8.

Both collection-trivia routes delegate here after the 2026-06-11 convergence,
which deleted roughly 225 duplicated route lines. The pinned contracts are:
single-source route parity, 30-day expiry semantics, and normalized fallback
behavior when generated questions are unavailable.
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any, Callable, Dict, List, Optional


CollectionTriviaResult = Dict[str, Any]
FallbackLoader = Callable[[int], List[Dict[str, Any]]]
GameLoader = Callable[[], List[Dict[str, Any]]]
QuestionGenerator = Callable[[List[Dict[str, Any]], int], Any]


def normalize_collection_questions(payload: Any, expected_count: Optional[int] = None) -> List[Dict[str, Any]]:
    if isinstance(payload, dict):
        items = payload.get("questions", [])
    elif isinstance(payload, list):
        items = payload
    else:
        raise ValueError("Collection trivia payload must be a JSON array or object with questions")
    if not isinstance(items, list):
        raise ValueError("Collection trivia questions must be a JSON array")

    normalized: List[Dict[str, Any]] = []
    item_limit = expected_count if expected_count is not None else len(items)
    for index, item in enumerate(items[:item_limit], start=1):
        if not isinstance(item, dict):
            continue

        question_text = str(item.get("question", "")).strip()
        options = item.get("options") or item.get("choices") or []
        answer_value = item.get("answer")
        if answer_value in (None, ""):
            answer_value = item.get("correct_answer", "")
        answer = str(answer_value).strip()
        difficulty = str(item.get("difficulty", "medium")).strip().lower() or "medium"
        game_title = str(item.get("game_title", "")).strip()

        if not question_text or len(options) != 4:
            continue

        normalized_options = [str(option).strip() for option in options]
        correct_index = item.get("correct_index")
        if isinstance(correct_index, int):
            pass
        elif answer:
            try:
                correct_index = normalized_options.index(answer)
            except ValueError:
                letter_match = re.fullmatch(r"([A-D])(?:[).:\s].*)?", answer, re.IGNORECASE)
                if letter_match:
                    correct_index = ord(letter_match.group(1).upper()) - ord("A")
                else:
                    continue
        else:
            continue

        if correct_index < 0 or correct_index >= len(normalized_options):
            continue

        if difficulty not in {"easy", "medium", "hard"}:
            difficulty = "medium"

        raw_category = item.get("category") or ["collection"]
        if isinstance(raw_category, list):
            category = [str(category_item).strip() for category_item in raw_category if str(category_item).strip()]
        else:
            category = [str(raw_category).strip()]
        if not category:
            category = ["collection"]

        metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
        metadata = dict(metadata)
        metadata.setdefault("game_title", game_title)
        metadata.setdefault("generated", True)

        normalized.append({
            "id": str(item.get("id") or f"collection_dynamic_{index:03d}"),
            "category": category,
            "difficulty": difficulty,
            "question": question_text,
            "choices": normalized_options,
            "correct_index": correct_index,
            "metadata": metadata,
        })

    if expected_count is not None and len(normalized) != expected_count:
        raise ValueError(f"Expected {expected_count} collection questions, got {len(normalized)}")

    return normalized


def _empty_result(note: str, status: str) -> CollectionTriviaResult:
    return {
        "questions": [],
        "count": 0,
        "source": status,
        "note": note,
        "status": status,
    }


def _fallback_result(
    *,
    requested_count: int,
    fallback_loader: FallbackLoader,
    note: str,
    status: str,
) -> CollectionTriviaResult:
    fallback = fallback_loader(requested_count)
    return {
        "questions": fallback[:requested_count],
        "count": min(len(fallback), requested_count),
        "source": "static_fallback",
        "note": note,
        "status": status,
    }


async def resolve_collection_trivia(
    *,
    requested_count: int,
    load_games: GameLoader,
    generate_questions: QuestionGenerator,
    fallback_loader: Optional[FallbackLoader] = None,
    top_up_with_fallback: bool = False,
    logger: Optional[logging.Logger] = None,
) -> CollectionTriviaResult:
    games = load_games()
    if not games:
        note = "LaunchBox collection data is unavailable."
        if fallback_loader:
            if logger:
                logger.warning("Collection trivia falling back to static questions because LaunchBox cache is unavailable")
            return _fallback_result(
                requested_count=requested_count,
                fallback_loader=fallback_loader,
                note=note,
                status="unavailable",
            )
        return _empty_result(note, "unavailable")

    generated: Any = []
    generation_failed = False
    try:
        generated = await asyncio.to_thread(generate_questions, games, requested_count)
        questions = normalize_collection_questions(generated, expected_count=None)[:requested_count]
    except Exception as exc:
        generation_failed = True
        questions = []
        if logger:
            logger.warning("Collection trivia generation failed: %s", exc)

    if generation_failed:
        note = "Collection trivia generation failed."
        if fallback_loader:
            return _fallback_result(
                requested_count=requested_count,
                fallback_loader=fallback_loader,
                note=note,
                status="generation_failed",
            )
        return _empty_result(note, "generation_failed")

    if top_up_with_fallback and fallback_loader and len(questions) < requested_count:
        if logger:
            logger.warning(
                "Collection trivia returned %s/%s AI questions; topping up with static fallback",
                len(questions),
                requested_count,
            )
        fallback = fallback_loader(requested_count)
        used_ids = {question["id"] for question in questions}
        for item in fallback:
            if len(questions) >= requested_count:
                break
            if item.get("id") in used_ids:
                continue
            questions.append(item)
            used_ids.add(item.get("id"))

    if not questions:
        note = "Collection trivia generation returned no usable questions."
        if fallback_loader:
            return _fallback_result(
                requested_count=requested_count,
                fallback_loader=fallback_loader,
                note=note,
                status="empty_generated",
            )
        return _empty_result(note, "empty_generated")

    return {
        "questions": questions[:requested_count],
        "count": min(len(questions), requested_count),
        "source": "launchbox_ai" if generated else "static_fallback",
        "note": None,
        "status": "ok",
    }
