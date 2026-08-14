"""LED profile preview/apply endpoints backed by Controller Chucks mappings."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import os
import re
import secrets
from contextlib import ExitStack, asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path, PureWindowsPath
from typing import Any, Dict, List, Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator, model_validator

from ..constants.paths import Paths
from ..services.blinky_service import BlinkyProcessManager, BlinkyService
from ..services.cabinet_bindings import (
    CabinetBindingError,
    CabinetBindingStore,
    MARRY_SEQUENCE,
    marry_sequence_for_player_mode,
)
from ..services.chuck_cabinet_snapshot import build_chuck_cabinet_snapshot
from ..services.blinky_constitution import (
    BlinkyCapabilityFault,
    reject_voice_write as reject_blinky_voice_write,
)
from ..services.launchbox_parser import parser
from ..services.led_calibration_service import LEDCalibrationService
from ..services.led_calibration_proof import LEDCalibrationProofService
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
from ..services.chuck.input_proof import load_accepted_input_proof
from ..services.usb_detector import detect_arcade_boards
from ..services.led_lighting_assignments import (
    LEDLightingAssignmentError,
    LEDLightingAssignmentService,
)
from ..services.led_commercial_preferences import (
    CommercialPreferenceCoordinator,
    CommercialPreferenceError,
)
from ..services.led_vendor_control_groups import LEDVendorControlGroupError
from ..services.led_mapping_service import LEDMappingService
from ..services.led_mutation_lock import (
    LEDMutationLockError,
    acquire_led_mutation_lease,
    led_mutation_scope,
)
from ..services.led_native_integration import LEDNativeIntegrationService
from ..services.launchbox_emulator_resolver import LaunchBoxEmulatorResolver
from ..services.natural_fit import NaturalFitService
from ..services.policies import require_scope
from ..services.supabase_client import send_telemetry as sb_send_telemetry

router = APIRouter()
logger = logging.getLogger(__name__)

WS_REGISTRY_ATTR = "_led_ws_registry"
_marry_state: Dict[str, Any] = {}
_marry_latest_event: Optional[Dict[str, Any]] = None
_marry_event_handler = None
_marry_event_loop = None
_marry_event_queue = None
_marry_worker_task = None
_marry_input_service = None
_marry_input_claimed = False
_marry_lifecycle_lock = asyncio.Lock()

MARRY_INPUT_OWNER = "led-cabinet-marry"
MARRY_CUE_LOCK_WAIT_SECONDS = 2.0
MARRY_CUE_ON_SECONDS = 0.2
MARRY_CUE_OFF_SECONDS = 0.12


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
    preview_id: Optional[str] = Field(default=None, min_length=1, max_length=128)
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
    preview_id: Optional[str] = None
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
    preview_id: Optional[str] = Field(default=None, min_length=1, max_length=128)
    dry_run: Optional[bool] = Field(
        default=None,
        description="Override dry-run default for channel writes",
    )


class LEDChannelPreviewResponse(BaseModel):
    preview_id: Optional[str] = None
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
    user_profile_id: Optional[str] = None
    user_profile_name: Optional[str] = None
    preview_id: Optional[str] = None
    confirmed: bool = False


class LEDDesignRememberGamePayload(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    game_id: str = Field(
        ...,
        min_length=1,
        validation_alias=AliasChoices("game_id", "gameId"),
    )
    profile: LEDProfileApplyRequest
    user_profile_id: Optional[str] = None
    user_profile_name: Optional[str] = None
    preview_id: Optional[str] = None
    confirmed: bool = False


class LEDPlatformSchemePayload(BaseModel):
    platform: str = Field(..., min_length=1, max_length=160)
    profile_name: Optional[str] = Field(default=None, max_length=120)
    user_profile_id: Optional[str] = None
    user_profile_name: Optional[str] = None
    operation: str = Field(default="apply", pattern="^(apply|remove)$")
    preview_id: Optional[str] = None
    confirmed: bool = False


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
    max_channels: int = Field(default=32, ge=1, le=256)
    dwell_ms: int = Field(default=250, ge=50, le=3000)
    intensity: int = Field(default=48, ge=0, le=48)


class LEDCalibrationProofConfirmPayload(BaseModel):
    observed_visible_output: bool
    operator_note: str = Field(default="", max_length=500)


class LEDDiagnosticProofPulsePayload(BaseModel):
    logical_button: str = Field(..., min_length=2, max_length=64)
    duration_ms: int = Field(default=700, ge=50, le=5000)
    intensity: int = Field(default=48, ge=0, le=48)


class LEDDiagnosticProofResultPayload(BaseModel):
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


class LEDMarryStartPayload(BaseModel):
    cabinet_id: Optional[str] = Field(default=None, max_length=160)
    targeted_repair: bool = False


class LEDMarryFinishPayload(BaseModel):
    confirm: bool


class LEDSharedLegendApplyPayload(BaseModel):
    preview_id: str = Field(..., min_length=64, max_length=64)
    confirmed: bool = False


class BlinkyCommercialPreviewPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(..., min_length=1, max_length=200)
    proposal: Dict[str, Any]


class BlinkyCommercialApplyPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preview_id: str = Field(..., min_length=1, max_length=200)
    preview_token: str = Field(..., min_length=1, max_length=512)
    preview_digest: str = Field(..., min_length=64, max_length=64)
    confirmation_token: str = Field(..., min_length=1, max_length=512)
    idempotency_key: str = Field(..., min_length=1, max_length=200)


class BlinkyPhysicalTryStartPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft: Dict[str, Any]
    duration_seconds: int = Field(..., strict=True)

    @field_validator("duration_seconds")
    @classmethod
    def validate_duration_seconds(cls, value: int) -> int:
        if value != 15:
            raise ValueError("duration_seconds must be exactly 15")
        return value


class BlinkyPhysicalTryStopPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    try_id: str = Field(..., pattern=r"^[0-9a-f]{32}$")


CONTENT_PREVIEW_TTL_SECONDS = 10 * 60


def _content_preview_fingerprint(preview_result: Any) -> str:
    """Fingerprint the exact before/after bytes shown in preview."""
    digest = hashlib.sha256()
    for value in (
        str(preview_result.target_path),
        preview_result.current_text,
        preview_result.document_text,
    ):
        digest.update(str(value).encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()


def _issue_content_preview_id(request: Request, preview_result: Any) -> str:
    now = datetime.now().timestamp()
    registry = getattr(request.app.state, "led_content_preview_registry", None)
    if not isinstance(registry, dict):
        registry = {}
        request.app.state.led_content_preview_registry = registry
    for token, entry in list(registry.items()):
        if float(entry.get("expires_at") or 0) <= now:
            registry.pop(token, None)
    token = uuid4().hex
    registry[token] = {
        "fingerprint": _content_preview_fingerprint(preview_result),
        "expires_at": now + CONTENT_PREVIEW_TTL_SECONDS,
    }
    return token


def _require_matching_preview(
    request: Request,
    *,
    provided_preview_id: Optional[str],
    actual_preview_id: str,
) -> None:
    preview_required = (
        str(request.headers.get("x-aa-preview-required") or "").strip().lower()
        == "true"
    )
    if not provided_preview_id:
        if preview_required:
            raise HTTPException(
                status_code=409,
                detail="A matching reviewed preview is required before this apply.",
            )
        return
    registry = getattr(request.app.state, "led_content_preview_registry", None)
    entry = registry.get(provided_preview_id) if isinstance(registry, dict) else None
    if (
        not isinstance(entry, dict)
        or float(entry.get("expires_at") or 0) <= datetime.now().timestamp()
        or entry.get("fingerprint") != actual_preview_id
    ):
        raise HTTPException(
            status_code=409,
            detail="The reviewed preview is stale or expired. Refresh it before applying.",
        )


def _consume_content_preview(request: Request, preview_id: Optional[str]) -> None:
    registry = getattr(request.app.state, "led_content_preview_registry", None)
    if preview_id and isinstance(registry, dict):
        registry.pop(preview_id, None)


def _service_from_request(request: Request) -> LEDMappingService:
    return LEDMappingService(request.app.state.drive_root, request.app.state.manifest)


def _binding_store_from_request(request: Request) -> LEDGameProfileStore:
    return LEDGameProfileStore(request.app.state.drive_root, request.app.state.manifest)


def _assignment_service_from_request(request: Request) -> LEDLightingAssignmentService:
    return LEDLightingAssignmentService(request.app.state.drive_root, request.app.state.manifest)


def _channel_mapping_service_from_request(request: Request) -> LEDChannelMappingService:
    return LEDChannelMappingService(request.app.state.drive_root, request.app.state.manifest)


def _mapped_controller_ids(request: Request) -> List[int]:
    """
    Every LED-Wiz board the channel map can light.

    An all-off has to name the same boards a paint does, or it clears the
    default board and reports success while the rest of the cabinet stays lit.
    """
    try:
        channels = _channel_mapping_service_from_request(request).load_channels()
    except Exception:
        logger.warning("[Blinky] Channel map unreadable; all-off cannot name boards", exc_info=True)
        return []
    return _controller_ids_from_channels(channels)


def _controller_ids_from_channels(channels: Optional[Dict[str, Any]]) -> List[int]:
    return sorted({
        BlinkyProcessManager.normalize_controller_id(entry.get("device_id"))
        for entry in (channels or {}).values()
        if isinstance(entry, dict)
    })


def _diagnostic_proof_service_from_request(request: Request) -> LEDDiagnosticProofService:
    return LEDDiagnosticProofService(request.app.state.drive_root, request.app.state.manifest)


def _cabinet_device_id(request: Request) -> str:
    return str(os.getenv("AA_DEVICE_ID") or request.headers.get("x-device-id") or "").strip()


def _calibration_proof_service_from_request(request: Request) -> LEDCalibrationProofService:
    return LEDCalibrationProofService(request.app.state.drive_root, _cabinet_device_id(request))


def _cabinet_binding_store(request: Request) -> CabinetBindingStore:
    return CabinetBindingStore(Path(request.app.state.drive_root))


def _proof_player_capacity(accepted_proof: Dict[str, Any]) -> int:
    expected_source = accepted_proof.get("expected_source")
    if not isinstance(expected_source, dict):
        raise HTTPException(
            status_code=409,
            detail="Accepted cabinet input proof has no authoritative topology.",
        )

    selected_authority = (
        expected_source.get("selected_authority")
        if isinstance(expected_source.get("selected_authority"), dict)
        else {}
    )
    declared_counts: list[int] = []
    for raw_count in (
        expected_source.get("players"),
        selected_authority.get("players_supported"),
    ):
        if raw_count is None or str(raw_count).strip() == "":
            continue
        try:
            declared_counts.append(int(raw_count))
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=409,
                detail=f"Accepted cabinet input proof has an invalid player count: {raw_count!r}",
            ) from exc

    if not declared_counts:
        raise HTTPException(
            status_code=409,
            detail="Accepted cabinet input proof does not establish a player count.",
        )
    if len(set(declared_counts)) != 1:
        raise HTTPException(
            status_code=409,
            detail="Accepted cabinet input proof contains contradictory player counts.",
        )

    player_capacity = declared_counts[0]
    if player_capacity not in {2, 4}:
        raise HTTPException(
            status_code=409,
            detail=(
                "Cabinet marry supports only a proven two-player or four-player "
                f"topology, not {player_capacity} players."
            ),
        )
    return player_capacity


def _canonical_xinput_interfaces(
    interfaces: Any,
    *,
    source_name: str,
    player_capacity: int,
) -> set[str]:
    """Require one canonical XInput interface for every proven player slot."""

    if not isinstance(interfaces, list) or not interfaces:
        raise HTTPException(
            status_code=409,
            detail=f"The {source_name} does not identify its XInput player slots.",
        )

    normalized_interfaces = {
        str(interface).strip().upper()
        for interface in interfaces
        if str(interface).strip()
    }
    invalid_interfaces = sorted(
        interface
        for interface in normalized_interfaces
        if re.fullmatch(r"IG_\d{2}", interface) is None
    )
    if invalid_interfaces:
        raise HTTPException(
            status_code=409,
            detail=(
                f"The {source_name} contains non-canonical XInput interfaces: "
                f"{invalid_interfaces}"
            ),
        )
    if len(normalized_interfaces) != player_capacity:
        raise HTTPException(
            status_code=409,
            detail=(
                f"The {source_name} exposes {len(normalized_interfaces)} XInput "
                f"slots for a {player_capacity}-player cabinet."
            ),
        )
    expected_interfaces = {
        f"IG_{player_index:02d}"
        for player_index in range(player_capacity)
    }
    if normalized_interfaces != expected_interfaces:
        raise HTTPException(
            status_code=409,
            detail=(
                f"The {source_name} must expose the pollable XInput slots "
                f"{sorted(expected_interfaces)}, not {sorted(normalized_interfaces)}."
            ),
        )
    return normalized_interfaces


def _authoritative_cabinet_count(live_boards: List[Dict[str, Any]]) -> int:
    """Deduplicate faces of one encoder while rejecting multiple live cabinets."""

    physical_authorities: set[tuple[str, ...]] = set()
    for index, board in enumerate(live_boards):
        if (
            not isinstance(board, dict)
            or board.get("detected", True) is False
            or board.get("authority_status") != "cabinet_authoritative"
        ):
            continue

        parent_hub = str(board.get("parent_hub") or "").strip().upper()
        raw_device_ids = tuple(
            sorted(
                str(device_id).strip().upper()
                for device_id in (board.get("raw_device_ids") or [])
                if str(device_id).strip()
            )
        )
        if parent_hub:
            identity = ("parent_hub", parent_hub)
        elif raw_device_ids:
            identity = ("raw_devices", *raw_device_ids)
        else:
            identity = ("candidate", str(index))
        physical_authorities.add(identity)

    return len(physical_authorities)


def _resolve_marry_topology(request: Request) -> Dict[str, Any]:
    """Bind this session to live cabinet authority and its matching proof."""

    accepted_proof = load_accepted_input_proof(request.app.state.drive_root)
    if (
        not isinstance(accepted_proof, dict)
        or accepted_proof.get("status") != "accepted"
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "Cabinet marry requires an accepted physical input proof "
                "for the authoritative encoder."
            ),
        )

    if str(accepted_proof.get("backend") or "").strip().lower() != "xinput":
        raise HTTPException(
            status_code=409,
            detail="Cabinet marry requires an accepted XInput proof.",
        )

    try:
        live_boards = detect_arcade_boards()
    except Exception as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Cabinet marry could not scan the live encoder topology: {exc}",
        ) from exc
    authoritative_count = _authoritative_cabinet_count(live_boards)
    if authoritative_count != 1:
        raise HTTPException(
            status_code=409,
            detail=(
                "Cabinet marry requires exactly one live cabinet-authoritative "
                f"encoder, but found {authoritative_count}."
            ),
        )

    snapshot = build_chuck_cabinet_snapshot(
        Path(request.app.state.drive_root),
        live_boards=live_boards,
        accepted_proof=accepted_proof,
    )
    board = snapshot.get("board")
    proof_status = snapshot.get("input_proof")
    topology = snapshot.get("topology")
    if (
        not isinstance(board, dict)
        or board.get("authority_status") != "cabinet_authoritative"
    ):
        raise HTTPException(
            status_code=409,
            detail="Cabinet marry could not identify one live cabinet-authoritative encoder.",
        )
    if (
        not isinstance(proof_status, dict)
        or proof_status.get("status") != "ready"
    ):
        raise HTTPException(
            status_code=409,
            detail="The accepted input proof does not match the live cabinet encoder.",
        )
    if not isinstance(topology, dict):
        raise HTTPException(
            status_code=409,
            detail="The live cabinet encoder did not report a usable player topology.",
        )

    try:
        live_capacity = int(topology.get("player_capacity") or 0)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=409,
            detail="The live cabinet encoder reported an invalid player capacity.",
        ) from exc
    proof_capacity = _proof_player_capacity(accepted_proof)
    if live_capacity not in {2, 4}:
        raise HTTPException(
            status_code=409,
            detail=(
                "The live cabinet must prove exactly two or four players before "
                "the marry pass can start."
            ),
        )
    if proof_capacity != live_capacity:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Accepted proof describes {proof_capacity} players, but the live "
                f"cabinet reports {live_capacity}."
            ),
        )

    expected_source = accepted_proof["expected_source"]
    selected_authority = (
        expected_source.get("selected_authority")
        if isinstance(expected_source.get("selected_authority"), dict)
        else {}
    )
    proof_registry_id = (
        selected_authority.get("registry_id")
        or expected_source.get("registry_id")
    )
    live_registry_id = board.get("registry_id")
    if (
        proof_registry_id
        and live_registry_id
        and proof_registry_id != live_registry_id
    ):
        raise HTTPException(
            status_code=409,
            detail="Accepted proof belongs to a different cabinet encoder model.",
        )

    proof_interfaces = _canonical_xinput_interfaces(
        expected_source.get("xinput_interfaces"),
        source_name="accepted proof",
        player_capacity=live_capacity,
    )
    live_interfaces = _canonical_xinput_interfaces(
        board.get("xinput_interfaces"),
        source_name="live cabinet",
        player_capacity=live_capacity,
    )
    if proof_interfaces != live_interfaces:
        raise HTTPException(
            status_code=409,
            detail=(
                "The accepted proof and live cabinet expose different XInput "
                "player slots."
            ),
        )

    player_mode = f"{live_capacity}p"
    return {
        "accepted_proof": accepted_proof,
        "player_mode": player_mode,
        "player_count": live_capacity,
        "topology_source": snapshot.get("schema_version"),
        "board_registry_id": live_registry_id,
    }


def _active_marry_sequence() -> tuple[str, ...]:
    if not _marry_state:
        return MARRY_SEQUENCE

    player_mode = str(_marry_state.get("player_mode") or "").strip().lower()
    try:
        expected_sequence = marry_sequence_for_player_mode(player_mode)
    except CabinetBindingError as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Active cabinet marry topology is invalid: {exc}",
        ) from exc

    session_sequence = _marry_state.get("control_sequence")
    normalized_sequence = (
        tuple(str(control) for control in session_sequence)
        if isinstance(session_sequence, tuple)
        else ()
    )
    expected_player_count = 4 if player_mode == "4p" else 2
    try:
        saved_player_count = int(_marry_state.get("player_count"))
    except (TypeError, ValueError):
        saved_player_count = 0
    repair_mode = str(_marry_state.get("repair_mode") or "full").strip().lower()
    sequence_is_valid = normalized_sequence == expected_sequence
    if repair_mode == "targeted":
        expected_order = {
            control: index for index, control in enumerate(expected_sequence)
        }
        sequence_is_valid = bool(normalized_sequence) and all(
            control in expected_order for control in normalized_sequence
        )
        sequence_is_valid = sequence_is_valid and len(set(normalized_sequence)) == len(
            normalized_sequence
        )
        sequence_is_valid = sequence_is_valid and tuple(
            sorted(normalized_sequence, key=expected_order.get)
        ) == normalized_sequence
    if not sequence_is_valid or saved_player_count != expected_player_count:
        raise HTTPException(
            status_code=409,
            detail="Active cabinet marry topology changed during the session.",
        )
    return normalized_sequence


def _reject_blinky_voice_write(request: Request, action: str) -> None:
    try:
        confirmed = str(request.headers.get("x-aa-voice-confirmed") or "").strip().lower() == "true"
        reject_blinky_voice_write(request.headers.get("x-turn-mode"), action, confirmed=confirmed)
    except BlinkyCapabilityFault as fault:
        raise HTTPException(status_code=fault.status_code, detail=fault.message) from fault


def _marry_event_payload(event: Any) -> Dict[str, Any]:
    return {
        "keycode": event.keycode,
        "input_mode": event.input_mode,
        "device_id": event.device_id,
        "raw_input": event.raw_input or {},
        "device_identity": event.device_identity or {},
        "source_matches_cabinet": event.source_matches_cabinet,
        "source_warning": event.source_warning,
        "captured_at": datetime.utcnow().isoformat(),
    }


def _marry_is_direction(logical_control: Optional[str]) -> bool:
    return bool(
        logical_control
        and logical_control.rsplit(".", 1)[-1] in {"up", "down", "left", "right"}
    )


def _marry_control_outputs(
    request: Request,
    logical_control: Optional[str],
) -> Dict[str, Dict[str, Any]]:
    if not logical_control:
        return {}

    is_direction = _marry_is_direction(logical_control)
    try:
        outputs = _cabinet_binding_store(request).resolve_led_outputs(logical_control)
    except CabinetBindingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not outputs:
        if is_direction:
            return {}
        raise HTTPException(status_code=422, detail=f"{logical_control} has no calibrated RGB LED channels")
    if set(outputs) != {"red", "green", "blue"}:
        raise HTTPException(status_code=422, detail=f"{logical_control} does not have a complete RGB calibration")
    return outputs


def _marry_mapped_channels(
    logical_control: str,
    outputs: Dict[str, Dict[str, Any]],
) -> Dict[str, Dict[str, Any]]:
    return {
        f"{logical_control}.{component}": entry
        for component, entry in outputs.items()
    }


@asynccontextmanager
async def _marry_mutation_scope(request: Request, *, purpose: str):
    """Wait briefly for ordinary LED work, then own one complete marry cue."""

    loop = asyncio.get_running_loop()
    deadline = loop.time() + MARRY_CUE_LOCK_WAIT_SECONDS

    with ExitStack() as ownership:
        while True:
            try:
                owner = ownership.enter_context(
                    led_mutation_scope(
                        Path(request.app.state.drive_root),
                        purpose=purpose,
                    )
                )
                break
            except LEDMutationLockError as exc:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    raise HTTPException(
                        status_code=409,
                        detail=(
                            "Timed out after 2 seconds waiting to show the "
                            f"cabinet marry cue: {exc}"
                        ),
                    ) from exc
                await asyncio.sleep(min(0.05, remaining))

        yield owner


async def _transition_marry_cue(
    request: Request,
    *,
    current_control: Optional[str],
    next_control: Optional[str],
) -> List[Dict[str, Any]]:
    """Clear the old cue, visibly pulse the next control, and leave it lit."""

    current_outputs = _marry_control_outputs(request, current_control)
    next_outputs = _marry_control_outputs(request, next_control)
    current_channels = (
        _marry_mapped_channels(current_control, current_outputs)
        if current_control and current_outputs
        else {}
    )
    next_channels = (
        _marry_mapped_channels(next_control, next_outputs)
        if next_control and next_outputs
        else {}
    )

    manager = BlinkyProcessManager.get_instance()
    purpose_control = next_control or current_control or "complete"

    async with _marry_mutation_scope(
        request,
        purpose=f"Cabinet marry cue transition for {purpose_control}",
    ):
        async def restore_previous_cue() -> None:
            if next_channels:
                try:
                    next_off = await manager.set_mapped_solid_color(
                        "#000000",
                        next_channels,
                    )
                    if not next_off.get("success"):
                        logger.error(
                            "[MarryPass] Rollback could not clear cue for %s",
                            next_control,
                        )
                except Exception:
                    logger.exception(
                        "[MarryPass] Rollback raised while clearing cue for %s",
                        next_control,
                    )

            if current_channels:
                try:
                    current_on = await manager.set_mapped_solid_color(
                        "#FFFFFF",
                        current_channels,
                    )
                    if not current_on.get("success"):
                        logger.error(
                            "[MarryPass] Rollback could not restore cue for %s",
                            current_control,
                        )
                except Exception:
                    logger.exception(
                        "[MarryPass] Rollback raised while restoring cue for %s",
                        current_control,
                    )

        try:
            if current_channels:
                current_off = await manager.set_mapped_solid_color(
                    "#000000",
                    current_channels,
                )
                if not current_off.get("success"):
                    raise HTTPException(
                        status_code=502,
                        detail=f"LEDBlinky could not clear the {current_control} marry cue",
                    )

            if not next_channels:
                return []

            cue_on = await manager.set_mapped_solid_color(
                "#FFFFFF",
                next_channels,
            )
            if not cue_on.get("success"):
                raise HTTPException(
                    status_code=502,
                    detail=f"LEDBlinky could not begin the {next_control} marry cue",
                )
            await asyncio.sleep(MARRY_CUE_ON_SECONDS)

            cue_off = await manager.set_mapped_solid_color(
                "#000000",
                next_channels,
            )
            if not cue_off.get("success"):
                raise HTTPException(
                    status_code=502,
                    detail=f"LEDBlinky could not pulse the {next_control} marry cue",
                )
            await asyncio.sleep(MARRY_CUE_OFF_SECONDS)

            cue_ready = await manager.set_mapped_solid_color(
                "#FFFFFF",
                next_channels,
            )
            if not cue_ready.get("success"):
                raise HTTPException(
                    status_code=502,
                    detail=f"LEDBlinky could not hold the {next_control} marry cue",
                )
        except asyncio.CancelledError:
            await restore_previous_cue()
            raise
        except Exception:
            await restore_previous_cue()
            raise

    flashed = [
        {
            "component": component,
            **entry,
            "success": True,
        }
        for component, entry in next_outputs.items()
    ]
    return flashed


async def _flash_marry_control(
    request: Request,
    logical_control: str,
) -> List[Dict[str, Any]]:
    return await _transition_marry_cue(
        request,
        current_control=None,
        next_control=logical_control,
    )


def _claim_marry_input_listener(
    request: Request,
    *,
    accepted_proof: Optional[Dict[str, Any]] = None,
):
    """Own Chuck's proven cabinet listener for the duration of one marry pass."""

    global _marry_input_claimed, _marry_input_service

    if accepted_proof is None:
        accepted_proof = load_accepted_input_proof(request.app.state.drive_root)
    expected_source = (
        accepted_proof.get("expected_source")
        if isinstance(accepted_proof, dict)
        else None
    )
    if (
        not isinstance(accepted_proof, dict)
        or accepted_proof.get("status") != "accepted"
        or not isinstance(expected_source, dict)
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "Cabinet marry requires an accepted physical input proof "
                "for the authoritative encoder."
            ),
        )

    from .chuck_hardware import (
        _start_input_detection_session,
        _stop_input_detection_session,
        get_input_detection_service,
    )

    listener_result = _start_input_detection_session(
        request,
        board_type=None,
        learn_mode=True,
        expected_payload=expected_source,
        owner=MARRY_INPUT_OWNER,
    )
    _marry_input_claimed = True

    try:
        proven_backend = listener_result.get("proven_input_backend")
        if (
            not isinstance(proven_backend, dict)
            or proven_backend.get("status") != "accepted"
            or proven_backend != accepted_proof
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "Cabinet marry could not bind the listener to the same "
                    "physical input proof validated at session start."
                ),
            )

        service = get_input_detection_service(request)

        cabinet_backend = dict(proven_backend)
        interfaces = (
            expected_source.get("xinput_interfaces")
            or expected_source.get("interfaces")
            or []
        )
        try:
            player_count = int(expected_source.get("players") or 0)
        except (TypeError, ValueError):
            player_count = 0
        interface_count = len(interfaces) if isinstance(interfaces, list) else 0
        if (
            str(cabinet_backend.get("backend") or "").lower() == "xinput"
            and (interface_count > 1 or player_count > 1)
        ):
            # One accepted XInput backend can expose one child slot per player.
            # Keep the proven backend type while the authoritative topology
            # limits which player indexes belong to this cabinet.
            cabinet_backend["backend_id"] = None
        _marry_input_service = service
        service.set_proven_input_backend(cabinet_backend)
        return service
    except Exception as claim_error:
        try:
            _stop_input_detection_session(owner=MARRY_INPUT_OWNER)
        except Exception as cleanup_error:
            logger.exception(
                "[MarryPass] Failed to release input ownership after claim error"
            )
            raise cleanup_error from claim_error
        else:
            _marry_input_claimed = False
            _marry_input_service = None
        raise


def _stop_marry_listener(request: Request) -> None:
    global _marry_event_handler, _marry_input_claimed, _marry_input_service

    handler = _marry_event_handler
    service = _marry_input_service
    _marry_event_handler = None

    unregister_error = None
    if handler is not None and service is not None:
        try:
            service.unregister_handler(handler)
        except Exception as exc:
            unregister_error = exc
            logger.exception("[MarryPass] Failed to unregister the marry handler")

    if _marry_input_claimed:
        from .chuck_hardware import _stop_input_detection_session

        _stop_input_detection_session(owner=MARRY_INPUT_OWNER)
        _marry_input_claimed = False
        _marry_input_service = None

    if unregister_error is not None:
        raise unregister_error


async def _stop_marry_runtime(
    request: Request,
    *,
    clear_cue: bool = True,
) -> None:
    global _marry_event_loop, _marry_event_queue, _marry_worker_task

    cleanup_errors = []
    try:
        _stop_marry_listener(request)
    except Exception as exc:
        cleanup_errors.append(exc)
        logger.exception("[MarryPass] Failed to release the input listener")

    worker = _marry_worker_task
    _marry_worker_task = None
    _marry_event_loop = None
    _marry_event_queue = None
    if worker is not None and worker is not asyncio.current_task():
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            cleanup_errors.append(exc)
            logger.exception("[MarryPass] Marry worker failed during shutdown")

    lit_control = _marry_state.get("lit_control") if _marry_state else None
    if clear_cue and lit_control:
        try:
            await _transition_marry_cue(
                request,
                current_control=lit_control,
                next_control=None,
            )
        except Exception as exc:
            cleanup_errors.append(exc)
            logger.exception("[MarryPass] Failed to clear the final cabinet cue")
        else:
            if _marry_state:
                _marry_state["lit_control"] = None

    if cleanup_errors:
        raise cleanup_errors[0]


def _same_marry_event(
    first: Optional[Dict[str, Any]],
    second: Optional[Dict[str, Any]],
) -> bool:
    if not first or not second:
        return False
    return (
        first.get("captured_at") == second.get("captured_at")
        and first.get("keycode") == second.get("keycode")
    )


async def _advance_marry_capture(
    request: Request,
    captured_event: Dict[str, Any],
    *,
    session_id: str,
    expected_index: Optional[int] = None,
    cue_generation: Optional[int] = None,
) -> Dict[str, Any]:
    global _marry_latest_event

    async with _marry_lifecycle_lock:
        state = _marry_state
        if not state or state.get("session_id") != session_id:
            raise HTTPException(status_code=409, detail="Marry pass session changed")
        if captured_event.get("source_matches_cabinet") is not True:
            raise HTTPException(
                status_code=409,
                detail=(
                    captured_event.get("source_warning")
                    or "Input was not proven to come from the authoritative cabinet encoder"
                ),
            )

        index = int(state.get("current_index", 0))
        sequence = _active_marry_sequence()
        if index >= len(sequence):
            return _marry_response(request)
        if (
            expected_index is not None
            and (
                expected_index != index
                or cue_generation != int(state.get("cue_generation", 0))
            )
        ):
            return {**_marry_response(request), "ignored_stale_event": True}
        if not _same_marry_event(_marry_latest_event, captured_event):
            return {**_marry_response(request), "ignored_stale_event": True}

        logical_control = sequence[index]
        duplicate = next(
            (
                existing
                for existing, capture in (state.get("captures") or {}).items()
                if (
                    capture.get("keycode") == captured_event.get("keycode")
                    and existing != logical_control
                )
            ),
            None,
        )
        if duplicate:
            state["capture_armed"] = True
            state["last_error"] = (
                f"Captured input is already married to {duplicate}"
            )
            _marry_latest_event = None
            raise HTTPException(
                status_code=409,
                detail=f"Captured input is already married to {duplicate}",
            )

        next_index = index + 1
        next_control = (
            sequence[next_index]
            if next_index < len(sequence)
            else None
        )
        current_cue = state.get("lit_control")
        try:
            flashed = await _transition_marry_cue(
                request,
                current_control=current_cue,
                next_control=next_control,
            )
        except Exception as exc:
            state["auto_advance_paused"] = True
            state["capture_armed"] = False
            state["last_error"] = str(
                getattr(exc, "detail", None) or exc
            )
            raise

        if (
            _marry_state is not state
            or state.get("session_id") != session_id
            or int(state.get("current_index", 0)) != index
        ):
            raise HTTPException(
                status_code=409,
                detail="Marry pass session changed during the physical cue transition",
            )

        state["captures"][logical_control] = dict(captured_event)
        state["current_index"] = next_index
        state["lit_control"] = next_control if flashed else None
        state["last_error"] = None
        state["auto_advance_paused"] = False
        state["cue_generation"] = int(state.get("cue_generation", 0)) + 1
        state["capture_armed"] = next_control is not None
        if _same_marry_event(_marry_latest_event, captured_event):
            _marry_latest_event = None

        response = _marry_response(request)
        response["confirmed_control"] = logical_control
        response["flashed_outputs"] = flashed
        if response["status"] == "complete":
            await _stop_marry_runtime(request, clear_cue=False)
        return response


def _queue_marry_event(
    session_id: str,
    captured_event: Dict[str, Any],
) -> None:
    global _marry_latest_event

    state = _marry_state
    if not state or state.get("session_id") != session_id:
        return
    index = int(state.get("current_index", 0))
    if index >= len(_active_marry_sequence()):
        return
    if state.get("auto_advance_paused") or not state.get("capture_armed"):
        return
    if captured_event.get("source_matches_cabinet") is not True:
        return
    if _marry_event_queue is None:
        return

    queued_event = {
        "event": dict(captured_event),
        "expected_index": index,
        "cue_generation": int(state.get("cue_generation", 0)),
    }
    try:
        _marry_event_queue.put_nowait(queued_event)
    except asyncio.QueueFull:
        return

    state["capture_armed"] = False
    _marry_latest_event = dict(captured_event)


async def _marry_event_worker(
    request: Request,
    *,
    session_id: str,
    event_queue: asyncio.Queue,
) -> None:
    while _marry_state and _marry_state.get("session_id") == session_id:
        queued_event = await event_queue.get()
        try:
            if (
                not _marry_state
                or _marry_state.get("session_id") != session_id
                or _marry_state.get("auto_advance_paused")
            ):
                continue
            result = await _advance_marry_capture(
                request,
                queued_event["event"],
                session_id=session_id,
                expected_index=queued_event["expected_index"],
                cue_generation=queued_event["cue_generation"],
            )
            if result.get("status") == "complete":
                return
        except HTTPException as exc:
            if _marry_state and _marry_state.get("session_id") == session_id:
                _marry_state["last_error"] = str(exc.detail)
                if not _marry_state.get("auto_advance_paused"):
                    _marry_state["capture_armed"] = True
            logger.warning("[MarryPass] Automatic capture refused: %s", exc.detail)
        except Exception as exc:
            if _marry_state and _marry_state.get("session_id") == session_id:
                _marry_state["last_error"] = str(exc)
                _marry_state["auto_advance_paused"] = True
            logger.exception("[MarryPass] Automatic capture failed")
        finally:
            event_queue.task_done()


def _marry_response(request: Request) -> Dict[str, Any]:
    if not _marry_state:
        return {"status": "not_started", "saved": _cabinet_binding_store(request).status(cabinet_id=_cabinet_device_id(request))}
    sequence = _active_marry_sequence()
    index = int(_marry_state.get("current_index", 0))
    complete = index >= len(sequence)
    control = None if complete else sequence[index]
    return {
        "status": "complete" if complete else "waiting",
        "current_control": control,
        "current_index": index,
        "total_controls": len(sequence),
        "player_mode": _marry_state.get("player_mode"),
        "player_count": _marry_state.get("player_count"),
        "repair_mode": _marry_state.get("repair_mode", "full"),
        "target_controls": list(_marry_state.get("target_controls") or sequence),
        "full_control_count": _marry_state.get(
            "full_control_count",
            len(sequence),
        ),
        "topology_source": _marry_state.get("topology_source"),
        "board_registry_id": _marry_state.get("board_registry_id"),
        "captured_input": _marry_latest_event,
        "captured_count": len(_marry_state.get("captures") or {}),
        "skipped_controls": list(_marry_state.get("skipped") or []),
        "requires_led": bool(control and not any(control.endswith(f".{direction}") for direction in ("up", "down", "left", "right"))),
        "prompt": (
            None
            if complete
            else (
                f"Move the physical {control} now. One press records it automatically."
                if _marry_is_direction(control)
                else f"Press the lit {control} now. One press records it automatically."
            )
        ),
        "auto_advance": True,
        "auto_advance_paused": bool(_marry_state.get("auto_advance_paused")),
        "capture_armed": bool(_marry_state.get("capture_armed")),
        "cue_visible": bool(control and _marry_state.get("lit_control") == control),
        "last_error": _marry_state.get("last_error"),
    }


@router.get("/marry/status")
async def marry_status(request: Request) -> Dict[str, Any]:
    require_scope(request, "state")
    return _marry_response(request)


@router.post("/marry/start")
async def marry_start(request: Request, payload: LEDMarryStartPayload) -> Dict[str, Any]:
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.marry.start")
    global _marry_state, _marry_latest_event, _marry_event_handler
    global _marry_event_loop, _marry_event_queue, _marry_worker_task

    topology = _resolve_marry_topology(request)
    try:
        full_sequence = await run_in_threadpool(
            _cabinet_binding_store(request).validate_marry_scope,
            topology["player_mode"],
        )
        repair_plan = (
            await run_in_threadpool(
                _cabinet_binding_store(request).targeted_repair_plan,
                cabinet_id=payload.cabinet_id
                or _cabinet_device_id(request)
                or None,
                player_mode=topology["player_mode"],
            )
            if payload.targeted_repair
            else None
        )
        sequence = (
            tuple(repair_plan["control_sequence"])
            if repair_plan
            else full_sequence
        )
        prefilled_captures = (
            dict(repair_plan["prefilled_captures"])
            if repair_plan
            else {}
        )
    except CabinetBindingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    async with _marry_lifecycle_lock:
        await _stop_marry_runtime(request)
        session_id = uuid4().hex
        _marry_state = {
            "session_id": session_id,
            "cabinet_id": payload.cabinet_id or _cabinet_device_id(request) or None,
            "current_index": 0,
            "captures": prefilled_captures,
            "skipped": [],
            "player_mode": topology["player_mode"],
            "player_count": topology["player_count"],
            "control_sequence": sequence,
            "repair_mode": "targeted" if repair_plan else "full",
            "target_controls": sequence,
            "full_control_count": len(full_sequence),
            "topology_source": topology["topology_source"],
            "board_registry_id": topology["board_registry_id"],
            "started_at": datetime.utcnow().isoformat(),
            "lit_control": None,
            "last_error": None,
            "auto_advance_paused": False,
            "capture_armed": False,
            "cue_generation": 0,
        }
        _marry_latest_event = None

        try:
            service = _claim_marry_input_listener(
                request,
                accepted_proof=topology["accepted_proof"],
            )

            clear_result = await BlinkyProcessManager.get_instance().stop_effects(
                _mapped_controller_ids(request)
            )
            if not clear_result.get("success"):
                raise HTTPException(
                    status_code=502,
                    detail=(
                        clear_result.get("message")
                        or "LEDBlinky could not clear existing effects before cabinet marry"
                    ),
                )

            _marry_event_loop = asyncio.get_running_loop()
            _marry_event_queue = asyncio.Queue(maxsize=1)
            _marry_worker_task = asyncio.create_task(
                _marry_event_worker(
                    request,
                    session_id=session_id,
                    event_queue=_marry_event_queue,
                )
            )

            def capture(event: Any) -> None:
                captured_event = _marry_event_payload(event)
                if _marry_event_loop is not None:
                    _marry_event_loop.call_soon_threadsafe(
                        _queue_marry_event,
                        session_id,
                        captured_event,
                    )

            _marry_event_handler = capture
            service.register_handler(capture)

            flashed = await _flash_marry_control(
                request,
                sequence[0],
            )
            if (
                not _marry_state
                or _marry_state.get("session_id") != session_id
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Marry pass session changed while showing the first cue",
                )
            _marry_state["lit_control"] = sequence[0] if flashed else None
            _marry_state["capture_armed"] = True
        except Exception as start_error:
            try:
                await _stop_marry_runtime(request)
            except Exception as cleanup_error:
                if _marry_state:
                    _marry_state["last_error"] = str(
                        getattr(cleanup_error, "detail", None) or cleanup_error
                    )
                raise cleanup_error from start_error
            _marry_state = {}
            _marry_latest_event = None
            raise

        return {**_marry_response(request), "flashed_outputs": flashed}


@router.post("/marry/confirm")
async def marry_confirm(request: Request) -> Dict[str, Any]:
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.marry.confirm")
    global _marry_latest_event
    if not _marry_state:
        raise HTTPException(status_code=409, detail="Marry pass has not been started")
    if not _marry_latest_event:
        raise HTTPException(status_code=409, detail="No physical input has been captured for the current control")
    captured_event = dict(_marry_latest_event)
    return await _advance_marry_capture(
        request,
        captured_event,
        session_id=str(_marry_state.get("session_id") or ""),
    )


@router.post("/marry/skip")
async def marry_skip(request: Request) -> Dict[str, Any]:
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.marry.skip")
    global _marry_latest_event

    async with _marry_lifecycle_lock:
        state = _marry_state
        if not state:
            raise HTTPException(status_code=409, detail="Marry pass has not been started")

        sequence = _active_marry_sequence()
        index = int(state.get("current_index", 0))
        if index >= len(sequence):
            return _marry_response(request)

        skipped_control = sequence[index]
        next_index = index + 1
        next_control = (
            sequence[next_index]
            if next_index < len(sequence)
            else None
        )
        flashed = await _transition_marry_cue(
            request,
            current_control=state.get("lit_control"),
            next_control=next_control,
        )
        if _marry_state is not state:
            raise HTTPException(
                status_code=409,
                detail="Marry pass session changed during the physical cue transition",
            )

        state["skipped"].append(skipped_control)
        state["current_index"] = next_index
        state["lit_control"] = next_control if flashed else None
        state["last_error"] = None
        state["auto_advance_paused"] = False
        state["cue_generation"] = int(state.get("cue_generation", 0)) + 1
        state["capture_armed"] = next_control is not None
        _marry_latest_event = None

        response = _marry_response(request)
        response["flashed_outputs"] = flashed
        if response["status"] == "complete":
            await _stop_marry_runtime(request, clear_cue=False)
        return response


async def _marry_preview_payload(request: Request) -> Dict[str, Any]:
    if not _marry_state:
        raise HTTPException(status_code=409, detail="Marry pass has not been started")
    _active_marry_sequence()
    player_mode = str(_marry_state.get("player_mode") or "").strip().lower()
    try:
        boards = await LEDDeviceDoctorService(
            Path(request.app.state.drive_root)
        ).detect_boards()
        calibration_proof = _calibration_proof_service_from_request(request).status(
            [board.as_dict() for board in boards]
        )
        document = _cabinet_binding_store(request).build_document(
            _marry_state.get("captures") or {},
            cabinet_id=_marry_state.get("cabinet_id"),
            calibration_proof=calibration_proof,
            player_mode=player_mode,
        )
    except CabinetBindingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "status": "preview",
        "binding_count": len(document["bindings"]),
        "missing_controls": document["missing_controls"],
        "ready_to_finish": not document["missing_controls"],
        "document": document,
    }


@router.post("/marry/preview")
async def marry_preview(request: Request) -> Dict[str, Any]:
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.marry.preview")
    async with _marry_lifecycle_lock:
        return await _marry_preview_payload(request)


@router.post("/marry/finish")
async def marry_finish(request: Request, payload: LEDMarryFinishPayload) -> Dict[str, Any]:
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.marry.finish")
    global _marry_state, _marry_latest_event
    if not payload.confirm:
        raise HTTPException(status_code=409, detail="Marry-pass finish requires explicit confirmation")

    async with _marry_lifecycle_lock:
        preview = await _marry_preview_payload(request)
        if preview["missing_controls"]:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Marry pass is incomplete",
                    "missing_controls": preview["missing_controls"],
                },
            )

        await _stop_marry_runtime(request)
        result = _cabinet_binding_store(request).save(
            preview["document"],
            updated_by=request.headers.get("x-device-id", "unknown"),
        )
        _marry_state = {}
        _marry_latest_event = None
        return {
            **result,
            "display_text": (
                "Cabinet evidence was saved without changing Controller Chuck "
                "or LED Blinky calibration."
            ),
            "spoken_text": "Cabinet evidence saved.",
            "next_action": (
                "Review Cabinet Coordination status, then preview a portable "
                "layout intent."
            ),
        }


@router.post("/marry/cancel")
async def marry_cancel(request: Request) -> Dict[str, Any]:
    require_scope(request, "config")
    global _marry_state, _marry_latest_event

    async with _marry_lifecycle_lock:
        state = _marry_state
        discarded = len(state.get("captures") or {}) if state else 0
        try:
            await _stop_marry_runtime(request)
        except Exception as exc:
            if state is _marry_state and state:
                state["last_error"] = str(
                    getattr(exc, "detail", None) or exc
                )
            raise

        _marry_state = {}
        _marry_latest_event = None
        return {"status": "cancelled", "discarded_captures": discarded}


async def _led_appliance_readiness_payload(request: Request) -> Dict[str, Any]:
    """Return software readiness without converting discovery into physical proof."""
    doctor = await LEDDeviceDoctorService(Path(request.app.state.drive_root)).status()
    engine = await get_led_engine(request.app.state).health_snapshot()

    from ..services.led_blinky_translator import LEDBlinkyTranslator

    drive_root = Path(request.app.state.drive_root)
    export_status = LEDBlinkyTranslator.get_status(drive_root)
    validation = LEDBlinkyTranslator.validate_xml(drive_root)
    commercial = doctor.get("commercial_ledblinky") or {}
    settings = doctor.get("settings") or {}
    boards = doctor.get("detected_boards") or []
    calibration_proof = _calibration_proof_service_from_request(request).status(boards)
    native_integration = LEDNativeIntegrationService(drive_root).status()
    blockers: List[str] = []
    warnings: List[str] = []

    if not commercial.get("exists"):
        blockers.append(f"LEDBlinky.exe was not found at {commercial.get('executable_path')}.")
    if not settings.get("exists"):
        blockers.append(f"LEDBlinky Settings.ini was not found at {settings.get('path')}.")
    if not boards:
        warnings.append("Windows does not currently report a LED-Wiz board.")
    if doctor.get("repair_available"):
        warnings.append("Device Doctor repair is available.")
    if not export_status.get("json_exists"):
        warnings.append("The calibrated LED channel source is missing.")
    if not validation.get("valid"):
        warnings.append("LEDBlinkyInputMap.xml is missing or invalid.")
    if not native_integration["launchbox"]["ready"]:
        warnings.append("LaunchBox native LEDBlinky events are not configured.")
    if not calibration_proof["ready"]:
        warnings.append(calibration_proof["next_action"])

    software_ready = not blockers and bool(commercial.get("exists")) and bool(settings.get("exists"))
    game_lighting_ready = bool(
        software_ready
        and validation.get("valid")
        and native_integration["launchbox"]["ready"]
        and calibration_proof["ready"]
    )
    status = "blocked" if blockers else "ready" if game_lighting_ready else "calibration_required"
    return {
        "status": status,
        "software_ready": software_ready,
        "game_lighting_ready": game_lighting_ready,
        "production_authority": "commercial_ledblinky",
        "custom_engine_mode": "simulation" if engine.get("simulation_mode", True) else "hardware",
        "physical_validation_status": calibration_proof["physical_validation_status"],
        "blockers": blockers,
        "warnings": warnings,
        "next_action": (
            blockers[0]
            if blockers
            else warnings[0]
            if warnings
            else "Run a commercial LEDBlinky proof pulse and record the operator result."
        ),
        "device_doctor": doctor,
        "engine": engine,
        "ledblinky_export": {"status": export_status, "validation": validation},
        "calibration_proof": calibration_proof,
        "native_integration": native_integration,
        "timestamp": datetime.utcnow().isoformat(),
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
        "rom": _rom_alias_from_value(_read("rom_path") or _read("application_path")),
        "application_path": _read("application_path") or _read("rom_path"),
        "emulator_id": _read("emulator_id"),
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
    preview_id = _issue_content_preview_id(request, preview)
    channels = dict(preview.response["channels"])
    response = dict(preview.response)
    response["preview_id"] = preview_id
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
    preview_id = payload.preview_id
    _require_matching_preview(
        request,
        provided_preview_id=payload.preview_id,
        actual_preview_id=_content_preview_fingerprint(preview_result),
    )
    dry_default = getattr(request.app.state, "dry_run_default", True)
    dry_run = payload.dry_run if payload.dry_run is not None else dry_default

    channels = dict(preview_result.response["channels"])
    preview_payload = dict(preview_result.response)
    preview_payload["preview_id"] = preview_id
    preview_payload["channels"] = channels
    preview_payload.update(_channel_mapping_metadata(mapping_service, channels))

    apply_result = channel_service.apply(document, dry_run=dry_run, request=request, preview=preview_result)
    _consume_content_preview(request, payload.preview_id)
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
    _reject_blinky_voice_write(request, "led.calibration.assign")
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
        _reject_blinky_voice_write(request, "led.calibration.assign_custom")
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
    preview["preview_id"] = _issue_content_preview_id(request, preview_result)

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
    preview_payload = payload.dict(exclude={"dry_run", "preview_id"})
    preview_result = service.preview(preview_payload)
    preview = preview_result.response
    preview_id = payload.preview_id
    _require_matching_preview(
        request,
        provided_preview_id=payload.preview_id,
        actual_preview_id=_content_preview_fingerprint(preview_result),
    )
    preview["preview_id"] = preview_id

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
    _consume_content_preview(request, payload.preview_id)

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
async def get_led_game_profile(
    request: Request,
    game_id: str,
    user_profile_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Return the LaunchBox metadata and current LED profile binding for a game."""
    store = _binding_store_from_request(request)
    game = await _resolve_game_metadata(game_id)
    binding = store.get_binding(game_id, user_profile_id)
    return {"game": game, "binding": binding}


@router.get("/game-profiles")
async def list_led_game_profiles(
    request: Request,
    user_profile_id: Optional[str] = None,
) -> Dict[str, Any]:
    """List all stored LaunchBox ↔ LED profile bindings."""
    store = _binding_store_from_request(request)
    bindings = store.list_bindings(user_profile_id)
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
    """Run a temporary effect through commercial LEDBlinky."""
    require_scope(request, "state")
    effect = payload.effect.lower()
    manager = BlinkyProcessManager.get_instance()
    if effect == "solid":
        channels = _channel_mapping_service_from_request(request).load_channels()
        # Painting takes the boards. Without releasing the record the panel kept
        # animating a published effect that this write had just stopped.
        await manager.stop_effects(_controller_ids_from_channels(channels))
        await _release_managed_animation(request)
        result = await manager.set_mapped_solid_color(payload.color or "#00E5FF", channels)
        if not result.get("success"):
            raise HTTPException(status_code=502, detail=result.get("message"))
        return {
            "status": "applied",
            "authority": "commercial_ledblinky",
            "physical_validation_status": "operator_confirmation_required",
            **result,
        }

    animation = {
        "pulse": "slowfadeupdown.lwax",
        "chase": "3forsweep.lwax",
        "rainbow": "random.lwax",
    }.get(effect)
    if animation is None:
        raise HTTPException(status_code=400, detail=f"Invalid effect '{payload.effect}'")
    result = await manager.play_animation(animation)
    if not result.get("success"):
        raise HTTPException(status_code=502, detail=result.get("message"))
    return {
        "status": "playing",
        "effect": effect,
        "animation": animation,
        "authority": "commercial_ledblinky",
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
    result = await BlinkyProcessManager.get_instance().play_animation("random.lwax")
    if not result.get("success"):
        raise HTTPException(status_code=502, detail=result.get("message"))
    return {
        "status": "playing",
        "effect": "rainbow",
        "duration_ms": duration_ms,
        "authority": "commercial_ledblinky",
        "physical_validation_status": "operator_confirmation_required",
        "timestamp": datetime.now().isoformat(),
        "message": "LEDBlinky all-channel animation started; visible output still requires operator confirmation.",
    }


@router.post("/pattern/run")
async def run_led_pattern(request: Request, payload: LEDPatternRequest) -> Dict[str, Any]:
    require_scope(request, "state")
    animation = {
        "idle_pulse": "slowfadeupdown.lwax",
        "breathe": "slowfadeupdown.lwax",
        "rainbow": "random.lwax",
        "chase": "3forsweep.lwax",
        "knight_rider": "3backsweep.lwax",
    }.get(payload.pattern)
    if animation is None:
        raise HTTPException(status_code=400, detail=f"Unsupported commercial LEDBlinky pattern '{payload.pattern}'")

    async with _marry_lifecycle_lock:
        if _marry_state:
            return {
                "status": "suppressed",
                "pattern": payload.pattern,
                "authority": "cabinet_marry",
                "hardware_effects": False,
                "message": "Speaking-light output is suppressed while cabinet marry owns the LEDs.",
            }
        try:
            with led_mutation_scope(
                Path(request.app.state.drive_root),
                purpose="Speaking-light pattern run",
            ):
                if LEDCalibrationService.get_status().is_active:
                    raise HTTPException(
                        status_code=409,
                        detail="Speaking-light output is unavailable while LED calibration is active.",
                    )
                result = await BlinkyProcessManager.get_instance().play_animation(animation)
                if not result.get("success"):
                    raise HTTPException(status_code=502, detail=result.get("message"))
                return {
                    "status": "playing",
                    "pattern": payload.pattern,
                    "animation": animation,
                    "authority": "commercial_ledblinky",
                }
        except LEDMutationLockError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/pattern/clear")
async def clear_led_pattern(request: Request) -> Dict[str, Any]:
    require_scope(request, "state")

    async with _marry_lifecycle_lock:
        if _marry_state:
            return {
                "status": "suppressed",
                "authority": "cabinet_marry",
                "hardware_effects": False,
                "message": "Speaking-light cleanup is suppressed while cabinet marry owns the LEDs.",
            }
        try:
            with led_mutation_scope(
                Path(request.app.state.drive_root),
                purpose="Speaking-light pattern clear",
            ):
                if LEDCalibrationService.get_status().is_active:
                    raise HTTPException(
                        status_code=409,
                        detail="Speaking-light cleanup is unavailable while LED calibration is active.",
                    )
                result = await BlinkyProcessManager.get_instance().stop_effects(
                    _mapped_controller_ids(request)
                )
                if not result.get("success"):
                    raise HTTPException(status_code=502, detail=result.get("message"))
                return {"status": "cleared", "authority": "commercial_ledblinky", **result}
        except LEDMutationLockError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc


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
    discovery = registry.get("discovery") or []
    return {
        "devices": devices,
        "count": len(devices),
        "physical_boards": discovery,
        "physical_board_count": len(discovery),
        "simulation_mode": registry.get("simulation_mode", True),
        "physical_output_authority": "commercial_ledblinky",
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
    # Expose HID library availability for clone validation (Golden Drive requirement)
    try:
        import hid
        status["hidapi_available"] = hid is not None
    except ImportError:
        status["hidapi_available"] = False
    if status.get("registry", {}).get("simulation_mode"):
        status.setdefault(
            "message",
            "Custom LED engine is simulated; commercial LEDBlinky owns physical output",
        )
    status["physical_output_authority"] = "commercial_ledblinky"
    return status


@router.get("/device-doctor/status")
async def get_led_device_doctor_status(request: Request) -> Dict[str, Any]:
    require_scope(request, "state")
    return await LEDDeviceDoctorService(Path(request.app.state.drive_root)).status()


@router.post("/device-doctor/repair")
async def repair_led_device_doctor(request: Request) -> Dict[str, Any]:
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.device_doctor.repair")
    service = LEDDeviceDoctorService(Path(request.app.state.drive_root))
    async with _exclusive_ledblinky_mutation(
        request,
        action="LEDBlinky device repair",
    ):
        try:
            return await service.repair()
        except LEDDeviceDoctorError as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail={"error": exc.code, "message": exc.message},
            ) from exc


@router.get("/appliance-readiness")
async def get_led_appliance_readiness(request: Request) -> Dict[str, Any]:
    require_scope(request, "state")
    return await _led_appliance_readiness_payload(request)


@router.get("/diagnostics/playbook")
async def get_led_technician_playbook(request: Request) -> Dict[str, Any]:
    """Aggregate existing read-only checks without flashing or mutating hardware."""
    require_scope(request, "state")
    readiness = await _led_appliance_readiness_payload(request)
    channels = _channel_mapping_service_from_request(request).load_channels()
    doctor = readiness.get("device_doctor") or {}
    export = readiness.get("ledblinky_export") or {}
    engine = readiness.get("engine") or {}
    faults: List[Dict[str, Any]] = []
    actions: List[Dict[str, Any]] = []

    def add_fault(code: str, message: str, capability_id: Optional[str] = None) -> None:
        faults.append({"code": code, "message": message})
        if capability_id and not any(item["capability_id"] == capability_id for item in actions):
            actions.append(
                {
                    "capability_id": capability_id,
                    "reason": message,
                    "confirmation_required": True,
                }
            )

    if not (doctor.get("commercial_ledblinky") or {}).get("exists"):
        add_fault("commercial_engine_missing", "Commercial LEDBlinky is not installed at the configured path.")
    if doctor.get("repair_available"):
        add_fault(
            "device_configuration_repair_available",
            "Device Doctor found a repairable commercial LEDBlinky configuration issue.",
            "led.device_doctor.repair",
        )
    if not channels:
        add_fault(
            "channel_map_empty",
            "No calibrated LED channels are stored.",
            "led.channel.apply",
        )
    if not (export.get("validation") or {}).get("valid"):
        add_fault(
            "vendor_export_invalid",
            "LEDBlinkyInputMap.xml is missing or invalid.",
            "led.blinky_export.sync",
        )
    if engine.get("last_error"):
        add_fault("engine_error", f"The simulated AA engine reports: {engine['last_error']}")

    actions.append(
        {
            "capability_id": "led.roll_call",
            "reason": "Run only when an operator is present to identify physical channels visually.",
            "confirmation_required": True,
            "guidance_only": True,
        }
    )
    return {
        "status": "faults_found" if faults else "healthy",
        "summary": (
            f"Technician playbook found {len(faults)} software fault(s)."
            if faults
            else "Technician playbook found no software faults; physical illumination still needs operator proof."
        ),
        "checks": {
            "channels": {"count": len(channels), "ready": bool(channels)},
            "blinky_export": export,
            "device_doctor": doctor,
            "engine_health": engine,
            "appliance_readiness": {
                "status": readiness.get("status"),
                "game_lighting_ready": readiness.get("game_lighting_ready"),
            },
            "roll_call": {"executed": False, "mode": "operator_guidance_only"},
        },
        "faults": faults,
        "recommended_actions": actions,
        "physical_validation_status": "operator_confirmation_required",
    }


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
    require_scope(request, "state")
    controller_ids = _mapped_controller_ids(request)
    if not controller_ids:
        raise HTTPException(
            status_code=409,
            detail="No mapped LED controllers are available for roll call. No physical command was issued.",
        )

    manager = BlinkyProcessManager.get_instance()
    if not manager.is_available:
        raise HTTPException(status_code=503, detail=f"LEDBlinky.exe not found at {manager.executable_path}")

    events: List[Dict[str, Any]] = []
    cleanup_result: Dict[str, Any] = {}
    try:
        for controller_id in controller_ids:
            for port in range(1, payload.max_channels + 1):
                result = await BlinkyService.flash_port(
                    port=port,
                    intensity=payload.intensity,
                    duration_ms=payload.dwell_ms,
                    controller_id=controller_id,
                )
                events.append(
                    {
                        "controller_id": controller_id,
                        "port": port,
                        "channel": port,
                        "command_success": bool(result.get("success")),
                        "message": result.get("message"),
                    }
                )
    finally:
        cleanup_result = await BlinkyService.all_off(controller_ids)

    attempted_endpoints = [
        {"controller_id": event["controller_id"], "port": event["port"]}
        for event in events
    ]
    exercised_endpoints = [
        {"controller_id": event["controller_id"], "port": event["port"]}
        for event in events
        if event["command_success"]
    ]
    output_commands_succeeded = bool(events) and len(exercised_endpoints) == len(events)
    cleanup_succeeded = bool(cleanup_result.get("success"))
    command_success = output_commands_succeeded and cleanup_succeeded
    return {
        "status": "complete" if command_success else "command_failed",
        "command_success": command_success,
        "controller_ids": controller_ids,
        "controllers_tested": len(controller_ids),
        "ports_per_controller": payload.max_channels,
        "channels_tested": len(events),
        "attempted_endpoints": attempted_endpoints,
        "exercised_endpoints": exercised_endpoints,
        "events": events,
        "cleanup": {
            "controller_ids": controller_ids,
            "success": cleanup_succeeded,
            "message": cleanup_result.get("message"),
        },
        "physical_validation_status": "operator_confirmation_required",
        "authority": "commercial_ledblinky",
    }


@router.get("/calibration-proof")
async def get_led_calibration_proof(request: Request) -> Dict[str, Any]:
    require_scope(request, "state")
    boards = await LEDDeviceDoctorService(Path(request.app.state.drive_root)).detect_boards()
    return _calibration_proof_service_from_request(request).status(
        [board.as_dict() for board in boards]
    )


@router.post("/calibration-proof/confirm")
async def confirm_led_calibration_proof(
    request: Request,
    payload: LEDCalibrationProofConfirmPayload,
) -> Dict[str, Any]:
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.calibration_proof.confirm")
    boards = await LEDDeviceDoctorService(Path(request.app.state.drive_root)).detect_boards()
    try:
        return _calibration_proof_service_from_request(request).confirm(
            [board.as_dict() for board in boards],
            observed=payload.observed_visible_output,
            operator_note=payload.operator_note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/diagnostics/proof/pulse")
async def pulse_led_diagnostic_proof(
    request: Request,
    payload: LEDDiagnosticProofPulsePayload,
) -> Dict[str, Any]:
    require_scope(request, "state")
    return await _diagnostic_proof_service_from_request(request).pulse(
        payload.logical_button,
        duration_ms=payload.duration_ms,
        intensity=payload.intensity,
    )


@router.post("/diagnostics/proof/result")
async def record_led_diagnostic_proof_result(
    request: Request,
    payload: LEDDiagnosticProofResultPayload,
) -> Dict[str, Any]:
    require_scope(request, "state")
    return _diagnostic_proof_service_from_request(request).record_result(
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
    require_scope(request, "state")
    return _diagnostic_proof_service_from_request(request).history(
        logical_button=logical_button,
        limit=limit,
    )


@router.get("/engine-health")
async def get_led_engine_health(request: Request) -> Dict[str, Any]:
    require_scope(request, "state")
    engine = get_led_engine(request.app.state)
    snapshot = await engine.health_snapshot()
    registry = _ws_registry(request.app.state)
    clients = registry.get("clients", {})
    snapshot["ws_clients"] = list(clients.values())
    snapshot["ws_client_count"] = len(clients)
    snapshot["physical_output_authority"] = "commercial_ledblinky"
    return snapshot


@router.get("/ownership-status")
async def get_led_ownership_status(request: Request) -> Dict[str, Any]:
    require_scope(request, "state")
    engine = await get_led_engine(request.app.state).health_snapshot()
    commercial = BlinkyProcessManager.get_instance().get_status()
    return {
        "physical_output_authority": "commercial_ledblinky",
        "custom_engine": {
            "mode": "simulation" if engine.get("simulation_mode", True) else "hardware",
            "simulation_mode": engine.get("simulation_mode", True),
            "running": engine.get("running"),
            "queue_depth": engine.get("queue_depth"),
            "writable_physical_driver": not engine.get("simulation_mode", True),
        },
        "commercial_blinky": commercial,
        "conflict_risk": {
            "level": "low" if engine.get("simulation_mode", True) else "high",
            "reasons": (
                []
                if engine.get("simulation_mode", True)
                else ["Custom and commercial physical output paths are both active."]
            ),
        },
    }


@router.post("/design/remember-game")
async def remember_led_design_for_game(
    request: Request,
    payload: LEDDesignRememberGamePayload,
) -> Dict[str, Any]:
    # The confirmed transaction is the remember_game_design_binding audit event.
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.design.remember_game")
    assignment_service = _assignment_service_from_request(request)
    if payload.preview_id:
        try:
            return assignment_service.apply_preview(
                preview_id=payload.preview_id,
                confirmed=payload.confirmed,
                updated_by=request.headers.get("x-device-id", "unknown"),
                expected_kind="game",
                expected_identity={
                    "game_id": payload.game_id,
                    "user_profile_id": payload.user_profile_id or "default",
                },
            )
        except (LEDLightingAssignmentError, LEDVendorControlGroupError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    game = await _resolve_game_metadata(payload.game_id)
    profile_payload = payload.profile.model_dump(exclude={"dry_run"})
    profile_payload["scope"] = "game"
    profile_payload["game"] = profile_payload.get("game") or game.get("title") or "Unknown"
    profile_payload["metadata"] = {
        **(profile_payload.get("metadata") or {}),
        "source": "led-blinky-designer",
        "target_game_id": game["id"],
        "target_game_title": game.get("title") or "Unknown",
        "target_platform": game.get("platform") or "Unknown",
    }

    mapping_service = _service_from_request(request)
    preview_result = mapping_service.preview(profile_payload)
    preview = preview_result.response
    if preview["missing_buttons"]:
        raise HTTPException(status_code=422, detail={"missing_buttons": preview["missing_buttons"]})
    try:
        result = assignment_service.create_game_preview(
            game=game,
            profile_name=preview["profile_name"],
            user_profile_id=payload.user_profile_id,
            user_profile_name=payload.user_profile_name,
            operation="apply",
            profile_preview=preview_result,
        )
    except (LEDLightingAssignmentError, LEDVendorControlGroupError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    result["preview"] = preview
    result["target_file"] = preview_result.target_file
    return result


@router.post("/game-profile/preview")
async def preview_led_game_profile(
    request: Request,
    payload: LEDGameProfileBindingPayload,
) -> Dict[str, Any]:
    """Preview the LED profile that would be bound to a LaunchBox game."""
    require_scope(request, "config")
    game = await _resolve_game_metadata(payload.game_id)
    mapping_service = _service_from_request(request)
    profile_doc = mapping_service.load_profile_document(payload.profile_name)
    preview_result = mapping_service.preview(profile_doc["document"])
    preview = preview_result.response
    try:
        result = _assignment_service_from_request(request).create_game_preview(
            game=game,
            profile_name=payload.profile_name,
            user_profile_id=payload.user_profile_id,
            user_profile_name=payload.user_profile_name,
            operation="apply",
        )
    except (LEDLightingAssignmentError, LEDVendorControlGroupError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    result.update(_binding_preview_response(game, payload.profile_name, preview, profile_doc["path"]))
    return result


@router.post("/game-profile/apply")
async def apply_led_game_profile(
    request: Request,
    payload: LEDGameProfileBindingPayload,
) -> Dict[str, Any]:
    """Bind an LED profile to a LaunchBox game."""
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.game_profile.apply")
    if not payload.preview_id:
        raise HTTPException(status_code=409, detail="Preview this game lighting before confirming it")
    try:
        return _assignment_service_from_request(request).apply_preview(
            preview_id=payload.preview_id,
            confirmed=payload.confirmed,
            updated_by=request.headers.get("x-device-id", "unknown"),
            expected_kind="game",
            expected_identity={
                "game_id": payload.game_id,
                "user_profile_id": payload.user_profile_id or "default",
            },
        )
    except (LEDLightingAssignmentError, LEDVendorControlGroupError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.delete("/game-profile")
async def delete_led_game_profile(
    request: Request,
    game_id: str,
    user_profile_id: Optional[str] = None,
    user_profile_name: Optional[str] = None,
    preview_id: Optional[str] = None,
    confirmed: bool = False,
) -> Dict[str, Any]:
    """Remove a stored LED profile binding for a LaunchBox game."""
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.game_profile.delete")
    service = _assignment_service_from_request(request)
    try:
        if preview_id:
            return service.apply_preview(
                preview_id=preview_id,
                confirmed=confirmed,
                updated_by=request.headers.get("x-device-id", "unknown"),
                expected_kind="game",
                expected_identity={
                    "game_id": game_id,
                    "user_profile_id": user_profile_id or "default",
                },
            )
        game = await _resolve_game_metadata(game_id)
        return service.create_game_preview(
            game=game,
            profile_name=None,
            user_profile_id=user_profile_id,
            user_profile_name=user_profile_name,
            operation="remove",
        )
    except (LEDLightingAssignmentError, LEDVendorControlGroupError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/platform-schemes")
async def list_led_platform_schemes(
    request: Request,
    user_profile_id: Optional[str] = None,
) -> Dict[str, Any]:
    require_scope(request, "state")
    return _assignment_service_from_request(request).list_platform_schemes(user_profile_id)


@router.post("/platform-scheme/preview")
async def preview_led_platform_scheme(
    request: Request,
    payload: LEDPlatformSchemePayload,
) -> Dict[str, Any]:
    require_scope(request, "config")
    try:
        return _assignment_service_from_request(request).create_platform_preview(
            platform=payload.platform,
            profile_name=payload.profile_name,
            user_profile_id=payload.user_profile_id,
            user_profile_name=payload.user_profile_name,
            operation=payload.operation,
        )
    except (LEDLightingAssignmentError, LEDVendorControlGroupError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/platform-scheme/apply")
async def apply_led_platform_scheme(
    request: Request,
    payload: LEDPlatformSchemePayload,
) -> Dict[str, Any]:
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.platform_scheme.apply")
    if not payload.preview_id:
        raise HTTPException(status_code=409, detail="Preview this platform lighting before confirming it")
    try:
        return _assignment_service_from_request(request).apply_preview(
            preview_id=payload.preview_id,
            confirmed=payload.confirmed,
            updated_by=request.headers.get("x-device-id", "unknown"),
            expected_kind="platform",
            expected_identity={
                "platform": payload.platform,
                "user_profile_id": payload.user_profile_id or "default",
            },
        )
    except (LEDLightingAssignmentError, LEDVendorControlGroupError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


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
# No input detection needed - LED-Wiz only outputs, GUI click is the input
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
    No input detection needed - just GUI clicks.
    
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
    _reject_blinky_voice_write(request, "led.click_to_map.save")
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



def _get_led_input_detection_service(request: Request):
    """Get the input detection service - REUSES Controller's instance for sharing pynput listener.
    
    This is read-only usage - LED wizard does NOT write to controls.json.
    """
    from pathlib import Path
    # Import Controller's input detection service to reuse the same pynput listener
    from .chuck_hardware import get_input_detection_service as get_controller_service
    
    # Reuse Controller's input detection service (same pynput listener)
    try:
        return get_controller_service(request)
    except Exception as e:
        logger.warning("[LEDLearnWizard] Could not get controller service, creating standalone: %s", e)
        # Fallback: create standalone service if controller import fails
        from ..services.chuck.input_detector import InputDetectionService
        attr = "_led_input_detection_service"
        service = getattr(request.app.state, attr, None)
        if service is None:
            drive_root: Path = request.app.state.drive_root
            service = InputDetectionService(board_type="generic", drive_root=drive_root)
            setattr(request.app.state, attr, service)
        return service


@router.post("/learn-wizard/start")
async def start_led_learn_wizard(
    request: Request,
    players: int = 2,
    skip_trackball: bool = False,
) -> Dict[str, Any]:
    """Start the LED Learn Wizard to map physical buttons to LED channels.
    
    Uses Controller input detection (read-only) to capture button presses.
    Flashes LED channels during calibration so user knows which LED to map.
    Stores mappings in led_channels.json (separate from color profiles).
    
    Args:
        players: Number of players (2 or 4)
        skip_trackball: If True, skip trackball detection step
    """
    require_scope(request, "config")
    global _led_wizard_state, _led_wizard_latest_input
    
    # Select sequence based on player count
    sequence = LED_WIZARD_SEQUENCE_4P if players == 4 else LED_WIZARD_SEQUENCE_2P
    
    # Start a calibration session for flashing LEDs
    sessions = _calibration_sessions(request.app.state)
    token = uuid4().hex
    now = datetime.utcnow()
    sessions[token] = {"token": token, "started_at": now.isoformat()}
    
    # Initialize wizard state
    _led_wizard_state = {
        "sequence": sequence,
        "players": players,
        "current_index": 0,
        "current_channel": 1,  # Start with LED channel 1
        "captures": {},  # {logical_button: {channel, device_id, input_key}}
        "token": token,
        "started_at": now.isoformat(),
        "skip_trackball": skip_trackball,
        "trackball_detected": None,
    }
    _led_wizard_latest_input = None
    
    # Get input detection service (read-only reuse of Controller's detector)
    service = _get_led_input_detection_service(request)
    service.set_learn_mode(True)
    
    # Register handler to capture raw inputs
    def capture_led_wizard_input(keycode: str) -> None:
        global _led_wizard_latest_input
        _led_wizard_latest_input = keycode
        logger.info("[LEDLearnWizard] Captured input: %s", keycode)
    
    service._raw_handlers.clear()
    service.register_raw_handler(capture_led_wizard_input)
    service.start_listening()
    logger.info("[LEDLearnWizard] Started input detection for LED calibration")
    
    # Get first control to map
    first_control = sequence[0] if sequence else "p1.button1"
    display_name = LED_CONTROL_DISPLAY_NAMES.get(first_control, first_control)
    
    # Flash the first LED channel
    try:
        await _flash_led_channel(
            request,
            device_id="ledwiz_0",  # Default device
            channel=1,
            logical_button=first_control,
            color="#00FF00",  # Green flash
            duration_ms=1000,
        )
    except Exception as e:
        logger.warning("[LEDLearnWizard] Could not flash LED: %s", e)
    
    return {
        "status": "started",
        "token": token,
        "players": players,
        "current_control": first_control,
        "current_channel": 1,
        "current_index": 0,
        "total_controls": len(sequence),
        "display_name": display_name,
        "chuck_prompt": f"Press {display_name} now! The LED for this button is flashing green.",
        "skip_trackball": skip_trackball,
    }


@router.get("/learn-wizard/status")
async def get_led_learn_wizard_status(request: Request) -> Dict[str, Any]:
    """Poll for LED Learn Wizard status and any captured input.
    
    Frontend polls this to detect when user presses a button.
    Returns captured_input when a button press is detected.
    """
    require_scope(request, "state")
    
    if not _led_wizard_state:
        return {"status": "not_started"}
    
    current_index = _led_wizard_state.get("current_index", 0)
    sequence = _led_wizard_state.get("sequence", [])
    current_channel = _led_wizard_state.get("current_channel", 1)
    
    if current_index >= len(sequence):
        return {
            "status": "complete",
            "captures": _led_wizard_state.get("captures", {}),
            "chuck_prompt": "All done! Your LED channels are mapped. Click Save to persist.",
            "total_mapped": len(_led_wizard_state.get("captures", {})),
        }
    
    current_control = sequence[current_index]
    display_name = LED_CONTROL_DISPLAY_NAMES.get(current_control, current_control)
    
    return {
        "status": "waiting",
        "current_control": current_control,
        "current_channel": current_channel,
        "current_index": current_index,
        "total_controls": len(sequence),
        "captured_input": _led_wizard_latest_input,
        "captures": _led_wizard_state.get("captures", {}),
        "display_name": display_name,
        "trackball_detected": _led_wizard_state.get("trackball_detected"),
    }


@router.post("/learn-wizard/confirm")
async def confirm_led_learn_capture(request: Request) -> Dict[str, Any]:
    """Confirm the captured input for the current LED control and advance.
    
    Maps the current logical button to the current LED channel.
    Advances to the next button in the sequence.
    """
    require_scope(request, "config")
    global _led_wizard_latest_input
    
    if not _led_wizard_state:
        raise HTTPException(status_code=400, detail="LED wizard not started")
    
    if not _led_wizard_latest_input:
        raise HTTPException(status_code=400, detail="No input captured yet - press a button first")
    
    current_index = _led_wizard_state.get("current_index", 0)
    sequence = _led_wizard_state.get("sequence", [])
    current_channel = _led_wizard_state.get("current_channel", 1)
    
    if current_index >= len(sequence):
        return {
            "status": "complete",
            "captures": _led_wizard_state.get("captures", {}),
        }
    
    current_control = sequence[current_index]
    
    # Record the mapping (logical button -> LED channel + input key)
    _led_wizard_state["captures"][current_control] = {
        "channel": current_channel,
        "device_id": "ledwiz_0",  # Default LED-Wiz device
        "input_key": _led_wizard_latest_input,
    }
    
    # Advance to next control
    _led_wizard_state["current_index"] = current_index + 1
    _led_wizard_state["current_channel"] = current_channel + 1
    _led_wizard_latest_input = None  # Clear for next capture
    
    new_index = _led_wizard_state["current_index"]
    if new_index >= len(sequence):
        return {
            "status": "complete",
            "captures": _led_wizard_state.get("captures", {}),
            "chuck_prompt": "All done! Click Save to persist your LED mappings.",
        }
    
    # Get next control
    next_control = sequence[new_index]
    display_name = LED_CONTROL_DISPLAY_NAMES.get(next_control, next_control)
    
    # Flash the next LED channel
    try:
        await _flash_led_channel(
            request,
            device_id="ledwiz_0",
            channel=_led_wizard_state["current_channel"],
            logical_button=next_control,
            color="#00FF00",
            duration_ms=1000,
        )
    except Exception as e:
        logger.warning("[LEDLearnWizard] Could not flash LED: %s", e)
    
    return {
        "status": "waiting",
        "next_control": next_control,
        "current_index": new_index,
        "current_channel": _led_wizard_state["current_channel"],
        "total_controls": len(sequence),
        "captures": _led_wizard_state.get("captures", {}),
        "display_name": display_name,
        "chuck_prompt": f"Got it! Now press {display_name}.",
    }


@router.post("/learn-wizard/skip")
async def skip_led_learn_control(request: Request) -> Dict[str, Any]:
    """Skip the current control and move to next."""
    require_scope(request, "config")
    global _led_wizard_latest_input
    
    if not _led_wizard_state:
        raise HTTPException(status_code=400, detail="LED wizard not started")
    
    current_index = _led_wizard_state.get("current_index", 0)
    sequence = _led_wizard_state.get("sequence", [])
    
    # Advance without recording
    _led_wizard_state["current_index"] = current_index + 1
    _led_wizard_state["current_channel"] = _led_wizard_state.get("current_channel", 1) + 1
    _led_wizard_latest_input = None
    
    new_index = _led_wizard_state["current_index"]
    if new_index >= len(sequence):
        return {
            "status": "complete",
            "captures": _led_wizard_state.get("captures", {}),
        }
    
    next_control = sequence[new_index]
    display_name = LED_CONTROL_DISPLAY_NAMES.get(next_control, next_control)
    
    return {
        "status": "waiting",
        "next_control": next_control,
        "current_index": new_index,
        "display_name": display_name,
        "chuck_prompt": f"Skipped. Now press {display_name}.",
    }


@router.post("/learn-wizard/save")
async def save_led_learn_wizard(request: Request) -> Dict[str, Any]:
    """Persist LED Learn Wizard captures to led_channels.json with Backup + Log.
    
    Only writes LED channel mappings. Does NOT modify:
    - Controller mappings (controls.json)
    - LED color profiles
    """
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.learn_wizard.save")
    global _led_wizard_state, _led_wizard_latest_input
    
    if not _led_wizard_state or not _led_wizard_state.get("captures"):
        raise HTTPException(status_code=400, detail="No LED mappings to save")
    
    captures = _led_wizard_state["captures"]
    
    # Build channel mapping document
    channel_service = _channel_mapping_service_from_request(request)
    document = channel_service.load_document()
    
    for logical_button, capture in captures.items():
        document = channel_service.set_mapping(
            logical_button,
            capture["device_id"],
            capture["channel"],
            document=document,
        )
    
    # Apply with backup
    result = channel_service.apply(document, dry_run=False, request=request)
    
    # Stop input detection
    try:
        service = _get_led_input_detection_service(request)
        service.set_learn_mode(False)
        service.stop_listening()
    except Exception as e:
        logger.warning("[LEDLearnWizard] Could not stop input detection: %s", e)
    
    # Clean up wizard state
    saved_count = len(captures)
    token = _led_wizard_state.get("token")
    _led_wizard_state = {}
    _led_wizard_latest_input = None
    
    # End calibration session
    if token:
        sessions = _calibration_sessions(request.app.state)
        sessions.pop(token, None)
    
    logger.info("[LEDLearnWizard] Saved %d LED channel mappings", saved_count)
    
    return {
        "status": "saved",
        "total_mapped": saved_count,
        "target_file": result.get("target_file"),
        "backup_path": result.get("backup_path"),
        "chuck_prompt": f"Saved {saved_count} LED channel mappings!",
    }


@router.post("/learn-wizard/stop")
async def stop_led_learn_wizard(request: Request) -> Dict[str, Any]:
    """Cancel the LED Learn Wizard without saving."""
    require_scope(request, "config")
    global _led_wizard_state, _led_wizard_latest_input
    
    token = _led_wizard_state.get("token") if _led_wizard_state else None
    captures_count = len(_led_wizard_state.get("captures", {})) if _led_wizard_state else 0
    
    # Stop input detection
    try:
        service = _get_led_input_detection_service(request)
        service.set_learn_mode(False)
        service.stop_listening()
    except Exception as e:
        logger.warning("[LEDLearnWizard] Could not stop input detection: %s", e)
    
    # End calibration session
    if token:
        sessions = _calibration_sessions(request.app.state)
        sessions.pop(token, None)
    
    _led_wizard_state = {}
    _led_wizard_latest_input = None
    
    return {
        "status": "stopped",
        "discarded_captures": captures_count,
        "chuck_prompt": "LED calibration cancelled. No changes saved.",
    }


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
    """Turn all LEDs off using LEDBlinky.exe Command 5."""
    require_scope(request, "config")
    
    result = await BlinkyService.all_off(_mapped_controller_ids(request))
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
    model_config = ConfigDict(extra="allow", populate_by_name=True)
    
    # Primary fields (from plugin)
    rom: Optional[str] = Field(
        default=None,
        max_length=512,
        validation_alias=AliasChoices("rom", "rom_name", "romName", "game_rom"),
    )
    emulator: Optional[str] = Field(default=None, max_length=64)
    emulatorId: Optional[str] = Field(
        default=None,
        max_length=128,
        validation_alias=AliasChoices("emulatorId", "emulator_id"),
    )
    platform: Optional[str] = Field(default=None, max_length=128)
    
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
        """Return the raw identifier; route resolution converts it to a ROM alias."""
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


def _rom_alias_from_game(game: Any) -> str:
    for attr in ("rom_path", "application_path"):
        rom = _rom_alias_from_value(getattr(game, attr, None))
        if rom:
            return rom
    return ""


def _commercial_scope_slug(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").casefold()).strip("_")


def _commercial_game_target(game: Any, drive_root: Path) -> Dict[str, str]:
    rom = _rom_alias_from_game(game)
    platform = _clean_blinky_text(getattr(game, "platform", None))
    emulator = LaunchBoxEmulatorResolver(drive_root).resolve(
        emulator_id=getattr(game, "emulator_id", None),
        platform=platform,
    )
    title = _clean_blinky_text(getattr(game, "title", None))
    if not rom or not platform or not emulator or not title:
        raise CommercialPreferenceError(
            "LaunchBox metadata did not resolve to a complete commercial target"
        )
    return {
        "lane": "MAME" if emulator.casefold() == "mame" else "OTHER",
        "rom": rom,
        "title": title,
        "emulator": emulator,
    }


def _resolve_commercial_publication_targets(
    drive_root: Path,
    scope: Dict[str, str],
) -> List[Dict[str, str]]:
    kind = str(scope.get("kind") or "").strip().casefold()
    scope_id = str(scope.get("id") or "").strip()
    if kind == "game":
        if not _looks_like_launchbox_guid(scope_id):
            raise CommercialPreferenceError(
                "Game-scoped commercial preferences require an exact LaunchBox game id"
            )
        game = parser.get_game_by_id(scope_id)
        if game is None:
            raise CommercialPreferenceError(
                "The LaunchBox game target is not installed on this cabinet"
            )
        return [_commercial_game_target(game, drive_root)]

    if kind == "family" and _commercial_scope_slug(scope_id) == "neo_geo":
        catalog = NaturalFitService(drive_root)._neo_geo_catalog()
        if not catalog:
            raise CommercialPreferenceError(
                "The installed Neo Geo catalog is unavailable on this cabinet"
            )
        targets = [
            {
                "lane": "MAME",
                "rom": str(game.get("rom") or "").strip(),
                "title": str(game.get("title") or "").strip(),
                "emulator": "MAME",
            }
            for game in catalog
        ]
    elif kind in {"family", "platform"}:
        requested_slug = _commercial_scope_slug(scope_id)
        platforms = {
            str(platform).strip()
            for platform in parser.get_platforms()
            if _commercial_scope_slug(platform) == requested_slug
        }
        if len(platforms) != 1:
            raise CommercialPreferenceError(
                "The commercial platform target is missing or ambiguous"
            )
        platform = next(iter(platforms))
        games = [
            game
            for game in parser.get_all_games()
            if str(getattr(game, "platform", "") or "").strip().casefold()
            == platform.casefold()
        ]
        if not games or len(games) > 2000:
            raise CommercialPreferenceError(
                "The commercial platform target has no safe bounded game catalog"
            )
        targets = [_commercial_game_target(game, drive_root) for game in games]
    else:
        raise CommercialPreferenceError(
            "Commercial publication targets require game, family, or platform scope"
        )

    deduped: Dict[tuple[str, str], Dict[str, str]] = {}
    for target in targets:
        if not target["rom"] or not target["title"]:
            raise CommercialPreferenceError(
                "Commercial target resolution returned incomplete LaunchBox metadata"
            )
        key = (target["lane"], target["rom"].casefold())
        existing = deduped.get(key)
        if existing is not None and existing != target:
            raise CommercialPreferenceError(
                "Commercial target resolution found conflicting ROM metadata"
            )
        deduped[key] = target
    return [deduped[key] for key in sorted(deduped)]


def _commercial_preference_id(kind: str, scope_id: str) -> str:
    safe_id = _commercial_scope_slug(scope_id)
    return f"design_{kind}_{safe_id}"[:200].rstrip("_")


def _ground_commercial_proposal(
    drive_root: Path,
    proposal: Dict[str, Any],
) -> Dict[str, Any]:
    grounded = json.loads(json.dumps(proposal))
    scope = grounded.get("scope")
    if not isinstance(scope, dict):
        raise CommercialPreferenceError("Commercial proposal scope is invalid")
    kind = str(scope.get("kind") or "").strip().casefold()
    scope_id = str(scope.get("id") or "").strip()
    if kind == "global":
        expected_id = _commercial_preference_id("global", "cabinet_default")
        expected_label = "Cabinet default"
    elif kind == "game":
        if not _looks_like_launchbox_guid(scope_id):
            raise CommercialPreferenceError(
                "Game-scoped commercial preferences require an exact LaunchBox game id"
            )
        game = parser.get_game_by_id(scope_id)
        if game is None:
            raise CommercialPreferenceError(
                "The LaunchBox game target is not installed on this cabinet"
            )
        expected_id = _commercial_preference_id(kind, scope_id)
        expected_label = _clean_blinky_text(getattr(game, "title", None))
    elif kind == "family" and _commercial_scope_slug(scope_id) == "neo_geo":
        expected_id = _commercial_preference_id(kind, "neo_geo")
        expected_label = "Neo Geo games"
    elif kind in {"family", "platform"}:
        requested_slug = _commercial_scope_slug(scope_id)
        platforms = {
            str(platform).strip()
            for platform in parser.get_platforms()
            if _commercial_scope_slug(platform) == requested_slug
        }
        if len(platforms) != 1:
            raise CommercialPreferenceError(
                "The commercial platform target is missing or ambiguous"
            )
        platform = next(iter(platforms))
        expected_id = _commercial_preference_id(kind, requested_slug)
        expected_label = f"{platform} games"
    else:
        raise CommercialPreferenceError("Commercial proposal scope is unsupported")
    if grounded.get("preference_id") != expected_id:
        raise CommercialPreferenceError(
            "Commercial proposal preference_id is not derived from its trusted scope"
        )
    scope["label"] = expected_label
    return grounded


def _commercial_coordinator(request: Request) -> CommercialPreferenceCoordinator:
    drive_root = Path(request.app.state.drive_root).resolve()
    current = getattr(request.app.state, "blinky_commercial_coordinator", None)
    if (
        isinstance(current, CommercialPreferenceCoordinator)
        and current.drive_root == drive_root
    ):
        return current
    run_commands = {
        "UseRunExternalApps": "1",
        "RunGameStartCommand": (
            "http://127.0.0.1:8787/api/local/blinky/runtime/game-start"
            "?token={runtime_token}&game=~game~&system=~system~"
        ),
        "RunGameQuitCommand": (
            "http://127.0.0.1:8787/api/local/blinky/runtime/game-quit"
            "?token={runtime_token}"
        ),
    }
    coordinator = CommercialPreferenceCoordinator(
        drive_root,
        publication_target_resolver=lambda scope: (
            _resolve_commercial_publication_targets(drive_root, dict(scope))
        ),
        managed_run_commands=run_commands,
    )
    request.app.state.blinky_commercial_coordinator = coordinator
    return coordinator


PHYSICAL_TRY_SECONDS = 15
PHYSICAL_TRY_RESTORE_MESSAGE = (
    "On stop or expiry, the backend stops the temporary animation and "
    "resets LEDBlinky with Command 15 DEFAULT/MAME, then applies the complete "
    "neutral palette directly through the authoritative wizard RGB legend. "
    "That restores the cabinet default, not an exact pre-Try hardware snapshot. "
    "SingleLoop prevents an abandoned effect from looping forever but does "
    "not itself prove neutral restoration."
)


async def _require_no_active_physical_try(
    manager: BlinkyProcessManager,
    *,
    action: str,
) -> None:
    """Block vendor writes before they can invalidate Try restore intent."""
    try:
        allowed, message = await manager.external_mutation_allowed()
    except Exception as exc:
        raise HTTPException(
            status_code=409,
            detail=f"{action} refused because physical Try state is unreadable.",
        ) from exc
    if not allowed:
        raise HTTPException(status_code=409, detail=message)


@asynccontextmanager
async def _exclusive_ledblinky_mutation(
    request: Request,
    *,
    action: str,
):
    """Hold the shared mutex across the Try check and complete mutation."""

    manager = BlinkyProcessManager.get_instance()
    try:
        with led_mutation_scope(
            Path(request.app.state.drive_root),
            purpose=action,
        ):
            await _require_no_active_physical_try(manager, action=action)
            yield manager
    except LEDMutationLockError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


async def _acquire_native_tool_lease(
    request: Request,
    *,
    action: str,
):
    """Keep the shared mutation mutex until a native vendor tool exits."""

    try:
        lease = acquire_led_mutation_lease(
            Path(request.app.state.drive_root),
            purpose=action,
        )
    except LEDMutationLockError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    try:
        await _require_no_active_physical_try(
            BlinkyProcessManager.get_instance(),
            action=action,
        )
        return lease
    except Exception:
        lease.release()
        raise


async def _release_native_tool_lease_after_exit(process: Any, lease: Any) -> None:
    try:
        await asyncio.to_thread(process.wait)
    finally:
        lease.release()


def _physical_try_canonical_pid(manager_status: Any) -> int:
    if not isinstance(manager_status, dict):
        raise CommercialPreferenceError(
            "Physical Try requires readable LEDBlinky process state"
        )
    canonical = manager_status.get("canonical_processes")
    if not isinstance(canonical, list):
        canonical = manager_status.get("processes")
    foreign = manager_status.get("foreign_processes")
    if (
        not isinstance(canonical, list)
        or len(canonical) != 1
        or bool(foreign)
        or manager_status.get("foreign_process_running")
    ):
        raise CommercialPreferenceError(
            "Physical Try requires exactly one canonical LEDBlinky process "
            "and no foreign process"
        )
    pid = canonical[0].get("pid") if isinstance(canonical[0], dict) else None
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        raise CommercialPreferenceError(
            "Physical Try canonical LEDBlinky PID is invalid"
        )
    return pid


def _physical_try_admission(
    request: Request,
    manager_status: Any,
) -> int:
    pid = _physical_try_canonical_pid(manager_status)
    if LEDCalibrationService.get_status().is_active:
        raise CommercialPreferenceError(
            "Physical Try is unavailable while LED calibration is active"
        )
    if (
        manager_status.get("game_lighting_active")
        or manager_status.get("has_pending_selection")
        or manager_status.get("pending_selection")
        or manager_status.get("pending_selection_record")
    ):
        raise CommercialPreferenceError(
            "Physical Try is unavailable during a game lighting transition"
        )
    current_game = str(manager_status.get("current_game") or "").strip()
    if current_game and current_game.casefold() != "default":
        raise CommercialPreferenceError(
            "Physical Try is unavailable while a real game is selected"
        )
    current_selection = manager_status.get("current_selection")
    if current_selection is not None:
        if not isinstance(current_selection, dict):
            raise CommercialPreferenceError(
                "Physical Try current selection state is ambiguous"
            )
        selected_rom = str(current_selection.get("rom") or "").strip()
        selected_emulator = str(
            current_selection.get("emulator") or ""
        ).strip()
        if (
            selected_rom.casefold() != "default"
            or selected_emulator.casefold() != "mame"
        ):
            raise CommercialPreferenceError(
                "Physical Try is unavailable while a real game is selected"
            )
    if getattr(
        request.app.state,
        "blinky_managed_runtime_animation",
        None,
    ):
        raise CommercialPreferenceError(
            "Physical Try is unavailable while a managed animation is owned"
        )
    return pid


def _physical_try_running_payload(guard: Dict[str, Any]) -> Dict[str, Any]:
    expires_at = datetime.fromisoformat(guard["expires_at"]).astimezone(
        timezone.utc
    )
    remaining = max(
        0,
        math.ceil(
            (expires_at - datetime.now(timezone.utc)).total_seconds()
        ),
    )
    guard_status = str(guard.get("status") or "")
    return {
        "schema_version": 1,
        "try_id": guard["try_id"],
        "status": "running" if guard_status == "running" else "starting",
        "expires_at": guard["expires_at"],
        "remaining_seconds": remaining,
        "ttl_seconds": PHYSICAL_TRY_SECONDS,
        "restore_message": PHYSICAL_TRY_RESTORE_MESSAGE,
        "physical_verified": False,
    }


async def _expire_physical_try(
    app_state: Any,
    manager: BlinkyProcessManager,
    *,
    try_id: str,
    owner_token: str,
    expires_at: datetime,
) -> None:
    delay = max(
        0.0,
        (expires_at - datetime.now(timezone.utc)).total_seconds(),
    )
    try:
        await asyncio.sleep(delay)
        result = await manager.restore_physical_try(
            try_id=try_id,
            owner_token=owner_token,
            reason="fixed_15_second_ttl",
        )
        app_state.blinky_physical_try_last_result = result
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("Physical Try TTL cleanup failed")
    finally:
        current = getattr(app_state, "blinky_physical_try_task", None)
        if (
            isinstance(current, dict)
            and current.get("try_id") == try_id
            and current.get("task") is asyncio.current_task()
        ):
            app_state.blinky_physical_try_task = None


async def _physical_try_status(
    request: Request,
    manager: BlinkyProcessManager,
) -> Dict[str, Any]:
    try:
        guard = manager.read_physical_try_guard(include_owner=True)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if guard is None:
        return {
            "schema_version": 1,
            "try_id": None,
            "status": "idle",
            "expires_at": None,
            "remaining_seconds": 0,
            "ttl_seconds": PHYSICAL_TRY_SECONDS,
            "restore_message": PHYSICAL_TRY_RESTORE_MESSAGE,
            "physical_verified": False,
        }
    expires_at = datetime.fromisoformat(guard["expires_at"]).astimezone(
        timezone.utc
    )
    if (
        datetime.now(timezone.utc) >= expires_at
        or guard.get("status") in {"restoring", "restore_failed"}
    ):
        result = await manager.restore_physical_try(
            try_id=guard["try_id"],
            owner_token=guard["owner_token"],
            reason="status_reconciliation",
        )
        request.app.state.blinky_physical_try_last_result = result
        return {
            "schema_version": 1,
            "ttl_seconds": PHYSICAL_TRY_SECONDS,
            "physical_verified": False,
            **result,
        }
    return _physical_try_running_payload(guard)


def _commercial_activation_target(
    activation: Any,
    manager_status: Dict[str, Any],
) -> Dict[str, str]:
    if not isinstance(activation, dict):
        raise CommercialPreferenceError(
            "Durable commercial activation record is missing"
        )
    scope = activation.get("scope")
    raw_targets = activation.get("publication_targets")
    if not isinstance(scope, dict) or not isinstance(raw_targets, list):
        raise CommercialPreferenceError(
            "Durable commercial activation record is invalid"
        )
    targets: List[Dict[str, str]] = []
    for value in raw_targets:
        if not isinstance(value, dict):
            raise CommercialPreferenceError(
                "Durable commercial activation target is invalid"
            )
        target = {
            "lane": str(value.get("lane") or "").strip().upper(),
            "rom": str(value.get("rom") or "").strip(),
            "title": str(value.get("title") or "").strip(),
            "emulator": str(
                value.get("emulator") or value.get("lane") or ""
            ).strip(),
        }
        if (
            target["lane"] not in {"MAME", "OTHER"}
            or not target["rom"]
            or not target["title"]
            or not target["emulator"]
        ):
            raise CommercialPreferenceError(
                "Durable commercial activation target is invalid"
            )
        targets.append(target)
    if not targets:
        raise CommercialPreferenceError(
            "Durable commercial activation has no publication target"
        )
    ordered = sorted(
        targets,
        key=lambda target: (
            target["lane"],
            target["rom"].casefold(),
            target["emulator"].casefold(),
            target["title"].casefold(),
        ),
    )
    kind = str(scope.get("kind") or "").strip().casefold()
    if kind == "global":
        target = next(
            (
                item
                for item in ordered
                if item["lane"] == "MAME"
                and item["rom"].casefold() == "default"
            ),
            None,
        )
        if target is None:
            raise CommercialPreferenceError(
                "Global commercial activation requires MAME/DEFAULT"
            )
        return target
    if kind == "game":
        if len(ordered) != 1:
            raise CommercialPreferenceError(
                "Game commercial activation requires one exact target"
            )
        return ordered[0]
    if kind not in {"family", "platform"}:
        raise CommercialPreferenceError(
            "Durable commercial activation scope is unsupported"
        )

    current_selections: List[tuple[str, str]] = []
    for field in (
        "current_selection",
        "pending_selection_record",
        "last_selection",
    ):
        selection = manager_status.get(field)
        if isinstance(selection, dict):
            current_selections.append(
                (
                    str(selection.get("rom") or "").strip(),
                    str(selection.get("emulator") or "").strip(),
                )
            )
    for field in ("current_game", "pending_selection"):
        rom = str(manager_status.get(field) or "").strip()
        if rom:
            current_selections.append((rom, ""))
    for rom, emulator in current_selections:
        if not rom:
            continue
        matches = [
            target
            for target in ordered
            if target["rom"].casefold() == rom.casefold()
        ]
        if emulator:
            exact = [
                target
                for target in matches
                if target["emulator"].casefold() == emulator.casefold()
                or (
                    target["lane"] == "MAME"
                    and "mame" in emulator.casefold()
                )
            ]
            if exact:
                return exact[0]
        if matches:
            return matches[0]
    return ordered[0]


def _commercial_apply_degraded(
    result: Dict[str, Any],
    *,
    failed_stage: str,
    next_action: str,
    message: str,
    **details: Any,
) -> Dict[str, Any]:
    return {
        **result,
        **details,
        "status": "applied_degraded",
        "durable_status": result.get("status"),
        "physical_verified": False,
        "failed_stage": failed_stage,
        "next_action": next_action,
        "message": message,
    }


def _commercial_canonical_process_ids(status: Any) -> list[int]:
    if not isinstance(status, dict):
        return []
    records = status.get("canonical_processes")
    if not isinstance(records, list):
        records = status.get("processes")
    if not isinstance(records, list):
        return []
    return sorted(
        {
            int(record["pid"])
            for record in records
            if isinstance(record, dict)
            and isinstance(record.get("pid"), int)
            and not isinstance(record.get("pid"), bool)
            and record["pid"] > 0
        }
    )


def _commercial_receipt_matches_process(
    receipt: Any,
    manager_status: Any,
) -> bool:
    if not isinstance(receipt, dict):
        return False
    receipt_process_ids = receipt.get("canonical_process_ids")
    return (
        isinstance(receipt_process_ids, list)
        and bool(receipt_process_ids)
        and receipt_process_ids
        == _commercial_canonical_process_ids(manager_status)
    )


def _commercial_activation_lock(
    request: Request,
    application_id: str,
) -> asyncio.Lock:
    locks = getattr(
        request.app.state,
        "blinky_commercial_activation_locks",
        None,
    )
    if not isinstance(locks, dict):
        locks = {}
        request.app.state.blinky_commercial_activation_locks = locks
    lock = locks.get(application_id)
    if not isinstance(lock, asyncio.Lock):
        lock = asyncio.Lock()
        locks[application_id] = lock
    return lock


async def _resolve_blinky_game_payload(payload: GameSelectionPayload, drive_root: Path) -> Dict[str, Any]:
    """Resolve LaunchBox identifiers and paths to the ROM alias LEDBlinky expects."""
    raw_rom = _rom_alias_from_value(payload.rom)
    supplied_game_id = _clean_blinky_text(payload.gameId)
    game_id_was_supplied = "gameId" in payload.model_fields_set
    rom_contains_game_id = _looks_like_launchbox_guid(raw_rom)

    if game_id_was_supplied or rom_contains_game_id:
        game_id = supplied_game_id or (raw_rom if rom_contains_game_id else "")
        if not game_id:
            raise HTTPException(
                status_code=422,
                detail="Blinky received an empty LaunchBox game id. No ROM alias was guessed.",
            )
        try:
            game = await run_in_threadpool(parser.get_game_by_id, game_id)
        except Exception as exc:
            logger.warning("[Blinky] LaunchBox game lookup failed for %s: %s", game_id, exc)
            raise HTTPException(
                status_code=422,
                detail="LaunchBox game lookup failed. Blinky will not guess a ROM alias.",
            ) from exc
        if game is None:
            raise HTTPException(
                status_code=422,
                detail="LaunchBox game id did not match a LaunchBox game. Blinky will not guess a ROM alias.",
            )

        resolved_rom = _rom_alias_from_game(game)
        if not resolved_rom:
            raise HTTPException(
                status_code=422,
                detail="LaunchBox game metadata did not include a usable ROM path. Blinky will not guess a ROM alias.",
            )

        platform = getattr(game, "platform", None)
        emulator = LaunchBoxEmulatorResolver(drive_root).resolve(
            emulator_id=getattr(game, "emulator_id", None),
            platform=platform,
        )
        if not emulator:
            raise HTTPException(
                status_code=422,
                detail="LaunchBox game metadata did not resolve to a trustworthy emulator or RetroArch core.",
            )
        return {
            "rom": resolved_rom,
            "emulator": emulator,
            "source": "launchbox_game_id",
            "game_id": game_id,
            "title": getattr(game, "title", None),
            "platform": platform,
            "emulator_id": getattr(game, "emulator_id", None),
        }

    if raw_rom and not _looks_like_launchbox_guid(raw_rom):
        emulator = LaunchBoxEmulatorResolver(drive_root).resolve(
            emulator_id=payload.emulatorId,
            platform=payload.platform,
            explicit_emulator=payload.emulator,
        )
        if not emulator:
            raise HTTPException(
                status_code=422,
                detail="Blinky received a ROM alias without a trustworthy emulator identity.",
            )
        return {
            "rom": raw_rom,
            "emulator": emulator,
            "source": "payload_rom",
            "game_id": None,
            "title": payload.title,
            "platform": payload.platform,
            "emulator_id": payload.emulatorId,
        }

    raise HTTPException(
        status_code=422,
        detail="Blinky game payload did not include a resolvable ROM alias or LaunchBox game id.",
    )


async def _release_managed_animation(request: Request) -> None:
    """Stop claiming a managed animation owns the boards.

    Only the LEDBlinky game-quit callback used to clear this, so every operator
    stop from the panel left both the in-process handle and the durable runtime
    record asserting an effect that was no longer running. Status read as a lie
    and the visualizer kept animating something the boards had stopped.
    """
    request.app.state.blinky_managed_runtime_animation = None
    try:
        await run_in_threadpool(
            _commercial_coordinator(request).release_runtime_animation
        )
    except CommercialPreferenceError:
        logger.exception(
            "Could not release the durable commercial runtime animation record"
        )


def _require_commercial_runtime_loopback(request: Request) -> None:
    host = str(getattr(request.client, "host", "") or "").strip().casefold()
    if host not in {"127.0.0.1", "::1", "localhost", "::ffff:127.0.0.1"}:
        raise HTTPException(
            status_code=403,
            detail="Commercial LEDBlinky runtime callbacks are loopback-only.",
        )


@router.get("/blinky/effects/catalog")
async def blinky_commercial_effect_catalog(request: Request) -> Dict[str, Any]:
    require_scope(request, "state")
    try:
        return await run_in_threadpool(_commercial_coordinator(request).catalog)
    except CommercialPreferenceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/blinky/design/preferences")
async def blinky_commercial_design_preferences(request: Request) -> Dict[str, Any]:
    require_scope(request, "state")
    try:
        return await run_in_threadpool(
            _commercial_coordinator(request).list_preferences
        )
    except CommercialPreferenceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/blinky/design/physical-try/start")
async def start_blinky_physical_try(
    request: Request,
    payload: BlinkyPhysicalTryStartPayload,
) -> Dict[str, Any]:
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.design.physical_try.start")
    if not getattr(request.app.state, "writes_allowed", True):
        raise HTTPException(
            status_code=503,
            detail="Physical LEDBlinky Try is disabled on this appliance.",
        )

    coordinator = _commercial_coordinator(request)
    manager = BlinkyProcessManager.get_instance()
    await _require_no_active_physical_try(
        manager,
        action="Physical Try start",
    )
    try:
        prepared = await run_in_threadpool(
            coordinator.prepare_physical_try,
            payload.draft,
            duration_seconds=payload.duration_seconds,
        )
        manager_status = manager.get_status()
        canonical_pid = _physical_try_admission(request, manager_status)
        try_id = uuid4().hex
        owner_token = secrets.token_hex(32)
        asset = await run_in_threadpool(
            coordinator.physical_try_asset_identity,
            prepared,
            try_id=try_id,
        )
        started_at = datetime.now(timezone.utc)
        expires_at = started_at + timedelta(seconds=PHYSICAL_TRY_SECONDS)
        try:
            guard = await run_in_threadpool(
                coordinator.reserve_physical_try,
                prepared,
                acquire_guard=manager.acquire_physical_try_guard,
                admission_check=lambda: _physical_try_admission(
                    request,
                    manager.get_status(),
                ),
                guard_fields={
                    "try_id": try_id,
                    "owner_token": owner_token,
                    "canonical_pid": canonical_pid,
                    "asset_relative_path": asset["relative_path"],
                    "asset_sha256": asset["sha256"],
                    "baseline_revision": prepared["baseline_revision"],
                    "baseline_registry_sha256": prepared[
                        "baseline_registry_sha256"
                    ],
                    "baseline_controls_sha256": prepared[
                        "baseline_controls_sha256"
                    ],
                    "baseline_settings_sha256": prepared[
                        "baseline_settings_sha256"
                    ],
                    "baseline_channel_mapping_sha256": prepared[
                        "channel_mapping_sha256"
                    ],
                    "started_at": started_at,
                    "expires_at": expires_at,
                },
            )
        except asyncio.CancelledError:
            try:
                await run_in_threadpool(
                    manager.abandon_physical_try_preparation,
                    try_id=try_id,
                    owner_token=owner_token,
                )
            except Exception:
                logger.exception(
                    "Could not abandon cancelled physical Try reservation"
                )
            raise
    except (CommercialPreferenceError, RuntimeError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    try:
        await run_in_threadpool(
            coordinator.write_physical_try_asset,
            prepared,
            try_id=try_id,
        )
    except asyncio.CancelledError:
        try:
            await run_in_threadpool(
                manager.abandon_physical_try_preparation,
                try_id=try_id,
                owner_token=owner_token,
            )
        except Exception:
            logger.exception(
                "Could not abandon cancelled physical Try asset installation"
            )
        raise
    except Exception as exc:
        try:
            await run_in_threadpool(
                manager.abandon_physical_try_preparation,
                try_id=try_id,
                owner_token=owner_token,
            )
        except Exception:
            logger.exception(
                "Could not abandon failed physical Try preparation"
            )
        detail = (
            str(exc)
            if isinstance(exc, CommercialPreferenceError)
            else "Unable to install the temporary physical Try asset"
        )
        raise HTTPException(status_code=503, detail=detail) from exc

    command_dispatched = False
    playback_entered = False
    try:
        with led_mutation_scope(
            Path(request.app.state.drive_root),
            purpose=f"Physical Try validated play {try_id}",
        ):
            owned_guard = manager.read_physical_try_guard(include_owner=True)
            if (
                owned_guard is None
                or owned_guard.get("try_id") != try_id
                or owned_guard.get("owner_token") != owner_token
                or owned_guard.get("status") != "preparing"
            ):
                raise RuntimeError("Physical Try preparation ownership changed")
            before_pid = _physical_try_canonical_pid(manager.get_status())
            if before_pid != canonical_pid:
                raise RuntimeError(
                    "Canonical LEDBlinky PID changed before physical Try playback"
                )
            await run_in_threadpool(
                coordinator.verify_physical_try_sources,
                prepared,
                asset_relative_path=asset["relative_path"],
            )
            playback_entered = True
            played = await manager.play_animation(
                asset["relative_path"],
                single_loop=True,
                physical_try_owner=owner_token,
                managed_asset_sha256=asset["sha256"],
            )
            command_dispatched = bool(played.get("command_dispatched"))
            if not played.get("success"):
                raise RuntimeError(
                    played.get("message")
                    or "LEDBlinky refused the temporary Try animation"
                )
            after_status = manager.get_status()
            after_pid = _physical_try_canonical_pid(after_status)
            if after_pid != canonical_pid:
                raise RuntimeError(
                    "Canonical LEDBlinky PID changed while starting physical Try"
                )
            guard = await run_in_threadpool(
                manager.update_physical_try_guard,
                try_id=try_id,
                owner_token=owner_token,
                status="running",
            )
    except asyncio.CancelledError:
        try:
            if playback_entered:
                await manager.restore_physical_try(
                    try_id=try_id,
                    owner_token=owner_token,
                    reason="start_cancelled",
                )
            else:
                await run_in_threadpool(
                    manager.abandon_physical_try_preparation,
                    try_id=try_id,
                    owner_token=owner_token,
                )
        except Exception:
            logger.exception("Could not clean up cancelled physical Try start")
        raise
    except Exception as exc:
        if command_dispatched:
            cleanup = await manager.restore_physical_try(
                try_id=try_id,
                owner_token=owner_token,
                reason="start_failure",
            )
        else:
            try:
                await run_in_threadpool(
                    manager.abandon_physical_try_preparation,
                    try_id=try_id,
                    owner_token=owner_token,
                )
                cleanup = {
                    "status": "abandoned_before_play",
                    "restore_message": (
                        "Physical Try validation failed before playback; the "
                        "temporary asset and guard were removed without sending "
                        "a hardware command."
                    ),
                }
            except Exception as cleanup_exc:
                logger.exception(
                    "Could not abandon rejected physical Try preparation"
                )
                cleanup = {
                    "status": "abandon_failed",
                    "restore_message": str(cleanup_exc),
                }
        raise HTTPException(
            status_code=503,
            detail={
                "message": str(exc),
                "cleanup_status": cleanup.get("status"),
                "restore_message": cleanup.get("restore_message"),
            },
        ) from exc

    task = asyncio.create_task(
        _expire_physical_try(
            request.app.state,
            manager,
            try_id=try_id,
            owner_token=owner_token,
            expires_at=expires_at,
        )
    )
    request.app.state.blinky_physical_try_task = {
        "try_id": try_id,
        "task": task,
    }
    request.app.state.blinky_physical_try_last_result = None
    return _physical_try_running_payload(guard)


@router.post("/blinky/design/physical-try/stop")
async def stop_blinky_physical_try(
    request: Request,
    payload: BlinkyPhysicalTryStopPayload,
) -> Dict[str, Any]:
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.design.physical_try.stop")
    if not getattr(request.app.state, "writes_allowed", True):
        raise HTTPException(
            status_code=503,
            detail="Physical LEDBlinky Try is disabled on this appliance.",
        )
    manager = BlinkyProcessManager.get_instance()
    try:
        guard = manager.read_physical_try_guard(include_owner=True)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if guard is None:
        last = getattr(
            request.app.state,
            "blinky_physical_try_last_result",
            None,
        )
        if isinstance(last, dict) and last.get("try_id") == payload.try_id:
            return {
                "schema_version": 1,
                "ttl_seconds": PHYSICAL_TRY_SECONDS,
                "physical_verified": False,
                **last,
            }
        return {
            "schema_version": 1,
            "try_id": payload.try_id,
            "status": "idle",
            "expires_at": None,
            "remaining_seconds": 0,
            "ttl_seconds": PHYSICAL_TRY_SECONDS,
            "restore_message": (
                "No matching active or recorded physical Try exists. No "
                "restore command was issued and no physical state is claimed."
            ),
            "physical_verified": False,
        }
    if guard["try_id"] != payload.try_id:
        raise HTTPException(
            status_code=409,
            detail="A different physical Try currently owns LEDBlinky.",
        )
    result = await manager.restore_physical_try(
        try_id=guard["try_id"],
        owner_token=guard["owner_token"],
        reason="operator_stop",
    )
    request.app.state.blinky_physical_try_last_result = result
    task_entry = getattr(
        request.app.state,
        "blinky_physical_try_task",
        None,
    )
    if (
        result.get("success")
        and isinstance(task_entry, dict)
        and task_entry.get("try_id") == payload.try_id
    ):
        task = task_entry.get("task")
        if isinstance(task, asyncio.Task) and task is not asyncio.current_task():
            task.cancel()
        request.app.state.blinky_physical_try_task = None
    return {
        "schema_version": 1,
        "ttl_seconds": PHYSICAL_TRY_SECONDS,
        "physical_verified": False,
        **result,
    }


@router.get("/blinky/design/physical-try/status")
async def get_blinky_physical_try_status(
    request: Request,
) -> Dict[str, Any]:
    require_scope(request, "state")
    return await _physical_try_status(
        request,
        BlinkyProcessManager.get_instance(),
    )


@router.post("/blinky/design/publication/preview")
async def preview_blinky_commercial_design(
    request: Request,
    payload: BlinkyCommercialPreviewPayload,
) -> Dict[str, Any]:
    require_scope(request, "config")
    cabinet_id = _cabinet_device_id(request)
    if not cabinet_id:
        raise HTTPException(status_code=400, detail="Cabinet identity is required.")
    try:
        proposal = await run_in_threadpool(
            _ground_commercial_proposal,
            Path(request.app.state.drive_root),
            payload.proposal,
        )
        return await run_in_threadpool(
            _commercial_coordinator(request).preview,
            proposal,
            payload.request_id,
            cabinet_id,
        )
    except CommercialPreferenceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


async def _activate_blinky_commercial_design(
    request: Request,
    coordinator: CommercialPreferenceCoordinator,
    manager: BlinkyProcessManager,
    manager_status: Dict[str, Any],
    result: Dict[str, Any],
) -> Dict[str, Any]:
    durable_status = result.get("status")
    if durable_status not in {"applied", "already_applied"}:
        return result

    activation = result.get("activation")
    try:
        target = _commercial_activation_target(activation, manager_status)
    except Exception as exc:
        logger.exception(
            "Committed commercial LEDBlinky activation target resolution failed"
        )
        return _commercial_apply_degraded(
            result,
            failed_stage="static",
            next_action=(
                "Inspect the durable activation record, then retry this same "
                "apply request with the same idempotency key; the saved "
                "preference will not be written again."
            ),
            message=(
                "The commercial preference remains saved durably, but its "
                "trusted Command 15 activation target could not be resolved."
            ),
            activation_error=str(exc),
        )

    compiled_animation = (
        activation.get("compiled_animation")
        if isinstance(activation, dict)
        else None
    )
    receipt = result.get("activation_receipt")
    receipt_matches_process = _commercial_receipt_matches_process(
        receipt,
        manager_status,
    )
    completed_stages = (
        set(receipt.get("completed_stages") or [])
        if receipt_matches_process and isinstance(receipt, dict)
        else set()
    )
    process_ids = (
        _commercial_canonical_process_ids(manager_status)
        if receipt_matches_process
        else []
    )

    if (
        receipt_matches_process
        and isinstance(receipt, dict)
        and receipt.get("complete") is True
    ):
        return {
            **result,
            "activation_target": target,
            "activation_cached": True,
            "physical_verified": False,
            "next_action": (
                "Visually verify the activated controls and effects on the cabinet."
            ),
            "message": (
                "The commercial LEDBlinky preference was already saved and "
                "activated for the current LEDBlinky process."
            ),
        }

    if "restart" in completed_stages:
        restart: Dict[str, Any] = {
            "success": True,
            "cached": True,
            "canonical_process_ids": process_ids,
        }
    else:
        try:
            restart = await manager.restart_configuration()
        except Exception as exc:
            logger.exception("Commercial LEDBlinky configuration restart failed")
            restart = {
                "success": False,
                "message": str(exc),
                "error_type": type(exc).__name__,
            }
        if not isinstance(restart, dict) or not restart.get("success"):
            return _commercial_apply_degraded(
                result,
                failed_stage="restart",
                next_action=(
                    "Resolve the commercial LEDBlinky restart failure, then retry "
                    "this same apply request with the same idempotency key; the "
                    "saved preference will not be written again."
                ),
                message=(
                    "The commercial preference remains saved durably, but "
                    "LEDBlinky did not reload the committed configuration."
                ),
                activation_target=target,
                configuration_restart=restart,
            )
        try:
            refreshed_status = manager.get_status()
        except Exception:
            logger.exception(
                "Commercial LEDBlinky process identity refresh failed"
            )
            refreshed_status = {}
        process_ids = _commercial_canonical_process_ids(refreshed_status)
        if not process_ids:
            process_ids = sorted(
                {
                    pid
                    for pid in (
                        restart.get("new_pids")
                        or restart.get("replacement_pids")
                        or []
                    )
                    if isinstance(pid, int)
                    and not isinstance(pid, bool)
                    and pid > 0
                }
            )
        if not process_ids:
            return _commercial_apply_degraded(
                result,
                failed_stage="restart",
                next_action=(
                    "Verify the canonical W:\\LEDBlinky process is stable, then "
                    "retry this same apply request with the same idempotency key."
                ),
                message=(
                    "The commercial preference remains saved durably, but "
                    "Arcade Assistant could not bind activation to a live "
                    "canonical LEDBlinky process."
                ),
                activation_target=target,
                configuration_restart=restart,
            )
        try:
            receipt = await run_in_threadpool(
                coordinator.record_activation_stage,
                application_id=result["application_id"],
                activation=activation,
                stage="restart",
                canonical_process_ids=process_ids,
                complete=False,
                reset=True,
            )
        except Exception as exc:
            logger.exception(
                "Commercial LEDBlinky restart receipt persistence failed"
            )
            return _commercial_apply_degraded(
                result,
                failed_stage="receipt",
                next_action=(
                    "Repair commercial activation receipt persistence, then "
                    "retry this same apply request with the same idempotency key."
                ),
                message=(
                    "The commercial preference remains saved and LEDBlinky "
                    "reloaded, but Arcade Assistant could not record the "
                    "activation stage safely."
                ),
                activation_target=target,
                configuration_restart=restart,
                activation_receipt_error=str(exc),
            )
        completed_stages = set(receipt["completed_stages"])

    if "static" in completed_stages:
        static_activation: Dict[str, Any] = {
            "success": True,
            "cached": True,
        }
    else:
        try:
            static_activation = await manager.show_game_controls(
                target["rom"],
                target["emulator"],
                selection=None,
            )
        except Exception as exc:
            logger.exception("Commercial LEDBlinky Command 15 activation failed")
            static_activation = {
                "success": False,
                "message": str(exc),
                "error_type": type(exc).__name__,
            }
        if (
            not isinstance(static_activation, dict)
            or not static_activation.get("success")
        ):
            return _commercial_apply_degraded(
                result,
                failed_stage="static",
                next_action=(
                    "Resolve the Command 15 lighting failure, then retry this "
                    "same apply request with the same idempotency key; the "
                    "saved preference will not be written again."
                ),
                message=(
                    "The commercial preference remains saved durably and the "
                    "configuration reloaded, but Command 15 did not activate "
                    "the reviewed controls."
                ),
                activation_target=target,
                configuration_restart=restart,
                static_activation=static_activation,
                activation_receipt=receipt,
            )
        try:
            receipt = await run_in_threadpool(
                coordinator.record_activation_stage,
                application_id=result["application_id"],
                activation=activation,
                stage="static",
                canonical_process_ids=process_ids,
                complete=compiled_animation is None,
                reset=False,
            )
        except Exception as exc:
            logger.exception(
                "Commercial LEDBlinky static receipt persistence failed"
            )
            return _commercial_apply_degraded(
                result,
                failed_stage="receipt",
                next_action=(
                    "Repair commercial activation receipt persistence, then "
                    "retry this same apply request with the same idempotency key."
                ),
                message=(
                    "The commercial preference and static controls are active, "
                    "but Arcade Assistant could not record the activation "
                    "stage safely."
                ),
                activation_target=target,
                configuration_restart=restart,
                static_activation=static_activation,
                activation_receipt_error=str(exc),
            )
        completed_stages = set(receipt["completed_stages"])
    if compiled_animation is None and not bool(receipt and receipt.get("complete")):
        try:
            receipt = await run_in_threadpool(
                coordinator.record_activation_stage,
                application_id=result["application_id"],
                activation=activation,
                stage="static",
                canonical_process_ids=process_ids,
                complete=True,
                reset=False,
            )
        except Exception as exc:
            logger.exception(
                "Commercial LEDBlinky completion receipt persistence failed"
            )
            return _commercial_apply_degraded(
                result,
                failed_stage="receipt",
                next_action=(
                    "Repair commercial activation receipt persistence, then "
                    "retry this same apply request with the same idempotency key."
                ),
                message=(
                    "The commercial preference and static controls are active, "
                    "but Arcade Assistant could not mark activation complete."
                ),
                activation_target=target,
                configuration_restart=restart,
                static_activation=static_activation,
                activation_receipt_error=str(exc),
            )

    response: Dict[str, Any] = {
        **result,
        "activation_target": target,
        "configuration_restart": restart,
        "static_activation": static_activation,
        "activation_receipt": receipt,
        "physical_verified": False,
        "next_action": (
            "Visually verify the activated controls and effects on the cabinet."
        ),
        "message": (
            "Reconciled the already-saved commercial LEDBlinky preference."
            if durable_status == "already_applied"
            else "Saved and activated the commercial LEDBlinky preference."
        ),
    }
    if compiled_animation is None:
        return response

    try:
        resolved_animation = await run_in_threadpool(
            coordinator.resolve_activation_animation,
            activation,
        )
    except Exception as exc:
        logger.exception(
            "Committed commercial LEDBlinky effect verification failed"
        )
        return _commercial_apply_degraded(
            result,
            failed_stage="effect",
            next_action=(
                "Restore or regenerate the committed managed animation, then "
                "retry this same apply request with the same idempotency key; "
                "the saved preference will not be written again."
            ),
            message=(
                "The commercial preference and static controls are active, "
                "but the committed managed effect failed path/hash verification."
            ),
            activation_target=target,
            configuration_restart=restart,
            static_activation=static_activation,
            activation_receipt=receipt,
            animation_verification={"success": False, "message": str(exc)},
        )
    if not isinstance(resolved_animation, dict) or (
        re.fullmatch(
            r"lwa/ArcadeAssistant/aa_[0-9a-f]{24}\.lwax",
            str(resolved_animation.get("relative_path") or "").replace(
                "\\",
                "/",
            ),
        )
        is None
        or re.fullmatch(
            r"[0-9a-f]{64}",
            str(resolved_animation.get("sha256") or ""),
        )
        is None
        or Path(
            str(resolved_animation.get("relative_path") or "")
        ).name
        != f"aa_{str(resolved_animation.get('sha256') or '')[:24]}.lwax"
    ):
        return _commercial_apply_degraded(
            result,
            failed_stage="effect",
            next_action=(
                "Regenerate the committed managed animation, then retry this "
                "same apply request with the same idempotency key; the saved "
                "preference will not be written again."
            ),
            message=(
                "The commercial preference and static controls are active, "
                "but no committed managed effect could be resolved."
            ),
            activation_target=target,
            configuration_restart=restart,
            static_activation=static_activation,
            activation_receipt=receipt,
            animation_verification={"success": False},
        )

    try:
        animation = await manager.play_animation(
            resolved_animation["relative_path"],
            no_clear=True,
            managed_asset_sha256=resolved_animation["sha256"],
        )
    except Exception as exc:
        logger.exception("Commercial LEDBlinky managed effect playback failed")
        animation = {
            "success": False,
            "message": str(exc),
            "error_type": type(exc).__name__,
        }
    if not isinstance(animation, dict) or not animation.get("success"):
        return _commercial_apply_degraded(
            result,
            failed_stage="effect",
            next_action=(
                "Resolve the managed effect playback failure, then retry this "
                "same apply request with the same idempotency key; the saved "
                "preference will not be written again."
            ),
            message=(
                "The commercial preference and static controls are active, "
                "but LEDBlinky did not start the reviewed managed effect."
            ),
            activation_target=target,
            configuration_restart=restart,
            static_activation=static_activation,
            activation_receipt=receipt,
            animation_verification={
                "success": True,
                **resolved_animation,
            },
            animation=animation,
        )

    try:
        runtime_ownership = await run_in_threadpool(
            coordinator.mark_runtime_animation_owned,
            resolved_animation["relative_path"],
            resolved_animation["sha256"],
        )
    except Exception as exc:
        logger.exception(
            "Commercial LEDBlinky runtime ownership persistence failed"
        )
        try:
            effect_cleanup = await manager.stop_animation(no_clear=True)
        except Exception as cleanup_exc:
            logger.exception(
                "Commercial LEDBlinky unowned effect cleanup failed"
            )
            effect_cleanup = {
                "success": False,
                "message": str(cleanup_exc),
                "error_type": type(cleanup_exc).__name__,
            }
        return _commercial_apply_degraded(
            result,
            failed_stage="effect",
            next_action=(
                (
                    "Repair runtime ownership persistence, then retry this same "
                    "apply request with the same idempotency key; the saved "
                    "preference will not be written again."
                )
                if isinstance(effect_cleanup, dict)
                and effect_cleanup.get("success")
                else (
                    "Stop the managed effect with NoClear, repair runtime "
                    "ownership persistence, then retry this same apply request "
                    "with the same idempotency key; the saved preference will "
                    "not be written again."
                )
            ),
            message=(
                "The commercial preference and managed effect started, but "
                "Arcade Assistant could not record safe runtime ownership."
            ),
            activation_target=target,
            configuration_restart=restart,
            static_activation=static_activation,
            activation_receipt=receipt,
            animation_verification={"success": True, **resolved_animation},
            animation=animation,
            runtime_ownership={"success": False, "message": str(exc)},
            effect_cleanup=effect_cleanup,
        )

    try:
        receipt = await run_in_threadpool(
            coordinator.record_activation_stage,
            application_id=result["application_id"],
            activation=activation,
            stage="effect",
            canonical_process_ids=process_ids,
            complete=True,
            reset=False,
        )
    except Exception as exc:
        logger.exception(
            "Commercial LEDBlinky effect receipt persistence failed"
        )
        try:
            effect_cleanup = await manager.stop_animation(no_clear=True)
        except Exception as cleanup_exc:
            logger.exception(
                "Commercial LEDBlinky unreceipted effect cleanup failed"
            )
            effect_cleanup = {
                "success": False,
                "message": str(cleanup_exc),
                "error_type": type(cleanup_exc).__name__,
            }
        return _commercial_apply_degraded(
            result,
            failed_stage="receipt",
            next_action=(
                "Repair commercial activation receipt persistence, then retry "
                "this same apply request with the same idempotency key."
            ),
            message=(
                "The commercial preference and managed effect started, but "
                "Arcade Assistant could not record completed activation."
            ),
            activation_target=target,
            configuration_restart=restart,
            static_activation=static_activation,
            activation_receipt=receipt,
            animation_verification={"success": True, **resolved_animation},
            animation=animation,
            runtime_ownership={"success": True, **runtime_ownership},
            effect_cleanup=effect_cleanup,
            activation_receipt_error=str(exc),
        )

    request.app.state.blinky_managed_runtime_animation = {
        "relative_path": resolved_animation["relative_path"],
        "sha256": resolved_animation["sha256"],
        "preference_id": result.get("preference_id"),
    }
    return {
        **response,
        "activation_receipt": receipt,
        "animation_verification": {"success": True, **resolved_animation},
        "animation": animation,
        "runtime_ownership": {"success": True, **runtime_ownership},
    }


async def _reconcile_blinky_commercial_activation(
    request: Request,
    payload: BlinkyCommercialApplyPayload,
    cabinet_id: str,
    coordinator: CommercialPreferenceCoordinator,
    manager: BlinkyProcessManager,
    manager_status: Dict[str, Any],
    result: Dict[str, Any],
) -> Dict[str, Any]:
    application_id = str(result.get("application_id") or "").strip()
    activation_lock = _commercial_activation_lock(request, application_id)
    async with activation_lock:
        original_durable_status = result.get("status")
        try:
            refreshed_result = await run_in_threadpool(
                coordinator.apply,
                payload.preview_id,
                payload.preview_token,
                payload.preview_digest,
                payload.confirmation_token,
                payload.idempotency_key,
                cabinet_id,
            )
            result = {
                **refreshed_result,
                "status": original_durable_status,
            }
        except CommercialPreferenceError as exc:
            logger.exception(
                "Commercial LEDBlinky activation receipt refresh failed"
            )
            return _commercial_apply_degraded(
                result,
                failed_stage="receipt",
                next_action=(
                    "Repair commercial activation receipt access, then retry "
                    "this same apply request with the same idempotency key."
                ),
                message=(
                    "The commercial preference remains saved durably, but "
                    "Arcade Assistant could not safely reconcile activation."
                ),
                activation_receipt_error=str(exc),
            )
        try:
            current_manager_status = manager.get_status()
        except Exception:
            logger.exception(
                "Commercial LEDBlinky status refresh failed before activation"
            )
            current_manager_status = manager_status
        if current_manager_status.get("foreign_process_running"):
            return _commercial_apply_degraded(
                result,
                failed_stage="preflight",
                next_action=(
                    "Stop the foreign LEDBlinky process, then retry this same "
                    "apply request with the same idempotency key."
                ),
                message=(
                    "The commercial preference remains saved durably, but "
                    "activation is blocked by a foreign LEDBlinky process."
                ),
                manager_status=current_manager_status,
            )
        return await _activate_blinky_commercial_design(
            request,
            coordinator,
            manager,
            current_manager_status,
            result,
        )


@router.post("/blinky/design/publication/apply")
async def apply_blinky_commercial_design(
    request: Request,
    payload: BlinkyCommercialApplyPayload,
) -> Dict[str, Any]:
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.design.commercial.publish")
    if not getattr(request.app.state, "writes_allowed", True):
        raise HTTPException(
            status_code=503,
            detail="Commercial LEDBlinky writes are disabled on this appliance.",
        )
    if (
        str(request.headers.get("x-aa-preview-required") or "").strip().lower()
        != "true"
    ):
        raise HTTPException(
            status_code=409,
            detail="A reviewed commercial preview is required before apply.",
        )
    cabinet_id = _cabinet_device_id(request)
    if not cabinet_id:
        raise HTTPException(status_code=400, detail="Cabinet identity is required.")
    coordinator = _commercial_coordinator(request)
    manager = BlinkyProcessManager.get_instance()
    await _require_no_active_physical_try(
        manager,
        action="Commercial LEDBlinky publication",
    )
    manager_status: Dict[str, Any] = {}
    try:
        status_result = manager.get_status()
        if isinstance(status_result, dict):
            manager_status = status_result
    except Exception:
        logger.exception(
            "Unable to read commercial LEDBlinky status before publication"
        )
    if manager_status.get("foreign_process_running"):
        raise HTTPException(
            status_code=409,
            detail=(
                "A foreign LEDBlinky process is running. Stop that process "
                "before publishing the reviewed commercial preference."
            ),
        )
    try:
        result = await run_in_threadpool(
            coordinator.apply,
            payload.preview_id,
            payload.preview_token,
            payload.preview_digest,
            payload.confirmation_token,
            payload.idempotency_key,
            cabinet_id,
        )
    except CommercialPreferenceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return await _reconcile_blinky_commercial_activation(
        request,
        payload,
        cabinet_id,
        coordinator,
        manager,
        manager_status,
        result,
    )

@router.get("/blinky/runtime/game-start")
async def blinky_commercial_runtime_game_start(
    request: Request,
    token: str = Query(..., min_length=20, max_length=512),
    game: str = Query(..., min_length=1, max_length=200),
    system: str = Query(..., min_length=1, max_length=200),
) -> Dict[str, Any]:
    _require_commercial_runtime_loopback(request)
    coordinator = _commercial_coordinator(request)
    try:
        result = await run_in_threadpool(
            coordinator.runtime_game_start,
            game,
            system,
            token,
        )
    except CommercialPreferenceError as exc:
        raise HTTPException(
            status_code=403,
            detail="Commercial runtime callback was not authorized.",
        ) from exc
    if result.get("hardware_action") != "play_managed_preference":
        return result

    relative_path = str(result.get("animation_relative_path") or "").replace(
        "\\",
        "/",
    )
    animation_sha256 = str(result.get("animation_sha256") or "")
    if not re.fullmatch(
        r"lwa/ArcadeAssistant/aa_[0-9a-f]{24}\.lwax",
        relative_path,
    ) or not re.fullmatch(
        r"[0-9a-f]{64}",
        animation_sha256,
    ) or Path(relative_path).name != f"aa_{animation_sha256[:24]}.lwax":
        raise HTTPException(
            status_code=409,
            detail="The managed commercial animation path/hash is invalid.",
        )
    manager = BlinkyProcessManager.get_instance()
    animation_result = await manager.play_animation(
        relative_path,
        no_clear=True,
        managed_asset_sha256=animation_sha256,
    )
    if not animation_result.get("success"):
        raise HTTPException(
            status_code=503,
            detail="Commercial LEDBlinky could not start the managed animation.",
        )
    try:
        runtime_ownership = await run_in_threadpool(
            coordinator.mark_runtime_animation_owned,
            relative_path,
            animation_sha256,
        )
    except Exception as exc:
        logger.exception(
            "Commercial runtime animation ownership persistence failed"
        )
        try:
            effect_cleanup = await manager.stop_animation(no_clear=True)
        except Exception as cleanup_exc:
            logger.exception(
                "Commercial runtime unowned effect cleanup failed"
            )
            effect_cleanup = {
                "success": False,
                "message": str(cleanup_exc),
                "error_type": type(cleanup_exc).__name__,
            }
        raise HTTPException(
            status_code=503,
            detail={
                "message": (
                    "Commercial LEDBlinky started the managed animation, but "
                    "runtime ownership could not be recorded."
                ),
                "cleanup": effect_cleanup,
            },
        ) from exc
    request.app.state.blinky_managed_runtime_animation = {
        "relative_path": relative_path,
        "sha256": result.get("animation_sha256"),
        "preference_id": result.get("preference_id"),
    }
    return {
        **result,
        "animation": animation_result,
        "runtime_ownership": runtime_ownership,
    }


@router.get("/blinky/runtime/game-quit")
async def blinky_commercial_runtime_game_quit(
    request: Request,
    token: str = Query(..., min_length=20, max_length=512),
) -> Dict[str, Any]:
    _require_commercial_runtime_loopback(request)
    try:
        result = await run_in_threadpool(
            _commercial_coordinator(request).runtime_game_quit,
            token,
        )
    except CommercialPreferenceError as exc:
        raise HTTPException(
            status_code=403,
            detail="Commercial runtime callback was not authorized.",
        ) from exc
    owned = getattr(
        request.app.state,
        "blinky_managed_runtime_animation",
        None,
    )
    relative_path = str(result.get("animation_relative_path") or "").replace(
        "\\",
        "/",
    )
    service_owned = (
        result.get("hardware_action") == "stop_managed_preference"
        and re.fullmatch(
            r"lwa/ArcadeAssistant/aa_[0-9a-f]{24}\.lwax",
            relative_path,
        )
        is not None
        and re.fullmatch(
            r"[0-9a-f]{64}",
            str(result.get("animation_sha256") or ""),
        )
        is not None
    )
    if not service_owned and not isinstance(owned, dict):
        return {**result, "status": "no_managed_animation", "hardware_action": None}
    stop_result = await BlinkyProcessManager.get_instance().stop_animation(
        no_clear=True,
    )
    if not stop_result.get("success"):
        raise HTTPException(
            status_code=503,
            detail="Commercial LEDBlinky could not stop the managed animation.",
        )
    request.app.state.blinky_managed_runtime_animation = None
    return {**result, "animation": stop_result}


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
    resolved = await _resolve_blinky_game_payload(payload, Path(request.app.state.drive_root))
    if hasattr(manager, "note_selection"):
        manager.note_selection(resolved)
    result = await manager.game_selected(resolved["rom"], resolved["emulator"])
    logger.debug("[Blinky] Game selected: %s source=%s -> debouncing", resolved["rom"], resolved["source"])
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
    resolved = await _resolve_blinky_game_payload(payload, Path(request.app.state.drive_root))
    if hasattr(manager, "note_selection"):
        manager.note_selection(resolved)
    result = await manager.game_launch(resolved["rom"], resolved["emulator"])
    logger.info(
        "[Blinky] Game launch: %s (%s) source=%s -> %s",
        resolved["rom"],
        resolved["emulator"],
        resolved["source"],
        result.get("success"),
    )
    return {**result, "resolution": resolved}


@router.post("/blinky/game-stop")
async def blinky_game_stop(
    request: Request,
    reason: Literal["game_exit", "selection_clear"] = Query("game_exit"),
) -> Dict[str, Any]:
    """
    Game stop event (Command 4).
    Called when returning from a game to the frontend.
    """
    require_scope(request, "config")
    manager = BlinkyProcessManager.get_instance()
    return await manager.game_stop(reason=reason)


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
    result = await manager.stop_animation()
    if result.get("success"):
        await _release_managed_animation(request)
    return result


@router.post("/blinky/effects/stop")
async def blinky_effects_stop(request: Request) -> Dict[str, Any]:
    require_scope(request, "config")
    result = await BlinkyProcessManager.get_instance().stop_effects(
        _mapped_controller_ids(request)
    )
    if result.get("success"):
        await _release_managed_animation(request)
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
# These endpoints handle the translation from our wizard JSON output
# to LEDBlinky's LEDBlinkyInputMap.xml format.

from ..services.led_blinky_translator import LEDBlinkyTranslator, SharedLegendError
from ..services.led_transaction import LEDTransactionError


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
    async with _exclusive_ledblinky_mutation(
        request,
        action="LEDBlinky input-map translation",
    ):
        result = LEDBlinkyTranslator.translate(Path(request.app.state.drive_root))
    
    if result.get("success"):
        logger.info(f"[Translator] Successfully translated {result.get('mappings_count')} mappings")
    else:
        logger.error(f"[Translator] Translation failed: {result.get('error')}")
    
    return result


@router.get("/blinky/shared-legend/status")
async def blinky_shared_legend_status(request: Request) -> Dict[str, Any]:
    """Report whether LEDBlinky and Chuck currently describe the same controls."""

    require_scope(request, "state")
    return await run_in_threadpool(
        LEDBlinkyTranslator.shared_legend_status,
        Path(request.app.state.drive_root),
    )


@router.post("/blinky/shared-legend/preview")
async def blinky_shared_legend_preview(request: Request) -> Dict[str, Any]:
    """Preview the exact InputMap and Settings changes without touching the cabinet."""

    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.shared_legend.preview")
    return await run_in_threadpool(
        LEDBlinkyTranslator.preview_shared_legend,
        Path(request.app.state.drive_root),
    )


@router.post("/blinky/shared-legend/apply")
async def blinky_shared_legend_apply(
    request: Request,
    payload: LEDSharedLegendApplyPayload,
) -> Dict[str, Any]:
    """Apply a reviewed shared-legend transaction, then reload the vendor resident."""

    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.shared_legend.apply")
    if not getattr(request.app.state, "writes_allowed", True):
        raise HTTPException(status_code=403, detail="Cabinet configuration writes are disabled")
    if not payload.confirmed:
        raise HTTPException(
            status_code=409,
            detail="Shared legend apply requires explicit confirmation",
        )
    async with _exclusive_ledblinky_mutation(
        request,
        action="Shared legend apply",
    ) as manager:
        try:
            result = await run_in_threadpool(
                LEDBlinkyTranslator.apply_shared_legend,
                payload.preview_id,
                drive_root=Path(request.app.state.drive_root),
                updated_by=request.headers.get("x-device-id", "unknown"),
            )
        except (LEDTransactionError, SharedLegendError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        if result.get("status") == "applied":
            restart = await manager.restart_configuration()
            result["ledblinky_restart"] = restart
            if not restart.get("success"):
                result["warning"] = (
                    "The shared legend was applied and read back, but commercial "
                    "LEDBlinky did not restart cleanly. Physical output is not verified."
                )
    return result


@router.get("/blinky/translator-status")
async def blinky_translator_status(request: Request) -> Dict[str, Any]:
    """
    Get the translator status including JSON and XML file states.
    """
    require_scope(request, "state")
    return LEDBlinkyTranslator.get_status(Path(request.app.state.drive_root))


@router.get("/blinky/validate-xml")
async def blinky_validate_xml(request: Request) -> Dict[str, Any]:
    """
    Validate the generated LEDBlinkyInputMap.xml file.
    """
    require_scope(request, "state")
    return LEDBlinkyTranslator.validate_xml(Path(request.app.state.drive_root))


# =============================================================================
# NATIVE TOOL LAUNCHERS
# =============================================================================
# These endpoints launch LEDBlinky's native configuration tools.
# We use the vendor tools instead of custom XML generation to avoid
# corrupting the lighting configuration ("Ghost Map" prevention).

import subprocess


@router.get("/blinky/native-integration")
async def blinky_native_integration_status(request: Request) -> Dict[str, Any]:
    require_scope(request, "state")
    return LEDNativeIntegrationService(Path(request.app.state.drive_root)).status()


@router.post("/blinky/native-integration/configure")
async def blinky_configure_native_integration(request: Request) -> Dict[str, Any]:
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.native_integration.configure")
    async with _exclusive_ledblinky_mutation(
        request,
        action="LEDBlinky native integration configuration",
    ):
        try:
            return LEDNativeIntegrationService(
                Path(request.app.state.drive_root)
            ).ensure_launchbox_integration()
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/blinky/tools/controls-editor")
async def blinky_launch_controls_editor(request: Request) -> Dict[str, Any]:
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.controls_editor.launch")
    lease = await _acquire_native_tool_lease(
        request,
        action="LEDBlinky Controls Editor",
    )
    try:
        return await LEDNativeIntegrationService(
            Path(request.app.state.drive_root)
        ).launch_controls_editor(mutation_lease=lease)
    except FileNotFoundError as exc:
        lease.release()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception:
        lease.release()
        raise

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
    lease = await _acquire_native_tool_lease(
        request,
        action="LEDBlinky Input Map",
    )
    try:
        # Use Popen so it opens on server desktop without blocking API
        process = subprocess.Popen(
            [str(exe_path)],
            cwd=str(cwd),
            creationflags=subprocess.CREATE_NEW_CONSOLE
        )
        asyncio.create_task(
            _release_native_tool_lease_after_exit(process, lease)
        )
        logger.info(f"[Blinky] Launched GenLEDBlinkyInputMap.exe")
        return {
            "success": True,
            "message": "Input mapping tool opened on server desktop",
            "tool": "GenLEDBlinkyInputMap.exe"
        }
    except Exception as e:
        lease.release()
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
    lease = await _acquire_native_tool_lease(
        request,
        action="LEDBlinky Config Wizard",
    )
    try:
        process = subprocess.Popen(
            [str(exe_path)],
            cwd=str(cwd),
            creationflags=subprocess.CREATE_NEW_CONSOLE
        )
        asyncio.create_task(
            _release_native_tool_lease_after_exit(process, lease)
        )
        logger.info(f"[Blinky] Launched LEDBlinkyConfigWizard.exe")
        return {
            "success": True,
            "message": "Configuration wizard opened on server desktop",
            "tool": "LEDBlinkyConfigWizard.exe"
        }
    except Exception as e:
        lease.release()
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
    lease = await _acquire_native_tool_lease(
        request,
        action="LEDBlinky Output Test",
    )
    try:
        process = subprocess.Popen(
            [str(exe_path)],
            cwd=str(cwd),
            creationflags=subprocess.CREATE_NEW_CONSOLE
        )
        asyncio.create_task(
            _release_native_tool_lease_after_exit(process, lease)
        )
        logger.info(f"[Blinky] Launched LEDBlinkyOutputTest.exe")
        return {
            "success": True,
            "message": "Output test tool opened on server desktop",
            "tool": "LEDBlinkyOutputTest.exe"
        }
    except Exception as e:
        lease.release()
        logger.error(f"[Blinky] Failed to launch LEDBlinkyOutputTest.exe: {e}")
        return {
            "success": False,
            "error": str(e)
        }


# =============================================================================
# 4-PLAYER CALIBRATION WIZARD (DEPRECATED)
# =============================================================================
# NOTE: This wizard saves to JSON which LEDBlinky cannot read ("Ghost Map").
# For production use, launch GenLEDBlinkyInputMap.exe via /blinky/tools/input-map
# These endpoints are kept for backwards compatibility but should not be used.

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


class WizardBackPayload(BaseModel):
    """Session-bound cursor required to make Back replay-safe."""

    token: str = Field(..., min_length=1, max_length=128)
    expected_current_port: int = Field(..., ge=1, le=256)
    expected_ready_to_finish: bool


def _rgb_output_count_for_players(player_count: int) -> int:
    players = max(2, min(int(player_count), 4))
    logical_controls = sum(10 if player <= 2 else 6 for player in range(1, players + 1))
    return ((logical_controls + 4) * 3) + 3


@router.get("/calibrate/wizard/status")
async def calibrate_wizard_status(request: Request) -> Dict[str, Any]:
    """Get current calibration wizard status."""
    require_scope(request, "state")
    return LEDCalibrationService.get_status().dict()


@router.post("/calibrate/wizard/start")
async def calibrate_wizard_start(request: Request, payload: WizardStartPayload) -> Dict[str, Any]:
    """
    Start a new 4-player LED calibration wizard session.
    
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

    async with _exclusive_ledblinky_mutation(
        request,
        action="LED calibration start",
    ):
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
        }


@router.post("/calibrate/wizard/confirm")
async def calibrate_wizard_confirm(request: Request, payload: WizardConfirmPayload) -> Dict[str, Any]:
    """
    Confirm which button corresponds to the currently blinking port.
    
    The user clicked a button in the GUI - record the mapping and advance.
    """
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.calibration.confirm")
    
    try:
        async with _exclusive_ledblinky_mutation(
            request,
            action="LED calibration confirm",
        ):
            confirmed_port = LEDCalibrationService.get_status().current_port
            session = await LEDCalibrationService.confirm_mapping(
                logical_id=payload.logical_id,
                description=payload.description,
                request=request,
            )
            status = LEDCalibrationService.get_status()
            confirmed_entry = session.mappings.get(str(confirmed_port))
            return {
                "status": "review_ready" if status.ready_to_finish else "confirmed",
                "mapped": payload.logical_id,
                "color_component": confirmed_entry.color_component if confirmed_entry else None,
                "current_port": session.current_port,
                "mapped_count": len(session.mappings),
                "is_active": session.is_active,
                "ready_to_finish": status.ready_to_finish,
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
    _reject_blinky_voice_write(request, "led.calibration.skip")
    
    try:
        async with _exclusive_ledblinky_mutation(
            request,
            action="LED calibration skip",
        ):
            session = await LEDCalibrationService.skip_port(request=request)
            status = LEDCalibrationService.get_status()
            return {
                "status": "review_ready" if status.ready_to_finish else "skipped",
                "current_port": session.current_port,
                "skipped_count": len(session.skipped_ports),
                "is_active": session.is_active,
                "ready_to_finish": status.ready_to_finish,
                "current_device_id": status.current_device_id,
                "current_local_port": status.current_local_port,
                "current_board_index": status.current_board_index,
                "board_count": status.board_count,
            }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/calibrate/wizard/back")
async def calibrate_wizard_back(
    request: Request,
    payload: WizardBackPayload,
) -> Dict[str, Any]:
    """Discard the latest in-memory answer and pulse that output again."""

    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.calibration.back")

    try:
        async with _exclusive_ledblinky_mutation(
            request,
            action="LED calibration back one output",
        ):
            session = await LEDCalibrationService.back_one_output(
                token=payload.token,
                expected_current_port=payload.expected_current_port,
                expected_ready_to_finish=payload.expected_ready_to_finish,
            )
            status = LEDCalibrationService.get_status()
            return {
                "status": "back",
                "current_port": session.current_port,
                "mapped_count": len(session.mappings),
                "skipped_count": len(session.skipped_ports),
                "is_active": session.is_active,
                "ready_to_finish": status.ready_to_finish,
                "current_device_id": status.current_device_id,
                "current_local_port": status.current_local_port,
                "current_board_index": status.current_board_index,
                "board_count": status.board_count,
            }
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/calibrate/wizard/preview")
async def calibrate_wizard_preview(request: Request) -> Dict[str, Any]:
    """Preview the exact canonical mapping diff before applying it."""
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.calibration.preview")
    return await LEDCalibrationService.preview(request=request)


@router.post("/calibrate/wizard/finish")
async def calibrate_wizard_finish(request: Request) -> Dict[str, Any]:
    """
    Finish the calibration wizard and save mappings to JSON.
    """
    require_scope(request, "config")
    _reject_blinky_voice_write(request, "led.calibration.finish")
    try:
        async with _exclusive_ledblinky_mutation(
            request,
            action="LED calibration finish",
        ):
            result = await LEDCalibrationService.finish(request=request)
            logger.info(f"[Calibration] Wizard finished: {result}")
            return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/calibrate/wizard/cancel")
async def calibrate_wizard_cancel(request: Request) -> Dict[str, Any]:
    """
    Cancel the current calibration session without saving.
    """
    require_scope(request, "config")
    async with _exclusive_ledblinky_mutation(
        request,
        action="LED calibration cancel",
    ):
        result = await LEDCalibrationService.cancel()
        logger.info("[Calibration] Wizard cancelled")
        return result
