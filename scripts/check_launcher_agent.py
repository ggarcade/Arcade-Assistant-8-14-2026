#!/usr/bin/env python3
"""Verify the Arcade Launcher Agent TCP protocol."""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
from typing import Any


EXPECTED_AGENT = "arcade_launcher_agent"
EXPECTED_PROTOCOL_VERSION = "detached-v2"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = int(os.getenv("AA_LAUNCHER_AGENT_PORT", "9123"))


def parse_agent_response(raw: bytes) -> dict[str, Any]:
    if not raw.strip():
        raise ValueError("empty launcher-agent response")
    data = json.loads(raw.decode("utf-8").strip())
    if not isinstance(data, dict):
        raise ValueError("launcher-agent response was not a JSON object")
    return data


def validate_agent_status(status: dict[str, Any]) -> tuple[bool, str]:
    if not status.get("ok"):
        return False, str(status.get("error") or "launcher-agent ping returned ok=false")
    if status.get("agent") != EXPECTED_AGENT:
        return False, f"unexpected launcher-agent identity: {status.get('agent')!r}"
    if status.get("protocol_version") != EXPECTED_PROTOCOL_VERSION:
        return False, f"unexpected launcher-agent protocol: {status.get('protocol_version')!r}"
    return True, "launcher-agent protocol ready"


def query_launcher_agent(host: str, port: int, timeout: float) -> dict[str, Any]:
    payload = (json.dumps({"op": "ping"}) + "\n").encode("utf-8")
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall(payload)
        sock.shutdown(socket.SHUT_WR)
        chunks: list[bytes] = []
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
    return parse_agent_response(b"".join(chunks))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Arcade Launcher Agent readiness.")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--timeout", type=float, default=2.0)
    args = parser.parse_args(argv)

    try:
        status = query_launcher_agent(args.host, args.port, args.timeout)
        ok, message = validate_agent_status(status)
    except Exception as exc:
        ok = False
        message = str(exc)

    if ok:
        print(f"[OK] {message} on {args.host}:{args.port}")
        return 0
    print(f"[ERROR] Launcher Agent not ready on {args.host}:{args.port}: {message}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
