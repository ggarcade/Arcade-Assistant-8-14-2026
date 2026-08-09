from __future__ import annotations

import os
from typing import Dict, Optional


def has_configured_value(value: Optional[str]) -> bool:
    normalized = str(value or "").strip()
    return bool(normalized) and normalized.lower() != "placeholder-boot-only"


def get_supabase_proxy_key() -> str:
    """Resolve the client-safe publishable apikey for cabinet->cloud calls.

    Precedence: an explicitly configured env publishable key (dev / test /
    deliberate override) -> the committed public config (durable, cannot drift
    per-clone) -> the legacy anon key as a last-resort fallback.
    """
    env_publishable = os.getenv("SUPABASE_PUBLISHABLE_KEY")
    if has_configured_value(env_publishable):
        return env_publishable.strip()
    try:
        from backend.constants.cloud_public import get_public_publishable_key

        committed = get_public_publishable_key()
        if committed:
            return committed
    except Exception:  # noqa: BLE001 - committed config is a best-effort fallback
        pass
    return os.getenv("SUPABASE_ANON_KEY") or ""


def get_device_token() -> str:
    return os.getenv("AA_DEVICE_TOKEN") or os.getenv("AA_SERVICE_TOKEN") or ""


def build_supabase_proxy_headers(extra_headers: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    api_key = get_supabase_proxy_key()
    device_id = os.getenv("AA_DEVICE_ID") or os.getenv("AA_CABINET_ID") or ""
    device_token = get_device_token()
    if not has_configured_value(api_key):
        raise RuntimeError("Supabase publishable key is not configured")
    if not has_configured_value(device_id) or not has_configured_value(device_token):
        raise RuntimeError("Scoped cabinet identity and token are not configured")

    return {
        **(extra_headers or {}),
        "apikey": api_key,
        "x-device-id": device_id,
        "x-device-token": device_token,
    }
