"""Deterministic Doc system-health conversation rules.

Doc is the cabinet's system-health monitor: it reads CPU/RAM/disk/network
vitals, the hardware bio scan, running processes, active and historical alerts,
dependency status, and the cross-panel diagnostic aggregator. Doc's only
mutating actions are dismissing an alert and queuing an optimization review.
This module keeps Doc's write authority in auditable Python so the prompt
cannot drift the safety rules.

Doc spans TWO HTTP routers:
  - backend/routers/doc_diagnostics.py (mounted at /api/doc and /api/local/doc):
    the Doc-specific bio scan, vitals, alerts, and process reads plus the
    real-time health-event WebSocket. Every HTTP endpoint here is a read.
  - backend/routers/health.py          (mounted at /api/local/health):
    the broader system-health reads (summary, performance, processes,
    hardware, alerts active/history, diagnose) plus the two writable actions
    (alert dismiss and optimize).
This registry maps Doc capabilities to endpoints across BOTH routers so the
voice-safety story is auditable in one place.

Doc has THREE access tiers, in plain language:

  readable    Anyone, including voice, may read it. Vitals, bio scan, process
              lists, hardware inventory, active/historical alerts, dependency
              summaries, and the cross-panel diagnose aggregator. These never
              change state on disk.
  writable    Permanent actions: dismissing an alert (writes to the alert
              store) and queuing an optimization review (logs to changes.jsonl).
              Voice is NOT allowed. These go through chat confirmation, and the
              HTTP route is hard-guarded by reject_voice_write in health.py.
  route_only  The real-time health-event WebSocket plus cross-persona handoff
              lanes. A person does not voice-drive these as Doc writes; Doc
              recognizes them so it never claims it can.

Two notes on enforcement, so this file agrees with the rest of the cabinet
instead of forking yet another vocabulary:

  - The POST /api/local/doc/chat endpoint proxies to the Doc chat service,
    whose prompt (prompts/doc.prompt) already carries Doc's voice-safety rules.
    It is deliberately NOT classified here as a Doc-owned write capability.
  - backend/routers/health.py hard-guards every writable route by calling
    controller_shared.reject_voice_write(request, action). That shared helper
    reads the x-turn-mode header and is the HTTP partner of the in-app
    reject_voice_write(mode, action) defined in this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional


VALID_MODES = {"chat", "voice"}
VALID_SESSION_AUDIENCES = {"master_prep", "customer"}

# Action verbs that persist alert or action state. Voice is blocked on every one
# of these. "read" is deliberately absent because it does not write truth.
WRITE_ACTIONS = {"dismiss", "optimize"}


@dataclass(frozen=True)
class DocCapabilityFault(Exception):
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
# Action specs, shared by capabilities of the same tier (mirrors Sam and LoRa)
# ---------------------------------------------------------------------------

def _read_actions() -> Dict[str, Dict[str, Any]]:
    """Read: never writes, allowed in both chat and voice."""
    return {
        "read": {
            "write": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
    }


def _writable_actions(*verbs: str) -> Dict[str, Dict[str, Any]]:
    """Persistent writes: every write verb is chat-only.

    Each writable capability owns only its real action verb. That keeps
    alert-dismiss and optimize auditable as separate routes while preserving the
    same modeAllowed/requiresConfirmation contract used by the other V1 panels.
    Unlike Gunner/LoRa there is no preview step, because Doc's writes (alert
    dismiss, optimize) have no preview endpoint.
    """
    spec: Dict[str, Dict[str, Any]] = {}
    for verb in sorted({str(value).strip().lower() for value in verbs if value}):
        if verb not in WRITE_ACTIONS:
            raise ValueError(f"Unknown Doc write verb: {verb}")
        spec[verb] = {
            "write": True,
            "modeAllowed": ["chat"],
            "requiresConfirmation": True,
        }
    return spec


# ---------------------------------------------------------------------------
# Capability registry: Doc's endpoints across the three tiers and both routers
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
        "ownerGem": "Doc",
        "routeOwner": "doc_router",
        "targetHint": target_hint,
        "safetyStatus": safety_status,
        "actions": actions,
    }


DOC_CAPABILITY_REGISTRY: Dict[str, Dict[str, Any]] = {
    # -- readable: vitals, bio, processes, hardware, alerts, diagnose ------------
    # doc_diagnostics.py (prefix /api/doc): all reads.
    "doc.bio": _capability(
        "doc.bio",
        "Hardware bio scan",
        "readable",
        "GET /api/doc/bio",
        "read_only",
        _read_actions(),
    ),
    "doc.vitals": _capability(
        "doc.vitals",
        "System vitals (CPU, RAM, drive latency, hardware)",
        "readable",
        "GET /api/doc/vitals",
        "read_only",
        _read_actions(),
    ),
    "doc.alerts": _capability(
        "doc.alerts",
        "Active alert evaluation (Doc diagnostics view)",
        "readable",
        "GET /api/doc/alerts",
        "read_only",
        _read_actions(),
    ),
    "doc.processes": _capability(
        "doc.processes",
        "Running process list (Doc diagnostics view)",
        "readable",
        "GET /api/doc/processes",
        "read_only",
        _read_actions(),
    ),
    # health.py (prefix /api/local/health): broader reads.
    "doc.health_check": _capability(
        "doc.health_check",
        "Basic health check summary",
        "readable",
        "GET /api/local/health",
        "read_only",
        _read_actions(),
    ),
    "doc.health_summary": _capability(
        "doc.health_summary",
        "Extended health summary with dependency checks",
        "readable",
        "GET /api/local/health/summary",
        "read_only",
        _read_actions(),
    ),
    "doc.appliance_readiness": _capability(
        "doc.appliance_readiness",
        "Cabinet appliance-readiness verdict",
        "readable",
        "GET /api/local/health/appliance-readiness",
        "read_only",
        _read_actions(),
    ),
    "doc.cabinet_overview": _capability(
        "doc.cabinet_overview",
        "Nine-panel cabinet overview",
        "readable",
        "GET /api/local/health/cabinet-overview",
        "read_only",
        _read_actions(),
    ),
    "doc.performance": _capability(
        "doc.performance",
        "CPU/RAM/disk/network performance snapshot",
        "readable",
        "GET /api/local/health/performance",
        "read_only",
        _read_actions(),
    ),
    "doc.performance_timeseries": _capability(
        "doc.performance_timeseries",
        "Recent performance samples",
        "readable",
        "GET /api/local/health/performance/timeseries",
        "read_only",
        _read_actions(),
    ),
    "doc.health_processes": _capability(
        "doc.health_processes",
        "Running process list (general health view)",
        "readable",
        "GET /api/local/health/processes",
        "read_only",
        _read_actions(),
    ),
    "doc.hardware": _capability(
        "doc.hardware",
        "Hardware inventory",
        "readable",
        "GET /api/local/health/hardware",
        "read_only",
        _read_actions(),
    ),
    "doc.alerts_active": _capability(
        "doc.alerts_active",
        "Active alerts with performance context",
        "readable",
        "GET /api/local/health/alerts/active",
        "read_only",
        _read_actions(),
    ),
    "doc.alerts_history": _capability(
        "doc.alerts_history",
        "Historical alerts",
        "readable",
        "GET /api/local/health/alerts/history",
        "read_only",
        _read_actions(),
    ),
    "doc.diagnose": _capability(
        "doc.diagnose",
        "Cross-panel diagnostic aggregator",
        "readable",
        "GET /api/local/health/diagnose",
        "read_only",
        _read_actions(),
    ),
    # -- writable: alert dismiss and optimize. Voice is rejected. ----------------
    "doc.alert_dismiss": _capability(
        "doc.alert_dismiss",
        "Dismiss an active alert",
        "writable",
        "POST /api/local/health/alerts/{alert_id}/dismiss",
        "chat_confirm",
        _writable_actions("dismiss"),
    ),
    "doc.optimize": _capability(
        "doc.optimize",
        "Queue an optimization review action",
        "writable",
        "POST /api/local/health/actions/optimize",
        "chat_confirm",
        _writable_actions("optimize"),
    ),
    # -- route_only: real-time health-event WebSocket. Not a Doc voice write. -----
    "doc.events_ws": {
        "capabilityId": "doc.events_ws",
        "name": "Real-time health-event WebSocket",
        "access": "route_only",
        "ownerGem": "Doc",
        "routeOwner": "doc_router",
        "targetHint": "WebSocket /api/doc/ws/events",
        "safetyStatus": "system_initiated_socket",
        "actions": {},
    },
}

# Cross-persona handoff lanes. Doc recognizes these so it can route out instead
# of guessing. Doc never owns or writes them. These are the same eight lanes the
# other constitutions use, with Doc's own lane swapped for Gunner's.
for capability_id, target_gem, name in [
    ("controls.cabinet_mapping", "Chuck", "Cabinet controls and button mapping"),
    ("handheld_gamepad.wiz", "Wiz", "Handheld or console gamepad emulator config"),
    ("launchbox.lora", "LoRa", "LaunchBox library and game launching"),
    ("led_lighting.blinky", "Blinky", "Cabinet LED lighting and effects"),
    ("voice_identity.vicky", "Vicky", "Voice identity and speech behavior"),
    ("lightguns.gunner", "Gunner", "Light gun setup and calibration"),
    ("score.sam", "Sam", "Scores, leaderboards, and tournaments"),
    ("general_arcade.dewey", "Dewey", "General arcade questions, manuals, and trivia"),
]:
    DOC_CAPABILITY_REGISTRY[capability_id] = {
        "capabilityId": capability_id,
        "name": name,
        "access": "route_only",
        "ownerGem": target_gem,
        "routeOwner": target_gem,
        "safetyStatus": "not_doc_writable",
        "actions": {},
    }


# A short alias so callers that do not need the Doc-specific name can import a
# stable CAPABILITY_REGISTRY, matching the verification contract used by the
# other persona constitutions.
CAPABILITY_REGISTRY = DOC_CAPABILITY_REGISTRY


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def capability_tier_summary() -> Dict[str, List[str]]:
    summary: Dict[str, List[str]] = {
        "readable": [],
        "writable": [],
        "route_only": [],
    }
    for capability in DOC_CAPABILITY_REGISTRY.values():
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

    Raises DocCapabilityFault when the capability is unknown, when a write is
    asked of a non-writable capability, when voice mode tries to perform a write,
    or when an action is not allowed in the current mode. The HTTP routes also
    hard-guard writes via reject_voice_write; this is the in-app dispatch partner
    of that route guard.
    """
    normalized_mode = normalize_mode(mode)
    capability = DOC_CAPABILITY_REGISTRY.get(str(capability_id or "").strip())
    normalized_action = str(action or "").strip().lower()

    if capability is None:
        raise DocCapabilityFault(
            code="unknown_capability",
            message=f"Doc does not own capability '{capability_id}'.",
        )

    access = str(capability.get("access") or "")
    action_spec = (capability.get("actions") or {}).get(normalized_action)
    is_write = normalized_action in WRITE_ACTIONS
    if action_spec is not None:
        is_write = bool(action_spec.get("write", is_write))

    if is_write and access != "writable":
        raise DocCapabilityFault(
            code="write_not_allowed_for_capability",
            message=f"Doc cannot write capability '{capability_id}'.",
        )

    if normalized_mode == "voice" and is_write:
        raise DocCapabilityFault(
            code="voice_mode_write_rejected",
            message=(
                f"Voice mode cannot perform '{action}' on '{capability_id}'. "
                "Switch to chat to confirm the change."
            ),
        )

    if action_spec is None:
        raise DocCapabilityFault(
            code="unknown_capability_action",
            message=f"Action '{action}' is not registered for '{capability_id}'.",
        )

    allowed_modes = action_spec.get("modeAllowed") or ["chat"]
    if normalized_mode not in allowed_modes:
        raise DocCapabilityFault(
            code="mode_not_allowed_for_action",
            message=(
                f"Action '{action}' on '{capability_id}' is not allowed in "
                f"{normalized_mode} mode. Switch to chat to confirm it."
            ),
        )


def reject_voice_write(mode: Optional[str], action: str) -> None:
    """Hard guard for permanent-write endpoints. Voice mode is rejected.

    Voice can still read every health metric, alert, process, and diagnostic,
    because those do not write alert or action state to disk. This mirrors the
    other persona constitutions so the rule lives in one auditable place per
    persona.
    """
    if normalize_mode(mode) == "voice":
        raise DocCapabilityFault(
            code="voice_mode_write_rejected",
            message=f"Voice mode cannot perform '{action}'. Switch to chat to confirm.",
        )


def capability_registry_for_prompt() -> Dict[str, Any]:
    """JSON-serializable view injected into Doc's system prompt context."""
    return {
        "modeRules": {
            "chat": "May read every health metric, alert, process, and "
                    "diagnostic, and perform confirmed alert-dismiss and "
                    "optimize actions.",
            "voice": "Read all vitals, alerts, processes, and diagnostics. "
                     "Dismissing alerts and triggering optimization must switch "
                     "to chat.",
        },
        "sessionAudiences": {
            "master_prep": "More detail for the builder/operator.",
            "customer": "Shorter, friendlier cabinet-user language.",
        },
        "tierSummary": capability_tier_summary(),
        "capabilities": DOC_CAPABILITY_REGISTRY,
    }
