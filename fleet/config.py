"""Fleet Command Agent configuration loader.

The daemon calls this module at startup to load ``.env`` values, validate
required Fleet Console settings, and resolve local cabinet paths. It depends on
Pydantic for validation and optionally uses python-dotenv when that package is
available in the Arcade Assistant environment.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Optional

from fleet.models import AgentConfig


logger = logging.getLogger(__name__)


def _load_env_file_without_dependency(env_file_path: Path) -> None:
    """Load key/value pairs from ``.env`` when python-dotenv is unavailable."""
    try:
        env_file_text = env_file_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return
    except OSError as exc:
        logger.warning("Could not read environment file %s: %s", env_file_path, exc)
        return

    for raw_line in env_file_text.splitlines():
        stripped_line = raw_line.strip()
        if not stripped_line or stripped_line.startswith("#") or "=" not in stripped_line:
            continue
        environment_key, environment_value = stripped_line.split("=", 1)
        os.environ.setdefault(environment_key.strip(), environment_value.strip())


def load_environment_file(project_root: Path) -> None:
    """Load project ``.env`` values before validation because cabinets use it for secrets."""
    env_file_path = project_root / ".env"
    try:
        from dotenv import load_dotenv
    except ImportError:
        _load_env_file_without_dependency(env_file_path)
        return

    try:
        load_dotenv(env_file_path)
    except OSError as exc:
        logger.warning("Could not load environment file %s: %s", env_file_path, exc)


def _required_environment_value(variable_name: str) -> str:
    """Return a required environment variable or stop startup with a readable error."""
    environment_value = os.getenv(variable_name, "").strip()
    if environment_value:
        return environment_value

    error_message = (
        f"Fleet Agent cannot start because {variable_name} is missing. "
        f"Set {variable_name} in AI-Hub\\.env or the launch environment."
    )
    logger.error(error_message)
    raise SystemExit(error_message)


def _positive_integer_environment_value(variable_name: str, default_value: int) -> int:
    """Parse a positive integer setting so bad intervals fail before polling starts."""
    raw_environment_value = os.getenv(variable_name, "").strip()
    if not raw_environment_value:
        return default_value

    try:
        parsed_value = int(raw_environment_value)
    except ValueError as exc:
        error_message = f"{variable_name} must be a positive integer; got {raw_environment_value!r}."
        logger.error(error_message)
        raise SystemExit(error_message) from exc

    if parsed_value <= 0:
        error_message = f"{variable_name} must be greater than zero; got {parsed_value}."
        logger.error(error_message)
        raise SystemExit(error_message)

    return parsed_value


def _resolve_path(raw_path_value: str, project_root: Path) -> Path:
    """Resolve a configurable path relative to the project root for stable launches."""
    candidate_path = Path(raw_path_value)
    if candidate_path.is_absolute():
        return candidate_path
    return project_root / candidate_path


def _derive_drive_root(device_id_path: Path, project_root: Path) -> Path:
    """Infer the cabinet drive root because update operations need the ``.aa`` parent."""
    configured_drive_root = os.getenv("AA_DRIVE_ROOT", "").strip()
    if configured_drive_root:
        return Path(configured_drive_root)

    if device_id_path.parent.name.lower() == ".aa":
        return device_id_path.parent.parent

    return project_root


def load_config(project_root: Optional[Path] = None) -> AgentConfig:
    """Build and validate the complete Fleet Agent runtime configuration."""
    resolved_project_root = project_root or Path(__file__).resolve().parents[1]
    load_environment_file(resolved_project_root)

    device_id_path = _resolve_path(
        os.getenv("AA_DEVICE_ID_PATH", ".aa/device_id.txt"),
        resolved_project_root,
    )
    log_file_path = _resolve_path(
        os.getenv("FLEET_LOG_FILE", "logs/fleet_agent.log"),
        resolved_project_root,
    )
    drive_root = _derive_drive_root(device_id_path, resolved_project_root)

    return AgentConfig(
        fleet_api_url=_required_environment_value("FLEET_API_URL").rstrip("/"),
        fleet_api_key=_required_environment_value("FLEET_API_KEY"),
        device_id_path=device_id_path,
        poll_interval_seconds=_positive_integer_environment_value("FLEET_POLL_INTERVAL", 30),
        log_file_path=log_file_path,
        project_root=resolved_project_root,
        drive_root=drive_root,
    )
