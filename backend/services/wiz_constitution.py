"""Deterministic Wiz conversation rules and capability enforcement.

This module keeps the Flash-facing constitution out of prompt prose where it
can drift. The prompt still describes the rules, but backend routing and write
authority use these structures directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import re
from typing import Any, Dict, Iterable, List, Mapping, Optional


CAPABILITY_STATE_TTL_SECONDS = 300
RECENT_TURNS_LIMIT = 10
VALID_MODES = {"chat", "voice"}
VALID_SESSION_AUDIENCES = {"master_prep", "customer"}
WRITE_ACTIONS = {"apply", "restore"}
EXECUTABLE_CONFIG_ACTIONS = {"preview", "apply", "restore"}
WIZ_GAMEPAD_INPUT_TEST_CAPABILITY_ID = "gamepad.input_test"


def _wiz_chat_config_actions(
    *,
    requires_patch: bool = False,
    structured_route: bool = False,
    requires_preview_state: bool = False,
    requires_operator_arm: bool = False,
    restore_uses_latest_backup: bool = False,
) -> Dict[str, Dict[str, Any]]:
    preview: Dict[str, Any] = {
        "write": False,
        "modeAllowed": ["chat"],
        "requiresConfirmation": False,
    }
    apply: Dict[str, Any] = {
        "write": True,
        "modeAllowed": ["chat"],
        "requiresConfirmation": True,
    }
    restore: Dict[str, Any] = {
        "write": True,
        "modeAllowed": ["chat"],
        "requiresConfirmation": True,
    }
    if requires_patch:
        apply.update({"requiresPatch": True, "patchFormat": "flat_key_value"})
    if structured_route:
        preview["structuredRoute"] = True
        apply["structuredRoute"] = True
        restore["structuredRoute"] = True
    if requires_preview_state:
        apply["requiresPreviewState"] = True
        restore["requiresPreviewState"] = True
    if requires_operator_arm:
        apply["requiresOperatorArm"] = True
        restore["requiresOperatorArm"] = True
    if restore_uses_latest_backup:
        restore["restoreUsesLatestBackup"] = True
    return {"preview": preview, "apply": apply, "restore": restore}


GENERIC_PATCH_ACTIONS = _wiz_chat_config_actions(
    requires_patch=True,
    restore_uses_latest_backup=True,
)
STRUCTURED_ACTIONS = _wiz_chat_config_actions(
    structured_route=True,
    requires_preview_state=True,
)
CEMU_STRUCTURED_ACTIONS = _wiz_chat_config_actions(
    structured_route=True,
    requires_preview_state=True,
    requires_operator_arm=True,
)
INPUT_TEST_ACTIONS = {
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

GENERIC_PATCH_CAPABILITY_TO_EMULATOR = {
    "retroarch.cfg_autoconfig": "retroarch",
    "rpcs3.pad_yaml": "rpcs3",
    "redream.controller_cfg": "redream",
    "duckstation.controller_ini": "duckstation",
    "ppsspp.controls_ini": "ppsspp",
    "yuzu.controller_ini": "yuzu",
}

STRUCTURED_CAPABILITY_TO_EMULATOR = {
    "dolphin.gcpadnew": "dolphin",
    "cemu.controller_profile": "cemu",
}


@dataclass(frozen=True)
class WizCapabilityFault(Exception):
    code: str
    message: str
    status_code: int = 403
    template_key: str = "backend_rejected_voice_write"


def normalize_mode(value: Optional[str], *, diagnosis_mode: bool = False) -> str:
    text = str(value or "").strip().lower()
    if text in VALID_MODES:
        return text
    return "voice" if diagnosis_mode else "chat"


def normalize_session_audience(value: Optional[str]) -> str:
    text = str(value or "").strip().lower().replace("-", "_")
    return text if text in VALID_SESSION_AUDIENCES else "customer"


WIZ_CAPABILITY_REGISTRY: Dict[str, Dict[str, Any]] = {
    WIZ_GAMEPAD_INPUT_TEST_CAPABILITY_ID: {
        "capabilityId": WIZ_GAMEPAD_INPUT_TEST_CAPABILITY_ID,
        "name": "Guided gamepad input test",
        "tier": "diagnostic",
        "access": "readable",
        "ownerGem": "Wiz",
        "routeOwner": "console_wizard_panel_local",
        "targetHint": "Browser Gamepad API live handheld/gamepad input",
        "safetyStatus": "read_only_guided_diagnostic_no_config_writes",
        "cabinetTruths": [
            "Wizard tests handheld/gamepad input only.",
            "Controller Chuck devices are not handheld gamepads.",
        ],
        "actions": INPUT_TEST_ACTIONS,
    },
    "retroarch.cfg_autoconfig": {
        "capabilityId": "retroarch.cfg_autoconfig",
        "emulatorId": "retroarch",
        "name": "RetroArch cfg/autoconfig",
        "tier": "apply_restore",
        "access": "writable",
        "ownerGem": "Wiz",
        "routeOwner": "wizard_generic_config_writer",
        "targetHint": "portable RetroArch cfg/autoconfig under LaunchBox/Emulators",
        "syntax": "cfg",
        "safetyStatus": "policy_gated",
        "cabinetTruths": ["Wizard/Chuck mapping truth decides autoconfig shape."],
        "actions": GENERIC_PATCH_ACTIONS,
    },
    "dolphin.gcpadnew": {
        "capabilityId": "dolphin.gcpadnew",
        "emulatorId": "dolphin",
        "name": "Dolphin GCPadNew",
        "tier": "guarded_apply_restore",
        "access": "writable",
        "ownerGem": "Wiz",
        "routeOwner": "dolphin_gcpadnew_guarded_lane",
        "targetHint": "portable GCPadNew.ini plus Dolphin.ini controller enablement",
        "syntax": "ini",
        "safetyStatus": "guarded",
        "cabinetTruths": ["Dolphin writes use the guarded GCPadNew.ini lane."],
        "actions": STRUCTURED_ACTIONS,
    },
    "cemu.controller_profile": {
        "capabilityId": "cemu.controller_profile",
        "emulatorId": "cemu",
        "name": "Cemu controller profile",
        "tier": "guarded_apply_restore",
        "access": "writable",
        "ownerGem": "Wiz",
        "routeOwner": "cemu_controller_profile_guarded_lane",
        "targetHint": "controllerProfiles/controller0.xml",
        "syntax": "xml",
        "safetyStatus": "process_close_required",
        "cabinetTruths": ["Cemu writes require environment proof and process-close gating."],
        "actions": CEMU_STRUCTURED_ACTIONS,
    },
    "pcsx2.keyboard_sdl_pad1": {
        "capabilityId": "pcsx2.keyboard_sdl_pad1",
        "emulatorId": "pcsx2",
        "name": "PCSX2 Keyboard/SDL Pad1",
        "tier": "apply_restore",
        "access": "writable",
        "ownerGem": "Wiz",
        "routeOwner": "pcsx2_keyboard_sdl_pad1_service",
        "target": "LaunchBox/Emulators/PCSX2/inis/PCSX2.ini",
        "targetHint": "LaunchBox/Emulators/PCSX2/inis/PCSX2.ini",
        "syntax": "qt_unified_ini",
        "safetyStatus": "dedicated_preview_apply_restore",
        "cabinetTruths": [
            "Qt unified PCSX2.ini only.",
            "Keyboard/SDL Pad1 lane; XInput remains false.",
            "No PAD.ini, LilyPad, AppData, or Documents target.",
        ],
        "stateTtlSeconds": CAPABILITY_STATE_TTL_SECONDS,
        "actions": _wiz_chat_config_actions(requires_preview_state=True),
    },
    "rpcs3.pad_yaml": {
        "capabilityId": "rpcs3.pad_yaml",
        "emulatorId": "rpcs3",
        "name": "RPCS3 pad YAML",
        "tier": "apply_restore",
        "access": "writable",
        "ownerGem": "Wiz",
        "routeOwner": "wizard_generic_config_writer",
        "targetHint": "portable RPCS3 YAML controller target",
        "syntax": "yaml",
        "safetyStatus": "policy_gated",
        "cabinetTruths": ["Portable YAML targets only."],
        "actions": GENERIC_PATCH_ACTIONS,
    },
    "redream.controller_cfg": {
        "capabilityId": "redream.controller_cfg",
        "emulatorId": "redream",
        "name": "Redream Dreamcast controller config",
        "tier": "apply_restore",
        "access": "writable",
        "ownerGem": "Wiz",
        "routeOwner": "wizard_generic_config_writer",
        "targetHint": "portable Redream Dreamcast controller config",
        "syntax": "cfg",
        "safetyStatus": "policy_gated",
        "cabinetTruths": ["Redream is the primary Dreamcast lane; Flycast Dreamcast is audit-only fallback."],
        "actions": GENERIC_PATCH_ACTIONS,
    },
    "duckstation.controller_ini": {
        "capabilityId": "duckstation.controller_ini",
        "emulatorId": "duckstation",
        "name": "DuckStation controller INI",
        "tier": "apply_restore",
        "access": "writable",
        "ownerGem": "Wiz",
        "routeOwner": "wizard_generic_config_writer",
        "targetHint": "portable DuckStation INI target",
        "syntax": "ini",
        "safetyStatus": "policy_gated",
        "cabinetTruths": ["Portable INI targets only."],
        "actions": GENERIC_PATCH_ACTIONS,
    },
    "ppsspp.controls_ini": {
        "capabilityId": "ppsspp.controls_ini",
        "emulatorId": "ppsspp",
        "name": "PPSSPP controls.ini",
        "tier": "apply_restore",
        "access": "writable",
        "ownerGem": "Wiz",
        "routeOwner": "wizard_generic_config_writer",
        "targetHint": "PPSSPPGold/memstick/PSP/SYSTEM/controls.ini",
        "syntax": "ini",
        "safetyStatus": "policy_gated",
        "cabinetTruths": ["Native [ControlMapping] keys; stale generic p1.* keys are cleared."],
        "actions": GENERIC_PATCH_ACTIONS,
    },
    "yuzu.controller_ini": {
        "capabilityId": "yuzu.controller_ini",
        "emulatorId": "yuzu",
        "name": "Yuzu controller INI",
        "tier": "apply_restore",
        "access": "writable",
        "ownerGem": "Wiz",
        "routeOwner": "wizard_generic_config_writer",
        "targetHint": "portable Yuzu INI target",
        "syntax": "ini",
        "safetyStatus": "policy_gated",
        "cabinetTruths": ["Portable INI targets only."],
        "actions": GENERIC_PATCH_ACTIONS,
    },
    "launchbox.platform_xml": {
        "capabilityId": "launchbox.platform_xml",
        "name": "LaunchBox platform XML",
        "tier": "route_only",
        "access": "route_only",
        "ownerGem": "LoRa",
        "routeOwner": "LoRa",
        "safetyStatus": "not_wiz_writable",
        "blockerReason": "LaunchBox platform routing belongs to LoRa.",
        "actions": {},
    },
    "mame.arcade_controls": {
        "capabilityId": "mame.arcade_controls",
        "name": "MAME arcade controls",
        "tier": "route_only",
        "access": "route_only",
        "ownerGem": "Chuck",
        "routeOwner": "Chuck",
        "safetyStatus": "not_wiz_writable",
        "blockerReason": "Arcade/cabinet controls belong to Controller Chuck.",
        "actions": {},
    },
    "pcsx2.ui_ini": {
        "capabilityId": "pcsx2.ui_ini",
        "emulatorId": "pcsx2",
        "name": "PCSX2 UI/VM INI context",
        "tier": "readable",
        "access": "readable",
        "ownerGem": "Wiz",
        "routeOwner": "read_only_context",
        "syntax": "ini",
        "safetyStatus": "read_only",
        "actions": {"read": {"write": False, "modeAllowed": ["chat", "voice"]}},
    },
}


WIZ_TEMPLATE_LIBRARY: Dict[str, Dict[str, Dict[str, str]]] = {
    "greeting": {
        "chat": {
            "master_prep": "Hello. I can help with handheld controllers, gamepads, and console emulator configuration when you're ready.",
            "customer": "Hello. I can help with gamepads and console emulator setup when you're ready.",
        },
        "voice": {
            "master_prep": "Hello. I can help with handheld controller and console emulator setup.",
            "customer": "Hello. I can help with gamepad and console emulator setup.",
        },
    },
    "just_fix_it": {
        "chat": {
            "master_prep": "I'll preview PCSX2 first and show the exact diff before any write. If the file has drifted, I'll refresh against the current ini.",
            "customer": "I'll check PCSX2 first and show you the change before anything is written.",
        },
        "voice": {
            "master_prep": "Switch to chat and I'll preview PCSX2 before anything is written.",
            "customer": "Switch to chat and I'll show you the preview before anything is written.",
        },
    },
    "stale_preview": {
        "chat": {
            "master_prep": "The old preview expired, so I refreshed it against the current PCSX2 ini. This diff is the one eligible for confirmation.",
            "customer": "I refreshed the PCSX2 preview so the change matches the current file.",
        },
        "voice": {
            "master_prep": "The preview expired, so I refreshed it. Switch to chat to confirm the current diff.",
            "customer": "I refreshed the preview. Switch to chat to confirm it.",
        },
    },
    "pcsx2_running_write_blocked": {
        "chat": {
            "master_prep": "PCSX2 is running, so the write is blocked to avoid config overwrite. Close PCSX2, then I can apply the reviewed diff.",
            "customer": "PCSX2 is open, so I can't write the config yet. Close PCSX2 and I'll apply the reviewed change.",
        },
        "voice": {
            "master_prep": "PCSX2 is open, so the write has to wait. Close it and switch to chat - I'll stage the change there.",
            "customer": "PCSX2 is open. Close it and switch to chat - I'll set up the change.",
        },
    },
    "voice_mode_write_request": {
        "chat": {
            "master_prep": "The write is handled in chat after preview and confirmation.",
            "customer": "The write happens in chat after you confirm the preview.",
        },
        "voice": {
            "master_prep": "Switch to chat and I'll stage the PCSX2 preview there for confirmation.",
            "customer": "Switch to the chat panel and I'll have the preview ready for you to confirm.",
        },
    },
    "backend_rejected_voice_write": {
        "chat": {
            "master_prep": "That can't be written from voice. Switch to chat and I'll refresh the preview for confirmation.",
            "customer": "That can't be written from voice. Switch to chat and I'll have the preview ready.",
        },
        "voice": {
            "master_prep": "That can't be written from voice. Switch to chat and I'll refresh the preview for confirmation.",
            "customer": "That can't be written from voice. Switch to chat and I'll have the preview ready.",
        },
    },
    "apply_success": {
        "chat": {
            "master_prep": "Applied. PCSX2 validated cleanly, and the backup reference is ready if we need to restore.",
            "customer": "Applied. The PCSX2 config validated cleanly, and a backup is available.",
        },
        "voice": {
            "master_prep": "Applied. PCSX2 validated cleanly, and the backup is ready.",
            "customer": "Applied. PCSX2 validated cleanly, and a backup is available.",
        },
    },
    "apply_validation_flag": {
        "chat": {
            "master_prep": "The write completed, but validation flagged an issue. I can restore the pre-write backup.",
            "customer": "The change was written, but validation found a problem. I can restore the backup.",
        },
        "voice": {
            "master_prep": "The write completed, but validation flagged an issue. Switch to chat to review or restore.",
            "customer": "The change was written, but validation found a problem. Switch to chat to restore.",
        },
    },
    "capability_discovery": {
        "chat": {
            "master_prep": "Wiz owns the default console and handheld emulator config lanes by registry tier. Chat can stage eligible previews and writes; voice only diagnoses.",
            "customer": "I can help with the default console and handheld emulator config lanes. Chat is where previews and writes happen; voice is only for diagnosis.",
        },
        "voice": {
            "master_prep": "I can triage Wiz-owned emulator config lanes here, but actions happen in chat. Switch to chat for previews or writes.",
            "customer": "I can talk through the emulator config problem here. Switch to chat when you want a preview or write.",
        },
    },
    "cold_voice_can_this_be_fixed": {
        "chat": {
            "master_prep": "Yes. I can preview the PCSX2 fix before anything is written.",
            "customer": "Yes. I can show you the PCSX2 preview before anything is written.",
        },
        "voice": {
            "master_prep": "Yes. Switch to chat and I'll preview the PCSX2 fix before anything is written.",
            "customer": "Yes - switch to chat and I'll show you the preview before anything is written.",
        },
    },
    "all_emulators_check": {
        "chat": {
            "master_prep": "I can check the Wizard-owned emulator lanes across RetroArch, Dolphin, Cemu, PCSX2, RPCS3, Redream, DuckStation, PPSSPP, and Yuzu. Xenia and Vita3K are parked for a later cabinet version.",
            "customer": "I can check the console and handheld emulator config lanes. Start with scan or preview; I won't assume Chuck changed mappings unless the panel says it is out of sync.",
        },
        "voice": {
            "master_prep": "I can talk through the all-emulator check here. Switch to chat for scan, preview, or write actions.",
            "customer": "I can talk through the all-emulator check here. Switch to chat for scan or preview.",
        },
    },
}


ROUTING_TRIGGERS: List[Dict[str, Any]] = [
    {
        "targetGem": "Chuck",
        "reason": "arcade_platform_mapping",
        "patterns": [r"\bmame\b", r"\bneo geo\b", r"\bnaomi\b", r"\batomiswave\b", r"\barcade platform\b"],
        "templates": {
            "chat": {
                "master_prep": "That's Chuck's lane for arcade control mappings. I'll package the context so Chuck can pick up from here.",
                "customer": "That belongs with Chuck. I'll hand it off.",
            },
            "voice": {
                "master_prep": "That's Chuck's lane. I'll hand it off.",
                "customer": "That's Chuck's lane.",
            },
        },
    },
    {
        "targetGem": "Gunner",
        "reason": "light_gun",
        "patterns": [r"\blight\s*gun", r"\bguns?\b", r"\bsinden\b", r"\baimtrak\b"],
        "templates": {
            "chat": {
                "master_prep": "That's Gunner's lane for light guns. I'll package the context so Gunner can pick up from here.",
                "customer": "That belongs with Gunner. I'll hand it off.",
            },
            "voice": {
                "master_prep": "That's Gunner's lane. I'll hand it off.",
                "customer": "That's Gunner's lane.",
            },
        },
    },
    {
        "targetGem": "Blinky",
        "reason": "led_lighting",
        "patterns": [r"\bleds?\b", r"\blighting\b", r"\blight\s+buttons?\b"],
        "templates": {
            "chat": {
                "master_prep": "That's Blinky's lane for LEDs and lighting. I'll package the context so Blinky can pick up from here.",
                "customer": "That belongs with Blinky. I'll hand it off.",
            },
            "voice": {
                "master_prep": "That's Blinky's lane. I'll hand it off.",
                "customer": "That's Blinky's lane.",
            },
        },
    },
    {
        "targetGem": "LoRa",
        "reason": "launchbox_platform_routing",
        "patterns": [r"\blaunchbox\b.*\b(?:platform|xml|routing)\b", r"\bplatform\s+xml\b"],
        "templates": {
            "chat": {
                "master_prep": "That's LoRa's lane for LaunchBox routing and platform XML. I'll package the context so LoRa can pick up from here.",
                "customer": "That belongs with LoRa. I'll hand it off.",
            },
            "voice": {
                "master_prep": "That's LoRa's lane. I'll hand it off.",
                "customer": "That's LoRa's lane.",
            },
        },
    },
    {
        "targetGem": "Doc",
        "reason": "cross_cabinet_system_health",
        "patterns": [r"\bsystem health\b", r"\bcabinet health\b", r"\bcross-cabinet\b", r"\beverything is broken\b"],
        "templates": {
            "chat": {
                "master_prep": "That's Doc's lane for cross-cabinet system health. I'll package the context so Doc can pick up from here.",
                "customer": "That belongs with Doc. I'll hand it off.",
            },
            "voice": {
                "master_prep": "That's Doc's lane. I'll hand it off.",
                "customer": "That's Doc's lane.",
            },
        },
    },
]


def resolve_template(
    situation: str,
    *,
    mode: str = "chat",
    session_audience: str = "customer",
) -> str:
    normalized_mode = normalize_mode(mode)
    audience = normalize_session_audience(session_audience)
    situation_templates = WIZ_TEMPLATE_LIBRARY[situation]
    return situation_templates[normalized_mode][audience]


def capability_tier_summary() -> Dict[str, List[str]]:
    summary: Dict[str, List[str]] = {}
    for capability in WIZ_CAPABILITY_REGISTRY.values():
        if capability.get("ownerGem") != "Wiz":
            continue
        tier = str(capability.get("tier") or capability.get("access") or "unknown")
        emulator_id = capability.get("emulatorId") or capability.get("capabilityId")
        label = str(emulator_id or "").strip()
        if not label:
            continue
        bucket = summary.setdefault(tier, [])
        if label not in bucket:
            bucket.append(label)
    return {tier: sorted(ids) for tier, ids in summary.items()}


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
    return f"{base} Registry tiers: {tier_text}."


def route_for_text(
    text: str,
    *,
    mode: str = "chat",
    session_audience: str = "customer",
) -> Optional[Dict[str, str]]:
    haystack = str(text or "")
    normalized_mode = normalize_mode(mode)
    audience = normalize_session_audience(session_audience)
    for trigger in ROUTING_TRIGGERS:
        if any(re.search(pattern, haystack, flags=re.IGNORECASE) for pattern in trigger["patterns"]):
            return {
                "targetGem": trigger["targetGem"],
                "reason": trigger["reason"],
                "message": trigger["templates"][normalized_mode][audience],
            }
    return None


WIZ_INPUT_TEST_CONTROL_PATTERNS = [
    (r"\b(?:a|south) button\b|\bbutton a\b|\btest a\b", "a", "A"),
    (r"\b(?:b|east) button\b|\bbutton b\b|\btest b\b", "b", "B"),
    (r"\b(?:x|west) button\b|\bbutton x\b|\btest x\b", "x", "X"),
    (r"\b(?:y|north) button\b|\bbutton y\b|\btest y\b", "y", "Y"),
    (r"\b(?:d[ -]?pad|dpad).*\bup\b|\bup\b.*\b(?:d[ -]?pad|dpad)\b", "up", "D-pad Up"),
    (r"\b(?:d[ -]?pad|dpad).*\bdown\b|\bdown\b.*\b(?:d[ -]?pad|dpad)\b", "down", "D-pad Down"),
    (r"\b(?:d[ -]?pad|dpad).*\bleft\b|\bleft\b.*\b(?:d[ -]?pad|dpad)\b", "left", "D-pad Left"),
    (r"\b(?:d[ -]?pad|dpad).*\bright\b|\bright\b.*\b(?:d[ -]?pad|dpad)\b", "right", "D-pad Right"),
    (r"\b(?:left shoulder|left bumper|l1|lb)\b", "l", "L1"),
    (r"\b(?:right shoulder|right bumper|r1|rb)\b", "r", "R1"),
    (r"\b(?:left trigger|l2|lt)\b", "zl", "L2"),
    (r"\b(?:right trigger|r2|rt)\b", "zr", "R2"),
    (r"\b(?:select|back|minus)\b", "select", "Select"),
    (r"\b(?:start|plus)\b", "start", "Start"),
]


def _detect_input_test_action(stripped: str, *, mode: str) -> Optional[Dict[str, str]]:
    if mode != "voice":
        return None
    if not re.search(r"\b(?:test|check|listen for|help me test)\b", stripped):
        return None
    if not re.search(r"\b(?:gamepad|controller|button|d[ -]?pad|dpad|trigger|shoulder|bumper|input|press)\b", stripped):
        return None

    expected_key = None
    expected_label = None
    for pattern, control_key, control_label in WIZ_INPUT_TEST_CONTROL_PATTERNS:
        if re.search(pattern, stripped):
            expected_key = control_key
            expected_label = control_label
            break

    payload: Dict[str, Any] = {}
    if expected_key and expected_label:
        payload = {
            "expected_control_key": expected_key,
            "expected_label": expected_label,
        }

    display = f"Test {expected_label} input" if expected_label else "Test next gamepad input"
    spoken = f"Listening. Press {expected_label} now." if expected_label else "Listening. Press any gamepad control now."
    action = {
        "type": "wizard_capability_action",
        "capabilityId": WIZ_GAMEPAD_INPUT_TEST_CAPABILITY_ID,
        "action": "start",
        "display": display,
        "payload": payload,
    }
    message = f"{spoken}\n```action\n{json.dumps(action, indent=2)}\n```"
    return {
        "situation": "input_test",
        "message": message,
    }


def detect_direct_template(
    text: str,
    *,
    mode: str = "chat",
    session_audience: str = "customer",
    has_prior_turns: bool = False,
) -> Optional[Dict[str, str]]:
    normalized_mode = normalize_mode(mode)
    stripped = str(text or "").strip().lower()
    if re.fullmatch(r"(?:hi|hello|hey|hey wiz|hi wiz|hello wiz)[.!?\s]*", stripped):
        return {
            "situation": "greeting",
            "message": resolve_template(
                "greeting",
                mode=normalized_mode,
                session_audience=session_audience,
            ),
        }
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
    if normalized_mode == "voice" and not has_prior_turns and re.search(r"\bcan (?:this|it) be fixed\b", stripped):
        return {
            "situation": "cold_voice_can_this_be_fixed",
            "message": resolve_template(
                "cold_voice_can_this_be_fixed",
                mode="voice",
                session_audience=session_audience,
            ),
        }
    if normalized_mode == "voice" and re.search(r"\b(?:fix|apply|write|change|restore) (?:it|that|the config)\b", stripped):
        return {
            "situation": "voice_mode_write_request",
            "message": resolve_template(
                "voice_mode_write_request",
                mode="voice",
                session_audience=session_audience,
            ),
        }
    if re.search(r"\b(?:make sure|check|verify|ensure)\b.*\b(?:all|every)\b.*\b(?:emulators|emulator configs|configs)\b", stripped):
        return {
            "situation": "all_emulators_check",
            "message": resolve_template(
                "all_emulators_check",
                mode=normalized_mode,
                session_audience=session_audience,
            ),
        }
    if re.search(r"\bjust fix it\b|\bfix it\b", stripped):
        message = resolve_template(
            "just_fix_it",
            mode=normalized_mode,
            session_audience=session_audience,
        )
        if normalized_mode == "chat":
            message = (
                f"{message}\n```action\n"
                "{\n"
                '  "type": "wizard_capability_action",\n'
                '  "capabilityId": "pcsx2.keyboard_sdl_pad1",\n'
                '  "action": "preview",\n'
                '  "display": "Inspect PCSX2 controller config and show the proposed diff."\n'
                "}\n"
                "```"
            )
        return {
            "situation": "just_fix_it",
            "message": message,
        }
    return None


def enforce_capability_action(
    *,
    capability_id: str,
    action: str,
    mode: str = "chat",
    session_audience: str = "customer",
) -> None:
    capability = WIZ_CAPABILITY_REGISTRY.get(capability_id)
    if capability is None:
        raise WizCapabilityFault(
            code="unknown_capability",
            message="That capability is not registered for Wiz.",
            status_code=404,
            template_key="unknown_capability",
        )

    access = str(capability.get("access") or "").lower()
    action_config = capability.get("actions", {}).get(action)
    write_requested = action in WRITE_ACTIONS or bool((action_config or {}).get("write"))
    config_action_requested = action in EXECUTABLE_CONFIG_ACTIONS

    if write_requested and access != "writable":
        raise WizCapabilityFault(
            code="write_not_allowed_for_capability",
            message=resolve_template(
                "backend_rejected_voice_write",
                mode=mode,
                session_audience=session_audience,
            ),
            status_code=403,
            template_key="backend_rejected_voice_write",
        )

    normalized_mode = normalize_mode(mode)
    if action_config is None and config_action_requested:
        raise WizCapabilityFault(
            code="action_not_available_for_capability",
            message="That action is not available for this Wiz capability.",
            status_code=403,
            template_key="backend_rejected_voice_write",
        )

    allowed_modes = set(action_config.get("modeAllowed", [])) if isinstance(action_config, Mapping) else {"chat", "voice"}
    if config_action_requested and normalized_mode == "voice":
        raise WizCapabilityFault(
            code="voice_mode_write_rejected",
            message=resolve_template(
                "backend_rejected_voice_write",
                mode=normalized_mode,
                session_audience=session_audience,
            ),
            status_code=403,
            template_key="backend_rejected_voice_write",
        )
    if normalized_mode not in allowed_modes:
        raise WizCapabilityFault(
            code="mode_not_allowed_for_capability",
            message=resolve_template(
                "backend_rejected_voice_write",
                mode=normalized_mode,
                session_audience=session_audience,
            ),
            status_code=403,
            template_key="backend_rejected_voice_write",
        )


def capability_registry_for_prompt() -> Dict[str, Any]:
    return {
        "version": "wiz_capability_registry_v1",
        "capabilityIdNaming": "{emulator}.{domain}_{input_or_adapter}_{profile}",
        "stateTtlSeconds": CAPABILITY_STATE_TTL_SECONDS,
        "tierSummary": capability_tier_summary(),
        "tools": list(WIZ_CAPABILITY_REGISTRY.values()),
        "accessPolicy": {
            "readable": "diagnostic read/context only",
            "writable": "may write only from chat through backend-owned preview/apply/restore policy",
            "route_only": "route to the owning Gem; do not write",
            "voice": "voice/Diagnostic Mode may diagnose, summarize, and start read-only gamepad input tests but must not queue preview/apply/restore actions",
        },
    }


def build_handoff_payload(
    *,
    source_gem: str,
    target_gem: str,
    reason: str,
    session_audience: str,
    conversation_mode: str,
    recent_turns: Iterable[Mapping[str, Any]] = (),
    detected_artifacts: Iterable[Mapping[str, Any]] = (),
    blocked_actions: Iterable[Mapping[str, Any]] = (),
    current_diagnosis: str = "",
    recommended_next_action: str = "",
) -> Dict[str, Any]:
    payload = {
        "sourceGem": source_gem,
        "targetGem": target_gem,
        "reason": reason,
        "sessionAudience": normalize_session_audience(session_audience),
        "conversationMode": normalize_mode(conversation_mode),
        "recentTurns": list(recent_turns)[-RECENT_TURNS_LIMIT:],
        "detectedArtifacts": list(detected_artifacts),
        "blockedActions": list(blocked_actions),
        "currentDiagnosis": str(current_diagnosis or ""),
        "recommendedNextAction": str(recommended_next_action or ""),
    }
    validate_handoff_payload(payload)
    return payload


def validate_handoff_payload(payload: Mapping[str, Any]) -> None:
    required_top = {
        "sourceGem",
        "targetGem",
        "reason",
        "sessionAudience",
        "conversationMode",
        "recentTurns",
        "detectedArtifacts",
        "blockedActions",
        "currentDiagnosis",
        "recommendedNextAction",
    }
    missing = required_top - set(payload)
    if missing:
        raise ValueError(f"handoff payload missing fields: {sorted(missing)}")

    recent_turns = payload.get("recentTurns")
    if not isinstance(recent_turns, list):
        raise ValueError("recentTurns must be a list.")
    if len(recent_turns) > RECENT_TURNS_LIMIT:
        raise ValueError(f"recentTurns may include at most {RECENT_TURNS_LIMIT} turns.")
    for turn in recent_turns:
        _require_keys(turn, {"turnId", "mode", "sessionAudience", "timestamp", "role", "content"}, "recentTurns[]")
        if turn["role"] not in {"user", "assistant"}:
            raise ValueError("recentTurns[].role must be user or assistant.")
        normalize_mode(turn["mode"])
        normalize_session_audience(turn["sessionAudience"])

    artifacts = payload.get("detectedArtifacts")
    if not isinstance(artifacts, list):
        raise ValueError("detectedArtifacts must be a list.")
    for artifact in artifacts:
        _require_keys(artifact, {"type", "id", "observedState", "source"}, "detectedArtifacts[]")
        if not isinstance(artifact.get("observedState"), Mapping):
            raise ValueError("detectedArtifacts[].observedState must be an object.")

    blocked = payload.get("blockedActions")
    if not isinstance(blocked, list):
        raise ValueError("blockedActions must be a list.")
    for action in blocked:
        _require_keys(action, {"capabilityId", "reason", "requestedAt"}, "blockedActions[]")
        _parse_iso_timestamp(str(action["requestedAt"]))


def _require_keys(item: Any, keys: set[str], label: str) -> None:
    if not isinstance(item, Mapping):
        raise ValueError(f"{label} must contain objects.")
    missing = keys - set(item)
    if missing:
        raise ValueError(f"{label} missing fields: {sorted(missing)}")


def _parse_iso_timestamp(value: str) -> None:
    normalized = value.replace("Z", "+00:00")
    try:
        datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError("timestamp fields must be ISO-8601 strings.") from exc


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
