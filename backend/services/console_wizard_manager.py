"""Console Wizard backend helpers.

Responsible for turning Chuck's logical controls (`config/mappings/controls.json`)
into per-emulator configuration snapshots and guarded live emulator config
writes. The service also snapshots defaults, computes health, restores configs,
validates read-back after writes, and keeps an audit log trail.

Live writes are allowed only for certified Wizard lanes with deterministic
portable paths, sanctioned targets, backup-before-write, and emulator-native
read-back validation.
"""

from __future__ import annotations

import copy
import base64
import ctypes
import csv
import hashlib
import httpx
import json
import logging
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from fastapi import HTTPException

from backend.constants.drive_root import get_project_root, resolve_runtime_path

from . import audit_log, controller_cascade, pcsx2_controller_config
from .backup import create_backup, restore_from_backup
from .canonical_to_cemu_profile_preview import (
    render_canonical_to_cemu_profile_pair_preview,
    render_canonical_to_cemu_profile_preview,
)
from .canonical_gamepad_mapping import normalize_to_canonical_gamepad_mapping
from .cemu_controller_config_apply import (
    REQUIRED_CONFIRMATION_PHRASE as CEMU_APPLY_CONFIRMATION_PHRASE,
    apply_cemu_native_controller_profile_pair,
    apply_cemu_controller_profile,
)
from .cemu_controller_config_backup import (
    _native_pair_reparse_path_warning,
    backup_cemu_controller_config,
)
from .cemu_controller_config import (
    discover_cemu_controller_environment,
    resolve_cemu_native_controller_profile_pair,
)
from .cemu_controller_config_preview import preview_cemu_controller_config
from .cemu_controller_config_restore import (
    REQUIRED_RESTORE_CONFIRMATION_PHRASE as CEMU_RESTORE_CONFIRMATION_PHRASE,
    restore_cemu_controller_profile,
)
from .console_wizard_domains import (
    GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
    GOLDEN_REFERENCE_WIZARD_LANES_V1,
    STATUS_DEFERRED,
    STATUS_EXCLUDED,
    STATUS_LIVE,
    STATUS_PREVIEW_ONLY,
    STATUS_SNAPSHOT_ONLY,
    STATUS_UNSUPPORTED_DEAD,
    build_console_wizard_domain_inventory,
    build_golden_reference_wizard_capabilities,
    domain_record_by_id,
    is_live_write_enabled,
    is_snapshot_enabled,
    renderer_metadata_for,
)
from .diffs import compute_diff, has_changes
from .dolphin_controller_config_renderer import build_dolphin_native_player_mapping
from .emulator_discovery import EmulatorDiscoveryService, EmulatorInfo
from . import gamepad_preferences as gamepad_prefs
from .gamepad_detector import PROFILE_DIR as GAMEPAD_PROFILE_DIR, get_profile_details
from .mapping_dictionary import MappingDictionaryService
from .policies import is_allowed_file
from .retroarch_config_generator import RetroArchConfigError, build_retroarch_player_mapping
from .retroarch_runtime_targets import RetroArchRuntimeTargetService

logger = logging.getLogger(__name__)

PROFILES_DIR = Path("backend/profiles/console_wizard")

HIDDEN_TARGETS: List[str] = []
WIZARD_LIVE_TARGET_CANDIDATES = {
    "retroarch": Path("LaunchBox") / "Emulators" / "RetroArch" / "RetroArch-Controller" / "retroarch.cfg",
    "dolphin": (
        Path("LaunchBox") / "Emulators" / "dolphin-2412-x64" / "Dolphin-x64" / "User" / "Config" / "GCPadNew.ini",
        Path("LaunchBox") / "Emulators" / "dolphin*" / "Dolphin-x64" / "User" / "Config" / "GCPadNew.ini",
        Path("LaunchBox") / "Emulators" / "dolphin-emu" / "dolphin-emu" / "User" / "Config" / "GCPadNew.ini",
        Path("Emulators") / "Dolphin" / "User" / "Config" / "GCPadNew.ini",
        Path("Emulators") / "Dolphin Tri-Force" / "User" / "Config" / "GCPadNew.ini",
    ),
    "cemu": Path("LaunchBox") / "Emulators" / "cemu*" / "controllerProfiles" / "controller0.xml",
    "rpcs3": Path("LaunchBox") / "Emulators" / "rpcs3" / "config" / "input_configs" / "active_profiles.yml",
    "redream": Path("LaunchBox") / "Emulators" / "redream*" / "redream.cfg",
    "duckstation": (
        Path("Emulators") / "DuckStation" / "settings.ini",
        Path("Emulators") / "Duckstation" / "settings.ini",
        Path("LaunchBox") / "Emulators" / "DuckStation" / "settings.ini",
    ),
    "ppsspp": Path("LaunchBox") / "Emulators" / "PPSSPPGold" / "memstick" / "PSP" / "SYSTEM" / "controls.ini",
    "yuzu": Path("LaunchBox") / "Emulators" / "yuzu" / "user" / "config" / "qt-config.ini",
    "xenia": (
        Path("LaunchBox") / "Emulators" / "Xenia" / "xenia.config.toml",
        Path("Emulators") / "Xenia" / "xenia.config.toml",
    ),
    "vita3k": (
        Path("LaunchBox") / "Emulators" / "Vita3K" / "config.yml",
        Path("Emulators") / "Vita3K" / "config.yml",
    ),
}

CONTROLLER_PREVIEW_KEY_TERMS = (
    "input",
    "controller",
    "control",
    "pad",
    "profile",
    "button",
    "btn",
    "axis",
    "stick",
    "dpad",
    "joystick",
    "keyboard",
    "trigger",
)


class _ResolvedLiveDevice(dict):
    """Roster row whose native-emulator proof never enters JSON or preferences."""

    __slots__ = ("_wizard_sdl_identity",)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._wizard_sdl_identity: Dict[str, Any] | None = None


class ConsoleWizardManager:
    """High-level orchestration for Console Wizard backend operations."""

    CURRENT_ROOT = Path("configs/console_wizard/current")
    DEFAULTS_ROOT = Path("configs/console_wizard/defaults")
    STATE_ROOT = Path("state/console_wizard")
    SIGNATURE_PATH = STATE_ROOT / "controls_signature.json"
    LOG_RELATIVE = Path("logs/changes.jsonl")
    GAMEPAD_PREFERENCES_RELATIVE = Path(".aa") / "state" / "controller" / "gamepad_preferences.json"
    AUTO_CONFIGURE_SCHEMA = "console_wizard_auto_configure_all_v1"
    AUTO_CONFIGURE_APPLY_CONFIRMATION = "APPLY AUTO-CONFIGURE ALL"
    AUTO_CONFIGURE_BATCH_CERTIFIED = {
        "retroarch",
        "dolphin",
        # WIZ-2 R2: R0 proof 8ced76d867aaa249843aa1cd167f5f92183e929ad188b7e4f3f78b8313810b78
        # found controller0.xml under cemu_1.26.2; batch writes must use the dedicated Cemu adapter.
        "cemu",
        "pcsx2",
        "ppsspp",
        # WIZ-5 R1: Redream has a deterministic portable CFG target plus
        # generic CFG write/readback support, so clone-prep must not park it.
        "redream",
        # WIZ-4 R1: R0 fixture proves DuckStation reads sectioned settings.ini
        # keys under [InputSources] and [Pad1]; generic flat INI writes are stale.
        "duckstation",
        # WIZ-4 R3: R0 fixture proves RPCS3 controller input lives in the
        # active profile chain, not the stale generic block in config.yml.
        "rpcs3",
        # WIZ-4 R4: R0 fixture proves Yuzu player-zero controls live as
        # Qt [Controls] player_0_* keys with SDL value templates.
        "yuzu",
    }

    REQUIRED_LOGICAL_KEYS = {
        "p1.up", "p1.down", "p1.left", "p1.right",
        "p1.button1", "p1.button2", "p1.button3", "p1.button4",
        "p1.start", "p1.coin",
        "p2.up", "p2.down", "p2.left", "p2.right",
        "p2.button1", "p2.button2", "p2.button3", "p2.button4",
        "p2.start", "p2.coin",
    }

    GAMEPAD_REQUIRED_LOGICAL_KEYS = {
        "p1.up", "p1.down", "p1.left", "p1.right",
        "p1.button1", "p1.button2", "p1.button3", "p1.button4",
        "p1.start", "p1.coin",
    }

    GAMEPAD_PROFILE_BUTTON_KEYS = {
        "8bitdo_ultimate": {
            "south": "b",
            "east": "a",
            "west": "y",
            "north": "x",
            "left_shoulder": "l",
            "right_shoulder": "r",
            "left_trigger_digital": "zl",
            "right_trigger_digital": "zr",
            "select": "select",
            "start": "start",
            "left_stick_press": "l3",
            "right_stick_press": "r3",
        },
        "switch_pro": {
            "south": "b",
            "east": "a",
            "west": "y",
            "north": "x",
            "left_shoulder": "l",
            "right_shoulder": "r",
            "left_trigger_digital": "zl",
            "right_trigger_digital": "zr",
            "select": "minus",
            "start": "plus",
            "left_stick_press": "l3",
            "right_stick_press": "r3",
        },
        "xbox_360": {
            "south": "a",
            "east": "b",
            "west": "x",
            "north": "y",
            "left_shoulder": "lb",
            "right_shoulder": "rb",
            "select": "back",
            "start": "start",
            "left_stick_press": "ls",
            "right_stick_press": "rs",
        },
        "ps4_dualshock": {
            "south": "cross",
            "east": "circle",
            "west": "square",
            "north": "triangle",
            "left_shoulder": "l1",
            "right_shoulder": "r1",
            "left_trigger_digital": "l2",
            "right_trigger_digital": "r2",
            "select": "share",
            "start": "options",
            "left_stick_press": "l3",
            "right_stick_press": "r3",
        },
    }

    GAMEPAD_PREFERENCE_ALIASES = {
        "south": ("a", "south"),
        "east": ("b", "east"),
        "west": ("x", "west"),
        "north": ("y", "north"),
        "left_shoulder": ("l", "lb", "left_shoulder"),
        "right_shoulder": ("r", "rb", "right_shoulder"),
        "left_trigger_digital": ("zl", "l2", "lt", "left_trigger_digital"),
        "right_trigger_digital": ("zr", "r2", "rt", "right_trigger_digital"),
        "select": ("select", "back", "minus"),
        "start": ("start", "plus"),
        "left_stick_press": ("l3", "ls", "left_stick_press"),
        "right_stick_press": ("r3", "rs", "right_stick_press"),
    }

    GAMEPAD_LOGICAL_CANONICAL = {
        "button1": "south",
        "button2": "east",
        "button3": "west",
        "button4": "north",
        "button5": "left_shoulder",
        "button6": "right_shoulder",
        "button7": "left_trigger_digital",
        "button8": "right_trigger_digital",
        "coin": "select",
        "start": "start",
        "lstick_press": "left_stick_press",
        "rstick_press": "right_stick_press",
    }

    GAMEPAD_DPAD_DIRECTIONS = {
        "up": "up",
        "down": "down",
        "left": "left",
        "right": "right",
    }

    RETROARCH_BUTTON_MAPPING = {
        "button1": "b_btn",
        "button2": "a_btn",
        "button3": "y_btn",
        "button4": "x_btn",
        "button5": "l_btn",
        "button6": "r_btn",
        "button7": "l2_btn",
        "button8": "r2_btn",
    }

    RETROARCH_SPECIAL_CONTROLS = {
        "start": "start_btn",
        "coin": "select_btn",
        "up": "up_btn",
        "down": "down_btn",
        "left": "left_btn",
        "right": "right_btn",
    }

    DOLPHIN_BUTTON_MAPPING = {
        "button1": "Buttons/A",
        "button2": "Buttons/B",
        "button3": "Buttons/X",
        "button4": "Buttons/Y",
        "button5": "Triggers/L",
        "button6": "Triggers/R",
    }

    DOLPHIN_SPECIAL_CONTROLS = {
        "start": "Buttons/Start",
        "coin": "Buttons/Z",
        "up": "D-Pad/Up",
        "down": "D-Pad/Down",
        "left": "D-Pad/Left",
        "right": "D-Pad/Right",
    }

    DOLPHIN_ANALOG_MAPPING = {
        "lstick_up": "Main Stick/Up",
        "lstick_down": "Main Stick/Down",
        "lstick_left": "Main Stick/Left",
        "lstick_right": "Main Stick/Right",
        "cstick_up": "C-Stick/Up",
        "cstick_down": "C-Stick/Down",
        "cstick_left": "C-Stick/Left",
        "cstick_right": "C-Stick/Right",
    }

    DOLPHIN_XINPUT_VALUES = {
        "button1": "`Button A`",
        "button2": "`Button B`",
        "button3": "`Button X`",
        "button4": "`Button Y`",
        "button5": "`Trigger L`",
        "button6": "`Trigger R`",
        "coin": "`Shoulder R`",
        "start": "Start",
        "up": "`Pad N`",
        "down": "`Pad S`",
        "left": "`Pad W`",
        "right": "`Pad E`",
        "lstick_up": "`Left Y+`",
        "lstick_down": "`Left Y-`",
        "lstick_left": "`Left X-`",
        "lstick_right": "`Left X+`",
        "cstick_up": "`Right Y+`",
        "cstick_down": "`Right Y-`",
        "cstick_left": "`Right X-`",
        "cstick_right": "`Right X+`",
    }

    DOLPHIN_MAIN_STICK_FROM_DPAD = {
        "up": ("Main Stick/Up", "`Left Y+`"),
        "down": ("Main Stick/Down", "`Left Y-`"),
        "left": ("Main Stick/Left", "`Left X-`"),
        "right": ("Main Stick/Right", "`Left X+`"),
    }

    DOLPHIN_CORE_PORT_SETTINGS = {
        "SIDevice0": "6",
        "AdapterRumble0": "True",
    }
    DOLPHIN_P2_CORE_PORT_SETTINGS = {
        "SIDevice1": "6",
        "AdapterRumble1": "True",
    }

    DUCKSTATION_MANAGED_SECTIONS = ("InputSources", "Pad1")
    DUCKSTATION_INPUT_SOURCE_UPDATES = {
        "RawInput": "false",
        "SDL": "true",
        "SDLControllerEnhancedMode": "false",
        "SDLPS5PlayerLED": "false",
        "XInput": "false",
    }
    DUCKSTATION_PAD1_KEYBOARD_BINDINGS = {
        "Circle": "Keyboard/L",
        "Cross": "Keyboard/K",
        "Down": "Keyboard/DownArrow",
        "L1": "Keyboard/Q",
        "L2": "Keyboard/1",
        "L3": "Keyboard/2",
        "LDown": "Keyboard/S",
        "LLeft": "Keyboard/A",
        "LRight": "Keyboard/D",
        "LUp": "Keyboard/W",
        "Left": "Keyboard/LeftArrow",
        "R1": "Keyboard/E",
        "R2": "Keyboard/3",
        "R3": "Keyboard/4",
        "RDown": "Keyboard/G",
        "RLeft": "Keyboard/F",
        "RRight": "Keyboard/H",
        "RUp": "Keyboard/T",
        "Right": "Keyboard/RightArrow",
        "Select": "Keyboard/Backspace",
        "Square": "Keyboard/J",
        "Start": "Keyboard/Enter",
        "Triangle": "Keyboard/I",
        "Type": "AnalogController",
        "Up": "Keyboard/UpArrow",
    }
    DUCKSTATION_SETUP_MAPPING_SCHEMA = "duckstation_native_sdl_p1_p2.v1"
    DUCKSTATION_SETUP_ADAPTER = "duckstation_settings_ini_sdl_p1_p2.v1"
    DUCKSTATION_NATIVE_MANAGED_SECTIONS = ("InputSources", "Pad1", "Pad2")
    DUCKSTATION_CERTIFIED_EXE_SHA256 = (
        "90006e3d12b3a0fd36a5106a252fe50b6289b8cf8f3a8cb793f05cf9b7d6cc8f"
    )
    DUCKSTATION_CERTIFIED_SDL3_SHA256 = (
        "21acf77325b39f756416cc5fdb2dfd5699628e4013a4b08cbbacc6af47ae83d1"
    )
    DUCKSTATION_EXE_NAME = "duckstation-qt-x64-ReleaseLTCG.exe"
    DUCKSTATION_SDL3_NAME = "SDL3.dll"
    DUCKSTATION_PORTABLE_MARKER_NAME = "portable.txt"
    DUCKSTATION_EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()
    DUCKSTATION_SETUP_GUIDED_KEYS = (
        "a", "b", "x", "y", "l", "r", "zl", "zr",
        "select", "start", "l3", "r3", "up", "down", "left", "right",
    )
    DUCKSTATION_SETUP_ACTIONS = {
        "a": "Cross", "b": "Circle", "x": "Square", "y": "Triangle",
        "l": "L1", "r": "R1", "zl": "L2", "zr": "R2",
        "select": "Select", "start": "Start", "l3": "L3", "r3": "R3",
        "up": "Up", "down": "Down", "left": "Left", "right": "Right",
    }
    DUCKSTATION_SDL_SEMANTIC_TOKENS = {
        "a": "A", "b": "B", "x": "X", "y": "Y",
        "back": "Back", "start": "Start",
        "leftstick": "LeftStick", "rightstick": "RightStick",
        "leftshoulder": "LeftShoulder", "rightshoulder": "RightShoulder",
        "lefttrigger": "+LeftTrigger", "righttrigger": "+RightTrigger",
        "dpup": "DPadUp", "dpdown": "DPadDown",
        "dpleft": "DPadLeft", "dpright": "DPadRight",
    }
    DUCKSTATION_STANDARD_FALLBACK_SEMANTICS = {
        6: "lefttrigger", 7: "righttrigger",
        12: "dpup", 13: "dpdown", 14: "dpleft", 15: "dpright",
    }
    DUCKSTATION_REQUIRED_SDL_BINDINGS = (
        "a", "b", "x", "y", "back", "start", "leftstick", "rightstick",
        "leftshoulder", "rightshoulder", "dpup", "dpdown", "dpleft", "dpright",
        "leftx", "lefty", "rightx", "righty", "lefttrigger", "righttrigger",
    )
    DUCKSTATION_FIXED_ANALOG_ACTIONS = {
        "LLeft": "-LeftX", "LRight": "+LeftX",
        "LUp": "-LeftY", "LDown": "+LeftY",
        "RLeft": "-RightX", "RRight": "+RightX",
        "RUp": "-RightY", "RDown": "+RightY",
    }

    CEMU_BUTTON_MAPPING = {
        "button1": "ButtonA",
        "button2": "ButtonB",
        "button3": "ButtonX",
        "button4": "ButtonY",
        "button5": "ButtonL",
        "button6": "ButtonR",
        "button7": "ButtonZL",
        "button8": "ButtonZR",
    }

    CEMU_SPECIAL_CONTROLS = {
        "start": "ButtonPlus",
        "coin": "ButtonMinus",
        "up": "DPadUp",
        "down": "DPadDown",
        "left": "DPadLeft",
        "right": "DPadRight",
    }

    RPCS3_BUTTON_MAPPING = {
        "button1": "Cross",
        "button2": "Circle",
        "button3": "Square",
        "button4": "Triangle",
        "button5": "L1",
        "button6": "R1",
        "button7": "L2",
        "button8": "R2",
    }

    RPCS3_SPECIAL_CONTROLS = {
        "start": "Start",
        "coin": "Select",
        "up": "Up",
        "down": "Down",
        "left": "Left",
        "right": "Right",
    }

    RPCS3_ACTIVE_PROFILES_RELATIVE = (
        Path("LaunchBox")
        / "Emulators"
        / "rpcs3"
        / "config"
        / "input_configs"
        / "active_profiles.yml"
    )
    RPCS3_MAIN_CONFIG_RELATIVE = (
        Path("LaunchBox") / "Emulators" / "rpcs3" / "config" / "config.yml"
    )
    RPCS3_PROFILE_INPUT_VALUES = {
        "Start": "Start",
        "Select": "Back",
        "Square": "X",
        "Cross": "A",
        "Circle": "B",
        "Triangle": "Y",
        "Left": "Left",
        "Down": "Down",
        "Right": "Right",
        "Up": "Up",
        "R1": "RB",
        "R2": "RT",
        "R3": "RS",
        "L1": "LB",
        "L2": "LT",
        "L3": "LS",
    }
    RPCS3_PROFILE_HANDLER = "XInput"
    RPCS3_PROFILE_DEVICE = "XInput Pad #1"
    RPCS3_SETUP_MAPPING_SCHEMA = "rpcs3_native_xinput_p1_p2.v1"
    RPCS3_SETUP_ADAPTER = "rpcs3_active_profile_p1_p2.v1"
    RPCS3_SETUP_GUIDED_KEYS = (
        "a", "b", "x", "y", "l", "r", "zl", "zr",
        "select", "start", "l3", "r3", "up", "down", "left", "right",
    )
    RPCS3_SETUP_ACTIONS = {
        "a": "Cross", "b": "Circle", "x": "Square", "y": "Triangle",
        "l": "L1", "r": "R1", "zl": "L2", "zr": "R2",
        "select": "Select", "start": "Start", "l3": "L3", "r3": "R3",
        "up": "Up", "down": "Down", "left": "Left", "right": "Right",
    }
    RPCS3_SETUP_INPUT_TOKENS = {
        0: "A", 1: "B", 2: "X", 3: "Y", 4: "LB", 5: "RB",
        6: "LT", 7: "RT", 8: "Back", 9: "Start", 10: "LS", 11: "RS",
        12: "Up", 13: "Down", 14: "Left", 15: "Right",
    }
    RPCS3_SETUP_DIRECTION_AXES = {
        "up": {"axis-1-neg": "LS Y+"},
        "down": {"axis-1-pos": "LS Y-"},
        "left": {"axis-0-neg": "LS X-"},
        "right": {"axis-0-pos": "LS X+"},
    }
    RPCS3_SETUP_FIXED_CONFIG = {
        "Left Stick Left": "LS X-",
        "Left Stick Down": "LS Y-",
        "Left Stick Right": "LS X+",
        "Left Stick Up": "LS Y+",
        "Right Stick Left": "RS X-",
        "Right Stick Down": "RS Y-",
        "Right Stick Right": "RS X+",
        "Right Stick Up": "RS Y+",
        "PS Button": "Guide",
    }

    REDREAM_BUTTON_MAPPING = {
        "button1": "btna",
        "button2": "btnb",
        "button3": "btnx",
        "button4": "btny",
        "button5": "ltrig",
        "button6": "rtrig",
    }

    REDREAM_SPECIAL_CONTROLS = {
        "start": "start",
        "up": "dup",
        "down": "ddown",
        "left": "dleft",
        "right": "dright",
    }

    REDREAM_ANALOG_MAPPING = {
        "lstick_up": "-joyy",
        "lstick_down": "+joyy",
        "lstick_left": "-joyx",
        "lstick_right": "+joyx",
    }
    REDREAM_REQUIRED_SDL_BINDINGS = (
        "a",
        "b",
        "x",
        "y",
        "start",
        "dpup",
        "dpdown",
        "dpleft",
        "dpright",
        "leftx",
        "lefty",
        "lefttrigger",
        "righttrigger",
    )
    REDREAM_SDL_GUID_RE = re.compile(r"^[0-9a-f]{32}$")
    REDREAM_SDL_BINDING_RE = re.compile(r"^(?:[+-]?a\d+~?|b\d+|h\d+\.\d+)$")
    CONTROLLER_PHYSICAL_ID_RE = re.compile(
        r"^controller-physical-v1:[0-9a-f]{32}$"
    )
    CONTROLLER_INTERFACE_ID_RE = re.compile(
        r"^controller-interface-v1:[0-9a-f]{32}$"
    )
    CONTROLLER_PNP_CONTAINER_ID_RE = re.compile(
        r"^\{?[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\}?$",
        re.IGNORECASE,
    )
    CONTROLLER_BINDING_DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
    CONTROLLER_IDENTITY_QUALITIES = {"stable", "port_bound", "session_only"}
    CONTROLLER_BINDING_CONTRACT = "controller_binding_proof.v1"
    CONTROLLER_PRESENCE_CONTRACT = "controller_hotplug_presence.v1"
    CONTROLLER_PRESENCE_PROOF_METHOD = "controlled_endpoint_cycle.v1"
    AUTOMATIC_ROSTER_CONTRACT = "controller_native_slot_roster.v1"
    AUTOMATIC_ROSTER_METHOD = "stable_bracketed_xinput.v1"
    AUTOMATIC_BINDING_CONTRACT = "controller_runtime_slot_binding.v1"
    # These modes share the same server-owned automatic topology.  The mode
    # determines whether that topology also has a current controlled P1/P2
    # presence proof; it never changes the Chuck/Pacto exclusion contract.
    AUTOMATIC_ROSTER_MODES = {
        "automatic_runtime",
        "controlled_presence",
        "slot_projection",
    }
    AUTOMATIC_PROFILE_ID = "8bitdo_ultimate"
    AUTOMATIC_GUIDED_DEFAULTS_SCHEMA = "console_wizard_guided_defaults.v1"
    PPSSPP_SETUP_MAPPING_SCHEMA = "ppsspp_native_xinput_p1.v1"
    PPSSPP_SETUP_ADAPTER = "ppsspp_controls_ini_xinput_p1.v1"
    SETUP_TRANSACTION_PROCESS_IMAGES = {
        "retroarch": ("retroarch.exe",),
        "dolphin": ("dolphin.exe",),
        "pcsx2": ("pcsx2.exe", "pcsx2-qt.exe"),
        "redream": ("redream.exe",),
        "yuzu": ("yuzu.exe",),
        "ppsspp": ("PPSSPPWindows.exe", "PPSSPPWindows64.exe"),
    }
    SETUP_TRANSACTION_PROCESS_LABELS = {
        "retroarch": "RetroArch",
        "dolphin": "Dolphin",
        "pcsx2": "PCSX2",
        "cemu": "Cemu",
        "rpcs3": "RPCS3",
        "redream": "Redream",
        "duckstation": "DuckStation",
        "yuzu": "Yuzu",
        "ppsspp": "PPSSPP",
    }
    SETUP_TRANSACTION_SINGLETON_RESTORE_TARGETS = {
        "redream": (
            Path("LaunchBox/Emulators/redream.x86_64-windows-v1.5.0/redream.cfg"),
            (Path("LaunchBox/Emulators/redream.x86_64-windows-v1.5.0/redream.exe"),),
        ),
        "yuzu": (
            Path("LaunchBox/Emulators/yuzu/user/config/qt-config.ini"),
            (Path("LaunchBox/Emulators/yuzu/yuzu.exe"),),
        ),
        "ppsspp": (
            Path("LaunchBox/Emulators/PPSSPPGold/memstick/PSP/SYSTEM/controls.ini"),
            (
                Path("LaunchBox/Emulators/PPSSPPGold/PPSSPPWindows.exe"),
                Path("LaunchBox/Emulators/PPSSPPGold/PPSSPPWindows64.exe"),
            ),
        ),
    }
    SETUP_TRANSACTION_CERTIFIED_APPLY_CONTRACTS = {
        "retroarch": ("retroarch_cfg_native_p1_p2.v1", None),
        "dolphin": ("dolphin_ini_native_p1_p2.v1", None),
        "pcsx2": (
            "pcsx2_ini_native_xinput_p1_p2.v1",
            "pcsx2_native_gamepad_mapping.v1",
        ),
        "cemu": (
            "cemu_native_profile_pair.v1",
            "cemu_native_profile_pair_dispatch.v1",
        ),
        "rpcs3": (RPCS3_SETUP_ADAPTER, RPCS3_SETUP_MAPPING_SCHEMA),
        "duckstation": (
            DUCKSTATION_SETUP_ADAPTER,
            DUCKSTATION_SETUP_MAPPING_SCHEMA,
        ),
        "ppsspp": (PPSSPP_SETUP_ADAPTER, PPSSPP_SETUP_MAPPING_SCHEMA),
    }

    YUZU_MANAGED_SECTION = "Controls"
    YUZU_PLAYER0_FIXED_VALUES = {
        "player_0_type": "0",
        "player_0_connected": "true",
        "player_0_vibration_enabled": "true",
        "player_0_vibration_strength": "100",
    }
    YUZU_PLAYER0_TEMPLATE_KEYS = (
        "player_0_button_a",
        "player_0_button_b",
        "player_0_button_x",
        "player_0_button_y",
        "player_0_button_l",
        "player_0_button_r",
        "player_0_button_zl",
        "player_0_button_zr",
        "player_0_button_plus",
        "player_0_button_minus",
        "player_0_button_dleft",
        "player_0_button_dup",
        "player_0_button_dright",
        "player_0_button_ddown",
        "player_0_lstick",
        "player_0_rstick",
    )

    PPSSPP_CONTROL_VALUES = {
        "Up": "1-19,20-19,10-19",
        "Down": "1-20,20-20,10-20",
        "Left": "1-21,20-21,10-21",
        "Right": "1-22,20-22,10-22",
        "Circle": "1-52,20-97,10-190",
        "Cross": "1-54,20-96,10-189",
        "Square": "1-29,20-99,10-191",
        "Triangle": "1-47,20-100,10-188",
        "Start": "1-62,20-108,10-197",
        "Select": "1-50,20-109,10-196",
        "L": "1-45,20-102,10-194",
        "R": "1-51,20-103,10-195",
    }

    PPSSPP_PAUSE_KEYBOARD_ONLY = "1-111"
    PPSSPP_SETUP_TARGET_RELATIVE = (
        Path("LaunchBox")
        / "Emulators"
        / "PPSSPPGold"
        / "memstick"
        / "PSP"
        / "SYSTEM"
        / "controls.ini"
    )
    PPSSPP_SETUP_EXE_RELATIVE = (
        Path("LaunchBox") / "Emulators" / "PPSSPPGold" / "PPSSPPWindows64.exe"
    )
    PPSSPP_SETUP_ALTERNATE_EXE_RELATIVE = (
        Path("LaunchBox") / "Emulators" / "PPSSPPGold" / "PPSSPPWindows.exe"
    )
    PPSSPP_CERTIFIED_EXE_SHA256 = (
        "328ff59f35ebf185dc2e2f6dcd7a8c084e6d7d8f987935d943de5f65c5b934ee"
    )
    PPSSPP_SETUP_CONTROL_CODES = {
        "Up": 19,
        "Down": 20,
        "Left": 21,
        "Right": 22,
        "Circle": 97,
        "Cross": 96,
        "Square": 99,
        "Triangle": 100,
        "Start": 108,
        "Select": 109,
        "L": 102,
        "R": 103,
        "An.Up": 4002,
        "An.Down": 4003,
        "An.Left": 4001,
        "An.Right": 4000,
    }
    PPSSPP_SETUP_MANAGED_KEYS = (*PPSSPP_SETUP_CONTROL_CODES, "Pause")

    def __init__(self, drive_root: Path, manifest: Dict[str, Any]):
        self.drive_root = Path(drive_root)
        self.manifest = manifest or {}
        self.sanctioned_paths: List[str] = self.manifest.get("sanctioned_paths", [])
        self.discovery = EmulatorDiscoveryService(self.drive_root, self.manifest)
        self.mapping_service = MappingDictionaryService(self.drive_root, self.manifest)
        self._json_writer = controller_cascade.CONFIG_WRITERS.get("json")
        if self._json_writer is None:  # pragma: no cover - sanity guard
            raise RuntimeError("controller_cascade JSON writer unavailable")
        self._profile_cache: Dict[str, Optional[Dict[str, Any]]] = {}
        self._retroarch_targets = RetroArchRuntimeTargetService(self.drive_root)
        self._setup_transaction_service: Any = None

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def _get_setup_transaction_service(self):
        """Lazily own the durable setup coordinator without creating an import cycle."""

        if self._setup_transaction_service is None:
            from .console_wizard_setup_transaction import ConsoleWizardSetupTransactionService

            self._setup_transaction_service = ConsoleWizardSetupTransactionService(
                self.drive_root,
                self,
            )
        return self._setup_transaction_service

    def stage_setup_transaction_preview(self, **kwargs: Any) -> Dict[str, Any]:
        """Stage a durable setup preview; the coordinator owns its journal."""

        return self._get_setup_transaction_service().stage_preview(**kwargs)

    def apply_setup_transaction(
        self,
        *,
        preview_id: str,
        preview_digest: str,
        idempotency_key: str,
        confirmation: str,
    ) -> Dict[str, Any]:
        """Apply one confirmed setup preview through the durable coordinator."""

        return self._get_setup_transaction_service().apply(
            preview_id=preview_id,
            preview_digest=preview_digest,
            idempotency_key=idempotency_key,
            confirmation=confirmation,
        )

    def undo_setup_transaction(self, receipt_id: str) -> Dict[str, Any]:
        """Undo the latest eligible setup receipt through the durable coordinator."""

        return self._get_setup_transaction_service().undo(receipt_id=receipt_id)

    def get_setup_transaction_status(self) -> Dict[str, Any]:
        """Return the durable setup coordinator's current recovery state."""

        return self._get_setup_transaction_service().status()

    def recover_setup_transaction(self) -> Dict[str, Any]:
        """Resume or roll back an interrupted setup transaction."""

        return self._get_setup_transaction_service().recover()

    def setup_transaction_compile_api_lanes(
        self,
        *,
        cabinet_id: str,
        user_profile_id: str,
        players: List[Dict[str, Any]],
        resolved_roster: List[Dict[str, Any]],
        preference_document: Dict[str, Any],
        capabilities: List[Dict[str, Any]],
        inventory_version: str,
        target_domain: Optional[str] = None,
        roster_mode: str = "explicit",
    ) -> Dict[str, Any]:
        """Compile the full locked inventory or the allowlisted RPCS3 lane.

        Each Slice 10 adapter joins this server-owned dispatcher.  The public
        Setup API remains fail-closed until every lane in the locked inventory
        has a compiler and the capability cutover is separately approved.  A
        targeted RPCS3 transaction does not change that full-batch gate.
        """

        del cabinet_id  # The transaction service already binds this preview to the local cabinet.
        if inventory_version != GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION:
            return {
                "status": "native_certification_pending",
                "lanes": [],
                "source_digests": {},
                "pending_domains": self._setup_transaction_inventory_domains(),
                "blockers": [{
                    "code": "inventory_version_mismatch",
                    "reason": "The locked Controller Wizard inventory version changed.",
                }],
            }

        if roster_mode not in {"explicit", *self.AUTOMATIC_ROSTER_MODES}:
            return {
                "status": "native_certification_pending",
                "lanes": [],
                "source_digests": {},
                "pending_domains": [],
                "blockers": [{
                    "code": "roster_mode_not_allowed",
                    "reason": "The Controller Wizard roster mode is not supported.",
                }],
            }
        inventory_domains = self._setup_transaction_inventory_domains()
        if target_domain is None:
            expected_domains = inventory_domains
        elif target_domain == "rpcs3":
            expected_domains = ["rpcs3"]
        else:
            return {
                "status": "native_certification_pending",
                "lanes": [],
                "source_digests": {},
                "pending_domains": [],
                "blockers": [{
                    "code": "target_domain_not_allowed",
                    "reason": "Only the RPCS3 lane is available as a targeted setup transaction.",
                }],
            }
        capability_domains = [
            str(row.get("domain_id") or "").strip().lower()
            for row in capabilities
            if isinstance(row, Mapping)
        ]
        capability_by_domain = {
            str(row.get("domain_id") or "").strip().lower(): row
            for row in capabilities
            if isinstance(row, Mapping)
        }
        if capability_domains != expected_domains or set(capability_by_domain) != set(expected_domains):
            return {
                "status": "native_certification_pending",
                "lanes": [],
                "source_digests": {},
                "pending_domains": expected_domains,
                "blockers": [{
                    "code": "inventory_contract_incomplete",
                    "reason": "The locked Controller Wizard capability inventory is incomplete.",
                }],
            }

        compilers = {
            "retroarch": self._setup_transaction_compile_retroarch_lane,
            "dolphin": self._setup_transaction_compile_dolphin_lane,
            "pcsx2": self._setup_transaction_compile_pcsx2_lane,
            "cemu": self._setup_transaction_compile_cemu_lane,
            "rpcs3": self._setup_transaction_compile_rpcs3_lane,
            "duckstation": self._setup_transaction_compile_duckstation_lane,
            "ppsspp": self._setup_transaction_compile_ppsspp_lane,
        }
        compile_domains = (
            [
                domain_id
                for domain_id in inventory_domains
                if capability_by_domain[domain_id].get("installed") is True
                and domain_id in compilers
            ]
            if target_domain is None and roster_mode in self.AUTOMATIC_ROSTER_MODES
            else expected_domains
        )
        lanes: List[Dict[str, Any]] = []
        source_digests: Dict[str, str] = {}
        pending_domains: List[str] = []
        blockers: List[Dict[str, str]] = []
        multiplayer_domains = set(GOLDEN_REFERENCE_WIZARD_LANES_V1["multiplayer"])
        for domain_id in compile_domains:
            compiler = compilers.get(domain_id)
            if compiler is None:
                pending_domains.append(domain_id)
                continue
            capability = capability_by_domain[domain_id]
            required_players = [1, 2] if domain_id in multiplayer_domains else [1]
            player_contract = "p1_p2" if domain_id in multiplayer_domains else "p1_only_inherent"
            if (
                capability.get("certification_inventory")
                != GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION
                or capability.get("ownership_lane") != "wizard_console"
                or capability.get("installed") is not True
                or capability.get("player_contract") != player_contract
                or capability.get("required_external_gamepad_players") != required_players
                or (
                    roster_mode in self.AUTOMATIC_ROSTER_MODES
                    and capability.get("certified_external_gamepad_players") != required_players
                )
                or capability.get("binding_mode") != "server_resolved_live"
                or capability.get("requires_live_rebind") is not True
                or capability.get("clone_safe") is not True
                or (
                    target_domain == "rpcs3"
                    and (
                        capability.get("certified_external_gamepad_players") != required_players
                        or capability.get("certification_status")
                        != "targeted_transaction_certified"
                    )
                )
            ):
                pending_domains.append(domain_id)
                # Inventory-only placeholder rows mean the lane is still
                # pending, not that a reviewed capability contract failed.
                if set(capability) != {"domain_id"}:
                    blockers.append({
                        "code": f"{domain_id}_capability_unproven",
                        "reason": f"The installed {domain_id} capability contract is not ready.",
                    })
                continue
            try:
                compiled = compiler(
                    user_profile_id=user_profile_id,
                    players=players,
                    resolved_roster=resolved_roster,
                    preference_document=preference_document,
                )
            except (TypeError, ValueError, RetroArchConfigError) as exc:
                pending_domains.append(domain_id)
                reason = str(exc)
                process_running = re.search(
                    r"\b(?:is|appears to be) running\b",
                    reason,
                    re.IGNORECASE,
                ) is not None
                process_state_unverified = re.search(
                    r"\bprocess state could not be verified\b|\brunning state is unknown\b",
                    reason,
                    re.IGNORECASE,
                ) is not None
                blockers.append({
                    "code": (
                        f"{domain_id}_process_running"
                        if process_running
                        else (
                            f"{domain_id}_process_state_unverified"
                            if process_state_unverified
                            else f"{domain_id}_native_plan_blocked"
                        )
                    ),
                    "reason": reason,
                })
                continue
            lane = compiled.get("lane") if isinstance(compiled, Mapping) else None
            sources = compiled.get("source_digests") if isinstance(compiled, Mapping) else None
            if not isinstance(lane, Mapping) or not isinstance(sources, Mapping):
                pending_domains.append(domain_id)
                blockers.append({
                    "code": f"{domain_id}_native_plan_invalid",
                    "reason": f"The {domain_id} native compiler returned an invalid plan.",
                })
                continue
            lanes.append(dict(lane))
            source_digests.update({str(key): str(value) for key, value in sources.items()})

        ready = len(lanes) == len(compile_domains) and not pending_domains and not blockers
        return {
            "status": "ready" if ready else "native_certification_pending",
            "lanes": lanes,
            "source_digests": source_digests,
            "installed_domains": compile_domains,
            "pending_domains": pending_domains,
            "blockers": blockers,
            "confirmation_text": (
                (
                    "Apply the reviewed external-controller setup to RPCS3 only."
                    if target_domain == "rpcs3"
                    else "Apply the reviewed external-controller setup to every locked emulator lane."
                )
                if ready
                else "Native controller certification is still in progress. Nothing can be applied yet."
            ),
        }

    @staticmethod
    def _setup_transaction_inventory_domains() -> List[str]:
        return [
            *GOLDEN_REFERENCE_WIZARD_LANES_V1["multiplayer"],
            *GOLDEN_REFERENCE_WIZARD_LANES_V1["single_player"],
        ]

    def _setup_transaction_compile_retroarch_lane(
        self,
        *,
        user_profile_id: str,
        players: List[Dict[str, Any]],
        resolved_roster: List[Dict[str, Any]],
        preference_document: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Compile one private native RetroArch P1/P2 lane from live evidence."""

        if preference_document.get("schema") != "console_wizard_gamepad_preferences.v3":
            raise ValueError("RetroArch setup requires a validated preference-v3 draft.")
        draft_by_player = self._setup_rows_by_player(players, "setup draft")
        preference_by_player = self._setup_rows_by_player(
            preference_document.get("players"),
            "preference-v3 draft",
        )
        roster_by_player = self._setup_rows_by_player(resolved_roster, "live controller roster")
        if set(draft_by_player) != set(preference_by_player) or set(draft_by_player) != set(roster_by_player):
            raise ValueError("RetroArch setup players do not match the verified live roster.")
        if set(draft_by_player) != {1, 2}:
            raise ValueError("RetroArch native certification requires distinct live P1 and P2 controllers.")

        runtime = self._retroarch_targets.inspect()
        if runtime.get("status") != "ready":
            raise ValueError(str(runtime.get("reason") or "RetroArch runtime target is not ready."))
        base_config = Path(str(runtime.get("base_config") or ""))
        active_driver = self._read_key_value_config(base_config).get("input_joypad_driver", "").casefold()
        if active_driver != "xinput":
            raise ValueError("RetroArch native setup currently requires the installed XInput joypad driver.")

        mapping: Dict[str, Any] = {}
        source_digests: Dict[str, str] = {}
        occupied_indices: set[int] = set()
        occupied_physical_ids: set[str] = set()
        selected_players = sorted(draft_by_player)
        for player in selected_players:
            draft = draft_by_player[player]
            preference = preference_by_player[player]
            if any(
                draft.get(key) != preference.get(key)
                for key in ("profile_id", "mappings", "deadzone", "calibration")
            ):
                raise ValueError("RetroArch setup changed after preference-v3 compilation.")
            live_device = roster_by_player[player].get("live_device")
            if not isinstance(live_device, Mapping):
                raise ValueError("RetroArch setup is missing a verified live controller binding.")
            if (
                str(live_device.get("interface") or "").strip().casefold() != "xinput"
                or live_device.get("xinput") is not True
                or live_device.get("connected") is not True
                or live_device.get("source") != "live_device_scan"
            ):
                raise ValueError("RetroArch requires a current, server-resolved XInput binding for each player.")
            self._setup_transaction_bind_physical_identity(
                live_device,
                preference,
                occupied_physical_ids,
                domain_label="RetroArch",
            )
            joystick_index = self._setup_transaction_lookup_boot_slot(
                live_device,
                occupied_indices,
                domain_label="RetroArch",
            )

            profile_id = str(preference.get("profile_id") or "").strip().lower()
            if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", profile_id):
                raise ValueError("RetroArch controller profile identity is invalid.")
            profile = get_profile_details(profile_id)
            if not isinstance(profile, Mapping):
                raise ValueError("RetroArch controller profile is not installed on this cabinet.")
            player_mapping = build_retroarch_player_mapping(
                dict(profile),
                player=player,
                mappings=dict(preference.get("mappings") or {}),
                deadzone=preference.get("deadzone"),
                joystick_index=joystick_index,
            )
            if not isinstance(player_mapping, Mapping) or not player_mapping:
                raise ValueError("RetroArch controller profile produced no native mapping.")
            duplicate_keys = set(mapping) & set(player_mapping)
            if duplicate_keys:
                raise ValueError("RetroArch P1/P2 native mappings overlap.")
            mapping.update(dict(player_mapping))

            profile_path = GAMEPAD_PROFILE_DIR / f"{profile_id}.json"
            if not profile_path.is_file():
                raise ValueError("RetroArch controller profile source is unavailable.")
            source_prefix = f"retroarch:player{player}:profile:{profile_id}"
            source_digests[f"{source_prefix}:bytes"] = hashlib.sha256(
                profile_path.read_bytes()
            ).hexdigest()
            source_digests[f"{source_prefix}:normalized"] = self._stable_hash(dict(profile))

        domain = self._domain_for_preview("retroarch")
        entry = self._build_auto_configure_plan_entry(
            domain,
            {},
            user_profile_id=user_profile_id,
            mapping_override=mapping,
        )
        status = str(entry.get("status") or "").strip().lower()
        if status not in {"ready", "unchanged"}:
            raise ValueError(str(entry.get("reason") or "RetroArch native plan is not apply-ready."))
        managed_files = entry.get("managed_files")
        if not isinstance(managed_files, list) or not managed_files:
            raise ValueError("RetroArch native plan has no exact rollback target set.")
        entry["adapter"] = self.SETUP_TRANSACTION_CERTIFIED_APPLY_CONTRACTS[
            "retroarch"
        ][0]

        return {
            "lane": {
                "domain_id": "retroarch",
                "status": status,
                "players": selected_players,
                "requested_players": selected_players,
                "certified_players": [1, 2],
                "planned_players": selected_players,
                "rollback_ready": True,
                "adapter_entry": entry,
                "mapping": mapping,
            },
            "source_digests": source_digests,
        }

    def _setup_transaction_compile_dolphin_lane(
        self,
        *,
        user_profile_id: str,
        players: List[Dict[str, Any]],
        resolved_roster: List[Dict[str, Any]],
        preference_document: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Compile native Dolphin GCPad1/GCPad2 intent from live roster evidence."""

        if preference_document.get("schema") != "console_wizard_gamepad_preferences.v3":
            raise ValueError("Dolphin setup requires a validated preference-v3 draft.")
        draft_by_player = self._setup_rows_by_player(
            players,
            "setup draft",
            domain_label="Dolphin",
        )
        preference_by_player = self._setup_rows_by_player(
            preference_document.get("players"),
            "preference-v3 draft",
            domain_label="Dolphin",
        )
        roster_by_player = self._setup_rows_by_player(
            resolved_roster,
            "live controller roster",
            domain_label="Dolphin",
        )
        if set(draft_by_player) != set(preference_by_player) or set(draft_by_player) != set(roster_by_player):
            raise ValueError("Dolphin setup players do not match the verified live roster.")
        if set(draft_by_player) != {1, 2}:
            raise ValueError("Dolphin native certification requires distinct live P1 and P2 controllers.")

        mapping: Dict[str, Any] = {}
        source_digests: Dict[str, str] = {}
        occupied_indices: set[int] = set()
        occupied_physical_ids: set[str] = set()
        selected_players = sorted(draft_by_player)
        for player in selected_players:
            draft = draft_by_player[player]
            preference = preference_by_player[player]
            if any(
                draft.get(key) != preference.get(key)
                for key in ("profile_id", "mappings", "deadzone", "calibration")
            ):
                raise ValueError("Dolphin setup changed after preference-v3 compilation.")

            live_device = roster_by_player[player].get("live_device")
            if not isinstance(live_device, Mapping):
                raise ValueError("Dolphin setup is missing a verified live controller binding.")
            if (
                str(live_device.get("interface") or "").strip().casefold() != "xinput"
                or live_device.get("xinput") is not True
                or live_device.get("connected") is not True
                or live_device.get("source") != "live_device_scan"
            ):
                raise ValueError("Dolphin requires a current, server-resolved XInput binding for each player.")
            self._setup_transaction_bind_physical_identity(
                live_device,
                preference,
                occupied_physical_ids,
                domain_label="Dolphin",
            )
            joystick_index = self._setup_transaction_lookup_boot_slot(
                live_device,
                occupied_indices,
                domain_label="Dolphin",
            )

            profile_id = str(preference.get("profile_id") or "").strip().lower()
            if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", profile_id):
                raise ValueError("Dolphin controller profile identity is invalid.")
            profile = get_profile_details(profile_id)
            if not isinstance(profile, Mapping):
                raise ValueError("Dolphin controller profile is not installed on this cabinet.")
            player_mapping = build_dolphin_native_player_mapping(
                player=player,
                mappings=dict(preference.get("mappings") or {}),
                deadzone=preference.get("deadzone"),
                joystick_index=joystick_index,
            )
            if not isinstance(player_mapping, Mapping) or not player_mapping:
                raise ValueError("Dolphin controller profile produced no native mapping.")
            duplicate_keys = set(mapping) & set(player_mapping)
            if duplicate_keys:
                raise ValueError("Dolphin P1/P2 native mappings overlap.")
            mapping.update(dict(player_mapping))

            profile_path = GAMEPAD_PROFILE_DIR / f"{profile_id}.json"
            if not profile_path.is_file():
                raise ValueError("Dolphin controller profile source is unavailable.")
            source_prefix = f"dolphin:player{player}:profile:{profile_id}"
            source_digests[f"{source_prefix}:bytes"] = hashlib.sha256(
                profile_path.read_bytes()
            ).hexdigest()
            source_digests[f"{source_prefix}:normalized"] = self._stable_hash(dict(profile))

        domain = self._domain_for_preview("dolphin")
        entry = self._build_auto_configure_plan_entry(
            domain,
            {},
            user_profile_id=user_profile_id,
            mapping_override=mapping,
        )
        status = str(entry.get("status") or "").strip().lower()
        if status not in {"ready", "unchanged"}:
            raise ValueError(str(entry.get("reason") or "Dolphin native plan is not apply-ready."))

        canonical_hint = self._live_candidate_hints("dolphin")[0]
        canonical_target = (self.drive_root / canonical_hint).resolve()
        entry_target = Path(str(entry.get("target_file") or ""))
        if not entry_target.is_absolute():
            entry_target = self.drive_root / entry_target
        if self._path_key(entry_target) != self._path_key(canonical_target):
            raise ValueError("Dolphin native setup requires the canonical installed 2412 configuration target.")
        managed_files = entry.get("managed_files")
        if not isinstance(managed_files, list) or len(managed_files) != 2:
            raise ValueError("Dolphin native plan must snapshot GCPadNew.ini and Dolphin.ini together.")
        managed_paths = []
        for raw_path in managed_files:
            managed_path = Path(str(raw_path))
            if not managed_path.is_absolute():
                managed_path = self.drive_root / managed_path
            managed_paths.append(managed_path)
        expected_paths = {self._path_key(canonical_target), self._path_key(canonical_target.parent / "Dolphin.ini")}
        if {self._path_key(path) for path in managed_paths} != expected_paths:
            raise ValueError("Dolphin native plan has an invalid rollback target set.")
        entry["adapter"] = self.SETUP_TRANSACTION_CERTIFIED_APPLY_CONTRACTS[
            "dolphin"
        ][0]

        return {
            "lane": {
                "domain_id": "dolphin",
                "status": status,
                "players": selected_players,
                "requested_players": selected_players,
                "certified_players": [1, 2],
                "planned_players": selected_players,
                "rollback_ready": True,
                "adapter_entry": entry,
                "mapping": mapping,
            },
            "source_digests": source_digests,
        }

    def _setup_transaction_compile_pcsx2_lane(
        self,
        *,
        user_profile_id: str,
        players: List[Dict[str, Any]],
        resolved_roster: List[Dict[str, Any]],
        preference_document: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Compile native PCSX2 Pad1/Pad2 intent from live XInput evidence."""

        if preference_document.get("schema") != "console_wizard_gamepad_preferences.v3":
            raise ValueError("PCSX2 setup requires a validated preference-v3 draft.")
        draft_by_player = self._setup_rows_by_player(
            players,
            "setup draft",
            domain_label="PCSX2",
        )
        preference_by_player = self._setup_rows_by_player(
            preference_document.get("players"),
            "preference-v3 draft",
            domain_label="PCSX2",
        )
        roster_by_player = self._setup_rows_by_player(
            resolved_roster,
            "live controller roster",
            domain_label="PCSX2",
        )
        if set(draft_by_player) != set(preference_by_player) or set(draft_by_player) != set(roster_by_player):
            raise ValueError("PCSX2 setup players do not match the verified live roster.")
        if set(draft_by_player) != {1, 2}:
            raise ValueError("PCSX2 native certification requires distinct live P1 and P2 controllers.")

        native_players: List[Dict[str, Any]] = []
        source_digests: Dict[str, str] = {}
        occupied_indices: set[int] = set()
        occupied_physical_ids: set[str] = set()
        selected_players = sorted(draft_by_player)
        for player in selected_players:
            draft = draft_by_player[player]
            preference = preference_by_player[player]
            if any(
                draft.get(key) != preference.get(key)
                for key in ("profile_id", "mappings", "deadzone", "calibration")
            ):
                raise ValueError("PCSX2 setup changed after preference-v3 compilation.")

            live_device = roster_by_player[player].get("live_device")
            if not isinstance(live_device, Mapping):
                raise ValueError("PCSX2 setup is missing a verified live controller binding.")
            if (
                str(live_device.get("interface") or "").strip().casefold() != "xinput"
                or live_device.get("xinput") is not True
                or live_device.get("connected") is not True
                or live_device.get("source") != "live_device_scan"
            ):
                raise ValueError("PCSX2 requires a current, server-resolved XInput slot from 0 through 3 for each player.")
            self._setup_transaction_bind_physical_identity(
                live_device,
                preference,
                occupied_physical_ids,
                domain_label="PCSX2",
            )
            joystick_index = self._setup_transaction_lookup_boot_slot(
                live_device,
                occupied_indices,
                domain_label="PCSX2",
                allowed=range(4),
            )

            profile_id = str(preference.get("profile_id") or "").strip().lower()
            if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", profile_id):
                raise ValueError("PCSX2 controller profile identity is invalid.")
            profile = get_profile_details(profile_id)
            if not isinstance(profile, Mapping):
                raise ValueError("PCSX2 controller profile is not installed on this cabinet.")
            player_mapping = pcsx2_controller_config.build_pcsx2_native_player_mapping(
                player=player,
                mappings=dict(preference.get("mappings") or {}),
                deadzone=preference.get("deadzone"),
                joystick_index=joystick_index,
            )
            if not isinstance(player_mapping, Mapping) or not player_mapping:
                raise ValueError("PCSX2 controller profile produced no native mapping.")
            native_players.append(dict(player_mapping))

            profile_path = GAMEPAD_PROFILE_DIR / f"{profile_id}.json"
            if not profile_path.is_file():
                raise ValueError("PCSX2 controller profile source is unavailable.")
            source_prefix = f"pcsx2:player{player}:profile:{profile_id}"
            source_digests[f"{source_prefix}:bytes"] = hashlib.sha256(
                profile_path.read_bytes()
            ).hexdigest()
            source_digests[f"{source_prefix}:normalized"] = self._stable_hash(dict(profile))

        mapping = {
            "schema": "pcsx2_native_gamepad_mapping.v1",
            "players": native_players,
        }
        domain = self._domain_for_preview("pcsx2")
        entry = self._build_auto_configure_plan_entry(
            domain,
            {},
            user_profile_id=user_profile_id,
            mapping_override=mapping,
        )
        status = str(entry.get("status") or "").strip().lower()
        if status not in {"ready", "unchanged"}:
            raise ValueError(str(entry.get("reason") or "PCSX2 native plan is not apply-ready."))

        canonical_target = (
            self.drive_root / pcsx2_controller_config.PCSX2_TARGET_RELATIVE_PATH
        ).resolve()
        entry_target = Path(str(entry.get("target_file") or ""))
        if not entry_target.is_absolute():
            entry_target = self.drive_root / entry_target
        if self._path_key(entry_target) != self._path_key(canonical_target):
            raise ValueError("PCSX2 native setup requires the canonical installed configuration target.")
        managed_files = entry.get("managed_files")
        if not isinstance(managed_files, list) or len(managed_files) != 1:
            raise ValueError("PCSX2 native plan must snapshot exactly one canonical configuration file.")
        managed_path = Path(str(managed_files[0]))
        if not managed_path.is_absolute():
            managed_path = self.drive_root / managed_path
        if self._path_key(managed_path) != self._path_key(canonical_target):
            raise ValueError("PCSX2 native plan has an invalid rollback target set.")
        entry["adapter"] = self.SETUP_TRANSACTION_CERTIFIED_APPLY_CONTRACTS[
            "pcsx2"
        ][0]

        return {
            "lane": {
                "domain_id": "pcsx2",
                "status": status,
                "players": selected_players,
                "requested_players": selected_players,
                "certified_players": [1, 2],
                "planned_players": selected_players,
                "rollback_ready": True,
                "adapter_entry": entry,
                "mapping": mapping,
            },
            "source_digests": source_digests,
        }

    def _setup_transaction_compile_cemu_lane(
        self,
        *,
        user_profile_id: str,
        players: List[Dict[str, Any]],
        resolved_roster: List[Dict[str, Any]],
        preference_document: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Compile one server-owned native Cemu controller0/controller1 pair."""

        if preference_document.get("schema") != "console_wizard_gamepad_preferences.v3":
            raise ValueError("Cemu setup requires a validated preference-v3 draft.")
        draft_by_player = self._setup_rows_by_player(
            players,
            "setup draft",
            domain_label="Cemu",
        )
        preference_by_player = self._setup_rows_by_player(
            preference_document.get("players"),
            "preference-v3 draft",
            domain_label="Cemu",
        )
        roster_by_player = self._setup_rows_by_player(
            resolved_roster,
            "live controller roster",
            domain_label="Cemu",
        )
        if set(draft_by_player) != set(preference_by_player) or set(draft_by_player) != set(roster_by_player):
            raise ValueError("Cemu setup players do not match the verified live roster.")
        if set(draft_by_player) != {1, 2}:
            raise ValueError("Cemu native certification requires distinct live P1 and P2 controllers.")

        mapping_intent_by_player: Dict[int, Dict[str, Any]] = {}
        source_digests: Dict[str, str] = {}
        occupied_indices: set[int] = set()
        occupied_device_ids: set[str] = set()
        occupied_physical_ids: set[str] = set()
        for player in (1, 2):
            draft = draft_by_player[player]
            preference = preference_by_player[player]
            if any(
                draft.get(key) != preference.get(key)
                for key in ("profile_id", "mappings", "deadzone", "calibration")
            ):
                raise ValueError("Cemu setup changed after preference-v3 compilation.")

            live_device = roster_by_player[player].get("live_device")
            if not isinstance(live_device, Mapping):
                raise ValueError("Cemu setup is missing a verified live controller binding.")
            device_id = str(live_device.get("device_id") or "").strip()
            if (
                not device_id
                or str(live_device.get("interface") or "").strip().casefold() != "xinput"
                or live_device.get("xinput") is not True
                or live_device.get("connected") is not True
                or live_device.get("source") != "live_device_scan"
            ):
                raise ValueError(
                    "Cemu requires a current, server-resolved XInput slot from 0 through 3 for each player."
                )
            if device_id in occupied_device_ids:
                raise ValueError("Cemu P1 and P2 must use distinct live controller identities.")
            occupied_device_ids.add(device_id)
            self._setup_transaction_bind_physical_identity(
                live_device,
                preference,
                occupied_physical_ids,
                domain_label="Cemu",
            )
            joystick_index = self._setup_transaction_lookup_boot_slot(
                live_device,
                occupied_indices,
                domain_label="Cemu",
                allowed=range(4),
            )

            profile_id = str(preference.get("profile_id") or "").strip().lower()
            if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", profile_id):
                raise ValueError("Cemu controller profile identity is invalid.")
            profile = get_profile_details(profile_id)
            if not isinstance(profile, Mapping):
                raise ValueError("Cemu controller profile is not installed on this cabinet.")
            canonical = normalize_to_canonical_gamepad_mapping(
                {**dict(preference), "version": 3},
                dict(profile),
            )
            canonical.pop("generated_at", None)
            canonical_players = canonical.get("players")
            if not isinstance(canonical_players, list) or len(canonical_players) != 1:
                raise ValueError("Cemu controller profile produced an invalid canonical mapping.")
            canonical_player = canonical_players[0]
            if not isinstance(canonical_player, dict):
                raise ValueError("Cemu controller profile produced an invalid canonical player mapping.")
            canonical_player["player_index"] = player
            canonical_player["player_label"] = f"Player {player}"
            canonical["controller_binding"] = {
                "api": "XInput",
                "slot": joystick_index,
                "source": "live_device_scan",
                "connected": True,
            }
            mapping_intent_by_player[player] = canonical

            profile_path = GAMEPAD_PROFILE_DIR / f"{profile_id}.json"
            if not profile_path.is_file():
                raise ValueError("Cemu controller profile source is unavailable.")
            source_prefix = f"cemu:player{player}:profile:{profile_id}"
            source_digests[f"{source_prefix}:bytes"] = hashlib.sha256(
                profile_path.read_bytes()
            ).hexdigest()
            source_digests[f"{source_prefix}:normalized"] = self._stable_hash(dict(profile))

        try:
            pair_resolution = resolve_cemu_native_controller_profile_pair(self.drive_root)
        except Exception as exc:
            raise ValueError(
                f"Cemu native profile discovery failed: {type(exc).__name__}."
            ) from exc
        if (
            pair_resolution.get("status") != "ready"
            or pair_resolution.get("settings_xml_targeted") is not False
        ):
            reason = next(iter(pair_resolution.get("blockers") or []), None)
            raise ValueError(str(reason or "Cemu native controller0/controller1 pair is not ready."))
        profile_rows = pair_resolution.get("profiles")
        if not isinstance(profile_rows, list) or len(profile_rows) != 2:
            raise ValueError("Cemu native setup requires exactly controller0.xml and controller1.xml.")
        rows_by_player = {
            row.get("player"): row
            for row in profile_rows
            if isinstance(row, Mapping)
        }
        if set(rows_by_player) != {1, 2}:
            raise ValueError("Cemu native setup requires exactly controller0.xml and controller1.xml.")

        current_xml_by_player: Dict[int, str] = {}
        expected_sha256_by_profile: Dict[str, str] = {}
        managed_files: List[str] = []
        for player, expected_profile_id in ((1, "controller0.xml"), (2, "controller1.xml")):
            row = rows_by_player[player]
            profile_id = str(row.get("profile_id") or "").casefold()
            relative_path = str(row.get("relative_path") or "").replace("\\", "/")
            if profile_id != expected_profile_id or not relative_path:
                raise ValueError("Cemu native profile resolution did not match the locked P1/P2 contract.")
            target_path = Path(str(row.get("path") or "")).resolve()
            if not self._is_portable_path(target_path):
                raise ValueError("Cemu native profile target resolved outside the arcade root.")
            try:
                raw_bytes = target_path.read_bytes()
                current_xml_by_player[player] = raw_bytes.decode("utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                raise ValueError(
                    f"Cemu {expected_profile_id} could not be read as UTF-8 XML."
                ) from exc
            digest = hashlib.sha256(raw_bytes).hexdigest()
            expected_sha256_by_profile[expected_profile_id] = digest
            source_digests[f"cemu:{expected_profile_id}:bytes"] = digest
            managed_files.append(relative_path)

        try:
            pair_preview = render_canonical_to_cemu_profile_pair_preview(
                current_xml_by_player,
                mapping_intent_by_player,
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Cemu native pair preview is blocked: {exc}") from exc
        preview_status = str(pair_preview.get("status") or "").strip().lower()
        if preview_status not in {"preview_ready", "no_changes"}:
            raise ValueError("Cemu native pair preview is not apply-ready.")
        status = "ready" if preview_status == "preview_ready" else "unchanged"
        proposed_sha256_by_profile = {
            str(row.get("profile_id")): str((row.get("preview") or {}).get("proposed_hash") or "")
            for row in pair_preview.get("profiles") or []
            if isinstance(row, Mapping)
        }
        if (
            set(proposed_sha256_by_profile) != {"controller0.xml", "controller1.xml"}
            or any(not re.fullmatch(r"[a-f0-9]{64}", digest) for digest in proposed_sha256_by_profile.values())
        ):
            raise ValueError("Cemu native pair preview omitted an exact proposed profile hash.")

        entry = {
            "emulator": "cemu",
            "display_name": "Cemu",
            "adapter": "cemu_native_profile_pair.v1",
            "status": status,
            "operation": "update" if status == "ready" else "verify",
            "config_format": "xml",
            "target_file": managed_files[0],
            "target_files": list(managed_files),
            "managed_files": list(managed_files),
            "players": [1, 2],
            "has_changes": status == "ready",
            "cemu_pair_preview": pair_preview,
            "expected_sha256_by_profile": expected_sha256_by_profile,
            "proposed_sha256_by_profile": proposed_sha256_by_profile,
            "settings_xml_targeted": False,
            "safety": {
                "server_resolved_targets_only": True,
                "setup_transaction_authorization_required": True,
                "legacy_single_profile_writer_allowed": False,
                "settings_xml_targeted": False,
            },
        }
        return {
            "lane": {
                "domain_id": "cemu",
                "status": status,
                "players": [1, 2],
                "requested_players": [1, 2],
                "certified_players": [1, 2],
                "planned_players": [1, 2],
                "rollback_ready": True,
                "adapter_entry": entry,
                "mapping": {
                    "schema": "cemu_native_profile_pair_dispatch.v1",
                    "players": [1, 2],
                },
            },
            "source_digests": source_digests,
        }

    def _setup_transaction_compile_rpcs3_lane(
        self,
        *,
        user_profile_id: str,
        players: List[Dict[str, Any]],
        resolved_roster: List[Dict[str, Any]],
        preference_document: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Compile a private, receipt-owned RPCS3 native P1/P2 profile plan."""

        process_preflight = self._rpcs3_process_preflight("preview")
        if process_preflight.get("status") != "ready":
            raise ValueError(str(process_preflight.get("reason") or "RPCS3 must be closed."))
        if preference_document.get("schema") != "console_wizard_gamepad_preferences.v3":
            raise ValueError("RPCS3 setup requires a validated preference-v3 draft.")
        draft_by_player = self._setup_rows_by_player(
            players, "setup draft", domain_label="RPCS3"
        )
        preference_by_player = self._setup_rows_by_player(
            preference_document.get("players"),
            "preference-v3 draft",
            domain_label="RPCS3",
        )
        roster_by_player = self._setup_rows_by_player(
            resolved_roster, "live controller roster", domain_label="RPCS3"
        )
        if (
            set(draft_by_player) != set(preference_by_player)
            or set(draft_by_player) != set(roster_by_player)
        ):
            raise ValueError("RPCS3 setup players do not match the verified live roster.")
        if set(draft_by_player) != {1, 2}:
            raise ValueError("RPCS3 native certification requires distinct live P1 and P2 controllers.")

        native_players: List[Dict[str, Any]] = []
        source_digests: Dict[str, str] = {}
        occupied_slots: set[int] = set()
        occupied_devices: set[str] = set()
        occupied_physical_ids: set = set()
        for player in (1, 2):
            draft = draft_by_player[player]
            preference = preference_by_player[player]
            if any(
                draft.get(key) != preference.get(key)
                for key in ("profile_id", "mappings", "deadzone", "calibration")
            ):
                raise ValueError("RPCS3 setup changed after preference-v3 compilation.")

            live_device = roster_by_player[player].get("live_device")
            if not isinstance(live_device, Mapping):
                raise ValueError("RPCS3 setup is missing a verified live controller binding.")
            device_id = str(live_device.get("device_id") or "").strip()
            if (
                not device_id
                or str(live_device.get("interface") or "").strip().casefold()
                not in {"xinput", "xinput_native"}
                or live_device.get("xinput") is not True
                or live_device.get("connected") is not True
                or live_device.get("source") != "live_device_scan"
            ):
                raise ValueError(
                    "RPCS3 requires a current, server-resolved XInput slot from 0 through 3 for each player."
                )
            if device_id in occupied_devices:
                raise ValueError("RPCS3 P1 and P2 must use distinct live controller identities.")
            occupied_devices.add(device_id)
            self._setup_transaction_bind_physical_identity(
                live_device,
                preference,
                occupied_physical_ids,
                domain_label="RPCS3",
            )
            slot = self._setup_transaction_lookup_boot_slot(
                live_device,
                occupied_slots,
                domain_label="RPCS3",
                allowed=range(4),
            )

            profile_id = str(preference.get("profile_id") or "").strip().lower()
            if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", profile_id):
                raise ValueError("RPCS3 controller profile identity is invalid.")
            profile = get_profile_details(profile_id)
            if not isinstance(profile, Mapping):
                raise ValueError("RPCS3 controller profile is not installed on this cabinet.")
            profile_path = GAMEPAD_PROFILE_DIR / f"{profile_id}.json"
            if not profile_path.is_file():
                raise ValueError("RPCS3 controller profile source is unavailable.")

            config = self._rpcs3_native_player_config(
                preference.get("mappings"), preference.get("deadzone")
            )
            native_players.append({
                "player": player,
                "handler": self.RPCS3_PROFILE_HANDLER,
                "device": f"XInput Pad #{slot + 1}",
                "config": config,
            })
            source_prefix = f"rpcs3:player{player}:profile:{profile_id}"
            source_digests[f"{source_prefix}:bytes"] = hashlib.sha256(
                profile_path.read_bytes()
            ).hexdigest()
            source_digests[f"{source_prefix}:normalized"] = self._stable_hash(dict(profile))

        paths = self._rpcs3_setup_resolve_paths()
        current = {name: path.read_bytes() for name, path in paths.items()}
        proposed_profile = self._rpcs3_render_native_pair_bytes(
            current["profile"], native_players
        )
        stale_keys = self._rpcs3_stale_main_config_keys(paths["config"])
        proposed_config = self._rpcs3_remove_top_level_blocks_bytes(
            current["config"], stale_keys
        )
        proposed = {
            "profile": proposed_profile,
            "active_profiles": current["active_profiles"],
            "config": proposed_config,
        }
        managed_names = ("profile", "active_profiles", "config")
        managed_files = [self._relative_or_none(paths[name]) for name in managed_names]
        if any(not path for path in managed_files):
            raise ValueError("RPCS3 native profile chain resolved outside the arcade root.")
        expected_hashes = {
            str(relative): hashlib.sha256(current[name]).hexdigest()
            for name, relative in zip(managed_names, managed_files)
        }
        proposed_hashes = {
            str(relative): hashlib.sha256(proposed[name]).hexdigest()
            for name, relative in zip(managed_names, managed_files)
        }
        for name, relative in zip(managed_names, managed_files):
            source_digests[f"rpcs3:{name}:bytes"] = expected_hashes[str(relative)]

        changed = any(current[name] != proposed[name] for name in ("profile", "config"))
        entry = {
            "emulator": "rpcs3",
            "display_name": "RPCS3",
            "adapter": self.RPCS3_SETUP_ADAPTER,
            "status": "ready" if changed else "unchanged",
            "operation": "update" if changed else "verify",
            "config_format": "yaml",
            "target_file": managed_files[0],
            "target_files": list(managed_files),
            "managed_files": list(managed_files),
            "players": [1, 2],
            "has_changes": changed,
            "expected_sha256_by_file": expected_hashes,
            "proposed_sha256_by_file": proposed_hashes,
            "stale_config_keys": stale_keys,
            "safety": {
                "server_resolved_targets_only": True,
                "setup_transaction_authorization_required": True,
                "active_profile_chain_read_only": True,
                "legacy_single_player_writer_allowed": False,
            },
        }
        return {
            "lane": {
                "domain_id": "rpcs3",
                "status": entry["status"],
                "players": [1, 2],
                "requested_players": [1, 2],
                "certified_players": [1, 2],
                "planned_players": [1, 2],
                "rollback_ready": True,
                "adapter_entry": entry,
                "mapping": {
                    "schema": self.RPCS3_SETUP_MAPPING_SCHEMA,
                    "players": native_players,
                },
            },
            "source_digests": source_digests,
        }

    def _setup_transaction_compile_ppsspp_lane(
        self,
        *,
        user_profile_id: str,
        players: List[Dict[str, Any]],
        resolved_roster: List[Dict[str, Any]],
        preference_document: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Compile PPSSPP's native, XInput-slot-bound P1 control mapping."""

        del user_profile_id
        try:
            preference = gamepad_prefs.validate_gamepad_preferences_v3(
                preference_document
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "PPSSPP setup requires a validated preference-v3 draft."
            ) from exc
        draft_by_player = self._setup_rows_by_player(
            players,
            "setup draft",
            domain_label="PPSSPP",
        )
        preference_by_player = self._setup_rows_by_player(
            preference.get("players"),
            "preference-v3 draft",
            domain_label="PPSSPP",
        )
        roster_by_player = self._setup_rows_by_player(
            resolved_roster,
            "automatic live controller roster",
            domain_label="PPSSPP",
        )
        if (
            set(draft_by_player) != {1, 2}
            or set(preference_by_player) != {1, 2}
            or set(roster_by_player) != {1, 2}
        ):
            raise ValueError(
                "PPSSPP automatic setup requires the verified P1/P2 Golden controller roster."
            )

        occupied_physical_ids: set[str] = set()
        for player in (1, 2):
            draft = draft_by_player[player]
            saved = preference_by_player[player]
            roster_row = roster_by_player[player]
            live_device = roster_row.get("live_device")
            binding = saved.get("device_binding")
            if (
                any(
                    draft.get(key) != saved.get(key)
                    for key in ("profile_id", "mappings", "deadzone", "calibration")
                )
                or draft.get("profile_id") != self.AUTOMATIC_PROFILE_ID
                or not isinstance(live_device, Mapping)
                or draft.get("device_id") != live_device.get("device_id")
                or not isinstance(binding, Mapping)
                or binding.get("source") != "live_device_scan"
                or binding.get("interface") != live_device.get("interface")
                or binding.get("xinput") is not True
                or binding.get("physical_device_id")
                != live_device.get("physical_device_id")
            ):
                raise ValueError(
                    "PPSSPP setup changed after automatic preference-v3 compilation."
                )
            self._setup_transaction_bind_physical_identity(
                live_device,
                saved,
                occupied_physical_ids,
                domain_label="PPSSPP",
            )

        process = self._setup_transaction_process_preflight("ppsspp", "preview")
        if process.get("status") != "ready":
            raise ValueError(str(process.get("reason") or "PPSSPP process state is unknown."))

        identity = self._ppsspp_live_xinput_proof(resolved_roster)
        runtime = self._ppsspp_setup_resolve_runtime()
        p1 = preference_by_player[1]
        profile_id = str(p1.get("profile_id") or "").strip().lower()
        profile = get_profile_details(profile_id)
        profile_path = GAMEPAD_PROFILE_DIR / f"{profile_id}.json"
        if not isinstance(profile, Mapping) or not profile_path.is_file():
            raise ValueError("PPSSPP's P1 controller profile is not installed.")
        try:
            profile_bytes = profile_path.read_bytes()
        except OSError as exc:
            raise ValueError("PPSSPP's P1 controller profile could not be read.") from exc

        current = runtime["config_bytes"]
        proposed = self._ppsspp_render_native_p1_bytes(current, identity["slot"])
        relative = runtime["relative"]
        current_hash = hashlib.sha256(current).hexdigest()
        proposed_hash = hashlib.sha256(proposed).hexdigest()
        changed = current != proposed
        identity_digest = identity["identity_digest"]
        entry = {
            "emulator": "ppsspp",
            "display_name": "PPSSPP",
            "adapter": self.PPSSPP_SETUP_ADAPTER,
            "status": "ready" if changed else "unchanged",
            "operation": "update" if changed else "verify",
            "config_format": "ini",
            "target_file": relative,
            "target_files": [relative],
            "managed_files": [relative],
            "players": [1],
            "has_changes": changed,
            "expected_sha256_by_file": {relative: current_hash},
            "proposed_sha256_by_file": {relative: proposed_hash},
            "build_proof": {"executable_sha256": runtime["exe_sha256"]},
            "safety": {
                "server_resolved_targets_only": True,
                "server_resolved_live_devices_only": True,
                "automatic_topology_exclusion_required": True,
                "setup_transaction_authorization_required": True,
                "legacy_generic_writer_allowed": False,
            },
        }
        return {
            "lane": {
                "domain_id": "ppsspp",
                "status": entry["status"],
                "players": [1],
                "requested_players": [1, 2],
                "certified_players": [1],
                "planned_players": [1],
                "rollback_ready": True,
                "adapter_entry": entry,
                "mapping": {
                    "schema": self.PPSSPP_SETUP_MAPPING_SCHEMA,
                    "players": [{"player": 1, "identity_digest": identity_digest}],
                },
            },
            "source_digests": {
                "ppsspp:controls.ini:bytes": current_hash,
                "ppsspp:executable:bytes": runtime["exe_sha256"],
                f"ppsspp:player1:profile:{profile_id}:bytes": hashlib.sha256(
                    profile_bytes
                ).hexdigest(),
                f"ppsspp:player1:profile:{profile_id}:normalized": self._stable_hash(
                    dict(profile)
                ),
                "ppsspp:player1:automatic_identity": identity_digest,
            },
        }

    def _ppsspp_live_xinput_proof(self, resolved_roster: Any) -> Dict[str, Any]:
        """Prove one PPSSPP XInput slot from the server's automatic topology."""

        if not isinstance(resolved_roster, list) or len(resolved_roster) != 2:
            raise ValueError("PPSSPP requires a fresh automatic P1/P2 controller roster.")
        identities: List[Dict[str, Any]] = []
        occupied_slots: set[int] = set()
        occupied_ids: set[str] = set()
        occupied_physical_ids: set[str] = set()
        digest_fields = (
            "binding_digest",
            "roster_digest",
            "source_policy_digest",
            "topology_digest",
        )
        for expected_player, row in enumerate(resolved_roster, start=1):
            device = row.get("live_device") if isinstance(row, Mapping) else None
            evidence = row.get("binding_evidence") if isinstance(row, Mapping) else None
            slot = device.get("joystick_index") if isinstance(device, Mapping) else None
            device_id = device.get("device_id") if isinstance(device, Mapping) else None
            physical_id = str(
                device.get("physical_device_id") if isinstance(device, Mapping) else ""
            )
            # A session slot projection is never accepted as identity: PPSSPP
            # compiles only from the controlled physical P1/P2 proof.
            is_controlled_presence = (
                isinstance(device, Mapping)
                and device.get("identity_contract") == "controller_identity.v1"
                and self.CONTROLLER_PHYSICAL_ID_RE.fullmatch(physical_id) is not None
                and self.CONTROLLER_INTERFACE_ID_RE.fullmatch(
                    str(device.get("controller_interface_id") or "")
                )
                is not None
                and device.get("identity_quality") in {"stable", "port_bound"}
            )
            if (
                not isinstance(row, Mapping)
                or row.get("player") != expected_player
                or not isinstance(device, _ResolvedLiveDevice)
                or not is_controlled_presence
                or physical_id in occupied_physical_ids
                or device.get("source") != "live_device_scan"
                or device.get("controller_domain") != "controller_wizard"
                or str(device.get("interface") or "").casefold() != "xinput"
                or device.get("xinput") is not True
                or device.get("connected") is not True
                or type(slot) is not int
                or slot not in range(4)
                or not isinstance(device_id, str)
                or not device_id
                or slot in occupied_slots
                or device_id in occupied_ids
                or not isinstance(evidence, Mapping)
                or evidence.get("source") != "live_device_scan"
                or evidence.get("ownership_proof") != "chuck_topology_exclusion"
                or evidence.get("controller_domain") != "controller_wizard"
                or evidence.get("binding_contract") != self.AUTOMATIC_BINDING_CONTRACT
                or evidence.get("roster_contract") != self.AUTOMATIC_ROSTER_CONTRACT
                or evidence.get("roster_method") != self.AUTOMATIC_ROSTER_METHOD
                or evidence.get("physical_identity_joined") is not False
                or any(
                    self.CONTROLLER_BINDING_DIGEST_RE.fullmatch(
                        str(evidence.get(field) or "")
                    ) is None
                    for field in digest_fields
                )
            ):
                raise ValueError(
                    "PPSSPP requires controller_native_slot_roster.v1 and "
                    "controller_runtime_slot_binding.v1 evidence."
                )
            occupied_slots.add(slot)
            occupied_ids.add(device_id)
            occupied_physical_ids.add(physical_id)
            identities.append({
                "player": expected_player,
                "physical_device_id": physical_id,
                "device_id": device_id,
                "slot": slot,
                "binding_digest": evidence["binding_digest"],
                "roster_digest": evidence["roster_digest"],
                "source_policy_digest": evidence["source_policy_digest"],
                "topology_digest": evidence["topology_digest"],
            })
        p1 = identities[0]
        return {
            "slot": p1["slot"],
            "identity_digest": self._stable_hash({
                "schema": self.PPSSPP_SETUP_MAPPING_SCHEMA,
                "physical_device_id": p1["physical_device_id"],
                "player": p1["player"],
                "binding_digest": p1["binding_digest"],
                "roster_digest": p1["roster_digest"],
                "source_policy_digest": p1["source_policy_digest"],
                "topology_digest": p1["topology_digest"],
            }),
        }

    def _ppsspp_setup_resolve_runtime(
        self,
        adapter_entry: Optional[Mapping[str, Any]] = None,
        *,
        held_executable_sha256: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Resolve the single certified PPSSPP Gold v1.18.1 controller target."""

        expected = Path(os.path.abspath(str(self.drive_root / self.PPSSPP_SETUP_TARGET_RELATIVE)))
        existing: Dict[str, Path] = {}
        for candidate in self._live_candidate_hints("ppsspp"):
            resolved = self._resolve_live_candidate_hint(candidate)
            if resolved is None or not resolved.is_file():
                continue
            warning = _native_pair_reparse_path_warning(
                self.drive_root,
                resolved,
                source="ppsspp_setup_target",
                allow_missing_components=False,
            )
            if warning is not None:
                raise ValueError("PPSSPP target path contains an unsafe reparse point.")
            absolute = Path(os.path.abspath(str(resolved)))
            existing[self._path_key(absolute)] = absolute
        if len(existing) != 1 or set(existing) != {self._path_key(expected)}:
            raise ValueError(
                "PPSSPP must have exactly one certified controls.ini target."
            )
        config = next(iter(existing.values()))
        if (
            not self._is_portable_path(config)
            or not is_allowed_file(config, self.drive_root, self.sanctioned_paths)
        ):
            raise ValueError("PPSSPP controls.ini is outside Wizard's sanctioned paths.")

        exe = Path(os.path.abspath(str(self.drive_root / self.PPSSPP_SETUP_EXE_RELATIVE)))
        alternate = Path(
            os.path.abspath(str(self.drive_root / self.PPSSPP_SETUP_ALTERNATE_EXE_RELATIVE))
        )
        if alternate.is_file() or (
            held_executable_sha256 is None and not exe.is_file()
        ):
            raise ValueError(
                "PPSSPP requires exactly the certified PPSSPPWindows64.exe build."
            )
        runtime_paths = [("ppsspp_setup_target", config)]
        if held_executable_sha256 is None:
            runtime_paths.append(("ppsspp_setup_executable", exe))
        for source, path in runtime_paths:
            warning = _native_pair_reparse_path_warning(
                self.drive_root,
                path,
                source=source,
                allow_missing_components=False,
            )
            if warning is not None:
                raise ValueError("PPSSPP runtime path contains an unsafe reparse point.")

        try:
            config_bytes = config.read_bytes()
            exe_bytes = exe.read_bytes() if held_executable_sha256 is None else None
        except OSError as exc:
            raise ValueError("PPSSPP controller source or certified build could not be read.") from exc
        self._ppsspp_control_mapping_rows(config_bytes)
        if held_executable_sha256 is None:
            if exe_bytes is None:  # pragma: no cover - narrowed by the branch above
                raise ValueError("PPSSPP certified build proof is missing.")
            exe_sha256 = hashlib.sha256(exe_bytes).hexdigest()
        else:
            exe_sha256 = str(held_executable_sha256).strip().lower()
            if self.CONTROLLER_BINDING_DIGEST_RE.fullmatch(exe_sha256) is None:
                raise ValueError("PPSSPP held executable proof is invalid.")
        if exe_sha256 != self.PPSSPP_CERTIFIED_EXE_SHA256:
            raise ValueError("PPSSPP executable changed after v1.18.1 certification.")
        config_sha256 = hashlib.sha256(config_bytes).hexdigest()
        relative = self.PPSSPP_SETUP_TARGET_RELATIVE.as_posix()
        if adapter_entry is not None:
            expected_files = [relative]
            expected_hashes = adapter_entry.get("expected_sha256_by_file")
            build_proof = adapter_entry.get("build_proof")
            if (
                adapter_entry.get("adapter") != self.PPSSPP_SETUP_ADAPTER
                or adapter_entry.get("target_file") != relative
                or adapter_entry.get("target_files") != expected_files
                or adapter_entry.get("managed_files") != expected_files
                or expected_hashes != {relative: config_sha256}
                or not isinstance(build_proof, Mapping)
                or set(build_proof) != {"executable_sha256"}
                or build_proof.get("executable_sha256") != exe_sha256
            ):
                raise ValueError("PPSSPP source, target, or build changed after preview.")
        return {
            "config": config,
            "exe": exe,
            "relative": relative,
            "config_bytes": config_bytes,
            "config_sha256": config_sha256,
            "exe_sha256": exe_sha256,
        }

    @staticmethod
    def _ppsspp_line_parts(line: str) -> Tuple[str, str]:
        for ending in ("\r\n", "\n", "\r"):
            if line.endswith(ending):
                return line[: -len(ending)], ending
        return line, ""

    def _ppsspp_control_mapping_rows(
        self,
        payload: bytes,
    ) -> Tuple[List[str], int, int, Dict[str, List[str]], str, bool]:
        bom = payload.startswith(b"\xef\xbb\xbf")
        try:
            text = payload[3:].decode("utf-8") if bom else payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("PPSSPP controls.ini is not valid UTF-8.") from exc
        lines = text.splitlines(keepends=True)
        sections: List[Tuple[int, str]] = []
        for index, line in enumerate(lines):
            body, _ending = self._ppsspp_line_parts(line)
            match = re.fullmatch(r"\s*\[([^\]]+)\]\s*", body)
            if match:
                sections.append((index, match.group(1).strip().casefold()))
        control_sections = [index for index, name in sections if name == "controlmapping"]
        if len(control_sections) != 1:
            raise ValueError("PPSSPP controls.ini must contain exactly one [ControlMapping].")
        start = control_sections[0]
        end = next((index for index, _name in sections if index > start), len(lines))
        managed_by_fold = {key.casefold(): key for key in self.PPSSPP_SETUP_MANAGED_KEYS}
        rows: Dict[str, List[str]] = {key: [] for key in self.PPSSPP_SETUP_MANAGED_KEYS}
        for line in lines[start + 1 : end]:
            body, _ending = self._ppsspp_line_parts(line)
            stripped = body.strip()
            if not stripped or stripped.startswith(("#", ";", "//")) or "=" not in body:
                continue
            raw_key, raw_value = body.split("=", 1)
            canonical = managed_by_fold.get(raw_key.strip().casefold())
            if canonical is not None:
                rows[canonical].append(raw_value.strip())
        newline = "\r\n" if any(line.endswith("\r\n") for line in lines) else "\n"
        return lines, start, end, rows, newline, bom

    def _ppsspp_native_control_values(self, slot: int) -> Dict[str, str]:
        if type(slot) is not int or slot not in range(4):
            raise ValueError("PPSSPP XInput user slot must be from zero through three.")
        device_id = 20 + slot
        values = {
            key: f"{device_id}-{code}"
            for key, code in self.PPSSPP_SETUP_CONTROL_CODES.items()
        }
        values["Pause"] = self.PPSSPP_PAUSE_KEYBOARD_ONLY
        return values

    def _ppsspp_render_native_p1_bytes(self, current: bytes, slot: int) -> bytes:
        values = self._ppsspp_native_control_values(slot)
        lines, start, end, _rows, newline, bom = self._ppsspp_control_mapping_rows(
            current
        )
        managed_by_fold = {key.casefold(): key for key in self.PPSSPP_SETUP_MANAGED_KEYS}
        output = list(lines[: start + 1])
        seen: set[str] = set()
        for line in lines[start + 1 : end]:
            body, ending = self._ppsspp_line_parts(line)
            canonical: Optional[str] = None
            if "=" in body and not body.lstrip().startswith(("#", ";", "//")):
                raw_key, _raw_value = body.split("=", 1)
                canonical = managed_by_fold.get(raw_key.strip().casefold())
            if canonical is None:
                output.append(line)
            elif canonical not in seen:
                output.append(f"{canonical} = {values[canonical]}{ending}")
                seen.add(canonical)

        missing = [key for key in self.PPSSPP_SETUP_MANAGED_KEYS if key not in seen]
        if missing:
            if output:
                body, ending = self._ppsspp_line_parts(output[-1])
                if not ending:
                    output[-1] = body + newline
            at_eof_without_newline = end == len(lines) and (
                not lines or self._ppsspp_line_parts(lines[-1])[1] == ""
            )
            for index, key in enumerate(missing):
                ending = (
                    ""
                    if at_eof_without_newline and index == len(missing) - 1
                    else newline
                )
                output.append(f"{key} = {values[key]}{ending}")
        output.extend(lines[end:])
        encoded = "".join(output).encode("utf-8")
        return (b"\xef\xbb\xbf" + encoded) if bom else encoded

    def _ppsspp_native_readback_matches(self, payload: bytes, slot: int) -> bool:
        try:
            _lines, _start, _end, rows, _newline, _bom = (
                self._ppsspp_control_mapping_rows(payload)
            )
            expected = self._ppsspp_native_control_values(slot)
            return (
                all(rows[key] == [value] for key, value in expected.items())
                and self._ppsspp_render_native_p1_bytes(payload, slot) == payload
            )
        except (TypeError, ValueError):
            return False

    @contextmanager
    def _ppsspp_executable_mutation_gate(self, executable: Path):
        """Hold and hash the certified executable without permitting another open."""

        if os.name != "nt" or not hasattr(ctypes, "WinDLL"):
            raise RuntimeError("PPSSPP launch exclusion is unavailable on this platform.")
        from ctypes import wintypes

        expected = Path(
            os.path.abspath(str(self.drive_root / self.PPSSPP_SETUP_EXE_RELATIVE))
        )
        candidate = Path(os.path.abspath(str(executable)))
        warning = _native_pair_reparse_path_warning(
            self.drive_root,
            candidate,
            source="ppsspp_setup_executable_gate",
            allow_missing_components=False,
        )
        if (
            self._path_key(candidate) != self._path_key(expected)
            or not self._is_portable_path(candidate)
            or warning is not None
        ):
            raise RuntimeError("PPSSPP launch exclusion target is not the certified executable.")

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateFileW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.LPVOID,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.HANDLE,
        ]
        kernel32.CreateFileW.restype = wintypes.HANDLE
        kernel32.ReadFile.argtypes = [
            wintypes.HANDLE,
            wintypes.LPVOID,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            wintypes.LPVOID,
        ]
        kernel32.ReadFile.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        # Share mode zero is the launch-exclusion boundary. The executable proof
        # must therefore come from this handle, never a second pathname open.
        handle = kernel32.CreateFileW(str(candidate), 0x80000000, 0, None, 3, 0x80, None)
        invalid_handle = ctypes.c_void_p(-1).value
        if handle in {None, 0, invalid_handle}:
            raise RuntimeError("PPSSPP launch exclusion could not be acquired.")
        try:
            digest = hashlib.sha256()
            buffer = ctypes.create_string_buffer(1024 * 1024)
            while True:
                bytes_read = wintypes.DWORD(0)
                if not kernel32.ReadFile(
                    handle,
                    buffer,
                    len(buffer),
                    ctypes.byref(bytes_read),
                    None,
                ):
                    raise RuntimeError("PPSSPP held executable could not be verified.")
                if bytes_read.value == 0:
                    break
                digest.update(buffer.raw[: bytes_read.value])
            executable_sha256 = digest.hexdigest()
            if executable_sha256 != self.PPSSPP_CERTIFIED_EXE_SHA256:
                raise ValueError("PPSSPP executable changed before protected apply.")
            yield executable_sha256
        finally:
            kernel32.CloseHandle(handle)

    def _ppsspp_reproduce_apply_plan(
        self,
        adapter_entry: Mapping[str, Any],
        mapping: Mapping[str, Any],
        *,
        held_executable_sha256: Optional[str] = None,
    ) -> Dict[str, Any]:
        native_players = mapping.get("players")
        if (
            mapping.get("schema") != self.PPSSPP_SETUP_MAPPING_SCHEMA
            or not isinstance(native_players, list)
            or len(native_players) != 1
            or not isinstance(native_players[0], Mapping)
            or set(native_players[0]) != {"player", "identity_digest"}
            or native_players[0].get("player") != 1
            or self.CONTROLLER_BINDING_DIGEST_RE.fullmatch(
                str(native_players[0].get("identity_digest") or "")
            ) is None
        ):
            raise ValueError("The confirmed PPSSPP lane has an invalid P1 identity contract.")
        fresh = self.resolve_automatic_live_device_roster()
        fresh_roster = fresh.get("players") if isinstance(fresh, Mapping) else None
        fresh_mode = fresh.get("binding_mode") if isinstance(fresh, Mapping) else None
        if (
            not isinstance(fresh, Mapping)
            or fresh.get("status") != "ready"
            or fresh_mode not in self.AUTOMATIC_ROSTER_MODES
            or (
                fresh_mode == "controlled_presence"
                and (
                    fresh.get("authority_scope") != "controlled_presence"
                    or fresh.get("physical_identity_joined") is not True
                )
            )
            or (
                fresh_mode != "controlled_presence"
                and (
                    fresh.get("authority_scope") != "session_projection"
                    or fresh.get("physical_identity_joined") is True
                )
            )
        ):
            raise ValueError("PPSSPP automatic controller topology could not be re-proven.")
        identity = self._ppsspp_live_xinput_proof(fresh_roster)
        if identity["identity_digest"] != native_players[0]["identity_digest"]:
            raise ValueError("PPSSPP P1 identity changed after preview.")
        runtime = self._ppsspp_setup_resolve_runtime(
            adapter_entry,
            held_executable_sha256=held_executable_sha256,
        )
        current = runtime["config_bytes"]
        proposed = self._ppsspp_render_native_p1_bytes(current, identity["slot"])
        if adapter_entry.get("proposed_sha256_by_file") != {
            runtime["relative"]: hashlib.sha256(proposed).hexdigest()
        }:
            raise ValueError("PPSSPP proposed controller proof changed after preview.")
        return {
            "runtime": runtime,
            "current": current,
            "proposed": proposed,
            "slot": identity["slot"],
            "identity_digest": identity["identity_digest"],
        }

    def _setup_transaction_compile_duckstation_lane(
        self,
        *,
        user_profile_id: str,
        players: List[Dict[str, Any]],
        resolved_roster: List[Dict[str, Any]],
        preference_document: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Compile a receipt-owned DuckStation native SDL P1/P2 plan."""

        del user_profile_id
        if preference_document.get("schema") != "console_wizard_gamepad_preferences.v3":
            raise ValueError("DuckStation setup requires a validated preference-v3 draft.")
        draft_by_player = self._setup_rows_by_player(
            players, "setup draft", domain_label="DuckStation"
        )
        preference_by_player = self._setup_rows_by_player(
            preference_document.get("players"),
            "preference-v3 draft",
            domain_label="DuckStation",
        )
        roster_by_player = self._setup_rows_by_player(
            resolved_roster, "live controller roster", domain_label="DuckStation"
        )
        if (
            set(draft_by_player) != {1, 2}
            or set(preference_by_player) != {1, 2}
            or set(roster_by_player) != {1, 2}
        ):
            raise ValueError(
                "DuckStation native certification requires distinct live P1 and P2 controllers."
            )

        process = self._duckstation_process_state()
        if process.get("running") is not False:
            raise ValueError(
                "DuckStation is running. Close it before previewing controller setup."
                if process.get("running") is True
                else str(
                    process.get("reason")
                    or "DuckStation process state could not be verified."
                )
            )
        runtime = self._duckstation_setup_resolve_runtime()
        binding_proof = self._duckstation_live_binding_proof(
            resolved_roster,
            runtime["sdl3"],
        )
        if binding_proof.get("status") != "ready":
            raise ValueError(
                str(binding_proof.get("reason") or "DuckStation SDL identity is not proven.")
            )
        proof_by_player = {
            row["player"]: row
            for row in binding_proof["players"]
        }

        native_players: List[Dict[str, Any]] = []
        source_digests: Dict[str, str] = {
            "duckstation:settings.ini:bytes": runtime["config_sha256"],
            "duckstation:executable:bytes": runtime["exe_sha256"],
            "duckstation:sdl3:bytes": runtime["sdl3_sha256"],
            "duckstation:portable-marker:bytes": runtime["portable_marker_sha256"],
            "duckstation:sdl3:runtime_devices": binding_proof["runtime_devices_digest"],
        }
        occupied_physical_ids: set = set()
        for player in (1, 2):
            draft = draft_by_player[player]
            preference = preference_by_player[player]
            if any(
                draft.get(key) != preference.get(key)
                for key in ("profile_id", "mappings", "deadzone", "calibration")
            ):
                raise ValueError("DuckStation setup changed after preference-v3 compilation.")

            live_device = roster_by_player[player].get("live_device")
            if not isinstance(live_device, Mapping):
                raise ValueError("DuckStation setup is missing a verified live controller binding.")
            self._setup_transaction_bind_physical_identity(
                live_device,
                preference,
                occupied_physical_ids,
                domain_label="DuckStation",
            )

            profile_id = str(preference.get("profile_id") or "").strip().lower()
            if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", profile_id):
                raise ValueError("DuckStation controller profile identity is invalid.")
            profile = get_profile_details(profile_id)
            profile_path = GAMEPAD_PROFILE_DIR / f"{profile_id}.json"
            if not isinstance(profile, Mapping) or not profile_path.is_file():
                raise ValueError("DuckStation controller profile is not installed on this cabinet.")

            proof = proof_by_player[player]
            values = self._duckstation_native_player_values(
                preference.get("mappings"),
                preference.get("deadzone"),
                native_player_id=proof["native_player_id"],
                controller_mapping=proof["controller_mapping"],
            )
            native_players.append({
                "player": player,
                "native_player_id": proof["native_player_id"],
                "identity_digest": proof["identity_digest"],
                "values": values,
            })
            source_prefix = f"duckstation:player{player}:profile:{profile_id}"
            source_digests[f"{source_prefix}:bytes"] = hashlib.sha256(
                profile_path.read_bytes()
            ).hexdigest()
            source_digests[f"{source_prefix}:normalized"] = self._stable_hash(
                dict(profile)
            )

        current = runtime["config"].read_bytes()
        proposed = self._duckstation_render_native_pair_bytes(current, native_players)
        relative = self._relative_or_none(runtime["config"])
        if not relative:
            raise ValueError("DuckStation settings.ini resolved outside the arcade root.")
        current_hash = hashlib.sha256(current).hexdigest()
        proposed_hash = hashlib.sha256(proposed).hexdigest()
        changed = current != proposed
        entry = {
            "emulator": "duckstation",
            "display_name": "DuckStation",
            "adapter": self.DUCKSTATION_SETUP_ADAPTER,
            "status": "ready" if changed else "unchanged",
            "operation": "update" if changed else "verify",
            "config_format": "ini",
            "target_file": relative,
            "target_files": [relative],
            "managed_files": [relative],
            "players": [1, 2],
            "has_changes": changed,
            "expected_sha256_by_file": {relative: current_hash},
            "proposed_sha256_by_file": {relative: proposed_hash},
            "build_proof": {
                "executable_sha256": runtime["exe_sha256"],
                "sdl3_sha256": runtime["sdl3_sha256"],
                "portable_marker_sha256": runtime["portable_marker_sha256"],
                "runtime_devices_digest": binding_proof["runtime_devices_digest"],
            },
            "safety": {
                "server_resolved_targets_only": True,
                "server_resolved_live_devices_only": True,
                "setup_transaction_authorization_required": True,
                "legacy_keyboard_writer_allowed": False,
            },
        }
        return {
            "lane": {
                "domain_id": "duckstation",
                "status": entry["status"],
                "players": [1, 2],
                "requested_players": [1, 2],
                "certified_players": [1, 2],
                "planned_players": [1, 2],
                "rollback_ready": True,
                "adapter_entry": entry,
                "mapping": {
                    "schema": self.DUCKSTATION_SETUP_MAPPING_SCHEMA,
                    "players": native_players,
                },
            },
            "source_digests": source_digests,
        }

    def _duckstation_setup_resolve_runtime(
        self,
        adapter_entry: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Resolve the one certified DuckStation install without inventing a path."""

        existing: Dict[str, Path] = {}
        for candidate in self._live_candidate_hints("duckstation"):
            resolved = self._resolve_live_candidate_hint(candidate)
            if resolved is not None and resolved.is_file():
                existing[resolved.resolve().as_posix().casefold()] = resolved.resolve()
        if len(existing) != 1:
            raise ValueError(
                "DuckStation must have exactly one installed settings.ini before Wizard can configure it."
            )
        config = next(iter(existing.values()))
        if not self._is_portable_path(config) or not is_allowed_file(
            config, self.drive_root, self.sanctioned_paths
        ):
            raise ValueError("DuckStation settings.ini is outside Wizard's sanctioned paths.")
        exe = config.parent / self.DUCKSTATION_EXE_NAME
        sdl3 = config.parent / self.DUCKSTATION_SDL3_NAME
        portable_marker = config.parent / self.DUCKSTATION_PORTABLE_MARKER_NAME
        if not exe.is_file() or not sdl3.is_file() or not portable_marker.is_file():
            raise ValueError(
                "DuckStation executable, SDL3 runtime, or portable-mode marker is missing."
            )
        exe_sha256 = hashlib.sha256(exe.read_bytes()).hexdigest()
        sdl3_sha256 = hashlib.sha256(sdl3.read_bytes()).hexdigest()
        portable_marker_sha256 = hashlib.sha256(portable_marker.read_bytes()).hexdigest()
        if exe_sha256 != self.DUCKSTATION_CERTIFIED_EXE_SHA256:
            raise ValueError("DuckStation executable changed after native certification.")
        if sdl3_sha256 != self.DUCKSTATION_CERTIFIED_SDL3_SHA256:
            raise ValueError("DuckStation SDL3 runtime changed after native certification.")
        if portable_marker_sha256 != self.DUCKSTATION_EMPTY_SHA256:
            raise ValueError("DuckStation portable-mode marker is not the certified empty marker.")
        relative = self._relative_or_none(config)
        if not relative:
            raise ValueError("DuckStation settings.ini resolved outside the arcade root.")
        config_sha256 = hashlib.sha256(config.read_bytes()).hexdigest()

        if adapter_entry is not None:
            expected_files = [relative]
            if (
                adapter_entry.get("adapter") != self.DUCKSTATION_SETUP_ADAPTER
                or adapter_entry.get("target_file") != relative
                or adapter_entry.get("target_files") != expected_files
                or adapter_entry.get("managed_files") != expected_files
            ):
                raise ValueError("DuckStation native target changed after preview.")
            expected_hashes = adapter_entry.get("expected_sha256_by_file")
            build_proof = adapter_entry.get("build_proof")
            if (
                not isinstance(expected_hashes, Mapping)
                or expected_hashes != {relative: config_sha256}
                or not isinstance(build_proof, Mapping)
                or build_proof.get("executable_sha256") != exe_sha256
                or build_proof.get("sdl3_sha256") != sdl3_sha256
                or build_proof.get("portable_marker_sha256") != portable_marker_sha256
            ):
                raise ValueError("DuckStation source or build proof changed after preview.")
        return {
            "config": config,
            "exe": exe,
            "sdl3": sdl3,
            "portable_marker": portable_marker,
            "config_sha256": config_sha256,
            "exe_sha256": exe_sha256,
            "sdl3_sha256": sdl3_sha256,
            "portable_marker_sha256": portable_marker_sha256,
        }

    def _duckstation_live_binding_proof(
        self,
        resolved_roster: Any,
        sdl3_path: Path,
    ) -> Dict[str, Any]:
        """Correlate fresh server-owned XInput evidence with native SDL3 IDs."""

        if not isinstance(resolved_roster, list) or len(resolved_roster) != 2:
            return {
                "status": "blocked",
                "reason": "DuckStation requires two freshly verified external controllers.",
            }
        try:
            runtime_devices = self._duckstation_sdl_runtime_devices(sdl3_path)
        except Exception as exc:
            return {
                "status": "blocked",
                "reason": f"DuckStation SDL identity could not be verified ({type(exc).__name__}).",
            }
        if not runtime_devices:
            return {
                "status": "blocked",
                "reason": "DuckStation did not report any current native SDL controllers.",
            }

        players: List[Dict[str, Any]] = []
        occupied_native_ids: set[int] = set()
        occupied_runtime_instances: set[int] = set()
        occupied_wizard_instances: set[int] = set()
        for expected_player, row in enumerate(resolved_roster, start=1):
            if not isinstance(row, Mapping) or row.get("player") != expected_player:
                return {
                    "status": "blocked",
                    "reason": "DuckStation P1/P2 controller order is not verified.",
                }
            device = row.get("live_device")
            if not isinstance(device, Mapping):
                return {
                    "status": "blocked",
                    "reason": "DuckStation is missing live controller evidence.",
                }
            live_xinput_slot = device.get("joystick_index")
            private = getattr(device, "_wizard_sdl_identity", None)
            private = private if isinstance(private, Mapping) else {}
            guid = private.get("sdl_guid")
            instance_id = private.get("sdl_instance_id")
            controller_mapping = private.get("sdl_controller_mapping")
            if (
                device.get("connected") is not True
                or device.get("source") != "live_device_scan"
                or str(device.get("interface") or "").strip().casefold() != "xinput"
                or device.get("xinput") is not True
                or type(live_xinput_slot) is not int
                or live_xinput_slot not in range(4)
                or not isinstance(guid, str)
                or self.REDREAM_SDL_GUID_RE.fullmatch(guid) is None
                or type(instance_id) is not int
                or instance_id < 0
                or not isinstance(controller_mapping, Mapping)
            ):
                return {
                    "status": "blocked",
                    "reason": "DuckStation SDL identity is incomplete; re-scan both controllers.",
                }
            normalized_mapping = {
                str(key).strip().lower(): str(value).strip().lower()
                for key, value in controller_mapping.items()
                if isinstance(key, str) and isinstance(value, str)
            }
            if any(
                key not in normalized_mapping
                or self.REDREAM_SDL_BINDING_RE.fullmatch(normalized_mapping[key]) is None
                for key in self.DUCKSTATION_REQUIRED_SDL_BINDINGS
            ):
                return {
                    "status": "blocked",
                    "reason": "DuckStation SDL controller mappings are incomplete or invalid.",
                }
            guid_bytes = bytes.fromhex(guid)
            guid_vendor = int.from_bytes(guid_bytes[4:6], "little")
            guid_product = int.from_bytes(guid_bytes[8:10], "little")
            matches = [
                native
                for native in runtime_devices
                # This is a fresh, server-resolved XInput topology proof. SDL3's
                # player index is the native XInput user slot; saved/client
                # joystick indices never enter this comparison.
                if native.get("native_player_id") == live_xinput_slot
                and native.get("guid") == guid
                and native.get("vendor") == guid_vendor
                and native.get("product") == guid_product
            ]
            if len(matches) != 1:
                return {
                    "status": "blocked",
                    "reason": "DuckStation could not uniquely bind a selected controller to its native SDL player ID.",
                }
            native = matches[0]
            native_id = native["native_player_id"]
            runtime_instance = native["instance_id"]
            if (
                native_id in occupied_native_ids
                or runtime_instance in occupied_runtime_instances
                or instance_id in occupied_wizard_instances
            ):
                return {
                    "status": "blocked",
                    "reason": "DuckStation P1 and P2 resolved to the same native controller.",
                }
            occupied_native_ids.add(native_id)
            occupied_runtime_instances.add(runtime_instance)
            occupied_wizard_instances.add(instance_id)
            identity_digest = self._stable_hash({
                "player": expected_player,
                "device_id": device.get("device_id"),
                "live_xinput_slot": live_xinput_slot,
                "wizard_instance_id": instance_id,
                "runtime": native,
            })
            players.append({
                "player": expected_player,
                "native_player_id": native_id,
                "identity_digest": identity_digest,
                "controller_mapping": normalized_mapping,
            })
        return {
            "status": "ready",
            "players": players,
            "runtime_devices_digest": self._stable_hash(runtime_devices),
        }

    def _duckstation_sdl_runtime_devices(self, sdl3_path: Path) -> List[Dict[str, Any]]:
        """Enumerate a hash-pinned SDL3 copy in an isolated child process."""

        sdl3_bytes = sdl3_path.read_bytes()
        if hashlib.sha256(sdl3_bytes).hexdigest() != self.DUCKSTATION_CERTIFIED_SDL3_SHA256:
            raise RuntimeError("DuckStation SDL3 changed before native enumeration.")
        child = r'''import ctypes,json,sys
class SDLGuid(ctypes.Structure):
    _fields_ = [("data", ctypes.c_uint8 * 16)]
path = sys.argv[1]
dll = ctypes.WinDLL(path, winmode=0x00000900)
flag = 0x00002000
dll.SDL_WasInit.argtypes = [ctypes.c_uint32]
dll.SDL_WasInit.restype = ctypes.c_uint32
dll.SDL_InitSubSystem.argtypes = [ctypes.c_uint32]
dll.SDL_InitSubSystem.restype = ctypes.c_bool
dll.SDL_QuitSubSystem.argtypes = [ctypes.c_uint32]
dll.SDL_GetGamepads.argtypes = [ctypes.POINTER(ctypes.c_int)]
dll.SDL_GetGamepads.restype = ctypes.POINTER(ctypes.c_uint32)
dll.SDL_GetGamepadPlayerIndexForID.argtypes = [ctypes.c_uint32]
dll.SDL_GetGamepadPlayerIndexForID.restype = ctypes.c_int
dll.SDL_GetGamepadNameForID.argtypes = [ctypes.c_uint32]
dll.SDL_GetGamepadNameForID.restype = ctypes.c_char_p
dll.SDL_GetGamepadGUIDForID.argtypes = [ctypes.c_uint32]
dll.SDL_GetGamepadGUIDForID.restype = SDLGuid
dll.SDL_GUIDToString.argtypes = [SDLGuid, ctypes.c_char_p, ctypes.c_int]
dll.SDL_GetGamepadVendorForID.argtypes = [ctypes.c_uint32]
dll.SDL_GetGamepadVendorForID.restype = ctypes.c_uint16
dll.SDL_GetGamepadProductForID.argtypes = [ctypes.c_uint32]
dll.SDL_GetGamepadProductForID.restype = ctypes.c_uint16
dll.SDL_free.argtypes = [ctypes.c_void_p]
initialized = dll.SDL_WasInit(flag) == 0
if initialized and not dll.SDL_InitSubSystem(flag):
    raise RuntimeError("SDL_InitSubSystem failed")
ids = None
rows = []
try:
    count = ctypes.c_int(0)
    ids = dll.SDL_GetGamepads(ctypes.byref(count))
    if count.value < 0 or (count.value and not ids):
        raise RuntimeError("SDL_GetGamepads failed")
    for index in range(count.value):
        instance_id = int(ids[index])
        player_id = int(dll.SDL_GetGamepadPlayerIndexForID(instance_id))
        guid_buffer = ctypes.create_string_buffer(33)
        dll.SDL_GUIDToString(dll.SDL_GetGamepadGUIDForID(instance_id), guid_buffer, 33)
        raw_name = dll.SDL_GetGamepadNameForID(instance_id)
        rows.append({
            "enumeration_index": index,
            "instance_id": instance_id,
            "native_player_id": player_id,
            "guid": guid_buffer.value.decode("ascii", errors="strict").lower(),
            "vendor": int(dll.SDL_GetGamepadVendorForID(instance_id)),
            "product": int(dll.SDL_GetGamepadProductForID(instance_id)),
            "name": raw_name.decode("utf-8", errors="replace").strip() if raw_name else "",
        })
finally:
    if ids:
        dll.SDL_free(ctypes.cast(ids, ctypes.c_void_p))
    if initialized:
        dll.SDL_QuitSubSystem(flag)
print(json.dumps({"schema":"duckstation_sdl3_devices.v1","devices":rows}, separators=(",",":")))
'''
        with tempfile.TemporaryDirectory(prefix="aa-duckstation-sdl-") as temp_dir:
            isolated_sdl3 = Path(temp_dir) / self.DUCKSTATION_SDL3_NAME
            isolated_sdl3.write_bytes(sdl3_bytes)
            completed = subprocess.run(
                [sys.executable, "-I", "-c", child, str(isolated_sdl3)],
                cwd=temp_dir,
                capture_output=True,
                text=True,
                timeout=5.0,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        if completed.returncode != 0:
            raise RuntimeError("DuckStation SDL3 isolated enumeration failed.")
        try:
            payload = json.loads(completed.stdout)
        except (TypeError, json.JSONDecodeError) as exc:
            raise RuntimeError("DuckStation SDL3 returned invalid isolated evidence.") from exc
        if not isinstance(payload, Mapping) or set(payload) != {"schema", "devices"}:
            raise RuntimeError("DuckStation SDL3 returned an invalid evidence envelope.")
        rows = payload.get("devices")
        if payload.get("schema") != "duckstation_sdl3_devices.v1" or not isinstance(rows, list):
            raise RuntimeError("DuckStation SDL3 returned an unsupported evidence schema.")
        required = {
            "enumeration_index", "instance_id", "native_player_id", "guid",
            "vendor", "product", "name",
        }
        for index, row in enumerate(rows):
            if (
                not isinstance(row, Mapping)
                or set(row) != required
                or row.get("enumeration_index") != index
                or any(type(row.get(key)) is not int or row[key] < 0 for key in (
                    "instance_id", "native_player_id", "vendor", "product"
                ))
                or not isinstance(row.get("name"), str)
                or not isinstance(row.get("guid"), str)
                or re.fullmatch(r"[0-9a-f]{32}", row["guid"]) is None
            ):
                raise RuntimeError("DuckStation SDL3 returned invalid controller evidence.")
        native_ids = [row["native_player_id"] for row in rows]
        instance_ids = [row["instance_id"] for row in rows]
        if len(native_ids) != len(set(native_ids)) or len(instance_ids) != len(set(instance_ids)):
            raise RuntimeError("DuckStation SDL3 returned duplicate controller identities.")
        return [dict(row) for row in rows]

    @staticmethod
    @contextmanager
    def _duckstation_executable_mutation_gate(executable: Path):
        """Prevent DuckStation from starting during final write/readback."""

        if os.name != "nt" or not hasattr(ctypes, "WinDLL"):
            raise RuntimeError("DuckStation launch exclusion is unavailable on this platform.")
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateFileW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
        ]
        kernel32.CreateFileW.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        handle = kernel32.CreateFileW(
            str(executable), 0x80000000, 0, None, 3, 0x80, None
        )
        invalid_handle = ctypes.c_void_p(-1).value
        if handle in {None, 0, invalid_handle}:
            raise RuntimeError("DuckStation launch exclusion could not be acquired.")
        try:
            yield
        finally:
            kernel32.CloseHandle(handle)

    def _duckstation_native_player_values(
        self,
        mappings: Any,
        deadzone: Any,
        *,
        native_player_id: int,
        controller_mapping: Mapping[str, str],
    ) -> Dict[str, str]:
        if (
            not isinstance(mappings, Mapping)
            or set(mappings) != set(self.DUCKSTATION_SETUP_GUIDED_KEYS)
        ):
            raise ValueError("DuckStation requires exactly the 16 guided controller mappings.")
        if (
            type(deadzone) not in {int, float}
            or not math.isfinite(float(deadzone))
            or not 0 <= float(deadzone) <= 0.5
        ):
            raise ValueError("DuckStation deadzone must be a finite number from 0 through 0.5.")
        if type(native_player_id) is not int or native_player_id < 0:
            raise ValueError("DuckStation native SDL player identity is invalid.")
        if any(key not in controller_mapping for key in self.DUCKSTATION_REQUIRED_SDL_BINDINGS):
            raise ValueError("DuckStation SDL controller mapping is incomplete.")

        prefix = f"SDL-{native_player_id}/"
        values: Dict[str, str] = {
            "Type": "AnalogController",
            "AnalogDeadzone": f"{float(deadzone):.6f}",
        }
        used_inputs: set[str] = set()
        for logical_key in self.DUCKSTATION_SETUP_GUIDED_KEYS:
            raw_value = mappings[logical_key]
            resolved = self._duckstation_sdl_token_for_captured_input(
                logical_key,
                raw_value,
                controller_mapping,
            )
            if resolved is None:
                raise ValueError(
                    f"DuckStation mapping '{logical_key}' is invalid or unsupported."
                )
            token, evidence_key = resolved
            if evidence_key in used_inputs:
                raise ValueError(
                    "DuckStation guided mappings cannot assign one physical input twice."
                )
            used_inputs.add(evidence_key)
            values[self.DUCKSTATION_SETUP_ACTIONS[logical_key]] = prefix + token
        values.update({
            action: prefix + token
            for action, token in self.DUCKSTATION_FIXED_ANALOG_ACTIONS.items()
        })
        return values

    def _duckstation_sdl_token_for_captured_input(
        self,
        logical_key: str,
        raw_value: Any,
        controller_mapping: Mapping[str, str],
    ) -> Optional[Tuple[str, str]]:
        """Translate one reviewed capture through the live SDL controller map."""

        if type(raw_value) is int:
            raw_binding = f"b{raw_value}"
            semantics = [
                semantic
                for semantic, binding in controller_mapping.items()
                if binding == raw_binding
                and semantic in self.DUCKSTATION_SDL_SEMANTIC_TOKENS
            ]
            if not semantics:
                fallback = self.DUCKSTATION_STANDARD_FALLBACK_SEMANTICS.get(raw_value)
                if fallback and fallback in controller_mapping:
                    semantics = [fallback]
            if len(semantics) != 1:
                return None
            return (
                self.DUCKSTATION_SDL_SEMANTIC_TOKENS[semantics[0]],
                f"button:{raw_value}",
            )

        if not isinstance(raw_value, str) or not raw_value.isascii():
            return None
        captured_axis = re.fullmatch(r"axis-(\d+)-(neg|pos)", raw_value)
        if captured_axis is None or logical_key not in {"up", "down", "left", "right"}:
            return None
        axis_index = int(captured_axis.group(1))
        negative = captured_axis.group(2) == "neg"
        axis_semantics: List[Tuple[str, bool]] = []
        for semantic in ("leftx", "lefty", "rightx", "righty"):
            binding = controller_mapping.get(semantic)
            match = re.fullmatch(r"a(\d+)(~?)", str(binding or ""))
            if match and int(match.group(1)) == axis_index:
                axis_semantics.append((semantic, bool(match.group(2))))
        if len(axis_semantics) != 1:
            return None
        semantic, inverted = axis_semantics[0]
        token_name = {
            "leftx": "LeftX",
            "lefty": "LeftY",
            "rightx": "RightX",
            "righty": "RightY",
        }[semantic]
        effective_negative = negative != inverted
        return (
            ("-" if effective_negative else "+") + token_name,
            f"axis:{raw_value}",
        )

    @classmethod
    def _duckstation_render_native_pair_bytes(
        cls,
        original: bytes,
        players: List[Dict[str, Any]],
    ) -> bytes:
        if not isinstance(original, bytes):
            raise ValueError("DuckStation settings bytes are invalid.")
        if (
            not isinstance(players, list)
            or len(players) != 2
            or any(not isinstance(row, Mapping) for row in players)
            or [row.get("player") for row in players] != [1, 2]
        ):
            raise ValueError("DuckStation native renderer requires ordered P1 and P2 intent.")
        native_ids = [row.get("native_player_id") for row in players]
        if (
            any(type(value) is not int or value < 0 for value in native_ids)
            or len(set(native_ids)) != 2
        ):
            raise ValueError("DuckStation native renderer requires distinct SDL player IDs.")
        values_by_section: Dict[str, Dict[str, str]] = {
            "InputSources": {"RawInput": "false", "SDL": "true", "XInput": "false"},
        }
        for row in players:
            values = row.get("values")
            if not isinstance(values, Mapping) or not values:
                raise ValueError("DuckStation native renderer received invalid player values.")
            normalized = {
                str(key): str(value)
                for key, value in values.items()
                if isinstance(key, str) and key and isinstance(value, str) and value
            }
            if len(normalized) != len(values):
                raise ValueError("DuckStation native renderer received invalid player values.")
            values_by_section[f"Pad{row['player']}"] = normalized

        bom = original.startswith(b"\xef\xbb\xbf")
        payload = original[3:] if bom else original
        try:
            text = payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("DuckStation settings.ini is not valid UTF-8.") from exc
        lines = text.splitlines(keepends=True)
        newline = cls._dominant_newline(lines)
        managed_lookup = {name.casefold(): name for name in values_by_section}
        section_counts = {name: 0 for name in values_by_section}
        for raw_line in lines:
            section = cls._ini_section_name(raw_line.strip().lstrip("\ufeff"))
            canonical = managed_lookup.get(str(section or "").casefold())
            if canonical:
                section_counts[canonical] += 1
        if any(count != 1 for count in section_counts.values()):
            raise ValueError(
                "DuckStation settings.ini must contain exactly one InputSources, Pad1, and Pad2 section."
            )

        output: List[str] = []
        current_section: Optional[str] = None
        seen_keys = {name: set() for name in values_by_section}

        def flush_missing(section: Optional[str]) -> None:
            if section not in values_by_section:
                return
            missing = [
                (key, value)
                for key, value in values_by_section[section].items()
                if key.casefold() not in seen_keys[section]
            ]
            if missing and output and not output[-1].endswith(("\n", "\r")):
                output[-1] += newline
            output.extend(f"{key} = {value}{newline}" for key, value in missing)

        for raw_line in lines:
            stripped = raw_line.strip().lstrip("\ufeff")
            section = cls._ini_section_name(stripped)
            if section is not None:
                flush_missing(current_section)
                current_section = managed_lookup.get(section.casefold())
                output.append(raw_line)
                continue
            key = cls._ini_line_key(stripped)
            if key and cls._is_stale_duckstation_generic_key(key):
                continue
            updates = values_by_section.get(current_section or "")
            canonical_key = None
            if key and updates:
                canonical_key = next(
                    (candidate for candidate in updates if candidate.casefold() == key.casefold()),
                    None,
                )
            if canonical_key is None:
                output.append(raw_line)
                continue
            normalized_key = canonical_key.casefold()
            if normalized_key in seen_keys[current_section]:
                raise ValueError(
                    f"DuckStation {current_section} contains duplicate managed key '{canonical_key}'."
                )
            seen_keys[current_section].add(normalized_key)
            ending = "\r\n" if raw_line.endswith("\r\n") else "\n" if raw_line.endswith("\n") else ""
            body = raw_line[: -len(ending)] if ending else raw_line
            indentation = body[: len(body) - len(body.lstrip())]
            value_part = body.split("=", 1)[1] if "=" in body else ""
            comment = ""
            for marker in (" #", " ;"):
                position = value_part.find(marker)
                if position >= 0:
                    comment = value_part[position:]
                    break
            output.append(
                f"{indentation}{canonical_key} = {updates[canonical_key]}{comment}{ending}"
            )
        flush_missing(current_section)
        encoded = "".join(output).encode("utf-8")
        return (b"\xef\xbb\xbf" + encoded) if bom else encoded

    @staticmethod
    def _duckstation_process_state() -> Dict[str, Any]:
        try:
            completed = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return {
                "running": None,
                "reason": f"DuckStation process state could not be verified ({type(exc).__name__}).",
            }
        if completed.returncode != 0:
            return {
                "running": None,
                "reason": "DuckStation process state could not be verified.",
            }
        output = (completed.stdout or "").casefold()
        return {
            "running": (
                '"duckstation-qt-x64-releaseltcg.exe"' in output
                or '"duckstation.exe"' in output
            )
        }

    def _rpcs3_native_player_config(self, mappings: Any, deadzone: Any) -> Dict[str, Any]:
        if not isinstance(mappings, Mapping) or set(mappings) != set(self.RPCS3_SETUP_GUIDED_KEYS):
            raise ValueError("RPCS3 requires exactly the 16 guided controller mappings.")
        if type(deadzone) not in {int, float} or not math.isfinite(float(deadzone)):
            raise ValueError("RPCS3 deadzone must be a finite number from 0 through 0.5.")
        normalized_deadzone = float(deadzone)
        if normalized_deadzone < 0 or normalized_deadzone > 0.5:
            raise ValueError("RPCS3 deadzone must be a finite number from 0 through 0.5.")

        used_inputs: set[str] = set()
        config: Dict[str, Any] = dict(self.RPCS3_SETUP_FIXED_CONFIG)
        for logical_key in self.RPCS3_SETUP_GUIDED_KEYS:
            raw_value = mappings[logical_key]
            token: Optional[str] = None
            evidence_key: Optional[str] = None
            if type(raw_value) is int:
                token = self.RPCS3_SETUP_INPUT_TOKENS.get(raw_value)
                evidence_key = f"button:{raw_value}"
            elif isinstance(raw_value, str) and raw_value.isascii():
                token = self.RPCS3_SETUP_DIRECTION_AXES.get(logical_key, {}).get(raw_value)
                evidence_key = f"axis:{raw_value}"
            if token is None or evidence_key is None:
                raise ValueError(f"RPCS3 mapping '{logical_key}' is invalid or unsupported.")
            if evidence_key in used_inputs:
                raise ValueError("RPCS3 guided mappings cannot assign one physical input twice.")
            used_inputs.add(evidence_key)
            config[self.RPCS3_SETUP_ACTIONS[logical_key]] = token

        native_deadzone = round(normalized_deadzone * 32767)
        config["Left Stick Deadzone"] = native_deadzone
        config["Right Stick Deadzone"] = native_deadzone
        return config

    def _rpcs3_setup_resolve_paths(
        self,
        adapter_entry: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Path]:
        resolution = self._rpcs3_active_profile_resolution()
        if resolution.get("status") != "ready":
            raise ValueError(str(resolution.get("reason") or "RPCS3 active profile is not ready."))
        active_path = Path(str(resolution.get("active_profiles_path") or "")).resolve()
        profile_path = Path(str(resolution.get("target_path") or "")).resolve()
        config_path = (self.drive_root / self.RPCS3_MAIN_CONFIG_RELATIVE).resolve()
        paths = {
            "profile": profile_path,
            "active_profiles": active_path,
            "config": config_path,
        }
        if any(not self._is_portable_path(path) for path in paths.values()):
            raise ValueError("RPCS3 active profile chain resolved outside the arcade root.")
        if any(not path.is_file() for path in paths.values()):
            raise ValueError("RPCS3 active profile chain is incomplete; Wizard will not create or guess it.")

        try:
            active_text = active_path.read_bytes().decode("utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            raise ValueError("RPCS3 active_profiles.yml is not valid UTF-8.") from exc
        active_lines = active_text.splitlines(keepends=True)
        if sum(self._yaml_top_level_key(line) == "Active Profiles" for line in active_lines) != 1:
            raise ValueError("RPCS3 active_profiles.yml must contain exactly one Active Profiles block.")
        if sum(self._yaml_key_at_indent(line, 2) == "global" for line in active_lines) != 1:
            raise ValueError("RPCS3 active_profiles.yml must contain exactly one Active Profiles.global key.")
        active_data = self._read_yaml_config(active_path)
        active_profiles = active_data.get("Active Profiles") if isinstance(active_data, Mapping) else None
        if not isinstance(active_profiles, Mapping):
            raise ValueError("RPCS3 active_profiles.yml must contain Active Profiles.global.")
        non_global = [
            str(key)
            for key, value in active_profiles.items()
            if str(key) != "global" and value not in (None, "", {})
        ]
        if non_global:
            raise ValueError("RPCS3 per-title active profile assignments require a separate certification pass.")
        if not isinstance(self._read_yaml_config(config_path), Mapping):
            raise ValueError("RPCS3 config.yml is not valid mapping-shaped YAML.")

        if adapter_entry is not None:
            if adapter_entry.get("adapter") != self.RPCS3_SETUP_ADAPTER:
                raise ValueError("RPCS3 setup lane does not use the locked P1/P2 adapter.")
            relative_paths = [self._relative_or_none(paths[name]) for name in ("profile", "active_profiles", "config")]
            if (
                any(not path for path in relative_paths)
                or adapter_entry.get("managed_files") != relative_paths
                or adapter_entry.get("target_files") != relative_paths
                or adapter_entry.get("target_file") != relative_paths[0]
            ):
                raise ValueError("RPCS3 active profile targets changed after preview.")
            expected = adapter_entry.get("expected_sha256_by_file")
            if not isinstance(expected, Mapping) or set(expected) != set(relative_paths):
                raise ValueError("RPCS3 setup lane is missing its exact source hashes.")
            for relative, path in zip(relative_paths, paths.values()):
                digest = str(expected.get(relative) or "").strip().lower()
                if not re.fullmatch(r"[a-f0-9]{64}", digest):
                    raise ValueError("RPCS3 setup lane contains an invalid source hash.")
                if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                    raise ValueError("RPCS3 active profile chain changed after preview.")
        return paths

    @classmethod
    def _rpcs3_render_native_pair_bytes(
        cls,
        original: bytes,
        players: List[Dict[str, Any]],
    ) -> bytes:
        if not isinstance(original, bytes):
            raise ValueError("RPCS3 native profile bytes are invalid.")
        bom = original.startswith(b"\xef\xbb\xbf")
        payload = original[3:] if bom else original
        try:
            text = payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("RPCS3 active profile is not valid UTF-8.") from exc
        if (
            not isinstance(players, list)
            or len(players) != 2
            or any(not isinstance(row, Mapping) for row in players)
            or any(type(row.get("player")) is not int for row in players)
            or [row.get("player") for row in players] != [1, 2]
        ):
            raise ValueError("RPCS3 native renderer requires exactly ordered P1 and P2 intent.")

        for row in players:
            player = int(row["player"])
            text = cls._rpcs3_patch_native_player_text(text, player, row)
        if controller_cascade.yaml is None:
            raise ValueError("RPCS3 YAML validation is unavailable.")
        try:
            parsed = controller_cascade.yaml.safe_load(text) or {}
        except Exception as exc:
            raise ValueError("RPCS3 native profile is malformed YAML.") from exc
        if not isinstance(parsed, Mapping):
            raise ValueError("RPCS3 native profile must be a YAML mapping.")
        for row in players:
            heading = f"Player {row['player']} Input"
            player_data = parsed.get(heading)
            config_data = player_data.get("Config") if isinstance(player_data, Mapping) else None
            if (
                not isinstance(player_data, Mapping)
                or not isinstance(config_data, Mapping)
                or str(player_data.get("Handler") or "") != str(row["handler"])
                or str(player_data.get("Device") or "") != str(row["device"])
                or any(str(config_data.get(key)) != str(value) for key, value in row["config"].items())
            ):
                raise ValueError(f"RPCS3 {heading} did not pass native YAML readback validation.")
        encoded = text.encode("utf-8")
        return (b"\xef\xbb\xbf" + encoded) if bom else encoded

    @classmethod
    def _rpcs3_patch_native_player_text(
        cls,
        text: str,
        player: int,
        intent: Mapping[str, Any],
    ) -> str:
        lines = text.splitlines(keepends=True)
        newline = cls._dominant_newline(lines)
        heading = f"Player {player} Input"
        starts = [index for index, line in enumerate(lines) if cls._yaml_key_at_indent(line, 0) == heading]
        if len(starts) != 1:
            raise ValueError(f"RPCS3 profile must contain exactly one {heading} block.")
        start = starts[0]
        end = next(
            (index for index in range(start + 1, len(lines)) if cls._yaml_top_level_key(lines[index]) is not None),
            len(lines),
        )
        section = lines[start:end]
        identity_counts = {
            key: sum(cls._yaml_key_at_indent(line, 2) == key for line in section)
            for key in ("Handler", "Device", "Config")
        }
        if any(count != 1 for count in identity_counts.values()):
            raise ValueError(f"RPCS3 {heading} must contain exactly one Handler, Device, and Config key.")
        config_start = next(
            index for index, line in enumerate(section) if cls._yaml_key_at_indent(line, 2) == "Config"
        )
        config_end = next(
            (
                index
                for index in range(config_start + 1, len(section))
                if cls._yaml_key_at_indent(section[index], 2) is not None
            ),
            len(section),
        )
        config_values = intent.get("config")
        if not isinstance(config_values, Mapping) or not config_values:
            raise ValueError("RPCS3 native renderer received an invalid managed Config map.")
        for key in config_values:
            count = sum(
                cls._yaml_key_at_indent(line, 4) == key
                for line in section[config_start + 1:config_end]
            )
            if count > 1:
                raise ValueError(f"RPCS3 {heading}/Config contains duplicate managed key '{key}'.")

        output: List[str] = []
        seen_config: set[str] = set()
        for index, raw_line in enumerate(section):
            key_two = cls._yaml_key_at_indent(raw_line, 2)
            if key_two == "Handler":
                output.append(cls._rpcs3_replaced_yaml_line(raw_line, 2, "Handler", str(intent["handler"]), newline))
                continue
            if key_two == "Device":
                output.append(cls._rpcs3_replaced_yaml_line(raw_line, 2, "Device", str(intent["device"]), newline, quote=True))
                continue
            if config_start < index < config_end:
                key_four = cls._yaml_key_at_indent(raw_line, 4)
                if key_four in config_values:
                    output.append(
                        cls._rpcs3_replaced_yaml_line(
                            raw_line, 4, key_four, str(config_values[key_four]), newline
                        )
                    )
                    seen_config.add(key_four)
                    continue
            if index == config_end:
                for key, value in config_values.items():
                    if key not in seen_config:
                        output.append(f"    {key}: {value}{newline}")
                seen_config.update(config_values)
            output.append(raw_line)
        if config_end == len(section):
            for key, value in config_values.items():
                if key not in seen_config:
                    output.append(f"    {key}: {value}{newline}")
        return "".join([*lines[:start], *output, *lines[end:]])

    @staticmethod
    def _rpcs3_replaced_yaml_line(
        original: str,
        indent: int,
        key: str,
        value: str,
        newline: str,
        *,
        quote: bool = False,
    ) -> str:
        raw = original.rstrip("\r\n")
        _prefix, _separator, old_value = raw.partition(":")
        comment = ""
        in_single = False
        in_double = False
        escaped = False
        for index, character in enumerate(old_value):
            if escaped:
                escaped = False
                continue
            if character == "\\" and in_double:
                escaped = True
                continue
            if character == "'" and not in_double:
                in_single = not in_single
                continue
            if character == '"' and not in_single:
                in_double = not in_double
                continue
            if (
                character == "#"
                and not in_single
                and not in_double
                and (index == 0 or old_value[index - 1].isspace())
            ):
                prefix = old_value[:index]
                whitespace = prefix[len(prefix.rstrip()):] or " "
                comment = whitespace + old_value[index:]
                break
        rendered = f'"{value}"' if quote else value
        return f"{' ' * indent}{key}: {rendered}{comment}{newline}"

    @classmethod
    def _rpcs3_remove_top_level_blocks_bytes(
        cls,
        original: bytes,
        keys: Iterable[str],
    ) -> bytes:
        stale = set(keys)
        if not stale:
            return original
        bom = original.startswith(b"\xef\xbb\xbf")
        payload = original[3:] if bom else original
        try:
            text = payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("RPCS3 config.yml is not valid UTF-8.") from exc
        lines = text.splitlines(keepends=True)
        counts = {
            key: sum(cls._yaml_top_level_key(line) == key for line in lines)
            for key in stale
        }
        if any(count != 1 for count in counts.values()):
            raise ValueError("RPCS3 config.yml contains duplicate or malformed Wizard-owned blocks.")
        output: List[str] = []
        skipping = False
        for line in lines:
            top_key = cls._yaml_top_level_key(line)
            if top_key is not None:
                skipping = top_key in stale
            if not skipping:
                output.append(line)
        encoded = "".join(output).encode("utf-8")
        return (b"\xef\xbb\xbf" + encoded) if bom else encoded

    @staticmethod
    def _rpcs3_process_state() -> Dict[str, Any]:
        try:
            completed = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq rpcs3.exe", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return {"running": None, "reason": f"RPCS3 process state could not be verified ({type(exc).__name__})."}
        if completed.returncode != 0:
            return {"running": None, "reason": "RPCS3 process state could not be verified."}
        output = (completed.stdout or "").casefold()
        return {"running": '"rpcs3.exe"' in output or output.lstrip().startswith("rpcs3.exe")}

    def _rpcs3_process_preflight(self, operation: str) -> Dict[str, Any]:
        process = self._rpcs3_process_state()
        if process.get("running") is False:
            return {"status": "ready", "emulator": "rpcs3"}
        action = {
            "preview": "previewing",
            "apply": "applying",
            "restore": "restoring",
        }.get(operation, "changing")
        unknown_reason = str(
            process.get("reason") or "The operating-system process query failed."
        ).strip()
        if "rpcs3" not in unknown_reason.casefold():
            unknown_reason = (
                f"RPCS3 process state could not be verified: {unknown_reason}"
            )
        return {
            "status": "blocked",
            "emulator": "rpcs3",
            "failure_code": (
                "rpcs3_process_running"
                if process.get("running") is True
                else "rpcs3_process_unknown"
            ),
            "reason": (
                f"RPCS3 is running. Close it before {action} controller setup."
                if process.get("running") is True
                else unknown_reason
            ),
        }

    @staticmethod
    def _windows_process_state(image_names: Iterable[str]) -> Dict[str, Any]:
        expected = {
            str(image_name).strip().casefold()
            for image_name in image_names
            if str(image_name).strip()
        }
        if not expected:
            return {"running": None}
        try:
            completed = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError, UnicodeError):
            return {"running": None}
        if completed.returncode != 0:
            return {"running": None}
        try:
            running = any(
                row
                and str(row[0]).strip().casefold() in expected
                for row in csv.reader((completed.stdout or "").splitlines())
            )
        except (csv.Error, TypeError):
            return {"running": None}
        return {"running": running}

    def _setup_transaction_process_preflight(
        self,
        domain_id: str,
        operation: str,
    ) -> Dict[str, Any]:
        domain = str(domain_id or "").strip().lower()
        if domain in self.SETUP_TRANSACTION_PROCESS_IMAGES:
            process = self._windows_process_state(
                self.SETUP_TRANSACTION_PROCESS_IMAGES[domain]
            )
        elif domain == "cemu":
            try:
                environment = discover_cemu_controller_environment(self.drive_root)
                process = environment.get("cemu_process")
            except Exception:
                process = None
        elif domain == "rpcs3":
            result = self._rpcs3_process_preflight(operation)
            if result.get("failure_code") == "rpcs3_process_unknown":
                return {
                    **result,
                    "failure_code": "rpcs3_process_state_unverified",
                }
            return result
        elif domain == "duckstation":
            process = self._duckstation_process_state()
        else:
            return {
                "status": "blocked",
                "emulator": domain or "unknown",
                "failure_code": "setup_transaction_domain_unregistered",
                "reason": (
                    "The setup transaction domain is not registered for process safety checks."
                ),
            }

        running = process.get("running") if isinstance(process, Mapping) else None
        if running is False:
            return {"status": "ready", "emulator": domain}
        label = self.SETUP_TRANSACTION_PROCESS_LABELS[domain]
        action = {
            "apply": "applying",
            "restore": "restoring",
        }.get(operation, "changing")
        return {
            "status": "blocked",
            "emulator": domain,
            "failure_code": (
                f"{domain}_process_running"
                if running is True
                else f"{domain}_process_state_unverified"
            ),
            "reason": (
                f"{label} is running. Close it before {action} controller setup."
                if running is True
                else f"{label} process state could not be verified."
            ),
        }

    def _setup_transaction_apply_contract_failure(
        self,
        domain_id: str,
        adapter_entry: Any,
        mapping: Any,
    ) -> Optional[Dict[str, Any]]:
        domain = str(domain_id or "").strip().lower()
        contract = self.SETUP_TRANSACTION_CERTIFIED_APPLY_CONTRACTS.get(domain)
        if (
            contract is not None
            and isinstance(adapter_entry, Mapping)
            and isinstance(mapping, Mapping)
        ):
            expected_adapter, expected_schema = contract
            adapter_matches = (
                str(adapter_entry.get("emulator") or "").strip().lower() == domain
                and adapter_entry.get("adapter") == expected_adapter
            )
            schema_matches = (
                mapping.get("schema") == expected_schema
                if expected_schema is not None
                else "schema" not in mapping
            )
            if adapter_matches and schema_matches:
                return None
        return {
            "status": "blocked",
            "emulator": domain or "unknown",
            "failure_code": "setup_transaction_apply_contract_unverified",
            "reason": (
                "The setup lane is not certified for Setup Transaction apply."
            ),
        }

    @staticmethod
    def _setup_rows_by_player(
        rows: Any,
        label: str,
        *,
        domain_label: str = "RetroArch",
    ) -> Dict[int, Mapping[str, Any]]:
        if not isinstance(rows, list) or not rows:
            raise ValueError(f"{domain_label} {label} is missing.")
        result: Dict[int, Mapping[str, Any]] = {}
        for expected_player, row in enumerate(rows, start=1):
            if not isinstance(row, Mapping) or row.get("player") != expected_player:
                raise ValueError(f"{domain_label} {label} must contain ordered P1 or P1/P2 entries.")
            if expected_player in result:
                raise ValueError(f"{domain_label} {label} contains a duplicate player.")
            result[expected_player] = row
        if set(result) not in ({1}, {1, 2}):
            raise ValueError(f"{domain_label} {label} contains an unsupported player set.")
        return result

    def _setup_transaction_bind_physical_identity(
        self,
        live_device: Mapping[str, Any],
        preference: Mapping[str, Any],
        occupied_physical_ids: set,
        *,
        domain_label: str,
    ) -> str:
        """Fail-close unless the persisted physical identity backs this binding.

        The controller-physical-v1 id is the stored identity; the live XInput
        slot is only a boot-time lookup and never identifies a controller.
        """

        physical_id = live_device.get("physical_device_id")
        preference_binding = preference.get("device_binding")
        if (
            live_device.get("identity_contract") != "controller_identity.v1"
            or not isinstance(physical_id, str)
            or self.CONTROLLER_PHYSICAL_ID_RE.fullmatch(physical_id) is None
            or not isinstance(preference_binding, Mapping)
            or preference_binding.get("physical_device_id") != physical_id
        ):
            raise ValueError(
                f"{domain_label} setup compiles from the persisted physical controller identity; "
                "the live XInput slot is only a boot-time lookup."
            )
        if physical_id in occupied_physical_ids:
            raise ValueError(
                f"{domain_label} P1 and P2 must be distinct physical controllers."
            )
        occupied_physical_ids.add(physical_id)
        return physical_id

    def _setup_transaction_lookup_boot_slot(
        self,
        live_device: Mapping[str, Any],
        occupied_slots: set,
        *,
        domain_label: str,
        allowed: Optional[range] = None,
    ) -> int:
        """Look up this-boot XInput slot after the physical identity matched."""

        slot = live_device.get("joystick_index")
        if type(slot) is not int or slot < 0:
            raise ValueError(
                f"{domain_label} setup is missing a this-boot XInput slot after physical match."
            )
        if allowed is not None and slot not in allowed:
            raise ValueError(
                f"{domain_label} requires a this-boot XInput slot from 0 through 3 after physical match."
            )
        if slot in occupied_slots:
            raise ValueError(
                f"{domain_label} P1 and P2 must use distinct this-boot XInput slots."
            )
        occupied_slots.add(slot)
        return slot

    def _setup_transaction_cemu_pair_paths(
        self,
        adapter_entry: Mapping[str, Any],
    ) -> Dict[str, Path]:
        """Re-resolve and verify the exact private Cemu pair before snapshot/apply."""

        if (
            adapter_entry.get("adapter") != "cemu_native_profile_pair.v1"
            or adapter_entry.get("settings_xml_targeted") is not False
        ):
            raise RuntimeError("Cemu setup lane does not use the locked native pair adapter.")
        managed_files = adapter_entry.get("managed_files")
        target_files = adapter_entry.get("target_files")
        if (
            not isinstance(managed_files, list)
            or managed_files != target_files
            or len(managed_files) != 2
            or adapter_entry.get("target_file") != managed_files[0]
        ):
            raise RuntimeError("Cemu setup lane does not contain its exact two-file target set.")
        expected_names = ("controller0.xml", "controller1.xml")
        planned_paths: Dict[str, Path] = {}
        for raw_path, expected_name in zip(managed_files, expected_names):
            relative = Path(str(raw_path or ""))
            if relative.is_absolute() or ".." in relative.parts or relative.name.casefold() != expected_name:
                raise RuntimeError("Cemu setup lane contains an invalid native profile target.")
            resolved = (self.drive_root / relative).resolve()
            if not self._is_portable_path(resolved):
                raise RuntimeError("Cemu setup lane target escapes the arcade root.")
            planned_paths[expected_name] = resolved
        if planned_paths["controller0.xml"].parent != planned_paths["controller1.xml"].parent:
            raise RuntimeError("Cemu native controller profiles must share one directory.")

        resolution = resolve_cemu_native_controller_profile_pair(self.drive_root)
        rows = resolution.get("profiles") if isinstance(resolution, Mapping) else None
        if (
            resolution.get("status") != "ready"
            or resolution.get("settings_xml_targeted") is not False
            or not isinstance(rows, list)
            or len(rows) != 2
        ):
            raise RuntimeError("Cemu native controller profile pair is no longer ready.")
        resolved_paths = {
            str(row.get("profile_id") or "").casefold(): Path(str(row.get("path") or "")).resolve()
            for row in rows
            if isinstance(row, Mapping)
        }
        if resolved_paths != planned_paths:
            raise RuntimeError("Cemu native controller profile targets changed after preview.")

        expected_hashes = adapter_entry.get("expected_sha256_by_profile")
        if not isinstance(expected_hashes, Mapping) or set(expected_hashes) != set(expected_names):
            raise RuntimeError("Cemu setup lane is missing its exact source hashes.")
        for profile_id, path in planned_paths.items():
            expected = str(expected_hashes.get(profile_id) or "").strip().lower()
            if not re.fullmatch(r"[a-f0-9]{64}", expected):
                raise RuntimeError("Cemu setup lane contains an invalid source hash.")
            try:
                current = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError as exc:
                raise RuntimeError("Cemu native controller profile could not be read.") from exc
            if current != expected:
                raise RuntimeError("Cemu native controller profile changed after preview.")
        return planned_paths

    def setup_transaction_revalidate_preview(self, record: Mapping[str, Any]) -> Dict[str, Any]:
        """Re-resolve stored device IDs and reject any live binding drift."""

        if not isinstance(record, Mapping):
            return {
                "status": "blocked",
                "resolved_roster": [],
                "blockers": [{
                    "code": "invalid_preview_record",
                    "reason": "The saved controller setup preview is invalid. Preview again.",
                }],
            }

        expected_roster = record.get("resolved_roster")
        if not isinstance(expected_roster, list) or not expected_roster:
            return {
                "status": "blocked",
                "resolved_roster": [],
                "blockers": [{
                    "code": "live_rebind_required",
                    "reason": "The preview has no verified live controller roster. Preview again.",
                }],
            }

        selections: List[Dict[str, Any]] = []
        expected_by_player: Dict[int, Mapping[str, Any]] = {}
        for row in expected_roster:
            if not isinstance(row, Mapping):
                return {
                    "status": "blocked",
                    "resolved_roster": [],
                    "blockers": [{
                        "code": "invalid_player_roster",
                        "reason": "The saved controller roster is invalid. Preview again.",
                    }],
                }
            player = row.get("player")
            live_device = row.get("live_device")
            live_device = live_device if isinstance(live_device, Mapping) else {}
            device_id = live_device.get("device_id")
            binding_evidence = row.get("binding_evidence")
            binding_evidence = (
                binding_evidence if isinstance(binding_evidence, Mapping) else {}
            )
            if type(player) is not int or not isinstance(device_id, str) or not device_id.strip():
                return {
                    "status": "blocked",
                    "resolved_roster": [],
                    "blockers": [{
                        "code": "invalid_player_roster",
                        "reason": "The saved controller roster is incomplete. Preview again.",
                    }],
                }
            if (
                live_device.get("identity_contract") != "controller_identity.v1"
                or self.CONTROLLER_PHYSICAL_ID_RE.fullmatch(
                    str(live_device.get("physical_device_id") or "")
                ) is None
                or self.CONTROLLER_INTERFACE_ID_RE.fullmatch(
                    str(live_device.get("controller_interface_id") or "")
                ) is None
                or device_id != live_device.get("controller_interface_id")
                or live_device.get("identity_quality")
                not in self.CONTROLLER_IDENTITY_QUALITIES
                or binding_evidence.get("binding_contract")
                != self.CONTROLLER_BINDING_CONTRACT
                or self.CONTROLLER_BINDING_DIGEST_RE.fullmatch(
                    str(binding_evidence.get("binding_digest") or "")
                ) is None
                or self.CONTROLLER_BINDING_DIGEST_RE.fullmatch(
                    str(binding_evidence.get("source_policy_digest") or "")
                ) is None
            ):
                return {
                    "status": "blocked",
                    "resolved_roster": [],
                    "blockers": [{
                        "code": "live_rebind_required",
                        "player": player,
                        "reason": (
                            "The saved controller proof predates the current identity contract. "
                            "Preview again."
                        ),
                    }],
                }
            selections.append({"player": player, "device_id": device_id.strip()})
            expected_by_player[player] = row

        resolved = self.resolve_live_device_roster(
            selections,
            user_profile_id=str(record.get("user_profile_id") or "").strip() or None,
        )
        if resolved.get("status") != "ready":
            return {
                "status": "blocked",
                "resolved_roster": [],
                "blockers": list(resolved.get("blockers") or []),
            }

        current_roster = resolved.get("players") or []
        for current_row in current_roster:
            player = current_row.get("player") if isinstance(current_row, Mapping) else None
            expected_row = expected_by_player.get(player)
            expected_device = (
                expected_row.get("live_device")
                if isinstance(expected_row, Mapping)
                and isinstance(expected_row.get("live_device"), Mapping)
                else {}
            )
            current_device = (
                current_row.get("live_device")
                if isinstance(current_row, Mapping)
                and isinstance(current_row.get("live_device"), Mapping)
                else {}
            )
            expected_evidence = (
                expected_row.get("binding_evidence")
                if isinstance(expected_row, Mapping)
                and isinstance(expected_row.get("binding_evidence"), Mapping)
                else {}
            )
            current_evidence = (
                current_row.get("binding_evidence")
                if isinstance(current_row, Mapping)
                and isinstance(current_row.get("binding_evidence"), Mapping)
                else {}
            )
            if (
                expected_device.get("identity_contract")
                != current_device.get("identity_contract")
                or expected_device.get("physical_device_id")
                != current_device.get("physical_device_id")
                or expected_device.get("controller_interface_id")
                != current_device.get("controller_interface_id")
                or expected_device.get("identity_quality")
                != current_device.get("identity_quality")
                or expected_evidence.get("binding_contract")
                != current_evidence.get("binding_contract")
                or expected_evidence.get("binding_digest")
                != current_evidence.get("binding_digest")
                or expected_evidence.get("source_policy_digest")
                != current_evidence.get("source_policy_digest")
            ):
                return {
                    "status": "blocked",
                    "resolved_roster": current_roster,
                    "blockers": [{
                        "code": "live_binding_changed",
                        "player": player,
                        "reason": "A selected controller changed after preview. Preview again.",
                    }],
                }

        return {
            "status": "ready",
            "resolved_roster": current_roster,
            "blockers": [],
        }

    def setup_transaction_snapshot_lane(
        self,
        lane: Mapping[str, Any],
    ) -> Dict[Path, Optional[bytes]]:
        """Snapshot one server-planned lane through the existing byte snapshotter."""

        adapter_entry = lane.get("adapter_entry") if isinstance(lane, Mapping) else None
        if not isinstance(adapter_entry, Mapping):
            raise RuntimeError("Setup lane is missing its server-planned adapter entry.")
        domain_id = str(lane.get("domain_id") or adapter_entry.get("emulator") or "").strip().lower()
        if not domain_id or domain_id != str(adapter_entry.get("emulator") or "").strip().lower():
            raise RuntimeError("Setup lane does not match its server-planned adapter entry.")
        if (
            domain_id == "duckstation"
            and adapter_entry.get("adapter") == self.DUCKSTATION_SETUP_ADAPTER
        ):
            runtime = self._duckstation_setup_resolve_runtime(adapter_entry)
            build_proof = adapter_entry.get("build_proof")
            current_runtime_digest = self._stable_hash(
                self._duckstation_sdl_runtime_devices(runtime["sdl3"])
            )
            if (
                not isinstance(build_proof, Mapping)
                or build_proof.get("runtime_devices_digest") != current_runtime_digest
            ):
                raise RuntimeError("DuckStation native controller identities changed after preview.")
            return {runtime["config"]: runtime["config"].read_bytes()}
        if (
            domain_id == "ppsspp"
            and adapter_entry.get("adapter") == self.PPSSPP_SETUP_ADAPTER
        ):
            runtime = self._ppsspp_setup_resolve_runtime(adapter_entry)
            return {runtime["config"]: runtime["config_bytes"]}
        if domain_id == "cemu":
            pair_paths = self._setup_transaction_cemu_pair_paths(adapter_entry)
            return {
                pair_paths[profile_id]: pair_paths[profile_id].read_bytes()
                for profile_id in ("controller0.xml", "controller1.xml")
            }
        if domain_id == "rpcs3" and adapter_entry.get("adapter") == self.RPCS3_SETUP_ADAPTER:
            paths = self._rpcs3_setup_resolve_paths(adapter_entry)
            return {
                paths[name]: paths[name].read_bytes()
                for name in ("profile", "active_profiles", "config")
            }
        snapshot_entry = dict(adapter_entry)
        if str(snapshot_entry.get("status") or "").strip().lower() == "unchanged":
            # Snapshot inspection must include an unchanged live target so the
            # receipt can prove its exact bytes/presence.  Apply still receives
            # the original unchanged entry and performs no write.
            snapshot_entry["status"] = "ready"
        return self._snapshot_auto_configure_targets(
            {domain_id: snapshot_entry}
        )

    def setup_transaction_preflight_apply(
        self,
        lanes: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Fail before durable mutation when a proven process guard blocks Apply."""

        if not isinstance(lanes, list) or not lanes:
            return {
                "status": "blocked",
                "failure_code": "invalid_lanes",
                "reason": "The setup transaction has no validated emulator lanes.",
            }
        rpcs3_lanes = [
            lane
            for lane in lanes
            if isinstance(lane, Mapping)
            and str(lane.get("domain_id") or "").strip().lower() == "rpcs3"
        ]
        if rpcs3_lanes:
            rpcs3_entry = (
                rpcs3_lanes[0].get("adapter_entry")
                if len(rpcs3_lanes) == 1
                else None
            )
            if (
                len(rpcs3_lanes) != 1
                or not isinstance(rpcs3_entry, Mapping)
                or rpcs3_entry.get("adapter") != self.RPCS3_SETUP_ADAPTER
            ):
                return {
                    "status": "blocked",
                    "failure_code": "rpcs3_pair_adapter_invalid",
                    "reason": "The RPCS3 lane does not match the locked native P1/P2 adapter.",
                }

        checked: set[str] = set()
        for lane in lanes:
            if not isinstance(lane, Mapping):
                return {
                    "status": "blocked",
                    "failure_code": "invalid_lanes",
                    "reason": "The setup transaction contains an invalid emulator lane.",
                }
            domain_id = str(lane.get("domain_id") or "").strip().lower()
            contract_failure = self._setup_transaction_apply_contract_failure(
                domain_id,
                lane.get("adapter_entry"),
                lane.get("mapping"),
            )
            if not domain_id:
                return contract_failure
            if domain_id in checked:
                if contract_failure is not None:
                    return contract_failure
                continue
            checked.add(domain_id)
            process_preflight = self._setup_transaction_process_preflight(
                domain_id,
                "apply",
            )
            if process_preflight.get("status") != "ready":
                return process_preflight
            if contract_failure is not None:
                return contract_failure
        return {"status": "ready"}

    def setup_transaction_apply_lane(self, lane: Mapping[str, Any]) -> Dict[str, Any]:
        """Apply one server-planned lane through its established native adapter."""

        adapter_entry = lane.get("adapter_entry") if isinstance(lane, Mapping) else None
        mapping = lane.get("mapping") if isinstance(lane, Mapping) else None
        domain_id = (
            str(lane.get("domain_id") or "").strip().lower()
            if isinstance(lane, Mapping)
            else ""
        )
        if not isinstance(adapter_entry, Mapping) or not isinstance(mapping, Mapping):
            return self._setup_transaction_apply_contract_failure(
                domain_id,
                adapter_entry,
                mapping,
            ) or {"status": "blocked"}
        adapter_domain = str(adapter_entry.get("emulator") or "").strip().lower()
        if not domain_id or domain_id != adapter_domain:
            return self._setup_transaction_apply_contract_failure(
                domain_id,
                adapter_entry,
                mapping,
            ) or {"status": "blocked"}
        contract_failure = self._setup_transaction_apply_contract_failure(
            domain_id,
            adapter_entry,
            mapping,
        )
        if contract_failure is not None:
            process_preflight = self._setup_transaction_process_preflight(
                domain_id,
                "apply",
            )
            if process_preflight.get("status") != "ready":
                return process_preflight
            return contract_failure
        adapter_status = str(adapter_entry.get("status") or "").strip().lower()
        if domain_id == "ppsspp":
            if (
                adapter_entry.get("adapter") != self.PPSSPP_SETUP_ADAPTER
                or adapter_status not in {"ready", "unchanged"}
                or adapter_entry.get("players") != [1]
                or lane.get("requested_players") != [1, 2]
                or lane.get("certified_players") != [1]
                or lane.get("planned_players") != [1]
                or lane.get("players") != [1]
            ):
                return {
                    "status": "blocked",
                    "emulator": "ppsspp",
                    "failure_code": "ppsspp_p1_adapter_invalid",
                    "reason": "The confirmed PPSSPP lane does not match the locked native P1 contract.",
                }
            process_preflight = self._setup_transaction_process_preflight(
                domain_id,
                "apply",
            )
            if process_preflight.get("status") != "ready":
                return process_preflight
            try:
                plan = self._ppsspp_reproduce_apply_plan(adapter_entry, mapping)
            except Exception as exc:
                return {
                    "status": "blocked",
                    "emulator": "ppsspp",
                    "failure_code": "ppsspp_p1_source_drift",
                    "reason": str(exc),
                }
            runtime = plan["runtime"]
            relative = runtime["relative"]
            if adapter_status == "unchanged":
                if plan["current"] != plan["proposed"]:
                    return {
                        "status": "blocked",
                        "emulator": "ppsspp",
                        "failure_code": "ppsspp_p1_unchanged_drift",
                        "reason": "PPSSPP no longer matches the confirmed unchanged plan.",
                    }
                return {
                    "status": "unchanged",
                    "emulator": "ppsspp",
                    "adapter": self.PPSSPP_SETUP_ADAPTER,
                    "target_files": [relative],
                    "players": [1],
                }
            try:
                with self._ppsspp_executable_mutation_gate(
                    runtime["exe"]
                ) as held_executable_sha256:
                    if held_executable_sha256 != runtime["exe_sha256"]:
                        return {
                            "status": "blocked",
                            "emulator": "ppsspp",
                            "failure_code": "ppsspp_p1_source_drift",
                            "reason": "PPSSPP executable changed before protected apply.",
                        }
                    process_preflight = self._setup_transaction_process_preflight(
                        domain_id,
                        "apply",
                    )
                    if process_preflight.get("status") != "ready":
                        return process_preflight
                    try:
                        guarded = self._ppsspp_reproduce_apply_plan(
                            adapter_entry,
                            mapping,
                            held_executable_sha256=held_executable_sha256,
                        )
                    except Exception as exc:
                        return {
                            "status": "blocked",
                            "emulator": "ppsspp",
                            "failure_code": "ppsspp_p1_source_drift",
                            "reason": str(exc),
                        }
                    if (
                        guarded["runtime"]["config"] != runtime["config"]
                        or guarded["current"] != plan["current"]
                        or guarded["proposed"] != plan["proposed"]
                        or guarded["identity_digest"] != plan["identity_digest"]
                    ):
                        return {
                            "status": "blocked",
                            "emulator": "ppsspp",
                            "failure_code": "ppsspp_p1_source_drift",
                            "reason": "PPSSPP source or controller identity changed before apply.",
                        }
                    try:
                        self._atomic_replace_and_verify(
                            runtime["config"],
                            plan["proposed"],
                        )
                        readback = runtime["config"].read_bytes()
                        if (
                            readback != plan["proposed"]
                            or not self._ppsspp_native_readback_matches(
                                readback,
                                plan["slot"],
                            )
                        ):
                            raise OSError(
                                "PPSSPP native P1 readback did not match the confirmed plan."
                            )
                    except Exception as exc:
                        return {
                            "status": "failed",
                            "emulator": "ppsspp",
                            "failure_code": "ppsspp_p1_apply_failed",
                            "reason": (
                                "PPSSPP native P1 apply failed "
                                f"({type(exc).__name__})."
                            ),
                        }
            except ValueError as exc:
                return {
                    "status": "blocked",
                    "emulator": "ppsspp",
                    "failure_code": "ppsspp_p1_source_drift",
                    "reason": str(exc),
                }
            except Exception as exc:
                return {
                    "status": "blocked",
                    "emulator": "ppsspp",
                    "failure_code": "ppsspp_launch_gate_unavailable",
                    "reason": (
                        "PPSSPP could not be excluded from launch during setup "
                        f"({type(exc).__name__}). Nothing was changed."
                    ),
                }
            return {
                "status": "applied",
                "emulator": "ppsspp",
                "adapter": self.PPSSPP_SETUP_ADAPTER,
                "target_files": [relative],
                "players": [1],
                "validation": {
                    "status": "pass",
                    "strategy": "ppsspp_controls_ini_xinput_p1_readback",
                },
            }
        if domain_id == "duckstation":
            native_players = mapping.get("players")
            if (
                adapter_entry.get("adapter") != self.DUCKSTATION_SETUP_ADAPTER
                or mapping.get("schema") != self.DUCKSTATION_SETUP_MAPPING_SCHEMA
                or not isinstance(native_players, list)
                or len(native_players) != 2
                or [
                    row.get("player") if isinstance(row, Mapping) else None
                    for row in native_players
                ] != [1, 2]
                or adapter_status not in {"ready", "unchanged"}
            ):
                return {
                    "status": "blocked",
                    "emulator": "duckstation",
                    "failure_code": "duckstation_pair_adapter_invalid",
                    "reason": "The confirmed DuckStation lane does not match the locked native P1/P2 contract.",
                }
            if any(
                not isinstance(row.get("identity_digest"), str)
                or re.fullmatch(r"[a-f0-9]{64}", row["identity_digest"]) is None
                for row in native_players
            ):
                return {
                    "status": "blocked",
                    "emulator": "duckstation",
                    "failure_code": "duckstation_pair_identity_invalid",
                    "reason": "The confirmed DuckStation lane is missing its private identity proof.",
                }
            try:
                runtime = self._duckstation_setup_resolve_runtime(adapter_entry)
                current_runtime_digest = self._stable_hash(
                    self._duckstation_sdl_runtime_devices(runtime["sdl3"])
                )
                build_proof = adapter_entry.get("build_proof")
                if (
                    not isinstance(build_proof, Mapping)
                    or build_proof.get("runtime_devices_digest") != current_runtime_digest
                ):
                    raise ValueError(
                        "DuckStation native controller identities changed after preview."
                    )
                current = runtime["config"].read_bytes()
                proposed = self._duckstation_render_native_pair_bytes(
                    current, list(native_players)
                )
                relative = self._relative_or_none(runtime["config"])
                expected_proposed = adapter_entry.get("proposed_sha256_by_file")
                if (
                    not relative
                    or expected_proposed
                    != {relative: hashlib.sha256(proposed).hexdigest()}
                ):
                    raise ValueError(
                        "DuckStation proposed native controller proof changed after preview."
                    )
            except Exception as exc:
                return {
                    "status": "blocked",
                    "emulator": "duckstation",
                    "failure_code": "duckstation_pair_source_drift",
                    "reason": str(exc),
                }
            if adapter_status == "unchanged":
                if current != proposed:
                    return {
                        "status": "blocked",
                        "emulator": "duckstation",
                        "failure_code": "duckstation_pair_unchanged_drift",
                        "reason": "DuckStation no longer matches the confirmed unchanged plan.",
                    }
                return {
                    "status": "unchanged",
                    "emulator": "duckstation",
                    "adapter": self.DUCKSTATION_SETUP_ADAPTER,
                    "target_files": [relative],
                    "players": [1, 2],
                }
            try:
                with self._duckstation_executable_mutation_gate(runtime["exe"]):
                    process_preflight = self._setup_transaction_process_preflight(
                        domain_id,
                        "apply",
                    )
                    if process_preflight.get("status") != "ready":
                        return process_preflight
                    guarded_runtime_digest = self._stable_hash(
                        self._duckstation_sdl_runtime_devices(runtime["sdl3"])
                    )
                    if guarded_runtime_digest != current_runtime_digest:
                        return {
                            "status": "blocked",
                            "emulator": "duckstation",
                            "failure_code": "duckstation_pair_source_drift",
                            "reason": "DuckStation native controller identities changed before apply.",
                        }
                    guarded_current = runtime["config"].read_bytes()
                    guarded_proposed = self._duckstation_render_native_pair_bytes(
                        guarded_current, list(native_players)
                    )
                    if guarded_current != current or guarded_proposed != proposed:
                        return {
                            "status": "blocked",
                            "emulator": "duckstation",
                            "failure_code": "duckstation_pair_source_drift",
                            "reason": "DuckStation settings changed before the protected apply.",
                        }
                    try:
                        self._atomic_replace_and_verify(runtime["config"], proposed)
                        readback = runtime["config"].read_bytes()
                        if (
                            readback != proposed
                            or self._duckstation_render_native_pair_bytes(
                                readback, list(native_players)
                            ) != readback
                        ):
                            raise OSError(
                                "DuckStation native P1/P2 readback did not match the confirmed plan."
                            )
                    except Exception as exc:
                        return {
                            "status": "failed",
                            "emulator": "duckstation",
                            "failure_code": "duckstation_pair_apply_failed",
                            "reason": (
                                "DuckStation native P1/P2 apply failed "
                                f"({type(exc).__name__})."
                            ),
                        }
            except Exception as exc:
                return {
                    "status": "blocked",
                    "emulator": "duckstation",
                    "failure_code": "duckstation_launch_gate_unavailable",
                    "reason": (
                        "DuckStation could not be excluded from launch during setup "
                        f"({type(exc).__name__}). Nothing was changed."
                    ),
                }
            return {
                "status": "applied",
                "emulator": "duckstation",
                "adapter": self.DUCKSTATION_SETUP_ADAPTER,
                "target_files": [relative],
                "players": [1, 2],
                "validation": {
                    "status": "pass",
                    "strategy": "duckstation_settings_ini_sdl_p1_p2_readback",
                },
            }
        if domain_id == "rpcs3" and adapter_entry.get("adapter") == self.RPCS3_SETUP_ADAPTER:
            native_rows = mapping.get("players")
            if (
                mapping.get("schema") != self.RPCS3_SETUP_MAPPING_SCHEMA
                or not isinstance(native_rows, list)
                or len(native_rows) != 2
                or any(not isinstance(row, Mapping) for row in native_rows)
                or any(type(row.get("player")) is not int for row in native_rows)
                or [row.get("player") for row in native_rows] != [1, 2]
                or adapter_status not in {"ready", "unchanged"}
            ):
                return {
                    "status": "blocked",
                    "emulator": "rpcs3",
                    "failure_code": "rpcs3_pair_adapter_invalid",
                    "reason": "The confirmed RPCS3 lane does not match the locked native P1/P2 contract.",
                }
            try:
                paths = self._rpcs3_setup_resolve_paths(adapter_entry)
                current_profile = paths["profile"].read_bytes()
                current_config = paths["config"].read_bytes()
                native_players = list(mapping["players"])
                proposed_profile = self._rpcs3_render_native_pair_bytes(
                    current_profile, native_players
                )
                stale_keys = self._rpcs3_stale_main_config_keys(paths["config"])
                proposed_config = self._rpcs3_remove_top_level_blocks_bytes(
                    current_config, stale_keys
                )
                expected_proposed = adapter_entry.get("proposed_sha256_by_file")
                relative_profile = self._relative_or_none(paths["profile"])
                relative_active = self._relative_or_none(paths["active_profiles"])
                relative_config = self._relative_or_none(paths["config"])
                calculated_proposed = {
                    relative_profile: hashlib.sha256(proposed_profile).hexdigest(),
                    relative_active: hashlib.sha256(paths["active_profiles"].read_bytes()).hexdigest(),
                    relative_config: hashlib.sha256(proposed_config).hexdigest(),
                }
                if (
                    any(key is None for key in calculated_proposed)
                    or not isinstance(expected_proposed, Mapping)
                    or dict(expected_proposed) != calculated_proposed
                ):
                    raise ValueError("RPCS3 proposed native profile proof changed after preview.")
            except Exception as exc:
                return {
                    "status": "blocked",
                    "emulator": "rpcs3",
                    "failure_code": "rpcs3_pair_source_drift",
                    "reason": str(exc),
                }
            if adapter_status == "unchanged":
                return {
                    "status": "unchanged",
                    "emulator": "rpcs3",
                    "adapter": self.RPCS3_SETUP_ADAPTER,
                    "target_files": list(adapter_entry.get("managed_files") or []),
                    "players": [1, 2],
                }

            process_preflight = self._setup_transaction_process_preflight(
                domain_id,
                "apply",
            )
            if process_preflight.get("status") != "ready":
                return process_preflight
            try:
                if proposed_profile != current_profile:
                    self._atomic_replace_and_verify(paths["profile"], proposed_profile)
                if proposed_config != current_config:
                    self._atomic_replace_and_verify(paths["config"], proposed_config)
                if (
                    paths["profile"].read_bytes() != proposed_profile
                    or paths["config"].read_bytes() != proposed_config
                    or hashlib.sha256(paths["active_profiles"].read_bytes()).hexdigest()
                    != calculated_proposed[relative_active]
                ):
                    raise OSError("RPCS3 native P1/P2 readback did not match the confirmed plan.")
            except Exception as exc:
                return {
                    "status": "failed",
                    "emulator": "rpcs3",
                    "failure_code": "rpcs3_pair_apply_failed",
                    "reason": f"RPCS3 native P1/P2 apply failed ({type(exc).__name__}).",
                }
            return {
                "status": "applied",
                "emulator": "rpcs3",
                "adapter": self.RPCS3_SETUP_ADAPTER,
                "target_files": list(adapter_entry.get("managed_files") or []),
                "players": [1, 2],
                "validation": {
                    "status": "pass",
                    "strategy": "rpcs3_active_profile_p1_p2_readback",
                },
                "stale_config_removed": stale_keys,
            }
        if domain_id == "cemu":
            mapping_schema = str(mapping.get("schema") or "").strip()
            if (
                adapter_entry.get("adapter") != "cemu_native_profile_pair.v1"
                or mapping_schema != "cemu_native_profile_pair_dispatch.v1"
                or mapping.get("players") != [1, 2]
                or adapter_status not in {"ready", "unchanged"}
            ):
                return {
                    "status": "blocked",
                    "emulator": "cemu",
                    "failure_code": "cemu_pair_adapter_invalid",
                    "reason": "The confirmed Cemu lane does not match the locked native pair contract.",
                    "settings_xml_targeted": False,
                }
            try:
                pair_paths = self._setup_transaction_cemu_pair_paths(adapter_entry)
            except Exception as exc:
                return {
                    "status": "blocked",
                    "emulator": "cemu",
                    "failure_code": "cemu_pair_source_drift",
                    "reason": str(exc),
                    "settings_xml_targeted": False,
                }
            if adapter_status == "unchanged":
                return {
                    "status": "unchanged",
                    "emulator": "cemu",
                    "adapter": "cemu_native_profile_pair.v1",
                    "target_files": [
                        self._relative_or_none(pair_paths[profile_id])
                        for profile_id in ("controller0.xml", "controller1.xml")
                    ],
                    "settings_xml_targeted": False,
                }
            process_preflight = self._setup_transaction_process_preflight(
                domain_id,
                "apply",
            )
            if process_preflight.get("status") != "ready":
                return process_preflight
            try:
                result = apply_cemu_native_controller_profile_pair(
                    self.drive_root,
                    pair_preview=adapter_entry.get("cemu_pair_preview"),
                    expected_sha256_by_profile=adapter_entry.get("expected_sha256_by_profile"),
                    setup_transaction_authorized=True,
                )
            except Exception as exc:
                logger.exception("Controller Wizard native Cemu pair apply failed")
                return {
                    "status": "failed",
                    "emulator": "cemu",
                    "failure_code": "cemu_pair_apply_failed",
                    "reason": f"The Cemu pair adapter failed before completion ({type(exc).__name__}).",
                    "settings_xml_targeted": False,
                }
            if not isinstance(result, Mapping):
                return {
                    "status": "failed",
                    "emulator": "cemu",
                    "failure_code": "cemu_pair_result_invalid",
                    "reason": "The Cemu pair adapter returned an invalid result.",
                    "settings_xml_targeted": False,
                }
            return dict(result)
        if adapter_status == "unchanged":
            return {**dict(adapter_entry), "status": "unchanged"}
        if adapter_status != "ready":
            return {
                **dict(adapter_entry),
                "status": "blocked",
                "reason": "Setup lane was not apply-ready in the confirmed preview.",
            }
        process_preflight = self._setup_transaction_process_preflight(
            domain_id,
            "apply",
        )
        if process_preflight.get("status") != "ready":
            return process_preflight
        try:
            result = self._apply_auto_configure_ready_entry(
                dict(adapter_entry),
                dict(mapping),
            )
        except Exception as exc:
            logger.exception("Controller Wizard setup lane apply failed for %s", domain_id)
            return {
                **dict(adapter_entry),
                "status": "failed",
                "reason": f"The {domain_id} adapter failed before completion.",
            }
        if not isinstance(result, Mapping):
            return {
                **dict(adapter_entry),
                "status": "failed",
                "reason": f"The {domain_id} adapter returned an invalid result.",
            }
        return dict(result)

    def _setup_transaction_restore_targets_match(
        self,
        domain_id: str,
        paths: Iterable[Path],
    ) -> bool:
        """Bind an exact rollback file set to one known native lane."""

        incoming = list(paths)
        singleton = self.SETUP_TRANSACTION_SINGLETON_RESTORE_TARGETS.get(domain_id)
        if singleton is not None:
            expected_relative, executable_relatives = singleton
            if (
                len(incoming) != 1
                or not incoming[0].is_absolute()
                or ".." in incoming[0].parts
            ):
                return False
            incoming_absolute = Path(os.path.abspath(str(incoming[0])))
            expected = Path(
                os.path.abspath(str(self.drive_root / expected_relative))
            )
            if self._path_key(incoming_absolute) != self._path_key(expected):
                return False
            executables = [
                self.drive_root / relative
                for relative in executable_relatives
                if (self.drive_root / relative).is_file()
            ]
            if len(executables) != 1:
                return False
            return _native_pair_reparse_path_warning(
                self.drive_root,
                executables[0],
                source=f"{domain_id}_restore_executable",
                allow_missing_components=False,
            ) is None

        targets = {path.resolve() for path in incoming}
        keys = {self._path_key(path) for path in targets}
        if not targets or any(not self._is_portable_path(path) for path in targets):
            return False

        candidate_keys = {
            self._path_key(resolved)
            for hint in self._live_candidate_hints(domain_id)
            if (resolved := self._resolve_live_candidate_hint(hint)) is not None
        }
        if domain_id == "retroarch":
            inspection = self._retroarch_targets.inspect()
            base = str(inspection.get("base_config") or "").strip()
            if base:
                candidate_keys.add(self._path_key(Path(base)))
            state_root = self._retroarch_targets.canonical_state_dir.resolve()
            special = self._retroarch_targets.emulators_xml.resolve()
            return bool(keys & candidate_keys) and all(
                self._path_key(path) in candidate_keys
                or path == special
                or path.parent == state_root
                for path in targets
            )
        if domain_id == "dolphin":
            by_name = {path.name.casefold(): path for path in targets}
            return (
                len(targets) == 2
                and set(by_name) == {"gcpadnew.ini", "dolphin.ini"}
                and by_name["gcpadnew.ini"].parent == by_name["dolphin.ini"].parent
                and self._path_key(by_name["gcpadnew.ini"]) in candidate_keys
            )
        if domain_id == "pcsx2":
            canonical = (self.drive_root / pcsx2_controller_config.PCSX2_TARGET_RELATIVE_PATH).resolve()
            return keys == {self._path_key(canonical)}
        if domain_id == "cemu":
            by_name = {path.name.casefold(): path for path in targets}
            return (
                len(targets) == 2
                and set(by_name) == {"controller0.xml", "controller1.xml"}
                and by_name["controller0.xml"].parent == by_name["controller1.xml"].parent
                and self._path_key(by_name["controller0.xml"]) in candidate_keys
            )
        if domain_id == "rpcs3":
            active = (self.drive_root / self.RPCS3_ACTIVE_PROFILES_RELATIVE).resolve()
            config = (self.drive_root / self.RPCS3_MAIN_CONFIG_RELATIVE).resolve()
            profiles = targets - {active, config}
            if len(profiles) != 1:
                return False
            profile = next(iter(profiles))
            resolution = self._rpcs3_active_profile_resolution()
            resolved_profile = Path(str(resolution.get("target_path") or "")).resolve()
            return (
                resolution.get("status") == "ready"
                and profile == resolved_profile
                and keys == {
                    self._path_key(profile),
                    self._path_key(active),
                    self._path_key(config),
                }
            )
        if domain_id == "duckstation":
            return len(keys) == 1 and keys <= candidate_keys
        return False

    def _setup_transaction_restore_preflight(
        self,
        payload: Mapping[Any, Any],
    ) -> Tuple[str, Dict[Path, Optional[bytes]], Dict[str, Any]]:
        if not isinstance(payload, Mapping):
            return "", {}, {
                "status": "blocked",
                "failure_code": "invalid_snapshot",
                "reason": "The setup rollback snapshot is invalid.",
            }
        composite = set(payload) == {"domain_id", "files"}
        raw_snapshot = payload.get("files") if composite else payload
        domain_id = str(payload.get("domain_id") or "").strip().lower() if composite else ""
        if not isinstance(raw_snapshot, Mapping):
            return "", {}, {
                "status": "blocked",
                "failure_code": "invalid_snapshot",
                "reason": "The setup rollback snapshot is invalid.",
            }
        normalized: Dict[Path, Optional[bytes]] = {}
        incoming_paths: List[Path] = []
        for path, original in raw_snapshot.items():
            if not isinstance(path, Path) or (
                original is not None and not isinstance(original, bytes)
            ):
                return "", {}, {
                    "status": "blocked",
                    "failure_code": "invalid_snapshot",
                    "reason": "The setup rollback snapshot is invalid.",
                }
            path_warning = _native_pair_reparse_path_warning(
                self.drive_root,
                path,
                source="setup_restore_target",
                allow_missing_components=True,
            )
            if path_warning is not None:
                return "", {}, {
                    "status": "blocked",
                    "failure_code": path_warning.get("code") or "invalid_snapshot",
                    "reason": path_warning.get("reason")
                    or "A setup rollback target is unsafe.",
                }
            incoming_paths.append(path)
            resolved = path.resolve()
            if not self._is_portable_path(resolved):
                return "", {}, {
                    "status": "blocked",
                    "failure_code": "invalid_snapshot",
                    "reason": "A setup rollback target is outside the arcade root.",
                }
            normalized[resolved] = original

        allowed_domains = set(self.SETUP_TRANSACTION_PROCESS_LABELS)
        if domain_id:
            if (
                domain_id not in allowed_domains
                or not self._setup_transaction_restore_targets_match(
                    domain_id,
                    incoming_paths,
                )
            ):
                return "", {}, {
                    "status": "blocked",
                    "failure_code": "restore_target_mismatch",
                    "reason": "The setup rollback lane does not match its known native targets.",
                }
        else:
            matches = [
                candidate
                for candidate in sorted(allowed_domains)
                if self._setup_transaction_restore_targets_match(candidate, incoming_paths)
            ]
            if len(matches) != 1:
                return "", {}, {
                    "status": "blocked",
                    "failure_code": "restore_target_mismatch",
                    "reason": "The setup rollback targets do not identify one known native lane.",
                }
            domain_id = matches[0]

        pending: Dict[Path, Optional[bytes]] = {}
        try:
            for path, original in normalized.items():
                current = path.read_bytes() if path.exists() else None
                if current != original:
                    pending[path] = original
        except OSError:
            return domain_id, {}, {
                "status": "blocked",
                "failure_code": "snapshot_state_unknown",
                "reason": "A setup rollback target could not be verified before restore.",
            }
        if pending:
            process_preflight = self._setup_transaction_process_preflight(
                domain_id,
                "restore",
            )
            if process_preflight.get("status") != "ready":
                return domain_id, {}, process_preflight
        return domain_id, pending, {
            "status": "ready",
            "mutation_required": bool(pending),
            "domain_id": domain_id,
        }

    def setup_transaction_preflight_restore_lane(
        self,
        payload: Mapping[str, Any],
    ) -> Dict[str, Any]:
        """Verify a domain-bound restore without changing emulator files."""

        _domain_id, _pending, result = self._setup_transaction_restore_preflight(payload)
        return result

    def setup_transaction_restore_lane(
        self,
        payload: Mapping[str, Any],
    ) -> Dict[str, Any]:
        """Restore a validated native lane after an immediate process guard."""

        _domain_id, pending, preflight = self._setup_transaction_restore_preflight(payload)
        if preflight.get("status") != "ready":
            return {
                "verified": False,
                "failure_code": preflight.get("failure_code"),
                "errors": [str(preflight.get("reason") or "Setup restore is blocked.")],
            }
        if not pending:
            return {"verified": True, "errors": []}
        return self._restore_auto_configure_snapshot(pending)

    def setup_transaction_preflight_restore_lane_snapshot(
        self,
        snapshot: Mapping[Path, Optional[bytes]],
    ) -> Dict[str, Any]:
        """Verify restore safety without changing preferences or emulator files."""

        domain_id, _pending, result = self._setup_transaction_restore_preflight(snapshot)
        legacy = dict(result)
        if legacy.get("failure_code") == "rpcs3_process_state_unverified":
            legacy["failure_code"] = "rpcs3_process_unknown"
        if legacy.get("status") == "ready":
            legacy.pop("domain_id", None)
            legacy["rpcs3_mutation_required"] = (
                domain_id == "rpcs3" and legacy.get("mutation_required") is True
            )
        return legacy

    def setup_transaction_restore_lane_snapshot(
        self,
        snapshot: Mapping[Path, Optional[bytes]],
    ) -> Dict[str, Any]:
        """Restore only an internal Path-to-bytes snapshot and verify exact bytes."""

        result = self.setup_transaction_restore_lane(snapshot)
        if result.get("failure_code") == "rpcs3_process_state_unverified":
            return {**result, "failure_code": "rpcs3_process_unknown"}
        return result

    def list_emulators(self) -> List[Dict[str, Any]]:
        discovered = self.discovery.discover_emulators(console_only=True)
        payload = self._domain_inventory(discovered)
        health_by_target = self._health_by_target()
        last_operations = self._latest_console_wizard_operations()
        for domain in payload:
            domain["priority"] = domain.get("sort_rank", 9)
            domain["path_hint"] = domain.get("config_path") or self._first_hint(
                domain.get("config_path_hints")
            )
            capability = self._runtime_capability_contract(domain, health_by_target, last_operations)
            domain["capability"] = capability
            domain["lane_status"] = capability["lane_status"]
            domain["config_path_status"] = capability["config_path_status"]
            domain["read_status"] = capability["read_status"]
            domain["preview_status"] = capability["preview_status"]
            domain["apply_status"] = capability["apply_status"]
            domain["restore_status"] = capability["restore_status"]
            domain["capability_reason"] = capability["reason"]
            if str(domain.get("id") or "").lower() == "retroarch":
                runtime = self._retroarch_targets.inspect()
                domain["runtime_target"] = runtime.get("base_config_relative")
                domain["runtime_consumers"] = runtime.get("runtime_consumers") or []
                domain["runtime_alignment_status"] = runtime.get("runtime_alignment_status")
                domain["runtime_repairs"] = runtime.get("repairs") or []
                domain["runtime_blockers"] = runtime.get("blockers") or []
                if runtime.get("status") != "ready":
                    domain["apply_status"] = "blocked"
                    domain["capability_reason"] = runtime.get("reason") or "RetroArch runtime target is blocked."
        return payload

    def get_golden_reference_wizard_capabilities(self) -> List[Dict[str, Any]]:
        """Return the locked certification inventory with current install evidence."""

        discovered = self.discovery.discover_emulators(console_only=True)
        return build_golden_reference_wizard_capabilities(
            self.drive_root,
            discovered_infos=discovered,
            registry=self.discovery.registry,
        )

    @staticmethod
    def _controller_vid_pid(device: Mapping[str, Any]) -> Optional[Tuple[str, str]]:
        """Normalize profile compatibility evidence without using it as identity."""

        def part(value: Any) -> Optional[str]:
            if isinstance(value, bool):
                return None
            if isinstance(value, int):
                return f"{value:04x}" if 0 <= value <= 0xFFFF else None
            if not isinstance(value, str):
                return None
            candidate = value.strip().casefold()
            if candidate.startswith("0x"):
                candidate = candidate[2:]
            return candidate.zfill(4) if re.fullmatch(r"[0-9a-f]{1,4}", candidate) else None

        vid = part(device.get("vid"))
        pid = part(device.get("pid"))
        if vid and pid:
            return vid, pid
        raw = str(device.get("vid_pid") or "").strip().casefold().replace("-", ":")
        match = re.fullmatch(r"(?:0x)?([0-9a-f]{4}):(?:0x)?([0-9a-f]{4})", raw)
        return (match.group(1), match.group(2)) if match else None

    def build_automatic_setup_players(
        self,
        resolved_roster: List[Dict[str, Any]],
        *,
        user_profile_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Build the locked Golden 8BitDo draft entirely from server-owned data."""

        del user_profile_id  # Factory controller defaults are cabinet-wide and immutable.

        profile_path = GAMEPAD_PROFILE_DIR / f"{self.AUTOMATIC_PROFILE_ID}.json"
        try:
            profile = json.loads(profile_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("The Golden controller defaults are unavailable.") from exc
        defaults = profile.get("wizard_guided_defaults") if isinstance(profile, Mapping) else None
        if (
            not isinstance(defaults, Mapping)
            or defaults.get("schema") != self.AUTOMATIC_GUIDED_DEFAULTS_SCHEMA
            or not isinstance(defaults.get("mappings"), Mapping)
            or not isinstance(defaults.get("calibration"), Mapping)
            or isinstance(defaults.get("deadzone"), bool)
            or not isinstance(defaults.get("deadzone"), (int, float))
        ):
            raise ValueError("The Golden controller defaults are incomplete.")
        required_mappings = {
            "up", "down", "left", "right", "b", "a", "y", "x",
            "l", "r", "zl", "zr", "select", "start", "l3", "r3",
        }
        required_calibration = {"lx_range", "ly_range", "rx_range", "ry_range"}
        mappings = dict(defaults["mappings"])
        calibration = dict(defaults["calibration"])
        if (
            set(mappings) != required_mappings
            or any(type(value) is not int or value < 0 for value in mappings.values())
            or set(calibration) != required_calibration
            or any(value != [-1, 1] for value in calibration.values())
            or float(defaults["deadzone"]) != 0.15
        ):
            raise ValueError("The Golden controller defaults are invalid.")
        roster_by_player = self._setup_rows_by_player(
            resolved_roster,
            "automatic live controller roster",
        )
        if set(roster_by_player) != {1, 2}:
            raise ValueError("Automatic setup requires both Golden controllers.")
        players: List[Dict[str, Any]] = []
        for player in (1, 2):
            live_device = roster_by_player[player].get("live_device")
            device_id = live_device.get("device_id") if isinstance(live_device, Mapping) else None
            if not isinstance(device_id, str) or not device_id:
                raise ValueError("The automatic live controller roster is incomplete.")
            players.append(
                {
                    "player": player,
                    "profile_id": self.AUTOMATIC_PROFILE_ID,
                    "device_id": device_id,
                    "mappings": dict(mappings),
                    "deadzone": float(defaults["deadzone"]),
                    "calibration": {key: list(value) for key, value in calibration.items()},
                }
            )
        return players

    def resolve_automatic_live_device_roster(
        self,
        *,
        user_profile_id: Optional[str] = None,
        scan_result: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Authorize a runtime P1/P2 projection without claiming physical pairing."""

        def blocked(code: str) -> Dict[str, Any]:
            return {
                "status": "blocked",
                "binding_mode": "automatic_runtime",
                "players": [],
                "blockers": [{"code": code}],
            }

        if scan_result is None:
            try:
                from backend.services.device_scanner import scan_devices_with_automatic_roster

                scan_result = scan_devices_with_automatic_roster()
            except Exception:
                logger.exception("Controller Wizard automatic device scan failed")
                return blocked("device_scan_failed")
        attestation = (
            scan_result.get("automatic_roster")
            if isinstance(scan_result, Mapping)
            else None
        )
        if not isinstance(attestation, Mapping) or attestation.get("status") != "ready":
            code = str((attestation or {}).get("code") or "device_scan_failed")
            observed_count = (attestation or {}).get("observed_external_controller_count")
            if code in {
                "native_xinput_slot_count_mismatch",
                "external_endpoint_count_mismatch",
                "roster_count_mismatch",
            }:
                if observed_count == 1:
                    code = "one_controller_found"
                elif observed_count == 0:
                    code = "controllers_missing"
                elif type(observed_count) is int and observed_count > 2:
                    code = "external_controller_count_ambiguous"
            elif code in {
                "chuck_native_slot_authority_missing",
                "chuck_native_slot_unavailable",
                "controller_topology_changed",
            }:
                code = "cabinet_topology_unverified"
            return blocked(code)
        public_players = attestation.get("players")
        private = attestation.get("_private")
        private_players = private.get("player_devices") if isinstance(private, Mapping) else None
        external_devices = private.get("external_pnp_devices") if isinstance(private, Mapping) else None
        digest_fields = (
            "roster_digest",
            "external_pnp_set_digest",
            "native_slot_digest",
            "chuck_slot_digest",
            "source_policy_digest",
            "topology_digest",
        )
        if (
            attestation.get("contract") != self.AUTOMATIC_ROSTER_CONTRACT
            or attestation.get("method") != self.AUTOMATIC_ROSTER_METHOD
            or attestation.get("authority_scope") != "session_projection"
            or attestation.get("join_scope") != "set_not_pairwise"
            or attestation.get("physical_identity_joined") is not False
            or attestation.get("required_players") != [1, 2]
            or not isinstance(public_players, list)
            or len(public_players) != 2
            or not isinstance(private_players, Mapping)
            or not isinstance(external_devices, list)
            or len(external_devices) != 2
            or any(
                self.CONTROLLER_BINDING_DIGEST_RE.fullmatch(
                    str(attestation.get(field) or "")
                ) is None
                for field in digest_fields
            )
        ):
            return blocked("automatic_roster_invalid")

        # Leftover slots after declared Chuck occupancy are the handhelds.
        # 8BitDo XInput often spoofs 045e:028e / "Xbox 360 Controller" like
        # the Pacto board, so USB name/VID is not identity here.
        profile = get_profile_details(self.AUTOMATIC_PROFILE_ID)
        if not isinstance(profile, Mapping):
            profile = {}

        resolved_players: List[Dict[str, Any]] = []
        occupied_slots: set[int] = set()
        occupied_ids: set[str] = set()
        for expected_player, public_row in enumerate(public_players, start=1):
            private_device = private_players.get(expected_player)
            if private_device is None:
                private_device = private_players.get(str(expected_player))
            slot = public_row.get("joystick_index") if isinstance(public_row, Mapping) else None
            device_id = public_row.get("device_id") if isinstance(public_row, Mapping) else None
            if (
                not isinstance(public_row, Mapping)
                or public_row.get("player") != expected_player
                or public_row.get("interface") != "xinput_native"
                or type(slot) is not int
                or slot not in range(4)
                or not isinstance(device_id, str)
                or not device_id
                or slot in occupied_slots
                or device_id in occupied_ids
                or not isinstance(private_device, Mapping)
                or private_device.get("device_id") != device_id
                or private_device.get("joystick_index") != slot
                or str(private_device.get("interface") or "").casefold() != "xinput_native"
                or private_device.get("xinput") is not True
            ):
                return blocked("automatic_roster_invalid")
            occupied_slots.add(slot)
            occupied_ids.add(device_id)
            binding_digest = self._stable_hash(
                {
                    "schema": self.AUTOMATIC_BINDING_CONTRACT,
                    "player": expected_player,
                    "slot": slot,
                    "roster_digest": attestation["roster_digest"],
                    "source_policy_digest": attestation["source_policy_digest"],
                    "topology_digest": attestation["topology_digest"],
                }
            )
            canonical_name = str(profile.get("name") or "8BitDo Ultimate")
            live_device = _ResolvedLiveDevice(
                {
                    "device_id": device_id,
                    "identity_contract": "controller_session_projection.v1",
                    "identity_quality": "session_only",
                    "product": canonical_name,
                    "name": canonical_name,
                    "manufacturer": str(profile.get("manufacturer") or "8BitDo"),
                    # Existing native compilers consume the normalized XInput transport.
                    "interface": "xinput",
                    "joystick_index": slot,
                    "xinput": True,
                    "connected": True,
                    "source": "live_device_scan",
                    "controller_domain": "controller_wizard",
                }
            )
            private_sdl_identity = getattr(private_device, "_wizard_sdl_identity", None)
            live_device._wizard_sdl_identity = (
                dict(private_sdl_identity)
                if isinstance(private_sdl_identity, Mapping)
                else None
            )
            resolved_players.append(
                {
                    "player": expected_player,
                    "live_device": live_device,
                    "binding_evidence": {
                        "source": "live_device_scan",
                        "ownership_proof": "chuck_topology_exclusion",
                        "controller_domain": "controller_wizard",
                        "binding_contract": self.AUTOMATIC_BINDING_CONTRACT,
                        "binding_digest": binding_digest,
                        "roster_contract": self.AUTOMATIC_ROSTER_CONTRACT,
                        "roster_method": self.AUTOMATIC_ROSTER_METHOD,
                        "roster_digest": attestation["roster_digest"],
                        "source_policy_digest": attestation["source_policy_digest"],
                        "topology_digest": attestation["topology_digest"],
                        "physical_identity_joined": False,
                    },
                }
            )
        controlled_presence = self._resolve_automatic_controlled_presence(
            fallback_players=resolved_players,
            devices=(
                scan_result.get("devices")
                if isinstance(scan_result, Mapping)
                else None
            ),
            user_profile_id=user_profile_id,
        )
        if controlled_presence is not None:
            return controlled_presence

        # ponytail: the default remains a deterministic XInput-slot projection
        # until a fresh controlled P1/P2 cycle proves physical ownership.
        return {
            "status": "ready",
            "binding_mode": "slot_projection",
            "authority_scope": "session_projection",
            "physical_identity_joined": False,
            "players": resolved_players,
            "blockers": [],
        }

    def _resolve_automatic_controlled_presence(
        self,
        *,
        fallback_players: List[Dict[str, Any]],
        devices: Any,
        user_profile_id: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        """Join automatic slots to a current controlled P1/P2 proof, if safe.

        The automatic roster remains the authority for native XInput topology.
        This only supplies an active P1/P2 physical-identity proof after the
        explicit resolver has independently rechecked ownership and expiry.
        """

        if not isinstance(devices, list):
            return None
        live_devices = [device for device in devices if isinstance(device, Mapping)]
        candidates: Dict[int, str] = {}
        for device in live_devices:
            player = device.get("presence_proof_player")
            expiry = device.get("presence_proof_expires_in_seconds")
            device_id = device.get("device_id")
            if (
                type(player) is not int
                or player not in {1, 2}
                or not isinstance(device_id, str)
                or not device_id.strip()
                or device.get("identity_proven") is not True
                or device.get("endpoint_awake") is not True
                or device.get("presence_contract")
                != self.CONTROLLER_PRESENCE_CONTRACT
                or device.get("presence_proof_method")
                != self.CONTROLLER_PRESENCE_PROOF_METHOD
                or isinstance(expiry, bool)
                or not isinstance(expiry, (int, float))
                or expiry <= 0
            ):
                continue
            if player in candidates:
                return None
            candidates[player] = device_id.strip()
        if set(candidates) != {1, 2}:
            return None

        try:
            resolved = self.resolve_live_device_roster(
                [
                    {"player": player, "device_id": candidates[player]}
                    for player in (1, 2)
                ],
                devices=live_devices,
                user_profile_id=user_profile_id,
            )
        except Exception:
            logger.warning("Controlled P1/P2 presence proof could not be resolved")
            return None
        proof_players = resolved.get("players") if isinstance(resolved, Mapping) else None
        if (
            not isinstance(resolved, Mapping)
            or resolved.get("status") != "ready"
            or resolved.get("binding_mode") != "server_resolved_live"
            or not isinstance(proof_players, list)
            or len(proof_players) != 2
        ):
            return None

        fallback_by_binding: Dict[Tuple[str, int], Mapping[str, Any]] = {}
        for row in fallback_players:
            device = row.get("live_device") if isinstance(row, Mapping) else None
            device_id = device.get("device_id") if isinstance(device, Mapping) else None
            slot = device.get("joystick_index") if isinstance(device, Mapping) else None
            if (
                not isinstance(device_id, str)
                or type(slot) is not int
                or (device_id, slot) in fallback_by_binding
            ):
                return None
            fallback_by_binding[(device_id, slot)] = row

        joined_players: List[Dict[str, Any]] = []
        physical_pair: List[str] = []
        for expected_player, proof_row in enumerate(proof_players, start=1):
            proof_device = proof_row.get("live_device") if isinstance(proof_row, Mapping) else None
            device_id = proof_device.get("device_id") if isinstance(proof_device, Mapping) else None
            slot = proof_device.get("joystick_index") if isinstance(proof_device, Mapping) else None
            physical_id = proof_device.get("physical_device_id") if isinstance(proof_device, Mapping) else None
            interface_id = proof_device.get("controller_interface_id") if isinstance(proof_device, Mapping) else None
            identity_quality = proof_device.get("identity_quality") if isinstance(proof_device, Mapping) else None
            fallback_row = fallback_by_binding.get((device_id, slot))
            fallback_device = (
                fallback_row.get("live_device") if isinstance(fallback_row, Mapping) else None
            )
            if (
                not isinstance(proof_row, Mapping)
                or proof_row.get("player") != expected_player
                or not isinstance(proof_device, Mapping)
                or proof_device.get("identity_contract") != "controller_identity.v1"
                or not isinstance(device_id, str)
                or type(slot) is not int
                or self.CONTROLLER_PHYSICAL_ID_RE.fullmatch(str(physical_id or "")) is None
                or self.CONTROLLER_INTERFACE_ID_RE.fullmatch(str(interface_id or "")) is None
                or identity_quality not in {"stable", "port_bound"}
                or not isinstance(fallback_device, Mapping)
            ):
                return None
            merged_device = _ResolvedLiveDevice(copy.deepcopy(dict(fallback_device)))
            merged_device._wizard_sdl_identity = copy.deepcopy(
                getattr(fallback_device, "_wizard_sdl_identity", None)
            )
            merged_device.update(
                {
                    "identity_contract": "controller_identity.v1",
                    "physical_device_id": physical_id,
                    "controller_interface_id": interface_id,
                    "identity_quality": identity_quality,
                }
            )
            evidence = copy.deepcopy(dict(fallback_row.get("binding_evidence") or {}))
            # The automatic binding evidence remains set-scoped; its physical
            # join flag must not be repurposed as a generic writer authority.
            evidence["physical_identity_joined"] = False
            joined_players.append(
                {
                    "player": expected_player,
                    "live_device": merged_device,
                    "binding_evidence": evidence,
                }
            )
            physical_pair.append(str(physical_id))

        saved_pairs = self._saved_automatic_physical_pairs(user_profile_id=user_profile_id)
        # A controlled proof may become durable only when every persisted
        # physical-pair source agrees with it.  A source disagreement is not
        # equivalent to no saved pair, so fall back to unclaimed slot order.
        if saved_pairs and (
            len(saved_pairs) != 1 or tuple(physical_pair) != saved_pairs[0]
        ):
            return None
        return {
            "status": "ready",
            "binding_mode": "controlled_presence",
            "authority_scope": "controlled_presence",
            "physical_identity_joined": True,
            "players": joined_players,
            "blockers": [],
        }

    def _saved_automatic_physical_pairs(
        self,
        *,
        user_profile_id: Optional[str],
    ) -> Tuple[Tuple[str, str], ...]:
        """Return every valid persisted P1/P2 physical pair across both stores."""

        try:
            snapshot = gamepad_prefs.snapshot_gamepad_preference_locations(
                self.drive_root,
                user_profile_id=user_profile_id,
            )
        except Exception:
            logger.warning("Controller Wizard physical pairing preferences could not be read")
            return ()
        locations = snapshot.get("locations") if isinstance(snapshot, Mapping) else None
        if not isinstance(locations, Mapping):
            return ()

        pairs: List[Tuple[str, str]] = []
        for label in ("global", "user_tendency"):
            record = locations.get(label)
            if not isinstance(record, Mapping) or record.get("exists") is not True:
                continue
            encoded = record.get("content_b64")
            expected_digest = record.get("sha256")
            if not isinstance(encoded, str) or not isinstance(expected_digest, str):
                continue
            try:
                content = base64.b64decode(encoded, validate=True)
                if hashlib.sha256(content).hexdigest() != expected_digest:
                    continue
                raw_document = json.loads(content.decode("utf-8"))
            except (UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError):
                continue
            if label == "user_tendency":
                panels = raw_document.get("panels") if isinstance(raw_document, Mapping) else None
                panel = (
                    panels.get(gamepad_prefs.CONSOLE_WIZARD_PANEL)
                    if isinstance(panels, Mapping)
                    else None
                )
                raw_document = (
                    panel.get("gamepad_preferences") if isinstance(panel, Mapping) else None
                )
            if not isinstance(raw_document, Mapping):
                continue
            try:
                document = gamepad_prefs.validate_gamepad_preferences_v3(
                    dict(raw_document)
                )
            except (TypeError, ValueError):
                continue
            players = document.get("players")
            if not isinstance(players, list) or len(players) != 2:
                continue
            physical_pair: List[str] = []
            for expected_player, player in enumerate(players, start=1):
                binding = player.get("device_binding") if isinstance(player, Mapping) else None
                physical_id = binding.get("physical_device_id") if isinstance(binding, Mapping) else None
                if (
                    not isinstance(player, Mapping)
                    or player.get("player") != expected_player
                    or not isinstance(physical_id, str)
                    or self.CONTROLLER_PHYSICAL_ID_RE.fullmatch(physical_id) is None
                ):
                    physical_pair = []
                    break
                physical_pair.append(physical_id)
            pair = tuple(physical_pair)
            if len(pair) == 2 and pair[0] != pair[1] and pair not in pairs:
                pairs.append((pair[0], pair[1]))
        return tuple(pairs)

    def resolve_live_device_roster(
        self,
        selections: Any,
        *,
        devices: Optional[List[Dict[str, Any]]] = None,
        user_profile_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Resolve explicit P1/P2 choices from one current, server-owned scan."""

        def blocked(status: str, code: str, reason: str, player: Optional[int] = None) -> Dict[str, Any]:
            blocker: Dict[str, Any] = {"code": code, "reason": reason}
            if player is not None:
                blocker["player"] = player
            return {
                "status": status,
                "binding_mode": "server_resolved_live",
                "players": [],
                "blockers": [blocker],
            }

        if not isinstance(selections, list) or not selections:
            return blocked(
                "blocked",
                "device_selection_required",
                "Select a current local controller for player one.",
            )
        if len(selections) not in {1, 2}:
            return blocked(
                "blocked",
                "invalid_player_roster",
                "Controller Wizard accepts exactly P1 or P1 and P2 in this inventory.",
            )

        requested: List[Tuple[int, str]] = []
        for expected_player, selection in enumerate(selections, start=1):
            if not isinstance(selection, Mapping) or set(selection) != {"player", "device_id"}:
                return blocked(
                    "blocked",
                    "invalid_player_roster",
                    "Each player selection must contain only player and device_id.",
                    expected_player,
                )
            player = selection.get("player")
            device_id = selection.get("device_id")
            if type(player) is not int or player != expected_player:
                return blocked(
                    "blocked",
                    "invalid_player_roster",
                    "Players must be ordered as P1 or P1 then P2.",
                    expected_player,
                )
            if not isinstance(device_id, str) or not device_id.strip():
                return blocked(
                    "blocked",
                    "device_selection_required",
                    "Select a current local controller for this player.",
                    player,
                )
            requested.append((player, device_id.strip()))

        if len({device_id for _, device_id in requested}) != len(requested):
            return blocked(
                "blocked",
                "duplicate_device_binding",
                "P1 and P2 must use different live controllers.",
            )

        performed_server_scan = devices is None
        if performed_server_scan:
            try:
                from backend.services.device_scanner import scan_devices

                devices = scan_devices()
            except Exception as exc:
                logger.warning("Controller Wizard live device scan failed: %s", exc)
                return blocked(
                    "blocked",
                    "device_scan_failed",
                    "The current controller roster could not be scanned.",
                )

        snapshot = [device for device in (devices or []) if isinstance(device, Mapping)]

        def identity_proof(device: Mapping[str, Any]) -> Optional[Dict[str, str]]:
            physical_id = str(device.get("physical_device_id") or "")
            interface_id = str(device.get("controller_interface_id") or "")
            quality = str(device.get("identity_quality") or "")
            private_identity = getattr(device, "_controller_identity", None)
            if (
                device.get("identity_contract") != "controller_identity.v1"
                or self.CONTROLLER_PHYSICAL_ID_RE.fullmatch(physical_id) is None
                or self.CONTROLLER_INTERFACE_ID_RE.fullmatch(interface_id) is None
                or device.get("device_id") != interface_id
                or quality not in self.CONTROLLER_IDENTITY_QUALITIES
                or not isinstance(private_identity, Mapping)
                or not private_identity
            ):
                return None
            try:
                private_digest = hashlib.sha256(
                    json.dumps(
                        private_identity,
                        sort_keys=True,
                        separators=(",", ":"),
                        default=str,
                    ).encode("utf-8")
                ).hexdigest()
            except (TypeError, ValueError):
                return None
            return {
                "physical_device_id": physical_id,
                "controller_interface_id": interface_id,
                "identity_quality": quality,
                "private_identity_digest": private_digest,
            }

        def foreign_classification(device: Mapping[str, Any]) -> Optional[str]:
            domain = str(device.get("controller_domain") or "").strip().lower()
            ownership_markers = {
                str(device.get(key) or "").strip().lower()
                for key in ("suggested_role", "role", "device_class")
            }
            if (
                domain == "led_blinky"
                or bool(ownership_markers & {"led_controller", "led_blinky"})
                or device.get("is_led_device") is True
            ):
                return "led_blinky"
            if (
                domain == "controller_chuck"
                or bool(ownership_markers & {"arcade_encoder", "cabinet_encoder"})
                or isinstance(device.get("encoder_board"), Mapping)
            ):
                return "controller_chuck"
            if (
                domain == "identity_unresolved"
                or device.get("identity_ambiguous") is True
                or device.get("requires_identity_proof") is True
                or "identity_ambiguous" in ownership_markers
            ):
                return "identity_ambiguous"
            if domain and domain not in {"controller_wizard", "console_wizard"}:
                return "foreign_controller_domain"
            if device.get("requires_operator_declaration") is True:
                return "operator_declaration_required"
            if device.get("hidden_from_console_wizard") is True:
                return "wizard_hidden"
            if device.get("selectable_by_wizard") is False:
                return "wizard_unselectable"
            return None

        try:
            exclusion_result = gamepad_prefs.read_wizard_cabinet_exclusions(
                self.drive_root,
                user_profile_id=user_profile_id,
            )
        except Exception as exc:
            logger.warning("Controller Wizard exclusions could not be read: %s", exc)
            return blocked(
                "blocked",
                "device_ownership_unproven",
                "Controller ownership policy could not be verified.",
            )
        if not isinstance(exclusion_result, Mapping) or exclusion_result.get("warning"):
            return blocked(
                "blocked",
                "device_ownership_unproven",
                "Controller ownership policy could not be verified.",
            )
        exclusions = exclusion_result.get("exclusions") or []
        if not isinstance(exclusions, list):
            return blocked(
                "blocked",
                "device_ownership_unproven",
                "Controller ownership policy could not be verified.",
            )

        foreign_policy: List[Dict[str, str]] = []
        for scanned_device in snapshot:
            classification = foreign_classification(scanned_device)
            if classification is None:
                continue
            proof = identity_proof(scanned_device)
            if proof is None:
                return blocked(
                    "blocked",
                    "device_ownership_unproven",
                    "A foreign controller could not be bound to the current identity policy.",
                )
            foreign_policy.append(
                {
                    "classification": classification,
                    "physical_device_id": proof["physical_device_id"],
                    "controller_interface_id": proof["controller_interface_id"],
                }
            )
        exclusion_policy = sorted(
            {
                (
                    str(entry.get("fingerprint") or "").strip(),
                    str(entry.get("action") or "").strip(),
                )
                for entry in exclusions
                if isinstance(entry, Mapping)
                and str(entry.get("fingerprint") or "").strip()
                and str(entry.get("action") or "").strip()
            }
        )
        source_policy_digest = self._stable_hash(
            {
                "schema": "controller_source_policy.v1",
                "foreign_devices": sorted(
                    foreign_policy,
                    key=lambda item: (
                        item["controller_interface_id"],
                        item["physical_device_id"],
                        item["classification"],
                    ),
                ),
                "wizard_exclusions": [
                    {"fingerprint": fingerprint, "action": action}
                    for fingerprint, action in exclusion_policy
                ],
            }
        )
        foreign_ownership_by_physical: Dict[str, set[str]] = {}
        foreign_ownership_by_interface: Dict[str, set[str]] = {}
        for item in foreign_policy:
            foreign_ownership_by_physical.setdefault(
                item["physical_device_id"], set()
            ).add(item["classification"])
            foreign_ownership_by_interface.setdefault(
                item["controller_interface_id"], set()
            ).add(item["classification"])

        resolved_players: List[Dict[str, Any]] = []
        occupied_bindings: set[Tuple[str, int]] = set()
        occupied_physical_ids: set[str] = set()
        occupied_interface_ids: set[str] = set()

        for player, requested_device_id in requested:
            if requested_device_id == "saved-gamepad-preferences":
                return blocked(
                    "rebind_required",
                    "live_rebind_required",
                    "Saved controller identity is display evidence only; select the live device again.",
                    player,
                )
            requested_foreign_ownership = foreign_ownership_by_interface.get(
                requested_device_id, set()
            )
            if "controller_chuck" in requested_foreign_ownership:
                return blocked(
                    "blocked",
                    "controller_chuck_owned",
                    "Controller Chuck owns this exact controller interface.",
                    player,
                )
            if "led_blinky" in requested_foreign_ownership:
                return blocked(
                    "blocked",
                    "led_blinky_owned",
                    "LEDBlinky owns this exact controller interface.",
                    player,
                )
            if requested_foreign_ownership:
                return blocked(
                    "blocked",
                    "device_ownership_unproven",
                    "This controller interface is assigned to a foreign or unresolved source policy.",
                    player,
                )
            matches = [
                device
                for device in snapshot
                if str(device.get("device_id") or "").strip() == requested_device_id
            ]
            if len(matches) != 1:
                return blocked(
                    "rebind_required",
                    "live_rebind_required",
                    "The selected controller is not uniquely present in the current device scan.",
                    player,
                )
            device = matches[0]
            source = str(device.get("source") or "live_device_scan").strip().lower()
            if (
                device.get("connected") is False
                or (not performed_server_scan and device.get("connected") is not True)
                or any(
                    marker in source for marker in ("saved", "preference", "offline")
                )
            ):
                return blocked(
                    "rebind_required",
                    "live_rebind_required",
                    "The selected controller is not a current live device.",
                    player,
                )
            proof_expiry = device.get("presence_proof_expires_in_seconds")
            private_presence = getattr(device, "_controller_identity", None)
            private_presence_digest = (
                private_presence.get("presence_proof_digest")
                if isinstance(private_presence, Mapping)
                else None
            )
            if (
                device.get("identity_proven") is not True
                or device.get("endpoint_awake") is not True
                or device.get("presence_contract") != self.CONTROLLER_PRESENCE_CONTRACT
                or device.get("presence_proof_method")
                != self.CONTROLLER_PRESENCE_PROOF_METHOD
                or type(device.get("presence_proof_player")) is not int
                or device.get("presence_proof_player") != player
                or isinstance(proof_expiry, bool)
                or not isinstance(proof_expiry, (int, float))
                or proof_expiry <= 0
                or not isinstance(private_presence, Mapping)
                or private_presence.get("presence_contract")
                != self.CONTROLLER_PRESENCE_CONTRACT
                or private_presence.get("presence_proof_method")
                != self.CONTROLLER_PRESENCE_PROOF_METHOD
                or type(private_presence.get("presence_proof_player")) is not int
                or private_presence.get("presence_proof_player") != player
                or not isinstance(private_presence_digest, str)
                or self.CONTROLLER_BINDING_DIGEST_RE.fullmatch(private_presence_digest)
                is None
            ):
                return blocked(
                    "rebind_required",
                    "controller_presence_proof_required",
                    "The selected controller needs a fresh controlled P1/P2 power-cycle proof.",
                    player,
                )
            if gamepad_prefs.wizard_device_is_excluded(dict(device), exclusions):
                return blocked(
                    "blocked",
                    "device_excluded",
                    "The selected device is excluded from Controller Wizard.",
                    player,
                )

            domain = str(device.get("controller_domain") or "").strip().lower()
            suggested_role = str(device.get("suggested_role") or "").strip().lower()
            declared_role = str(device.get("role") or "").strip().lower()
            device_class = str(device.get("device_class") or "").strip().lower()
            ownership_markers = {suggested_role, declared_role, device_class}
            if (
                domain == "led_blinky"
                or bool(ownership_markers & {"led_controller", "led_blinky"})
                or device.get("is_led_device") is True
            ):
                return blocked(
                    "blocked",
                    "led_blinky_owned",
                    "LEDBlinky lighting hardware cannot be selected as a game controller.",
                    player,
                )
            if (
                domain == "controller_chuck"
                or bool(ownership_markers & {"arcade_encoder", "cabinet_encoder"})
                or isinstance(device.get("encoder_board"), Mapping)
            ):
                return blocked(
                    "blocked",
                    "controller_chuck_owned",
                    "Controller Chuck owns this cabinet input device.",
                    player,
                )
            if (
                domain == "identity_unresolved"
                or device.get("hidden_from_console_wizard") is True
                or device.get("selectable_by_wizard") is False
                or device.get("requires_operator_declaration") is True
                or device.get("requires_identity_proof") is True
                or device.get("identity_ambiguous") is True
                or "identity_ambiguous" in ownership_markers
            ):
                return blocked(
                    "blocked",
                    "device_ownership_unproven",
                    "The current scan does not prove this device belongs to Controller Wizard.",
                    player,
                )

            proof = identity_proof(device)
            interface = device.get("interface")
            joystick_index = device.get("joystick_index")
            xinput = device.get("xinput")
            interface_key = (
                interface.strip().lower() if isinstance(interface, str) else ""
            )
            is_native_xinput = interface_key == "xinput_native"
            private_sdl_identity = getattr(device, "_wizard_sdl_identity", None)
            private_sdl_identity = (
                private_sdl_identity if isinstance(private_sdl_identity, Mapping) else {}
            )
            sdl_guid = private_sdl_identity.get("sdl_guid")
            sdl_instance_id = private_sdl_identity.get("sdl_instance_id")
            raw_controller_mapping = private_sdl_identity.get("sdl_controller_mapping")
            normalized_mapping: Optional[Dict[str, str]] = None
            if raw_controller_mapping is not None:
                if not isinstance(raw_controller_mapping, Mapping) or not raw_controller_mapping:
                    proof = None
                else:
                    normalized_mapping = {}
                    for raw_key, raw_value in raw_controller_mapping.items():
                        key = str(raw_key).strip().lower() if isinstance(raw_key, str) else ""
                        value = (
                            str(raw_value).strip().lower()
                            if isinstance(raw_value, str)
                            else ""
                        )
                        if (
                            not key
                            or not value
                            or key in normalized_mapping
                            or self.REDREAM_SDL_BINDING_RE.fullmatch(value) is None
                        ):
                            proof = None
                            break
                        normalized_mapping[key] = value
                    if proof is not None:
                        normalized_mapping = dict(sorted(normalized_mapping.items()))
            private_native_fields: Dict[str, Any] = {}
            if is_native_xinput:
                private_pnp_identity = (
                    private_presence.get("presence_pnp_identity")
                    if isinstance(private_presence, Mapping)
                    else None
                )
                private_binding_identity = (
                    private_presence.get("presence_binding_identity")
                    if isinstance(private_presence, Mapping)
                    else None
                )
                pnp_private_identity = (
                    private_pnp_identity.get("private_identity")
                    if isinstance(private_pnp_identity, Mapping)
                    else None
                )
                binding_private_identity = (
                    private_binding_identity.get("private_identity")
                    if isinstance(private_binding_identity, Mapping)
                    else None
                )
                container_id = (
                    pnp_private_identity.get("container_id")
                    if isinstance(pnp_private_identity, Mapping)
                    else None
                )
                binding_device_id = (
                    private_binding_identity.get("device_id")
                    if isinstance(private_binding_identity, Mapping)
                    else None
                )
                binding_physical_id = (
                    private_binding_identity.get("physical_device_id")
                    if isinstance(private_binding_identity, Mapping)
                    else None
                )
                binding_interface_id = (
                    private_binding_identity.get("controller_interface_id")
                    if isinstance(private_binding_identity, Mapping)
                    else None
                )
                if (
                    proof is None
                    or proof["identity_quality"] == "session_only"
                    or type(joystick_index) is not int
                    or joystick_index not in range(4)
                    or xinput is not True
                    or not isinstance(private_pnp_identity, Mapping)
                    or set(private_pnp_identity)
                    != {
                        "device_id",
                        "physical_device_id",
                        "controller_interface_id",
                        "identity_quality",
                        "private_identity",
                    }
                    or private_pnp_identity.get("device_id")
                    != proof["controller_interface_id"]
                    or private_pnp_identity.get("physical_device_id")
                    != proof["physical_device_id"]
                    or private_pnp_identity.get("controller_interface_id")
                    != proof["controller_interface_id"]
                    or private_pnp_identity.get("identity_quality")
                    != proof["identity_quality"]
                    or not isinstance(pnp_private_identity, Mapping)
                    or not pnp_private_identity
                    or not isinstance(container_id, str)
                    or self.CONTROLLER_PNP_CONTAINER_ID_RE.fullmatch(container_id)
                    is None
                    or not isinstance(private_binding_identity, Mapping)
                    or set(private_binding_identity)
                    != {
                        "device_id",
                        "physical_device_id",
                        "controller_interface_id",
                        "private_identity",
                    }
                    or not isinstance(binding_device_id, str)
                    or binding_device_id != binding_interface_id
                    or self.CONTROLLER_INTERFACE_ID_RE.fullmatch(binding_device_id)
                    is None
                    or not isinstance(binding_physical_id, str)
                    or self.CONTROLLER_PHYSICAL_ID_RE.fullmatch(binding_physical_id)
                    is None
                    or not isinstance(binding_private_identity, Mapping)
                    or set(binding_private_identity) != {"xinput_user_index"}
                    or binding_private_identity.get("xinput_user_index")
                    != joystick_index
                ):
                    proof = None
                else:
                    private_native_fields = {
                        "device_id": binding_device_id,
                        "physical_device_id": binding_physical_id,
                        "controller_interface_id": binding_interface_id,
                        "private_identity_digest": self._stable_hash(
                            dict(binding_private_identity)
                        ),
                    }
            elif (
                proof is None
                or not isinstance(sdl_guid, str)
                or self.REDREAM_SDL_GUID_RE.fullmatch(sdl_guid) is None
                or type(sdl_instance_id) is not int
                or sdl_instance_id < 0
            ):
                proof = None

            if proof is None:
                return blocked(
                    "rebind_required",
                    "live_binding_incomplete",
                    "The live controller scan is missing identity evidence; re-select the device.",
                    player,
                )

            shared_foreign_ownership = (
                foreign_ownership_by_physical.get(proof["physical_device_id"], set())
                | foreign_ownership_by_interface.get(
                    proof["controller_interface_id"], set()
                )
            )
            if "controller_chuck" in shared_foreign_ownership:
                return blocked(
                    "blocked",
                    "controller_chuck_owned",
                    "Controller Chuck owns this exact physical controller.",
                    player,
                )
            if "led_blinky" in shared_foreign_ownership:
                return blocked(
                    "blocked",
                    "led_blinky_owned",
                    "LEDBlinky owns this exact physical controller.",
                    player,
                )
            if shared_foreign_ownership:
                return blocked(
                    "blocked",
                    "device_ownership_unproven",
                    "This physical controller is assigned to a foreign or unresolved source policy.",
                    player,
                )

            product = device.get("product") or device.get("name")
            if (
                not isinstance(interface, str)
                or not interface.strip()
                or type(joystick_index) is not int
                or joystick_index < 0
                or not isinstance(xinput, bool)
                or not isinstance(product, str)
                or not product.strip()
            ):
                return blocked(
                    "rebind_required",
                    "live_binding_incomplete",
                    "The live controller scan is missing binding evidence; re-select the device.",
                    player,
                )

            binding_key = (interface.strip().lower(), joystick_index)
            if domain in {"controller_wizard", "console_wizard"}:
                ownership_proof = "controller_wizard_domain"
            elif not domain:
                ownership_proof = "sdl_gamepad_capability"
            else:
                return blocked(
                    "blocked",
                    "device_ownership_unproven",
                    "The current scan does not prove this device belongs to Controller Wizard.",
                    player,
                )
            if binding_key in occupied_bindings:
                return blocked(
                    "blocked",
                    "duplicate_device_binding",
                    "P1 and P2 cannot share the same live interface and slot.",
                )
            physical_id = proof["physical_device_id"]
            interface_id = proof["controller_interface_id"]
            if physical_id in occupied_physical_ids or interface_id in occupied_interface_ids:
                return blocked(
                    "blocked",
                    "duplicate_device_binding",
                    "P1 and P2 must use distinct physical controllers and interfaces.",
                )
            occupied_bindings.add(binding_key)
            occupied_physical_ids.add(physical_id)
            occupied_interface_ids.add(interface_id)
            private_sdl_fields: Dict[str, Any] = {}
            if not is_native_xinput:
                private_sdl_fields = {
                    "sdl_guid": sdl_guid,
                    "sdl_instance_id": sdl_instance_id,
                }
                if normalized_mapping is not None:
                    private_sdl_fields["sdl_controller_mapping"] = normalized_mapping

            binding_digest = self._stable_hash(
                {
                    "schema": self.CONTROLLER_BINDING_CONTRACT,
                    "player": player,
                    "identity": {
                        "contract": "controller_identity.v1",
                        "physical_device_id": physical_id,
                        "controller_interface_id": interface_id,
                        "identity_quality": proof["identity_quality"],
                        "private_identity_digest": proof["private_identity_digest"],
                    },
                    "transport": {
                        "interface": interface.strip().lower(),
                        "joystick_index": joystick_index,
                        "xinput": xinput,
                        "scan_source": source,
                    },
                    "sdl_identity": private_sdl_fields,
                    **(
                        {"native_xinput_identity": private_native_fields}
                        if is_native_xinput
                        else {}
                    ),
                    "ownership": {
                        "proof": ownership_proof,
                        "controller_domain": domain or None,
                    },
                    "source_policy_digest": source_policy_digest,
                }
            )

            resolved_live_device = _ResolvedLiveDevice(
                {
                    "device_id": requested_device_id,
                    "identity_contract": "controller_identity.v1",
                    "physical_device_id": physical_id,
                    "controller_interface_id": interface_id,
                    "identity_quality": proof["identity_quality"],
                    "product": product.strip(),
                    "name": str(device.get("name") or product).strip(),
                    "manufacturer": device.get("manufacturer"),
                    "interface": interface.strip(),
                    "joystick_index": joystick_index,
                    "xinput": xinput,
                    "connected": True,
                    "source": "live_device_scan",
                    "vid": device.get("vid"),
                    "pid": device.get("pid"),
                    "vid_pid": device.get("vid_pid"),
                    "suggested_role": device.get("suggested_role"),
                    "controller_domain": domain,
                }
            )
            resolved_live_device._wizard_sdl_identity = private_sdl_fields or None
            resolved_players.append(
                {
                    "player": player,
                    "live_device": resolved_live_device,
                    "binding_evidence": {
                        "source": "live_device_scan",
                        "ownership_proof": ownership_proof,
                        "controller_domain": domain or None,
                        "binding_contract": self.CONTROLLER_BINDING_CONTRACT,
                        "binding_digest": binding_digest,
                        "source_policy_digest": source_policy_digest,
                    },
                }
            )

        return {
            "status": "ready",
            "binding_mode": "server_resolved_live",
            "players": resolved_players,
            "blockers": [],
        }

    @classmethod
    def _redream_live_binding_proof(cls, resolved_roster: Any) -> Dict[str, Any]:
        """Validate private SDL evidence without treating a shared GUID as one pad."""

        def blocked(reason: str) -> Dict[str, Any]:
            return {
                "status": "blocked",
                "players": [],
                "blockers": [
                    {
                        "code": "redream_sdl_identity_unproven",
                        "reason": reason,
                    }
                ],
            }

        if not isinstance(resolved_roster, list) or len(resolved_roster) != 2:
            return blocked("Redream requires two freshly verified external controllers.")

        bindings: List[Dict[str, Any]] = []
        occupied_slots: set[int] = set()
        occupied_instances: set[int] = set()
        for expected_player, row in enumerate(resolved_roster, start=1):
            if not isinstance(row, Mapping) or row.get("player") != expected_player:
                return blocked("The Redream P1/P2 controller order is not verified.")
            device = row.get("live_device")
            if not isinstance(device, Mapping):
                return blocked("Redream is missing live controller evidence.")

            slot = device.get("joystick_index")
            private_sdl_identity = getattr(device, "_wizard_sdl_identity", None)
            private_sdl_identity = (
                private_sdl_identity if isinstance(private_sdl_identity, Mapping) else {}
            )
            guid = private_sdl_identity.get("sdl_guid")
            instance_id = private_sdl_identity.get("sdl_instance_id")
            controller_mapping = private_sdl_identity.get("sdl_controller_mapping")
            if (
                device.get("connected") is not True
                or device.get("source") != "live_device_scan"
                or type(slot) is not int
                or slot < 0
                or not isinstance(guid, str)
                or cls.REDREAM_SDL_GUID_RE.fullmatch(guid) is None
                or type(instance_id) is not int
                or instance_id < 0
                or not isinstance(controller_mapping, Mapping)
            ):
                return blocked("Redream SDL identity is incomplete; re-scan both controllers.")

            normalized_mapping: Dict[str, str] = {}
            for key in cls.REDREAM_REQUIRED_SDL_BINDINGS:
                value = controller_mapping.get(key)
                if (
                    not isinstance(value, str)
                    or value != value.strip().lower()
                    or cls.REDREAM_SDL_BINDING_RE.fullmatch(value) is None
                ):
                    return blocked("Redream SDL controller mappings are incomplete or invalid.")
                normalized_mapping[key] = value

            if slot in occupied_slots or instance_id in occupied_instances:
                return blocked("Redream P1 and P2 must be two distinct live controller instances.")
            occupied_slots.add(slot)
            occupied_instances.add(instance_id)
            bindings.append(
                {
                    "player": expected_player,
                    "joystick_index": slot,
                    "sdl_guid": guid,
                    "sdl_instance_id": instance_id,
                    "sdl_controller_mapping": normalized_mapping,
                }
            )

        return {"status": "ready", "players": bindings, "blockers": []}

    def generate_configs(
        self,
        emulator_filter: Optional[Iterable[str]] = None,
        *,
        dry_run: bool = False,
        log_action: str = "generate_configs",
        device_id: Optional[str] = None,
        controls_override: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        controls = controls_override
        if controls is None:
            controls_blob = self.mapping_service.load_current()
            controls = controls_blob.get("mappings") or {}
        if not controls:
            raise HTTPException(
                status_code=404,
                detail="controls.json is empty - run Controller Chuck first.",
            )

        missing_keys = self.REQUIRED_LOGICAL_KEYS - set(controls.keys())
        if missing_keys:
            sorted_missing = sorted(missing_keys)
            raise HTTPException(
                status_code=409,
                detail={
                    "error": "incomplete_mapping",
                    "message": "Controller mapping is missing required logical keys",
                    "missing_keys": sorted_missing,
                },
            )

        emulators = self._filter_emulators(emulator_filter)
        plans: List[Dict[str, Any]] = []
        preview_results: List[Dict[str, Any]] = []
        for info in emulators:
            domain = self._domain_for(info.type)
            mapping = self._build_mapping_for_emulator(info.type, controls)
            if not mapping:
                preview_results.append(
                    {
                        "emulator": info.type,
                        "classification": domain.get("classification"),
                        "status": "skipped",
                        "snapshot_status": "skipped",
                        "snapshot_file": None,
                        "real_config_status": "unsupported",
                        "real_config_file": None,
                        "real_config_reason": "no Console Wizard mapping is available for this emulator",
                        "reason": "unsupported_emulator",
                    }
                )
                continue

            target_path = self._current_config_path(info.type)
            self._ensure_sanctioned(target_path)
            rel_target = self._relative_or_none(target_path)
            new_text = json.dumps(mapping, indent=2, sort_keys=True)
            existing_text = target_path.read_text(encoding="utf-8") if target_path.exists() else ""
            diff = compute_diff(existing_text, new_text, rel_target or target_path.name)
            changed = has_changes(existing_text, new_text)

            try:
                real_config_preview = self._apply_to_emulator_config(
                    info.type,
                    mapping,
                    info,
                    backup=False,
                    dry_run=True,
                )
            except Exception as exc:
                logger.exception("Failed to inspect %s live config target: %s", info.type, exc)
                real_config_preview = self._real_config_result(
                    "failed",
                    reason=f"live emulator config inspection failed: {exc}",
                )

            result = {
                "emulator": info.type,
                "classification": domain.get("classification"),
                "ownership": domain.get("ownership"),
                "status": "preview",
                "snapshot_status": "preview",
                "diff": diff,
                "target_file": rel_target,
                "snapshot_file": rel_target,
                **real_config_preview,
                "has_changes": changed,
            }
            preview_results.append(result)
            plans.append(
                {
                    "info": info,
                    "domain": domain,
                    "mapping": mapping,
                    "target_path": target_path,
                    "result": result,
                }
            )

        if dry_run:
            return preview_results

        transaction_paths: List[Path] = []
        for plan in plans:
            transaction_paths.append(plan["target_path"])
            domain = plan["domain"]
            preview = plan["result"]
            if not domain.get("live_write_enabled"):
                continue
            if preview.get("real_config_status") != "write_available":
                raise HTTPException(
                    status_code=409,
                    detail={
                        "error": "live_target_not_ready",
                        "emulator": plan["info"].type,
                        "status": preview.get("real_config_status"),
                        "message": preview.get("real_config_reason"),
                    },
                )
            real_path_text = str(preview.get("real_config_file") or "").strip()
            if not real_path_text:
                raise HTTPException(
                    status_code=409,
                    detail=f"{plan['info'].type} did not provide a deterministic live config path.",
                )
            real_path = Path(real_path_text)
            if not real_path.is_absolute():
                real_path = self.drive_root / real_path
            real_path = real_path.resolve()
            if not self._is_portable_path(real_path):
                raise HTTPException(
                    status_code=403,
                    detail=f"{plan['info'].type} live config path is outside the arcade root.",
                )
            plan["real_path"] = real_path
            transaction_paths.extend(
                self._managed_live_config_paths(plan["info"].type, real_path)
            )

        should_store_signature = self._is_full_controls_render(
            emulator_filter,
            controls_override,
        )
        if should_store_signature:
            transaction_paths.append(self.drive_root / self.SIGNATURE_PATH)

        transaction_snapshot: Dict[Path, Optional[bytes]] = {}
        backup_paths: List[str] = []
        for path in transaction_paths:
            resolved = path.resolve()
            if resolved in transaction_snapshot:
                continue
            if not self._is_portable_path(resolved):
                raise HTTPException(status_code=403, detail=f"Transaction path is outside the arcade root: {resolved}")
            transaction_snapshot[resolved] = resolved.read_bytes() if resolved.exists() else None
            if resolved.exists():
                backup_path = create_backup(resolved, self.drive_root)
                backup_paths.append(self._relative_or_none(backup_path) or str(backup_path))

        results: List[Dict[str, Any]] = []
        written_emulators: List[str] = []
        target_files: List[str] = []
        try:
            for plan in plans:
                info = plan["info"]
                domain = plan["domain"]
                mapping = plan["mapping"]
                target_path = plan["target_path"]
                preview = plan["result"]

                if domain.get("live_write_enabled"):
                    real_config_result = self._apply_to_emulator_config(
                        info.type,
                        mapping,
                        info,
                        backup=False,
                        dry_run=False,
                    )
                    if real_config_result.get("real_config_status") != "written":
                        raise RuntimeError(
                            f"{info.type} native config write failed: "
                            f"{real_config_result.get('real_config_reason') or real_config_result.get('real_config_status')}"
                        )
                    real_path = plan["real_path"]
                    profile = self._load_profile(info.type)
                    format_hint = str(
                        (profile or {}).get("config_format") or info.config_format or "ini"
                    ).lower()
                    validation = self._validate_auto_configure_write(
                        real_path,
                        mapping,
                        format_hint,
                        emulator_id=info.type,
                    )
                    if validation.get("status") != "pass" or not self._sidecar_config_matches(
                        info.type,
                        real_path,
                        mapping,
                    ):
                        raise RuntimeError(f"{info.type} native config readback validation failed: {validation}")
                    target_files.extend(
                        self._relative_or_none(path) or str(path)
                        for path in self._managed_live_config_paths(info.type, real_path)
                    )
                else:
                    real_config_result = self._real_config_result(
                        str(domain.get("classification") or "skipped"),
                        reason=(
                            "live emulator config write not attempted: "
                            f"{domain.get('reason') or 'domain is not live-write enabled'}"
                        ),
                    )

                if preview.get("has_changes"):
                    snapshot_bytes = json.dumps(mapping, indent=2, sort_keys=True).encode("utf-8")
                    self._atomic_replace_and_verify(target_path, snapshot_bytes)
                    decoded = json.loads(target_path.read_text(encoding="utf-8"))
                    if decoded != mapping:
                        raise RuntimeError(f"{info.type} Wizard snapshot readback did not match the mapping.")
                    target_files.append(self._relative_or_none(target_path) or str(target_path))

                was_written = bool(preview.get("has_changes")) or (
                    real_config_result.get("real_config_status") == "written"
                )
                if was_written:
                    written_emulators.append(info.type)
                results.append(
                    {
                        **preview,
                        "status": "written" if was_written else "unchanged",
                        "snapshot_status": "written" if preview.get("has_changes") else "unchanged",
                        **real_config_result,
                    }
                )

            if should_store_signature:
                signature_payload = {
                    "hash": self._controls_signature(),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
                self._atomic_replace_and_verify(
                    self.drive_root / self.SIGNATURE_PATH,
                    json.dumps(signature_payload, indent=2).encode("utf-8"),
                )

            if written_emulators or should_store_signature:
                audit_log.append_strict(
                    {
                        "scope": "controller_wizard",
                        "action": log_action,
                        "emulators": written_emulators,
                        "backup_paths": backup_paths,
                        "target_files": target_files,
                        "device_id": device_id,
                        "result": "completed",
                    },
                    drive_root=self.drive_root,
                )
        except Exception as exc:
            rollback = self._restore_auto_configure_snapshot(transaction_snapshot)
            raise RuntimeError(
                "Console Wizard config transaction failed; "
                f"original files restored={rollback['verified']}: {exc}"
            ) from exc

        if written_emulators:
            self._append_log(
                action=log_action,
                emulators=written_emulators,
                backup_paths=backup_paths or None,
                target_files=target_files or None,
                device_id=device_id,
            )
        return results

    def preview_retroarch_runtime_config(
        self,
        mapping: Dict[str, Any],
        *,
        device: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Preview the exact Retroarch-Controller files LaunchBox consumes."""

        resolved_mapping = self._retroarch_mapping_for_device(mapping, device)
        inspection = self._retroarch_targets.inspect()
        if inspection.get("status") != "ready":
            raise HTTPException(
                status_code=409,
                detail=inspection.get("reason") or "RetroArch runtime target is not ready.",
            )
        if self._retroarch_targets.is_runtime_running():
            raise HTTPException(
                status_code=409,
                detail="RetroArch is running; close the game before previewing controller changes.",
            )

        target_path = Path(str(inspection["base_config"]))
        managed_paths = self._retroarch_targets.managed_paths(inspection)
        if not all(self._is_portable_path(path) for path in managed_paths):
            raise HTTPException(status_code=403, detail="RetroArch runtime target is outside the arcade root.")
        if not all(self._retroarch_runtime_path_allowed(path) for path in managed_paths):
            raise HTTPException(status_code=403, detail="RetroArch runtime target is not sanctioned.")

        proposed_base = self._render_retroarch_cfg_payload(target_path, resolved_mapping)
        runtime_payloads = self._retroarch_targets.rendered_payloads(inspection)
        current_base = target_path.read_bytes() if target_path.exists() else b""
        payload_hashes = {
            self._relative_or_none(path) or path.as_posix(): hashlib.sha256(payload).hexdigest()
            for path, payload in runtime_payloads.items()
        }
        fingerprint_payload = {
            "schema": "wizard_retroarch_runtime_v1",
            "target": inspection.get("base_config_relative"),
            "mapping": resolved_mapping,
            "current_files_hash": self._managed_files_hash(managed_paths),
            "proposed_base_hash": hashlib.sha256(proposed_base).hexdigest(),
            "runtime_payload_hashes": payload_hashes,
            "device": {
                "device_id": (device or {}).get("device_id"),
                "joystick_index": (device or {}).get("joystick_index"),
                "interface": (device or {}).get("interface"),
            },
        }
        fingerprint = self._stable_hash(fingerprint_payload)
        return {
            "status": "preview_ready",
            "preview_fingerprint": fingerprint,
            "target_file": inspection.get("base_config_relative"),
            "runtime_target": inspection.get("base_config_relative"),
            "runtime_consumers": inspection.get("runtime_consumers") or [],
            "runtime_alignment_status": inspection.get("runtime_alignment_status"),
            "runtime_repairs": inspection.get("repairs") or [],
            "runtime_generated_configs": inspection.get("generated_append_configs") or [],
            "managed_files": [
                self._relative_or_none(path) or path.as_posix() for path in managed_paths
            ],
            "has_changes": current_base != proposed_base or bool(runtime_payloads),
            "mapping": resolved_mapping,
            "message": (
                "Preview ready for the RetroArch instance LaunchBox actually uses."
                if current_base != proposed_base or runtime_payloads
                else "The LaunchBox RetroArch controller config already matches this mapping."
            ),
        }

    def apply_retroarch_runtime_config(
        self,
        mapping: Dict[str, Any],
        *,
        device: Optional[Dict[str, Any]],
        preview_fingerprint: str,
        operator_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Transactionally apply a fresh guided RetroArch preview."""

        preview = self.preview_retroarch_runtime_config(mapping, device=device)
        if str(preview.get("preview_fingerprint") or "") != str(preview_fingerprint or ""):
            raise HTTPException(
                status_code=409,
                detail="RetroArch files or controller identity changed. Preview again before applying.",
            )

        inspection = self._retroarch_targets.inspect()
        target_path = Path(str(inspection["base_config"]))
        resolved_mapping = dict(preview.get("mapping") or {})
        managed_paths = self._retroarch_targets.managed_paths(inspection)
        snapshot = {
            path.resolve(): path.read_bytes() if path.exists() else None
            for path in managed_paths
        }
        backups: List[str] = []
        try:
            for path in managed_paths:
                if path.exists():
                    backup = create_backup(path, self.drive_root)
                    backups.append(self._relative_or_none(backup) or backup.as_posix())

            self._atomic_replace_and_verify(
                target_path,
                self._render_retroarch_cfg_payload(target_path, resolved_mapping),
            )
            for path, payload in self._retroarch_targets.rendered_payloads(inspection).items():
                self._atomic_replace_and_verify(path, payload)

            validation = self._validate_auto_configure_write(
                target_path,
                resolved_mapping,
                "cfg",
                emulator_id="retroarch",
            )
            runtime_validation = self._retroarch_targets.validate_rendered_state(inspection)
            validation["runtime_alignment"] = runtime_validation
            if validation.get("status") != "pass" or runtime_validation.get("status") != "pass":
                raise RuntimeError("RetroArch readback validation failed.")

            audit_log.append_strict(
                {
                    "scope": "controller_wizard",
                    "action": "retroarch_runtime_apply",
                    "target_files": preview.get("managed_files") or [],
                    "backup_paths": backups,
                    "device_id": (device or {}).get("device_id"),
                    "operator_id": operator_id,
                    "result": "completed",
                },
                drive_root=self.drive_root,
            )
        except Exception as exc:
            rollback = self._restore_auto_configure_snapshot(snapshot)
            raise RuntimeError(
                "RetroArch configuration failed; "
                f"original files restored={rollback['verified']}: {exc}"
            ) from exc

        return {
            **preview,
            "status": "applied",
            "backup_paths": backups,
            "validation": validation,
            "message": (
                "RetroArch controller mapping was written to the LaunchBox runtime config "
                "and verified by readback."
            ),
        }

    def preview_auto_configure_all(
        self,
        *,
        device_id: Optional[str] = None,
        user_profile_id: Optional[str] = None,
        devices: Optional[List[Dict[str, Any]]] = None,
        controls_override: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Refuse the retired subset planner; nothing here may write.

        POST /setup/configure-all is the only customer door. This leftover
        planned "only ready lanes", which is a subset write if applied.
        """

        raise HTTPException(
            status_code=409,
            detail={
                "status": "blocked",
                "code": "legacy_batch_disabled",
                "message": "Use Configure All Wizard Targets instead.",
            },
        )

    def apply_auto_configure_all(
        self,
        *,
        plan_fingerprint: str,
        device_id: Optional[str] = None,
        user_profile_id: Optional[str] = None,
        devices: Optional[List[Dict[str, Any]]] = None,
        controls_override: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Refuse the retired subset batch writer; nothing here may write.

        POST /setup/configure-all is the only customer door and it is strictly
        all-or-nothing. This legacy entry point applied "only ready lanes",
        which is a subset write, so it hard-fails before touching anything.
        """

        raise HTTPException(
            status_code=409,
            detail={
                "status": "blocked",
                "code": "legacy_batch_disabled",
                "message": "Use Configure All Wizard Targets instead.",
            },
        )

    def snapshot_defaults(
        self, emulator_filter: Optional[Iterable[str]] = None
    ) -> List[Dict[str, Any]]:
        emulators = self._filter_emulators(emulator_filter)
        results: List[Dict[str, Any]] = []
        backups: List[str] = []
        plans: List[Tuple[EmulatorInfo, Path, bytes]] = []
        for info in emulators:
            current_path = self._current_config_path(info.type)
            if not current_path.exists():
                results.append(
                    {"emulator": info.type, "status": "skipped", "reason": "no_current_config"}
                )
                continue

            default_path = self._default_config_path(info.type)
            self._ensure_sanctioned(default_path)
            plans.append((info, default_path, current_path.read_bytes()))

        transaction_snapshot = {
            default_path.resolve(): default_path.read_bytes() if default_path.exists() else None
            for _info, default_path, _payload in plans
        }
        for _info, default_path, _payload in plans:
            if default_path.exists():
                backup_path = create_backup(default_path, self.drive_root)
                backups.append(self._relative_or_none(backup_path) or str(backup_path))

        try:
            for info, default_path, payload in plans:
                self._atomic_replace_and_verify(default_path, payload)
                results.append(
                    {
                        "emulator": info.type,
                        "status": "snapshotted",
                        "defaults_path": self._relative_or_none(default_path),
                    }
                )
            if plans:
                audit_log.append_strict(
                    {
                        "scope": "controller_wizard",
                        "action": "set_defaults",
                        "emulators": [info.type for info, _path, _payload in plans],
                        "backup_paths": backups,
                        "target_files": [
                            self._relative_or_none(default_path) or str(default_path)
                            for _info, default_path, _payload in plans
                        ],
                        "result": "completed",
                    },
                    drive_root=self.drive_root,
                )
        except Exception as exc:
            rollback = self._restore_auto_configure_snapshot(transaction_snapshot)
            raise RuntimeError(
                "Set Defaults transaction failed; "
                f"original files restored={rollback['verified']}: {exc}"
            ) from exc

        if plans:
            self._append_log(
                action="set_defaults",
                emulators=[info.type for info, _path, _payload in plans],
                backup_paths=backups if backups else None,
            )

        return results

    def health(self) -> List[Dict[str, Any]]:
        emulators = self._filter_emulators(None)
        statuses: List[Dict[str, Any]] = []

        for info in emulators:
            current_path = self._current_config_path(info.type)
            default_path = self._default_config_path(info.type)

            status = "healthy"
            detail = None

            try:
                current_text = (
                    current_path.read_text(encoding="utf-8") if current_path.exists() else ""
                )
                default_text = (
                    default_path.read_text(encoding="utf-8") if default_path.exists() else ""
                )
            except OSError as exc:
                status = "corrupted"
                detail = str(exc)
                current_text = default_text = ""

            if not default_path.exists():
                if current_path.exists():
                    status = "pending_defaults"
                    detail = "Defaults not yet captured (run apply to snapshot)"
                else:
                    status = "missing"
                    detail = "Default snapshot not found"
            elif not current_path.exists():
                status = "missing"
                detail = "Current config missing"
            elif status != "corrupted" and has_changes(current_text, default_text):
                status = "modified"

            statuses.append(
                {
                    "emulator": info.type,
                    "status": status,
                    "details": detail,
                    "current_file": self._relative_or_none(current_path),
                    "defaults_file": self._relative_or_none(default_path),
                }
            )

        return statuses

    def restore_emulator(self, emulator: str, *, dry_run: bool = False) -> Dict[str, Any]:
        default_path = self._default_config_path(emulator)
        if not default_path.exists():
            raise HTTPException(
                status_code=404, detail=f"No defaults available for emulator '{emulator}'."
            )

        current_path = self._current_config_path(emulator)
        self._ensure_sanctioned(current_path)

        default_text = default_path.read_text(encoding="utf-8")
        existing_text = current_path.read_text(encoding="utf-8") if current_path.exists() else ""
        diff = compute_diff(
            existing_text, default_text, self._relative_or_none(current_path) or emulator
        )
        changed = has_changes(existing_text, default_text)

        backup_path: Optional[Path] = None
        if changed and not dry_run:
            original = current_path.read_bytes() if current_path.exists() else None
            if current_path.exists():
                backup_path = create_backup(current_path, self.drive_root)
            try:
                self._atomic_replace_and_verify(current_path, default_path.read_bytes())
                audit_log.append_strict(
                    {
                        "scope": "controller_wizard",
                        "action": "restore_emu",
                        "emulators": [emulator],
                        "backup_paths": [
                            self._relative_or_none(backup_path) or str(backup_path)
                        ] if backup_path else [],
                        "target_files": [self._relative_or_none(current_path) or str(current_path)],
                        "result": "completed",
                    },
                    drive_root=self.drive_root,
                )
            except Exception as exc:
                rollback = self._restore_auto_configure_snapshot({current_path.resolve(): original})
                raise RuntimeError(
                    f"Restore transaction failed for {emulator}; "
                    f"original file restored={rollback['verified']}: {exc}"
                ) from exc
            self._append_log(
                action="restore_emu",
                emulators=[emulator],
                backup_paths=[self._relative_or_none(backup_path) or str(backup_path)] if backup_path else None,
            )

        return {
            "emulator": emulator,
            "restored": changed and not dry_run,
            "backup_path": self._relative_or_none(backup_path),
            "diff": diff,
        }

    def restore_all(self, *, dry_run: bool = False) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        plans: List[Dict[str, Any]] = []
        for info in self._filter_emulators(None):
            default_path = self._default_config_path(info.type)
            if not default_path.exists():
                results.append(
                    {
                        "emulator": info.type,
                        "restored": False,
                        "error": f"No defaults available for emulator '{info.type}'.",
                    }
                )
                continue
            current_path = self._current_config_path(info.type)
            self._ensure_sanctioned(current_path)
            default_payload = default_path.read_bytes()
            existing_payload = current_path.read_bytes() if current_path.exists() else b""
            changed = existing_payload != default_payload
            result = {
                "emulator": info.type,
                "restored": changed and not dry_run,
                "backup_path": None,
                "diff": compute_diff(
                    existing_payload.decode("utf-8", errors="replace"),
                    default_payload.decode("utf-8", errors="replace"),
                    self._relative_or_none(current_path) or info.type,
                ),
            }
            results.append(result)
            if changed:
                plans.append(
                    {
                        "info": info,
                        "current_path": current_path,
                        "default_payload": default_payload,
                        "result": result,
                    }
                )

        if dry_run or not plans:
            return results

        transaction_snapshot = {
            plan["current_path"].resolve(): (
                plan["current_path"].read_bytes() if plan["current_path"].exists() else None
            )
            for plan in plans
        }
        backup_paths: List[str] = []
        try:
            for plan in plans:
                current_path = plan["current_path"]
                if current_path.exists():
                    backup_path = create_backup(current_path, self.drive_root)
                    relative_backup = self._relative_or_none(backup_path) or str(backup_path)
                    plan["result"]["backup_path"] = relative_backup
                    backup_paths.append(relative_backup)
            for plan in plans:
                self._atomic_replace_and_verify(plan["current_path"], plan["default_payload"])
            audit_log.append_strict(
                {
                    "scope": "controller_wizard",
                    "action": "restore_all",
                    "emulators": [plan["info"].type for plan in plans],
                    "backup_paths": backup_paths,
                    "target_files": [
                        self._relative_or_none(plan["current_path"]) or str(plan["current_path"])
                        for plan in plans
                    ],
                    "result": "completed",
                },
                drive_root=self.drive_root,
            )
        except Exception as exc:
            rollback = self._restore_auto_configure_snapshot(transaction_snapshot)
            raise RuntimeError(
                "Restore All transaction failed; "
                f"original files restored={rollback['verified']}: {exc}"
            ) from exc

        self._append_log(
            action="restore_all",
            emulators=[plan["info"].type for plan in plans],
            backup_paths=backup_paths or None,
        )

        return results

    def sync_from_chuck(
        self, emulator_filter: Optional[Iterable[str]] = None, *, force: bool = False, dry_run: bool = False, device_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Refuse the retired Chuck subset writer. Configure All is the only door."""

        raise HTTPException(
            status_code=409,
            detail={
                "status": "blocked",
                "code": "legacy_batch_disabled",
                "message": "Use Configure All Wizard Targets instead.",
            },
        )

    def get_chuck_status(self) -> Dict[str, Any]:
        """Return Chuck sync status with mapping hash comparison."""
        current_hash = self._controls_signature()
        last_synced_hash = self._load_signature()
        is_out_of_sync = (last_synced_hash is None) or (current_hash != last_synced_hash)

        return {
            "currentMappingHash": current_hash,
            "lastSyncedHash": last_synced_hash,
            "isOutOfSync": is_out_of_sync,
        }

    def get_cabinet_context(self, *, device_id: Optional[str] = None) -> Dict[str, Any]:
        """Assemble read-only Controller Wizard cabinet truth."""
        controls = self._controls_summary()
        gamepad_profile = self._gamepad_preferences_summary()
        chuck_status = self.get_chuck_status()
        last_operations = self._latest_console_wizard_operations()
        health_by_target = self._health_by_target()
        domains = self.list_emulators()

        return {
            "panel": "console-wizard",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "device_id": device_id,
            "player_count": controls.get("player_count") or (1 if gamepad_profile.get("exists") else None),
            "ownership": {
                "wizard_live": self._domain_ids_by_classification(domains, {STATUS_LIVE}),
                "wizard_snapshot_only": self._domain_ids_by_classification(domains, {STATUS_SNAPSHOT_ONLY}),
                "wizard_preview_only": self._domain_ids_by_classification(domains, {STATUS_PREVIEW_ONLY}),
                "deferred": self._domain_ids_by_classification(domains, {STATUS_DEFERRED}),
                "excluded": self._domain_ids_by_classification(domains, {STATUS_EXCLUDED}),
                "unsupported_dead": self._domain_ids_by_classification(domains, {STATUS_UNSUPPORTED_DEAD}),
                "chuck_owned": [
                    domain["id"]
                    for domain in domains
                    if str(domain.get("ownership")) == "controller_chuck"
                ],
                "hidden": HIDDEN_TARGETS,
            },
            "domains": domains,
            "mapping_sources": {
                "configure_all": controls,
                "custom_gamepad_profile": gamepad_profile,
            },
            "chuck_sync": {
                "is_out_of_sync": chuck_status.get("isOutOfSync"),
                "current_hash": chuck_status.get("currentMappingHash"),
                "last_synced_hash": chuck_status.get("lastSyncedHash"),
                "reason": (
                    "Wizard outputs are older than Controller Chuck's current controls.json; run Generate Configs or Sync from Chuck to refresh the full render."
                    if chuck_status.get("isOutOfSync")
                    else None
                ),
            },
            "targets": [
                self._wizard_target_context(domain["id"], health_by_target, last_operations, domain)
                for domain in domains
                if domain.get("classification")
                in {STATUS_LIVE, STATUS_SNAPSHOT_ONLY, STATUS_PREVIEW_ONLY, STATUS_DEFERRED}
            ],
            "last_operations": last_operations,
            "next_action_hints": [
                "Auto-Configure All is the appliance path for Wizard-owned live lanes.",
                "Live lanes use backend Preview -> Apply -> Backup -> Validate -> Restore contracts.",
                "PCSX2 uses a dedicated Keyboard/SDL INI Pad1 contract and refuses apply/restore while PCSX2.exe is running.",
                "Flycast is split: Naomi/Atomiswave remains Chuck-owned, while Dreamcast fallback is read/preview-only inventory.",
                "Chuck-owned arcade targets are excluded from Wizard ownership and hidden from the default Wizard GUI; backend audit truth remains available.",
            ],
        }

    def get_controller_config_preview(self, emulator: str, *, max_entries: int = 40) -> Dict[str, Any]:
        """Return a read-only preview of a resolved emulator controller config file."""

        domain = self._domain_for_preview(emulator)
        controller_config = domain.get("controller_config") or {}
        renderer = domain.get("renderer") or renderer_metadata_for(domain.get("id") or emulator)
        if not controller_config.get("read_support") or not controller_config.get("preview_support"):
            return {
                "emulator": domain.get("id") or emulator,
                "status": "unsupported",
                "path": None,
                "entries": [],
                "reason": controller_config.get("reason") or domain.get("reason"),
                "write_support": False,
                "renderer": renderer,
            }

        path_resolution = controller_config.get("path_resolution") or {}
        resolved_path = path_resolution.get("resolved_path")
        if not resolved_path:
            return {
                "emulator": domain.get("id") or emulator,
                "status": str(path_resolution.get("status") or "unresolved"),
                "path": None,
                "entries": [],
                "reason": path_resolution.get("reason") or "No deterministic controller config path is known.",
                "write_support": False,
                "renderer": renderer,
            }

        config_path = self.drive_root / Path(str(resolved_path))
        if not self._is_portable_path(config_path):
            return {
                "emulator": domain.get("id") or emulator,
                "status": "blocked",
                "path": str(resolved_path),
                "entries": [],
                "reason": "Resolved controller config path is outside the arcade root.",
                "write_support": False,
                "renderer": renderer,
            }
        if not config_path.exists():
            return {
                "emulator": domain.get("id") or emulator,
                "status": "missing",
                "path": str(resolved_path),
                "entries": [],
                "reason": path_resolution.get("reason") or "Resolved controller config path does not exist.",
                "write_support": False,
                "renderer": renderer,
            }
        if (
            str(domain.get("id") or emulator).lower() == "pcsx2"
            and not self._pcsx2_exact_target_ready(config_path)
        ) or (
            str(domain.get("id") or emulator).lower() != "pcsx2"
            and not is_allowed_file(config_path, self.drive_root, self.sanctioned_paths)
        ):
            return {
                "emulator": domain.get("id") or emulator,
                "status": "blocked",
                "path": str(resolved_path),
                "entries": [],
                "reason": "Resolved controller config path is not sanctioned by manifest.",
                "write_support": False,
                "renderer": renderer,
            }

        try:
            text = config_path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return {
                "emulator": domain.get("id") or emulator,
                "status": "failed",
                "path": str(resolved_path),
                "entries": [],
                "reason": f"Failed to read controller config: {exc}",
                "write_support": False,
                "renderer": renderer,
            }

        preview_strategy = str(controller_config.get("preview_strategy") or "raw_text_preview")
        entries = self._preview_controller_config_text(
            text,
            preview_strategy=preview_strategy,
            max_entries=max_entries,
        )
        return {
            "emulator": domain.get("id") or emulator,
            "display_name": domain.get("display_name") or domain.get("name"),
            "classification": domain.get("classification"),
            "ownership": domain.get("ownership"),
            "status": "ready",
            "path": str(resolved_path),
            "config_scope": controller_config.get("config_scope"),
            "read_strategy": controller_config.get("read_strategy"),
            "preview_strategy": preview_strategy,
            "entries": entries,
            "entry_count": len(entries),
            "write_support": bool(controller_config.get("write_support")),
            "reason": controller_config.get("reason"),
            "renderer": renderer,
        }

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _iso_mtime(self, path: Path) -> Optional[str]:
        try:
            return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
        except OSError:
            return None

    def _safe_load_json_file(self, path: Path) -> Optional[Dict[str, Any]]:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            return payload if isinstance(payload, dict) else None
        except (json.JSONDecodeError, OSError):
            return None

    def _preview_controller_config_text(
        self,
        text: str,
        *,
        preview_strategy: str,
        max_entries: int,
    ) -> List[Dict[str, str]]:
        """Summarize controller-related config lines without mutating the file."""

        entries: List[Dict[str, str]] = []
        current_section = ""
        line_config_mode = preview_strategy == "controller_key_preview"
        for line_number, raw_line in enumerate(text.splitlines(), start=1):
            stripped = raw_line.strip()
            if not stripped or stripped.startswith(("#", ";")):
                continue
            if stripped.startswith("[") and stripped.endswith("]"):
                current_section = stripped[1:-1].strip()
                continue

            key, value = self._split_config_line(stripped)
            haystack = f"{current_section} {key} {value}".lower()
            if line_config_mode and not any(term in haystack for term in CONTROLLER_PREVIEW_KEY_TERMS):
                continue

            entries.append(
                {
                    "line": str(line_number),
                    "section": current_section,
                    "key": key[:120],
                    "value": value[:160],
                }
            )
            if len(entries) >= max_entries:
                break
        return entries

    @staticmethod
    def _split_config_line(line: str) -> Tuple[str, str]:
        for delimiter in ("=", ":", "\t"):
            if delimiter in line:
                key, value = line.split(delimiter, 1)
                return key.strip(), value.strip()
        return line[:120], ""

    def _sha256_file(self, path: Path) -> Optional[str]:
        try:
            return hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            return None

    def _controls_summary(self) -> Dict[str, Any]:
        path = self.drive_root / "config" / "mappings" / "controls.json"
        payload = self._safe_load_json_file(path) if path.exists() else None
        mappings = payload.get("mappings") if isinstance(payload, dict) else None
        player_numbers = {
            int(match.group(1))
            for key in mappings or {}
            if (match := re.match(r"^p([1-4])\.", str(key), flags=re.IGNORECASE))
        } if isinstance(mappings, dict) else set()
        return {
            "source": "config/mappings/controls.json",
            "uses_gamepad_preferences": False,
            "exists": path.exists(),
            "modified_at": self._iso_mtime(path),
            "mapping_count": len(mappings) if isinstance(mappings, dict) else 0,
            "player_count": max(player_numbers) if player_numbers else None,
            "hash": self._sha256_file(path),
        }

    def _gamepad_preferences_summary(self) -> Dict[str, Any]:
        path = self.drive_root / ".aa" / "state" / "controller" / "gamepad_preferences.json"
        payload = self._safe_load_json_file(path) if path.exists() else None
        mappings = payload.get("mappings") if isinstance(payload, dict) else None
        calibration = payload.get("calibration") if isinstance(payload, dict) else None
        return {
            "exists": path.exists(),
            "profile_id": payload.get("profile_id") if payload else None,
            "gamepad_name": payload.get("gamepad_name") if payload else None,
            "mapped_buttons": len(mappings) if isinstance(mappings, dict) else 0,
            "saved_at": payload.get("saved_at") if payload else None,
            "deadzone": payload.get("deadzone") if payload else None,
            "calibration_present": isinstance(calibration, dict) and bool(calibration),
        }

    def _health_by_target(self) -> Dict[str, Dict[str, Any]]:
        grouped: Dict[str, Dict[str, Any]] = {}
        snapshot_targets = self._snapshot_domain_ids()
        try:
            for entry in self.health():
                target_id = str(entry.get("emulator") or "").lower()
                if target_id in snapshot_targets and target_id not in grouped:
                    grouped[target_id] = entry
        except Exception as exc:
            logger.warning("Failed to assemble Console Wizard health context: %s", exc)
        return grouped

    def _domain_inventory(self, discovered: Optional[Iterable[EmulatorInfo]] = None) -> List[Dict[str, Any]]:
        return build_console_wizard_domain_inventory(
            self.drive_root,
            discovered_infos=discovered,
            registry=self.discovery.registry,
        )

    def _domain_for(self, target_id: str) -> Dict[str, Any]:
        target = str(target_id or "").lower()
        for domain in self._domain_inventory():
            if domain.get("id") == target or domain.get("base_id") == target:
                return domain
        return domain_record_by_id(
            target,
            self.drive_root,
            registry=self.discovery.registry,
        )

    def _domain_for_preview(self, target_id: str) -> Dict[str, Any]:
        """Resolve domain truth for read-only previews using current discovery evidence."""

        target = str(target_id or "").lower()
        discovered = self.discovery.discover_emulators(console_only=True)
        for domain in self._domain_inventory(discovered):
            if domain.get("id") == target or domain.get("base_id") == target:
                return domain
        return domain_record_by_id(
            target,
            self.drive_root,
            discovered_infos=discovered,
            registry=self.discovery.registry,
        )

    def _domain_ids_by_classification(
        self, domains: Iterable[Dict[str, Any]], classifications: set[str]
    ) -> List[str]:
        return [
            str(domain.get("id"))
            for domain in domains
            if str(domain.get("classification")) in classifications
        ]

    def _snapshot_domain_ids(self) -> set[str]:
        return {
            str(domain.get("id"))
            for domain in self._domain_inventory()
            if domain.get("snapshot_enabled") is True
        }

    @staticmethod
    def _first_hint(hints: Optional[Iterable[str]]) -> Optional[str]:
        for hint in hints or []:
            return str(hint)
        return None

    def _latest_console_wizard_operations(self) -> Dict[str, Any]:
        log_path = self.drive_root / self.LOG_RELATIVE
        result: Dict[str, Any] = {
            "last_generate_configs": None,
            "last_set_defaults": None,
            "latest_target_files": [],
            "latest_live_writes": [],
            "latest_live_write_candidates": [],
        }
        if not log_path.exists():
            return result

        entries: List[Dict[str, Any]] = []
        try:
            for line in log_path.read_text(encoding="utf-8").splitlines():
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if entry.get("panel") == "console_wizard":
                    entries.append(entry)
        except OSError as exc:
            logger.warning("Failed to read Console Wizard log context: %s", exc)
            return result

        for entry in reversed(entries):
            action = entry.get("action")
            if result["last_generate_configs"] is None and action in {
                "generate_configs",
                "sync_from_chuck",
                "execution_card_apply",
            }:
                result["last_generate_configs"] = self._operation_summary(entry)
            if result["last_set_defaults"] is None and action == "set_defaults":
                result["last_set_defaults"] = self._operation_summary(entry)
            if result["last_generate_configs"] and result["last_set_defaults"]:
                break

        latest = result["last_generate_configs"] or {}
        target_files = latest.get("target_files") or []
        result["latest_target_files"] = target_files
        result["latest_live_write_candidates"] = [
            item for item in target_files
            if not str(item).replace("\\", "/").startswith("configs/console_wizard/")
        ]
        result["latest_live_writes"] = self._existing_files_written_at_operation(
            result["latest_live_write_candidates"],
            latest.get("timestamp"),
        )
        return result

    def _operation_summary(self, entry: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "action": entry.get("action"),
            "timestamp": entry.get("timestamp"),
            "device_id": entry.get("device_id"),
            "emulators": entry.get("emulators") or [],
            "target_files": entry.get("target_files") or [],
            "backup_path": entry.get("backup_path"),
        }

    def _existing_files_written_at_operation(
        self, candidates: List[str], timestamp: Optional[str]
    ) -> List[str]:
        if not timestamp:
            return []
        try:
            operation_time = datetime.fromisoformat(timestamp).timestamp()
        except ValueError:
            return []

        written: List[str] = []
        for raw_path in candidates:
            path = self._resolve_context_path(str(raw_path))
            try:
                if path.exists() and path.stat().st_mtime >= operation_time - 5:
                    written.append(str(raw_path))
            except OSError:
                continue
        return written

    def _resolve_context_path(self, raw_path: str) -> Path:
        path = Path(raw_path)
        return path if path.is_absolute() else self.drive_root / path

    def _path_key(self, path: Optional[Path]) -> Optional[str]:
        if path is None:
            return None
        return str(path).replace("\\", "/").lower()

    def _wizard_target_context(
        self,
        target_id: str,
        health_by_target: Dict[str, Dict[str, Any]],
        last_operations: Dict[str, Any],
        domain: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        domain = domain or self._domain_for(target_id)
        health = health_by_target.get(target_id, {})
        snapshot_file = health.get("current_file") or self._relative_or_none(
            self._current_config_path(target_id)
        )
        snapshot_path = self.drive_root / Path(snapshot_file) if snapshot_file else None
        live_path = self._live_candidate_path(target_id)
        live_file = self._relative_or_none(live_path) if live_path else None
        latest_live_writes = {
            self._path_key(self._resolve_context_path(item))
            for item in last_operations.get("latest_live_writes", [])
        }
        live_path_key = self._path_key(live_path)
        was_latest_write = bool(live_path_key and live_path_key in latest_live_writes)
        sanctioned = (
            is_allowed_file(live_path, self.drive_root, self.sanctioned_paths)
            if live_path
            else False
        )
        portable = self._is_portable_path(live_path)

        classification = str(domain.get("classification") or "")
        live_status = "not_written"
        if classification in {STATUS_DEFERRED, STATUS_PREVIEW_ONLY, STATUS_EXCLUDED, STATUS_UNSUPPORTED_DEAD}:
            live_status = classification
        if was_latest_write:
            live_status = "written"
        elif live_path and not live_path.exists():
            live_status = "missing"
        elif live_path and not sanctioned:
            live_status = "blocked"

        reason = self._target_reason(target_id, live_path, sanctioned, was_latest_write)
        return {
            "id": target_id,
            "display_name": domain.get("display_name") or domain.get("name") or self._target_display_name(target_id),
            "classification": classification,
            "ownership": domain.get("ownership"),
            "classification_reason": domain.get("reason"),
            "snapshot_file": snapshot_file,
            "snapshot_status": health.get("status") or ("exists" if snapshot_path and snapshot_path.exists() else "missing"),
            "live_config_file": live_file,
            "live_config_status": live_status,
            "controller_config": domain.get("controller_config"),
            "controller_config_scope": domain.get("controller_config_scope"),
            "controller_config_path_hints": domain.get("controller_config_path_hints"),
            "controller_config_read_support": domain.get("controller_config_read_support"),
            "controller_config_preview_support": domain.get("controller_config_preview_support"),
            "controller_config_write_support": domain.get("controller_config_write_support"),
            "controller_config_read_strategy": domain.get("controller_config_read_strategy"),
            "controller_config_preview_strategy": domain.get("controller_config_preview_strategy"),
            "controller_config_support_evidence": domain.get("controller_config_support_evidence"),
            "controller_config_path_resolution": domain.get("controller_config_path_resolution"),
            "renderer": domain.get("renderer") or renderer_metadata_for(target_id),
            "portable": portable,
            "sanctioned": sanctioned if live_path else False,
            "reason": reason,
            "renderer_status": self._renderer_status(target_id),
            "last_written_at": self._iso_mtime(live_path) if live_path and live_path.exists() else None,
        }

    def _runtime_capability_contract(
        self,
        domain: Dict[str, Any],
        health_by_target: Dict[str, Dict[str, Any]],
        last_operations: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Return the runtime truth the UI and Wiz should render for one emulator.

        Static policy tells us who owns an emulator lane. Runtime capability adds
        filesystem, snapshot, sanctioned-path, and last-write evidence so the
        operator can audit why Wizard can or cannot act.
        """

        target_id = str(domain.get("id") or "").lower()
        classification = str(domain.get("classification") or "")
        controller_config = domain.get("controller_config") or {}
        path_resolution = controller_config.get("path_resolution") or {}
        capability_path_resolution = dict(path_resolution)
        config_path_status = str(capability_path_resolution.get("status") or "unresolved")
        config_exists = bool(path_resolution.get("exists"))
        read_supported = bool(controller_config.get("read_support"))
        preview_supported = bool(controller_config.get("preview_support"))
        apply_supported = bool(controller_config.get("write_support"))
        snapshot_enabled = bool(domain.get("snapshot_enabled"))
        live_write_enabled = bool(domain.get("live_write_enabled"))

        read_status = self._read_capability_status(read_supported, config_exists, config_path_status)
        controller_path = self._resolved_controller_config_path(capability_path_resolution)
        controller_path_portable = self._is_portable_path(controller_path)
        if target_id == "pcsx2":
            controller_path_sanctioned = self._pcsx2_exact_target_ready(controller_path)
        else:
            controller_path_sanctioned = (
                is_allowed_file(controller_path, self.drive_root, self.sanctioned_paths)
                if controller_path and controller_path_portable
                else False
            )
        if read_status == "ready" and controller_path and not controller_path_sanctioned:
            config_path_status = "blocked_unsanctioned"
            read_status = "blocked"
            capability_path_resolution.update(
                {
                    "status": config_path_status,
                    "reason": "Resolved controller config path is not sanctioned by manifest.",
                }
            )
        preview_status = self._preview_capability_status(preview_supported, read_status)

        live_path = self._live_candidate_path(target_id)
        live_file = self._relative_or_none(live_path) if live_path else None
        if target_id == "pcsx2":
            sanctioned = self._pcsx2_exact_target_ready(live_path)
        else:
            sanctioned = (
                is_allowed_file(live_path, self.drive_root, self.sanctioned_paths)
                if live_path
                else False
            )
        apply_status = self._apply_capability_status(
            classification=classification,
            apply_supported=apply_supported,
            live_write_enabled=live_write_enabled,
            live_path=live_path,
            sanctioned=sanctioned,
        )
        if apply_status == "ready" and read_status != "ready":
            apply_status = "blocked"

        current_path = self._current_config_path(target_id) if target_id else None
        default_path = self._default_config_path(target_id) if target_id else None
        health = health_by_target.get(target_id, {})
        snapshot_status = health.get("status") or (
            "exists" if current_path and current_path.exists() else "missing"
        )
        restore_status = self._restore_capability_status(snapshot_enabled, default_path)

        latest_live_writes = {
            self._path_key(self._resolve_context_path(item))
            for item in last_operations.get("latest_live_writes", [])
        }
        live_path_key = self._path_key(live_path)
        live_config_status = "not_written"
        if live_path_key and live_path_key in latest_live_writes:
            live_config_status = "written"
        elif live_path and not live_path.exists():
            live_config_status = "missing"
        elif live_path and not sanctioned:
            live_config_status = "blocked"

        reason = self._capability_reason(
            domain=domain,
            path_resolution=capability_path_resolution,
            read_status=read_status,
            preview_status=preview_status,
            apply_status=apply_status,
            restore_status=restore_status,
        )

        return {
            "id": target_id,
            "detected": bool(domain.get("discovered")),
            "ownership": domain.get("ownership"),
            "ownership_lane": domain.get("ownership_lane"),
            "lane_status": self._lane_status(classification),
            "classification": classification,
            "format": domain.get("config_format") or "unknown",
            "config_path_status": config_path_status,
            "config_path": capability_path_resolution.get("resolved_path") or live_file,
            "read_status": read_status,
            "preview_status": preview_status,
            "apply_status": apply_status,
            "restore_status": restore_status,
            "snapshot_status": snapshot_status,
            "live_config_status": live_config_status,
            "reason": reason,
            "standard_message": self._standard_capability_message(
                classification=classification,
                read_status=read_status,
                preview_status=preview_status,
                apply_status=apply_status,
                restore_status=restore_status,
                reason=reason,
            ),
            "diagnostic_details": {
                "path_resolution": capability_path_resolution,
                "snapshot_file": self._relative_or_none(current_path) if current_path else None,
                "defaults_file": self._relative_or_none(default_path) if default_path else None,
                "live_config_file": live_file,
                "sanctioned": sanctioned if live_path else False,
                "controller_config_sanctioned": controller_path_sanctioned if controller_path else False,
                "portable": self._is_portable_path(live_path),
                "controller_config_portable": controller_path_portable,
                "renderer": domain.get("renderer") or renderer_metadata_for(target_id),
                "read_supported": read_supported,
                "preview_supported": preview_supported,
                "apply_supported": apply_supported,
                "snapshot_enabled": snapshot_enabled,
                "live_write_enabled": live_write_enabled,
            },
        }

    @staticmethod
    def _lane_status(classification: str) -> str:
        return {
            STATUS_LIVE: "live_write",
            STATUS_SNAPSHOT_ONLY: "snapshot_only",
            STATUS_PREVIEW_ONLY: "preview_only",
            STATUS_DEFERRED: "deferred",
            STATUS_EXCLUDED: "excluded",
            STATUS_UNSUPPORTED_DEAD: "unsupported",
        }.get(classification, "unknown")

    def _resolved_controller_config_path(self, path_resolution: Dict[str, Any]) -> Optional[Path]:
        resolved_path = path_resolution.get("resolved_path")
        if not resolved_path:
            return None
        return self.drive_root / Path(str(resolved_path))

    @staticmethod
    def _read_capability_status(supported: bool, config_exists: bool, path_status: str) -> str:
        if not supported:
            return "unsupported"
        if config_exists:
            return "ready"
        if path_status in {
            "ambiguous_existing",
            "blocked_unsanctioned",
            "candidate_missing",
            "pattern_only",
            "unresolved",
            "outside_root",
            "user_profile_not_portable",
        }:
            return "blocked"
        return "unknown"

    @staticmethod
    def _preview_capability_status(supported: bool, read_status: str) -> str:
        if not supported:
            return "unsupported"
        if read_status == "ready":
            return "ready"
        return "blocked"

    @staticmethod
    def _apply_capability_status(
        *,
        classification: str,
        apply_supported: bool,
        live_write_enabled: bool,
        live_path: Optional[Path],
        sanctioned: bool,
    ) -> str:
        if classification == STATUS_EXCLUDED:
            return "excluded"
        if classification == STATUS_DEFERRED:
            return "deferred"
        if classification == STATUS_UNSUPPORTED_DEAD:
            return "unsupported"
        if not live_write_enabled:
            if classification == STATUS_SNAPSHOT_ONLY:
                return "snapshot_only"
            if classification == STATUS_PREVIEW_ONLY:
                return "preview_only"
            return "not_authorized"
        if not apply_supported:
            return "unsupported"
        if live_path and not sanctioned:
            return "blocked"
        return "ready"

    @staticmethod
    def _restore_capability_status(snapshot_enabled: bool, default_path: Optional[Path]) -> str:
        if not snapshot_enabled:
            return "unsupported"
        if default_path and default_path.exists():
            return "ready"
        return "missing_defaults"

    @staticmethod
    def _capability_reason(
        *,
        domain: Dict[str, Any],
        path_resolution: Dict[str, Any],
        read_status: str,
        preview_status: str,
        apply_status: str,
        restore_status: str,
    ) -> str:
        if read_status == "blocked":
            return str(path_resolution.get("reason") or "Controller config cannot be read from a deterministic safe path.")
        if preview_status == "blocked":
            return "Preview is blocked until the current config can be read safely."
        if apply_status in {"snapshot_only", "preview_only", "deferred", "excluded", "unsupported", "not_authorized"}:
            return str(domain.get("reason") or "Wizard has no live apply authority for this emulator lane.")
        if apply_status == "blocked":
            return "Live apply target is blocked by path safety policy."
        if restore_status == "missing_defaults":
            return "Restore is unavailable until a default snapshot exists."
        return str(domain.get("reason") or "Wizard capability is available.")

    @staticmethod
    def _standard_capability_message(
        *,
        classification: str,
        read_status: str,
        preview_status: str,
        apply_status: str,
        restore_status: str,
        reason: str,
    ) -> str:
        if classification == STATUS_EXCLUDED:
            return "This domain belongs outside normal Controller Wizard workflow."
        if classification == STATUS_DEFERRED:
            return "This emulator is deferred until its portable config path is proven."
        if classification == STATUS_UNSUPPORTED_DEAD:
            return "Controller Wizard does not support this emulator in the current phase."
        if read_status == "blocked":
            return "Config cannot be inspected yet. Verify the emulator install path."
        if apply_status == "ready" and restore_status in {"ready", "missing_defaults"}:
            return "Ready for guarded Preview -> Apply -> Backup -> Restore."
        if preview_status == "ready":
            return "Readable and previewable; live apply is not enabled for this lane."
        return reason

    def _live_candidate_path(self, target_id: str) -> Optional[Path]:
        if target_id == "retroarch":
            runtime = self._retroarch_targets.inspect()
            base_config = str(runtime.get("base_config") or "").strip()
            return Path(base_config) if base_config else None
        if target_id == "pcsx2":
            candidate_path = self.drive_root / pcsx2_controller_config.PCSX2_TARGET_RELATIVE_PATH
            if candidate_path.exists():
                return candidate_path
            return None

        candidates = self._live_candidate_hints(target_id)
        if not candidates:
            return None
        return self._best_live_candidate_path(candidates)

    @staticmethod
    def _live_candidate_hints(target_id: str) -> Tuple[Path, ...]:
        candidates = WIZARD_LIVE_TARGET_CANDIDATES.get(target_id)
        if candidates is None:
            return ()
        if isinstance(candidates, Path):
            return (candidates,)
        return tuple(candidates)

    def _best_live_candidate_path(self, candidates: Tuple[Path, ...]) -> Optional[Path]:
        """Choose a deterministic live target without inventing emulator installs."""

        existing_files: List[Path] = []
        existing_parent_targets: List[Path] = []
        missing_targets: List[Path] = []

        for candidate in candidates:
            resolved = self._resolve_live_candidate_hint(candidate)
            if resolved is None:
                continue
            if resolved.is_file():
                existing_files.append(resolved)
            elif resolved.parent.is_dir():
                existing_parent_targets.append(resolved)
            else:
                missing_targets.append(resolved)

        for bucket in (existing_files, existing_parent_targets, missing_targets):
            if bucket:
                return bucket[0]
        return None

    def _resolve_live_candidate_hint(self, candidate: Path) -> Optional[Path]:
        candidate_text = candidate.as_posix()
        if "*" not in candidate_text:
            return candidate if candidate.is_absolute() else self.drive_root / candidate

        existing_files = sorted(
            (path for path in self.drive_root.glob(candidate_text) if path.is_file()),
            key=lambda path: path.as_posix().lower(),
        )
        if existing_files:
            return existing_files[-1]

        parent_matches = sorted(
            (path for path in self.drive_root.glob(candidate.parent.as_posix()) if path.is_dir()),
            key=lambda path: path.as_posix().lower(),
        )
        if parent_matches:
            return parent_matches[-1] / candidate.name

        materialized = Path(*(part.replace("*", "") or "default" for part in candidate.parts))
        return self.drive_root / materialized

    def _is_portable_path(self, path: Optional[Path]) -> bool:
        if path is None:
            return False
        try:
            path.relative_to(self.drive_root)
            return True
        except ValueError:
            return False

    def _pcsx2_exact_target_ready(self, path: Optional[Path]) -> bool:
        if path is None:
            return False
        relative_path = self._relative_or_none(path) or ""
        if relative_path.casefold() != pcsx2_controller_config.PCSX2_TARGET_RELATIVE_TEXT.casefold():
            return False
        resolution = pcsx2_controller_config.resolve_pcsx2_keyboard_target(
            self.drive_root,
            manifest=self.manifest,
        )
        return resolution.get("status") == "ready"

    def _target_display_name(self, target_id: str) -> str:
        return {
            "retroarch": "RetroArch",
            "dolphin": "Dolphin",
            "pcsx2": "PCSX2",
            "cemu": "Cemu",
            "rpcs3": "RPCS3",
            "redream": "Dreamcast / ReDream",
            "duckstation": "DuckStation",
            "ppsspp": "PPSSPP",
            "yuzu": "Yuzu",
            "citra": "Citra",
            "xenia": "Xenia",
            "vita3k": "Vita3K",
        }.get(target_id, target_id)

    def _renderer_status(self, target_id: str) -> str:
        domain = self._domain_for(target_id)
        classification = str(domain.get("classification") or "")
        if classification == STATUS_LIVE:
            return "implemented"
        if classification == STATUS_SNAPSHOT_ONLY:
            return "snapshot_only_live_renderer_not_proven"
        if classification == STATUS_PREVIEW_ONLY:
            return "preview_only_live_renderer_not_proven"
        if classification == STATUS_DEFERRED:
            return "deferred_portable_path_missing"
        return classification or "unsupported"

    def _target_reason(
        self,
        target_id: str,
        live_path: Optional[Path],
        sanctioned: bool,
        was_latest_write: bool,
    ) -> Optional[str]:
        domain = self._domain_for(target_id)
        classification = str(domain.get("classification") or "")
        if was_latest_write:
            return "Latest Console Wizard generate/apply evidence indicates this live config was written."
        if target_id == "pcsx2" and live_path and not sanctioned:
            return "Portable PCSX2.ini is found, but the path is not sanctioned by manifest; no read or write will run."
        if classification != STATUS_LIVE:
            return str(domain.get("reason") or "Domain is not live-write enabled.")
        if live_path and not sanctioned:
            return "Live config target is not currently sanctioned by manifest."
        if live_path and not live_path.exists():
            return "Live config target does not exist."
        return None

    def _select_auto_configure_device(
        self,
        *,
        device_id: Optional[str],
        devices: Optional[List[Dict[str, Any]]] = None,
        user_profile_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Adapt the strict live P1 roster to the legacy batch-plan envelope."""

        if not isinstance(device_id, str) or not device_id.strip():
            return {
                "status": "device_selection_required",
                "message": "Select a current local controller before previewing configuration.",
                "device": None,
            }

        roster = self.resolve_live_device_roster(
            [{"player": 1, "device_id": device_id.strip()}],
            devices=devices,
            user_profile_id=user_profile_id,
        )
        if roster.get("status") != "ready":
            blocker = next(iter(roster.get("blockers") or []), {})
            return {
                "status": str(roster.get("status") or "blocked"),
                "message": str(blocker.get("reason") or "The selected controller is not ready."),
                "device": None,
                "blockers": roster.get("blockers") or [],
            }

        selected = roster["players"][0]["live_device"]
        try:
            from backend.services.input_profile_generator import (
                classify_device,
                select_canonical_for_device,
            )
        except Exception as exc:  # pragma: no cover - import sanity
            return {"status": "device_classifier_error", "message": str(exc), "device": None}

        canonical = select_canonical_for_device(selected)
        device_class = classify_device(selected)
        normalized_device_class = str(device_class or "").lower()
        if (
            not normalized_device_class
            or normalized_device_class == "unknown"
            or normalized_device_class.startswith("arcade")
        ):
            device_class = "xinput_gamepad" if selected.get("xinput") else "gamepad"
        return {
            "status": "selected",
            "device": {
                **selected,
                "device_class": device_class,
                "canonical_face_buttons": {
                    "south": canonical.get("south"),
                    "east": canonical.get("east"),
                    "west": canonical.get("west"),
                    "north": canonical.get("north"),
                },
            },
        }

    def _legacy_select_auto_configure_device(
        self,
        *,
        device_id: Optional[str],
        devices: Optional[List[Dict[str, Any]]] = None,
        user_profile_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Retain the pre-roster selector for rollback inspection only."""

        try:
            from backend.services.input_profile_generator import (
                classify_device,
                select_canonical_for_device,
            )
        except Exception as exc:  # pragma: no cover - import sanity
            return {"status": "device_classifier_error", "message": str(exc), "device": None}

        if devices is None:
            try:
                from backend.services.device_scanner import scan_devices

                devices = scan_devices()
            except Exception as exc:
                return {
                    "status": "scanner_error",
                    "message": f"Device scan unavailable: {exc}",
                    "device": None,
                }

        exclusions = gamepad_prefs.read_wizard_cabinet_exclusions(
            self.drive_root,
            user_profile_id=user_profile_id,
        ).get("exclusions") or []
        devices = [
            device for device in (devices or [])
            if not gamepad_prefs.wizard_device_is_excluded(device, exclusions)
        ]
        if not devices:
            saved_device = self._saved_gamepad_preference_device(user_profile_id=user_profile_id)
            if saved_device is not None:
                return {
                    "status": "selected",
                    "device": saved_device,
                }
            return {
                "status": "no_devices",
                "message": "No input devices detected.",
                "device": None,
            }

        def device_vid_pid_key(device: Dict[str, Any]) -> str:
            raw_vid_pid = str(device.get("vid_pid") or "").strip().lower().replace("-", ":")
            if raw_vid_pid:
                return raw_vid_pid
            vendor_id = str(
                device.get("vendor_id")
                or device.get("vid")
                or device.get("idVendor")
                or ""
            ).strip().lower()
            product_id = str(
                device.get("product_id")
                or device.get("pid")
                or device.get("idProduct")
                or ""
            ).strip().lower()
            if vendor_id and product_id:
                return f"{vendor_id}:{product_id}"
            return ""

        def is_led_controller(device: Dict[str, Any]) -> bool:
            role = str(
                device.get("suggested_role")
                or device.get("role")
                or device.get("device_class")
                or ""
            ).strip().lower()
            domain = str(device.get("controller_domain") or "").strip().lower()
            vid_pid = device_vid_pid_key(device)
            text = " ".join(
                str(device.get(key) or "")
                for key in (
                    "product",
                    "name",
                    "manufacturer",
                    "interface",
                    "device_class",
                    "description",
                )
            ).lower()
            return (
                role == "led_controller"
                or domain == "led_blinky"
                or vid_pid in {f"fafa:00f{i}" for i in range(8)}
                or "led-wiz" in text
                or "ledwiz" in text
            )

        def is_arcade_encoder(device: Dict[str, Any]) -> bool:
            if is_led_controller(device):
                return False
            role = str(
                device.get("suggested_role")
                or device.get("role")
                or device.get("type")
                or ""
            ).strip().lower()
            text = " ".join(
                str(device.get(key) or "")
                for key in (
                    "product",
                    "name",
                    "manufacturer",
                    "interface",
                    "device_class",
                )
            ).lower()
            return role == "arcade_encoder" or any(
                marker in text
                for marker in (
                    "arcade_encoder",
                    "arcade encoder",
                    "keyboard_encoder",
                    "keyboard encoder",
                    "pactotech",
                    "ipac",
                    "i-pac",
                    "ultimarc",
                    "encoder board",
                )
            )

        def is_gamepad_class(device: Dict[str, Any]) -> bool:
            if is_led_controller(device) or is_arcade_encoder(device):
                return False
            if device.get("selectable_by_wizard") is False:
                return False
            domain = str(device.get("controller_domain") or "").strip().lower()
            if domain and domain not in {"controller_wizard", "console_wizard"}:
                return False
            role = str(device.get("suggested_role") or device.get("role") or "").lower()
            text = " ".join(
                str(device.get(key) or "")
                for key in ("product", "name", "manufacturer", "interface")
            ).lower()
            return (
                "gamepad" in role
                or "controller" in role
                or bool(device.get("xinput"))
                or any(
                    marker in text
                    for marker in (
                        "gamepad",
                        "controller",
                        "xinput",
                        "dualshock",
                        "8bitdo",
                        "switch pro",
                    )
                )
            )

        selected = None
        if device_id:
            selected = next(
                (device for device in devices if device.get("device_id") == device_id),
                None,
            )
            if selected is not None and is_led_controller(selected):
                return {
                    "status": "no_suitable_device",
                    "message": "Selected device is LEDBlinky lighting hardware; use LED/Blinky for lighting.",
                    "device": None,
                }
            if selected is not None and is_arcade_encoder(selected):
                return {
                    "status": "no_suitable_device",
                    "message": "Selected device is an arcade encoder; use Controller Chuck for cabinet controls.",
                    "device": None,
                }
            if selected is not None and not is_gamepad_class(selected):
                return {
                    "status": "no_suitable_device",
                    "message": "Selected device is not a Controller Wizard handheld/gamepad.",
                    "device": None,
                }
        if selected is None:
            selected = next((device for device in devices if is_gamepad_class(device)), None)

        if selected is None:
            saved_device = self._saved_gamepad_preference_device(user_profile_id=user_profile_id)
            if saved_device is not None:
                return {
                    "status": "selected",
                    "device": {
                        **saved_device,
                        "warning": (
                            "Only Controller Chuck/cabinet devices were detected; using saved "
                            "Controller Wizard gamepad mapping."
                        ),
                    },
                }
            return {
                "status": "no_suitable_device",
                "message": "No handheld/gamepad input device found for Console Wizard.",
                "device": None,
            }

        canonical = select_canonical_for_device(selected)
        device_class = classify_device(selected)
        if is_gamepad_class(selected):
            normalized_device_class = str(device_class or "").lower()
            if (
                not normalized_device_class
                or normalized_device_class == "unknown"
                or normalized_device_class.startswith("arcade")
            ):
                device_class = "xinput_gamepad" if selected.get("xinput") else "gamepad"
        return {
            "status": "selected",
            "device": {
                "product": selected.get("product") or selected.get("name") or "Unknown Device",
                "device_id": selected.get("device_id"),
                "device_class": device_class,
                "manufacturer": selected.get("manufacturer"),
                "vid": selected.get("vid"),
                "pid": selected.get("pid"),
                "vid_pid": selected.get("vid_pid"),
                "suggested_role": selected.get("suggested_role"),
                "joystick_index": selected.get("joystick_index"),
                "interface": selected.get("interface"),
                "xinput": bool(selected.get("xinput")),
                "connected": bool(selected.get("connected", True)),
                "source": selected.get("source") or "live_device_scan",
                "canonical_face_buttons": {
                    "south": canonical.get("south"),
                    "east": canonical.get("east"),
                    "west": canonical.get("west"),
                    "north": canonical.get("north"),
                },
            },
        }

    def cemu_profile_binding(
        self,
        *,
        user_profile_id: Optional[str],
        device_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Resolve the only proven Cemu 1.26.2 controller binding.

        The saved Wizard profile supplies semantic controls. A live XInput
        device in slot zero supplies Cemu's physical binding. Neither may be
        substituted by the stale Cemu XML or a disconnected saved-device row.
        """

        normalized_user_profile_id = str(user_profile_id or "").strip()
        blockers: List[Dict[str, str]] = []
        preference_result = self._load_gamepad_preferences(
            user_profile_id=normalized_user_profile_id or None,
        )
        preferences = preference_result.get("preferences")
        preferences = preferences if isinstance(preferences, Mapping) else {}
        profile_id = str(preferences.get("profile_id") or "").strip()
        controller_profile = get_profile_details(profile_id) if profile_id else None
        controller_profile = controller_profile if isinstance(controller_profile, Mapping) else {}

        if not normalized_user_profile_id:
            blockers.append({
                "code": "user_profile_required",
                "reason": "Select an Arcade Assistant user profile before configuring Cemu.",
            })
        if profile_id != "8bitdo_ultimate":
            blockers.append({
                "code": "unsupported_controller_profile",
                "reason": (
                    "This proven Cemu lane currently supports only the saved "
                    "8BitDo Ultimate profile in XInput mode."
                ),
            })
        mappings = preferences.get("mappings")
        if not isinstance(mappings, Mapping) or not mappings:
            blockers.append({
                "code": "gamepad_preferences_missing",
                "reason": "Run Wizard's guided controller setup and save the 8BitDo mapping first.",
            })

        selection = self._select_auto_configure_device(
            device_id=device_id,
            user_profile_id=normalized_user_profile_id or None,
        )
        device = selection.get("device")
        device = device if isinstance(device, Mapping) else {}
        if selection.get("status") != "selected" or not device:
            blockers.append({
                "code": "controller_not_connected",
                "reason": str(selection.get("message") or "No live Controller Wizard gamepad is connected."),
            })
        elif (
            device.get("device_id") == "saved-gamepad-preferences"
            or device.get("source") == "saved_gamepad_preferences"
            or device.get("connected") is False
        ):
            blockers.append({
                "code": "controller_not_connected",
                "reason": "The saved 8BitDo mapping exists, but the physical controller is not detected.",
            })

        device_text = " ".join(
            str(device.get(key) or "")
            for key in ("product", "device_class", "interface", "source")
        ).casefold()
        xinput = bool(device.get("xinput")) or "xinput" in device_text
        if device and not xinput:
            blockers.append({
                "code": "xinput_mode_required",
                "reason": "Put the 8BitDo controller in XInput mode; SDL and DirectInput are not enabled for this Cemu lane.",
            })

        raw_slot = device.get("joystick_index")
        try:
            slot = int(raw_slot)
        except (TypeError, ValueError):
            slot = None
        if device and slot not in range(4):
            blockers.append({
                "code": "xinput_slot_unverified",
                "reason": "Cemu requires the selected 8BitDo to be verified in one live XInput slot (0 through 3).",
            })

        canonical_mapping = normalize_to_canonical_gamepad_mapping(
            preferences,
            controller_profile,
        )
        controller_binding = {
            "connected": bool(device) and not any(
                blocker["code"] == "controller_not_connected" for blocker in blockers
            ),
            "device_id": device.get("device_id"),
            "product": device.get("product"),
            "api": "XInput" if xinput else None,
            "uuid": str(slot) if slot is not None else None,
            "slot": slot,
            "display_name": f"Controller {slot + 1}" if slot is not None else None,
            "source": device.get("source"),
        }
        mapping_assessment = self._cemu_native_mapping_assessment(
            canonical_mapping,
            controller_binding,
        )
        if mapping_assessment.get("ready") is not True:
            blockers.append({
                "code": str(mapping_assessment.get("code") or "cemu_mapping_incomplete"),
                "reason": str(
                    mapping_assessment.get("reason")
                    or "The saved controller mapping cannot produce a complete native Cemu profile."
                ),
            })
        stable_mapping = dict(canonical_mapping)
        stable_mapping.pop("generated_at", None)
        binding_projection = {
            "user_profile_id": normalized_user_profile_id,
            "controller_profile_id": profile_id or None,
            "device_id": device.get("device_id"),
            "product": device.get("product"),
            "api": "XInput" if xinput else None,
            "slot": slot,
            "canonical_mapping": stable_mapping,
        }
        fingerprint = hashlib.sha256(
            json.dumps(binding_projection, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        ).hexdigest()

        overrides = self._cemu_game_profile_overrides()
        return {
            "status": "ready" if not blockers else "blocked",
            "safe_to_apply": not blockers,
            "user_profile_id": normalized_user_profile_id or None,
            "controller_profile_id": profile_id or None,
            "controller_profile_name": controller_profile.get("name"),
            "canonical_mapping": canonical_mapping,
            "controller_binding": controller_binding,
            "controller_binding_fingerprint": fingerprint,
            "mapping_coverage": mapping_assessment.get("mapping_coverage"),
            "mapping_assessment": mapping_assessment,
            "game_profile_overrides": overrides,
            "blockers": blockers,
        }

    def _cemu_native_mapping_assessment(
        self,
        canonical_mapping: Mapping[str, Any],
        controller_binding: Mapping[str, Any],
    ) -> Dict[str, Any]:
        preview = preview_cemu_controller_config(self.drive_root)
        candidate = self._cemu_controller0_candidate(preview)
        if candidate is None:
            return {
                "ready": False,
                "code": "cemu_controller_profile_missing",
                "reason": "Cemu controllerProfiles/controller0.xml is missing or not readable.",
                "mapping_coverage": None,
            }
        try:
            target_path = Path(str(candidate.get("path") or "")).resolve()
            render = render_canonical_to_cemu_profile_preview(
                target_path.read_text(encoding="utf-8"),
                {
                    **dict(canonical_mapping),
                    "controller_binding": dict(controller_binding),
                },
                selected_profile_id=str(
                    (canonical_mapping.get("selected_profile") or {}).get("profile_id")
                    or ""
                ) or None,
            )
        except Exception as exc:
            return {
                "ready": False,
                "code": "cemu_mapping_assessment_failed",
                "reason": f"Cemu mapping could not be verified: {type(exc).__name__}: {exc}",
                "mapping_coverage": None,
            }

        coverage = render.get("mapping_coverage")
        coverage = coverage if isinstance(coverage, Mapping) else None
        render_status = str(render.get("status") or "")
        if coverage is None:
            return {
                "ready": False,
                "code": "unsupported_cemu_profile_format",
                "reason": "Cemu controller0.xml is not the native emulated_controller format required by this lane.",
                "mapping_coverage": None,
                "renderer_status": render_status,
            }
        if coverage.get("complete") is not True or render_status not in {"preview_ready", "no_changes"}:
            return {
                "ready": False,
                "code": "cemu_mapping_incomplete",
                "reason": "The saved profile does not cover every required Cemu control; no write is allowed.",
                "mapping_coverage": dict(coverage),
                "renderer_status": render_status,
                "warnings": render.get("warnings") or [],
            }
        return {
            "ready": True,
            "code": "cemu_mapping_complete",
            "reason": "All required native Cemu controls and the live XInput binding are verified.",
            "mapping_coverage": dict(coverage),
            "renderer_status": render_status,
        }

    def _cemu_game_profile_overrides(self) -> List[Dict[str, str]]:
        preview = preview_cemu_controller_config(self.drive_root)
        candidate = preview.get("chosen_candidate")
        candidate = candidate if isinstance(candidate, Mapping) else {}
        raw_path = candidate.get("path")
        if not raw_path:
            return []
        cemu_root = Path(str(raw_path)).resolve().parent.parent
        game_profiles_root = cemu_root / "gameProfiles"
        if not game_profiles_root.is_dir():
            return []

        overrides: List[Dict[str, str]] = []
        for ini_path in sorted(game_profiles_root.rglob("*.ini")):
            try:
                lines = ini_path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            controller_keys = sorted({
                match.group(1)
                for line in lines
                if (match := re.match(r"\s*(controller\d+)\s*=", line, flags=re.IGNORECASE))
            })
            if not controller_keys:
                continue
            overrides.append({
                "relative_path": self._relative_or_none(ini_path) or ini_path.name,
                "controller_keys": ",".join(controller_keys),
                "reason": "This per-game Cemu profile can supersede the global controller0.xml binding.",
            })
        return overrides

    def _validated_controls(
        self,
        controls_override: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Load and validate Chuck/cabinet control truth for batch planning."""

        controls = controls_override
        if controls is None:
            controls_blob = self.mapping_service.load_current()
            controls = controls_blob.get("mappings") or {}
        if not controls:
            raise HTTPException(
                status_code=404,
                detail="controls.json is empty - run Controller Chuck first.",
            )

        missing_keys = self.REQUIRED_LOGICAL_KEYS - set(controls.keys())
        if missing_keys:
            raise HTTPException(
                status_code=409,
                detail={
                    "error": "incomplete_mapping",
                    "message": "Controller mapping is missing required logical keys",
                    "missing_keys": sorted(missing_keys),
                },
            )
        return controls

    def _auto_configure_control_source(
        self,
        *,
        controls_override: Optional[Dict[str, Any]] = None,
        user_profile_id: Optional[str] = None,
        device: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """Return the mapping source for the first-screen gamepad batch flow."""

        if controls_override is not None:
            return self._validated_controls(controls_override), self._chuck_mapping_source_metadata()

        preference_result = self._load_gamepad_preferences(user_profile_id=user_profile_id)
        preferences = preference_result.get("preferences")
        preferences = preferences if isinstance(preferences, dict) else {}
        mappings = preferences.get("mappings")
        if not isinstance(mappings, dict) or not mappings:
            raise HTTPException(
                status_code=409,
                detail={
                    "error": "gamepad_preferences_missing",
                    "message": (
                        "Console Wizard configure-all needs saved guided gamepad "
                        "preferences. Run the guided controller setup, then preview again."
                    ),
                    "gamepad_preferences_path": (
                        preference_result.get("path")
                        or self.GAMEPAD_PREFERENCES_RELATIVE.as_posix()
                    ),
                },
            )

        profile_id = str(preferences.get("profile_id") or "").strip()
        profile = get_profile_details(profile_id) if profile_id else None
        if not isinstance(profile, dict):
            raise HTTPException(
                status_code=409,
                detail={
                    "error": "gamepad_profile_missing",
                    "message": (
                        "Saved gamepad preferences do not reference a known controller profile."
                    ),
                    "profile_id": profile_id or None,
                    "gamepad_preferences_path": (
                        preference_result.get("path")
                        or self.GAMEPAD_PREFERENCES_RELATIVE.as_posix()
                    ),
                },
            )

        controls = self._build_gamepad_controls_from_preferences(preferences, profile)
        missing_keys = self.GAMEPAD_REQUIRED_LOGICAL_KEYS - set(controls.keys())
        if missing_keys:
            raise HTTPException(
                status_code=409,
                detail={
                    "error": "incomplete_gamepad_preferences",
                    "message": "Saved gamepad preferences are missing required player-one controls.",
                    "missing_keys": sorted(missing_keys),
                    "gamepad_preferences_path": (
                        preference_result.get("path")
                        or self.GAMEPAD_PREFERENCES_RELATIVE.as_posix()
                    ),
                },
            )

        saved_product = str(preferences.get("gamepad_name") or "").strip()
        selected_product = str((device or {}).get("product") or (device or {}).get("name") or "").strip()
        source_warning = preference_result.get("warning")
        if (
            preference_result.get("source") != "user_tendency"
            and selected_product
            and saved_product
            and selected_product.lower() != saved_product.lower()
            and not (device or {}).get("scan_fallback")
        ):
            source_warning = (
                "The live controller reports a different or generic transport identity; "
                "using the saved Controller Wizard preferences. This is expected for "
                "XInput devices until a new mapping is saved."
            )

        source = {
            "mapping_source": "Wizard gamepad preferences",
            "mapping_source_path": preference_result.get("path") or self.GAMEPAD_PREFERENCES_RELATIVE.as_posix(),
            "uses_gamepad_preferences": True,
            "gamepad_preferences_path": preference_result.get("path") or self.GAMEPAD_PREFERENCES_RELATIVE.as_posix(),
            "gamepad_preferences_source": preference_result.get("source"),
            "user_profile_id": preference_result.get("user_profile_id"),
            "connected": bool(preference_result.get("connected")),
            "warning": source_warning,
            "profile_id": profile.get("profile_id") or profile_id,
            "profile_name": profile.get("name"),
            "gamepad_name": preferences.get("gamepad_name"),
            "physical_alias": preferences.get("physical_alias"),
            "gamepad_identity": preferences.get("gamepad_identity"),
            "selected_device_product": (device or {}).get("product"),
        }
        return controls, source

    def _load_gamepad_preferences(
        self,
        *,
        user_profile_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        result = gamepad_prefs.read_gamepad_preferences(
            self.drive_root,
            user_profile_id=user_profile_id,
        )
        if result.get("status") == "ok":
            return result
        return {
            **result,
            "preferences": {},
        }

    def _saved_gamepad_preference_device(
        self,
        *,
        user_profile_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        preference_result = self._load_gamepad_preferences(user_profile_id=user_profile_id)
        preferences = preference_result.get("preferences")
        preferences = preferences if isinstance(preferences, dict) else {}
        mappings = preferences.get("mappings")
        if not isinstance(mappings, dict) or not mappings:
            return None

        profile_id = str(preferences.get("profile_id") or "").strip()
        profile = get_profile_details(profile_id) if profile_id else None
        profile = profile if isinstance(profile, Mapping) else {}
        identity = preferences.get("gamepad_identity")
        identity = identity if isinstance(identity, Mapping) else {}
        product = (
            identity.get("transport_name")
            or preferences.get("gamepad_name")
            or profile.get("name")
            or "Saved gamepad preferences"
        )
        return {
            "product": product,
            "device_id": "saved-gamepad-preferences",
            "device_class": "saved_gamepad_preferences",
            "manufacturer": profile.get("manufacturer"),
            "suggested_role": "gamepad",
            "source": "saved_gamepad_preferences",
            "preference_source": preference_result.get("source"),
            "user_profile_id": preference_result.get("user_profile_id"),
            "connected": False,
            "warning": preference_result.get("warning"),
            "profile_id": profile.get("profile_id") or profile_id or None,
            "canonical_face_buttons": {
                "south": self._profile_button_index(profile, "south"),
                "east": self._profile_button_index(profile, "east"),
                "west": self._profile_button_index(profile, "west"),
                "north": self._profile_button_index(profile, "north"),
            },
            "joystick_index": identity.get("joystick_index"),
            "interface": identity.get("interface"),
            "xinput": bool(identity.get("xinput")),
        }

    def _profile_button_index(
        self,
        profile: Mapping[str, Any],
        canonical_key: str,
    ) -> Optional[Any]:
        profile_id = str(profile.get("profile_id") or "")
        button_key = self.GAMEPAD_PROFILE_BUTTON_KEYS.get(profile_id, {}).get(canonical_key)
        buttons = profile.get("buttons")
        buttons = buttons if isinstance(buttons, Mapping) else {}
        button = buttons.get(button_key)
        if isinstance(button, Mapping):
            return button.get("index")
        return None

    def _build_gamepad_controls_from_preferences(
        self,
        preferences: Mapping[str, Any],
        profile: Mapping[str, Any],
    ) -> Dict[str, Any]:
        mappings = preferences.get("mappings")
        mappings = mappings if isinstance(mappings, Mapping) else {}
        profile_id = str(profile.get("profile_id") or "")

        controls: Dict[str, Any] = {}
        for logical_name, canonical_key in self.GAMEPAD_LOGICAL_CANONICAL.items():
            value = self._gamepad_preference_value(mappings, profile_id, canonical_key)
            if value is None:
                continue
            controls[f"p1.{logical_name}"] = {"pin": str(value), "type": "button"}

        for logical_direction, preference_key in self.GAMEPAD_DPAD_DIRECTIONS.items():
            value = self._gamepad_dpad_value(mappings, profile, preference_key)
            if value is None:
                continue
            controls[f"p1.{logical_direction}"] = {"pin": str(value), "type": "button"}

        for logical_name, pin in self._gamepad_axis_controls(profile).items():
            controls[f"p1.{logical_name}"] = {"pin": pin, "type": "axis"}

        return controls

    def _gamepad_preference_value(
        self,
        mappings: Mapping[str, Any],
        profile_id: str,
        canonical_key: str,
    ) -> Optional[str]:
        keys: List[str] = []
        profile_key = self.GAMEPAD_PROFILE_BUTTON_KEYS.get(profile_id, {}).get(canonical_key)
        if profile_key:
            keys.append(profile_key)
        keys.extend(self.GAMEPAD_PREFERENCE_ALIASES.get(canonical_key, (canonical_key,)))
        return self._first_mapping_value(mappings, keys)

    def _gamepad_dpad_value(
        self,
        mappings: Mapping[str, Any],
        profile: Mapping[str, Any],
        direction: str,
    ) -> Optional[str]:
        retroarch_defaults = profile.get("retroarch_defaults")
        retroarch_defaults = retroarch_defaults if isinstance(retroarch_defaults, Mapping) else {}
        default_value = retroarch_defaults.get(f"input_{direction}_btn")
        if default_value not in (None, ""):
            return str(default_value)

        dpad = profile.get("dpad")
        dpad = dpad if isinstance(dpad, Mapping) else {}
        entry = dpad.get(direction)
        if isinstance(entry, Mapping) and entry.get("type") == "hat":
            try:
                return f"h{int(entry.get('hat', 0))}{direction}"
            except (TypeError, ValueError):
                return f"h0{direction}"

        return self._first_mapping_value(mappings, (direction, f"dpad_{direction}"))

    @staticmethod
    def _gamepad_axis_controls(profile: Mapping[str, Any]) -> Dict[str, str]:
        axes = profile.get("axes")
        axes = axes if isinstance(axes, Mapping) else {}
        controls: Dict[str, str] = {}

        def add_axis(axis_key: str, minus_name: str, plus_name: str) -> None:
            axis = axes.get(axis_key)
            if not isinstance(axis, Mapping):
                return
            index = axis.get("index")
            if isinstance(index, bool) or index in (None, ""):
                return
            try:
                index_text = str(int(index))
            except (TypeError, ValueError):
                index_text = str(index)
            controls[minus_name] = f"-{index_text}"
            controls[plus_name] = f"+{index_text}"

        add_axis("left_stick_x", "lstick_left", "lstick_right")
        add_axis("left_stick_y", "lstick_up", "lstick_down")
        add_axis("right_stick_x", "cstick_left", "cstick_right")
        add_axis("right_stick_y", "cstick_up", "cstick_down")
        return controls

    @staticmethod
    def _first_mapping_value(
        mappings: Mapping[str, Any],
        keys: Iterable[str],
    ) -> Optional[str]:
        seen: set[str] = set()
        for key in keys:
            normalized_key = str(key)
            if normalized_key in seen:
                continue
            seen.add(normalized_key)
            if normalized_key not in mappings:
                continue
            raw_value = mappings.get(normalized_key)
            if isinstance(raw_value, Mapping):
                raw_value = (
                    raw_value.get("pin")
                    if raw_value.get("pin") not in (None, "")
                    else raw_value.get("button_index")
                )
            if raw_value in (None, ""):
                continue
            return str(raw_value)
        return None

    def _chuck_mapping_source_metadata(self) -> Dict[str, Any]:
        return {
            "mapping_source": "Cabinet/Chuck controls.json",
            "mapping_source_path": "config/mappings/controls.json",
            "uses_gamepad_preferences": False,
            "gamepad_preferences_path": self.GAMEPAD_PREFERENCES_RELATIVE.as_posix(),
        }

    def _build_auto_configure_plan_results(
        self,
        controls: Dict[str, Any],
        *,
        device: Optional[Dict[str, Any]] = None,
        user_profile_id: Optional[str] = None,
    ) -> Dict[str, Dict[str, Any]]:
        results: Dict[str, Dict[str, Any]] = {}
        for domain in self._auto_configure_domains():
            emulator_id = str(domain.get("id") or "").lower()
            if emulator_id:
                results[emulator_id] = self._build_auto_configure_plan_entry(
                    domain,
                    controls,
                    device=device,
                    user_profile_id=user_profile_id,
                )
        return results

    def _auto_configure_domains(self) -> List[Dict[str, Any]]:
        """Return the normal Wizard-owned emulator lanes shown on the first screen."""

        domains = []
        for domain in self.list_emulators():
            if domain.get("ownership") != "controller_wizard":
                continue
            if domain.get("default_visible_in_wizard") is not True:
                continue
            if domain.get("operator_actionable") is not True:
                continue
            domains.append(domain)
        return domains

    def _build_auto_configure_plan_entry(
        self,
        domain: Dict[str, Any],
        controls: Dict[str, Any],
        *,
        device: Optional[Dict[str, Any]] = None,
        user_profile_id: Optional[str] = None,
        mapping_override: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        emulator_id = str(domain.get("id") or "").lower()
        display_name = str(domain.get("display_name") or domain.get("name") or emulator_id)
        classification = str(domain.get("classification") or "")
        capability = domain.get("capability") or {}
        lane_status = str(capability.get("lane_status") or domain.get("lane_status") or "")
        config_format = str(domain.get("config_format") or "ini").lower()
        mapping = (
            dict(mapping_override)
            if mapping_override is not None
            else self._build_mapping_for_emulator(emulator_id, controls)
        )
        pcsx2_native_mode = emulator_id == "pcsx2" and mapping_override is not None
        device_error = None
        if mapping_override is None and emulator_id in {"retroarch", "dolphin"}:
            try:
                if emulator_id == "retroarch":
                    mapping = self._retroarch_mapping_for_device(mapping, device)
                else:
                    mapping = self._dolphin_mapping_for_device(mapping, device)
            except ValueError as exc:
                mapping = {}
                device_error = str(exc)
        intended_hash = self._stable_hash(mapping)

        base = {
            "emulator": emulator_id,
            "display_name": display_name,
            "lane_status": lane_status,
            "classification": classification,
            "config_format": config_format,
            "target_file": capability.get("config_path"),
            "operation": "skip",
            "has_changes": False,
            "current_hash": None,
            "intended_hash": intended_hash,
            "backup_path": None,
            "validation": None,
        }
        if pcsx2_native_mode:
            base["pcsx2_projection_mode"] = "native_xinput_p1_p2"

        if not mapping:
            return {
                **base,
                "status": "blocked" if device_error else "unsupported",
                "reason": device_error or "No Console Wizard mapping is available for this emulator.",
            }

        if classification != STATUS_LIVE or not is_live_write_enabled(emulator_id):
            if classification == STATUS_SNAPSHOT_ONLY:
                status = "snapshot_only"
            elif classification == STATUS_PREVIEW_ONLY:
                status = "preview_only"
            elif classification in {STATUS_DEFERRED, STATUS_EXCLUDED, STATUS_UNSUPPORTED_DEAD}:
                status = "unsupported"
            else:
                status = "blocked"
            return {
                **base,
                "status": status,
                "reason": str(
                    domain.get("reason")
                    or "This lane is not certified for batch live writes."
                ),
            }

        if emulator_id == "pcsx2":
            resolution = pcsx2_controller_config.resolve_pcsx2_keyboard_target(
                self.drive_root,
                manifest=self.manifest,
            )
            base["target_file"] = (
                resolution.get("target_relative_path")
                or pcsx2_controller_config.PCSX2_TARGET_RELATIVE_TEXT
            )
            if resolution.get("status") != "ready":
                return {
                    **base,
                    "status": "missing" if resolution.get("status") == "missing" else "blocked",
                    "reason": str(
                        resolution.get("reason")
                        or "PCSX2 exact portable Keyboard/SDL INI target is not ready."
                    ),
                }

            if pcsx2_native_mode:
                service_preview = pcsx2_controller_config.preview_pcsx2_native_gamepad_config(
                    self.drive_root,
                    mapping=mapping,
                    manifest=self.manifest,
                )
            else:
                service_preview = pcsx2_controller_config.preview_pcsx2_keyboard_config(
                    self.drive_root,
                    manifest=self.manifest,
                )
            process = service_preview.get("process") or {}
            if process.get("pcsx2_running"):
                return {
                    **base,
                    "status": "blocked",
                    "service_status": service_preview.get("status"),
                    "process": process,
                    "reason": str(
                        process.get("reason")
                        or "PCSX2.exe is running; close PCSX2 before Auto-Configure All apply."
                    ),
                }
            service_status = str(service_preview.get("status") or "")
            if service_status == "invalid":
                if pcsx2_native_mode:
                    validation = pcsx2_controller_config.validate_pcsx2_native_gamepad_file(
                        Path(str(resolution["target_path"])),
                        mapping=mapping,
                    )
                else:
                    validation = pcsx2_controller_config.validate_pcsx2_keyboard_file(
                        Path(str(resolution["target_path"]))
                    )
                return {
                    **base,
                    "status": "blocked",
                    "service_status": service_status,
                    "validation": self._pcsx2_auto_configure_validation(
                        validation,
                        native=pcsx2_native_mode,
                    ),
                    "reason": (
                        "PCSX2.ini must pass dedicated native P1/P2 validation before batch apply."
                        if pcsx2_native_mode
                        else "PCSX2.ini must pass dedicated Keyboard/SDL INI validation before batch apply."
                    ),
                }
            if service_status not in {"proposed", "no_changes"}:
                warnings = service_preview.get("warnings") or []
                reason = (
                    warnings[0].get("reason")
                    if warnings and isinstance(warnings[0], dict)
                    else service_preview.get("apply_restore_block_reason")
                )
                return {
                    **base,
                    "status": "missing" if service_status == "missing" else "blocked",
                    "service_status": service_status,
                    "reason": str(reason or "PCSX2 dedicated preview is not apply-ready."),
                }

            live_path = Path(str(resolution["target_path"]))
        elif emulator_id == "rpcs3":
            resolution = self._rpcs3_active_profile_resolution()
            base["active_profile_path"] = self.RPCS3_ACTIVE_PROFILES_RELATIVE.as_posix()
            if resolution.get("status") != "ready":
                return {
                    **base,
                    "status": "missing" if resolution.get("status") == "missing" else "blocked",
                    "reason": str(
                        resolution.get("reason")
                        or "RPCS3 active input profile target is not ready."
                    ),
                }
            live_path = Path(str(resolution["target_path"]))
            base["active_profile_name"] = resolution.get("active_profile_name")
        else:
            live_path = self._live_candidate_path(emulator_id)

        if live_path is None:
            return {
                **base,
                "status": "missing",
                "reason": "No deterministic live config target is known.",
            }

        rel_path = self._relative_or_none(live_path) or live_path.as_posix()
        base["target_file"] = rel_path
        if emulator_id == "retroarch":
            runtime = self._retroarch_targets.inspect()
            base.update(
                {
                    "runtime_target": runtime.get("base_config_relative"),
                    "runtime_consumers": runtime.get("runtime_consumers") or [],
                    "runtime_alignment_status": runtime.get("runtime_alignment_status"),
                    "runtime_repairs": runtime.get("repairs") or [],
                    "runtime_generated_configs": runtime.get("generated_append_configs") or [],
                }
            )
            if runtime.get("status") != "ready":
                return {
                    **base,
                    "status": "blocked",
                    "reason": runtime.get("reason") or "RetroArch runtime target is not ready.",
                }
            if self._retroarch_targets.is_runtime_running():
                return {
                    **base,
                    "status": "blocked",
                    "reason": "RetroArch is running; close the game before previewing a config write.",
                }
            # Prefer the exact runtime base config LaunchBox consumes over any
            # discovery/domain path that still points at a non-runtime install.
            runtime_base = Path(str(runtime.get("base_config") or "").strip())
            if runtime_base:
                live_path = runtime_base
                rel_path = (
                    self._relative_or_none(runtime_base)
                    or runtime.get("base_config_relative")
                    or rel_path
                )
                base["target_file"] = rel_path
        managed_paths = self._managed_live_config_paths(emulator_id, live_path)

        if not all(self._is_portable_path(path) for path in managed_paths):
            return {
                **base,
                "status": "blocked",
                "reason": "Live config target is outside the arcade root.",
            }
        if emulator_id == "pcsx2":
            paths_sanctioned = self._pcsx2_exact_target_ready(live_path)
        elif emulator_id == "retroarch":
            paths_sanctioned = all(
                self._retroarch_runtime_path_allowed(path) for path in managed_paths
            )
        else:
            paths_sanctioned = all(
                is_allowed_file(path, self.drive_root, self.sanctioned_paths)
                for path in managed_paths
            )
        if not paths_sanctioned:
            return {
                **base,
                "status": "blocked",
                "reason": "Live config target is not sanctioned by manifest.",
            }
        if emulator_id == "dolphin":
            duplicate_failures = self._dolphin_section_failures(
                live_path,
                mapping,
                require_present=False,
            )
            if duplicate_failures:
                return {
                    **base,
                    "status": "blocked",
                    "validation": {
                        "status": "failed",
                        "strategy": "dolphin_gcpadnew_section_readback",
                        "verified": [],
                        "failed": duplicate_failures,
                    },
                    "reason": "Dolphin managed sections must be unique before configuration can change.",
                }
        if emulator_id == "pcsx2" and not pcsx2_native_mode:
            duplicate_failures = self._pcsx2_section_failures(live_path)
            if duplicate_failures:
                return {
                    **base,
                    "status": "blocked",
                    "validation": {
                        "status": "failed",
                        "strategy": "pcsx2_keyboard_ini_readback",
                        "verified": [],
                        "failed": duplicate_failures,
                    },
                    "reason": "PCSX2.ini must have exactly one [InputSources] and one [Pad1] section before batch apply.",
                }
        if not live_path.parent.exists():
            return {
                **base,
                "status": "missing",
                "reason": "Emulator config folder is missing; Wizard will not create emulator installs.",
            }

        if emulator_id not in self.AUTO_CONFIGURE_BATCH_CERTIFIED:
            current_hash = self._managed_files_hash(managed_paths)
            return {
                **base,
                "status": "preview_only",
                "operation": "none",
                "has_changes": False,
                "current_hash": current_hash,
                "managed_files": [
                    self._relative_or_none(path) or path.as_posix()
                    for path in managed_paths
                ],
                "reason": (
                    "Visible in Wizard, but parked from one-click apply until a native "
                    "writer and readback validator are certified for this emulator."
                ),
            }

        if emulator_id == "cemu":
            return self._build_auto_configure_cemu_entry(
                base,
                mapping,
                user_profile_id=user_profile_id,
                device_id=str((device or {}).get("device_id") or "") or None,
            )
        if emulator_id == "duckstation":
            return self._build_auto_configure_duckstation_entry(base, mapping)
        if emulator_id == "rpcs3":
            return self._build_auto_configure_rpcs3_entry(base, mapping)
        if emulator_id == "yuzu":
            return self._build_auto_configure_yuzu_entry(base, mapping)

        writer = self._config_writer_for_emulator(emulator_id, config_format)
        if writer is None:
            return {
                **base,
                "status": "unsupported",
                "reason": f"No audited batch writer exists for {config_format} config files.",
            }

        if emulator_id == "pcsx2":
            fingerprints = service_preview.get("fingerprints") or {}
            service_has_changes = service_status == "proposed"
            source_file = service_preview.get("source_file") or {}
            entry_status = (
                "unchanged"
                if pcsx2_native_mode and not service_has_changes
                else "ready"
            )
            return {
                **base,
                "status": entry_status,
                "operation": "update" if service_has_changes else ("none" if pcsx2_native_mode else "verify"),
                "has_changes": service_has_changes,
                "current_hash": source_file.get("content_sha256") or fingerprints.get("target_hash"),
                "managed_files": [
                    self._relative_or_none(path) or path.as_posix()
                    for path in managed_paths
                ],
                "service_status": service_status,
                "fingerprints": dict(fingerprints),
                "preview_hash": fingerprints.get("preview_hash"),
                "expected_target_hash": fingerprints.get("target_hash"),
                "expected_proposed_hash": fingerprints.get("proposed_hash"),
                "expected_diff_hash": fingerprints.get("diff_hash"),
                "safety": service_preview.get("safety"),
                "reason": (
                    "Ready for guarded native PCSX2 P1/P2 XInput apply via dedicated service."
                    if pcsx2_native_mode and service_has_changes
                    else "Native PCSX2 P1/P2 XInput configuration already matches."
                    if pcsx2_native_mode
                    else "Ready for guarded PCSX2 Keyboard/SDL INI apply via dedicated service."
                    if service_has_changes
                    else "Ready for guarded PCSX2 Keyboard/SDL INI no-change verification via dedicated service."
                ),
            }

        current_hash = self._managed_files_hash(managed_paths)
        unchanged = live_path.exists() and self._config_mapping_matches(
            live_path,
            mapping,
            config_format,
            emulator_id=emulator_id,
        ) and self._sidecar_config_matches(emulator_id, live_path, mapping)
        operation = "none" if unchanged else ("update" if live_path.exists() else "create")
        return {
            **base,
            "status": "unchanged" if unchanged else "ready",
            "operation": operation,
            "has_changes": not unchanged,
            "current_hash": current_hash,
            "managed_files": [
                self._relative_or_none(path) or path.as_posix()
                for path in managed_paths
            ],
            "reason": (
                "Live config already matches intended mapping."
                if unchanged
                else "Ready for guarded batch apply."
            ),
        }

    def _build_auto_configure_cemu_entry(
        self,
        base: Dict[str, Any],
        mapping: Dict[str, Any],
        *,
        user_profile_id: Optional[str] = None,
        device_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        preview = preview_cemu_controller_config(self.drive_root)
        candidate = self._cemu_controller0_candidate(preview)
        if candidate is None:
            return {
                **base,
                "status": "missing",
                "service_status": preview.get("status"),
                "service_warnings": preview.get("warnings") or [],
                "reason": "Cemu batch apply requires controllerProfiles/controller0.xml.",
            }

        target_path = Path(str(candidate.get("path") or "")).resolve()
        target_file = str(candidate.get("relative_path") or self._relative_or_none(target_path) or "")
        if not target_file:
            return {
                **base,
                "status": "blocked",
                "service_status": preview.get("status"),
                "service_warnings": preview.get("warnings") or [],
                "reason": "Cemu controller0.xml target did not resolve under the arcade root.",
            }

        base = {
            **base,
            "target_file": target_file,
            "managed_files": [target_file],
            "current_hash": self._file_sha256(target_path),
        }

        service_status = str(preview.get("status") or "")
        if service_status != "preview_ready":
            return {
                **base,
                "status": "blocked",
                "service_status": service_status,
                "service_warnings": preview.get("warnings") or [],
                "reason": f"Cemu controller profile preview is not apply-ready: {service_status or 'unknown'}.",
            }

        binding = (
            self.cemu_profile_binding(
                user_profile_id=user_profile_id,
                device_id=device_id,
            )
            if user_profile_id
            else {
                "safe_to_apply": True,
                "canonical_mapping": None,
                "controller_binding": None,
                "controller_binding_fingerprint": None,
                "game_profile_overrides": [],
                "blockers": [],
            }
        )
        if binding.get("safe_to_apply") is not True:
            return {
                **base,
                "status": "blocked",
                "service_status": "controller_binding_blocked",
                "controller_binding": binding.get("controller_binding"),
                "controller_binding_fingerprint": binding.get("controller_binding_fingerprint"),
                "blockers": binding.get("blockers") or [],
                "game_profile_overrides": binding.get("game_profile_overrides") or [],
                "reason": "Cemu needs the saved 8BitDo profile connected in a verified live XInput slot.",
            }

        # The stored intent below must be byte-identical to what this render
        # consumed: batch apply re-renders from entry["cemu_renderer_intent"],
        # so a binding-less copy would write the buttons but never move
        # ControllerUuid/DisplayName, and the lane could never converge.
        renderer_intent = (
            {
                **dict(binding.get("canonical_mapping") or {}),
                "controller_binding": dict(binding.get("controller_binding") or {}),
            }
            if user_profile_id
            else None
        )
        render = self._render_cemu_auto_configure_preview(
            target_path=target_path,
            mapping=mapping,
            renderer_intent=renderer_intent,
            selected_profile_id=Path(target_file).name,
        )
        render_status = str(render.get("status") or "")
        if render_status not in {"preview_ready", "no_changes", "no_changes_with_warnings"}:
            return {
                **base,
                "status": "blocked",
                "service_status": render_status,
                "service_warnings": render.get("warnings") or [],
                "proposed_hash": render.get("proposed_hash"),
                "reason": f"Cemu proposed XML preview is not apply-ready: {render_status or 'unknown'}.",
            }

        has_changes = bool(render.get("changed_controls"))
        return {
            **base,
            "status": "ready" if has_changes else "unchanged",
            "operation": "update" if has_changes else "verify",
            "has_changes": has_changes,
            "service_status": render_status,
            "service_warnings": render.get("warnings") or [],
            "proposed_hash": render.get("proposed_hash"),
            "expected_proposed_hash": render.get("proposed_hash"),
            "changed_controls": render.get("changed_controls") or [],
            "mapping_coverage": render.get("mapping_coverage"),
            "cemu_renderer_intent": renderer_intent,
            "controller_binding": binding.get("controller_binding"),
            "controller_binding_fingerprint": binding.get("controller_binding_fingerprint"),
            "game_profile_overrides": binding.get("game_profile_overrides") or [],
            "safety": {
                **dict(render.get("safety") or {}),
                "uses_generic_writer": False,
                "uses_generic_cascade": False,
            },
            "reason": (
                "Ready for guarded Cemu controllerProfiles/controller0.xml apply via dedicated service."
                if has_changes
                else "Cemu controllerProfiles/controller0.xml already matches intended mapping."
            ),
        }

    def _rpcs3_active_profile_resolution(self) -> Dict[str, Any]:
        active_profiles_path = self.drive_root / self.RPCS3_ACTIVE_PROFILES_RELATIVE
        if not active_profiles_path.exists():
            return {
                "status": "missing",
                "reason": "RPCS3 active_profiles.yml is missing; Wizard will not guess the active input profile.",
            }

        active_profiles = self._read_yaml_config(active_profiles_path)
        profiles = (
            active_profiles.get("Active Profiles")
            if isinstance(active_profiles, Mapping)
            else None
        )
        if not isinstance(profiles, Mapping):
            return {
                "status": "blocked",
                "reason": "RPCS3 active_profiles.yml must contain Active Profiles.global.",
            }

        profile_name = str(profiles.get("global") or "").strip()
        profile_filename = self._rpcs3_profile_filename(profile_name)
        if not profile_filename:
            return {
                "status": "blocked",
                "reason": "RPCS3 Active Profiles.global is empty or not a safe profile filename.",
            }

        target_path = active_profiles_path.parent / "global" / profile_filename
        return {
            "status": "ready",
            "target_path": str(target_path),
            "target_relative_path": self._relative_or_none(target_path) or target_path.as_posix(),
            "active_profile_name": profile_name,
            "active_profiles_path": str(active_profiles_path),
        }

    @staticmethod
    def _rpcs3_profile_filename(profile_name: str) -> Optional[str]:
        normalized = str(profile_name or "").strip().strip('"').strip("'")
        if not normalized:
            return None
        candidate = Path(normalized)
        if candidate.is_absolute() or ".." in candidate.parts:
            return None
        if "/" in normalized or "\\" in normalized:
            return None
        if normalized.lower().endswith((".yml", ".yaml")):
            return normalized
        return f"{normalized}.yml"

    def _build_auto_configure_rpcs3_entry(
        self,
        base: Dict[str, Any],
        mapping: Dict[str, Any],
    ) -> Dict[str, Any]:
        target_file = str(base.get("target_file") or "")
        target_path = self.drive_root / target_file
        managed_paths = self._managed_live_config_paths("rpcs3", target_path)
        managed_files = [
            self._relative_or_none(path) or path.as_posix()
            for path in managed_paths
        ]
        base = {
            **base,
            "managed_files": managed_files,
            "current_hash": self._managed_files_hash(managed_paths),
            "safety": {
                "uses_generic_writer": False,
                "uses_generic_cascade": False,
                "adapter": "rpcs3_active_profile_xinput",
            },
        }

        if not target_path.exists():
            return {
                **base,
                "status": "missing",
                "reason": "RPCS3 active input profile is missing; Wizard will not create native profiles from scratch.",
            }

        shape_failures = self._rpcs3_profile_shape_failures(target_path)
        if shape_failures:
            return {
                **base,
                "status": "blocked",
                "validation": {
                    "status": "failed",
                    "strategy": "rpcs3_active_profile_readback",
                    "verified": [],
                    "failed": shape_failures,
                },
                "reason": "RPCS3 active input profile must contain Player 1 Input -> Config before batch apply.",
            }

        main_config_path = self.drive_root / self.RPCS3_MAIN_CONFIG_RELATIVE
        stale_keys = self._rpcs3_stale_main_config_keys(main_config_path)
        profile_matches = self._rpcs3_active_profile_matches(target_path)
        has_changes = not profile_matches or bool(stale_keys)
        return {
            **base,
            "status": "ready" if has_changes else "unchanged",
            "operation": "update" if has_changes else "verify",
            "has_changes": has_changes,
            "stale_config_keys": stale_keys,
            "reason": (
                "Ready for guarded RPCS3 active profile apply via dedicated adapter."
                if has_changes
                else "RPCS3 active profile already matches the WIZ-4 native XInput contract."
            ),
        }

    def _apply_auto_configure_rpcs3_entry(
        self,
        entry: Dict[str, Any],
    ) -> Dict[str, Any]:
        target_file = str(entry.get("target_file") or "")
        target_path = self.drive_root / target_file
        if not target_path.exists():
            return {
                **entry,
                "status": "failed",
                "reason": "RPCS3 active input profile disappeared before apply; no write attempted.",
            }

        shape_failures = self._rpcs3_profile_shape_failures(target_path)
        if shape_failures:
            return {
                **entry,
                "status": "failed",
                "validation": {
                    "status": "failed",
                    "strategy": "rpcs3_active_profile_readback",
                    "verified": [],
                    "failed": shape_failures,
                },
                "reason": "RPCS3 active input profile shape changed before apply; no write attempted.",
            }

        managed_paths = self._managed_live_config_paths("rpcs3", target_path)
        backup_records: List[Tuple[Path, Path]] = []
        backup_rels: List[str] = []
        removed_stale_keys: List[str] = []
        main_config_path = self.drive_root / self.RPCS3_MAIN_CONFIG_RELATIVE
        try:
            for managed_path in managed_paths:
                if not managed_path.exists():
                    continue
                backup_path = create_backup(managed_path, self.drive_root)
                backup_records.append((backup_path, managed_path))
                backup_rels.append(self._relative_or_none(backup_path) or backup_path.as_posix())

            self._write_rpcs3_active_profile_yml(target_path)
            removed_stale_keys = self._remove_rpcs3_stale_main_config_blocks(main_config_path)

            validation = self._validate_rpcs3_active_profile(
                target_path,
                main_config_path=main_config_path,
            )
            if validation.get("status") != "pass":
                self._rollback_auto_configure_write(
                    backup_records=backup_records,
                    created_new_paths=[],
                    emulator_id="rpcs3",
                )
                return {
                    **entry,
                    "status": "failed",
                    "backup_path": backup_rels[0] if backup_rels else None,
                    "backup_paths": backup_rels,
                    "validation": validation,
                    "write_completed": True,
                    "stale_config_removed": removed_stale_keys,
                    "reason": "RPCS3 post-write validation failed; rollback was attempted.",
                }

            return {
                **entry,
                "status": "applied",
                "operation": "update",
                "backup_path": backup_rels[0] if backup_rels else None,
                "backup_paths": backup_rels,
                "validation": validation,
                "current_hash": self._managed_files_hash(managed_paths),
                "write_completed": True,
                "stale_config_removed": removed_stale_keys,
                "reason": "Applied through dedicated RPCS3 active profile XInput adapter.",
            }
        except Exception as exc:
            self._rollback_auto_configure_write(
                backup_records=backup_records,
                created_new_paths=[],
                emulator_id="rpcs3",
            )
            return {
                **entry,
                "status": "failed",
                "backup_path": backup_rels[0] if backup_rels else None,
                "backup_paths": backup_rels,
                "stale_config_removed": removed_stale_keys,
                "reason": f"RPCS3 active profile write failed: {exc}",
            }

    def _write_rpcs3_active_profile_yml(self, profile_path: Path) -> None:
        current_text = profile_path.read_text(encoding="utf-8", errors="replace")
        profile_path.write_text(
            self._patch_rpcs3_profile_text(current_text),
            encoding="utf-8",
        )

    def _patch_rpcs3_profile_text(self, current_text: str) -> str:
        lines = current_text.splitlines(keepends=True)
        newline = self._dominant_newline(lines)
        player_start: Optional[int] = None
        for index, line in enumerate(lines):
            if self._yaml_key_at_indent(line, 0) == "Player 1 Input":
                player_start = index
                break
        if player_start is None:
            raise ValueError("RPCS3 profile is missing Player 1 Input.")

        player_end = len(lines)
        for index in range(player_start + 1, len(lines)):
            if self._yaml_top_level_key(lines[index]) is not None:
                player_end = index
                break

        section_lines = lines[player_start:player_end]
        if not any(self._yaml_key_at_indent(line, 2) == "Config" for line in section_lines):
            raise ValueError("RPCS3 Player 1 Input is missing Config.")

        output: List[str] = [section_lines[0]]
        pending_config = dict(self.RPCS3_PROFILE_INPUT_VALUES)
        saw_handler = False
        saw_device = False
        in_config = False

        def append_missing_identity() -> None:
            nonlocal saw_handler, saw_device
            if not saw_handler:
                output.append(f"  Handler: {self.RPCS3_PROFILE_HANDLER}{newline}")
                saw_handler = True
            if not saw_device:
                output.append(
                    f"  Device: {self._format_rpcs3_yaml_value(self.RPCS3_PROFILE_DEVICE)}{newline}"
                )
                saw_device = True

        def append_missing_config() -> None:
            for key, value in list(pending_config.items()):
                output.append(f"    {key}: {self._format_rpcs3_yaml_value(value)}{newline}")
                pending_config.pop(key, None)

        for raw_line in section_lines[1:]:
            key_at_two = self._yaml_key_at_indent(raw_line, 2)
            if in_config and key_at_two is not None:
                append_missing_config()
                in_config = False

            if key_at_two == "Handler":
                output.append(f"  Handler: {self.RPCS3_PROFILE_HANDLER}{newline}")
                saw_handler = True
                continue
            if key_at_two == "Device":
                output.append(
                    f"  Device: {self._format_rpcs3_yaml_value(self.RPCS3_PROFILE_DEVICE)}{newline}"
                )
                saw_device = True
                continue
            if key_at_two == "Config":
                append_missing_identity()
                output.append(raw_line)
                in_config = True
                continue

            if in_config:
                config_key = self._yaml_key_at_indent(raw_line, 4)
                if config_key in pending_config:
                    output.append(
                        f"    {config_key}: {self._format_rpcs3_yaml_value(pending_config.pop(config_key))}{newline}"
                    )
                    continue

            output.append(raw_line)

        if in_config:
            append_missing_config()

        return "".join([*lines[:player_start], *output, *lines[player_end:]])

    def _rpcs3_active_profile_matches(self, profile_path: Path) -> bool:
        return self._validate_rpcs3_active_profile(profile_path).get("status") == "pass"

    def _validate_rpcs3_active_profile(
        self,
        profile_path: Path,
        *,
        main_config_path: Optional[Path] = None,
    ) -> Dict[str, Any]:
        failed = self._rpcs3_profile_shape_failures(profile_path)
        verified: List[str] = []
        data = self._rpcs3_profile_data(profile_path)
        player_one = data.get("Player 1 Input") if isinstance(data, Mapping) else {}
        config = player_one.get("Config") if isinstance(player_one, Mapping) else {}

        if isinstance(player_one, Mapping):
            if str(player_one.get("Handler") or "") == self.RPCS3_PROFILE_HANDLER:
                verified.append("Player 1 Input/Handler")
            else:
                failed.append(
                    {
                        "key": "Player 1 Input/Handler",
                        "expected": self.RPCS3_PROFILE_HANDLER,
                        "actual": player_one.get("Handler"),
                    }
                )
            if str(player_one.get("Device") or "") == self.RPCS3_PROFILE_DEVICE:
                verified.append("Player 1 Input/Device")
            else:
                failed.append(
                    {
                        "key": "Player 1 Input/Device",
                        "expected": self.RPCS3_PROFILE_DEVICE,
                        "actual": player_one.get("Device"),
                    }
                )

        if isinstance(config, Mapping):
            for key, expected in self.RPCS3_PROFILE_INPUT_VALUES.items():
                actual = config.get(key)
                readback_key = f"Player 1 Input/Config/{key}"
                if str(actual) == expected:
                    verified.append(readback_key)
                else:
                    failed.append(
                        {
                            "key": readback_key,
                            "expected": expected,
                            "actual": actual,
                        }
                    )

        if main_config_path is not None:
            stale_keys = self._rpcs3_stale_main_config_keys(main_config_path)
            if stale_keys:
                failed.append(
                    {
                        "key": "config.yml/stale_wizard_blocks",
                        "expected": "absent",
                        "actual": ", ".join(stale_keys),
                    }
                )
            else:
                verified.append("config.yml/stale_wizard_blocks_absent")

        return {
            "status": "pass" if not failed else "failed",
            "strategy": "rpcs3_active_profile_readback",
            "verified": verified,
            "failed": failed,
        }

    def _rpcs3_profile_shape_failures(self, profile_path: Path) -> List[Dict[str, Any]]:
        data = self._rpcs3_profile_data(profile_path)
        if not isinstance(data, Mapping):
            return [
                {
                    "key": "profile_yaml",
                    "expected": "YAML mapping",
                    "actual": "unreadable",
                }
            ]
        player_one = data.get("Player 1 Input")
        if not isinstance(player_one, Mapping):
            return [
                {
                    "key": "Player 1 Input",
                    "expected": "mapping",
                    "actual": type(player_one).__name__,
                }
            ]
        config = player_one.get("Config")
        if not isinstance(config, Mapping):
            return [
                {
                    "key": "Player 1 Input/Config",
                    "expected": "mapping",
                    "actual": type(config).__name__,
                }
            ]
        return []

    def _rpcs3_profile_data(self, profile_path: Path) -> Optional[Dict[str, Any]]:
        return self._read_yaml_config(profile_path)

    def _rpcs3_stale_main_config_keys(self, main_config_path: Path) -> List[str]:
        if not main_config_path.exists():
            return []
        data = self._read_yaml_config(main_config_path)
        if not isinstance(data, Mapping):
            return []
        preview = data.get("rpcs3_preview")
        if not (
            isinstance(preview, Mapping)
            and preview.get("schema") == "wizard_snapshot_mapping"
        ):
            return []
        stale_keys = ["rpcs3_preview"]
        for key in ("pad0", "pad1", "pad2", "pad3"):
            value = data.get(key)
            if isinstance(value, Mapping) and value.get("mapping_kind") == "rpcs3_pad_profile_live_intent":
                stale_keys.append(key)
        return stale_keys

    def _remove_rpcs3_stale_main_config_blocks(self, main_config_path: Path) -> List[str]:
        stale_keys = set(self._rpcs3_stale_main_config_keys(main_config_path))
        if not stale_keys:
            return []

        lines = main_config_path.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
        output: List[str] = []
        skip_block = False
        for line in lines:
            top_key = self._yaml_top_level_key(line)
            if top_key is not None:
                skip_block = top_key in stale_keys
                if skip_block:
                    continue
            if not skip_block:
                output.append(line)

        main_config_path.write_text("".join(output), encoding="utf-8")
        return sorted(stale_keys)

    @staticmethod
    def _format_rpcs3_yaml_value(value: str) -> str:
        if value == ConsoleWizardManager.RPCS3_PROFILE_DEVICE:
            return f'"{value}"'
        return value

    @staticmethod
    def _yaml_key_at_indent(line: str, indent: int) -> Optional[str]:
        raw_line = line.rstrip("\r\n")
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            return None
        leading_spaces = len(raw_line) - len(raw_line.lstrip(" "))
        if leading_spaces != indent:
            return None
        key, _separator, _value = stripped.partition(":")
        return key.strip().strip('"').strip("'") or None

    @staticmethod
    def _yaml_top_level_key(line: str) -> Optional[str]:
        return ConsoleWizardManager._yaml_key_at_indent(line, 0)

    def _build_auto_configure_duckstation_entry(
        self,
        base: Dict[str, Any],
        mapping: Dict[str, Any],
    ) -> Dict[str, Any]:
        del mapping
        target_file = str(base.get("target_file") or "")
        target_path = self.drive_root / target_file
        managed_files = [target_file] if target_file else []
        return {
            **base,
            "status": "blocked",
            "operation": "none",
            "has_changes": False,
            "managed_files": managed_files,
            "current_hash": self._file_sha256(target_path),
            "safety": {
                "uses_generic_writer": False,
                "uses_generic_cascade": False,
                "adapter": "duckstation_legacy_writer_retired",
                "receipt_setup_required": True,
            },
            "reason": (
                "DuckStation persistent setup now requires the reviewed receipt-based "
                "native P1/P2 Setup flow. The retired Keyboard Pad1 writer was not run."
            ),
        }

    def _apply_auto_configure_duckstation_entry(
        self,
        entry: Dict[str, Any],
    ) -> Dict[str, Any]:
        target_file = str(entry.get("target_file") or "")
        target_path = self.drive_root / target_file
        managed_paths = self._managed_live_config_paths("duckstation", target_path)
        if not target_path.exists():
            return {
                **entry,
                "status": "failed",
                "reason": "DuckStation settings.ini disappeared before apply; no write attempted.",
            }

        backup_records: List[Tuple[Path, Path]] = []
        backup_rels: List[str] = []
        try:
            for managed_path in managed_paths:
                backup_path = create_backup(managed_path, self.drive_root)
                backup_records.append((backup_path, managed_path))
                backup_rels.append(self._relative_or_none(backup_path) or backup_path.as_posix())

            self._write_duckstation_settings_ini(
                target_path,
                mapping={},
                drive_root=self.drive_root,
                backup_on_write=False,
            )

            validation = self._validate_duckstation_settings_file(target_path)
            if validation.get("status") != "pass":
                self._rollback_auto_configure_write(
                    backup_records=backup_records,
                    created_new_paths=[],
                    emulator_id="duckstation",
                )
                return {
                    **entry,
                    "status": "failed",
                    "backup_path": backup_rels[0] if backup_rels else None,
                    "backup_paths": backup_rels,
                    "validation": validation,
                    "write_completed": True,
                    "reason": "DuckStation post-write validation failed; rollback was attempted.",
                }

            return {
                **entry,
                "status": "applied",
                "operation": "update",
                "backup_path": backup_rels[0] if backup_rels else None,
                "backup_paths": backup_rels,
                "validation": validation,
                "current_hash": self._managed_files_hash(managed_paths),
                "write_completed": True,
                "reason": "Applied through dedicated DuckStation settings.ini Keyboard Pad1 adapter.",
            }
        except Exception as exc:
            self._rollback_auto_configure_write(
                backup_records=backup_records,
                created_new_paths=[],
                emulator_id="duckstation",
            )
            return {
                **entry,
                "status": "failed",
                "backup_path": backup_rels[0] if backup_rels else None,
                "backup_paths": backup_rels,
                "reason": f"DuckStation settings.ini write failed: {exc}",
            }

    def _write_duckstation_settings_ini(
        self,
        config_path: Path,
        mapping: Dict[str, Any],
        *,
        drive_root: Path,
        backup_on_write: bool,
    ) -> None:
        current_text = config_path.read_text(encoding="utf-8", errors="replace")
        proposed_text = self._patch_duckstation_settings_text(current_text)
        if config_path.exists() and backup_on_write:
            create_backup(config_path, drive_root)
        config_path.write_text(proposed_text, encoding="utf-8")

    def _patch_duckstation_settings_text(self, current_text: str) -> str:
        lines = current_text.splitlines(keepends=True)
        newline = self._dominant_newline(lines)
        managed = {section.casefold(): section for section in self.DUCKSTATION_MANAGED_SECTIONS}
        seen: set[str] = set()
        result: List[str] = []
        skip_managed_section = False

        for line in lines:
            stripped = line.strip().lstrip("\ufeff")
            section_name = self._ini_section_name(stripped)
            if section_name:
                canonical = managed.get(section_name.casefold())
                if canonical:
                    skip_managed_section = True
                    if canonical not in seen:
                        if result and result[-1].strip():
                            result.append(newline)
                        result.append(f"[{canonical}]{newline}")
                        result.extend(self._duckstation_section_lines(canonical, newline))
                        seen.add(canonical)
                    continue
                skip_managed_section = False

            if skip_managed_section:
                continue
            key = self._ini_line_key(stripped)
            if key and self._is_stale_duckstation_generic_key(key):
                continue
            result.append(line)

        for section in self.DUCKSTATION_MANAGED_SECTIONS:
            if section in seen:
                continue
            if result and result[-1].strip():
                result.append(newline)
            result.append(f"[{section}]{newline}")
            result.extend(self._duckstation_section_lines(section, newline))

        if result and not result[-1].endswith(("\n", "\r")):
            result[-1] = f"{result[-1]}{newline}"
        return "".join(result)

    def _duckstation_section_lines(self, section_name: str, newline: str) -> List[str]:
        if section_name == "InputSources":
            values = self.DUCKSTATION_INPUT_SOURCE_UPDATES
        elif section_name == "Pad1":
            values = self.DUCKSTATION_PAD1_KEYBOARD_BINDINGS
        else:
            values = {}
        return [f"{key} = {value}{newline}" for key, value in values.items()]

    def _duckstation_config_matches(self, config_path: Path) -> bool:
        return self._validate_duckstation_settings_file(config_path).get("status") == "pass"

    def _validate_duckstation_settings_file(self, config_path: Path) -> Dict[str, Any]:
        parsed = self._parse_duckstation_settings_ini(config_path)
        failed: List[Dict[str, Any]] = []
        verified: List[str] = []

        for section in self.DUCKSTATION_MANAGED_SECTIONS:
            count = parsed["section_counts"].get(section, 0)
            if count != 1:
                failed.append(
                    {
                        "key": f"duplicate_sections/{section}",
                        "expected": "exactly one section",
                        "actual": str(count),
                    }
                )

        expected_sections = {
            "InputSources": self.DUCKSTATION_INPUT_SOURCE_UPDATES,
            "Pad1": self.DUCKSTATION_PAD1_KEYBOARD_BINDINGS,
        }
        for section, expected_values in expected_sections.items():
            actual_values = parsed["sections"].get(section, {})
            for key, expected in expected_values.items():
                readback_key = f"{section}/{key}"
                actual = actual_values.get(key)
                if actual == expected:
                    verified.append(readback_key)
                else:
                    failed.append(
                        {
                            "key": readback_key,
                            "expected": expected,
                            "actual": actual,
                        }
                    )

        stale_keys = parsed.get("stale_generic_keys") or []
        if stale_keys:
            failed.append(
                {
                    "key": "stale_generic_keys",
                    "expected": "absent",
                    "actual": ", ".join(stale_keys[:8]),
                }
            )

        return {
            "status": "pass" if not failed else "failed",
            "strategy": "duckstation_settings_ini_readback",
            "verified": verified,
            "failed": failed,
        }

    def _parse_duckstation_settings_ini(self, config_path: Path) -> Dict[str, Any]:
        section_counts = {section: 0 for section in self.DUCKSTATION_MANAGED_SECTIONS}
        sections: Dict[str, Dict[str, str]] = {
            section: {} for section in self.DUCKSTATION_MANAGED_SECTIONS
        }
        stale_generic_keys: List[str] = []
        current_section = ""
        try:
            lines = config_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return {
                "section_counts": section_counts,
                "sections": sections,
                "stale_generic_keys": stale_generic_keys,
            }

        section_lookup = {section.casefold(): section for section in self.DUCKSTATION_MANAGED_SECTIONS}
        for raw_line in lines:
            stripped = raw_line.strip().lstrip("\ufeff")
            if not stripped or stripped.startswith(("#", ";", "//")):
                continue
            section_name = self._ini_section_name(stripped)
            if section_name:
                current_section = section_lookup.get(section_name.casefold(), "")
                if current_section:
                    section_counts[current_section] += 1
                continue

            key = self._ini_line_key(stripped)
            if key and self._is_stale_duckstation_generic_key(key):
                stale_generic_keys.append(key)
            if not current_section or "=" not in stripped:
                continue
            key_text, value_text = stripped.split("=", 1)
            key_text = key_text.strip()
            if key_text:
                sections[current_section][key_text] = value_text.strip().strip('"')

        return {
            "section_counts": section_counts,
            "sections": sections,
            "stale_generic_keys": stale_generic_keys,
        }

    def _duckstation_section_failures(self, config_path: Path) -> List[Dict[str, str]]:
        parsed = self._parse_duckstation_settings_ini(config_path)
        failures: List[Dict[str, str]] = []
        for section in self.DUCKSTATION_MANAGED_SECTIONS:
            count = parsed["section_counts"].get(section, 0)
            if count > 1:
                failures.append(
                    {
                        "key": f"duplicate_sections/{section}",
                        "expected": "at most one section before patch",
                        "actual": str(count),
                    }
                )
        return failures

    @staticmethod
    def _dominant_newline(lines: List[str]) -> str:
        for line in lines:
            if line.endswith("\r\n"):
                return "\r\n"
        return "\n"

    @staticmethod
    def _ini_section_name(stripped_line: str) -> Optional[str]:
        if stripped_line.startswith("[") and stripped_line.endswith("]"):
            return stripped_line[1:-1].strip()
        return None

    @staticmethod
    def _is_stale_duckstation_generic_key(key: str) -> bool:
        normalized = key.strip().lower()
        return normalized.startswith("p1.") or normalized.startswith("p2.")

    def _build_auto_configure_yuzu_entry(
        self,
        base: Dict[str, Any],
        mapping: Dict[str, Any],
    ) -> Dict[str, Any]:
        target_file = str(base.get("target_file") or "")
        target_path = self.drive_root / target_file
        managed_files = [target_file] if target_file else []
        base = {
            **base,
            "managed_files": managed_files,
            "current_hash": self._file_sha256(target_path),
            "safety": {
                "uses_generic_writer": False,
                "uses_generic_cascade": False,
                "adapter": "yuzu_qt_controls_player0_sdl",
            },
        }

        if not target_path.exists():
            return {
                **base,
                "status": "missing",
                "reason": "Yuzu qt-config.ini is missing; Wizard will not create native emulator settings from scratch.",
            }

        template_failures = self._yuzu_control_template_failures(target_path)
        if template_failures:
            return {
                **base,
                "status": "blocked",
                "validation": {
                    "status": "failed",
                    "strategy": "yuzu_qt_controls_readback",
                    "verified": [],
                    "failed": template_failures,
                },
                "reason": "Yuzu [Controls] must contain player_0 SDL templates and default companions before batch apply.",
            }

        unchanged = self._yuzu_qt_config_matches(target_path)
        return {
            **base,
            "status": "unchanged" if unchanged else "ready",
            "operation": "verify" if unchanged else "update",
            "has_changes": not unchanged,
            "reason": (
                "Yuzu qt-config.ini already matches the WIZ-4 player-zero SDL template contract."
                if unchanged
                else "Ready for guarded Yuzu qt-config.ini player-zero apply via dedicated adapter."
            ),
        }

    def _apply_auto_configure_yuzu_entry(
        self,
        entry: Dict[str, Any],
    ) -> Dict[str, Any]:
        target_file = str(entry.get("target_file") or "")
        target_path = self.drive_root / target_file
        if not target_path.exists():
            return {
                **entry,
                "status": "failed",
                "reason": "Yuzu qt-config.ini disappeared before apply; no write attempted.",
            }

        template_failures = self._yuzu_control_template_failures(target_path)
        if template_failures:
            return {
                **entry,
                "status": "failed",
                "validation": {
                    "status": "failed",
                    "strategy": "yuzu_qt_controls_readback",
                    "verified": [],
                    "failed": template_failures,
                },
                "reason": "Yuzu [Controls] shape changed before apply; no write attempted.",
            }

        expected_templates = {
            key: self._yuzu_controls_values(target_path)[key]
            for key in self.YUZU_PLAYER0_TEMPLATE_KEYS
        }
        managed_paths = self._managed_live_config_paths("yuzu", target_path)
        backup_records: List[Tuple[Path, Path]] = []
        backup_rels: List[str] = []
        try:
            for managed_path in managed_paths:
                if not managed_path.exists():
                    continue
                backup_path = create_backup(managed_path, self.drive_root)
                backup_records.append((backup_path, managed_path))
                backup_rels.append(self._relative_or_none(backup_path) or backup_path.as_posix())

            self._write_yuzu_qt_config_ini(target_path)

            validation = self._validate_yuzu_qt_config(
                target_path,
                expected_templates=expected_templates,
            )
            if validation.get("status") != "pass":
                self._rollback_auto_configure_write(
                    backup_records=backup_records,
                    created_new_paths=[],
                    emulator_id="yuzu",
                )
                return {
                    **entry,
                    "status": "failed",
                    "backup_path": backup_rels[0] if backup_rels else None,
                    "backup_paths": backup_rels,
                    "validation": validation,
                    "write_completed": True,
                    "reason": "Yuzu post-write validation failed; rollback was attempted.",
                }

            return {
                **entry,
                "status": "applied",
                "operation": "update",
                "backup_path": backup_rels[0] if backup_rels else None,
                "backup_paths": backup_rels,
                "validation": validation,
                "current_hash": self._managed_files_hash(managed_paths),
                "write_completed": True,
                "reason": "Applied through dedicated Yuzu qt-config.ini player-zero SDL adapter.",
            }
        except Exception as exc:
            self._rollback_auto_configure_write(
                backup_records=backup_records,
                created_new_paths=[],
                emulator_id="yuzu",
            )
            return {
                **entry,
                "status": "failed",
                "backup_path": backup_rels[0] if backup_rels else None,
                "backup_paths": backup_rels,
                "reason": f"Yuzu qt-config.ini write failed: {exc}",
            }

    def _write_yuzu_qt_config_ini(self, config_path: Path) -> None:
        failures = self._yuzu_control_template_failures(config_path)
        if failures:
            raise ValueError("Yuzu qt-config.ini is missing required player_0 SDL templates.")
        self._write_ini_section_updates(
            config_path,
            {self.YUZU_MANAGED_SECTION: self._yuzu_control_updates(config_path)},
            drive_root=self.drive_root,
            backup_on_write=False,
            stale_key_predicate=lambda _key: False,
        )

    def _yuzu_qt_config_matches(self, config_path: Path) -> bool:
        return self._validate_yuzu_qt_config(config_path).get("status") == "pass"

    def _validate_yuzu_qt_config(
        self,
        config_path: Path,
        *,
        expected_templates: Optional[Mapping[str, str]] = None,
    ) -> Dict[str, Any]:
        failed = self._yuzu_control_template_failures(config_path)
        verified: List[str] = []
        values = self._yuzu_controls_values(config_path)
        expected_templates = dict(expected_templates or {})

        for key, expected in self.YUZU_PLAYER0_FIXED_VALUES.items():
            actual = values.get(key)
            if actual == expected:
                verified.append(f"{self.YUZU_MANAGED_SECTION}/{key}")
            else:
                failed.append(
                    {
                        "key": f"{self.YUZU_MANAGED_SECTION}/{key}",
                        "expected": expected,
                        "actual": actual,
                    }
                )

        for key in self.YUZU_PLAYER0_TEMPLATE_KEYS:
            readback_key = f"{self.YUZU_MANAGED_SECTION}/{key}"
            actual = values.get(key)
            expected = expected_templates.get(key, actual)
            if actual == expected:
                verified.append(readback_key)
            else:
                failed.append(
                    {
                        "key": readback_key,
                        "expected": expected,
                        "actual": actual,
                    }
                )

            default_key = self._yuzu_default_key(key)
            actual_default = values.get(default_key)
            if actual_default == "false":
                verified.append(f"{self.YUZU_MANAGED_SECTION}/{default_key}")
            else:
                failed.append(
                    {
                        "key": f"{self.YUZU_MANAGED_SECTION}/{default_key}",
                        "expected": "false",
                        "actual": actual_default,
                    }
                )

        return {
            "status": "pass" if not failed else "failed",
            "strategy": "yuzu_qt_controls_readback",
            "verified": verified,
            "failed": failed,
        }

    def _yuzu_control_template_failures(self, config_path: Path) -> List[Dict[str, Any]]:
        failures: List[Dict[str, Any]] = []
        section_count = self._duplicate_ini_section_count(config_path, self.YUZU_MANAGED_SECTION)
        if section_count != 1:
            failures.append(
                {
                    "key": f"duplicate_sections/{self.YUZU_MANAGED_SECTION}",
                    "expected": "exactly one section",
                    "actual": str(section_count),
                }
            )
            return failures

        values = self._yuzu_controls_values(config_path)
        for key in self.YUZU_PLAYER0_FIXED_VALUES:
            if key not in values:
                failures.append(
                    {
                        "key": f"{self.YUZU_MANAGED_SECTION}/{key}",
                        "expected": "present",
                        "actual": None,
                    }
                )
            default_key = self._yuzu_default_key(key)
            if default_key not in values:
                failures.append(
                    {
                        "key": f"{self.YUZU_MANAGED_SECTION}/{default_key}",
                        "expected": "present",
                        "actual": None,
                    }
                )

        for key in self.YUZU_PLAYER0_TEMPLATE_KEYS:
            actual = values.get(key)
            if actual is None:
                failures.append(
                    {
                        "key": f"{self.YUZU_MANAGED_SECTION}/{key}",
                        "expected": "SDL template",
                        "actual": None,
                    }
                )
            elif not self._is_yuzu_sdl_template(actual):
                failures.append(
                    {
                        "key": f"{self.YUZU_MANAGED_SECTION}/{key}",
                        "expected": "existing SDL template with guid/port/pad",
                        "actual": actual,
                    }
                )

            default_key = self._yuzu_default_key(key)
            if default_key not in values:
                failures.append(
                    {
                        "key": f"{self.YUZU_MANAGED_SECTION}/{default_key}",
                        "expected": "present",
                        "actual": None,
                    }
                )
        return failures

    def _yuzu_control_updates(self, config_path: Path) -> Dict[str, str]:
        values = self._yuzu_controls_values(config_path)
        updates: Dict[str, str] = dict(self.YUZU_PLAYER0_FIXED_VALUES)
        for key in self.YUZU_PLAYER0_TEMPLATE_KEYS:
            updates[key] = values[key]
            updates[self._yuzu_default_key(key)] = "false"
        return updates

    def _yuzu_controls_values(self, config_path: Path) -> Dict[str, str]:
        values: Dict[str, str] = {}
        try:
            lines = config_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return values

        current_section = ""
        for line in lines:
            stripped = line.strip().lstrip("\ufeff")
            if not stripped or stripped.startswith(("#", ";", "//")):
                continue
            section_name = self._ini_section_name(stripped)
            if section_name:
                current_section = section_name
                continue
            if current_section != self.YUZU_MANAGED_SECTION or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            key = key.strip()
            if key:
                values[key] = value.strip()
        return values

    @staticmethod
    def _yuzu_default_key(key: str) -> str:
        return f"{key}\\default"

    @staticmethod
    def _is_yuzu_sdl_template(value: str) -> bool:
        normalized = str(value or "").strip().strip('"')
        required_parts = ("engine:sdl", "guid:", "port:", "pad:")
        return all(part in normalized for part in required_parts)

    def _apply_auto_configure_cemu_entry(
        self,
        entry: Dict[str, Any],
        mapping: Dict[str, Any],
    ) -> Dict[str, Any]:
        backup_result = backup_cemu_controller_config(self.drive_root)
        backup_status = str(backup_result.get("status") or "")
        if backup_status != "backed_up":
            return {
                **entry,
                "status": "blocked" if backup_status.startswith("cemu_process") else "failed",
                "service_status": backup_status,
                "service_warnings": backup_result.get("warnings") or [],
                "backup_path": backup_result.get("backup_relative_path"),
                "backup_metadata_path": backup_result.get("metadata_relative_path"),
                "reason": f"Cemu backup did not complete: {backup_status or 'unknown'}.",
            }

        target_path = Path(str(backup_result.get("original_path") or "")).resolve()
        target_file = str(
            backup_result.get("original_relative_path")
            or self._relative_or_none(target_path)
            or entry.get("target_file")
            or ""
        )
        render = self._render_cemu_auto_configure_preview(
            target_path=target_path,
            mapping=mapping,
            renderer_intent=entry.get("cemu_renderer_intent"),
            selected_profile_id=Path(target_file).name if target_file else None,
        )
        render_status = str(render.get("status") or "")
        if render_status not in {"preview_ready", "no_changes", "no_changes_with_warnings"}:
            return {
                **entry,
                "status": "failed",
                "service_status": render_status,
                "service_warnings": render.get("warnings") or [],
                "backup_path": backup_result.get("backup_relative_path"),
                "backup_paths": [backup_result.get("backup_relative_path")],
                "backup_metadata_path": backup_result.get("metadata_relative_path"),
                "target_file": target_file,
                "managed_files": [target_file] if target_file else [],
                "reason": f"Cemu proposed XML preview failed after backup: {render_status or 'unknown'}.",
            }

        apply_result = apply_cemu_controller_profile(
            self.drive_root,
            backup_metadata_path=backup_result.get("metadata_relative_path")
            or backup_result.get("metadata_path"),
            proposed_xml_text=str(render.get("proposed_xml_text") or ""),
            operator_consent=True,
            operator_confirmation_phrase=CEMU_APPLY_CONFIRMATION_PHRASE,
        )
        service_status = str(apply_result.get("status") or "")
        status = "applied" if service_status == "applied" else "failed"
        rollback = None
        if status == "failed" and apply_result.get("apply_succeeded") is True:
            rollback = restore_cemu_controller_profile(
                self.drive_root,
                backup_metadata_path=backup_result.get("metadata_relative_path")
                or backup_result.get("metadata_path"),
                operator_consent=True,
                operator_confirmation_phrase=CEMU_RESTORE_CONFIRMATION_PHRASE,
                accept_environmental_proof_drift=True,
            )

        backup_relative_path = backup_result.get("backup_relative_path")
        validation = self._cemu_auto_configure_validation(
            apply_result,
            expected_hash=str(render.get("proposed_hash") or ""),
        )
        current_hash = (
            apply_result.get("sha256_after")
            or self._file_sha256(Path(str(apply_result.get("target_path") or target_path)))
        )
        return {
            **entry,
            "status": status,
            "service_status": service_status,
            "operation": entry.get("operation") or "update",
            "backup_path": backup_relative_path,
            "backup_paths": [backup_relative_path] if backup_relative_path else [],
            "backup_metadata_path": backup_result.get("metadata_relative_path"),
            "target_file": apply_result.get("target_relative_path") or target_file,
            "managed_files": [apply_result.get("target_relative_path") or target_file],
            "validation": validation,
            "current_hash": current_hash,
            "expected_proposed_hash": render.get("proposed_hash"),
            "proposed_hash": render.get("proposed_hash"),
            "write_completed": bool(apply_result.get("apply_succeeded")),
            "rollback": rollback,
            "service_warnings": apply_result.get("warnings") or [],
            "safety": {
                **dict(apply_result.get("safety") or {}),
                "uses_generic_writer": False,
                "uses_generic_cascade": False,
            },
            "reason": self._cemu_auto_configure_apply_reason(
                service_status=service_status,
                rollback=rollback,
            ),
        }

    def _render_cemu_auto_configure_preview(
        self,
        *,
        target_path: Path,
        mapping: Mapping[str, Any],
        renderer_intent: Optional[Mapping[str, Any]] = None,
        selected_profile_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        current_xml = target_path.read_text(encoding="utf-8")
        return render_canonical_to_cemu_profile_preview(
            current_xml,
            (
                dict(renderer_intent)
                if isinstance(renderer_intent, Mapping)
                else self._cemu_controller0_mapping_intent(mapping)
            ),
            selected_profile_id=selected_profile_id,
        )

    @staticmethod
    def _cemu_controller0_mapping_intent(mapping: Mapping[str, Any]) -> Dict[str, Any]:
        controller = mapping.get("controller0") if isinstance(mapping, Mapping) else None
        controls = controller.get("controls") if isinstance(controller, Mapping) else {}
        return {"cemu_controls": dict(controls) if isinstance(controls, Mapping) else {}}

    @staticmethod
    def _cemu_controller0_candidate(preview: Mapping[str, Any]) -> Optional[Mapping[str, Any]]:
        discovery = preview.get("discovery") if isinstance(preview, Mapping) else {}
        candidates = discovery.get("candidates") if isinstance(discovery, Mapping) else []
        for candidate in candidates or []:
            if not isinstance(candidate, Mapping):
                continue
            relative_path = str(candidate.get("relative_path") or "").replace("\\", "/").casefold()
            if not relative_path.endswith("/controllerprofiles/controller0.xml"):
                continue
            if candidate.get("eligible") is True and candidate.get("exists") is True and candidate.get("is_file") is True:
                return candidate
        return None

    @staticmethod
    def _cemu_auto_configure_validation(
        apply_result: Mapping[str, Any],
        *,
        expected_hash: str,
    ) -> Dict[str, Any]:
        actual_hash = str(apply_result.get("sha256_after") or "")
        status = "pass" if actual_hash and actual_hash == expected_hash else "failed"
        failed = []
        if status != "pass":
            failed.append(
                {
                    "key": "controller0.xml/sha256",
                    "expected": expected_hash,
                    "actual": actual_hash or None,
                }
            )
        return {
            "status": status,
            "strategy": "cemu_controller_profile_hash_readback",
            "file_sha256": actual_hash or None,
            "verified": ["controller0.xml/sha256"] if status == "pass" else [],
            "failed": failed,
        }

    @staticmethod
    def _cemu_auto_configure_apply_reason(
        *,
        service_status: str,
        rollback: Optional[Mapping[str, Any]],
    ) -> str:
        if service_status == "applied":
            return "Applied through dedicated Cemu controller profile service."
        if service_status == "audit_log_failed_rolled_back":
            return "Cemu audit failed, so the dedicated service restored the original profile bytes."
        if rollback is not None:
            rollback_status = str(rollback.get("status") or "unknown")
            return f"Cemu apply failed after writing; rollback finished with status {rollback_status}."
        return f"Cemu dedicated apply ended with service status: {service_status or 'unknown'}."

    def _apply_auto_configure_ready_entry(
        self,
        entry: Dict[str, Any],
        mapping: Dict[str, Any],
    ) -> Dict[str, Any]:
        emulator_id = str(entry.get("emulator") or "").lower()
        target_file = str(entry.get("target_file") or "")
        target_path = self.drive_root / target_file
        config_format = str(entry.get("config_format") or "ini").lower()
        if emulator_id == "pcsx2":
            return self._apply_auto_configure_pcsx2_entry(entry, mapping)
        if emulator_id == "cemu":
            return self._apply_auto_configure_cemu_entry(entry, mapping)
        if emulator_id == "duckstation":
            return {
                **entry,
                "status": "blocked",
                "operation": "none",
                "has_changes": False,
                "reason": (
                    "DuckStation persistent setup requires the reviewed receipt-based "
                    "native P1/P2 Setup flow. No legacy write was attempted."
                ),
            }
        if emulator_id == "rpcs3":
            return self._apply_auto_configure_rpcs3_entry(entry)
        if emulator_id == "yuzu":
            return self._apply_auto_configure_yuzu_entry(entry)

        runtime_inspection: Optional[Dict[str, Any]] = None
        runtime_payloads: Dict[Path, bytes] = {}
        if emulator_id == "retroarch":
            if self._retroarch_targets.is_runtime_running():
                return {
                    **entry,
                    "status": "blocked",
                    "reason": "RetroArch is running; close the game before applying controller changes.",
                }
            runtime_inspection = self._retroarch_targets.inspect()
            if runtime_inspection.get("status") != "ready":
                return {
                    **entry,
                    "status": "blocked",
                    "reason": runtime_inspection.get("reason") or "RetroArch runtime target is not ready.",
                }
            # Always write the LaunchBox Retroarch-Controller file games actually load.
            # Domain discovery can still advertise a non-runtime Emulators/RetroArch path.
            runtime_base = Path(str(runtime_inspection.get("base_config") or "").strip())
            if not runtime_base:
                return {
                    **entry,
                    "status": "blocked",
                    "reason": "RetroArch runtime base config path is missing.",
                }
            target_path = runtime_base
            target_file = (
                self._relative_or_none(runtime_base)
                or runtime_inspection.get("base_config_relative")
                or target_file
            )
            entry = {**entry, "target_file": target_file}
            runtime_payloads = self._retroarch_targets.rendered_payloads(runtime_inspection)

        writer = self._config_writer_for_emulator(emulator_id, config_format)
        if writer is None:
            return {
                **entry,
                "status": "failed",
                "reason": f"No writer is available for {config_format} config files.",
            }
        if emulator_id == "pcsx2" and pcsx2_controller_config.is_pcsx2_running():
            return {
                **entry,
                "status": "blocked",
                "reason": "PCSX2.exe is running; close PCSX2 before Auto-Configure All apply.",
            }

        managed_paths = self._managed_live_config_paths(emulator_id, target_path)
        backup_records: List[Tuple[Path, Path]] = []
        backup_rels: List[str] = []
        created_new_paths = [path for path in managed_paths if not path.exists()]
        try:
            for managed_path in managed_paths:
                if not managed_path.exists():
                    continue
                backup_path = create_backup(managed_path, self.drive_root)
                backup_records.append((backup_path, managed_path))
                backup_rels.append(self._relative_or_none(backup_path) or backup_path.as_posix())

            writer(
                target_path,
                mapping=mapping,
                drive_root=self.drive_root,
                backup_on_write=False,
            )
            for runtime_path, payload in runtime_payloads.items():
                self._atomic_replace_and_verify(runtime_path, payload)

            validation = self._validate_auto_configure_write(
                target_path,
                mapping,
                config_format,
                emulator_id=emulator_id,
            )
            if emulator_id == "retroarch" and runtime_inspection is not None:
                runtime_validation = self._retroarch_targets.validate_rendered_state(
                    runtime_inspection
                )
                validation["runtime_alignment"] = runtime_validation
                if runtime_validation.get("status") != "pass":
                    validation["status"] = "failed"
            if validation.get("status") != "pass":
                self._rollback_auto_configure_write(
                    backup_records=backup_records,
                    created_new_paths=created_new_paths,
                    emulator_id=emulator_id,
                )
                return {
                    **entry,
                    "status": "failed",
                    "backup_path": backup_rels[0] if backup_rels else None,
                    "backup_paths": backup_rels,
                    "validation": validation,
                    "reason": "Post-write validation failed; rollback was attempted.",
                }

            return {
                **entry,
                "status": "applied",
                "operation": "create" if target_path in created_new_paths else "update",
                "backup_path": backup_rels[0] if backup_rels else None,
                "backup_paths": backup_rels,
                "validation": validation,
                "current_hash": self._managed_files_hash(managed_paths),
                "reason": "Applied successfully.",
            }
        except Exception as exc:
            self._rollback_auto_configure_write(
                backup_records=backup_records,
                created_new_paths=created_new_paths,
                emulator_id=emulator_id,
            )
            return {
                **entry,
                "status": "failed",
                "backup_path": backup_rels[0] if backup_rels else None,
                "backup_paths": backup_rels,
                "reason": f"Live config write failed: {exc}",
            }

    def _apply_auto_configure_pcsx2_entry(
        self,
        entry: Dict[str, Any],
        mapping: Dict[str, Any],
    ) -> Dict[str, Any]:
        native_mode = entry.get("pcsx2_projection_mode") == "native_xinput_p1_p2"
        if native_mode and mapping.get("schema") != "pcsx2_native_gamepad_mapping.v1":
            return {
                **entry,
                "status": "failed",
                "reason": "PCSX2 native apply is missing its server-compiled P1/P2 mapping.",
            }
        fingerprints = dict(entry.get("fingerprints") or {})
        preview_hash = str(entry.get("preview_hash") or fingerprints.get("preview_hash") or "")
        target_hash = str(entry.get("expected_target_hash") or fingerprints.get("target_hash") or "")
        proposed_hash = str(entry.get("expected_proposed_hash") or fingerprints.get("proposed_hash") or "")
        diff_hash = str(entry.get("expected_diff_hash") or fingerprints.get("diff_hash") or "")
        if not all([preview_hash, target_hash, proposed_hash, diff_hash]):
            return {
                **entry,
                "status": "failed",
                "reason": "PCSX2 dedicated apply requires preview, target, proposed, and diff fingerprints.",
            }

        correlation_id = f"auto-configure-pcsx2-{uuid.uuid4().hex[:8]}"
        if native_mode:
            apply_result = pcsx2_controller_config.apply_pcsx2_native_gamepad_config(
                self.drive_root,
                mapping=mapping,
                manifest=self.manifest,
                preview_hash=preview_hash,
                expected_target_hash=target_hash,
                expected_proposed_hash=proposed_hash,
                expected_diff_hash=diff_hash,
                correlation_id=correlation_id,
                operator_id="controller-wizard-setup",
            )
        else:
            apply_result = pcsx2_controller_config.apply_pcsx2_keyboard_config(
                self.drive_root,
                manifest=self.manifest,
                preview_hash=preview_hash,
                expected_target_hash=target_hash,
                expected_proposed_hash=proposed_hash,
                expected_diff_hash=diff_hash,
                correlation_id=correlation_id,
                operator_id="auto-configure-all",
            )

        service_status = str(apply_result.get("status") or "")
        backup = apply_result.get("backup") if isinstance(apply_result.get("backup"), dict) else {}
        backup_path = backup.get("backup_path") if backup else None
        backup_metadata_path = backup.get("backup_metadata_path") if backup else None
        target_file = (
            apply_result.get("target_relative_path")
            or entry.get("target_file")
            or pcsx2_controller_config.PCSX2_TARGET_RELATIVE_TEXT
        )
        target_path = self.drive_root / Path(str(target_file))
        validation = self._pcsx2_auto_configure_validation(
            apply_result.get("validation") if isinstance(apply_result.get("validation"), dict) else None,
            native=native_mode,
        )
        status = {
            "applied": "applied",
            "no_changes": "unchanged",
            "blocked_process_running": "blocked",
            "fingerprint_mismatch": "failed",
            "validation_failed": "failed",
            "backup_failed": "failed",
            "write_failed": "failed",
            "rejected": "failed",
        }.get(service_status, "failed")

        return {
            **entry,
            "status": status,
            "service_status": service_status,
            "operation": "none" if service_status == "no_changes" else entry.get("operation"),
            "backup_path": backup_path,
            "backup_paths": [backup_path] if backup_path else [],
            "backup_metadata_path": backup_metadata_path,
            "validation": validation,
            "current_hash": apply_result.get("post_write_hash") or self._file_sha256(target_path),
            "managed_files": [str(target_file)],
            "target_file": str(target_file),
            "write_completed": bool(apply_result.get("write_completed")),
            "rollback": apply_result.get("rollback"),
            "safety": apply_result.get("safety"),
            "reason": self._pcsx2_auto_configure_apply_reason(
                apply_result,
                service_status,
                native=native_mode,
            ),
        }

    @staticmethod
    def _pcsx2_auto_configure_validation(
        validation: Optional[Mapping[str, Any]],
        *,
        native: bool = False,
    ) -> Dict[str, Any]:
        if not isinstance(validation, dict):
            return {"status": "not_run"}
        status = "pass" if validation.get("status") == "passed" else validation.get("status")
        return {
            "status": status or "not_run",
            "strategy": validation.get("strategy") or (
                "pcsx2_native_gamepad_ini_readback"
                if native
                else "pcsx2_keyboard_ini_readback"
            ),
            "file_sha256": validation.get("file_sha256"),
            "verified": list(validation.get("verified") or []),
            "failed": list(validation.get("failed") or []),
        }

    @staticmethod
    def _pcsx2_auto_configure_apply_reason(
        apply_result: Dict[str, Any],
        service_status: str,
        *,
        native: bool = False,
    ) -> str:
        if service_status == "applied":
            return (
                "Applied native PCSX2 P1/P2 XInput bindings through the dedicated service."
                if native
                else "Applied through dedicated PCSX2 Keyboard/SDL INI service."
            )
        if service_status == "no_changes":
            return (
                "PCSX2 native P1/P2 XInput bindings already matched and passed readback."
                if native
                else "PCSX2 Keyboard/SDL INI already matched; dedicated service verified the file and created a rollback backup."
            )

        warnings = apply_result.get("warnings") or []
        if warnings and isinstance(warnings[0], dict) and warnings[0].get("reason"):
            return str(warnings[0]["reason"])

        process = apply_result.get("process") or {}
        if isinstance(process, dict) and process.get("reason"):
            return str(process["reason"])

        return f"PCSX2 dedicated apply ended with service status: {service_status or 'unknown'}."

    def _rollback_auto_configure_write(
        self,
        *,
        backup_records: List[Tuple[Path, Path]],
        created_new_paths: List[Path],
        emulator_id: str,
    ) -> None:
        for backup_path, target_path in reversed(backup_records):
            try:
                restore_from_backup(backup_path, target_path)
            except Exception:
                logger.exception("Auto-configure rollback failed for %s", emulator_id)
        backed_up_targets = {target_path for _backup_path, target_path in backup_records}
        for created_path in created_new_paths:
            if created_path in backed_up_targets or not created_path.exists():
                continue
            try:
                created_path.unlink()
            except OSError:
                logger.exception("Failed to remove partial auto-configure file for %s", emulator_id)

    def _snapshot_auto_configure_targets(
        self,
        results: Mapping[str, Mapping[str, Any]],
    ) -> Dict[Path, Optional[bytes]]:
        """Capture every ready lane target before the first batch mutation."""
        snapshot: Dict[Path, Optional[bytes]] = {}
        for emulator_id, entry in results.items():
            if entry.get("status") != "ready":
                continue
            target_file = str(entry.get("target_file") or "").strip()
            if not target_file:
                raise RuntimeError(f"{emulator_id} did not provide a deterministic target file.")
            target_path = (self.drive_root / Path(target_file)).resolve()
            if not self._is_portable_path(target_path):
                raise RuntimeError(f"{emulator_id} target is outside the arcade root.")
            for managed_path in self._managed_live_config_paths(emulator_id, target_path):
                resolved = managed_path.resolve()
                if not self._is_portable_path(resolved):
                    raise RuntimeError(f"{emulator_id} managed file is outside the arcade root.")
                if resolved not in snapshot:
                    snapshot[resolved] = resolved.read_bytes() if resolved.exists() else None
        return snapshot

    def _restore_auto_configure_snapshot(
        self,
        snapshot: Mapping[Path, Optional[bytes]],
    ) -> Dict[str, Any]:
        """Atomically restore a pre-batch byte snapshot and verify every file."""
        errors: List[str] = []
        for target, original in reversed(list(snapshot.items())):
            try:
                if original is None:
                    target.unlink(missing_ok=True)
                    if target.exists():
                        raise OSError("new file still exists after rollback")
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                temporary = target.with_name(f".{target.name}.batch-rollback-{uuid.uuid4().hex}.tmp")
                try:
                    with temporary.open("xb") as handle:
                        handle.write(original)
                        handle.flush()
                        os.fsync(handle.fileno())
                    os.replace(temporary, target)
                finally:
                    temporary.unlink(missing_ok=True)
                if target.read_bytes() != original:
                    raise OSError("byte readback did not match the pre-batch snapshot")
            except Exception as exc:
                errors.append(f"{self._relative_or_none(target) or target}: {exc}")
        return {"verified": not errors, "errors": errors}

    def _atomic_replace_and_verify(self, target: Path, payload: bytes) -> None:
        """Atomically replace one portable file and require exact byte readback."""
        resolved = target.resolve()
        if not self._is_portable_path(resolved):
            raise RuntimeError(f"Atomic write target is outside the arcade root: {resolved}")
        resolved.parent.mkdir(parents=True, exist_ok=True)
        temporary = resolved.with_name(f".{resolved.name}.wizard-write-{uuid.uuid4().hex}.tmp")
        try:
            with temporary.open("xb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, resolved)
        finally:
            temporary.unlink(missing_ok=True)
        if resolved.read_bytes() != payload:
            raise OSError(f"Atomic write readback failed for {resolved}")

    def _auto_configure_response(
        self,
        *,
        status: str,
        dry_run: bool,
        device: Optional[Dict[str, Any]],
        results: Dict[str, Dict[str, Any]],
        plan_fingerprint: Optional[str],
        message: str,
        mapping_source: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        summary = self._auto_configure_summary(results)
        mapping_source = mapping_source or self._chuck_mapping_source_metadata()
        return {
            "status": status,
            "dry_run": dry_run,
            "plan_fingerprint": plan_fingerprint,
            "device": device,
            "mapping_source": mapping_source.get("mapping_source"),
            "mapping_source_path": mapping_source.get("mapping_source_path"),
            "uses_gamepad_preferences": bool(mapping_source.get("uses_gamepad_preferences")),
            "gamepad_preferences_path": mapping_source.get("gamepad_preferences_path"),
            "gamepad_preferences_source": mapping_source.get("gamepad_preferences_source"),
            "user_profile_id": mapping_source.get("user_profile_id"),
            "connected": bool(mapping_source.get("connected")),
            "warning": mapping_source.get("warning"),
            "mapping_source_meta": mapping_source,
            "summary": summary,
            "total_emulators": summary["total"],
            "success_count": summary["applied"],
            "ready_count": summary["ready"],
            "safe_to_apply": summary["ready"] > 0,
            "message": message,
            "results": results,
        }

    def _save_auto_configure_last_known_good(
        self,
        *,
        user_profile_id: Optional[str],
        response: Dict[str, Any],
        mapping_source: Dict[str, Any],
    ) -> None:
        if not mapping_source.get("uses_gamepad_preferences"):
            return
        summary = response.get("summary") if isinstance(response.get("summary"), dict) else {}
        if summary.get("failed") or summary.get("blocked"):
            return
        try:
            gamepad_prefs.save_last_known_good(
                self.drive_root,
                user_profile_id=user_profile_id or mapping_source.get("user_profile_id"),
                payload={
                    "controller_profile": {
                        "profile_id": mapping_source.get("profile_id"),
                        "profile_name": mapping_source.get("profile_name"),
                        "physical_alias": mapping_source.get("physical_alias"),
                    },
                    "transport_identity": mapping_source.get("gamepad_identity"),
                    "mapping_source": mapping_source.get("mapping_source"),
                    "mapping_source_path": mapping_source.get("mapping_source_path"),
                    "preference_source": mapping_source.get("gamepad_preferences_source"),
                    "connected": bool(mapping_source.get("connected")),
                    "warning": mapping_source.get("warning"),
                    "plan_fingerprint": response.get("plan_fingerprint"),
                    "lane_summary": summary,
                    "lane_statuses": {
                        str(emulator): result.get("status")
                        for emulator, result in (response.get("results") or {}).items()
                        if isinstance(result, Mapping)
                    },
                },
            )
        except Exception:
            logger.exception("Failed to save Console Wizard last-known-good state")

    @staticmethod
    def _auto_configure_summary(results: Dict[str, Dict[str, Any]]) -> Dict[str, int]:
        counts = {
            "total": len(results),
            "ready": 0,
            "applied": 0,
            "unchanged": 0,
            "preview_only": 0,
            "snapshot_only": 0,
            "missing": 0,
            "blocked": 0,
            "failed": 0,
            "unsupported": 0,
        }
        for entry in results.values():
            status = str(entry.get("status") or "")
            if status in counts:
                counts[status] += 1
        return counts

    def _auto_configure_plan_fingerprint(
        self,
        *,
        results: Dict[str, Dict[str, Any]],
        device: Optional[Dict[str, Any]],
        controls: Dict[str, Any],
        mapping_source: Optional[Dict[str, Any]] = None,
    ) -> str:
        fingerprint_results = []
        for emulator_id in sorted(results):
            entry = results[emulator_id]
            fingerprint_results.append(
                {
                    "emulator": emulator_id,
                    "status": entry.get("status"),
                    "target_file": entry.get("target_file"),
                    "operation": entry.get("operation"),
                    "current_hash": entry.get("current_hash"),
                    "intended_hash": entry.get("intended_hash"),
                    "managed_files": entry.get("managed_files"),
                    "runtime_alignment_status": entry.get("runtime_alignment_status"),
                }
            )
        payload = {
            "schema": self.AUTO_CONFIGURE_SCHEMA,
            "controls_hash": self._stable_hash(controls),
            "mapping_source": mapping_source or {},
            "device": {
                "device_id": (device or {}).get("device_id"),
                "product": (device or {}).get("product"),
                "device_class": (device or {}).get("device_class"),
                "joystick_index": (device or {}).get("joystick_index"),
                "interface": (device or {}).get("interface"),
            },
            "results": fingerprint_results,
        }
        return self._stable_hash(payload)

    def _managed_live_config_paths(self, emulator_id: str, target_path: Path) -> List[Path]:
        """Return every live file controlled by one batch lane apply."""

        paths = [target_path]
        if emulator_id == "retroarch":
            runtime = self._retroarch_targets.inspect()
            runtime_target = str(runtime.get("base_config") or "").strip()
            if runtime_target and self._path_key(Path(runtime_target)) == self._path_key(target_path):
                paths = self._retroarch_targets.managed_paths(runtime)
        if emulator_id == "dolphin":
            paths.append(target_path.parent / "Dolphin.ini")
        if emulator_id == "rpcs3":
            paths.append(self.drive_root / self.RPCS3_ACTIVE_PROFILES_RELATIVE)
            paths.append(self.drive_root / self.RPCS3_MAIN_CONFIG_RELATIVE)
        deduped: List[Path] = []
        seen: set[str] = set()
        for path in paths:
            key = path.resolve().as_posix().casefold()
            if key in seen:
                continue
            seen.add(key)
            deduped.append(path)
        return deduped

    def _retroarch_runtime_path_allowed(self, path: Path) -> bool:
        """Allow only the proven LaunchBox metadata file beyond manifest prefixes."""

        if path == self._retroarch_targets.emulators_xml:
            return True
        return is_allowed_file(path, self.drive_root, self.sanctioned_paths)

    def _managed_files_hash(self, paths: List[Path]) -> str:
        payload = [
            {
                "path": self._relative_or_none(path) or path.as_posix(),
                "sha256": self._file_sha256(path),
                "exists": path.exists(),
            }
            for path in paths
        ]
        return self._stable_hash(payload)

    @staticmethod
    def _dolphin_target_sections(mapping: Mapping[str, Any]) -> Tuple[str, ...]:
        flat = controller_cascade._flatten_mapping(dict(mapping))
        sections = {
            str(key).split("/", 1)[0]
            for key in flat
            if str(key).startswith("GCPad") and "/" in str(key)
        }
        return tuple(section for section in ("GCPad1", "GCPad2") if section in sections)

    def _dolphin_core_settings(self, mapping: Mapping[str, Any]) -> Dict[str, str]:
        sections = self._dolphin_target_sections(mapping)
        settings = dict(self.DOLPHIN_CORE_PORT_SETTINGS) if "GCPad1" in sections else {}
        if "GCPad2" in sections:
            settings.update(self.DOLPHIN_P2_CORE_PORT_SETTINGS)
        return settings

    def _dolphin_section_failures(
        self,
        config_path: Path,
        mapping: Mapping[str, Any],
        *,
        require_present: bool,
    ) -> List[Dict[str, str]]:
        failures: List[Dict[str, str]] = []
        for section in self._dolphin_target_sections(mapping):
            count = self._duplicate_ini_section_count(config_path, section)
            invalid = count != 1 if require_present else count > 1
            if invalid:
                failures.append({
                    "key": f"duplicate_sections/{section}",
                    "expected": "exactly one section" if require_present else "at most one section",
                    "actual": str(count),
                })
        dolphin_ini_path = config_path.parent / "Dolphin.ini"
        core_count = self._duplicate_ini_section_count(dolphin_ini_path, "Core")
        invalid_core = core_count != 1 if require_present else core_count > 1
        if invalid_core:
            failures.append({
                "key": "duplicate_sections/Core",
                "expected": "exactly one section" if require_present else "at most one section",
                "actual": str(core_count),
            })
        return failures

    def _sidecar_config_matches(
        self,
        emulator_id: str,
        target_path: Path,
        mapping: Mapping[str, Any],
    ) -> bool:
        if emulator_id == "dolphin":
            return self._dolphin_core_config_matches(
                target_path.parent / "Dolphin.ini",
                mapping,
            )
        return True

    def _dolphin_core_config_matches(
        self,
        dolphin_ini_path: Path,
        mapping: Mapping[str, Any],
    ) -> bool:
        if not dolphin_ini_path.exists():
            return False
        actual = self._read_ini_section_values(dolphin_ini_path, sections=("Core",))
        expected = {
            f"Core/{key}": value
            for key, value in self._dolphin_core_settings(mapping).items()
        }
        return bool(expected) and all(actual.get(key) == value for key, value in expected.items())

    def _config_writer_for_emulator(
        self,
        emulator_id: str,
        config_format: str,
    ):
        if not is_live_write_enabled(emulator_id):
            return None
        if emulator_id == "retroarch":
            return self._write_retroarch_cfg_config
        if emulator_id == "dolphin":
            return self._write_dolphin_gcpadnew_config
        if emulator_id == "pcsx2":
            return self._write_pcsx2_keyboard_ini
        if emulator_id == "ppsspp":
            return self._write_ppsspp_controls_ini
        normalized = "yaml" if config_format == "yml" else config_format
        return controller_cascade.CONFIG_WRITERS.get(normalized)

    def _config_mapping_matches(
        self,
        config_path: Path,
        mapping: Dict[str, Any],
        config_format: str,
        emulator_id: Optional[str] = None,
    ) -> bool:
        if not config_path.exists():
            return False
        normalized_emulator = str(emulator_id or "").lower()
        if normalized_emulator == "retroarch" and self._stale_retroarch_nested_keys(config_path):
            return False
        if normalized_emulator == "retroarch" and self._retroarch_managed_key_failures(
            config_path,
            mapping,
        ):
            return False
        if normalized_emulator == "dolphin" and self._stale_dolphin_flat_keys(config_path):
            return False
        if normalized_emulator == "dolphin" and self._dolphin_section_failures(
            config_path,
            mapping,
            require_present=True,
        ):
            return False
        if normalized_emulator == "pcsx2" and self._pcsx2_section_failures(config_path):
            return False
        if normalized_emulator == "ppsspp" and self._stale_ppsspp_generic_keys(config_path):
            return False
        if normalized_emulator == "ppsspp" and self._duplicate_ini_section_count(config_path, "ControlMapping") > 1:
            return False
        expected = {
            str(key): str(value)
            for key, value in controller_cascade._flatten_mapping(mapping).items()
        }
        if not expected:
            return False
        actual = self._read_config_values(config_path, config_format, emulator_id=emulator_id)
        return all(actual.get(key) == value for key, value in expected.items())

    def _validate_auto_configure_write(
        self,
        config_path: Path,
        mapping: Dict[str, Any],
        config_format: str,
        emulator_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        expected = {
            str(key): str(value)
            for key, value in controller_cascade._flatten_mapping(mapping).items()
        }
        actual = self._read_config_values(config_path, config_format, emulator_id=emulator_id)
        failed = [
            {"key": key, "expected": value, "actual": actual.get(key)}
            for key, value in expected.items()
            if actual.get(key) != value
        ]
        stale_keys: List[str] = []
        normalized_emulator = str(emulator_id or "").lower()
        if normalized_emulator == "pcsx2":
            pcsx2_validation = pcsx2_controller_config.validate_pcsx2_keyboard_file(config_path)
            return {
                "status": "pass" if pcsx2_validation.get("status") == "passed" else "failed",
                "strategy": pcsx2_validation.get("strategy") or "pcsx2_keyboard_ini_readback",
                "verified": list(pcsx2_validation.get("verified") or []),
                "failed": list(pcsx2_validation.get("failed") or []),
            }
        if normalized_emulator == "retroarch":
            stale_keys = self._stale_retroarch_nested_keys(config_path)
            failed.extend(self._retroarch_managed_key_failures(config_path, mapping))
        elif normalized_emulator == "dolphin":
            stale_keys = self._stale_dolphin_flat_keys(config_path)
            failed.extend(
                self._dolphin_section_failures(
                    config_path,
                    mapping,
                    require_present=True,
                )
            )
            dolphin_ini_path = config_path.parent / "Dolphin.ini"
            if not self._dolphin_core_config_matches(dolphin_ini_path, mapping):
                actual_core = self._read_ini_section_values(
                    dolphin_ini_path,
                    sections=("Core",),
                )
                for key, value in self._dolphin_core_settings(mapping).items():
                    readback_key = f"Core/{key}"
                    if actual_core.get(readback_key) != value:
                        failed.append(
                            {
                                "key": readback_key,
                                "expected": value,
                                "actual": actual_core.get(readback_key),
                            }
                        )
        elif normalized_emulator == "ppsspp":
            stale_keys = self._stale_ppsspp_generic_keys(config_path)
            if self._duplicate_ini_section_count(config_path, "ControlMapping") > 1:
                failed.append(
                    {
                        "key": "duplicate_sections",
                        "expected": "single ControlMapping section",
                        "actual": "multiple ControlMapping sections",
                    }
                )
        if stale_keys:
            failed.append(
                {
                    "key": "stale_generic_keys",
                    "expected": "absent",
                    "actual": ", ".join(stale_keys[:8]),
                }
            )
        return {
            "status": "pass" if not failed else "failed",
            "strategy": self._readback_strategy(config_format, emulator_id=emulator_id),
            "verified": [key for key in expected if actual.get(key) == expected[key]],
            "failed": failed,
        }

    def _read_config_values(
        self,
        config_path: Path,
        config_format: str,
        *,
        emulator_id: Optional[str] = None,
    ) -> Dict[str, str]:
        normalized_emulator = str(emulator_id or "").lower()
        if normalized_emulator == "dolphin":
            return self._read_ini_section_values(config_path, section_prefixes=("GCPad",))
        if normalized_emulator == "pcsx2":
            return self._read_ini_section_values(config_path, sections=("InputSources", "Pad1"))
        if normalized_emulator == "ppsspp":
            return self._read_ini_section_values(config_path, sections=("ControlMapping",))
        normalized = self._normalize_config_format(config_format)
        if normalized in {"ini", "cfg"}:
            return self._read_key_value_config(config_path)
        if normalized in {"yaml", "yml"}:
            parsed = self._read_yaml_config(config_path)
            if parsed is not None:
                return self._flatten_readback_values(parsed)
            return self._read_key_value_config(config_path)
        if normalized == "json":
            parsed = self._read_json_config(config_path)
            if parsed is not None:
                return self._flatten_readback_values(parsed)
            return self._read_key_value_config(config_path)
        if normalized == "toml":
            parsed = self._read_toml_config(config_path)
            if parsed is not None:
                return self._flatten_readback_values(parsed)
            return self._read_key_value_config(config_path)
        if normalized == "xml":
            return self._read_xml_config(config_path)
        return self._read_key_value_config(config_path)

    @staticmethod
    def _normalize_config_format(config_format: str) -> str:
        normalized = str(config_format or "ini").strip().lower()
        return "yaml" if normalized == "yml" else normalized

    def _readback_strategy(self, config_format: str, *, emulator_id: Optional[str] = None) -> str:
        normalized_emulator = str(emulator_id or "").lower()
        if normalized_emulator == "dolphin":
            return "dolphin_gcpadnew_section_readback"
        if normalized_emulator == "pcsx2":
            return "pcsx2_keyboard_ini_readback"
        if normalized_emulator == "ppsspp":
            return "ppsspp_controlmapping_section_readback"
        normalized = self._normalize_config_format(config_format)
        return {
            "cfg": "key_value_readback",
            "ini": "key_value_readback",
            "yaml": "yaml_nested_readback",
            "json": "json_nested_readback",
            "toml": "toml_nested_readback",
            "xml": "xml_nested_readback",
        }.get(normalized, "key_value_readback")

    @staticmethod
    def _flatten_readback_values(data: Any) -> Dict[str, str]:
        if not isinstance(data, dict):
            return {}
        return {
            str(key): str(value)
            for key, value in controller_cascade._flatten_mapping(data).items()
        }

    @staticmethod
    def _read_json_config(config_path: Path) -> Optional[Dict[str, Any]]:
        try:
            data = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    @staticmethod
    def _read_yaml_config(config_path: Path) -> Optional[Dict[str, Any]]:
        if controller_cascade.yaml is None:
            return None
        try:
            with open(config_path, "r", encoding="utf-8") as handle:
                data = controller_cascade.yaml.safe_load(handle) or {}
        except Exception:
            return None
        return data if isinstance(data, dict) else None

    @staticmethod
    def _read_toml_config(config_path: Path) -> Optional[Dict[str, Any]]:
        parser = controller_cascade.tomllib or controller_cascade.tomli
        if parser is None:
            return None
        try:
            with open(config_path, "rb") as handle:
                data = parser.load(handle)
        except Exception:
            return None
        return data if isinstance(data, dict) else None

    def _read_xml_config(self, config_path: Path) -> Dict[str, str]:
        try:
            root = ET.parse(config_path).getroot()
        except (OSError, ET.ParseError):
            return {}
        entries: Dict[str, str] = {}

        def visit(node: ET.Element, parts: List[str]) -> None:
            children = list(node)
            if not children:
                text = (node.text or "").strip()
                if text:
                    entries[".".join(parts)] = text
                return
            for child in children:
                visit(child, [*parts, child.tag])

        visit(root, [])
        return entries

    @staticmethod
    def _read_key_value_config(config_path: Path) -> Dict[str, str]:
        entries: Dict[str, str] = {}
        try:
            lines = config_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return entries
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith(("#", ";", "//", "[")):
                continue
            if "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            entries[key.strip()] = value.strip().strip('"')
        return entries

    @staticmethod
    def _read_ini_section_values(
        config_path: Path,
        *,
        sections: Tuple[str, ...] = (),
        section_prefixes: Tuple[str, ...] = (),
    ) -> Dict[str, str]:
        entries: Dict[str, str] = {}
        try:
            lines = config_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return entries

        current_section = ""
        for line in lines:
            stripped = line.strip().lstrip("\ufeff")
            if not stripped or stripped.startswith(("#", ";", "//")):
                continue
            if stripped.startswith("[") and stripped.endswith("]"):
                current_section = stripped[1:-1].strip()
                continue
            if "=" not in stripped or not current_section:
                continue

            key, value = stripped.split("=", 1)
            key = key.strip()
            if not key:
                continue

            section_allowed = current_section in sections if sections else False
            prefix_allowed = any(current_section.startswith(prefix) for prefix in section_prefixes)
            if not section_allowed and not prefix_allowed:
                continue
            entries[f"{current_section}/{key}"] = value.strip().strip('"')
        return entries

    def _write_retroarch_cfg_config(
        self,
        config_path: Path,
        mapping: Dict[str, Any],
        *,
        drive_root: Path,
        backup_on_write: bool,
    ) -> None:
        """Write RetroArch as flat input_player1_* keys and remove stale nested keys."""

        if config_path.exists() and backup_on_write:
            create_backup(config_path, drive_root)
        self._atomic_replace_and_verify(
            config_path,
            self._render_retroarch_cfg_payload(config_path, mapping),
        )

    def _render_retroarch_cfg_payload(
        self,
        config_path: Path,
        mapping: Dict[str, Any],
    ) -> bytes:
        """Render one canonical occurrence of each Wizard-owned RetroArch key."""

        flat = controller_cascade._flatten_mapping(mapping)
        if not flat:
            raise ValueError("RetroArch mapping is empty.")
        flat = {str(key): value for key, value in flat.items()}
        expected_keys, superseded_keys = self._retroarch_managed_key_sets(flat)
        raw = config_path.read_bytes() if config_path.exists() else b""
        has_bom = raw.startswith(b"\xef\xbb\xbf")
        text = raw.decode("utf-8-sig", errors="replace")
        newline = "\r\n" if "\r\n" in text else "\n"
        lines = []
        for line in text.splitlines():
            existing_key = self._ini_line_key(line.strip()) or ""
            if (
                self._is_stale_retroarch_nested_key(existing_key)
                or existing_key in expected_keys
                or existing_key in superseded_keys
            ):
                continue
            lines.append(line)

        for key in sorted(flat):
            value = flat[key]
            escaped = str(value).replace('"', '\\"')
            lines.append(f'{key} = "{escaped}"')

        payload = (newline.join(lines) + (newline if lines else "")).encode("utf-8")
        if has_bom:
            payload = b"\xef\xbb\xbf" + payload
        return payload

    @staticmethod
    def _retroarch_managed_key_sets(
        mapping: Mapping[str, Any],
    ) -> Tuple[set[str], set[str]]:
        """Return exact output keys and obsolete aliases/counterparts they own."""

        expected = {str(key) for key in mapping}
        superseded: set[str] = set()
        for key in expected:
            match = re.fullmatch(r"input_player\d+_(.+)", key)
            if not match:
                continue
            suffix = match.group(1)
            superseded.add(f"input_{suffix}")
            if suffix.endswith("_btn"):
                counterpart = f"{suffix[:-4]}_axis"
            elif suffix.endswith("_axis"):
                counterpart = f"{suffix[:-5]}_btn"
            else:
                continue
            superseded.add(f"input_{counterpart}")
            superseded.add(key[: -len(suffix)] + counterpart)
        superseded.difference_update(expected)
        return expected, superseded

    def _retroarch_managed_key_failures(
        self,
        config_path: Path,
        mapping: Mapping[str, Any],
    ) -> List[Dict[str, str]]:
        """Report duplicate managed keys or stale button/axis alternatives."""

        expected, superseded = self._retroarch_managed_key_sets(
            controller_cascade._flatten_mapping(dict(mapping))
        )
        counts: Dict[str, int] = {}
        try:
            lines = config_path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        except OSError:
            lines = []
        for line in lines:
            key = self._ini_line_key(line.strip())
            if key:
                counts[key] = counts.get(key, 0) + 1
        failures = [
            {
                "key": key,
                "expected": "exactly one managed key",
                "actual": str(counts.get(key, 0)),
            }
            for key in sorted(expected)
            if counts.get(key, 0) != 1
        ]
        failures.extend(
            {
                "key": key,
                "expected": "absent conflicting alias",
                "actual": str(counts[key]),
            }
            for key in sorted(superseded)
            if counts.get(key, 0)
        )
        return failures

    def _write_dolphin_gcpadnew_config(
        self,
        config_path: Path,
        mapping: Dict[str, Any],
        *,
        drive_root: Path,
        backup_on_write: bool,
    ) -> None:
        """Write Dolphin controls as real GCPadNew.ini section keys."""

        section_updates: Dict[str, Dict[str, str]] = {}
        for raw_key, raw_value in controller_cascade._flatten_mapping(mapping).items():
            key = str(raw_key)
            if not key.startswith("GCPad") or "/" not in key:
                continue
            section, setting = key.split("/", 1)
            if section not in {"GCPad1", "GCPad2"}:
                raise ValueError("Dolphin setup can manage only GCPad1 and GCPad2.")
            section_updates.setdefault(section, {})[setting] = str(raw_value)

        if "GCPad1" not in section_updates:
            raise ValueError("Dolphin mapping does not contain a GCPad1 section.")
        if self._dolphin_section_failures(config_path, mapping, require_present=False):
            raise ValueError("Dolphin managed sections must be unique before writing.")

        device_bindings: set[str] = set()
        for section, updates in section_updates.items():
            device_binding = updates.get("Device")
            if not isinstance(device_binding, str) or not re.fullmatch(
                r"XInput/[0-9]+/Gamepad",
                device_binding,
            ):
                raise ValueError(f"{section} is missing its server-resolved XInput device binding.")
            if device_binding in device_bindings:
                raise ValueError("Dolphin P1 and P2 cannot share one XInput device binding.")
            device_bindings.add(device_binding)
            updates.setdefault("Main Stick/Modifier/Range", "50.0")
            updates.setdefault("C-Stick/Modifier/Range", "50.0")

        self._write_ini_section_updates(
            config_path,
            section_updates,
            drive_root=drive_root,
            backup_on_write=backup_on_write,
            stale_key_predicate=self._is_stale_dolphin_flat_key,
        )
        self._write_ini_section_updates(
            config_path.parent / "Dolphin.ini",
            {"Core": self._dolphin_core_settings(mapping)},
            drive_root=drive_root,
            backup_on_write=backup_on_write,
            stale_key_predicate=lambda _key: False,
        )

    def _write_ppsspp_controls_ini(
        self,
        config_path: Path,
        mapping: Dict[str, Any],
        *,
        drive_root: Path,
        backup_on_write: bool,
    ) -> None:
        """Write PPSSPP controls as real [ControlMapping] entries."""

        control_updates: Dict[str, str] = {}
        for raw_key, raw_value in controller_cascade._flatten_mapping(mapping).items():
            key = str(raw_key)
            if not key.startswith("ControlMapping/"):
                continue
            control_name = key.split("/", 1)[1]
            if control_name:
                control_updates[control_name] = str(raw_value)

        if not control_updates:
            raise ValueError("PPSSPP mapping does not contain ControlMapping entries.")

        self._write_ini_section_updates(
            config_path,
            {"ControlMapping": control_updates},
            drive_root=drive_root,
            backup_on_write=backup_on_write,
            stale_key_predicate=self._is_stale_ppsspp_generic_key,
        )

    def _write_pcsx2_keyboard_ini(
        self,
        config_path: Path,
        mapping: Dict[str, Any],
        *,
        drive_root: Path,
        backup_on_write: bool,
    ) -> None:
        """Write PCSX2 V1 Keyboard INI Pad1 entries through the dedicated path."""

        if pcsx2_controller_config.is_pcsx2_running():
            raise RuntimeError("PCSX2.exe is running; close PCSX2 before writing PCSX2.ini.")
        relative_path = self._relative_or_none(config_path) or ""
        if relative_path.casefold() != pcsx2_controller_config.PCSX2_TARGET_RELATIVE_TEXT.casefold():
            raise ValueError("PCSX2 writer accepts only the exact portable PCSX2.ini target.")
        if not config_path.exists():
            raise FileNotFoundError("PCSX2 Keyboard INI target must already exist.")

        duplicate_failures = self._pcsx2_section_failures(config_path)
        if duplicate_failures:
            raise ValueError("PCSX2.ini must contain exactly one [InputSources] and one [Pad1] section.")

        section_updates: Dict[str, Dict[str, str]] = {"InputSources": {}, "Pad1": {}}
        for raw_key, raw_value in controller_cascade._flatten_mapping(mapping).items():
            key = str(raw_key)
            if "/" not in key:
                continue
            section, setting = key.split("/", 1)
            if section in section_updates and setting:
                section_updates[section][setting] = str(raw_value)

        if not section_updates["InputSources"] or not section_updates["Pad1"]:
            raise ValueError("PCSX2 mapping must contain InputSources and Pad1 entries.")

        self._write_ini_section_updates(
            config_path,
            section_updates,
            drive_root=drive_root,
            backup_on_write=backup_on_write,
            stale_key_predicate=lambda _key: False,
        )

    def _write_ini_section_updates(
        self,
        config_path: Path,
        section_updates: Dict[str, Dict[str, str]],
        *,
        drive_root: Path,
        backup_on_write: bool,
        stale_key_predicate,
    ) -> None:
        """Patch named INI sections while preserving unrelated lines."""

        if config_path.exists():
            lines = config_path.read_text(encoding="utf-8", errors="replace").splitlines()
        else:
            lines = []

        if config_path.exists() and backup_on_write:
            create_backup(config_path, drive_root)

        pending: Dict[str, Dict[str, str]] = {
            section: dict(values) for section, values in section_updates.items()
        }
        seen_sections: set[str] = set()
        output: List[str] = []
        current_section = ""
        skip_current_section = False

        def flush_missing(section: str) -> None:
            missing = pending.get(section)
            if not missing:
                return
            for key, value in missing.items():
                output.append(f"{key} = {value}")
            missing.clear()

        for raw_line in lines:
            stripped = raw_line.strip().lstrip("\ufeff")
            if stripped.startswith("[") and stripped.endswith("]"):
                flush_missing(current_section)
                current_section = stripped[1:-1].strip()
                if current_section in section_updates and current_section in seen_sections:
                    skip_current_section = True
                    continue
                skip_current_section = False
                seen_sections.add(current_section)
                output.append(raw_line)
                continue
            if skip_current_section:
                continue

            key = self._ini_line_key(stripped)
            if key and stale_key_predicate(key):
                continue

            section_pending = pending.get(current_section)
            if key and section_pending is not None and key in section_pending:
                output.append(f"{key} = {section_pending.pop(key)}")
                continue
            if key and current_section in section_updates and key in section_updates[current_section]:
                continue

            output.append(raw_line)

        flush_missing(current_section)

        for section, updates in pending.items():
            if section in seen_sections or not updates:
                continue
            if output and output[-1].strip():
                output.append("")
            output.append(f"[{section}]")
            for key, value in updates.items():
                output.append(f"{key} = {value}")

        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_path.write_text("\n".join(output).rstrip() + "\n", encoding="utf-8")

    @staticmethod
    def _ini_line_key(stripped_line: str) -> Optional[str]:
        stripped_line = stripped_line.lstrip("\ufeff")
        if not stripped_line or stripped_line.startswith(("#", ";", "//", "[")):
            return None
        if "=" not in stripped_line:
            return None
        key, _value = stripped_line.split("=", 1)
        return key.strip() or None

    def _stale_dolphin_flat_keys(self, config_path: Path) -> List[str]:
        return self._stale_ini_keys(config_path, self._is_stale_dolphin_flat_key)

    def _stale_ppsspp_generic_keys(self, config_path: Path) -> List[str]:
        return self._stale_ini_keys(config_path, self._is_stale_ppsspp_generic_key)

    def _stale_retroarch_nested_keys(self, config_path: Path) -> List[str]:
        return self._stale_ini_keys(config_path, self._is_stale_retroarch_nested_key)

    @staticmethod
    def _stale_ini_keys(config_path: Path, predicate) -> List[str]:
        try:
            lines = config_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return []
        stale: List[str] = []
        for line in lines:
            key = ConsoleWizardManager._ini_line_key(line.strip())
            if key and predicate(key):
                stale.append(key)
        return stale

    @staticmethod
    def _duplicate_ini_section_count(config_path: Path, section_name: str) -> int:
        try:
            lines = config_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return 0
        count = 0
        expected = section_name.strip().casefold()
        for line in lines:
            stripped = line.strip().lstrip("\ufeff")
            if not (stripped.startswith("[") and stripped.endswith("]")):
                continue
            if stripped[1:-1].strip().casefold() == expected:
                count += 1
        return count

    def _pcsx2_section_failures(self, config_path: Path) -> List[Dict[str, str]]:
        failures: List[Dict[str, str]] = []
        for section_name in pcsx2_controller_config.PCSX2_MANAGED_SECTIONS:
            count = self._duplicate_ini_section_count(config_path, section_name)
            if count != 1:
                failures.append(
                    {
                        "key": f"duplicate_sections/{section_name}",
                        "expected": "exactly one section",
                        "actual": str(count),
                    }
                )
        return failures

    @staticmethod
    def _is_stale_dolphin_flat_key(key: str) -> bool:
        return key.startswith("GCPad") and "/" in key

    @staticmethod
    def _is_stale_ppsspp_generic_key(key: str) -> bool:
        player_prefix, separator, _control = key.partition(".")
        return bool(separator and player_prefix in {"p1", "p2", "p3", "p4"})

    @staticmethod
    def _is_stale_retroarch_nested_key(key: str) -> bool:
        return key.startswith("input.input_player")

    @staticmethod
    def _stable_hash(payload: Any) -> str:
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

    def preview_fingerprint(self, *, context: str, results: Any) -> str:
        """Bind a reviewed Wizard preview to its context and full result set."""
        return self._stable_hash({"context": str(context), "results": results})

    @staticmethod
    def _file_sha256(path: Path) -> Optional[str]:
        if not path.exists() or not path.is_file():
            return None
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def _filter_emulators(
        self, emulator_filter: Optional[Iterable[str]]
    ) -> List[EmulatorInfo]:
        wanted = {name.lower() for name in emulator_filter or []}
        discovered = self.discovery.discover_emulators(console_only=True)
        domains = self._domain_inventory(discovered)
        snapshot_targets = {
            str(domain.get("id"))
            for domain in domains
            if domain.get("snapshot_enabled") is True
        }
        infos: List[EmulatorInfo] = []
        seen_types: set[str] = set()
        for info in discovered:
            info_type = info.type.lower()
            if not is_snapshot_enabled(info_type):
                continue
            if info_type not in snapshot_targets:
                continue
            if info_type in seen_types:
                continue
            seen_types.add(info_type)
            infos.append(info)
        if not wanted:
            return infos
        filtered = [info for info in infos if info.type.lower() in wanted]
        if not filtered:
            raise HTTPException(
                status_code=404,
                detail=f"No emulators matched filter: {sorted(wanted)}",
            )
        return filtered

    def _current_config_path(self, emulator: str) -> Path:
        return self.drive_root / self.CURRENT_ROOT / emulator / "mapping.json"

    def _default_config_path(self, emulator: str) -> Path:
        return self.drive_root / self.DEFAULTS_ROOT / emulator / "mapping.json"

    def _ensure_sanctioned(self, path: Path) -> None:
        if not is_allowed_file(path, self.drive_root, self.sanctioned_paths):
            raise HTTPException(
                status_code=403,
                detail=f"Path not sanctioned by manifest: {self._relative_or_none(path) or path}",
            )

    def _real_config_result(
        self,
        status: str,
        *,
        file: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> Dict[str, Optional[str]]:
        return {
            "real_config_status": status,
            "real_config_file": file,
            "real_config_reason": reason,
        }

    def _apply_to_emulator_config(
        self,
        emulator_type: str,
        mapping: Dict[str, Any],
        info: EmulatorInfo,
        backup: bool = True,
        dry_run: bool = False,
    ) -> Dict[str, Optional[str]]:
        """
        Apply mapping to the actual emulator config file (e.g., mame.ini, retroarch.cfg).
        Returns live config status metadata for the UI/reporting layer.
        """
        emulator_key = emulator_type.lower()
        domain = self._domain_for(emulator_key)
        if not is_live_write_enabled(emulator_key):
            return self._real_config_result(
                str(domain.get("classification") or "skipped"),
                reason=(
                    "live emulator config write not attempted: "
                    f"{domain.get('reason') or 'domain is not live-write enabled'}"
                ),
            )

        config_path: Optional[Path] = None
        if emulator_key == "pcsx2":
            resolution = pcsx2_controller_config.resolve_pcsx2_keyboard_target(
                self.drive_root,
                manifest=self.manifest,
            )
            rel_target = (
                resolution.get("target_relative_path")
                or pcsx2_controller_config.PCSX2_TARGET_RELATIVE_TEXT
            )
            if resolution.get("status") != "ready":
                return self._real_config_result(
                    "path_not_found" if resolution.get("status") == "missing" else "blocked",
                    file=str(rel_target),
                    reason=str(
                        resolution.get("reason")
                        or "PCSX2 exact portable Keyboard INI target is not ready."
                    ),
                )
            if pcsx2_controller_config.is_pcsx2_running():
                return self._real_config_result(
                    "blocked",
                    file=str(rel_target),
                    reason="PCSX2.exe is running; close PCSX2 before apply or restore.",
                )
            config_path = Path(str(resolution["target_path"]))
        elif info.config_path:
            config_path = Path(info.config_path) if isinstance(info.config_path, str) else info.config_path

        # Fallback to DEFAULT_CONFIG_PATHS resolved against the configured root contract.
        if emulator_key != "pcsx2" and (not config_path or not config_path.exists()):
            config_path = controller_cascade._resolve_config_path(
                self.drive_root,
                controller_cascade.DEFAULT_CONFIG_PATHS.get(emulator_key),
            )
            if config_path is None:
                config_hint = controller_cascade.DEFAULT_CONFIG_PATHS.get(emulator_key)
                if config_hint:
                    config_hint_str = str(config_hint)
                    if config_hint_str.startswith("~"):
                        import os
                        config_path = Path(os.path.expanduser(config_hint_str))
                    else:
                        config_path = resolve_runtime_path(config_hint, drive_root=self.drive_root)

        if not config_path:
            logger.warning("No config path for %s, skipping real config write", emulator_type)
            return self._real_config_result(
                "no_config_path",
                reason="no live emulator config target discovered",
            )

        rel_path = self._relative_or_none(config_path) or str(config_path)
        if not is_allowed_file(config_path, self.drive_root, self.sanctioned_paths):
            logger.warning("Config path not sanctioned: %s", config_path)
            return self._real_config_result(
                "not_sanctioned",
                file=rel_path,
                reason=f"Path not in sanctioned list: {config_path}",
            )

        profile = self._load_profile(emulator_key)
        format_hint = str(
            (profile or {}).get("config_format") or info.config_format or "ini"
        ).lower()
        if format_hint == "yml":
            format_hint = "yaml"

        writer = self._config_writer_for_emulator(emulator_key, format_hint)
        if emulator_key == "mame":
            writer_available = hasattr(controller_cascade, "_apply_mame_mapping")
        else:
            writer_available = writer is not None

        if not writer_available:
            logger.warning("No writer for format %s, skipping", format_hint)
            return self._real_config_result(
                "no_writer",
                file=rel_path,
                reason=f"live writer is not implemented for format {format_hint}",
            )

        if dry_run:
            if not config_path.exists():
                return self._real_config_result(
                    "path_not_found",
                    file=rel_path,
                    reason=f"Config not found at {rel_path}; verify emulator installation.",
                )
            return self._real_config_result(
                "write_available",
                file=rel_path,
                reason="dry run; live emulator config target is writable",
            )

        try:
            if emulator_key == "teknoparrot":
                logger.info(f"TeknoParrot mapping prepared ({len(mapping.get('bindings', {}))} bindings)")
                return self._real_config_result(
                    "skipped",
                    file=rel_path,
                    reason="non-shipping emulator target is not written by Console Wizard generate-configs",
                )
            elif emulator_key == "mame":
                controller_cascade._apply_mame_mapping(
                    config_path,
                    mapping,
                    drive_root=self.drive_root,
                    backup_on_write=backup,
                )
            else:
                writer(
                    config_path,
                    mapping=mapping,
                    drive_root=self.drive_root,
                    backup_on_write=backup,
                )

            logger.info(f"Applied mapping to {emulator_type} config: {rel_path or config_path}")
            return self._real_config_result(
                "written",
                file=rel_path,
                reason=None,
            )

        except Exception as exc:
            logger.exception(f"Failed to apply mapping to {emulator_type} config: {exc}")
            return self._real_config_result(
                "failed",
                file=rel_path,
                reason=f"live emulator config write failed: {exc}",
            )

    def _load_profile(self, emulator_type: str) -> Optional[Dict[str, Any]]:
        """Load emulator profile from JSON file, with caching."""
        if emulator_type in self._profile_cache:
            return self._profile_cache[emulator_type]

        drive_profile_path = self.drive_root / PROFILES_DIR / f"{emulator_type}.json"
        project_profile_path = get_project_root() / PROFILES_DIR / f"{emulator_type}.json"
        profile_path = drive_profile_path if drive_profile_path.exists() else project_profile_path
        if not profile_path.exists():
            self._profile_cache[emulator_type] = None
            return None

        try:
            with open(profile_path, "r", encoding="utf-8") as f:
                profile = json.load(f)
            self._profile_cache[emulator_type] = profile
            logger.info(f"Loaded profile for {emulator_type} from {profile_path}")
            return profile
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning(f"Failed to load profile for {emulator_type}: {exc}")
            self._profile_cache[emulator_type] = None
            return None

    def _build_mapping_for_emulator(
        self, emulator: str, controls: Dict[str, Any]
    ) -> Dict[str, Any]:
        emulator = emulator.lower()

        if emulator == "pcsx2":
            return self._pcsx2_keyboard_mapping(controls)

        profile = self._load_profile(emulator)
        if emulator == "dolphin":
            return self._dolphin_mapping(controls, profile=profile)
        if emulator == "cemu":
            return self._cemu_mapping(controls, profile=profile)
        if emulator == "rpcs3":
            return self._rpcs3_mapping(controls, profile=profile)
        if emulator == "redream":
            return self._redream_mapping(controls, profile=profile)
        if emulator == "ppsspp":
            return self._ppsspp_mapping(controls, profile=profile)

        if profile:
            return self._build_mapping_from_profile(emulator, controls, profile)

        if emulator == "retroarch":
            return self._retroarch_mapping(controls)
        if emulator == "mame":
            return self._mame_mapping(controls)
        if emulator == "teknoparrot":
            return self._teknoparrot_mapping(controls)
        return self._default_mapping(controls)

    def _build_mapping_from_profile(
        self, emulator: str, controls: Dict[str, Any], profile: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Build mapping using profile-based approach."""
        button_mapping = profile.get("button_mapping", {})
        special_controls = profile.get("special_controls", {})
        analog_mapping = profile.get("analog_mapping", {})
        supported_players = profile.get("supported_players", 2)

        mapping: Dict[str, Any] = {}
        for logical, payload in controls.items():
            parsed = self._parse_logical(logical)
            if not parsed:
                continue
            player_idx, control_name = parsed

            if int(player_idx) > supported_players:
                continue

            mapped_key = (
                button_mapping.get(control_name)
                or special_controls.get(control_name)
                or analog_mapping.get(control_name)
            )
            if not mapped_key:
                continue

            if emulator == "retroarch":
                config_key = f"input_player{player_idx}_{mapped_key}"
                mapping[config_key] = str(payload.get("pin"))
            elif emulator == "pcsx2":
                config_key = f"Pad{player_idx}/{mapped_key}"
                mapping[config_key] = str(payload.get("pin"))
            else:
                config_key = str(mapped_key)
                mapping[config_key] = str(payload.get("pin"))

        return mapping

    def _retroarch_mapping(self, controls: Dict[str, Any]) -> Dict[str, Any]:
        mapping: Dict[str, Any] = {}
        for logical, payload in controls.items():
            parsed = self._parse_logical(logical)
            if not parsed:
                continue
            player_idx, control_name = parsed
            retro_key = None
            if control_name in self.RETROARCH_BUTTON_MAPPING:
                retro_key = self.RETROARCH_BUTTON_MAPPING[control_name]
            elif control_name in self.RETROARCH_SPECIAL_CONTROLS:
                retro_key = self.RETROARCH_SPECIAL_CONTROLS[control_name]
            if not retro_key:
                continue
            config_key = f"input_player{player_idx}_{retro_key}"
            mapping[config_key] = str(payload.get("pin"))
        return mapping

    @staticmethod
    def _retroarch_mapping_for_device(
        mapping: Dict[str, Any],
        device: Optional[Mapping[str, Any]],
    ) -> Dict[str, Any]:
        """Write this-boot RA slot after a physical controller identity match."""

        device = device or {}
        physical_id = device.get("physical_device_id")
        if (
            device.get("identity_contract") != "controller_identity.v1"
            or not isinstance(physical_id, str)
            or ConsoleWizardManager.CONTROLLER_PHYSICAL_ID_RE.fullmatch(physical_id)
            is None
        ):
            raise ValueError(
                "RetroArch compiles from the persisted physical controller identity; "
                "the live XInput slot is only a boot-time lookup."
            )
        slot = device.get("joystick_index")
        if type(slot) is not int or slot < 0:
            raise ValueError(
                "RetroArch is missing a this-boot XInput slot after physical match."
            )
        # Slot is a this-boot lookup only. It is never compiled as identity.
        return dict(mapping)

    @staticmethod
    def _dolphin_mapping_for_device(
        mapping: Dict[str, Any],
        device: Optional[Mapping[str, Any]],
    ) -> Dict[str, Any]:
        """Write this-boot Dolphin slot after a physical controller identity match."""

        device = device or {}
        physical_id = device.get("physical_device_id")
        if (
            device.get("identity_contract") != "controller_identity.v1"
            or not isinstance(physical_id, str)
            or ConsoleWizardManager.CONTROLLER_PHYSICAL_ID_RE.fullmatch(physical_id)
            is None
        ):
            raise ValueError(
                "Dolphin compiles from the persisted physical controller identity; "
                "the live XInput slot is only a boot-time lookup."
            )
        slot = device.get("joystick_index")
        if (
            type(slot) is not int
            or slot < 0
            or str(device.get("interface") or "").strip().casefold() != "xinput"
            or device.get("xinput") is not True
            or device.get("connected") is not True
            or device.get("source") != "live_device_scan"
        ):
            raise ValueError(
                "Dolphin is missing a this-boot XInput slot after physical match."
            )
        # Slot is a this-boot lookup only. It is never compiled as identity.
        return dict(mapping)

    def _dolphin_mapping(
        self, controls: Dict[str, Any], *, profile: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Build Dolphin GCPadNew.ini key intent from Chuck controls."""

        profile = profile or {}
        button_mapping = self._profile_mapping(
            profile,
            "button_mapping",
            self.DOLPHIN_BUTTON_MAPPING,
        )
        special_controls = self._profile_mapping(
            profile,
            "special_controls",
            self.DOLPHIN_SPECIAL_CONTROLS,
        )
        analog_mapping = self._profile_mapping(
            profile,
            "analog_mapping",
            self.DOLPHIN_ANALOG_MAPPING,
        )
        # This legacy Chuck-derived projection has one explicitly selected
        # external device. P1/P2 certification belongs only to the receipt-backed
        # preference-v3 setup compiler, never profile supported_players metadata.

        mapping: Dict[str, Any] = {}
        for logical, payload in controls.items():
            parsed = self._parse_logical(logical)
            if not parsed:
                continue
            player_idx, control_name = parsed

            if int(player_idx) != 1:
                continue

            mapped_key = (
                button_mapping.get(control_name)
                or special_controls.get(control_name)
                or analog_mapping.get(control_name)
            )
            if not mapped_key:
                continue

            native_value = self.DOLPHIN_XINPUT_VALUES.get(control_name)
            if not native_value:
                continue

            mapping[f"GCPad{player_idx}/{mapped_key}"] = native_value

            main_stick = self.DOLPHIN_MAIN_STICK_FROM_DPAD.get(control_name)
            if main_stick:
                main_stick_key, main_stick_value = main_stick
                mapping[f"GCPad{player_idx}/{main_stick_key}"] = main_stick_value

        return mapping

    def _ppsspp_mapping(
        self, controls: Dict[str, Any], *, profile: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Build PPSSPP controls.ini intent using PPSSPP-native input ids."""

        profile = profile or {}
        button_mapping = self._profile_mapping(
            profile,
            "button_mapping",
            {},
        )
        special_controls = self._profile_mapping(
            profile,
            "special_controls",
            {},
        )
        supported_players = min(self._profile_supported_players(profile, default=1), 1)

        mapping: Dict[str, Any] = {}
        for logical, payload in controls.items():
            parsed = self._parse_logical(logical)
            if not parsed:
                continue
            player_idx, control_name = parsed

            if int(player_idx) > supported_players:
                continue

            mapped_key = button_mapping.get(control_name) or special_controls.get(control_name)
            if not mapped_key:
                continue

            native_value = self.PPSSPP_CONTROL_VALUES.get(mapped_key)
            if not native_value:
                continue

            mapping[f"ControlMapping/{mapped_key}"] = native_value

        if mapping:
            mapping["ControlMapping/Pause"] = self.PPSSPP_PAUSE_KEYBOARD_ONLY
        return mapping

    @staticmethod
    def _pcsx2_keyboard_mapping(controls: Dict[str, Any]) -> Dict[str, Any]:
        """Build the PCSX2 V1 Keyboard INI Pad1 intent.

        PCSX2 V1 does not consume Chuck pin values. Chuck/canonical controls
        only prove that the expected logical player-one controls exist before
        the dedicated keyboard convention is considered apply-ready.
        """

        required_logical_controls = {
            "p1.up",
            "p1.down",
            "p1.left",
            "p1.right",
            "p1.button1",
            "p1.button2",
            "p1.button3",
            "p1.button4",
            "p1.start",
            "p1.coin",
        }
        if not required_logical_controls <= set(controls):
            return {}

        mapping: Dict[str, Any] = {
            f"InputSources/{key}": value
            for key, value in pcsx2_controller_config.PCSX2_INPUT_SOURCE_UPDATES.items()
        }
        mapping.update(
            {
                f"Pad1/{key}": value
                for key, value in pcsx2_controller_config.PCSX2_PAD1_KEYBOARD_BINDINGS.items()
            }
        )
        return mapping

    @staticmethod
    def _profile_mapping(
        profile: Dict[str, Any],
        key: str,
        fallback: Dict[str, str],
    ) -> Dict[str, str]:
        merged = dict(fallback)
        value = profile.get(key)
        if isinstance(value, dict):
            merged.update(value)
        return merged

    @staticmethod
    def _profile_supported_players(profile: Dict[str, Any], *, default: int) -> int:
        try:
            return int(profile.get("supported_players", default))
        except (TypeError, ValueError):
            return default

    def _cemu_mapping(
        self, controls: Dict[str, Any], *, profile: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Build Cemu controller profile XML intent from Chuck controls."""

        profile = profile or {}
        button_mapping = self._profile_mapping(
            profile,
            "button_mapping",
            self.CEMU_BUTTON_MAPPING,
        )
        special_controls = self._profile_mapping(
            profile,
            "special_controls",
            self.CEMU_SPECIAL_CONTROLS,
        )
        supported_players = self._profile_supported_players(profile, default=4)

        snapshot: Dict[str, Any] = {
            "cemu_preview": {
                "schema": "wizard_snapshot_mapping",
                "mapping_source": "config/mappings/controls.json",
                "emulator_shape": "cemu_controller_profiles",
                "live_config_syntax": "cemu_controller_profile_xml",
                "live_write_authority": "cemu",
            }
        }

        for logical, payload in controls.items():
            parsed = self._parse_logical(logical)
            if not parsed:
                continue
            player_idx, control_name = parsed
            player_number = int(player_idx)
            if player_number > supported_players:
                continue

            cemu_key = button_mapping.get(control_name) or special_controls.get(control_name)
            if not cemu_key:
                continue

            controller_key = f"controller{player_number - 1}"
            controller = snapshot.setdefault(
                controller_key,
                {
                    "player": f"p{player_number}",
                    "profile": controller_key,
                    "mapping_kind": "cemu_controller_profile_live_intent",
                    "controls": {},
                },
            )
            controller["controls"][cemu_key] = str(payload.get("pin"))

        return snapshot

    def _rpcs3_mapping(
        self, controls: Dict[str, Any], *, profile: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Build RPCS3 YAML pad intent from Chuck controls."""

        profile = profile or {}
        button_mapping = self._profile_mapping(
            profile,
            "button_mapping",
            self.RPCS3_BUTTON_MAPPING,
        )
        special_controls = self._profile_mapping(
            profile,
            "special_controls",
            self.RPCS3_SPECIAL_CONTROLS,
        )
        supported_players = self._profile_supported_players(profile, default=2)

        snapshot: Dict[str, Any] = {
            "rpcs3_preview": {
                "schema": "wizard_snapshot_mapping",
                "mapping_source": "config/mappings/controls.json",
                "emulator_shape": "rpcs3_pad_profile_preview",
                "live_config_syntax": "rpcs3_yaml",
                "live_write_authority": "rpcs3",
            }
        }

        for logical, payload in controls.items():
            parsed = self._parse_logical(logical)
            if not parsed:
                continue
            player_idx, control_name = parsed
            player_number = int(player_idx)
            if player_number > supported_players:
                continue

            rpcs3_key = button_mapping.get(control_name) or special_controls.get(control_name)
            if not rpcs3_key:
                continue

            pad_key = f"pad{player_number - 1}"
            pad = snapshot.setdefault(
                pad_key,
                {
                    "player": f"p{player_number}",
                    "profile": pad_key,
                    "mapping_kind": "rpcs3_pad_profile_live_intent",
                    "controls": {},
                },
            )
            pad["controls"][rpcs3_key] = str(payload.get("pin"))

        return snapshot

    def _redream_mapping(
        self, controls: Dict[str, Any], *, profile: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Build Redream CFG intent from Chuck controls."""

        profile = profile or {}
        button_mapping = self._profile_mapping(
            profile,
            "button_mapping",
            self.REDREAM_BUTTON_MAPPING,
        )
        special_controls = self._profile_mapping(
            profile,
            "special_controls",
            self.REDREAM_SPECIAL_CONTROLS,
        )
        analog_mapping = self._profile_mapping(
            profile,
            "analog_mapping",
            self.REDREAM_ANALOG_MAPPING,
        )
        supported_players = self._profile_supported_players(profile, default=4)

        snapshot: Dict[str, Any] = {
            "redream_preview": {
                "schema": "wizard_snapshot_mapping",
                "mapping_source": "config/mappings/controls.json",
                "emulator_shape": "redream_ports_and_profiles",
                "live_config_syntax": "redream_cfg",
                "live_write_authority": "redream",
            }
        }

        for logical, payload in controls.items():
            parsed = self._parse_logical(logical)
            if not parsed:
                continue
            player_idx, control_name = parsed
            player_number = int(player_idx)
            if player_number > supported_players:
                continue

            redream_key = (
                button_mapping.get(control_name)
                or special_controls.get(control_name)
                or analog_mapping.get(control_name)
            )
            if not redream_key:
                continue

            port_index = player_number - 1
            profile_key = f"profile{port_index}"
            snapshot[f"input{port_index}"] = profile_key
            snapshot.setdefault(profile_key, {})[redream_key] = str(payload.get("pin"))

        return snapshot

    def _mame_mapping(self, controls: Dict[str, Any]) -> Dict[str, Any]:
        mapping: Dict[str, Dict[str, Any]] = {"input_general": {}}
        for logical, payload in controls.items():
            parsed = self._parse_logical(logical)
            if not parsed:
                continue
            player_idx, control_name = parsed
            key = None
            if control_name.startswith("button"):
                suffix = "".join(ch for ch in control_name if ch.isdigit())
                key = f"P{player_idx}_BUTTON{suffix or ''}"
            elif control_name == "coin":
                key = f"P{player_idx}_COIN"
            elif control_name == "start":
                key = f"P{player_idx}_START"
            elif control_name in {"up", "down", "left", "right"}:
                key = f"P{player_idx}_JOYSTICK_{control_name.upper()}"
            if not key:
                continue
            mapping["input_general"][key] = str(payload.get("pin"))
        return mapping

    def _teknoparrot_mapping(self, controls: Dict[str, Any]) -> Dict[str, Any]:
        """Build TeknoParrot-compatible mapping from arcade panel controls.
        
        Maps panel controls to TeknoParrot input binding format.
        Uses the canonical schema from teknoparrot_config_generator.
        """
        # TeknoParrot uses a different format - we map to TP's XML element names
        # Example: p1.button1 -> InputButton1, p1.start -> InputStart
        TP_CONTROL_MAP = {
            "button1": "InputButton1",
            "button2": "InputButton2",
            "button3": "InputButton3",
            "button4": "InputButton4",
            "button5": "InputButton5",
            "button6": "InputButton6",
            "button7": "InputButton7",
            "button8": "InputButton8",
            "start": "InputStart",
            "coin": "InputCoin",
            "up": "InputUp",
            "down": "InputDown",
            "left": "InputLeft",
            "right": "InputRight",
        }
        
        mapping: Dict[str, Any] = {"category": "generic", "bindings": {}}
        
        for logical, payload in controls.items():
            parsed = self._parse_logical(logical)
            if not parsed:
                continue
            player_idx, control_name = parsed
            
            # Only support player 1 for now (TeknoParrot is typically single-player focus)
            if int(player_idx) > 1:
                continue
            
            tp_key = TP_CONTROL_MAP.get(control_name)
            if not tp_key:
                continue
            
            pin = payload.get("pin")
            if pin is not None:
                # TeknoParrot uses DirectInput format for bindings
                mapping["bindings"][tp_key] = {
                    "type": payload.get("type", "button"),
                    "pin": pin,
                    "raw_value": f"DirectInput/0/Button {pin}",
                }
        
        return mapping

    def _default_mapping(self, controls: Dict[str, Any]) -> Dict[str, Any]:
        players: Dict[str, Dict[str, Any]] = {}
        for logical, payload in controls.items():
            parsed = self._parse_logical(logical, preserve_player_key=True)
            if not parsed:
                continue
            player_key, control_name = parsed
            players.setdefault(player_key, {})[control_name] = {
                "pin": payload.get("pin"),
                "type": payload.get("type"),
                "label": payload.get("label"),
            }
        return {"players": players}

    def _parse_logical(
        self, logical: str, preserve_player_key: bool = False
    ) -> Optional[Tuple[str, str]]:
        if "." not in logical:
            return None
        player, control = logical.split(".", 1)
        if preserve_player_key:
            return player, control
        if not player.startswith("p"):
            return None
        try:
            idx = int(player[1:])
            return str(idx), control
        except ValueError:
            return None

    def _relative_or_none(self, path: Optional[Path]) -> Optional[str]:
        if not path:
            return None
        try:
            return path.relative_to(self.drive_root).as_posix()
        except ValueError:
            return path.as_posix()

    def _append_log(
        self,
        *,
        action: str,
        emulators: List[str],
        backup_paths: Optional[List[str]] = None,
        target_files: Optional[List[str]] = None,
        device_id: Optional[str] = None,
    ) -> None:
        entry = {
            "panel": "console_wizard",
            "action": action,
            "emulators": emulators,
            "backup_path": backup_paths if backup_paths else None,
            "target_files": target_files if target_files else None,
            "device_id": device_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        log_path = self.drive_root / self.LOG_RELATIVE
        log_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(log_path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError as exc:
            logger.error("Failed to append console wizard log entry: %s", exc)

    def _controls_signature(self) -> str:
        controls_blob = self.mapping_service.load_current()
        canonical = json.dumps(controls_blob, sort_keys=True).encode("utf-8")
        return hashlib.sha256(canonical).hexdigest()

    def get_config_contents(self, emulator: str, *, max_bytes: int = 200_000) -> Dict[str, Any]:
        """Return current/default config file contents for an emulator (read-only helper)."""
        current_path = self._current_config_path(emulator)
        default_path = self._default_config_path(emulator)

        # Ensure paths are sanctioned before reading
        self._ensure_sanctioned(current_path)
        self._ensure_sanctioned(default_path)

        def _read_safe(path: Path) -> Tuple[str, bool]:
            if not path.exists():
                return "", False
            data = path.read_bytes()
            truncated = False
            if len(data) > max_bytes:
                data = data[:max_bytes]
                truncated = True
            return data.decode("utf-8", errors="replace"), truncated

        current_text, current_truncated = _read_safe(current_path)
        default_text, default_truncated = _read_safe(default_path)

        return {
            "emulator": emulator,
            "current_file": self._relative_or_none(current_path),
            "defaults_file": self._relative_or_none(default_path),
            "current_text": current_text,
            "defaults_text": default_text,
            "current_truncated": current_truncated,
            "defaults_truncated": default_truncated,
        }

    def _load_signature(self) -> Optional[str]:
        signature_path = self.drive_root / self.SIGNATURE_PATH
        if not signature_path.exists():
            return None
        try:
            payload = json.loads(signature_path.read_text(encoding="utf-8"))
            return payload.get("hash")
        except (json.JSONDecodeError, OSError):
            return None

    def _store_signature(self, signature: str) -> None:
        signature_path = self.drive_root / self.SIGNATURE_PATH
        signature_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"hash": signature, "updated_at": datetime.now(timezone.utc).isoformat()}
        signature_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    @staticmethod
    def _is_full_controls_render(
        emulator_filter: Optional[Iterable[str]],
        controls_override: Optional[Dict[str, Any]],
    ) -> bool:
        # WIZ-7: only a full render from current controls.json can clear Chuck staleness.
        return emulator_filter is None and controls_override is None


def _load_chuck_mapping(controls_json_path: Path) -> dict:
    """
    Loads Controller Chuck's canonical cabinet mapping from controls.json.
    Returns an empty dict if the file does not exist or is malformed.
    Chuck's mapping is the physical truth - Wizard maps strictly to this.
    """
    if not controls_json_path.exists():
        logger.warning(
            f"Wizard: controls.json not found at {controls_json_path}. "
            f"Run Controller Chuck first."
        )
        return {}

    try:
        return json.loads(controls_json_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        logger.error(f"Wizard: Failed to read controls.json - {e}")
        return {}


def generate_handheld_profile(
    gamepad_id: str,
    gamepad_label: str,
    controls_json_path: Path,
) -> dict:
    """
    Generates a handheld gamepad mapping profile anchored strictly to
    Chuck's cabinet definition in controls.json.

    The profile maps each handheld button to the logical cabinet address
    Chuck has defined - never to arbitrary defaults.

    Args:
        gamepad_id: The browser Gamepad API ID string for the handheld
        gamepad_label: Human-readable label (e.g. '8BitDo Pro 2')
        controls_json_path: Absolute path to Chuck's controls.json

    Returns:
        A profile dict ready for RetroArch or Dolphin config generation.
        Returns an empty dict if Chuck mapping is missing.
    """
    chuck_mapping = _load_chuck_mapping(controls_json_path)

    if not chuck_mapping:
        logger.warning(
            "Wizard: Cannot generate handheld profile - "
            "Chuck mapping is empty. Run Controller Chuck first."
        )
        return {}

    profile = {
        "gamepad_id": gamepad_id,
        "gamepad_label": gamepad_label,
        "source": "chuck_anchor",
        "mapping": {},
    }

    for player_key, player_data in chuck_mapping.items():
        if not isinstance(player_data, dict):
            continue

        buttons = player_data.get("buttons", {})
        directions = player_data.get("directions", {})

        player_profile = {}

        for button_name, cabinet_address in buttons.items():
            player_profile[button_name] = {
                "cabinet_address": cabinet_address,
                "handheld_input": None,
            }

        for dir_name, cabinet_address in directions.items():
            player_profile[dir_name] = {
                "cabinet_address": cabinet_address,
                "handheld_input": None,
            }

        profile["mapping"][player_key] = player_profile

    logger.info(
        f"Wizard: Generated handheld profile for '{gamepad_label}' "
        f"anchored to {len(profile['mapping'])} player(s) from Chuck."
    )

    return profile


MULTIPLAYER_EMULATOR_TARGETS = [
    "retroarch",
    "dolphin",
]


async def apply_profile_to_all_emulators(
    profile: dict,
    emulator_configs: dict,
    safety_pipeline_url: str = "http://127.0.0.1:8000/api/local/hardware/apply-config",
) -> dict:
    """
    Copy-to-All deployment: applies a mapped handheld profile to all
    supported multi-player emulators via the Safety Pipeline.

    Every write goes through POST /api/local/hardware/apply-config
    to ensure Backup -> Write -> Log is enforced for every config file.

    Args:
        profile: The handheld profile dict from generate_handheld_profile()
        emulator_configs: Dict mapping emulator type to their config file paths
                          e.g. {"retroarch": "Emulators/RetroArch/retroarch.cfg",
                                "dolphin": "Emulators/Dolphin/User/Config/GCPadNew.ini"}
        safety_pipeline_url: URL of the Safety Pipeline endpoint

    Returns:
        A results dict reporting success/failure per emulator.
    """
    if not profile or not profile.get("mapping"):
        logger.warning(
            "Wizard: apply_profile_to_all_emulators called with empty profile. "
            "Aborting."
        )
        return {"success": False, "reason": "Empty profile - run Chuck first."}

    results = {}

    async with httpx.AsyncClient(timeout=30.0) as client:
        for emulator_type in MULTIPLAYER_EMULATOR_TARGETS:
            config_path = emulator_configs.get(emulator_type)

            if not config_path:
                logger.warning(
                    f"Wizard: No config path provided for {emulator_type} - skipping."
                )
                results[emulator_type] = {
                    "success": False,
                    "reason": "No config path provided.",
                }
                continue

            config_content = _build_emulator_config(emulator_type, profile)

            if not config_content:
                logger.warning(
                    f"Wizard: Could not generate config content for {emulator_type} - skipping."
                )
                results[emulator_type] = {
                    "success": False,
                    "reason": "Config generation failed.",
                }
                continue

            try:
                response = await client.post(
                    safety_pipeline_url,
                    json={
                        "target_path": config_path,
                        "content": config_content,
                    },
                )
                response.raise_for_status()
                results[emulator_type] = {
                    "success": True,
                    "detail": response.json(),
                }
                logger.info(
                    f"Wizard: {emulator_type} config applied via Safety Pipeline."
                )

            except httpx.HTTPError as e:
                logger.error(
                    f"Wizard: Safety Pipeline rejected {emulator_type} config - {e}"
                )
                results[emulator_type] = {
                    "success": False,
                    "reason": str(e),
                }

    return {"success": True, "results": results}


def _build_emulator_config(emulator_type: str, profile: dict) -> str:
    """
    Generates the config file content string for a given emulator type
    from the handheld profile. Returns empty string if unsupported.
    """
    mapping = profile.get("mapping", {})
    gamepad_label = profile.get("gamepad_label", "Unknown Controller")

    if emulator_type == "retroarch":
        lines = [f"# Generated by Console Wizard - {gamepad_label}"]
        for player_key, controls in mapping.items():
            player_num = player_key.replace("p", "")
            for control_name, control_data in controls.items():
                handheld_input = control_data.get("handheld_input")
                if handheld_input is not None:
                    lines.append(
                        f'input_player{player_num}_{control_name} = "{handheld_input}"'
                    )
        return "\n".join(lines)

    if emulator_type == "dolphin":
        lines = [f"# Generated by Console Wizard - {gamepad_label}"]
        lines.append("[GCPad]")
        for player_key, controls in mapping.items():
            player_num = player_key.replace("p", "")
            for control_name, control_data in controls.items():
                handheld_input = control_data.get("handheld_input")
                if handheld_input is not None:
                    lines.append(
                        f"GCPad{player_num}/{control_name} = `{handheld_input}`"
                    )
        return "\n".join(lines)

    return ""
