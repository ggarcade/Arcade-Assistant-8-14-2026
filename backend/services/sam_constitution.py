"""Deterministic ScoreKeeper Sam conversation rules.

Sam owns local-first arcade scorekeeping: manual score submission, the MAME
high-score watcher feed, leaderboards, tournaments, score review, player
sessions, initials mappings, hidden scores, and households. This module keeps
routing, response templates, and write authority in auditable Python so the
prompt cannot drift the safety rules.

Sam has FOUR access tiers, in plain language:

  readable    Anyone, including voice, may read it. Leaderboards, top scores,
              coverage, player stats, MAME status, review queue. No file write.
  session     Voice may start or end a player session. This is operational play
              state, not score truth, so it is allowed by voice. It does not
              submit, change, or delete any score.
  writable    Persistent score and tournament writes. Voice is NOT allowed.
              These go through preview then a chat confirmation, and the HTTP
              route is hard-guarded by reject_voice_write in scorekeeper.py.
  route_only  System-initiated events (game autosubmit, launch start/end, MAME
              sync). A person does not trigger these by voice; the cabinet does.
              Sam recognizes them so it never claims a user can voice-drive them.

This file is the backend partner of two existing safety layers and is written
to agree with both, not to fork a third vocabulary:

  - frontend/src/panels/scorekeeper/samActionSafety.js classifies chat/voice
    action intents (switch_view, score_submit, create_tournament, ...). The
    capability ids and write rules here line up with those classifications.
  - backend/services/scorekeeper/score_write_contract.py owns HOW a score is
    written to scores.jsonl. This constitution owns WHO and WHICH MODE may
    trigger a write endpoint. The two are complementary, not overlapping.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Dict, List, Optional


VALID_MODES = {"chat", "voice"}
VALID_SESSION_AUDIENCES = {"master_prep", "customer"}

# Action verbs that persist score or tournament truth to disk. Voice is blocked
# on every one of these. "preview", "read", "start", and "end" are deliberately
# absent because they do not write score truth.
WRITE_ACTIONS = {
    "apply",
    "create",
    "submit",
    "report",
    "generate",
    "archive",
    "review",
    "undo",
    "restore",
    "delete",
    "hide",
    "unhide",
}

# Session verbs are operational, not score truth, and voice is allowed.
SESSION_ACTIONS = {"start", "end"}


@dataclass(frozen=True)
class SamCapabilityFault(Exception):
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
# Action specs, shared by capabilities of the same tier (mirrors Blinky)
# ---------------------------------------------------------------------------

def _read_actions() -> Dict[str, Dict[str, Any]]:
    """Read and preview: never write, allowed in both chat and voice."""
    return {
        "read": {
            "write": False,
            "session": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
        "preview": {
            "write": False,
            "session": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
    }


def _session_actions() -> Dict[str, Dict[str, Any]]:
    """Start and end a play session: operational state, allowed by voice."""
    return {
        "start": {
            "write": False,
            "session": True,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
        "end": {
            "write": False,
            "session": True,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
    }


def _writable_actions() -> Dict[str, Dict[str, Any]]:
    """Persistent writes: preview is open, every write verb is chat-only.

    A single shared spec is used for all writable capabilities so the rule is
    uniform and easy to audit: preview never writes and is allowed by voice;
    apply/create/delete/report/generate/archive/review/undo/restore all write
    and are confined to chat after a confirmation.
    """
    spec: Dict[str, Dict[str, Any]] = {
        "preview": {
            "write": False,
            "session": False,
            "modeAllowed": ["chat", "voice"],
            "requiresConfirmation": False,
        },
    }
    for verb in sorted(WRITE_ACTIONS):
        spec[verb] = {
            "write": True,
            "session": False,
            "modeAllowed": ["chat"],
            "requiresConfirmation": True,
        }
    return spec


# ---------------------------------------------------------------------------
# Capability registry: ~36 capabilities across the four tiers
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
        "ownerGem": "Sam",
        "routeOwner": "scorekeeper_router",
        "targetHint": target_hint,
        "safetyStatus": safety_status,
        "actions": actions,
    }


SAM_CAPABILITY_REGISTRY: Dict[str, Dict[str, Any]] = {
    # -- readable: scores, leaderboards, stats, status. Voice may read all. -----
    "sam.leaderboard": _capability(
        "sam.leaderboard",
        "Leaderboard and top scores",
        "readable",
        "GET /api/local/scorekeeper/leaderboard, /top-score, /leaderboard/*",
        "read_only",
        _read_actions(),
    ),
    "sam.highscores": _capability(
        "sam.highscores",
        "Cabinet and per-game high scores",
        "readable",
        "GET /api/local/scorekeeper/highscores/*, /by-game",
        "read_only",
        _read_actions(),
    ),
    "sam.coverage": _capability(
        "sam.coverage",
        "Score coverage report",
        "readable",
        "GET /api/local/scorekeeper/coverage",
        "read_only",
        _read_actions(),
    ),
    "sam.review_queue": _capability(
        "sam.review_queue",
        "Score review queue (read)",
        "readable",
        "GET /api/local/scorekeeper/attempts/review-queue",
        "read_only",
        _read_actions(),
    ),
    "sam.tournaments_read": _capability(
        "sam.tournaments_read",
        "Tournament list, active bracket, and resume info",
        "readable",
        "GET /api/local/scorekeeper/tournaments, /tournaments/active, "
        "/tournaments/{id}, /resume/{id}",
        "read_only",
        _read_actions(),
    ),
    "sam.current_game": _capability(
        "sam.current_game",
        "Current-game points-to-beat context",
        "readable",
        "GET /api/local/scorekeeper/current-game/context",
        "read_only",
        _read_actions(),
    ),
    "sam.active_arcade_session": _capability(
        "sam.active_arcade_session",
        "Active LoRa-launched arcade session and tournament binding evidence",
        "readable",
        "GET /api/local/scorekeeper/active-arcade-session, "
        "/tournaments/winner-candidates",
        "read_only",
        _read_actions(),
    ),
    "sam.player_stats": _capability(
        "sam.player_stats",
        "Player stats and tendencies",
        "readable",
        "GET /api/local/scorekeeper/sam/stats, /tendencies/*",
        "read_only",
        _read_actions(),
    ),
    "sam.champions": _capability(
        "sam.champions",
        "Champions and top dog",
        "readable",
        "GET /api/local/scorekeeper/champions, /champions/{name}, /topdog",
        "read_only",
        _read_actions(),
    ),
    "sam.initials_read": _capability(
        "sam.initials_read",
        "Initials mappings (read and resolve)",
        "readable",
        "GET /api/local/scorekeeper/sam/initials, /sam/initials/resolve/{initials}",
        "read_only",
        _read_actions(),
    ),
    "sam.hidden_scores_read": _capability(
        "sam.hidden_scores_read",
        "Hidden scores (read)",
        "readable",
        "GET /api/local/scorekeeper/sam/hidden-scores",
        "read_only",
        _read_actions(),
    ),
    "sam.households_read": _capability(
        "sam.households_read",
        "Households and members (read)",
        "readable",
        "GET /api/local/scorekeeper/sam/households, /sam/households/{id}, "
        "/sam/households/{id}/members",
        "read_only",
        _read_actions(),
    ),
    "sam.mame_status": _capability(
        "sam.mame_status",
        "MAME high-score watcher and plugin health",
        "readable",
        "GET /api/local/scorekeeper/mame/status, /plugin/health",
        "read_only",
        _read_actions(),
    ),
    "sam.session_current": _capability(
        "sam.session_current",
        "Current player session (read)",
        "readable",
        "GET /api/local/scorekeeper/session/current",
        "read_only",
        _read_actions(),
    ),
    # -- session: voice may start/end a play session (operational, not score) ---
    "sam.player_session": _capability(
        "sam.player_session",
        "Start or end a player session",
        "session",
        "POST /api/local/scorekeeper/session/start, /session/end",
        "operational_not_score_truth",
        _session_actions(),
    ),
    # -- writable: persistent score/tournament writes. Voice is rejected. -------
    "sam.score_submit": _capability(
        "sam.score_submit",
        "Submit a score (preview then apply)",
        "writable",
        "POST /api/local/scorekeeper/submit/preview (open), /submit/apply (chat), "
        "/submit (chat, legacy)",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "sam.score_review": _capability(
        "sam.score_review",
        "Approve or reject a queued score attempt",
        "writable",
        "POST /api/local/scorekeeper/attempts/{attempt_id}/review",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "sam.score_undo": _capability(
        "sam.score_undo",
        "Undo the last ScoreKeeper change",
        "writable",
        "POST /api/local/scorekeeper/undo",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "sam.score_restore": _capability(
        "sam.score_restore",
        "Restore ScoreKeeper state from a backup",
        "writable",
        "POST /api/local/scorekeeper/restore",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "sam.tournament_create": _capability(
        "sam.tournament_create",
        "Create a tournament (preview then apply)",
        "writable",
        "POST /api/local/scorekeeper/tournaments/create/preview (open), "
        "/tournaments/create/apply (chat), /tournament/create (chat, legacy)",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "sam.tournament_generate": _capability(
        "sam.tournament_generate",
        "Generate an advanced tournament bracket",
        "writable",
        "POST /api/local/scorekeeper/tournament/generate",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "sam.tournament_report": _capability(
        "sam.tournament_report",
        "Report a match result and advance the bracket",
        "writable",
        "POST /api/local/scorekeeper/tournaments/report/preview (open), "
        "/tournaments/report/apply (chat), "
        "/tournaments/winner-candidates/{id}/apply|reject (chat), "
        "PUT /submit (chat, match result)",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "sam.tournament_archive": _capability(
        "sam.tournament_archive",
        "Archive a tournament",
        "writable",
        "POST and DELETE /api/local/scorekeeper/tournaments/{id}/archive",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "sam.initials_mapping": _capability(
        "sam.initials_mapping",
        "Create or delete an initials-to-profile mapping",
        "writable",
        "POST /api/local/scorekeeper/sam/initials, "
        "DELETE /sam/initials/{mapping_id}",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "sam.hidden_scores": _capability(
        "sam.hidden_scores",
        "Hide or unhide a score",
        "writable",
        "POST /api/local/scorekeeper/sam/hidden-scores, "
        "DELETE /sam/hidden-scores/{score_id}",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    "sam.households_manage": _capability(
        "sam.households_manage",
        "Create a household or add/remove members",
        "writable",
        "POST /api/local/scorekeeper/sam/households, "
        "/sam/households/{id}/members, DELETE /sam/households/{id}/members/{id}",
        "preview_then_chat_confirm",
        _writable_actions(),
    ),
    # -- route_only: cabinet-initiated, never user voice-triggered --------------
    "sam.autosubmit": _capability(
        "sam.autosubmit",
        "Game-lifecycle automatic score submission",
        "route_only",
        "POST /api/local/scorekeeper/autosubmit",
        "system_initiated",
        {},
    ),
    "sam.launch_events": _capability(
        "sam.launch_events",
        "Game launch start and end events",
        "route_only",
        "POST /api/local/scorekeeper/events/launch-start, /events/launch-end",
        "system_initiated",
        {},
    ),
    "sam.mame_sync": _capability(
        "sam.mame_sync",
        "MAME high-score sync (maintenance)",
        "route_only",
        "POST /api/local/scorekeeper/mame/sync",
        "system_initiated",
        {},
    ),
}

# Cross-persona handoff lanes. Sam recognizes these so it can route out instead
# of guessing. Sam never owns or writes them.
for capability_id, target_gem, name in [
    ("controls.cabinet_mapping", "Chuck", "Cabinet controls and button mapping"),
    ("handheld_gamepad.wiz", "Wiz", "Handheld or console gamepad emulator config"),
    ("lightguns.gunner", "Gunner", "Light gun setup and calibration"),
    ("launchbox.lora", "LoRa", "LaunchBox library and game launching"),
    ("led_lighting.blinky", "Blinky", "Cabinet LED lighting and effects"),
    ("voice_identity.vicky", "Vicky", "Voice identity and speech behavior"),
    ("system_health.doc", "Doc", "System health and cross-cabinet diagnostics"),
    ("general_arcade.dewey", "Dewey", "General arcade questions, manuals, and trivia"),
]:
    SAM_CAPABILITY_REGISTRY[capability_id] = {
        "capabilityId": capability_id,
        "name": name,
        "access": "route_only",
        "ownerGem": target_gem,
        "routeOwner": target_gem,
        "safetyStatus": "not_sam_writable",
        "actions": {},
    }


# ---------------------------------------------------------------------------
# Response templates: situation x mode x audience
# ---------------------------------------------------------------------------

SAM_TEMPLATE_LIBRARY: Dict[str, Dict[str, Dict[str, str]]] = {
    "capability_discovery": {
        "chat": {
            "master_prep": "I keep the scores. I can read leaderboards, high scores, coverage, player stats, and MAME status; preview and apply manual score submissions; run basic single-elimination tournaments; report match results; manage the review queue, initials mappings, hidden scores, and households; and undo or restore from backup. Local score files are the source of truth.",
            "customer": "I track high scores and tournaments. I can show leaderboards, log a score, set up a bracket, report match results, and crown a champion.",
        },
        "voice": {
            "master_prep": "By voice I can read scores, leaderboards, stats, and MAME status, and start or end a play session. Saving a score, running a tournament write, or undoing a change is chat-only. Switch to chat for those.",
            "customer": "By voice I can read scores and start or end a session. To save a score or run a tournament, switch to chat.",
        },
    },
    "local_first_truth": {
        "chat": {
            "master_prep": "Local JSON and JSONL files are the score and tournament source of truth. Supabase is a best-effort mirror, not the cabinet authority. If a local write succeeds but cloud sync fails, the score is saved locally and sync can retry.",
            "customer": "Your scores are saved here on the cabinet first. Cloud backup is extra and can catch up later.",
        },
        "voice": {
            "master_prep": "Local files are the source of truth. Cloud is a mirror.",
            "customer": "Scores save on the cabinet first.",
        },
    },
    "score_preview": {
        "chat": {
            "master_prep": "Preview is ready. Review the matched game, player, and value before applying. If the LaunchBox game id cannot be verified, the score will use the typed title.",
            "customer": "Here is the preview. Check the game and score, then apply it.",
        },
        "voice": {
            "master_prep": "I can stage the preview in chat. Switch to chat to review it before saving.",
            "customer": "Switch to chat and I will show the preview before saving.",
        },
    },
    "review_queue_guidance": {
        "chat": {
            "master_prep": "The review queue holds captured attempts that need a decision. Approving writes the score with a review_approved source; rejecting leaves the leaderboard unchanged. Review decisions are chat-only.",
            "customer": "These scores are waiting for a yes or no. Approve to add them, or reject to skip them.",
        },
        "voice": {
            "master_prep": "I can read the review queue by voice, but approving or rejecting is chat-only.",
            "customer": "I can read the queue here. Approving a score happens in chat.",
        },
    },
    "tournament_create_request": {
        "chat": {
            "master_prep": "I can set up a basic single-elimination bracket for 4, 8, 16, or 32 players. Confirm the player count and I will preview the bracket before applying.",
            "customer": "I can build a bracket for 4, 8, 16, or 32 players. How many are playing?",
        },
        "voice": {
            "master_prep": "Tournament creation writes a bracket, so it is chat-only. Switch to chat and I will preview it.",
            "customer": "Setting up a tournament happens in chat. Switch over and I will start it.",
        },
    },
    "backend_rejected_voice_write": {
        "chat": {
            "master_prep": "Voice mode cannot save that score or tournament change. Switch to chat to confirm the write.",
            "customer": "Voice cannot save that. Switch to chat to confirm.",
        },
        "voice": {
            "master_prep": "Voice mode cannot save that score or tournament change. Switch to chat to confirm the write.",
            "customer": "Voice cannot save that. Switch to chat to confirm.",
        },
    },
    "voice_mode_write_request": {
        "chat": {
            "master_prep": "The score and tournament write paths are chat-only after preview and confirmation.",
            "customer": "That change happens in chat after you review it.",
        },
        "voice": {
            "master_prep": "Switch to chat and I will preview the change before any write.",
            "customer": "Switch to chat and I will show it before anything saves.",
        },
    },
    "apply_success": {
        "chat": {
            "master_prep": "Saved. Sam wrote the reviewed change to the local score files and kept the previous state for undo.",
            "customer": "Saved. The change is in.",
        },
        "voice": {
            "master_prep": "Saved from chat. Previous state kept for undo.",
            "customer": "Saved.",
        },
    },
    "live_score_truth": {
        "chat": {
            "master_prep": "I only call a score live when the live widget reports fresh positive MAME data. Otherwise I am showing submitted scores or local high-score history, and I will say which.",
            "customer": "A score is live only when the cabinet is reading it right now. Otherwise I am showing saved scores.",
        },
        "voice": {
            "master_prep": "Live only means fresh positive MAME data. Otherwise these are saved scores.",
            "customer": "Live means right now. Otherwise these are saved scores.",
        },
    },
    "handoff_chuck": {
        "chat": {
            "master_prep": "That is Chuck's cabinet-controls lane. I will hand off the context.",
            "customer": "That belongs with Chuck for cabinet controls.",
        },
        "voice": {
            "master_prep": "That is Chuck's controls lane.",
            "customer": "That belongs with Chuck.",
        },
    },
    "handoff_wiz": {
        "chat": {
            "master_prep": "That is Wiz's console and gamepad emulator lane. I will hand off the context.",
            "customer": "That belongs with Wiz for console controller setup.",
        },
        "voice": {
            "master_prep": "That is Wiz's emulator lane.",
            "customer": "That belongs with Wiz.",
        },
    },
    "handoff_gunner": {
        "chat": {
            "master_prep": "That is Gunner's light-gun lane. I will hand off the context.",
            "customer": "That belongs with Gunner for light guns.",
        },
        "voice": {
            "master_prep": "That is Gunner's light-gun lane.",
            "customer": "That belongs with Gunner.",
        },
    },
    "handoff_lora": {
        "chat": {
            "master_prep": "That is LoRa's LaunchBox lane. I will hand off the context.",
            "customer": "That belongs with LoRa for the game library.",
        },
        "voice": {
            "master_prep": "That is LoRa's LaunchBox lane.",
            "customer": "That belongs with LoRa.",
        },
    },
    "handoff_blinky": {
        "chat": {
            "master_prep": "That is Blinky's cabinet-lighting lane. I will hand off the context.",
            "customer": "That belongs with Blinky for the button lights.",
        },
        "voice": {
            "master_prep": "That is Blinky's lighting lane.",
            "customer": "That belongs with Blinky.",
        },
    },
    "handoff_vicky": {
        "chat": {
            "master_prep": "That is Vicky's voice-identity lane. I will hand off the context.",
            "customer": "That belongs with Vicky for voice settings.",
        },
        "voice": {
            "master_prep": "That is Vicky's voice-identity lane.",
            "customer": "That belongs with Vicky.",
        },
    },
    "handoff_doc": {
        "chat": {
            "master_prep": "That is Doc's system-health lane. I will hand off the context.",
            "customer": "That belongs with Doc for system health.",
        },
        "voice": {
            "master_prep": "That is Doc's system-health lane.",
            "customer": "That belongs with Doc.",
        },
    },
    "handoff_dewey": {
        "chat": {
            "master_prep": "That is Dewey's general-arcade lane for manuals and trivia. I will hand off the context.",
            "customer": "That belongs with Dewey for arcade questions and trivia.",
        },
        "voice": {
            "master_prep": "That is Dewey's general-arcade lane.",
            "customer": "That belongs with Dewey.",
        },
    },
}


# ---------------------------------------------------------------------------
# Routing triggers: Sam hands off non-score topics to the owning persona
# ---------------------------------------------------------------------------

ROUTING_TRIGGERS: List[Dict[str, Any]] = [
    {
        "targetGem": "Chuck",
        "reason": "cabinet_controls",
        "template": "handoff_chuck",
        "patterns": [
            r"\bbutton mapping\b",
            r"\bencoder\b",
            r"\bcontrols\.json\b",
            r"\bcabinet controls?\b",
            r"\bremap (?:a |the )?button\b",
        ],
    },
    {
        "targetGem": "Wiz",
        "reason": "console_gamepad_emulator",
        "template": "handoff_wiz",
        "patterns": [
            r"\bretroarch\b",
            r"\bdolphin\b",
            r"\bcemu\b",
            r"\bpcsx2\b",
            r"\bgamepad\b",
            r"\bconsole controller\b",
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
            r"\bgun4ir\b",
        ],
    },
    {
        "targetGem": "LoRa",
        "reason": "launchbox_library",
        "template": "handoff_lora",
        "patterns": [
            r"\blaunchbox\b",
            r"\bplatform\s+xml\b",
            r"\bgame library\b",
            r"\blaunch (?:a |the )?game\b",
        ],
    },
    {
        "targetGem": "Blinky",
        "reason": "led_lighting",
        "template": "handoff_blinky",
        "patterns": [
            r"\bled\b",
            r"\bbutton lights?\b",
            r"\blighting\b",
            r"\bblinky\b",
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
            r"\bdisk space\b",
            r"\bdrive (?:health|space)\b",
        ],
    },
    {
        "targetGem": "Dewey",
        "reason": "general_arcade_trivia",
        "template": "handoff_dewey",
        "patterns": [
            r"\bmanual\b",
            r"\bhow do i play\b",
            r"\btrivia\b",
            r"\bwho made\b",
            r"\bwhat year\b",
        ],
    },
]


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def resolve_template(
    situation: str,
    *,
    mode: str = "chat",
    session_audience: str = "customer",
) -> str:
    normalized_mode = normalize_mode(mode)
    audience = normalize_session_audience(session_audience)
    return SAM_TEMPLATE_LIBRARY[situation][normalized_mode][audience]


def route_for_text(
    text: str,
    *,
    mode: str = "chat",
    session_audience: str = "customer",
) -> Optional[Dict[str, str]]:
    haystack = str(text or "")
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
        "readable": [],
        "session": [],
        "writable": [],
        "route_only": [],
    }
    for capability in SAM_CAPABILITY_REGISTRY.values():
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
    """Deterministic replies for a few common Sam questions, ahead of the LLM."""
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
    if re.search(r"\bis (?:the |this |that )?score live\b|\blive score\b", stripped):
        return {
            "situation": "live_score_truth",
            "message": resolve_template(
                "live_score_truth",
                mode=normalized_mode,
                session_audience=session_audience,
            ),
        }
    if normalized_mode == "voice" and re.search(
        r"\b(?:just\s+)?(?:save|apply|submit|log|record|write) (?:it|that|the (?:score|tournament|bracket|result))\b",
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
) -> None:
    """Validate a capability action dispatched from the chat or voice layer.

    Raises SamCapabilityFault when the action is unknown, when a write is asked
    of a non-writable capability, or when voice mode tries to perform a write.
    The HTTP routes also hard-guard writes via reject_voice_write; this is the
    in-app dispatch partner of that route guard.
    """
    normalized_mode = normalize_mode(mode)
    audience = normalize_session_audience(session_audience)
    capability = SAM_CAPABILITY_REGISTRY.get(str(capability_id or "").strip())
    normalized_action = str(action or "").strip().lower()

    if capability is None:
        raise SamCapabilityFault(
            code="unknown_capability",
            message=f"Sam does not own capability '{capability_id}'.",
        )

    access = str(capability.get("access") or "")
    action_spec = (capability.get("actions") or {}).get(normalized_action)
    is_write = normalized_action in WRITE_ACTIONS
    if action_spec is not None:
        is_write = bool(action_spec.get("write", is_write))

    if is_write and access != "writable":
        raise SamCapabilityFault(
            code="write_not_allowed_for_capability",
            message=f"Sam cannot write capability '{capability_id}'.",
        )

    if normalized_mode == "voice" and is_write:
        raise SamCapabilityFault(
            code="voice_mode_write_rejected",
            message=resolve_template(
                "backend_rejected_voice_write",
                mode="voice",
                session_audience=audience,
            ),
        )

    if action_spec is None:
        raise SamCapabilityFault(
            code="unknown_capability_action",
            message=f"Action '{action}' is not registered for '{capability_id}'.",
        )

    allowed_modes = action_spec.get("modeAllowed") or ["chat"]
    if normalized_mode not in allowed_modes:
        raise SamCapabilityFault(
            code="mode_not_allowed_for_action",
            message=resolve_template(
                "voice_mode_write_request",
                mode=normalized_mode,
                session_audience=audience,
            ),
        )


def reject_voice_write(mode: Optional[str], action: str) -> None:
    """Hard guard for persistent-write endpoints. Voice mode is rejected.

    Voice can still read scores and start or end a play session, because those
    do not write score or tournament truth. This mirrors the other persona
    constitutions so the rule lives in one auditable place per persona.
    """
    if normalize_mode(mode) == "voice":
        raise SamCapabilityFault(
            code="voice_mode_write_rejected",
            message=f"Voice mode cannot perform '{action}'. Switch to chat to confirm.",
        )


def capability_registry_for_prompt() -> Dict[str, Any]:
    """JSON-serializable view injected into Sam's system prompt context."""
    return {
        "modeRules": {
            "chat": "May preview and perform confirmed score and tournament writes, and read everything.",
            "voice": "Read scores and stats, and start or end a session. Writes must switch to chat.",
        },
        "sessionAudiences": {
            "master_prep": "More detail for the builder/operator.",
            "customer": "Shorter, friendlier cabinet-user language.",
        },
        "capabilities": SAM_CAPABILITY_REGISTRY,
        "routingTriggers": [
            {
                "targetGem": trigger["targetGem"],
                "reason": trigger["reason"],
                "patterns": trigger["patterns"],
            }
            for trigger in ROUTING_TRIGGERS
        ],
    }
