"""Registry-backed encoder-board candidate matching for Controller Chuck."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


REGISTRY_PATH = Path(__file__).resolve().parents[1] / "configs" / "encoder_boards.json"
UNKNOWN_FALLBACK_ID = "unknown_arcade_encoder_fallback"


def _clean_hex(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).lower().replace("0x", "").strip()
    if not text or text == "unknown":
        return None
    try:
        return f"{int(text, 16):04x}"
    except Exception:
        return None


def normalize_vid_pid(vid: Any = None, pid: Any = None, vid_pid: Any = None) -> Optional[str]:
    if vid_pid:
        text = str(vid_pid).lower().replace("0x", "").strip()
        if ":" in text:
            left, right = text.split(":", 1)
            return normalize_vid_pid(left, right)
    vid_clean = _clean_hex(vid)
    pid_clean = _clean_hex(pid)
    if vid_clean and pid_clean:
        return f"{vid_clean}:{pid_clean}"
    return None


@lru_cache(maxsize=1)
def load_encoder_board_registry() -> Dict[str, Any]:
    with REGISTRY_PATH.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    payload.setdefault("profiles", [])
    return payload


def encoder_board_profiles() -> List[Dict[str, Any]]:
    return list(load_encoder_board_registry().get("profiles", []))


def get_encoder_board_profile(profile_id: str) -> Optional[Dict[str, Any]]:
    for profile in encoder_board_profiles():
        if profile.get("id") == profile_id:
            return profile
    return None


def build_evidence(source: Dict[str, Any]) -> Dict[str, Any]:
    descriptor = source.get("usb_descriptor") or source.get("raw_descriptor") or {}
    vid_pid = normalize_vid_pid(
        source.get("vid") or descriptor.get("vid"),
        source.get("pid") or descriptor.get("pid"),
        source.get("vid_pid") or descriptor.get("vid_pid"),
    )
    return {
        "vid": source.get("vid") or descriptor.get("vid"),
        "pid": source.get("pid") or descriptor.get("pid"),
        "vid_pid": vid_pid,
        "hardware_id": source.get("hardware_id") or source.get("device_id"),
        "device_instance_id": source.get("device_instance_id") or source.get("device_id"),
        "product_string": (
            source.get("product_string")
            or source.get("product")
            or descriptor.get("product_string")
        ),
        "manufacturer_string": (
            source.get("manufacturer_string")
            or source.get("manufacturer")
            or descriptor.get("manufacturer_string")
        ),
        "windows_descriptor": (
            source.get("windows_descriptor")
            or descriptor.get("windows_descriptor")
            or descriptor.get("product_string")
        ),
        "interface_guid": source.get("interface_guid"),
        "serial_or_path": source.get("path") or source.get("raw_path"),
        "usb_personality": source.get("usb_personality") or source.get("interface"),
        "controller_name": source.get("controller_name") or source.get("name") or source.get("board_name"),
        "joystick_index": source.get("joystick_index"),
        "xinput_interfaces": source.get("xinput_interfaces") or [],
        "raw_device_ids": source.get("raw_device_ids") or descriptor.get("raw_device_ids") or [],
        "detection_source": source.get("detection_source") or source.get("source"),
        "parent_hub": source.get("parent_hub"),
        "xinput_nodes": source.get("xinput_nodes"),
    }


def match_encoder_board_candidates(source: Dict[str, Any], include_fallback: bool = False) -> List[Dict[str, Any]]:
    evidence = build_evidence(source)
    candidates: List[Dict[str, Any]] = []
    for profile in encoder_board_profiles():
        if profile.get("id") == UNKNOWN_FALLBACK_ID:
            continue
        candidate = _match_profile(profile, evidence, source)
        if candidate:
            candidates.append(candidate)

    candidates.sort(key=lambda entry: entry.get("confidence", 0), reverse=True)
    if include_fallback and not candidates:
        fallback = get_encoder_board_profile(UNKNOWN_FALLBACK_ID)
        if fallback:
            candidates.append(_candidate_from_profile(fallback, evidence, 0.25, ["unknown_fallback"]))
    return candidates


def attach_board_candidates(board: Dict[str, Any]) -> Dict[str, Any]:
    enriched = dict(board)
    candidates = match_encoder_board_candidates(enriched, include_fallback=True)
    enriched["board_candidates"] = candidates
    selected = select_primary_authority(candidates)
    if selected:
        enriched["selected_authority"] = selected
        enriched["registry_id"] = selected.get("registry_id")
        enriched["board_class"] = selected.get("board_class")
        enriched["authority_status"] = selected.get("authority_status")
        enriched["cabinet_authoritative"] = selected.get("cabinet_authoritative")
        enriched["arcade_stick_authoritative"] = selected.get("arcade_stick_authoritative")
        enriched["requires_operator_declaration"] = selected.get("requires_operator_declaration")
    return enriched


def attach_candidates_to_boards(boards: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [attach_board_candidates(board) for board in boards]


def build_board_candidates(
    arcade_boards: Iterable[Dict[str, Any]],
    raw_devices: Optional[Iterable[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []
    seen = set()
    sources: List[tuple[Dict[str, Any], bool]] = []
    sources.extend((source, True) for source in list(arcade_boards or []))
    for source in list(raw_devices or []):
        suggested_role = str(source.get("suggested_role") or "").lower()
        controller_domain = str(source.get("controller_domain") or "").lower()
        device_type = str(source.get("type") or "").lower()
        include_fallback = bool(
            suggested_role == "arcade_encoder"
            or controller_domain == "controller_chuck"
            or device_type in {"arcade_board", "keyboard_encoder"}
            or source.get("chuck_declaration")
            or source.get("requires_operator_declaration") is True
        )
        sources.append((source, include_fallback))

    for source, include_fallback in sources:
        for candidate in match_encoder_board_candidates(source, include_fallback=include_fallback):
            key = (
                candidate.get("registry_id"),
                candidate.get("evidence", {}).get("vid_pid"),
                candidate.get("evidence", {}).get("parent_hub"),
                candidate.get("evidence", {}).get("device_instance_id"),
            )
            if key in seen:
                continue
            seen.add(key)
            candidates.append(candidate)
    candidates.sort(key=lambda entry: entry.get("confidence", 0), reverse=True)
    return candidates


def select_primary_authority(candidates: Iterable[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    sorted_candidates = sorted(
        list(candidates or []),
        key=lambda entry: entry.get("confidence", 0),
        reverse=True,
    )
    for candidate in sorted_candidates:
        if candidate.get("authority_status") == "cabinet_authoritative":
            return candidate
    for candidate in sorted_candidates:
        if candidate.get("authority_status") == "arcade_stick_authoritative":
            return candidate
    return sorted_candidates[0] if sorted_candidates else None


def _match_profile(
    profile: Dict[str, Any],
    evidence: Dict[str, Any],
    source: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    matches: List[str] = []
    confidence = 0.0

    topology_confidence = _match_topology(profile, evidence)
    if topology_confidence is not None:
        matches.append("topology")
        confidence = max(confidence, topology_confidence)

    vid_pid = evidence.get("vid_pid")
    if vid_pid and vid_pid in _known_vid_pid_patterns(profile):
        matches.append("vid_pid")
        confidence = max(confidence, float(profile.get("confidence_rules", {}).get("vid_pid", 0.6)))

    token_confidence = _match_tokens(profile, evidence)
    if token_confidence:
        matches.append("token")
        confidence = max(confidence, token_confidence)

    if not matches:
        return None

    return _candidate_from_profile(profile, evidence, confidence, matches)


def _match_topology(profile: Dict[str, Any], evidence: Dict[str, Any]) -> Optional[float]:
    interfaces = evidence.get("xinput_interfaces") or []
    interface_count = len(interfaces)
    vid_pid = evidence.get("vid_pid")
    for rule in profile.get("topology_rules") or []:
        if rule.get("type") != "xinput_interface_count":
            continue
        rule_vids = {
            str(value).lower()
            for value in rule.get("vid_pid_patterns", [])
            if str(value).upper() != "UNKNOWN"
        }
        if rule_vids and vid_pid not in rule_vids:
            continue
        required_source = rule.get("detection_source")
        if required_source and evidence.get("detection_source") != required_source:
            continue
        if "interfaces_exact" in rule and interface_count != int(rule["interfaces_exact"]):
            continue
        if "interfaces_min" in rule and interface_count < int(rule["interfaces_min"]):
            continue
        return float(profile.get("confidence_rules", {}).get("topology_match", 0.98))
    return None


def _match_tokens(profile: Dict[str, Any], evidence: Dict[str, Any]) -> float:
    haystack = " ".join(
        str(evidence.get(field) or "")
        for field in (
            "hardware_id",
            "device_instance_id",
            "product_string",
            "manufacturer_string",
            "windows_descriptor",
            "controller_name",
        )
    ).lower()
    if not haystack.strip():
        return 0.0
    rules = profile.get("confidence_rules", {})
    best = 0.0
    token_sets = (
        ("name_tokens", float(rules.get("name_token", 0.7))),
        ("manufacturer_tokens", float(rules.get("manufacturer_token", 0.72))),
        ("product_tokens", float(rules.get("product_token", rules.get("name_token", 0.7)))),
        ("hardware_id_patterns", float(rules.get("hardware_id", 0.72))),
    )
    for field, score in token_sets:
        for token in profile.get(field) or []:
            normalized = str(token).strip().lower()
            if normalized and normalized != "unknown" and normalized in haystack:
                best = max(best, score)
    return best


def _known_vid_pid_patterns(profile: Dict[str, Any]) -> set:
    values = set()
    for item in profile.get("vid_pid_patterns") or []:
        text = str(item).lower().strip()
        if text and text != "unknown":
            normalized = normalize_vid_pid(vid_pid=text)
            if normalized:
                values.add(normalized)
    return values


def _candidate_from_profile(
    profile: Dict[str, Any],
    evidence: Dict[str, Any],
    confidence: float,
    matched_rules: List[str],
) -> Dict[str, Any]:
    authority_status = _authority_status(profile, matched_rules)
    return {
        "registry_id": profile.get("id"),
        "family": profile.get("family"),
        "model": profile.get("model"),
        "board_class": profile.get("board_class"),
        "players_supported": profile.get("players_supported"),
        "confidence": round(float(confidence), 3),
        "evidence": evidence,
        "matched_rules": matched_rules,
        "authority_status": authority_status,
        "cabinet_authoritative": profile.get("cabinet_authoritative"),
        "arcade_stick_authoritative": profile.get("arcade_stick_authoritative"),
        "requires_operator_declaration": bool(profile.get("operator_declaration_required")),
        "raw_descriptor_details": {
            "vid": evidence.get("vid"),
            "pid": evidence.get("pid"),
            "vid_pid": evidence.get("vid_pid"),
            "windows_descriptor": evidence.get("windows_descriptor"),
            "product_string": evidence.get("product_string"),
            "manufacturer_string": evidence.get("manufacturer_string"),
            "hardware_id": evidence.get("hardware_id"),
            "device_instance_id": evidence.get("device_instance_id"),
            "interface_guid": evidence.get("interface_guid"),
            "serial_or_path": evidence.get("serial_or_path"),
            "joystick_index": evidence.get("joystick_index"),
        },
    }


def _authority_status(profile: Dict[str, Any], matched_rules: List[str]) -> str:
    cabinet = str(profile.get("cabinet_authoritative") or "").lower()
    arcade_stick = str(profile.get("arcade_stick_authoritative") or "").lower()
    if cabinet == "automatic_when_topology_matches" and "topology" in matched_rules:
        return "cabinet_authoritative"
    if cabinet in {"automatic", "true"}:
        return "cabinet_authoritative"
    if arcade_stick == "automatic":
        return "arcade_stick_authoritative"
    if profile.get("operator_declaration_required"):
        return "declaration_required"
    if profile.get("board_class") == "unknown_hid":
        return "unknown_hid"
    return "detected"


def board_type_for_candidate(candidate: Optional[Dict[str, Any]]) -> Optional[str]:
    if not candidate:
        return None
    registry_id = candidate.get("registry_id")
    if registry_id == "pactotech_2000t":
        return "Pacto_2000T"
    if registry_id == "pactotech_4000t":
        return "Pacto_4000T"
    model = str(candidate.get("model") or "").replace(" ", "_")
    return re.sub(r"[^A-Za-z0-9_]+", "", model) or None
