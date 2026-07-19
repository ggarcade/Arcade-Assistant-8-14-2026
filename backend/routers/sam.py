"""
Sam chat router.

POST /api/local/sam/chat
"""

from __future__ import annotations

import asyncio
import logging
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.services.drive_a_ai_client import PanelConfigNotFound, PanelDisabled
from backend.services.policies import require_scope
from backend.services.sam_service import chat_with_sam

logger = logging.getLogger(__name__)

router = APIRouter(tags=["sam"])


class ChatTurn(BaseModel):
    role: str
    content: str


class SamChatRequest(BaseModel):
    messages: List[ChatTurn] = Field(default_factory=list)
    cabinet_id: Optional[str] = None
    extraContext: Optional[Dict] = None


class SamChatResponse(BaseModel):
    reply: str
    persona: str
    provider: str
    model: str


@router.post("/chat")
async def sam_chat(request: Request, payload: SamChatRequest) -> SamChatResponse:
    require_scope(request, "state")

    header_cabinet_id = request.headers.get("x-device-id")
    effective_cabinet_id = payload.cabinet_id or header_cabinet_id
    normalized_messages = [
        {"role": turn.role, "content": turn.content}
        for turn in payload.messages
    ]
    history_turns = max(len(normalized_messages) - 1, 0)

    logger.info(
        "panel=sam route_start route=/api/local/sam/chat cabinet_id=%s history_turns=%s",
        effective_cabinet_id or "missing",
        history_turns,
    )

    try:
        result = await asyncio.to_thread(
            chat_with_sam,
            messages=normalized_messages,
            cabinet_id=effective_cabinet_id,
            extra_context=payload.extraContext,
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
        raise HTTPException(status_code=503, detail=str(exc))
    except PanelDisabled as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.exception("panel=sam route_error route=/api/local/sam/chat")
        raise HTTPException(status_code=500, detail=f"Sam AI error: {exc}")
