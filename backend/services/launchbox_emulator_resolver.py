"""Resolve LEDBlinky emulator names from LaunchBox's real emulator metadata."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, Optional


class LaunchBoxEmulatorResolver:
    """Map a LaunchBox emulator GUID/platform to the name LEDBlinky expects."""

    CORE_RE = re.compile(r"(?:^|[\\/])([^\\/\s\"]+?)_libretro\.dll", re.IGNORECASE)

    def __init__(self, drive_root: Path) -> None:
        self.path = Path(drive_root) / "LaunchBox" / "Data" / "Emulators.xml"

    @staticmethod
    def _clean(value: Any) -> str:
        return str(value or "").strip()

    def _inventory(self) -> tuple[Dict[str, Dict[str, str]], list[Dict[str, str]]]:
        if not self.path.exists():
            return {}, []
        root = ET.parse(self.path).getroot()
        definitions: Dict[str, Dict[str, str]] = {}
        mappings = []
        for node in root.findall("Emulator"):
            emulator_id = self._clean(node.findtext("ID"))
            if emulator_id:
                definitions[emulator_id] = {
                    "title": self._clean(node.findtext("Title")),
                    "application_path": self._clean(node.findtext("ApplicationPath")),
                    "command_line": self._clean(node.findtext("CommandLine")),
                }
        for node in root.findall("EmulatorPlatform"):
            mappings.append({
                "emulator_id": self._clean(node.findtext("Emulator")),
                "platform": self._clean(node.findtext("Platform")),
                "command_line": self._clean(node.findtext("CommandLine")),
                "default": self._clean(node.findtext("Default")).lower(),
            })
        return definitions, mappings

    @classmethod
    def _canonical_name(cls, definition: Dict[str, str], command_line: str) -> str:
        combined_command = " ".join(
            value for value in (command_line, definition.get("command_line", "")) if value
        )
        core_match = cls.CORE_RE.search(combined_command)
        if core_match:
            return core_match.group(1).replace("_", " ").title()
        title = cls._clean(definition.get("title"))
        application = cls._clean(definition.get("application_path"))
        if "mame" in title.lower() or "mame" in Path(application.replace("\\", "/")).name.lower():
            return "MAME"
        return title

    def resolve(
        self,
        *,
        emulator_id: Any = None,
        platform: Any = None,
        explicit_emulator: Any = None,
    ) -> Optional[str]:
        emulator_id_text = self._clean(emulator_id)
        platform_text = self._clean(platform)
        explicit_text = self._clean(explicit_emulator)
        definitions, mappings = self._inventory()

        selected_id = emulator_id_text
        matching_mapping: Optional[Dict[str, str]] = None
        for mapping in mappings:
            same_platform = mapping["platform"].lower() == platform_text.lower() if platform_text else True
            same_emulator = mapping["emulator_id"] == selected_id if selected_id else True
            if same_platform and same_emulator and (mapping["default"] == "true" or selected_id):
                matching_mapping = mapping
                selected_id = selected_id or mapping["emulator_id"]
                break

        definition = definitions.get(selected_id)
        if definition:
            resolved = self._canonical_name(definition, (matching_mapping or {}).get("command_line", ""))
            if resolved:
                return resolved

        platform_lower = platform_text.lower()
        if platform_lower in {"arcade", "arcade mame"} or "mame" in platform_lower:
            return "MAME"

        if explicit_text and explicit_text.lower() != platform_lower:
            return "MAME" if "mame" in explicit_text.lower() else explicit_text
        return None
