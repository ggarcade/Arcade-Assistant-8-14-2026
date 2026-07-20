"""Shared helpers for controller routers.

Extracted from the monolithic controller.py during Phase 2 (Persona Split)
to be imported by chuck_hardware.py, wizard_mapping.py, and the slim controller.py.
"""

import asyncio
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import HTTPException, Request

from .chuck.input_detector import InputEvent
from .chuck_constitution import (
    ChuckCapabilityFault,
    reject_voice_write as _constitution_reject_voice_write,
)

logger = logging.getLogger(__name__)

_TEACH_EVENT_LOG_RELATIVE = Path("state") / "controller" / "teach_events.jsonl"


# ---------------------------------------------------------------------------
# Request-header helpers
# ---------------------------------------------------------------------------

def ensure_writes_allowed(request: Request) -> None:
    """Block writes when startup marked drive root invalid."""
    if not getattr(request.app.state, "writes_allowed", True):
        reason = getattr(
            request.app.state,
            "write_block_reason",
            "AA_DRIVE_ROOT is not set; writes are disabled until it is configured.",
        )
        raise HTTPException(status_code=503, detail=reason)


def reject_voice_write(request: Request, action: str) -> None:
    """Reject a mutation route when the turn originates from voice mode.

    Single source of truth for the Chuck voice-write guard, shared by
    controller.py and chuck.py (replacing the two duplicated local copies).
    The turn mode is read from the ``x-turn-mode`` request header; an absent
    header resolves to ``chat`` (fail-open by design — the browser tags the
    mode via buildStandardHeaders; non-browser callers are out of scope. See
    docs/audits/panels/controller-chuck-v1-verification.md). The voice rule
    itself lives in chuck_constitution.reject_voice_write so the write policy
    stays in one auditable place instead of being duplicated per router.
    """
    try:
        _constitution_reject_voice_write(request.headers.get("x-turn-mode"), action)
    except ChuckCapabilityFault as fault:
        raise HTTPException(status_code=fault.status_code, detail=fault.message) from fault


def require_device_id(request: Request) -> str:
    device_id = request.headers.get("x-device-id")
    if not device_id:
        raise HTTPException(status_code=400, detail="Missing x-device-id header.")
    return device_id


def ensure_controller_panel(panel: Optional[str]) -> None:
    if not panel:
        raise HTTPException(status_code=400, detail="Missing x-panel header.")
    if panel.lower() != "controller":
        raise HTTPException(
            status_code=403,
            detail="x-panel must be 'controller' for controller board routes.",
        )


def wizard_session_key(request: Request) -> str:
    return (
        request.headers.get("x-session-id")
        or request.headers.get("x-device-id")
        or request.headers.get("x-client-id")
        or "default"
    )


# ---------------------------------------------------------------------------
# Control-type helpers
# ---------------------------------------------------------------------------

def default_control_type(control_key: str) -> str:
    if ".button" in control_key or control_key.endswith(("coin", "start")):
        return "button"
    return "joystick"


def get_next_step(state: Dict[str, Any]) -> Optional[str]:
    for control in state.get("sequence", []):
        if control not in state.get("captures", {}):
            return control
    return None


# ---------------------------------------------------------------------------
# Logging / Audit
# ---------------------------------------------------------------------------

async def log_controller_change(
    request: Request,
    drive_root: Path,
    action: str,
    details: Dict[str, Any],
    backup_path: Optional[Path] = None,
) -> None:
    """Log Controller Chuck changes to changes.jsonl"""
    log_file = drive_root / ".aa" / "logs" / "changes.jsonl"

    def _do_log():
        log_file.parent.mkdir(parents=True, exist_ok=True)

        device = request.headers.get('x-device-id', 'unknown') if hasattr(request, 'headers') else 'unknown'
        panel = request.headers.get('x-panel', 'controller') if hasattr(request, 'headers') else 'controller'

        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "scope": "controller",
            "action": action,
            "details": details,
            "backup_path": str(backup_path) if backup_path else None,
            "device": device,
            "panel": panel,
        }

        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(log_entry) + "\n")

    await asyncio.to_thread(_do_log)


def teach_event_log_path(drive_root: Path) -> Path:
    path = (drive_root / _TEACH_EVENT_LOG_RELATIVE).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


async def record_teach_event(drive_root: Path, event: InputEvent) -> None:
    """Append detected events so Teach Wizard can render real data."""
    try:
        payload = serialize_input_event(event)
        payload["raw_timestamp"] = event.timestamp

        def _do_record():
            with open(teach_event_log_path(drive_root), "a", encoding="utf-8") as handle:
                handle.write(json.dumps(payload) + "\n")

        await asyncio.to_thread(_do_record)
    except Exception:  # pragma: no cover - best-effort logging only
        logger.warning("Failed to persist teach event", exc_info=True)


# ---------------------------------------------------------------------------
# Event serialization
# ---------------------------------------------------------------------------

def serialize_input_event(event: InputEvent) -> Dict[str, Any]:
    """Serialize an InputEvent to a dictionary."""
    from pydantic import BaseModel

    class InputDetectionEvent(BaseModel):
        timestamp: float
        keycode: str
        pin: int
        control_key: str
        player: int
        control_type: str
        source_id: str = ""
        input_mode: str = "keyboard"
        device_id: int = 1
        raw_input: Optional[Dict[str, Any]] = None
        device_identity: Optional[Dict[str, Any]] = None
        expected_source: Optional[Dict[str, Any]] = None
        source_matches_cabinet: Optional[bool] = None
        source_warning: Optional[str] = None

    payload = InputDetectionEvent(
        timestamp=event.timestamp,
        keycode=event.keycode,
        pin=event.pin,
        control_key=event.control_key,
        player=event.player,
        control_type=event.control_type,
        source_id=event.source_id,
        input_mode=getattr(event, "input_mode", "keyboard"),
        device_id=getattr(event, "device_id", 1),
        raw_input=getattr(event, "raw_input", None),
        device_identity=getattr(event, "device_identity", None),
        expected_source=getattr(event, "expected_source", None),
        source_matches_cabinet=getattr(event, "source_matches_cabinet", None),
        source_warning=getattr(event, "source_warning", None),
    )
    data = payload.dict()
    raw_input = data.get("raw_input") or {}
    for field in ("button", "axis", "axis_direction", "trigger", "dpad", "joystick_index"):
        if field in raw_input:
            data[field] = raw_input[field]
    return data


def mapping_entry_from_event(
    event: InputEvent,
    existing: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    label = (existing or {}).get("label") or event.control_key.replace(".", " ").title()
    mapping_type = "joystick" if event.control_type == "joystick" else "button"
    entry = {
        "pin": event.pin,
        "type": mapping_type,
        "label": label,
    }
    if getattr(event, "raw_input", None):
        entry["raw_input"] = event.raw_input
    if getattr(event, "device_identity", None):
        entry["device_identity"] = event.device_identity
    if getattr(event, "expected_source", None):
        entry["expected_source"] = event.expected_source
    entry["source_matches_cabinet"] = getattr(event, "source_matches_cabinet", None)
    if getattr(event, "source_warning", None):
        entry["source_warning"] = event.source_warning
    entry["keycode"] = event.keycode
    entry["input_mode"] = getattr(event, "input_mode", "keyboard")
    entry["device_id"] = getattr(event, "device_id", 1)
    entry["learned"] = True
    entry["timestamp"] = event.timestamp
    return entry
