"""LED Blinky output-first calibration wizard.

The wizard blinks one LED output at a time. The operator identifies the
physical LED using cabinet input or the screen map. Global LEDBlinky output
numbers are translated to the correct LED-Wiz board and local channel.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Request
from pydantic import BaseModel, Field

from backend.constants.paths import Paths
from backend.services.blinky_service import BlinkyService
from backend.services.led_engine.led_channel_mapping_service import LEDChannelMappingService

logger = logging.getLogger(__name__)

DEFAULT_DEVICE_ID = "ledwiz_0"
DEFAULT_TOTAL_OUTPUTS = 96
PORTS_PER_LED_WIZ = 32
DEFAULT_PLAYER_COUNT = 4
DEFAULT_BLINK_INTENSITY = 48
DEFAULT_BLINK_MS = 400
DEFAULT_BLINK_GAP_SECONDS = 0.3
RGB_COMPONENTS = ("red", "green", "blue")


class LEDMappingEntry(BaseModel):
    """One learned logical-to-output assignment."""

    logical_id: str
    color_component: str
    channel: int
    device_id: str = DEFAULT_DEVICE_ID
    description: str = ""
    mapped_at: str = Field(default_factory=lambda: datetime.now().isoformat())


class CalibrationSession(BaseModel):
    """State of the current LED output calibration wizard."""

    is_active: bool = False
    token: str = ""
    current_port: int = 1
    total_ports: int = DEFAULT_TOTAL_OUTPUTS
    player_count: int = DEFAULT_PLAYER_COUNT
    device_id: str = DEFAULT_DEVICE_ID
    device_ids: List[str] = Field(default_factory=list)
    ports_per_device: int = PORTS_PER_LED_WIZ
    mappings: Dict[str, LEDMappingEntry] = Field(default_factory=dict)
    started_at: str = ""
    skipped_ports: List[int] = Field(default_factory=list)
    duplicate_reassignments: List[Dict[str, Any]] = Field(default_factory=list)


class CalibrationStatus(BaseModel):
    """Response model for calibration status."""

    is_active: bool
    current_port: int
    total_ports: int
    mapped_count: int
    skipped_count: int
    progress_percent: float
    device_id: str = DEFAULT_DEVICE_ID
    current_device_id: str = DEFAULT_DEVICE_ID
    current_local_port: int = 1
    current_board_index: int = 1
    board_count: int = 1
    duplicate_reassignments: List[Dict[str, Any]] = Field(default_factory=list)


class LEDCalibrationService:
    """Singleton service for LED Blinky output-first calibration."""

    _session: CalibrationSession = CalibrationSession()
    _blink_task: Optional[asyncio.Task] = None

    @classmethod
    def _log_file_path(cls, drive_root: Optional[Path] = None) -> Path:
        root = Path(drive_root) if drive_root is not None else Paths.drive_root()
        return root / ".aa" / "logs" / "changes.jsonl"

    @classmethod
    def _resolve_drive_root(
        cls,
        request: Optional[Request] = None,
        drive_root: Optional[Path] = None,
    ) -> Path:
        if drive_root is not None:
            return Path(drive_root)
        if request is not None and hasattr(request.app.state, "drive_root"):
            return Path(request.app.state.drive_root)
        return Paths.drive_root()

    @classmethod
    def _resolve_manifest(cls, request: Optional[Request] = None) -> Dict[str, Any]:
        if request is not None:
            manifest = getattr(request.app.state, "manifest", None)
            if isinstance(manifest, dict):
                return manifest
        return {"sanctioned_paths": ["configs", "configs/ledblinky", "logs", "backups"]}

    @classmethod
    def _mapping_service(
        cls,
        *,
        request: Optional[Request] = None,
        drive_root: Optional[Path] = None,
    ) -> LEDChannelMappingService:
        resolved_drive_root = cls._resolve_drive_root(request=request, drive_root=drive_root)
        return LEDChannelMappingService(resolved_drive_root, cls._resolve_manifest(request))

    @classmethod
    def _document_from_session(cls, service: LEDChannelMappingService) -> Dict[str, Any]:
        document = service.load_document()
        for entry in cls._session.mappings.values():
            storage_id = f"{entry.logical_id}.{entry.color_component}"
            document = service.set_mapping(
                storage_id,
                entry.device_id,
                entry.channel,
                document=document,
            )
        return document

    @classmethod
    async def _log_finish_event(
        cls,
        *,
        request: Optional[Request],
        drive_root: Path,
        backup_path: Optional[str],
        mapped_count: int,
        skipped_count: int,
        export_result: Optional[dict],
        target_file: str,
    ) -> None:
        log_path = cls._log_file_path(drive_root)

        def _write_log() -> None:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            entry = {
                "timestamp": datetime.now().isoformat(),
                "scope": "led_calibration",
                "action": "led_calibration_finish",
                "target_file": target_file,
                "backup_path": backup_path,
                "mapped_count": mapped_count,
                "skipped_count": skipped_count,
                "export_success": bool((export_result or {}).get("success")),
                "export_path": (export_result or {}).get("xml_path"),
                "device": request.headers.get("x-device-id", "unknown") if request is not None else "unknown",
                "panel": request.headers.get("x-panel", "unknown") if request is not None else "unknown",
            }
            with log_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, sort_keys=True) + "\n")

        await asyncio.to_thread(_write_log)

    @classmethod
    def get_status(cls) -> CalibrationStatus:
        """Return current calibration wizard status."""

        completed_outputs = max(0, min(cls._session.current_port - 1, cls._session.total_ports))
        progress = (
            round(completed_outputs / cls._session.total_ports * 100, 1)
            if cls._session.total_ports > 0
            else 0
        )
        current_device_id, current_local_port, current_board_index = cls._output_address(
            min(cls._session.current_port, cls._session.total_ports)
        )
        return CalibrationStatus(
            is_active=cls._session.is_active,
            current_port=cls._session.current_port,
            total_ports=cls._session.total_ports,
            mapped_count=len(cls._session.mappings),
            skipped_count=len(cls._session.skipped_ports),
            progress_percent=progress,
            device_id=cls._session.device_id,
            current_device_id=current_device_id,
            current_local_port=current_local_port,
            current_board_index=current_board_index,
            board_count=max(1, len(cls._session.device_ids)),
            duplicate_reassignments=list(cls._session.duplicate_reassignments),
        )

    @classmethod
    async def start_wizard(
        cls,
        total_ports: int = DEFAULT_TOTAL_OUTPUTS,
        player_count: int = DEFAULT_PLAYER_COUNT,
        device_id: str = DEFAULT_DEVICE_ID,
        device_ids: Optional[List[str]] = None,
        ports_per_device: int = PORTS_PER_LED_WIZ,
    ) -> CalibrationSession:
        """Start a new output-first calibration wizard session."""

        bounded_total = max(1, min(int(total_ports), 256))
        bounded_players = max(1, min(int(player_count), 4))
        clean_device_id = str(device_id or DEFAULT_DEVICE_ID).strip() or DEFAULT_DEVICE_ID
        clean_device_ids = [
            str(value).strip()
            for value in (device_ids or [])
            if str(value).strip()
        ]
        bounded_ports_per_device = max(1, min(int(ports_per_device), 256))
        if clean_device_ids:
            bounded_total = min(bounded_total, len(clean_device_ids) * bounded_ports_per_device)
            clean_device_id = clean_device_ids[0]

        frontend_start = await BlinkyService.system_start()
        if not frontend_start.get("success"):
            raise RuntimeError(
                "LEDBlinky frontend session could not start: "
                f"{frontend_start.get('message') or 'unknown vendor process failure'}"
            )
        await cls._stop_blinking()
        cls._session = CalibrationSession(
            is_active=True,
            token=str(uuid.uuid4()),
            current_port=1,
            total_ports=bounded_total,
            player_count=bounded_players,
            device_id=clean_device_id,
            device_ids=clean_device_ids,
            ports_per_device=bounded_ports_per_device,
            mappings={},
            started_at=datetime.now().isoformat(),
            skipped_ports=[],
            duplicate_reassignments=[],
        )

        logger.info(
            "[Calibration] Started LED output wizard: outputs=%s players=%s devices=%s",
            bounded_total,
            bounded_players,
            clean_device_ids or [clean_device_id],
        )
        await cls._start_blinking(1)
        return cls._session

    @classmethod
    async def confirm_mapping(
        cls,
        logical_id: str,
        description: str = "",
        request: Optional[Request] = None,
    ) -> CalibrationSession:
        """Assign the current blinking output to the clicked logical control."""

        if not cls._session.is_active:
            raise ValueError("No active calibration session")

        normalized_logical = str(logical_id or "").strip().lower()
        if not normalized_logical:
            raise ValueError("logical_id is required")

        port = int(cls._session.current_port)
        port_key = str(port)
        device_id, local_port, board_index = cls._output_address(port)

        existing_components = [
            entry.color_component
            for entry in cls._session.mappings.values()
            if entry.logical_id == normalized_logical
        ]
        if len(existing_components) >= len(RGB_COMPONENTS):
            raise ValueError(f"{normalized_logical} already has red, green, and blue outputs mapped")
        color_component = RGB_COMPONENTS[len(existing_components)]

        cls._session.mappings[port_key] = LEDMappingEntry(
            logical_id=normalized_logical,
            color_component=color_component,
            channel=local_port,
            device_id=device_id,
            description=description or (
                f"Output {port} mapped to LED-Wiz board {board_index}, port {local_port}"
            ),
        )

        logger.info(
            "[Calibration] Output %s (%s channel %s) -> %s.%s",
            port,
            device_id,
            local_port,
            normalized_logical,
            color_component,
        )
        await cls._advance_or_finish(request=request)
        return cls._session

    @classmethod
    async def skip_port(cls, request: Optional[Request] = None) -> CalibrationSession:
        """Skip the current output when no LED is visible or it is intentionally unused."""

        if not cls._session.is_active:
            raise ValueError("No active calibration session")

        port = int(cls._session.current_port)
        if port not in cls._session.skipped_ports:
            cls._session.skipped_ports.append(port)
        logger.info("[Calibration] Skipped output %s", port)
        await cls._advance_or_finish(request=request)
        return cls._session

    @classmethod
    async def preview(
        cls,
        request: Optional[Request] = None,
        drive_root: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Preview the exact led_channels.json diff before applying the wizard."""

        service = cls._mapping_service(request=request, drive_root=drive_root)
        document = cls._document_from_session(service)
        preview_result = service.preview(document)
        return {
            "status": "preview",
            "mapped_count": len(cls._session.mappings),
            "skipped_count": len(cls._session.skipped_ports),
            "target_file": preview_result.target_file,
            "preview": preview_result.response,
            "mappings": {port: entry.model_dump() for port, entry in cls._session.mappings.items()},
            "skipped_ports": list(cls._session.skipped_ports),
            "duplicate_reassignments": list(cls._session.duplicate_reassignments),
        }

    @classmethod
    async def finish(
        cls,
        request: Optional[Request] = None,
        drive_root: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Write led_channels.json, export LEDBlinky XML, validate, and report touched files."""

        await cls._stop_blinking()
        cls._session.is_active = False

        resolved_drive_root = cls._resolve_drive_root(request=request, drive_root=drive_root)
        service = cls._mapping_service(request=request, drive_root=resolved_drive_root)
        document = cls._document_from_session(service)
        preview_result = service.preview(document)
        apply_result = service.apply(
            document,
            dry_run=False,
            request=request,
            preview=preview_result,
        )

        export_result: Dict[str, Any]
        validation_result: Dict[str, Any]
        try:
            from backend.services.led_blinky_translator import LEDBlinkyTranslator

            export_result = LEDBlinkyTranslator.translate(drive_root=resolved_drive_root)
            validation_result = LEDBlinkyTranslator.validate_xml(drive_root=resolved_drive_root)
        except Exception as exc:  # pragma: no cover - defensive hardware-path guard
            logger.error("[Calibration] LEDBlinky export error: %s", exc)
            export_result = {"success": False, "error": str(exc)}
            validation_result = {"valid": False, "error": str(exc)}

        try:
            from backend.services.led_native_integration import LEDNativeIntegrationService

            native_integration = LEDNativeIntegrationService(
                resolved_drive_root
            ).ensure_launchbox_integration()
        except Exception as exc:
            logger.error("[Calibration] LaunchBox LEDBlinky integration error: %s", exc)
            native_integration = {"status": "failed", "ready": False, "error": str(exc)}

        backup_path = apply_result.get("backup_path")
        await cls._log_finish_event(
            request=request,
            drive_root=resolved_drive_root,
            backup_path=backup_path,
            mapped_count=len(cls._session.mappings),
            skipped_count=len(cls._session.skipped_ports),
            export_result=export_result,
            target_file=apply_result.get("target_file") or preview_result.target_file,
        )

        files_touched = [apply_result.get("target_file")]
        if backup_path:
            files_touched.append(backup_path)
        if export_result.get("xml_path"):
            files_touched.append(export_result["xml_path"])
        if export_result.get("backup_path"):
            files_touched.append(export_result["backup_path"])

        return {
            "status": "complete",
            "mapped_count": len(cls._session.mappings),
            "skipped_count": len(cls._session.skipped_ports),
            "target_file": apply_result.get("target_file"),
            "file_path": str(resolved_drive_root / LEDChannelMappingService.RELATIVE_PATH),
            "backup_path": backup_path,
            "preview": preview_result.response,
            "apply": apply_result,
            "export": export_result,
            "validation": validation_result,
            "native_integration": native_integration,
            "files_touched": [value for value in files_touched if value],
            "duplicate_reassignments": list(cls._session.duplicate_reassignments),
        }

    @classmethod
    async def cancel(cls) -> dict:
        """Cancel the active calibration session without writing files."""

        discarded_mappings = len(cls._session.mappings)
        discarded_skips = len(cls._session.skipped_ports)
        await cls._stop_blinking()
        cls._session = CalibrationSession()
        logger.info(
            "[Calibration] Session cancelled and reset: discarded_mappings=%s discarded_skips=%s",
            discarded_mappings,
            discarded_skips,
        )
        return {
            "status": "cancelled",
            "reset": True,
            "current_port": 1,
            "mapped_count": 0,
            "skipped_count": 0,
            "discarded_mappings": discarded_mappings,
            "discarded_skips": discarded_skips,
        }

    @classmethod
    def update_multiplier(cls, value: float):
        """Update the active output trim used by the LED-Wiz shim."""

        from backend.services.led_engine.ledwiz_shim_client import PORT_TRIM

        current_port = cls._session.current_port if cls._session.is_active else 1
        PORT_TRIM[current_port] = float(value)
        logger.info("[Calibration] Updated multiplier for output %s: %.2f", current_port, value)

    @classmethod
    async def _advance_or_finish(cls, request: Optional[Request]) -> None:
        await cls._stop_blinking()
        cls._session.current_port += 1
        if cls._session.current_port > cls._session.total_ports:
            await cls.finish(request=request)
            return
        await cls._start_blinking(cls._session.current_port)

    @classmethod
    def _output_address(cls, global_port: int) -> tuple[str, int, int]:
        """Resolve a 1-based LEDBlinky output to controller ID and local port."""

        port = max(1, int(global_port))
        if not cls._session.device_ids:
            return cls._session.device_id, port, 1

        ports_per_device = max(1, int(cls._session.ports_per_device))
        board_offset = min((port - 1) // ports_per_device, len(cls._session.device_ids) - 1)
        local_port = ((port - 1) % ports_per_device) + 1
        return cls._session.device_ids[board_offset], local_port, board_offset + 1

    @classmethod
    async def _start_blinking(cls, port: int):
        """Start a non-blocking background task to pulse the current output."""

        if cls._blink_task and not cls._blink_task.done():
            cls._blink_task.cancel()
            try:
                await cls._blink_task
            except asyncio.CancelledError:
                pass

        cls._blink_task = asyncio.create_task(cls._blink_loop(port))
        logger.debug("[Calibration] Started blinking output %s", port)

    @classmethod
    async def _stop_blinking(cls):
        """Stop the blink loop and ask LEDBlinky to turn outputs off."""

        if cls._blink_task and not cls._blink_task.done():
            cls._blink_task.cancel()
            try:
                await cls._blink_task
            except asyncio.CancelledError:
                pass
        cls._blink_task = None
        await BlinkyService.all_off()

    @classmethod
    async def _blink_loop(cls, port: int):
        """Continuously pulse one output until the wizard advances or stops."""

        try:
            _device_id, local_port, board_index = cls._output_address(port)
            while True:
                result = await BlinkyService.flash_port(
                    port=local_port,
                    intensity=DEFAULT_BLINK_INTENSITY,
                    duration_ms=DEFAULT_BLINK_MS,
                    controller_id=board_index,
                )
                if not result.get("success"):
                    logger.error(
                        "[Calibration] LEDBlinky rejected board %s port %s: %s",
                        board_index,
                        local_port,
                        result.get("message") or "unknown command failure",
                    )
                    return
                await asyncio.sleep(DEFAULT_BLINK_GAP_SECONDS)
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.error("[Calibration] Blink loop error: %s", exc)
