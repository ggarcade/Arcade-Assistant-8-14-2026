"""
Chuck router — chat, controller-config preview, apply, and restore.

POST   /api/local/chuck/chat
GET    /api/local/chuck/controller-config-preview/{emulator}
POST   /api/local/chuck/controller-config-apply/{emulator}
POST   /api/local/chuck/controller-config-restore/{emulator}
POST   /api/local/chuck/configure-all/preview
POST   /api/local/chuck/configure-all/apply
POST   /api/local/chuck/overrides/preview
POST   /api/local/chuck/overrides/apply
DELETE /api/local/chuck/overrides/{override_id}
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from backend.constants.drive_root import DriveRootNotSetError, get_drive_root

from backend.services.chuck_appliance_mapping import (
    ChuckApplianceError,
    apply_configure_all,
    apply_override,
    delete_override,
    preview_configure_all,
    preview_delete_override,
    preview_override,
)
from backend.services.chuck_config_preview import get_chuck_config_preview
from backend.services.chuck_config_writer import (
    apply_chuck_config_patch,
    restore_chuck_config,
)
from backend.services.chuck_readiness_service import (
    build_chuck_readiness,
    diagnose_chuck_readiness,
)
from backend.services.chuck_safety import reject_chuck_voice_write
from backend.services.chuck_service import chat_with_chuck
from backend.services.drive_a_ai_client import PanelConfigNotFound, PanelDisabled
from backend.services.policies import require_scope

logger = logging.getLogger(__name__)
_DRIVE_ROOT_LOGGED = {"success": False, "failure": False}

router = APIRouter(tags=["chuck"])
# User-facing router errors stay generic; logs below keep the raw exception for operators.
_CHUCK_CHAT_ERROR_DETAIL = "Chuck hit a controls snag right now - please try again."


class ChatTurn(BaseModel):
    role: str
    content: str
    mode: Optional[str] = None
    sessionAudience: Optional[str] = None


class ChuckChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    history: List[ChatTurn] = Field(default_factory=list)
    isDiagnosisMode: bool = False
    turnMode: Optional[str] = None
    sessionAudience: Optional[str] = None
    extraContext: Optional[Dict] = None


class ChuckChatResponse(BaseModel):
    reply: str
    persona: str
    isDiagnosisMode: bool


class ChuckConfigureAllRequest(BaseModel):
    user_profile_id: Optional[str] = None
    game: Optional[Dict] = None
    preview_id: Optional[str] = None
    targets: Optional[List[str]] = None


class ChuckOverrideRequest(BaseModel):
    user_profile_id: Optional[str] = None
    game: Optional[Dict] = None
    remaps: Any = Field(
        ...,
        description="Logical remaps, e.g. [{'target':'p1.button1','source':'p1.button2'}]",
    )
    preview_id: Optional[str] = None
    reason: Optional[str] = None
    source: Optional[str] = "ai"


def _drive_root_from_request(request: Request):
    try:
        drive_root = get_drive_root(context="chuck_router")
    except DriveRootNotSetError as exc:
        first_use = not _DRIVE_ROOT_LOGGED["failure"]
        _DRIVE_ROOT_LOGGED["failure"] = True
        logger.error("panel=chuck drive_root_unconfigured first_use=%s err=%s", first_use, exc)
        raise HTTPException(
            status_code=500,
            detail="AA_DRIVE_ROOT is not configured for Chuck routes.",
        ) from exc
    if not _DRIVE_ROOT_LOGGED["success"]:
        logger.info("panel=chuck drive_root_resolved path=%s", drive_root)
        _DRIVE_ROOT_LOGGED["success"] = True
    return drive_root


def _manifest_from_request(request: Request) -> Dict:
    try:
        manifest = request.app.state.manifest
    except AttributeError:
        logger.warning("panel=chuck manifest_missing using_empty_sanctioned_paths")
        return {"sanctioned_paths": []}
    if isinstance(manifest, dict):
        return manifest
    logger.warning(
        "panel=chuck manifest_invalid type=%s using_empty_sanctioned_paths",
        type(manifest).__name__,
    )
    return {"sanctioned_paths": []}


def _latest_input_event():
    """Read Chuck's in-process input-test proof without making services circular."""

    try:
        from backend.routers.chuck_hardware import get_latest_event

        return get_latest_event()
    except Exception:
        return None


@router.post("/chat")
async def chuck_chat(request: Request, payload: ChuckChatRequest) -> ChuckChatResponse:
    require_scope(request, "state")

    cabinet_id = request.headers.get("x-device-id")
    logger.info(
        "panel=chuck route_start route=/api/local/chuck/chat cabinet_id=%s requested_diagnosis_mode=%s history_turns=%s",
        cabinet_id or "missing",
        payload.isDiagnosisMode,
        len(payload.history),
    )

    try:
        result = await asyncio.to_thread(
            chat_with_chuck,
            message=payload.message,
            history=[
                {
                    "role": turn.role,
                    "content": turn.content,
                    "mode": turn.mode,
                    "sessionAudience": turn.sessionAudience,
                }
                for turn in payload.history
            ],
            cabinet_id=cabinet_id,
            extra_context=payload.extraContext,
            is_diagnosis_mode=payload.isDiagnosisMode,
            turn_mode=payload.turnMode,
            session_audience=payload.sessionAudience,
        )
        logger.info(
            "panel=chuck route_complete route=/api/local/chuck/chat cabinet_id=%s provider=%s model=%s",
            result.get("cabinet_id", cabinet_id or "unknown-cabinet"),
            result.get("provider", "unknown"),
            result.get("model", "unknown"),
        )
        return ChuckChatResponse(
            reply=result["reply"],
            persona="chuck",
            isDiagnosisMode=bool(result.get("isDiagnosisMode", False)),
        )
    except PanelConfigNotFound as exc:
        logger.exception("panel=chuck route_error route=/api/local/chuck/chat status_code=503")
        raise HTTPException(status_code=503, detail=_CHUCK_CHAT_ERROR_DETAIL) from exc
    except PanelDisabled as exc:
        logger.exception("panel=chuck route_error route=/api/local/chuck/chat status_code=503")
        raise HTTPException(status_code=503, detail=_CHUCK_CHAT_ERROR_DETAIL) from exc
    except FileNotFoundError as exc:
        logger.exception("panel=chuck route_error route=/api/local/chuck/chat status_code=500")
        raise HTTPException(status_code=500, detail=_CHUCK_CHAT_ERROR_DETAIL) from exc
    except ValueError as exc:
        logger.exception("panel=chuck route_error route=/api/local/chuck/chat status_code=422")
        raise HTTPException(status_code=422, detail=_CHUCK_CHAT_ERROR_DETAIL) from exc
    except Exception as exc:
        logger.exception("panel=chuck route_error route=/api/local/chuck/chat status_code=500")
        raise HTTPException(status_code=500, detail=_CHUCK_CHAT_ERROR_DETAIL) from exc


@router.get("/readiness")
async def chuck_readiness(request: Request) -> Dict[str, Any]:
    """Read-only appliance readiness for Controller Chuck."""

    require_scope(request, "state")
    return build_chuck_readiness(
        _drive_root_from_request(request),
        latest_input_event=_latest_input_event(),
    )


@router.post("/diagnose")
async def chuck_diagnose(request: Request) -> Dict[str, Any]:
    """Read-only guided diagnosis for "why are my controls wrong?"."""

    require_scope(request, "state")
    readiness = build_chuck_readiness(
        _drive_root_from_request(request),
        latest_input_event=_latest_input_event(),
    )
    return diagnose_chuck_readiness(readiness)


@router.get("/controller-config-preview/{emulator}")
async def chuck_controller_config_preview(
    emulator: str,
    request: Request,
):
    """Read-only controller-config preview for a Chuck-owned arcade emulator.

    Uses Chuck's own domain registry (controller_chuck_domains.py),
    NOT Wizard's.  Returns GET + state scope only — no mutations.
    """
    require_scope(request, "state")

    return get_chuck_config_preview(_drive_root_from_request(request), emulator)


# ---------------------------------------------------------------------------
# Write routes — POST + config scope (mutations)
# ---------------------------------------------------------------------------

class ChuckApplyRequest(BaseModel):
    """Request body for the controller-config-apply route."""
    patch: Dict[str, str] = Field(
        ...,
        description="Key/value pairs to write (e.g., {'P1_BUTTON1': 'KEYCODE_A'})",
        min_length=1,
    )


@router.post("/controller-config-apply/{emulator}")
async def chuck_controller_config_apply(
    emulator: str,
    body: ChuckApplyRequest,
    request: Request,
):
    """Apply a targeted controller-config patch for a Chuck-owned arcade emulator.

    Scope: config (mutation route).  Creates an automatic backup before
    writing.  Only keys in the patch dict are modified — all other config
    lines are preserved exactly.
    """
    require_scope(request, "config")
    reject_chuck_voice_write(request, f"{emulator} controller config apply")

    return apply_chuck_config_patch(_drive_root_from_request(request), emulator, body.patch)


@router.post("/controller-config-restore/{emulator}")
async def chuck_controller_config_restore(
    emulator: str,
    request: Request,
):
    """Restore a Chuck-owned emulator config from its most recent backup.

    Scope: config (mutation route).  One-click rollback to the latest
    timestamped backup created by the apply route.
    """
    require_scope(request, "config")
    reject_chuck_voice_write(request, f"{emulator} controller config restore")

    return restore_chuck_config(_drive_root_from_request(request), emulator)


@router.post("/configure-all/preview")
async def chuck_configure_all_preview(
    body: ChuckConfigureAllRequest,
    request: Request,
):
    """Preview Chuck's four owned arcade emulator config targets."""
    require_scope(request, "state")
    try:
        return preview_configure_all(
            _drive_root_from_request(request),
            user_profile_id=body.user_profile_id,
            game=body.game,
            targets=body.targets,
        )
    except ChuckApplianceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("panel=chuck configure_all_preview failed")
        raise HTTPException(status_code=500, detail="Chuck configure-all preview failed.") from exc


@router.post("/configure-all/apply")
async def chuck_configure_all_apply(
    body: ChuckConfigureAllRequest,
    request: Request,
):
    """Apply Chuck's four owned arcade emulator config targets after preview."""
    require_scope(request, "config")
    reject_chuck_voice_write(request, "controller_chuck.configure_all.apply")
    try:
        return apply_configure_all(
            _drive_root_from_request(request),
            manifest=_manifest_from_request(request),
            user_profile_id=body.user_profile_id,
            game=body.game,
            preview_id=body.preview_id,
            targets=body.targets,
        )
    except ChuckApplianceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("panel=chuck configure_all_apply failed")
        raise HTTPException(status_code=500, detail="Chuck configure-all apply failed.") from exc


@router.post("/overrides/preview")
async def chuck_override_preview(
    body: ChuckOverrideRequest,
    request: Request,
):
    """Preview a per-profile/per-game Chuck logical remap override."""
    require_scope(request, "state")
    try:
        return preview_override(
            _drive_root_from_request(request),
            user_profile_id=body.user_profile_id,
            game=body.game,
            remaps=body.remaps,
            reason=body.reason,
            source=body.source or "ai",
        )
    except ChuckApplianceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("panel=chuck override_preview failed")
        raise HTTPException(status_code=500, detail="Chuck override preview failed.") from exc


@router.post("/overrides/apply")
async def chuck_override_apply(
    body: ChuckOverrideRequest,
    request: Request,
):
    """Persist and apply a per-profile/per-game Chuck logical remap override."""
    require_scope(request, "config")
    reject_chuck_voice_write(request, "controller_chuck.override.apply")
    try:
        return apply_override(
            _drive_root_from_request(request),
            manifest=_manifest_from_request(request),
            user_profile_id=body.user_profile_id,
            game=body.game,
            remaps=body.remaps,
            preview_id=body.preview_id,
            reason=body.reason,
            source=body.source or "ai",
        )
    except ChuckApplianceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("panel=chuck override_apply failed")
        raise HTTPException(status_code=500, detail="Chuck override apply failed.") from exc


@router.delete("/overrides/{override_id}")
async def chuck_override_delete(
    override_id: str,
    request: Request,
    user_profile_id: Optional[str] = Query(default=None),
    preview_id: Optional[str] = Query(default=None),
):
    """Remove and republish a saved override after an exact preview."""
    require_scope(request, "config")
    reject_chuck_voice_write(request, "controller_chuck.override.delete")
    try:
        return delete_override(
            _drive_root_from_request(request),
            manifest=_manifest_from_request(request),
            user_profile_id=user_profile_id,
            override_id=override_id,
            preview_id=preview_id,
        )
    except ChuckApplianceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("panel=chuck override_delete failed")
        raise HTTPException(status_code=500, detail="Chuck override delete failed.") from exc


@router.post("/overrides/{override_id}/delete-preview")
async def chuck_override_delete_preview(
    override_id: str,
    request: Request,
    user_profile_id: Optional[str] = Query(default=None),
):
    """Preview override removal and the base configs that would replace it."""

    require_scope(request, "state")
    try:
        return preview_delete_override(
            _drive_root_from_request(request),
            user_profile_id=user_profile_id,
            override_id=override_id,
        )
    except ChuckApplianceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("panel=chuck override_delete_preview failed")
        raise HTTPException(status_code=500, detail="Chuck override removal preview failed.") from exc
