"""
Runtime state helpers.

Tracks current frontend/mode/game for marquee and AI helpers.
Read-only callers should use load_runtime_state; writers should use update_runtime_state.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

RUNTIME_STATE_GAME_FRESHNESS_SECONDS = 24 * 60 * 60

DEFAULT_STATE = {
    "version": 1,
    "frontend": "unknown",   # launchbox | retrofe | unknown
    "mode": "idle",          # in_game | idle | browse
    "system_id": None,
    "game_title": None,
    "game_id": None,
    "player": None,
    "elapsed_seconds": None,
    "last_updated": None,
}


def _drive_root() -> Path:
    from backend.constants.drive_root import get_drive_root
    return get_drive_root(allow_cwd_fallback=True) / "Arcade Assistant"


def _state_path(drive_root: Path) -> Path:
    return drive_root / ".aa" / "state" / "runtime_state.json"


def load_runtime_state(drive_root: Path | None = None) -> Dict[str, Any]:
    drive_root = drive_root or _drive_root()
    path = _state_path(drive_root)
    try:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        # Fall through to default on parse errors
        pass
    return dict(DEFAULT_STATE, last_updated=datetime.now(timezone.utc).isoformat())


def save_runtime_state(state: Dict[str, Any], drive_root: Path | None = None) -> None:
    drive_root = drive_root or _drive_root()
    path = _state_path(drive_root)
    path.parent.mkdir(parents=True, exist_ok=True)

    state = dict(state)
    state["last_updated"] = datetime.now(timezone.utc).isoformat()

    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(path)


def update_runtime_state(partial: Dict[str, Any], drive_root: Path | None = None) -> Dict[str, Any]:
    drive_root = drive_root or _drive_root()
    current = load_runtime_state(drive_root)
    current.update({k: v for k, v in partial.items()})
    save_runtime_state(current, drive_root)
    return current


def _runtime_state_timestamp_is_fresh(last_updated: Any, now: datetime) -> bool:
    if not last_updated:
        return False
    try:
        updated = datetime.fromisoformat(str(last_updated).replace("Z", "+00:00"))
    except ValueError:
        return False
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    # WHY(RUNTIME-1 R3): mirror the frontend's 24h gate; long marathon sessions are valid,
    # but orphaned runtime_state.json files must not seed Dewey's live-game truth.
    return (now - updated).total_seconds() <= RUNTIME_STATE_GAME_FRESHNESS_SECONDS


def get_fresh_runtime_game(drive_root: Path | str | None, now: Optional[datetime] = None) -> Optional[Dict[str, str]]:
    """Return current runtime game truth from explicit contract fields only."""
    if drive_root is None or not str(drive_root).strip():
        # WHY(RUNTIME-1 R3): using the service fallback can recreate the April "Magical Beat" orphan state.
        return None

    runtime_state = load_runtime_state(Path(drive_root))
    if runtime_state.get("mode") != "in_game":
        return None

    title = str(runtime_state.get("game_title") or "").strip()
    if not title:
        return None

    current_time = now or datetime.now(timezone.utc)
    if not _runtime_state_timestamp_is_fresh(runtime_state.get("last_updated"), current_time):
        return None

    return {
        "title": title,
        "platform": str(runtime_state.get("system_id") or "").strip(),
    }
