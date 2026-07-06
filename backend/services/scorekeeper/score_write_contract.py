"""ScoreKeeper scores.jsonl write contract helpers.

This module keeps the local score file as the source of truth while making the
write safety rules explicit and shared by manual submits, autosubmit, and MAME
score merges.
"""

from __future__ import annotations

import base64
import json
import shutil
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from backend.services.backup import create_backup
from backend.services.diffs import compute_diff, has_changes
from backend.services.policies import is_allowed_file


SCOREKEEPER_STATE_REL = ".aa/state/scorekeeper"
SCORES_TARGET_FILE = "state/scorekeeper/scores.jsonl"
DEFAULT_DEDUP_WINDOW_SECONDS = 10

_FILE_LOCKS_GUARD = threading.Lock()
_FILE_LOCKS: Dict[str, threading.RLock] = {}

SOURCE_ALIASES = {
    "scorekeeper_submit": "manual",
    "score_submit": "manual",
    "manual": "manual",
    "review": "review_approved",
    "review_approved": "review_approved",
    "game_autosubmit": "game_autosubmit",
    "autosubmit": "game_autosubmit",
    "hi2txt": "hi2txt",
    "mame_hiscore": "hi2txt",
    "legacy_parser": "hi2txt",
    "mame_lua": "lua_live",
    "arcade_assistant_scores": "lua_live",
    "lua_live": "lua_live",
    "lifecycle_vision": "lifecycle_vision",
    "vision": "lifecycle_vision",
    "mirror_restore": "mirror_restore",
}


@dataclass
class ScoreWriteContext:
    drive_root: Path
    manifest: Optional[Dict[str, Any]] = None
    backup_on_write: bool = True
    device: str = "unknown"
    panel: str = "unknown"
    trusted_context: Optional[str] = None

    def sanctioned_paths(self) -> List[str]:
        raw = (self.manifest or {}).get("sanctioned_paths")
        if isinstance(raw, list) and raw:
            return [str(item) for item in raw]
        return [".aa/state"]


def scorekeeper_dir(drive_root: Path) -> Path:
    return Path(drive_root) / SCOREKEEPER_STATE_REL


def scores_file_path(drive_root: Path) -> Path:
    return scorekeeper_dir(drive_root) / "scores.jsonl"


def scorekeeper_backup_root(drive_root: Path) -> Path:
    return Path(drive_root) / ".aa" / "backups" / "scorekeeper"


def _file_lock(path: Path) -> threading.RLock:
    key = str(path.resolve())
    with _FILE_LOCKS_GUARD:
        lock = _FILE_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _FILE_LOCKS[key] = lock
        return lock


def rel_str(path: Path, drive_root: Path) -> str:
    return str(path.relative_to(drive_root)).replace("\\", "/")


def list_scorekeeper_files(drive_root: Path) -> List[Path]:
    base_dir = scorekeeper_dir(drive_root)
    if not base_dir.exists():
        return []
    return [path for path in base_dir.rglob("*") if path.is_file()]


def bytes_to_text(data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("utf-8", errors="replace")


def create_scorekeeper_snapshot(drive_root: Path, reason: str = "apply") -> Path:
    """Capture current state/scorekeeper files into a restoreable JSON snapshot."""
    drive_root = Path(drive_root)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    snapshot_dir = scorekeeper_backup_root(drive_root) / timestamp
    snapshot_dir.mkdir(parents=True, exist_ok=True)

    files = []
    for file_path in list_scorekeeper_files(drive_root):
        data = file_path.read_bytes()
        stat = file_path.stat()
        files.append({
            "path": rel_str(file_path, drive_root),
            "encoding": "base64",
            "size": stat.st_size,
            "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
            "data": base64.b64encode(data).decode("ascii"),
        })

    snapshot = {
        "version": 1,
        "created_at": datetime.now().isoformat(),
        "reason": reason,
        "file_count": len(files),
        "files": files,
    }

    snapshot_path = snapshot_dir / "snapshot.json"
    snapshot_path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    return snapshot_path


def load_snapshot(snapshot_path: Path) -> Dict[str, Any]:
    with open(snapshot_path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def restore_scorekeeper_snapshot(
    drive_root: Path,
    snapshot_path: Path,
    manifest: Dict[str, Any],
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Restore files described in snapshot.json; returns diff metadata."""
    drive_root = Path(drive_root)
    snapshot = load_snapshot(snapshot_path)
    files = snapshot.get("files", [])
    manifest_paths = manifest.get("sanctioned_paths", [])

    existing_files = {rel_str(path, drive_root): path for path in list_scorekeeper_files(drive_root)}
    snapshot_files = {entry["path"]: entry for entry in files}

    file_diffs: List[Dict[str, Any]] = []
    has_any_change = False

    for rel_path, entry in snapshot_files.items():
        target_path = (drive_root / rel_path).resolve()
        if not is_allowed_file(target_path, drive_root, manifest_paths):
            raise PermissionError(f"Snapshot file outside sanctioned paths: {rel_path}")

        new_bytes = base64.b64decode(entry.get("data", "").encode("ascii"))
        current_bytes = target_path.read_bytes() if target_path.exists() else b""

        current_text = bytes_to_text(current_bytes)
        new_text = bytes_to_text(new_bytes)
        diff_text = compute_diff(current_text, new_text, rel_path)
        changed = has_changes(current_text, new_text)
        has_any_change = has_any_change or changed

        file_diffs.append({"path": rel_path, "diff": diff_text, "changed": changed})

        if not dry_run:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(new_bytes)

    removed_files = []
    for rel_path, existing_path in existing_files.items():
        if rel_path in snapshot_files:
            continue
        if not is_allowed_file(existing_path, drive_root, manifest_paths):
            continue

        current_bytes = existing_path.read_bytes()
        current_text = bytes_to_text(current_bytes)
        diff_text = compute_diff(current_text, "", rel_path)
        has_any_change = has_any_change or bool(current_text)
        file_diffs.append({
            "path": rel_path,
            "diff": diff_text,
            "changed": bool(current_text),
            "removed": True,
        })
        removed_files.append(rel_path)

        if not dry_run and existing_path.exists():
            existing_path.unlink()

    diff_output = "\n\n".join([entry["diff"] for entry in file_diffs if entry.get("diff")])
    return {
        "diff": diff_output,
        "files_changed": sum(1 for entry in file_diffs if entry.get("changed")),
        "removed_files": removed_files,
        "has_changes": has_any_change,
        "file_details": file_diffs,
    }


def log_scorekeeper_change(
    *,
    drive_root: Path,
    action: str,
    details: Dict[str, Any],
    backup_path: Optional[Path] = None,
    device: str = "unknown",
    panel: str = "unknown",
) -> None:
    """Append a scorekeeper_changes.jsonl entry."""
    log_dir = Path(drive_root) / ".aa" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "scorekeeper_changes.jsonl"
    log_entry = {
        "timestamp": datetime.now().isoformat(),
        "scope": "scorekeeper",
        "action": action,
        "details": details,
        "backup_path": str(backup_path) if backup_path else None,
        "device": device or "unknown",
        "panel": panel or "unknown",
    }
    with open(log_file, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(log_entry) + "\n")


def canonical_score_source(raw_source: Optional[Any], default: str = "manual") -> str:
    raw = str(raw_source or default or "manual").strip().lower()
    return SOURCE_ALIASES.get(raw, raw if raw in set(SOURCE_ALIASES.values()) else default)


def with_canonical_source(entry: Dict[str, Any], default_source: str) -> Dict[str, Any]:
    row = dict(entry)
    row["source"] = canonical_score_source(row.get("source"), default_source)
    if not row.get("timestamp"):
        row["timestamp"] = datetime.now().isoformat()
    return row


def read_scores_jsonl(scores_file: Path) -> List[Dict[str, Any]]:
    if not scores_file.exists():
        return []
    rows: List[Dict[str, Any]] = []
    with open(scores_file, "r", encoding="utf-8") as handle:
        for line in handle:
            raw = line.strip()
            if not raw:
                continue
            try:
                data = json.loads(raw)
            except Exception:
                continue
            if isinstance(data, dict):
                rows.append(data)
    return rows


def jsonl_content(rows: Iterable[Dict[str, Any]]) -> str:
    lines = [json.dumps(row) for row in rows]
    if not lines:
        return ""
    return "\n".join(lines) + "\n"


def _validate_scores_path(context: ScoreWriteContext, scores_file: Path) -> None:
    drive_root = Path(context.drive_root)
    if not is_allowed_file(scores_file, drive_root, context.sanctioned_paths()):
        raise PermissionError(f"Scores file is not in sanctioned paths: {scores_file}")


def _create_file_backup(context: ScoreWriteContext, scores_file: Path) -> Optional[Path]:
    if not context.backup_on_write or not scores_file.exists():
        return None
    return create_backup(scores_file, Path(context.drive_root))


def _parse_timestamp(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        text = str(value).replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except Exception:
        return None


def _same_text(left: Any, right: Any) -> bool:
    return str(left or "").strip().lower() == str(right or "").strip().lower()


def _same_score(left: Any, right: Any) -> bool:
    try:
        return int(left) == int(right)
    except Exception:
        return False


def _same_game(left: Dict[str, Any], right: Dict[str, Any]) -> bool:
    for key in ("game_id", "game", "game_rom", "rom_name"):
        if left.get(key) and right.get(key):
            return _same_text(left.get(key), right.get(key))
    return False


def _same_device(left: Dict[str, Any], right: Dict[str, Any]) -> bool:
    left_device = left.get("device_id")
    right_device = right.get("device_id")
    if left_device and right_device and left_device != "unknown" and right_device != "unknown":
        return _same_text(left_device, right_device)
    return True


def _explicit_dedup_match(existing: Dict[str, Any], entry: Dict[str, Any]) -> bool:
    for key in ("score_attempt_id", "submission_id", "session_id"):
        if existing.get(key) and entry.get(key) and str(existing.get(key)) == str(entry.get(key)):
            return True
    return False


def find_duplicate_score(
    rows: Iterable[Dict[str, Any]],
    entry: Dict[str, Any],
    *,
    window_seconds: int = DEFAULT_DEDUP_WINDOW_SECONDS,
) -> Optional[Dict[str, Any]]:
    """Return an existing row when an append is an obvious retry.

    Explicit attempt/session ids win. Without an explicit id, only identical
    device/game/player/score/source rows inside a small window are considered
    duplicates.
    """
    entry_time = _parse_timestamp(entry.get("timestamp"))
    for existing in reversed(list(rows)):
        if not _same_device(existing, entry):
            continue
        if not _same_game(existing, entry):
            continue
        if not _same_text(existing.get("player"), entry.get("player")):
            continue
        if not _same_score(existing.get("score"), entry.get("score")):
            continue
        if not _same_text(existing.get("source"), entry.get("source")):
            continue
        if _explicit_dedup_match(existing, entry):
            return existing
        existing_time = _parse_timestamp(existing.get("timestamp"))
        if existing_time and entry_time:
            delta = abs((entry_time - existing_time).total_seconds())
            if delta <= window_seconds:
                return existing
    return None


def append_score_entry(
    context: ScoreWriteContext,
    entry: Dict[str, Any],
    *,
    action: str,
    default_source: str,
    details: Optional[Dict[str, Any]] = None,
    dedup_window_seconds: int = DEFAULT_DEDUP_WINDOW_SECONDS,
) -> Dict[str, Any]:
    """Append one score row under the ScoreKeeper write contract."""
    drive_root = Path(context.drive_root)
    scores_file = scores_file_path(drive_root)
    _validate_scores_path(context, scores_file)
    scores_file.parent.mkdir(parents=True, exist_ok=True)

    row = with_canonical_source(entry, default_source)
    with _file_lock(scores_file):
        existing_rows = read_scores_jsonl(scores_file)
        duplicate = find_duplicate_score(existing_rows, row, window_seconds=dedup_window_seconds)
        if duplicate:
            return {
                "status": "duplicate_ignored",
                "target_file": SCORES_TARGET_FILE,
                "backup_path": None,
                "file_backup_path": None,
                "entry": duplicate,
                "duplicate": True,
                "dedup_source": "score_write_contract",
            }

        snapshot_path = create_scorekeeper_snapshot(drive_root, reason=action) if context.backup_on_write else None
        file_backup_path = _create_file_backup(context, scores_file)

        with open(scores_file, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")

        change_details = {
            "target_file": SCORES_TARGET_FILE,
            "game": row.get("game"),
            "game_id": row.get("game_id"),
            "player": row.get("player"),
            "score": row.get("score"),
            "source": row.get("source"),
            "file_backup_path": str(file_backup_path) if file_backup_path else None,
            "trusted_context": context.trusted_context,
            "duplicate": False,
        }
        change_details.update(details or {})
        log_scorekeeper_change(
            drive_root=drive_root,
            action=action,
            details=change_details,
            backup_path=snapshot_path,
            device=context.device,
            panel=context.panel,
        )

        return {
            "status": "applied",
            "target_file": SCORES_TARGET_FILE,
            "backup_path": str(snapshot_path) if snapshot_path else None,
            "file_backup_path": str(file_backup_path) if file_backup_path else None,
            "entry": row,
            "duplicate": False,
            "dedup_source": "score_write_contract",
        }


def rewrite_scores_jsonl(
    context: ScoreWriteContext,
    rows: List[Dict[str, Any]],
    *,
    action: str,
    details: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Rewrite scores.jsonl under the ScoreKeeper write contract."""
    drive_root = Path(context.drive_root)
    scores_file = scores_file_path(drive_root)
    _validate_scores_path(context, scores_file)
    scores_file.parent.mkdir(parents=True, exist_ok=True)

    with _file_lock(scores_file):
        current_content = scores_file.read_text(encoding="utf-8") if scores_file.exists() else ""
        new_content = jsonl_content(rows)
        if current_content == new_content:
            return {
                "status": "no_changes",
                "target_file": SCORES_TARGET_FILE,
                "backup_path": None,
                "file_backup_path": None,
                "rows_written": len(rows),
                "changed": False,
            }

        snapshot_path = create_scorekeeper_snapshot(drive_root, reason=action) if context.backup_on_write else None
        file_backup_path = _create_file_backup(context, scores_file)

        tmp_path = scores_file.with_suffix(".tmp")
        tmp_path.write_text(new_content, encoding="utf-8")
        tmp_path.replace(scores_file)

        change_details = {
            "target_file": SCORES_TARGET_FILE,
            "rows_written": len(rows),
            "file_backup_path": str(file_backup_path) if file_backup_path else None,
            "trusted_context": context.trusted_context,
        }
        change_details.update(details or {})
        log_scorekeeper_change(
            drive_root=drive_root,
            action=action,
            details=change_details,
            backup_path=snapshot_path,
            device=context.device,
            panel=context.panel,
        )

        return {
            "status": "applied",
            "target_file": SCORES_TARGET_FILE,
            "backup_path": str(snapshot_path) if snapshot_path else None,
            "file_backup_path": str(file_backup_path) if file_backup_path else None,
            "rows_written": len(rows),
            "changed": True,
        }


def copy_scores_backup_to_legacy_location(drive_root: Path, file_backup_path: Optional[str]) -> Optional[Path]:
    """Keep the old .aa/backups/scores watcher breadcrumb without owning undo."""
    if not file_backup_path:
        return None
    source = Path(file_backup_path)
    if not source.exists():
        return None
    backup_dir = Path(drive_root) / ".aa" / "backups" / "scores"
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    target = backup_dir / f"scores_backup_{timestamp}.jsonl"
    shutil.copy2(source, target)
    return target
