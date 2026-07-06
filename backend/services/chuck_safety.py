"""Controller Chuck route safety helpers.

Chuck owns cabinet controls and encoder-board state.  This module keeps the
route-level write guard in Chuck's own namespace while delegating the actual
policy decision to ``chuck_constitution``.  That makes audits easier: a human
can grep for Chuck write protection without chasing the generic controller
helpers first.
"""

from __future__ import annotations

from fastapi import HTTPException, Request

from .chuck_constitution import ChuckCapabilityFault, reject_voice_write


def reject_chuck_voice_write(request: Request, action: str) -> None:
    """Reject persistent Chuck writes that originated from voice mode."""

    try:
        reject_voice_write(request.headers.get("x-turn-mode"), action)
    except ChuckCapabilityFault as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
