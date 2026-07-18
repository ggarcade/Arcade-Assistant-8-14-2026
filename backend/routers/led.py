"""LED profile, channel, calibration, and LEDBlinky bridge endpoints."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator, model_validator

from ..constants.paths import Paths
from ..services.blinky_service import BlinkyProcessManager, BlinkyService, find_ledblinky_processes
from ..services.blinky_constitution import (
    BlinkyCapabilityFault,
    reject_voice_write as reject_blinky_voice_write,
)
from ..services.launchbox_parser import parser
from ..services.led_calibration_service import LEDCalibrationService
from ..services.led_device_doctor_service import LEDDeviceDoctorError, LEDDeviceDoctorService
from ..services.led_diagnostic_proof_service import (
    LEDDiagnosticProofService,
    VALID_OBSERVED_RESULTS,
)
from ..services.led_engine import get_led_engine
from ..services.led_engine.led_channel_mapping_service import LEDChannelMappingService
from ..services.led_engine.state import LEDChannelAssignment
from ..services.led_engine.ws_protocol import InvalidLEDMessage, parse_ws_message
from ..services.led_game_profiles import LEDGameProfileStore
from ..services.led_mapping_service import LEDMappingService
from ..services.policies import require_scope
from ..services.supabase_client import send_telemetry as sb_send_telemetry

router = APIRouter()
logger = logging.getLogger(__name__)

WS_REGISTRY_ATTR = "_led_ws_registry"
VENDOR_TOOL_RECENT_SECONDS = 600
_vendor_tool_state: Dict[str, Any] = {
    "last_tool": None,
    "last_launched_at": None,
}


def _ws_registry(app_state) -> Dict[str, Any]:
    registry = getattr(app_state, WS_REGISTRY_ATTR, None)
    if registry is None:
        registry = {"clients": {}}
        setattr(app_state, WS_REGISTRY_ATTR, registry)
    return registry


def _register_ws_client(app_state, connection_id: str, websocket: WebSocket) -> None:
    registry = _ws_registry(app_state)
    client_meta = {
        "id": connection_id,
        "connected_at": datetime.utcnow().isoformat(),
        "client": getattr(websocket.client, "host", "unknown"),
        "port": getattr(websocket.client, "port", None),
        "headers": {
            "x-panel": websocket.headers.get("x-panel"),
            "x-device-id": websocket.headers.get("x-device-id"),
        },
    }
    registry["clients"][connection_id] = client_meta


def _remove_ws_client(app_state, connection_id: str) -> None:
    registry = _ws_registry(app_state)
    registry["clients"].pop(connection_id, None)


def _record_vendor_tool_launch(tool_name: str) -> None:
    _vendor_tool_state["last_tool"] = tool_name
    _vendor_tool_state["last_launched_at"] = datetime.now(timezone.utc).isoformat()


def _vendor_tool_snapshot() -> Dict[str, Any]:
    launched_at = _vendor_tool_state.get("last_launched_at")
    recently_launched = False
    if launched_at:
        try:
            parsed = datetime.fromisoformat(str(launched_at))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            age_seconds = (datetime.now(timezone.utc) - parsed).total_seconds()
            recently_launched = age_seconds <= VENDOR_TOOL_RECENT_SECONDS
        except Exception:
            recently_launched = False
    return {
        "recently_launched": recently_launched,
        "last_tool": _vendor_tool_state.get("last_tool"),
        "last_launched_at": launched_at,
    }


class LEDButtonSetting(BaseModel):
    model_config = ConfigDict(extra="allow")

    color: str = Field(..., description="Hex color code such as #FFAA00")
    pattern: Optional[str] = Field(default=None, description="Optional animation pattern")
    brightness: Optional[int] = Field(default=None, ge=0, le=100)

    @field_validator("color")
    @classmethod
    def validate_color(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("color must be a non-empty string")
        return value


class LEDProfilePayload(BaseModel):
    profile_name: str = Field(..., min_length=1, max_length=120)
    scope: str = Field(default="default")
    game: Optional[str] = None
    buttons: Dict[str, LEDButtonSetting]
    animation: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("buttons")
    @classmethod
    def validate_buttons(cls, value: Dict[str, LEDButtonSetting]) -> Dict[str, LEDButtonSetting]:
        if not value:
            raise ValueError("buttons payload cannot be empty")
        return value


class LEDProfileApplyRequest(LEDProfilePayload):
    dry_run: Optional[bool] = Field(
        default=None,
        description="Override dry-run default from server configuration",
    )


class LEDChannelModel(BaseModel):
    logical_button: str
    device_id: str
    channel_index: int
    label: Optional[str] = None
    vendor_id: Optional[str] = None
    product_id: Optional[str] = None
    board_name: Optional[str] = None


class LEDResolvedButton(BaseModel):
    logical_button: str
    settings: Dict[str, Any]
    channels: List[LEDChannelModel]


class LEDPreviewResponse(BaseModel):
    profile_name: str
    scope: str
    game: Optional[str]
    metadata: Dict[str, Any]
    buttons: Dict[str, LEDButtonSetting]
    resolved_buttons: List[LEDResolvedButton]
    missing_buttons: List[str]
    board: Dict[str, Any]
    target_file: str
    total_channels: int
    diff: str
    has_changes: bool


class LEDProfileApplyResponse(BaseModel):
    status: str
    dry_run: bool
    target_file: str
    backup_path: Optional[str]
    preview: LEDPreviewResponse


class LEDChannelEntry(BaseModel):
    device_id: str = Field(..., min_length=1, max_length=120)
    channel: int = Field(..., ge=1, le=2048)


class LEDChannelUpdatePayload(LEDChannelEntry):
    logical_button: str = Field(..., min_length=2, max_length=64)


class LEDChannelMappingPayload(BaseModel):
    channels: Optional[Dict[str, LEDChannelEntry]] = None
    updates: List[LEDChannelUpdatePayload] = Field(default_factory=list)


class LEDChannelMappingApplyPayload(LEDChannelMappingPayload):
    dry_run: Optional[bool] = Field(
        default=None,
        description="Override dry-run default for channel writes",
    )


class LEDChannelPreviewResponse(BaseModel):
    target_file: str
    diff: str
    has_changes: bool
    total_channels: int
    channels: Dict[str, LEDChannelEntry]
    unmapped: List[str]
    unknown_logical: List[str]


class LEDChannelStateResponse(BaseModel):
    target_file: str
    total_channels: int
    channels: Dict[str, LEDChannelEntry]
    unmapped: List[str]
    unknown_logical: List[str]


class LEDChannelApplyResponse(BaseModel):
    status: str
    dry_run: bool
    target_file: str
    backup_path: Optional[str]
    preview: LEDChannelPreviewResponse


class LEDChannelDeleteResponse(BaseModel):
    status: str
    dry_run: bool
    target_file: str
    backup_path: Optional[str]
    preview: LEDChannelPreviewResponse


class LEDCalibrationStartResponse(BaseModel):
    status: str
    token: str
    started_at: datetime


class LEDCalibrationAssignPayload(BaseModel):
    token: str
    logical_button: str = Field(..., min_length=2, max_length=64)
    device_id: str = Field(..., min_length=1, max_length=120)
    channel: int = Field(..., ge=1, le=2048)
    dry_run: Optional[bool] = None


class LEDCalibrationFlashPayload(BaseModel):
    token: str
    logical_button: Optional[str] = None
    device_id: Optional[str] = None
    channel: Optional[int] = Field(default=None, ge=1, le=2048)
    color: Optional[str] = Field(default="#00E5FF")
    duration_ms: Optional[int] = Field(default=800, ge=100, le=5000)


class LEDCalibrationStopPayload(BaseModel):
    token: str


class LEDCalibrationEscapePayload(BaseModel):
    """Payload for calibration escape hatch (R-20)."""
    token: str
    action: str = Field(..., description="'skip' or 'assign_custom'")
    custom_name: Optional[str] = Field(default=None, description="Hardware name if action is assign_custom")


class LEDGameProfileBindingPayload(BaseModel):
    game_id: str = Field(..., min_length=1)
    profile_name: str = Field(..., min_length=1)


class LEDDesignRememberGamePayload(BaseModel):
    """Persist the current designer layout as a game-bound LED profile."""

    model_config = ConfigDict(populate_by_name=True)

    game_id: str = Field(
        ...,
        min_length=1,
        validation_alias=AliasChoices("game_id", "gameId"),
    )
    profile: LEDProfileApplyRequest


class LEDTestPayload(BaseModel):
    effect: str
    durationMs: Optional[int] = 1000
    color: Optional[str] = "#00E5FF"


class LEDTestAllPayload(BaseModel):
    duration_ms: Optional[int] = Field(default=2000, ge=100, le=10000)


class LEDPatternRequest(BaseModel):
    pattern: str = Field(..., min_length=1)
    params: Dict[str, Any] = Field(default_factory=dict)


class LEDBrightnessPayload(BaseModel):
    level: int = Field(..., ge=0, le=100)


class VoiceAmplitudePayload(BaseModel):
    amplitude: float = Field(..., ge=0.0, le=1.0)


class LEDChannelTestPayload(BaseModel):
    device_id: Optional[str] = Field(default=None, description="LED controller identifier")
    channel: int = Field(..., ge=0, le=2048)
    duration_ms: Optional[int] = Field(default=300, ge=50, le=10000)


class BlinkyFlashPayload(BaseModel):
    """Payload for direct LED flash via BlinkyService."""
    port: int = Field(..., ge=1, le=256, description="LED port number (1-based)")
    intensity: int = Field(default=48, ge=0, le=48, description="Brightness 0-48")
    duration_ms: int = Field(default=500, ge=50, le=5000, description="Flash duration")


class BlinkyTestAllPayload(BaseModel):
    """Payload for testing all LED ports."""
    port_count: int = Field(default=32, ge=1, le=256, description="Number of ports to test")
    delay_ms: int = Field(default=100, ge=50, le=1000, description="Delay between each port")


class LEDRollCallPayload(BaseModel):
    """Payload for a non-persistent LEDBlinky output roll call."""
    max_channels: int = Field(default=32, ge=1, le=256)
    dwell_ms: int = Field(default=250, ge=50, le=3000)
    intensity: int = Field(default=48, ge=0, le=48)


class LEDDiagnosticProofPulsePayload(BaseModel):
    """Pulse one mapped logical LED for hands-free visual proof."""
    logical_button: str = Field(..., min_length=2, max_length=64)
    duration_ms: int = Field(default=700, ge=50, le=5000)
    intensity: int = Field(default=48, ge=0, le=48)


class LEDDiagnosticProofResultPayload(BaseModel):
    """Operator visual result for one LED proof pulse."""
    proof_id: str = Field(..., min_length=4, max_length=80)
    logical_button: str = Field(..., min_length=2, max_length=64)
    observed_result: str = Field(..., min_length=2, max_length=32)
    expected_label: Optional[str] = Field(default=None, max_length=120)
    device_id: Optional[str] = Field(default=None, max_length=120)
    channel: Optional[int] = Field(default=None, ge=1, le=2048)
    command_success: Optional[bool] = None
    observed_label: Optional[str] = Field(default=None, max_length=120)
    spoken_phrase: Optional[str] = Field(default=None, max_length=240)
    note: Optional[str] = Field(default=None, max_length=500)

    @field_validator("observed_result")
    @classmethod
    def validate_observed_result(cls, value: str) -> str:
        normalized = str(value or "").strip().lower()
        if normalized not in VALID_OBSERVED_RESULTS:
            allowed = ", ".join(sorted(VALID_OBSERVED_RESULTS))
            raise ValueError(f"observed_result must be one of: {allowed}")
        return normalized


def _service_from_request(request: Request) -> LEDMappingService:
    return LEDMappingService(request.app.state.drive_root, request.app.state.manifest)


def _binding_store_from_request(request: Request) -> LEDGameProfileStore:
    return LEDGameProfileStore(request.app.state.drive_root, request.app.state.manifest)


def _channel_mapping_service_from_request(request: Request) -> LEDChannelMappingService:
    return LEDChannelMappingService(request.app.state.drive_root, request.app.state.manifest)


def _diagnostic_proof_service_from_request(request: Request) -> LEDDiagnosticProofService:
    return LEDDiagnosticProofService(request.app.state.drive_root, request.app.state.manifest)


def _reject_blinky_voice_write(request: Request, action: str) -> None:
    try:
        confirmed = str(request.headers.get("x-aa-voice-confirmed") or "").strip().lower() == "true"
        reject_blinky_voice_write(request.headers.get("x-turn-mode"), action, confirmed=confirmed)
    except BlinkyCapabilityFault as fault:
        raise HTTPException(status_code=fault.status_code, detail=fault.message) from fault


async def _led_appliance_readiness_payload(request: Request) -> Dict[str, Any]:
    """Compose a read-only, operator-friendly LED Blinky readiness summary."""

    drive_root = Path(request.app.state.drive_root)
    doctor_service = LEDDeviceDoctorService(drive_root)
    doctor_status = await doctor_service.status()
    engine = get_led_engine(request.app.state)
    engine_snapshot = await engine.health_snapshot()

    from ..services.led_blinky_translator import LEDBlinkyTranslator

    export_status = LEDBlinkyTranslator.get_status(drive_root=drive_root)
    export_validation = LEDBlinkyTranslator.validate_xml(drive_root=drive_root)
    manager = doctor_status.get("manager") or {}
    commercial = doctor_status.get("commercial_ledblinky") or {}
    settings = doctor_status.get("settings") or {}
    shim = doctor_status.get("shim") or {}
    process = doctor_status.get("process") or {}
    active_game = bool(
        manager.get("game_lighting_active")
        or manager.get("current_game")
        or manager.get("pending_selection")
    )

    blockers: List[str] = []
    warnings: List[str] = []

    board_count = len(doctor_status.get("detected_boards") or [])
    if board_count <= 0:
        blockers.append("No LED-Wiz board is visible to Windows or Arcade Assistant.")
    if not commercial.get("exists"):
        blockers.append(f"LEDBlinky.exe was not found at {commercial.get('executable_path')}.")
    if not settings.get("exists"):
        blockers.append(f"LEDBlinky Settings.ini was not found at {settings.get('path')}.")
    if active_game:
        blockers.append("A game lighting session is active; stop the game before repair or export writes.")
    if doctor_status.get("repair_available"):
        warnings.append("Device Doctor repair is available.")
    if not export_status.get("json_exists"):
        warnings.append("Mapping calibration required downstairs.")
    if not export_status.get("xml_exists"):
        warnings.append(
            "LEDBlinkyInputMap.xml is missing; sync export from the existing channel map, then prove it downstairs."
            if export_status.get("json_exists")
            else "LEDBlinkyInputMap.xml is missing because the source channel map is not ready."
        )
    elif not export_validation.get("valid"):
        warnings.append("LEDBlinkyInputMap.xml exists but does not validate.")
    elif int(export_validation.get("controller_count") or 0) < board_count:
        warnings.append(
            "LEDBlinkyInputMap.xml does not cover every detected LED-Wiz board; "
            "run the board-aware calibration wizard."
        )

    commercial_process_running = bool(process.get("running") or process.get("process_running"))
    export_ready = bool(
        export_status.get("ready")
        and export_validation.get("valid")
        and int(export_validation.get("controller_count") or 0) >= board_count
    )
    physical_validation_status = (
        "blocked"
        if blockers
        else "pending_downstairs_channel_map_and_roll_call"
        if not export_status.get("json_exists")
        else "pending_downstairs_export_and_roll_call"
        if not export_status.get("xml_exists")
        else "pending_downstairs_roll_call"
        if export_validation.get("valid")
        else "pending_export_repair"
    )
    software_ready = (
        not blockers
        and board_count > 0
        and bool(commercial.get("exists"))
        and bool(settings.get("exists"))
        and not bool(doctor_status.get("repair_available"))
    )
    production_operational = bool(
        software_ready
        and board_count > 0
        and commercial_process_running
        and export_ready
    )
    if not shim.get("daemon_exists") and not production_operational:
        warnings.append("Arcade Assistant LED-Wiz shim daemon is not built; commercial LEDBlinky remains the production authority.")

    if blockers:
        status = "blocked"
        next_action = blockers[0]
    elif doctor_status.get("repair_available"):
        status = "needs_repair"
        next_action = "Run Device Doctor repair after confirmation."
    elif production_operational:
        status = "operational"
        next_action = "Run physical LED roll-call downstairs for output proof."
    elif software_ready:
        status = "software_ready_physical_pending"
        next_action = (
            "Mapping calibration required downstairs."
            if not export_status.get("json_exists")
            else "Sync LEDBlinky export, then run physical LED roll-call downstairs."
            if not export_status.get("xml_exists")
            else "Run physical LED roll-call downstairs."
        )
    elif warnings:
        status = "warning"
        next_action = warnings[0]
    else:
        status = "ready"
        next_action = "Run Roll Call or continue with LED orientation."

    return {
        "status": status,
        "summary": (
            f"LED-Wiz boards detected: {board_count}; "
            f"Device Doctor: {doctor_status.get('status')}; "
            f"LEDBlinky XML valid: {bool(export_validation.get('valid'))}; "
            f"physical validation: {physical_validation_status}."
        ),
        "next_action": next_action,
        "software_ready": software_ready,
        "production_operational": production_operational,
        "production_authority": "commercial_ledblinky" if production_operational else None,
        "physical_validation_status": physical_validation_status,
        "blockers": blockers,
        "warnings": warnings,
        "runtime_devices": engine_snapshot.get("connected_devices") or engine_snapshot.get("devices") or [],
        "logical_device_count": engine_snapshot.get("logical_device_count"),
        "engine_mode": (
            "simulation"
            if engine_snapshot.get("simulation_mode") is True
            else "hardware"
            if engine_snapshot.get("simulation_mode") is False
            else engine_snapshot.get("mode") or "unknown"
        ),
        "engine": engine_snapshot,
        "device_doctor": {
            "status": doctor_status.get("status"),
            "summary": doctor_status.get("summary"),
            "repair_available": doctor_status.get("repair_available"),
            "detected_boards": doctor_status.get("detected_boards") or [],
            "commercial_ledblinky": commercial,
            "settings": settings,
            "shim": shim,
        },
        "ledwiz": {
            "detected": board_count > 0,
            "board_count": board_count,
            "boards": doctor_status.get("detected_boards") or [],
        },
        "physical_boards": doctor_status.get("detected_boards") or [],
        "shim": shim,
        "commercial_ledblinky": commercial,
        "commercial_process": process,
        "channel_source": {
            "json_exists": export_status.get("json_exists"),
            "json_path": export_status.get("json_path"),
            "next_action": export_status.get("next_action"),
        },
        "ledblinky_export": {
            "xml_exists": export_status.get("xml_exists"),
            "xml_path": export_status.get("xml_path"),
            "validation": export_validation,
            "status": export_status,
        },
        "active_game_safety": {
            "active_game": active_game,
            "manager": manager,
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def _channel_mapping_metadata(
    mapping_service: LEDMappingService,
    channels: Dict[str, Any],
) -> Dict[str, List[str]]:
    payload = mapping_service.load_controls_mapping()
    mappings = payload.get("mappings") if isinstance(payload, dict) else {}
    logical_buttons = sorted(mappings.keys()) if isinstance(mappings, dict) else []
    channel_keys = sorted(channels.keys()) if isinstance(channels, dict) else []
    logical_set = set(logical_buttons)
    unmapped = [name for name in logical_buttons if name not in channel_keys]
    unknown = [name for name in channel_keys if name not in logical_set]
    return {"unmapped": unmapped, "unknown_logical": unknown}


def _build_channel_document(
    service: LEDChannelMappingService,
    payload: LEDChannelMappingPayload,
) -> Dict[str, Any]:
    if payload.channels is None:
        working: Dict[str, Any] = service.load_document()
    else:
        working = {"channels": {}}
        for logical_button, entry in payload.channels.items():
            working = service.set_mapping(logical_button, entry.device_id, entry.channel, document=working)
    for update in payload.updates:
        working = service.set_mapping(update.logical_button, update.device_id, update.channel, document=working)
    return working


async def _log_profile_event(
    request: Request,
    action: str,
    target_file: str,
    status: str,
    profile_name: str,
    scope: str,
    total_channels: int,
    backup_path: Optional[str],
) -> None:
    drive_root = request.app.state.drive_root
    log_file = drive_root / ".aa" / "logs" / "led" / "changes.jsonl"

    def _do_log():
        log_file.parent.mkdir(parents=True, exist_ok=True)

        entry = {
            "timestamp": datetime.now().isoformat(),
            "scope": "led_profile",
            "action": action,
            "status": status,
            "target_file": target_file,
            "backup_path": backup_path,
            "profile_name": profile_name,
            "profile_scope": scope,
            "total_channels": total_channels,
            "device": request.headers.get("x-device-id", "unknown"),
            "panel": request.headers.get("x-panel", "unknown"),
        }

        with open(log_file, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")

    await asyncio.to_thread(_do_log)


async def _log_binding_event(
    request: Request,
    action: str,
    game_id: str,
    payload: Dict[str, Any],
    backup_path: Optional[str],
) -> None:
    drive_root = request.app.state.drive_root
    log_file = drive_root / ".aa" / "logs" / "led" / "changes.jsonl"

    def _do_log():
        log_file.parent.mkdir(parents=True, exist_ok=True)

        entry = {
            "timestamp": datetime.now().isoformat(),
            "scope": "led_game_profile",
            "action": action,
            "game_id": game_id,
            "payload": payload,
            "backup_path": backup_path,
            "device": request.headers.get("x-device-id", "unknown"),
            "panel": request.headers.get("x-panel", "unknown"),
        }

        with open(log_file, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")

    await asyncio.to_thread(_do_log)


async def _resolve_game_metadata(game_id: str) -> Dict[str, Any]:
    if not game_id:
        raise HTTPException(status_code=400, detail="game_id is required")

    game = await run_in_threadpool(parser.get_game_by_id, game_id)
    if game is None:
        raise HTTPException(status_code=404, detail=f"LaunchBox game not found: {game_id}")

    def _read(attr: str, default: str = "") -> str:
        if isinstance(game, dict):
            return str(game.get(attr) or default)
        return str(getattr(game, attr, default))

    return {
        "id": _read("id"),
        "title": _read("title", "Unknown"),
        "platform": _read("platform", "Unknown"),
    }


def _assignments_for_ws_command(
    mapping_service: LEDMappingService,
    player: str,
    button: str,
    color: Optional[str],
    state: bool,
) -> List[LEDChannelAssignment]:
    logical_button = f"p{str(player).strip().lower().lstrip('p')}.{str(button).strip().lower()}"
    channels = mapping_service.resolve_logical_button(logical_button)
    assignments: List[LEDChannelAssignment] = []
    for channel in channels:
        assignments.append(
            LEDChannelAssignment(
                device_id=channel.device_id or "mock-led-device",
                channel_index=max(0, int(channel.channel_index) - 1),
                color=color or "#00E5FF",
                logical_button=logical_button,
                active=state,
            )
        )
    return assignments


CALIBRATION_SESSIONS_ATTR = "led_calibration_sessions"


def _calibration_sessions(app_state: Any) -> Dict[str, Dict[str, Any]]:
    sessions = getattr(app_state, CALIBRATION_SESSIONS_ATTR, None)
    if sessions is None:
        sessions = {}
        setattr(app_state, CALIBRATION_SESSIONS_ATTR, sessions)
    return sessions


def _active_calibration_session(app_state: Any, token: str) -> Dict[str, Any]:
    sessions = _calibration_sessions(app_state)
    session = sessions.get(token)
    if not session:
        raise HTTPException(status_code=404, detail="Calibration session not found")
    return session


@router.get("/channels", response_model=LEDChannelStateResponse)
async def get_led_channel_mapping(request: Request) -> Dict[str, Any]:
    """Return the current logical-to-physical LED wiring table."""
    channel_service = _channel_mapping_service_from_request(request)
    mapping_service = _service_from_request(request)
    channels = channel_service.load_channels()
    response: Dict[str, Any] = {
        "target_file": channel_service.relative_target,
        "total_channels": len(channels),
        "channels": channels,
    }
    response.update(_channel_mapping_metadata(mapping_service, channels))
    return response


@router.post("/channels/preview", response_model=LEDChannelPreviewResponse)
async def preview_led_channel_mapping(
    request: Request,
    payload: LEDChannelMappingPayload,
) -> Dict[str, Any]:
    """Preview changes to LED channel wiring before writing the config."""
    channel_service = _channel_mapping_service_from_request(request)
    mapping_service = _service_from_request(request)
    document = _build_channel_document(channel_service, payload)
    preview = channel_service.preview(document)
    channels = dict(preview.response["channels"])
    response = dict(preview.response)
    response["channels"] = channels
    response.update(_channel_mapping_metadata(mapping_service, channels))
    return response


@router.post("/channels/apply", response_model=LEDChannelApplyResponse)
async def apply_led_channel_mapping(
    request: Request,
    payload: LEDChannelMappingApplyPayload,
) -> Dict[str, Any]:
    """Apply LED channel wiring changes with backup/logging."""
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.channel.apply")
    channel_service = _channel_mapping_service_from_request(request)
    mapping_service = _service_from_request(request)
    document = _build_channel_document(channel_service, payload)
    preview_result = channel_service.preview(document)
    dry_default = getattr(request.app.state, "dry_run_default", True)
    dry_run = payload.dry_run if payload.dry_run is not None else dry_default

    channels = dict(preview_result.response["channels"])
    preview_payload = dict(preview_result.response)
    preview_payload["channels"] = channels
    preview_payload.update(_channel_mapping_metadata(mapping_service, channels))

    apply_result = channel_service.apply(document, dry_run=dry_run, request=request, preview=preview_result)
    apply_result["preview"] = preview_payload
    return apply_result


@router.delete("/channels/{logical_button}", response_model=LEDChannelDeleteResponse)
async def delete_led_channel_mapping(
    request: Request,
    logical_button: str,
    dry_run: Optional[bool] = None,
) -> Dict[str, Any]:
    """Delete a logical LED wiring entry."""
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.channel.delete")
    channel_service = _channel_mapping_service_from_request(request)
    mapping_service = _service_from_request(request)
    document = channel_service.remove_mapping(logical_button)
    preview_result = channel_service.preview(document)
    channels = dict(preview_result.response["channels"])
    preview_payload = dict(preview_result.response)
    preview_payload["channels"] = channels
    preview_payload.update(_channel_mapping_metadata(mapping_service, channels))

    dry_run_value = dry_run if dry_run is not None else False
    apply_result = channel_service.apply(
        document,
        dry_run=dry_run_value,
        request=request,
        preview=preview_result,
    )
    apply_result["preview"] = preview_payload
    return apply_result


@router.post("/calibrate/start", response_model=LEDCalibrationStartResponse)
async def start_led_calibration(request: Request) -> Dict[str, Any]:
    """Begin a calibration session for AI/voice workflows."""
    require_scope(request, "config")
    sessions = _calibration_sessions(request.app.state)
    token = uuid4().hex
    now = datetime.utcnow()
    sessions[token] = {"token": token, "started_at": now.isoformat()}
    return {"status": "started", "token": token, "started_at": now}


@router.post("/calibrate/assign", response_model=LEDChannelApplyResponse)
async def calibrate_assign_channel(
    request: Request,
    payload: LEDCalibrationAssignPayload,
) -> Dict[str, Any]:
    """Assign a single logical button to a hardware channel while in calibration mode."""
    require_scope(request, "config")
    _active_calibration_session(request.app.state, payload.token)
    channel_service = _channel_mapping_service_from_request(request)
    mapping_service = _service_from_request(request)
    document = channel_service.set_mapping(
        payload.logical_button,
        payload.device_id,
        payload.channel,
    )
    preview_result = channel_service.preview(document)

    channels = dict(preview_result.response["channels"])
    preview_payload = dict(preview_result.response)
    preview_payload["channels"] = channels
    preview_payload.update(_channel_mapping_metadata(mapping_service, channels))

    dry_default = getattr(request.app.state, "dry_run_default", False)
    dry_run = payload.dry_run if payload.dry_run is not None else dry_default
    apply_result = channel_service.apply(
        document,
        dry_run=dry_run,
        request=request,
        preview=preview_result,
    )
    apply_result["preview"] = preview_payload
    return apply_result


async def _flash_led_channel(
    request: Request,
    device_id: str,
    channel: int,
    logical_button: Optional[str],
    color: str,
    duration_ms: int,
) -> None:
    """Flash an LED channel using BlinkyProcessManager (non-blocking).

    Delegates to BlinkyProcessManager.flash_port() which uses
    asyncio.create_subprocess_exec internally. If LEDBlinky.exe is
    missing, logs a warning gracefully (simulation mode fallback).
    """
    port = int(channel)
    logger.info(f"[Calibration] Flashing channel {channel} for {duration_ms}ms via BlinkyProcessManager")

    try:
        blinky = BlinkyProcessManager.get_instance()
        if not blinky.is_available:
            logger.warning("[Calibration] LEDBlinky.exe not available — simulation mode")
            return
        await blinky.flash_port(port, intensity=48, duration_ms=duration_ms)
        logger.info(f"[Calibration] Channel {channel} flash complete")
    except Exception as e:
        logger.error(f"[Calibration] LED flash failed: {e}")



@router.post("/calibrate/flash")
async def calibrate_flash_channel(request: Request, payload: LEDCalibrationFlashPayload) -> Dict[str, Any]:
    """Flash a channel for confirmation during calibration."""
    require_scope(request, "config")
    _active_calibration_session(request.app.state, payload.token)
    channel_service = _channel_mapping_service_from_request(request)

    device_id = payload.device_id
    channel_value = payload.channel
    logical_button = payload.logical_button

    if logical_button:
        binding = channel_service.resolve(logical_button)
        if binding is None:
            raise HTTPException(status_code=404, detail=f"No wiring exists for {logical_button}")
        device_id = binding.device_id
        channel_value = binding.channel

    if not device_id or channel_value is None:
        raise HTTPException(
            status_code=422,
            detail="device_id and channel are required when logical_button is not provided",
        )

    await _flash_led_channel(
        request,
        device_id=device_id,
        channel=int(channel_value),
        logical_button=logical_button,
        color=payload.color or "#00E5FF",
        duration_ms=payload.duration_ms or 800,
    )

    return {
        "status": "flashing",
        "device_id": device_id,
        "channel": int(channel_value),
        "logical_button": logical_button,
    }


@router.post("/calibrate/stop")
async def stop_led_calibration(request: Request, payload: LEDCalibrationStopPayload) -> Dict[str, Any]:
    """Terminate an active calibration session."""
    require_scope(request, "config")
    sessions = _calibration_sessions(request.app.state)
    session = sessions.pop(payload.token, None)
    if not session:
        raise HTTPException(status_code=404, detail="Calibration session not found")
    return {"status": "stopped", "token": payload.token}


@router.post("/calibrate/escape")
async def calibrate_escape_hatch(
    request: Request,
    payload: LEDCalibrationEscapePayload,
) -> Dict[str, Any]:
    """Handle calibration escape hatch (R-20).

    When a port blinks during calibration but doesn't match any button
    on the UI visualizer (e.g., coin door, trackball, spinner ring),
    the user can skip it or assign a custom hardware name.
    """
    require_scope(request, "config")
    _active_calibration_session(request.app.state, payload.token)

    if payload.action == "skip":
        result = LEDCalibrationService.skip_port()
        logger.info("[Calibration] Escape hatch: skipped port")
        return {"status": "skipped", **result}
    elif payload.action == "assign_custom":
        if not payload.custom_name:
            raise HTTPException(
                status_code=422,
                detail="custom_name is required when action is 'assign_custom'",
            )
        result = LEDCalibrationService.confirm_mapping(
            logical_id=payload.custom_name,
            description=f"Custom hardware: {payload.custom_name}",
        )
        logger.info(f"[Calibration] Escape hatch: assigned custom name '{payload.custom_name}'")
        return {"status": "assigned", "custom_name": payload.custom_name, **result}
    else:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid escape action: {payload.action}. Use 'skip' or 'assign_custom'.",
        )


@router.post("/profile/preview", response_model=LEDPreviewResponse)
async def preview_led_profile(request: Request, payload: LEDProfilePayload) -> Dict[str, Any]:
    """Preview an LED profile by resolving logical buttons to hardware channels."""
    service = _service_from_request(request)
    preview_result = service.preview(payload.dict())
    preview = preview_result.response

    await _log_profile_event(
        request,
        action="led_profile_preview",
        status="preview",
        target_file=preview["target_file"],
        profile_name=preview["profile_name"],
        scope=preview["scope"],
        total_channels=preview["total_channels"],
        backup_path=None,
    )
    return preview


@router.post("/profile/apply", response_model=LEDProfileApplyResponse)
async def apply_led_profile(request: Request, payload: LEDProfileApplyRequest) -> Dict[str, Any]:
    """Apply an LED profile, respecting dry-run + backup policies."""
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.profile.apply")

    service = _service_from_request(request)
    preview_payload = payload.dict(exclude={"dry_run"})
    preview_result = service.preview(preview_payload)
    preview = preview_result.response

    if preview["missing_buttons"]:
        raise HTTPException(
            status_code=422,
            detail={"missing_buttons": preview["missing_buttons"]},
        )

    dry_default = getattr(request.app.state, "dry_run_default", True)
    dry_run = payload.dry_run if payload.dry_run is not None else dry_default
    backup_on_write = getattr(request.app.state, "backup_on_write", True)

    write_result = service.apply(
        preview_payload,
        dry_run=dry_run,
        backup_on_write=backup_on_write,
        preview=preview_result,
    )

    status = write_result["status"]
    await _log_profile_event(
        request,
        action="led_profile_apply",
        status=status,
        target_file=write_result["target_file"],
        profile_name=preview["profile_name"],
        scope=preview["scope"],
        total_channels=preview["total_channels"],
        backup_path=write_result["backup_path"],
    )

    # Telemetry (best-effort)
    try:
        device_id = request.headers.get('x-device-id') or getattr(request.state, 'device_id', '') or os.getenv('AA_DEVICE_ID', '')
        level = 'INFO' if status == 'applied' else 'ERROR'
        msg = f"LED profile '{preview['profile_name']}' {status}"
        await asyncio.to_thread(
            sb_send_telemetry,
            device_id,
            level,
            'LED_PROFILE_APPLY',
            msg,
            {
                'profile_name': preview['profile_name'],
                'scope': preview['scope'],
                'total_channels': preview['total_channels'],
                'target_file': write_result['target_file']
            }
        )
    except Exception:
        pass

    response = {
        "status": status,
        "dry_run": dry_run,
        "target_file": write_result["target_file"],
        "backup_path": write_result["backup_path"],
        "preview": preview,
    }
    await _apply_preview_to_engine(request, preview)
    return response


@router.get("/game-profile")
async def get_led_game_profile(request: Request, game_id: str) -> Dict[str, Any]:
    """Return the LaunchBox metadata and current LED profile binding for a game."""
    store = _binding_store_from_request(request)
    game = await _resolve_game_metadata(game_id)
    binding = store.get_binding(game_id)
    return {"game": game, "binding": binding}


@router.get("/game-profiles")
async def list_led_game_profiles(request: Request) -> Dict[str, Any]:
    """List all stored LaunchBox ↔ LED profile bindings."""
    store = _binding_store_from_request(request)
    bindings = store.list_bindings()
    return {"bindings": bindings, "count": len(bindings)}


def _binding_preview_response(
    game: Dict[str, Any],
    profile_name: str,
    preview: Dict[str, Any],
    profile_path: str,
) -> Dict[str, Any]:
    return {
        "game": game,
        "profile_name": profile_name,
        "profile_path": profile_path,
        "preview": preview,
    }


async def _apply_preview_to_engine(request: Request, preview: Dict[str, Any]) -> None:
    resolved = preview.get("resolved_buttons") or []
    if not resolved:
        return
    try:
        engine = get_led_engine(request.app.state)
        await engine.apply_profile(resolved)
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("LED engine apply failed: %s", exc)


@router.post("/test")
async def trigger_led_test(request: Request, payload: LEDTestPayload) -> Dict[str, Any]:
    """Run a temporary effect through the commercial LEDBlinky authority."""
    require_scope(request, "state")
    effect = payload.effect.lower()
    manager = BlinkyProcessManager.get_instance()
    if effect == "solid":
        try:
            channels = _channel_mapping_service_from_request(request).load_channels()
            stop_result = await manager.stop_effects()
            result = await manager.set_mapped_solid_color(payload.color or "#00E5FF", channels)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not result.get("success"):
            raise HTTPException(status_code=502, detail=f"LEDBlinky solid color failed: {result.get('message')}")
        return {
            "status": "applied",
            "effect": effect,
            "color": result.get("color"),
            "mapped_outputs": result.get("mapped_outputs", 0),
            "controllers": result.get("controllers", []),
            "stop": stop_result,
            "authority": "commercial_ledblinky",
            "message": (
                f"Solid color applied to {result.get('mapped_outputs', 0)} calibrated LED outputs."
            ),
            "timestamp": datetime.now().isoformat(),
        }

    animation_map = {
        "pulse": "slowfadeupdown.lwax",
        "chase": "3forsweep.lwax",
        "rainbow": "random.lwax",
    }
    animation = animation_map.get(effect)
    if animation is None:
        raise HTTPException(status_code=400, detail=f"Invalid effect '{payload.effect}'")
    result = await manager.play_animation(animation)
    if not result.get("success"):
        raise HTTPException(status_code=502, detail=f"LEDBlinky effect failed: {result.get('message')}")
    return {
        "status": "playing",
        "effect": effect,
        "animation": animation,
        "duration_ms": payload.durationMs,
        "timestamp": datetime.now().isoformat(),
    }


@router.post("/test/all")
async def trigger_led_test_all(
    request: Request,
    payload: Optional[LEDTestAllPayload] = None,
) -> Dict[str, Any]:
    """
    Zero-config quick LED test for clone validation.
    Runs a brief pulse pattern across all detected channels.
    Safe in simulation mode.
    
    Requires x-scope: state
    """
    require_scope(request, "state")
    duration_ms = payload.duration_ms if payload and payload.duration_ms else 2000
    manager = BlinkyProcessManager.get_instance()
    result = await manager.play_animation("random.lwax")
    if not result.get("success"):
        raise HTTPException(status_code=502, detail=result.get("message") or "LEDBlinky all-channel test failed")
    boards = await LEDDeviceDoctorService(Path(request.app.state.drive_root)).detect_boards()
    
    return {
        "status": "queued",
        "effect": "rainbow",
        "duration_ms": duration_ms,
        "devices_detected": len(boards),
        "simulation_mode": False,
        "authority": "commercial_ledblinky",
        "timestamp": datetime.now().isoformat(),
        "message": "LEDBlinky all-channel animation started - watch for LED activity",
    }


@router.post("/pattern/run")
async def run_led_pattern(request: Request, payload: LEDPatternRequest) -> Dict[str, Any]:
    require_scope(request, "state")
    animation_map = {
        "idle_pulse": "slowfadeupdown.lwax",
        "breathe": "slowfadeupdown.lwax",
        "rainbow": "random.lwax",
        "chase": "3forsweep.lwax",
        "knight_rider": "3backsweep.lwax",
    }
    animation = animation_map.get(payload.pattern)
    if animation is None:
        raise HTTPException(status_code=400, detail=f"Unsupported commercial LEDBlinky pattern '{payload.pattern}'")
    result = await BlinkyProcessManager.get_instance().play_animation(animation)
    if not result.get("success"):
        raise HTTPException(status_code=502, detail=f"LEDBlinky pattern failed: {result.get('message')}")
    return {
        "status": "playing",
        "pattern": payload.pattern,
        "animation": animation,
        "authority": "commercial_ledblinky",
    }


@router.post("/pattern/clear")
async def clear_led_pattern(request: Request) -> Dict[str, Any]:
    require_scope(request, "state")
    result = await BlinkyProcessManager.get_instance().stop_effects()
    if not result.get("success"):
        raise HTTPException(status_code=502, detail=f"LEDBlinky clear failed: {result.get('message')}")
    return {"status": "cleared", "authority": "commercial_ledblinky", **result}


@router.post("/brightness")
async def update_led_brightness(request: Request, payload: LEDBrightnessPayload) -> Dict[str, Any]:
    require_scope(request, "state")
    engine = get_led_engine(request.app.state)
    await engine.update_brightness(payload.level)
    return {"status": "updated", "level": payload.level}


@router.post("/voice/amplitude")
async def set_voice_amplitude(request: Request, payload: VoiceAmplitudePayload) -> Dict[str, Any]:
    """Update the real-time voice breathing amplitude."""
    require_scope(request, "state")
    engine = get_led_engine(request.app.state)
    await engine.update_voice_amplitude(payload.amplitude)
    return {"status": "ok", "amplitude": payload.amplitude}


@router.post("/refresh")
async def refresh_led_hardware(request: Request) -> Dict[str, Any]:
    """Trigger a hardware rescan to detect newly connected LED devices.
    
    This endpoint allows real-time hardware detection without restarting the backend.
    Call this when LED hardware is connected after startup or to verify hardware status.
    """
    require_scope(request, "state")
    engine = get_led_engine(request.app.state)
    await engine.refresh_devices()
    # Wait briefly for the refresh to process through the engine queue
    await asyncio.sleep(0.15)
    status = await engine.status()
    registry = status.get("registry", {})
    return {
        "status": "refreshed",
        "simulation_mode": registry.get("simulation_mode", True),
        "devices": status.get("devices", []),
        "device_count": len(status.get("devices", [])),
        "hidapi_available": True,  # Will be overwritten below if import fails
        "last_refresh": registry.get("last_refresh"),
        "timestamp": datetime.now().isoformat(),
    }


@router.get("/devices")
async def list_led_devices(request: Request) -> Dict[str, Any]:
    require_scope(request, "state")
    engine = get_led_engine(request.app.state)
    status = await engine.status()
    devices = status.get("devices") or []
    registry = status.get("registry") or {}
    engine_status = status.get("engine") or {}
    physical_boards = (
        registry.get("discovery")
        or engine_status.get("discovered_devices")
        or []
    )
    return {
        "devices": devices,
        "runtime_devices": devices,
        "count": len(devices),
        "physical_boards": physical_boards,
        "physical_board_count": registry.get("physical_board_count") or len(physical_boards),
        "physical_board_count_source": registry.get("physical_board_count_source"),
        "logical_device_count": registry.get("logical_device_count"),
        "simulation_mode": registry.get("simulation_mode"),
        "engine_mode": engine_status.get("mode"),
        "message": (
            "Physical LED-Wiz detected, but no Arcade Assistant runtime output device is bound."
            if physical_boards and not devices
            else registry.get("message")
        ),
    }


@router.get("/status")
async def get_led_status(request: Request) -> Dict[str, Any]:
    require_scope(request, "state")
    try:
        engine = get_led_engine(request.app.state)
        status = await engine.status()
    except Exception as exc:  # pragma: no cover - defensive
        logger.error("Failed to load LED status: %s", exc)
        status = {
            "devices": [],
            "registry": {
                "simulation_mode": True,
                "message": "LED engine unavailable; running in simulation mode",
                "physical_count": 0,
                "all_devices": [],
                "discovery": [],
                "last_refresh": None,
            },
            "engine": {
                "running": False,
                "mode": "unknown",
                "connected_devices": [],
                "last_error": str(exc),
                "simulation_mode": True,
                "tick_ms": None,
                "discovered_devices": [],
                "last_refresh": None,
            },
            "log": [],
            "events": [],
            "brightness": 0,
            "active_pattern": None,
        }
    status["timestamp"] = datetime.now().isoformat()
    # The legacy direct HID engine may be simulated while commercial
    # LEDBlinky is the configured physical authority. Expose both truths so
    # the panel does not call a real three-board cabinet "simulation mode."
    status["commercial_ledblinky"] = BlinkyService.get_status()
    try:
        boards = await LEDDeviceDoctorService(Path(request.app.state.drive_root)).detect_boards()
    except Exception as exc:  # pragma: no cover - defensive hardware probe
        logger.warning("LED-Wiz status probe failed: %s", exc)
        boards = []
    if boards:
        registry = status.setdefault("registry", {})
        registry["physical_board_count"] = len(boards)
        registry["physical_board_count_source"] = "windows_hid"
        registry["discovery"] = [board.as_dict() for board in boards]
        if status["commercial_ledblinky"].get("available"):
            registry["simulation_mode"] = False
            registry["message"] = (
                f"Commercial LEDBlinky ready with {len(boards)} physical LED-Wiz board(s)"
            )
    # Expose HID library availability for clone validation (Golden Drive requirement)
    try:
        import hid
        status["hidapi_available"] = hid is not None
    except ImportError:
        status["hidapi_available"] = False
    if status.get("registry", {}).get("simulation_mode"):
        status.setdefault("message", "Simulation mode - no LED hardware detected")
    return status


@router.get("/device-doctor/status")
async def get_led_device_doctor_status(request: Request) -> Dict[str, Any]:
    """Return read-only LED-Wiz and commercial LEDBlinky detection status."""
    require_scope(request, "state")
    service = LEDDeviceDoctorService(Path(request.app.state.drive_root))
    return await service.status()


@router.post("/device-doctor/repair")
async def repair_led_device_doctor(request: Request) -> Dict[str, Any]:
    """Run the user-requested LED-Wiz to LEDBlinky one-click repair."""
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.device_doctor.repair")
    service = LEDDeviceDoctorService(Path(request.app.state.drive_root))
    try:
        return await service.repair()
    except LEDDeviceDoctorError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "error": exc.code,
                "message": exc.message,
            },
        ) from exc


@router.get("/appliance-readiness")
async def get_led_appliance_readiness(request: Request) -> Dict[str, Any]:
    """Return a read-only appliance readiness summary for Blinky AI context."""
    require_scope(request, "state")
    return await _led_appliance_readiness_payload(request)


@router.post("/diagnostics/channel-test")
async def run_led_channel_test(request: Request, payload: LEDChannelTestPayload) -> Dict[str, Any]:
    require_scope(request, "state")
    engine = get_led_engine(request.app.state)
    try:
        return await engine.channel_test(payload.device_id, payload.channel, payload.duration_ms or 300)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=500,
            detail={
                "error": "channel_test_failed",
                "message": str(exc),
            },
        )


@router.post("/diagnostics/roll-call")
async def run_led_roll_call(request: Request, payload: LEDRollCallPayload) -> Dict[str, Any]:
    """Pulse LEDBlinky outputs in order as a standalone diagnostic."""
    require_scope(request, "state")
    manager = BlinkyProcessManager.get_instance()
    if not manager.is_available:
        raise HTTPException(
            status_code=503,
            detail=f"LEDBlinky.exe not found at {manager.executable_path}",
        )

    events: List[Dict[str, Any]] = []
    for channel in range(1, payload.max_channels + 1):
        result = await BlinkyService.flash_port(
            port=channel,
            intensity=payload.intensity,
            duration_ms=payload.dwell_ms,
        )
        events.append(
            {
                "channel": channel,
                "success": bool(result.get("success")),
                "message": result.get("message"),
            }
        )
        await asyncio.sleep(0.05)

    await BlinkyService.all_off()
    return {
        "status": "complete",
        "channels_tested": payload.max_channels,
        "dwell_ms": payload.dwell_ms,
        "intensity": payload.intensity,
        "executable_path": str(manager.executable_path),
        "events": events,
    }


@router.post("/diagnostics/proof/pulse")
async def pulse_led_diagnostic_proof(
    request: Request,
    payload: LEDDiagnosticProofPulsePayload,
) -> Dict[str, Any]:
    """Pulse one mapped LED and ask the operator for visual proof."""
    require_scope(request, "state")
    service = _diagnostic_proof_service_from_request(request)
    return await service.pulse(
        payload.logical_button,
        duration_ms=payload.duration_ms,
        intensity=payload.intensity,
    )


@router.post("/diagnostics/proof/result")
async def record_led_diagnostic_proof_result(
    request: Request,
    payload: LEDDiagnosticProofResultPayload,
) -> Dict[str, Any]:
    """Record one hands-free operator observation for a proof pulse."""
    require_scope(request, "state")
    service = _diagnostic_proof_service_from_request(request)
    return service.record_result(
        proof_id=payload.proof_id,
        logical_button=payload.logical_button,
        observed_result=payload.observed_result,
        expected_label=payload.expected_label,
        device_id=payload.device_id,
        channel=payload.channel,
        command_success=payload.command_success,
        observed_label=payload.observed_label,
        spoken_phrase=payload.spoken_phrase,
        note=payload.note,
    )


@router.get("/diagnostics/proof/history")
async def get_led_diagnostic_proof_history(
    request: Request,
    logical_button: Optional[str] = None,
    limit: int = Query(default=10, ge=1, le=100),
) -> Dict[str, Any]:
    """Return recent LED proof observations for Blinky diagnosis context."""
    require_scope(request, "state")
    service = _diagnostic_proof_service_from_request(request)
    return service.history(logical_button=logical_button, limit=limit)


@router.get("/engine-health")
async def get_led_engine_health(request: Request) -> Dict[str, Any]:
    require_scope(request, "state")
    engine = get_led_engine(request.app.state)
    snapshot = await engine.health_snapshot()
    registry = _ws_registry(request.app.state)
    clients = registry.get("clients", {})
    snapshot["ws_clients"] = list(clients.values())
    snapshot["ws_client_count"] = len(clients)
    discovered = snapshot.get("discovered_devices") or []
    snapshot["physical_boards"] = discovered
    snapshot["physical_validation_status"] = (
        "physical_output_unproven"
        if discovered
        else "physical_board_not_detected"
    )
    processes = find_ledblinky_processes()
    snapshot["commercial_process"] = {
        "running": bool(processes),
        "processes": processes,
    }
    return snapshot


@router.get("/ownership-status")
async def get_led_ownership_status(request: Request) -> Dict[str, Any]:
    """Return best-effort LED ownership diagnostics without changing LED state."""
    warnings: List[str] = []

    custom_engine: Dict[str, Any] = {
        "available": bool(getattr(request.app.state, "drive_root", None)),
        "running": None,
        "mode": "unknown",
        "queue_depth": None,
        "active_pattern": None,
        "last_activity_at": None,
    }
    try:
        engine = getattr(request.app.state, "_led_engine_instance", None)
        if engine is None:
            warnings.append("Custom LED engine has not been initialized in this process yet.")
        else:
            snapshot = await engine.health_snapshot()
            events = snapshot.get("events") if isinstance(snapshot.get("events"), list) else []
            last_event = events[-1] if events else None
            custom_engine.update(
                {
                    "available": True,
                    "running": snapshot.get("running"),
                    "mode": (
                        "simulation"
                        if snapshot.get("simulation_mode") is True
                        else "hardware"
                        if snapshot.get("simulation_mode") is False
                        else "unknown"
                    ),
                    "queue_depth": snapshot.get("queue_depth"),
                    "active_pattern": snapshot.get("active_pattern"),
                    "last_activity_at": last_event.get("timestamp") if isinstance(last_event, dict) else None,
                }
            )
    except Exception as exc:
        custom_engine["available"] = False
        warnings.append(f"Custom LED engine status unavailable: {exc}")

    commercial_blinky: Dict[str, Any] = {
        "available": False,
        "is_running": None,
        "managed_is_running": None,
        "process_running": None,
        "processes": [],
        "current_game": None,
        "pending_selection": None,
        "last_command": None,
        "last_command_at": None,
        "executable_path": None,
    }
    try:
        exe_path = Paths.Tools.LEDBlinky.executable()
        processes = find_ledblinky_processes()
        commercial_blinky["available"] = exe_path.exists()
        commercial_blinky["executable_path"] = str(exe_path)
        commercial_blinky["process_running"] = bool(processes)
        commercial_blinky["processes"] = processes
        manager = BlinkyProcessManager.get_existing_instance()
        if manager is None:
            warnings.append("Commercial LEDBlinky manager has not been initialized in this process yet.")
            commercial_blinky["is_running"] = bool(processes)
        else:
            status = manager.get_status()
            commercial_blinky.update(
                {
                    "available": status.get("available"),
                    "is_running": status.get("is_running"),
                    "managed_is_running": status.get("managed_is_running"),
                    "process_running": status.get("process_running"),
                    "processes": status.get("processes") or processes,
                    "current_game": status.get("current_game"),
                    "pending_selection": status.get("pending_selection"),
                    "last_command": status.get("last_command"),
                    "last_command_at": status.get("last_command_at"),
                    "executable_path": status.get("executable_path"),
                }
            )
    except Exception as exc:
        warnings.append(f"Commercial LEDBlinky status unavailable: {exc}")

    vendor_tool = _vendor_tool_snapshot()

    arbiter: Dict[str, Any] = {
        "available": False,
        "current_owner": None,
        "stack": [],
        "note": "Panel traffic does not currently route through arbiter",
    }
    try:
        from ..services.led_priority_arbiter import get_led_arbiter

        state = get_led_arbiter().current_state
        stacked = state.get("stacked") or {}
        arbiter.update(
            {
                "available": True,
                "current_owner": None if state.get("priority") == "IDLE" else state.get("priority"),
                "stack": [
                    {"priority": priority, "label": label}
                    for priority, label in stacked.items()
                ],
                "current_animation": state.get("animation"),
                "current_label": state.get("label"),
            }
        )
    except Exception as exc:
        warnings.append(f"Priority arbiter status unavailable: {exc}")

    reasons: List[str] = []
    custom_active = bool(custom_engine.get("active_pattern")) or int(custom_engine.get("queue_depth") or 0) > 0
    blinky_active = bool(
        commercial_blinky.get("is_running")
        or commercial_blinky.get("current_game")
        or commercial_blinky.get("pending_selection")
    )
    vendor_recent = bool(vendor_tool.get("recently_launched"))

    if custom_active:
        reasons.append("Custom LED engine has queued work or an active pattern.")
    if blinky_active:
        reasons.append("Commercial LEDBlinky bridge reports an active/pending game state.")
    if vendor_recent:
        reasons.append("A native LEDBlinky vendor tool was launched recently.")
    if not warnings and not reasons:
        level = "low"
    elif custom_active and (blinky_active or vendor_recent):
        level = "high"
    elif blinky_active or custom_active or vendor_recent:
        level = "medium"
    else:
        level = "unknown"

    return {
        "custom_engine": custom_engine,
        "commercial_blinky": commercial_blinky,
        "vendor_tool": vendor_tool,
        "arbiter": arbiter,
        "conflict_risk": {
            "level": level,
            "reasons": reasons,
        },
        "warnings": warnings,
    }


@router.post("/design/remember-game")
async def remember_led_design_for_game(
    request: Request,
    payload: LEDDesignRememberGamePayload,
) -> Dict[str, Any]:
    """Write the current designer layout and bind it to a LaunchBox game."""
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.design.remember_game")

    game = await _resolve_game_metadata(payload.game_id)
    mapping_service = _service_from_request(request)
    if hasattr(payload.profile, "model_dump"):
        profile_payload = payload.profile.model_dump(exclude={"dry_run"})
    else:  # pragma: no cover - Pydantic v1 compatibility
        profile_payload = payload.profile.dict(exclude={"dry_run"})
    profile_payload["scope"] = "game"
    if not profile_payload.get("game"):
        profile_payload["game"] = game.get("title") or "Unknown"

    metadata = profile_payload.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
    metadata = {
        **metadata,
        "source": metadata.get("source") or "led-blinky-designer",
        "target_game_id": game["id"],
        "target_game_title": game.get("title") or "Unknown",
        "target_platform": game.get("platform") or "Unknown",
    }
    profile_payload["metadata"] = metadata

    preview_result = mapping_service.preview(profile_payload)
    preview = preview_result.response
    if preview["missing_buttons"]:
        raise HTTPException(
            status_code=422,
            detail={"missing_buttons": preview["missing_buttons"]},
        )

    dry_default = getattr(request.app.state, "dry_run_default", True)
    dry_run = payload.profile.dry_run if payload.profile.dry_run is not None else dry_default
    backup_on_write = getattr(request.app.state, "backup_on_write", True)
    write_result = mapping_service.apply(
        profile_payload,
        dry_run=dry_run,
        backup_on_write=backup_on_write,
        preview=preview_result,
    )

    await _log_profile_event(
        request,
        action="remember_game_design_profile",
        status=write_result["status"],
        target_file=write_result["target_file"],
        profile_name=preview["profile_name"],
        scope=preview["scope"],
        total_channels=preview["total_channels"],
        backup_path=write_result["backup_path"],
    )

    record: Optional[Dict[str, Any]] = None
    binding_backup_path: Optional[str] = None
    if not dry_run:
        store = _binding_store_from_request(request)
        record = store.set_binding(
            game_id=game["id"],
            platform=game.get("platform") or "Unknown",
            title=game.get("title") or "Unknown",
            profile_name=preview["profile_name"],
            updated_by=request.headers.get("x-device-id", "unknown"),
        )
        binding_backup_path = record.pop("backup_path", None)
        await _log_binding_event(
            request,
            action="remember_game_design_binding",
            game_id=game["id"],
            payload=record,
            backup_path=binding_backup_path,
        )
        try:
            await _apply_preview_to_engine(request, preview)
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("Failed to apply remembered game design to LED engine: %s", exc)

    status = "preview" if dry_run else "remembered"
    game_title = game.get("title") or "Unknown"
    return {
        "status": status,
        "dry_run": dry_run,
        "game": game,
        "binding": record,
        "profile_name": preview["profile_name"],
        "target_file": write_result["target_file"],
        "profile_status": write_result["status"],
        "profile_backup_path": write_result["backup_path"],
        "binding_backup_path": binding_backup_path,
        "preview": preview,
        "message": (
            f"Previewed LED design for {game_title}."
            if dry_run
            else f"Remembered LED design for {game_title}."
        ),
    }


@router.post("/game-profile/preview")
async def preview_led_game_profile(
    request: Request,
    payload: LEDGameProfileBindingPayload,
) -> Dict[str, Any]:
    """Preview the LED profile that would be bound to a LaunchBox game."""
    game = await _resolve_game_metadata(payload.game_id)
    mapping_service = _service_from_request(request)
    profile_doc = mapping_service.load_profile_document(payload.profile_name)
    preview_result = mapping_service.preview(profile_doc["document"])
    preview = preview_result.response
    return _binding_preview_response(game, payload.profile_name, preview, profile_doc["path"])


@router.post("/game-profile/apply")
async def apply_led_game_profile(
    request: Request,
    payload: LEDGameProfileBindingPayload,
) -> Dict[str, Any]:
    """Bind an LED profile to a LaunchBox game."""
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.game_profile.apply")
    preview_payload = await preview_led_game_profile(request, payload)
    game = preview_payload["game"]
    preview = preview_payload["preview"]

    store = _binding_store_from_request(request)
    record = store.set_binding(
        game_id=game["id"],
        platform=game.get("platform") or "Unknown",
        title=game.get("title") or "Unknown",
        profile_name=payload.profile_name,
        updated_by=request.headers.get("x-device-id", "unknown"),
    )
    backup_path = record.pop("backup_path", None)

    await _log_binding_event(
        request,
        action="bind_game_profile",
        game_id=game["id"],
        payload=record,
        backup_path=backup_path,
    )

    try:
        await _apply_preview_to_engine(request, preview)
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Failed to apply game profile to LED engine: %s", exc)
    return {
        "status": "bound",
        "game": game,
        "binding": record,
        "preview": preview,
        "backup_path": backup_path,
    }


@router.delete("/game-profile")
async def delete_led_game_profile(request: Request, game_id: str) -> Dict[str, Any]:
    """Remove a stored LED profile binding for a LaunchBox game."""
    require_scope(request, "config")
    store = _binding_store_from_request(request)
    backup_path = store.delete_binding(game_id)
    await _log_binding_event(
        request,
        action="unbind_game_profile",
        game_id=game_id,
        payload={"game_id": game_id},
        backup_path=backup_path,
    )
    return {"status": "removed", "game_id": game_id, "backup_path": backup_path}


@router.websocket("/ws")
async def led_control_websocket(websocket: WebSocket):
    """Gateway-managed WebSocket endpoint for real-time LED commands."""
    connection_id = uuid4().hex
    _register_ws_client(websocket.app.state, connection_id, websocket)
    await websocket.accept()
    engine = get_led_engine(websocket.app.state)
    mapping_service = LEDMappingService(websocket.app.state.drive_root, websocket.app.state.manifest)

    async def _send_status() -> None:
        status = await engine.status()
        await websocket.send_json(
            {
                "type": "handshake_response",
                "server": "Arcade Assistant LED Engine",
                "version": "1.0.0",
                "brightness": status.get("brightness"),
                "devices": status.get("devices"),
                "connection_id": connection_id,
            }
        )

    try:
        await _send_status()
        while True:
            payload = await websocket.receive_json()
            try:
                command = parse_ws_message(payload)
            except InvalidLEDMessage as exc:
                await websocket.send_json({"type": "error", "message": str(exc)})
                continue

            action = command["action"]
            if action == "handshake":
                await _send_status()
                continue
            if action == "pattern":
                params = command.get("params") or {}
                if command.get("color"):
                    params.setdefault("color", command["color"])
                await engine.run_pattern(command["pattern"], params)
                await websocket.send_json({"type": "pattern_ack", "pattern": command["pattern"]})
                continue
            if action == "clear":
                await engine.clear_pattern()
                await websocket.send_json({"type": "pattern_ack", "pattern": "clear"})
                continue
            if action == "brightness":
                await engine.update_brightness(int(command["level"]))
                await websocket.send_json({"type": "brightness_ack", "level": int(command["level"])})
                continue
            if action == "led_command":
                assignments = _assignments_for_ws_command(
                    mapping_service,
                    player=command["player"],
                    button=command["button"],
                    color=command.get("color"),
                    state=bool(command.get("state", True)),
                )
                if assignments:
                    await engine.merge_assignments(assignments)
                await websocket.send_json(
                    {
                        "type": "led_command_ack",
                        "player": command["player"],
                        "button": command["button"],
                        "state": command.get("state", True),
                        "updated_channels": len(assignments),
                    }
                )
                continue

            if action == "set_trim":
                value = float(command.get("value", 1.0))
                LEDCalibrationService.update_multiplier(value)
                logger.debug("[WS] Trim Updated: %.2f", value)
                await websocket.send_json({"type": "set_trim_ack", "value": value})
                continue

            await websocket.send_json({"type": "error", "message": f"Unsupported action {action}"})

    except WebSocketDisconnect:
        logger.info("LED WebSocket disconnected")
    finally:
        _remove_ws_client(websocket.app.state, connection_id)


# =============================================================================
# LED Click-to-Map Calibration
# Simple approach: Flash LED channel → User clicks button in GUI → Map recorded
# No encoder reads: LED-Wiz only outputs, and the GUI click supplies the label.
# =============================================================================

# Click-to-map calibration state
_click_to_map_state: Dict[str, Any] = {}


class LEDClickMapPayload(BaseModel):
    """Payload for mapping a GUI button click to the current LED channel."""
    logical_button: str = Field(..., description="Logical button like 'p1.button1'")
    custom_label: Optional[str] = Field(None, description="Optional custom label for misc buttons")


@router.post("/click-to-map/start")
async def start_click_to_map(
    request: Request,
    total_channels: int = 32,
    device_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Start LED Click-to-Map calibration.
    
    Flashes LED channels one-by-one. User clicks the corresponding button in GUI.
    No encoder reads; mapping decisions come from GUI clicks.
    
    Args:
        total_channels: Number of LED channels to calibrate (default 32)
        device_id: LED device ID (auto-detected if not provided)
    """
    require_scope(request, "config")
    global _click_to_map_state
    
    # Auto-detect device ID if not provided
    engine = get_led_engine(request.app.state)
    if device_id is None:
        # Get first available device from registry
        all_devices = engine.registry.all_devices()
        if all_devices:
            device_id = all_devices[0].device_id
            total_channels = getattr(all_devices[0], 'channel_count', 32)
            logger.info("[LED ClickToMap] Auto-detected device: %s with %d channels", device_id, total_channels)
        else:
            raise HTTPException(status_code=404, detail="No LED devices detected. Connect an LED-Wiz and restart.")
    
    # Start calibration session
    sessions = _calibration_sessions(request.app.state)
    token = uuid4().hex
    now = datetime.utcnow()
    sessions[token] = {"token": token, "started_at": now.isoformat()}
    
    _click_to_map_state = {
        "token": token,
        "device_id": device_id,
        "current_channel": 1,
        "total_channels": total_channels,
        "mappings": {},  # {channel_id: logical_button}
        "started_at": now.isoformat(),
    }
    
    # Flash the first channel using engine.channel_test() for direct hardware control
    try:
        await engine.channel_test(device_id=device_id, channel=0, duration_ms=10000)  # Channel 0 = first LED
    except Exception as e:
        logger.warning("[LED ClickToMap] Could not flash channel 1: %s", e)
    
    return {
        "status": "started",
        "token": token,
        "device_id": device_id,
        "current_channel": 1,
        "total_channels": total_channels,
        "message": "Channel 1 is flashing. Click the button in the GUI that lit up.",
    }


@router.get("/click-to-map/status")
async def get_click_to_map_status(request: Request) -> Dict[str, Any]:
    """Get current click-to-map calibration status."""
    require_scope(request, "state")
    
    if not _click_to_map_state:
        return {"status": "not_started"}
    
    current = _click_to_map_state.get("current_channel", 1)
    total = _click_to_map_state.get("total_channels", 32)
    
    if current > total:
        return {
            "status": "complete",
            "mappings": _click_to_map_state.get("mappings", {}),
            "total_mapped": len(_click_to_map_state.get("mappings", {})),
            "message": "All channels calibrated! Click Save to persist.",
        }
    
    return {
        "status": "waiting",
        "current_channel": current,
        "total_channels": total,
        "mappings": _click_to_map_state.get("mappings", {}),
        "message": f"Channel {current} is flashing. Click the button in the GUI that lit up.",
    }


@router.post("/click-to-map/assign")
async def assign_click_to_map(
    request: Request,
    payload: LEDClickMapPayload,
) -> Dict[str, Any]:
    """Assign the current LED channel to a logical button.
    
    Called when user clicks a button in the GUI to map the currently flashing channel.
    """
    require_scope(request, "config")
    global _click_to_map_state
    
    if not _click_to_map_state:
        raise HTTPException(status_code=400, detail="Click-to-map not started")
    
    current_channel = _click_to_map_state.get("current_channel", 1)
    total_channels = _click_to_map_state.get("total_channels", 32)
    device_id = _click_to_map_state.get("device_id", "ledwiz_0")
    
    # Record the mapping
    _click_to_map_state["mappings"][str(current_channel)] = {
        "logical_button": payload.logical_button,
        "custom_label": payload.custom_label,
        "channel": current_channel,
        "device_id": device_id,
    }
    
    # Advance to next channel
    next_channel = current_channel + 1
    _click_to_map_state["current_channel"] = next_channel
    
    if next_channel > total_channels:
        return {
            "status": "complete",
            "assigned": payload.logical_button,
            "channel": current_channel,
            "mappings": _click_to_map_state.get("mappings", {}),
            "message": "All channels calibrated! Click Save to persist.",
        }
    
    # Flash the next channel using direct hardware control
    try:
        engine = get_led_engine(request.app.state)
        await engine.channel_test(device_id=device_id, channel=next_channel - 1, duration_ms=10000)  # 0-indexed
    except Exception as e:
        logger.warning("[LED ClickToMap] Could not flash channel %d: %s", next_channel, e)
    
    return {
        "status": "assigned",
        "assigned": payload.logical_button,
        "channel": current_channel,
        "next_channel": next_channel,
        "total_channels": total_channels,
        "message": f"Mapped! Channel {next_channel} is now flashing.",
    }


@router.post("/click-to-map/skip")
async def skip_click_to_map_channel(request: Request) -> Dict[str, Any]:
    """Skip the current LED channel (no button for this LED)."""
    require_scope(request, "config")
    global _click_to_map_state
    
    if not _click_to_map_state:
        raise HTTPException(status_code=400, detail="Click-to-map not started")
    
    current_channel = _click_to_map_state.get("current_channel", 1)
    total_channels = _click_to_map_state.get("total_channels", 32)
    device_id = _click_to_map_state.get("device_id", "ledwiz_0")
    
    # Advance without recording
    next_channel = current_channel + 1
    _click_to_map_state["current_channel"] = next_channel
    
    if next_channel > total_channels:
        return {
            "status": "complete",
            "skipped": current_channel,
            "mappings": _click_to_map_state.get("mappings", {}),
            "message": "All channels done! Click Save to persist.",
        }
    
    # Flash the next channel using direct hardware control
    try:
        engine = get_led_engine(request.app.state)
        await engine.channel_test(device_id=device_id, channel=next_channel - 1, duration_ms=10000)  # 0-indexed
    except Exception as e:
        logger.warning("[LED ClickToMap] Could not flash channel %d: %s", next_channel, e)
    
    return {
        "status": "skipped",
        "skipped": current_channel,
        "next_channel": next_channel,
        "message": f"Skipped. Channel {next_channel} is now flashing.",
    }


@router.post("/click-to-map/save")
async def save_click_to_map(request: Request) -> Dict[str, Any]:
    """Persist click-to-map calibration to led_channels.json with Backup + Log."""
    require_scope(request, "config")
    global _click_to_map_state
    
    if not _click_to_map_state or not _click_to_map_state.get("mappings"):
        raise HTTPException(status_code=400, detail="No mappings to save")
    
    mappings = _click_to_map_state["mappings"]
    device_id = _click_to_map_state.get("device_id", "ledwiz_0")
    
    # Build channel mapping document
    channel_service = _channel_mapping_service_from_request(request)
    document = channel_service.load_document()
    
    for channel_id, mapping in mappings.items():
        logical_button = mapping.get("logical_button")
        if logical_button:
            document = channel_service.set_mapping(
                logical_button,
                device_id,
                int(channel_id),
                document=document,
            )
    
    # Apply with backup
    result = channel_service.apply(document, dry_run=False, request=request)
    export_result = LEDBlinkyTranslator.translate(drive_root=request.app.state.drive_root)
    validation_result = LEDBlinkyTranslator.validate_xml(drive_root=request.app.state.drive_root)
    
    # Clean up state
    saved_count = len([m for m in mappings.values() if m.get("logical_button")])
    token = _click_to_map_state.get("token")
    _click_to_map_state = {}
    
    # End calibration session
    if token:
        sessions = _calibration_sessions(request.app.state)
        sessions.pop(token, None)
    
    logger.info("[LED ClickToMap] Saved %d LED channel mappings", saved_count)
    
    return {
        "status": "saved",
        "total_mapped": saved_count,
        "target_file": result.get("target_file"),
        "backup_path": result.get("backup_path"),
        "export": export_result,
        "validation": validation_result,
        "message": f"Saved {saved_count} LED channel mappings!",
    }


@router.post("/click-to-map/cancel")
async def cancel_click_to_map(request: Request) -> Dict[str, Any]:
    """Cancel click-to-map calibration without saving."""
    require_scope(request, "config")
    global _click_to_map_state
    
    token = _click_to_map_state.get("token") if _click_to_map_state else None
    mappings_count = len(_click_to_map_state.get("mappings", {})) if _click_to_map_state else 0
    
    # End calibration session
    if token:
        sessions = _calibration_sessions(request.app.state)
        sessions.pop(token, None)
    
    _click_to_map_state = {}
    
    return {
        "status": "cancelled",
        "discarded": mappings_count,
        "message": "Calibration cancelled. No changes saved.",
    }

class LEDLearnWizardIdentifyPayload(BaseModel):
    """Compatibility payload for the older learn-wizard identify route."""

    logical_button: str = Field(..., min_length=2, max_length=64)
    description: str = Field(default="", max_length=120)
    total_channels: Optional[int] = Field(default=None, ge=1, le=256)
    device_id: Optional[str] = Field(default=None, min_length=1, max_length=120)


@router.post("/learn-wizard/start")
async def start_led_learn_wizard(
    request: Request,
    players: int = 2,
    total_channels: int = 32,
    device_id: Optional[str] = None,
    skip_trackball: bool = False,
) -> Dict[str, Any]:
    """Start the legacy learn-wizard route as a UI-only LED output wizard."""
    require_scope(request, "config")
    session = await LEDCalibrationService.start_wizard(
        total_ports=total_channels,
        player_count=players,
        device_id=device_id or "ledwiz_0",
    )
    return {
        "status": "started",
        "token": session.token,
        "players": players,
        "current_channel": session.current_port,
        "total_channels": session.total_ports,
        "prompt": "Output 1 is blinking. Click the matching logical LED control on the screen map.",
        "skip_trackball": skip_trackball,
    }


@router.get("/learn-wizard/status")
async def get_led_learn_wizard_status(request: Request) -> Dict[str, Any]:
    """Return UI-only LED learn wizard status."""
    require_scope(request, "state")
    status = LEDCalibrationService.get_status().dict()
    if not status["is_active"] and status["mapped_count"] == 0 and status["skipped_count"] == 0:
        return {"status": "not_started"}
    return {
        "status": "waiting" if status["is_active"] else "complete",
        "current_channel": status["current_port"],
        "total_channels": status["total_ports"],
        "mapped_count": status["mapped_count"],
        "skipped_count": status["skipped_count"],
        "progress_percent": status["progress_percent"],
        "device_id": status["device_id"],
        "prompt": f"Output {status['current_port']} is blinking. Click the matching logical LED control on the screen map.",
    }


@router.post("/learn-wizard/confirm")
@router.post("/learn-wizard/identify")
async def confirm_led_learn_capture(request: Request, payload: LEDLearnWizardIdentifyPayload) -> Dict[str, Any]:
    """Assign the current blinking output to a UI-selected logical control."""
    require_scope(request, "config")
    try:
        session = await LEDCalibrationService.confirm_mapping(
            logical_id=payload.logical_button,
            description=payload.description,
            request=request,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not session.is_active:
        return {
            "status": "complete",
            "mapped_count": len(session.mappings),
            "message": "All outputs processed. Save/export has completed.",
        }

    return {
        "status": "waiting",
        "mapped": payload.logical_button,
        "current_channel": session.current_port,
        "total_channels": session.total_ports,
        "mapped_count": len(session.mappings),
        "message": f"Mapped. Output {session.current_port} is now blinking.",
    }


@router.post("/learn-wizard/skip")
async def skip_led_learn_control(request: Request) -> Dict[str, Any]:
    """Skip the current blinking output and move to the next output."""
    require_scope(request, "config")
    try:
        session = await LEDCalibrationService.skip_port(request=request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not session.is_active:
        return {
            "status": "complete",
            "skipped_count": len(session.skipped_ports),
            "message": "All outputs processed. Save/export has completed.",
        }

    return {
        "status": "waiting",
        "current_channel": session.current_port,
        "total_channels": session.total_ports,
        "skipped_count": len(session.skipped_ports),
        "message": f"Skipped. Output {session.current_port} is now blinking.",
    }


@router.post("/learn-wizard/save")
async def save_led_learn_wizard(request: Request) -> Dict[str, Any]:
    """Persist the UI-only learn wizard and export the LEDBlinky input map."""
    require_scope(request, "config")
    try:
        result = await LEDCalibrationService.finish(request=request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "status": "saved",
        "total_mapped": result.get("mapped_count", 0),
        "target_file": result.get("target_file"),
        "backup_path": result.get("backup_path"),
        "export": result.get("export"),
        "validation": result.get("validation"),
        "files_touched": result.get("files_touched", []),
        "message": f"Saved {result.get('mapped_count', 0)} LED channel mappings.",
    }


@router.post("/learn-wizard/stop")
async def stop_led_learn_wizard(request: Request) -> Dict[str, Any]:
    """Cancel the LED learn wizard without saving."""
    require_scope(request, "config")
    status = LEDCalibrationService.get_status()
    result = await LEDCalibrationService.cancel()
    return {
        "status": result.get("status", "stopped"),
        "discarded_mappings": status.mapped_count,
        "message": "LED calibration cancelled. No changes saved.",
    }


# =============================================================================
# WebSocket Endpoint - LED Pattern Streaming
# =============================================================================
# PERFORMANCE CONSTRAINT: Do NOT use Pydantic models for frame serialization.
# LED data is high-frequency; raw dict streaming avoids encoder overhead.

@router.websocket("/ws")
async def led_websocket(websocket: WebSocket, rom: Optional[str] = None):
    """WebSocket endpoint for real-time LED pattern streaming.
    
    Streams LED updates as raw dictionaries directly from BlinkyService
    to minimize serialization overhead for high-frequency updates.
    
    Query params:
        rom: ROM name to apply lighting for (optional)
        
    Message types (from client):
        {"type": "apply_pattern", "rom": "sf2"}
        {"type": "test_pattern"}
        {"type": "all_dark"}
        {"type": "ping"}
    """
    await websocket.accept()
    connection_id = str(uuid4())
    
    # Register connection
    registry = _ws_registry(websocket.app.state)
    registry["clients"][connection_id] = {
        "connected_at": datetime.now().isoformat(),
        "rom": rom
    }
    
    logger.info(f"[LED WS] Client connected: {connection_id}")
    
    # Import service here to avoid circular imports
    from ..services.blinky.service import get_service as get_blinky_service
    
    try:
        # Send initial connection confirmation (raw dict)
        await websocket.send_json({
            "type": "connected",
            "connection_id": connection_id,
            "message": "LED WebSocket ready"
        })
        
        # If ROM provided, immediately stream pattern
        if rom:
            service = get_blinky_service()
            async for frame in service.process_game_lights(rom):
                # PERFORMANCE: Send raw dict directly, no Pydantic encoding
                await websocket.send_json(frame)
        
        # Listen for client messages
        while True:
            try:
                data = await websocket.receive_json()
                msg_type = data.get("type", "")
                
                if msg_type == "ping":
                    await websocket.send_json({"type": "pong", "timestamp": datetime.now().isoformat()})
                
                elif msg_type == "apply_pattern":
                    target_rom = data.get("rom")
                    if not target_rom:
                        await websocket.send_json({"type": "error", "message": "ROM required"})
                        continue
                    
                    service = get_blinky_service()
                    async for frame in service.process_game_lights(target_rom):
                        # PERFORMANCE: Raw dict streaming
                        await websocket.send_json(frame)
                
                elif msg_type == "test_pattern":
                    service = get_blinky_service()
                    async for frame in service.apply_test_pattern():
                        await websocket.send_json(frame)
                
                elif msg_type == "all_dark":
                    service = get_blinky_service()
                    await service.apply_all_dark()
                    await websocket.send_json({"type": "all_dark_complete"})
                
                else:
                    await websocket.send_json({"type": "error", "message": f"Unknown type: {msg_type}"})
                    
            except WebSocketDisconnect:
                break
            except Exception as e:
                logger.error(f"[LED WS] Message error: {e}")
                await websocket.send_json({"type": "error", "message": str(e)})
                
    finally:
        # Cleanup connection
        registry["clients"].pop(connection_id, None)
        logger.info(f"[LED WS] Client disconnected: {connection_id}")


# =============================================================================
# BLINKY SERVICE ENDPOINTS (Phase 4.1 - Direct LED Hardware Control)
# =============================================================================
# These endpoints use the BlinkyService class which wraps LEDBlinky.exe CLI
# with deterministic A: drive paths per the Arcade Assistant architecture.

@router.get("/blinky/status")
async def blinky_status(request: Request) -> Dict[str, Any]:
    """Get BlinkyService status and availability."""
    require_scope(request, "state")
    return BlinkyService.get_status()


@router.post("/blinky/flash")
async def blinky_flash(request: Request, payload: BlinkyFlashPayload) -> Dict[str, Any]:
    """
    Flash a single LED port at the given intensity.
    
    This uses LEDBlinky.exe Command 14 (Set Port) via the BlinkyService.
    """
    require_scope(request, "config")
    
    result = await BlinkyService.flash_port(
        port=payload.port,
        intensity=payload.intensity,
        duration_ms=payload.duration_ms
    )
    
    logger.info(f"[Blinky] Flash port={payload.port} intensity={payload.intensity} -> {result.get('success')}")
    return result


@router.post("/blinky/all-off")
async def blinky_all_off(request: Request) -> Dict[str, Any]:
    """Turn all LEDs off using LEDBlinky.exe Command 14."""
    require_scope(request, "config")
    
    result = await BlinkyService.all_off()
    logger.info(f"[Blinky] All off -> {result.get('success')}")
    return result


@router.post("/blinky/test-all")
async def blinky_test_all(request: Request, payload: BlinkyTestAllPayload) -> Dict[str, Any]:
    """
    Test all LED ports by cycling through them sequentially.
    
    Use this to discover which physical LEDs are connected to which ports.
    """
    require_scope(request, "config")
    
    logger.info(f"[Blinky] Testing {payload.port_count} ports with {payload.delay_ms}ms delay")
    result = await BlinkyService.test_all_ports(
        port_count=payload.port_count,
        delay_ms=payload.delay_ms
    )
    return result


@router.post("/blinky/game/{game_name}")
async def blinky_set_game(request: Request, game_name: str) -> Dict[str, Any]:
    """
    Set the active game for LEDBlinky (Command 1).
    
    This triggers LEDBlinky's game-specific lighting profile if configured.
    """
    require_scope(request, "config")
    
    result = await BlinkyService.set_game(game_name)
    logger.info(f"[Blinky] Set game={game_name} -> {result.get('success')}")
    return result


# =============================================================================
# BLINKY BRIDGE - GAME SELECTION (DEBOUNCED) & LIFECYCLE
# =============================================================================
# These endpoints implement the "Blinky Bridge" pattern with throttling
# for UI scrolling events and immediate execution for game launches.


class GameSelectionPayload(BaseModel):
    """Payload for game selection (debounced).
    
    Accepts either LaunchBox plugin format OR custom frontend format:
    - Plugin: { rom, emulator }
    - Custom: { gameId, title, emulator? }
    
    Extra fields are allowed to prevent 400 errors from unexpected data.
    """
    # Allow extra fields to prevent validation failures
    model_config = ConfigDict(extra="allow", populate_by_name=True)
    
    # Primary fields (from plugin)
    rom: Optional[str] = Field(
        default=None,
        max_length=512,
        validation_alias=AliasChoices("rom", "rom_name", "romName", "game_rom"),
    )
    emulator: str = Field(default="MAME", max_length=64)
    
    # Alternative fields (from custom frontend)
    gameId: Optional[str] = Field(
        default=None,
        max_length=256,
        validation_alias=AliasChoices("gameId", "game_id", "id", "launchbox_game_id"),
    )
    title: Optional[str] = Field(default=None, max_length=256)

    @model_validator(mode='after')
    def require_game_identifier(self):
        """Ensure we have at least one game identifier."""
        if not self.rom and not self.gameId:
            raise ValueError("Either 'rom' or 'gameId' is required")
        return self

    def get_rom(self) -> str:
        """Return rom, falling back to gameId if rom not set."""
        return self.rom or self.gameId or ""


_LAUNCHBOX_GUID_RE = re.compile(
    r"^\{?[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\}?$"
)


def _clean_blinky_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip().strip('"').strip("'").strip()


def _looks_like_launchbox_guid(value: Any) -> bool:
    return bool(_LAUNCHBOX_GUID_RE.fullmatch(_clean_blinky_text(value)))


def _rom_alias_from_value(value: Any) -> str:
    text = _clean_blinky_text(value)
    if not text:
        return ""
    try:
        path = PureWindowsPath(text.replace("/", "\\"))
        return (path.stem if path.suffix else path.name).strip() or text
    except Exception:
        return text


def _normalize_blinky_emulator(value: Any, platform: Any = None) -> str:
    platform_text = _clean_blinky_text(platform)
    emulator_text = _clean_blinky_text(value)
    platform_lower = platform_text.lower()
    if "mame" in platform_lower or platform_lower in {"arcade", "arcade mame"}:
        return "MAME"
    if emulator_text:
        if "mame" in emulator_text.lower():
            return "MAME"
        return emulator_text
    return platform_text or "MAME"


def _rom_alias_from_game(game: Any) -> str:
    for attr in ("rom_path", "application_path"):
        rom = _rom_alias_from_value(getattr(game, attr, None))
        if rom:
            return rom
    return ""


async def _resolve_blinky_game_payload(payload: GameSelectionPayload) -> Dict[str, Any]:
    """Resolve LaunchBox ids/paths into the ROM alias LEDBlinky expects."""
    raw_rom = _rom_alias_from_value(payload.rom)
    game_id = _clean_blinky_text(payload.gameId)
    if not game_id and _looks_like_launchbox_guid(raw_rom):
        game_id = raw_rom

    if game_id:
        try:
            game = await run_in_threadpool(parser.get_game_by_id, game_id)
        except Exception as exc:
            logger.warning("[Blinky] LaunchBox game lookup failed for %s: %s", game_id, exc)
            game = None
        if game is not None:
            resolved_rom = _rom_alias_from_game(game)
            if resolved_rom:
                return {
                    "rom": resolved_rom,
                    "emulator": _normalize_blinky_emulator(payload.emulator, getattr(game, "platform", None)),
                    "source": "launchbox_game_id",
                    "game_id": game_id,
                    "title": getattr(game, "title", None),
                    "platform": getattr(game, "platform", None),
                }

    if raw_rom and not _looks_like_launchbox_guid(raw_rom):
        return {
            "rom": raw_rom,
            "emulator": _normalize_blinky_emulator(payload.emulator),
            "source": "payload_rom",
            "game_id": game_id or None,
            "title": payload.title,
        }

    fallback_title = _rom_alias_from_value(payload.title)
    if fallback_title:
        return {
            "rom": fallback_title,
            "emulator": _normalize_blinky_emulator(payload.emulator),
            "source": "title_fallback",
            "game_id": game_id or None,
            "title": payload.title,
            "warning": "LaunchBox ROM alias could not be resolved; title fallback was used.",
        }

    raise HTTPException(
        status_code=422,
        detail="Blinky game payload did not include a resolvable ROM alias or LaunchBox game id.",
    )


class AnimationPayload(BaseModel):
    """Payload for playing an animation."""
    animation: str = Field(..., min_length=1, max_length=128)
    single_loop: bool = Field(default=False)


@router.post("/blinky/system-start")
async def blinky_system_start(request: Request) -> Dict[str, Any]:
    """
    Signal that Arcade Assistant has started.
    Activates LEDBlinky's frontend mode (Command 1).
    """
    require_scope(request, "config")
    manager = BlinkyProcessManager.get_instance()
    return await manager.system_start()


@router.post("/blinky/system-quit")
async def blinky_system_quit(request: Request) -> Dict[str, Any]:
    """
    Signal that Arcade Assistant is shutting down.
    Triggers LEDBlinky's quit sequence (Command 2).
    """
    require_scope(request, "config")
    manager = BlinkyProcessManager.get_instance()
    return await manager.system_quit()


@router.post("/blinky/game-selected")
async def blinky_game_selected(request: Request, payload: GameSelectionPayload) -> Dict[str, Any]:
    """
    Game selection event - DEBOUNCED (250ms).
    
    Called when user scrolls/hovers over a game in the UI.
    This is throttled to avoid spawning a process for every scroll tick.
    Only fires the CLI command after the user stops scrolling.
    """
    require_scope(request, "config")
    manager = BlinkyProcessManager.get_instance()
    resolved = await _resolve_blinky_game_payload(payload)
    rom = resolved["rom"]
    emulator = resolved["emulator"]
    result = await manager.game_selected(rom, emulator)
    logger.debug(
        "[Blinky] Game selected: %s (%s) source=%s game_id=%s -> debouncing",
        rom,
        emulator,
        resolved.get("source"),
        resolved.get("game_id"),
    )
    return {**result, "resolution": resolved}


@router.post("/blinky/game-launch")
async def blinky_game_launch(request: Request, payload: GameSelectionPayload) -> Dict[str, Any]:
    """
    Game launch event - IMMEDIATE (no debounce).
    
    Called when a game is actually being launched.
    Triggers full LEDBlinky game start with lighting, speech, and animations.
    """
    require_scope(request, "config")
    manager = BlinkyProcessManager.get_instance()
    resolved = await _resolve_blinky_game_payload(payload)
    rom = resolved["rom"]
    emulator = resolved["emulator"]
    result = await manager.game_launch(rom, emulator)
    logger.info(
        "[Blinky] Game launch: %s (%s) source=%s game_id=%s -> %s",
        rom,
        emulator,
        resolved.get("source"),
        resolved.get("game_id"),
        result.get("success"),
    )
    return {**result, "resolution": resolved}


@router.post("/blinky/game-stop")
async def blinky_game_stop(request: Request) -> Dict[str, Any]:
    """
    Game stop event (Command 4).
    Called when returning from a game to the frontend.
    """
    require_scope(request, "config")
    manager = BlinkyProcessManager.get_instance()
    return await manager.game_stop()


@router.post("/blinky/animation/play")
async def blinky_animation_play(request: Request, payload: AnimationPayload) -> Dict[str, Any]:
    """
    Play an LED animation (.lwax file).
    """
    require_scope(request, "config")
    manager = BlinkyProcessManager.get_instance()
    return await manager.play_animation(payload.animation, payload.single_loop)


@router.post("/blinky/animation/stop")
async def blinky_animation_stop(request: Request) -> Dict[str, Any]:
    """
    Stop the current animation (Command 11).
    """
    require_scope(request, "config")
    manager = BlinkyProcessManager.get_instance()
    return await manager.stop_animation()


@router.post("/blinky/effects/stop")
async def blinky_effects_stop(request: Request) -> Dict[str, Any]:
    """
    Stop the visible effect and guarantee an all-off command is sent.
    """
    require_scope(request, "config")
    manager = BlinkyProcessManager.get_instance()
    result = await manager.stop_effects()
    logger.info(
        "[Blinky] Stop effects -> success=%s warning=%s",
        result.get("success"),
        bool(result.get("warning")),
    )
    return result


@router.get("/blinky/manager-status")
async def blinky_manager_status(request: Request) -> Dict[str, Any]:
    """
    Get the Blinky Process Manager status including debounce state.
    """
    require_scope(request, "state")
    manager = BlinkyProcessManager.get_instance()
    return manager.get_status()


# =============================================================================
# LED MAPPING TRANSLATOR (Phase 2 - JSON to LEDBlinky XML)
# =============================================================================
# These endpoints export readable led_channels.json into LEDBlinky's
# LEDBlinkyInputMap.xml format.

from ..services.led_blinky_translator import LEDBlinkyTranslator


@router.post("/blinky/translate")
async def blinky_translate_mapping(request: Request) -> Dict[str, Any]:
    """
    Translate our JSON mapping to LEDBlinkyInputMap.xml.
    
    Call this after completing the calibration wizard to sync
    our mapping with LEDBlinky's expected format.
    
    This enables the hybrid approach:
    - Our wizard creates physical-to-logical mapping
    - LEDBlinky's engine handles game-aware lighting
    """
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.blinky_export.sync")
    
    result = LEDBlinkyTranslator.translate(drive_root=request.app.state.drive_root)
    
    if result.get("success"):
        logger.info(f"[Translator] Successfully translated {result.get('mappings_count')} mappings")
    else:
        logger.error(f"[Translator] Translation failed: {result.get('error')}")
    
    return result


@router.get("/blinky/translator-status")
async def blinky_translator_status(request: Request) -> Dict[str, Any]:
    """
    Get the translator status including JSON and XML file states.
    """
    require_scope(request, "state")
    return LEDBlinkyTranslator.get_status(drive_root=request.app.state.drive_root)


@router.get("/blinky/validate-xml")
async def blinky_validate_xml(request: Request) -> Dict[str, Any]:
    """
    Validate the generated LEDBlinkyInputMap.xml file.
    """
    require_scope(request, "state")
    return LEDBlinkyTranslator.validate_xml(drive_root=request.app.state.drive_root)


# =============================================================================
# NATIVE TOOL LAUNCHERS
# =============================================================================
# These endpoints launch LEDBlinky's native configuration tools.
# We use the vendor tools instead of custom XML generation to avoid
# corrupting the lighting configuration ("Ghost Map" prevention).

import subprocess

@router.post("/blinky/tools/input-map")
async def blinky_launch_input_map(request: Request) -> Dict[str, Any]:
    """
    Launch GenLEDBlinkyInputMap.exe - the native input mapping tool.
    
    This creates/updates LEDBlinkyInputMap.xml which maps physical
    ports to logical button names. Uses vendor tool for safety.
    """
    require_scope(request, "config")
    
    ledblinky_dir = Paths.Tools.LEDBlinky.root()
    exe_path = ledblinky_dir / "GenLEDBlinkyInputMap.exe"
    cwd = ledblinky_dir
    
    if not exe_path.exists():
        return {
            "success": False,
            "error": f"GenLEDBlinkyInputMap.exe not found at {exe_path}"
        }
    
    try:
        # Use Popen so it opens on server desktop without blocking API
        subprocess.Popen(
            [str(exe_path)],
            cwd=str(cwd),
            creationflags=subprocess.CREATE_NEW_CONSOLE
        )
        _record_vendor_tool_launch("GenLEDBlinkyInputMap.exe")
        logger.info(f"[Blinky] Launched GenLEDBlinkyInputMap.exe")
        return {
            "success": True,
            "message": "Input mapping tool opened on server desktop",
            "tool": "GenLEDBlinkyInputMap.exe"
        }
    except Exception as e:
        logger.error(f"[Blinky] Failed to launch GenLEDBlinkyInputMap.exe: {e}")
        return {
            "success": False,
            "error": str(e)
        }


@router.post("/blinky/tools/config-wizard")
async def blinky_launch_config_wizard(request: Request) -> Dict[str, Any]:
    """
    Launch LEDBlinkyConfigWizard.exe - the main configuration tool.
    
    Configures LED controllers, colors, game options, etc.
    """
    require_scope(request, "config")
    
    ledblinky_dir = Paths.Tools.LEDBlinky.root()
    exe_path = ledblinky_dir / "LEDBlinkyConfigWizard.exe"
    cwd = ledblinky_dir
    
    if not exe_path.exists():
        return {
            "success": False,
            "error": f"LEDBlinkyConfigWizard.exe not found at {exe_path}"
        }
    
    try:
        subprocess.Popen(
            [str(exe_path)],
            cwd=str(cwd),
            creationflags=subprocess.CREATE_NEW_CONSOLE
        )
        _record_vendor_tool_launch("LEDBlinkyConfigWizard.exe")
        logger.info(f"[Blinky] Launched LEDBlinkyConfigWizard.exe")
        return {
            "success": True,
            "message": "Configuration wizard opened on server desktop",
            "tool": "LEDBlinkyConfigWizard.exe"
        }
    except Exception as e:
        logger.error(f"[Blinky] Failed to launch LEDBlinkyConfigWizard.exe: {e}")
        return {
            "success": False,
            "error": str(e)
        }


@router.post("/blinky/tools/output-test")
async def blinky_launch_output_test(request: Request) -> Dict[str, Any]:
    """
    Launch LEDBlinkyOutputTest.exe - the hardware diagnostic tool.
    
    Tests LED controllers and verifies port connectivity.
    """
    require_scope(request, "config")
    
    ledblinky_dir = Paths.Tools.LEDBlinky.root()
    exe_path = ledblinky_dir / "LEDBlinkyOutputTest.exe"
    cwd = ledblinky_dir
    
    if not exe_path.exists():
        return {
            "success": False,
            "error": f"LEDBlinkyOutputTest.exe not found at {exe_path}"
        }
    
    try:
        subprocess.Popen(
            [str(exe_path)],
            cwd=str(cwd),
            creationflags=subprocess.CREATE_NEW_CONSOLE
        )
        _record_vendor_tool_launch("LEDBlinkyOutputTest.exe")
        logger.info(f"[Blinky] Launched LEDBlinkyOutputTest.exe")
        return {
            "success": True,
            "message": "Output test tool opened on server desktop",
            "tool": "LEDBlinkyOutputTest.exe"
        }
    except Exception as e:
        logger.error(f"[Blinky] Failed to launch LEDBlinkyOutputTest.exe: {e}")
        return {
            "success": False,
            "error": str(e)
        }


# =============================================================================
# LED ORIENTATION WIZARD / LEARN MODE
# =============================================================================
# Output-first flow: blink LED output N, operator clicks the matching logical
# control on the screen map, then export the readable source JSON to LEDBlinky.

class WizardStartPayload(BaseModel):
    """Payload for starting calibration wizard."""
    total_ports: int = Field(default=96, ge=1, le=256)
    player_count: int = Field(default=4, ge=2, le=4)
    device_id: str = Field(default="ledwiz_0", min_length=1, max_length=120)
    auto_detect: bool = False


class WizardConfirmPayload(BaseModel):
    """Payload for confirming a button mapping."""
    logical_id: str = Field(..., min_length=2, max_length=64, description="e.g., p1.button1, p2.start")
    description: str = Field(default="", max_length=120)


def _rgb_output_count_for_players(player_count: int) -> int:
    """Return RGB outputs for player controls, top-panel controls, and trackball."""
    players = max(2, min(int(player_count), 4))
    logical_controls = sum(10 if player <= 2 else 6 for player in range(1, players + 1))
    top_panel_controls = 4
    return ((logical_controls + top_panel_controls) * 3) + 3  # one cabinet trackball with red/green/blue outputs


@router.get("/calibrate/wizard/status")
async def calibrate_wizard_status(request: Request) -> Dict[str, Any]:
    """Get current calibration wizard status."""
    require_scope(request, "state")
    return LEDCalibrationService.get_status().dict()


@router.post("/calibrate/wizard/start")
async def calibrate_wizard_start(request: Request, payload: WizardStartPayload) -> Dict[str, Any]:
    """
    Start a new output-first LED calibration wizard session.
    
    This resets any existing session and begins blinking port 1.
    """
    require_scope(request, "config")

    device_ids: Optional[List[str]] = None
    cabinet_output_count = _rgb_output_count_for_players(payload.player_count)
    total_ports = min(payload.total_ports, cabinet_output_count)
    detected_boards: List[Dict[str, Any]] = []
    if payload.auto_detect:
        doctor = LEDDeviceDoctorService(Path(request.app.state.drive_root))
        boards = await doctor.detect_boards()
        detected_boards = [board.as_dict() for board in boards]
        if not boards:
            raise HTTPException(
                status_code=409,
                detail="No physical LED-Wiz boards were detected. Calibration was not started.",
            )
        device_ids = [f"ledwiz_{max(0, board.unit - 1)}" for board in boards]
        total_ports = min(len(device_ids) * 32, cabinet_output_count)

    session = await LEDCalibrationService.start_wizard(
        total_ports=total_ports,
        player_count=payload.player_count,
        device_id=payload.device_id,
        device_ids=device_ids,
        ports_per_device=32,
    )

    status = LEDCalibrationService.get_status()
    logger.info(
        "[Calibration] Wizard started: %s ports, %s players, %s boards",
        total_ports,
        payload.player_count,
        len(device_ids or [payload.device_id]),
    )

    return {
        "status": "started",
        "token": session.token,
        "current_port": session.current_port,
        "total_ports": session.total_ports,
        "player_count": session.player_count,
        "device_id": session.device_id,
        "device_ids": session.device_ids or [session.device_id],
        "detected_boards": detected_boards,
        "current_device_id": status.current_device_id,
        "current_local_port": status.current_local_port,
        "current_board_index": status.current_board_index,
        "board_count": status.board_count,
        "prompt": (
            f"Output 1 is blinking on LED-Wiz board {status.current_board_index}, "
            f"port {status.current_local_port}. Click the matching GUI control to record its red channel."
        ),
    }


@router.post("/calibrate/wizard/confirm")
async def calibrate_wizard_confirm(request: Request, payload: WizardConfirmPayload) -> Dict[str, Any]:
    """
    Confirm which UI-selected logical control corresponds to the blinking output.
    
    The user clicked a button in the GUI - record the mapping and advance.
    """
    require_scope(request, "config")
    
    try:
        confirmed_port = LEDCalibrationService.get_status().current_port
        session = await LEDCalibrationService.confirm_mapping(
            logical_id=payload.logical_id,
            description=payload.description,
            request=request,
        )
        
        status = LEDCalibrationService.get_status()
        confirmed_entry = session.mappings.get(str(confirmed_port))
        return {
            "status": "confirmed" if session.is_active else "complete",
            "mapped": payload.logical_id,
            "color_component": confirmed_entry.color_component if confirmed_entry else None,
            "current_port": session.current_port,
            "mapped_count": len(session.mappings),
            "is_active": session.is_active,
            "current_device_id": status.current_device_id,
            "current_local_port": status.current_local_port,
            "current_board_index": status.current_board_index,
            "board_count": status.board_count,
            "duplicate_reassignments": list(session.duplicate_reassignments),
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/calibrate/wizard/skip")
async def calibrate_wizard_skip(request: Request) -> Dict[str, Any]:
    """
    Skip the current port (no LED visible or broken).
    """
    require_scope(request, "config")
    
    try:
        session = await LEDCalibrationService.skip_port(request=request)
        status = LEDCalibrationService.get_status()

        return {
            "status": "skipped" if session.is_active else "complete",
            "current_port": session.current_port,
            "skipped_count": len(session.skipped_ports),
            "is_active": session.is_active,
            "current_device_id": status.current_device_id,
            "current_local_port": status.current_local_port,
            "current_board_index": status.current_board_index,
            "board_count": status.board_count,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/calibrate/wizard/preview")
async def calibrate_wizard_preview(request: Request) -> Dict[str, Any]:
    """Preview the exact led_channels.json diff before finishing the wizard."""
    require_scope(request, "config")
    return await LEDCalibrationService.preview(request=request)


@router.post("/calibrate/wizard/finish")
async def calibrate_wizard_finish(request: Request) -> Dict[str, Any]:
    """
    Finish the calibration wizard, write led_channels.json, export XML, and validate.
    """
    require_scope(request, "config")
    
    try:
        result = await LEDCalibrationService.finish(request=request)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    logger.info(f"[Calibration] Wizard finished: {result}")
    return result


@router.post("/calibrate/wizard/cancel")
async def calibrate_wizard_cancel(request: Request) -> Dict[str, Any]:
    """
    Cancel the current calibration session without saving.
    """
    require_scope(request, "config")
    
    result = await LEDCalibrationService.cancel()
    logger.info("[Calibration] Wizard cancelled")
    return result

