"""Deterministic LED Blinky conversation rules.

Blinky owns cabinet LED lighting: button channels, LED profiles, game-profile
bindings, and temporary lighting effects. This module keeps routing, templates,
and write authority in auditable Python so the prompt cannot drift the rules.

Blinky voice can trigger ephemeral lighting effects immediately because those
are temporary and revert on their own. Voice can also execute persistent Blinky
actions only after the sidebar has recorded a second explicit confirmation for
the pending action.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Dict, List, Optional


VALID_MODES = {"chat", "voice"}
VALID_SESSION_AUDIENCES = {"master_prep", "customer"}
WRITE_ACTIONS = {"apply", "delete", "restore", "reset", "repair", "sync"}
EPHEMERAL_ACTIONS = {"test", "run", "clear", "set", "refresh"}


@dataclass(frozen=True)
class BlinkyCapabilityFault(Exception):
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
            "ephemeral": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
        "preview": {
            "write": False,
            "ephemeral": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
    }


def _ephemeral_actions() -> Dict[str, Dict[str, Any]]:
    return {
        "test": {
            "write": False,
            "ephemeral": True,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
        "run": {
            "write": False,
            "ephemeral": True,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
        "clear": {
            "write": False,
            "ephemeral": True,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
        "set": {
            "write": False,
            "ephemeral": True,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
        "refresh": {
            "write": False,
            "ephemeral": True,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
    }


def _writable_actions() -> Dict[str, Dict[str, Any]]:
    return {
        "preview": {
            "write": False,
            "ephemeral": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
        "apply": {
            "write": True,
            "ephemeral": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": True,
        },
        "delete": {
            "write": True,
            "ephemeral": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": True,
        },
    }


def _repair_actions() -> Dict[str, Dict[str, Any]]:
    return {
        "preview": {
            "write": False,
            "ephemeral": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
        "repair": {
            "write": True,
            "ephemeral": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": True,
        },
    }


def _sync_actions() -> Dict[str, Dict[str, Any]]:
    return {
        "read": {
            "write": False,
            "ephemeral": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
        "sync": {
            "write": True,
            "ephemeral": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": True,
        },
    }


def _proof_start_actions() -> Dict[str, Dict[str, Any]]:
    return {
        "start": {
            "write": False,
            "ephemeral": True,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
        "pulse": {
            "write": False,
            "ephemeral": True,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
    }


def _proof_record_actions() -> Dict[str, Dict[str, Any]]:
    return {
        "record": {
            "write": False,
            "ephemeral": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
    }


BLINKY_CAPABILITY_REGISTRY: Dict[str, Dict[str, Any]] = {
    # Readable: status, hardware, ownership, profile listings, channel state, game bindings
    "led.status": {
        "capabilityId": "led.status",
        "name": "LED engine status",
        "access": "readable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "GET /api/local/led/status",
        "safetyStatus": "read_only",
        "actions": _read_actions(),
    },
    "led.devices": {
        "capabilityId": "led.devices",
        "name": "LED hardware device list",
        "access": "readable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "GET /api/local/led/devices",
        "safetyStatus": "read_only",
        "actions": _read_actions(),
    },
    "led.device_doctor": {
        "capabilityId": "led.device_doctor",
        "name": "LED-Wiz Device Doctor status",
        "access": "readable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "GET /api/local/led/device-doctor/status",
        "safetyStatus": "read_only",
        "actions": _read_actions(),
    },
    "led.device_doctor.repair": {
        "capabilityId": "led.device_doctor.repair",
        "name": "Repair commercial LEDBlinky LED-Wiz detection",
        "access": "writable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "POST /api/local/led/device-doctor/repair",
        "safetyStatus": "two_step_confirmed_repair",
        "actions": _repair_actions(),
    },
    "led.appliance_readiness": {
        "capabilityId": "led.appliance_readiness",
        "name": "LED Blinky appliance readiness summary",
        "access": "readable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "GET /api/local/led/appliance-readiness",
        "safetyStatus": "read_only",
        "actions": _read_actions(),
    },
    "led.engine_health": {
        "capabilityId": "led.engine_health",
        "name": "LED engine health",
        "access": "readable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "GET /api/local/led/engine-health",
        "safetyStatus": "read_only",
        "actions": _read_actions(),
    },
    "led.ownership_status": {
        "capabilityId": "led.ownership_status",
        "name": "LED ownership and authority",
        "access": "readable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "GET /api/local/led/ownership-status",
        "safetyStatus": "read_only",
        "actions": _read_actions(),
    },
    "led.profiles": {
        "capabilityId": "led.profiles",
        "name": "LED profile listing",
        "access": "readable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "GET /api/local/led/profiles",
        "safetyStatus": "read_only",
        "actions": _read_actions(),
    },
    "led.channels.read": {
        "capabilityId": "led.channels.read",
        "name": "LED channel state",
        "access": "readable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "GET /api/local/led/channels",
        "safetyStatus": "read_only",
        "actions": _read_actions(),
    },
    "led.game_profile.read": {
        "capabilityId": "led.game_profile.read",
        "name": "Game-to-LED profile bindings",
        "access": "readable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "GET /api/local/led/game-profiles",
        "safetyStatus": "read_only",
        "actions": _read_actions(),
    },
    "led.blinky_export.status": {
        "capabilityId": "led.blinky_export.status",
        "name": "LEDBlinky export and XML validation status",
        "access": "readable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "GET /api/local/blinky/translator-status",
        "safetyStatus": "read_only",
        "actions": _read_actions(),
    },
    "led.diagnostic_proof.history": {
        "capabilityId": "led.diagnostic_proof.history",
        "name": "Recent operator-confirmed LED proof results",
        "access": "readable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "GET /api/local/led/diagnostics/proof/history",
        "safetyStatus": "read_only",
        "actions": _read_actions(),
    },
    "led.technician_playbook": {
        "capabilityId": "led.technician_playbook",
        "name": "Composite read-only LED technician playbook",
        "access": "readable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "GET /api/local/led/diagnostics/playbook",
        "safetyStatus": "read_only_roll_call_guidance_only",
        "actions": _read_actions(),
    },
    "led.platform_scheme.read": {
        "capabilityId": "led.platform_scheme.read",
        "name": "Profile-scoped console platform lighting schemes",
        "access": "readable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "GET /api/local/led/platform-schemes",
        "safetyStatus": "read_only",
        "actions": _read_actions(),
    },
    "led.blinky_export.sync": {
        "capabilityId": "led.blinky_export.sync",
        "name": "Sync readable LED channels to LEDBlinky XML",
        "access": "writable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "POST /api/local/blinky/translate",
        "safetyStatus": "two_step_confirmed_export",
        "actions": _sync_actions(),
    },
    # Ephemeral: temporary effects that revert; voice is allowed because nothing persists
    "led.test_pattern": {
        "capabilityId": "led.test_pattern",
        "name": "Test pattern flash",
        "access": "ephemeral",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "POST /api/local/led/test or /api/local/led/test/all",
        "safetyStatus": "temporary_effect_only",
        "actions": _ephemeral_actions(),
    },
    "led.pattern_run": {
        "capabilityId": "led.pattern_run",
        "name": "Run named LED pattern (non-persistent)",
        "access": "ephemeral",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "POST /api/local/led/pattern/run",
        "safetyStatus": "temporary_effect_only",
        "actions": _ephemeral_actions(),
    },
    "led.brightness": {
        "capabilityId": "led.brightness",
        "name": "Brightness override (runtime)",
        "access": "ephemeral",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "POST /api/local/led/brightness",
        "safetyStatus": "temporary_effect_only",
        "actions": _ephemeral_actions(),
    },
    "led.voice_amplitude": {
        "capabilityId": "led.voice_amplitude",
        "name": "Voice-driven LED amplitude (runtime)",
        "access": "ephemeral",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "POST /api/local/led/voice/amplitude",
        "safetyStatus": "temporary_effect_only",
        "actions": _ephemeral_actions(),
    },
    "led.refresh": {
        "capabilityId": "led.refresh",
        "name": "Refresh LED state from hardware",
        "access": "ephemeral",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "POST /api/local/led/refresh",
        "safetyStatus": "temporary_effect_only",
        "actions": _ephemeral_actions(),
    },
    "led.roll_call": {
        "capabilityId": "led.roll_call",
        "name": "Run LEDBlinky output roll call (non-persistent)",
        "access": "ephemeral",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "POST /api/local/led/diagnostics/roll-call",
        "safetyStatus": "temporary_effect_only",
        "actions": _ephemeral_actions(),
    },
    "led.diagnostic_proof.start": {
        "capabilityId": "led.diagnostic_proof.start",
        "name": "Pulse one mapped LED and ask for visual proof",
        "access": "ephemeral",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "POST /api/local/led/diagnostics/proof/pulse",
        "safetyStatus": "temporary_effect_operator_confirmed",
        "actions": _proof_start_actions(),
    },
    "led.diagnostic_proof.record": {
        "capabilityId": "led.diagnostic_proof.record",
        "name": "Record operator visual LED proof evidence",
        "access": "diagnostic_evidence",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "POST /api/local/led/diagnostics/proof/result",
        "safetyStatus": "diagnostic_observation_only_no_config_write",
        "actions": _proof_record_actions(),
    },
    # Writable: persistent config writes; voice requires two-step confirmation.
    "led.profile.apply": {
        "capabilityId": "led.profile.apply",
        "name": "Apply LED profile to config",
        "access": "writable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "POST /api/local/led/profile/apply",
        "safetyStatus": "preview_then_chat_confirm",
        "actions": _writable_actions(),
    },
    "led.channel.apply": {
        "capabilityId": "led.channel.apply",
        "name": "Apply LED channel mapping",
        "access": "writable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "POST /api/local/led/channels/apply",
        "safetyStatus": "preview_then_chat_confirm",
        "actions": _writable_actions(),
    },
    "led.game_profile.apply": {
        "capabilityId": "led.game_profile.apply",
        "name": "Apply game-to-LED profile binding",
        "access": "writable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "POST /api/local/led/game-profile/apply",
        "safetyStatus": "preview_then_chat_confirm",
        "actions": _writable_actions(),
    },
    "led.design.remember_game": {
        "capabilityId": "led.design.remember_game",
        "name": "Remember current LED designer layout for a game",
        "access": "writable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "POST /api/local/led/design/remember-game",
        "safetyStatus": "preview_then_chat_confirm",
        "actions": _writable_actions(),
    },
    "led.platform_scheme.apply": {
        "capabilityId": "led.platform_scheme.apply",
        "name": "Publish a profile-scoped console platform lighting scheme",
        "access": "writable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": "POST /api/local/led/platform-scheme/preview then /apply",
        "safetyStatus": "preview_then_chat_confirm",
        "actions": _writable_actions(),
    },
    "led.design.preference.apply": {
        "capabilityId": "led.design.preference.apply",
        "name": "Save the frozen LED designer draft for a game or platform",
        "access": "writable",
        "ownerGem": "Blinky",
        "routeOwner": "blinky_panel",
        "safetyStatus": "preview_then_chat_confirm",
        "actions": {
            "preview": {
                "write": False,
                "ephemeral": False,
                "modeAllowed": ["chat", "voice"],
                "requiresConfirmation": False,
            },
            "apply": {
                "write": True,
                "ephemeral": False,
                "modeAllowed": ["chat", "voice"],
                "requiresConfirmation": True,
            },
        },
    },
    "led.design.commercial.publish": {
        "capabilityId": "led.design.commercial.publish",
        "name": "Publish a reviewed LED design to commercial LEDBlinky",
        "access": "writable",
        "ownerGem": "Blinky",
        "routeOwner": "led_router",
        "targetHint": (
            "POST /api/local/blinky/design/publication/preview then /apply"
        ),
        "safetyStatus": "durable_preview_then_explicit_confirm",
        "actions": _writable_actions(),
    },
    "led.natural_fit.collection.apply": {
        "capabilityId": "led.natural_fit.collection.apply",
        "name": "Apply a server-owned Natural Fit collection preset to controls and lighting",
        "access": "writable",
        "ownerGem": "Blinky",
        "routeOwner": "controller_router",
        "targetHint": "POST /api/local/controller/natural-fit/preview then /apply",
        "safetyStatus": "preview_then_chat_confirm",
        "actions": _writable_actions(),
    },
}

# Route-only capabilities (Blinky never owns these, but recognizes the lane for handoff)
for capability_id, target_gem, name in [
    ("controls.cabinet_mapping", "Controls", "Cabinet controls and button mapping"),
    ("handheld_gamepad.wiz", "Wiz", "Handheld or console gamepad emulator config"),
    ("lightguns.gunner", "Gunner", "Light gun setup and calibration"),
    ("launchbox.lora", "LoRa", "LaunchBox library and platform routing"),
    ("voice_identity.vicky", "Vicky", "Voice identity and speech behavior"),
    ("system_health.doc", "Doc", "System health and cross-cabinet diagnostics"),
]:
    BLINKY_CAPABILITY_REGISTRY[capability_id] = {
        "capabilityId": capability_id,
        "name": name,
        "access": "route_only",
        "ownerGem": target_gem,
        "routeOwner": target_gem,
        "safetyStatus": "not_blinky_writable",
        "actions": {},
    }


BLINKY_TEMPLATE_LIBRARY: Dict[str, Dict[str, Dict[str, str]]] = {
    "capability_discovery": {
        "chat": {
            "master_prep": "I handle cabinet LEDs: channel mapping preview/apply, LED profile preview/apply, game-profile bindings, test patterns, brightness, and voice-driven amplitude. LEDBlinky.exe stays the game-lifecycle authority.",
            "customer": "I help with the cabinet button lights: test patterns, brightness, profile changes, and matching lights to games.",
        },
        "voice": {
            "master_prep": "I can run temporary lighting effects here, diagnose Blinky-owned LED config, and stage writes that execute only after a second voice confirmation.",
            "customer": "I can flash lights, diagnose the LED setup, and stage saved changes only after you confirm them again.",
        },
    },
    "profile_specific_lighting_request": {
        "chat": {
            "master_prep": "V1 lighting is cabinet-wide: a single active profile drives every button. Per-player or per-zone profiles land in V2.",
            "customer": "Right now the cabinet uses one lighting setup for all buttons. Per-player lighting is on the roadmap.",
        },
        "voice": {
            "master_prep": "V1 is cabinet-wide. One profile, all buttons.",
            "customer": "Right now one setup runs all the buttons.",
        },
    },
    "game_lighting_mismatch": {
        "chat": {
            "master_prep": "The game-profile binding does not match the active LED profile. LEDBlinky.exe owns game-lifecycle lighting; switch to chat to preview a binding update before saving.",
            "customer": "The lighting does not match this game. Switch to chat to preview a fix.",
        },
        "voice": {
            "master_prep": "Game binding does not match. Switch to chat for the preview.",
            "customer": "Lighting does not match. Switch to chat to fix it.",
        },
    },
    "config_preview": {
        "chat": {
            "master_prep": "Preview is ready. Review the channel or profile diff before applying.",
            "customer": "The preview is ready. Look it over before you apply the change.",
        },
        "voice": {
            "master_prep": "Preview can be staged in chat. Switch to chat to review it.",
            "customer": "Switch to chat and I will show the preview there.",
        },
    },
    "backend_rejected_voice_write": {
        "chat": {
            "master_prep": "Voice mode cannot save that lighting change until the pending Blinky action is confirmed out loud.",
            "customer": "Say confirm once the pending Blinky action looks right.",
        },
        "voice": {
            "master_prep": "Voice mode cannot save that lighting change until the pending Blinky action is confirmed out loud.",
            "customer": "Say confirm once the pending Blinky action looks right.",
        },
    },
    "voice_mode_write_request": {
        "chat": {
            "master_prep": "The write path requires preview plus explicit confirmation.",
            "customer": "That change needs a preview and a confirmation before it saves.",
        },
        "voice": {
            "master_prep": "I will stage the Blinky preview first; say confirm before any write runs.",
            "customer": "I will show the pending change first. Say confirm before anything saves.",
        },
    },
    "temporary_effect_success": {
        "chat": {
            "master_prep": "Effect running. This is temporary and will revert without writing to config.",
            "customer": "Running the effect. Nothing is saved.",
        },
        "voice": {
            "master_prep": "Effect running. Temporary, not saved.",
            "customer": "Running it. Nothing saved.",
        },
    },
    "hardware_ambiguity": {
        "chat": {
            "master_prep": "More than one LED hardware path is live. Confirm which controller owns the channel before previewing a mapping.",
            "customer": "I see more than one LED controller. Which one should I use?",
        },
        "voice": {
            "master_prep": "Multiple LED controllers live. Confirm one before previewing.",
            "customer": "More than one controller. Tell me which one.",
        },
    },
    "apply_success": {
        "chat": {
            "master_prep": "Applied. Blinky wrote the reviewed lighting change and kept the previous values for rollback.",
            "customer": "Applied. The lighting change was saved.",
        },
        "voice": {
            "master_prep": "Applied after voice confirmation. Rollback values are kept.",
            "customer": "Applied after confirmation.",
        },
    },
    "apply_warning": {
        "chat": {
            "master_prep": "Applied with a warning. Review the engine health and ownership status before the next change.",
            "customer": "Applied, but check the lighting once on the cabinet.",
        },
        "voice": {
            "master_prep": "Applied with a warning. Check engine health in chat.",
            "customer": "Applied. Check the cabinet.",
        },
    },
    "handoff_controls": {
        "chat": {
            "master_prep": "That is outside LED Blinky. LED output mapping is separate from control and encoder wiring.",
            "customer": "That belongs outside LED Blinky; light wiring and button input wiring are separate.",
        },
        "voice": {
            "master_prep": "That is outside LED Blinky; LED outputs and control inputs are separate.",
            "customer": "That belongs outside LED Blinky.",
        },
    },
    "handoff_wiz": {
        "chat": {
            "master_prep": "That is Wiz's handheld/gamepad emulator lane. I will hand off the LED context.",
            "customer": "That belongs with Wiz for gamepad emulator setup.",
        },
        "voice": {
            "master_prep": "That is Wiz's gamepad emulator lane.",
            "customer": "That belongs with Wiz.",
        },
    },
    "handoff_gunner": {
        "chat": {
            "master_prep": "That is Gunner's light-gun lane. I will hand off the lighting context.",
            "customer": "That belongs with Gunner for light guns.",
        },
        "voice": {
            "master_prep": "That is Gunner's light-gun lane.",
            "customer": "That belongs with Gunner.",
        },
    },
    "handoff_lora": {
        "chat": {
            "master_prep": "That is LoRa's LaunchBox lane. I will hand off the platform-routing context.",
            "customer": "That belongs with LoRa for LaunchBox setup.",
        },
        "voice": {
            "master_prep": "That is LoRa's LaunchBox lane.",
            "customer": "That belongs with LoRa.",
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
}


ROUTING_TRIGGERS: List[Dict[str, Any]] = [
    {
        "targetGem": "Controls",
        "reason": "cabinet_controls",
        "template": "handoff_controls",
        "patterns": [
            r"\bbutton mapping\b",
            r"\bencoder\b",
            r"\bcontrols\.json\b",
            r"\bcabinet controls?\b",
            r"\bgpio\b",
            r"\bremap (?:a |the )?button\b",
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
            r"\bduckstation\b",
            r"\bredream\b",
            r"\bgamepads?\b",
            r"\bhandheld\b",
            r"\bconsole emulator\b",
        ],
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
        ],
    },
    {
        "targetGem": "LoRa",
        "reason": "launchbox_platform_routing",
        "template": "handoff_lora",
        "patterns": [
            r"\blaunchbox\b",
            r"\bplatform\s+xml\b",
            r"\blibrary\b",
            r"\bgame launch",
        ],
    },
    {
        "targetGem": "Vicky",
        "reason": "voice_identity",
        "template": "handoff_vicky",
        "patterns": [
            r"\bvoice identity\b",
            r"\btts\b",
            r"\bspeech voice\b",
            r"\bvoice profile\b",
        ],
    },
    {
        "targetGem": "Doc",
        "reason": "system_health",
        "template": "handoff_doc",
        "patterns": [
            r"\bsystem health\b",
            r"\bcabinet health\b",
            r"\bdisk\b",
            r"\bdrive\b",
            r"\blogs?\b",
        ],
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
    return BLINKY_TEMPLATE_LIBRARY[situation][normalized_mode][audience]


def route_for_text(
    text: str,
    *,
    mode: str = "chat",
    session_audience: str = "customer",
) -> Optional[Dict[str, str]]:
    haystack = str(text or "")
    if (
        re.search(r"\bneo[\s_-]*geo\b", haystack, flags=re.IGNORECASE)
        and re.search(
            r"\b(?:all|change|collection|every|map|mapping|remap|replace|set|use)\b",
            haystack,
            flags=re.IGNORECASE,
        )
        and re.search(r"\b(?:button|buttons|layout|mapping|mappings)\b", haystack, flags=re.IGNORECASE)
    ):
        # The explicit Neo Geo collection preset is Blinky-owned because one
        # reviewed Natural Fit transaction couples controls and LEDBlinky.
        return None
    for trigger in ROUTING_TRIGGERS:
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
    summary: Dict[str, List[str]] = {
        "writable": [],
        "ephemeral": [],
        "readable": [],
        "route_only": [],
    }
    for capability in BLINKY_CAPABILITY_REGISTRY.values():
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
    if re.search(
        r"\b(?:per[- ]?player|player\s*[12])\s+(?:light|led|color)|"
        r"\bdifferent (?:light|led|color)s? (?:for|per) (?:each )?player\b|"
        r"\bzone (?:lighting|leds?)\b",
        stripped,
    ):
        return {
            "situation": "profile_specific_lighting_request",
            "message": resolve_template(
                "profile_specific_lighting_request",
                mode=normalized_mode,
                session_audience=session_audience,
            ),
        }
    if normalized_mode == "voice" and re.search(
        r"\b(?:just\s+)?(?:save|apply|write|change|persist) (?:it|that|the (?:profile|mapping|binding|lighting))\b",
        stripped,
    ):
        return {
            "situation": "voice_mode_write_request",
            "message": resolve_template(
                "voice_mode_write_request",
                mode="voice",
                session_audience=session_audience,
            ),
        }
    return None


def enforce_capability_action(
    *,
    capability_id: str,
    action: str,
    mode: str = "chat",
    session_audience: str = "customer",
    confirmed: bool = False,
) -> None:
    normalized_mode = normalize_mode(mode)
    audience = normalize_session_audience(session_audience)
    capability = BLINKY_CAPABILITY_REGISTRY.get(str(capability_id or "").strip())
    normalized_action = str(action or "").strip().lower()

    if capability is None:
        raise BlinkyCapabilityFault(
            code="unknown_capability",
            message=f"Blinky does not own capability '{capability_id}'.",
        )

    access = str(capability.get("access") or "")
    action_spec = (capability.get("actions") or {}).get(normalized_action)
    is_write = normalized_action in WRITE_ACTIONS
    if action_spec is not None:
        is_write = bool(action_spec.get("write", is_write))

    if is_write and access != "writable":
        raise BlinkyCapabilityFault(
            code="write_not_allowed_for_capability",
            message=f"Blinky cannot write capability '{capability_id}'.",
        )

    if normalized_mode == "voice" and is_write and not confirmed:
        raise BlinkyCapabilityFault(
            code="voice_mode_write_rejected",
            message=resolve_template(
                "backend_rejected_voice_write",
                mode="voice",
                session_audience=audience,
            ),
        )

    if action_spec is None:
        raise BlinkyCapabilityFault(
            code="unknown_capability_action",
            message=f"Action '{action}' is not registered for '{capability_id}'.",
        )

    allowed_modes = action_spec.get("modeAllowed") or ["chat"]
    if normalized_mode not in allowed_modes:
        raise BlinkyCapabilityFault(
            code="mode_not_allowed_for_action",
            message=resolve_template(
                "voice_mode_write_request",
                mode=normalized_mode,
                session_audience=audience,
            ),
        )


def reject_voice_write(mode: Optional[str], action: str, *, confirmed: bool = False) -> None:
    """Hard guard for persistent-write endpoints.

    Voice can still drive ephemeral effects (test, run, brightness, voice
    amplitude, refresh) because those revert without writing config. Persistent
    actions from voice require a second explicit confirmation captured by the
    caller and passed through a confirmation header.
    """
    if normalize_mode(mode) == "voice" and not confirmed:
        raise BlinkyCapabilityFault(
            code="voice_mode_write_rejected",
            message=f"Voice mode cannot perform '{action}' until the pending Blinky action is confirmed.",
        )


def capability_registry_for_prompt() -> Dict[str, Any]:
    return {
        "modeRules": {
            "chat": "May preview and perform confirmed Blinky writes; may also run ephemeral effects.",
            "voice": "Read, diagnose, and ephemeral effects immediately; persistent writes require a second explicit voice confirmation.",
        },
        "sessionAudiences": {
            "master_prep": "More diagnostic detail for the builder/operator.",
            "customer": "Shorter, safer cabinet-user language.",
        },
        "contextDefaults": {
            "game": "Use tier1.game when an action omits game id, ROM, title, or platform. Ask only if identity is absent or ambiguous.",
            "userProfile": "Use tier1.activeUserProfile when an action omits user_profile_id or user_profile_name.",
            "cabinet": "Use tier1.cabinet.playerCount and tier2.naturalFit as current cabinet truth.",
        },
        "lightingPrecedence": [
            "active profile explicit per-game arrangement",
            "active profile console platform scheme",
            "verified Natural Fit group",
            "no managed group",
        ],
        "capabilities": BLINKY_CAPABILITY_REGISTRY,
        "routingTriggers": [
            {
                "targetGem": trigger["targetGem"],
                "reason": trigger["reason"],
                "patterns": trigger["patterns"],
            }
            for trigger in ROUTING_TRIGGERS
        ],
    }
