"""Cabinet-side enrollment surface for the 'Not enrolled' gate.

Thin HTTP wrapper over the EXISTING supported client
(:func:`scripts.enroll_cabinet.enroll_cabinet` -> ``install_scoped_identity``).
No new vault writer. The underlying installer is atomic with rollback, so a
failed redeem never leaves a partial vault behind.

Contract
--------
* ``GET  /api/enrollment/status`` -> sanitized enrollment state (no secrets).
* ``POST /api/enrollment/redeem`` -> body ``{"code": "<short code>"}`` only.

The device token is never returned or logged. Only booleans + the (non-secret)
device_id leave this module.

Root resolution (production-correct and acceptance-testable):
* drive_root = ``get_drive_root()`` (honors ``AA_DRIVE_ROOT``).
* repo_root  = ``AA_ENROLL_REPO_ROOT`` if set, else the real repo root. The
  override lets an isolated acceptance root satisfy the installer's
  ``repo.parent == drive_root`` rule without touching the production layout.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict, Tuple

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from backend.constants.drive_root import get_drive_root, get_project_root

logger = logging.getLogger("aa.enrollment")

router = APIRouter()


def _enroll_module():
    """Import the supported CLI client lazily (scripts/ is not always on path)."""
    root = str(get_project_root())
    if root not in sys.path:
        sys.path.insert(0, root)
    from scripts import enroll_cabinet  # type: ignore

    return enroll_cabinet


def _resolve_roots() -> Tuple[Path, Path]:
    """Return (repo_root, drive_root) honoring the acceptance override."""
    drive_root = get_drive_root(allow_cwd_fallback=True, context="enrollment")
    repo_override = os.environ.get("AA_ENROLL_REPO_ROOT", "").strip()
    repo_root = Path(repo_override) if repo_override else get_project_root()
    return repo_root, Path(drive_root)


def _safe_status() -> Dict[str, Any]:
    enroll = _enroll_module()
    repo_root, drive_root = _resolve_roots()
    status = enroll.enrollment_status(repo_root=repo_root, drive_root=drive_root)
    # Non-secret fields only. The token is never included.
    return {
        "enrolled": bool(status.get("enrolled")),
        "vault_present": bool(status.get("vault_present")),
        "device_provisioned": bool(status.get("device_provisioned")),
        "device_id": status.get("device_id") or "",
        "device_name": status.get("device_name") or "",
        "supabase_url_present": bool(status.get("supabase_url_present")),
        "publishable_key_present": bool(status.get("publishable_key_present")),
    }


def _classify_enrollment_error(message: str) -> Tuple[int, str, str]:
    """Map an EnrollmentError message to (http_status, code, friendly_message)."""
    low = (message or "").lower()
    if "already been redeemed" in low or "http 409" in low:
        return 409, "ALREADY_USED", "This code was already used. Generate a new one at the desk."
    if "already enrolled" in low:
        return 409, "ALREADY_ENROLLED", "This cabinet is already enrolled."
    if "invalid publishable key" in low or "http 401" in low:
        return 502, "CONFIG_FAULT", "Cabinet setup issue (cloud key). Contact G&G."
    if "expired" in low:
        return 400, "EXPIRED", "This code has expired. Generate a new one at the desk."
    if any(s in low for s in ("supabase_url", "publishable/anon key", "aa_drive_root")):
        return 500, "CONFIG_FAULT", "Cabinet setup issue (config). Contact G&G."
    if any(
        s in low
        for s in ("http 4", "non-uuid", "non-canonical", "did not include", "unexpected response", "non-json", "too short")
    ):
        return 400, "INVALID_CODE", "That code isn't valid. Double-check and re-enter it."
    return 400, "INVALID_CODE", "That code isn't valid. Double-check and re-enter it."


async def _activate_new_identity(drive_root: Path, device_id: str) -> bool:
    """Bring the running process online with the new identity, no restart.

    Loads the freshly written vault into the process env and fires one heartbeat.
    The periodic loop (if running) also picks the identity up on its next tick.
    Returns True if the confirming heartbeat succeeded.
    """
    if device_id:
        os.environ["AA_DEVICE_ID"] = device_id
    # load_secrets only fills ABSENT env values; clear the scoped token first so
    # the freshly written vault's token is injected even on re-enrollment (where
    # a stale token may still be in the process env).
    os.environ.pop("AA_DEVICE_TOKEN", None)
    try:
        from secrets_loader import load_secrets

        load_secrets(Path(drive_root) / ".aa" / "credentials.dat")
    except Exception as exc:  # noqa: BLE001
        logger.warning("post-enroll vault load failed: %s", type(exc).__name__)
    try:
        from backend.services.heartbeat import send_heartbeat

        return bool(await send_heartbeat())
    except Exception as exc:  # noqa: BLE001
        logger.warning("post-enroll heartbeat kick failed: %s", type(exc).__name__)
        return False


class RedeemRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=128)


@router.get("/status")
async def enrollment_status_endpoint() -> Dict[str, Any]:
    try:
        return _safe_status()
    except Exception as exc:  # noqa: BLE001
        logger.warning("enrollment status unavailable: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="enrollment status unavailable")


@router.post("/redeem")
async def enrollment_redeem_endpoint(payload: RedeemRequest) -> Dict[str, Any]:
    code = (payload.code or "").strip()
    if not code:
        raise HTTPException(status_code=400, detail={"code": "INVALID_CODE", "message": "An enrollment code is required."})

    enroll = _enroll_module()
    repo_root, drive_root = _resolve_roots()

    try:
        receipt = await run_in_threadpool(
            lambda: enroll.enroll_cabinet(code=code, repo_root=repo_root, drive_root=drive_root)
        )
    except enroll.EnrollmentError as exc:
        status_code, err_code, message = _classify_enrollment_error(str(exc))
        # Do not log the raw message (defensive); log the classified code only.
        logger.info("enrollment redeem rejected: %s", err_code)
        raise HTTPException(status_code=status_code, detail={"code": err_code, "message": message})
    except Exception as exc:  # noqa: BLE001
        name = type(exc).__name__
        if name in {"ConnectionError", "Timeout", "ConnectTimeout", "ReadTimeout", "RequestException"}:
            raise HTTPException(status_code=503, detail={"code": "NETWORK", "message": "Couldn't reach G&G. Check the connection and try again."})
        logger.warning("enrollment redeem failed: %s", name)
        raise HTTPException(status_code=502, detail={"code": "REDEEM_FAILED", "message": "Enrollment couldn't be completed. Nothing was saved. Try again."})

    device_id = str(receipt.get("device_id") or "")
    heartbeat_started = await _activate_new_identity(drive_root, device_id)
    return {"enrolled": True, "device_id": device_id, "heartbeat_started": heartbeat_started}
