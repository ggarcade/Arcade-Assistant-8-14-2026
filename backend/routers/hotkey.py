"""
Hotkey Router
WebSocket endpoint for broadcasting the configured summon key to frontend
"""

import os
import json
import time
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Any, List
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from backend.services.hotkey_manager import get_hotkey_manager
from backend.services.activity_guard import overlay_allowed_now
import structlog

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/hotkey", tags=["hotkey"])

# Active WebSocket connections
active_connections: List[WebSocket] = []
_last_overlay_boot_ms = 0
_hotkey_event_count = 0
_last_hotkey_event_at = ""
_last_overlay_boot_note = ""
_last_overlay_boot_at = ""
_last_overlay_boot_success = False
_last_block_reason = ""


def _guard_enabled() -> bool:
    """Whether to enforce activity guard before broadcasting hotkey events."""
    return os.getenv("HOTKEY_ENFORCE_ACTIVITY_GUARD", "false").lower() in {"1", "true", "yes"}


def _ensure_dewey_overlay_sidecar() -> tuple[bool, str]:
    """Best-effort overlay bootstrap when Electron HUD is not running."""
    global _last_overlay_boot_ms

    enabled = os.getenv("AA_HOTKEY_BOOT_DEWEY_OVERLAY", "true").lower() in {"1", "true", "yes"}
    if not enabled:
        return False, "disabled by AA_HOTKEY_BOOT_DEWEY_OVERLAY"

    if os.name != "nt":
        return False, "unsupported on non-Windows host"

    now = int(time.time() * 1000)
    if now - _last_overlay_boot_ms < 3000:
        return False, "boot throttled"
    _last_overlay_boot_ms = now

    repo_root = Path(__file__).resolve().parents[2]
    overlay_entry = repo_root / "frontend" / "electron" / "main.cjs"
    if not overlay_entry.exists():
        return False, f"overlay entry missing: {overlay_entry}"

    candidates = [
        [str(repo_root / "frontend" / "node_modules" / ".bin" / "electron.cmd"), str(overlay_entry)],
        ["electron", str(overlay_entry)],
    ]

    create_new_process_group = 0x00000200
    detached_process = 0x00000008
    last_error = None

    for cmd in candidates:
        exe = cmd[0]
        if exe.lower().endswith("electron.cmd") and not Path(exe).exists():
            continue
        try:
            subprocess.Popen(
                cmd,
                cwd=str(repo_root),
                creationflags=create_new_process_group | detached_process,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True, f"started via: {exe}"
        except Exception as exc:
            last_error = exc
            logger.warning("hotkey_overlay_candidate_failed", executable=exe, error=str(exc))

    return False, f"failed to start overlay: {last_error}"


@router.websocket("/ws")
async def hotkey_websocket(websocket: WebSocket) -> None:
    """Stream hotkey events to connected clients."""
    await websocket.accept()
    active_connections.append(websocket)
    logger.info("hotkey_ws_connected", total_clients=len(active_connections))

    try:
        # Keep connection alive
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        try:
            active_connections.remove(websocket)
        except ValueError:
            pass
        logger.info("hotkey_ws_disconnected", total_clients=len(active_connections))


def _prune_connections(dead_connections: list[WebSocket]) -> int:
    """Remove known-dead WebSocket connections from the active connection list."""
    removed = 0
    for dead_connection in dead_connections:
        try:
            active_connections.remove(dead_connection)
            removed += 1
        except ValueError:
            pass
    return removed


async def _send_to_connections(payload: str) -> int:
    """Send a payload to active clients and prune any sockets that fail."""
    dead_connections: list[WebSocket] = []
    for connection in list(active_connections):
        try:
            await connection.send_text(payload)
        except Exception as exc:
            logger.warning("hotkey_ws_send_failed", error=str(exc))
            dead_connections.append(connection)

    removed = _prune_connections(dead_connections)
    if removed:
        logger.info("hotkey_ws_pruned_dead", removed=removed, remaining=len(active_connections))
    return removed


async def _emit_hotkey_event(apply_activity_guard: bool) -> bool:
    """Emit a hotkey event to all WS clients. Returns True if broadcast occurred."""
    global _hotkey_event_count, _last_hotkey_event_at
    global _last_overlay_boot_note, _last_overlay_boot_at, _last_overlay_boot_success
    global _last_block_reason

    manager = get_hotkey_manager()

    if apply_activity_guard:
        try:
            if not overlay_allowed_now():
                _last_block_reason = "overlay_suppressed_by_activity_guard"
                logger.info("hotkey_overlay_suppressed", reason=_last_block_reason)
                return False
        except Exception as exc:
            _last_block_reason = f"activity_guard_error:{exc}"
            logger.warning("hotkey_activity_guard_failed", error=str(exc))
            return False

    _last_block_reason = ""

    should_boot_overlay = len(active_connections) == 0
    if should_boot_overlay:
        booted, boot_note = _ensure_dewey_overlay_sidecar()
    else:
        booted, boot_note = False, "overlay already connected"
    _last_overlay_boot_success = bool(booted)
    _last_overlay_boot_note = boot_note
    _last_overlay_boot_at = datetime.utcnow().isoformat()
    if booted:
        logger.info("hotkey_overlay_bootstrap", note=boot_note)

    _hotkey_event_count += 1
    _last_hotkey_event_at = datetime.utcnow().isoformat()

    event = json.dumps({
        "type": "hotkey_pressed",
        "key": manager.hotkey.upper(),
        "timestamp": datetime.utcnow().isoformat()
    })

    logger.info("hotkey_ws_broadcasting", total_clients=len(active_connections))
    await _send_to_connections(event)

    return True


async def broadcast_hotkey_event() -> None:
    """Send hotkey event to all WebSocket clients."""
    await _emit_hotkey_event(apply_activity_guard=_guard_enabled())


@router.get("/health")
async def hotkey_health() -> dict[str, Any]:
    """Health check endpoint with normalized keys."""
    manager = get_hotkey_manager()
    is_enabled = manager.is_active
    return {
        "enabled": is_enabled,
        "key": (manager.hotkey or "").upper(),
        "ws_clients": len(active_connections),
        "event_count": _hotkey_event_count,
        "last_event_at": _last_hotkey_event_at,
        "last_overlay_boot_success": _last_overlay_boot_success,
        "last_overlay_boot_note": _last_overlay_boot_note,
        "last_overlay_boot_at": _last_overlay_boot_at,
        "activity_guard_enabled": _guard_enabled(),
        "last_block_reason": _last_block_reason,
        # Back-compat fields
        "service": "hotkey",
        "status": "active" if manager.is_active else "inactive",
        "feature_enabled": is_enabled,
    }


@router.post("/trigger")
async def trigger_hotkey_event() -> dict[str, Any]:
    """Manual diagnostic trigger for the hotkey chain (no keyboard press required)."""
    broadcasted = await _emit_hotkey_event(apply_activity_guard=False)
    health = await hotkey_health()
    health["trigger_broadcasted"] = broadcasted
    return health


@router.get("/prune")
async def prune_dead_connections() -> dict[str, int]:
    """Remove any dead WebSocket connections from the active list."""
    initial_count = len(active_connections)
    removed = await _send_to_connections('{"type":"ping"}')
    if removed:
        logger.info("hotkey_ws_manual_prune", removed=removed, remaining=len(active_connections))
    return {
        "initial": initial_count,
        "pruned": removed,
        "remaining": len(active_connections),
    }


@router.post("/bootstrap-overlay")
async def bootstrap_overlay() -> dict[str, Any]:
    """Manual diagnostic overlay bootstrap."""
    booted, note = _ensure_dewey_overlay_sidecar()
    return {
        "ok": True,
        "booted": booted,
        "note": note,
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.on_event("startup")
async def startup_event() -> None:
    """Start hotkey detection on backend startup."""
    if os.getenv("V2_HOTKEY_LAUNCHER", "false").lower() == "true":
        try:
            manager = get_hotkey_manager()
            manager.register_callback(broadcast_hotkey_event)
            await manager.start()
            logger.info("hotkey_service_started")
        except Exception as exc:
            logger.error("hotkey_service_start_failed", error=str(exc))
            logger.error("hotkey_service_admin_required")
    else:
        logger.info("hotkey_service_disabled", reason="V2_HOTKEY_LAUNCHER=false")


@router.on_event("shutdown")
async def shutdown_event() -> None:
    """Stop hotkey detection on backend shutdown."""
    if os.getenv("V2_HOTKEY_LAUNCHER", "false").lower() == "true":
        manager = get_hotkey_manager()
        manager.stop()
        logger.info("hotkey_service_stopped")
