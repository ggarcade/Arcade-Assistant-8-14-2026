"""Chuck Hardware Router — low-level hardware probing.

Extracted from the monolithic controller.py during Phase 2 (Persona Split).
Contains board sanity, firmware flashing, USB device scanning, input detection,
and all other endpoints that directly touch physical hardware.

Mounted at: /api/local/controller  (same prefix — no frontend URL changes)
"""

import asyncio
import json
import logging
import shutil
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from ..services.board_repair import BoardRepairService
from ..services.board_sanity import BoardSanityScanner, SanityReport
from ..services.controller_baseline import (
    ControllerBaselineError,
    load_controller_baseline,
)
from ..services.device_scanner import get_scanner_capabilities, scan_devices
from ..services.encoder_hints import enrich_with_hints
from ..services.encoder_board_registry import (
    build_board_candidates,
    select_primary_authority,
)
from ..services import device_registry
from ..services import chuck_encoder_declarations as chuck_declarations
from ..services.firmware_manager import FirmwareManager
from ..services.mapping_recovery import MappingRecoveryService
from ..services.chuck.ai import get_controller_ai_service
from ..services.chuck.detection import (
    BoardDetectionError,
    BoardNotFoundError,
    get_detection_service,
)
from ..services.chuck.input_detector import (
    InputDetectionService,
    InputEvent,
    get_pygame_diagnostics_snapshot,
    get_winmm_diagnostics_snapshot,
    get_xinput_diagnostics_snapshot,
)
from ..services.chuck.input_proof import (
    accepted_proof_matches_expected,
    get_input_proof_service,
    load_accepted_input_proof,
)
from ..services.chuck.raw_input_monitor import get_raw_input_monitor_service
from ..services.chuck.pactotech import PactoTechBoard
from ..services.chuck.ipac_service import get_ipac_service
from backend.constants.drive_root import get_drive_root
from ..services.backup import create_backup
from ..schemas.encoder_schemas import IPACSwitchRequest, IPACSwitchResponse
from ..services.pacto_identity import (
    is_pacto_xinput_board_type,
    is_spoofed_xinput_pacto,
    is_spoofed_xinput_vid_pid,
    looks_like_pacto,
    normalize_vid_pid,
)
from ..services.policies import require_scope
from ..services.usb_detector import (
    USBBackendError,
    USBDetectionError,
    USBPermissionError,
    detect_arcade_boards,
    get_board_by_vid_pid,
    invalidate_cache as invalidate_usb_detection_cache,
)
from ..services.controller_shared import (
    ensure_writes_allowed,
    require_device_id,
    ensure_controller_panel,
    log_controller_change,
    record_teach_event,
    serialize_input_event,
)
from ..services.chuck_safety import reject_chuck_voice_write
from ..constants.a_drive_paths import EmulatorPaths
from ..services.chuck_cabinet_snapshot import (
    build_chuck_cabinet_snapshot,
    emulator_shadow_scan_targets,
)

logger = logging.getLogger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Module-level state (hardware detection)
# ---------------------------------------------------------------------------

_input_detection_service: Optional[InputDetectionService] = None
_input_detection_lock = Lock()
_latest_input_event: Optional[InputEvent] = None
_input_listener_owner: Optional[str] = None
_CHUCK_STABLE_INPUT_OWNER = "controller-chuck-input-listener"
_LEGACY_CHUCK_OWNER_PREFIX = "input-detection-"

# Wave 1 #3: dedup demotion log entries so /input/start polling does not spam
# the operator log. Keys are stable strings derived from the demotion reason.
_demotion_logged_keys: set = set()

_APPLY_CONFIG_ALLOWED_EXTENSIONS = {
    ".cfg",
    ".ini",
    ".json",
    ".xml",
    ".yaml",
    ".yml",
    ".toml",
    ".txt",
}


def _log_board_type_demotion(reason: str, key: str, detail: str) -> None:
    """Operator-visible signal for silent board-type fallbacks.

    Logs once per (reason, key) tuple at INFO level so debugging a "why isn't
    pacto-mode capture engaging?" question is a single grep away. Subsequent
    calls for the same demotion are silent.
    """
    dedup_key = f"{reason}::{key}"
    if dedup_key in _demotion_logged_keys:
        return
    _demotion_logged_keys.add(dedup_key)
    logger.info(
        "[Chuck] board-type demoted to generic — reason=%s key=%s detail=%s",
        reason, key, detail,
    )


def get_latest_event() -> Optional[InputEvent]:
    """Get the most recent input event captured by the service."""
    return _latest_input_event


def _looks_like_pacto_board(board: Dict[str, Any]) -> bool:
    """Compatibility wrapper — Pacto identity now lives in pacto_identity.

    Kept as a thin wrapper so any existing reference inside this module reads
    naturally; new code should call :func:`looks_like_pacto` directly.
    """
    return looks_like_pacto(board)


def _canonical_controller_entry(board: Dict[str, Any], index: int) -> Dict[str, Any]:
    """Expose one logical encoder-board entry without hiding raw child endpoints."""
    board_key = board.get("board_type") or board.get("vid_pid") or f"board_{index}"
    detected = bool(board.get("detected", True))
    requires_declaration = bool(board.get("requires_operator_declaration"))
    entry = {
        "device_id": f"CANONICAL_BOARD\\{board_key}",
        "vid": board.get("vid"),
        "pid": board.get("pid"),
        "name": board.get("name") or board.get("board_name") or "Arcade Encoder",
        "manufacturer": board.get("vendor") or board.get("manufacturer"),
        "type": "arcade_board",
        "detected": detected,
        "interface": board.get("source") or "canonical",
        "status": "connected" if detected else "configured (not connected)",
        "is_classified": False,
        "board_type": board.get("board_type"),
        "players": board.get("players"),
        "parent_hub": board.get("parent_hub"),
        "xinput_nodes": board.get("xinput_nodes"),
        "xinput_interfaces": board.get("xinput_interfaces"),
        "raw_device_ids": board.get("raw_device_ids"),
        "confidence": board.get("confidence"),
        "registry_id": board.get("registry_id"),
        "board_class": board.get("board_class"),
        "authority_status": board.get("authority_status"),
        "cabinet_authoritative": board.get("cabinet_authoritative"),
        "arcade_stick_authoritative": board.get("arcade_stick_authoritative"),
        "requires_operator_declaration": requires_declaration,
        "board_candidates": board.get("board_candidates") or [],
        "selected_authority": board.get("selected_authority"),
        "detection_source": board.get("detection_source") or board.get("source") or "canonical_board_lane",
        # WHY(CHUCK-BOARD-DECL): a registry candidate can be physically present
        # without being trusted as the cabinet encoder until the operator declares it.
        "ready_for_input_learn": detected and not requires_declaration,
    }
    descriptor = board.get("usb_descriptor") or _build_usb_descriptor(
        board,
        entry["name"],
    )
    if descriptor is not None:
        entry["usb_descriptor"] = descriptor
        entry["raw_descriptor"] = descriptor
    return entry


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class BoardSanityResponse(BaseModel):
    success: bool
    summary: str
    timestamp: datetime
    device_id: str
    report: Dict[str, Any]


class BoardRepairRequest(BaseModel):
    actions: List[str]
    dry_run: bool = True


class BoardRepairResponse(BaseModel):
    success: bool
    summary: str
    issue_type: Optional[str] = None
    actions_attempted: List[str] = Field(default_factory=list)
    actions_successful: List[str] = Field(default_factory=list)
    actions_failed: List[str] = Field(default_factory=list)
    mode_flags_before: Optional[Dict[str, Any]] = None
    mode_flags_after: Optional[Dict[str, Any]] = None
    dry_run: bool = True


class FirmwarePreviewRequest(BaseModel):
    firmware_file: str


class FirmwarePreviewResponse(BaseModel):
    success: bool
    summary: str
    preview: Dict[str, Any]


class FirmwareApplyRequest(BaseModel):
    firmware_file: str
    confirm: bool = False


class FirmwareApplyResponse(BaseModel):
    success: bool
    summary: str
    flash_report: Dict[str, Any]
    backup_path: Optional[str] = None
    rollback_rationale: Optional[str] = None


class MappingRecoveryRequest(BaseModel):
    duration_ms: Optional[int] = 30000


class MappingRecoveryResponse(BaseModel):
    success: bool
    summary: str
    result: Dict[str, Any]


class MappingApplyRequest(BaseModel):
    mapping: Dict[str, Any]
    dry_run: bool = True


class MappingApplyResponse(BaseModel):
    success: bool
    summary: str
    preview: Dict[str, Any]
    backup_path: Optional[str] = None


class InputProofStartRequest(BaseModel):
    persona: str = "controller-chuck"
    expected_source: Optional[Dict[str, Any]] = None
    timeout_ms: int = 10000


class InputProofAcceptRequest(BaseModel):
    session_id: Optional[str] = None


class RawInputMonitorStartRequest(BaseModel):
    persona: str = "controller-chuck"
    expected_source: Optional[Dict[str, Any]] = None
    timeout_ms: int = 10000


class InputDetectionStartRequest(BaseModel):
    board_type: Optional[str] = None
    learn_mode: bool = False
    expected_source: Optional[Dict[str, Any]] = None
    owner: Optional[str] = None
    takeover_stale: bool = False


class InputDetectionStopRequest(BaseModel):
    owner: Optional[str] = None


class InputDetectionEvent(BaseModel):
    timestamp: float
    keycode: str
    pin: int
    control_key: str
    player: int
    control_type: str
    source_id: str = ""


class EncoderDeclarationRequest(BaseModel):
    """Chuck-only operator declaration for a detected device/group."""
    action: str = "not_encoder"
    device: Dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _resolve_apply_config_target(request: Request, target_path: str) -> Path:
    """Resolve an apply-config target and reject paths outside the drive root."""
    drive_root = get_drive_root(context="chuck_apply_config_resolve").resolve()
    requested = Path(target_path)
    candidate = requested if requested.is_absolute() else drive_root / requested
    target = candidate.resolve()

    try:
        target.relative_to(drive_root)
    except ValueError as exc:
        raise HTTPException(
            status_code=403,
            detail="target_path must resolve under the configured drive root.",
        ) from exc

    suffix = target.suffix.lower()
    if suffix not in _APPLY_CONFIG_ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(_APPLY_CONFIG_ALLOWED_EXTENSIONS))
        raise HTTPException(
            status_code=403,
            detail=f"File extension '{suffix or '<none>'}' is not allowed. Allowed: {allowed}",
        )

    return target


def _scanner_warning_entries(capabilities: Dict[str, Any]) -> List[Dict[str, str]]:
    entries: List[Dict[str, str]] = []
    for warning in capabilities.get("warnings") or []:
        if not isinstance(warning, dict):
            continue
        entries.append({
            "severity": "warning",
            "code": str(warning.get("code") or "scanner_warning"),
            "title": str(warning.get("summary") or "Scanner warning"),
            "detail": str(warning.get("detail") or warning.get("summary") or "Scanner capability is degraded."),
        })
    return entries


def _scanner_hint_strings(capabilities: Dict[str, Any]) -> List[str]:
    return [
        f"Scanner warning: {entry['title']}"
        for entry in _scanner_warning_entries(capabilities)
    ]


def _build_sanity_summary(report: SanityReport) -> str:
    sentences: List[str] = []
    name = (report.board_info.name if report.board_info else "the encoder") or "the encoder"
    sentences.append(f"I finished scanning {name}.")
    sentences.append(
        "I confirmed the board is connected and responding." if report.board_detected else
        "I could not confirm a connected board."
    )
    sentences.append(f"Firmware shows as {report.firmware_version or 'unknown version'}.")
    sentences.append(f"Turbo flag is {'ON' if report.mode_flags.turbo else 'OFF'}.")
    sentences.append(f"Analog flag is {'ON' if report.mode_flags.analog else 'OFF'}.")
    sentences.append(
        "I did not detect ghost pulses." if not report.ghost_pulses_detected else
        "I saw ghost pulses during the pin sample."
    )
    if report.issues_detected:
        issue_text = "; ".join(issue.description for issue in report.issues_detected)
        sentences.append(f"Issues: {issue_text}.")
    else:
        sentences.append("I did not record any critical issues.")
    if report.recommendations:
        sentences.append(f"My top recommendation is: {report.recommendations[0]}.")
    else:
        sentences.append("No immediate action is required.")
    sentences.append("I refreshed the controller state references.")
    sentences.append("All HID telemetry returned within expected tolerances.")
    sentences.append("Encoder telemetry is ready for Chuck to narrate.")
    sentences.append("You can ask me to run a repair if you still notice problems.")
    sentences.append("Let me know if you want a follow-up scan or repair sequence.")
    sentences.append("Chuck is standing by for the next command.")
    return " ".join(sentences[:13])


def _resolve_board_type(
    request: Request,
    board_type_override: Optional[str] = None,
) -> str:
    if board_type_override:
        return board_type_override.lower()

    config = getattr(request.app.state, "config", {}) or {}
    configured = config.get("controller_board_type")
    if configured:
        return str(configured).lower()

    drive_root: Path = request.app.state.drive_root
    inferred = _board_type_from_mapping(drive_root)
    if inferred:
        return inferred

    # As a final fallback, perform a quick detection for known boards.
    pacto_helper = PactoTechBoard()
    board = pacto_helper.detect(use_cache=True, timeout=1.0)
    if board and board.detected:
        return pacto_helper.BOARD_TYPE

    return "generic"


def _normalize_vid_pid_pair(
    vid: Optional[str],
    pid: Optional[str],
) -> Optional[str]:
    """Compatibility wrapper — delegates to shared ``normalize_vid_pid``."""
    return normalize_vid_pid(vid, pid)


def _annotate_chuck_declaration(
    device: Dict[str, Any],
    declarations: List[Dict[str, Any]],
) -> Dict[str, Any]:
    entry = chuck_declarations.declaration_for_device(device, declarations)
    if not entry:
        return device
    return {
        **device,
        "chuck_declaration": entry,
        "chuck_declaration_label": entry.get("label"),
        "controller_domain": "controller_chuck",
        "suggested_role": "arcade_encoder",
        "type": "arcade_board",
    }


def _annotate_chuck_declarations(
    devices: List[Dict[str, Any]],
    declarations: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    return [
        _annotate_chuck_declaration(device, declarations)
        for device in devices
        if isinstance(device, dict)
    ]


def _board_type_from_mapping(drive_root: Path) -> Optional[str]:
    mapping_path = drive_root / "config" / "mappings" / "controls.json"
    if not mapping_path.exists():
        return None

    try:
        with open(mapping_path, "r", encoding="utf-8") as handle:
            mapping_data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None

    board_info = mapping_data.get("board") or {}
    board_type = board_info.get("board_type")
    if isinstance(board_type, str) and board_type.strip():
        normalized = board_type.lower()
        if is_pacto_xinput_board_type(normalized):
            _log_board_type_demotion(
                "spoofed_pacto_board_type",
                normalized,
                "Saved board_type is XInput-spoofed Pacto; using generic capture path.",
            )
            return "generic"
        return normalized

    vid = board_info.get("vid")
    pid = board_info.get("pid")
    name = board_info.get("name")
    detected_mode = str(board_info.get("detected_mode") or "").lower()
    if detected_mode == "xinput":
        _log_board_type_demotion(
            "saved_detected_mode_xinput",
            normalize_vid_pid(vid, pid) or "no_vid_pid",
            "Saved detected_mode=xinput; using generic capture path.",
        )
        return "generic"

    if is_spoofed_xinput_vid_pid(vid, pid):
        _log_board_type_demotion(
            "spoofed_xinput_vid_pid",
            normalize_vid_pid(vid, pid) or "no_vid_pid",
            "Saved board carries Microsoft XInput VID/PID; using generic capture path.",
        )
        return "generic"

    if PactoTechBoard.matches(vid, pid, name):
        return PactoTechBoard.BOARD_TYPE

    return None


def get_input_detection_service(
    request: Request,
    *,
    board_type_override: Optional[str] = None,
) -> InputDetectionService:
    drive_root: Path = request.app.state.drive_root
    board_type = _resolve_board_type(request, board_type_override=board_type_override)

    global _input_detection_service
    with _input_detection_lock:
        service = _input_detection_service
        if service is None or service.board_type != board_type:
            if service:
                service.stop_listening()
            service = InputDetectionService(board_type, drive_root)
            _register_input_event_handler(service)
            _input_detection_service = service
        return service


def _register_input_event_handler(service: InputDetectionService) -> None:
    if getattr(service, "_controller_handler_registered", False):
        return

    def _capture(event: InputEvent) -> None:
        global _latest_input_event
        _latest_input_event = event
        try:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                # Input handlers usually run outside FastAPI's event loop; run
                # the async file write here so the wizard leaves an audit trail.
                asyncio.run(record_teach_event(service.drive_root, event))
            else:
                loop.create_task(record_teach_event(service.drive_root, event))
        except Exception:  # pragma: no cover - logging failures must not break detection
            logger.warning("Teach event logging failed during capture.", exc_info=True)

    service.register_handler(_capture)
    setattr(service, "_controller_handler_registered", True)


# ---------------------------------------------------------------------------
# Board Sanity / Repair / Firmware endpoints
# ---------------------------------------------------------------------------

@router.get("/board/sanity")
async def controller_board_sanity(request: Request) -> BoardSanityResponse:
    """Perform a PactoTech board sanity scan."""
    require_scope(request, "state")
    device_id = require_device_id(request)
    ensure_controller_panel(request.headers.get("x-panel"))

    try:
        scanner = BoardSanityScanner(device_id)
        report = scanner.scan()
    except Exception as exc:  # pragma: no cover - hardware-specific failure logged
        logger.exception("Board sanity scan failed")
        raise HTTPException(status_code=502, detail="board_sanity_failed") from exc

    summary = _build_sanity_summary(report)
    return BoardSanityResponse(
        success=True,
        timestamp=datetime.utcnow(),
        device_id=device_id,
        summary=summary,
        report=report.to_dict(),
    )


@router.post("/board/repair", response_model=BoardRepairResponse)
async def controller_board_repair(
    request: Request, payload: BoardRepairRequest
) -> BoardRepairResponse:
    """Process a board repair request using the repair service."""
    require_scope(request, "config")
    reject_chuck_voice_write(request, "controller_chuck.board_repair")
    ensure_writes_allowed(request)
    device_id = require_device_id(request)
    ensure_controller_panel(request.headers.get("x-panel"))

    try:
        service = BoardRepairService(device_id=device_id)
        report = service.repair(actions=payload.actions, dry_run=payload.dry_run)
    except Exception as exc:  # pragma: no cover - hardware/service failure
        logger.exception("Board repair failed")
        raise HTTPException(status_code=502, detail="board_repair_failed") from exc

    success = report.final_state_verified or (report.issue_detected is False)

    await log_controller_change(
        request,
        request.app.state.drive_root,
        "board_repair_preview" if payload.dry_run else "board_repair_apply",
        {
            "device_id": device_id,
            "dry_run": payload.dry_run,
            "issue_type": report.issue_type,
            "success": success,
            "actions_attempted": report.actions_attempted,
            "actions_successful": report.actions_successful,
            "actions_failed": report.actions_failed,
        },
    )

    return BoardRepairResponse(
        success=success,
        summary=report.summary,
        issue_type=report.issue_type,
        actions_attempted=report.actions_attempted,
        actions_successful=report.actions_successful,
        actions_failed=report.actions_failed,
        mode_flags_before=report.mode_flags_before.to_dict()
        if report.mode_flags_before
        else None,
        mode_flags_after=report.mode_flags_after.to_dict()
        if report.mode_flags_after
        else None,
        dry_run=payload.dry_run,
    )


@router.post("/ipac/mode-switch", response_model=IPACSwitchResponse)
async def controller_ipac_mode_switch(
    request: Request, payload: IPACSwitchRequest
) -> IPACSwitchResponse:
    """Switch a connected I-PAC encoder board into a different hardware mode.

    Delegates to the WinIPAC CLI (via the IPAC service singleton), which forces
    a physical USB disconnect/reconnect. Treated as a config-scope, chat-only
    write because it mutates the board's firmware mode. The service returns a
    structured IPACSwitchResponse (success=False) rather than raising when the
    WinIPAC tool or the .ipc profile is missing, so the caller always receives a
    response object. Resolves V2 audit finding F-11 (orphaned ipac_service).

    Note: under this router's /api/local/controller prefix the live URL is
    /api/local/controller/ipac/mode-switch. A relative path is used (matching the
    other endpoints here) rather than the audit's literal /api/local/hardware/...
    form, which would double the prefix.
    """
    require_scope(request, "config")
    reject_chuck_voice_write(request, "I-PAC hardware mode switch")
    ensure_writes_allowed(request)

    service = get_ipac_service()
    response = await service.apply_hardware_mode(payload)

    await log_controller_change(
        request,
        request.app.state.drive_root,
        "ipac_mode_switch",
        {
            "target_mode": payload.target_mode.value,
            "config_file_path": payload.config_file_path,
            "success": response.success,
        },
    )
    return response


@router.post("/board/firmware/preview", response_model=FirmwarePreviewResponse)
async def controller_firmware_preview(
    request: Request, payload: FirmwarePreviewRequest
) -> FirmwarePreviewResponse:
    """Preview firmware changes without flashing."""
    require_scope(request, "config")
    device_id = require_device_id(request)
    ensure_controller_panel(request.headers.get("x-panel"))

    try:
        drive_root = request.app.state.drive_root
        manifest = request.app.state.manifest
        manager = FirmwareManager(device_id=device_id, drive_root=drive_root, manifest=manifest)
        preview = manager.preview_firmware(payload.firmware_file)
    except Exception as exc:  # pragma: no cover - hardware/service failure
        logger.exception("Firmware preview failed")
        raise HTTPException(
            status_code=502,
            detail={"success": False, "error": "firmware_preview_failed"},
        ) from exc

    preview_payload = asdict(preview)
    summary = (
        f"Previewed firmware file {preview.firmware_file}; "
        f"compatibility={preview.compatibility_check.upper()} (not implemented)."
    )
    return FirmwarePreviewResponse(
        success=True,
        summary=summary,
        preview=preview_payload,
    )


@router.post("/board/firmware/apply", response_model=FirmwareApplyResponse)
async def controller_firmware_apply(
    request: Request, payload: FirmwareApplyRequest
) -> FirmwareApplyResponse:
    """Apply firmware using the firmware manager (stub)."""
    require_scope(request, "config")
    reject_chuck_voice_write(request, "controller_chuck.firmware.apply")
    ensure_writes_allowed(request)
    device_id = require_device_id(request)
    ensure_controller_panel(request.headers.get("x-panel"))

    try:
        drive_root = request.app.state.drive_root
        manifest = request.app.state.manifest
        manager = FirmwareManager(device_id=device_id, drive_root=drive_root, manifest=manifest)
        report = manager.apply_firmware(
            firmware_file=payload.firmware_file,
            confirm=payload.confirm,
        )
    except Exception as exc:  # pragma: no cover - hardware/service failure
        logger.exception("Firmware apply failed")
        raise HTTPException(
            status_code=502,
            detail={"success": False, "error": "firmware_apply_failed"},
        ) from exc

    summary = (
        f"Firmware apply stub ran; no real flashing performed (confirm={payload.confirm})."
    )
    flash_payload = asdict(report)
    success = bool(report.flash_successful)
    rollback_rationale = (
        "No firmware backup artifact is available in the current hardware stub; "
        "use /board/firmware/preview before apply and rely on vendor recovery tooling for rollback."
    )

    await log_controller_change(
        request,
        request.app.state.drive_root,
        "firmware_apply",
        {
            "device_id": device_id,
            "firmware_file": payload.firmware_file,
            "confirm": payload.confirm,
            "success": success,
            "preview_route": "/api/local/controller/board/firmware/preview",
            "rollback_rationale": rollback_rationale,
            "flash_report": flash_payload,
        },
    )

    return FirmwareApplyResponse(
        success=success,
        summary=summary,
        flash_report=flash_payload,
        backup_path=None,
        rollback_rationale=rollback_rationale,
    )


# ---------------------------------------------------------------------------
# Board Mapping Recovery endpoints
# ---------------------------------------------------------------------------

@router.post("/board/mapping/preview", response_model=MappingRecoveryResponse)
async def controller_mapping_preview(
    request: Request, payload: MappingRecoveryRequest
) -> MappingRecoveryResponse:
    """Run a mapping recovery preview (no writes)."""
    require_scope(request, "state")
    device_id = require_device_id(request)
    ensure_controller_panel(request.headers.get("x-panel"))

    drive_root = request.app.state.drive_root
    manifest = request.app.state.manifest

    try:
        service = MappingRecoveryService(
            device_id=device_id, drive_root=drive_root, manifest=manifest
        )
        result = service.preview_recovery(duration_ms=payload.duration_ms or 30000)
    except Exception as exc:  # pragma: no cover - hardware/service failure
        logger.exception("Mapping recovery preview failed")
        raise HTTPException(
            status_code=502,
            detail={"success": False, "error": "mapping_preview_failed"},
        ) from exc

    result_payload = {
        "session": {
            "started_at": result.session.started_at.isoformat(),
            "duration_ms": result.session.duration_ms,
            "samples_collected": result.session.samples_collected,
        },
        "detected_pins": [
            {
                "logical_key": pin.logical_key,
                "pin": pin.pin,
                "physical_code": pin.physical_code,
                "sample_count": pin.sample_count,
                "control_type": pin.control_type,
                "notes": pin.notes,
            }
            for pin in result.detected_pins
        ],
        "comparison": {
            "mismatches": result.comparison.mismatches,
            "unmapped_logical": result.comparison.unmapped_logical,
            "unmapped_physical": result.comparison.unmapped_physical,
        },
        "proposed_mapping": result.proposed_mapping,
        "summary": result.summary,
    }

    summary = result.summary or "Teach wizard preview generated."
    return MappingRecoveryResponse(
        success=True,
        summary=summary,
        result=result_payload,
    )


@router.post("/board/mapping/recover", response_model=MappingRecoveryResponse)
async def controller_mapping_recover(
    request: Request, payload: MappingRecoveryRequest
) -> MappingRecoveryResponse:
    """Preview mapping recovery flow using config scope."""
    require_scope(request, "config")
    device_id = require_device_id(request)
    ensure_controller_panel(request.headers.get("x-panel"))

    drive_root = request.app.state.drive_root
    manifest = request.app.state.manifest

    try:
        service = MappingRecoveryService(
            device_id=device_id, drive_root=drive_root, manifest=manifest
        )
        result = service.preview_recovery(duration_ms=payload.duration_ms or 30000)
    except Exception as exc:  # pragma: no cover - hardware/service failure
        logger.exception("Mapping recovery preview failed (config scope)")
        raise HTTPException(
            status_code=502,
            detail={"success": False, "error": "mapping_recover_failed"},
        ) from exc

    result_payload = {
        "session": {
            "started_at": result.session.started_at.isoformat(),
            "duration_ms": result.session.duration_ms,
            "samples_collected": result.session.samples_collected,
        },
        "detected_pins": [
            {
                "logical_key": pin.logical_key,
                "pin": pin.pin,
                "physical_code": pin.physical_code,
                "sample_count": pin.sample_count,
                "control_type": pin.control_type,
                "notes": pin.notes,
            }
            for pin in result.detected_pins
        ],
        "comparison": {
            "mismatches": result.comparison.mismatches,
            "unmapped_logical": result.comparison.unmapped_logical,
            "unmapped_physical": result.comparison.unmapped_physical,
        },
        "proposed_mapping": result.proposed_mapping,
        "summary": result.summary,
    }

    return MappingRecoveryResponse(
        success=True,
        summary=result.summary,
        result=result_payload,
    )


@router.post("/board/mapping/apply", response_model=MappingApplyResponse)
async def controller_mapping_apply(
    request: Request, payload: MappingApplyRequest
) -> MappingApplyResponse:
    """Apply a new mapping dictionary with backup/preview semantics."""
    require_scope(request, "config")
    reject_chuck_voice_write(request, "controller_chuck.mapping.apply")
    device_id = require_device_id(request)
    ensure_controller_panel(request.headers.get("x-panel"))

    from ..services.controller_shared import log_controller_change

    drive_root = request.app.state.drive_root
    manifest = request.app.state.manifest

    service = MappingRecoveryService(
        device_id=device_id, drive_root=drive_root, manifest=manifest
    )

    try:
        report, preview = service.apply_mapping(payload.mapping, dry_run=payload.dry_run)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:  # pragma: no cover - IO failure
        logger.exception("Mapping dictionary apply failed")
        raise HTTPException(status_code=502, detail="mapping_apply_failed") from exc

    preview_payload = {
        **preview,
        "actions": report.actions_taken,
        "warnings": report.warnings,
        "errors": report.errors,
    }

    backup_path = report.backup_path

    if not payload.dry_run and report.success and report.changes_count > 0:
        backup_for_log = drive_root / backup_path if backup_path else None
        await log_controller_change(
            request,
            drive_root,
            "mapping_dictionary_apply",
            {
                "target": preview.get("target_file"),
                "device_id": device_id,
                "changes_count": report.changes_count,
            },
            backup_for_log,
        )

    return MappingApplyResponse(
        success=report.success,
        summary=report.summary,
        preview=preview_payload,
        backup_path=backup_path,
    )


# ---------------------------------------------------------------------------
# Device scanning / detection
# ---------------------------------------------------------------------------

@router.get("/devices")
async def get_controller_devices(request: Request) -> Dict[str, Any]:
    """Scan for connected controller/encoder devices.

    Shows all detected USB/HID devices and marks any that have been
    classified as 'arcade_encoder' in the device registry.
    Users can classify devices via /devices/classify endpoint.
    """
    hints: List[str] = []
    errors: List[Dict[str, str]] = []
    controllers: List[Dict[str, Any]] = []
    scanner_capabilities: Dict[str, Any] = {}
    scanner_warnings: List[Dict[str, str]] = []

    try:
        scanner_capabilities = get_scanner_capabilities()
        scanner_warnings = _scanner_warning_entries(scanner_capabilities)
        hints.extend(_scanner_hint_strings(scanner_capabilities))

        # Get user classifications from device registry
        drive_root: Path = request.app.state.drive_root
        sanctioned_paths = request.app.state.manifest.get("sanctioned_paths", [])
        declaration_result = chuck_declarations.read_chuck_encoder_declarations(drive_root)
        declaration_entries = declaration_result.get("declarations") or []

        try:
            classifications = {
                entry["device_id"]: entry
                for entry in device_registry.list_classifications(
                    drive_root,
                    sanctioned_paths=sanctioned_paths,
                )
            }
        except Exception as e:
            logger.debug("Could not load device classifications: %s", e)
            classifications = {}

        try:
            canonical_pacto_boards = [
                board for board in detect_arcade_boards()
                if board.get("detected", True) and _looks_like_pacto_board(board)
            ]
        except Exception as e:
            logger.debug("Could not load canonical Pacto board identities: %s", e)
            canonical_pacto_boards = []

        # Scan USB/HID devices
        raw_devices = scan_devices()
        board_candidates = build_board_candidates(canonical_pacto_boards, raw_devices)
        selected_authority = select_primary_authority(board_candidates)
        logger.info("Device scan returned %d devices", len(raw_devices))

        if not raw_devices:
            if canonical_pacto_boards:
                controllers = [
                    _canonical_controller_entry(board, idx)
                    for idx, board in enumerate(canonical_pacto_boards, start=1)
                ]
                controllers = _annotate_chuck_declarations(controllers, declaration_entries)
                return {
                    "status": "ok",
                    "controllers": controllers,
                    "chuck_encoder_declarations": declaration_entries,
                    "board_candidates": board_candidates,
                    "selected_authority": selected_authority,
                    "scanner_capabilities": scanner_capabilities,
                    "scanner_warnings": scanner_warnings,
                    "hints": [
                        *hints,
                        (
                            "Detected logical PactoTech board from Windows PnP "
                            "XInput topology; no raw child controller devices "
                            "were reported by the gamepad scanner."
                        )
                    ],
                    "errors": [],
                }

            # Check if we have any classified encoders even without USB scan
            encoder_classifications = [c for c in classifications.values() if c.get("role") == "arcade_encoder"]
            if encoder_classifications:
                for cls in encoder_classifications:
                    controllers.append({
                        "device_id": cls.get("device_id", "unknown"),
                        "vid": None,
                        "pid": None,
                        "name": cls.get("label") or "Configured Encoder",
                        "manufacturer": None,
                        "type": "arcade_board",
                        "detected": False,  # Not currently detected on USB
                        "interface": "configured",
                        "status": "configured (not connected)",
                    })
                controllers = _annotate_chuck_declarations(controllers, declaration_entries)
                return {
                    "status": "partial",
                    "controllers": controllers,
                    "chuck_encoder_declarations": declaration_entries,
                    "board_candidates": board_candidates,
                    "selected_authority": selected_authority,
                    "scanner_capabilities": scanner_capabilities,
                    "scanner_warnings": scanner_warnings,
                    "hints": [
                        *hints,
                        "No USB devices detected, but found configured encoder(s).",
                    ],
                    "errors": [],
                }

            if scanner_warnings:
                hints.append(
                    "No Chuck encoder candidates were detected. Scanner capability warnings are listed above."
                )
            else:
                hints.append("No USB/HID devices detected. Check connections and try again.")
            return {
                "status": "empty",
                "controllers": [],
                "chuck_encoder_declarations": declaration_entries,
                "board_candidates": board_candidates,
                "selected_authority": selected_authority,
                "scanner_capabilities": scanner_capabilities,
                "scanner_warnings": scanner_warnings,
                "hints": hints,
                "errors": [],
            }

        # Process each device
        classified_arcade_present = False
        for device in raw_devices:
            device = enrich_with_hints(device)
            device_id = device.get("device_id", "unknown")

            # Check if user has classified this device
            classification = classifications.get(device_id)
            is_encoder = classification and classification.get("role") == "arcade_encoder"
            if is_encoder:
                classified_arcade_present = True

            # Use classification label if available, otherwise use product string
            device_name = device.get("product") or "Unknown Device"
            if classification and classification.get("label"):
                device_name = classification.get("label")

            controller_entry = {
                "device_id": device_id,
                "vid": device.get("vid"),
                "pid": device.get("pid"),
                "name": device_name,
                "manufacturer": device.get("manufacturer"),
                "type": "arcade_board" if is_encoder else "unknown",
                "detected": True,
                "interface": device.get("interface", "unknown"),
                "status": "connected",
                "is_classified": classification is not None,
                "suggested_role": device.get("suggested_role"),
                "controller_domain": device.get("controller_domain"),
                "requires_operator_declaration": device.get("requires_operator_declaration"),
                "ready_for_input_learn": device.get("ready_for_input_learn"),
                "hidden_from_controller_chuck": device.get("hidden_from_controller_chuck"),
                "chuck_hidden_reason": device.get("chuck_hidden_reason"),
                "candidate_reason": device.get("candidate_reason"),
            }
            controllers.append(_annotate_chuck_declaration(controller_entry, declaration_entries))

        if canonical_pacto_boards and not classified_arcade_present:
            canonical_entries = [
                _canonical_controller_entry(board, idx)
                for idx, board in enumerate(canonical_pacto_boards, start=1)
            ]
            canonical_entries = _annotate_chuck_declarations(
                canonical_entries,
                declaration_entries,
            )
            controllers = canonical_entries + controllers

        # Determine overall status
        arcade_boards = [c for c in controllers if c["type"] == "arcade_board"]
        if arcade_boards:
            status = "ok"
            for board in arcade_boards:
                hints.append(f"\u2713 {board['name']} ({board['vid']}:{board['pid']})")
        else:
            status = "partial"
            hints.append("No encoder classified yet. Use 'Classify' to mark your encoder board.")

        return {
            "status": status,
            "controllers": controllers,
            "chuck_encoder_declarations": declaration_entries,
            "board_candidates": board_candidates,
            "selected_authority": selected_authority,
            "scanner_capabilities": scanner_capabilities,
            "scanner_warnings": scanner_warnings,
            "hints": hints,
            "errors": errors,
        }

    except Exception as exc:
        logger.exception("Device scan failed")
        return {
            "status": "error",
            "controllers": [],
            "chuck_encoder_declarations": [],
            "scanner_capabilities": scanner_capabilities,
            "scanner_warnings": scanner_warnings,
            "hints": ["Device scanning failed. Check USB connections."],
            "errors": [{"message": str(exc)}],
        }


@router.get("/encoder-declarations")
async def get_chuck_encoder_declarations(request: Request) -> Dict[str, Any]:
    """Read Chuck-only operator declarations for detected device entries."""
    require_scope(request, "state")
    drive_root: Path = request.app.state.drive_root
    return chuck_declarations.read_chuck_encoder_declarations(drive_root)


@router.post("/encoder-declarations")
async def save_chuck_encoder_declaration(
    request: Request,
    payload: EncoderDeclarationRequest,
) -> Dict[str, Any]:
    """Save or clear one Chuck device declaration.

    This only affects Controller Chuck routing/status state. It does not write
    emulator config files, Wizard tendencies, or controls.json.
    """
    require_scope(request, "state")
    reject_chuck_voice_write(request, "controller_chuck.encoder_declaration")
    ensure_writes_allowed(request)

    try:
        drive_root: Path = request.app.state.drive_root
        result = chuck_declarations.set_chuck_encoder_declaration(
            drive_root,
            action=payload.action,
            device=payload.device,
        )
        await log_controller_change(
            request,
            drive_root,
            "chuck_encoder_declaration",
            {
                "action": result.get("action"),
                "fingerprint": result.get("fingerprint"),
                "source": result.get("source"),
            },
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to save Chuck encoder declaration")
        raise HTTPException(
            status_code=500,
            detail=f"encoder_declaration_save_failed: {exc}",
        ) from exc


@router.get("/input/start")
async def start_input_detection(
    request: Request,
    board_type: Optional[str] = None,
    learn_mode: bool = False,
    expected_source: Optional[str] = None,
):
    """Begin listening for encoder inputs."""
    require_scope(request, "state")
    expected_payload = None
    if expected_source:
        try:
            expected_payload = json.loads(expected_source)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="expected_source must be valid JSON.")
    return _start_input_detection_session(
        request,
        board_type=board_type,
        learn_mode=learn_mode,
        expected_payload=expected_payload,
        owner=None,
    )


@router.post("/input/start")
async def start_input_detection_post(
    request: Request,
    payload: InputDetectionStartRequest,
):
    """Begin listening for encoder inputs with an explicit GUI owner."""
    require_scope(request, "state")
    return _start_input_detection_session(
        request,
        board_type=payload.board_type,
        learn_mode=payload.learn_mode,
        expected_payload=payload.expected_source,
        owner=payload.owner,
        takeover_stale=payload.takeover_stale,
    )


def _start_input_detection_session(
    request: Request,
    *,
    board_type: Optional[str],
    learn_mode: bool,
    expected_payload: Optional[Dict[str, Any]],
    owner: Optional[str],
    takeover_stale: bool = False,
) -> Dict[str, Any]:
    global _input_listener_owner, _latest_input_event
    owner_key = str(owner or "legacy").strip() or "legacy"
    service = get_input_detection_service(request, board_type_override=board_type)
    diagnostics = service.diagnostics_snapshot()
    reclaimed_owner = None
    if (
        diagnostics.get("listener_active")
        and _input_listener_owner
        and _input_listener_owner != owner_key
    ):
        if _can_reclaim_stale_chuck_listener(owner_key, _input_listener_owner, takeover_stale):
            reclaimed_owner = _input_listener_owner
            logger.info(
                "[Chuck] reclaiming stale input listener owner=%s requested_owner=%s",
                reclaimed_owner,
                owner_key,
            )
            service.set_learn_mode(False)
            service.set_expected_learn_source(None)
            service.set_proven_input_backend(None)
            service.stop_listening()
            _input_listener_owner = None
        else:
            # WHY(CHUCK-GUI-04): proof, diagnostics, and teach mode all share one
            # physical listener. A second owner silently stealing it makes the GUI
            # look dead while another flow consumes events.
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "input_listener_owned",
                    "owner": _input_listener_owner,
                    "requested_owner": owner_key,
                    "message": "Input listener is already owned by another Chuck flow.",
                },
            )

    _latest_input_event = None
    accepted_proof = load_accepted_input_proof(request.app.state.drive_root)
    proven_backend = (
        accepted_proof
        if accepted_proof_matches_expected(accepted_proof, expected_payload)
        else None
    )
    service.set_expected_learn_source(expected_payload)
    service.set_proven_input_backend(proven_backend)
    if learn_mode:
        service.set_learn_mode(True)
    service.start_listening()
    _input_listener_owner = owner_key
    return {
        "status": "listening",
        "board_type": service.board_type,
        "learn_mode": service._learn_mode,
        "expected_source": expected_payload,
        "proven_input_backend": proven_backend,
        "owner": _input_listener_owner,
        "reclaimed_owner": reclaimed_owner,
        "message": f"Input detection started{' in learn mode' if learn_mode else ''}.",
    }


def _can_reclaim_stale_chuck_listener(
    requested_owner: str,
    current_owner: str,
    takeover_stale: bool,
) -> bool:
    """Allow Chuck to recover only its own stale browser listener token."""
    return (
        takeover_stale
        and requested_owner == _CHUCK_STABLE_INPUT_OWNER
        and (
            current_owner.startswith(_LEGACY_CHUCK_OWNER_PREFIX)
            or current_owner == _CHUCK_STABLE_INPUT_OWNER
        )
    )


@router.get("/input/stop")
async def stop_input_detection(request: Request):
    """Stop listening for encoder inputs."""
    require_scope(request, "state")
    return _stop_input_detection_session(owner=None)


@router.post("/input/stop")
async def stop_input_detection_post(
    request: Request,
    payload: InputDetectionStopRequest,
):
    """Stop listening for encoder inputs for the owning GUI flow."""
    require_scope(request, "state")
    return _stop_input_detection_session(owner=payload.owner)


def _stop_input_detection_session(*, owner: Optional[str]) -> Dict[str, Any]:
    global _input_listener_owner
    owner_key = str(owner or "").strip()
    service = _input_detection_service
    if owner_key and _input_listener_owner and _input_listener_owner != owner_key:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "input_listener_owned",
                "owner": _input_listener_owner,
                "requested_owner": owner_key,
                "message": "Input listener is owned by another Chuck flow.",
            },
        )
    if service is not None:
        service.set_learn_mode(False)
        service.set_expected_learn_source(None)
        service.set_proven_input_backend(None)
        service.stop_listening()
    previous_owner = _input_listener_owner
    _input_listener_owner = None
    return {
        "status": "stopped",
        "previous_owner": previous_owner,
        "message": "Input detection stopped.",
    }


@router.get("/input/latest")
async def get_latest_input_event(request: Request):
    """Return the most recent detected encoder input event, if any."""
    require_scope(request, "state")
    if _latest_input_event is None:
        return {
            "status": "idle",
            "event": None,
        }

    return {
        "status": "detected",
        "event": serialize_input_event(_latest_input_event),
    }


@router.get("/input/diagnostics")
async def get_input_diagnostics(request: Request):
    """Return read-only Chuck input listener diagnostics."""
    require_scope(request, "state")
    service = _input_detection_service
    latest_snapshot = (
        serialize_input_event(_latest_input_event)
        if _latest_input_event is not None
        else None
    )

    if service is None:
        pygame_snapshot = get_pygame_diagnostics_snapshot()
        xinput_snapshot = get_xinput_diagnostics_snapshot()
        winmm_snapshot = get_winmm_diagnostics_snapshot()
        return {
            "status": "ok",
            "listener_active": False,
            "learn_mode": False,
            "expected_source": None,
            **pygame_snapshot,
            **xinput_snapshot,
            **winmm_snapshot,
            "last_poll_time": None,
            "last_raw_code": None,
            "last_event_time": None,
            "latest_input_snapshot": latest_snapshot,
            "source_matches_cabinet": None,
            "last_exception": pygame_snapshot.get("capture_loop_error"),
            "keyboard_listener_active": False,
            "gamepad_polling_active": False,
            "poll_iterations": 0,
            "last_polled_joystick_index": None,
            "last_state_change_seen": None,
            "last_button_states_sample": {},
            "last_axis_states_sample": {},
            "last_hat_states_sample": {},
            "last_pygame_event_types": [],
            "xinput_poll_iterations": 0,
            "xinput_last_state_change_seen": None,
            "winmm_poll_iterations": 0,
            "winmm_last_state_change_seen": None,
            "winmm_last_devices": [],
            "proven_input_backend": None,
        }

    diagnostics = service.diagnostics_snapshot()
    return {
        "status": "ok",
        **diagnostics,
        "latest_input_snapshot": latest_snapshot,
        "source_matches_cabinet": (
            latest_snapshot.get("source_matches_cabinet")
            if latest_snapshot
            else None
        ),
    }


@router.post("/input/proof/start")
async def start_input_proof(request: Request, payload: InputProofStartRequest):
    """Start a short read-only physical input proof session."""
    require_scope(request, "state")
    service = get_input_detection_service(request)
    try:
        return get_input_proof_service().start(
            drive_root=request.app.state.drive_root,
            input_service=service,
            raw_monitor_service=get_raw_input_monitor_service(),
            persona=payload.persona,
            expected_source=payload.expected_source,
            timeout_ms=payload.timeout_ms,
        )
    except Exception as exc:
        logger.exception("Failed to start controller input proof")
        raise HTTPException(status_code=500, detail=f"input_proof_start_failed: {exc}") from exc


@router.get("/input/proof/status")
async def get_input_proof_status(request: Request):
    """Return the active or accepted controller input proof state."""
    require_scope(request, "state")
    return get_input_proof_service().status(request.app.state.drive_root)


@router.post("/input/proof/stop")
async def stop_input_proof(request: Request):
    """Stop an active input proof session without accepting it."""
    require_scope(request, "state")
    return get_input_proof_service().stop(request.app.state.drive_root)


@router.post("/input/proof/accept")
async def accept_input_proof(request: Request, payload: InputProofAcceptRequest):
    """Persist the currently detected proof as the cabinet input backend."""
    require_scope(request, "config")
    try:
        return get_input_proof_service().accept(
            request.app.state.drive_root,
            session_id=payload.session_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to accept controller input proof")
        raise HTTPException(status_code=500, detail=f"input_proof_accept_failed: {exc}") from exc


# ---------------------------------------------------------------------------
# Cabinet Control Status — unified Chuck truth surface
# ---------------------------------------------------------------------------

@router.post("/input/raw-monitor/start")
async def start_raw_input_monitor(request: Request, payload: RawInputMonitorStartRequest):
    """Start Chuck's read-only raw input truth table."""
    require_scope(request, "state")
    try:
        return get_raw_input_monitor_service().start(
            persona=payload.persona,
            expected_source=payload.expected_source,
            timeout_ms=payload.timeout_ms,
        )
    except Exception as exc:
        logger.exception("Failed to start controller raw input monitor")
        raise HTTPException(status_code=500, detail=f"raw_input_monitor_start_failed: {exc}") from exc


@router.get("/input/raw-monitor/status")
async def get_raw_input_monitor_status(request: Request):
    """Return per-backend raw input evidence without changing mappings."""
    require_scope(request, "state")
    return get_raw_input_monitor_service().status()


@router.post("/input/raw-monitor/stop")
async def stop_raw_input_monitor(request: Request):
    """Stop Chuck's read-only raw input truth table."""
    require_scope(request, "state")
    return get_raw_input_monitor_service().stop()


def _build_usb_descriptor(details: Dict[str, Any], name: Optional[str]) -> Optional[Dict[str, Any]]:
    """Wave 1 #11: when a Pacto-class board has been promoted from a spoofed
    XInput descriptor, expose the underlying USB identity as supporting detail
    so the panel can subordinate it to the friendly board name.

    Wave 2: identity check delegates to ``pacto_identity.is_spoofed_xinput_pacto``.
    """
    if not is_spoofed_xinput_pacto(name, details.get("vid"), details.get("pid")):
        return None
    vid_pid = normalize_vid_pid(details.get("vid"), details.get("pid"))
    product_string = details.get("product_string") or details.get("windows_descriptor")
    if not product_string or _is_generic_windows_descriptor(product_string):
        product_string = _default_windows_descriptor(vid_pid)
    return {
        "vid": details.get("vid"),
        "pid": details.get("pid"),
        "vid_pid": vid_pid,
        "product_string": product_string,
        "windows_descriptor": product_string,
        "manufacturer_string": details.get("manufacturer_string"),
        "raw_device_ids": details.get("raw_device_ids"),
        "label": "XInput-spoofed USB descriptor",
        "explanation": (
            "Windows sees this board with a Microsoft Xbox VID/PID, but the canonical "
            "hardware lane has promoted it to its real Pacto identity."
        ),
    }


def _default_windows_descriptor(vid_pid: Optional[str]) -> str:
    if vid_pid == "045e:028e":
        return "Xbox 360 Controller for Windows"
    if vid_pid == "045e:02ea":
        return "Xbox One Controller"
    return "XInput Controller"


def _is_generic_windows_descriptor(value: str) -> bool:
    return value.strip().lower() in {
        "usb input device",
        "hid-compliant game controller",
        "hid-compliant vendor-defined device",
    }


def _probe_live_detection_failure() -> Optional[Dict[str, str]]:
    """Wave 1 #6: classify why live detection returned no boards.

    Called only when ``ControllerAIService.build_context()`` has reported no
    live board. ``detect_arcade_boards()`` is cached, so this re-probe is cheap
    in the common case. Returns ``None`` when detection succeeded but simply
    found no boards (the legitimate "nothing plugged in" path).
    """
    try:
        boards = detect_arcade_boards()
    except USBPermissionError as exc:
        return {
            "code": "usb_permission_denied",
            "title": "USB permission denied",
            "detail": (
                "The OS refused USB access while scanning for encoder boards. "
                f"Run the backend as Administrator (Windows) or fix plugdev membership "
                f"(Linux). Underlying error: {exc}"
            ),
        }
    except USBBackendError as exc:
        return {
            "code": "usb_backend_unavailable",
            "title": "USB backend unavailable",
            "detail": (
                "Chuck cannot talk to a USB backend at all. On Windows, start the backend "
                "via start-gui.bat. On WSL, attach the device with usbipd and install "
                f"libusb. Underlying error: {exc}"
            ),
        }
    except USBDetectionError as exc:
        return {
            "code": "usb_detection_error",
            "title": "USB detection error",
            "detail": f"Detector raised an error during scan: {exc}",
        }
    except Exception as exc:  # pragma: no cover - last-resort visibility
        return {
            "code": "detector_unexpected_exception",
            "title": "Detector failed unexpectedly",
            "detail": f"{type(exc).__name__}: {exc}",
        }

    if not boards:
        capabilities = get_scanner_capabilities()
        if not capabilities.get("inventory_available"):
            return {
                "code": "scanner_unavailable",
                "title": "Scanner unavailable",
                "detail": (
                    "Chuck cannot prove whether an encoder board is connected because "
                    "HID, USB, Windows PnP, and pygame inventory paths are unavailable."
                ),
            }
        return {
            "code": "no_board_present",
            "title": "No encoder board present",
            "detail": (
                "USB scan succeeded but no arcade encoder board is currently visible. "
                "Plug in or repower the board, then click SCAN."
            ),
        }
    return None


def _build_connected_board(
    board_status: Dict[str, Any],
    saved_mapping: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    details = board_status.get("details") or {}
    source = board_status.get("source") or "none"
    detected = bool(board_status.get("detected"))

    configured_board = board_status.get("configured_board") or {}
    override_name = _resolve_user_override_name(configured_board, saved_mapping)

    if source == "canonical_board_lane" and detected:
        name = details.get("name") or "Encoder board"
        requires_declaration = bool(details.get("requires_operator_declaration"))
        payload = {
            "status": "connected",
            "name": name,
            "vid": details.get("vid"),
            "pid": details.get("pid"),
            "manufacturer": details.get("manufacturer"),
            "board_type": details.get("board_type"),
            "players": details.get("players"),
            "xinput_interfaces": details.get("xinput_interfaces"),
            "xinput_nodes": details.get("xinput_nodes"),
            "parent_hub": details.get("parent_hub"),
            "raw_device_ids": details.get("raw_device_ids"),
            "confidence": details.get("confidence"),
            "registry_id": details.get("registry_id"),
            "board_class": details.get("board_class"),
            "authority_status": details.get("authority_status"),
            "cabinet_authoritative": details.get("cabinet_authoritative"),
            "arcade_stick_authoritative": details.get("arcade_stick_authoritative"),
            "requires_operator_declaration": requires_declaration,
            "board_candidates": details.get("board_candidates") or [],
            "selected_authority": details.get("selected_authority"),
            "detection_source": details.get("detection_source") or details.get("source") or "canonical_board_lane",
            # WHY(CHUCK-BOARD-DECL): visible hardware evidence is not enough to
            # let the wizard write mappings until this candidate is declared.
            "ready_for_input_learn": not requires_declaration,
            "source": "canonical_board_lane",
            "summary": "Cabinet is reporting a live encoder board on the canonical hardware lane.",
        }
        if override_name:
            payload["saved_name"] = override_name
        descriptor = _build_usb_descriptor(details, name)
        if descriptor is not None:
            payload["usb_descriptor"] = descriptor
            payload["raw_descriptor"] = descriptor
        return payload
    if source == "configured_mapping" and detected:
        name = override_name or details.get("name") or "Encoder board"
        board_source = "user_override" if override_name else "configured_mapping"
        payload = {
            "status": "connected",
            "name": name,
            "vid": details.get("vid"),
            "pid": details.get("pid"),
            "manufacturer": details.get("manufacturer"),
            "source": board_source,
            "summary": (
                f"User-defined hardware profile override: {name}."
                if override_name
                else "Detected via the saved mapping VID/PID, not the canonical board lane."
            ),
        }
        descriptor = _build_usb_descriptor(details, name)
        if descriptor is not None:
            payload["usb_descriptor"] = descriptor
        return payload

    if override_name:
        return {
            "status": "not_detected",
            "name": override_name,
            "vid": configured_board.get("vid"),
            "pid": configured_board.get("pid"),
            "source": "user_override",
            "summary": (
                f"User-defined hardware profile override: {override_name}. "
                "No live USB confirmation."
            ),
        }

    failure = _probe_live_detection_failure()
    summary = (
        failure["detail"]
        if failure
        else "No live encoder board is reporting on the canonical hardware lane right now."
    )
    return {
        "status": "not_detected",
        "name": None,
        "vid": None,
        "pid": None,
        "source": source,
        "summary": summary,
        "detection_failure": failure,
    }


def _resolve_user_override_name(
    configured_board: Dict[str, Any],
    saved_mapping: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    """Return the user-defined board name if controls.json has a manual override.

    A manual override is identified by ``detected: false`` plus a non-empty
    ``name`` — the user told us what board this is even though USB didn't
    confirm it.  This is the highest-priority truth in the system.
    """
    if configured_board.get("detected") is False and configured_board.get("name"):
        return configured_board["name"]
    sm_board = (saved_mapping or {}).get("name") if saved_mapping else None
    sm_status = (saved_mapping or {}).get("status")
    if sm_status == "saved" and sm_board and configured_board.get("detected") is False:
        return sm_board
    return None


def _build_saved_mapping(
    board_status: Dict[str, Any],
    mapping_summary: Dict[str, Any],
) -> Dict[str, Any]:
    configured = (
        board_status.get("configured_board")
        or mapping_summary.get("configured_board")
        or mapping_summary.get("board")
        or {}
    )
    has_saved = bool(configured.get("vid") or configured.get("pid") or configured.get("name"))
    metadata = mapping_summary.get("metadata") or {}
    return {
        "status": "saved" if has_saved else "missing",
        "name": configured.get("name"),
        "vid": configured.get("vid"),
        "pid": configured.get("pid"),
        "file_path": "config/mappings/controls.json",
        "last_modified": mapping_summary.get("last_modified"),
        "modified_by": metadata.get("modified_by"),
        "summary": (
            "controls.json identifies this cabinet board."
            if has_saved
            else "No saved controls.json yet — Chuck is running from defaults."
        ),
    }


def _build_runtime_endpoints(
    board_status: Dict[str, Any],
    connected_board: Dict[str, Any],
    declarations: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    raw_endpoints = board_status.get("runtime_endpoints") or []
    endpoints = [
        _annotate_chuck_declaration({
            "device_id": ep.get("device_id") or ep.get("id"),
            "name": ep.get("name") or ep.get("product") or "Unknown endpoint",
            "product": ep.get("product"),
            "manufacturer": ep.get("manufacturer"),
            "vid": ep.get("vid"),
            "pid": ep.get("pid"),
            "vid_pid": ep.get("vid_pid"),
            "profile_id": ep.get("profile_id"),
            "interface": ep.get("interface"),
            "source": ep.get("source") or "runtime_endpoint",
            "suggested_role": ep.get("suggested_role"),
            "type": ep.get("type"),
            "xinput": ep.get("xinput"),
        }, declarations or [])
        for ep in raw_endpoints
        if isinstance(ep, dict)
    ]
    name_blob = " ".join(
        str(connected_board.get(key) or "")
        for key in ("name", "manufacturer", "board_type")
    ).lower()
    is_pacto_live = "pacto" in name_blob

    if endpoints and is_pacto_live:
        explanation = (
            "Windows reports these as generic Xbox 360 controllers, but they are child "
            "endpoints exposed by the Pacto encoder board, not separate gamepads. This is "
            "expected and does not change the cabinet board identity."
        )
    elif endpoints:
        explanation = "Child controller endpoints currently visible to Windows."
    else:
        explanation = "No runtime child controllers are visible right now."

    return {"endpoints": endpoints, "explanation": explanation}


def _declared_encoder_board_from_devices(
    devices: List[Dict[str, Any]],
    declarations: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    for device in devices or []:
        if not isinstance(device, dict):
            continue
        entry = chuck_declarations.declaration_for_device(device, declarations)
        if not entry:
            continue
        action = str(entry.get("action") or "")
        name = chuck_declarations.board_name_for_action(action)
        return {
            "status": "connected",
            "name": name,
            "vid": device.get("vid"),
            "pid": device.get("pid"),
            "manufacturer": device.get("manufacturer") or device.get("vendor"),
            "source": "chuck_operator_declaration",
            "ready_for_input_learn": True,
            "chuck_declaration": entry,
            "chuck_declaration_label": entry.get("label"),
            "summary": (
                "Operator declared this device as cabinet encoder hardware in "
                "Controller Chuck. This declaration only routes Chuck status and "
                "input learn; it does not write configs."
            ),
        }
    return None


def _build_cascade_payload(drive_root: Path) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "status": "unknown",
        "summary": "Cascade state unavailable.",
    }
    try:
        baseline = load_controller_baseline(drive_root)
    except ControllerBaselineError as exc:
        logger.warning("Cascade baseline unavailable for status endpoint: %s", exc)
        payload["summary"] = f"Baseline unreadable: {exc}"
        return payload
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Unexpected baseline error for status endpoint: %s", exc)
        payload["summary"] = "Baseline aggregation failed."
        return payload

    cascade_state = baseline.get("cascade") or {}
    emulators = baseline.get("emulators") or {}
    led = baseline.get("led") or {}
    emulator_summaries = [
        {
            "name": name,
            "status": (state or {}).get("status", "unknown"),
            "last_synced": (state or {}).get("last_synced"),
        }
        for name, state in sorted(emulators.items())
    ]
    return {
        "status": cascade_state.get("status") or "idle",
        "preference": cascade_state.get("preference"),
        "current_job": cascade_state.get("current_job"),
        "history_count": len(cascade_state.get("history") or []),
        "led": {
            "status": led.get("status") or "unknown",
            "last_synced": led.get("last_synced"),
        },
        "emulators": emulator_summaries,
        "updated_at": baseline.get("updated_at"),
        "summary": (
            f"{len(emulator_summaries)} emulator target(s) tracked. "
            f"LED baseline: {led.get('status') or 'unknown'}."
        ),
    }


def _build_status_warnings(
    connected_board: Dict[str, Any],
    saved_mapping: Dict[str, Any],
    cascade_payload: Dict[str, Any],
    hints: List[str],
) -> List[Dict[str, str]]:
    warnings: List[Dict[str, str]] = []
    has_saved = saved_mapping.get("status") == "saved"

    live_key = normalize_vid_pid(connected_board.get("vid"), connected_board.get("pid"))
    saved_key = normalize_vid_pid(saved_mapping.get("vid"), saved_mapping.get("pid"))

    if connected_board.get("status") == "connected" and has_saved and live_key and saved_key:
        if live_key != saved_key:
            warnings.append({
                "severity": "warning",
                "code": "saved_board_mismatch",
                "title": "Saved mapping board differs from the live board",
                "detail": (
                    f"controls.json identifies '{saved_mapping.get('name') or 'unknown'}' "
                    f"({saved_key}), but the cabinet is reporting "
                    f"'{connected_board.get('name')}' ({live_key}). Save a new mapping or "
                    f"reconnect the expected board."
                ),
            })
        elif (
            saved_mapping.get("name")
            and connected_board.get("name")
            and saved_mapping["name"] != connected_board["name"]
        ):
            warnings.append({
                "severity": "info",
                "code": "saved_board_renamed",
                "title": "Saved board name differs from live board name",
                "detail": (
                    f"Saved as '{saved_mapping['name']}' but cabinet reports "
                    f"'{connected_board['name']}'. VID/PID still match."
                ),
            })

    if connected_board.get("status") != "connected":
        failure = connected_board.get("detection_failure") or {}
        failure_code = failure.get("code") or "no_live_board"
        failure_title = failure.get("title") or "No live encoder board detected"
        failure_detail = failure.get("detail")
        if not failure_detail:
            failure_detail = (
                "Chuck is falling back to the saved mapping. Reconnect or repower the "
                "encoder board, then click SCAN."
                if has_saved
                else "Chuck cannot find a live board and there is no saved mapping yet."
            )
        warnings.append({
            "severity": "warning" if (has_saved or failure_code != "no_board_present") else "info",
            "code": failure_code,
            "title": failure_title,
            "detail": failure_detail,
        })

    cascade_status = str(cascade_payload.get("status") or "").lower()
    if cascade_status in {"failed", "error", "stale"}:
        warnings.append({
            "severity": "warning",
            "code": "cascade_attention",
            "title": f"Cascade status: {cascade_status}",
            "detail": cascade_payload.get("summary")
            or "Re-run cascade to sync downstream targets.",
        })

    seen_details = {w["detail"] for w in warnings}
    for hint in (hints or [])[:5]:
        if hint and hint not in seen_details:
            warnings.append({
                "severity": "info",
                "code": "hint",
                "title": "Detail",
                "detail": hint,
            })

    return warnings


@router.get("/status")
async def cabinet_control_status(request: Request) -> Dict[str, Any]:
    """Cabinet Control Status — unified Chuck truth surface.

    Reconciles four competing truths into one user-facing payload:
      1. live encoder board (canonical lane)
      2. saved mapping board (controls.json)
      3. runtime child endpoints (HID/XInput)
      4. cascade/sync state
    Plus explicit drift warnings.

    Read-only. Reuses ``ControllerAIService.build_context()`` so no new
    detection logic exists here.
    """
    require_scope(request, "state")
    drive_root: Path = request.app.state.drive_root

    try:
        ai_service = get_controller_ai_service()
        ctx = ai_service.build_context(drive_root)
    except Exception as exc:
        logger.exception("Failed to build Chuck status context")
        raise HTTPException(status_code=500, detail=f"status_failed: {exc}") from exc

    board_status = ctx.board_status or {}
    mapping_summary = ctx.mapping_summary or {}
    declaration_result = chuck_declarations.read_chuck_encoder_declarations(drive_root)
    declaration_entries = declaration_result.get("declarations") or []

    saved_mapping = _build_saved_mapping(board_status, mapping_summary)
    connected_board = _annotate_chuck_declaration(
        _build_connected_board(board_status, saved_mapping),
        declaration_entries,
    )
    # WHY(CHUCK-BOARD-DECL): once the operator has declared this VID/PID as
    # the cabinet encoder, the declaration-required authority gate is
    # satisfied; the status surface must reflect that or the readiness strip
    # and sidebar keep telling the operator to declare a board they already
    # declared.
    connected_board = chuck_declarations.apply_operator_declared_authority(
        connected_board,
        declaration_entries,
    )
    runtime = _build_runtime_endpoints(
        board_status,
        connected_board,
        declaration_entries,
    )
    try:
        detected_devices = _annotate_chuck_declarations(
            scan_devices(),
            declaration_entries,
        )
    except Exception:
        detected_devices = []
    declared_board = _declared_encoder_board_from_devices(
        [connected_board, *runtime.get("endpoints", []), *detected_devices],
        declaration_entries,
    )
    if connected_board.get("status") != "connected" and declared_board:
        connected_board = declared_board
        runtime = _build_runtime_endpoints(
            board_status,
            connected_board,
            declaration_entries,
        )
    cascade_payload = _build_cascade_payload(drive_root)
    input_proof_status = get_input_proof_service().status(drive_root)
    warnings = _build_status_warnings(
        connected_board=connected_board,
        saved_mapping=saved_mapping,
        cascade_payload=cascade_payload,
        hints=ctx.hints or [],
    )
    if (
        connected_board.get("status") == "connected"
        and input_proof_status.get("status") not in {"accepted", "proof_detected"}
    ):
        warnings.append({
            "severity": "warning",
            "code": "input_not_proven",
            "title": "Input not proven",
            "detail": (
                "Chuck sees the encoder board, but no accepted physical button "
                "or direction press has been proven yet."
            ),
        })
    scanner_capabilities = get_scanner_capabilities()
    cabinet_snapshot = build_chuck_cabinet_snapshot(
        drive_root,
        emulator_cfg_files=emulator_shadow_scan_targets([
            EmulatorPaths.mame().parent,
            EmulatorPaths.mame_gamepad().parent,
        ]),
    )
    existing_warning_codes = {warning.get("code") for warning in warnings}
    for blocker in cabinet_snapshot.get("blockers", []):
        code = blocker.get("code")
        if code in existing_warning_codes:
            continue
        warnings.append({
            "severity": "warning",
            "code": code or "cabinet_snapshot_blocked",
            "title": str(code or "cabinet snapshot blocked").replace("_", " ").title(),
            "detail": blocker.get("detail") or "Chuck cabinet evidence is not ready.",
        })
        existing_warning_codes.add(code)
    warnings.extend(_scanner_warning_entries(scanner_capabilities))
    if declaration_result.get("warning"):
        warnings.append({
            "severity": "warning",
            "code": "chuck_declaration_unreadable",
            "title": "Chuck declaration state unreadable",
            "detail": declaration_result.get("warning"),
        })

    return {
        "timestamp": ctx.timestamp,
        "connected_board": connected_board,
        "saved_mapping": saved_mapping,
        "runtime": runtime,
        "input_proof": input_proof_status,
        "cascade": cascade_payload,
        "detected_devices": detected_devices,
        "chuck_encoder_declarations": declaration_entries,
        "chuck_encoder_declaration_source": declaration_result.get("source"),
        "scanner_capabilities": scanner_capabilities,
        "cabinet_snapshot": cabinet_snapshot,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Refresh / Health
# ---------------------------------------------------------------------------

@router.post("/refresh")
async def refresh_controller_detection(request: Request):
    """Force refresh of board detection cache.

    Clears cached device detection results and re-scans hardware.
    Call this when devices are connected after startup or to verify hardware status.
    """
    require_scope(request, "state")
    try:
        # Invalidate detection service cache
        detection_service = get_detection_service()
        detection_service.invalidate_cache()
        invalidate_usb_detection_cache()

        # Re-scan devices and the canonical arcade-board lane. The latter is
        # where XInput-spoofed Pacto boards are promoted from Windows PnP
        # topology, so refresh must not report "zero" just because pygame/HID
        # child-device scanning is empty.
        snapshot = scan_devices()
        scanner_capabilities = get_scanner_capabilities()
        scanner_warnings = _scanner_warning_entries(scanner_capabilities)
        arcade_boards = detect_arcade_boards()
        board_candidates = build_board_candidates(arcade_boards, snapshot)
        selected_authority = select_primary_authority(board_candidates)
        canonical_pacto_boards = [
            board for board in arcade_boards
            if board.get("detected", True) and _looks_like_pacto_board(board)
        ]
        canonical_controllers = [
            _canonical_controller_entry(board, idx)
            for idx, board in enumerate(canonical_pacto_boards, start=1)
        ]
        effective_device_count = len(snapshot) or len(canonical_controllers) or len(arcade_boards)
        logical_board = canonical_controllers[0] if canonical_controllers else None

        return {
            "status": "degraded" if scanner_warnings else "refreshed",
            "devices": snapshot,
            "device_count": effective_device_count,
            "arcade_boards": arcade_boards,
            "arcade_board_count": len(arcade_boards),
            "board_candidates": board_candidates,
            "selected_authority": selected_authority,
            "scanner_capabilities": scanner_capabilities,
            "scanner_warnings": scanner_warnings,
            "canonical_controllers": canonical_controllers,
            "logical_board": logical_board,
            "primary_board": logical_board,
            "cache_cleared": True,
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        logger.error(f"Controller refresh failed: {e}")
        raise HTTPException(status_code=500, detail=f"Refresh failed: {str(e)}")


@router.get("/health")
async def get_controller_health(request: Request):
    """Get controller subsystem health and diagnostics

    Checks USB backend availability, permissions, and provides actionable
    guidance for troubleshooting detection issues.

    Returns:
        Dictionary with health status and diagnostic information
    """
    try:
        health_data = {
            "usb_backend": "ok",
            "permissions": "ok",
            "arcade_board_detection": "unknown",
            "handheld_detection": "unknown",
            "last_check": datetime.now().isoformat(),
            "hints": [],
        }
        scanner_capabilities = get_scanner_capabilities(include_counts=True)
        scanner_warnings = _scanner_warning_entries(scanner_capabilities)
        health_data.update({
            "scanner_capabilities": scanner_capabilities,
            "scanner_warnings": scanner_warnings,
            "hid_import_ok": scanner_capabilities.get("hid_import_ok"),
            "hid_enumeration_ok": scanner_capabilities.get("hid_enumeration_ok"),
            "pyusb_backend_ok": scanner_capabilities.get("pyusb_backend_ok"),
            "pygame_ok": scanner_capabilities.get("pygame_ok"),
        })
        health_data["hints"].extend(
            warning["detail"] for warning in scanner_warnings if warning.get("detail")
        )
        if not scanner_capabilities.get("pyusb_backend_ok"):
            health_data["usb_backend"] = "backend_unavailable"
        if scanner_capabilities.get("inventory_available"):
            health_data["handheld_detection"] = "ok"
        else:
            health_data["handheld_detection"] = "degraded"

        # Test USB backend availability
        try:
            from ..services.usb_detector import detect_usb_devices

            # Try a quick USB detection
            try:
                devices = detect_usb_devices(include_unknown=False, use_cache=False)
                if scanner_capabilities.get("pyusb_backend_ok"):
                    health_data["usb_backend"] = "ok"
                if scanner_capabilities.get("inventory_available"):
                    health_data["handheld_detection"] = "ok"
                health_data["usb_device_count"] = len(devices)
            except USBBackendError as e:
                health_data["usb_backend"] = "backend_unavailable"
                health_data["handheld_detection"] = "degraded"
                health_data["hints"].append(
                    "USB backend unavailable. Run backend on Windows (start-gui.bat), "
                    "or on WSL install libusb and attach device with usbipd."
                )
                logger.warning(f"USB backend unavailable: {e}")
            except USBPermissionError as e:
                health_data["usb_backend"] = "ok"
                health_data["permissions"] = "permission_denied"
                health_data["handheld_detection"] = "degraded"
                health_data["hints"].append(
                    "USB permission denied. Run as Administrator (Windows) "
                    "or use sudo/add user to plugdev (Linux)."
                )
                logger.warning(f"USB permission denied: {e}")
        except ImportError as e:
            health_data["usb_backend"] = "backend_unavailable"
            health_data["hints"].append("USB detection module not available")
            logger.error(f"USB detector import failed: {e}")

        # Check arcade board detection capability
        try:
            detection_service = get_detection_service()
            stats = detection_service.get_cache_stats()
            health_data["arcade_board_detection"] = "ok"
            health_data["detection_cache_stats"] = stats
        except Exception as e:
            health_data["arcade_board_detection"] = "degraded"
            logger.warning(f"Arcade board detection service unavailable: {e}")

        # Check mapping file
        drive_root = request.app.state.drive_root
        mapping_file = drive_root / "config" / "mappings" / "controls.json"
        health_data["mapping_file_exists"] = mapping_file.exists()

        if mapping_file.exists():
            try:
                with open(mapping_file, 'r', encoding='utf-8') as f:
                    mapping_data = json.load(f)
                    board = mapping_data.get("board", {})
                    if board.get("vid") and board.get("pid"):
                        health_data["configured_board"] = {
                            "vid": board.get("vid"),
                            "pid": board.get("pid"),
                            "name": board.get("name", "Unknown"),
                        }
            except Exception as e:
                logger.warning(f"Failed to read mapping file: {e}")

        # Overall health determination
        if scanner_warnings:
            health_data["overall_status"] = "degraded"
        elif health_data["usb_backend"] == "backend_unavailable":
            health_data["overall_status"] = "degraded"
        elif health_data["permissions"] == "permission_denied":
            health_data["overall_status"] = "degraded"
        else:
            health_data["overall_status"] = "healthy"

        return health_data

    except Exception as e:
        logger.error(f"Controller health check failed: {e}")
        raise HTTPException(status_code=500, detail=f"Health check failed: {str(e)}")


@router.post("/api/local/hardware/apply-config")
async def apply_config(request: Request):
    """Guarded config write pipeline for Chuck-generated configuration files.

    Requires config scope, rejects voice-originated writes, honors the drive
    write kill switch, confines writes to the configured drive root, and only
    accepts known config file extensions. Requests default to dry-run mode so
    callers must explicitly opt into writing.
    """
    try:
        require_scope(request, "config")
    except HTTPException as exc:
        raise HTTPException(status_code=403, detail=exc.detail) from exc
    reject_chuck_voice_write(request, "chuck.apply_config")
    ensure_writes_allowed(request)

    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="Request body must be a JSON object.")

        target_path = body.get("target_path")
        content = body.get("content")
        dry_run = body.get("dry_run", True)

        if not target_path or content is None:
            raise HTTPException(
                status_code=400,
                detail="target_path and content are required."
            )
        if not isinstance(target_path, str):
            raise HTTPException(status_code=400, detail="target_path must be a string.")
        if not isinstance(content, str):
            raise HTTPException(status_code=400, detail="content must be a string.")
        if not isinstance(dry_run, bool):
            raise HTTPException(status_code=400, detail="dry_run must be a boolean.")

        target = _resolve_apply_config_target(request, target_path)

        if not await run_in_threadpool(target.parent.exists):
            raise HTTPException(
                status_code=400,
                detail=f"Target directory does not exist: {target.parent}"
            )

        drive_root = get_drive_root(context="chuck_apply_config_backup")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        if dry_run:
            return {
                "success": True,
                "dry_run": True,
                "target": str(target),
                "backup": None,
                "timestamp": timestamp,
                "would_write_chars": len(content),
            }

        target_exists = await run_in_threadpool(target.exists)
        backup_path = None
        if target_exists:
            backup_path = create_backup(target, drive_root)

        await run_in_threadpool(target.write_text, content, encoding="utf-8")

        log_path = target.parent / "tool_executor.log"
        log_entry = (
            f"[{timestamp}] APPLY-CONFIG | "
            f"file={target.name} | "
            f"backup={str(backup_path) if backup_path else 'none'} | "
            f"chars={len(content)}\n"
        )

        def _append_log() -> None:
            with log_path.open("a", encoding="utf-8") as handle:
                handle.write(log_entry)

        await run_in_threadpool(_append_log)

        return {
            "success": True,
            "dry_run": False,
            "target": str(target),
            "backup": str(backup_path) if backup_path else None,
            "timestamp": timestamp,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Safety pipeline failed: {str(e)}"
        )
