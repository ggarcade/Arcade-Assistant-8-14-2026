"""Command handlers for the Fleet Command Agent.

The daemon dispatches Fleet Console command rows to this module. Handlers depend
on local cabinet files, the Fleet API client for SYNC_CONFIG, and Arcade
Assistant's existing update service for update and rollback operations.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import platform
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from fleet import AGENT_VERSION
from fleet.client import FleetApiClient
from fleet.models import AgentConfig, CommandResult, FleetCommand


logger = logging.getLogger(__name__)


@dataclass
class HandlerContext:
    """Runtime objects shared by handlers so command functions stay testable."""

    config: AgentConfig
    client: FleetApiClient
    agent_started_at: datetime


CommandHandler = Callable[[FleetCommand, HandlerContext], CommandResult]


def _plain_error(message: str) -> CommandResult:
    """Create a failed command result with a plain-English error field."""
    return CommandResult(status="failed", result={"error": message})


def _read_json_file(path: Path) -> dict[str, object]:
    """Read an optional JSON file because cabinet metadata is stored locally."""
    try:
        if not path.exists():
            return {}
        loaded_payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read JSON file %s: %s", path, exc)
        return {}

    if isinstance(loaded_payload, dict):
        return loaded_payload
    return {}


def _write_json_file(path: Path, payload: dict[str, object]) -> None:
    """Write JSON atomically so config sync never leaves a partial file behind."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = path.with_suffix(path.suffix + ".tmp")
        temporary_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        temporary_path.replace(path)
    except OSError as exc:
        raise RuntimeError(f"Could not write {path}: {exc}") from exc


def _disk_free_gb(path: Path) -> float:
    """Calculate free disk space because PING and heartbeat report cabinet health."""
    try:
        disk_usage = shutil.disk_usage(path)
    except OSError as exc:
        logger.warning("Could not inspect disk space for %s: %s", path, exc)
        return 0.0
    return round(disk_usage.free / (1024 ** 3), 2)


def _aa_root(context: HandlerContext) -> Path:
    """Resolve the local ``.aa`` folder shared by identity, config, and updates."""
    if context.config.device_id_path.parent.name.lower() == ".aa":
        return context.config.device_id_path.parent
    return context.config.drive_root / ".aa"


def _current_aa_version(context: HandlerContext) -> str:
    """Read the installed Arcade Assistant version for operator visibility."""
    version_payload = _read_json_file(_aa_root(context) / "version.json")
    version_value = version_payload.get("version")
    if isinstance(version_value, str) and version_value.strip():
        return version_value.strip()

    package_payload = _read_json_file(context.config.project_root / "package.json")
    package_version = package_payload.get("version")
    if isinstance(package_version, str) and package_version.strip():
        return package_version.strip()

    return os.getenv("AA_VERSION", "1.0.0")


def _cabinet_name(context: HandlerContext) -> str:
    """Read a friendly cabinet name because Fleet Console results should be human-readable."""
    manifest_payload = _read_json_file(_aa_root(context) / "cabinet_manifest.json")
    for field_name in ("device_name", "name", "cabinet_name"):
        field_value = manifest_payload.get(field_name)
        if isinstance(field_value, str) and field_value.strip():
            return field_value.strip()
    try:
        return socket.gethostname()
    except OSError:
        return "Arcade Cabinet"


def _heartbeat_result(context: HandlerContext) -> dict[str, object]:
    """Build reusable system info for PING results and heartbeat payloads."""
    uptime_seconds = int((datetime.now(timezone.utc) - context.agent_started_at).total_seconds())
    return {
        "uptime_seconds": uptime_seconds,
        "version": _current_aa_version(context),
        "agent_version": AGENT_VERSION,
        "python_version": platform.python_version(),
        "disk_free_gb": _disk_free_gb(context.config.drive_root),
        "cabinet_name": _cabinet_name(context),
    }


def handle_ping(command: FleetCommand, context: HandlerContext) -> CommandResult:
    """Answer PING commands so Greg can prove the full Fleet Console round trip."""
    logger.info("Handling PING command %s", command.id)
    return CommandResult(status="completed", result=_heartbeat_result(context))


def handle_sync_config(command: FleetCommand, context: HandlerContext) -> CommandResult:
    """Pull merged panel config from Fleet Console and persist it for local panels."""
    logger.info("Handling SYNC_CONFIG command %s", command.id)
    effective_config = context.client.get_effective_panel_config(command.cabinet_id)
    if effective_config is None:
        return _plain_error("Could not sync panel config: Fleet Console did not return a usable config payload.")

    output_path = _aa_root(context) / "panel_config.json"
    payload = effective_config.model_dump()
    try:
        _write_json_file(output_path, payload)
    except RuntimeError as exc:
        return _plain_error(str(exc))

    return CommandResult(
        status="completed",
        result={
            "synced": True,
            "path": str(output_path),
            "panels": len(effective_config.panels),
            "defaults_count": effective_config.defaults_count,
            "overrides_count": effective_config.overrides_count,
        },
    )


def _update_assistant() -> object:
    """Create Arcade Assistant's update helper only when an update command needs it."""
    try:
        from backend.services.update_assistant import UpdateAssistant
    except ImportError as exc:
        raise RuntimeError(f"Could not load Arcade Assistant update service: {exc}") from exc
    return UpdateAssistant()


def _run_async_update(coroutine: object) -> object:
    """Run update-service coroutines from the synchronous fleet command loop."""
    try:
        return asyncio.run(coroutine)
    except RuntimeError as exc:
        raise RuntimeError(f"Could not run update operation: {exc}") from exc


def handle_download_update(command: FleetCommand, context: HandlerContext) -> CommandResult:
    """Download an update bundle into the existing ``.aa/updates/staging`` area."""
    logger.info("Handling DOWNLOAD_UPDATE command %s", command.id)
    bundle_url = str(command.payload.get("url") or command.payload.get("bundle_url") or "").strip()
    if not bundle_url:
        return _plain_error("Could not download update: command payload is missing a url.")

    checksum_value = command.payload.get("checksum") or command.payload.get("sha256")
    bundle_name = command.payload.get("bundle_name")
    if not bundle_name and command.payload.get("version"):
        bundle_name = f"{command.payload['version']}.zip"

    os.environ.setdefault("AA_DRIVE_ROOT", str(context.config.drive_root))
    update_assistant = _update_assistant()
    try:
        download_result = _run_async_update(
            update_assistant.download_update(
                bundle_url=bundle_url,
                checksum=str(checksum_value) if checksum_value else None,
                bundle_name=str(bundle_name) if bundle_name else None,
            )
        )
    except (OSError, ValueError, RuntimeError) as exc:
        return _plain_error(f"Could not download update: {exc}")

    if isinstance(download_result, dict):
        return _plain_error(str(download_result.get("reason") or download_result.get("error") or "Update download failed."))

    staged_path = Path(download_result)
    try:
        staged_size_bytes = staged_path.stat().st_size
    except OSError as exc:
        return _plain_error(f"Could not verify staged update bundle: {exc}")

    return CommandResult(
        status="completed",
        result={"staged": True, "path": str(staged_path), "size_bytes": staged_size_bytes},
    )


def _find_staged_bundle(context: HandlerContext, command: FleetCommand) -> Optional[Path]:
    """Find the intended staged bundle because APPLY_UPDATE may only carry a version."""
    explicit_path = command.payload.get("path") or command.payload.get("bundle_path")
    if explicit_path:
        candidate_path = Path(str(explicit_path))
        return candidate_path if candidate_path.exists() else None

    staging_dir = context.config.drive_root / ".aa" / "updates" / "staging"
    if not staging_dir.exists():
        return None

    version_value = str(command.payload.get("version") or "").strip()
    staged_bundles = sorted(staging_dir.glob("*.zip"), key=lambda path: path.stat().st_mtime, reverse=True)
    if version_value:
        for staged_bundle in staged_bundles:
            if version_value in staged_bundle.name:
                return staged_bundle
    return staged_bundles[0] if staged_bundles else None


def _listening_pids_for_port(port_number: int) -> set[str]:
    """Find Windows process IDs listening on a service port before restart."""
    try:
        netstat_result = subprocess.run(
            ["netstat", "-ano"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise RuntimeError(f"Could not inspect port {port_number}: {exc}") from exc

    if netstat_result.returncode != 0:
        raise RuntimeError(f"Could not inspect port {port_number}: {netstat_result.stderr.strip()}")

    listening_pids: set[str] = set()
    port_marker = f":{port_number}"
    for output_line in netstat_result.stdout.splitlines():
        output_parts = output_line.split()
        if len(output_parts) < 5:
            continue
        if port_marker not in output_parts[1] or output_parts[3].upper() != "LISTENING":
            continue
        listening_pids.add(output_parts[-1])
    return listening_pids


def _kill_process_tree(process_id: str) -> None:
    """Stop an existing backend or gateway process before launching the replacement."""
    try:
        kill_result = subprocess.run(
            ["taskkill", "/F", "/T", "/PID", process_id],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise RuntimeError(f"Could not stop process {process_id}: {exc}") from exc

    if kill_result.returncode != 0:
        raise RuntimeError(f"Could not stop process {process_id}: {kill_result.stderr.strip()}")


def _start_background_service(window_title: str, script_path: Path, log_path: Path, project_root: Path) -> None:
    """Launch a service through ``cmd start`` so the agent can keep running."""
    command_text = f'start "{window_title}" /min cmd /c ""{script_path}" > "{log_path}" 2>&1"'
    try:
        subprocess.Popen(
            ["cmd.exe", "/c", command_text],
            cwd=project_root,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as exc:
        raise RuntimeError(f"Could not start {window_title}: {exc}") from exc


def _restart_arcade_services(context: HandlerContext) -> None:
    """Restart backend and gateway because applied updates may replace runtime files."""
    if platform.system().lower() != "windows":
        raise RuntimeError("Service restart is only supported on Windows cabinets.")

    for service_port in (8000, 8787):
        for process_id in _listening_pids_for_port(service_port):
            logger.info("Stopping process %s on port %s before service restart", process_id, service_port)
            _kill_process_tree(process_id)

    log_directory = context.config.log_file_path.parent
    backend_script_path = context.config.project_root / "scripts" / "run-backend.bat"
    gateway_script_path = context.config.project_root / "scripts" / "run-gateway.bat"

    _start_background_service("AA-Backend", backend_script_path, log_directory / "backend.log", context.config.project_root)
    _start_background_service("AA-Gateway", gateway_script_path, log_directory / "gateway.log", context.config.project_root)


def handle_apply_update(command: FleetCommand, context: HandlerContext) -> CommandResult:
    """Apply a staged update bundle, create rollback protection, and restart services."""
    logger.info("Handling APPLY_UPDATE command %s", command.id)
    staged_bundle = _find_staged_bundle(context, command)
    if staged_bundle is None:
        return _plain_error("Could not apply update: no staged update zip was found.")

    os.environ.setdefault("AA_DRIVE_ROOT", str(context.config.drive_root))
    update_assistant = _update_assistant()
    try:
        apply_result = _run_async_update(
            update_assistant.apply_update(
                bundle_path=staged_bundle,
                version=str(command.payload.get("version")) if command.payload.get("version") else None,
            )
        )
    except (OSError, ValueError, RuntimeError) as exc:
        return _plain_error(f"Could not apply update: {exc}")

    if not isinstance(apply_result, dict) or apply_result.get("status") != "applied":
        error_message = "Update apply failed."
        if isinstance(apply_result, dict):
            error_message = str(apply_result.get("error") or apply_result.get("reason") or error_message)
        return _plain_error(f"Could not apply update: {error_message}")

    try:
        _restart_arcade_services(context)
    except RuntimeError as exc:
        return CommandResult(
            status="failed",
            result={**apply_result, "applied": True, "error": f"Update applied but services did not restart: {exc}"},
        )

    return CommandResult(status="completed", result={**apply_result, "applied": True, "services_restarted": True})


def handle_rollback(command: FleetCommand, context: HandlerContext) -> CommandResult:
    """Restore the latest rollback snapshot and restart services afterward."""
    logger.info("Handling ROLLBACK command %s", command.id)
    os.environ.setdefault("AA_DRIVE_ROOT", str(context.config.drive_root))
    update_assistant = _update_assistant()
    rollback_reason = str(command.payload.get("reason") or "fleet_command_rollback")

    try:
        rollback_result = _run_async_update(update_assistant.rollback(reason=rollback_reason))
    except (OSError, ValueError, RuntimeError) as exc:
        return _plain_error(f"Could not roll back update: {exc}")

    if not isinstance(rollback_result, dict) or rollback_result.get("status") != "rolled_back":
        error_message = "Rollback failed."
        if isinstance(rollback_result, dict):
            error_message = str(rollback_result.get("error") or rollback_result.get("reason") or error_message)
        return _plain_error(f"Could not roll back update: {error_message}")

    try:
        _restart_arcade_services(context)
    except RuntimeError as exc:
        return CommandResult(
            status="failed",
            result={**rollback_result, "rolled_back": True, "error": f"Rollback completed but services did not restart: {exc}"},
        )

    return CommandResult(status="completed", result={**rollback_result, "rolled_back": True, "services_restarted": True})


COMMAND_HANDLERS: dict[str, CommandHandler] = {
    "PING": handle_ping,
    "SYNC_CONFIG": handle_sync_config,
    "DOWNLOAD_UPDATE": handle_download_update,
    "APPLY_UPDATE": handle_apply_update,
    "ROLLBACK": handle_rollback,
}


def dispatch_command(command: FleetCommand, context: HandlerContext) -> CommandResult:
    """Route a Fleet command to the matching handler or fail unknown commands safely."""
    logger.info("Dispatching command %s (%s)", command.id, command.command_type)
    command_handler = COMMAND_HANDLERS.get(command.command_type)
    if command_handler is None:
        return _plain_error(f"Unknown command type: {command.command_type}")
    return command_handler(command, context)
