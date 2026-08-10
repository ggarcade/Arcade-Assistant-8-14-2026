"""
LED Blinky Service - Hardware Control via LEDBlinky.exe CLI

This service wraps the LEDBlinky.exe command-line interface for LED control.
All hardware I/O goes through this service layer to avoid blocking the event loop.

Architecture:
- Uses deterministic A: drive paths via Paths.Tools.LEDBlinky
- Runs subprocess calls asynchronously via asyncio.create_subprocess_exec
- Sets cwd to LEDBlinky folder so it finds its config files
- Provides debounced "Game Selected" to prevent process spam during scrolling

CLI Reference (LEDBlinky.exe):
- Command 1: FE Start -> LEDBlinky.exe 1
- Command 2: FE Quit -> LEDBlinky.exe 2
- Command 4: Game Stop -> LEDBlinky.exe 4
- Command 5: Screensaver/All Off -> LEDBlinky.exe 5
- Command 14: Set Port -> LEDBlinky.exe 14 port,intensity
- Command 15: Set Game (light controls only) -> LEDBlinky.exe 15 rom [emulator]
- Game Start: LEDBlinky.exe <rom> [emulator]
- Animation: LEDBlinky.exe animation.lwax
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import subprocess
import threading
import xml.etree.ElementTree as ET
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Dict, Any, Callable, Iterable, List

import psutil

from backend.constants.paths import Paths
from backend.services.led_mutation_lock import (
    ExclusiveLEDBlinkyLease,
    LEDMutationLockError,
    led_mutation_scope,
    physical_try_restore_lock_path,
)

logger = logging.getLogger(__name__)
RGB_COMPONENTS = ("red", "green", "blue")
PHYSICAL_TRY_TRACKBALL_COLOR = "#0EA5E9"


# An LED-Wiz board exposes 32 outputs. An all-off sweeps the whole board rather
# than only the mapped ports, so a light left on an unmapped output still dies.
PORTS_PER_LEDWIZ = 32


COMMAND_TIMEOUT_PREFIX = "LEDBlinky did not acknowledge"
MANAGED_ANIMATION_LOG_READ_LIMIT = 256 * 1024
MANAGED_ANIMATION_LOG_TAIL_SIZE = 128
MANAGED_ANIMATION_LOG_ERRORS = ("lwax file not found", "unable to load")


def command_timeout_message(command: str, timeout: float) -> str:
    """Word a CLI timeout once, here, so no caller can surface a bare "Timeout".

    Every route and chat handler that shows a failed command shows this string,
    so it has to say what was sent and why it failed, not just that it did.
    """
    return (
        f"{COMMAND_TIMEOUT_PREFIX} '{command}' within {timeout:.0f}s. "
        "The resident LEDBlinky instance is not accepting commands."
    )


def command_timed_out(message: Any) -> bool:
    """True when a CLI result was an unacknowledged handoff, not some other failure."""
    return str(message or "").startswith(COMMAND_TIMEOUT_PREFIX)


def find_ledblinky_processes() -> list[Dict[str, Any]]:
    """Return OS-visible LEDBlinky processes without changing vendor state.

    Enumerated in-process. This census used to shell out to PowerShell, which
    cost a third of a second per call, blocked the event loop, and carried its
    own five-second timeout -- and a census that ran long was swallowed into an
    empty list, so a busy cabinet reported "no LEDBlinky is running" and every
    caller believed it. An empty list must only ever mean empty.

    A process we are not permitted to inspect keeps a null path so that
    partition_ledblinky_processes still treats it as foreign.
    """
    if os.name != "nt":
        return []
    found: list[Dict[str, Any]] = []
    for process in psutil.process_iter(["name"]):
        name = process.info.get("name") or ""
        if name.casefold() != "ledblinky.exe":
            continue
        try:
            path = process.exe()
        except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
            path = None
        found.append({"pid": process.pid, "path": path})
    return found


def partition_ledblinky_processes(
    processes: list[Dict[str, Any]],
    expected_path: Path | str,
) -> tuple[list[Dict[str, Any]], list[Dict[str, Any]]]:
    """Partition same-name processes by the configured executable path."""
    normalized_expected = os.path.normcase(os.path.abspath(str(expected_path)))
    canonical: list[Dict[str, Any]] = []
    foreign: list[Dict[str, Any]] = []
    for entry in processes:
        raw_path = str(entry.get("path") or "").strip()
        target = canonical if (
            raw_path
            and os.path.normcase(os.path.abspath(raw_path)) == normalized_expected
        ) else foreign
        target.append(entry)
    return canonical, foreign


class BlinkyProcessManager:
    """
    Singleton manager for LEDBlinky.exe process control with debouncing.
    
    Handles the "Blinky Bridge" pattern:
    - Accepts events from WebSocket/API endpoints
    - Throttles rapid "Game Selected" events during UI scrolling
    - Fires subprocess calls to LEDBlinky.exe
    """
    
    _instance: Optional['BlinkyProcessManager'] = None
    _lock = threading.Lock()
    
    # Debounce settings
    DEBOUNCE_MS = 250  # 250ms debounce for game selection

    # A cold LEDBlinky resident needs several seconds to read its
    # configuration before it will acknowledge a handoff. Wait for the
    # acknowledgement instead of racing it.
    HANDOFF_READY_TIMEOUT_SECONDS = 30.0
    HANDOFF_RETRY_SECONDS = 0.5
    PHYSICAL_TRY_GUARD_SCHEMA = 2
    PHYSICAL_TRY_TTL_SECONDS = 15
    PHYSICAL_TRY_GUARD_RELATIVE = Path(
        ".aa/state/led/physical_try.guard.json"
    )
    PHYSICAL_TRY_ASSET_RELATIVE = Path("lwa/ArcadeAssistantPreview")

    def __new__(cls) -> 'BlinkyProcessManager':
        """Singleton pattern - only one manager per process."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        """Initialize the process manager (only runs once due to singleton)."""
        if self._initialized:
            return
        
        self._initialized = True
        self._debounce_task: Optional[asyncio.Task] = None
        self._pending_game: Optional[tuple[str, str]] = None  # (rom, emulator)
        self._current_game: Optional[str] = None
        self._pending_selection: Optional[Dict[str, Any]] = None
        self._current_selection: Optional[Dict[str, Any]] = None
        self._last_selection: Optional[Dict[str, Any]] = None
        self._next_selection: Optional[Dict[str, Any]] = None
        self._game_lighting_active = False
        self._lighting_mode = "default"
        self._last_restore_error: Optional[str] = None
        self._last_command: Optional[str] = None
        self._last_command_at: Optional[str] = None
        self._is_running = False
        self._config_migrated = False
        self._config_errors: list[str] = []
        self._emulator_vocab: Optional[tuple[float, set[str]]] = None
        self._coerce_logged: set[str] = set()
        self._physical_try_restore_lock: Optional[asyncio.Lock] = None

        logger.info("[BlinkyProcessManager] Initialized (singleton)")
    
    def _migrate_settings_ini(self) -> None:
        """
        P0 Priority: Migrate Settings.ini paths to current drive root.
        
        LEDBlinky stores absolute paths like Colors_ini=C:\\LEDBlinky\\colors.ini.
        This method reads the INI, detects any path values pointing to a different
        drive or directory, and rewrites them to match Paths.Tools.LEDBlinky.root().
        Creates a backup before modifying.
        """
        settings_path = self.working_directory / "Settings.ini"
        
        if not settings_path.exists():
            logger.warning(f"[BlinkyProcessManager] Settings.ini not found at {settings_path}")
            self._config_errors.append("Settings.ini not found")
            return
        
        try:
            import configparser
            import re
            
            correct_root = str(Paths.Tools.LEDBlinky.root())
            correct_root_bs = correct_root.replace("/", "\\")  # Backslash variant
            correct_root_fs = correct_root.replace("\\", "/")  # Forward-slash variant
            
            content = settings_path.read_text(encoding='utf-8', errors='replace')
            
            # Detect any drive-letter paths that DON'T already point to the correct root
            # Pattern matches C:\...\LEDBlinky, D:\LEDBlinky, etc.
            drive_path_pattern = re.compile(
                r'[A-Za-z]:[/\\](?:[^=\r\n]*[/\\])?LEDBlinky(?=[/\\]|$)',
                re.IGNORECASE
            )
            
            stale_paths = [
                m.group() for m in drive_path_pattern.finditer(content)
                if not m.group().replace("/", "\\").lower().startswith(correct_root_bs.lower())
            ]
            
            if not stale_paths:
                logger.debug("[BlinkyProcessManager] Settings.ini paths already correct")
                self._config_migrated = True
                return
            
            # Create backup before modifying
            backup_path = settings_path.with_suffix('.ini.bak')
            if not backup_path.exists():
                backup_path.write_text(content, encoding='utf-8')
                logger.info(f"[BlinkyProcessManager] Backed up Settings.ini to {backup_path}")
            
            # Replace all stale LEDBlinky root paths with correct root
            new_content = content
            for stale in sorted(set(stale_paths), key=len, reverse=True):
                # Determine if stale path used forward or back slashes
                if "/" in stale:
                    new_content = new_content.replace(stale, correct_root_fs)
                else:
                    new_content = new_content.replace(stale, correct_root_bs)
            
            if new_content != content:
                settings_path.write_text(new_content, encoding='utf-8')
                logger.info(
                    f"[BlinkyProcessManager] Migrated Settings.ini paths to {correct_root} "
                    f"(fixed {len(stale_paths)} stale reference(s))"
                )
                self._config_migrated = True
            else:
                logger.debug("[BlinkyProcessManager] No path changes needed in Settings.ini")
                self._config_migrated = True
                
        except Exception as e:
            error_msg = f"Failed to migrate Settings.ini: {e}"
            logger.error(f"[BlinkyProcessManager] {error_msg}")
            self._config_errors.append(error_msg)
    
    @classmethod
    def get_instance(cls) -> 'BlinkyProcessManager':
        """Get the singleton instance."""
        return cls()

    @classmethod
    def get_existing_instance(cls) -> Optional['BlinkyProcessManager']:
        return cls._instance
    
    @property
    def executable_path(self) -> Path:
        """Get the deterministic path to LEDBlinky.exe."""
        return Paths.Tools.LEDBlinky.executable()
    
    @property
    def working_directory(self) -> Path:
        """Get the LEDBlinky folder for cwd."""
        return self.executable_path.parent

    @property
    def physical_try_guard_path(self) -> Path:
        """Durable exclusion record shared by every backend LEDBlinky call."""
        return (
            self.working_directory.parent / self.PHYSICAL_TRY_GUARD_RELATIVE
        ).resolve()
    
    @property
    def is_available(self) -> bool:
        """Check if LEDBlinky.exe exists."""
        return self.executable_path.exists()
    
    def _ledblinky_emulator_vocabulary(self) -> set[str]:
        """Emulator names the installed LEDBlinky actually has configured.

        The wizard-generated LEDBlinkyControls.xml is the runtime source of
        truth; on this cabinet it declares only {MAME, OTHER}. Cached by mtime
        so a wizard re-run is picked up without a backend restart.
        """
        controls = self.working_directory / "LEDBlinkyControls.xml"
        try:
            stat = controls.stat()
        except OSError:
            return set()
        cached = self._emulator_vocab
        if cached and cached[0] == stat.st_mtime:
            return cached[1]
        names: set[str] = set()
        try:
            root = ET.parse(controls).getroot()
            for node in root.iter("emulator"):
                name = str(node.get("emuname") or "").strip()
                if name:
                    names.add(name)
        except Exception as exc:
            logger.warning(
                "[BlinkyProcessManager] Could not read emulator vocabulary from %s: %s",
                controls,
                exc,
            )
            names = set()
        self._emulator_vocab = (stat.st_mtime, names)
        return names

    def _coerce_emulator(self, emulator: str) -> str:
        """Map a resolved emulator name onto LEDBlinky's configured vocabulary.

        WHY(LED-IDENTITY-1): LaunchBox metadata resolves cores like 'Nestopia'
        or 'Stella', but LEDBlinky only matches emulator names it has
        configured. Sending unconfigured names landed every non-MAME game in
        UnknownGames.dat with zero lighting (2026-07-19). Unknown names fall
        back to LEDBlinky's 'OTHER' entry, whose wizard-built default layout
        is the deterministic fallback.
        """
        requested = str(emulator or "").strip() or "MAME"
        vocab = self._ledblinky_emulator_vocabulary()
        if not vocab:
            return requested
        for name in vocab:
            if name.lower() == requested.lower():
                return name
        fallback = next((name for name in vocab if name.lower() == "other"), None)
        if fallback:
            if requested.lower() not in self._coerce_logged:
                self._coerce_logged.add(requested.lower())
                logger.info(
                    "[BlinkyProcessManager] Emulator '%s' is not configured in LEDBlinky; using '%s'",
                    requested,
                    fallback,
                )
            return fallback
        return requested

    def _process_partitions(
        self,
    ) -> tuple[list[Dict[str, Any]], list[Dict[str, Any]], list[Dict[str, Any]]]:
        all_processes = find_ledblinky_processes()
        canonical, foreign = partition_ledblinky_processes(
            all_processes,
            self.executable_path,
        )
        return all_processes, canonical, foreign

    @staticmethod
    def _physical_try_datetime(value: Any, *, label: str) -> datetime:
        if not isinstance(value, str):
            raise RuntimeError(f"Physical Try guard {label} is invalid")
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError as exc:
            raise RuntimeError(
                f"Physical Try guard {label} is invalid"
            ) from exc
        if parsed.tzinfo is None:
            raise RuntimeError(f"Physical Try guard {label} is invalid")
        return parsed.astimezone(timezone.utc)

    def _validate_physical_try_guard(
        self,
        raw: Any,
    ) -> Dict[str, Any]:
        if not isinstance(raw, dict):
            raise RuntimeError("Physical Try guard is corrupt")
        required = {
            "schema_version",
            "try_id",
            "owner_token",
            "canonical_pid",
            "asset_relative_path",
            "asset_sha256",
            "baseline_revision",
            "baseline_registry_sha256",
            "baseline_controls_sha256",
            "baseline_settings_sha256",
            "baseline_channel_mapping_sha256",
            "started_at",
            "expires_at",
            "status",
        }
        if not required.issubset(raw):
            raise RuntimeError("Physical Try guard is incomplete")
        try_id = raw.get("try_id")
        owner_token = raw.get("owner_token")
        canonical_pid = raw.get("canonical_pid")
        asset_relative_path = raw.get("asset_relative_path")
        asset_sha256 = raw.get("asset_sha256")
        baseline_revision = raw.get("baseline_revision")
        baseline_registry_sha256 = raw.get("baseline_registry_sha256")
        baseline_controls_sha256 = raw.get("baseline_controls_sha256")
        baseline_settings_sha256 = raw.get("baseline_settings_sha256")
        baseline_channel_mapping_sha256 = raw.get(
            "baseline_channel_mapping_sha256"
        )
        status = raw.get("status")
        if (
            raw.get("schema_version") != self.PHYSICAL_TRY_GUARD_SCHEMA
            or not isinstance(try_id, str)
            or re.fullmatch(r"[0-9a-f]{32}", try_id) is None
            or not isinstance(owner_token, str)
            or re.fullmatch(r"[0-9a-f]{64}", owner_token) is None
            or not isinstance(canonical_pid, int)
            or isinstance(canonical_pid, bool)
            or canonical_pid <= 0
            or not isinstance(asset_sha256, str)
            or re.fullmatch(r"[0-9a-f]{64}", asset_sha256) is None
            or baseline_revision != 8
            or not isinstance(baseline_registry_sha256, str)
            or re.fullmatch(r"[0-9a-f]{64}", baseline_registry_sha256) is None
            or not isinstance(baseline_controls_sha256, str)
            or re.fullmatch(r"[0-9a-f]{64}", baseline_controls_sha256) is None
            or not isinstance(baseline_settings_sha256, str)
            or re.fullmatch(r"[0-9a-f]{64}", baseline_settings_sha256) is None
            or not isinstance(baseline_channel_mapping_sha256, str)
            or re.fullmatch(
                r"[0-9a-f]{64}",
                baseline_channel_mapping_sha256,
            )
            is None
            or status
            not in {"preparing", "running", "restoring", "restore_failed"}
        ):
            raise RuntimeError("Physical Try guard is invalid")
        expected_path = (
            self.PHYSICAL_TRY_ASSET_RELATIVE
            / f"aa_try_{try_id}_{asset_sha256[:16]}.lwax"
        ).as_posix()
        if asset_relative_path != expected_path:
            raise RuntimeError("Physical Try guard asset identity is invalid")
        started_at = self._physical_try_datetime(
            raw.get("started_at"),
            label="started_at",
        )
        expires_at = self._physical_try_datetime(
            raw.get("expires_at"),
            label="expires_at",
        )
        if (
            expires_at - started_at
        ).total_seconds() != self.PHYSICAL_TRY_TTL_SECONDS:
            raise RuntimeError("Physical Try guard TTL is invalid")
        return dict(raw)

    def read_physical_try_guard(
        self,
        *,
        include_owner: bool = False,
    ) -> Optional[Dict[str, Any]]:
        """Read and validate the durable guard; corrupt state fails closed."""
        path = self.physical_try_guard_path
        if not path.exists():
            return None
        try:
            guard = self._validate_physical_try_guard(
                json.loads(path.read_text(encoding="utf-8"))
            )
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RuntimeError("Physical Try guard is unreadable or corrupt") from exc
        if not include_owner:
            guard.pop("owner_token", None)
        return guard

    @staticmethod
    def _physical_try_document(value: Dict[str, Any]) -> bytes:
        return (
            json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True)
            + "\n"
        ).encode("utf-8")

    def acquire_physical_try_guard(
        self,
        *,
        try_id: str,
        owner_token: str,
        canonical_pid: int,
        asset_relative_path: str,
        asset_sha256: str,
        baseline_revision: int,
        baseline_registry_sha256: str,
        baseline_controls_sha256: str,
        baseline_settings_sha256: str,
        baseline_channel_mapping_sha256: str,
        started_at: datetime,
        expires_at: datetime,
    ) -> Dict[str, Any]:
        """Atomically reserve LEDBlinky command ownership for one Try."""
        guard = self._validate_physical_try_guard(
            {
                "schema_version": self.PHYSICAL_TRY_GUARD_SCHEMA,
                "try_id": try_id,
                "owner_token": owner_token,
                "canonical_pid": canonical_pid,
                "asset_relative_path": asset_relative_path,
                "asset_sha256": asset_sha256,
                "baseline_revision": baseline_revision,
                "baseline_registry_sha256": baseline_registry_sha256,
                "baseline_controls_sha256": baseline_controls_sha256,
                "baseline_settings_sha256": baseline_settings_sha256,
                "baseline_channel_mapping_sha256": (
                    baseline_channel_mapping_sha256
                ),
                "started_at": started_at.astimezone(timezone.utc).isoformat(),
                "expires_at": expires_at.astimezone(timezone.utc).isoformat(),
                "status": "preparing",
            }
        )
        path = self.physical_try_guard_path
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            handle = os.open(
                path,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
        except FileExistsError as exc:
            raise RuntimeError("Another physical Try already owns LEDBlinky") from exc
        try:
            with os.fdopen(handle, "wb") as stream:
                stream.write(self._physical_try_document(guard))
                stream.flush()
                os.fsync(stream.fileno())
        except Exception:
            path.unlink(missing_ok=True)
            raise
        return dict(guard)

    def update_physical_try_guard(
        self,
        *,
        try_id: str,
        owner_token: str,
        **changes: Any,
    ) -> Dict[str, Any]:
        guard = self.read_physical_try_guard(include_owner=True)
        if (
            guard is None
            or guard.get("try_id") != try_id
            or guard.get("owner_token") != owner_token
        ):
            raise RuntimeError("Physical Try ownership changed")
        guard.update(changes)
        guard = self._validate_physical_try_guard(guard)
        path = self.physical_try_guard_path
        temporary = path.with_name(
            f".{path.name}.{os.getpid()}.{try_id}.tmp"
        )
        try:
            handle = os.open(
                temporary,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
            with os.fdopen(handle, "wb") as stream:
                stream.write(self._physical_try_document(guard))
                stream.flush()
                os.fsync(stream.fileno())
            current = self.read_physical_try_guard(include_owner=True)
            if (
                current is None
                or current.get("try_id") != try_id
                or current.get("owner_token") != owner_token
            ):
                raise RuntimeError("Physical Try ownership changed")
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
        return dict(guard)

    def _delete_physical_try_asset(self, guard: Dict[str, Any]) -> None:
        preview_root = (
            self.working_directory / self.PHYSICAL_TRY_ASSET_RELATIVE
        ).resolve()
        target = (
            self.working_directory / guard["asset_relative_path"]
        ).resolve()
        try:
            target.relative_to(preview_root)
        except ValueError as exc:
            raise RuntimeError(
                "Physical Try asset escaped its managed directory"
            ) from exc
        if not target.exists():
            return
        try:
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
        except OSError as exc:
            raise RuntimeError("Physical Try asset could not be verified") from exc
        if digest != guard["asset_sha256"]:
            raise RuntimeError("Physical Try asset digest changed")
        try:
            target.unlink()
        except OSError as exc:
            raise RuntimeError("Physical Try asset could not be removed") from exc

    def _remove_physical_try_guard(
        self,
        *,
        try_id: str,
        owner_token: str,
    ) -> None:
        guard = self.read_physical_try_guard(include_owner=True)
        if guard is None:
            return
        if (
            guard.get("try_id") != try_id
            or guard.get("owner_token") != owner_token
        ):
            raise RuntimeError("Physical Try ownership changed")
        self.physical_try_guard_path.unlink()

    def abandon_physical_try_preparation(
        self,
        *,
        try_id: str,
        owner_token: str,
    ) -> None:
        """Release a guard before any Try command reached LEDBlinky."""
        guard = self.read_physical_try_guard(include_owner=True)
        if guard is None:
            return
        if (
            guard.get("try_id") != try_id
            or guard.get("owner_token") != owner_token
            or guard.get("status") != "preparing"
        ):
            raise RuntimeError("Physical Try preparation ownership changed")
        self._delete_physical_try_asset(guard)
        self._remove_physical_try_guard(
            try_id=try_id,
            owner_token=owner_token,
        )

    def _physical_try_restore_lock_instance(self) -> asyncio.Lock:
        if self._physical_try_restore_lock is None:
            self._physical_try_restore_lock = asyncio.Lock()
        return self._physical_try_restore_lock

    async def restore_physical_try(
        self,
        *,
        try_id: str,
        owner_token: str,
        reason: str,
    ) -> Dict[str, Any]:
        """Serialize one restore across processes and all LEDBlinky mutations."""

        restore_lease = ExclusiveLEDBlinkyLease(
            physical_try_restore_lock_path(self.working_directory.parent),
            purpose=f"Physical Try restore {try_id}",
        )
        try:
            restore_lease.acquire()
        except LEDMutationLockError as exc:
            return {
                "success": False,
                "try_id": try_id,
                "status": "restoring",
                "expires_at": None,
                "remaining_seconds": 0,
                "restore_message": (
                    "Another backend worker is already restoring this physical Try."
                ),
                "error": str(exc),
            }
        try:
            with led_mutation_scope(
                self.working_directory.parent,
                purpose=f"Physical Try restore commands {try_id}",
            ):
                return await self._restore_physical_try_locked(
                    try_id=try_id,
                    owner_token=owner_token,
                    reason=reason,
                )
        except LEDMutationLockError as exc:
            return {
                "success": False,
                "try_id": try_id,
                "status": "restore_failed",
                "expires_at": None,
                "remaining_seconds": 0,
                "restore_message": (
                    "Physical Try restore could not obtain exclusive LEDBlinky "
                    "command ownership; no restore command was issued."
                ),
                "error": str(exc),
            }
        finally:
            restore_lease.release()

    async def _restore_physical_try_locked(
        self,
        *,
        try_id: str,
        owner_token: str,
        reason: str,
    ) -> Dict[str, Any]:
        """Stop the Try and restore the neutral DEFAULT intent.

        Command 15 reproduces the authoritative DEFAULT intent; it is not an
        exact hardware snapshot restore, so the response says so explicitly.
        """
        async with self._physical_try_restore_lock_instance():
            try:
                guard = self.read_physical_try_guard(include_owner=True)
                if guard is None:
                    return {
                        "success": True,
                        "try_id": try_id,
                        "status": "restored",
                        "expires_at": None,
                        "remaining_seconds": 0,
                        "restore_message": (
                            "Physical Try is no longer active; the prior "
                            "neutral/default restore intent was already handled."
                        ),
                    }
                if (
                    guard.get("try_id") != try_id
                    or guard.get("owner_token") != owner_token
                ):
                    raise RuntimeError("Physical Try ownership changed")
                _all_before, canonical_before, foreign_before = (
                    await asyncio.to_thread(self._process_partitions)
                )
                stable_before = (
                    len(canonical_before) == 1
                    and not foreign_before
                    and canonical_before[0].get("pid")
                    == guard["canonical_pid"]
                )
                if not stable_before:
                    raise RuntimeError(
                        "canonical LEDBlinky process identity changed before restore"
                    )
                registry_path = (
                    self.working_directory.parent
                    / "configs/ledblinky/commercial_preferences.json"
                ).resolve()
                try:
                    registry_payload = registry_path.read_bytes()
                except OSError as exc:
                    raise RuntimeError(
                        "authoritative commercial baseline is unavailable"
                    ) from exc
                registry_digest = hashlib.sha256(registry_payload).hexdigest()
                if registry_digest != guard["baseline_registry_sha256"]:
                    raise RuntimeError(
                        "authoritative commercial baseline changed during "
                        "physical Try"
                    )
                controls_path = (
                    self.working_directory / "LEDBlinkyControls.xml"
                ).resolve()
                try:
                    controls_digest = hashlib.sha256(
                        controls_path.read_bytes()
                    ).hexdigest()
                except OSError as exc:
                    raise RuntimeError(
                        "authoritative LEDBlinkyControls.xml is unavailable"
                    ) from exc
                if controls_digest != guard["baseline_controls_sha256"]:
                    raise RuntimeError(
                        "authoritative LEDBlinkyControls.xml changed during "
                        "physical Try"
                    )
                settings_path = (
                    self.working_directory / "Settings.ini"
                ).resolve()
                try:
                    settings_digest = hashlib.sha256(
                        settings_path.read_bytes()
                    ).hexdigest()
                except OSError as exc:
                    raise RuntimeError(
                        "authoritative Settings.ini is unavailable"
                    ) from exc
                if settings_digest != guard["baseline_settings_sha256"]:
                    raise RuntimeError(
                        "authoritative Settings.ini changed during physical Try"
                    )
                channel_mapping_path = (
                    self.working_directory.parent
                    / "configs/ledblinky/led_channels.json"
                ).resolve()
                try:
                    channel_mapping_payload = channel_mapping_path.read_bytes()
                except OSError as exc:
                    raise RuntimeError(
                        "authoritative LED channel map is unavailable"
                    ) from exc
                channel_mapping_digest = hashlib.sha256(
                    channel_mapping_payload
                ).hexdigest()
                if (
                    channel_mapping_digest
                    != guard["baseline_channel_mapping_sha256"]
                ):
                    raise RuntimeError(
                        "authoritative LED channel map changed during physical Try"
                    )
                neutral_overlay = self._physical_try_neutral_overlay(
                    registry_payload,
                    channel_mapping_payload,
                )
                guard = self.update_physical_try_guard(
                    try_id=try_id,
                    owner_token=owner_token,
                    status="restoring",
                    restore_reason=str(reason or "requested")[:120],
                )
                transaction = await self._neutral_default_restore_transaction(
                    stop_command="11",
                    neutral_overlay=neutral_overlay,
                    expected_pid=guard["canonical_pid"],
                    physical_try_owner=owner_token,
                )
                if not transaction["success"]:
                    raise RuntimeError(transaction["message"])
                self._delete_physical_try_asset(guard)
                self._remove_physical_try_guard(
                    try_id=try_id,
                    owner_token=owner_token,
                )
                self._current_game = "DEFAULT"
                self._current_selection = self._selection_record(
                    rom="DEFAULT",
                    emulator="MAME",
                )
                self._pending_game = None
                self._pending_selection = None
                self._game_lighting_active = False
                self._record_lighting_success("default")
                return {
                    "success": True,
                    "try_id": try_id,
                    "status": "restored",
                    "expires_at": guard["expires_at"],
                    "remaining_seconds": 0,
                    "restore_message": (
                        "Stopped the temporary Try, reset LEDBlinky to "
                        "DEFAULT/MAME, and applied the wizard-legend neutral "
                        f"palette to {neutral_overlay['control_count']} RGB "
                        "controls; this is the cabinet default, not an exact "
                        "pre-Try hardware snapshot."
                    ),
                }
            except Exception as exc:
                self._record_restore_failure(str(exc))
                try:
                    current = self.read_physical_try_guard(include_owner=True)
                    if (
                        current is not None
                        and current.get("try_id") == try_id
                        and current.get("owner_token") == owner_token
                    ):
                        self.update_physical_try_guard(
                            try_id=try_id,
                            owner_token=owner_token,
                            status="restore_failed",
                            restore_error=str(exc)[:500],
                        )
                except Exception:
                    logger.exception(
                        "[BlinkyProcessManager] Could not persist physical Try "
                        "restore failure"
                    )
                logger.error(
                    "[BlinkyProcessManager] Physical Try restore failed: %s",
                    exc,
                )
                return {
                    "success": False,
                    "try_id": try_id,
                    "status": "restore_failed",
                    "expires_at": (
                        guard.get("expires_at")
                        if isinstance(locals().get("guard"), dict)
                        else None
                    ),
                    "remaining_seconds": 0,
                    "restore_message": (
                        "Physical Try cleanup failed closed; the backend cannot "
                        "claim a neutral/default restore."
                    ),
                    "error": str(exc),
                }

    async def _physical_try_command_allowed(
        self,
        *,
        physical_try_owner: Optional[str],
        interrupt_physical_try: bool,
    ) -> tuple[bool, str]:
        try:
            guard = self.read_physical_try_guard(include_owner=True)
        except RuntimeError as exc:
            return False, str(exc)
        if guard is None:
            return True, "OK"
        if physical_try_owner == guard["owner_token"]:
            return True, "OK"
        expires_at = self._physical_try_datetime(
            guard["expires_at"],
            label="expires_at",
        )
        expired = datetime.now(timezone.utc) >= expires_at
        if (
            interrupt_physical_try
            or expired
            or guard.get("status") in {"restoring", "restore_failed"}
        ):
            result = await self.restore_physical_try(
                try_id=guard["try_id"],
                owner_token=guard["owner_token"],
                reason=(
                    "game_lifecycle_preemption"
                    if interrupt_physical_try
                    else "ttl_reconciliation"
                ),
            )
            if result.get("success"):
                return True, "OK"
            return False, str(result.get("restore_message") or "restore failed")
        return (
            False,
            "LEDBlinky command refused while a 15-second physical Try is active",
        )

    async def _ensure_frontend_session(self) -> Dict[str, Any]:
        """Establish the LEDBlinky FE session before game commands.

        WHY(LED-IDENTITY-1): nothing calls system_start automatically at boot,
        so game launch lighting was silently skipped behind a
        'commercial_ready' gate that could never become true. Game events now
        self-heal the session instead of assuming someone else started it.
        """
        try:
            all_processes = await asyncio.to_thread(find_ledblinky_processes)
        except Exception:
            all_processes = []
        canonical, foreign = partition_ledblinky_processes(
            all_processes,
            self.executable_path,
        )
        stale_managed_state_reconciled = self._is_running
        if foreign:
            self._is_running = False
            message = (
                "Refused to use an LEDBlinky frontend process outside the "
                "configured vendor executable path."
            )
            logger.warning("[BlinkyProcessManager] %s", message)
            return {
                "success": False,
                "message": message,
                "expected_path": str(self.executable_path),
                "canonical_processes": [],
                "foreign_processes": foreign,
                "stale_managed_state_reconciled": stale_managed_state_reconciled,
            }

        if canonical:
            self._is_running = True
            return {
                "success": True,
                "canonical_processes": canonical,
                "foreign_processes": [],
            }

        self._is_running = False
        result = await self.system_start()
        if not result.get("success"):
            logger.warning(
                "[BlinkyProcessManager] Could not establish FE session: %s",
                result.get("message"),
            )
        return result

    async def _run_cli(
        self,
        *args: str,
        timeout: float = 5.0,
        physical_try_owner: Optional[str] = None,
        interrupt_physical_try: bool = False,
        managed_asset_sha256: Optional[str] = None,
        dispatch_state: Optional[Dict[str, bool]] = None,
    ) -> tuple[bool, str]:
        """Serialize the guard check and exact vendor command across workers."""

        command = str(args[0]) if args else "unknown"
        if dispatch_state is not None:
            dispatch_state["command_dispatched"] = False
        try:
            with led_mutation_scope(
                self.working_directory.parent,
                purpose=f"LEDBlinky command {command}",
            ):
                run_args = args
                cli_animation: Optional[str] = None
                log_checkpoint: Optional[
                    tuple[tuple[int, int], int, bytes]
                ] = None
                if managed_asset_sha256 is not None:
                    try:
                        cli_animation = self._managed_animation_cli_argument(
                            command,
                            managed_asset_sha256,
                        )
                        log_checkpoint = self._vendor_log_checkpoint()
                    except RuntimeError as exc:
                        logger.warning("[BlinkyProcessManager] %s", exc)
                        return False, str(exc)
                    run_args = (cli_animation, *args[1:])

                success, message = await self._run_cli_locked(
                    *run_args,
                    timeout=timeout,
                    physical_try_owner=physical_try_owner,
                    interrupt_physical_try=interrupt_physical_try,
                    dispatch_state=dispatch_state,
                )
                if success and cli_animation is not None:
                    vendor_error = await self._new_managed_animation_log_error(
                        cli_animation,
                        log_checkpoint,
                    )
                    if vendor_error is not None:
                        logger.warning("[BlinkyProcessManager] %s", vendor_error)
                        return False, vendor_error
                return success, message
        except LEDMutationLockError as exc:
            message = str(exc)
            logger.warning("[BlinkyProcessManager] %s", message)
            return False, message

    def _managed_animation_cli_argument(
        self,
        storage_relative_path: str,
        expected_sha256: str,
    ) -> str:
        """Bind one managed storage path to its exact vendor CLI argument."""
        storage_path = str(storage_relative_path or "")
        expected_sha256 = str(expected_sha256 or "")
        if (
            storage_path != storage_path.strip()
            or "\\" in storage_path
            or re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is None
        ):
            raise RuntimeError("Managed animation asset identity is invalid")

        committed = re.fullmatch(
            r"lwa/ArcadeAssistant/aa_(?P<digest>[0-9a-f]{24})\.lwax",
            storage_path,
        )
        preview = re.fullmatch(
            r"lwa/ArcadeAssistantPreview/"
            r"aa_try_[0-9a-f]{32}_(?P<digest>[0-9a-f]{16})\.lwax",
            storage_path,
        )
        matched = committed or preview
        if matched is None or matched.group("digest") != expected_sha256[
            : len(matched.group("digest"))
        ]:
            raise RuntimeError("Managed animation asset identity is invalid")

        parts = storage_path.split("/")
        cli_argument = "/".join(parts[1:])
        lwa_root = (self.working_directory / "lwa").resolve()
        storage_asset = self.working_directory.joinpath(*parts).resolve()
        cli_asset = lwa_root.joinpath(*parts[1:]).resolve()
        try:
            storage_asset.relative_to(lwa_root)
        except ValueError as exc:
            raise RuntimeError(
                "Managed animation asset escaped the vendor lwa directory"
            ) from exc
        if storage_asset != cli_asset:
            raise RuntimeError(
                "Managed animation CLI path does not resolve to its verified asset"
            )
        try:
            payload = storage_asset.read_bytes()
        except OSError as exc:
            raise RuntimeError("Managed animation asset is unavailable") from exc
        if hashlib.sha256(payload).hexdigest() != expected_sha256:
            raise RuntimeError(
                "Managed animation asset failed readback verification"
            )
        return cli_argument

    def _vendor_log_checkpoint(
        self,
    ) -> Optional[tuple[tuple[int, int], int, bytes]]:
        log_path = self.working_directory / "LEDBlinky.log"
        try:
            with log_path.open("rb") as stream:
                stat = os.fstat(stream.fileno())
                tail_size = min(stat.st_size, MANAGED_ANIMATION_LOG_TAIL_SIZE)
                stream.seek(stat.st_size - tail_size)
                tail = stream.read(tail_size)
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise RuntimeError(
                "Managed animation vendor log is unavailable"
            ) from exc
        return (stat.st_dev, stat.st_ino), stat.st_size, tail

    def _vendor_log_since(
        self,
        checkpoint: Optional[tuple[tuple[int, int], int, bytes]],
    ) -> tuple[str, Optional[str]]:
        log_path = self.working_directory / "LEDBlinky.log"
        try:
            with log_path.open("rb") as stream:
                stat = os.fstat(stream.fileno())
                offset = 0
                if checkpoint is not None:
                    identity_before, size_before, tail_before = checkpoint
                    identity_after = (stat.st_dev, stat.st_ino)
                    if (
                        identity_before == identity_after
                        and stat.st_size >= size_before
                    ):
                        tail_offset = size_before - len(tail_before)
                        stream.seek(tail_offset)
                        if stream.read(len(tail_before)) == tail_before:
                            offset = size_before
                new_size = stat.st_size - offset
                if new_size > MANAGED_ANIMATION_LOG_READ_LIMIT:
                    return "", (
                        "LEDBlinky vendor log growth exceeded the managed "
                        "animation verification limit"
                    )
                stream.seek(offset)
                payload = stream.read(new_size)
                if len(payload) != new_size:
                    return "", (
                        "LEDBlinky vendor log changed during managed animation "
                        "verification"
                    )
        except FileNotFoundError:
            if checkpoint is None:
                return "", None
            return "", "LEDBlinky vendor log disappeared during verification"
        except OSError as exc:
            return "", f"LEDBlinky vendor log could not be read: {exc}"
        return payload.decode("utf-8-sig", errors="replace"), None

    async def _new_managed_animation_log_error(
        self,
        cli_animation: str,
        checkpoint: Optional[tuple[tuple[int, int], int, bytes]],
    ) -> Optional[str]:
        expected_asset = cli_animation.replace("\\", "/").casefold()
        for attempt in range(3):
            new_text, read_error = self._vendor_log_since(checkpoint)
            if read_error is not None:
                return (
                    "Managed animation semantic verification failed: "
                    f"{read_error}"
                )
            for raw_line in new_text.splitlines():
                normalized = raw_line.replace("\\", "/").casefold()
                reported_paths = re.findall(r"\[([^\]]+)\]", normalized)
                if not any(
                    path == expected_asset
                    or path.endswith(f"/{expected_asset}")
                    for path in reported_paths
                ):
                    continue
                marker = next(
                    (
                        candidate
                        for candidate in MANAGED_ANIMATION_LOG_ERRORS
                        if candidate in normalized
                    ),
                    None,
                )
                if marker is not None:
                    return (
                        f"LEDBlinky reported '{marker}' for managed animation "
                        f"'{cli_animation}' despite exit code 0"
                    )
            if attempt < 2:
                await asyncio.sleep(0.05)
        return None

    async def _run_cli_locked(
        self,
        *args: str,
        timeout: float = 5.0,
        physical_try_owner: Optional[str] = None,
        interrupt_physical_try: bool = False,
        dispatch_state: Optional[Dict[str, bool]] = None,
    ) -> tuple[bool, str]:
        """
        Run LEDBlinky.exe with the given arguments.
        
        Always runs with cwd set to the LEDBlinky folder so it finds configs.
        
        Returns:
            Tuple of (success: bool, message: str)
        """
        exe_path = self.executable_path
        cwd = self.working_directory

        allowed, guard_message = await self._physical_try_command_allowed(
            physical_try_owner=physical_try_owner,
            interrupt_physical_try=interrupt_physical_try,
        )
        if not allowed:
            logger.warning("[BlinkyProcessManager] %s", guard_message)
            return False, guard_message
        
        if not exe_path.exists():
            error_msg = f"LEDBlinky.exe not found at {exe_path}"
            logger.error(f"[BlinkyProcessManager] {error_msg}")
            return False, error_msg
        
        cmd = [str(exe_path), *args]
        self._last_command = " ".join(str(part) for part in cmd)
        self._last_command_at = datetime.now(timezone.utc).isoformat()
        logger.debug(f"[BlinkyProcessManager] Running: {' '.join(cmd)} (cwd={cwd})")

        process = None
        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(cwd)  # CRITICAL: Set working directory
            )
            if dispatch_state is not None:
                dispatch_state["command_dispatched"] = True
            
            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout
            )
            
            if process.returncode == 0:
                logger.debug(f"[BlinkyProcessManager] Command succeeded")
                return True, "OK"
            else:
                error = stderr.decode() if stderr else f"Exit code {process.returncode}"
                logger.warning(f"[BlinkyProcessManager] Command failed: {error}")
                return False, error

        except asyncio.CancelledError:
            if process is not None and process.returncode is None:
                process.kill()
                await process.wait()
            raise
        except asyncio.TimeoutError:
            # A secondary LEDBlinky command should always hand off to the
            # resident primary instance and exit.  Do not leave a timed-out
            # handoff process behind: it can be mistaken for the primary by
            # every later command and cause "Event Dropped" failures.
            if process.returncode is None:
                process.kill()
                await process.wait()
            logger.error(f"[BlinkyProcessManager] Command timed out after {timeout}s")
            return False, command_timeout_message(" ".join(str(arg) for arg in args), timeout)
        except Exception as e:
            logger.error(f"[BlinkyProcessManager] Command error: {e}")
            return False, str(e)

    async def _launch_primary(self) -> tuple[bool, str]:
        """Launch the long-lived FE primary without waiting for it to exit."""
        try:
            process = await asyncio.create_subprocess_exec(
                str(self.executable_path),
                "1",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
                cwd=str(self.working_directory),
            )
            await asyncio.sleep(0.35)
            if process.returncode is None:
                return True, "OK"
            return False, f"LEDBlinky FE primary exited with code {process.returncode}"
        except Exception as exc:
            logger.error("[BlinkyProcessManager] Failed to launch FE primary: %s", exc)
            return False, str(exc)

    async def _session_unavailable(self, event: str) -> Optional[Dict[str, Any]]:
        """Ensure a resident is present; describe the refusal if one cannot be.

        A command sent when no resident is listening is never acknowledged: the
        secondary hangs until _run_cli gives up. Any method that fires a command
        must ask for the session first and say so plainly when there isn't one,
        rather than spending the timeout and reporting it as a command failure.

        Returns None when the session is usable, so callers read as a guard.
        """
        session = await self._ensure_frontend_session()
        if not isinstance(session, dict) or session.get("success"):
            return None
        return {
            "success": False,
            "event": event,
            "message": session.get("message") or "LEDBlinky frontend session unavailable",
            "expected_path": str(self.executable_path),
            "foreign_processes": session.get("foreign_processes", []),
            "physical_verified": False,
        }

    async def _await_handoff_ready(self) -> tuple[bool, str]:
        """Wait until the resident actually acknowledges a command handoff.

        A replacement resident appears in the process table seconds before it
        has finished reading its configuration, and a command sent inside that
        window is never acknowledged: the secondary hangs until _run_cli gives
        up and reports "Timeout". Presence is not readiness, so prove readiness
        with a frontend-start handoff rather than guessing with a sleep.
        """
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.HANDOFF_READY_TIMEOUT_SECONDS
        attempts = 0
        while True:
            attempts += 1
            success, message = await self._run_cli("1")
            if success:
                logger.info(
                    "[BlinkyProcessManager] Handoff acknowledged after %d attempt(s)",
                    attempts,
                )
                return True, f"Handoff acknowledged after {attempts} attempt(s)"
            if loop.time() >= deadline:
                return False, (
                    "LEDBlinky started but did not acknowledge a command handoff "
                    f"within {self.HANDOFF_READY_TIMEOUT_SECONDS:.0f}s "
                    f"after {attempts} attempt(s); last result: {message}"
                )
            await asyncio.sleep(self.HANDOFF_RETRY_SECONDS)

    async def _terminate_stale_vendor_processes(self) -> Dict[str, Any]:
        """Terminate only LEDBlinky processes running from the configured vendor path."""
        matching, refused = partition_ledblinky_processes(
            find_ledblinky_processes(),
            self.executable_path,
        )

        if refused:
            return {
                "success": False,
                "message": "Refused to terminate an LEDBlinky-named process outside the configured vendor path.",
                "refused": refused,
            }

        failures = []
        terminated = []
        for entry in matching:
            pid = entry.get("pid")
            if not isinstance(pid, int):
                failures.append({"pid": pid, "message": "Missing numeric process id"})
                continue
            completed = await asyncio.to_thread(
                subprocess.run,
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if completed.returncode == 0:
                terminated.append(pid)
            else:
                failures.append(
                    {
                        "pid": pid,
                        "message": completed.stderr.strip() or completed.stdout.strip() or f"taskkill exited {completed.returncode}",
                    }
                )

        return {
            "success": not failures,
            "terminated": terminated,
            "failures": failures,
        }
    
    # =========================================================================
    # SYSTEM EVENTS (No Debounce)
    # =========================================================================
    
    async def system_start(self) -> Dict[str, Any]:
        """Serialize resident startup/recovery with every other vendor mutation."""

        try:
            with led_mutation_scope(
                self.working_directory.parent,
                purpose="LEDBlinky frontend start",
            ):
                return await self._system_start_locked()
        except LEDMutationLockError as exc:
            return {
                "success": False,
                "event": "system_start",
                "message": str(exc),
            }

    async def _system_start_locked(self) -> Dict[str, Any]:
        """
        System/Frontend Start event (Command 1).
        Called when Arcade Assistant loads.
        """
        logger.info("[BlinkyProcessManager] System Start (FE mode)")
        allowed, guard_message = await self.external_mutation_allowed()
        if not allowed:
            return {
                "success": False,
                "event": "system_start",
                "message": guard_message,
            }
        recovery = None
        _all_processes, canonical, foreign = self._process_partitions()
        if foreign:
            self._is_running = False
            return {
                "success": False,
                "event": "system_start",
                "message": (
                    "Refused to start because an LEDBlinky-named process does not "
                    "match the configured vendor executable path."
                ),
                "expected_path": str(self.executable_path),
                "foreign_processes": foreign,
                "recovery": None,
            }

        if canonical:
            # A healthy resident instance acknowledges a new FE Start command
            # and the secondary process exits.  A timeout proves the resident
            # instance cannot accept handoffs, so replace only that exact
            # vendor process and establish a clean primary.
            success, message = await self._run_cli("1")
            if not success and command_timed_out(message):
                recovery = await self._terminate_stale_vendor_processes()
                if recovery.get("success"):
                    await asyncio.sleep(0.2)
                    success, message = await self._launch_primary()
                    if success:
                        for _attempt in range(10):
                            _all_processes, canonical, foreign = self._process_partitions()
                            if canonical and not foreign:
                                break
                            await asyncio.sleep(0.1)
                        success = bool(canonical and not foreign)
                        if not success:
                            message = "Configured LEDBlinky primary was not observed"
                else:
                    message = recovery.get("message") or "Failed to terminate stale LEDBlinky process"
        else:
            success, message = await self._launch_primary()
            if success:
                for _attempt in range(10):
                    _all_processes, canonical, foreign = self._process_partitions()
                    if canonical and not foreign:
                        break
                    await asyncio.sleep(0.1)
                success = bool(canonical and not foreign)
                if not success:
                    message = "Configured LEDBlinky primary was not observed"

        if success:
            _all_processes, canonical, foreign = self._process_partitions()
            success = bool(canonical and not foreign)
            if not success:
                message = "Configured LEDBlinky primary did not remain available"
        self._is_running = bool(success and canonical)
        return {
            "success": success,
            "event": "system_start",
            "message": message,
            "recovery": recovery,
        }
    
    async def system_quit(self) -> Dict[str, Any]:
        """
        System/Frontend Quit event (Command 2).
        Called when Arcade Assistant exits.
        """
        logger.info("[BlinkyProcessManager] System Quit")
        _all_processes, canonical, foreign = self._process_partitions()
        if foreign:
            self._is_running = False
            return {
                "success": False,
                "event": "system_quit",
                "message": (
                    "Refused to stop while an LEDBlinky-named process outside the "
                    "configured vendor executable path is running."
                ),
                "expected_path": str(self.executable_path),
                "foreign_processes": foreign,
            }
        if not canonical:
            self._is_running = False
            return {
                "success": True,
                "event": "system_quit",
                "message": "No LEDBlinky frontend session was running",
                "noop": True,
            }
        success, message = await self._run_cli("2")
        self._is_running = False
        return {"success": success, "event": "system_quit", "message": message}

    async def restart_configuration(self) -> Dict[str, Any]:
        """Serialize the complete stop/reload sequence across backend workers."""

        try:
            with led_mutation_scope(
                self.working_directory.parent,
                purpose="LEDBlinky configuration restart",
            ):
                return await self._restart_configuration_locked()
        except LEDMutationLockError as exc:
            return {
                "success": False,
                "event": "configuration_restart",
                "message": str(exc),
                "physical_verified": False,
            }

    async def _restart_configuration_locked(self) -> Dict[str, Any]:
        """Replace the exact configured vendor resident so files are re-read."""

        allowed, guard_message = await self.external_mutation_allowed()
        if not allowed:
            return {
                "success": False,
                "event": "configuration_restart",
                "message": guard_message,
                "physical_verified": False,
            }
        before = find_ledblinky_processes()
        matching_before, refused = partition_ledblinky_processes(
            before,
            self.executable_path,
        )
        if refused:
            return {
                "success": False,
                "event": "configuration_restart",
                "message": (
                    "Refused to restart because an LEDBlinky-named process does not "
                    "match the configured vendor executable path."
                ),
                "expected_path": str(self.executable_path),
                "refused": refused,
                "physical_verified": False,
            }

        termination = await self._terminate_stale_vendor_processes()
        if not termination.get("success"):
            return {
                "success": False,
                "event": "configuration_restart",
                "message": termination.get("message") or "LEDBlinky termination failed",
                "expected_path": str(self.executable_path),
                "old_pids": [entry.get("pid") for entry in matching_before],
                "termination": termination,
                "physical_verified": False,
            }

        for _attempt in range(10):
            remaining, foreign = partition_ledblinky_processes(
                find_ledblinky_processes(),
                self.executable_path,
            )
            if foreign:
                return {
                    "success": False,
                    "event": "configuration_restart",
                    "message": "A foreign LEDBlinky process appeared during restart",
                    "expected_path": str(self.executable_path),
                    "foreign_processes": foreign,
                    "physical_verified": False,
                }
            if not remaining:
                break
            await asyncio.sleep(0.1)
        else:
            return {
                "success": False,
                "event": "configuration_restart",
                "message": "Configured LEDBlinky process did not exit after termination",
                "expected_path": str(self.executable_path),
                "old_pids": [entry.get("pid") for entry in matching_before],
                "termination": termination,
                "physical_verified": False,
            }

        launch_success, launch_message = await self._launch_primary()
        new_processes: list[Dict[str, Any]] = []
        foreign_after_launch: list[Dict[str, Any]] = []
        if launch_success:
            for _attempt in range(20):
                new_processes, foreign_after_launch = partition_ledblinky_processes(
                    find_ledblinky_processes(),
                    self.executable_path,
                )
                if new_processes or foreign_after_launch:
                    break
                await asyncio.sleep(0.1)
        old_pids = {entry.get("pid") for entry in matching_before}
        new_pids = {
            entry.get("pid")
            for entry in new_processes
            if isinstance(entry.get("pid"), int)
        }
        replacement_pids = new_pids - old_pids
        stable = bool(replacement_pids and not foreign_after_launch)
        if stable:
            for _attempt in range(10):
                await asyncio.sleep(0.1)
                observed, observed_foreign = partition_ledblinky_processes(
                    find_ledblinky_processes(),
                    self.executable_path,
                )
                observed_pids = {
                    entry.get("pid")
                    for entry in observed
                    if isinstance(entry.get("pid"), int)
                }
                if observed_foreign or not replacement_pids.intersection(observed_pids):
                    stable = False
                    foreign_after_launch = observed_foreign
                    break
        success = bool(launch_success and stable)
        # The caller's very next act is to send this resident a command, so a
        # restart is not finished until the resident answers one.
        handoff_ready: Optional[Dict[str, Any]] = None
        if success:
            ready, ready_message = await self._await_handoff_ready()
            handoff_ready = {"success": ready, "message": ready_message}
            success = ready
        self._is_running = success
        if success:
            result_message = "LEDBlinky configuration resident restarted"
        elif not launch_success:
            result_message = launch_message or "LEDBlinky replacement launch failed"
        elif foreign_after_launch:
            result_message = "A foreign LEDBlinky process appeared after restart"
        elif handoff_ready is not None and not handoff_ready["success"]:
            result_message = handoff_ready["message"]
        elif new_pids:
            result_message = (
                "LEDBlinky replacement did not remain running for the stability window"
            )
        else:
            result_message = "LEDBlinky replacement process was not observed"
        return {
            "success": success,
            "event": "configuration_restart",
            "message": result_message,
            "expected_path": str(self.executable_path),
            "old_pids": sorted(pid for pid in old_pids if isinstance(pid, int)),
            "new_pids": sorted(new_pids),
            "termination": termination,
            "handoff_ready": handoff_ready,
            "configuration_reloaded": success,
            "replacement_stable_ms": 1000 if stable else 0,
            "foreign_processes": foreign_after_launch,
            "physical_verified": False,
        }
    
    async def _neutral_default_restore_transaction(
        self,
        *,
        stop_command: Optional[str],
        neutral_overlay: Dict[str, Any],
        expected_pid: int,
        physical_try_owner: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Run the complete neutral DEFAULT restore without short-circuiting.

        The caller owns the cabinet-wide mutation scope. Every required
        command is still attempted after an earlier command failure so the
        cabinet gets every available opportunity to return to neutral.
        """
        command_options = (
            {"physical_try_owner": physical_try_owner}
            if physical_try_owner is not None
            else {"interrupt_physical_try": True}
        )
        command_steps = []
        if stop_command is not None:
            command_steps.append(("stop", (stop_command,)))
        command_steps.extend(
            (
                ("default", ("15", "DEFAULT", "MAME")),
                ("overlay", ("14", neutral_overlay["commands"])),
            )
        )
        results: Dict[str, Dict[str, Any]] = {}
        for name, command in command_steps:
            success, message = await self._run_cli(
                *command,
                **command_options,
            )
            results[name] = {
                "success": success,
                "message": message,
                "command": command[0],
            }

        _all, canonical, foreign = await asyncio.to_thread(
            self._process_partitions
        )
        stable_pid = (
            len(canonical) == 1
            and not foreign
            and canonical[0].get("pid") == expected_pid
        )
        success = all(result["success"] for result in results.values())
        success = success and stable_pid
        if success:
            message = (
                "LEDBlinky returned to DEFAULT/MAME and the complete neutral "
                "overlay was applied."
            )
        else:
            details = []
            if stop_command is not None and not results["stop"]["success"]:
                details.append(
                    f"Command {stop_command} failed: "
                    f"{results['stop']['message']}"
                )
            if not results["default"]["success"]:
                details.append(
                    "Command 15 DEFAULT/MAME failed: "
                    f"{results['default']['message']}"
                )
            if not results["overlay"]["success"]:
                details.append(
                    "Wizard-legend neutral overlay failed: "
                    f"{results['overlay']['message']}"
                )
            if not stable_pid:
                details.append("canonical LEDBlinky process identity changed")
            message = "; ".join(details)
        return {
            "success": success,
            "message": message,
            "commands": results,
            "canonical_pid_stable": stable_pid,
        }

    async def game_stop(
        self,
        reason: str = "game_exit",
    ) -> Dict[str, Any]:
        """
        Return cabinet lighting to the neutral DEFAULT intent.

        A real game exit first sends Command 4. Clearing a frontend selection
        is only valid outside a running game and skips Command 4.
        """
        if reason not in {"game_exit", "selection_clear"}:
            raise ValueError(f"Unsupported game-stop reason: {reason}")

        if reason == "selection_clear" and self._game_lighting_active:
            message = (
                "Selection lighting cannot be cleared while game lighting is "
                "running."
            )
            return {
                "success": False,
                "event": "game_stop",
                "message": message,
                "reason": reason,
                "lighting_mode": self._derived_lighting_mode(),
                "restore_state": "rejected",
                "restore_message": message,
                "restore_control_count": None,
                "control_count": None,
            }

        guard = self.read_physical_try_guard(include_owner=True)
        if guard is not None:
            restored = await self.restore_physical_try(
                try_id=guard["try_id"],
                owner_token=guard["owner_token"],
                reason="game_stop_preemption",
            )
            if not restored.get("success"):
                restore_message = str(
                    restored.get("restore_message") or "restore failed"
                )
                self._record_restore_failure(
                    str(restored.get("error") or restore_message)
                )
                return {
                    "success": False,
                    "event": "game_stop",
                    "message": restore_message,
                    "reason": reason,
                    "lighting_mode": self._derived_lighting_mode(),
                    "restore_state": "restore_failed",
                    "restore_message": restore_message,
                    "restore_control_count": None,
                    "control_count": None,
                    "physical_try": restored,
                }

        if not self.has_game_lighting_state():
            message = "No active game lighting"
            return {
                "success": True,
                "event": "game_stop",
                "message": message,
                "noop": True,
                "reason": reason,
                "lighting_mode": self._derived_lighting_mode(),
                "restore_state": "noop",
                "restore_message": message,
                "restore_control_count": None,
                "control_count": None,
            }

        logger.info("[BlinkyProcessManager] Game Stop")
        if self._debounce_task and not self._debounce_task.done():
            self._debounce_task.cancel()
            try:
                await self._debounce_task
            except asyncio.CancelledError:
                pass

        unavailable = await self._session_unavailable("game_stop")
        if unavailable is not None:
            restore_message = str(
                unavailable.get("message") or "LEDBlinky session unavailable"
            )
            self._record_restore_failure(restore_message)
            return {
                **unavailable,
                "event": "game_stop",
                "reason": reason,
                "lighting_mode": self._derived_lighting_mode(),
                "restore_state": "restore_failed",
                "restore_message": restore_message,
                "restore_control_count": None,
                "control_count": None,
            }

        neutral_overlay: Optional[Dict[str, Any]] = None
        try:
            with led_mutation_scope(
                self.working_directory.parent,
                purpose="Game stop neutral DEFAULT restore",
            ):
                _all, canonical, foreign = await asyncio.to_thread(
                    self._process_partitions
                )
                if len(canonical) != 1 or foreign:
                    raise RuntimeError(
                        "canonical LEDBlinky process identity is not stable "
                        "before game stop"
                    )
                expected_pid = canonical[0].get("pid")
                if not isinstance(expected_pid, int):
                    raise RuntimeError(
                        "canonical LEDBlinky process identity is invalid"
                    )

                registry_path = (
                    self.working_directory.parent
                    / "configs/ledblinky/commercial_preferences.json"
                ).resolve()
                channel_mapping_path = (
                    self.working_directory.parent
                    / "configs/ledblinky/led_channels.json"
                ).resolve()
                try:
                    registry_payload = registry_path.read_bytes()
                    channel_mapping_payload = channel_mapping_path.read_bytes()
                except OSError as exc:
                    raise RuntimeError(
                        "authoritative neutral DEFAULT sources are unavailable"
                    ) from exc
                neutral_overlay = self._physical_try_neutral_overlay(
                    registry_payload,
                    channel_mapping_payload,
                )
                transaction = (
                    await self._neutral_default_restore_transaction(
                        stop_command=(
                            "4" if reason == "game_exit" else None
                        ),
                        neutral_overlay=neutral_overlay,
                        expected_pid=expected_pid,
                    )
                )
        except (LEDMutationLockError, RuntimeError) as exc:
            restore_message = str(exc)
            self._record_restore_failure(restore_message)
            logger.error(
                "[BlinkyProcessManager] Game stop neutral restore failed: %s",
                exc,
            )
            return {
                "success": False,
                "event": "game_stop",
                "message": restore_message,
                "reason": reason,
                "lighting_mode": self._derived_lighting_mode(),
                "restore_state": "restore_failed",
                "restore_message": restore_message,
                "restore_control_count": (
                    neutral_overlay["control_count"]
                    if neutral_overlay is not None
                    else None
                ),
                "control_count": (
                    neutral_overlay["control_count"]
                    if neutral_overlay is not None
                    else None
                ),
            }

        if transaction["success"]:
            self._current_game = None
            self._pending_game = None
            self._current_selection = None
            self._pending_selection = None
            self._game_lighting_active = False
            self._record_lighting_success("default")
            restore_state = "restored"
        else:
            self._record_restore_failure(transaction["message"])
            restore_state = "restore_failed"
        return {
            **transaction,
            "event": "game_stop",
            "reason": reason,
            "lighting_mode": self._derived_lighting_mode(),
            "restore_state": restore_state,
            "restore_message": transaction["message"],
            "restore_control_count": neutral_overlay["control_count"],
            "control_count": neutral_overlay["control_count"],
            "neutral_overlay": {
                "control_count": neutral_overlay["control_count"],
                "mapped_outputs": neutral_overlay["mapped_outputs"],
            },
        }
    
    async def all_off(
        self,
        controller_ids: Optional[Iterable[Any]] = None,
    ) -> Dict[str, Any]:
        """
        Turn every LED-Wiz port off without changing frontend lifecycle mode.

        A cabinet can run several LED-Wiz boards. Command 14 without an
        "LW,board" prefix only reaches the default board, so an unaddressed
        all-off leaves the other boards lit while still reporting success.
        Pass the controllers the channel map can light and every one of them
        gets cleared. Callers with no mapping to hand fall back to the
        unaddressed form, and the returned "controllers" list says which
        boards were actually named.
        """
        logger.info("[BlinkyProcessManager] All Off")
        unavailable = await self._session_unavailable("all_off")
        if unavailable is not None:
            return unavailable
        boards = self._normalize_controller_ids(controller_ids)
        ports = range(1, PORTS_PER_LEDWIZ + 1)
        if boards:
            commands = "|".join(
                f"LW,{board},{port},0" for board in boards for port in ports
            )
        else:
            commands = "|".join(f"{port},0" for port in ports)
        success, message = await self._run_cli("14", commands, timeout=10.0)
        return {
            "success": success,
            "event": "all_off",
            "message": message,
            "controllers": boards,
        }

    @classmethod
    def _normalize_controller_ids(
        cls,
        controller_ids: Optional[Iterable[Any]],
    ) -> List[int]:
        if not controller_ids:
            return []
        return sorted({
            cls.normalize_controller_id(value)
            for value in controller_ids
            if value is not None
        })

    @staticmethod
    def _split_rgb_component(logical_id: str) -> tuple[str, Optional[str]]:
        value = str(logical_id or "").strip().lower()
        for component in RGB_COMPONENTS:
            suffix = f".{component}"
            if value.endswith(suffix):
                return value[: -len(suffix)], component
        return value, None

    @staticmethod
    def _parse_hex_color(color: str) -> tuple[int, int, int]:
        value = str(color or "").strip().lstrip("#")
        if len(value) == 3:
            value = "".join(ch * 2 for ch in value)
        if not re.fullmatch(r"[0-9a-fA-F]{6}", value):
            raise ValueError(f"Invalid solid color: {color}")
        return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)

    @staticmethod
    def _rgb_to_ledwiz_intensity(value: int) -> int:
        return max(0, min(48, round((max(0, min(255, int(value))) / 255) * 48)))

    @staticmethod
    def normalize_controller_id(raw_device_id: Any, fallback_id: int = 1) -> int:
        value = str(raw_device_id or "").strip()
        if value.isdigit():
            return max(1, int(value))
        ledwiz_match = re.fullmatch(r"ledwiz_(\d+)", value.lower())
        if ledwiz_match:
            return int(ledwiz_match.group(1)) + 1
        generic_match = re.search(r"(\d+)$", value)
        if generic_match:
            return max(1, int(generic_match.group(1)))
        return max(1, int(fallback_id))

    @classmethod
    def _physical_try_neutral_overlay(
        cls,
        registry_payload: bytes,
        channel_mapping_payload: bytes,
    ) -> Dict[str, Any]:
        """Build one direct-port neutral write from the immutable wizard map."""
        try:
            registry = json.loads(registry_payload.decode("utf-8-sig"))
            channel_document = json.loads(
                channel_mapping_payload.decode("utf-8-sig")
            )
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RuntimeError(
                "Neutral DEFAULT sources are unreadable or corrupt"
            ) from exc

        preferences = registry.get("preferences")
        baseline = (
            preferences.get("global:global")
            if isinstance(preferences, dict)
            else None
        )
        draft = baseline.get("draft") if isinstance(baseline, dict) else None
        raw_controls = draft.get("controls") if isinstance(draft, dict) else None
        channels = channel_document.get("channels")
        if not isinstance(raw_controls, list) or not isinstance(channels, dict):
            raise RuntimeError("Neutral DEFAULT sources are incomplete")

        expected_controls = {
            *(
                f"p{player}.button{button}"
                for player in (1, 2)
                for button in range(1, 9)
            ),
            *(f"p{player}.{control}" for player in (1, 2) for control in ("start", "coin")),
            "mouse.left",
            "mouse.right",
            "aux.1",
            "aux.2",
        }
        colors: Dict[str, str] = {}
        for raw_control in raw_controls:
            if not isinstance(raw_control, dict):
                raise RuntimeError("Neutral DEFAULT control is invalid")
            control_id = str(raw_control.get("control_id") or "").strip().lower()
            color = str(raw_control.get("color") or "").strip().upper()
            if (
                control_id in colors
                or control_id not in expected_controls
                or re.fullmatch(r"#[0-9A-F]{6}", color) is None
            ):
                raise RuntimeError("Neutral DEFAULT control is invalid")
            colors[control_id] = color
        if set(colors) != expected_controls:
            raise RuntimeError("Neutral DEFAULT does not contain all cabinet controls")

        def endpoint(raw: Any) -> tuple[int, int]:
            if not isinstance(raw, dict):
                raise RuntimeError("Wizard RGB endpoint is missing")
            raw_port = raw.get("channel")
            if (
                not isinstance(raw_port, int)
                or isinstance(raw_port, bool)
                or raw_port < 1
                or raw_port > PORTS_PER_LEDWIZ
            ):
                raise RuntimeError("Wizard RGB endpoint is invalid")
            raw_device = str(raw.get("device_id") or "").strip()
            if raw_device.isdigit():
                controller_id = int(raw_device)
            else:
                match = re.fullmatch(r"ledwiz_(\d+)", raw_device.casefold())
                if match is None:
                    raise RuntimeError("Wizard RGB controller is invalid")
                controller_id = int(match.group(1)) + 1
            if controller_id < 1 or controller_id > 32:
                raise RuntimeError("Wizard RGB controller is invalid")
            return controller_id, raw_port

        global_owners: Dict[tuple[int, int], set[str]] = {}
        for binding_id, raw_endpoint in channels.items():
            if re.fullmatch(r".+\.(red|green|blue)", str(binding_id)) is None:
                continue
            try:
                resolved = endpoint(raw_endpoint)
            except RuntimeError:
                continue
            global_owners.setdefault(resolved, set()).add(str(binding_id))

        def triplet(
            control_id: str,
            *,
            required: bool,
        ) -> Optional[Dict[str, tuple[int, int]]]:
            resolved: Dict[str, tuple[int, int]] = {}
            try:
                for component in RGB_COMPONENTS:
                    resolved[component] = endpoint(
                        channels.get(f"{control_id}.{component}")
                    )
            except RuntimeError:
                if required:
                    raise
                return None
            endpoints = set(resolved.values())
            unaliased = all(
                len(global_owners.get(value, set())) == 1
                for value in endpoints
            )
            if len(endpoints) != 3 or not unaliased:
                if required:
                    raise RuntimeError(
                        f"Wizard RGB triplet is invalid: {control_id}"
                    )
                return None
            return resolved

        grounded = {
            control_id: triplet(control_id, required=True)
            for control_id in colors
        }
        trackball = triplet("trackball", required=False)
        if trackball is not None:
            colors["trackball"] = PHYSICAL_TRY_TRACKBALL_COLOR
            grounded["trackball"] = trackball

        assignments: Dict[tuple[int, int], int] = {}
        for control_id, color in colors.items():
            red, green, blue = cls._parse_hex_color(color)
            intensities = dict(
                zip(
                    RGB_COMPONENTS,
                    (
                        cls._rgb_to_ledwiz_intensity(red),
                        cls._rgb_to_ledwiz_intensity(green),
                        cls._rgb_to_ledwiz_intensity(blue),
                    ),
                )
            )
            for component, resolved in grounded[control_id].items():
                if resolved in assignments:
                    raise RuntimeError("Neutral DEFAULT RGB endpoints overlap")
                assignments[resolved] = intensities[component]

        commands = "|".join(
            f"LW,{controller_id},{port},{intensity}"
            for (controller_id, port), intensity in sorted(assignments.items())
        )
        if not commands:
            raise RuntimeError("Neutral DEFAULT resolves to no RGB outputs")
        return {
            "commands": commands,
            "control_count": len(colors),
            "mapped_outputs": len(assignments),
        }

    async def set_mapped_solid_color(self, color: str, channels: Dict[str, Any]) -> Dict[str, Any]:
        red, green, blue = self._parse_hex_color(color)
        intensities = {
            "red": self._rgb_to_ledwiz_intensity(red),
            "green": self._rgb_to_ledwiz_intensity(green),
            "blue": self._rgb_to_ledwiz_intensity(blue),
        }
        assignments: Dict[tuple[int, int], int] = {}
        for logical_id, entry in (channels or {}).items():
            if not isinstance(entry, dict):
                continue
            _base_id, component = self._split_rgb_component(logical_id)
            if component not in intensities:
                continue
            try:
                port = int(entry.get("channel"))
            except (TypeError, ValueError):
                continue
            if port < 1:
                continue
            controller_id = self.normalize_controller_id(entry.get("device_id"))
            assignments[(controller_id, port)] = intensities[component]

        if not assignments:
            return {
                "success": False,
                "event": "solid_color",
                "message": "No calibrated RGB LED channels are available for a solid-color write.",
                "color": color,
                "mapped_outputs": 0,
            }

        # Asked for only once there is something to write, so a no-op paint
        # never starts a resident just to be told there is nothing to do.
        unavailable = await self._session_unavailable("solid_color")
        if unavailable is not None:
            return {**unavailable, "color": color, "mapped_outputs": len(assignments)}

        commands = "|".join(
            f"LW,{controller_id},{port},{intensity}"
            for (controller_id, port), intensity in sorted(assignments.items())
        )
        success, message = await self._run_cli("14", commands, timeout=10.0)
        return {
            "success": success,
            "event": "solid_color",
            "message": message,
            "color": color,
            "mapped_outputs": len(assignments),
            "controllers": sorted({controller_id for controller_id, _port in assignments}),
        }
    
    # =========================================================================
    # GAME SELECTION (Debounced)
    # =========================================================================
    
    async def game_selected(
        self, 
        rom: str, 
        emulator: str = "MAME",
        selection: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Game Selected event - DEBOUNCED.
        
        Called when user scrolls/hovers over a game in the UI.
        Uses a 250ms debounce timer to avoid process spam.
        
        Flow:
        1. User scrolls to Game A -> Timer starts
        2. User scrolls to Game B (100ms later) -> Cancel timer, restart
        3. User pauses on Game B -> Timer expires -> Fire CLI command
        """
        emulator = self._coerce_emulator(emulator)
        logger.debug(f"[BlinkyProcessManager] Game selected: {rom} ({emulator}) - debouncing")

        # Store the pending game
        self._pending_game = (rom, emulator)
        self._pending_selection = self._selection_record(
            rom=rom,
            emulator=emulator,
            selection=selection or self._next_selection,
        )
        self._next_selection = None
        
        # Cancel any existing debounce timer
        if self._debounce_task and not self._debounce_task.done():
            self._debounce_task.cancel()
            try:
                await self._debounce_task
            except asyncio.CancelledError:
                pass
        
        # Start new debounce timer
        self._debounce_task = asyncio.create_task(
            self._debounced_game_select()
        )
        
        return {
            "success": True,
            "event": "game_selected",
            "rom": rom,
            "emulator": emulator,
            "status": "debouncing",
            "debounce_ms": self.DEBOUNCE_MS
        }
    
    async def _debounced_game_select(self):
        """Internal: Execute the game select after debounce period."""
        try:
            await asyncio.sleep(self.DEBOUNCE_MS / 1000.0)
            
            if self._pending_game:
                rom, emulator = self._pending_game
                logger.info(f"[BlinkyProcessManager] Debounce fired: {rom} ({emulator})")

                session = await self._ensure_frontend_session()
                if isinstance(session, dict) and not session.get("success"):
                    logger.warning(
                        "[BlinkyProcessManager] Game selection lighting refused: %s",
                        session.get("message"),
                    )
                    return
                # Command 15: Set Game (light controls only, no speech/animation)
                success, message = await self._run_cli("15", rom, emulator)
                
                if success:
                    self._current_game = rom
                    self._current_selection = dict(
                        self._pending_selection
                        or self._selection_record(rom=rom, emulator=emulator)
                    )
                    self._last_selection = dict(self._current_selection)
                    self._record_lighting_success(
                        "default"
                        if self._is_default_selection(rom)
                        else "preview"
                    )
                    
        except asyncio.CancelledError:
            logger.debug("[BlinkyProcessManager] Debounce cancelled (user still scrolling)")

    async def show_game_controls(
        self,
        rom: str,
        emulator: str = "MAME",
        selection: Optional[Dict[str, Any]] = None,
        physical_try_owner: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Immediately light a game's controls with command 15."""
        emulator = self._coerce_emulator(emulator)
        selection_context = selection or self._next_selection
        self._next_selection = None

        if self._debounce_task and not self._debounce_task.done():
            self._debounce_task.cancel()
        self._pending_game = None
        self._pending_selection = None

        unavailable = await self._session_unavailable("show_game_controls")
        if unavailable is not None:
            return {**unavailable, "rom": rom, "emulator": emulator, "emulator_lane": emulator}

        success, message = await self._run_cli(
            "15",
            rom,
            emulator,
            physical_try_owner=physical_try_owner,
        )
        if success:
            self._current_game = rom
            self._current_selection = self._selection_record(
                rom=rom,
                emulator=emulator,
                selection=selection_context,
            )
            self._last_selection = dict(self._current_selection)
            self._record_lighting_success(
                "default"
                if self._is_default_selection(rom)
                else "preview"
            )

        return {
            "success": success,
            "event": "show_game_controls",
            "rom": rom,
            "emulator": emulator,
            "emulator_lane": emulator,
            "selection": self._current_selection if success else None,
            "message": message,
            "physical_verified": False,
        }
    
    # =========================================================================
    # GAME LAUNCH (Immediate, No Debounce)
    # =========================================================================
    
    async def game_launch(
        self, 
        rom: str, 
        emulator: str = "MAME",
        selection: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Game Launch event - IMMEDIATE (no debounce).
        
        Called when a game is actually being launched.
        Triggers full LEDBlinky game start (lighting + optional speech/animation).
        """
        emulator = self._coerce_emulator(emulator)
        logger.info(f"[BlinkyProcessManager] Game Launch: {rom} ({emulator})")
        selection_context = selection or self._next_selection
        self._next_selection = None

        # Cancel any pending debounce
        if self._debounce_task and not self._debounce_task.done():
            self._debounce_task.cancel()
            self._pending_game = None
            self._pending_selection = None

        unavailable = await self._session_unavailable("game_launch")
        if unavailable is not None:
            return {**unavailable, "rom": rom, "emulator": emulator}
        # Fire immediately with rom and emulator
        success, message = await self._run_cli(
            rom,
            emulator,
            interrupt_physical_try=True,
        )
        
        if success:
            self._current_game = rom
            self._pending_game = None
            self._current_selection = self._selection_record(
                rom=rom,
                emulator=emulator,
                selection=selection_context,
            )
            self._last_selection = dict(self._current_selection)
            self._pending_selection = None
            self._game_lighting_active = True
            self._record_lighting_success("running")
        
        return {
            "success": success,
            "event": "game_launch",
            "rom": rom,
            "emulator": emulator,
            "message": message
        }
    
    # =========================================================================
    # ANIMATIONS
    # =========================================================================
    
    async def play_animation(
        self, 
        animation_name: str,
        single_loop: bool = False,
        no_clear: bool = False,
        cabinet_leds: bool = False,
        physical_try_owner: Optional[str] = None,
        managed_asset_sha256: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Play an LED animation (.lwax file).
        """
        logger.info(f"[BlinkyProcessManager] Play animation: {animation_name}")
        dispatch_state = (
            {"command_dispatched": False}
            if managed_asset_sha256 is not None
            else None
        )
        unavailable = await self._session_unavailable("animation_play")
        if unavailable is not None:
            if dispatch_state is None:
                return unavailable
            return {**unavailable, **dispatch_state}

        args = [animation_name]
        if single_loop:
            args.append("S")  # SingleLoop option
        if no_clear:
            args.append("N")  # Preserve the commercial engine's current LED state.
        if cabinet_leds:
            args.append("C")
        
        success, message = await self._run_cli(
            *args,
            physical_try_owner=physical_try_owner,
            managed_asset_sha256=managed_asset_sha256,
            dispatch_state=dispatch_state,
        )
        result = {
            "success": success,
            "event": "animation_play",
            "animation": animation_name,
            "message": message
        }
        if dispatch_state is not None:
            result.update(dispatch_state)
        return result
    
    async def stop_animation(
        self,
        no_clear: bool = False,
        cabinet_leds: bool = False,
        physical_try_owner: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Stop the current animation (Command 11).
        """
        logger.info("[BlinkyProcessManager] Stop animation")
        unavailable = await self._session_unavailable("animation_stop")
        if unavailable is not None:
            return unavailable
        args = ["11"]
        if no_clear:
            args.append("N")
        if cabinet_leds:
            args.append("C")
        success, message = await self._run_cli(
            *args,
            physical_try_owner=physical_try_owner,
        )
        return {"success": success, "event": "animation_stop", "message": message}

    async def run_guarded_lifecycle_command(
        self,
        *args: str,
        timeout: float = 5.0,
    ) -> tuple[bool, str]:
        """Run a real game lifecycle command after preempting physical Try."""
        return await self._run_cli(
            *args,
            timeout=timeout,
            interrupt_physical_try=True,
        )

    async def external_mutation_allowed(self) -> tuple[bool, str]:
        """Gate durable vendor writes that would change Try restore intent."""
        return await self._physical_try_command_allowed(
            physical_try_owner=None,
            interrupt_physical_try=False,
        )

    async def stop_effects(
        self,
        controller_ids: Optional[Iterable[Any]] = None,
    ) -> Dict[str, Any]:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 5.0
        mutation_error = None

        with ExitStack() as ownership:
            while True:
                try:
                    ownership.enter_context(
                        led_mutation_scope(
                            self.working_directory.parent,
                            purpose="LEDBlinky effects stop",
                        )
                    )
                    break
                except LEDMutationLockError as exc:
                    remaining = deadline - loop.time()
                    if remaining <= 0:
                        mutation_error = (
                            "Timed out after 5 seconds waiting for the active "
                            f"LEDBlinky mutation to finish: {exc}"
                        )
                        break
                    await asyncio.sleep(min(0.05, remaining))

            if mutation_error is None:
                # The command helpers keep their Physical Try checks. Their
                # nested mutation scopes reuse this task's one lease owner.
                pre_clear = await self.all_off(controller_ids)
                animation = await self.stop_animation()
                final_clear = await self.all_off(controller_ids)

        if mutation_error is not None:
            boards = self._normalize_controller_ids(controller_ids)
            pre_clear = {
                "success": False,
                "event": "all_off",
                "message": mutation_error,
                "controllers": boards,
            }
            animation = {
                "success": False,
                "event": "animation_stop",
                "message": mutation_error,
            }
            final_clear = {
                "success": False,
                "event": "all_off",
                "message": mutation_error,
                "controllers": boards,
            }

        cleared = bool(pre_clear.get("success") or final_clear.get("success"))
        warning = None
        if not animation.get("success"):
            animation_failure = animation.get("message") or "failure"
            if cleared:
                warning = (
                    f"Animation stop reported {animation_failure}, "
                    "but all-off was sent to the LED-Wiz outputs."
                )
            else:
                warning = f"Animation stop reported {animation_failure}."

        if cleared:
            message = "Effects stopped and LED outputs cleared."
        else:
            pre_clear_failure = pre_clear.get("message") or "unknown failure"
            final_clear_failure = final_clear.get("message") or "unknown failure"
            message = (
                "LED output clear failed "
                f"(pre-clear: {pre_clear_failure}; "
                f"final clear: {final_clear_failure})"
            )

        return {
            "success": cleared,
            "event": "effects_stop",
            "cleared": cleared,
            "message": message,
            "warning": warning,
            "pre_clear": pre_clear,
            "animation": animation,
            "all_off": final_clear,
        }
    
    # =========================================================================
    # DIRECT PORT CONTROL
    # =========================================================================
    
    async def set_port(
        self, 
        port: int, 
        intensity: int = 48,
        controller_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Set a specific LED port intensity (Command 14).
        
        Args:
            port: Port number (1-based)
            intensity: 0-48 (0=off, 48=max)
        """
        intensity = max(0, min(48, intensity))
        logger.debug(f"[BlinkyProcessManager] Set port {port} -> {intensity}")
        
        unavailable = await self._session_unavailable("set_port")
        if unavailable is not None:
            return {**unavailable, "port": port, "intensity": intensity}

        command = (
            f"LW,{controller_id},{port},{intensity}"
            if controller_id is not None
            else f"{port},{intensity}"
        )
        success, message = await self._run_cli("14", command)
        return {
            "success": success,
            "event": "set_port",
            "port": port,
            "intensity": intensity,
            "message": message
        }
    
    async def flash_port(
        self,
        port: int,
        intensity: int = 48,
        duration_ms: int = 500,
        controller_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Flash a port briefly then turn it off.
        """
        result = await self.set_port(port, intensity, controller_id=controller_id)
        
        if result["success"]:
            async def _auto_off():
                await asyncio.sleep(duration_ms / 1000.0)
                await self.set_port(port, 0, controller_id=controller_id)
            
            asyncio.create_task(_auto_off())
            result["duration_ms"] = duration_ms
        
        return result
    
    # =========================================================================
    # STATUS
    # =========================================================================

    @staticmethod
    def _selection_record(
        *,
        rom: str,
        emulator: str,
        selection: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        record = dict(selection or {})
        record.update(
            {
                "rom": rom,
                "emulator": emulator,
                "emulator_lane": emulator,
                "source": record.get("source") or "direct",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )
        record.setdefault("title", None)
        record.setdefault("platform", None)
        record.setdefault("game_id", None)
        return record

    def note_selection(self, selection: Dict[str, Any]) -> None:
        """Attach resolved metadata to the next unchanged lifecycle call."""
        self._next_selection = dict(selection or {})

    @staticmethod
    def _is_default_selection(value: Any) -> bool:
        return str(value or "").strip().casefold() == "default"

    def _derived_lighting_mode(self) -> str:
        """Return live mode while keeping restore failures sticky."""
        if self._lighting_mode == "restore_failed":
            return "restore_failed"
        if self._game_lighting_active:
            mode = "running"
        elif (
            self._pending_game is not None
            and not self._is_default_selection(self._pending_game[0])
        ) or (
            self._current_game is not None
            and not self._is_default_selection(self._current_game)
        ):
            mode = "preview"
        else:
            mode = "default"
        self._lighting_mode = mode
        return mode

    def _record_lighting_success(self, mode: str) -> None:
        """Persist a confirmed lighting mode and clear stale restore errors."""
        if mode not in {"default", "preview", "running"}:
            raise ValueError(f"Unsupported lighting mode: {mode}")
        self._lighting_mode = mode
        self._last_restore_error = None

    def _record_restore_failure(self, error: Any) -> None:
        """Keep an incomplete restore visible until a later success."""
        self._lighting_mode = "restore_failed"
        self._last_restore_error = str(error or "restore failed")[:1000]
    
    def get_status(self) -> Dict[str, Any]:
        """Get current manager status including config migration info."""
        all_processes, canonical_processes, foreign_processes = self._process_partitions()
        stale_managed_state_reconciled = bool(
            self._is_running and not canonical_processes
        )
        if stale_managed_state_reconciled:
            self._is_running = False
        process_running = bool(canonical_processes)
        return {
            "available": self.is_available,
            "executable_path": str(self.executable_path),
            "expected_path": str(self.executable_path),
            "working_directory": str(self.working_directory),
            "is_running": process_running,
            "managed_is_running": self._is_running,
            "process_running": process_running,
            "processes": canonical_processes,
            "canonical_processes": canonical_processes,
            "foreign_processes": foreign_processes,
            "foreign_process_running": bool(foreign_processes),
            "all_processes": all_processes,
            "stale_managed_state_reconciled": stale_managed_state_reconciled,
            "current_game": self._current_game,
            "current_selection": self._current_selection,
            "last_selection": self._last_selection,
            "game_lighting_active": self._game_lighting_active,
            "lighting_mode": self._derived_lighting_mode(),
            "last_restore_error": self._last_restore_error,
            "has_pending_selection": self._pending_game is not None,
            "pending_selection": self._pending_game[0] if self._pending_game else None,
            "pending_selection_record": self._pending_selection,
            "last_command": self._last_command,
            "last_command_at": self._last_command_at,
            "debounce_ms": self.DEBOUNCE_MS,
            "config_migrated": self._config_migrated,
            "config_errors": self._config_errors
        }

    def has_game_lighting_state(self) -> bool:
        current_preview = (
            self._current_game is not None
            and not self._is_default_selection(self._current_game)
        )
        pending_preview = (
            self._pending_game is not None
            and not self._is_default_selection(self._pending_game[0])
        )
        return bool(
            self._game_lighting_active
            or current_preview
            or pending_preview
        )


# =============================================================================
# LEGACY COMPATIBILITY: BlinkyService
# =============================================================================
# Keep the original class name for backwards compatibility with existing code

class BlinkyService:
    """
    Legacy wrapper for backwards compatibility.
    Delegates to BlinkyProcessManager singleton.
    """
    
    MIN_INTENSITY = 0
    MAX_INTENSITY = 48
    
    @classmethod
    def _manager(cls) -> BlinkyProcessManager:
        return BlinkyProcessManager.get_instance()
    
    @classmethod
    def get_executable_path(cls) -> Path:
        return cls._manager().executable_path
    
    @classmethod
    def is_available(cls) -> bool:
        return cls._manager().is_available

    @classmethod
    def normalize_controller_id(cls, raw_device_id: Any, fallback_id: int = 1) -> int:
        return BlinkyProcessManager.normalize_controller_id(raw_device_id, fallback_id)

    @classmethod
    async def set_port(
        cls,
        port: int,
        intensity: int = 48,
        controller_id: Optional[int] = None,
    ) -> dict:
        return await cls._manager().set_port(
            port,
            intensity,
            controller_id=controller_id,
        )
    
    @classmethod
    async def flash_port(
        cls,
        port: int,
        intensity: int = 48,
        duration_ms: int = 500,
        controller_id: Optional[int] = None,
    ) -> dict:
        return await cls._manager().flash_port(
            port,
            intensity,
            duration_ms,
            controller_id=controller_id,
        )
    
    @classmethod
    async def all_off(cls, controller_ids: Optional[Iterable[Any]] = None) -> dict:
        return await cls._manager().all_off(controller_ids)

    @classmethod
    async def system_start(cls) -> dict:
        return await cls._manager().system_start()

    @classmethod
    async def stop_effects(cls, controller_ids: Optional[Iterable[Any]] = None) -> dict:
        return await cls._manager().stop_effects(controller_ids)

    @classmethod
    async def set_mapped_solid_color(cls, color: str, channels: Dict[str, Any]) -> dict:
        return await cls._manager().set_mapped_solid_color(color, channels)
    
    @classmethod
    async def set_game(cls, game_name: str) -> dict:
        return await cls._manager().game_launch(game_name)

    @classmethod
    async def show_game_controls(
        cls,
        rom: str,
        emulator: str = "MAME",
        selection: Optional[Dict[str, Any]] = None,
    ) -> dict:
        return await cls._manager().show_game_controls(
            rom,
            emulator,
            selection=selection,
        )
    
    @classmethod
    async def test_all_ports(cls, port_count: int = 32, delay_ms: int = 100) -> dict:
        manager = cls._manager()
        results = []
        
        for port in range(1, port_count + 1):
            result = await manager.flash_port(port, intensity=48, duration_ms=delay_ms)
            results.append(result)
            await asyncio.sleep(delay_ms / 1000.0)
        
        await manager.all_off()
        
        return {
            "success": all(r["success"] for r in results),
            "ports_tested": port_count,
            "results": results
        }
    
    @classmethod
    def get_status(cls) -> dict:
        return cls._manager().get_status()
