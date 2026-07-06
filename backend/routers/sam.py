"""
Sam chat router.

POST /api/local/sam/chat
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.services.drive_a_ai_client import PanelConfigNotFound, PanelDisabled
from backend.services.policies import require_scope
from backend.services.sam_constitution import (
    capability_registry_for_prompt,
    normalize_mode,
    normalize_session_audience,
)
from backend.services.sam_active_arcade_session import ActiveArcadeSessionService
from backend.services.sam_intent_classifier import classify
from backend.services.sam_mame_readiness import build_sam_mame_readiness
from backend.services.sam_player_context import SamPlayerContextService
from backend.services.sam_service import cap_sam_chat_messages, chat_with_sam
from backend.services.sam_title_resolution import (
    load_title_aliases,
    resolve_title_for_high_scores,
)
from backend.services.sam_tournament_history import query_tournament_history
from backend.routers.scorekeeper import get_current_game_context, get_high_scores_index_file

logger = logging.getLogger(__name__)

router = APIRouter(tags=["sam"])
# User-facing router errors stay generic; logs below keep the raw exception for operators.
_SAM_CHAT_ERROR_DETAIL = "Sam lost the score table for a second - please try again."


class ChatTurn(BaseModel):
    role: str
    content: str


class SamChatRequest(BaseModel):
    messages: List[ChatTurn] = Field(default_factory=list)
    cabinet_id: Optional[str] = None
    turnMode: Optional[str] = None
    sessionAudience: Optional[str] = None
    extraContext: Optional[Dict] = None


class SamChatResponse(BaseModel):
    reply: str
    persona: str
    provider: str
    model: str
    routed: Optional[Dict[str, Any]] = None
    directTemplate: Optional[str] = None
    turnMode: Optional[str] = None
    sessionAudience: Optional[str] = None


def _latest_user_message(messages: List[Dict[str, str]]) -> str:
    for turn in reversed(messages or []):
        if turn.get("role") == "user" and isinstance(turn.get("content"), str):
            return turn["content"].strip()
    return ""


def _score_lookup_unavailable(raw_title: str, reason: str) -> Dict[str, Any]:
    return {
        "status": "unavailable",
        "game": {
            "requestedTitle": raw_title,
            "resolvedTitle": raw_title,
            "indexKey": None,
            "matchType": "none",
        },
        "topScores": [],
        "indexGeneratedAt": None,
        "reason": reason,
    }


def _named_game_score_lookup_context(drive_root: Path, raw_title: str) -> Dict[str, Any]:
    index_file = get_high_scores_index_file(drive_root)
    if not index_file.exists():
        return _score_lookup_unavailable(raw_title, "high_scores_index_missing")
    try:
        index = json.loads(index_file.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning(
            "panel=sam score_lookup_index_unreadable path=%s error=%s",
            index_file,
            exc,
        )
        return _score_lookup_unavailable(raw_title, "high_scores_index_unreadable")

    games = index.get("games") if isinstance(index, dict) else None
    if not isinstance(games, list):
        return _score_lookup_unavailable(raw_title, "high_scores_index_invalid_shape")

    resolved = resolve_title_for_high_scores(raw_title, games, aliases=load_title_aliases())
    game_entry = resolved.pop("indexGame", None)
    top_scores = []
    if isinstance(game_entry, dict) and isinstance(game_entry.get("top_scores"), list):
        top_scores = [score for score in game_entry["top_scores"] if isinstance(score, dict)]

    game = {
        "requestedTitle": resolved["requestedTitle"],
        "resolvedTitle": resolved["resolvedTitle"],
        "indexKey": resolved["indexKey"],
        "matchType": resolved["matchType"],
        "gameTitle": game_entry.get("game_title") if isinstance(game_entry, dict) else None,
        "gameId": game_entry.get("game_id") if isinstance(game_entry, dict) else None,
        "system": game_entry.get("system") if isinstance(game_entry, dict) else None,
    }
    return {
        "status": "ok" if top_scores else "miss",
        "game": game,
        "topScores": top_scores,
        "indexGeneratedAt": index.get("last_updated"),
    }


def _current_game_score_context(drive_root: Path) -> Dict[str, Any]:
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(drive_root=drive_root)))
    # SAM-6 R3: reuse ScoreKeeper's existing read-only current-game join so Sam does not fork score lookup rules.
    return asyncio.run(get_current_game_context(request))


def _assemble_extra_context(
    drive_root: Path,
    base_context: Optional[Dict[str, Any]],
    messages: List[Dict[str, str]],
    front_door: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build Sam's deterministic local context before model dispatch."""
    context: Dict[str, Any] = dict(base_context or {})
    context["samCapabilities"] = capability_registry_for_prompt()
    context["activePlayer"] = SamPlayerContextService(drive_root).get_active_context()
    context["mameReadiness"] = build_sam_mame_readiness(drive_root)
    context["activeArcadeSession"] = ActiveArcadeSessionService(drive_root).get_active_session()

    intent = str((front_door or {}).get("intent") or "")
    slots = (front_door or {}).get("slots") or {}
    if intent == "score_lookup_named_game":
        context["scoreLookup"] = _named_game_score_lookup_context(
            drive_root,
            str(slots.get("rawTitle") or ""),
        )
    elif intent == "score_lookup_current":
        context["currentGameScore"] = _current_game_score_context(drive_root)

    if intent == "tournament_history":
        latest_user = _latest_user_message(messages)
        context["tournamentHistory"] = query_tournament_history(
            drive_root,
            query=latest_user,
            limit=5,
        )
    return context


@router.post("/chat", response_model_exclude_none=True)
async def sam_chat(request: Request, payload: SamChatRequest) -> SamChatResponse:
    require_scope(request, "state")

    header_cabinet_id = request.headers.get("x-device-id")
    effective_cabinet_id = payload.cabinet_id or header_cabinet_id
    normalized_messages = [
        {"role": turn.role, "content": turn.content}
        for turn in payload.messages
    ]
    capped_messages = cap_sam_chat_messages(normalized_messages)
    history_turns = max(len(capped_messages) - 1, 0)
    turn_mode = normalize_mode(payload.turnMode)
    session_audience = normalize_session_audience(payload.sessionAudience)
    latest_user = _latest_user_message(capped_messages)
    # SAM-6 R2: classify once before context work so deterministic Sam answers do not pay LLM/context cost.
    front_door = classify(
        latest_user,
        mode=turn_mode,
        session_audience=session_audience,
        has_prior_turns=history_turns > 0,
    )

    logger.info(
        "panel=sam route_start route=/api/local/sam/chat cabinet_id=%s history_turns=%s intent=%s",
        effective_cabinet_id or "missing",
        history_turns,
        front_door["intent"],
    )

    try:
        if front_door["intent"] == "route_handoff":
            slots = front_door["slots"]
            return SamChatResponse(
                reply=str(slots["message"]),
                persona="sam",
                provider="deterministic",
                model="sam_constitution",
                routed={
                    "targetGem": slots.get("targetGem"),
                    "reason": slots.get("reason"),
                    "situation": slots.get("situation"),
                    "message": slots.get("message"),
                },
                turnMode=turn_mode,
                sessionAudience=session_audience,
            )

        if front_door["intent"] in {
            "capability_discovery",
            "live_score_truth",
            "voice_write_request",
        }:
            slots = front_door["slots"]
            return SamChatResponse(
                reply=str(slots["message"]),
                persona="sam",
                provider="deterministic",
                model="sam_constitution",
                directTemplate=str(slots["situation"]),
                turnMode=turn_mode,
                sessionAudience=session_audience,
            )

        drive_root = Path(getattr(request.app.state, "drive_root", "."))
        extra_context = await asyncio.to_thread(
            _assemble_extra_context,
            drive_root,
            payload.extraContext,
            capped_messages,
            front_door,
        )
        result = await asyncio.to_thread(
            chat_with_sam,
            messages=capped_messages,
            cabinet_id=effective_cabinet_id,
            extra_context=extra_context,
        )
        logger.info(
            "panel=sam route_complete route=/api/local/sam/chat cabinet_id=%s provider=%s model=%s",
            result.get("cabinet_id", effective_cabinet_id or "unknown-cabinet"),
            result.get("provider", "unknown"),
            result.get("model", "unknown"),
        )
        return SamChatResponse(
            reply=result["reply"],
            persona="sam",
            provider=str(result.get("provider", "unknown")),
            model=str(result.get("model", "unknown")),
        )
    except PanelConfigNotFound as exc:
        logger.exception("panel=sam route_error route=/api/local/sam/chat status_code=503")
        raise HTTPException(status_code=503, detail=_SAM_CHAT_ERROR_DETAIL) from exc
    except PanelDisabled as exc:
        logger.exception("panel=sam route_error route=/api/local/sam/chat status_code=503")
        raise HTTPException(status_code=503, detail=_SAM_CHAT_ERROR_DETAIL) from exc
    except FileNotFoundError as exc:
        logger.exception("panel=sam route_error route=/api/local/sam/chat status_code=500")
        raise HTTPException(status_code=500, detail=_SAM_CHAT_ERROR_DETAIL) from exc
    except ValueError as exc:
        logger.exception("panel=sam route_error route=/api/local/sam/chat status_code=422")
        raise HTTPException(status_code=422, detail=_SAM_CHAT_ERROR_DETAIL) from exc
    except Exception as exc:
        logger.exception("panel=sam route_error route=/api/local/sam/chat status_code=500")
        raise HTTPException(status_code=500, detail=_SAM_CHAT_ERROR_DETAIL) from exc
