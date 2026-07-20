"""
Windows PnP topology detection for XInput-spoofed arcade encoder boards.

PactoTech/PactoTex boards can present to Windows as Xbox/XInput devices
using Microsoft's VID/PID. Chuck treats those descriptors as subordinate
evidence and promotes the logical cabinet board identity from the number of
XInput interfaces exposed by the composite device.
"""
from __future__ import annotations

import logging
import re
from collections import defaultdict
from types import SimpleNamespace
from typing import Any, Dict, Iterable, List, Optional

from .encoder_board_registry import (
    board_type_for_candidate,
    match_encoder_board_candidates,
)

logger = logging.getLogger(__name__)

XBOX_VID = "VID_045E"
XBOX_PID_360 = "PID_028E"
XBOX_PID_ONE = "PID_02EA"
XINPUT_VID_PIDS = {
    "045e:028e": (XBOX_VID, XBOX_PID_360),
    "045e:02ea": (XBOX_VID, XBOX_PID_ONE),
}

_IG_RE = re.compile(r"&IG_(\d{2})(?:\\|&|$)", re.IGNORECASE)


def detect_encoder_boards() -> List[Dict[str, Any]]:
    """Detect XInput-spoofed arcade encoder boards from Windows PnP nodes.

    The optional ``wmi`` package is not installed in the current local build,
    so this helper falls back to ``pywin32``/COM when needed. It never writes
    config and never raises to callers; failure returns an empty list so the
    rest of Chuck's detection chain can degrade normally.
    """
    try:
        nodes = _query_xinput_pnp_nodes()
        return _build_topology_boards_from_nodes(nodes)
    except Exception as exc:  # pragma: no cover - defensive hardware guard
        logger.warning("Encoder board topology scan failed: %s", exc)
        return []


def _query_xinput_pnp_nodes() -> List[Any]:
    """Read present Windows PnP entities for spoofed XInput VID/PID evidence."""
    nodes = _query_with_wmi_package()
    if nodes is not None:
        return nodes

    nodes = _query_with_win32com()
    if nodes is not None:
        return nodes

    nodes = _query_with_powershell()
    if nodes is not None:
        return nodes

    logger.warning(
        "Neither wmi, win32com, nor PowerShell PnP access is available; encoder board "
        "topology detection skipped"
    )
    return []


def _query_with_wmi_package() -> Optional[List[Any]]:
    try:
        import wmi  # type: ignore
    except ImportError:
        return None

    try:
        client = wmi.WMI()
        return [
            node
            for node in client.Win32_PnPEntity()
            if _matches_xinput_spoof(_device_id_from_node(node))
        ]
    except Exception as exc:
        logger.debug("wmi package PnP query failed: %s", exc)
        return []


def _query_with_win32com() -> Optional[List[Any]]:
    try:
        import win32com.client  # type: ignore
    except ImportError:
        return None

    query = (
        "SELECT DeviceID, Name, Manufacturer, PNPClass "
        "FROM Win32_PnPEntity "
        "WHERE DeviceID LIKE '%VID_045E%' "
        "AND (DeviceID LIKE '%PID_028E%' OR DeviceID LIKE '%PID_02EA%')"
    )

    try:
        service = win32com.client.GetObject("winmgmts:")
        return [
            node
            for node in service.ExecQuery(query)
            if _matches_xinput_spoof(_device_id_from_node(node))
        ]
    except Exception as exc:
        logger.debug("win32com PnP query failed: %s", exc)
        return []


def _query_with_powershell() -> Optional[List[Any]]:
    """Fallback Windows PnP query using built-in PowerShell cmdlets."""
    try:
        import json
        import platform
        import subprocess
    except Exception:
        return None

    if platform.system() != "Windows":
        return None

    command = (
        "Get-PnpDevice -Class 'HIDClass','XnaComposite','XboxComposite','HumanInterfaceDevice' "
        "-Status OK -ErrorAction SilentlyContinue | "
        "Select-Object InstanceId,FriendlyName,Class | ConvertTo-Json -Compress"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except Exception as exc:
        logger.debug("PowerShell PnP query failed: %s", exc)
        return []

    if result.returncode != 0 or not result.stdout.strip():
        logger.debug("PowerShell PnP query returned no usable output")
        return []

    try:
        raw = json.loads(result.stdout)
    except Exception as exc:
        logger.debug("PowerShell PnP JSON parse failed: %s", exc)
        return []

    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list):
        return []

    nodes: List[Any] = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        device_id = str(entry.get("InstanceId") or "")
        if not _matches_xinput_spoof(device_id):
            continue
        nodes.append(
            SimpleNamespace(
                DeviceID=device_id,
                Name=entry.get("FriendlyName"),
                Manufacturer=None,
                PNPClass=entry.get("Class"),
            )
        )
    return nodes


def _build_topology_boards_from_nodes(nodes: Iterable[Any]) -> List[Dict[str, Any]]:
    """Promote matching PnP nodes into logical Chuck board identities."""
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for node in nodes:
        device_id = _device_id_from_node(node)
        vid_pid = _extract_vid_pid(device_id)
        if not vid_pid:
            continue
        grouped[vid_pid].append({
            "device_id": device_id,
            "name": _name_from_node(node),
            "manufacturer": _manufacturer_from_node(node),
            "interface": _extract_interface(device_id),
        })

    boards: List[Dict[str, Any]] = []
    for vid_pid, entries in _iter_physical_device_groups(grouped):
        interfaces = sorted({
            entry["interface"]
            for entry in entries
            if entry.get("interface")
        })
        interface_count = len(interfaces)

        vid, pid = vid_pid.split(":", 1)
        descriptor_name = _first_present(entry.get("name") for entry in entries)
        if not descriptor_name or _is_generic_descriptor_name(descriptor_name):
            descriptor_name = _default_descriptor_name(vid_pid)
        descriptor_manufacturer = _first_present(
            entry.get("manufacturer") for entry in entries
        )

        # VID 045E / PID 028E (and the Xbox One variant) is shared by EVERY
        # XInput-mode device: 8BitDo and Brook pads, genuine Xbox controllers,
        # and PactoTech encoder boards all present the same spoofed identity.
        # Interface count alone is therefore NOT evidence of a PactoTech board.
        # Only assign a PactoTech identity when the Windows descriptor actually
        # names PactoTech; every other device gets a generic XInput identity
        # and may still be upgraded by the registry match below.
        descriptor_text = " ".join(
            part for part in (descriptor_name, descriptor_manufacturer) if part
        ).lower()
        is_pactotech_descriptor = any(
            keyword in descriptor_text
            for keyword in ("pactotech", "pactec", "pacto")
        )

        if is_pactotech_descriptor and interface_count == 2:
            board_name = "PactoTech 2000T"
            board_type = "Pacto_2000T"
            players = 2
        elif is_pactotech_descriptor and interface_count >= 4:
            board_name = "PactoTech 4000T"
            board_type = "Pacto_4000T"
            players = 4
        elif is_pactotech_descriptor:
            board_name = "PactoTech Encoder"
            board_type = "Pacto_Generic"
            players = max(interface_count, 1)
        else:
            board_name = descriptor_name or "XInput Controller"
            board_type = "Generic_XInput"
            players = max(interface_count, 1)

        # Vendor defaults to the descriptor's reported manufacturer for
        # non-PactoTech devices. A cabinet-authoritative registry match below
        # may override this with the registry family name.
        fallback_vendor = (
            "PactoTech" if is_pactotech_descriptor
            else (descriptor_manufacturer or "Unknown")
        )
        raw_device_ids = [
            entry["device_id"]
            for entry in entries
            if entry.get("device_id")
        ]

        candidate_seed = {
            "vid": f"0x{vid}",
            "pid": f"0x{pid}",
            "vid_pid": vid_pid,
            "name": descriptor_name,
            "manufacturer": descriptor_manufacturer,
            "product_string": descriptor_name,
            "windows_descriptor": descriptor_name,
            "xinput_interfaces": interfaces,
            "raw_device_ids": raw_device_ids,
            "xinput_nodes": len(raw_device_ids),
            "detection_source": "windows_pnp_xinput_topology",
            "source": "encoder_detector_pnp_topology",
        }
        board_candidates = match_encoder_board_candidates(candidate_seed, include_fallback=True)
        selected_authority = board_candidates[0] if board_candidates else None

        if selected_authority and selected_authority.get("authority_status") == "cabinet_authoritative":
            board_name = f"{selected_authority.get('family', '').split('/')[0]} {selected_authority.get('model')}".strip()
            board_type = board_type_for_candidate(selected_authority) or board_type
            players = selected_authority.get("players_supported") or players
            confidence = selected_authority.get("confidence") or 0.98
            board_class = selected_authority.get("board_class")
            authority_status = selected_authority.get("authority_status")
            registry_id = selected_authority.get("registry_id")
            resolved_vendor = (
                (selected_authority.get("family") or "").split("/")[0].strip()
                or fallback_vendor
            )
        else:
            confidence = 0.98 if interface_count in {2, 4} or interface_count > 4 else 0.65
            board_class = selected_authority.get("board_class") if selected_authority else None
            authority_status = selected_authority.get("authority_status") if selected_authority else None
            registry_id = selected_authority.get("registry_id") if selected_authority else None
            resolved_vendor = fallback_vendor

        boards.append({
            "vid": f"0x{vid}",
            "pid": f"0x{pid}",
            "vid_pid": vid_pid,
            "name": board_name,
            "vendor": resolved_vendor,
            "manufacturer": resolved_vendor,
            "type": "keyboard_encoder",
            "board_type": board_type,
            "players": players,
            "parent_hub": _parent_hub_key(vid_pid, raw_device_ids),
            "xinput_nodes": len(raw_device_ids),
            "xinput_interfaces": interfaces,
            "detected": True,
            "known": True,
            "source": "encoder_detector_pnp_topology",
            "detection_source": "windows_pnp_xinput_topology",
            "confidence": confidence,
            "registry_id": registry_id,
            "board_class": board_class,
            "authority_status": authority_status,
            "cabinet_authoritative": (
                selected_authority.get("cabinet_authoritative")
                if selected_authority else None
            ),
            "arcade_stick_authoritative": (
                selected_authority.get("arcade_stick_authoritative")
                if selected_authority else None
            ),
            "requires_operator_declaration": (
                selected_authority.get("requires_operator_declaration")
                if selected_authority else None
            ),
            "board_candidates": board_candidates,
            "selected_authority": selected_authority,
            "product_string": descriptor_name,
            "manufacturer_string": descriptor_manufacturer,
            "windows_descriptor": descriptor_name,
            "usb_descriptor": {
                "vid": f"0x{vid}",
                "pid": f"0x{pid}",
                "vid_pid": vid_pid,
                "product_string": descriptor_name,
                "manufacturer_string": descriptor_manufacturer,
                "windows_descriptor": descriptor_name,
                "raw_device_ids": raw_device_ids,
                "label": "XInput-spoofed USB descriptor",
            },
            "raw_device_ids": raw_device_ids,
        })

        logger.info(
            "Detected %s from %d PnP nodes and interfaces=%s",
            board_name,
            len(raw_device_ids),
            ",".join(interfaces) or "none",
        )

    return boards


def _iter_physical_device_groups(
    grouped: Dict[str, List[Dict[str, Any]]],
) -> Iterable[tuple[str, List[Dict[str, Any]]]]:
    for vid_pid, entries in sorted(grouped.items()):
        for device_entries in _partition_by_physical_device(entries):
            yield vid_pid, device_entries


def _usb_interface_anchor(entry: Dict[str, Any]) -> Optional[str]:
    """Shared USB container key linking one physical device's IG_xx nodes."""
    if not entry.get("interface"):
        return None
    device_id = str(entry.get("device_id") or "").upper()
    if not device_id.startswith("USB\\"):
        return None
    tail = device_id.rsplit("\\", 1)[-1]
    match = re.match(r"(.+)&0&\d{2}$", tail)
    return match.group(1) if match else None


def _partition_by_physical_device(
    entries: List[Dict[str, Any]],
) -> List[List[Dict[str, Any]]]:
    """Split same-VID/PID nodes into one group per physical composite device.

    Every XInput-mode device wears Microsoft's VID/PID, so a spare Xbox-style
    pad plugged in beside the cabinet encoder would otherwise merge into the
    encoder's record and corrupt its interface topology. USB interface nodes
    (``...&IG_xx\\<container>&0&<port>``) share a per-device container key;
    that anchor separates physical devices. HID children and USB parents carry
    no cross-layer anchor: with at most one anchored device the whole group
    stays together (the shipped single-board appliance case, byte-identical to
    prior behavior); with several anchored devices the unanchored nodes are
    left out rather than guessed into the wrong board.
    """
    anchored: Dict[str, List[Dict[str, Any]]] = {}
    unanchored_count = 0
    for entry in entries:
        anchor = _usb_interface_anchor(entry)
        if anchor is None:
            unanchored_count += 1
        else:
            anchored.setdefault(anchor, []).append(entry)

    if len(anchored) <= 1:
        return [entries]

    if unanchored_count:
        logger.debug(
            "%d PnP node(s) without a USB interface anchor left unattached across %d physical XInput devices",
            unanchored_count,
            len(anchored),
        )
    return list(anchored.values())


def _matches_xinput_spoof(device_id: str) -> bool:
    return _extract_vid_pid(device_id) in XINPUT_VID_PIDS


def _extract_vid_pid(device_id: str) -> Optional[str]:
    upper = device_id.upper()
    for vid_pid, (vid_token, pid_token) in XINPUT_VID_PIDS.items():
        if vid_token in upper and pid_token in upper:
            return vid_pid
    return None


def _default_descriptor_name(vid_pid: str) -> str:
    if vid_pid == "045e:028e":
        return "Xbox 360 Controller for Windows"
    if vid_pid == "045e:02ea":
        return "Xbox One Controller"
    return "XInput Controller"


def _is_generic_descriptor_name(value: str) -> bool:
    return value.strip().lower() in {
        "usb input device",
        "hid-compliant game controller",
        "hid-compliant vendor-defined device",
    }


def _extract_interface(device_id: str) -> Optional[str]:
    match = _IG_RE.search(device_id)
    if not match:
        return None
    return f"IG_{match.group(1)}"


def _parent_hub_key(vid_pid: str, raw_device_ids: List[str]) -> str:
    for device_id in raw_device_ids:
        upper = device_id.upper()
        if "\\USB\\" in f"\\{upper}" and "&IG_" in upper:
            tail = upper.rsplit("\\", 1)[-1]
            match = re.match(r"(.+)&0&\d{2}$", tail)
            if match:
                return f"{vid_pid}:{match.group(1)}"
    return f"{vid_pid}:xinput_topology"


def _device_id_from_node(node: Any) -> str:
    return str(
        getattr(node, "DeviceID", None)
        or getattr(node, "PNPDeviceID", None)
        or ""
    )


def _name_from_node(node: Any) -> Optional[str]:
    return _clean_string(
        getattr(node, "Name", None)
        or getattr(node, "Caption", None)
        or getattr(node, "Description", None)
    )


def _manufacturer_from_node(node: Any) -> Optional[str]:
    return _clean_string(getattr(node, "Manufacturer", None))


def _clean_string(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _first_present(values: Iterable[Optional[str]]) -> Optional[str]:
    for value in values:
        if value:
            return value
    return None
