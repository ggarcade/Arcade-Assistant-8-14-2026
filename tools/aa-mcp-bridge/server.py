"""
Arcade Assistant MCP bridge (stdio).

Exposes a small set of cabinet backend tools so cloud Grok (grok.com/connectors)
can talk to this machine through mcp-proxy Streamable HTTP / SSE.

Env:
  AA_BACKEND_URL  default http://127.0.0.1:8000
  AA_MCP_TIMEOUT  request timeout seconds (default 30)
"""
from __future__ import annotations

import json
import os
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from mcp.server.fastmcp import FastMCP

BASE = os.environ.get("AA_BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
TIMEOUT = float(os.environ.get("AA_MCP_TIMEOUT", "30"))

# Write paths that cloud agents may call. Keep this tight.
POST_ALLOWLIST = {
    "/api/aa/launch",
    "/api/launchbox/launch-by-title",
}

mcp = FastMCP(
    "arcade-assistant",
    instructions=(
        "Tools for the local Arcade Assistant cabinet backend. "
        "Use get_health first. Prefer search_games / list_platforms before launch_game."
    ),
)


def _request(
    method: str,
    path: str,
    *,
    params: Optional[dict[str, Any]] = None,
    body: Optional[dict[str, Any]] = None,
) -> Any:
    if not path.startswith("/"):
        path = "/" + path
    url = f"{BASE}{path}"
    if params:
        clean = {k: v for k, v in params.items() if v is not None and v != ""}
        if clean:
            url = f"{url}?{urlencode(clean)}"

    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urlopen(req, timeout=TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            if not raw:
                return {"ok": True, "status": resp.status}
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return {"text": raw[:8000], "status": resp.status}
    except HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")[:4000]
        return {
            "ok": False,
            "status": e.code,
            "error": e.reason,
            "body": err_body,
            "url": url,
        }
    except URLError as e:
        return {
            "ok": False,
            "error": str(e.reason if hasattr(e, "reason") else e),
            "url": url,
            "hint": "Is the Arcade Assistant backend running on AA_BACKEND_URL?",
        }


@mcp.tool()
def get_health() -> Any:
    """Check Arcade Assistant backend health, drive root, and policy status."""
    return _request("GET", "/api/health")


@mcp.tool()
def cabinet_overview() -> Any:
    """High-level cabinet health overview (processes, readiness signals)."""
    return _request("GET", "/health/cabinet-overview")


@mcp.tool()
def list_platforms() -> Any:
    """List LaunchBox platforms installed on this cabinet."""
    return _request("GET", "/api/launchbox/platforms")


@mcp.tool()
def search_games(
    search: str = "",
    platform: str = "",
    genre: str = "",
    page: int = 1,
    limit: int = 20,
) -> Any:
    """Search the LaunchBox library. Filter by title search, platform, and/or genre."""
    limit = max(1, min(int(limit), 100))
    page = max(1, int(page))
    return _request(
        "GET",
        "/api/launchbox/games",
        params={
            "search": search or None,
            "platform": platform or None,
            "genre": genre or None,
            "page": page,
            "limit": limit,
        },
    )


@mcp.tool()
def get_game(game_id: str) -> Any:
    """Get one game by LaunchBox GUID / id."""
    return _request("GET", f"/api/launchbox/games/{game_id}")


@mcp.tool()
def list_launch_adapters() -> Any:
    """List registered universal launch adapters on this cabinet."""
    return _request("GET", "/api/aa/adapters")


@mcp.tool()
def led_engine_health() -> Any:
    """LED Blinky engine health on this cabinet."""
    return _request("GET", "/api/local/led/engine-health")


@mcp.tool()
def backend_get(path: str) -> Any:
    """
    GET an allowlisted backend JSON path (must start with /api/ or /health).
    Use for read-only discovery when a dedicated tool is missing.
    """
    if not (path.startswith("/api/") or path.startswith("/health")):
        return {
            "ok": False,
            "error": "path must start with /api/ or /health",
        }
    # Block obvious secret surfaces
    lowered = path.lower()
    for bad in ("/env", "secret", "password", "token", "credential", ".env"):
        if bad in lowered:
            return {"ok": False, "error": f"blocked path fragment: {bad}"}
    return _request("GET", path)


@mcp.tool()
def launch_game(
    game_id: str = "",
    title: str = "",
    platform: str = "",
    confirm: bool = False,
) -> Any:
    """
    Launch a game on the local cabinet. Requires confirm=true.
    Prefer game_id (LaunchBox GUID). title/platform are fallbacks.
    """
    if not confirm:
        return {
            "ok": False,
            "error": "Refusing launch without confirm=true",
            "hint": "Call again with confirm=true after the user approves.",
        }
    if game_id:
        return _request("POST", "/api/aa/launch", body={"id": game_id})
    if title:
        body: dict[str, Any] = {"title": title}
        if platform:
            body["platform"] = platform
        # Universal launch also accepts title/platform
        return _request("POST", "/api/aa/launch", body=body)
    return {"ok": False, "error": "Provide game_id or title"}


if __name__ == "__main__":
    mcp.run(transport="stdio")
