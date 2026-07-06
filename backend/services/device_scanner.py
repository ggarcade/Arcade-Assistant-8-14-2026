"""Runtime USB/HID device scanner.

Attempts to enumerate every connected HID/XInput device so the UI can display
raw hardware inventory regardless of prior classification.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import platform
import re
import subprocess
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

_HID_IMPORT_ERROR: str | None = None
_USB_IMPORT_ERROR: str | None = None
_PYGAME_IMPORT_ERROR: str | None = None
_LAST_HID_ENUMERATION_ERROR: str | None = None
_LAST_USB_ENUMERATION_ERROR: str | None = None
_LAST_PNP_ENUMERATION_ERROR: str | None = None

try:  # hidapi-based enumeration (preferred for HID class devices)
    import hid  # type: ignore
except Exception as exc:  # pragma: no cover
    _HID_IMPORT_ERROR = str(exc)
    hid = None  # type: ignore

try:
    import usb.core  # type: ignore
    import usb.util  # type: ignore
except Exception as exc:  # pragma: no cover
    _USB_IMPORT_ERROR = str(exc)
    usb = None  # type: ignore

try:  # pygame for XInput/gamepad detection
    import pygame
    if not pygame.get_init():
        pygame.init()
    if not pygame.joystick.get_init():
        pygame.joystick.init()
except Exception as exc:  # pragma: no cover
    _PYGAME_IMPORT_ERROR = str(exc)
    pygame = None  # type: ignore


def _format_hex(value: int | str | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        if value.startswith("0x"):
            return value.lower()
        try:
            value_int = int(value, 16)
        except ValueError:
            return None
        return f"0x{value_int:04x}"
    return f"0x{value:04x}"


def _hid_enumeration() -> List[Dict[str, Any]]:
    global _LAST_HID_ENUMERATION_ERROR
    devices: List[Dict[str, Any]] = []
    if not hid:
        return devices

    try:
        for info in hid.enumerate():
            vid = _format_hex(info.get("vendor_id"))
            pid = _format_hex(info.get("product_id"))
            device_id = info.get("path") or f"HID::{vid}:{pid}"
            devices.append(
                {
                    "device_id": str(device_id),
                    "vid": vid,
                    "pid": pid,
                    "product": info.get("product_string"),
                    "manufacturer": info.get("manufacturer_string"),
                    "interface": "hid",
                    "usage_page": info.get("usage_page"),
                    "usage": info.get("usage"),
                    "xinput": False,
                    "timestamp": dt.datetime.utcnow().isoformat(),
                }
            )
        _LAST_HID_ENUMERATION_ERROR = None
    except Exception as exc:  # pragma: no cover - hardware dependent
        _LAST_HID_ENUMERATION_ERROR = str(exc)
        logger.debug("HID enumeration failed: %s", exc)
    return devices


def _usb_enumeration() -> List[Dict[str, Any]]:
    global _LAST_USB_ENUMERATION_ERROR
    devices: List[Dict[str, Any]] = []
    if usb is None:  # pragma: no cover - optional dependency
        return devices
    try:
        for dev in usb.core.find(find_all=True):
            vid = _format_hex(dev.idVendor)
            pid = _format_hex(dev.idProduct)
            device_id = f"USB\\VID_{vid[2:].upper() if vid else '0000'}&PID_{pid[2:].upper() if pid else '0000'}"
            devices.append(
                {
                    "device_id": device_id,
                    "vid": vid,
                    "pid": pid,
                    "product": usb.util.get_string(dev, dev.iProduct) if dev.iProduct else None,
                    "manufacturer": usb.util.get_string(dev, dev.iManufacturer) if dev.iManufacturer else None,
                    "interface": "usb",
                    "usage_page": None,
                    "usage": None,
                    "xinput": False,
                    "timestamp": dt.datetime.utcnow().isoformat(),
                }
            )
        _LAST_USB_ENUMERATION_ERROR = None
    except Exception as exc:  # pragma: no cover
        _LAST_USB_ENUMERATION_ERROR = str(exc)
        logger.debug("USB enumeration failed: %s", exc)
    return devices


def _xinput_enumeration() -> List[Dict[str, Any]]:
    """Enumerate XInput/gamepad devices using pygame.
    
    XInput devices (like PactoTech-2000T in gamepad mode) don't show up
    in HID enumeration because Windows uses a different driver for them.
    """
    devices: List[Dict[str, Any]] = []
    if pygame is None:
        logger.debug("pygame not available for XInput enumeration")
        return devices

    try:
        # Do not call pygame.joystick.quit() here. It is process-wide and
        # invalidates live learn-wizard joystick handles in InputDetectionService.
        if not pygame.get_init():
            pygame.init()
        if not pygame.joystick.get_init():
            pygame.joystick.init()
        
        joystick_count = pygame.joystick.get_count()
        logger.info("XInput enumeration found %d joystick(s)", joystick_count)
        
        for i in range(joystick_count):
            try:
                js = pygame.joystick.Joystick(i)
                js.init()
                name = js.get_name()
                
                # Create a unique device ID for this joystick
                device_id = f"XINPUT\\JOYSTICK_{i}\\{name.replace(' ', '_').upper()}"
                
                # pygame does not expose a real USB VID/PID for XInput devices,
                # and VID 045E / PID 028E is shared by EVERY XInput-mode device
                # (8BitDo, Brook, genuine Xbox pads, PactoTech encoders). Do NOT
                # fabricate a VID/PID from the name -- that is what previously
                # forced an Xbox/arcade-encoder identity onto ordinary gamepads
                # (e.g. "8BitDo ... Controller" matched the word "controller").
                # Leave VID/PID as None and classify by the real product name so
                # downstream code keeps the device's true identity.
                lowered = name.lower()
                vid = None
                pid = None
                manufacturer = "XInput Device"
                suggested_role = None

                if "8bitdo" in lowered:
                    manufacturer = "8BitDo"
                    suggested_role = "gamepad"
                elif "brook" in lowered:
                    manufacturer = "Brook"
                    suggested_role = "arcade_encoder"
                elif "pacto" in lowered or "pactec" in lowered:
                    manufacturer = "PactoTech"
                    suggested_role = "arcade_encoder"
                elif "xbox" in lowered or "controller" in lowered:
                    # Generic XInput pad, or a controller we cannot name more
                    # precisely. Default to the safe gamepad role, never encoder.
                    suggested_role = "gamepad"

                devices.append({
                    "device_id": device_id,
                    "vid": vid,
                    "pid": pid,
                    "product": name,
                    "manufacturer": manufacturer,
                    "interface": "xinput",
                    "usage_page": None,
                    "usage": None,
                    "xinput": True,
                    "joystick_index": i,
                    "num_buttons": js.get_numbuttons(),
                    "num_axes": js.get_numaxes(),
                    "num_hats": js.get_numhats(),
                    "suggested_role": suggested_role,
                    "timestamp": dt.datetime.utcnow().isoformat(),
                })
                
                logger.info("XInput device %d: %s (%d buttons, %d axes, %d hats)",
                           i, name, js.get_numbuttons(), js.get_numaxes(), js.get_numhats())
                
            except Exception as e:
                logger.debug("Failed to enumerate joystick %d: %s", i, e)
                
    except Exception as exc:
        logger.debug("XInput enumeration failed: %s", exc)
    
    return devices


_VID_PID_RE = re.compile(r"VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})", re.IGNORECASE)


def _controller_profile_for_vid_pid(vid: str, pid: str):
    try:
        from backend.services.gamepad_detector import load_controller_profiles
    except Exception:
        return None
    vid_clean = str(vid or "").lower().replace("0x", "").strip()
    pid_clean = str(pid or "").lower().replace("0x", "").strip()
    try:
        profiles = load_controller_profiles()
    except Exception:
        return None
    for profile in profiles.values():
        for identifier in profile.usb_identifiers:
            profile_vid = str(identifier.get("vid") or "").lower().replace("0x", "").strip()
            profile_pid = str(identifier.get("pid") or "").lower().replace("0x", "").strip()
            if vid_clean == profile_vid and pid_clean == profile_pid:
                return profile
    return None


def _pnp_entries_to_gamepad_devices(entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    grouped: Dict[str, Dict[str, Any]] = {}
    for entry in entries:
        instance_id = str(entry.get("InstanceId") or entry.get("instance_id") or "")
        match = _VID_PID_RE.search(instance_id)
        if not match:
            continue
        vid = match.group(1).lower()
        pid = match.group(2).lower()
        vid_pid = f"{vid}:{pid}"
        friendly = str(entry.get("FriendlyName") or entry.get("friendly_name") or "").strip()
        pnp_class = str(entry.get("Class") or entry.get("class") or "").strip()
        profile = _controller_profile_for_vid_pid(vid, pid)
        friendly_lower = friendly.lower()
        pnp_class_lower = pnp_class.lower()
        looks_like_controller = bool(
            profile
            or "game controller" in friendly_lower
            or "xbox" in friendly_lower
            or pnp_class_lower in {"xnacomposite", "xboxcomposite"}
            or "&ig_" in instance_id.lower()
        )
        if not looks_like_controller:
            continue

        existing = grouped.get(vid_pid)
        existing_score = int(existing.get("_score", 0)) if existing else -1
        score = 0
        if profile:
            score += 20
        if pnp_class_lower in {"xnacomposite", "xboxcomposite"}:
            score += 10
        if "game controller" in friendly_lower:
            score += 5
        if friendly and friendly_lower not in {
            "usb input device",
            "hid-compliant game controller",
        }:
            score += 2
        if existing is not None and existing_score > score:
            continue

        product = (
            profile.name
            if profile
            else friendly
            or "Windows PnP game controller"
        )
        manufacturer = profile.manufacturer if profile else "Windows PnP"
        device = {
            "_score": score,
            "device_id": f"PNP\\VID_{vid.upper()}&PID_{pid.upper()}",
            "vid": f"0x{vid}",
            "pid": f"0x{pid}",
            "product": product,
            "manufacturer": manufacturer,
            "interface": "xinput_pnp" if pnp_class_lower in {"xnacomposite", "xboxcomposite"} else "hid_pnp",
            "usage_page": None,
            "usage": None,
            "xinput": bool(pnp_class_lower in {"xnacomposite", "xboxcomposite"} or "xbox" in friendly_lower),
            "suggested_role": "gamepad",
            "profile_id": profile.profile_id if profile else None,
            "has_profile": bool(profile),
            "pnp_class": pnp_class,
            "pnp_friendly_name": friendly,
            "source": "windows_pnp",
            "timestamp": dt.datetime.utcnow().isoformat(),
        }
        _apply_encoder_registry_candidate(device)
        grouped[vid_pid] = device

    devices = []
    for device in grouped.values():
        device.pop("_score", None)
        devices.append(device)
    return devices


_CHUCK_ENCODER_TEXT_TOKENS = (
    "brook",
    "pacto",
    "paxco",
    "pactotech",
    "pactotex",
    "ultimarc",
    "i-pac",
    "ipac",
    "j-pac",
    "jpac",
)

_HANDHELD_CONTROLLER_TEXT_TOKENS = (
    "8bitdo",
    "ultimate wireless",
    "dualshock",
    "dualsense",
    "playstation",
    "switch pro",
    "nintendo",
    "xbox wireless",
    "gamepad",
)


def _pnp_entry_text(entry: Dict[str, Any]) -> str:
    return " ".join(
        str(entry.get(key) or "")
        for key in ("FriendlyName", "friendly_name", "Manufacturer", "manufacturer", "InstanceId", "instance_id")
    ).lower()


def _apply_pnp_role_boundaries(device: Dict[str, Any], source_text: str) -> None:
    vid = str(device.get("vid") or "").lower()
    pid = str(device.get("pid") or "").lower()
    if vid == "0xfafa":
        device["is_led_device"] = True
        device["suggested_role"] = "led_controller"
        device["controller_domain"] = "led_blinky"
        device["hidden_from_controller_chuck"] = True
        device["chuck_hidden_reason"] = (
            "FAFA devices are LED-Wiz/LED controller hardware; LEDBlinky owns them."
        )
        return

    if "8bitdo" in source_text:
        device["suggested_role"] = "gamepad"
        device["controller_domain"] = "controller_wizard"
        device["hidden_from_controller_chuck"] = True
        device["chuck_hidden_reason"] = (
            "Handheld/gamepad devices belong to Controller Wizard, not Controller Chuck."
        )
        return

    if any(token in source_text for token in _CHUCK_ENCODER_TEXT_TOKENS):
        device["suggested_role"] = "arcade_encoder"
        device["controller_domain"] = "controller_chuck"
        device["requires_operator_declaration"] = True
        device["ready_for_input_learn"] = False
        device["candidate_reason"] = (
            "Descriptor matches a known arcade encoder family; operator proof is still required."
        )
        return

    if any(token in source_text for token in _HANDHELD_CONTROLLER_TEXT_TOKENS):
        device["suggested_role"] = "gamepad"
        device["controller_domain"] = "controller_wizard"
        device["hidden_from_controller_chuck"] = True
        device["chuck_hidden_reason"] = (
            "Handheld/gamepad devices belong to Controller Wizard, not Controller Chuck."
        )
        return

    device["suggested_role"] = "unknown_hid"
    device["requires_operator_declaration"] = True
    device["ready_for_input_learn"] = False
    device["candidate_reason"] = (
        "Windows reports this HID device, but Chuck cannot prove it is a cabinet encoder."
    )


def _apply_encoder_registry_candidate(device: Dict[str, Any]) -> None:
    """Promote registry-matched PnP devices to Chuck candidates, never authority."""
    if device.get("controller_domain") in {"controller_wizard", "led_blinky"}:
        return
    try:
        from .encoder_board_registry import (
            match_encoder_board_candidates,
            select_primary_authority,
        )

        candidates = match_encoder_board_candidates(device, include_fallback=False)
        selected = select_primary_authority(candidates)
    except Exception as exc:
        logger.debug("Encoder registry candidate check skipped: %s", exc)
        return

    if not selected or selected.get("board_class") == "unknown_hid":
        return

    if selected.get("requires_operator_declaration"):
        # WHY(CHUCK-BOARD-DECL): Brook/Pacto-style XInput boards can present as
        # plain Xbox controllers in Windows; surface the candidate, but require
        # operator declaration before Chuck treats it as cabinet hardware.
        device["suggested_role"] = "arcade_encoder"
        device["controller_domain"] = "controller_chuck"
        device["requires_operator_declaration"] = True
        device["ready_for_input_learn"] = False
        device["board_candidates"] = candidates
        device["selected_authority"] = selected
        label = " ".join(
            str(selected.get(key) or "").strip()
            for key in ("family", "model")
            if selected.get(key)
        ).strip()
        device["candidate_reason"] = (
            f"Encoder registry matched {label or 'an arcade-control board'}; "
            "operator proof is required before cabinet authority."
        )


def _pnp_entries_to_hid_devices(entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    grouped: Dict[str, Dict[str, Any]] = {}
    allowed_classes = {
        "hidclass",
        "keyboard",
        "xnacomposite",
        "xboxcomposite",
        "humaninterfacedevice",
    }
    for entry in entries:
        instance_id = str(entry.get("InstanceId") or entry.get("instance_id") or "")
        match = _VID_PID_RE.search(instance_id)
        if not match:
            continue
        pnp_class = str(entry.get("Class") or entry.get("class") or "").strip()
        pnp_class_lower = pnp_class.lower()
        if pnp_class_lower not in allowed_classes:
            continue

        vid = match.group(1).lower()
        pid = match.group(2).lower()
        vid_pid = f"{vid}:{pid}"
        friendly = str(entry.get("FriendlyName") or entry.get("friendly_name") or "").strip()
        manufacturer = str(entry.get("Manufacturer") or entry.get("manufacturer") or "").strip()
        source_text = _pnp_entry_text(entry)

        existing = grouped.get(vid_pid)
        existing_score = int(existing.get("_score", 0)) if existing else -1
        score = 0
        if friendly and friendly.lower() not in {
            "usb input device",
            "hid-compliant consumer control device",
            "hid-compliant vendor-defined device",
            "hid keyboard device",
            "hid-compliant game controller",
        }:
            score += 4
        if manufacturer:
            score += 2
        if any(token in source_text for token in _CHUCK_ENCODER_TEXT_TOKENS):
            score += 20
        if "8bitdo" in source_text:
            score += 12
        if vid == "fafa":
            score += 12
        if existing is not None and existing_score > score:
            continue

        interface = "windows_pnp_hid"
        if pnp_class_lower == "keyboard":
            interface = "windows_pnp_keyboard"
        elif pnp_class_lower in {"xnacomposite", "xboxcomposite"}:
            interface = "xinput_pnp"

        device = {
            "_score": score,
            "device_id": f"PNP\\VID_{vid.upper()}&PID_{pid.upper()}",
            "vid": f"0x{vid}",
            "pid": f"0x{pid}",
            "product": friendly or "Windows PnP HID device",
            "manufacturer": manufacturer or "Windows PnP",
            "interface": interface,
            "usage_page": None,
            "usage": None,
            "xinput": bool(pnp_class_lower in {"xnacomposite", "xboxcomposite"} or "xbox" in source_text),
            "pnp_class": pnp_class,
            "pnp_friendly_name": friendly,
            "source": "windows_pnp_hid",
            "timestamp": dt.datetime.utcnow().isoformat(),
        }
        _apply_pnp_role_boundaries(device, source_text)
        _apply_encoder_registry_candidate(device)
        grouped[vid_pid] = device

    devices = []
    for device in grouped.values():
        device.pop("_score", None)
        devices.append(device)
    return devices


def _windows_pnp_gamepad_enumeration() -> List[Dict[str, Any]]:
    if platform.system().lower() != "windows":
        return []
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
        logger.debug("Windows PnP gamepad enumeration failed: %s", exc)
        return []
    if result.returncode != 0 or not result.stdout.strip():
        return []
    try:
        raw = json.loads(result.stdout)
    except Exception as exc:
        logger.debug("Windows PnP gamepad JSON parse failed: %s", exc)
        return []
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    return _pnp_entries_to_gamepad_devices([entry for entry in raw if isinstance(entry, dict)])


def _windows_pnp_hid_enumeration() -> List[Dict[str, Any]]:
    global _LAST_PNP_ENUMERATION_ERROR
    if platform.system().lower() != "windows":
        return []
    command = (
        "Get-PnpDevice -PresentOnly -Status OK -ErrorAction SilentlyContinue | "
        "Where-Object { "
        "$_.Class -in @('HIDClass','Keyboard','XnaComposite','XboxComposite','HumanInterfaceDevice') "
        "-and $_.InstanceId -match 'VID_[0-9A-Fa-f]{4}&PID_[0-9A-Fa-f]{4}' "
        "} | "
        "Select-Object InstanceId,FriendlyName,Class,Manufacturer | ConvertTo-Json -Compress"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except Exception as exc:
        _LAST_PNP_ENUMERATION_ERROR = str(exc)
        logger.debug("Windows PnP HID enumeration failed: %s", exc)
        return []
    if result.returncode != 0:
        _LAST_PNP_ENUMERATION_ERROR = (result.stderr or "Get-PnpDevice failed").strip()
        return []
    if not result.stdout.strip():
        _LAST_PNP_ENUMERATION_ERROR = None
        return []
    try:
        raw = json.loads(result.stdout)
    except Exception as exc:
        _LAST_PNP_ENUMERATION_ERROR = str(exc)
        logger.debug("Windows PnP HID JSON parse failed: %s", exc)
        return []
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list):
        _LAST_PNP_ENUMERATION_ERROR = "Get-PnpDevice returned non-list JSON"
        return []
    _LAST_PNP_ENUMERATION_ERROR = None
    return _pnp_entries_to_hid_devices([entry for entry in raw if isinstance(entry, dict)])


def _pyusb_backend_status() -> Dict[str, Any]:
    if usb is None:
        return {
            "import_ok": False,
            "backend_ok": False,
            "error": _USB_IMPORT_ERROR or "pyusb import failed",
        }
    try:
        from usb.backend import libusb0, libusb1  # type: ignore
    except Exception as exc:  # pragma: no cover - optional backend package guard
        return {
            "import_ok": True,
            "backend_ok": False,
            "error": str(exc),
        }

    errors: List[str] = []
    for backend_module in (libusb1, libusb0):
        try:
            backend = backend_module.get_backend()
            if backend is not None:
                return {
                    "import_ok": True,
                    "backend_ok": True,
                    "backend": getattr(backend_module, "__name__", str(backend_module)),
                    "error": None,
                }
        except Exception as exc:  # pragma: no cover - backend-dependent
            errors.append(f"{getattr(backend_module, '__name__', 'backend')}: {exc}")
    return {
        "import_ok": True,
        "backend_ok": False,
        "backend": None,
        "error": "; ".join(errors) or "No libusb backend found",
    }


def get_scanner_capabilities(*, include_counts: bool = False) -> Dict[str, Any]:
    """Return a truthful runtime capability report for Chuck hardware scanning."""
    hid_count: int | None = None
    hid_enum_ok = hid is not None
    hid_enum_error = _HID_IMPORT_ERROR
    if hid is not None and include_counts:
        try:
            hid_count = len(hid.enumerate())
            hid_enum_ok = True
            hid_enum_error = None
        except Exception as exc:  # pragma: no cover - hardware dependent
            hid_enum_ok = False
            hid_enum_error = str(exc)
    elif hid is not None and _LAST_HID_ENUMERATION_ERROR:
        hid_enum_ok = False
        hid_enum_error = _LAST_HID_ENUMERATION_ERROR

    usb_status = _pyusb_backend_status()
    pnp_count: int | None = None
    pnp_ok = platform.system().lower() == "windows"
    pnp_error = _LAST_PNP_ENUMERATION_ERROR
    if include_counts and pnp_ok:
        try:
            pnp_count = len(_windows_pnp_hid_enumeration())
            pnp_error = _LAST_PNP_ENUMERATION_ERROR
        except Exception as exc:  # pragma: no cover - defensive
            pnp_ok = False
            pnp_error = str(exc)

    warnings: List[Dict[str, str]] = []
    if hid is None:
        warnings.append({
            "code": "hid_import_unavailable",
            "summary": "Python HID import failed; using Windows PnP fallback where available.",
            "detail": _HID_IMPORT_ERROR or "hidapi import failed",
        })
    elif not hid_enum_ok:
        warnings.append({
            "code": "hid_enumeration_unavailable",
            "summary": "Python HID imported but enumeration failed.",
            "detail": hid_enum_error or "hid.enumerate failed",
        })
    if not usb_status["backend_ok"]:
        warnings.append({
            "code": "pyusb_backend_unavailable",
            "summary": "PyUSB has no usable libusb backend; Chuck will rely on HID/PnP evidence.",
            "detail": usb_status.get("error") or "No libusb backend found",
        })
    if platform.system().lower() == "windows" and not pnp_ok:
        warnings.append({
            "code": "windows_pnp_unavailable",
            "summary": "Windows PnP fallback is unavailable.",
            "detail": pnp_error or "Get-PnpDevice could not be used",
        })

    inventory_available = bool(
        hid_enum_ok
        or usb_status["backend_ok"]
        or pnp_ok
        or pygame is not None
    )

    return {
        "platform": platform.system(),
        "hid_import_ok": hid is not None,
        "hid_import_error": _HID_IMPORT_ERROR,
        "hid_enumeration_ok": hid_enum_ok,
        "hid_enumeration_error": hid_enum_error,
        "hid_device_count": hid_count,
        "pyusb_import_ok": bool(usb_status["import_ok"]),
        "pyusb_backend_ok": bool(usb_status["backend_ok"]),
        "pyusb_backend": usb_status.get("backend"),
        "pyusb_backend_error": usb_status.get("error"),
        "pygame_ok": pygame is not None,
        "pygame_error": _PYGAME_IMPORT_ERROR,
        "windows_pnp_available": pnp_ok,
        "windows_pnp_error": pnp_error,
        "windows_pnp_device_count": pnp_count,
        "inventory_available": inventory_available,
        "warnings": warnings,
    }


def _authoritative_encoder_boards() -> List[Dict[str, Any]]:
    if platform.system().lower() != "windows":
        return []
    try:
        from backend.services.encoder_detector import detect_encoder_boards
    except Exception as exc:  # pragma: no cover - defensive import guard
        logger.debug("Encoder topology detector unavailable: %s", exc)
        return []

    boards = detect_encoder_boards()
    authoritative: List[Dict[str, Any]] = []
    for board in boards:
        registry_id = str(board.get("registry_id") or "").lower()
        board_class = str(board.get("board_class") or "").lower()
        authority_status = str(board.get("authority_status") or "").lower()
        name_text = " ".join(
            str(board.get(key) or "")
            for key in ("name", "vendor", "manufacturer", "product_string", "windows_descriptor")
        ).lower()
        if (
            authority_status == "cabinet_authoritative"
            or board_class == "cabinet_encoder"
            or registry_id.startswith("pactotech_")
            or any(token in name_text for token in ("pactotech", "pactotex", "pacto"))
        ):
            authoritative.append(board)
    return authoritative


def _encoder_board_summary_device(board: Dict[str, Any]) -> Dict[str, Any]:
    board_label = board.get("name") or board.get("product_string") or "Arcade encoder board"
    board_key = (
        board.get("parent_hub")
        or board.get("registry_id")
        or board.get("vid_pid")
        or board_label
    )
    return {
        "device_id": f"ENCODER_TOPOLOGY\\{str(board_key).replace(' ', '_').upper()}",
        "vid": board.get("vid"),
        "pid": board.get("pid"),
        "product": board_label,
        "manufacturer": board.get("vendor") or board.get("manufacturer") or "Arcade Encoder",
        "interface": "xinput_topology",
        "usage_page": None,
        "usage": None,
        "xinput": True,
        "suggested_role": "arcade_encoder",
        "device_class": board.get("board_class") or "cabinet_encoder",
        "controller_domain": "controller_chuck",
        "hidden_from_console_wizard": True,
        "wizard_hidden_reason": "Arcade encoder/control-panel device; Controller Chuck owns this mapping.",
        "board_type": board.get("board_type"),
        "registry_id": board.get("registry_id"),
        "players": board.get("players"),
        "xinput_nodes": board.get("xinput_nodes"),
        "xinput_interfaces": board.get("xinput_interfaces") or [],
        "confidence": board.get("confidence"),
        "detection_source": board.get("detection_source"),
        "source": board.get("source") or "encoder_detector_pnp_topology",
        "timestamp": dt.datetime.utcnow().isoformat(),
    }


def _is_clear_handheld_gamepad(device: Dict[str, Any]) -> bool:
    text = " ".join(
        str(device.get(key) or "")
        for key in ("product", "manufacturer", "name", "device_id")
    ).lower()
    return any(
        token in text
        for token in (
            "8bitdo",
            "ultimate wireless",
            "dualshock",
            "dualsense",
            "playstation",
            "switch pro",
            "nintendo",
            "logitech",
            "xbox wireless",
        )
    )


def _is_generic_xinput_gamepad_name(device: Dict[str, Any]) -> bool:
    interface = str(device.get("interface") or "").lower()
    if not device.get("xinput") or not interface.startswith("xinput"):
        return False
    if device.get("suggested_role") == "arcade_encoder":
        return True
    if _is_clear_handheld_gamepad(device):
        return False
    text = " ".join(
        str(device.get(key) or "")
        for key in ("product", "manufacturer", "name")
    ).lower()
    return any(token in text for token in ("xbox", "xinput", "controller", "gamepad"))


def _apply_encoder_board_identity(
    snapshot: Dict[str, Dict[str, Any]],
    encoder_boards: List[Dict[str, Any]],
) -> None:
    """Annotate XInput devices that belong to cabinet encoder topology."""
    if not encoder_boards:
        return

    for board in encoder_boards:
        summary = _encoder_board_summary_device(board)
        snapshot.setdefault(summary["device_id"], summary)

    remaining_slots = sum(
        int(board.get("players") or len(board.get("xinput_interfaces") or []) or 1)
        for board in encoder_boards
    )
    if remaining_slots <= 0:
        return

    primary_board = encoder_boards[0]
    candidates = sorted(
        (
            device
            for device in snapshot.values()
            if _is_generic_xinput_gamepad_name(device)
        ),
        key=lambda device: int(device.get("joystick_index") or 0),
    )

    for device in candidates[:remaining_slots]:
        device["suggested_role"] = "arcade_encoder"
        device["device_class"] = primary_board.get("board_class") or "cabinet_encoder"
        device["controller_domain"] = "controller_chuck"
        device["hidden_from_console_wizard"] = True
        device["wizard_hidden_reason"] = (
            "XInput topology matched an arcade encoder board; Controller Chuck owns this mapping."
        )
        device["encoder_board"] = {
            "product": primary_board.get("name") or primary_board.get("product_string"),
            "registry_id": primary_board.get("registry_id"),
            "board_type": primary_board.get("board_type"),
            "players": primary_board.get("players"),
            "confidence": primary_board.get("confidence"),
            "detection_source": primary_board.get("detection_source"),
        }
        device.setdefault("spoofed_vid", primary_board.get("vid"))
        device.setdefault("spoofed_pid", primary_board.get("pid"))


def scan_devices() -> List[Dict[str, Any]]:
    """Return best-effort snapshot of connected devices."""
    snapshot: Dict[str, Dict[str, Any]] = {}

    # HID devices first
    hid_devices = _hid_enumeration()
    for device in hid_devices:
        snapshot[device["device_id"]] = device

    # USB devices (fills in gaps)
    usb_devices = _usb_enumeration()
    for device in usb_devices:
        snapshot.setdefault(device["device_id"], device)
    
    # XInput/gamepad devices (includes PactoTech-2000T)
    for device in _xinput_enumeration():
        snapshot[device["device_id"]] = device

    # Windows PnP fallback fills the gap when pygame sees no XInput slots.
    for device in _windows_pnp_gamepad_enumeration():
        snapshot.setdefault(device["device_id"], device)

    # Wider Windows PnP HID fallback keeps Chuck useful when the Python HID
    # package is unavailable or when HID/USB enumeration returns nothing.
    if platform.system().lower() == "windows" and (hid is None or not snapshot):
        for device in _windows_pnp_hid_enumeration():
            snapshot.setdefault(device["device_id"], device)

    # Add platform specific hints and suggested roles
    if platform.system().lower() == "windows":
        for device in snapshot.values():
            vid = device.get("vid", "")
            pid = device.get("pid", "")
            descriptor_text = " ".join(
                str(device.get(key) or "")
                for key in ("product", "manufacturer", "name", "device_id")
            ).lower()
            
            # A real Xbox VID/PID (045E) only reaches here from HID/USB
            # enumeration -- pygame XInput devices now carry no fabricated
            # VID/PID. Mark it XInput, but default to the safe gamepad role.
            # Only treat it as an arcade encoder when the product name actually
            # names a known encoder board (Brook/PactoTech), never by VID/PID
            # alone. A previously assigned role (from XInput enumeration) wins.
            if vid == "0x045e" and pid in {"0x028e", "0x02ea"}:
                device["xinput"] = True
                product_name = (device.get("product") or "").lower()
                if any(token in product_name for token in ("brook", "pacto", "pactec")):
                    device["suggested_role"] = "arcade_encoder"
                elif not device.get("suggested_role"):
                    device["suggested_role"] = "gamepad"
            
            # LED-Wiz detection (GGG vendor ID 0xfafa)
            # These are LED controllers, NOT arcade encoders
            if vid == "0xfafa":
                device["is_led_device"] = True
                device["suggested_role"] = "led_controller"
                device["controller_domain"] = "led_blinky"
                device["hidden_from_controller_chuck"] = True
                device["chuck_hidden_reason"] = (
                    "FAFA devices are LED-Wiz/LED controller hardware; LEDBlinky owns them."
                )
                logger.debug("LED-Wiz detected: %s (PID: %s)", device.get("device_id"), pid)

            if not device.get("suggested_role") and any(
                token in descriptor_text for token in _CHUCK_ENCODER_TEXT_TOKENS
            ):
                device["suggested_role"] = "arcade_encoder"
                device["controller_domain"] = "controller_chuck"
                device["requires_operator_declaration"] = True
                device["ready_for_input_learn"] = False
                device["candidate_reason"] = (
                    "Descriptor matches a known arcade encoder family; operator proof is still required."
                )

            if device.get("suggested_role") != "led_controller" and (
                "8bitdo" in descriptor_text
                or (
                    not device.get("suggested_role")
                    and any(token in descriptor_text for token in _HANDHELD_CONTROLLER_TEXT_TOKENS)
                )
            ):
                device["suggested_role"] = "gamepad"
                device["controller_domain"] = "controller_wizard"
                device["hidden_from_controller_chuck"] = True
                device["chuck_hidden_reason"] = (
                    "Handheld/gamepad devices belong to Controller Wizard, not Controller Chuck."
                )
            
            # Ultimarc devices
            if vid == "0xd209":
                # U-Trak trackball
                if pid == "0x15a1":
                    device["suggested_role"] = "arcade_encoder"
                    device["device_subtype"] = "trackball"

        _apply_encoder_board_identity(snapshot, _authoritative_encoder_boards())

    return list(snapshot.values())


__all__ = [
    "scan_devices",
    "get_scanner_capabilities",
    "_apply_encoder_board_identity",
    "_pnp_entries_to_gamepad_devices",
    "_pnp_entries_to_hid_devices",
]

