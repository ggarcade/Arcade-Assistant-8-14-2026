"""
Cabinet self-registration service for Supabase fleet management.

Handles automatic cabinet registration on startup:
- Loads the canonical identity under AA_IDENTITY_ROOT/.aa
- Resolves the existing hardware-matched cabinet row without rewriting its ID
- Checks approval status (informational only, never blocks)

All operations are best-effort and non-blocking.
"""

import os
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Dict, Any, Iterable

from backend.constants.drive_root import get_drive_root_or_none
from backend.services.cabinet_identity import ensure_local_identity
from backend.services.network_identity import get_cabinet_ip

logger = logging.getLogger(__name__)

RELATED_CABINET_TABLES = (
    "cabinet_heartbeat",
    "cabinet_telemetry",
    "cabinet_game_score",
    "command_queue",
    "panel_config",
)


def get_drive_root() -> Optional[Path]:
    return get_drive_root_or_none()


def load_device_identity() -> Dict[str, str]:
    drive_root = get_drive_root()
    identity = ensure_local_identity(drive_root)
    return {
        "device_id": identity.device_id,
        "device_name": identity.device_name,
        "device_serial": identity.device_serial,
        "mac_address": identity.mac_address,
    }


def load_device_id() -> str:
    """Backward-compatible helper used by heartbeat startup."""
    return load_device_identity().get("device_id", "")


def _build_cabinet_payload(identity: Dict[str, str]) -> Dict[str, Any]:
    device_id = identity["device_id"]
    cabinet_name = identity["device_name"]
    serial_number = identity["device_serial"]
    mac_address = identity.get("mac_address", "")
    aa_version = os.getenv("AA_VERSION", "1.0.0")
    now = datetime.now(timezone.utc).isoformat()
    return {
        "id": device_id,
        "cabinet_id": device_id,
        "device_id": device_id,
        "name": cabinet_name,
        "device_name": cabinet_name,
        "serial": serial_number,
        "status": "online",
        "version_arcade_assistant": aa_version,
        "last_seen": now,
        "last_seen_at": now,
        "ip_address": get_cabinet_ip(),
        "mac_address": mac_address,
    }


def _fetch_first_match(admin, filters: Iterable[tuple[str, str]]) -> Optional[Dict[str, Any]]:
    for column, value in filters:
        candidate = str(value or "").strip()
        if not candidate:
            continue
        response = admin.table("cabinet").select("*").eq(column, candidate).limit(1).execute()
        data = getattr(response, "data", None) or []
        if data:
            return data[0]
    return None


def _related_row_count(admin, cabinet_id: str) -> int:
    total = 0
    for table_name in RELATED_CABINET_TABLES:
        try:
            response = (
                admin.table(table_name)
                .select("cabinet_id", count="exact")
                .eq("cabinet_id", cabinet_id)
                .limit(1)
                .execute()
            )
            total += int(getattr(response, "count", 0) or 0)
        except Exception:
            continue
    return total


def _refresh_legacy_row(admin, legacy_row: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
    legacy_id = str(legacy_row.get("id") or "").strip()
    if not legacy_id:
        raise RuntimeError("Legacy cabinet row is missing id")

    update_payload = {
        key: value
        for key, value in payload.items()
        if key not in {"id", "cabinet_id", "device_id", "serial", "mac_address"}
    }
    if update_payload:
        admin.table("cabinet").update(update_payload).eq("id", legacy_id).execute()

    refreshed = _fetch_first_match(admin, (("id", legacy_id),))
    if refreshed:
        return refreshed
    return {**legacy_row, **update_payload}


def ensure_cabinet_row(identity: Dict[str, str]) -> Dict[str, Any]:
    from backend.services.supabase_client import get_client

    sb = get_client()
    admin = sb._get_client(admin=True)
    payload = _build_cabinet_payload(identity)
    device_id = payload["id"]
    serial_number = payload["serial"]
    mac_address = payload.get("mac_address", "")

    exact_match = _fetch_first_match(
        admin,
        (
            ("id", device_id),
            ("cabinet_id", device_id),
            ("device_id", device_id),
        ),
    )
    if exact_match:
        return _refresh_legacy_row(admin, exact_match, payload)

    legacy_match = _fetch_first_match(
        admin,
        (
            ("serial", serial_number),
            ("mac_address", mac_address),
        ),
    )
    if legacy_match and str(legacy_match.get("id") or "").strip() != device_id:
        legacy_id = str(legacy_match.get("id") or "").strip()
        dependent_rows = _related_row_count(admin, legacy_id)
        logger.warning(
            "Preserving hardware-matched cabinet row %s for local device id %s (%s dependent rows); "
            "cabinet primary keys are never promoted automatically",
            legacy_id,
            device_id,
            dependent_rows,
        )
        return _refresh_legacy_row(admin, legacy_match, payload)

    admin.table("cabinet").upsert(payload, on_conflict="id").execute()
    refreshed = _fetch_first_match(admin, (("id", device_id), ("cabinet_id", device_id), ("device_id", device_id)))
    if refreshed:
        return refreshed

    raise RuntimeError(f"Unable to ensure cabinet row for device_id={device_id}")


def auto_register_cabinet() -> Dict[str, Any]:
    result = {
        'success': False,
        'device_id': '',
        'mac': '',
        'status': 'unknown',
        'error': None
    }

    try:
        identity = load_device_identity()
        device_id = identity['device_id']
        mac_address = identity.get('mac_address', '')
        result['mac'] = mac_address
        result['device_id'] = device_id
        os.environ['AA_DEVICE_ID'] = device_id

        logger.info("Cabinet MAC address: %s", mac_address or '<unavailable>')

        try:
            from backend.services.cabinet_api_client import post_cabinet_action

            response = post_cabinet_action("status", timeout=15)
            row = response.get("cabinet") or {}
            result['success'] = True
            result['status'] = row.get('status', 'unknown')
            logger.info("Scoped cabinet credential verified for device: %s", device_id)
        except Exception as e:
            error_msg = str(e)
            logger.warning("Cabinet credential verification failed (non-fatal): %s", error_msg)
            result['error'] = error_msg
            result['status'] = 'check_failed'

        return result

    except Exception as e:
        logger.error("Cabinet registration failed unexpectedly: %s", e)
        result['error'] = str(e)
        return result


async def register_cabinet_async() -> Dict[str, Any]:
    import asyncio
    return await asyncio.to_thread(auto_register_cabinet)
