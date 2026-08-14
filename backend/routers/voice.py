"""Voice Vicky router with lighting command endpoints."""

from fastapi import APIRouter, HTTPException, Depends, Request
from pydantic import BaseModel
from typing import Optional
import asyncio
import structlog
from backend.services.policies import require_scope

from ..services.voice.service import VoiceService

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/voice", tags=["Voice Vicky"])


class LightingCommandRequest(BaseModel):
    """Request to process lighting command."""
    transcript: str
    user_id: Optional[str] = None


class ParseCommandRequest(BaseModel):
    """Request to test command parsing."""
    transcript: str


# Dependency injection
def get_voice_service() -> VoiceService:
    """Get the non-hardware voice service used for parsing and history."""
    supabase = None
    try:
        from ..services.supabase_client import get_supabase_client
        supabase = get_supabase_client()
    except Exception:
        pass  # Supabase is optional for nonmutating voice operations.

    return VoiceService(led_service=None, supabase_client=supabase)


@router.post("/lighting-command")
async def process_lighting_command_stream(
    payload: LightingCommandRequest,
    request: Request,
):
    """Reject native lighting mutations while commercial LEDBlinky owns output."""
    require_scope(request, "state")
    raise HTTPException(
        status_code=409,
        detail={
            "code": "COMMERCIAL_LEDBLINKY_OWNS_OUTPUT",
            "message": (
                "Voice lighting commands cannot change cabinet lights because "
                "commercial LEDBlinky owns physical output."
            ),
        },
    )


@router.post("/parse-command")
async def parse_command(
    request: ParseCommandRequest,
    service: VoiceService = Depends(get_voice_service)
):
    """
    Test parsing of lighting command (no application).

    Useful for testing command patterns without affecting hardware.
    """
    intent = await service.parser.parse(request.transcript)

    if not intent:
        raise HTTPException(
            status_code=400,
            detail="Could not parse lighting command"
        )

    return {
        "transcript": request.transcript,
        "intent": intent.dict(),
        "success": True
    }


@router.get("/command-history")
async def get_command_history(
    user_id: Optional[str] = None,
    limit: int = 50,
    service: VoiceService = Depends(get_voice_service)
):
    """Get recent voice command history."""
    if not service.supabase:
        raise HTTPException(
            status_code=501,
            detail={
                "code": "NOT_CONFIGURED",
                "message": "Supabase not configured for voice command history",
            },
        )

    try:
        query = service.supabase.table('voice_commands').select('*').order('timestamp', desc=True).limit(limit)

        if user_id:
            query = query.eq('user_id', user_id)

        response = await asyncio.to_thread(query.execute)

        return {
            "commands": response.data,
            "count": len(response.data)
        }

    except Exception as e:
        logger.error("history_fetch_failed", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))
