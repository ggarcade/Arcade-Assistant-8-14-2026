from fastapi import FastAPI, Request, APIRouter
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import os
import re
import sys
import platform
import uvicorn
from contextlib import asynccontextmanager
import asyncio
from pathlib import Path
import time
import json
import logging as _logging
import structlog
from datetime import datetime
from glob import glob as _glob
from typing import Any, Dict, List, Optional

# ── Secrets vault (DPAPI — must load before any router reads env) ──────────
try:
    from secrets_loader import load_secrets as _load_vault_secrets
    _VAULT_AVAILABLE = True
except ImportError:
    _VAULT_AVAILABLE = False

# CRITICAL: Load .env BEFORE any imports that depend on AA_DRIVE_ROOT
# The a_drive_paths module evaluates AA_DRIVE_ROOT at import time!
def load_env_file():
    env_file = Path(__file__).parent.parent / '.env'
    if env_file.exists():
        with open(env_file, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    os.environ.setdefault(key.strip(), value.strip())

load_env_file()

# ── Load Tier 1 secrets from DPAPI vault ───────────────────────────────────
if _VAULT_AVAILABLE:
    _vault_loaded = _load_vault_secrets()
    if not _vault_loaded:
        _logging.getLogger("aa.startup").warning(
            "DPAPI vault not loaded — Supabase/fleet operations will use "
            ".env values only. Run 'python encrypt_secrets.py' to initialize "
            "the vault on this machine."
        )
else:
    _logging.getLogger("aa.startup").warning(
        "secrets_loader not found — running without DPAPI vault. "
        "Expected at: <AA_DRIVE_ROOT>/Arcade Assistant Local/secrets_loader.py"
    )

logger = _logging.getLogger("aa.startup")
structured_startup_logger = structlog.get_logger("aa.startup")


# ── Quiet the /health access-log firehose ──────────────────────────────────
# WHY: the Electron overlay and start-aa.bat health gates poll GET /health
# continuously; at that rate the "200 OK" access lines grew backend.log to
# 116 MB in a single session (seen 2026-07-15), burying real errors under
# millions of identical lines. Drop ONLY successful health-probe access lines.
# Failed probes (4xx/5xx) and every other route still log, so real problems
# stay loud (CODE_STANDARD Rule 1 — fail loud).
class _HealthProbeAccessFilter(_logging.Filter):
    # Match the request-line exactly (path + " HTTP") so unrelated routes such
    # as /api/doc/health-routes keep logging normally.
    _HEALTH_REQUESTS = ('/health HTTP', '/healthz HTTP')
    _SUCCESS_CODES = ('200', '204', '304')

    def filter(self, record: "_logging.LogRecord") -> bool:
        try:
            message = record.getMessage()
        except Exception:
            # Never let the noise filter itself swallow a line it can't parse.
            return True
        if not any(req in message for req in self._HEALTH_REQUESTS):
            return True
        # Keep failed health probes so an unhealthy backend is still visible.
        status_fragment = message.rsplit('"', 1)[-1].lstrip()
        return not any(status_fragment.startswith(code) for code in self._SUCCESS_CODES)


_HEALTH_PROBE_ACCESS_FILTER = _HealthProbeAccessFilter()


class _SensitiveValueFilter(_logging.Filter):
    """Redact credentials before any handler formats or persists a record."""

    _PATTERNS = (
        re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),
        re.compile(r"sb_secret_[A-Za-z0-9_-]+"),
        re.compile(r"(?i)(apikey=)[^&\s\"']+"),
        re.compile(r'(?i)(\"access_token\"\s*:\s*\")[^\"]+'),
        re.compile(r"(?i)(authorization:\s*bearer\s+)[^\s,;]+"),
    )

    @classmethod
    def redact(cls, message: str) -> str:
        redacted = message
        for index, pattern in enumerate(cls._PATTERNS):
            if index in {2, 3, 4}:
                redacted = pattern.sub(r"\1[REDACTED]", redacted)
            else:
                redacted = pattern.sub("[REDACTED]", redacted)
        return redacted

    def filter(self, record: "_logging.LogRecord") -> bool:
        try:
            message = record.getMessage()
        except Exception:
            return True
        redacted = self.redact(message)
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True


_SENSITIVE_VALUE_FILTER = _SensitiveValueFilter()


def _install_health_probe_access_filter() -> None:
    access_logger = _logging.getLogger("uvicorn.access")
    existing_logger_filters = tuple(access_logger.filters)
    if not any(isinstance(filter_obj, _HealthProbeAccessFilter) for filter_obj in existing_logger_filters):
        access_logger.addFilter(_HEALTH_PROBE_ACCESS_FILTER)

    for handler in tuple(access_logger.handlers):
        existing_handler_filters = tuple(handler.filters)
        if any(isinstance(filter_obj, _HealthProbeAccessFilter) for filter_obj in existing_handler_filters):
            continue
        handler.addFilter(_HEALTH_PROBE_ACCESS_FILTER)


def _install_sensitive_value_filter() -> None:
    logger_names = ("", "uvicorn", "uvicorn.access", "uvicorn.error", "realtime")
    for logger_name in logger_names:
        target_logger = _logging.getLogger(logger_name)
        if not any(isinstance(item, _SensitiveValueFilter) for item in target_logger.filters):
            target_logger.addFilter(_SENSITIVE_VALUE_FILTER)
        for handler in tuple(target_logger.handlers):
            if not any(isinstance(item, _SensitiveValueFilter) for item in handler.filters):
                handler.addFilter(_SENSITIVE_VALUE_FILTER)


_install_health_probe_access_filter()
_install_sensitive_value_filter()


CABINET_REGISTRATION_TIMEOUT_SECONDS: int = 15
STARTUP_WARNING_SEVERITY: str = "warning"


def _default_startup_library_status() -> Dict[str, Any]:
    """Return the library readiness shape exposed through /health."""
    return {
        "loaded": False,
        "game_count": 0,
        "platform_count": 0,
        "source": "unknown",
        "cache_source": "unknown",
        "mock_data": False,
    }


def _default_startup_services() -> Dict[str, str]:
    """Return the operator-visible startup service status map."""
    return {
        "core": "pending",
        "scorekeeper": "pending",
        "launchbox_parser": "pending",
        "blinky": "pending",
        "hotkey": "pending",
        "launchbox_auto_revalidate": "pending",
        "launchbox_plugin": "pending",
        "cabinet_registration": "pending",
        "dewey": "background_pending",
        "panel_config": "pending",
        "trivia": "pending",
    }


def _set_startup_progress(app: FastAPI, status: str, message: str) -> None:
    """Publish the current startup phase for the readiness gate."""
    app.state.startup_status = status
    app.state.warmup_progress = message


def _set_startup_service_status(app: FastAPI, service: str, status: str) -> None:
    """Update one startup service without losing the rest of the status map."""
    services = getattr(app.state, "startup_services", None)
    if not isinstance(services, dict):
        services = _default_startup_services()
        app.state.startup_services = services
    services[service] = status


def _set_startup_library_status(app: FastAPI, status: Dict[str, Any]) -> None:
    """Store the health-safe LaunchBox library readiness payload."""
    app.state.startup_library = {**_default_startup_library_status(), **status}


def _reset_startup_warnings(app: FastAPI) -> None:
    """Clear non-fatal startup warnings for a fresh readiness cycle.

    Startup warnings are operator-visible degraded states, not fatal errors.
    Minimal test app objects may not have this attribute before startup begins.
    """
    app.state.startup_warnings = []


def _build_startup_warning(
    component: str,
    message: str,
    severity: str = STARTUP_WARNING_SEVERITY,
) -> Dict[str, str]:
    """Build the health-safe warning object exposed through /health.

    The warning message must stay plain text because the startup gate can be
    read aloud by TTS and should not expose raw exception details.
    """
    return {
        "component": component,
        "message": message,
        "severity": severity,
    }


def _append_startup_warning(
    app: FastAPI,
    component: str,
    message: str,
    severity: str = STARTUP_WARNING_SEVERITY,
) -> Dict[str, str]:
    """Append a non-fatal startup warning and return the stored payload.

    Edge case: focused tests and early startup paths can provide a minimal
    app.state without startup_warnings, so the helper initializes the list.
    """
    startup_warnings = getattr(app.state, "startup_warnings", None)
    if not isinstance(startup_warnings, list):
        startup_warnings = []
        app.state.startup_warnings = startup_warnings

    warning = _build_startup_warning(component, message, severity)
    startup_warnings.append(warning)
    return warning

print("DEBUG: .env file loaded")

# NOW safe to import modules that depend on AA_DRIVE_ROOT
from backend.constants.a_drive_paths import LaunchBoxPaths

LB_PLATFORMS_GLOB = str(LaunchBoxPaths.PLATFORMS_DIR / "*.xml")


def _example_windows_root(raw: str) -> str:
    if raw.startswith("/mnt/") and len(raw) >= 7:
        drive = raw[5].upper()
        rest = raw[6:].replace("/", "\\").lstrip("\\")
        return f"{drive}:\\{rest}" if rest else f"{drive}:\\"
    return r"<Windows cabinet root path>"


def _example_wsl_root(raw: str) -> str:
    if len(raw) >= 2 and raw[1] == ":":
        drive = raw[0].lower()
        rest = raw[2:].replace("\\", "/").lstrip("/")
        return f"/mnt/{drive}/{rest}" if rest else f"/mnt/{drive}"
    return "/mnt/<drive>/arcade-assistant-root"

def _diagnose_path_mismatch():
    """Detect Windows Python + WSL path mismatches early in startup."""
    drive_root = os.getenv("AA_DRIVE_ROOT", "")
    if not drive_root:
        # No path set, let downstream validation handle it
        return

    # Detect the Python runtime environment
    is_windows_python = platform.system().lower() == "windows"

    # Detect path styles
    looks_like_wsl_path = drive_root.startswith("/mnt/")
    looks_like_windows_path = (":\\" in drive_root or ":/" in drive_root)

    # Check for mismatches
    if is_windows_python and looks_like_wsl_path:
        print("=" * 70)
        print("ERROR: PATH FORMAT MISMATCH DETECTED")
        print("=" * 70)
        print(f"You're running Windows Python but AA_DRIVE_ROOT is a WSL path:")
        print(f"  Current: {drive_root}")
        print()
        print("Solutions:")
        print("1. Run this through WSL: 'wsl python backend/app.py'")
        print("2. Or update AA_DRIVE_ROOT to a Windows path:")
        print(f"   Example for this configuration: {_example_windows_root(drive_root)}")
        print("=" * 70)
        sys.exit(1)

    if not is_windows_python and looks_like_windows_path:
        print("=" * 70)
        print("ERROR: PATH FORMAT MISMATCH DETECTED")
        print("=" * 70)
        print(f"You're running WSL/Linux Python but AA_DRIVE_ROOT is a Windows path:")
        print(f"  Current: {drive_root}")
        print()
        print("Solutions:")
        print("1. Update AA_DRIVE_ROOT to a WSL path:")
        print(f"   Example for this configuration: {_example_wsl_root(drive_root)}")
        print("2. Or run this with Windows Python directly")
        print("=" * 70)
        sys.exit(1)

# (load_env_file was moved to top of file - must load before a_drive_paths import)

# Diagnose path mismatches before any other initialization (non-fatal)
try:
    _diagnose_path_mismatch()
except SystemExit:
    print("WARNING: Path mismatch detected; continuing in lenient mode")

print("DEBUG: Importing startup_manager...")
from backend.startup_manager import validate_environment, initialize_app_state
print("DEBUG: Importing policies...")
from backend.policies.manifest_validator import validate_on_startup
from backend.services.dewey_image_index_maintenance import start_dewey_image_index_maintenance
print("DEBUG: Importing shutdown_manager...")
from backend.shutdown_manager import cleanup_resources
print("DEBUG: Importing routers...")
from backend.routers import health, config_ops, session_log, emulator_mame, emulator_retroarch, screen_capture, claude_api, launchbox, frontend_log, scorekeeper, led_blinky, led, drive_map, routing_policy, controller, system, hardware, console, dewey, dewey_chat, gaming_news, sessions
from backend.routers import dewey_vision
from backend.routers import chuck_hardware
from backend.routers import wizard_mapping
from backend.routers import emulator_status as emulator_status_router
print("DEBUG: All basic routers imported")
print("DEBUG: Importing profile router...")
from backend.routers import profile as profile_router
print("DEBUG: Importing compat router...")
from backend.routers import compat as compat_router
print("DEBUG: Importing launchbox_import...")
from backend.routers import launchbox_import
print("DEBUG: Importing launchbox_cache...")
from backend.routers import launchbox_cache as launchbox_cache_router
print("DEBUG: Importing teknoparrot_aliases...")
from backend.routers import teknoparrot_aliases
print("DEBUG: Importing teknoparrot_health...")
from backend.routers import teknoparrot_health
print("DEBUG: Importing hiscore...")
from backend.routers import hiscore
print("DEBUG: Importing tournament_router...")
from backend.routers import tournament_router
print("DEBUG: Importing score_router...")
from backend.routers import score_router
print("DEBUG: Importing aa_launch...")
from backend.routers import aa_launch
print("DEBUG: Importing diagnostics...")
from backend.routers import diagnostics
from backend.routers import devices
print("DEBUG: Importing launchbox_ps2...")
from backend.routers import launchbox_ps2
print("DEBUG: Importing autoconfig...")
from backend.routers import autoconfig
print("DEBUG: Importing console_wizard...")
from backend.routers import console_wizard
print("DEBUG: Importing supabase_health...")
from backend.routers import supabase_health
from backend.routers import supabase_device as supabase_device_router
print("DEBUG: Importing lightguns...")
from backend.routers import lightguns
print("DEBUG: Importing gunner...")
from backend.routers import gunner
print("DEBUG: Importing voice...")
from backend.routers import voice
print("DEBUG: Importing voice_advanced...")
from backend.routers import voice_advanced
print("DEBUG: Importing doc_diagnostics...")
from backend.routers import doc_diagnostics
from backend.routers import doc
from backend.routers import chuck
from backend.routers import wiz
from backend.routers import blinky_chat
from backend.routers import gunner_chat
from backend.routers import vicky
from backend.routers import sam
from backend.routers import lora
print("DEBUG: Importing emulator (pause/save API)...")
from backend.routers import emulator
print("DEBUG: Importing hotkey...")
from backend.routers import hotkey
print("DEBUG: Importing content_manager...")
from backend.routers import content_manager
print("DEBUG: Importing marquee router...")
from backend.routers import marquee as marquee_router
print("DEBUG: Importing runtime state router...")
from backend.routers import runtime_state
print("DEBUG: Importing pegasus router...")
from backend.routers import pegasus as pegasus_router
print("DEBUG: Importing theme_assets router...")
from backend.routers import theme_assets as theme_assets_router
print("DEBUG: Importing updates router...")
from backend.routers import updates as updates_router
print("DEBUG: Importing provisioning router...")
# REMOVED: provisioning import
print("DEBUG: Importing tendencies router...")
from backend.routers import tendencies as tendencies_router
print("DEBUG: Importing model router...")
from backend.routers import model_router as model_router_router
print("DEBUG: Importing escalation router...")
from backend.routers import escalation as escalation_router
print("DEBUG: Importing wizard_router...")
from backend.routers import wizard_router
print("DEBUG: Importing game_lifecycle router...")
from backend.routers import game_lifecycle
print("DEBUG: Importing doc_diagnostics router...")
print("DEBUG: Importing engineering_bay router...")
from backend.routers import engineering_bay
print("DEBUG: Importing tts router...")
from backend.routers import tts as tts_router
from backend.routers import blinky as blinky_patterns
print("DEBUG: Importing launchbox_plugin_client...")
from backend.services import plugin_bridge
from backend.services.plugin_bridge import PluginBridgeUnavailable, PluginLibrarySnapshotError
from backend.services.launchbox_plugin_client import get_plugin_client
from backend.services.led_hardware import write_port as led_write_port
from backend.services.led_priority_arbiter import led_priority_arbiter
print("DEBUG: All imports complete!")


def _start_dewey_trivia_scheduler() -> None:
    """Start Dewey trivia cadence if enabled; startup must stay non-fatal."""
    try:
        from backend.services.dewey.trivia_scheduler import get_trivia_scheduler

        scheduler = get_trivia_scheduler()
        scheduler.start()
        status = scheduler.get_status()
        if not status.get("enabled"):
            print("INFO: Trivia auto-update scheduler disabled by env")
        elif status.get("running"):
            print("Trivia auto-update scheduler started")
        else:
            print("WARNING: Trivia scheduler did not report running after start")
    except Exception as trivia_err:
        logger.warning(
            "Trivia scheduler not started; continuing backend startup: %s",
            trivia_err,
            exc_info=True,
        )
        print(f"WARNING: Trivia scheduler not started: {trivia_err}")

def _is_wsl() -> bool:
    try:
        if platform.system().lower() != "linux":
            return False
        with open("/proc/version", "r", encoding="utf-8") as f:
            data = f.read().lower()
            return "microsoft" in data or "wsl" in data
    except Exception:
        return False

def _warn_if_wsl_usb_constraints():
    if _is_wsl():
        print("=" * 70)
        print("WARNING: Running under WSL — USB controllers may not be detected.")
        print("- Enable Windows→WSL USB passthrough (usbipd) and install libusb:")
        print("  Windows (Admin): winget install usbipd; usbipd wsl list; usbipd wsl attach --busid <BUSID>")
        print("  WSL: sudo apt-get install -y libusb-1.0-0")
        print("- For 95% reliability, run backend on Windows: start-gui.bat")
        print("=" * 70)

# NOTE: The old blocking startup path was deleted in STARTUP-CLEANUP-01.
# It duplicated cabinet registration logic and could drift from the real path:
# lifespan() -> _run_startup_warmup() -> _run_deferred_startup().

async def _initialize_scorekeeper_services(app: FastAPI) -> None:
    try:
        from backend.services.session_manager import initialize_session_manager
        from backend.services.leaderboard import initialize_leaderboard_service

        drive_root = getattr(app.state, "drive_root", None)
        if not drive_root:
            print("WARNING: Session/Leaderboard services not initialized (no drive root)")
            return

        state_dir = drive_root / ".aa" / "state" / "scorekeeper"
        state_dir.mkdir(parents=True, exist_ok=True)
        try:
            from backend.services.mame_score_plugin import ensure_mame_score_plugins

            plugin_status = await asyncio.to_thread(
                ensure_mame_score_plugins,
                drive_root,
            )
            app.state.sam_mame_plugin_status = plugin_status
            if plugin_status.get("all_ready"):
                print(
                    "MAME live-score plugin ready in "
                    f"{plugin_status.get('ready_count', 0)} installation(s)"
                )
            else:
                print(
                    "WARNING: MAME live-score plugin provisioning incomplete: "
                    f"{plugin_status.get('ready_count', 0)}/"
                    f"{plugin_status.get('installation_count', 0)} ready"
                )
        except Exception as e:
            app.state.sam_mame_plugin_status = {
                "status": "degraded",
                "all_ready": False,
                "error": str(e),
            }
            print(f"WARNING: MAME live-score plugin provisioning failed: {e}")

        launches_file = state_dir / "launches.jsonl"
        initialize_session_manager(state_dir)
        initialize_leaderboard_service(launches_file)
        print(f"Session manager initialized at {state_dir}")
        print(f"Leaderboard service initialized with {launches_file}")

        try:
            from backend.services.hiscore_watcher import initialize_hiscore_watcher

            scores_file = state_dir / "scores.jsonl"
            high_scores_index = state_dir / "high_scores_index.json"
            await initialize_hiscore_watcher(None, scores_file, high_scores_index)
            print(f"Hiscore watcher initialized at {scores_file}")
        except Exception as e:
            print(f"WARNING: Hiscore watcher initialization failed: {e}")
        print("INFO: Hiscore watcher ACTIVE")

        try:
            from backend.services.vision_score_service import initialize_vision_score_service

            screenshots_dir = state_dir / "screenshots"
            await initialize_vision_score_service(
                scores_dir=state_dir,
                screenshots_dir=screenshots_dir,
            )
            print(f"Vision score service initialized at {state_dir}")
        except Exception as e:
            print(f"WARNING: Vision score service initialization failed: {e}")

        try:
            from backend.services.hiscore_watcher import initialize_lua_score_watcher
            from backend.services.score_service import MAME_LIVE_SCORE_FILENAME

            lua_scores_json = state_dir / MAME_LIVE_SCORE_FILENAME
            await initialize_lua_score_watcher(lua_scores_json)
            print(f"Lua score watcher initialized for {lua_scores_json}")
        except Exception as e:
            print(f"WARNING: Lua score watcher initialization failed: {e}")
        print("INFO: Lua score watcher ACTIVE")

        try:
            from backend.services.game_lifecycle import initialize_game_lifecycle

            await initialize_game_lifecycle()
            print("Game lifecycle service initialized")
        except Exception as e:
            print(f"WARNING: Game lifecycle service initialization failed: {e}")

        print("INFO: Match watcher PAUSED (no customers yet)")
    except asyncio.CancelledError:
        raise
    except Exception as e:
        print(f"WARNING: Session/Leaderboard initialization failed: {e}")


def _library_status_from_stats(stats: Dict[str, Any]) -> Dict[str, Any]:
    """Translate parser stats into the /health startup library contract."""
    game_count = int(stats.get("total_games") or 0)
    platform_count = int(stats.get("platforms_count") or 0)
    mock_data = bool(stats.get("is_mock_data", False))
    return {
        "loaded": game_count > 0 and platform_count > 0 and not mock_data,
        "game_count": game_count,
        "platform_count": platform_count,
        "source": str(stats.get("cache_source") or "unknown"),
        "cache_source": str(stats.get("cache_source") or "unknown"),
        "mock_data": mock_data,
    }


async def _load_snapshot_into_launchbox_parser(
    snapshot: plugin_bridge.PluginLibrarySnapshot,
) -> Dict[str, Any]:
    """Load a normalized plugin snapshot into the existing parser/index API."""

    return await asyncio.to_thread(
        launchbox.parser.load_external_games,
        snapshot.games,
        snapshot.source,
    )


async def _try_load_plugin_library_snapshot(app: FastAPI) -> Optional[Dict[str, Any]]:
    """Try the live LaunchBox plugin bridge before falling back."""

    _set_startup_progress(app, "plugin_library_fetch", "Fetching game library from LaunchBox bridge.")
    _set_startup_service_status(app, "launchbox_parser", "plugin_fetching")
    try:
        snapshot = await plugin_bridge.fetch_plugin_library_snapshot()
        stats = await _load_snapshot_into_launchbox_parser(snapshot)
    except asyncio.CancelledError:
        raise
    except PluginBridgeUnavailable as exc:
        structured_startup_logger.info("plugin_library_unavailable", error=str(exc))
        return None
    except (PluginLibrarySnapshotError, ValueError, OSError) as exc:
        structured_startup_logger.warning(
            "plugin_library_unusable",
            error_type=type(exc).__name__,
            error=str(exc),
        )
        return None

    app.state.plugin_info = {
        "available": True,
        "ready": True,
        "library_source": snapshot.source,
        "game_count": snapshot.total,
        "platform_count": snapshot.platform_count,
    }
    return stats


async def _try_load_cached_plugin_library_snapshot(app: FastAPI) -> Optional[Dict[str, Any]]:
    """Use the last verified plugin snapshot when the live bridge is offline."""

    _set_startup_progress(app, "plugin_library_cache", "Loading cached LaunchBox bridge library snapshot.")
    _set_startup_service_status(app, "launchbox_parser", "plugin_cache_loading")
    try:
        snapshot = await asyncio.to_thread(plugin_bridge.load_cached_plugin_library_snapshot)
        return await _load_snapshot_into_launchbox_parser(snapshot)
    except asyncio.CancelledError:
        raise
    except PluginBridgeUnavailable as exc:
        structured_startup_logger.info("plugin_library_cache_unavailable", error=str(exc))
        return None
    except (PluginLibrarySnapshotError, ValueError, OSError) as exc:
        structured_startup_logger.warning(
            "plugin_library_cache_unusable",
            error_type=type(exc).__name__,
            error=str(exc),
        )
        return None


async def _load_xml_launchbox_library_snapshot(app: FastAPI) -> Dict[str, Any]:
    """Load the authoritative XML parser path when plugin and cache miss."""

    _set_startup_progress(
        app,
        "loading_library",
        "LaunchBox bridge unavailable. Parsing XML directly. This may take several minutes.",
    )
    _set_startup_service_status(app, "launchbox_parser", "xml_loading")
    return await asyncio.to_thread(launchbox.parser.get_cache_stats)


async def _load_launchbox_library_for_startup(app: FastAPI) -> None:
    """Load the LaunchBox parser before the UI gate opens.

    WHY: LoRa's first grid request lazy-loads this parser. On a cold cabinet
    that can take minutes, so readiness must pay it while /health still polls.
    """
    try:
        # WHY: LaunchBox already has the library in memory after startup. Use
        # that fast path first, but keep cache/XML fallbacks as the audit trail.
        stats = (
            await _try_load_plugin_library_snapshot(app)
            or await _try_load_cached_plugin_library_snapshot(app)
            or await _load_xml_launchbox_library_snapshot(app)
        )
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        _set_startup_service_status(app, "launchbox_parser", "error")
        raise RuntimeError("LaunchBox game library failed to load during startup.") from exc

    try:
        library_status = _library_status_from_stats(stats)
    except (TypeError, ValueError) as exc:
        _set_startup_service_status(app, "launchbox_parser", "error")
        raise RuntimeError("LaunchBox game library returned invalid startup stats.") from exc

    _set_startup_library_status(app, library_status)
    if not library_status["loaded"]:
        _set_startup_service_status(app, "launchbox_parser", "error")
        raise RuntimeError("LaunchBox game library did not load real game data.")

    _set_startup_service_status(app, "launchbox_parser", "ready")
    _set_startup_progress(
        app,
        "library_loaded",
        f"Game library loaded: {library_status['game_count']} games across {library_status['platform_count']} platforms.",
    )


def _start_blinky_resolver_task() -> None:
    try:
        from backend.services.blinky.resolver import PatternResolver

        async def _init_blinky_resolver() -> None:
            try:
                await PatternResolver.initialize()
                led_priority_arbiter.set_fire_callback(led_write_port)
                logger.info("Blinky: fire callback registered -> led_hardware.write_port")
                print("LED Blinky resolver ready (background)")
            except Exception as e:
                print(f"WARNING: LED Blinky resolver background init failed: {e}")

        asyncio.create_task(_init_blinky_resolver())
    except Exception as e:
        print(f"WARNING: LED Blinky resolver initialization failed: {e}")


async def _start_hotkey_service() -> None:
    print(f"DEBUG: V2_HOTKEY_LAUNCHER = {os.getenv('V2_HOTKEY_LAUNCHER', 'NOT SET')}", flush=True)
    sys.stdout.flush()
    if os.getenv("V2_HOTKEY_LAUNCHER", "false").lower() != "true":
        print("[Hotkey] Service disabled (V2_HOTKEY_LAUNCHER not enabled)", flush=True)
        sys.stdout.flush()
        return

    print("[Hotkey] Starting hotkey service...", flush=True)
    try:
        from backend.services.hotkey_manager import get_hotkey_manager
        from backend.routers.hotkey import broadcast_hotkey_event

        print("[Hotkey] Imports successful, getting manager...", flush=True)
        manager = get_hotkey_manager()
        print("[Hotkey] Registering callback...", flush=True)
        manager.register_callback(broadcast_hotkey_event)
        print("[Hotkey] Starting keyboard listener...", flush=True)
        await manager.start()
        print("[Hotkey] Service started successfully!", flush=True)
        sys.stdout.flush()
    except asyncio.CancelledError:
        raise
    except Exception as e:
        print(f"[Hotkey] FAILED to start service: {e}", flush=True)
        print("[Hotkey] Make sure backend is running as Administrator", flush=True)
        import traceback

        traceback.print_exc()
        sys.stdout.flush()


def _start_launchbox_auto_revalidate() -> None:
    try:
        from backend.services.launchbox_cache import start_auto_revalidate_if_enabled

        start_auto_revalidate_if_enabled()
    except Exception as e:
        print(f"WARNING: Failed to start LaunchBox auto-revalidate: {e}")


async def _run_plugin_preflight(app: FastAPI) -> None:
    """Check LaunchBox plugin connectivity once during startup.

    WHY: get_health() converts a closed/offline plugin into None, so the
    normal no-plugin state is immediate and non-fatal rather than retryable.
    """
    plugin_info: Dict[str, Any] = {"available": False}

    def _get_health() -> Optional[Dict[str, Any]]:
        client = get_plugin_client()
        return client.get_health()

    try:
        info = await asyncio.to_thread(_get_health)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        structured_startup_logger.warning(
            "plugin_preflight_failed",
            component="launchbox_plugin",
            action="startup_continues",
            error_type=type(exc).__name__,
            error=str(exc),
            exc_info=True,
        )
        print(f"WARNING: Plugin preflight failed; continuing without plugin: {exc}")
    else:
        if info:
            plugin_info = {**info, "available": True}
            print(f"Plugin detected: {info.get('plugin')} v{info.get('version')}")
        else:
            print("Plugin not detected during startup preflight")

    app.state.plugin_info = plugin_info


def _handle_cabinet_registration_result(app: FastAPI, reg_result: Dict[str, Any]) -> None:
    """Log registration result and expose degraded outcomes to /health.

    Edge case: register_cabinet_async returns success=False for expected
    cloud-registration skips, so this records a warning without failing boot.
    """
    if reg_result.get("success"):
        structured_startup_logger.info(
            "cabinet_registration_complete",
            status=reg_result.get("status", "unknown"),
            action="startup_continues",
        )
        print(
            f"Cabinet registered: device_id={reg_result.get('device_id')}, "
            f"mac={reg_result.get('mac')}"
        )
    else:
        warning_message = (
            "Cabinet registration did not complete. "
            "The cabinet will retry on the next heartbeat."
        )
        structured_startup_logger.warning(
            "cabinet_registration_degraded",
            error=str(reg_result.get("error", "unknown")),
            status=reg_result.get("status", "unknown"),
            action="registration_skipped_startup_continues",
        )
        _append_startup_warning(app, "cabinet_registration", warning_message)
        print(f"Cabinet registration skipped: {reg_result.get('error', 'unknown')}")
    print(f"Cabinet status: {reg_result.get('status', 'unknown')}")


def _record_cabinet_registration_timeout(app: FastAPI) -> None:
    """Record a non-fatal timeout warning for the startup gate."""
    warning_message = (
        "Cabinet registration timed out. "
        "The cabinet will retry on the next heartbeat."
    )
    structured_startup_logger.error(
        "cabinet_registration_timeout",
        timeout_seconds=CABINET_REGISTRATION_TIMEOUT_SECONDS,
        action="registration_skipped_startup_continues",
    )
    _append_startup_warning(app, "cabinet_registration", warning_message)
    print(f"WARNING: Cabinet registration timed out after {CABINET_REGISTRATION_TIMEOUT_SECONDS}s")


def _record_cabinet_registration_failure(app: FastAPI, reg_err: Exception) -> None:
    """Record a non-fatal registration exception for operators and logs."""
    warning_message = (
        "Cabinet registration failed. "
        "The cabinet will retry on the next heartbeat."
    )
    structured_startup_logger.error(
        "cabinet_registration_failed",
        error=str(reg_err),
        error_type=type(reg_err).__name__,
        action="registration_skipped_startup_continues",
    )
    _append_startup_warning(app, "cabinet_registration", warning_message)
    print(f"WARNING: Cabinet registration failed (non-fatal): {reg_err}")


async def _start_cabinet_registration_and_heartbeat(app: FastAPI) -> None:
    """Register the cabinet with a bounded wait, then start heartbeat."""
    try:
        from backend.services.cabinet_registration import register_cabinet_async
        from backend.services.heartbeat import start_heartbeat_task

        try:
            # WHY: Without this timeout, a Supabase hang (network partition,
            # DNS failure, service outage) delays ready=True by up to minutes.
            # The UI gate blocks the entire time. 15 seconds is generous for
            # the two startup registration round-trips.
            # Pre-audit: Claude Code 2026-06-14 Claim 2.
            reg_result = await asyncio.wait_for(
                register_cabinet_async(),
                timeout=CABINET_REGISTRATION_TIMEOUT_SECONDS,
            )
            _handle_cabinet_registration_result(app, reg_result)
        except asyncio.TimeoutError:
            _record_cabinet_registration_timeout(app)
        except asyncio.CancelledError:
            raise
        except Exception as reg_err:
            _record_cabinet_registration_failure(app, reg_err)

        app.state._hb_task = start_heartbeat_task()
        print("Heartbeat loop started (30s interval)")
    except asyncio.CancelledError:
        raise
    except Exception as he_init:
        print(f"WARNING: Cabinet registration/heartbeat not started: {he_init}")


def _start_panel_config_sync(app: FastAPI) -> None:
    # panel_config is not in the Realtime publication. The old listener retried
    # forever and logged its connection JWT. SecureAIClient now uses a bounded
    # TTL cache, so no cabinet-side subscription is required.
    app.state.panel_config_sync = None
    logger.info("panel_config Realtime disabled; using bounded TTL resolution")
    print("Panel config TTL cache ready (Realtime disabled)")


async def _run_dewey_maintenance_background(app: FastAPI) -> None:
    """Run Dewey image-index maintenance off the ready path."""
    try:
        # WHY [DEWEY-DRIFT-BG-01]: the staleness check can walk 252K+ files
        # through rglob+stat; readiness must not wait on that W: drive scan.
        await asyncio.to_thread(start_dewey_image_index_maintenance, app)
    except Exception as exc:
        logger.warning("Dewey image index maintenance failed (non-fatal): %s", exc)


async def _run_deferred_startup(app: FastAPI) -> None:
    deferred_t0 = time.perf_counter()
    try:
        print("Deferred startup services beginning", flush=True)
        _set_startup_progress(app, "warming_up", "Starting local services.")

        # Give Uvicorn a brief window to finish binding sockets and answer
        # immediate health checks before best-effort services consume the loop.
        delay_raw = os.getenv("AA_DEFERRED_STARTUP_DELAY_SECONDS", "1")
        try:
            delay_seconds = max(0.0, float(delay_raw))
        except ValueError:
            delay_seconds = 1.0
        if delay_seconds:
            await asyncio.sleep(delay_seconds)

        _set_startup_progress(app, "initializing_scorekeeper", "Initializing ScoreKeeper services.")
        _set_startup_service_status(app, "scorekeeper", "starting")
        await _initialize_scorekeeper_services(app)
        _set_startup_service_status(app, "scorekeeper", "ready")

        await _load_launchbox_library_for_startup(app)

        _set_startup_progress(app, "warming_services", "Warming up local assistant services.")
        _set_startup_service_status(app, "blinky", "background_starting")
        _start_blinky_resolver_task()
        _set_startup_service_status(app, "blinky", "background")

        _set_startup_service_status(app, "hotkey", "starting")
        await _start_hotkey_service()
        _set_startup_service_status(app, "hotkey", "ready")

        _set_startup_service_status(app, "launchbox_auto_revalidate", "starting")
        _start_launchbox_auto_revalidate()
        _set_startup_service_status(app, "launchbox_auto_revalidate", "ready")

        _set_startup_service_status(app, "launchbox_plugin", "checking")
        await _run_plugin_preflight(app)
        plugin_info = getattr(app.state, "plugin_info", {}) or {}
        _set_startup_service_status(
            app,
            "launchbox_plugin",
            "ready" if plugin_info.get("available") else "unavailable",
        )

        _set_startup_service_status(app, "cabinet_registration", "starting")
        await _start_cabinet_registration_and_heartbeat(app)
        registration_degraded = any(
            warning.get("component") == "cabinet_registration"
            for warning in getattr(app.state, "startup_warnings", []) or []
            if isinstance(warning, dict)
        )
        _set_startup_service_status(
            app,
            "cabinet_registration",
            "degraded" if registration_degraded else "ready",
        )
        # WHY [DEWEY-DRIFT-BG-01]: the staleness decision has no downstream
        # startup dependencies, so schedule it without blocking ready=True.
        asyncio.create_task(_run_dewey_maintenance_background(app))
        _set_startup_service_status(app, "dewey", "background")
        _start_panel_config_sync(app)
        _set_startup_service_status(app, "panel_config", "ready")

        # DEWEY-8 R1: original "no customers yet" pause is resolved; env can still disable.
        _start_dewey_trivia_scheduler()
        _set_startup_service_status(app, "trivia", "ready")
        print(
            f"Deferred startup services completed in {time.perf_counter() - deferred_t0:.3f}s",
            flush=True,
        )
    except asyncio.CancelledError:
        print("Deferred startup services cancelled", flush=True)
        raise
    except Exception as e:
        logger.warning("Deferred startup services failed: %s", e, exc_info=True)
        print(f"WARNING: Deferred startup services failed: {e}")
        raise


def _initialize_readiness_state(app: FastAPI) -> None:
    app.state.ready = False
    app.state.startup_status = "warming_up"
    app.state.startup_error = None
    app.state.warmup_progress = "Starting local services."
    app.state.startup_library = _default_startup_library_status()
    app.state.startup_services = _default_startup_services()
    _reset_startup_warnings(app)
    app.state.startup_started_at = time.time()
    app.state.startup_completed_at = None
    app.state.plugin_info = {"available": False}
    app.state.panel_config_sync = None
    app.state._hb_task = None
    app.state._deferred_startup_task = None


def _write_startup_timing(
    app: FastAPI,
    t0: float,
    dur_validate: float,
    dur_init_state: float,
) -> None:
    try:
        total = time.perf_counter() - t0
        drive_root = getattr(app.state, "drive_root", None)
        if drive_root:
            logs_dir = drive_root / ".aa" / "logs"
            logs_dir.mkdir(parents=True, exist_ok=True)
            log_path = logs_dir / "startup-times.jsonl"
            record = {
                "ts": datetime.now().isoformat(),
                "durations_s": {
                    "validate_environment": round(dur_validate, 6),
                    "initialize_app_state": round(dur_init_state, 6),
                    "initialize_cache": 0.0,
                    "initialize_blinky": 0.0,
                },
                "total_s": round(total, 6),
            }
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
    except Exception as e:
        print(f"WARNING: Failed to write startup timing: {e}")


async def _run_startup_warmup(app: FastAPI) -> None:
    t0 = time.perf_counter()
    app.state.ready = False
    app.state.startup_status = "warming_up"
    app.state.startup_error = None
    app.state.warmup_progress = "Starting local services."
    app.state.startup_library = _default_startup_library_status()
    app.state.startup_services = _default_startup_services()
    _reset_startup_warnings(app)
    app.state.startup_started_at = time.time()
    app.state.startup_completed_at = None

    try:
        _set_startup_service_status(app, "core", "starting")
        delay_raw = os.getenv("AA_STARTUP_WARMUP_DELAY_SECONDS", "0.25")
        try:
            delay_seconds = max(0.0, float(delay_raw))
        except ValueError:
            delay_seconds = 0.25
        if delay_seconds:
            await asyncio.sleep(delay_seconds)

        _set_startup_progress(app, "validating_environment", "Validating local cabinet environment.")
        validate_on_startup(app)

        t = time.perf_counter()
        await validate_environment()
        dur_validate = time.perf_counter() - t

        _set_startup_progress(app, "initializing_core", "Initializing backend state.")
        t = time.perf_counter()
        await initialize_app_state(app)
        dur_init_state = time.perf_counter() - t

        print("FastAPI backend core state initialized")
        _set_startup_service_status(app, "core", "ready")
        _warn_if_wsl_usb_constraints()
        _write_startup_timing(app, t0, dur_validate, dur_init_state)

        await _run_deferred_startup(app)

        app.state.ready = True
        app.state.startup_status = "ready"
        app.state.warmup_progress = "All systems operational."
        app.state.startup_completed_at = time.time()
        print(f"Backend fully ready in {time.perf_counter() - t0:.1f}s", flush=True)
    except asyncio.CancelledError:
        print("Backend startup warmup cancelled", flush=True)
        raise
    except Exception as e:
        app.state.ready = False
        app.state.startup_status = "error"
        app.state.startup_error = str(e)
        app.state.warmup_progress = "Backend startup needs attention."
        logger.exception("Backend startup warmup failed")
        print(f"Failed to finish FastAPI backend startup warmup: {e}", flush=True)


async def _stop_deferred_startup(app: FastAPI) -> None:
    task = getattr(app.state, "_deferred_startup_task", None)
    if not task:
        return

    if task.done():
        try:
            task.result()
        except asyncio.CancelledError:
            pass
        except Exception as deferred_err:
            logger.warning(
                "Deferred startup services ended with an error before shutdown: %s",
                deferred_err,
                exc_info=True,
            )
        return

    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    except Exception as deferred_err:
        logger.warning(
            "Deferred startup services failed during shutdown: %s",
            deferred_err,
            exc_info=True,
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("=" * 50, flush=True)
    print("LIFESPAN STARTUP BEGINNING", flush=True)
    print("=" * 50, flush=True)
    sys.stdout.flush()

    _install_health_probe_access_filter()
    _install_sensitive_value_filter()
    _initialize_readiness_state(app)
    app.state._deferred_startup_task = asyncio.create_task(_run_startup_warmup(app))
    print("FastAPI backend serving while startup warmup runs", flush=True)

    try:
        yield
    finally:
        await _stop_deferred_startup(app)

        try:
            panel_config_sync = getattr(app.state, "panel_config_sync", None)
            if panel_config_sync:
                panel_config_sync.stop()
                logger.info("panel_config sync listener shutdown complete")
                print("Panel config sync listener stopped")
        except Exception as sync_stop_err:
            logger.warning(
                "panel_config sync listener failed to stop cleanly: %s",
                sync_stop_err,
                exc_info=True,
            )
            print(f"WARNING: Panel config sync listener stop failed: {sync_stop_err}")

        try:
            from backend.services.dewey.trivia_scheduler import stop_trivia_scheduler

            stop_trivia_scheduler()
        except Exception:
            pass

        try:
            hb = getattr(app.state, "_hb_task", None)
            if hb:
                hb.cancel()
                try:
                    await hb
                except asyncio.CancelledError:
                    pass
                except Exception:
                    pass
        except Exception:
            pass

        await cleanup_resources(app)
        print("FastAPI backend shut down cleanly")

app = FastAPI(
    title="Arcade Assistant - Local Operations API",
    description="Safe, scoped file operations for Arcade Assistant",
    version="1.0.0",
    lifespan=lifespan
)
_initialize_readiness_state(app)

# CORS - locked to localhost gateway
# Include both localhost and 127.0.0.1 to prevent CORS identity crisis
app.add_middleware(
    CORSMiddleware,
      allow_origins=[
        "https://localhost:8787",
        "http://localhost:8787",
        "http://localhost:5173",
        "https://localhost:5173",
        # 127.0.0.1 variants (same machine, different hostname)
        "https://127.0.0.1:8787",
        "http://127.0.0.1:8787",
        "http://127.0.0.1:5173",
        "https://127.0.0.1:5173"
      ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=[
        "content-type",
        "authorization",
        "x-scope",
        "x-turn-mode",
        "x-device-id",
        "x-panel",
        "x-corr-id",
        "x-user-profile",
        "x-user-name",
        "cache-control",
        "x-session-owner",
    ],
)

# Attach device id middleware to populate request.state.device_id
try:
    from backend.middleware import DeviceIdMiddleware
    app.add_middleware(DeviceIdMiddleware)
except Exception as _mw_err:
    print(f"WARNING: DeviceIdMiddleware not attached: {_mw_err}")

# Include routers
app.include_router(health.router, prefix="/health", tags=["health"])
app.include_router(config_ops.router, prefix="/config", tags=["config"])
app.include_router(session_log.router, prefix="/docs/session_log", tags=["docs"])
app.include_router(frontend_log.router, prefix="/frontend", tags=["frontend"])
app.include_router(emulator_mame.router, prefix="/mame", tags=["mame"])
app.include_router(emulator_retroarch.router, prefix="/retroarch", tags=["retroarch"])
app.include_router(screen_capture.router, prefix="/screen", tags=["screen-capture"])
app.include_router(claude_api.router, prefix="/claude", tags=["claude-api"])
app.include_router(launchbox.router, tags=["launchbox"])  # ACTIVATED 2025-10-06
app.include_router(launchbox.local_router, prefix="/api/local")
app.include_router(launchbox_cache_router.router)
app.include_router(launchbox_import.router)
app.include_router(scorekeeper.router, prefix="/api/local/scorekeeper", tags=["scorekeeper"])
app.include_router(sessions.router, tags=["sessions"])  # Session management for ScoreKeeper Sam
app.include_router(profile_router.router, prefix="/api/local", tags=["profile"])  # /profile and /consent
app.include_router(devices.router, prefix="/api/local", tags=["devices"])
app.include_router(led_blinky.router, prefix="/api/local/led", tags=["led-blinky"])
app.include_router(led.router, prefix="/api/local/led", tags=["led-profiles"])
app.include_router(drive_map.router, tags=["drive-map"])  # JSON generator for A: drive mapping
app.include_router(routing_policy.router)
app.include_router(diagnostics.router, prefix="/api/local", tags=["diagnostics"])
app.include_router(teknoparrot_aliases.router)
app.include_router(teknoparrot_health.router)  # TeknoParrot diagnostics + health
app.include_router(hiscore.router)  # High score tracking for ScoreKeeper Sam
app.include_router(score_router.router)  # Score reset/backup API
app.include_router(aa_launch.router)  # Universal launcher endpoint
app.include_router(launchbox_ps2.router)
app.include_router(system.router)
app.include_router(system.local_router)
app.include_router(controller.router, prefix="/api/local/controller", tags=["controller"])
app.include_router(chuck_hardware.router, prefix="/api/local/controller", tags=["controller-hardware"])  # Phase 2: Hardware split
app.include_router(wizard_mapping.router, prefix="/api/local/controller", tags=["controller-wizard"])  # Phase 2: Wizard/Mapping split
app.include_router(hardware.router, prefix="/api/hardware", tags=["hardware"])
app.include_router(hardware.router, prefix="/api/local/hardware", tags=["hardware"])  # Also mount at /api/local for ControllerChuckPanel
app.include_router(console.router, prefix="/api/local/console", tags=["console"])
app.include_router(dewey.router)
app.include_router(dewey_chat.router)
app.include_router(dewey_vision.router)
app.include_router(gaming_news.router, prefix="/api/local/news", tags=["gaming-news"])
app.include_router(compat_router.router)
app.include_router(supabase_health.router, tags=["supabase"])
app.include_router(supabase_device_router.router, tags=["supabase"])
app.include_router(autoconfig.router)  # Controller auto-configuration
app.include_router(console_wizard.router, prefix="/api", tags=["console-wizard"])
app.include_router(lightguns.router, prefix="/lightguns", tags=["lightguns"])
app.include_router(lightguns.router, prefix="/api/local/lightguns", tags=["lightguns"])
app.include_router(gunner.router)  # Light gun calibration and profiles
app.include_router(gunner.router, prefix="/api/local", tags=["gunner"])
app.include_router(voice.router, prefix="/api", tags=["voice"])  # Voice Vicky lighting commands (basic)
app.include_router(voice_advanced.router, prefix="/api", tags=["voice-advanced"])  # Voice Vicky advanced NLP
app.include_router(emulator.router, tags=["emulator"])  # Emulator control (pause/save)
app.include_router(hotkey.router, tags=["hotkey"])  # V2: Global hotkey detection (A key for overlay)
app.include_router(emulator_status_router.router)  # /api/local/emulator/status
app.include_router(content_manager.router)  # Content & Display Manager (ROM paths, RetroFE, Marquee)
app.include_router(content_manager.registry_router)
app.include_router(marquee_router.router)
app.include_router(pegasus_router.router)  # Pegasus frontend status and metadata management
app.include_router(theme_assets_router.router, prefix="/api/local/theme-assets", tags=["theme-assets"])  # Theme asset management
app.include_router(runtime_state.router)
app.include_router(runtime_state.state_router)
# blinky_patterns router — active (aliased from backend.routers.blinky)
# Endpoints under /api/blinky/* are unavailable until blinky.__init__
# is converted to lazy exports.
app.include_router(blinky_patterns.router, prefix="/api/blinky", tags=["led-blinky-patterns"])
app.include_router(updates_router.router)  # Update plumbing (Phase 0)
# REMOVED: provisioning router
app.include_router(tendencies_router.router)  # User tendency/preference tracking
app.include_router(model_router_router.router)  # Smart AI model routing
app.include_router(escalation_router.router)  # AI escalation to Fleet Manager
app.include_router(wizard_router.router)  # Controller Wizard real-time input stream
app.include_router(tournament_router.router)  # Tournament mode plugin integration for Sam
app.include_router(game_lifecycle.router)  # Game lifecycle: Playnite start/stop → LEDBlinky Cinema Logic
app.include_router(doc_diagnostics.router, prefix="/api/doc", tags=["doc-diagnostics"])  # Phase 4: Doc's Pulse vitals
app.include_router(doc.router, prefix="/api/local/doc", tags=["doc"])
app.include_router(chuck.router, prefix="/api/local/chuck", tags=["chuck"])
app.include_router(wiz.router, prefix="/api/local/wiz", tags=["wiz"])
app.include_router(blinky_chat.router, prefix="/api/local/blinky", tags=["blinky"])
app.include_router(gunner_chat.router, prefix="/api/local/gunner", tags=["gunner"])
app.include_router(vicky.router, prefix="/api/local/vicky", tags=["vicky"])
app.include_router(sam.router, prefix="/api/local/sam", tags=["sam"])
app.include_router(lora.router, prefix="/api/local/lora", tags=["lora"])
app.include_router(engineering_bay.router, prefix="/api", tags=["engineering-bay"])  # Unified EB chat: Vicky/Blinky/Gunner/Doc
app.include_router(tts_router.router, prefix="/api", tags=["tts"])  # ElevenLabs TTS via Supabase proxy

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(
        "Unhandled backend exception method=%s path=%s",
        request.method,
        request.url.path,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "detail": str(exc) if os.getenv("DEBUG") else "An error occurred"
        }
    )

if __name__ == "__main__":
    # NOTE: Production launch uses start_backend.ps1 through uvicorn module
    # loading. This block is only for local developer convenience.
    uvicorn.run(
        "backend.app:app",
        host="127.0.0.1",
        port=8000,
        reload=True if os.getenv("DEBUG") else False
    )









