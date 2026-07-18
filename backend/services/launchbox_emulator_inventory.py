"""Classify LaunchBox emulator definitions by visible game usage."""

from __future__ import annotations

import xml.etree.ElementTree as ET
import re
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Mapping


FLASH_DELETED_ID = "6a4f11c3-dfb6-48f3-89fe-dd3d86435c4b"
FLASH_PLAYER_ID = "6c106909-d3f3-4c63-abbf-46c487a03b52"
COBRA_DELETED_ID = "efd2e622-7ee5-4615-afbb-45822d5bf340"
PLAY_2X6_ID = "9ff92059-d4ac-491f-8237-5d18e673bdfb"
ROCKETLAUNCHER_ID = "0cd656e3-0e93-417d-b9f3-51979579e48d"
HYPSEUS_ID = "3621be20-018f-4899-bea4-ab3e00d8cf31"

_EXACT_EMULATOR_REMAPS = {
    FLASH_DELETED_ID: FLASH_PLAYER_ID,
    COBRA_DELETED_ID: PLAY_2X6_ID,
}
_HYPSEUS_FRAMEFILES = ("/framefile/sdq.txt", "/framefile/tq.txt")
_GAME_BLOCK_RE = re.compile(r"<Game\b[^>]*>.*?</Game>", re.IGNORECASE | re.DOTALL)
_EMULATOR_RE = re.compile(r"(<Emulator>\s*)([^<]*?)(\s*</Emulator>)", re.IGNORECASE)
_APP_PATH_RE = re.compile(
    r"<ApplicationPath>\s*([^<]*?)\s*</ApplicationPath>", re.IGNORECASE
)


def collect_visible_emulator_usage(platforms_dir: Path) -> Dict[str, Any]:
    """Return emulator IDs referenced by visible, non-broken LaunchBox games."""

    usage: Dict[str, Dict[str, Any]] = {}
    errors = []
    for xml_path in sorted(Path(platforms_dir).glob("*.xml")):
        try:
            for _event, elem in ET.iterparse(xml_path, events=("end",)):
                if elem.tag != "Game":
                    continue
                hidden = (elem.findtext("Hide") or "false").strip().lower() == "true"
                broken = (elem.findtext("Broken") or "false").strip().lower() == "true"
                emulator_id = (elem.findtext("Emulator") or "").strip()
                if emulator_id and not hidden and not broken:
                    entry = usage.setdefault(
                        emulator_id,
                        {"game_count": 0, "platforms": set()},
                    )
                    entry["game_count"] += 1
                    entry["platforms"].add(xml_path.stem)
                elem.clear()
        except (ET.ParseError, OSError) as exc:
            errors.append({"path": str(xml_path), "error": str(exc)})

    return {
        "usage": {
            emulator_id: {
                "game_count": entry["game_count"],
                "platforms": sorted(entry["platforms"]),
            }
            for emulator_id, entry in usage.items()
        },
        "errors": errors,
    }


def repair_emulator_references(xml_text: str) -> tuple[str, Dict[str, int]]:
    """Return XML with only the known, cabinet-verified emulator remaps applied."""

    counts = {
        "flash_player": 0,
        "cobra_play_2x6": 0,
        "daphne_hypseus": 0,
    }

    def repair_game(match: re.Match[str]) -> str:
        block = match.group(0)
        emulator_match = _EMULATOR_RE.search(block)
        if not emulator_match:
            return block

        emulator_id = emulator_match.group(2).strip()
        replacement = _EXACT_EMULATOR_REMAPS.get(emulator_id)
        counter = None
        if emulator_id == FLASH_DELETED_ID:
            counter = "flash_player"
        elif emulator_id == COBRA_DELETED_ID:
            counter = "cobra_play_2x6"
        elif emulator_id == ROCKETLAUNCHER_ID:
            path_match = _APP_PATH_RE.search(block)
            application_path = (path_match.group(1) if path_match else "").replace("\\", "/").lower()
            if application_path.endswith(_HYPSEUS_FRAMEFILES):
                replacement = HYPSEUS_ID
                counter = "daphne_hypseus"

        if not replacement or not counter:
            return block

        counts[counter] += 1
        start, end = emulator_match.span(2)
        return block[:start] + replacement + block[end:]

    repaired = _GAME_BLOCK_RE.sub(repair_game, xml_text)
    return repaired, counts


def configured_emulator_ids(emulators_xml: Path) -> set[str]:
    """Return emulator definition IDs from LaunchBox's Emulators.xml."""

    root = ET.parse(emulators_xml).getroot()
    return {
        (item.findtext("ID") or "").strip()
        for item in root.findall("Emulator")
        if (item.findtext("ID") or "").strip()
    }


def validate_repair_targets(emulators_xml: Path) -> Dict[str, Any]:
    """Prove every repair target is a configured LaunchBox emulator."""

    configured = configured_emulator_ids(emulators_xml)
    required = {FLASH_PLAYER_ID, PLAY_2X6_ID, HYPSEUS_ID}
    missing = sorted(required - configured)
    return {
        "status": "ok" if not missing else "error",
        "required_target_ids": sorted(required),
        "missing_target_ids": missing,
    }


def classify_emulator_definitions(
    emulator_defs: Iterable[Any],
    usage_result: Mapping[str, Any],
    resolve_path: Callable[[Any], Path | None],
) -> Dict[str, Any]:
    """Separate release-critical emulator paths from dormant donor definitions."""

    definitions = {str(item.id): item for item in emulator_defs}
    usage = dict(usage_result.get("usage") or {})
    active_ids = set(usage)
    active_defs = [definitions[item_id] for item_id in sorted(active_ids & definitions.keys())]
    dormant_defs = [item for item_id, item in definitions.items() if item_id not in active_ids]

    valid_active = []
    missing_active = []
    for emulator in active_defs:
        resolved = resolve_path(emulator)
        record = {
            "id": emulator.id,
            "title": emulator.title or emulator.id,
            "path": str(resolved) if resolved is not None else None,
            "game_count": int((usage.get(str(emulator.id)) or {}).get("game_count") or 0),
            "platforms": list((usage.get(str(emulator.id)) or {}).get("platforms") or []),
        }
        if resolved is not None and resolved.exists():
            valid_active.append(record)
        else:
            missing_active.append(record)

    missing_dormant = []
    for emulator in dormant_defs:
        resolved = resolve_path(emulator)
        if resolved is None or not resolved.exists():
            missing_dormant.append(emulator.title or emulator.id)

    unknown_active_ids = sorted(active_ids - definitions.keys())
    errors = list(usage_result.get("errors") or [])
    if errors or unknown_active_ids or missing_active:
        status = "error" if unknown_active_ids or not valid_active else "warning"
    else:
        status = "ok"

    return {
        "status": status,
        "active_reference_count": len(active_ids),
        "active_configured_count": len(active_defs),
        "active_valid_count": len(valid_active),
        "active_missing_count": len(missing_active),
        "active_missing": missing_active,
        "active_unknown_ids": unknown_active_ids,
        "dormant_configured_count": len(dormant_defs),
        "dormant_missing_count": len(missing_dormant),
        "dormant_missing_examples": missing_dormant[:3],
        "inventory_errors": errors,
    }
