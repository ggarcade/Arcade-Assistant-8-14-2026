"""Controller Chuck appliance mapping renderer.

This module turns Chuck's cabinet mapping dictionary into emulator config
targets without using Wizard state or the generic cascade baseline. The base
truth is always ``config/mappings/controls.json``. Optional per-profile/game
overrides live under the active user's ``panels.controller_chuck`` tendency
namespace and are applied only to the effective mapping used for rendering.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import re
import secrets
import shutil
import tempfile
import time
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .backup import create_backup
from .controller_chuck_domains import forbidden_chuck_domain_message, get_chuck_domain
from .chuck_cabinet_snapshot import build_chuck_cabinet_snapshot
from .chuck_transaction import ChuckTransactionError, transactional_write_set
from .gamepad_preferences import sanitize_user_profile_id, tendency_profiles_root, tendency_path
from .mame_config_generator import MAMEConfigError, generate_mame_config, validate_mame_config
from .policies import is_allowed_file
from .runtime_state import load_runtime_state
from .tendency_service import DEFAULT_TENDENCY_SCHEMA, TendencyService
from . import audit_log

import logging
logger = logging.getLogger(__name__)
from .backup import restore_from_backup

CHUCK_PANEL = "controller_chuck"
# CHUCK-2/D7 (Greg 2026-06-11): Chuck owns the native cabinet lanes + arcade profiles. Extended for full emulators per integrate_claude_chuck_full_emulators.
# Demul and light-gun/Flycast work transferred out; do not rebuild CHUCK-1 R1/R2 here.
CHUCK_TARGETS = ("mame", "mame_gamepad", "model2", "supermodel")
# CHUCK-2/D7 (Greg 2026-06-11): 4-emulator default per Codex suggestion in plan (mame, mame_gamepad, model2, supermodel); arcade_profiles handled separately.
MANAGED_BEGIN = "; BEGIN CONTROLLER CHUCK GENERATED"
MANAGED_END = "; END CONTROLLER CHUCK GENERATED"
RUNTIME_STATE_FRESHNESS_SECONDS = 300
PREVIEW_TTL_SECONDS = 600
_PREVIEWS: Dict[str, Dict[str, Any]] = {}

EXTRA_INSTALL_HINTS: Dict[str, Tuple[Path, ...]] = {
    "mame": (Path("Emulators") / "MAME",),
    "mame_gamepad": (Path("Emulators") / "MAME Gamepad",),
    "model2": (Path("Emulators") / "Sega Model 2",),
    "supermodel": (Path("Emulators") / "Super Model",),
}

EXTRA_CONFIG_HINTS: Dict[str, Tuple[Path, ...]] = {
    "mame": (Path("Emulators") / "MAME" / "ctrlr" / "arcadeassistant_chuck.cfg",),
    "mame_gamepad": (
        Path("Emulators") / "MAME Gamepad" / "ctrlr" / "arcadeassistant_chuck.cfg",
    ),
    "model2": (
        Path("Emulators") / "Sega Model 2" / "EMULATOR.INI",
        Path("Emulators") / "Model2" / "EMULATOR.INI",
    ),
    "supermodel": (
        Path("Emulators") / "Super Model" / "Config" / "Supermodel.ini",
        Path("Emulators") / "Supermodel" / "Config" / "Supermodel.ini",
    ),
}


class ChuckApplianceError(Exception):
    """Raised for invalid appliance mapping requests."""


def _normalize_targets(targets: Optional[List[str]] = None) -> Tuple[str, ...]:
    """Return Chuck-owned lanes to render, preserving the canonical lane order."""
    if targets is None:
        return CHUCK_TARGETS
    requested = [str(target or "").strip().lower() for target in targets]
    requested = [target for target in requested if target]
    if not requested:
        raise ChuckApplianceError("At least one Chuck target is required.")
    unknown = sorted(set(requested) - set(CHUCK_TARGETS))
    if unknown:
        forbidden = [
            message
            for target in unknown
            for message in [forbidden_chuck_domain_message(target)]
            if message
        ]
        if forbidden:
            raise ChuckApplianceError(
                "Unsupported Chuck target(s): "
                f"{', '.join(unknown)}. {forbidden[0]} Route this request to Wiz."
            )
        raise ChuckApplianceError(
            f"Unsupported Chuck target(s): {', '.join(unknown)}. "
            f"Allowed targets: {', '.join(CHUCK_TARGETS)}."
        )
    # WHY(CHUCK-SAVE-01): target-scoped saves let the cabinet prove MAME first
    # without changing the stable all-lane Save All default.
    return tuple(target for target in CHUCK_TARGETS if target in set(requested))


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_relative(path: Optional[Path], drive_root: Path) -> Optional[str]:
    if path is None:
        return None
    try:
        return str(path.resolve().relative_to(drive_root.resolve()))
    except ValueError:
        return str(path)
    except OSError as exc:
        logger.warning("safe_relative_failed path=%s drive_root=%s err=%s", path, drive_root, exc)
        return str(path)


def _is_under_root(path: Path, drive_root: Path) -> bool:
    try:
        path.resolve().relative_to(drive_root.resolve())
        return True
    except ValueError:
        return False
    except OSError as exc:
        logger.warning("root_check_failed path=%s drive_root=%s err=%s", path, drive_root, exc)
        return False


def _read_json_if_exists(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else None


def _controls_path(drive_root: Path) -> Path:
    return drive_root / "config" / "mappings" / "controls.json"


def load_base_controls(drive_root: Path) -> Dict[str, Any]:
    path = _controls_path(drive_root)
    if not path.exists():
        raise ChuckApplianceError("controls.json is missing; run Controller Chuck mapping first.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ChuckApplianceError(f"controls.json could not be read: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("mappings"), dict):
        raise ChuckApplianceError("controls.json is invalid; expected a top-level mappings object.")
    return data


def _read_chuck_panel(drive_root: Path, user_profile_id: str) -> Dict[str, Any]:
    path = tendency_path(drive_root, user_profile_id)
    try:
        data = _read_json_if_exists(path)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        logger.warning("chuck_panel_read_failed path=%s err=%s", path, exc)
        raise ChuckApplianceError(f"Controller Chuck panel state could not be read: {exc}") from exc
    panels = data.get("panels") if isinstance(data, dict) else None
    panel = panels.get(CHUCK_PANEL) if isinstance(panels, dict) else None
    return panel if isinstance(panel, dict) else {}


def _save_chuck_panel(drive_root: Path, user_profile_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
    safe_user = sanitize_user_profile_id(user_profile_id)
    service = TendencyService(profiles_root=tendency_profiles_root(drive_root))
    data = service.load(safe_user)
    panels = data.setdefault("panels", {})
    panel = panels.setdefault(CHUCK_PANEL, {})
    panel.update(updates)
    service.save(safe_user, data)
    return panel


def _normalize_game_text(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(value or "").strip().lower()).strip("-")


def _game_key(game: Optional[Dict[str, Any]]) -> Optional[str]:
    if not isinstance(game, dict):
        return None
    game_id = str(game.get("game_id") or game.get("launchbox_game_id") or "").strip()
    if game_id:
        return f"id:{game_id}"
    title = _normalize_game_text(game.get("title") or game.get("game_title"))
    platform = _normalize_game_text(game.get("platform") or game.get("system_id"))
    if title:
        return f"title:{platform}:{title}"
    return None


def _runtime_state_is_fresh(state: Dict[str, Any]) -> bool:
    if not state or state.get("mode") != "in_game":
        return False
    raw = state.get("last_updated")
    if not raw:
        return False
    try:
        updated = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - updated).total_seconds() <= RUNTIME_STATE_FRESHNESS_SECONDS
    except (TypeError, ValueError) as exc:
        logger.warning("runtime_state_timestamp_invalid raw=%s err=%s", raw, exc)
        return False


def resolve_game_context(drive_root: Path, explicit_game: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if isinstance(explicit_game, dict) and _game_key(explicit_game):
        game = {
            "game_id": explicit_game.get("game_id") or explicit_game.get("launchbox_game_id"),
            "title": explicit_game.get("title") or explicit_game.get("game_title"),
            "platform": explicit_game.get("platform") or explicit_game.get("system_id"),
            "rom_name": explicit_game.get("rom_name") or explicit_game.get("game_rom"),
            "key": _game_key(explicit_game),
        }
        return {"source": "explicit", "fresh": True, "game": game, "warning": None}

    state = load_runtime_state(drive_root)
    fresh = _runtime_state_is_fresh(state)
    game = {
        "game_id": state.get("launchbox_game_id") or state.get("game_id"),
        "title": state.get("game_title") or state.get("title"),
        "platform": state.get("platform") or state.get("system_id"),
        "rom_name": state.get("game_rom") or state.get("rom_name") or state.get("rom"),
    }
    key = _game_key(game)
    if fresh and key:
        game["key"] = key
        return {"source": "runtime_state", "fresh": True, "game": game, "warning": None}
    return {
        "source": "none",
        "fresh": False,
        "game": None,
        "warning": "No fresh current game context; choose a game before saving a game-specific Chuck override.",
    }


def _normalize_control_key(value: Any) -> str:
    key = str(value or "").strip().lower()
    if not re.fullmatch(r"p[1-4]\.(?:coin|start|up|down|left|right|button[1-8])", key):
        raise ChuckApplianceError(f"Unsupported Chuck control key: {value}")
    return key


def normalize_remaps(payload: Any) -> List[Dict[str, str]]:
    raw = payload or []
    if isinstance(raw, dict):
        if isinstance(raw.get("swap"), list) and len(raw["swap"]) == 2:
            a = _normalize_control_key(raw["swap"][0])
            b = _normalize_control_key(raw["swap"][1])
            return [{"target": a, "source": b}, {"target": b, "source": a}]
        if isinstance(raw.get("swaps"), list):
            remaps: List[Dict[str, str]] = []
            for pair in raw["swaps"]:
                if isinstance(pair, list) and len(pair) == 2:
                    a = _normalize_control_key(pair[0])
                    b = _normalize_control_key(pair[1])
                    remaps.extend([{"target": a, "source": b}, {"target": b, "source": a}])
            if remaps:
                return remaps
        return [
            {"target": _normalize_control_key(target), "source": _normalize_control_key(source)}
            for target, source in raw.items()
        ]

    remaps = []
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            target = item.get("target") or item.get("to") or item.get("control")
            source = item.get("source") or item.get("from") or item.get("use")
            remaps.append({
                "target": _normalize_control_key(target),
                "source": _normalize_control_key(source),
            })
    if not remaps:
        raise ChuckApplianceError("At least one logical remap is required.")
    return remaps


def _override_id(user_profile_id: str, game: Dict[str, Any], remaps: List[Dict[str, str]]) -> str:
    basis = json.dumps(
        {"profile": user_profile_id, "game": game.get("key"), "remaps": remaps},
        sort_keys=True,
    )
    return "chuckovr_" + hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


def _normalize_override(raw: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    game = raw.get("game") if isinstance(raw.get("game"), dict) else {}
    remaps = raw.get("remaps")
    if not isinstance(remaps, list) or not _game_key(game):
        return None
    try:
        normalized_remaps = normalize_remaps(remaps)
    except ChuckApplianceError:
        return None
    return {
        "override_id": str(raw.get("override_id") or "").strip(),
        "profile_id": sanitize_user_profile_id(raw.get("profile_id")),
        "game": {**game, "key": _game_key(game)},
        "remaps": normalized_remaps,
        "enabled": raw.get("enabled") is not False,
        "source": str(raw.get("source") or "saved").strip(),
        "reason": str(raw.get("reason") or "").strip(),
        "created_at": raw.get("created_at"),
        "updated_at": raw.get("updated_at"),
        "last_apply_summary": raw.get("last_apply_summary") if isinstance(raw.get("last_apply_summary"), dict) else None,
    }


def _saved_overrides(drive_root: Path, user_profile_id: str) -> List[Dict[str, Any]]:
    panel = _read_chuck_panel(drive_root, user_profile_id)
    overrides = panel.get("overrides")
    if not isinstance(overrides, list):
        return []
    normalized = []
    for raw in overrides:
        item = _normalize_override(raw)
        if item:
            normalized.append(item)
    return normalized


def _matching_override(drive_root: Path, user_profile_id: str, game: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    key = _game_key(game)
    if not key:
        return None
    for item in _saved_overrides(drive_root, user_profile_id):
        if item.get("enabled") and item.get("game", {}).get("key") == key:
            return item
    return None


def apply_override_to_controls(base_controls: Dict[str, Any], override: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    effective = deepcopy(base_controls)
    if not override:
        return effective
    mappings = effective.setdefault("mappings", {})
    base_mappings = base_controls.get("mappings") or {}
    for remap in override.get("remaps") or []:
        target = remap["target"]
        source = remap["source"]
        if source not in base_mappings or target not in base_mappings:
            raise ChuckApplianceError(f"Override references missing controls: {target} <- {source}")
        replacement = deepcopy(base_mappings[source])
        replacement["label"] = base_mappings[target].get("label") or target.replace(".", " ").title()
        replacement["logical_override_source"] = source
        replacement["logical_override_id"] = override.get("override_id")
        mappings[target] = replacement
    effective["chuck_effective_mapping"] = {
        "source": "profile_game_override",
        "override_id": override.get("override_id"),
        "game": override.get("game"),
        "applied_at": _now_iso(),
    }
    return effective


def _player_num(control_key: str) -> int:
    try:
        return int(control_key[1])
    except (IndexError, ValueError) as exc:
        logger.warning("player_number_parse_failed control_key=%s err=%s", control_key, exc)
        return 1


def _joy_binding(control_key: str, control_data: Dict[str, Any]) -> str:
    raw = control_data.get("raw_input") if isinstance(control_data.get("raw_input"), dict) else {}
    keycode = str(control_data.get("keycode") or raw.get("keycode") or raw.get("code") or "").strip().upper()
    if not keycode:
        raise ChuckApplianceError(f"No physical input was captured for {control_key}.")
    js_match = re.search(r"_JS(\d+)$", keycode)
    player = int(js_match.group(1)) + 1 if js_match else _player_num(control_key)

    if keycode.startswith("BTN_"):
        parts = keycode.split("_")
        try:
            return f"JOY{player}_BUTTON{int(parts[1]) + 1}"
        except (IndexError, ValueError) as exc:
            raise ChuckApplianceError(f"Invalid captured button '{keycode}' for {control_key}.") from exc
    xinput_button = re.match(r"^XINPUT_\d+_(A|B|X|Y|LEFT_SHOULDER|RIGHT_SHOULDER|LEFT_THUMB|RIGHT_THUMB)$", keycode)
    if xinput_button:
        button_number = {
            "A": 1, "B": 2, "X": 3, "Y": 4,
            "LEFT_SHOULDER": 5, "RIGHT_SHOULDER": 6,
            "LEFT_THUMB": 7, "RIGHT_THUMB": 8,
        }[xinput_button.group(1)]
        return f"JOY{player}_BUTTON{button_number}"
    if re.match(r"^XINPUT_\d+_(LEFT_TRIGGER|LT)$", keycode):
        return f"JOY{player}_ZAXIS_POS"
    if re.match(r"^XINPUT_\d+_(RIGHT_TRIGGER|RT)$", keycode):
        return f"JOY{player}_RZAXIS_POS"
    xinput_stick = re.match(r"^XINPUT_\d+_(LEFT|RIGHT)_STICK_(UP|DOWN|LEFT|RIGHT)$", keycode)
    if xinput_stick:
        stick_prefix = "" if xinput_stick.group(1) == "LEFT" else "R"
        axis, sign = {
            "UP": ("YAXIS", "NEG"),
            "DOWN": ("YAXIS", "POS"),
            "LEFT": ("XAXIS", "NEG"),
            "RIGHT": ("XAXIS", "POS"),
        }[xinput_stick.group(2)]
        return f"JOY{player}_{stick_prefix}{axis}_{sign}"
    winmm_match = re.match(r"^WINMM_(\d+)_", keycode)
    if winmm_match:
        winmm_player = int(winmm_match.group(1)) + 1
        winmm_button = re.match(r"^WINMM_\d+_BTN_(\d+)$", keycode)
        if winmm_button:
            return f"JOY{winmm_player}_BUTTON{int(winmm_button.group(1)) + 1}"
        # The 360-family WinMM driver folds both triggers into one shared Z
        # axis: LT pulls Z positive, RT negative — same physical buttons the
        # XINPUT_* trigger branches above map (mame_config_generator's WinMM
        # table, golden-cabinet teach 2026-07-22).
        if keycode.endswith("_Z_POSITIVE"):
            return f"JOY{winmm_player}_ZAXIS_POS"
        if keycode.endswith("_Z_NEGATIVE"):
            return f"JOY{winmm_player}_RZAXIS_POS"
        winmm_axis = re.match(r"^WINMM_\d+_(X|Y)_(POSITIVE|NEGATIVE)$", keycode)
        if winmm_axis:
            axis = "XAXIS" if winmm_axis.group(1) == "X" else "YAXIS"
            sign = "POS" if winmm_axis.group(2) == "POSITIVE" else "NEG"
            return f"JOY{winmm_player}_{axis}_{sign}"
    if "DPAD_UP" in keycode:
        return f"JOY{player}_POV1_UP"
    if "DPAD_DOWN" in keycode:
        return f"JOY{player}_POV1_DOWN"
    if "DPAD_LEFT" in keycode:
        return f"JOY{player}_POV1_LEFT"
    if "DPAD_RIGHT" in keycode:
        return f"JOY{player}_POV1_RIGHT"

    raise ChuckApplianceError(
        f"Unsupported captured input '{keycode}' for {control_key}; rerun Chuck's guided setup."
    )


def _quoted_joy(control_key: str, control_data: Dict[str, Any]) -> str:
    return f"\"{_joy_binding(control_key, control_data)}\""


def _generic_key(control_key: str) -> str:
    player = control_key[:2].upper()
    suffix = control_key.split(".", 1)[1].upper()
    return f"{player}_{suffix}"


def _model2_patch(mappings: Dict[str, Any]) -> Dict[str, str]:
    patch = {"XInput": "1"}
    for control_key, data in mappings.items():
        if not isinstance(data, dict):
            continue
        player = _player_num(control_key)
        suffix = control_key.split(".", 1)[1]
        if suffix in {"coin", "start", "up", "down", "left", "right"} or suffix.startswith("button"):
            native = f"InputP{player}{suffix.title()}"
            patch[native] = _quoted_joy(control_key, data)
    return patch


def _supermodel_patch(mappings: Dict[str, Any]) -> Dict[str, str]:
    # Supermodel exposes one input vocabulary shared across game families.
    # Map the same proven physical buttons to each digital action alias while
    # leaving wheels, guns, twin sticks, and other specialty inputs untouched.
    key_map = {
        "p1.start": ("InputStart1",),
        "p2.start": ("InputStart2",),
        "p1.coin": ("InputCoin1",),
        "p2.coin": ("InputCoin2",),
        "p1.up": ("InputJoyUp",),
        "p1.down": ("InputJoyDown",),
        "p1.left": ("InputJoyLeft",),
        "p1.right": ("InputJoyRight",),
        "p2.up": ("InputJoyUp2",),
        "p2.down": ("InputJoyDown2",),
        "p2.left": ("InputJoyLeft2",),
        "p2.right": ("InputJoyRight2",),
        "p1.button1": ("InputGuard", "InputShift", "InputShortPass"),
        "p1.button2": ("InputPunch", "InputBeat", "InputLongPass"),
        "p1.button3": ("InputKick", "InputCharge", "InputShoot"),
        "p1.button4": ("InputEscape", "InputJump"),
        "p2.button1": ("InputGuard2", "InputShortPass2"),
        "p2.button2": ("InputPunch2", "InputLongPass2"),
        "p2.button3": ("InputKick2", "InputShoot2"),
        "p2.button4": ("InputEscape2",),
    }
    patch = {}
    for control_key, native_keys in key_map.items():
        data = mappings.get(control_key)
        if isinstance(data, dict):
            for native_key in native_keys:
                patch[native_key] = _quoted_joy(control_key, data)
    return patch


def _generic_patch(mappings: Dict[str, Any]) -> Dict[str, str]:
    patch = {}
    for control_key, data in mappings.items():
        if isinstance(data, dict):
            patch[_generic_key(control_key)] = _quoted_joy(control_key, data)
    return patch


def _render_text_config(emulator: str, effective_controls: Dict[str, Any]) -> str:
    mappings = effective_controls.get("mappings") or {}
    if emulator == "model2":
        patch = _model2_patch(mappings)
    elif emulator == "supermodel":
        patch = _supermodel_patch(mappings)
    else:
        patch = _generic_patch(mappings)
    lines = [
        MANAGED_BEGIN,
        "source = config/mappings/controls.json",
        "generated_by = controller_chuck",
    ]
    for key in sorted(patch):
        lines.append(f"{key} = {patch[key]}")
    lines.append(MANAGED_END)
    return "\n".join(lines) + "\n"


def _replace_managed_block(original: str, block: str) -> str:
    pattern = re.compile(
        rf"\n?{re.escape(MANAGED_BEGIN)}.*?{re.escape(MANAGED_END)}\n?",
        re.DOTALL,
    )
    stripped = pattern.sub("\n", original or "").rstrip()
    return f"{stripped}\n\n{block}" if stripped else block


def _captured_index(control_data: Dict[str, Any]) -> Optional[int]:
    raw = control_data.get("raw_input") if isinstance(control_data.get("raw_input"), dict) else {}
    identity = control_data.get("device_identity") if isinstance(control_data.get("device_identity"), dict) else {}
    for source in (control_data, raw, identity):
        for key in ("xinput_index", "joystick_index", "winmm_device_index", "index"):
            if source.get(key) is not None:
                try:
                    return int(source[key])
                except (TypeError, ValueError):
                    pass
    code = str(control_data.get("keycode") or raw.get("keycode") or raw.get("code") or "").upper()
    match = re.search(r"^(?:XINPUT|WINMM)_(\d+)_|_JS(\d+)$", code)
    if not match:
        return None
    return int(match.group(1) if match.group(1) is not None else match.group(2))


def _mame_device_bindings(mappings: Dict[str, Any]) -> List[Dict[str, str]]:
    bindings: List[Dict[str, str]] = []
    for player in range(1, 5):
        indices = {
            index
            for key, data in mappings.items()
            if key.startswith(f"p{player}.") and isinstance(data, dict)
            for index in [_captured_index(data)]
            if index is not None
        }
        if not indices:
            continue
        if len(indices) != 1:
            raise ChuckApplianceError(
                f"Player {player} controls span multiple Windows controller slots: {sorted(indices)}. "
                "Rerun Chuck's guided setup."
            )
        source_index = next(iter(indices))
        bindings.append({
            "device": f"XInput Player {source_index + 1}",
            "controller": f"JOYCODE_{player}",
        })
    return bindings


def _render_for_emulator(emulator: str, effective_controls: Dict[str, Any], current_text: str = "") -> str:
    if emulator in {"mame", "mame_gamepad"}:
        xml = generate_mame_config(
            effective_controls,
            strict_captures=True,
            device_bindings=_mame_device_bindings(effective_controls.get("mappings") or {}),
        )
        errors = validate_mame_config(xml)
        if errors:
            raise MAMEConfigError("; ".join(errors[:3]))
        return xml + "\n"
    return _replace_managed_block(current_text, _render_text_config(emulator, effective_controls))


def _mame_install_path(drive_root: Path, emulator: str) -> Path:
    folder = "MAME" if emulator == "mame" else "MAME Gamepad"
    path = drive_root / "Emulators" / folder
    if not path.exists():
        raise ChuckApplianceError(f"{folder} is not installed on this drive.")
    return path


def _render_mame_ini(current: str) -> str:
    # Separators must be HORIZONTAL whitespace only: `\s+` crossed the newline
    # on a value-less `ctrlr` line and read the next option's name ("mouse",
    # the mouse-input toggle) as an operator-owned profile, falsely refusing
    # an empty slot (golden cabinet, 2026-07-22).
    # Windows inis end lines with \r\n; the trailing \r must be tolerated
    # explicitly or a CRLF blank `ctrlr` line silently fails the in-place
    # claim and gets a duplicate line appended (live-cabinet finding #4).
    assigned = re.compile(r"^(\s*ctrlr[ \t]+)(\S+)([ \t]*\r?)$", re.IGNORECASE | re.MULTILINE)
    match = assigned.search(current)
    if match and match.group(2).strip().lower() not in {"none", "arcadeassistant_chuck"}:
        raise ChuckApplianceError(
            f"MAME already uses operator-owned ctrlr profile '{match.group(2)}'; Chuck will not replace it."
        )
    if match:
        return assigned.sub(r"\1arcadeassistant_chuck\3", current, count=1)
    blank = re.compile(r"^([ \t]*ctrlr)[ \t]*(\r?)$", re.IGNORECASE | re.MULTILINE)
    if blank.search(current):
        return blank.sub(r"\1 arcadeassistant_chuck\2", current, count=1)
    separator = "" if not current or current.endswith(("\n", "\r")) else "\n"
    return f"{current}{separator}ctrlr arcadeassistant_chuck\n"


def _lane_writes(
    drive_root: Path,
    emulator: str,
    effective_controls: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    if emulator == "model2":
        cfg_dir = drive_root / "Emulators" / "Sega Model 2" / "CFG"
        fixture_count = len(list(cfg_dir.glob("*.input"))) if cfg_dir.exists() else 0
        raise ChuckApplianceError(
            "Model 2 uses native binary CFG/*.input files. Chuck will not write invented EMULATOR.INI keys; "
            f"{fixture_count} native fixture(s) are present, but the binary control schema still needs hardware proof."
        )

    if emulator in {"mame", "mame_gamepad"}:
        install = _mame_install_path(drive_root, emulator)
        ctrlr_path = install / "ctrlr" / "arcadeassistant_chuck.cfg"
        ini_path = install / "mame.ini"
        ctrlr_before = ctrlr_path.read_bytes() if ctrlr_path.exists() else None
        ini_before = ini_path.read_bytes() if ini_path.exists() else None
        xml = _render_for_emulator(emulator, effective_controls)
        ini_text = _render_mame_ini(ini_before.decode("utf-8", errors="replace") if ini_before is not None else "")
        return [
            {"target_path": ctrlr_path, "expected_before": ctrlr_before, "payload": (xml + ("" if xml.endswith("\n") else "\n")).encode("utf-8")},
            {"target_path": ini_path, "expected_before": ini_before, "payload": ini_text.encode("utf-8")},
        ], {
            "controller_profile": _safe_relative(ctrlr_path, drive_root),
            "activation_file": _safe_relative(ini_path, drive_root),
            "mapdevice": _mame_device_bindings(effective_controls.get("mappings") or {}),
        }

    target_path, status, reason = _resolve_target_path(drive_root, emulator)
    if status not in {"ready", "missing"} or target_path is None:
        raise ChuckApplianceError(reason or f"No {emulator} config path could be resolved.")
    before = target_path.read_bytes() if target_path.exists() else None
    current = before.decode("utf-8", errors="replace") if before is not None else ""
    proposed = _render_for_emulator(emulator, effective_controls, current)
    specialty_keys = len([
        line for line in current.splitlines()
        if line.lstrip().startswith("Input") and not line.startswith(tuple(_supermodel_patch({}).keys()))
    ]) if emulator == "supermodel" else 0
    return [
        {"target_path": target_path, "expected_before": before, "payload": proposed.encode("utf-8")},
    ], {"specialty_inputs_preserved": specialty_keys}


def _candidate_config_hints(emulator: str) -> List[Path]:
    hints: List[Path] = list(EXTRA_CONFIG_HINTS.get(emulator, ()))
    domain = get_chuck_domain(emulator)
    if domain:
        hints.extend(Path(hint) for hint in domain.controller_config.config_path_hints)
        hints.extend(Path(hint) for hint in domain.config_path_hints)
    deduped = []
    seen = set()
    for hint in hints:
        key = hint.as_posix().lower()
        if key not in seen:
            seen.add(key)
            deduped.append(hint)
    return deduped


def _install_present(drive_root: Path, emulator: str) -> bool:
    hints: List[Path] = list(EXTRA_INSTALL_HINTS.get(emulator, ()))
    domain = get_chuck_domain(emulator)
    if domain:
        hints.extend(Path(hint) for hint in domain.install_path_hints)
    return any((drive_root / hint).exists() for hint in hints)


def _resolve_target_path(drive_root: Path, emulator: str) -> Tuple[Optional[Path], str, str]:
    hints = _candidate_config_hints(emulator)
    for hint in hints:
        candidate = drive_root / hint
        if candidate.exists() and candidate.is_file():
            return candidate, "ready", ""
    if not _install_present(drive_root, emulator):
        return None, "not_installed", "Emulator folder was not found on this drive."
    if hints:
        candidate = drive_root / hints[0]
        if candidate.parent.exists():
            return candidate, "missing", "Config file is missing; Chuck can create it after preview."
    return None, "missing", "No config path could be resolved."


def _diff_text(current: str, proposed: str, label: str) -> str:
    return "".join(
        difflib.unified_diff(
            current.splitlines(keepends=True),
            proposed.splitlines(keepends=True),
            fromfile=f"current/{label}",
            tofile=f"proposed/{label}",
        )
    )


def _preview_id(payload: Dict[str, Any]) -> str:
    safe_payload = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(safe_payload.encode("utf-8")).hexdigest()[:24]


def _effective_mapping(
    drive_root: Path,
    user_profile_id: str,
    game: Optional[Dict[str, Any]],
    transient_override: Optional[Dict[str, Any]] = None,
    *,
    ignore_saved_override: bool = False,
) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]], str]:
    base = load_base_controls(drive_root)
    override = transient_override or (
        None if ignore_saved_override else _matching_override(drive_root, user_profile_id, game)
    )
    effective = apply_override_to_controls(base, override)
    # Guard: load arcade_encoders_misc before any generator call for arcade games + Assistant override
    is_arcade = game and 'arcade' in str(game.get('title', '')).lower()
    if is_arcade:
        misc_path = drive_root / 'backend' / 'profiles' / 'controller_chuck' / 'arcade_encoders_misc.json'
        if misc_path.exists():
            try:
                misc = json.loads(misc_path.read_text(encoding='utf-8'))
                effective = {**effective, **misc} if isinstance(misc, dict) else effective
            except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                logger.warning("arcade_encoders_misc_load_failed path=%s err=%s", misc_path, exc)  # logged failure, no silent pass
    source = "profile_game_override" if override else "controls_json"
    return effective, override, source


def preview_configure_all(
    drive_root: Path,
    *,
    user_profile_id: Optional[str] = None,
    game: Optional[Dict[str, Any]] = None,
    transient_override: Optional[Dict[str, Any]] = None,
    targets: Optional[List[str]] = None,
    ignore_saved_override: bool = False,
) -> Dict[str, Any]:
    safe_user = sanitize_user_profile_id(user_profile_id)
    game_context = resolve_game_context(drive_root, game)
    effective_game = game_context.get("game")
    selected_targets = _normalize_targets(targets)
    snapshot = build_chuck_cabinet_snapshot(drive_root)
    if not snapshot.get("ready"):
        details = "; ".join(str(item.get("detail") or item.get("code")) for item in snapshot.get("blockers") or [])
        raise ChuckApplianceError(
            "Chuck's cabinet snapshot is not ready for native writes. " + (details or "Rerun guided setup.")
        )
    effective, override, mapping_source = _effective_mapping(
        drive_root,
        safe_user,
        effective_game,
        transient_override=transient_override,
        ignore_saved_override=ignore_saved_override,
    )

    lanes: List[Dict[str, Any]] = []
    transaction_writes: List[Dict[str, Any]] = []
    ready = changed = missing = not_installed = failed = blocked = 0
    deferred_blocked = 0
    for emulator in selected_targets:
        domain = get_chuck_domain(emulator)
        lane: Dict[str, Any] = {
            "emulator": emulator,
            "display_name": domain.display_name if domain else emulator,
            "status": "ready",
            "path": None,
            "paths": [],
            "reason": "",
            "changed": False,
            "diff": "",
        }
        try:
            writes, evidence = _lane_writes(drive_root, emulator, effective)
            lane["evidence"] = evidence
            lane["paths"] = [_safe_relative(Path(item["target_path"]), drive_root) for item in writes]
            lane["path"] = lane["paths"][0] if lane["paths"] else None
            diffs = []
            hashes = []
            lane_changed = False
            for item in writes:
                before = item["expected_before"] or b""
                payload = item["payload"]
                file_changed = item["expected_before"] is None or before != payload
                lane_changed = lane_changed or file_changed
                hashes.append(hashlib.sha256(payload).hexdigest())
                diffs.append(_diff_text(
                    before.decode("utf-8", errors="replace"),
                    payload.decode("utf-8", errors="replace"),
                    _safe_relative(Path(item["target_path"]), drive_root) or emulator,
                ))
                if file_changed:
                    transaction_writes.append({**item, "emulator": emulator})
            lane["changed"] = lane_changed
            lane["proposed_hashes"] = hashes
            lane["diff"] = "".join(diffs)
            ready += 1
            if lane_changed:
                changed += 1
        except ChuckApplianceError as exc:
            reason = str(exc)
            lane["reason"] = reason
            if emulator == "model2":
                # Deferred-by-design lane (native binary schema unproven).
                # Stays visibly blocked but must not veto applying the other
                # writable lanes.
                lane["status"] = "blocked"
                lane["deferred"] = True
                deferred_blocked += 1
            elif "operator-owned" in reason:
                lane["status"] = "blocked"
                blocked += 1
            elif "not installed" in reason:
                lane["status"] = "not_installed"
                not_installed += 1
            else:
                lane["status"] = "failed"
                failed += 1
        except (MAMEConfigError, OSError, UnicodeDecodeError, ValueError, KeyError, TypeError) as exc:
            logger.warning("configure_all_preview_render_failed emulator=%s err=%s", emulator, exc)
            lane["status"] = "failed"
            lane["reason"] = f"Render failed: {exc}"
            failed += 1
        lanes.append(lane)

    now = time.monotonic()
    for stale_id in [key for key, value in _PREVIEWS.items() if value["expires_at"] <= now]:
        _PREVIEWS.pop(stale_id, None)
    preview_id = "chuckcfg_" + secrets.token_urlsafe(18)
    public = {
        "status": "preview_ready",
        "preview_id": preview_id,
        "expires_in_seconds": PREVIEW_TTL_SECONDS,
        "user_profile_id": safe_user,
        "game": effective_game,
        "game_context": game_context,
        "mapping_source": mapping_source,
        "target_ids": list(selected_targets),
        "override": override,
        "source_mapping": "config/mappings/controls.json",
        "lanes": lanes,
        "can_apply": failed == 0 and blocked == 0 and missing == 0,
        "cabinet_snapshot": snapshot,
        "summary": {
            "targets": len(selected_targets),
            "ready": ready,
            "changed": changed,
            "missing": missing,
            "not_installed": not_installed,
            "failed": failed,
            "blocked": blocked,
            "deferred_blocked": deferred_blocked,
        },
    }
    _PREVIEWS[preview_id] = {
        "expires_at": now + PREVIEW_TTL_SECONDS,
        "drive_root": str(Path(drive_root).resolve()),
        "user_profile_id": safe_user,
        "game_key": _game_key(effective_game),
        "targets": list(selected_targets),
        "mapping_sha256": snapshot.get("mapping", {}).get("sha256"),
        "board_fingerprint": snapshot.get("board", {}).get("fingerprint"),
        "writes": transaction_writes,
        "public": deepcopy(public),
    }
    return public


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_fd, tmp_path = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp", prefix=f"{path.stem}_")
    try:
        import os as _os

        with _os.fdopen(tmp_fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        Path(tmp_path).replace(path)
    except OSError as exc:
        try:
            Path(tmp_path).unlink(missing_ok=True)
        except OSError as inner:
            logger.warning("atomic_write_cleanup_failed path=%s err=%s", tmp_path, inner)
        logger.error("atomic_write_failed path=%s err=%s", path, exc)
        raise


def _rollback_configure_all_results(
    drive_root: Path,
    results: List[Dict[str, Any]],
    *,
    reason: str,
) -> Dict[str, int]:
    rolled_back = 0
    rollback_failed = 0
    for result in results:
        if result.get("rollback_status") == "restored":
            continue
        if result.get("status") not in {"applied", "failed"}:
            continue
        backup_rel = result.get("backup_path")
        if not backup_rel:
            continue
        backup_path = Path(backup_rel)
        if not backup_path.is_absolute():
            backup_path = drive_root / backup_path
        target_path, _, _ = _resolve_target_path(drive_root, result["emulator"])
        if target_path is None or not backup_path.exists():
            result["rollback_status"] = "failed"
            result["rollback_error"] = "Rollback target or backup path is missing."
            rollback_failed += 1
            logger.error(
                "configure_all_rollback_missing_path emulator=%s backup=%s target=%s",
                result.get("emulator"),
                backup_rel,
                target_path,
            )
            continue
        try:
            restore_from_backup(backup_path, target_path)
            logger.info("rolled_back_emulator=%s backup=%s", result["emulator"], backup_rel)
            result["rollback_status"] = "restored"
            result["rollback_reason"] = reason
            if result.get("status") == "applied":
                result["status"] = "rolled_back"
                result["reason"] = reason
            rolled_back += 1
        except (OSError, shutil.Error) as exc:
            result["rollback_status"] = "failed"
            result["rollback_error"] = str(exc)
            rollback_failed += 1
            logger.error("rollback_failed emulator=%s backup=%s err=%s", result.get("emulator"), backup_rel, exc)
            continue
    return {
        "rolled_back": rolled_back,
        "rollback_failed": rollback_failed,
        "rollback_complete": rollback_failed == 0,
    }


def apply_configure_all(
    drive_root: Path,
    *,
    manifest: Dict[str, Any],
    user_profile_id: Optional[str] = None,
    game: Optional[Dict[str, Any]] = None,
    preview_id: Optional[str] = None,
    transient_override: Optional[Dict[str, Any]] = None,
    targets: Optional[List[str]] = None,
) -> Dict[str, Any]:
    if not preview_id:
        raise ChuckApplianceError("Preview confirmation is required before applying Chuck target configs.")
    record = _PREVIEWS.get(preview_id)
    if not record:
        raise ChuckApplianceError("Chuck preview is missing, expired, or already consumed. Preview again.")
    if record["expires_at"] <= time.monotonic():
        _PREVIEWS.pop(preview_id, None)
        raise ChuckApplianceError("Chuck preview expired. Preview again before applying.")
    safe_user = sanitize_user_profile_id(user_profile_id)
    selected_targets = list(_normalize_targets(targets))
    game_context = resolve_game_context(drive_root, game)
    if (
        record["drive_root"] != str(Path(drive_root).resolve())
        or record["user_profile_id"] != safe_user
        or record["targets"] != selected_targets
        or record["game_key"] != _game_key(game_context.get("game"))
    ):
        raise ChuckApplianceError("Chuck preview confirmation does not match this profile, game, or target set.")
    preview = record["public"]
    if not preview.get("can_apply"):
        raise ChuckApplianceError("Chuck preview contains a blocked or failed native lane and cannot be applied.")
    snapshot = build_chuck_cabinet_snapshot(drive_root)
    if not snapshot.get("ready"):
        raise ChuckApplianceError("Chuck's cabinet snapshot changed or is no longer ready. Preview again.")
    if (
        snapshot.get("mapping", {}).get("sha256") != record["mapping_sha256"]
        or snapshot.get("board", {}).get("fingerprint") != record["board_fingerprint"]
    ):
        raise ChuckApplianceError("Chuck's hardware or mapping changed after preview. Preview again.")

    sanctioned_paths = manifest.get("sanctioned_paths", []) if isinstance(manifest, dict) else []
    for item in record["writes"]:
        target_path = Path(item["target_path"])
        if not _is_under_root(target_path, drive_root) or not is_allowed_file(target_path, drive_root, sanctioned_paths):
            raise ChuckApplianceError("Target path is outside sanctioned Chuck write areas.")

    _PREVIEWS.pop(preview_id, None)
    changed_lanes = {item["emulator"] for item in record["writes"]}
    results = [
        {
            **{key: lane.get(key) for key in ("emulator", "display_name", "path", "paths", "changed")},
            "status": "applied" if lane["emulator"] in changed_lanes else "no_changes",
            "validation": {"readback": "ok"} if lane["emulator"] in changed_lanes else None,
        }
        for lane in preview["lanes"]
    ]
    if record["writes"]:
        try:
            transaction = transactional_write_set(
                drive_root=drive_root,
                writes=record["writes"],
                audit_entry={
                    "scope": "controller_chuck",
                    "action": "configure_all_apply",
                    "user_profile_id": safe_user,
                    "game": preview.get("game"),
                    "mapping_source": preview.get("mapping_source"),
                    "target_ids": selected_targets,
                    "preview_id": preview_id,
                },
            )
        except ChuckTransactionError as exc:
            raise ChuckApplianceError(str(exc)) from exc
    else:
        transaction = {"targets": [], "backups": {}, "readback_verified": True, "audit_log_written": False}
    summary = {
        "applied": len(changed_lanes),
        "skipped": len(results) - len(changed_lanes),
        "failed": 0,
        "targets": len(results),
        "files_written": len(record["writes"]),
        "rolled_back": 0,
        "rollback_failed": 0,
    }
    return {
        "status": "applied" if changed_lanes else "no_changes",
        "preview_id": preview["preview_id"],
        "user_profile_id": preview["user_profile_id"],
        "game": preview.get("game"),
        "mapping_source": preview.get("mapping_source"),
        "target_ids": preview.get("target_ids"),
        "summary": summary,
        "audit_log_written": transaction["audit_log_written"],
        "transaction": transaction,
        "lanes": results,
    }


def preview_override(
    drive_root: Path,
    *,
    user_profile_id: Optional[str],
    game: Optional[Dict[str, Any]],
    remaps: Any,
    reason: Optional[str] = None,
    source: str = "ai",
) -> Dict[str, Any]:
    safe_user = sanitize_user_profile_id(user_profile_id)
    game_context = resolve_game_context(drive_root, game)
    resolved_game = game_context.get("game")
    if not resolved_game:
        return {"status": "needs_game", "user_profile_id": safe_user, "game_context": game_context}
    normalized_remaps = normalize_remaps(remaps)
    override = {
        "override_id": _override_id(safe_user, resolved_game, normalized_remaps),
        "profile_id": safe_user,
        "game": resolved_game,
        "remaps": normalized_remaps,
        "enabled": True,
        "source": source or "ai",
        "reason": reason or "",
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
    }
    configure_preview = preview_configure_all(
        drive_root,
        user_profile_id=safe_user,
        game=resolved_game,
        transient_override=override,
        targets=["mame", "mame_gamepad", "supermodel"],
    )
    return {
        "status": "preview_ready",
        "preview_id": configure_preview["preview_id"],
        "user_profile_id": safe_user,
        "game": resolved_game,
        "override": override,
        "configure_preview": configure_preview,
        "deferred_targets": ["model2"],
    }


def apply_override(
    drive_root: Path,
    *,
    manifest: Dict[str, Any],
    user_profile_id: Optional[str],
    game: Optional[Dict[str, Any]],
    remaps: Any,
    preview_id: Optional[str],
    reason: Optional[str] = None,
    source: str = "ai",
) -> Dict[str, Any]:
    if not preview_id or preview_id not in _PREVIEWS:
        raise ChuckApplianceError("Override preview confirmation is required before applying.")
    record = _PREVIEWS[preview_id]
    configure_preview = record["public"]
    override = configure_preview.get("override")
    safe_user = sanitize_user_profile_id(user_profile_id)
    if not isinstance(override, dict) or override.get("profile_id") != safe_user:
        raise ChuckApplianceError("Override preview does not match this user profile.")
    if _game_key(override.get("game")) != _game_key(game):
        raise ChuckApplianceError("Override preview does not match this game.")
    if normalize_remaps(remaps) != override.get("remaps"):
        raise ChuckApplianceError("Override preview does not match these remaps.")

    existing = [
        item for item in _saved_overrides(drive_root, safe_user)
        if item.get("override_id") != override["override_id"]
        and item.get("game", {}).get("key") != override["game"].get("key")
    ]
    existing.append(override)
    state_path = tendency_path(drive_root, safe_user)
    state_before = state_path.read_bytes() if state_path.exists() else None
    if state_before is not None:
        try:
            state = json.loads(state_before.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ChuckApplianceError(f"Controller Chuck profile state is unreadable: {exc}") from exc
    else:
        state = deepcopy(DEFAULT_TENDENCY_SCHEMA)
        state["profile_id"] = safe_user
        state["core"]["display_name"] = safe_user.title()
        state["core"]["initials"] = safe_user[:3].upper()
        state["meta"]["created_at"] = _now_iso()
    panel = state.setdefault("panels", {}).setdefault(CHUCK_PANEL, {})
    panel.update({"overrides": existing, "overrides_updated_at": _now_iso()})
    state.setdefault("meta", {})["last_modified"] = _now_iso()
    state_payload = (json.dumps(state, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    record["writes"].append({
        "target_path": state_path,
        "expected_before": state_before,
        "payload": state_payload,
        "emulator": "profile_state",
    })

    apply_result = apply_configure_all(
        drive_root,
        manifest=manifest,
        user_profile_id=safe_user,
        game=override["game"],
        preview_id=preview_id,
        transient_override=override,
        targets=record["targets"],
    )
    return {
        "status": apply_result.get("status"),
        "user_profile_id": safe_user,
        "game": override["game"],
        "override": override,
        "apply_result": apply_result,
    }


def preview_delete_override(
    drive_root: Path,
    *,
    user_profile_id: Optional[str],
    override_id: str,
) -> Dict[str, Any]:
    """Preview restoring the base mapping and removing one saved override."""

    safe_user = sanitize_user_profile_id(user_profile_id)
    target = str(override_id or "").strip()
    current = _saved_overrides(drive_root, safe_user)
    override = next((item for item in current if item.get("override_id") == target), None)
    if override is None:
        return {"status": "not_found", "user_profile_id": safe_user, "override_id": target}

    configure_preview = preview_configure_all(
        drive_root,
        user_profile_id=safe_user,
        game=override["game"],
        targets=["mame", "mame_gamepad", "supermodel"],
        ignore_saved_override=True,
    )
    record = _PREVIEWS[configure_preview["preview_id"]]
    record["delete_override_id"] = target
    record["public"]["delete_override_id"] = target
    return {
        "status": "preview_ready",
        "preview_id": configure_preview["preview_id"],
        "user_profile_id": safe_user,
        "override_id": target,
        "game": override["game"],
        "configure_preview": configure_preview,
        "message": "Override removal preview ready. Confirm removal again to restore the base mapping transactionally.",
    }


def delete_override(
    drive_root: Path,
    *,
    manifest: Dict[str, Any],
    user_profile_id: Optional[str],
    override_id: str,
    preview_id: Optional[str],
) -> Dict[str, Any]:
    """Remove an override and republish base mappings in one transaction."""

    safe_user = sanitize_user_profile_id(user_profile_id)
    target = str(override_id or "").strip()
    if not preview_id or preview_id not in _PREVIEWS:
        raise ChuckApplianceError("Override removal preview confirmation is required.")
    record = _PREVIEWS[preview_id]
    if record.get("delete_override_id") != target or record.get("user_profile_id") != safe_user:
        raise ChuckApplianceError("Override removal preview does not match this profile or override.")

    current = _saved_overrides(drive_root, safe_user)
    remaining = [item for item in current if item.get("override_id") != target]
    if len(remaining) == len(current):
        raise ChuckApplianceError("The saved override changed after preview. Preview removal again.")

    state_path = tendency_path(drive_root, safe_user)
    state_before = state_path.read_bytes() if state_path.exists() else None
    if state_before is None:
        raise ChuckApplianceError("The profile state changed after preview. Preview removal again.")
    try:
        state = json.loads(state_before.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ChuckApplianceError(f"Controller Chuck profile state is unreadable: {exc}") from exc
    panel = state.setdefault("panels", {}).setdefault(CHUCK_PANEL, {})
    panel.update({"overrides": remaining, "overrides_updated_at": _now_iso()})
    state.setdefault("meta", {})["last_modified"] = _now_iso()
    state_payload = (json.dumps(state, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    record["writes"].append({
        "target_path": state_path,
        "expected_before": state_before,
        "payload": state_payload,
        "emulator": "profile_state",
    })

    result = apply_configure_all(
        drive_root,
        manifest=manifest,
        user_profile_id=safe_user,
        game=record["public"].get("game"),
        preview_id=preview_id,
        targets=record["targets"],
    )
    return {
        "status": "removed",
        "user_profile_id": safe_user,
        "override_id": target,
        "apply_result": result,
        "message": "Override removed and the base cabinet mapping was restored to the supported Chuck targets.",
    }
