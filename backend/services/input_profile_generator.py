"""Auto-configure input profile generator for Console Wizard.

Given a detected input device (arcade stick, gamepad, encoder board),
generates per-emulator INI/config patches that can be applied via
``wizard_config_writer.apply_wizard_config_patch()``.

The generic-patch emulators (RetroArch, PPSSPP, DuckStation, etc.) all use
key=value INI files. Dolphin and Cemu are excluded — they have structured
XML routes with higher safety bars.

Brook UFB VID/PID: 0c12:0ef8 (already in KNOWN_BOARDS).
PactoTech Encoda: 1234:5678 (already in KNOWN_BOARDS).
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Canonical button layout for an 8-button arcade stick with hat switch
# (matches Brook UFB, PactoTech 4000T/2000T in XInput mode)
#
# Button indices follow standard XInput mapping:
#   0=A/South  1=B/East  2=X/West  3=Y/North
#   4=LB       5=RB      6=Back    7=Start
# Hat0 for D-pad directions.
# ---------------------------------------------------------------------------

ARCADE_STICK_CANONICAL = {
    "south": "0",       # A
    "east": "1",        # B
    "west": "2",        # X
    "north": "3",       # Y
    "left_shoulder": "4",   # LB
    "right_shoulder": "5",  # RB
    "select": "6",      # Back
    "start": "7",       # Start
    "dpad_up": "h0up",
    "dpad_down": "h0down",
    "dpad_left": "h0left",
    "dpad_right": "h0right",
    # Analog sticks (if available on the device)
    "left_stick_x_plus": "+0",
    "left_stick_x_minus": "-0",
    "left_stick_y_plus": "+1",
    "left_stick_y_minus": "-1",
}

# ---------------------------------------------------------------------------
# 8BitDo controllers in XInput mode (the mode the live-detected 8BitDo
# Ultimate Wireless reports). In XInput mode an 8BitDo pad enumerates with the
# standard XInput button order, the D-pad on hat0, and two analog sticks, so
# the core face/shoulder/start/select indices match the arcade-stick map. This
# map is kept separate (rather than aliased) so 8BitDo's other modes
# (DirectInput, Switch) -- which reorder the face buttons and move the D-pad
# onto axes/buttons -- can be tuned here later without affecting other devices.
# ---------------------------------------------------------------------------

EIGHTBITDO_CANONICAL = {
    "south": "0",       # A
    "east": "1",        # B
    "west": "2",        # X
    "north": "3",       # Y
    "left_shoulder": "4",   # LB
    "right_shoulder": "5",  # RB
    "select": "6",      # Back / Select
    "start": "7",       # Start
    "dpad_up": "h0up",
    "dpad_down": "h0down",
    "dpad_left": "h0left",
    "dpad_right": "h0right",
    "left_stick_x_plus": "+0",
    "left_stick_x_minus": "-0",
    "left_stick_y_plus": "+1",
    "left_stick_y_minus": "-1",
}

# ---------------------------------------------------------------------------
# Brook Universal Fighting Board (UFB) in XInput mode (VID 0c12 / PID 0ef8,
# already in KNOWN_BOARDS). The UFB emulates an Xbox controller, so it also
# reports the standard XInput layout with the D-pad on hat0. Kept as its own
# map so UFB-specific defaults can diverge from the generic arcade-stick map.
# ---------------------------------------------------------------------------

BROOK_UFB_CANONICAL = {
    "south": "0",       # A
    "east": "1",        # B
    "west": "2",        # X
    "north": "3",       # Y
    "left_shoulder": "4",   # LB
    "right_shoulder": "5",  # RB
    "select": "6",      # Back / Coin
    "start": "7",       # Start
    "dpad_up": "h0up",
    "dpad_down": "h0down",
    "dpad_left": "h0left",
    "dpad_right": "h0right",
    "left_stick_x_plus": "+0",
    "left_stick_x_minus": "-0",
    "left_stick_y_plus": "+1",
    "left_stick_y_minus": "-1",
}

# Generic-patch emulators that wizard_config_writer can write to.
# Dolphin and Cemu are EXCLUDED (structured routes only).
GENERIC_PATCH_EMULATORS = [
    "retroarch",
    "duckstation",
    "ppsspp",
    "rpcs3",
    "yuzu",
    "citra",
    "xenia",
    "vita3k",
    "redream",
]


# ---------------------------------------------------------------------------
# Per-emulator translators
# ---------------------------------------------------------------------------

def _retroarch_patch(canonical: Dict[str, str]) -> Dict[str, str]:
    """RetroArch uses input_player1_*_btn and input_player1_*_axis keys."""
    return {
        "input_player1_b_btn": canonical["south"],
        "input_player1_a_btn": canonical["east"],
        "input_player1_y_btn": canonical["west"],
        "input_player1_x_btn": canonical["north"],
        "input_player1_l_btn": canonical["left_shoulder"],
        "input_player1_r_btn": canonical["right_shoulder"],
        "input_player1_select_btn": canonical["select"],
        "input_player1_start_btn": canonical["start"],
        "input_player1_up_btn": canonical["dpad_up"],
        "input_player1_down_btn": canonical["dpad_down"],
        "input_player1_left_btn": canonical["dpad_left"],
        "input_player1_right_btn": canonical["dpad_right"],
        "input_player1_l_x_plus_axis": canonical["left_stick_x_plus"],
        "input_player1_l_x_minus_axis": canonical["left_stick_x_minus"],
        "input_player1_l_y_plus_axis": canonical["left_stick_y_plus"],
        "input_player1_l_y_minus_axis": canonical["left_stick_y_minus"],
    }


def _duckstation_patch(canonical: Dict[str, str]) -> Dict[str, str]:
    """DuckStation uses ButtonFoo / Axis keys in the controller section."""
    return {
        "ButtonCross": f"Button{canonical['south']}",
        "ButtonCircle": f"Button{canonical['east']}",
        "ButtonSquare": f"Button{canonical['west']}",
        "ButtonTriangle": f"Button{canonical['north']}",
        "ButtonL1": f"Button{canonical['left_shoulder']}",
        "ButtonR1": f"Button{canonical['right_shoulder']}",
        "ButtonSelect": f"Button{canonical['select']}",
        "ButtonStart": f"Button{canonical['start']}",
        "ButtonUp": canonical["dpad_up"],
        "ButtonDown": canonical["dpad_down"],
        "ButtonLeft": canonical["dpad_left"],
        "ButtonRight": canonical["dpad_right"],
    }


def _ppsspp_patch(canonical: Dict[str, str]) -> Dict[str, str]:
    """PPSSPP uses 1-indexed button numbers in its INI file."""
    return {
        "Cross": canonical["south"],
        "Circle": canonical["east"],
        "Square": canonical["west"],
        "Triangle": canonical["north"],
        "L": canonical["left_shoulder"],
        "R": canonical["right_shoulder"],
        "Select": canonical["select"],
        "Start": canonical["start"],
        "Up": canonical["dpad_up"],
        "Down": canonical["dpad_down"],
        "Left": canonical["dpad_left"],
        "Right": canonical["dpad_right"],
    }


def _rpcs3_patch(canonical: Dict[str, str]) -> Dict[str, str]:
    """RPCS3 uses PS3-style button names."""
    return {
        "Cross": canonical["south"],
        "Circle": canonical["east"],
        "Square": canonical["west"],
        "Triangle": canonical["north"],
        "L1": canonical["left_shoulder"],
        "R1": canonical["right_shoulder"],
        "Select": canonical["select"],
        "Start": canonical["start"],
        "Up": canonical["dpad_up"],
        "Down": canonical["dpad_down"],
        "Left": canonical["dpad_left"],
        "Right": canonical["dpad_right"],
    }


def _yuzu_patch(canonical: Dict[str, str]) -> Dict[str, str]:
    """Yuzu (Nintendo Switch emulator) uses Switch-style naming."""
    return {
        "button_b": canonical["south"],
        "button_a": canonical["east"],
        "button_y": canonical["west"],
        "button_x": canonical["north"],
        "button_l": canonical["left_shoulder"],
        "button_r": canonical["right_shoulder"],
        "button_minus": canonical["select"],
        "button_plus": canonical["start"],
        "button_dup": canonical["dpad_up"],
        "button_ddown": canonical["dpad_down"],
        "button_dleft": canonical["dpad_left"],
        "button_dright": canonical["dpad_right"],
    }


def _citra_patch(canonical: Dict[str, str]) -> Dict[str, str]:
    """Citra (3DS emulator) uses Nintendo-style naming."""
    return {
        "button_b": canonical["south"],
        "button_a": canonical["east"],
        "button_y": canonical["west"],
        "button_x": canonical["north"],
        "button_l": canonical["left_shoulder"],
        "button_r": canonical["right_shoulder"],
        "button_select": canonical["select"],
        "button_start": canonical["start"],
        "button_dup": canonical["dpad_up"],
        "button_ddown": canonical["dpad_down"],
        "button_dleft": canonical["dpad_left"],
        "button_dright": canonical["dpad_right"],
    }


def _xenia_patch(canonical: Dict[str, str]) -> Dict[str, str]:
    """Xenia (Xbox 360 emulator) uses Xbox button names."""
    return {
        "A": canonical["south"],
        "B": canonical["east"],
        "X": canonical["west"],
        "Y": canonical["north"],
        "LeftShoulder": canonical["left_shoulder"],
        "RightShoulder": canonical["right_shoulder"],
        "Back": canonical["select"],
        "Start": canonical["start"],
        "DpadUp": canonical["dpad_up"],
        "DpadDown": canonical["dpad_down"],
        "DpadLeft": canonical["dpad_left"],
        "DpadRight": canonical["dpad_right"],
    }


def _vita3k_patch(canonical: Dict[str, str]) -> Dict[str, str]:
    """Vita3K (PS Vita emulator) uses Sony-style naming."""
    return {
        "cross": canonical["south"],
        "circle": canonical["east"],
        "square": canonical["west"],
        "triangle": canonical["north"],
        "l": canonical["left_shoulder"],
        "r": canonical["right_shoulder"],
        "select": canonical["select"],
        "start": canonical["start"],
        "up": canonical["dpad_up"],
        "down": canonical["dpad_down"],
        "left": canonical["dpad_left"],
        "right": canonical["dpad_right"],
    }


def _redream_patch(canonical: Dict[str, str]) -> Dict[str, str]:
    """Redream (Dreamcast emulator) uses Dreamcast button names."""
    return {
        "a": canonical["south"],
        "b": canonical["east"],
        "x": canonical["west"],
        "y": canonical["north"],
        "ltrigger": canonical["left_shoulder"],
        "rtrigger": canonical["right_shoulder"],
        "start": canonical["start"],
        "dpad_up": canonical["dpad_up"],
        "dpad_down": canonical["dpad_down"],
        "dpad_left": canonical["dpad_left"],
        "dpad_right": canonical["dpad_right"],
    }


# Emulator → translator function mapping
_EMULATOR_TRANSLATORS = {
    "retroarch": _retroarch_patch,
    "duckstation": _duckstation_patch,
    "ppsspp": _ppsspp_patch,
    "rpcs3": _rpcs3_patch,
    "yuzu": _yuzu_patch,
    "citra": _citra_patch,
    "xenia": _xenia_patch,
    "vita3k": _vita3k_patch,
    "redream": _redream_patch,
}


def classify_device(device_info: Dict[str, Any]) -> str:
    """Classify a detected device into a canonical profile type.

    Returns one of: 'arcade_stick_8btn', 'fight_stick_6btn', 'standard_gamepad',
    or 'unknown'.
    """
    num_buttons = device_info.get("num_buttons", 0)
    num_hats = device_info.get("num_hats", 0)
    product = (device_info.get("product") or "").lower()

    # 8BitDo pads are gamepads, not arcade encoders, even though they expose
    # enough buttons to satisfy the arcade-stick capability check below.
    if "8bitdo" in product:
        return "standard_gamepad"

    # Brook UFB or named fight sticks
    if "brook" in product or "fighting" in product or "arcade" in product:
        return "arcade_stick_8btn"

    # PactoTech / Pacto encoder boards
    if "pacto" in product or "pactec" in product:
        return "arcade_stick_8btn"

    # Classification by capability
    if num_buttons >= 8 and num_hats >= 1:
        return "arcade_stick_8btn"
    elif num_buttons >= 6:
        return "fight_stick_6btn"
    elif num_buttons >= 4:
        return "standard_gamepad"

    return "unknown"


def select_canonical_for_device(device_info: Dict[str, Any]) -> Dict[str, str]:
    """Select the canonical button map that matches the detected device.

    The map is chosen from the real product name first (so an 8BitDo or Brook
    pad gets its own layout instead of being forced onto the generic XInput
    layout), then falls back to the standard arcade-stick map for any
    unrecognized XInput device. Always returns a fresh copy so the caller can
    mutate it safely.
    """
    product = (device_info.get("product") or "").lower()

    if "8bitdo" in product:
        return dict(EIGHTBITDO_CANONICAL)
    if "brook" in product:
        return dict(BROOK_UFB_CANONICAL)

    # Unrecognized device: the standard XInput arcade-stick layout is the safe
    # default for both encoder boards and generic XInput pads.
    return dict(ARCADE_STICK_CANONICAL)


def generate_all_emulator_patches(
    device_info: Dict[str, Any],
    canonical: Optional[Dict[str, str]] = None,
) -> Dict[str, Dict[str, str]]:
    """Generate config patches for all generic-patch emulators.

    Parameters
    ----------
    device_info : dict
        Device info from device_scanner (must have num_buttons, num_hats, etc.)
    canonical : dict, optional
        Override the canonical button map. If None, the map is selected from
        the device's product name via ``select_canonical_for_device``.

    Returns
    -------
    dict
        Keyed by emulator domain ID, values are key=value patch dicts
        ready for ``wizard_config_writer.apply_wizard_config_patch()``.
    """
    if canonical is None:
        canonical = select_canonical_for_device(device_info)

    result = {}
    for emulator_id in GENERIC_PATCH_EMULATORS:
        translator = _EMULATOR_TRANSLATORS.get(emulator_id)
        if translator:
            try:
                result[emulator_id] = translator(canonical)
            except Exception as exc:
                logger.warning(
                    "Failed to generate patch for %s: %s", emulator_id, exc
                )
                result[emulator_id] = {"_error": str(exc)}

    return result


def generate_single_emulator_patch(
    emulator_id: str,
    device_info: Dict[str, Any],
    canonical: Optional[Dict[str, str]] = None,
) -> Optional[Dict[str, str]]:
    """Generate a config patch for a single emulator."""
    if canonical is None:
        canonical = select_canonical_for_device(device_info)

    translator = _EMULATOR_TRANSLATORS.get(emulator_id.lower())
    if translator is None:
        return None

    return translator(canonical)


# ---------------------------------------------------------------------------
# Dolphin / Cemu structured generators (used by individual auto-configure)
# ---------------------------------------------------------------------------

def generate_dolphin_bindings(
    canonical: Dict[str, str] = None,
) -> Dict[str, Dict[str, str]]:
    """Generate Dolphin GCPadNew.ini bindings in section-keyed format.

    Dolphin GCPadNew.ini uses [GCPad1], [GCPad2], etc. sections with
    key names like 'Buttons/A', 'Buttons/B', 'D-Pad/Up', etc.

    Returns dict keyed by section name → key/value bindings.
    """
    if canonical is None:
        canonical = dict(ARCADE_STICK_CANONICAL)

    # Map canonical to Dolphin GCPad section key names
    gc_bindings = {
        "Buttons/A": f"Button {canonical['south']}",
        "Buttons/B": f"Button {canonical['east']}",
        "Buttons/X": f"Button {canonical['west']}",
        "Buttons/Y": f"Button {canonical['north']}",
        "Buttons/Z": f"Button {canonical['right_shoulder']}",
        "Buttons/Start": f"Button {canonical['start']}",
        "D-Pad/Up": f"Button {canonical['dpad_up']}",
        "D-Pad/Down": f"Button {canonical['dpad_down']}",
        "D-Pad/Left": f"Button {canonical['dpad_left']}",
        "D-Pad/Right": f"Button {canonical['dpad_right']}",
        "Triggers/L": f"Button {canonical['left_shoulder']}",
        "Triggers/R": f"Button {canonical['right_shoulder']}",
        "Main Stick/Up": f"Axis {canonical['left_stick_y_minus']}",
        "Main Stick/Down": f"Axis {canonical['left_stick_y_plus']}",
        "Main Stick/Left": f"Axis {canonical['left_stick_x_minus']}",
        "Main Stick/Right": f"Axis {canonical['left_stick_x_plus']}",
    }

    return {"GCPad1": gc_bindings}


def generate_cemu_bindings(
    canonical: Dict[str, str] = None,
) -> Dict[str, str]:
    """Generate Cemu controller profile bindings.

    Cemu uses XML controller profiles. This returns a flat dict of
    button-name → value pairs that the Cemu structured route can consume.
    """
    if canonical is None:
        canonical = dict(ARCADE_STICK_CANONICAL)

    return {
        "ButtonA": canonical["south"],
        "ButtonB": canonical["east"],
        "ButtonX": canonical["west"],
        "ButtonY": canonical["north"],
        "ButtonL": canonical["left_shoulder"],
        "ButtonR": canonical["right_shoulder"],
        "ButtonZL": canonical["left_shoulder"],
        "ButtonZR": canonical["right_shoulder"],
        "ButtonPlus": canonical["start"],
        "ButtonMinus": canonical["select"],
        "DpadUp": canonical["dpad_up"],
        "DpadDown": canonical["dpad_down"],
        "DpadLeft": canonical["dpad_left"],
        "DpadRight": canonical["dpad_right"],
        "LeftAxisUp": canonical["left_stick_y_minus"],
        "LeftAxisDown": canonical["left_stick_y_plus"],
        "LeftAxisLeft": canonical["left_stick_x_minus"],
        "LeftAxisRight": canonical["left_stick_x_plus"],
    }
