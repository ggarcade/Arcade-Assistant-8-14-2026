"""Deterministic Vicky Voice capability and safety rules.

Vicky owns the cabinet's active actor contract: profile identity, consent,
voice-entry status, custom vocabulary, and profile broadcast. This module keeps
that authority auditable outside prompt prose, so the model cannot invent new
write privileges or bypass voice safety.

Access tiers:

  readable
      Safe in chat and voice. Reads current profile, active actor, consent,
      microphone/TTS status, profile summary, and Vicky readiness.
  previewable
      Safe in chat and voice because it does not persist state. Shows profile,
      consent, vocabulary, or actor changes before a person applies them.
  writable
      Persistent local state writes. These require chat/UI confirmation and the
      matching HTTP route must reject x-turn-mode: voice.
  route_only
      Cross-panel routing and transitional Blinky-owned lighting lanes. Vicky
      may explain or route them, but she must not claim to own their persistent
      repairs or configuration writes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional


VALID_MODES = {"chat", "voice"}


@dataclass(frozen=True)
class VickyCapabilityFault(Exception):
    code: str
    message: str
    status_code: int = 403
    template_key: str = "backend_rejected_voice_write"

    def __str__(self) -> str:
        return self.message


def normalize_mode(value: Optional[str], *, diagnosis_mode: bool = False) -> str:
    """Resolve an input mode to the cabinet's two supported turn modes."""
    text = str(value or "").strip().lower()
    if text in VALID_MODES:
        return text
    return "voice" if diagnosis_mode else "chat"


def _read_actions() -> Dict[str, Dict[str, Any]]:
    return {
        "read": {
            "write": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        }
    }


def _preview_actions() -> Dict[str, Dict[str, Any]]:
    return {
        "preview": {
            "write": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        }
    }


def _write_actions(*verbs: str) -> Dict[str, Dict[str, Any]]:
    return {
        verb: {
            "write": True,
            "modeAllowed": ["chat"],
            "requiresConfirmation": True,
        }
        for verb in verbs
    }


def _route_actions() -> Dict[str, Dict[str, Any]]:
    return {
        "route": {
            "write": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        }
    }


VICKY_CAPABILITY_REGISTRY: Dict[str, Dict[str, Any]] = {
    "voice.status": {
        "capabilityId": "voice.status",
        "name": "Voice system status",
        "access": "readable",
        "ownerGem": "Vicky",
        "description": "Read microphone, TTS, and voice panel readiness.",
        "actions": _read_actions(),
    },
    "voice.active_actor": {
        "capabilityId": "voice.active_actor",
        "name": "Active cabinet actor",
        "access": "readable",
        "ownerGem": "Vicky",
        "description": "Read the active profile/person using the cabinet.",
        "actions": _read_actions(),
    },
    "voice.consent_status": {
        "capabilityId": "voice.consent_status",
        "name": "Consent status",
        "access": "readable",
        "ownerGem": "Vicky",
        "description": "Read whether profile consent is accepted and which scopes apply.",
        "actions": _read_actions(),
    },
    "voice.profile_summary": {
        "capabilityId": "voice.profile_summary",
        "name": "Profile summary",
        "access": "readable",
        "ownerGem": "Vicky",
        "description": "Read the current profile, player seat, and roster summary.",
        "actions": _read_actions(),
    },
    "voice.readiness": {
        "capabilityId": "voice.readiness",
        "name": "Vicky voice readiness",
        "access": "readable",
        "ownerGem": "Vicky",
        "description": "Read Vicky's current voice, TTS, active actor, consent, and profile broadcast verdict.",
        "actions": _read_actions(),
    },
    "voice.diagnose": {
        "capabilityId": "voice.diagnose",
        "name": "Vicky guided diagnosis",
        "access": "readable",
        "ownerGem": "Vicky",
        "description": "Read one highest-impact Vicky voice/profile issue and one safe next action.",
        "actions": _read_actions(),
    },
    "voice.profile_preview": {
        "capabilityId": "voice.profile_preview",
        "name": "Profile save preview",
        "access": "previewable",
        "ownerGem": "Vicky",
        "description": "Preview profile, consent, vocabulary, and active actor changes.",
        "actions": _preview_actions(),
    },
    "voice.profile_save": {
        "capabilityId": "voice.profile_save",
        "name": "Save and broadcast profile",
        "access": "writable",
        "ownerGem": "Vicky",
        "description": "Persist profile, consent, primary profile, active actor, and broadcast state.",
        "actions": _write_actions("save"),
    },
    "voice.consent_apply": {
        "capabilityId": "voice.consent_apply",
        "name": "Apply profile consent",
        "access": "writable",
        "ownerGem": "Vicky",
        "description": "Persist local consent state.",
        "actions": _write_actions("apply"),
    },
    "voice.vocab_update": {
        "capabilityId": "voice.vocab_update",
        "name": "Update custom voice vocabulary",
        "access": "writable",
        "ownerGem": "Vicky",
        "description": "Persist user-specific speech aliases and custom vocabulary.",
        "actions": _write_actions("update"),
    },
    "voice.active_actor_write": {
        "capabilityId": "voice.active_actor_write",
        "name": "Write active actor",
        "access": "writable",
        "ownerGem": "Vicky",
        "description": "Persist the canonical active actor file.",
        "actions": _write_actions("write"),
    },
    "voice.tendency_write": {
        "capabilityId": "voice.tendency_write",
        "name": "Write profile tendencies",
        "access": "writable",
        "ownerGem": "Vicky",
        "description": "Persist long-term profile tendency files.",
        "actions": _write_actions("update"),
    },
    "lighting.temporary_voice_command": {
        "capabilityId": "lighting.temporary_voice_command",
        "name": "Temporary lighting voice command",
        "access": "route_only",
        "ownerGem": "Blinky",
        "description": "Temporary, non-persistent lighting effects routed from Vicky to Blinky.",
        "actions": _route_actions(),
    },
    "handoff.specialist_panel": {
        "capabilityId": "handoff.specialist_panel",
        "name": "Specialist panel handoff",
        "access": "route_only",
        "ownerGem": "Arcade Assistant",
        "description": "Route repairs and specialist writes to their owning panels.",
        "actions": _route_actions(),
    },
}

CAPABILITY_REGISTRY = VICKY_CAPABILITY_REGISTRY


def capability_tier_summary() -> Dict[str, List[str]]:
    tiers: Dict[str, List[str]] = {}
    for capability_id, entry in VICKY_CAPABILITY_REGISTRY.items():
        tiers.setdefault(str(entry["access"]), []).append(capability_id)
    return {tier: sorted(values) for tier, values in sorted(tiers.items())}


def capability_registry_for_prompt() -> Dict[str, Any]:
    return {
        "owner": "Vicky Voice",
        "capabilities": VICKY_CAPABILITY_REGISTRY,
        "tiers": capability_tier_summary(),
        "voiceSafety": {
            "readsAllowedByVoice": True,
            "persistentWritesAllowedByVoice": False,
            "persistentWritesRequire": "chat_or_ui_confirmation",
            "lightingBoundary": "temporary lighting commands are routed to Blinky and cannot save LED config",
        },
    }


def enforce_capability_action(
    *,
    capability_id: str,
    action: str,
    mode: Optional[str],
    diagnosis_mode: bool = False,
) -> None:
    resolved_mode = normalize_mode(mode, diagnosis_mode=diagnosis_mode)
    capability = VICKY_CAPABILITY_REGISTRY.get(capability_id)
    if not capability:
        raise VickyCapabilityFault(
            code="unknown_capability",
            message=f"Vicky does not own capability '{capability_id}'.",
            status_code=400,
        )

    action_spec = capability.get("actions", {}).get(str(action or "").strip().lower())
    if not action_spec:
        raise VickyCapabilityFault(
            code="unknown_capability_action",
            message=f"Vicky capability '{capability_id}' does not support action '{action}'.",
            status_code=400,
        )

    if resolved_mode not in action_spec.get("modeAllowed", []):
        raise VickyCapabilityFault(
            code="voice_mode_write_rejected",
            message=(
                f"Blocked: '{capability_id}.{action}' changes local cabinet state. "
                "Switch to chat or use the panel controls to confirm it."
            ),
        )


def reject_voice_write(mode: Optional[str], action: str) -> None:
    """Blanket HTTP-route guard for persistent Vicky-owned writes."""
    if normalize_mode(mode) == "voice":
        raise VickyCapabilityFault(
            code="voice_mode_write_rejected",
            message=(
                f"Blocked: '{action}' changes local cabinet state. "
                "Switch to chat or use the panel controls to confirm it."
            ),
        )
