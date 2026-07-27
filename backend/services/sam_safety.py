"""ScoreKeeper-owned route safety helpers."""

from __future__ import annotations

from fastapi import HTTPException, Request

from backend.services.sam_constitution import (
    SamCapabilityFault,
    reject_voice_write as _constitution_reject_voice_write,
)


def reject_voice_write(request: Request, action: str = "ScoreKeeper write") -> None:
    """Reject persistent ScoreKeeper writes when the turn originated from voice."""
    try:
        _constitution_reject_voice_write(request.headers.get("x-turn-mode"), action)
    except SamCapabilityFault as fault:
        raise HTTPException(status_code=fault.status_code, detail=fault.message) from fault
