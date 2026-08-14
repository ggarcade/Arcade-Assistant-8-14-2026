"""FastAPI router for Dewey profiles."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict, deque
from datetime import datetime
import json
import os
from pathlib import Path
import random
import re
from typing import Any, Deque, DefaultDict, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Header, Query, Request, status
from pydantic import BaseModel, Field

from backend.constants.drive_root import get_drive_root
from backend.services.dewey.service import (
    DeweyService,
    ProfileCreate,
    ProfileData,
    ProfileUpdate,
    get_dewey_service,
)
from backend.services.dewey.collection_trivia import resolve_collection_trivia
from backend.services.dewey.trivia_generator import generate_collection_trivia
from backend.services.dewey_intent_classifier import ROUTE_REGISTRY
from backend.services.controller_shared import reject_voice_write
from backend.services.drive_a_ai_client import SecureAIClient
from backend.services.policies import require_scope
from backend.services.tendency_service import get_tendency_service

router = APIRouter(prefix="/api/local/dewey", tags=["dewey"])
logger = logging.getLogger(__name__)


class SimpleRateLimiter:
    """In-memory limiter to guard Dewey profile writes."""

    def __init__(self, times: int, seconds: int) -> None:
        self.times = times
        self.seconds = seconds
        self._hits: DefaultDict[str, Deque[float]] = defaultdict(deque)

    def hit(self, key: str) -> None:
        now = time.monotonic()
        window = self._hits[key]
        while window and now - window[0] > self.seconds:
            window.popleft()
        if len(window) >= self.times:
            reset_in = self.seconds - (now - window[0])
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded. Try again in {int(reset_in)}s.",
            )
        window.append(now)


CREATE_LIMITER = SimpleRateLimiter(times=5, seconds=60)
UPDATE_LIMITER = SimpleRateLimiter(times=10, seconds=60)
_MAX_HISTORY_MESSAGES = 12
_DEFAULT_USER_PREFERENCES = "No saved preferences yet - ask quick follow-ups to learn their tastes."
_NEWS_KEYWORDS = [
    "news", "headlines", "announcement", "latest", "recent",
    "gaming news", "whats new", "what's new", "happening in gaming",
]


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _prompt_candidates(filename: str, drive_root: Optional[Path]) -> List[Path]:
    candidates: List[Path] = []
    if drive_root:
        candidates.extend([
            drive_root / "prompts" / filename,
            drive_root / ".aa" / "prompts" / filename,
        ])
    env_root = Path(os.getenv("AA_DRIVE_ROOT", str(_project_root())))
    candidates.extend([
        _project_root() / "prompts" / filename,
        env_root / "prompts" / filename,
        env_root / ".aa" / "prompts" / filename,
    ])

    deduped: List[Path] = []
    seen = set()
    for candidate in candidates:
        key = str(candidate.resolve()) if candidate.exists() else str(candidate)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(candidate)
    return deduped


def _read_prompt_text(filename: str, drive_root: Optional[Path]) -> str:
    for candidate in _prompt_candidates(filename, drive_root):
        if candidate.exists():
            return candidate.read_text(encoding="utf-8").strip()
    raise FileNotFoundError(f"Prompt file not found: {filename}")


def _format_user_preferences(user_preferences: Any) -> str:
    if isinstance(user_preferences, str):
        text = user_preferences.strip()
        return text or _DEFAULT_USER_PREFERENCES

    prefs = user_preferences if isinstance(user_preferences, dict) else {}
    preference_lines: List[str] = []

    genres = prefs.get("genres") or []
    if genres:
        preference_lines.append(f"Favorite genres: {', '.join(str(item) for item in genres)}.")

    franchises = prefs.get("franchises") or []
    if franchises:
        preference_lines.append(f"Favorite franchises: {', '.join(str(item) for item in franchises)}.")

    keywords = prefs.get("keywords") or []
    if keywords:
        preference_lines.append(f"Key interests: {', '.join(str(item) for item in keywords)}.")

    return " ".join(preference_lines) if preference_lines else _DEFAULT_USER_PREFERENCES


def _html_to_plain_text(value: str = "") -> str:
    if not value:
        return ""
    return (
        value.replace("<br>", "\n")
        .replace("<br/>", "\n")
        .replace("<br />", "\n")
        .replace("&nbsp;", " ")
        .replace("\r", "")
        .strip()
    )


def _extract_gemini_text(result: Dict[str, Any]) -> str:
    """Extract text from Gemini API response."""
    # Gemini format: candidates[0].content.parts[0].text
    candidates = result.get("candidates", [])
    if candidates:
        parts = candidates[0].get("content", {}).get("parts", [])
        text_parts = [
            str(part.get("text", "")).strip()
            for part in parts
            if isinstance(part, dict) and part.get("text")
        ]
        if text_parts:
            return "\n".join(text_parts).strip()

    # Fallback: try Anthropic-style format (in case of proxy normalization)
    content = result.get("content")
    if isinstance(content, list):
        text_parts = [
            str(block.get("text", "")).strip()
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        return "\n".join(part for part in text_parts if part).strip()

    if isinstance(content, str):
        return content.strip()

    # Last resort: check for message.content or response
    message = result.get("message")
    if isinstance(message, dict):
        nested = message.get("content")
        if isinstance(nested, str):
            return nested.strip()

    response_text = result.get("response")
    if isinstance(response_text, str):
        return response_text.strip()

    return ""


def _call_gemini(
    messages: List[Dict[str, str]],
    *,
    model: str = "gemini-2.5-flash",
    max_tokens: int = 1024,
    temperature: float = 0.4,
    panel: str = "dewey",
) -> str:
    client = SecureAIClient()
    result = client.call_gemini(
        messages=messages,
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
        panel=panel,
        use_data_store=True,
    )
    reply = _extract_gemini_text(result)
    if not reply:
        raise ValueError("Gemini proxy returned an empty Dewey response")
    return reply


def _is_news_query(message: str) -> bool:
    lower = (message or "").lower()
    return any(keyword in lower for keyword in _NEWS_KEYWORDS)


async def _build_news_context(message: str) -> str:
    if not _is_news_query(message):
        return ""

    try:
        from backend.routers.gaming_news import fetch_all_headlines

        headlines = await fetch_all_headlines()
        if not headlines:
            return ""

        headlines_summary = "\n".join(
            f"{index + 1}. {headline.get('source', 'Unknown')}: "
            f"\"{headline.get('title', '')}\" "
            f"({headline.get('published_relative', 'Unknown')})"
            for index, headline in enumerate(headlines[:10])
        )

        return (
            "\n\n=== CURRENT GAMING HEADLINES (Real-time RSS) ===\n"
            f"{headlines_summary}\n"
            "=== END HEADLINES ===\n\n"
            "Reference these actual headlines when discussing gaming news. "
            "Be specific about sources and recency."
        )
    except Exception as exc:  # pragma: no cover - news enrichment should fail open
        logger.warning("Failed to load Dewey news context: %s", exc)
        return ""


def _build_system_prompt(
    *,
    drive_root: Optional[Path],
    user_name: str,
    user_preferences: Any,
    knowledge_text: str,
    news_context: str,
) -> str:
    base_prompt = _read_prompt_text("dewey.prompt", drive_root)
    system_prompt = (
        base_prompt
        .replace("{user_name}", user_name or "Guest")
        .replace("{user_preferences}", _format_user_preferences(user_preferences))
    )

    if knowledge_text:
        system_prompt += "\n\n--- KNOWLEDGE BASE ---\n" + knowledge_text.strip()

    if news_context:
        system_prompt += news_context

    return system_prompt


def _build_anthropic_messages(
    *,
    history: List[Dict[str, str]],
    system_prompt: str,
    user_text: str,
) -> List[Dict[str, str]]:
    trimmed_user = _html_to_plain_text(user_text)
    chat_history = [
        {
            "role": "user" if turn.get("role") == "user" else "assistant",
            "content": _html_to_plain_text(turn.get("content", "")),
        }
        for turn in (history or [])
        if turn.get("role") in {"user", "dewey", "assistant"}
    ]

    chat_history = [turn for turn in chat_history if turn["content"]]
    chat_history = chat_history[-_MAX_HISTORY_MESSAGES:]

    payload = [{"role": "system", "content": system_prompt}, *chat_history]
    if not chat_history or chat_history[-1].get("content") != trimmed_user:
        payload.append({"role": "user", "content": trimmed_user})
    return payload


async def _stream_text_chunks(text: str, chunk_size: int = 160):
    for start in range(0, len(text), chunk_size):
        yield text[start:start + chunk_size]
        await asyncio.sleep(0)


@router.get("/profiles/{user_id}", response_model=ProfileData)
async def get_profile(user_id: str, service: DeweyService = Depends(get_dewey_service)):
    profile = await asyncio.to_thread(service.get_profile, user_id)
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    return profile


@router.post("/profiles", response_model=ProfileData, status_code=status.HTTP_201_CREATED)
async def create_profile(
    request: Request,
    payload: ProfileCreate,
    service: DeweyService = Depends(get_dewey_service),
):
    reject_voice_write(request, "dewey.profile.create")
    CREATE_LIMITER.hit(payload.user_id)
    return await asyncio.to_thread(service.create_profile, payload)


@router.put("/profiles/{user_id}", response_model=ProfileData)
async def update_profile(
    request: Request,
    user_id: str,
    payload: ProfileUpdate,
    service: DeweyService = Depends(get_dewey_service),
):
    reject_voice_write(request, "dewey.profile.update")
    UPDATE_LIMITER.hit(user_id)
    return await asyncio.to_thread(service.update_profile, user_id, payload)


# ============================================================================
# CHAT ENDPOINT
# ============================================================================

# ============================================================================
# TRIVIA ENDPOINTS
# ============================================================================

# Paths
TRIVIA_DB_PATH = os.path.join(os.path.dirname(__file__), "../../frontend/src/panels/dewey/trivia/triviaDatabase.json")
PROFILES_ROOT = str(get_drive_root() / "Arcade Assistant" / "profiles")


# Models
class TriviaQuestion(BaseModel):
    id: str
    category: List[str]
    difficulty: str
    question: str
    choices: List[str]
    correct_index: int
    metadata: dict


class TriviaStats(BaseModel):
    profile_id: str
    preferred_category: Optional[str] = "mixed"
    preferred_difficulty: Optional[str] = "medium"
    lifetime: dict
    recent_sessions: List[dict]


class SaveStatsRequest(BaseModel):
    profile_id: str
    session_data: dict


class HandoffRequest(BaseModel):
    target: str = Field(..., min_length=1, max_length=64)
    summary: str = Field(..., min_length=1, max_length=4096)
    timestamp: str = Field(..., min_length=1, max_length=128)
    topic: Optional[str] = Field(default=None, max_length=512)
    active_subject: Optional[Dict[str, Any]] = None
    handoff: Optional[Dict[str, Any]] = None


_PANEL_TARGET_ALIASES = {
    # WHY(DEWEY-9 R3): Dewey writes handoff files for live panel route IDs, not only backend targetGem names.
    "led_blinky": {"led", "led-blinky"},
    "doc": {"system_health", "system-health"},
    "sam": {"scorekeeper"},
}


def _allowed_handoff_targets() -> set[str]:
    targets = {
        str(entry.get("targetGem") or key).strip()
        for key, entry in ROUTE_REGISTRY.items()
        if str(entry.get("targetGem") or key).strip()
    }
    for target, aliases in _PANEL_TARGET_ALIASES.items():
        if target in targets:
            targets.update(aliases)
    return targets


def _validate_handoff_target(target: str) -> str:
    cleaned = str(target or "").strip()
    if cleaned not in _allowed_handoff_targets():
        raise HTTPException(
            status_code=400,
            detail=f"Unknown Dewey handoff target: {cleaned or '(empty)'}",
        )
    return cleaned


def get_collection_sample(count: int = 20) -> List[Dict[str, Any]]:
    """
    Return a randomized sample of real LaunchBox games.

    Prefers played games (play_count > 0). Falls back to the general library
    if too few played titles are available. Returns an empty list on any cache
    or parser failure so callers can degrade gracefully.
    """
    try:
        from backend.services import launchbox_cache
        from backend.services.launchbox_parser import parser

        cache_stats = parser.get_cache_stats()
        if cache_stats.get("is_mock_data"):
            return []

        raw_games = launchbox_cache.get_games()
    except Exception as exc:
        logger.warning("Failed to load LaunchBox cache for Dewey collection trivia: %s", exc)
        return []

    if not raw_games:
        return []

    normalized_games: List[Dict[str, Any]] = []
    for game in raw_games:
        title = getattr(game, "title", None)
        platform = getattr(game, "platform", None)
        genre = getattr(game, "genre", None)
        year = getattr(game, "year", None)

        if not title or not platform:
            continue

        normalized_games.append({
            "title": title,
            "genre": genre or "Unknown",
            "platform": platform,
            "year": year,
            "developer": getattr(game, "developer", None) or "",
            "publisher": getattr(game, "publisher", None) or "",
            "play_count": int(getattr(game, "play_count", 0) or 0),
        })

    if not normalized_games:
        return []

    played_games = [game for game in normalized_games if game.get("play_count", 0) > 0]
    sample_pool = played_games if len(played_games) >= count else normalized_games

    if len(sample_pool) <= count:
        shuffled = list(sample_pool)
        random.shuffle(shuffled)
        return shuffled

    return random.sample(sample_pool, count)


# Utility Functions
def load_trivia_database() -> List[dict]:
    """Load trivia questions from JSON database"""
    try:
        with open(TRIVIA_DB_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return data.get("questions", [])
    except FileNotFoundError:
        raise HTTPException(status_code=500, detail="Trivia database not found")
    except json.JSONDecodeError:
        raise HTTPException(status_code=500, detail="Invalid trivia database format")


def get_tendency_file_path(profile_id: str) -> str:
    """Get the path to a profile's tendency file"""
    return os.path.join(PROFILES_ROOT, profile_id, "tendencies.json")


def _default_trivia_stats() -> Dict[str, Any]:
    return {
        "preferred_category": "mixed",
        "preferred_difficulty": "medium",
        "lifetime": {
            "total_questions": 0,
            "total_correct": 0,
            "best_score": 0,
            "best_streak": 0,
        },
        "recent_sessions": [],
    }


def _validated_tendency_profile_id(service: Any, profile_id: str) -> str:
    try:
        return service._validated_profile_id(profile_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def load_tendencies(profile_id: str) -> dict:
    """Load tendencies.json for a profile"""
    file_path = get_tendency_file_path(profile_id)

    if not os.path.exists(file_path):
        # Return default structure if file doesn't exist
        return {
            "profile_id": profile_id,
            "dewey": {
                "tournament_history": [],
                "trivia_stats": _default_trivia_stats(),
            }
        }

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except json.JSONDecodeError:
        raise HTTPException(status_code=500, detail=f"Invalid tendency file for profile {profile_id}")


def save_tendencies(profile_id: str, tendencies: dict):
    """Save tendencies.json for a profile"""
    file_path = get_tendency_file_path(profile_id)

    # Ensure directory exists
    os.makedirs(os.path.dirname(file_path), exist_ok=True)

    # Update metadata
    if "meta" not in tendencies:
        tendencies["meta"] = {}
    tendencies["meta"]["version"] = 1
    tendencies["meta"]["last_modified"] = datetime.utcnow().isoformat() + "Z"

    # Write file
    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(tendencies, f, indent=2, ensure_ascii=False)


@router.get("/trivia/questions")
async def get_trivia_questions(
    category: Optional[str] = "mixed",
    difficulty: Optional[str] = None,
    limit: int = 10
):
    """
    Get trivia questions filtered by category and difficulty

    - **category**: arcade, console, genre, decade, mixed (default: mixed)
    - **difficulty**: easy, medium, hard (optional - returns all if not specified)
    - **limit**: number of questions to return (default: 10)
    """
    questions = load_trivia_database()

    # Filter by category
    if category != "mixed":
        questions = [q for q in questions if category in q.get("category", [])]

    # Filter by difficulty
    if difficulty:
        questions = [q for q in questions if q.get("difficulty") == difficulty]

    # Shuffle and limit
    random.shuffle(questions)
    questions = questions[:limit]

    if not questions:
        raise HTTPException(status_code=404, detail="No questions found matching criteria")

    return {
        "questions": questions,
        "count": len(questions),
        "filters": {
            "category": category,
            "difficulty": difficulty
        }
    }


@router.get("/trivia/collection-questions")
async def get_collection_questions(
    request: Request,
    limit: int = Query(10, ge=1, le=20),
):
    """
    Get trivia questions based on the local LaunchBox collection.

    This endpoint is intentionally best-effort: unavailable LaunchBox data or
    generation errors return an empty 200 response so the frontend can degrade
    without treating the Collection category as a backend failure.
    """
    require_scope(request, "state")

    result = await resolve_collection_trivia(
        requested_count=limit,
        load_games=lambda: get_collection_sample(limit * 2),
        generate_questions=generate_collection_trivia,
        logger=logger,
    )

    if result["status"] == "unavailable":
        return {
            "questions": [],
            "count": 0,
            "note": "LaunchBox collection data is unavailable.",
        }

    try:
        raw_reply = await asyncio.to_thread(
            _call_gemini,
            messages,
            model="gemini-2.5-flash",
            max_tokens=2200,
            temperature=0.2,
            panel="dewey",
        )
        parsed = _extract_json_block(raw_reply)
        questions = _normalize_collection_questions(parsed)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=f"Collection trivia generation failed: {exc}") from exc
    except Exception as exc:
        logger.exception("Collection trivia generation failed")
        raise HTTPException(status_code=500, detail=f"Collection trivia generation failed: {exc}") from exc

    return {
        "questions": result["questions"],
        "count": result["count"],
    }


@router.get("/trivia/stats/{profile_id}")
async def get_trivia_stats(profile_id: str):
    """
    Get trivia statistics for a profile
    """
    service = get_tendency_service()
    profile_id = _validated_tendency_profile_id(service, profile_id)
    try:
        dewey_data = service.get_existing_panel_data(profile_id, "dewey")
    except ValueError as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Dewey trivia statistics could not be read: {exc}",
        ) from exc
    trivia_stats = dewey_data.get("trivia_stats")
    if not isinstance(trivia_stats, dict):
        trivia_stats = _default_trivia_stats()

    return {
        "profile_id": profile_id,
        "stats": trivia_stats
    }


@router.post("/trivia/save-stats")
async def save_trivia_stats(
    http_request: Request,
    request: SaveStatsRequest,
    x_device_id: Optional[str] = Header(None)
):
    """
    Save trivia session stats to tendency file

    Expected session_data format:
    {
        "category": "arcade",
        "difficulty": "medium",
        "questions_answered": 10,
        "correct_answers": 7,
        "score": 1400,
        "best_streak": 4,
        "timestamp": "ISO 8601 timestamp"
    }
    """
    # Trivia save-stats persists to the tendency file (a write), so voice
    # turns are rejected here. The Pydantic body is named `request`, so the
    # FastAPI Request is `http_request`.
    reject_voice_write(http_request, "dewey.trivia.save_stats")
    require_scope(http_request, "state")
    service = get_tendency_service()
    profile_id = _validated_tendency_profile_id(service, request.profile_id)

    try:
        # Keep Dewey's read/modify/save inside the canonical per-profile transaction.
        with service.mutation_lock(profile_id):
            tendencies = service.load(profile_id)
            panels = tendencies.setdefault("panels", {})
            if not isinstance(panels, dict):
                raise ValueError("Canonical tendency panels namespace is invalid")
            dewey_data = panels.setdefault("dewey", {})
            if not isinstance(dewey_data, dict):
                raise ValueError("Canonical Dewey tendency namespace is invalid")

            trivia_stats = dewey_data.get("trivia_stats")
            if trivia_stats is None:
                trivia_stats = _default_trivia_stats()
            elif not isinstance(trivia_stats, dict):
                raise ValueError("Canonical Dewey trivia statistics are invalid")

            session = request.session_data
            trivia_stats["preferred_category"] = session.get("category", "mixed")
            trivia_stats["preferred_difficulty"] = session.get("difficulty", "medium")

            lifetime = trivia_stats.get("lifetime")
            if lifetime is None:
                lifetime = _default_trivia_stats()["lifetime"]
            elif not isinstance(lifetime, dict):
                raise ValueError("Canonical Dewey lifetime statistics are invalid")
            lifetime["total_questions"] += session.get("questions_answered", 0)
            lifetime["total_correct"] += session.get("correct_answers", 0)
            lifetime["best_score"] = max(lifetime.get("best_score", 0), session.get("score", 0))
            lifetime["best_streak"] = max(lifetime.get("best_streak", 0), session.get("best_streak", 0))
            trivia_stats["lifetime"] = lifetime

            recent = trivia_stats.get("recent_sessions")
            if recent is None:
                recent = []
            elif not isinstance(recent, list):
                raise ValueError("Canonical Dewey recent sessions are invalid")
            recent.append({
                **session,
                "timestamp": datetime.utcnow().isoformat() + "Z",
            })
            trivia_stats["recent_sessions"] = recent[-10:]

            dewey_data["trivia_stats"] = trivia_stats
            service.save(profile_id, tendencies)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Dewey trivia statistics were not changed: {exc}",
        ) from exc

    return {
        "success": True,
        "profile_id": profile_id,
        "updated_stats": trivia_stats,
        "device_id": x_device_id
    }


@router.post("/handoff")
async def save_handoff(
    handoff: HandoffRequest,
    request: Request
):
    """
    Save Dewey handoff JSON to target panel directory
    """
    require_scope(request, "state")
    target = _validate_handoff_target(handoff.target)
    drive_root = Path(request.app.state.drive_root)
    target_dir = drive_root / "handoff" / target

    # Create directory if needed
    target_dir.mkdir(parents=True, exist_ok=True)

    # Write handoff.json
    handoff_file = target_dir / "handoff.json"
    with open(handoff_file, 'w', encoding='utf-8') as f:
        json.dump({
            "target": target,
            "summary": handoff.summary,
            "timestamp": handoff.timestamp,
            "topic": handoff.topic,
            "active_subject": handoff.active_subject,
            "handoff": handoff.handoff
        }, f, indent=2, ensure_ascii=False)

    return {"status": "ok"}


@router.get("/handoff/{target}")
async def get_handoff(
    target: str,
    request: Request
):
    """
    Read Dewey handoff JSON from target panel directory
    """
    drive_root = Path(request.app.state.drive_root)
    handoff_path = drive_root / "handoff" / target / "handoff.json"

    # Return None if file doesn't exist
    if not handoff_path.exists():
        return {"handoff": None}

    # Load and return JSON
    try:
        with open(handoff_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return {"handoff": data}
    except json.JSONDecodeError:
        raise HTTPException(status_code=500, detail=f"Invalid handoff JSON for target {target}")


# ============================================================================
# AUTO-TRIVIA GENERATION FROM NEWS
# ============================================================================

from backend.services.dewey.trivia_generator import (
    generate_trivia_from_headline,
    generate_trivia_with_ai,
    get_fresh_trivia,
    add_generated_questions,
    get_generation_stats,
)


@router.get("/trivia/fresh")
async def get_fresh_trivia_questions(limit: int = 10):
    """
    Get fresh trivia questions generated from recent gaming news.
    
    These questions are auto-generated and expire after 30 days
    to keep content current and relevant.
    """
    questions = get_fresh_trivia(limit)
    stats = get_generation_stats()
    
    return {
        "questions": questions,
        "count": len(questions),
        "pool_size": stats["total_questions"],
        "last_generated": stats["last_generated"]
    }


@router.post("/trivia/generate")
async def generate_trivia_from_news(
    request: Request,
    limit: int = 5
):
    """
    Generate new trivia questions from recent gaming news headlines.
    
    This fetches the latest headlines and creates trivia questions.
    Questions are stored and will expire after 30 days.
    
    Requires news headlines to be available (gaming_news router).
    """
    try:
        # Fetch recent headlines
        from backend.routers.gaming_news import fetch_all_headlines
        headlines = await fetch_all_headlines()
        
        if not headlines:
            return {
                "success": False,
                "error": "No headlines available",
                "generated": 0
            }
        
        # Generate questions from headlines
        generated = []
        for h in headlines[:limit * 2]:  # Process more to get enough valid ones
            q = generate_trivia_from_headline(
                h.get('title', ''),
                h.get('summary', ''),
                h.get('source', 'Unknown'),
                h.get('categories', [])
            )
            if q:
                generated.append(q)
            if len(generated) >= limit:
                break
        
        # Add to pool
        added = add_generated_questions(generated)
        stats = get_generation_stats()
        
        return {
            "success": True,
            "generated": len(generated),
            "added_to_pool": added,
            "pool_size": stats["total_questions"],
            "sample": generated[:3] if generated else []
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Trivia generation failed: {str(e)}")


@router.post("/trivia/generate-ai")
async def generate_trivia_with_ai_endpoint(
    request: Request,
    limit: int = 5
):
    """
    Generate trivia questions using AI from recent gaming news.
    
    This uses Claude to create more sophisticated, engaging questions.
    Requires AI client to be configured.
    """
    try:
        # Fetch recent headlines
        from backend.routers.gaming_news import fetch_all_headlines
        headlines = await fetch_all_headlines()
        
        if not headlines:
            return {
                "success": False,
                "error": "No headlines available",
                "generated": 0
            }
        
        # Try AI generation
        generated = await generate_trivia_with_ai(headlines[:10])
        
        if generated:
            added = add_generated_questions(generated)
            stats = get_generation_stats()
            
            return {
                "success": True,
                "method": "ai",
                "generated": len(generated),
                "added_to_pool": added,
                "pool_size": stats["total_questions"],
                "sample": generated[:3]
            }
        else:
            # Fall back to pattern-based
            generated = []
            for h in headlines[:limit * 2]:
                q = generate_trivia_from_headline(
                    h.get('title', ''),
                    h.get('summary', ''),
                    h.get('source', 'Unknown'),
                    h.get('categories', [])
                )
                if q:
                    generated.append(q)
                if len(generated) >= limit:
                    break
            
            added = add_generated_questions(generated)
            stats = get_generation_stats()
            
            return {
                "success": True,
                "method": "pattern",
                "note": "AI unavailable, used pattern-based generation",
                "generated": len(generated),
                "added_to_pool": added,
                "pool_size": stats["total_questions"]
            }
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI trivia generation failed: {str(e)}")


@router.get("/trivia/generation-stats")
async def get_trivia_generation_stats():
    """
    Get statistics about auto-generated trivia.
    """
    return get_generation_stats()


# ============================================================================
# AUTO-TRIVIA SCHEDULER (Self-Updating Engine)
# ============================================================================

from backend.services.dewey.trivia_scheduler import get_trivia_scheduler


@router.get("/trivia/scheduler/status")
async def get_scheduler_status():
    """
    Get the auto-trivia scheduler status.
    
    The scheduler automatically generates fresh trivia from gaming news
    on a configurable schedule (default: daily).
    """
    scheduler = get_trivia_scheduler()
    return scheduler.get_status()


@router.post("/trivia/scheduler/run")
async def run_scheduler_now():
    """
    Manually trigger trivia generation immediately.
    
    Useful for testing or when you want fresh trivia right now.
    """
    scheduler = get_trivia_scheduler()
    result = await scheduler.run_now()
    return {
        "triggered": True,
        "result": result,
        "status": scheduler.get_status()
    }


@router.post("/trivia/scheduler/configure")
async def configure_scheduler(
    interval_hours: Optional[int] = None,
    questions_per_run: Optional[int] = None,
    enabled: Optional[bool] = None
):
    """
    Configure the auto-trivia scheduler.
    
    Args:
        interval_hours: Hours between auto-generation runs (default: 24)
        questions_per_run: Number of questions to generate each run (default: 10)
        enabled: Enable/disable the scheduler
    
    Example:
        POST /trivia/scheduler/configure?interval_hours=12&questions_per_run=15
    """
    scheduler = get_trivia_scheduler()
    return scheduler.configure(
        interval_hours=interval_hours,
        questions_per_run=questions_per_run,
        enabled=enabled
    )


@router.post("/trivia/scheduler/start")
async def start_scheduler():
    """Start the auto-trivia scheduler."""
    scheduler = get_trivia_scheduler()
    scheduler.start()
    return {"status": "started", "scheduler": scheduler.get_status()}


@router.post("/trivia/scheduler/stop")
async def stop_scheduler():
    """Stop the auto-trivia scheduler."""
    scheduler = get_trivia_scheduler()
    scheduler.stop()
    return {"status": "stopped", "scheduler": scheduler.get_status()}
