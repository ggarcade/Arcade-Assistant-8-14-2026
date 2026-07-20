"""Translate the canonical LED channel map to LEDBlinky's vendor XML."""

from __future__ import annotations

import json
import logging
import re
import xml.etree.ElementTree as ET
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from xml.dom import minidom
from datetime import datetime

from backend.constants.drive_root import get_drive_root, get_ledblinky_root
from backend.services.led_transaction import transactional_write_text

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


# =============================================================================
# LOGICAL ID TO MAME INPUT CODE MAPPING
# =============================================================================
# NOTE: Joysticks use solid controllers (no LEDs) - only buttons/start/coin
# Supports both short format (p1.b1) and long format (p1.button1) from GUI

LOGICAL_TO_CONTROL = {
    # Player 1 - 8 buttons + start/coin (both formats)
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
    
    # Player 2 - 8 buttons + start/coin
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
    
    # Player 3 - 4 buttons + start/coin (reduced layout)
    "p3.b1": "P3_BUTTON1", "p3.button1": "P3_BUTTON1",
    "p3.b2": "P3_BUTTON2", "p3.button2": "P3_BUTTON2",
    "p3.b3": "P3_BUTTON3", "p3.button3": "P3_BUTTON3",
    "p3.b4": "P3_BUTTON4", "p3.button4": "P3_BUTTON4",
    "p3.start": "START3",
    "p3.coin": "COIN3",
    
    # Player 4 - 4 buttons + start/coin (reduced layout)
    "p4.b1": "P4_BUTTON1", "p4.button1": "P4_BUTTON1",
    "p4.b2": "P4_BUTTON2", "p4.button2": "P4_BUTTON2",
    "p4.b3": "P4_BUTTON3", "p4.button3": "P4_BUTTON3",
    "p4.b4": "P4_BUTTON4", "p4.button4": "P4_BUTTON4",
    "p4.start": "START4",
    "p4.coin": "COIN4",
    "mouse.left": "MOUSE_LEFT",
    "mouse.right": "MOUSE_RIGHT",
    "aux.1": "AUX_1",
    "aux.2": "AUX_2",
}

CONTROL_TO_LOGICAL = {v: k for k, v in LOGICAL_TO_CONTROL.items()}

TRACKBALL_RGB_TYPES = {
    "trackball.red": "R",
    "trackball.green": "G",
    "trackball.blue": "B",
}
TRACKBALL_LABEL = "TRACKBALL"
# WHY(LED-INPUTMAP-1): LEDBlinky's controller-type enum is ONE-based:
# 1=LED-Wiz (32 ports), 2=PacDrive (16), 3=PacLED64 (64). The previous table
# zero-indexed the same port counts, so every export declared nonexistent
# controller type "0" and LEDBlinky rejected the file at game start with
# "Invalid value [1] for number attribute in <port> node" (no game lighting,
# modal warning dialog). This cabinet runs LED-Wiz boards -> default type 1.
DEFAULT_CONTROLLER_TYPE = "1"
SUPPORTED_CONTROLLER_PORT_RANGES = {
    "1": range(1, 33),
    "2": range(1, 17),
    "3": range(1, 65),
}
SPECIAL_LOGICAL_LABELS = {
    "mouse.left": "Mouse Left",
    "mouse.right": "Mouse Right",
    "aux.1": "Aux 1",
    "aux.2": "Aux 2",
}
# WHY(LED-INPUTMAP-2): LEDBlinky validates the InputMap label attribute
# against its canonical control-name vocabulary (the <control name=...>
# universe in LEDBlinkyControls.xml). Humanized labels fail at game start
# with: Invalid value [P1 BUTTON 7] for label attribute in <port> node.
# Port labels must therefore be the canonical names from LOGICAL_TO_CONTROL.
# AA-internal keys for the specials (MOUSE_LEFT, AUX_1) are not vendor names
# either, so those map to vendor-valid identities: the trackball buttons to
# their base input-code names, the aux/admin buttons to the CUSTOM slots
# LEDBlinky reserves for front-end extras.
SPECIAL_VENDOR_LABELS = {
    "mouse.left": "MOUSECODE_1_BUTTON1",
    "mouse.right": "MOUSECODE_1_BUTTON2",
    "aux.1": "CUSTOM1",
    "aux.2": "CUSTOM2",
}

DEFAULT_INPUT_CODES = {
    "P1_BUTTON1": "|KEYCODE_LCONTROL|JOYCODE_1_BUTTON1",
    "P1_BUTTON2": "|KEYCODE_LALT|JOYCODE_1_BUTTON2",
    "P1_BUTTON3": "|KEYCODE_SPACE|JOYCODE_1_BUTTON3",
    "P1_BUTTON4": "|KEYCODE_LSHIFT|JOYCODE_1_BUTTON4",
    "P1_BUTTON5": "|KEYCODE_Z|JOYCODE_1_BUTTON5",
    "P1_BUTTON6": "|KEYCODE_X|JOYCODE_1_BUTTON6",
    "P1_BUTTON7": "|KEYCODE_C|JOYCODE_1_BUTTON7",
    "P1_BUTTON8": "|KEYCODE_V|JOYCODE_1_BUTTON8",
    "START1": "|KEYCODE_1|JOYCODE_1_START",
    "COIN1": "|KEYCODE_5|JOYCODE_1_SELECT",
    "P2_BUTTON1": "|KEYCODE_A|JOYCODE_2_BUTTON1",
    "P2_BUTTON2": "|KEYCODE_S|JOYCODE_2_BUTTON2",
    "P2_BUTTON3": "|KEYCODE_Q|JOYCODE_2_BUTTON3",
    "P2_BUTTON4": "|KEYCODE_W|JOYCODE_2_BUTTON4",
    "P2_BUTTON5": "|KEYCODE_I|JOYCODE_2_BUTTON5",
    "P2_BUTTON6": "|KEYCODE_K|JOYCODE_2_BUTTON6",
    "P2_BUTTON7": "|KEYCODE_J|JOYCODE_2_BUTTON7",
    "P2_BUTTON8": "|KEYCODE_L|JOYCODE_2_BUTTON8",
    "START2": "|KEYCODE_2|JOYCODE_2_START",
    "COIN2": "|KEYCODE_6|JOYCODE_2_SELECT",
    "P3_BUTTON1": "|JOYCODE_3_BUTTON1",
    "P3_BUTTON2": "|JOYCODE_3_BUTTON2",
    "P3_BUTTON3": "|JOYCODE_3_BUTTON3",
    "P3_BUTTON4": "|JOYCODE_3_BUTTON4",
    "START3": "|JOYCODE_3_START",
    "COIN3": "|JOYCODE_3_SELECT",
    "P4_BUTTON1": "|JOYCODE_4_BUTTON1",
    "P4_BUTTON2": "|JOYCODE_4_BUTTON2",
    "P4_BUTTON3": "|JOYCODE_4_BUTTON3",
    "P4_BUTTON4": "|JOYCODE_4_BUTTON4",
    "START4": "|JOYCODE_4_START",
    "COIN4": "|JOYCODE_4_SELECT",
    "MOUSE_LEFT": "|MOUSECODE_1_BUTTON1",
    "MOUSE_RIGHT": "|MOUSECODE_1_BUTTON2",
    "AUX_1": "|KEYCODE_F1",
    "AUX_2": "|KEYCODE_F2",
    "CONTROL_TRACKBALL": "TRACKBALL",
}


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


# =============================================================================
# TRANSLATOR SERVICE
# =============================================================================

class LEDBlinkyTranslator:
    """Translate the canonical AA channel map to vendor-compatible XML."""

    SOURCE_RELATIVE_PATH = Path("configs/ledblinky/led_channels.json")
    TARGET_FILENAME = "LEDBlinkyInputMap.xml"
    CONTROLS_FILENAME = "LEDBlinkyControls.xml"

    @classmethod
    def _drive_root(cls, drive_root: Optional[Path] = None) -> Path:
        return Path(drive_root) if drive_root is not None else get_drive_root()
    
    @classmethod
    def json_path(cls, drive_root: Optional[Path] = None) -> Path:
        return cls._drive_root(drive_root) / cls.SOURCE_RELATIVE_PATH
    
    @classmethod
    def xml_path(cls, drive_root: Optional[Path] = None) -> Path:
        return get_ledblinky_root(cls._drive_root(drive_root)) / cls.TARGET_FILENAME
    
    @classmethod
    def controls_xml_path(cls, drive_root: Optional[Path] = None) -> Path:
        return get_ledblinky_root(cls._drive_root(drive_root)) / cls.CONTROLS_FILENAME
    
    @classmethod
    def load_mapping(cls, drive_root: Optional[Path] = None) -> Dict[str, Any]:
        path = cls.json_path(drive_root)
        if not path.exists():
            return {"channels": {}, "version": 0}
        
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:
            logger.error(f"[Translator] Failed to load mapping: {e}")
            return {"channels": {}, "error": str(e)}
        if not isinstance(data, dict):
            return {"channels": {}, "error": "Mapping source must be a JSON object"}
        channels = data.get("channels")
        return {"channels": channels if isinstance(channels, dict) else {}}
    
    @classmethod
    def get_logical_label(cls, logical_id: str) -> str:
        """Generate a human-readable label from logical ID."""
        base_id, _component = cls._split_rgb_component(logical_id)
        special_label = SPECIAL_LOGICAL_LABELS.get(base_id)
        if special_label:
            return special_label
        parts = base_id.split(".")
        if len(parts) != 2:
            return logical_id
        
        player = parts[0].upper()  # "P1"
        control = parts[1]
        
        if control.startswith("button") and control[6:].isdigit():
            return f"{player} Button {control[6:]}"
        elif control.startswith("b") and control[1:].isdigit():
            return f"{player} Button {control[1:]}"
        elif control == "start":
            return f"{player} Start"
        elif control == "coin":
            return f"{player} Coin"
        else:
            return logical_id

    @staticmethod
    def _split_rgb_component(logical_id: str) -> tuple[str, Optional[str]]:
        value = str(logical_id or "").strip().lower()
        for component in ("red", "green", "blue"):
            suffix = f".{component}"
            if value.endswith(suffix):
                return value[: -len(suffix)], component
        return value, None

    @classmethod
    def _port_spec(cls, logical_id: str) -> tuple[str, str]:
        if logical_id in TRACKBALL_RGB_TYPES:
            return TRACKBALL_LABEL, TRACKBALL_RGB_TYPES[logical_id]
        base_id, component = cls._split_rgb_component(logical_id)
        # WHY(LED-INPUTMAP-2): the label attribute must be a canonical vendor
        # control name, never the humanized display label.
        vendor_label = (
            SPECIAL_VENDOR_LABELS.get(base_id)
            or LOGICAL_TO_CONTROL.get(base_id)
            or cls.get_logical_label(base_id)
        )
        return vendor_label, component[0].upper() if component else "S"

    @classmethod
    def _normalize_controller_id(cls, raw_device_id: str, fallback_id: int) -> str:
        value = str(raw_device_id or "").strip()
        if value.isdigit():
            return str(int(value))
        match = re.fullmatch(r"ledwiz_(\d+)", value.lower())
        if match:
            return str(int(match.group(1)) + 1)
        match = re.search(r"(\d+)$", value)
        return str(int(match.group(1))) if match else str(fallback_id)

    @classmethod
    def _load_vendor_input_codes(cls, drive_root: Optional[Path] = None) -> Dict[str, str]:
        path = cls.controls_xml_path(drive_root)
        if not path.exists():
            return {}
        try:
            tree = ET.parse(path)
        except ET.ParseError as exc:
            logger.warning("[Translator] Failed to parse %s: %s", path, exc)
            return {}
        result: Dict[str, str] = {}
        for control in tree.getroot().findall(".//control"):
            name = (control.get("name") or "").strip()
            codes = (control.get("inputCodes") or "").strip()
            if name and codes and name not in result:
                result[name] = codes
        return result

    @classmethod
    def _resolve_input_codes(cls, logical_id: str, vendor_codes: Dict[str, str]) -> Optional[str]:
        if logical_id in TRACKBALL_RGB_TYPES:
            return vendor_codes.get("CONTROL_TRACKBALL") or DEFAULT_INPUT_CODES["CONTROL_TRACKBALL"]
        base_id, _component = cls._split_rgb_component(logical_id)
        control_name = LOGICAL_TO_CONTROL.get(base_id)
        if not control_name:
            return None
        return vendor_codes.get(control_name) or DEFAULT_INPUT_CODES.get(control_name)

    @classmethod
    def _normalized_entries(cls, channels: Dict[str, Any]) -> List[Dict[str, Any]]:
        entries: List[Dict[str, Any]] = []
        rgb_bases = {
            cls._split_rgb_component(str(logical_id))[0]
            for logical_id in channels
            if cls._split_rgb_component(str(logical_id))[1]
        }
        for logical_id, entry in channels.items():
            if not isinstance(entry, dict):
                continue
            normalized = str(logical_id).strip().lower()
            base_id, component = cls._split_rgb_component(normalized)
            if not component and base_id in rgb_bases:
                continue
            try:
                channel = int(entry.get("channel"))
            except (TypeError, ValueError):
                continue
            if channel < 1:
                continue
            device_id = str(entry.get("device_id") or "ledwiz_0").strip() or "ledwiz_0"
            entries.append({
                "logical_id": normalized,
                "controller_id": cls._normalize_controller_id(device_id, len(entries) + 1),
                "channel": channel,
            })
        return sorted(entries, key=lambda item: (int(item["controller_id"]), item["channel"], item["logical_id"]))
    
    @classmethod
    def translate(cls, drive_root: Optional[Path] = None) -> Dict[str, Any]:
        """
        Convert led_port_mapping.json → LEDBlinkyInputMap.xml
        
        Returns:
            Status dict with success/error info
        """
        root_path = cls._drive_root(drive_root)
        json_path = cls.json_path(root_path)
        xml_path = cls.xml_path(root_path)
        
        # Check source exists
        if not json_path.exists():
            return {
                "success": False,
                "error": f"Source mapping not found: {json_path}",
                "hint": "Run the calibration wizard first to create port mappings"
            }
        
        mapping_data = cls.load_mapping(root_path)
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
        root.set("format", "vendor-compatible")

        vendor_codes = cls._load_vendor_input_codes(root_path)
        unknown_ids: List[str] = []
        grouped: "OrderedDict[str, List[Dict[str, Any]]]" = OrderedDict()
        for entry in entries:
            grouped.setdefault(entry["controller_id"], []).append(entry)

        exported_count = 0
        for controller_id, controller_entries in grouped.items():
            controller = ET.SubElement(
                root,
                "ledController",
                {"type": DEFAULT_CONTROLLER_TYPE, "id": controller_id},
            )
            for entry in controller_entries:
                logical_id = entry["logical_id"]
                input_codes = cls._resolve_input_codes(logical_id, vendor_codes)
                if not input_codes:
                    unknown_ids.append(logical_id)
                    logger.warning("[Translator] Unknown logical ID: %s", logical_id)
                    continue
                label, port_type = cls._port_spec(logical_id)
                ET.SubElement(controller, "port", {
                    "number": str(entry["channel"]),
                    "label": label,
                    "type": port_type,
                    "inputCodes": input_codes,
                    "colorAdjust": "0",
                })
                exported_count += 1
            if not controller.findall("port"):
                root.remove(controller)

        if not exported_count:
            return {
                "success": False,
                "error": "No LEDBlinky-compatible control mappings could be exported.",
                "warnings": {"unknown_logical_ids": unknown_ids} if unknown_ids else None,
            }

        xml_str = minidom.parseString(
            ET.tostring(root, encoding="unicode")
        ).toprettyxml(indent="  ")
        
        # Remove extra blank lines from pretty print
        lines = [line for line in xml_str.split("\n") if line.strip()]
        xml_str = "\n".join(lines) + "\n"
        
        try:
            transaction = transactional_write_text(
                drive_root=root_path,
                target_path=xml_path,
                text=xml_str,
                audit_entry={
                    "scope": "ledblinky_input_map",
                    "action": "ledblinky_input_map_export",
                    "source_file": str(cls.SOURCE_RELATIVE_PATH).replace("\\", "/"),
                    "exported_count": exported_count,
                },
            )
        except Exception as exc:
            return {"success": False, "error": f"Failed to write XML transactionally: {exc}"}

        logger.info("[Translator] Exported %s mappings to %s", exported_count, xml_path)
        result: Dict[str, Any] = {
            "success": True,
            "mappings_count": len(entries),
            "translated_count": exported_count,
            "exported_count": exported_count,
            "skipped_count": len(entries) - exported_count,
            "xml_path": str(xml_path),
            "json_path": str(json_path),
            "backup_path": transaction.get("backup_path"),
            "readback_verified": transaction.get("readback_verified", False),
            "audit_log_written": transaction.get("audit_log_written", False),
        }
        
        if unknown_ids:
            result["warnings"] = {"unknown_logical_ids": unknown_ids}
        
        return result
    
    @classmethod
    def validate_xml(cls, drive_root: Optional[Path] = None) -> Dict[str, Any]:
        json_path = cls.json_path(drive_root)
        xml_path = cls.xml_path(drive_root)
        if not xml_path.exists():
            missing_source = not json_path.exists()
            return {
                "valid": False,
                "error": (
                    "LEDBlinkyInputMap.xml does not exist because "
                    "configs/ledblinky/led_channels.json is missing."
                    if missing_source
                    else "LEDBlinkyInputMap.xml does not exist"
                ),
                "path": str(xml_path),
                "source_json_path": str(json_path),
                "source_json_exists": json_path.exists(),
                "next_action": (
                    "Mapping calibration required downstairs."
                    if missing_source
                    else "Sync LEDBlinky export from the existing channel map."
                ),
            }
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
            controllers = root.findall("ledController")
            ports = root.findall(".//port")
            if root.tag != "LEDBlinkyInputMap":
                raise ValueError(f"Unexpected root element: {root.tag}")
            if not controllers or not ports:
                raise ValueError("XML must contain ledController nodes with mapped ports")
            for controller in controllers:
                controller_type = controller.get("type", "")
                if controller_type not in SUPPORTED_CONTROLLER_PORT_RANGES:
                    raise ValueError(f"Unsupported LEDBlinky controller type: {controller_type or '<missing>'}")
                controller_id = int(controller.get("id", "0"))
                if controller_id < 1:
                    raise ValueError(f"Invalid LEDBlinky controller id: {controller_id}")
                valid_ports = SUPPORTED_CONTROLLER_PORT_RANGES[controller_type]
                for port in controller.findall("port"):
                    number = int(port.get("number", "0"))
                    if number not in valid_ports:
                        raise ValueError(f"Invalid LEDBlinky {controller_type} port number: {number}")
                    # WHY(LED-INPUTMAP-2): vendor control names never contain
                    # spaces; a spaced label is the humanized-label regression
                    # LEDBlinky rejects at game start.
                    label = port.get("label") or ""
                    if not label or " " in label:
                        raise ValueError(f"Non-canonical LEDBlinky port label: {label or '<missing>'}")
            return {
                "valid": True,
                "path": str(xml_path),
                "source_json_path": str(json_path),
                "source_json_exists": json_path.exists(),
                "controller_count": len(controllers),
                "port_count": len(ports),
                "generated_by": root.get("generatedBy", "unknown"),
                "generated_at": root.get("generatedAt", "unknown"),
                "source": root.get("source", ""),
            }
        except (ET.ParseError, TypeError, ValueError) as exc:
            return {
                "valid": False,
                "error": f"XML validation error: {exc}",
                "path": str(xml_path),
                "source_json_path": str(json_path),
                "source_json_exists": json_path.exists(),
            }
    
    @classmethod
    def get_status(cls, drive_root: Optional[Path] = None) -> Dict[str, Any]:
        json_path = cls.json_path(drive_root)
        xml_path = cls.xml_path(drive_root)
        validation = cls.validate_xml(drive_root)
        json_exists = json_path.exists()
        xml_exists = xml_path.exists()
        ready = json_exists and xml_exists and bool(validation.get("valid"))
        return {
            "json_exists": json_exists,
            "json_path": str(json_path),
            "xml_exists": xml_exists,
            "xml_path": str(xml_path),
            "supported_controls": len(LOGICAL_TO_CONTROL),
            "validation": validation,
            "ready": ready,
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
                "Run physical LED roll-call downstairs."
                if ready
                else validation.get("next_action") or validation.get("error")
            ),
        }
