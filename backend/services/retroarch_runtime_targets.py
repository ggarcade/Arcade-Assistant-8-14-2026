"""Resolve the RetroArch files that Wizard-owned console launches actually consume.

This module is deliberately RetroArch-specific.  It reads LaunchBox's emulator
contract, identifies the canonical ``Retroarch-Controller`` installation, and
prepares narrowly-scoped repairs for stale canonical ``--appendconfig`` paths.
It performs no writes; callers keep ownership of preview/confirm/transaction
semantics.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .adapters.retroarch_adapter import (
    DEFAULT_PLATFORM_OVERLAY_MAP,
    OVERLAY_DISABLED_PLATFORMS,
    PLATFORM_OWNER_MAP,
)


APPEND_CONFIG_RE = re.compile(
    r'(?i)(?P<prefix>--appendconfig\s+)(?:"(?P<quoted>[^"]+)"|(?P<bare>\S+))'
)
CANONICAL_TITLE = "retroarch-controller"


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _relative(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


class RetroArchRuntimeTargetService:
    """Read-only target resolver and payload renderer for Wizard RetroArch."""

    def __init__(self, drive_root: Path):
        self.drive_root = Path(drive_root).resolve()
        self.launchbox_root = self.drive_root / "LaunchBox"
        self.emulators_xml = self.launchbox_root / "Data" / "Emulators.xml"
        self.canonical_state_dir = (
            self.drive_root / ".aa" / "state" / "wiz" / "canonical_configs"
        )

    def inspect(self) -> Dict[str, Any]:
        if not self.emulators_xml.exists():
            return {
                "status": "missing",
                "reason": "LaunchBox/Data/Emulators.xml is missing.",
                "runtime_consumers": [],
                "repairs": [],
                "generated_append_configs": [],
            }

        try:
            root = ET.parse(self.emulators_xml).getroot()
        except (ET.ParseError, OSError) as exc:
            return {
                "status": "invalid",
                "reason": f"LaunchBox emulator metadata is unreadable: {exc}",
                "runtime_consumers": [],
                "repairs": [],
                "generated_append_configs": [],
            }

        definitions: Dict[str, ET.Element] = {}
        for node in root.findall("Emulator"):
            emulator_id = _clean(node.findtext("ID"))
            if emulator_id:
                definitions[emulator_id] = node

        canonical_ids = {
            emulator_id
            for emulator_id, node in definitions.items()
            if _clean(node.findtext("Title")).casefold() == CANONICAL_TITLE
        }
        if not canonical_ids:
            return {
                "status": "missing",
                "reason": "LaunchBox has no Retroarch-Controller emulator definition.",
                "runtime_consumers": [],
                "repairs": [],
                "generated_append_configs": [],
            }

        canonical_id = sorted(canonical_ids)[0]
        definition = definitions[canonical_id]
        executable = self._resolve_application_path(_clean(definition.findtext("ApplicationPath")))
        base_config = executable.parent / "retroarch.cfg"

        consumers: List[Dict[str, Any]] = []
        repairs: List[Dict[str, Any]] = []
        generated: Dict[Path, bytes] = {}
        blockers: List[str] = []

        for mapping in root.findall("EmulatorPlatform"):
            if _clean(mapping.findtext("Emulator")) not in canonical_ids:
                continue
            if _clean(mapping.findtext("Default")).casefold() != "true":
                continue

            platform = _clean(mapping.findtext("Platform"))
            owner = PLATFORM_OWNER_MAP.get(platform, "wiz")
            if owner != "wiz":
                continue
            command_line = _clean(mapping.findtext("CommandLine"))
            append_match = APPEND_CONFIG_RE.search(command_line)
            old_append = (
                (append_match.group("quoted") or append_match.group("bare"))
                if append_match
                else ""
            )
            append_name = Path(old_append.replace("\\", "/")).name if old_append else ""
            expected_append = self.canonical_state_dir / append_name if append_name else None
            expected_exists = bool(expected_append and expected_append.exists())
            generated_payload = None
            if expected_append and not expected_exists:
                generated_payload = self._render_missing_append_config(platform, executable)
                if generated_payload is not None:
                    generated[expected_append] = generated_payload

            stale = bool(
                old_append
                and expected_append
                and self._path_key(Path(old_append)) != self._path_key(expected_append)
            )
            repair = None
            if stale and expected_append and (expected_exists or generated_payload is not None):
                repaired_command = self._replace_append_path(command_line, expected_append)
                repair = {
                    "platform": platform,
                    "old_path": old_append,
                    "new_path": str(expected_append),
                    "old_command_line": command_line,
                    "new_command_line": repaired_command,
                }
                repairs.append(repair)
            elif stale and expected_append:
                blockers.append(
                    f"{platform} references a missing canonical append config: "
                    f"{_relative(expected_append, self.drive_root)}"
                )

            consumers.append(
                {
                    "platform": platform,
                    "owner": owner,
                    "executable": _relative(executable, self.drive_root),
                    "base_config": _relative(base_config, self.drive_root),
                    "append_config": (
                        _relative(expected_append, self.drive_root)
                        if expected_append
                        else None
                    ),
                    "append_config_exists": expected_exists,
                    "append_config_will_be_created": generated_payload is not None,
                    "launchbox_path_stale": stale,
                    "launchbox_path_repairable": repair is not None,
                }
            )

        if not executable.exists():
            blockers.append(
                f"Retroarch-Controller executable is missing: {_relative(executable, self.drive_root)}"
            )
        if not base_config.exists():
            blockers.append(
                f"Retroarch-Controller base config is missing: {_relative(base_config, self.drive_root)}"
            )

        return {
            "status": "ready" if not blockers else "blocked",
            "reason": None if not blockers else blockers[0],
            "executable": str(executable),
            "executable_relative": _relative(executable, self.drive_root),
            "base_config": str(base_config),
            "base_config_relative": _relative(base_config, self.drive_root),
            "launchbox_emulators_xml": str(self.emulators_xml),
            "launchbox_emulators_xml_relative": _relative(self.emulators_xml, self.drive_root),
            "runtime_consumers": consumers,
            "runtime_alignment_status": (
                "blocked"
                if blockers
                else "repair_required"
                if repairs or generated
                else "aligned"
            ),
            "repairs": repairs,
            "generated_append_configs": [
                {
                    "path": str(path),
                    "relative_path": _relative(path, self.drive_root),
                    "content": payload.decode("utf-8"),
                }
                for path, payload in sorted(generated.items(), key=lambda item: item[0].as_posix())
            ],
            "blockers": blockers,
        }

    @staticmethod
    def is_runtime_running() -> bool:
        """Return true when any RetroArch process could overwrite the config."""

        try:
            import psutil  # type: ignore

            return any(
                str(process.info.get("name") or "").casefold() == "retroarch.exe"
                for process in psutil.process_iter(["name"])
            )
        except Exception:
            # Detection failure must not turn a read path into an outage. The apply
            # transaction still verifies hashes and readback before it succeeds.
            return False

    def managed_paths(self, inspection: Optional[Mapping[str, Any]] = None) -> List[Path]:
        inspection = dict(inspection or self.inspect())
        paths: List[Path] = []
        base_config = _clean(inspection.get("base_config"))
        if base_config:
            paths.append(Path(base_config))
        if inspection.get("repairs"):
            paths.append(self.emulators_xml)
        for entry in inspection.get("generated_append_configs") or []:
            if isinstance(entry, Mapping) and _clean(entry.get("path")):
                paths.append(Path(_clean(entry.get("path"))))
        return self._dedupe(paths)

    def rendered_payloads(
        self,
        inspection: Optional[Mapping[str, Any]] = None,
    ) -> Dict[Path, bytes]:
        inspection = dict(inspection or self.inspect())
        payloads: Dict[Path, bytes] = {}
        for entry in inspection.get("generated_append_configs") or []:
            if not isinstance(entry, Mapping):
                continue
            path = _clean(entry.get("path"))
            content = entry.get("content")
            if path and isinstance(content, str):
                payloads[Path(path)] = content.encode("utf-8")
        if inspection.get("repairs"):
            payloads[self.emulators_xml] = self._render_launchbox_xml(inspection)
        return payloads

    def validate_rendered_state(
        self,
        inspection: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        inspection = dict(inspection or self.inspect())
        failed: List[str] = []
        verified: List[str] = []
        for entry in inspection.get("generated_append_configs") or []:
            if not isinstance(entry, Mapping):
                continue
            path = Path(_clean(entry.get("path")))
            expected = str(entry.get("content") or "").encode("utf-8")
            if not path.exists():
                failed.append(f"missing after write: {_relative(path, self.drive_root)}")
            elif path.read_bytes() != expected:
                failed.append(f"readback mismatch: {_relative(path, self.drive_root)}")
            else:
                verified.append(_relative(path, self.drive_root))

        if inspection.get("repairs"):
            try:
                launchbox_text = self.emulators_xml.read_text(encoding="utf-8-sig")
            except OSError as exc:
                failed.append(f"LaunchBox emulator metadata unreadable after write: {exc}")
            else:
                for repair in inspection.get("repairs") or []:
                    new_command = _clean(repair.get("new_command_line"))
                    if new_command not in launchbox_text:
                        failed.append(
                            f"LaunchBox path repair missing after write: {repair.get('platform')}"
                        )
                if not failed:
                    verified.append(_relative(self.emulators_xml, self.drive_root))
        return {
            "status": "pass" if not failed else "failed",
            "verified": verified,
            "failed": failed,
        }

    def _render_launchbox_xml(self, inspection: Mapping[str, Any]) -> bytes:
        raw = self.emulators_xml.read_bytes()
        has_bom = raw.startswith(b"\xef\xbb\xbf")
        text = raw.decode("utf-8-sig")
        for repair in inspection.get("repairs") or []:
            if not isinstance(repair, Mapping):
                continue
            old_command = _clean(repair.get("old_command_line"))
            new_command = _clean(repair.get("new_command_line"))
            if not old_command or not new_command or old_command not in text:
                raise RuntimeError(
                    f"LaunchBox command changed before apply for {repair.get('platform') or 'unknown platform'}."
                )
            text = text.replace(old_command, new_command, 1)
        encoded = text.encode("utf-8")
        return (b"\xef\xbb\xbf" + encoded) if has_bom else encoded

    def _resolve_application_path(self, raw: str) -> Path:
        normalized = raw.replace("/", "\\")
        if re.match(r"^[A-Za-z]:\\", normalized):
            return Path(normalized)
        if normalized.startswith("..\\"):
            return (self.launchbox_root / normalized).resolve()
        return (self.launchbox_root / normalized).resolve()

    def _render_missing_append_config(self, platform: str, executable: Path) -> Optional[bytes]:
        overlay_ref = DEFAULT_PLATFORM_OVERLAY_MAP.get(platform)
        overlay_path = executable.parent / overlay_ref if overlay_ref else None
        lines = ['auto_overrides_enable = "false"']
        if overlay_path and overlay_path.exists():
            lines.extend(
                [
                    f'input_overlay = "{str(overlay_path).replace(chr(92), "/")}"',
                    'input_overlay_enable = "true"',
                    'input_overlay_opacity = "1.000000"',
                ]
            )
        elif platform in OVERLAY_DISABLED_PLATFORMS:
            lines.extend(['input_overlay = ""', 'input_overlay_enable = "false"'])
        else:
            return None
        return ("\n".join(lines) + "\n").encode("utf-8")

    @staticmethod
    def _replace_append_path(command_line: str, expected: Path) -> str:
        replacement = f'--appendconfig "{expected}"'
        return APPEND_CONFIG_RE.sub(lambda _match: replacement, command_line, count=1)

    @staticmethod
    def _path_key(path: Path) -> str:
        return str(path).replace("/", "\\").rstrip("\\").casefold()

    @staticmethod
    def _dedupe(paths: List[Path]) -> List[Path]:
        result: List[Path] = []
        seen: set[str] = set()
        for path in paths:
            key = str(path.resolve()).casefold()
            if key in seen:
                continue
            seen.add(key)
            result.append(path)
        return result
