"""Transactional multi-file writes owned by Controller Chuck."""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from . import audit_log


class ChuckTransactionError(RuntimeError):
    """Raised only after rollback has been attempted."""


def _relative(path: Optional[Path], root: Path) -> Optional[str]:
    return None if path is None else str(path.relative_to(root)).replace("\\", "/")


def _target(root: Path, raw: Path) -> Path:
    target = Path(raw).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ChuckTransactionError(f"Chuck write target is outside the drive root: {target}") from exc
    return target


def _atomic_replace(target: Path, payload: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    temp_path = Path(temp_name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, target)
    finally:
        temp_path.unlink(missing_ok=True)


def _backup(target: Path, root: Path) -> Path:
    relative_name = str(target.relative_to(root)).replace("\\", "_").replace("/", "_")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    backup = root / ".aa" / "backups" / "chuck" / f"{stamp}_{relative_name}"
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(target, backup)
    return backup


def transactional_write_set(
    *,
    drive_root: Path,
    writes: Iterable[Dict[str, Any]],
    audit_entry: Dict[str, Any],
) -> Dict[str, Any]:
    """Verify preview bytes, backup, atomically write, read back, audit, rollback."""

    root = Path(drive_root).resolve()
    prepared: list[Dict[str, Any]] = []
    seen: set[Path] = set()
    for raw in writes:
        target = _target(root, Path(raw["target_path"]))
        if target in seen:
            raise ChuckTransactionError(f"Duplicate Chuck transaction target: {target}")
        seen.add(target)
        expected_before = raw.get("expected_before")
        if expected_before is not None and not isinstance(expected_before, bytes):
            raise ChuckTransactionError(f"Expected preview bytes are invalid for {target}")
        payload = raw.get("payload")
        if not isinstance(payload, bytes):
            raise ChuckTransactionError(f"Chuck transaction payload must be bytes for {target}")
        prepared.append({"target": target, "expected_before": expected_before, "payload": payload})

    if not prepared:
        raise ChuckTransactionError("Chuck transaction contains no file changes.")

    originals: Dict[Path, Optional[bytes]] = {}
    for item in prepared:
        target = item["target"]
        current = target.read_bytes() if target.exists() else None
        if current != item["expected_before"]:
            raise ChuckTransactionError(f"Chuck preview is stale for {target}")
        originals[target] = current

    backups: Dict[str, Optional[str]] = {}
    for item in prepared:
        target = item["target"]
        backup = _backup(target, root) if target.exists() else None
        backups[_relative(target, root) or str(target)] = _relative(backup, root)

    written: list[Path] = []
    try:
        for item in prepared:
            _atomic_replace(item["target"], item["payload"])
            written.append(item["target"])
            if item["target"].read_bytes() != item["payload"]:
                raise ChuckTransactionError(f"Chuck readback mismatch for {item['target']}")

        target_files = [_relative(path, root) for path in written]
        audit_log.append_strict(
            {
                **audit_entry,
                "targets": target_files,
                "backups": backups,
                "before_sha256": {
                    _relative(path, root): hashlib.sha256(value).hexdigest() if value is not None else None
                    for path, value in originals.items()
                },
                "after_sha256": {
                    _relative(item["target"], root): hashlib.sha256(item["payload"]).hexdigest()
                    for item in prepared
                },
                "readback_verified": True,
                "transactional": True,
            },
            drive_root=root,
        )
        return {
            "targets": target_files,
            "backups": backups,
            "readback_verified": True,
            "audit_log_written": True,
        }
    except Exception as exc:
        rollback_errors: list[str] = []
        for target in reversed(written):
            try:
                original = originals[target]
                if original is None:
                    target.unlink(missing_ok=True)
                    if target.exists():
                        raise ChuckTransactionError(f"Chuck rollback could not remove {target}")
                else:
                    _atomic_replace(target, original)
                    if target.read_bytes() != original:
                        raise ChuckTransactionError(f"Chuck rollback readback mismatch for {target}")
            except Exception as rollback_exc:
                rollback_errors.append(str(rollback_exc))
        if rollback_errors:
            raise ChuckTransactionError(
                "Chuck transaction failed and rollback was incomplete: " + "; ".join(rollback_errors)
            ) from exc
        raise ChuckTransactionError(f"Chuck transaction rolled back: {exc}") from exc
