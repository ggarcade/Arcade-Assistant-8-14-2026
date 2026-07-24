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

import hashlib
import httpx
import json
import logging
import os
import re
import shutil
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from fastapi import HTTPException

from backend.constants.drive_root import get_project_root, resolve_runtime_path

from . import audit_log, controller_cascade, pcsx2_controller_config
from .backup import create_backup, restore_from_backup
from .canonical_to_cemu_profile_preview import render_canonical_to_cemu_profile_preview
from .canonical_gamepad_mapping import normalize_to_canonical_gamepad_mapping
from .cemu_controller_config_apply import (
    REQUIRED_CONFIRMATION_PHRASE as CEMU_APPLY_CONFIRMATION_PHRASE,
    apply_cemu_controller_profile,
)
from .cemu_controller_config_backup import backup_cemu_controller_config
from .cemu_controller_config_preview import preview_cemu_controller_config
from .cemu_controller_config_restore import (
    REQUIRED_RESTORE_CONFIRMATION_PHRASE as CEMU_RESTORE_CONFIRMATION_PHRASE,
    restore_cemu_controller_profile,
)
from .console_wizard_domains import (
    STATUS_DEFERRED,
    STATUS_EXCLUDED,
    STATUS_LIVE,
    STATUS_PREVIEW_ONLY,
    STATUS_SNAPSHOT_ONLY,
    STATUS_UNSUPPORTED_DEAD,
    build_console_wizard_domain_inventory,
    domain_record_by_id,
    is_live_write_enabled,
    is_snapshot_enabled,
    renderer_metadata_for,
)
from .diffs import compute_diff, has_changes
from .emulator_discovery import EmulatorDiscoveryService, EmulatorInfo
from . import gamepad_preferences as gamepad_prefs
from .gamepad_detector import get_profile_details
from .mapping_dictionary import MappingDictionaryService
from .policies import is_allowed_file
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

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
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
                    if validation.get("status") != "pass" or not self._sidecar_config_matches(info.type, real_path):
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
        """Build the appliance-stable batch plan without writing emulator configs."""

        device_result = self._select_auto_configure_device(
            device_id=device_id,
            user_profile_id=user_profile_id,
            devices=devices,
        )
        if device_result.get("status") != "selected":
            return self._auto_configure_response(
                status=str(device_result.get("status") or "no_devices"),
                dry_run=True,
                device=device_result.get("device"),
                results={},
                plan_fingerprint=None,
                message=str(device_result.get("message") or "No input device detected."),
                mapping_source=self._chuck_mapping_source_metadata(),
            )

        controls, mapping_source = self._auto_configure_control_source(
            controls_override=controls_override,
            user_profile_id=user_profile_id,
            device=device_result.get("device"),
        )
        results = self._build_auto_configure_plan_results(
            controls,
            device=device_result.get("device"),
            user_profile_id=user_profile_id,
        )
        fingerprint = self._auto_configure_plan_fingerprint(
            results=results,
            device=device_result.get("device"),
            controls=controls,
            mapping_source=mapping_source,
        )
        return self._auto_configure_response(
            status="preview_ready",
            dry_run=True,
            device=device_result.get("device"),
            results=results,
            plan_fingerprint=fingerprint,
            message="Preview ready. Apply will write only ready lanes.",
            mapping_source=mapping_source,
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
        """Apply only the ready lanes from a freshly verified batch plan."""

        if not plan_fingerprint:
            raise HTTPException(
                status_code=409,
                detail="plan_fingerprint is required. Run preview before apply.",
            )

        preview = self.preview_auto_configure_all(
            device_id=device_id,
            user_profile_id=user_profile_id,
            devices=devices,
            controls_override=controls_override,
        )
        if preview.get("status") != "preview_ready":
            return {
                **preview,
                "dry_run": False,
                "status": preview.get("status") or "blocked",
                "message": preview.get("message") or "Apply blocked before write.",
            }

        current_fingerprint = str(preview.get("plan_fingerprint") or "")
        if current_fingerprint != plan_fingerprint:
            raise HTTPException(
                status_code=409,
                detail={
                    "error": "stale_plan",
                    "message": "Auto-configure plan changed. Preview again before applying.",
                    "current_plan_fingerprint": current_fingerprint,
                },
            )

        controls, mapping_source = self._auto_configure_control_source(
            controls_override=controls_override,
            user_profile_id=user_profile_id,
            device=preview.get("device") if isinstance(preview.get("device"), dict) else None,
        )
        applied_emulators: List[str] = []
        backup_paths: List[str] = []
        target_files: List[str] = []
        applied_results: Dict[str, Dict[str, Any]] = {}
        try:
            transaction_snapshot = self._snapshot_auto_configure_targets(preview.get("results") or {})
        except Exception as exc:
            return self._auto_configure_response(
                status="transaction_prepare_failed",
                dry_run=False,
                device=preview.get("device"),
                results=preview.get("results") or {},
                plan_fingerprint=current_fingerprint,
                message=f"Auto Configure All stopped before writing because its rollback snapshot failed: {exc}",
                mapping_source=mapping_source,
            )

        batch_failure: Optional[str] = None

        for emulator_id, entry in (preview.get("results") or {}).items():
            if entry.get("status") != "ready":
                applied_results[emulator_id] = dict(entry)
                continue

            mapping = self._build_mapping_for_emulator(emulator_id, controls)
            if emulator_id == "retroarch":
                mapping = self._retroarch_mapping_for_device(mapping, preview.get("device"))
            result = self._apply_auto_configure_ready_entry(entry, mapping)
            applied_results[emulator_id] = result
            if result.get("status") == "applied":
                applied_emulators.append(emulator_id)
                if result.get("backup_paths"):
                    backup_paths.extend(str(path) for path in result["backup_paths"])
                elif result.get("backup_path"):
                    backup_paths.append(str(result["backup_path"]))
                if result.get("managed_files"):
                    target_files.extend(str(path) for path in result["managed_files"])
                elif result.get("target_file"):
                    target_files.append(str(result["target_file"]))
            elif result.get("status") != "unchanged":
                batch_failure = emulator_id
                break

        if batch_failure:
            rollback = self._restore_auto_configure_snapshot(transaction_snapshot)
            for emulator_id, entry in (preview.get("results") or {}).items():
                if emulator_id not in applied_results:
                    applied_results[emulator_id] = {
                        **entry,
                        "status": "skipped_batch_failure",
                        "reason": f"Skipped because {batch_failure} failed and the batch was rolled back.",
                    }
                elif applied_results[emulator_id].get("status") == "applied":
                    applied_results[emulator_id] = {
                        **applied_results[emulator_id],
                        "status": "rolled_back",
                        "reason": f"Rolled back because {batch_failure} failed later in the batch.",
                    }
            return self._auto_configure_response(
                status="rolled_back" if rollback["verified"] else "rollback_failed",
                dry_run=False,
                device=preview.get("device"),
                results=applied_results,
                plan_fingerprint=current_fingerprint,
                message=(
                    f"Auto Configure All stopped at {batch_failure}; all earlier file changes were restored."
                    if rollback["verified"]
                    else f"Auto Configure All stopped at {batch_failure}, but rollback verification failed: {rollback['errors']}"
                ),
                mapping_source=mapping_source,
            )

        if applied_emulators:
            try:
                audit_log.append_strict(
                    {
                        "scope": "controller_wizard",
                        "action": "auto_configure_all",
                        "emulators": applied_emulators,
                        "backup_paths": backup_paths,
                        "target_files": target_files,
                        "device_id": str((preview.get("device") or {}).get("device_id") or "") or None,
                        "result": "completed",
                    },
                    drive_root=self.drive_root,
                )
            except Exception as exc:
                rollback = self._restore_auto_configure_snapshot(transaction_snapshot)
                for emulator_id in applied_emulators:
                    applied_results[emulator_id] = {
                        **applied_results[emulator_id],
                        "status": "rolled_back",
                        "reason": "Rolled back because the strict batch audit record could not be written.",
                    }
                return self._auto_configure_response(
                    status="audit_failed_rolled_back" if rollback["verified"] else "audit_failed_rollback_failed",
                    dry_run=False,
                    device=preview.get("device"),
                    results=applied_results,
                    plan_fingerprint=current_fingerprint,
                    message=f"Auto Configure All audit failed; original files restored: {rollback['verified']}. {exc}",
                    mapping_source=mapping_source,
                )

        if applied_emulators:
            self._append_log(
                action="auto_configure_all",
                emulators=applied_emulators,
                backup_paths=backup_paths or None,
                target_files=target_files or None,
                device_id=str((preview.get("device") or {}).get("device_id") or "") or None,
            )

        fingerprint = self._auto_configure_plan_fingerprint(
            results=applied_results,
            device=preview.get("device"),
            controls=controls,
            mapping_source=mapping_source,
        )
        response = self._auto_configure_response(
            status="completed",
            dry_run=False,
            device=preview.get("device"),
            results=applied_results,
            plan_fingerprint=fingerprint,
            message="Apply complete. Only ready lanes were written.",
            mapping_source=mapping_source,
        )
        self._save_auto_configure_last_known_good(
            user_profile_id=user_profile_id,
            response=response,
            mapping_source=mapping_source,
        )
        return response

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
        signature = self._controls_signature()
        previous = self._load_signature()
        changed = signature != previous

        if not changed and not force:
            return {"changed": False, "results": [], "skipped": True}

        results = self.generate_configs(
            emulator_filter, dry_run=dry_run, log_action="sync_from_chuck", device_id=device_id
        )
        return {"changed": True, "results": results, "skipped": False}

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
        """Select the input device used to label and audit the batch plan."""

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
    ) -> Dict[str, Any]:
        emulator_id = str(domain.get("id") or "").lower()
        display_name = str(domain.get("display_name") or domain.get("name") or emulator_id)
        classification = str(domain.get("classification") or "")
        capability = domain.get("capability") or {}
        lane_status = str(capability.get("lane_status") or domain.get("lane_status") or "")
        config_format = str(domain.get("config_format") or "ini").lower()
        mapping = self._build_mapping_for_emulator(emulator_id, controls)
        if emulator_id == "retroarch":
            try:
                mapping = self._retroarch_mapping_for_device(mapping, device)
            except ValueError as exc:
                mapping = {}
                device_error = str(exc)
            else:
                device_error = None
        else:
            device_error = None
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
                validation = pcsx2_controller_config.validate_pcsx2_keyboard_file(
                    Path(str(resolution["target_path"]))
                )
                return {
                    **base,
                    "status": "blocked",
                    "service_status": service_status,
                    "validation": self._pcsx2_auto_configure_validation(validation),
                    "reason": "PCSX2.ini must pass dedicated Keyboard/SDL INI validation before batch apply.",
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
        if emulator_id == "pcsx2":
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
            return {
                **base,
                "status": "ready",
                "operation": "update" if service_has_changes else "verify",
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
                    "Ready for guarded PCSX2 Keyboard/SDL INI apply via dedicated service."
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
        ) and self._sidecar_config_matches(emulator_id, live_path)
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
                "adapter": "duckstation_settings_ini_keyboard_pad1",
            },
        }

        if not target_path.exists():
            return {
                **base,
                "status": "missing",
                "reason": "DuckStation settings.ini is missing; Wizard will not create native emulator settings from scratch.",
            }

        section_failures = self._duckstation_section_failures(target_path)
        if section_failures:
            return {
                **base,
                "status": "blocked",
                "validation": {
                    "status": "failed",
                    "strategy": "duckstation_settings_ini_readback",
                    "verified": [],
                    "failed": section_failures,
                },
                "reason": "DuckStation settings.ini must have exactly one [InputSources] and one [Pad1] section before batch apply.",
            }

        unchanged = self._duckstation_config_matches(target_path)
        return {
            **base,
            "status": "unchanged" if unchanged else "ready",
            "operation": "verify" if unchanged else "update",
            "has_changes": not unchanged,
            "reason": (
                "DuckStation settings.ini already matches the WIZ-4 native Keyboard Pad1 contract."
                if unchanged
                else "Ready for guarded DuckStation settings.ini Keyboard Pad1 apply via dedicated adapter."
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
            return self._apply_auto_configure_pcsx2_entry(entry)
        if emulator_id == "cemu":
            return self._apply_auto_configure_cemu_entry(entry, mapping)
        if emulator_id == "duckstation":
            return self._apply_auto_configure_duckstation_entry(entry)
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
    ) -> Dict[str, Any]:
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
            apply_result.get("validation") if isinstance(apply_result.get("validation"), dict) else None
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
            "reason": self._pcsx2_auto_configure_apply_reason(apply_result, service_status),
        }

    @staticmethod
    def _pcsx2_auto_configure_validation(
        validation: Optional[Mapping[str, Any]],
    ) -> Dict[str, Any]:
        if not isinstance(validation, dict):
            return {"status": "not_run"}
        status = "pass" if validation.get("status") == "passed" else validation.get("status")
        return {
            "status": status or "not_run",
            "strategy": validation.get("strategy") or "pcsx2_keyboard_ini_readback",
            "file_sha256": validation.get("file_sha256"),
            "verified": list(validation.get("verified") or []),
            "failed": list(validation.get("failed") or []),
        }

    @staticmethod
    def _pcsx2_auto_configure_apply_reason(
        apply_result: Dict[str, Any],
        service_status: str,
    ) -> str:
        if service_status == "applied":
            return "Applied through dedicated PCSX2 Keyboard/SDL INI service."
        if service_status == "no_changes":
            return "PCSX2 Keyboard/SDL INI already matched; dedicated service verified the file and created a rollback backup."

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

    def _sidecar_config_matches(self, emulator_id: str, target_path: Path) -> bool:
        if emulator_id == "dolphin":
            return self._dolphin_core_config_matches(target_path.parent / "Dolphin.ini")
        return True

    def _dolphin_core_config_matches(self, dolphin_ini_path: Path) -> bool:
        if not dolphin_ini_path.exists():
            return False
        actual = self._read_ini_section_values(dolphin_ini_path, sections=("Core",))
        expected = {
            f"Core/{key}": value
            for key, value in self.DOLPHIN_CORE_PORT_SETTINGS.items()
        }
        return all(actual.get(key) == value for key, value in expected.items())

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
        if normalized_emulator == "dolphin" and self._stale_dolphin_flat_keys(config_path):
            return False
        if normalized_emulator == "dolphin" and self._duplicate_ini_section_count(config_path, "GCPad1") > 1:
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
        elif normalized_emulator == "dolphin":
            stale_keys = self._stale_dolphin_flat_keys(config_path)
            if self._duplicate_ini_section_count(config_path, "GCPad1") > 1:
                failed.append(
                    {
                        "key": "duplicate_sections",
                        "expected": "single GCPad1 section",
                        "actual": "multiple GCPad1 sections",
                    }
                )
            dolphin_ini_path = config_path.parent / "Dolphin.ini"
            if not self._dolphin_core_config_matches(dolphin_ini_path):
                actual_core = self._read_ini_section_values(
                    dolphin_ini_path,
                    sections=("Core",),
                )
                for key, value in self.DOLPHIN_CORE_PORT_SETTINGS.items():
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
        """Render a flat RetroArch update while retaining unrelated settings."""

        flat = controller_cascade._flatten_mapping(mapping)
        if not flat:
            raise ValueError("RetroArch mapping is empty.")
        raw = config_path.read_bytes() if config_path.exists() else b""
        has_bom = raw.startswith(b"\xef\xbb\xbf")
        text = raw.decode("utf-8-sig", errors="replace")
        newline = "\r\n" if "\r\n" in text else "\n"
        lines = [
            line
            for line in text.splitlines()
            if not self._is_stale_retroarch_nested_key(
                self._ini_line_key(line.strip()) or ""
            )
        ]

        for key, value in flat.items():
            escaped = str(value).replace('"', '\\"')
            replacement = f'{key} = "{escaped}"'
            for index, line in enumerate(lines):
                existing_key = self._ini_line_key(line.strip())
                if existing_key == key:
                    lines[index] = replacement
                    break
            else:
                lines.append(replacement)

        payload = (newline.join(lines) + (newline if lines else "")).encode("utf-8")
        if has_bom:
            payload = b"\xef\xbb\xbf" + payload
        return payload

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
            section_updates.setdefault(section, {})[setting] = str(raw_value)

        if "GCPad1" not in section_updates:
            raise ValueError("Dolphin mapping does not contain a GCPad1 section.")

        gcpad1 = section_updates.setdefault("GCPad1", {})
        gcpad1.setdefault("Device", "XInput/0/Gamepad")
        gcpad1.setdefault("Main Stick/Modifier/Range", "50.0")
        gcpad1.setdefault("C-Stick/Modifier/Range", "50.0")

        self._write_ini_section_updates(
            config_path,
            section_updates,
            drive_root=drive_root,
            backup_on_write=backup_on_write,
            stale_key_predicate=self._is_stale_dolphin_flat_key,
        )
        self._write_ini_section_updates(
            config_path.parent / "Dolphin.ini",
            {"Core": dict(self.DOLPHIN_CORE_PORT_SETTINGS)},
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
        """Bind the generated controls to the physical XInput slot LaunchBox uses."""

        device = device or {}
        raw_index = device.get("joystick_index")
        if raw_index in (None, ""):
            match = re.search(
                r"JOYSTICK_(\d+)",
                str(device.get("device_id") or ""),
                flags=re.IGNORECASE,
            )
            raw_index = match.group(1) if match else None
        if raw_index in (None, ""):
            raise ValueError(
                "RetroArch apply needs a currently confirmed physical gamepad slot. "
                "Reconnect the controller and run Preview again."
            )
        try:
            joystick_index = int(raw_index)
        except (TypeError, ValueError) as exc:
            raise ValueError("RetroArch gamepad slot is invalid; run controller detection again.") from exc
        if joystick_index < 0:
            raise ValueError("RetroArch gamepad slot must be zero or greater.")
        return {
            **mapping,
            "input_player1_joypad_index": str(joystick_index),
        }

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
        # Dolphin binds a device per pad section. Only GCPad1 has a certified
        # XInput route today; higher player slots stay untouched until their
        # device routing is proven.
        supported_players = min(self._profile_supported_players(profile, default=1), 1)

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
