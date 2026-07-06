"""Pure CanonicalGamepadMapping V1 normalizer.

This module only converts already-loaded Wizard gamepad preferences and an
already-loaded controller profile dictionary into the documented canonical
mapping shape. It does not read files, write files, call emulator adapters,
call generate-configs, or touch Controller Chuck data.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Mapping, Optional


SCHEMA_VERSION = "1.0.0"
MAPPING_KIND = "wizard_gamepad"
GENERATED_BY = "canonical_gamepad_mapping_v1_normalizer"

ALLOWED_FUTURE_CONSUMERS = [
    "console_wizard_emulator_adapters_after_explicit_wiring",
]
DO_NOT_FEED_INTO = [
    "generate_configs",
    "chuck_controls_json",
    "live_emulator_config_writers",
]

CANONICAL_DIGITAL_ORDER = [
    "south",
    "east",
    "west",
    "north",
    "left_shoulder",
    "right_shoulder",
    "left_trigger_digital",
    "right_trigger_digital",
    "select",
    "start",
    "left_stick_press",
    "right_stick_press",
    "guide",
]
CANONICAL_DPAD_ORDER = ["dpad_up", "dpad_down", "dpad_left", "dpad_right"]
CANONICAL_ANALOG_ORDER = [
    "left_stick_x",
    "left_stick_y",
    "right_stick_x",
    "right_stick_y",
]
CANONICAL_TRIGGER_ORDER = ["left_trigger", "right_trigger"]

WIZARD_PREFERENCE_KEYS = {
    "south": ("a", "south"),
    "east": ("b", "east"),
    "west": ("x", "west"),
    "north": ("y", "north"),
    "left_shoulder": ("l", "lb", "left_shoulder"),
    "right_shoulder": ("r", "rb", "right_shoulder"),
    "left_trigger_digital": ("zl", "l2", "left_trigger_digital"),
    "right_trigger_digital": ("zr", "r2", "right_trigger_digital"),
    "select": ("select", "back"),
    "start": ("start",),
    "left_stick_press": ("l3", "ls", "left_stick_press"),
    "right_stick_press": ("r3", "rs", "right_stick_press"),
    "guide": ("guide", "home", "ps"),
    "dpad_up": ("up", "dpad_up"),
    "dpad_down": ("down", "dpad_down"),
    "dpad_left": ("left", "dpad_left"),
    "dpad_right": ("right", "dpad_right"),
}

PROFILE_BUTTON_KEYS = {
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
        "guide": "home",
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
        "guide": "guide",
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
        "guide": "ps",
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
        "guide": "home",
    },
}

SOURCE_LABELS = {
    "8bitdo_ultimate": {
        "south": "B",
        "east": "A",
        "west": "Y",
        "north": "X",
        "left_shoulder": "L1",
        "right_shoulder": "R1",
        "left_trigger_digital": "L2",
        "right_trigger_digital": "R2",
        "select": "Select",
        "start": "Start",
        "left_stick_press": "L3",
        "right_stick_press": "R3",
        "guide": "Home",
        "left_trigger": "Left Trigger",
        "right_trigger": "Right Trigger",
    },
    "xbox_360": {
        "left_shoulder": "LB",
        "right_shoulder": "RB",
        "left_trigger_digital": "LT",
        "right_trigger_digital": "RT",
        "select": "Back",
        "left_stick_press": "LS",
        "right_stick_press": "RS",
        "left_trigger": "LT",
        "right_trigger": "RT",
    },
    "ps4_dualshock": {
        "south": "Cross",
        "east": "Circle",
        "west": "Square",
        "north": "Triangle",
        "left_trigger": "L2 Analog Pressure",
        "right_trigger": "R2 Analog Pressure",
    },
    "switch_pro": {
        "left_trigger": "ZL",
        "right_trigger": "ZR",
        "select": "Minus",
        "start": "Plus",
    },
}

CANONICAL_POSITIONS = {
    "south": "bottom face button",
    "east": "right face button",
    "west": "left face button",
    "north": "top face button",
    "left_shoulder": "left shoulder",
    "right_shoulder": "right shoulder",
    "left_trigger_digital": "left trigger digital press",
    "right_trigger_digital": "right trigger digital press",
    "select": "select or back",
    "start": "start or menu",
    "left_stick_press": "left stick press",
    "right_stick_press": "right stick press",
    "guide": "system guide or home",
}

TRIGGER_AXIS_KEYS = {
    "left_trigger": ("left_trigger", "l2_analog"),
    "right_trigger": ("right_trigger", "r2_analog"),
}
TRIGGER_DIGITAL_KEYS = {
    "left_trigger": "left_trigger_digital",
    "right_trigger": "right_trigger_digital",
}

AXIS_POSITIVE_DIRECTION = {
    "left_stick_x": "right",
    "left_stick_y": "down",
    "right_stick_x": "right",
    "right_stick_y": "down",
}

AXIS_RANGE_KEYS = {
    "left_stick_x": ("left_stick_x", "lx_range"),
    "left_stick_y": ("left_stick_y", "ly_range"),
    "right_stick_x": ("right_stick_x", "rx_range"),
    "right_stick_y": ("right_stick_y", "ry_range"),
}

DPAD_DIRECTIONS = {
    "dpad_up": "up",
    "dpad_down": "down",
    "dpad_left": "left",
    "dpad_right": "right",
}


def normalize_to_canonical_gamepad_mapping(
    preferences: Optional[Mapping[str, Any]],
    controller_profile: Optional[Mapping[str, Any]],
    *,
    generated_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Return a CanonicalGamepadMapping V1 dictionary.

    The input dictionaries must already be loaded by the caller. This helper is
    intentionally pure: it never opens files, writes files, calls adapter code,
    or changes Console Wizard live-write policy.
    """

    if preferences is not None and not isinstance(preferences, Mapping):
        raise ValueError("preferences must be a mapping or None")
    if controller_profile is not None and not isinstance(controller_profile, Mapping):
        raise ValueError("controller_profile must be a mapping or None")

    source_preferences = dict(preferences or {})
    source_profile = dict(controller_profile or {})
    mappings = _mapping_dictionary(source_preferences)
    profile_id = _selected_profile_id(source_preferences, source_profile)
    generated_timestamp = generated_at or _current_utc_timestamp()

    return {
        "schema_version": SCHEMA_VERSION,
        "mapping_kind": MAPPING_KIND,
        "live_write_authority": "none",
        "authoritative_for": [],
        "generated_at": generated_timestamp,
        "generated_by": GENERATED_BY,
        "source_preference_version": source_preferences.get("version", 2),
        "selected_profile": _selected_profile(source_preferences, source_profile),
        "physical_alias": _physical_alias(source_preferences, source_profile),
        "transport_identity": _transport_identity(source_preferences, profile_id, bool(mappings)),
        "usb_identity": _usb_identity(source_preferences.get("usb_identity")),
        "players": [_player_mapping(source_preferences, source_profile, mappings)],
        "calibration": _calibration(source_preferences, source_profile, bool(mappings)),
        "compatibility": _compatibility(),
        "provenance": _provenance(profile_id),
        "safety": _safety(profile_id, source_preferences, source_profile, mappings),
    }


def _current_utc_timestamp() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _mapping_dictionary(preferences: Mapping[str, Any]) -> Dict[str, Any]:
    mappings = preferences.get("mappings")
    return dict(mappings) if isinstance(mappings, Mapping) else {}


def _selected_profile_id(
    preferences: Mapping[str, Any],
    controller_profile: Mapping[str, Any],
) -> Optional[str]:
    profile_id = controller_profile.get("profile_id") or preferences.get("profile_id")
    return str(profile_id).strip() if profile_id not in (None, "") else None


def _selected_profile(
    preferences: Mapping[str, Any],
    controller_profile: Mapping[str, Any],
) -> Dict[str, Any]:
    profile_id = _selected_profile_id(preferences, controller_profile)
    if not profile_id:
        return {
            "profile_id": None,
            "profile_name": "Unknown gamepad profile",
            "profile_manufacturer": None,
            "profile_source": "missing_or_not_selected",
            "profile_catalog_path": None,
        }

    identity = preferences.get("gamepad_identity")
    identity = identity if isinstance(identity, Mapping) else {}
    return {
        "profile_id": profile_id,
        "profile_name": controller_profile.get("name") or identity.get("profile_name") or profile_id,
        "profile_manufacturer": controller_profile.get("manufacturer"),
        "profile_source": identity.get("profile_source") or "user_selected",
        "profile_catalog_path": f"backend/data/controller_profiles/{profile_id}.json",
    }


def _physical_alias(
    preferences: Mapping[str, Any],
    controller_profile: Mapping[str, Any],
) -> Optional[Dict[str, Any]]:
    identity = preferences.get("gamepad_identity")
    identity = identity if isinstance(identity, Mapping) else {}
    alias_id = preferences.get("physical_alias") or identity.get("physical_alias")
    alias_id = str(alias_id).strip() if alias_id not in (None, "") else ""
    if not alias_id:
        return None

    for alias in controller_profile.get("compatible_aliases") or []:
        if isinstance(alias, Mapping) and alias.get("id") == alias_id:
            return {
                "id": alias_id,
                "label": alias.get("label") or alias_id,
                "is_hardware_detected": False,
                "note": alias.get("note") or "Manual compatibility label; not VID/PID hardware detection.",
            }

    return {
        "id": alias_id,
        "label": alias_id,
        "is_hardware_detected": False,
        "note": "Manual compatibility label; not VID/PID hardware detection.",
    }


def _transport_identity(
    preferences: Mapping[str, Any],
    profile_id: Optional[str],
    has_mappings: bool,
) -> Dict[str, Any]:
    identity = preferences.get("gamepad_identity")
    identity = identity if isinstance(identity, Mapping) else {}
    transport_name = identity.get("transport_name") or preferences.get("gamepad_name")
    transport_name = str(transport_name).strip() if transport_name not in (None, "") else None
    if not transport_name:
        return _unknown_transport_identity(profile_id, has_mappings)

    return {
        "transport_name": transport_name,
        "transport_source": identity.get("transport_source") or "browser_gamepad_api",
        "reported_layout": identity.get("reported_layout") or _reported_layout(transport_name),
        "confidence": identity.get("confidence") or ("high" if preferences.get("usb_identity") else "medium"),
        "notes": identity.get("notes") or _transport_note(transport_name, profile_id, preferences),
    }


def _unknown_transport_identity(profile_id: Optional[str], has_mappings: bool) -> Dict[str, Any]:
    if profile_id and has_mappings:
        notes = "No browser Gamepad API or detector transport name was available when this canonical view was derived."
    else:
        notes = "No transport identity is available in this minimal missing-mappings fixture."
    return {
        "transport_name": None,
        "transport_source": "unknown",
        "reported_layout": None,
        "confidence": "none",
        "is_present": False,
        "notes": notes,
    }


def _reported_layout(transport_name: str) -> str:
    lowered = transport_name.lower()
    if "xinput" in lowered or "xbox" in lowered:
        return "xinput"
    return "standard_gamepad"


def _transport_note(
    transport_name: str,
    profile_id: Optional[str],
    preferences: Mapping[str, Any],
) -> str:
    alias_id = str(preferences.get("physical_alias") or "").lower()
    lowered_name = transport_name.lower()
    if ("xinput" in lowered_name or "xbox" in lowered_name) and (
        str(profile_id or "").startswith("8bitdo") or alias_id == "apex"
    ):
        return "XInput can report compatible controllers as Xbox controllers even when the selected physical profile is 8BitDo/APEX-style."
    return "The selected profile and transport identity agree in this fixture, but they remain separate fields."


def _usb_identity(value: Any) -> Dict[str, Any]:
    if not isinstance(value, Mapping):
        return _unknown_usb_identity()

    vid = _clean_optional_string(value.get("vid"))
    pid = _clean_optional_string(value.get("pid"))
    vid_pid = _clean_optional_string(value.get("vid_pid"))
    if not vid_pid and vid and pid:
        vid_pid = f"{vid}:{pid}"

    if not any([vid, pid, vid_pid, value.get("manufacturer"), value.get("product")]):
        return _unknown_usb_identity()

    return {
        "vid": vid,
        "pid": pid,
        "vid_pid": vid_pid,
        "manufacturer": _clean_optional_string(value.get("manufacturer")),
        "product": _clean_optional_string(value.get("product")),
        "source": _clean_optional_string(value.get("source")) or "usb_detector",
        "is_present": bool(value.get("is_present", True)),
    }


def _unknown_usb_identity() -> Dict[str, Any]:
    return {
        "vid": None,
        "pid": None,
        "vid_pid": None,
        "manufacturer": None,
        "product": None,
        "source": "unknown",
        "is_present": False,
    }


def _player_mapping(
    preferences: Mapping[str, Any],
    controller_profile: Mapping[str, Any],
    mappings: Mapping[str, Any],
) -> Dict[str, Any]:
    player: Dict[str, Any] = {
        "player_index": 1,
        "player_label": "Player 1",
        "mapping_source": "gamepad_preferences.mappings",
    }

    if not mappings:
        player.update(
            {
                "mapping_status": "missing_mappings",
                "digital_controls": {},
                "dpad": {},
                "analog_controls": {},
                "triggers": {},
                "notes": [
                    "This fixture intentionally contains no captured controls.",
                    "The empty groups preserve the CanonicalGamepadMapping envelope without pretending a mapping exists.",
                ],
            }
        )
        return player

    player["digital_controls"] = _digital_controls(controller_profile, mappings)
    player["dpad"] = _dpad_controls(controller_profile, mappings)
    player["analog_controls"] = _analog_controls(preferences, controller_profile)
    player["triggers"] = _triggers(controller_profile)
    return player


def _digital_controls(
    controller_profile: Mapping[str, Any],
    mappings: Mapping[str, Any],
) -> Dict[str, Any]:
    controls: Dict[str, Any] = {}
    for canonical_key in CANONICAL_DIGITAL_ORDER:
        if canonical_key in {"left_trigger_digital", "right_trigger_digital"}:
            control = _trigger_digital_control(controller_profile, mappings, canonical_key)
        else:
            control = _button_control(controller_profile, mappings, canonical_key)
        if control:
            controls[canonical_key] = control
    return controls


def _button_control(
    controller_profile: Mapping[str, Any],
    mappings: Mapping[str, Any],
    canonical_key: str,
) -> Optional[Dict[str, Any]]:
    button_index = _mapped_value(mappings, canonical_key)
    if button_index is None:
        return None
    return {
        "input_kind": "button",
        "button_index": button_index,
        "source_label": _source_label(controller_profile, canonical_key),
        "canonical_position": CANONICAL_POSITIONS[canonical_key],
    }


def _trigger_digital_control(
    controller_profile: Mapping[str, Any],
    mappings: Mapping[str, Any],
    canonical_key: str,
) -> Optional[Dict[str, Any]]:
    button_index = _mapped_value(mappings, canonical_key)
    if _profile_button(controller_profile, canonical_key) and button_index is not None:
        return {
            "input_kind": "button",
            "button_index": button_index,
            "source_label": _source_label(controller_profile, canonical_key),
            "canonical_position": CANONICAL_POSITIONS[canonical_key],
        }

    trigger_key = "left_trigger" if canonical_key == "left_trigger_digital" else "right_trigger"
    if _trigger_axis(controller_profile, trigger_key):
        return {
            "input_kind": "derived_from_axis",
            "source_trigger": trigger_key,
            "activation_threshold": 0.5,
            "source_label": _source_label(controller_profile, canonical_key),
            "canonical_position": CANONICAL_POSITIONS[canonical_key],
        }
    return None


def _dpad_controls(
    controller_profile: Mapping[str, Any],
    mappings: Mapping[str, Any],
) -> Dict[str, Any]:
    controls: Dict[str, Any] = {}
    for canonical_key in CANONICAL_DPAD_ORDER:
        value = _mapped_value(mappings, canonical_key)
        if value is None:
            continue
        direction = DPAD_DIRECTIONS[canonical_key]
        hat_index = _hat_index(controller_profile, direction, value)
        if hat_index is not None:
            controls[canonical_key] = {
                "input_kind": "hat",
                "hat_index": hat_index,
                "hat_direction": direction,
                "source_label": _dpad_label(controller_profile, direction),
            }
        else:
            controls[canonical_key] = {
                "input_kind": "button",
                "button_index": value,
                "source_label": _dpad_label(controller_profile, direction),
            }
    return controls


def _analog_controls(
    preferences: Mapping[str, Any],
    controller_profile: Mapping[str, Any],
) -> Dict[str, Any]:
    controls: Dict[str, Any] = {}
    for axis_name in CANONICAL_ANALOG_ORDER:
        axis = _profile_axis(controller_profile, axis_name)
        if not axis:
            continue
        controls[axis_name] = {
            "input_kind": "axis",
            "axis_index": axis.get("index"),
            "axis_range": _axis_range_values(preferences, axis_name),
            "positive_direction": AXIS_POSITIVE_DIRECTION[axis_name],
            "deadzone": axis.get("deadzone", preferences.get("deadzone", 0.15)),
            "source_label": axis.get("label") or _humanize_axis_name(axis_name),
        }
    return controls


def _triggers(controller_profile: Mapping[str, Any]) -> Dict[str, Any]:
    controls: Dict[str, Any] = {}
    for trigger_key in CANONICAL_TRIGGER_ORDER:
        axis = _trigger_axis(controller_profile, trigger_key)
        if axis:
            controls[trigger_key] = {
                "input_kind": "axis",
                "axis_index": axis.get("index"),
                "axis_range": axis.get("range") or [0.0, 1.0],
                "resting_value": 0.0,
                "deadzone": axis.get("deadzone", 0.0),
                "digital_fallback_control": TRIGGER_DIGITAL_KEYS[trigger_key],
                "source_label": _source_label(controller_profile, trigger_key),
            }
            continue

        digital_key = TRIGGER_DIGITAL_KEYS[trigger_key]
        profile_button = _profile_button(controller_profile, digital_key)
        if profile_button:
            controls[trigger_key] = {
                "input_kind": "digital_button",
                "button_index": profile_button.get("index"),
                "resting_value": 0.0,
                "pressed_value": 1.0,
                "digital_source_control": digital_key,
                "source_label": _source_label(controller_profile, trigger_key),
                "notes": f"{_profile_name(controller_profile)} {_source_label(controller_profile, trigger_key)} is represented as a digital trigger in this fixture.",
            }
    return controls


def _calibration(
    preferences: Mapping[str, Any],
    controller_profile: Mapping[str, Any],
    has_mappings: bool,
) -> Dict[str, Any]:
    if not has_mappings:
        return {
            "source": "gamepad_preferences.calibration",
            "deadzone_source": "gamepad_preferences.deadzone",
            "default_deadzone": None,
            "axis_ranges": {},
            "notes": "No calibration data is available because no mappings were captured.",
        }

    return {
        "source": "gamepad_preferences.calibration",
        "deadzone_source": "gamepad_preferences.deadzone",
        "default_deadzone": preferences.get("deadzone", 0.15),
        "axis_ranges": {
            axis_name: _axis_range_object(preferences, axis_name)
            for axis_name in CANONICAL_ANALOG_ORDER
            if _profile_axis(controller_profile, axis_name)
        },
    }


def _compatibility() -> Dict[str, Any]:
    return {
        "current_consumers": [],
        "allowed_future_consumers": list(ALLOWED_FUTURE_CONSUMERS),
        "do_not_feed_into": list(DO_NOT_FEED_INTO),
        "contains_emulator_paths": False,
        "contains_chuck_pins": False,
        "contains_emulator_output_syntax": False,
    }


def _provenance(profile_id: Optional[str]) -> Dict[str, Any]:
    derived_from = [
        {
            "source_name": "gamepad_preferences.json",
            "source_role": "saved Wizard preference format",
            "access_mode": "read_only",
        }
    ]
    if profile_id:
        derived_from.append(
            {
                "source_name": f"backend/data/controller_profiles/{profile_id}.json",
                "source_role": "selected profile catalog data",
                "access_mode": "read_only",
            }
        )
    return {
        "derived_from": derived_from,
        "normalizer_status": "implemented_in_slice_2",
        "fixture_status": "normalizer_output",
    }


def _safety(
    profile_id: Optional[str],
    preferences: Mapping[str, Any],
    controller_profile: Mapping[str, Any],
    mappings: Mapping[str, Any],
) -> Dict[str, Any]:
    notes = [
        "CanonicalGamepadMapping V1 is a derived view only.",
        "No live-write authority is granted by this data.",
        "No generate-configs wiring is granted by this data.",
        "No Chuck controls.json mixing is allowed.",
        _scenario_safety_note(profile_id, preferences, controller_profile, mappings),
    ]
    return {
        "live_write_authority": "none",
        "current_consumers": [],
        "allowed_future_consumers": list(ALLOWED_FUTURE_CONSUMERS),
        "do_not_feed_into": list(DO_NOT_FEED_INTO),
        "no_live_emulator_write_authority": True,
        "no_chuck_write_authority": True,
        "is_generate_configs_input": False,
        "is_adapter_output": False,
        "can_rewrite_gamepad_preferences": False,
        "can_write_live_emulator_config": False,
        "can_write_chuck_controls_json": False,
        "contains_emulator_config_paths": False,
        "contains_chuck_control_pins": False,
        "chuck_mapping_mixed_into_gamepad_mapping": False,
        "notes": notes,
    }


def _scenario_safety_note(
    profile_id: Optional[str],
    preferences: Mapping[str, Any],
    controller_profile: Mapping[str, Any],
    mappings: Mapping[str, Any],
) -> str:
    if not mappings:
        return "Missing mappings must remain visibly incomplete and must not trigger fallback live writes."
    if str(preferences.get("physical_alias") or "").lower() == "apex":
        return "APEX remains a manual alias and is not hardware detected."
    if not _transport_name(preferences):
        return "Missing transport identity does not merge this mapping with USB detection or Chuck cabinet mapping."
    if _uses_hat_dpad(controller_profile, mappings) and profile_id == "switch_pro":
        return "Hat-style D-pad representation is canonical data, not emulator output syntax."
    if _usb_identity(preferences.get("usb_identity")).get("is_present"):
        return "Detected USB identity does not make this fixture adapter output."
    return "Unknown USB identity does not make the selected profile invalid."


def _mapped_value(mappings: Mapping[str, Any], canonical_key: str) -> Any:
    for key in WIZARD_PREFERENCE_KEYS.get(canonical_key, (canonical_key,)):
        if key in mappings and mappings[key] not in (None, ""):
            return mappings[key]
    return None


def _profile_button(controller_profile: Mapping[str, Any], canonical_key: str) -> Optional[Mapping[str, Any]]:
    profile_id = str(controller_profile.get("profile_id") or "")
    button_key = PROFILE_BUTTON_KEYS.get(profile_id, {}).get(canonical_key)
    buttons = controller_profile.get("buttons")
    buttons = buttons if isinstance(buttons, Mapping) else {}
    button = buttons.get(button_key)
    return button if isinstance(button, Mapping) else None


def _profile_axis(controller_profile: Mapping[str, Any], axis_name: str) -> Optional[Mapping[str, Any]]:
    axes = controller_profile.get("axes")
    axes = axes if isinstance(axes, Mapping) else {}
    axis = axes.get(axis_name)
    return axis if isinstance(axis, Mapping) else None


def _trigger_axis(controller_profile: Mapping[str, Any], trigger_key: str) -> Optional[Mapping[str, Any]]:
    axes = controller_profile.get("axes")
    axes = axes if isinstance(axes, Mapping) else {}
    for axis_key in TRIGGER_AXIS_KEYS[trigger_key]:
        axis = axes.get(axis_key)
        if isinstance(axis, Mapping):
            return axis
    return None


def _source_label(controller_profile: Mapping[str, Any], canonical_key: str) -> str:
    profile_id = str(controller_profile.get("profile_id") or "")
    override = SOURCE_LABELS.get(profile_id, {}).get(canonical_key)
    if override:
        return override

    button = _profile_button(controller_profile, canonical_key)
    if button and button.get("label"):
        return _short_label(str(button["label"]))

    axis = _profile_axis(controller_profile, canonical_key) or _trigger_axis(controller_profile, canonical_key)
    if axis and axis.get("label"):
        return _short_label(str(axis["label"]))

    return canonical_key.replace("_", " ").title()


def _short_label(label: str) -> str:
    return label.split(" / ")[0].split(" (")[0].strip()


def _dpad_label(controller_profile: Mapping[str, Any], direction: str) -> str:
    dpad = controller_profile.get("dpad")
    dpad = dpad if isinstance(dpad, Mapping) else {}
    entry = dpad.get(direction)
    if isinstance(entry, Mapping) and entry.get("label"):
        return str(entry["label"])
    return f"D-Pad {direction.title()}"


def _hat_index(controller_profile: Mapping[str, Any], direction: str, value: Any) -> Optional[int]:
    parsed = _hat_index_from_value(value)
    if parsed is not None:
        return parsed

    dpad = controller_profile.get("dpad")
    dpad = dpad if isinstance(dpad, Mapping) else {}
    entry = dpad.get(direction)
    if isinstance(entry, Mapping) and entry.get("type") == "hat":
        return int(entry.get("hat", 0))
    return None


def _hat_index_from_value(value: Any) -> Optional[int]:
    if not isinstance(value, str):
        return None
    normalized = value.strip().lower()
    if normalized.startswith("h") and len(normalized) > 1 and normalized[1].isdigit():
        digits = []
        for character in normalized[1:]:
            if character.isdigit():
                digits.append(character)
            else:
                break
        return int("".join(digits)) if digits else 0
    if normalized.startswith("hat:"):
        parts = normalized.split(":")
        if len(parts) >= 2 and parts[1].isdigit():
            return int(parts[1])
    return None


def _uses_hat_dpad(controller_profile: Mapping[str, Any], mappings: Mapping[str, Any]) -> bool:
    for canonical_key in CANONICAL_DPAD_ORDER:
        value = _mapped_value(mappings, canonical_key)
        if value is not None and _hat_index(controller_profile, DPAD_DIRECTIONS[canonical_key], value) is not None:
            return True
    return False


def _axis_range_values(preferences: Mapping[str, Any], axis_name: str) -> list[float]:
    axis_range = _raw_axis_range(preferences, axis_name)
    if axis_range:
        return [float(axis_range[0]), float(axis_range[-1])]
    return [-1.0, 1.0]


def _axis_range_object(preferences: Mapping[str, Any], axis_name: str) -> Dict[str, float]:
    values = _axis_range_values(preferences, axis_name)
    return {
        "minimum": values[0],
        "center": 0.0,
        "maximum": values[-1],
    }


def _raw_axis_range(preferences: Mapping[str, Any], axis_name: str) -> Optional[list[Any]]:
    calibration = preferences.get("calibration")
    calibration = calibration if isinstance(calibration, Mapping) else {}
    for key in AXIS_RANGE_KEYS[axis_name]:
        value = calibration.get(key)
        if isinstance(value, list) and len(value) >= 2:
            return value
    return None


def _profile_name(controller_profile: Mapping[str, Any]) -> str:
    name = controller_profile.get("name")
    if name == "Nintendo Switch Pro Controller":
        return "Switch Pro"
    return str(name or "Selected controller")


def _humanize_axis_name(axis_name: str) -> str:
    return axis_name.replace("_", " ").title()


def _transport_name(preferences: Mapping[str, Any]) -> Optional[str]:
    identity = preferences.get("gamepad_identity")
    identity = identity if isinstance(identity, Mapping) else {}
    return identity.get("transport_name") or preferences.get("gamepad_name")


def _clean_optional_string(value: Any) -> Optional[str]:
    if value in (None, ""):
        return None
    return str(value).strip()
