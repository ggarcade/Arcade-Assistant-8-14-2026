"""Verify a pre-provisioned cabinet through the scoped cabinet API."""

from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path
from typing import Any, Dict, Optional

from backend.constants.drive_root import get_drive_root_or_none
from backend.services.cabinet_api_client import post_cabinet_action
from backend.services.cabinet_identity import (
    is_placeholder_device_id,
    load_cabinet_identity,
    require_local_identity,
)

logger = logging.getLogger(__name__)


def get_drive_root() -> Optional[Path]:
    return get_drive_root_or_none()


def load_device_identity() -> Dict[str, str]:
    root = get_drive_root()
    require_provisioned = os.getenv("AA_REQUIRE_PROVISIONED_IDENTITY", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }
    identity = require_local_identity(root) if require_provisioned else load_cabinet_identity(root)
    if is_placeholder_device_id(identity.device_id):
        raise RuntimeError("cabinet identity is not provisioned")
    return {
        "device_id": identity.device_id,
        "device_name": identity.device_name,
        "device_serial": identity.device_serial,
        "mac_address": identity.mac_address,
    }


def load_device_id() -> str:
    return load_device_identity().get("device_id", "")


def auto_register_cabinet() -> Dict[str, Any]:
    """Compatibility entry point: verify only; never create or update cloud rows."""
    result: Dict[str, Any] = {
        "success": False,
        "device_id": "",
        "mac": "",
        "status": "unknown",
        "error": None,
    }
    try:
        identity = load_device_identity()
        device_id = identity["device_id"]
        result.update(device_id=device_id, mac=identity.get("mac_address", ""))
        os.environ["AA_DEVICE_ID"] = device_id

        response = post_cabinet_action("status", timeout=15)
        row = response.get("cabinet") or {}
        remote_id = str(row.get("id") or row.get("cabinet_id") or "").strip().lower()
        if remote_id != device_id.lower():
            raise RuntimeError(
                f"scoped credential identity mismatch: local={device_id} remote={remote_id or '<missing>'}"
            )
        result["success"] = True
        result["status"] = str(row.get("status") or "unknown")
        logger.info("Scoped cabinet credential verified for device %s", device_id)
    except Exception as exc:  # noqa: BLE001
        result["status"] = "check_failed"
        result["error"] = str(exc)
        logger.warning("Cabinet credential verification failed: %s", exc)
    return result


async def register_cabinet_async() -> Dict[str, Any]:
    return await asyncio.to_thread(auto_register_cabinet)
