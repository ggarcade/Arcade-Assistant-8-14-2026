"""Deterministic Gunner light-gun conversation rules.

Gunner owns light-gun setup on the cabinet: scanning Retro Shooter first,
recognizing secondary light-gun families, running the guided calibration wizard,
saving local profiles, tuning gunner tendencies, and running readiness/test
probes. This module keeps Gunner's write authority in auditable Python so the
prompt cannot drift the safety rules.

Gunner spans TWO HTTP routers, both mounted under /gunner and /api/local:
  - backend/routers/gunner.py        (prefix /gunner and /api/local/gunner):
    the Feb-redesign router with the calibration wizard, profile save/load,
    tendencies, registry, modes, advice, and the readiness probe.
  - backend/routers/lightguns.py     (prefix /lightguns and /api/local/lightguns):
    the secondary CRUD router with preview/apply calibration, preview/apply
    profiles, profile restore, and preview/apply test runs.
This registry maps Gunner capabilities to endpoints across BOTH routers so the
voice-safety story is auditable in one place even before the routers are
consolidated (a V2 task, see TODO(panel-v2) in lightguns.py).

Gunner has THREE access tiers, in plain language:

  readable    Anyone, including voice, may read it. Device scan, profile list,
              profile load, gun registry, retro modes, hardware advice, the
              readiness probe, and the preview variants of every write
              (calibrate/profile/test preview, tendencies preview). These never
              change calibration or profile state on disk. POST /profile/load,
              POST /gunner/test, and the /preview endpoints are reads despite
              being POSTs: they compute or fetch, they do not persist.
  writable    Permanent calibration and profile writes: capturing/applying
              calibration, saving or applying a profile, applying tendencies,
              restoring a profile from backup, and persisting a test run. Voice
              is NOT allowed. These go through preview then a chat confirmation,
              and the HTTP route is hard-guarded by reject_voice_write in both
              gunner.py and lightguns.py.
  route_only  The legacy calibration WebSocket (/gunner/ws) plus cross-persona
              handoff lanes. A person does not voice-drive these as Gunner
              writes; Gunner recognizes them so it never claims it can.

Two notes on enforcement, so this file agrees with the rest of the cabinet
instead of forking a fourth vocabulary:

  - The POST /gunner/chat endpoint proxies to the persona chat service, whose
    prompt (prompts/gunner.prompt) already carries Gunner's voice-safety rules.
    It is deliberately NOT classified here as a Gunner-owned write capability.
  - backend/routers/gunner.py and backend/routers/lightguns.py hard-guard every
    writable route by calling backend.services.gunner_safety.reject_voice_write.
    That Gunner-owned helper reads the x-turn-mode header and delegates to the
    in-app reject_voice_write(mode, action) defined in this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional


VALID_MODES = {"chat", "voice"}
VALID_SESSION_AUDIENCES = {"master_prep", "customer"}

# Action verbs that persist calibration or profile state to disk. Voice is
# blocked on every one of these. "preview" and "read" are deliberately absent
# because they do not write calibration or profile truth.
WRITE_ACTIONS = {
    "apply",
    "save",
    "restore",
}


@dataclass(frozen=True)
class GunnerCapabilityFault(Exception):
    code: str
    message: str
    status_code: int = 403
    template_key: str = "backend_rejected_voice_write"

    def __str__(self) -> str:
        return self.message


def normalize_mode(value: Optional[str], *, diagnosis_mode: bool = False) -> str:
    """Resolve a turn mode to 'chat' or 'voice'.

    An unknown or missing mode resolves to 'chat' unless diagnosis_mode is set,
    which mirrors the other persona constitutions and the x-turn-mode header
    fail-open behavior used by the route-level voice-write guards.
    """
    text = str(value or "").strip().lower()
    if text in VALID_MODES:
        return text
    return "voice" if diagnosis_mode else "chat"


def normalize_session_audience(value: Optional[str]) -> str:
    text = str(value or "").strip().lower().replace("-", "_")
    return text if text in VALID_SESSION_AUDIENCES else "customer"


# ---------------------------------------------------------------------------
# Action specs, shared by capabilities of the same tier (mirrors Sam and LoRa)
# ---------------------------------------------------------------------------

def _read_actions() -> Dict[str, Dict[str, Any]]:
    """Read and preview: never write, allowed in both chat and voice."""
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


def _writable_actions() -> Dict[str, Dict[str, Any]]:
    """Persistent writes: preview is open, every write verb is chat-only.

    A single shared spec is used for all writable capabilities so the rule is
    uniform and easy to audit: preview never writes and is allowed by voice;
    apply/save/restore all write and are confined to chat after a confirmation.
    """
    spec: Dict[str, Dict[str, Any]] = {
        "preview": {
            "write": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
    }
    for verb in sorted(WRITE_ACTIONS):
        spec[verb] = {
            "write": True,
            "modeAllowed": ["chat"],
            "requiresConfirmation": True,
        }
    return spec


# ---------------------------------------------------------------------------
# Capability registry: Gunner endpoints across the three tiers and both routers
# ---------------------------------------------------------------------------

def _capability(
    capability_id: str,
    name: str,
    access: str,
    target_hint: str,
    safety_status: str,
    actions: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    return {
        "capabilityId": capability_id,
        "name": name,
        "access": access,
        "ownerGem": "Gunner",
        "routeOwner": "gunner_router",
        "targetHint": target_hint,
        "safetyStatus": safety_status,
        "actions": actions,
    }


GUNNER_CAPABILITY_REGISTRY: Dict[str, Dict[str, Any]] = {
    # -- readable: scans, lists, registry, modes, advice, readiness, previews ----
    "gunner.devices": _capability(
        "gunner.devices",
        "Scan and list connected light-gun devices",
        "readable",
        "GET /gunner/devices, GET /lightguns/devices",
        "read_only",
        _read_actions(),
    ),
    "gunner.profiles_read": _capability(
        "gunner.profiles_read",
        "List and load calibration profiles",
        "readable",
        "GET /gunner/profiles, POST /gunner/profile/load (load reads, no write)",
        "read_only",
        _read_actions(),
    ),
    "gunner.registry": _capability(
        "gunner.registry",
        "Gun hardware registry (VID/PID, features, calibration adjustments)",
        "readable",
        "GET /gunner/registry",
        "read_only",
        _read_actions(),
    ),
    "gunner.modes": _capability(
        "gunner.modes",
        "Retro shooter game modes",
        "readable",
        "GET /gunner/modes",
        "read_only",
        _read_actions(),
    ),
    "gunner.advice": _capability(
        "gunner.advice",
        "Hardware-specific calibration advice for detected guns",
        "readable",
        "GET /gunner/advice",
        "read_only",
        _read_actions(),
    ),
    "gunner.readiness": _capability(
        "gunner.readiness",
        "Gunner readiness and diagnosis probes",
        "readable",
        "GET /gunner/readiness, POST /gunner/diagnose, POST /gunner/test",
        "read_only_probe",
        _read_actions(),
    ),
    # -- writable: calibration and profile writes. Voice is rejected. ------------
    "gunner.calibration": _capability(
        "gunner.calibration",
        "Capture and apply light-gun calibration (9-point wizard)",
        "writable",
        "preview POST /lightguns/calibrate/preview; "
        "apply POST /gunner/calibrate/point, /gunner/calibrate, "
        "/gunner/calibrate/stream, /lightguns/calibrate/apply",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "gunner.profile": _capability(
        "gunner.profile",
        "Save or apply a calibration profile",
        "writable",
        "preview POST /lightguns/profile/preview; "
        "save POST /gunner/profile/save; "
        "apply POST /gunner/profile/apply, /lightguns/profile/apply",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "gunner.tendencies": _capability(
        "gunner.tendencies",
        "Apply gunner tendencies (handedness, saved sensitivity)",
        "writable",
        "preview POST /gunner/tendencies/preview; "
        "apply POST /gunner/tendencies/apply",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "gunner.profile_restore": _capability(
        "gunner.profile_restore",
        "Restore a light-gun profile from a backup",
        "writable",
        "restore POST /lightguns/profile/restore",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "gunner.test_run": _capability(
        "gunner.test_run",
        "Persist a light-gun diagnostic test run",
        "writable",
        "preview POST /lightguns/test/preview; "
        "apply POST /lightguns/test/apply",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    # -- route_only: legacy calibration WebSocket. Not a Gunner voice write. ------
    "gunner.calibration_ws": {
        "capabilityId": "gunner.calibration_ws",
        "name": "Legacy real-time calibration WebSocket",
        "access": "route_only",
        "ownerGem": "Gunner",
        "routeOwner": "gunner_router",
        "targetHint": "WebSocket /gunner/ws, /api/local/gunner/ws",
        "safetyStatus": "system_initiated_socket",
        "actions": {},
    },
}

# Cross-persona handoff lanes. Gunner recognizes these so it can route out
# instead of guessing. Gunner never owns or writes them.
for capability_id, target_gem, name in [
    ("controls.cabinet_mapping", "Chuck", "Cabinet controls and button mapping"),
    ("handheld_gamepad.wiz", "Wiz", "Handheld or console gamepad emulator config"),
    ("launchbox.lora", "LoRa", "LaunchBox library and game launching"),
    ("led_lighting.blinky", "Blinky", "Cabinet LED lighting and effects"),
    ("voice_identity.vicky", "Vicky", "Voice identity and speech behavior"),
    ("system_health.doc", "Doc", "System health and cross-cabinet diagnostics"),
    ("score.sam", "Sam", "Scores, leaderboards, and tournaments"),
    ("general_arcade.dewey", "Dewey", "General arcade questions, manuals, and trivia"),
]:
    GUNNER_CAPABILITY_REGISTRY[capability_id] = {
        "capabilityId": capability_id,
        "name": name,
        "access": "route_only",
        "ownerGem": target_gem,
        "routeOwner": target_gem,
        "safetyStatus": "not_gunner_writable",
        "actions": {},
    }


# A short alias so callers that do not need the Gunner-specific name can import a
# stable CAPABILITY_REGISTRY, matching the verification contract used by LoRa.
CAPABILITY_REGISTRY = GUNNER_CAPABILITY_REGISTRY


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def capability_tier_summary() -> Dict[str, List[str]]:
    summary: Dict[str, List[str]] = {
        "readable": [],
        "writable": [],
        "route_only": [],
    }
    for capability in GUNNER_CAPABILITY_REGISTRY.values():
        access = str(capability.get("access") or "unknown")
        capability_id = str(capability.get("capabilityId") or "")
        if capability_id and capability_id not in summary.setdefault(access, []):
            summary[access].append(capability_id)
    return {key: sorted(value) for key, value in summary.items()}


def enforce_capability_action(
    *,
    capability_id: str,
    action: str,
    mode: str = "chat",
) -> None:
    """Validate a capability action dispatched from the chat or voice layer.

    Raises GunnerCapabilityFault when the capability is unknown, when a write is
    asked of a non-writable capability, when voice mode tries to perform a write,
    or when an action is not allowed in the current mode. The HTTP routes also
    hard-guard writes via reject_voice_write; this is the in-app dispatch partner
    of that route guard.
    """
    normalized_mode = normalize_mode(mode)
    capability = GUNNER_CAPABILITY_REGISTRY.get(str(capability_id or "").strip())
    normalized_action = str(action or "").strip().lower()

    if capability is None:
        raise GunnerCapabilityFault(
            code="unknown_capability",
            message=f"Gunner does not own capability '{capability_id}'.",
        )

    access = str(capability.get("access") or "")
    action_spec = (capability.get("actions") or {}).get(normalized_action)
    is_write = normalized_action in WRITE_ACTIONS
    if action_spec is not None:
        is_write = bool(action_spec.get("write", is_write))

    if is_write and access != "writable":
        raise GunnerCapabilityFault(
            code="write_not_allowed_for_capability",
            message=f"Gunner cannot write capability '{capability_id}'.",
        )

    if normalized_mode == "voice" and is_write:
        raise GunnerCapabilityFault(
            code="voice_mode_write_rejected",
            message=(
                f"Voice mode cannot perform '{action}' on '{capability_id}'. "
                "Switch to chat to confirm the change."
            ),
        )

    if action_spec is None:
        raise GunnerCapabilityFault(
            code="unknown_capability_action",
            message=f"Action '{action}' is not registered for '{capability_id}'.",
        )

    allowed_modes = action_spec.get("modeAllowed") or ["chat"]
    if normalized_mode not in allowed_modes:
        raise GunnerCapabilityFault(
            code="mode_not_allowed_for_action",
            message=(
                f"Action '{action}' on '{capability_id}' is not allowed in "
                f"{normalized_mode} mode. Switch to chat to confirm it."
            ),
        )


def reject_voice_write(mode: Optional[str], action: str) -> None:
    """Hard guard for permanent-write endpoints. Voice mode is rejected.

    Voice can still scan devices, list profiles, read advice, and stage previews,
    because those do not write calibration or profile state to disk. This mirrors
    the other persona constitutions so the rule lives in one auditable place per
    persona.
    """
    if normalize_mode(mode) == "voice":
        raise GunnerCapabilityFault(
            code="voice_mode_write_rejected",
            message=f"Voice mode cannot perform '{action}'. Switch to chat to confirm.",
        )


def capability_registry_for_prompt() -> Dict[str, Any]:
    """JSON-serializable view injected into Gunner's system prompt context."""
    return {
        "modeRules": {
            "chat": "May read everything, stage previews, and perform confirmed "
                    "calibration, profile, tendencies, restore, and test writes.",
            "voice": "Scan devices, list and load profiles, read advice and the "
                     "registry, and stage previews. Calibration, profile, "
                     "tendencies, restore, and test writes must switch to chat.",
        },
        "sessionAudiences": {
            "master_prep": "More detail for the builder/operator.",
            "customer": "Shorter, friendlier cabinet-user language.",
        },
        "tierSummary": capability_tier_summary(),
        "capabilities": GUNNER_CAPABILITY_REGISTRY,
    }
