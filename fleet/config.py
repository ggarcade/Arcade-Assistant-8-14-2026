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


def _load_scoped_credentials(drive_root: Path, device_id_path: Path) -> None:
    """Inject the scoped device token + Supabase URL/key into the environment.

    Mirrors backend startup: load the DPAPI vault so the proxy headers can be
    built from ``AA_DEVICE_TOKEN``, and ensure ``AA_DEVICE_ID`` is present for the
    ``x-device-id`` header. Best-effort — a cabinet that is not yet enrolled has
    no vault and simply fails closed on the next poll (no crash).
    """
    os.environ.setdefault("AA_DRIVE_ROOT", str(drive_root))
    try:
        from secrets_loader import load_secrets

        load_secrets(Path(drive_root) / ".aa" / "credentials.dat")
    except Exception as exc:  # noqa: BLE001 - unenrolled cabinets fail closed later
        logger.warning("Fleet Agent could not load the scoped credential vault: %s", type(exc).__name__)

    if not os.getenv("AA_DEVICE_ID", "").strip():
        try:
            device_id = device_id_path.read_text(encoding="utf-8-sig").strip()
        except OSError:
            device_id = ""
        if device_id:
            os.environ["AA_DEVICE_ID"] = device_id


def _resolve_supabase_url() -> str:
    """Resolve the Supabase project URL from env, then the committed public config."""
    url = os.getenv("SUPABASE_URL", "").strip()
    if not url:
        try:
            from backend.constants.cloud_public import get_public_supabase_url

            url = get_public_supabase_url()
        except Exception:  # noqa: BLE001
            url = ""
    if not url:
        error_message = (
            "Fleet Agent cannot start because SUPABASE_URL is not resolvable "
            "(set it in .env or ship it in backend/constants/cloud_public.py)."
        )
        logger.error(error_message)
        raise SystemExit(error_message)
    return url.rstrip("/")


def load_config(project_root: Optional[Path] = None) -> AgentConfig:
    """Build and validate the complete Fleet Agent runtime configuration.

    Uses the SAME scoped-token model as the backend heartbeat path: the DPAPI
    credential vault supplies ``AA_DEVICE_TOKEN`` / ``SUPABASE_URL`` /
    ``SUPABASE_PUBLISHABLE_KEY`` and the agent talks to the ``cabinet-commands``
    Edge Function with its device token. No ``FLEET_API_URL`` / ``FLEET_API_KEY``
    and no service-role key are required on the cabinet.
    """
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

    _load_scoped_credentials(drive_root, device_id_path)

    return AgentConfig(
        supabase_url=_resolve_supabase_url(),
        device_id_path=device_id_path,
        poll_interval_seconds=_positive_integer_environment_value("FLEET_POLL_INTERVAL", 30),
        log_file_path=log_file_path,
        project_root=resolved_project_root,
        drive_root=drive_root,
    )
