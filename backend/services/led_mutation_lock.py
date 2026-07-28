"""Cross-process serialization for LEDBlinky commands and vendor writes."""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional


MUTATION_LOCK_RELATIVE = Path(".aa/state/led/ledblinky.mutation.lock")
RESTORE_LOCK_RELATIVE = Path(".aa/state/led/physical_try.restore.lock")
_ACTIVE_MUTATION: ContextVar[Optional[tuple[str, str, str]]] = ContextVar(
    "active_ledblinky_mutation",
    default=None,
)


class LEDMutationLockError(RuntimeError):
    """Fail-closed error for an unreadable or contended LEDBlinky lease."""


class ExclusiveLEDBlinkyLease:
    """One durable O_EXCL lease with explicit ownership on release."""

    def __init__(self, path: Path, *, purpose: str) -> None:
        self.path = Path(path).resolve()
        self.purpose = str(purpose or "LEDBlinky mutation")[:160]
        self.owner = secrets.token_hex(32)
        self._held = False

    def acquire(self) -> "ExclusiveLEDBlinkyLease":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = (
            json.dumps(
                {
                    "schema_version": 1,
                    "owner": self.owner,
                    "pid": os.getpid(),
                    "purpose": self.purpose,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                },
                indent=2,
                sort_keys=True,
            )
            + "\n"
        ).encode("utf-8")
        try:
            handle = os.open(
                self.path,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
        except FileExistsError as exc:
            raise LEDMutationLockError(
                "Another LEDBlinky command or configuration mutation is active"
            ) from exc
        try:
            with os.fdopen(handle, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            self._held = True
            return self
        except Exception:
            self.path.unlink(missing_ok=True)
            raise

    def assert_owned(self) -> None:
        if not self._held:
            raise LEDMutationLockError("LEDBlinky mutation lease is not held")
        try:
            current = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise LEDMutationLockError(
                "LEDBlinky mutation lease is unreadable"
            ) from exc
        if current.get("owner") != self.owner:
            raise LEDMutationLockError("LEDBlinky mutation lease ownership changed")

    def release(self) -> None:
        if not self._held:
            return
        self.assert_owned()
        self.path.unlink()
        self._held = False


def led_mutation_lock_path(drive_root: Path) -> Path:
    return (Path(drive_root).resolve() / MUTATION_LOCK_RELATIVE).resolve()


def physical_try_restore_lock_path(drive_root: Path) -> Path:
    return (Path(drive_root).resolve() / RESTORE_LOCK_RELATIVE).resolve()


def acquire_led_mutation_lease(
    drive_root: Path,
    *,
    purpose: str,
) -> ExclusiveLEDBlinkyLease:
    return ExclusiveLEDBlinkyLease(
        led_mutation_lock_path(drive_root),
        purpose=purpose,
    ).acquire()


def _execution_identity() -> str:
    try:
        task = asyncio.current_task()
    except RuntimeError:
        task = None
    if task is not None:
        return f"task:{id(task)}"
    return f"thread:{threading.get_ident()}"


@contextmanager
def led_mutation_scope(
    drive_root: Path,
    *,
    purpose: str,
) -> Iterator[str]:
    """Hold the cabinet-wide mutex; nested calls in one task reuse its owner."""

    path = led_mutation_lock_path(drive_root)
    active = _ACTIVE_MUTATION.get()
    identity = _execution_identity()
    if (
        active is not None
        and active[0] == str(path)
        and active[2] == identity
    ):
        try:
            current = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise LEDMutationLockError(
                "LEDBlinky mutation lease is unreadable"
            ) from exc
        if current.get("owner") != active[1]:
            raise LEDMutationLockError("LEDBlinky mutation lease ownership changed")
        yield active[1]
        return

    lease = acquire_led_mutation_lease(drive_root, purpose=purpose)
    token = _ACTIVE_MUTATION.set((str(path), lease.owner, identity))
    try:
        yield lease.owner
    finally:
        _ACTIVE_MUTATION.reset(token)
        lease.release()
