import json
import logging
import os
from datetime import datetime
from pathlib import Path

from backend.constants.drive_root import get_drive_root

logger = logging.getLogger(__name__)


def _get_drive_root() -> Path:
    """Get the drive root from AA_DRIVE_ROOT environment variable (required).
    
    Golden Drive Contract: AA_DRIVE_ROOT must be set; no fallback to hardcoded A:\\.
    If not set, returns current working directory as last resort (for dev/testing).
    """
    return get_drive_root(allow_cwd_fallback=True, context="audit_log")


def _pause_log_path() -> Path:
    """Get pause event log path under .aa/logs/pause/ from drive root.
    
    Golden Drive Contract: All logs go under .aa/logs/ - no fallback to other paths.
    """
    drive_root = _get_drive_root()
    base = drive_root / ".aa" / "logs" / "pause"
    base.mkdir(parents=True, exist_ok=True)
    return base / "events.jsonl"


def _write_jsonl(path: Path, rec: dict) -> None:
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def append_pause_event(emulator: str, action: str, result: str, message: str = "") -> None:
    """Append a JSONL record for pause-related actions.

    Args:
        emulator: Name like 'retroarch', 'mame', or 'unknown'
        action: 'pause' | 'resume' | 'save' | 'load' | 'quit' | 'status' | 'preflight'
        result: 'ok' | 'error'
        message: Optional diagnostic message
    """
    rec = {
        "ts": datetime.utcnow().isoformat(),
        "emulator": emulator or "unknown",
        "action": action,
        "result": result,
        "msg": message or "",
    }
    path = _pause_log_path()
    try:
        _write_jsonl(path, rec)
    except Exception as exc:
        logger.error(
            "pause_audit_log_append_failed emulator=%s action=%s path=%s err=%s",
            emulator,
            action,
            path,
            exc,
        )


def _audit_log_path(drive_root: Path | None = None) -> Path:
    """General audit log path for config/state changes under .aa/logs/audit/.
    
    Golden Drive Contract: All logs go under .aa/logs/ - no fallback to other paths.
    """
    resolved_drive_root = Path(drive_root) if drive_root is not None else _get_drive_root()
    base = resolved_drive_root / ".aa" / "logs" / "audit"
    base.mkdir(parents=True, exist_ok=True)
    return base / "changes.jsonl"


def append(entry: dict) -> None:
    """Append a general JSONL record for audit logging.

    Args:
        entry: Dictionary with log data (scope, action, etc.)
    """
    try:
        append_strict(entry)
    except Exception as exc:
        logger.error("audit_log_append_failed action=%s err=%s", entry.get("action"), exc)


def append_strict(entry: dict, *, drive_root: Path | None = None) -> None:
    """Append a general audit record, raising if the JSONL write fails."""
    rec = {
        "ts": datetime.utcnow().isoformat(),
        **entry,
    }
    _write_jsonl(_audit_log_path(drive_root), rec)
