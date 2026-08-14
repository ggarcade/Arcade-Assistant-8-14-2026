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
from backend.services import audit_log
from backend.services.blinky_service import BlinkyService
from backend.services.led_engine.led_channel_mapping_service import LEDChannelMappingService
from backend.services.led_transaction import transactional_write_set

logger = logging.getLogger(__name__)

DEFAULT_DEVICE_ID = "ledwiz_0"
DEFAULT_TOTAL_OUTPUTS = 96
PORTS_PER_LED_WIZ = 32
DEFAULT_PLAYER_COUNT = 4
DEFAULT_BLINK_INTENSITY = 48
DEFAULT_BLINK_MS = 400
DEFAULT_BLINK_GAP_SECONDS = 0.3
MUTATION_BUSY_MESSAGE = "Another LEDBlinky command or configuration mutation is active"
PULSE_BUSY_RETRY_ATTEMPTS = 3
PULSE_BUSY_RETRY_DELAY_SECONDS = 0.05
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
    ready_to_finish: bool = False
    error: str = ""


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
    ready_to_finish: bool = False
    error: str = ""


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

    @staticmethod
    def _snapshot_finish_files(paths: List[Path]) -> Dict[Path, Optional[bytes]]:
        return {
            Path(path).resolve(): Path(path).read_bytes() if Path(path).exists() else None
            for path in paths
        }

    @staticmethod
    def _restore_finish_files(
        drive_root: Path,
        snapshots: Dict[Path, Optional[bytes]],
    ) -> List[str]:
        """Restore exact pre-Finish bytes after any coordinated stage fails."""

        root = Path(drive_root).resolve()
        writes: List[Dict[str, Any]] = []
        remove_after: List[Path] = []
        restored: List[str] = []

        for target, before in snapshots.items():
            resolved = Path(target).resolve()
            if resolved != root and root not in resolved.parents:
                raise RuntimeError(f"Calibration rollback target escaped drive root: {resolved}")
            current = resolved.read_bytes() if resolved.exists() else None
            if current == before:
                continue
            if before is None:
                remove_after.append(resolved)
                continue
            writes.append(
                {
                    "target_path": resolved,
                    "expected_before": current,
                    "payload": before,
                }
            )

        if writes:
            transaction = transactional_write_set(
                drive_root=root,
                writes=writes,
                audit_entry={
                    "scope": "led_calibration",
                    "action": "led_calibration_finish_rollback",
                },
            )
            restored.extend(transaction.get("targets") or [])

        removed: List[str] = []
        for target in remove_after:
            target.unlink(missing_ok=True)
            if target.exists():
                raise RuntimeError(f"Calibration rollback could not remove new file: {target}")
            relative = str(target.relative_to(root)).replace("\\", "/")
            restored.append(relative)
            removed.append(relative)
        if removed:
            audit_log.append_strict(
                {
                    "scope": "led_calibration",
                    "action": "led_calibration_finish_rollback_remove_new_files",
                    "targets": removed,
                },
                drive_root=root,
            )

        return restored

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

        review_ready = (
            cls._session.is_active
            and cls._session.ready_to_finish
            and cls._session_has_complete_coverage()
        )
        if review_ready or cls._session_is_complete():
            completed_outputs = cls._session.total_ports
        else:
            completed_outputs = max(
                0,
                min(cls._session.current_port - 1, cls._session.total_ports - 1),
            )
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
            ready_to_finish=review_ready,
            error=cls._session.error,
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
        new_controller_ids = {
            BlinkyService.normalize_controller_id(value)
            for value in (clean_device_ids or [clean_device_id])
        }
        await cls._stop_blinking(
            controller_ids=sorted(set(cls._session_controller_ids()) | new_controller_ids)
        )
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
            ready_to_finish=False,
            error="",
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
        if cls._session.ready_to_finish:
            raise ValueError(
                "Calibration is ready to review. Go back or choose Finish & Save."
            )
        cls._raise_if_hardware_error()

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
        try:
            await cls._advance_or_finish(request=request)
        except Exception:
            cls._session.mappings.pop(port_key, None)
            raise
        return cls._session

    @classmethod
    async def skip_port(cls, request: Optional[Request] = None) -> CalibrationSession:
        """Skip the current output when no LED is visible or it is intentionally unused."""

        if not cls._session.is_active:
            if cls._session_is_complete():
                return cls._session
            raise ValueError("No active calibration session")
        if cls._session.ready_to_finish:
            raise ValueError(
                "Calibration is ready to review. Go back or choose Finish & Save."
            )
        cls._raise_if_hardware_error()

        port = int(cls._session.current_port)
        if port not in cls._session.skipped_ports:
            cls._session.skipped_ports.append(port)
        logger.info("[Calibration] Skipped output %s", port)
        try:
            await cls._advance_or_finish(request=request)
        except Exception:
            if port in cls._session.skipped_ports:
                cls._session.skipped_ports.remove(port)
            raise
        return cls._session

    @classmethod
    async def back_one_output(
        cls,
        *,
        token: str,
        expected_current_port: int,
        expected_ready_to_finish: bool,
    ) -> CalibrationSession:
        """Discard the latest in-memory answer and pulse that output again."""

        if not cls._session.is_active:
            raise ValueError("No active calibration session")
        if str(token or "") != cls._session.token:
            raise ValueError(
                "Calibration session changed before Back was applied. Refresh the wizard and try again."
            )
        if int(expected_current_port) != cls._session.current_port:
            raise ValueError(
                "Calibration output changed before Back was applied. Refresh the wizard and try again."
            )
        if bool(expected_ready_to_finish) != cls._session.ready_to_finish:
            raise ValueError(
                "Calibration review state changed before Back was applied. Refresh the wizard and try again."
            )
        cls._raise_if_hardware_error()

        target_port = (
            cls._session.current_port
            if cls._session.ready_to_finish
            else cls._session.current_port - 1
        )
        if target_port < 1:
            raise ValueError("Already at the first calibration output")

        port_key = str(target_port)
        has_mapping = port_key in cls._session.mappings
        has_skip = target_port in cls._session.skipped_ports
        if has_mapping == has_skip:
            raise ValueError(
                "Calibration history is inconsistent. Cancel without saving and restart calibration."
            )

        await cls._stop_blinking()
        previous_port = cls._session.current_port
        previous_ready = cls._session.ready_to_finish
        previous_mappings = dict(cls._session.mappings)
        previous_skips = list(cls._session.skipped_ports)

        cls._session.mappings.pop(port_key, None)
        if has_skip:
            cls._session.skipped_ports.remove(target_port)
        cls._session.current_port = target_port
        cls._session.ready_to_finish = False

        try:
            await cls._start_blinking(target_port)
        except Exception:
            cls._session.current_port = previous_port
            cls._session.ready_to_finish = previous_ready
            cls._session.mappings = previous_mappings
            cls._session.skipped_ports = previous_skips
            raise

        logger.info("[Calibration] Returned to output %s", target_port)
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

        if not cls._session.is_active:
            raise ValueError("No active calibration session")
        cls._raise_if_hardware_error()
        if not cls._session.ready_to_finish or not cls._session_has_complete_coverage():
            raise ValueError(
                "Calibration is not ready to save. Complete every output, then review the mapping."
            )
        await cls._stop_blinking()

        resolved_drive_root = cls._resolve_drive_root(request=request, drive_root=drive_root)
        service = cls._mapping_service(request=request, drive_root=resolved_drive_root)
        document = cls._document_from_session(service)
        preview_result = service.preview(document)
        from backend.services.led_blinky_translator import LEDBlinkyTranslator
        from backend.services.led_native_integration import LEDNativeIntegrationService

        native_service = LEDNativeIntegrationService(resolved_drive_root)
        snapshots = cls._snapshot_finish_files(
            [
                resolved_drive_root / LEDChannelMappingService.RELATIVE_PATH,
                LEDBlinkyTranslator.xml_path(resolved_drive_root),
                native_service.launchbox_settings,
            ]
        )

        try:
            native_integration = native_service.ensure_launchbox_integration()
            if not native_integration.get("ready"):
                raise RuntimeError(
                    native_integration.get("error")
                    or "LaunchBox LEDBlinky integration was not ready after configuration"
                )

            apply_result = service.apply(
                document,
                dry_run=False,
                request=request,
                preview=preview_result,
            )
            export_result = LEDBlinkyTranslator.translate(drive_root=resolved_drive_root)
            if not export_result.get("success"):
                raise RuntimeError(
                    export_result.get("error") or "LEDBlinky InputMap export failed"
                )
            validation_result = LEDBlinkyTranslator.validate_xml(drive_root=resolved_drive_root)
            if not validation_result.get("valid"):
                raise RuntimeError(
                    validation_result.get("error") or "LEDBlinky InputMap validation failed"
                )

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
        except Exception as exc:
            try:
                restored = cls._restore_finish_files(resolved_drive_root, snapshots)
            except Exception as rollback_exc:
                cls._session.error = (
                    "Recovery required. Calibration Finish failed and exact file recovery "
                    f"could not be verified: {rollback_exc}"
                )
                logger.critical("[Calibration] %s", cls._session.error, exc_info=True)
                raise RuntimeError(cls._session.error) from exc

            logger.error(
                "[Calibration] Finish failed; restored %s: %s",
                restored or "unchanged files",
                exc,
            )
            raise RuntimeError(
                "Calibration was not saved. Every changed file was restored. "
                f"Review remains available: {exc}"
            ) from exc

        files_touched = [apply_result.get("target_file")]
        if backup_path:
            files_touched.append(backup_path)
        if export_result.get("xml_path"):
            files_touched.append(export_result["xml_path"])
        if export_result.get("backup_path"):
            files_touched.append(export_result["backup_path"])

        cls._session.is_active = False
        cls._session.ready_to_finish = False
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
        cls._raise_if_hardware_error()
        if cls._session.current_port >= cls._session.total_ports:
            cls._session.ready_to_finish = True
            logger.info(
                "[Calibration] All %s outputs recorded; awaiting explicit review and save",
                cls._session.total_ports,
            )
            return
        cls._session.current_port += 1
        await cls._start_blinking(cls._session.current_port)

    @classmethod
    def _output_address(cls, global_port: int) -> tuple[str, int, int]:
        """Resolve a 1-based LEDBlinky output to controller ID and local port."""

        port = max(1, int(global_port))
        if not cls._session.device_ids:
            controller_id = BlinkyService.normalize_controller_id(cls._session.device_id)
            return cls._session.device_id, port, controller_id

        ports_per_device = max(1, int(cls._session.ports_per_device))
        board_offset = min((port - 1) // ports_per_device, len(cls._session.device_ids) - 1)
        local_port = ((port - 1) % ports_per_device) + 1
        device_id = cls._session.device_ids[board_offset]
        controller_id = BlinkyService.normalize_controller_id(device_id, board_offset + 1)
        return device_id, local_port, controller_id

    @classmethod
    def _session_controller_ids(cls) -> List[int]:
        """Return every LED-Wiz controller addressed by this session."""

        device_ids = cls._session.device_ids or [cls._session.device_id]
        return sorted({
            BlinkyService.normalize_controller_id(value)
            for value in device_ids
        })

    @classmethod
    def _session_is_complete(cls) -> bool:
        return not cls._session.is_active and cls._session_has_complete_coverage()

    @classmethod
    def _session_has_complete_coverage(cls) -> bool:
        if cls._session.error or cls._session.current_port != cls._session.total_ports:
            return False

        try:
            mapped_ports = {int(port) for port in cls._session.mappings}
        except (TypeError, ValueError):
            return False
        skipped_ports = set(cls._session.skipped_ports)
        expected_ports = set(range(1, cls._session.total_ports + 1))

        return (
            len(mapped_ports) == len(cls._session.mappings)
            and len(skipped_ports) == len(cls._session.skipped_ports)
            and mapped_ports.isdisjoint(skipped_ports)
            and mapped_ports | skipped_ports == expected_ports
        )

    @classmethod
    def _raise_if_hardware_error(cls) -> None:
        if cls._session.error:
            raise ValueError(cls._session.error)

    @classmethod
    async def _record_output_failure(
        cls,
        *,
        global_port: int,
        local_port: int,
        board_index: int,
        phase: str,
        reason: str,
    ) -> None:
        """Fail safe, preserve the error, and leave the wizard on this output."""

        cls._session.error = (
            f"Calibration output {global_port} failed during {phase}: {reason}. "
            "Fail-safe OFF and all-board clear are in progress. "
            "The wizard remains on this output."
        )
        logger.error("[Calibration] %s", cls._session.error)

        try:
            targeted_off = await BlinkyService.set_port(
                port=local_port,
                intensity=0,
                controller_id=board_index,
            )
        except Exception as exc:  # pragma: no cover - defensive hardware guard
            targeted_off = {"success": False, "message": str(exc)}

        try:
            all_off = await BlinkyService.all_off(
                controller_ids=cls._session_controller_ids()
            )
        except Exception as exc:  # pragma: no cover - defensive hardware guard
            all_off = {"success": False, "message": str(exc)}

        targeted_summary = (
            "succeeded"
            if targeted_off.get("success")
            else f"failed: {targeted_off.get('message') or 'unknown error'}"
        )
        all_off_summary = (
            "succeeded"
            if all_off.get("success")
            else f"failed: {all_off.get('message') or 'unknown error'}"
        )
        cls._session.error = (
            f"Calibration output {global_port} failed during {phase}: {reason}. "
            f"Targeted OFF {targeted_summary}; all-board clear {all_off_summary}. "
            "The wizard remains on this output. Cancel and inspect the LED hardware before restarting."
        )
        logger.error("[Calibration] %s", cls._session.error)

    @classmethod
    async def _start_blinking(cls, port: int):
        """Start a non-blocking background task to pulse the current output."""

        if cls._blink_task and not cls._blink_task.done():
            await cls._stop_blinking()

        cls._blink_task = asyncio.create_task(cls._blink_loop(port))
        logger.debug("[Calibration] Started pulsing output %s", port)

    @classmethod
    async def _set_port_with_busy_retry(
        cls,
        *,
        port: int,
        intensity: int,
        controller_id: int,
    ) -> Dict[str, Any]:
        """Retry only brief shared-lease contention; fail every other error immediately."""

        result: Dict[str, Any] = {"success": False, "message": MUTATION_BUSY_MESSAGE}
        for attempt in range(PULSE_BUSY_RETRY_ATTEMPTS):
            result = await BlinkyService.set_port(
                port=port,
                intensity=intensity,
                controller_id=controller_id,
            )
            if result.get("success"):
                return result
            if str(result.get("message") or "") != MUTATION_BUSY_MESSAGE:
                return result
            if attempt + 1 < PULSE_BUSY_RETRY_ATTEMPTS:
                await asyncio.sleep(PULSE_BUSY_RETRY_DELAY_SECONDS)
        return result

    @classmethod
    async def _stop_blinking(cls, controller_ids: Optional[List[int]] = None):
        """Stop the pulse loop and clear every board used by the session."""

        if cls._blink_task and not cls._blink_task.done():
            cls._blink_task.cancel()
            try:
                await cls._blink_task
            except asyncio.CancelledError:
                pass
        cls._blink_task = None
        try:
            result = await BlinkyService.all_off(
                controller_ids=(
                    list(controller_ids)
                    if controller_ids is not None
                    else cls._session_controller_ids()
                )
            )
        except Exception as exc:
            result = {"success": False, "message": str(exc)}
        if not result.get("success"):
            cls._session.error = (
                "Calibration could not clear every session board: "
                f"{result.get('message') or 'unknown all-off failure'}"
            )
            logger.error("[Calibration] %s", cls._session.error)
            raise RuntimeError(cls._session.error)

    @classmethod
    async def _blink_loop(cls, port: int):
        """Pulse one addressed output with checked, non-overlapping writes."""

        _device_id, local_port, board_index = cls._output_address(port)
        try:
            while (
                cls._session.is_active
                and cls._session.current_port == port
                and not cls._session.error
            ):
                on_result = await cls._set_port_with_busy_retry(
                    port=local_port,
                    intensity=DEFAULT_BLINK_INTENSITY,
                    controller_id=board_index,
                )
                if not on_result.get("success"):
                    await cls._record_output_failure(
                        global_port=port,
                        local_port=local_port,
                        board_index=board_index,
                        phase="ON",
                        reason=on_result.get("message") or "unknown command failure",
                    )
                    return

                await asyncio.sleep(DEFAULT_BLINK_MS / 1000.0)

                off_result = await cls._set_port_with_busy_retry(
                    port=local_port,
                    intensity=0,
                    controller_id=board_index,
                )
                if not off_result.get("success"):
                    await cls._record_output_failure(
                        global_port=port,
                        local_port=local_port,
                        board_index=board_index,
                        phase="OFF",
                        reason=off_result.get("message") or "unknown command failure",
                    )
                    return

                await asyncio.sleep(DEFAULT_BLINK_GAP_SECONDS)
        except asyncio.CancelledError:
            # The parent _stop_blinking task owns the checked all-board clear.
            # Issuing OFF here would contend with that parent's mutation lease.
            raise
        except Exception as exc:
            await cls._record_output_failure(
                global_port=port,
                local_port=local_port,
                board_index=board_index,
                phase="hardware command",
                reason=str(exc),
            )


