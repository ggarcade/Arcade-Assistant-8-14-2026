from __future__ import annotations

import difflib
import hashlib
import json
import re
import secrets
import time
import uuid
from pathlib import Path, PurePosixPath

import structlog
from fastapi import APIRouter, Body, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from typing import Any, Dict, List, Literal, Mapping, Optional

from backend.services.console_wizard_manager import ConsoleWizardManager
from backend.constants.drive_root import DriveRootNotSetError, get_drive_root
from backend.constants.sanctioned_paths import DEFAULT_SANCTIONED_PATHS
from backend.services.cemu_controller_config_apply_plan import (
    plan_cemu_controller_profile_apply,
)
from backend.services.cemu_controller_config_apply import apply_cemu_controller_profile
from backend.services.cemu_controller_config_backup_list import (
    list_cemu_controller_config_backups,
)
from backend.services.cemu_controller_config_backup import (
    backup_cemu_controller_config as cemu_controller_config_backup_only,
)
from backend.services.cemu_controller_config_preview import preview_cemu_controller_config
from backend.services.cemu_controller_config_restore import restore_cemu_controller_profile
from backend.services.canonical_to_cemu_profile_preview import (
    render_canonical_to_cemu_profile_preview,
)
from backend.services import gamepad_preferences as gamepad_prefs
from backend.services.dolphin_controller_config_apply import (
    apply_dolphin_controller_config_changes,
)
from backend.services.dolphin_controller_config_preview import (
    preview_dolphin_controller_config_changes,
)
from backend.services.dolphin_controller_config_restore import (
    restore_dolphin_gcpadnew_backup,
)
from backend.services import pcsx2_controller_config as pcsx2_config
from backend.services.controller_shared import ensure_writes_allowed, reject_voice_write
from backend.services.device_scanner import (
    get_controller_presence_status,
    observe_controller_presence_capture,
    reset_controller_presence_capture,
    scan_devices,
    scan_devices_with_automatic_roster,
    start_controller_presence_capture,
)
from backend.services import encoder_declaration as encoder_declaration_store
from backend.services.encoder_hints import enrich_with_hints
from backend.services.gamepad_detector import GamepadDetectionError, detect_controllers
from backend.services.policies import require_scope
from backend.services.console_wizard_setup_transaction import (
    ConsoleWizardSetupTransactionService,
    SetupTransactionError,
)
from backend.services.wiz_constitution import (
    WizCapabilityFault,
    enforce_capability_action,
    normalize_mode,
    normalize_session_audience,
)

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/local/console_wizard", tags=["console-wizard"])

CEMU_CONTROLLER_PROFILE_ROUTE_GATE = "console_wizard_cemu_controller_profile"
# Literal duplication is intentional; I3 must not import write-route authority.
CEMU_CONTROLLER_PROFILE_APPLY_CONFIRMATION_PHRASE = "APPLY CEMU CONTROLLER PROFILE"
# Intentionally distinct from the Apply phrase.
CEMU_CONTROLLER_PROFILE_BACKUP_CONFIRMATION_PHRASE = "BACKUP CEMU CONTROLLER PROFILE"
CEMU_CONTROLLER_PROFILE_RESTORE_CONFIRMATION_PHRASE = "RESTORE CEMU CONTROLLER PROFILE"
CEMU_PROPOSED_XML_BYTE_CAP = 67_108_864
CEMU_RAW_XML_CARRIER_KEYS = {
    "current_profile_xml_text",
    "generated_proposed_xml",
    "generated_proposed_xml_text",
    "proposed_controller_profile_xml",
    "proposed_profile_xml",
    "proposed_xml",
    "proposed_xml_text",
    "raw_xml",
    "raw_xml_text",
    "xml_text",
}
DOLPHIN_GCPADNEW_PREVIEW_GATE = "console_wizard_dolphin_gcpadnew"
DOLPHIN_GCPADNEW_APPLY_CONFIRMATION = "APPLY DOLPHIN GCPADNEW"
DOLPHIN_GCPADNEW_RESTORE_CONFIRMATION = "RESTORE DOLPHIN GCPADNEW"
PCSX2_KEYBOARD_ROUTE_GATE = "console_wizard_pcsx2_keyboard"
ACCEPTED_CONSOLE_WIZARD_PANELS = {"console-wizard", "console_wizard"}
PCSX2_KEYBOARD_CAPABILITY_ID = "pcsx2.keyboard_sdl_pad1"
APPLY_SERVICE_FAILURE_STATUSES = {
    "backup_failed",
    "write_failed",
    "validation_failed",
    "log_failed",
}
RESTORE_SERVICE_FAILURE_STATUSES = {
    "pre_restore_backup_failed",
    "write_failed",
    "validation_failed",
    "log_failed",
}

MAPPING_SOURCE_METADATA = {
    "mapping_source": "Cabinet/Chuck controls.json",
    "mapping_source_path": "config/mappings/controls.json",
    "uses_gamepad_preferences": False,
    "gamepad_preferences_path": ".aa/state/controller/gamepad_preferences.json",
    "sync_signature_refreshed": False,
}

_GENERIC_PREVIEW_TTL_SECONDS = 15 * 60
_generic_preview_tokens: Dict[str, Dict[str, Any]] = {}


def _generic_config_path(drive_root: Path, path_value: Any) -> Path:
    candidate = Path(str(path_value or ""))
    target = candidate if candidate.is_absolute() else drive_root / candidate
    resolved_root = drive_root.resolve()
    resolved_target = target.resolve()
    try:
        resolved_target.relative_to(resolved_root)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail="Preview target is outside the arcade root.") from exc
    if not resolved_target.is_file():
        raise HTTPException(status_code=409, detail="Preview target is no longer available.")
    return resolved_target


def _generic_source_hash(target: Path) -> str:
    return hashlib.sha256(target.read_bytes()).hexdigest()


def _issue_generic_preview_token(*, emulator: str, target: Path) -> str:
    now = time.time()
    for token, record in list(_generic_preview_tokens.items()):
        if float(record.get("expires_at") or 0) <= now:
            _generic_preview_tokens.pop(token, None)
    token = secrets.token_urlsafe(24)
    _generic_preview_tokens[token] = {
        "emulator": emulator.strip().lower(),
        "path": str(target),
        "source_hash": _generic_source_hash(target),
        "expires_at": now + _GENERIC_PREVIEW_TTL_SECONDS,
    }
    return token


def _consume_generic_preview_token(*, token: str, emulator: str, drive_root: Path) -> Path:
    record = _generic_preview_tokens.pop((token or "").strip(), None)
    if not record:
        raise HTTPException(status_code=409, detail="Preview is missing, expired, or already used. Refresh preview before writing.")
    if float(record.get("expires_at") or 0) <= time.time():
        raise HTTPException(status_code=409, detail="Preview expired. Refresh preview before writing.")
    if str(record.get("emulator") or "") != emulator.strip().lower():
        raise HTTPException(status_code=409, detail="Preview does not match the requested emulator.")
    target = _generic_config_path(drive_root, record.get("path"))
    if _generic_source_hash(target) != record.get("source_hash"):
        raise HTTPException(status_code=409, detail="Controller config changed after preview. Refresh preview before writing.")
    return target


def _wiz_request_mode(request: Request) -> str:
    return normalize_mode(
        request.headers.get("x-wiz-mode")
        or request.headers.get("x-wiz-turn-mode")
        or request.headers.get("x-turn-mode")
        or request.headers.get("x-mode")
    )


def _wiz_session_audience(request: Request) -> str:
    return normalize_session_audience(
        request.headers.get("x-wiz-session-audience")
        or request.headers.get("x-session-audience")
    )


def _raise_wiz_capability_fault(exc: WizCapabilityFault) -> None:
    raise HTTPException(
        status_code=exc.status_code,
        detail={
            "code": exc.code,
            "message": exc.message,
            "template_key": exc.template_key,
        },
    )


def _diagnostic_mode_requested(request: Request) -> bool:
    return (request.headers.get("x-diagnostic-mode") or "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def _require_wiz_chat_action_mode(request: Request, *, action: str = "preview") -> None:
    if _diagnostic_mode_requested(request):
        raise HTTPException(
            status_code=403,
            detail="x-diagnostic-mode must be false for Console Wizard config actions.",
        )

    if _wiz_request_mode(request) != "voice":
        return
    try:
        enforce_capability_action(
            capability_id=PCSX2_KEYBOARD_CAPABILITY_ID,
            action=action,
            mode="voice",
            session_audience=_wiz_session_audience(request),
        )
    except WizCapabilityFault as exc:
        _raise_wiz_capability_fault(exc)


def _manager(request: Request) -> ConsoleWizardManager:
    drive_root = getattr(request.app.state, "drive_root", None)
    manifest = dict(getattr(request.app.state, "manifest", {}) or {})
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
    manifest["sanctioned_paths"] = list(
        dict.fromkeys([*manifest.get("sanctioned_paths", []), *DEFAULT_SANCTIONED_PATHS])
    )

    return ConsoleWizardManager(drive_root, manifest)


def _drive_root(request: Request) -> Path:
    drive_root = getattr(request.app.state, "drive_root", None)
    if drive_root is None:
        raise HTTPException(status_code=500, detail="drive_root missing from app state")
    return Path(drive_root)


def _setup_transaction_service(request: Request) -> ConsoleWizardSetupTransactionService:
    """Construct the durable transaction owner with the manager as adapter."""

    return ConsoleWizardSetupTransactionService(_drive_root(request), _manager(request))


def _require_setup_route_gate(
    request: Request,
    *,
    scope: str,
    mutation_action: Optional[str] = None,
) -> None:
    require_scope(request, scope)

    panel = (request.headers.get("x-panel") or "").strip().casefold()
    if panel not in ACCEPTED_CONSOLE_WIZARD_PANELS:
        raise HTTPException(
            status_code=403,
            detail="x-panel must be console-wizard or console_wizard.",
        )

    if mutation_action is None:
        return

    if _diagnostic_mode_requested(request):
        raise HTTPException(
            status_code=403,
            detail="x-diagnostic-mode must be false for Console Wizard setup mutations.",
        )

    # Keep the canonical guard and also reject every alias understood by Wiz.
    reject_voice_write(request, mutation_action)
    voice_aliases = (
        request.headers.get("x-wiz-mode"),
        request.headers.get("x-wiz-turn-mode"),
        request.headers.get("x-turn-mode"),
        request.headers.get("x-mode"),
    )
    if _wiz_request_mode(request) == "voice" or any(
        value is not None and normalize_mode(value) == "voice"
        for value in voice_aliases
    ):
        raise HTTPException(
            status_code=403,
            detail={
                "code": "voice_write_forbidden",
                "message": "Voice guidance cannot authorize a persistent controller setup change.",
            },
        )
    ensure_writes_allowed(request)


def _setup_transaction_error_response(exc: SetupTransactionError) -> JSONResponse:
    """Translate stable transaction faults without exposing private state."""

    code = str(exc.code or "transaction_conflict")
    if code in {"preview_not_found", "receipt_not_found", "unknown_preview", "unknown_receipt"}:
        status_code = 404
    elif code in {
        "invalid_request",
        "invalid_players",
        "invalid_lanes",
        "invalid_preference",
    }:
        status_code = 422
    elif code.startswith("invalid_state") or code in {
        "invalid_snapshot",
        "snapshot_failed",
        "corrupt_state",
    }:
        status_code = 500
    else:
        status_code = 409
    return JSONResponse(
        status_code=status_code,
        content={"code": code, "message": str(exc)},
    )


_CONFIGURE_ALL_PROCESS_NAMES = {
    "retroarch": "RetroArch",
    "dolphin": "Dolphin",
    "pcsx2": "PCSX2",
    "cemu": "Cemu",
    "rpcs3": "RPCS3",
    "duckstation": "DuckStation",
    "redream": "Redream",
    "yuzu": "Yuzu",
    "ppsspp": "PPSSPP",
}


def _configure_all_transaction_error_response(exc: SetupTransactionError) -> JSONResponse:
    """Return only plain, stable one-click status for operational rejections."""

    code = str(exc.code or "setup_needs_attention").strip().casefold()
    controllers_missing = {
        "controllers_missing",
        "device_scan_failed",
        "native_xinput_unavailable",
        "native_xinput_slot_count_mismatch",
        "external_endpoint_count_mismatch",
        "chuck_native_slot_unavailable",
    }
    ownership_ambiguous = {
        "cabinet_changed",
        "cabinet_topology_unverified",
        "chuck_native_slot_authority_conflict",
        "chuck_native_slot_authority_invalid",
        "chuck_native_slot_authority_missing",
        "controller_ownership_ambiguous",
        "external_controller_count_ambiguous",
        "external_endpoint_ambiguous",
        "live_binding_changed",
        "native_xinput_endpoint_ambiguous",
        "native_xinput_ownership_ambiguous",
        "native_xinput_slot_duplicate",
        "roster_count_mismatch",
        "controller_topology_changed",
    }
    game_system_attention = {
        "compiler_changed",
        "inventory_changed",
        "lane_not_ready",
        "source_drift",
        "target_drift",
    }

    system_name: Optional[str] = None
    if code == "one_controller_found":
        reason_code = "one_controller_found"
    elif code == "controller_roster_still_settling":
        reason_code = "controller_roster_still_settling"
    elif code in controllers_missing:
        reason_code = "controllers_missing"
    elif code == "golden_pair_unrecognized":
        reason_code = "golden_pair_unrecognized"
    elif code == "native_certification_pending":
        reason_code = "game_system_setup_pending"
    elif code in ownership_ambiguous or code.startswith("chuck_native_slot_authority_"):
        reason_code = "controller_ownership_ambiguous"
    elif code in game_system_attention:
        reason_code = "game_system_setup_pending"
    elif code == "no_installed_targets":
        reason_code = "no_installed_targets"
    elif code.endswith("_process_running"):
        reason_code = "emulator_running"
        system_name = _CONFIGURE_ALL_PROCESS_NAMES.get(
            code[: -len("_process_running")]
        )
    elif code == "transaction_busy":
        reason_code = "setup_in_progress"
    elif code == "setup_timed_out":
        reason_code = "setup_timed_out"
    elif code == "recovery_required":
        reason_code = "recovery_required"
    else:
        reason_code = "setup_needs_attention"

    content: Dict[str, Any] = {
        "schema": "console_wizard_configure_all_result.v1",
        "status": (
            "recovery_required"
            if reason_code == "recovery_required"
            else "needs_attention"
        ),
        "reason_code": reason_code,
        "installed_domains": [],
        "configured_domains": [],
        "unchanged_domains": [],
        "recovery_required": reason_code == "recovery_required",
    }
    if system_name is not None:
        content["system_name"] = system_name
    return JSONResponse(status_code=200, content=content)


def _cemu_controller_profile_drive_root() -> Path:
    # CEMU golden-drive writes must fail on a missing AA_DRIVE_ROOT instead of
    # accepting stale app-state roots from tests or legacy startup paths.
    try:
        return get_drive_root(context="console_wizard_cemu_controller_profile")
    except DriveRootNotSetError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


def _manifest_with_defaults(request: Request) -> Dict[str, Any]:
    manifest = dict(getattr(request.app.state, "manifest", {}) or {})
    manifest["sanctioned_paths"] = list(
        dict.fromkeys([*manifest.get("sanctioned_paths", []), *DEFAULT_SANCTIONED_PATHS])
    )
    return manifest


class EmulatorFilter(BaseModel):
    emulators: Optional[List[str]] = Field(
        default=None, description="Subset of emulator IDs to target"
    )


class GenerateConfigsRequest(EmulatorFilter):
    dry_run: bool = True
    preview_fingerprint: Optional[str] = None
    confirmed: bool = False


class AutoConfigureAllRequest(BaseModel):
    dry_run: bool = True
    device_id: Optional[str] = None
    user_profile_id: Optional[str] = None
    confirmation: Optional[str] = None
    plan_fingerprint: Optional[str] = None


class RestoreRequest(BaseModel):
    dry_run: bool = False
    preview_fingerprint: Optional[str] = None
    confirmed: bool = False


class SyncRequest(EmulatorFilter):
    force: bool = False
    dry_run: bool = False
    preview_fingerprint: Optional[str] = None
    confirmed: bool = False


class SetDefaultsRequest(EmulatorFilter):
    confirmed: bool = False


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


class SetupPlayerRequest(BaseModel):
    """One client-selected external controller draft; hardware truth is server-resolved."""

    model_config = ConfigDict(extra="forbid", strict=True)

    player: int = Field(..., ge=1, le=2)
    profile_id: str = Field(..., min_length=1, max_length=128)
    device_id: str = Field(..., min_length=1, max_length=512)
    mappings: Dict[str, Any]
    deadzone: float = Field(..., ge=0.0, le=0.5)
    calibration: Dict[str, Any]


class SetupPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    user_profile_id: str = Field(..., min_length=1, max_length=128)
    players: List[SetupPlayerRequest] = Field(..., min_length=1, max_length=2)
    target_domain: Optional[Literal["rpcs3"]] = None


class SetupConfigureAllRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    user_profile_id: str = Field(..., min_length=1, max_length=128)
    idempotency_key: str = Field(..., min_length=1, max_length=128)


class SetupApplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    preview_id: str = Field(..., min_length=1, max_length=128)
    preview_digest: str = Field(..., min_length=1, max_length=128)
    idempotency_key: str = Field(..., min_length=1, max_length=128)
    confirmation: str = Field(..., min_length=1, max_length=128)


class SetupRevertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    receipt_id: str = Field(..., min_length=1, max_length=128)


class SetupRecoverRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ControllerPresenceCaptureStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    players: int = Field(default=2, ge=1, le=2)


class ControllerPresenceCaptureObserveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    capture_id: str = Field(..., min_length=16, max_length=128)
    player: int = Field(..., ge=1, le=2)


class ControllerPresenceCaptureResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    confirmation: Literal["RESET CONTROLLER IDENTITY CAPTURE"]


def _require_dolphin_preview_route_gate(request: Request) -> None:
    scope = (request.headers.get("x-scope") or "").strip()
    if scope != "state":
        raise HTTPException(status_code=403, detail="x-scope: state is required.")

    panel = (request.headers.get("x-panel") or "").strip()
    if panel not in ACCEPTED_CONSOLE_WIZARD_PANELS:
        raise HTTPException(
            status_code=403,
            detail="x-panel must be console-wizard or console_wizard.",
        )

    _require_wiz_chat_action_mode(request, action="preview")


def _require_dolphin_apply_route_gate(request: Request) -> str:
    scope = (request.headers.get("x-scope") or "").strip()
    if scope != "config":
        raise HTTPException(status_code=403, detail="x-scope: config is required.")

    panel = (request.headers.get("x-panel") or "").strip()
    if panel not in ACCEPTED_CONSOLE_WIZARD_PANELS:
        raise HTTPException(
            status_code=403,
            detail="x-panel must be console-wizard or console_wizard.",
        )

    _require_wiz_chat_action_mode(request, action="apply")

    device_id = (request.headers.get("x-device-id") or "").strip()
    if not device_id:
        raise HTTPException(status_code=403, detail="x-device-id is required.")
    return device_id


def _require_pcsx2_preview_route_gate(request: Request) -> None:
    scope = (request.headers.get("x-scope") or "").strip()
    if scope != "state":
        raise HTTPException(status_code=403, detail="x-scope: state is required.")

    panel = (request.headers.get("x-panel") or "").strip()
    if panel not in ACCEPTED_CONSOLE_WIZARD_PANELS:
        raise HTTPException(
            status_code=403,
            detail="x-panel must be console-wizard or console_wizard.",
        )

    _require_wiz_chat_action_mode(request, action="preview")


def _require_pcsx2_apply_route_gate(request: Request, *, action: str = "apply") -> str:
    scope = (request.headers.get("x-scope") or "").strip()
    if scope != "config":
        raise HTTPException(status_code=403, detail="x-scope: config is required.")

    panel = (request.headers.get("x-panel") or "").strip()
    if panel not in ACCEPTED_CONSOLE_WIZARD_PANELS:
        raise HTTPException(
            status_code=403,
            detail="x-panel must be console-wizard or console_wizard.",
        )

    _require_wiz_chat_action_mode(request, action=action)

    device_id = (request.headers.get("x-device-id") or "").strip()
    if not device_id:
        raise HTTPException(status_code=403, detail="x-device-id is required.")

    try:
        enforce_capability_action(
            capability_id=PCSX2_KEYBOARD_CAPABILITY_ID,
            action=action,
            mode=_wiz_request_mode(request),
            session_audience=_wiz_session_audience(request),
        )
    except WizCapabilityFault as exc:
        _raise_wiz_capability_fault(exc)
    return device_id


# Cemu controller-profile route gates

def _require_cemu_controller_profile_read_route_gate(request: Request) -> str | None:
    scope = (request.headers.get("x-scope") or "").strip()
    if scope != "state":
        raise HTTPException(status_code=403, detail="x-scope: state is required.")

    panel = (request.headers.get("x-panel") or "").strip()
    if panel not in ACCEPTED_CONSOLE_WIZARD_PANELS:
        raise HTTPException(
            status_code=403,
            detail="x-panel must be console-wizard or console_wizard.",
        )

    _require_wiz_chat_action_mode(request, action="preview")

    device_id = (request.headers.get("x-device-id") or "").strip()
    if device_id:
        return device_id
    return None


def _require_cemu_controller_profile_write_route_gate(request: Request) -> str:
    scope = (request.headers.get("x-scope") or "").strip()
    if scope != "config":
        raise HTTPException(status_code=403, detail="x-scope: config is required.")

    panel = (request.headers.get("x-panel") or "").strip()
    if panel not in ACCEPTED_CONSOLE_WIZARD_PANELS:
        raise HTTPException(
            status_code=403,
            detail="x-panel must be console-wizard or console_wizard.",
        )

    _require_wiz_chat_action_mode(request, action="apply")

    device_id = (request.headers.get("x-device-id") or "").strip()
    if not device_id:
        raise HTTPException(status_code=403, detail="x-device-id is required.")
    return device_id


def _cemu_controller_profile_correlation_id(
    request: Request,
    payload: Mapping[str, Any],
) -> str:
    header_value = request.headers.get("x-corr-id")
    if header_value is not None and header_value.strip():
        return header_value.strip()

    body_value = payload.get("correlation_id")
    if body_value is not None and not isinstance(body_value, str):
        raise HTTPException(status_code=400, detail="correlation_id must be a string.")
    if isinstance(body_value, str) and body_value.strip():
        return body_value.strip()

    raise HTTPException(
        status_code=403,
        detail="x-corr-id is required unless correlation_id is supplied.",
    )


def _cemu_controller_profile_preview_body(payload: Any) -> Mapping[str, Any]:
    if not isinstance(payload, Mapping):
        raise HTTPException(status_code=400, detail="JSON object body is required.")

    for value in payload.values():
        if _cemu_body_value_contains_absolute_path(value):
            raise HTTPException(
                status_code=400,
                detail="Absolute filesystem paths are not accepted by this read route.",
            )

    allowed_fields = {"correlation_id", "user_profile_id", "device_id"}
    for field_name in payload:
        if field_name not in allowed_fields:
            raise HTTPException(
                status_code=400,
                detail=f"{field_name} is not an allowed body field.",
            )

    correlation_id = payload.get("correlation_id")
    if correlation_id is not None and not isinstance(correlation_id, str):
        raise HTTPException(status_code=400, detail="correlation_id must be a string.")

    user_profile_id = payload.get("user_profile_id")
    if user_profile_id is not None and (
        not isinstance(user_profile_id, str) or not user_profile_id.strip()
    ):
        raise HTTPException(status_code=400, detail="user_profile_id must be a non-empty string.")

    device_id = payload.get("device_id")
    if device_id is not None and (
        not isinstance(device_id, str) or not device_id.strip()
    ):
        raise HTTPException(status_code=400, detail="device_id must be a non-empty string.")

    return {
        **dict(payload),
        "user_profile_id": user_profile_id.strip() if isinstance(user_profile_id, str) else None,
        "device_id": device_id.strip() if isinstance(device_id, str) else None,
    }


def _cemu_body_value_contains_absolute_path(value: Any) -> bool:
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return False
        if text.startswith("/") or text.startswith("\\\\"):
            return True
        if re.match(r"^[A-Za-z]:[\\/]", text):
            return True
        return False

    if isinstance(value, Mapping):
        for nested_value in value.values():
            if _cemu_body_value_contains_absolute_path(nested_value):
                return True
        return False

    if isinstance(value, list):
        for nested_value in value:
            if _cemu_body_value_contains_absolute_path(nested_value):
                return True
        return False

    return False


def _cemu_body_value_contains_dot_segment(value: Any) -> bool:
    if isinstance(value, str):
        text = value.strip()
        if text in {".", ".."}:
            return True
        if "/" not in text and "\\" not in text:
            return False
        parts = re.split(r"[\\/]+", text)
        return any(part in {".", ".."} for part in parts)

    if isinstance(value, Mapping):
        for nested_value in value.values():
            if _cemu_body_value_contains_dot_segment(nested_value):
                return True
        return False

    if isinstance(value, list):
        for nested_value in value:
            if _cemu_body_value_contains_dot_segment(nested_value):
                return True
        return False

    return False


def _cemu_body_value_equals_apply_confirmation(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip() == CEMU_CONTROLLER_PROFILE_APPLY_CONFIRMATION_PHRASE

    if isinstance(value, Mapping):
        for nested_value in value.values():
            if _cemu_body_value_equals_apply_confirmation(nested_value):
                return True
        return False

    if isinstance(value, list):
        for nested_value in value:
            if _cemu_body_value_equals_apply_confirmation(nested_value):
                return True
        return False

    return False


def _cemu_body_value_equals_restore_confirmation(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip() == CEMU_CONTROLLER_PROFILE_RESTORE_CONFIRMATION_PHRASE

    if isinstance(value, Mapping):
        for nested_value in value.values():
            if _cemu_body_value_equals_restore_confirmation(nested_value):
                return True
        return False

    if isinstance(value, list):
        for nested_value in value:
            if _cemu_body_value_equals_restore_confirmation(nested_value):
                return True
        return False

    return False


def _cemu_body_value_equals_backup_confirmation(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip() == CEMU_CONTROLLER_PROFILE_BACKUP_CONFIRMATION_PHRASE

    if isinstance(value, Mapping):
        for nested_value in value.values():
            if _cemu_body_value_equals_backup_confirmation(nested_value):
                return True
        return False

    if isinstance(value, list):
        for nested_value in value:
            if _cemu_body_value_equals_backup_confirmation(nested_value):
                return True
        return False

    return False


def _cemu_body_value_contains_confirmation_phrase(value: Any) -> bool:
    return (
        _cemu_body_value_equals_apply_confirmation(value)
        or _cemu_body_value_equals_restore_confirmation(value)
        or _cemu_body_value_equals_backup_confirmation(value)
    )


def _cemu_body_contains_key(value: Any, key_name: str) -> bool:
    if isinstance(value, Mapping):
        for nested_key, nested_value in value.items():
            if nested_key == key_name:
                return True
            if _cemu_body_contains_key(nested_value, key_name):
                return True
        return False

    if isinstance(value, list):
        for nested_value in value:
            if _cemu_body_contains_key(nested_value, key_name):
                return True
        return False

    return False


def _cemu_body_first_matching_key(
    value: Any,
    key_names: set[str],
) -> str | None:
    if isinstance(value, Mapping):
        for nested_key, nested_value in value.items():
            if nested_key in key_names:
                return nested_key
            matched_key = _cemu_body_first_matching_key(nested_value, key_names)
            if matched_key is not None:
                return matched_key
        return None

    if isinstance(value, list):
        for nested_value in value:
            matched_key = _cemu_body_first_matching_key(nested_value, key_names)
            if matched_key is not None:
                return matched_key
        return None

    return None


def _cemu_body_value_looks_like_raw_xml(value: Any) -> bool:
    if isinstance(value, str):
        text = value.strip().casefold()
        return (
            text.startswith("<?xml")
            or "<controllerprofile" in text
            or "</controllerprofile" in text
        )

    if isinstance(value, Mapping):
        for nested_value in value.values():
            if _cemu_body_value_looks_like_raw_xml(nested_value):
                return True
        return False

    if isinstance(value, list):
        for nested_value in value:
            if _cemu_body_value_looks_like_raw_xml(nested_value):
                return True
        return False

    return False


def _cemu_controller_profile_proposed_config_body(payload: Any) -> Dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise HTTPException(status_code=400, detail="JSON object body is required.")

    if _cemu_body_contains_key(payload, "proposed_xml_text"):
        raise HTTPException(
            status_code=400,
            detail="proposed_xml_text is not accepted by this route.",
        )

    for value in payload.values():
        if _cemu_body_value_contains_absolute_path(value):
            raise HTTPException(
                status_code=400,
                detail="Absolute filesystem paths are not accepted by this read route.",
            )
        if _cemu_body_value_contains_confirmation_phrase(value):
            raise HTTPException(
                status_code=400,
                detail="Operator confirmation phrases are not accepted by this read route.",
            )
        if _cemu_body_value_looks_like_raw_xml(value):
            raise HTTPException(
                status_code=400,
                detail="Raw XML text is not accepted by this route.",
            )

    allowed_fields = {"preview_fingerprint", "intent", "correlation_id"}
    for field_name in payload:
        if field_name not in allowed_fields:
            raise HTTPException(
                status_code=400,
                detail=f"{field_name} is not an allowed body field.",
            )

    preview_fingerprint = payload.get("preview_fingerprint")
    if not isinstance(preview_fingerprint, str) or not preview_fingerprint.strip():
        raise HTTPException(
            status_code=400,
            detail="preview_fingerprint is required and must be a non-empty string.",
        )

    intent = payload.get("intent")
    if not isinstance(intent, Mapping):
        raise HTTPException(
            status_code=400,
            detail="intent is required and must be an object.",
        )

    allowed_intent_fields = {
        "selected_profile_id",
        "canonical_mapping",
        "cemu_controls",
        "user_profile_id",
        "device_id",
        "controller_binding_fingerprint",
    }
    for field_name in intent:
        if field_name not in allowed_intent_fields:
            raise HTTPException(
                status_code=400,
                detail=f"intent.{field_name} is not an allowed field.",
            )

    selected_profile_id = intent.get("selected_profile_id")
    if selected_profile_id is not None and not isinstance(selected_profile_id, str):
        raise HTTPException(
            status_code=400,
            detail="intent.selected_profile_id must be a string when supplied.",
        )

    canonical_mapping = intent.get("canonical_mapping")
    if canonical_mapping is not None and not isinstance(canonical_mapping, Mapping):
        raise HTTPException(
            status_code=400,
            detail="intent.canonical_mapping must be an object when supplied.",
        )

    cemu_controls = intent.get("cemu_controls")
    if cemu_controls is not None and not isinstance(cemu_controls, Mapping):
        raise HTTPException(
            status_code=400,
            detail="intent.cemu_controls must be an object when supplied.",
        )
    if cemu_controls is not None:
        for control_name, control_value in cemu_controls.items():
            if not isinstance(control_name, str) or not control_name.strip():
                raise HTTPException(
                    status_code=400,
                    detail="intent.cemu_controls keys must be non-empty strings.",
                )
            if not isinstance(control_value, str) or not control_value.strip():
                raise HTTPException(
                    status_code=400,
                    detail="intent.cemu_controls values must be non-empty strings.",
                )

    user_profile_id = intent.get("user_profile_id")
    if user_profile_id is not None and (
        not isinstance(user_profile_id, str) or not user_profile_id.strip()
    ):
        raise HTTPException(status_code=400, detail="intent.user_profile_id must be a non-empty string.")
    device_id = intent.get("device_id")
    if device_id is not None and (
        not isinstance(device_id, str) or not device_id.strip()
    ):
        raise HTTPException(status_code=400, detail="intent.device_id must be a non-empty string.")
    if isinstance(user_profile_id, str) and user_profile_id.strip() and not device_id:
        raise HTTPException(
            status_code=400,
            detail="intent.device_id is required for profile-scoped Cemu configuration.",
        )
    if device_id and not user_profile_id:
        raise HTTPException(
            status_code=400,
            detail="intent.device_id is accepted only for profile-scoped Cemu configuration.",
        )
    binding_fingerprint = intent.get("controller_binding_fingerprint")
    if binding_fingerprint is not None and (
        not isinstance(binding_fingerprint, str) or not binding_fingerprint.strip()
    ):
        raise HTTPException(status_code=400, detail="intent.controller_binding_fingerprint must be a non-empty string.")

    if canonical_mapping is None and not cemu_controls and not user_profile_id:
        raise HTTPException(
            status_code=400,
            detail="intent must include canonical_mapping or cemu_controls.",
        )

    correlation_id = payload.get("correlation_id")
    if correlation_id is not None and not isinstance(correlation_id, str):
        raise HTTPException(status_code=400, detail="correlation_id must be a string.")

    renderer_intent: Dict[str, Any]
    if isinstance(canonical_mapping, Mapping):
        renderer_intent = dict(canonical_mapping)
    else:
        renderer_intent = {}
    if isinstance(cemu_controls, Mapping):
        renderer_intent["cemu_controls"] = dict(cemu_controls)

    return {
        "preview_fingerprint": preview_fingerprint.strip(),
        "intent": {
            "selected_profile_id": (
                selected_profile_id.strip()
                if isinstance(selected_profile_id, str)
                and selected_profile_id.strip()
                else None
            ),
            "canonical_mapping": dict(canonical_mapping)
            if isinstance(canonical_mapping, Mapping)
            else None,
            "cemu_controls": dict(cemu_controls)
            if isinstance(cemu_controls, Mapping)
            else None,
            "renderer_intent": renderer_intent,
            "user_profile_id": user_profile_id.strip() if isinstance(user_profile_id, str) else None,
            "device_id": device_id.strip() if isinstance(device_id, str) else None,
            "controller_binding_fingerprint": (
                binding_fingerprint.strip() if isinstance(binding_fingerprint, str) else None
            ),
        },
        "correlation_id": correlation_id,
    }


def _cemu_controller_profile_backup_create_body(payload: Any) -> Dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise HTTPException(status_code=400, detail="JSON object body is required.")

    for value in payload.values():
        if _cemu_body_value_contains_absolute_path(value):
            raise HTTPException(
                status_code=400,
                detail="Absolute filesystem paths are not accepted by this route.",
            )

    for value in payload.values():
        if _cemu_body_value_equals_apply_confirmation(value):
            raise HTTPException(
                status_code=400,
                detail="Apply confirmation phrases are not accepted by this backup-create route.",
            )

    allowed_fields = {
        "preview_fingerprint",
        "target_identity_hash",
        "operator_confirmation_phrase",
        "correlation_id",
    }
    for field_name in payload:
        if field_name not in allowed_fields:
            raise HTTPException(
                status_code=400,
                detail=f"{field_name} is not an allowed body field.",
            )

    preview_fingerprint = payload.get("preview_fingerprint")
    if not isinstance(preview_fingerprint, str) or not preview_fingerprint.strip():
        raise HTTPException(
            status_code=400,
            detail="preview_fingerprint is required and must be a non-empty string.",
        )

    target_identity_hash = payload.get("target_identity_hash")
    if not isinstance(target_identity_hash, str) or not target_identity_hash.strip():
        raise HTTPException(
            status_code=400,
            detail="target_identity_hash is required and must be a non-empty string.",
        )

    operator_confirmation_phrase = payload.get("operator_confirmation_phrase")
    if not isinstance(operator_confirmation_phrase, str):
        raise HTTPException(
            status_code=400,
            detail="operator_confirmation_phrase is required and must be a string.",
        )

    correlation_id = payload.get("correlation_id")
    if correlation_id is not None and not isinstance(correlation_id, str):
        raise HTTPException(status_code=400, detail="correlation_id must be a string.")

    return {
        "preview_fingerprint": preview_fingerprint.strip(),
        "target_identity_hash": target_identity_hash.strip(),
        "operator_confirmation_phrase": operator_confirmation_phrase,
        "correlation_id": correlation_id,
    }


def _cemu_backup_create_confirmation_phrase_matches(body: Mapping[str, Any]) -> bool:
    phrase = body.get("operator_confirmation_phrase")
    return phrase == CEMU_CONTROLLER_PROFILE_BACKUP_CONFIRMATION_PHRASE


def _cemu_controller_profile_backup_create_route_safety() -> Dict[str, Any]:
    return {
        "route_gate": CEMU_CONTROLLER_PROFILE_ROUTE_GATE,
        "route_read_only": False,
        "route_write": True,
        "reads_live_config": True,
        "writes_live_config": False,
        "writes_backup_root_only": True,
        "creates_backup": True,
        "creates_directories": True,
        "applies_changes": False,
        "restores_backup": False,
        "appends_log": False,
        "requires_diagnostic_mode": False,
        "requires_regular_chat": True,
        "requires_scope": "config",
        "requires_device_id": True,
        "requires_confirmation_phrase": True,
        "expands_live_write_domain_ids": False,
    }


def _cemu_backup_create_http_status(service_status: str) -> int:
    if service_status == "backed_up":
        return 200
    if service_status in {
        "cemu_process_running",
        "cemu_process_unknown",
        "backup_conflict",
    }:
        return 409
    if service_status in {
        "no_candidate",
        "preview_not_ready",
        "ineligible_candidate",
        "outside_drive_root",
        "read_error",
    }:
        return 422
    if service_status in {"backup_write_error", "metadata_write_error"}:
        return 500
    return 500


def _cemu_backup_create_route_status(service_status: str) -> str:
    if service_status == "backed_up":
        return "ok"
    if service_status == "cemu_process_running":
        return "cemu_running_backup_refused"
    if service_status == "cemu_process_unknown":
        return "cemu_process_unknown_backup_refused"
    return service_status


def _cemu_backup_create_artifact_hash(
    *,
    original_relative_path: Any,
    backup_relative_path: Any,
    metadata_relative_path: Any,
    sha256_before: Any,
    bytes_copied: Any,
    environmental_proof_hash: Any,
) -> str:
    return _canonical_json_hash(
        {
            "original_relative_path": original_relative_path,
            "backup_relative_path": backup_relative_path,
            "metadata_relative_path": metadata_relative_path,
            "sha256_before": sha256_before,
            "bytes_copied": bytes_copied,
            "environmental_proof_hash": environmental_proof_hash,
        }
    )


def _cemu_backup_create_read_created_at(
    drive_root: Any,
    metadata_relative_path: Any,
) -> str | None:
    if not isinstance(metadata_relative_path, str) or not metadata_relative_path:
        return None

    root = Path(drive_root).resolve()
    backup_root = (root / ".aa" / "backups" / "cemu").resolve()
    metadata_path = (root / Path(*PurePosixPath(metadata_relative_path).parts)).resolve()
    try:
        metadata_path.relative_to(backup_root)
    except ValueError:
        return None
    if not metadata_path.is_file():
        return None

    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(metadata, Mapping):
        return None

    created_at = metadata.get("created_at")
    if isinstance(created_at, str) and created_at:
        return created_at
    return None


def _cemu_controller_profile_structured_intent(
    payload: Mapping[str, Any],
    *,
    route_label: str,
) -> Dict[str, Any]:
    raw_xml_carrier_key = _cemu_body_first_matching_key(
        payload,
        CEMU_RAW_XML_CARRIER_KEYS,
    )
    if raw_xml_carrier_key is not None:
        raise HTTPException(
            status_code=400,
            detail=(
                f"{raw_xml_carrier_key} is not accepted in structured-intent "
                f"{route_label} mode."
            ),
        )

    for value in payload.values():
        if _cemu_body_value_looks_like_raw_xml(value):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Raw XML text is not accepted in structured-intent "
                    f"{route_label} mode."
                ),
            )

    intent = payload.get("intent")
    if not isinstance(intent, Mapping):
        raise HTTPException(
            status_code=400,
            detail="intent is required and must be an object.",
        )

    allowed_intent_fields = {
        "selected_profile_id",
        "canonical_mapping",
        "cemu_controls",
        "user_profile_id",
        "device_id",
        "controller_binding_fingerprint",
    }
    for field_name in intent:
        if field_name not in allowed_intent_fields:
            raise HTTPException(
                status_code=400,
                detail=f"intent.{field_name} is not an allowed field.",
            )

    selected_profile_id = intent.get("selected_profile_id")
    if selected_profile_id is not None and not isinstance(selected_profile_id, str):
        raise HTTPException(
            status_code=400,
            detail="intent.selected_profile_id must be a string when supplied.",
        )

    canonical_mapping = intent.get("canonical_mapping")
    if canonical_mapping is not None and not isinstance(canonical_mapping, Mapping):
        raise HTTPException(
            status_code=400,
            detail="intent.canonical_mapping must be an object when supplied.",
        )

    cemu_controls = intent.get("cemu_controls")
    if cemu_controls is not None and not isinstance(cemu_controls, Mapping):
        raise HTTPException(
            status_code=400,
            detail="intent.cemu_controls must be an object when supplied.",
        )
    if cemu_controls is not None:
        for control_name, control_value in cemu_controls.items():
            if not isinstance(control_name, str) or not control_name.strip():
                raise HTTPException(
                    status_code=400,
                    detail="intent.cemu_controls keys must be non-empty strings.",
                )
            if not isinstance(control_value, str) or not control_value.strip():
                raise HTTPException(
                    status_code=400,
                    detail="intent.cemu_controls values must be non-empty strings.",
                )

    user_profile_id = intent.get("user_profile_id")
    if user_profile_id is not None and (
        not isinstance(user_profile_id, str) or not user_profile_id.strip()
    ):
        raise HTTPException(status_code=400, detail="intent.user_profile_id must be a non-empty string.")
    device_id = intent.get("device_id")
    if device_id is not None and (
        not isinstance(device_id, str) or not device_id.strip()
    ):
        raise HTTPException(status_code=400, detail="intent.device_id must be a non-empty string.")
    if isinstance(user_profile_id, str) and user_profile_id.strip() and not device_id:
        raise HTTPException(
            status_code=400,
            detail="intent.device_id is required for profile-scoped Cemu configuration.",
        )
    if device_id and not user_profile_id:
        raise HTTPException(
            status_code=400,
            detail="intent.device_id is accepted only for profile-scoped Cemu configuration.",
        )
    binding_fingerprint = intent.get("controller_binding_fingerprint")
    if binding_fingerprint is not None and (
        not isinstance(binding_fingerprint, str) or not binding_fingerprint.strip()
    ):
        raise HTTPException(status_code=400, detail="intent.controller_binding_fingerprint must be a non-empty string.")

    if canonical_mapping is None and not cemu_controls and not user_profile_id:
        raise HTTPException(
            status_code=400,
            detail="intent must include canonical_mapping or cemu_controls.",
        )

    renderer_intent: Dict[str, Any]
    if isinstance(canonical_mapping, Mapping):
        renderer_intent = dict(canonical_mapping)
    else:
        renderer_intent = {}
    if isinstance(cemu_controls, Mapping):
        renderer_intent["cemu_controls"] = dict(cemu_controls)

    return {
        "selected_profile_id": (
            selected_profile_id.strip()
            if isinstance(selected_profile_id, str) and selected_profile_id.strip()
            else None
        ),
        "canonical_mapping": dict(canonical_mapping)
        if isinstance(canonical_mapping, Mapping)
        else None,
        "cemu_controls": dict(cemu_controls)
        if isinstance(cemu_controls, Mapping)
        else None,
        "renderer_intent": renderer_intent,
        "user_profile_id": user_profile_id.strip() if isinstance(user_profile_id, str) else None,
        "device_id": device_id.strip() if isinstance(device_id, str) else None,
        "controller_binding_fingerprint": (
            binding_fingerprint.strip() if isinstance(binding_fingerprint, str) else None
        ),
    }


def _cemu_backend_owned_renderer_intent(
    request: Request,
    intent: Mapping[str, Any],
) -> Dict[str, Any]:
    """Resolve profile-scoped Cemu intent on the backend.

    Legacy canonical/direct intent remains available to existing internal
    callers. The active drawer uses this branch and may not echo XML-derived
    controls or browser-authored canonical mappings.
    """

    user_profile_id = intent.get("user_profile_id")
    if not isinstance(user_profile_id, str) or not user_profile_id.strip():
        return dict(intent)
    if intent.get("canonical_mapping") is not None or intent.get("cemu_controls"):
        raise HTTPException(
            status_code=400,
            detail="Profile-scoped Cemu intent is backend-owned; canonical_mapping and cemu_controls are not accepted.",
        )

    device_id = str(intent.get("device_id") or "").strip()
    binding = _manager(request).cemu_profile_binding(
        user_profile_id=user_profile_id.strip(),
        device_id=device_id,
    )
    if binding.get("safe_to_apply") is not True:
        raise HTTPException(
            status_code=409,
            detail={
                "error": "cemu_controller_binding_blocked",
                "message": "Cemu configuration is blocked until the saved 8BitDo profile and live XInput slot are verified.",
                "blockers": binding.get("blockers") or [],
            },
        )
    controller_binding = binding.get("controller_binding")
    controller_binding = (
        controller_binding if isinstance(controller_binding, Mapping) else {}
    )
    resolved_device_id = str(controller_binding.get("device_id") or "").strip()
    if resolved_device_id != device_id:
        raise HTTPException(
            status_code=409,
            detail={
                "error": "cemu_controller_device_changed",
                "message": "The selected controller is no longer the reviewed live device. Refresh the Cemu preview.",
            },
        )
    supplied_fingerprint = str(intent.get("controller_binding_fingerprint") or "").strip()
    expected_fingerprint = str(binding.get("controller_binding_fingerprint") or "")
    if not supplied_fingerprint or supplied_fingerprint != expected_fingerprint:
        raise HTTPException(
            status_code=409,
            detail={
                "error": "cemu_controller_binding_stale",
                "message": "The selected controller binding changed. Refresh the Cemu preview.",
            },
        )

    return {
        **dict(intent),
        "selected_profile_id": binding.get("controller_profile_id"),
        "canonical_mapping": binding.get("canonical_mapping"),
        "cemu_controls": None,
        "renderer_intent": {
            **dict(binding.get("canonical_mapping") or {}),
            "controller_binding": dict(binding.get("controller_binding") or {}),
        },
        "controller_binding": binding.get("controller_binding"),
        "game_profile_overrides": binding.get("game_profile_overrides") or [],
    }


def _cemu_controller_profile_apply_plan_structured_intent(
    payload: Mapping[str, Any],
) -> Dict[str, Any]:
    return _cemu_controller_profile_structured_intent(
        payload,
        route_label="apply-plan",
    )


def _cemu_controller_profile_apply_structured_intent(
    payload: Mapping[str, Any],
) -> Dict[str, Any]:
    return _cemu_controller_profile_structured_intent(
        payload,
        route_label="apply",
    )


def _cemu_controller_profile_apply_plan_body(payload: Any) -> Dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise HTTPException(status_code=400, detail="JSON object body is required.")

    for value in payload.values():
        if _cemu_body_value_contains_absolute_path(value):
            raise HTTPException(
                status_code=400,
                detail="Absolute filesystem paths are not accepted by this read route.",
            )

    for value in payload.values():
        if _cemu_body_value_contains_confirmation_phrase(value):
            raise HTTPException(
                status_code=400,
                detail="Operator confirmation phrases are not accepted by this read route.",
            )

    if "intent" in payload and "proposed_xml_text" in payload:
        raise HTTPException(
            status_code=400,
            detail="proposed_xml_text is not accepted in structured-intent apply-plan mode.",
        )

    input_mode = "structured_intent" if "intent" in payload else "proposed_xml_text"
    allowed_fields = {
        "preview_fingerprint",
        "backup_metadata_relative_path",
        "proposed_xml_text",
        "intent",
        "expected_proposed_hash",
        "correlation_id",
    }
    for field_name in payload:
        if field_name not in allowed_fields:
            raise HTTPException(
                status_code=400,
                detail=f"{field_name} is not an allowed body field.",
            )

    preview_fingerprint = payload.get("preview_fingerprint")
    if not isinstance(preview_fingerprint, str) or not preview_fingerprint.strip():
        raise HTTPException(
            status_code=400,
            detail="preview_fingerprint is required and must be a string.",
        )

    backup_metadata_relative_path = payload.get("backup_metadata_relative_path")
    if (
        not isinstance(backup_metadata_relative_path, str)
        or not backup_metadata_relative_path.strip()
    ):
        raise HTTPException(
            status_code=400,
            detail="backup_metadata_relative_path is required and must be a string.",
        )

    proposed_xml_text = None
    intent = None
    expected_proposed_hash = None
    if input_mode == "structured_intent":
        intent = _cemu_controller_profile_apply_plan_structured_intent(payload)
        raw_expected_proposed_hash = payload.get("expected_proposed_hash")
        if raw_expected_proposed_hash is not None:
            if (
                not isinstance(raw_expected_proposed_hash, str)
                or not raw_expected_proposed_hash.strip()
            ):
                raise HTTPException(
                    status_code=400,
                    detail="expected_proposed_hash must be a non-empty string when supplied.",
                )
            expected_proposed_hash = raw_expected_proposed_hash.strip()
            if not re.fullmatch(r"[0-9a-fA-F]{64}", expected_proposed_hash):
                raise HTTPException(
                    status_code=400,
                    detail="expected_proposed_hash must be a SHA-256 hex digest.",
                )
            expected_proposed_hash = expected_proposed_hash.lower()
    else:
        proposed_xml_text = payload.get("proposed_xml_text")
        if not isinstance(proposed_xml_text, str):
            raise HTTPException(
                status_code=400,
                detail="proposed_xml_text is required and must be a string.",
            )
        try:
            proposed_xml_bytes = proposed_xml_text.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise HTTPException(
                status_code=400,
                detail=f"proposed_xml_text must be UTF-8 encodable: {exc}.",
            ) from exc
        if len(proposed_xml_bytes) > CEMU_PROPOSED_XML_BYTE_CAP:
            raise HTTPException(
                status_code=400,
                detail=(
                    "proposed_xml_text exceeds the "
                    f"{CEMU_PROPOSED_XML_BYTE_CAP} byte limit."
                ),
            )

    correlation_id = payload.get("correlation_id")
    if correlation_id is not None and not isinstance(correlation_id, str):
        raise HTTPException(status_code=400, detail="correlation_id must be a string.")

    return {
        "input_mode": input_mode,
        "preview_fingerprint": preview_fingerprint.strip(),
        "backup_metadata_relative_path": backup_metadata_relative_path.strip(),
        "proposed_xml_text": proposed_xml_text,
        "intent": intent,
        "expected_proposed_hash": expected_proposed_hash,
        "correlation_id": correlation_id,
    }


def _cemu_controller_profile_apply_body(payload: Any) -> Dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise HTTPException(status_code=400, detail="JSON object body is required.")

    input_mode = "structured_intent" if "intent" in payload else "proposed_xml_text"

    for value in payload.values():
        if _cemu_body_value_contains_absolute_path(value):
            raise HTTPException(
                status_code=400,
                detail="Absolute filesystem paths are not accepted by this route.",
            )

    for field_name, value in payload.items():
        if field_name != "operator_confirmation_phrase":
            if _cemu_body_value_equals_apply_confirmation(value):
                raise HTTPException(
                    status_code=400,
                    detail="Apply confirmation phrase is accepted only in operator_confirmation_phrase.",
                )

    allowed_fields = {
        "preview_fingerprint",
        "apply_plan_hash",
        "backup_metadata_relative_path",
        "proposed_xml_text",
        "intent",
        "expected_proposed_hash",
        "operator_confirmation_phrase",
        "correlation_id",
    }
    for field_name in payload:
        if field_name not in allowed_fields:
            raise HTTPException(
                status_code=400,
                detail=f"{field_name} is not an allowed body field.",
            )

    preview_fingerprint = payload.get("preview_fingerprint")
    if not isinstance(preview_fingerprint, str) or not preview_fingerprint.strip():
        raise HTTPException(
            status_code=400,
            detail="preview_fingerprint is required and must be a non-empty string.",
        )

    apply_plan_hash = payload.get("apply_plan_hash")
    if not isinstance(apply_plan_hash, str) or not apply_plan_hash.strip():
        raise HTTPException(
            status_code=400,
            detail="apply_plan_hash is required and must be a non-empty string.",
        )

    backup_metadata_relative_path = payload.get("backup_metadata_relative_path")
    if (
        not isinstance(backup_metadata_relative_path, str)
        or not backup_metadata_relative_path.strip()
    ):
        raise HTTPException(
            status_code=400,
            detail="backup_metadata_relative_path is required and must be a non-empty string.",
        )

    proposed_xml_text = None
    intent = None
    expected_proposed_hash = None
    if input_mode == "structured_intent":
        intent = _cemu_controller_profile_apply_structured_intent(payload)
        raw_expected_proposed_hash = payload.get("expected_proposed_hash")
        if (
            not isinstance(raw_expected_proposed_hash, str)
            or not raw_expected_proposed_hash.strip()
        ):
            raise HTTPException(
                status_code=400,
                detail="expected_proposed_hash is required and must be a non-empty string in structured-intent apply mode.",
            )
        expected_proposed_hash = raw_expected_proposed_hash.strip()
        if not re.fullmatch(r"[0-9a-fA-F]{64}", expected_proposed_hash):
            raise HTTPException(
                status_code=400,
                detail="expected_proposed_hash must be a SHA-256 hex digest.",
            )
        expected_proposed_hash = expected_proposed_hash.lower()
    else:
        proposed_xml_text = payload.get("proposed_xml_text")
        if not isinstance(proposed_xml_text, str):
            raise HTTPException(
                status_code=400,
                detail="proposed_xml_text is required and must be a string.",
            )
        try:
            proposed_xml_bytes = proposed_xml_text.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise HTTPException(
                status_code=400,
                detail=f"proposed_xml_text must be UTF-8 encodable: {exc}.",
            ) from exc
        if len(proposed_xml_bytes) > CEMU_PROPOSED_XML_BYTE_CAP:
            raise HTTPException(
                status_code=400,
                detail=(
                    "proposed_xml_text exceeds the "
                    f"{CEMU_PROPOSED_XML_BYTE_CAP} byte limit."
                ),
            )

    operator_confirmation_phrase = payload.get("operator_confirmation_phrase")
    if not isinstance(operator_confirmation_phrase, str):
        raise HTTPException(
            status_code=400,
            detail="operator_confirmation_phrase is required and must be a string.",
        )

    correlation_id = payload.get("correlation_id")
    if correlation_id is not None and not isinstance(correlation_id, str):
        raise HTTPException(status_code=400, detail="correlation_id must be a string.")

    return {
        "input_mode": input_mode,
        "preview_fingerprint": preview_fingerprint.strip(),
        "apply_plan_hash": apply_plan_hash.strip(),
        "backup_metadata_relative_path": backup_metadata_relative_path.strip(),
        "proposed_xml_text": proposed_xml_text,
        "intent": intent,
        "expected_proposed_hash": expected_proposed_hash,
        "operator_confirmation_phrase": operator_confirmation_phrase,
        "correlation_id": correlation_id,
    }


def _cemu_controller_profile_restore_body(payload: Any) -> Dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise HTTPException(status_code=400, detail="JSON object body is required.")

    for value in payload.values():
        if _cemu_body_value_contains_absolute_path(value):
            raise HTTPException(
                status_code=400,
                detail="Absolute filesystem paths are not accepted by this route.",
            )

    for value in payload.values():
        if _cemu_body_value_contains_dot_segment(value):
            raise HTTPException(
                status_code=400,
                detail="Dot-segment path traversal is not accepted by this route.",
            )

    for field_name, value in payload.items():
        if field_name != "operator_confirmation_phrase":
            if _cemu_body_value_equals_restore_confirmation(value):
                raise HTTPException(
                    status_code=400,
                    detail="Restore confirmation phrase is accepted only in operator_confirmation_phrase.",
                )

    allowed_fields = {
        "backup_metadata_relative_path",
        "operator_confirmation_phrase",
        "accept_environmental_proof_drift",
        "correlation_id",
    }
    for field_name in payload:
        if field_name not in allowed_fields:
            raise HTTPException(
                status_code=400,
                detail=f"{field_name} is not an allowed body field.",
            )

    backup_metadata_relative_path = payload.get("backup_metadata_relative_path")
    if (
        not isinstance(backup_metadata_relative_path, str)
        or not backup_metadata_relative_path.strip()
    ):
        raise HTTPException(
            status_code=400,
            detail="backup_metadata_relative_path is required and must be a non-empty string.",
        )

    operator_confirmation_phrase = payload.get("operator_confirmation_phrase")
    if not isinstance(operator_confirmation_phrase, str):
        raise HTTPException(
            status_code=400,
            detail="operator_confirmation_phrase is required and must be a string.",
        )

    accept_environmental_proof_drift = payload.get(
        "accept_environmental_proof_drift",
        False,
    )
    if not isinstance(accept_environmental_proof_drift, bool):
        raise HTTPException(
            status_code=400,
            detail="accept_environmental_proof_drift must be a bool.",
        )

    correlation_id = payload.get("correlation_id")
    if correlation_id is not None and not isinstance(correlation_id, str):
        raise HTTPException(status_code=400, detail="correlation_id must be a string.")

    return {
        "backup_metadata_relative_path": backup_metadata_relative_path.strip(),
        "operator_confirmation_phrase": operator_confirmation_phrase,
        "accept_environmental_proof_drift": accept_environmental_proof_drift,
        "correlation_id": correlation_id,
    }


def _cemu_apply_plan_backup_metadata_path(
    drive_root: Any,
    backup_metadata_relative_path: str,
) -> Path:
    if "\\" in backup_metadata_relative_path:
        raise HTTPException(
            status_code=400,
            detail="backup_metadata_relative_path must use POSIX-style separators.",
        )

    relative_path = PurePosixPath(backup_metadata_relative_path)
    if relative_path.is_absolute():
        raise HTTPException(
            status_code=400,
            detail="backup_metadata_relative_path must be root-relative.",
        )
    if any(part in {"", ".", ".."} for part in relative_path.parts):
        raise HTTPException(
            status_code=400,
            detail="backup_metadata_relative_path must not contain dot segments.",
        )
    if not backup_metadata_relative_path.endswith(".metadata.json"):
        raise HTTPException(
            status_code=400,
            detail="backup_metadata_relative_path must end in .metadata.json.",
        )

    root = Path(drive_root).resolve()
    backup_root = (root / ".aa" / "backups" / "cemu").resolve()
    metadata_path = (root / Path(*relative_path.parts)).resolve()

    try:
        metadata_path.relative_to(root)
        metadata_path.relative_to(backup_root)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=(
                "backup_metadata_relative_path must stay under "
                ".aa/backups/cemu."
            ),
        ) from exc

    return metadata_path


def _cemu_controller_profile_apply_route_safety() -> Dict[str, Any]:
    return {
        "route_gate": CEMU_CONTROLLER_PROFILE_ROUTE_GATE,
        "route_write": True,
        "route_read_only": False,
        "reads_live_config": True,
        "writes_live_config": True,
        "creates_backup": False,
        "consumes_backup_metadata": True,
        "creates_temp_file": True,
        "atomic_replace": True,
        "applies_changes": True,
        "restores_backup": False,
        "appends_log": True,
        "requires_diagnostic_mode": False,
        "requires_regular_chat": True,
        "requires_scope": "config",
        "requires_device_id": True,
        "requires_confirmation_phrase": True,
        "expands_live_write_domain_ids": False,
    }


def _cemu_controller_profile_restore_route_safety() -> Dict[str, Any]:
    return {
        "route_gate": CEMU_CONTROLLER_PROFILE_ROUTE_GATE,
        "route_write": True,
        "route_read_only": False,
        "reads_live_config": True,
        "writes_live_config": True,
        "applies_changes": False,
        "restores_backup": True,
        "creates_backup": True,
        "consumes_backup_metadata": True,
        "creates_temp_file": True,
        "atomic_replace": True,
        "appends_log": True,
        "requires_diagnostic_mode": False,
        "requires_regular_chat": True,
        "requires_scope": "config",
        "requires_device_id": True,
        "requires_confirmation_phrase": True,
        "expands_live_write_domain_ids": False,
    }


def _cemu_controller_profile_apply_plan_route_safety() -> Dict[str, Any]:
    return {
        "route_gate": CEMU_CONTROLLER_PROFILE_ROUTE_GATE,
        "route_read_only": True,
        "reads_live_config": True,
        "proposes_changes": True,
        "writes_live_config": False,
        "creates_backup": False,
        "applies_changes": False,
        "restores_backup": False,
        "appends_log": False,
        "requires_diagnostic_mode": False,
        "requires_regular_chat": True,
        "requires_scope": "state",
        "live_write_authority": "none",
        "expands_live_write_domain_ids": False,
    }


def _cemu_apply_plan_structured_intent_safety(
    base_safety: Mapping[str, Any],
) -> Dict[str, Any]:
    safety = dict(base_safety)
    safety.update(
        {
            "source": "backend_generated",
            "renderer_scope": "preview_only",
            "frontend_xml_allowed": False,
        }
    )
    return safety


def _cemu_controller_profile_apply_plan_route_provenance(
    input_mode: str,
) -> Dict[str, Any]:
    return {
        "generated_by": "console_wizard_cemu_apply_plan_route_v2",
        "preview_source": "cemu_controller_config_preview_v1",
        "renderer_source": (
            "canonical_to_cemu_profile_preview_v1"
            if input_mode == "structured_intent"
            else None
        ),
        "apply_plan_source": "cemu_controller_config_apply_plan_v1",
        "route_scope": "read_gated_apply_plan",
        "input_mode": input_mode,
        "source": (
            "backend_generated"
            if input_mode == "structured_intent"
            else "client_supplied_proposed_xml"
        ),
        "frontend_xml_allowed": input_mode != "structured_intent",
        "live_write_authority": "none",
    }


def _cemu_apply_plan_authority(*, expose_future_apply_phrase: bool) -> Dict[str, Any]:
    authority = {
        "note": (
            "This route does not accept this phrase. "
            "Apply is a separate operator-gated route."
        ),
    }
    if expose_future_apply_phrase:
        authority["required_confirmation_phrase_for_future_apply"] = (
            CEMU_CONTROLLER_PROFILE_APPLY_CONFIRMATION_PHRASE
        )
    else:
        authority["required_confirmation_phrase_for_future_apply"] = None
    return authority


def _cemu_apply_plan_hide_absolute_paths(value: Any) -> Any:
    if isinstance(value, str):
        if _cemu_body_value_contains_absolute_path(value):
            return None
        return value

    if isinstance(value, Mapping):
        return {
            key: _cemu_apply_plan_hide_absolute_paths(nested_value)
            for key, nested_value in value.items()
        }

    if isinstance(value, list):
        return [
            _cemu_apply_plan_hide_absolute_paths(nested_value)
            for nested_value in value
        ]

    return value


def _cemu_apply_plan_null_fingerprints() -> Dict[str, Any]:
    return {
        "preview_fingerprint": None,
        "current_hash": None,
        "target_identity_hash": None,
        "environmental_proof_hash": None,
        "proposed_hash": None,
        "diff_hash": None,
        "apply_plan_hash": None,
    }


def _cemu_apply_null_fingerprints() -> Dict[str, Any]:
    return {
        "preview_fingerprint": None,
        "current_hash": None,
        "target_identity_hash": None,
        "environmental_proof_hash": None,
        "proposed_hash": None,
        "diff_hash": None,
        "apply_plan_hash": None,
        "sha256_before": None,
        "sha256_after": None,
    }


def _cemu_apply_plan_warning_for_preflight(
    preview: Mapping[str, Any],
) -> List[Dict[str, str]]:
    environmental_proof = preview.get("environmental_proof")
    if not isinstance(environmental_proof, Mapping):
        return []

    preflight = environmental_proof.get("preflight")
    if not isinstance(preflight, Mapping):
        return []

    if preflight.get("ready_for_future_apply") is not False:
        return []

    return [
        {
            "source": "route",
            "code": "cemu_running_warning_apply_plan_still_allowed",
            "reason": (
                "Cemu may be running or future apply readiness is false; "
                "apply-plan is still allowed because it is read-only."
            ),
        }
    ]


def _cemu_apply_plan_ready_without_consent_synthetic(
    apply_plan: Mapping[str, Any],
) -> bool:
    preconditions = apply_plan.get("preconditions")
    if not isinstance(preconditions, list):
        return False

    saw_operator_consent = False
    for precondition in preconditions:
        if not isinstance(precondition, Mapping):
            return False
        precondition_id = precondition.get("id")
        if precondition_id == "operator_consent":
            saw_operator_consent = True
            continue
        if precondition.get("satisfied") is not True:
            return False

    return saw_operator_consent


def _cemu_apply_plan_target_text_for_diff(
    drive_root: Any,
    apply_plan: Mapping[str, Any],
) -> tuple[str | None, str | None, Dict[str, str] | None]:
    target_relative_path = apply_plan.get("target_relative_path")
    target_path_text = apply_plan.get("target_path")
    if not isinstance(target_relative_path, str) or not target_relative_path:
        return None, None, {
            "source": "route",
            "code": "target_relative_path_missing_for_diff",
            "reason": "Apply-plan did not return a target_relative_path for diff generation.",
        }
    if not isinstance(target_path_text, str) or not target_path_text:
        return target_relative_path, None, {
            "source": "route",
            "code": "target_path_missing_for_diff",
            "reason": "Apply-plan did not return a target_path for diff generation.",
        }

    root = Path(drive_root).resolve()
    target_path = Path(target_path_text).resolve()
    try:
        bounded_relative_path = target_path.relative_to(root).as_posix()
    except ValueError:
        return target_relative_path, None, {
            "source": "route",
            "code": "target_path_outside_drive_root_for_diff",
            "reason": "Apply-plan target path is outside drive_root; diff generation refused.",
        }

    if bounded_relative_path != target_relative_path:
        return target_relative_path, None, {
            "source": "route",
            "code": "target_path_relative_mismatch_for_diff",
            "reason": "Apply-plan target path did not match target_relative_path.",
        }
    if not target_path.is_file():
        return target_relative_path, None, {
            "source": "route",
            "code": "target_file_missing_for_diff",
            "reason": "Apply-plan target file could not be read for diff generation.",
        }

    try:
        return target_relative_path, target_path.read_text(encoding="utf-8"), None
    except OSError as exc:
        return target_relative_path, None, {
            "source": "route",
            "code": "target_read_error_for_diff",
            "reason": f"Could not read apply-plan target for diff generation: {type(exc).__name__}: {exc}",
        }


def _cemu_apply_route_cemu_process_is_not_dead(
    apply_plan: Mapping[str, Any],
) -> bool:
    environmental_proof = apply_plan.get("environmental_proof")
    if not isinstance(environmental_proof, Mapping):
        return True

    discovery_summary = environmental_proof.get("discovery_summary")
    if not isinstance(discovery_summary, Mapping):
        return True

    cemu_process = discovery_summary.get("cemu_process")
    if not isinstance(cemu_process, Mapping):
        return True

    return cemu_process.get("running") is not False


def _cemu_controller_profile_apply_plan_diff(
    drive_root: Any,
    apply_plan: Mapping[str, Any],
    proposed_xml_text: str,
) -> Dict[str, Any]:
    target_relative_path, current_text, warning = _cemu_apply_plan_target_text_for_diff(
        drive_root,
        apply_plan,
    )
    proposed_bytes_count = len(proposed_xml_text.encode("utf-8"))
    if current_text is None:
        return {
            "config_kind": "controller_profile_xml",
            "target_relative_path": target_relative_path,
            "proposed_bytes_count": proposed_bytes_count,
            "unified_diff": None,
            "unified_diff_lines": 0,
            "warning": warning,
        }

    diff_lines = list(
        difflib.unified_diff(
            current_text.splitlines(),
            proposed_xml_text.splitlines(),
            fromfile=f"a/{target_relative_path}",
            tofile=f"b/{target_relative_path}",
            lineterm="",
        )
    )
    unified_diff = "\n".join(diff_lines)
    return {
        "config_kind": "controller_profile_xml",
        "target_relative_path": target_relative_path,
        "proposed_bytes_count": proposed_bytes_count,
        "unified_diff": unified_diff,
        "unified_diff_lines": len(diff_lines),
        "warning": None,
    }


def _cemu_controller_profile_apply_plan_fingerprints(
    *,
    preview_fingerprints: Mapping[str, Any],
    apply_plan: Mapping[str, Any],
    proposed_xml_text: str,
    unified_diff: str | None,
    backup_metadata_relative_path: str,
) -> Dict[str, Any]:
    proposed_hash = _sha256_text(proposed_xml_text)
    diff_hash = _sha256_text(unified_diff) if unified_diff is not None else None
    environmental_proof = apply_plan.get("environmental_proof")
    if not isinstance(environmental_proof, Mapping):
        environmental_proof = {}
    environmental_proof_hash = environmental_proof.get("proof_hash")
    if not isinstance(environmental_proof_hash, str) or not environmental_proof_hash:
        environmental_proof_hash = None

    preview_fingerprint = preview_fingerprints.get("preview_fingerprint")
    target_identity_hash = preview_fingerprints.get("target_identity_hash")
    apply_plan_hash = _canonical_json_hash(
        {
            "preview_fingerprint": preview_fingerprint,
            "proposed_hash": proposed_hash,
            "diff_hash": diff_hash,
            "target_identity_hash": target_identity_hash,
            "environmental_proof_hash": environmental_proof_hash,
            "backup_metadata_relative_path": backup_metadata_relative_path,
        }
    )

    return {
        "preview_fingerprint": preview_fingerprint,
        "current_hash": preview_fingerprints.get("current_hash"),
        "target_identity_hash": target_identity_hash,
        "environmental_proof_hash": environmental_proof_hash,
        "proposed_hash": proposed_hash,
        "diff_hash": diff_hash,
        "apply_plan_hash": apply_plan_hash,
    }


def _cemu_apply_route_fingerprints(
    route_fingerprints: Mapping[str, Any],
    apply_result: Mapping[str, Any] | None,
) -> Dict[str, Any]:
    return {
        "preview_fingerprint": route_fingerprints.get("preview_fingerprint"),
        "current_hash": route_fingerprints.get("current_hash"),
        "target_identity_hash": route_fingerprints.get("target_identity_hash"),
        "environmental_proof_hash": route_fingerprints.get("environmental_proof_hash"),
        "proposed_hash": route_fingerprints.get("proposed_hash"),
        "diff_hash": route_fingerprints.get("diff_hash"),
        "apply_plan_hash": route_fingerprints.get("apply_plan_hash"),
        "sha256_before": (apply_result or {}).get("sha256_before"),
        "sha256_after": (apply_result or {}).get("sha256_after"),
    }


def _cemu_apply_route_backup_reference(
    backup_metadata_relative_path: str,
    apply_plan: Mapping[str, Any],
) -> Dict[str, Any]:
    backup_metadata = apply_plan.get("backup_metadata")
    if not isinstance(backup_metadata, Mapping):
        backup_metadata = {}
    return {
        "backup_metadata_relative_path": backup_metadata_relative_path,
        "sha256_before": backup_metadata.get("sha256_before"),
        "target_relative_path": apply_plan.get("target_relative_path"),
    }


def _cemu_apply_route_http_status(route_status: str) -> int:
    if route_status == "applied":
        return 200
    if route_status in {
        "preview_fingerprint_mismatch",
        "apply_plan_hash_mismatch",
        "cemu_running_apply_refused",
        "plan_not_ready",
        "target_drifted_between_plan_and_apply",
        "environmental_proof_drifted_between_plan_and_apply",
        "cemu_process_no_longer_dead",
        "temp_path_already_exists",
    }:
        return 409
    if route_status in {
        "backup_metadata_missing",
        "target_outside_drive_root",
        "target_not_cemu_controller_profile",
        "target_path_missing",
        "target_recheck_failed",
        "post_apply_hash_mismatch_rolled_back",
        "settings_cleanup_backup_failed",
        "settings_cleanup_failed_rolled_back",
        "audit_log_failed_rolled_back",
    }:
        return 422
    if route_status == "operator_confirmation_phrase_mismatch":
        return 403
    return 500


def _cemu_apply_route_status(service_status: str) -> str:
    if service_status == "operator_confirmation_phrase_mismatch":
        return "route_internal_inconsistency"
    return service_status


def _cemu_restore_route_status(service_status: str) -> str:
    if service_status in {
        "operator_consent_missing",
        "operator_confirmation_phrase_mismatch",
    }:
        return "route_internal_inconsistency"
    return service_status


def _cemu_restore_route_http_status(route_status: str) -> int:
    if route_status == "restored":
        return 200
    if route_status in {
        "cemu_process_not_dead",
        "cemu_exe_started_during_restore",
        "environmental_proof_drifted",
        "temp_path_already_exists",
    }:
        return 409
    if route_status in {
        "metadata_outside_drive_root",
        "metadata_missing",
        "metadata_not_file",
        "metadata_json_error",
        "metadata_read_error",
        "metadata_not_object",
        "backup_schema_mismatch",
        "unsupported_config_kind",
        "backup_bak_missing_or_corrupt",
        "missing_original_path",
        "target_outside_drive_root",
        "target_not_cemu_controller_profile",
        "backup_metadata_missing",
        "post_restore_hash_mismatch_rolled_back",
        "audit_log_failed_rolled_back",
    }:
        return 422
    return 500


def _cemu_restore_route_backup_reference(
    backup_metadata_relative_path: str,
    restore_result: Mapping[str, Any] | None,
) -> Dict[str, Any]:
    result = restore_result or {}
    return {
        "backup_metadata_relative_path": backup_metadata_relative_path,
        "backup_bak_relative_path": result.get("backup_bak_relative_path"),
        "sha256_backup_bak": result.get("sha256_backup_bak"),
        "target_relative_path": result.get("target_relative_path"),
    }


def _cemu_restore_route_pre_restore_reference(
    restore_result: Mapping[str, Any] | None,
) -> Dict[str, Any]:
    result = restore_result or {}
    return {
        "pre_restore_backup_relative_path": result.get(
            "pre_restore_backup_relative_path"
        ),
        "pre_restore_metadata_relative_path": result.get(
            "pre_restore_metadata_relative_path"
        ),
        "sha256_before_restore": result.get("sha256_before_restore"),
    }


def _cemu_apply_plan_drift_warnings(
    *,
    preview_fingerprints: Mapping[str, Any],
    apply_plan: Mapping[str, Any],
    route_fingerprints: Mapping[str, Any],
) -> List[Dict[str, str]]:
    warnings: List[Dict[str, str]] = []

    if route_fingerprints.get("proposed_hash") != apply_plan.get("proposed_sha256"):
        warnings.append(
            {
                "source": "route",
                "code": "proposed_hash_drift_between_route_and_service",
                "reason": "Route proposed hash does not match apply-plan proposed_sha256.",
            }
        )

    preview_environmental_proof_hash = preview_fingerprints.get("environmental_proof_hash")
    apply_plan_environmental_proof_hash = route_fingerprints.get("environmental_proof_hash")
    if preview_environmental_proof_hash != apply_plan_environmental_proof_hash:
        warnings.append(
            {
                "source": "route",
                "code": "environmental_proof_drift_between_preview_and_apply_plan",
                "reason": (
                    "Preview environmental proof hash differs from apply-plan "
                    "environmental proof hash; apply-plan hash is used."
                ),
            }
        )

    return warnings


def _cemu_controller_profile_preview_route_safety() -> Dict[str, Any]:
    return {
        "route_gate": CEMU_CONTROLLER_PROFILE_ROUTE_GATE,
        "route_read_only": True,
        "reads_live_config": True,
        "writes_live_config": False,
        "creates_backup": False,
        "applies_changes": False,
        "restores_backup": False,
        "appends_log": False,
        "requires_diagnostic_mode": False,
        "requires_regular_chat": True,
        "requires_scope": "state",
        "expands_live_write_domain_ids": False,
    }


CEMU_PUBLIC_PREVIEW_FIELDS = ("status", "parsed", "warnings")


def _cemu_public_preview_envelope(preview: Mapping[str, Any]) -> Dict[str, Any]:
    # Browser-facing preview keeps parsed because the frontend needs
    # parsed.mappings, while rich discovery/proof service objects stay backend-only.
    # parsed.path values are XML-node breadcrumbs, not filesystem paths.
    return {
        field_name: preview.get(field_name)
        for field_name in CEMU_PUBLIC_PREVIEW_FIELDS
    }


def _cemu_controller_profile_proposed_config_route_safety() -> Dict[str, Any]:
    return {
        "route_gate": CEMU_CONTROLLER_PROFILE_ROUTE_GATE,
        "route_read_only": True,
        "reads_live_config": True,
        "proposes_changes": True,
        "writes_live_config": False,
        "creates_backup": False,
        "applies_changes": False,
        "restores_backup": False,
        "appends_log": False,
        "requires_diagnostic_mode": False,
        "requires_regular_chat": True,
        "requires_scope": "state",
        "source": "backend_generated",
        "frontend_xml_allowed": False,
        "live_write_authority": "none",
        "expands_live_write_domain_ids": False,
    }


def _cemu_controller_profile_proposed_config_route_provenance() -> Dict[str, Any]:
    return {
        "generated_by": "console_wizard_cemu_proposed_config_route_v1",
        "preview_source": "cemu_controller_config_preview_v1",
        "renderer_source": "canonical_to_cemu_profile_preview_v1",
        "route_scope": "read_gated_proposed_config",
        "source": "backend_generated",
        "frontend_xml_allowed": False,
        "live_write_authority": "none",
    }


def _cemu_proposed_config_null_payload(
    *,
    status: str,
    route_status: str,
    correlation_id: str,
    supplied_preview_fingerprint: str | None,
    recomputed_preview_fingerprint: str | None,
    warnings: List[Dict[str, str]],
    safety: Mapping[str, Any],
    provenance: Mapping[str, Any],
    target_relative_path: str | None = None,
) -> Dict[str, Any]:
    return {
        "success": False,
        "status": status,
        "route_status": route_status,
        "renderer_status": None,
        "correlation_id": correlation_id,
        "preview_fingerprint": recomputed_preview_fingerprint,
        "supplied_preview_fingerprint": supplied_preview_fingerprint,
        "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
        "target_relative_path": target_relative_path,
        "proposed_hash": None,
        "unified_diff": None,
        "unified_diff_lines": 0,
        "warnings": warnings,
        "safety": dict(safety),
        "provenance": dict(provenance),
        "next_recommended_action": "operator_repeats_preview_then_repeats_proposed_config",
    }


def _cemu_preview_route_warning_for_preflight(
    preview: Mapping[str, Any],
) -> List[Dict[str, str]]:
    environmental_proof = preview.get("environmental_proof")
    if not isinstance(environmental_proof, Mapping):
        return []

    preflight = environmental_proof.get("preflight")
    if not isinstance(preflight, Mapping):
        return []

    if preflight.get("ready_for_future_apply") is not False:
        return []

    return [
        {
            "source": "route",
            "code": "cemu_running_warning_preview_still_allowed",
            "reason": (
                "Cemu may be running or future apply readiness is false; "
                "preview is still allowed because it is read-only."
            ),
        }
    ]


def _cemu_preview_current_hash_from_fingerprints(
    environmental_proof: Mapping[str, Any],
    chosen_relative_path: str | None,
) -> str | None:
    if not chosen_relative_path:
        return None

    file_fingerprints = environmental_proof.get("file_fingerprints")
    if not isinstance(file_fingerprints, list):
        return None

    for fingerprint in file_fingerprints:
        if not isinstance(fingerprint, Mapping):
            continue
        if fingerprint.get("relative_path") != chosen_relative_path:
            continue
        sha256 = fingerprint.get("sha256")
        if isinstance(sha256, str) and sha256:
            return sha256

    return None


def _cemu_preview_current_hash_from_chosen_file(
    drive_root: Any,
    chosen_candidate: Mapping[str, Any] | None,
    chosen_relative_path: str | None,
) -> str | None:
    if chosen_candidate is None or not chosen_relative_path:
        return None

    raw_path = chosen_candidate.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None

    root = Path(drive_root).resolve()
    candidate_path = Path(raw_path).resolve()

    try:
        relative_path = candidate_path.relative_to(root).as_posix()
    except ValueError:
        return None

    if relative_path != chosen_relative_path:
        return None
    if not candidate_path.is_file():
        return None

    return hashlib.sha256(candidate_path.read_bytes()).hexdigest()


def _cemu_controller_profile_preview_fingerprints(
    drive_root: Any,
    preview: Mapping[str, Any],
) -> Dict[str, Any]:
    chosen_candidate = preview.get("chosen_candidate")
    if not isinstance(chosen_candidate, Mapping):
        chosen_candidate = None

    chosen_relative_path = None
    config_kind = None
    if chosen_candidate is not None:
        raw_relative_path = chosen_candidate.get("relative_path")
        raw_config_kind = chosen_candidate.get("config_kind")
        if isinstance(raw_relative_path, str):
            chosen_relative_path = raw_relative_path
        if isinstance(raw_config_kind, str):
            config_kind = raw_config_kind

    environmental_proof = preview.get("environmental_proof")
    if not isinstance(environmental_proof, Mapping):
        environmental_proof = {}

    environmental_proof_hash = environmental_proof.get("proof_hash")
    if not isinstance(environmental_proof_hash, str) or not environmental_proof_hash:
        environmental_proof_hash = None

    current_hash = _cemu_preview_current_hash_from_fingerprints(
        environmental_proof,
        chosen_relative_path,
    )
    if current_hash is None:
        current_hash = _cemu_preview_current_hash_from_chosen_file(
            drive_root,
            chosen_candidate,
            chosen_relative_path,
        )

    target_identity_hash = _canonical_json_hash(
        {
            "chosen_relative_path": chosen_relative_path,
            "config_kind": config_kind,
        }
    )
    preview_fingerprint = _canonical_json_hash(
        {
            "status": preview.get("status"),
            "chosen_relative_path": chosen_relative_path,
            "config_kind": config_kind,
            "current_hash": current_hash,
            "environmental_proof_hash": environmental_proof_hash,
            "target_identity_hash": target_identity_hash,
        }
    )

    return {
        "preview_fingerprint": preview_fingerprint,
        "current_hash": current_hash,
        "target_identity_hash": target_identity_hash,
        "environmental_proof_hash": environmental_proof_hash,
        "proposed_hash": None,
        "diff_hash": None,
    }


def _cemu_preview_current_hash_warning(
    preview: Mapping[str, Any],
    fingerprints: Mapping[str, Any],
) -> List[Dict[str, str]]:
    if fingerprints.get("current_hash") is not None:
        return []
    if not isinstance(preview.get("chosen_candidate"), Mapping):
        return []

    return [
        {
            "source": "route",
            "code": "current_hash_unavailable_for_chosen_candidate",
            "reason": (
                "The preview chose a Cemu candidate, but the route could not "
                "find a current hash for that candidate."
            ),
        }
    ]


def _cemu_proposed_config_current_profile_text(
    drive_root: Any,
    preview: Mapping[str, Any],
) -> tuple[str | None, str | None, Dict[str, str] | None]:
    chosen_candidate = preview.get("chosen_candidate")
    if not isinstance(chosen_candidate, Mapping):
        return None, None, {
            "source": "route",
            "code": "no_cemu_candidate",
            "reason": "No Cemu controller profile candidate is available for proposed-config rendering.",
        }

    if chosen_candidate.get("config_kind") != "controller_profile_xml":
        return None, None, {
            "source": "route",
            "code": "controller_profile_required",
            "reason": "Proposed-config rendering requires a Cemu controllerProfiles/*.xml candidate.",
        }

    raw_relative_path = chosen_candidate.get("relative_path")
    if not isinstance(raw_relative_path, str) or not raw_relative_path.strip():
        return None, None, {
            "source": "route",
            "code": "target_relative_path_missing",
            "reason": "Chosen Cemu profile candidate did not include a relative path.",
        }

    raw_path = chosen_candidate.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        return raw_relative_path, None, {
            "source": "route",
            "code": "target_path_missing",
            "reason": "Chosen Cemu profile candidate did not include a bounded path.",
        }

    root = Path(drive_root).resolve()
    target_path = Path(raw_path).resolve()
    try:
        bounded_relative_path = target_path.relative_to(root).as_posix()
    except ValueError:
        return raw_relative_path, None, {
            "source": "route",
            "code": "target_path_outside_drive_root",
            "reason": "Chosen Cemu profile candidate resolved outside drive_root.",
        }

    if bounded_relative_path != raw_relative_path:
        return raw_relative_path, None, {
            "source": "route",
            "code": "target_path_relative_mismatch",
            "reason": "Chosen Cemu profile path did not match its relative path.",
        }

    if not target_path.is_file():
        return raw_relative_path, None, {
            "source": "route",
            "code": "target_file_missing",
            "reason": "Chosen Cemu profile target is not a readable file.",
        }

    try:
        return raw_relative_path, target_path.read_text(encoding="utf-8"), None
    except OSError as exc:
        return raw_relative_path, None, {
            "source": "route",
            "code": "target_read_error",
            "reason": f"Could not read Cemu profile target for proposed-config rendering: {type(exc).__name__}: {exc}",
        }


def _cemu_controller_profile_proposed_config_diff(
    *,
    current_profile_xml_text: str,
    proposed_xml_text: str,
    target_relative_path: str,
) -> Dict[str, Any]:
    diff_lines = list(
        difflib.unified_diff(
            current_profile_xml_text.splitlines(),
            proposed_xml_text.splitlines(),
            fromfile=f"a/{target_relative_path}",
            tofile=f"b/{target_relative_path}",
            lineterm="",
        )
    )
    return {
        "unified_diff": "\n".join(diff_lines),
        "unified_diff_lines": len(diff_lines),
    }


def _cemu_controller_profile_backup_list_body(
    payload: Mapping[str, Any],
) -> Dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise HTTPException(status_code=400, detail="JSON object body is required.")

    allowed_fields = {
        "config_kind",
        "include_pre_restore",
        "limit",
        "correlation_id",
    }
    for field_name, value in payload.items():
        if _cemu_body_value_contains_absolute_path(value):
            raise HTTPException(
                status_code=400,
                detail="Absolute filesystem paths are not accepted by this read route.",
            )
        if field_name not in allowed_fields:
            raise HTTPException(
                status_code=400,
                detail=f"{field_name} is not an allowed body field.",
            )

    config_kind = payload.get("config_kind")
    if config_kind is not None and not isinstance(config_kind, str):
        raise HTTPException(
            status_code=400,
            detail="config_kind must be a string or null.",
        )

    include_pre_restore = payload.get("include_pre_restore", True)
    if not isinstance(include_pre_restore, bool):
        raise HTTPException(
            status_code=400,
            detail="include_pre_restore must be a bool.",
        )

    limit = payload.get("limit", 100)
    if not isinstance(limit, int) or isinstance(limit, bool):
        raise HTTPException(status_code=400, detail="limit must be an int.")

    correlation_id = payload.get("correlation_id")
    if correlation_id is not None and not isinstance(correlation_id, str):
        raise HTTPException(status_code=400, detail="correlation_id must be a string.")

    return {
        "config_kind": config_kind,
        "include_pre_restore": include_pre_restore,
        "limit": limit,
    }


CEMU_PUBLIC_BACKUP_ROW_FIELDS = (
    "metadata_relative_path",
    "backup_relative_path",
    "original_relative_path",
    "config_kind",
    "created_at",
    "bytes_copied",
    "backup_exists",
    "backup_sha256_matches_metadata",
    "is_pre_restore_backup",
    "sha256_before",
    "restore_eligible",
)


def _cemu_public_backup_row(summary: Mapping[str, Any]) -> Dict[str, Any]:
    # Browser-facing backup rows intentionally exclude absolute/internal paths
    # at the route boundary; the backup service remains richer for backend use.
    return {
        field_name: summary.get(field_name)
        for field_name in CEMU_PUBLIC_BACKUP_ROW_FIELDS
    }


def _dolphin_preview_desired_bindings(payload: Mapping[str, Any]) -> Mapping[str, Mapping[str, Any]]:
    desired = payload.get("desired_bindings_by_section")
    if not isinstance(desired, Mapping):
        raise HTTPException(
            status_code=400,
            detail="desired_bindings_by_section is required.",
        )
    for section_name, section_bindings in desired.items():
        if not isinstance(section_name, str) or not isinstance(section_bindings, Mapping):
            raise HTTPException(
                status_code=400,
                detail="desired_bindings_by_section must map section names to key/value mappings.",
            )
    return desired


def _safe_dolphin_correlation_id(raw_value: Any) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", str(raw_value).strip()).strip("-._")
    return safe or uuid.uuid4().hex


def _dolphin_route_correlation_id(request: Request, payload: Mapping[str, Any]) -> str:
    raw = (
        payload.get("correlation_id")
        or request.headers.get("x-corr-id")
        or uuid.uuid4().hex
    )
    return _safe_dolphin_correlation_id(raw)


def _dolphin_apply_correlation_id(request: Request, payload: Mapping[str, Any]) -> str:
    body_value = payload.get("correlation_id")
    header_value = request.headers.get("x-corr-id")
    body_present = body_value not in (None, "")
    header_present = header_value not in (None, "")

    if body_present and header_present:
        body_correlation_id = _safe_dolphin_correlation_id(body_value)
        header_correlation_id = _safe_dolphin_correlation_id(header_value)
        if body_correlation_id != header_correlation_id:
            raise HTTPException(
                status_code=400,
                detail="correlation_id and x-corr-id do not match.",
            )
        return body_correlation_id

    if body_present:
        return _safe_dolphin_correlation_id(body_value)
    if header_present:
        return _safe_dolphin_correlation_id(header_value)

    raise HTTPException(
        status_code=403,
        detail="x-corr-id is required unless correlation_id is supplied.",
    )


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _canonical_json_hash(payload: Mapping[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return _sha256_text(canonical)


def _dolphin_preview_chosen_path(preview: Mapping[str, Any]) -> Optional[str]:
    if preview.get("chosen_path"):
        return str(preview["chosen_path"])
    if preview.get("chosen_relative_path"):
        return str(preview["chosen_relative_path"])
    source_file = preview.get("source_file")
    if isinstance(source_file, Mapping) and source_file.get("path"):
        return str(source_file["path"])
    return None


def _dolphin_preview_fingerprint(
    preview: Mapping[str, Any],
    desired_bindings_by_section: Mapping[str, Mapping[str, Any]],
) -> Dict[str, Any]:
    source_file = preview.get("source_file")
    proposal = preview.get("proposal")
    diff = preview.get("diff")

    target_hash = (
        source_file.get("content_sha256")
        if isinstance(source_file, Mapping)
        else None
    )
    proposed_text = (
        str(proposal.get("proposed_text") or "")
        if isinstance(proposal, Mapping)
        else ""
    )
    diff_text = str(diff.get("text") or "") if isinstance(diff, Mapping) else ""
    proposed_hash = _sha256_text(proposed_text)
    diff_hash = _sha256_text(diff_text)
    preview_hash = _canonical_json_hash(
        {
            "status": preview.get("status"),
            "chosen_path": _dolphin_preview_chosen_path(preview),
            "target_hash": target_hash,
            "proposed_hash": proposed_hash,
            "diff_hash": diff_hash,
            "desired_bindings_by_section": desired_bindings_by_section,
        }
    )

    return {
        "preview_hash": preview_hash,
        "target_hash": target_hash,
        "proposed_hash": proposed_hash,
        "diff_hash": diff_hash,
    }


def _dolphin_preview_route_response(
    *,
    preview: Mapping[str, Any],
    desired_bindings_by_section: Mapping[str, Mapping[str, Any]],
    correlation_id: str,
) -> Dict[str, Any]:
    fingerprint = _dolphin_preview_fingerprint(
        preview,
        desired_bindings_by_section,
    )

    return {
        "success": True,
        "route_status": "ok",
        "service_status": preview.get("status"),
        "correlation_id": correlation_id,
        "preview_hash": fingerprint["preview_hash"],
        "target_hash": fingerprint["target_hash"],
        "proposed_hash": fingerprint["proposed_hash"],
        "diff_hash": fingerprint["diff_hash"],
        "confirmation_phrase_for_apply": DOLPHIN_GCPADNEW_APPLY_CONFIRMATION,
        "preview": dict(preview),
        "warnings": list(preview.get("warnings") or []),
        "safety": {
            "route_gate": DOLPHIN_GCPADNEW_PREVIEW_GATE,
            "route_read_only": True,
            "writes_live_config": False,
            "creates_backup": False,
            "appends_log": False,
            "requires_diagnostic_mode": False,
            "requires_regular_chat": True,
            "requires_scope": "state",
            "expands_live_write_domain_ids": False,
        },
        "next_recommended_action": "review_diff_before_apply",
    }


def _dolphin_apply_request_fields(payload: Mapping[str, Any]) -> Dict[str, Any]:
    desired_bindings_by_section = _dolphin_preview_desired_bindings(payload)

    confirmation = payload.get("confirmation")
    if not isinstance(confirmation, str) or confirmation.strip() != DOLPHIN_GCPADNEW_APPLY_CONFIRMATION:
        raise HTTPException(
            status_code=403,
            detail="confirmation must exactly match APPLY DOLPHIN GCPADNEW.",
        )

    required_hash_fields = [
        "preview_hash",
        "expected_target_hash",
        "expected_proposed_hash",
        "expected_diff_hash",
    ]
    normalized_hashes: Dict[str, str] = {}
    for field_name in required_hash_fields:
        value = payload.get(field_name)
        if not isinstance(value, str) or not value.strip():
            raise HTTPException(status_code=400, detail=f"{field_name} is required.")
        normalized_hashes[field_name] = value.strip()

    return {
        "desired_bindings_by_section": desired_bindings_by_section,
        **normalized_hashes,
    }


def _dolphin_apply_operator_id(
    payload: Mapping[str, Any],
    device_id: str,
) -> str:
    operator_id = payload.get("operator_id")
    if operator_id not in (None, ""):
        return str(operator_id).strip()
    return device_id


def _dolphin_apply_fingerprint_conflict(
    *,
    supplied: Mapping[str, str],
    computed: Mapping[str, Any],
) -> Optional[Dict[str, Any]]:
    comparisons = {
        "preview_hash": (supplied["preview_hash"], computed["preview_hash"]),
        "target_hash": (supplied["expected_target_hash"], computed["target_hash"]),
        "proposed_hash": (supplied["expected_proposed_hash"], computed["proposed_hash"]),
        "diff_hash": (supplied["expected_diff_hash"], computed["diff_hash"]),
    }
    mismatches = [
        name
        for name, (supplied_value, computed_value) in comparisons.items()
        if supplied_value != computed_value
    ]
    if not mismatches:
        return None
    return {
        "supplied": {
            "preview_hash": supplied["preview_hash"],
            "target_hash": supplied["expected_target_hash"],
            "proposed_hash": supplied["expected_proposed_hash"],
            "diff_hash": supplied["expected_diff_hash"],
        },
        "computed": {
            "preview_hash": computed["preview_hash"],
            "target_hash": computed["target_hash"],
            "proposed_hash": computed["proposed_hash"],
            "diff_hash": computed["diff_hash"],
        },
        "mismatches": mismatches,
    }


def _dolphin_apply_route_safety(*, writes_live_config: bool) -> Dict[str, Any]:
    return {
        "route_gate": DOLPHIN_GCPADNEW_PREVIEW_GATE,
        "route_read_only": False,
        "writes_live_config": writes_live_config,
        "requires_diagnostic_mode": False,
        "requires_regular_chat": True,
        "requires_scope": "config",
        "requires_confirmation_phrase": True,
        "requires_preview_fingerprint": True,
        "expands_live_write_domain_ids": False,
    }


def _dolphin_apply_conflict_response(
    *,
    correlation_id: str,
    preview: Mapping[str, Any],
    fingerprint: Mapping[str, Any],
    conflict: Mapping[str, Any],
) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={
            "success": False,
            "route_status": "conflict",
            "service_status": preview.get("status"),
            "correlation_id": correlation_id,
            "preview_hash": fingerprint["preview_hash"],
            "target_hash": fingerprint["target_hash"],
            "proposed_hash": fingerprint["proposed_hash"],
            "diff_hash": fingerprint["diff_hash"],
            "apply": None,
            "rollback_available": False,
            "rollback_reference": None,
            "write_completed": False,
            "fingerprint": dict(conflict),
            "warnings": [
                {
                    "reason": (
                        "Dolphin apply rejected because the preview fingerprint "
                        "does not match the current recomputed preview."
                    )
                }
            ],
            "safety": _dolphin_apply_route_safety(writes_live_config=False),
            "next_recommended_action": "refresh_preview_before_apply",
        },
    )


def _dolphin_apply_route_status(service_status: str) -> str:
    if service_status in {"applied", "no_changes", "rejected"}:
        return service_status
    if service_status in APPLY_SERVICE_FAILURE_STATUSES:
        return "service_failed"
    return "service_failed"


def _dolphin_apply_http_status(service_status: str) -> int:
    if service_status == "rejected":
        return 422
    return 200


def _dolphin_apply_next_action(route_status: str, write_completed: bool) -> str:
    if route_status == "applied":
        return "review_apply_result_and_keep_rollback_reference"
    if route_status == "no_changes":
        return "no_dolphin_gcpadnew_changes_to_apply"
    if write_completed:
        return "review_apply_failure_and_keep_rollback_reference"
    return "review_apply_result"


def _dolphin_apply_route_response(
    *,
    apply_result: Mapping[str, Any],
    fingerprint: Mapping[str, Any],
    correlation_id: str,
) -> JSONResponse:
    service_status = str(apply_result.get("status") or "")
    route_status = _dolphin_apply_route_status(service_status)
    write_completed = bool(apply_result.get("write_completed"))
    rollback_reference = apply_result.get("rollback") if isinstance(apply_result.get("rollback"), Mapping) else None
    rollback_available = bool(rollback_reference and rollback_reference.get("available"))
    warnings = list(apply_result.get("warnings") or [])
    if write_completed and service_status != "applied":
        warnings.append(
            {
                "reason": (
                    "Live write completed but final status was not applied; "
                    "keep rollback reference."
                )
            }
        )

    return JSONResponse(
        status_code=_dolphin_apply_http_status(service_status),
        content={
            "success": route_status in {"applied", "no_changes"},
            "route_status": route_status,
            "service_status": service_status,
            "correlation_id": correlation_id,
            "preview_hash": fingerprint["preview_hash"],
            "target_hash": fingerprint["target_hash"],
            "proposed_hash": fingerprint["proposed_hash"],
            "diff_hash": fingerprint["diff_hash"],
            "apply": dict(apply_result),
            "rollback_available": rollback_available,
            "rollback_reference": dict(rollback_reference) if rollback_reference else None,
            "write_completed": write_completed,
            "warnings": warnings,
            "safety": _dolphin_apply_route_safety(writes_live_config=write_completed),
            "next_recommended_action": _dolphin_apply_next_action(
                route_status,
                write_completed,
            ),
        },
    )


def _required_non_empty_string(
    payload: Mapping[str, Any],
    field_name: str,
) -> str:
    value = payload.get(field_name)
    if not isinstance(value, str) or not value.strip():
        raise HTTPException(status_code=400, detail=f"{field_name} is required.")
    return value.strip()


def _dolphin_restore_payload(payload: Any) -> Mapping[str, Any]:
    if not isinstance(payload, Mapping):
        raise HTTPException(status_code=400, detail="JSON object body is required.")
    return payload


def _dolphin_restore_request_fields(payload: Mapping[str, Any]) -> Dict[str, str]:
    confirmation = payload.get("confirmation")
    if (
        not isinstance(confirmation, str)
        or confirmation.strip() != DOLPHIN_GCPADNEW_RESTORE_CONFIRMATION
    ):
        raise HTTPException(
            status_code=403,
            detail="confirmation must exactly match RESTORE DOLPHIN GCPADNEW.",
        )

    return {
        "target_path": _required_non_empty_string(payload, "target_path"),
        "backup_path": _required_non_empty_string(payload, "backup_path"),
        "backup_metadata_path": _required_non_empty_string(
            payload,
            "backup_metadata_path",
        ),
    }


def _dolphin_restore_route_safety(*, writes_live_config: bool) -> Dict[str, Any]:
    return {
        "route_gate": DOLPHIN_GCPADNEW_PREVIEW_GATE,
        "route_read_only": False,
        "writes_live_config": writes_live_config,
        "requires_diagnostic_mode": False,
        "requires_regular_chat": True,
        "requires_scope": "config",
        "requires_confirmation_phrase": True,
        "requires_backup_metadata_path": True,
        "uses_restore_helper": "dolphin_controller_config_restore_v1",
        "expands_live_write_domain_ids": False,
    }


def _dolphin_restore_route_status(service_status: str) -> str:
    if service_status in {"restored", "rejected", "backup_missing", "metadata_mismatch"}:
        return service_status
    if service_status in RESTORE_SERVICE_FAILURE_STATUSES:
        return "service_failed"
    return "service_failed"


def _dolphin_restore_http_status(service_status: str) -> int:
    if service_status == "backup_missing":
        return 404
    if service_status in {"rejected", "metadata_mismatch"}:
        return 422
    return 200


def _dolphin_restore_next_action(route_status: str, write_completed: bool) -> str:
    if route_status == "restored":
        return "review_restore_result_and_keep_pre_restore_rollback_reference"
    if write_completed:
        return "review_restore_failure_and_keep_pre_restore_rollback_reference"
    return "review_restore_result"


def _dolphin_restore_route_response(
    *,
    restore_result: Mapping[str, Any],
    correlation_id: str,
) -> JSONResponse:
    service_status = str(restore_result.get("status") or "")
    route_status = _dolphin_restore_route_status(service_status)
    write_completed = bool(restore_result.get("write_completed"))
    rollback_reference = restore_result.get("rollback") if isinstance(restore_result.get("rollback"), Mapping) else None
    rollback_available = bool(rollback_reference and rollback_reference.get("available"))
    warnings = list(restore_result.get("warnings") or [])
    if write_completed and service_status != "restored":
        warnings.append(
            {
                "reason": (
                    "Live restore write completed but final status was not restored; "
                    "keep rollback reference."
                )
            }
        )

    return JSONResponse(
        status_code=_dolphin_restore_http_status(service_status),
        content={
            "success": route_status == "restored",
            "route_status": route_status,
            "service_status": service_status,
            "correlation_id": correlation_id,
            "restore": dict(restore_result),
            "rollback_available": rollback_available,
            "rollback_reference": dict(rollback_reference) if rollback_reference else None,
            "write_completed": write_completed,
            "pre_restore_backup_path": restore_result.get("pre_restore_backup_path"),
            "pre_restore_backup_metadata_path": restore_result.get(
                "pre_restore_backup_metadata_path"
            ),
            "warnings": warnings,
            "safety": _dolphin_restore_route_safety(
                writes_live_config=write_completed,
            ),
            "next_recommended_action": _dolphin_restore_next_action(
                route_status,
                write_completed,
            ),
        },
    )


def _pcsx2_route_correlation_id(request: Request, payload: Mapping[str, Any]) -> str:
    supplied = (
        request.headers.get("x-corr-id")
        or payload.get("correlation_id")
        or payload.get("request_id")
        or ""
    )
    text = str(supplied).strip()
    if text:
        return text[:96]
    return f"pcsx2-keyboard-{uuid.uuid4().hex[:12]}"


def _pcsx2_preview_route_response(
    *,
    preview: Mapping[str, Any],
    correlation_id: str,
) -> Dict[str, Any]:
    fingerprints = preview.get("fingerprints") if isinstance(preview.get("fingerprints"), Mapping) else {}
    service_status = str(preview.get("status") or "")
    route_status = "ok" if service_status in {"proposed", "no_changes"} else service_status or "failed"
    return {
        "success": route_status == "ok",
        "route_status": route_status,
        "service_status": service_status,
        "correlation_id": correlation_id,
        "preview_hash": fingerprints.get("preview_hash"),
        "target_hash": fingerprints.get("target_hash"),
        "proposed_hash": fingerprints.get("proposed_hash"),
        "diff_hash": fingerprints.get("diff_hash"),
        "confirmation_phrase_for_apply": pcsx2_config.PCSX2_APPLY_CONFIRMATION,
        "confirmation_phrase_for_restore": pcsx2_config.PCSX2_RESTORE_CONFIRMATION,
        "target_relative_path": preview.get("target_relative_path"),
        "preview": dict(preview),
        "warnings": list(preview.get("warnings") or []),
        "safety": {
            "route_gate": PCSX2_KEYBOARD_ROUTE_GATE,
            "route_read_only": True,
            "writes_live_config": False,
            "creates_backup": False,
            "appends_log": False,
            "requires_diagnostic_mode": False,
            "requires_regular_chat": True,
            "requires_scope": "state",
            "uses_generic_writer": False,
            "uses_generic_cascade": False,
        },
        "next_recommended_action": (
            "close_pcsx2_before_apply_or_restore"
            if (preview.get("process") or {}).get("pcsx2_running")
            else "review_diff_before_apply"
        ),
    }


def _pcsx2_apply_request_fields(payload: Mapping[str, Any]) -> Dict[str, str]:
    confirmation = payload.get("confirmation")
    if not isinstance(confirmation, str) or confirmation.strip() != pcsx2_config.PCSX2_APPLY_CONFIRMATION:
        raise HTTPException(
            status_code=403,
            detail="confirmation must exactly match APPLY PCSX2 KEYBOARD.",
        )

    fields: Dict[str, str] = {}
    for field_name in (
        "preview_hash",
        "expected_target_hash",
        "expected_proposed_hash",
        "expected_diff_hash",
    ):
        value = payload.get(field_name)
        if not isinstance(value, str) or not value.strip():
            raise HTTPException(status_code=400, detail=f"{field_name} is required.")
        fields[field_name] = value.strip()
    return fields


def _pcsx2_restore_request_fields(payload: Mapping[str, Any]) -> Dict[str, Optional[str]]:
    confirmation = payload.get("confirmation")
    if not isinstance(confirmation, str) or confirmation.strip() != pcsx2_config.PCSX2_RESTORE_CONFIRMATION:
        raise HTTPException(
            status_code=403,
            detail="confirmation must exactly match RESTORE PCSX2 KEYBOARD.",
        )
    metadata_path = payload.get("backup_metadata_path")
    if not isinstance(metadata_path, str) or not metadata_path.strip():
        raise HTTPException(status_code=400, detail="backup_metadata_path is required.")
    backup_path = payload.get("backup_path")
    target_path = payload.get("target_path")
    return {
        "backup_metadata_path": metadata_path.strip(),
        "backup_path": backup_path.strip() if isinstance(backup_path, str) and backup_path.strip() else None,
        "target_path": target_path.strip() if isinstance(target_path, str) and target_path.strip() else None,
    }


def _pcsx2_apply_http_status(status: str) -> int:
    if status == "blocked_process_running":
        return 423
    if status == "fingerprint_mismatch":
        return 409
    if status in {"rejected", "backup_failed", "write_failed"}:
        return 422
    return 200


def _pcsx2_restore_http_status(status: str) -> int:
    if status == "blocked_process_running":
        return 423
    if status == "backup_missing":
        return 404
    if status in {"rejected", "metadata_mismatch", "pre_restore_backup_failed", "write_failed"}:
        return 422
    return 200


def _pcsx2_apply_route_response(
    *,
    apply_result: Mapping[str, Any],
    correlation_id: str,
) -> JSONResponse:
    service_status = str(apply_result.get("status") or "")
    route_status = (
        "conflict" if service_status == "fingerprint_mismatch" else service_status or "failed"
    )
    write_completed = bool(apply_result.get("write_completed"))
    return JSONResponse(
        status_code=_pcsx2_apply_http_status(service_status),
        content={
            "success": service_status in {"applied", "no_changes"},
            "route_status": route_status,
            "service_status": service_status,
            "correlation_id": correlation_id,
            "apply": dict(apply_result),
            "rollback_available": bool((apply_result.get("rollback") or {}).get("available")),
            "rollback_reference": apply_result.get("rollback"),
            "write_completed": write_completed,
            "target_relative_path": apply_result.get("target_relative_path"),
            "backup": apply_result.get("backup"),
            "validation": apply_result.get("validation"),
            "warnings": list(apply_result.get("warnings") or []),
            "safety": {
                "route_gate": PCSX2_KEYBOARD_ROUTE_GATE,
                "route_read_only": False,
                "writes_live_config": write_completed,
                "requires_diagnostic_mode": False,
                "requires_regular_chat": True,
                "requires_scope": "config",
                "requires_confirmation_phrase": True,
                "requires_preview_fingerprint": True,
                "requires_pcsx2_closed": True,
                "uses_generic_writer": False,
                "uses_generic_cascade": False,
            },
            "next_recommended_action": (
                "close_pcsx2_before_apply_or_restore"
                if service_status == "blocked_process_running"
                else "review_apply_result"
            ),
        },
    )


def _pcsx2_restore_route_response(
    *,
    restore_result: Mapping[str, Any],
    correlation_id: str,
) -> JSONResponse:
    service_status = str(restore_result.get("status") or "")
    write_completed = bool(restore_result.get("write_completed"))
    return JSONResponse(
        status_code=_pcsx2_restore_http_status(service_status),
        content={
            "success": service_status == "restored",
            "route_status": service_status or "failed",
            "service_status": service_status,
            "correlation_id": correlation_id,
            "restore": dict(restore_result),
            "rollback_available": bool((restore_result.get("rollback") or {}).get("available")),
            "rollback_reference": restore_result.get("rollback"),
            "write_completed": write_completed,
            "target_relative_path": restore_result.get("target_relative_path"),
            "backup_path": restore_result.get("backup_path"),
            "backup_metadata_path": restore_result.get("backup_metadata_path"),
            "pre_restore_backup": restore_result.get("pre_restore_backup"),
            "validation": restore_result.get("validation"),
            "warnings": list(restore_result.get("warnings") or []),
            "safety": {
                "route_gate": PCSX2_KEYBOARD_ROUTE_GATE,
                "route_read_only": False,
                "writes_live_config": write_completed,
                "requires_diagnostic_mode": False,
                "requires_regular_chat": True,
                "requires_scope": "config",
                "requires_confirmation_phrase": True,
                "requires_backup_metadata_path": True,
                "requires_pcsx2_closed": True,
                "uses_generic_writer": False,
                "uses_generic_cascade": False,
            },
            "next_recommended_action": (
                "close_pcsx2_before_apply_or_restore"
                if service_status == "blocked_process_running"
                else "review_restore_result"
            ),
        },
    )


def _normalized_controller_hex(value: Any) -> str:
    """Normalize a VID or PID value to lowercase 0x0000 form."""
    token = str(value or "").strip().lower()
    if not token:
        return ""
    token = token.replace("0x", "")
    if re.fullmatch(r"[0-9a-f]{1,4}", token):
        return f"0x{int(token, 16):04x}"
    return ""


def _controller_vid_pid_key(device: Mapping[str, Any]) -> Optional[str]:
    """Return a stable VID/PID key for controller deduplication."""
    vid = _normalized_controller_hex(device.get("vid"))
    pid = _normalized_controller_hex(device.get("pid"))
    if vid and pid:
        return f"{vid}:{pid}"

    vid_pid = str(device.get("vid_pid") or "").strip().lower()
    if ":" not in vid_pid:
        return None
    raw_vid, raw_pid = vid_pid.split(":", 1)
    vid = _normalized_controller_hex(raw_vid)
    pid = _normalized_controller_hex(raw_pid)
    if vid and pid:
        return f"{vid}:{pid}"
    return None


def _looks_like_led_controller(device: Mapping[str, Any]) -> bool:
    """Return True when scanner metadata identifies LEDBlinky/LED-Wiz hardware."""
    role = str(device.get("suggested_role") or device.get("role") or device.get("type") or "").lower()
    domain = str(device.get("controller_domain") or "").lower()
    device_class = str(device.get("device_class") or "").lower()
    if role == "led_controller" or domain == "led_blinky" or device_class == "led_controller":
        return True

    vid_pid_key = _controller_vid_pid_key(device)
    if vid_pid_key:
        vid, pid = vid_pid_key.split(":", 1)
        if vid == "0xfafa" and pid in {f"0x{value:04x}" for value in range(0x00F0, 0x00F8)}:
            return True

    text = " ".join(
        str(device.get(key) or "")
        for key in ("product", "name", "manufacturer", "vendor", "interface")
    ).lower()
    return "led-wiz" in text or "ledwiz" in text


def _looks_like_arcade_encoder(device: Mapping[str, Any]) -> bool:
    """Return True when scanner metadata identifies an arcade encoder board."""
    if _looks_like_led_controller(device):
        return False
    hint = device.get("hint")
    if isinstance(hint, Mapping):
        return True
    role = str(device.get("suggested_role") or device.get("role") or device.get("type") or "").lower()
    text = " ".join(
        str(device.get(key) or "")
        for key in (
            "product",
            "name",
            "manufacturer",
            "vendor",
            "interface",
            "device_class",
        )
    ).lower()
    return role == "arcade_encoder" or any(
        marker in text
        for marker in (
            "arcade encoder",
            "arcade_encoder",
            "keyboard_encoder",
            "pactotech",
            "pacto",
            "paxco",
            "ipac",
            "i-pac",
            "ultimarc",
            "xin-mo",
            "xinmo",
            "zero delay",
            "brook",
            "encoder board",
        )
    )


def _looks_like_console_gamepad(device: Mapping[str, Any]) -> bool:
    """Return True when scanner metadata identifies a console-style gamepad."""
    if _looks_like_led_controller(device):
        return False
    role = str(device.get("suggested_role") or device.get("role") or device.get("type") or "").lower()
    text = " ".join(
        str(device.get(key) or "")
        for key in ("product", "name", "manufacturer", "vendor", "interface")
    ).lower()
    return (
        "gamepad" in role
        or bool(device.get("xinput"))
        or any(
            marker in text
            for marker in (
                "gamepad",
                "xinput",
                "xbox",
                "dualshock",
                "dualsense",
                "playstation controller",
                "8bitdo",
                "switch pro",
            )
        )
    )


def _normalize_unified_controller(
    device: Mapping[str, Any],
    device_class: str,
) -> Dict[str, Any]:
    """Return a unified controller row without discarding source metadata."""
    normalized = dict(device)
    hint = normalized.get("hint") if isinstance(normalized.get("hint"), Mapping) else {}
    normalized["device_class"] = device_class
    normalized["name"] = (
        normalized.get("name")
        or hint.get("product_name")
        or normalized.get("product")
        or "Unknown USB Device"
    )
    normalized["manufacturer"] = (
        normalized.get("manufacturer")
        or normalized.get("vendor")
        or hint.get("vendor")
        or "Unknown"
    )
    if "button_count" not in normalized and "num_buttons" in normalized:
        normalized["button_count"] = normalized.get("num_buttons")
    vid_pid_key = _controller_vid_pid_key(normalized)
    if vid_pid_key:
        vid, pid = vid_pid_key.split(":", 1)
        normalized["vid"] = vid
        normalized["pid"] = pid
        normalized["vid_pid"] = f"{vid.replace('0x', '')}:{pid.replace('0x', '')}"
    if device_class == "led_controller":
        normalized["suggested_role"] = "led_controller"
        normalized["controller_domain"] = "led_blinky"
        normalized["selectable_by_wizard"] = False
    elif device_class in {"arcade_encoder", "cabinet_encoder"}:
        if (
            str(normalized.get("source") or "").lower()
            == "encoder_detector_pnp_topology"
            and normalized.get("product")
        ):
            normalized["name"] = normalized["product"]
        normalized["suggested_role"] = "arcade_encoder"
        normalized["controller_domain"] = "controller_chuck"
        normalized["selectable_by_wizard"] = False
    elif device_class == "console_gamepad":
        normalized.setdefault("controller_domain", "controller_wizard")
        normalized.setdefault("selectable_by_wizard", True)
    return normalized


def _classify_scanned_controller(device: Mapping[str, Any]) -> str:
    """Classify scanner output for the unified controller endpoint."""
    if _looks_like_led_controller(device):
        return "led_controller"
    if _looks_like_arcade_encoder(device):
        return "arcade_encoder"
    if _looks_like_console_gamepad(device):
        return "console_gamepad"
    return "unknown"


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

    is_gamepad = _looks_like_console_gamepad(normalized)
    if is_gamepad:
        normalized.setdefault("device_class", "console_gamepad")
        normalized.setdefault("suggested_role", "gamepad")
        normalized.setdefault("controller_domain", "controller_wizard")
        normalized.setdefault("selectable_by_wizard", True)
    return normalized


@router.post("/setup/preview")
async def setup_preview(request: Request, payload: SetupPreviewRequest = Body(...)):
    """Stage a server-owned setup preview without changing preferences or emulators."""

    _require_setup_route_gate(request, scope="state")
    try:
        preview_kwargs = {
            "user_profile_id": payload.user_profile_id,
            "players": [player.model_dump(mode="python") for player in payload.players],
        }
        if payload.target_domain is not None:
            preview_kwargs["target_domain"] = payload.target_domain
        return _setup_transaction_service(request).preview_api(**preview_kwargs)
    except SetupTransactionError as exc:
        return _setup_transaction_error_response(exc)


@router.post("/setup/configure-all")
async def setup_configure_all(
    request: Request,
    payload: SetupConfigureAllRequest = Body(...),
):
    """Discover, configure and verify every installed Wizard target in one action."""

    _require_setup_route_gate(
        request,
        scope="config",
        mutation_action="console_wizard.setup_configure_all",
    )
    try:
        service = _setup_transaction_service(request)
        return await run_in_threadpool(
            service.configure_all_api,
            user_profile_id=payload.user_profile_id,
            idempotency_key=payload.idempotency_key,
        )
    except SetupTransactionError as exc:
        return _configure_all_transaction_error_response(exc)


@router.post("/setup/apply")
async def setup_apply(request: Request, payload: SetupApplyRequest = Body(...)):
    """Apply only the exact, reviewed and freshly revalidated setup preview."""

    _require_setup_route_gate(
        request,
        scope="config",
        mutation_action="console_wizard.setup_apply",
    )
    try:
        return _setup_transaction_service(request).apply_api(
            preview_id=payload.preview_id,
            preview_digest=payload.preview_digest,
            idempotency_key=payload.idempotency_key,
            confirmation=payload.confirmation,
        )
    except SetupTransactionError as exc:
        return _setup_transaction_error_response(exc)


@router.post("/setup/revert")
async def setup_revert(request: Request, payload: SetupRevertRequest = Body(...)):
    """Undo the latest eligible setup receipt and restore exact prior bytes."""

    _require_setup_route_gate(
        request,
        scope="config",
        mutation_action="console_wizard.setup_revert",
    )
    try:
        return _setup_transaction_service(request).undo(receipt_id=payload.receipt_id)
    except SetupTransactionError as exc:
        return _setup_transaction_error_response(exc)


@router.get("/setup/status")
async def setup_status(request: Request):
    """Report whether setup mutations are ready or recovery is required."""

    _require_setup_route_gate(request, scope="state")
    try:
        return _setup_transaction_service(request).status()
    except SetupTransactionError as exc:
        return _setup_transaction_error_response(exc)


@router.post("/setup/recover")
async def setup_recover(
    request: Request,
    _payload: SetupRecoverRequest = Body(default_factory=SetupRecoverRequest),
):
    """Finish or exactly unwind the durable transaction journal."""

    _require_setup_route_gate(
        request,
        scope="config",
        mutation_action="console_wizard.setup_recover",
    )
    try:
        return _setup_transaction_service(request).recover()
    except SetupTransactionError as exc:
        return _setup_transaction_error_response(exc)


@router.get("/emulators")
async def list_emulators(request: Request):
    """Return the discovered console emulator inventory (CW-01)."""
    require_scope(request, "state")
    manager = _manager(request)
    return {"emulators": manager.list_emulators()}


@router.post("/generate-configs")
async def generate_configs(
    request: Request,
    payload: GenerateConfigsRequest = Body(default_factory=GenerateConfigsRequest),
):
    """Generate current Console Wizard configs for each emulator (CW-03)."""
    require_scope(request, "config" if not payload.dry_run else "state")
    if not payload.dry_run:
        reject_voice_write(request, "console_wizard.generate_configs")
    manager = _manager(request)
    device_id = request.headers.get("x-device-id")
    if not payload.dry_run:
        if not payload.confirmed or not payload.preview_fingerprint:
            raise HTTPException(status_code=409, detail="A reviewed preview fingerprint and explicit confirmation are required.")
        current_preview = manager.generate_configs(
            payload.emulators,
            dry_run=True,
            log_action="generate_configs",
            device_id=device_id,
        )
        current_fingerprint = manager.preview_fingerprint(context="configs", results=current_preview)
        if current_fingerprint != payload.preview_fingerprint:
            raise HTTPException(status_code=409, detail="Config preview is stale. Refresh preview before applying.")
    results = manager.generate_configs(
        payload.emulators, dry_run=payload.dry_run, log_action="generate_configs", device_id=device_id
    )
    response = {
        "dry_run": payload.dry_run,
        "results": results,
        **MAPPING_SOURCE_METADATA,
    }
    if payload.dry_run:
        response["preview_fingerprint"] = manager.preview_fingerprint(context="configs", results=results)
    return response


@router.post("/set-defaults")
async def set_defaults(
    request: Request,
    payload: SetDefaultsRequest = Body(default_factory=SetDefaultsRequest),
):
    """Snapshot the current configs into defaults (CW-04)."""
    require_scope(request, "config")
    reject_voice_write(request, "console_wizard.set_defaults")
    if not payload.confirmed:
        raise HTTPException(status_code=409, detail="Explicit confirmation is required before replacing Wizard defaults.")
    manager = _manager(request)
    results = manager.snapshot_defaults(payload.emulators)
    return {"results": results}


@router.get("/health")
async def health(request: Request):
    """Compare defaults vs current configs and return per-emulator status (CW-05)."""
    require_scope(request, "state")
    manager = _manager(request)
    return {"status": manager.health()}


def _stable_controller_identity(device: Mapping[str, Any]) -> str:
    for key in ("device_id", "instance_id", "path", "guid", "xinput_index", "joystick_index"):
        value = str(device.get(key) or "").strip().lower()
        if value:
            return f"{key}:{value}"
    vid_pid = _controller_vid_pid_key(device) or "unknown"
    name = str(device.get("name") or device.get("product") or "").strip().lower()
    manufacturer = str(device.get("manufacturer") or device.get("vendor") or "").strip().lower()
    return f"fallback:{vid_pid}:{manufacturer}:{name}"


def _controller_name_key(device: Mapping[str, Any]) -> str:
    return str(device.get("name") or device.get("product") or "").strip().lower()


def _collapse_scanner_shadows(devices: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Prefer canonical encoder topology rows over their lower-level shadows."""
    authoritative_encoder_vid_pids = {
        key
        for device in devices
        if device.get("device_class") in {"arcade_encoder", "cabinet_encoder"}
        and str(device.get("source") or "").lower() == "encoder_detector_pnp_topology"
        and (key := _controller_vid_pid_key(device))
    }
    has_authoritative_xinput_encoder = any(
        key == "0x045e:0x028e" for key in authoritative_encoder_vid_pids
    )

    collapsed: List[Dict[str, Any]] = []
    for device in devices:
        device_class = str(device.get("device_class") or "")
        if device_class == "unknown":
            continue
        if device_class in {"arcade_encoder", "cabinet_encoder"}:
            source = str(device.get("source") or "").lower()
            vid_pid = _controller_vid_pid_key(device)
            if (
                source != "encoder_detector_pnp_topology"
                and vid_pid in authoritative_encoder_vid_pids
            ):
                continue
            device_id = str(device.get("device_id") or "").upper()
            if (
                has_authoritative_xinput_encoder
                and device_id.startswith("XINPUT\\")
                and "xbox" in _controller_name_key(device)
            ):
                continue
        collapsed.append(device)
    return collapsed


@router.get("/controllers/all")
async def detect_all_controllers(request: Request) -> Dict[str, Any]:
    """Return one truthful controller topology for Wizard and adjacent owners."""
    require_scope(request, "state")

    unified_devices: List[Dict[str, Any]] = []
    hints: List[str] = []
    errors: List[Dict[str, str]] = []
    seen_identities: set[str] = set()
    scanner_gamepad_vid_pids: set[str] = set()
    scanner_gamepad_names: set[str] = set()

    try:
        scanned_devices: List[Dict[str, Any]] = []
        for raw_device in scan_devices():
            enriched = enrich_with_hints(dict(raw_device))
            device_class = _classify_scanned_controller(enriched)
            scanned_devices.append(_normalize_unified_controller(enriched, device_class))
        for normalized in _collapse_scanner_shadows(scanned_devices):
            device_class = str(normalized.get("device_class") or "")
            identity = _stable_controller_identity(normalized)
            if identity in seen_identities:
                continue
            seen_identities.add(identity)
            unified_devices.append(normalized)
            if device_class == "console_gamepad":
                vid_pid = _controller_vid_pid_key(normalized)
                if vid_pid:
                    scanner_gamepad_vid_pids.add(vid_pid)
                name = _controller_name_key(normalized)
                if name:
                    scanner_gamepad_names.add(name)
    except Exception as exc:
        logger.warning("encoder_scan_failed", error=str(exc))
        errors.append({"source": "device_scanner", "error": str(exc)})

    try:
        gamepads = detect_controllers(use_cache=True)
        for gamepad in gamepads:
            normalized = _normalize_unified_controller(gamepad, "console_gamepad")
            vid_pid = _controller_vid_pid_key(normalized)
            # The shared scanner carries XInput slot/topology ownership. Prefer it
            # whenever it already reported this controller family.
            if (
                (vid_pid and vid_pid in scanner_gamepad_vid_pids)
                or _controller_name_key(normalized) in scanner_gamepad_names
            ):
                continue
            identity = _stable_controller_identity(normalized)
            if identity in seen_identities:
                continue
            seen_identities.add(identity)
            unified_devices.append(normalized)
        if gamepads:
            hints.append(f"Found {len(gamepads)} console gamepad profile match(es).")
    except GamepadDetectionError as exc:
        logger.warning("gamepad_detection_failed", error=str(exc))
        errors.append({"source": "gamepad_detector", "error": str(exc)})
    except Exception as exc:
        logger.warning("gamepad_detection_unexpected", error=str(exc))
        errors.append({"source": "gamepad_detector", "error": str(exc)})

    ownership_priority = {
        "controller_wizard": 0,
        "controller_chuck": 1,
        "led_blinky": 2,
    }
    unified_devices.sort(
        key=lambda device: ownership_priority.get(
            str(device.get("controller_domain") or ""),
            3,
        )
    )

    encoder_count = sum(
        1 for device in unified_devices
        if device.get("device_class") in {"arcade_encoder", "cabinet_encoder"}
    )
    if encoder_count:
        hints.append(f"Found {encoder_count} Chuck-owned cabinet encoder node(s).")
    if not unified_devices:
        hints.append("No controllers or encoder boards detected. Check USB connections.")

    return {
        "controllers": unified_devices,
        "count": len(unified_devices),
        "hints": hints,
        "errors": errors,
    }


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


def _controller_presence_route_response(result: Mapping[str, Any]):
    if result.get("status") != "blocked":
        return dict(result)
    status_code = 404 if result.get("code") == "capture_not_found" else 409
    return JSONResponse(status_code=status_code, content=dict(result))


@router.get("/devices/presence")
async def controller_presence_status(request: Request):
    """Report attached transports, awake endpoints, and proven identities."""

    _require_setup_route_gate(request, scope="state")
    try:
        return get_controller_presence_status()
    except Exception as exc:
        logger.warning("controller_presence_status_failed", error=str(exc))
        return JSONResponse(
            status_code=503,
            content={
                "status": "blocked",
                "code": "device_scan_failed",
                "reason": "The current controller topology could not be scanned.",
            },
        )


@router.post("/devices/presence-capture/start")
async def controller_presence_capture_start(
    request: Request,
    payload: ControllerPresenceCaptureStartRequest = Body(
        default_factory=ControllerPresenceCaptureStartRequest
    ),
):
    """Start a session-only P1/P2 controlled wake capture."""

    _require_setup_route_gate(
        request,
        scope="config",
        mutation_action="console_wizard.controller_presence_capture",
    )
    return _controller_presence_route_response(
        start_controller_presence_capture(players=payload.players)
    )


@router.post("/devices/presence-capture/observe")
async def controller_presence_capture_observe(
    request: Request,
    payload: ControllerPresenceCaptureObserveRequest = Body(...),
):
    """Advance capture only after an exact single-endpoint wake delta."""

    _require_setup_route_gate(
        request,
        scope="config",
        mutation_action="console_wizard.controller_presence_capture",
    )
    return _controller_presence_route_response(
        observe_controller_presence_capture(
            capture_id=payload.capture_id,
            player=payload.player,
        )
    )


@router.post("/devices/presence-capture/reset")
async def controller_presence_capture_reset(
    request: Request,
    payload: ControllerPresenceCaptureResetRequest = Body(...),
):
    """Clear only the volatile identity capture and its session proofs."""

    _require_setup_route_gate(
        request,
        scope="config",
        mutation_action="console_wizard.controller_presence_capture",
    )
    return _controller_presence_route_response(reset_controller_presence_capture())


@router.post("/auto-configure-all")
async def auto_configure_all():
    """Retire the non-atomic batch door without exposing implementation details."""

    return JSONResponse(
        status_code=409,
        content={
            "status": "blocked",
            "code": "legacy_batch_disabled",
            "message": "Use Configure All Wizard Targets instead.",
        },
    )


class EncoderDeclarationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    board_model: str = Field(min_length=1, max_length=64)


@router.get("/encoder-declaration")
async def get_cabinet_encoder_declaration(request: Request):
    """Read the one-time cabinet encoder declaration (Pacto Tech 2P/4P)."""

    require_scope(request, "state")
    declaration = encoder_declaration_store.load_encoder_declaration(
        _drive_root(request)
    )
    return {"declared": declaration is not None, "declaration": declaration}


@router.post("/encoder-declaration")
async def declare_cabinet_encoder(
    request: Request,
    payload: EncoderDeclarationRequest = Body(...),
):
    """Declare the cabinet once as a Pacto Tech 2P or 4P board, fail-closed.

    The declaration is the Wizard's cabinet-exclude contract: the confirmed
    Chuck topology must own exactly the declared always-connected endpoints.
    A declaration that contradicts the observed topology is reverted before
    this returns, so a wrong declaration can never persist.
    """

    _require_setup_route_gate(
        request,
        scope="config",
        mutation_action="console_wizard.encoder_declaration",
    )
    drive_root = _drive_root(request)
    board_model = encoder_declaration_store.normalize_board_model(payload.board_model)
    if board_model is None:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "unsupported_board_model",
                "message": "board_model must be pacto_2000t or pacto_4000t.",
            },
        )
    existing = encoder_declaration_store.load_encoder_declaration(drive_root)
    if existing is not None:
        if existing.get("board_model") == board_model:
            return {"status": "unchanged", "declaration": existing}
        raise HTTPException(
            status_code=409,
            detail={
                "code": "already_declared",
                "message": (
                    "This cabinet is already declared. Clear the declaration "
                    "only after a hardware change, then declare again."
                ),
                "declaration": existing,
            },
        )
    saved = encoder_declaration_store.save_encoder_declaration(
        drive_root,
        board_model=board_model,
    )
    roster = scan_devices_with_automatic_roster().get("automatic_roster") or {}
    if roster.get("code") == "cabinet_topology_unverified":
        # Never let a wrong declaration persist: revert before reporting.
        encoder_declaration_store.clear_encoder_declaration(drive_root)
        raise HTTPException(
            status_code=409,
            detail={
                "code": "cabinet_topology_unverified",
                "message": (
                    "The declared board does not match the confirmed cabinet "
                    "topology. Nothing was declared."
                ),
                "declared_cabinet_endpoints": roster.get(
                    "declared_cabinet_endpoints"
                ),
                "observed_cabinet_endpoints": roster.get(
                    "observed_cabinet_endpoints"
                ),
            },
        )
    return {
        "status": "declared",
        "declaration": saved,
        "roster_status": roster.get("status"),
        "roster_code": roster.get("code"),
    }


@router.delete("/encoder-declaration")
async def clear_cabinet_encoder_declaration(request: Request):
    """Relearn door: clear the declaration only after a cabinet hardware change."""

    _require_setup_route_gate(
        request,
        scope="config",
        mutation_action="console_wizard.encoder_declaration",
    )
    cleared = encoder_declaration_store.clear_encoder_declaration(
        _drive_root(request)
    )
    return {"status": "cleared" if cleared else "not_declared"}



@router.get("/cabinet-context")
async def cabinet_context(request: Request):
    """Return read-only Controller Wizard cabinet situational context."""
    require_scope(request, "state")
    manager = _manager(request)
    return manager.get_cabinet_context(device_id=request.headers.get("x-device-id"))


@router.get("/controller-config-preview/{emulator}")
async def controller_config_preview(emulator: str, request: Request):
    """Return a read-only controller-config preview for a known Wizard domain."""
    require_scope(request, "state")
    _require_wiz_chat_action_mode(request, action="preview")
    manager = _manager(request)
    result = manager.get_controller_config_preview(emulator)
    if result.get("status") == "ready" and result.get("path"):
        target = _generic_config_path(_drive_root(request), result.get("path"))
        result["preview_id"] = _issue_generic_preview_token(emulator=emulator, target=target)
        result["preview_expires_in_seconds"] = _GENERIC_PREVIEW_TTL_SECONDS
    return result


class WizardApplyRequest(BaseModel):
    """Request body for the controller-config-apply route."""
    patch: Dict[str, str] = Field(..., min_length=1)
    preview_id: str = Field(..., min_length=1)
    confirmed: bool = False


class WizardRestoreRequest(BaseModel):
    """Request body for the controller-config-restore route."""
    preview_id: str = Field(..., min_length=1)
    confirmed: bool = False


@router.post("/controller-config-apply/{emulator}")
async def controller_config_apply(emulator: str, request: Request, payload: WizardApplyRequest = Body(...)):
    """Apply a targeted key/value patch to a Wizard-owned emulator config.

    Scope: config (not state).
    Safety: backup created before write, post-write validation, auto-rollback on failure.
    """
    require_scope(request, "config")
    reject_voice_write(request, "console_wizard.controller_config_apply")
    _require_wiz_chat_action_mode(request, action="apply")
    if not payload.confirmed:
        raise HTTPException(status_code=400, detail="Explicit confirmation is required before applying a config.")
    from ..services.wizard_config_writer import apply_wizard_config_patch
    drive_root = _drive_root(request)
    _consume_generic_preview_token(token=payload.preview_id, emulator=emulator, drive_root=drive_root)
    manifest = getattr(request.app.state, "manifest", {}) or {}
    result = apply_wizard_config_patch(drive_root, emulator, payload.patch, manifest=manifest)
    if result.get("status") == "applied" and result.get("path"):
        target = _generic_config_path(drive_root, result.get("path"))
        result["restore_preview_id"] = _issue_generic_preview_token(emulator=emulator, target=target)
        result["restore_preview_expires_in_seconds"] = _GENERIC_PREVIEW_TTL_SECONDS
    return result


@router.post("/controller-config-restore/{emulator}")
async def controller_config_restore(
    emulator: str,
    request: Request,
    payload: WizardRestoreRequest = Body(...),
):
    """Restore a Wizard-owned emulator config from its most recent backup.

    Scope: config (not state).
    """
    require_scope(request, "config")
    reject_voice_write(request, "console_wizard.controller_config_restore")
    _require_wiz_chat_action_mode(request, action="restore")
    if not payload.confirmed:
        raise HTTPException(status_code=400, detail="Explicit confirmation is required before restoring a config.")
    from ..services.wizard_config_writer import restore_wizard_config
    drive_root = _drive_root(request)
    _consume_generic_preview_token(token=payload.preview_id, emulator=emulator, drive_root=drive_root)
    manifest = getattr(request.app.state, "manifest", {}) or {}
    return restore_wizard_config(drive_root, emulator, manifest=manifest)


@router.post("/pcsx2/keyboard/preview")
async def pcsx2_keyboard_preview(
    request: Request,
    payload: Dict[str, Any] = Body(default_factory=dict),
):
    """Return a read-only PCSX2 Keyboard/Pad1 preview behind an operator gate."""
    _require_pcsx2_preview_route_gate(request)
    correlation_id = _pcsx2_route_correlation_id(request, payload)
    try:
        preview = pcsx2_config.preview_pcsx2_keyboard_config(
            _drive_root(request),
            manifest=_manifest_with_defaults(request),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"PCSX2 Keyboard INI preview failed: {exc}",
        ) from exc

    return _pcsx2_preview_route_response(
        preview=preview,
        correlation_id=correlation_id,
    )


@router.post("/pcsx2/keyboard/apply")
async def pcsx2_keyboard_apply(
    request: Request,
    payload: Dict[str, Any] = Body(default_factory=dict),
):
    """Apply PCSX2 Keyboard/Pad1 changes after preview fingerprint checks."""
    reject_voice_write(request, "console_wizard.pcsx2.keyboard_apply")
    device_id = _require_pcsx2_apply_route_gate(request, action="apply")
    fields = _pcsx2_apply_request_fields(payload)
    correlation_id = _pcsx2_route_correlation_id(request, payload)
    operator_id = str(payload.get("operator_id") or device_id)

    try:
        apply_result = pcsx2_config.apply_pcsx2_keyboard_config(
            _drive_root(request),
            manifest=_manifest_with_defaults(request),
            preview_hash=fields["preview_hash"],
            expected_target_hash=fields["expected_target_hash"],
            expected_proposed_hash=fields["expected_proposed_hash"],
            expected_diff_hash=fields["expected_diff_hash"],
            correlation_id=correlation_id,
            operator_id=operator_id,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"PCSX2 Keyboard INI apply failed: {exc}",
        ) from exc

    return _pcsx2_apply_route_response(
        apply_result=apply_result,
        correlation_id=correlation_id,
    )


@router.post("/pcsx2/keyboard/restore")
async def pcsx2_keyboard_restore(
    request: Request,
    payload: Dict[str, Any] = Body(default_factory=dict),
):
    """Restore PCSX2 Keyboard/Pad1 config from explicit backup metadata."""
    reject_voice_write(request, "console_wizard.pcsx2.keyboard_restore")
    device_id = _require_pcsx2_apply_route_gate(request, action="restore")
    fields = _pcsx2_restore_request_fields(payload)
    correlation_id = _pcsx2_route_correlation_id(request, payload)
    operator_id = str(payload.get("operator_id") or device_id)

    try:
        restore_result = pcsx2_config.restore_pcsx2_keyboard_backup(
            _drive_root(request),
            manifest=_manifest_with_defaults(request),
            backup_metadata_path=fields["backup_metadata_path"],
            backup_path=fields["backup_path"],
            target_path=fields["target_path"],
            correlation_id=correlation_id,
            operator_id=operator_id,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"PCSX2 Keyboard INI restore failed: {exc}",
        ) from exc

    return _pcsx2_restore_route_response(
        restore_result=restore_result,
        correlation_id=correlation_id,
    )


@router.post("/dolphin/gcpadnew/preview")
async def dolphin_gcpadnew_preview(
    request: Request,
    payload: Dict[str, Any] = Body(default_factory=dict),
):
    """Return a read-only Dolphin GCPadNew.ini preview behind an operator gate."""
    _require_dolphin_preview_route_gate(request)
    desired_bindings_by_section = _dolphin_preview_desired_bindings(payload)
    correlation_id = _dolphin_route_correlation_id(request, payload)

    drive_root = getattr(request.app.state, "drive_root", None)
    if drive_root is None:
        raise HTTPException(status_code=500, detail="drive_root missing from app state")

    try:
        preview = preview_dolphin_controller_config_changes(
            drive_root,
            desired_bindings_by_section,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Dolphin GCPadNew.ini preview failed: {exc}",
        ) from exc

    return _dolphin_preview_route_response(
        preview=preview,
        desired_bindings_by_section=desired_bindings_by_section,
        correlation_id=correlation_id,
    )


@router.post("/dolphin/gcpadnew/apply")
async def dolphin_gcpadnew_apply(
    request: Request,
    payload: Dict[str, Any] = Body(default_factory=dict),
):
    """Apply Dolphin GCPadNew.ini changes after preview fingerprint checks."""
    reject_voice_write(request, "console_wizard.dolphin.gcpadnew_apply")
    device_id = _require_dolphin_apply_route_gate(request)
    fields = _dolphin_apply_request_fields(payload)
    correlation_id = _dolphin_apply_correlation_id(request, payload)
    operator_id = _dolphin_apply_operator_id(payload, device_id)
    desired_bindings_by_section = fields["desired_bindings_by_section"]

    drive_root = getattr(request.app.state, "drive_root", None)
    if drive_root is None:
        raise HTTPException(status_code=500, detail="drive_root missing from app state")

    try:
        preview = preview_dolphin_controller_config_changes(
            drive_root,
            desired_bindings_by_section,
        )
        fingerprint = _dolphin_preview_fingerprint(
            preview,
            desired_bindings_by_section,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Dolphin GCPadNew.ini preview fingerprint failed: {exc}",
        ) from exc

    conflict = _dolphin_apply_fingerprint_conflict(
        supplied=fields,
        computed=fingerprint,
    )
    if conflict:
        return _dolphin_apply_conflict_response(
            correlation_id=correlation_id,
            preview=preview,
            fingerprint=fingerprint,
            conflict=conflict,
        )

    try:
        apply_result = apply_dolphin_controller_config_changes(
            drive_root,
            desired_bindings_by_section,
            correlation_id=correlation_id,
            operator_id=operator_id,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Dolphin GCPadNew.ini apply failed: {exc}",
        ) from exc

    return _dolphin_apply_route_response(
        apply_result=apply_result,
        fingerprint=fingerprint,
        correlation_id=correlation_id,
    )


@router.post("/dolphin/gcpadnew/restore")
async def dolphin_gcpadnew_restore(
    request: Request,
    payload: Any = Body(default_factory=dict),
):
    """Restore Dolphin GCPadNew.ini from an explicit backup reference."""
    reject_voice_write(request, "console_wizard.dolphin.gcpadnew_restore")
    device_id = _require_dolphin_apply_route_gate(request)
    body = _dolphin_restore_payload(payload)
    fields = _dolphin_restore_request_fields(body)
    correlation_id = _dolphin_apply_correlation_id(request, body)
    operator_id = _dolphin_apply_operator_id(body, device_id)

    drive_root = getattr(request.app.state, "drive_root", None)
    if drive_root is None:
        raise HTTPException(status_code=500, detail="drive_root missing from app state")

    try:
        restore_result = restore_dolphin_gcpadnew_backup(
            drive_root,
            target_path=fields["target_path"],
            backup_path=fields["backup_path"],
            backup_metadata_path=fields["backup_metadata_path"],
            correlation_id=correlation_id,
            operator_id=operator_id,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Dolphin GCPadNew.ini restore failed: {exc}",
        ) from exc

    return _dolphin_restore_route_response(
        restore_result=restore_result,
        correlation_id=correlation_id,
    )


# Cemu controller-profile apply-plan route

@router.post("/cemu/controller-profile/apply-plan")
async def cemu_controller_profile_apply_plan(
    request: Request,
    payload: Any = Body(default_factory=dict),
) -> Dict[str, Any]:
    """Return a read-only Cemu controller-profile Apply Plan."""
    _require_cemu_controller_profile_read_route_gate(request)
    body = _cemu_controller_profile_apply_plan_body(payload)
    if body.get("input_mode") == "structured_intent":
        body["intent"] = _cemu_backend_owned_renderer_intent(request, body["intent"])
    correlation_id = _cemu_controller_profile_correlation_id(request, body)

    drive_root = _cemu_controller_profile_drive_root()

    input_mode = body["input_mode"]
    structured_intent_mode = input_mode == "structured_intent"
    safety = _cemu_controller_profile_apply_plan_route_safety()
    if structured_intent_mode:
        safety = _cemu_apply_plan_structured_intent_safety(safety)
    provenance = _cemu_controller_profile_apply_plan_route_provenance(input_mode)
    apply_authority = _cemu_apply_plan_authority(
        expose_future_apply_phrase=not structured_intent_mode,
    )
    supplied_preview_fingerprint = body["preview_fingerprint"]

    try:
        preview = preview_cemu_controller_config(drive_root)
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "route_status": "service_error",
                "service_status": "service_error",
                "correlation_id": correlation_id,
                "supplied_preview_fingerprint": supplied_preview_fingerprint,
                "recomputed_preview_fingerprint": None,
                "apply_plan": None,
                "proposed_change": None,
                "input_mode": input_mode,
                "preview_fingerprint": None,
                "proposed_hash": None,
                "apply_plan_hash": None,
                "backup_metadata_relative_path": body[
                    "backup_metadata_relative_path"
                ],
                "fingerprints": _cemu_apply_plan_null_fingerprints(),
                "apply_authority": apply_authority,
                "warnings": [
                    {
                        "source": "route",
                        "code": "service_exception",
                        "reason": (
                            "Cemu preview service raised "
                            f"{type(exc).__name__}: {exc}"
                        ),
                    }
                ],
                "safety": safety,
                "provenance": provenance,
                "next_recommended_action": "operator_reviews_apply_plan_before_apply",
            },
        )

    preview_fingerprints = _cemu_controller_profile_preview_fingerprints(
        drive_root,
        preview,
    )
    recomputed_preview_fingerprint = preview_fingerprints["preview_fingerprint"]
    if supplied_preview_fingerprint != recomputed_preview_fingerprint:
        return JSONResponse(
            status_code=409,
            content={
                "success": False,
                "route_status": "preview_fingerprint_mismatch",
                "service_status": None,
                "correlation_id": correlation_id,
                "supplied_preview_fingerprint": supplied_preview_fingerprint,
                "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                "apply_plan": None,
                "proposed_change": None,
                "input_mode": input_mode,
                "preview_fingerprint": recomputed_preview_fingerprint,
                "proposed_hash": None,
                "apply_plan_hash": None,
                "backup_metadata_relative_path": body[
                    "backup_metadata_relative_path"
                ],
                "fingerprints": _cemu_apply_plan_null_fingerprints(),
                "apply_authority": apply_authority,
                "warnings": [
                    {
                        "source": "route",
                        "code": "preview_fingerprint_mismatch",
                        "reason": (
                            "Supplied preview_fingerprint did not match the "
                            "freshly recomputed Cemu preview fingerprint."
                        ),
                    }
                ],
                "safety": safety,
                "provenance": provenance,
                "next_recommended_action": (
                    "operator_repeats_preview_then_repeats_apply_plan"
                ),
            },
        )

    proposed_xml_text = body["proposed_xml_text"]
    renderer_result: Mapping[str, Any] | None = None
    if structured_intent_mode:
        # Structured Apply keeps raw proposed XML backend-only: regenerate it
        # from intent, verify hashes, then hand it to the apply service.
        target_relative_path, current_profile_xml_text, target_warning = (
            _cemu_proposed_config_current_profile_text(drive_root, preview)
        )
        if (
            target_warning is not None
            or current_profile_xml_text is None
            or target_relative_path is None
        ):
            return JSONResponse(
                status_code=422,
                content={
                    "success": False,
                    "route_status": (target_warning or {}).get(
                        "code",
                        "target_unavailable",
                    ),
                    "service_status": None,
                    "correlation_id": correlation_id,
                    "supplied_preview_fingerprint": supplied_preview_fingerprint,
                    "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                    "apply_plan": None,
                    "proposed_change": None,
                    "input_mode": input_mode,
                    "preview_fingerprint": recomputed_preview_fingerprint,
                    "proposed_hash": None,
                    "apply_plan_hash": None,
                    "backup_metadata_relative_path": body[
                        "backup_metadata_relative_path"
                    ],
                    "fingerprints": _cemu_apply_plan_null_fingerprints(),
                    "apply_authority": apply_authority,
                    "warnings": [target_warning] if target_warning is not None else [],
                    "safety": safety,
                    "provenance": provenance,
                    "next_recommended_action": (
                        "operator_repeats_preview_then_repeats_apply_plan"
                    ),
                },
            )

        try:
            renderer_result = render_canonical_to_cemu_profile_preview(
                current_profile_xml_text,
                body["intent"]["renderer_intent"],
                selected_profile_id=body["intent"]["selected_profile_id"],
            )
        except (TypeError, ValueError) as exc:
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "route_status": "malformed_intent",
                    "service_status": None,
                    "correlation_id": correlation_id,
                    "supplied_preview_fingerprint": supplied_preview_fingerprint,
                    "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                    "apply_plan": None,
                    "proposed_change": None,
                    "input_mode": input_mode,
                    "preview_fingerprint": recomputed_preview_fingerprint,
                    "proposed_hash": None,
                    "apply_plan_hash": None,
                    "backup_metadata_relative_path": body[
                        "backup_metadata_relative_path"
                    ],
                    "fingerprints": _cemu_apply_plan_null_fingerprints(),
                    "apply_authority": apply_authority,
                    "warnings": [
                        {
                            "source": "renderer",
                            "code": "malformed_intent",
                            "reason": (
                                "Structured intent could not be rendered: "
                                f"{type(exc).__name__}: {exc}"
                            ),
                        }
                    ],
                    "safety": safety,
                    "provenance": provenance,
                    "next_recommended_action": (
                        "operator_reviews_structured_intent_then_repeats_apply_plan"
                    ),
                },
            )
        except Exception as exc:
            return JSONResponse(
                status_code=500,
                content={
                    "success": False,
                    "route_status": "renderer_error",
                    "service_status": "renderer_error",
                    "correlation_id": correlation_id,
                    "supplied_preview_fingerprint": supplied_preview_fingerprint,
                    "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                    "apply_plan": None,
                    "proposed_change": None,
                    "input_mode": input_mode,
                    "preview_fingerprint": recomputed_preview_fingerprint,
                    "proposed_hash": None,
                    "apply_plan_hash": None,
                    "backup_metadata_relative_path": body[
                        "backup_metadata_relative_path"
                    ],
                    "fingerprints": _cemu_apply_plan_null_fingerprints(),
                    "apply_authority": apply_authority,
                    "warnings": [
                        {
                            "source": "renderer",
                            "code": "renderer_exception",
                            "reason": (
                                "Cemu proposed-config renderer raised "
                                f"{type(exc).__name__}: {exc}"
                            ),
                        }
                    ],
                    "safety": safety,
                    "provenance": provenance,
                    "next_recommended_action": (
                        "operator_repeats_preview_then_repeats_apply_plan"
                    ),
                },
            )

        proposed_xml_text = str(renderer_result.get("proposed_xml_text") or "")
        if len(proposed_xml_text.encode("utf-8")) > CEMU_PROPOSED_XML_BYTE_CAP:
            return JSONResponse(
                status_code=422,
                content={
                    "success": False,
                    "route_status": "generated_proposed_xml_too_large",
                    "service_status": None,
                    "correlation_id": correlation_id,
                    "supplied_preview_fingerprint": supplied_preview_fingerprint,
                    "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                    "apply_plan": None,
                    "proposed_change": None,
                    "input_mode": input_mode,
                    "preview_fingerprint": recomputed_preview_fingerprint,
                    "proposed_hash": renderer_result.get("proposed_hash"),
                    "apply_plan_hash": None,
                    "backup_metadata_relative_path": body[
                        "backup_metadata_relative_path"
                    ],
                    "fingerprints": _cemu_apply_plan_null_fingerprints(),
                    "apply_authority": apply_authority,
                    "warnings": [
                        {
                            "source": "route",
                            "code": "generated_proposed_xml_too_large",
                            "reason": (
                                "Generated proposed XML exceeds the "
                                f"{CEMU_PROPOSED_XML_BYTE_CAP} byte limit."
                            ),
                        }
                    ],
                    "safety": safety,
                    "provenance": provenance,
                    "next_recommended_action": (
                        "operator_reviews_structured_intent_then_repeats_apply_plan"
                    ),
                },
            )

        if str(renderer_result.get("status") or "") in {"safety_validation_failed", "incomplete_mapping"}:
            return JSONResponse(
                status_code=422,
                content={
                    "success": False,
                    "route_status": "renderer_safety_validation_failed",
                    "service_status": None,
                    "correlation_id": correlation_id,
                    "supplied_preview_fingerprint": supplied_preview_fingerprint,
                    "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                    "apply_plan": None,
                    "proposed_change": None,
                    "input_mode": input_mode,
                    "preview_fingerprint": recomputed_preview_fingerprint,
                    "proposed_hash": renderer_result.get("proposed_hash"),
                    "apply_plan_hash": None,
                    "backup_metadata_relative_path": body[
                        "backup_metadata_relative_path"
                    ],
                    "fingerprints": _cemu_apply_plan_null_fingerprints(),
                    "apply_authority": apply_authority,
                    "warnings": list(renderer_result.get("warnings") or []),
                    "safety": safety,
                    "provenance": provenance,
                    "next_recommended_action": (
                        "operator_reviews_structured_intent_then_repeats_apply_plan"
                    ),
                },
            )

        if (
            renderer_result.get("live_write_authority") != "none"
            or (renderer_result.get("safety") or {}).get("live_write_authority")
            != "none"
        ):
            return JSONResponse(
                status_code=500,
                content={
                    "success": False,
                    "route_status": "renderer_safety_metadata_invalid",
                    "service_status": None,
                    "correlation_id": correlation_id,
                    "supplied_preview_fingerprint": supplied_preview_fingerprint,
                    "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                    "apply_plan": None,
                    "proposed_change": None,
                    "input_mode": input_mode,
                    "preview_fingerprint": recomputed_preview_fingerprint,
                    "proposed_hash": renderer_result.get("proposed_hash"),
                    "apply_plan_hash": None,
                    "backup_metadata_relative_path": body[
                        "backup_metadata_relative_path"
                    ],
                    "fingerprints": _cemu_apply_plan_null_fingerprints(),
                    "apply_authority": apply_authority,
                    "warnings": [
                        {
                            "source": "renderer",
                            "code": "live_write_authority_not_none",
                            "reason": "Renderer did not return live_write_authority: none.",
                        }
                    ],
                    "safety": safety,
                    "provenance": provenance,
                    "next_recommended_action": (
                        "operator_repeats_preview_then_repeats_apply_plan"
                    ),
                },
            )

        expected_proposed_hash = body.get("expected_proposed_hash")
        generated_proposed_hash = str(renderer_result.get("proposed_hash") or "")
        if expected_proposed_hash and expected_proposed_hash != generated_proposed_hash:
            fingerprints = _cemu_apply_plan_null_fingerprints()
            fingerprints["preview_fingerprint"] = recomputed_preview_fingerprint
            fingerprints["current_hash"] = preview_fingerprints.get("current_hash")
            fingerprints["target_identity_hash"] = preview_fingerprints.get(
                "target_identity_hash"
            )
            fingerprints["environmental_proof_hash"] = preview_fingerprints.get(
                "environmental_proof_hash"
            )
            fingerprints["proposed_hash"] = generated_proposed_hash
            return JSONResponse(
                status_code=409,
                content={
                    "success": False,
                    "route_status": "expected_proposed_hash_mismatch",
                    "service_status": None,
                    "correlation_id": correlation_id,
                    "supplied_preview_fingerprint": supplied_preview_fingerprint,
                    "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                    "apply_plan": None,
                    "proposed_change": None,
                    "input_mode": input_mode,
                    "preview_fingerprint": recomputed_preview_fingerprint,
                    "expected_proposed_hash": expected_proposed_hash,
                    "proposed_hash": generated_proposed_hash,
                    "apply_plan_hash": None,
                    "backup_metadata_relative_path": body[
                        "backup_metadata_relative_path"
                    ],
                    "fingerprints": fingerprints,
                    "apply_authority": apply_authority,
                    "warnings": [
                        {
                            "source": "route",
                            "code": "expected_proposed_hash_mismatch",
                            "reason": (
                                "Regenerated proposed_hash did not match "
                                "expected_proposed_hash; rerun proposed-config."
                            ),
                        }
                    ],
                    "safety": safety,
                    "provenance": provenance,
                    "next_recommended_action": (
                        "operator_repeats_proposed_config_then_repeats_apply_plan"
                    ),
                },
            )

    backup_metadata_path = _cemu_apply_plan_backup_metadata_path(
        drive_root,
        body["backup_metadata_relative_path"],
    )

    try:
        apply_plan = plan_cemu_controller_profile_apply(
            drive_root,
            backup_metadata_path=backup_metadata_path,
            proposed_xml_text=proposed_xml_text,
            # I3 is read-only; consent belongs to the I4 write gate.
            operator_consent=False,
        )
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "route_status": "service_error",
                "service_status": "service_error",
                "correlation_id": correlation_id,
                "supplied_preview_fingerprint": supplied_preview_fingerprint,
                "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                "apply_plan": None,
                "proposed_change": None,
                "input_mode": input_mode,
                "preview_fingerprint": recomputed_preview_fingerprint,
                "proposed_hash": (
                    renderer_result.get("proposed_hash")
                    if renderer_result is not None
                    else None
                ),
                "apply_plan_hash": None,
                "backup_metadata_relative_path": body[
                    "backup_metadata_relative_path"
                ],
                "fingerprints": _cemu_apply_plan_null_fingerprints(),
                "apply_authority": apply_authority,
                "warnings": [
                    {
                        "source": "route",
                        "code": "service_exception",
                        "reason": (
                            "Cemu apply-plan service raised "
                            f"{type(exc).__name__}: {exc}"
                        ),
                    }
                ],
                "safety": safety,
                "provenance": provenance,
                "next_recommended_action": "operator_reviews_apply_plan_before_apply",
            },
        )

    apply_plan = dict(apply_plan)
    # This gives operators a read-only "would be ready except consent" signal.
    apply_plan["ready_to_apply_without_consent_synthetic"] = (
        _cemu_apply_plan_ready_without_consent_synthetic(apply_plan)
    )
    proposed_change_with_warning = _cemu_controller_profile_apply_plan_diff(
        drive_root,
        apply_plan,
        proposed_xml_text,
    )
    diff_warning = proposed_change_with_warning.pop("warning")

    fingerprints = _cemu_controller_profile_apply_plan_fingerprints(
        preview_fingerprints=preview_fingerprints,
        apply_plan=apply_plan,
        proposed_xml_text=proposed_xml_text,
        unified_diff=proposed_change_with_warning["unified_diff"],
        backup_metadata_relative_path=body["backup_metadata_relative_path"],
    )
    warnings = list(apply_plan.get("warnings") or [])
    if renderer_result is not None:
        warnings.extend(renderer_result.get("warnings") or [])
    warnings.extend(_cemu_apply_plan_warning_for_preflight(preview))
    if diff_warning is not None:
        warnings.append(diff_warning)
    warnings.extend(
        _cemu_apply_plan_drift_warnings(
            preview_fingerprints=preview_fingerprints,
            apply_plan=apply_plan,
            route_fingerprints=fingerprints,
        )
    )

    visible_apply_plan = (
        _cemu_apply_plan_hide_absolute_paths(apply_plan)
        if structured_intent_mode
        else apply_plan
    )

    return {
        "success": True,
        "route_status": "ok",
        "service_status": apply_plan.get("status"),
        "correlation_id": correlation_id,
        "supplied_preview_fingerprint": supplied_preview_fingerprint,
        "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
        "preview_fingerprint": recomputed_preview_fingerprint,
        "input_mode": input_mode,
        "backup_metadata_relative_path": body["backup_metadata_relative_path"],
        "proposed_hash": fingerprints["proposed_hash"],
        "apply_plan_hash": fingerprints["apply_plan_hash"],
        "apply_plan": visible_apply_plan,
        "proposed_change": proposed_change_with_warning,
        "fingerprints": fingerprints,
        "apply_authority": apply_authority,
        "warnings": warnings,
        "safety": safety,
        "provenance": provenance,
        "next_recommended_action": "operator_reviews_apply_plan_before_apply",
    }


# Cemu controller-profile Apply route

@router.post("/cemu/controller-profile/apply")
async def cemu_controller_profile_apply(
    request: Request,
    payload: Any = Body(default_factory=dict),
) -> Dict[str, Any]:
    """First Cemu route that writes live controller config."""
    reject_voice_write(request, "console_wizard.cemu.controller_profile_apply")
    _require_cemu_controller_profile_write_route_gate(request)
    body = _cemu_controller_profile_apply_body(payload)
    if body.get("input_mode") == "structured_intent":
        body["intent"] = _cemu_backend_owned_renderer_intent(request, body["intent"])
    correlation_id = _cemu_controller_profile_correlation_id(request, body)
    safety = _cemu_controller_profile_apply_route_safety()
    input_mode = body["input_mode"]
    structured_intent_mode = input_mode == "structured_intent"

    if (
        body["operator_confirmation_phrase"]
        != CEMU_CONTROLLER_PROFILE_APPLY_CONFIRMATION_PHRASE
    ):
        return JSONResponse(
            status_code=403,
            content={
                "success": False,
                "route_status": "operator_confirmation_phrase_mismatch",
                "service_status": None,
                "correlation_id": correlation_id,
                "applied": None,
                "supplied_preview_fingerprint": body["preview_fingerprint"],
                "recomputed_preview_fingerprint": None,
                "supplied_apply_plan_hash": body["apply_plan_hash"],
                "recomputed_apply_plan_hash": None,
                "fingerprints": _cemu_apply_null_fingerprints(),
                "backup_reference": None,
                "audit_log_ref": None,
                "proposed_change": None,
                "warnings": [
                    {
                        "source": "route",
                        "code": "operator_confirmation_phrase_mismatch",
                        "reason": "Apply confirmation phrase did not match exactly.",
                    }
                ],
                "safety": safety,
                "next_recommended_action": "operator_repeats_preview_then_repeats_apply_plan",
            },
        )

    drive_root = _cemu_controller_profile_drive_root()

    try:
        preview = preview_cemu_controller_config(drive_root)
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "route_status": "service_error",
                "service_status": "service_error",
                "correlation_id": correlation_id,
                "applied": None,
                "supplied_preview_fingerprint": body["preview_fingerprint"],
                "recomputed_preview_fingerprint": None,
                "supplied_apply_plan_hash": body["apply_plan_hash"],
                "recomputed_apply_plan_hash": None,
                "fingerprints": _cemu_apply_null_fingerprints(),
                "backup_reference": None,
                "audit_log_ref": None,
                "proposed_change": None,
                "warnings": [
                    {
                        "source": "route",
                        "code": "service_exception",
                        "reason": (
                            "Cemu preview service raised "
                            f"{type(exc).__name__}: {exc}"
                        ),
                    }
                ],
                "safety": safety,
                "next_recommended_action": "operator_repeats_preview_then_repeats_apply_plan",
            },
        )

    preview_fingerprints = _cemu_controller_profile_preview_fingerprints(
        drive_root,
        preview,
    )
    recomputed_preview_fingerprint = preview_fingerprints["preview_fingerprint"]

    if body["preview_fingerprint"] != recomputed_preview_fingerprint:
        fingerprints = _cemu_apply_null_fingerprints()
        fingerprints["preview_fingerprint"] = recomputed_preview_fingerprint
        fingerprints["current_hash"] = preview_fingerprints.get("current_hash")
        fingerprints["target_identity_hash"] = preview_fingerprints.get(
            "target_identity_hash"
        )
        fingerprints["environmental_proof_hash"] = preview_fingerprints.get(
            "environmental_proof_hash"
        )
        return JSONResponse(
            status_code=409,
            content={
                "success": False,
                "route_status": "preview_fingerprint_mismatch",
                "service_status": None,
                "correlation_id": correlation_id,
                "applied": None,
                "supplied_preview_fingerprint": body["preview_fingerprint"],
                "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                "supplied_apply_plan_hash": body["apply_plan_hash"],
                "recomputed_apply_plan_hash": None,
                "fingerprints": fingerprints,
                "backup_reference": None,
                "audit_log_ref": None,
                "proposed_change": None,
                "warnings": [
                    {
                        "source": "route",
                        "code": "preview_fingerprint_mismatch",
                        "reason": (
                            "Supplied preview_fingerprint did not match the "
                            "freshly recomputed Cemu preview fingerprint."
                        ),
                    }
                ],
                "safety": safety,
                "next_recommended_action": "operator_repeats_preview_then_repeats_apply_plan",
            },
        )

    proposed_xml_text = body["proposed_xml_text"]
    renderer_result: Mapping[str, Any] | None = None
    if structured_intent_mode:
        target_relative_path, current_profile_xml_text, target_warning = (
            _cemu_proposed_config_current_profile_text(drive_root, preview)
        )
        if (
            target_warning is not None
            or current_profile_xml_text is None
            or target_relative_path is None
        ):
            return JSONResponse(
                status_code=422,
                content={
                    "success": False,
                    "route_status": (target_warning or {}).get(
                        "code",
                        "target_unavailable",
                    ),
                    "service_status": None,
                    "correlation_id": correlation_id,
                    "applied": None,
                    "supplied_preview_fingerprint": body["preview_fingerprint"],
                    "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                    "supplied_apply_plan_hash": body["apply_plan_hash"],
                    "recomputed_apply_plan_hash": None,
                    "fingerprints": _cemu_apply_null_fingerprints(),
                    "backup_reference": {
                        "backup_metadata_relative_path": body[
                            "backup_metadata_relative_path"
                        ],
                        "sha256_before": None,
                        "target_relative_path": target_relative_path,
                    },
                    "audit_log_ref": None,
                    "proposed_change": None,
                    "warnings": [target_warning] if target_warning is not None else [],
                    "safety": safety,
                    "next_recommended_action": "operator_repeats_preview_then_repeats_apply_plan",
                },
            )

        try:
            renderer_result = render_canonical_to_cemu_profile_preview(
                current_profile_xml_text,
                body["intent"]["renderer_intent"],
                selected_profile_id=body["intent"]["selected_profile_id"],
            )
        except (TypeError, ValueError) as exc:
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "route_status": "malformed_intent",
                    "service_status": None,
                    "correlation_id": correlation_id,
                    "applied": None,
                    "supplied_preview_fingerprint": body["preview_fingerprint"],
                    "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                    "supplied_apply_plan_hash": body["apply_plan_hash"],
                    "recomputed_apply_plan_hash": None,
                    "fingerprints": _cemu_apply_null_fingerprints(),
                    "backup_reference": {
                        "backup_metadata_relative_path": body[
                            "backup_metadata_relative_path"
                        ],
                        "sha256_before": None,
                        "target_relative_path": target_relative_path,
                    },
                    "audit_log_ref": None,
                    "proposed_change": None,
                    "warnings": [
                        {
                            "source": "renderer",
                            "code": "malformed_intent",
                            "reason": (
                                "Structured intent could not be rendered: "
                                f"{type(exc).__name__}: {exc}"
                            ),
                        }
                    ],
                    "safety": safety,
                    "next_recommended_action": "operator_repeats_preview_then_repeats_apply_plan",
                },
            )
        except Exception as exc:
            return JSONResponse(
                status_code=500,
                content={
                    "success": False,
                    "route_status": "renderer_error",
                    "service_status": "renderer_error",
                    "correlation_id": correlation_id,
                    "applied": None,
                    "supplied_preview_fingerprint": body["preview_fingerprint"],
                    "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                    "supplied_apply_plan_hash": body["apply_plan_hash"],
                    "recomputed_apply_plan_hash": None,
                    "fingerprints": _cemu_apply_null_fingerprints(),
                    "backup_reference": {
                        "backup_metadata_relative_path": body[
                            "backup_metadata_relative_path"
                        ],
                        "sha256_before": None,
                        "target_relative_path": target_relative_path,
                    },
                    "audit_log_ref": None,
                    "proposed_change": None,
                    "warnings": [
                        {
                            "source": "renderer",
                            "code": "renderer_exception",
                            "reason": (
                                "Cemu apply renderer raised "
                                f"{type(exc).__name__}: {exc}"
                            ),
                        }
                    ],
                    "safety": safety,
                    "next_recommended_action": "operator_repeats_preview_then_repeats_apply_plan",
                },
            )

        proposed_xml_text = str(renderer_result.get("proposed_xml_text") or "")
        if len(proposed_xml_text.encode("utf-8")) > CEMU_PROPOSED_XML_BYTE_CAP:
            fingerprints = _cemu_apply_null_fingerprints()
            fingerprints["preview_fingerprint"] = recomputed_preview_fingerprint
            fingerprints["current_hash"] = preview_fingerprints.get("current_hash")
            fingerprints["target_identity_hash"] = preview_fingerprints.get(
                "target_identity_hash"
            )
            fingerprints["environmental_proof_hash"] = preview_fingerprints.get(
                "environmental_proof_hash"
            )
            fingerprints["proposed_hash"] = renderer_result.get("proposed_hash")
            return JSONResponse(
                status_code=422,
                content={
                    "success": False,
                    "route_status": "generated_proposed_xml_too_large",
                    "service_status": None,
                    "correlation_id": correlation_id,
                    "applied": None,
                    "supplied_preview_fingerprint": body["preview_fingerprint"],
                    "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                    "supplied_apply_plan_hash": body["apply_plan_hash"],
                    "recomputed_apply_plan_hash": None,
                    "fingerprints": fingerprints,
                    "backup_reference": {
                        "backup_metadata_relative_path": body[
                            "backup_metadata_relative_path"
                        ],
                        "sha256_before": None,
                        "target_relative_path": target_relative_path,
                    },
                    "audit_log_ref": None,
                    "proposed_change": None,
                    "warnings": [
                        {
                            "source": "route",
                            "code": "generated_proposed_xml_too_large",
                            "reason": (
                                "Generated proposed XML exceeds the "
                                f"{CEMU_PROPOSED_XML_BYTE_CAP} byte limit."
                            ),
                        }
                    ],
                    "safety": safety,
                    "next_recommended_action": "operator_repeats_preview_then_repeats_apply_plan",
                },
            )

        if str(renderer_result.get("status") or "") in {"safety_validation_failed", "incomplete_mapping"}:
            return JSONResponse(
                status_code=422,
                content={
                    "success": False,
                    "route_status": "renderer_safety_validation_failed",
                    "service_status": None,
                    "correlation_id": correlation_id,
                    "applied": None,
                    "supplied_preview_fingerprint": body["preview_fingerprint"],
                    "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                    "supplied_apply_plan_hash": body["apply_plan_hash"],
                    "recomputed_apply_plan_hash": None,
                    "fingerprints": _cemu_apply_null_fingerprints(),
                    "backup_reference": {
                        "backup_metadata_relative_path": body[
                            "backup_metadata_relative_path"
                        ],
                        "sha256_before": None,
                        "target_relative_path": target_relative_path,
                    },
                    "audit_log_ref": None,
                    "proposed_change": None,
                    "warnings": list(renderer_result.get("warnings") or []),
                    "safety": safety,
                    "next_recommended_action": "operator_repeats_preview_then_repeats_apply_plan",
                },
            )

        if (
            renderer_result.get("live_write_authority") != "none"
            or (renderer_result.get("safety") or {}).get("live_write_authority")
            != "none"
        ):
            return JSONResponse(
                status_code=500,
                content={
                    "success": False,
                    "route_status": "renderer_safety_metadata_invalid",
                    "service_status": None,
                    "correlation_id": correlation_id,
                    "applied": None,
                    "supplied_preview_fingerprint": body["preview_fingerprint"],
                    "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                    "supplied_apply_plan_hash": body["apply_plan_hash"],
                    "recomputed_apply_plan_hash": None,
                    "fingerprints": _cemu_apply_null_fingerprints(),
                    "backup_reference": {
                        "backup_metadata_relative_path": body[
                            "backup_metadata_relative_path"
                        ],
                        "sha256_before": None,
                        "target_relative_path": target_relative_path,
                    },
                    "audit_log_ref": None,
                    "proposed_change": None,
                    "warnings": [
                        {
                            "source": "renderer",
                            "code": "live_write_authority_not_none",
                            "reason": "Renderer did not return live_write_authority: none.",
                        }
                    ],
                    "safety": safety,
                    "next_recommended_action": "operator_repeats_preview_then_repeats_apply_plan",
                },
            )

        generated_proposed_hash = str(renderer_result.get("proposed_hash") or "")
        if body["expected_proposed_hash"] != generated_proposed_hash:
            fingerprints = _cemu_apply_null_fingerprints()
            fingerprints["preview_fingerprint"] = recomputed_preview_fingerprint
            fingerprints["current_hash"] = preview_fingerprints.get("current_hash")
            fingerprints["target_identity_hash"] = preview_fingerprints.get(
                "target_identity_hash"
            )
            fingerprints["environmental_proof_hash"] = preview_fingerprints.get(
                "environmental_proof_hash"
            )
            fingerprints["proposed_hash"] = generated_proposed_hash
            return JSONResponse(
                status_code=409,
                content={
                    "success": False,
                    "route_status": "expected_proposed_hash_mismatch",
                    "service_status": None,
                    "correlation_id": correlation_id,
                    "applied": None,
                    "supplied_preview_fingerprint": body["preview_fingerprint"],
                    "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                    "supplied_apply_plan_hash": body["apply_plan_hash"],
                    "recomputed_apply_plan_hash": None,
                    "expected_proposed_hash": body["expected_proposed_hash"],
                    "fingerprints": fingerprints,
                    "backup_reference": {
                        "backup_metadata_relative_path": body[
                            "backup_metadata_relative_path"
                        ],
                        "sha256_before": None,
                        "target_relative_path": target_relative_path,
                    },
                    "audit_log_ref": None,
                    "proposed_change": None,
                    "warnings": [
                        {
                            "source": "route",
                            "code": "expected_proposed_hash_mismatch",
                            "reason": (
                                "Regenerated proposed_hash did not match "
                                "expected_proposed_hash; rerun proposed-config."
                            ),
                        }
                    ],
                    "safety": safety,
                    "next_recommended_action": (
                        "operator_repeats_proposed_config_then_repeats_apply_plan"
                    ),
                },
            )

    backup_metadata_path = _cemu_apply_plan_backup_metadata_path(
        drive_root,
        body["backup_metadata_relative_path"],
    )
    if not backup_metadata_path.is_file():
        fingerprints = _cemu_apply_null_fingerprints()
        fingerprints["preview_fingerprint"] = recomputed_preview_fingerprint
        fingerprints["current_hash"] = preview_fingerprints.get("current_hash")
        fingerprints["target_identity_hash"] = preview_fingerprints.get(
            "target_identity_hash"
        )
        fingerprints["environmental_proof_hash"] = preview_fingerprints.get(
            "environmental_proof_hash"
        )
        return JSONResponse(
            status_code=422,
            content={
                "success": False,
                "route_status": "backup_metadata_missing",
                "service_status": None,
                "correlation_id": correlation_id,
                "applied": None,
                "supplied_preview_fingerprint": body["preview_fingerprint"],
                "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                "supplied_apply_plan_hash": body["apply_plan_hash"],
                "recomputed_apply_plan_hash": None,
                "fingerprints": fingerprints,
                "backup_reference": {
                    "backup_metadata_relative_path": body[
                        "backup_metadata_relative_path"
                    ],
                    "sha256_before": None,
                    "target_relative_path": None,
                },
                "audit_log_ref": None,
                "proposed_change": None,
                "warnings": [
                    {
                        "source": "route",
                        "code": "backup_metadata_missing",
                        "reason": "Backup metadata file does not exist on disk.",
                    }
                ],
                "safety": safety,
                "next_recommended_action": "operator_repeats_backup_create_then_apply_plan",
            },
        )

    try:
        apply_plan = plan_cemu_controller_profile_apply(
            drive_root,
            backup_metadata_path=backup_metadata_path,
            proposed_xml_text=proposed_xml_text,
            operator_consent=False,
        )
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "route_status": "service_error",
                "service_status": "service_error",
                "correlation_id": correlation_id,
                "applied": None,
                "supplied_preview_fingerprint": body["preview_fingerprint"],
                "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                "supplied_apply_plan_hash": body["apply_plan_hash"],
                "recomputed_apply_plan_hash": None,
                "fingerprints": _cemu_apply_null_fingerprints(),
                "backup_reference": {
                    "backup_metadata_relative_path": body[
                        "backup_metadata_relative_path"
                    ],
                    "sha256_before": None,
                    "target_relative_path": None,
                },
                "audit_log_ref": None,
                "proposed_change": None,
                "warnings": [
                    {
                        "source": "route",
                        "code": "service_exception",
                        "reason": (
                            "Cemu apply-plan service raised "
                            f"{type(exc).__name__}: {exc}"
                        ),
                    }
                ],
                "safety": safety,
                "next_recommended_action": "operator_repeats_preview_then_repeats_apply_plan",
            },
        )

    proposed_change_with_warning = _cemu_controller_profile_apply_plan_diff(
        drive_root,
        apply_plan,
        proposed_xml_text,
    )
    diff_warning = proposed_change_with_warning.pop("warning")
    renderer_warnings = (
        list(renderer_result.get("warnings") or [])
        if renderer_result is not None
        else []
    )
    route_fingerprints = _cemu_controller_profile_apply_plan_fingerprints(
        preview_fingerprints=preview_fingerprints,
        apply_plan=apply_plan,
        proposed_xml_text=proposed_xml_text,
        unified_diff=proposed_change_with_warning["unified_diff"],
        backup_metadata_relative_path=body["backup_metadata_relative_path"],
    )
    recomputed_apply_plan_hash = route_fingerprints["apply_plan_hash"]
    backup_reference = _cemu_apply_route_backup_reference(
        body["backup_metadata_relative_path"],
        apply_plan,
    )

    if body["apply_plan_hash"] != recomputed_apply_plan_hash:
        warnings = [
            {
                "source": "route",
                "code": "apply_plan_hash_mismatch",
                "reason": (
                    "Supplied apply_plan_hash did not match the freshly "
                    "recomputed Cemu apply-plan hash."
                ),
            }
        ]
        warnings.extend(renderer_warnings)
        if diff_warning is not None:
            warnings.append(diff_warning)
        return JSONResponse(
            status_code=409,
            content={
                "success": False,
                "route_status": "apply_plan_hash_mismatch",
                "service_status": None,
                "correlation_id": correlation_id,
                "applied": None,
                "supplied_preview_fingerprint": body["preview_fingerprint"],
                "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                "supplied_apply_plan_hash": body["apply_plan_hash"],
                "recomputed_apply_plan_hash": recomputed_apply_plan_hash,
                "fingerprints": _cemu_apply_route_fingerprints(
                    route_fingerprints,
                    None,
                ),
                "backup_reference": backup_reference,
                "audit_log_ref": None,
                "proposed_change": proposed_change_with_warning,
                "warnings": warnings,
                "safety": safety,
                "next_recommended_action": "operator_repeats_apply_plan_before_apply",
            },
        )

    if _cemu_apply_route_cemu_process_is_not_dead(apply_plan):
        warnings = [
            {
                "source": "route",
                "code": "cemu_running_apply_refused",
                "reason": (
                    "Cemu.exe process state is not verified dead; Apply is "
                    "refused before the live write service call."
                ),
            }
        ]
        warnings.extend(renderer_warnings)
        if diff_warning is not None:
            warnings.append(diff_warning)
        return JSONResponse(
            status_code=409,
            content={
                "success": False,
                "route_status": "cemu_running_apply_refused",
                "service_status": None,
                "correlation_id": correlation_id,
                "applied": None,
                "supplied_preview_fingerprint": body["preview_fingerprint"],
                "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                "supplied_apply_plan_hash": body["apply_plan_hash"],
                "recomputed_apply_plan_hash": recomputed_apply_plan_hash,
                "fingerprints": _cemu_apply_route_fingerprints(
                    route_fingerprints,
                    None,
                ),
                "backup_reference": backup_reference,
                "audit_log_ref": None,
                "proposed_change": proposed_change_with_warning,
                "warnings": warnings,
                "safety": safety,
                "next_recommended_action": "operator_closes_cemu_then_repeats_apply_plan",
            },
        )

    try:
        # Route gate, x-device-id, and confirmation phrase together stand in for consent.
        apply_result = apply_cemu_controller_profile(
            drive_root,
            backup_metadata_path=backup_metadata_path,
            proposed_xml_text=proposed_xml_text,
            operator_consent=True,
            operator_confirmation_phrase=body["operator_confirmation_phrase"],
            running_process_names=None,
        )
    except Exception as exc:
        warnings = [
            {
                "source": "route",
                "code": "service_exception",
                "reason": (
                    "Cemu apply service raised "
                    f"{type(exc).__name__}: {exc}"
                ),
            }
        ]
        warnings.extend(renderer_warnings)
        if diff_warning is not None:
            warnings.append(diff_warning)
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "route_status": "service_error",
                "service_status": "service_error",
                "correlation_id": correlation_id,
                "applied": None,
                "supplied_preview_fingerprint": body["preview_fingerprint"],
                "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                "supplied_apply_plan_hash": body["apply_plan_hash"],
                "recomputed_apply_plan_hash": recomputed_apply_plan_hash,
                "fingerprints": _cemu_apply_route_fingerprints(
                    route_fingerprints,
                    None,
                ),
                "backup_reference": backup_reference,
                "audit_log_ref": None,
                "proposed_change": proposed_change_with_warning,
                "warnings": warnings,
                "safety": safety,
                "next_recommended_action": "operator_inspects_live_target_and_backup_reference",
            },
        )

    service_status = str(apply_result.get("status") or "")
    route_status = _cemu_apply_route_status(service_status)
    success = service_status == "applied"
    warnings = list(apply_result.get("warnings") or [])
    warnings.extend(renderer_warnings)
    if diff_warning is not None:
        warnings.append(diff_warning)
    if service_status in {
        "post_apply_hash_mismatch_rolled_back",
        "settings_cleanup_failed_rolled_back",
        "audit_log_failed_rolled_back",
    }:
        warnings.append(
            {
                "source": "route",
                "code": service_status,
                "reason": "The Cemu transaction failed after replace, and the original profile bytes were restored.",
            }
        )
    if service_status == "temp_written_replace_failed":
        warnings.append(
            {
                "source": "route",
                "code": "temp_written_replace_failed_manual_inspection",
                "reason": (
                    "Temp Cemu profile was written but atomic replace failed; "
                    "operator manual inspection may be required."
                ),
            }
        )
    if route_status == "route_internal_inconsistency":
        warnings.append(
            {
                "source": "route",
                "code": "route_internal_inconsistency",
                "reason": (
                    "Apply service reported a confirmation phrase mismatch "
                    "after the route had already validated the phrase."
                ),
            }
        )

    response_content = {
        "success": success,
        "route_status": route_status,
        "service_status": service_status,
        "correlation_id": correlation_id,
        "applied": apply_result if success else None,
        "supplied_preview_fingerprint": body["preview_fingerprint"],
        "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
        "supplied_apply_plan_hash": body["apply_plan_hash"],
        "recomputed_apply_plan_hash": recomputed_apply_plan_hash,
        "fingerprints": _cemu_apply_route_fingerprints(
            route_fingerprints,
            apply_result,
        ),
        "backup_reference": backup_reference,
        "audit_log_ref": apply_result.get("audit_log_relative_path"),
        "proposed_change": proposed_change_with_warning,
        "warnings": warnings,
        "safety": safety,
        "next_recommended_action": (
            "operator_verifies_applied_profile_and_keeps_backup_reference_for_restore"
        ),
    }
    if service_status == "temp_written_replace_failed":
        response_content["temp_path_relative"] = apply_result.get("temp_path_relative")

    return JSONResponse(
        status_code=_cemu_apply_route_http_status(route_status),
        content=response_content,
    )


# Cemu controller-profile Restore route

@router.post("/cemu/controller-profile/restore")
async def cemu_controller_profile_restore(
    request: Request,
    payload: Any = Body(default_factory=dict),
) -> Dict[str, Any]:
    """Operator-gated restore. First Cemu route that restores live controller config from a backup."""
    reject_voice_write(request, "console_wizard.cemu.controller_profile_restore")
    _require_cemu_controller_profile_write_route_gate(request)
    body = _cemu_controller_profile_restore_body(payload)
    correlation_id = _cemu_controller_profile_correlation_id(request, body)
    safety = _cemu_controller_profile_restore_route_safety()
    audit_log_ref = ".aa/audit/cemu/restore_log.jsonl"

    if (
        body["operator_confirmation_phrase"]
        != CEMU_CONTROLLER_PROFILE_RESTORE_CONFIRMATION_PHRASE
    ):
        return JSONResponse(
            status_code=403,
            content={
                "success": False,
                "route_status": "operator_confirmation_phrase_mismatch",
                "service_status": None,
                "correlation_id": correlation_id,
                "restored": None,
                "backup_reference": _cemu_restore_route_backup_reference(
                    body["backup_metadata_relative_path"],
                    None,
                ),
                "pre_restore_reference": _cemu_restore_route_pre_restore_reference(
                    None,
                ),
                "audit_log_ref": audit_log_ref,
                "accept_environmental_proof_drift": body[
                    "accept_environmental_proof_drift"
                ],
                "environmental_proof_hash_matched_metadata": None,
                "warnings": [
                    {
                        "source": "route",
                        "code": "operator_confirmation_phrase_mismatch",
                        "reason": "Restore confirmation phrase did not match exactly.",
                    }
                ],
                "safety": safety,
                "next_recommended_action": (
                    "operator_verifies_restored_profile_and_keeps_pre_restore_reference"
                ),
            },
        )

    drive_root = _cemu_controller_profile_drive_root()

    backup_metadata_path = _cemu_apply_plan_backup_metadata_path(
        drive_root,
        body["backup_metadata_relative_path"],
    )
    if not backup_metadata_path.is_file():
        return JSONResponse(
            status_code=422,
            content={
                "success": False,
                "route_status": "backup_metadata_missing",
                "service_status": None,
                "correlation_id": correlation_id,
                "restored": None,
                "backup_reference": _cemu_restore_route_backup_reference(
                    body["backup_metadata_relative_path"],
                    None,
                ),
                "pre_restore_reference": _cemu_restore_route_pre_restore_reference(
                    None,
                ),
                "audit_log_ref": audit_log_ref,
                "accept_environmental_proof_drift": body[
                    "accept_environmental_proof_drift"
                ],
                "environmental_proof_hash_matched_metadata": None,
                "warnings": [
                    {
                        "source": "route",
                        "code": "backup_metadata_missing",
                        "reason": "Backup metadata file does not exist on disk.",
                    }
                ],
                "safety": safety,
                "next_recommended_action": (
                    "operator_verifies_restored_profile_and_keeps_pre_restore_reference"
                ),
            },
        )

    try:
        # Route gate, x-device-id, and confirmation phrase together stand in for consent.
        restore_result = restore_cemu_controller_profile(
            drive_root,
            backup_metadata_path=backup_metadata_path,
            operator_consent=True,
            operator_confirmation_phrase=body["operator_confirmation_phrase"],
            accept_environmental_proof_drift=body[
                "accept_environmental_proof_drift"
            ],
            running_process_names=None,
        )
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "route_status": "service_error",
                "service_status": "service_error",
                "correlation_id": correlation_id,
                "restored": None,
                "backup_reference": _cemu_restore_route_backup_reference(
                    body["backup_metadata_relative_path"],
                    None,
                ),
                "pre_restore_reference": _cemu_restore_route_pre_restore_reference(
                    None,
                ),
                "audit_log_ref": audit_log_ref,
                "accept_environmental_proof_drift": body[
                    "accept_environmental_proof_drift"
                ],
                "environmental_proof_hash_matched_metadata": None,
                "warnings": [
                    {
                        "source": "route",
                        "code": "service_exception",
                        "reason": (
                            "Cemu restore service raised "
                            f"{type(exc).__name__}: {exc}"
                        ),
                    }
                ],
                "safety": safety,
                "next_recommended_action": (
                    "operator_verifies_restored_profile_and_keeps_pre_restore_reference"
                ),
            },
        )

    service_status = str(restore_result.get("status") or "")
    route_status = _cemu_restore_route_status(service_status)
    success = service_status == "restored"
    warnings = list(restore_result.get("warnings") or [])

    if service_status in {"post_restore_hash_mismatch_rolled_back", "audit_log_failed_rolled_back"}:
        warnings.append(
            {
                "source": "route",
                "code": service_status,
                "reason": "The Cemu Restore transaction failed after replace, and the pre-restore state was restored.",
            }
        )
    if route_status == "route_internal_inconsistency":
        warnings.append(
            {
                "source": "route",
                "code": "route_internal_inconsistency",
                "reason": (
                    "Restore service reported a consent or phrase failure "
                    "after the route had already validated operator authority."
                ),
            }
        )

    return JSONResponse(
        status_code=_cemu_restore_route_http_status(route_status),
        content={
            "success": success,
            "route_status": route_status,
            "service_status": service_status,
            "correlation_id": correlation_id,
            "restored": restore_result,
            "backup_reference": _cemu_restore_route_backup_reference(
                body["backup_metadata_relative_path"],
                restore_result,
            ),
            "pre_restore_reference": _cemu_restore_route_pre_restore_reference(
                restore_result,
            ),
            "audit_log_ref": restore_result.get("audit_log_relative_path")
            or audit_log_ref,
            "accept_environmental_proof_drift": body[
                "accept_environmental_proof_drift"
            ],
            "environmental_proof_hash_matched_metadata": restore_result.get(
                "environmental_proof_hash_matched_metadata"
            ),
            "warnings": warnings,
            "safety": safety,
            "next_recommended_action": (
                "operator_verifies_restored_profile_and_keeps_pre_restore_reference"
            ),
        },
    )


# Cemu controller-profile backup-create route

@router.post("/cemu/controller-profile/backups/create")
async def cemu_controller_profile_backup_create(
    request: Request,
    payload: Any = Body(default_factory=dict),
) -> Dict[str, Any]:
    """Operator-gated backup-create. Writes only to .aa/backups/cemu/. Does not modify live Cemu config. Does not append the apply audit log."""
    _require_cemu_controller_profile_write_route_gate(request)
    reject_voice_write(request, "console_wizard.cemu.controller_profile_backup_create")
    body = _cemu_controller_profile_backup_create_body(payload)
    safety = _cemu_controller_profile_backup_create_route_safety()
    correlation_id = _cemu_controller_profile_correlation_id(request, body)

    if not _cemu_backup_create_confirmation_phrase_matches(body):
        return JSONResponse(
            status_code=403,
            content={
                "success": False,
                "route_status": "operator_confirmation_phrase_mismatch_backup",
                "service_status": None,
                "correlation_id": correlation_id,
                "supplied_preview_fingerprint": body["preview_fingerprint"],
                "recomputed_preview_fingerprint": None,
                "supplied_target_identity_hash": body["target_identity_hash"],
                "recomputed_target_identity_hash": None,
                "backup_artifact": None,
                "fingerprints": {
                    "preview_fingerprint": None,
                    "target_identity_hash": None,
                    "environmental_proof_hash": None,
                    "current_hash": None,
                    "backup_artifact_hash": None,
                },
                "apply_authority": {
                    "required_confirmation_phrase_for_future_apply": "APPLY CEMU CONTROLLER PROFILE",
                    "note": (
                        "This route does not accept the Apply phrase. "
                        "Apply is a separate operator-gated route."
                    ),
                },
                "warnings": [
                    {
                        "source": "route",
                        "code": "operator_confirmation_phrase_mismatch_backup",
                        "reason": "Backup-create confirmation phrase did not match exactly.",
                    }
                ],
                "safety": safety,
                "next_recommended_action": (
                    "operator_keeps_metadata_relative_path_for_apply_or_restore"
                ),
            },
        )

    drive_root = _cemu_controller_profile_drive_root()

    try:
        preview = preview_cemu_controller_config(drive_root)
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "route_status": "service_error",
                "service_status": "service_error",
                "correlation_id": correlation_id,
                "supplied_preview_fingerprint": body["preview_fingerprint"],
                "recomputed_preview_fingerprint": None,
                "supplied_target_identity_hash": body["target_identity_hash"],
                "recomputed_target_identity_hash": None,
                "backup_artifact": None,
                "fingerprints": {
                    "preview_fingerprint": None,
                    "target_identity_hash": None,
                    "environmental_proof_hash": None,
                    "current_hash": None,
                    "backup_artifact_hash": None,
                },
                "apply_authority": {
                    "required_confirmation_phrase_for_future_apply": "APPLY CEMU CONTROLLER PROFILE",
                    "note": (
                        "This route does not accept the Apply phrase. "
                        "Apply is a separate operator-gated route."
                    ),
                },
                "warnings": [
                    {
                        "source": "route",
                        "code": "service_exception",
                        "reason": (
                            "Cemu preview service raised "
                            f"{type(exc).__name__}: {exc}"
                        ),
                    }
                ],
                "safety": safety,
                "next_recommended_action": (
                    "operator_keeps_metadata_relative_path_for_apply_or_restore"
                ),
            },
        )

    preview_fingerprints = _cemu_controller_profile_preview_fingerprints(
        drive_root,
        preview,
    )
    recomputed_preview_fingerprint = preview_fingerprints["preview_fingerprint"]
    recomputed_target_identity_hash = preview_fingerprints["target_identity_hash"]

    if body["preview_fingerprint"] != recomputed_preview_fingerprint:
        return JSONResponse(
            status_code=409,
            content={
                "success": False,
                "route_status": "preview_fingerprint_mismatch_backup",
                "service_status": None,
                "correlation_id": correlation_id,
                "supplied_preview_fingerprint": body["preview_fingerprint"],
                "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                "supplied_target_identity_hash": body["target_identity_hash"],
                "recomputed_target_identity_hash": recomputed_target_identity_hash,
                "backup_artifact": None,
                "fingerprints": {
                    "preview_fingerprint": recomputed_preview_fingerprint,
                    "target_identity_hash": recomputed_target_identity_hash,
                    "environmental_proof_hash": preview_fingerprints.get(
                        "environmental_proof_hash"
                    ),
                    "current_hash": preview_fingerprints.get("current_hash"),
                    "backup_artifact_hash": None,
                },
                "apply_authority": {
                    "required_confirmation_phrase_for_future_apply": "APPLY CEMU CONTROLLER PROFILE",
                    "note": (
                        "This route does not accept the Apply phrase. "
                        "Apply is a separate operator-gated route."
                    ),
                },
                "warnings": [
                    {
                        "source": "route",
                        "code": "preview_fingerprint_mismatch_backup",
                        "reason": (
                            "Supplied preview_fingerprint did not match the "
                            "freshly recomputed Cemu preview fingerprint."
                        ),
                    }
                ],
                "safety": safety,
                "next_recommended_action": (
                    "operator_keeps_metadata_relative_path_for_apply_or_restore"
                ),
            },
        )

    if body["target_identity_hash"] != recomputed_target_identity_hash:
        return JSONResponse(
            status_code=409,
            content={
                "success": False,
                "route_status": "target_identity_hash_mismatch_backup",
                "service_status": None,
                "correlation_id": correlation_id,
                "supplied_preview_fingerprint": body["preview_fingerprint"],
                "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                "supplied_target_identity_hash": body["target_identity_hash"],
                "recomputed_target_identity_hash": recomputed_target_identity_hash,
                "backup_artifact": None,
                "fingerprints": {
                    "preview_fingerprint": recomputed_preview_fingerprint,
                    "target_identity_hash": recomputed_target_identity_hash,
                    "environmental_proof_hash": preview_fingerprints.get(
                        "environmental_proof_hash"
                    ),
                    "current_hash": preview_fingerprints.get("current_hash"),
                    "backup_artifact_hash": None,
                },
                "apply_authority": {
                    "required_confirmation_phrase_for_future_apply": "APPLY CEMU CONTROLLER PROFILE",
                    "note": (
                        "This route does not accept the Apply phrase. "
                        "Apply is a separate operator-gated route."
                    ),
                },
                "warnings": [
                    {
                        "source": "route",
                        "code": "target_identity_hash_mismatch_backup",
                        "reason": (
                            "Supplied target_identity_hash did not match the "
                            "freshly recomputed Cemu target identity hash."
                        ),
                    }
                ],
                "safety": safety,
                "next_recommended_action": (
                    "operator_keeps_metadata_relative_path_for_apply_or_restore"
                ),
            },
        )

    try:
        # Service runs its own preview and Cemu-running check; route checks above are short-circuits.
        service_result = cemu_controller_config_backup_only(drive_root)
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "route_status": "service_error",
                "service_status": "service_error",
                "correlation_id": correlation_id,
                "supplied_preview_fingerprint": body["preview_fingerprint"],
                "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
                "supplied_target_identity_hash": body["target_identity_hash"],
                "recomputed_target_identity_hash": recomputed_target_identity_hash,
                "backup_artifact": None,
                "fingerprints": {
                    "preview_fingerprint": recomputed_preview_fingerprint,
                    "target_identity_hash": recomputed_target_identity_hash,
                    "environmental_proof_hash": preview_fingerprints.get(
                        "environmental_proof_hash"
                    ),
                    "current_hash": preview_fingerprints.get("current_hash"),
                    "backup_artifact_hash": None,
                },
                "apply_authority": {
                    "required_confirmation_phrase_for_future_apply": "APPLY CEMU CONTROLLER PROFILE",
                    "note": (
                        "This route does not accept the Apply phrase. "
                        "Apply is a separate operator-gated route."
                    ),
                },
                "warnings": [
                    {
                        "source": "route",
                        "code": "service_exception",
                        "reason": (
                            "Cemu backup-create service raised "
                            f"{type(exc).__name__}: {exc}"
                        ),
                    }
                ],
                "safety": safety,
                "next_recommended_action": (
                    "operator_keeps_metadata_relative_path_for_apply_or_restore"
                ),
            },
        )

    service_status = str(service_result.get("status") or "")
    service_environmental_proof = service_result.get("environmental_proof")
    if not isinstance(service_environmental_proof, Mapping):
        service_environmental_proof = {}
    service_environmental_proof_hash = service_environmental_proof.get("proof_hash")
    if (
        not isinstance(service_environmental_proof_hash, str)
        or not service_environmental_proof_hash
    ):
        service_environmental_proof_hash = None

    backup_artifact_hash = None
    if service_status == "backed_up":
        backup_artifact_hash = _cemu_backup_create_artifact_hash(
            original_relative_path=service_result.get("original_relative_path"),
            backup_relative_path=service_result.get("backup_relative_path"),
            metadata_relative_path=service_result.get("metadata_relative_path"),
            sha256_before=service_result.get("sha256_before"),
            bytes_copied=service_result.get("bytes_copied"),
            environmental_proof_hash=service_environmental_proof_hash,
        )

    fingerprints = {
        "preview_fingerprint": recomputed_preview_fingerprint,
        "target_identity_hash": recomputed_target_identity_hash,
        "environmental_proof_hash": service_environmental_proof_hash,
        "current_hash": preview_fingerprints.get("current_hash"),
        "backup_artifact_hash": backup_artifact_hash,
    }
    warnings = list(service_result.get("warnings") or [])

    if service_status == "backed_up":
        backup_artifact = {
            "config_kind": (service_result.get("chosen_candidate") or {}).get(
                "config_kind"
            ),
            "original_relative_path": service_result.get("original_relative_path"),
            "backup_relative_path": service_result.get("backup_relative_path"),
            "metadata_relative_path": service_result.get("metadata_relative_path"),
            "sha256_before": service_result.get("sha256_before"),
            "bytes_copied": service_result.get("bytes_copied"),
            "created_at": _cemu_backup_create_read_created_at(
                drive_root,
                service_result.get("metadata_relative_path"),
            ),
        }
    elif service_status == "metadata_write_error":
        backup_artifact = None
    else:
        backup_artifact = None

    return JSONResponse(
        status_code=_cemu_backup_create_http_status(service_status),
        content={
            "success": service_status == "backed_up",
            "route_status": _cemu_backup_create_route_status(service_status),
            "service_status": service_status,
            "correlation_id": correlation_id,
            "supplied_preview_fingerprint": body["preview_fingerprint"],
            "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
            "supplied_target_identity_hash": body["target_identity_hash"],
            "recomputed_target_identity_hash": recomputed_target_identity_hash,
            "backup_artifact": backup_artifact,
            "fingerprints": fingerprints,
            "apply_authority": {
                "required_confirmation_phrase_for_future_apply": "APPLY CEMU CONTROLLER PROFILE",
                "note": (
                    "This route does not accept the Apply phrase. "
                    "Apply is a separate operator-gated route."
                ),
            },
            "warnings": warnings,
            "safety": safety,
            "next_recommended_action": (
                "operator_keeps_metadata_relative_path_for_apply_or_restore"
            ),
        },
    )


# Cemu controller-profile preview route

@router.post("/cemu/controller-profile/proposed-config")
async def cemu_controller_profile_proposed_config(
    request: Request,
    payload: Any = Body(default_factory=dict),
) -> Dict[str, Any]:
    """Return backend-generated proposed Cemu controllerProfile diff and hash."""
    _require_cemu_controller_profile_read_route_gate(request)
    body = _cemu_controller_profile_proposed_config_body(payload)
    body["intent"] = _cemu_backend_owned_renderer_intent(request, body["intent"])
    correlation_id = _cemu_controller_profile_correlation_id(request, body)

    drive_root = _cemu_controller_profile_drive_root()

    safety = _cemu_controller_profile_proposed_config_route_safety()
    provenance = _cemu_controller_profile_proposed_config_route_provenance()
    supplied_preview_fingerprint = body["preview_fingerprint"]

    try:
        preview = preview_cemu_controller_config(drive_root)
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content=_cemu_proposed_config_null_payload(
                status="service_error",
                route_status="service_error",
                correlation_id=correlation_id,
                supplied_preview_fingerprint=supplied_preview_fingerprint,
                recomputed_preview_fingerprint=None,
                warnings=[
                    {
                        "source": "route",
                        "code": "service_exception",
                        "reason": (
                            "Cemu preview service raised "
                            f"{type(exc).__name__}: {exc}"
                        ),
                    }
                ],
                safety=safety,
                provenance=provenance,
            ),
        )

    preview_fingerprints = _cemu_controller_profile_preview_fingerprints(
        drive_root,
        preview,
    )
    recomputed_preview_fingerprint = preview_fingerprints["preview_fingerprint"]
    if supplied_preview_fingerprint != recomputed_preview_fingerprint:
        return JSONResponse(
            status_code=409,
            content=_cemu_proposed_config_null_payload(
                status="preview_fingerprint_mismatch",
                route_status="preview_fingerprint_mismatch",
                correlation_id=correlation_id,
                supplied_preview_fingerprint=supplied_preview_fingerprint,
                recomputed_preview_fingerprint=recomputed_preview_fingerprint,
                warnings=[
                    {
                        "source": "route",
                        "code": "preview_fingerprint_mismatch",
                        "reason": (
                            "Supplied preview_fingerprint did not match the "
                            "freshly recomputed Cemu preview fingerprint."
                        ),
                    }
                ],
                safety=safety,
                provenance=provenance,
            ),
        )

    target_relative_path, current_profile_xml_text, target_warning = (
        _cemu_proposed_config_current_profile_text(drive_root, preview)
    )
    if target_warning is not None or current_profile_xml_text is None or target_relative_path is None:
        return JSONResponse(
            status_code=422,
            content=_cemu_proposed_config_null_payload(
                status=(target_warning or {}).get("code", "target_unavailable"),
                route_status=(target_warning or {}).get("code", "target_unavailable"),
                correlation_id=correlation_id,
                supplied_preview_fingerprint=supplied_preview_fingerprint,
                recomputed_preview_fingerprint=recomputed_preview_fingerprint,
                target_relative_path=target_relative_path,
                warnings=[target_warning] if target_warning is not None else [],
                safety=safety,
                provenance=provenance,
            ),
        )

    try:
        renderer_result = render_canonical_to_cemu_profile_preview(
            current_profile_xml_text,
            body["intent"]["renderer_intent"],
            selected_profile_id=body["intent"]["selected_profile_id"],
        )
    except (TypeError, ValueError) as exc:
        return JSONResponse(
            status_code=400,
            content=_cemu_proposed_config_null_payload(
                status="malformed_intent",
                route_status="malformed_intent",
                correlation_id=correlation_id,
                supplied_preview_fingerprint=supplied_preview_fingerprint,
                recomputed_preview_fingerprint=recomputed_preview_fingerprint,
                target_relative_path=target_relative_path,
                warnings=[
                    {
                        "source": "renderer",
                        "code": "malformed_intent",
                        "reason": f"Structured intent could not be rendered: {type(exc).__name__}: {exc}",
                    }
                ],
                safety=safety,
                provenance=provenance,
            ),
        )
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content=_cemu_proposed_config_null_payload(
                status="renderer_error",
                route_status="renderer_error",
                correlation_id=correlation_id,
                supplied_preview_fingerprint=supplied_preview_fingerprint,
                recomputed_preview_fingerprint=recomputed_preview_fingerprint,
                target_relative_path=target_relative_path,
                warnings=[
                    {
                        "source": "renderer",
                        "code": "renderer_exception",
                        "reason": (
                            "Cemu proposed-config renderer raised "
                            f"{type(exc).__name__}: {exc}"
                        ),
                    }
                ],
                safety=safety,
                provenance=provenance,
            ),
        )

    proposed_xml_text = str(renderer_result.get("proposed_xml_text") or "")
    proposed_xml_bytes_count = len(proposed_xml_text.encode("utf-8"))
    if proposed_xml_bytes_count > CEMU_PROPOSED_XML_BYTE_CAP:
        return JSONResponse(
            status_code=422,
            content=_cemu_proposed_config_null_payload(
                status="generated_proposed_xml_too_large",
                route_status="generated_proposed_xml_too_large",
                correlation_id=correlation_id,
                supplied_preview_fingerprint=supplied_preview_fingerprint,
                recomputed_preview_fingerprint=recomputed_preview_fingerprint,
                target_relative_path=target_relative_path,
                warnings=[
                    {
                        "source": "route",
                        "code": "generated_proposed_xml_too_large",
                        "reason": (
                            "Generated proposed XML exceeds the "
                            f"{CEMU_PROPOSED_XML_BYTE_CAP} byte limit."
                        ),
                    }
                ],
                safety=safety,
                provenance=provenance,
            ),
        )

    renderer_status = str(renderer_result.get("status") or "")
    if renderer_status in {"safety_validation_failed", "incomplete_mapping"}:
        return JSONResponse(
            status_code=422,
            content=_cemu_proposed_config_null_payload(
                status="renderer_safety_validation_failed",
                route_status="renderer_safety_validation_failed",
                correlation_id=correlation_id,
                supplied_preview_fingerprint=supplied_preview_fingerprint,
                recomputed_preview_fingerprint=recomputed_preview_fingerprint,
                target_relative_path=target_relative_path,
                warnings=list(renderer_result.get("warnings") or []),
                safety=safety,
                provenance=provenance,
            ),
        )

    if (
        renderer_result.get("live_write_authority") != "none"
        or (renderer_result.get("safety") or {}).get("live_write_authority") != "none"
    ):
        return JSONResponse(
            status_code=500,
            content=_cemu_proposed_config_null_payload(
                status="renderer_safety_metadata_invalid",
                route_status="renderer_safety_metadata_invalid",
                correlation_id=correlation_id,
                supplied_preview_fingerprint=supplied_preview_fingerprint,
                recomputed_preview_fingerprint=recomputed_preview_fingerprint,
                target_relative_path=target_relative_path,
                warnings=[
                    {
                        "source": "renderer",
                        "code": "live_write_authority_not_none",
                        "reason": "Renderer did not return live_write_authority: none.",
                    }
                ],
                safety=safety,
                provenance=provenance,
            ),
        )

    diff = _cemu_controller_profile_proposed_config_diff(
        current_profile_xml_text=current_profile_xml_text,
        proposed_xml_text=proposed_xml_text,
        target_relative_path=target_relative_path,
    )
    warnings = list(renderer_result.get("warnings") or [])
    warnings.extend(_cemu_preview_route_warning_for_preflight(preview))
    warnings.extend(_cemu_preview_current_hash_warning(preview, preview_fingerprints))

    return {
        "success": True,
        "status": "ok",
        "route_status": "ok",
        "renderer_status": renderer_status,
        "correlation_id": correlation_id,
        "preview_fingerprint": recomputed_preview_fingerprint,
        "supplied_preview_fingerprint": supplied_preview_fingerprint,
        "recomputed_preview_fingerprint": recomputed_preview_fingerprint,
        "target_relative_path": target_relative_path,
        # Raw proposed XML stays backend-only. The browser reviews the
        # unified diff and proposed hash; apply-plan/server-side flows
        # regenerate XML from structured intent instead of trusting echoed XML.
        "proposed_hash": renderer_result.get("proposed_hash"),
        "unified_diff": diff["unified_diff"],
        "unified_diff_lines": diff["unified_diff_lines"],
        "changed_keys": list(renderer_result.get("changed_keys") or []),
        "changed_controls": list(renderer_result.get("changed_controls") or []),
        "mapping_coverage": renderer_result.get("mapping_coverage"),
        "warnings": warnings,
        "safety": safety,
        "provenance": provenance,
        "next_recommended_action": "operator_reviews_backend_generated_proposed_config",
    }


@router.post("/cemu/controller-profile/preview")
async def cemu_controller_profile_preview(
    request: Request,
    payload: Any = Body(default_factory=dict),
) -> Dict[str, Any]:
    """Return a read-only Cemu controller-profile preview."""
    _require_cemu_controller_profile_read_route_gate(request)
    body = _cemu_controller_profile_preview_body(payload)
    correlation_id = _cemu_controller_profile_correlation_id(request, body)

    drive_root = _cemu_controller_profile_drive_root()

    safety = _cemu_controller_profile_preview_route_safety()

    try:
        preview = preview_cemu_controller_config(drive_root)
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "route_status": "service_error",
                "service_status": "service_error",
                "correlation_id": correlation_id,
                "chosen_candidate_relative_path": None,
                "config_kind": None,
                "preview": {},
                "fingerprints": {
                    "preview_fingerprint": None,
                    "current_hash": None,
                    "target_identity_hash": None,
                    "environmental_proof_hash": None,
                    "proposed_hash": None,
                    "diff_hash": None,
                },
                "warnings": [
                    {
                        "source": "route",
                        "code": "service_exception",
                        "reason": (
                            "Cemu preview service raised "
                            f"{type(exc).__name__}: {exc}"
                        ),
                    }
                ],
                "safety": safety,
                "next_recommended_action": "operator_reviews_preview_before_apply_plan",
            },
        )

    chosen_candidate = preview.get("chosen_candidate")
    if not isinstance(chosen_candidate, Mapping):
        chosen_candidate = None

    chosen_candidate_relative_path = None
    config_kind = None
    if chosen_candidate is not None:
        raw_relative_path = chosen_candidate.get("relative_path")
        raw_config_kind = chosen_candidate.get("config_kind")
        if isinstance(raw_relative_path, str):
            chosen_candidate_relative_path = raw_relative_path
        if isinstance(raw_config_kind, str):
            config_kind = raw_config_kind

    fingerprints = _cemu_controller_profile_preview_fingerprints(
        drive_root,
        preview,
    )
    warnings = list(preview.get("warnings") or [])
    warnings.extend(_cemu_preview_route_warning_for_preflight(preview))
    warnings.extend(_cemu_preview_current_hash_warning(preview, fingerprints))
    user_profile_id = body.get("user_profile_id")
    requested_device_id = body.get("device_id")
    binding = _manager(request).cemu_profile_binding(
        user_profile_id=user_profile_id if isinstance(user_profile_id, str) else None,
        device_id=requested_device_id if isinstance(requested_device_id, str) else None,
    )
    controller_binding = binding.get("controller_binding")
    controller_binding = (
        controller_binding if isinstance(controller_binding, Mapping) else {}
    )
    resolved_device_id = str(controller_binding.get("device_id") or "").strip()
    validated_device_id = (
        resolved_device_id
        if isinstance(requested_device_id, str)
        and resolved_device_id == requested_device_id
        else None
    )
    blockers = list(binding.get("blockers") or [])
    if requested_device_id is None and not any(
        blocker.get("code") == "device_selection_required"
        for blocker in blockers
        if isinstance(blocker, Mapping)
    ):
        blockers.append(
            {
                "code": "device_selection_required",
                "reason": "Select a currently connected Controller Wizard gamepad before applying Cemu configuration.",
            }
        )
    elif requested_device_id is not None and validated_device_id is None and not any(
        blocker.get("code") == "controller_device_changed"
        for blocker in blockers
        if isinstance(blocker, Mapping)
    ):
        blockers.append(
            {
                "code": "controller_device_changed",
                "reason": "The selected controller is no longer the reviewed live device.",
            }
        )
    warnings.extend(
        {
            "source": "controller_binding",
            "code": str(blocker.get("code") or "binding_blocked"),
            "reason": str(blocker.get("reason") or "Cemu controller binding is blocked."),
        }
        for blocker in blockers
    )

    return {
        "success": True,
        "route_status": "ok",
        "service_status": preview.get("status"),
        "correlation_id": correlation_id,
        "chosen_candidate_relative_path": chosen_candidate_relative_path,
        "config_kind": config_kind,
        "preview": _cemu_public_preview_envelope(preview),
        "fingerprints": fingerprints,
        "safe_to_apply": (
            binding.get("safe_to_apply") is True
            and validated_device_id is not None
        ),
        "device_id": validated_device_id,
        "user_profile_id": binding.get("user_profile_id"),
        "controller_profile_id": binding.get("controller_profile_id"),
        "controller_profile_name": binding.get("controller_profile_name"),
        "controller_binding": binding.get("controller_binding"),
        "controller_binding_fingerprint": binding.get("controller_binding_fingerprint"),
        "mapping_coverage": binding.get("mapping_coverage"),
        "game_profile_overrides": binding.get("game_profile_overrides") or [],
        "blockers": blockers,
        "warnings": warnings,
        "safety": safety,
        "next_recommended_action": "operator_reviews_preview_before_apply_plan",
    }


# Cemu controller-profile backup enumeration route

@router.post("/cemu/controller-profile/backups/list")
async def cemu_controller_profile_backups_list(
    request: Request,
    payload: Dict[str, Any] = Body(default_factory=dict),
) -> Dict[str, Any]:
    """Return read-only Cemu controller-profile backup summaries."""
    _require_cemu_controller_profile_read_route_gate(request)
    correlation_id = _cemu_controller_profile_correlation_id(
        request,
        payload,
    )
    body = _cemu_controller_profile_backup_list_body(payload)

    drive_root = _cemu_controller_profile_drive_root()

    safety = {
        "route_gate": CEMU_CONTROLLER_PROFILE_ROUTE_GATE,
        "route_read_only": True,
        "writes_live_config": False,
        "creates_backup": False,
        "appends_log": False,
        "requires_diagnostic_mode": False,
        "requires_regular_chat": True,
        "requires_scope": "state",
        "expands_live_write_domain_ids": False,
    }

    try:
        backup_list = list_cemu_controller_config_backups(
            drive_root,
            config_kind=body["config_kind"],
            include_pre_restore=body["include_pre_restore"],
            limit=body["limit"],
        )
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "route_status": "service_error",
                "service_status": "service_error",
                "correlation_id": correlation_id,
                "backup_root_relative": ".aa/backups/cemu",
                "total_found": 0,
                "returned_count": 0,
                "backups": [],
                "warnings": [
                    {
                        "source": "route",
                        "code": "service_exception",
                        "reason": (
                            "Cemu backup enumeration service raised "
                            f"{type(exc).__name__}: {exc}"
                        ),
                    }
                ],
                "safety": safety,
                "next_recommended_action": "operator_reviews_backup_list_before_restore",
            },
        )

    return {
        "success": True,
        "route_status": "ok",
        "service_status": backup_list.get("status"),
        "correlation_id": correlation_id,
        "backup_root_relative": backup_list.get("backup_root_relative") or ".aa/backups/cemu",
        "total_found": backup_list.get("total_found", 0),
        "returned_count": backup_list.get("returned_count", 0),
        "backups": [
            _cemu_public_backup_row(backup)
            for backup in backup_list.get("backups") or []
        ],
        "warnings": list(backup_list.get("warnings") or []),
        "safety": safety,
        "next_recommended_action": "operator_reviews_backup_list_before_restore",
    }


@router.post("/restore/{emulator}")
async def restore_emulator(
    emulator: str,
    request: Request,
    payload: RestoreRequest = Body(default_factory=RestoreRequest),
):
    """Restore a single emulator from defaults (CW-06)."""
    require_scope(request, "config" if not payload.dry_run else "state")
    if not payload.dry_run:
        reject_voice_write(request, "console_wizard.restore_emulator")
    manager = _manager(request)
    if not payload.dry_run:
        if not payload.confirmed or not payload.preview_fingerprint:
            raise HTTPException(status_code=409, detail="A reviewed restore preview and explicit confirmation are required.")
        current_preview = manager.restore_emulator(emulator, dry_run=True)
        if manager.preview_fingerprint(context=f"restore:{emulator}", results=current_preview) != payload.preview_fingerprint:
            raise HTTPException(status_code=409, detail="Restore preview is stale. Refresh preview before restoring.")
    result = manager.restore_emulator(emulator, dry_run=payload.dry_run)
    if payload.dry_run:
        result["preview_fingerprint"] = manager.preview_fingerprint(context=f"restore:{emulator}", results=result)
    return result


@router.post("/restore-all")
async def restore_all(
    request: Request,
    payload: RestoreRequest = Body(default_factory=RestoreRequest),
):
    """Restore all emulators from defaults (CW-07)."""
    require_scope(request, "config" if not payload.dry_run else "state")
    if not payload.dry_run:
        reject_voice_write(request, "console_wizard.restore_all")
    manager = _manager(request)
    if not payload.dry_run:
        if not payload.confirmed or not payload.preview_fingerprint:
            raise HTTPException(status_code=409, detail="A reviewed restore preview and explicit confirmation are required.")
        current_preview = manager.restore_all(dry_run=True)
        if manager.preview_fingerprint(context="restore-all", results=current_preview) != payload.preview_fingerprint:
            raise HTTPException(status_code=409, detail="Restore preview is stale. Refresh preview before restoring.")
    results = manager.restore_all(dry_run=payload.dry_run)
    response = {"dry_run": payload.dry_run, "results": results}
    if payload.dry_run:
        response["preview_fingerprint"] = manager.preview_fingerprint(context="restore-all", results=results)
    return response


@router.post("/sync-from-chuck")
async def sync_from_chuck(
    request: Request,
    payload: SyncRequest = Body(default_factory=SyncRequest),
):
    """Retire the Chuck subset writer. Configure All is the only customer door."""

    return JSONResponse(
        status_code=409,
        content={
            "status": "blocked",
            "code": "legacy_batch_disabled",
            "message": "Use Configure All Wizard Targets instead.",
        },
    )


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


# WIZ AI Chat
