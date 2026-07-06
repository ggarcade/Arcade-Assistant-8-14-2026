"""Controller Chuck device declaration persistence.

This is Chuck-only routing state. It does not write emulator configs, Wizard
memory, or global VID/PID identity rules.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

CHUCK_ENCODER_DECLARATIONS_RELATIVE = (
    Path(".aa") / "state" / "controller" / "chuck_encoder_declarations.json"
)

CHUCK_ENCODER_DECLARATION_CHOICES: Dict[str, str] = {
    "not_encoder": "Not an encoder",
    "pacto_paxco_2000t": "Declared in Chuck: Pacto/Paxco Tech 2000T encoder board",
    "pacto_paxco_4000t": "Declared in Chuck: Pacto/Paxco Tech 4000T encoder board",
    "cabinet_encoder": "Declared in Chuck: Cabinet encoder board",
}

CHUCK_ENCODER_ACTIONS = {
    key for key in CHUCK_ENCODER_DECLARATION_CHOICES
    if key != "not_encoder"
}


def declaration_path(drive_root: Path) -> Path:
    return drive_root / CHUCK_ENCODER_DECLARATIONS_RELATIVE


def chuck_device_identity_basis(device: Dict[str, Any]) -> str:
    current = device if isinstance(device, dict) else {}
    device_id = current.get("device_id") or current.get("id")
    if device_id not in (None, ""):
        return f"device_id={str(device_id).strip()}"
    parts = [
        ("source", current.get("source") or current.get("scan_source")),
        ("interface", current.get("interface")),
        ("index", current.get("joystick_index") or current.get("index")),
        ("name", current.get("name") or current.get("product")),
        ("manufacturer", current.get("manufacturer") or current.get("vendor")),
        ("vid", current.get("vid")),
        ("pid", current.get("pid")),
    ]
    return "|".join(f"{key}={str(value or '').strip()}" for key, value in parts)


def chuck_device_fingerprint(device: Dict[str, Any]) -> str:
    basis = chuck_device_identity_basis(device)
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:24]


def _device_snapshot(device: Dict[str, Any]) -> Dict[str, Any]:
    current = device if isinstance(device, dict) else {}
    allowed = (
        "device_id",
        "id",
        "name",
        "product",
        "manufacturer",
        "vendor",
        "vid",
        "pid",
        "vid_pid",
        "interface",
        "source",
        "scan_source",
        "suggested_role",
        "role",
        "type",
        "device_class",
        "joystick_index",
        "index",
        "button_count",
        "num_buttons",
        "axis_count",
        "num_axes",
        "num_hats",
        "xinput",
        "profile_id",
    )
    return {
        key: current.get(key)
        for key in allowed
        if current.get(key) not in (None, "")
    }


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_fd, tmp_path = tempfile.mkstemp(
        dir=str(path.parent), suffix=".tmp", prefix=f"{path.stem}_"
    )
    try:
        import os as _os

        with _os.fdopen(tmp_fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        Path(tmp_path).replace(path)
    except Exception:
        try:
            Path(tmp_path).unlink(missing_ok=True)
        except Exception:
            pass
        raise


def _normalize_entries(value: Any) -> List[Dict[str, Any]]:
    raw_entries = []
    if isinstance(value, dict):
        raw_entries = list(value.values())
    elif isinstance(value, list):
        raw_entries = value

    entries: List[Dict[str, Any]] = []
    seen = set()
    for raw in raw_entries:
        if not isinstance(raw, dict):
            continue
        action = str(raw.get("action") or "").strip()
        fingerprint = str(raw.get("fingerprint") or "").strip()
        if action not in CHUCK_ENCODER_ACTIONS or not fingerprint or fingerprint in seen:
            continue
        seen.add(fingerprint)
        entries.append({
            "fingerprint": fingerprint,
            "identity_basis": str(raw.get("identity_basis") or ""),
            "action": action,
            "label": CHUCK_ENCODER_DECLARATION_CHOICES[action],
            "saved_at": str(raw.get("saved_at") or ""),
            "device": raw.get("device") if isinstance(raw.get("device"), dict) else {},
        })
    return entries


def read_chuck_encoder_declarations(drive_root: Path) -> Dict[str, Any]:
    path = declaration_path(drive_root)
    if not path.exists():
        return {
            "status": "ok",
            "source": "none",
            "path": CHUCK_ENCODER_DECLARATIONS_RELATIVE.as_posix(),
            "declarations": [],
            "choices": CHUCK_ENCODER_DECLARATION_CHOICES,
        }

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "status": "corrupt",
            "source": "controller_state",
            "path": CHUCK_ENCODER_DECLARATIONS_RELATIVE.as_posix(),
            "declarations": [],
            "choices": CHUCK_ENCODER_DECLARATION_CHOICES,
            "warning": f"Chuck encoder declarations were unreadable: {exc}",
        }

    return {
        "status": "ok",
        "source": "controller_state",
        "path": CHUCK_ENCODER_DECLARATIONS_RELATIVE.as_posix(),
        "declarations": _normalize_entries(payload.get("declarations")),
        "choices": CHUCK_ENCODER_DECLARATION_CHOICES,
        "updated_at": payload.get("updated_at"),
    }


def set_chuck_encoder_declaration(
    drive_root: Path,
    *,
    action: str,
    device: Dict[str, Any],
) -> Dict[str, Any]:
    normalized_action = str(action or "").strip()
    if normalized_action not in CHUCK_ENCODER_DECLARATION_CHOICES:
        raise ValueError(f"Unsupported Chuck encoder declaration action: {action}")

    current = read_chuck_encoder_declarations(drive_root)
    entries = [
        entry for entry in current.get("declarations", [])
        if isinstance(entry, dict)
    ]
    fingerprint = chuck_device_fingerprint(device)
    identity_basis = chuck_device_identity_basis(device)
    entries = [entry for entry in entries if entry.get("fingerprint") != fingerprint]

    saved_entry = None
    if normalized_action in CHUCK_ENCODER_ACTIONS:
        saved_entry = {
            "fingerprint": fingerprint,
            "identity_basis": identity_basis,
            "action": normalized_action,
            "label": CHUCK_ENCODER_DECLARATION_CHOICES[normalized_action],
            "saved_at": datetime.now().isoformat(),
            "device": _device_snapshot(device),
        }
        entries.append(saved_entry)

    timestamp = datetime.now().isoformat()
    payload = {
        "version": 1,
        "updated_at": timestamp,
        "declarations": entries,
    }
    _atomic_write_json(declaration_path(drive_root), payload)
    return {
        "status": "saved" if saved_entry else "cleared",
        "source": "controller_state",
        "path": CHUCK_ENCODER_DECLARATIONS_RELATIVE.as_posix(),
        "fingerprint": fingerprint,
        "action": normalized_action,
        "label": CHUCK_ENCODER_DECLARATION_CHOICES[normalized_action],
        "entry": saved_entry,
        "declarations": entries,
        "updated_at": timestamp,
    }


def declaration_for_device(
    device: Dict[str, Any],
    declarations: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    fingerprint = chuck_device_fingerprint(device)
    for entry in declarations or []:
        if entry.get("fingerprint") == fingerprint:
            return entry
    return None


def board_name_for_action(action: str) -> str:
    if action == "pacto_paxco_2000t":
        return "Pacto/Paxco Tech 2000T encoder board"
    if action == "pacto_paxco_4000t":
        return "Pacto/Paxco Tech 4000T encoder board"
    return "Cabinet encoder board"


def normalize_vid_pid_key(vid: Any, pid: Any) -> str:
    """Return a lowercase "vvvv:pppp" key, or "" when both ids are missing."""
    vid_text = str(vid or "").lower().replace("0x", "").strip().zfill(4)
    pid_text = str(pid or "").lower().replace("0x", "").strip().zfill(4)
    if not vid_text.strip("0") and not pid_text.strip("0"):
        return ""
    return f"{vid_text}:{pid_text}"


def encoder_declaration_for_vid_pid(
    declarations: List[Dict[str, Any]],
    vid: Any,
    pid: Any,
) -> Optional[Dict[str, Any]]:
    """Find an operator declaration whose device matches this VID/PID.

    Fingerprint matching (declaration_for_device) breaks when the same
    physical board is seen through different scan lanes (canonical board vs
    Windows PnP device), because each lane builds a different identity basis.
    VID/PID is the stable cross-lane identity for "which hardware did the
    operator vouch for".
    """
    wanted = normalize_vid_pid_key(vid, pid)
    if not wanted:
        return None
    for entry in declarations or []:
        if entry.get("action") not in CHUCK_ENCODER_ACTIONS:
            continue
        device = entry.get("device") or {}
        if normalize_vid_pid_key(device.get("vid"), device.get("pid")) == wanted:
            return entry
    return None


def apply_operator_declared_authority(
    board: Dict[str, Any],
    declarations: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Mark a board entry as operator-proven when a matching declaration exists.

    The encoder registry flags XInput-spoofing boards (Brook/Pacto) with
    requires_operator_declaration because VID/PID alone cannot distinguish a
    cabinet encoder from an ordinary Xbox pad. The saved declaration IS that
    proof. Without this override the learn wizard's source matcher rejects
    every captured press as "not cabinet-authoritative" and mappings are
    silently never saved, even after the operator has declared the board.
    """
    if not isinstance(board, dict):
        return board
    entry = encoder_declaration_for_vid_pid(
        declarations, board.get("vid"), board.get("pid")
    )
    if not entry:
        return board

    # Work on a copy: detect_arcade_boards() serves TTL-cached shared dicts,
    # and mutating those would leak the override into unrelated consumers
    # (and outlive a cleared declaration until the cache expires).
    board = dict(board)
    board["requires_operator_declaration"] = False
    board["authority_status"] = "cabinet_authoritative"
    board["cabinet_authoritative"] = "true"
    board["authority_source"] = "operator_declaration"
    board["operator_declaration"] = {
        "action": entry.get("action"),
        "label": entry.get("label"),
        "saved_at": entry.get("saved_at"),
    }
    if "ready_for_input_learn" in board:
        # Recompute the learn gate that builders derived from the
        # pre-declaration requires flag. "detected" is absent on the
        # /status connected-board shape, which only exists when live.
        board["ready_for_input_learn"] = bool(board.get("detected", True))
    selected = board.get("selected_authority")
    if isinstance(selected, dict):
        selected = dict(selected)
        selected["authority_status"] = "cabinet_authoritative"
        selected["cabinet_authoritative"] = "true"
        selected["requires_operator_declaration"] = False
        board["selected_authority"] = selected
    return board
