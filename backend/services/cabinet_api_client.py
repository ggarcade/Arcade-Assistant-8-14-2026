"""Scoped client for cabinet-to-cloud operations through Supabase Edge."""

from __future__ import annotations

import os
from typing import Any, Dict

import requests

from backend.services.supabase_proxy_auth import build_supabase_proxy_headers


class CabinetAPIError(RuntimeError):
    pass


def post_cabinet_action(
    action: str,
    payload: Dict[str, Any] | None = None,
    *,
    timeout: float = 20.0,
) -> Dict[str, Any]:
    supabase_url = str(os.getenv("SUPABASE_URL") or "").strip().rstrip("/")
    if not supabase_url:
        raise CabinetAPIError("SUPABASE_URL is not configured")

    response = requests.post(
        f"{supabase_url}/functions/v1/cabinet-api",
        headers=build_supabase_proxy_headers({"Content-Type": "application/json"}),
        json={"action": action, **(payload or {})},
        timeout=timeout,
    )
    if not response.ok:
        try:
            error = response.json().get("error")
        except ValueError:
            error = None
        raise CabinetAPIError(error or f"cabinet-api returned HTTP {response.status_code}")
    data = response.json()
    if not isinstance(data, dict):
        raise CabinetAPIError("cabinet-api returned an invalid response")
    return data
