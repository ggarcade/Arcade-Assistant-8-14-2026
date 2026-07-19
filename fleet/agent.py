"""Fleet Command Agent daemon.

Arcade Assistant's launcher calls this module on every cabinet. The daemon
depends on local cabinet identity, the Fleet Console HTTP API, and command
handlers in ``fleet.handlers`` to poll, execute, and report cabinet commands.
"""

from __future__ import annotations

import logging
import signal
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from types import FrameType
from typing import Optional


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fleet.client import FleetApiClient
from fleet.config import load_config
from fleet.handlers import HandlerContext, dispatch_command
from fleet.models import AgentConfig, FleetCommand, HeartbeatPayload


logger = logging.getLogger(__name__)


def configure_logging(log_file_path: Path) -> None:
    """Configure file and console logging so cabinet logs share one searchable format."""
    log_file_path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(log_file_path, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
        force=True,
    )


def read_device_id(device_id_path: Path) -> str:
    """Read the cabinet identity because the Fleet Console queues commands by cabinet ID."""
    try:
        device_id = device_id_path.read_text(encoding="utf-8").strip()
    except FileNotFoundError as exc:
        raise SystemExit(f"Fleet Agent cannot start because device_id file is missing: {device_id_path}") from exc
    except OSError as exc:
        raise SystemExit(f"Fleet Agent cannot read device_id file {device_id_path}: {exc}") from exc

    if not device_id:
        raise SystemExit(f"Fleet Agent cannot start because device_id file is empty: {device_id_path}")
    return device_id


def install_shutdown_handlers(shutdown_event: threading.Event) -> None:
    """Attach SIGINT/SIGTERM handlers so launcher stops do not corrupt command state."""
    def handle_shutdown_signal(signal_number: int, _frame: Optional[FrameType]) -> None:
        """Mark the daemon for shutdown because signal handlers must stay minimal."""
        logger.info("Fleet Agent received signal %s; shutting down", signal_number)
        shutdown_event.set()

    signal.signal(signal.SIGINT, handle_shutdown_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, handle_shutdown_signal)


def heartbeat_payload(context: HandlerContext) -> HeartbeatPayload:
    """Build the periodic heartbeat payload from the same local health facts as PING."""
    from fleet.handlers import _heartbeat_result

    heartbeat_result = _heartbeat_result(context)
    return HeartbeatPayload(
        version=str(heartbeat_result["version"]),
        uptime_seconds=int(heartbeat_result["uptime_seconds"]),
        disk_free_gb=float(heartbeat_result["disk_free_gb"]),
        panels_ready=0,
        panels_degraded=0,
        python_version=str(heartbeat_result["python_version"]),
    )


def process_command(client: FleetApiClient, command: FleetCommand, context: HandlerContext) -> None:
    """Execute one Fleet command and always report a terminal status to Fleet Console."""
    logger.info("Command received: %s (%s)", command.command_type, command.id)
    client.update_command_status(command.id, "in_progress", {"message": "Fleet Agent is working on this command."})

    try:
        command_result = dispatch_command(command, context)
    except (OSError, ValueError, RuntimeError, TypeError) as exc:
        logger.error("Command %s (%s) failed: %s", command.command_type, command.id, exc)
        command_result_status = "failed"
        command_result_payload = {"error": f"Command {command.command_type} failed: {exc}"}
    else:
        command_result_status = command_result.status
        command_result_payload = command_result.result

    client.update_command_status(command.id, command_result_status, command_result_payload)
    logger.info("Command %s (%s): %s", command.command_type, command.id, command_result_status)


def run_polling_loop(
    config: AgentConfig,
    client: FleetApiClient,
    cabinet_id: str,
    shutdown_event: threading.Event,
) -> None:
    """Poll Fleet Console, execute commands, heartbeat periodically, and sleep between cycles."""
    context = HandlerContext(
        config=config,
        client=client,
        agent_started_at=datetime.now(timezone.utc),
    )
    logger.info(
        "Fleet Agent started for cabinet %s, polling %s every %ss",
        cabinet_id,
        config.fleet_api_url,
        config.poll_interval_seconds,
    )

    poll_cycle_number = 0
    while not shutdown_event.is_set():
        poll_cycle_number += 1
        pending_commands = client.poll_commands(cabinet_id)
        for command in pending_commands:
            process_command(client, command, context)

        if poll_cycle_number % config.heartbeat_every_cycles == 0:
            client.send_heartbeat(cabinet_id, heartbeat_payload(context))

        shutdown_event.wait(config.poll_interval_seconds)

    logger.info("Fleet Agent shutting down")


def run_supervised() -> int:
    """Run the daemon with bounded crash recovery for silent background launches."""
    config = load_config(PROJECT_ROOT)
    configure_logging(config.log_file_path)
    cabinet_id = read_device_id(config.device_id_path)
    shutdown_event = threading.Event()
    install_shutdown_handlers(shutdown_event)

    restart_count = 0
    while not shutdown_event.is_set():
        client = FleetApiClient(config)
        try:
            run_polling_loop(config, client, cabinet_id, shutdown_event)
            return 0
        except (OSError, ValueError, RuntimeError, TypeError) as exc:
            restart_count += 1
            logger.error(
                "Fleet Agent crashed unexpectedly (%s/%s): %s",
                restart_count,
                config.supervisor_max_restarts,
                exc,
            )
            if restart_count > config.supervisor_max_restarts:
                logger.critical("Fleet Agent restart limit exceeded; exiting")
                return 1
            shutdown_event.wait(config.supervisor_cooldown_seconds)

    return 0


def main() -> int:
    """Process entrypoint used by ``python fleet/agent.py`` and tests."""
    return run_supervised()


if __name__ == "__main__":
    raise SystemExit(main())
