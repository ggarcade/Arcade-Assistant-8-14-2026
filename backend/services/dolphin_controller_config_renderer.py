from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from .dolphin_controller_config_parser import (
    DOLPHIN_CONFIG_TYPE,
    DOLPHIN_DOMAIN_ID,
    KNOWN_GCPAD_BINDING_KEYS,
)


RENDERER_ID = "dolphin_controller_config_renderer_v1"
GCPAD_SECTION_NAMES = ("GCPad1", "GCPad2", "GCPad3", "GCPad4")
KNOWN_GCPAD_BINDING_KEY_SET = frozenset(KNOWN_GCPAD_BINDING_KEYS)

_NATIVE_MAPPING_KEYS = frozenset({
    "up", "down", "left", "right",
    "a", "b", "x", "y",
    "l", "r", "zl", "zr",
    "select", "start", "l3", "r3",
})
_NATIVE_DEFAULT_BUTTONS = {
    "a": 0,
    "b": 1,
    "x": 2,
    "y": 3,
    "l": 4,
    "r": 5,
    "zl": 6,
    "zr": 7,
    "select": 8,
    "start": 9,
    "l3": 10,
    "r3": 11,
    "up": 12,
    "down": 13,
    "left": 14,
    "right": 15,
}
_NATIVE_BUTTON_EXPRESSIONS = {
    0: "`Button A`",
    1: "`Button B`",
    2: "`Button X`",
    3: "`Button Y`",
    4: "`Shoulder L`",
    5: "`Shoulder R`",
    6: "`Trigger L`",
    7: "`Trigger R`",
    8: "Back",
    9: "Start",
    10: "`Thumb L`",
    11: "`Thumb R`",
    12: "`Pad N`",
    13: "`Pad S`",
    14: "`Pad W`",
    15: "`Pad E`",
}
_NATIVE_AXIS_EXPRESSIONS = {
    "axis-0-neg": "`Left X-`",
    "axis-0-pos": "`Left X+`",
    # Dolphin's XInput vocabulary uses + for physical stick-up.
    "axis-1-neg": "`Left Y+`",
    "axis-1-pos": "`Left Y-`",
}
_NATIVE_CONTROL_KEYS = {
    "a": "Buttons/A",
    "b": "Buttons/B",
    "x": "Buttons/X",
    "y": "Buttons/Y",
    "l": "Triggers/L",
    "r": "Triggers/R",
    "zl": "Triggers/L-Analog",
    "zr": "Triggers/R-Analog",
    "select": "Buttons/Z",
    "start": "Buttons/Start",
    "l3": "Main Stick/Modifier",
    "r3": "C-Stick/Modifier",
    "up": "D-Pad/Up",
    "down": "D-Pad/Down",
    "left": "D-Pad/Left",
    "right": "D-Pad/Right",
}
_NATIVE_FIXED_STICKS = {
    "Main Stick/Up": "`Left Y+`",
    "Main Stick/Down": "`Left Y-`",
    "Main Stick/Left": "`Left X-`",
    "Main Stick/Right": "`Left X+`",
    "C-Stick/Up": "`Right Y+`",
    "C-Stick/Down": "`Right Y-`",
    "C-Stick/Left": "`Right X-`",
    "C-Stick/Right": "`Right X+`",
}


def build_dolphin_native_player_mapping(
    *,
    player: int,
    mappings: Mapping[str, Any],
    deadzone: Any,
    joystick_index: int,
) -> Dict[str, str]:
    """Compile one server-bound Dolphin P1/P2 mapping without file I/O."""

    if isinstance(player, bool) or player not in (1, 2):
        raise ValueError(f"Player number must be 1 or 2, got {player}")
    if not isinstance(mappings, Mapping):
        raise ValueError("Mappings must be an object")
    unknown_mappings = set(mappings) - _NATIVE_MAPPING_KEYS
    if unknown_mappings:
        raise ValueError(
            "Mappings contain unsupported controls: "
            + ", ".join(sorted(str(key) for key in unknown_mappings))
        )
    if (
        isinstance(joystick_index, bool)
        or not isinstance(joystick_index, int)
        or joystick_index < 0
    ):
        raise ValueError("Joystick index must be a nonnegative integer")
    if isinstance(deadzone, bool) or not isinstance(deadzone, (int, float)):
        raise ValueError("Deadzone must be a number")
    normalized_deadzone = float(deadzone)
    if (
        normalized_deadzone != normalized_deadzone
        or normalized_deadzone in (float("inf"), float("-inf"))
        or not 0.0 <= normalized_deadzone <= 0.5
    ):
        raise ValueError("Deadzone must be between 0 and 0.5")

    normalized_mappings = dict(_NATIVE_DEFAULT_BUTTONS)
    normalized_mappings.update(mappings)
    section = f"GCPad{player}"
    compiled = {
        f"{section}/Device": f"XInput/{joystick_index}/Gamepad",
        **{
            f"{section}/{key}": value
            for key, value in _NATIVE_FIXED_STICKS.items()
        },
        f"{section}/Main Stick/Dead Zone": format(normalized_deadzone * 100.0, ".15g"),
        f"{section}/C-Stick/Dead Zone": format(normalized_deadzone * 100.0, ".15g"),
        f"{section}/Main Stick/Modifier/Range": "50.0",
        f"{section}/C-Stick/Modifier/Range": "50.0",
    }
    for logical_key in sorted(_NATIVE_MAPPING_KEYS):
        compiled[f"{section}/{_NATIVE_CONTROL_KEYS[logical_key]}"] = (
            _native_mapping_expression(logical_key, normalized_mappings[logical_key])
        )
    return {key: compiled[key] for key in sorted(compiled)}


def _native_mapping_expression(logical_key: str, raw_value: Any) -> str:
    if type(raw_value) is int:
        button_index = raw_value
    elif isinstance(raw_value, str):
        normalized = raw_value.strip().lower()
        if normalized in _NATIVE_AXIS_EXPRESSIONS:
            return _NATIVE_AXIS_EXPRESSIONS[normalized]
        if not normalized.isascii() or not normalized.isdigit():
            raise ValueError(
                f"Mapping {logical_key} must be a button index 0-15 or axis-0/1-neg/pos"
            )
        button_index = int(normalized)
    else:
        raise ValueError(
            f"Mapping {logical_key} must be a button index 0-15 or axis-0/1-neg/pos"
        )
    try:
        return _NATIVE_BUTTON_EXPRESSIONS[button_index]
    except KeyError as exc:
        raise ValueError(
            f"Mapping {logical_key} must be a button index 0-15 or axis-0/1-neg/pos"
        ) from exc


def build_dolphin_controller_config_proposal(
    parsed_config: Mapping[str, Any],
    desired_bindings_by_section: Mapping[str, Mapping[str, Any]],
) -> Dict[str, Any]:
    """Build normalized proposed Dolphin GCPadNew.ini text in memory.

    Slice C renders proposed text only. It does not discover paths, read files,
    write files, create directories, add routes, call adapters, call
    generate-configs, or apply changes. The output is intentionally normalized
    text, not byte-exact reconstruction of the original file.
    """

    warnings: List[Dict[str, Any]] = []
    parsed_error = _parsed_config_error(parsed_config)
    if parsed_error:
        return _invalid_result(parsed_error)

    if not isinstance(desired_bindings_by_section, Mapping):
        return _invalid_result(
            "desired_bindings_by_section must be a mapping of section names to binding mappings."
        )

    desired_bindings, validation_warnings, invalid_reasons = _validated_desired_bindings(
        desired_bindings_by_section
    )
    warnings.extend(validation_warnings)
    if invalid_reasons:
        return _invalid_result("; ".join(invalid_reasons), warnings=warnings)

    warnings.extend(_source_warnings(parsed_config))
    proposed_lines, changes, proposed_section_order = _render_proposed_lines(
        parsed_config,
        desired_bindings,
    )
    proposed_text = _join_normalized_lines(proposed_lines)
    status = "proposed" if changes else "no_changes"

    return {
        "status": status,
        "emulator": DOLPHIN_DOMAIN_ID,
        "config_type": DOLPHIN_CONFIG_TYPE,
        "proposed_text": proposed_text,
        "section_order": proposed_section_order,
        "changes": changes,
        "change_summary": _change_summary(changes),
        "warnings": warnings,
        "safety": _safety_metadata(),
        "provenance": _provenance_metadata(),
    }


def _parsed_config_error(parsed_config: Mapping[str, Any]) -> Optional[str]:
    if not isinstance(parsed_config, Mapping):
        return "parsed_config must be the dictionary returned by parse_dolphin_controller_config_text."
    if parsed_config.get("emulator") != DOLPHIN_DOMAIN_ID:
        return "parsed_config is not for Dolphin."
    if parsed_config.get("config_type") != DOLPHIN_CONFIG_TYPE:
        return "parsed_config is not a Dolphin GCPadNew.ini parse result."
    if not isinstance(parsed_config.get("sections"), Mapping):
        return "parsed_config is missing a sections mapping."
    if not isinstance(parsed_config.get("section_order"), list):
        return "parsed_config is missing a section_order list."
    if not isinstance(parsed_config.get("header_lines"), list):
        return "parsed_config is missing a header_lines list."
    safety = parsed_config.get("safety")
    if not isinstance(safety, Mapping) or safety.get("parses_text_only") is not True:
        return "parsed_config does not carry Slice B parser safety metadata."
    return None


def _validated_desired_bindings(
    desired_bindings_by_section: Mapping[str, Mapping[str, Any]],
) -> Tuple[Dict[str, Dict[str, str]], List[Dict[str, Any]], List[str]]:
    desired_bindings: Dict[str, Dict[str, str]] = {}
    warnings: List[Dict[str, Any]] = []
    invalid_reasons: List[str] = []

    for raw_section, raw_bindings in desired_bindings_by_section.items():
        section_name = str(raw_section)
        if section_name not in GCPAD_SECTION_NAMES:
            invalid_reasons.append(
                f"Unsupported Dolphin section '{section_name}'. Expected GCPad1 through GCPad4."
            )
            continue
        if not isinstance(raw_bindings, Mapping):
            invalid_reasons.append(
                f"Desired bindings for {section_name} must be a mapping."
            )
            continue

        clean_bindings: Dict[str, str] = {}
        for raw_key, raw_value in raw_bindings.items():
            key = str(raw_key)
            if key not in KNOWN_GCPAD_BINDING_KEY_SET:
                warnings.append(
                    {
                        "section": section_name,
                        "key": key,
                        "reason": "Unsupported Dolphin GCPad binding key. Use full keys such as 'Buttons/A'.",
                    }
                )
                continue
            clean_bindings[key] = "" if raw_value is None else str(raw_value)

        desired_bindings[section_name] = clean_bindings

    return desired_bindings, warnings, invalid_reasons


def _render_proposed_lines(
    parsed_config: Mapping[str, Any],
    desired_bindings: Mapping[str, Mapping[str, str]],
) -> Tuple[List[str], List[Dict[str, Any]], List[str]]:
    sections = parsed_config["sections"]
    original_section_order = list(parsed_config["section_order"])
    proposed_section_order = list(original_section_order)
    lines = [str(line) for line in parsed_config.get("header_lines", [])]
    changes: List[Dict[str, Any]] = []

    for section_name in original_section_order:
        section = sections[section_name]
        section_desired = desired_bindings.get(section_name, {})
        rendered_lines, section_changes = _render_existing_section(
            section_name,
            section,
            section_desired,
        )
        lines.extend(rendered_lines)
        changes.extend(section_changes)

    for section_name in GCPAD_SECTION_NAMES:
        if section_name in sections or section_name not in desired_bindings:
            continue
        section_desired = desired_bindings[section_name]
        if not section_desired:
            continue
        if lines and lines[-1] != "":
            lines.append("")
        lines.append(f"[{section_name}]")
        for key in _known_keys_in_stable_order(section_desired):
            new_value = section_desired[key]
            lines.append(f"{key} = {new_value}")
            changes.append(
                {
                    "section": section_name,
                    "key": key,
                    "old_value": None,
                    "new_value": new_value,
                }
            )
        proposed_section_order.append(section_name)

    return lines, changes, proposed_section_order


def _render_existing_section(
    section_name: str,
    section: Mapping[str, Any],
    section_desired: Mapping[str, str],
) -> Tuple[List[str], List[Dict[str, Any]]]:
    lines = [str(section.get("header_line") or f"[{section_name}]")]
    changes: List[Dict[str, Any]] = []
    applied_keys: set[str] = set()

    for raw_line in section.get("raw_lines", []):
        rendered_line, change = _render_existing_line(
            section_name,
            str(raw_line),
            section_desired,
        )
        lines.append(rendered_line)
        if change:
            changes.append(change)
            applied_keys.add(change["key"])
        else:
            key = _key_from_raw_line(str(raw_line))
            if key in section_desired:
                applied_keys.add(key)

    for key in _known_keys_in_stable_order(section_desired):
        if key in applied_keys:
            continue
        old_value = _existing_value(section, key)
        new_value = section_desired[key]
        if old_value == new_value:
            continue
        lines.append(f"{key} = {new_value}")
        changes.append(
            {
                "section": section_name,
                "key": key,
                "old_value": old_value,
                "new_value": new_value,
            }
        )

    return lines, changes


def _render_existing_line(
    section_name: str,
    raw_line: str,
    section_desired: Mapping[str, str],
) -> Tuple[str, Optional[Dict[str, Any]]]:
    key = _key_from_raw_line(raw_line)
    if key not in section_desired:
        return raw_line, None

    old_value = _value_from_raw_line(raw_line)
    new_value = section_desired[key]
    if old_value == new_value:
        return raw_line, None

    return (
        f"{key} = {new_value}",
        {
            "section": section_name,
            "key": key,
            "old_value": old_value,
            "new_value": new_value,
        },
    )


def _key_from_raw_line(raw_line: str) -> str:
    stripped = raw_line.strip()
    if "=" not in stripped:
        return ""
    key, _, _ = stripped.partition("=")
    return key.strip()


def _value_from_raw_line(raw_line: str) -> str:
    stripped = raw_line.strip()
    _, _, value = stripped.partition("=")
    return value.strip()


def _existing_value(section: Mapping[str, Any], key: str) -> Optional[str]:
    bindings = section.get("bindings")
    if isinstance(bindings, Mapping) and key in bindings:
        return str(bindings[key])
    unknown_keys = section.get("unknown_keys")
    if isinstance(unknown_keys, Mapping) and key in unknown_keys:
        return str(unknown_keys[key])
    return None


def _known_keys_in_stable_order(bindings: Mapping[str, str]) -> Iterable[str]:
    for key in KNOWN_GCPAD_BINDING_KEYS:
        if key in bindings:
            yield key


def _join_normalized_lines(lines: List[str]) -> str:
    if not lines:
        return ""
    return "\n".join(lines) + "\n"


def _change_summary(changes: List[Dict[str, Any]]) -> Dict[str, Any]:
    changed_sections: List[str] = []
    changed_keys: List[Dict[str, str]] = []
    for change in changes:
        section = str(change["section"])
        key = str(change["key"])
        if section not in changed_sections:
            changed_sections.append(section)
        changed_keys.append({"section": section, "key": key})
    return {
        "changed_sections": changed_sections,
        "changed_keys": changed_keys,
        "changed_key_count": len(changed_keys),
    }


def _source_warnings(parsed_config: Mapping[str, Any]) -> List[Dict[str, Any]]:
    warnings = []
    for warning in parsed_config.get("warnings", []):
        if isinstance(warning, Mapping):
            warnings.append({"source": "parsed_config", **dict(warning)})
    return warnings


def _invalid_result(
    reason: str,
    *,
    warnings: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    return {
        "status": "invalid",
        "emulator": DOLPHIN_DOMAIN_ID,
        "config_type": DOLPHIN_CONFIG_TYPE,
        "proposed_text": "",
        "section_order": [],
        "changes": [],
        "change_summary": {
            "changed_sections": [],
            "changed_keys": [],
            "changed_key_count": 0,
        },
        "warnings": list(warnings or []) + [{"reason": reason}],
        "safety": _safety_metadata(),
        "provenance": _provenance_metadata(),
    }


def _safety_metadata() -> Dict[str, Any]:
    return {
        "read_only": True,
        "renders_text_only": True,
        "file_io": False,
        "writes_files": False,
        "creates_directories": False,
        "live_write_authority": "none",
        "safe_for_apply": False,
        "byte_exact_reconstruction": False,
        "calls_emulator_adapters": False,
        "calls_generate_configs": False,
        "reads_chuck_controls_json": False,
    }


def _provenance_metadata() -> Dict[str, Any]:
    return {
        "generated_by": RENDERER_ID,
        "source": "parsed_dolphin_controller_config_text",
        "notes": [
            "Slice C renders normalized proposed Dolphin GCPadNew.ini text only.",
            "The renderer preserves known, unknown, and empty values unless a desired binding changes them.",
            "The renderer preserves section order and header lines but does not claim byte-exact reconstruction.",
            "This renderer performs no file I/O, no adapter calls, and has no apply authority.",
        ],
    }
