from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional

from backend.services import gamepad_preferences as gamepad_prefs
from backend.services.console_wizard_manager import ConsoleWizardManager
from backend.services.device_scanner import scan_devices
from backend.services.policies import require_scope

router = APIRouter(prefix="/local/console_wizard", tags=["console-wizard"])


def _manager(request: Request) -> ConsoleWizardManager:
    drive_root = getattr(request.app.state, "drive_root", None)
    manifest = getattr(request.app.state, "manifest", {}) or {}
    if drive_root is None:
        raise HTTPException(status_code=500, detail="drive_root missing from app state")

    # Ensure manifest has sanctioned_paths to prevent initialization errors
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
            "emulators"
        ]

    return ConsoleWizardManager(drive_root, manifest)


class EmulatorFilter(BaseModel):
    emulators: Optional[List[str]] = Field(
        default=None, description="Subset of emulator IDs to target"
    )


class GenerateConfigsRequest(EmulatorFilter):
    dry_run: bool = True


class RestoreRequest(BaseModel):
    dry_run: bool = False


class SyncRequest(EmulatorFilter):
    force: bool = False
    dry_run: bool = False


class ChuckStatusResponse(BaseModel):
    currentMappingHash: str
    lastSyncedHash: Optional[str]
    isOutOfSync: bool

class ConfigContentsResponse(BaseModel):
    emulator: str
    current_file: Optional[str]
    defaults_file: Optional[str]
    current_text: str
    defaults_text: str
    current_truncated: bool = False
    defaults_truncated: bool = False


def _saved_gamepad_preference_device(
    drive_root,
    *,
    user_profile_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Return a truthful disconnected row for an existing saved mapping."""
    result = gamepad_prefs.read_gamepad_preferences(
        drive_root,
        user_profile_id=user_profile_id,
    )
    preferences = result.get("preferences")
    preferences = preferences if isinstance(preferences, dict) else {}
    mappings = preferences.get("mappings")
    if not isinstance(mappings, dict) or not mappings:
        return None

    identity = preferences.get("gamepad_identity")
    identity = identity if isinstance(identity, dict) else {}
    product = (
        identity.get("transport_name")
        or preferences.get("gamepad_name")
        or "Saved gamepad preferences"
    )
    return {
        "product": product,
        "device_id": "saved-gamepad-preferences",
        "device_class": "saved_gamepad_preferences",
        "suggested_role": "gamepad",
        "controller_domain": "controller_wizard",
        "selectable_by_wizard": True,
        "source": "saved_gamepad_preferences",
        "preference_source": result.get("source"),
        "user_profile_id": result.get("user_profile_id"),
        "connected": False,
        "warning": result.get("warning"),
        "profile_id": preferences.get("profile_id"),
    }


def _normalize_connected_device(device: Dict[str, Any]) -> Dict[str, Any]:
    """Preserve scanner truth while making Wizard ownership explicit."""
    normalized = dict(device)
    role = str(normalized.get("suggested_role") or normalized.get("role") or "").lower()
    domain = str(normalized.get("controller_domain") or "").lower()
    device_class = str(normalized.get("device_class") or "").lower()
    text = " ".join(
        str(normalized.get(key) or "")
        for key in ("product", "name", "manufacturer", "interface", "device_id")
    ).lower()

    is_led = (
        role == "led_controller"
        or domain == "led_blinky"
        or device_class == "led_controller"
        or "led-wiz" in text
        or "ledwiz" in text
    )
    if is_led:
        normalized.update({
            "device_class": "led_controller",
            "suggested_role": "led_controller",
            "controller_domain": "led_blinky",
            "selectable_by_wizard": False,
        })
        return normalized

    is_encoder = role == "arcade_encoder" or any(
        marker in text
        for marker in (
            "arcade encoder", "arcade_encoder", "pactotech", "pacto", "paxco",
            "ipac", "i-pac", "ultimarc", "xin-mo", "xinmo", "zero delay",
            "brook", "encoder board",
        )
    )
    if is_encoder:
        normalized.setdefault("device_class", "arcade_encoder")
        normalized.setdefault("controller_domain", "controller_chuck")
        normalized["selectable_by_wizard"] = False
        return normalized

    is_gamepad = (
        "gamepad" in role
        or "controller" in role
        or bool(normalized.get("xinput"))
        or any(
            marker in text
            for marker in ("gamepad", "controller", "xinput", "dualshock", "8bitdo", "switch pro")
        )
    )
    if is_gamepad:
        normalized.setdefault("device_class", "console_gamepad")
        normalized.setdefault("suggested_role", "gamepad")
        normalized.setdefault("controller_domain", "controller_wizard")
        normalized.setdefault("selectable_by_wizard", True)
    return normalized


@router.get("/emulators")
async def list_emulators(request: Request):
    """Return the discovered console emulator inventory (CW-01)."""
    require_scope(request, "state")
    manager = _manager(request)
    return {"emulators": manager.list_emulators()}


@router.get("/devices")
async def connected_devices(
    request: Request,
    user_profile_id: Optional[str] = Query(None),
):
    """Return live devices without assigning cabinet or LED hardware to Wizard."""
    require_scope(request, "state")
    drive_root = getattr(request.app.state, "drive_root", None)
    if drive_root is None:
        raise HTTPException(status_code=500, detail="drive_root missing from app state")

    exclusion_result = gamepad_prefs.read_wizard_cabinet_exclusions(
        drive_root,
        user_profile_id=user_profile_id,
    )
    exclusions = exclusion_result.get("exclusions") or []

    try:
        active_devices: List[Dict[str, Any]] = []
        ignored_devices: List[Dict[str, Any]] = []
        for raw_device in scan_devices():
            device = _normalize_connected_device(raw_device)
            exclusion = gamepad_prefs.wizard_device_is_excluded(device, exclusions)
            if exclusion:
                ignored_devices.append({
                    **device,
                    "wizard_ignored": True,
                    "wizard_ignore": exclusion,
                    "wizard_ignore_label": exclusion.get("label"),
                })
            else:
                active_devices.append(device)

        has_wizard_gamepad = any(
            device.get("selectable_by_wizard") is True
            and device.get("controller_domain") == "controller_wizard"
            for device in active_devices
        )
        if not has_wizard_gamepad:
            saved_device = _saved_gamepad_preference_device(
                drive_root,
                user_profile_id=user_profile_id,
            )
            if saved_device is not None:
                active_devices.append({
                    **saved_device,
                    "scan_fallback": "saved_gamepad_preferences",
                    "reason": (
                        "No live Console Wizard gamepad was detected; using saved "
                        "Wizard gamepad preferences."
                    ),
                })
    except Exception as exc:
        return JSONResponse(
            status_code=200,
            content={
                "devices": [],
                "ignored_devices": [],
                "wizard_exclusions": exclusions,
                "error": f"Device scan unavailable: {exc}",
                "count": 0,
            },
        )

    return {
        "devices": active_devices,
        "ignored_devices": ignored_devices,
        "wizard_exclusions": exclusions,
        "wizard_exclusion_source": exclusion_result.get("source"),
        "wizard_exclusion_warning": exclusion_result.get("warning"),
        "count": len(active_devices),
    }


@router.post("/generate-configs")
async def generate_configs(
    request: Request,
    payload: GenerateConfigsRequest = Body(default_factory=GenerateConfigsRequest),
):
    """Generate current Console Wizard configs for each emulator (CW-03)."""
    require_scope(request, "config" if not payload.dry_run else "state")
    manager = _manager(request)
    device_id = request.headers.get("x-device-id")
    results = manager.generate_configs(
        payload.emulators, dry_run=payload.dry_run, log_action="generate_configs", device_id=device_id
    )
    return {"dry_run": payload.dry_run, "results": results}


@router.post("/set-defaults")
async def set_defaults(
    request: Request,
    payload: EmulatorFilter = Body(default_factory=EmulatorFilter),
):
    """Snapshot the current configs into defaults (CW-04)."""
    require_scope(request, "config")
    manager = _manager(request)
    results = manager.snapshot_defaults(payload.emulators)
    return {"results": results}


@router.get("/health")
async def health(request: Request):
    """Compare defaults vs current configs and return per-emulator status (CW-05)."""
    require_scope(request, "state")
    manager = _manager(request)
    return {"status": manager.health()}


@router.post("/restore/{emulator}")
async def restore_emulator(
    emulator: str,
    request: Request,
    payload: RestoreRequest = Body(default_factory=RestoreRequest),
):
    """Restore a single emulator from defaults (CW-06)."""
    require_scope(request, "config" if not payload.dry_run else "state")
    manager = _manager(request)
    result = manager.restore_emulator(emulator, dry_run=payload.dry_run)
    return result


@router.post("/restore-all")
async def restore_all(
    request: Request,
    payload: RestoreRequest = Body(default_factory=RestoreRequest),
):
    """Restore all emulators from defaults (CW-07)."""
    require_scope(request, "config" if not payload.dry_run else "state")
    manager = _manager(request)
    results = manager.restore_all(dry_run=payload.dry_run)
    return {"dry_run": payload.dry_run, "results": results}


@router.post("/sync-from-chuck")
async def sync_from_chuck(
    request: Request,
    payload: SyncRequest = Body(default_factory=SyncRequest),
):
    """Detect controls.json changes and regenerate configs (CW-08/CW-09)."""
    require_scope(request, "config" if not payload.dry_run else "state")
    manager = _manager(request)
    device_id = request.headers.get("x-device-id")
    result = manager.sync_from_chuck(payload.emulators, force=payload.force, dry_run=payload.dry_run, device_id=device_id)
    return result


@router.get("/status/chuck", response_model=ChuckStatusResponse)
async def chuck_status(request: Request):
    """Check if Console Wizard is in sync with Controller Chuck mappings (CW-10)."""
    require_scope(request, "state")
    try:
        manager = _manager(request)
        status = manager.get_chuck_status()
        return status
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to load Chuck status: {str(exc)}"
        )


@router.get("/config/{emulator}", response_model=ConfigContentsResponse)
async def read_config_files(emulator: str, request: Request):
    """Return current/default config contents for an emulator (read-only)."""
    require_scope(request, "state")
    manager = _manager(request)
    try:
        return manager.get_config_contents(emulator)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to read configs: {exc}")


# ── WIZ AI Chat ───────────────────────────────────────────────────────────────

