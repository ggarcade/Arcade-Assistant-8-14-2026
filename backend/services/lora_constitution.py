"""Deterministic LaunchBox LoRa conversation rules.

LoRa owns the LaunchBox game library on the cabinet: resolving titles, browsing
and filtering the library, reporting platform/genre/stats, launching games, and
managing per-game shader presets. This module keeps LoRa's write authority in
auditable Python so the prompt cannot drift the safety rules.

LoRa has THREE access tiers, in plain language:

  readable    Anyone, including voice, may read it. Resolve, library browse,
              game detail, platforms, genres, random pick, stats, plugin status,
              read-only diagnostics, image stats, and shader reads/previews.
              These never change state on disk.
  ephemeral   Voice may launch and play games. Launching is LoRa's core job and
              the user can always exit the game, so a launch is reversible by
              nature. A launch starts a process; it does not write config files.
  writable    Permanent config changes: applying, reverting, or deleting a
              shader; the RetroArch autofix; the emulator redetect; and the image
              cache refresh. Voice is NOT allowed. These go through chat
              confirmation, and the HTTP route is hard-guarded by
              reject_voice_write in launchbox.py.

Two notes on enforcement, so this file agrees with the rest of the cabinet
instead of forking a third vocabulary:

  - The POST /chat endpoint proxies to the Node.js gateway, whose system prompt
    already carries LoRa's voice-safety rules. It is deliberately NOT classified
    here as a LoRa-owned write capability; the gateway owns that turn.
  - backend/routers/launchbox.py hard-guards every writable route by calling
    controller_shared.reject_voice_write(request, action). That shared helper
    reads the x-turn-mode header and is the HTTP partner of the in-app
    reject_voice_write(mode, action) defined in this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional


VALID_MODES = {"chat", "voice"}
VALID_SESSION_AUDIENCES = {"master_prep", "customer"}

# Action verbs that persist emulator or image config to disk. Voice is blocked on
# every one of these. "preview", "read", "launch", and "play" are deliberately
# absent because they do not write config truth.
WRITE_ACTIONS = {
    "apply",
    "revert",
    "delete",
    "autofix",
    "redetect",
    "refresh",
}

# Launch verbs start a game process. They are reversible (the user can exit) and
# write no config, so voice is allowed.
EPHEMERAL_ACTIONS = {"launch", "play"}


@dataclass(frozen=True)
class LoraCapabilityFault(Exception):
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
    fail-open behavior in controller_shared.reject_voice_write.
    """
    text = str(value or "").strip().lower()
    if text in VALID_MODES:
        return text
    return "voice" if diagnosis_mode else "chat"


def normalize_session_audience(value: Optional[str]) -> str:
    text = str(value or "").strip().lower().replace("-", "_")
    return text if text in VALID_SESSION_AUDIENCES else "customer"


# ---------------------------------------------------------------------------
# Action specs, shared by capabilities of the same tier (mirrors Sam and Chuck)
# ---------------------------------------------------------------------------

def _read_actions() -> Dict[str, Dict[str, Any]]:
    """Read and preview: never write, allowed in both chat and voice."""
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
    """Launch and play a game: reversible by nature, allowed by voice.

    Launching starts a game process. The user can exit at any time and nothing
    is written to a config file, so voice is allowed without a chat confirmation.
    """
    return {
        "launch": {
            "write": False,
            "ephemeral": True,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
        "play": {
            "write": False,
            "ephemeral": True,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
    }


def _writable_actions() -> Dict[str, Dict[str, Any]]:
    """Persistent writes: preview is open, every write verb is chat-only.

    A single shared spec is used for all writable capabilities so the rule is
    uniform and easy to audit: preview never writes and is allowed by voice;
    apply/revert/delete/autofix/redetect/refresh all write and are confined to
    chat after a confirmation.
    """
    spec: Dict[str, Dict[str, Any]] = {
        "preview": {
            "write": False,
            "ephemeral": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
    }
    for verb in sorted(WRITE_ACTIONS):
        spec[verb] = {
            "write": True,
            "ephemeral": False,
            "modeAllowed": ["chat"],
            "requiresConfirmation": True,
        }
    return spec


# ---------------------------------------------------------------------------
# Capability registry: LoRa's endpoints across the three tiers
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
        "ownerGem": "LoRa",
        "routeOwner": "launchbox_router",
        "targetHint": target_hint,
        "safetyStatus": safety_status,
        "actions": actions,
    }


LORA_CAPABILITY_REGISTRY: Dict[str, Dict[str, Any]] = {
    # -- readable: library, platforms, stats, diagnostics reads, shader reads ----
    "lora.library_browse": _capability(
        "lora.library_browse",
        "Browse, search, and pick games from the library",
        "readable",
        "GET /api/launchbox/games, /game/{id}, /random",
        "read_only",
        _read_actions(),
    ),
    "lora.resolve": _capability(
        "lora.resolve",
        "Resolve a typed or spoken title to a library game",
        "readable",
        "GET /api/launchbox/resolve, /diagnostics/resolve",
        "read_only",
        _read_actions(),
    ),
    "lora.platforms": _capability(
        "lora.platforms",
        "Platforms, platform aliases, and genres",
        "readable",
        "GET /api/launchbox/platforms, /platform-aliases, /genres",
        "read_only",
        _read_actions(),
    ),
    "lora.stats": _capability(
        "lora.stats",
        "Library statistics and image cache statistics",
        "readable",
        "GET /api/launchbox/stats, /images/stats",
        "read_only",
        _read_actions(),
    ),
    "lora.plugin_status": _capability(
        "lora.plugin_status",
        "LaunchBox plugin connection status",
        "readable",
        "GET /api/launchbox/plugin-status",
        "read_only",
        _read_actions(),
    ),
    "lora.diagnostics_read": _capability(
        "lora.diagnostics_read",
        "Read-only launch diagnostics (no state change)",
        "readable",
        "GET /api/launchbox/diagnostics/dry-run, /diagnostics/adapters, "
        "/diagnostics/claim, /diagnostics/resolve",
        "read_only",
        _read_actions(),
    ),
    "lora.shaders_read": _capability(
        "lora.shaders_read",
        "Available shaders and per-game shader reads/previews",
        "readable",
        "GET /api/launchbox/shaders/available, /shaders/game/{id}, /shaders/preview",
        "read_only",
        _read_actions(),
    ),
    # -- ephemeral: launching a game is reversible, so voice may do it -----------
    "lora.launch": _capability(
        "lora.launch",
        "Launch a game by id or by title",
        "ephemeral",
        "POST /api/launchbox/launch/{game_id}, /launch-by-title",
        "reversible_user_can_exit",
        _ephemeral_actions(),
    ),
    "lora.frontend_launch": _capability(
        "lora.frontend_launch",
        "Launch through a front-end (RetroFE, Pegasus, BigBox/LaunchBox)",
        "ephemeral",
        "POST /api/launchbox/retrofe/launch, /pegasus/launch, "
        "/frontend/launchbox/launch",
        "reversible_user_can_exit",
        _ephemeral_actions(),
    ),
    "lora.local_play": _capability(
        "lora.local_play",
        "Play a game through the local proxy route",
        "ephemeral",
        "POST /api/local/launchbox/play",
        "reversible_user_can_exit",
        _ephemeral_actions(),
    ),
    # -- writable: permanent config writes. Voice is rejected. -------------------
    "lora.shader_apply": _capability(
        "lora.shader_apply",
        "Apply a shader preset to a game",
        "writable",
        "POST /api/launchbox/shaders/apply",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "lora.shader_revert": _capability(
        "lora.shader_revert",
        "Revert a shader preset from a backup",
        "writable",
        "POST /api/launchbox/shaders/revert",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "lora.shader_delete": _capability(
        "lora.shader_delete",
        "Delete a game's shader binding",
        "writable",
        "DELETE /api/launchbox/shaders/game/{game_id}",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "lora.diagnostics_autofix": _capability(
        "lora.diagnostics_autofix",
        "Auto-fix the RetroArch direct-launch configuration",
        "writable",
        "POST /api/launchbox/diagnostics/autofix/retroarch",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "lora.emulators_redetect": _capability(
        "lora.emulators_redetect",
        "Re-detect emulator configs from LaunchBox Emulators.xml",
        "writable",
        "POST /api/launchbox/diagnostics/emulators/redetect",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "lora.images_refresh": _capability(
        "lora.images_refresh",
        "Refresh and persist the image scanner cache",
        "writable",
        "POST /api/launchbox/images/refresh",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
}

# Cross-persona handoff lanes. LoRa recognizes these so it can route out instead
# of guessing. LoRa never owns or writes them.
for capability_id, target_gem, name in [
    ("controls.cabinet_mapping", "Chuck", "Cabinet controls and button mapping"),
    ("handheld_gamepad.wiz", "Wiz", "Handheld or console gamepad emulator config"),
    ("lightguns.gunner", "Gunner", "Light gun setup and calibration"),
    ("led_lighting.blinky", "Blinky", "Cabinet LED lighting and effects"),
    ("voice_identity.vicky", "Vicky", "Voice identity and speech behavior"),
    ("system_health.doc", "Doc", "System health and cross-cabinet diagnostics"),
    ("score.sam", "Sam", "Scores, leaderboards, and tournaments"),
    ("general_arcade.dewey", "Dewey", "General arcade questions, manuals, and trivia"),
]:
    LORA_CAPABILITY_REGISTRY[capability_id] = {
        "capabilityId": capability_id,
        "name": name,
        "access": "route_only",
        "ownerGem": target_gem,
        "routeOwner": target_gem,
        "safetyStatus": "not_lora_writable",
        "actions": {},
    }


# A short alias so callers that do not need the LoRa-specific name can import a
# stable CAPABILITY_REGISTRY, matching the verification contract in the handoff.
CAPABILITY_REGISTRY = LORA_CAPABILITY_REGISTRY


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def capability_tier_summary() -> Dict[str, List[str]]:
    summary: Dict[str, List[str]] = {
        "readable": [],
        "ephemeral": [],
        "writable": [],
        "route_only": [],
    }
    for capability in LORA_CAPABILITY_REGISTRY.values():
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

    Raises LoraCapabilityFault when the capability is unknown, when a write is
    asked of a non-writable capability, when voice mode tries to perform a write,
    or when an action is not allowed in the current mode. The HTTP routes also
    hard-guard writes via reject_voice_write; this is the in-app dispatch partner
    of that route guard.
    """
    normalized_mode = normalize_mode(mode)
    capability = LORA_CAPABILITY_REGISTRY.get(str(capability_id or "").strip())
    normalized_action = str(action or "").strip().lower()

    if capability is None:
        raise LoraCapabilityFault(
            code="unknown_capability",
            message=f"LoRa does not own capability '{capability_id}'.",
        )

    access = str(capability.get("access") or "")
    action_spec = (capability.get("actions") or {}).get(normalized_action)
    is_write = normalized_action in WRITE_ACTIONS
    if action_spec is not None:
        is_write = bool(action_spec.get("write", is_write))

    if is_write and access != "writable":
        raise LoraCapabilityFault(
            code="write_not_allowed_for_capability",
            message=f"LoRa cannot write capability '{capability_id}'.",
        )

    if normalized_mode == "voice" and is_write:
        raise LoraCapabilityFault(
            code="voice_mode_write_rejected",
            message=(
                f"Voice mode cannot perform '{action}' on '{capability_id}'. "
                "Switch to chat to confirm the change."
            ),
        )

    if action_spec is None:
        raise LoraCapabilityFault(
            code="unknown_capability_action",
            message=f"Action '{action}' is not registered for '{capability_id}'.",
        )

    allowed_modes = action_spec.get("modeAllowed") or ["chat"]
    if normalized_mode not in allowed_modes:
        raise LoraCapabilityFault(
            code="mode_not_allowed_for_action",
            message=(
                f"Action '{action}' on '{capability_id}' is not allowed in "
                f"{normalized_mode} mode. Switch to chat to confirm it."
            ),
        )


def reject_voice_write(mode: Optional[str], action: str) -> None:
    """Hard guard for permanent-write endpoints. Voice mode is rejected.

    Voice can still read the library and launch or play games, because those do
    not write emulator or image config to disk. This mirrors the other persona
    constitutions so the rule lives in one auditable place per persona.
    """
    if normalize_mode(mode) == "voice":
        raise LoraCapabilityFault(
            code="voice_mode_write_rejected",
            message=f"Voice mode cannot perform '{action}'. Switch to chat to confirm.",
        )


def capability_registry_for_prompt() -> Dict[str, Any]:
    """JSON-serializable view injected into LoRa's system prompt context."""
    return {
        "modeRules": {
            "chat": "May read everything, launch games, and perform confirmed "
                    "shader, diagnostics, and image writes.",
            "voice": "Read the library, launch and play games. Permanent shader, "
                     "diagnostics, and image writes must switch to chat.",
        },
        "sessionAudiences": {
            "master_prep": "More detail for the builder/operator.",
            "customer": "Shorter, friendlier cabinet-user language.",
        },
        "tierSummary": capability_tier_summary(),
        "capabilities": LORA_CAPABILITY_REGISTRY,
    }
