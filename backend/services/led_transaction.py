"""Small transactional file primitive for LED Blinky-owned configuration."""

from __future__ import annotations

import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from . import audit_log


class LEDTransactionError(RuntimeError):
    """Raised after a failed write has been rolled back."""


def _relative(path: Optional[Path], drive_root: Path) -> Optional[str]:
    if path is None:
        return None
    return str(path.relative_to(drive_root)).replace("\\", "/")


def _validate_target(drive_root: Path, target_path: Path) -> tuple[Path, Path]:
    root = Path(drive_root).resolve()
    target = Path(target_path).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise LEDTransactionError(f"LED write target is outside the drive root: {target}") from exc
    return root, target


def _atomic_replace_bytes(target_path: Path, payload: bytes) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(
        prefix=f".{target_path.name}.", suffix=".tmp", dir=str(target_path.parent)
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, target_path)
    finally:
        if temp_path.exists():
            temp_path.unlink()


def _create_backup(target_path: Path, drive_root: Path) -> Path:
    relative_name = str(target_path.relative_to(drive_root)).replace("\\", "_").replace("/", "_")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    backup_path = drive_root / ".aa" / "backups" / "led" / f"{stamp}_{relative_name}"
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(target_path, backup_path)
    return backup_path


def transactional_write_text(
    *,
    drive_root: Path,
    target_path: Path,
    text: str,
    audit_entry: Dict[str, Any],
) -> Dict[str, Any]:
    """Backup, atomically replace, read back, strictly audit, and rollback on failure."""
    root, target = _validate_target(drive_root, target_path)
    before_exists = target.exists()
    before_bytes = target.read_bytes() if before_exists else None
    backup_path = _create_backup(target, root) if before_exists else None
    expected = text.encode("utf-8")

    try:
        _atomic_replace_bytes(target, expected)
        actual = target.read_bytes()
        if actual != expected:
            raise LEDTransactionError(f"LED readback mismatch for {target}")

        target_file = _relative(target, root)
        backup_file = _relative(backup_path, root)
        audit_log.append_strict(
            {
                **audit_entry,
                "target_file": target_file,
                "backup_path": backup_file,
                "readback_verified": True,
                "transactional": True,
            },
            drive_root=root,
        )
        return {
            "backup_path": backup_file,
            "readback_verified": True,
            "audit_log_written": True,
        }
    except Exception as exc:
        try:
            if before_exists and before_bytes is not None:
                _atomic_replace_bytes(target, before_bytes)
                if target.read_bytes() != before_bytes:
                    raise LEDTransactionError(f"LED rollback readback mismatch for {target}")
            elif target.exists():
                target.unlink()
        except Exception as rollback_exc:
            raise LEDTransactionError(
                f"LED transaction failed and rollback also failed for {target}: {rollback_exc}"
            ) from exc
        if isinstance(exc, LEDTransactionError):
            raise
        raise LEDTransactionError(f"LED transaction rolled back for {target}: {exc}") from exc


def transactional_write_set(
    *,
    drive_root: Path,
    writes: Iterable[Dict[str, Any]],
    audit_entry: Dict[str, Any],
) -> Dict[str, Any]:
    """Commit a verified set of LED-owned files as one audited transaction.

    Each write must contain ``target_path``, ``expected_before`` (bytes or
    ``None`` when the file must not exist), and either ``payload`` bytes or
    ``text``. All previews are checked before the first mutation. Existing
    files are backed up, every replacement is read back, and any failure --
    including strict audit failure -- restores the complete original set.
    """
    root = Path(drive_root).resolve()
    prepared: list[Dict[str, Any]] = []
    seen: set[Path] = set()

    for raw in writes:
        _root, target = _validate_target(root, Path(raw["target_path"]))
        if target in seen:
            raise LEDTransactionError(f"Duplicate LED transaction target: {target}")
        seen.add(target)
        expected_before = raw.get("expected_before")
        if expected_before is not None and not isinstance(expected_before, bytes):
            raise LEDTransactionError(f"expected_before must be bytes or None for {target}")
        if "payload" in raw:
            payload = raw["payload"]
            if not isinstance(payload, bytes):
                raise LEDTransactionError(f"payload must be bytes for {target}")
        elif "text" in raw:
            payload = str(raw["text"]).encode("utf-8")
        else:
            raise LEDTransactionError(f"Missing payload for {target}")
        prepared.append(
            {
                "target": target,
                "expected_before": expected_before,
                "payload": payload,
            }
        )

    if not prepared:
        raise LEDTransactionError("LED transaction contains no writes")

    originals: Dict[Path, Optional[bytes]] = {}
    for item in prepared:
        target = item["target"]
        current = target.read_bytes() if target.exists() else None
        if current != item["expected_before"]:
            raise LEDTransactionError(f"LED preview is stale for {target}")
        originals[target] = current

    backups: Dict[str, Optional[str]] = {}
    for item in prepared:
        target = item["target"]
        backup = _create_backup(target, root) if target.exists() else None
        backups[str(target)] = _relative(backup, root)

    written: list[Path] = []
    try:
        for item in prepared:
            target = item["target"]
            payload = item["payload"]
            _atomic_replace_bytes(target, payload)
            written.append(target)
            if target.read_bytes() != payload:
                raise LEDTransactionError(f"LED readback mismatch for {target}")

        targets = [_relative(path, root) for path in written]
        audit_log.append_strict(
            {
                **audit_entry,
                "targets": targets,
                "backups": backups,
                "readback_verified": True,
                "transactional": True,
            },
            drive_root=root,
        )
        return {
            "targets": targets,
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
                    if target.exists():
                        target.unlink()
                    if target.exists():
                        raise LEDTransactionError(f"LED rollback could not remove {target}")
                else:
                    _atomic_replace_bytes(target, original)
                    if target.read_bytes() != original:
                        raise LEDTransactionError(f"LED rollback readback mismatch for {target}")
            except Exception as rollback_exc:
                rollback_errors.append(str(rollback_exc))
        if rollback_errors:
            raise LEDTransactionError(
                "LED transaction failed and rollback was incomplete: " + "; ".join(rollback_errors)
            ) from exc
        if isinstance(exc, LEDTransactionError):
            raise LEDTransactionError(f"LED transaction rolled back: {exc}") from exc
        raise LEDTransactionError(f"LED transaction rolled back: {exc}") from exc
