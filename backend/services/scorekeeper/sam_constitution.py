"""ScoreKeeper Sam -- Constitution (V1)

Defines Sam's capability registry, access classes, mode/audience
normalization, routing triggers, and voice safety rules.

Access tiers
------------
- readable    : Read-only queries (leaderboard, top score, coverage, stats).
                Voice-triggerable.
- session     : Ephemeral player session management (start/end/extend).
                Voice-triggerable because sessions are NOT persisted as scores.
- writable    : Persistent writes (score submit, tournament create/report,
                undo/restore, review actions, initials, households).
                NOT voice-triggerable -- guarded by reject_voice_write().
- route_only  : System-initiated endpoints (autosubmit, launch events,
                MAME sync). Not directly user-invokable.

NOTE: This file is imported by scorekeeper.py and the Engineering Bay
routing layer.  Keep it free of heavy dependencies.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


# =========================================================================
# Access Classes
# =========================================================================

class AccessClass(str, Enum):
    READABLE = "readable"
    SESSION = "session"
    WRITABLE = "writable"
    ROUTE_ONLY = "route_only"


# =========================================================================
# Capability Definition
# =========================================================================

@dataclass(frozen=True)
class Capability:
    id: str
    name: str
    access_class: AccessClass
    endpoint: str
    description: str
    http_method: str = "GET"
    voice_triggerable: bool = False


# =========================================================================
# Capability Registry
# =========================================================================

CAPABILITIES: List[Capability] = [
    # --- READABLE (voice OK) ---
    Capability(
        id="view_leaderboard",
        name="View Leaderboard",
        access_class=AccessClass.READABLE,
        endpoint="/scorekeeper/leaderboard",
        description="Show the cabinet-wide leaderboard (top scores across all games).",
        voice_triggerable=True,
    ),
    Capability(
        id="view_top_score",
        name="View Top Score",
        access_class=AccessClass.READABLE,
        endpoint="/scorekeeper/top-score",
        description="Show the single highest score on the cabinet.",
        voice_triggerable=True,
    ),
    Capability(
        id="view_cabinet_highscores",
        name="View Cabinet High Scores",
        access_class=AccessClass.READABLE,
        endpoint="/scorekeeper/highscores/cabinet",
        description="Show the full high-scores index grouped by game.",
        voice_triggerable=True,
    ),
    Capability(
        id="view_game_highscores",
        name="View Game High Scores",
        access_class=AccessClass.READABLE,
        endpoint="/scorekeeper/highscores/game",
        description="Show top scores for a specific game by title or game ID.",
        voice_triggerable=True,
    ),
    Capability(
        id="view_scores_by_game",
        name="View Scores By Game",
        access_class=AccessClass.READABLE,
        endpoint="/scorekeeper/by-game",
        description="List all games with their top scores for browsing.",
        voice_triggerable=True,
    ),
    Capability(
        id="view_coverage",
        name="View Score Coverage",
        access_class=AccessClass.READABLE,
        endpoint="/scorekeeper/coverage",
        description="Show score tracking coverage (auto, manual, pending, unsupported).",
        voice_triggerable=True,
    ),
    Capability(
        id="view_review_queue",
        name="View Review Queue",
        access_class=AccessClass.READABLE,
        endpoint="/scorekeeper/review-queue",
        description="Show pending score attempts that need operator review.",
        voice_triggerable=True,
    ),
    Capability(
        id="view_tournament",
        name="View Tournament",
        access_class=AccessClass.READABLE,
        endpoint="/scorekeeper/tournament/{id}",
        description="Show the current state of a specific tournament.",
        voice_triggerable=True,
    ),
    Capability(
        id="list_tournaments",
        name="List Tournaments",
        access_class=AccessClass.READABLE,
        endpoint="/scorekeeper/tournaments",
        description="List all saved tournaments (newest first).",
        voice_triggerable=True,
    ),
    Capability(
        id="view_player_stats",
        name="View Player Stats",
        access_class=AccessClass.READABLE,
        endpoint="/scorekeeper/player/{id}/stats",
        description="Show a player's top games and performance stats.",
        voice_triggerable=True,
    ),
    Capability(
        id="view_mame_status",
        name="View MAME Hiscore Status",
        access_class=AccessClass.READABLE,
        endpoint="/scorekeeper/mame/status",
        description="Show MAME hiscore watcher status, watched dirs, parse coverage.",
        voice_triggerable=True,
    ),
    Capability(
        id="view_live_score",
        name="View Live Score",
        access_class=AccessClass.READABLE,
        endpoint="/scores/live",
        description="Show the current in-game MAME score (live or last known).",
        voice_triggerable=True,
    ),
    Capability(
        id="view_active_session",
        name="View Active Session",
        access_class=AccessClass.READABLE,
        endpoint="/scorekeeper/session/active",
        description="Show the currently active player session.",
        voice_triggerable=True,
    ),

    # --- SESSION (voice OK -- ephemeral, no persisted score data) ---
    Capability(
        id="start_session",
        name="Start Player Session",
        access_class=AccessClass.SESSION,
        endpoint="/scorekeeper/session/start",
        description="Begin a new player session for launch attribution.",
        http_method="POST",
        voice_triggerable=True,
    ),
    Capability(
        id="end_session",
        name="End Player Session",
        access_class=AccessClass.SESSION,
        endpoint="/scorekeeper/session/end",
        description="Close the active player session.",
        http_method="POST",
        voice_triggerable=True,
    ),

    # --- WRITABLE (voice BLOCKED -- persistent data changes) ---
    Capability(
        id="preview_score",
        name="Preview Score Submit",
        access_class=AccessClass.READABLE,
        endpoint="/scorekeeper/submit/preview",
        description="Preview a score submission without persisting it.",
        http_method="POST",
        voice_triggerable=True,
    ),
    Capability(
        id="submit_score",
        name="Submit Score",
        access_class=AccessClass.WRITABLE,
        endpoint="/scorekeeper/submit/apply",
        description="Persist a new score entry to scores.jsonl and sync to Supabase.",
        http_method="POST",
    ),
    Capability(
        id="submit_score_legacy",
        name="Submit Score (Legacy)",
        access_class=AccessClass.WRITABLE,
        endpoint="/scorekeeper/submit",
        description="Legacy score submission endpoint.",
        http_method="POST",
    ),
    Capability(
        id="undo_last",
        name="Undo Last Change",
        access_class=AccessClass.WRITABLE,
        endpoint="/scorekeeper/undo",
        description="Revert scorekeeper state using the most recent snapshot.",
        http_method="POST",
    ),
    Capability(
        id="restore_state",
        name="Restore State",
        access_class=AccessClass.WRITABLE,
        endpoint="/scorekeeper/restore",
        description="Restore scorekeeper state from a specific backup snapshot.",
        http_method="POST",
    ),
    Capability(
        id="review_attempt",
        name="Review Score Attempt",
        access_class=AccessClass.WRITABLE,
        endpoint="/scorekeeper/attempts/{id}/review",
        description="Approve, reject, edit, or mark unsupported a pending score attempt.",
        http_method="POST",
    ),
    Capability(
        id="preview_tournament_create",
        name="Preview Tournament Create",
        access_class=AccessClass.READABLE,
        endpoint="/scorekeeper/tournaments/create/preview",
        description="Preview tournament creation without persisting.",
        http_method="POST",
        voice_triggerable=True,
    ),
    Capability(
        id="create_tournament",
        name="Create Tournament",
        access_class=AccessClass.WRITABLE,
        endpoint="/scorekeeper/tournaments/create/apply",
        description="Create a new tournament bracket and persist to disk.",
        http_method="POST",
    ),
    Capability(
        id="create_tournament_legacy",
        name="Create Tournament (Legacy)",
        access_class=AccessClass.WRITABLE,
        endpoint="/scorekeeper/tournament/create",
        description="Legacy tournament creation endpoint.",
        http_method="POST",
    ),
    Capability(
        id="preview_tournament_report",
        name="Preview Tournament Report",
        access_class=AccessClass.READABLE,
        endpoint="/scorekeeper/tournaments/report/preview",
        description="Preview a match result report without persisting.",
        http_method="POST",
        voice_triggerable=True,
    ),
    Capability(
        id="report_tournament_result",
        name="Report Tournament Result",
        access_class=AccessClass.WRITABLE,
        endpoint="/scorekeeper/tournaments/report/apply",
        description="Record a match winner and advance the bracket.",
        http_method="POST",
    ),
    Capability(
        id="generate_tournament",
        name="Generate Tournament (Advanced)",
        access_class=AccessClass.WRITABLE,
        endpoint="/scorekeeper/tournament/generate",
        description="Generate an advanced tournament with seeding and modes.",
        http_method="POST",
    ),
    Capability(
        id="archive_tournament",
        name="Archive Tournament",
        access_class=AccessClass.WRITABLE,
        endpoint="/scorekeeper/tournaments/{id}/archive",
        description="Archive (soft-delete) a completed tournament.",
        http_method="DELETE",
    ),
    Capability(
        id="create_initials_mapping",
        name="Map Initials to Profile",
        access_class=AccessClass.WRITABLE,
        endpoint="/scorekeeper/sam/initials",
        description="Create a 3-letter initials to profile display-name mapping.",
        http_method="POST",
    ),
    Capability(
        id="delete_initials_mapping",
        name="Delete Initials Mapping",
        access_class=AccessClass.WRITABLE,
        endpoint="/scorekeeper/sam/initials/{id}",
        description="Remove an initials-to-profile mapping.",
        http_method="DELETE",
    ),
    Capability(
        id="hide_score",
        name="Hide Score",
        access_class=AccessClass.WRITABLE,
        endpoint="/scorekeeper/sam/hidden-scores",
        description="Hide a score from leaderboard display.",
        http_method="POST",
    ),
    Capability(
        id="unhide_score",
        name="Unhide Score",
        access_class=AccessClass.WRITABLE,
        endpoint="/scorekeeper/sam/hidden-scores/{id}",
        description="Restore a previously hidden score to the leaderboard.",
        http_method="DELETE",
    ),
    Capability(
        id="create_household",
        name="Create Household",
        access_class=AccessClass.WRITABLE,
        endpoint="/scorekeeper/sam/households",
        description="Create a household group for family scoring.",
        http_method="POST",
    ),
    Capability(
        id="add_household_member",
        name="Add Household Member",
        access_class=AccessClass.WRITABLE,
        endpoint="/scorekeeper/sam/households/{id}/members",
        description="Add a profile to a household group.",
        http_method="POST",
    ),
    Capability(
        id="remove_household_member",
        name="Remove Household Member",
        access_class=AccessClass.WRITABLE,
        endpoint="/scorekeeper/sam/households/{id}/members/{id}",
        description="Remove a profile from a household group.",
        http_method="DELETE",
    ),

    # --- ROUTE_ONLY (system-initiated, not user-invokable) ---
    Capability(
        id="autosubmit_score",
        name="Auto-Submit Score",
        access_class=AccessClass.ROUTE_ONLY,
        endpoint="/scorekeeper/autosubmit",
        description="System-initiated score submission from game lifecycle exit.",
        http_method="POST",
    ),
    Capability(
        id="game_autosubmit",
        name="Game Auto-Submit (PUT)",
        access_class=AccessClass.ROUTE_ONLY,
        endpoint="/scorekeeper/submit",
        description="System-initiated score update via PUT from game autosubmit.",
        http_method="PUT",
    ),
    Capability(
        id="launch_start_event",
        name="Launch Start Event",
        access_class=AccessClass.ROUTE_ONLY,
        endpoint="/scorekeeper/events/launch-start",
        description="System event: game launch started.",
        http_method="POST",
    ),
    Capability(
        id="launch_end_event",
        name="Launch End Event",
        access_class=AccessClass.ROUTE_ONLY,
        endpoint="/scorekeeper/events/launch-end",
        description="System event: game exited.",
        http_method="POST",
    ),
    Capability(
        id="mame_sync",
        name="MAME Hiscore Sync",
        access_class=AccessClass.ROUTE_ONLY,
        endpoint="/scorekeeper/mame/sync",
        description="Trigger a MAME hiscore watcher sync cycle.",
        http_method="POST",
    ),
]

# Build lookup by ID for fast dispatch
CAPABILITY_MAP: Dict[str, Capability] = {cap.id: cap for cap in CAPABILITIES}


# =========================================================================
# Voice Safety Rules
# =========================================================================

def is_voice_safe(capability_id: str) -> bool:
    """Check whether a capability can be triggered by voice input.

    Returns True for readable and session capabilities,
    False for writable and route_only.
    """
    cap = CAPABILITY_MAP.get(capability_id)
    if cap is None:
        return False
    return cap.voice_triggerable


def get_writable_capabilities() -> List[Capability]:
    """Return all capabilities that require reject_voice_write guards."""
    return [c for c in CAPABILITIES if c.access_class == AccessClass.WRITABLE]


def get_readable_capabilities() -> List[Capability]:
    """Return all capabilities that are safe for read-only / voice access."""
    return [
        c for c in CAPABILITIES
        if c.access_class in (AccessClass.READABLE, AccessClass.SESSION)
    ]


# =========================================================================
# Mode / Audience Normalization
# =========================================================================

@dataclass
class SamContext:
    """Normalized context for Sam's AI responses."""
    mode: str = "chat"              # chat | triage | tournament
    audience: str = "operator"      # operator | player | family
    active_tournament_id: Optional[str] = None
    active_game_filter: Optional[str] = None
    leaderboard_size: int = 0


def normalize_mode(raw_mode: Optional[str]) -> str:
    """Normalize mode strings to canonical values."""
    if not raw_mode:
        return "chat"
    cleaned = raw_mode.strip().lower()
    MODE_MAP = {
        "chat": "chat",
        "triage": "triage",
        "review": "triage",
        "tournament": "tournament",
        "bracket": "tournament",
        "competition": "tournament",
    }
    return MODE_MAP.get(cleaned, "chat")


def normalize_audience(raw_audience: Optional[str]) -> str:
    """Normalize audience strings to canonical values."""
    if not raw_audience:
        return "operator"
    cleaned = raw_audience.strip().lower()
    AUDIENCE_MAP = {
        "operator": "operator",
        "admin": "operator",
        "owner": "operator",
        "player": "player",
        "guest": "player",
        "family": "family",
        "kids": "family",
        "household": "family",
    }
    return AUDIENCE_MAP.get(cleaned, "operator")


# =========================================================================
# Routing Triggers
# =========================================================================

# Keywords that should cause Sam to suggest handing off to another persona
ROUTING_TRIGGERS: Dict[str, str] = {
    "controller": "chuck",
    "joystick": "chuck",
    "button mapping": "chuck",
    "encoder": "chuck",
    "emulator config": "wiz",
    "console": "wiz",
    "retroarch": "wiz",
    "light gun": "gunner",
    "sinden": "gunner",
    "calibration": "gunner",
    "led": "blinky",
    "lighting": "blinky",
    "button colors": "blinky",
    "news": "dewey",
    "trivia": "dewey",
    "collection": "dewey",
    "voice settings": "vicky",
    "tts": "vicky",
    "speech": "vicky",
    "system health": "doc",
    "cpu": "doc",
    "memory": "doc",
    "temperature": "doc",
    "launch": "lora",
    "launchbox": "lora",
    "game library": "lora",
}


def check_routing_trigger(user_message: str) -> Optional[str]:
    """Check if a user message should trigger a handoff to another persona.

    Returns the target persona id (e.g. 'chuck', 'blinky') or None.
    """
    lower = user_message.lower()
    for keyword, target in ROUTING_TRIGGERS.items():
        if keyword in lower:
            return target
    return None
