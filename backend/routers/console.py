"""Console Controller Router

REST endpoints for console controller detection and profile management.
Supports Xbox, PlayStation, and Nintendo Switch controllers.
"""

from fastapi import APIRouter, HTTPException, Query, Request, BackgroundTasks
from pydantic import BaseModel, ConfigDict, Field
from typing import List, Dict, Any, Optional
from pathlib import Path
from datetime import datetime
import json
import logging

from ..services.gamepad_detector import (
    detect_controllers,
    get_controller_by_profile_id,
    get_available_profiles,
    get_profile_details,
    invalidate_cache,
    GamepadDetectionError,
    ProfileLoadError
)
from ..services.chuck.detection import (
    detect_board as detect_encoder_board,
    BoardDetectionError,
    BoardNotFoundError,
    BoardTimeoutError,
)
from ..services.encoder_board_registry import encoder_board_profiles
from ..services.usb_detector import (
    USBBackendError,
    USBPermissionError,
    USBDetectionError,
    get_connection_troubleshooting_hints
)
from ..services.retroarch_config_generator import (
    generate_retroarch_config,
    validate_retroarch_config,
    get_retroarch_config_summary,
    RetroArchConfigError
)
from ..services.backup import create_backup, restore_from_backup
from ..services.controller_shared import reject_voice_write
from ..services.diffs import compute_diff, has_changes
from ..services.policies import require_scope, is_allowed_file
from ..services.controller_cascade import enqueue_cascade_job, run_cascade_job
from ..services.controller_baseline import get_cascade_preference
from ..services.canonical_gamepad_mapping import normalize_to_canonical_gamepad_mapping
from ..services.canonical_to_retroarch_preview import translate_canonical_to_retroarch_preview
from ..services import gamepad_preferences as gamepad_prefs

logger = logging.getLogger(__name__)
router = APIRouter()


class ControllerDetectionResponse(BaseModel):
    """Response model for controller detection"""
    controllers: List[Dict[str, Any]]
    count: int
    cache_used: bool = True


class ProfileListResponse(BaseModel):
    """Response model for profile listing"""
    profiles: List[Dict[str, Any]]
    count: int


class ProfileDetailResponse(BaseModel):
    """Response model for single profile details"""
    profile: Dict[str, Any]
    detected: bool = False


class RetroArchConfigRequest(BaseModel):
    """Request model for RetroArch config generation"""
    profile_id: str
    player: int = 1
    system: Optional[str] = None
    include_hotkeys: bool = True
    include_deadzones: bool = True
    mappings: Optional[Dict[str, Any]] = None  # Custom button mappings from wizard
    deadzone: Optional[float] = None  # Custom deadzone from calibration


class WizardTargetPreviewRequest(BaseModel):
    """Preview-only request for a custom gamepad profile across Wizard targets."""
    profile_id: str
    player: int = 1
    mappings: Optional[Dict[str, Any]] = None
    deadzone: Optional[float] = None
    calibration: Optional[Dict[str, Any]] = None


class RetroArchRestoreRequest(BaseModel):
    """Request model for RetroArch restore operations"""
    backup_path: str
    target_file: Optional[str] = None
    dry_run: Optional[bool] = None


class ConsoleApplyConfigRequest(BaseModel):
    """ExecutionCard-gated apply request for Console Wizard previews."""
    context: str = "configs"
    emulator_ids: Optional[List[str]] = None
    preview_summary: Optional[str] = None


# Utility functions
def log_console_wizard_change(
    request: Request,
    drive_root: Path,
    action: str,
    details: Dict[str, Any],
    backup_path: Optional[Path] = None
):
    """Log Console Wizard changes to changes.jsonl"""
    log_file = drive_root / ".aa" / "logs" / "changes.jsonl"
    log_file.parent.mkdir(parents=True, exist_ok=True)

    device = request.headers.get('x-device-id', 'unknown') if hasattr(request, 'headers') else 'unknown'
    panel = request.headers.get('x-panel', 'console_wizard') if hasattr(request, 'headers') else 'console_wizard'

    log_entry = {
        "timestamp": datetime.now().isoformat(),
        "scope": "console_wizard",
        "action": action,
        "details": details,
        "backup_path": str(backup_path) if backup_path else None,
        "device": device,
        "panel": panel,
    }

    with open(log_file, 'a', encoding='utf-8') as f:
        f.write(json.dumps(log_entry) + "\n")


def infer_target_from_backup(drive_root: Path, backup_file: Path) -> Optional[Path]:
    """Best-effort reconstruction of original config path from backup filename."""
    name = backup_file.name
    parts = name.split('_', 1)
    if len(parts) < 2:
        return None
    remainder = parts[1]
    prefix = "config_retroarch_"
    if remainder.startswith(prefix):
        relative = Path("config") / "retroarch" / remainder[len(prefix):]
        return (drive_root / relative).resolve()
    return None


def _console_wizard_manager(request: Request):
    """Create a ConsoleWizardManager with the same sanctioned path defaults as the Wiz router."""
    from ..services.console_wizard_manager import ConsoleWizardManager

    drive_root = getattr(request.app.state, "drive_root", None)
    manifest = getattr(request.app.state, "manifest", {}) or {}
    if drive_root is None:
        raise RuntimeError("drive_root missing from app state")

    if "sanctioned_paths" not in manifest:
        manifest["sanctioned_paths"] = [
            "config/mappings",
            "config/mame",
            "config/retroarch",
            "config/controllers",
            "configs",
            "state",
            "backups",
            "logs",
            "emulators",
        ]

    return ConsoleWizardManager(drive_root, manifest)


@router.get("/controllers", response_model=ControllerDetectionResponse)
async def get_connected_controllers(
    use_cache: bool = Query(default=True, description="Use cached results if available")
):
    """Get all connected console controllers

    Detects Xbox, PlayStation, and Switch controllers via USB.
    Matches detected devices to controller profiles for button/axis mappings.

    Query Parameters:
        - use_cache: Use cached results (5-second TTL) for performance

    Returns:
        List of detected controllers with profile information

    Example Response:
    ```json
    {
        "controllers": [
            {
                "vid": "0x045e",
                "pid": "0x028e",
                "vid_pid": "045e:028e",
                "profile_id": "xbox_360",
                "name": "Xbox 360 Controller",
                "manufacturer": "Microsoft",
                "type": "console_gamepad",
                "detected": true,
                "has_profile": true,
                "button_count": 11,
                "axis_count": 6,
                "features": {"xinput": true}
            }
        ],
        "count": 1,
        "cache_used": true
    }
    ```
    """
    try:
        logger.info("Controller detection endpoint called")
        controllers = detect_controllers(use_cache=use_cache)
        logger.info(f"Controller detection successful: found {len(controllers)} controllers")

        return ControllerDetectionResponse(
            controllers=controllers,
            count=len(controllers),
            cache_used=use_cache
        )

    except USBBackendError as e:
        logger.warning(f"USB backend unavailable: {e}")
        raise HTTPException(
            status_code=503,
            detail={
                "error": "usb_backend_unavailable",
                "message": str(e),
                "hints": get_connection_troubleshooting_hints("gamepad")[:3]
            }
        )
    except USBPermissionError as e:
        logger.warning(f"USB permission denied: {e}")
        raise HTTPException(
            status_code=403,
            detail={
                "error": "usb_permission_denied",
                "message": str(e),
                "hints": ["Run as administrator/root", "Add user to plugdev group (Linux)"]
            }
        )
    except GamepadDetectionError as e:
        logger.error(f"Controller detection failed: {e}")
        raise HTTPException(
            status_code=500,
            detail={
                "error": "controller_detection_failed",
                "message": str(e)
            }
        )
    except Exception as e:
        logger.error(f"Unexpected error in controller detection: {type(e).__name__}: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error": "unexpected_error",
                "message": f"{type(e).__name__}: {str(e)}",
                "hint": "Check backend logs for full traceback"
            }
        )


class EncoderBoardDetectionRequest(BaseModel):
    """Optional payload for encoder board detection.

    `vid_pid_pairs` lets a caller pass an explicit list of VID/PID dictionaries
    (`{"vid": "0x0403", "pid": "0x6001"}`). When omitted the endpoint scans the
    canonical encoder board registry.
    """
    vid_pid_pairs: Optional[List[Dict[str, Any]]] = None
    use_cache: bool = True


class EncoderBoardDetectionResponse(BaseModel):
    boards: List[Dict[str, Any]]
    scanned: int
    cache_used: bool = True


@router.post("/encoder-boards", response_model=EncoderBoardDetectionResponse)
async def detect_encoder_boards(
    payload: Optional[EncoderBoardDetectionRequest] = None,
) -> EncoderBoardDetectionResponse:
    """Scan for arcade encoder boards by VID/PID using Chuck's detection service.

    Wraps `backend.services.chuck.detection.detect_board` over the canonical
    encoder board registry. The Console Wizard panel calls this endpoint
    instead of `/controllers` because that one is gamepad detection (Wiz's
    domain); cabinet operators want the arcade encoder board, not a connected
    Xbox pad.

    TODO(console-wizard-v2): detection returns empty until real PacToTech
    VIDs are populated in configs/encoder_boards.json. The registry currently
    ships placeholder VID/PID entries; V2 backfills the production VIDs once
    they are characterized from a live cabinet.
    """
    request = payload or EncoderBoardDetectionRequest()
    candidates: List[Dict[str, Any]] = list(request.vid_pid_pairs or [])

    if not candidates:
        for profile in encoder_board_profiles():
            descriptors = profile.get("usb_descriptors") or []
            for descriptor in descriptors:
                vid = descriptor.get("vid")
                pid = descriptor.get("pid")
                if vid and pid:
                    candidates.append({"vid": vid, "pid": pid, "profile_id": profile.get("id")})

    detected: List[Dict[str, Any]] = []
    for candidate in candidates:
        vid = str(candidate.get("vid") or "").strip()
        pid = str(candidate.get("pid") or "").strip()
        if not vid or not pid:
            continue
        try:
            board = detect_encoder_board(vid, pid, use_cache=request.use_cache)
        except BoardNotFoundError:
            continue
        except (BoardDetectionError, BoardTimeoutError) as exc:
            logger.info("Encoder board detection skipped %s:%s: %s", vid, pid, exc)
            continue
        detected.append({
            "vid": board.vid,
            "pid": board.pid,
            "vid_pid": board.vid_pid,
            "name": board.name,
            "manufacturer": board.manufacturer,
            "detected": bool(board.detected),
            "status": getattr(board.status, "value", board.status),
            "profile_id": candidate.get("profile_id"),
        })

    logger.info(
        "Encoder board scan complete: scanned=%d detected=%d",
        len(candidates),
        len(detected),
    )
    return EncoderBoardDetectionResponse(
        boards=detected,
        scanned=len(candidates),
        cache_used=request.use_cache,
    )


@router.get("/profiles", response_model=ProfileListResponse)
async def list_controller_profiles():
    """Get list of all available controller profiles

    Returns all supported controller profiles with basic metadata.
    Profiles contain button/axis mappings and RetroArch configurations.

    Returns:
        List of available profiles (Xbox, PlayStation, Switch, etc.)

    Example Response:
    ```json
    {
        "profiles": [
            {
                "profile_id": "xbox_360",
                "name": "Xbox 360 Controller",
                "manufacturer": "Microsoft",
                "type": "console_gamepad",
                "button_count": 11,
                "axis_count": 6,
                "features": {"xinput": true},
                "notes": "Standard Xbox 360 controller layout...",
                "version": "1.0"
            }
        ],
        "count": 3
    }
    ```
    """
    try:
        profiles = get_available_profiles()

        return ProfileListResponse(
            profiles=profiles,
            count=len(profiles)
        )

    except ProfileLoadError as e:
        logger.error(f"Profile loading failed: {e}")
        raise HTTPException(
            status_code=500,
            detail={
                "error": "profile_load_failed",
                "message": str(e),
                "hint": "Check that profile JSON files exist in backend/data/controller_profiles/"
            }
        )
    except Exception as e:
        logger.error(f"Failed to list profiles: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve profiles: {str(e)}"
        )


@router.get("/profiles/{profile_id}", response_model=ProfileDetailResponse)
async def get_profile(profile_id: str):
    """Get detailed information for a specific controller profile

    Returns full profile details including button mappings, axis configurations,
    RetroArch defaults, and feature flags.

    Args:
        profile_id: Profile identifier (e.g., 'xbox_360', 'ps4_dualshock', 'switch_pro')

    Returns:
        Complete profile data with button/axis details

    Example Response:
    ```json
    {
        "profile": {
            "profile_id": "xbox_360",
            "name": "Xbox 360 Controller",
            "manufacturer": "Microsoft",
            "type": "console_gamepad",
            "usb_identifiers": [
                {"vid": "045e", "pid": "028e", "description": "Xbox 360 Wired Controller"}
            ],
            "buttons": {
                "a": {"index": 0, "label": "A", "color": "green"},
                "b": {"index": 1, "label": "B", "color": "red"}
            },
            "dpad": {
                "up": {"index": 12, "label": "D-Pad Up"}
            },
            "axes": {
                "left_stick_x": {"index": 0, "label": "Left Stick X", "deadzone": 0.15}
            },
            "retroarch_defaults": {
                "input_device": "Xbox 360 Controller",
                "input_a_btn": "1"
            },
            "features": {"xinput": true},
            "notes": "Standard Xbox 360 controller layout...",
            "version": "1.0"
        },
        "detected": true
    }
    ```
    """
    try:
        profile = get_profile_details(profile_id)

        if profile is None:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "profile_not_found",
                    "message": f"Profile '{profile_id}' not found",
                    "profile_id": profile_id,
                    "hint": "Use GET /api/local/console/profiles to see available profiles"
                }
            )

        # Check if a controller with this profile is currently connected
        controller = get_controller_by_profile_id(profile_id)
        detected = controller is not None

        return ProfileDetailResponse(
            profile=profile,
            detected=detected
        )

    except HTTPException:
        raise
    except ProfileLoadError as e:
        logger.error(f"Profile loading failed: {e}")
        raise HTTPException(
            status_code=500,
            detail={
                "error": "profile_load_failed",
                "message": str(e)
            }
        )
    except Exception as e:
        logger.error(f"Failed to get profile details: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve profile: {str(e)}"
        )


@router.post("/invalidate-cache")
async def invalidate_controller_cache():
    """Invalidate the controller detection cache

    Forces the next controller detection call to re-enumerate USB devices.
    Use this when you know a controller has been plugged/unplugged.

    Returns:
        Success confirmation
    """
    try:
        invalidate_cache()
        return {
            "status": "cache_invalidated",
            "message": "Controller cache cleared. Next detection will re-enumerate."
        }
    except Exception as e:
        logger.error(f"Failed to invalidate cache: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Cache invalidation failed: {str(e)}"
        )


@router.get("/health")
async def console_health_check():
    """Health check for console controller subsystem

    Verifies that:
    - Controller profiles can be loaded
    - USB backend is available for detection
    - Detection subsystem is operational

    Returns:
        System status and any error messages
    """
    import platform

    status_info = {
        "status": "healthy",
        "platform": platform.system(),
        "profile_status": "unknown",
        "usb_backend": "unknown",
        "error": None
    }

    # Check profile loading
    try:
        profiles = get_available_profiles()
        status_info["profile_status"] = "loaded"
        status_info["profile_count"] = len(profiles)
    except ProfileLoadError as e:
        status_info["status"] = "degraded"
        status_info["profile_status"] = "failed"
        status_info["error"] = f"Profile loading failed: {str(e)}"
        return status_info
    except Exception as e:
        status_info["status"] = "degraded"
        status_info["profile_status"] = "error"
        status_info["error"] = str(e)
        return status_info

    # Check USB detection
    try:
        controllers = detect_controllers(use_cache=False)
        status_info["usb_backend"] = "available"
        status_info["detected_controllers"] = len(controllers)
    except USBBackendError as e:
        status_info["status"] = "degraded"
        status_info["usb_backend"] = "backend_unavailable"
        status_info["error"] = str(e)
    except USBPermissionError as e:
        status_info["status"] = "degraded"
        status_info["usb_backend"] = "permission_denied"
        status_info["error"] = str(e)
    except GamepadDetectionError as e:
        status_info["status"] = "degraded"
        status_info["usb_backend"] = "detection_error"
        status_info["error"] = str(e)

    return status_info


@router.post("/apply-config")
async def apply_console_wizard_config(request: Request, payload: ConsoleApplyConfigRequest):
    """ExecutionCard-gated apply endpoint for Wiz config previews."""
    require_scope(request, "config")
    reject_voice_write(request, "console.apply_config")

    try:
        manager = _console_wizard_manager(request)
        device_id = request.headers.get("x-device-id", "console-wizard")
        emulator_filter = payload.emulator_ids or None
        context = (payload.context or "configs").strip().lower()

        if context == "configs":
            results = manager.generate_configs(
                emulator_filter,
                dry_run=False,
                log_action="execution_card_apply",
                device_id=device_id,
            )
        elif context == "chuck":
            sync_result = manager.sync_from_chuck(
                emulator_filter,
                force=True,
                dry_run=False,
                device_id=device_id,
            )
            results = sync_result.get("results", [])
        else:
            return {
                "status": "error",
                "message": f"Unsupported apply context: {payload.context}",
            }

        written = [entry for entry in results if entry.get("status") == "written"]
        files = [entry.get("target_file") for entry in written if entry.get("target_file")]
        emulators = [entry.get("emulator") for entry in written if entry.get("emulator")]

        summary = payload.preview_summary or (
            "Console Wizard config write completed."
            if written
            else "No config changes were written."
        )

        return {
            "status": "applied",
            "file": files[0] if files else "",
            "files": files,
            "emulators": emulators,
            "results": results,
            "mapping_source": "Cabinet/Chuck controls.json",
            "mapping_source_path": "config/mappings/controls.json",
            "uses_gamepad_preferences": False,
            "gamepad_preferences_path": ".aa/state/controller/gamepad_preferences.json",
            "sync_signature_refreshed": context == "chuck",
            "message": summary,
        }
    except HTTPException as exc:
        detail = exc.detail
        if isinstance(detail, (dict, list)):
            detail = json.dumps(detail)
        logger.warning("Console Wizard apply-config rejected: %s", detail)
        return {
            "status": "error",
            "message": str(detail),
        }
    except Exception as exc:
        logger.exception("Console Wizard apply-config failed: %s", exc)
        return {
            "status": "error",
            "message": f"Failed to apply config: {exc}",
        }


# ========== RetroArch Config Generation Endpoints ==========

WIZARD_TARGET_CANDIDATE_PATHS = {
    "dolphin": "Emulators/Dolphin Tri-Force/User/Config/GCPadNew.ini",
    "cemu": "LaunchBox/Emulators/cemu_1.26.2/controllerProfiles/controller0.xml",
    "rpcs3": "LaunchBox/Emulators/rpcs3/config/config.yml",
    "redream": "LaunchBox/Emulators/redream.x86_64-windows-v1.5.0/redream.cfg",
    "duckstation": "Emulators/Duckstation/settings.ini",
    "ppsspp": "LaunchBox/Emulators/PPSSPPGold/memstick/PSP/SYSTEM/controls.ini",
    "yuzu": "LaunchBox/Emulators/yuzu/user/config/qt-config.ini",
    "citra": "LaunchBox/Emulators/Citra/user/config/qt-config.ini",
    "xenia": "LaunchBox/Emulators/Xenia/xenia.config.toml",
    "vita3k": "LaunchBox/Emulators/Vita3K/config.yml",
}

PCSX2_PORTABLE_CANDIDATE_PATHS = [
    "LaunchBox/Emulators/PCSX2/inis/PCSX2.ini",
    "Emulators/PCSX2/inis/PCSX2.ini",
]


def _target_path_status(
    drive_root: Path,
    manifest: Dict[str, Any],
    relative_path: str,
) -> Dict[str, Any]:
    target_path = drive_root / Path(relative_path)
    sanctioned_paths = manifest.get("sanctioned_paths", [])
    return {
        "target_path": relative_path.replace("\\", "/"),
        "target_exists": target_path.exists(),
        "path_portable": True,
        "path_sanction_ready": is_allowed_file(target_path, drive_root, sanctioned_paths),
    }


def _deferred_target(
    drive_root: Path,
    manifest: Dict[str, Any],
    target_id: str,
    name: str,
    relative_path: str,
    reason: str,
) -> Dict[str, Any]:
    return {
        "target": target_id,
        "name": name,
        "status": "preview_deferred",
        "renderer": "missing",
        **_target_path_status(drive_root, manifest, relative_path),
        "reason": reason,
    }


@router.post("/retroarch/config/preview")
@router.post("/retroarch/preview")
async def preview_retroarch_config(request: Request, config_request: RetroArchConfigRequest):
    """Preview RetroArch config generated from controller profile

    Generates RetroArch .cfg file content from the specified controller profile
    without writing to disk. Returns config content, validation results,
    and summary statistics.

    Args:
        config_request: RetroArch config generation parameters

    Returns:
        Preview with config content, validation, and summary
    """
    try:
        # Get the profile
        profile = get_profile_details(config_request.profile_id)

        if profile is None:
            raise HTTPException(
                status_code=404,
                detail=f"Profile '{config_request.profile_id}' not found"
            )

        # Generate RetroArch config
        cfg_content = generate_retroarch_config(
            profile=profile,
            player=config_request.player,
            system=config_request.system,
            include_hotkeys=config_request.include_hotkeys,
            include_deadzones=config_request.include_deadzones,
            custom_mappings=config_request.mappings,
            deadzone_override=config_request.deadzone,
        )

        # Validate generated config
        validation_errors = validate_retroarch_config(cfg_content)

        # Get summary statistics
        summary = get_retroarch_config_summary(cfg_content)

        # Determine target file path
        system_part = f"_{config_request.system}" if config_request.system else ""
        target_file = f"config/retroarch/{config_request.profile_id}{system_part}_p{config_request.player}.cfg"

        return {
            "cfg_content": cfg_content,
            "validation": {
                "valid": len(validation_errors) == 0,
                "errors": validation_errors
            },
            "summary": summary,
            "source_profile": config_request.profile_id,
            "target_file": target_file,
            "player": config_request.player,
            "system": config_request.system
        }

    except RetroArchConfigError as e:
        raise HTTPException(
            status_code=400,
            detail=f"RetroArch config generation failed: {str(e)}"
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"RetroArch config preview error: {e}")
        raise HTTPException(status_code=500, detail=f"Preview failed: {str(e)}")


@router.post("/gamepad/wizard-targets/preview")
async def preview_gamepad_wizard_targets(request: Request, preview_request: WizardTargetPreviewRequest):
    """Preview selected gamepad profile readiness for Wizard-owned targets.

    This endpoint is intentionally read-only. It renders the existing RetroArch
    preview and returns deterministic path/status metadata for the remaining
    Wizard-owned targets without writing emulator configs, manifests, backups,
    or logs.
    """
    require_scope(request, "state")

    try:
        drive_root = request.app.state.drive_root
        manifest = request.app.state.manifest
        profile = get_profile_details(preview_request.profile_id)

        if profile is None:
            raise HTTPException(
                status_code=404,
                detail=f"Profile '{preview_request.profile_id}' not found"
            )

        cfg_content = generate_retroarch_config(
            profile=profile,
            player=preview_request.player,
            include_hotkeys=True,
            include_deadzones=True,
            custom_mappings=preview_request.mappings,
            deadzone_override=preview_request.deadzone,
        )
        validation_errors = validate_retroarch_config(cfg_content)
        summary = get_retroarch_config_summary(cfg_content)
        retroarch_target_file = (
            f"config/retroarch/{preview_request.profile_id}_p{preview_request.player}.cfg"
        )

        targets = [
            {
                "target": "retroarch",
                "name": "RetroArch",
                "status": "preview_available",
                "renderer": "implemented",
                "target_path": retroarch_target_file,
                "target_exists": (drive_root / Path(retroarch_target_file)).exists(),
                "path_portable": True,
                "path_sanction_ready": is_allowed_file(
                    drive_root / Path(retroarch_target_file),
                    drive_root,
                    manifest.get("sanctioned_paths", []),
                ),
                "reason": "RetroArch preview renderer is available; no files were written.",
                "cfg_content": cfg_content,
                "summary": summary,
                "validation": {
                    "valid": len(validation_errors) == 0,
                    "errors": validation_errors,
                },
            },
        ]
        for target_id, name in [
            ("dolphin", "Dolphin"),
            ("cemu", "Cemu"),
            ("rpcs3", "RPCS3"),
            ("redream", "Dreamcast / ReDream"),
            ("duckstation", "DuckStation"),
            ("ppsspp", "PPSSPP"),
            ("yuzu", "Yuzu"),
            ("citra", "Citra"),
            ("xenia", "Xenia"),
            ("vita3k", "Vita3K"),
        ]:
            targets.append(
                _deferred_target(
                    drive_root,
                    manifest,
                    target_id,
                    name,
                    WIZARD_TARGET_CANDIDATE_PATHS[target_id],
                    "Use first-screen Auto-Configure All for guarded live writes; this handheld profile report is preview-only.",
                )
            )

        pcsx2_portable = next(
            (
                candidate
                for candidate in PCSX2_PORTABLE_CANDIDATE_PATHS
                if (drive_root / Path(candidate)).exists()
            ),
            None,
        )
        if pcsx2_portable:
            targets.append(
                _deferred_target(
                    drive_root,
                    manifest,
                    "pcsx2",
                    "PCSX2",
                    pcsx2_portable,
                    "Portable in-drive PCSX2 target was found, but custom gamepad renderer/apply support is not implemented in Stage 1.",
                )
            )
        else:
            targets.append(
                {
                    "target": "pcsx2",
                    "name": "PCSX2",
                    "status": "deferred",
                    "renderer": "missing",
                    "target_path": None,
                    "target_exists": False,
                    "path_portable": False,
                    "path_sanction_ready": False,
                    "reason": "Current detected PCSX2 config path is user-profile based and not golden-drive portable; no in-drive PCSX2 config target was found.",
                }
            )

        return {
            "status": "ok",
            "preview_only": True,
            "writes_files": False,
            "profile_id": preview_request.profile_id,
            "player": preview_request.player,
            "mapped_buttons": len(preview_request.mappings or {}),
            "targets": targets,
        }

    except RetroArchConfigError as e:
        raise HTTPException(
            status_code=400,
            detail=f"RetroArch config generation failed: {str(e)}"
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Wizard target preview error: {e}")
        raise HTTPException(status_code=500, detail=f"Preview failed: {str(e)}")


@router.post("/retroarch/config/apply")
@router.post("/retroarch/apply")
async def apply_retroarch_config(request: Request, config_request: RetroArchConfigRequest, background_tasks: BackgroundTasks):
    """Generate and write RetroArch config from controller profile

    Creates RetroArch .cfg file from the specified controller profile,
    validates it, and writes to config/retroarch/ with backup.

    Args:
        config_request: RetroArch config generation parameters

    Returns:
        Apply status with backup path and summary
    """
    try:
        # Validate scope header
        require_scope(request, "config")
        reject_voice_write(request, "console.retroarch.config_apply")

        drive_root = request.app.state.drive_root
        manifest = request.app.state.manifest

        # Get the profile
        profile = get_profile_details(config_request.profile_id)

        if profile is None:
            raise HTTPException(
                status_code=404,
                detail=f"Profile '{config_request.profile_id}' not found"
            )

        # Determine config file path
        system_part = f"_{config_request.system}" if config_request.system else ""
        filename = f"{config_request.profile_id}{system_part}_p{config_request.player}.cfg"
        config_file = drive_root / "config" / "retroarch" / filename

        # Validate path is in sanctioned areas
        if not is_allowed_file(config_file, drive_root, manifest["sanctioned_paths"]):
            raise HTTPException(
                status_code=403,
                detail=f"RetroArch config path not in sanctioned areas: {config_file}"
            )

        # Generate RetroArch config
        cfg_content = generate_retroarch_config(
            profile=profile,
            player=config_request.player,
            system=config_request.system,
            include_hotkeys=config_request.include_hotkeys,
            include_deadzones=config_request.include_deadzones,
            custom_mappings=config_request.mappings,
            deadzone_override=config_request.deadzone,
        )

        # Validate generated config
        validation_errors = validate_retroarch_config(cfg_content)
        if validation_errors:
            raise HTTPException(
                status_code=400,
                detail=f"Generated RetroArch config failed validation: {', '.join(validation_errors)}"
            )

        # Ensure directory exists
        config_file.parent.mkdir(parents=True, exist_ok=True)

        # Create backup if file exists
        backup_path = None
        if config_file.exists() and request.app.state.backup_on_write:
            backup_path = create_backup(config_file, drive_root)

        # Write RetroArch config
        with open(config_file, 'w', encoding='utf-8') as f:
            f.write(cfg_content)

        # Get summary for response
        summary = get_retroarch_config_summary(cfg_content)

        # Log the change
        log_console_wizard_change(
            request, drive_root, "retroarch_config_apply",
            {
                "action": "generate_retroarch_config",
                "profile_id": config_request.profile_id,
                "player": config_request.player,
                "system": config_request.system,
                "button_count": summary["button_count"],
                "axis_count": summary["axis_count"],
                "has_deadzones": summary["has_deadzones"],
                "has_hotkeys": summary["has_hotkeys"]
            },
            backup_path
        )

        # Trigger cascade to propagate gamepad config to all emulators
        device_id = request.headers.get("x-device-id", "console-wizard")
        cascade_pref = get_cascade_preference(drive_root)
        
        if cascade_pref == "auto":
            # Auto-trigger cascade in background
            job_record = enqueue_cascade_job(
                drive_root,
                requested_by=device_id,
                metadata={"source": "console_wizard", "profile_id": config_request.profile_id, "player": config_request.player},
                backup=request.app.state.backup_on_write,
            )
            background_tasks.add_task(
                run_cascade_job,
                drive_root,
                manifest,
                job_record["job_id"],
                backup=request.app.state.backup_on_write,
            )
            logger.info(f"[Console Wizard] Auto-cascade triggered: job_id={job_record['job_id']}")

        return {
            "status": "applied",
            "target_file": f"config/retroarch/{filename}",
            "backup_path": str(backup_path) if backup_path else None,
            "summary": summary,
            "validation": {
                "valid": True,
                "errors": []
            },
            "profile_id": config_request.profile_id,
            "player": config_request.player,
            "cascade_triggered": cascade_pref == "auto"
        }

    except RetroArchConfigError as e:
        raise HTTPException(
            status_code=400,
            detail=f"RetroArch config generation failed: {str(e)}"
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"RetroArch config apply error: {e}")
        raise HTTPException(status_code=500, detail=f"Apply failed: {str(e)}")


@router.post("/retroarch/restore")
async def restore_retroarch_config(request: Request, restore_request: RetroArchRestoreRequest):
    """Restore RetroArch configs from a recorded backup snapshot."""
    try:
        require_scope(request, "config")
        reject_voice_write(request, "console.retroarch.restore")

        drive_root = request.app.state.drive_root
        manifest = request.app.state.manifest

        backup_path = Path(restore_request.backup_path)
        if not backup_path.is_absolute():
            backup_path = (drive_root / backup_path).resolve()
        else:
            backup_path = backup_path.resolve()

        backup_root = (drive_root / ".aa" / "backups").resolve()
        try:
            backup_path.relative_to(backup_root)
        except ValueError:
            raise HTTPException(
                status_code=403,
                detail="Backup path must live under drive_root/.aa/backups"
            )

        if not backup_path.exists():
            raise HTTPException(
                status_code=404,
                detail=f"Backup not found: {backup_path}"
            )

        target_file = restore_request.target_file
        target_path: Optional[Path] = None
        if target_file:
            temp_path = Path(target_file)
            if not temp_path.is_absolute():
                temp_path = drive_root / temp_path
            target_path = temp_path.resolve()
            target_file = str(target_path.relative_to(drive_root))
        else:
            target_path = infer_target_from_backup(drive_root, backup_path)
            if target_path is None:
                raise HTTPException(
                    status_code=400,
                    detail="target_file is required for this backup"
                )
            target_file = str(target_path.relative_to(drive_root))

        if not is_allowed_file(target_path, drive_root, manifest["sanctioned_paths"]):
            raise HTTPException(
                status_code=403,
                detail=f"Target path not sanctioned: {target_file}"
            )

        if target_path.exists():
            current_content = target_path.read_text(encoding='utf-8')
        else:
            current_content = ""

        backup_content = backup_path.read_text(encoding='utf-8')
        diff_text = compute_diff(current_content, backup_content, target_file)
        has_diff = has_changes(current_content, backup_content)
        diff_line_count = diff_text.count("\n")

        dry_default = getattr(request.app.state, "dry_run_default", True)
        effective_dry = (
            restore_request.dry_run
            if restore_request.dry_run is not None
            else dry_default
        )

        pre_restore_backup = None
        if not effective_dry:
            if target_path.exists() and request.app.state.backup_on_write:
                pre_restore_backup = create_backup(target_path, drive_root)

            restore_from_backup(backup_path, target_path)

            summary = get_retroarch_config_summary(backup_content)
            log_console_wizard_change(
                request,
                drive_root,
                "retroarch_config_restore",
                {
                    "restored_from": str(backup_path),
                    "target_file": target_file,
                    "lines_changed": diff_line_count,
                    "button_count": summary["button_count"],
                    "axis_count": summary["axis_count"],
                },
                pre_restore_backup,
            )
        else:
            summary = get_retroarch_config_summary(backup_content)

        message = (
            "Preview restore diff generated (dry-run)"
            if effective_dry
            else f"RetroArch config restored from {backup_path.name}"
        )

        return {
            "restored": bool(has_diff and not effective_dry),
            "dry_run": effective_dry,
            "backup_path": str(backup_path),
            "target_file": target_file,
            "diff": diff_text,
            "summary": summary,
            "pre_restore_backup": str(pre_restore_backup) if pre_restore_backup else None,
            "message": message,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"RetroArch config restore error: {e}")
        raise HTTPException(status_code=500, detail=f"Restore failed: {str(e)}")


@router.get("/retroarch/config/validate")
async def validate_existing_retroarch_config(
    request: Request,
    profile_id: str = Query(..., description="Profile ID (e.g., 'xbox_360')"),
    player: int = Query(default=1, description="Player number (1-4)"),
    system: Optional[str] = Query(default=None, description="Optional system override")
):
    """Validate existing RetroArch config file

    Reads the existing config/retroarch/...cfg file (if it exists)
    and validates it for well-formed structure and correctness.

    Args:
        profile_id: Profile identifier (e.g., 'xbox_360', 'ps4_dualshock')
        player: Player number (1-4)
        system: Optional system override (e.g., 'snes', 'genesis')

    Returns:
        Validation results and summary
    """
    try:
        drive_root = request.app.state.drive_root

        # Determine config file path
        system_part = f"_{system}" if system else ""
        filename = f"{profile_id}{system_part}_p{player}.cfg"
        config_file = drive_root / "config" / "retroarch" / filename

        if not config_file.exists():
            return {
                "exists": False,
                "file_path": f"config/retroarch/{filename}",
                "validation": {
                    "valid": False,
                    "errors": ["File does not exist"]
                },
                "summary": None,
                "profile_id": profile_id,
                "player": player,
                "system": system
            }

        # Read existing RetroArch config
        with open(config_file, 'r', encoding='utf-8') as f:
            cfg_content = f.read()

        # Validate
        validation_errors = validate_retroarch_config(cfg_content)

        # Get summary
        summary = get_retroarch_config_summary(cfg_content)

        return {
            "exists": True,
            "file_path": f"config/retroarch/{filename}",
            "validation": {
                "valid": len(validation_errors) == 0,
                "errors": validation_errors
            },
            "summary": summary,
            "profile_id": profile_id,
            "player": player,
            "system": system
        }

    except Exception as e:
        logger.error(f"RetroArch config validation error: {e}")
        raise HTTPException(status_code=500, detail=f"Validation failed: {str(e)}")


# ========== TeknoParrot Config Generation Endpoints ==========

class TeknoParrotConfigRequest(BaseModel):
    """Request model for TeknoParrot config generation"""
    profile_name: str  # e.g., "InitialD8", "HOTD4"
    game_category: Optional[str] = None  # "racing", "lightgun", "generic"
    player: int = 1


@router.post("/teknoparrot/config/preview")
@router.post("/teknoparrot/preview")
async def preview_teknoparrot_config(request: Request, config_request: TeknoParrotConfigRequest):
    """Preview TeknoParrot config generated from current mappings

    Generates TeknoParrot input binding mapping from the current arcade
    panel controls without writing to disk. Returns binding preview,
    category detection, and summary statistics.

    Args:
        config_request: TeknoParrot config generation parameters

    Returns:
        Preview with bindings, validation, and summary
    """
    try:
        from ..services.console_wizard_manager import ConsoleWizardManager
        from ..services.teknoparrot_config_generator import (
            get_schema_for_game,
            build_canonical_mapping,
            preview_tp_config,
            TPGameCategory,
        )

        drive_root = request.app.state.drive_root
        manifest = request.app.state.manifest or {}
        
        manager = ConsoleWizardManager(drive_root, manifest)
        
        # Load current panel mappings
        controls_blob = manager.mapping_service.load_current()
        controls = controls_blob.get("mappings") or {}
        
        if not controls:
            raise HTTPException(
                status_code=404,
                detail="controls.json is empty - run Controller Chuck first."
            )
        
        # Get game schema
        schema = get_schema_for_game(config_request.profile_name)
        category = config_request.game_category or (schema.category.value if schema else "generic")
        
        # Build canonical mapping
        canonical = build_canonical_mapping(
            config_request.profile_name,
            controls,
            player=config_request.player,
        )
        
        if canonical is None:
            # Use generic mapping from wizard
            tp_mapping = manager._teknoparrot_mapping(controls)
            return {
                "profile": config_request.profile_name,
                "category": "generic",
                "supported": False,
                "bindings": tp_mapping.get("bindings", {}),
                "summary": {
                    "controls_mapped": len(tp_mapping.get("bindings", {})),
                    "required_controls": [],
                    "optional_controls": [],
                },
                "message": f"Game '{config_request.profile_name}' not in known database; using generic mapping."
            }
        
        # Check for existing profile path
        profiles_dir = drive_root / "Emulators" / "TeknoParrot" / "UserProfiles"
        profile_path = profiles_dir / canonical.profile
        
        preview = preview_tp_config(profile_path, canonical)
        
        return {
            "profile": canonical.profile,
            "profile_path": preview.profile_path,
            "category": category,
            "supported": True,
            "has_changes": preview.has_changes,
            "changes_count": preview.changes_count,
            "file_exists": preview.file_exists,
            "bindings": canonical.to_dict()["controls"],
            "diffs": preview.to_dict()["diffs"],
            "summary": {
                "controls_mapped": len(canonical.controls),
                "required_controls": canonical.metadata.get("required_controls", []),
                "optional_controls": canonical.metadata.get("optional_controls", []),
            },
            "message": preview.summary,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"TeknoParrot config preview error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Preview failed: {str(e)}")


@router.post("/teknoparrot/config/apply")
@router.post("/teknoparrot/apply")
async def apply_teknoparrot_config(
    request: Request,
    config_request: TeknoParrotConfigRequest,
    background_tasks: BackgroundTasks,
):
    """Generate and apply TeknoParrot config from current mappings

    Creates TeknoParrot input bindings from the current arcade panel controls
    and updates the UserProfile XML with backup.

    Flow:
    1. Build canonical mapping from Chuck's controls.json
    2. Preview diff against current TP profile
    3. Create backup of original XML
    4. Write updated bindings to XML
    5. Log changes to changes.jsonl with before/after values
    6. Update controller baseline

    Args:
        config_request: TeknoParrot config generation parameters

    Returns:
        Apply status with detailed changes
    """
    try:
        require_scope(request, "config")
        reject_voice_write(request, "console.teknoparrot.config_apply")

        from ..services.console_wizard_manager import ConsoleWizardManager
        from ..services.teknoparrot_config_generator import (
            build_canonical_mapping,
            apply_tp_config,
            create_sample_profile,
            TPGameCategory,
        )
        from ..services.controller_baseline import update_controller_baseline

        drive_root = request.app.state.drive_root
        manifest = request.app.state.manifest or {}

        manager = ConsoleWizardManager(drive_root, manifest)

        # Load current panel mappings
        controls_blob = manager.mapping_service.load_current()
        controls = controls_blob.get("mappings") or {}

        if not controls:
            raise HTTPException(
                status_code=404,
                detail="controls.json is empty - run Controller Chuck first."
            )

        # Build canonical mapping
        canonical = build_canonical_mapping(
            config_request.profile_name,
            controls,
            player=config_request.player,
        )

        if canonical is None:
            raise HTTPException(
                status_code=400,
                detail=f"Game '{config_request.profile_name}' is not in the known games database. Supported categories: racing, lightgun, fighting, generic"
            )

        # Determine TeknoParrot profile path
        # Try multiple possible locations
        tp_candidates = [
            drive_root / "Emulators" / "TeknoParrot" / "UserProfiles" / canonical.profile,
            drive_root / "Emulators" / "TeknoParrot Latest" / "UserProfiles" / canonical.profile,
        ]
        
        profile_path = None
        for candidate in tp_candidates:
            if candidate.exists():
                profile_path = candidate
                break
        
        # If no profile exists, create a sample one for testing
        if profile_path is None:
            # Use the first candidate location
            profile_path = tp_candidates[0]
            
            # Create sample profile for testing
            created = create_sample_profile(
                profile_path,
                profile_name=config_request.profile_name,
                category=canonical.category,
            )
            
            if not created:
                raise HTTPException(
                    status_code=500,
                    detail=f"Failed to create TeknoParrot profile at {profile_path}"
                )
            
            logger.info(f"Created sample TeknoParrot profile for testing: {profile_path}")

        # Apply the config (backup -> write XML -> log)
        result = apply_tp_config(
            profile_path=profile_path,
            canonical=canonical,
            drive_root=drive_root,
            backup=request.app.state.backup_on_write,
        )

        if not result.success:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to apply TeknoParrot config: {result.error}"
            )

        # Update controller baseline for cascade awareness
        update_controller_baseline(
            drive_root,
            {
                "emulators": {
                    "teknoparrot": {
                        "status": "configured",
                        "last_game": config_request.profile_name,
                        "last_profile_path": str(profile_path),
                        "last_applied": result.log_entry,
                        "changes_count": result.changes_applied,
                        "message": f"Applied {result.changes_applied} binding changes to {canonical.profile}",
                    }
                }
            },
            backup=False,  # Already backed up the XML
        )

        return {
            "status": "applied",
            "success": True,
            "profile": canonical.profile,
            "profile_path": str(profile_path),
            "category": canonical.category.value,
            "player": config_request.player,
            "changes_applied": result.changes_applied,
            "changes_detail": result.changes_detail,
            "backup_path": result.backup_path,
            "log_entry": result.log_entry,
            "baseline_updated": True,
            "xml_written": True,
            "message": f"Applied {result.changes_applied} binding changes to {canonical.profile}",
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"TeknoParrot config apply error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Apply failed: {str(e)}")


@router.get("/teknoparrot/games")
async def list_teknoparrot_games():
    """List supported TeknoParrot games with category info

    Returns all games that have canonical control schemas defined.
    """
    try:
        from ..services.teknoparrot_config_generator import get_supported_games

        games = get_supported_games()
        return {
            "games": games,
            "count": len(games),
            "categories": ["racing", "lightgun", "fighting", "generic"],
        }
    except Exception as e:
        logger.error(f"TeknoParrot games list error: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to list games: {str(e)}")


@router.get("/teknoparrot/schema/{category}")
async def get_teknoparrot_schema(category: str):
    """Get canonical control schema for a TeknoParrot game category

    Args:
        category: Game category (racing, lightgun, fighting, generic)

    Returns:
        Schema definition with control names and types
    """
    try:
        from ..services.teknoparrot_config_generator import get_schema

        schema = get_schema(category)
        if schema is None:
            raise HTTPException(
                status_code=404,
                detail=f"Unknown category: {category}. Valid: racing, lightgun, fighting, generic"
            )
        return schema
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"TeknoParrot schema error: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get schema: {str(e)}")


# ========== Game Input Router Endpoints ==========

class InputTypeRequest(BaseModel):
    """Request for input type classification."""
    game_title: Optional[str] = None
    platform: Optional[str] = None
    emulator: Optional[str] = None
    core: Optional[str] = None


@router.post("/input-type")
@router.post("/input_type")
async def get_game_input_type(request_data: InputTypeRequest):
    """Classify a game's input type (encoder vs gamepad)

    This determines whether a game should use Controller Chuck's
    arcade encoder mappings or Console Wizard's gamepad profiles.

    Args:
        game_title: Name of the game (optional)
        platform: Platform/system (e.g., "naomi", "ps2", "mame")
        emulator: Emulator being used (e.g., "teknoparrot", "retroarch")
        core: RetroArch core if applicable (e.g., "flycast", "fbneo")

    Returns:
        Input type classification with confidence and reason
    """
    try:
        from ..services.game_input_router import get_input_type

        result = get_input_type(
            game_title=request_data.game_title,
            platform=request_data.platform,
            emulator=request_data.emulator,
            core=request_data.core,
        )
        
        return {
            **result.to_dict(),
            "config_source": "chuck" if result.input_type.value == "encoder" else "wizard",
        }
    except Exception as e:
        logger.error(f"Input type classification error: {e}")
        raise HTTPException(status_code=500, detail=f"Classification failed: {str(e)}")


@router.get("/platforms")
async def list_platform_classifications():
    """List all platform classifications

    Returns lists of platforms classified as encoder (arcade) or gamepad (console),
    plus RetroArch cores for each category.
    """
    try:
        from ..services.game_input_router import get_all_platforms

        return get_all_platforms()
    except Exception as e:
        logger.error(f"Platform list error: {e}")
        raise HTTPException(status_code=500, detail=f"Failed: {str(e)}")


@router.get("/platforms/{platform}")
async def classify_single_platform(platform: str):
    """Classify a single platform as encoder or gamepad

    Args:
        platform: Platform name to classify

    Returns:
        Classification result
    """
    try:
        from ..services.game_input_router import classify_platform, get_input_type

        classification = classify_platform(platform)
        result = get_input_type(platform=platform)
        
        return {
            "platform": platform,
            "classification": classification,
            "input_type": result.input_type.value,
            "confidence": result.confidence,
            "reason": result.reason,
            "config_source": "chuck" if classification == "encoder" else "wizard",
        }
    except Exception as e:
        logger.error(f"Platform classification error: {e}")
        raise HTTPException(status_code=500, detail=f"Failed: {str(e)}")


# ========== Gamepad Preference Persistence ==========


class GamepadPreferencesRequest(BaseModel):
    """Request model for saving gamepad wizard preferences"""
    model_config = ConfigDict(extra="allow")

    profile_id: str
    user_profile_id: Optional[str] = None
    physical_alias: Optional[str] = None
    gamepad_name: Optional[str] = None
    gamepad_identity: Optional[Dict[str, Any]] = None
    usb_identity: Optional[Dict[str, Any]] = None
    mappings: Dict[str, Any] = Field(default_factory=dict)  # { "up": 12, "down": 13, "a": 0, ... }
    deadzone: float = 0.15
    calibration: Optional[Dict[str, Any]] = None  # stick range data


class WizardDeviceRoutingRequest(BaseModel):
    """Wizard-only per-device routing decision for gamepad scans."""
    model_config = ConfigDict(extra="allow")

    user_profile_id: Optional[str] = None
    action: str = "use_gamepad"
    device: Dict[str, Any] = Field(default_factory=dict)


def _profile_name_for_preferences(profile_id: Optional[str]) -> Optional[str]:
    if not profile_id:
        return None
    try:
        profile = get_profile_details(profile_id)
    except Exception:
        return None
    if isinstance(profile, dict):
        return profile.get("name")
    return None


def _normalize_usb_identity(value: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(value, dict):
        return None
    allowed = ("vid", "pid", "vid_pid", "manufacturer", "product", "source")
    normalized = {key: value.get(key) for key in allowed if value.get(key) not in (None, "")}
    return normalized or None


def _identity_confidence(identity: Dict[str, Any], usb_identity: Optional[Dict[str, Any]]) -> str:
    existing = identity.get("confidence")
    if existing in {"low", "medium", "high"}:
        return existing
    if usb_identity:
        return "high"
    if identity.get("profile_id") and identity.get("transport_name"):
        return "medium"
    return "low"


def _identity_note(identity: Dict[str, Any]) -> str:
    existing = identity.get("notes")
    if existing:
        return str(existing)
    transport_name = str(identity.get("transport_name") or "").lower()
    profile_id = str(identity.get("profile_id") or "").lower()
    physical_alias = str(identity.get("physical_alias") or "").lower()
    if "xinput" in transport_name or "xbox" in transport_name:
        if profile_id.startswith("8bitdo") or physical_alias == "apex":
            return "XInput may report compatible controllers as Xbox controllers even when using an 8BitDo/APEX-style profile."
    return ""


def normalize_gamepad_preferences(
    preferences: Dict[str, Any],
    *,
    saved_at: Optional[str] = None,
    transport_source: str = "saved_preference",
    profile_source: str = "restored_from_preferences",
) -> Dict[str, Any]:
    """Normalize legacy gamepad preferences to V2 without changing mappings."""
    normalized: Dict[str, Any] = dict(preferences or {})
    if saved_at is not None:
        normalized["saved_at"] = saved_at
    normalized["version"] = 2

    profile_id = normalized.get("profile_id")
    profile_id = str(profile_id).strip() if profile_id not in (None, "") else ""
    normalized["profile_id"] = profile_id

    identity = normalized.get("gamepad_identity")
    identity = dict(identity) if isinstance(identity, dict) else {}

    physical_alias = normalized.get("physical_alias")
    if physical_alias in ("", None):
        physical_alias = identity.get("physical_alias")
    physical_alias = str(physical_alias).strip() if physical_alias not in ("", None) else None
    normalized["physical_alias"] = physical_alias

    legacy_gamepad_name = normalized.get("gamepad_name")
    transport_name = identity.get("transport_name") or legacy_gamepad_name
    transport_name = str(transport_name).strip() if transport_name not in (None, "") else None
    normalized["gamepad_name"] = transport_name

    profile_name = identity.get("profile_name") or _profile_name_for_preferences(profile_id)
    usb_identity = _normalize_usb_identity(normalized.get("usb_identity"))
    normalized["usb_identity"] = usb_identity

    identity["transport_name"] = transport_name
    identity["transport_source"] = identity.get("transport_source") or transport_source
    identity["profile_id"] = profile_id
    identity["profile_name"] = profile_name or profile_id or None
    identity["profile_source"] = identity.get("profile_source") or profile_source
    identity["physical_alias"] = physical_alias
    identity["confidence"] = _identity_confidence(identity, usb_identity)
    identity["notes"] = _identity_note(identity)
    normalized["gamepad_identity"] = identity

    if not isinstance(normalized.get("mappings"), dict):
        normalized["mappings"] = {}

    return normalized


def _prefs_path(drive_root: Path) -> Path:
    """Canonical path for the gamepad preferences JSON file."""
    return gamepad_prefs.global_preferences_path(drive_root)


def _read_canonical_gamepad_mapping_response(
    drive_root: Path,
    *,
    user_profile_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Build the read-only canonical gamepad response used by preview routes."""
    preference_result = gamepad_prefs.read_gamepad_preferences(
        drive_root,
        user_profile_id=user_profile_id,
    )

    if preference_result.get("status") == "none":
        canonical = normalize_to_canonical_gamepad_mapping(
            {"version": 2, "mappings": {}},
            None,
        )
        return {
            "status": "none",
            "available": False,
            "canonical": canonical,
            "source": "none",
            "user_profile_id": preference_result.get("user_profile_id"),
            "connected": False,
            "warning": preference_result.get("warning"),
        }

    preferences = preference_result.get("preferences")
    preferences = preferences if isinstance(preferences, dict) else {}

    profile_id = preferences.get("profile_id")
    controller_profile = get_profile_details(profile_id) if profile_id else None
    canonical_preferences = dict(preferences)
    if profile_id and controller_profile is None:
        # Without selected catalog data, the endpoint returns the safety
        # envelope but does not pretend the saved mappings are canonical.
        canonical_preferences["mappings"] = {}

    canonical = normalize_to_canonical_gamepad_mapping(
        canonical_preferences,
        controller_profile,
    )

    if profile_id and controller_profile is None:
        return {
            "status": "profile_missing",
            "available": True,
            "profile_id": profile_id,
            "warning": f"Controller profile '{profile_id}' was not found in the profile catalog.",
            "canonical": canonical,
            "source": preference_result.get("source"),
            "user_profile_id": preference_result.get("user_profile_id"),
            "connected": preference_result.get("connected"),
        }

    return {
        "status": "ok",
        "available": True,
        "canonical": canonical,
        "source": preference_result.get("source"),
        "user_profile_id": preference_result.get("user_profile_id"),
        "connected": preference_result.get("connected"),
        "warning": preference_result.get("warning"),
    }


@router.get("/gamepad/preferences")
async def get_gamepad_preferences(
    request: Request,
    user_profile_id: Optional[str] = Query(None),
):
    """Load previously saved gamepad preferences.

    Returns the JSON blob written by the wizard, or status='none' if no
    preferences have been saved yet.
    """
    try:
        drive_root = request.app.state.drive_root
        result = gamepad_prefs.read_gamepad_preferences(
            drive_root,
            user_profile_id=user_profile_id,
        )
        if result.get("status") == "none":
            return {
                "status": "none",
                "source": "none",
                "user_profile_id": result.get("user_profile_id"),
                "connected": False,
                "warning": result.get("warning"),
            }

        return {
            "status": "ok",
            "preferences": result.get("preferences"),
            "source": result.get("source"),
            "user_profile_id": result.get("user_profile_id"),
            "connected": result.get("connected"),
            "warning": result.get("warning"),
        }

    except json.JSONDecodeError as e:
        logger.warning(f"Corrupt gamepad preferences file: {e}")
        return {"status": "corrupt", "error": str(e)}
    except Exception as e:
        logger.error(f"Failed to load gamepad preferences: {e}")
        raise HTTPException(status_code=500, detail=f"Load failed: {str(e)}")


@router.get("/gamepad/cabinet-exclusions")
async def get_wizard_cabinet_exclusions(
    request: Request,
    user_profile_id: Optional[str] = Query(None),
):
    """Read Wizard-only device ignores from the active user's tendencies."""
    require_scope(request, "state")
    try:
        drive_root = request.app.state.drive_root
        return gamepad_prefs.read_wizard_cabinet_exclusions(
            drive_root,
            user_profile_id=user_profile_id,
        )
    except Exception as e:
        logger.error(f"Failed to load Wizard cabinet exclusions: {e}")
        raise HTTPException(status_code=500, detail=f"Load failed: {str(e)}")


@router.post("/gamepad/cabinet-exclusions")
async def save_wizard_device_routing(
    request: Request,
    payload: WizardDeviceRoutingRequest,
):
    """Save or clear one Wizard device routing decision.

    This only changes Console Wizard visibility/routing memory; it does not
    write emulator config files or Controller Chuck state.
    """
    require_scope(request, "state")
    reject_voice_write(request, "console_wizard.device_routing")
    try:
        drive_root = request.app.state.drive_root
        result = gamepad_prefs.set_wizard_device_routing(
            drive_root,
            user_profile_id=payload.user_profile_id,
            action=payload.action,
            device=payload.device,
        )
        log_console_wizard_change(
            request,
            drive_root,
            "wizard_device_routing",
            {
                "user_profile_id": result.get("user_profile_id"),
                "action": result.get("action"),
                "fingerprint": result.get("fingerprint"),
                "source": result.get("source"),
            },
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Failed to save Wizard device routing: {e}")
        raise HTTPException(status_code=500, detail=f"Save failed: {str(e)}")


@router.get("/gamepad/canonical")
async def get_canonical_gamepad_mapping(
    request: Request,
    user_profile_id: Optional[str] = Query(None),
):
    """Return a read-only CanonicalGamepadMapping V1 view.

    This endpoint derives Wizard gamepad mapping data from saved preferences
    and controller profile catalog data. It does not write preferences, call
    generate-configs, or grant live-write authority.
    """
    try:
        drive_root = request.app.state.drive_root
        return _read_canonical_gamepad_mapping_response(
            drive_root,
            user_profile_id=user_profile_id,
        )

    except json.JSONDecodeError as e:
        logger.warning(f"Corrupt gamepad preferences file: {e}")
        return {"status": "corrupt", "error": str(e)}
    except Exception as e:
        logger.error(f"Failed to derive canonical gamepad mapping: {e}")
        raise HTTPException(status_code=500, detail=f"Canonical mapping failed: {str(e)}")


@router.get("/gamepad/canonical/retroarch-preview")
async def get_canonical_gamepad_retroarch_preview(
    request: Request,
    user_profile_id: Optional[str] = Query(None),
):
    """Return a read-only RetroArch preview derived from CanonicalGamepadMapping V1.

    This route is preview-only. It reads saved Wizard gamepad preferences through
    the canonical gamepad derivation path, calls the pure RetroArch preview
    translator, and never writes preferences, creates files, calls adapters,
    calls generate-configs, or reads Chuck controls.json.
    """
    try:
        drive_root = request.app.state.drive_root
        canonical_response = _read_canonical_gamepad_mapping_response(
            drive_root,
            user_profile_id=user_profile_id,
        )
        preview = translate_canonical_to_retroarch_preview(canonical_response["canonical"])

        return {
            "status": canonical_response["status"],
            "available": canonical_response["available"],
            "profile_id": canonical_response.get("profile_id"),
            "warning": canonical_response.get("warning"),
            "source": canonical_response.get("source"),
            "user_profile_id": canonical_response.get("user_profile_id"),
            "connected": canonical_response.get("connected"),
            "preview": preview,
            "provenance": {
                "canonical_source": "derived_from_saved_wizard_gamepad_preferences",
                "translator": preview.get("generated_by"),
                "access_mode": "read_only",
                "live_write_authority": "none",
            },
        }

    except json.JSONDecodeError as e:
        logger.warning(f"Corrupt gamepad preferences file for RetroArch preview: {e}")
        return {"status": "corrupt", "error": str(e)}
    except Exception as e:
        logger.error(f"Failed to derive RetroArch gamepad preview: {e}")
        raise HTTPException(status_code=500, detail=f"RetroArch preview failed: {str(e)}")


@router.post("/gamepad/preferences")
async def save_gamepad_preferences(request: Request, prefs: GamepadPreferencesRequest):
    """Persist gamepad wizard preferences to disk.

    Writes to A:/.aa/state/controller/gamepad_preferences.json using
    the atomic temp-file + rename pattern. This stores Controller Wizard
    gamepad setup state only; generate-configs still reads Chuck controls.json.
    """
    try:
        drive_root = request.app.state.drive_root
        payload = gamepad_prefs.normalize_gamepad_preferences(
            prefs.model_dump(),
            saved_at=datetime.now().isoformat(),
            transport_source="browser_gamepad_api",
            profile_source="user_selected",
        )
        save_result = gamepad_prefs.save_gamepad_preferences(
            drive_root,
            payload,
            user_profile_id=prefs.user_profile_id,
            saved_at=payload.get("saved_at"),
        )

        # Log the change
        log_console_wizard_change(
            request, drive_root, "gamepad_preferences_save",
            {
                "profile_id": prefs.profile_id,
                "user_profile_id": save_result.get("user_profile_id"),
                "source": save_result.get("source"),
                "mapped_buttons": len(prefs.mappings),
                "deadzone": prefs.deadzone,
            },
        )

        logger.info(f"Gamepad preferences saved: profile={prefs.profile_id}, buttons={len(prefs.mappings)}")

        return {
            "status": "saved",
            "source": save_result.get("source"),
            "path": save_result.get("path"),
            "global_path": save_result.get("global_path"),
            "user_profile_id": save_result.get("user_profile_id"),
            "profile_id": prefs.profile_id,
            "mapped_buttons": len(prefs.mappings),
        }

    except Exception as e:
        logger.error(f"Failed to save gamepad preferences: {e}")
        raise HTTPException(status_code=500, detail=f"Save failed: {str(e)}")
