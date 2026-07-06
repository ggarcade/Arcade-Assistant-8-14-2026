from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from backend.constants.drive_root import get_drive_root_or_none, get_project_root

logger = logging.getLogger(__name__)

DEFAULT_MAX_AGE_HOURS = 24
INDEX_PATH = get_project_root() / "backend" / "data" / "dewey_image_index.json"
SUMMARY_PATH = get_project_root() / "backend" / "data" / "dewey_image_index_summary.md"


def configured_max_age_hours() -> float:
    raw = os.getenv("DEWEY_IMAGE_INDEX_MAX_AGE_HOURS", str(DEFAULT_MAX_AGE_HOURS)).strip()
    try:
        return max(0.0, float(raw))
    except ValueError:
        return float(DEFAULT_MAX_AGE_HOURS)


def _parse_built_at(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def load_index_manifest(index_path: Path | str = INDEX_PATH) -> Optional[Dict[str, Any]]:
    path = Path(index_path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except Exception as exc:
        logger.warning("Dewey image index manifest could not be read: %s", exc)
        return None

    if not isinstance(payload, dict):
        return None
    manifest = payload.get("manifest")
    return manifest if isinstance(manifest, dict) else None


def _tree_mtime(root: Path) -> Optional[float]:
    if not root.exists():
        return None
    newest = root.stat().st_mtime
    for file_path in root.rglob("*"):
        try:
            newest = max(newest, file_path.stat().st_mtime)
        except OSError:
            continue
    return newest


def _scanned_root_drift(manifest: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    # WHY(DEWEY-7 R1): video snaps must rebuild the same way artwork does when files change.
    scanned_roots = manifest.get("scanned_roots")
    if not isinstance(scanned_roots, list):
        return None

    for root_info in scanned_roots:
        if not isinstance(root_info, dict):
            continue
        raw_path = root_info.get("path")
        if not raw_path:
            continue
        root = Path(str(raw_path))
        recorded_exists = bool(root_info.get("exists"))
        current_exists = root.exists()
        if current_exists != recorded_exists:
            return {
                "source_tree": root_info.get("source_tree"),
                "path": str(root),
                "recorded_exists": recorded_exists,
                "current_exists": current_exists,
            }
        recorded_mtime = root_info.get("mtime")
        current_mtime = _tree_mtime(root)
        if recorded_mtime is None or current_mtime is None:
            continue
        try:
            recorded_float = float(recorded_mtime)
        except (TypeError, ValueError):
            continue
        if current_mtime > recorded_float + 0.001:
            return {
                "source_tree": root_info.get("source_tree"),
                "path": str(root),
                "recorded_mtime": recorded_float,
                "current_mtime": current_mtime,
            }
    return None


def check_dewey_image_index_staleness(
    *,
    index_path: Path | str = INDEX_PATH,
    max_age_hours: Optional[float] = None,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    path = Path(index_path)
    max_age = configured_max_age_hours() if max_age_hours is None else max(0.0, float(max_age_hours))
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)
    current_time = current_time.astimezone(timezone.utc)

    if not path.exists():
        return {"stale": True, "reason": "missing", "age_hours": None, "path": str(path)}

    manifest = load_index_manifest(path)
    if not manifest:
        return {"stale": True, "reason": "missing_or_legacy_manifest", "age_hours": None, "path": str(path)}

    built_at = _parse_built_at(manifest.get("built_at"))
    if not built_at:
        return {"stale": True, "reason": "invalid_built_at", "age_hours": None, "path": str(path)}

    root_drift = _scanned_root_drift(manifest)
    if root_drift:
        return {
            "stale": True,
            "reason": "scanned_root_changed",
            "age_hours": None,
            "path": str(path),
            "root": root_drift,
        }

    age = current_time - built_at
    age_hours = age.total_seconds() / 3600
    if age > timedelta(hours=max_age):
        return {"stale": True, "reason": "older_than_threshold", "age_hours": age_hours, "path": str(path)}

    return {"stale": False, "reason": "fresh", "age_hours": age_hours, "path": str(path)}


def rebuild_dewey_image_index(
    *,
    index_path: Path | str = INDEX_PATH,
    summary_path: Path | str = SUMMARY_PATH,
    drive_root: Optional[Path | str] = None,
) -> Dict[str, Any]:
    from tools.build_dewey_image_index import write_index

    resolved_root = Path(drive_root) if drive_root is not None else get_drive_root_or_none()
    if resolved_root is None:
        raise RuntimeError("AA_DRIVE_ROOT is not configured; Dewey image index rebuild skipped")
    return write_index(drive_root=resolved_root, output_json=Path(index_path), output_summary=Path(summary_path))


def start_dewey_image_index_maintenance(
    app: Any = None,
    *,
    index_path: Path | str = INDEX_PATH,
    summary_path: Path | str = SUMMARY_PATH,
    max_age_hours: Optional[float] = None,
    rebuild_func: Callable[..., Dict[str, Any]] = rebuild_dewey_image_index,
    task_factory: Optional[Callable[[Callable[[], Dict[str, Any]]], Any]] = None,
) -> Dict[str, Any]:
    status = check_dewey_image_index_staleness(
        index_path=index_path,
        max_age_hours=max_age_hours,
    )
    if not status["stale"]:
        logger.info("Dewey image index fresh; rebuild skipped: %s", status)
        return {**status, "scheduled": False}

    logger.warning("Dewey image index stale; scheduling non-blocking rebuild: %s", status)

    def run_rebuild() -> Dict[str, Any]:
        try:
            payload = rebuild_func(index_path=Path(index_path), summary_path=Path(summary_path))
            entry_count = payload.get("manifest", {}).get("entry_count")
            logger.info("Dewey image index rebuild complete: entries=%s", entry_count)
            return payload
        except Exception as exc:
            logger.warning("Dewey image index rebuild failed: %s", exc, exc_info=True)
            raise

    if task_factory is not None:
        task = task_factory(run_rebuild)
    else:
        try:
            loop = asyncio.get_running_loop()
            task = loop.create_task(asyncio.to_thread(run_rebuild))
        except RuntimeError:
            task = threading.Thread(target=run_rebuild, name="dewey-image-index-rebuild", daemon=True)
            task.start()

    if app is not None:
        app.state.dewey_image_index_status = {**status, "scheduled": True}
        app.state.dewey_image_index_rebuild_task = task
    return {**status, "scheduled": True}
