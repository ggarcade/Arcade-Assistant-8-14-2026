"""Canonical, read-only cabinet truth for Controller Chuck.

The panel used to decide readiness independently in the status route, the
readiness service, the browser setup workflow, and the config renderer.  This
module deliberately contains no writes: it reconciles the live authoritative
encoder with ``controls.json`` and the accepted input proof so every consumer
gets the same answer.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .chuck.input_proof import load_accepted_input_proof
from .pacto_identity import same_encoder_family
from .usb_detector import detect_arcade_boards


SNAPSHOT_SCHEMA = "controller_chuck.cabinet_snapshot.v1"
MAPPING_SCHEMA = "controller_chuck.mapping.v3"


def _hex(value: Any) -> str:
    text = str(value or "").strip().lower().replace("0x", "")
    return text.zfill(4) if text else ""


def _vid_pid(value: Dict[str, Any]) -> str:
    direct = str(value.get("vid_pid") or "").strip().lower().replace("0x", "")
    if re.fullmatch(r"[0-9a-f]{4}:[0-9a-f]{4}", direct):
        return direct
    vid, pid = _hex(value.get("vid")), _hex(value.get("pid"))
    return f"{vid}:{pid}" if vid and pid else ""


def _board_model(board: Dict[str, Any]) -> str:
    selected = board.get("selected_authority") if isinstance(board.get("selected_authority"), dict) else {}
    return str(selected.get("model") or board.get("model") or board.get("board_type") or "").strip()


def _fingerprint(board: Dict[str, Any]) -> str:
    identity = {
        "registry_id": board.get("registry_id"),
        "model": _board_model(board),
        "name": board.get("name"),
        "vid_pid": _vid_pid(board),
        "parent_hub": board.get("parent_hub"),
        "interfaces": sorted(str(item) for item in (board.get("xinput_interfaces") or [])),
    }
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode("utf-8")).hexdigest()


def _authoritative_board(boards: Iterable[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    candidates = [board for board in boards if isinstance(board, dict) and board.get("detected", True)]
    if not candidates:
        return None
    candidates.sort(
        key=lambda board: (
            str(board.get("authority_status") or "") == "cabinet_authoritative",
            str(board.get("board_class") or "") == "cabinet_encoder",
            # Topology-promoted logical boards (hub-parented, typed) outrank a
            # raw enumerated face of the same hardware; without this the pick
            # depends on OS enumeration order and the operator sees a generic
            # "USB Input Device" verdict on a recognized board.
            bool(board.get("parent_hub") and board.get("board_type")),
            float(board.get("confidence") or 0),
        ),
        reverse=True,
    )
    return candidates[0]


def _player_capacity(board: Optional[Dict[str, Any]]) -> int:
    if not board:
        return 0
    model = _board_model(board).lower()
    if "4000t" in model:
        return 4
    if "2000t" in model or "2000h" in model:
        return 2
    try:
        return max(0, min(4, int(board.get("players") or 0)))
    except (TypeError, ValueError):
        return 0


def required_controls(player_mode: str) -> List[str]:
    """Return the controls represented by Chuck's existing cabinet drawing."""

    players = 4 if str(player_mode).lower() == "4p" else 2
    required: List[str] = []
    for player in range(1, players + 1):
        required.extend(f"p{player}.{name}" for name in ("coin", "start", "up", "down", "left", "right"))
        buttons = range(1, 9) if player <= 2 else (1, 2, 3, 4)
        required.extend(f"p{player}.button{button}" for button in buttons)
    return required


def _mapping_code(value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    raw = value.get("raw_input") if isinstance(value.get("raw_input"), dict) else {}
    return str(value.get("keycode") or raw.get("keycode") or raw.get("code") or "").strip()


def _saved_mapping(drive_root: Path) -> Dict[str, Any]:
    path = drive_root / "config" / "mappings" / "controls.json"
    result: Dict[str, Any] = {
        "path": path.relative_to(drive_root).as_posix(),
        "exists": path.exists(),
        "payload": None,
        "error": None,
    }
    if not path.exists():
        return result
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or not isinstance(payload.get("mappings"), dict):
            raise ValueError("expected a top-level mappings object")
        result["payload"] = payload
        result["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        result["error"] = str(exc)
    return result


def _board_label(board: Dict[str, Any], vid_pid: str) -> str:
    name = str((board or {}).get("name") or "").strip()
    ident = vid_pid or "unknown"
    return f"'{name}' ({ident})" if name else ident


def _proof_matches(proof: Optional[Dict[str, Any]], live_fingerprint: Optional[str], live_board: Optional[Dict[str, Any]]) -> bool:
    if not proof or not live_board:
        return False
    proof_fingerprint = str(proof.get("board_fingerprint") or "").strip()
    if live_fingerprint and proof_fingerprint == live_fingerprint:
        return True
    expected = proof.get("expected_source") if isinstance(proof.get("expected_source"), dict) else {}
    if _vid_pid(expected) and _vid_pid(expected) == _vid_pid(live_board):
        return True
    # Same face-invariance as the saved-board check: a proof captured on one
    # face of the encoder stays valid when the board re-enumerates on another
    # face, but only when BOTH records carry positive family evidence.
    return same_encoder_family(expected, live_board)


def scan_emulator_shadow_configs(cfg_files: Iterable[Path]) -> List[Dict[str, str]]:
    """Detect emulator config layers that override Chuck's deployed profile.

    MAME merges ``<game>.cfg`` above ``cfg/default.cfg``, and both above the
    ctrlr profile, so ``<newseq>`` bindings left in either layer (legacy
    tools, in-game remaps) silently replace what Chuck applies while all of
    Chuck's own files still look correct (mspacman lesion, 2026-07-23).
    Ports without ``<newseq>`` are per-game DIP/value settings, not shadows.
    Read-only, best effort: missing or unreadable files produce no issue.
    """

    issues: List[Dict[str, str]] = []
    for entry in cfg_files or []:
        try:
            candidate = Path(entry)
            if not candidate.is_file():
                continue
            text = candidate.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        overrides = len(re.findall(r"<newseq\b", text))
        if overrides:
            issues.append({
                "file": str(candidate),
                "detail": (
                    f"{candidate} carries {overrides} input override(s) that outrank "
                    "Chuck's controller profile; cabinet controls will not match "
                    "the taught mapping until it is cleared."
                ),
            })
    return issues


def emulator_shadow_scan_targets(mame_roots: Iterable[Path]) -> List[Path]:
    """Return default.cfg plus every per-game cfg for shadow scanning.

    Per-game cfgs shadow controls per title even when default.cfg is clean,
    so callers that opt into the shadow scan get the whole cfg layer.
    """
    targets: List[Path] = []
    for root in mame_roots or []:
        cfg_dir = Path(root) / "cfg"
        targets.append(cfg_dir / "default.cfg")
        try:
            targets.extend(sorted(
                path for path in cfg_dir.glob("*.cfg")
                if path.name.lower() != "default.cfg"
            ))
        except OSError:
            continue
    return targets


def build_chuck_cabinet_snapshot(
    drive_root: Path,
    *,
    live_boards: Optional[List[Dict[str, Any]]] = None,
    accepted_proof: Optional[Dict[str, Any]] = None,
    emulator_cfg_files: Optional[Iterable[Path]] = None,
) -> Dict[str, Any]:
    """Reconcile live hardware, saved mapping, topology, and proof."""

    scan_error = None
    if live_boards is None:
        try:
            live_boards = detect_arcade_boards()
        except Exception as exc:  # hardware providers are optional on dev PCs
            live_boards = []
            scan_error = str(exc)
    live_board = _authoritative_board(live_boards or [])
    live_fingerprint = _fingerprint(live_board) if live_board else None
    capacity = _player_capacity(live_board)

    saved = _saved_mapping(drive_root)
    payload = saved.get("payload") if isinstance(saved.get("payload"), dict) else {}
    saved_board = payload.get("board") if isinstance(payload.get("board"), dict) else {}
    saved_vid_pid = _vid_pid(saved_board)
    live_vid_pid = _vid_pid(live_board or {})
    # Face-invariant match: one physical encoder can enumerate under
    # different VID/PID faces per boot or mode. Exact pair equality OR
    # positive family evidence on BOTH sides counts as the same board;
    # anything else stays a mismatch (fail-safe: re-teach).
    board_matches = bool(
        live_board
        and saved_board
        and (
            (live_vid_pid and live_vid_pid == saved_vid_pid)
            or same_encoder_family(saved_board, live_board)
        )
    )

    saved_mode = str(payload.get("player_mode") or payload.get("topology") or "").lower()
    if capacity == 2:
        player_mode = "2p"
    elif capacity == 4 and saved_mode in {"2p", "4p"}:
        player_mode = saved_mode
    elif capacity == 4:
        player_mode = "4p"
    else:
        player_mode = saved_mode if saved_mode in {"2p", "4p"} else "2p"

    mappings = payload.get("mappings") if isinstance(payload.get("mappings"), dict) else {}
    required = required_controls(player_mode)
    missing = [key for key in required if key not in mappings]
    empty = [key for key in required if key in mappings and not _mapping_code(mappings[key])]
    codes: Dict[str, List[str]] = {}
    for key in required:
        code = _mapping_code(mappings.get(key))
        if code:
            codes.setdefault(code.upper(), []).append(key)
    duplicates = [keys for keys in codes.values() if len(keys) > 1]

    foreign_sources = [
        key
        for key in required
        if _mapping_code(mappings.get(key))
        and isinstance(mappings.get(key), dict)
        and mappings[key].get("source_matches_cabinet") is False
    ]
    unverified_sources = [
        key
        for key in required
        if _mapping_code(mappings.get(key))
        and isinstance(mappings.get(key), dict)
        and mappings[key].get("source_matches_cabinet") is not True
        and key not in foreign_sources
    ]

    if accepted_proof is None:
        accepted_proof = load_accepted_input_proof(drive_root)
    proof_matches = _proof_matches(accepted_proof, live_fingerprint, live_board)

    blockers: List[Dict[str, Any]] = []
    if not live_board:
        blockers.append({"code": "board_not_detected", "detail": scan_error or "No authoritative cabinet encoder is live."})
    if saved.get("error"):
        blockers.append({"code": "mapping_unreadable", "detail": saved["error"]})
    elif not saved.get("exists"):
        blockers.append({"code": "mapping_missing", "detail": "controls.json is missing."})
    elif not board_matches:
        blockers.append({
            "code": "saved_board_mismatch",
            "detail": (
                f"Saved board {_board_label(saved_board, saved_vid_pid)} does not match "
                f"live board {_board_label(live_board or {}, live_vid_pid)}."
            ),
        })
    if missing or empty:
        blockers.append({
            "code": "mapping_incomplete",
            "detail": f"{len(missing)} required controls are missing and {len(empty)} have no captured input.",
        })
    if duplicates:
        blockers.append({"code": "duplicate_inputs", "detail": "Two or more required controls use the same captured input."})
    if foreign_sources:
        blockers.append({"code": "foreign_input_source", "detail": "Required controls include a non-cabinet controller source."})
    if unverified_sources:
        blockers.append({"code": "unverified_input_source", "detail": "Required controls include inputs whose cabinet source was not verified."})
    if accepted_proof and not proof_matches:
        blockers.append({"code": "input_proof_mismatch", "detail": "Accepted input proof belongs to a different encoder board."})
    elif not accepted_proof:
        blockers.append({"code": "input_proof_missing", "detail": "No accepted physical input proof exists for this board."})

    mapping_status = "ready" if not blockers else (
        "stale" if any(item["code"] in {"saved_board_mismatch", "input_proof_mismatch"} for item in blockers) else "incomplete"
    )
    # Appended after mapping_status on purpose: a shadowing emulator config
    # does not make the taught mapping stale or incomplete — it blocks the
    # cabinet from honoring it, so it fails readiness without smearing the
    # mapping verdict.
    for issue in scan_emulator_shadow_configs(emulator_cfg_files or []):
        blockers.append({"code": "emulator_config_shadowed", "detail": issue["detail"]})
    compact_board = None if not live_board else {
        key: live_board.get(key)
        for key in (
            "name", "vendor", "manufacturer", "vid", "pid", "vid_pid", "board_type",
            "players", "parent_hub", "xinput_nodes", "xinput_interfaces", "registry_id",
            "board_class", "authority_status", "confidence", "raw_device_ids",
        )
    }
    if compact_board is not None:
        compact_board["model"] = _board_model(live_board)
        compact_board["fingerprint"] = live_fingerprint

    return {
        "schema_version": SNAPSHOT_SCHEMA,
        "board": compact_board,
        "topology": {
            "player_mode": player_mode,
            "player_capacity": capacity,
            "required_controls": required,
            "required_count": len(required),
        },
        "mapping": {
            "schema_version": payload.get("schema_version") or payload.get("version"),
            "expected_schema_version": MAPPING_SCHEMA,
            "status": mapping_status,
            "path": saved["path"],
            "sha256": saved.get("sha256"),
            "saved_board": saved_board or None,
            "board_matches": board_matches,
            "mapping_count": len(mappings),
            "missing_controls": missing,
            "empty_controls": empty,
            "duplicate_controls": duplicates,
            "foreign_source_controls": foreign_sources,
            "unverified_source_controls": unverified_sources,
        },
        "input_proof": {
            "status": "ready" if proof_matches else "stale" if accepted_proof else "missing",
            "matches_live_board": proof_matches,
            "accepted_at": accepted_proof.get("accepted_at") if accepted_proof else None,
            "board_fingerprint": accepted_proof.get("board_fingerprint") if accepted_proof else None,
        },
        "ready": not blockers,
        "blockers": blockers,
    }
