"""LED Blinky output-first calibration wizard.

The wizard blinks one LED output at a time. The operator identifies the
physical LED by clicking its logical control on the screen map. Encoder input,
button-press detection, and cabinet control services are not part of this flow.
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
DEFAULT_PLAYER_COUNT = 4
DEFAULT_BLINK_INTENSITY = 48
DEFAULT_BLINK_MS = 400
DEFAULT_BLINK_GAP_SECONDS = 0.3


class LEDMappingEntry(BaseModel):
    """One learned logical-to-output assignment."""

    logical_id: str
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
            document = service.set_mapping(
                entry.logical_id,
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
        return CalibrationStatus(
            is_active=cls._session.is_active,
            current_port=cls._session.current_port,
            total_ports=cls._session.total_ports,
            mapped_count=len(cls._session.mappings),
            skipped_count=len(cls._session.skipped_ports),
            progress_percent=progress,
            device_id=cls._session.device_id,
            duplicate_reassignments=list(cls._session.duplicate_reassignments),
        )

    @classmethod
    async def start_wizard(
        cls,
        total_ports: int = DEFAULT_TOTAL_OUTPUTS,
        player_count: int = DEFAULT_PLAYER_COUNT,
        device_id: str = DEFAULT_DEVICE_ID,
    ) -> CalibrationSession:
        """Start a new output-first calibration wizard session."""

        bounded_total = max(1, min(int(total_ports), 256))
        bounded_players = max(1, min(int(player_count), 4))
        clean_device_id = str(device_id or DEFAULT_DEVICE_ID).strip() or DEFAULT_DEVICE_ID

        await cls._stop_blinking()
        cls._session = CalibrationSession(
            is_active=True,
            token=str(uuid.uuid4()),
            current_port=1,
            total_ports=bounded_total,
            player_count=bounded_players,
            device_id=clean_device_id,
            mappings={},
            started_at=datetime.now().isoformat(),
            skipped_ports=[],
            duplicate_reassignments=[],
        )

        logger.info(
            "[Calibration] Started LED output wizard: outputs=%s players=%s device=%s",
            bounded_total,
            bounded_players,
            clean_device_id,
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

        prior_port: Optional[str] = None
        for mapped_port, entry in list(cls._session.mappings.items()):
            if entry.logical_id == normalized_logical and mapped_port != port_key:
                prior_port = mapped_port
                cls._session.mappings.pop(mapped_port, None)
                break

        if prior_port is not None:
            cls._session.duplicate_reassignments.append(
                {
                    "logical_id": normalized_logical,
                    "from_channel": int(prior_port),
                    "to_channel": port,
                    "message": f"{normalized_logical} reassigned from output {prior_port} to output {port}",
                }
            )

        cls._session.mappings[port_key] = LEDMappingEntry(
            logical_id=normalized_logical,
            channel=port,
            device_id=cls._session.device_id,
            description=description or f"Output {port} mapped by LED learn mode",
        )

        logger.info("[Calibration] Output %s -> %s", port, normalized_logical)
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
            "files_touched": [value for value in files_touched if value],
            "duplicate_reassignments": list(cls._session.duplicate_reassignments),
        }

    @classmethod
    async def cancel(cls) -> dict:
        """Cancel the active calibration session without writing files."""

        await cls._stop_blinking()
        cls._session.is_active = False
        logger.info("[Calibration] Session cancelled")
        return {"status": "cancelled"}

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
            while True:
                await BlinkyService.flash_port(
                    port=port,
                    intensity=DEFAULT_BLINK_INTENSITY,
                    duration_ms=DEFAULT_BLINK_MS,
                )
                await asyncio.sleep(DEFAULT_BLINK_GAP_SECONDS)
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.error("[Calibration] Blink loop error: %s", exc)
