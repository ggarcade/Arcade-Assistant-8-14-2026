"""Periodic cabinet heartbeat through the scoped Supabase Edge API."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

from backend.constants.drive_root import get_drive_root
from backend.services.cabinet_api_client import post_cabinet_action
from backend.services.cabinet_registration import load_device_identity
from backend.services.network_identity import get_cabinet_ip

logger = logging.getLogger(__name__)
HEARTBEAT_INTERVAL = 30


def _ensure_local_ai_activated(device_id: str) -> None:
    """Write or verify the local AI marker using only the scoped device token."""
    try:
        root = Path(os.environ["AA_DRIVE_ROOT"])
        activation_dir = root / "local-ai" / "activation"
        activation_file = activation_dir / ".activated"
        if not (root / "local-ai").exists():
            return
        secret = os.getenv("AA_DEVICE_TOKEN", "").strip()
        if not secret:
            logger.warning("Cannot activate local AI: AA_DEVICE_TOKEN is unavailable")
            return
        if activation_file.exists():
            try:
                existing = json.loads(activation_file.read_text(encoding="utf-8"))
                message = f"{existing.get('cabinet_id', '')}|{existing.get('activated_at', '')}"
                expected = hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()
                if hmac.compare_digest(expected, str(existing.get("signature") or "")):
                    return
            except Exception:
                pass
            logger.warning("Replacing invalid local AI activation marker")
        activated_at = datetime.now(timezone.utc).isoformat()
        message = f"{device_id}|{activated_at}"
        token = {
            "cabinet_id": device_id,
            "activated_at": activated_at,
            "signature": hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest(),
        }
        activation_dir.mkdir(parents=True, exist_ok=True)
        temporary = activation_file.with_suffix(".tmp")
        temporary.write_text(json.dumps(token, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, activation_file)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Local AI activation check failed: %s", exc)


async def _build_panel_summary() -> dict:
    return {
        "overall_status": "unknown",
        "source": "heartbeat_transport",
        "detail": "Panel readiness is evaluated by the cabinet overview endpoint.",
    }


async def send_heartbeat() -> bool:
    try:
        identity = load_device_identity()
        device_id = identity.get("device_id", "")
        if not device_id:
            raise RuntimeError("cabinet identity is unavailable")
        try:
            import psutil

            cpu = psutil.cpu_percent()
            ram = psutil.virtual_memory().percent
        except ImportError:
            cpu = 0.0
            ram = 0.0
        cabinet_ip = get_cabinet_ip()
        payload = {
            "cpu_usage": cpu,
            "memory_usage": ram,
            "mac_address": identity.get("mac_address", "") or "unknown",
            "ip_address": cabinet_ip,
            "panel_summary": await _build_panel_summary(),
        }
        data = {
            "status": "online",
            "cpu_usage": cpu,
            "memory_usage": ram,
            "payload": payload,
            "ip_address": cabinet_ip,
            "hostname": identity.get("device_name", ""),
        }
        try:
            usage = shutil.disk_usage(get_drive_root(context="heartbeat"))
            data["disk_usage"] = round((usage.used / usage.total) * 100, 2)
        except Exception:
            pass
        version = os.getenv("AA_VERSION", "").strip()
        if version:
            data["version"] = version
        build_id = os.getenv("AA_BUILD_ID") or os.getenv("GIT_COMMIT") or os.getenv("AA_GIT_COMMIT")
        if build_id:
            payload["build_id"] = build_id

        await asyncio.to_thread(post_cabinet_action, "heartbeat", data)
        _ensure_local_ai_activated(device_id)
        logger.debug("Scoped heartbeat sent for %s", device_id)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Heartbeat failed: %s", exc)
        return False


async def send_heartbeat_loop() -> None:
    logger.info("Starting heartbeat loop (interval: %ss)", HEARTBEAT_INTERVAL)
    while True:
        try:
            await send_heartbeat()
        except Exception as exc:  # pragma: no cover
            logger.warning("Heartbeat loop error: %s", exc)
        await asyncio.sleep(HEARTBEAT_INTERVAL)


def start_heartbeat_task() -> asyncio.Task:
    return asyncio.create_task(send_heartbeat_loop())
