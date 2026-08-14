#!/usr/bin/env python3
"""Register this cabinet without embedding project or cabinet credentials."""

from __future__ import annotations

import base64
import binascii
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID

import requests


REPO_ROOT = Path(__file__).resolve().parent
LOCAL_ENV_PATH = REPO_ROOT / ".env"
DEFAULT_CABINET_TABLE = "cabinet"
REQUEST_TIMEOUT_SECONDS = 20
PUBLISHABLE_KEY_PREFIX = "sb_" + "publishable_"


def load_local_env(path: Path = LOCAL_ENV_PATH) -> None:
    """Load simple KEY=VALUE pairs without overriding process settings."""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment value: {name}")
    return value


def get_public_api_key() -> str:
    """Use only client-safe Supabase credentials for cabinet registration."""
    publishable = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
    if publishable:
        return validate_public_api_key(publishable)
    return validate_public_api_key(require_env("SUPABASE_ANON_KEY"))


def validate_public_api_key(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9._-]{20,2048}", value):
        raise RuntimeError("Supabase public key contains invalid characters or length")
    if value.startswith(PUBLISHABLE_KEY_PREFIX):
        return value

    parts = value.split(".")
    if len(parts) != 3:
        raise RuntimeError("Cabinet registration requires a publishable or legacy anon key")
    try:
        encoded_payload = parts[1] + ("=" * (-len(parts[1]) % 4))
        claims = json.loads(base64.urlsafe_b64decode(encoded_payload))
    except (binascii.Error, ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("Supabase legacy anon key is not a valid JWT") from exc
    if not isinstance(claims, dict) or claims.get("role") != "anon":
        raise RuntimeError("Cabinet registration requires a publishable or legacy anon key")
    return value


def validate_supabase_url(value: str) -> str:
    url = value.rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise RuntimeError("SUPABASE_URL must be an absolute HTTP(S) URL")
    if parsed.scheme != "https" and parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise RuntimeError("SUPABASE_URL must use HTTPS outside local development")
    return url


def read_local_device_id() -> str:
    configured_path = os.getenv("AA_DEVICE_ID_PATH", "").strip()
    candidates = []
    if configured_path:
        configured = Path(configured_path)
        candidates.append(configured if configured.is_absolute() else REPO_ROOT / configured)
    candidates.append(REPO_ROOT / ".aa" / "device_id.txt")

    for candidate in candidates:
        if candidate.is_file():
            value = candidate.read_text(encoding="utf-8", errors="ignore").strip()
            if value:
                return value
    return ""


def build_payload() -> dict[str, str]:
    configured_id = os.getenv("AA_DEVICE_ID", "").strip() or read_local_device_id()
    if not configured_id:
        raise RuntimeError("Missing cabinet identity. Set AA_DEVICE_ID or AA_DEVICE_ID_PATH.")
    try:
        parsed_id = UUID(configured_id)
    except ValueError as exc:
        raise RuntimeError("Cabinet identity must be a canonical UUIDv4") from exc
    cabinet_id = str(parsed_id)
    if parsed_id.version != 4 or cabinet_id != configured_id:
        raise RuntimeError("Cabinet identity must be a canonical UUIDv4")

    return {
        "cabinet_id": cabinet_id,
        "name": os.getenv("AA_CABINET_NAME", f"Arcade Cabinet {cabinet_id[:8]}").strip(),
        "location": os.getenv("AA_CABINET_LOCATION", "unassigned").strip(),
        "status": os.getenv("AA_CABINET_STATUS", "online").strip(),
        "mac_address": os.getenv("AA_CABINET_MAC_ADDRESS", "unknown").strip(),
    }


def get_cabinet_table() -> str:
    table = os.getenv("AA_CABINET_TABLE", DEFAULT_CABINET_TABLE).strip()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", table):
        raise RuntimeError("AA_CABINET_TABLE must be a simple SQL identifier")
    return table


def response_error_message(response: requests.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return "Supabase rejected the registration request."
    if not isinstance(payload, dict):
        return "Supabase rejected the registration request."
    message = payload.get("message") or payload.get("error")
    return str(message)[:500] if message else "Supabase rejected the registration request."


def main() -> int:
    load_local_env()
    supabase_url = validate_supabase_url(require_env("SUPABASE_URL"))
    api_key = get_public_api_key()
    payload = build_payload()
    table = get_cabinet_table()

    print(f"Registering cabinet: {payload['name']} ({payload['cabinet_id']})...")
    response = requests.post(
        f"{supabase_url}/rest/v1/{table}",
        headers={
            "apikey": api_key,
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        },
        json=payload,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )

    if response.status_code in {200, 201, 204}:
        print("SUCCESS: Cabinet registered.")
        return 0

    print(f"FAILED: {response.status_code} {response_error_message(response)}")
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print(f"CONFIGURATION ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
    except requests.RequestException:
        print("REQUEST ERROR: Cabinet registration could not reach Supabase.", file=sys.stderr)
        raise SystemExit(2)
    except Exception:
        print("EXCEPTION: Cabinet registration failed safely.", file=sys.stderr)
        raise SystemExit(2)
