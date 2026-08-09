"""Scoped-token client for the cabinet-commands Edge Function.

The fleet daemon calls this module for command polling and status reporting. It
authenticates with the cabinet's scoped device token — the SAME headers the
backend heartbeat path builds (``build_supabase_proxy_headers``: publishable
apikey + ``x-device-id`` + ``x-device-token``) — and talks to
``{SUPABASE_URL}/functions/v1/cabinet-commands``. No ``FLEET_API_KEY`` and no
service-role key are used on the cabinet. All network errors become log entries
and safe return values so the daemon keeps running during cloud outages.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

import httpx
from pydantic import ValidationError

from fleet.models import AgentConfig, EffectivePanelConfig, FleetCommand, HeartbeatPayload


logger = logging.getLogger(__name__)


class FleetApiClient:
    """Scoped-token client for the cabinet's fleet command surface."""

    def __init__(self, config: AgentConfig) -> None:
        """Store config and precompute the cabinet-commands endpoint."""
        self.config = config
        self._endpoint = f"{config.supabase_url}/functions/v1/cabinet-commands"

    def _scoped_headers(self) -> Optional[dict[str, str]]:
        """Build the scoped proxy headers, or None when identity is unavailable."""
        try:
            from backend.services.supabase_proxy_auth import build_supabase_proxy_headers

            return build_supabase_proxy_headers({"Content-Type": "application/json"})
        except Exception as exc:  # noqa: BLE001 - unenrolled cabinet / vault missing
            logger.warning("Fleet Agent scoped identity unavailable: %s", type(exc).__name__)
            return None

    def _post(self, payload: dict[str, Any]) -> Optional[httpx.Response]:
        """POST one scoped action to cabinet-commands with a single retry."""
        headers = self._scoped_headers()
        if headers is None:
            return None

        for attempt_number in range(1, 3):
            try:
                response = httpx.post(
                    self._endpoint,
                    headers=headers,
                    json=payload,
                    timeout=self.config.request_timeout_seconds,
                )
                response.raise_for_status()
                return response
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                if attempt_number < 2:
                    logger.warning("cabinet-commands connection failed; retrying once: %s", exc)
                    continue
                logger.warning("cabinet-commands unreachable after retry: %s", exc)
                return None
            except httpx.HTTPStatusError as exc:
                logger.warning(
                    "cabinet-commands returned %s: %s",
                    exc.response.status_code,
                    exc.response.text[:300],
                )
                return None
            except httpx.RequestError as exc:
                logger.warning("cabinet-commands request failed: %s", exc)
                return None
        return None

    def poll_commands(self, cabinet_id: str) -> list[FleetCommand]:
        """Fetch this cabinet's pending commands (the server derives the device from the token)."""
        response = self._post({"action": "poll"})
        if response is None:
            return []

        try:
            commands_payload = response.json().get("commands", [])
        except ValueError as exc:
            logger.warning("cabinet-commands returned invalid JSON while polling: %s", exc)
            return []

        commands: list[FleetCommand] = []
        for command_payload in commands_payload:
            try:
                commands.append(FleetCommand.model_validate(command_payload))
            except ValidationError as exc:
                logger.warning("Skipping invalid Fleet command payload: %s", exc)

        if commands:
            logger.info("cabinet-commands returned %s pending command(s)", len(commands))
        return commands

    def update_command_status(
        self,
        command_id: str,
        status: str,
        result: Optional[dict[str, Any]] = None,
    ) -> bool:
        """Report command progress or terminal result back to the queue."""
        logger.info("Reporting command %s status %s", command_id, status)
        response = self._post(
            {"action": "report", "command_id": command_id, "status": status, "result": result or {}}
        )
        if response is None:
            logger.warning("Could not report command %s status %s", command_id, status)
            return False
        return True

    def send_heartbeat(self, cabinet_id: str, payload: HeartbeatPayload) -> bool:
        """No-op in the scoped model: the backend heartbeat loop owns cabinet liveness.

        Kept so the polling loop's interface is unchanged; the cabinet already
        heartbeats through cabinet-api, so the agent does not double-report.
        """
        logger.debug("Fleet Agent heartbeat cycle handled by the backend; skipping duplicate")
        return True

    def get_effective_panel_config(self, cabinet_id: str) -> Optional[EffectivePanelConfig]:
        """SYNC_CONFIG is deferred in this slice; the scoped panel-config surface is TBD."""
        logger.info("SYNC_CONFIG panel-config is not available via the scoped surface yet")
        return None
