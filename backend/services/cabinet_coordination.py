"""Appliance-grade coordination above Controller Chuck and LED Blinky.

Portable layout intents contain logical control names only. Controller Chuck
resolves those names to emulator inputs; LED Blinky resolves the same names to
lights. This service compiles reviewed previews and keeps an exact transaction
receipt without ever changing either base calibration.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import tempfile
import time
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from . import audit_log
from .backup import create_backup
from .cabinet_bindings import CabinetBindingStore
from .natural_fit import (
    NaturalFitError,
    NaturalFitService,
    _INPUT_RE,
    _canonical_json,
    _process_names,
    _read_text_exact,
)


class CabinetCoordinationError(RuntimeError):
    """Raised when a layout intent cannot be proven or applied safely."""


INTENT_SCHEMA = "cabinet_layout_intent.v1"
INTENT_STORE_SCHEMA = "cabinet_layout_intents.v1"
INTENT_STORE_RELATIVE = Path("config/mappings/cabinet_layout_intents.json")
STATE_RELATIVE = Path(".aa/state/cabinet-coordination/state.json")
JOURNAL_RELATIVE = Path(".aa/state/cabinet-coordination/journal.json")
RECEIPTS_RELATIVE = Path(".aa/state/cabinet-coordination/receipts")
IDEMPOTENCY_RELATIVE = Path(".aa/state/cabinet-coordination/idempotency.json")
PREVIEW_TTL_SECONDS = 10 * 60

_INTENT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,79}$")
_ACTION_RE = re.compile(
    r"^(?:P(?P<button_player>[1-4])_BUTTON(?P<button>[1-8])|"
    r"START(?P<start_player>[1-4])|COIN(?P<coin_player>[1-4]))$"
)
_CONTROL_RE = re.compile(
    r"^p(?P<player>[1-4])\.(?:button(?P<button>[1-8])|start|coin)$"
)
_HARDWARE_TOKEN_RE = re.compile(
    r"(?:KEYCODE|JOYCODE|MOUSECODE|WINMM|XINPUT|LEDWIZ|LED-WIZ|CHANNEL[_:\s]*\d)",
    re.IGNORECASE,
)
_PREVIEWS: Dict[str, Dict[str, Any]] = {}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=str(path.parent),
    )
    temporary = Path(name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _json_bytes(payload: Dict[str, Any]) -> bytes:
    return _canonical_json(payload).encode("utf-8")


def _read_json_optional(path: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    if not path.exists():
        return deepcopy(default)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CabinetCoordinationError(f"Coordination state is unreadable: {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise CabinetCoordinationError(f"Coordination state must be a JSON object: {path}")
    return payload


def _encoded(value: str) -> str:
    return base64.b64encode(value.encode("utf-8")).decode("ascii")


def _decoded(value: str) -> str:
    return base64.b64decode(value.encode("ascii"), validate=True).decode("utf-8")


def _walk_strings(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield str(key)
            yield from _walk_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_strings(item)


def _player_for_action(match: re.Match[str]) -> int:
    return int(
        match.group("button_player")
        or match.group("start_player")
        or match.group("coin_player")
    )


class CabinetCoordinationService:
    def __init__(self, drive_root: Path) -> None:
        self.drive_root = Path(drive_root).resolve()
        self.binding_store = CabinetBindingStore(self.drive_root)
        self.natural_fit = NaturalFitService(self.drive_root)
        self.intent_store_path = self.drive_root / INTENT_STORE_RELATIVE
        self.state_path = self.drive_root / STATE_RELATIVE
        self.journal_path = self.drive_root / JOURNAL_RELATIVE
        self.receipts_path = self.drive_root / RECEIPTS_RELATIVE
        self.idempotency_path = self.drive_root / IDEMPOTENCY_RELATIVE

    @staticmethod
    def validate_intent(intent: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(intent, dict):
            raise CabinetCoordinationError("Layout intent must be a JSON object")
        if intent.get("schema_version") != INTENT_SCHEMA:
            raise CabinetCoordinationError(
                f"Layout intent schema must be {INTENT_SCHEMA}"
            )
        intent_id = str(intent.get("intent_id") or "").strip().lower()
        if not _INTENT_ID_RE.fullmatch(intent_id):
            raise CabinetCoordinationError(
                "Layout intent_id must be a portable lowercase identifier"
            )
        mode = str(intent.get("mode") or "").strip().lower()
        if mode not in {"lighting_only", "gameplay_and_lighting"}:
            raise CabinetCoordinationError(
                "Layout intent mode must be lighting_only or gameplay_and_lighting"
            )
        try:
            player_count = int(intent.get("player_count"))
        except (TypeError, ValueError) as exc:
            raise CabinetCoordinationError(
                "Layout intent player_count must be between 1 and 4"
            ) from exc
        if player_count not in {1, 2, 3, 4}:
            raise CabinetCoordinationError(
                "Layout intent player_count must be between 1 and 4"
            )

        scope = intent.get("scope")
        if not isinstance(scope, dict):
            raise CabinetCoordinationError("Layout intent scope is required")
        platform = str(scope.get("platform") or "").strip().lower()
        if platform not in {"arcade", "mame"}:
            raise CabinetCoordinationError(
                "Cabinet coordination currently accepts Chuck-owned Arcade/MAME games only"
            )
        roms = sorted(
            {
                str(rom).strip().lower()
                for rom in (scope.get("roms") or [])
                if str(rom).strip()
            }
        )
        if not roms or len(roms) > 500:
            raise CabinetCoordinationError(
                "Layout intent scope must name between 1 and 500 ROMs"
            )
        if any(not re.fullmatch(r"[a-z0-9][a-z0-9._+-]{0,127}", rom) for rom in roms):
            raise CabinetCoordinationError("Layout intent contains an invalid ROM name")

        raw_assignments = intent.get("assignments")
        if not isinstance(raw_assignments, list) or not raw_assignments:
            raise CabinetCoordinationError(
                "Layout intent requires at least one logical assignment"
            )
        assignments: list[Dict[str, str]] = []
        seen_actions: set[str] = set()
        seen_controls: set[str] = set()
        for raw in raw_assignments:
            if not isinstance(raw, dict):
                raise CabinetCoordinationError("Every layout assignment must be an object")
            action = str(raw.get("action") or "").strip().upper()
            control = str(raw.get("control") or "").strip().lower()
            action_match = _ACTION_RE.fullmatch(action)
            control_match = _CONTROL_RE.fullmatch(control)
            if not action_match or not control_match:
                raise CabinetCoordinationError(
                    f"Layout assignment must use stable logical IDs: {action or control}"
                )
            action_player = _player_for_action(action_match)
            control_player = int(control_match.group("player"))
            if action_player != control_player:
                raise CabinetCoordinationError(
                    f"Cross-player assignment is not allowed: {action} -> {control}"
                )
            if action_player > player_count:
                raise CabinetCoordinationError(
                    f"{action} exceeds the intent's {player_count}-player topology"
                )
            action_button = action_match.group("button")
            control_button = control_match.group("button")
            if action_player >= 3 and (
                (action_button and int(action_button) > 4)
                or (control_button and int(control_button) > 4)
            ):
                raise CabinetCoordinationError(
                    "P3/P4 support only Buttons 1-4, Start, and Coin"
                )
            if action in seen_actions or control in seen_controls:
                raise CabinetCoordinationError(
                    "Layout intent cannot duplicate an action or physical control"
                )
            seen_actions.add(action)
            seen_controls.add(control)
            assignments.append(
                {
                    "action": action,
                    "control": control,
                    "color": str(raw.get("color") or "").strip()[:64],
                    "voice": str(raw.get("voice") or action.replace("_", " ").title()).strip()[:160],
                }
            )

        normalized = {
            "schema_version": INTENT_SCHEMA,
            "intent_id": intent_id,
            "mode": mode,
            "player_count": player_count,
            "scope": {"platform": "Arcade", "roms": roms},
            "assignments": assignments,
        }
        if any(_HARDWARE_TOKEN_RE.search(value) for value in _walk_strings(normalized)):
            raise CabinetCoordinationError(
                "Portable layout intents cannot contain input codes, device IDs, or LED channels"
            )
        return normalized

    def _state(self) -> Dict[str, Any]:
        state = _read_json_optional(
            self.state_path,
            {
                "schema_version": "cabinet_coordination_state.v1",
                "active": {},
                "updated_at": None,
            },
        )
        state.setdefault("active", {})
        return state

    def _intent_store(self) -> Dict[str, Any]:
        store = _read_json_optional(
            self.intent_store_path,
            {"schema_version": INTENT_STORE_SCHEMA, "intents": {}},
        )
        if store.get("schema_version") != INTENT_STORE_SCHEMA:
            raise CabinetCoordinationError("Portable layout intent store has an unsupported schema")
        store.setdefault("intents", {})
        return store

    def _idempotency(self) -> Dict[str, Any]:
        store = _read_json_optional(
            self.idempotency_path,
            {"schema_version": "cabinet_coordination_idempotency.v1", "keys": {}},
        )
        store.setdefault("keys", {})
        return store

    def _record_activation_idempotency(self, journal: Dict[str, Any]) -> None:
        key = str(journal.get("idempotency_key") or "").strip()
        if not key:
            raise CabinetCoordinationError(
                "Activated coordination receipt is missing its idempotency key"
            )
        record = {
            "receipt_id": str(journal.get("receipt_id") or ""),
            "preview_digest": str(journal.get("preview_digest") or ""),
            "activated_at": str(journal.get("activated_at") or ""),
        }
        if not all(record.values()):
            raise CabinetCoordinationError(
                "Activated coordination receipt is incomplete"
            )
        idempotency = self._idempotency()
        prior = idempotency["keys"].get(key)
        if isinstance(prior, dict) and prior != record:
            raise CabinetCoordinationError(
                "Activated coordination receipt conflicts with its idempotency record"
            )
        idempotency["keys"][key] = record
        _atomic_write(self.idempotency_path, _json_bytes(idempotency))

    def status(self, *, cabinet_id: Optional[str] = None) -> Dict[str, Any]:
        binding = self.binding_store.status(cabinet_id=cabinet_id)
        intents = self._intent_store()
        state = self._state()
        receipts = (
            len(list(self.receipts_path.glob("*.json")))
            if self.receipts_path.exists()
            else 0
        )
        player_mode = binding.get("player_mode")
        physical_4p_verified = bool(binding.get("ready") and player_mode == "4p")
        return {
            "schema_version": "cabinet_coordination_status.v1",
            "ready": bool(binding.get("ready")) and not self.journal_path.exists(),
            "cabinet_binding": binding,
            "player_mode": player_mode,
            "portable_intent_count": len(intents.get("intents") or {}),
            "active_game_count": len(state.get("active") or {}),
            "receipt_count": receipts,
            "recovery_required": self.journal_path.exists(),
            "four_player": {
                "software_supported": True,
                "physical_verified": physical_4p_verified,
                "status": (
                    "verified"
                    if physical_4p_verified
                    else "physically_unverified"
                ),
            },
            "chuck_lane_capabilities": {
                "mame": {
                    "coordination_status": "supported",
                    "reason": "Proven per-ROM text renderer and authoritative MAME metadata.",
                },
                "mame_gamepad": {
                    "coordination_status": "deferred",
                    "reason": "Chuck can render this lane, but the per-ROM coordination adapter is not yet proven.",
                },
                "supermodel": {
                    "coordination_status": "deferred",
                    "reason": "Chuck owns a profile/game override renderer; neutral per-ROM activation is not yet proven.",
                },
                "model2": {
                    "coordination_status": "blocked",
                    "reason": "Native binary CFG/*.input schema still requires hardware proof.",
                },
                "arcade_profiles": {
                    "coordination_status": "portable_source",
                    "reason": "Portable logical intents are preserved across factory seal and compiled per cabinet.",
                },
            },
            "display_text": (
                "Cabinet coordination is ready."
                if binding.get("ready") and not self.journal_path.exists()
                else "Cabinet coordination is blocked; review the listed proof gates."
            ),
            "spoken_text": (
                "Cabinet coordination is ready."
                if binding.get("ready") and not self.journal_path.exists()
                else "Cabinet coordination needs attention before a layout can be applied."
            ),
        }

    def _plans(self, intent: Dict[str, Any]) -> list[Dict[str, Any]]:
        installed = {
            str(game.get("rom") or "").strip().lower(): game
            for game in self.natural_fit._installed_games()
        }
        missing = [rom for rom in intent["scope"]["roms"] if rom not in installed]
        if missing:
            raise CabinetCoordinationError(
                f"Layout intent names ROMs outside Chuck's installed Arcade/MAME domain: {missing}"
            )
        machine_index = self.natural_fit._machine_index()
        highest_assigned_player = max(
            _player_for_action(_ACTION_RE.fullmatch(assignment["action"]))
            for assignment in intent["assignments"]
        )
        for rom in intent["scope"]["roms"]:
            machine = self.natural_fit._resolved_machine(machine_index, rom)
            metadata_players = int((machine or {}).get("players") or 0)
            if not machine or metadata_players < highest_assigned_player:
                raise CabinetCoordinationError(
                    f"{rom}: layout assigns Player {highest_assigned_player}, "
                    f"but authoritative MAME metadata supports {metadata_players or 'no proven'} players"
                )
        moves = {
            assignment["action"]: assignment["control"]
            for assignment in intent["assignments"]
        }
        actions = {
            assignment["action"]: {
                "color": assignment["color"],
                "voice": assignment["voice"],
            }
            for assignment in intent["assignments"]
        }
        return [
            {
                **installed[rom],
                "moves": deepcopy(moves),
                "actions": deepcopy(actions),
                "source": intent["intent_id"],
                "intent_id": intent["intent_id"],
                "locked": False,
            }
            for rom in intent["scope"]["roms"]
        ]

    def create_preview(
        self,
        *,
        intent: Dict[str, Any],
        cabinet_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        normalized = self.validate_intent(intent)
        current_cabinet_id = self.binding_store.cabinet_id(cabinet_id)
        binding = self.binding_store.status(cabinet_id=current_cabinet_id)
        blockers = list(binding.get("blockers") or [])
        if not binding.get("ready"):
            preview_id = secrets.token_hex(32)
            digest = _sha(_json_bytes(normalized))
            preview = {
                "preview_id": preview_id,
                "preview_digest": digest,
                "created_at": time.time(),
                "expires_at": time.time() + PREVIEW_TTL_SECONDS,
                "intent": normalized,
                "cabinet_id": current_cabinet_id,
                "writes": [],
                "blockers": blockers or ["Cabinet binding is not ready"],
            }
            _PREVIEWS[preview_id] = preview
            return self._public_preview(preview)
        if normalized["player_count"] > int(binding.get("player_count") or 0):
            blockers.append(
                f"Intent requires {normalized['player_count']} players, but this cabinet is {binding.get('player_mode')}"
            )

        plans = self._plans(normalized)
        controls = json.loads(
            _read_text_exact(
                self.drive_root / "config/mappings/controls.json"
            )
        )
        mappings = controls.get("mappings") if isinstance(controls.get("mappings"), dict) else {}
        encoder_mode = str(controls.get("encoder_mode") or "xinput").lower()
        vendor_before = _read_text_exact(self.natural_fit.vendor_controls)
        vendor_after = vendor_before
        state = self._state()
        next_state = deepcopy(state)
        intents = self._intent_store()
        next_intents = deepcopy(intents)
        natural_state = self.natural_fit._read_store()
        writes: list[Dict[str, Any]] = []
        records: Dict[str, Any] = {}

        for plan in plans:
            rom = plan["rom"]
            active = (
                (state.get("active") or {}).get(rom)
                if isinstance((state.get("active") or {}).get(rom), dict)
                else {}
            )
            legacy = (
                (natural_state.get("applied") or {}).get(rom)
                if isinstance((natural_state.get("applied") or {}).get(rom), dict)
                else {}
            )
            prior_input = active.get("mame_input") or legacy.get("mame_input")
            prior_group = active.get("led_group") or legacy.get("led_group")
            record: Dict[str, Any] = {
                "intent_id": normalized["intent_id"],
                "mode": normalized["mode"],
                "lane": plan["lane"],
                "updated_at": _now_iso(),
            }
            try:
                if normalized["mode"] == "gameplay_and_lighting":
                    snippet = self.natural_fit._mame_input(
                        plan,
                        mappings,
                        encoder_mode,
                    )
                    cfg_path = self.natural_fit._cfg_path(plan)
                    cfg_before = (
                        _read_text_exact(cfg_path)
                        if cfg_path.exists()
                        else (
                            '<?xml version="1.0"?>\n<mameconfig version="10">\n'
                            f'    <system name="{rom}">\n    </system>\n</mameconfig>\n'
                        )
                    )
                    cfg_after = self.natural_fit._insert_or_replace_input(
                        cfg_before,
                        snippet,
                        prior_input,
                    )
                    applied_input = _INPUT_RE.search(cfg_after)
                    if not applied_input:
                        raise CabinetCoordinationError(
                            f"{rom}: compiled Chuck input is missing after merge"
                        )
                    record.update(
                        {
                            "mame_file": cfg_path.relative_to(self.drive_root).as_posix(),
                            "mame_input": applied_input.group(0),
                        }
                    )
                    if cfg_after != cfg_before:
                        writes.append(
                            {
                                "path": cfg_path,
                                "before": cfg_before,
                                "after": cfg_after,
                                "owner": "controller_chuck",
                                "kind": "gameplay",
                            }
                        )

                led_group = self.natural_fit._led_group(plan)
                vendor_after = self.natural_fit._insert_or_replace_group(
                    vendor_after,
                    rom,
                    led_group,
                    prior_group,
                )
                applied_group = self.natural_fit._group_pattern(rom).search(vendor_after)
                if not applied_group:
                    raise CabinetCoordinationError(
                        f"{rom}: compiled LED Blinky group is missing after merge"
                    )
                record["led_group"] = applied_group.group(0)
                records[rom] = record
            except (NaturalFitError, OSError, UnicodeDecodeError) as exc:
                blockers.append(str(exc))

        if vendor_after != vendor_before:
            writes.append(
                {
                    "path": self.natural_fit.vendor_controls,
                    "before": vendor_before,
                    "after": vendor_after,
                    "owner": "led_blinky",
                    "kind": "lighting",
                }
            )

        next_intents["intents"][normalized["intent_id"]] = normalized
        next_state["active"] = {**(state.get("active") or {}), **records}
        next_state["cabinet_id"] = current_cabinet_id
        next_state["updated_at"] = _now_iso()
        writes.extend(
            [
                {
                    "path": self.intent_store_path,
                    "before": (
                        _read_text_exact(self.intent_store_path)
                        if self.intent_store_path.exists()
                        else ""
                    ),
                    "after": _canonical_json(next_intents),
                    "owner": "coordinator",
                    "kind": "portable_intent",
                },
                {
                    "path": self.state_path,
                    "before": (
                        _read_text_exact(self.state_path)
                        if self.state_path.exists()
                        else ""
                    ),
                    "after": _canonical_json(next_state),
                    "owner": "coordinator",
                    "kind": "active_state",
                },
            ]
        )
        for write in writes:
            write["before_exists"] = Path(write["path"]).exists()
            write["after_exists"] = True
        fingerprint = {
            "intent": normalized,
            "cabinet_id": current_cabinet_id,
            "writes": [
                {
                    "path": Path(write["path"]).relative_to(self.drive_root).as_posix(),
                    "before": _sha(write["before"].encode("utf-8")),
                    "after": _sha(write["after"].encode("utf-8")),
                    "owner": write["owner"],
                    "before_exists": write["before_exists"],
                    "after_exists": write["after_exists"],
                }
                for write in writes
            ],
        }
        preview_id = secrets.token_hex(32)
        preview = {
            "preview_id": preview_id,
            "preview_digest": _sha(_json_bytes(fingerprint)),
            "created_at": time.time(),
            "expires_at": time.time() + PREVIEW_TTL_SECONDS,
            "intent": normalized,
            "plans": plans,
            "cabinet_id": current_cabinet_id,
            "writes": writes,
            "blockers": sorted(set(blockers)),
        }
        _PREVIEWS[preview_id] = preview
        return self._public_preview(preview)

    def _public_preview(self, preview: Dict[str, Any]) -> Dict[str, Any]:
        changes = {
            "controller_chuck": [],
            "led_blinky": [],
            "coordinator": [],
        }
        for write in preview.get("writes") or []:
            changes[write["owner"]].append(
                {
                    "target": Path(write["path"]).relative_to(self.drive_root).as_posix(),
                    "kind": write["kind"],
                    "before_sha256": _sha(write["before"].encode("utf-8")),
                    "after_sha256": _sha(write["after"].encode("utf-8")),
                }
            )
        ready = not preview.get("blockers") and bool(preview.get("writes"))
        summary = (
            f"Ready: {len(changes['controller_chuck'])} gameplay file changes and "
            f"{len(changes['led_blinky'])} lighting file changes."
            if ready
            else "Blocked: " + "; ".join(preview.get("blockers") or ["no file changes"])
        )
        return {
            "schema_version": "cabinet_coordination_preview.v1",
            "preview_id": preview["preview_id"],
            "preview_digest": preview["preview_digest"],
            "expires_at": preview["expires_at"],
            "intent": preview["intent"],
            "ready": ready,
            "blockers": preview.get("blockers") or [],
            "changes_by_owner": changes,
            "physical_confirmation_required": ready,
            "display_text": summary,
            "spoken_text": summary,
        }

    def _journal_payload(
        self,
        preview: Dict[str, Any],
        *,
        receipt_id: str,
        idempotency_key: str,
        action: str,
        writes: Optional[list[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        journal_writes = writes if writes is not None else preview["writes"]
        return {
            "schema_version": "cabinet_coordination_journal.v1",
            "status": "prepared",
            "action": action,
            "receipt_id": receipt_id,
            "idempotency_key": idempotency_key,
            "preview_id": preview["preview_id"],
            "preview_digest": preview["preview_digest"],
            "cabinet_id": preview["cabinet_id"],
            "intent_id": preview["intent"]["intent_id"],
            "created_at": _now_iso(),
            "writes": [
                {
                    "path": Path(write["path"]).relative_to(self.drive_root).as_posix(),
                    "before": _encoded(write["before"]),
                    "after": _encoded(write["after"]),
                    "owner": write["owner"],
                    "kind": write["kind"],
                    "before_exists": bool(write.get("before_exists", True)),
                    "after_exists": bool(write.get("after_exists", True)),
                }
                for write in journal_writes
            ],
        }

    def _commit_writes(
        self,
        writes: list[Dict[str, Any]],
        *,
        action: str,
        updated_by: str,
    ) -> Dict[str, Any]:
        normalized: list[Dict[str, Any]] = []
        originals: Dict[Path, tuple[bool, bytes]] = {}
        backups: Dict[str, Optional[str]] = {}
        seen: set[Path] = set()
        root = self.drive_root.resolve()
        for write in writes:
            path = Path(write["path"]).resolve()
            try:
                path.relative_to(root)
            except ValueError as exc:
                raise CabinetCoordinationError(
                    f"Coordination target is outside the drive root: {path}"
                ) from exc
            if path in seen:
                raise CabinetCoordinationError(
                    f"Coordination transaction repeats a target: {path}"
                )
            seen.add(path)
            exists = path.exists()
            current = path.read_bytes() if exists else b""
            expected_exists = bool(write.get("before_exists", True))
            expected = str(write["before"]).encode("utf-8")
            if exists != expected_exists or (exists and current != expected):
                raise CabinetCoordinationError(
                    f"Coordination preview is stale for {path}"
                )
            originals[path] = (exists, current)
            backups[str(path)] = (
                str(create_backup(path, self.drive_root)) if exists else None
            )
            normalized.append({**write, "path": path})

        changed: list[Path] = []
        try:
            for write in normalized:
                path = write["path"]
                after_exists = bool(write.get("after_exists", True))
                after = str(write["after"]).encode("utf-8")
                if after_exists:
                    _atomic_write(path, after)
                else:
                    path.unlink(missing_ok=True)
                changed.append(path)
                actual_exists = path.exists()
                actual = path.read_bytes() if actual_exists else b""
                if actual_exists != after_exists or (
                    actual_exists and actual != after
                ):
                    raise CabinetCoordinationError(
                        f"Coordination readback mismatch for {path}"
                    )
            audit_log.append_strict(
                {
                    "scope": "cabinet_coordination",
                    "action": action,
                    "updated_by": updated_by,
                    "targets": [
                        path.relative_to(root).as_posix() for path in changed
                    ],
                    "backups": backups,
                    "readback_verified": True,
                    "transactional": True,
                },
                drive_root=self.drive_root,
            )
        except Exception as exc:
            rollback_errors: list[str] = []
            for path in reversed(changed):
                try:
                    existed, payload = originals[path]
                    if existed:
                        _atomic_write(path, payload)
                    else:
                        path.unlink(missing_ok=True)
                    if path.exists() != existed or (
                        existed and path.read_bytes() != payload
                    ):
                        raise CabinetCoordinationError(
                            f"Coordination rollback readback mismatch for {path}"
                        )
                except Exception as rollback_exc:
                    rollback_errors.append(str(rollback_exc))
            if rollback_errors:
                raise CabinetCoordinationError(
                    "Coordination transaction failed and rollback was incomplete: "
                    + "; ".join(rollback_errors)
                ) from exc
            raise CabinetCoordinationError(
                f"Coordination transaction rolled back: {exc}"
            ) from exc
        return {
            "targets": len(changed),
            "backups": backups,
            "readback_verified": True,
            "audit_log_written": True,
        }

    @staticmethod
    def _reverse_writes(writes: Iterable[Dict[str, Any]]) -> list[Dict[str, Any]]:
        return [
            {
                **write,
                "before": write["after"],
                "after": write["before"],
                "before_exists": bool(write.get("after_exists", True)),
                "after_exists": bool(write.get("before_exists", True)),
            }
            for write in reversed(list(writes))
        ]

    def _journal_writes(self, journal: Dict[str, Any]) -> list[Dict[str, Any]]:
        writes: list[Dict[str, Any]] = []
        root = self.drive_root.resolve()
        for item in journal.get("writes") or []:
            relative = Path(str(item.get("path") or ""))
            if relative.is_absolute():
                raise CabinetCoordinationError(
                    "Coordination journal contains an absolute target"
                )
            path = (root / relative).resolve()
            try:
                path.relative_to(root)
            except ValueError as exc:
                raise CabinetCoordinationError(
                    "Coordination journal target escapes the drive root"
                ) from exc
            try:
                before = _decoded(str(item["before"]))
                after = _decoded(str(item["after"]))
            except (KeyError, ValueError, UnicodeDecodeError) as exc:
                raise CabinetCoordinationError(
                    "Coordination journal contains invalid transaction bytes"
                ) from exc
            writes.append(
                {
                    "path": path,
                    "before": before,
                    "after": after,
                    "owner": str(item.get("owner") or "coordinator"),
                    "kind": str(item.get("kind") or "recovery"),
                    "before_exists": bool(item.get("before_exists", True)),
                    "after_exists": bool(item.get("after_exists", True)),
                }
            )
        if not writes:
            raise CabinetCoordinationError(
                "Coordination journal contains no recoverable targets"
            )
        return writes

    def recover_interrupted_transaction(
        self,
        *,
        updated_by: str,
    ) -> Dict[str, Any]:
        if not self.journal_path.exists():
            return {"status": "not_required", "targets": 0}
        journal = _read_json_optional(self.journal_path, {})
        if journal.get("schema_version") != "cabinet_coordination_journal.v1":
            raise CabinetCoordinationError(
                "Interrupted coordination journal has an unsupported schema"
            )
        receipt_id = str(journal.get("receipt_id") or "")
        receipt_path = self.receipts_path / f"{receipt_id}.json"
        receipt = _read_json_optional(receipt_path, {})
        terminal_status = (
            "reverted" if journal.get("action") == "revert" else "activated"
        )
        if receipt.get("status") == terminal_status:
            if terminal_status == "activated":
                self._record_activation_idempotency(receipt)
            self.journal_path.unlink(missing_ok=True)
            return {
                "status": "completed_receipt_recovered",
                "receipt_id": receipt_id,
                "targets": 0,
            }

        writes = self._journal_writes(journal)
        restore: list[Dict[str, Any]] = []
        for write in writes:
            path = Path(write["path"])
            exists = path.exists()
            current = path.read_bytes() if exists else b""
            before = str(write["before"]).encode("utf-8")
            after = str(write["after"]).encode("utf-8")
            matches_before = exists == write["before_exists"] and (
                not exists or current == before
            )
            matches_after = exists == write["after_exists"] and (
                not exists or current == after
            )
            if matches_before:
                continue
            if matches_after:
                restore.append(self._reverse_writes([write])[0])
                continue
            raise CabinetCoordinationError(
                f"Interrupted coordination target changed externally: {path}"
            )
        result = (
            self._commit_writes(
                restore,
                action="cabinet_coordination_crash_recovery",
                updated_by=updated_by,
            )
            if restore
            else {"targets": 0, "readback_verified": True}
        )
        self.journal_path.unlink(missing_ok=True)
        return {"status": "rolled_back_interrupted_transaction", **result}

    def apply_files(
        self,
        preview_id: str,
        *,
        preview_digest: str,
        idempotency_key: str,
        updated_by: str,
        cabinet_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        key = str(idempotency_key or "").strip()
        if not key or len(key) > 200:
            raise CabinetCoordinationError("A bounded idempotency key is required")
        self.recover_interrupted_transaction(updated_by=updated_by)
        idempotency = self._idempotency()
        prior = (idempotency.get("keys") or {}).get(key)
        if isinstance(prior, dict):
            if prior.get("preview_digest") != preview_digest:
                raise CabinetCoordinationError(
                    "Idempotency key was already used for a different layout preview"
                )
            return {
                "status": "already_applied",
                "receipt_id": prior.get("receipt_id"),
                "idempotent": True,
            }
        preview = _PREVIEWS.get(preview_id)
        if (
            not preview
            or float(preview.get("expires_at") or 0) <= time.time()
        ):
            raise CabinetCoordinationError(
                "Coordination preview is missing or expired"
            )
        if preview.get("preview_digest") != preview_digest:
            raise CabinetCoordinationError(
                "Coordination preview digest does not match the reviewed preview"
            )
        if preview.get("blockers"):
            raise CabinetCoordinationError(
                "Coordination apply is blocked: " + "; ".join(preview["blockers"])
            )
        current_cabinet = self.binding_store.cabinet_id(cabinet_id)
        if preview.get("cabinet_id") != current_cabinet:
            raise CabinetCoordinationError(
                "Coordination preview belongs to another cabinet"
            )
        if not self.binding_store.status(cabinet_id=current_cabinet).get("ready"):
            raise CabinetCoordinationError(
                "Cabinet evidence changed after the coordination preview"
            )
        processes = _process_names()
        if processes is None:
            raise CabinetCoordinationError(
                "Unable to verify MAME and LEDBlinky Controls Editor process state"
            )
        if "mame.exe" in processes or "ledblinkycontrolseditor.exe" in processes:
            raise CabinetCoordinationError(
                "Close MAME and LEDBlinky Controls Editor before applying a layout"
            )

        receipt_id = secrets.token_hex(24)
        journal = self._journal_payload(
            preview,
            receipt_id=receipt_id,
            idempotency_key=key,
            action="apply",
        )
        _atomic_write(self.journal_path, _json_bytes(journal))
        try:
            result = self._commit_writes(
                preview["writes"],
                action="cabinet_coordination_apply",
                updated_by=updated_by,
            )
        except Exception:
            self.journal_path.unlink(missing_ok=True)
            raise
        journal["status"] = "files_applied"
        journal["files_applied_at"] = _now_iso()
        _atomic_write(self.journal_path, _json_bytes(journal))
        preview["receipt_id"] = receipt_id
        preview["idempotency_key"] = key
        preview["files_applied"] = True
        return {
            "status": "files_applied",
            "receipt_id": receipt_id,
            "preview_id": preview_id,
            "preview_digest": preview_digest,
            "idempotent": False,
            **result,
        }

    def finalize_activation(self, preview_id: str) -> Dict[str, Any]:
        preview = _PREVIEWS.get(preview_id)
        if not preview or not preview.get("files_applied"):
            raise CabinetCoordinationError(
                "Coordination activation receipt is missing"
            )
        journal = _read_json_optional(self.journal_path, {})
        if journal.get("receipt_id") != preview.get("receipt_id"):
            raise CabinetCoordinationError(
                "Coordination transaction journal does not match the activation"
            )
        journal["status"] = "activated"
        journal["activated_at"] = _now_iso()
        receipt_path = self.receipts_path / f"{journal['receipt_id']}.json"
        _atomic_write(receipt_path, _json_bytes(journal))
        self._record_activation_idempotency(journal)
        self.journal_path.unlink(missing_ok=True)
        _PREVIEWS.pop(preview_id, None)
        return {
            "status": "activated",
            "receipt_id": journal["receipt_id"],
            "physical_verified": False,
        }

    def rollback_activation(
        self,
        preview_id: str,
        *,
        updated_by: str,
    ) -> Dict[str, Any]:
        preview = _PREVIEWS.get(preview_id)
        if not preview or not preview.get("files_applied"):
            raise CabinetCoordinationError(
                "Coordination rollback receipt is missing"
            )
        reverse = self._reverse_writes(preview["writes"])
        result = self._commit_writes(
            reverse,
            action="cabinet_coordination_activation_rollback",
            updated_by=updated_by,
        )
        self.journal_path.unlink(missing_ok=True)
        _PREVIEWS.pop(preview_id, None)
        return {"status": "rolled_back", **result}

    def revert_files(
        self,
        receipt_id: str,
        *,
        updated_by: str,
        cabinet_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        self.recover_interrupted_transaction(updated_by=updated_by)
        receipt_path = self.receipts_path / f"{str(receipt_id or '').strip()}.json"
        receipt = _read_json_optional(receipt_path, {})
        if not receipt or receipt.get("status") != "activated":
            raise CabinetCoordinationError(
                "Coordination receipt is missing or already reverted"
            )
        current_cabinet = self.binding_store.cabinet_id(cabinet_id)
        if receipt.get("cabinet_id") != current_cabinet:
            raise CabinetCoordinationError(
                "Coordination receipt belongs to another cabinet"
            )
        original = self._journal_writes(receipt)
        reverse = self._reverse_writes(original)
        revert_preview = {
            "preview_id": str(receipt.get("preview_id") or ""),
            "preview_digest": str(receipt.get("preview_digest") or ""),
            "cabinet_id": current_cabinet,
            "intent": {"intent_id": str(receipt.get("intent_id") or "")},
            "writes": reverse,
        }
        journal = self._journal_payload(
            revert_preview,
            receipt_id=str(receipt_id),
            idempotency_key="",
            action="revert",
            writes=reverse,
        )
        _atomic_write(self.journal_path, _json_bytes(journal))
        result = self._commit_writes(
            reverse,
            action="cabinet_coordination_revert",
            updated_by=updated_by,
        )
        journal["status"] = "files_reverted"
        journal["files_reverted_at"] = _now_iso()
        _atomic_write(self.journal_path, _json_bytes(journal))
        return {
            "status": "files_reverted",
            "receipt_id": receipt_id,
            "physical_verified": False,
            **result,
        }

    def finalize_revert(self, receipt_id: str) -> Dict[str, Any]:
        receipt_path = self.receipts_path / f"{str(receipt_id or '').strip()}.json"
        receipt = _read_json_optional(receipt_path, {})
        journal = _read_json_optional(self.journal_path, {})
        if (
            receipt.get("status") != "activated"
            or journal.get("action") != "revert"
            or journal.get("receipt_id") != receipt_id
            or journal.get("status") != "files_reverted"
        ):
            raise CabinetCoordinationError(
                "Coordination revert activation receipt is missing"
            )
        receipt["status"] = "reverted"
        receipt["reverted_at"] = _now_iso()
        _atomic_write(receipt_path, _json_bytes(receipt))
        self.journal_path.unlink(missing_ok=True)
        audit_log.append_strict(
            {
                "scope": "cabinet_coordination",
                "action": "receipt_reverted",
                "receipt_id": receipt_id,
                "updated_by": updated_by,
            },
            drive_root=self.drive_root,
        )
        return {
            "status": "reverted",
            "receipt_id": receipt_id,
            "physical_verified": False,
        }

    def rollback_revert(
        self,
        receipt_id: str,
        *,
        updated_by: str,
    ) -> Dict[str, Any]:
        journal = _read_json_optional(self.journal_path, {})
        if (
            journal.get("action") != "revert"
            or journal.get("receipt_id") != receipt_id
            or journal.get("status") != "files_reverted"
        ):
            raise CabinetCoordinationError(
                "Coordination revert rollback receipt is missing"
            )
        reverse = self._reverse_writes(self._journal_writes(journal))
        result = self._commit_writes(
            reverse,
            action="cabinet_coordination_revert_rollback",
            updated_by=updated_by,
        )
        self.journal_path.unlink(missing_ok=True)
        return {"status": "rolled_back", "receipt_id": receipt_id, **result}
