from __future__ import annotations

import os
from typing import Dict, Optional


def has_configured_value(value: Optional[str]) -> bool:
    normalized = str(value or "").strip()
    return bool(normalized) and normalized.lower() != "placeholder-boot-only"


def looks_like_jwt(value: Optional[str]) -> bool:
    token = str(value or "").strip()
    return token.startswith("eyJ") and len(token.split(".")) == 3


def get_supabase_proxy_key() -> str:
    return (
        os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        or os.getenv("SUPABASE_SERVICE_KEY")
        or os.getenv("SUPABASE_ANON_KEY")
        or ""
    )


def build_supabase_proxy_headers(extra_headers: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    api_key = get_supabase_proxy_key()
    anon_key = os.getenv("SUPABASE_ANON_KEY") or ""
    device_id = os.getenv("AA_DEVICE_ID") or os.getenv("AA_CABINET_ID") or ""
    if not has_configured_value(api_key):
        raise RuntimeError("Supabase proxy key is not configured")

    bearer_key = api_key if looks_like_jwt(api_key) else anon_key
    if not looks_like_jwt(bearer_key):
        raise RuntimeError("Supabase anon JWT is required when using an opaque service key")

    return {
        **(extra_headers or {}),
        "Authorization": f"Bearer {bearer_key}",
        "apikey": api_key,
        **({"x-device-id": device_id} if has_configured_value(device_id) else {}),
    }
