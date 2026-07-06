from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple


CEMU_EMULATOR_ID = "cemu"
CEMU_CONTROLLER_PROFILE_KIND = "controller_profile_xml"
CEMU_SETTINGS_KIND = "cemu_settings"
PARSER_SCHEMA_VERSION = "cemu_controller_parser.v1"
PARSER_ID = "cemu_controller_config_parser_v1"

PROFILE_NAME_TAGS = {"name", "profilename"}
PROFILE_IDENTIFIER_TAGS = {"id", "uuid", "guid", "profileid", "name", "profilename"}
PLAYER_INDEX_TAGS = {"player", "playerindex", "controllerindex", "index", "slot"}
CONTROLLER_NAME_TAGS = {"controllername", "displayname", "devicename"}
CONTROLLER_TYPE_TAGS = {"type", "controllertype", "emulatedcontrollertype"}
CONTROLLER_MODE_TAGS = {"mode", "controllermode"}
INPUT_API_TAGS = {"api", "inputapi", "inputprovider", "provider", "backend"}
INPUT_DEVICE_TAGS = {"device", "inputdevice", "displayname", "devicename"}

PROFILE_MAPPING_TAGS = {"button", "key", "axis", "stick", "mapping", "map", "entry", "motion"}
PROFILE_CONTAINER_TAGS = {"mappings", "mappinglist", "inputs", "input", "buttons", "axes"}
PROFILE_NUMERIC_SETTING_TAGS = {"deadzone", "range", "threshold", "sensitivity"}
PROFILE_KNOWN_TAGS = (
    PROFILE_NAME_TAGS
    | PROFILE_IDENTIFIER_TAGS
    | PLAYER_INDEX_TAGS
    | CONTROLLER_NAME_TAGS
    | CONTROLLER_TYPE_TAGS
    | CONTROLLER_MODE_TAGS
    | INPUT_API_TAGS
    | INPUT_DEVICE_TAGS
    | PROFILE_MAPPING_TAGS
    | PROFILE_CONTAINER_TAGS
    | PROFILE_NUMERIC_SETTING_TAGS
    | {"controllerprofile", "controller", "emulatedcontroller", "rumble", "motion"}
)

SETTINGS_RELEVANT_TAG_PARTS = ("input", "controller", "profile", "api", "device", "backend")
SETTINGS_KNOWN_TAGS = {
    "cemuconfig",
    "settings",
    "input",
    "inputs",
    "controller",
    "controllers",
    "controllerprofile",
    "controllerprofiles",
    "profile",
    "api",
    "backend",
    "device",
    "type",
    "mode",
    "name",
    "displayname",
}


def parse_cemu_settings_xml_text(xml_text: str) -> Dict[str, Any]:
    """Parse Cemu settings.xml text into a read-only controller summary."""

    _require_string(xml_text, "parse_cemu_settings_xml_text")
    root, status, parse_error = _parse_xml_text(xml_text)
    if root is None:
        return _settings_error_result(status, parse_error)

    source = "settings.xml"
    profile_references = _settings_profile_references(root)
    input_sections = _settings_input_sections(root)
    relevant_settings = _settings_relevant_nodes(root)
    unknown_fields = _unknown_settings_fields(root)
    warnings = _settings_warnings(source, profile_references, input_sections)

    return {
        "status": "parsed",
        "parse_success": True,
        "emulator": CEMU_EMULATOR_ID,
        "config_kind": CEMU_SETTINGS_KIND,
        "parser_schema_version": PARSER_SCHEMA_VERSION,
        "root_tag": _local_tag(root),
        "parse_error": None,
        "warnings": warnings,
        "profile_references": profile_references,
        "global_profile_references": _global_profile_references(profile_references),
        "input_sections": input_sections,
        "backend_nodes": _settings_backend_nodes(root),
        "relevant_settings": relevant_settings,
        "unknown_fields": unknown_fields,
        "unsupported_controller_related_nodes": _controller_related_unknown_nodes(unknown_fields),
        "raw_text_preserved": True,
        "raw_truth": _raw_truth(root),
        "safety": _safety_metadata(),
        "provenance": _provenance_metadata(),
    }


def parse_cemu_controller_profile_xml_text(
    xml_text: str,
    *,
    profile_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Parse one Cemu controllerProfiles/*.xml text into a read-only summary."""

    _require_string(xml_text, "parse_cemu_controller_profile_xml_text")
    if profile_name is not None and not isinstance(profile_name, str):
        raise TypeError("profile_name must be a string or None.")

    root, status, parse_error = _parse_xml_text(xml_text)
    if root is None:
        return _profile_error_result(status, parse_error, profile_name)

    profile = _controller_profile_summary(root, profile_name)
    mappings = _controller_profile_mappings(root)
    unknown_fields = _unknown_profile_fields(root)
    source = _profile_source(profile["profile_name"])
    warnings = _profile_warnings(source, mappings)

    return {
        "status": "parsed",
        "parse_success": True,
        "emulator": CEMU_EMULATOR_ID,
        "config_kind": CEMU_CONTROLLER_PROFILE_KIND,
        "parser_schema_version": PARSER_SCHEMA_VERSION,
        "profile_name": profile["profile_name"],
        "root_tag": _local_tag(root),
        "parse_error": None,
        "warnings": warnings,
        "profile": profile,
        "profile_identifiers": _profile_identifiers(root),
        "player_index": profile["player_index"],
        "mappings": mappings,
        "button_mappings": _mappings_by_type(mappings, "button"),
        "axis_mappings": _mappings_by_type(mappings, "axis"),
        "motion_mappings": _mappings_by_type(mappings, "motion"),
        "axis_fields": _axis_or_stick_fields(root),
        "deadzone_fields": _deadzone_fields(root),
        "unknown_fields": unknown_fields,
        "unsupported_mapping_nodes": unknown_fields,
        "raw_text_preserved": True,
        "raw_truth": _raw_truth(root),
        "safety": _safety_metadata(),
        "provenance": _provenance_metadata(),
    }


def parse_cemu_controller_config_texts(
    settings_xml_text: Optional[str],
    profile_xml_texts: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Parse settings.xml text plus zero or more controller profile XML texts."""

    settings_summary = None
    profile_summaries: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    if settings_xml_text is None:
        warnings.append(
            _warning(
                "settings.xml",
                "missing_settings_text",
                "No settings.xml text was provided.",
            )
        )
    else:
        settings_summary = parse_cemu_settings_xml_text(settings_xml_text)
        warnings.extend(_warnings_with_source(settings_summary, "settings.xml"))

    if profile_xml_texts is not None and not isinstance(profile_xml_texts, dict):
        raise TypeError("profile_xml_texts must be a dictionary of profile name to XML text.")

    for profile_name in sorted((profile_xml_texts or {}).keys()):
        profile_text = (profile_xml_texts or {})[profile_name]
        if not isinstance(profile_text, str):
            profile_summary = _profile_error_result(
                "type_error",
                f"Profile XML text for {profile_name} must be a string.",
                profile_name,
            )
        else:
            profile_summary = parse_cemu_controller_profile_xml_text(
                profile_text,
                profile_name=profile_name,
            )
        profile_summaries.append(profile_summary)
        warnings.extend(_warnings_with_source(profile_summary, _profile_source(profile_name)))

    parse_success = (
        settings_summary is not None
        and settings_summary.get("parse_success") is True
        and all(profile.get("parse_success") is True for profile in profile_summaries)
    )

    return {
        "status": "parsed" if parse_success else "partial_or_failed",
        "parse_success": parse_success,
        "emulator": CEMU_EMULATOR_ID,
        "parser_schema_version": PARSER_SCHEMA_VERSION,
        "settings": settings_summary,
        "profiles": profile_summaries,
        "profile_count": len(profile_summaries),
        "warnings": warnings,
        "safety": _safety_metadata(),
        "provenance": _provenance_metadata(),
    }


def parse_cemu_settings_xml(xml_text: str) -> Dict[str, Any]:
    """Compatibility wrapper for earlier read-only Cemu parser slices."""

    return parse_cemu_settings_xml_text(xml_text)


def parse_cemu_controller_profile_xml(xml_text: str) -> Dict[str, Any]:
    """Compatibility wrapper for earlier read-only Cemu parser slices."""

    return parse_cemu_controller_profile_xml_text(xml_text)


def _require_string(xml_text: Any, helper_name: str) -> None:
    if not isinstance(xml_text, str):
        raise TypeError(
            f"{helper_name} requires XML content as a string; "
            f"got {type(xml_text).__name__}."
        )


def _parse_xml_text(xml_text: str) -> Tuple[Optional[ET.Element], str, Optional[str]]:
    if not xml_text.strip():
        return None, "empty", "XML text is empty."

    try:
        return ET.fromstring(xml_text), "parsed", None
    except ET.ParseError as exc:
        return None, "parse_error", f"Malformed XML: {exc}."


def _settings_error_result(status: str, parse_error: Optional[str]) -> Dict[str, Any]:
    warning = _warning("settings.xml", status, parse_error or "Settings XML could not be parsed.")
    return {
        "status": status,
        "parse_success": False,
        "emulator": CEMU_EMULATOR_ID,
        "config_kind": CEMU_SETTINGS_KIND,
        "parser_schema_version": PARSER_SCHEMA_VERSION,
        "root_tag": None,
        "parse_error": parse_error,
        "warnings": [warning],
        "profile_references": [],
        "global_profile_references": [],
        "input_sections": [],
        "backend_nodes": [],
        "relevant_settings": [],
        "unknown_fields": [],
        "unsupported_controller_related_nodes": [],
        "raw_text_preserved": True,
        "safety": _safety_metadata(),
        "provenance": _provenance_metadata(),
    }


def _profile_error_result(
    status: str,
    parse_error: Optional[str],
    profile_name: Optional[str],
) -> Dict[str, Any]:
    source = _profile_source(profile_name)
    warning = _warning(source, status, parse_error or "Controller profile XML could not be parsed.")
    return {
        "status": status,
        "parse_success": False,
        "emulator": CEMU_EMULATOR_ID,
        "config_kind": CEMU_CONTROLLER_PROFILE_KIND,
        "parser_schema_version": PARSER_SCHEMA_VERSION,
        "profile_name": profile_name,
        "root_tag": None,
        "parse_error": parse_error,
        "warnings": [warning],
        "profile": {
            "profile_name": profile_name,
            "controller_name": None,
            "controller_type": None,
            "controller_mode": None,
            "input_api": None,
            "input_device": None,
            "player_index": None,
        },
        "profile_identifiers": [],
        "player_index": None,
        "mappings": [],
        "button_mappings": [],
        "axis_mappings": [],
        "motion_mappings": [],
        "axis_fields": [],
        "deadzone_fields": [],
        "unknown_fields": [],
        "unsupported_mapping_nodes": [],
        "raw_text_preserved": True,
        "safety": _safety_metadata(),
        "provenance": _provenance_metadata(),
    }


def _controller_profile_summary(
    root: ET.Element,
    fallback_profile_name: Optional[str],
) -> Dict[str, Optional[str]]:
    profile_name = (
        _first_root_attribute(root, PROFILE_NAME_TAGS)
        or _first_text_by_tag(root, PROFILE_NAME_TAGS)
        or fallback_profile_name
    )
    return {
        "profile_name": profile_name,
        "controller_name": _first_text_by_tag(root, CONTROLLER_NAME_TAGS),
        "controller_type": _first_text_by_tag(root, CONTROLLER_TYPE_TAGS),
        "controller_mode": _first_text_by_tag(root, CONTROLLER_MODE_TAGS),
        "input_api": _first_text_by_tag(root, INPUT_API_TAGS),
        "input_device": _first_text_by_tag(root, INPUT_DEVICE_TAGS),
        "player_index": _player_index(root),
    }


def _profile_identifiers(root: ET.Element) -> List[Dict[str, Any]]:
    identifiers: List[Dict[str, Any]] = []

    for attribute_name, attribute_value in root.attrib.items():
        if _normalize_name(attribute_name) not in PROFILE_IDENTIFIER_TAGS:
            continue
        if attribute_value.strip():
            identifiers.append(
                {
                    "path": _local_tag(root),
                    "source": f"attribute:{attribute_name}",
                    "value": attribute_value.strip(),
                }
            )

    for element, path in _walk_elements(root):
        if element is root:
            continue
        if _normalized_tag(element) not in PROFILE_IDENTIFIER_TAGS:
            continue
        text = _clean_text(element.text)
        if text:
            identifiers.append(
                {
                    "path": path,
                    "source": "text",
                    "value": text,
                }
            )

    return identifiers


def _player_index(root: ET.Element) -> Optional[str]:
    for attribute_name, attribute_value in root.attrib.items():
        if _normalize_name(attribute_name) in PLAYER_INDEX_TAGS and attribute_value.strip():
            return attribute_value.strip()
    return _first_text_by_tag(root, PLAYER_INDEX_TAGS)


def _controller_profile_mappings(root: ET.Element) -> List[Dict[str, Any]]:
    mappings: List[Dict[str, Any]] = []

    for element, path in _walk_elements(root):
        if element is root:
            continue
        if not _is_mapping_element(element, path):
            continue
        mappings.append(
            {
                "path": path,
                "tag": _local_tag(element),
                "mapping_type": _mapping_type(element),
                "name": _mapping_name(element),
                "value": _mapping_value(element),
                "attributes": dict(element.attrib),
            }
        )

    return mappings


def _mappings_by_type(mappings: List[Dict[str, Any]], mapping_type: str) -> List[Dict[str, Any]]:
    return [mapping for mapping in mappings if mapping["mapping_type"] == mapping_type]


def _axis_or_stick_fields(root: ET.Element) -> List[Dict[str, Any]]:
    fields: List[Dict[str, Any]] = []

    for element, path in _walk_elements(root):
        searchable_text = _searchable_element_text(element, path)
        if "axis" not in searchable_text and "stick" not in searchable_text:
            continue
        fields.append(_element_summary(element, path))

    return fields


def _deadzone_fields(root: ET.Element) -> List[Dict[str, Any]]:
    fields: List[Dict[str, Any]] = []

    for element, path in _walk_elements(root):
        if "deadzone" not in _searchable_element_text(element, path):
            continue
        fields.append(_element_summary(element, path))

    return fields


def _settings_profile_references(root: ET.Element) -> List[Dict[str, Any]]:
    references: List[Dict[str, Any]] = []
    seen_values: set[str] = set()

    for element, path in _walk_elements(root):
        tag_name = _normalized_tag(element)
        text = _clean_text(element.text)
        if "profile" in tag_name and text:
            _append_reference(references, seen_values, path, _local_tag(element), "text", text)

        for attribute_name, attribute_value in element.attrib.items():
            normalized_attribute = _normalize_name(attribute_name)
            cleaned_value = attribute_value.strip()
            if not cleaned_value:
                continue
            if "profile" in normalized_attribute or _looks_like_profile_file(cleaned_value):
                _append_reference(
                    references,
                    seen_values,
                    path,
                    _local_tag(element),
                    f"attribute:{attribute_name}",
                    cleaned_value,
                )

    return references


def _global_profile_references(references: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    global_references: List[Dict[str, Any]] = []
    for reference in references:
        searchable_text = _normalize_name(
            " ".join(
                [
                    str(reference.get("path") or ""),
                    str(reference.get("tag") or ""),
                    str(reference.get("source") or ""),
                ]
            )
        )
        if "global" in searchable_text or "default" in searchable_text or "controllerprofile" in searchable_text:
            global_references.append(reference)
    return global_references


def _settings_input_sections(root: ET.Element) -> List[Dict[str, Any]]:
    sections: List[Dict[str, Any]] = []

    for element, path in _walk_elements(root):
        tag_name = _normalized_tag(element)
        if "input" not in tag_name and "controller" not in tag_name:
            continue
        sections.append(_element_summary(element, path))

    return sections


def _settings_backend_nodes(root: ET.Element) -> List[Dict[str, Any]]:
    nodes: List[Dict[str, Any]] = []

    for element, path in _walk_elements(root):
        searchable_text = _searchable_element_text(element, path)
        if "backend" not in searchable_text and "api" not in searchable_text:
            continue
        nodes.append(_element_summary(element, path))

    return nodes


def _settings_relevant_nodes(root: ET.Element) -> List[Dict[str, Any]]:
    nodes: List[Dict[str, Any]] = []

    for element, path in _walk_elements(root):
        if element is root:
            continue
        if _is_relevant_settings_element(element):
            nodes.append(_element_summary(element, path))

    return nodes


def _unknown_profile_fields(root: ET.Element) -> List[Dict[str, Any]]:
    unknown_fields: List[Dict[str, Any]] = []

    for element, path in _walk_elements(root):
        if element is root:
            continue
        if _is_known_profile_element(element, path):
            continue
        unknown_fields.append(_element_summary(element, path))

    return unknown_fields


def _unknown_settings_fields(root: ET.Element) -> List[Dict[str, Any]]:
    unknown_fields: List[Dict[str, Any]] = []

    for element, path in _walk_elements(root):
        if element is root:
            continue
        if _is_known_settings_element(element):
            continue
        unknown_fields.append(_element_summary(element, path))

    return unknown_fields


def _controller_related_unknown_nodes(unknown_fields: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    related_nodes: List[Dict[str, Any]] = []
    for field in unknown_fields:
        searchable_text = _normalize_name(
            " ".join(
                [
                    str(field.get("path") or ""),
                    str(field.get("tag") or ""),
                    str(field.get("attributes") or ""),
                ]
            )
        )
        if any(part in searchable_text for part in SETTINGS_RELEVANT_TAG_PARTS):
            related_nodes.append(field)
    return related_nodes


def _settings_warnings(
    source: str,
    profile_references: List[Dict[str, Any]],
    input_sections: List[Dict[str, Any]],
) -> List[Dict[str, str]]:
    warnings: List[Dict[str, str]] = []
    if not input_sections:
        warnings.append(
            _warning(
                source,
                "missing_input_sections",
                "No obvious input/controller sections were found in settings.xml.",
            )
        )
    if not profile_references:
        warnings.append(
            _warning(
                source,
                "missing_profile_references",
                "No controller profile references were found in settings.xml.",
            )
        )
    return warnings


def _profile_warnings(
    source: str,
    mappings: List[Dict[str, Any]],
) -> List[Dict[str, str]]:
    if mappings:
        return []
    return [
        _warning(
            source,
            "missing_mappings",
            "No obvious button, axis, stick, or motion mappings were found in the controller profile.",
        )
    ]


def _warnings_with_source(summary: Dict[str, Any], fallback_source: str) -> List[Dict[str, Any]]:
    warnings: List[Dict[str, Any]] = []
    for warning in summary.get("warnings") or []:
        copied = dict(warning)
        copied.setdefault("source", fallback_source)
        warnings.append(copied)
    return warnings


def _is_known_profile_element(element: ET.Element, path: str) -> bool:
    tag_name = _normalized_tag(element)
    searchable_text = _searchable_element_text(element, path)
    return (
        tag_name in PROFILE_KNOWN_TAGS
        or _is_mapping_element(element, path)
        or "axis" in searchable_text
        or "stick" in searchable_text
        or "deadzone" in searchable_text
    )


def _is_known_settings_element(element: ET.Element) -> bool:
    tag_name = _normalized_tag(element)
    return tag_name in SETTINGS_KNOWN_TAGS


def _is_relevant_settings_element(element: ET.Element) -> bool:
    tag_name = _normalized_tag(element)
    return any(part in tag_name for part in SETTINGS_RELEVANT_TAG_PARTS)


def _is_mapping_element(element: ET.Element, path: str) -> bool:
    tag_name = _normalized_tag(element)
    if tag_name in PROFILE_MAPPING_TAGS:
        return True
    if _path_has_mapping_container(path) and not list(element):
        return True
    return False


def _path_has_mapping_container(path: str) -> bool:
    normalized_path = "/".join(_normalize_name(part) for part in path.split("/"))
    return (
        "/mappings/" in normalized_path
        or "/mappinglist/" in normalized_path
        or "/buttons/" in normalized_path
        or "/axes/" in normalized_path
    )


def _mapping_type(element: ET.Element) -> str:
    searchable_text = _searchable_element_text(element, "")
    if "motion" in searchable_text:
        return "motion"
    if "button" in searchable_text:
        return "button"
    if "key" in searchable_text:
        return "key"
    if "axis" in searchable_text:
        return "axis"
    if "stick" in searchable_text:
        return "stick"
    return "mapping"


def _mapping_name(element: ET.Element) -> str:
    for attribute_name in ("name", "id", "control", "button", "key", "axis", "motion"):
        if attribute_name in element.attrib and element.attrib[attribute_name].strip():
            return element.attrib[attribute_name].strip()
    return _local_tag(element)


def _mapping_value(element: ET.Element) -> Optional[str]:
    text = _clean_text(element.text)
    if text:
        return text

    for attribute_name in ("value", "input", "key", "button", "axis", "control", "motion"):
        if attribute_name in element.attrib and element.attrib[attribute_name].strip():
            return element.attrib[attribute_name].strip()
    return None


def _first_root_attribute(root: ET.Element, tag_names: set[str]) -> Optional[str]:
    for attribute_name, attribute_value in root.attrib.items():
        if _normalize_name(attribute_name) in tag_names and attribute_value.strip():
            return attribute_value.strip()
    return None


def _first_text_by_tag(root: ET.Element, tag_names: set[str]) -> Optional[str]:
    for element in root.iter():
        if _normalized_tag(element) not in tag_names:
            continue
        text = _clean_text(element.text)
        if text:
            return text
    return None


def _append_reference(
    references: List[Dict[str, Any]],
    seen_values: set[str],
    path: str,
    tag: str,
    source: str,
    value: str,
) -> None:
    key = value.casefold()
    if key in seen_values:
        return
    seen_values.add(key)
    references.append(
        {
            "path": path,
            "tag": tag,
            "source": source,
            "value": value,
        }
    )


def _looks_like_profile_file(value: str) -> bool:
    normalized = value.replace("\\", "/").casefold()
    return (
        "controllerprofiles/" in normalized
        or normalized.startswith("controller")
        and normalized.endswith(".xml")
    )


def _walk_elements(root: ET.Element) -> List[Tuple[ET.Element, str]]:
    walked: List[Tuple[ET.Element, str]] = []

    def walk(element: ET.Element, path: str) -> None:
        walked.append((element, path))
        for child in list(element):
            walk(child, f"{path}/{_local_tag(child)}")

    walk(root, _local_tag(root))
    return walked


def _element_summary(element: ET.Element, path: str) -> Dict[str, Any]:
    return {
        "path": path,
        "tag": _local_tag(element),
        "text": _clean_text(element.text),
        "attributes": dict(element.attrib),
        "child_tags": [_local_tag(child) for child in list(element)],
    }


def _raw_truth(root: ET.Element) -> Dict[str, Any]:
    return {
        "root_tag": _local_tag(root),
        "root_attributes": dict(root.attrib),
        "direct_child_tags": [_local_tag(child) for child in list(root)],
        "element_count": len(_walk_elements(root)),
    }


def _searchable_element_text(element: ET.Element, path: str) -> str:
    pieces = [_normalized_tag(element), _normalize_name(path)]
    for attribute_name, attribute_value in element.attrib.items():
        pieces.append(_normalize_name(attribute_name))
        pieces.append(_normalize_name(attribute_value))
    return " ".join(pieces)


def _clean_text(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _normalized_tag(element: ET.Element) -> str:
    return _normalize_name(_local_tag(element))


def _local_tag(element: ET.Element) -> str:
    tag = str(element.tag)
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _normalize_name(value: str) -> str:
    lowered = value.casefold()
    return "".join(character for character in lowered if character.isalnum())


def _profile_source(profile_name: Optional[str]) -> str:
    if profile_name:
        return f"profile:{profile_name}"
    return "profile:unknown"


def _warning(source: str, code: str, reason: str) -> Dict[str, str]:
    return {
        "source": source,
        "code": code,
        "reason": reason,
    }


def _safety_metadata() -> Dict[str, Any]:
    return {
        "read_only": True,
        "parses_text_only": True,
        "reads_files": False,
        "writes_files": False,
        "creates_directories": False,
        "deletes_files": False,
        "creates_backups": False,
        "appends_audit_log": False,
        "mutates_xml": False,
        "renders_xml": False,
        "generates_diffs": False,
        "launches_cemu": False,
        "launches_launchbox": False,
        "loads_plugins": False,
        "live_write_authority": "none",
    }


def _provenance_metadata() -> Dict[str, Any]:
    return {
        "generated_by": PARSER_ID,
        "parser_schema_version": PARSER_SCHEMA_VERSION,
        "parser_scope": "xml_text_only",
        "live_config_syntax": "parsed_for_read_only_summary",
        "live_write_authority": "none",
    }
