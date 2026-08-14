"""Game Lifecycle Router - The Nervous System.

Handles Playnite game start/stop events, triggers LEDBlinky
Cinema Logic profiles, and bridges to GameLifecycleService
for score capture on game exit.

Endpoints:
    POST /api/game/start  - Game launched (LED + score tracking)
    POST /api/game/stop   - Game exited (LED reset + hiscore sync)
    GET  /api/game/status  - Health check + active game list
"""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Request
from backend.constants.drive_root import get_drive_root
from backend.services.runtime_state import update_runtime_state
from backend.services.score_tracking import CanonicalGameEvent, get_score_tracking_service
from backend.services.blinky_service import BlinkyProcessManager
from backend.services.game_lifecycle import restore_game_lighting_on_exit
from backend.services.launchbox_emulator_resolver import LaunchBoxEmulatorResolver
from backend.services.led_blinky_translator import resolve_animation_code, resolve_genre_key
from pydantic import BaseModel, Field, model_validator

logger = logging.getLogger("game_lifecycle")

router = APIRouter(
    prefix="/api/game",
    tags=["game-lifecycle"],
)


def _runtime_state_drive_root_for_stamp(request: Request) -> Optional[Path]:
    state = getattr(getattr(request, "app", None), "state", None)
    configured = getattr(state, "drive_root", None)
    if configured:
        return Path(configured)
    logger.warning(
        "[RuntimeState] Skipping lifecycle stamp because "
        "request.app.state.drive_root is missing"
    )
    return None


def _stamp_runtime_state_from_lifecycle(
    request: Request,
    partial: Dict[str, Any],
    event: str,
) -> None:
    drive_root = _runtime_state_drive_root_for_stamp(request)
    if drive_root is None:
        return
    try:
        update_runtime_state(partial, drive_root)
    except Exception as exc:
        logger.warning(
            "[RuntimeState] Failed to stamp lifecycle %s event: %s",
            event,
            exc,
            exc_info=True,
        )


# ============================================================================
# Models
# ============================================================================


class GameStartRequest(BaseModel):
    """Payload sent by Playnite or LaunchBox when a game starts."""
    game_name: Optional[str] = Field(None, description="Name of the game being launched")
    title: Optional[str] = Field(None, description="LaunchBox title alias")
    game_id: Optional[str] = Field(None, description="LaunchBox or local game identifier")
    tags: List[str] = Field(default_factory=list, description="List of tags including LED:* Cinema Logic tags")
    rom_name: Optional[str] = Field(None, description="ROM filename without extension (for direct blinky lookup)")
    platform: Optional[str] = Field(None, description="Platform name (e.g., Arcade, SNES)")
    emulator: Optional[str] = Field(None, description="Emulator or launcher name")
    pid: Optional[int] = Field(None, description="Running process id when known")
    source: str = Field(default="launchbox_plugin", description="Origin of the launch event")
    launch_method: str = Field(default="plugin_event", description="How the launch was initiated")
    player: Optional[str] = Field(None, description="Known player identity for the session")

    @model_validator(mode="before")
    @classmethod
    def accept_launchbox_aliases(cls, values: Any) -> Any:
        if not isinstance(values, dict):
            return values
        normalized = dict(values)
        aliases = {
            "game_name": ("gameName", "gameTitle", "title", "name"),
            "game_id": ("gameId", "launchbox_game_id", "id"),
            "platform": ("platformName", "system_id", "systemId", "system"),
            "rom_name": (
                "romName",
                "game_rom",
                "rom",
                "applicationPath",
                "application_path",
                "rom_path",
                "path",
            ),
            "emulator": (
                "emulatorName",
                "emulator_name",
                "emulatorId",
                "emulator_id",
            ),
        }
        for target, candidates in aliases.items():
            current = normalized.get(target)
            if current is not None and str(current).strip():
                continue
            for candidate in candidates:
                if normalized.get(candidate) not in (None, ""):
                    normalized[target] = normalized[candidate]
                    break
        game_name = normalized.get("game_name")
        if not isinstance(game_name, str) or not game_name.strip():
            raise ValueError("game_name, title, or gameTitle is required")
        normalized["game_name"] = game_name.strip()
        return normalized

class GameLifecycleResponse(BaseModel):
    """Standard response for game lifecycle events."""
    success: bool
    event: str
    game_name: Optional[str] = None
    cinema_tag: Optional[str] = None
    ledblinky_status: str = "skipped"
    score_tracking: str = "skipped"
    message: str = ""


_plugin_lifecycle_proof: Dict[str, Any] = {
    "last_start": None,
    "last_exit": None,
    "start_count": 0,
    "exit_count": 0,
}


def _normalize_lifecycle_proof_payload(
    payload: Dict[str, Any],
    event_type: str,
) -> Dict[str, Any]:
    event = {
        "received_at": datetime.now(timezone.utc).isoformat(),
        "game_id": payload.get("game_id") or payload.get("gameId") or payload.get("id"),
        "title": payload.get("title") or payload.get("game_name") or payload.get("gameTitle"),
        "platform": payload.get("platform") or payload.get("system_id"),
        "raw_payload": dict(payload),
    }
    key = "last_start" if event_type == "start" else "last_exit"
    count_key = "start_count" if event_type == "start" else "exit_count"
    _plugin_lifecycle_proof[key] = event
    _plugin_lifecycle_proof[count_key] = int(
        _plugin_lifecycle_proof.get(count_key) or 0
    ) + 1
    return event


def _get_lifecycle_proof_status() -> Dict[str, Any]:
    return {
        "plugin_lifecycle": {
            "last_start": _plugin_lifecycle_proof.get("last_start"),
            "last_exit": _plugin_lifecycle_proof.get("last_exit"),
            "start_count": int(_plugin_lifecycle_proof.get("start_count") or 0),
            "exit_count": int(_plugin_lifecycle_proof.get("exit_count") or 0),
        },
        "notes": [
            "Proof only. Does not stop LEDBlinky.",
            "These endpoints record LaunchBox plugin lifecycle callbacks "
            "without changing LED behavior.",
        ],
    }


def _reset_lifecycle_proof_for_tests() -> None:
    _plugin_lifecycle_proof.update(
        last_start=None,
        last_exit=None,
        start_count=0,
        exit_count=0,
    )


# ============================================================================
# LEDBlinky Integration
# ============================================================================

# Dynamically resolve LEDBlinky path from drive root
_DRIVE_ROOT = get_drive_root()
LEDBLINKY_EXE = _DRIVE_ROOT / "LEDBlinky" / "LEDBlinky.exe"


def _extract_cinema_tag(tags: List[str]) -> Optional[str]:
    """Extract the first LED:* Cinema Logic tag from a tags list."""
    for tag in tags:
        if tag.upper().startswith("LED:"):
            return tag.upper()
    return None


def _rom_alias_from_value(value: Any) -> str:
    text = str(value or "").strip().strip('"').strip("'")
    if not text:
        return ""
    path = PureWindowsPath(text.replace("/", "\\"))
    return (path.stem if path.suffix else path.name).strip()


_LAUNCHBOX_GUID_RE = re.compile(
    r"^\{?[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\}?$"
)


def _looks_like_launchbox_guid(value: Any) -> bool:
    return bool(_LAUNCHBOX_GUID_RE.fullmatch(str(value or "").strip()))


def _resolve_commercial_game_identity(
    payload: GameStartRequest,
    drive_root: Path,
) -> Dict[str, Any]:
    """Resolve the ROM and emulator accepted by commercial LEDBlinky."""
    rom = _rom_alias_from_value(payload.rom_name)
    lookup_game_id = payload.game_id
    if _looks_like_launchbox_guid(rom):
        lookup_game_id = lookup_game_id or rom.strip("{}")
        rom = ""
    game = None
    if not rom and lookup_game_id:
        try:
            from backend.services.launchbox_parser import parser

            game = parser.get_game_by_id(lookup_game_id)
        except Exception as exc:
            logger.warning(
                "[GameStart] LaunchBox lookup failed for %s: %s",
                lookup_game_id,
                exc,
            )
        if game is not None:
            rom = _rom_alias_from_value(
                getattr(game, "rom_path", None)
                or getattr(game, "application_path", None)
            )

    platform = payload.platform or getattr(game, "platform", None)
    resolver = LaunchBoxEmulatorResolver(drive_root)
    emulator = resolver.resolve(
        emulator_id=getattr(game, "emulator_id", None),
        platform=platform,
        explicit_emulator=payload.emulator,
    )
    if not emulator:
        platform_key = str(platform or "").casefold()
        emulator = "MAME" if "mame" in platform_key or platform_key == "arcade" else "OTHER"

    return {
        "rom": rom,
        "emulator": emulator,
        "platform": platform,
        "game_id": payload.game_id or getattr(game, "id", None) or lookup_game_id,
        "game": game,
    }


async def _apply_genre_theme(cinema_tag: Optional[str]) -> str:
    """Retain the legacy callable while refusing competing cabinet output."""
    del cinema_tag
    return "commercial_only"


async def _reset_leds_to_idle() -> str:
    """Retain the legacy callable while refusing competing cabinet output."""
    return "commercial_only"


async def _call_ledblinky(
    animation_code: Optional[str] = None,
    rom_name: Optional[str] = None,
    cinema_tag: Optional[str] = None,
    genre: Optional[str] = None,
    emulator: Optional[str] = None,
) -> str:
    """Launch commercial game lighting once, with no native-HID fallback.
    """
    if not rom_name:
        return "error: missing ROM identity; commercial lighting was not dispatched"

    try:
        manager = BlinkyProcessManager.get_instance()
        result = await manager.game_launch(
            _rom_alias_from_value(rom_name),
            str(emulator or "MAME").strip() or "MAME",
        )
        success = bool(result.get("success"))
        message = str(result.get("message") or "")

        if success:
            logger.info("[LEDBlinky] Commercial lifecycle command succeeded")
            return "ok"
        logger.warning("[LEDBlinky] Commercial lifecycle command failed: %s", message)
        missing = "not found" in message.casefold()
        return "not_found" if missing else f"error: {message or 'command failed'}"
    except Exception as e:
        logger.error("[LEDBlinky] Commercial lifecycle error: %s", e)
        return f"error: {e}"


# ============================================================================
# Score Pipeline Bridge (Break 1 fix)
# ============================================================================

# In-memory tracking of the currently running game so /stop can access it
_active_game: Dict[str, Any] = {}


def _claim_active_game_for_cleanup() -> Optional[Dict[str, Any]]:
    """Move the current router game into one immutable cleanup snapshot."""
    global _active_game
    if not _active_game:
        return None
    claimed_game = dict(_active_game)
    _active_game = {}
    return claimed_game


def _bridge_track_game(
    game_name: str,
    rom_name: Optional[str],
    platform: Optional[str],
    *,
    game_id: Optional[str] = None,
    emulator: Optional[str] = None,
    pid: Optional[int] = None,
    source: str = "launchbox_plugin",
    launch_method: str = "plugin_event",
    player: Optional[str] = None,
    tags: Optional[List[str]] = None,
) -> str:
    """Register the game with score tracking and lifecycle monitoring."""
    global _active_game

    tracking_service = get_score_tracking_service(_DRIVE_ROOT)
    session = tracking_service.record_launch(
        CanonicalGameEvent(
            source=source,
            game_id=game_id,
            title=game_name,
            platform=platform or "Arcade",
            emulator=emulator,
            pid=pid,
            launch_method=launch_method,
            player=player,
            rom_name=rom_name,
        )
    )

    _active_game = {
        "session_id": session.get("session_id"),
        "game_name": game_name,
        "game_id": game_id,
        "rom_name": rom_name or "",
        "platform": platform or "Arcade",
        "emulator": emulator,
        "pid": pid,
        "player": player,
        "source": source,
        "launch_method": launch_method,
        "started_at": session.get("started_at") or datetime.now(timezone.utc).isoformat(),
    }

    if pid:
        try:
            from backend.services.game_lifecycle import track_game_launch

            track_game_launch(
                game_id=game_id or rom_name or game_name,
                game_title=game_name,
                platform=platform or "Arcade",
                pid=pid,
                emulator=emulator,
                rom_name=rom_name,
                source=source,
                launch_method=launch_method,
                player=player,
                session_id=session.get("session_id"),
                tags=tags,
                dispatch_commercial_lighting=False,
            )
            return "tracked"
        except Exception as e:
            logger.warning(f"[Bridge] PID tracking unavailable: {e} - using lightweight tracking")
            return "tracked_lightweight"

    return "tracked_lightweight"


async def _bridge_on_game_stop(
    claimed_game: Optional[Dict[str, Any]] = None,
) -> str:
    """Trigger score capture and attempt tracking when a game stops."""
    game_info = (
        dict(claimed_game)
        if claimed_game is not None
        else _claim_active_game_for_cleanup()
    )
    if not game_info:
        logger.info("[Bridge] No active game to stop - may have been stopped by PID monitor")
        return "no_active_game"

    game_name = game_info.get("game_name", "Unknown")
    game_id = game_info.get("game_id")
    rom_name = game_info.get("rom_name", "")
    platform = game_info.get("platform", "Arcade")
    player = game_info.get("player")

    logger.info(f"[Bridge] Game stopped: {game_name} - evaluating score capture")

    tracking_service = get_score_tracking_service(_DRIVE_ROOT)
    session = tracking_service.close_session(
        session_id=game_info.get("session_id"),
        game_id=game_id,
        title=game_name,
        pid=game_info.get("pid"),
        rom_name=rom_name,
    )
    if not session:
        logger.info(f"[Bridge] Score session already closed for {game_name} - skipping duplicate stop handling")
        return "already_closed"

    is_mame = platform.lower() in ("arcade", "mame") or "mame" in platform.lower()
    status = "pending_review"

    if is_mame and rom_name:
        try:
            from backend.services.hiscore_watcher import get_watcher

            watcher = get_watcher()
            result = await asyncio.to_thread(watcher.sync_all)
            synced = list(result.keys()) if isinstance(result, dict) else []
            entries = watcher.get_game_scores(rom_name)
            top_entry = entries[0] if entries else None
            strategy_name = "mame_hiscore"
            if top_entry and str(top_entry.get("source", "")).lower() in {"mame_lua", "arcade_assistant_scores"}:
                strategy_name = "mame_lua"
            elif not top_entry and getattr(watcher, "_lua_scores_path", None):
                sync_lua_scores = getattr(watcher, "_sync_lua_scores", None)
                if callable(sync_lua_scores):
                    try:
                        sync_lua_scores(broadcast=False)
                        entries = watcher.get_game_scores(rom_name)
                        if entries:
                            top_entry = next(
                                (
                                    entry for entry in entries
                                    if str(entry.get("source", "")).lower() in {"mame_lua", "arcade_assistant_scores"}
                                ),
                                entries[0],
                            )
                            strategy_name = "mame_lua"
                    except Exception as lua_error:
                        logger.debug(f"[Bridge] MAME Lua fallback lookup failed: {lua_error}")
            if top_entry:
                tracking_service.record_auto_capture(
                    session,
                    strategy_name=strategy_name,
                    score=int(top_entry.get("score", 0)),
                    confidence=1.0,
                    player=player or top_entry.get("name"),
                    metadata={
                        "rom_name": rom_name,
                        "source": top_entry.get("source") or strategy_name,
                        "synced_games": synced,
                    },
                )
                status = "captured_auto"
            else:
                tracking_service.record_pending_review(
                    session,
                    strategy_name="mame_hiscore",
                    reason="mame_sync_no_score",
                    metadata={"rom_name": rom_name},
                )
        except Exception as e:
            logger.warning(f"[Bridge] MAME hiscore sync failed (non-critical): {e}")
            tracking_service.record_failure(session, strategy_name="mame_hiscore", reason=str(e))
            status = "failed"
    else:
        try:
            from backend.services.vision_score_service import get_vision_score_service

            vision_service = get_vision_score_service()
            result = None
            if vision_service:
                result = await vision_service.process_game_exit(
                    game_rom=rom_name or game_id or game_name,
                    player_name=player,
                )

            if result and result.get("score") is not None:
                confidence = float(result.get("confidence") or 0.0)
                evidence_path = result.get("image_path") or result.get("screenshot_path")
                if confidence >= 0.85:
                    tracking_service.record_auto_capture(
                        session,
                        strategy_name="vision",
                        score=int(result.get("score")),
                        confidence=confidence,
                        evidence_path=evidence_path,
                        player=player,
                        metadata={"screen_type": result.get("screen_type")},
                    )
                    status = "captured_auto"
                else:
                    tracking_service.record_pending_review(
                        session,
                        strategy_name="vision",
                        confidence=confidence,
                        raw_score=int(result.get("score")),
                        evidence_path=evidence_path,
                        reason="vision_low_confidence",
                        metadata={"screen_type": result.get("screen_type")},
                    )
            else:
                strategy_name = (session.get("strategy") or {}).get("primary") or "vision"
                tracking_service.record_pending_review(
                    session,
                    strategy_name=strategy_name,
                    reason="vision_no_score",
                    metadata={"rom_name": rom_name, "game_id": game_id},
                )
        except Exception as e:
            logger.warning(f"[Bridge] Vision capture failed (non-critical): {e}")
            tracking_service.record_failure(session, strategy_name="vision", reason=str(e))
            status = "failed"

    try:
        import httpx
        await asyncio.to_thread(
            httpx.post,
            "http://localhost:8787/api/scorekeeper/broadcast",
            json={
                "type": "score_updated",
                "games": [rom_name] if rom_name else [],
                "source": "launchbox_bridge_stop",
                "game_title": game_name,
                "game_id": game_id or rom_name,
            },
            timeout=2.0,
        )
    except Exception as e:
        logger.debug(f"[Bridge] Score broadcast failed (non-critical): {e}")

    return status


# ============================================================================
# Session Bridge (Break 5 fix) - Write game context to Supabase session
# ============================================================================


async def _bridge_update_session(game_name: str, rom_name: Optional[str], platform: Optional[str]) -> None:
    """Write current game context into aa_lora_sessions so Sam can hydrate the active player."""
    try:
        import httpx
        await asyncio.to_thread(
            httpx.post,
            "http://localhost:8787/api/lora/session/update-context",
            json={
                "game_name": game_name,
                "rom_name": rom_name or "",
                "platform": platform or "Arcade",
            },
            timeout=2.0,
        )
        logger.info(f"[SessionBridge] Context pushed to LoRa session: {game_name}")
    except Exception as e:
        # Non-critical - session bridge is best-effort
        logger.debug(f"[SessionBridge] Failed to update session (non-critical): {e}")


async def _bridge_clear_session() -> None:
    """Clear game context from session on game stop."""
    try:
        import httpx
        await asyncio.to_thread(
            httpx.post,
            "http://localhost:8787/api/lora/session/clear-context",
            json={},
            timeout=2.0,
        )
        logger.info("[SessionBridge] Game context cleared from LoRa session")
    except Exception as e:
        logger.debug(f"[SessionBridge] Failed to clear session (non-critical): {e}")


async def _push_marquee_game_state(
    *,
    game_name: str,
    game_id: Optional[str],
    platform: Optional[str],
    rom_name: Optional[str],
    source: str,
) -> None:
    """Write marquee state for a launched game without blocking launch flow."""
    try:
        from backend.routers import marquee as marquee_router

        await asyncio.to_thread(
            marquee_router.persist_current_game,
            {
                "game_id": game_id,
                "title": game_name,
                "platform": platform or "Arcade",
                "region": "North America",
                "rom_name": rom_name,
                "source": source,
                "mode": "video",
                "event_type": "GAME",
            },
        )
    except Exception as exc:
        logger.warning("[GameStart] Marquee switch failed: %s", exc)


async def _push_marquee_idle_state(source: str) -> None:
    """Return marquee state to idle without blocking stop flow."""
    try:
        from backend.routers import marquee as marquee_router

        await asyncio.to_thread(marquee_router.reset_marquee_to_idle, source)
    except Exception as exc:
        logger.warning("[GameStop] Marquee idle reset failed: %s", exc)


_game_stop_cleanup_task: Optional[asyncio.Task] = None
_GAME_STOP_START_WAIT_SECONDS = 15.0


def _schedule_task(coroutine):
    """Schedule non-blocking lifecycle work from an active request loop."""
    return asyncio.create_task(coroutine)


async def _stop_commercial_blinky_if_active() -> str:
    """Restore game lighting through the shared commercial-owner gate."""
    try:
        result = await restore_game_lighting_on_exit()
    except Exception as exc:
        logger.error("[GameStop] Commercial restore failed: %s", exc)
        return f"error: {exc}"

    if result.get("noop"):
        return "no_state"
    if result.get("success"):
        return "stopped"

    message = (
        result.get("restore_message")
        or result.get("message")
        or "commercial restore failed"
    )
    logger.error("[GameStop] Commercial restore failed: %s", message)
    return f"error: {message}"


async def _run_game_stop_cleanup(
    claimed_game: Optional[Dict[str, Any]],
) -> Dict[str, str]:
    """Restore LEDs and finish every side effect owned by one router claim."""
    blinky_status = await _stop_commercial_blinky_if_active()

    if claimed_game is None:
        return {
            "ledblinky_status": blinky_status,
            "score_tracking": "no_active_game",
        }

    try:
        score_status = await _bridge_on_game_stop(claimed_game)
    except Exception as exc:
        logger.error("[GameStop] Score finalization failed: %s", exc)
        score_status = f"error: {exc}"

    cleanup_results = await asyncio.gather(
        _bridge_clear_session(),
        _push_marquee_idle_state("game_lifecycle_stop"),
        return_exceptions=True,
    )
    for label, result in zip(("session clear", "marquee idle"), cleanup_results):
        if isinstance(result, BaseException):
            logger.error("[GameStop] %s cleanup failed: %s", label, result)

    return {
        "ledblinky_status": blinky_status,
        "score_tracking": score_status,
    }


def _completed_game_stop_cleanup_failure(
    completed_task: asyncio.Task,
) -> Optional[str]:
    if completed_task.cancelled():
        return "interrupted"
    error = completed_task.exception()
    if error is not None:
        return f"exception: {error}"
    result = completed_task.result()
    if isinstance(result, dict):
        blinky_status = str(result.get("ledblinky_status") or "").strip()
        if blinky_status.casefold().startswith("error:"):
            return blinky_status
    return None


def _clear_game_stop_cleanup_task(completed_task: asyncio.Task) -> None:
    global _game_stop_cleanup_task
    failure = _completed_game_stop_cleanup_failure(completed_task)
    if failure is not None:
        logger.error("[GameStop] Queued cleanup remains blocked: %s", failure)
        return
    if _game_stop_cleanup_task is completed_task:
        _game_stop_cleanup_task = None


def _queue_game_stop_cleanup_with_claim() -> Tuple[Optional[asyncio.Task], bool]:
    """Queue one cleanup and report whether this caller claimed game state."""
    global _active_game, _game_stop_cleanup_task
    current = _game_stop_cleanup_task
    if current is not None and not current.done():
        return current, False

    claimed_game = _claim_active_game_for_cleanup()
    cleanup_coroutine = _run_game_stop_cleanup(claimed_game)
    try:
        task = _schedule_task(cleanup_coroutine)
    except Exception:
        cleanup_coroutine.close()
        if claimed_game is not None and not _active_game:
            _active_game = claimed_game
        raise
    if task is None:
        cleanup_coroutine.close()
        if claimed_game is not None and not _active_game:
            _active_game = claimed_game
        return None, False
    _game_stop_cleanup_task = task
    task.add_done_callback(_clear_game_stop_cleanup_task)
    return task, claimed_game is not None


def _queue_game_stop_cleanup() -> Optional[asyncio.Task]:
    """Queue cleanup while preserving the established task-or-None contract."""
    task, _claimed = _queue_game_stop_cleanup_with_claim()
    return task


async def _wait_for_game_stop_cleanup_before_start() -> Optional[str]:
    """Keep an old cleanup from overwriting the next game's state."""
    current = _game_stop_cleanup_task
    if current is None or current is asyncio.current_task():
        return None
    if current.done():
        failure = _completed_game_stop_cleanup_failure(current)
        if failure == "interrupted":
            return "Previous game cleanup was interrupted. Nothing new was launched."
        if failure is not None:
            logger.error("[GameStart] Previous game cleanup failed: %s", failure)
            return "Previous game cleanup failed. Nothing new was launched."
        return None
    try:
        await asyncio.wait_for(
            asyncio.shield(current),
            timeout=_GAME_STOP_START_WAIT_SECONDS,
        )
    except asyncio.CancelledError:
        if current.cancelled():
            return "Previous game cleanup was interrupted. Nothing new was launched."
        raise
    except TimeoutError:
        return "Previous game cleanup is still running. Nothing new was launched."
    except Exception as exc:
        logger.error("[GameStart] Previous game cleanup failed: %s", exc)
        return "Previous game cleanup failed. Nothing new was launched."
    failure = _completed_game_stop_cleanup_failure(current)
    if failure is not None:
        logger.error("[GameStart] Previous game cleanup failed: %s", failure)
        return "Previous game cleanup failed. Nothing new was launched."
    return None


# ============================================================================
# Endpoints
# ============================================================================


async def _read_proof_payload(request: Request) -> Dict[str, Any]:
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    return payload if isinstance(payload, dict) else {"value": payload}


@router.get("/lifecycle-proof/status")
async def lifecycle_proof_status() -> Dict[str, Any]:
    """Return proof-only plugin lifecycle callback state."""
    return _get_lifecycle_proof_status()


@router.post("/lifecycle-proof/start")
async def lifecycle_proof_start(request: Request) -> Dict[str, Any]:
    payload = await _read_proof_payload(request)
    event = _normalize_lifecycle_proof_payload(payload, "start")
    return {
        "success": True,
        "event": "plugin_lifecycle_start_proof",
        "recorded": event,
        "plugin_lifecycle": _get_lifecycle_proof_status()["plugin_lifecycle"],
        "notes": ["Proof only. Does not start LEDBlinky or launch a game."],
    }


@router.post("/lifecycle-proof/exit")
async def lifecycle_proof_exit(request: Request) -> Dict[str, Any]:
    payload = await _read_proof_payload(request)
    event = _normalize_lifecycle_proof_payload(payload, "exit")
    return {
        "success": True,
        "event": "plugin_lifecycle_exit_proof",
        "recorded": event,
        "plugin_lifecycle": _get_lifecycle_proof_status()["plugin_lifecycle"],
        "notes": ["Proof only. Does not stop LEDBlinky."],
    }


@router.post("/start", response_model=GameLifecycleResponse)
async def game_start(payload: GameStartRequest, request: Request):
    """Handle game start event from Playnite.
    
    Extracts the LED:* Cinema Logic tag from the game's tags,
    triggers LEDBlinky with the appropriate animation, and
    registers the game with the score tracking pipeline.
    
    Example payload:
        {
            "game_name": "Street Fighter II",
            "tags": ["LED:FIGHTING", "Arcade", "MAME"],
            "rom_name": "sf2",
            "platform": "Arcade"
        }
    """
    cleanup_error = await _wait_for_game_stop_cleanup_before_start()
    if cleanup_error:
        return GameLifecycleResponse(
            success=False,
            event="game_start",
            game_name=payload.game_name,
            ledblinky_status="blocked",
            score_tracking="blocked",
            message=cleanup_error,
        )

    cinema_tag = _extract_cinema_tag(payload.tags)
    launch_genre = resolve_genre_key(tags=payload.tags, cinema_tag=cinema_tag)
    drive_root = _runtime_state_drive_root_for_stamp(request) or Path(_DRIVE_ROOT)
    identity = _resolve_commercial_game_identity(payload, drive_root)
    rom_name = identity["rom"]
    emulator = identity["emulator"]
    platform = payload.platform or identity["platform"]
    game_id = identity["game_id"]
    
    logger.info(
        f"[GameStart] {payload.game_name} | genre={launch_genre or 'default'} | tag={cinema_tag} | "
        f"rom={rom_name or 'unresolved'} | platform={platform}"
    )
    
    animation = resolve_animation_code(genre=launch_genre, tags=payload.tags, cinema_tag=cinema_tag)
    
    # Commercial LEDBlinky owns the cabinet; failure is reported without HID fallback.
    blinky_status = await _call_ledblinky(
        animation,
        rom_name,
        cinema_tag=cinema_tag,
        genre=launch_genre,
        emulator=emulator,
    )
    
    # Bridge to score tracking pipeline (Break 1 fix)
    tracking_status = _bridge_track_game(
        payload.game_name,
        rom_name,
        platform,
        game_id=game_id,
        emulator=emulator,
        pid=payload.pid,
        source=payload.source,
        launch_method=payload.launch_method,
        player=payload.player,
        tags=payload.tags,
    )
    
    # Bridge to session store (Break 5 fix) - fire-and-forget
    asyncio.create_task(
        _bridge_update_session(payload.game_name, rom_name, platform)
    )
    asyncio.create_task(
        _push_marquee_game_state(
            game_name=payload.game_name,
            game_id=game_id,
            platform=platform,
            rom_name=rom_name,
            source=payload.source,
        )
    )

    _stamp_runtime_state_from_lifecycle(
        request,
        {
            "frontend": "launchbox",
            "mode": "in_game",
            "game_title": payload.game_name,
            "system_id": platform,
            "game_id": game_id,
            "platform": platform,
            "launchbox_game_id": game_id,
            "rom_name": rom_name or None,
            "game_rom": rom_name or None,
            "emulator": emulator,
            "launch_method": payload.launch_method,
        },
        "start",
    )
    
    return GameLifecycleResponse(
        success=True,
        event="game_start",
        game_name=payload.game_name,
        cinema_tag=cinema_tag,
        ledblinky_status=blinky_status,
        score_tracking=tracking_status,
        message=f"Game started: {payload.game_name} [{cinema_tag or 'no tag'}]",
    )


@router.post("/stop", response_model=GameLifecycleResponse)
async def game_stop(request: Request):
    """Queue game-exit cleanup and return immediately to the plugin."""
    logger.info("[GameStop] Game exited - queueing commercial restore")
    _cleanup_task, cleanup_claimed = _queue_game_stop_cleanup_with_claim()

    if cleanup_claimed:
        _stamp_runtime_state_from_lifecycle(
            request,
            {
                "mode": "browse",
                "game_title": None,
                "system_id": None,
                "game_id": None,
                "platform": None,
                "launchbox_game_id": None,
                "rom_name": None,
                "game_rom": None,
                "emulator": None,
                "launch_method": None,
            },
            "stop",
        )
    
    return GameLifecycleResponse(
        success=True,
        event="game_stop",
        ledblinky_status="queued",
        score_tracking="queued",
        message="Game stop queued - LED restore and hiscore cleanup scheduled",
    )


@router.get("/status")
async def game_lifecycle_status():
    """Health check for game lifecycle endpoints.
    
    Returns LEDBlinky availability, active games from both
    the lightweight tracker and GameLifecycleService.
    """
    ledblinky_found = LEDBLINKY_EXE.exists()
    
    # Get active games from GameLifecycleService (PID-based)
    service_games = []
    try:
        from backend.services.game_lifecycle import get_game_lifecycle
        service = get_game_lifecycle()
        service_games = service.get_active_games()
    except Exception:
        pass
    
    return {
        "status": "operational",
        "ledblinky_path": str(LEDBLINKY_EXE),
        "ledblinky_found": ledblinky_found,
        "drive_root": str(_DRIVE_ROOT),
        "active_game": _active_game if _active_game else None,
        "service_tracked_games": service_games,
        "endpoints": ["/api/game/start", "/api/game/stop", "/api/game/status"],
    }
