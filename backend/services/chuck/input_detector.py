from __future__ import annotations

import json
import logging
import re
import threading
import time
import ctypes
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple, TYPE_CHECKING

from ..encoder_detector import detect_encoder_boards

try:  # pragma: no cover - optional dependency
    from pynput import keyboard
except Exception:  # pragma: no cover - gracefully degrade when unavailable
    keyboard = None  # type: ignore

# HEADLESS MODE: Required for running as a backend service without display
# Must be set BEFORE pygame import
import os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from ..pygame_runtime import (
    PYGAME_ACCESS_LOCK,
    pygame,
    pygame_import_error,
    run_on_sdl_thread,
)

_PYGAME_IMPORT_ERROR: Optional[str] = pygame_import_error()


_XINPUT_ERROR: Optional[str] = None
_XINPUT_DLL_NAME: Optional[str] = None
_XINPUT_GET_STATE: Optional[Any] = None
_ERROR_SUCCESS = 0
_ERROR_DEVICE_NOT_CONNECTED = 1167


class _XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [
        ("wButtons", ctypes.c_ushort),
        ("bLeftTrigger", ctypes.c_ubyte),
        ("bRightTrigger", ctypes.c_ubyte),
        ("sThumbLX", ctypes.c_short),
        ("sThumbLY", ctypes.c_short),
        ("sThumbRX", ctypes.c_short),
        ("sThumbRY", ctypes.c_short),
    ]


class _XINPUT_STATE(ctypes.Structure):
    _fields_ = [
        ("dwPacketNumber", ctypes.c_ulong),
        ("Gamepad", _XINPUT_GAMEPAD),
    ]


_XINPUT_BUTTONS: Dict[int, str] = {
    0x0001: "DPAD_UP",
    0x0002: "DPAD_DOWN",
    0x0004: "DPAD_LEFT",
    0x0008: "DPAD_RIGHT",
    0x0010: "START",
    0x0020: "BACK",
    0x0040: "LEFT_THUMB",
    0x0080: "RIGHT_THUMB",
    0x0100: "LEFT_SHOULDER",
    0x0200: "RIGHT_SHOULDER",
    0x1000: "A",
    0x2000: "B",
    0x4000: "X",
    0x8000: "Y",
}
_XINPUT_BUTTON_BITS = {name: bit for bit, name in _XINPUT_BUTTONS.items()}
_XINPUT_TRIGGER_THRESHOLD = 30
_XINPUT_THUMB_THRESHOLD = 12000
_DEAD_PYGAME_JOYSTICK_FRAGMENT = "joystick not initialized"
_PYGAME_GAMEPAD_ERROR_PREFIX = "pygame gamepad poll failed: "

_WINMM_ERROR: Optional[str] = None
_WINMM_DLL: Optional[Any] = None
_WINMM_JOY_RETURNALL = 0x000000FF
_WINMM_JOY_POVCENTERED = 0xFFFF
_WINMM_AXIS_THRESHOLD_RATIO = 0.35
_WINMM_MAXPNAMELEN = 32
_WINMM_MAX_JOYSTICKS = 16


class _WINMM_JOYCAPSW(ctypes.Structure):
    _fields_ = [
        ("wMid", ctypes.c_ushort),
        ("wPid", ctypes.c_ushort),
        ("szPname", ctypes.c_wchar * _WINMM_MAXPNAMELEN),
        ("wXmin", ctypes.c_uint),
        ("wXmax", ctypes.c_uint),
        ("wYmin", ctypes.c_uint),
        ("wYmax", ctypes.c_uint),
        ("wZmin", ctypes.c_uint),
        ("wZmax", ctypes.c_uint),
        ("wNumButtons", ctypes.c_uint),
        ("wPeriodMin", ctypes.c_uint),
        ("wPeriodMax", ctypes.c_uint),
        ("wRmin", ctypes.c_uint),
        ("wRmax", ctypes.c_uint),
        ("wUmin", ctypes.c_uint),
        ("wUmax", ctypes.c_uint),
        ("wVmin", ctypes.c_uint),
        ("wVmax", ctypes.c_uint),
        ("wCaps", ctypes.c_uint),
        ("wMaxAxes", ctypes.c_uint),
        ("wNumAxes", ctypes.c_uint),
        ("wMaxButtons", ctypes.c_uint),
        ("szRegKey", ctypes.c_wchar * 32),
        ("szOEMVxD", ctypes.c_wchar * 260),
    ]


class _WINMM_JOYINFOEX(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_uint),
        ("dwFlags", ctypes.c_uint),
        ("dwXpos", ctypes.c_uint),
        ("dwYpos", ctypes.c_uint),
        ("dwZpos", ctypes.c_uint),
        ("dwRpos", ctypes.c_uint),
        ("dwUpos", ctypes.c_uint),
        ("dwVpos", ctypes.c_uint),
        ("dwButtons", ctypes.c_uint),
        ("dwButtonNumber", ctypes.c_uint),
        ("dwPOV", ctypes.c_uint),
        ("dwReserved1", ctypes.c_uint),
        ("dwReserved2", ctypes.c_uint),
    ]


def _load_xinput_get_state() -> Optional[Any]:
    global _XINPUT_ERROR, _XINPUT_DLL_NAME
    if os.name != "nt":
        _XINPUT_ERROR = "XInput is only available on Windows."
        return None
    for dll_name in ("xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll"):
        try:
            dll = ctypes.WinDLL(dll_name)  # type: ignore[attr-defined]
            get_state = dll.XInputGetState
            get_state.argtypes = [ctypes.c_uint, ctypes.POINTER(_XINPUT_STATE)]
            get_state.restype = ctypes.c_uint
            _XINPUT_DLL_NAME = dll_name
            _XINPUT_ERROR = None
            return get_state
        except Exception as exc:  # pragma: no cover - Windows runtime dependent
            _XINPUT_ERROR = str(exc)
    return None


_XINPUT_GET_STATE = _load_xinput_get_state()


def _load_winmm() -> Optional[Any]:
    global _WINMM_ERROR
    if os.name != "nt":
        _WINMM_ERROR = "WinMM joystick polling is only available on Windows."
        return None
    try:
        dll = ctypes.WinDLL("winmm.dll")  # type: ignore[attr-defined]
        dll.joyGetNumDevs.argtypes = []
        dll.joyGetNumDevs.restype = ctypes.c_uint
        dll.joyGetDevCapsW.argtypes = [
            ctypes.c_uint,
            ctypes.POINTER(_WINMM_JOYCAPSW),
            ctypes.c_uint,
        ]
        dll.joyGetDevCapsW.restype = ctypes.c_uint
        dll.joyGetPosEx.argtypes = [
            ctypes.c_uint,
            ctypes.POINTER(_WINMM_JOYINFOEX),
        ]
        dll.joyGetPosEx.restype = ctypes.c_uint
        _WINMM_ERROR = None
        return dll
    except Exception as exc:  # pragma: no cover - Windows runtime dependent
        _WINMM_ERROR = str(exc)
        return None


_WINMM_DLL = _load_winmm()


if TYPE_CHECKING:
    from .encoder_state import EncoderStateManager

logger = logging.getLogger(__name__)


def _pygame_joystick_snapshot_unlocked() -> Dict[str, Any]:
    """Return read-only pygame joystick state without starting listeners."""
    if pygame is None:
        return {
            "pygame_available": False,
            "pygame_initialized": False,
            "pygame_joystick_initialized": False,
            "joystick_count": 0,
            "joystick_names": [],
            "joystick_details": [],
            "capture_loop_error": None,
            "pygame_import_error": _PYGAME_IMPORT_ERROR,
        }

    snapshot: Dict[str, Any] = {
        "pygame_available": True,
        "pygame_initialized": bool(pygame.get_init()),
        "pygame_joystick_initialized": bool(pygame.joystick.get_init()),
        "joystick_count": 0,
        "joystick_names": [],
        "capture_loop_error": None,
        "pygame_import_error": None,
    }
    try:
        if not pygame.joystick.get_init():
            return snapshot
        count = pygame.joystick.get_count()
        snapshot["joystick_count"] = count
        names: List[Dict[str, Any]] = []
        for index in range(count):
            info: Dict[str, Any] = {"index": index}
            try:
                joystick = pygame.joystick.Joystick(index)
                if not joystick.get_init():
                    joystick.init()
                info.update({
                    "name": joystick.get_name(),
                    "guid": joystick.get_guid() if hasattr(joystick, "get_guid") else None,
                    "instance_id": (
                        joystick.get_instance_id()
                        if hasattr(joystick, "get_instance_id")
                        else None
                    ),
                    "num_buttons": joystick.get_numbuttons(),
                    "num_axes": joystick.get_numaxes(),
                    "num_hats": joystick.get_numhats(),
                })
            except Exception as exc:
                info["error"] = str(exc)
            names.append(info)
        snapshot["joystick_names"] = names
        snapshot["joystick_details"] = names
    except Exception as exc:
        snapshot["capture_loop_error"] = str(exc)
    return snapshot


def _pygame_joystick_snapshot() -> Dict[str, Any]:
    return run_on_sdl_thread(_pygame_joystick_snapshot_unlocked)


def get_pygame_diagnostics_snapshot() -> Dict[str, Any]:
    """Read-only module-level pygame joystick diagnostics."""
    return _pygame_joystick_snapshot()


def _xinput_state_to_dict(index: int, state: _XINPUT_STATE) -> Dict[str, Any]:
    gamepad = state.Gamepad
    return {
        "index": index,
        "connected": True,
        "packet_number": int(state.dwPacketNumber),
        "button_bitmask": int(gamepad.wButtons),
        "buttons": [
            name for bit, name in _XINPUT_BUTTONS.items()
            if gamepad.wButtons & bit
        ],
        "left_trigger": int(gamepad.bLeftTrigger),
        "right_trigger": int(gamepad.bRightTrigger),
        "thumb_lx": int(gamepad.sThumbLX),
        "thumb_ly": int(gamepad.sThumbLY),
        "thumb_rx": int(gamepad.sThumbRX),
        "thumb_ry": int(gamepad.sThumbRY),
    }


def _read_xinput_slot(index: int) -> Dict[str, Any]:
    if _XINPUT_GET_STATE is None:
        return {
            "index": index,
            "connected": False,
            "error": _XINPUT_ERROR,
        }
    state = _XINPUT_STATE()
    result = _XINPUT_GET_STATE(index, ctypes.byref(state))
    if result == _ERROR_SUCCESS:
        return _xinput_state_to_dict(index, state)
    payload: Dict[str, Any] = {
        "index": index,
        "connected": False,
        "error_code": int(result),
    }
    if result != _ERROR_DEVICE_NOT_CONNECTED:
        payload["error"] = f"XInputGetState failed with code {int(result)}"
    return payload


def _xinput_snapshot() -> Dict[str, Any]:
    slots = [_read_xinput_slot(index) for index in range(4)]
    connected_indexes = [
        slot["index"] for slot in slots
        if slot.get("connected")
    ]
    return {
        "xinput_available": _XINPUT_GET_STATE is not None,
        "xinput_dll_loaded": _XINPUT_DLL_NAME,
        "xinput_error": _XINPUT_ERROR,
        "xinput_slots": slots,
        "xinput_connected_indexes": connected_indexes,
        "xinput_last_packet_numbers": {
            slot["index"]: slot.get("packet_number")
            for slot in slots
            if slot.get("connected")
        },
        "xinput_last_button_bitmasks": {
            slot["index"]: slot.get("button_bitmask")
            for slot in slots
            if slot.get("connected")
        },
        "xinput_last_trigger_values": {
            slot["index"]: {
                "left": slot.get("left_trigger"),
                "right": slot.get("right_trigger"),
            }
            for slot in slots
            if slot.get("connected")
        },
        "xinput_last_thumb_values": {
            slot["index"]: {
                "lx": slot.get("thumb_lx"),
                "ly": slot.get("thumb_ly"),
                "rx": slot.get("thumb_rx"),
                "ry": slot.get("thumb_ry"),
            }
            for slot in slots
            if slot.get("connected")
        },
    }


def get_xinput_diagnostics_snapshot() -> Dict[str, Any]:
    """Read-only module-level Windows XInput diagnostics."""
    return _xinput_snapshot()


def _winmm_caps_to_dict(index: int, caps: _WINMM_JOYCAPSW) -> Dict[str, Any]:
    return {
        "index": index,
        "name": str(caps.szPname).strip("\x00"),
        "manufacturer_id": int(caps.wMid),
        "product_id": int(caps.wPid),
        "num_buttons": int(caps.wNumButtons),
        "num_axes": int(caps.wNumAxes),
        "axis_ranges": {
            "x": [int(caps.wXmin), int(caps.wXmax)],
            "y": [int(caps.wYmin), int(caps.wYmax)],
            "z": [int(caps.wZmin), int(caps.wZmax)],
            "r": [int(caps.wRmin), int(caps.wRmax)],
            "u": [int(caps.wUmin), int(caps.wUmax)],
            "v": [int(caps.wVmin), int(caps.wVmax)],
        },
    }


def _read_winmm_device(index: int) -> Dict[str, Any]:
    if _WINMM_DLL is None:
        return {"index": index, "connected": False, "error": _WINMM_ERROR}

    caps = _WINMM_JOYCAPSW()
    caps_result = _WINMM_DLL.joyGetDevCapsW(
        index,
        ctypes.byref(caps),
        ctypes.sizeof(caps),
    )
    if caps_result != 0:
        return {
            "index": index,
            "connected": False,
            "error_code": int(caps_result),
        }

    info = _WINMM_JOYINFOEX()
    info.dwSize = ctypes.sizeof(_WINMM_JOYINFOEX)
    info.dwFlags = _WINMM_JOY_RETURNALL
    pos_result = _WINMM_DLL.joyGetPosEx(index, ctypes.byref(info))
    if pos_result != 0:
        return {
            **_winmm_caps_to_dict(index, caps),
            "connected": False,
            "error_code": int(pos_result),
        }

    return {
        **_winmm_caps_to_dict(index, caps),
        "connected": True,
        "buttons_bitmask": int(info.dwButtons),
        "button_number": int(info.dwButtonNumber),
        "pov": int(info.dwPOV),
        "axes": {
            "x": int(info.dwXpos),
            "y": int(info.dwYpos),
            "z": int(info.dwZpos),
            "r": int(info.dwRpos),
            "u": int(info.dwUpos),
            "v": int(info.dwVpos),
        },
    }


def _winmm_snapshot() -> Dict[str, Any]:
    if _WINMM_DLL is None:
        return {
            "winmm_available": False,
            "winmm_error": _WINMM_ERROR,
            "winmm_devices": [],
            "winmm_connected_indexes": [],
        }

    try:
        count = min(int(_WINMM_DLL.joyGetNumDevs()), _WINMM_MAX_JOYSTICKS)
    except Exception as exc:  # pragma: no cover - Windows runtime dependent
        return {
            "winmm_available": False,
            "winmm_error": str(exc),
            "winmm_devices": [],
            "winmm_connected_indexes": [],
        }

    devices = [_read_winmm_device(index) for index in range(count)]
    return {
        "winmm_available": True,
        "winmm_error": None,
        "winmm_devices": devices,
        "winmm_connected_indexes": [
            device["index"] for device in devices if device.get("connected")
        ],
    }


def get_winmm_diagnostics_snapshot() -> Dict[str, Any]:
    """Read-only module-level Windows joystick diagnostics."""
    return _winmm_snapshot()


@dataclass(frozen=True)
class InputEvent:
    """Represents a single detected encoder input event."""

    timestamp: float
    keycode: str
    pin: int
    control_key: str
    player: int
    control_type: str
    source_id: str = ""  # Board type identifier for player identity calibration
    input_mode: str = "keyboard"  # keyboard, xinput, or dinput
    device_id: int = 1  # MAME-compatible 1-based device index (pygame JS0 -> device_id=1)
    raw_input: Optional[Dict[str, Any]] = None
    device_identity: Optional[Dict[str, Any]] = None
    expected_source: Optional[Dict[str, Any]] = None
    source_matches_cabinet: Optional[bool] = None
    source_warning: Optional[str] = None


# XInput Trigger-to-Button mapping for MAME compatibility
# Xbox triggers are axes 4 & 5, but MAME treats them as buttons 7 & 8
TRIGGER_TO_BUTTON = {
    "TRIGGER_0": "BUTTON7",  # Left Trigger (LT) -> Button 7
    "TRIGGER_1": "BUTTON8",  # Right Trigger (RT) -> Button 8
}


# Encoder mode detection
ENCODER_MODES = {
    "keyboard": "Keyboard Mode - sends keystrokes",
    "xinput": "XInput Mode - Xbox controller emulation",
    "dinput": "DirectInput Mode - Generic gamepad",
    "unknown": "Unknown mode",
}



def detect_input_mode(keycode: str) -> str:
    """Detect encoder mode from a captured keycode/input.
    
    Returns: "keyboard", "xinput", "dinput", or "unknown"
    """
    if not keycode:
        return "unknown"
    
    kc = keycode.lower()

    # Chuck gamepad polling emits JS-suffixed display codes for XInput/DInput
    # devices. Classify those before broad single-letter keyboard heuristics.
    if "_js" in kc or kc.startswith(("axis_", "trigger_", "dpad_", "xinput_", "winmm_")):
        return "xinput"
    
    # Keyboard mode indicators
    if kc.startswith("key_") or kc.startswith("shift") or kc.startswith("ctrl"):
        return "keyboard"
    if any(kc.startswith(p) for p in ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "t", "u", "v", "w", "x", "y", "z"]):
        return "keyboard"
    if kc in ["up", "down", "left", "right", "enter", "space", "escape", "tab"]:
        return "keyboard"
    
    # XInput mode indicators (Xbox controller)
    if "axis" in kc or "stick" in kc:
        return "xinput"
    if kc.startswith("btn_") and any(x in kc for x in ["a", "b", "x", "y", "lb", "rb", "lt", "rt", "start", "back", "guide"]):
        return "xinput"
    if "dpad" in kc or "trigger" in kc or "bumper" in kc:
        return "xinput"
    
    # DirectInput mode indicators (generic gamepad)
    if kc.startswith("button") or kc.startswith("btn"):
        # DirectInput uses numbered buttons (button0, button1, etc.)
        return "dinput"
    if "hat" in kc or "pov" in kc:
        return "dinput"
    
    # Function keys often used by keyboard-mode encoders
    if kc.startswith("f") and kc[1:].isdigit():
        return "keyboard"
    
    return "unknown"


_KEY_ALIAS_MAP: Dict[str, str] = {
    "ctrl_l": "left_ctrl",
    "ctrl": "left_ctrl",
    "ctrl_r": "right_ctrl",
    "shift_l": "left_shift",
    "shift_r": "right_shift",
    "alt_l": "left_alt",
    "alt_r": "right_alt",
    "return": "enter",
    "carriage_return": "enter",
    "esc": "escape",
    "del": "delete",
    "decimal": ".",
}

_MAPPING_DIR = Path(__file__).resolve().parents[2] / "data" / "board_mappings"


def _normalize_vid_pid(vid: Any, pid: Any) -> Optional[str]:
    if vid is None or pid is None:
        return None
    try:
        vid_text = str(vid).lower().replace("0x", "").strip()
        pid_text = str(pid).lower().replace("0x", "").strip()
        if not vid_text or not pid_text:
            return None
        return f"{int(vid_text, 16):04x}:{int(pid_text, 16):04x}"
    except Exception:
        return None


def _expected_joystick_indices(expected: Dict[str, Any]) -> List[int]:
    explicit = expected.get("expected_joystick_indices")
    if isinstance(explicit, list):
        return [int(value) for value in explicit if isinstance(value, (int, str)) and str(value).isdigit()]

    interfaces = expected.get("interfaces") or expected.get("xinput_interfaces") or []
    indices: List[int] = []
    if isinstance(interfaces, list):
        for interface in interfaces:
            match = re.search(r"IG_(\d{2})", str(interface), re.IGNORECASE)
            if match:
                indices.append(int(match.group(1)))

    if indices:
        return sorted(set(indices))

    players = expected.get("players")
    try:
        player_count = int(players)
    except Exception:
        player_count = 0
    if player_count > 0:
        return list(range(player_count))
    return []


def _source_warning(device_identity: Dict[str, Any], expected_name: str) -> str:
    label = (
        device_identity.get("name")
        or device_identity.get("product")
        or device_identity.get("device_id")
        or "another controller"
    )
    return f"Captured input came from {label}, not {expected_name}."


def _expected_source_requires_gamepad(expected: Dict[str, Any]) -> bool:
    """Return True when the expected cabinet source is known to be a gamepad board."""
    selected = expected.get("selected_authority") if isinstance(expected.get("selected_authority"), dict) else {}
    evidence = selected.get("evidence") if isinstance(selected.get("evidence"), dict) else {}
    modes = expected.get("modes") if isinstance(expected.get("modes"), dict) else {}
    mode_text = " ".join(
        str(value).lower()
        for value in (
            expected.get("input_mode"),
            expected.get("interface"),
            expected.get("detection_source"),
            expected.get("board_class"),
            selected.get("board_class"),
            evidence.get("usb_personality"),
            evidence.get("interface"),
        )
        if value is not None
    )
    if modes.get("xinput") is True:
        return True
    if expected.get("expected_joystick_indices") or expected.get("interfaces") or expected.get("xinput_interfaces"):
        return True
    # Brook UFB is declared cabinet-authoritative as an XInput/fight-stick board;
    # keyboard captures during learn mode are therefore noise, not cabinet truth.
    return "xinput" in mode_text or "fight_stick" in mode_text or "gamepad" in mode_text


class InputDetectionService:
    """Captures keyboard and gamepad events from encoder boards and emits structured events."""

    def __init__(self, board_type: str, drive_root: Path) -> None:
        bt = (board_type or "generic").lower()
        if bt in ("auto", "brook_ufb"):
            bt = "generic"  # minimal: resolve common auto/XInput encoders to working generic
        self.board_type = bt
        self.drive_root = Path(drive_root)
        self._handlers: Set[Callable[[InputEvent], None]] = set()
        self._raw_handlers: Set[Callable[[str], None]] = set()  # Learn mode handlers
        self._listener: Optional["keyboard.Listener"] = None
        self._gamepad_thread: Optional[threading.Thread] = None
        self._xinput_thread: Optional[threading.Thread] = None
        self._winmm_thread: Optional[threading.Thread] = None
        self._gamepad_stop_event = threading.Event()
        self._xinput_stop_event = threading.Event()
        self._winmm_stop_event = threading.Event()
        self._gamepad_ready_event: Optional[threading.Event] = None  # Signals when gamepad init done
        self._listener_lock = threading.Lock()
        self._keycode_to_pin = self._load_mapping()
        self._pin_to_control = self._load_pin_to_control_map()
        self._learn_mode = False  # When True, capture ALL keys
        self._expected_learn_source: Optional[Dict[str, Any]] = None
        self._encoder_state_manager: Optional["EncoderStateManager"] = None
        self._last_poll_time: Optional[float] = None
        self._last_raw_code: Optional[str] = None
        self._last_event_time: Optional[float] = None
        self._last_exception: Optional[str] = None
        self._capture_loop_error: Optional[str] = None
        self._last_joystick_snapshot: Dict[str, Any] = _pygame_joystick_snapshot()
        self._poll_iterations = 0
        self._last_polled_joystick_index: Optional[int] = None
        self._last_state_change_seen: Optional[Dict[str, Any]] = None
        self._last_button_states_sample: Dict[int, List[bool]] = {}
        self._last_axis_states_sample: Dict[int, List[float]] = {}
        self._last_hat_states_sample: Dict[int, List[Tuple[int, int]]] = {}
        self._last_pygame_event_types: List[str] = []
        self._xinput_poll_iterations = 0
        self._xinput_last_state_change_seen: Optional[Dict[str, Any]] = None
        self._xinput_last_packet_numbers: Dict[int, int] = {}
        self._xinput_last_button_bitmasks: Dict[int, int] = {}
        self._xinput_last_trigger_values: Dict[int, Dict[str, int]] = {}
        self._xinput_last_thumb_values: Dict[int, Dict[str, int]] = {}
        self._winmm_poll_iterations = 0
        self._winmm_last_state_change_seen: Optional[Dict[str, Any]] = None
        self._winmm_last_devices: List[Dict[str, Any]] = []
        self._proven_input_backend: Optional[Dict[str, Any]] = None
    
    def set_encoder_state_manager(self, manager: "EncoderStateManager") -> None:
        """Set the encoder state manager for mode drift detection."""
        self._encoder_state_manager = manager

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def start_listening(self) -> None:
        """Begin listening for encoder keyboard AND gamepad events."""
        with self._listener_lock:
            # Start keyboard listener if pynput available
            if keyboard is not None:
                if self._listener is None:
                    self._listener = keyboard.Listener(on_press=self._handle_key_press)
                    self._listener.daemon = True
                    self._listener.start()
                    logger.info("[InputDetector] KEYBOARD LISTENER STARTED for %s", self.board_type)
                    logger.info("[InputDetector] Learn mode: %s", self._learn_mode)
                    logger.info("[InputDetector] Raw handlers: %d", len(self._raw_handlers))
                    logger.info("Keyboard detection started for board type %s", self.board_type)
                else:
                    logger.info("[InputDetector] Keyboard listener already running for %s", self.board_type)
            else:
                logger.warning("[InputDetector] pynput not installed - keyboard detection disabled")
            
            # Start gamepad listener if pygame available
            if pygame is not None:
                if self._gamepad_thread is None or not self._gamepad_thread.is_alive():
                    self._gamepad_stop_event.clear()
                    self._gamepad_ready_event = threading.Event()  # Signal when ready
                    self._gamepad_thread = threading.Thread(
                        target=self._gamepad_listener_loop,
                        daemon=True,
                        name="GamepadListener"
                    )
                    self._gamepad_thread.start()

                    # Wait for gamepad initialization to complete
                    # This fixes "first axis input lost" bug where joystick directions
                    # don't register until after first button press
                    if self._gamepad_ready_event.wait(timeout=2.0):
                        joystick_count = run_on_sdl_thread(
                            pygame.joystick.get_count
                        )
                        logger.info(
                            "[InputDetector] Gamepad listener ready for %s (%d gamepads)",
                            self.board_type,
                            joystick_count,
                        )
                        logger.info("Gamepad detection started for board type %s (%d gamepads)", self.board_type, joystick_count)
                    else:
                        logger.warning("[InputDetector] Gamepad initialization timed out, but continuing")
                        logger.warning("Gamepad initialization timeout for board type %s", self.board_type)
            else:
                logger.warning("[InputDetector] pygame not installed - gamepad detection disabled")

            if _XINPUT_GET_STATE is not None:
                if self._xinput_thread is None or not self._xinput_thread.is_alive():
                    self._xinput_stop_event.clear()
                    self._xinput_thread = threading.Thread(
                        target=self._xinput_listener_loop,
                        daemon=True,
                        name="XInputListener",
                    )
                    self._xinput_thread.start()
                    logger.info("Windows XInput detection started for board type %s", self.board_type)
            else:
                logger.debug("Windows XInput detection unavailable: %s", _XINPUT_ERROR)

            if _WINMM_DLL is not None:
                if self._winmm_thread is None or not self._winmm_thread.is_alive():
                    self._winmm_stop_event.clear()
                    self._winmm_thread = threading.Thread(
                        target=self._winmm_listener_loop,
                        daemon=True,
                        name="WinMMJoystickListener",
                    )
                    self._winmm_thread.start()
                    logger.info("Windows WinMM joystick detection started for board type %s", self.board_type)
            else:
                logger.debug("Windows WinMM joystick detection unavailable: %s", _WINMM_ERROR)

    def stop_listening(self) -> None:
        """Stop listening for keyboard and gamepad events."""
        with self._listener_lock:
            # Stop keyboard listener
            if self._listener is not None:
                self._listener.stop()
                self._listener = None
                logger.info("Keyboard detection stopped.")
            
            # Stop gamepad listener
            if self._gamepad_thread is not None and self._gamepad_thread.is_alive():
                self._gamepad_stop_event.set()
                self._gamepad_thread.join(timeout=1.0)
                self._gamepad_thread = None
                logger.info("Gamepad detection stopped.")

            if self._xinput_thread is not None and self._xinput_thread.is_alive():
                self._xinput_stop_event.set()
                self._xinput_thread.join(timeout=1.0)
                self._xinput_thread = None
                logger.info("Windows XInput detection stopped.")

            if self._winmm_thread is not None and self._winmm_thread.is_alive():
                self._winmm_stop_event.set()
                self._winmm_thread.join(timeout=1.0)
                self._winmm_thread = None
                logger.info("Windows WinMM joystick detection stopped.")

    def register_handler(self, handler: Callable[[InputEvent], None]) -> None:
        """Register a callback to be invoked when an input event is detected."""
        self._handlers.add(handler)

    def unregister_handler(self, handler: Callable[[InputEvent], None]) -> None:
        """Remove a previously registered callback handler."""
        self._handlers.discard(handler)

    def set_learn_mode(self, enabled: bool) -> None:
        """Enable or disable learn mode (captures all keys, not just mapped ones)."""
        self._learn_mode = enabled
        logger.info("Learn mode %s", "enabled" if enabled else "disabled")

    def set_expected_learn_source(self, source: Optional[Dict[str, Any]]) -> None:
        self._expected_learn_source = source or None
        logger.info("Expected learn source set: %s", self._expected_learn_source)

    def set_proven_input_backend(self, proof: Optional[Dict[str, Any]]) -> None:
        """Attach accepted proof metadata to diagnostics and learned events."""
        self._proven_input_backend = proof or None
        logger.info("Proven input backend set: %s", self._proven_input_backend)

    def diagnostics_snapshot(self) -> Dict[str, Any]:
        pygame_snapshot = _pygame_joystick_snapshot()
        xinput_snapshot = _xinput_snapshot()
        winmm_snapshot = _winmm_snapshot()
        if self._last_joystick_snapshot.get("joystick_names"):
            pygame_snapshot["last_listener_joystick_names"] = self._last_joystick_snapshot.get("joystick_names")
        return {
            "listener_active": bool(
                (self._listener is not None)
                or (self._gamepad_thread is not None and self._gamepad_thread.is_alive())
                or (self._winmm_thread is not None and self._winmm_thread.is_alive())
            ),
            "learn_mode": bool(self._learn_mode),
            "expected_source": self._expected_learn_source,
            "pygame_available": pygame_snapshot["pygame_available"],
            "pygame_initialized": pygame_snapshot["pygame_initialized"],
            "pygame_joystick_initialized": pygame_snapshot["pygame_joystick_initialized"],
            "joystick_count": pygame_snapshot["joystick_count"],
            "joystick_names": pygame_snapshot["joystick_names"],
            "joystick_details": pygame_snapshot.get("joystick_details", pygame_snapshot["joystick_names"]),
            "last_listener_joystick_names": pygame_snapshot.get("last_listener_joystick_names", []),
            "pygame_import_error": pygame_snapshot.get("pygame_import_error"),
            "last_poll_time": self._last_poll_time,
            "last_raw_code": self._last_raw_code,
            "last_event_time": self._last_event_time,
            "capture_loop_error": self._capture_loop_error or pygame_snapshot.get("capture_loop_error"),
            "last_exception": self._last_exception,
            "poll_iterations": self._poll_iterations,
            "last_polled_joystick_index": self._last_polled_joystick_index,
            "last_state_change_seen": self._last_state_change_seen,
            "last_button_states_sample": self._last_button_states_sample,
            "last_axis_states_sample": self._last_axis_states_sample,
            "last_hat_states_sample": self._last_hat_states_sample,
            "last_pygame_event_types": self._last_pygame_event_types,
            "xinput_available": xinput_snapshot["xinput_available"],
            "xinput_dll_loaded": xinput_snapshot["xinput_dll_loaded"],
            "xinput_error": self._capture_loop_error or xinput_snapshot["xinput_error"],
            "xinput_slots": xinput_snapshot["xinput_slots"],
            "xinput_connected_indexes": xinput_snapshot["xinput_connected_indexes"],
            "xinput_poll_iterations": self._xinput_poll_iterations,
            "xinput_last_state_change_seen": self._xinput_last_state_change_seen,
            "xinput_last_packet_numbers": self._xinput_last_packet_numbers or xinput_snapshot["xinput_last_packet_numbers"],
            "xinput_last_button_bitmasks": self._xinput_last_button_bitmasks or xinput_snapshot["xinput_last_button_bitmasks"],
            "xinput_last_trigger_values": self._xinput_last_trigger_values or xinput_snapshot["xinput_last_trigger_values"],
            "xinput_last_thumb_values": self._xinput_last_thumb_values or xinput_snapshot["xinput_last_thumb_values"],
            "winmm_available": winmm_snapshot["winmm_available"],
            "winmm_error": winmm_snapshot["winmm_error"],
            "winmm_devices": winmm_snapshot["winmm_devices"],
            "winmm_connected_indexes": winmm_snapshot["winmm_connected_indexes"],
            "winmm_poll_iterations": self._winmm_poll_iterations,
            "winmm_last_state_change_seen": self._winmm_last_state_change_seen,
            "winmm_last_devices": self._winmm_last_devices,
            "proven_input_backend": self._proven_input_backend,
            "keyboard_listener_active": self._listener is not None,
            "gamepad_polling_active": bool(
                self._gamepad_thread is not None and self._gamepad_thread.is_alive()
            ),
            "xinput_polling_active": bool(
                self._xinput_thread is not None and self._xinput_thread.is_alive()
            ),
            "winmm_polling_active": bool(
                self._winmm_thread is not None and self._winmm_thread.is_alive()
            ),
        }

    def register_raw_handler(self, handler: Callable[[str], None]) -> None:
        """Register a callback for raw key codes (used in learn mode)."""
        self._raw_handlers.add(handler)

    def unregister_raw_handler(self, handler: Callable[[str], None]) -> None:
        """Remove a raw key handler."""
        self._raw_handlers.discard(handler)

    def on_input_detected(
        self,
        keycode: str,
        identity_bindings: Optional[Dict[str, int]] = None,
    ) -> InputEvent:
        """Convert a keycode into an InputEvent and notify observers.
        
        Args:
            keycode: The detected keycode string.
            identity_bindings: Optional map of source_id -> player number for calibrated identity.
        """
        lookup_name = self._canonical_name_from_display(keycode)
        pin = self._keycode_to_pin.get(lookup_name)

        if pin is None:
            if not self._learn_mode:
                raise KeyError(f"Keycode '{lookup_name}' not mapped for board {self.board_type}")

            # Learn mode: allow unmapped keys with synthesized metadata
            pin = 0
            player = 0
            control_key = "unmapped"
            control_type = "unknown"
        else:
            # Use identity binding if available, otherwise fall back to pin-based inference
            player = resolve_player_with_identity(pin, self.board_type, identity_bindings)
            mapped = self._pin_to_control.get(pin)
            if mapped:
                control_key, control_type = mapped
            else:
                _, control_key, control_type = _infer_control_from_pin(pin)
        
        raw_input = self._raw_input_from_keycode(keycode)
        if self._proven_input_backend:
            # Proof metadata is audit evidence only; mapping generation still uses
            # the concrete raw_input fields above.
            raw_input["proven_input_backend"] = self._proven_input_backend
        device_identity = self._device_identity_from_raw_input(raw_input)
        source_matches, source_warning = self._match_expected_learn_source(
            raw_input,
            device_identity,
        )

        event = InputEvent(
            timestamp=time.time(),
            keycode=keycode,
            pin=pin,
            control_key=control_key,
            player=player,
            control_type=control_type,
            source_id=self.board_type,
            input_mode=detect_input_mode(keycode),
            device_id=int(raw_input.get("device_id") or 1),
            raw_input=raw_input,
            device_identity=device_identity,
            expected_source=self._expected_learn_source,
            source_matches_cabinet=source_matches,
            source_warning=source_warning,
        )
        self._last_event_time = event.timestamp
        self._emit_event(event)
        return event

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _peek_pygame_event_types(self) -> List[str]:
        if pygame is None:
            return []
        event_names = [
            "JOYAXISMOTION",
            "JOYBALLMOTION",
            "JOYBUTTONDOWN",
            "JOYBUTTONUP",
            "JOYHATMOTION",
            "JOYDEVICEADDED",
            "JOYDEVICEREMOVED",
        ]
        def _peek() -> List[str]:
            seen: List[str] = []
            for event_name in event_names:
                event_type = getattr(pygame, event_name, None)
                if event_type is None:
                    continue
                try:
                    if pygame.event.peek(event_type):
                        seen.append(event_name)
                except Exception:
                    logger.debug("Could not peek pygame event type %s", event_name, exc_info=True)
            return seen

        return run_on_sdl_thread(_peek)

    def _sample_pygame_listener_frame(
        self,
    ) -> Tuple[List[str], List[Dict[str, Any]]]:
        """Return one owner-thread SDL frame containing primitives only."""

        if pygame is None:
            return [], []

        def _sample() -> Tuple[List[str], List[Dict[str, Any]]]:
            pygame.event.pump()
            event_types = self._peek_pygame_event_types()
            frames: List[Dict[str, Any]] = []
            for index in range(pygame.joystick.get_count()):
                joystick = None
                try:
                    joystick = pygame.joystick.Joystick(index)
                    if not joystick.get_init():
                        joystick.init()
                    instance_id = (
                        joystick.get_instance_id()
                        if hasattr(joystick, "get_instance_id")
                        else index
                    )
                    if type(instance_id) is not int or instance_id < 0:
                        instance_id = index
                    guid = (
                        str(joystick.get_guid())
                        if hasattr(joystick, "get_guid")
                        else ""
                    )
                    frames.append(
                        {
                            "index": index,
                            "instance_id": instance_id,
                            "guid": guid,
                            "name": str(joystick.get_name()),
                            "buttons": [
                                bool(joystick.get_button(i))
                                for i in range(joystick.get_numbuttons())
                            ],
                            "axes": [
                                round(float(joystick.get_axis(i)), 3)
                                for i in range(joystick.get_numaxes())
                            ],
                            "hats": [
                                tuple(joystick.get_hat(i))
                                for i in range(joystick.get_numhats())
                            ],
                        }
                    )
                except Exception as exc:
                    logger.debug(
                        "Could not sample pygame joystick %s: %s",
                        index,
                        exc,
                    )
                finally:
                    # Release the wrapper reference on the SDL owner thread.
                    joystick = None
            return event_types, frames

        return run_on_sdl_thread(_sample)

    def _ensure_pygame_joystick_runtime(self) -> None:
        if pygame is None:
            return
        def _ensure() -> None:
            if not pygame.get_init():
                pygame.init()
            if not pygame.joystick.get_init():
                pygame.joystick.init()

        run_on_sdl_thread(_ensure)

    def _initialize_gamepad_state_unlocked(
        self,
    ) -> Tuple[List[Any], Dict[int, List[bool]], Dict[int, List[float]], Dict[int, List[Tuple[int, int]]]]:
        if pygame is None:
            return [], {}, {}, {}

        self._ensure_pygame_joystick_runtime()
        self._last_joystick_snapshot = _pygame_joystick_snapshot()
        self._last_button_states_sample = {}
        self._last_axis_states_sample = {}
        self._last_hat_states_sample = {}

        joystick_ids: List[Any] = []
        prev_buttons: Dict[int, List[bool]] = {}
        prev_axes: Dict[int, List[float]] = {}
        prev_hats: Dict[int, List[Tuple[int, int]]] = {}

        _, frames = self._sample_pygame_listener_frame()
        for frame in frames:
            index = int(frame["index"])
            instance_id = int(frame["instance_id"])
            buttons = list(frame["buttons"])
            axes = list(frame["axes"])
            hats = list(frame["hats"])
            joystick_ids.append(instance_id)
            prev_buttons[instance_id] = buttons
            prev_axes[instance_id] = axes
            prev_hats[instance_id] = hats
            self._last_button_states_sample[index] = buttons
            self._last_axis_states_sample[index] = axes
            self._last_hat_states_sample[index] = hats
            logger.info(
                "[InputDetector] Initialized joystick %d: %s",
                index,
                frame.get("name"),
            )

        return joystick_ids, prev_buttons, prev_axes, prev_hats

    def _initialize_gamepad_state(
        self,
    ) -> Tuple[List[Any], Dict[int, List[bool]], Dict[int, List[float]], Dict[int, List[Tuple[int, int]]]]:
        return run_on_sdl_thread(self._initialize_gamepad_state_unlocked)

    def _is_dead_pygame_joystick_error(self, exc: Exception) -> bool:
        return _DEAD_PYGAME_JOYSTICK_FRAGMENT in str(exc).lower()

    def _recover_pygame_joysticks_after_error(
        self,
        exc: Exception,
    ) -> Optional[Tuple[List[Any], Dict[int, List[bool]], Dict[int, List[float]], Dict[int, List[Tuple[int, int]]]]]:
        if not self._is_dead_pygame_joystick_error(exc):
            return None

        logger.warning(
            "[InputDetector] Pygame joystick handle was invalidated; reinitializing listener handles: %s",
            exc,
        )
        try:
            recovered = self._initialize_gamepad_state()
        except Exception as reinit_exc:
            self._capture_loop_error = f"pygame gamepad reinitialize failed: {reinit_exc}"
            self._last_exception = str(reinit_exc)
            logger.exception("[InputDetector] Failed to recover pygame joystick handles")
            return None

        if not recovered[0]:
            self._capture_loop_error = "pygame gamepad reinitialize found no usable joysticks"
            logger.warning("[InputDetector] Pygame reinitialized but found no usable joystick handles")
            return None

        # The UI surfaces capture_loop_error; clear it only after fresh handles exist.
        self._capture_loop_error = None
        logger.info("[InputDetector] Gamepad listener recovered after pygame joystick reset")
        return recovered

    def _record_joystick_state_sample(
        self,
        js_idx: int,
        buttons: List[bool],
        axes: List[float],
        hats: List[Tuple[int, int]],
    ) -> None:
        changed: Dict[str, Any] = {}
        previous_buttons = self._last_button_states_sample.get(js_idx)
        previous_axes = self._last_axis_states_sample.get(js_idx)
        previous_hats = self._last_hat_states_sample.get(js_idx)

        if previous_buttons is not None and buttons != previous_buttons:
            changed["buttons"] = {
                "previous": previous_buttons,
                "current": buttons,
            }
        if previous_axes is not None and axes != previous_axes:
            changed["axes"] = {
                "previous": previous_axes,
                "current": axes,
            }
        if previous_hats is not None and hats != previous_hats:
            changed["hats"] = {
                "previous": previous_hats,
                "current": hats,
            }

        self._last_button_states_sample[js_idx] = buttons
        self._last_axis_states_sample[js_idx] = axes
        self._last_hat_states_sample[js_idx] = hats
        if changed:
            self._last_state_change_seen = {
                "timestamp": time.time(),
                "joystick_index": js_idx,
                "changed": changed,
            }

    def current_active_input_codes(self) -> List[str]:
        """Return non-neutral controls currently held across every input backend."""
        codes: List[str] = []

        for js_idx, buttons in sorted(self._last_button_states_sample.items()):
            for button_index, pressed in enumerate(buttons):
                if pressed:
                    codes.append(f"BTN_{button_index}_JS{js_idx}")

        for js_idx, axes in sorted(self._last_axis_states_sample.items()):
            for axis_index, value in enumerate(axes):
                if axis_index >= 4:
                    # Pygame trigger rest values differ by driver; XInput gives
                    # a reliable 0-255 trigger state, so held proof uses that.
                    continue
                if abs(value) > 0.5:
                    direction = "+" if value > 0 else "-"
                    codes.append(f"AXIS_{axis_index}{direction}_JS{js_idx}")

        for js_idx, hats in sorted(self._last_hat_states_sample.items()):
            for hat in hats:
                x_value, y_value = hat
                if y_value == 1:
                    codes.append(f"DPAD_UP_JS{js_idx}")
                elif y_value == -1:
                    codes.append(f"DPAD_DOWN_JS{js_idx}")
                elif x_value == -1:
                    codes.append(f"DPAD_LEFT_JS{js_idx}")
                elif x_value == 1:
                    codes.append(f"DPAD_RIGHT_JS{js_idx}")

        for index, button_mask in sorted(self._xinput_last_button_bitmasks.items()):
            for bit, label in _XINPUT_BUTTONS.items():
                if int(button_mask or 0) & bit:
                    codes.append(f"XINPUT_{index}_{label}")

        for index, values in sorted(self._xinput_last_trigger_values.items()):
            if int(values.get("left") or 0) >= _XINPUT_TRIGGER_THRESHOLD:
                codes.append(f"XINPUT_{index}_LEFT_TRIGGER")
            if int(values.get("right") or 0) >= _XINPUT_TRIGGER_THRESHOLD:
                codes.append(f"XINPUT_{index}_RIGHT_TRIGGER")

        for index, values in sorted(self._xinput_last_thumb_values.items()):
            lx = int(values.get("lx") or 0)
            ly = int(values.get("ly") or 0)
            rx = int(values.get("rx") or 0)
            ry = int(values.get("ry") or 0)
            if lx >= _XINPUT_THUMB_THRESHOLD:
                codes.append(f"XINPUT_{index}_LEFT_STICK_RIGHT")
            elif lx <= -_XINPUT_THUMB_THRESHOLD:
                codes.append(f"XINPUT_{index}_LEFT_STICK_LEFT")
            if ly >= _XINPUT_THUMB_THRESHOLD:
                codes.append(f"XINPUT_{index}_LEFT_STICK_UP")
            elif ly <= -_XINPUT_THUMB_THRESHOLD:
                codes.append(f"XINPUT_{index}_LEFT_STICK_DOWN")
            if rx >= _XINPUT_THUMB_THRESHOLD:
                codes.append(f"XINPUT_{index}_RIGHT_STICK_RIGHT")
            elif rx <= -_XINPUT_THUMB_THRESHOLD:
                codes.append(f"XINPUT_{index}_RIGHT_STICK_LEFT")
            if ry >= _XINPUT_THUMB_THRESHOLD:
                codes.append(f"XINPUT_{index}_RIGHT_STICK_UP")
            elif ry <= -_XINPUT_THUMB_THRESHOLD:
                codes.append(f"XINPUT_{index}_RIGHT_STICK_DOWN")

        for device in self._winmm_last_devices:
            if not device.get("connected"):
                continue
            index = int(device.get("index") or 0)
            button_mask = int(device.get("buttons_bitmask") or 0)
            for button_index in range(32):
                if button_mask & (1 << button_index):
                    codes.append(f"WINMM_{index}_BTN_{button_index}")
            pov_direction = self._winmm_pov_direction(device.get("pov"))
            if pov_direction:
                codes.append(f"WINMM_{index}_POV_{pov_direction}")
            ranges = device.get("axis_ranges") or {}
            axes = device.get("axes") or {}
            axis_names = ("x", "y", "z", "r", "u", "v")
            try:
                active_axis_count = max(0, min(int(device.get("num_axes") or 0), len(axis_names)))
            except Exception:
                active_axis_count = 0
            for axis_name in axis_names[:active_axis_count]:
                zone = self._winmm_axis_zone(axis_name, axes.get(axis_name), ranges)
                if zone != "neutral":
                    codes.append(f"WINMM_{index}_{axis_name.upper()}_{zone.upper()}")

        # Keep ordering stable while dropping duplicates across overlapping APIs.
        return list(dict.fromkeys(codes))

    def emit_current_active_inputs(self) -> List[str]:
        """Emit held controls so proof cannot miss a press held before baseline."""
        emitted: List[str] = []
        for display_code in self.current_active_input_codes():
            try:
                self.on_input_detected(display_code)
                emitted.append(display_code)
            except Exception:
                logger.exception("Failed to process held input candidate %s", display_code)
        return emitted

    def _record_xinput_slot_state(self, slot: Dict[str, Any]) -> None:
        if not slot.get("connected"):
            return
        index = int(slot["index"])
        self._xinput_last_packet_numbers[index] = int(slot.get("packet_number") or 0)
        self._xinput_last_button_bitmasks[index] = int(slot.get("button_bitmask") or 0)
        self._xinput_last_trigger_values[index] = {
            "left": int(slot.get("left_trigger") or 0),
            "right": int(slot.get("right_trigger") or 0),
        }
        self._xinput_last_thumb_values[index] = {
            "lx": int(slot.get("thumb_lx") or 0),
            "ly": int(slot.get("thumb_ly") or 0),
            "rx": int(slot.get("thumb_rx") or 0),
            "ry": int(slot.get("thumb_ry") or 0),
        }

    def _xinput_state_signature(self, slot: Dict[str, Any]) -> Tuple[int, int, int, int, int, int, int, int]:
        return (
            int(slot.get("packet_number") or 0),
            int(slot.get("button_bitmask") or 0),
            int(slot.get("left_trigger") or 0),
            int(slot.get("right_trigger") or 0),
            int(slot.get("thumb_lx") or 0),
            int(slot.get("thumb_ly") or 0),
            int(slot.get("thumb_rx") or 0),
            int(slot.get("thumb_ry") or 0),
        )

    def _xinput_codes_from_change(
        self,
        index: int,
        previous: Optional[Dict[str, Any]],
        current: Dict[str, Any],
    ) -> List[str]:
        codes: List[str] = []
        previous_mask = int(previous.get("button_bitmask") or 0) if previous else 0
        current_mask = int(current.get("button_bitmask") or 0)
        pressed_mask = current_mask & ~previous_mask
        for bit, label in _XINPUT_BUTTONS.items():
            if pressed_mask & bit:
                codes.append(f"XINPUT_{index}_{label}")

        previous_left = int(previous.get("left_trigger") or 0) if previous else 0
        previous_right = int(previous.get("right_trigger") or 0) if previous else 0
        current_left = int(current.get("left_trigger") or 0)
        current_right = int(current.get("right_trigger") or 0)
        if current_left >= _XINPUT_TRIGGER_THRESHOLD and previous_left < _XINPUT_TRIGGER_THRESHOLD:
            codes.append(f"XINPUT_{index}_LEFT_TRIGGER")
        if current_right >= _XINPUT_TRIGGER_THRESHOLD and previous_right < _XINPUT_TRIGGER_THRESHOLD:
            codes.append(f"XINPUT_{index}_RIGHT_TRIGGER")

        thumb_axes = (
            ("thumb_lx", "LEFT_STICK_RIGHT", "LEFT_STICK_LEFT"),
            ("thumb_ly", "LEFT_STICK_UP", "LEFT_STICK_DOWN"),
            ("thumb_rx", "RIGHT_STICK_RIGHT", "RIGHT_STICK_LEFT"),
            ("thumb_ry", "RIGHT_STICK_UP", "RIGHT_STICK_DOWN"),
        )
        for field, positive_label, negative_label in thumb_axes:
            previous_value = int(previous.get(field) or 0) if previous else 0
            current_value = int(current.get(field) or 0)
            if current_value >= _XINPUT_THUMB_THRESHOLD and previous_value < _XINPUT_THUMB_THRESHOLD:
                codes.append(f"XINPUT_{index}_{positive_label}")
            if current_value <= -_XINPUT_THUMB_THRESHOLD and previous_value > -_XINPUT_THUMB_THRESHOLD:
                codes.append(f"XINPUT_{index}_{negative_label}")
        return codes

    def _winmm_state_signature(self, device: Dict[str, Any]) -> Tuple[Any, ...]:
        axes = device.get("axes") or {}
        pov = device.get("pov")
        return (
            int(device.get("buttons_bitmask") or 0),
            int(pov if pov is not None else _WINMM_JOY_POVCENTERED),
            int(axes.get("x") or 0),
            int(axes.get("y") or 0),
            int(axes.get("z") or 0),
            int(axes.get("r") or 0),
            int(axes.get("u") or 0),
            int(axes.get("v") or 0),
        )

    def _winmm_axis_zone(
        self,
        axis_name: str,
        value: Any,
        ranges: Dict[str, Any],
    ) -> str:
        try:
            minimum, maximum = ranges.get(axis_name) or [0, 65535]
            minimum = int(minimum)
            maximum = int(maximum)
            current = int(value)
        except Exception:
            return "neutral"
        span = max(maximum - minimum, 1)
        low_cutoff = minimum + int(span * _WINMM_AXIS_THRESHOLD_RATIO)
        high_cutoff = maximum - int(span * _WINMM_AXIS_THRESHOLD_RATIO)
        if current <= low_cutoff:
            return "negative"
        if current >= high_cutoff:
            return "positive"
        return "neutral"

    def _winmm_pov_direction(self, pov: Any) -> Optional[str]:
        try:
            value = int(pov)
        except Exception:
            return None
        if value == _WINMM_JOY_POVCENTERED:
            return None
        if value >= 31500 or value < 4500:
            return "UP"
        if 4500 <= value < 13500:
            return "RIGHT"
        if 13500 <= value < 22500:
            return "DOWN"
        if 22500 <= value < 31500:
            return "LEFT"
        return None

    def _winmm_codes_from_change(
        self,
        index: int,
        previous: Optional[Dict[str, Any]],
        current: Dict[str, Any],
    ) -> List[str]:
        codes: List[str] = []
        previous_buttons = int(previous.get("buttons_bitmask") or 0) if previous else 0
        current_buttons = int(current.get("buttons_bitmask") or 0)
        pressed_mask = current_buttons & ~previous_buttons
        for button_index in range(32):
            if pressed_mask & (1 << button_index):
                codes.append(f"WINMM_{index}_BTN_{button_index}")

        current_pov = self._winmm_pov_direction(current.get("pov"))
        previous_pov = self._winmm_pov_direction(previous.get("pov")) if previous else None
        if current_pov and current_pov != previous_pov:
            codes.append(f"WINMM_{index}_POV_{current_pov}")

        ranges = current.get("axis_ranges") or {}
        current_axes = current.get("axes") or {}
        previous_axes = previous.get("axes") if previous else {}
        for axis_name in ("x", "y", "z", "r", "u", "v"):
            zone = self._winmm_axis_zone(axis_name, current_axes.get(axis_name), ranges)
            previous_zone = self._winmm_axis_zone(axis_name, previous_axes.get(axis_name), ranges)
            if zone != "neutral" and zone != previous_zone:
                codes.append(f"WINMM_{index}_{axis_name.upper()}_{zone.upper()}")
        return codes

    def _winmm_listener_loop(self) -> None:
        """Background thread that polls Windows' native joystick API."""
        if _WINMM_DLL is None:
            return

        previous_devices: Dict[int, Dict[str, Any]] = {}
        for device in _winmm_snapshot().get("winmm_devices", []):
            if device.get("connected"):
                previous_devices[int(device["index"])] = device
        self._winmm_last_devices = list(previous_devices.values())

        while not self._winmm_stop_event.is_set():
            try:
                self._winmm_poll_iterations += 1
                devices = [
                    device for device in _winmm_snapshot().get("winmm_devices", [])
                    if device.get("connected")
                ]
                self._winmm_last_devices = devices
                for device in devices:
                    index = int(device["index"])
                    previous = previous_devices.get(index)
                    if previous is not None and self._winmm_state_signature(device) != self._winmm_state_signature(previous):
                        self._winmm_last_state_change_seen = {
                            "timestamp": time.time(),
                            "index": index,
                            "name": device.get("name"),
                            "previous": {
                                "buttons_bitmask": previous.get("buttons_bitmask"),
                                "pov": previous.get("pov"),
                                "axes": previous.get("axes"),
                            },
                            "current": {
                                "buttons_bitmask": device.get("buttons_bitmask"),
                                "pov": device.get("pov"),
                                "axes": device.get("axes"),
                            },
                        }
                        for display_code in self._winmm_codes_from_change(index, previous, device):
                            self._handle_gamepad_input(display_code)
                    previous_devices[index] = device
                time.sleep(0.01)
            except Exception as exc:
                self._capture_loop_error = f"WinMM joystick poll failed: {exc}"
                self._last_exception = str(exc)
                logger.debug("Windows WinMM joystick poll error: %s", exc)
                time.sleep(0.1)

    def _raw_input_from_keycode(self, keycode: str) -> Dict[str, Any]:
        """Parse Chuck's display keycode into durable learn-mode evidence."""
        raw: Dict[str, Any] = {
            "keycode": keycode,
            "input_mode": detect_input_mode(keycode),
        }

        xinput_match = re.match(r"^XINPUT_(\d+)_(.+)$", keycode, re.IGNORECASE)
        if xinput_match:
            xinput_index = int(xinput_match.group(1))
            label = xinput_match.group(2).upper()
            raw.update({
                "type": "xinput",
                "backend": "xinput",
                "xinput_index": xinput_index,
                "joystick_index": xinput_index,
                "device_id": xinput_index + 1,
                "xinput_control": label,
            })
            if label in _XINPUT_BUTTON_BITS:
                raw.update({
                    "button": label,
                    "xinput_button_bit": _XINPUT_BUTTON_BITS[label],
                })
            elif "TRIGGER" in label:
                raw.update({
                    "axis": label,
                    "axis_direction": "positive",
                })
            elif "STICK" in label:
                raw.update({
                    "axis": label,
                    "axis_direction": (
                        "negative"
                        if label.endswith(("LEFT", "DOWN"))
                        else "positive"
                    ),
                })
            return raw

        winmm_button_match = re.match(r"^WINMM_(\d+)_BTN_(\d+)$", keycode, re.IGNORECASE)
        if winmm_button_match:
            joystick_index = int(winmm_button_match.group(1))
            raw.update({
                "type": "button",
                "backend": "winmm",
                "button": int(winmm_button_match.group(2)),
                "joystick_index": joystick_index,
                "winmm_device_index": joystick_index,
                "device_id": joystick_index + 1,
            })
            return raw

        winmm_pov_match = re.match(r"^WINMM_(\d+)_POV_(UP|DOWN|LEFT|RIGHT)$", keycode, re.IGNORECASE)
        if winmm_pov_match:
            joystick_index = int(winmm_pov_match.group(1))
            raw.update({
                "type": "dpad",
                "backend": "winmm",
                "dpad": winmm_pov_match.group(2).lower(),
                "joystick_index": joystick_index,
                "winmm_device_index": joystick_index,
                "device_id": joystick_index + 1,
            })
            return raw

        winmm_axis_match = re.match(r"^WINMM_(\d+)_(X|Y|Z|R|U|V)_(NEGATIVE|POSITIVE)$", keycode, re.IGNORECASE)
        if winmm_axis_match:
            joystick_index = int(winmm_axis_match.group(1))
            axis_name = winmm_axis_match.group(2).lower()
            raw.update({
                "type": "axis",
                "backend": "winmm",
                "axis": {"x": 0, "y": 1, "z": 2, "r": 3, "u": 4, "v": 5}[axis_name],
                "axis_name": axis_name,
                "axis_direction": (
                    "negative"
                    if winmm_axis_match.group(3).lower() == "negative"
                    else "positive"
                ),
                "joystick_index": joystick_index,
                "winmm_device_index": joystick_index,
                "device_id": joystick_index + 1,
            })
            return raw

        button_match = re.match(r"^BTN_(\d+)_JS(\d+)$", keycode, re.IGNORECASE)
        if button_match:
            joystick_index = int(button_match.group(2))
            raw.update({
                "type": "button",
                "backend": "pygame",
                "button": int(button_match.group(1)),
                "joystick_index": joystick_index,
                "device_id": joystick_index + 1,
            })
            return raw

        axis_match = re.match(r"^AXIS_(\d+)([+-])_JS(\d+)$", keycode, re.IGNORECASE)
        if axis_match:
            joystick_index = int(axis_match.group(3))
            direction = "positive" if axis_match.group(2) == "+" else "negative"
            raw.update({
                "type": "axis",
                "backend": "pygame",
                "axis": int(axis_match.group(1)),
                "axis_direction": direction,
                "joystick_index": joystick_index,
                "device_id": joystick_index + 1,
            })
            return raw

        trigger_match = re.match(r"^TRIGGER_(\d+)_JS(\d+)$", keycode, re.IGNORECASE)
        if trigger_match:
            joystick_index = int(trigger_match.group(2))
            trigger = int(trigger_match.group(1))
            raw.update({
                "type": "axis",
                "backend": "pygame",
                "axis": trigger + 4,
                "trigger": trigger,
                "axis_direction": "positive",
                "joystick_index": joystick_index,
                "device_id": joystick_index + 1,
            })
            return raw

        dpad_match = re.match(r"^DPAD_(UP|DOWN|LEFT|RIGHT)_JS(\d+)$", keycode, re.IGNORECASE)
        if dpad_match:
            joystick_index = int(dpad_match.group(2))
            raw.update({
                "type": "dpad",
                "backend": "pygame",
                "dpad": dpad_match.group(1).lower(),
                "joystick_index": joystick_index,
                "device_id": joystick_index + 1,
            })
            return raw

        raw.update({
            "type": "keyboard",
            "backend": "keyboard",
            "device_id": 1,
        })
        return raw

    def _device_identity_from_raw_input(self, raw_input: Dict[str, Any]) -> Dict[str, Any]:
        input_mode = raw_input.get("input_mode") or "unknown"
        identity: Dict[str, Any] = {
            "input_mode": input_mode,
            "device_id": raw_input.get("device_id") or 1,
        }

        joystick_index = raw_input.get("joystick_index")
        if joystick_index is None:
            return identity

        identity["joystick_index"] = joystick_index
        if raw_input.get("backend") == "winmm":
            try:
                device = _read_winmm_device(int(joystick_index))
                if device.get("connected"):
                    identity.update({
                        "name": device.get("name"),
                        "product": device.get("name"),
                        "manufacturer_id": device.get("manufacturer_id"),
                        "product_id": device.get("product_id"),
                        "interface": "winmm",
                        "winmm": True,
                    })
            except Exception:
                logger.debug("Could not resolve WinMM identity for device %s", joystick_index, exc_info=True)
        if pygame is not None:
            try:
                def _pygame_name() -> str | None:
                    if not pygame.joystick.get_init():
                        pygame.joystick.init()
                    if int(joystick_index) < pygame.joystick.get_count():
                        joystick = pygame.joystick.Joystick(int(joystick_index))
                        if not joystick.get_init():
                            joystick.init()
                        return str(joystick.get_name())
                    return None

                joystick_name = run_on_sdl_thread(_pygame_name)
                if joystick_name:
                    identity["name"] = joystick_name
            except Exception:
                logger.debug("Could not resolve joystick identity for JS%s", joystick_index, exc_info=True)

        try:
            from ..device_scanner import scan_devices

            for device in scan_devices():
                if device.get("interface") != "xinput":
                    continue
                if device.get("joystick_index") != joystick_index:
                    continue
                identity.update({
                    "device_id": device.get("device_id") or identity.get("device_id"),
                    "name": device.get("product") or identity.get("name"),
                    "product": device.get("product"),
                    "manufacturer": device.get("manufacturer"),
                    "vid": device.get("vid"),
                    "pid": device.get("pid"),
                    "vid_pid": _normalize_vid_pid(device.get("vid"), device.get("pid")),
                    "interface": device.get("interface"),
                    "xinput": bool(device.get("xinput")),
                })
                break
        except Exception:
            logger.debug("Could not enrich joystick identity from device scanner", exc_info=True)

        return identity

    def _match_expected_learn_source(
        self,
        raw_input: Dict[str, Any],
        device_identity: Dict[str, Any],
    ) -> Tuple[Optional[bool], Optional[str]]:
        expected = self._expected_learn_source or {}
        if not expected:
            return None, None

        expected_name = expected.get("logical_name") or expected.get("name") or "cabinet encoder"
        proven = self._proven_input_backend or {}
        if proven.get("status") == "accepted":
            raw_backend = raw_input.get("backend") or raw_input.get("input_mode")
            proven_backend = proven.get("backend")
            if proven_backend and raw_backend and str(raw_backend) != str(proven_backend):
                return False, (
                    f"Captured input came from {raw_backend}, but accepted proof "
                    f"requires {proven_backend}."
                )
            raw_backend_id = (
                raw_input.get("winmm_device_index")
                if raw_backend == "winmm"
                else raw_input.get("xinput_index", raw_input.get("joystick_index"))
            )
            proven_backend_id = proven.get("backend_id")
            if proven_backend_id is not None and raw_backend_id is not None:
                if str(raw_backend_id) != str(proven_backend_id):
                    return False, (
                        f"Captured input came from {raw_backend} device {raw_backend_id}, "
                        f"but accepted proof requires device {proven_backend_id}."
                    )

        authority_status = expected.get("authority_status")
        cabinet_authoritative = str(expected.get("cabinet_authoritative") or "").lower()
        if authority_status and authority_status != "cabinet_authoritative":
            return False, f"Expected source {expected_name} is not cabinet-authoritative."
        if cabinet_authoritative and cabinet_authoritative not in {
            "automatic",
            "automatic_when_topology_matches",
            "true",
        }:
            return False, f"Expected source {expected_name} is not cabinet-authoritative."

        expected_key = _normalize_vid_pid(
            expected.get("logical_vid") or expected.get("vid"),
            expected.get("logical_pid") or expected.get("pid"),
        )
        actual_key = _normalize_vid_pid(device_identity.get("vid"), device_identity.get("pid"))
        joystick_index = raw_input.get("joystick_index")
        expected_indices = _expected_joystick_indices(expected)

        if joystick_index is not None and expected_indices:
            if int(joystick_index) not in expected_indices:
                return False, _source_warning(device_identity, expected_name)
            if actual_key and expected_key and actual_key != expected_key:
                return False, _source_warning(device_identity, expected_name)
            return True, None

        if actual_key and expected_key:
            if actual_key == expected_key:
                return True, None
            return False, _source_warning(device_identity, expected_name)

        if raw_input.get("input_mode") == "keyboard" and _expected_source_requires_gamepad(expected):
            return False, _source_warning(device_identity, expected_name)

        return None, None

    def _xinput_listener_loop(self) -> None:
        """Background thread that polls Windows-native XInput state."""
        if _XINPUT_GET_STATE is None:
            return

        previous_slots: Dict[int, Dict[str, Any]] = {}
        for index in range(4):
            slot = _read_xinput_slot(index)
            if slot.get("connected"):
                self._record_xinput_slot_state(slot)
                previous_slots[index] = slot

        while not self._xinput_stop_event.is_set():
            try:
                self._xinput_poll_iterations += 1
                for index in range(4):
                    slot = _read_xinput_slot(index)
                    if not slot.get("connected"):
                        previous_slots.pop(index, None)
                        continue

                    self._record_xinput_slot_state(slot)
                    previous = previous_slots.get(index)
                    if previous is not None and self._xinput_state_signature(slot) != self._xinput_state_signature(previous):
                        self._xinput_last_state_change_seen = {
                            "timestamp": time.time(),
                            "index": index,
                            "previous": {
                                "packet_number": previous.get("packet_number"),
                                "button_bitmask": previous.get("button_bitmask"),
                                "left_trigger": previous.get("left_trigger"),
                                "right_trigger": previous.get("right_trigger"),
                                "thumb_lx": previous.get("thumb_lx"),
                                "thumb_ly": previous.get("thumb_ly"),
                                "thumb_rx": previous.get("thumb_rx"),
                                "thumb_ry": previous.get("thumb_ry"),
                            },
                            "current": {
                                "packet_number": slot.get("packet_number"),
                                "button_bitmask": slot.get("button_bitmask"),
                                "left_trigger": slot.get("left_trigger"),
                                "right_trigger": slot.get("right_trigger"),
                                "thumb_lx": slot.get("thumb_lx"),
                                "thumb_ly": slot.get("thumb_ly"),
                                "thumb_rx": slot.get("thumb_rx"),
                                "thumb_ry": slot.get("thumb_ry"),
                            },
                        }
                        for display_code in self._xinput_codes_from_change(index, previous, slot):
                            self._handle_gamepad_input(display_code)
                    previous_slots[index] = slot
                time.sleep(0.01)
            except Exception as exc:
                self._capture_loop_error = str(exc)
                self._last_exception = str(exc)
                logger.debug("Windows XInput poll error: %s", exc)
                time.sleep(0.1)

    def _gamepad_listener_loop(self) -> None:
        """Background thread that polls gamepad/XInput events using pygame."""
        if pygame is None:
            return
        
        logger.info("[InputDetector] Gamepad listener thread started (pygame)")
        
        # Track previous button/axis/hat states to detect changes.
        try:
            joystick_ids, prev_buttons, prev_axes, prev_hats = self._initialize_gamepad_state()
        except Exception as exc:
            self._capture_loop_error = f"pygame gamepad initialization failed: {exc}"
            self._last_exception = str(exc)
            logger.exception("[InputDetector] Gamepad initialization failed")
            joystick_ids, prev_buttons, prev_axes, prev_hats = [], {}, {}, {}
        AXIS_THRESHOLD = 0.5  # Threshold for axis to count as pressed
        
        # Signal that initialization is complete - fixes "first input lost" bug
        if hasattr(self, '_gamepad_ready_event') and self._gamepad_ready_event:
            self._gamepad_ready_event.set()
            logger.info("[InputDetector] Gamepad initialization complete - ready to capture inputs")
        
        while not self._gamepad_stop_event.is_set():
            try:
                event_types, joystick_frames = self._sample_pygame_listener_frame()
                self._poll_iterations += 1
                self._last_poll_time = time.time()
                if event_types:
                    self._last_pygame_event_types = event_types
                
                active_instance_ids: Set[int] = set()
                for frame in joystick_frames:
                    js_idx = int(frame["index"])
                    instance_id = int(frame["instance_id"])
                    buttons_sample = list(frame["buttons"])
                    axes_sample = list(frame["axes"])
                    hats_sample = list(frame["hats"])
                    active_instance_ids.add(instance_id)
                    self._last_polled_joystick_index = js_idx
                    self._record_joystick_state_sample(
                        js_idx,
                        buttons_sample,
                        axes_sample,
                        hats_sample,
                    )

                    if (
                        instance_id not in prev_buttons
                        or len(prev_buttons[instance_id]) != len(buttons_sample)
                        or len(prev_axes[instance_id]) != len(axes_sample)
                        or len(prev_hats[instance_id]) != len(hats_sample)
                    ):
                        # A newly attached or reshaped endpoint is baselined for
                        # one frame so hotplug never fabricates a button press.
                        prev_buttons[instance_id] = list(buttons_sample)
                        prev_axes[instance_id] = list(axes_sample)
                        prev_hats[instance_id] = list(hats_sample)
                        continue

                    # Check buttons
                    for btn_idx, pressed in enumerate(buttons_sample):
                        was_pressed = prev_buttons[instance_id][btn_idx]
                        
                        if pressed and not was_pressed:
                            # Button just pressed
                            display_code = f"BTN_{btn_idx}_JS{js_idx}"
                            logger.debug("[InputDetector] Gamepad button: %s", display_code)
                            self._handle_gamepad_input(display_code)
                        
                        prev_buttons[instance_id][btn_idx] = pressed
                    
                    # Check axes (for joystick directions)
                    # Note: Xbox triggers (axes 4 & 5) rest at -1.0, so we detect CHANGES
                    for axis_idx, value in enumerate(axes_sample):
                        prev_value = prev_axes[instance_id][axis_idx]
                        
                        # Skip if this axis hasn't changed significantly
                        axis_delta = abs(value - prev_value)
                        if axis_delta < 0.3:
                            prev_axes[instance_id][axis_idx] = value
                            continue
                        
                        # Detect meaningful axis movement (joystick pushed to a direction)
                        # For regular axes (0-3): detect movement from center
                        # For triggers (4-5): detect movement from rest position (-1.0)
                        is_trigger = axis_idx >= 4
                        
                        if is_trigger:
                            # Triggers: rest at -1.0, pressed moves toward +1.0
                            if value > -0.5 and prev_value <= -0.5:
                                display_code = f"TRIGGER_{axis_idx - 4}_JS{js_idx}"
                                logger.debug("[InputDetector] Gamepad trigger: %s", display_code)
                                self._handle_gamepad_input(display_code)
                        else:
                            # Joystick axes: detect significant movement from center
                            if abs(value) > AXIS_THRESHOLD and abs(prev_value) <= AXIS_THRESHOLD:
                                direction = "+" if value > 0 else "-"
                                display_code = f"AXIS_{axis_idx}{direction}_JS{js_idx}"
                                logger.debug("[InputDetector] Gamepad axis: %s", display_code)
                                self._handle_gamepad_input(display_code)
                        
                        prev_axes[instance_id][axis_idx] = value
                    
                    # Check HATs (D-pad) - critical for arcade encoder D-pads!
                    for hat_idx, hat in enumerate(hats_sample):
                        prev_hat = (
                            prev_hats[instance_id][hat_idx]
                            if hat_idx < len(prev_hats[instance_id])
                            else (0, 0)
                        )
                        
                        if hat != prev_hat:
                            # Hat state changed - decode direction
                            x, y = hat
                            display_code = None
                            
                            if y == 1:
                                display_code = f"DPAD_UP_JS{js_idx}"
                            elif y == -1:
                                display_code = f"DPAD_DOWN_JS{js_idx}"
                            elif x == -1:
                                display_code = f"DPAD_LEFT_JS{js_idx}"
                            elif x == 1:
                                display_code = f"DPAD_RIGHT_JS{js_idx}"
                            # Note: (0, 0) means released - we don't emit that
                            
                            if display_code:
                                logger.debug("[InputDetector] Gamepad HAT/D-pad: %s", display_code)
                                self._handle_gamepad_input(display_code)
                            
                            # Update state
                            if hat_idx < len(prev_hats[instance_id]):
                                prev_hats[instance_id][hat_idx] = hat

                for removed_instance_id in set(prev_buttons) - active_instance_ids:
                    prev_buttons.pop(removed_instance_id, None)
                    prev_axes.pop(removed_instance_id, None)
                    prev_hats.pop(removed_instance_id, None)
                joystick_ids = list(active_instance_ids)
                
                if (
                    self._capture_loop_error
                    and self._capture_loop_error.startswith(_PYGAME_GAMEPAD_ERROR_PREFIX)
                ):
                    logger.info(
                        "[InputDetector] Gamepad poll recovered; clearing capture loop error: %s",
                        self._capture_loop_error,
                    )
                    self._capture_loop_error = None

                time.sleep(0.01)  # 100Hz polling rate
                
            except Exception as e:
                self._capture_loop_error = f"{_PYGAME_GAMEPAD_ERROR_PREFIX}{e}"
                self._last_exception = str(e)
                recovered = self._recover_pygame_joysticks_after_error(e)
                if recovered is not None:
                    joystick_ids, prev_buttons, prev_axes, prev_hats = recovered
                    time.sleep(0.01)
                    continue

                logger.debug("Gamepad poll error: %s", e)
                time.sleep(0.1)
        
        logger.info("[InputDetector] Gamepad listener thread stopped")
    
    def _handle_gamepad_input(self, display_code: str) -> None:
        """Handle a captured gamepad input."""
        self._last_raw_code = display_code
        # In learn mode, emit to raw handlers
        if self._learn_mode:
            logger.debug("[InputDetector] Learn mode captured gamepad: %s", display_code)
            logger.info("Learn mode captured gamepad: %s", display_code)

            # Record mode (this is XInput)
            if self._encoder_state_manager:
                self._encoder_state_manager.record_input("xinput")

            for handler in list(self._raw_handlers):
                try:
                    handler(display_code)
                except Exception:
                    logger.exception("Raw handler raised an exception")

        try:
            self.on_input_detected(display_code)
        except Exception:
            if not self._learn_mode:
                logger.debug("Gamepad input %s not mapped; ignoring.", display_code)
            else:
                logger.exception("Failed to process gamepad event %s", display_code)

    def _emit_event(self, event: InputEvent) -> None:
        for handler in list(self._handlers):
            try:
                handler(event)
            except Exception:  # pragma: no cover - handler failures should not stop detection
                logger.exception("Input handler %r raised an exception", handler)

    def _handle_key_press(self, key: "keyboard.Key | keyboard.KeyCode") -> None:
        logger.debug("[InputDetector] Raw key event: %s", key)
        try:
            display_code, lookup_name = self._normalize_key_event(key)
        except ValueError:
            return
        self._last_raw_code = display_code

        # In learn mode, emit raw key code to all raw handlers
        if self._learn_mode:
            logger.debug("[InputDetector] Learn mode captured: %s", display_code)
            logger.info("Learn mode captured key: %s", display_code)
            
            # Track mode for drift detection
            detected_mode = detect_input_mode(display_code)
            if self._encoder_state_manager:
                drift_info = self._encoder_state_manager.record_input(detected_mode)
                if drift_info.get("needs_recalibration"):
                    logger.warning(
                        "Mode drift detected! Baseline=%s, Current=%s", 
                        drift_info.get("baseline_mode"),
                        drift_info.get("detected_mode")
                    )
            
            for handler in list(self._raw_handlers):
                try:
                    handler(display_code)
                except Exception:
                    logger.exception("Raw handler %r raised an exception", handler)

        try:
            self.on_input_detected(display_code)
        except Exception:
            if not self._learn_mode:
                logger.debug("Key %s (lookup=%s) not mapped; ignoring.", display_code, lookup_name)
            else:
                logger.exception("Failed to process key event %s", display_code)

    def detect_pacto_topology(self) -> list:
        """Return the canonical, container-partitioned XInput topology."""
        return detect_encoder_boards()

    def _load_mapping(self) -> Dict[str, int]:
        mapping_path = _MAPPING_DIR / f"{self.board_type}.json"
        if not mapping_path.exists():
            if self.board_type not in ("auto", "generic", "brook_ufb"):
                logger.warning(
                    "Board mapping for '%s' not found; falling back to generic mapping.",
                    self.board_type,
                )
            else:
                logger.debug("board_type=%s using generic (no dedicated mapping)", self.board_type)
            mapping_path = _MAPPING_DIR / "generic.json"

        try:
            with open(mapping_path, "r", encoding="utf-8") as handle:
                data = json.load(handle) or {}
        except (OSError, json.JSONDecodeError) as exc:
            logger.error("Failed to load board mapping %s: %s", mapping_path, exc)
            data = {}

        normalized = {}
        for key, value in data.items():
            try:
                normalized[self._canonicalize_name(key)] = int(value)
            except (ValueError, TypeError):
                logger.debug("Skipping non-integer mapping entry: %s=%s", key, value)
        logger.info(
            "Loaded %d key mappings for board '%s' from %s",
            len(normalized),
            self.board_type,
            mapping_path,
        )
        return normalized

    def _load_pin_to_control_map(self) -> Dict[int, Tuple[str, str]]:
        """Load reverse pin lookup from the active controls.json mapping file."""
        mapping_path = self.drive_root / "config" / "mappings" / "controls.json"
        if not mapping_path.exists():
            logger.warning("controls.json not found at %s; using fallback pin inference.", mapping_path)
            return {}

        try:
            with open(mapping_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle) or {}
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Failed to load controls.json from %s: %s", mapping_path, exc)
            return {}

        mappings = payload.get("mappings") or {}
        pin_map: Dict[int, Tuple[str, str]] = {}
        for control_key, data in mappings.items():
            if not isinstance(data, dict):
                continue
            try:
                pin = int(data.get("pin"))
            except (TypeError, ValueError):
                continue
            control_type = str(data.get("type") or ("joystick" if "." in str(control_key) and any(
                str(control_key).endswith(suffix) for suffix in (".up", ".down", ".left", ".right")
            ) else "button"))
            pin_map[pin] = (str(control_key), control_type)

        logger.info("Loaded %d reverse pin mappings from %s", len(pin_map), mapping_path)
        return pin_map

    def _normalize_key_event(
        self,
        key: "keyboard.Key | keyboard.KeyCode",
    ) -> Tuple[str, str]:
        """Return display code and lookup name from a pynput key event."""
        raw_name: Optional[str] = None

        if keyboard and isinstance(key, keyboard.KeyCode):
            raw_name = key.char

        if not raw_name:
            try:
                raw_name = key.name  # type: ignore[attr-defined]
            except AttributeError:
                raw_name = str(key)

        if not raw_name:
            raise ValueError("Unable to determine key name")

        cleaned = raw_name.replace("Key.", "").strip().lower()
        canonical_name = self._canonicalize_name(cleaned)
        display_code = f"KEY_{canonical_name.upper().replace(' ', '_')}"
        return display_code, canonical_name

    def _canonicalize_name(self, name: str) -> str:
        name = name.lower()
        name = name.replace(" ", "_")
        if name.startswith("key_"):
            name = name[4:]
        return _KEY_ALIAS_MAP.get(name, name)

    def _canonical_name_from_display(self, keycode: str) -> str:
        token = keycode.upper().replace("KEY_", "")
        token = token.lower()
        return self._canonicalize_name(token)

def resolve_player_with_identity(
    pin: int,
    source_id: str,
    identity_bindings: Optional[Dict[str, int]] = None,
) -> int:
    """Return logical player number, using identity bindings if available.
    
    Args:
        pin: The detected pin number.
        source_id: Board type or device identifier.
        identity_bindings: Optional map of source_id -> player number.
    
    Returns:
        Player number (1-4), using calibrated identity if bound, else pin-based.
    """
    if identity_bindings and source_id in identity_bindings:
        return identity_bindings[source_id]
    # Fallback to existing pin-based inference
    player, _, _ = _infer_control_from_pin(pin)
    return player


def _infer_control_from_pin(pin: int) -> Tuple[int, str, str]:
    """Derive player/control metadata from a mapped pin number."""
    if pin <= 0:
        return 0, "unknown", "unknown"

    player_index = (pin - 1) // 14
    if player_index < 0 or player_index > 3:
        return 0, "unknown", "unknown"

    player = player_index + 1
    slot = ((pin - 1) % 14) + 1

    if slot == 1:
        return player, f"p{player}.up", "joystick"
    if slot == 2:
        return player, f"p{player}.down", "joystick"
    if slot == 3:
        return player, f"p{player}.left", "joystick"
    if slot == 4:
        return player, f"p{player}.right", "joystick"
    if 5 <= slot <= 12:
        button_num = slot - 4
        return player, f"p{player}.button{button_num}", "button"
    if slot == 13:
        return player, f"p{player}.coin", "coin"
    if slot == 14:
        return player, f"p{player}.start", "start"

    return player, "unknown", "unknown"
