"""Runtime USB/HID device scanner.

Attempts to enumerate every connected HID/XInput device so the UI can display
raw hardware inventory regardless of prior classification.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import platform
import re
import secrets
import subprocess
import threading
import time
from typing import Any, Dict, List, Mapping, Optional

from .pygame_runtime import (
    PYGAME_ACCESS_LOCK,
    pygame,
    pygame_import_error,
    run_on_sdl_thread,
)

logger = logging.getLogger(__name__)

_HID_IMPORT_ERROR: str | None = None
_USB_IMPORT_ERROR: str | None = None
_PYGAME_IMPORT_ERROR: str | None = pygame_import_error()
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

try:  # private SDL controller proof for native emulator adapters
    from pygame._sdl2 import controller as pygame_controller  # type: ignore
except Exception:  # pragma: no cover - optional pygame component
    pygame_controller = None  # type: ignore


_SDL_GUID_RE = re.compile(r"^[0-9a-f]{32}$")
_PNP_CONTAINER_ID_RE = re.compile(
    r"^\{?[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\}?$",
    re.IGNORECASE,
)

_CONTROLLER_PRESENCE_CONTRACT = "controller_hotplug_presence.v1"
_CONTROLLER_PRESENCE_CAPTURE_TTL_SECONDS = 10 * 60
_CONTROLLER_PRESENCE_PROOF_TTL_SECONDS = 30 * 60
_CONTROLLER_PRESENCE_STABLE_SECONDS = 1.0
_CONTROLLER_PRESENCE_MAX_PROOFS = 4
_AUTOMATIC_ROSTER_CONTRACT = "controller_native_slot_roster.v1"
_AUTOMATIC_ROSTER_METHOD = "stable_bracketed_xinput.v1"
_AUTOMATIC_ROSTER_REQUIRED_PLAYERS = (1, 2)
_controller_presence_lock = threading.RLock()
_controller_presence_capture: Dict[str, Any] | None = None
_controller_presence_proofs: Dict[str, Dict[str, Any]] = {}
_controller_presence_topology_digest: str | None = None
_controller_presence_topology_generation = 0
_controller_presence_last_observed_at: str | None = None
_xinput_pnp_join_lock = threading.Lock()
_xinput_pnp_topology_digest: str | None = None


class _ScannedDevice(dict):
    """Dictionary-compatible scan row with non-serializable Wizard evidence."""

    __slots__ = ("_wizard_sdl_identity", "_controller_identity")

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._wizard_sdl_identity: Dict[str, Any] | None = None
        self._controller_identity: Dict[str, Any] | None = None


def _identity_text(value: Any) -> str:
    if isinstance(value, bytes):
        return value.hex()
    return str(value or "").strip().casefold()


def _opaque_controller_id(kind: str, basis: Any) -> str:
    cabinet_scope = platform.node().strip().casefold() or "local-cabinet"
    material = "\0".join(
        ("controller_identity.v1", cabinet_scope, kind, _identity_text(basis))
    )
    digest = hashlib.sha256(material.encode("utf-8", errors="surrogatepass")).hexdigest()
    return f"{kind}-v1:{digest[:32]}"


def _attach_controller_identity(
    device: _ScannedDevice,
    *,
    physical_basis: Any,
    interface_basis: Any,
    quality: str,
    private_evidence: Dict[str, Any] | None = None,
) -> _ScannedDevice:
    """Attach opaque cabinet-scoped IDs while retaining raw evidence privately."""

    normalized_physical = _identity_text(physical_basis)
    normalized_interface = _identity_text(interface_basis)
    physical_id = _opaque_controller_id("controller-physical", normalized_physical)
    interface_id = _opaque_controller_id(
        "controller-interface",
        f"{normalized_physical}\0{normalized_interface}",
    )
    device.update(
        {
            "device_id": interface_id,
            "physical_device_id": physical_id,
            "controller_interface_id": interface_id,
            "identity_contract": "controller_identity.v1",
            "identity_quality": quality,
        }
    )
    device._controller_identity = dict(private_evidence or {})
    return device


def _pnp_container_id(entry: Dict[str, Any]) -> str:
    return str(entry.get("ContainerId") or entry.get("container_id") or "").strip()


def _pnp_interface_anchor(instance_id: str) -> str | None:
    upper = instance_id.upper()
    if not upper.startswith("USB\\") or "&IG_" not in upper:
        return None
    tail = upper.rsplit("\\", 1)[-1]
    match = re.match(r"(.+)&0&\d{2}$", tail)
    return match.group(1).lower() if match else None


def _pnp_physical_basis(entry: Dict[str, Any], instance_id: str) -> tuple[str, str]:
    container_id = _pnp_container_id(entry)
    if container_id:
        # Windows may derive a container from location when hardware has no
        # serial number, so treat it conservatively as port-bound.
        return f"container:{container_id}", "port_bound"
    anchor = _pnp_interface_anchor(instance_id)
    if anchor:
        match = re.search(
            r"VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})",
            instance_id,
            re.IGNORECASE,
        )
        vid_pid = f"{match.group(1).lower()}:{match.group(2).lower()}" if match else "unknown"
        return f"usb-anchor:{vid_pid}:{anchor}", "port_bound"
    return f"instance:{instance_id}", "port_bound"


def _pygame_sdl_identity(js: Any, joystick_index: int) -> Dict[str, Any] | None:
    """Return private SDL identity from the same live pygame joystick handle."""

    identity: Dict[str, Any] = {}
    try:
        guid = str(js.get_guid() or "").strip().lower()
    except Exception:
        guid = ""
    if _SDL_GUID_RE.fullmatch(guid):
        identity["sdl_guid"] = guid

    try:
        instance_id = js.get_instance_id()
    except Exception:
        instance_id = None
    if type(instance_id) is int and instance_id >= 0:
        identity["sdl_instance_id"] = instance_id

    controller_handle = None
    try:
        if pygame_controller is not None:
            if not pygame_controller.get_init():
                pygame_controller.init()
            if pygame_controller.is_controller(joystick_index):
                controller_handle = pygame_controller.Controller.from_joystick(js)
                identity["sdl_attached"] = bool(controller_handle.attached())
                raw_mapping = controller_handle.get_mapping()
                if isinstance(raw_mapping, Mapping):
                    normalized_mapping = {
                        str(key).strip().lower(): str(value).strip().lower()
                        for key, value in raw_mapping.items()
                        if isinstance(key, str)
                        and key.strip()
                        and isinstance(value, str)
                        and value.strip()
                    }
                    if normalized_mapping:
                        identity["sdl_controller_mapping"] = dict(
                            sorted(normalized_mapping.items())
                        )
    except Exception:
        # SDL controller mappings are optional scan evidence. Native adapters
        # fail closed later when the evidence is absent or malformed.
        pass
    finally:
        if controller_handle is not None:
            try:
                controller_handle.quit()
            except Exception:
                pass

    return identity or None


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
        for ordinal, info in enumerate(hid.enumerate()):
            vid = _format_hex(info.get("vendor_id"))
            pid = _format_hex(info.get("product_id"))
            raw_path = info.get("path")
            serial = info.get("serial_number")
            if serial:
                physical_basis = f"hid-serial:{vid}:{pid}:{_identity_text(serial)}"
                quality = "stable"
            elif raw_path:
                physical_basis = f"hid-path:{_identity_text(raw_path)}"
                quality = "port_bound"
            else:
                physical_basis = f"hid-session:{vid}:{pid}:{ordinal}"
                quality = "session_only"
            interface_basis = "|".join(
                str(value or "")
                for value in (
                    raw_path,
                    info.get("interface_number"),
                    info.get("usage_page"),
                    info.get("usage"),
                )
            )
            device = _ScannedDevice(
                {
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
            devices.append(
                _attach_controller_identity(
                    device,
                    physical_basis=physical_basis,
                    interface_basis=interface_basis,
                    quality=quality,
                    private_evidence={
                        "raw_path": raw_path,
                        "serial": serial,
                    },
                )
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
        for ordinal, dev in enumerate(usb.core.find(find_all=True)):
            vid = _format_hex(dev.idVendor)
            pid = _format_hex(dev.idProduct)
            serial = usb.util.get_string(dev, dev.iSerialNumber) if dev.iSerialNumber else None
            port_numbers = tuple(getattr(dev, "port_numbers", ()) or ())
            bus = getattr(dev, "bus", None)
            address = getattr(dev, "address", None)
            if serial:
                physical_basis = f"usb-serial:{vid}:{pid}:{_identity_text(serial)}"
                quality = "stable"
            elif port_numbers:
                physical_basis = f"usb-port:{bus}:{'.'.join(map(str, port_numbers))}"
                quality = "port_bound"
            else:
                physical_basis = f"usb-session:{bus}:{address}:{vid}:{pid}:{ordinal}"
                quality = "session_only"
            device = _ScannedDevice(
                {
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
            devices.append(
                _attach_controller_identity(
                    device,
                    physical_basis=physical_basis,
                    interface_basis=f"usb-device:{vid}:{pid}",
                    quality=quality,
                    private_evidence={
                        "serial": serial,
                        "bus": bus,
                        "address": address,
                        "port_numbers": port_numbers,
                    },
                )
            )
        _LAST_USB_ENUMERATION_ERROR = None
    except Exception as exc:  # pragma: no cover
        _LAST_USB_ENUMERATION_ERROR = str(exc)
        logger.debug("USB enumeration failed: %s", exc)
    return devices


def _xinput_enumeration_unlocked() -> List[Dict[str, Any]]:
    """Enumerate XInput/gamepad devices using pygame.
    
    XInput devices (like PactoTech-2000T in gamepad mode) don't show up
    in HID enumeration because Windows uses a different driver for them.
    """
    devices: List[Dict[str, Any]] = []
    if pygame is None:
        logger.debug("pygame not available for XInput enumeration")
        return devices

    try:
        if not pygame.get_init():
            pygame.init()
        if not pygame.joystick.get_init():
            pygame.joystick.init()

        # SDL's process-local joystick list is refreshed while its event queue
        # is pumped.  Without this, a long-running backend can keep returning
        # its startup controller count even though a fresh process sees a newly
        # awakened wireless controller.  Pump without consuming events so the
        # input-learning service retains ownership of its event stream.
        pygame.event.pump()
        
        joystick_count = pygame.joystick.get_count()
        logger.info("XInput enumeration found %d joystick(s)", joystick_count)
        
        for i in range(joystick_count):
            try:
                js = pygame.joystick.Joystick(i)
                js.init()
                name = js.get_name()
                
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

                device = _ScannedDevice({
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
                sdl_identity = _pygame_sdl_identity(js, i)
                # SDL can retain a disconnected joystick index while another
                # service still owns an open handle.  The controller API's
                # native attached bit is the authoritative live-presence fact;
                # never publish a known-detached endpoint from the stale list.
                if (sdl_identity or {}).get("sdl_attached") is False:
                    continue
                device._wizard_sdl_identity = sdl_identity
                identity_guid = (sdl_identity or {}).get("sdl_guid") or name
                identity_instance = (sdl_identity or {}).get("sdl_instance_id", i)
                _attach_controller_identity(
                    device,
                    physical_basis=f"sdl-session:{identity_guid}:{identity_instance}",
                    interface_basis=f"joystick:{identity_instance}",
                    quality="session_only",
                    private_evidence={
                        "sdl_guid": (sdl_identity or {}).get("sdl_guid"),
                        "sdl_instance_id": (sdl_identity or {}).get("sdl_instance_id"),
                    },
                )
                devices.append(device)
                
                logger.info("XInput device %d: %s (%d buttons, %d axes, %d hats)",
                           i, name, js.get_numbuttons(), js.get_numaxes(), js.get_numhats())
                
            except Exception as e:
                logger.debug("Failed to enumerate joystick %d: %s", i, e)
                
    except Exception as exc:
        logger.debug("XInput enumeration failed: %s", exc)
    
    return devices


def _xinput_enumeration() -> List[Dict[str, Any]]:
    return run_on_sdl_thread(_xinput_enumeration_unlocked)


def _native_xinput_enumeration() -> List[Dict[str, Any]]:
    """Return the four Windows XInput user slots without SDL caching."""

    if platform.system().lower() != "windows":
        return []
    try:
        from .chuck.input_detector import _xinput_snapshot

        native = _xinput_snapshot()
    except Exception as exc:
        logger.debug("Native XInput enumeration failed: %s", exc)
        return []
    if native.get("xinput_available") is not True:
        return []

    devices: List[Dict[str, Any]] = []
    for slot in native.get("xinput_slots") or []:
        if not isinstance(slot, Mapping) or slot.get("connected") is not True:
            continue
        index = slot.get("index")
        if type(index) is not int or index not in range(4):
            continue
        device = _ScannedDevice(
            {
                "vid": None,
                "pid": None,
                "product": "Native XInput endpoint",
                "manufacturer": "Windows XInput",
                "interface": "xinput_native",
                "xinput": True,
                "joystick_index": index,
                "num_buttons": 16,
                "num_axes": 6,
                "num_hats": 1,
                "suggested_role": "identity_ambiguous",
                "controller_domain": "identity_unresolved",
                "identity_ambiguous": True,
                "requires_identity_proof": True,
                "hidden_from_console_wizard": True,
                "selectable_by_wizard": False,
                "source": "windows_xinput_get_state",
                "timestamp": dt.datetime.utcnow().isoformat(),
            }
        )
        devices.append(
            _attach_controller_identity(
                device,
                physical_basis=f"xinput-session-slot:{index}",
                interface_basis=f"xinput-user-slot:{index}",
                quality="session_only",
                private_evidence={"xinput_user_index": index},
            )
        )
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
    grouped: Dict[str, _ScannedDevice] = {}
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

        physical_basis, identity_quality = _pnp_physical_basis(entry, instance_id)
        group_key = f"{physical_basis.casefold()}|{instance_id.casefold()}"
        existing = grouped.get(group_key)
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
        existing_private = getattr(existing, "_controller_identity", None) or {}
        raw_instance_ids = {
            str(value)
            for value in existing_private.get("raw_instance_ids") or []
            if str(value)
        }
        raw_instance_ids.add(instance_id)
        if existing is not None and (
            existing_score > score
            or (
                existing_score == score
                and str(existing_private.get("primary_instance_id") or "").casefold()
                <= instance_id.casefold()
            )
        ):
            existing_private["raw_instance_ids"] = sorted(raw_instance_ids, key=str.casefold)
            existing._controller_identity = existing_private
            continue

        product = (
            profile.name
            if profile
            else friendly
            or "Windows PnP game controller"
        )
        manufacturer = profile.manufacturer if profile else "Windows PnP"
        device = _ScannedDevice({
            "_score": score,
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
        })
        container_id = _pnp_container_id(entry)
        interface_basis = f"pnp-gamepad:{instance_id}"
        if pnp_class_lower in {"xnacomposite", "xboxcomposite"} and container_id:
            interface_basis = f"pnp-xinput-container:{container_id}:{vid_pid}"
        _attach_controller_identity(
            device,
            physical_basis=physical_basis,
            interface_basis=interface_basis,
            quality=identity_quality,
            private_evidence={
                "container_id": container_id or None,
                "primary_instance_id": instance_id,
                "raw_instance_ids": sorted(raw_instance_ids, key=str.casefold),
            },
        )
        _apply_encoder_registry_candidate(device)
        grouped[group_key] = device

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
    "ultimate 2",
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
        for key in (
            "FriendlyName",
            "friendly_name",
            "Manufacturer",
            "manufacturer",
            "BusReportedDeviceDesc",
            "bus_reported_device_desc",
            "InstanceId",
            "instance_id",
        )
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

    if "8bitdo" in source_text or vid == "0x2dc8":
        device["suggested_role"] = "gamepad"
        device["controller_domain"] = "controller_wizard"
        device["selectable_by_wizard"] = True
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
    grouped: Dict[str, _ScannedDevice] = {}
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
        friendly = str(entry.get("FriendlyName") or entry.get("friendly_name") or "").strip()
        manufacturer = str(entry.get("Manufacturer") or entry.get("manufacturer") or "").strip()
        source_text = _pnp_entry_text(entry)

        physical_basis, identity_quality = _pnp_physical_basis(entry, instance_id)
        group_key = f"{physical_basis.casefold()}|{instance_id.casefold()}"
        existing = grouped.get(group_key)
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

        device = _ScannedDevice({
            "_score": score,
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
        })
        _attach_controller_identity(
            device,
            physical_basis=physical_basis,
            interface_basis=f"pnp-hid:{instance_id}",
            quality=identity_quality,
            private_evidence={
                "container_id": _pnp_container_id(entry) or None,
                "primary_instance_id": instance_id,
                "raw_instance_ids": [instance_id],
            },
        )
        _apply_pnp_role_boundaries(device, source_text)
        _apply_encoder_registry_candidate(device)
        grouped[group_key] = device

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
        "ForEach-Object { $id=$_.InstanceId; "
        "$path='Registry::HKEY_LOCAL_MACHINE\\SYSTEM\\CurrentControlSet\\Enum\\'+$id; "
        "$container=(Get-ItemProperty -LiteralPath $path -Name ContainerID -ErrorAction SilentlyContinue).ContainerID; "
        "[pscustomobject]@{ InstanceId=$id; FriendlyName=$_.FriendlyName; Class=$_.Class; "
        "Manufacturer=$_.Manufacturer; ContainerId=$container } } | ConvertTo-Json -Compress"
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
        "} | ForEach-Object { $id=$_.InstanceId; $bus=$null; "
        "$path='Registry::HKEY_LOCAL_MACHINE\\SYSTEM\\CurrentControlSet\\Enum\\'+$id; "
        "$container=(Get-ItemProperty -LiteralPath $path -Name ContainerID -ErrorAction SilentlyContinue).ContainerID; "
        "if ($id -like 'USB\\VID_*' -and $id -notmatch '&IG_') { "
        "$bus=(Get-PnpDeviceProperty -InstanceId $id -KeyName 'DEVPKEY_Device_BusReportedDeviceDesc' -ErrorAction SilentlyContinue).Data }; "
        "[pscustomobject]@{ "
        "InstanceId=$id; FriendlyName=$_.FriendlyName; Class=$_.Class; Manufacturer=$_.Manufacturer; "
        "BusReportedDeviceDesc=$bus; ContainerId=$container "
        "} } | ConvertTo-Json -Compress"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            timeout=10,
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
        from backend.services.encoder_board_registry import has_exact_xinput_topology_proof
    except Exception as exc:  # pragma: no cover - defensive import guard
        logger.debug("Encoder topology detector unavailable: %s", exc)
        return []

    boards = detect_encoder_boards()
    authoritative: List[Dict[str, Any]] = []
    for board in boards:
        authority_status = str(board.get("authority_status") or "").lower()
        if authority_status == "cabinet_authoritative" and has_exact_xinput_topology_proof(board):
            authoritative.append(board)
    return authoritative


def _encoder_board_summary_device(
    board: Dict[str, Any],
    *,
    native_xinput_slots: List[int] | None = None,
    exact_member_ids: List[str] | None = None,
) -> Dict[str, Any]:
    board_label = board.get("name") or board.get("product_string") or "Arcade encoder board"
    board_key = (
        board.get("parent_hub")
        or board.get("registry_id")
        or board.get("vid_pid")
        or board_label
    )
    summary = _ScannedDevice({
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
        "selectable_by_wizard": False,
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
    })
    slots = sorted(set(native_xinput_slots or []))
    raw_instance_ids = list(board.get("raw_device_ids") or [])
    normalized_exact_members = sorted(
        {
            str(value).strip().casefold()
            for value in exact_member_ids or []
            if str(value).strip()
        }
    )
    slot_authority = {
        "contract": "controller_chuck_native_slot_authority.v1",
        "registry_id": str(board.get("registry_id") or ""),
        "native_xinput_slots": slots,
        "exact_member_digest": _controller_presence_hash(
            normalized_exact_members
        ),
    }
    slot_authority["authority_digest"] = _controller_presence_hash(slot_authority)
    return _attach_controller_identity(
        summary,
        physical_basis=f"encoder-topology:{board_key}",
        interface_basis="encoder-topology-summary",
        quality="port_bound",
        private_evidence={
            "raw_instance_ids": raw_instance_ids,
            "exact_member_ids": normalized_exact_members,
            "chuck_native_slot_authority": slot_authority,
        },
    )


def _is_generic_xinput_gamepad_name(device: Dict[str, Any]) -> bool:
    interface = str(device.get("interface") or "").lower()
    return bool(device.get("xinput") and interface.startswith("xinput"))


def _private_raw_instance_ids(device: Dict[str, Any]) -> set[str]:
    private = getattr(device, "_controller_identity", None)
    if not isinstance(private, dict):
        return set()
    return {
        str(value).strip().casefold()
        for value in private.get("raw_instance_ids") or []
        if str(value).strip()
    }


def _private_pnp_observation_keys(
    private_identity: Mapping[str, Any] | None,
) -> set[tuple[str, str]]:
    """Identify the same PnP interface observed through multiple scanners."""

    if not isinstance(private_identity, Mapping):
        return set()
    container_id = str(
        private_identity.get("container_id") or ""
    ).strip().casefold()
    if (
        _PNP_CONTAINER_ID_RE.fullmatch(container_id) is None
        or container_id.strip("{}").replace("-", "") == "0" * 32
    ):
        return set()
    return {
        (container_id, str(instance_id).strip().casefold())
        for instance_id in private_identity.get("raw_instance_ids") or []
        if str(instance_id).strip()
    }


def _normalized_vid_pid(vid: Any, pid: Any) -> str | None:
    vid_text = str(vid or "").lower().replace("0x", "").strip()
    pid_text = str(pid or "").lower().replace("0x", "").strip()
    if re.fullmatch(r"[0-9a-f]{4}", vid_text) and re.fullmatch(r"[0-9a-f]{4}", pid_text):
        return f"{vid_text}:{pid_text}"
    return None


def _live_sdl_vid_pid(device: Dict[str, Any]) -> str | None:
    private = getattr(device, "_wizard_sdl_identity", None)
    if not isinstance(private, dict):
        return None
    guid = str(private.get("sdl_guid") or "").strip().lower()
    instance_id = private.get("sdl_instance_id")
    if (
        _SDL_GUID_RE.fullmatch(guid) is None
        or type(instance_id) is not int
        or instance_id < 0
        or int(device.get("num_buttons") or 0) < 4
    ):
        return None
    try:
        vid = int.from_bytes(bytes.fromhex(guid[8:12]), "little")
        pid = int.from_bytes(bytes.fromhex(guid[16:20]), "little")
    except ValueError:
        return None
    return f"{vid:04x}:{pid:04x}"


def _controller_presence_hash(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        ).encode("utf-8")
    ).hexdigest()


def _awake_pnp_xinput_topology_digest(
    pnp_gamepads: List[Dict[str, Any]],
) -> str:
    rows = []
    for device in pnp_gamepads:
        if (
            str(device.get("interface") or "").strip().casefold()
            != "xinput_pnp"
            or device.get("xinput") is not True
        ):
            continue
        private_identity = getattr(device, "_controller_identity", None)
        if not isinstance(private_identity, Mapping):
            private_identity = {}
        rows.append(
            {
                "device_id": str(device.get("device_id") or ""),
                "physical_device_id": str(
                    device.get("physical_device_id") or ""
                ),
                "controller_interface_id": str(
                    device.get("controller_interface_id") or ""
                ),
                "vid_pid": _normalized_vid_pid(
                    device.get("vid"),
                    device.get("pid"),
                ),
                "container_id": str(
                    private_identity.get("container_id") or ""
                ).strip().casefold(),
                "raw_instance_ids": sorted(
                    {
                        str(value).strip().casefold()
                        for value in private_identity.get("raw_instance_ids") or []
                        if str(value).strip()
                    }
                ),
            }
        )
    return _controller_presence_hash(
        sorted(
            rows,
            key=lambda row: (
                row["physical_device_id"],
                row["controller_interface_id"],
                row["device_id"],
                row["vid_pid"] or "",
                row["container_id"],
                row["raw_instance_ids"],
            ),
        )
    )


def _stable_windows_controller_enumeration(
) -> tuple[
    List[Dict[str, Any]],
    List[Dict[str, Any]],
    List[Dict[str, Any]],
]:
    """Bracket native XInput with PnP; SDL remains inventory-only."""

    global _xinput_pnp_topology_digest

    with _xinput_pnp_join_lock:
        pnp_before = _windows_pnp_gamepad_enumeration()
        before_digest = _awake_pnp_xinput_topology_digest(pnp_before)
        native_devices = _native_xinput_enumeration()
        pnp_after = _windows_pnp_gamepad_enumeration()
        after_digest = _awake_pnp_xinput_topology_digest(pnp_after)
        if before_digest != after_digest:
            raise RuntimeError(
                "Windows controller topology changed during the native XInput observation."
            )
        _xinput_pnp_topology_digest = after_digest
        try:
            # SDL is useful general inventory, but its process-local hot-plug
            # cache is never refreshed or trusted for P1/P2 identity.
            sdl_devices = _xinput_enumeration()
        except Exception as exc:
            logger.debug("SDL inventory enumeration failed: %s", exc)
            sdl_devices = []
        return sdl_devices, native_devices, pnp_after


def _stable_authoritative_encoder_boards(
    expected_pnp_digest: str,
) -> List[Dict[str, Any]]:
    """Read Chuck's board authority inside a final stable PnP bracket."""

    with _xinput_pnp_join_lock:
        pnp_before = _windows_pnp_gamepad_enumeration()
        before_digest = _awake_pnp_xinput_topology_digest(pnp_before)
        boards = _authoritative_encoder_boards()
        pnp_after = _windows_pnp_gamepad_enumeration()
        after_digest = _awake_pnp_xinput_topology_digest(pnp_after)
        if (
            before_digest != expected_pnp_digest
            or after_digest != expected_pnp_digest
        ):
            raise RuntimeError(
                "Windows controller topology changed while validating cabinet authority."
            )
        return boards


def _controller_presence_is_explicit_foreign(device: Mapping[str, Any]) -> bool:
    """Return true only for already-proven Chuck/LEDBlinky ownership."""

    domain = str(device.get("controller_domain") or "").strip().casefold()
    markers = {
        str(device.get(key) or "").strip().casefold()
        for key in ("suggested_role", "role", "device_class")
    }
    return (
        domain in {"controller_chuck", "led_blinky"}
        or bool(
            markers
            & {
                "arcade_encoder",
                "cabinet_encoder",
                "controller_chuck",
                "led_controller",
                "led_blinky",
            }
        )
        or device.get("is_led_device") is True
        or isinstance(device.get("encoder_board"), Mapping)
    )


def _controller_presence_candidate_allowed(device: Mapping[str, Any]) -> bool:
    """Keep temporal proof from overwriting another controller owner's row."""

    if _controller_presence_is_explicit_foreign(device):
        return False
    domain = str(device.get("controller_domain") or "").strip().casefold()
    if domain not in {
        "",
        "controller_wizard",
        "console_wizard",
        "identity_unresolved",
    }:
        return False
    if device.get("requires_operator_declaration") is True:
        return False
    if (
        device.get("hidden_from_console_wizard") is True
        and domain != "identity_unresolved"
    ):
        return False
    return True


def _controller_presence_endpoint(
    device: Mapping[str, Any],
) -> Dict[str, Any] | None:
    """Return private, hashed live-SDL evidence for controlled delta capture."""

    interface = str(device.get("interface") or "").strip().casefold()
    joystick_index = device.get("joystick_index")
    sdl_identity = getattr(device, "_wizard_sdl_identity", None)
    private_identity = getattr(device, "_controller_identity", None)
    merged_identity = (
        private_identity.get("presence_sdl_identity")
        if isinstance(private_identity, Mapping)
        else None
    )
    if isinstance(merged_identity, Mapping):
        device_id = str(merged_identity.get("device_id") or "").strip()
        physical_id = str(
            merged_identity.get("physical_device_id") or ""
        ).strip()
        interface_id = str(
            merged_identity.get("controller_interface_id") or ""
        ).strip()
        private_identity = merged_identity.get("private_identity")
    else:
        device_id = str(device.get("device_id") or "").strip()
        physical_id = str(device.get("physical_device_id") or "").strip()
        interface_id = str(
            device.get("controller_interface_id") or ""
        ).strip()
    if (
        device.get("identity_contract") != "controller_identity.v1"
        or interface != "xinput"
        or device.get("xinput") is not True
        or type(joystick_index) is not int
        or joystick_index < 0
        or not device_id
        or device_id != interface_id
        or not physical_id
        or not isinstance(sdl_identity, Mapping)
        or not isinstance(private_identity, Mapping)
        or not private_identity
        or sdl_identity.get("sdl_attached") is not True
    ):
        return None

    sdl_guid = str(sdl_identity.get("sdl_guid") or "").strip().casefold()
    sdl_instance_id = sdl_identity.get("sdl_instance_id")
    if (
        _SDL_GUID_RE.fullmatch(sdl_guid) is None
        or type(sdl_instance_id) is not int
        or sdl_instance_id < 0
    ):
        return None

    raw_mapping = sdl_identity.get("sdl_controller_mapping")
    normalized_mapping = None
    if isinstance(raw_mapping, Mapping):
        normalized_mapping = {
            str(key).strip().casefold(): str(value).strip().casefold()
            for key, value in raw_mapping.items()
            if isinstance(key, str)
            and key.strip()
            and isinstance(value, str)
            and value.strip()
        }

    # The GUID/mapping/shape is only a continuity signature inside a physical
    # off/on delta. It never grants ownership by vendor, name, VID/PID or slot.
    stable_signature = _controller_presence_hash(
        {
            "contract": _CONTROLLER_PRESENCE_CONTRACT,
            "sdl_guid": sdl_guid,
            "mapping": dict(sorted((normalized_mapping or {}).items())),
            "shape": {
                "buttons": int(device.get("num_buttons") or 0),
                "axes": int(device.get("num_axes") or 0),
                "hats": int(device.get("num_hats") or 0),
            },
        }
    )
    continuity_identity = {
        key: value
        for key, value in private_identity.items()
        if key
        not in {
            "presence_contract",
            "presence_proof_digest",
            "presence_proof_method",
            "presence_proof_player",
        }
    }
    return {
        "device": device,
        "device_id": device_id,
        "physical_device_id": physical_id,
        "controller_interface_id": interface_id,
        "stable_signature": stable_signature,
        "private_identity_digest": _controller_presence_hash(continuity_identity),
        "explicit_foreign": _controller_presence_is_explicit_foreign(device),
        "candidate_allowed": _controller_presence_candidate_allowed(device),
    }


def _controller_presence_binding_endpoint(
    device: Mapping[str, Any],
) -> Dict[str, Any] | None:
    """Return the exact native XInput slot used only as an RPCS3 binding."""

    interface = str(device.get("interface") or "").strip().casefold()
    joystick_index = device.get("joystick_index")
    private_identity = getattr(device, "_controller_identity", None)
    merged_identity = (
        private_identity.get("presence_binding_identity")
        if isinstance(private_identity, Mapping)
        else None
    )
    if isinstance(merged_identity, Mapping):
        device_id = str(merged_identity.get("device_id") or "").strip()
        physical_id = str(
            merged_identity.get("physical_device_id") or ""
        ).strip()
        interface_id = str(
            merged_identity.get("controller_interface_id") or ""
        ).strip()
        binding_private = merged_identity.get("private_identity")
    else:
        if interface != "xinput_native":
            return None
        device_id = str(device.get("device_id") or "").strip()
        physical_id = str(device.get("physical_device_id") or "").strip()
        interface_id = str(
            device.get("controller_interface_id") or ""
        ).strip()
        binding_private = private_identity

    if (
        device.get("identity_contract") != "controller_identity.v1"
        or device.get("xinput") is not True
        or type(joystick_index) is not int
        or joystick_index not in range(4)
        or not device_id
        or device_id != interface_id
        or not physical_id
        or not isinstance(binding_private, Mapping)
        or binding_private.get("xinput_user_index") != joystick_index
    ):
        return None

    continuity_identity = {
        "contract": "windows_native_xinput_binding.v1",
        "xinput_user_index": joystick_index,
        "physical_device_id": physical_id,
        "controller_interface_id": interface_id,
    }
    stable_signature = _controller_presence_hash(
        {
            "contract": "windows_native_xinput_binding_signature.v1",
            "xinput_user_index": joystick_index,
            "shape": {
                "buttons": int(device.get("num_buttons") or 0),
                "axes": int(device.get("num_axes") or 0),
                "hats": int(device.get("num_hats") or 0),
            },
        }
    )
    return {
        "device": device,
        "device_id": device_id,
        "physical_device_id": physical_id,
        "controller_interface_id": interface_id,
        "private_identity": dict(binding_private),
        "stable_signature": stable_signature,
        "private_identity_digest": _controller_presence_hash(
            continuity_identity
        ),
        "explicit_foreign": _controller_presence_is_explicit_foreign(device),
        "candidate_allowed": _controller_presence_candidate_allowed(device),
    }


def _controller_presence_pnp_endpoint(
    device: Mapping[str, Any],
) -> Dict[str, Any] | None:
    """Return a stable, private ContainerID-backed awake XInput endpoint."""

    interface = str(device.get("interface") or "").strip().casefold()
    private_identity = getattr(device, "_controller_identity", None)
    merged_identity = (
        private_identity.get("presence_pnp_identity")
        if isinstance(private_identity, Mapping)
        else None
    )
    if isinstance(merged_identity, Mapping):
        device_id = str(merged_identity.get("device_id") or "").strip()
        physical_id = str(
            merged_identity.get("physical_device_id") or ""
        ).strip()
        interface_id = str(
            merged_identity.get("controller_interface_id") or ""
        ).strip()
        identity_quality = str(
            merged_identity.get("identity_quality") or ""
        ).strip()
        pnp_private = merged_identity.get("private_identity")
    else:
        pnp_class = str(device.get("pnp_class") or "").strip().casefold()
        if (
            interface != "xinput_pnp"
            or device.get("xinput") is not True
            or pnp_class not in {"xnacomposite", "xboxcomposite"}
        ):
            return None
        device_id = str(device.get("device_id") or "").strip()
        physical_id = str(device.get("physical_device_id") or "").strip()
        interface_id = str(
            device.get("controller_interface_id") or ""
        ).strip()
        identity_quality = str(device.get("identity_quality") or "").strip()
        pnp_private = private_identity

    if (
        device.get("identity_contract") != "controller_identity.v1"
        or not device_id
        or device_id != interface_id
        or not physical_id
        or identity_quality not in {"stable", "port_bound"}
        or not isinstance(pnp_private, Mapping)
    ):
        return None
    container_id = str(pnp_private.get("container_id") or "").strip().casefold()
    if (
        _PNP_CONTAINER_ID_RE.fullmatch(container_id) is None
        or container_id.strip("{}").replace("-", "") == "0" * 32
    ):
        return None

    continuity_identity = {
        "contract": "windows_pnp_container_identity.v1",
        "container_id": container_id,
        "physical_device_id": physical_id,
        "controller_interface_id": interface_id,
    }
    return {
        "device": device,
        "device_id": device_id,
        "physical_device_id": physical_id,
        "controller_interface_id": interface_id,
        "identity_quality": identity_quality,
        "private_identity": dict(pnp_private),
        "stable_signature": _controller_presence_hash(continuity_identity),
        "private_identity_digest": _controller_presence_hash(
            continuity_identity
        ),
        "explicit_foreign": _controller_presence_is_explicit_foreign(device),
        "candidate_allowed": _controller_presence_candidate_allowed(device),
    }


def _controller_presence_snapshot(
    devices: List[Mapping[str, Any]],
) -> Dict[str, Any]:
    endpoints: Dict[str, Dict[str, Any]] = {}
    binding_endpoints: Dict[str, Dict[str, Any]] = {}
    pnp_endpoints: Dict[str, Dict[str, Any]] = {}
    pnp_observation_owners: Dict[tuple[str, str], str] = {}
    foreign_rows: List[Dict[str, str]] = []
    transport_physical_ids: set[str] = set()
    candidate_transport_physical_ids: set[str] = set()

    for device in devices:
        interface = str(device.get("interface") or "").strip().casefold()
        endpoint = _controller_presence_endpoint(device)
        if endpoint is not None:
            endpoints[endpoint["device_id"]] = endpoint
        binding_endpoint = _controller_presence_binding_endpoint(device)
        if binding_endpoint is not None:
            binding_endpoints[binding_endpoint["device_id"]] = binding_endpoint
        pnp_endpoint = _controller_presence_pnp_endpoint(device)
        if pnp_endpoint is not None:
            observation_keys = _private_pnp_observation_keys(
                pnp_endpoint.get("private_identity")
            )
            duplicate_ids = {
                pnp_observation_owners[key]
                for key in observation_keys
                if key in pnp_observation_owners
            }
            candidate_source = str(
                pnp_endpoint["device"].get("source") or ""
            ).strip().casefold()
            candidate_priority = (
                2
                if candidate_source == "controlled_pnp_native_xinput_delta_join"
                else 1 if candidate_source == "windows_pnp" else 0
            )
            incumbent_priority = max(
                (
                    2
                    if str(
                        pnp_endpoints[duplicate_id]["device"].get("source") or ""
                    ).strip().casefold()
                    == "controlled_pnp_native_xinput_delta_join"
                    else 1
                    if str(
                        pnp_endpoints[duplicate_id]["device"].get("source") or ""
                    ).strip().casefold()
                    == "windows_pnp"
                    else 0
                )
                for duplicate_id in duplicate_ids
            ) if duplicate_ids else -1
            if not duplicate_ids or candidate_priority > incumbent_priority:
                for duplicate_id in duplicate_ids:
                    pnp_endpoints.pop(duplicate_id, None)
                    pnp_observation_owners = {
                        key: owner
                        for key, owner in pnp_observation_owners.items()
                        if owner != duplicate_id
                    }
                pnp_endpoints[pnp_endpoint["device_id"]] = pnp_endpoint
                for key in observation_keys:
                    pnp_observation_owners[key] = pnp_endpoint["device_id"]

        if (
            _controller_presence_is_explicit_foreign(device)
            and interface not in {"xinput", "xinput_native"}
        ):
            private_identity = getattr(device, "_controller_identity", None)
            foreign_rows.append(
                {
                    "device_id": str(device.get("device_id") or ""),
                    "physical_device_id": str(
                        device.get("physical_device_id") or ""
                    ),
                    "controller_interface_id": str(
                        device.get("controller_interface_id") or ""
                    ),
                    "vid_pid": _normalized_vid_pid(
                        device.get("vid"), device.get("pid")
                    )
                    or "",
                    "private_identity_digest": _controller_presence_hash(
                        private_identity if isinstance(private_identity, Mapping) else {}
                    ),
                }
            )

        physical_id = str(device.get("physical_device_id") or "").strip()
        if (
            device.get("identity_contract") == "controller_identity.v1"
            and physical_id
            and interface not in {"xinput", "xinput_native"}
        ):
            transport_physical_ids.add(physical_id)
            role = str(device.get("suggested_role") or "").strip().casefold()
            domain = str(device.get("controller_domain") or "").strip().casefold()
            if role == "gamepad" or domain in {"controller_wizard", "console_wizard"}:
                candidate_transport_physical_ids.add(physical_id)

    foreign_rows.sort(
        key=lambda row: (
            row["controller_interface_id"],
            row["physical_device_id"],
            row["device_id"],
        )
    )
    foreign_digest = _controller_presence_hash(
        {
            "contract": "controller_foreign_topology.v1",
            "devices": foreign_rows,
        }
    )
    foreign_physical_ids = {
        row["physical_device_id"] for row in foreign_rows if row["physical_device_id"]
    }
    candidate_transport_physical_ids.difference_update(foreign_physical_ids)
    topology_binding_endpoints = binding_endpoints or endpoints
    topology_digest = _controller_presence_hash(
        {
            "contract": "controller_presence_topology.v1",
            "endpoints": [
                {
                    "device_id": device_id,
                    "signature": endpoint["stable_signature"],
                    "private_identity_digest": endpoint["private_identity_digest"],
                }
                for device_id, endpoint in sorted(topology_binding_endpoints.items())
            ],
            "pnp_endpoints": [
                {
                    "device_id": device_id,
                    "signature": endpoint["stable_signature"],
                    "private_identity_digest": endpoint[
                        "private_identity_digest"
                    ],
                }
                for device_id, endpoint in sorted(pnp_endpoints.items())
            ],
            "foreign_digest": foreign_digest,
        }
    )
    return {
        "endpoints": endpoints,
        "binding_endpoints": binding_endpoints,
        "pnp_endpoints": pnp_endpoints,
        "foreign_digest": foreign_digest,
        "topology_digest": topology_digest,
        "transport_present_count": len(transport_physical_ids),
        "candidate_transport_present_count": len(candidate_transport_physical_ids),
    }


def _observe_controller_presence_topology(snapshot: Mapping[str, Any]) -> int:
    global _controller_presence_last_observed_at
    global _controller_presence_topology_digest
    global _controller_presence_topology_generation

    digest = str(snapshot.get("topology_digest") or "")
    with _controller_presence_lock:
        if _controller_presence_topology_digest is None:
            _controller_presence_topology_digest = digest
        elif digest != _controller_presence_topology_digest:
            _controller_presence_topology_generation += 1
            _controller_presence_topology_digest = digest
        _controller_presence_last_observed_at = dt.datetime.now(
            dt.timezone.utc
        ).isoformat()
        return _controller_presence_topology_generation


def _purge_controller_presence_state(now: float) -> None:
    global _controller_presence_capture

    if (
        _controller_presence_capture is not None
        and now >= float(_controller_presence_capture.get("expires_at") or 0.0)
    ):
        for device_id in _controller_presence_capture.get("proof_device_ids") or []:
            _controller_presence_proofs.pop(str(device_id), None)
        _controller_presence_capture = None

    expired = [
        device_id
        for device_id, proof in _controller_presence_proofs.items()
        if now >= float(proof.get("expires_at") or 0.0)
    ]
    for device_id in expired:
        _controller_presence_proofs.pop(device_id, None)


def _apply_controller_presence_proofs(
    snapshot: Dict[str, Dict[str, Any]],
    *,
    _now: float | None = None,
) -> None:
    """Overlay only live session proofs that still match exact private evidence."""

    now = time.monotonic() if _now is None else float(_now)
    presence = _controller_presence_snapshot(list(snapshot.values()))
    with _controller_presence_lock:
        _purge_controller_presence_state(now)
        for device_id, proof in list(_controller_presence_proofs.items()):
            pnp_private_identity = proof.get("pnp_private_identity")
            if isinstance(pnp_private_identity, Mapping) and pnp_private_identity:
                endpoint = presence["pnp_endpoints"].get(device_id)
                binding_device_id = str(proof.get("binding_device_id") or "")
                binding_endpoint = presence["binding_endpoints"].get(
                    binding_device_id
                )
                if (
                    endpoint is None
                    or binding_endpoint is None
                    or endpoint["stable_signature"]
                    != proof.get("stable_signature")
                    or endpoint["private_identity_digest"]
                    != proof.get("private_identity_digest")
                    or binding_endpoint["stable_signature"]
                    != proof.get("binding_stable_signature")
                    or binding_endpoint["private_identity_digest"]
                    != proof.get("binding_private_identity_digest")
                    or endpoint["explicit_foreign"] is True
                    or endpoint["candidate_allowed"] is not True
                    or binding_endpoint["explicit_foreign"] is True
                    or presence["foreign_digest"] != proof.get("foreign_digest")
                ):
                    _controller_presence_proofs.pop(device_id, None)
                    continue

                pnp_device = endpoint["device"]
                device = binding_endpoint["device"]
                binding_private_identity = getattr(
                    device, "_controller_identity", None
                )
                if not isinstance(device, _ScannedDevice) or not isinstance(
                    binding_private_identity, Mapping
                ):
                    _controller_presence_proofs.pop(device_id, None)
                    continue
                snapshot.pop(binding_device_id, None)
                snapshot.pop(device_id, None)
                for key in (
                    "device_id",
                    "physical_device_id",
                    "controller_interface_id",
                    "identity_contract",
                    "identity_quality",
                    "vid",
                    "pid",
                    "profile_id",
                    "has_profile",
                ):
                    value = pnp_device.get(key)
                    if value is not None:
                        device[key] = value
                if pnp_device.get("product"):
                    device["product"] = pnp_device["product"]
                if pnp_device.get("manufacturer"):
                    device["manufacturer"] = pnp_device["manufacturer"]
                device["source"] = "controlled_pnp_native_xinput_delta_join"
                device["pnp_identity_correlated"] = True
                device["native_xinput_binding_proven"] = True
                device._controller_identity = {
                    "presence_pnp_identity": {
                        "device_id": device_id,
                        "physical_device_id": proof["physical_device_id"],
                        "controller_interface_id": proof[
                            "controller_interface_id"
                        ],
                        "identity_quality": proof["identity_quality"],
                        "private_identity": dict(pnp_private_identity),
                    },
                    "presence_binding_identity": {
                        "device_id": binding_device_id,
                        "physical_device_id": binding_endpoint[
                            "physical_device_id"
                        ],
                        "controller_interface_id": binding_endpoint[
                            "controller_interface_id"
                        ],
                        "private_identity": dict(binding_private_identity),
                    },
                }
                snapshot[device_id] = device
            else:
                endpoint = presence["endpoints"].get(device_id)
                if (
                    endpoint is None
                    or endpoint["stable_signature"]
                    != proof.get("stable_signature")
                    or endpoint["private_identity_digest"]
                    != proof.get("private_identity_digest")
                    or endpoint["explicit_foreign"] is True
                    or endpoint["candidate_allowed"] is not True
                    or presence["foreign_digest"] != proof.get("foreign_digest")
                ):
                    _controller_presence_proofs.pop(device_id, None)
                    continue
                device = endpoint["device"]

            device["controller_domain"] = "controller_wizard"
            device["suggested_role"] = "gamepad"
            device["selectable_by_wizard"] = True
            device["identity_proven"] = True
            device["endpoint_awake"] = True
            device["presence_contract"] = _CONTROLLER_PRESENCE_CONTRACT
            device["presence_proof_method"] = "controlled_endpoint_cycle.v1"
            device["presence_proof_player"] = int(proof["player"])
            device["presence_proof_expires_in_seconds"] = max(
                0, int(float(proof["expires_at"]) - now)
            )
            for key in (
                "hidden_from_console_wizard",
                "identity_ambiguous",
                "requires_identity_proof",
                "wizard_hidden_reason",
            ):
                device.pop(key, None)

            private_identity = getattr(device, "_controller_identity", None)
            if isinstance(private_identity, dict):
                private_identity["presence_contract"] = _CONTROLLER_PRESENCE_CONTRACT
                private_identity["presence_proof_method"] = "controlled_endpoint_cycle.v1"
                private_identity["presence_proof_player"] = int(proof["player"])
                private_identity["presence_proof_digest"] = proof["proof_digest"]


def _controller_presence_capture_blocked(
    capture: Mapping[str, Any],
    *,
    code: str,
    reason: str,
) -> Dict[str, Any]:
    global _controller_presence_capture

    for device_id in capture.get("proof_device_ids") or []:
        _controller_presence_proofs.pop(str(device_id), None)
    _controller_presence_capture = None
    return {
        "status": "blocked",
        "code": code,
        "reason": reason,
        "restart_required": True,
    }


def _controller_presence_binding_delta(
    baseline: Mapping[str, Mapping[str, Any]],
    current: Mapping[str, Mapping[str, Any]],
    proof_device_ids: List[str],
) -> tuple[set[str], set[str], str | None]:
    """Compare exact native XInput bindings while retaining proven players."""

    unmatched_current = set(current)
    matched_baseline: set[str] = set()

    for proof_device_id in proof_device_ids:
        proof = _controller_presence_proofs.get(str(proof_device_id))
        if not isinstance(proof, Mapping):
            return set(), set(), "proof_continuity_lost"
        binding_device_id = str(proof.get("binding_device_id") or "")
        endpoint = current.get(binding_device_id)
        if (
            endpoint is None
            or endpoint.get("stable_signature")
            != proof.get("binding_stable_signature")
            or endpoint.get("private_identity_digest")
            != proof.get("binding_private_identity_digest")
        ):
            return set(), set(), "proof_continuity_lost"
        unmatched_current.discard(binding_device_id)
        if binding_device_id in baseline:
            matched_baseline.add(binding_device_id)

    for baseline_id, expected in baseline.items():
        if baseline_id in matched_baseline:
            continue
        exact = current.get(baseline_id)
        if (
            exact is not None
            and exact.get("stable_signature") == expected.get("stable_signature")
            and exact.get("private_identity_digest")
            == expected.get("private_identity_digest")
        ):
            unmatched_current.discard(baseline_id)
            matched_baseline.add(baseline_id)

    return set(baseline) - matched_baseline, unmatched_current, None


def start_controller_presence_capture(
    *,
    players: int = 2,
    devices: List[Dict[str, Any]] | None = None,
    _now: float | None = None,
) -> Dict[str, Any]:
    """Capture a private baseline before handhelds are awakened one at a time."""

    global _controller_presence_capture

    if type(players) is not int or players not in {1, 2}:
        return {
            "status": "blocked",
            "code": "invalid_player_count",
            "reason": "Presence capture supports P1 or P1 and P2.",
            "restart_required": False,
        }
    now = time.monotonic() if _now is None else float(_now)
    try:
        live_devices = scan_devices() if devices is None else devices
        presence = _controller_presence_snapshot(
            [device for device in live_devices if isinstance(device, Mapping)]
        )
    except Exception as exc:
        logger.warning("Controller presence baseline scan failed: %s", exc)
        return {
            "status": "blocked",
            "code": "device_scan_failed",
            "reason": "The controller baseline could not be scanned.",
            "restart_required": False,
        }
    generation = _observe_controller_presence_topology(presence)
    requires_pnp_binding_pair = (
        platform.system().lower() == "windows"
        and (devices is None or bool(presence["binding_endpoints"]))
    )
    if requires_pnp_binding_pair and not presence["binding_endpoints"]:
        return {
            "status": "blocked",
            "code": "native_xinput_unavailable",
            "reason": "Native XInput presence could not be observed safely.",
            "restart_required": False,
        }
    if requires_pnp_binding_pair and not presence["pnp_endpoints"]:
        return {
            "status": "blocked",
            "code": "pnp_identity_unavailable",
            "reason": "Windows controller identity could not be observed safely.",
            "restart_required": False,
        }
    identity_endpoints = (
        presence["pnp_endpoints"]
        if requires_pnp_binding_pair
        else presence["endpoints"]
    )
    binding_endpoints = (
        presence["binding_endpoints"]
        if requires_pnp_binding_pair
        else presence["endpoints"]
    )

    with _controller_presence_lock:
        _purge_controller_presence_state(now)
        if _controller_presence_capture is not None:
            return {
                "status": "blocked",
                "code": "capture_already_active",
                "reason": "Finish or let the active controller presence capture expire.",
                "restart_required": False,
            }

        # Starting over is a deliberate fail-closed reset of session authority.
        _controller_presence_proofs.clear()
        capture_id = secrets.token_urlsafe(24)
        _controller_presence_capture = {
            "capture_id": capture_id,
            "players": players,
            "next_player": 1,
            "baseline_endpoints": {
                device_id: {
                    "stable_signature": endpoint["stable_signature"],
                    "private_identity_digest": endpoint["private_identity_digest"],
                }
                for device_id, endpoint in identity_endpoints.items()
            },
            "baseline_binding_endpoints": {
                device_id: {
                    "stable_signature": endpoint["stable_signature"],
                    "private_identity_digest": endpoint["private_identity_digest"],
                    "explicit_foreign": endpoint["explicit_foreign"],
                }
                for device_id, endpoint in binding_endpoints.items()
            },
            "requires_pnp_binding_pair": requires_pnp_binding_pair,
            "foreign_digest": presence["foreign_digest"],
            "phase": "stabilizing_baseline",
            "pending_candidate": None,
            "proof_device_ids": [],
            "last_verified_player": None,
            "last_verified_response": None,
            "started_at": now,
            "expires_at": now + _CONTROLLER_PRESENCE_CAPTURE_TTL_SECONDS,
            "topology_generation": generation,
        }
        return {
            "status": "stabilizing_baseline",
            "capture_id": capture_id,
            "next_player": 1,
            "players": players,
            "endpoint_awake_count": len(binding_endpoints),
            "physical_transport_present": bool(
                presence["candidate_transport_present_count"]
            ),
            "candidate_transport_present_count": presence[
                "candidate_transport_present_count"
            ],
            "expires_in_seconds": _CONTROLLER_PRESENCE_CAPTURE_TTL_SECONDS,
            "instruction": "Keep both handhelds asleep and sample once more to lock the baseline.",
        }


def observe_controller_presence_capture(
    *,
    capture_id: str,
    player: int,
    devices: List[Dict[str, Any]] | None = None,
    _now: float | None = None,
) -> Dict[str, Any]:
    """Prove exactly one new live endpoint and keep all foreign topology fixed."""

    global _controller_presence_capture

    if not isinstance(capture_id, str) or not capture_id.strip():
        return {
            "status": "blocked",
            "code": "capture_not_found",
            "reason": "The controller presence capture was not found or expired.",
            "restart_required": True,
        }
    now = time.monotonic() if _now is None else float(_now)
    try:
        live_devices = scan_devices() if devices is None else devices
        presence = _controller_presence_snapshot(
            [device for device in live_devices if isinstance(device, Mapping)]
        )
    except Exception as exc:
        logger.warning("Controller presence observation scan failed: %s", exc)
        # A failed observation cannot leave an in-progress capture authoritative.
        # The browser will ask the owner to restart, so clear the matching private
        # proof state here as well rather than stranding the next attempt behind
        # ``capture_already_active``.
        with _controller_presence_lock:
            capture = _controller_presence_capture
            if capture is not None:
                _controller_presence_capture_blocked(
                    capture,
                    code="device_scan_failed",
                    reason="The current controller topology could not be scanned.",
                )
        return {
            "status": "blocked",
            "code": "device_scan_failed",
            "reason": "The current controller topology could not be scanned.",
            "restart_required": True,
        }
    generation = _observe_controller_presence_topology(presence)

    with _controller_presence_lock:
        _purge_controller_presence_state(now)
        capture = _controller_presence_capture
        if capture is None or capture.get("capture_id") != capture_id.strip():
            return {
                "status": "blocked",
                "code": "capture_not_found",
                "reason": "The controller presence capture was not found or expired.",
                "restart_required": True,
            }
        if _controller_presence_topology_generation != generation:
            return _controller_presence_capture_blocked(
                capture,
                code="unexpected_topology_generation",
                reason="Controller topology changed during capture validation.",
            )
        if presence["foreign_digest"] != capture.get("foreign_digest"):
            return _controller_presence_capture_blocked(
                capture,
                code="foreign_topology_changed",
                reason="Pacto or LED controller topology changed during capture.",
            )

        requires_pnp_binding_pair = (
            capture.get("requires_pnp_binding_pair") is True
        )
        baseline = capture.get("baseline_endpoints") or {}
        current = (
            presence["pnp_endpoints"]
            if requires_pnp_binding_pair
            else presence["endpoints"]
        )
        binding_baseline = capture.get("baseline_binding_endpoints") or {}
        binding_current = (
            presence["binding_endpoints"]
            if requires_pnp_binding_pair
            else presence["endpoints"]
        )
        awake_count = len(binding_current)
        baseline_ids = set(baseline)
        current_ids = set(current)
        removed = baseline_ids - current_ids
        added = current_ids - baseline_ids
        changed = {
            device_id
            for device_id in baseline_ids & current_ids
            if baseline[device_id].get("stable_signature")
            != current[device_id].get("stable_signature")
            or baseline[device_id].get("private_identity_digest")
            != current[device_id].get("private_identity_digest")
        }
        if removed or changed:
            return _controller_presence_capture_blocked(
                capture,
                code="baseline_endpoint_changed",
                reason="A controller that was already present changed during capture.",
            )

        missing_existing_proofs = {
            str(device_id)
            for device_id in capture.get("proof_device_ids") or []
            if str(device_id) not in _controller_presence_proofs
        }
        if missing_existing_proofs:
            return _controller_presence_capture_blocked(
                capture,
                code="proof_continuity_lost",
                reason="A previously proven controller was disconnected or invalidated.",
            )

        if requires_pnp_binding_pair:
            binding_removed, binding_added, binding_error = (
                _controller_presence_binding_delta(
                    binding_baseline,
                    binding_current,
                    [
                        str(value)
                        for value in capture.get("proof_device_ids") or []
                    ],
                )
            )
            if binding_error is not None:
                return _controller_presence_capture_blocked(
                    capture,
                    code=binding_error,
                    reason="A previously proven native XInput binding changed.",
                )
        else:
            binding_removed, binding_added = removed, added

        if type(player) is not int or player not in range(1, int(capture["players"]) + 1):
            return {
                "status": "blocked",
                "code": "unexpected_player",
                "reason": "Controllers must be captured in P1 then P2 order.",
                "restart_required": False,
            }
        if player != capture.get("next_player"):
            if (
                player == capture.get("last_verified_player")
                and isinstance(capture.get("last_verified_response"), Mapping)
            ):
                return dict(capture["last_verified_response"])
            return {
                "status": "blocked",
                "code": "unexpected_player",
                "reason": "Controllers must be captured in P1 then P2 order.",
                "restart_required": False,
            }

        phase = str(capture.get("phase") or "")
        expected_generation = int(capture.get("topology_generation") or 0)
        pending = capture.get("pending_candidate")

        if phase == "stabilizing_baseline":
            if not added and not binding_added and not binding_removed and generation == expected_generation:
                capture["phase"] = "awaiting_player"
                return {
                    "status": "baseline_ready",
                    "capture_id": capture_id,
                    "next_player": player,
                    "endpoint_awake_count": awake_count,
                    "topology_generation": generation,
                    "instruction": f"Wake only player {player}'s handheld controller.",
                }
            if (
                len(added) != 1
                or len(binding_added) != 1
                or binding_removed
                or generation != expected_generation + 1
            ):
                return _controller_presence_capture_blocked(
                    capture,
                    code="baseline_not_stable",
                    reason="The controller baseline changed before it was confirmed.",
                )
            # The start scan is already the baseline.  If the owner wakes P1
            # before the UI completes its confirmation sample, retain the exact
            # one-endpoint delta and prove it through the usual off/on cycle.
            capture["phase"] = "awaiting_player"
            phase = "awaiting_player"

        if phase == "awaiting_player":
            if not added and not binding_added:
                if generation != expected_generation:
                    return _controller_presence_capture_blocked(
                        capture,
                        code="unexpected_topology_generation",
                        reason="Controller topology changed outside the capture sequence.",
                    )
                return {
                    "status": "waiting",
                    "capture_id": capture_id,
                    "next_player": player,
                    "endpoint_awake_count": awake_count,
                    "topology_generation": generation,
                    "instruction": f"Wake only player {player}'s handheld controller.",
                }
            if (
                len(added) != 1
                or len(binding_added) != 1
                or binding_removed
                or generation != expected_generation + 1
            ):
                return _controller_presence_capture_blocked(
                    capture,
                    code="ambiguous_endpoint_delta",
                    reason="Exactly one new controller endpoint must appear.",
                )
            candidate_id = next(iter(added))
            candidate = current[candidate_id]
            binding_candidate_id = next(iter(binding_added))
            binding_candidate = binding_current[binding_candidate_id]
            if candidate["candidate_allowed"] is not True:
                return _controller_presence_capture_blocked(
                    capture,
                    code="foreign_endpoint_selected",
                    reason="Another controller owner controls the new endpoint.",
                )
            capture["pending_candidate"] = {
                "first_device_id": candidate_id,
                "stable_signature": candidate["stable_signature"],
                "first_private_identity_digest": candidate[
                    "private_identity_digest"
                ],
                "first_binding_device_id": binding_candidate_id,
                "binding_stable_signature": binding_candidate["stable_signature"],
                "first_binding_private_identity_digest": binding_candidate[
                    "private_identity_digest"
                ],
            }
            capture["phase"] = "awaiting_candidate_off"
            capture["topology_generation"] = generation
            return {
                "status": "candidate_detected",
                "capture_id": capture_id,
                "next_player": player,
                "endpoint_awake_count": awake_count,
                "instruction": f"Power player {player}'s controller off, then sample again.",
            }

        if not isinstance(pending, Mapping):
            return _controller_presence_capture_blocked(
                capture,
                code="invalid_capture_state",
                reason="The controller capture state is incomplete.",
            )

        first_candidate_id = str(pending.get("first_device_id") or "")
        first_binding_device_id = str(
            pending.get("first_binding_device_id") or ""
        )
        if phase == "awaiting_candidate_off":
            if added == {first_candidate_id}:
                candidate = current.get(first_candidate_id)
                binding_candidate = binding_current.get(
                    first_binding_device_id
                )
                if (
                    generation != expected_generation
                    or candidate is None
                    or binding_added != {first_binding_device_id}
                    or binding_removed
                    or binding_candidate is None
                    or candidate["candidate_allowed"] is not True
                    or candidate["stable_signature"]
                    != pending.get("stable_signature")
                    or candidate["private_identity_digest"]
                    != pending.get("first_private_identity_digest")
                    or binding_candidate["stable_signature"]
                    != pending.get("binding_stable_signature")
                    or binding_candidate["private_identity_digest"]
                    != pending.get("first_binding_private_identity_digest")
                ):
                    return _controller_presence_capture_blocked(
                        capture,
                        code="candidate_endpoint_changed",
                        reason="The candidate endpoint changed before power-off proof.",
                    )
                return {
                    "status": "waiting_for_power_off",
                    "capture_id": capture_id,
                    "next_player": player,
                    "instruction": f"Power player {player}'s controller off.",
                }
            if (
                added
                or binding_added
                or binding_removed
                or generation != expected_generation + 1
            ):
                return _controller_presence_capture_blocked(
                    capture,
                    code="candidate_power_off_ambiguous",
                    reason="Only the candidate endpoint may disappear during power-off proof.",
                )
            capture["phase"] = "awaiting_candidate_on"
            capture["topology_generation"] = generation
            return {
                "status": "candidate_off_verified",
                "capture_id": capture_id,
                "next_player": player,
                "instruction": f"Power player {player}'s controller back on, then sample again.",
            }

        if phase == "awaiting_candidate_on":
            if not added and not binding_added:
                if generation != expected_generation:
                    return _controller_presence_capture_blocked(
                        capture,
                        code="unexpected_topology_generation",
                        reason="Controller topology changed outside the capture sequence.",
                    )
                return {
                    "status": "waiting_for_power_on",
                    "capture_id": capture_id,
                    "next_player": player,
                    "instruction": f"Power player {player}'s controller back on.",
                }
            if (
                len(added) != 1
                or len(binding_added) != 1
                or binding_removed
                or generation != expected_generation + 1
            ):
                return _controller_presence_capture_blocked(
                    capture,
                    code="candidate_power_on_ambiguous",
                    reason="Exactly one controller endpoint may return during power-on proof.",
                )
            candidate_id = next(iter(added))
            candidate = current[candidate_id]
            binding_candidate_id = next(iter(binding_added))
            binding_candidate = binding_current[binding_candidate_id]
            if (
                candidate["candidate_allowed"] is not True
                or candidate["stable_signature"] != pending.get("stable_signature")
                or candidate["private_identity_digest"]
                != pending.get("first_private_identity_digest")
                or binding_candidate["candidate_allowed"] is not True
            ):
                return _controller_presence_capture_blocked(
                    capture,
                    code="candidate_endpoint_changed",
                    reason="The returning endpoint does not match the powered-off controller.",
                )
            # The controlled PnP endpoint is exact and the foreign topology is
            # unchanged above.  Windows may legitimately assign its returning
            # native XInput endpoint a different slot, so bind the returned slot
            # only after this verified physical off/on cycle.
            pending["device_id"] = candidate_id
            pending["private_identity_digest"] = pending[
                "first_private_identity_digest"
            ]
            pending["binding_device_id"] = binding_candidate_id
            pending["binding_stable_signature"] = binding_candidate[
                "stable_signature"
            ]
            pending["binding_private_identity_digest"] = binding_candidate[
                "private_identity_digest"
            ]
            pending["stable_after"] = now + _CONTROLLER_PRESENCE_STABLE_SECONDS
            capture["phase"] = "stabilizing_candidate"
            capture["topology_generation"] = generation
            return {
                "status": "stabilizing",
                "capture_id": capture_id,
                "next_player": player,
                "endpoint_awake_count": awake_count,
                "stable_in_seconds": _CONTROLLER_PRESENCE_STABLE_SECONDS,
                "instruction": "Keep this controller awake and sample once more.",
            }

        if phase != "stabilizing_candidate":
            return _controller_presence_capture_blocked(
                capture,
                code="invalid_capture_state",
                reason="The controller capture state is invalid.",
            )
        candidate_id = str(pending.get("device_id") or "")
        candidate = current.get(candidate_id)
        binding_candidate_id = str(pending.get("binding_device_id") or "")
        binding_candidate = binding_current.get(binding_candidate_id)
        if (
            generation != expected_generation
            or added != {candidate_id}
            or binding_added != {binding_candidate_id}
            or binding_removed
            or candidate is None
            or binding_candidate is None
            or candidate["candidate_allowed"] is not True
            or candidate["stable_signature"] != pending.get("stable_signature")
            or candidate["private_identity_digest"]
            != pending.get("private_identity_digest")
            or binding_candidate["stable_signature"]
            != pending.get("binding_stable_signature")
            or binding_candidate["private_identity_digest"]
            != pending.get("binding_private_identity_digest")
        ):
            return _controller_presence_capture_blocked(
                capture,
                code="candidate_endpoint_changed",
                reason="The returning controller endpoint did not remain exact and stable.",
            )
        stable_after = float(pending.get("stable_after") or 0.0)
        if now < stable_after:
            return {
                "status": "stabilizing",
                "capture_id": capture_id,
                "next_player": player,
                "endpoint_awake_count": awake_count,
                "stable_in_seconds": max(0.0, stable_after - now),
                "instruction": "Keep this controller awake and sample once more.",
            }
        if len(_controller_presence_proofs) >= _CONTROLLER_PRESENCE_MAX_PROOFS:
            return _controller_presence_capture_blocked(
                capture,
                code="proof_capacity_reached",
                reason="The live controller proof capacity was reached.",
            )

        proof_digest = _controller_presence_hash(
            {
                "contract": _CONTROLLER_PRESENCE_CONTRACT,
                "capture_id": capture_id,
                "player": player,
                "device_id": candidate_id,
                "stable_signature": candidate["stable_signature"],
                "private_identity_digest": candidate["private_identity_digest"],
                "binding_device_id": binding_candidate_id,
                "binding_stable_signature": binding_candidate["stable_signature"],
                "binding_private_identity_digest": binding_candidate[
                    "private_identity_digest"
                ],
                "foreign_digest": presence["foreign_digest"],
            }
        )
        _controller_presence_proofs[candidate_id] = {
            "player": player,
            "device_id": candidate_id,
            "stable_signature": candidate["stable_signature"],
            "private_identity_digest": candidate["private_identity_digest"],
            "physical_device_id": candidate["physical_device_id"],
            "controller_interface_id": candidate["controller_interface_id"],
            "identity_quality": candidate.get("identity_quality")
            or str(candidate["device"].get("identity_quality") or ""),
            "pnp_private_identity": dict(
                candidate.get("private_identity") or {}
            ),
            "binding_device_id": binding_candidate_id,
            "binding_stable_signature": binding_candidate["stable_signature"],
            "binding_private_identity_digest": binding_candidate[
                "private_identity_digest"
            ],
            "foreign_digest": presence["foreign_digest"],
            "proof_digest": proof_digest,
            "verified_at": now,
            "expires_at": now + _CONTROLLER_PRESENCE_PROOF_TTL_SECONDS,
        }
        capture["proof_device_ids"].append(candidate_id)
        capture["baseline_endpoints"] = {
            device_id: {
                "stable_signature": endpoint["stable_signature"],
                "private_identity_digest": endpoint["private_identity_digest"],
            }
            for device_id, endpoint in current.items()
        }
        capture["baseline_binding_endpoints"] = {
            device_id: {
                "stable_signature": endpoint["stable_signature"],
                "private_identity_digest": endpoint["private_identity_digest"],
                "explicit_foreign": endpoint["explicit_foreign"],
            }
            for device_id, endpoint in binding_current.items()
        }
        capture["pending_candidate"] = None
        capture["topology_generation"] = generation

        if player < int(capture["players"]):
            capture["next_player"] = player + 1
            capture["phase"] = "stabilizing_baseline"
            response = {
                "status": "player_verified",
                "capture_id": capture_id,
                "verified_player": player,
                "device_id": candidate_id,
                "identity_proven": True,
                "next_player": player + 1,
                "instruction": (
                    f"Keep P{player} awake. Sample the stable baseline before waking "
                    f"player {player + 1}."
                ),
            }
            capture["last_verified_player"] = player
            capture["last_verified_response"] = dict(response)
            return response

        _controller_presence_capture = None
        return {
            "status": "complete",
            "capture_id": capture_id,
            "verified_player": player,
            "device_id": candidate_id,
            "identity_proven": True,
            "verified_players": int(capture["players"]),
            "proof_ttl_seconds": _CONTROLLER_PRESENCE_PROOF_TTL_SECONDS,
        }


def get_controller_presence_status(
    *,
    devices: List[Dict[str, Any]] | None = None,
    _now: float | None = None,
) -> Dict[str, Any]:
    """Return public presence state; raw topology and SDL evidence stay private."""

    now = time.monotonic() if _now is None else float(_now)
    live_devices = scan_devices() if devices is None else devices
    if devices is not None:
        keyed = {
            str(device.get("device_id") or f"row-{index}"): device
            for index, device in enumerate(live_devices)
            if isinstance(device, Mapping)
        }
        _apply_controller_presence_proofs(keyed, _now=now)
    presence = _controller_presence_snapshot(
        [device for device in live_devices if isinstance(device, Mapping)]
    )
    generation = _observe_controller_presence_topology(presence)

    with _controller_presence_lock:
        _purge_controller_presence_state(now)
        proofs = [
            {
                "player": int(proof["player"]),
                "device_id": device_id,
                "identity_proven": True,
                "expires_in_seconds": max(
                    0, int(float(proof["expires_at"]) - now)
                ),
            }
            for device_id, proof in sorted(
                _controller_presence_proofs.items(),
                key=lambda item: int(item[1]["player"]),
            )
            if (
                (
                    isinstance(proof.get("pnp_private_identity"), Mapping)
                    and bool(proof.get("pnp_private_identity"))
                    and device_id in presence["pnp_endpoints"]
                    and str(proof.get("binding_device_id") or "")
                    in presence["binding_endpoints"]
                )
                or (
                    not proof.get("pnp_private_identity")
                    and device_id in presence["endpoints"]
                )
            )
        ]
        capture = _controller_presence_capture
        active_capture = None
        if capture is not None:
            active_capture = {
                "next_player": int(capture["next_player"]),
                "players": int(capture["players"]),
                "phase": str(capture.get("phase") or "unknown"),
                "expires_in_seconds": max(
                    0, int(float(capture["expires_at"]) - now)
                ),
            }

        return {
            "contract": _CONTROLLER_PRESENCE_CONTRACT,
            "observation_mode": "fresh_scan_with_controlled_cycle",
            "topology_generation": generation,
            "last_observed_at": _controller_presence_last_observed_at,
            "physical_transport_present": bool(
                presence["candidate_transport_present_count"]
            ),
            "candidate_transport_present_count": presence[
                "candidate_transport_present_count"
            ],
            "endpoint_awake_count": len(
                presence["binding_endpoints"]
                if devices is None and platform.system().lower() == "windows"
                else presence["binding_endpoints"] or presence["endpoints"]
            ),
            "identity_proven_count": len(proofs),
            "proofs": proofs,
            "active_capture": active_capture,
        }


def reset_controller_presence_capture() -> Dict[str, Any]:
    """Clear only volatile capture authority without touching topology state."""

    global _controller_presence_capture

    with _controller_presence_lock:
        cleared_active_capture = _controller_presence_capture is not None
        cleared_proof_count = len(_controller_presence_proofs)
        _controller_presence_capture = None
        _controller_presence_proofs.clear()
        return {
            "contract": _CONTROLLER_PRESENCE_CONTRACT,
            "status": "reset",
            "cleared_active_capture": cleared_active_capture,
            "cleared_proof_count": cleared_proof_count,
            "topology_generation": _controller_presence_topology_generation,
            "last_observed_at": _controller_presence_last_observed_at,
            "identity_proven_count": 0,
            "proofs": [],
            "active_capture": None,
        }


def _reset_controller_presence_state_for_tests() -> None:
    global _controller_presence_capture
    global _controller_presence_last_observed_at
    global _controller_presence_topology_digest
    global _controller_presence_topology_generation

    with _controller_presence_lock:
        _controller_presence_capture = None
        _controller_presence_proofs.clear()
        _controller_presence_topology_digest = None
        _controller_presence_topology_generation = 0
        _controller_presence_last_observed_at = None


def _load_live_encoder_declaration() -> Optional[Dict[str, Any]]:
    """Read the existing pacto 2P/4P declaration. Does not invent a new object."""

    try:
        from backend.constants.drive_root import get_drive_root_or_none
        from backend.services.encoder_declaration import load_encoder_declaration

        root = get_drive_root_or_none()
        if root is None:
            return None
        return load_encoder_declaration(root)
    except Exception:
        logger.exception("Cabinet encoder declaration could not be read")
        return None


def _device_is_8bitdo_handheld(device: Mapping[str, Any]) -> bool:
    vid = str(device.get("vid") or "").strip().lower()
    text = " ".join(
        str(device.get(key) or "")
        for key in ("product", "name", "manufacturer", "device_id")
    ).lower()
    return vid == "0x2dc8" or "8bitdo" in text


def _device_matches_declared_cabinet_vid_pid(
    device: Mapping[str, Any],
    declared: Mapping[str, Any],
) -> bool:
    declared_vp = _normalized_vid_pid(declared.get("vid"), declared.get("pid"))
    if not declared_vp or _device_is_8bitdo_handheld(device):
        return False
    return (
        _normalized_vid_pid(
            device.get("vid") or device.get("spoofed_vid"),
            device.get("pid") or device.get("spoofed_pid"),
        )
        == declared_vp
    )


def _declaration_cabinet_slots(
    devices: List[Mapping[str, Any]],
    declared: Mapping[str, Any],
) -> set[int]:
    """Exclude declared cabinet endpoints when Chuck publishes no XInput slots.

    pacto_2000t/4000t already carry VID/PID 0x045e:0x028e. Native XInput
    endpoints often have no VID/PID; the declared player count then excludes
    the always-connected cabinet slots so leftover 8BitDo XInput remains.
    """

    declared_players = int(declared.get("players") or 0)
    cabinet: set[int] = set()
    native_slots: list[int] = []
    for device in devices:
        if device.get("xinput") is not True:
            continue
        slot = device.get("joystick_index")
        interface = str(device.get("interface") or "").strip().casefold()
        if interface == "xinput_native" and type(slot) is int:
            native_slots.append(slot)
            domain = str(device.get("controller_domain") or "").strip().casefold()
            if domain == "controller_chuck":
                cabinet.add(slot)
                continue
        if type(slot) is not int:
            continue
        if _device_matches_declared_cabinet_vid_pid(device, declared):
            cabinet.add(slot)
    occupied = sorted(set(native_slots))
    if cabinet:
        return cabinet
    if len(occupied) <= declared_players:
        return set(occupied)
    return set(occupied[:declared_players])


def _declared_cabinet_exclude_slots(
    authoritative_boards: List[Dict[str, Any]],
    native_slots_by_board: Dict[int, List[int]],
    devices: List[Mapping[str, Any]],
) -> set[int] | None:
    """Return cabinet XInput slots from declaration, with Chuck occupancy if present.

    A valid 2P/4P declaration is enough. Empty Chuck occupancy no longer
    hides leftover handhelds.
    """

    declared = _load_live_encoder_declaration()
    if declared is None:
        return None
    declared_players = int(declared.get("players") or 0)
    if declared_players not in (2, 4):
        return None
    chuck_slots: set[int] = set()
    for board in authoritative_boards:
        for slot in native_slots_by_board.get(id(board)) or []:
            if type(slot) is int:
                chuck_slots.add(slot)
    if chuck_slots and len(chuck_slots) != declared_players:
        return None
    if chuck_slots:
        return chuck_slots
    return _declaration_cabinet_slots(devices, declared)


def _mark_leftover_handheld(device: Dict[str, Any]) -> None:
    """Promote a leftover XInput endpoint to Wizard after cabinet exclude."""

    device["suggested_role"] = "gamepad"
    device["controller_domain"] = "controller_wizard"
    device["selectable_by_wizard"] = True
    device["hidden_from_console_wizard"] = False
    device.pop("identity_ambiguous", None)
    device.pop("requires_identity_proof", None)
    device.pop("wizard_hidden_reason", None)


def _mark_exact_encoder_member(device: Dict[str, Any], board: Dict[str, Any]) -> None:
    device["suggested_role"] = "arcade_encoder"
    device["device_class"] = board.get("board_class") or "cabinet_encoder"
    device["controller_domain"] = "controller_chuck"
    device["hidden_from_console_wizard"] = True
    device["selectable_by_wizard"] = False
    device["wizard_hidden_reason"] = (
        "Exact Windows interface topology assigns this controller interface to Controller Chuck."
    )
    device["encoder_board"] = {
        "product": board.get("name") or board.get("product_string"),
        "registry_id": board.get("registry_id"),
        "board_type": board.get("board_type"),
        "players": board.get("players"),
        "confidence": board.get("confidence"),
        "detection_source": board.get("detection_source"),
    }
    device.setdefault("spoofed_vid", board.get("vid"))
    device.setdefault("spoofed_pid", board.get("pid"))


def _apply_encoder_board_identity(
    snapshot: Dict[str, Dict[str, Any]],
    encoder_boards: List[Dict[str, Any]],
) -> None:
    """Apply only exact topology ownership; never infer it from slot order."""
    try:
        from .encoder_board_registry import (
            exact_chuck_native_xinput_slots,
            exact_xinput_topology_member_ids,
            has_exact_xinput_topology_proof,
        )
    except Exception:  # pragma: no cover - package import guard
        return

    authoritative_boards = [
        board
        for board in encoder_boards
        if str(board.get("authority_status") or "").lower() == "cabinet_authoritative"
        and has_exact_xinput_topology_proof(board)
    ]
    if not authoritative_boards:
        return

    native_slots_by_board = {
        id(board): exact_chuck_native_xinput_slots(board)
        for board in authoritative_boards
    }

    board_members = {
        id(board): {
            str(value).strip().casefold()
            for value in exact_xinput_topology_member_ids(board)
            if str(value).strip()
        }
        for board in authoritative_boards
    }
    board_observations = {
        str(value).strip().casefold()
        for board in authoritative_boards
        for value in board.get("raw_device_ids") or []
        if str(value).strip()
    }
    board_vid_pids = {
        value
        for board in authoritative_boards
        for value in [_normalized_vid_pid(board.get("vid"), board.get("pid"))]
        if value
    }
    declared_chuck_slots = _declared_cabinet_exclude_slots(
        authoritative_boards,
        native_slots_by_board,
        list(snapshot.values()),
    )

    for device in list(snapshot.values()):
        interface = str(device.get("interface") or "").strip().casefold()
        joystick_index = device.get("joystick_index")
        if interface == "xinput_native" and type(joystick_index) is int:
            native_boards = [
                board
                for board in authoritative_boards
                if joystick_index in native_slots_by_board[id(board)]
            ]
            if len(native_boards) == 1:
                _mark_exact_encoder_member(device, native_boards[0])
                private_identity = getattr(device, "_controller_identity", None)
                if isinstance(private_identity, dict):
                    private_identity["chuck_native_slot_authority_digest"] = (
                        _controller_presence_hash(
                            {
                                "contract": "controller_chuck_native_slot_authority.v1",
                                "registry_id": native_boards[0].get("registry_id"),
                                "native_xinput_slot": joystick_index,
                            }
                        )
                    )
                continue

        raw_instance_ids = _private_raw_instance_ids(device)
        exact_board = next(
            (
                board
                for board in authoritative_boards
                if raw_instance_ids & board_members[id(board)]
            ),
            None,
        )
        if exact_board is not None:
            _mark_exact_encoder_member(device, exact_board)
            continue
        if not _is_generic_xinput_gamepad_name(device):
            continue

        # A distinct raw PnP instance or a live SDL identity outside the
        # board's spoofed VID/PID proves non-membership. Labels never do.
        device_vid_pid = _normalized_vid_pid(device.get("vid"), device.get("pid"))
        proven_external = bool(raw_instance_ids and raw_instance_ids.isdisjoint(board_observations))
        proven_external = proven_external or bool(
            device_vid_pid and device_vid_pid not in board_vid_pids
        )
        sdl_vid_pid = _live_sdl_vid_pid(device)
        proven_external = proven_external or bool(
            sdl_vid_pid and sdl_vid_pid not in board_vid_pids
        )
        if proven_external:
            device.setdefault("suggested_role", "gamepad")
            device.setdefault("controller_domain", "controller_wizard")
            device.setdefault("selectable_by_wizard", True)
            continue

        # After a valid 2P/4P declaration, leftover awake XInput endpoints
        # are the handhelds even when Chuck publishes no slots. 8BitDo
        # XInput spoofs the same 045e:028e name as the Pacto board.
        interface = str(device.get("interface") or "").strip().casefold()
        slot = device.get("joystick_index")
        leftover_after_cabinet_exclude = (
            declared_chuck_slots is not None
            and device.get("xinput") is True
            and interface.startswith("xinput")
            and type(slot) is int
            and slot not in declared_chuck_slots
        )
        if leftover_after_cabinet_exclude:
            _mark_leftover_handheld(device)
            continue

        device["suggested_role"] = "identity_ambiguous"
        device["controller_domain"] = "identity_unresolved"
        device["identity_ambiguous"] = True
        device["requires_identity_proof"] = True
        device["hidden_from_console_wizard"] = True
        device["selectable_by_wizard"] = False
        device["wizard_hidden_reason"] = (
            "This generic XInput endpoint cannot be correlated to or excluded from the cabinet encoder topology."
        )

    for board in authoritative_boards:
        summary = _encoder_board_summary_device(
            board,
            native_xinput_slots=native_slots_by_board[id(board)],
            exact_member_ids=sorted(board_members[id(board)]),
        )
        snapshot.setdefault(summary["device_id"], summary)


def _automatic_roster_blocked(code: str, **details: Any) -> Dict[str, Any]:
    return {
        "contract": _AUTOMATIC_ROSTER_CONTRACT,
        "method": _AUTOMATIC_ROSTER_METHOD,
        "status": "blocked",
        "code": code,
        "authority_scope": "session_projection",
        "join_scope": "set_not_pairwise",
        "physical_identity_joined": False,
        **details,
    }


def _build_automatic_controller_roster(
    devices: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Certify an unordered physical set and ordered live XInput slots.

    This deliberately does not correlate a ContainerID to an XInput slot.
    Chuck's exact topology excludes cabinet-owned slots; the remaining awake
    slots are assigned in ascending order for this session only.
    """

    chuck_slot_owners: Dict[int, str] = {}
    chuck_authority_digests: set[str] = set()
    chuck_exact_members: Dict[str, Dict[str, Any]] = {}
    for device in devices:
        if (
            str(device.get("interface") or "").strip().casefold()
            != "xinput_topology"
            or str(device.get("controller_domain") or "").strip().casefold()
            != "controller_chuck"
        ):
            continue
        private_identity = getattr(device, "_controller_identity", None)
        authority = (
            private_identity.get("chuck_native_slot_authority")
            if isinstance(private_identity, Mapping)
            else None
        )
        if not isinstance(authority, Mapping):
            continue
        authority_material = {
            "contract": authority.get("contract"),
            "registry_id": authority.get("registry_id"),
            "native_xinput_slots": authority.get("native_xinput_slots"),
            "exact_member_digest": authority.get("exact_member_digest"),
        }
        authority_digest = str(authority.get("authority_digest") or "")
        slots = authority.get("native_xinput_slots")
        exact_members = {
            str(value).strip().casefold()
            for value in private_identity.get("exact_member_ids") or []
            if str(value).strip()
        }
        if (
            authority.get("contract")
            != "controller_chuck_native_slot_authority.v1"
            or not authority_digest
            or authority_digest != _controller_presence_hash(authority_material)
            or not exact_members
            or authority.get("exact_member_digest")
            != _controller_presence_hash(sorted(exact_members))
            or not isinstance(slots, list)
            or not slots
            or any(type(slot) is not int or slot not in range(4) for slot in slots)
            or len(slots) != len(set(slots))
        ):
            return _automatic_roster_blocked(
                "chuck_native_slot_authority_invalid"
            )
        for slot in slots:
            if slot in chuck_slot_owners:
                return _automatic_roster_blocked(
                    "chuck_native_slot_authority_conflict"
                )
            chuck_slot_owners[slot] = authority_digest
        chuck_authority_digests.add(authority_digest)
        chuck_exact_members[authority_digest] = {
            "registry_id": str(authority.get("registry_id") or ""),
            "raw_instance_ids": exact_members,
        }

    # The persisted operator declaration (Pacto Tech 2P/4P) is the cabinet
    # exclusion contract. A live 2P/4P declaration excludes cabinet endpoints
    # even when Chuck publishes no XInput slots. No declaration means the
    # cabinet is not set up yet. A Chuck occupancy that disagrees with the
    # declaration means hardware changed and must be relearned.
    declared_board = _load_live_encoder_declaration()
    if declared_board is None:
        return _automatic_roster_blocked(
            "cabinet_topology_unverified",
            declaration_missing=True,
        )
    declared_players = int(declared_board.get("players") or 0)
    if declared_players not in (2, 4):
        return _automatic_roster_blocked(
            "cabinet_topology_unverified",
            declared_board_model=str(declared_board.get("board_model") or ""),
            declared_cabinet_endpoints=declared_players,
            observed_cabinet_endpoints=len(chuck_slot_owners),
        )
    if chuck_slot_owners and len(chuck_slot_owners) != declared_players:
        return _automatic_roster_blocked(
            "cabinet_topology_unverified",
            declared_board_model=str(declared_board.get("board_model") or ""),
            declared_cabinet_endpoints=declared_players,
            observed_cabinet_endpoints=len(chuck_slot_owners),
        )
    cabinet_slots = (
        set(chuck_slot_owners)
        if chuck_slot_owners
        else _declaration_cabinet_slots(devices, declared_board)
    )

    native_by_slot: Dict[int, Dict[str, Any]] = {}
    blinky_slots: set[int] = set()
    for device in devices:
        if (
            str(device.get("interface") or "").strip().casefold()
            != "xinput_native"
        ):
            continue
        endpoint = _controller_presence_binding_endpoint(device)
        if endpoint is None:
            return _automatic_roster_blocked("native_xinput_endpoint_ambiguous")
        slot = device.get("joystick_index")
        if slot in native_by_slot:
            return _automatic_roster_blocked("native_xinput_slot_duplicate")
        native_by_slot[slot] = device
        domain = str(device.get("controller_domain") or "").strip().casefold()
        if domain == "led_blinky":
            blinky_slots.add(slot)
        elif domain == "controller_chuck" and chuck_slot_owners and slot not in chuck_slot_owners:
            return _automatic_roster_blocked(
                "chuck_native_slot_authority_conflict"
            )
        elif (
            slot not in cabinet_slots
            and domain
            not in {"", "controller_wizard", "console_wizard", "identity_unresolved"}
        ):
            return _automatic_roster_blocked("native_xinput_ownership_ambiguous")

    if chuck_slot_owners and not set(chuck_slot_owners).issubset(native_by_slot):
        return _automatic_roster_blocked("chuck_native_slot_unavailable")

    eligible_slots = sorted(
        set(native_by_slot) - cabinet_slots - blinky_slots
    )
    if len(eligible_slots) != len(_AUTOMATIC_ROSTER_REQUIRED_PLAYERS):
        return _automatic_roster_blocked(
            "native_xinput_slot_count_mismatch",
            observed_external_controller_count=len(eligible_slots),
        )

    external_by_physical: Dict[str, Dict[str, Any]] = {}
    external_evidence: Dict[str, List[Dict[str, str]]] = {}
    for device in devices:
        if (
            str(device.get("interface") or "").strip().casefold()
            != "xinput_pnp"
            or device.get("xinput") is not True
        ):
            continue
        if _controller_presence_is_explicit_foreign(device):
            domain = str(
                device.get("controller_domain") or ""
            ).strip().casefold()
            board_marker = device.get("encoder_board")
            private_identity = getattr(device, "_controller_identity", None)
            raw_instance_ids = {
                str(value).strip().casefold()
                for value in (
                    private_identity.get("raw_instance_ids")
                    if isinstance(private_identity, Mapping)
                    else []
                )
                or []
                if str(value).strip()
            }
            registry_id = (
                str(board_marker.get("registry_id") or "")
                if isinstance(board_marker, Mapping)
                else ""
            )
            exact_chuck_member = bool(
                domain == "controller_chuck"
                and registry_id
                and raw_instance_ids
                and any(
                    registry_id == authority["registry_id"]
                    and raw_instance_ids
                    <= authority["raw_instance_ids"]
                    for authority in chuck_exact_members.values()
                )
            )
            if exact_chuck_member:
                continue
            if _device_matches_declared_cabinet_vid_pid(device, declared_board):
                continue
            return _automatic_roster_blocked(
                "native_xinput_ownership_ambiguous"
            )
        if _device_matches_declared_cabinet_vid_pid(device, declared_board):
            continue
        domain = str(device.get("controller_domain") or "").strip().casefold()
        if domain not in {
            "",
            "controller_wizard",
            "console_wizard",
            "identity_unresolved",
        }:
            return _automatic_roster_blocked(
                "native_xinput_ownership_ambiguous"
            )
        endpoint = _controller_presence_pnp_endpoint(device)
        if endpoint is None or endpoint.get("candidate_allowed") is not True:
            return _automatic_roster_blocked("external_endpoint_ambiguous")
        physical_id = str(endpoint.get("physical_device_id") or "")
        if not physical_id:
            return _automatic_roster_blocked("external_endpoint_ambiguous")
        incumbent = external_by_physical.get(physical_id)
        if incumbent is None or str(device.get("device_id") or "") < str(
            incumbent.get("device_id") or ""
        ):
            external_by_physical[physical_id] = device
        external_evidence.setdefault(physical_id, []).append(
            {
                "controller_interface_id": str(
                    endpoint.get("controller_interface_id") or ""
                ),
                "private_identity_digest": str(
                    endpoint.get("private_identity_digest") or ""
                ),
            }
        )

    required_count = len(_AUTOMATIC_ROSTER_REQUIRED_PLAYERS)
    if len(external_by_physical) != required_count:
        return _automatic_roster_blocked(
            "external_endpoint_count_mismatch",
            observed_external_controller_count=len(external_by_physical),
        )
    if len(external_by_physical) != len(eligible_slots):
        return _automatic_roster_blocked(
            "roster_count_mismatch",
            observed_external_controller_count=min(
                len(external_by_physical),
                len(eligible_slots),
            ),
        )

    presence = _controller_presence_snapshot(devices)
    topology_generation = _observe_controller_presence_topology(presence)
    external_material = [
        {
            "physical_device_id": physical_id,
            "interfaces": sorted(
                external_evidence[physical_id],
                key=lambda item: (
                    item["controller_interface_id"],
                    item["private_identity_digest"],
                ),
            ),
        }
        for physical_id in sorted(external_by_physical)
    ]
    external_pnp_set_digest = _controller_presence_hash(
        {
            "contract": "controller_external_pnp_set.v1",
            "physical_endpoints": external_material,
        }
    )
    native_slot_digest = _controller_presence_hash(
        {
            "contract": "controller_external_native_slots.v1",
            "slots": eligible_slots,
        }
    )
    chuck_slot_digest = _controller_presence_hash(
        {
            "contract": "controller_chuck_native_slots.v1",
            "slots": sorted(chuck_slot_owners),
            "authority_digests": sorted(chuck_authority_digests),
        }
    )
    foreign_policy = sorted(
        {
            (
                str(device.get("controller_domain") or "").strip().casefold(),
                str(device.get("physical_device_id") or ""),
                str(device.get("controller_interface_id") or ""),
            )
            for device in devices
            if _controller_presence_is_explicit_foreign(device)
        }
    )
    source_policy_digest = _controller_presence_hash(
        {
            "contract": "controller_source_policy.v1",
            "chuck_native_slot_digest": chuck_slot_digest,
            "foreign_digest": presence.get("foreign_digest"),
            "foreign_devices": foreign_policy,
        }
    )
    players = [
        {
            "player": player,
            "device_id": str(native_by_slot[slot].get("device_id") or ""),
            "physical_device_id": str(
                native_by_slot[slot].get("physical_device_id") or ""
            ),
            "controller_interface_id": str(
                native_by_slot[slot].get("controller_interface_id") or ""
            ),
            "interface": "xinput_native",
            "joystick_index": slot,
        }
        for player, slot in zip(_AUTOMATIC_ROSTER_REQUIRED_PLAYERS, eligible_slots)
    ]
    roster_material = {
        "contract": _AUTOMATIC_ROSTER_CONTRACT,
        "method": _AUTOMATIC_ROSTER_METHOD,
        "authority_scope": "session_projection",
        "join_scope": "set_not_pairwise",
        "physical_identity_joined": False,
        "required_players": list(_AUTOMATIC_ROSTER_REQUIRED_PLAYERS),
        "players": players,
        "external_pnp_set_digest": external_pnp_set_digest,
        "native_slot_digest": native_slot_digest,
        "chuck_slot_digest": chuck_slot_digest,
        "source_policy_digest": source_policy_digest,
        "topology_digest": str(presence.get("topology_digest") or ""),
        "topology_generation": topology_generation,
    }
    roster = {
        **roster_material,
        "status": "ready",
        "external_endpoint_count": len(external_by_physical),
        "eligible_native_slot_count": len(eligible_slots),
        "chuck_native_slot_count": len(chuck_slot_owners),
        "roster_digest": _controller_presence_hash(roster_material),
        "observed_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    roster["_private"] = {
        "external_pnp_devices": [
            external_by_physical[physical_id]
            for physical_id in sorted(external_by_physical)
        ],
        "player_devices": {
            player: native_by_slot[slot]
            for player, slot in zip(
                _AUTOMATIC_ROSTER_REQUIRED_PLAYERS,
                eligible_slots,
            )
        },
    }
    return roster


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
    
    # Windows PnP supplies stable ContainerID identity while native XInput
    # supplies RPCS3's live user-slot binding. PnP is read on both sides of the
    # native sample so a mid-scan topology swap fails closed. SDL is inventory
    # only and never assigns or preserves P1/P2.
    xinput_devices, native_xinput_devices, pnp_gamepads = (
        _stable_windows_controller_enumeration()
    )

    # XInput/gamepad devices (includes PactoTech-2000T)
    for device in xinput_devices:
        snapshot[device["device_id"]] = device

    for device in native_xinput_devices:
        snapshot[device["device_id"]] = device

    # Windows PnP fallback fills the gap when pygame sees no XInput slots.
    for device in pnp_gamepads:
        snapshot.setdefault(device["device_id"], device)

    # Wider Windows PnP HID fallback keeps Chuck useful when the Python HID
    # package is unavailable or when HID/USB enumeration returns nothing.
    if platform.system().lower() == "windows" and (hid is None or not snapshot):
        existing_pnp_observations = {
            key
            for device in snapshot.values()
            for key in _private_pnp_observation_keys(
                getattr(device, "_controller_identity", None)
            )
            if str(device.get("interface") or "").strip().casefold()
            == "xinput_pnp"
        }
        for device in _windows_pnp_hid_enumeration():
            observation_keys = _private_pnp_observation_keys(
                getattr(device, "_controller_identity", None)
            )
            if observation_keys & existing_pnp_observations:
                continue
            snapshot.setdefault(device["device_id"], device)
            existing_pnp_observations.update(observation_keys)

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
                vid == "0x2dc8"
                or "8bitdo" in descriptor_text
                or (
                    not device.get("suggested_role")
                    and any(token in descriptor_text for token in _HANDHELD_CONTROLLER_TEXT_TOKENS)
                )
            ):
                device["suggested_role"] = "gamepad"
                device["controller_domain"] = "controller_wizard"
                device["selectable_by_wizard"] = True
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

        encoder_boards = _stable_authoritative_encoder_boards(
            _awake_pnp_xinput_topology_digest(pnp_gamepads)
        )
        _apply_encoder_board_identity(snapshot, encoder_boards)

    _apply_controller_presence_proofs(snapshot)
    _observe_controller_presence_topology(
        _controller_presence_snapshot(list(snapshot.values()))
    )

    return list(snapshot.values())


def scan_devices_with_automatic_roster() -> Dict[str, Any]:
    """Return the compatible device list plus private set-scoped authority."""

    try:
        devices = scan_devices()
    except RuntimeError as exc:
        code = (
            "controller_topology_changed"
            if "topology changed" in str(exc).casefold()
            else "device_scan_failed"
        )
        return {
            "devices": [],
            "automatic_roster": _automatic_roster_blocked(code),
        }
    except Exception:
        logger.exception("Automatic controller roster scan failed")
        return {
            "devices": [],
            "automatic_roster": _automatic_roster_blocked(
                "device_scan_failed"
            ),
        }
    return {
        "devices": devices,
        "automatic_roster": _build_automatic_controller_roster(devices),
    }


__all__ = [
    "scan_devices",
    "scan_devices_with_automatic_roster",
    "get_scanner_capabilities",
    "get_controller_presence_status",
    "start_controller_presence_capture",
    "observe_controller_presence_capture",
    "reset_controller_presence_capture",
    "_apply_encoder_board_identity",
    "_apply_controller_presence_proofs",
    "_pnp_entries_to_gamepad_devices",
    "_pnp_entries_to_hid_devices",
]
