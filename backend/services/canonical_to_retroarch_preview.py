"""Pure CanonicalGamepadMapping V1 to RetroArch preview translator.

This module translates an already-loaded CanonicalGamepadMapping V1 dictionary
into a human-readable RetroArch preview. It does not read files, write files,
call RetroArch adapter code, call generate-configs, or touch Controller Chuck
data.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional


SCHEMA_VERSION = "1.0.0"
MAPPING_KIND = "wizard_gamepad"
PREVIEW_KIND = "retroarch_cfg_preview"
GENERATED_BY = "canonical_to_retroarch_preview_v1"

DIGITAL_CONTROL_TO_RETROARCH_KEY = {
    "south": "input_player1_b_btn",
    "east": "input_player1_a_btn",
    "west": "input_player1_y_btn",
    "north": "input_player1_x_btn",
    "left_shoulder": "input_player1_l_btn",
    "right_shoulder": "input_player1_r_btn",
    "left_trigger_digital": "input_player1_l2_btn",
    "right_trigger_digital": "input_player1_r2_btn",
    "select": "input_player1_select_btn",
    "start": "input_player1_start_btn",
    "left_stick_press": "input_player1_l3_btn",
    "right_stick_press": "input_player1_r3_btn",
}

DIGITAL_CONTROL_ORDER = [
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

DPAD_CONTROL_TO_RETROARCH_KEY = {
    "dpad_up": "input_player1_up_btn",
    "dpad_down": "input_player1_down_btn",
    "dpad_left": "input_player1_left_btn",
    "dpad_right": "input_player1_right_btn",
}

DPAD_CONTROL_ORDER = ["dpad_up", "dpad_down", "dpad_left", "dpad_right"]
HAT_DIRECTIONS = {"up", "down", "left", "right"}

ANALOG_CONTROL_TO_RETROARCH_KEYS = {
    "left_stick_x": {
        "minus": "input_player1_l_x_minus_axis",
        "plus": "input_player1_l_x_plus_axis",
        "deadzone": "input_player1_l_x_deadzone",
    },
    "left_stick_y": {
        "minus": "input_player1_l_y_minus_axis",
        "plus": "input_player1_l_y_plus_axis",
        "deadzone": "input_player1_l_y_deadzone",
    },
    "right_stick_x": {
        "minus": "input_player1_r_x_minus_axis",
        "plus": "input_player1_r_x_plus_axis",
        "deadzone": "input_player1_r_x_deadzone",
    },
    "right_stick_y": {
        "minus": "input_player1_r_y_minus_axis",
        "plus": "input_player1_r_y_plus_axis",
        "deadzone": "input_player1_r_y_deadzone",
    },
}

ANALOG_CONTROL_ORDER = [
    "left_stick_x",
    "left_stick_y",
    "right_stick_x",
    "right_stick_y",
]

TRIGGER_TO_RETROARCH_KEYS = {
    "left_trigger": {
        "axis": "input_player1_l2_axis",
        "button": "input_player1_l2_btn",
    },
    "right_trigger": {
        "axis": "input_player1_r2_axis",
        "button": "input_player1_r2_btn",
    },
}

TRIGGER_ORDER = ["left_trigger", "right_trigger"]


def translate_canonical_to_retroarch_preview(
    canonical_mapping: Mapping[str, Any],
) -> Dict[str, Any]:
    """Return a pure RetroArch preview for a CanonicalGamepadMapping V1 object."""

    _validate_canonical_mapping(canonical_mapping)

    warnings: List[str] = []
    retroarch_key_values: Dict[str, str] = {}
    selected_profile = _mapping_value(canonical_mapping.get("selected_profile"))
    player = _player_one(canonical_mapping)

    if player is None:
        warnings.append("No Player 1 mapping was present; RetroArch preview contains no input keys.")
    elif player.get("mapping_status") == "missing_mappings":
        warnings.append("Player 1 mapping_status is missing_mappings; RetroArch preview contains no input keys.")
    else:
        _add_digital_controls(retroarch_key_values, warnings, player)
        _add_dpad_controls(retroarch_key_values, warnings, player)
        _add_analog_controls(retroarch_key_values, warnings, player)
        _add_trigger_controls(retroarch_key_values, warnings, player)

    physical_alias = _mapping_value(canonical_mapping.get("physical_alias"))
    if physical_alias.get("id") == "apex":
        warnings.append(
            "APEX compatible alias is preserved as preview metadata only and does not affect RetroArch keys."
        )

    preview_cfg_text = _render_preview_cfg_text(
        retroarch_key_values,
        warnings,
        selected_profile,
        physical_alias,
    )

    return {
        "preview_kind": PREVIEW_KIND,
        "source_schema_version": SCHEMA_VERSION,
        "mapping_kind": MAPPING_KIND,
        "live_write_authority": "none",
        "authoritative_for": [],
        "current_consumers": [],
        "generated_by": GENERATED_BY,
        "selected_profile": {
            "profile_id": selected_profile.get("profile_id"),
            "profile_name": selected_profile.get("profile_name"),
        },
        "physical_alias": _preview_alias(physical_alias),
        "retroarch_key_values": retroarch_key_values,
        "preview_cfg_text": preview_cfg_text,
        "warnings": warnings,
        "safety": {
            "live_write_authority": "none",
            "is_preview_only": True,
            "can_write_live_emulator_config": False,
            "can_call_generate_configs": False,
            "can_read_chuck_controls_json": False,
            "can_write_chuck_controls_json": False,
            "do_not_feed_into": [
                "generate_configs",
                "chuck_controls_json",
                "live_emulator_config_writers",
            ],
        },
    }


def _validate_canonical_mapping(canonical_mapping: Mapping[str, Any]) -> None:
    if not isinstance(canonical_mapping, Mapping):
        raise ValueError("canonical_mapping must be a mapping")
    if canonical_mapping.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("canonical_mapping.schema_version must be '1.0.0'")
    if canonical_mapping.get("mapping_kind") != MAPPING_KIND:
        raise ValueError("canonical_mapping.mapping_kind must be 'wizard_gamepad'")


def _player_one(canonical_mapping: Mapping[str, Any]) -> Optional[Mapping[str, Any]]:
    players = canonical_mapping.get("players")
    if not isinstance(players, list):
        return None
    for player in players:
        if isinstance(player, Mapping) and player.get("player_index") == 1:
            return player
    for player in players:
        if isinstance(player, Mapping):
            return player
    return None


def _add_digital_controls(
    retroarch_key_values: Dict[str, str],
    warnings: List[str],
    player: Mapping[str, Any],
) -> None:
    controls = _mapping_value(player.get("digital_controls"))
    for control_name in DIGITAL_CONTROL_ORDER:
        control = _mapping_value(controls.get(control_name))
        if not control:
            continue
        if control_name == "guide":
            warnings.append(
                "Canonical guide control is present but omitted: RetroArch menu/hotkey policy is not confirmed in Slice 4."
            )
            continue
        if control.get("input_kind") != "button":
            continue

        button_index = control.get("button_index")
        retroarch_key = DIGITAL_CONTROL_TO_RETROARCH_KEY.get(control_name)
        if retroarch_key and button_index not in (None, ""):
            _set_retroarch_key(retroarch_key_values, warnings, retroarch_key, button_index)


def _add_dpad_controls(
    retroarch_key_values: Dict[str, str],
    warnings: List[str],
    player: Mapping[str, Any],
) -> None:
    controls = _mapping_value(player.get("dpad"))
    for control_name in DPAD_CONTROL_ORDER:
        control = _mapping_value(controls.get(control_name))
        if not control:
            continue
        retroarch_key = DPAD_CONTROL_TO_RETROARCH_KEY[control_name]
        input_kind = control.get("input_kind")
        if input_kind == "button":
            button_index = control.get("button_index")
            if button_index not in (None, ""):
                _set_retroarch_key(retroarch_key_values, warnings, retroarch_key, button_index)
            continue
        if input_kind == "hat":
            hat_value = _hat_value(control)
            if hat_value is None:
                warnings.append(f"{control_name} uses a hat shape that cannot be rendered safely.")
            else:
                _set_retroarch_key(retroarch_key_values, warnings, retroarch_key, hat_value)
            continue
        warnings.append(f"{control_name} input_kind '{input_kind}' is not supported by the RetroArch preview.")


def _add_analog_controls(
    retroarch_key_values: Dict[str, str],
    warnings: List[str],
    player: Mapping[str, Any],
) -> None:
    controls = _mapping_value(player.get("analog_controls"))
    has_left_stick_axis = False
    for control_name in ANALOG_CONTROL_ORDER:
        control = _mapping_value(controls.get(control_name))
        if not control:
            continue
        if control.get("input_kind") != "axis":
            warnings.append(f"{control_name} input_kind '{control.get('input_kind')}' is not an axis.")
            continue

        axis_index = control.get("axis_index")
        if axis_index in (None, ""):
            warnings.append(f"{control_name} has no axis_index and was omitted.")
            continue

        retroarch_keys = ANALOG_CONTROL_TO_RETROARCH_KEYS[control_name]
        _set_retroarch_key(retroarch_key_values, warnings, retroarch_keys["minus"], f"-{axis_index}")
        _set_retroarch_key(retroarch_key_values, warnings, retroarch_keys["plus"], f"+{axis_index}")

        deadzone = control.get("deadzone")
        if isinstance(deadzone, (int, float)):
            _set_retroarch_key(retroarch_key_values, warnings, retroarch_keys["deadzone"], deadzone)

        if control_name in {"left_stick_x", "left_stick_y"}:
            has_left_stick_axis = True

    if has_left_stick_axis:
        _set_retroarch_key(retroarch_key_values, warnings, "input_player1_analog_dpad_mode", 0)


def _add_trigger_controls(
    retroarch_key_values: Dict[str, str],
    warnings: List[str],
    player: Mapping[str, Any],
) -> None:
    controls = _mapping_value(player.get("triggers"))
    for control_name in TRIGGER_ORDER:
        control = _mapping_value(controls.get(control_name))
        if not control:
            continue

        retroarch_keys = TRIGGER_TO_RETROARCH_KEYS[control_name]
        input_kind = control.get("input_kind")
        if input_kind == "axis":
            axis_index = control.get("axis_index")
            if axis_index in (None, ""):
                warnings.append(f"{control_name} trigger axis has no axis_index and was omitted.")
                continue
            if not _has_clear_positive_trigger_range(control):
                warnings.append(f"{control_name} trigger axis range is ambiguous and was omitted.")
                continue
            _set_retroarch_key(retroarch_key_values, warnings, retroarch_keys["axis"], f"+{axis_index}")
            continue

        if input_kind == "digital_button":
            button_index = control.get("button_index")
            if button_index not in (None, ""):
                _set_retroarch_key(retroarch_key_values, warnings, retroarch_keys["button"], button_index)
            continue

        warnings.append(f"{control_name} input_kind '{input_kind}' is not supported by the RetroArch preview.")


def _has_clear_positive_trigger_range(control: Mapping[str, Any]) -> bool:
    axis_range = control.get("axis_range")
    resting_value = control.get("resting_value")
    if not isinstance(axis_range, list) or len(axis_range) < 2:
        return False
    try:
        minimum = float(axis_range[0])
        maximum = float(axis_range[-1])
        resting = float(resting_value)
    except (TypeError, ValueError):
        return False
    return minimum >= 0.0 and resting == minimum and maximum > resting


def _hat_value(control: Mapping[str, Any]) -> Optional[str]:
    hat_index = control.get("hat_index")
    direction = control.get("hat_direction")
    if hat_index in (None, "") or direction not in HAT_DIRECTIONS:
        return None
    return f"h{hat_index}{direction}"


def _set_retroarch_key(
    retroarch_key_values: Dict[str, str],
    warnings: List[str],
    key: str,
    value: Any,
) -> None:
    value_text = str(value)
    existing_value = retroarch_key_values.get(key)
    if existing_value is not None and existing_value != value_text:
        warnings.append(
            f"{key} was already set to {existing_value}; keeping that value instead of {value_text}."
        )
        return
    retroarch_key_values[key] = value_text


def _render_preview_cfg_text(
    retroarch_key_values: Mapping[str, str],
    warnings: List[str],
    selected_profile: Mapping[str, Any],
    physical_alias: Mapping[str, Any],
) -> str:
    lines = [
        "# CanonicalGamepadMapping V1 -> RetroArch preview",
        "# Preview only. No live-write authority is granted by this text.",
        f"# selected_profile: {selected_profile.get('profile_id') or 'unknown'}",
    ]
    if physical_alias:
        alias_label = physical_alias.get("label") or physical_alias.get("id")
        lines.append(f"# physical_alias: {alias_label} (manual alias only)")
    if not retroarch_key_values:
        lines.append("# No RetroArch input keys were produced.")
    else:
        for key, value in retroarch_key_values.items():
            lines.append(f'{key} = "{value}"')
    if warnings:
        lines.append("# warnings:")
        for warning in warnings:
            lines.append(f"# - {warning}")
    return "\n".join(lines) + "\n"


def _preview_alias(physical_alias: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    if not physical_alias:
        return None
    return {
        "id": physical_alias.get("id"),
        "label": physical_alias.get("label"),
        "is_hardware_detected": bool(physical_alias.get("is_hardware_detected")),
    }


def _mapping_value(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}
