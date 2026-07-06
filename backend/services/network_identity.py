"""Network identity helpers for Fleet Manager reporting."""

from __future__ import annotations

import os
import socket


def _usable_ip(value: str) -> bool:
    candidate = str(value or "").strip()
    return bool(candidate) and not candidate.startswith("127.") and candidate != "0.0.0.0"


def get_cabinet_ip() -> str:
    """Return the best local network IP for fleet heartbeat records."""
    env_ip = os.getenv("AA_CABINET_IP", "").strip()
    if _usable_ip(env_ip):
        return env_ip

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.settimeout(0.2)
            probe.connect(("8.8.8.8", 80))
            route_ip = probe.getsockname()[0]
            if _usable_ip(route_ip):
                return route_ip
    except OSError:
        pass

    try:
        hostname = socket.gethostname()
        for candidate in socket.gethostbyname_ex(hostname)[2]:
            if _usable_ip(candidate):
                return candidate
    except OSError:
        pass

    return "127.0.0.1"
