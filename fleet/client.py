"""HTTP client for the Fleet Console backend.

The fleet daemon calls this module for command polling, status updates, panel
config sync, and heartbeat submission. It depends on ``httpx`` and the Pydantic
models in ``fleet.models``; all network errors are converted into log entries
and safe return values so the daemon keeps running during Fleet Console outages.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

import httpx
from pydantic import ValidationError

from fleet.models import AgentConfig, EffectivePanelConfig, FleetCommand, HeartbeatPayload


logger = logging.getLogger(__name__)


class FleetApiClient:
    """Small authenticated client for the Fleet Manager ``/api`` surface."""

    def __init__(self, config: AgentConfig) -> None:
        """Store validated config because every request needs the same URL and API key."""
        self.config = config
        self.request_headers = {
            "Content-Type": "application/json",
            "X-API-Key": config.fleet_api_key,
        }

    def _request(
        self,
        method: str,
        endpoint: str,
        *,
        json_payload: Optional[dict[str, Any]] = None,
    ) -> Optional[httpx.Response]:
        """Send one HTTP request with one retry for transient connection failures."""
        request_url = f"{self.config.fleet_api_url}{endpoint}"
        max_attempts = 2

        for attempt_number in range(1, max_attempts + 1):
            try:
                response = httpx.request(
                    method,
                    request_url,
                    headers=self.request_headers,
                    json=json_payload,
                    timeout=self.config.request_timeout_seconds,
                )
                response.raise_for_status()
                return response
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                if attempt_number < max_attempts:
                    logger.warning(
                        "Fleet API connection failed for %s %s; retrying once: %s",
                        method,
                        request_url,
                        exc,
                    )
                    continue
                logger.warning(
                    "Fleet API unreachable for %s %s after retry: %s",
                    method,
                    request_url,
                    exc,
                )
                return None
            except httpx.TimeoutException as exc:
                logger.warning("Fleet API timed out for %s %s: %s", method, request_url, exc)
                return None
            except httpx.HTTPStatusError as exc:
                logger.warning(
                    "Fleet API returned %s for %s %s: %s",
                    exc.response.status_code,
                    method,
                    request_url,
                    exc.response.text[:500],
                )
                return None
            except httpx.RequestError as exc:
                logger.warning("Fleet API request failed for %s %s: %s", method, request_url, exc)
                return None

        return None

    def poll_commands(self, cabinet_id: str) -> list[FleetCommand]:
        """Fetch pending commands so the cabinet can process its queue."""
        logger.info("Polling Fleet Console for pending commands for cabinet %s", cabinet_id)
        response = self._request("GET", f"/api/cabinet/commands/{cabinet_id}")
        if response is None:
            return []

        try:
            response_payload = response.json()
            commands_payload = response_payload.get("commands", [])
        except ValueError as exc:
            logger.warning("Fleet API returned invalid JSON while polling commands: %s", exc)
            return []

        commands: list[FleetCommand] = []
        for command_payload in commands_payload:
            try:
                commands.append(FleetCommand.model_validate(command_payload))
            except ValidationError as exc:
                logger.warning("Skipping invalid Fleet command payload: %s", exc)

        logger.info("Fleet Console returned %s pending command(s)", len(commands))
        return commands

    def update_command_status(
        self,
        command_id: str,
        status: str,
        result: Optional[dict[str, Any]] = None,
    ) -> bool:
        """Report command progress or terminal result back to Fleet Console."""
        logger.info("Updating command %s status to %s", command_id, status)
        response = self._request(
            "PATCH",
            f"/api/commands/{command_id}/status",
            json_payload={"status": status, "result": result or {}},
        )
        if response is None:
            logger.warning("Could not update command %s to %s", command_id, status)
            return False
        return True

    def send_heartbeat(self, cabinet_id: str, payload: HeartbeatPayload) -> bool:
        """Send cabinet health so Fleet Console can show the cabinet as online."""
        logger.info("Sending Fleet Agent heartbeat for cabinet %s", cabinet_id)
        response = self._request(
            "POST",
            "/api/cabinet/heartbeat",
            json_payload={
                "cabinet_id": cabinet_id,
                "payload": payload.model_dump(),
            },
        )
        if response is None:
            logger.warning("Could not send heartbeat for cabinet %s", cabinet_id)
            return False
        return True

    def get_effective_panel_config(self, cabinet_id: str) -> Optional[EffectivePanelConfig]:
        """Fetch merged panel config for SYNC_CONFIG without direct Supabase access."""
        logger.info("Fetching effective panel config for cabinet %s", cabinet_id)
        response = self._request("GET", f"/api/fleet/panel-config/effective/{cabinet_id}")
        if response is None:
            return None

        try:
            response_payload = response.json()
            return EffectivePanelConfig.model_validate(response_payload)
        except ValueError as exc:
            logger.warning("Fleet API returned invalid JSON for panel config: %s", exc)
            return None
        except ValidationError as exc:
            logger.warning("Fleet API returned invalid panel config payload: %s", exc)
            return None
