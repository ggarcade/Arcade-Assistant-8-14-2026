"""Translate the canonical LED channel map to LEDBlinky's vendor XML."""

from __future__ import annotations

import difflib
import hashlib
import json
import logging
import re
import secrets
import time
import xml.etree.ElementTree as ET
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from xml.dom import minidom
from xml.parsers import expat
from datetime import datetime

from backend.constants.drive_root import get_drive_root, get_ledblinky_root
from backend.services.led_transaction import transactional_write_set, transactional_write_text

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
    "trackball": "CONTROL_TRACKBALL",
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
    "trackball": "TRACKBALL",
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

SHARED_LEGEND_PREVIEW_TTL_SECONDS = 10 * 60
_SHARED_LEGEND_PREVIEWS: Dict[str, Dict[str, Any]] = {}
_INPUT_CODE_TAG_RE = re.compile(r"<port\b[^>]*\binputCodes=\"[^\"]*\"[^>]*/?>", re.IGNORECASE)
_ATTRIBUTE_RE_TEMPLATE = r'\b{attribute}="([^"]*)"'
_MAME_CABINET_CONTROL_RE = re.compile(
    r"^(?:P[12]_BUTTON[1-8]|P[34]_BUTTON[1-4]|START[1-4]|COIN[1-4])$",
    re.IGNORECASE,
)
_MAME_INPUT_TOKEN_RE = re.compile(r"^(?:JOYCODE|KEYCODE|MOUSECODE)_[A-Z0-9_]+$")


class SharedLegendError(RuntimeError):
    """Raised when the LED and Chuck legends cannot be joined safely."""


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _xml_semantic_events(payload: bytes) -> tuple[tuple[Any, ...], ...]:
    """Return ordered XML events, ignoring formatting whitespace and root generatedAt."""

    events: list[tuple[Any, ...]] = []
    root_seen = False

    def append_text(value: str) -> None:
        if not value:
            return
        if events and events[-1][0] == "text":
            events[-1] = ("text", events[-1][1] + value)
        else:
            events.append(("text", value))

    def start_element(name: str, attributes: Dict[str, str]) -> None:
        nonlocal root_seen
        is_root = not root_seen
        root_seen = True
        events.append((
            "start",
            name,
            tuple(sorted(
                (attribute, value)
                for attribute, value in attributes.items()
                if not (is_root and attribute == "generatedAt")
            )),
        ))

    def reject_doctype(*_declaration: Any) -> None:
        raise ValueError("LEDBlinkyInputMap.xml must not contain a DTD")

    parser = expat.ParserCreate()
    parser.XmlDeclHandler = lambda version, encoding, standalone: events.append((
        "xml-declaration",
        version,
        encoding,
        standalone,
    ))
    parser.StartDoctypeDeclHandler = reject_doctype
    parser.StartElementHandler = start_element
    parser.EndElementHandler = lambda name: events.append(("end", name))
    parser.CharacterDataHandler = append_text
    parser.CommentHandler = lambda value: events.append(("comment", value))
    parser.ProcessingInstructionHandler = (
        lambda target, value: events.append(("pi", target, value))
    )
    parser.Parse(payload, True)
    return tuple(
        event
        for event in events
        if event[0] != "text" or event[1].strip()
    )


def _input_maps_semantically_equal(existing: bytes, candidate: bytes) -> bool:
    """Compare complete XML event streams except for the volatile root timestamp."""

    try:
        return _xml_semantic_events(existing) == _xml_semantic_events(candidate)
    except (expat.ExpatError, TypeError, ValueError):
        return False


def _decode_utf8(payload: bytes, *, label: str) -> tuple[str, bool]:
    has_bom = payload.startswith(b"\xef\xbb\xbf")
    try:
        return payload.decode("utf-8-sig"), has_bom
    except UnicodeDecodeError as exc:
        raise SharedLegendError(f"{label} is not UTF-8: {exc}") from exc


def _encode_utf8(text: str, *, with_bom: bool) -> bytes:
    payload = text.encode("utf-8")
    return (b"\xef\xbb\xbf" + payload) if with_bom else payload


def _attribute(tag: str, name: str) -> str:
    match = re.search(
        _ATTRIBUTE_RE_TEMPLATE.format(attribute=re.escape(name)),
        tag,
        re.IGNORECASE,
    )
    return match.group(1) if match else ""


def _replace_attribute(tag: str, name: str, value: str) -> str:
    pattern = re.compile(
        rf'(\b{re.escape(name)}=")[^"]*(")',
        re.IGNORECASE,
    )
    if not pattern.search(tag):
        raise SharedLegendError(f'LEDBlinky port is missing required "{name}" attribute')
    return pattern.sub(lambda match: f"{match.group(1)}{value}{match.group(2)}", tag, count=1)


def _replace_matching_input_token(current: str, authoritative: str) -> str:
    """Replace only the authoritative token family, preserving vendor fallbacks."""

    token = str(authoritative or "").strip().upper()
    if not _MAME_INPUT_TOKEN_RE.fullmatch(token):
        raise SharedLegendError(f"Unsupported MAME input code in Chuck profile: {authoritative}")
    family = token.split("_", 1)[0] + "_"
    values = [value for value in str(current or "").split("|") if value]
    replaced = False
    updated: list[str] = []
    for value in values:
        if value.upper().startswith(family):
            if not replaced:
                updated.append(token)
                replaced = True
            continue
        updated.append(value)
    if not replaced:
        updated.append(token)
    return "|" + "|".join(updated)


def _shared_legend_blocker_code(message: str) -> str:
    normalized = str(message or "").lower()
    if "mame.ini" in normalized or "controller profile" in normalized or "ctrlr" in normalized:
        return "controller_profile_not_ready"
    if "settings.ini" in normalized or "mamecontrollerfile" in normalized:
        return "ledblinky_settings_not_ready"
    if "inputmap" in normalized or "input map" in normalized or "port" in normalized:
        return "ledblinky_input_map_not_ready"
    if "binding" in normalized:
        return "cabinet_binding_not_ready"
    return "shared_legend_not_ready"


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
    SETTINGS_FILENAME = "Settings.ini"
    MAME_RELATIVE_PATH = Path("Emulators") / "MAME"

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
    def settings_path(cls, drive_root: Optional[Path] = None) -> Path:
        return get_ledblinky_root(cls._drive_root(drive_root)) / cls.SETTINGS_FILENAME

    @classmethod
    def mame_root(cls, drive_root: Optional[Path] = None) -> Path:
        return cls._drive_root(drive_root) / cls.MAME_RELATIVE_PATH

    @classmethod
    def resolve_active_mame_controller_profile(
        cls,
        drive_root: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Resolve the exact controller profile selected by the live MAME ini."""

        root = cls._drive_root(drive_root)
        mame_root = cls.mame_root(root)
        ini_path = mame_root / "mame.ini"
        if not ini_path.exists():
            raise SharedLegendError(f"MAME mame.ini is missing: {ini_path}")
        ini_bytes = ini_path.read_bytes()
        ini_text, _with_bom = _decode_utf8(ini_bytes, label="MAME mame.ini")

        ctrlr_matches = re.findall(
            r"^[ \t]*ctrlr[ \t]+([^#;\r\n]+?)[ \t]*\r?$",
            ini_text,
            re.IGNORECASE | re.MULTILINE,
        )
        profiles = {
            value.strip()
            for value in ctrlr_matches
            if value.strip() and value.strip().lower() not in {"none", "default"}
        }
        if len(profiles) != 1:
            raise SharedLegendError(
                "MAME controller profile selection is missing or ambiguous in "
                f"{ini_path}: {sorted(profiles)}"
            )
        profile_name = next(iter(profiles))
        if Path(profile_name).suffix and Path(profile_name).suffix.lower() != ".cfg":
            raise SharedLegendError(f"Unsupported MAME controller profile name: {profile_name}")
        profile_filename = profile_name if profile_name.lower().endswith(".cfg") else f"{profile_name}.cfg"

        path_matches = re.findall(
            r"^[ \t]*ctrlrpath[ \t]+([^#\r\n]+?)[ \t]*\r?$",
            ini_text,
            re.IGNORECASE | re.MULTILINE,
        )
        raw_paths = path_matches[-1].strip() if path_matches else "ctrlr"
        candidates: list[Path] = []
        for raw_path in re.split(r"[;]", raw_paths):
            value = raw_path.strip().strip('"')
            if not value:
                continue
            base = Path(value)
            if not base.is_absolute():
                base = mame_root / base
            candidate = (base / profile_filename).resolve()
            if candidate.exists() and candidate not in candidates:
                candidates.append(candidate)
        if len(candidates) != 1:
            raise SharedLegendError(
                f"Active MAME controller profile could not be resolved uniquely: {profile_name}; "
                f"found {len(candidates)} matching files"
            )
        profile_path = candidates[0]
        try:
            profile_path.relative_to(root.resolve())
        except ValueError as exc:
            raise SharedLegendError(
                f"Active MAME controller profile is outside the cabinet drive: {profile_path}"
            ) from exc
        return {
            "profile_name": Path(profile_filename).stem,
            "profile_path": profile_path,
            "profile_relative_path": profile_path.relative_to(root.resolve()).as_posix(),
            "profile_sha256": _sha256_bytes(profile_path.read_bytes()),
            "mame_ini_path": ini_path,
            "mame_ini_relative_path": ini_path.relative_to(root.resolve()).as_posix(),
            "mame_ini_sha256": _sha256_bytes(ini_bytes),
        }

    @classmethod
    def _load_controller_sequences(cls, profile_path: Path) -> Dict[str, str]:
        try:
            root = ET.parse(profile_path).getroot()
        except (ET.ParseError, OSError) as exc:
            raise SharedLegendError(
                f"Active MAME controller profile is invalid: {profile_path}: {exc}"
            ) from exc
        sequences: Dict[str, str] = {}
        for port in root.findall(".//port"):
            control = str(port.get("type") or port.get("tag") or "").strip().upper()
            if not _MAME_CABINET_CONTROL_RE.fullmatch(control):
                continue
            standard = next(
                (
                    node
                    for node in port.findall("newseq")
                    if str(node.get("type") or "").strip().lower() == "standard"
                ),
                None,
            )
            code = str(standard.text or "").strip().upper() if standard is not None else ""
            if not _MAME_INPUT_TOKEN_RE.fullmatch(code):
                raise SharedLegendError(
                    f"Active MAME controller profile has an unsupported standard sequence "
                    f"for {control}: {code or '<missing>'}"
                )
            previous = sequences.get(control)
            if previous and previous != code:
                raise SharedLegendError(
                    f"Active MAME controller profile defines conflicting sequences for {control}"
                )
            sequences[control] = code
        if not sequences:
            raise SharedLegendError(
                f"Active MAME controller profile contains no P1-P4 cabinet controls: {profile_path}"
            )
        duplicates: Dict[str, list[str]] = {}
        for control, code in sequences.items():
            duplicates.setdefault(code, []).append(control)
        collisions = {
            code: controls
            for code, controls in duplicates.items()
            if len(controls) > 1
        }
        if collisions:
            raise SharedLegendError(
                f"Active MAME controller profile reuses physical input codes: {collisions}"
            )
        return sequences

    @classmethod
    def _load_binding_sequences(
        cls,
        drive_root: Optional[Path] = None,
    ) -> Optional[Dict[str, str]]:
        """Return v3 attestation codes, or None when no trusted attestation exists."""

        root = cls._drive_root(drive_root)
        binding_path = root / "config" / "mappings" / "cabinet_bindings.json"
        if not binding_path.exists():
            return None
        try:
            document = json.loads(binding_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SharedLegendError(f"Cabinet binding record is unreadable: {exc}") from exc
        if (
            not isinstance(document, dict)
            or int(document.get("version") or 0) < 3
            or document.get("schema_version") != "cabinet_binding.v3"
        ):
            return None
        if document.get("missing_controls"):
            raise SharedLegendError("Cabinet binding record is incomplete")
        bindings = document.get("bindings")
        if not isinstance(bindings, dict):
            raise SharedLegendError("Cabinet binding record has no bindings")

        from backend.services.mame_config_generator import (
            _convert_captured_to_mame_joycode,
            _get_keycode_for_control,
        )

        sequences: Dict[str, str] = {}
        for logical, binding in bindings.items():
            vendor_control = LOGICAL_TO_CONTROL.get(str(logical).strip().lower())
            if not vendor_control or not _MAME_CABINET_CONTROL_RE.fullmatch(vendor_control):
                continue
            captured = binding.get("input") if isinstance(binding, dict) else None
            if not isinstance(captured, dict) or not captured.get("keycode"):
                raise SharedLegendError(f"Cabinet binding is missing captured input for {logical}")
            if captured.get("source_matches_cabinet") is False:
                raise SharedLegendError(
                    f"Cabinet binding for {logical} came from a non-authoritative source"
                )
            input_mode = str(captured.get("input_mode") or "xinput").strip().lower()
            if input_mode == "keyboard":
                code = _get_keycode_for_control(str(logical), captured)
            else:
                code = _convert_captured_to_mame_joycode(
                    str(captured["keycode"]),
                    str(logical),
                )
            normalized = str(code or "").strip().upper()
            if not _MAME_INPUT_TOKEN_RE.fullmatch(normalized):
                raise SharedLegendError(
                    f"Cabinet binding produced an unsupported input code for {logical}: {normalized}"
                )
            sequences[vendor_control] = normalized
        if not sequences:
            raise SharedLegendError("Cabinet binding record contains no LED-addressable controls")
        return sequences

    @classmethod
    def resolve_shared_input_codes(
        cls,
        drive_root: Optional[Path] = None,
    ) -> tuple[Dict[str, str], Dict[str, Any]]:
        """Resolve codes from Chuck and use cabinet bindings only as evidence."""

        root = cls._drive_root(drive_root)
        controller = cls.resolve_active_mame_controller_profile(root)
        controller_sequences = cls._load_controller_sequences(controller["profile_path"])
        binding_sequences = cls._load_binding_sequences(root)
        attestation = "missing"
        if binding_sequences is not None:
            missing = sorted(set(controller_sequences) - set(binding_sequences))
            unexpected = sorted(set(binding_sequences) - set(controller_sequences))
            conflicts = {
                control: {
                    "binding": binding_sequences[control],
                    "controller": controller_sequences[control],
                }
                for control in sorted(set(binding_sequences) & set(controller_sequences))
                if binding_sequences[control] != controller_sequences[control]
            }
            if missing or unexpected or conflicts:
                raise SharedLegendError(
                    "Cabinet binding attestation does not agree with the active Chuck "
                    f"controller profile; missing={missing}, unexpected={unexpected}, "
                    f"conflicts={conflicts}"
                )
            attestation = "matched"
        return controller_sequences, {
            "input_code_source": "active_chuck_controller_profile",
            "binding_attestation": attestation,
            **{
                key: str(value) if isinstance(value, Path) else value
                for key, value in controller.items()
            },
        }
    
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
    def _resolve_shared_input_code_string(
        cls,
        logical_id: str,
        vendor_codes: Dict[str, str],
        shared_codes: Dict[str, str],
    ) -> Optional[str]:
        base_id, _component = cls._split_rgb_component(logical_id)
        control_name = LOGICAL_TO_CONTROL.get(base_id)
        current = cls._resolve_input_codes(logical_id, vendor_codes)
        if not control_name or not _MAME_CABINET_CONTROL_RE.fullmatch(control_name):
            return current
        authoritative = shared_codes.get(control_name)
        if not authoritative:
            raise SharedLegendError(
                f"Shared legend has no authoritative input code for {control_name}"
            )
        return _replace_matching_input_token(current or "", authoritative)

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
        requires_shared_legend = any(
            _MAME_CABINET_CONTROL_RE.fullmatch(
                LOGICAL_TO_CONTROL.get(cls._split_rgb_component(entry["logical_id"])[0], "")
            )
            for entry in entries
        )
        if requires_shared_legend:
            try:
                shared_codes, shared_source = cls.resolve_shared_input_codes(root_path)
            except SharedLegendError as exc:
                return {
                    "success": False,
                    "error": str(exc),
                    "blocker_code": _shared_legend_blocker_code(str(exc)),
                }
        else:
            shared_codes = {}
            shared_source = {"input_code_source": "vendor_non_cabinet_controls"}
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
                try:
                    input_codes = cls._resolve_shared_input_code_string(
                        logical_id,
                        vendor_codes,
                        shared_codes,
                    )
                except SharedLegendError as exc:
                    return {
                        "success": False,
                        "error": str(exc),
                        "blocker_code": _shared_legend_blocker_code(str(exc)),
                    }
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

        semantically_unchanged = False
        if xml_path.exists():
            try:
                semantically_unchanged = _input_maps_semantically_equal(
                    xml_path.read_bytes(),
                    xml_str.encode("utf-8"),
                )
            except OSError:
                semantically_unchanged = False

        if semantically_unchanged:
            transaction = {
                "backup_path": None,
                "readback_verified": True,
                "audit_log_written": False,
            }
            logger.info(
                "[Translator] Preserved byte-identical existing XML for %s mappings at %s",
                exported_count,
                xml_path,
            )
        else:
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
            "shared_legend_source": shared_source,
        }
        if semantically_unchanged:
            result["status"] = "no_changes"
        
        if unknown_ids:
            result["warnings"] = {"unknown_logical_ids": unknown_ids}
        
        return result

    @classmethod
    def _patch_existing_input_map(
        cls,
        current_text: str,
        shared_codes: Dict[str, str],
    ) -> tuple[str, list[Dict[str, Any]]]:
        try:
            root = ET.fromstring(current_text)
        except ET.ParseError as exc:
            raise SharedLegendError(f"LEDBlinkyInputMap.xml is invalid: {exc}") from exc
        if root.tag != "LEDBlinkyInputMap":
            raise SharedLegendError(
                f"LEDBlinkyInputMap.xml has an unexpected root element: {root.tag}"
            )

        addresses: Dict[str, list[Dict[str, str]]] = {}
        for controller in root.findall("ledController"):
            controller_id = str(controller.get("id") or "").strip()
            for port in controller.findall("port"):
                label = str(port.get("label") or "").strip().upper()
                if _MAME_CABINET_CONTROL_RE.fullmatch(label):
                    addresses.setdefault(label, []).append(
                        {
                            "controller_id": controller_id,
                            "port": str(port.get("number") or "").strip(),
                        }
                    )
        required = sorted(addresses)
        missing = [label for label in required if label not in shared_codes]
        if missing:
            raise SharedLegendError(
                f"Shared legend is missing input codes required by LEDBlinkyInputMap.xml: {missing}"
            )

        observed_before: Dict[str, set[str]] = {}
        observed_after: Dict[str, set[str]] = {}

        def replace_tag(match: re.Match[str]) -> str:
            tag = match.group(0)
            label = _attribute(tag, "label").strip().upper()
            if label not in addresses:
                return tag
            current = _attribute(tag, "inputCodes")
            updated = _replace_matching_input_token(current, shared_codes[label])
            observed_before.setdefault(label, set()).add(current)
            observed_after.setdefault(label, set()).add(updated)
            return _replace_attribute(tag, "inputCodes", updated)

        updated_text = _INPUT_CODE_TAG_RE.sub(replace_tag, current_text)
        unvisited = [label for label in required if label not in observed_before]
        if unvisited:
            raise SharedLegendError(
                f"LEDBlinkyInputMap.xml controls could not be patched safely: {unvisited}"
            )
        inconsistent = {
            label: sorted(values)
            for label, values in observed_before.items()
            if len(values) > 1
        }
        if inconsistent:
            raise SharedLegendError(
                f"LEDBlinkyInputMap.xml has inconsistent RGB input codes: {inconsistent}"
            )

        mismatches = []
        for label in required:
            before = next(iter(observed_before[label]))
            after = next(iter(observed_after[label]))
            if before != after:
                mismatches.append(
                    {
                        "control": label,
                        "addresses": addresses[label],
                        "before": before,
                        "after": after,
                        "authoritative_code": shared_codes[label],
                    }
                )
        return updated_text, mismatches

    @classmethod
    def _patch_mame_controller_setting(
        cls,
        current_text: str,
        profile_path: Path,
    ) -> tuple[str, bool, str]:
        pattern = re.compile(
            r"^([ \t]*MameControllerFile[ \t]*=)[^\r\n]*",
            re.IGNORECASE | re.MULTILINE,
        )
        matches = list(pattern.finditer(current_text))
        if len(matches) != 1:
            raise SharedLegendError(
                "LEDBlinky Settings.ini must contain exactly one MameControllerFile setting"
            )
        expected = str(profile_path)
        current_value = matches[0].group(0).split("=", 1)[1].strip()
        updated = pattern.sub(
            lambda match: f"{match.group(1)}{expected}",
            current_text,
            count=1,
        )
        return updated, current_value.lower() != expected.lower(), current_value

    @staticmethod
    def _input_map_semantic_fingerprint(input_map_text: str) -> str:
        """Fingerprint cabinet control meaning without depending on XML formatting."""

        try:
            root = ET.fromstring(input_map_text)
        except ET.ParseError as exc:
            raise SharedLegendError(f"LEDBlinkyInputMap.xml is invalid: {exc}") from exc
        semantics = []
        for controller in root.findall("ledController"):
            controller_id = str(controller.get("id") or "").strip()
            for port in controller.findall("port"):
                label = str(port.get("label") or "").strip().upper()
                if not _MAME_CABINET_CONTROL_RE.fullmatch(label):
                    continue
                semantics.append(
                    {
                        "controller_id": controller_id,
                        "port": str(port.get("number") or "").strip(),
                        "label": label,
                        "type": str(port.get("type") or "").strip().upper(),
                        "input_codes": [
                            token.strip().upper()
                            for token in str(port.get("inputCodes") or "").split("|")
                            if token.strip()
                        ],
                    }
                )
        if not semantics:
            raise SharedLegendError(
                "LEDBlinkyInputMap.xml contains no P1/P2 cabinet control semantics"
            )
        return _sha256_bytes(
            json.dumps(
                sorted(
                    semantics,
                    key=lambda item: (
                        item["controller_id"],
                        0 if item["port"].isdigit() else 1,
                        int(item["port"]) if item["port"].isdigit() else item["port"],
                        item["label"],
                        item["type"],
                    ),
                ),
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
        )

    @staticmethod
    def _unified_diff(before: str, after: str, label: str) -> str:
        return "".join(
            difflib.unified_diff(
                before.splitlines(keepends=True),
                after.splitlines(keepends=True),
                fromfile=f"{label}:before",
                tofile=f"{label}:after",
            )
        )

    @classmethod
    def _build_shared_legend_proposal(
        cls,
        drive_root: Optional[Path] = None,
    ) -> Dict[str, Any]:
        root = cls._drive_root(drive_root).resolve()
        input_map_path = cls.xml_path(root).resolve()
        settings_path = cls.settings_path(root).resolve()
        for path, label in (
            (input_map_path, "LEDBlinkyInputMap.xml"),
            (settings_path, "LEDBlinky Settings.ini"),
        ):
            if not path.exists():
                raise SharedLegendError(f"{label} is missing: {path}")

        shared_codes, source = cls.resolve_shared_input_codes(root)
        profile_path = Path(str(source["profile_path"])).resolve()

        input_before = input_map_path.read_bytes()
        input_text, input_bom = _decode_utf8(
            input_before,
            label="LEDBlinkyInputMap.xml",
        )
        input_updated, mismatches = cls._patch_existing_input_map(
            input_text,
            shared_codes,
        )
        input_after = _encode_utf8(input_updated, with_bom=input_bom)

        settings_before = settings_path.read_bytes()
        settings_text, settings_bom = _decode_utf8(
            settings_before,
            label="LEDBlinky Settings.ini",
        )
        settings_updated, settings_mismatch, previous_controller_file = (
            cls._patch_mame_controller_setting(settings_text, profile_path)
        )
        settings_after = _encode_utf8(settings_updated, with_bom=settings_bom)
        semantic_fingerprint = cls._input_map_semantic_fingerprint(input_updated)

        writes = []
        diffs: Dict[str, str] = {}
        for path, before, after, label in (
            (input_map_path, input_before, input_after, cls.TARGET_FILENAME),
            (settings_path, settings_before, settings_after, cls.SETTINGS_FILENAME),
        ):
            if before == after:
                continue
            before_text, _ = _decode_utf8(before, label=label)
            after_text, _ = _decode_utf8(after, label=label)
            writes.append(
                {
                    "target_path": path,
                    "expected_before": before,
                    "payload": after,
                }
            )
            diffs[path.relative_to(root).as_posix()] = cls._unified_diff(
                before_text,
                after_text,
                path.relative_to(root).as_posix(),
            )

        fingerprint = hashlib.sha256()
        for path, before, after in (
            (input_map_path, input_before, input_after),
            (settings_path, settings_before, settings_after),
        ):
            fingerprint.update(str(path).encode("utf-8"))
            fingerprint.update(b"\0")
            fingerprint.update(before)
            fingerprint.update(b"\0")
            fingerprint.update(after)
            fingerprint.update(b"\0")
        fingerprint.update(str(source.get("profile_sha256") or "").encode("ascii"))

        return {
            "fingerprint": fingerprint.hexdigest(),
            "created_at": time.time(),
            "expires_at": time.time() + SHARED_LEGEND_PREVIEW_TTL_SECONDS,
            "writes": writes,
            "mismatches": mismatches,
            "settings_mismatch": settings_mismatch,
            "previous_mame_controller_file": previous_controller_file,
            "expected_mame_controller_file": str(profile_path),
            "targets": [
                Path(write["target_path"]).relative_to(root).as_posix()
                for write in writes
            ],
            "diffs": diffs,
            "source": source,
            "shared_codes": shared_codes,
            "semantic_fingerprint": semantic_fingerprint,
            "drive_root": root,
        }

    @classmethod
    def _public_shared_legend_result(
        cls,
        proposal: Dict[str, Any],
        *,
        preview_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        has_changes = bool(proposal["writes"])
        return {
            "status": "ready" if has_changes else "in_sync",
            "ready": True,
            "has_changes": has_changes,
            "preview_id": preview_id,
            "expires_at": proposal["expires_at"] if preview_id else None,
            "mismatch_count": len(proposal["mismatches"]),
            "mismatches": proposal["mismatches"],
            "settings_mismatch": proposal["settings_mismatch"],
            "previous_mame_controller_file": proposal["previous_mame_controller_file"],
            "expected_mame_controller_file": proposal["expected_mame_controller_file"],
            "targets": proposal["targets"],
            "diffs": proposal["diffs"],
            "sources": proposal["source"],
            "semantic_fingerprint": proposal["semantic_fingerprint"],
            "blockers": [],
            "blocker_codes": [],
            "physical_verified": False,
        }

    @classmethod
    def preview_shared_legend(
        cls,
        drive_root: Optional[Path] = None,
    ) -> Dict[str, Any]:
        now = time.time()
        for token, entry in list(_SHARED_LEGEND_PREVIEWS.items()):
            if float(entry.get("expires_at") or 0) <= now:
                _SHARED_LEGEND_PREVIEWS.pop(token, None)
        try:
            proposal = cls._build_shared_legend_proposal(drive_root)
        except SharedLegendError as exc:
            return {
                "status": "blocked",
                "ready": False,
                "has_changes": False,
                "preview_id": None,
                "mismatch_count": 0,
                "mismatches": [],
                "targets": [],
                "diffs": {},
                "blockers": [str(exc)],
                "blocker_codes": [_shared_legend_blocker_code(str(exc))],
                "physical_verified": False,
            }
        preview_id = secrets.token_hex(32)
        _SHARED_LEGEND_PREVIEWS[preview_id] = proposal
        return cls._public_shared_legend_result(proposal, preview_id=preview_id)

    @classmethod
    def shared_legend_status(
        cls,
        drive_root: Optional[Path] = None,
    ) -> Dict[str, Any]:
        try:
            proposal = cls._build_shared_legend_proposal(drive_root)
        except SharedLegendError as exc:
            return {
                "status": "blocked",
                "ready": False,
                "mismatch_count": 0,
                "settings_match": False,
                "blockers": [str(exc)],
                "blocker_codes": [_shared_legend_blocker_code(str(exc))],
                "physical_verified": False,
            }
        result = cls._public_shared_legend_result(proposal)
        result["ready"] = not result["has_changes"]
        result["status"] = "ready" if result["ready"] else "repair_required"
        result["settings_match"] = not proposal["settings_mismatch"]
        return result

    @classmethod
    def apply_shared_legend(
        cls,
        preview_id: str,
        *,
        drive_root: Optional[Path] = None,
        updated_by: str,
    ) -> Dict[str, Any]:
        proposal = _SHARED_LEGEND_PREVIEWS.get(str(preview_id or ""))
        if not proposal or float(proposal.get("expires_at") or 0) <= time.time():
            _SHARED_LEGEND_PREVIEWS.pop(str(preview_id or ""), None)
            raise SharedLegendError(
                "Shared legend preview is missing or expired; preview again before applying"
            )
        root = cls._drive_root(drive_root).resolve()
        if Path(proposal["drive_root"]).resolve() != root:
            raise SharedLegendError("Shared legend preview belongs to another cabinet drive")
        current = cls._build_shared_legend_proposal(root)
        if current["fingerprint"] != proposal["fingerprint"]:
            raise SharedLegendError(
                "Shared legend preview is stale because the InputMap, Settings, "
                "MAME controller selection, or Chuck profile changed"
            )
        if not proposal["writes"]:
            _SHARED_LEGEND_PREVIEWS.pop(preview_id, None)
            return {
                "status": "no_changes",
                **cls._public_shared_legend_result(proposal),
            }
        transaction = transactional_write_set(
            drive_root=root,
            writes=proposal["writes"],
            audit_entry={
                "scope": "ledblinky_shared_legend",
                "action": "shared_legend_apply",
                "updated_by": str(updated_by or "unknown"),
                "input_code_source": proposal["source"]["input_code_source"],
                "controller_profile": proposal["source"]["profile_relative_path"],
                "mismatch_count": len(proposal["mismatches"]),
            },
        )
        _SHARED_LEGEND_PREVIEWS.pop(preview_id, None)
        status = cls.shared_legend_status(root)
        if not status.get("ready"):
            raise SharedLegendError(
                "Shared legend files were written but semantic readback did not agree"
            )
        return {
            "status": "applied",
            "preview_id": preview_id,
            "transaction": transaction,
            "semantic_readback": status,
            "mismatch_count": len(proposal["mismatches"]),
            "mismatches": proposal["mismatches"],
            "sources": proposal["source"],
            "physical_verified": False,
        }
    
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
            cabinet_labels = {
                str(port.get("label") or "").strip().upper()
                for port in ports
                if _MAME_CABINET_CONTROL_RE.fullmatch(
                    str(port.get("label") or "").strip().upper()
                )
            }
            if cabinet_labels:
                shared_codes, shared_source = cls.resolve_shared_input_codes(drive_root)
                current_text, _with_bom = _decode_utf8(
                    xml_path.read_bytes(),
                    label="LEDBlinkyInputMap.xml",
                )
                _updated, mismatches = cls._patch_existing_input_map(
                    current_text,
                    shared_codes,
                )
                if mismatches:
                    controls = [entry["control"] for entry in mismatches]
                    raise ValueError(
                        "LEDBlinkyInputMap.xml disagrees with the shared Chuck legend for "
                        + ", ".join(controls)
                    )
            else:
                shared_source = {"input_code_source": "vendor_non_cabinet_controls"}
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
                "shared_legend_source": shared_source,
            }
        except (ET.ParseError, OSError, SharedLegendError, TypeError, ValueError) as exc:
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
