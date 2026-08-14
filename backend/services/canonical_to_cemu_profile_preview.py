"""Pure CanonicalGamepadMapping to Cemu controller profile preview renderer.

This module accepts already-loaded XML text and already-loaded structured
mapping intent. It never reads files, writes files, calls routes, calls Cemu,
or claims live-write authority.
"""

from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Mapping, Optional, Tuple

from backend.services.cemu_controller_config_parser import (
    PARSER_ID,
    parse_cemu_controller_profile_xml_text,
)


def _normalize_name(value: str) -> str:
    lowered = value.casefold()
    return "".join(character for character in lowered if character.isalnum())


SCHEMA_VERSION = "1.0.0"
MAPPING_KIND = "wizard_gamepad"
PREVIEW_KIND = "cemu_controller_profile_proposed_config_preview"
RENDERER_ID = "canonical_to_cemu_profile_preview_v1"
CEMU_NATIVE_PROFILE_PAIR_SCHEMA = "cemu_native_profile_pair_preview.v1"
CEMU_NATIVE_PROFILE_TYPES = {
    1: "Wii U GamePad",
    2: "Wii U Pro Controller",
}

TEXT_VALUE = "text"
ATTRIBUTE_VALUE_NAMES = ("value", "input", "key", "button", "axis", "control")

CANONICAL_TO_CEMU_CONTROL = {
    "south": "ButtonB",
    "east": "ButtonA",
    "west": "ButtonY",
    "north": "ButtonX",
    "left_shoulder": "ButtonL",
    "right_shoulder": "ButtonR",
    "select": "ButtonMinus",
    "start": "ButtonPlus",
    "left_stick_press": "ButtonLStick",
    "right_stick_press": "ButtonRStick",
    "dpad_up": "DPadUp",
    "dpad_down": "DPadDown",
    "dpad_left": "DPadLeft",
    "dpad_right": "DPadRight",
    "left_stick_x": "LeftStickX",
    "left_stick_y": "LeftStickY",
    "right_stick_x": "RightStickX",
    "right_stick_y": "RightStickY",
}

CEMU_TRIGGER_CONTROLS = {
    "ButtonZL": ("left_trigger", "left_trigger_digital"),
    "ButtonZR": ("right_trigger", "right_trigger_digital"),
}

KNOWN_CEMU_CONTROL_NAMES = set(CANONICAL_TO_CEMU_CONTROL.values()) | set(CEMU_TRIGGER_CONTROLS)
CONTROL_NAME_LOOKUP = {
    _normalize_name(control_name): control_name for control_name in KNOWN_CEMU_CONTROL_NAMES
}

CEMU_EMULATED_CONTROLLER_MAPPING_IDS = {
    "ButtonA": 1,
    "ButtonB": 2,
    "ButtonX": 3,
    "ButtonY": 4,
    "ButtonL": 5,
    "ButtonR": 6,
    "ButtonZL": 7,
    "ButtonZR": 8,
    "ButtonPlus": 9,
    "ButtonMinus": 10,
    # Cemu 1.26.2 reserves mapping id 11 for Home. Wizard deliberately does
    # not bind Guide/Home because that button is also used by the shell.
    "DPadUp": 12,
    "DPadDown": 13,
    "DPadLeft": 14,
    "DPadRight": 15,
    "ButtonLStick": 16,
    "ButtonRStick": 17,
    "LeftStickUp": 18,
    "LeftStickDown": 19,
    "LeftStickLeft": 20,
    "LeftStickRight": 21,
    "RightStickUp": 22,
    "RightStickDown": 23,
    "RightStickLeft": 24,
    "RightStickRight": 25,
}
CEMU_EMULATED_CONTROLLER_ID_TO_CONTROL = {
    str(mapping_id): control_name
    for control_name, mapping_id in CEMU_EMULATED_CONTROLLER_MAPPING_IDS.items()
}
SUPPORTED_CEMU_PROFILE_ROOTS = {"controllerProfile", "emulated_controller"}
STALE_WIZARD_CONTROLLER_TAG = re.compile(r"controller\d+\Z")

# Native Cemu 1.26.2 XInput input identifiers. These are the values emitted by
# Cemu itself in the installed controller1.xml reference profile. They are not
# browser Gamepad API indices and must not be inferred from those indices.
CEMU_126_XINPUT_INPUT_IDS = {
    "ButtonA": "13",
    "ButtonB": "12",
    "ButtonX": "15",
    "ButtonY": "14",
    "ButtonL": "8",
    "ButtonR": "9",
    "ButtonZL": "42",
    "ButtonZR": "43",
    "ButtonPlus": "4",
    "ButtonMinus": "5",
    "DPadUp": "0",
    "DPadDown": "1",
    "DPadLeft": "2",
    "DPadRight": "3",
    "ButtonLStick": "6",
    "ButtonRStick": "7",
    "LeftStickUp": "39",
    "LeftStickDown": "45",
    "LeftStickLeft": "44",
    "LeftStickRight": "38",
    "RightStickUp": "41",
    "RightStickDown": "47",
    "RightStickLeft": "46",
    "RightStickRight": "40",
}

CEMU_NATIVE_SOURCE_CONTROLS = {
    "ButtonA": ("east",),
    "ButtonB": ("south",),
    "ButtonX": ("north",),
    "ButtonY": ("west",),
    "ButtonL": ("left_shoulder",),
    "ButtonR": ("right_shoulder",),
    "ButtonZL": ("left_trigger", "left_trigger_digital"),
    "ButtonZR": ("right_trigger", "right_trigger_digital"),
    "ButtonPlus": ("start",),
    "ButtonMinus": ("select",),
    "DPadUp": ("dpad_up",),
    "DPadDown": ("dpad_down",),
    "DPadLeft": ("dpad_left",),
    "DPadRight": ("dpad_right",),
    "ButtonLStick": ("left_stick_press",),
    "ButtonRStick": ("right_stick_press",),
    "LeftStickUp": ("left_stick_y",),
    "LeftStickDown": ("left_stick_y",),
    "LeftStickLeft": ("left_stick_x",),
    "LeftStickRight": ("left_stick_x",),
    "RightStickUp": ("right_stick_y",),
    "RightStickDown": ("right_stick_y",),
    "RightStickLeft": ("right_stick_x",),
    "RightStickRight": ("right_stick_x",),
}

ABSOLUTE_PATH_PATTERN = re.compile(
    r"(?i)(?:[a-z]:[\\/][^\s\"'<>]+|(?:\\\\|//)[^\s\"'<>]+)"
)
CONFIRMATION_PATTERN = re.compile(
    r"(?i)\b(?:apply|restore|backup)\s+(?:cemu|dolphin)\b"
)


def render_canonical_to_cemu_profile_preview(
    current_profile_xml_text: str,
    mapping_intent: Mapping[str, Any],
    *,
    selected_profile_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Return proposed Cemu controllerProfile XML without touching the filesystem."""

    if not isinstance(current_profile_xml_text, str):
        raise TypeError("current_profile_xml_text must be a string.")
    if not isinstance(mapping_intent, Mapping):
        raise TypeError("mapping_intent must be a mapping.")
    if selected_profile_id is not None and not isinstance(selected_profile_id, str):
        raise TypeError("selected_profile_id must be a string or None.")

    warnings: List[Dict[str, str]] = []
    current_root, parse_error = _parse_xml(current_profile_xml_text)
    if current_root is None:
        warnings.append(_warning("xml_parse", "parse_error", parse_error or "Profile XML could not be parsed."))
        return _result(
            status="parse_error",
            selected_profile_id=selected_profile_id,
            proposed_xml_text="",
            changed_controls=[],
            warnings=warnings,
            parse_validation=_empty_parse_validation(parse_error),
        )

    root_tag = _local_tag(current_root)
    if root_tag not in SUPPORTED_CEMU_PROFILE_ROOTS:
        warnings.append(
            _warning(
                "xml_parse",
                "unsupported_root",
                "Current profile XML root tag is not a supported Cemu controller profile root; no proposed edit was made.",
            )
        )
        proposed_xml_text = _serialize_xml(current_root)
        return _result(
            status="unsupported_root",
            selected_profile_id=_selected_profile_id(mapping_intent, selected_profile_id),
            proposed_xml_text=proposed_xml_text,
            changed_controls=[],
            warnings=warnings,
            parse_validation=_validate_proposed_output(
                current_profile_xml_text=current_profile_xml_text,
                current_root=current_root,
                proposed_xml_text=proposed_xml_text,
                changed_paths=set(),
            ),
        )

    removed_unknown_path_prefixes: set[str] = set()
    if root_tag == "emulated_controller":
        removed_unknown_path_prefixes = _remove_stale_wizard_snapshot_nodes(current_root, warnings)

    uses_direct_cemu_values = _has_direct_cemu_values(mapping_intent)
    native_schema_changes: List[Dict[str, str]] = []
    if root_tag == "emulated_controller" and not uses_direct_cemu_values:
        native_schema_changes = _migrate_reserved_home_mapping_entry(current_root)
    desired_values = _desired_cemu_values(
        mapping_intent,
        warnings,
        native_xinput=(root_tag == "emulated_controller" and not uses_direct_cemu_values),
    )
    selected_profile = _selected_profile_id(mapping_intent, selected_profile_id)
    existing_controls = (
        _existing_emulated_controller_controls(current_root, warnings)
        if root_tag == "emulated_controller"
        else _existing_cemu_controls(current_root)
    )
    mapping_coverage = _native_mapping_coverage(desired_values, existing_controls)
    if (
        root_tag == "emulated_controller"
        and not uses_direct_cemu_values
        and mapping_coverage["complete"] is not True
        and not any(warning.get("code") == "incomplete_required_mapping" for warning in warnings)
    ):
        warnings.append(
            _warning(
                "xml_edit",
                "incomplete_required_mapping",
                "Cemu's native controller profile does not expose every required mapping entry; Apply was refused.",
            )
        )
    changed_controls = list(native_schema_changes)
    changed_controls.extend(_apply_existing_mapping_values(
        existing_controls=existing_controls,
        desired_values=desired_values,
        warnings=warnings,
    ))
    if root_tag == "emulated_controller":
        changed_controls.extend(
            _apply_native_controller_binding(current_root, mapping_intent, warnings)
        )
    _warn_for_desired_values_without_existing_nodes(desired_values, existing_controls, warnings)

    proposed_xml_text = _serialize_xml(current_root)
    parse_validation = _validate_proposed_output(
        current_profile_xml_text=current_profile_xml_text,
        current_root=ET.fromstring(current_profile_xml_text),
        proposed_xml_text=proposed_xml_text,
        changed_paths={str(change["path"]) for change in changed_controls},
        allowed_removed_unknown_path_prefixes=removed_unknown_path_prefixes,
    )
    if parse_validation["valid"] is not True:
        warnings.extend(parse_validation["warnings"])

    status = "preview_ready"
    if not changed_controls and warnings:
        status = "no_changes_with_warnings"
    if not changed_controls and not warnings:
        status = "no_changes"
    if parse_validation["valid"] is not True:
        status = "safety_validation_failed"
    if (
        root_tag == "emulated_controller"
        and not uses_direct_cemu_values
        and any(warning.get("code") == "incomplete_required_mapping" for warning in warnings)
    ):
        status = "incomplete_mapping"
    if any(
        str(warning.get("code") or "").startswith("controller_binding_")
        for warning in warnings
    ):
        status = "controller_binding_invalid"

    return _result(
        status=status,
        selected_profile_id=selected_profile,
        proposed_xml_text=proposed_xml_text,
        changed_controls=changed_controls,
        warnings=warnings,
        parse_validation=parse_validation,
        mapping_coverage=mapping_coverage if root_tag == "emulated_controller" else None,
    )


def render_canonical_to_cemu_profile_pair_preview(
    current_profile_xml_by_player: Mapping[int, str],
    mapping_intent_by_player: Mapping[int, Mapping[str, Any]],
) -> Dict[str, Any]:
    """Render Cemu's native controller0/controller1 pair without file I/O.

    The pair contract is intentionally stricter than the legacy single-profile
    renderer: both native profile types and all 24 Cemu 1.26.2 mapping IDs must
    be present, and each player must carry a distinct binding proven by the
    server's live device scan.
    """

    if not isinstance(current_profile_xml_by_player, Mapping):
        raise TypeError("current_profile_xml_by_player must be a mapping.")
    if not isinstance(mapping_intent_by_player, Mapping):
        raise TypeError("mapping_intent_by_player must be a mapping.")
    if set(current_profile_xml_by_player) != {1, 2}:
        raise ValueError("Cemu native certification requires exactly controller0 and controller1 XML.")
    if set(mapping_intent_by_player) != {1, 2}:
        raise ValueError("Cemu native certification requires exactly Player 1 and Player 2 intent.")

    current_profiles: Dict[int, Dict[str, Any]] = {}
    desired_bindings: Dict[int, Dict[str, Any]] = {}
    for player in (1, 2):
        xml_text = current_profile_xml_by_player[player]
        intent = mapping_intent_by_player[player]
        if not isinstance(xml_text, str):
            raise TypeError(f"Player {player} Cemu profile XML must be a string.")
        if not isinstance(intent, Mapping):
            raise TypeError(f"Player {player} Cemu mapping intent must be a mapping.")
        current_profiles[player] = _validate_native_profile_structure(xml_text, player)
        desired_bindings[player] = _validated_pair_binding(intent, player)

    if desired_bindings[1]["slot"] == desired_bindings[2]["slot"]:
        raise ValueError("Cemu Player 1 and Player 2 require distinct live XInput slots.")

    profile_results: List[Dict[str, Any]] = []
    changed_players: List[int] = []
    for player in (1, 2):
        profile_id = f"controller{player - 1}.xml"
        original_xml = current_profile_xml_by_player[player]
        rendered = render_canonical_to_cemu_profile_preview(
            original_xml,
            mapping_intent_by_player[player],
            selected_profile_id=profile_id,
        )
        if rendered["status"] not in {"preview_ready", "no_changes"}:
            raise ValueError(
                f"Cemu {profile_id} could not produce a complete native preview: {rendered['status']}."
            )
        if not rendered.get("mapping_coverage", {}).get("complete"):
            raise ValueError(f"Cemu {profile_id} does not provide complete native mapping coverage.")

        proposed_xml = _preserve_xml_envelope(original_xml, rendered["proposed_xml_text"])
        proposed_structure = _validate_native_profile_structure(proposed_xml, player)
        if proposed_structure["current_binding"]["slot"] != desired_bindings[player]["slot"]:
            raise ValueError(f"Cemu {profile_id} did not retain its verified XInput binding.")

        rendered = dict(rendered)
        rendered["proposed_xml_text"] = proposed_xml
        rendered["proposed_hash"] = hashlib.sha256(proposed_xml.encode("utf-8")).hexdigest()
        if rendered["changed_controls"]:
            changed_players.append(player)
        profile_results.append(
            {
                "player": player,
                "controller_index": player - 1,
                "profile_id": profile_id,
                "expected_type": CEMU_NATIVE_PROFILE_TYPES[player],
                "current_binding": current_profiles[player]["current_binding"],
                "desired_binding": desired_bindings[player],
                "preview": rendered,
            }
        )

    current_collision = (
        current_profiles[1]["current_binding"]["slot"]
        == current_profiles[2]["current_binding"]["slot"]
    )
    return {
        "status": "preview_ready" if changed_players else "no_changes",
        "emulator": "cemu",
        "schema": CEMU_NATIVE_PROFILE_PAIR_SCHEMA,
        "players": [1, 2],
        "profiles": profile_results,
        "changed_players": changed_players,
        "current_binding_collision": current_collision,
        "target_profile_ids": ["controller0.xml", "controller1.xml"],
        "settings_xml_targeted": False,
        "safety": {
            "read_only": True,
            "pure_function": True,
            "reads_files": False,
            "writes_files": False,
            "writes_live_config": False,
            "live_write_authority": "none",
        },
    }


def _validate_native_profile_structure(xml_text: str, player: int) -> Dict[str, Any]:
    root, parse_error = _parse_xml(xml_text)
    if root is None:
        raise ValueError(f"Cemu controller{player - 1}.xml is not valid XML: {parse_error}")
    if _local_tag(root) != "emulated_controller":
        raise ValueError(f"Cemu controller{player - 1}.xml must use the emulated_controller root.")

    expected_type = CEMU_NATIVE_PROFILE_TYPES[player]
    type_node = _first_child(root, "type")
    if type_node is None or _clean_text(type_node.text) != expected_type:
        raise ValueError(
            f"Cemu controller{player - 1}.xml must be exactly type '{expected_type}'."
        )

    mapping_controllers = []
    for controller in [child for child in list(root) if _local_tag(child) == "controller"]:
        mappings = _first_child(controller, "mappings")
        if mappings is not None and any(_local_tag(child) == "entry" for child in list(mappings)):
            mapping_controllers.append(controller)
    if len(mapping_controllers) != 1:
        raise ValueError(
            f"Cemu controller{player - 1}.xml must contain exactly one mapping-bearing controller."
        )

    controller = mapping_controllers[0]
    api_node = _first_child(controller, "api")
    uuid_node = _first_child(controller, "uuid")
    display_node = _first_child(controller, "display_name")
    if api_node is None or _clean_text(api_node.text) != "XInput":
        raise ValueError(f"Cemu controller{player - 1}.xml must use a native XInput controller.")
    if uuid_node is None or display_node is None:
        raise ValueError(f"Cemu controller{player - 1}.xml is missing uuid or display_name binding evidence.")
    raw_slot = _clean_text(uuid_node.text)
    if raw_slot is None or not raw_slot.isdigit() or int(raw_slot) not in range(4):
        raise ValueError(f"Cemu controller{player - 1}.xml has an invalid XInput slot.")
    slot = int(raw_slot)
    expected_display = f"Controller {slot + 1}"
    if _clean_text(display_node.text) != expected_display:
        raise ValueError(f"Cemu controller{player - 1}.xml has inconsistent XInput display evidence.")

    mappings = _first_child(controller, "mappings")
    mapping_ids: List[str] = []
    assert mappings is not None
    for entry in [child for child in list(mappings) if _local_tag(child) == "entry"]:
        mapping_node = _first_child(entry, "mapping")
        button_node = _first_child(entry, "button")
        mapping_id = _clean_text(mapping_node.text if mapping_node is not None else None)
        button_value = _clean_text(button_node.text if button_node is not None else None)
        if mapping_id is None or button_value is None:
            raise ValueError(f"Cemu controller{player - 1}.xml contains an incomplete native mapping entry.")
        mapping_ids.append(mapping_id)
    required_ids = set(CEMU_EMULATED_CONTROLLER_ID_TO_CONTROL)
    if len(mapping_ids) != len(set(mapping_ids)) or set(mapping_ids) != required_ids:
        raise ValueError(
            f"Cemu controller{player - 1}.xml must expose the exact 24 native mapping IDs."
        )

    return {
        "profile_type": expected_type,
        "mapping_count": len(mapping_ids),
        "current_binding": {
            "api": "XInput",
            "slot": slot,
            "uuid": str(slot),
            "display_name": expected_display,
        },
    }


def _validated_pair_binding(mapping_intent: Mapping[str, Any], player: int) -> Dict[str, Any]:
    players = mapping_intent.get("players")
    if not isinstance(players, list) or len(players) != 1:
        raise ValueError(f"Cemu Player {player} intent must contain exactly one player mapping.")
    player_mapping = players[0]
    if not isinstance(player_mapping, Mapping) or player_mapping.get("player_index") != player:
        raise ValueError(f"Cemu Player {player} intent does not match its selected native profile.")

    binding = mapping_intent.get("controller_binding")
    if not isinstance(binding, Mapping):
        raise ValueError(f"Cemu Player {player} requires a server-resolved live controller binding.")
    raw_slot = binding.get("slot")
    if isinstance(raw_slot, bool) or not isinstance(raw_slot, int) or raw_slot not in range(4):
        raise ValueError(f"Cemu Player {player} requires a valid XInput slot from the live scan.")
    if binding.get("api") != "XInput" or binding.get("source") != "live_device_scan":
        raise ValueError(f"Cemu Player {player} binding must come from the server live device scan.")
    if binding.get("connected") is not True:
        raise ValueError(f"Cemu Player {player} binding must be currently connected.")
    return {
        "api": "XInput",
        "slot": raw_slot,
        "uuid": str(raw_slot),
        "display_name": f"Controller {raw_slot + 1}",
        "source": "live_device_scan",
        "connected": True,
    }


def _preserve_xml_envelope(original_xml: str, proposed_xml: str) -> str:
    """Preserve declaration, newline style, and terminal newline for pair previews."""

    declaration_match = re.match(r"^(\ufeff?<\?xml[^>]+\?>)(?:\r?\n)?", original_xml)
    declaration = declaration_match.group(1) if declaration_match else ""
    newline = "\r\n" if "\r\n" in original_xml else "\n"
    body = proposed_xml.rstrip("\r\n").replace("\r\n", "\n")
    if newline == "\r\n":
        body = body.replace("\n", "\r\n")
    if declaration:
        body = f"{declaration}{newline}{body}"
    if original_xml.endswith(("\n", "\r")):
        body += newline
    return body


def _native_mapping_coverage(
    desired_values: Mapping[str, Mapping[str, str]],
    existing_controls: Mapping[str, List[Dict[str, Any]]],
) -> Dict[str, Any]:
    required = set(CEMU_126_XINPUT_INPUT_IDS)
    desired = set(desired_values)
    existing = set(existing_controls)
    mapped = required & desired & existing
    missing_from_intent = sorted(required - desired)
    missing_from_profile_xml = sorted(required - existing)
    return {
        "required_count": len(required),
        "mapped_count": len(mapped),
        "required_controls": sorted(required),
        "mapped_controls": sorted(mapped),
        "missing_from_intent": missing_from_intent,
        "missing_from_profile_xml": missing_from_profile_xml,
        "guide_home_policy": "reserved_for_arcade_assistant_shell",
        "complete": not missing_from_intent and not missing_from_profile_xml,
    }


def _desired_cemu_values(
    mapping_intent: Mapping[str, Any],
    warnings: List[Dict[str, str]],
    *,
    native_xinput: bool = False,
) -> Dict[str, Dict[str, str]]:
    direct_values = _direct_cemu_values(mapping_intent, warnings)
    if direct_values:
        return direct_values

    if native_xinput:
        return _native_xinput_cemu_values(mapping_intent, warnings)

    _validate_canonical_mapping(mapping_intent)
    player = _player_one(mapping_intent)
    if player is None:
        warnings.append(
            _warning(
                "canonical_mapping",
                "missing_player_one",
                "No Player 1 mapping was present; Cemu profile preview made no mapping changes.",
            )
        )
        return {}
    if player.get("mapping_status") == "missing_mappings":
        warnings.append(
            _warning(
                "canonical_mapping",
                "missing_mappings",
                "Player 1 mapping_status is missing_mappings; Cemu profile preview made no mapping changes.",
            )
        )
        return {}

    desired: Dict[str, Dict[str, str]] = {}
    for canonical_key, cemu_control in CANONICAL_TO_CEMU_CONTROL.items():
        control = _canonical_control(player, canonical_key)
        if not control:
            continue
        rendered_value = _render_canonical_control_value(canonical_key, control, warnings)
        if rendered_value is None:
            continue
        desired[cemu_control] = {
            "canonical_key": canonical_key,
            "cemu_control": cemu_control,
            "proposed_value": rendered_value,
        }

    for cemu_control, canonical_keys in CEMU_TRIGGER_CONTROLS.items():
        trigger_value = _first_renderable_trigger_value(player, cemu_control, canonical_keys, warnings)
        if trigger_value is not None:
            desired[cemu_control] = trigger_value

    if _canonical_control(player, "guide"):
        warnings.append(
            _warning(
                "canonical_mapping",
                "guide_omitted",
                "Canonical guide control is present but has no confirmed Cemu controllerProfile mapping in this renderer.",
            )
        )

    return desired


def _has_direct_cemu_values(mapping_intent: Mapping[str, Any]) -> bool:
    controls = mapping_intent.get("cemu_controls")
    if not isinstance(controls, Mapping):
        controls = mapping_intent.get("controls")
    return isinstance(controls, Mapping) and bool(controls)


def _native_xinput_cemu_values(
    mapping_intent: Mapping[str, Any],
    warnings: List[Dict[str, str]],
) -> Dict[str, Dict[str, str]]:
    """Build the complete native Cemu 1.26.2 XInput mapping.

    The canonical mapping is the authority for whether every physical control
    was actually captured. Cemu's own fixed XInput identifiers are the
    authority for serialization.
    """

    _validate_canonical_mapping(mapping_intent)
    player = _player_one(mapping_intent)
    if player is None or player.get("mapping_status") == "missing_mappings":
        warnings.append(
            _warning(
                "canonical_mapping",
                "incomplete_required_mapping",
                "Player 1 has no complete saved mapping; Cemu configuration was refused.",
            )
        )
        return {}

    desired: Dict[str, Dict[str, str]] = {}
    missing_sources: List[str] = []
    for cemu_control, canonical_keys in CEMU_NATIVE_SOURCE_CONTROLS.items():
        canonical_key = next(
            (key for key in canonical_keys if _usable_canonical_control(_canonical_control(player, key))),
            None,
        )
        if canonical_key is None:
            missing_sources.append("/".join(canonical_keys))
            continue
        desired[cemu_control] = {
            "canonical_key": canonical_key,
            "cemu_control": cemu_control,
            "proposed_value": CEMU_126_XINPUT_INPUT_IDS[cemu_control],
        }

    if missing_sources:
        warnings.append(
            _warning(
                "canonical_mapping",
                "incomplete_required_mapping",
                "Cemu requires a complete 24-control XInput map; missing saved inputs: "
                + ", ".join(sorted(set(missing_sources))),
            )
        )

    if _canonical_control(player, "guide"):
        warnings.append(
            _warning(
                "canonical_mapping",
                "guide_omitted",
                "Guide/Home remains reserved for the Arcade Assistant shell and is not written to Cemu.",
            )
        )
    return desired


def _usable_canonical_control(control: Mapping[str, Any]) -> bool:
    input_kind = control.get("input_kind")
    if input_kind in {"button", "digital_button"}:
        return _index_text(control.get("button_index")) is not None
    if input_kind == "axis":
        return _index_text(control.get("axis_index")) is not None
    if input_kind == "hat":
        return _index_text(control.get("hat_index")) is not None and bool(
            control.get("hat_direction") or control.get("direction")
        )
    if input_kind == "derived_from_axis":
        return bool(control.get("source_trigger"))
    return False


def _direct_cemu_values(
    mapping_intent: Mapping[str, Any],
    warnings: List[Dict[str, str]],
) -> Dict[str, Dict[str, str]]:
    controls = mapping_intent.get("cemu_controls")
    if not isinstance(controls, Mapping):
        controls = mapping_intent.get("controls")
    if not isinstance(controls, Mapping):
        return {}

    desired: Dict[str, Dict[str, str]] = {}
    for raw_control_name, raw_value in controls.items():
        cemu_control = CONTROL_NAME_LOOKUP.get(_normalize_name(str(raw_control_name)))
        if cemu_control is None:
            warnings.append(
                _warning(
                    "structured_intent",
                    "unknown_cemu_control",
                    f"Structured Cemu control '{raw_control_name}' is not in the known preview mapping table.",
                )
            )
            continue
        if not isinstance(raw_value, str) or not raw_value.strip():
            warnings.append(
                _warning(
                    "structured_intent",
                    "unsupported_cemu_value",
                    f"Structured Cemu control '{raw_control_name}' value must be a non-empty string.",
                )
            )
            continue
        desired[cemu_control] = {
            "canonical_key": "structured_cemu_control",
            "cemu_control": cemu_control,
            "proposed_value": raw_value.strip(),
        }
    return desired


def _validate_canonical_mapping(mapping_intent: Mapping[str, Any]) -> None:
    if mapping_intent.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("mapping_intent.schema_version must be '1.0.0'")
    if mapping_intent.get("mapping_kind") != MAPPING_KIND:
        raise ValueError("mapping_intent.mapping_kind must be 'wizard_gamepad'")


def _player_one(mapping_intent: Mapping[str, Any]) -> Optional[Mapping[str, Any]]:
    players = mapping_intent.get("players")
    if not isinstance(players, list):
        return None
    for player in players:
        if isinstance(player, Mapping) and player.get("player_index") == 1:
            return player
    for player in players:
        if isinstance(player, Mapping):
            return player
    return None


def _canonical_control(
    player: Mapping[str, Any],
    canonical_key: str,
) -> Mapping[str, Any]:
    for group_name in ("digital_controls", "dpad", "analog_controls", "triggers"):
        group = player.get(group_name)
        if isinstance(group, Mapping):
            control = group.get(canonical_key)
            if isinstance(control, Mapping):
                return control
    return {}


def _render_canonical_control_value(
    canonical_key: str,
    control: Mapping[str, Any],
    warnings: List[Dict[str, str]],
) -> Optional[str]:
    input_kind = control.get("input_kind")
    if input_kind in {"button", "digital_button"}:
        button_index = _index_text(control.get("button_index"))
        if button_index is None:
            warnings.append(_missing_value_warning(canonical_key, "button_index"))
            return None
        return f"button_{button_index}"

    if input_kind == "axis":
        axis_index = _index_text(control.get("axis_index"))
        if axis_index is None:
            warnings.append(_missing_value_warning(canonical_key, "axis_index"))
            return None
        return f"axis_{axis_index}"

    if input_kind == "hat":
        warnings.append(
            _warning(
                "canonical_mapping",
                "hat_dpad_omitted",
                f"{canonical_key} uses a hat input; this Cemu XML renderer will not guess hat syntax.",
            )
        )
        return None

    if input_kind == "derived_from_axis":
        source_trigger = control.get("source_trigger")
        warnings.append(
            _warning(
                "canonical_mapping",
                "derived_digital_control_omitted",
                f"{canonical_key} is derived from {source_trigger or 'an axis'} and is not rendered as a separate Cemu button.",
            )
        )
        return None

    warnings.append(
        _warning(
            "canonical_mapping",
            "unsupported_input_kind",
            f"{canonical_key} input_kind '{input_kind}' is not supported by the Cemu XML renderer.",
        )
    )
    return None


def _first_renderable_trigger_value(
    player: Mapping[str, Any],
    cemu_control: str,
    canonical_keys: Tuple[str, str],
    warnings: List[Dict[str, str]],
) -> Optional[Dict[str, str]]:
    deferred_warnings: List[Dict[str, str]] = []
    for canonical_key in canonical_keys:
        control = _canonical_control(player, canonical_key)
        if not control:
            continue
        before_count = len(warnings)
        rendered_value = _render_canonical_control_value(canonical_key, control, warnings)
        if rendered_value is not None:
            del warnings[before_count:]
            return {
                "canonical_key": canonical_key,
                "cemu_control": cemu_control,
                "proposed_value": rendered_value,
            }
        deferred_warnings.extend(warnings[before_count:])
        del warnings[before_count:]
    warnings.extend(deferred_warnings)
    return None


def _index_text(value: Any) -> Optional[str]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str) and value.strip().isdigit():
        return str(int(value.strip()))
    return None


def _missing_value_warning(canonical_key: str, value_name: str) -> Dict[str, str]:
    return _warning(
        "canonical_mapping",
        "missing_control_value",
        f"{canonical_key} has no usable {value_name} and was omitted.",
    )


def _existing_cemu_controls(root: ET.Element) -> Dict[str, List[Dict[str, Any]]]:
    controls: Dict[str, List[Dict[str, Any]]] = {}
    for element, path in _walk_elements(root):
        if element is root or list(element):
            continue
        cemu_control = _known_cemu_control_name(element)
        if cemu_control is None:
            continue
        storage_name, current_value = _mapping_value_storage(element)
        controls.setdefault(cemu_control, []).append(
            {
                "element": element,
                "path": path,
                "storage_name": storage_name,
                "current_value": current_value,
            }
        )
    return controls


def _existing_emulated_controller_controls(
    root: ET.Element,
    warnings: List[Dict[str, str]],
) -> Dict[str, List[Dict[str, Any]]]:
    controls: Dict[str, List[Dict[str, Any]]] = {}
    path_by_id = {id(element): path for element, path in _walk_elements(root)}
    controller = _emulated_controller_with_mappings(root)
    if controller is None:
        warnings.append(
            _warning(
                "xml_edit",
                "missing_emulated_controller_mappings",
                "No Cemu emulated_controller/controller/mappings entries were available to update.",
            )
        )
        return controls

    mappings = _first_child(controller, "mappings")
    if mappings is None:
        return controls

    for entry in [child for child in list(mappings) if _local_tag(child) == "entry"]:
        mapping_node = _first_child(entry, "mapping")
        button_node = _first_child(entry, "button")
        mapping_id = _clean_text(mapping_node.text if mapping_node is not None else None)
        if mapping_id is None:
            warnings.append(
                _warning(
                    "xml_edit",
                    "missing_emulated_mapping_id",
                    "A Cemu emulated_controller mapping entry had no mapping id and was skipped.",
                )
            )
            continue
        cemu_control = CEMU_EMULATED_CONTROLLER_ID_TO_CONTROL.get(mapping_id)
        if cemu_control is None:
            continue
        if button_node is None:
            warnings.append(
                _warning(
                    "xml_edit",
                    "missing_emulated_button_value",
                    f"Cemu emulated_controller mapping id {mapping_id} has no button value to update.",
                )
            )
            continue
        controls.setdefault(cemu_control, []).append(
            {
                "element": button_node,
                "path": path_by_id.get(id(button_node), f"{path_by_id.get(id(entry), 'emulated_controller')}/button[1]"),
                "storage_name": TEXT_VALUE,
                "current_value": _clean_text(button_node.text) or "",
                "value_style": "emulated_controller_button_id",
            }
        )

    return controls


def _emulated_controller_with_mappings(root: ET.Element) -> Optional[ET.Element]:
    for controller in [child for child in list(root) if _local_tag(child) == "controller"]:
        mappings = _first_child(controller, "mappings")
        if mappings is None:
            continue
        if any(_local_tag(child) == "entry" for child in list(mappings)):
            return controller
    return None


def _migrate_reserved_home_mapping_entry(root: ET.Element) -> List[Dict[str, str]]:
    """Convert the obsolete id-11 slot to Cemu 1.26.2's missing id 25.

    The installed controller0.xml was created with the old contiguous 1..24
    interpretation. Cemu 1.26.2 reserves id 11 for Home and uses id 25 for
    RightStickRight, as proven by Cemu's own controller1.xml. Reusing that one
    existing entry preserves the XML shape while completing the native schema.
    """

    controller = _emulated_controller_with_mappings(root)
    if controller is None:
        return []
    mappings = _first_child(controller, "mappings")
    if mappings is None:
        return []
    entries = [child for child in list(mappings) if _local_tag(child) == "entry"]
    ids = {
        _clean_text(mapping.text)
        for entry in entries
        if (mapping := _first_child(entry, "mapping")) is not None
    }
    if "25" in ids or "11" not in ids:
        return []
    path_by_id = {id(element): path for element, path in _walk_elements(root)}
    for entry in entries:
        mapping_node = _first_child(entry, "mapping")
        if mapping_node is None or _clean_text(mapping_node.text) != "11":
            continue
        mapping_node.text = "25"
        return [
            {
                "canonical_key": "right_stick_x",
                "cemu_control": "RightStickRightMappingId",
                "path": path_by_id.get(id(mapping_node), "emulated_controller/controller/mappings/entry/mapping"),
                "current_value": "11",
                "proposed_value": "25",
            }
        ]
    return []


def _apply_native_controller_binding(
    root: ET.Element,
    mapping_intent: Mapping[str, Any],
    warnings: List[Dict[str, str]],
) -> List[Dict[str, str]]:
    binding = mapping_intent.get("controller_binding")
    if binding is None:
        return []
    if not isinstance(binding, Mapping):
        warnings.append(
            _warning(
                "controller_binding",
                "controller_binding_invalid",
                "Cemu controller binding must be a structured backend mapping.",
            )
        )
        return []

    api = str(binding.get("api") or "").strip()
    raw_slot = binding.get("slot")
    try:
        slot = int(raw_slot)
    except (TypeError, ValueError):
        slot = -1
    if api != "XInput" or slot not in range(4):
        warnings.append(
            _warning(
                "controller_binding",
                "controller_binding_unverified",
                "Cemu requires a verified XInput controller slot from the live device scan.",
            )
        )
        return []

    controller = _emulated_controller_with_mappings(root)
    if controller is None:
        warnings.append(
            _warning(
                "controller_binding",
                "controller_binding_target_missing",
                "Cemu's native controller node is missing, so its physical binding cannot be updated safely.",
            )
        )
        return []
    api_node = _first_child(controller, "api")
    uuid_node = _first_child(controller, "uuid")
    display_name_node = _first_child(controller, "display_name")
    if api_node is None or _clean_text(api_node.text) != "XInput" or uuid_node is None or display_name_node is None:
        warnings.append(
            _warning(
                "controller_binding",
                "controller_binding_target_unsupported",
                "Cemu's native controller node is not an editable XInput binding with uuid and display_name fields.",
            )
        )
        return []

    path_by_id = {id(element): path for element, path in _walk_elements(root)}
    changes: List[Dict[str, str]] = []
    desired = (
        (uuid_node, "ControllerUuid", str(slot)),
        (display_name_node, "ControllerDisplayName", f"Controller {slot + 1}"),
    )
    for element, control_name, proposed_value in desired:
        current_value = _clean_text(element.text) or ""
        if current_value == proposed_value:
            continue
        element.text = proposed_value
        changes.append(
            {
                "canonical_key": "controller_binding",
                "cemu_control": control_name,
                "path": path_by_id.get(id(element), f"emulated_controller/controller/{control_name}"),
                "current_value": current_value,
                "proposed_value": proposed_value,
            }
        )
    return changes


def _remove_stale_wizard_snapshot_nodes(
    root: ET.Element,
    warnings: List[Dict[str, str]],
) -> set[str]:
    removed_paths: set[str] = set()
    path_by_id = {id(element): path for element, path in _walk_elements(root)}
    for child in list(root):
        tag = _local_tag(child)
        stale_wizard_node = tag == "cemu_preview" or (
            STALE_WIZARD_CONTROLLER_TAG.fullmatch(tag) is not None
            and _contains_wizard_snapshot_payload(child)
        )
        if not stale_wizard_node:
            continue
        removed_paths.add(path_by_id.get(id(child), f"{_local_tag(root)}/{tag}"))
        root.remove(child)

    if removed_paths:
        warnings.append(
            _warning(
                "xml_edit",
                "stale_wizard_snapshot_removed",
                "Removed stale Wizard snapshot nodes embedded in Cemu's native emulated_controller XML.",
            )
        )
    return removed_paths


def _contains_wizard_snapshot_payload(element: ET.Element) -> bool:
    text = " ".join(_clean_text(value) or "" for value in element.itertext())
    normalized = _normalize_name(text)
    return (
        "wizardsnapshotmapping" in normalized
        or "cemucontrollerprofileliveintent" in normalized
        or "livewriteauthoritycemu" in normalized
    )


def _apply_existing_mapping_values(
    *,
    existing_controls: Mapping[str, List[Dict[str, Any]]],
    desired_values: Mapping[str, Mapping[str, str]],
    warnings: List[Dict[str, str]],
) -> List[Dict[str, str]]:
    changed_controls: List[Dict[str, str]] = []
    for cemu_control in sorted(desired_values):
        matches = existing_controls.get(cemu_control) or []
        if not matches:
            continue
        if len(matches) > 1:
            warnings.append(
                _warning(
                    "xml_edit",
                    "duplicate_cemu_control",
                    f"Multiple existing nodes matched {cemu_control}; no edit was made for that control.",
                )
            )
            continue

        match = matches[0]
        storage_name = match["storage_name"]
        if storage_name is None:
            warnings.append(
                _warning(
                    "xml_edit",
                    "missing_value_storage",
                    f"Existing node for {cemu_control} has no text or value/input attribute to update.",
                )
            )
            continue

        desired = desired_values[cemu_control]
        proposed_value = _normalize_proposed_value_for_storage(
            cemu_control,
            match,
            str(desired["proposed_value"]),
            warnings,
        )
        if proposed_value is None:
            continue
        current_value = str(match["current_value"] or "")
        if proposed_value == current_value:
            continue

        element = match["element"]
        if storage_name == TEXT_VALUE:
            element.text = proposed_value
        else:
            element.set(storage_name, proposed_value)

        changed_controls.append(
            {
                "canonical_key": str(desired["canonical_key"]),
                "cemu_control": cemu_control,
                "path": str(match["path"]),
                "previous_value": current_value,
                "proposed_value": proposed_value,
            }
        )
    return changed_controls


def _normalize_proposed_value_for_storage(
    cemu_control: str,
    match: Mapping[str, Any],
    raw_value: str,
    warnings: List[Dict[str, str]],
) -> Optional[str]:
    value = raw_value.strip()
    if match.get("value_style") != "emulated_controller_button_id":
        return value
    if value.startswith("button_") and value[len("button_"):].isdigit():
        return str(int(value[len("button_"):]))
    if value.isdigit():
        return str(int(value))
    warnings.append(
        _warning(
            "xml_edit",
            "unsupported_emulated_controller_value",
            f"Cemu emulated_controller control {cemu_control} requires a numeric button id; got '{raw_value}'.",
        )
    )
    return None


def _warn_for_desired_values_without_existing_nodes(
    desired_values: Mapping[str, Mapping[str, str]],
    existing_controls: Mapping[str, List[Dict[str, Any]]],
    warnings: List[Dict[str, str]],
) -> None:
    for cemu_control in sorted(desired_values):
        if cemu_control in existing_controls:
            continue
        canonical_key = desired_values[cemu_control].get("canonical_key")
        warnings.append(
            _warning(
                "xml_edit",
                "missing_existing_cemu_node",
                (
                    f"No existing Cemu mapping node named {cemu_control} was present; "
                    f"{canonical_key} was not added."
                ),
            )
        )


def _known_cemu_control_name(element: ET.Element) -> Optional[str]:
    candidate_names = [_local_tag(element)]
    for attribute_name in ("name", "id", "control", "button", "key", "axis"):
        value = element.attrib.get(attribute_name)
        if value:
            candidate_names.append(value)

    for candidate_name in candidate_names:
        cemu_control = CONTROL_NAME_LOOKUP.get(_normalize_name(str(candidate_name)))
        if cemu_control is not None:
            return cemu_control
    return None


def _mapping_value_storage(element: ET.Element) -> Tuple[Optional[str], Optional[str]]:
    text = _clean_text(element.text)
    if text:
        return TEXT_VALUE, text
    for attribute_name in ATTRIBUTE_VALUE_NAMES:
        value = element.attrib.get(attribute_name)
        if value is not None and value.strip():
            return attribute_name, value.strip()
    return None, None


def _validate_proposed_output(
    *,
    current_profile_xml_text: str,
    current_root: ET.Element,
    proposed_xml_text: str,
    changed_paths: set[str],
    allowed_removed_unknown_path_prefixes: Optional[set[str]] = None,
) -> Dict[str, Any]:
    warnings: List[Dict[str, str]] = []
    proposed_root, parse_error = _parse_xml(proposed_xml_text)
    parser_result = parse_cemu_controller_profile_xml_text(proposed_xml_text)

    root_tag = _local_tag(proposed_root) if proposed_root is not None else None
    parse_success = proposed_root is not None
    root_is_controller_profile = root_tag == "controllerProfile"
    root_is_emulated_controller = root_tag == "emulated_controller"
    root_is_supported_cemu_profile = root_tag in SUPPORTED_CEMU_PROFILE_ROOTS
    untouched_known_nodes_present = False
    unknown_nodes_preserved = False
    unknown_attributes_preserved = False
    unknown_text_values_preserved = False

    if proposed_root is not None:
        allowed_prefixes = allowed_removed_unknown_path_prefixes or set()
        untouched_known_nodes_present = _without_allowed_removed_paths(
            _known_untouched_signatures(current_root, changed_paths),
            allowed_prefixes,
        ) <= _known_untouched_signatures(proposed_root, changed_paths)
        current_unknown = _unknown_element_signatures(current_root)
        proposed_unknown = _unknown_element_signatures(proposed_root)
        unknown_nodes_preserved = _without_allowed_removed_paths(
            current_unknown["nodes"],
            allowed_prefixes,
        ) <= proposed_unknown["nodes"]
        current_attributes = _preserved_attribute_signatures(
            current_root,
            changed_paths,
        )
        unknown_attributes_preserved = _without_allowed_removed_paths(
            current_attributes,
            allowed_prefixes,
        ) <= _preserved_attribute_signatures(proposed_root, changed_paths)
        unknown_text_values_preserved = _without_allowed_removed_paths(
            _without_exact_paths(current_unknown["text_values"], changed_paths),
            allowed_prefixes,
        ) <= proposed_unknown["text_values"]

    introduced_paths = sorted(
        _absolute_path_matches(proposed_xml_text) - _absolute_path_matches(current_profile_xml_text)
    )
    confirmation_phrase_present = CONFIRMATION_PATTERN.search(proposed_xml_text) is not None
    live_write_authority_claimed = _claims_live_write_authority(proposed_xml_text)

    if not parse_success:
        warnings.append(_warning("parse_validation", "proposed_xml_parse_error", parse_error or "Proposed XML did not parse."))
    if not root_is_supported_cemu_profile:
        warnings.append(_warning("parse_validation", "root_not_supported_cemu_profile", "Proposed XML root tag is not a supported Cemu controller profile root."))
    if not untouched_known_nodes_present:
        warnings.append(_warning("parse_validation", "known_untouched_nodes_missing", "One or more known untouched mapping nodes were not preserved."))
    if not unknown_nodes_preserved:
        warnings.append(_warning("parse_validation", "unknown_nodes_missing", "One or more unknown Cemu-specific XML nodes were not preserved."))
    if not unknown_attributes_preserved:
        warnings.append(_warning("parse_validation", "unknown_attributes_missing", "One or more unknown XML attributes were not preserved."))
    if not unknown_text_values_preserved:
        warnings.append(_warning("parse_validation", "unknown_text_values_missing", "One or more unknown XML text values were not preserved."))
    if introduced_paths:
        warnings.append(_warning("parse_validation", "absolute_paths_introduced", "Proposed XML introduced absolute path text."))
    if confirmation_phrase_present:
        warnings.append(_warning("parse_validation", "confirmation_phrase_present", "Proposed XML contains an operator confirmation phrase pattern."))
    if live_write_authority_claimed:
        warnings.append(_warning("parse_validation", "live_write_authority_claimed", "Proposed XML claims live-write authority."))

    valid = (
        parse_success
        and root_is_supported_cemu_profile
        and parser_result.get("parse_success") is True
        and untouched_known_nodes_present
        and unknown_nodes_preserved
        and unknown_attributes_preserved
        and unknown_text_values_preserved
        and not introduced_paths
        and not confirmation_phrase_present
        and not live_write_authority_claimed
    )
    return {
        "valid": valid,
        "parse_success": parse_success,
        "parse_error": parse_error,
        "root_tag": root_tag,
        "root_is_controller_profile": root_is_controller_profile,
        "root_is_emulated_controller": root_is_emulated_controller,
        "root_is_supported_cemu_profile": root_is_supported_cemu_profile,
        "existing_parser_parse_success": parser_result.get("parse_success") is True,
        "existing_parser_status": parser_result.get("status"),
        "known_untouched_nodes_present": untouched_known_nodes_present,
        "unknown_nodes_preserved": unknown_nodes_preserved,
        "unknown_attributes_preserved": unknown_attributes_preserved,
        "unknown_text_values_preserved": unknown_text_values_preserved,
        "absolute_paths_introduced": bool(introduced_paths),
        "introduced_absolute_paths": introduced_paths,
        "confirmation_phrase_present": confirmation_phrase_present,
        "live_write_authority_claimed": live_write_authority_claimed,
        "warnings": warnings,
    }


def _empty_parse_validation(parse_error: Optional[str]) -> Dict[str, Any]:
    return {
        "valid": False,
        "parse_success": False,
        "parse_error": parse_error,
        "root_tag": None,
        "root_is_controller_profile": False,
        "root_is_emulated_controller": False,
        "root_is_supported_cemu_profile": False,
        "existing_parser_parse_success": False,
        "existing_parser_status": "parse_error",
        "known_untouched_nodes_present": False,
        "unknown_nodes_preserved": False,
        "unknown_attributes_preserved": False,
        "unknown_text_values_preserved": False,
        "absolute_paths_introduced": False,
        "introduced_absolute_paths": [],
        "confirmation_phrase_present": False,
        "live_write_authority_claimed": False,
        "warnings": [],
    }


def _known_untouched_signatures(root: ET.Element, changed_paths: set[str]) -> set[Tuple[str, str, str]]:
    signatures: set[Tuple[str, str, str]] = set()
    for element, path in _walk_elements(root):
        cemu_control = _known_cemu_control_name(element)
        if cemu_control is None or path in changed_paths:
            continue
        signatures.add((path, _local_tag(element), cemu_control))
    return signatures


def _unknown_element_signatures(root: ET.Element) -> Dict[str, set[Tuple[str, ...]]]:
    nodes: set[Tuple[str, ...]] = set()
    attributes: set[Tuple[str, ...]] = set()
    text_values: set[Tuple[str, ...]] = set()

    for element, path in _walk_elements(root):
        if element is root or _known_cemu_control_name(element) is not None:
            continue
        nodes.add((path, _local_tag(element)))
        for name, value in element.attrib.items():
            attributes.add((path, name, value))
        text = _clean_text(element.text)
        if text:
            text_values.add((path, text))

    return {
        "nodes": nodes,
        "attributes": attributes,
        "text_values": text_values,
    }


def _preserved_attribute_signatures(root: ET.Element, changed_paths: set[str]) -> set[Tuple[str, str, str]]:
    signatures: set[Tuple[str, str, str]] = set()
    for element, path in _walk_elements(root):
        storage_name, _current_value = _mapping_value_storage(element)
        for name, value in element.attrib.items():
            if path in changed_paths and name == storage_name:
                continue
            signatures.add((path, name, value))
    return signatures


def _without_allowed_removed_paths(
    signatures: set[Tuple[str, ...]],
    allowed_prefixes: set[str],
) -> set[Tuple[str, ...]]:
    if not allowed_prefixes:
        return signatures
    return {
        signature
        for signature in signatures
        if not any(signature[0].startswith(prefix) for prefix in allowed_prefixes)
    }


def _without_exact_paths(
    signatures: set[Tuple[str, ...]],
    paths: set[str],
) -> set[Tuple[str, ...]]:
    if not paths:
        return signatures
    return {signature for signature in signatures if signature[0] not in paths}


def _absolute_path_matches(text: str) -> set[str]:
    return set(ABSOLUTE_PATH_PATTERN.findall(text))


def _claims_live_write_authority(text: str) -> bool:
    compact = _normalize_name(text)
    if "livewriteauthoritynone" in compact:
        return False
    return "livewriteauthority" in compact and "none" not in compact


def _parse_xml(xml_text: str) -> Tuple[Optional[ET.Element], Optional[str]]:
    if not xml_text.strip():
        return None, "XML text is empty."
    try:
        return ET.fromstring(xml_text), None
    except ET.ParseError as exc:
        return None, f"Malformed XML: {exc}."


def _serialize_xml(root: ET.Element) -> str:
    return ET.tostring(root, encoding="unicode", short_empty_elements=True)


def _walk_elements(root: ET.Element) -> List[Tuple[ET.Element, str]]:
    walked: List[Tuple[ET.Element, str]] = []

    def walk(element: ET.Element, path: str) -> None:
        walked.append((element, path))
        child_counts: Dict[str, int] = {}
        for child in list(element):
            child_tag = _local_tag(child)
            child_counts[child_tag] = child_counts.get(child_tag, 0) + 1
            walk(child, f"{path}/{child_tag}[{child_counts[child_tag]}]")

    walk(root, _local_tag(root))
    return walked


def _first_child(element: ET.Element, tag_name: str) -> Optional[ET.Element]:
    for child in list(element):
        if _local_tag(child) == tag_name:
            return child
    return None


def _selected_profile_id(
    mapping_intent: Mapping[str, Any],
    selected_profile_id: Optional[str],
) -> Optional[str]:
    if selected_profile_id:
        return selected_profile_id.strip() or None
    selected_profile = mapping_intent.get("selected_profile")
    if isinstance(selected_profile, Mapping):
        profile_id = selected_profile.get("profile_id")
        if profile_id not in (None, ""):
            return str(profile_id).strip() or None
    return None


def _result(
    *,
    status: str,
    selected_profile_id: Optional[str],
    proposed_xml_text: str,
    changed_controls: List[Dict[str, str]],
    warnings: List[Dict[str, str]],
    parse_validation: Mapping[str, Any],
    mapping_coverage: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    proposed_hash = hashlib.sha256(proposed_xml_text.encode("utf-8")).hexdigest()
    return {
        "status": status,
        "emulator": "cemu",
        "preview_kind": PREVIEW_KIND,
        "source_schema_version": SCHEMA_VERSION,
        "mapping_kind": MAPPING_KIND,
        "live_write_authority": "none",
        "renderer_scope": "preview_only",
        "source": "backend_generated",
        "frontend_xml_allowed": False,
        "selected_profile_id": selected_profile_id,
        "proposed_xml_text": proposed_xml_text,
        "proposed_hash": proposed_hash,
        "changed_keys": [change["cemu_control"] for change in changed_controls],
        "changed_controls": changed_controls,
        "warnings": warnings,
        "parse_validation": dict(parse_validation),
        "mapping_coverage": dict(mapping_coverage) if mapping_coverage is not None else None,
        "safety": _safety_metadata(),
        "provenance": _provenance_metadata(),
    }


def _safety_metadata() -> Dict[str, Any]:
    return {
        "live_write_authority": "none",
        "renderer_scope": "preview_only",
        "source": "backend_generated",
        "frontend_xml_allowed": False,
        "read_only": True,
        "pure_function": True,
        "reads_files": False,
        "writes_files": False,
        "writes_live_config": False,
        "creates_directories": False,
        "creates_backups": False,
        "applies_config": False,
        "restores_config": False,
        "route_exposed": False,
        "mutates_input_xml_tree_only": True,
        "rebuilds_profile_from_scratch": False,
    }


def _provenance_metadata() -> Dict[str, str]:
    return {
        "generated_by": RENDERER_ID,
        "parser_source": PARSER_ID,
        "renderer_scope": "preview_only",
        "source": "backend_generated",
        "live_write_authority": "none",
    }


def _warning(source: str, code: str, reason: str) -> Dict[str, str]:
    return {
        "source": source,
        "code": code,
        "reason": reason,
    }


def _clean_text(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _local_tag(element: ET.Element) -> str:
    tag = str(element.tag)
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag
