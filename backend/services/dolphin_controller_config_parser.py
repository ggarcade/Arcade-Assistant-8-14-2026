from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple


DOLPHIN_DOMAIN_ID = "dolphin"
DOLPHIN_CONFIG_TYPE = "gcpadnew_ini"
PARSER_ID = "dolphin_controller_config_parser_v1"


# A Dolphin GCPad section header looks like [GCPad1] through [GCPad4]. Other
# bracketed headers are still recognized as sections so their contents are
# preserved, but they receive player_index = None.
GCPAD_SECTION_PATTERN = re.compile(r"^GCPad([1-4])$")


# Known GCPad binding keys. Mirrors the renderer vocabulary defined in
# backend/services/console_wizard_manager.py (DOLPHIN_BUTTON_MAPPING,
# DOLPHIN_SPECIAL_CONTROLS, DOLPHIN_ANALOG_MAPPING) and the modifier hints in
# backend/profiles/console_wizard/dolphin.json. Keys outside this set are not
# dropped; they are preserved under each section's "unknown_keys" so future
# slices can still see them.
KNOWN_GCPAD_BINDING_KEYS: Tuple[str, ...] = (
    "Buttons/A",
    "Buttons/B",
    "Buttons/X",
    "Buttons/Y",
    "Buttons/Z",
    "Buttons/Start",
    "Triggers/L",
    "Triggers/R",
    "D-Pad/Up",
    "D-Pad/Down",
    "D-Pad/Left",
    "D-Pad/Right",
    "Main Stick/Up",
    "Main Stick/Down",
    "Main Stick/Left",
    "Main Stick/Right",
    "C-Stick/Up",
    "C-Stick/Down",
    "C-Stick/Left",
    "C-Stick/Right",
    "Main Stick/Modifier",
    "Main Stick/Modifier/Range",
    "C-Stick/Modifier",
    "C-Stick/Modifier/Range",
)
_KNOWN_GCPAD_BINDING_KEY_SET = frozenset(KNOWN_GCPAD_BINDING_KEYS)


def parse_dolphin_controller_config_text(config_text: str) -> Dict[str, Any]:
    """Parse Dolphin GCPadNew.ini text into a safe normalized structure.

    Slice B is pure text parsing. It does not open files, write files,
    create directories, generate proposed config, call emulator adapters,
    call generate-configs, or read Chuck controls.json. The returned data
    is intentionally rich enough for a future slice to build a preview or
    diff, but this parser itself has no write authority.
    """

    if not isinstance(config_text, str):
        raise TypeError(
            "parse_dolphin_controller_config_text requires a string input; "
            f"got {type(config_text).__name__}."
        )

    sections: Dict[str, Dict[str, Any]] = {}
    section_order: List[str] = []
    header_lines: List[str] = []
    warnings: List[Dict[str, Any]] = []

    current_section_name: Optional[str] = None

    for line_number, raw_line in enumerate(config_text.splitlines(), start=1):
        stripped = raw_line.strip()

        if _is_blank_or_comment(stripped):
            _append_raw_line(sections, current_section_name, header_lines, raw_line)
            continue

        if _is_section_header(stripped):
            section_name = stripped[1:-1].strip()
            if not section_name:
                warnings.append(
                    _warning(
                        line_number,
                        raw_line,
                        "Empty section header. Expected [GCPad1] through [GCPad4].",
                    )
                )
                continue
            if section_name not in sections:
                sections[section_name] = _new_section(section_name, raw_line)
                section_order.append(section_name)
            current_section_name = section_name
            continue

        if "=" not in stripped:
            warnings.append(
                _warning(
                    line_number,
                    raw_line,
                    "Malformed line. Expected 'Key = Value' or a section header.",
                )
            )
            _append_raw_line(sections, current_section_name, header_lines, raw_line)
            continue

        key, value = _split_key_value(stripped)
        if not key:
            warnings.append(
                _warning(
                    line_number,
                    raw_line,
                    "Missing key before '='.",
                )
            )
            _append_raw_line(sections, current_section_name, header_lines, raw_line)
            continue

        if current_section_name is None:
            warnings.append(
                _warning(
                    line_number,
                    raw_line,
                    "Key/value outside of any section. Expected a [GCPad1] header first.",
                )
            )
            header_lines.append(raw_line)
            continue

        section = sections[current_section_name]
        section["raw_lines"].append(raw_line)
        _record_binding(section, key, value)

    status = "parsed" if section_order else "empty"

    return {
        "status": status,
        "emulator": DOLPHIN_DOMAIN_ID,
        "config_type": DOLPHIN_CONFIG_TYPE,
        "sections": sections,
        "section_order": list(section_order),
        "header_lines": header_lines,
        "warnings": warnings,
        "safety": {
            "read_only": True,
            "parses_text_only": True,
            "file_io": False,
            "live_write_authority": "none",
            "safe_for_apply": False,
            "creates_directories": False,
            "writes_files": False,
            "calls_emulator_adapters": False,
            "calls_generate_configs": False,
            "reads_chuck_controls_json": False,
        },
        "provenance": {
            "generated_by": PARSER_ID,
            "source": "static_text_input",
            "notes": [
                "Slice B parses Dolphin controller config text only.",
                "Unknown keys are preserved under each section's 'unknown_keys' rather than dropped.",
                "Empty bindings are preserved; their key names are also listed under 'empty_keys'.",
                "Raw lines per section and header_lines preserve original ordering for future diff/apply work.",
                "This parser performs no file I/O, no adapter calls, and has no apply authority.",
            ],
        },
    }


def _new_section(section_name: str, header_raw_line: str) -> Dict[str, Any]:
    return {
        "section": section_name,
        "player_index": _player_index_for_section(section_name),
        "header_line": header_raw_line,
        "bindings": {},
        "unknown_keys": {},
        "empty_keys": [],
        "raw_lines": [],
    }


def _player_index_for_section(section_name: str) -> Optional[int]:
    match = GCPAD_SECTION_PATTERN.fullmatch(section_name)
    if match:
        return int(match.group(1))
    return None


def _is_blank_or_comment(stripped: str) -> bool:
    return not stripped or stripped.startswith("#") or stripped.startswith(";")


def _is_section_header(stripped: str) -> bool:
    return stripped.startswith("[") and stripped.endswith("]")


def _split_key_value(stripped: str) -> Tuple[str, str]:
    key_part, _, value_part = stripped.partition("=")
    return key_part.strip(), value_part.strip()


def _record_binding(section: Dict[str, Any], key: str, value: str) -> None:
    if key in _KNOWN_GCPAD_BINDING_KEY_SET:
        section["bindings"][key] = value
    else:
        section["unknown_keys"][key] = value
    if value == "" and key not in section["empty_keys"]:
        # Empty values are preserved in bindings/unknown_keys above. The
        # empty_keys list is a quick scan path for future diff/apply work
        # that needs to spot unmapped bindings.
        section["empty_keys"].append(key)


def _append_raw_line(
    sections: Dict[str, Dict[str, Any]],
    current_section_name: Optional[str],
    header_lines: List[str],
    raw_line: str,
) -> None:
    if current_section_name is None:
        header_lines.append(raw_line)
        return
    sections[current_section_name]["raw_lines"].append(raw_line)


def _warning(line_number: int, raw_line: str, reason: str) -> Dict[str, Any]:
    return {
        "line_number": line_number,
        "raw_line": raw_line,
        "reason": reason,
    }
