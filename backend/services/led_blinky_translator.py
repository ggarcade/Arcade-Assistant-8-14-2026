"""Translate Arcade Assistant LED mappings to LEDBlinky input-map XML.

The readable source of truth is configs/ledblinky/led_channels.json. The XML
export is derived output for the commercial LEDBlinky.exe runtime.
"""

from __future__ import annotations

import json
import logging
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from xml.dom import minidom

from backend.constants.drive_root import get_drive_root, get_ledblinky_root

logger = logging.getLogger(__name__)


GENRE_ANIMATION_CODES: dict[str, str] = {
    "fighting": "3",
    "racing": "4",
    "shooter": "2",
    "sports": "5",
    "platformer": "1",
    "puzzle": "1",
    "lightgun": "2",
    "maze": "1",
    "trackball": "1",
    "default": "1",
}

_CANONICAL_GENRE_ALIASES: dict[str, str] = {
    "fight": "fighting",
    "fighter": "fighting",
    "fighters": "fighting",
    "fighting game": "fighting",
    "fighting games": "fighting",
    "versus fighting": "fighting",
    "vs fighting": "fighting",
    "beat em up": "fighting",
    "beat em ups": "fighting",
    "beatemup": "fighting",
    "beat em up brawler": "fighting",
    "brawler": "fighting",
    "race": "racing",
    "racer": "racing",
    "racing game": "racing",
    "driving": "racing",
    "driving racing": "racing",
    "arcade racing": "racing",
    "kart racing": "racing",
    "vehicular combat": "racing",
    "shmup": "shooter",
    "shoot em up": "shooter",
    "shoot em ups": "shooter",
    "shoot em up shooter": "shooter",
    "shoot up": "shooter",
    "shooting": "shooter",
    "scrolling shooter": "shooter",
    "vertical shooter": "shooter",
    "horizontal shooter": "shooter",
    "run and gun": "shooter",
    "stg": "shooter",
    "bullet hell": "shooter",
    "danmaku": "shooter",
    "light gun": "lightgun",
    "light gun shooter": "lightgun",
    "lightgun shooter": "lightgun",
    "rail shooter": "lightgun",
    "on rails shooter": "lightgun",
    "gun game": "lightgun",
    "arcade shooter": "lightgun",
    "platform": "platformer",
    "platformer": "platformer",
    "platformers": "platformer",
    "side scroller": "platformer",
    "side scroller action": "platformer",
    "run jump": "platformer",
    "run and jump": "platformer",
    "action adventure": "platformer",
    "sports game": "sports",
    "sports": "sports",
    "baseball": "sports",
    "basketball": "sports",
    "football": "sports",
    "soccer": "sports",
    "hockey": "sports",
    "golf": "sports",
    "tennis": "sports",
    "puzzle game": "puzzle",
    "puzzle": "puzzle",
    "match": "puzzle",
    "drop": "puzzle",
    "blocks": "puzzle",
    "maze": "maze",
    "trackball": "trackball",
}

_CINEMA_TAG_TO_GENRE: dict[str, str] = {
    "LED:FIGHTING": "fighting",
    "LED:BEATEMUP": "fighting",
    "LED:RACING": "racing",
    "LED:SHOOTER": "shooter",
    "LED:SPORTS": "sports",
    "LED:LIGHTGUN": "lightgun",
    "LED:PLATFORMER": "platformer",
    "LED:PUZZLE": "puzzle",
    "LED:MAZE": "maze",
    "LED:TRACKBALL": "trackball",
    "LED:STANDARD": "default",
}


LOGICAL_TO_MAME = {
    "p1.b1": "P1_BUTTON1", "p1.button1": "P1_BUTTON1",
    "p1.b2": "P1_BUTTON2", "p1.button2": "P1_BUTTON2",
    "p1.b3": "P1_BUTTON3", "p1.button3": "P1_BUTTON3",
    "p1.b4": "P1_BUTTON4", "p1.button4": "P1_BUTTON4",
    "p1.b5": "P1_BUTTON5", "p1.button5": "P1_BUTTON5",
    "p1.b6": "P1_BUTTON6", "p1.button6": "P1_BUTTON6",
    "p1.b7": "P1_BUTTON7", "p1.button7": "P1_BUTTON7",
    "p1.b8": "P1_BUTTON8", "p1.button8": "P1_BUTTON8",
    "p1.start": "START1",
    "p1.coin": "COIN1",
    "p2.b1": "P2_BUTTON1", "p2.button1": "P2_BUTTON1",
    "p2.b2": "P2_BUTTON2", "p2.button2": "P2_BUTTON2",
    "p2.b3": "P2_BUTTON3", "p2.button3": "P2_BUTTON3",
    "p2.b4": "P2_BUTTON4", "p2.button4": "P2_BUTTON4",
    "p2.b5": "P2_BUTTON5", "p2.button5": "P2_BUTTON5",
    "p2.b6": "P2_BUTTON6", "p2.button6": "P2_BUTTON6",
    "p2.b7": "P2_BUTTON7", "p2.button7": "P2_BUTTON7",
    "p2.b8": "P2_BUTTON8", "p2.button8": "P2_BUTTON8",
    "p2.start": "START2",
    "p2.coin": "COIN2",
    "p3.b1": "P3_BUTTON1", "p3.button1": "P3_BUTTON1",
    "p3.b2": "P3_BUTTON2", "p3.button2": "P3_BUTTON2",
    "p3.b3": "P3_BUTTON3", "p3.button3": "P3_BUTTON3",
    "p3.b4": "P3_BUTTON4", "p3.button4": "P3_BUTTON4",
    "p3.start": "START3",
    "p3.coin": "COIN3",
    "p4.b1": "P4_BUTTON1", "p4.button1": "P4_BUTTON1",
    "p4.b2": "P4_BUTTON2", "p4.button2": "P4_BUTTON2",
    "p4.b3": "P4_BUTTON3", "p4.button3": "P4_BUTTON3",
    "p4.b4": "P4_BUTTON4", "p4.button4": "P4_BUTTON4",
    "p4.start": "START4",
    "p4.coin": "COIN4",
}

MAME_TO_LOGICAL = {v: k for k, v in LOGICAL_TO_MAME.items()}


def _sanitize_genre_value(value: Optional[str]) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").strip().lower()).strip()


def normalize_genre(genre: Optional[str]) -> Optional[str]:
    """Normalize LaunchBox/cinema genre labels to canonical animation keys."""

    value = _sanitize_genre_value(genre)
    if not value:
        return None
    if value in GENRE_ANIMATION_CODES:
        return value

    alias = _CANONICAL_GENRE_ALIASES.get(value)
    if alias:
        return alias

    if "fight" in value or "brawler" in value or "beat em up" in value:
        return "fighting"
    if "racing" in value or "driving" in value or "race" in value:
        return "racing"
    if "light gun" in value or "rail shooter" in value or "gun game" in value:
        return "lightgun"
    if "shooter" in value or "shmup" in value or "shoot em up" in value:
        return "shooter"
    if "sport" in value or value in {"baseball", "basketball", "football", "soccer", "hockey", "golf", "tennis"}:
        return "sports"
    if "platform" in value or "side scroller" in value or "run jump" in value:
        return "platformer"
    if "puzzle" in value or "match" in value or "drop" in value or "blocks" in value:
        return "puzzle"
    if "maze" in value:
        return "maze"
    if "trackball" in value:
        return "trackball"
    return None


def resolve_genre_key(
    genre: Optional[str] = None,
    *,
    tags: Optional[Iterable[str]] = None,
    cinema_tag: Optional[str] = None,
) -> Optional[str]:
    """Resolve the best canonical genre key from explicit genre, tags, or cinema tag."""

    normalized = normalize_genre(genre)
    if normalized:
        return normalized

    if cinema_tag:
        cinema_genre = _CINEMA_TAG_TO_GENRE.get(cinema_tag.upper())
        if cinema_genre:
            return cinema_genre

    for tag in tags or ():
        if not tag:
            continue
        tag_upper = tag.upper()
        if tag_upper.startswith("LED:"):
            cinema_genre = _CINEMA_TAG_TO_GENRE.get(tag_upper)
            if cinema_genre:
                return cinema_genre

        normalized = normalize_genre(tag)
        if normalized:
            return normalized

    return None


def resolve_animation_code(
    genre: Optional[str] = None,
    *,
    tags: Optional[Iterable[str]] = None,
    cinema_tag: Optional[str] = None,
) -> str:
    """Resolve the LEDBlinky animation code for a genre with a safe default."""

    genre_key = resolve_genre_key(genre, tags=tags, cinema_tag=cinema_tag)
    if not genre_key:
        return GENRE_ANIMATION_CODES["default"]
    return GENRE_ANIMATION_CODES.get(genre_key, GENRE_ANIMATION_CODES["default"])


class LEDBlinkyTranslator:
    """Translate readable AA LED channel mappings into LEDBlinkyInputMap.xml."""

    SOURCE_RELATIVE_PATH = Path("configs/ledblinky/led_channels.json")
    TARGET_FILENAME = "LEDBlinkyInputMap.xml"

    @classmethod
    def _drive_root(cls, drive_root: Optional[Path] = None) -> Path:
        return Path(drive_root) if drive_root is not None else get_drive_root()

    @classmethod
    def json_path(cls, drive_root: Optional[Path] = None) -> Path:
        """Readable Arcade Assistant source JSON."""

        return cls._drive_root(drive_root) / cls.SOURCE_RELATIVE_PATH

    @classmethod
    def xml_path(cls, drive_root: Optional[Path] = None) -> Path:
        """LEDBlinky's target input-map file."""

        return get_ledblinky_root(cls._drive_root(drive_root)) / cls.TARGET_FILENAME

    @classmethod
    def backup_path(cls, drive_root: Optional[Path] = None) -> Path:
        """Timestamped backup location for an existing LEDBlinky input map."""

        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        return cls.xml_path(drive_root).with_name(f"{cls.TARGET_FILENAME}.{stamp}.bak")

    @classmethod
    def load_mapping(cls, drive_root: Optional[Path] = None) -> Dict[str, Any]:
        """Load the AA source-of-truth LED channel mapping."""

        path = cls.json_path(drive_root)
        if not path.exists():
            return {"channels": {}, "version": 0}

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.error("[Translator] Failed to load mapping: %s", exc)
            return {"channels": {}, "error": str(exc)}

        if not isinstance(data, dict):
            return {"channels": {}, "error": "Mapping source must be a JSON object"}
        channels = data.get("channels")
        return {"channels": channels if isinstance(channels, dict) else {}}

    @classmethod
    def get_logical_label(cls, logical_id: str) -> str:
        """Generate a human-readable label from a logical ID."""

        parts = logical_id.lower().split(".")
        if len(parts) != 2:
            return logical_id

        player = parts[0].upper()
        control = parts[1]
        if control.startswith("button") and control[6:].isdigit():
            return f"{player} Button {control[6:]}"
        if control.startswith("b") and control[1:].isdigit():
            return f"{player} Button {control[1:]}"
        if control == "start":
            return f"{player} Start"
        if control == "coin":
            return f"{player} Coin"
        return logical_id

    @classmethod
    def _normalized_entries(cls, channels: Dict[str, Any]) -> List[Dict[str, Any]]:
        entries: List[Dict[str, Any]] = []
        for logical_id, entry in channels.items():
            if not isinstance(entry, dict):
                continue
            try:
                channel = int(entry.get("channel"))
            except (TypeError, ValueError):
                continue
            if channel < 1:
                continue
            device_id = str(entry.get("device_id") or "ledwiz_0").strip() or "ledwiz_0"
            entries.append(
                {
                    "logical_id": str(logical_id).strip().lower(),
                    "device_id": device_id,
                    "channel": channel,
                }
            )
        return sorted(entries, key=lambda item: (item["channel"], item["logical_id"]))

    @classmethod
    def translate(cls, drive_root: Optional[Path] = None) -> Dict[str, Any]:
        """Convert configs/ledblinky/led_channels.json to LEDBlinkyInputMap.xml."""

        json_path = cls.json_path(drive_root)
        xml_path = cls.xml_path(drive_root)

        if not json_path.exists():
            return {
                "success": False,
                "error": f"Source mapping not found: {json_path}",
                "hint": "Run the LED orientation wizard first to create led_channels.json",
            }

        mapping_data = cls.load_mapping(drive_root)
        if mapping_data.get("error"):
            return {"success": False, "error": mapping_data["error"]}

        entries = cls._normalized_entries(mapping_data.get("channels", {}))
        if not entries:
            return {
                "success": False,
                "error": "No LED channel mappings found in led_channels.json",
                "hint": "Complete the LED orientation wizard to map outputs to logical controls",
            }

        root = ET.Element("LEDBlinkyInputMap")
        root.set("generatedBy", "ArcadeAssistant")
        root.set("generatedAt", datetime.now().isoformat())
        root.set("source", str(cls.SOURCE_RELATIVE_PATH).replace("\\", "/"))

        translated_count = 0
        unknown_ids: List[str] = []

        for entry in entries:
            logical_id = entry["logical_id"]
            input_code = LOGICAL_TO_MAME.get(logical_id, "")
            if input_code:
                translated_count += 1
            else:
                unknown_ids.append(logical_id)
                logger.warning("[Translator] Unknown logical ID: %s", logical_id)

            port_elem = ET.SubElement(root, "port")
            port_elem.set("index", str(entry["channel"]))
            port_elem.set("deviceId", entry["device_id"])
            port_elem.set("label", cls.get_logical_label(logical_id))
            port_elem.set("ledType", "Single")
            port_elem.set("inputCodes", input_code)
            port_elem.set("colorAdjust", "0")

        xml_str = minidom.parseString(ET.tostring(root, encoding="unicode")).toprettyxml(indent="  ")
        xml_str = "\n".join(line for line in xml_str.split("\n") if line.strip())

        backup_path: Optional[Path] = None
        try:
            xml_path.parent.mkdir(parents=True, exist_ok=True)
            if xml_path.exists():
                backup_path = cls.backup_path(drive_root)
                xml_path.replace(backup_path)
                logger.info("[Translator] Backed up existing input map to %s", backup_path)

            temp_path = xml_path.with_suffix(".tmp")
            temp_path.write_text(xml_str + "\n", encoding="utf-8")
            temp_path.replace(xml_path)
        except Exception as exc:
            return {"success": False, "error": f"Failed to write XML: {exc}"}

        result: Dict[str, Any] = {
            "success": True,
            "mappings_count": len(entries),
            "translated_count": translated_count,
            "xml_path": str(xml_path),
            "json_path": str(json_path),
            "backup_path": str(backup_path) if backup_path else None,
        }
        if unknown_ids:
            result["warnings"] = {"unknown_logical_ids": unknown_ids}
        return result

    @classmethod
    def validate_xml(cls, drive_root: Optional[Path] = None) -> Dict[str, Any]:
        """Validate that LEDBlinkyInputMap.xml exists and is parseable."""

        json_path = cls.json_path(drive_root)
        xml_path = cls.xml_path(drive_root)
        if not xml_path.exists():
            if not json_path.exists():
                return {
                    "valid": False,
                    "error": (
                        "LEDBlinkyInputMap.xml does not exist because "
                        "configs/ledblinky/led_channels.json is missing."
                    ),
                    "path": str(xml_path),
                    "source_json_path": str(json_path),
                    "source_json_exists": False,
                    "next_action": "Mapping calibration required downstairs.",
                }
            return {
                "valid": False,
                "error": "LEDBlinkyInputMap.xml does not exist",
                "path": str(xml_path),
                "source_json_path": str(json_path),
                "source_json_exists": True,
                "next_action": "Sync LEDBlinky export from the existing channel map.",
            }

        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
            return {
                "valid": True,
                "path": str(xml_path),
                "source_json_path": str(json_path),
                "source_json_exists": json_path.exists(),
                "port_count": len(root.findall("port")),
                "generated_by": root.get("generatedBy", "unknown"),
                "generated_at": root.get("generatedAt", "unknown"),
                "source": root.get("source", ""),
            }
        except ET.ParseError as exc:
            return {
                "valid": False,
                "error": f"XML parse error: {exc}",
                "path": str(xml_path),
                "source_json_path": str(json_path),
                "source_json_exists": json_path.exists(),
            }

    @classmethod
    def get_status(cls, drive_root: Optional[Path] = None) -> Dict[str, Any]:
        """Return source/export file status."""

        json_path = cls.json_path(drive_root)
        xml_path = cls.xml_path(drive_root)
        json_exists = json_path.exists()
        xml_exists = xml_path.exists()
        validation = cls.validate_xml(drive_root)
        return {
            "json_exists": json_exists,
            "json_path": str(json_path),
            "xml_exists": xml_exists,
            "xml_path": str(xml_path),
            "supported_controls": len(LOGICAL_TO_MAME),
            "validation": validation,
            "ready": json_exists and xml_exists and bool(validation.get("valid")),
            "physical_validation_status": (
                "mapping_calibration_required_downstairs"
                if not json_exists
                else "export_missing"
                if not xml_exists
                else "export_invalid"
                if not validation.get("valid")
                else "export_ready_physical_output_unproven"
            ),
            "next_action": (
                "Mapping calibration required downstairs."
                if not json_exists
                else "Sync LEDBlinky export from the existing channel map."
                if not xml_exists
                else validation.get("error")
                if not validation.get("valid")
                else "Run physical LED roll-call downstairs."
            ),
        }
