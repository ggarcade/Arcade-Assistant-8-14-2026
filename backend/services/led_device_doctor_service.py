"""LED-Wiz Device Doctor for commercial LEDBlinky setup.

This service is deliberately LED-output-only. It must not inspect encoder
boards, cabinet input maps, physical button presses, or other panel state.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

from backend.constants.drive_root import get_ledblinky_root
from backend.services.led_engine.ledwiz_discovery import discover_devices

LEDWIZ_VENDOR_ID = 0xFAFA
LEDWIZ_PID_MIN = 0x00F0
LEDWIZ_PID_MAX = 0x00FF
LEDWIZ_CONTROLLER_OVERRIDE = ""
LEDBLINKY_NO_CONTROLLER_TEXT = "No LED Controllers Detected"
LEDBLINKY_INVALID_OVERRIDE_TEXT = "Invalid LEDControllersOverride HardwareId value"


@dataclass(frozen=True)
class LEDWizBoard:
    """Readable LED-Wiz identity reported by Windows/HID discovery."""

    unit: int
    vendor_id: int
    product_id: int
    manufacturer: Optional[str] = None
    product: Optional[str] = None
    serial_number: Optional[str] = None
    path: Optional[str] = None
    source: str = "hid"

    def as_dict(self) -> Dict[str, Any]:
        return {
            "unit": self.unit,
            "vendor_id": f"{self.vendor_id:04X}",
            "product_id": f"{self.product_id:04X}",
            "vid_pid": f"{self.vendor_id:04X}:{self.product_id:04X}",
            "manufacturer": self.manufacturer,
            "product": self.product,
            "serial_number": self.serial_number,
            "path": self.path,
            "source": self.source,
        }


class LEDDeviceDoctorError(RuntimeError):
    """Raised when a requested Device Doctor repair is not safe to run."""

    def __init__(self, code: str, message: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class LEDDeviceDoctorService:
    """Diagnose and repair the LED-Wiz to LEDBlinky detection path."""

    def __init__(self, drive_root: Path, *, repo_root: Optional[Path] = None):
        self.drive_root = Path(drive_root).resolve()
        self.ledblinky_root = get_ledblinky_root(self.drive_root).resolve()
        self.repo_root = Path(repo_root).resolve() if repo_root else Path(__file__).resolve().parents[2]
        self.led_engine_dir = Path(__file__).resolve().parent / "led_engine"

    async def status(self) -> Dict[str, Any]:
        """Return a read-only diagnosis of the LED-Wiz/LEDBlinky stack."""
        hid_boards, direct_boards, pnp_boards = await self._detect_board_sources()
        merged_boards = self._merge_boards(hid_boards, direct_boards, pnp_boards)
        shim = self._shim_snapshot()
        commercial = self._commercial_snapshot()
        settings = self._settings_snapshot()
        process = self._process_snapshot()
        install_discovery = self._discover_installations(process["all_processes"])
        manager = self._manager_snapshot()
        layers = self._diagnosis_layers(
            boards=merged_boards,
            hid_boards=hid_boards,
            direct_boards=direct_boards,
            shim=shim,
            commercial=commercial,
            settings=settings,
            install_discovery=install_discovery,
        )
        active_game = bool(manager.get("game_lighting_active") or manager.get("current_game") or manager.get("pending_selection"))
        repair_available, repair_reasons = self._repair_gate(
            boards=merged_boards,
            settings=settings,
            commercial=commercial,
            active_game=active_game,
            foreign_process_running=process["foreign_running"],
        )
        summary = self._summary(layers, repair_available, repair_reasons)
        return {
            "status": summary["status"],
            "severity": summary["severity"],
            "summary": summary["message"],
            "next_action": summary["next_action"],
            "repair_available": repair_available,
            "repair_blockers": repair_reasons,
            "detected_boards": [board.as_dict() for board in merged_boards],
            "windows_hid": {
                "status": "ok" if hid_boards else "not_detected",
                "boards": [board.as_dict() for board in hid_boards],
            },
            "aa_direct": {
                "status": "ok" if direct_boards else "not_detected",
                "boards": [board.as_dict() for board in direct_boards],
            },
            "windows_pnp": {
                "status": "ok" if pnp_boards else "not_detected",
                "boards": [board.as_dict() for board in pnp_boards],
            },
            "shim": shim,
            "commercial_ledblinky": commercial,
            "install_discovery": install_discovery,
            "alternate_installations": install_discovery["alternates"],
            "install_warnings": install_discovery["warnings"],
            "settings": settings,
            "process": process,
            "manager": manager,
            "layers": layers,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    async def detect_boards(self) -> List[LEDWizBoard]:
        """Return deduplicated physical LED-Wiz boards without running repair checks."""
        sources = await self._detect_board_sources()
        return self._merge_boards(*sources)

    async def _detect_board_sources(
        self,
    ) -> tuple[List[LEDWizBoard], List[LEDWizBoard], List[LEDWizBoard]]:
        detected = await asyncio.gather(
            self._detect_hid_boards(),
            self._detect_direct_boards(),
            self._detect_pnp_boards(),
        )
        return detected[0], detected[1], detected[2]

    async def repair(self) -> Dict[str, Any]:
        """Run one user-requested high-confidence LEDBlinky repair attempt."""
        before_status = await self.status()
        if not before_status["repair_available"]:
            raise LEDDeviceDoctorError(
                "repair_not_available",
                before_status.get("next_action") or "Device Doctor repair is not available.",
                status_code=409,
            )

        settings_path = self._settings_path()
        log_offset = self._file_size(self._log_path())
        files_touched: List[str] = []
        steps: List[Dict[str, Any]] = []

        backup_path = self._backup_settings(settings_path)
        files_touched.append(str(backup_path))
        steps.append({"step": "backup_settings", "status": "ok", "path": str(backup_path)})

        write_result = self._repair_settings(settings_path)
        files_touched.append(str(settings_path))
        steps.append({"step": "repair_settings", **write_result})

        steps.append(
            {
                "step": "custom_shim",
                "status": "disabled",
                "message": "Commercial LEDBlinky is the physical-output authority; Device Doctor does not build or start the custom shim.",
            }
        )

        restart_result = await self._restart_ledblinky()
        steps.append({"step": "restart_ledblinky", **restart_result})

        validation = await self._validate_after_repair(log_offset)
        steps.append({"step": "validate", **validation})

        final_status = await self.status()
        success = bool(validation.get("success"))
        result = {
            "status": "repaired" if success else "repair_failed",
            "success": success,
            "backup_path": str(backup_path),
            "files_touched": self._unique_strings(files_touched),
            "steps": steps,
            "validation": validation,
            "remaining_likely_causes": [] if success else [
                "LEDBlinky LED-Wiz DLL or driver compatibility",
                "LEDBlinky install corruption",
                "Vendor LED-Wiz support tool issue",
            ],
            "before": before_status,
            "after": final_status,
        }
        self._append_change_log(result)
        return result

    # ------------------------------------------------------------------
    # Detection
    # ------------------------------------------------------------------

    async def _detect_hid_boards(self) -> List[LEDWizBoard]:
        try:
            devices = await discover_devices()
        except Exception:
            return []
        boards: List[LEDWizBoard] = []
        for device in devices:
            vendor_id = int(getattr(device, "vendor_id", 0) or 0)
            product_id = int(getattr(device, "product_id", 0) or 0)
            if not self._is_ledwiz_id(vendor_id, product_id):
                continue
            boards.append(
                LEDWizBoard(
                    unit=self._unit_from_pid(product_id),
                    vendor_id=vendor_id,
                    product_id=product_id,
                    manufacturer=getattr(device, "manufacturer", None),
                    product=getattr(device, "product", None),
                    serial_number=getattr(device, "serial_number", None),
                    path=self._decode_path(getattr(device, "path", None)),
                    source="hid",
                )
            )
        return boards

    async def _detect_direct_boards(self) -> List[LEDWizBoard]:
        if os.name != "nt":
            return []

        def _scan() -> List[LEDWizBoard]:
            try:
                from backend.services.led_engine.ledwiz_direct import discover_boards
            except Exception:
                return []
            boards: List[LEDWizBoard] = []
            for board in discover_boards():
                pid = int(getattr(board, "pid", 0) or 0)
                if not self._is_ledwiz_id(LEDWIZ_VENDOR_ID, pid):
                    continue
                boards.append(
                    LEDWizBoard(
                        unit=int(getattr(board, "unit_id", self._unit_from_pid(pid))),
                        vendor_id=LEDWIZ_VENDOR_ID,
                        product_id=pid,
                        path=str(getattr(board, "path", "")) or None,
                        source="direct",
                    )
                )
            return boards

        return await asyncio.to_thread(_scan)

    async def _detect_pnp_boards(self) -> List[LEDWizBoard]:
        if os.name != "nt":
            return []
        command = (
            "Get-PnpDevice -PresentOnly | "
            "Where-Object { $_.InstanceId -match 'VID_FAFA&PID_00F[0-9A-F]' } | "
            "Select-Object Status,Class,FriendlyName,InstanceId | ConvertTo-Json -Compress"
        )
        try:
            completed = await asyncio.to_thread(
                subprocess.run,
                ["powershell", "-NoProfile", "-Command", command],
                capture_output=True,
                text=True,
                timeout=5,
            )
        except Exception:
            return []
        if completed.returncode != 0 or not completed.stdout.strip():
            return []
        try:
            parsed = json.loads(completed.stdout)
        except json.JSONDecodeError:
            return []
        entries = parsed if isinstance(parsed, list) else [parsed]
        boards: List[LEDWizBoard] = []
        for entry in entries:
            instance_id = str(entry.get("InstanceId") or "")
            match = re.search(r"VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})", instance_id)
            if not match:
                continue
            vendor_id = int(match.group(1), 16)
            product_id = int(match.group(2), 16)
            if not self._is_ledwiz_id(vendor_id, product_id):
                continue
            boards.append(
                LEDWizBoard(
                    unit=self._unit_from_pid(product_id),
                    vendor_id=vendor_id,
                    product_id=product_id,
                    product=entry.get("FriendlyName"),
                    path=instance_id,
                    source="pnp",
                )
            )
        return boards

    # ------------------------------------------------------------------
    # Snapshots
    # ------------------------------------------------------------------

    def _shim_snapshot(self) -> Dict[str, Any]:
        daemon_path = self.led_engine_dir / "ledwiz_daemon.exe"
        return {
            "shim_status": "disabled",
            "daemon_path": str(daemon_path),
            "daemon_exists": daemon_path.exists(),
            "build_script": str(self.led_engine_dir / "build_daemon.bat"),
            "physical_output_authority": "commercial_ledblinky",
        }

    def _commercial_snapshot(self) -> Dict[str, Any]:
        log_lines = self._tail_lines(self._log_path(), limit=12)
        no_controller = any(LEDBLINKY_NO_CONTROLLER_TEXT.lower() in line.lower() for line in log_lines)
        invalid_override = any(LEDBLINKY_INVALID_OVERRIDE_TEXT.lower() in line.lower() for line in log_lines)
        return {
            "root": str(self.ledblinky_root),
            "executable_path": str(self._exe_path()),
            "exists": self._exe_path().exists(),
            "settings_path": str(self._settings_path()),
            "settings_exists": self._settings_path().exists(),
            "log_path": str(self._log_path()),
            "log_exists": self._log_path().exists(),
            "recent_log_lines": log_lines,
            "recent_log_no_controller": no_controller,
            "recent_log_invalid_override": invalid_override,
        }

    def _settings_snapshot(self) -> Dict[str, Any]:
        settings_path = self._settings_path()
        if not settings_path.exists():
            return {
                "exists": False,
                "path": str(settings_path),
                "led_controllers_override": None,
                "no_leds": None,
                "needs_repair": True,
            }
        content = settings_path.read_text(encoding="utf-8", errors="replace")
        led_override = self._read_ini_key(content, "LEDControllersOverride")
        no_leds = self._read_ini_key(content, "NoLEDs")
        return {
            "exists": True,
            "path": str(settings_path),
            "led_controllers_override": led_override,
            "no_leds": no_leds,
            "needs_repair": (led_override or "").strip() != LEDWIZ_CONTROLLER_OVERRIDE or (no_leds or "").strip() != "0",
        }

    def _process_snapshot(self) -> Dict[str, Any]:
        from backend.services.blinky_service import partition_ledblinky_processes

        all_processes = self._find_ledblinky_processes()
        canonical, foreign = partition_ledblinky_processes(
            all_processes,
            self._exe_path(),
        )
        return {
            "running": bool(canonical),
            "processes": canonical,
            "canonical_processes": canonical,
            "foreign_processes": foreign,
            "foreign_running": bool(foreign),
            "all_processes": all_processes,
            "expected_path": str(self._exe_path()),
        }

    def _discover_installations(
        self,
        running_processes: Sequence[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Inspect only bounded, read-only LEDBlinky install candidates."""
        canonical_path = self._exe_path()
        candidates: list[tuple[Path, str]] = [(canonical_path, "canonical")]

        system_drive = str(os.environ.get("SystemDrive") or "").strip()
        if system_drive:
            system_root = (
                Path(system_drive + "\\")
                if re.fullmatch(r"[A-Za-z]:", system_drive)
                else Path(system_drive)
            )
            candidates.append(
                (system_root / "LEDBlinky" / "LEDBlinky.exe", "system_drive")
            )
        for location in self._registry_install_locations():
            root = Path(os.path.expandvars(str(location).strip().strip('"')))
            executable = root if root.name.lower() == "ledblinky.exe" else root / "LEDBlinky.exe"
            candidates.append((executable, "registry_install_location"))
        for entry in running_processes:
            raw_path = str(entry.get("path") or "").strip()
            if raw_path:
                candidates.append((Path(raw_path), "running_process"))

        merged: Dict[str, Dict[str, Any]] = {}
        running_by_path: Dict[str, list[Dict[str, Any]]] = {}
        for entry in running_processes:
            raw_path = str(entry.get("path") or "").strip()
            if raw_path:
                normalized = os.path.normcase(os.path.abspath(raw_path))
                running_by_path.setdefault(normalized, []).append(entry)

        canonical_normalized = os.path.normcase(os.path.abspath(str(canonical_path)))
        for executable, source in candidates:
            normalized = os.path.normcase(os.path.abspath(str(executable)))
            record = merged.setdefault(
                normalized,
                {
                    "path": str(executable),
                    "root": str(executable.parent),
                    "sources": [],
                    "exists": executable.is_file(),
                    "running": bool(running_by_path.get(normalized)),
                    "processes": running_by_path.get(normalized, []),
                    "canonical": normalized == canonical_normalized,
                },
            )
            if source not in record["sources"]:
                record["sources"].append(source)
            record["exists"] = bool(record["exists"] or executable.is_file())
            record["running"] = bool(record["running"] or running_by_path.get(normalized))

        canonical = merged[canonical_normalized]
        alternates = [
            record
            for normalized, record in merged.items()
            if normalized != canonical_normalized
            and (record["exists"] or record["running"])
        ]
        warnings = [
            (
                f"Alternate LEDBlinky installation detected at {record['path']}. "
                "W:\\LEDBlinky remains canonical; Device Doctor will not adopt, "
                "rewrite, move, or delete the alternate."
            )
            for record in alternates
        ]
        foreign_running = any(record["running"] for record in alternates) or any(
            not str(entry.get("path") or "").strip()
            for entry in running_processes
        )
        if foreign_running:
            warnings.insert(
                0,
                (
                    "A foreign LEDBlinky.exe process is running. Stop it manually "
                    "before using or repairing the canonical W:\\LEDBlinky install."
                ),
            )
        return {
            "canonical": canonical,
            "candidates": list(merged.values()),
            "alternates": alternates,
            "warnings": warnings,
            "foreign_running": foreign_running,
        }

    def _registry_install_locations(self) -> List[str]:
        if os.name != "nt":
            return []
        try:
            import winreg
        except ImportError:
            return []

        locations: List[str] = []
        uninstall_key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
        views = [
            getattr(winreg, "KEY_WOW64_64KEY", 0),
            getattr(winreg, "KEY_WOW64_32KEY", 0),
        ]
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            for view in dict.fromkeys(views):
                try:
                    parent = winreg.OpenKey(
                        hive,
                        uninstall_key,
                        0,
                        winreg.KEY_READ | view,
                    )
                except OSError:
                    continue
                with parent:
                    for index in range(512):
                        try:
                            child_name = winreg.EnumKey(parent, index)
                        except OSError:
                            break
                        try:
                            child = winreg.OpenKey(parent, child_name)
                        except OSError:
                            continue
                        with child:
                            try:
                                display_name = str(winreg.QueryValueEx(child, "DisplayName")[0])
                            except OSError:
                                continue
                            if "ledblinky" not in display_name.lower():
                                continue
                            try:
                                location = str(winreg.QueryValueEx(child, "InstallLocation")[0]).strip()
                            except OSError:
                                continue
                            if location and location not in locations:
                                locations.append(location)
        return locations

    def _manager_snapshot(self) -> Dict[str, Any]:
        try:
            from backend.services.blinky_service import (
                BlinkyProcessManager,
                find_ledblinky_processes,
                partition_ledblinky_processes,
            )

            manager = BlinkyProcessManager.get_existing_instance()
            all_processes = find_ledblinky_processes()
            processes, foreign = partition_ledblinky_processes(
                all_processes,
                self._exe_path(),
            )
            if manager is None:
                return {
                    "initialized": False,
                    "process_running": bool(processes),
                    "processes": processes,
                    "game_lighting_active": False,
                    "current_game": None,
                    "pending_selection": None,
                    "foreign_process_running": bool(foreign),
                    "foreign_processes": foreign,
                }
            status = manager.get_status()
            return {
                "initialized": True,
                "is_running": status.get("is_running"),
                "managed_is_running": status.get("managed_is_running"),
                "process_running": status.get("process_running"),
                "processes": status.get("processes", processes),
                "foreign_process_running": status.get(
                    "foreign_process_running",
                    bool(foreign),
                ),
                "foreign_processes": status.get("foreign_processes", foreign),
                "game_lighting_active": bool(status.get("game_lighting_active")),
                "current_game": status.get("current_game"),
                "pending_selection": status.get("pending_selection"),
                "last_command": status.get("last_command"),
            }
        except Exception as exc:
            return {
                "initialized": None,
                "game_lighting_active": False,
                "current_game": None,
                "pending_selection": None,
                "error": str(exc),
            }

    # ------------------------------------------------------------------
    # Repair
    # ------------------------------------------------------------------

    def _repair_gate(
        self,
        *,
        boards: Sequence[LEDWizBoard],
        settings: Dict[str, Any],
        commercial: Dict[str, Any],
        active_game: bool,
        foreign_process_running: bool,
    ) -> tuple[bool, List[str]]:
        blockers: List[str] = []
        if not boards:
            blockers.append("Windows/HID does not currently report a LED-Wiz board.")
        if not commercial.get("exists"):
            blockers.append(f"LEDBlinky.exe was not found at {commercial.get('executable_path')}.")
        if not settings.get("exists"):
            blockers.append(f"Settings.ini was not found at {settings.get('path')}.")
        if active_game:
            blockers.append("A game lighting session is active; stop the game before repairing LEDBlinky.")
        if foreign_process_running:
            blockers.append(
                "A foreign LEDBlinky.exe process is running; stop it manually before repair."
            )
        if not self._is_under_drive_root(self.ledblinky_root):
            blockers.append("LEDBlinky path is outside AA_DRIVE_ROOT.")
        if not (
            settings.get("needs_repair")
            or commercial.get("recent_log_no_controller")
            or commercial.get("recent_log_invalid_override")
        ):
            blockers.append("No high-confidence LEDBlinky detection repair is currently needed.")
        return (not blockers, blockers)

    def _backup_settings(self, settings_path: Path) -> Path:
        if not settings_path.exists():
            raise LEDDeviceDoctorError("settings_missing", f"Settings.ini not found at {settings_path}", 404)
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_dir = self.drive_root / ".aa" / "backups" / "ledblinky" / "settings"
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / f"Settings.ini.{timestamp}.bak"
        shutil.copy2(settings_path, backup_path)
        return backup_path

    def _repair_settings(self, settings_path: Path) -> Dict[str, Any]:
        content = settings_path.read_text(encoding="utf-8", errors="replace")
        updated = self._replace_ini_key(content, "OtherSettings", "LEDControllersOverride", LEDWIZ_CONTROLLER_OVERRIDE)
        updated = self._replace_ini_key(updated, "OtherSettings", "NoLEDs", "0")
        changed = updated != content
        if changed:
            temp_path = settings_path.with_suffix(settings_path.suffix + ".tmp")
            temp_path.write_text(updated, encoding="utf-8")
            os.replace(temp_path, settings_path)
        return {
            "status": "changed" if changed else "already_correct",
            "path": str(settings_path),
            "led_controllers_override": LEDWIZ_CONTROLLER_OVERRIDE,
            "no_leds": "0",
        }

    async def _ensure_shim_daemon(self) -> Dict[str, Any]:
        daemon_path = self.led_engine_dir / "ledwiz_daemon.exe"
        build_script = self.led_engine_dir / "build_daemon.bat"
        if daemon_path.exists():
            return {"status": "present", "path": str(daemon_path)}
        if not build_script.exists():
            return {
                "status": "manual_required",
                "path": str(daemon_path),
                "message": f"Build script missing. Compile ledwiz_daemon.cpp under {self.led_engine_dir}.",
            }
        try:
            completed = await asyncio.to_thread(
                subprocess.run,
                ["cmd", "/c", str(build_script)] if os.name == "nt" else [str(build_script)],
                cwd=str(self.led_engine_dir),
                capture_output=True,
                text=True,
                timeout=45,
                shell=False,
            )
        except Exception as exc:
            return {
                "status": "manual_required",
                "path": str(daemon_path),
                "message": f"Could not run {build_script}: {exc}",
            }
        if completed.returncode == 0 and daemon_path.exists():
            return {"status": "built", "path": str(daemon_path)}
        return {
            "status": "manual_required",
            "path": str(daemon_path),
            "message": "Build tools are unavailable or the build failed. Run backend/services/led_engine/build_daemon.bat from a Developer Command Prompt.",
            "stdout": completed.stdout[-1000:],
            "stderr": completed.stderr[-1000:],
        }

    async def _restart_ledblinky(self) -> Dict[str, Any]:
        quit_result = await self._run_ledblinky_cli(["2"], timeout=5.0)
        await asyncio.sleep(0.2)
        start_result = await self._run_ledblinky_cli(["1"], timeout=5.0)
        return {
            "status": "ok" if start_result.get("success") else "failed",
            "quit": quit_result,
            "start": start_result,
        }

    async def _validate_after_repair(self, log_offset: int) -> Dict[str, Any]:
        pulse_on = await self._run_ledblinky_cli(["14", "1,48"], timeout=5.0)
        await asyncio.sleep(0.25)
        pulse_off = await self._run_ledblinky_cli(["14", "1,0"], timeout=5.0)
        appended_lines = self._read_lines_since(self._log_path(), log_offset)
        new_no_controller = any(LEDBLINKY_NO_CONTROLLER_TEXT.lower() in line.lower() for line in appended_lines)
        success = bool(pulse_on.get("success")) and bool(pulse_off.get("success")) and not new_no_controller
        return {
            "success": success,
            "pulse_on": pulse_on,
            "pulse_off": pulse_off,
            "new_log_lines": appended_lines[-12:],
            "new_no_controller_log": new_no_controller,
        }

    async def _run_ledblinky_cli(self, args: Sequence[str], *, timeout: float) -> Dict[str, Any]:
        exe_path = self._exe_path()
        if not exe_path.exists():
            return {"success": False, "message": f"LEDBlinky.exe not found at {exe_path}"}
        try:
            process = await asyncio.create_subprocess_exec(
                str(exe_path),
                *[str(arg) for arg in args],
                cwd=str(self.ledblinky_root),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            return {"success": False, "message": f"Timeout after {timeout}s", "args": list(args)}
        except Exception as exc:
            return {"success": False, "message": str(exc), "args": list(args)}
        return {
            "success": process.returncode == 0,
            "returncode": process.returncode,
            "message": "OK" if process.returncode == 0 else (stderr.decode(errors="replace") or f"Exit code {process.returncode}"),
            "stdout": stdout.decode(errors="replace")[-500:],
            "stderr": stderr.decode(errors="replace")[-500:],
            "args": list(args),
        }

    # ------------------------------------------------------------------
    # Formatting and file helpers
    # ------------------------------------------------------------------

    def _diagnosis_layers(
        self,
        *,
        boards: Sequence[LEDWizBoard],
        hid_boards: Sequence[LEDWizBoard],
        direct_boards: Sequence[LEDWizBoard],
        shim: Dict[str, Any],
        commercial: Dict[str, Any],
        settings: Dict[str, Any],
        install_discovery: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        return [
            {
                "id": "windows_hid",
                "label": "Windows sees LED-Wiz",
                "status": "ok" if hid_boards or boards else "error",
                "message": self._board_message(hid_boards or boards, "Windows/HID"),
            },
            {
                "id": "aa_direct",
                "label": "Arcade Assistant direct detector",
                "status": "ok" if direct_boards or boards else "error",
                "message": self._board_message(direct_boards or boards, "Arcade Assistant"),
            },
            {
                "id": "shim_runtime",
                "label": "Arcade Assistant LED-Wiz shim",
                "status": "info",
                "message": "Custom shim output is disabled; commercial LEDBlinky owns physical output.",
            },
            {
                "id": "ledblinky_install_ownership",
                "label": "LEDBlinky install ownership",
                "status": (
                    "error"
                    if install_discovery.get("foreign_running")
                    else "warning"
                    if install_discovery.get("alternates")
                    else "ok"
                ),
                "message": (
                    "A foreign LEDBlinky.exe process is running outside W:\\LEDBlinky."
                    if install_discovery.get("foreign_running")
                    else (
                        f"Found {len(install_discovery.get('alternates') or [])} alternate "
                        "LEDBlinky installation(s); W:\\LEDBlinky remains canonical."
                    )
                    if install_discovery.get("alternates")
                    else "Only the canonical W:\\LEDBlinky installation was detected."
                ),
            },
            {
                "id": "commercial_ledblinky",
                "label": "Commercial LEDBlinky",
                "status": (
                    "error"
                    if commercial.get("recent_log_no_controller") or commercial.get("recent_log_invalid_override")
                    else "ok"
                    if commercial.get("exists")
                    else "error"
                ),
                "message": (
                    "LEDBlinky.exe recently logged that no LED controllers were detected."
                    if commercial.get("recent_log_no_controller")
                    else "LEDBlinky.exe recently logged an invalid LEDControllersOverride setting."
                    if commercial.get("recent_log_invalid_override")
                    else "LEDBlinky.exe is installed and has no recent no-controller log entry."
                    if commercial.get("exists")
                    else "LEDBlinky.exe is missing."
                ),
            },
            {
                "id": "settings",
                "label": "LEDBlinky settings",
                "status": "warning" if settings.get("needs_repair") else "ok",
                "message": (
                    "Settings should leave LEDControllersOverride blank and keep NoLEDs=0."
                    if settings.get("needs_repair")
                    else "Settings already leave controller override blank and LEDs enabled."
                ),
            },
        ]

    def _summary(self, layers: Sequence[Dict[str, Any]], repair_available: bool, blockers: Sequence[str]) -> Dict[str, str]:
        errors = [layer for layer in layers if layer.get("status") == "error"]
        warnings = [layer for layer in layers if layer.get("status") == "warning"]
        if repair_available:
            return {
                "status": "needs_repair",
                "severity": "warning",
                "message": "Windows sees the LED-Wiz, but LEDBlinky needs a repair pass.",
                "next_action": "Click Repair LEDBlinky Detection.",
            }
        if errors:
            return {
                "status": "blocked",
                "severity": "error",
                "message": errors[0].get("message", "Device Doctor found a blocking hardware issue."),
                "next_action": blockers[0] if blockers else "Fix the red Device Doctor row, then refresh.",
            }
        if warnings:
            return {
                "status": "warning",
                "severity": "warning",
                "message": warnings[0].get("message", "Device Doctor found a warning."),
                "next_action": blockers[0] if blockers else "Review the yellow Device Doctor row.",
            }
        return {
            "status": "ready",
            "severity": "ok",
            "message": "LED-Wiz and LEDBlinky detection look ready.",
            "next_action": "Run a short port pulse or continue to LED orientation.",
        }

    def _replace_ini_key(self, content: str, section: str, key: str, value: str) -> str:
        newline = "\r\n" if "\r\n" in content else "\n"
        lines = content.splitlines()
        section_header = f"[{section}]"
        in_section = False
        section_found = False
        key_found = False
        output: List[str] = []

        for line in lines:
            stripped = line.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                if in_section and not key_found:
                    output.append(f"{key}={value}")
                    key_found = True
                in_section = stripped.lower() == section_header.lower()
                section_found = section_found or in_section
                output.append(line)
                continue
            if in_section and stripped.lower().startswith(f"{key.lower()}="):
                output.append(f"{key}={value}")
                key_found = True
                continue
            output.append(line)

        if not section_found:
            output.extend(["", section_header, f"{key}={value}"])
        elif in_section and not key_found:
            output.append(f"{key}={value}")

        trailing = newline if content.endswith(("\r\n", "\n")) else ""
        return newline.join(output) + trailing

    def _read_ini_key(self, content: str, key: str) -> Optional[str]:
        target = key.lower()
        for line in content.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith((";", "#")):
                continue
            if "=" not in stripped:
                continue
            name, value = stripped.split("=", 1)
            if name.strip().lower() == target:
                return value.strip()
        return None

    def _append_change_log(self, result: Dict[str, Any]) -> None:
        log_path = self.drive_root / ".aa" / "logs" / "changes.jsonl"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "panel": "led-blinky",
            "action": "device_doctor_repair",
            "status": result.get("status"),
            "success": result.get("success"),
            "files_touched": result.get("files_touched", []),
            "backup_path": result.get("backup_path"),
        }
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=True) + "\n")

    def _find_ledblinky_processes(self) -> List[Dict[str, Any]]:
        try:
            from backend.services.blinky_service import find_ledblinky_processes

            return find_ledblinky_processes()
        except Exception:
            return []

    def _merge_boards(self, *groups: Iterable[LEDWizBoard]) -> List[LEDWizBoard]:
        merged: Dict[tuple[int, int], LEDWizBoard] = {}
        for group in groups:
            for board in group:
                if board.source.endswith("_error"):
                    continue
                merged.setdefault((board.vendor_id, board.product_id), board)
        return sorted(merged.values(), key=lambda board: board.product_id)

    def _board_message(self, boards: Sequence[LEDWizBoard], source: str) -> str:
        if not boards:
            return f"{source} does not currently report a LED-Wiz board."
        labels = ", ".join(f"Unit {board.unit} ({board.vendor_id:04X}:{board.product_id:04X})" for board in boards)
        return f"{source} sees LED-Wiz {labels}."

    def _settings_path(self) -> Path:
        return self.ledblinky_root / "Settings.ini"

    def _exe_path(self) -> Path:
        return self.ledblinky_root / "LEDBlinky.exe"

    def _log_path(self) -> Path:
        return self.ledblinky_root / "LEDBlinky.log"

    def _tail_lines(self, path: Path, *, limit: int) -> List[str]:
        if not path.exists():
            return []
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return lines[-limit:]

    def _read_lines_since(self, path: Path, offset: int) -> List[str]:
        if not path.exists():
            return []
        try:
            with path.open("rb") as handle:
                handle.seek(max(0, offset))
                data = handle.read()
        except OSError:
            return []
        return data.decode("utf-8", errors="replace").splitlines()

    def _file_size(self, path: Path) -> int:
        try:
            return path.stat().st_size
        except OSError:
            return 0

    def _is_under_drive_root(self, path: Path) -> bool:
        try:
            Path(path).resolve().relative_to(self.drive_root)
            return True
        except ValueError:
            return False

    def _unique_strings(self, values: Iterable[str]) -> List[str]:
        seen = set()
        unique: List[str] = []
        for value in values:
            if value in seen:
                continue
            seen.add(value)
            unique.append(value)
        return unique

    def _decode_path(self, value: Any) -> Optional[str]:
        if value is None:
            return None
        if isinstance(value, (bytes, bytearray)):
            return value.decode(errors="ignore")
        return str(value)

    def _is_ledwiz_id(self, vendor_id: int, product_id: int) -> bool:
        return vendor_id == LEDWIZ_VENDOR_ID and LEDWIZ_PID_MIN <= product_id <= LEDWIZ_PID_MAX

    def _unit_from_pid(self, product_id: int) -> int:
        return product_id - LEDWIZ_PID_MIN + 1
