"""Command handlers for the Fleet Command Agent.

The daemon dispatches Fleet Console command rows to this module. Handlers depend
on local cabinet files, the Fleet API client for SYNC_CONFIG, and Arcade
Assistant's existing update service for update and rollback operations.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import platform
import shutil
import socket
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


def _sha256_file(path: Path) -> str:
    """Hash a staged file so the command result can prove exactly what was downloaded."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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
    """Stage an update bundle into ``.aa/updates/staging`` and verify it — never apply it.

    This is the stage-only half of the update lifecycle: download to the staging
    area, verify integrity (the streamed sha256 checksum plus an optional
    expected size), and report the staged path + digest. Nothing is extracted,
    swapped into the live tree, or restarted here — APPLY_UPDATE is a separate,
    deferred step.
    """
    logger.info("Handling DOWNLOAD_UPDATE command %s (stage-only)", command.id)
    bundle_url = str(command.payload.get("url") or command.payload.get("bundle_url") or "").strip()
    if not bundle_url:
        return _plain_error("Could not download update: command payload is missing a url.")

    checksum_value = command.payload.get("checksum") or command.payload.get("sha256")
    expected_size = command.payload.get("size_bytes") or command.payload.get("size")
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
        return _plain_error(
            str(download_result.get("reason") or download_result.get("error") or "Update download failed.")
        )

    staged_path = Path(download_result)
    try:
        staged_size_bytes = staged_path.stat().st_size
    except OSError as exc:
        return _plain_error(f"Could not verify staged update bundle: {exc}")

    if expected_size is not None:
        try:
            expected_size_int = int(expected_size)
        except (TypeError, ValueError):
            expected_size_int = None
        if expected_size_int is not None and staged_size_bytes != expected_size_int:
            staged_path.unlink(missing_ok=True)
            return _plain_error(
                f"Could not stage update: size mismatch (expected {expected_size_int}, got {staged_size_bytes})."
            )

    staged_sha256 = _sha256_file(staged_path)
    logger.info(
        "DOWNLOAD_UPDATE staged %s (%s bytes) for command %s",
        staged_path.name,
        staged_size_bytes,
        command.id,
    )
    return CommandResult(
        status="completed",
        result={
            "staged": True,
            "applied": False,
            "path": str(staged_path),
            "filename": staged_path.name,
            "size_bytes": staged_size_bytes,
            "sha256": staged_sha256,
            "checksum_verified": bool(checksum_value),
            "size_verified": expected_size is not None,
        },
    )


def handle_apply_update(command: FleetCommand, context: HandlerContext) -> CommandResult:
    """Deferred no-op: this stage-only build never applies updates or restarts services.

    APPLY_UPDATE is intentionally inert so a bundle can be downloaded and staged
    (DOWNLOAD_UPDATE) and proven safe without any risk of a live software swap.
    Any staged bundle is left exactly where it is. Turning apply on is a
    separate, explicitly reviewed step.
    """
    logger.info(
        "APPLY_UPDATE %s received but deferred (stage-only build); nothing applied or restarted",
        command.id,
    )
    return CommandResult(
        status="failed",
        result={
            "deferred": True,
            "applied": False,
            "services_restarted": False,
            "message": "APPLY_UPDATE is deferred in this stage-only build. Nothing was applied or restarted.",
        },
    )


def handle_rollback(command: FleetCommand, context: HandlerContext) -> CommandResult:
    """Deferred no-op: this stage-only build never restores snapshots or restarts services.

    ROLLBACK stays inert alongside APPLY_UPDATE. It only becomes meaningful once
    a real apply path exists to roll back from, which is a separate reviewed step.
    """
    logger.info(
        "ROLLBACK %s received but deferred (stage-only build); nothing restored or restarted",
        command.id,
    )
    return CommandResult(
        status="failed",
        result={
            "deferred": True,
            "rolled_back": False,
            "services_restarted": False,
            "message": "ROLLBACK is deferred in this stage-only build. Nothing was restored or restarted.",
        },
    )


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
