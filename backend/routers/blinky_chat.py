"""
Blinky chat router.

POST /api/local/blinky/chat
"""

from __future__ import annotations

import asyncio
import logging
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.services.blinky_chat_service import chat_with_blinky
from backend.services.drive_a_ai_client import PanelConfigNotFound, PanelDisabled
from backend.services.policies import require_scope

logger = logging.getLogger(__name__)

router = APIRouter(tags=["blinky"])
# User-facing router errors stay generic; logs below keep the raw exception for operators.
_BLINKY_CHAT_ERROR_DETAIL = "Blinky hit a lighting hiccup right now - please try again."


class ChatTurn(BaseModel):
    role: str
    content: str


class BlinkyChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    history: List[ChatTurn] = Field(default_factory=list)
    isDiagnosisMode: bool = False
    extraContext: Optional[Dict] = None
    turnMode: Optional[str] = None
    sessionAudience: Optional[str] = None


class BlinkyChatResponse(BaseModel):
    reply: str
    persona: str
    isDiagnosisMode: bool


@router.post("/chat")
async def blinky_chat(request: Request, payload: BlinkyChatRequest) -> BlinkyChatResponse:
    require_scope(request, "state")

    cabinet_id = request.headers.get("x-device-id")
    logger.info(
        "panel=blinky route_start route=/api/local/blinky/chat cabinet_id=%s requested_diagnosis_mode=%s history_turns=%s",
        cabinet_id or "missing",
        payload.isDiagnosisMode,
        len(payload.history),
    )

    turn_mode = payload.turnMode or request.headers.get("x-turn-mode")
    session_audience = payload.sessionAudience or request.headers.get("x-session-audience")

    try:
        result = await asyncio.to_thread(
            chat_with_blinky,
            message=payload.message,
            history=[{"role": turn.role, "content": turn.content} for turn in payload.history],
            cabinet_id=cabinet_id,
            extra_context=payload.extraContext,
            is_diagnosis_mode=payload.isDiagnosisMode,
            turn_mode=turn_mode,
            session_audience=session_audience,
        )
        logger.info(
            "panel=blinky route_complete route=/api/local/blinky/chat cabinet_id=%s provider=%s model=%s",
            result.get("cabinet_id", cabinet_id or "unknown-cabinet"),
            result.get("provider", "unknown"),
            result.get("model", "unknown"),
        )
        return BlinkyChatResponse(
            reply=result["reply"],
            persona="blinky",
            isDiagnosisMode=bool(result.get("isDiagnosisMode", False)),
        )
    except PanelConfigNotFound as exc:
        logger.exception("panel=blinky route_error route=/api/local/blinky/chat status_code=503")
        raise HTTPException(status_code=503, detail=_BLINKY_CHAT_ERROR_DETAIL) from exc
    except PanelDisabled as exc:
        logger.exception("panel=blinky route_error route=/api/local/blinky/chat status_code=503")
        raise HTTPException(status_code=503, detail=_BLINKY_CHAT_ERROR_DETAIL) from exc
    except FileNotFoundError as exc:
        logger.exception("panel=blinky route_error route=/api/local/blinky/chat status_code=500")
        raise HTTPException(status_code=500, detail=_BLINKY_CHAT_ERROR_DETAIL) from exc
    except ValueError as exc:
        logger.exception("panel=blinky route_error route=/api/local/blinky/chat status_code=422")
        raise HTTPException(status_code=422, detail=_BLINKY_CHAT_ERROR_DETAIL) from exc
    except Exception as exc:
        logger.exception("panel=blinky route_error route=/api/local/blinky/chat status_code=500")
        raise HTTPException(status_code=500, detail=_BLINKY_CHAT_ERROR_DETAIL) from exc
