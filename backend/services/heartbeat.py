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
from backend.services.cabinet_registration import load_device_id

logger = logging.getLogger(__name__)

# Heartbeat interval in seconds
HEARTBEAT_INTERVAL = 30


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


async def send_heartbeat() -> bool:
    """
    Send a single heartbeat to Supabase by updating devices.last_seen.
    
    Returns:
        True if successful, False otherwise.
    """
    try:
        device_id = load_device_id()
        if not device_id:
            logger.warning("No device_id available for heartbeat")
            return False
        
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
            "mac_address": os.getenv("DEVICE_SERIAL", "unknown"),
        }
        try:
            usage = shutil.disk_usage(get_drive_root(context="heartbeat"))
            disk_usage = round((usage.used / usage.total) * 100, 2)
            payload["disk_usage"] = disk_usage
        except Exception:
            disk_usage = None
        version = os.getenv("AA_VERSION")
        if version:
            payload["version"] = version

        data = {
            "cabinet_id": device_id,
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
                'status': 'online',
                'ip_address': '127.0.0.1'
            }).eq('cabinet_id', device_id).execute()
        except Exception:
            try:
                admin.table('cabinet').update({
                    'last_seen_at': heartbeat_time,
                    'status': 'online',
                    'ip_address': '127.0.0.1'
                }).eq('cabinet_id', device_id).execute()
            except Exception:
                pass
        
        logger.debug(f"Heartbeat sent for device {device_id}")
        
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


