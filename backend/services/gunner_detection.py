"""Registry-backed Gunner device detection.

The live Gunner panel should describe what the cabinet can actually see. This
module is the read-only detection authority used by scan, readiness, advice, and
AI context. Retro Shooter is the primary recommended hardware; other light-gun
families remain recognized secondary devices.
"""

from __future__ import annotations

import time
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from backend.services.gunner.hardware import USB_AVAILABLE as REGISTRY_USB_AVAILABLE
from backend.services.gunner_factory import get_detector_status, multi_gun_detector_factory


RETRO_SHOOTER_PIDS = {
    0x5750: "P1",
    0x5751: "P2",
    0x5752: "P3",
    0x5753: "P4",
}
RETRO_SHOOTER_VIDS = {0x0483, 0x1A86}
SECONDARY_VENDOR_LABELS = {
    "sinden": "sinden",
    "ultimarc": "aimtrak",
    "aimtrak": "aimtrak",
    "gun4ir": "gun4ir",
    "diy": "gun4ir",
}

_LAST_SCAN: Dict[str, Any] = {
    "timestamp": None,
    "devices": [],
    "detector_status": {},
    "error": None,
}
_RECENT_ERRORS: List[Dict[str, Any]] = []


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_hex(value: Any) -> Optional[int]:
    if value is None:
        return None
    try:
        if isinstance(value, int):
            return value
        text = str(value).strip()
        if not text:
            return None
        return int(text, 16) if text.lower().startswith("0x") else int(text, 16)
    except Exception:
        return None


def _classify_device(device: Dict[str, Any], vid: Optional[int], pid: Optional[int]) -> str:
    text = " ".join([
        str(device.get("vendor") or ""),
        str(device.get("name") or ""),
        str(device.get("model") or ""),
    ]).lower()
    if (vid in RETRO_SHOOTER_VIDS and pid in RETRO_SHOOTER_PIDS) or "retro shooter" in text:
        return "retro_shooter"
    for marker, kind in SECONDARY_VENDOR_LABELS.items():
        if marker in text:
            return kind
    if device.get("type") == "mock" or bool(device.get("mock")):
        return "mock"
    return "unknown"


def _normalize_device(device: Dict[str, Any], index: int) -> Dict[str, Any]:
    vid = _parse_hex(device.get("vid"))
    pid = _parse_hex(device.get("pid"))
    device_type = _classify_device(device, vid, pid)
    device_id = device.get("id")
    if not device_id and vid is not None and pid is not None:
        device_id = f"{vid:04x}:{pid:04x}"
    if not device_id:
        device_id = f"gun-{index + 1}"
    player = RETRO_SHOOTER_PIDS.get(pid) if device_type == "retro_shooter" else None
    if not player:
        player = "P1" if index == 0 else "P2" if index == 1 else f"P{index + 1}"

    is_mock = bool(device.get("mock")) or device.get("type") == "mock"
    name = str(device.get("name") or "Light Gun Device")
    vendor = str(device.get("vendor") or "")
    model = name
    retro_match = device_type == "retro_shooter"
    features = device.get("features") if isinstance(device.get("features"), dict) else {}

    return {
        "id": str(device_id),
        "name": name,
        "vendor": vendor or ("Retro Shooter" if retro_match else "Unknown"),
        "model": model,
        "type": "mock" if is_mock else device_type,
        "device_family": device_type,
        "player": player,
        "vid": f"0x{vid:04X}" if vid is not None else device.get("vid"),
        "pid": f"0x{pid:04X}" if pid is not None else device.get("pid"),
        "connected": bool(device.get("connected", True)),
        "features": features,
        "calib_adjust": device.get("calib_adjust") or {},
        "notes": device.get("notes") or "",
        "retro_shooter_match": retro_match,
        "recommended": retro_match,
        "mock": is_mock,
        "source": "registry",
    }


def record_gunner_error(source: str, message: str) -> None:
    _RECENT_ERRORS.append({
        "timestamp": _iso_now(),
        "source": source,
        "message": str(message)[:240],
    })
    del _RECENT_ERRORS[:-10]


def get_recent_gunner_errors() -> List[Dict[str, Any]]:
    return list(_RECENT_ERRORS[-10:])


def get_last_gunner_scan() -> Dict[str, Any]:
    return deepcopy(_LAST_SCAN)


def scan_gunner_devices(detector: Optional[Any] = None) -> Dict[str, Any]:
    """Scan light-gun devices through the registry-backed detector."""
    started = time.perf_counter()
    status = get_detector_status()
    status["registry_usb_available"] = REGISTRY_USB_AVAILABLE
    status["authority"] = "registry"
    error = None
    raw_devices: List[Dict[str, Any]] = []

    try:
        active_detector = detector or multi_gun_detector_factory()
        raw_devices = active_detector.get_devices()
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        record_gunner_error("device_scan", error)

    devices = [
        _normalize_device(device, index)
        for index, device in enumerate(raw_devices or [])
        if isinstance(device, dict)
    ]
    retro_devices = [device for device in devices if device.get("retro_shooter_match")]
    mock_mode = any(device.get("mock") for device in devices)
    timestamp = _iso_now()
    result = {
        "devices": devices,
        "count": len(devices),
        "mock_mode": mock_mode,
        "detector_status": status,
        "last_scan": {
            "timestamp": timestamp,
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            "error": error,
        },
        "retro_shooter_detected": bool(retro_devices),
        "recommended_hardware": "Retro Shooter",
        "retro_shooter_match_count": len(retro_devices),
    }
    _LAST_SCAN.update({
        "timestamp": timestamp,
        "devices": devices,
        "detector_status": status,
        "error": error,
    })
    return result
