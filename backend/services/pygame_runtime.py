"""Single-owner execution for pygame/SDL operations.

SDL's event and joystick subsystems are process-global and require event pumping
on the thread that initialized them.  A lock can prevent overlap, but it cannot
provide that thread affinity.  All backend pygame work is therefore dispatched
to this one daemon owner thread.
"""

from __future__ import annotations

import os
import queue
import threading
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeoutError
from typing import Any, Callable, TypeVar, cast

# Must be selected before pygame initializes its video/event subsystem.
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

_PYGAME_IMPORT_ERROR: str | None = None
try:  # pragma: no cover - availability depends on the cabinet environment
    import pygame  # type: ignore
except Exception as exc:  # pragma: no cover
    pygame = None  # type: ignore
    _PYGAME_IMPORT_ERROR = str(exc)


T = TypeVar("T")
_STOP = object()


class SDLThreadDispatcher:
    """Run every submitted callable on one designated SDL owner thread."""

    def __init__(
        self,
        initializer: Callable[[], None] | None = None,
        *,
        thread_name: str = "PygameSDLOwner",
    ) -> None:
        self._initializer = initializer
        self._thread_name = thread_name
        self._jobs: queue.Queue[object] = queue.Queue()
        self._start_lock = threading.Lock()
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None
        self._owner_ident: int | None = None
        self._startup_error: BaseException | None = None
        self._closed = False

    @property
    def owner_ident(self) -> int | None:
        return self._owner_ident

    def _ensure_started(self) -> None:
        with self._start_lock:
            if self._closed:
                raise RuntimeError("SDL owner thread is closed.")
            if self._thread is None:
                self._thread = threading.Thread(
                    target=self._run,
                    daemon=True,
                    name=self._thread_name,
                )
                self._thread.start()
        if not self._ready.wait(timeout=5.0):
            raise RuntimeError("SDL owner thread did not become ready.")
        if self._startup_error is not None:
            raise RuntimeError("SDL owner thread initialization failed.") from self._startup_error

    def _run(self) -> None:
        self._owner_ident = threading.get_ident()
        try:
            if self._initializer is not None:
                self._initializer()
        except BaseException as exc:  # fail every caller closed on init failure
            self._startup_error = exc
            self._ready.set()
            return
        self._ready.set()

        while True:
            job = self._jobs.get()
            if job is _STOP:
                return
            callback, future = cast(tuple[Callable[[], Any], Future[Any]], job)
            if not future.set_running_or_notify_cancel():
                continue
            try:
                future.set_result(callback())
            except BaseException as exc:
                future.set_exception(exc)

    def call(self, callback: Callable[[], T], *, timeout: float = 5.0) -> T:
        self._ensure_started()
        if threading.get_ident() == self._owner_ident:
            return callback()
        future: Future[T] = Future()
        with self._start_lock:
            if self._closed:
                raise RuntimeError("SDL owner thread is closed.")
            self._jobs.put((callback, future))
        try:
            return future.result(timeout=timeout)
        except FutureTimeoutError:
            future.cancel()
            raise

    def close(self, *, timeout: float = 2.0) -> None:
        """Stop an isolated dispatcher; used by focused tests, not production."""

        with self._start_lock:
            if self._closed:
                return
            self._closed = True
            thread = self._thread
            if thread is None:
                return
            self._jobs.put(_STOP)
        if threading.get_ident() != self._owner_ident:
            thread.join(timeout=timeout)


def _initialize_pygame() -> None:
    if pygame is None:
        return
    if not pygame.get_init():
        pygame.init()
    if not pygame.joystick.get_init():
        pygame.joystick.init()


PYGAME_RUNTIME = SDLThreadDispatcher(_initialize_pygame)

# Compatibility export for older imports. Production code must use
# run_on_sdl_thread; this lock alone cannot provide SDL thread affinity.
PYGAME_ACCESS_LOCK = threading.RLock()


def run_on_sdl_thread(callback: Callable[[], T], *, timeout: float = 5.0) -> T:
    return PYGAME_RUNTIME.call(callback, timeout=timeout)


def pygame_import_error() -> str | None:
    return _PYGAME_IMPORT_ERROR
