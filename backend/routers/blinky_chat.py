"""
Blinky chat router.

POST /api/local/blinky/chat
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.services.blinky_chat_service import (
    chat_with_blinky,
    classify_neo_geo_natural_fit_intent,
)
from backend.services.cabinet_bindings import CabinetBindingError
from backend.services.drive_a_ai_client import PanelConfigNotFound, PanelDisabled
from backend.services.led_mapping_service import LEDMappingService
from backend.services.natural_fit import NaturalFitError, NaturalFitService
from backend.services.policies import require_scope

logger = logging.getLogger(__name__)

router = APIRouter(tags=["blinky"])
BLINKY_ACTION_CONTRACT_VERSION = 2
_LED_CHANNELS_RELATIVE_PATH = Path("configs") / "ledblinky" / "led_channels.json"


def _load_design_led_channels(drive_root: Path) -> Dict[str, Any]:
    path = Path(drive_root) / _LED_CHANNELS_RELATIVE_PATH
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ValueError("configs/ledblinky/led_channels.json must contain a JSON object")
    return document


class ChatTurn(BaseModel):
    turnId: Optional[str] = None
    role: str
    content: str
    mode: Optional[str] = None
    sessionAudience: Optional[str] = None
    timestamp: Optional[Any] = None
    capabilityActions: List[Dict[str, Any]] = Field(default_factory=list)


class BlinkyChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    history: List[ChatTurn] = Field(default_factory=list)
    isDiagnosisMode: bool = False
    extraContext: Optional[Dict] = None
    turnMode: Optional[str] = None
    sessionAudience: Optional[str] = None


class BlinkyActionRequest(BaseModel):
    request_id: str
    capability_id: str
    phase: Literal["preview"]
    title: str
    payload: Dict[str, Any]


class BlinkyActionError(BaseModel):
    request_id: str
    code: str
    message: str
    capability_id: Optional[str] = None


class BlinkyChatResponse(BaseModel):
    reply: str
    persona: str
    isDiagnosisMode: bool
    action_contract_version: int
    action_request: Optional[BlinkyActionRequest] = None
    action_error: Optional[BlinkyActionError] = None


@router.post("/chat", response_model_exclude_none=True)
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
        try:
            layout_controls_mapping = await asyncio.to_thread(
                LEDMappingService(
                    Path(request.app.state.drive_root),
                    getattr(request.app.state, "manifest", {}),
                ).load_controls_mapping
            )
        except Exception as exc:
            logger.warning(
                "panel=blinky cabinet_legend_unavailable cabinet_id=%s error=%s",
                cabinet_id or "missing",
                type(exc).__name__,
            )
            layout_controls_mapping = {
                "status_error": str(exc) or type(exc).__name__
            }

        try:
            design_led_channels_mapping = await asyncio.to_thread(
                _load_design_led_channels,
                Path(request.app.state.drive_root),
            )
        except Exception as exc:
            logger.warning(
                "panel=blinky utility_led_bindings_unavailable cabinet_id=%s error=%s",
                cabinet_id or "missing",
                type(exc).__name__,
            )
            design_led_channels_mapping = {
                "status_error": str(exc) or type(exc).__name__
            }

        natural_fit_status = None
        if classify_neo_geo_natural_fit_intent(payload.message) == "status":
            try:
                natural_fit_status = await asyncio.to_thread(
                    NaturalFitService(Path(request.app.state.drive_root)).status,
                    cabinet_id=cabinet_id,
                )
            except Exception as exc:
                logger.warning(
                    "panel=blinky natural_fit_status_unavailable cabinet_id=%s error=%s",
                    cabinet_id or "missing",
                    type(exc).__name__,
                )
                natural_fit_status = {"status_error": str(exc) or type(exc).__name__}
        result = await asyncio.to_thread(
            chat_with_blinky,
            message=payload.message,
            history=[turn.model_dump() for turn in payload.history],
            cabinet_id=cabinet_id,
            extra_context=payload.extraContext,
            is_diagnosis_mode=payload.isDiagnosisMode,
            turn_mode=turn_mode,
            session_audience=session_audience,
            natural_fit_status=natural_fit_status,
            layout_controls_mapping=layout_controls_mapping,
            design_led_channels_mapping=design_led_channels_mapping,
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
            action_contract_version=BLINKY_ACTION_CONTRACT_VERSION,
            action_request=result.get("action_request"),
            action_error=result.get("action_error"),
        )
    except PanelConfigNotFound as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except PanelDisabled as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except (NaturalFitError, CabinetBindingError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.exception("panel=blinky route_error route=/api/local/blinky/chat")
        raise HTTPException(status_code=500, detail=f"Blinky AI error: {exc}")
