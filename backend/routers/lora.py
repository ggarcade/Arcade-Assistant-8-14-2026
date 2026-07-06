"""
LoRa chat router.

POST /api/local/lora/chat
"""

from __future__ import annotations

import asyncio
import logging
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.services.drive_a_ai_client import PanelConfigNotFound, PanelDisabled
from backend.services.lora_service import chat_with_lora
from backend.services.policies import require_scope

logger = logging.getLogger(__name__)

router = APIRouter(tags=["lora"])
# User-facing router errors stay generic; logs below keep the raw exception for operators.
_LORA_CHAT_ERROR_DETAIL = "LoRa hit a library snag right now - please try again."


class ChatTurn(BaseModel):
    role: str
    content: str


class LoraChatRequest(BaseModel):
    messages: List[ChatTurn] = Field(default_factory=list)
    cabinet_id: Optional[str] = None
    extraContext: Optional[Dict] = None


class LoraChatResponse(BaseModel):
    reply: str
    persona: str
    provider: str
    model: str


@router.post("/chat")
async def lora_chat(request: Request, payload: LoraChatRequest) -> LoraChatResponse:
    require_scope(request, "state")

    header_cabinet_id = request.headers.get("x-device-id")
    effective_cabinet_id = payload.cabinet_id or header_cabinet_id
    normalized_messages = [
        {"role": turn.role, "content": turn.content}
        for turn in payload.messages
    ]
    history_turns = max(len(normalized_messages) - 1, 0)

    logger.info(
        "panel=lora route_start route=/api/local/lora/chat cabinet_id=%s history_turns=%s",
        effective_cabinet_id or "missing",
        history_turns,
    )

    try:
        result = await asyncio.to_thread(
            chat_with_lora,
            messages=normalized_messages,
            cabinet_id=effective_cabinet_id,
            extra_context=payload.extraContext,
        )
        logger.info(
            "panel=lora route_complete route=/api/local/lora/chat cabinet_id=%s provider=%s model=%s",
            result.get("cabinet_id", effective_cabinet_id or "unknown-cabinet"),
            result.get("provider", "unknown"),
            result.get("model", "unknown"),
        )
        return LoraChatResponse(
            reply=result["reply"],
            persona="lora",
            provider=str(result.get("provider", "unknown")),
            model=str(result.get("model", "unknown")),
        )
    except PanelConfigNotFound as exc:
        logger.exception("panel=lora route_error route=/api/local/lora/chat status_code=503")
        raise HTTPException(status_code=503, detail=_LORA_CHAT_ERROR_DETAIL) from exc
    except PanelDisabled as exc:
        logger.exception("panel=lora route_error route=/api/local/lora/chat status_code=503")
        raise HTTPException(status_code=503, detail=_LORA_CHAT_ERROR_DETAIL) from exc
    except FileNotFoundError as exc:
        logger.exception("panel=lora route_error route=/api/local/lora/chat status_code=500")
        raise HTTPException(status_code=500, detail=_LORA_CHAT_ERROR_DETAIL) from exc
    except ValueError as exc:
        logger.exception("panel=lora route_error route=/api/local/lora/chat status_code=422")
        raise HTTPException(status_code=422, detail=_LORA_CHAT_ERROR_DETAIL) from exc
    except Exception as exc:
        logger.exception("panel=lora route_error route=/api/local/lora/chat status_code=500")
        raise HTTPException(status_code=500, detail=_LORA_CHAT_ERROR_DETAIL) from exc
