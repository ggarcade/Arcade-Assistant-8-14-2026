"""Atomiswave authentic LED lighting lane.

Atomiswave titles launch through RetroArch's flycast core, so LEDBlinky's
configured vocabulary ({MAME, OTHER} on this cabinet) lands them on the
generic OTHER layout. None of the vendor databases (LEDBlinkyControls.xml,
Controls.ini, Colors.ini) know these roms — the controls project predates
Atomiswave-in-MAME — so the authentic per-game panel data is authored once in
``backend/configs/atomiswave_lighting_map.json`` and rendered into a
dedicated, marker-owned ``<emulator emuname="Atomiswave">`` section.

The LaunchBox platform XML is the roster driver (coverage truth), never the
control truth: ``roster_diff`` keeps the curated map and the catalog from
drifting apart on this build or any clone.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from xml.sax.saxutils import escape as _sax_escape


MAP_SCHEMA = "atomiswave_lighting_map.v1"
SECTION_EMUNAME = "Atomiswave"
# Ownership marker mirrors the Natural Fit guard philosophy: the lane only
# ever replaces a section it generated itself; anything else is operator-owned
# and the apply refuses instead of clobbering.
OWNERSHIP_MARKER = "Arcade Assistant Atomiswave lane (generated - do not hand edit)"

_SECTION_RE = re.compile(
    r'[ \t]*<emulator\b[^>]*\bemuname="Atomiswave"[^>]*>.*?</emulator>\r?\n?',
    re.IGNORECASE | re.DOTALL,
)

DEFAULT_MAP_PATH = Path(__file__).resolve().parents[1] / "configs" / "atomiswave_lighting_map.json"


class AtomiswaveLaneError(RuntimeError):
    """Raised when the lane cannot proceed safely."""


def _xml_escape(value: Any) -> str:
    return _sax_escape(str(value if value is not None else ""), {'"': "&quot;"})


def load_map(path: Optional[Path] = None) -> Dict[str, Any]:
    """Load and validate the curated Atomiswave lighting map."""

    map_path = Path(path) if path else DEFAULT_MAP_PATH
    try:
        payload = json.loads(map_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AtomiswaveLaneError(f"Cannot read lighting map {map_path}: {exc}") from exc
    if payload.get("schema_version") != MAP_SCHEMA:
        raise AtomiswaveLaneError(
            f"Lighting map schema is {payload.get('schema_version')!r}; expected {MAP_SCHEMA!r}."
        )
    games = payload.get("games")
    if not isinstance(games, list) or not games:
        raise AtomiswaveLaneError("Lighting map has no games.")
    seen: set[str] = set()
    for game in games:
        rom = str(game.get("rom") or "").strip()
        if not rom:
            raise AtomiswaveLaneError("Lighting map contains a game without a rom name.")
        if rom in seen:
            raise AtomiswaveLaneError(f"Lighting map lists rom '{rom}' more than once.")
        seen.add(rom)
        if str(game.get("confidence")) not in {"confirmed", "provisional"}:
            raise AtomiswaveLaneError(f"{rom}: confidence must be 'confirmed' or 'provisional'.")
        buttons = game.get("buttons")
        if not isinstance(buttons, list) or not buttons:
            raise AtomiswaveLaneError(f"{rom}: at least one button is required.")
        for entry in buttons:
            number = entry.get("button")
            if not isinstance(number, int) or not 1 <= number <= 8:
                raise AtomiswaveLaneError(f"{rom}: button numbers must be integers 1-8.")
        players = game.get("num_players")
        if not isinstance(players, int) or not 1 <= players <= 4:
            raise AtomiswaveLaneError(f"{rom}: num_players must be an integer 1-4.")
    excluded = payload.get("excluded") or []
    if not isinstance(excluded, list):
        raise AtomiswaveLaneError("Lighting map 'excluded' must be a list.")
    for entry in excluded:
        rom = str((entry or {}).get("rom") or "").strip()
        reason = str((entry or {}).get("reason") or "").strip()
        if not rom or not reason:
            raise AtomiswaveLaneError("Every excluded entry needs a rom and a reason.")
        if rom in seen:
            raise AtomiswaveLaneError(f"'{rom}' is both mapped and excluded; pick one.")
    return payload


def roster_diff(map_payload: Dict[str, Any], platform_xml_path: Path) -> Dict[str, List[str]]:
    """Compare the curated map against the LaunchBox platform roster."""

    try:
        root = ET.parse(platform_xml_path).getroot()
    except (OSError, ET.ParseError) as exc:
        raise AtomiswaveLaneError(f"Cannot read platform roster {platform_xml_path}: {exc}") from exc
    roster: set[str] = set()
    for node in root.iter("Game"):
        app_path = str(node.findtext("ApplicationPath") or "").strip()
        if app_path:
            roster.add(Path(app_path.replace("\\", "/")).stem)
    mapped = {str(game["rom"]) for game in map_payload["games"]}
    excluded = {str(entry["rom"]) for entry in map_payload.get("excluded") or []}
    return {
        # Excluded roms are accounted-for coverage: deliberately unlit by
        # operator decision, so they never read as drift.
        "missing_from_map": sorted(roster - mapped - excluded),
        "not_in_roster": sorted(mapped - roster),
        "excluded_in_roster": sorted(excluded & roster),
    }


def _render_group(game: Dict[str, Any]) -> List[str]:
    players = int(game["num_players"])
    alternating = "1" if game.get("alternating") else "0"
    lines = [
        f'<controlGroup groupName="{_xml_escape(game["rom"])}" voice="{_xml_escape(game.get("voice") or game.get("title"))}" '
        f'numPlayers="{players}" alternating="{alternating}">'
    ]
    joystick = game.get("joystick") or {}
    for player in range(1, players + 1):
        lines.append(f'  <player number="{player}">')
        if joystick:
            for direction in ("UP", "DOWN", "LEFT", "RIGHT"):
                lines.append(
                    f'    <control name="P{player}_JOYSTICK_{direction}" '
                    f'voice="{_xml_escape(joystick.get("voice"))}" color="{_xml_escape(joystick.get("color"))}"/>'
                )
        for entry in sorted(game["buttons"], key=lambda item: int(item["button"])):
            lines.append(
                f'    <control name="P{player}_BUTTON{int(entry["button"])}" '
                f'voice="{_xml_escape(entry.get("voice"))}" color="{_xml_escape(entry.get("color"))}"/>'
            )
        lines.append("  </player>")
    lines.append("</controlGroup>")
    return lines


def render_section(map_payload: Dict[str, Any]) -> str:
    """Render the marker-owned Atomiswave emulator section (2-space file style)."""

    lines = [f'<emulator emuname="{SECTION_EMUNAME}" emuDesc="{_xml_escape(OWNERSHIP_MARKER)}">']
    for game in map_payload["games"]:
        lines.extend("  " + line for line in _render_group(game))
    lines.append("</emulator>")
    return "\n".join("  " + line for line in lines)


def _existing_section(text: str) -> Optional[re.Match]:
    return _SECTION_RE.search(text)


def _section_is_owned(section_text: str) -> bool:
    return OWNERSHIP_MARKER in section_text


def preview(controls_path: Path, map_payload: Dict[str, Any]) -> Dict[str, Any]:
    """Read-only report of what apply would do."""

    controls_path = Path(controls_path)
    try:
        text = controls_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise AtomiswaveLaneError(f"Cannot read {controls_path}: {exc}") from exc
    current = _existing_section(text)
    owned = bool(current and _section_is_owned(current.group(0)))
    if current and not owned:
        action = "blocked_operator_owned"
    elif current:
        action = "replace"
    else:
        action = "create"
    return {
        "controls_path": str(controls_path),
        "section_present": bool(current),
        "owned": owned,
        "action": action,
        "group_count": len(map_payload["games"]),
        "provisional": sorted(
            str(game["rom"]) for game in map_payload["games"] if game.get("confidence") == "provisional"
        ),
    }


def apply(controls_path: Path, map_payload: Dict[str, Any], backup_dir: Path) -> Dict[str, Any]:
    """Inject or replace the marker-owned Atomiswave section, transactionally.

    Backup first, atomic write, then a readback parse that proves both the XML
    health of the whole file and that the Atomiswave vocabulary is visible to
    the same ``iter("emulator")`` walk blinky_service uses at runtime.
    """

    controls_path = Path(controls_path)
    report = preview(controls_path, map_payload)
    if report["action"] == "blocked_operator_owned":
        raise AtomiswaveLaneError(
            "LEDBlinkyControls.xml already has an Atomiswave emulator section without the "
            "Arcade Assistant ownership marker; refusing to overwrite operator work."
        )
    text = controls_path.read_text(encoding="utf-8")

    section = render_section(map_payload)
    if report["action"] == "replace":
        match = _existing_section(text)
        new_text = text[: match.start()] + section + "\n" + text[match.end() :]
    else:
        anchor = text.rfind("</emulator>")
        if anchor >= 0:
            insert_at = anchor + len("</emulator>")
            new_text = text[:insert_at] + "\n" + section + text[insert_at:]
        else:
            closing = text.rfind("</dat>")
            if closing < 0:
                raise AtomiswaveLaneError("LEDBlinkyControls.xml has no </emulator> or </dat> anchor.")
            new_text = text[:closing] + section + "\n" + text[closing:]

    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_path = backup_dir / f"{stamp}_LEDBlinkyControls.xml"
    backup_path.write_bytes(controls_path.read_bytes())

    fd, tmp_name = tempfile.mkstemp(dir=str(controls_path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(new_text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, controls_path)
    except OSError:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise

    try:
        root = ET.parse(controls_path).getroot()
    except ET.ParseError as exc:
        controls_path.write_bytes(backup_path.read_bytes())
        raise AtomiswaveLaneError(f"Readback parse failed; restored backup: {exc}") from exc
    emunames = {str(node.get("emuname") or "") for node in root.iter("emulator")}
    groups = sum(
        1
        for node in root.iter("emulator")
        if str(node.get("emuname")) == SECTION_EMUNAME
        for _ in node.iter("controlGroup")
    )
    if SECTION_EMUNAME not in emunames or groups != len(map_payload["games"]):
        controls_path.write_bytes(backup_path.read_bytes())
        raise AtomiswaveLaneError(
            f"Readback verification failed (vocabulary={sorted(emunames)}, groups={groups}); restored backup."
        )
    return {
        "action": report["action"],
        "controls_path": str(controls_path),
        "backup": str(backup_path),
        "groups": groups,
        "vocabulary": sorted(name for name in emunames if name),
        "provisional": report["provisional"],
    }
