"""Narrow managed-control-group bridge for commercial LEDBlinky."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
import re
from pathlib import Path
from typing import Any, Dict, Optional
from xml.sax.saxutils import quoteattr

from .led_blinky_translator import (
    DEFAULT_INPUT_CODES,
    LOGICAL_TO_CONTROL,
    SPECIAL_VENDOR_LABELS,
)


class LEDVendorControlGroupError(RuntimeError):
    """Raised when a vendor control group cannot be safely managed."""


class LEDVendorControlGroupBridge:
    """Render and merge AA-owned per-ROM groups into MAME or OTHER only."""

    CONTROLS_RELATIVE = Path("LEDBlinky/LEDBlinkyControls.xml")
    INPUT_MAP_RELATIVE = Path("LEDBlinky/LEDBlinkyInputMap.xml")
    NATURAL_FIT_RELATIVE = Path("config/mappings/natural_fit.json")
    LANES = {"MAME", "OTHER"}
    _PORT_CODES_RE = re.compile(
        r'<port\b[^>]*\blabel="([^"]+)"[^>]*\binputCodes="([^"]*)"',
        re.IGNORECASE,
    )

    def __init__(self, drive_root: Path) -> None:
        self.drive_root = Path(drive_root)
        self.controls_path = self.drive_root / self.CONTROLS_RELATIVE

    @staticmethod
    def _newline(text: str) -> str:
        return "\r\n" if "\r\n" in text else "\n"

    @staticmethod
    def _normalized_rom(rom: str) -> str:
        value = str(rom or "").strip()
        if not value or any(char in value for char in {'"', "<", ">"}):
            raise LEDVendorControlGroupError("A safe, non-empty ROM identity is required")
        return value

    @classmethod
    def _lane(cls, lane: str) -> str:
        value = str(lane or "").strip().upper()
        if value not in cls.LANES:
            raise LEDVendorControlGroupError("Vendor lane must be MAME or OTHER")
        return value

    @staticmethod
    def _emulator_pattern(lane: str) -> re.Pattern[str]:
        return re.compile(
            rf'<emulator\b[^>]*\bemuname="{re.escape(lane)}"[^>]*>.*?</emulator>',
            re.IGNORECASE | re.DOTALL,
        )

    @staticmethod
    def _group_pattern(rom: str) -> re.Pattern[str]:
        # Match the serialized XML attribute, not the operator-facing ROM text.
        # LaunchBox names commonly contain ampersands, which quoteattr writes as
        # ``&amp;`` in LEDBlinkyControls.xml.
        serialized_rom = quoteattr(rom)[1:-1]
        return re.compile(
            rf'<controlGroup\b[^>]*\bgroupName="{re.escape(serialized_rom)}"[^>]*>.*?</controlGroup>',
            re.IGNORECASE | re.DOTALL,
        )

    def _input_map_codes(self) -> Dict[str, str]:
        """Input codes per control label from the generated LEDBlinkyInputMap.xml.

        LEDBlinky joins a game's controls to LED ports through input codes,
        and the InputMap is the port side of that join. MAME's built-in
        controlDefaults cannot stand in for it on this cabinet: they carry no
        CUSTOM or MOUSECODE control names at all, and their stock joystick
        codes miss the slider-wired buttons the wizard recorded. Quoting the
        map's own codes keeps both sides of the join in agreement by
        construction.
        """
        path = self.drive_root / self.INPUT_MAP_RELATIVE
        if not path.exists():
            return {}
        try:
            text = path.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError):
            return {}
        codes: Dict[str, str] = {}
        for label, value in self._PORT_CODES_RE.findall(text):
            if value and label not in codes:
                codes[label] = value
        return codes

    def read_controls(self) -> tuple[bytes, str]:
        if not self.controls_path.exists():
            raise LEDVendorControlGroupError(
                f"Commercial LEDBlinky controls file is missing: {self.CONTROLS_RELATIVE.as_posix()}"
            )
        payload = self.controls_path.read_bytes()
        try:
            return payload, payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise LEDVendorControlGroupError("LEDBlinkyControls.xml is not UTF-8") from exc

    def find_group(self, text: str, lane: str, rom: str) -> Optional[str]:
        lane = self._lane(lane)
        rom = self._normalized_rom(rom)
        emulator = self._emulator_pattern(lane).search(text)
        if emulator is None:
            raise LEDVendorControlGroupError(f"LEDBlinkyControls.xml has no {lane} emulator section")
        match = self._group_pattern(rom).search(emulator.group(0))
        return match.group(0) if match else None

    @staticmethod
    def _hex_to_vendor(color: str, brightness: Any = 100) -> tuple[str, Dict[str, Any]]:
        match = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(color or "").strip())
        if not match:
            raise LEDVendorControlGroupError(f"Unsupported LED color value: {color!r}")
        raw = match.group(1).upper()
        try:
            brightness_value = max(0.0, min(100.0, float(brightness))) / 100.0
        except (TypeError, ValueError):
            brightness_value = 1.0
        rgb255 = [int(raw[index : index + 2], 16) for index in (0, 2, 4)]
        rgb48 = [int((value * brightness_value * 48 / 255) + 0.5) for value in rgb255]
        serialized = ",".join(str(value) for value in rgb48)
        return serialized, {
            "requested": f"#{raw}",
            "brightness": int(brightness_value * 100),
            "vendor_rgb_0_48": rgb48,
            "serialized": serialized,
        }

    @staticmethod
    def _player(logical: str) -> int:
        match = re.match(r"p([1-4])\.", logical, re.IGNORECASE)
        return int(match.group(1)) if match else 0

    @staticmethod
    def _voice(control: str) -> str:
        return control.replace("_", " ").title()

    def render_group(
        self,
        *,
        rom: str,
        title: str,
        lane: str,
        buttons: Dict[str, Any],
    ) -> Dict[str, Any]:
        lane = self._lane(lane)
        rom = self._normalized_rom(rom)
        if not isinstance(buttons, dict) or not buttons:
            raise LEDVendorControlGroupError("Stored lighting profile has no buttons")
        controls: list[Dict[str, Any]] = []
        conversions: list[Dict[str, Any]] = []
        unsupported: list[str] = []
        seen: set[str] = set()
        map_codes = self._input_map_codes()
        for logical, raw_config in sorted(buttons.items()):
            if not isinstance(logical, str):
                continue
            vendor_name = SPECIAL_VENDOR_LABELS.get(logical) or LOGICAL_TO_CONTROL.get(logical)
            canonical_name = LOGICAL_TO_CONTROL.get(logical)
            if not vendor_name or not canonical_name:
                unsupported.append(logical)
                continue
            if vendor_name in seen:
                continue
            config = raw_config if isinstance(raw_config, dict) else {"color": raw_config}
            color, conversion = self._hex_to_vendor(config.get("color"), config.get("brightness", 100))
            input_codes = map_codes.get(vendor_name) or DEFAULT_INPUT_CODES.get(canonical_name)
            if lane == "OTHER" and not input_codes:
                unsupported.append(logical)
                continue
            seen.add(vendor_name)
            conversion.update({"logical_button": logical, "vendor_control": vendor_name})
            conversions.append(conversion)
            controls.append(
                {
                    "logical": logical,
                    "name": vendor_name,
                    "player": self._player(logical),
                    "color": color,
                    "input_codes": input_codes,
                }
            )
        if unsupported:
            raise LEDVendorControlGroupError(
                "LEDBlinky cannot publish unsupported controls: " + ", ".join(sorted(unsupported))
            )
        if not controls:
            raise LEDVendorControlGroupError("Stored lighting profile has no vendor-supported buttons")

        players = sorted({control["player"] for control in controls})
        num_players = max([player for player in players if player > 0] or [1])
        lines = [
            f"<controlGroup groupName={quoteattr(rom)} voice={quoteattr(str(title or rom))} "
            f'numPlayers="{num_players}" alternating="0">'
        ]
        for player in players:
            lines.append(f'  <player number="{player}">')
            for control in controls:
                if control["player"] != player:
                    continue
                attrs = (
                    f'name={quoteattr(control["name"])} '
                    f'voice={quoteattr(self._voice(control["name"]))} '
                    f'color={quoteattr(control["color"])}'
                )
                # Both lanes carry explicit codes. Leaving MAME to LEDBlinky's
                # controlDefaults left CUSTOM/MOUSECODE controls unresolvable
                # and pointed the stock joystick codes at ports this cabinet
                # wired differently, so those controls never lit at Set Game.
                if control["input_codes"]:
                    attrs += f' inputCodes={quoteattr(control["input_codes"])}'
                lines.append(f"    <control {attrs}/>")
            lines.append("  </player>")
        lines.append("</controlGroup>")
        return {
            "group": "\n".join(lines),
            "conversions": conversions,
            "lane": lane,
            "rom": rom,
        }

    def _natural_fit_group(self, lane: str, rom: str) -> Optional[str]:
        if lane != "MAME":
            return None
        path = self.drive_root / self.NATURAL_FIT_RELATIVE
        if not path.exists():
            return None
        try:
            document = json.loads(path.read_bytes().decode("utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return None
        record = (document.get("applied") or {}).get(rom.lower())
        return record.get("led_group") if isinstance(record, dict) else None

    @staticmethod
    def publication_key(lane: str, rom: str) -> str:
        return f"{lane.upper()}::{rom.lower()}"

    def _replace_or_insert(self, text: str, lane: str, rom: str, group: str) -> str:
        emulator = self._emulator_pattern(lane).search(text)
        if emulator is None:
            raise LEDVendorControlGroupError(f"LEDBlinkyControls.xml has no {lane} emulator section")
        section = emulator.group(0)
        current = self._group_pattern(rom).search(section)
        group = group.replace("\r\n", "\n").replace("\n", self._newline(text))
        if current:
            start = emulator.start() + current.start()
            end = emulator.start() + current.end()
            newline = self._newline(text)
            line_start = text.rfind(newline, 0, start) + len(newline)
            outer_indent = text[line_start:start]
            group_lines = group.split(newline)
            already_document_indented = (
                len(group_lines) > 1
                and bool(outer_indent)
                and group_lines[1].startswith(outer_indent)
            )
            formatted = group if already_document_indented else newline.join(
                [group_lines[0], *(outer_indent + line for line in group_lines[1:])]
            )
            return text[:start] + formatted + text[end:]
        newline = self._newline(text)
        closing = section.rfind("</emulator>")
        if closing < 0:
            raise LEDVendorControlGroupError(f"LEDBlinky {lane} emulator section is not closed")
        absolute_closing = emulator.start() + closing
        line_start = text.rfind(newline, 0, absolute_closing) + len(newline)
        indented = newline.join("    " + line for line in group.split(newline))
        return text[:line_start] + indented + newline + text[line_start:]

    def _remove(self, text: str, lane: str, rom: str) -> str:
        emulator = self._emulator_pattern(lane).search(text)
        if emulator is None:
            raise LEDVendorControlGroupError(f"LEDBlinkyControls.xml has no {lane} emulator section")
        match = self._group_pattern(rom).search(emulator.group(0))
        if match is None:
            return text
        start = emulator.start() + match.start()
        end = emulator.start() + match.end()
        newline = self._newline(text)
        line_start = text.rfind(newline, 0, start) + len(newline)
        line_end = text.find(newline, end)
        line_end = len(text) if line_end < 0 else line_end + len(newline)
        return text[:line_start] + text[line_end:]

    def publish(
        self,
        *,
        text: str,
        state: Dict[str, Any],
        lane: str,
        rom: str,
        group: str,
        owner_type: str,
        owner_profile_id: str,
        owner_key: str,
    ) -> tuple[str, Dict[str, Any]]:
        lane = self._lane(lane)
        rom = self._normalized_rom(rom)
        next_state = deepcopy(state)
        published = next_state.setdefault("published_groups", {})
        key = self.publication_key(lane, rom)
        record = published.get(key) if isinstance(published.get(key), dict) else None
        current = self.find_group(text, lane, rom)
        natural_fit = self._natural_fit_group(lane, rom)
        known = {candidate for candidate in (record and record.get("group_xml"), natural_fit) if candidate}
        if current is not None and current not in known:
            raise LEDVendorControlGroupError(
                f"{lane}/{rom}: existing LEDBlinky Controls Editor group is operator-owned"
            )
        base_group = record.get("base_group") if record else (natural_fit if current == natural_fit else None)
        updated = self._replace_or_insert(text, lane, rom, group)
        exact_group = self.find_group(updated, lane, rom)
        if exact_group is None:
            raise LEDVendorControlGroupError(f"{lane}/{rom}: managed group readback snapshot mismatch")
        published[key] = {
            "lane": lane,
            "rom": rom,
            "group_xml": exact_group,
            "base_group": base_group,
            "owner_type": owner_type,
            "owner_profile_id": owner_profile_id,
            "owner_key": owner_key,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        if (
            record
            and record.get("owner_type") == "platform"
            and owner_type == "game"
            and record.get("owner_profile_id") == owner_profile_id
        ):
            published[key]["lower_publication"] = deepcopy(record)
        next_state["version"] = 2
        return updated, next_state

    def remove_published(
        self,
        *,
        text: str,
        state: Dict[str, Any],
        lane: str,
        rom: str,
        fallback_group: Optional[str] = None,
    ) -> tuple[str, Dict[str, Any]]:
        lane = self._lane(lane)
        rom = self._normalized_rom(rom)
        next_state = deepcopy(state)
        published = next_state.setdefault("published_groups", {})
        key = self.publication_key(lane, rom)
        record = published.get(key)
        if not isinstance(record, dict):
            raise LEDVendorControlGroupError(f"{lane}/{rom}: no Arcade Assistant publication exists")
        current = self.find_group(text, lane, rom)
        if current != record.get("group_xml"):
            raise LEDVendorControlGroupError(
                f"{lane}/{rom}: managed LEDBlinky group changed externally; removal refused"
            )
        lower = record.get("lower_publication") if fallback_group is None else None
        restored = (
            lower.get("group_xml")
            if isinstance(lower, dict)
            else (fallback_group if fallback_group is not None else record.get("base_group"))
        )
        updated = (
            self._replace_or_insert(text, lane, rom, restored)
            if restored
            else self._remove(text, lane, rom)
        )
        if isinstance(lower, dict):
            published[key] = deepcopy(lower)
        else:
            published.pop(key, None)
        return updated, next_state
