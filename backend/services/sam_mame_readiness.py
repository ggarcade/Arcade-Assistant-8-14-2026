"""MAME readiness summary for ScoreKeeper Sam.

Sam needs one deterministic view of MAME score readiness instead of explaining
watcher state, hi2txt, supported-game proof, and stale local data from separate
places. This payload is read-only and safe to inject into chat context.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional


def build_sam_mame_readiness(drive_root: Path, rom_name: Optional[str] = None) -> Dict[str, Any]:
    """Build a local-first MAME readiness payload for Sam."""
    from backend.services.hiscore_watcher import get_watcher
    from backend.services.mame_supported_games import (
        default_capture_status,
        load_mame_supported_games,
        normalize_rom_name,
    )
    from backend.services.mame_score_plugin import audit_mame_score_plugins

    drive_root = Path(drive_root)
    timestamp = datetime.now(timezone.utc).isoformat()

    try:
        watcher = get_watcher(str(drive_root))
        watcher_status = watcher.get_status()
        scores = watcher.get_scores_snapshot()
        hi2txt_path = Path(getattr(watcher, "hi2txt_path", drive_root / "LaunchBox" / "ThirdParty" / "hi2txt" / "hi2txt.exe"))
    except Exception as exc:
        return {
            "runtime": "mame",
            "status": "blocked",
            "summary": "MAME score readiness is blocked because the hiscore watcher is unavailable.",
            "timestamp": timestamp,
            "watcher": {"available": False, "error": str(exc)},
            "hi2txt": {"path": None, "exists": False},
            "watched_dirs": [],
            "matrix": {"available": False, "errors": []},
            "live": {"fresh": False, "synced_rom_count": 0, "synced_score_count": 0},
            "manual_fallback": True,
        }

    matrix = load_mame_supported_games()
    plugin_status = audit_mame_score_plugins(drive_root)
    matrix_by_rom = matrix.get("by_rom", {}) if isinstance(matrix, dict) else {}
    normalized_rom = normalize_rom_name(rom_name) if rom_name else None
    matrix_row = None
    requested_scores = []
    if normalized_rom:
        matrix_row = matrix_by_rom.get(normalized_rom) or default_capture_status(normalized_rom, rom_name)
        for candidate_rom, entries in scores.items():
            if normalize_rom_name(candidate_rom) == normalized_rom and isinstance(entries, list):
                requested_scores = entries
                break

    watched_dirs = watcher_status.get("dirs_watched", []) if isinstance(watcher_status, dict) else []
    synced_rom_count = len([entries for entries in scores.values() if isinstance(entries, list)])
    synced_score_count = sum(len(entries) for entries in scores.values() if isinstance(entries, list))
    hi2txt_exists = hi2txt_path.exists()
    matrix_errors = matrix.get("errors", []) if isinstance(matrix, dict) else []

    blockers = []
    warnings = []
    if not watcher_status.get("running"):
        warnings.append("Hiscore watcher is not currently running.")
    if not watched_dirs:
        warnings.append("No watched MAME hiscore directories exist under this drive root.")
    if not hi2txt_exists:
        warnings.append("hi2txt.exe is missing, so .hi parsing cannot run automatically.")
    if matrix_errors:
        warnings.append("The MAME supported-game matrix reported load errors.")
    if not plugin_status.get("all_ready"):
        warnings.append(
            "Arcade Assistant live-score plugin is not ready in every MAME installation."
        )

    requested = None
    if normalized_rom:
        requested = {
            "rom": normalized_rom,
            "score_count": len(requested_scores),
            "capture_status": matrix_row,
            "proven": bool(
                isinstance(matrix_row, dict)
                and matrix_row.get("v1_status") == "proven"
                and matrix_row.get("proof_date")
                and matrix_row.get("proof_method")
            ),
        }

    # Derive truthful counts from the capability map — SAM-4.
    all_rows = matrix.get("rows", []) if isinstance(matrix, dict) else []
    proven_count = sum(
        1 for r in all_rows
        if isinstance(r, dict)
        and r.get("v1_status") == "proven"
        and r.get("proof_date")
        and r.get("proof_method")
    )
    partial_count = sum(1 for r in all_rows if isinstance(r, dict) and r.get("v1_status") == "partial")
    unproven_count = sum(1 for r in all_rows if isinstance(r, dict) and r.get("v1_status") in {"unproven", "unsupported"})
    mapped_count = len(all_rows)
    if proven_count <= 0:
        warnings.append("No automatic MAME capture row has completed cabinet proof.")

    status = "ready"
    if blockers:
        status = "blocked"
    elif warnings:
        status = "degraded"

    lua_status = watcher_status.get("lua_watcher") or {}
    live_file = Path(
        lua_status.get("output_file")
        or drive_root / ".aa" / "state" / "scorekeeper" / "mame_live_score.json"
    )
    live_payload: Dict[str, Any] = {}
    live_age_seconds: Optional[float] = None
    live_score: Optional[int] = None
    if live_file.exists():
        try:
            live_payload = json.loads(live_file.read_text(encoding="utf-8"))
            live_score = int(live_payload.get("score"))
            raw_timestamp = str(live_payload.get("timestamp") or "").strip()
            if raw_timestamp:
                parsed_timestamp = datetime.fromisoformat(raw_timestamp.replace("Z", "+00:00"))
                if parsed_timestamp.tzinfo is None:
                    parsed_timestamp = parsed_timestamp.replace(tzinfo=timezone.utc)
                live_age_seconds = max(
                    0.0,
                    (datetime.now(timezone.utc) - parsed_timestamp).total_seconds(),
                )
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            live_payload = {}
            live_score = None

    lua_watcher_running = bool(lua_status.get("running"))
    live_fresh = bool(
        plugin_status.get("all_ready")
        and lua_watcher_running
        and live_score is not None
        and live_score > 0
        and live_age_seconds is not None
        and live_age_seconds <= 10
    )
    live_capture_status = (
        "not_installed"
        if not plugin_status.get("all_ready")
        else "watcher_offline"
        if not lua_watcher_running
        else "waiting_for_game"
        if not live_file.exists()
        else "live"
        if live_fresh
        else "stale_or_waiting"
    )

    if status == "blocked":
        summary = "MAME score capture is blocked; manual score entry remains available."
    elif proven_count > 0:
        summary = (
            f"manual score entry ready; automatic MAME capture proven for "
            f"{proven_count} of {mapped_count} mapped ROMs "
            f"({partial_count} partial, {unproven_count} unproven)"
        )
    else:
        summary = (
            f"manual score entry ready; automatic MAME capture unproven "
            f"({proven_count} proven, {partial_count} partial, "
            f"{unproven_count} unproven of {mapped_count} mapped ROMs)"
        )

    return {
        "runtime": "mame",
        "status": status,
        "summary": summary,
        "timestamp": timestamp,
        "blockers": blockers,
        "warnings": warnings,
        "watcher": {
            "available": True,
            "running": bool(watcher_status.get("running")),
            "poll_interval": watcher_status.get("poll_interval"),
            "output_file": watcher_status.get("output_file"),
            "games_tracked": watcher_status.get("games_tracked", []),
        },
        "hi2txt": {
            "path": str(hi2txt_path),
            "exists": hi2txt_exists,
        },
        "watched_dirs": watched_dirs,
        "missing_dirs": watcher_status.get("dirs_missing", []) if isinstance(watcher_status, dict) else [],
        "matrix": {
            "available": True,
            "source_of_truth": matrix.get("source_of_truth"),
            "game_count": len(matrix.get("rows", [])),
            "errors": matrix_errors,
            "requested": requested,
        },
        "live": {
            "status": live_capture_status,
            "fresh": live_fresh,
            "plugin_ready": bool(plugin_status.get("all_ready")),
            "watcher_running": lua_watcher_running,
            "output_file": str(live_file),
            "output_exists": live_file.exists(),
            "age_seconds": round(live_age_seconds, 1) if live_age_seconds is not None else None,
            "rom": live_payload.get("rom") if live_payload else None,
            "score": live_score if live_score is not None and live_score > 0 else None,
            "synced_rom_count": synced_rom_count,
            "synced_score_count": synced_score_count,
        },
        "plugin": plugin_status,
        "manual_fallback": True,
    }
