"""Controller Chuck appliance readiness and guided diagnosis.

This service is read-only.  It collects the deterministic evidence Chuck needs
before the UI or later AI context says the cabinet controls are ready:
encoder catalog health, live board detection, controls.json health, current
game context, Chuck-owned config lanes, configure-all preview status, active
actor, and the latest input-test proof.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .cabinet_bindings import CabinetBindingStore
from .chuck_appliance_mapping import (
    CHUCK_TARGETS,
    ChuckApplianceError,
    preview_configure_all,
    resolve_game_context,
)
from .chuck_config_preview import get_chuck_config_preview
from .chuck_cabinet_snapshot import build_chuck_cabinet_snapshot
from .chuck_encoder_catalog import load_encoder_catalog
from .chuck_encoder_declarations import (
    encoder_declaration_for_vid_pid,
    read_chuck_encoder_declarations,
)
from .profile_state_service import resolve_active_actor
from .device_scanner import get_scanner_capabilities
from .usb_detector import detect_arcade_boards

OWNER_PANEL = "Chuck"
OWNER_BOUNDARY = {
    "owner": "controller_chuck",
    "active_config_lanes": list(CHUCK_TARGETS),
    "wiz_owned_examples": ["cemu", "retroarch", "dolphin", "rpcs3", "ppsspp", "yuzu"],
}
SACRED_BUTTON_CONTROLS = {
    "p1.coin",
    "p1.start",
    "p1.up",
    "p1.down",
    "p1.left",
    "p1.right",
    "p1.button1",
    "p1.button2",
    "p2.coin",
    "p2.start",
    "p2.up",
    "p2.down",
    "p2.left",
    "p2.right",
    "p2.button1",
    "p2.button2",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _controls_path(drive_root: Path) -> Path:
    return drive_root / "config" / "mappings" / "controls.json"


def _safe_relative(path: Path, drive_root: Path) -> str:
    try:
        return path.resolve().relative_to(drive_root.resolve()).as_posix()
    except Exception:
        return path.as_posix()


def _read_controls_health(drive_root: Path) -> Dict[str, Any]:
    path = _controls_path(drive_root)
    base = {
        "path": _safe_relative(path, drive_root),
        "exists": path.exists(),
        "status": "missing",
        "mapping_count": 0,
        "board": None,
        "sacred_button_law": {
            "status": "blocked",
            "missing_controls": sorted(SACRED_BUTTON_CONTROLS),
        },
    }
    if not path.exists():
        base["summary"] = "controls.json is missing."
        return base

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {
            **base,
            "exists": True,
            "status": "blocked",
            "summary": f"controls.json could not be read: {exc}",
        }

    if not isinstance(payload, dict) or not isinstance(payload.get("mappings"), dict):
        return {
            **base,
            "exists": True,
            "status": "blocked",
            "summary": "controls.json is invalid; expected a top-level mappings object.",
        }

    mapping_keys = {
        str(key).strip().lower()
        for key in payload.get("mappings", {}).keys()
    }
    missing = sorted(SACRED_BUTTON_CONTROLS - mapping_keys)
    sacred_status = "ready" if not missing else "degraded"
    board = payload.get("board") if isinstance(payload.get("board"), dict) else None
    return {
        **base,
        "status": "ready" if not missing else "degraded",
        "summary": "controls.json is readable.",
        "mapping_count": len(mapping_keys),
        "board": board,
        "sacred_button_law": {
            "status": sacred_status,
            "missing_controls": missing,
        },
    }


def _detect_live_boards() -> Dict[str, Any]:
    scanner_capabilities = get_scanner_capabilities()
    try:
        boards = detect_arcade_boards()
    except Exception as exc:
        return {
            "status": "blocked",
            "detected": False,
            "boards": [],
            "error": str(exc),
            "scanner_capabilities": scanner_capabilities,
            "summary": "Chuck could not scan encoder boards.",
        }

    normalized = []
    for board in boards or []:
        if not isinstance(board, dict):
            continue
        normalized.append({
            "name": board.get("name") or board.get("board_name") or board.get("product_name"),
            "vid": board.get("vid"),
            "pid": board.get("pid"),
            "vid_pid": board.get("vid_pid"),
            "board_type": board.get("board_type"),
            "detected": bool(board.get("detected", True)),
            "confidence": board.get("confidence"),
            "registry_id": board.get("registry_id"),
            "requires_operator_declaration": board.get("requires_operator_declaration"),
            "authority_status": board.get("authority_status"),
            "selected_authority": board.get("selected_authority"),
            "board_candidates": board.get("board_candidates") or [],
            "source": board.get("source") or board.get("detection_source"),
        })

    detected = any(item.get("detected") for item in normalized)
    declaration_required = any(
        item.get("detected") and item.get("requires_operator_declaration")
        for item in normalized
    )
    if not detected and not scanner_capabilities.get("inventory_available"):
        return {
            "status": "blocked",
            "detected": False,
            "count": len(normalized),
            "boards": normalized,
            "scanner_capabilities": scanner_capabilities,
            "summary": (
                "Chuck cannot scan encoder boards because HID/USB inventory "
                "capabilities are unavailable."
            ),
        }

    return {
        "status": (
            "needs_declaration"
            if detected and declaration_required
            else "ready" if detected else "needs_setup"
        ),
        "detected": detected,
        "requires_operator_declaration": declaration_required,
        "count": len(normalized),
        "boards": normalized,
        "scanner_capabilities": scanner_capabilities,
        "scanner_warnings": scanner_capabilities.get("warnings", []),
        "summary": (
            "Live encoder candidate detected; operator declaration is required."
            if detected and declaration_required
            else "Live encoder board detected." if detected else "No live encoder board detected."
        ),
    }


def _lane_previews(drive_root: Path) -> Dict[str, Any]:
    lanes: Dict[str, Dict[str, Any]] = {}
    counts = {"ready": 0, "missing": 0, "blocked": 0, "deferred": 0, "other": 0}
    for lane in CHUCK_TARGETS:
        preview = get_chuck_config_preview(drive_root, lane)
        status = str(preview.get("status") or "unknown")
        deferred = lane == "model2" and status == "blocked"
        if status == "ready":
            counts["ready"] += 1
        elif status in {"missing", "unresolved"}:
            counts["missing"] += 1
        elif status == "blocked":
            if deferred:
                # model2 is blocked by design (native binary schema unproven,
                # never written); it must not read as a readiness blocker for
                # the writable lanes.
                counts["deferred"] += 1
            else:
                counts["blocked"] += 1
        else:
            counts["other"] += 1
        lanes[lane] = {
            "status": status,
            "deferred": deferred,
            "display_name": preview.get("display_name"),
            "path": preview.get("path"),
            "entry_count": preview.get("entry_count", 0),
            "reason": preview.get("reason"),
            "write_support": preview.get("write_support"),
        }
    return {
        "status": "ready" if counts["ready"] + counts["deferred"] == len(CHUCK_TARGETS) else "degraded",
        "counts": counts,
        "lanes": lanes,
    }


def _configure_all_status(drive_root: Path) -> Dict[str, Any]:
    try:
        preview = preview_configure_all(drive_root)
    except ChuckApplianceError as exc:
        return {
            "status": "blocked",
            "summary": str(exc),
            "preview_id": None,
        }
    except Exception as exc:
        return {
            "status": "blocked",
            "summary": f"Configure-all preview failed: {exc}",
            "preview_id": None,
        }

    summary = preview.get("summary") if isinstance(preview.get("summary"), dict) else {}
    targets = int(summary.get("targets") or len(CHUCK_TARGETS))
    all_ready = (
        bool(summary.get("all_ready"))
        or (
            int(summary.get("ready") or 0) == targets
            and int(summary.get("failed") or 0) == 0
            and int(summary.get("missing") or 0) == 0
            and int(summary.get("not_installed") or 0) == 0
        )
    )
    return {
        "status": "ready" if all_ready else "degraded",
        "summary": summary,
        "preview_id": preview.get("preview_id"),
        "game": preview.get("game"),
        "mapping_source": preview.get("mapping_source"),
    }


def _active_actor(drive_root: Path) -> Dict[str, Any]:
    try:
        result = resolve_active_actor(drive_root)
    except Exception as exc:
        return {
            "status": "degraded",
            "active_actor": None,
            "summary": f"Active Vicky actor could not be read: {exc}",
        }
    actor = result.get("active_actor") if isinstance(result, dict) else None
    return {
        "status": "ready" if isinstance(actor, dict) and actor.get("profile_id") else "degraded",
        "active_actor": actor,
        "source": result.get("source") if isinstance(result, dict) else None,
        "stale": result.get("stale") if isinstance(result, dict) else None,
        "fallback_used": result.get("fallback_used") if isinstance(result, dict) else None,
    }


def _input_test_result(latest_input_event: Any) -> Dict[str, Any]:
    if latest_input_event is None:
        return {
            "status": "not_measured",
            "summary": "No input-test proof has been recorded in this backend process.",
            "latest_event": None,
        }
    if hasattr(latest_input_event, "to_dict"):
        event = latest_input_event.to_dict()
    elif isinstance(latest_input_event, dict):
        event = latest_input_event
    else:
        event = {
            key: getattr(latest_input_event, key)
            for key in ("device_id", "control", "timestamp", "event_type")
            if hasattr(latest_input_event, key)
        }
    return {
        "status": "ready",
        "summary": "Latest input-test event is available.",
        "latest_event": event,
    }


def _saved_board_catalog_status(
    controls_health: Dict[str, Any],
    catalog: Dict[str, Any],
    declarations: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    board = controls_health.get("board") if isinstance(controls_health, dict) else None
    if not isinstance(board, dict):
        return {
            "status": "unknown",
            "summary": "controls.json has no saved board identity.",
            "catalog_entry": None,
        }
    vid = str(board.get("vid") or "").lower().replace("0x", "").zfill(4)
    pid = str(board.get("pid") or "").lower().replace("0x", "").zfill(4)
    vid_pid = f"{vid}:{pid}" if vid.strip("0") or pid.strip("0") else ""
    entry = next(
        (
            item for item in catalog.get("entries", [])
            if isinstance(item, dict) and item.get("vid_pid") == vid_pid
        ),
        None,
    )
    if not entry:
        return {
            "status": "degraded",
            "summary": f"Saved controls board {vid_pid or 'unknown'} is not in the encoder catalog.",
            "catalog_entry": None,
        }
    if entry.get("requires_operator_declaration") or not entry.get("recommended_for_chuck"):
        # WHY(CHUCK-BOARD-DECL): the catalog's requires_operator_declaration is
        # a demand for proof, not a permanent defect. A saved Chuck declaration
        # matching this VID/PID is exactly that proof, so the demand is met.
        # Without this check the verdict stays degraded forever and keeps
        # telling the operator to declare a board they already declared.
        declared = encoder_declaration_for_vid_pid(
            declarations or [], board.get("vid"), board.get("pid")
        )
        if declared:
            return {
                "status": "ready",
                "summary": "Saved controls board is operator-declared as the cabinet encoder.",
                "catalog_entry": entry,
                "operator_declaration": {
                    "action": declared.get("action"),
                    "label": declared.get("label"),
                    "saved_at": declared.get("saved_at"),
                },
            }
        return {
            "status": "degraded",
            "summary": "Saved controls board is recognized but needs operator proof before Chuck treats it as a cabinet encoder.",
            "catalog_entry": entry,
        }
    return {
        "status": "ready",
        "summary": "Saved controls board is recognized for Chuck.",
        "catalog_entry": entry,
    }


def _cabinet_binding_summary(drive_root: Path) -> Dict[str, Any]:
    """Read-only marry-evidence summary for the Chuck readiness surface.

    The marry pass and its record belong to the LED Blinky side; Chuck never
    writes it.  Chuck only reports whether that evidence exists and whether
    his controls.json still matches what was married.  A missing record is the
    normal state before the operator runs the physical marry pass, so it must
    not demote Chuck's own readiness; input_attestation_drift means a Chuck
    mapping save invalidated a previously saved marry, which is worth a
    warning.
    """

    try:
        status = CabinetBindingStore(drive_root).status()
    except Exception as exc:
        return {
            "state": "unknown",
            "exists": False,
            "ready": False,
            "blocker_codes": [],
            "summary": f"Cabinet marry evidence could not be read: {exc}",
        }
    codes = [str(code) for code in status.get("blocker_codes") or []]
    exists = bool(status.get("exists"))
    ready = bool(status.get("ready"))
    if ready:
        state = "ready"
        summary = "Cabinet marry evidence is recorded and matches current controls."
    elif "input_attestation_drift" in codes:
        state = "drifted"
        summary = (
            "Controller Chuck mapping changed after the marry pass; "
            "the cabinet marry evidence is stale."
        )
    elif not exists:
        state = "missing"
        summary = "No cabinet marry evidence has been recorded yet."
    else:
        state = "blocked"
        summary = (status.get("blockers") or ["Cabinet marry evidence is not ready."])[0]
    return {
        "state": state,
        "exists": exists,
        "ready": ready,
        "repair_scope": status.get("repair_scope"),
        "changed_controls": status.get("changed_controls") or [],
        "blocker_codes": codes,
        "summary": summary,
    }


def _build_blockers_and_warnings(evidence: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    blockers: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    catalog = evidence["encoder_catalog"]
    if catalog.get("status") == "blocked":
        blockers.append({
            "code": "encoder_catalog_invalid",
            "summary": "Chuck encoder catalog is invalid.",
            "evidence": catalog.get("errors", []),
            "next_action": "Open Controller Chuck and fix backend/data/known_encoders.json before trusting detection.",
        })

    controls = evidence["controls_json"]
    if controls.get("status") in {"missing", "blocked"}:
        blockers.append({
            "code": "controls_json_not_ready",
            "summary": controls.get("summary") or "controls.json is not ready.",
            "evidence": controls,
            "next_action": "Run Controller Chuck mapping or restore a valid controls.json.",
        })
    elif controls.get("status") == "degraded":
        warnings.append({
            "code": "sacred_button_law_incomplete",
            "summary": "controls.json is readable, but core P1/P2 controls are missing.",
            "evidence": controls.get("sacred_button_law", {}),
            "next_action": "Use Chuck input mapping to fill the missing core controls before applying emulator configs.",
        })

    saved_board = evidence["saved_board_catalog"]
    if saved_board.get("status") == "degraded":
        warnings.append({
            "code": "saved_board_needs_proof",
            "summary": saved_board.get("summary"),
            "evidence": saved_board,
            "next_action": "Declare or re-learn the cabinet encoder from Chuck after confirming the physical board.",
        })

    live = evidence["live_board_detection"]
    declarations = evidence["declared_encoder_state"]
    has_declaration = bool(declarations.get("declarations"))
    live_needs_declaration = bool(
        live.get("detected")
        and live.get("requires_operator_declaration")
        and not has_declaration
    )
    if live.get("status") == "blocked":
        warnings.append({
            "code": "board_scan_unavailable",
            "summary": live.get("summary"),
            "evidence": live,
            "next_action": "Check USB/HID permissions, then rescan Controller Chuck devices.",
        })
    elif live_needs_declaration:
        warnings.append({
            "code": "board_declaration_required",
            "summary": "Chuck sees a likely encoder board, but it still needs operator declaration.",
            "evidence": live,
            "next_action": "In Cabinet Control Status, declare the detected board as the cabinet encoder after confirming the physical board.",
        })
    elif not live.get("detected") and not has_declaration:
        warnings.append({
            "code": "board_not_detected",
            "summary": "No live encoder board or Chuck declaration is available.",
            "evidence": live,
            "next_action": "Check the encoder board USB connection, then run Test controls in Chuck.",
        })
    elif not live.get("detected") and has_declaration:
        warnings.append({
            "code": "declared_board_not_live",
            "summary": "Chuck has an operator declaration, but no live board was detected.",
            "evidence": declarations,
            "next_action": "Reconnect the declared encoder board, then rescan.",
        })

    lanes = evidence["config_lanes"]
    if lanes.get("counts", {}).get("blocked"):
        blockers.append({
            "code": "config_lane_blocked",
            "summary": "One or more Chuck-owned config lanes are blocked.",
            "evidence": lanes,
            "next_action": "Open Chuck lane previews and fix the blocked config path before applying.",
        })
    elif lanes.get("status") != "ready":
        warnings.append({
            "code": "config_lanes_incomplete",
            "summary": "One or more Chuck-owned config lanes are missing or not ready.",
            "evidence": lanes,
            "next_action": "Use Preview All in Chuck to see which emulator lanes need setup.",
        })

    configure_all = evidence["configure_all_preview"]
    if configure_all.get("status") == "blocked":
        warnings.append({
            "code": "configure_all_preview_blocked",
            "summary": configure_all.get("summary"),
            "evidence": configure_all,
            "next_action": "Resolve the mapping or game-context issue before previewing all Chuck config targets.",
        })

    game_context = evidence["current_game_context"]
    if not game_context.get("fresh"):
        warnings.append({
            "code": "game_context_missing",
            "summary": "No fresh current game context is available.",
            "evidence": game_context,
            "next_action": "Launch or select a game before saving game-specific control overrides.",
        })

    # Appended last on purpose: marry drift should be visible, but it must not
    # outrank Chuck's own input warnings in the strip headline or diagnosis.
    binding = evidence["cabinet_binding"]
    if "input_attestation_drift" in (binding.get("blocker_codes") or []):
        warnings.append({
            "code": "input_attestation_drift",
            "summary": binding.get("summary"),
            "evidence": binding,
            "next_action": "Open LED Blinky's marry pass to re-attest the changed controls.",
        })

    return {"blockers": blockers, "warnings": warnings}


def _control_proof(evidence: Dict[str, Any], blockers: List[Dict[str, Any]]) -> Dict[str, Any]:
    blocker_codes = {item.get("code") for item in blockers}
    controls = evidence["controls_json"]
    live = evidence["live_board_detection"]
    declarations = evidence["declared_encoder_state"]
    lanes = evidence["config_lanes"]
    game_context = evidence["current_game_context"]
    input_test = evidence["last_input_test_result"]
    live_needs_declaration = bool(
        live.get("detected")
        and live.get("requires_operator_declaration")
        and not declarations.get("declarations")
    )

    if "controls_json_not_ready" in blocker_codes:
        verdict = "Needs Mapping"
    elif live.get("status") == "blocked":
        verdict = "Scanner Unavailable"
    elif live_needs_declaration:
        verdict = "Board Declaration Required"
    elif "board_not_detected" in blocker_codes or not live.get("detected"):
        verdict = "Board Not Detected"
    elif lanes.get("status") != "ready":
        verdict = "Config Not Ready"
    elif not game_context.get("fresh"):
        verdict = "Game Context Missing"
    elif controls.get("status") == "ready" and live.get("detected"):
        verdict = "Controls Ready"
    else:
        verdict = "Needs Mapping"

    return {
        "verdict": verdict,
        "input_test_status": input_test.get("status"),
        "voice_writes_allowed": False,
        "preview_fixes_only": True,
    }


def build_chuck_readiness(
    drive_root: Path,
    *,
    latest_input_event: Any = None,
) -> Dict[str, Any]:
    """Return Chuck's cabinet-control readiness verdict."""

    catalog = load_encoder_catalog()
    live_detection = _detect_live_boards()
    cabinet_snapshot = build_chuck_cabinet_snapshot(
        drive_root,
        live_boards=live_detection.get("boards") or [],
    )
    controls = _read_controls_health(drive_root)
    declared_encoder_state = read_chuck_encoder_declarations(drive_root)
    declaration_entries = declared_encoder_state.get("declarations") or []
    evidence: Dict[str, Any] = {
        "encoder_catalog": catalog,
        "live_board_detection": live_detection,
        "declared_encoder_state": declared_encoder_state,
        "controls_json": controls,
        "saved_board_catalog": _saved_board_catalog_status(
            controls, catalog, declaration_entries
        ),
        "active_vicky_actor": _active_actor(drive_root),
        "current_game_context": resolve_game_context(drive_root),
        "config_lanes": _lane_previews(drive_root),
        "configure_all_preview": _configure_all_status(drive_root),
        "last_input_test_result": _input_test_result(latest_input_event),
        "recent_chuck_errors": [],
        "owner_boundary": OWNER_BOUNDARY,
        "cabinet_snapshot": cabinet_snapshot,
        "cabinet_binding": _cabinet_binding_summary(drive_root),
    }

    issues = _build_blockers_and_warnings(evidence)
    blockers = issues["blockers"]
    warnings = issues["warnings"]
    snapshot_codes = {item.get("code") for item in blockers}
    snapshot_authoritative: List[Dict[str, Any]] = []
    # A missing live board is already classified below as needs_setup (or as a
    # degraded scanner when inventory itself is unavailable).  The canonical
    # snapshot deliberately lists every consequence of that missing board, but
    # promoting those derivative facts to hard blockers would erase the more
    # useful operator diagnosis.  Reconciliation blockers become authoritative
    # only once there is a live board to reconcile against.
    snapshot_blockers = (
        cabinet_snapshot.get("blockers", [])
        if cabinet_snapshot.get("board")
        else []
    )
    for snapshot_blocker in snapshot_blockers:
        code = str(snapshot_blocker.get("code") or "cabinet_snapshot_blocked")
        if code in snapshot_codes:
            continue
        snapshot_authoritative.append({
            "code": code,
            "summary": snapshot_blocker.get("detail") or "Chuck cabinet evidence is not ready.",
            "evidence": cabinet_snapshot,
            "next_action": "Run Chuck's control setup and accept a fresh input proof for the connected board.",
        })
        snapshot_codes.add(code)
    # When a live board exists, hardware/mapping reconciliation is the first
    # thing the operator must fix. Lane health is secondary until that source
    # evidence is trustworthy.
    blockers = snapshot_authoritative + blockers
    evidence["control_proof"] = _control_proof(evidence, blockers)

    if blockers:
        status = "blocked"
        summary = blockers[0]["summary"]
        next_action = blockers[0]["next_action"]
    elif any(item.get("code") == "board_declaration_required" for item in warnings):
        status = "needs_setup"
        summary = "Chuck sees an encoder candidate, but it needs operator declaration before controls can be trusted."
        next_action = "Declare the detected board in Cabinet Control Status, then rerun Test controls."
    elif evidence["live_board_detection"].get("status") == "needs_setup":
        status = "needs_setup"
        summary = "Chuck needs an encoder board scan or declaration before controls can be trusted."
        next_action = "Connect the encoder board, then run Test controls in Chuck."
    elif warnings:
        status = "degraded"
        summary = warnings[0]["summary"]
        next_action = warnings[0]["next_action"]
    else:
        status = "ready"
        summary = "Chuck controls are ready from local cabinet evidence."
        next_action = "No action needed."

    return {
        "status": status,
        "summary": summary,
        "blockers": blockers,
        "warnings": warnings,
        "evidence": evidence,
        "next_action": next_action,
        "owner_panel": OWNER_PANEL,
        "timestamp": _now_iso(),
    }


def diagnose_chuck_readiness(readiness: Dict[str, Any]) -> Dict[str, Any]:
    """Select one issue and one safe next action from a readiness payload."""

    issue = None
    for candidate in readiness.get("blockers", []):
        issue = {**candidate, "severity": "blocker"}
        break
    if issue is None:
        for candidate in readiness.get("warnings", []):
            issue = {**candidate, "severity": "warning"}
            break

    if issue is None:
        issue = {
            "code": "controls_ready",
            "severity": "info",
            "summary": "No blocking Chuck control issue is present in local evidence.",
            "evidence": readiness.get("evidence", {}).get("control_proof", {}),
            "next_action": "Run Test controls if you want fresh physical proof.",
        }

    return {
        "status": readiness.get("status"),
        "issue": issue,
        "evidence": issue.get("evidence"),
        "owner_panel": OWNER_PANEL,
        "next_action": issue.get("next_action"),
        "timestamp": _now_iso(),
    }
