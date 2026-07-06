"""Gunner-owned route safety helpers.

Gunner write routes need their own auditable voice-write guard instead of
borrowing Controller Chuck's helper. The policy itself lives in
gunner_constitution.py; this module adapts that policy to FastAPI requests.
"""

from __future__ import annotations

from fastapi import HTTPException, Request

from backend.services.gunner_constitution import (
    GunnerCapabilityFault,
    reject_voice_write as _constitution_reject_voice_write,
)


def reject_voice_write(request: Request, action: str) -> None:
    """Reject persistent Gunner writes when the turn originated from voice."""
    try:
        _constitution_reject_voice_write(request.headers.get("x-turn-mode"), action)
    except GunnerCapabilityFault as fault:
        raise HTTPException(status_code=fault.status_code, detail=fault.message) from fault
