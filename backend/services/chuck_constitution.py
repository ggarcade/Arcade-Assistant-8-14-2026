"""Deterministic Controller Chuck conversation rules.

Chuck owns arcade cabinet controls: encoder boards, cabinet mappings, and
arcade emulator control lanes. This module keeps routing, templates, and write
authority in auditable Python instead of relying only on prompt text.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any, Dict, List, Optional


VALID_MODES = {"chat", "voice"}
VALID_SESSION_AUDIENCES = {"master_prep", "customer"}
WRITE_ACTIONS = {"apply", "restore", "reset"}
CHUCK_NATIVE_CONFIG_PATTERNS = [
    r"\bmame(?:\s+gamepad)?\b",
    r"\bmame_gamepad\b",
    r"\bmodel\s*2\b",
    r"\bmodel2\b",
    r"\bsupermodel\b",
    r"\bmodel\s*3\b",
    r"\bretroarch[-\s]+arcade\b",
    r"\b(?:sega\s+)?naomi\b",
    r"\b(?:sammy\s+)?atomiswave\b",
    r"\b(?:snk\s+)?neo\s+geo\s+(?:aes|mvs)\b",
]
CHUCK_CONFIG_WORD_PATTERN = r"\b(?:config|configure|mapping|map|controls?|buttons?|joysticks?|inputs?|status|preview|apply|revert)\b"


@dataclass(frozen=True)
class ChuckCapabilityFault(Exception):
    code: str
    message: str
    status_code: int = 403
    template_key: str = "backend_rejected_voice_write"

    def __str__(self) -> str:
        return self.message


def normalize_mode(value: Optional[str], *, diagnosis_mode: bool = False) -> str:
    text = str(value or "").strip().lower()
    if text in VALID_MODES:
        return text
    return "voice" if diagnosis_mode else "chat"


def normalize_session_audience(value: Optional[str]) -> str:
    text = str(value or "").strip().lower().replace("-", "_")
    return text if text in VALID_SESSION_AUDIENCES else "customer"


def _read_actions() -> Dict[str, Dict[str, Any]]:
    return {
        "read": {
            "write": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
        "preview": {
            "write": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
    }


def _mapping_actions() -> Dict[str, Dict[str, Any]]:
    return {
        "preview": {
            "write": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
        "apply": {
            "write": True,
            "modeAllowed": ["chat"],
            "requiresConfirmation": True,
        },
        "reset": {
            "write": True,
            "modeAllowed": ["chat"],
            "requiresConfirmation": True,
        },
    }


def _configure_all_actions() -> Dict[str, Dict[str, Any]]:
    return {
        "preview": {
            "write": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
        "apply": {
            "write": True,
            "modeAllowed": ["chat"],
            "requiresConfirmation": True,
        },
    }


def _override_actions() -> Dict[str, Dict[str, Any]]:
    return {
        "preview": {
            "write": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
        "apply": {
            "write": True,
            "modeAllowed": ["chat"],
            "requiresConfirmation": True,
        },
        "delete": {
            "write": True,
            "modeAllowed": ["chat"],
            "requiresConfirmation": True,
        },
        "remove": {
            "write": True,
            "modeAllowed": ["chat"],
            "requiresConfirmation": True,
        },
    }


def _input_test_actions() -> Dict[str, Dict[str, Any]]:
    return {
        "start": {
            "write": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
        "cancel": {
            "write": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
    }


CHUCK_READABLE_LANES = [
    ("mame", "MAME arcade controls"),
    ("mame_gamepad", "MAME gamepad arcade controls"),
    ("model2", "Sega Model 2 arcade controls"),
    ("supermodel", "Supermodel Model 3 arcade controls"),
    ("retroarch_arcade", "RetroArch-Arcade panel input for Chuck-owned arcade platforms"),
]


CHUCK_CAPABILITY_REGISTRY: Dict[str, Dict[str, Any]] = {
    "controls.cabinet_mapping_global": {
        "capabilityId": "controls.cabinet_mapping_global",
        "name": "Global cabinet controls.json mapping",
        "access": "writable",
        "ownerGem": "Chuck",
        "routeOwner": "controller_mapping_routes",
        "targetHint": "config/mappings/controls.json",
        "safetyStatus": "preview_then_chat_confirm",
        "actions": _mapping_actions(),
    },
    "controls.cabinet_mapping": {
        "capabilityId": "controls.cabinet_mapping",
        "aliasOf": "controls.cabinet_mapping_global",
        "name": "Cabinet mapping preview",
        "access": "writable",
        "ownerGem": "Chuck",
        "routeOwner": "controller_mapping_routes",
        "targetHint": "config/mappings/controls.json",
        "safetyStatus": "preview_then_chat_confirm",
        "actions": _mapping_actions(),
    },
    "controls.configure_all": {
        "capabilityId": "controls.configure_all",
        "name": "Render all Chuck-owned arcade emulator targets",
        "access": "writable",
        "ownerGem": "Chuck",
        "routeOwner": "chuck_appliance_mapping",
        # Configure-all covers the four native renderers. RetroArch-Arcade is a
        # separate guarded preview/apply lane because it publishes launch overrides.
        "targetHint": "mame, mame_gamepad, model2, supermodel",
        "safetyStatus": "preview_then_chat_confirm_backup_atomic_readback",
        "actions": _configure_all_actions(),
    },
    "controls.profile_game_override": {
        "capabilityId": "controls.profile_game_override",
        "name": "Profile/game Chuck logical remap override",
        "access": "writable",
        "ownerGem": "Chuck",
        "routeOwner": "chuck_appliance_mapping",
        "targetHint": "panels.controller_chuck overrides plus Chuck-owned emulator configs",
        "safetyStatus": "preview_then_chat_confirm_no_controls_json_mutation",
        "actions": _override_actions(),
    },
    "controls.input_test": {
        "capabilityId": "controls.input_test",
        "name": "Read-only cabinet input diagnostic test",
        "access": "readable",
        "ownerGem": "Chuck",
        "routeOwner": "controller_chuck_panel_local",
        "targetHint": "live cabinet input detector",
        "safetyStatus": "read_only_guided_diagnostic_no_config_writes",
        "actions": _input_test_actions(),
    },
}

for lane_id, lane_name in CHUCK_READABLE_LANES:
    CHUCK_CAPABILITY_REGISTRY[lane_id] = {
        "capabilityId": lane_id,
        "name": lane_name,
        "access": "readable",
        "ownerGem": "Chuck",
        "routeOwner": "chuck_controller_config_preview",
        "targetHint": "Chuck-owned arcade emulator controller config lane",
        "safetyStatus": "read_preview_only_from_voice",
        "actions": _read_actions(),
    }

for capability_id, target_gem, name in [
    ("led.blinky", "Blinky", "LED and button lighting"),
    ("launchbox.lora", "LoRa", "LaunchBox library and platform routing"),
    ("lightguns.gunner", "Gunner", "Light gun setup and calibration"),
    ("handheld_gamepad.wiz", "Wiz", "Handheld or console gamepad emulator config"),
    ("system_health.doc", "Doc", "System health and cross-cabinet diagnostics"),
    ("score.sam", "Sam", "Scores, leaderboards, and score announcements"),
    ("voice_identity.vicky", "Vicky", "Voice identity and speech behavior"),
]:
    CHUCK_CAPABILITY_REGISTRY[capability_id] = {
        "capabilityId": capability_id,
        "name": name,
        "access": "route_only",
        "ownerGem": target_gem,
        "routeOwner": target_gem,
        "safetyStatus": "not_chuck_writable",
        "actions": {},
    }


CHUCK_TEMPLATE_LIBRARY: Dict[str, Dict[str, Dict[str, str]]] = {
    "capability_discovery": {
        "chat": {
            "master_prep": "I handle cabinet controls: encoder detection, input learn, controls.json preview/apply, cascade status, and proven arcade emulator control previews including the separate RetroArch-Arcade lane.",
            "customer": "I help with the cabinet controls: encoder boards, button mapping, and arcade control previews.",
        },
        "voice": {
            "master_prep": "I can diagnose Chuck-owned cabinet controls here. Switch to chat for previews that can lead to writes.",
            "customer": "I can talk through cabinet control problems here. Switch to chat before anything gets changed.",
        },
    },
    "preview_ready": {
        "chat": {
            "master_prep": "Preview is ready. Review the diff and validation before applying.",
            "customer": "The preview is ready. Check it before you apply the change.",
        },
        "voice": {
            "master_prep": "Preview can be staged in chat. Switch to chat to review it.",
            "customer": "Switch to chat and I will show the preview there.",
        },
    },
    "apply_success": {
        "chat": {
            "master_prep": "Applied. Chuck wrote the reviewed cabinet-control change and kept the backup path available.",
            "customer": "Applied. The cabinet-control change was saved, and a backup is available.",
        },
        "voice": {
            "master_prep": "Applied from chat. The backup is available.",
            "customer": "Applied from chat, and a backup is available.",
        },
    },
    "backend_rejected_voice_write": {
        "chat": {
            "master_prep": "Voice mode cannot perform that write. Switch to chat to confirm the Chuck action.",
            "customer": "Voice mode cannot make that change. Switch to chat to confirm it.",
        },
        "voice": {
            "master_prep": "Voice mode cannot perform that write. Switch to chat to confirm the Chuck action.",
            "customer": "Voice mode cannot make that change. Switch to chat to confirm it.",
        },
    },
    "voice_mode_write_request": {
        "chat": {
            "master_prep": "The write path is chat-only after preview and confirmation.",
            "customer": "That change happens in chat after you review the preview.",
        },
        "voice": {
            "master_prep": "Switch to chat and I will stage the Chuck preview before any write.",
            "customer": "Switch to chat and I will show the preview before anything changes.",
        },
    },
    "no_encoder_board_detected": {
        "chat": {
            "master_prep": "No live encoder board is detected. Check USB, power, device permissions, then rescan hardware before mapping.",
            "customer": "I do not see the cabinet encoder board. Check the USB connection, then scan again.",
        },
        "voice": {
            "master_prep": "No live encoder board is detected. Check USB and rescan.",
            "customer": "I do not see the encoder board. Check USB and scan again.",
        },
    },
    "saved_mapping_live_board_mismatch": {
        "chat": {
            "master_prep": "The saved mapping does not match the live board. Preview the mapping before applying so the wrong encoder is not written.",
            "customer": "The saved mapping and live board do not match. Preview before applying anything.",
        },
        "voice": {
            "master_prep": "Saved mapping and live board do not match. Switch to chat for the preview.",
            "customer": "The saved mapping does not match this board. Switch to chat before changing it.",
        },
    },
    "wrong_controller_captured": {
        "chat": {
            "master_prep": "That input came from a different controller. Clear the capture, focus the cabinet encoder, then learn the control again.",
            "customer": "That input came from another controller. Try again using the cabinet controls.",
        },
        "voice": {
            "master_prep": "Wrong controller captured. Re-run learn mode from the cabinet encoder.",
            "customer": "That was another controller. Try again on the cabinet controls.",
        },
    },
    "handoff_blinky": {
        "chat": {
            "master_prep": "That is Blinky's LED lane. I will hand off the cabinet context for lighting work.",
            "customer": "That belongs with Blinky for LED lighting.",
        },
        "voice": {
            "master_prep": "That is Blinky's lane for LEDs.",
            "customer": "That belongs with Blinky.",
        },
    },
    "handoff_lora": {
        "chat": {
            "master_prep": "That is LoRa's LaunchBox lane. I will hand off the platform or launch context.",
            "customer": "That belongs with LoRa for LaunchBox setup.",
        },
        "voice": {
            "master_prep": "That is LoRa's LaunchBox lane.",
            "customer": "That belongs with LoRa.",
        },
    },
    "handoff_gunner": {
        "chat": {
            "master_prep": "That is Gunner's light-gun lane. I will hand off the calibration context.",
            "customer": "That belongs with Gunner for light guns.",
        },
        "voice": {
            "master_prep": "That is Gunner's light-gun lane.",
            "customer": "That belongs with Gunner.",
        },
    },
    "handoff_wiz": {
        "chat": {
            "master_prep": "That is Wiz's handheld/gamepad emulator lane. I will hand off the emulator config context.",
            "customer": "That belongs with Wiz for gamepad emulator setup.",
        },
        "voice": {
            "master_prep": "That is Wiz's gamepad emulator lane.",
            "customer": "That belongs with Wiz.",
        },
    },
    "handoff_doc": {
        "chat": {
            "master_prep": "That is Doc's system-health lane. I will hand off the diagnostic context.",
            "customer": "That belongs with Doc for system health.",
        },
        "voice": {
            "master_prep": "That is Doc's system-health lane.",
            "customer": "That belongs with Doc.",
        },
    },
    "handoff_sam": {
        "chat": {
            "master_prep": "That is Sam's scoring lane. I will hand off the score context.",
            "customer": "That belongs with Sam for scores.",
        },
        "voice": {
            "master_prep": "That is Sam's scoring lane.",
            "customer": "That belongs with Sam.",
        },
    },
    "handoff_vicky": {
        "chat": {
            "master_prep": "That is Vicky's voice-identity lane. I will hand off the speech context.",
            "customer": "That belongs with Vicky for voice settings.",
        },
        "voice": {
            "master_prep": "That is Vicky's voice-identity lane.",
            "customer": "That belongs with Vicky.",
        },
    },
}


ROUTING_TRIGGERS: List[Dict[str, Any]] = [
    {
        "targetGem": "Blinky",
        "reason": "led_lighting",
        "template": "handoff_blinky",
        "patterns": [r"\bleds?\b", r"\blighting\b", r"\blit buttons?\b", r"\bbutton lights?\b"],
    },
    {
        "targetGem": "Gunner",
        "reason": "light_gun",
        "template": "handoff_gunner",
        "patterns": [
            r"\blight\s*guns?\b",
            r"\bsinden\b",
            r"\baimtrak\b",
            r"\bguns?\s+(?:aim|calibrat|track)",
            r"\bdemul\b",
            r"\bflycast\b",
            r"\b(?:naomi|atomiswave)\b.*\b(?:guns?|light\s*guns?|sinden|aimtrak|calibrat(?:e|ion)?|aim|track|trigger|shoot(?:er|ing))\b",
            r"\b(?:guns?|light\s*guns?|sinden|aimtrak|calibrat(?:e|ion)?|aim|track|trigger|shoot(?:er|ing))\b.*\b(?:naomi|atomiswave)\b",
        ],
    },
    {
        "targetGem": "Wiz",
        "reason": "handheld_gamepad_emulator",
        "template": "handoff_wiz",
        "patterns": [
            r"\bpcsx2\b",
            r"\bretroarch\b",
            r"\bdolphin\b",
            r"\bcemu\b",
            r"\brpcs3\b",
            r"\bppsspp\b",
            r"\byuzu\b",
            r"\bxenia\b",
            r"\bvita3k\b",
            r"\bgamepads?\b",
            r"\bhandheld\b",
            r"\bconsole emulator\b",
        ],
    },
    {
        "targetGem": "LoRa",
        "reason": "launchbox_platform_routing",
        "template": "handoff_lora",
        "patterns": [r"\blaunchbox\b", r"\bplatform\s+xml\b", r"\blibrary\b", r"\bgame launch"],
    },
    {
        "targetGem": "Doc",
        "reason": "system_health",
        "template": "handoff_doc",
        "patterns": [r"\bsystem health\b", r"\bcabinet health\b", r"\bdisk\b", r"\bdrive\b", r"\blogs?\b"],
    },
    {
        "targetGem": "Sam",
        "reason": "score",
        "template": "handoff_sam",
        "patterns": [r"\bscores?\b", r"\bleaderboards?\b", r"\btournaments?\b", r"\bhigh score\b"],
    },
    {
        "targetGem": "Vicky",
        "reason": "voice_identity",
        "template": "handoff_vicky",
        "patterns": [r"\bvoice identity\b", r"\btts\b", r"\bspeech voice\b", r"\bvoice profile\b"],
    },
]


def _looks_like_native_chuck_config_ask(haystack: str) -> bool:
    if not re.search(CHUCK_CONFIG_WORD_PATTERN, haystack, flags=re.IGNORECASE):
        return False
    return any(re.search(pattern, haystack, flags=re.IGNORECASE) for pattern in CHUCK_NATIVE_CONFIG_PATTERNS)


def resolve_template(
    situation: str,
    *,
    mode: str = "chat",
    session_audience: str = "customer",
) -> str:
    normalized_mode = normalize_mode(mode)
    audience = normalize_session_audience(session_audience)
    return CHUCK_TEMPLATE_LIBRARY[situation][normalized_mode][audience]


def route_for_text(
    text: str,
    *,
    mode: str = "chat",
    session_audience: str = "customer",
) -> Optional[Dict[str, str]]:
    haystack = str(text or "")
    # Chuck-owned native and RetroArch-Arcade asks stay with Chuck even when
    # generic words such as "gamepad" or "RetroArch" would otherwise route to Wiz.
    native_chuck_config_ask = _looks_like_native_chuck_config_ask(haystack)
    for trigger in ROUTING_TRIGGERS:
        if native_chuck_config_ask and trigger["targetGem"] == "Wiz":
            continue
        if any(re.search(pattern, haystack, flags=re.IGNORECASE) for pattern in trigger["patterns"]):
            return {
                "targetGem": trigger["targetGem"],
                "reason": trigger["reason"],
                "message": resolve_template(
                    trigger["template"],
                    mode=mode,
                    session_audience=session_audience,
                ),
            }
    return None


def capability_tier_summary() -> Dict[str, List[str]]:
    summary: Dict[str, List[str]] = {"writable": [], "readable": [], "route_only": []}
    for capability in CHUCK_CAPABILITY_REGISTRY.values():
        access = str(capability.get("access") or "unknown")
        capability_id = str(capability.get("capabilityId") or "")
        if capability_id and capability_id not in summary.setdefault(access, []):
            summary[access].append(capability_id)
    return {key: sorted(value) for key, value in summary.items()}


def capability_discovery_message(
    *,
    mode: str = "chat",
    session_audience: str = "customer",
) -> str:
    base = resolve_template(
        "capability_discovery",
        mode=mode,
        session_audience=session_audience,
    )
    tiers = capability_tier_summary()
    tier_text = "; ".join(
        f"{tier}: {', '.join(ids)}"
        for tier, ids in sorted(tiers.items())
        if ids
    )
    return f"{base} Registry: {tier_text}."


def detect_direct_template(
    text: str,
    *,
    mode: str = "chat",
    session_audience: str = "customer",
    has_prior_turns: bool = False,
) -> Optional[Dict[str, str]]:
    normalized_mode = normalize_mode(mode)
    stripped = str(text or "").strip().lower()
    if re.search(r"\bwhat can you do\b|\bwhat are you able to do\b|\bcapabilit(?:y|ies)\b", stripped):
        return {
            "situation": "capability_discovery",
            "message": capability_discovery_message(
                mode=normalized_mode,
                session_audience=session_audience,
            ),
        }
    input_test = _detect_input_test_action(stripped, mode=normalized_mode)
    if input_test:
        return input_test
    if normalized_mode == "voice" and re.search(r"\b(?:just\s+)?(?:fix|apply|write|change|restore|reset) (?:it|that|the mapping|the config)\b", stripped):
        return {
            "situation": "voice_mode_write_request",
            "message": resolve_template(
                "voice_mode_write_request",
                mode="voice",
                session_audience=session_audience,
            ),
        }
    if re.search(r"\bno encoder\b|\bboard not detected\b|\bcan't see (?:the )?board\b", stripped):
        return {
            "situation": "no_encoder_board_detected",
            "message": resolve_template(
                "no_encoder_board_detected",
                mode=normalized_mode,
                session_audience=session_audience,
            ),
        }
    return None


def _detect_input_test_action(stripped_text: str, *, mode: str) -> Optional[Dict[str, str]]:
    if mode != "voice":
        return None
    if not re.search(r"\b(?:test|check|diagnos(?:e|tic)|listen|watch)\b", stripped_text):
        return None
    if not re.search(r"\b(?:button|input|control|press|joystick|stick|start|coin|up|down|left|right)\b", stripped_text):
        return None

    player_match = re.search(r"\b(?:p|player)\s*([1-4])\b", stripped_text)
    player = player_match.group(1) if player_match else None
    expected_control_key: Optional[str] = None

    if player:
        button_match = re.search(r"\bbutton\s*([1-8])\b", stripped_text)
        if button_match:
            expected_control_key = f"p{player}.button{button_match.group(1)}"
        else:
            direction_match = re.search(r"\b(up|down|left|right)\b", stripped_text)
            if direction_match:
                expected_control_key = f"p{player}.{direction_match.group(1)}"
            elif re.search(r"\bstart\b", stripped_text):
                expected_control_key = f"p{player}.start"
            elif re.search(r"\bcoin\b", stripped_text):
                expected_control_key = f"p{player}.coin"

    payload: Dict[str, Any] = {}
    expected_label = ""
    if expected_control_key:
        expected_label = (
            expected_control_key
            .replace(".", " ")
            .replace("button", "Button ")
            .replace("p", "P", 1)
            .title()
            .replace("P1", "P1")
            .replace("P2", "P2")
            .replace("P3", "P3")
            .replace("P4", "P4")
        )
        payload = {
            "expected_control_key": expected_control_key,
            "expected_label": expected_label,
        }

    action = {
        "type": "chuck_capability_action",
        "capabilityId": "controls.input_test",
        "action": "start",
        "display": "Test cabinet input",
        "payload": payload,
    }
    spoken = (
        f"Listening. Press {expected_label} now."
        if expected_label
        else "Listening. Press any cabinet control now."
    )
    return {
        "situation": "input_test",
        "message": f"```action\n{json.dumps(action, indent=2)}\n```\n{spoken}",
    }


def enforce_capability_action(
    *,
    capability_id: str,
    action: str,
    mode: str = "chat",
    session_audience: str = "customer",
) -> None:
    normalized_mode = normalize_mode(mode)
    audience = normalize_session_audience(session_audience)
    capability = CHUCK_CAPABILITY_REGISTRY.get(str(capability_id or "").strip())
    normalized_action = str(action or "").strip().lower()

    if capability is None:
        raise ChuckCapabilityFault(
            code="unknown_capability",
            message=f"Chuck does not own capability '{capability_id}'.",
        )

    action_spec = (capability.get("actions") or {}).get(normalized_action)
    is_write = normalized_action in WRITE_ACTIONS
    if action_spec is not None:
        is_write = bool(action_spec.get("write", is_write))

    if is_write and capability.get("access") != "writable":
        raise ChuckCapabilityFault(
            code="write_not_allowed_for_capability",
            message=f"Chuck cannot write capability '{capability_id}'.",
        )

    if normalized_mode == "voice" and is_write:
        raise ChuckCapabilityFault(
            code="voice_mode_write_rejected",
            message=resolve_template(
                "backend_rejected_voice_write",
                mode="voice",
                session_audience=audience,
            ),
        )

    if action_spec is None:
        raise ChuckCapabilityFault(
            code="unknown_capability_action",
            message=f"Action '{action}' is not registered for '{capability_id}'.",
        )

    allowed_modes = action_spec.get("modeAllowed") or ["chat"]
    if normalized_mode not in allowed_modes:
        raise ChuckCapabilityFault(
            code="mode_not_allowed_for_action",
            message=resolve_template(
                "voice_mode_write_request",
                mode=normalized_mode,
                session_audience=audience,
            ),
        )


def reject_voice_write(mode: Optional[str], action: str) -> None:
    if normalize_mode(mode) == "voice":
        raise ChuckCapabilityFault(
            code="voice_mode_write_rejected",
            message=f"Voice mode cannot perform '{action}'. Switch to chat to confirm.",
        )


def capability_registry_for_prompt() -> Dict[str, Any]:
    return {
        "modeRules": {
            "chat": "May preview and perform confirmed Chuck writes.",
            "voice": "Read and diagnose only; write requests must switch to chat.",
        },
        "sessionAudiences": {
            "master_prep": "More diagnostic detail for the builder/operator.",
            "customer": "Shorter, safer cabinet-user language.",
        },
        "capabilities": CHUCK_CAPABILITY_REGISTRY,
        "routingTriggers": [
            {
                "targetGem": trigger["targetGem"],
                "reason": trigger["reason"],
                "patterns": trigger["patterns"],
            }
            for trigger in ROUTING_TRIGGERS
        ],
    }
