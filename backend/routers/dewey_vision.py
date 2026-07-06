"""Dewey live screen-look endpoint."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel

from backend.services.dewey_vision_service import describe_screen_result, identify_reference_image_result
from backend.services.policies import require_scope
from backend.services.runtime_state import get_fresh_runtime_game

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/local/dewey", tags=["dewey-vision"])


class DeweyLookRequest(BaseModel):
    game_title: Optional[str] = None
    platform: Optional[str] = None
    reference_image_base64: Optional[str] = None


def _clean_optional_text(value: Optional[str]) -> str:
    return str(value or "").strip()


def _runtime_game_from_request(request: Request) -> Optional[Dict[str, str]]:
    state = getattr(getattr(request, "app", None), "state", None)
    configured = getattr(state, "drive_root", None)
    if not configured:
        return None
    try:
        return get_fresh_runtime_game(Path(configured))
    except Exception as exc:
        logger.warning("panel=dewey vision_runtime_context_failed error=%s", exc, exc_info=True)
        return None


@router.post("/look")
async def dewey_look(request: Request, payload: DeweyLookRequest):
    require_scope(request, "state")

    title = _clean_optional_text(payload.game_title)
    platform = _clean_optional_text(payload.platform)
    reference_image_base64 = _clean_optional_text(payload.reference_image_base64)

    if reference_image_base64:
        # WHY(REFERENCE-VISION-1): uploaded artwork should not inherit live
        # runtime game truth; Task 2 will verify it against candidates explicitly.
        result = await identify_reference_image_result(reference_image_base64, title, platform)
        return result.as_response()

    if not title or not platform:
        # WHY(DEWEY-13): live screen vision should use RUNTIME-1 truth when
        # available, but never fall back to orphan state outside request.app.state.drive_root.
        runtime_game = _runtime_game_from_request(request)
        if runtime_game:
            title = title or str(runtime_game.get("title") or "").strip()
            platform = platform or str(runtime_game.get("platform") or "").strip()

    result = await describe_screen_result(title, platform)
    return result.as_response()
