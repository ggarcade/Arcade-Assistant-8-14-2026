"""Transactional LaunchBox and native LEDBlinky tool integration."""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from backend.services import audit_log
from backend.services.led_transaction import transactional_write_text


class LEDNativeIntegrationService:
    """Configure native LaunchBox events and protect per-game Controls Editor data."""

    def __init__(self, drive_root: Path) -> None:
        self.drive_root = Path(drive_root).resolve()
        self.ledblinky_root = self.drive_root / "LEDBlinky"
        self.launchbox_settings = self.drive_root / "LaunchBox" / "Data" / "Settings.xml"
        self.controls_xml = self.ledblinky_root / "LEDBlinkyControls.xml"
        self.controls_editor = self.ledblinky_root / "LEDBlinkyControlsEditor.exe"

    @staticmethod
    def _xml_valid(path: Path) -> bool:
        try:
            return path.exists() and ET.parse(path).getroot() is not None
        except (ET.ParseError, OSError):
            return False

    @staticmethod
    def _replace_setting(text: str, tag: str, value: str) -> str:
        pattern = re.compile(rf"(<{re.escape(tag)}>).*?(</{re.escape(tag)}>)", re.IGNORECASE | re.DOTALL)
        if pattern.search(text):
            return pattern.sub(lambda match: f"{match.group(1)}{value}{match.group(2)}", text, count=1)
        self_closing = re.compile(rf"<{re.escape(tag)}\s*/>", re.IGNORECASE)
        if self_closing.search(text):
            return self_closing.sub(lambda _match: f"<{tag}>{value}</{tag}>", text, count=1)
        raise ValueError(f"LaunchBox Settings.xml is missing <{tag}>.")

    def status(self) -> Dict[str, Any]:
        settings_text = self.launchbox_settings.read_text(encoding="utf-8-sig") if self.launchbox_settings.exists() else ""
        expected_path = str(self.ledblinky_root / "LEDBlinky.exe")

        def setting(tag: str) -> str:
            match = re.search(rf"<{re.escape(tag)}>(.*?)</{re.escape(tag)}>", settings_text, re.IGNORECASE | re.DOTALL)
            return match.group(1).strip() if match else ""

        enabled = setting("EnableLedBlinky").lower() == "true"
        advanced = setting("LedBlinkyUseAdvanced").lower() == "true"
        configured_path = setting("LedBlinkyPath")
        path_matches = configured_path.lower() == expected_path.lower()
        return {
            "launchbox": {
                "settings_exists": self.launchbox_settings.exists(),
                "enabled": enabled,
                "advanced_events": advanced,
                "configured_path": configured_path,
                "expected_path": expected_path,
                "ready": enabled and advanced and path_matches and Path(expected_path).exists(),
            },
            "controls_editor": {
                "available": self.controls_editor.exists(),
                "path": str(self.controls_editor),
                "controls_xml_exists": self.controls_xml.exists(),
                "controls_xml_valid": self._xml_valid(self.controls_xml),
                "controls_xml_path": str(self.controls_xml),
            },
        }

    def ensure_launchbox_integration(self) -> Dict[str, Any]:
        if not self.launchbox_settings.exists():
            raise FileNotFoundError(f"LaunchBox Settings.xml not found at {self.launchbox_settings}")
        text = self.launchbox_settings.read_text(encoding="utf-8-sig")
        text = self._replace_setting(text, "EnableLedBlinky", "true")
        text = self._replace_setting(text, "LedBlinkyUseAdvanced", "true")
        text = self._replace_setting(text, "LedBlinkyPath", str(self.ledblinky_root / "LEDBlinky.exe"))
        transaction = transactional_write_text(
            drive_root=self.drive_root,
            target_path=self.launchbox_settings,
            text=text,
            audit_entry={
                "scope": "ledblinky_launchbox_integration",
                "action": "ledblinky_launchbox_integration_enable",
            },
        )
        return {"status": "configured", "transaction": transaction, **self.status()["launchbox"]}

    def _controls_backup(self) -> Optional[Path]:
        if not self.controls_xml.exists():
            return None
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        backup = self.drive_root / ".aa" / "backups" / "led" / f"{stamp}_LEDBlinkyControls.xml"
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.controls_xml, backup)
        return backup

    async def launch_controls_editor(
        self,
        *,
        mutation_lease: Optional[Any] = None,
    ) -> Dict[str, Any]:
        if not self.controls_editor.exists():
            raise FileNotFoundError(f"LEDBlinkyControlsEditor.exe not found at {self.controls_editor}")
        backup = self._controls_backup()
        process = subprocess.Popen(
            [str(self.controls_editor)],
            cwd=str(self.ledblinky_root),
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
        asyncio.create_task(
            self._monitor_controls_editor(
                process,
                backup,
                mutation_lease=mutation_lease,
            )
        )
        return {
            "success": True,
            "status": "launched",
            "pid": process.pid,
            "tool": self.controls_editor.name,
            "backup_path": str(backup) if backup else None,
            "message": "Native per-game Controls Editor opened; its XML will be validated after close.",
        }

    async def _monitor_controls_editor(
        self,
        process: subprocess.Popen,
        backup: Optional[Path],
        *,
        mutation_lease: Optional[Any] = None,
    ) -> None:
        try:
            return_code = await asyncio.to_thread(process.wait)
            valid = self._xml_valid(self.controls_xml)
            restored = False
            if not valid and backup and backup.exists():
                transactional_write_text(
                    drive_root=self.drive_root,
                    target_path=self.controls_xml,
                    text=backup.read_text(encoding="utf-8"),
                    audit_entry={
                        "scope": "ledblinky_controls_editor",
                        "action": "ledblinky_controls_editor_invalid_rollback",
                        "return_code": return_code,
                    },
                )
                restored = True
                valid = self._xml_valid(self.controls_xml)
            audit_log.append_strict({
                "scope": "ledblinky_controls_editor",
                "action": "ledblinky_controls_editor_closed",
                "return_code": return_code,
                "controls_xml_valid": valid,
                "restored_backup": restored,
                "backup_path": str(backup.relative_to(self.drive_root)).replace("\\", "/") if backup else None,
            }, drive_root=self.drive_root)
        finally:
            if mutation_lease is not None:
                mutation_lease.release()

    def write_status_artifact(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        path = self.drive_root / ".aa" / "state" / "ledblinky" / "native_integration.json"
        return transactional_write_text(
            drive_root=self.drive_root,
            target_path=path,
            text=json.dumps(payload, indent=2, sort_keys=True) + "\n",
            audit_entry={"scope": "ledblinky_native_integration", "action": "status_artifact_write"},
        )
