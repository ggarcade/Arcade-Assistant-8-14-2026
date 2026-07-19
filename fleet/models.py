"""Pydantic data contracts for the Fleet Command Agent.

The agent, HTTP client, and command handlers import these models to keep Fleet
Console payloads explicit and auditable. The models depend only on Pydantic and
standard library types so they can be validated without starting Arcade
Assistant services.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


CommandQueueStatus = Literal["pending", "sent", "in_progress", "completed", "failed"]
TerminalCommandStatus = Literal["completed", "failed"]


class AgentConfig(BaseModel):
    """Validated runtime configuration used by the fleet daemon."""

    fleet_api_url: str = Field(..., min_length=1)
    fleet_api_key: str = Field(..., min_length=1)
    device_id_path: Path
    poll_interval_seconds: int = Field(30, ge=1)
    log_file_path: Path
    project_root: Path
    drive_root: Path
    heartbeat_every_cycles: int = Field(5, ge=1)
    request_timeout_seconds: float = Field(10.0, gt=0)
    supervisor_cooldown_seconds: int = Field(10, ge=1)
    supervisor_max_restarts: int = Field(5, ge=0)


class FleetCommand(BaseModel):
    """Command queue item received from the Fleet Console backend."""

    id: str
    cabinet_id: str
    command_type: str
    payload: dict[str, Any] = Field(default_factory=dict)
    status: CommandQueueStatus = "pending"
    created_at: str
    acknowledged_at: Optional[str] = None
    completed_at: Optional[str] = None
    result: Optional[dict[str, Any]] = None
    created_by: Optional[str] = None


class CommandResult(BaseModel):
    """Terminal command result sent back to Fleet Console."""

    status: TerminalCommandStatus
    result: dict[str, Any] = Field(default_factory=dict)


class HeartbeatPayload(BaseModel):
    """Cabinet health summary posted periodically by the agent."""

    version: str
    uptime_seconds: int
    disk_free_gb: float
    panels_ready: int = 0
    panels_degraded: int = 0
    python_version: str


class EffectivePanelConfig(BaseModel):
    """Merged fleet-default and cabinet-specific panel configuration."""

    cabinet_id: str
    generated_at: str
    panels: dict[str, dict[str, Any]] = Field(default_factory=dict)
    defaults_count: int = 0
    overrides_count: int = 0
