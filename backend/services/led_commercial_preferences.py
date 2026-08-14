"""Guarded commercial LEDBlinky preferences and compiled effects.

This module is intentionally route-free.  It provides deterministic, testable
primitives for a later FastAPI adapter without launching LEDBlinky.exe or
touching hardware.  All paths are injectable and the coordinator's preview is
strictly read-only.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import re
import secrets
import xml.etree.ElementTree as ET
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Mapping, Optional, Sequence

from .led_transaction import LEDTransactionError, transactional_write_set
from .led_mutation_lock import LEDMutationLockError, led_mutation_scope
from .led_vendor_control_groups import (
    LEDVendorControlGroupBridge,
    LEDVendorControlGroupError,
)


class CommercialPreferenceError(RuntimeError):
    """Fail-closed error for commercial preference operations."""


EFFECT_FILES: Dict[str, str] = {
    "knight_rider": "3backsweep.lwax",
    "forward_sweep": "3forsweep.lwax",
    "slow_fade": "slowfadeupdown.lwax",
    "dissolve": "dissolveinout.lwax",
    "curtain": "curtainclose.lwax",
    "zippy": "zippy.lwax",
}

EFFECT_TARGET_ORDER: tuple[str, ...] = (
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
EFFECT_TARGETS = set(EFFECT_TARGET_ORDER)

EFFECT_LABELS: Dict[str, str] = {
    "knight_rider": "Knight Rider",
    "forward_sweep": "Forward Sweep",
    "slow_fade": "Slow Fade",
    "dissolve": "Dissolve",
    "curtain": "Curtain",
    "zippy": "Zippy",
}

UTILITY_CONTROLS: tuple[str, ...] = (
    "mouse.left",
    "mouse.right",
    "aux.1",
    "aux.2",
)
TRACKBALL_CONTROL = "trackball"

UTILITY_LABELS: Dict[str, str] = {
    "mouse.left": "Mouse Left",
    "mouse.right": "Mouse Right",
    "aux.1": "Auxiliary 1",
    "aux.2": "Auxiliary 2",
    TRACKBALL_CONTROL: "Trackball",
}

PLAYER_ROWS: Dict[int, tuple[tuple[int, ...], tuple[int, ...]]] = {
    1: ((1, 2, 3, 7), (4, 5, 6, 8)),
    2: ((1, 2, 3, 7), (4, 5, 6, 8)),
    3: ((1, 2), (3, 4)),
    4: ((1, 2), (3, 4)),
}

_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9]+(?:[._:-][A-Za-z0-9]+)*$")
_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_PLAYER_CONTROL_RE = re.compile(
    r"^p(?P<player>[1-4])\.(?:(?:button(?P<button>[1-8]))|start|coin)$"
)
_DEVICE_RE = re.compile(r"^ledwiz_(?P<index>\d+)$", re.IGNORECASE)


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _strict_object(
    value: Any,
    *,
    required: Iterable[str],
    optional: Iterable[str] = (),
    label: str,
) -> Dict[str, Any]:
    if not isinstance(value, dict):
        raise CommercialPreferenceError(f"{label} must be an object")
    required_keys = set(required)
    allowed = required_keys | set(optional)
    actual = set(value)
    missing = sorted(required_keys - actual)
    extra = sorted(actual - allowed)
    if missing or extra:
        details = []
        if missing:
            details.append("missing " + ", ".join(missing))
        if extra:
            details.append("unexpected " + ", ".join(extra))
        raise CommercialPreferenceError(f"{label} has invalid fields: {'; '.join(details)}")
    return value


def _safe_identifier(value: Any, *, label: str, max_length: int = 128) -> str:
    if not isinstance(value, str):
        raise CommercialPreferenceError(f"{label} must be a string")
    normalized = value.strip()
    if (
        not normalized
        or len(normalized) > max_length
        or _IDENTIFIER_RE.fullmatch(normalized) is None
        or normalized in {"__proto__", "constructor", "prototype"}
    ):
        raise CommercialPreferenceError(f"{label} is not a safe identifier")
    return normalized


def _safe_text(value: Any, *, label: str, max_length: int = 240) -> str:
    if not isinstance(value, str):
        raise CommercialPreferenceError(f"{label} must be a string")
    normalized = value.strip()
    if (
        not normalized
        or len(normalized) > max_length
        or any(ord(char) < 32 or ord(char) == 127 for char in normalized)
    ):
        raise CommercialPreferenceError(f"{label} is invalid")
    return normalized


def _validated_compiled_animation(
    value: Any,
    *,
    label: str,
) -> Optional[Dict[str, Any]]:
    if value is None:
        return None
    animation = _strict_object(
        value,
        required={
            "filename",
            "sha256",
            "frame_count",
            "duration_ms",
            "source_digests",
        },
        label=label,
    )
    digest = animation.get("sha256")
    filename = animation.get("filename")
    frame_count = animation.get("frame_count")
    duration_ms = animation.get("duration_ms")
    source_digests = animation.get("source_digests")
    if (
        not isinstance(digest, str)
        or re.fullmatch(r"[0-9a-f]{64}", digest) is None
        or filename != f"aa_{digest[:24]}.lwax"
        or not isinstance(frame_count, int)
        or isinstance(frame_count, bool)
        or frame_count < 1
        or frame_count > 4096
        or not isinstance(duration_ms, int)
        or isinstance(duration_ms, bool)
        or duration_ms < 1
        or duration_ms > 120_000
        or not isinstance(source_digests, dict)
        or not source_digests
        or set(source_digests) - set(EFFECT_FILES)
        or any(
            not isinstance(source_digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", source_digest) is None
            for source_digest in source_digests.values()
        )
    ):
        raise CommercialPreferenceError(f"{label} is invalid")
    return deepcopy(animation)


def _player_control_ids(player: int) -> list[str]:
    rows = PLAYER_ROWS[player]
    return [
        *(f"p{player}.button{button}" for row in rows for button in row),
        f"p{player}.start",
        f"p{player}.coin",
    ]


def canonical_design_control_ids(
    player_count: int,
    *,
    utility_controls: Sequence[str] = UTILITY_CONTROLS,
) -> list[str]:
    if player_count not in (2, 4):
        raise CommercialPreferenceError("player_count must be 2 or 4")
    return [
        *(control for player in range(1, player_count + 1) for control in _player_control_ids(player)),
        *utility_controls,
    ]


def canonical_effect_target(
    target_id: str,
    player_count: int,
    *,
    utility_controls: Sequence[str] = UTILITY_CONTROLS,
) -> list[str]:
    players = list(range(1, player_count + 1))
    rows = {player: PLAYER_ROWS[player] for player in players}
    targets: Dict[str, list[str]] = {
        "whole_design": canonical_design_control_ids(
            player_count,
            utility_controls=utility_controls,
        ),
        "top_row": [
            f"p{player}.button{button}"
            for player in players
            for button in rows[player][0]
        ],
        "bottom_row": [
            f"p{player}.button{button}"
            for player in players
            for button in rows[player][1]
        ],
        "left_utilities": list(utility_controls),
        "start_coin": [
            control
            for player in players
            for control in (f"p{player}.start", f"p{player}.coin")
        ],
    }
    for player in range(1, 5):
        targets[f"player_{player}"] = (
            _player_control_ids(player) if player <= player_count else []
        )
    if target_id not in targets:
        raise CommercialPreferenceError(f"Unsupported effect target: {target_id}")
    return targets[target_id]


@dataclass(frozen=True)
class EffectSource:
    effect_id: str
    filename: str
    path: Path
    sha256: str
    size: int

    def public(self) -> Dict[str, Any]:
        return {
            "effect_id": self.effect_id,
            "filename": self.filename,
            "sha256": self.sha256,
            "size": self.size,
        }


class InstalledEffectCatalog:
    """A fixed semantic allowlist over installed, valid LWAX templates."""

    MAX_SOURCE_BYTES = 4 * 1024 * 1024

    def __init__(
        self,
        vendor_root: Path,
        *,
        allowlist: Optional[Mapping[str, str]] = None,
    ) -> None:
        self.vendor_root = Path(vendor_root).resolve()
        self.lwa_root = (self.vendor_root / "lwa").resolve()
        raw_allowlist = dict(allowlist or EFFECT_FILES)
        if set(raw_allowlist) - set(EFFECT_FILES):
            raise CommercialPreferenceError("Effect catalog contains an unsupported effect id")
        for effect_id, filename in raw_allowlist.items():
            if EFFECT_FILES.get(effect_id) != filename:
                raise CommercialPreferenceError(
                    f"Effect {effect_id} must use the reviewed template {EFFECT_FILES.get(effect_id)}"
                )
            if Path(filename).name != filename or not filename.lower().endswith(".lwax"):
                raise CommercialPreferenceError(f"Unsafe LWAX filename for {effect_id}")
        self.allowlist = raw_allowlist

    def source(self, effect_id: str) -> EffectSource:
        filename = self.allowlist.get(effect_id)
        if filename is None:
            raise CommercialPreferenceError(f"Unsupported effect id: {effect_id}")
        path = (self.lwa_root / filename).resolve()
        try:
            path.relative_to(self.lwa_root)
        except ValueError as exc:
            raise CommercialPreferenceError("LWAX source escaped the vendor lwa directory") from exc
        if not path.is_file():
            raise CommercialPreferenceError(
                f"Reviewed LEDBlinky effect template is missing: {filename}"
            )
        payload = path.read_bytes()
        if not payload or len(payload) > self.MAX_SOURCE_BYTES:
            raise CommercialPreferenceError(f"Invalid LWAX source size for {filename}")
        try:
            root = ET.fromstring(payload)
        except ET.ParseError as exc:
            raise CommercialPreferenceError(f"Malformed LWAX source: {filename}") from exc
        if root.tag != "LEDAnimation" or not root.findall("Frame"):
            raise CommercialPreferenceError(f"Unsupported LWAX document: {filename}")
        return EffectSource(
            effect_id=effect_id,
            filename=filename,
            path=path,
            sha256=_sha256(payload),
            size=len(payload),
        )

    def snapshot(self) -> Dict[str, Dict[str, Any]]:
        return {
            effect_id: self.source(effect_id).public()
            for effect_id in sorted(self.allowlist)
        }


class EffectAssignmentValidator:
    """Strictly validate and ground a complete cabinet-controls-v3 draft."""

    CONTROL_FIELDS = {
        "control_id",
        "player",
        "kind",
        "physical_button",
        "legend_label",
        "color",
    }
    ASSIGNMENT_FIELDS = {
        "assignment_id",
        "effect_id",
        "target_id",
        "control_ids",
    }

    def __init__(self, catalog: InstalledEffectCatalog) -> None:
        self.catalog = catalog

    @staticmethod
    def _mappings(document: Any, *, label: str) -> Dict[str, Any]:
        if not isinstance(document, dict) or document.get("status_error"):
            raise CommercialPreferenceError(f"{label} is unavailable or corrupt")
        candidate = document.get("mappings")
        if not isinstance(candidate, dict):
            raise CommercialPreferenceError(f"{label} has no mappings object")
        return candidate

    @staticmethod
    def _channels(document: Any) -> Dict[str, Any]:
        if not isinstance(document, dict) or document.get("status_error"):
            raise CommercialPreferenceError("LED channel map is unavailable or corrupt")
        candidate = document.get("channels")
        if not isinstance(candidate, dict):
            raise CommercialPreferenceError("LED channel map has no channels object")
        return candidate

    @classmethod
    def _available_utility_controls(cls, channels: Mapping[str, Any]) -> list[str]:
        binding_ids = [
            f"{TRACKBALL_CONTROL}.{component}"
            for component in ("red", "green", "blue")
        ]
        try:
            trackball_endpoints = set()
            for binding_id in binding_ids:
                endpoint = cls._endpoint(channels.get(binding_id), label=binding_id)
                trackball_endpoints.add(
                    (endpoint["device_id"], endpoint["channel"])
                )
        except CommercialPreferenceError:
            trackball_endpoints = set()
        if len(trackball_endpoints) == 3:
            for binding_id, raw_binding in channels.items():
                if binding_id in binding_ids:
                    continue
                try:
                    endpoint = cls._endpoint(raw_binding, label=str(binding_id))
                except CommercialPreferenceError:
                    continue
                if (endpoint["device_id"], endpoint["channel"]) in trackball_endpoints:
                    trackball_endpoints = set()
                    break
        return [
            *UTILITY_CONTROLS,
            *([TRACKBALL_CONTROL] if len(trackball_endpoints) == 3 else []),
        ]

    @staticmethod
    def _endpoint(raw: Any, *, label: str) -> Dict[str, int]:
        """Ground one wizard-map binding to a physical LED-Wiz board and port.

        The wizard's led_channels.json is the single wiring truth for this
        cabinet, and "ledwiz_N" in it is a zero-based enumeration of one-based
        physical boards. Every other consumer already translates N -> N + 1
        (BlinkyProcessManager.normalize_controller_id for paints and all-off,
        the InputMap translator for LEDBlinky itself). This grounding used the
        raw index instead, so every compiled animation frame landed one board
        low: board 1's pattern went to a nonexistent board 0, board 2 wore
        board 1's colors, and board 3 was never written at all.
        """
        if not isinstance(raw, dict):
            raise CommercialPreferenceError(f"Missing RGB channel binding: {label}")
        device = raw.get("device_id")
        if isinstance(device, bool):
            raise CommercialPreferenceError(f"Invalid LED-Wiz device for {label}")
        if isinstance(device, int):
            device_id = device
        elif isinstance(device, str):
            match = _DEVICE_RE.fullmatch(device.strip())
            if match:
                device_id = int(match.group("index")) + 1
            elif device.strip().isdigit():
                device_id = int(device.strip())
            else:
                raise CommercialPreferenceError(f"Invalid LED-Wiz device for {label}")
        else:
            raise CommercialPreferenceError(f"Invalid LED-Wiz device for {label}")
        channel = raw.get("channel")
        if (
            device_id < 1
            or device_id > 32
            or not isinstance(channel, int)
            or isinstance(channel, bool)
            or channel < 1
            or channel > 32
        ):
            raise CommercialPreferenceError(f"Invalid LED-Wiz endpoint for {label}")
        return {"device_id": device_id, "channel": channel}

    def validate(
        self,
        draft: Any,
        *,
        controls_mapping: Any,
        channel_mapping: Any,
    ) -> Dict[str, Any]:
        draft = _strict_object(
            draft,
            required={
                "draft_id",
                "layout_id",
                "player_count",
                "players",
                "controls",
                "effect_assignments",
            },
            label="design draft",
        )
        draft_id = _safe_identifier(draft["draft_id"], label="draft_id")
        if draft["layout_id"] != "cabinet_controls_v3":
            raise CommercialPreferenceError("Commercial effects require cabinet_controls_v3")
        player_count = draft["player_count"]
        if (
            not isinstance(player_count, int)
            or isinstance(player_count, bool)
            or player_count not in (2, 4)
        ):
            raise CommercialPreferenceError("player_count must be 2 or 4")
        players = list(range(1, player_count + 1))
        raw_players = draft["players"]
        if (
            not isinstance(raw_players, list)
            or len(raw_players) != len(players)
            or any(
                not isinstance(player, int) or isinstance(player, bool)
                for player in raw_players
            )
            or raw_players != players
        ):
            raise CommercialPreferenceError("players must be ordered and contiguous")

        cabinet_mappings = self._mappings(
            controls_mapping,
            label="cabinet controls legend",
        )
        led_channels = self._channels(channel_mapping)
        available_utilities = self._available_utility_controls(led_channels)
        legacy_ids = canonical_design_control_ids(player_count)
        available_ids = canonical_design_control_ids(
            player_count,
            utility_controls=available_utilities,
        )
        raw_controls = draft["controls"]
        if not isinstance(raw_controls, list):
            raise CommercialPreferenceError(
                "controls must contain the complete visible cabinet layout"
            )
        if len(raw_controls) == len(legacy_ids):
            expected_ids = legacy_ids
        elif len(raw_controls) == len(available_ids):
            expected_ids = available_ids
        else:
            raise CommercialPreferenceError(
                "controls must contain the complete visible cabinet layout"
            )
        expected_utilities = [
            control_id
            for control_id in expected_ids
            if control_id in UTILITY_LABELS
        ]
        controls_by_id: Dict[str, Dict[str, Any]] = {}
        for index, raw_control in enumerate(raw_controls):
            control = _strict_object(
                raw_control,
                required=self.CONTROL_FIELDS,
                label=f"controls[{index}]",
            )
            control_id = control.get("control_id")
            if not isinstance(control_id, str):
                raise CommercialPreferenceError(f"controls[{index}].control_id must be a string")
            control_id = control_id.strip().lower()
            if control_id in controls_by_id:
                raise CommercialPreferenceError(f"Duplicate design control: {control_id}")
            color = control.get("color")
            if not isinstance(color, str) or _HEX_RE.fullmatch(color.strip()) is None:
                raise CommercialPreferenceError(f"Invalid color for {control_id}")

            if control_id in expected_utilities:
                if (
                    control.get("kind") != "utility"
                    or control.get("player") is not None
                    or control.get("physical_button") is not None
                ):
                    raise CommercialPreferenceError(
                        f"{control_id} must be a top-panel utility control"
                    )
                legend_label = UTILITY_LABELS[control_id]
            else:
                match = _PLAYER_CONTROL_RE.fullmatch(control_id)
                if match is None or control.get("kind") != "button":
                    raise CommercialPreferenceError(
                        f"Unsupported cabinet control: {control_id}"
                    )
                player = int(match.group("player"))
                button = (
                    int(match.group("button"))
                    if match.group("button") is not None
                    else None
                )
                raw_player = control.get("player")
                raw_button = control.get("physical_button")
                if (
                    player not in players
                    or not isinstance(raw_player, int)
                    or isinstance(raw_player, bool)
                    or raw_player != player
                    or (
                        button is not None
                        and (
                            not isinstance(raw_button, int)
                            or isinstance(raw_button, bool)
                        )
                    )
                    or raw_button != button
                    or (player > 2 and button is not None and button > 4)
                ):
                    raise CommercialPreferenceError(
                        f"Control identity does not match cabinet geometry: {control_id}"
                    )
                legend = cabinet_mappings.get(control_id)
                if (
                    not isinstance(legend, dict)
                    or legend.get("type") != "button"
                    or not isinstance(legend.get("label"), str)
                    or not legend["label"].strip()
                ):
                    raise CommercialPreferenceError(
                        f"Cabinet legend does not ground {control_id}"
                    )
                legend_label = legend["label"].strip()

            controls_by_id[control_id] = {
                "control_id": control_id,
                "player": control.get("player"),
                "kind": control.get("kind"),
                "physical_button": control.get("physical_button"),
                "legend_label": legend_label,
                "color": color.strip().upper(),
            }

        if list(controls_by_id) != expected_ids:
            raise CommercialPreferenceError(
                "controls must use canonical cabinet order with no omissions"
            )

        grounded_channels: Dict[str, Dict[str, Dict[str, int]]] = {}
        endpoint_owners: Dict[tuple[int, int], str] = {}
        for control_id in expected_ids:
            grounded_channels[control_id] = {}
            for component in ("red", "green", "blue"):
                binding_id = f"{control_id}.{component}"
                endpoint = self._endpoint(led_channels.get(binding_id), label=binding_id)
                endpoint_key = (endpoint["device_id"], endpoint["channel"])
                previous = endpoint_owners.get(endpoint_key)
                if previous is not None:
                    raise CommercialPreferenceError(
                        f"RGB channel {binding_id} aliases {previous}"
                    )
                endpoint_owners[endpoint_key] = binding_id
                grounded_channels[control_id][component] = endpoint

        raw_assignments = draft["effect_assignments"]
        if not isinstance(raw_assignments, list) or len(raw_assignments) > 16:
            raise CommercialPreferenceError(
                "effect_assignments must be an array with at most 16 entries"
            )
        assignments: list[Dict[str, Any]] = []
        assignment_ids: set[str] = set()
        assigned_controls: set[str] = set()
        sources: Dict[str, Dict[str, Any]] = {}
        for index, raw_assignment in enumerate(raw_assignments):
            assignment = _strict_object(
                raw_assignment,
                required=self.ASSIGNMENT_FIELDS,
                label=f"effect_assignments[{index}]",
            )
            assignment_id = _safe_identifier(
                assignment["assignment_id"],
                label=f"effect_assignments[{index}].assignment_id",
            )
            if assignment_id in assignment_ids:
                raise CommercialPreferenceError(
                    f"Duplicate effect assignment id: {assignment_id}"
                )
            assignment_ids.add(assignment_id)
            effect_id = assignment.get("effect_id")
            if not isinstance(effect_id, str) or effect_id not in EFFECT_FILES:
                raise CommercialPreferenceError(f"Unsupported effect id: {effect_id}")
            source = self.catalog.source(effect_id)
            sources[effect_id] = source.public()
            target_id = assignment.get("target_id")
            if not isinstance(target_id, str) or target_id not in EFFECT_TARGETS:
                raise CommercialPreferenceError(f"Unsupported effect target: {target_id}")
            control_ids = assignment.get("control_ids")
            if (
                not isinstance(control_ids, list)
                or not control_ids
                or len(control_ids) > len(expected_ids)
                or any(not isinstance(value, str) for value in control_ids)
            ):
                raise CommercialPreferenceError(
                    f"Effect assignment {assignment_id} must select controls"
                )
            normalized_ids = [value.strip().lower() for value in control_ids]
            if len(normalized_ids) != len(set(normalized_ids)):
                raise CommercialPreferenceError(
                    f"Effect assignment {assignment_id} repeats controls"
                )
            canonical_target = canonical_effect_target(
                target_id,
                player_count,
                utility_controls=expected_utilities,
            )
            selected = set(normalized_ids)
            if any(control_id not in canonical_target for control_id in normalized_ids):
                raise CommercialPreferenceError(
                    f"Effect assignment {assignment_id} contains controls outside {target_id}"
                )
            canonical_subset = [
                control_id for control_id in canonical_target if control_id in selected
            ]
            if normalized_ids != canonical_subset:
                raise CommercialPreferenceError(
                    f"Effect assignment {assignment_id} is not in canonical target order"
                )
            overlap = sorted(assigned_controls.intersection(normalized_ids))
            if overlap:
                raise CommercialPreferenceError(
                    "Effect assignments overlap controls: " + ", ".join(overlap)
                )
            assigned_controls.update(normalized_ids)
            assignments.append(
                {
                    "assignment_id": assignment_id,
                    "effect_id": effect_id,
                    "target_id": target_id,
                    "control_ids": normalized_ids,
                }
            )

        return {
            "draft": {
                "draft_id": draft_id,
                "layout_id": "cabinet_controls_v3",
                "player_count": player_count,
                "players": players,
                "controls": [controls_by_id[value] for value in expected_ids],
                "effect_assignments": assignments,
            },
            "grounded_channels": grounded_channels,
            "effect_sources": {key: sources[key] for key in sorted(sources)},
        }


@dataclass(frozen=True)
class _TemplateFrame:
    duration_ms: int
    intensities: tuple[int, ...]
    states: tuple[int, ...]


class GroundedLwaxCompiler:
    """Compile reviewed templates onto grounded LED-Wiz endpoints."""

    MAX_FRAMES = 4096
    MAX_PERIOD_MS = 120_000
    MAX_FRAME_DURATION_MS = 5_000
    COMPOSITION_TARGET_MS = 10_000
    COMPOSITION_FRAME_MS = 20

    def __init__(self, catalog: InstalledEffectCatalog) -> None:
        self.catalog = catalog

    @staticmethod
    def _vector(value: Optional[str], *, kind: str) -> tuple[int, ...]:
        if not isinstance(value, str):
            raise CommercialPreferenceError(f"LWAX {kind} vector is missing")
        try:
            values = tuple(int(item.strip()) for item in value.split(","))
        except ValueError as exc:
            raise CommercialPreferenceError(f"LWAX {kind} vector is malformed") from exc
        if len(values) != 32:
            raise CommercialPreferenceError(
                f"LWAX {kind} vector must address exactly 32 LED-Wiz ports"
            )
        ceiling = 48 if kind == "Intensity" else 1
        if any(item < 0 or item > ceiling for item in values):
            raise CommercialPreferenceError(f"LWAX {kind} vector is out of range")
        return values

    def _timeline(self, source: EffectSource) -> list[_TemplateFrame]:
        try:
            root = ET.fromstring(source.path.read_bytes())
        except (OSError, ET.ParseError) as exc:
            raise CommercialPreferenceError(
                f"Unable to parse reviewed LWAX source {source.filename}"
            ) from exc
        intensities = [48] * 32
        states = [0] * 32
        timeline: list[_TemplateFrame] = []
        total = 0
        saw_ledwiz_state = False
        for raw_frame in root.findall("Frame"):
            try:
                duration = int(raw_frame.attrib["Duration"])
            except (KeyError, TypeError, ValueError) as exc:
                raise CommercialPreferenceError(
                    f"LWAX frame duration is invalid in {source.filename}"
                ) from exc
            if duration < 1 or duration > 5000:
                raise CommercialPreferenceError(
                    f"LWAX frame duration is unsafe in {source.filename}"
                )
            for node in list(raw_frame):
                if (
                    node.tag not in {"Intensity", "State"}
                    or node.attrib.get("Device") != "LEDWiz"
                    or node.attrib.get("Id") != "0"
                ):
                    continue
                vector = list(self._vector(node.attrib.get("Value"), kind=node.tag))
                if node.tag == "Intensity":
                    intensities = vector
                else:
                    states = vector
                    saw_ledwiz_state = True
            timeline.append(
                _TemplateFrame(
                    duration_ms=duration,
                    intensities=tuple(intensities),
                    states=tuple(states),
                )
            )
            total += duration
            if len(timeline) > self.MAX_FRAMES or total > self.MAX_PERIOD_MS:
                raise CommercialPreferenceError(
                    f"LWAX source is too large to compile safely: {source.filename}"
                )
        if not timeline or not saw_ledwiz_state:
            raise CommercialPreferenceError(
                f"LWAX source has no usable LED-Wiz timeline: {source.filename}"
            )
        return timeline

    @staticmethod
    def _frame_at(
        timeline: Sequence[_TemplateFrame],
        elapsed_ms: int,
    ) -> _TemplateFrame:
        period = sum(frame.duration_ms for frame in timeline)
        cursor = elapsed_ms % period
        for frame in timeline:
            if cursor < frame.duration_ms:
                return frame
            cursor -= frame.duration_ms
        return timeline[-1]

    @staticmethod
    def _source_index(index: int, total: int) -> int:
        if total <= 1:
            return 0
        return round(index * 31 / (total - 1))

    def _composition_boundaries(
        self,
        timelines: Mapping[str, Sequence[_TemplateFrame]],
        periods: Mapping[str, int],
        master_period: int,
        cycle_counts: Mapping[str, int],
    ) -> list[int]:
        boundaries = {0, master_period}
        for effect_id, timeline in timelines.items():
            native_span = periods[effect_id] * cycle_counts[effect_id]
            native_cursor = 0
            for _ in range(cycle_counts[effect_id]):
                for frame in timeline:
                    native_cursor += frame.duration_ms
                    if native_cursor >= native_span:
                        continue
                    # Map complete source cycles onto one bounded shared loop.
                    # Integer rounding keeps compilation byte-for-byte stable.
                    mapped = (
                        native_cursor * master_period + native_span // 2
                    ) // native_span
                    if 0 < mapped < master_period:
                        boundaries.add(mapped)
        boundaries.update(
            range(
                self.MAX_FRAME_DURATION_MS,
                master_period,
                self.MAX_FRAME_DURATION_MS,
            )
        )
        return sorted(boundaries)

    def _composition_schedule(
        self,
        timelines: Mapping[str, Sequence[_TemplateFrame]],
        periods: Mapping[str, int],
    ) -> tuple[int, Dict[str, int], list[int]]:
        exact_period = 1
        exact_is_safe = True
        for period in periods.values():
            exact_period = math.lcm(exact_period, period)
            if exact_period > self.MAX_PERIOD_MS:
                exact_is_safe = False
                break

        if exact_is_safe:
            exact_cycles = {
                effect_id: exact_period // period
                for effect_id, period in periods.items()
            }
            exact_boundaries = self._composition_boundaries(
                timelines,
                periods,
                exact_period,
                exact_cycles,
            )
            if len(exact_boundaries) - 1 <= self.MAX_FRAMES:
                return exact_period, exact_cycles, exact_boundaries

        # Some reviewed effects have mutually prime-ish periods (for example,
        # 1400 ms and 1980 ms). Their exact LCM is needlessly long. Complete a
        # nearby whole number of each source's cycles in a bounded common
        # window instead; this composes vendor-authored frames without creating
        # a separate animation language or truncating either effect.
        master_period = max(self.COMPOSITION_TARGET_MS, max(periods.values()))
        master_period = min(master_period, self.MAX_PERIOD_MS)
        cycle_counts = {
            effect_id: max(1, (master_period + period // 2) // period)
            for effect_id, period in periods.items()
        }
        frame_count = min(
            self.MAX_FRAMES,
            max(1, math.ceil(master_period / self.COMPOSITION_FRAME_MS)),
        )
        boundaries = [
            (index * master_period) // frame_count
            for index in range(frame_count + 1)
        ]
        return master_period, cycle_counts, boundaries

    def compile(
        self,
        normalized_draft: Mapping[str, Any],
        grounded_channels: Mapping[str, Any],
        *,
        physical_try_duration_ms: Optional[int] = None,
    ) -> Dict[str, Any]:
        assignments = normalized_draft.get("effect_assignments")
        if not isinstance(assignments, list):
            raise CommercialPreferenceError("Effect assignments must be an array")
        if physical_try_duration_ms not in {None, 15_000}:
            raise CommercialPreferenceError(
                "Physical Try compilation must be exactly 15000 ms"
            )
        if not assignments and physical_try_duration_ms != 15_000:
            raise CommercialPreferenceError("At least one effect assignment is required")

        timelines: Dict[str, list[_TemplateFrame]] = {}
        sources: Dict[str, EffectSource] = {}
        periods: Dict[str, int] = {}
        for assignment in assignments:
            effect_id = assignment["effect_id"]
            if effect_id in timelines:
                continue
            source = self.catalog.source(effect_id)
            timeline = self._timeline(source)
            sources[effect_id] = source
            timelines[effect_id] = timeline
            periods[effect_id] = sum(frame.duration_ms for frame in timeline)

        if assignments and physical_try_duration_ms is None:
            master_period, cycle_counts, ordered_boundaries = (
                self._composition_schedule(timelines, periods)
            )
        elif assignments:
            master_period = physical_try_duration_ms
            cycle_counts = {
                effect_id: max(
                    1,
                    (master_period + period // 2) // period,
                )
                for effect_id, period in periods.items()
            }
            ordered_boundaries = self._composition_boundaries(
                timelines,
                periods,
                master_period,
                cycle_counts,
            )
            if len(ordered_boundaries) - 1 > self.MAX_FRAMES:
                frame_count = min(
                    self.MAX_FRAMES,
                    max(
                        1,
                        math.ceil(
                            master_period / self.COMPOSITION_FRAME_MS
                        ),
                    ),
                )
                ordered_boundaries = [
                    (index * master_period) // frame_count
                    for index in range(frame_count + 1)
                ]
        else:
            # ponytail: one complete static frame is the fixed physical-Try
            # ceiling; a timeline is only warranted when effects exist.
            master_period = 15_000
            cycle_counts = {}
            ordered_boundaries = [0, master_period]

        controls = {
            control["control_id"]: control
            for control in normalized_draft.get("controls") or []
        }
        used_controllers = sorted(
            {
                endpoint["device_id"]
                for control_id in controls
                for endpoint in grounded_channels[control_id].values()
            }
        )
        if not used_controllers:
            raise CommercialPreferenceError("Effect assignments resolve to no LED-Wiz outputs")

        lines = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            "<!-- Arcade Assistant deterministic managed LWAX v1 -->",
            "<LEDAnimation>",
        ]
        for frame_number, start in enumerate(ordered_boundaries[:-1], start=1):
            duration = ordered_boundaries[frame_number] - start
            intensities = {
                device_id: [0] * 32 for device_id in used_controllers
            }
            states = {device_id: [0] * 32 for device_id in used_controllers}

            # Start every frame from the complete painted design. Effects are
            # overlays; they must never clear unrelated controls merely
            # because they share an LED-Wiz controller.
            for control_id, control in controls.items():
                color = control["color"]
                rgb255 = {
                    "red": int(color[1:3], 16),
                    "green": int(color[3:5], 16),
                    "blue": int(color[5:7], 16),
                }
                for component, endpoint in grounded_channels[control_id].items():
                    device_id = endpoint["device_id"]
                    port_index = endpoint["channel"] - 1
                    intensities[device_id][port_index] = round(
                        (rgb255[component] / 255) * 48
                    )
                    states[device_id][port_index] = 1

            for assignment in assignments:
                effect_id = assignment["effect_id"]
                timeline = timelines[effect_id]
                native_span = periods[effect_id] * cycle_counts[effect_id]
                native_elapsed = (start * native_span) // master_period
                source_frame = self._frame_at(timeline, native_elapsed)
                selected = assignment["control_ids"]
                for index, control_id in enumerate(selected):
                    source_index = self._source_index(index, len(selected))
                    source_intensity = source_frame.intensities[source_index]
                    source_state = source_frame.states[source_index]
                    color = controls[control_id]["color"]
                    rgb255 = {
                        "red": int(color[1:3], 16),
                        "green": int(color[3:5], 16),
                        "blue": int(color[5:7], 16),
                    }
                    for component, endpoint in grounded_channels[control_id].items():
                        device_id = endpoint["device_id"]
                        port_index = endpoint["channel"] - 1
                        scaled = round(
                            (rgb255[component] / 255)
                            * 48
                            * (source_intensity / 48)
                        )
                        intensities[device_id][port_index] = max(0, min(48, scaled))
                        states[device_id][port_index] = 1 if source_state else 0
            lines.append(f'  <Frame Number="{frame_number}" Duration="{duration}">')
            for device_id in used_controllers:
                intensity_value = ",".join(str(value) for value in intensities[device_id])
                state_value = ",".join(str(value) for value in states[device_id])
                lines.append(
                    f'    <Intensity Device="LEDWiz" Id="{device_id}" '
                    f'Value="{intensity_value}"/>'
                )
                lines.append(
                    f'    <State Device="LEDWiz" Id="{device_id}" '
                    f'Value="{state_value}" GlobalPulse="2"/>'
                )
            lines.append("  </Frame>")
        lines.append("</LEDAnimation>")
        payload = ("\n".join(lines) + "\n").encode("utf-8")
        digest = _sha256(payload)
        return {
            "filename": f"aa_{digest[:24]}.lwax",
            "payload": payload,
            "sha256": digest,
            "frame_count": len(ordered_boundaries) - 1,
            "duration_ms": master_period,
            "source_digests": {
                effect_id: source.sha256
                for effect_id, source in sorted(sources.items())
            },
        }


def _json_document(value: Any) -> bytes:
    return (
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
    ).encode("utf-8")


class CommercialPreferenceRegistry:
    """Validated commercial preference registry with deterministic precedence."""

    SCHEMA_VERSION = 1
    FIELDS = {
        "schema_version",
        "revision",
        "preferences",
        "vendor_publications",
        "managed_run_commands",
        "runtime_auth_digest",
    }

    @classmethod
    def empty(cls) -> Dict[str, Any]:
        return {
            "schema_version": cls.SCHEMA_VERSION,
            "revision": 0,
            "preferences": {},
            "vendor_publications": {
                "version": 2,
                "published_groups": {},
            },
            "managed_run_commands": {
                "base_values": {},
                "applied_values": {},
            },
            "runtime_auth_digest": None,
        }

    @classmethod
    def parse(cls, payload: Optional[bytes]) -> Dict[str, Any]:
        if payload is None:
            return cls.empty()
        try:
            value = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CommercialPreferenceError(
                "Commercial preference registry is corrupt"
            ) from exc
        _strict_object(value, required=cls.FIELDS, label="commercial preference registry")
        if value.get("schema_version") != cls.SCHEMA_VERSION:
            raise CommercialPreferenceError(
                "Unsupported commercial preference registry version"
            )
        if (
            not isinstance(value.get("revision"), int)
            or isinstance(value.get("revision"), bool)
            or value["revision"] < 0
        ):
            raise CommercialPreferenceError("Commercial registry revision is invalid")
        for field in (
            "preferences",
            "vendor_publications",
            "managed_run_commands",
        ):
            if not isinstance(value.get(field), dict):
                raise CommercialPreferenceError(
                    f"Commercial registry field {field} must be an object"
                )
        publications = value["vendor_publications"]
        if (
            publications.get("version") != 2
            or not isinstance(publications.get("published_groups"), dict)
        ):
            raise CommercialPreferenceError(
                "Commercial vendor publication registry is invalid"
            )
        ownership = value["managed_run_commands"]
        if (
            set(ownership) != {"base_values", "applied_values"}
            or not isinstance(ownership["base_values"], dict)
            or not isinstance(ownership["applied_values"], dict)
        ):
            raise CommercialPreferenceError(
                "Managed RunCommands ownership registry is invalid"
            )
        runtime_digest = value.get("runtime_auth_digest")
        if runtime_digest is not None and (
            not isinstance(runtime_digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", runtime_digest) is None
        ):
            raise CommercialPreferenceError(
                "Commercial runtime authentication digest is invalid"
            )
        for key, record in value["preferences"].items():
            if not isinstance(key, str) or not isinstance(record, dict):
                raise CommercialPreferenceError(
                    "Commercial preference registry record is invalid"
                )
            scope = record.get("scope")
            if (
                not isinstance(scope, dict)
                or key != cls.scope_key(scope)
                or not isinstance(record.get("publication_targets"), list)
                or len(record["publication_targets"]) > 2000
            ):
                raise CommercialPreferenceError(
                    f"Commercial preference registry record {key} is invalid"
                )
            _validated_compiled_animation(
                record.get("compiled_animation"),
                label=f"commercial preference {key} animation",
            )
        return value

    @staticmethod
    def scope_key(scope: Mapping[str, Any]) -> str:
        kind = scope.get("kind")
        scope_id = scope.get("id")
        if (
            not isinstance(kind, str)
            or kind not in {"global", "family", "platform", "game"}
        ):
            raise CommercialPreferenceError(f"Unsupported preference scope: {kind}")
        if not isinstance(scope_id, str) or not scope_id.strip():
            raise CommercialPreferenceError("Preference scope id is required")
        normalized_id = scope_id.strip().casefold()
        if kind == "global":
            normalized_id = "global"
        registry_kind = "family" if kind == "platform" else kind
        return f"{registry_kind}:{normalized_id}"

    @classmethod
    def put(
        cls,
        registry: Mapping[str, Any],
        record: Mapping[str, Any],
    ) -> Dict[str, Any]:
        next_registry = deepcopy(dict(registry))
        key = cls.scope_key(record["scope"])
        next_registry["preferences"][key] = deepcopy(dict(record))
        next_registry["revision"] = int(next_registry["revision"]) + 1
        return next_registry

    @classmethod
    def resolve(
        cls,
        registry: Mapping[str, Any],
        *,
        game: Optional[str] = None,
        family: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        preferences = registry.get("preferences")
        if not isinstance(preferences, dict):
            raise CommercialPreferenceError("Commercial preference registry is invalid")
        candidates: list[str] = []
        if isinstance(game, str) and game.strip():
            candidates.append(f"game:{game.strip().casefold()}")
        if isinstance(family, str) and family.strip():
            candidates.append(f"family:{family.strip().casefold()}")
        candidates.append("global:global")
        for key in candidates:
            record = preferences.get(key)
            if isinstance(record, dict):
                return deepcopy(record)
        return None

    @staticmethod
    def active_preference_id(registry: Mapping[str, Any]) -> Optional[str]:
        preferences = registry.get("preferences")
        if not isinstance(preferences, dict) or not preferences:
            return None
        candidates = [
            record
            for record in preferences.values()
            if isinstance(record, dict)
            and isinstance(record.get("preference_id"), str)
        ]
        if not candidates:
            return None
        active = max(
            candidates,
            key=lambda record: (
                str(record.get("confirmed_at") or ""),
                str(record.get("preference_id") or ""),
            ),
        )
        return active["preference_id"]

    @staticmethod
    def resolve_runtime(
        registry: Mapping[str, Any],
        *,
        game: str,
        system: str,
    ) -> Optional[Dict[str, Any]]:
        """Resolve by commercial ROM/lane targets, never by chat scope ids."""

        preferences = registry.get("preferences")
        if not isinstance(preferences, dict):
            raise CommercialPreferenceError("Commercial preference registry is invalid")
        rom = game.strip().casefold()
        lane = "MAME" if system.strip().casefold() == "mame" else "OTHER"
        matches: list[tuple[int, str, str, Dict[str, Any]]] = []
        for record in preferences.values():
            if not isinstance(record, dict):
                continue
            scope = record.get("scope")
            targets = record.get("publication_targets")
            if not isinstance(scope, dict) or not isinstance(targets, list):
                continue
            kind = scope.get("kind")
            rank = {
                "global": 1,
                "family": 2,
                "platform": 2,
                "game": 3,
            }.get(kind)
            if rank is None:
                continue
            matched = False
            for target in targets:
                if not isinstance(target, dict) or target.get("lane") != lane:
                    continue
                target_rom = str(target.get("rom") or "").strip().casefold()
                if (kind == "global" and target_rom == "default") or target_rom == rom:
                    matched = True
                    break
            if matched:
                matches.append(
                    (
                        rank,
                        str(record.get("confirmed_at") or ""),
                        str(record.get("preference_id") or ""),
                        record,
                    )
                )
        if not matches:
            return None
        return deepcopy(max(matches, key=lambda item: item[:3])[3])


class ManagedRunCommandsRenderer:
    """Own only reviewed Settings.ini RunCommands values."""

    ALLOWED_KEYS = {
        "UseRunExternalApps",
        "RunGameStartCommand",
        "RunGamePauseCommand",
        "RunGameQuitCommand",
    }
    _ENTRY_RE = re.compile(r"^(?P<key>[^;#][^=]*?)=(?P<value>.*?)(?P<ending>\r?\n)?$")

    @classmethod
    def _validated_value(cls, key: str, value: Any) -> str:
        if not isinstance(value, str):
            raise CommercialPreferenceError(f"RunCommands {key} must be a string")
        if "\x00" in value or "\r" in value or "\n" in value or len(value) > 1024:
            raise CommercialPreferenceError(f"RunCommands {key} is unsafe")
        if key == "UseRunExternalApps" and value not in {"0", "1"}:
            raise CommercialPreferenceError("UseRunExternalApps must be 0 or 1")
        return value

    @classmethod
    def render(
        cls,
        settings_text: str,
        ownership: Mapping[str, Any],
        desired: Mapping[str, Any],
    ) -> tuple[str, Dict[str, Any]]:
        if not isinstance(settings_text, str):
            raise CommercialPreferenceError("Settings.ini must be UTF-8 text")
        if not isinstance(desired, dict) or set(desired) - cls.ALLOWED_KEYS:
            raise CommercialPreferenceError(
                "RunCommands request contains unsupported keys"
            )
        next_ownership = deepcopy(dict(ownership))
        base_values = next_ownership.get("base_values")
        applied_values = next_ownership.get("applied_values")
        if not isinstance(base_values, dict) or not isinstance(applied_values, dict):
            raise CommercialPreferenceError("RunCommands ownership state is invalid")
        if not desired and not applied_values:
            return settings_text, next_ownership

        lines = settings_text.splitlines(keepends=True)
        section_start = None
        section_end = len(lines)
        for index, line in enumerate(lines):
            stripped = line.strip()
            if stripped.casefold() == "[runcommands]":
                if section_start is not None:
                    raise CommercialPreferenceError("Settings.ini repeats [RunCommands]")
                section_start = index
                continue
            if section_start is not None and index > section_start and (
                stripped.startswith("[") and stripped.endswith("]")
            ):
                section_end = index
                break
        if section_start is None:
            raise CommercialPreferenceError("Settings.ini has no [RunCommands] section")

        entries: Dict[str, tuple[int, str, str, str]] = {}
        canonical_keys = {
            key.casefold(): key for key in cls.ALLOWED_KEYS
        }
        for index in range(section_start + 1, section_end):
            match = cls._ENTRY_RE.match(lines[index])
            if match is None:
                continue
            raw_key = match.group("key").strip()
            key = canonical_keys.get(raw_key.casefold(), raw_key)
            if key in entries:
                raise CommercialPreferenceError(
                    f"Settings.ini repeats RunCommands key {key}"
                )
            entries[key] = (
                index,
                match.group("value"),
                match.group("ending") or "",
                raw_key,
            )

        if not desired:
            for key, previous in sorted(applied_values.items()):
                if key not in cls.ALLOWED_KEYS or key not in entries:
                    raise CommercialPreferenceError(
                        f"Managed Settings.ini RunCommands {key} is invalid"
                    )
                if (
                    not isinstance(previous, str)
                    or not previous.startswith("sha256:")
                ):
                    raise CommercialPreferenceError(
                        f"Managed Settings.ini RunCommands {key} ownership is invalid"
                    )
                line_index, current, ending, raw_key = entries[key]
                if not hmac.compare_digest(
                    _sha256(current.encode("utf-8")),
                    previous.removeprefix("sha256:"),
                ):
                    raise CommercialPreferenceError(
                        f"Managed Settings.ini RunCommands {key} changed externally"
                    )
                if key not in base_values:
                    raise CommercialPreferenceError(
                        f"Managed Settings.ini RunCommands {key} has no rollback base"
                    )
                base_value = base_values[key]
                if not (
                    key == "UseRunExternalApps" and base_value == ""
                ):
                    base_value = cls._validated_value(key, base_value)
                lines[line_index] = f"{raw_key}={base_value}{ending}"
            next_ownership["base_values"] = {}
            next_ownership["applied_values"] = {}
            return "".join(lines), next_ownership

        for key, raw_value in desired.items():
            value = cls._validated_value(key, raw_value)
            if key not in entries:
                raise CommercialPreferenceError(
                    f"Settings.ini is missing RunCommands key {key}"
                )
            line_index, current, ending, raw_key = entries[key]
            previous = applied_values.get(key)
            if previous is None:
                safe_unowned = (
                    current in {"", "0"}
                    if key == "UseRunExternalApps"
                    else current == ""
                )
                if not safe_unowned:
                    raise CommercialPreferenceError(
                        f"Settings.ini RunCommands {key} is operator-owned"
                    )
                base_values[key] = current
            else:
                expected_matches = (
                    hmac.compare_digest(
                        _sha256(current.encode("utf-8")),
                        previous.removeprefix("sha256:"),
                    )
                    if isinstance(previous, str)
                    and previous.startswith("sha256:")
                    else current == previous
                )
                if not expected_matches:
                    raise CommercialPreferenceError(
                        f"Managed Settings.ini RunCommands {key} changed externally"
                    )
            lines[line_index] = f"{raw_key}={value}{ending}"
            applied_values[key] = f"sha256:{_sha256(value.encode('utf-8'))}"
        return "".join(lines), next_ownership


class _ExclusiveFileLock:
    """Small cross-process O_EXCL lock; an existing lock fails closed."""

    def __init__(self, path: Path, *, owner: str) -> None:
        self.path = Path(path)
        self.owner = owner
        self._held = False

    def __enter__(self) -> "_ExclusiveFileLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = _canonical_bytes(
            {
                "owner": self.owner,
                "pid": os.getpid(),
                "created_at": _iso(_utc_now()),
            }
        )
        try:
            handle = os.open(
                self.path,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
        except FileExistsError as exc:
            raise CommercialPreferenceError(
                "Another commercial LEDBlinky preference transaction is active"
            ) from exc
        try:
            with os.fdopen(handle, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            self._held = True
            return self
        except Exception:
            self.path.unlink(missing_ok=True)
            raise

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        if not self._held:
            return
        try:
            current = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            current = {}
        if current.get("owner") == self.owner:
            self.path.unlink(missing_ok=True)
        self._held = False


class CommercialPreferenceCoordinator:
    """Read-only preview and guarded transactional apply coordinator."""

    MAX_PENDING_PREVIEWS = 8
    REGISTRY_RELATIVE = Path("configs/ledblinky/commercial_preferences.json")
    JOURNAL_RELATIVE = Path(".aa/state/led/commercial_preferences.journal.json")
    LOCK_RELATIVE = Path(".aa/state/led/commercial_preferences.lock")
    RUNTIME_STATE_RELATIVE = Path(".aa/state/led/commercial_runtime.json")
    RUNTIME_LOCK_RELATIVE = Path(".aa/state/led/commercial_runtime.lock")
    PHYSICAL_TRY_GUARD_RELATIVE = Path(
        ".aa/state/led/physical_try.guard.json"
    )
    GENERATED_LWA_RELATIVE = Path("lwa/ArcadeAssistant")
    PHYSICAL_TRY_LWA_RELATIVE = Path("lwa/ArcadeAssistantPreview")
    PROPOSAL_REQUIRED = {
        "schema_version",
        "preference_id",
        "scope",
        "draft_digest",
        "draft",
    }

    def __init__(
        self,
        drive_root: Path,
        *,
        vendor_root: Optional[Path] = None,
        controls_mapping_path: Optional[Path] = None,
        channel_mapping_path: Optional[Path] = None,
        registry_path: Optional[Path] = None,
        runtime_auth_token: Optional[str] = None,
        preview_ttl_seconds: int = 600,
        now: Optional[Callable[[], datetime]] = None,
        token_factory: Optional[Callable[[], str]] = None,
        transaction_writer: Optional[Callable[..., Dict[str, Any]]] = None,
        publication_target_resolver: Optional[
            Callable[[Mapping[str, str]], Sequence[Mapping[str, Any]]]
        ] = None,
        managed_run_commands: Optional[Mapping[str, str]] = None,
    ) -> None:
        self.drive_root = Path(drive_root).resolve()
        self.vendor_root = Path(
            vendor_root or self.drive_root / "LEDBlinky"
        ).resolve()
        try:
            self.vendor_root.relative_to(self.drive_root)
        except ValueError as exc:
            raise CommercialPreferenceError(
                "Coordinator vendor_root must be inside drive_root"
            ) from exc
        self.controls_mapping_path = Path(
            controls_mapping_path
            or self.drive_root / "config/mappings/controls.json"
        ).resolve()
        self.channel_mapping_path = Path(
            channel_mapping_path
            or self.drive_root / "configs/ledblinky/led_channels.json"
        ).resolve()
        self.registry_path = Path(
            registry_path or self.drive_root / self.REGISTRY_RELATIVE
        ).resolve()
        self.journal_path = (self.drive_root / self.JOURNAL_RELATIVE).resolve()
        self.lock_path = (self.drive_root / self.LOCK_RELATIVE).resolve()
        self.runtime_state_path = (
            self.drive_root / self.RUNTIME_STATE_RELATIVE
        ).resolve()
        self.runtime_lock_path = (
            self.drive_root / self.RUNTIME_LOCK_RELATIVE
        ).resolve()
        self.physical_try_guard_path = (
            self.drive_root / self.PHYSICAL_TRY_GUARD_RELATIVE
        ).resolve()
        for path in (
            self.controls_mapping_path,
            self.channel_mapping_path,
            self.registry_path,
            self.journal_path,
            self.lock_path,
            self.runtime_state_path,
            self.runtime_lock_path,
            self.physical_try_guard_path,
        ):
            try:
                path.relative_to(self.drive_root)
            except ValueError as exc:
                raise CommercialPreferenceError(
                    f"Coordinator path is outside drive_root: {path}"
                ) from exc
        if (
            not isinstance(preview_ttl_seconds, int)
            or preview_ttl_seconds < 30
            or preview_ttl_seconds > 3600
        ):
            raise CommercialPreferenceError(
                "preview_ttl_seconds must be between 30 and 3600"
            )
        self.preview_ttl_seconds = preview_ttl_seconds
        self._now = now or _utc_now
        self._token_factory = token_factory or (lambda: secrets.token_urlsafe(32))
        self._transaction_writer = transaction_writer or transactional_write_set
        self._publication_target_resolver = publication_target_resolver
        if managed_run_commands is not None and not isinstance(
            managed_run_commands,
            Mapping,
        ):
            raise CommercialPreferenceError(
                "managed_run_commands must be a trusted mapping"
            )
        self._managed_run_commands = dict(managed_run_commands or {})
        self._catalog = InstalledEffectCatalog(self.vendor_root)
        self._validator = EffectAssignmentValidator(self._catalog)
        self._compiler = GroundedLwaxCompiler(self._catalog)
        self._previews: Dict[str, Dict[str, Any]] = {}
        if runtime_auth_token is not None and (
            not isinstance(runtime_auth_token, str)
            or len(runtime_auth_token) < 32
            or len(runtime_auth_token) > 512
            or any(character.isspace() for character in runtime_auth_token)
        ):
            raise CommercialPreferenceError(
                "runtime_auth_token must be a strong opaque token"
            )
        self._runtime_auth_token = runtime_auth_token
        self._runtime_auth_digest = (
            _sha256(runtime_auth_token.encode("utf-8"))
            if isinstance(runtime_auth_token, str) and runtime_auth_token
            else None
        )

    @staticmethod
    def _read_json_source(path: Path, *, label: str) -> tuple[bytes, Dict[str, Any]]:
        try:
            payload = path.read_bytes()
            document = json.loads(payload.decode("utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CommercialPreferenceError(f"{label} is missing or corrupt") from exc
        if not isinstance(document, dict):
            raise CommercialPreferenceError(f"{label} must contain an object")
        return payload, document

    @staticmethod
    def _read_optional(path: Path) -> Optional[bytes]:
        return path.read_bytes() if path.exists() else None

    def _load_runtime_state(self) -> Dict[str, Any]:
        payload = self._read_optional(self.runtime_state_path)
        if payload is None:
            return {"schema_version": 1, "active_animation": None}
        try:
            state = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CommercialPreferenceError(
                "Commercial runtime state is corrupt"
            ) from exc
        state = _strict_object(
            state,
            required={"schema_version", "active_animation"},
            label="commercial runtime state",
        )
        if state.get("schema_version") != 1:
            raise CommercialPreferenceError(
                "Unsupported commercial runtime state version"
            )
        active = state.get("active_animation")
        if active is None:
            return state
        active = _strict_object(
            active,
            required={"filename", "relative_path", "sha256"},
            label="commercial runtime active animation",
        )
        filename = active.get("filename")
        relative_path = active.get("relative_path")
        digest = active.get("sha256")
        if (
            not isinstance(filename, str)
            or not isinstance(relative_path, str)
            or not isinstance(digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            or filename != f"aa_{digest[:24]}.lwax"
            or relative_path
            != (self.GENERATED_LWA_RELATIVE / filename).as_posix()
        ):
            raise CommercialPreferenceError(
                "Commercial runtime active animation is invalid"
            )
        state["active_animation"] = {
            "filename": filename,
            "relative_path": relative_path,
            "sha256": digest,
        }
        return state

    def _write_runtime_state(self, state: Mapping[str, Any]) -> None:
        payload = _json_document(dict(state))
        self.runtime_state_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.runtime_state_path.with_name(
            f".{self.runtime_state_path.name}.{os.getpid()}."
            f"{secrets.token_hex(8)}.tmp"
        )
        try:
            handle = os.open(
                temporary,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
            with os.fdopen(handle, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.runtime_state_path)
        except OSError as exc:
            raise CommercialPreferenceError(
                "Unable to persist commercial runtime state"
            ) from exc
        finally:
            temporary.unlink(missing_ok=True)

    def _set_active_runtime_animation(
        self,
        active_animation: Mapping[str, str],
    ) -> None:
        with _ExclusiveFileLock(
            self.runtime_lock_path,
            owner=secrets.token_urlsafe(24),
        ):
            self._load_runtime_state()
            self._write_runtime_state(
                {
                    "schema_version": 1,
                    "active_animation": dict(active_animation),
                }
            )

    def _consume_active_runtime_animation(self) -> Optional[Dict[str, str]]:
        with _ExclusiveFileLock(
            self.runtime_lock_path,
            owner=secrets.token_urlsafe(24),
        ):
            state = self._load_runtime_state()
            active = state["active_animation"]
            if active is None:
                return None
            self._write_runtime_state(
                {
                    "schema_version": 1,
                    "active_animation": None,
                }
            )
            return active

    @staticmethod
    def _journal(payload: Optional[bytes]) -> Dict[str, Any]:
        if payload is None:
            return {"schema_version": 1, "events": []}
        try:
            value = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CommercialPreferenceError(
                "Commercial preference journal is corrupt"
            ) from exc
        if (
            not isinstance(value, dict)
            or set(value) != {"schema_version", "events"}
            or value.get("schema_version") != 1
            or not isinstance(value.get("events"), list)
        ):
            raise CommercialPreferenceError(
                "Commercial preference journal is invalid"
            )
        return value

    def _load_registry(self) -> tuple[Optional[bytes], Dict[str, Any]]:
        payload = self._read_optional(self.registry_path)
        return payload, CommercialPreferenceRegistry.parse(payload)

    def catalog(self) -> Dict[str, Any]:
        # Verify every reviewed source is installed, but never expose vendor
        # filenames or source digests to the renderer.
        for effect_id in sorted(EFFECT_FILES):
            self._catalog.source(effect_id)
        return {
            "schema_version": 1,
            "effects": [
                {
                    "effect_id": effect_id,
                    "label": EFFECT_LABELS[effect_id],
                    "preview_kind": "installed_lwax",
                    "allowed_targets": list(EFFECT_TARGET_ORDER),
                }
                for effect_id in EFFECT_FILES
            ],
        }

    def list_preferences(self) -> Dict[str, Any]:
        _payload, registry = self._load_registry()
        _channels_payload, channel_mapping = self._read_json_source(
            self.channel_mapping_path,
            label="LED channel map",
        )
        available_utility_controls = self._validator._available_utility_controls(
            self._validator._channels(channel_mapping)
        )
        # The visualizer used to guess how fast a published effect runs, and had
        # no way to know whether it was running at all. Both facts live here.
        live_animation = self._load_runtime_state()["active_animation"]
        live_sha256 = (
            live_animation.get("sha256") if isinstance(live_animation, dict) else None
        )
        records = []
        for _key, record in sorted(registry["preferences"].items()):
            if not isinstance(record, dict):
                continue
            compiled = record.get("compiled_animation")
            animation = (
                {
                    "filename": compiled["filename"],
                    "duration_ms": compiled["duration_ms"],
                    "live": compiled["sha256"] == live_sha256,
                }
                if isinstance(compiled, dict)
                else None
            )
            records.append(
                {
                    "preference_id": record.get("preference_id"),
                    "scope": deepcopy(record.get("scope")),
                    "draft": deepcopy(record.get("draft")),
                    "effect_assignments": deepcopy(
                        record.get("effect_assignments") or []
                    ),
                    "animation": animation,
                    "confirmed_at": record.get("confirmed_at"),
                }
            )
        return {
            "schema_version": 1,
            "revision": registry["revision"],
            "active_preference_id": (
                CommercialPreferenceRegistry.active_preference_id(registry)
            ),
            "available_utility_controls": available_utility_controls,
            "preferences": records,
        }

    def prepare_physical_try(
        self,
        draft: Mapping[str, Any],
        *,
        duration_seconds: int,
    ) -> Dict[str, Any]:
        """Compile a temporary Try asset without publishing preferences.

        The fixed revision-8 neutral DEFAULT is the only admitted restore
        intent. This method reads grounding inputs and compiles bytes; it does
        not write the registry, vendor controls, settings, or channel map.
        """
        if (
            not isinstance(duration_seconds, int)
            or isinstance(duration_seconds, bool)
            or duration_seconds != 15
        ):
            raise CommercialPreferenceError(
                "Physical Try duration must be exactly 15 seconds"
            )

        registry_payload, registry = self._load_registry()
        preferences = registry.get("preferences")
        if (
            registry.get("schema_version") != 1
            or registry.get("revision") != 8
            or not isinstance(preferences, dict)
            or set(preferences) != {"global:global"}
        ):
            raise CommercialPreferenceError(
                "Physical Try requires the authoritative revision-8 global baseline"
            )
        baseline = preferences["global:global"]
        scope = baseline.get("scope") if isinstance(baseline, dict) else None
        baseline_draft = (
            baseline.get("draft") if isinstance(baseline, dict) else None
        )
        targets = (
            baseline.get("publication_targets")
            if isinstance(baseline, dict)
            else None
        )
        has_mame_default = isinstance(targets, list) and any(
            isinstance(target, dict)
            and str(target.get("lane") or "").strip().upper() == "MAME"
            and str(target.get("rom") or "").strip().casefold() == "default"
            for target in targets
        )
        if (
            baseline.get("preference_id") != "design_global_cabinet_default"
            or not isinstance(scope, dict)
            or scope.get("kind") != "global"
            or scope.get("id") != "global"
            or not isinstance(baseline_draft, dict)
            or baseline_draft.get("draft_id")
            != "cabinet-default-neutral-20260727"
            or baseline.get("effect_assignments") != []
            or baseline_draft.get("effect_assignments") != []
            or baseline.get("compiled_animation") is not None
            or not has_mame_default
        ):
            raise CommercialPreferenceError(
                "Physical Try baseline is not the authoritative neutral DEFAULT"
            )
        if self._load_runtime_state()["active_animation"] is not None:
            raise CommercialPreferenceError(
                "Physical Try is unavailable while a managed animation is active"
            )
        try:
            baseline_controls_payload = (
                self.vendor_root / "LEDBlinkyControls.xml"
            ).read_bytes()
            baseline_settings_payload = (
                self.vendor_root / "Settings.ini"
            ).read_bytes()
        except OSError as exc:
            raise CommercialPreferenceError(
                "Authoritative LEDBlinkyControls.xml or Settings.ini is unavailable"
            ) from exc
        try:
            settings_text = baseline_settings_payload.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise CommercialPreferenceError(
                "Authoritative Settings.ini must be UTF-8 text"
            ) from exc
        start_coin_values = re.findall(
            r"(?im)^\s*LightPlayerStartCoin\s*=\s*([^\r\n]+?)\s*$",
            settings_text,
        )
        if start_coin_values != ["1"]:
            raise CommercialPreferenceError(
                "Physical Try requires exactly one LightPlayerStartCoin=1 setting"
            )

        controls_payload, controls_document = self._read_json_source(
            self.controls_mapping_path,
            label="Cabinet controls legend",
        )
        channels_payload, channels_document = self._read_json_source(
            self.channel_mapping_path,
            label="LED channel map",
        )
        validated = self._validator.validate(
            draft,
            controls_mapping=controls_document,
            channel_mapping=channels_document,
        )
        normalized_draft = validated["draft"]
        compiled = self._compiler.compile(
            normalized_draft,
            validated["grounded_channels"],
            physical_try_duration_ms=15_000,
        )
        return {
            "schema_version": 1,
            "duration_seconds": 15,
            "baseline_revision": 8,
            "baseline_registry_sha256": _sha256(registry_payload or b""),
            "baseline_controls_sha256": _sha256(baseline_controls_payload),
            "baseline_settings_sha256": _sha256(baseline_settings_payload),
            "controls_mapping_sha256": _sha256(controls_payload),
            "channel_mapping_sha256": _sha256(channels_payload),
            "draft_digest": _sha256(_canonical_bytes(normalized_draft)),
            "draft": normalized_draft,
            "payload": compiled["payload"],
            "sha256": compiled["sha256"],
            "frame_count": compiled["frame_count"],
            "duration_ms": compiled["duration_ms"],
            "source_digests": compiled["source_digests"],
        }

    def physical_try_asset_identity(
        self,
        prepared: Mapping[str, Any],
        *,
        try_id: str,
    ) -> Dict[str, Any]:
        """Return the only managed path allowed for prepared Try bytes."""
        if re.fullmatch(r"[0-9a-f]{32}", try_id or "") is None:
            raise CommercialPreferenceError("Physical Try id is invalid")
        payload = prepared.get("payload")
        digest = prepared.get("sha256")
        if (
            not isinstance(payload, bytes)
            or not isinstance(digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            or _sha256(payload) != digest
        ):
            raise CommercialPreferenceError("Prepared physical Try asset is invalid")

        filename = f"aa_try_{try_id}_{digest[:16]}.lwax"
        relative_path = self.PHYSICAL_TRY_LWA_RELATIVE / filename
        return {
            "filename": filename,
            "relative_path": relative_path.as_posix(),
            "sha256": digest,
            "frame_count": prepared.get("frame_count"),
            "duration_ms": prepared.get("duration_ms"),
        }

    def write_physical_try_asset(
        self,
        prepared: Mapping[str, Any],
        *,
        try_id: str,
    ) -> Dict[str, Any]:
        """Atomically install one temporary managed LWAX under the vendor root."""
        identity = self.physical_try_asset_identity(prepared, try_id=try_id)
        payload = prepared["payload"]
        relative_path = Path(identity["relative_path"])
        target = (self.vendor_root / relative_path).resolve()
        preview_root = (
            self.vendor_root / self.PHYSICAL_TRY_LWA_RELATIVE
        ).resolve()
        try:
            target.relative_to(preview_root)
        except ValueError as exc:
            raise CommercialPreferenceError(
                "Physical Try asset path escaped its managed directory"
            ) from exc
        target.parent.mkdir(parents=True, exist_ok=True)
        existing = self._read_optional(target)
        if existing is not None and existing != payload:
            raise CommercialPreferenceError(
                "Physical Try asset collides with different content"
            )
        if existing is None:
            temporary = target.with_name(
                f".{target.name}.{os.getpid()}.{secrets.token_hex(8)}.tmp"
            )
            try:
                handle = os.open(
                    temporary,
                    os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                    0o600,
                )
                with os.fdopen(handle, "wb") as stream:
                    stream.write(payload)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, target)
            except OSError as exc:
                raise CommercialPreferenceError(
                    "Unable to install physical Try asset"
                ) from exc
            finally:
                temporary.unlink(missing_ok=True)
        return identity

    def verify_physical_try_sources(
        self,
        prepared: Mapping[str, Any],
        *,
        asset_relative_path: Optional[str] = None,
    ) -> None:
        """Prove prepared Try bytes still match every bound source."""
        required_digests = {
            "baseline_registry_sha256",
            "baseline_controls_sha256",
            "baseline_settings_sha256",
            "controls_mapping_sha256",
            "channel_mapping_sha256",
            "sha256",
        }
        if any(
            not isinstance(prepared.get(field), str)
            or re.fullmatch(r"[0-9a-f]{64}", prepared[field]) is None
            for field in required_digests
        ):
            raise CommercialPreferenceError(
                "Physical Try source binding is invalid"
            )

        registry_payload, registry = self._load_registry()
        try:
            controls_payload = (
                self.vendor_root / "LEDBlinkyControls.xml"
            ).read_bytes()
            settings_payload = (
                self.vendor_root / "Settings.ini"
            ).read_bytes()
            controls_mapping_payload = self.controls_mapping_path.read_bytes()
            channel_mapping_payload = self.channel_mapping_path.read_bytes()
        except OSError as exc:
            raise CommercialPreferenceError(
                "A physical Try source is unavailable"
            ) from exc
        current = {
            "baseline_registry_sha256": _sha256(registry_payload or b""),
            "baseline_controls_sha256": _sha256(controls_payload),
            "baseline_settings_sha256": _sha256(settings_payload),
            "controls_mapping_sha256": _sha256(controls_mapping_payload),
            "channel_mapping_sha256": _sha256(channel_mapping_payload),
        }
        if registry.get("revision") != prepared.get("baseline_revision") or any(
            current[field] != prepared.get(field)
            for field in current
        ):
            raise CommercialPreferenceError(
                "A bound physical Try source changed after compilation"
            )

        source_digests = prepared.get("source_digests")
        if (
            not isinstance(source_digests, dict)
            or set(source_digests) - set(EFFECT_FILES)
            or any(
                not isinstance(digest, str)
                or re.fullmatch(r"[0-9a-f]{64}", digest) is None
                for digest in source_digests.values()
            )
        ):
            raise CommercialPreferenceError(
                "Physical Try effect source binding is invalid"
            )
        for effect_id, expected_digest in source_digests.items():
            if self._catalog.source(effect_id).sha256 != expected_digest:
                raise CommercialPreferenceError(
                    f"Reviewed effect source changed: {effect_id}"
                )

        if asset_relative_path is None:
            return
        digest = prepared["sha256"]
        expected_pattern = (
            r"lwa/ArcadeAssistantPreview/"
            rf"aa_try_[0-9a-f]{{32}}_{digest[:16]}\.lwax"
        )
        if (
            not isinstance(asset_relative_path, str)
            or re.fullmatch(expected_pattern, asset_relative_path) is None
        ):
            raise CommercialPreferenceError(
                "Installed physical Try asset identity is invalid"
            )
        preview_root = (
            self.vendor_root / self.PHYSICAL_TRY_LWA_RELATIVE
        ).resolve()
        asset_path = (self.vendor_root / asset_relative_path).resolve()
        try:
            asset_path.relative_to(preview_root)
            installed_payload = asset_path.read_bytes()
        except (ValueError, OSError) as exc:
            raise CommercialPreferenceError(
                "Installed physical Try asset is unavailable"
            ) from exc
        if _sha256(installed_payload) != digest:
            raise CommercialPreferenceError(
                "Installed physical Try asset digest changed"
            )

    def reserve_physical_try(
        self,
        prepared: Mapping[str, Any],
        *,
        acquire_guard: Callable[..., Dict[str, Any]],
        guard_fields: Mapping[str, Any],
        admission_check: Optional[Callable[[], Any]] = None,
    ) -> Dict[str, Any]:
        """Serialize Try guard acquisition against commercial publication."""
        if not callable(acquire_guard):
            raise CommercialPreferenceError(
                "Physical Try guard acquisition is unavailable"
            )
        if admission_check is not None and not callable(admission_check):
            raise CommercialPreferenceError(
                "Physical Try admission check is unavailable"
            )
        try:
            with led_mutation_scope(
                self.drive_root,
                purpose="Physical Try reservation",
            ):
                with _ExclusiveFileLock(
                    self.lock_path,
                    owner=self._token_factory(),
                ):
                    if admission_check is not None:
                        admission_check()
                    self.verify_physical_try_sources(prepared)
                    try:
                        return acquire_guard(**dict(guard_fields))
                    except RuntimeError as exc:
                        raise CommercialPreferenceError(str(exc)) from exc
        except LEDMutationLockError as exc:
            raise CommercialPreferenceError(str(exc)) from exc

    @staticmethod
    def _scope(raw: Any) -> Dict[str, str]:
        scope = _strict_object(
            raw,
            required={"kind", "id", "label"},
            label="preference scope",
        )
        kind = scope.get("kind")
        if (
            not isinstance(kind, str)
            or kind not in {"global", "family", "platform", "game"}
        ):
            raise CommercialPreferenceError(
                "Preference scope must be global, family, platform, or game"
            )
        scope_id = _safe_text(scope.get("id"), label="scope.id", max_length=200)
        if kind == "global":
            scope_id = "global"
        return {
            "kind": kind,
            "id": scope_id,
            "label": _safe_text(
                scope.get("label"),
                label="scope.label",
                max_length=200,
            ),
        }

    @staticmethod
    def _publication_targets(raw: Any) -> list[Dict[str, str]]:
        if not isinstance(raw, list) or len(raw) > 2000:
            raise CommercialPreferenceError(
                "publication_targets must be an array with at most 2000 entries"
            )
        targets: list[Dict[str, str]] = []
        seen: set[tuple[str, str]] = set()
        for index, value in enumerate(raw):
            target = _strict_object(
                value,
                required={"lane", "rom", "title"},
                optional={"emulator"},
                label=f"publication_targets[{index}]",
            )
            lane = target.get("lane")
            if not isinstance(lane, str) or lane.strip().upper() not in {"MAME", "OTHER"}:
                raise CommercialPreferenceError(
                    f"publication_targets[{index}].lane must be MAME or OTHER"
                )
            lane = lane.strip().upper()
            rom = _safe_text(
                target.get("rom"),
                label=f"publication_targets[{index}].rom",
                max_length=200,
            )
            title = _safe_text(
                target.get("title"),
                label=f"publication_targets[{index}].title",
                max_length=240,
            )
            emulator = _safe_text(
                target.get("emulator") or lane,
                label=f"publication_targets[{index}].emulator",
                max_length=200,
            )
            key = (lane, rom.casefold())
            if key in seen:
                raise CommercialPreferenceError(
                    f"Duplicate publication target: {lane}/{rom}"
                )
            seen.add(key)
            targets.append(
                {
                    "lane": lane,
                    "rom": rom,
                    "title": title,
                    "emulator": emulator,
                }
            )
        return targets

    @classmethod
    def _activation_record(cls, raw: Any) -> Dict[str, Any]:
        activation = _strict_object(
            raw,
            required={
                "scope",
                "publication_targets",
                "compiled_animation",
            },
            label="commercial preference activation",
        )
        return {
            "scope": cls._scope(activation.get("scope")),
            "publication_targets": cls._publication_targets(
                activation.get("publication_targets")
            ),
            "compiled_animation": _validated_compiled_animation(
                activation.get("compiled_animation"),
                label="commercial preference activation animation",
            ),
        }

    @staticmethod
    def _validate_mame_default_group(group: Any, *, label: str) -> None:
        if not isinstance(group, str) or not group.strip():
            raise CommercialPreferenceError(f"{label} must be a non-empty XML group")
        try:
            element = ET.fromstring(group)
        except ET.ParseError as exc:
            raise CommercialPreferenceError(f"{label} is not valid XML") from exc
        if element.tag != "controlGroup" or element.get("groupName") != "DEFAULT":
            raise CommercialPreferenceError(
                f"{label} must be exactly one DEFAULT controlGroup"
            )

    @classmethod
    def _retire_managed_mame_default(
        cls,
        *,
        bridge: LEDVendorControlGroupBridge,
        controls_text: str,
        publication_state: Dict[str, Any],
        registry: Mapping[str, Any],
    ) -> tuple[str, Dict[str, Any]]:
        published_groups = publication_state.get("published_groups")
        if not isinstance(published_groups, dict):
            raise CommercialPreferenceError(
                "Commercial vendor publication registry is invalid"
            )
        matching_keys = [
            key
            for key in published_groups
            if isinstance(key, str) and key.casefold() == "mame::default"
        ]
        if not matching_keys:
            return controls_text, publication_state
        if matching_keys != ["MAME::default"]:
            raise CommercialPreferenceError(
                "Managed MAME DEFAULT publication key is ambiguous"
            )

        record = published_groups["MAME::default"]
        preferences = registry.get("preferences")
        prior_global = (
            preferences.get("global:global")
            if isinstance(preferences, dict)
            else None
        )
        raw_prior_preference_id = (
            prior_global.get("preference_id")
            if isinstance(prior_global, dict)
            else None
        )
        try:
            prior_preference_id = _safe_identifier(
                raw_prior_preference_id,
                label="Prior global preference_id",
            )
        except CommercialPreferenceError as exc:
            raise CommercialPreferenceError(
                "Managed MAME DEFAULT publication ownership does not match"
            ) from exc
        owns_mame_default = (
            isinstance(record, dict)
            and record.get("lane") == "MAME"
            and str(record.get("rom") or "").casefold() == "default"
            and record.get("owner_type") == "global"
            and record.get("owner_key") == "global:global"
            and record.get("owner_profile_id") == prior_preference_id
        )
        if not owns_mame_default:
            raise CommercialPreferenceError(
                "Managed MAME DEFAULT publication ownership does not match"
            )
        if record.get("lower_publication") is not None:
            raise CommercialPreferenceError(
                "Managed MAME DEFAULT publication has an unexpected lower publication"
            )

        cls._validate_mame_default_group(
            record.get("group_xml"),
            label="Managed MAME DEFAULT group_xml",
        )
        base_group = record.get("base_group")
        if base_group is not None:
            cls._validate_mame_default_group(
                base_group,
                label="Managed MAME DEFAULT base_group",
            )
        expected_groups = deepcopy(published_groups)
        expected_groups.pop("MAME::default")
        try:
            updated_text, updated_state = bridge.remove_published(
                text=controls_text,
                state=publication_state,
                lane="MAME",
                rom="DEFAULT",
            )
            restored_group = bridge.find_group(updated_text, "MAME", "DEFAULT")
        except LEDVendorControlGroupError as exc:
            raise CommercialPreferenceError(str(exc)) from exc
        if restored_group != base_group:
            raise CommercialPreferenceError(
                "Managed MAME DEFAULT restoration did not match its recorded base"
            )
        updated_groups = updated_state.get("published_groups")
        if updated_groups != expected_groups:
            raise CommercialPreferenceError(
                "Managed MAME DEFAULT retirement changed another publication"
            )
        return updated_text, updated_state

    @staticmethod
    def _preview_write(
        target: Path,
        before: Optional[bytes],
        after: bytes,
        *,
        kind: str,
    ) -> Dict[str, Any]:
        return {
            "target_path": target,
            "expected_before": before,
            "payload": after,
            "kind": kind,
        }

    @staticmethod
    def _public_changes(
        writes: Sequence[Mapping[str, Any]],
        drive_root: Path,
    ) -> list[Dict[str, Any]]:
        changes = []
        for item in writes:
            target = Path(item["target_path"])
            before = item["expected_before"]
            after = item["payload"]
            changes.append(
                {
                    "kind": item["kind"],
                    "target": str(target.relative_to(drive_root)).replace("\\", "/"),
                    "before_sha256": _sha256(before) if before is not None else None,
                    "after_sha256": _sha256(after),
                    "before_bytes": len(before) if before is not None else 0,
                    "after_bytes": len(after),
                }
            )
        return changes

    def _purge_expired_previews(self, now: datetime) -> None:
        expired = [
            preview_id
            for preview_id, preview in self._previews.items()
            if preview["expires_at"] <= now
        ]
        for preview_id in expired:
            self._previews.pop(preview_id, None)

    def preview(
        self,
        proposal: Mapping[str, Any],
        request_id: str,
        cabinet_id: str,
    ) -> Dict[str, Any]:
        now = self._now()
        self._purge_expired_previews(now)
        if len(self._previews) >= self.MAX_PENDING_PREVIEWS:
            raise CommercialPreferenceError(
                "Too many pending commercial preference previews"
            )
        proposal = _strict_object(
            proposal,
            required=self.PROPOSAL_REQUIRED,
            label="commercial preference proposal",
        )
        if proposal.get("schema_version") != 2:
            raise CommercialPreferenceError(
                "Commercial preference proposal schema_version must be 2"
            )
        request_id = _safe_identifier(request_id, label="request_id")
        cabinet_id = _safe_identifier(cabinet_id, label="cabinet_id")
        preference_id = _safe_identifier(
            proposal.get("preference_id"),
            label="preference_id",
        )
        scope = self._scope(proposal.get("scope"))
        raw_draft_digest = proposal.get("draft_digest")
        if (
            not isinstance(raw_draft_digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", raw_draft_digest) is None
            or raw_draft_digest != _sha256(_canonical_bytes(proposal.get("draft")))
        ):
            raise CommercialPreferenceError(
                "Commercial preference draft_digest does not match the frozen draft"
            )
        if scope["kind"] == "global":
            trusted_targets: Sequence[Mapping[str, Any]] = (
                {
                    "lane": "OTHER",
                    "rom": "DEFAULT",
                    "title": scope["label"],
                    "emulator": "OTHER",
                },
            )
        else:
            if self._publication_target_resolver is None:
                raise CommercialPreferenceError(
                    "A trusted publication target resolver is required for this scope"
                )
            try:
                trusted_targets = list(
                    self._publication_target_resolver(deepcopy(scope))
                )
            except Exception as exc:
                raise CommercialPreferenceError(
                    "Trusted publication target resolution failed"
                ) from exc
            if not trusted_targets:
                raise CommercialPreferenceError(
                    "Trusted publication target resolution returned no commercial games"
                )
        publication_targets = self._publication_targets(list(trusted_targets))
        if scope["kind"] != "global" and any(
            target["rom"].casefold() == "default"
            for target in publication_targets
        ):
            raise CommercialPreferenceError(
                "DEFAULT is reserved for explicit global publication"
            )
        controls_bytes, controls_document = self._read_json_source(
            self.controls_mapping_path,
            label="Cabinet controls legend",
        )
        channels_bytes, channels_document = self._read_json_source(
            self.channel_mapping_path,
            label="LED channel map",
        )
        validated = self._validator.validate(
            proposal.get("draft"),
            controls_mapping=controls_document,
            channel_mapping=channels_document,
        )
        draft = validated["draft"]
        compiled = (
            self._compiler.compile(draft, validated["grounded_channels"])
            if draft["effect_assignments"]
            else None
        )

        registry_before, registry = self._load_registry()
        prepared_at = _iso(now)
        preference_record: Dict[str, Any] = {
            "preference_id": preference_id,
            "scope": scope,
            "draft": draft,
            "effect_assignments": deepcopy(draft["effect_assignments"]),
            "compiled_animation": (
                {
                    "filename": compiled["filename"],
                    "sha256": compiled["sha256"],
                    "frame_count": compiled["frame_count"],
                    "duration_ms": compiled["duration_ms"],
                    "source_digests": compiled["source_digests"],
                }
                if compiled is not None
                else None
            ),
            "publication_targets": publication_targets,
            "confirmed_at": prepared_at,
            "cabinet_id": cabinet_id,
        }
        activation = self._activation_record(
            {
                "scope": scope,
                "publication_targets": publication_targets,
                "compiled_animation": preference_record["compiled_animation"],
            }
        )
        next_registry = CommercialPreferenceRegistry.put(
            registry,
            preference_record,
        )
        runtime_token = self._runtime_auth_token or self._token_factory()
        if not isinstance(runtime_token, str) or not runtime_token:
            raise CommercialPreferenceError(
                "Token factory returned an invalid runtime authentication token"
            )
        next_registry["runtime_auth_digest"] = _sha256(
            runtime_token.encode("utf-8")
        )

        writes: list[Dict[str, Any]] = []
        controls_path = self.vendor_root / "LEDBlinkyControls.xml"
        if publication_targets:
            try:
                controls_before = controls_path.read_bytes()
                controls_text = controls_before.decode("utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                raise CommercialPreferenceError(
                    "Commercial LEDBlinkyControls.xml is missing or corrupt"
                ) from exc
            bridge = LEDVendorControlGroupBridge(self.drive_root)
            bridge.controls_path = controls_path
            publication_state = deepcopy(next_registry["vendor_publications"])
            if scope["kind"] == "global":
                controls_text, publication_state = self._retire_managed_mame_default(
                    bridge=bridge,
                    controls_text=controls_text,
                    publication_state=publication_state,
                    registry=registry,
                )
            buttons = {
                control["control_id"]: {"color": control["color"], "brightness": 100}
                for control in draft["controls"]
            }
            for target in publication_targets:
                try:
                    publication_key = bridge.publication_key(
                        target["lane"],
                        target["rom"],
                    )
                    if (
                        scope["kind"] == "global"
                        and target["rom"].casefold() == "default"
                        and publication_key
                        not in publication_state["published_groups"]
                    ):
                        existing_default = bridge.find_group(
                            controls_text,
                            target["lane"],
                            target["rom"],
                        )
                        if existing_default is not None:
                            # Explicit global preview may adopt the exact
                            # operator DEFAULT as its rollback base. No other
                            # operator-owned collision receives this exception.
                            publication_state["published_groups"][
                                publication_key
                            ] = {
                                "lane": target["lane"],
                                "rom": target["rom"],
                                "group_xml": existing_default,
                                "base_group": existing_default,
                                "owner_type": "adopted_global_base",
                                "owner_profile_id": preference_id,
                                "owner_key": CommercialPreferenceRegistry.scope_key(
                                    scope
                                ),
                                "updated_at": prepared_at,
                            }
                    rendered = bridge.render_group(
                        rom=target["rom"],
                        title=target["title"],
                        lane=target["lane"],
                        buttons=buttons,
                    )
                    controls_text, publication_state = bridge.publish(
                        text=controls_text,
                        state=publication_state,
                        lane=target["lane"],
                        rom=target["rom"],
                        group=rendered["group"],
                        owner_type=scope["kind"],
                        owner_profile_id=preference_id,
                        owner_key=CommercialPreferenceRegistry.scope_key(scope),
                    )
                except LEDVendorControlGroupError as exc:
                    raise CommercialPreferenceError(str(exc)) from exc
                publication_state["published_groups"][publication_key][
                    "updated_at"
                ] = prepared_at
            next_registry["vendor_publications"] = publication_state
            controls_after = controls_text.encode("utf-8")
            if controls_after != controls_before:
                writes.append(
                    self._preview_write(
                        controls_path,
                        controls_before,
                        controls_after,
                        kind="controls_xml",
                    )
                )

        has_compiled_preference = any(
            isinstance(record, dict)
            and isinstance(record.get("compiled_animation"), dict)
            for record in next_registry["preferences"].values()
        )
        if has_compiled_preference and not self._managed_run_commands:
            raise CommercialPreferenceError(
                "Managed runtime callback commands are required for effect preferences"
            )
        run_commands = (
            {
                key: value.replace("{runtime_token}", runtime_token)
                if isinstance(value, str)
                else value
                for key, value in self._managed_run_commands.items()
            }
            if has_compiled_preference
            else {}
        )
        settings_path = self.vendor_root / "Settings.ini"
        owns_run_commands = bool(
            next_registry["managed_run_commands"].get("applied_values")
        )
        if run_commands or owns_run_commands:
            try:
                settings_before = settings_path.read_bytes()
                settings_text = settings_before.decode("utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                raise CommercialPreferenceError(
                    "Commercial Settings.ini is missing or corrupt"
                ) from exc
            settings_after_text, ownership = ManagedRunCommandsRenderer.render(
                settings_text,
                next_registry["managed_run_commands"],
                run_commands,
            )
            next_registry["managed_run_commands"] = ownership
            settings_after = settings_after_text.encode("utf-8")
            if settings_after != settings_before:
                writes.append(
                    self._preview_write(
                        settings_path,
                        settings_before,
                        settings_after,
                        kind="settings_run_commands",
                    )
                )

        if compiled is not None:
            animation_path = (
                self.vendor_root
                / self.GENERATED_LWA_RELATIVE
                / compiled["filename"]
            )
            animation_before = self._read_optional(animation_path)
            if animation_before is not None and animation_before != compiled["payload"]:
                raise CommercialPreferenceError(
                    "Managed LWAX digest filename collides with different content"
                )
            if animation_before != compiled["payload"]:
                writes.append(
                    self._preview_write(
                        animation_path,
                        animation_before,
                        compiled["payload"],
                        kind="compiled_lwax",
                    )
                )

        registry_after = _json_document(next_registry)
        writes.append(
            self._preview_write(
                self.registry_path,
                registry_before,
                registry_after,
                kind="preference_registry",
            )
        )
        journal_before = self._read_optional(self.journal_path)
        self._journal(journal_before)

        source_files = [
            {
                "path": self.controls_mapping_path,
                "sha256": _sha256(controls_bytes),
            },
            {
                "path": self.channel_mapping_path,
                "sha256": _sha256(channels_bytes),
            },
        ]
        for effect_id in sorted(validated["effect_sources"]):
            source = self._catalog.source(effect_id)
            if (
                compiled is not None
                and compiled["source_digests"].get(effect_id) != source.sha256
            ):
                raise CommercialPreferenceError(
                    "Reviewed LWAX source changed while preparing preview"
                )
            source_files.append({"path": source.path, "sha256": source.sha256})

        changes = self._public_changes(writes, self.drive_root)
        digest_payload = {
            "schema_version": 1,
            "request_id": request_id,
            "cabinet_id": cabinet_id,
            "preference_id": preference_id,
            "scope": scope,
            "activation": activation,
            "draft_sha256": _sha256(_canonical_bytes(draft)),
            "sources": [
                {
                    "path": str(item["path"].relative_to(self.drive_root)).replace("\\", "/"),
                    "sha256": item["sha256"],
                }
                for item in source_files
            ],
            "changes": changes,
            "journal_before_sha256": (
                _sha256(journal_before) if journal_before is not None else None
            ),
        }
        preview_digest = _sha256(_canonical_bytes(digest_payload))
        preview_id = self._token_factory()
        preview_token = self._token_factory()
        confirmation_token = self._token_factory()
        for label, value in (
            ("preview_id", preview_id),
            ("preview_token", preview_token),
            ("confirmation_token", confirmation_token),
        ):
            if not isinstance(value, str) or not value:
                raise CommercialPreferenceError(f"Token factory returned invalid {label}")
        expires_at = now + timedelta(seconds=self.preview_ttl_seconds)
        self._previews[preview_id] = {
            "preview_id": preview_id,
            "preview_token_hash": _sha256(preview_token.encode("utf-8")),
            "confirmation_token_hash": _sha256(
                confirmation_token.encode("utf-8")
            ),
            "preview_digest": preview_digest,
            "request_id": request_id,
            "cabinet_id": cabinet_id,
            "preference_id": preference_id,
            "scope": scope,
            "writes": writes,
            "source_files": source_files,
            "journal_before": journal_before,
            "expires_at": expires_at,
            "prepared_at": prepared_at,
            "compiled_animation": preference_record["compiled_animation"],
            "activation": activation,
        }
        return {
            "schema_version": 1,
            "status": "ready",
            "preview_id": preview_id,
            "preview_token": preview_token,
            "preview_digest": preview_digest,
            "confirmation_token": confirmation_token,
            "expires_at": _iso(expires_at),
            "preference": preference_record,
            "activation": deepcopy(activation),
            "changes": changes,
        }

    @staticmethod
    def _token_matches(value: Any, expected_digest: str) -> bool:
        return (
            isinstance(value, str)
            and bool(value)
            and hmac.compare_digest(
                _sha256(value.encode("utf-8")),
                expected_digest,
            )
        )

    @classmethod
    def _activation_receipt(
        cls,
        raw: Any,
        *,
        application_id: str,
        activation: Mapping[str, Any],
    ) -> Optional[Dict[str, Any]]:
        if raw is None:
            return None
        receipt = _strict_object(
            raw,
            required={
                "schema_version",
                "application_id",
                "activation_digest",
                "canonical_process_ids",
                "completed_stages",
                "complete",
                "updated_at",
            },
            label="commercial activation receipt",
        )
        if (
            receipt.get("schema_version") != 1
            or receipt.get("application_id") != application_id
            or receipt.get("activation_digest")
            != _sha256(_canonical_bytes(dict(activation)))
            or not isinstance(receipt.get("complete"), bool)
            or not isinstance(receipt.get("updated_at"), str)
            or not receipt["updated_at"].strip()
        ):
            raise CommercialPreferenceError(
                "Commercial activation receipt is invalid"
            )
        process_ids = receipt.get("canonical_process_ids")
        if (
            not isinstance(process_ids, list)
            or any(
                not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0
                for pid in process_ids
            )
            or process_ids != sorted(set(process_ids))
        ):
            raise CommercialPreferenceError(
                "Commercial activation receipt process identity is invalid"
            )
        completed_stages = receipt.get("completed_stages")
        allowed_stages = ["restart", "static", "effect"]
        if (
            not isinstance(completed_stages, list)
            or any(stage not in allowed_stages for stage in completed_stages)
            or completed_stages
            != [stage for stage in allowed_stages if stage in completed_stages]
        ):
            raise CommercialPreferenceError(
                "Commercial activation receipt stages are invalid"
            )
        required_completion_stage = (
            "effect"
            if activation.get("compiled_animation") is not None
            else "static"
        )
        if (
            receipt["complete"]
            and required_completion_stage not in completed_stages
        ):
            raise CommercialPreferenceError(
                "Completed commercial activation receipt is invalid"
            )
        return deepcopy(receipt)

    def record_activation_stage(
        self,
        *,
        application_id: str,
        activation: Mapping[str, Any],
        stage: str,
        canonical_process_ids: list[int],
        complete: bool = False,
        reset: bool = False,
    ) -> Dict[str, Any]:
        application_id = _safe_text(
            application_id,
            label="application_id",
            max_length=128,
        )
        if re.fullmatch(r"[0-9a-f]{64}", application_id) is None:
            raise CommercialPreferenceError("application_id is invalid")
        trusted_activation = self._activation_record(activation)
        if stage not in {"restart", "static", "effect"}:
            raise CommercialPreferenceError(
                "Commercial activation receipt stage is invalid"
            )
        if (
            not isinstance(canonical_process_ids, list)
            or any(
                not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0
                for pid in canonical_process_ids
            )
        ):
            raise CommercialPreferenceError(
                "Commercial activation process identity is invalid"
            )
        process_ids = sorted(set(canonical_process_ids))
        if not process_ids:
            raise CommercialPreferenceError(
                "Commercial activation process identity is required"
            )

        with _ExclusiveFileLock(
            self.lock_path,
            owner=self._token_factory(),
        ):
            journal_before = self._read_optional(self.journal_path)
            journal = self._journal(journal_before)
            event = next(
                (
                    candidate
                    for candidate in reversed(journal.get("events") or [])
                    if isinstance(candidate, dict)
                    and candidate.get("application_id") == application_id
                ),
                None,
            )
            if not isinstance(event, dict):
                raise CommercialPreferenceError(
                    "Commercial activation receipt has no committed preference"
                )
            event_activation = self._activation_record(event.get("activation"))
            if event_activation != trusted_activation:
                raise CommercialPreferenceError(
                    "Commercial activation receipt does not match the committed preference"
                )

            prior = self._activation_receipt(
                event.get("activation_receipt"),
                application_id=application_id,
                activation=event_activation,
            )
            if (
                reset
                or prior is None
                or prior["canonical_process_ids"] != process_ids
            ):
                completed_stages: list[str] = []
            else:
                completed_stages = list(prior["completed_stages"])
            if stage not in completed_stages:
                completed_stages.append(stage)
            stage_order = ("restart", "static", "effect")
            completed_stages = [
                name for name in stage_order if name in completed_stages
            ]
            required_completion_stage = (
                "effect"
                if event_activation.get("compiled_animation") is not None
                else "static"
            )
            if complete and required_completion_stage not in completed_stages:
                raise CommercialPreferenceError(
                    "Commercial activation cannot complete before its final stage"
                )
            receipt = {
                "schema_version": 1,
                "application_id": application_id,
                "activation_digest": _sha256(
                    _canonical_bytes(event_activation)
                ),
                "canonical_process_ids": process_ids,
                "completed_stages": completed_stages,
                "complete": bool(complete),
                "updated_at": _iso(self._now()),
            }
            event["activation_receipt"] = receipt
            payload = _json_document(journal)
            try:
                self._transaction_writer(
                    drive_root=self.drive_root,
                    writes=[
                        {
                            "target_path": self.journal_path,
                            "expected_before": journal_before,
                            "payload": payload,
                        }
                    ],
                    audit_entry={
                        "action": "commercial_led_activation_receipt",
                        "scope": "led_blinky",
                        "application_id": application_id,
                        "stage": stage,
                        "complete": bool(complete),
                    },
                )
            except LEDTransactionError as exc:
                raise CommercialPreferenceError(str(exc)) from exc
            return deepcopy(receipt)

    @classmethod
    def _idempotency_result(
        cls,
        journal: Mapping[str, Any],
        *,
        idempotency_key: str,
        preview_id: str,
        preview_token: str,
        preview_digest: str,
        confirmation_token: str,
        cabinet_id: str,
    ) -> Optional[Dict[str, Any]]:
        record = next(
            (
                event
                for event in reversed(journal.get("events") or [])
                if isinstance(event, dict)
                and event.get("idempotency_key") == idempotency_key
            ),
            None,
        )
        if not isinstance(record, dict):
            return None
        if (
            record.get("preview_digest") != preview_digest
            or record.get("cabinet_id") != cabinet_id
        ):
            raise CommercialPreferenceError(
                "Idempotency key was already used for another commercial preference"
            )
        supplied_token_hashes = {
            "preview_id_hash": _sha256(preview_id.encode("utf-8")),
            "preview_token_hash": (
                _sha256(preview_token.encode("utf-8"))
                if isinstance(preview_token, str)
                else None
            ),
            "confirmation_token_hash": (
                _sha256(confirmation_token.encode("utf-8"))
                if isinstance(confirmation_token, str)
                else None
            ),
        }
        if any(
            record.get(key) != value
            for key, value in supplied_token_hashes.items()
        ):
            raise CommercialPreferenceError(
                "Idempotent commercial preference retry token does not match"
            )
        activation = cls._activation_record(record.get("activation"))
        application_id = record.get("application_id")
        if (
            not isinstance(application_id, str)
            or re.fullmatch(r"[0-9a-f]{64}", application_id) is None
        ):
            raise CommercialPreferenceError(
                "Committed commercial preference application id is invalid"
            )
        activation_receipt = cls._activation_receipt(
            record.get("activation_receipt"),
            application_id=application_id,
            activation=activation,
        )
        return {
            "schema_version": 1,
            "status": "already_applied",
            "application_id": application_id,
            "preview_digest": preview_digest,
            "preference_id": record.get("preference_id"),
            "scope": record.get("scope"),
            "activation": activation,
            "activation_receipt": activation_receipt,
            "compiled_animation": deepcopy(
                activation.get("compiled_animation")
            ),
            "targets": deepcopy(record.get("targets") or []),
            "applied_at": record.get("committed_at"),
        }

    def apply(
        self,
        preview_id: str,
        preview_token: str,
        preview_digest: str,
        confirmation_token: str,
        idempotency_key: str,
        cabinet_id: str,
    ) -> Dict[str, Any]:
        """Serialize the full commercial vendor-file transaction with Try."""

        try:
            with led_mutation_scope(
                self.drive_root,
                purpose="Commercial LEDBlinky publication",
            ):
                return self._apply_locked(
                    preview_id,
                    preview_token,
                    preview_digest,
                    confirmation_token,
                    idempotency_key,
                    cabinet_id,
                )
        except LEDMutationLockError as exc:
            raise CommercialPreferenceError(str(exc)) from exc

    def _apply_locked(
        self,
        preview_id: str,
        preview_token: str,
        preview_digest: str,
        confirmation_token: str,
        idempotency_key: str,
        cabinet_id: str,
    ) -> Dict[str, Any]:
        preview_id = _safe_text(preview_id, label="preview_id", max_length=200)
        preview_digest = _safe_text(
            preview_digest,
            label="preview_digest",
            max_length=128,
        )
        idempotency_key = _safe_identifier(
            idempotency_key,
            label="idempotency_key",
        )
        cabinet_id = _safe_identifier(cabinet_id, label="cabinet_id")
        lock_owner = self._token_factory()
        with _ExclusiveFileLock(self.lock_path, owner=lock_owner):
            if self.physical_try_guard_path.exists():
                raise CommercialPreferenceError(
                    "Commercial publication is refused while a physical Try "
                    "owns LEDBlinky"
                )
            registry_before, _current_registry = self._load_registry()
            journal_current_bytes = self._read_optional(self.journal_path)
            current_journal = self._journal(journal_current_bytes)
            idempotent = self._idempotency_result(
                current_journal,
                idempotency_key=idempotency_key,
                preview_id=preview_id,
                preview_token=preview_token,
                preview_digest=preview_digest,
                confirmation_token=confirmation_token,
                cabinet_id=cabinet_id,
            )
            if idempotent is not None:
                return idempotent

            preview = self._previews.get(preview_id)
            if preview is None:
                raise CommercialPreferenceError(
                    "Commercial preference preview is missing or expired"
                )
            if preview["expires_at"] <= self._now():
                self._previews.pop(preview_id, None)
                raise CommercialPreferenceError(
                    "Commercial preference preview is missing or expired"
                )
            if preview.get("cabinet_id") != cabinet_id:
                raise CommercialPreferenceError(
                    "Commercial preference preview belongs to another cabinet"
                )
            if preview.get("preview_digest") != preview_digest:
                raise CommercialPreferenceError(
                    "Commercial preference preview digest does not match"
                )
            if not self._token_matches(
                preview_token,
                preview["preview_token_hash"],
            ):
                raise CommercialPreferenceError(
                    "Commercial preference preview token does not match"
                )
            if not self._token_matches(
                confirmation_token,
                preview["confirmation_token_hash"],
            ):
                raise CommercialPreferenceError(
                    "Commercial preference confirmation token does not match"
                )

            for source in preview["source_files"]:
                try:
                    actual = Path(source["path"]).read_bytes()
                except OSError as exc:
                    raise CommercialPreferenceError(
                        "Commercial preference source disappeared after preview"
                    ) from exc
                if _sha256(actual) != source["sha256"]:
                    raise CommercialPreferenceError(
                        "Commercial preference source changed after preview"
                    )

            if journal_current_bytes != preview["journal_before"]:
                raise CommercialPreferenceError(
                    "Commercial preference journal changed after preview"
                )

            writes = [dict(item) for item in preview["writes"]]
            registry_write = next(
                (
                    item
                    for item in writes
                    if Path(item["target_path"]) == self.registry_path
                ),
                None,
            )
            if registry_write is None:
                raise CommercialPreferenceError(
                    "Commercial preference preview has no registry write"
                )
            if registry_before != registry_write["expected_before"]:
                raise CommercialPreferenceError(
                    "Commercial preference registry changed after preview"
                )
            application_id = _sha256(
                _canonical_bytes(
                    {
                        "idempotency_key": idempotency_key,
                        "preview_digest": preview_digest,
                        "cabinet_id": cabinet_id,
                    }
                )
            )
            applied_at = _iso(self._now())
            public_changes = self._public_changes(writes, self.drive_root)
            targets = [change["target"] for change in public_changes]
            journal = self._journal(preview["journal_before"])
            event = {
                "application_id": application_id,
                "preview_id_hash": _sha256(preview_id.encode("utf-8")),
                "preview_token_hash": preview["preview_token_hash"],
                "confirmation_token_hash": preview["confirmation_token_hash"],
                "status": "committed",
                "request_id": preview["request_id"],
                "cabinet_id": cabinet_id,
                "preference_id": preview["preference_id"],
                "scope": preview["scope"],
                "activation": deepcopy(preview["activation"]),
                "preview_digest": preview_digest,
                "idempotency_key": idempotency_key,
                "targets": targets,
                "committed_at": applied_at,
            }
            journal["events"] = [*(journal["events"][-499:]), event]
            writes.append(
                self._preview_write(
                    self.journal_path,
                    preview["journal_before"],
                    _json_document(journal),
                    kind="transaction_journal",
                )
            )

            transaction_writes = [
                {
                    "target_path": item["target_path"],
                    "expected_before": item["expected_before"],
                    "payload": item["payload"],
                }
                for item in writes
            ]
            try:
                transaction = self._transaction_writer(
                    drive_root=self.drive_root,
                    writes=transaction_writes,
                    audit_entry={
                        "action": "commercial_led_preference_apply",
                        "scope": "led_blinky",
                        "preference_id": preview["preference_id"],
                        "preference_scope": preview["scope"],
                        "preview_digest": preview_digest,
                        "application_id": application_id,
                        "cabinet_id": cabinet_id,
                    },
                )
            except LEDTransactionError as exc:
                raise CommercialPreferenceError(str(exc)) from exc
            self._previews.pop(preview_id, None)
            return {
                "schema_version": 1,
                "status": "applied",
                "application_id": application_id,
                "preview_digest": preview_digest,
                "preference_id": preview["preference_id"],
                "scope": preview["scope"],
                "activation": deepcopy(preview["activation"]),
                "compiled_animation": preview["compiled_animation"],
                "targets": transaction.get("targets", []),
                "backups": transaction.get("backups", {}),
                "readback_verified": transaction.get("readback_verified", False),
                "audit_log_written": transaction.get("audit_log_written", False),
                "applied_at": applied_at,
            }

    def _resolve_managed_animation(self, value: Any) -> Dict[str, str]:
        animation = _validated_compiled_animation(
            value,
            label="committed commercial preference animation",
        )
        if animation is None:
            raise CommercialPreferenceError(
                "Committed commercial preference has no managed animation"
            )
        filename = animation["filename"]
        expected_sha256 = animation["sha256"]
        relative_path = (self.GENERATED_LWA_RELATIVE / filename).as_posix()
        animation_path = (self.vendor_root / relative_path).resolve()
        try:
            animation_path.relative_to(self.vendor_root)
            animation_payload = animation_path.read_bytes()
        except (ValueError, OSError) as exc:
            raise CommercialPreferenceError(
                "Resolved managed animation is unavailable"
            ) from exc
        if _sha256(animation_payload) != expected_sha256:
            raise CommercialPreferenceError(
                "Resolved managed animation failed readback verification"
            )
        return {
            "filename": filename,
            "relative_path": relative_path,
            "sha256": expected_sha256,
        }

    def resolve_activation_animation(
        self,
        activation: Mapping[str, Any],
    ) -> Optional[Dict[str, str]]:
        trusted = self._activation_record(activation)
        if trusted["compiled_animation"] is None:
            return None
        return self._resolve_managed_animation(
            trusted["compiled_animation"]
        )

    def release_runtime_animation(self) -> Optional[Dict[str, str]]:
        """Record that no managed animation owns the boards any more.

        Stopping effects used to leave this record claiming the animation was
        still live, so status kept asserting an effect that had been stopped.
        Returns the animation that was released, or None if none was held.
        """
        return self._consume_active_runtime_animation()

    def mark_runtime_animation_owned(
        self,
        relative_path: str,
        sha256: str,
    ) -> Dict[str, str]:
        relative_path = str(relative_path or "").replace("\\", "/")
        sha256 = str(sha256 or "")
        if re.fullmatch(
            r"lwa/ArcadeAssistant/aa_[0-9a-f]{24}\.lwax",
            relative_path,
        ) is None or re.fullmatch(r"[0-9a-f]{64}", sha256) is None:
            raise CommercialPreferenceError(
                "Managed runtime animation ownership is invalid"
            )
        filename = Path(relative_path).name
        if filename != f"aa_{sha256[:24]}.lwax":
            raise CommercialPreferenceError(
                "Managed runtime animation ownership is invalid"
            )
        animation_path = (self.vendor_root / relative_path).resolve()
        try:
            animation_path.relative_to(self.vendor_root)
            animation_payload = animation_path.read_bytes()
        except (ValueError, OSError) as exc:
            raise CommercialPreferenceError(
                "Resolved managed animation is unavailable"
            ) from exc
        if _sha256(animation_payload) != sha256:
            raise CommercialPreferenceError(
                "Resolved managed animation failed readback verification"
            )
        active_animation = {
            "filename": filename,
            "relative_path": relative_path,
            "sha256": sha256,
        }
        self._set_active_runtime_animation(active_animation)
        return active_animation

    def _require_runtime_token(self, auth_token: str) -> None:
        expected_digest = self._runtime_auth_digest
        if expected_digest is None:
            _payload, registry = self._load_registry()
            expected_digest = registry.get("runtime_auth_digest")
        if expected_digest is None:
            raise CommercialPreferenceError(
                "Commercial preference runtime authentication is not configured"
            )
        if not self._token_matches(auth_token, expected_digest):
            raise CommercialPreferenceError(
                "Commercial preference runtime token does not match"
            )

    def runtime_game_start(
        self,
        game: str,
        system: str,
        auth_token: str,
    ) -> Dict[str, Any]:
        self._require_runtime_token(auth_token)
        game = _safe_text(game, label="game", max_length=200)
        system = _safe_text(system, label="system", max_length=200)
        _payload, registry = self._load_registry()
        preference = CommercialPreferenceRegistry.resolve_runtime(
            registry,
            game=game,
            system=system,
        )
        if preference is None:
            return {
                "schema_version": 1,
                "status": "no_preference",
                "game": game,
                "system": system,
                "hardware_action": None,
            }
        animation = _validated_compiled_animation(
            preference.get("compiled_animation"),
            label="resolved commercial preference animation",
        )
        if animation is None:
            return {
                "schema_version": 1,
                "status": "resolved",
                "game": game,
                "system": system,
                "preference_id": preference.get("preference_id"),
                "scope": preference.get("scope"),
                "animation_filename": None,
                "animation_relative_path": None,
                "animation_sha256": None,
                "hardware_action": None,
            }
        managed_animation = self._resolve_managed_animation(animation)
        return {
            "schema_version": 1,
            "status": "resolved",
            "game": game,
            "system": system,
            "preference_id": preference.get("preference_id"),
            "scope": preference.get("scope"),
            "animation_filename": managed_animation["filename"],
            "animation_relative_path": managed_animation["relative_path"],
            "animation_sha256": managed_animation["sha256"],
            "hardware_action": "play_managed_preference",
        }

    def runtime_game_quit(self, auth_token: str) -> Dict[str, Any]:
        self._require_runtime_token(auth_token)
        active_animation = self._consume_active_runtime_animation()
        return {
            "schema_version": 1,
            "status": "authorized",
            "animation_filename": (
                active_animation["filename"]
                if active_animation is not None
                else None
            ),
            "animation_relative_path": (
                active_animation["relative_path"]
                if active_animation is not None
                else None
            ),
            "animation_sha256": (
                active_animation["sha256"]
                if active_animation is not None
                else None
            ),
            "hardware_action": (
                "stop_managed_preference"
                if active_animation is not None
                else None
            ),
        }
