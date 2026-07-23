"""Chuck's RetroArch-Arcade lane (Round 3 v1 — deterministic pad pinning).

WHY(CHUCK-RA-1): Chuck owns panel input for arcade games wherever they launch
(docs/CONTROLLER_CHUCK_ROUND3_PLAN.md). On this drive Sega Naomi, Sammy
Atomiswave, and SNK Neo Geo AES/MVS launch through the plain RetroArch install;
their platforms are already chuck-owned in retroarch_adapter.PLATFORM_OWNER_MAP
and their per-launch override cfgs are regenerated under
``<state>/chuck/canonical_configs`` and appended at launch.

The cabinet encoder presents as XInput-spoofed pads, so RetroArch autoconfigures
the RetroPad itself. What launches actually need pinned deterministically is
PLAYER ORDER: player 1 must always be the encoder pad the P1 cluster was
captured on, player 2 the second pad — otherwise players can swap between
boots. v1 derives that pinning from ``config/mappings/controls.json`` capture
topology, refuses loudly when the capture data cannot be trusted (empty
keycodes, duplicated physical inputs, both players on one pad — exactly the
defects the Cabinet Marry Pass exists to cure), and applies preview→confirm
into a Chuck-owned store that the adapter injects ONLY into chuck-owned
platform launch overrides. Wiz's console platforms and the RetroArch-Controller
canonical stack are never touched.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.constants.paths import Paths
from .led_transaction import transactional_write_text


class RetroArchArcadeLaneError(RuntimeError):
    """Raised when the RetroArch-Arcade lane cannot operate safely."""


STORE_RELATIVE = Path("config") / "mappings" / "retroarch_arcade_input.json"
CONTROLS_RELATIVE = Path("config") / "mappings" / "controls.json"

_PLAYER_CONTROL_RE = re.compile(r"^p([12])\.(button[1-8]|start|coin|up|down|left|right)$")
_REQUIRED_PER_PLAYER = ("up", "down", "left", "right", "button1", "start", "coin")

# WHY(CHUCK-RA-4): the 2026-07-23 round-2 hands test proved curated hotkey
# lists lose — the nulled binds (menu/pause/save/load) stopped firing but
# shader_next (raw RB) and a speed toggle slipped through because they were
# not on the list. Null RetroArch's entire gamepad-hotkey vocabulary instead;
# unknown keys in an appendconfig are inert on older builds, so the superset
# is safe across RA versions and clones.
HOTKEY_BTN_KEYS = (
    "enable_hotkey", "menu_toggle", "exit_emulator", "close_content", "reset",
    "toggle_fast_forward", "hold_fast_forward", "toggle_slowmotion",
    "hold_slowmotion", "rewind", "pause_toggle", "frame_advance",
    "save_state", "load_state", "state_slot_increase", "state_slot_decrease",
    "shader_next", "shader_prev", "shader_toggle", "screenshot", "mute",
    "volume_up", "volume_down", "osk_toggle", "fps_toggle",
    "disk_eject_toggle", "disk_next", "disk_prev", "grab_mouse_toggle",
    "game_focus_toggle", "toggle_fullscreen", "desktop_menu_toggle",
    "recording_toggle", "streaming_toggle", "runahead_toggle", "ai_service",
    "cheat_index_plus", "cheat_index_minus", "cheat_toggle",
    "overlay_next", "turbo_fire_toggle",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical_json(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def chuck_retroarch_platforms() -> List[str]:
    """Chuck-owned RetroArch platforms, from the adapter's single source of truth."""
    from .adapters.retroarch_adapter import PLATFORM_OWNER_MAP

    return sorted(name for name, owner in PLATFORM_OWNER_MAP.items() if owner == "chuck")


class RetroArchArcadeLane:
    def __init__(self, drive_root: Optional[Path] = None) -> None:
        self.drive_root = Path(drive_root) if drive_root is not None else Paths.drive_root()
        self.store_path = self.drive_root / STORE_RELATIVE
        self.controls_path = self.drive_root / CONTROLS_RELATIVE

    # ------------------------------------------------------------------
    # Source reading and validation
    # ------------------------------------------------------------------

    def _read_controls(self) -> Dict[str, Any]:
        if not self.controls_path.exists():
            raise RetroArchArcadeLaneError(f"Controller mapping is missing: {self.controls_path}")
        try:
            payload = json.loads(self.controls_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RetroArchArcadeLaneError(f"Controller mapping could not be read: {exc}") from exc
        if not isinstance(payload, dict):
            raise RetroArchArcadeLaneError("Controller mapping must contain a JSON object")
        return payload

    @staticmethod
    def _joystick_index(entry: Dict[str, Any]) -> Optional[int]:
        raw = entry.get("raw_input") if isinstance(entry.get("raw_input"), dict) else {}
        for source in (entry, raw):
            value = source.get("joystick_index")
            if isinstance(value, int) and value >= 0:
                return value
        return None

    def analyze(self) -> Dict[str, Any]:
        """Validate controls.json capture data for lane derivation.

        Returns per-player pad indices plus loud, specific blockers. The
        blocker wording names the Cabinet Marry Pass because reconciliation
        through it is the designed cure for every defect detected here.
        """
        controls = self._read_controls()
        mappings = controls.get("mappings") if isinstance(controls.get("mappings"), dict) else {}
        blockers: List[str] = []
        keycode_owners: Dict[str, List[str]] = {}
        player_indices: Dict[str, Dict[int, int]] = {"1": {}, "2": {}}
        seen: Dict[str, Dict[str, Any]] = {}

        for logical, entry in mappings.items():
            match = _PLAYER_CONTROL_RE.match(str(logical).strip().lower())
            if not match or not isinstance(entry, dict):
                continue
            player = match.group(1)
            seen[f"p{player}.{match.group(2)}"] = entry

            keycode = str(entry.get("keycode") or "").strip()
            if not keycode:
                blockers.append(f"{logical} has no captured input code")
            else:
                keycode_owners.setdefault(keycode, []).append(str(logical))

            if entry.get("source_matches_cabinet") is False:
                blockers.append(f"{logical} was captured from a non-authoritative device")

            index = self._joystick_index(entry)
            if index is not None:
                bucket = player_indices[player]
                bucket[index] = bucket.get(index, 0) + 1

        for player in ("1", "2"):
            for control in _REQUIRED_PER_PLAYER:
                if f"p{player}.{control}" not in seen:
                    blockers.append(f"p{player}.{control} has never been captured")

        for keycode, owners in sorted(keycode_owners.items()):
            if len(owners) > 1:
                blockers.append(
                    f"Duplicate physical input {keycode} is mapped to {', '.join(sorted(owners))}"
                )

        def _dominant(player: str) -> Optional[int]:
            bucket = player_indices[player]
            if not bucket:
                return None
            if len(bucket) > 1:
                spread = ", ".join(str(i) for i in sorted(bucket))
                blockers.append(
                    f"Player {player} captures span multiple encoder pads (indices {spread})"
                )
                return None
            return next(iter(bucket))

        p1_index = _dominant("1")
        p2_index = _dominant("2")
        if p1_index is not None and p2_index is not None and p1_index == p2_index:
            blockers.append(
                f"Player 1 and Player 2 captures share encoder pad index {p1_index}; "
                "the two-player topology requires distinct pads"
            )

        if blockers:
            blockers.append(
                "Run the Cabinet Marry Pass (LED Blinky -> Natural Fit) and confirm the "
                "Chuck reconciliation to replace these captures with finger-proven truth."
            )

        return {
            "blockers": sorted(set(blockers)),
            "p1_pad_index": p1_index,
            "p2_pad_index": p2_index,
            "controls_sha256": _sha(self.controls_path.read_bytes()),
            "captured_controls": len(seen),
        }

    # ------------------------------------------------------------------
    # Plan rendering
    # ------------------------------------------------------------------

    @staticmethod
    def _render_lines(p1_index: int, p2_index: int) -> List[str]:
        # WHY(CHUCK-RA-1): pad-order pinning only in v1. The encoder pads are
        # XInput; RetroArch autoconfigures the RetroPad layout itself, and
        # per-core arcade button arrangements stay deferred until marry-proven
        # capture data exists to derive them from.
        #
        # WHY(CHUCK-RA-2): the cabinet retroarch.cfg arms gamepad hotkeys
        # (menu btn0, pause btn1, save/load state btn3/4, hotkey-enable btn6,
        # exit btn7) directly on top of the buttons a fighter holds during
        # play — 2026-07-23 hands test summoned the menu mid-game. On
        # chuck-owned arcade platforms game buttons must never fire frontend
        # functions; the admin cluster's keyboard keys (A1 sends F1 = menu
        # toggle, Escape = exit) remain the sanctioned operator path.
        # WHY(CHUCK-RA-3): the cabinet ships hand-tuned per-game remap files
        # (config/remaps/Flycast/*.rmp — including the DC.rmp axis-swap that
        # cures this encoder's inverted Y) but the effective config has
        # auto_remaps_enable=false, leaving them all inert. Re-enable for
        # chuck-owned arcade launches only; the global setting stays the
        # architect's call.
        lines = [
            f'input_player1_joypad_index = "{p1_index}"',
            f'input_player2_joypad_index = "{p2_index}"',
            'auto_remaps_enable = "true"',
        ]
        lines.extend(f'input_{key}_btn = "nul"' for key in HOTKEY_BTN_KEYS)
        return lines

    def _read_store(self) -> Dict[str, Any]:
        if not self.store_path.exists():
            return {"version": 1, "enabled": False, "lines": [], "platforms": []}
        try:
            payload = json.loads(self.store_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RetroArchArcadeLaneError(f"RetroArch-Arcade store is invalid: {exc}") from exc
        if not isinstance(payload, dict):
            raise RetroArchArcadeLaneError("RetroArch-Arcade store must contain a JSON object")
        return payload

    def status(self) -> Dict[str, Any]:
        store = self._read_store()
        try:
            analysis = self.analyze()
        except RetroArchArcadeLaneError as exc:
            analysis = {"blockers": [str(exc)], "p1_pad_index": None, "p2_pad_index": None}
        return {
            "enabled": bool(store.get("enabled")),
            "target_file": STORE_RELATIVE.as_posix(),
            "platforms": chuck_retroarch_platforms(),
            "applied_lines": list(store.get("lines") or []),
            "analysis": analysis,
            "ready": not analysis.get("blockers"),
        }

    def preview(self) -> Dict[str, Any]:
        analysis = self.analyze()
        store = self._read_store()
        plan: Optional[Dict[str, Any]] = None
        if not analysis["blockers"]:
            lines = self._render_lines(analysis["p1_pad_index"], analysis["p2_pad_index"])
            plan = {
                "p1_pad_index": analysis["p1_pad_index"],
                "p2_pad_index": analysis["p2_pad_index"],
                "lines": lines,
                "platforms": chuck_retroarch_platforms(),
            }
        fingerprint = _canonical_json({
            "controls": analysis.get("controls_sha256"),
            "plan": plan,
            "current": store.get("lines") or [],
        })
        preview_id = _sha(fingerprint.encode("utf-8"))
        return {
            "preview_id": preview_id,
            "blockers": analysis["blockers"],
            "plan": plan,
            "current_lines": list(store.get("lines") or []),
            "has_changes": plan is not None and list(store.get("lines") or []) != plan["lines"],
            "ready": not analysis["blockers"],
        }

    def apply(self, preview_id: str, *, updated_by: str) -> Dict[str, Any]:
        preview = self.preview()
        if preview_id != preview["preview_id"]:
            raise RetroArchArcadeLaneError(
                "RetroArch-Arcade preview is stale; preview again before applying"
            )
        if preview["blockers"]:
            raise RetroArchArcadeLaneError(
                "RetroArch-Arcade apply is blocked: " + "; ".join(preview["blockers"])
            )
        plan = preview["plan"] or {}
        document = {
            "version": 1,
            "enabled": True,
            "updated_at": _now_iso(),
            "updated_by": updated_by,
            "p1_pad_index": plan.get("p1_pad_index"),
            "p2_pad_index": plan.get("p2_pad_index"),
            "lines": plan.get("lines") or [],
            "platforms": plan.get("platforms") or [],
            "controls_sha256": _sha(self.controls_path.read_bytes()),
        }
        transaction = transactional_write_text(
            drive_root=self.drive_root,
            target_path=self.store_path,
            text=_canonical_json(document),
            audit_entry={
                "scope": "retroarch_arcade_lane",
                "action": "retroarch_arcade_apply",
                "updated_by": updated_by,
                "platforms": document["platforms"],
            },
        )
        return {"status": "applied", "document": document, **transaction}

    def revert(self, *, updated_by: str) -> Dict[str, Any]:
        store = self._read_store()
        if not store.get("enabled"):
            return {"status": "no_changes", "message": "RetroArch-Arcade lane is not applied"}
        document = {
            "version": 1,
            "enabled": False,
            "updated_at": _now_iso(),
            "updated_by": updated_by,
            "lines": [],
            "platforms": [],
        }
        transaction = transactional_write_text(
            drive_root=self.drive_root,
            target_path=self.store_path,
            text=_canonical_json(document),
            audit_entry={
                "scope": "retroarch_arcade_lane",
                "action": "retroarch_arcade_revert",
                "updated_by": updated_by,
            },
        )
        return {"status": "reverted", **transaction}


def applied_override_lines(drive_root: Optional[Path] = None) -> List[str]:
    """Rendered cfg lines for launch-override injection; empty unless applied.

    Called lazily by retroarch_adapter for chuck-owned platforms only. Any
    failure returns no lines — a launch must never break because the lane
    store is missing or unreadable.
    """
    try:
        store = RetroArchArcadeLane(drive_root)._read_store()
        if not store.get("enabled"):
            return []
        lines = store.get("lines")
        return [str(line) for line in lines if str(line).strip()] if isinstance(lines, list) else []
    except Exception:
        return []
