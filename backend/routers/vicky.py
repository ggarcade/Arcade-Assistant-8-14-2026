"""
Vicky chat router.

POST /api/local/vicky/chat
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.services.drive_a_ai_client import PanelConfigNotFound, PanelDisabled
from backend.services.policies import require_scope
from backend.services.vicky_readiness_service import VickyReadinessService
from backend.services.vicky_service import chat_with_vicky

logger = logging.getLogger(__name__)

router = APIRouter(tags=["vicky"])
# User-facing router errors stay generic; logs below keep the raw exception for operators.
_VICKY_CHAT_ERROR_DETAIL = "Vicky hit a voice-system snag right now - please try again."


class ChatTurn(BaseModel):
    role: str
    content: str


class VickyChatRequest(BaseModel):
    messages: List[ChatTurn] = Field(default_factory=list)
    message: Optional[str] = Field(default=None, min_length=1, max_length=4000)
    history: List[ChatTurn] = Field(default_factory=list)
    cabinet_id: Optional[str] = None
    isDiagnosisMode: bool = False
    extraContext: Optional[Dict] = None


class VickyChatResponse(BaseModel):
    reply: str
    persona: str
    provider: str
    model: str
    isDiagnosisMode: bool


class VickyDiagnoseRequest(BaseModel):
    context: Dict[str, Any] = Field(default_factory=dict)
    readiness: Optional[Dict[str, Any]] = None


def _normalize_messages(payload: VickyChatRequest) -> List[Dict[str, str]]:
    if payload.messages:
        return [
            {"role": turn.role, "content": turn.content}
            for turn in payload.messages
        ]

    normalized_history = [
        {"role": turn.role, "content": turn.content}
        for turn in payload.history
    ]
    if payload.message:
        normalized_history.append({"role": "user", "content": payload.message})
    return normalized_history


def _drive_root_from_request(request: Request):
    return getattr(request.app.state, "drive_root", None)


@router.get("/readiness")
async def vicky_readiness(request: Request) -> Dict[str, Any]:
    """Return Vicky's read-only voice/profile readiness verdict."""
    require_scope(request, "state")
    drive_root = _drive_root_from_request(request)
    if drive_root is None:
        raise HTTPException(status_code=503, detail="Drive root is not configured.")
    return VickyReadinessService().build(drive_root)


@router.post("/diagnose")
async def vicky_diagnose(request: Request, payload: VickyDiagnoseRequest) -> Dict[str, Any]:
    """Return one guided Vicky diagnosis issue and one safe next action."""
    require_scope(request, "state")
    drive_root = _drive_root_from_request(request)
    if drive_root is None:
        raise HTTPException(status_code=503, detail="Drive root is not configured.")
    return VickyReadinessService().diagnose(
        drive_root,
        runtime_context=payload.context,
        readiness=payload.readiness,
    )


@router.post("/chat")
async def vicky_chat(request: Request, payload: VickyChatRequest) -> VickyChatResponse:
    require_scope(request, "state")

    header_cabinet_id = request.headers.get("x-device-id")
    effective_cabinet_id = payload.cabinet_id or header_cabinet_id
    normalized_messages = _normalize_messages(payload)
    history_turns = max(len(normalized_messages) - 1, 0)

    logger.info(
        "panel=vicky route_start route=/api/local/vicky/chat cabinet_id=%s requested_diagnosis_mode=%s history_turns=%s",
        effective_cabinet_id or "missing",
        payload.isDiagnosisMode,
        history_turns,
    )

    try:
        result = await asyncio.to_thread(
            chat_with_vicky,
            messages=normalized_messages,
            cabinet_id=effective_cabinet_id,
            extra_context=payload.extraContext,
            is_diagnosis_mode=payload.isDiagnosisMode,
        )
        logger.info(
            "panel=vicky route_complete route=/api/local/vicky/chat cabinet_id=%s provider=%s model=%s",
            result.get("cabinet_id", effective_cabinet_id or "unknown-cabinet"),
            result.get("provider", "unknown"),
            result.get("model", "unknown"),
        )
        return VickyChatResponse(
            reply=result["reply"],
            persona="vicky",
            provider=str(result.get("provider", "unknown")),
            model=str(result.get("model", "unknown")),
            isDiagnosisMode=bool(result.get("isDiagnosisMode", False)),
        )
    except PanelConfigNotFound as exc:
        logger.exception("panel=vicky route_error route=/api/local/vicky/chat status_code=503")
        raise HTTPException(status_code=503, detail=_VICKY_CHAT_ERROR_DETAIL) from exc
    except PanelDisabled as exc:
        logger.exception("panel=vicky route_error route=/api/local/vicky/chat status_code=503")
        raise HTTPException(status_code=503, detail=_VICKY_CHAT_ERROR_DETAIL) from exc
    except FileNotFoundError as exc:
        logger.exception("panel=vicky route_error route=/api/local/vicky/chat status_code=500")
        raise HTTPException(status_code=500, detail=_VICKY_CHAT_ERROR_DETAIL) from exc
    except ValueError as exc:
        logger.exception("panel=vicky route_error route=/api/local/vicky/chat status_code=422")
        raise HTTPException(status_code=422, detail=_VICKY_CHAT_ERROR_DETAIL) from exc
    except Exception as exc:
        logger.exception("panel=vicky route_error route=/api/local/vicky/chat status_code=500")
        raise HTTPException(status_code=500, detail=_VICKY_CHAT_ERROR_DETAIL) from exc
