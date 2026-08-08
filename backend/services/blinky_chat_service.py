"""
Blinky chat service.

Routes Blinky AI calls through SecureAIClient using panel=blinky.
"""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import logging
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

import requests
from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from backend.constants.drive_root import get_drive_root, get_launchbox_root
from backend.services.blinky_constitution import (
    BLINKY_CAPABILITY_REGISTRY,
    BlinkyCapabilityFault,
    capability_registry_for_prompt,
    detect_direct_template,
    enforce_capability_action,
    normalize_mode,
    normalize_session_audience,
    route_for_text,
)
from backend.services.drive_a_ai_client import SecureAIClient
from backend.services.led_blinky_translator import SPECIAL_LOGICAL_LABELS

logger = logging.getLogger(__name__)

_CANONICAL_DRIVE_ROOT = get_drive_root(context="blinky_chat_service")
_PROMPT_CACHE: Dict[str, str] = {}
_BLINKY_CHAT_MAX_TOKENS = 4096
_BLINKY_EMPTY_RETRY_MAX_TOKENS = 8192
_BLINKY_EMPTY_FALLBACK_REPLY = (
    "Lights flickered on my end. Ask me again and I'll get the cabinet colors back in line."
)
_BLINKY_PREVIEW_TOOL_NAME = "propose_blinky_preview"
_LEGACY_ACTION_BLOCK_RE = re.compile(r"```action\s*([\s\S]*?)```", re.IGNORECASE)
_UNVERIFIED_SUCCESS_PATTERNS = (
    re.compile(
        r"\bpreview\s+(?:is\s+|was\s+|has\s+been\s+)?(?:ready|staged|created|prepared)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:i(?:'ve| have)?\s+)?(?:staged|created|prepared)\s+(?:a|the|your)?\s*preview\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:i(?:'ve| have)?\s+)?provided\s+(?:a|the|your)?\s*"
        r"preview(?:\s+card)?\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:review|check)\s+(?:a|the|your)\s+preview\s+card\b",
        re.IGNORECASE,
    ),
    re.compile(r"^\s*(?:all\s+done|done)\b", re.IGNORECASE),
    re.compile(
        r"(?<!not )(?<!n't )\b(?:i(?:'ve| have)?\s+)?"
        r"applied\s+(?:it|that|the|your|this)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:change|changes|profile|layout|scheme)\s+"
        r"(?:is|are|was|were|has been|have been)\s+applied\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:change|changes|layout|lighting|profile|scheme|settings)\s+"
        r"(?:is|are|was|were)\s+(?:complete|done|live|published|saved)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?<!not )\b(?:physically|visually)\s+(?:confirmed|tested|verified)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?<!no )(?<!not )\b(?:glow|pulse)\s+(?:completed|occurred|ran|worked)\b",
        re.IGNORECASE,
    ),
)
_PERSISTENT_CHANGE_VERBS_RE = re.compile(
    r"\b(?:apply|assign|change|edit|make|map|move|need|publish|put|remap|remember|replace|save|set|switch|turn|update|use|want)\b",
    re.IGNORECASE,
)
_PERSISTENT_CHANGE_TARGETS_RE = re.compile(
    r"\b(?:arrangement|button|buttons|cabinet\s+default|channel|color|colors|"
    r"default|effect|effects|global|layout|led|leds|light|lights|lighting|mapping|"
    r"(?:natural|comfort)[\s-]*fit|neo[\s_-]*geo|platform|preset|profile|row|scheme|settings)\b",
    re.IGNORECASE,
)
_PERSISTENT_CONFIRMATION_RE = re.compile(
    r"^\s*(?:apply it|confirm|do it|go ahead|looks good|publish it|save it|they look good|yes confirm)\s*[.!]?\s*$",
    re.IGNORECASE,
)
_ADVISORY_CHANGE_RE = re.compile(
    r"^\s*(?:are|can|could|did|do|does|how|is|may|should|what|when|where|which|why|would)\b",
    re.IGNORECASE,
)
_READ_ONLY_REQUEST_RE = re.compile(
    r"^\s*(?:check|describe|diagnose|display|explain|inspect|list|read|show|status|tell\s+me|test|verify)\b",
    re.IGNORECASE,
)
_READ_ONLY_SIGNAL_RE = re.compile(
    r"\b(?:broken|connected|current|detected|diagnose|dim|flicker(?:ing|s)?|health|issue|problem|readiness|status|working|wrong)\b",
    re.IGNORECASE,
)
_NEO_GEO_LAYOUT_PREFERENCE_RE = re.compile(
    r"\b4\s*(?:,|/)\s*1\s*(?:,|/)\s*2\s*"
    r"(?:(?:,|/)\s*(?:and\s+)?|\s+and\s+)3\b"
    r"\s*(?:to|into|->|=>|\u2192)\s*"
    r"(?:physical\s+)?(?:buttons?\s*)?"
    r"\b4\s*(?:,|/)\s*5\s*(?:,|/)\s*6\s*"
    r"(?:(?:,|/)\s*(?:and\s+)?|\s+and\s+)8\b",
    re.IGNORECASE,
)
_LAYOUT_COLOR_SIGNAL_RE = re.compile(
    r"\b(?:blue|colou?rs?|green|leds?|lighting|lights?|red|yellow)\b",
    re.IGNORECASE,
)
_DESIGN_PREFERENCE_SIGNAL_RE = re.compile(
    r"\b(?:(?:this|current|prepared|saved)\s+(?:design|layout|look)|"
    r"apply\s+this\s+to|cabinet\s+default|global(?:ly)?)\b",
    re.IGNORECASE,
)
_DESIGN_PREFERENCE_VERB_RE = re.compile(
    r"\b(?:apply|associate|remember|save|use)\b",
    re.IGNORECASE,
)
_DESIGN_CONTROL_ID_RE = re.compile(
    r"^p(?P<player>[1-4])\.(?:(?:button(?P<button>[1-8]))|start|coin)$"
)
_DESIGN_UTILITY_LEGEND_LABELS: Dict[str, str] = {
    **SPECIAL_LOGICAL_LABELS,
    "aux.1": "Auxiliary 1",
    "aux.2": "Auxiliary 2",
}
_DESIGN_UTILITY_CONTROL_IDS: Tuple[str, ...] = tuple(
    _DESIGN_UTILITY_LEGEND_LABELS
)
_DESIGN_IDENTIFIER_RE = re.compile(
    r"^[A-Za-z0-9]+(?:[._:-][A-Za-z0-9]+)*$"
)
_DESIGN_EFFECT_IDS: Tuple[str, ...] = (
    "knight_rider",
    "forward_sweep",
    "slow_fade",
    "dissolve",
    "curtain",
    "zippy",
)
_DESIGN_EFFECT_TARGET_IDS: Tuple[str, ...] = (
    "whole_design",
    "top_row",
    "bottom_row",
    "player_1",
    "player_2",
    "player_3",
    "player_4",
    "left_utilities",
    "start_coin",
)
_VISUALIZER_CONTROL_ID_RE = re.compile(
    r"^(?:p[1-4]\.(?:button[1-8]|start|coin)|mouse\.(?:left|right)|aux\.[12])$"
)
_NEO_GEO_LAYOUT_KNOWLEDGE = (
    "Neo Geo MVS and AES use four action labels in A, B, C, and D order. "
    "Those labels do not select cabinet physical button numbers."
)
_METAL_SLUG_LAYOUT_KNOWLEDGE = (
    "Metal Slug uses A shoot, B jump, C grenade, and D only when the specific "
    "title or play context defines it."
)
_CAPCOM_LAYOUT_KNOWLEDGE = (
    "The common Capcom six-button convention is the Capcom-style LP/MP/HP "
    "above LK/MK/HK (light, medium, and heavy punch over light, medium, and "
    "heavy kick)."
)
_EIGHT_BUTTON_LAYOUT_KNOWLEDGE = (
    "A bare eight-button reference means the complete physical P1/P2 cabinet "
    "surface, buttons 1 through 8; it is not a game mapping."
)
_LAYOUT_KNOWLEDGE_V1: Tuple[str, ...] = (
    _NEO_GEO_LAYOUT_KNOWLEDGE,
    _METAL_SLUG_LAYOUT_KNOWLEDGE,
    _CAPCOM_LAYOUT_KNOWLEDGE,
    _EIGHT_BUTTON_LAYOUT_KNOWLEDGE,
)


def _effect_target_control_ids(target_id: str, players: List[int]) -> List[str]:
    rows_by_player = {
        player: (
            (
                [1, 2, 3, 7],
                [4, 5, 6, 8],
            )
            if player <= 2
            else (
                [1, 2],
                [3, 4],
            )
        )
        for player in players
    }
    player_controls = {
        player: [
            *(
                f"p{player}.button{button}"
                for row in rows_by_player[player]
                for button in row
            ),
            f"p{player}.start",
            f"p{player}.coin",
        ]
        for player in players
    }
    targets: Dict[str, List[str]] = {
        "whole_design": [
            *(control for player in players for control in player_controls[player]),
            *_DESIGN_UTILITY_CONTROL_IDS,
        ],
        "top_row": [
            f"p{player}.button{button}"
            for player in players
            for button in rows_by_player[player][0]
        ],
        "bottom_row": [
            f"p{player}.button{button}"
            for player in players
            for button in rows_by_player[player][1]
        ],
        "left_utilities": list(_DESIGN_UTILITY_CONTROL_IDS),
        "start_coin": [
            control
            for player in players
            for control in (f"p{player}.start", f"p{player}.coin")
        ],
    }
    for player in range(1, 5):
        targets[f"player_{player}"] = list(player_controls.get(player, []))
    return targets.get(target_id, [])


class _StrictPayloadModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
        strict=True,
        str_strip_whitespace=True,
    )


class _ProfileButtonPayload(_StrictPayloadModel):
    color: str = Field(..., pattern=r"^#[0-9A-Fa-f]{6}$")
    pattern: Optional[str] = Field(default=None, max_length=80)
    brightness: Optional[int] = Field(default=None, ge=0, le=100)


class _ProfileDocumentPayload(_StrictPayloadModel):
    profile_name: str = Field(
        ...,
        min_length=1,
        max_length=120,
        validation_alias=AliasChoices("profile_name", "profileName"),
    )
    scope: str = Field(default="profile", min_length=1, max_length=40)
    game: Optional[str] = Field(default=None, max_length=200)
    buttons: Dict[str, _ProfileButtonPayload]
    animation: Optional[str] = Field(default=None, max_length=80)
    metadata: Dict[str, str | int | float | bool] = Field(default_factory=dict)

    @field_validator("buttons")
    @classmethod
    def validate_buttons(
        cls, value: Dict[str, _ProfileButtonPayload]
    ) -> Dict[str, _ProfileButtonPayload]:
        if not value or len(value) > 64:
            raise ValueError("buttons must contain between 1 and 64 entries")
        if any(not key.strip() or len(key) > 64 for key in value):
            raise ValueError("button names must contain between 1 and 64 characters")
        return value

    @field_validator("metadata")
    @classmethod
    def validate_metadata(
        cls, value: Dict[str, str | int | float | bool]
    ) -> Dict[str, str | int | float | bool]:
        if len(value) > 20:
            raise ValueError("metadata cannot contain more than 20 fields")
        if any(not key.strip() or len(key) > 80 for key in value):
            raise ValueError("metadata keys must contain between 1 and 80 characters")
        if any(isinstance(item, str) and len(item) > 500 for item in value.values()):
            raise ValueError("metadata string values cannot exceed 500 characters")
        return value


class _ProfilePreviewPayload(_StrictPayloadModel):
    profile: _ProfileDocumentPayload


class _ChannelEntryPayload(_StrictPayloadModel):
    device_id: str = Field(
        ...,
        min_length=1,
        max_length=120,
        validation_alias=AliasChoices("device_id", "deviceId"),
    )
    channel: int = Field(..., ge=1, le=2048)


class _ChannelUpdatePayload(_ChannelEntryPayload):
    logical_button: str = Field(
        ...,
        min_length=2,
        max_length=64,
        validation_alias=AliasChoices("logical_button", "logicalButton"),
    )


class _ChannelPreviewPayload(_StrictPayloadModel):
    channels: Dict[str, _ChannelEntryPayload] = Field(default_factory=dict)
    updates: List[_ChannelUpdatePayload] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_mapping_count(self) -> "_ChannelPreviewPayload":
        total = len(self.channels) + len(self.updates)
        if total < 1 or total > 64:
            raise ValueError("channel preview must contain between 1 and 64 mappings")
        if any(not key.strip() or len(key) > 64 for key in self.channels):
            raise ValueError("logical button names must contain between 1 and 64 characters")
        logical_buttons = list(self.channels) + [
            update.logical_button for update in self.updates
        ]
        if len(logical_buttons) != len(set(logical_buttons)):
            raise ValueError("channel preview cannot contain duplicate logical buttons")
        return self


class _GameProfilePreviewPayload(_StrictPayloadModel):
    game_id: str = Field(
        ...,
        min_length=1,
        max_length=200,
        validation_alias=AliasChoices("game_id", "gameId"),
    )
    profile_name: str = Field(
        ...,
        min_length=1,
        max_length=120,
        validation_alias=AliasChoices("profile_name", "profileName"),
    )


class _PlatformPreviewPayload(_StrictPayloadModel):
    platform: str = Field(..., min_length=1, max_length=160)
    profile_name: str = Field(
        ...,
        min_length=1,
        max_length=120,
        validation_alias=AliasChoices("profile_name", "profileName"),
    )
    operation: Literal["apply", "remove"] = "apply"


class _NaturalFitCollectionPreviewPayload(_StrictPayloadModel):
    preset_id: Literal["neo_geo_mvs_4568"]


class _DesignDraftControlPayload(_StrictPayloadModel):
    control_id: str = Field(..., min_length=5, max_length=32)
    player: Optional[int] = Field(..., ge=1, le=4)
    kind: Literal["button", "utility"]
    physical_button: Optional[int] = Field(..., ge=1, le=8)
    legend_label: str = Field(..., min_length=1, max_length=80)
    color: str = Field(..., pattern=r"^#[0-9A-Fa-f]{6}$")

    @model_validator(mode="after")
    def validate_control_identity(self) -> "_DesignDraftControlPayload":
        if self.control_id in _DESIGN_UTILITY_CONTROL_IDS:
            if self.kind != "utility":
                raise ValueError("top-panel utility controls must use kind utility")
            if self.player is not None or self.physical_button is not None:
                raise ValueError(
                    "top-panel utility controls must use null player and physical_button"
                )
            return self

        match = _DESIGN_CONTROL_ID_RE.fullmatch(self.control_id)
        if match is None:
            raise ValueError(
                "control_id must be a canonical player or top-panel utility control"
            )
        if self.kind != "button":
            raise ValueError("player controls must use kind button")
        control_player = int(match.group("player"))
        if control_player != self.player:
            raise ValueError("control_id player must match player")
        button_number = match.group("button")
        expected_physical = int(button_number) if button_number else None
        if self.physical_button != expected_physical:
            raise ValueError(
                "physical_button must match button number and be null for start or coin"
            )
        if control_player > 2 and expected_physical is not None and expected_physical > 4:
            raise ValueError("players 3 and 4 support only physical buttons 1 through 4")
        return self


class _DesignEffectAssignmentPayload(_StrictPayloadModel):
    assignment_id: str = Field(..., min_length=1, max_length=128)
    effect_id: Literal[
        "knight_rider",
        "forward_sweep",
        "slow_fade",
        "dissolve",
        "curtain",
        "zippy",
    ]
    target_id: Literal[
        "whole_design",
        "top_row",
        "bottom_row",
        "player_1",
        "player_2",
        "player_3",
        "player_4",
        "left_utilities",
        "start_coin",
    ]
    control_ids: List[str] = Field(..., min_length=1, max_length=36)

    @field_validator("assignment_id")
    @classmethod
    def validate_assignment_id(cls, value: str) -> str:
        if _DESIGN_IDENTIFIER_RE.fullmatch(value) is None:
            raise ValueError(
                "assignment_id may contain only letters, numbers, dot, underscore, "
                "colon, or hyphen"
            )
        return value

    @model_validator(mode="after")
    def validate_controls(self) -> "_DesignEffectAssignmentPayload":
        if len(self.control_ids) != len(set(self.control_ids)):
            raise ValueError("effect assignment control_ids cannot contain duplicates")
        if any(
            _VISUALIZER_CONTROL_ID_RE.fullmatch(control_id) is None
            for control_id in self.control_ids
        ):
            raise ValueError(
                "effect assignment control_ids must be canonical cabinet control IDs"
            )
        return self


class _DesignDraftPayload(_StrictPayloadModel):
    draft_id: str = Field(..., min_length=1, max_length=128)
    layout_id: Literal[
        "cabinet_controls_v1",
        "cabinet_controls_v2",
        "cabinet_controls_v3",
    ]
    player_count: Literal[2, 4]
    players: List[int] = Field(..., min_length=2, max_length=4)
    controls: List[_DesignDraftControlPayload] = Field(
        ...,
        min_length=1,
        max_length=36,
    )
    effect_assignments: List[_DesignEffectAssignmentPayload] = Field(
        default_factory=list,
        max_length=16,
    )

    @field_validator("draft_id")
    @classmethod
    def validate_draft_id(cls, value: str) -> str:
        if _DESIGN_IDENTIFIER_RE.fullmatch(value) is None:
            raise ValueError(
                "draft_id may contain only letters, numbers, dot, underscore, colon, or hyphen"
            )
        return value

    @model_validator(mode="after")
    def validate_players_and_controls(self) -> "_DesignDraftPayload":
        expected_players = list(range(1, self.player_count + 1))
        if self.players != expected_players:
            raise ValueError(
                "players must be the ordered contiguous players for player_count"
            )
        control_ids = [control.control_id for control in self.controls]
        if len(control_ids) != len(set(control_ids)):
            raise ValueError("controls cannot contain duplicate control_id values")
        if any(
            control.kind == "button" and control.player not in self.players
            for control in self.controls
        ):
            raise ValueError("every control player must be present in players")

        expected_controls = {
            f"p{player}.{suffix}"
            for player in self.players
            for suffix in (
                [
                    *(f"button{button}" for button in range(1, 9)),
                    "start",
                    "coin",
                ]
                if player <= 2
                else [
                    *(f"button{button}" for button in range(1, 5)),
                    "start",
                    "coin",
                ]
            )
        }
        if self.layout_id in {"cabinet_controls_v2", "cabinet_controls_v3"}:
            expected_controls.update(_DESIGN_UTILITY_CONTROL_IDS)
        supplied_controls = set(control_ids)
        if supplied_controls != expected_controls:
            missing = sorted(expected_controls - supplied_controls)
            unexpected = sorted(supplied_controls - expected_controls)
            details = []
            if missing:
                details.append(f"missing {', '.join(missing)}")
            if unexpected:
                details.append(f"unexpected {', '.join(unexpected)}")
            raise ValueError(
                "controls must contain the complete visible cabinet layout"
                + (f": {'; '.join(details)}" if details else "")
            )
        if self.layout_id != "cabinet_controls_v3" and self.effect_assignments:
            raise ValueError(
                "effect_assignments are available only for cabinet_controls_v3"
            )
        assignment_ids = [
            assignment.assignment_id for assignment in self.effect_assignments
        ]
        if len(assignment_ids) != len(set(assignment_ids)):
            raise ValueError("effect_assignments cannot repeat assignment_id")
        assigned_controls: List[str] = []
        for assignment in self.effect_assignments:
            expected_target_controls = _effect_target_control_ids(
                assignment.target_id,
                self.players,
            )
            assignment_control_set = set(assignment.control_ids)
            normalized_target_subset = [
                control_id
                for control_id in expected_target_controls
                if control_id in assignment_control_set
            ]
            if assignment.control_ids != normalized_target_subset:
                raise ValueError(
                    f"effect assignment {assignment.assignment_id} does not match "
                    f"the canonical order/subset for target {assignment.target_id}"
                )
            if any(
                control_id not in supplied_controls
                for control_id in assignment.control_ids
            ):
                raise ValueError(
                    "effect assignment controls must exist in the visible draft"
                )
            assigned_controls.extend(assignment.control_ids)
        if len(assigned_controls) != len(set(assigned_controls)):
            raise ValueError(
                "normalized effect assignments cannot overlap cabinet controls"
            )
        return self


class _DesignPreferenceToolPayload(_StrictPayloadModel):
    draft_id: str = Field(..., min_length=1, max_length=128)
    target_query: str = Field(..., min_length=1, max_length=200)

    @field_validator("draft_id")
    @classmethod
    def validate_draft_id(cls, value: str) -> str:
        if _DESIGN_IDENTIFIER_RE.fullmatch(value) is None:
            raise ValueError(
                "draft_id may contain only letters, numbers, dot, underscore, colon, or hyphen"
            )
        return value


class _DesignPreferenceScopePayload(_StrictPayloadModel):
    kind: Literal["game", "platform", "family", "global"]
    id: str = Field(..., min_length=1, max_length=200)
    label: str = Field(..., min_length=1, max_length=200)


class _DesignProposalPayload(_StrictPayloadModel):
    schema_version: Literal[1]
    preference_id: str = Field(..., min_length=1, max_length=200)
    scope: _DesignPreferenceScopePayload
    draft: _DesignDraftPayload


class _DesignPreferencePreviewPayload(_StrictPayloadModel):
    operation: Literal["save_design_preference"]
    design_proposal: _DesignProposalPayload


class _DesignCommercialProposalPayload(_StrictPayloadModel):
    schema_version: Literal[2]
    preference_id: str = Field(..., min_length=1, max_length=200)
    scope: _DesignPreferenceScopePayload
    draft_digest: str = Field(..., pattern=r"^[0-9a-f]{64}$")
    draft: _DesignDraftPayload


class _DesignCommercialPreviewPayload(_StrictPayloadModel):
    operation: Literal["publish_design_commercial"]
    design_proposal: _DesignCommercialProposalPayload


class _VisualizerActivePreferencePayload(_StrictPayloadModel):
    status: Literal["proposed", "saved"]
    preference_id: str = Field(..., min_length=1, max_length=200)
    scope: _DesignPreferenceScopePayload

    @model_validator(mode="after")
    def validate_safe_text(self) -> "_VisualizerActivePreferencePayload":
        if _DESIGN_IDENTIFIER_RE.fullmatch(self.preference_id) is None:
            raise ValueError(
                "preference_id may contain only letters, numbers, dot, underscore, "
                "colon, or hyphen"
            )
        for field_name, value in (
            ("scope.id", self.scope.id),
            ("scope.label", self.scope.label),
        ):
            if re.search(r"[\u0000-\u001f\u007f]", value):
                raise ValueError(f"{field_name} cannot contain control characters")
        return self


class _VisualizerStatePayload(_StrictPayloadModel):
    schema_version: Literal[1, 2]
    mode: Literal[
        "idle",
        "design",
        "preview-design",
        "proposed-design",
        "saved-design",
    ]
    selected_color: Optional[str] = Field(
        ...,
        pattern=r"^#[0-9A-Fa-f]{6}$",
    )
    painted_control_ids: List[str] = Field(..., max_length=36)
    visible_draft: _DesignDraftPayload
    active_preference: Optional[_VisualizerActivePreferencePayload]
    saved_preferences: List[_VisualizerActivePreferencePayload] = Field(
        default_factory=list,
        max_length=20,
    )

    @model_validator(mode="after")
    def validate_mode_invariants(self) -> "_VisualizerStatePayload":
        expected_status = {
            "proposed-design": "proposed",
            "saved-design": "saved",
        }.get(self.mode)
        if expected_status is None:
            if self.active_preference is not None:
                raise ValueError(
                    "active_preference must be null in idle, design, and preview-design modes"
                )
        elif (
            self.active_preference is None
            or self.active_preference.status != expected_status
        ):
            raise ValueError(
                f"active_preference.status must be {expected_status} in "
                f"{self.mode} mode"
            )

        if self.mode != "design" and self.selected_color is not None:
            raise ValueError("selected_color is available only in design mode")
        if self.mode != "design" and self.painted_control_ids:
            raise ValueError("painted_control_ids are available only in design mode")
        if len(self.painted_control_ids) != len(set(self.painted_control_ids)):
            raise ValueError("painted_control_ids cannot contain duplicates")
        if any(
            preference.status != "saved" for preference in self.saved_preferences
        ):
            raise ValueError("saved_preferences entries must use status saved")
        saved_ids = [
            preference.preference_id for preference in self.saved_preferences
        ]
        if len(saved_ids) != len(set(saved_ids)):
            raise ValueError("saved_preferences cannot repeat preference_id")

        visible_control_ids = {
            control.control_id for control in self.visible_draft.controls
        }
        for control_id in self.painted_control_ids:
            if _VISUALIZER_CONTROL_ID_RE.fullmatch(control_id) is None:
                raise ValueError(
                    "painted_control_ids must contain canonical cabinet control IDs"
                )
            if control_id not in visible_control_ids:
                raise ValueError(
                    "painted_control_ids must be a subset of visible_draft controls"
                )
        return self


class _EmptyPreviewPayload(_StrictPayloadModel):
    pass


_PREVIEW_PAYLOAD_MODELS = {
    "led.profile.apply": _ProfilePreviewPayload,
    "led.channel.apply": _ChannelPreviewPayload,
    "led.game_profile.apply": _GameProfilePreviewPayload,
    "led.design.remember_game": _EmptyPreviewPayload,
    "led.platform_scheme.apply": _PlatformPreviewPayload,
    "led.design.preference.apply": _DesignPreferenceToolPayload,
    "led.design.commercial.publish": _DesignPreferenceToolPayload,
    "led.natural_fit.collection.apply": _NaturalFitCollectionPreviewPayload,
    "led.blinky_export.sync": _EmptyPreviewPayload,
    "led.device_doctor.repair": _EmptyPreviewPayload,
}


def _new_request_id() -> str:
    return str(uuid.uuid4())


def _action_error(
    code: str,
    message: str,
    *,
    capability_id: Optional[str] = None,
    request_id: Optional[str] = None,
) -> Dict[str, Any]:
    error: Dict[str, Any] = {
        "request_id": request_id or _new_request_id(),
        "code": code,
        "message": message,
    }
    if capability_id:
        error["capability_id"] = capability_id
    return error


def _looks_like_persistent_change_request(message: str) -> bool:
    text = str(message or "").strip()
    if not text:
        return False
    if _PERSISTENT_CONFIRMATION_RE.fullmatch(text):
        return True
    has_target = bool(_PERSISTENT_CHANGE_TARGETS_RE.search(text))
    if not has_target:
        return False
    if _PERSISTENT_CHANGE_VERBS_RE.search(text):
        return True
    if (
        _ADVISORY_CHANGE_RE.match(text)
        or _READ_ONLY_REQUEST_RE.match(text)
        or _READ_ONLY_SIGNAL_RE.search(text)
    ):
        return False
    if text.endswith("?"):
        return False
    # Fail closed for unfamiliar imperative/declarative wording about a
    # persistent lighting target. Read-only turns are explicitly excluded above.
    return True


def _has_neo_geo_family_signal(message: str) -> bool:
    return bool(
        re.search(
            r"\bneo[\s-]?geo\b|\bmvs\b|\baes\b",
            str(message or ""),
            re.IGNORECASE,
        )
    )


def classify_neo_geo_layout_preference_intent(
    message: str,
) -> Literal["preview", "none"]:
    """Recognize retired Neo Geo numeric/layout mutation wording."""

    text = str(message or "").strip()
    if not _has_neo_geo_family_signal(text):
        return "none"
    if _has_explicit_natural_fit_intent(text):
        return "none"
    if re.search(
        r"\b(?:cancel|clear|disable|remove|reset|revert|undo|unapply)\b"
        r"|\bturn\s+off\b"
        r"|\b(?:do\s+not|don't|dont|never)\s+"
        r"(?:apply|change|configure|map|prepare|preview|remap|save|set|update|use)\b",
        text,
        re.IGNORECASE,
    ):
        return "none"

    layout_signal = bool(
        re.search(
            r"\b(?:buttons?|controls?|layout|mapping|mappings|remap)\b",
            text,
            re.IGNORECASE,
        )
    )
    numeric_signal = (
        _NEO_GEO_LAYOUT_PREFERENCE_RE.search(text) is not None
        or (
            all(re.search(rf"\b{button}\b", text) for button in (4, 5, 6, 8))
            and (
                layout_signal
                or re.search(
                    r"\bfrom\b[\s\S]*\bto\b|->|=>|\u2192",
                    text,
                    re.IGNORECASE,
                )
            )
        )
    )
    if _LAYOUT_COLOR_SIGNAL_RE.search(text) and not numeric_signal:
        return "none"
    mutation_signal = bool(
        _PERSISTENT_CHANGE_VERBS_RE.search(text)
        or re.search(
            r"\b(?:configure|prepare|preview|remap|stage)\b",
            text,
            re.IGNORECASE,
        )
    )
    if not mutation_signal or not (numeric_signal or layout_signal):
        return "none"
    return "preview"


def _has_explicit_natural_fit_intent(message: str) -> bool:
    text = str(message or "")
    # "Comfort fit" is the owner's spoken name for the Natural Fit lane. The
    # program name alone is enough to enter the lane: voice capture often
    # truncates the subject ("...a natural fit for the"), and the only
    # chat-exposed Natural Fit capability is the Neo Geo preset. A bare
    # "preset" still needs the Neo Geo family words so other presets stay out.
    return bool(
        re.search(r"\b(?:natural|comfort)[\s-]*fit\b", text, re.IGNORECASE)
        or (
            _has_neo_geo_family_signal(text)
            and re.search(r"\bpreset\b", text, re.IGNORECASE)
        )
    )


def _mentions_comfort_fit_program(message: str) -> bool:
    text = str(message or "")
    return bool(
        re.search(r"\b(?:natural|comfort)[\s-]*fit\b", text, re.IGNORECASE)
        or _has_neo_geo_family_signal(text)
    )


def _visualizer_scope_family(
    visualizer_state: Optional[Dict[str, Any]],
) -> Optional[Literal["neo_geo", "metal_slug"]]:
    active = (
        visualizer_state.get("active_preference")
        if isinstance(visualizer_state, dict)
        else None
    )
    scope = active.get("scope") if isinstance(active, dict) else None
    if not isinstance(scope, dict):
        return None
    scope_text = " ".join(
        str(scope.get(field) or "") for field in ("kind", "id", "label")
    )
    if re.search(r"\bmetal[\s_-]+slug\b", scope_text, re.IGNORECASE):
        return "metal_slug"
    if _has_neo_geo_family_signal(scope_text):
        return "neo_geo"
    return None


def _visualizer_state_summary(
    visualizer_state: Optional[Dict[str, Any]],
) -> Optional[str]:
    if not isinstance(visualizer_state, dict):
        return None

    draft = visualizer_state["visible_draft"]
    controls = draft["controls"]
    mode = visualizer_state["mode"]
    summary = (
        f"Current grounded cabinet view: {mode} mode with "
        f"{draft['player_count']} players"
    )
    active = visualizer_state.get("active_preference")
    if active is not None:
        scope = active["scope"]
        summary += (
            f"; {active['status']} {scope['kind']} scope "
            f"\u201c{scope['label']}\u201d"
        )
    effect_assignments = draft.get("effect_assignments") or []
    if effect_assignments:
        effect_labels = {
            "knight_rider": "Knight Rider",
            "forward_sweep": "Forward Sweep",
            "slow_fade": "Slow Fade",
            "dissolve": "Dissolve",
            "curtain": "Curtain",
            "zippy": "Zippy",
        }
        target_labels = {
            "whole_design": "whole design",
            "top_row": "top row",
            "bottom_row": "bottom row",
            "player_1": "Player 1",
            "player_2": "Player 2",
            "player_3": "Player 3",
            "player_4": "Player 4",
            "left_utilities": "ML/MR/A1/A2",
            "start_coin": "Start/Coin",
        }
        effects = ", ".join(
            (
                f"{effect_labels.get(assignment['effect_id'], assignment['effect_id'])} "
                f"on {target_labels.get(assignment['target_id'], assignment['target_id'])}"
            )
            for assignment in effect_assignments[:6]
        )
        summary += f"; effects: {effects}"
    else:
        summary += "; no effects attached"
    saved_preferences = visualizer_state.get("saved_preferences") or []
    if saved_preferences:
        summary += (
            f"; {len(saved_preferences)} grounded commercial "
            f"{'preference' if len(saved_preferences) == 1 else 'preferences'} available"
        )

    if mode == "design":
        controls_by_id = {
            control["control_id"]: control for control in controls
        }
        painted_ids = visualizer_state["painted_control_ids"]
        shown_ids = painted_ids[:4]
        if not shown_ids:
            return f"{summary}; no controls are currently marked painted."
        painted = ", ".join(
            (
                f"{controls_by_id[control_id]['legend_label']} "
                f"({control_id}) {controls_by_id[control_id]['color'].upper()}"
            )
            for control_id in shown_ids
        )
        remainder = len(painted_ids) - len(shown_ids)
        if remainder:
            painted += (
                f"; {remainder} more painted "
                f"{'control' if remainder == 1 else 'controls'}"
            )
        return f"{summary}; painted controls: {painted}."

    return (
        f"{summary}; {len(controls)} visible controls are grounded to the "
        "cabinet legend."
    )


def _layout_knowledge_reply(
    message: str,
    visualizer_state: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    text = str(message or "").strip()
    if not text or _has_explicit_natural_fit_intent(text):
        return None
    read_only_question = bool(
        re.match(
            r"^\s*(?:describe|explain|how|show\s+me|tell\s+me|what|which)\b",
            text,
            re.IGNORECASE,
        )
    )
    mutation_word = bool(
        _PERSISTENT_CHANGE_VERBS_RE.search(text)
        or _DESIGN_PREFERENCE_VERB_RE.search(text)
    )
    if (
        (_looks_like_persistent_change_request(text) or mutation_word)
        and not read_only_question
    ):
        return None

    current_state_signal = bool(
        re.search(
            r"\b(?:this\s+design|current\s+(?:design|lights?|visualizer)|"
            r"what\s+i\s+(?:just\s+)?painted|active\s+(?:design|effects?)|"
            r"saved\s+(?:design|preference)|preview\s+state)\b",
            text,
            re.IGNORECASE,
        )
    )
    if current_state_signal and read_only_question:
        state_summary = _visualizer_state_summary(visualizer_state)
        return (
            state_summary
            or "No grounded LED visualizer state was supplied for this turn."
        )

    message_is_metal_slug = bool(
        re.search(r"\bmetal[\s-]+slug\b", text, re.IGNORECASE)
    )
    message_is_neo_geo = _has_neo_geo_family_signal(text)
    four_action_signal = bool(
        re.search(
            r"\b(?:four|4)[\s-]+action[\s-]+buttons?\b",
            text,
            re.IGNORECASE,
        )
    )
    scope_family = _visualizer_scope_family(visualizer_state)

    reply: Optional[str] = None
    if message_is_metal_slug:
        reply = (
            f"{_METAL_SLUG_LAYOUT_KNOWLEDGE} These labels are advisory; the "
            "visible cabinet draft decides physical placement and color."
        )
    elif message_is_neo_geo:
        reply = (
            f"{_NEO_GEO_LAYOUT_KNOWLEDGE} The grounded visualizer decides where "
            "they appear."
        )
    elif four_action_signal and scope_family == "metal_slug":
        reply = (
            f"{_METAL_SLUG_LAYOUT_KNOWLEDGE} The active grounded game scope "
            "supplies that family context, not a physical-button inference."
        )
    elif four_action_signal and scope_family == "neo_geo":
        reply = (
            f"{_NEO_GEO_LAYOUT_KNOWLEDGE} The active grounded platform scope "
            "supplies that family context, not a physical-button inference."
        )
    elif four_action_signal:
        reply = (
            "Four logical action-button meanings are family-dependent. The "
            "grounded cabinet view alone does not assign game-specific action "
            "labels or physical mappings."
        )
    elif re.search(
        r"\b(?:six|6)[\s-]*buttons?\b",
        text,
        re.IGNORECASE,
    ):
        reply = (
            f"{_CAPCOM_LAYOUT_KNOWLEDGE} This convention is common, not "
            "universal; Blinky does not infer a saved mapping from it."
        )
    elif re.search(r"\b(?:eight|8)[\s-]*buttons?\b", text, re.IGNORECASE):
        reply = (
            f"{_EIGHT_BUTTON_LAYOUT_KNOWLEDGE} It does not authorize a write."
        )
    if reply is None:
        return None
    state_summary = _visualizer_state_summary(visualizer_state)
    return f"{reply} {state_summary}" if state_summary else reply


def _normalize_design_target(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").casefold()).strip()


def _design_target_from_message(
    message: str,
) -> Optional[Tuple[Literal["game", "family", "global"], str]]:
    text = str(message or "").strip()
    if (
        _DESIGN_PREFERENCE_SIGNAL_RE.search(text) is None
        or _DESIGN_PREFERENCE_VERB_RE.search(text) is None
    ):
        return None

    global_match = re.search(
        r"\b(?:global(?:ly)?|cabinet\s+default|default\s+lighting)\b",
        text,
        re.IGNORECASE,
    )
    if global_match:
        return "global", global_match.group(0)

    platform_match = re.search(
        r"\b(?:all\s+(?:the\s+)?)?(?P<target>neo[\s-]?geo)\s+games?\b",
        text,
        re.IGNORECASE,
    )
    if platform_match:
        return "family", platform_match.group("target")

    generic_platform_match = re.search(
        r"\ball\s+(?:the\s+)?(?P<target>[A-Za-z0-9][A-Za-z0-9 ._&+'/-]{0,160}?)"
        r"\s+games?\s*[.!?]?\s*$",
        text,
        re.IGNORECASE,
    )
    if generic_platform_match:
        return "family", generic_platform_match.group("target").strip()

    game_match = re.search(
        r"\b(?:for|to)\s+(?:the\s+game\s+)?"
        r"(?P<target>[A-Za-z0-9][A-Za-z0-9 ._&+'/:()-]{0,190}?)"
        r"\s*[.!?]?\s*$",
        text,
        re.IGNORECASE,
    )
    if not game_match:
        return None
    target = re.sub(r"\s+game\s*$", "", game_match.group("target"), flags=re.IGNORECASE)
    return ("game", target.strip()) if target.strip() else None


def _raw_design_draft(extra_context: Optional[Dict[str, Any]]) -> Any:
    if not isinstance(extra_context, dict):
        return None
    tier2 = extra_context.get("tier2")
    if not isinstance(tier2, dict):
        return None
    panel_state = tier2.get("panelState")
    if not isinstance(panel_state, dict):
        return None
    return panel_state.get("designDraft")


def _validated_design_draft(
    extra_context: Optional[Dict[str, Any]],
    *,
    capability_id: str,
    request_id: Optional[str],
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    raw_draft = _raw_design_draft(extra_context)
    if raw_draft is None:
        return None, _action_error(
            "design_draft_missing",
            (
                "No frozen LED designer draft was supplied at "
                "extraContext.tier2.panelState.designDraft."
            ),
            capability_id=capability_id,
            request_id=request_id,
        )
    if not isinstance(raw_draft, dict):
        return None, _action_error(
            "design_draft_invalid",
            "The frozen LED designer draft must be a JSON object.",
            capability_id=capability_id,
            request_id=request_id,
        )
    try:
        validated = _DesignDraftPayload.model_validate(raw_draft)
    except ValidationError as exc:
        first_error = exc.errors(include_url=False)[0]
        location = ".".join(str(part) for part in first_error.get("loc") or ())
        detail = str(first_error.get("msg") or "invalid value")
        label = f" at '{location}'" if location else ""
        return None, _action_error(
            "design_draft_invalid",
            f"Invalid frozen LED designer draft{label}: {detail}.",
            capability_id=capability_id,
            request_id=request_id,
        )
    return validated.model_dump(), None


def _validate_utility_led_channels(
    led_channels_mapping: Optional[Dict[str, Any]],
    *,
    capability_id: str,
    request_id: Optional[str],
) -> Optional[Dict[str, Any]]:
    if (
        not isinstance(led_channels_mapping, dict)
        or led_channels_mapping.get("status_error")
    ):
        detail = (
            led_channels_mapping.get("status_error")
            if isinstance(led_channels_mapping, dict)
            else "configs/ledblinky/led_channels.json was not loaded"
        )
        return _action_error(
            "design_utility_channels_unavailable",
            f"The cabinet utility LED bindings are unavailable: {detail}.",
            capability_id=capability_id,
            request_id=request_id,
        )

    channels = led_channels_mapping.get("channels")
    if not isinstance(channels, dict):
        return _action_error(
            "design_utility_channels_unavailable",
            "The cabinet utility LED bindings have no valid channels dictionary.",
            capability_id=capability_id,
            request_id=request_id,
        )

    malformed: List[str] = []
    endpoint_owners: Dict[Tuple[str, int], str] = {}
    for control_id in _DESIGN_UTILITY_CONTROL_IDS:
        endpoints: List[Tuple[str, int]] = []
        for component in ("red", "green", "blue"):
            binding_id = f"{control_id}.{component}"
            binding = channels.get(binding_id)
            if not isinstance(binding, dict):
                malformed.append(binding_id)
                continue
            device_id = binding.get("device_id")
            channel = binding.get("channel")
            device_valid = (
                isinstance(device_id, str) and bool(device_id.strip())
            ) or (
                isinstance(device_id, int)
                and not isinstance(device_id, bool)
                and device_id >= 0
            )
            channel_valid = (
                isinstance(channel, int)
                and not isinstance(channel, bool)
                and 1 <= channel <= 2048
            )
            if not device_valid or not channel_valid:
                malformed.append(binding_id)
                continue
            endpoint = (str(device_id).strip(), channel)
            previous_owner = endpoint_owners.get(endpoint)
            if previous_owner is not None:
                malformed.append(f"{binding_id} aliases {previous_owner}")
            else:
                endpoint_owners[endpoint] = binding_id
            endpoints.append(endpoint)
        if len(endpoints) == 3 and len(set(endpoints)) != 3:
            malformed.append(f"{control_id}.rgb")

    if malformed:
        return _action_error(
            "design_utility_channels_unresolved",
            (
                "The frozen design requires complete, distinct RGB bindings for ML, "
                "MR, A1, and A2. Missing or malformed bindings: "
                f"{', '.join(sorted(malformed))}."
            ),
            capability_id=capability_id,
            request_id=request_id,
        )
    return None


def _ground_design_draft(
    draft: Dict[str, Any],
    controls_mapping: Optional[Dict[str, Any]],
    *,
    led_channels_mapping: Optional[Dict[str, Any]] = None,
    capability_id: str,
    request_id: Optional[str],
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    if not isinstance(controls_mapping, dict) or controls_mapping.get("status_error"):
        detail = (
            controls_mapping.get("status_error")
            if isinstance(controls_mapping, dict)
            else "config/mappings/controls.json was not loaded"
        )
        return None, _action_error(
            "design_legend_unavailable",
            f"The cabinet control legend is unavailable: {detail}.",
            capability_id=capability_id,
            request_id=request_id,
        )
    mappings = controls_mapping.get("mappings")
    if not isinstance(mappings, dict):
        return None, _action_error(
            "design_legend_unavailable",
            "The cabinet control legend has no valid mappings dictionary.",
            capability_id=capability_id,
            request_id=request_id,
        )

    if draft.get("layout_id") in {"cabinet_controls_v2", "cabinet_controls_v3"}:
        utility_error = _validate_utility_led_channels(
            led_channels_mapping,
            capability_id=capability_id,
            request_id=request_id,
        )
        if utility_error:
            return None, utility_error

    grounded_controls: List[Dict[str, Any]] = []
    unresolved: List[str] = []
    for control in draft.get("controls") or []:
        control_id = control["control_id"]
        utility_label = _DESIGN_UTILITY_LEGEND_LABELS.get(control_id)
        if utility_label is not None:
            grounded_controls.append(
                {
                    **control,
                    "legend_label": utility_label,
                }
            )
            continue
        legend_entry = mappings.get(control_id)
        if (
            not isinstance(legend_entry, dict)
            or legend_entry.get("type") != "button"
            or not isinstance(legend_entry.get("label"), str)
            or not legend_entry["label"].strip()
        ):
            unresolved.append(control_id)
            continue
        grounded_controls.append(
            {
                **control,
                # The setup legend is authoritative; pin snapshots never enter
                # the durable preference contract.
                "legend_label": legend_entry["label"].strip(),
            }
        )
    if unresolved:
        return None, _action_error(
            "design_legend_unresolved",
            (
                "The frozen design references cabinet controls that are missing or "
                f"malformed in the setup legend: {', '.join(sorted(unresolved))}."
            ),
            capability_id=capability_id,
            request_id=request_id,
        )
    return {**draft, "controls": grounded_controls}, None


def _raw_visualizer_state(extra_context: Optional[Dict[str, Any]]) -> Any:
    if not isinstance(extra_context, dict):
        return None
    tier2 = extra_context.get("tier2")
    if not isinstance(tier2, dict):
        return None
    panel_state = tier2.get("panelState")
    if not isinstance(panel_state, dict):
        return None
    return panel_state.get("visualizerState")


def _canonical_visualizer_geometry(
    players: List[int],
    *,
    layout_id: str = "cabinet_controls_v1",
) -> Dict[str, Any]:
    geometry_players: List[Dict[str, Any]] = []
    for player in players:
        prefix = f"p{player}"
        rows = (
            [
                [
                    f"{prefix}.button1",
                    f"{prefix}.button2",
                    f"{prefix}.button3",
                    f"{prefix}.button7",
                ],
                [
                    f"{prefix}.button4",
                    f"{prefix}.button5",
                    f"{prefix}.button6",
                    f"{prefix}.button8",
                ],
            ]
            if player <= 2
            else [
                [
                    f"{prefix}.button1",
                    f"{prefix}.button2",
                ],
                [
                    f"{prefix}.button3",
                    f"{prefix}.button4",
                ],
            ]
        )
        geometry_players.append(
            {
                "player": player,
                "rows": rows,
                "utilities": [f"{prefix}.start", f"{prefix}.coin"],
            }
        )
    geometry = {
        "layout_id": layout_id,
        "players": geometry_players,
    }
    if layout_id in {"cabinet_controls_v2", "cabinet_controls_v3"}:
        geometry["top_panel_utilities"] = list(_DESIGN_UTILITY_CONTROL_IDS)
    return geometry


def _validated_visualizer_state(
    raw_state: Any,
    controls_mapping: Optional[Dict[str, Any]],
    led_channels_mapping: Optional[Dict[str, Any]] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    if not isinstance(raw_state, dict):
        return None, "visualizerState must be a JSON object"
    try:
        validated = _VisualizerStatePayload.model_validate(raw_state)
    except ValidationError as exc:
        first_error = exc.errors(include_url=False)[0]
        location = ".".join(str(part) for part in first_error.get("loc") or ())
        detail = str(first_error.get("msg") or "invalid value")
        label = f" at '{location}'" if location else ""
        return None, f"Invalid visualizerState{label}: {detail}."

    state = validated.model_dump()
    grounded_draft, legend_error = _ground_design_draft(
        state["visible_draft"],
        controls_mapping,
        led_channels_mapping=led_channels_mapping,
        capability_id="led.visualizer_state.read",
        request_id="visualizer-state-v2",
    )
    if legend_error:
        return None, legend_error["message"]
    state["visible_draft"] = grounded_draft
    state["canonical_geometry"] = _canonical_visualizer_geometry(
        grounded_draft["players"],
        layout_id=grounded_draft["layout_id"],
    )
    return state, None


def _sanitized_persona_context(
    extra_context: Optional[Dict[str, Any]],
    controls_mapping: Optional[Dict[str, Any]],
    led_channels_mapping: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    if not isinstance(extra_context, dict):
        return extra_context

    sanitized = deepcopy(extra_context)
    tier2 = sanitized.get("tier2")
    panel_state = tier2.get("panelState") if isinstance(tier2, dict) else None
    if not isinstance(panel_state, dict):
        return sanitized

    raw_design_draft = _raw_design_draft(extra_context)
    panel_state.pop("designDraft", None)
    if raw_design_draft is not None:
        design_draft, design_error = _validated_design_draft(
            extra_context,
            capability_id="led.design_context.read",
            request_id="design-context-v1",
        )
        grounded_design_draft = None
        if design_error is None:
            grounded_design_draft, design_error = _ground_design_draft(
                design_draft,
                controls_mapping,
                led_channels_mapping=led_channels_mapping,
                capability_id="led.design_context.read",
                request_id="design-context-v1",
            )
        if design_error:
            logger.warning(
                "panel=blinky design_context_rejected reason=%s",
                design_error.get("message", "invalid design context"),
            )
        else:
            panel_state["designDraft"] = grounded_design_draft

    raw_state = _raw_visualizer_state(extra_context)
    if raw_state is None:
        return sanitized
    panel_state.pop("visualizerState", None)
    visualizer_state, error = _validated_visualizer_state(
        raw_state,
        controls_mapping,
        led_channels_mapping,
    )
    if error:
        logger.warning(
            "panel=blinky visualizer_state_rejected reason=%s",
            error,
        )
        return sanitized
    panel_state["visualizerState"] = visualizer_state
    return sanitized


def _load_launchbox_catalog() -> List[Any]:
    # Lazy import keeps ordinary Blinky turns free of LaunchBox initialization.
    from backend.services import launchbox_cache

    platforms_dir = (
        get_launchbox_root(_CANONICAL_DRIVE_ROOT) / "Data" / "Platforms"
    )
    if not platforms_dir.is_dir() or not any(platforms_dir.glob("*.xml")):
        raise RuntimeError("the local LaunchBox platform XML catalog is unavailable")
    games = launchbox_cache.get_games()
    if not isinstance(games, list) or not games:
        raise RuntimeError("the local LaunchBox game catalog is empty")
    return games


def _catalog_value(record: Any, field: str) -> str:
    value = record.get(field) if isinstance(record, dict) else getattr(record, field, None)
    return str(value or "").strip()


def _design_preference_id(kind: str, scope_id: str) -> str:
    safe_id = re.sub(r"[^a-z0-9]+", "_", scope_id.casefold()).strip("_")
    return f"design_{kind}_{safe_id}"[:200].rstrip("_")


def _resolve_design_scope(
    *,
    target_kind: Optional[Literal["game", "family", "global"]],
    target_query: str,
    catalog: List[Any],
    capability_id: str,
    request_id: Optional[str],
) -> Tuple[Optional[Dict[str, str]], Optional[Dict[str, Any]]]:
    if target_kind == "global":
        return {
            "kind": "global",
            "id": "cabinet_default",
            "label": "Cabinet default",
        }, None

    normalized_query = _normalize_design_target(target_query)
    normalized_query = re.sub(r"^(?:all\s+)?(?:the\s+)?", "", normalized_query)
    normalized_query = re.sub(r"\s+games?$", "", normalized_query).strip()
    if not normalized_query:
        return None, _action_error(
            "design_target_invalid",
            "The game or platform target is empty.",
            capability_id=capability_id,
            request_id=request_id,
        )

    games = []
    for record in catalog:
        game_id = _catalog_value(record, "id")
        title = _catalog_value(record, "title")
        platform = _catalog_value(record, "platform")
        if game_id and title and platform:
            games.append({"id": game_id, "title": title, "platform": platform})

    if target_kind == "family":
        if normalized_query == "neo geo":
            return {
                "kind": "family",
                "id": "neo_geo",
                "label": "Neo Geo games",
            }, None
        platforms = {
            platform
            for platform in (game["platform"] for game in games)
            if _normalize_design_target(platform) == normalized_query
        }
        if len(platforms) == 1:
            platform = next(iter(platforms))
            platform_id = re.sub(
                r"[^a-z0-9]+",
                "_",
                _normalize_design_target(platform),
            ).strip("_")
            return {
                "kind": "family",
                "id": platform_id,
                "label": f"{platform} games",
            }, None
        error_code = "design_target_ambiguous" if len(platforms) > 1 else "design_target_not_found"
        return None, _action_error(
            error_code,
            (
                f"The platform target '{target_query}' is ambiguous in the local catalog."
                if platforms
                else f"The platform target '{target_query}' is not in the local catalog."
            ),
            capability_id=capability_id,
            request_id=request_id,
        )

    exact_matches = [
        game
        for game in games
        if _normalize_design_target(game["title"]) == normalized_query
    ]
    if not exact_matches:
        exact_matches = [
            game
            for game in games
            if _normalize_design_target(game["title"].split(":", 1)[0])
            == normalized_query
        ]
    unique_matches = {game["id"]: game for game in exact_matches}
    if len(unique_matches) != 1:
        return None, _action_error(
            "design_target_ambiguous" if unique_matches else "design_target_not_found",
            (
                f"The game target '{target_query}' matches more than one local catalog game."
                if unique_matches
                else f"The game target '{target_query}' is not in the local catalog."
            ),
            capability_id=capability_id,
            request_id=request_id,
        )
    game = next(iter(unique_matches.values()))
    return {
        "kind": "game",
        "id": game["id"],
        "label": game["title"],
    }, None


def _hydrate_design_preference_payload(
    *,
    tool_payload: Dict[str, Any],
    message: str,
    extra_context: Optional[Dict[str, Any]],
    controls_mapping: Optional[Dict[str, Any]],
    led_channels_mapping: Optional[Dict[str, Any]],
    launchbox_catalog: Optional[List[Any]],
    target_kind: Optional[Literal["game", "family", "global"]],
    capability_id: str,
    request_id: Optional[str],
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    draft, draft_error = _validated_design_draft(
        extra_context,
        capability_id=capability_id,
        request_id=request_id,
    )
    if draft_error:
        return None, draft_error
    if tool_payload["draft_id"] != draft["draft_id"]:
        return None, _action_error(
            "design_draft_id_mismatch",
            "The proposed draft_id does not match the frozen LED designer draft.",
            capability_id=capability_id,
            request_id=request_id,
        )

    target_query = tool_payload["target_query"]
    if _normalize_design_target(target_query) not in _normalize_design_target(message):
        return None, _action_error(
            "design_target_mismatch",
            "The proposed target_query is not grounded in the user's request.",
            capability_id=capability_id,
            request_id=request_id,
        )

    grounded_draft, legend_error = _ground_design_draft(
        draft,
        controls_mapping,
        led_channels_mapping=led_channels_mapping,
        capability_id=capability_id,
        request_id=request_id,
    )
    if legend_error:
        return None, legend_error

    resolved_target_kind = target_kind
    if resolved_target_kind is None:
        normalized_message = _normalize_design_target(message)
        normalized_target = _normalize_design_target(target_query)
        resolved_target_kind = (
            "family"
            if (
                re.search(r"\ball\b", normalized_message)
                and re.search(r"\bgames?\b", normalized_message)
            )
            or normalized_target.endswith(" games")
            else "game"
        )
    catalog: List[Any] = []
    if resolved_target_kind != "global":
        try:
            catalog = (
                launchbox_catalog
                if launchbox_catalog is not None
                else _load_launchbox_catalog()
            )
        except Exception as exc:
            return None, _action_error(
                "design_catalog_unavailable",
                (
                    "The local LaunchBox catalog is unavailable: "
                    f"{str(exc) or type(exc).__name__}."
                ),
                capability_id=capability_id,
                request_id=request_id,
            )
        if not isinstance(catalog, list) or not catalog:
            return None, _action_error(
                "design_catalog_unavailable",
                "The local LaunchBox catalog is unavailable or empty.",
                capability_id=capability_id,
                request_id=request_id,
            )
    scope, scope_error = _resolve_design_scope(
        target_kind=resolved_target_kind,
        target_query=target_query,
        catalog=catalog,
        capability_id=capability_id,
        request_id=request_id,
    )
    if scope_error:
        return None, scope_error

    preference_id = _design_preference_id(scope["kind"], scope["id"])
    if capability_id == "led.design.commercial.publish":
        draft_digest = hashlib.sha256(
            json.dumps(
                grounded_draft,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        hydrated = {
            "operation": "publish_design_commercial",
            "design_proposal": {
                "schema_version": 2,
                "preference_id": preference_id,
                "scope": scope,
                "draft_digest": draft_digest,
                "draft": grounded_draft,
            },
        }
        proposal_model = _DesignCommercialPreviewPayload
    else:
        hydrated = {
            "operation": "save_design_preference",
            "design_proposal": {
                "schema_version": 1,
                "preference_id": preference_id,
                "scope": scope,
                "draft": grounded_draft,
            },
        }
        proposal_model = _DesignPreferencePreviewPayload
    try:
        validated = proposal_model.model_validate(hydrated)
    except ValidationError as exc:
        return None, _action_error(
            "design_proposal_invalid",
            f"The server-built design proposal failed validation: {exc.errors(include_url=False)[0]['msg']}.",
            capability_id=capability_id,
            request_id=request_id,
        )
    return validated.model_dump(), None


# Voice capture on the cabinet often prepends a wake word or filler token;
# the classifier reads the sentence that remains after stripping it.
_NATURAL_FIT_VOICE_PREFIX_RE = re.compile(
    r"^\s*(?:(?:hey|hi|ok|okay|uh|um|so|yo|alright|all\s+right)[,!\s]+)*"
    r"(?:blinky[,!\s]+)?",
    re.IGNORECASE,
)
# Shader/bezel/BIOS/frontend vocabulary marks other panels' business; the
# preset only writes MAME cfgs and LED profiles, so those requests never
# belong to this lane even when they mention Neo Geo.
_NATURAL_FIT_FOREIGN_DOMAIN_RE = re.compile(
    r"\b(?:shader|bezel|overlay|(?:uni)?bios|core|playlist|retroarch|launchbox|"
    r"crosshair|scanlines?|marquee|high\s+scores?|scorekeeper|vicky|voice|"
    r"gunner|wizard|dewey|lora|chuck)\b",
    re.IGNORECASE,
)
# Games the Neo Geo preset can never cover (sparse classics, trackball
# titles including common misspellings, and policy-locked fighting games).
_NON_NEO_GEO_TITLE_RE = re.compile(
    r"\b(?:missiles?|missle|galaga|galaxian|pac[\s-]?man|donkey\s+kong|frogger|"
    r"dig\s*dug|centipede|asteroids|defender|joust|robotron|space\s+invaders|"
    r"street\s+fighter|mortal\s+kombat|tekken|killer\s+instinct)\b",
    re.IGNORECASE,
)


def classify_neo_geo_natural_fit_intent(
    message: str,
) -> Literal["status", "preview", "inverse", "none"]:
    """Classify only the server-owned Neo Geo 4/5/6/8 Natural Fit lane."""

    raw = str(message or "").strip()
    if not _has_explicit_natural_fit_intent(raw):
        return "none"
    text = _NATURAL_FIT_VOICE_PREFIX_RE.sub("", raw)
    fit_name = r"(?:natural|comfort)[\s-]*fit"
    if _NATURAL_FIT_FOREIGN_DOMAIN_RE.search(text):
        return "none"
    if _NON_NEO_GEO_TITLE_RE.search(text) and not _has_neo_geo_family_signal(text):
        # The chat lane carries only the Neo Geo preset; a request naming a
        # different game must not produce a mislabeled Neo Geo card.
        return "none"
    if (
        re.match(r"^\s*(?:is|are|was|were|do|does|did|has|have)\b", text, re.IGNORECASE)
        and re.search(rf"\b{fit_name}\b", text, re.IGNORECASE)
        and re.search(
            r"\b(?:on|off|running|going|live|working|active|enabled|applied|"
            r"set\s+up|turned\s+(?:on|off))\b",
            text,
            re.IGNORECASE,
        )
    ):
        # "Is comfort fit on?" style questions are state reads, even when
        # they contain the word "off".
        return "status"
    status_signal = bool(
        re.search(
            r"\b(?:status|active|enabled|ready|readiness|available|applied|"
            r"matching|match\s+count|blockers?|installed\s+games?)\b",
            text,
            re.IGNORECASE,
        )
    )
    historical_configuration_question = bool(
        re.search(r"\bconfig(?:uration|ured)?\b", text, re.IGNORECASE)
        and (
            text.endswith("?")
            or re.match(
                r"^\s*(?:did|do|does|has|have|is|was|were|what|which|show|check)\b",
                text,
                re.IGNORECASE,
            )
        )
        and re.search(r"\b(?:apply|applied|configure|configured)\b", text, re.IGNORECASE)
    )
    historical_applied = bool(re.search(r"\bapplied\b", text, re.IGNORECASE))
    historical_apply_question = bool(
        re.match(
            r"^\s*(?:did|has|have|is|was|were)\b",
            text,
            re.IGNORECASE,
        )
        and re.search(r"\b(?:apply|applied|configure|configured)\b", text, re.IGNORECASE)
    )
    if re.search(
        rf"\b(?:remove|disable|clear|revert|reset|cancel|undo|deactivate|unapply)\b"
        rf"|\bturn\s+off\b"
        rf"|\b(?:get\s+rid\s+of|shut\s+(?:off|down)|switch\s+off|take\s+off)\b"
        rf"|\b(?:kill|drop|ditch|scrap)\s+(?:the\s+)?{fit_name}\b"
        rf"|\b(?:turn|take|switch|shut)\s+(?:the\s+|that\s+|this\s+)?"
        rf"(?:{fit_name}|it|that|this|them|everything)\s+(?:back\s+)?(?:off|down)\b"
        rf"|\b{fit_name}\s+(?:back\s+)?off\b"
        rf"|\bput\s+(?:it|that|this|them|everything|things)\s+back\b"
        rf"|\bno\s+more\s+(?:the\s+)?{fit_name}\b"
        rf"|\bdone\s+with\s+(?:the\s+)?{fit_name}\b"
        rf"|\bgo\s+back\s+to\s+normal\b"
        rf"|\b(?:do\s+not|don't|dont|never)\s+"
        rf"(?:apply|change|configure|map|prepare|preview|remap|set|update|use"
        rf"|{fit_name})\b",
        text,
        re.IGNORECASE,
    ):
        return "inverse"
    if (
        status_signal
        or historical_configuration_question
        or historical_apply_question
        or historical_applied
    ):
        return "status"
    if re.search(
        r"\b(?:but\s+not|except|excluding|without|leave\s+out|skip)\b",
        text,
        re.IGNORECASE,
    ):
        # The preset is all-or-nothing over the server-side Neo Geo catalog;
        # never emit a card that would silently ignore a spoken carve-out.
        return "none"
    preview_verb = (
        r"(?:apply|change|configure|map|prepare|preview|remap|set|stage|update|use)"
    )
    if re.search(r"\bshow\s+me\s+(?:a|the)\s+preview\b", text, re.IGNORECASE):
        return "preview"
    if re.match(
        r"^\s*(?:can|could|may|would)\s+(?:i|it)\b",
        text,
        re.IGNORECASE,
    ) and re.search(r"\bpreview\b", text, re.IGNORECASE):
        return "preview"
    if re.match(
        rf"^\s*(?:please\s+)?{preview_verb}\b",
        text,
        re.IGNORECASE,
    ):
        return "preview"
    if re.match(
        rf"^\s*(?:can|could|would|will)\s+you\s+(?:please\s+)?{preview_verb}\b",
        text,
        re.IGNORECASE,
    ):
        return "preview"
    if re.search(r"\b(?:i\s+(?:need|want)|let(?:'s| us))\b", text, re.IGNORECASE) and re.search(
        rf"\b{preview_verb}\b",
        text,
        re.IGNORECASE,
    ):
        return "preview"
    # The feature name itself is the requested action when the message leads
    # with it, follows a modal ("can you comfort fit..."), an activation verb
    # ("turn on comfort fit"), desire phrasing ("I would like ... comfort
    # fit"), or a casual go-signal ("do the comfort fit thing"). Questions
    # about the program ("why would i want a natural fit?") stay out.
    asks_about_it = re.match(
        r"^\s*(?:why|what|how|should|who|when|where)\b", text, re.IGNORECASE
    )
    names_the_program = re.search(rf"\b{fit_name}\b", text, re.IGNORECASE)
    # A sentence that LEADS with the fit name is an imperative only when the
    # name is the whole request or is followed by an object-ish word; leads
    # like "comfort fit needs to go" must not read as apply requests.
    if re.match(
        rf"^\s*(?:please\s+)?{fit_name}\s*[.!]*\s*$",
        text,
        re.IGNORECASE,
    ) or re.match(
        rf"^\s*(?:please\s+)?{fit_name}\s+"
        rf"(?:the|my|our|all|both|every(?:thing)?|it|them|these|those|"
        rf"please|now|on|for|to|neo|mvs|aes|games?|p[12]|players?)\b",
        text,
        re.IGNORECASE,
    ):
        return "preview"
    if re.match(
        rf"^\s*(?:can|could|would|will)\s+(?:you|we|i)\s+(?:please\s+)?"
        rf"(?:get\s+)?(?:the\s+)?{fit_name}",
        text,
        re.IGNORECASE,
    ):
        return "preview"
    if names_the_program and not asks_about_it:
        if re.search(
            r"\b(?:turn(?:ing)?\s+on|enable|enabling|activate|activating|"
            r"start(?:ing)?|run(?:ning)?|fire\s+up|switch(?:ing)?\s+(?:to|on)|"
            r"apply(?:ing)?)\b",
            text,
            re.IGNORECASE,
        ):
            return "preview"
        # put/throw/slap count as activation only in a "... the fit on" shape;
        # a bare "put" would wrongly preview reverts like "put it back".
        if re.search(
            rf"\b(?:put(?:ting)?|throw(?:ing)?|slap(?:ping)?)\s+(?:the\s+)?{fit_name}\s+on\b"
            rf"|\b(?:put(?:ting)?|throw(?:ing)?|slap(?:ping)?)\s+on\s+(?:the\s+)?{fit_name}\b",
            text,
            re.IGNORECASE,
        ):
            return "preview"
        if re.search(
            r"\b(?:(?:i|we)\s+(?:would\s+like|want|need)|(?:i|we)'?d\s+like|"
            r"make|let'?s|let\s+us)\b",
            text,
            re.IGNORECASE,
        ):
            return "preview"
        if re.search(
            rf"\b(?:do|give\s+me|gimme|go\s+ahead\s+with|get)\s+(?:the\s+)?{fit_name}\b",
            text,
            re.IGNORECASE,
        ):
            return "preview"
    if (
        re.search(rf"\b{preview_verb}\b", text, re.IGNORECASE)
        and not _ADVISORY_CHANGE_RE.match(text)
        and not _READ_ONLY_REQUEST_RE.match(text)
        and not text.endswith("?")
    ):
        return "preview"
    return "none"


def _validated_preview_payload(
    capability_id: str, payload: Dict[str, Any]
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    if capability_id == "led.natural_fit.collection.apply" and payload == {}:
        payload = {"preset_id": "neo_geo_mvs_4568"}
    try:
        encoded_payload = json.dumps(payload, separators=(",", ":"))
    except (TypeError, ValueError):
        return None, "Preview payload must contain JSON-compatible values."
    if len(encoded_payload.encode("utf-8")) > 32768:
        return None, "Preview payload exceeds the 32 KiB safety limit."

    model_class = _PREVIEW_PAYLOAD_MODELS.get(capability_id)
    if model_class is None:
        return None, "That capability has no registered preview payload contract."
    try:
        validated = model_class.model_validate(payload)
    except ValidationError as exc:
        first_error = exc.errors(include_url=False)[0]
        location = ".".join(str(part) for part in first_error.get("loc") or ())
        detail = str(first_error.get("msg") or "invalid value")
        label = f" at '{location}'" if location else ""
        return None, f"Invalid preview payload{label}: {detail}."

    normalized = validated.model_dump(exclude_none=True)
    if capability_id == "led.channel.apply":
        updates = list(normalized.get("updates") or [])
        updates.extend(
            {"logical_button": logical_button, **entry}
            for logical_button, entry in (normalized.get("channels") or {}).items()
        )
        normalized = {"updates": updates}
    return normalized, None


def _canonical_preview_title(
    capability_id: str, payload: Dict[str, Any]
) -> str:
    if capability_id == "led.profile.apply":
        return f"Preview LED profile {payload['profile']['profile_name']}"
    if capability_id == "led.channel.apply":
        count = len(payload.get("updates") or [])
        suffix = "" if count == 1 else "s"
        return f"Preview {count} LED channel mapping update{suffix}"
    if capability_id == "led.game_profile.apply":
        return f"Preview game lighting for {payload['game_id']}"
    if capability_id == "led.design.remember_game":
        return "Preview current LED design for the selected game"
    if capability_id == "led.platform_scheme.apply":
        return f"Preview {payload['platform']} platform lighting"
    if capability_id == "led.design.preference.apply":
        scope = (payload.get("design_proposal") or {}).get("scope") or {}
        return f"Preview current LED design for {scope.get('label') or 'the selected target'}"
    if capability_id == "led.design.commercial.publish":
        scope = (payload.get("design_proposal") or {}).get("scope") or {}
        return (
            "Preview commercial LEDBlinky design for "
            f"{scope.get('label') or 'the selected target'}"
        )
    if capability_id == "led.natural_fit.collection.apply":
        return "Preview Neo Geo MVS controls and lighting on buttons 4, 5, 6, and 8"
    if capability_id == "led.blinky_export.sync":
        return "Preview LEDBlinky export sync"
    if capability_id == "led.device_doctor.repair":
        return "Preview LEDBlinky Device Doctor repair"
    return "Preview Blinky change"


def _writable_preview_capability_ids() -> List[str]:
    return sorted(
        capability_id
        for capability_id, capability in BLINKY_CAPABILITY_REGISTRY.items()
        if capability.get("access") == "writable"
        and "preview" in (capability.get("actions") or {})
    )


_BLINKY_PREVIEW_TOOLS = [
    {
        "name": _BLINKY_PREVIEW_TOOL_NAME,
        "description": (
            "Propose a non-mutating preview for a Blinky-owned persistent change. "
            "This tool never applies a change. Use it exactly once when the user asks "
            "to change persistent LED configuration."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "capability_id": {
                    "type": "string",
                    "enum": _writable_preview_capability_ids(),
                },
                "phase": {
                    "type": "string",
                    "enum": ["preview"],
                },
                "title": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 200,
                },
                "payload": {
                    "type": "object",
                    "description": "Inputs needed by the registered preview capability.",
                },
            },
            "required": ["capability_id", "phase", "title", "payload"],
        },
    }
]


def _prompt_candidates() -> List[Path]:
    project_root = Path(__file__).resolve().parents[2]
    return [
        project_root / "prompts" / "blinky.prompt",
        _CANONICAL_DRIVE_ROOT / "prompts" / "blinky.prompt",
    ]


def _knowledge_candidates() -> List[Path]:
    project_root = Path(__file__).resolve().parents[2]
    return [
        project_root / "prompts" / "blinky_knowledge.md",
        _CANONICAL_DRIVE_ROOT / "prompts" / "blinky_knowledge.md",
    ]


def _load_optional_knowledge_pack() -> str:
    for candidate in _knowledge_candidates():
        if candidate.exists():
            return candidate.read_text(encoding="utf-8").strip()
    return ""


def _append_knowledge_pack(prompt: str, knowledge_text: str) -> str:
    if not knowledge_text:
        return prompt
    return (
        f"{prompt}\n\n"
        "--- BLINKY DIAGNOSTIC KNOWLEDGE PACK ---\n"
        f"{knowledge_text}"
    )


def _load_prompt_variants() -> Dict[str, str]:
    if _PROMPT_CACHE:
        return _PROMPT_CACHE

    prompt_text: Optional[str] = None
    for candidate in _prompt_candidates():
        if candidate.exists():
            prompt_text = candidate.read_text(encoding="utf-8").strip()
            break

    if prompt_text is None:
        raise FileNotFoundError(
            f"panel=blinky prompt file not found; tried: {_prompt_candidates()}"
        )

    knowledge_text = _load_optional_knowledge_pack()

    if "---DIAGNOSIS---" in prompt_text:
        chat_prompt, diagnosis_prompt = prompt_text.split("---DIAGNOSIS---", 1)
        _PROMPT_CACHE["chat"] = _append_knowledge_pack(chat_prompt.strip(), knowledge_text)
        _PROMPT_CACHE["diagnosis"] = _append_knowledge_pack(
            diagnosis_prompt.strip(), knowledge_text
        )
    else:
        cleaned = prompt_text.strip()
        _PROMPT_CACHE["chat"] = _append_knowledge_pack(cleaned, knowledge_text)
        _PROMPT_CACHE["diagnosis"] = _append_knowledge_pack(cleaned, knowledge_text)

    return _PROMPT_CACHE


def _build_system_prompt(
    *,
    extra_context: Optional[Dict[str, Any]],
    is_diagnosis_mode: bool,
    turn_mode: Optional[str] = None,
    session_audience: Optional[str] = None,
) -> str:
    variants = _load_prompt_variants()
    prompt = variants["diagnosis"] if is_diagnosis_mode else variants["chat"]

    mode = normalize_mode(turn_mode, diagnosis_mode=is_diagnosis_mode)
    audience = normalize_session_audience(session_audience)
    merged_context: Dict[str, Any] = {
        "constitution": {
            "conversationMode": mode,
            "sessionAudience": audience,
            "blinkyConstitution": capability_registry_for_prompt(),
        }
    }
    if extra_context:
        merged_context["cabinet"] = extra_context

    context_text = json.dumps(merged_context, indent=2, default=str)
    layout_knowledge = "\n".join(
        f"- {fact}" for fact in _LAYOUT_KNOWLEDGE_V1
    )
    preview_contract = (
        "--- RELIABLE PREVIEW CONTRACT ---\n"
        f"For every persistent Blinky change proposal, call {_BLINKY_PREVIEW_TOOL_NAME} "
        "exactly once. Do not emit a fenced action block when the tool is available. "
        "The only allowed phase is preview; never request apply, delete, repair, or sync "
        "directly. Never say a preview is staged/ready or a change is applied: only the "
        "cabinet API result can establish those states. For "
        "led.design.commercial.publish (and the compatibility-only "
        "led.design.preference.apply lane), the tool payload must contain only draft_id "
        "and target_query from the user's request. Never copy, infer, summarize, or "
        "modify the frozen draft's controls, colors, or effects; the server hydrates them from cabinet "
        "context after validating the setup legend. visualizerState is read-only "
        "explanation context and can never supply or authorize a write; designDraft is "
        "the only design action source. Propose led.natural_fit.collection.apply only "
        "when the current user request explicitly says Natural Fit or preset. Numeric "
        "button/layout wording alone is the retired design-first lane."
    )
    return (
        f"{prompt}\n\n"
        "--- VERIFIED LAYOUT SHORTHAND KNOWLEDGE V1 ---\n"
        f"{layout_knowledge}\n"
        "Use these bounded facts for explanation only. Never infer colors, physical "
        "placement, a scope, or a writable proposal from them.\n\n"
        f"{preview_contract}\n\n"
        f"--- CURRENT CABINET CONTEXT ---\n{context_text}"
    )


def _extract_reply(result: Dict[str, Any]) -> str:
    candidates = result.get("candidates")
    if isinstance(candidates, list) and candidates:
        first_candidate = candidates[0]
        candidate_content = (
            first_candidate.get("content")
            if isinstance(first_candidate, dict)
            else None
        )
        parts = (
            candidate_content.get("parts", [])
            if isinstance(candidate_content, dict)
            else []
        )
        if isinstance(parts, list) and parts:
            text_parts = [
                str(part.get("text", "")).strip()
                for part in parts
                if isinstance(part, dict) and part.get("text")
            ]
            merged = "\n".join(part for part in text_parts if part).strip()
            if merged:
                return merged

    text = result.get("text")
    if isinstance(text, str) and text.strip():
        return text.strip()

    content = result.get("content")
    if isinstance(content, list):
        text_parts = [
            str(block.get("text", "")).strip()
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        merged = "\n".join(part for part in text_parts if part).strip()
        if merged:
            return merged
    elif isinstance(content, str) and content.strip():
        return content.strip()

    response_text = result.get("response")
    if isinstance(response_text, str) and response_text.strip():
        return response_text.strip()

    return ""


def _extract_stop_reason(result: Dict[str, Any]) -> str:
    stop_reason = result.get("stop_reason") or result.get("finish_reason")
    if isinstance(stop_reason, str) and stop_reason.strip():
        return stop_reason.strip()

    candidates = result.get("candidates")
    if isinstance(candidates, list) and candidates:
        first_candidate = candidates[0]
        candidate_stop_reason = (
            first_candidate.get("finishReason")
            if isinstance(first_candidate, dict)
            else None
        )
        if isinstance(candidate_stop_reason, str) and candidate_stop_reason.strip():
            return candidate_stop_reason.strip()
    return "unknown"


def _decode_tool_arguments(value: Any) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    if isinstance(value, dict):
        return value, None
    if isinstance(value, str):
        try:
            decoded = json.loads(value)
        except json.JSONDecodeError:
            return None, "Tool arguments are not valid JSON."
        if isinstance(decoded, dict):
            return decoded, None
    return None, "Tool arguments must be a JSON object."


def _extract_native_preview_calls(
    result: Dict[str, Any],
) -> List[Tuple[Optional[Dict[str, Any]], Optional[str]]]:
    """Collect preview tool calls from supported proxy response shapes."""

    calls: List[Tuple[Optional[Dict[str, Any]], Optional[str]]] = []

    def add_call(call: Any) -> None:
        if not isinstance(call, dict) or call.get("name") != _BLINKY_PREVIEW_TOOL_NAME:
            return
        if "args" in call:
            arguments = call.get("args")
        elif "input" in call:
            arguments = call.get("input")
        else:
            arguments = call.get("arguments")
        calls.append(_decode_tool_arguments(arguments))

    for key in ("functionCall", "function_call"):
        add_call(result.get(key))

    content_blocks = result.get("content")
    if not isinstance(content_blocks, list):
        content_blocks = []
    for block in content_blocks:
        if not isinstance(block, dict):
            continue
        if block.get("type") in {"tool_use", "function_call"}:
            add_call(block)
        for key in ("functionCall", "function_call"):
            add_call(block.get(key))

    candidates = result.get("candidates")
    if not isinstance(candidates, list):
        candidates = []
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        content = candidate.get("content") or {}
        if not isinstance(content, dict):
            continue
        parts = content.get("parts")
        if not isinstance(parts, list):
            continue
        for part in parts:
            if not isinstance(part, dict):
                continue
            for key in ("functionCall", "function_call"):
                add_call(part.get(key))

    top_level_tool_calls = result.get("tool_calls")
    if isinstance(top_level_tool_calls, list):
        for call in top_level_tool_calls:
            if isinstance(call, dict):
                add_call(call.get("function") or call)

    choices = result.get("choices")
    if not isinstance(choices, list):
        choices = []
    for choice in choices:
        if not isinstance(choice, dict):
            continue
        message = choice.get("message") or {}
        if not isinstance(message, dict):
            continue
        tool_calls = message.get("tool_calls")
        if not isinstance(tool_calls, list):
            continue
        for call in tool_calls:
            if isinstance(call, dict):
                add_call(call.get("function") or call)

    return calls


def _extract_legacy_action(
    reply: str,
) -> Tuple[str, Optional[Dict[str, Any]], Optional[Dict[str, Any]], bool]:
    """Remove and normalize one transitional fenced action block."""

    matches = list(_LEGACY_ACTION_BLOCK_RE.finditer(reply))
    clean_reply = _LEGACY_ACTION_BLOCK_RE.sub("", reply).strip()
    if not matches:
        return clean_reply, None, None, False
    if len(matches) != 1:
        return (
            clean_reply,
            None,
            _action_error(
                "multiple_action_requests",
                "Blinky returned more than one preview proposal, so none was accepted.",
            ),
            True,
        )

    try:
        candidate = json.loads(matches[0].group(1).strip())
    except json.JSONDecodeError:
        return (
            clean_reply,
            None,
            _action_error(
                "malformed_action_request",
                "Blinky returned an invalid legacy preview proposal.",
            ),
            True,
        )
    if not isinstance(candidate, dict):
        return (
            clean_reply,
            None,
            _action_error(
                "malformed_action_request",
                "Blinky's legacy preview proposal must be a JSON object.",
            ),
            True,
        )
    return clean_reply, candidate, None, True


def _unsupported_bulk_platform_request(
    *, capability_id: str, title: str, payload: Dict[str, Any], message: str
) -> bool:
    if capability_id != "led.platform_scheme.apply":
        return False
    platform_terms = " ".join(
        str(value or "")
        for value in (
            message,
            title,
            payload.get("platform"),
            payload.get("lane"),
            payload.get("vendor_lane"),
        )
    )
    return bool(re.search(r"\bneo[\s-]?geo\b|\bmame\b", platform_terms, re.IGNORECASE))


def _validate_preview_candidate(
    candidate: Any,
    *,
    message: str,
    mode: str,
    session_audience: str,
    legacy: bool,
    extra_context: Optional[Dict[str, Any]] = None,
    controls_mapping: Optional[Dict[str, Any]] = None,
    led_channels_mapping: Optional[Dict[str, Any]] = None,
    launchbox_catalog: Optional[List[Any]] = None,
    design_target_kind: Optional[Literal["game", "family", "global"]] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    request_id = _new_request_id()
    if not isinstance(candidate, dict):
        return None, _action_error(
            "malformed_action_request",
            "Blinky's preview proposal must be a JSON object.",
            request_id=request_id,
        )

    if legacy:
        action_type = candidate.get("type")
        if action_type not in (None, "blinky_capability_action"):
            return None, _action_error(
                "unsupported_action_type",
                "Blinky returned an unsupported legacy action type.",
                request_id=request_id,
            )

    capability_id = str(
        candidate.get("capability_id") or candidate.get("capabilityId") or ""
    ).strip()
    phase = (
        str(candidate.get("phase") or candidate.get("action") or "").strip().lower()
    )
    title = str(
        candidate.get("title")
        or candidate.get("display")
        or candidate.get("description")
        or ""
    ).strip()

    if not capability_id:
        return None, _action_error(
            "missing_capability_id",
            "Blinky's preview proposal did not identify a capability.",
            request_id=request_id,
        )
    if capability_id in {
        "led.design.preference.apply",
        "led.design.commercial.publish",
    }:
        unexpected_fields = sorted(
            set(candidate) - {"capability_id", "phase", "title", "payload"}
        )
        if unexpected_fields:
            return None, _action_error(
                "invalid_preview_payload",
                (
                    "Blinky's design preview proposal contains unsupported fields: "
                    f"{', '.join(unexpected_fields)}."
                ),
                capability_id=capability_id,
                request_id=request_id,
            )
    if phase != "preview":
        code = (
            "direct_apply_rejected"
            if phase in {"apply", "delete", "repair", "sync"}
            else "invalid_preview_phase"
        )
        return None, _action_error(
            code,
            "Persistent Blinky changes must begin with a preview; direct apply requests are blocked.",
            capability_id=capability_id,
            request_id=request_id,
        )
    if not title or len(title) > 200:
        return None, _action_error(
            "invalid_preview_title",
            "Blinky's preview proposal needs a title between 1 and 200 characters.",
            capability_id=capability_id,
            request_id=request_id,
        )
    if "payload" not in candidate or not isinstance(candidate.get("payload"), dict):
        return None, _action_error(
            "invalid_preview_payload",
            "Blinky's preview proposal payload must be a JSON object.",
            capability_id=capability_id,
            request_id=request_id,
        )

    capability = BLINKY_CAPABILITY_REGISTRY.get(capability_id)
    if capability is None:
        return None, _action_error(
            "unknown_capability",
            f"Blinky does not own capability '{capability_id}'.",
            capability_id=capability_id,
            request_id=request_id,
        )
    if capability.get("access") != "writable":
        return None, _action_error(
            "preview_not_persistent",
            f"Capability '{capability_id}' is not a persistent Blinky write lane.",
            capability_id=capability_id,
            request_id=request_id,
        )

    try:
        enforce_capability_action(
            capability_id=capability_id,
            action="preview",
            mode=mode,
            session_audience=session_audience,
            confirmed=False,
        )
    except BlinkyCapabilityFault as exc:
        return None, _action_error(
            exc.code,
            exc.message,
            capability_id=capability_id,
            request_id=request_id,
        )

    if (
        capability_id == "led.natural_fit.collection.apply"
        and classify_neo_geo_natural_fit_intent(message) != "preview"
    ):
        return None, _action_error(
            "natural_fit_explicit_intent_required",
            (
                "The Neo Geo Natural Fit preview requires the current request to "
                "explicitly ask to apply or preview Natural Fit or its preset. "
                "Informational, status, inverse, numeric, and generic layout "
                "wording cannot select that capability."
            ),
            capability_id=capability_id,
            request_id=request_id,
        )

    payload, payload_error = _validated_preview_payload(
        capability_id, candidate["payload"]
    )
    if payload_error:
        return None, _action_error(
            "invalid_preview_payload",
            payload_error,
            capability_id=capability_id,
            request_id=request_id,
        )

    if capability_id in {
        "led.design.preference.apply",
        "led.design.commercial.publish",
    }:
        payload, design_error = _hydrate_design_preference_payload(
            tool_payload=payload,
            message=message,
            extra_context=extra_context,
            controls_mapping=controls_mapping,
            led_channels_mapping=led_channels_mapping,
            launchbox_catalog=launchbox_catalog,
            target_kind=design_target_kind,
            capability_id=capability_id,
            request_id=request_id,
        )
        if design_error:
            return None, design_error

    title = _canonical_preview_title(capability_id, payload)
    if _unsupported_bulk_platform_request(
        capability_id=capability_id,
        title=title,
        payload=payload,
        message=message,
    ):
        return None, _action_error(
            "unsupported_bulk_platform_scheme",
            (
                "Neo Geo and MAME bulk platform previews are blocked. The current "
                "platform-scheme API supports console games through the OTHER lane only."
            ),
            capability_id=capability_id,
            request_id=request_id,
        )

    return (
        {
            "request_id": request_id,
            "capability_id": capability_id,
            "phase": "preview",
            "title": title,
            "payload": payload,
        },
        None,
    )


def _contains_unverified_success_claim(reply: str) -> bool:
    return any(pattern.search(reply) for pattern in _UNVERIFIED_SUCCESS_PATTERNS)


def _resolve_preview_contract(
    result: Dict[str, Any],
    *,
    message: str,
    mode: str,
    session_audience: str,
    extra_context: Optional[Dict[str, Any]] = None,
    controls_mapping: Optional[Dict[str, Any]] = None,
    led_channels_mapping: Optional[Dict[str, Any]] = None,
    launchbox_catalog: Optional[List[Any]] = None,
) -> Tuple[str, Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    reply = _strip_turn_context_tag(_extract_reply(result))
    native_calls = _extract_native_preview_calls(result)
    clean_reply, legacy_candidate, legacy_error, had_legacy_block = (
        _extract_legacy_action(reply)
    )

    if len(native_calls) > 1 or (native_calls and had_legacy_block):
        error = _action_error(
            "multiple_action_requests",
            "Blinky returned multiple preview proposals, so none was accepted.",
        )
        return f"I couldn't prepare a safe preview. {error['message']}", None, error
    if had_legacy_block:
        error = _action_error(
            "legacy_action_unsupported",
            (
                "Blinky returned a prose-embedded action. Legacy prose actions are "
                "blocked; the model must use the structured preview tool."
            ),
        )
        return f"I couldn't prepare a safe preview. {error['message']}", None, error
    if legacy_error:
        return f"I couldn't prepare a safe preview. {legacy_error['message']}", None, legacy_error

    candidate: Optional[Dict[str, Any]] = None
    if native_calls:
        candidate, decode_error = native_calls[0]
        if decode_error:
            error = _action_error("malformed_action_request", decode_error)
            return f"I couldn't prepare a safe preview. {error['message']}", None, error

    if candidate is not None:
        action_request, action_error = _validate_preview_candidate(
            candidate,
            message=message,
            mode=mode,
            session_audience=session_audience,
            legacy=False,
            extra_context=extra_context,
            controls_mapping=controls_mapping,
            led_channels_mapping=led_channels_mapping,
            launchbox_catalog=launchbox_catalog,
        )
        if action_error:
            return f"I couldn't prepare a safe preview. {action_error['message']}", None, action_error
        return (
            (
                f"Preparing “{action_request['title']}”. The preview card will report "
                "success or the blocking error before Apply is enabled."
            ),
            action_request,
            None,
        )

    if _looks_like_persistent_change_request(message):
        error = _action_error(
            "missing_action_request",
            (
                "Blinky did not return the required structured preview request, so no "
                "preview or apply was attempted."
            ),
        )
        return f"I couldn't prepare a safe preview. {error['message']}", None, error

    if _contains_unverified_success_claim(clean_reply):
        error = _action_error(
            "unverified_action_claim",
            (
                "Chat output cannot confirm that a preview was created or a change was "
                "applied. Only the preview/apply API result can confirm that state."
            ),
        )
        return f"I couldn't confirm that operation. {error['message']}", None, error

    return clean_reply, None, None


def _strip_turn_context_tag(reply: str) -> str:
    return re.sub(r"(?i)\[mode=[^\];]*;\s*audience=[^\]]*\]\s*", "", reply).strip()


def _history_content(turn: Dict[str, Any], *, diagnosis_mode: bool) -> str:
    content = str(turn.get("content") or "").strip()
    metadata = {
        key: turn.get(key)
        for key in ("turnId", "timestamp", "capabilityActions")
        if turn.get(key) not in (None, [], "")
    }
    metadata["mode"] = normalize_mode(turn.get("mode"), diagnosis_mode=diagnosis_mode)
    metadata["sessionAudience"] = normalize_session_audience(turn.get("sessionAudience"))
    return f"[turn-context {json.dumps(metadata, default=str, separators=(',', ':'))}] {content}"


def _provider_failure_fallback_reply(message: str = "") -> str:
    # The persona must stay aware of the comfort-fit program even with the AI
    # provider down: that lane is deterministic and never needed the provider.
    if _mentions_comfort_fit_program(message):
        return (
            "Blinky's AI provider is unavailable, but the comfort-fit program "
            "does not need it. The server-owned Natural Fit preset puts Neo Geo "
            "A/B/C/D four-across on buttons 4/5/6/8 with red, yellow, green, "
            "and blue lighting. Say 'comfort fit the Neo Geo games' to get the "
            "preview card, or open Cabinet Coordination to run the marry pass "
            "that unlocks Apply."
        )
    return (
        "Blinky's AI provider is unavailable right now, so I'm using local readiness. "
        "Status: degraded. Software checks can continue, but physical LED proof still "
        "requires the operator to visually confirm cabinet output. Run Device Doctor "
        "or Roll Call before claiming cabinet lighting is ready."
    )


def _natural_fit_status_reply(status: Optional[Dict[str, Any]]) -> str:
    authoritative = status if isinstance(status, dict) else {}
    if not authoritative or authoritative.get("status_error"):
        detail = str(authoritative.get("status_error") or "authoritative status was not provided")
        return (
            f"Neo Geo Natural Fit transactional status could not be read: {detail}. "
            "Physical verification has not been recorded."
        )
    presets = authoritative.get("presets")
    preset = (
        presets.get("neo_geo_mvs_4568")
        if isinstance(presets, dict) and isinstance(presets.get("neo_geo_mvs_4568"), dict)
        else {}
    )
    matching_count = preset.get("matching_game_count", preset.get("matching_count", 0))
    blockers = [
        str(blocker)
        for blocker in (preset.get("blockers") or [])
        if str(blocker).strip()
    ]
    physical_verification_recorded = bool(
        authoritative.get("physical_verification_recorded")
        or preset.get("physical_verification_recorded")
    )
    return (
        f"Neo Geo Natural Fit transactional state is "
        f"{'enabled' if authoritative.get('neo_geo_enabled') else 'not enabled'}. "
        f"Matching installed games: {matching_count}. "
        f"Preview readiness: {'ready' if preset.get('ready') else 'blocked'}. "
        f"Blockers: {'; '.join(blockers) if blockers else 'none'}. "
        + (
            "Physical verification has been recorded."
            if physical_verification_recorded
            else "Physical verification has not been recorded."
        )
    )


def chat_with_blinky(
    *,
    message: str,
    history: List[Dict[str, Any]],
    cabinet_id: Optional[str],
    extra_context: Optional[Dict[str, Any]] = None,
    is_diagnosis_mode: bool = False,
    turn_mode: Optional[str] = None,
    session_audience: Optional[str] = None,
    natural_fit_status: Optional[Dict[str, Any]] = None,
    layout_controls_mapping: Optional[Dict[str, Any]] = None,
    design_led_channels_mapping: Optional[Dict[str, Any]] = None,
    launchbox_catalog: Optional[List[Any]] = None,
) -> Dict[str, Any]:
    mode = normalize_mode(turn_mode, diagnosis_mode=is_diagnosis_mode)
    audience = normalize_session_audience(session_audience)
    layout_preference_intent = classify_neo_geo_layout_preference_intent(message)
    design_preference_target = _design_target_from_message(message)
    resolved_cabinet_id = cabinet_id or "unknown-cabinet"

    logger.info(
        "panel=blinky service_start cabinet_id=%s requested_diagnosis_mode=%s mode=%s audience=%s history_turns=%s",
        resolved_cabinet_id,
        is_diagnosis_mode,
        mode,
        audience,
        len(history or []),
    )

    if (
        layout_preference_intent == "preview"
        and design_preference_target is None
    ):
        return {
            "reply": (
                "The direct numeric/layout shortcut is retired. Open Design, paint the "
                "cabinet controls you want, choose Use with Blinky…, then tell me the "
                "game or platform that design should apply to."
            ),
            "provider": "deterministic",
            "model": "legacy_numeric_layout_retired",
            "cabinet_id": resolved_cabinet_id,
            "isDiagnosisMode": bool(is_diagnosis_mode),
            "turnMode": mode,
            "sessionAudience": audience,
        }
    if design_preference_target is not None:
        target_kind, target_query = design_preference_target
        raw_draft = _raw_design_draft(extra_context)
        draft_id = (
            raw_draft.get("draft_id")
            if isinstance(raw_draft, dict)
            and isinstance(raw_draft.get("draft_id"), str)
            and raw_draft["draft_id"].strip()
            else "missing-design-draft"
        )
        action_request, action_error = _validate_preview_candidate(
            {
                "capability_id": "led.design.commercial.publish",
                "phase": "preview",
                "title": "Preview frozen LED designer draft",
                "payload": {
                    "draft_id": draft_id,
                    "target_query": target_query,
                },
            },
            message=message,
            mode=mode,
            session_audience=audience,
            legacy=False,
            extra_context=extra_context,
            controls_mapping=layout_controls_mapping,
            led_channels_mapping=design_led_channels_mapping,
            launchbox_catalog=launchbox_catalog,
            design_target_kind=target_kind,
        )
        if action_error:
            return {
                "reply": f"I couldn't prepare a safe preview. {action_error['message']}",
                "provider": "deterministic",
                "model": "design_commercial_preview",
                "cabinet_id": resolved_cabinet_id,
                "isDiagnosisMode": bool(is_diagnosis_mode),
                "turnMode": mode,
                "sessionAudience": audience,
                "action_error": action_error,
            }
        return {
            "reply": (
                f"Preparing “{action_request['title']}”. The preview card will report "
                "success or the blocking error before Apply is enabled."
            ),
            "provider": "deterministic",
            "model": "design_commercial_preview",
            "cabinet_id": resolved_cabinet_id,
            "isDiagnosisMode": bool(is_diagnosis_mode),
            "turnMode": mode,
            "sessionAudience": audience,
            "action_request": action_request,
        }
    intent = classify_neo_geo_natural_fit_intent(message)
    if intent == "status":
        return {
            "reply": _natural_fit_status_reply(natural_fit_status),
            "provider": "deterministic",
            "model": "natural_fit_status",
            "cabinet_id": resolved_cabinet_id,
            "isDiagnosisMode": bool(is_diagnosis_mode),
            "turnMode": mode,
            "sessionAudience": audience,
        }
    if intent == "preview":
        action_request = {
            "request_id": _new_request_id(),
            "capability_id": "led.natural_fit.collection.apply",
            "phase": "preview",
            "title": _canonical_preview_title(
                "led.natural_fit.collection.apply",
                {"preset_id": "neo_geo_mvs_4568"},
            ),
            "payload": {"preset_id": "neo_geo_mvs_4568"},
        }
        return {
            "reply": (
                f"Preparing “{action_request['title']}”. The preview card will report "
                "success or the blocking error before Apply is enabled."
            ),
            "provider": "deterministic",
            "model": "natural_fit_preview",
            "cabinet_id": resolved_cabinet_id,
            "isDiagnosisMode": bool(is_diagnosis_mode),
            "turnMode": mode,
            "sessionAudience": audience,
            "action_request": action_request,
        }
    if intent == "inverse":
        error = _action_error(
            "unsupported_natural_fit_operation",
            (
                "The server-owned Neo Geo Natural Fit capability can only preview "
                "the 4/5/6/8 apply preset. Remove, disable, reset, revert, and "
                "negated operations are blocked."
            ),
            capability_id="led.natural_fit.collection.apply",
        )
        return {
            "reply": f"I couldn't prepare a safe preview. {error['message']}",
            "provider": "deterministic",
            "model": "natural_fit_inverse",
            "cabinet_id": resolved_cabinet_id,
            "isDiagnosisMode": bool(is_diagnosis_mode),
            "turnMode": mode,
            "sessionAudience": audience,
            "action_error": error,
        }

    grounded_visualizer_state = None
    raw_visualizer_state = _raw_visualizer_state(extra_context)
    if raw_visualizer_state is not None:
        grounded_visualizer_state, _visualizer_error = _validated_visualizer_state(
            raw_visualizer_state,
            layout_controls_mapping,
            design_led_channels_mapping,
        )
    knowledge_reply = _layout_knowledge_reply(
        message,
        grounded_visualizer_state,
    )
    if knowledge_reply is not None:
        return {
            "reply": knowledge_reply,
            "provider": "deterministic",
            "model": "blinky_layout_knowledge_v1",
            "cabinet_id": resolved_cabinet_id,
            "isDiagnosisMode": bool(is_diagnosis_mode),
            "turnMode": mode,
            "sessionAudience": audience,
        }

    client = SecureAIClient()
    resolved_cabinet_id = cabinet_id or client.cabinet_id or "unknown-cabinet"
    routed = route_for_text(message, mode=mode, session_audience=audience)
    if routed:
        response = {
            "reply": routed["message"],
            "provider": "deterministic",
            "model": "blinky_constitution",
            "cabinet_id": resolved_cabinet_id,
            "isDiagnosisMode": bool(is_diagnosis_mode),
            "turnMode": mode,
            "sessionAudience": audience,
            "routed": routed,
        }
        if _looks_like_persistent_change_request(message):
            response["action_error"] = _action_error(
                "routed_change_not_owned",
                (
                    f"{routed['message']} Blinky did not create a preview because this "
                    "change belongs to another assistant."
                ),
            )
        return response

    direct = detect_direct_template(
        message,
        mode=mode,
        session_audience=audience,
        has_prior_turns=bool(history),
    )
    if direct:
        response = {
            "reply": direct["message"],
            "provider": "deterministic",
            "model": "blinky_constitution",
            "cabinet_id": resolved_cabinet_id,
            "isDiagnosisMode": bool(is_diagnosis_mode),
            "turnMode": mode,
            "sessionAudience": audience,
            "directTemplate": direct["situation"],
        }
        if direct["situation"] in {
            "profile_specific_lighting_request",
            "voice_mode_write_request",
        }:
            response["action_error"] = _action_error(
                f"{direct['situation']}_blocked",
                direct["message"],
            )
        return response

    messages: List[Dict[str, str]] = []
    for turn in history or []:
        role = turn.get("role")
        content = turn.get("content")
        if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
            messages.append(
                {
                    "role": role,
                    "content": _history_content(turn, diagnosis_mode=is_diagnosis_mode),
                }
            )
    messages.append(
        {
            "role": "user",
            "content": f"[mode={mode}; audience={audience}] {message.strip()}",
        }
    )

    system_prompt = _build_system_prompt(
        extra_context=_sanitized_persona_context(
            extra_context,
            layout_controls_mapping,
            design_led_channels_mapping,
        ),
        is_diagnosis_mode=is_diagnosis_mode,
        turn_mode=mode,
        session_audience=audience,
    )

    try:
        result = client.call_ai(
            panel="blinky",
            messages=messages,
            cabinet_id=resolved_cabinet_id,
            system=system_prompt,
            max_tokens=_BLINKY_CHAT_MAX_TOKENS,
            temperature=0.7,
            tools=_BLINKY_PREVIEW_TOOLS,
        )
    except (requests.HTTPError, requests.RequestException) as exc:
        logger.warning(
            "panel=blinky provider_failure_local_fallback cabinet_id=%s error=%s",
            resolved_cabinet_id,
            type(exc).__name__,
        )
        response = {
            "reply": _provider_failure_fallback_reply(message),
            "provider": "local",
            "model": "provider-unavailable",
            "cabinet_id": resolved_cabinet_id,
            "isDiagnosisMode": bool(is_diagnosis_mode),
            "turnMode": mode,
            "sessionAudience": audience,
        }
        if _looks_like_persistent_change_request(message):
            if _mentions_comfort_fit_program(message):
                blocked_detail = (
                    "Comfort-fit previews do not need the AI provider. Say "
                    "'comfort fit the Neo Geo games' or open Cabinet "
                    "Coordination to preview the Neo Geo 4/5/6/8 preset."
                )
            else:
                blocked_detail = (
                    "Blinky's AI provider is unavailable, so no preview or "
                    "apply was attempted."
                )
            response["action_error"] = _action_error(
                "provider_unavailable",
                blocked_detail,
            )
        return response

    reply, action_request, action_error = _resolve_preview_contract(
        result,
        message=message,
        mode=mode,
        session_audience=audience,
        extra_context=extra_context,
        controls_mapping=layout_controls_mapping,
        led_channels_mapping=design_led_channels_mapping,
        launchbox_catalog=launchbox_catalog,
    )
    if not reply and action_request is None and action_error is None:
        first_stop_reason = _extract_stop_reason(result)
        logger.warning(
            "panel=blinky empty_response_retry cabinet_id=%s stop_reason=%s",
            resolved_cabinet_id,
            first_stop_reason,
        )
        result = client.call_ai(
            panel="blinky",
            messages=messages,
            cabinet_id=resolved_cabinet_id,
            system=system_prompt,
            max_tokens=_BLINKY_EMPTY_RETRY_MAX_TOKENS,
            temperature=0.7,
            tools=_BLINKY_PREVIEW_TOOLS,
        )
        reply, action_request, action_error = _resolve_preview_contract(
            result,
            message=message,
            mode=mode,
            session_audience=audience,
            extra_context=extra_context,
            controls_mapping=layout_controls_mapping,
            led_channels_mapping=design_led_channels_mapping,
            launchbox_catalog=launchbox_catalog,
        )
        if not reply and action_request is None and action_error is None:
            logger.warning(
                "panel=blinky empty_response_fallback cabinet_id=%s first_stop_reason=%s retry_stop_reason=%s",
                resolved_cabinet_id,
                first_stop_reason,
                _extract_stop_reason(result),
            )
            reply = _BLINKY_EMPTY_FALLBACK_REPLY
            action_error = _action_error(
                "empty_model_response",
                (
                    "Blinky returned no preview proposal or explanation, so no action "
                    "was attempted."
                ),
            )

    provider = result.get("provider", "unknown")
    model = result.get("model", "unknown")
    logger.info(
        "panel=blinky service_complete cabinet_id=%s provider=%s model=%s",
        resolved_cabinet_id,
        provider,
        model,
    )

    response = {
        "reply": reply,
        "provider": provider,
        "model": model,
        "cabinet_id": resolved_cabinet_id,
        "isDiagnosisMode": bool(is_diagnosis_mode),
        "turnMode": mode,
        "sessionAudience": audience,
    }
    if action_request is not None:
        response["action_request"] = action_request
    if action_error is not None:
        response["action_error"] = action_error
    return response
