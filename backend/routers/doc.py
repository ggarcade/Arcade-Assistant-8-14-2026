"""
Doc chat router.

POST /api/local/doc/chat
"""

from __future__ import annotations

import asyncio
import logging
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

# TODO(panel-v2): consolidate the two Doc AI backends (audit Issue #7). This
# router uses doc_service.chat_with_doc (SecureAIClient path); backend/services/
# engineering_bay/ai.py also handles persona="doc" directly via Gemini. Pick one
# canonical path and delete the other.
from backend.services.doc_service import chat_with_doc
from backend.services.drive_a_ai_client import PanelConfigNotFound, PanelDisabled
from backend.services.policies import require_scope
from backend.routers.health import build_doc_readiness_payload

logger = logging.getLogger(__name__)

router = APIRouter(tags=["doc"])


class ChatTurn(BaseModel):
    role: str
    content: str


class DocChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    history: List[ChatTurn] = Field(default_factory=list)
    isDiagnosisMode: bool = False
    extraContext: Optional[Dict] = None


class DocChatResponse(BaseModel):
    reply: str
    persona: str
    isDiagnosisMode: bool


@router.post("/chat")
async def doc_chat(request: Request, payload: DocChatRequest) -> DocChatResponse:
    require_scope(request, "state")

    cabinet_id = request.headers.get("x-device-id")
    logger.info(
        "panel=doc route_start route=/api/local/doc/chat cabinet_id=%s requested_diagnosis_mode=%s history_turns=%s",
        cabinet_id or "missing",
        payload.isDiagnosisMode,
        len(payload.history),
    )

    try:
        extra_context = dict(payload.extraContext or {})
        try:
            extra_context["applianceReadiness"] = await build_doc_readiness_payload(request)
        except Exception as readiness_exc:  # pragma: no cover - defensive context enrichment
            logger.warning(
                "panel=doc readiness_context_unavailable route=/api/local/doc/chat error=%s",
                readiness_exc,
            )
            extra_context.setdefault("applianceReadiness", {
                "status": "unknown",
                "summary": "Doc could not load appliance readiness for this chat turn.",
                "error": str(readiness_exc),
            })

        result = await asyncio.to_thread(
            chat_with_doc,
            message=payload.message,
            history=[{"role": turn.role, "content": turn.content} for turn in payload.history],
            cabinet_id=cabinet_id,
            extra_context=extra_context,
            is_diagnosis_mode=payload.isDiagnosisMode,
        )
        logger.info(
            "panel=doc route_complete route=/api/local/doc/chat cabinet_id=%s provider=%s model=%s",
            result.get("cabinet_id", cabinet_id or "unknown-cabinet"),
            result.get("provider", "unknown"),
            result.get("model", "unknown"),
        )
        return DocChatResponse(
            reply=result["reply"],
            persona="doc",
            isDiagnosisMode=bool(result.get("isDiagnosisMode", True)),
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
        logger.exception("panel=doc route_error route=/api/local/doc/chat")
        raise HTTPException(status_code=500, detail=f"Doc AI error: {exc}")
