#!/usr/bin/env python3
"""
Register the current cabinet in Supabase without tracked credentials.

Values are read from the process environment after loading the local `.env`
file if present. This script is intentionally explicit so it can be audited
before a cabinet is cloned or registered.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import requests


REPO_ROOT = Path(__file__).resolve().parent
LOCAL_ENV_PATH = REPO_ROOT / ".env"
DEFAULT_CABINET_TABLE = "cabinet"


def load_local_env(path: Path = LOCAL_ENV_PATH) -> None:
    """Load simple KEY=VALUE pairs without overriding the real environment."""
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


def read_local_device_id() -> str:
    for candidate in (
        REPO_ROOT / ".aa" / "device_id.txt",
        REPO_ROOT / ".aa" / "cabinet_manifest.json",
    ):
        if not candidate.exists():
            continue
        if candidate.name == "device_id.txt":
            value = candidate.read_text(encoding="utf-8", errors="ignore").strip()
            if value:
                return value
    return ""


def require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment value: {name}")
    return value


def get_supabase_key() -> str:
    for name in ("SUPABASE_SERVICE_KEY", "SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_ANON_KEY"):
        value = os.getenv(name, "").strip()
        if value:
            return value
    raise RuntimeError(
        "Missing Supabase key. Set SUPABASE_SERVICE_KEY, "
        "SUPABASE_SERVICE_ROLE_KEY, or SUPABASE_ANON_KEY."
    )


def build_payload() -> dict[str, str]:
    cabinet_id = (
        os.getenv("AA_CABINET_ID", "").strip()
        or os.getenv("AA_DEVICE_ID", "").strip()
        or read_local_device_id()
    )
    if not cabinet_id:
        raise RuntimeError("Missing cabinet identity. Set AA_CABINET_ID or AA_DEVICE_ID.")

    return {
        "cabinet_id": cabinet_id,
        "name": os.getenv("AA_CABINET_NAME", f"Arcade Cabinet {cabinet_id[:8]}").strip(),
        "location": os.getenv("AA_CABINET_LOCATION", "unassigned").strip(),
        "status": os.getenv("AA_CABINET_STATUS", "online").strip(),
        "mac_address": (
            os.getenv("AA_CABINET_MAC_ADDRESS", "").strip()
            or os.getenv("AA_MAC_ADDRESS", "").strip()
            or "unknown"
        ),
    }


def main() -> int:
    load_local_env()
    supabase_url = require_env("SUPABASE_URL").rstrip("/")
    api_key = get_supabase_key()
    table = os.getenv("AA_CABINET_TABLE", DEFAULT_CABINET_TABLE).strip() or DEFAULT_CABINET_TABLE
    payload = build_payload()
    headers = {
        "apikey": api_key,
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }

    print(f"Registering cabinet: {payload['name']} ({payload['cabinet_id']})...")
    response = requests.post(
        f"{supabase_url}/rest/v1/{table}",
        headers=headers,
        json=payload,
        timeout=20,
    )

    if response.status_code in {200, 201, 204}:
        print("SUCCESS: Cabinet registered.")
        return 0

    print(f"FAILED: {response.status_code}")
    print(response.text)
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"EXCEPTION: {exc}", file=sys.stderr)
        raise SystemExit(2)
