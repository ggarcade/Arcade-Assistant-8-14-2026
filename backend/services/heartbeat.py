"""
Cabinet heartbeat service for Supabase fleet management.

Sends periodic heartbeats to Supabase every 30 seconds to indicate
the cabinet is online and healthy.

All operations are best-effort and non-blocking.
"""

import asyncio
import hashlib
import hmac
import json
import logging
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from backend.constants.drive_root import get_drive_root
from backend.services.cabinet_registration import ensure_cabinet_row, load_device_identity
from backend.services.network_identity import get_cabinet_ip

logger = logging.getLogger(__name__)

# Heartbeat interval in seconds
HEARTBEAT_INTERVAL = 30

# --- Cabinet row cache ---
# ensure_cabinet_row makes multiple Supabase round trips. When it fails
# (e.g. legacy row with dependent rows that can't be promoted), retrying
# every 30 seconds floods the log and can starve the async event loop.
# Cache the result after the first success. After MAX_CABINET_FAILURES
# consecutive failures, suppress retries for CABINET_BACKOFF_SECONDS.
_cached_cabinet_id: Optional[str] = None
_cabinet_failures: int = 0
_cabinet_suppressed_until: float = 0.0
MAX_CABINET_FAILURES = 3
CABINET_BACKOFF_SECONDS = 900  # 15 minutes


def _ensure_local_ai_activated(device_id: str) -> None:
    """
    Check if local AI has been activated for this cabinet.
    If not, write a signed activation token after successful heartbeat.

    This is the cloud-gated anti-piracy mechanism:
    - Local AI ships on every drive but stays inert
    - First successful heartbeat writes the activation token
    - Token never expires (one-time-forever activation)
    - Cloned drives without registration = no .activated file = AI stays inert
    """
    try:
        drive_root = os.getenv("AA_DRIVE_ROOT", os.getcwd())
        activation_dir = Path(drive_root) / "local-ai" / "activation"
        activation_file = activation_dir / ".activated"

        # Skip if already activated
        if activation_file.exists():
            return

        # Skip if local-ai directory doesn't exist (no Ollama installed)
        if not (Path(drive_root) / "local-ai").exists():
            return

        # Generate activation token
        activated_at = datetime.now(timezone.utc).isoformat()

        # Sign with HMAC-SHA256 using Supabase service role key as secret
        # This prevents someone from creating a fake .activated file
        secret = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
        if not secret:
            logger.warning("Cannot activate local AI: SUPABASE_SERVICE_ROLE_KEY not set")
            return

        message = f"{device_id}|{activated_at}"
        signature = hmac.new(
            secret.encode('utf-8'),
            message.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()

        token = {
            "cabinet_id": device_id,
            "activated_at": activated_at,
            "signature": signature
        }

        # Ensure activation directory exists
        activation_dir.mkdir(parents=True, exist_ok=True)

        # Write token atomically
        temp_file = activation_file.with_suffix('.tmp')
        temp_file.write_text(json.dumps(token, indent=2), encoding='utf-8')
        temp_file.replace(activation_file)

        logger.info(f"Local AI activated for cabinet {device_id}")

    except Exception as e:
        # Activation failure is non-critical — log and continue
        logger.warning(f"Local AI activation check failed: {e}")


async def _build_panel_summary() -> dict:
    try:
        from backend.services.cabinet_overview_service import CabinetOverviewService

        overview = await CabinetOverviewService().build(get_drive_root(context="heartbeat_panel_summary"))
        validation = overview.get("validation_summary") or {}
        return {
            "overall_status": overview.get("overall_status") or overview.get("status") or "unknown",
            "counts": validation.get("counts") or {},
            "physical_validation_unknown_panels": validation.get("physical_validation_unknown_panels") or [],
        }
    except Exception as exc:
        logger.debug("Panel summary unavailable for heartbeat: %s", exc)
        return {
            "overall_status": "unknown",
            "error": str(exc),
        }


def _get_cached_cabinet_id(identity: dict) -> Optional[str]:
    """Return cached cabinet id, or attempt to resolve it.

    After MAX_CABINET_FAILURES consecutive failures, stops retrying for
    CABINET_BACKOFF_SECONDS and returns None so the caller can fall back
    to the local device_id.
    """
    global _cached_cabinet_id, _cabinet_failures, _cabinet_suppressed_until
    import time

    # Already resolved — return immediately
    if _cached_cabinet_id:
        return _cached_cabinet_id

    # Too many failures — back off
    now = time.time()
    if _cabinet_failures >= MAX_CABINET_FAILURES:
        if now < _cabinet_suppressed_until:
            return None  # still in backoff window
        # Backoff expired — allow one retry
        logger.info("Cabinet row backoff expired, retrying ensure_cabinet_row")

    device_id = identity.get("device_id", "")

    try:
        cabinet_row = ensure_cabinet_row(identity)
        resolved = str(
            cabinet_row.get("id") or cabinet_row.get("cabinet_id") or device_id
        ).strip()
        _cached_cabinet_id = resolved or device_id
        _cabinet_failures = 0  # reset on success
        return _cached_cabinet_id
    except Exception as exc:
        _cabinet_failures += 1
        if _cabinet_failures == 1:
            # Log full detail on first failure
            logger.warning("ensure_cabinet_row failed: %s", exc)
        if _cabinet_failures >= MAX_CABINET_FAILURES:
            _cabinet_suppressed_until = now + CABINET_BACKOFF_SECONDS
            logger.warning(
                "ensure_cabinet_row failed %d times in a row. "
                "Suppressing retries for %d minutes. Heartbeats will use local device_id.",
                _cabinet_failures,
                CABINET_BACKOFF_SECONDS // 60,
            )
        return None


async def send_heartbeat() -> bool:
    """
    Send a single heartbeat to Supabase by updating devices.last_seen.

    Returns:
        True if successful, False otherwise.
    """
    try:
        identity = load_device_identity()
        device_id = identity.get("device_id", "")
        if not device_id:
            logger.warning("No device_id available for heartbeat")
            return False

        # Use cached cabinet id to avoid repeated Supabase round trips.
        # Falls back to local device_id so heartbeats still go out even
        # when cabinet row resolution is suppressed.
        remote_cabinet_id = _get_cached_cabinet_id(identity)
        if not remote_cabinet_id:
            remote_cabinet_id = device_id

        from backend.services.supabase_client import get_client
        sb = get_client()

        try:
            import psutil
            cpu = psutil.cpu_percent()
            ram = psutil.virtual_memory().percent
        except ImportError:
            cpu = 0.0
            ram = 0.0

        heartbeat_time = datetime.now(timezone.utc).isoformat()
        payload = {
            "cpu_usage": cpu,
            "memory_usage": ram,
            "mac_address": identity.get("mac_address", "") or "unknown",
        }
        if remote_cabinet_id != device_id:
            payload["local_device_id"] = device_id
        cabinet_ip = get_cabinet_ip()
        payload["ip_address"] = cabinet_ip
        try:
            usage = shutil.disk_usage(get_drive_root(context="heartbeat"))
            disk_usage = round((usage.used / usage.total) * 100, 2)
            payload["disk_usage"] = disk_usage
        except Exception:
            disk_usage = None
        version = os.getenv("AA_VERSION")
        build_id = os.getenv("AA_BUILD_ID") or os.getenv("GIT_COMMIT") or os.getenv("AA_GIT_COMMIT")
        if version:
            payload["version"] = version
        if build_id:
            payload["build_id"] = build_id
        payload["panel_summary"] = await _build_panel_summary()

        data = {
            "cabinet_id": remote_cabinet_id,
            "observed_at": heartbeat_time,
            "status": "online",
            "cpu_usage": cpu,
            "memory_usage": ram,
            "payload": payload,
        }
        if disk_usage is not None:
            data["disk_usage"] = disk_usage
        if version:
            data["version"] = version

        admin = sb._get_client(admin=True)
        admin.table('cabinet_heartbeat').insert(data).execute()

        try:
            admin.table('cabinet').update({
                'last_seen': heartbeat_time,
                'last_seen_at': heartbeat_time,
                'status': 'online',
                'ip_address': cabinet_ip
            }).eq('id', remote_cabinet_id).execute()
        except Exception:
            try:
                admin.table('cabinet').update({
                    'last_seen': heartbeat_time,
                    'last_seen_at': heartbeat_time,
                    'status': 'online',
                    'ip_address': cabinet_ip
                }).eq('cabinet_id', remote_cabinet_id).execute()
            except Exception:
                pass

        logger.debug("Heartbeat sent for device %s remote_cabinet_id=%s", device_id, remote_cabinet_id)

        # After successful heartbeat, ensure local AI is activated
        _ensure_local_ai_activated(device_id)

        return True

    except Exception as e:
        logger.warning(f"Heartbeat failed: {e}")
        return False


async def send_heartbeat_loop() -> None:
    """
    Send heartbeat to Supabase every 30 seconds.

    This coroutine runs indefinitely and should be started as a task
    during app lifespan startup.

    Errors are caught and logged but never propagate - the loop
    continues regardless of individual heartbeat failures.
    """
    logger.info(f"Starting heartbeat loop (interval: {HEARTBEAT_INTERVAL}s)")

    while True:
        try:
            await send_heartbeat()
        except Exception as e:
            logger.warning(f"Heartbeat loop error: {e}")

        await asyncio.sleep(HEARTBEAT_INTERVAL)


def start_heartbeat_task() -> asyncio.Task:
    """
    Create and return the heartbeat loop task.

    Call this from app lifespan startup to start the heartbeat service.

    Returns:
        The asyncio Task running the heartbeat loop.
    """
    return asyncio.create_task(send_heartbeat_loop())
