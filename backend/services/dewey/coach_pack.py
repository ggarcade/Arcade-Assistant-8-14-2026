"""Dewey Kit Coach curated profile loader.

Human Index:
- Loads the committed v1 Coach Pack JSON.
- Validates the small profile schema at runtime so bad data fails loudly.
- Matches runtime title/platform/ROM aliases to a tuned coach profile.
- Formats profile guidance as prompt context without copying source text.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

logger = logging.getLogger(__name__)

COACH_READY = "coach_ready"
GENERAL_ONLY = "general_only"
UNAVAILABLE = "unavailable"
COACH_LANE_LABELS = {
    "arcade_fighting": "Arcade Fighting Coach",
    "nes_classic": "NES Coach",
    "snes_classic": "SNES Coach",
    "genesis_classic": "Genesis Coach",
}

REQUIRED_PROFILE_FIELDS = {
    "coach_id",
    "title",
    "platform",
    "aliases",
    "rom_aliases",
    "core_objective",
    "fundamentals",
    "common_beginner_mistakes",
    "screen_cues",
    "safe_tips",
    "do_not_claim",
    "source_refs",
}
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_COACH_PACK_PATH = _PROJECT_ROOT / "backend" / "data" / "dewey_coach_pack_v1.json"


def default_coach_pack_path() -> Path:
    return _DEFAULT_COACH_PACK_PATH


def normalize_coach_key(value: Any) -> str:
    text = str(value or "").lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_platform_family(value: Any) -> str:
    key = normalize_coach_key(value)
    if key in {"arcade", "mame", "arcade mame", "arcade mame classics"}:
        return "arcade"
    if key in {"nes", "nintendo entertainment system", "famicom", "nintendo famicom"}:
        return "nes"
    if key in {"genesis", "sega genesis", "mega drive", "sega mega drive"}:
        return "genesis"
    if key in {
        "snes",
        "super nintendo",
        "super nintendo entertainment system",
        "super famicom",
        "nintendo super famicom",
    }:
        return "snes"
    return key


def _normalize_lane_key(value: Any) -> str:
    return normalize_coach_key(value).replace(" ", "_")


def _infer_coach_lane(raw_lane: Any, platform_family: str) -> Optional[str]:
    explicit_lane = _normalize_lane_key(raw_lane)
    if explicit_lane in COACH_LANE_LABELS:
        return explicit_lane
    if platform_family == "arcade":
        return "arcade_fighting"
    if platform_family == "nes":
        return "nes_classic"
    if platform_family == "snes":
        return "snes_classic"
    if platform_family == "genesis":
        return "genesis_classic"
    return None


def _as_nonempty_string(value: Any, field: str, coach_id: str) -> str:
    cleaned = str(value or "").strip()
    if not cleaned:
        raise ValueError(f"Coach profile {coach_id!r} has empty {field}")
    return cleaned


def _as_string_list(value: Any, field: str, coach_id: str, *, allow_empty: bool = False) -> List[str]:
    if not isinstance(value, list):
        raise ValueError(f"Coach profile {coach_id!r} field {field} must be a list")
    cleaned = [str(item or "").strip() for item in value if str(item or "").strip()]
    if not allow_empty and not cleaned:
        raise ValueError(f"Coach profile {coach_id!r} field {field} must not be empty")
    return cleaned


def _validate_profile(raw: Dict[str, Any]) -> Dict[str, Any]:
    coach_id = str(raw.get("coach_id") or "").strip() or "<unknown>"
    missing = sorted(field for field in REQUIRED_PROFILE_FIELDS if field not in raw)
    if missing:
        raise ValueError(f"Coach profile {coach_id!r} omitted fields: {missing}")

    profile = {
        "coach_id": _as_nonempty_string(raw.get("coach_id"), "coach_id", coach_id),
        "title": _as_nonempty_string(raw.get("title"), "title", coach_id),
        "platform": _as_nonempty_string(raw.get("platform"), "platform", coach_id),
        "aliases": _as_string_list(raw.get("aliases"), "aliases", coach_id, allow_empty=True),
        "rom_aliases": _as_string_list(raw.get("rom_aliases"), "rom_aliases", coach_id, allow_empty=True),
        "core_objective": _as_nonempty_string(raw.get("core_objective"), "core_objective", coach_id),
        "fundamentals": _as_string_list(raw.get("fundamentals"), "fundamentals", coach_id),
        "common_beginner_mistakes": _as_string_list(
            raw.get("common_beginner_mistakes"),
            "common_beginner_mistakes",
            coach_id,
        ),
        "screen_cues": _as_string_list(raw.get("screen_cues"), "screen_cues", coach_id),
        "safe_tips": _as_string_list(raw.get("safe_tips"), "safe_tips", coach_id),
        "do_not_claim": _as_string_list(raw.get("do_not_claim"), "do_not_claim", coach_id),
        "source_refs": _as_string_list(raw.get("source_refs"), "source_refs", coach_id),
    }
    profile["title_keys"] = _profile_title_keys(profile)
    profile["platform_family"] = normalize_platform_family(profile["platform"])
    profile["coach_lane"] = _infer_coach_lane(raw.get("coach_lane"), profile["platform_family"])
    profile["coach_label"] = COACH_LANE_LABELS.get(str(profile.get("coach_lane") or ""))
    return profile


def _profile_title_keys(profile: Dict[str, Any]) -> set[str]:
    values: list[Any] = [profile.get("title")]
    values.extend(profile.get("aliases") or [])
    values.extend(profile.get("rom_aliases") or [])
    return {normalize_coach_key(value) for value in values if normalize_coach_key(value)}


def load_coach_pack(path: Optional[Path] = None) -> Dict[str, Any]:
    coach_path = Path(path or _DEFAULT_COACH_PACK_PATH)
    try:
        raw = json.loads(coach_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        logger.error("panel=dewey coach_pack_missing path=%s", coach_path)
        raise
    except json.JSONDecodeError as exc:
        logger.error("panel=dewey coach_pack_invalid_json path=%s error=%s", coach_path, exc)
        raise ValueError(f"Dewey Coach Pack JSON is invalid: {exc}") from exc

    if not isinstance(raw, dict):
        raise ValueError("Dewey Coach Pack must be a JSON object")
    if raw.get("schema_version") != 1:
        raise ValueError(f"Unsupported Dewey Coach Pack schema_version: {raw.get('schema_version')!r}")
    games = raw.get("games")
    if not isinstance(games, list) or not games:
        raise ValueError("Dewey Coach Pack must include at least one game profile")

    profiles = []
    seen_ids: set[str] = set()
    for item in games:
        if not isinstance(item, dict):
            raise ValueError("Dewey Coach Pack game entries must be JSON objects")
        profile = _validate_profile(item)
        coach_id = str(profile["coach_id"])
        if coach_id in seen_ids:
            raise ValueError(f"Duplicate Dewey Coach Pack coach_id: {coach_id}")
        seen_ids.add(coach_id)
        profiles.append(profile)

    return {
        "schema_version": 1,
        "pack_id": str(raw.get("pack_id") or "").strip() or "dewey-kit-coach-v1",
        "profiles": profiles,
    }


def load_coach_profiles(path: Optional[Path] = None) -> List[Dict[str, Any]]:
    return load_coach_pack(path)["profiles"]


def find_coach_profile(
    title: Any,
    platform: Any = "",
    profiles: Optional[Iterable[Dict[str, Any]]] = None,
) -> Optional[Dict[str, Any]]:
    title_key = normalize_coach_key(title)
    if not title_key:
        return None

    runtime_platform = normalize_platform_family(platform)
    candidates = list(profiles) if profiles is not None else load_coach_profiles()
    matched = [
        profile
        for profile in candidates
        if title_key in (profile.get("title_keys") or _profile_title_keys(profile))
    ]
    if not matched:
        return None

    if runtime_platform:
        for profile in matched:
            if normalize_platform_family(profile.get("platform_family") or profile.get("platform")) == runtime_platform:
                return profile
        return None

    return matched[0] if len(matched) == 1 else None


def _format_bullets(values: Iterable[Any]) -> str:
    return "\n".join(f"- {str(value).strip()}" for value in values if str(value or "").strip())


def build_coach_profile_context(profile: Dict[str, Any]) -> str:
    return (
        "\n\n=== DEWEY COACH PACK PROFILE ===\n"
        f"Support level: {COACH_READY}\n"
        f"Coach ID: {profile.get('coach_id')}\n"
        f"Coach lane: {profile.get('coach_label') or profile.get('coach_lane') or 'Tuned Coach'}\n"
        f"Tuned title: {profile.get('title')}\n"
        f"Tuned platform: {profile.get('platform')}\n"
        f"Core objective: {profile.get('core_objective')}\n"
        "Fundamentals:\n"
        f"{_format_bullets(profile.get('fundamentals') or [])}\n"
        "Common beginner mistakes to watch for:\n"
        f"{_format_bullets(profile.get('common_beginner_mistakes') or [])}\n"
        "Screen cues Dewey should look for:\n"
        f"{_format_bullets(profile.get('screen_cues') or [])}\n"
        "Safe coaching tips:\n"
        f"{_format_bullets(profile.get('safe_tips') or [])}\n"
        "Do not claim:\n"
        f"{_format_bullets(profile.get('do_not_claim') or [])}\n"
        "Source-reference categories, not quoted source text:\n"
        f"{_format_bullets(profile.get('source_refs') or [])}\n"
        "Instruction: use this as tuned coaching knowledge only when it fits the visible screen or the player's question. "
        "Separate visible screen state from game knowledge, and never imply this profile covers unsupported games.\n"
        "=== END DEWEY COACH PACK PROFILE ===\n"
    )
