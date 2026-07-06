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
    "DPadUp": 11,
    "DPadDown": 12,
    "DPadLeft": 13,
    "DPadRight": 14,
    "ButtonLStick": 15,
    "ButtonRStick": 16,
}
CEMU_EMULATED_CONTROLLER_ID_TO_CONTROL = {
    str(mapping_id): control_name
    for control_name, mapping_id in CEMU_EMULATED_CONTROLLER_MAPPING_IDS.items()
}
SUPPORTED_CEMU_PROFILE_ROOTS = {"controllerProfile", "emulated_controller"}
STALE_WIZARD_CONTROLLER_TAG = re.compile(r"controller\d+\Z")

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

    desired_values = _desired_cemu_values(mapping_intent, warnings)
    selected_profile = _selected_profile_id(mapping_intent, selected_profile_id)
    existing_controls = (
        _existing_emulated_controller_controls(current_root, warnings)
        if root_tag == "emulated_controller"
        else _existing_cemu_controls(current_root)
    )
    changed_controls = _apply_existing_mapping_values(
        existing_controls=existing_controls,
        desired_values=desired_values,
        warnings=warnings,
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

    return _result(
        status=status,
        selected_profile_id=selected_profile,
        proposed_xml_text=proposed_xml_text,
        changed_controls=changed_controls,
        warnings=warnings,
        parse_validation=parse_validation,
    )


def _desired_cemu_values(
    mapping_intent: Mapping[str, Any],
    warnings: List[Dict[str, str]],
) -> Dict[str, Dict[str, str]]:
    direct_values = _direct_cemu_values(mapping_intent, warnings)
    if direct_values:
        return direct_values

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
