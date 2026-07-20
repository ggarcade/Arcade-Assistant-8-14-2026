"""Deterministic Phase-A Natural Fit planning and coordinated application."""

from __future__ import annotations

import configparser
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import Any, Dict, Iterable, Optional

from . import audit_log
from .backup import create_backup
from .cabinet_bindings import CabinetBindingStore
from .led_blinky_translator import normalize_genre
from .mame_config_generator import _convert_captured_to_mame_joycode, _get_keycode_for_control


class NaturalFitError(RuntimeError):
    """Raised when a Natural Fit operation cannot be performed safely."""


STORE_RELATIVE = Path("config") / "mappings" / "natural_fit.json"
PREVIEW_TTL_SECONDS = 600
_PREVIEWS: Dict[str, Dict[str, Any]] = {}

_INPUT_RE = re.compile(r"<input\b[^>]*>.*?</input>", re.IGNORECASE | re.DOTALL)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical_json(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def _read_text_exact(path: Path) -> str:
    with open(path, "r", encoding="utf-8", newline="") as stream:
        return stream.read()


def _match_newlines(snippet: str, target: str) -> str:
    return snippet.replace("\n", "\r\n") if "\r\n" in target else snippet


def _xml_escape(value: Any) -> str:
    return (
        str(value or "")
        .replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _atomic_replace(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    temp = Path(name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def _process_names() -> Optional[set[str]]:
    if os.name != "nt":
        return set()
    try:
        result = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    names = set()
    for line in result.stdout.splitlines():
        match = re.match(r'^"([^"]+)"', line)
        if match:
            names.add(match.group(1).lower())
    return names


class NaturalFitService:
    def __init__(self, drive_root: Path) -> None:
        self.drive_root = Path(drive_root)
        self.store_path = self.drive_root / STORE_RELATIVE
        self.vendor_root = self.drive_root / "LEDBlinky"
        self.vendor_controls = self.vendor_root / "LEDBlinkyControls.xml"
        self.vendor_mame = self.vendor_root / "LEDBlinkyMinimizedMame.xml"
        self.controls_ini = self.vendor_root / "Controls.ini"
        self.colors_ini = self.vendor_root / "Colors.ini"
        self.launchbox_root = self.drive_root / "LaunchBox"

    def _read_store(self) -> Dict[str, Any]:
        if not self.store_path.exists():
            return {
                "version": 1,
                "enabled": False,
                "updated_at": None,
                "plans": {},
                "applied": {},
            }
        try:
            payload = json.loads(_read_text_exact(self.store_path))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise NaturalFitError(f"Natural Fit store is invalid: {exc}") from exc
        if not isinstance(payload, dict):
            raise NaturalFitError("Natural Fit store must contain a JSON object")
        payload.setdefault("plans", {})
        payload.setdefault("applied", {})
        payload.setdefault("enabled", False)
        return payload

    def status(self, *, cabinet_id: Optional[str] = None) -> Dict[str, Any]:
        store = self._read_store()
        binding_store = CabinetBindingStore(self.drive_root)
        binding = binding_store.status(cabinet_id=cabinet_id)
        return {
            "enabled": bool(store.get("enabled")),
            "target_file": STORE_RELATIVE.as_posix(),
            "plan_count": len(store.get("plans") or {}),
            "applied_count": len(store.get("applied") or {}),
            "cabinet_bindings": binding,
            "commercial_authority": "LEDBlinky",
            "phase": "mame_sparse_1_2_button",
            "neo_geo_enabled": False,
        }

    def _load_ini(self, path: Path) -> configparser.ConfigParser:
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        parser.optionxform = str
        if path.exists():
            parser.read(path, encoding="utf-8")
        return parser

    def _machine_index(self) -> Dict[str, Dict[str, Any]]:
        if not self.vendor_mame.exists():
            raise NaturalFitError(f"LEDBlinky MAME metadata is missing: {self.vendor_mame}")
        index: Dict[str, Dict[str, Any]] = {}
        try:
            root = ET.parse(self.vendor_mame).getroot()
        except (OSError, ET.ParseError) as exc:
            raise NaturalFitError(f"LEDBlinky MAME metadata is invalid: {exc}") from exc
        for machine in root.findall("machine"):
            rom = str(machine.get("name") or "").strip().lower()
            if not rom:
                continue
            controls = []
            input_node = machine.find("input")
            if input_node is not None:
                for control in input_node.findall("control"):
                    controls.append({
                        "player": int(control.get("player") or 1),
                        "buttons": int(control.get("buttons") or 0),
                        "type": control.get("type") or "",
                        "ways": control.get("ways") or "",
                    })
            index[rom] = {
                "rom": rom,
                "cloneof": str(machine.get("cloneof") or "").lower(),
                "romof": str(machine.get("romof") or "").lower(),
                "sourcefile": str(machine.get("sourcefile") or "").lower(),
                "controls": controls,
            }
        return index

    @staticmethod
    def _resolved_machine(index: Dict[str, Dict[str, Any]], rom: str) -> Optional[Dict[str, Any]]:
        current = index.get(rom.lower())
        visited = set()
        while current and not current.get("controls"):
            key = current.get("cloneof") or current.get("romof")
            if not key or key in visited:
                break
            visited.add(key)
            current = index.get(key)
        return current

    def _emulator_inventory(self) -> tuple[Dict[str, Dict[str, str]], Dict[str, str]]:
        path = self.launchbox_root / "Data" / "Emulators.xml"
        if not path.exists():
            raise NaturalFitError(f"LaunchBox emulator metadata is missing: {path}")
        root = ET.parse(path).getroot()
        definitions: Dict[str, Dict[str, str]] = {}
        defaults: Dict[str, str] = {}
        for node in root.findall("Emulator"):
            emulator_id = str(node.findtext("ID") or "").strip()
            if emulator_id:
                definitions[emulator_id] = {
                    "title": str(node.findtext("Title") or "").strip(),
                    "application_path": str(node.findtext("ApplicationPath") or "").strip(),
                }
        for node in root.findall("EmulatorPlatform"):
            if str(node.findtext("Default") or "").strip().lower() != "true":
                continue
            platform = str(node.findtext("Platform") or "").strip().lower()
            emulator_id = str(node.findtext("Emulator") or "").strip()
            if platform and emulator_id:
                defaults[platform] = emulator_id
        return definitions, defaults

    def _resolve_launchbox_path(self, raw: str) -> Path:
        normalized = str(PureWindowsPath(str(raw or "").replace("/", "\\")))
        path = Path(normalized)
        if not path.is_absolute():
            path = self.launchbox_root / path
        return path.resolve()

    def _installed_games(self) -> list[Dict[str, Any]]:
        definitions, defaults = self._emulator_inventory()
        owned_executables = {
            (self.drive_root / "Emulators" / "MAME" / "mame.exe").resolve(): "mame",
            (self.drive_root / "Emulators" / "MAME Gamepad" / "mame.exe").resolve(): "mame_gamepad",
        }
        games: list[Dict[str, Any]] = []
        platforms_dir = self.launchbox_root / "Data" / "Platforms"
        for xml_path in sorted(platforms_dir.glob("*.xml")) if platforms_dir.exists() else []:
            try:
                root = ET.parse(xml_path).getroot()
            except (OSError, ET.ParseError):
                continue
            for node in root.findall("Game"):
                platform = str(node.findtext("Platform") or xml_path.stem).strip()
                emulator_id = str(node.findtext("Emulator") or "").strip() or defaults.get(platform.lower(), "")
                definition = definitions.get(emulator_id)
                if not definition or not definition.get("application_path"):
                    continue
                executable = self._resolve_launchbox_path(definition["application_path"])
                lane = owned_executables.get(executable)
                if not lane:
                    continue
                application = str(node.findtext("ApplicationPath") or "").strip()
                rom = PureWindowsPath(application.replace("/", "\\")).stem.lower()
                if not rom:
                    continue
                games.append({
                    "game_id": str(node.findtext("ID") or "").strip(),
                    "title": str(node.findtext("Title") or rom).strip(),
                    "platform": platform,
                    "genre": str(node.findtext("Genre") or "").strip(),
                    "rom": rom,
                    "lane": lane,
                    "executable": str(executable),
                })
        deduped: Dict[str, Dict[str, Any]] = {}
        for game in games:
            deduped.setdefault(game["rom"], game)
        return list(deduped.values())

    @staticmethod
    def _action_metadata(
        parser: configparser.ConfigParser,
        colors: configparser.ConfigParser,
        rom: str,
        player: int,
        button: int,
    ) -> Dict[str, str]:
        key = f"P{player}_BUTTON{button}"
        fallback_key = f"P1_BUTTON{button}"
        voice = parser.get(rom, key, fallback=None) if parser.has_section(rom) else None
        if not voice and parser.has_section(rom):
            voice = parser.get(rom, fallback_key, fallback=None)
        color = colors.get(rom, key, fallback=None) if colors.has_section(rom) else None
        if not color and colors.has_section(rom):
            color = colors.get(rom, fallback_key, fallback=None)
        return {"voice": voice or f"Button {button}", "color": color or ""}

    def _build_plans(
        self,
        *,
        roms: Optional[Iterable[str]] = None,
        overrides: Optional[Dict[str, Dict[str, str]]] = None,
    ) -> tuple[list[Dict[str, Any]], list[Dict[str, Any]]]:
        requested = {str(rom).strip().lower() for rom in (roms or []) if str(rom).strip()}
        overrides = {str(key).lower(): value for key, value in (overrides or {}).items()}
        machines = self._machine_index()
        actions = self._load_ini(self.controls_ini)
        colors = self._load_ini(self.colors_ini)
        plans: list[Dict[str, Any]] = []
        locked: list[Dict[str, Any]] = []

        for game in self._installed_games():
            rom = game["rom"]
            if requested and rom not in requested:
                continue
            machine = self._resolved_machine(machines, rom)
            if not machine:
                continue
            genre = normalize_genre(game.get("genre"))
            is_neo_geo = "neogeo" in machine.get("sourcefile", "") or machine.get("romof") == "neogeo"
            if genre == "fighting":
                locked.append({**game, "reason": "canonical_fighting_layout"})
                continue
            if is_neo_geo:
                locked.append({**game, "reason": "neo_geo_deferred"})
                continue
            controls = [control for control in machine.get("controls") or [] if control.get("player") in (1, 2)]
            button_count = max([control.get("buttons", 0) for control in controls] or [0])
            if button_count not in (1, 2):
                continue

            moves: Dict[str, str] = {}
            metadata: Dict[str, Dict[str, str]] = {}
            for player in sorted({control.get("player", 1) for control in controls} or {1}):
                for button in range(1, button_count + 1):
                    logical = f"P{player}_BUTTON{button}"
                    moves[logical] = f"p{player}.button{4 + button}"
                    metadata[logical] = self._action_metadata(actions, colors, rom, player, button)

            source = "generated"
            if rom in overrides:
                source = "operator"
                for logical, physical in overrides[rom].items():
                    logical_name = str(logical).strip().upper()
                    physical_name = str(physical).strip().lower()
                    if logical_name not in moves:
                        raise NaturalFitError(f"{rom}: unsupported action override {logical_name}")
                    if not re.fullmatch(r"p[12]\.button[1-8]", physical_name):
                        raise NaturalFitError(f"{rom}: unsupported physical target {physical_name}")
                    moves[logical_name] = physical_name

            plans.append({
                **game,
                "button_count": button_count,
                "moves": moves,
                "actions": metadata,
                "source": source,
                "locked": False,
            })
        return plans, locked

    @staticmethod
    def _mame_input(plan: Dict[str, Any], bindings: Dict[str, Any], encoder_mode: str) -> str:
        lines = ["<input>"]
        for logical, physical in sorted(plan["moves"].items()):
            binding = bindings.get(physical) or {}
            captured = binding.get("input") if isinstance(binding, dict) else None
            if not isinstance(captured, dict) or not captured.get("keycode"):
                raise NaturalFitError(f"{plan['rom']}: {physical} has no married input capture")
            if encoder_mode == "keyboard":
                code = _get_keycode_for_control(physical, {"keycode": captured["keycode"]})
            else:
                code = _convert_captured_to_mame_joycode(captured["keycode"], physical)
            lines.extend([
                f'  <port type="{_xml_escape(logical)}">',
                f'    <newseq type="standard">{_xml_escape(code)}</newseq>',
                "  </port>",
            ])
        lines.append("</input>")
        return "\n".join(lines)

    @staticmethod
    def _insert_or_replace_input(text: str, snippet: str, managed: Optional[str]) -> str:
        snippet = _match_newlines(snippet, text)
        current = _INPUT_RE.search(text)
        if current:
            if not managed or current.group(0) != managed:
                raise NaturalFitError("Existing per-ROM MAME input is operator-owned")
            return text[: current.start()] + snippet + text[current.end() :]
        closing = text.rfind("</system>")
        if closing < 0:
            raise NaturalFitError("MAME cfg has no closing system element")
        indented = "\n".join("        " + line for line in snippet.splitlines())
        return text[:closing] + indented + "\n    " + text[closing:]

    @staticmethod
    def _remove_managed_input(text: str, managed: str) -> str:
        match = _INPUT_RE.search(text)
        if not match or match.group(0) != managed:
            raise NaturalFitError("Natural Fit MAME input changed externally; revert refused")
        line_start = text.rfind("\n", 0, match.start()) + 1
        line_end = text.find("\n", match.end())
        if line_end < 0:
            line_end = match.end()
        else:
            line_end += 1
        return text[:line_start] + text[line_end:]

    @staticmethod
    def _group_pattern(rom: str) -> re.Pattern[str]:
        return re.compile(
            rf'<controlGroup\b[^>]*\bgroupName="{re.escape(rom)}"[^>]*>.*?</controlGroup>',
            re.IGNORECASE | re.DOTALL,
        )

    def _led_group(self, plan: Dict[str, Any]) -> str:
        players = sorted({int(logical[1]) for logical in plan["moves"]})
        lines = [
            f'<controlGroup groupName="{_xml_escape(plan["rom"])}" voice="{_xml_escape(plan["title"])}" '
            f'numPlayers="{max(players or [1])}" alternating="1">',
        ]
        for player in players:
            lines.append(f'  <player number="{player}">')
            for logical, physical in sorted(plan["moves"].items()):
                if int(logical[1]) != player:
                    continue
                meta = plan["actions"].get(logical) or {}
                physical_vendor = physical.replace("p", "P", 1).replace(".button", "_BUTTON").upper()
                lines.append(
                    f'    <control name="{physical_vendor}" voice="{_xml_escape(meta.get("voice"))}" '
                    f'color="{_xml_escape(meta.get("color"))}"/>'
                )
            lines.append("  </player>")
        lines.append("</controlGroup>")
        return "\n".join(lines)

    def _insert_or_replace_group(self, text: str, rom: str, snippet: str, managed: Optional[str]) -> str:
        snippet = _match_newlines(snippet, text)
        pattern = self._group_pattern(rom)
        current = pattern.search(text)
        if current:
            if not managed or current.group(0) != managed:
                raise NaturalFitError(f"{rom}: existing LEDBlinky Controls Editor group is operator-owned")
            return text[: current.start()] + snippet + text[current.end() :]
        mame = re.search(r'<emulator\b[^>]*\bemuname="MAME"[^>]*>', text, re.IGNORECASE)
        if not mame:
            raise NaturalFitError("LEDBlinkyControls.xml has no MAME emulator section")
        closing = text.find("</emulator>", mame.end())
        if closing < 0:
            raise NaturalFitError("LEDBlinky MAME emulator section is not closed")
        indented = "\n".join("    " + line for line in snippet.splitlines())
        return text[:closing] + indented + "\n  " + text[closing:]

    def _remove_managed_group(self, text: str, rom: str, managed: str) -> str:
        match = self._group_pattern(rom).search(text)
        if not match or match.group(0) != managed:
            raise NaturalFitError(f"{rom}: Natural Fit LED group changed externally; revert refused")
        line_start = text.rfind("\n", 0, match.start()) + 1
        line_end = text.find("\n", match.end())
        if line_end < 0:
            line_end = match.end()
        else:
            line_end += 1
        return text[:line_start] + text[line_end:]

    def _cfg_path(self, plan: Dict[str, Any]) -> Path:
        lane = "MAME Gamepad" if plan["lane"] == "mame_gamepad" else "MAME"
        return self.drive_root / "Emulators" / lane / "cfg" / f"{plan['rom']}.cfg"

    def create_preview(
        self,
        *,
        roms: Optional[Iterable[str]] = None,
        overrides: Optional[Dict[str, Dict[str, str]]] = None,
        cabinet_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        binding_store = CabinetBindingStore(self.drive_root)
        binding_doc = binding_store.load()
        current_cabinet_id = binding_store.cabinet_id(cabinet_id)
        binding_status = binding_store.status(cabinet_id=current_cabinet_id)
        blockers = []
        if not binding_status.get("cabinet_match") or not binding_status.get("led_hash_match"):
            blockers.append("Cabinet marry-pass evidence is stale or belongs to another cabinet")
        if binding_status.get("missing_controls"):
            blockers.append("Cabinet marry pass is incomplete")
        if binding_status.get("unreconciled_controls"):
            blockers.append("Cabinet marry pass must be reconciled through Chuck before Natural Fit can apply")
        plans, locked = self._build_plans(roms=roms, overrides=overrides)
        store = self._read_store()
        applied = store.get("applied") or {}
        controls = json.loads(_read_text_exact(self.drive_root / "config" / "mappings" / "controls.json"))
        encoder_mode = str(controls.get("encoder_mode") or "xinput").lower()
        vendor_text = _read_text_exact(self.vendor_controls)
        vendor_updated = vendor_text
        writes: list[Dict[str, Any]] = []
        applied_records: Dict[str, Any] = {}

        for plan in plans:
            rom = plan["rom"]
            prior = applied.get(rom) if isinstance(applied.get(rom), dict) else {}
            try:
                input_snippet = self._mame_input(plan, binding_doc.get("bindings") or {}, encoder_mode)
                cfg_path = self._cfg_path(plan)
                if cfg_path.exists():
                    cfg_text = _read_text_exact(cfg_path)
                else:
                    cfg_text = (
                        '<?xml version="1.0"?>\n<mameconfig version="10">\n'
                        f'    <system name="{_xml_escape(rom)}">\n    </system>\n</mameconfig>\n'
                    )
                cfg_updated = self._insert_or_replace_input(cfg_text, input_snippet, prior.get("mame_input"))
                applied_input = _INPUT_RE.search(cfg_updated)
                if not applied_input:
                    raise NaturalFitError(f"{rom}: generated MAME input was not present after merge")
                if cfg_updated != cfg_text:
                    writes.append({"path": cfg_path, "before": cfg_text, "after": cfg_updated, "rom": rom, "kind": "mame"})

                group = self._led_group(plan)
                vendor_updated = self._insert_or_replace_group(vendor_updated, rom, group, prior.get("led_group"))
                applied_group = self._group_pattern(rom).search(vendor_updated)
                if not applied_group:
                    raise NaturalFitError(f"{rom}: generated LED group was not present after merge")
                applied_records[rom] = {
                    "lane": plan["lane"],
                    "mame_file": str(cfg_path.relative_to(self.drive_root)).replace("\\", "/"),
                    "mame_input": applied_input.group(0),
                    "led_group": applied_group.group(0),
                    "applied_at": _now_iso(),
                }
            except (NaturalFitError, OSError, UnicodeDecodeError) as exc:
                blockers.append(str(exc))

        if vendor_updated != vendor_text:
            writes.append({"path": self.vendor_controls, "before": vendor_text, "after": vendor_updated, "kind": "ledblinky"})

        next_store = deepcopy(store)
        next_store.update({
            "version": 1,
            "enabled": bool(plans),
            "updated_at": _now_iso(),
            "cabinet_id": binding_doc.get("cabinet_id"),
            "phase": "mame_sparse_1_2_button",
        })
        next_store["plans"] = {**(store.get("plans") or {}), **{plan["rom"]: plan for plan in plans}}
        next_store["applied"] = {**applied, **applied_records}
        writes.append({
            "path": self.store_path,
            "before": _read_text_exact(self.store_path) if self.store_path.exists() else "",
            "after": _canonical_json(next_store),
            "kind": "state",
        })

        fingerprint = "".join(
            f"{write['path']}:{_sha(write['before'].encode('utf-8'))}:{_sha(write['after'].encode('utf-8'))}"
            for write in writes
        )
        preview_id = _sha(fingerprint.encode("utf-8"))
        preview = {
            "preview_id": preview_id,
            "created_at": time.time(),
            "plans": plans,
            "locked": locked,
            "blockers": sorted(set(blockers)),
            "writes": writes,
            "summary": {
                "planned": len(plans),
                "locked": len(locked),
                "files": len(writes),
            },
            "cabinet_id": current_cabinet_id,
        }
        _PREVIEWS[preview_id] = preview
        return {
            "preview_id": preview_id,
            "plans": plans,
            "locked": locked,
            "blockers": preview["blockers"],
            "summary": preview["summary"],
            "targets": [str(write["path"].relative_to(self.drive_root)).replace("\\", "/") for write in writes],
            "ready": not preview["blockers"] and bool(plans),
        }

    def _commit(self, writes: list[Dict[str, Any]], *, action: str, updated_by: str) -> Dict[str, Any]:
        backups: Dict[str, Optional[str]] = {}
        originals: Dict[Path, Optional[bytes]] = {}
        written: list[Path] = []
        for write in writes:
            path = Path(write["path"]).resolve()
            try:
                path.relative_to(self.drive_root.resolve())
            except ValueError as exc:
                raise NaturalFitError(f"Natural Fit target is outside the drive root: {path}") from exc
            originals[path] = path.read_bytes() if path.exists() else None
            backups[str(path)] = str(create_backup(path, self.drive_root)) if path.exists() else None

        try:
            for write in writes:
                path = Path(write["path"]).resolve()
                expected_before = write["before"].encode("utf-8")
                actual_before = path.read_bytes() if path.exists() else b""
                if actual_before != expected_before:
                    raise NaturalFitError(f"Natural Fit preview is stale for {path}")
                expected_after = write["after"].encode("utf-8")
                _atomic_replace(path, expected_after)
                written.append(path)
                if path.read_bytes() != expected_after:
                    raise NaturalFitError(f"Natural Fit readback mismatch for {path}")
            audit_log.append_strict(
                {
                    "scope": "natural_fit",
                    "action": action,
                    "updated_by": updated_by,
                    "targets": [str(path.relative_to(self.drive_root)).replace("\\", "/") for path in written],
                    "backups": backups,
                    "readback_verified": True,
                    "transactional": True,
                },
                drive_root=self.drive_root,
            )
        except Exception as exc:
            rollback_errors: list[str] = []
            for path in reversed(written):
                try:
                    original = originals[path]
                    if original is None:
                        if path.exists():
                            path.unlink()
                        if path.exists():
                            raise NaturalFitError(f"Natural Fit rollback could not remove {path}")
                    else:
                        _atomic_replace(path, original)
                        if path.read_bytes() != original:
                            raise NaturalFitError(f"Natural Fit rollback readback mismatch for {path}")
                except Exception as rollback_exc:
                    rollback_errors.append(str(rollback_exc))
            if rollback_errors:
                raise NaturalFitError(
                    f"Natural Fit transaction failed and rollback was incomplete: {'; '.join(rollback_errors)}"
                ) from exc
            raise NaturalFitError(f"Natural Fit transaction rolled back: {exc}") from exc
        return {"targets": len(written), "backups": backups, "readback_verified": True, "audit_log_written": True}

    def apply(self, preview_id: str, *, updated_by: str, cabinet_id: Optional[str] = None) -> Dict[str, Any]:
        preview = _PREVIEWS.get(preview_id)
        if not preview or time.time() - float(preview.get("created_at", 0)) > PREVIEW_TTL_SECONDS:
            raise NaturalFitError("Natural Fit preview is missing or expired")
        if preview.get("blockers"):
            raise NaturalFitError("Natural Fit apply is blocked: " + "; ".join(preview["blockers"]))
        if not preview.get("plans"):
            raise NaturalFitError("Natural Fit preview contains no eligible games")
        binding_store = CabinetBindingStore(self.drive_root)
        current_cabinet_id = binding_store.cabinet_id(cabinet_id)
        if preview.get("cabinet_id") != current_cabinet_id:
            raise NaturalFitError("Natural Fit preview belongs to another cabinet")
        if not binding_store.status(cabinet_id=current_cabinet_id).get("ready"):
            raise NaturalFitError("Cabinet marry proof is stale or unreconciled")
        process_names = _process_names()
        if process_names is None:
            raise NaturalFitError("Unable to verify that MAME and LEDBlinky Controls Editor are closed")
        if "ledblinkycontrolseditor.exe" in process_names or "mame.exe" in process_names:
            raise NaturalFitError("Close MAME and LEDBlinky Controls Editor before applying Natural Fit")
        result = self._commit(preview["writes"], action="natural_fit_apply", updated_by=updated_by)
        _PREVIEWS.pop(preview_id, None)
        return {"status": "applied", "plans_applied": len(preview["plans"]), **result}

    def revert(
        self,
        *,
        scope: str,
        rom: Optional[str],
        updated_by: str,
        cabinet_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        store = self._read_store()
        current_cabinet_id = CabinetBindingStore(self.drive_root).cabinet_id(cabinet_id)
        if store.get("cabinet_id") != current_cabinet_id:
            raise NaturalFitError("Natural Fit state belongs to another cabinet")
        applied = store.get("applied") or {}
        if scope not in {"all", "game"}:
            raise NaturalFitError("Revert scope must be 'all' or 'game'")
        target_roms = list(applied) if scope == "all" else [str(rom or "").strip().lower()]
        if not target_roms:
            raise NaturalFitError("There are no applied Natural Fit plans to revert")
        if scope == "game" and (not target_roms[0] or target_roms[0] not in applied):
            raise NaturalFitError("Requested ROM has no applied Natural Fit plan")
        vendor_text = _read_text_exact(self.vendor_controls)
        vendor_updated = vendor_text
        writes: list[Dict[str, Any]] = []
        for target_rom in target_roms:
            record = applied.get(target_rom) or {}
            cfg_path = self.drive_root / str(record.get("mame_file") or "")
            if cfg_path.exists():
                before = _read_text_exact(cfg_path)
                after = self._remove_managed_input(before, str(record.get("mame_input") or ""))
                writes.append({"path": cfg_path, "before": before, "after": after, "kind": "mame", "rom": target_rom})
            vendor_updated = self._remove_managed_group(vendor_updated, target_rom, str(record.get("led_group") or ""))
        if vendor_updated != vendor_text:
            writes.append({"path": self.vendor_controls, "before": vendor_text, "after": vendor_updated, "kind": "ledblinky"})
        next_store = deepcopy(store)
        for target_rom in target_roms:
            next_store.get("applied", {}).pop(target_rom, None)
        next_store["enabled"] = bool(next_store.get("applied"))
        next_store["updated_at"] = _now_iso()
        writes.append({
            "path": self.store_path,
            "before": _read_text_exact(self.store_path),
            "after": _canonical_json(next_store),
            "kind": "state",
        })
        result = self._commit(writes, action="natural_fit_revert", updated_by=updated_by)
        return {"status": "reverted", "roms": target_roms, **result}
