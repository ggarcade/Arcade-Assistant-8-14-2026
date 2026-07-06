# DEWEY v2.1 SEALED 2026-07-06 — ready for full duplication
"""Dedicated Dewey chat router using prompt files and Gemini proxy."""

from __future__ import annotations

import asyncio
import difflib
import html
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote
from urllib.request import Request as UrlRequest, urlopen

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
import structlog

from backend.constants.drive_root import get_drive_root, get_drive_root_or_none
from backend.services.dewey.context_assembler import ContextAssembler, dewey_artwork_facts
from backend.services.dewey.collection_trivia import resolve_collection_trivia
from backend.services.dewey.knowledge_retriever import DeweyKnowledgeRetriever
from backend.services.dewey.knowledge_store import (
    CATALOG_FILENAME,
    DeweyKnowledgeStore,
    default_knowledge_store_path,
    describe_game_media_flags,
)
from backend.services.drive_a_ai_client import SecureAIClient
from backend.services.dewey.trivia_generator import generate_collection_trivia
from backend.services.dewey_vision_service import (
    coach_describe_screen_result,
    describe_screen_result,
    identify_reference_image_result,
    verify_artwork_candidates,
    verify_artwork_request_candidates,
)
from backend.services import dewey_intent_classifier
from backend.services.policies import require_scope
from backend.services.runtime_state import get_fresh_runtime_game, get_runtime_game_record

DEWEY_MEDIA_TOOL = [
    {
        "name": "show_game_media",
        "description": "Call this to fetch artwork (box, screenshots, video snaps, etc.) from Dewey's custom 'Dewey Images Artwork' repository (see the DEWEY CUSTOM ARTWORK ARCHIVE block in your context for the platform list, item counts per platform, and sample media types). Supports obscure titles via fuzzy + alias matching on precomputed title_key. Provide exact platform from the list when known (strongly recommended for consoles - enables facts like 'I have 17 box arts for this'). Returns direct paths/URLs or empty if not found. Use the facts to be accurate about what you have.",
        "input_schema": {
            "type": "object",
            "properties": {
                "game_title": {
                    "type": "string",
                    "description": "The title (can be obscure, variant, or slightly misspelled). The resolver uses normalization, aliases, and fuzzy matching against the Dewey Images Artwork custom repository to find the best match. Always provide platform when known for accuracy."
                },
                "media_type": {
                    "type": "string",
                    "enum": [
                        "Arcade - Cabinet",
                        "Arcade - Marquee",
                        "Arcade - Control Panel",
                        "Arcade - Controls Information",
                        "Console Photo",
                        "Controller",
                        "Accessories",
                        "Screenshot - Gameplay",
                        "Screenshot - Game Title",
                        "Screenshot - Game Over",
                        "Screenshot - High Scores",
                        "Clear Logo",
                        "Box - Front",
                        "Fanart - Background",
                        "Advertisement Flyer - Front"
                    ],
                    "description": "The type of image to show. Use 'Console Photo' for console hardware appearance questions like 'show me an NES' or 'what did the console look like'. Use 'Controller' for console controller requests. Use 'Accessories' for named hardware accessories like Zapper, light gun, R.O.B., or Power Pad. Console retail box/packaging assets do not exist; answer honestly without calling this tool for those. Use 'Screenshot - Gameplay' for gameplay screenshots. Use 'Arcade - Cabinet' for arcade cabinets. Use 'Arcade - Marquee' for marquee/signage. Use 'Clear Logo' for game identity or logo. Use 'Box - Front' for game box/packaging art only. Use 'Fanart - Background' for atmospheric visuals. Use 'Advertisement Flyer - Front' for promotional art. Use 'Screenshot - Game Title' for title screens."
                },
                "platform": {
                    "type": "string",
                    "description": "The platform/console (use exact from registry like 'Nintendo Entertainment System' or 'NES'). Strongly recommended for console games and obscure titles - enables platform-scoped lookup in the custom Dewey artwork repo and 'I have X media types' facts."
                }
            },
            "required": ["game_title"]
        }
    }
]

logger = logging.getLogger(__name__)
context_logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/local/dewey", tags=["dewey-chat"])
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_DEWEY_SEARCH_IMAGE_CACHE: Dict[str, Optional[str]] = {}
_DEWEY_KNOWLEDGE_RETRIEVER_CACHE: Dict[str, tuple[Optional[float], DeweyKnowledgeRetriever]] = {}
_DEWEY_KNOWLEDGE_STORE_CACHE: Dict[str, tuple[Optional[float], DeweyKnowledgeStore]] = {}
_DEWEY_TEXT_VERIFICATION_CLARIFICATION = (
    "Double-checking my archive... I don't have a verified visual match for that exact request yet. "
    "Can you give me the platform or the specific artwork type?"
)
_TITLE_SAFETY_VERIFICATION_SOURCES = {
    "curated_alias",
    "speech_variant",
    "numbered_shorthand",
    "free_text_residue",
    "inherited_shorthand",
    "legacy_ambiguous",
}
_LOW_CONFIDENCE_SPEECH_TITLE_RE = re.compile(r"\b(?:tinkletink|tinkle\s+tale)\b", re.IGNORECASE)
_TWINKLE_TAIL_RE = re.compile(r"\btwinkle\s+tail\b", re.IGNORECASE)
_READY_RUMBLE_ALIAS_RE = re.compile(r"\bready\s+(?:2|to)\s+rumble\b", re.IGNORECASE)
_INCOMPLETE_PLATFORM_PHRASE_RE = re.compile(r"\b(?:from|on|for)(?:\s+(?:the\s+)?)?$", re.IGNORECASE)
_SONIC_ONE_RE = re.compile(r"\bsonic\s+(?:1|one)\b", re.IGNORECASE)
_GENESIS_PLATFORM_RE = re.compile(r"\b(?:sega\s+genesis|genesis|mega\s+drive)\b", re.IGNORECASE)
_MARIO_STRICT_ARCADE_RE = re.compile(r"\b(arcade|mame|vs\.?|versus|playchoice|playchoice-10|playchoice\s+10)\b", re.IGNORECASE)
_MARIO_STRICT_NES_RE = re.compile(r"\b(nes|famicom|nintendo entertainment system)\b", re.IGNORECASE)
_VAGUE_MARIO_TITLE_KEYS = {"mario", "super mario"}
_SPEECH_FILLER_TITLE_TOKENS = {
    "a",
    "an",
    "and",
    "of",
    "picture",
    "pictures",
    "please",
    "show",
    "showing",
    "some",
    "the",
    "uh",
    "um",
}
_GENERIC_MEDIA_SUBJECT_TITLE_KEYS = {
    "a",
    "arcade",
    "arcade cabinet",
    "arcade cabinets",
    "arcade game",
    "arcade games",
    "cabinet",
    "cabinets",
    "game",
    "games",
    "machine",
    "machines",
    "t",
}
_DEWEY_WIKI_ARTICLE_MAP = {
    "pac-man": "Pac-Man",
    "ms. pac-man": "Ms._Pac-Man",
    "donkey kong": "Donkey_Kong_(video_game)",
    "donkey kong jr.": "Donkey_Kong_Jr.",
    "space invaders": "Space_Invaders",
    "street fighter ii": "Street_Fighter_II",
    "mortal kombat": "Mortal_Kombat_(1992_video_game)",
    "double dragon": "Double_Dragon_(video_game)",
    "dragon's lair": "Dragon%27s_Lair",
    "q*bert": "Q*bert",
    "out run": "Out_Run",
    "after burner": "After_Burner_(video_game)",
    "r-type": "R-Type",
    "metal slug": "Metal_Slug_(video_game)",
    "punch-out!!": "Punch-Out!!_(arcade_game)",
    "tron": "Tron_(video_game)",
    "burger time": "BurgerTime",
    "spy hunter": "Spy_Hunter",
    "missile command": "Missile_Command",
    "crazy kong": "Crazy_Kong",
    "galaxian": "Galaxian",
    "galaga": "Galaga",
    "centipede": "Centipede_(video_game)",
    "defender": "Defender_(1981_video_game)",
    "robotron: 2084": "Robotron:_2084",
    "tempest": "Tempest_(video_game)",
    "joust": "Joust_(video_game)",
    "dig dug": "Dig_Dug",
    "frogger": "Frogger",
    "asteroids": "Asteroids_(video_game)",
    "battlezone": "Battlezone_(1980_video_game)",
    "golden axe": "Golden_Axe_(video_game)",
    "gauntlet": "Gauntlet_(1985_video_game)",
    "paperboy": "Paperboy_(video_game)",
    "1942": "1942_(video_game)",
}

# --- Dewey image index (loaded once, cached in memory) ---
_DEWEY_IMAGE_INDEX_PATH = _PROJECT_ROOT / "backend" / "data" / "dewey_image_index.json"
_DEWEY_PLATFORM_REGISTRY_PATH = _PROJECT_ROOT / "backend" / "data" / "dewey_platform_registry.json"
_DEWEY_PLATFORMS_PATH = _PROJECT_ROOT / "backend" / "data" / "dewey_platforms.json"
_DEWEY_IMAGE_INDEX_MTIME: Optional[float] = None
_DEWEY_PLATFORM_REGISTRY: Optional[Dict[str, Any]] = None
_DEWEY_PLATFORMS: Optional[Dict[str, Any]] = None
# Nested catalog for magical direct lookup: platform -> title_key -> media_type_key -> [stripped paths]
# Built from the detailed index at load time. This + platform registry (not-very-detailed)
# + intent map gives O(1) precise artwork location when user specifies console/platform.
_DEWEY_NESTED_CATALOG: Dict[str, Dict[str, Dict[str, List[str]]]] = {}

# Lightweight platform alias table loaded from data (not hardcoded).
# Populated from dewey_platforms.json emitted by the builder.
_PLATFORM_HINT_ALIASES: Dict[str, List[str]] = {}


def _load_platform_aliases():
    """Load platform aliases from dewey_platforms.json into the module dict."""
    global _PLATFORM_HINT_ALIASES
    try:
        with _DEWEY_PLATFORMS_PATH.open('r', encoding='utf-8') as h:
            data = json.load(h)
            plats_dict = data.get('platforms', {})
            if isinstance(plats_dict, dict):
                # new structure: dict keyed by folder
                plats = plats_dict
            else:
                # fallback for list structure
                plats = {p.get('folder',''): p for p in plats_dict if isinstance(plats_dict, list)}
    except Exception as exc:
        logger.warning("[Dewey] Could not load platform aliases from %s: %s", _DEWEY_PLATFORMS_PATH, exc)
        plats = {}
    _PLATFORM_HINT_ALIASES.clear()
    if isinstance(plats, dict):
        for folder, info in plats.items():
            aliases = info.get('aliases', []) if isinstance(info, dict) else []
            if folder:
                _PLATFORM_HINT_ALIASES[folder] = aliases
    else:
        for folder, info in plats.items():
            aliases = info.get('aliases', []) if isinstance(info, dict) else []
            if folder:
                _PLATFORM_HINT_ALIASES[folder] = aliases


_load_platform_aliases()  # load at import time (after its def)

_LIBRARY_ROOTS = (
    "Dewey Images Artwork for Arcade Assistant General Questions/",
    "LaunchBox/Images/",
    "LaunchBox/Videos/",
)
_MEDIA_TYPE_ALIASES = {
    "advertisement flyer front": "advertisement flyer front",
    "arcade cabinet": "arcade cabinet",
    "arcade control panel": "arcade control panel",
    "arcade controls information": "arcade controls information",
    "arcade marquee": "arcade marquee",
    "box": "box front",
    "box front": "box front",
    "box packaging": "box front",
    "cabinet": "arcade cabinet",
    "clear logo": "clear logo",
    "console": "console photo",
    "console photo": "console photo",
    "controller": "controller",
    "gamepad": "controller",
    "control pad": "controller",
    "control panel": "arcade control panel",
    "controls information": "arcade controls information",
    "default": "box front",
    "accessory": "accessories",
    "accessories": "accessories",
    "zapper": "accessories",
    "light gun": "accessories",
    "lightgun": "accessories",
    "rob": "accessories",
    "r o b": "accessories",
    "power pad": "accessories",
    "fanart": "fanart background",
    "fanart background": "fanart background",
    "flyer": "advertisement flyer front",
    "game over": "screenshot game over",
    "game title": "screenshot game title",
    "gameplay": "screenshot gameplay",
    "high scores": "screenshot high scores",
    "logo": "clear logo",
    "marquee": "arcade marquee",
    "screenshot": "screenshot gameplay",
    "screenshot game over": "screenshot game over",
    "screenshot game title": "screenshot game title",
    "screenshot gameplay": "screenshot gameplay",
    "screenshot high scores": "screenshot high scores",
    "clip": "video",
    "footage": "video",
    "gameplay video": "video",
    "snap": "video",
    "video": "video",
    "video snap": "video",
    "video - snap": "video",
}

# Lightweight table mapping common query intents / language about games (arcade or console)
# to the best media types to pull from the Dewey Images Artwork repository.
# This is one of the key "tables indexing those kinds of things" for making Dewey magical.
# Combined with the platform registry (not-very-detailed) and the detailed dewey_image_index.json,
# Dewey can intelligently choose visuals instead of guessing or claiming things are missing.
# WHY (per CODE_STANDARD): A stranger reading this must immediately understand
# what visual to serve for "what does it look like", "how does it play", "show the controls", etc.
# No hidden logic.
_MEDIA_INTENT_TO_MEDIA = {
    # "What does it look like" / overview queries
    "visual_overview": ["box front", "fanart background", "screenshot game title", "clear logo"],
    # Gameplay / motion / "how it plays"
    "gameplay": ["screenshot gameplay", "video", "video snap"],
    # Physical machine / cabinet feel (arcade heavy, but useful for some console hardware too)
    "cabinet": ["arcade cabinet", "box 3d"],
    # Controls and how to interact
    "controls": ["arcade control panel", "controls information"],
    # Identity / branding
    "logo": ["clear logo"],
    # Attract / title screen
    "title_screen": ["screenshot game title"],
    # Completion / high scores
    "high_scores": ["screenshot high scores"],
    # Promotional / flyer material
    "flyer": ["advertisement flyer front"],
    # Safe default when intent is unclear
    "default": ["box front", "screenshot gameplay"],
}

_VIDEO_ALTERNATE_IMAGE_TYPES = ("Screenshot - Gameplay", "Arcade - Cabinet")
_DEWEY_LLM_FIRST_TRUE_VALUES = {"1", "true", "yes", "on"}
_MOTION_GAMEPLAY_RE = re.compile(
    r"\b(gameplay|game\s*play|footage|clip|video|moving|how\s+(?:it|the\s+game)\s+plays?)\b",
    re.IGNORECASE,
)
_STILL_MEDIA_WORD_RE = re.compile(
    r"\b(screen\s*shots?|screenshots?|pictures?|images?|photos?|stills?)\b",
    re.IGNORECASE,
)
_TITLELESS_MEDIA_ASK_RE = re.compile(
    r"\b(show(?:\s+me)?|can\s+(?:you|i)\s+(?:show|see)|(?:i\s+)?(?:would\s+like|want|wanna|like)\s+to\s+see|display|pull\s+up|what\s+(?:does|did))\b"
    r".*\b(that|it|this|the\s+game|gameplay|video|snap|clip|footage|cabinet|screenshot|picture|image|photo)\b",
    re.IGNORECASE,
)


def _normalize_image_title(value: str) -> str:
    # Image-index resolver key contract; front-door text classification lives in dewey_intent_classifier.
    normalized = re.sub(r"[^a-z0-9\s]", " ", str(value or "").lower())
    return re.sub(r"\s+", " ", normalized).strip()


def _normalize_media_type_key(media_type: str) -> str:
    normalized = _normalize_image_title(media_type)
    return _MEDIA_TYPE_ALIASES.get(normalized, normalized)


_HARDWARE_MEDIA_TYPE_DISPLAY = {
    "console photo": "Console Photo",
    "controller": "Controller",
    "accessories": "Accessories",
}
_NES_ACCESSORY_TITLE_ALIASES = {
    "zapper": "nintendo entertainment system zapper",
    "nes zapper": "nintendo entertainment system zapper",
    "nintendo zapper": "nintendo entertainment system zapper",
    "nintendo entertainment system zapper": "nintendo entertainment system zapper",
    "light gun": "nintendo entertainment system zapper",
    "lightgun": "nintendo entertainment system zapper",
    "nes light gun": "nintendo entertainment system zapper",
    "rob": "nintendo entertainment system rob",
    "r o b": "nintendo entertainment system rob",
    "nes rob": "nintendo entertainment system rob",
    "nes r o b": "nintendo entertainment system rob",
    "nintendo rob": "nintendo entertainment system rob",
    "nintendo r o b": "nintendo entertainment system rob",
    "nintendo entertainment system rob": "nintendo entertainment system rob",
    "power pad": "nintendo entertainment system power pad",
    "nes power pad": "nintendo entertainment system power pad",
    "nintendo power pad": "nintendo entertainment system power pad",
    "nintendo entertainment system power pad": "nintendo entertainment system power pad",
}
_NES_ACCESSORY_PLATFORM = "Nintendo Entertainment System"


def _catalog_has_exact_media(canonical_platform: str, title_key: str, media_type_key: str) -> bool:
    if not canonical_platform or not title_key or not media_type_key:
        return False
    return bool(
        canonical_platform in _DEWEY_NESTED_CATALOG
        and title_key in _DEWEY_NESTED_CATALOG[canonical_platform]
        and media_type_key in _DEWEY_NESTED_CATALOG[canonical_platform][title_key]
    )


def _catalog_platforms_with_exact_media(title_key: str, media_type_key: str) -> List[str]:
    if not title_key or not media_type_key:
        return []
    return sorted(
        platform
        for platform, titles in _DEWEY_NESTED_CATALOG.items()
        if title_key in titles and media_type_key in titles[title_key]
    )


def _format_hardware_title_key(title_key: str) -> str:
    if title_key == "nintendo entertainment system rob":
        return "Nintendo Entertainment System R.O.B."
    return " ".join(part.capitalize() for part in str(title_key or "").split())


def _derive_exact_hardware_lookup(
    *,
    platform: str,
    title: str,
    media_type: str,
) -> Dict[str, str]:
    """Derive exact catalog title/platform for console hardware cells."""
    canonical_platform = _resolve_platform_hint_to_canonical(platform)
    media_type_key = _normalize_media_type_key(media_type)
    title_key = _normalize_image_title(title)
    display_media_type = _HARDWARE_MEDIA_TYPE_DISPLAY.get(media_type_key, media_type)

    if media_type_key == "console photo" and canonical_platform:
        # WHY(DEWEY-HARDWARE-01): console photos are cataloged as
        # "<platform> console"; looking up bare "NES" lets arcade marquees win.
        return {
            "title": f"{canonical_platform} Console",
            "platform": canonical_platform,
            "canonical_platform": canonical_platform,
            "media_type": display_media_type,
        }

    if media_type_key == "controller" and canonical_platform:
        # WHY(DEWEY-HARDWARE-01): controller photos follow the same hardware
        # title convention as console photos, not the game-title index.
        return {
            "title": f"{canonical_platform} Controller",
            "platform": canonical_platform,
            "canonical_platform": canonical_platform,
            "media_type": display_media_type,
        }

    if media_type_key != "accessories":
        return {
            "title": title,
            "platform": platform,
            "canonical_platform": canonical_platform,
            "media_type": media_type,
        }

    alias_title_key = _NES_ACCESSORY_TITLE_ALIASES.get(title_key, "")
    if not canonical_platform and alias_title_key:
        platforms = _catalog_platforms_with_exact_media(alias_title_key, "accessories")
        if platforms == [_NES_ACCESSORY_PLATFORM]:
            canonical_platform = _NES_ACCESSORY_PLATFORM

    if canonical_platform:
        candidate_title_keys = []
        if alias_title_key:
            candidate_title_keys.append(alias_title_key)
        if title_key:
            candidate_title_keys.append(title_key)
            platform_key = _normalize_image_title(canonical_platform)
            if not title_key.startswith(f"{platform_key} "):
                candidate_title_keys.append(f"{platform_key} {title_key}")

        for candidate_title_key in dict.fromkeys(candidate_title_keys):
            if _catalog_has_exact_media(canonical_platform, candidate_title_key, "accessories"):
                return {
                    "title": _format_hardware_title_key(candidate_title_key),
                    "platform": canonical_platform,
                    "canonical_platform": canonical_platform,
                    "media_type": display_media_type,
                }

    return {
        "title": title,
        "platform": platform,
        "canonical_platform": canonical_platform,
        "media_type": display_media_type,
    }


def _dewey_llm_first_enabled() -> bool:
    """Return whether Dewey should trust the LLM tool payload for final media."""
    return os.getenv("DEWEY_LLM_FIRST", "").strip().lower() in _DEWEY_LLM_FIRST_TRUE_VALUES


def _image_title_aliases(normalized_title: str) -> List[str]:
    aliases: List[str] = []
    without_trailing_number = re.sub(r"\s+\d{4}$", "", normalized_title or "").strip()
    if (
        without_trailing_number
        and len(without_trailing_number) >= 4
        and without_trailing_number != normalized_title
    ):
        aliases.append(without_trailing_number)
    compact = re.sub(r"\s+", "", normalized_title or "").strip()
    if compact and compact != normalized_title:
        aliases.append(compact)
    pacman_spaced = re.sub(r"\bpacman\b", "pac man", normalized_title or "").strip()
    if pacman_spaced and pacman_spaced != normalized_title:
        # WHY(DEWEY-MEDIA-LOOKUP-01): the rebuilt Dewey artwork index stores
        # Pac-Man title keys without punctuation, while speech/text often keeps
        # the visible "Pac-Man" spacing. Both forms must reach the same bucket.
        aliases.append(pacman_spaced)
    pacman_compact = re.sub(r"\bpac\s+man\b", "pacman", normalized_title or "").strip()
    if pacman_compact and pacman_compact != normalized_title:
        aliases.append(pacman_compact)
    return aliases


def _parse_dewey_image_index(raw_index: Any) -> Dict[tuple[str, str], List[str]]:
    if isinstance(raw_index, list):
        entries = raw_index
    elif isinstance(raw_index, dict) and isinstance(raw_index.get("entries"), list):
        entries = raw_index["entries"]
    else:
        logger.warning("[Dewey] Image index has unexpected shape: %s", type(raw_index).__name__)
        return {}

    index: Dict[tuple[str, str], List[str]] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        normalized_title = str(entry.get("title_key") or "").strip() or _normalize_image_title(str(entry.get("game_title") or ""))
        normalized_media_type = str(entry.get("image_type_key") or "").strip() or _normalize_media_type_key(str(entry.get("image_type") or ""))
        relative_path = str(entry.get("relative_path") or "").replace("\\", "/").strip()
        if not normalized_title or not normalized_media_type or not relative_path:
            continue
        key = (normalized_title, normalized_media_type)
        stripped_path = _strip_library_root(relative_path)
        bucket = index.setdefault(key, [])
        if stripped_path not in bucket:
            bucket.append(stripped_path)
    return index


def _load_dewey_image_index() -> Dict[tuple[str, str], List[str]]:
    global _DEWEY_IMAGE_INDEX_MTIME
    try:
        with _DEWEY_IMAGE_INDEX_PATH.open("r", encoding="utf-8") as handle:
            raw_index = json.load(handle)
        _DEWEY_IMAGE_INDEX_MTIME = _DEWEY_IMAGE_INDEX_PATH.stat().st_mtime
    except FileNotFoundError:
        _DEWEY_IMAGE_INDEX_MTIME = None
        logger.warning("[Dewey] Image index not found at %s", _DEWEY_IMAGE_INDEX_PATH)
        return {}
    except Exception as exc:
        logger.warning("[Dewey] Could not load image index: %s", exc)
        return {}

    # Smarter precomputed path: if the registry (generated at build time) contains
    # a ready nested_catalog, use it directly. This avoids re-parsing the huge flat
    # index at every startup / refresh.
    # WHY: Build-time precomputation is the efficient, correct place for grouping.
    # Runtime only falls back to _build if no prebuilt data (e.g. old index).
    reg = _load_dewey_platform_registry()
    prebuilt = reg.get("nested_catalog") if isinstance(reg, dict) else None
    if prebuilt and isinstance(prebuilt, dict) and prebuilt:
        global _DEWEY_NESTED_CATALOG
        _DEWEY_NESTED_CATALOG = {p: {t: {m: list(paths) for m, paths in types.items()} for t, types in titles.items()} for p, titles in prebuilt.items()}
    else:
        _build_dewey_nested_catalog(raw_index)
    return _parse_dewey_image_index(raw_index)


def _build_dewey_nested_catalog(raw_index: Any) -> None:
    """Build platform-first nested catalog from raw detailed index entries.

    WHY: Flat (title, type) lookup + string filter works but is not magical.
    With known platform (from user "on the NES" or registry), direct dict access
    is faster, exact, and prefers the Dewey artwork repo for consoles.
    This is the efficient design: two-tier tables (registry + detailed) + nested runtime structure.
    """
    global _DEWEY_NESTED_CATALOG
    _DEWEY_NESTED_CATALOG.clear()

    if isinstance(raw_index, list):
        entries = raw_index
    elif isinstance(raw_index, dict) and isinstance(raw_index.get("entries"), list):
        entries = raw_index["entries"]
    else:
        return

    for entry in entries:
        if not isinstance(entry, dict):
            continue
        platform = str(entry.get("platform") or "").strip()
        if not platform:
            continue
        title_key = str(entry.get("title_key") or "").strip() or _normalize_image_title(str(entry.get("game_title") or ""))
        media_key = str(entry.get("image_type_key") or "").strip() or _normalize_media_type_key(str(entry.get("image_type") or ""))
        rel = str(entry.get("relative_path") or "").replace("\\", "/").strip()
        if not title_key or not media_key or not rel:
            continue
        stripped = _strip_library_root(rel)
        # Prefer dewey_artwork source when present (the custom console/arcade repo)
        if platform not in _DEWEY_NESTED_CATALOG:
            _DEWEY_NESTED_CATALOG[platform] = {}
        if title_key not in _DEWEY_NESTED_CATALOG[platform]:
            _DEWEY_NESTED_CATALOG[platform][title_key] = {}
        bucket = _DEWEY_NESTED_CATALOG[platform][title_key].setdefault(media_key, [])
        if stripped not in bucket:
            bucket.append(stripped)


def _load_dewey_platform_registry() -> Dict[str, Any]:
    """Load the not-very-detailed platform registry (lightweight lookup table).

    This table is generated by tools/build_dewey_image_index.py from the
    actual contents of the Dewey Images Artwork for Arcade Assistant
    General Questions folder. It lists every platform folder that exists
    in Dewey's custom artwork repo + basic aliases.

    Combined with the very detailed dewey_image_index.json this gives
    a clean two-tier standardized way to locate artwork by user request.
    """
    global _DEWEY_PLATFORM_REGISTRY
    if _DEWEY_PLATFORM_REGISTRY is not None:
        return _DEWEY_PLATFORM_REGISTRY
    try:
        with _DEWEY_PLATFORM_REGISTRY_PATH.open("r", encoding="utf-8") as handle:
            _DEWEY_PLATFORM_REGISTRY = json.load(handle)
    except Exception as exc:
        logger.warning("[Dewey] Could not load platform registry at %s: %s", _DEWEY_PLATFORM_REGISTRY_PATH, exc)
        _DEWEY_PLATFORM_REGISTRY = {"platforms": []}
    return _DEWEY_PLATFORM_REGISTRY


def _load_dewey_platforms() -> Dict[str, Any]:
    """Load the lightweight dewey_platforms.json manifest (data-driven alias table).

    WHY: so the platform alias table is data, not code. Generated by builder.
    """
    global _DEWEY_PLATFORMS
    if _DEWEY_PLATFORMS is not None:
        return _DEWEY_PLATFORMS
    try:
        with _DEWEY_PLATFORMS_PATH.open("r", encoding="utf-8") as handle:
            _DEWEY_PLATFORMS = json.load(handle)
    except Exception as exc:
        logger.warning("[Dewey] Could not load dewey_platforms.json at %s: %s", _DEWEY_PLATFORMS_PATH, exc)
        _DEWEY_PLATFORMS = {"platforms": []}
    return _DEWEY_PLATFORMS


def _strip_library_root(rel: str) -> str:
    for root in _LIBRARY_ROOTS:
        if rel.startswith(root):
            return rel[len(root):]
    return rel


def _compile_dewey_image_title_patterns(
    index: Dict[tuple[str, str], List[str]],
) -> List[tuple[str, str, re.Pattern[str]]]:
    titles = sorted({title for title, _media_type in index.keys()}, key=len, reverse=True)
    patterns: List[tuple[str, str, re.Pattern[str]]] = []
    seen: set[str] = set()
    for title in titles:
        aliases = [title, *_image_title_aliases(title)]
        for alias in aliases:
            if not alias or alias in seen:
                continue
            seen.add(alias)
            patterns.append(
                (
                    alias,
                    title,
                    re.compile(rf"(?:^|\b){re.escape(alias)}(?:\b|$)"),
                )
            )
    # WHY(DEWEY-SEQUEL-01): numeral respellings ("street fighter 2" for the
    # catalog's "street fighter ii") run as a second pass so they only fill
    # spellings no real catalog title claimed above; real cross-numbered pairs
    # (mega man x vs mega man 10) are different games and keep their own names.
    for title in titles:
        for alias in dewey_intent_classifier.numeral_title_variants(title):
            if not alias or alias in seen:
                continue
            seen.add(alias)
            patterns.append(
                (
                    alias,
                    title,
                    re.compile(rf"(?:^|\b){re.escape(alias)}(?:\b|$)"),
                )
            )
    patterns.sort(key=lambda item: len(item[0]), reverse=True)
    return patterns


_DEWEY_IMAGE_INDEX = _load_dewey_image_index()
_DEWEY_IMAGE_TITLES = {title for title, _media_type in _DEWEY_IMAGE_INDEX.keys()}
_DEWEY_IMAGE_TITLE_PATTERNS = _compile_dewey_image_title_patterns(_DEWEY_IMAGE_INDEX)


def _ensure_dewey_image_index_fresh() -> None:
    global _DEWEY_IMAGE_INDEX, _DEWEY_IMAGE_TITLES, _DEWEY_IMAGE_TITLE_PATTERNS, _DEWEY_IMAGE_INDEX_MTIME
    try:
        current_mtime = _DEWEY_IMAGE_INDEX_PATH.stat().st_mtime
    except FileNotFoundError:
        current_mtime = None
    except Exception as exc:
        logger.warning("[Dewey] Could not stat image index: %s", exc)
        return

    if current_mtime == _DEWEY_IMAGE_INDEX_MTIME:
        return

    _DEWEY_IMAGE_INDEX = _load_dewey_image_index()
    _DEWEY_IMAGE_TITLES = {title for title, _media_type in _DEWEY_IMAGE_INDEX.keys()}
    _DEWEY_IMAGE_TITLE_PATTERNS = _compile_dewey_image_title_patterns(_DEWEY_IMAGE_INDEX)

_HARDWARE_ENTITY_DEFINITIONS = [
    {
        "title": "PlayChoice-10",
        "kind": "hardware",
        "aliases": [
            "playchoice",
            "playchoice 10",
            "playchoice10",
            "nintendo playchoice",
            "nintendo playchoice 10",
        ],
        "media_titles": ["PlayChoice-10"],
        "description": (
            "PlayChoice-10 is a Nintendo arcade cabinet/system that let operators run "
            "selectable NES-based games in an arcade cabinet."
        ),
        "suggestions": "PlayChoice-10, Nintendo VS. System, or Vs. Duck Hunt",
    },
    {
        "title": "Nintendo VS. System",
        "kind": "hardware",
        "aliases": [
            "nintendo vs",
            "nintendo vs system",
            "nintendo versus system",
            "vs system",
            "vs. system",
            "red tent",
            "nintendo red tent",
        ],
        "media_titles": ["Vs. Duck Hunt"],
        "description": (
            "Nintendo VS. System was Nintendo arcade hardware, including upright and "
            "cocktail/red-tent cabinet families."
        ),
        "suggestions": "Nintendo VS. System, red tent, or Vs. Duck Hunt",
    },
    {
        "title": "Vs. Duck Hunt",
        "kind": "hardware",
        "aliases": [
            "vs duck hunt",
            "vs. duck hunt",
            "duck hunt arcade",
            "arcade duck hunt",
            "nintendo arcade duck hunt",
            "nintendo duck hunt arcade",
        ],
        "media_titles": ["Vs. Duck Hunt"],
        "description": (
            "Duck Hunt is famous as an NES Zapper title, but Vs. Duck Hunt existed as "
            "a Nintendo VS. System arcade release and Duck Hunt was also associated "
            "with PlayChoice-10."
        ),
        "suggestions": "Vs. Duck Hunt, Nintendo VS. System, or PlayChoice-10",
    },
]

_DUCK_HUNT_ARCADE_ACCURACY_NOTE = {
    "label": "Duck Hunt accuracy rule",
    "text": (
        "Duck Hunt is famous as an NES Zapper title, but Nintendo did have arcade presence "
        "around it: Vs. Duck Hunt was a Nintendo VS. System arcade release, and Duck Hunt was "
        "also associated with PlayChoice-10. Do not say Nintendo had no arcade Duck Hunt at all."
    ),
}

_HARDWARE_ENTITY_PATTERNS = [
    (
        alias,
        entity,
        re.compile(rf"(?:^|\b){re.escape(_normalize_image_title(alias))}(?:\b|$)"),
    )
    for entity in _HARDWARE_ENTITY_DEFINITIONS
    for alias in entity["aliases"]
    if _normalize_image_title(alias)
]
_HARDWARE_ENTITY_PATTERNS.sort(key=lambda item: len(item[0]), reverse=True)

_prompt_cache: Dict[str, str] = {}
_knowledge_cache: Dict[str, str] = {}
_lb_game_cache: Optional[List[Dict[str, Any]]] = None
_lb_cache_loaded: bool = False
_lb_variant_cache: Optional[Dict[str, List[Dict[str, Any]]]] = None
_lb_variant_patterns: Optional[List[tuple[str, str, re.Pattern[str]]]] = None
_MAX_HISTORY_MESSAGES = 8
_DEFAULT_PREFERENCE_SUMMARY = "No saved preferences yet - ask quick follow-ups to learn their tastes."
_TRIVIA_DB_PATH = _PROJECT_ROOT / "frontend" / "src" / "panels" / "dewey" / "trivia" / "triviaDatabase.json"
# Gemini 2.5 Pro spends hidden reasoning tokens; 4096 is the proven visible-reply floor.
_DEWEY_CHAT_MAX_TOKENS = 4096
_DEWEY_CHAT_MIN_MAX_TOKENS = 128
_DEWEY_CHAT_MAX_MAX_TOKENS = 8192
# One retry gets extra headroom before falling back for the cabinet user.
_DEWEY_EMPTY_RETRY_MAX_TOKENS = 8192
_DEWEY_INTENT_MAX_TOKENS = 1024
_DEWEY_EMPTY_FALLBACK_REPLY = (
    "Sorry - I lost my train of thought for a second. "
    "Ask me that again and I'll give you the full rundown."
)
_DEWEY_CHAT_ERROR_DETAIL = "Dewey is having trouble right now - please try again."
# WHY(COACH-2): coaching is infrastructure-only until the knowledge pipeline is ready.
# This env var is the "switch" Greg referenced — set to false to disable coaching vision+grounding.
COACHING_ENABLED = os.getenv("AA_DEWEY_COACHING", "true").lower() not in {"0", "false", "no", "off"}
_DEWEY_COACH_FRESH_SECONDS_DEFAULT = 900
_STATIC_COLLECTION_FALLBACK = [
    {
        "id": "collection_static_001",
        "category": ["collection"],
        "difficulty": "easy",
        "question": "What term usually describes the first commercially released home version of a game?",
        "choices": ["Launch edition", "Original release", "Beta port", "Collector remix"],
        "correct_index": 1,
        "metadata": {"game_title": "Collection Fallback", "generated": False},
    },
    {
        "id": "collection_static_002",
        "category": ["collection"],
        "difficulty": "easy",
        "question": "Which metadata field tells you who created the game studio behind a title?",
        "choices": ["Developer", "Platform", "Region", "Playlist"],
        "correct_index": 0,
        "metadata": {"game_title": "Collection Fallback", "generated": False},
    },
    {
        "id": "collection_static_003",
        "category": ["collection"],
        "difficulty": "medium",
        "question": "If a game is listed under 'Fighting', what kind of genre tag is that?",
        "choices": ["Platform", "Genre", "Publisher", "Region"],
        "correct_index": 1,
        "metadata": {"game_title": "Collection Fallback", "generated": False},
    },
    {
        "id": "collection_static_004",
        "category": ["collection"],
        "difficulty": "medium",
        "question": "Which field is most useful for grouping a library by hardware family such as Genesis or SNES?",
        "choices": ["Developer", "Platform", "Publisher", "Release status"],
        "correct_index": 1,
        "metadata": {"game_title": "Collection Fallback", "generated": False},
    },
    {
        "id": "collection_static_005",
        "category": ["collection"],
        "difficulty": "hard",
        "question": "Which piece of metadata best helps identify when a game first arrived on the market?",
        "choices": ["Genre", "Release year", "Publisher region", "Cabinet ID"],
        "correct_index": 1,
        "metadata": {"game_title": "Collection Fallback", "generated": False},
    },
    {
        "id": "collection_static_006",
        "category": ["collection"],
        "difficulty": "easy",
        "question": "A title sorted under multiple hardware families is usually distinguished by which field first?",
        "choices": ["Platform", "Difficulty", "Cover art", "Play time"],
        "correct_index": 0,
        "metadata": {"game_title": "Collection Fallback", "generated": False},
    },
    {
        "id": "collection_static_007",
        "category": ["collection"],
        "difficulty": "medium",
        "question": "Which metadata field usually names the company that financed and distributed a game?",
        "choices": ["Publisher", "Genre", "Platform", "Playlist"],
        "correct_index": 0,
        "metadata": {"game_title": "Collection Fallback", "generated": False},
    },
    {
        "id": "collection_static_008",
        "category": ["collection"],
        "difficulty": "medium",
        "question": "What is the clearest way to separate a 1980s release from a 2000s release in a library list?",
        "choices": ["Release year", "Developer name", "Platform icon", "Sort title"],
        "correct_index": 0,
        "metadata": {"game_title": "Collection Fallback", "generated": False},
    },
    {
        "id": "collection_static_009",
        "category": ["collection"],
        "difficulty": "hard",
        "question": "If two versions of a game share a title, which field most reliably distinguishes the hardware-specific entry?",
        "choices": ["Genre", "Platform", "Difficulty", "Question count"],
        "correct_index": 1,
        "metadata": {"game_title": "Collection Fallback", "generated": False},
    },
    {
        "id": "collection_static_010",
        "category": ["collection"],
        "difficulty": "easy",
        "question": "Which library field helps group racers, shooters, and platformers into their gameplay families?",
        "choices": ["Genre", "Publisher", "Region", "Year imported"],
        "correct_index": 0,
        "metadata": {"game_title": "Collection Fallback", "generated": False},
    },
]


def _dewey_media_timing_enabled() -> bool:
    return os.getenv("DEWEY_MEDIA_TIMING", "").strip().lower() in {"1", "true", "yes", "on"}


def _log_dewey_media_timing(turn_id: str, phase: str, started_at: Optional[float] = None, **fields: Any) -> None:
    if not _dewey_media_timing_enabled():
        return
    elapsed_ms = None
    if started_at is not None:
        elapsed_ms = round((time.perf_counter() - started_at) * 1000)
    extra = " ".join(f"{key}={value}" for key, value in fields.items() if value is not None)
    logger.info(
        "[Dewey media timing] turn=%s phase=%s%s%s",
        turn_id,
        phase,
        f" elapsed_ms={elapsed_ms}" if elapsed_ms is not None else "",
        f" {extra}" if extra else "",
    )
_UNCERTAINTY_MARKERS: List[str] = [
    "i'm not sure",
    "i don't know",
    "i cannot confirm",
    "i'm uncertain",
    "i don't have information",
    "i cannot verify",
    "my knowledge may be",
    "i'm not certain",
    "i may be wrong",
    "you may want to verify",
    "i don't have specific",
    "i lack information",
]



def _get_lb_games() -> List[Dict[str, Any]]:
    """Load and cache launchbox_games.json on first call."""
    global _lb_game_cache, _lb_cache_loaded
    if _lb_cache_loaded:
        return _lb_game_cache or []
    _lb_cache_loaded = True
    try:
        cache_path = _launchbox_cache_path()
        if not cache_path or not cache_path.exists():
            return []
        with open(cache_path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        _lb_game_cache = raw if isinstance(raw, list) else []
    except Exception as exc:
        logger.warning("[Dewey] Could not load LaunchBox game cache: %s", exc)
        _lb_game_cache = []
    return _lb_game_cache or []


def _normalize_variant_key(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", str(value or "").lower())).strip()


def _platform_priority(platform: str) -> int:
    normalized = _normalize_variant_key(platform)
    if normalized == "arcade mame":
        return 500
    if normalized == "arcade":
        return 450
    if normalized == "daphne":
        return 400
    if "mame" in normalized:
        return 350
    return 100


def _load_variant_catalog() -> tuple[Dict[str, List[Dict[str, Any]]], List[tuple[str, str, re.Pattern[str]]]]:
    global _lb_variant_cache, _lb_variant_patterns
    if _lb_variant_cache is not None and _lb_variant_patterns is not None:
        return _lb_variant_cache, _lb_variant_patterns

    catalog: Dict[str, List[Dict[str, Any]]] = {}
    patterns: List[tuple[str, str, re.Pattern[str]]] = []
    for game in _load_launchbox_games():
        title = str(game.get("title") or "").strip()
        platform = str(game.get("platform") or "").strip()
        normalized_title = _normalize_variant_key(title)
        if not title or not platform or not normalized_title:
            continue

        variants = catalog.setdefault(normalized_title, [])
        duplicate = any(
            _normalize_variant_key(item.get("platform", "")) == _normalize_variant_key(platform)
            for item in variants
        )
        if duplicate:
            continue

        variants.append(
            {
                "title": title,
                "platform": platform,
                "developer": str(game.get("developer") or "").strip(),
                "publisher": str(game.get("publisher") or "").strip(),
                "genre": str(game.get("genre") or "").strip(),
                "release_year": game.get("release_year") or game.get("year"),
            }
        )

    for normalized_title, variants in catalog.items():
        variants.sort(
            key=lambda item: (
                -_platform_priority(str(item.get("platform") or "")),
                str(item.get("platform") or ""),
            )
        )
        display_title = str(variants[0].get("title") or "").strip()
        escaped = re.escape(normalized_title)
        patterns.append((normalized_title, display_title, re.compile(rf"(?:^|\b){escaped}(?:\b|$)")))

    patterns.sort(key=lambda item: len(item[0]), reverse=True)
    _lb_variant_cache = catalog
    _lb_variant_patterns = patterns
    return catalog, patterns


def _detect_preferred_platform(message: str) -> str:
    normalized_message = _normalize_variant_key(message)
    if not normalized_message:
        return ""

    best_platform = ""
    best_score = -1
    for platform, aliases in _PLATFORM_HINT_ALIASES.items():
        for alias in aliases:
            normalized_alias = _normalize_variant_key(alias)
            if not normalized_alias:
                continue
            if re.search(rf"(?:^|\b){re.escape(normalized_alias)}(?:\b|$)", normalized_message):
                score = len(normalized_alias.split()) * 100 + _platform_priority(platform)
                if score > best_score:
                    best_platform = platform
                    best_score = score
    return best_platform


def _select_variant_for_platform(variants: List[Dict[str, Any]], preferred_platform: str) -> Optional[Dict[str, Any]]:
    preferred_key = _normalize_variant_key(preferred_platform)
    if not preferred_key:
        return None

    for variant in variants:
        platform = str(variant.get("platform") or "")
        platform_key = _normalize_variant_key(platform)
        if platform_key == preferred_key or preferred_key in platform_key or platform_key in preferred_key:
            return variant
    return None


def _resolve_platform_hint_to_canonical(platform_hint: str) -> str:
    """Resolve user input ('nes', 'Nintendo', 'snes') to the exact folder name
    used inside the Dewey Images Artwork repository.

    Uses:
    - The not-very-detailed platform registry (generated from actual folder scan)
    - The in-code alias table

    WHY: This is the standardized bridge between what a human says and the
    platform folder that appears in the detailed dewey_image_index paths.
    """
    if not platform_hint:
        return ""
    hkey = _normalize_variant_key(platform_hint)
    if not hkey:
        return platform_hint

    reg = _load_dewey_platform_registry()
    discovered = {p["folder"] for p in reg.get("platforms", [])}

    # Check discovered folders from the actual artwork repo first (authoritative)
    for folder in discovered:
        if _normalize_variant_key(folder) == hkey:
            return folder

    if hkey in {"arcade mame", "mame"} and "Arcade" in discovered:
        # WHY(DEWEY-MEDIA-LOOKUP-02): LaunchBox/runtime still says
        # "Arcade MAME", but the rebuilt Dewey artwork folder is "Arcade".
        # Media lookup must bridge the legacy launch platform to the asset root.
        return "Arcade"

    # Then the alias table (covers more common speech)
    for canonical in _PLATFORM_HINT_ALIASES:
        if _normalize_variant_key(canonical) == hkey:
            return canonical
    for canonical, aliases in _PLATFORM_HINT_ALIASES.items():
        for alias in aliases:
            if _normalize_variant_key(alias) == hkey:
                return canonical

    # Last resort: maybe the user used a folder name directly
    return platform_hint


def _filter_dewey_paths_by_platform(paths: List[str], platform_hint: str) -> List[str]:
    """Standardized platform-aware locator for Dewey Images Artwork repository.

    The detailed catalog is dewey_image_index.json (per-artwork platform + path).
    This lightweight filter uses the alias table (_PLATFORM_HINT_ALIASES) as the
    'not very detailed' lookup table.

    - Resolves user-friendly names ('nes', 'snes') to the exact top-level folder.
    - Filters the detailed per-title bucket to the matching platform folder.
    - Arcade cabinets were solved with special 'Arcade - *' image_type_keys.
      This repeats the pattern for all consoles by adding strong platform filtering.
    """
    if not platform_hint or not paths:
        return paths

    canonical = _resolve_platform_hint_to_canonical(platform_hint)
    ph_key = _normalize_variant_key(canonical or platform_hint)
    if not ph_key:
        return paths

    matched: List[str] = []
    for p in paths:
        # Stripped paths start with the platform folder name
        # e.g. Nintendo Entertainment System/Box - Front/...
        seg = p.split("/")[0] if "/" in p else (p.split("\\")[0] if "\\" in p else p)
        seg_key = _normalize_variant_key(seg)
        if seg_key == ph_key or ph_key == seg_key:
            matched.append(p)

    # Only return filtered if we got matches; otherwise fall back so behavior is unchanged when no platform given
    return matched if matched else paths


def _find_variant_title(message: str) -> tuple[str, List[Dict[str, Any]]]:
    catalog, patterns = _load_variant_catalog()
    normalized_message = _normalize_variant_key(message)
    if not normalized_message:
        return "", []

    for normalized_title, _, pattern in patterns:
        if pattern.search(normalized_message):
            return normalized_title, catalog.get(normalized_title, [])
    return "", []


_ACTIVE_SUBJECT_MEDIA_SUFFIX_RE = re.compile(
    r"\s+(cabinet|screenshots?|gameplay screenshots?|gameplay screenshot|title screen|control panel|controls information|marquee|logo|box art|advertisement flyer|flyer|fanart)$",
    re.IGNORECASE,
)


def _strip_active_subject_media_suffix(title: str) -> str:
    cleaned = re.sub(r"\s+", " ", str(title or "")).strip()
    if not cleaned:
        return ""
    return _ACTIVE_SUBJECT_MEDIA_SUFFIX_RE.sub("", cleaned).strip() or cleaned


def _title_is_generic_media_subject(title: str) -> bool:
    normalized = _normalize_image_title(title)
    if not normalized or normalized in _GENERIC_MEDIA_SUBJECT_TITLE_KEYS:
        return True
    tokens = [token for token in normalized.split() if token]
    return bool(tokens) and all(token in _GENERIC_MEDIA_SUBJECT_TITLE_KEYS for token in tokens)


def _normalize_active_subject(active_subject: Optional["DeweyActiveSubject"]) -> Dict[str, str]:
    if active_subject is None:
        return {"title": "", "platform": "", "visual_intent": ""}

    if isinstance(active_subject, dict):
        title = _strip_active_subject_media_suffix(str(active_subject.get("title") or ""))
        return {
            "title": "" if _title_is_generic_media_subject(title) else title,
            "platform": str(active_subject.get("platform") or "").strip(),
            "visual_intent": str(active_subject.get("visual_intent") or active_subject.get("visualIntent") or "").strip(),
        }

    title = _strip_active_subject_media_suffix(str(active_subject.title or ""))
    return {
        "title": "" if _title_is_generic_media_subject(title) else title,
        "platform": str(active_subject.platform or "").strip(),
        "visual_intent": str(active_subject.visual_intent or "").strip(),
    }


def _build_active_subject_context(active_subject: Optional["DeweyActiveSubject"]) -> str:
    normalized = _normalize_active_subject(active_subject)
    title = normalized["title"]
    platform = normalized["platform"]
    visual_intent = normalized["visual_intent"]
    if not title and not platform and not visual_intent:
        return ""

    lines = ["\n\n=== ACTIVE SUBJECT ==="]
    if title:
        lines.append(f"Active game from conversation state: {title}")
    if platform:
        lines.append(f"Active platform from conversation state: {platform}")
    if visual_intent:
        lines.append(f"Active visual intent from conversation state: {visual_intent}")
    lines.append(
        "Use this as the default referent for short follow-up questions unless the user clearly switches to a different game or platform."
    )
    lines.append("=== END ACTIVE SUBJECT ===\n")
    return "\n".join(lines)


def _build_variant_context(
    user_message: str,
    history: List["DeweyChatTurn"],
    active_subject: Optional["DeweyActiveSubject"] = None,
) -> str:
    normalized_title, variants = _find_variant_title(user_message)
    normalized_active_subject = _normalize_active_subject(active_subject)

    if not variants and normalized_active_subject["title"]:
        catalog, _ = _load_variant_catalog()
        normalized_title = _normalize_variant_key(normalized_active_subject["title"])
        variants = catalog.get(normalized_title, [])

    if not variants:
        for turn in reversed((history or [])[-_MAX_HISTORY_MESSAGES:]):
            prior_text = _html_to_plain_text(turn.content if turn.content is not None else (turn.text or ""))
            normalized_title, variants = _find_variant_title(prior_text)
            if variants:
                break

    if not variants or len(variants) < 2:
        return ""

    preferred_platform = _detect_preferred_platform(user_message)
    if not preferred_platform:
        preferred_platform = normalized_active_subject["platform"]
    preferred_variant = _select_variant_for_platform(variants, preferred_platform) if preferred_platform else None
    if preferred_variant is None:
        preferred_variant = variants[0]
        preferred_platform = str(preferred_variant.get("platform") or "")

    title_label = str(preferred_variant.get("title") or variants[0].get("title") or "").strip()
    available_platforms = ", ".join(str(variant.get("platform") or "").strip() for variant in variants if variant.get("platform"))

    return (
        "\n\n=== VARIANT CONTEXT ===\n"
        f"Detected multi-platform title: {title_label}\n"
        f"Preferred variant for this request: {preferred_platform}\n"
        f"Available variants in the library: {available_platforms}\n"
        "Treat the preferred variant as the active game for this response. "
        "Only discuss another version if the user explicitly asks to compare versions.\n"
        "=== END VARIANT CONTEXT ===\n"
    )


def _resolve_local_image(
    game_title: str,
    media_type: str = "default"
) -> Optional[str]:
    """
    Look up game art in the pre-built image index and return
    a single gateway URL or None.
    """
    if not game_title or game_title.lower() in (
        "null", "none", "", "unknown"
    ):
        return None

    images = _resolve_local_images(game_title, media_type, limit=1)
    return images[0] if images else None


def _resolve_primary_image_title_key(game_title: str) -> str:
    """Resolve the first-pass image-index title key before knowledge disambiguation."""
    normalized_title = _normalize_image_title(game_title)
    if not normalized_title:
        return ""
    if normalized_title in _DEWEY_IMAGE_TITLES:
        return normalized_title
    for alias, title, pattern in _DEWEY_IMAGE_TITLE_PATTERNS:
        if alias == normalized_title or pattern.search(normalized_title):
            return title
    return normalized_title


def _resolve_dewey_image_title(
    game_title: str,
    media_request: Optional[Dict[str, Any]] = None,
) -> str:
    _ensure_dewey_image_index_fresh()
    resolved_title_key = _resolve_primary_image_title_key(game_title)
    if not resolved_title_key:
        return ""
    # WHY(DEWEY-DECIMAL-03): legacy fallback keeps the indexed title cell it found.
    # Wrong media subjects must be fixed by alias/platform data or the exact LLM path.
    return resolved_title_key


def _make_local_image_url(relative_path: str) -> str:
    return f"http://127.0.0.1:8787/api/launchbox/image/{quote(relative_path, safe='/')}"


def _make_local_video_url(relative_path: str) -> str:
    # Gateway buildVideoUrl encodes each path segment with encodeURIComponent.
    normalized_path = str(relative_path or "").replace("\\", "/").strip("/")
    if normalized_path.startswith("LaunchBox/Videos/"):
        normalized_path = normalized_path[len("LaunchBox/Videos/"):]
    encoded_segments = [
        quote(segment, safe="")
        for segment in normalized_path.split("/")
        if segment
    ]
    return f"/api/launchbox/video/{'/'.join(encoded_segments)}"


def _platform_alias_keys_for_canonical(canonical_platform: str) -> set[str]:
    canonical_key = _normalize_variant_key(canonical_platform)
    keys = {canonical_key} if canonical_key else set()
    aliases = _PLATFORM_HINT_ALIASES.get(canonical_platform) or _PLATFORM_HINT_ALIASES.get(canonical_key) or []
    for alias in aliases:
        alias_key = _normalize_variant_key(alias)
        if alias_key:
            keys.add(alias_key)
    return keys


def _title_names_platform(title: str, canonical_platform: str) -> bool:
    title_key = _normalize_variant_key(title)
    if not title_key or not canonical_platform:
        return False
    platform_keys = _platform_alias_keys_for_canonical(canonical_platform)
    console_keys = {f"{key} console" for key in platform_keys if key}
    return title_key in platform_keys or title_key in console_keys


def _resolved_platform_is_cataloged(raw_value: str, resolved_platform: str) -> bool:
    if not resolved_platform:
        return False
    if resolved_platform in _DEWEY_NESTED_CATALOG:
        return True
    return _normalize_variant_key(raw_value) != _normalize_variant_key(resolved_platform)


def _coerce_llm_exact_media_request(raw_request: Dict[str, Any]) -> Dict[str, str]:
    """Canonicalize the LLM media payload before exact catalog lookup."""
    _ensure_dewey_image_index_fresh()
    title = str(
        raw_request.get("game_title")
        or raw_request.get("title")
        or raw_request.get("rawTitle")
        or ""
    ).strip()
    platform = str(
        raw_request.get("platform")
        or raw_request.get("preferred_platform")
        or raw_request.get("platform_hint")
        or raw_request.get("platformHint")
        or ""
    ).strip()
    media_type = str(
        raw_request.get("media_type")
        or raw_request.get("mediaType")
        or "default"
    ).strip() or "default"

    resolved_platform = _resolve_platform_hint_to_canonical(platform)
    canonical_platform = resolved_platform if _resolved_platform_is_cataloged(platform, resolved_platform) else ""
    if not canonical_platform and title:
        resolved_title_platform = _resolve_platform_hint_to_canonical(title)
        if _resolved_platform_is_cataloged(title, resolved_title_platform):
            canonical_platform = resolved_title_platform

    raw_media_type_key = _normalize_image_title(media_type)
    media_type_key = _normalize_media_type_key(media_type)
    derived = _derive_exact_hardware_lookup(
        platform=canonical_platform or platform,
        title=title,
        media_type=media_type,
    )
    if media_type_key in _HARDWARE_MEDIA_TYPE_DISPLAY:
        return {
            "title": derived["title"],
            "platform": derived["platform"] or platform,
            "canonical_platform": derived["canonical_platform"],
            "media_type": derived["media_type"],
        }

    platform_title = _title_names_platform(title, canonical_platform)
    console_visual_media_keys = {"console photo", "default", "screenshot gameplay", "arcade cabinet"}
    vague_console_media_keys = {"", "any", "default", "visual", "image", "photo", "picture"}
    if (
        media_type_key == "console photo"
        or (
            platform_title
            and (
                raw_media_type_key in vague_console_media_keys
                or media_type_key in console_visual_media_keys
            )
        )
    ):
        # WHY(DEWEY-DECIMAL-01): console hardware photos are indexed as
        # "<platform> console", not as a game title, so exact lookup must use
        # that public catalog cell instead of letting "NES" collide with arcade media.
        title = f"{canonical_platform} Console" if canonical_platform else title
        media_type = "Console Photo"

    return {
        "title": title,
        "platform": platform,
        "canonical_platform": canonical_platform,
        "media_type": media_type,
    }


def _source_tree_for_dewey_path(path: str) -> str:
    normalized = str(path or "").replace("\\", "/")
    if normalized.startswith("LaunchBox/Videos/"):
        return "launchbox_videos"
    if normalized.startswith("LaunchBox/Images/"):
        return "launchbox_images"
    return "dewey_artwork"


def _media_item_from_dewey_path(path: str, title: str, platform: str, media_type: str) -> Dict[str, Any]:
    normalized_path = str(path or "").replace("\\", "/").strip("/")
    segments = [segment for segment in normalized_path.split("/") if segment]
    filename = segments[-1] if segments else ""
    media_type_key = _normalize_media_type_key(media_type)
    is_video = media_type_key == "video" or re.search(r"\.(mp4|webm|mkv|avi)$", filename, re.IGNORECASE)
    source_tree = _source_tree_for_dewey_path(normalized_path)
    item: Dict[str, Any] = {
        "kind": "video" if is_video else "image",
        "type": "Gameplay Video" if is_video else media_type,
        "mediaType": "video" if is_video else media_type,
        "folder": "Video - Snap" if is_video else media_type,
        "title": _format_media_title(title),
        "gameTitle": _format_media_title(title),
        "platform": platform,
        "filename": filename,
        "path": normalized_path,
        "source": "local",
        "sourceTree": source_tree,
        "source_tree": source_tree,
        "sourceLabel": "local Dewey artwork" if source_tree == "dewey_artwork" else "local LaunchBox media",
    }
    if is_video:
        item["url"] = _make_local_video_url(normalized_path)
        item["videoUrl"] = item["url"]
    else:
        item["url"] = _make_local_image_url(normalized_path)
        item["imageUrl"] = item["url"]
        item["thumbnail"] = item["url"]
    return item


def _resolve_llm_first_media_request(
    raw_request: Dict[str, Any],
    limit: int = 6,
) -> Dict[str, Any]:
    coerced = _coerce_llm_exact_media_request(raw_request)
    title = coerced["title"]
    canonical_platform = coerced["canonical_platform"]
    media_type = coerced["media_type"]
    if canonical_platform:
        catalog_result = get_dewey_artwork_paths(
            canonical_platform,
            title,
            media_type,
            exact_only=True,
        )
    else:
        catalog_result = {
            "paths": [],
            "facts": {},
            "status": "missing_platform",
            "canonical_platform": "",
            "requested_title_key": _normalize_image_title(title),
            "matched_title_key": "",
            "requested_media_type_key": _normalize_media_type_key(media_type),
            "platforms_available": [],
        }
    items = [
        _media_item_from_dewey_path(path, title, canonical_platform, media_type)
        for path in catalog_result.get("paths", [])[:max(1, limit)]
    ]
    images = [item for item in items if item.get("kind") != "video"]
    videos = [item for item in items if item.get("kind") == "video"]
    status = "hit" if items else str(catalog_result.get("status") or "miss")
    llm_media_request = {
        "title": title,
        "platform": coerced["platform"],
        "media_type": media_type,
        "canonical_platform": canonical_platform,
        "status": status,
        "catalogStatus": status,
        "exact_only": True,
        "matched_title_key": catalog_result.get("matched_title_key") or "",
        "requested_title_key": catalog_result.get("requested_title_key") or "",
        "requested_media_type_key": catalog_result.get("requested_media_type_key") or "",
        "platforms_available": catalog_result.get("platforms_available") or [],
    }
    return {
        "gallery_images": [item["url"] for item in images],
        "gallery_media": items,
        "status": status,
        "local_alternate_used": False,
        "dewey_source_preference": "dewey_artwork" if items else None,
        "dewey_media_facts": catalog_result.get("facts") or {},
        "llm_media_request": llm_media_request,
    }


def _get_dewey_platform_media_facts(canon_platform: str, title_key: Optional[str] = None) -> dict:
    """Return facts about what media we have for a platform (and optionally specific title) from the precomputed nested catalog.

    Example: {'box front': 12, 'screenshot gameplay': 7, 'total': 45, 'source': 'dewey_artwork'}

    WHY: Bakes 'I have X for this platform' knowledge directly into the resolution flow.
    Used to:
    - Only select/offer media types that actually exist in the custom Dewey Images Artwork repo for consoles.
    - Allow smarter defaults (intersect intent map with real availability).
    - Surface facts in responses/context so Dewey can accurately say what it has without hallucinating.
    - Reinforce source preference: these facts come only from dewey_artwork entries.
    """
    facts: dict = {}
    if not canon_platform or canon_platform not in _DEWEY_NESTED_CATALOG:
        return facts
    plat = _DEWEY_NESTED_CATALOG[canon_platform]
    total = 0
    if title_key and title_key in plat:
        for m, paths in plat[title_key].items():
            facts[m] = len(paths)
            total += len(paths)
    else:
        # whole platform
        for t, mtypes in plat.items():
            for m, paths in mtypes.items():
                facts[m] = facts.get(m, 0) + len(paths)
                total += len(paths)
    facts["total"] = total
    facts["source"] = "dewey_artwork"
    return facts


def _fuzzy_find_title_key(query: str, candidates: list[str], cutoff: float = 0.65, n: int = 1) -> list[str]:
    """Fuzzy match for obscure titles using difflib. Returns up to n close matches.

    WHY: For obscure or slightly misspelled/variant titles in the custom Dewey artwork repo,
    exact + alias may miss. Returns top close-match candidates so Gemini can present
    "closest I have is X, Y, or Z – which one?" for obscure titles.
    """
    if not query or not candidates:
        return []
    q = _normalize_image_title(query)
    # get_close_matches returns best first
    matches = difflib.get_close_matches(q, candidates, n=n, cutoff=cutoff)
    if matches:
        return matches
    # Fallback: manual top n by ratio
    scored = sorted(
        [(c, difflib.SequenceMatcher(None, q, c).ratio()) for c in candidates],
        key=lambda x: x[1], reverse=True
    )
    return [c for c, s in scored[:n] if s >= cutoff]


def get_dewey_artwork_paths(
    platform: str,
    title: str,
    media_type: str = "default",
    *,
    exact_only: bool = False,
) -> dict:
    """Simple, LLM-friendly lookup into the custom Dewey Images Artwork repo.

    WHY: This is the core primitive that makes lookup 'simple for Dewey'.
    Gemini 2.5 Pro calls (via the tool) with natural title + platform.
    Internally: platform resolve -> normalize -> exact in precomputed nested -> optional fuzzy for obscure.
    Always returns only dewey_artwork paths for consoles.
    Returns dict with 'paths' and 'facts' (I have X) if match, else empty paths.
    """
    _ensure_dewey_image_index_fresh()
    result = {
        "paths": [],
        "facts": {},
        "status": "miss",
        "canonical_platform": "",
        "requested_title_key": "",
        "matched_title_key": "",
        "requested_media_type_key": "",
        "platforms_available": [],
    }
    if not title:
        return result
    derived = _derive_exact_hardware_lookup(
        platform=platform,
        title=title,
        media_type=media_type,
    )
    title = derived["title"]
    platform = derived["canonical_platform"] or derived["platform"] or platform
    media_type = derived["media_type"]
    if not platform:
        result["status"] = "missing_platform"
        result["requested_title_key"] = _normalize_image_title(title)
        result["requested_media_type_key"] = _normalize_media_type_key(media_type)
        return result
    canon = _resolve_platform_hint_to_canonical(platform)
    result["canonical_platform"] = canon
    if not canon or canon not in _DEWEY_NESTED_CATALOG:
        return result
    plat = _DEWEY_NESTED_CATALOG[canon]
    norm_title = _normalize_image_title(title)
    norm_media = _normalize_media_type_key(media_type)
    result["requested_title_key"] = norm_title
    result["requested_media_type_key"] = norm_media
    matched_title = None
    candidates = []
    # Exact
    if norm_title in plat:
        matched_title = norm_title
    else:
        compact_norm_title = re.sub(r"\s+", "", norm_title)
        compact_matches = [
            candidate_key
            for candidate_key in plat.keys()
            if re.sub(r"\s+", "", candidate_key) == compact_norm_title
        ]
        if compact_matches:
            # WHY(DEWEY-MEDIA-LOOKUP-07): exact-only catalog paths should not miss
            # entries whose index key differs only by spacing, e.g. "all stars" vs
            # "allstars"; this keeps default galleries strict without falling back
            # to fuzzy title substitution.
            matched_title = compact_matches[0]
    if not matched_title:
        result["platforms_available"] = sorted(
            platform_name
            for platform_name, titles in _DEWEY_NESTED_CATALOG.items()
            if norm_title in titles
        )
        if exact_only:
            return result
        # Fuzzy: get top 3
        scored = []
        q = _normalize_image_title(title)
        for c in list(plat.keys()):
            score = difflib.SequenceMatcher(None, q, c).ratio()
            scored.append((c, score))
        scored.sort(key=lambda x: x[1], reverse=True)
        top3 = scored[:3]
        if top3 and top3[0][1] > 0.6:
            matched_title = top3[0][0]
            # near-misses: scores >60 <90 , return top 3
            near = [c for c, s in top3 if 0.6 < s < 0.9]
            if near or (top3[0][1] < 0.9):
                candidates = [c for c, s in top3 if s > 0.6][:3]
    if matched_title:
        result["matched_title_key"] = matched_title
        if norm_media in plat[matched_title]:
            result["paths"] = list(plat[matched_title][norm_media])
            result["status"] = "hit" if result["paths"] else "miss"
        result["facts"] = _get_dewey_platform_media_facts(canon, matched_title)
    if candidates:
        result["candidates"] = candidates
    return result


def _document_matches_requested_platform(document_platform: str, platform_hint: str) -> bool:
    if not platform_hint:
        return True
    document_key = _normalize_variant_key(document_platform)
    platform_key = _normalize_variant_key(_resolve_platform_hint_to_canonical(platform_hint) or platform_hint)
    return bool(document_key and platform_key and (document_key in platform_key or platform_key in document_key))


def _document_matches_requested_developer(document: Any, requested_developer: str) -> bool:
    if not requested_developer:
        return True
    developer_key = _normalize_variant_key(requested_developer)
    document_text = _normalize_variant_key(
        f"{getattr(document, 'developer', '')} {getattr(document, 'publisher', '')}"
    )
    return bool(developer_key and developer_key in document_text)


def _knowledge_disambiguated_title_for_media_request(
    game_title: str,
    media_request: Optional[Dict[str, Any]],
) -> str:
    """Use explicit year/developer hints to pick the catalog title before image lookup."""
    if not media_request:
        return game_title

    requested_year = str(
        media_request.get("requested_year")
        or media_request.get("release_year")
        or media_request.get("releaseYear")
        or ""
    ).strip()
    requested_developer = str(
        media_request.get("requested_developer")
        or media_request.get("developer")
        or media_request.get("publisher")
        or ""
    ).strip()
    if not requested_year and not requested_developer:
        return game_title

    try:
        store = _get_knowledge_store()
    except Exception:
        logger.exception("panel=dewey knowledge_title_disambiguation_failed title=%s", game_title)
        return game_title
    if not store.is_ready():
        return game_title

    platform_hint = str(
        media_request.get("platform")
        or media_request.get("preferred_platform")
        or media_request.get("platform_hint")
        or ""
    ).strip()
    seen: set[str] = set()
    documents: List[Any] = []

    def _add_document(document: Any) -> None:
        document_id = str(getattr(document, "document_id", "") or "")
        if not document or not document_id or document_id in seen:
            return
        seen.add(document_id)
        documents.append(document)

    _add_document(store.search_by_title(game_title, platform_hint))
    query = " ".join(part for part in (game_title, platform_hint, requested_year, requested_developer) if part)
    for document in store.search(query, top_k=12):
        _add_document(document)

    title_without_arcade_suffix = re.sub(r"\barcade\b", " ", str(game_title or ""), flags=re.IGNORECASE)
    title_without_arcade_suffix = re.sub(r"\s+", " ", title_without_arcade_suffix).strip()
    if title_without_arcade_suffix and _normalize_variant_key(title_without_arcade_suffix) != _normalize_variant_key(game_title):
        for document in store.search(title_without_arcade_suffix, top_k=12):
            _add_document(document)

    matches = [
        document
        for document in documents
        if (not requested_year or str(getattr(document, "release_year", "") or "").strip() == requested_year)
        and _document_matches_requested_developer(document, requested_developer)
        and _document_matches_requested_platform(str(getattr(document, "platform", "") or ""), platform_hint)
    ]
    if not matches:
        return game_title

    def _score(document: Any) -> tuple[int, str]:
        score = 0
        if _normalize_variant_key(getattr(document, "title", "")) == _normalize_variant_key(game_title):
            score += 20
        if requested_year:
            score += 100
        if requested_developer:
            score += 80
        if _document_matches_requested_platform(str(getattr(document, "platform", "") or ""), platform_hint):
            score += 10
        return (-score, str(getattr(document, "title", "") or ""))

    selected = sorted(matches, key=_score)[0]
    selected_title = str(getattr(selected, "title", "") or "").strip()
    if selected_title and _normalize_variant_key(selected_title) != _normalize_variant_key(game_title):
        # WHY(DEWEY-DISAMBIG-01): duplicate titles such as Star Wars vs Star
        # Wars Arcade must honor explicit year/studio hints before image lookup,
        # otherwise the longer title wins and attaches the wrong cabinet.
        logger.info(
            "panel=dewey knowledge_title_disambiguated title=%s selected=%s year=%s developer=%s",
            game_title,
            selected_title,
            requested_year,
            requested_developer,
        )
        return selected_title
    return game_title


def _resolve_local_images(
    game_title: str,
    media_type: str = "default",
    limit: int = 6,
    media_request: Optional[Dict[str, Any]] = None,
    resolved_title_key: Optional[str] = None,
) -> List[str]:
    _ensure_dewey_image_index_fresh()
    if not game_title or game_title.lower() in (
        "null", "none", "", "unknown"
    ):
        return []

    normalized_media_type = _normalize_media_type_key(media_type)
    if not normalized_media_type:
        return []

    lookup_title = _knowledge_disambiguated_title_for_media_request(game_title, media_request)
    platform_hint = ""
    if media_request:
        platform_hint = str(
            media_request.get("platform")
            or media_request.get("preferred_platform")
            or media_request.get("platform_hint")
            or ""
        ).strip()

    # Use the simple primitive for lookup (exact + fuzzy for obscure)
    if platform_hint:
        res = get_dewey_artwork_paths(platform_hint, lookup_title or resolved_title_key or "", media_type)
        relative_paths = res.get("paths", [])
        if res.get("facts"):
            media_request = media_request or {}
            media_request["dewey_facts"] = res["facts"]
        if res.get("candidates"):
            media_request = media_request or {}
            media_request["dewey_candidates"] = res["candidates"]
    else:
        relative_paths = []

    if not relative_paths:
        # Fallback (no platform or legacy LaunchBox)
        lookup_title_changed = _normalize_variant_key(lookup_title) != _normalize_variant_key(game_title)
        normalized_title = _resolve_dewey_image_title(lookup_title, media_request)
        if not normalized_title and not lookup_title_changed:
            normalized_title = resolved_title_key or ""
        if normalized_title:
            candidate_titles = [normalized_title]
            # WHY(DEWEY-MEDIA-TRUTH-04): some short MAME keys exist without a
            # requested media folder. If "robotron" has no cabinet art, try the
            # fuller "robotron 2084" key that generated the same shorthand alias.
            # WHY(DEWEY-SEQUEL-01): numeral respellings bridge the same gap
            # ("mortal kombat 2" <-> "mortal kombat ii"); sorted() keeps the
            # candidate order deterministic because set iteration is not.
            candidate_titles.extend(
                sorted(
                    (
                        title_key
                        for title_key in _DEWEY_IMAGE_TITLES
                        if title_key != normalized_title
                        and (
                            normalized_title in _image_title_aliases(title_key)
                            or normalized_title in dewey_intent_classifier.numeral_title_variants(title_key)
                        )
                    ),
                    key=lambda title_key: (len(title_key), title_key),
                )
            )
            for candidate_title in candidate_titles:
                relative_paths = _DEWEY_IMAGE_INDEX.get((candidate_title, normalized_media_type), [])
                if platform_hint:
                    relative_paths = _filter_dewey_paths_by_platform(relative_paths, platform_hint)
                if relative_paths:
                    break

    # Prefer dewey_artwork source (the custom console repo) for non-arcade platforms.
    # WHY: Arcade cabinets were solved with special types in LaunchBox too, but consoles rely on the
    # Dewey Images Artwork folder being the rich, up-to-date source. This makes lookups "magical"
    # by returning the right custom artwork instead of generic or missing.
    if platform_hint and (canon := _resolve_platform_hint_to_canonical(platform_hint)):
        if "arcade" not in canon.lower():
            dewey_paths = [p for p in relative_paths if not p.lower().startswith(("launchbox", "images/"))]
            if dewey_paths:
                relative_paths = dewey_paths

    return [_make_local_image_url(path) for path in relative_paths[:max(1, limit)]]


def _resolve_local_video_media(
    game_title: str,
    limit: int = 6,
    media_request: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    _ensure_dewey_image_index_fresh()
    if not game_title or game_title.lower() in (
        "null", "none", "", "unknown"
    ):
        return []

    platform_hint = ""
    if media_request:
        platform_hint = str(
            media_request.get("platform")
            or media_request.get("preferred_platform")
            or media_request.get("platform_hint")
            or ""
        ).strip()

    if platform_hint:
        res = get_dewey_artwork_paths(platform_hint, game_title, "video")
        relative_paths = res.get("paths", [])
        if res.get("facts"):
            media_request = media_request or {}
            media_request["dewey_facts"] = res["facts"]
        if res.get("candidates"):
            media_request = media_request or {}
            media_request["dewey_candidates"] = res["candidates"]
    else:
        relative_paths = []

    if not relative_paths:
        normalized_title = _resolve_dewey_image_title(game_title, media_request)
        if normalized_title:
            relative_paths = _DEWEY_IMAGE_INDEX.get((normalized_title, "video"), [])
            if platform_hint:
                relative_paths = _filter_dewey_paths_by_platform(relative_paths, platform_hint)

    # Same dewey_artwork preference for video snaps on consoles (see image version for WHY)
    if platform_hint and (canon := _resolve_platform_hint_to_canonical(platform_hint)):
        if "arcade" not in canon.lower():
            dewey_paths = [p for p in relative_paths if not p.lower().startswith(("launchbox", "images/"))]
            if dewey_paths:
                relative_paths = dewey_paths

    title = _format_media_title(game_title)
    poster = _resolve_local_video_poster(game_title, media_request)
    media: List[Dict[str, Any]] = []
    for path in relative_paths[:max(1, limit)]:
        normalized_path = str(path or "").replace("\\", "/").strip("/")
        segments = [segment for segment in normalized_path.split("/") if segment]
        platform = segments[0] if len(segments) >= 2 else ""
        filename = segments[-1] if segments else ""
        item = {
            "kind": "video",
            "type": "Video",
            "mediaType": "video",
            "title": title,
            "platform": platform,
            "filename": filename,
            "path": normalized_path,
            "url": _make_local_video_url(normalized_path),
            "videoUrl": _make_local_video_url(normalized_path),
            "source": "local",
            "sourceLabel": "local LaunchBox video snap",
        }
        if poster:
            item["poster"] = poster
            item["thumbnail"] = poster
        media.append(item)
    return media


def _resolve_local_video_poster(
    game_title: str,
    media_request: Optional[Dict[str, Any]] = None,
) -> str:
    for media_type in _VIDEO_ALTERNATE_IMAGE_TYPES:
        images = _resolve_local_images(game_title, media_type, limit=1, media_request=media_request)
        if images:
            return images[0]
    return ""


def _parse_media_tag(
    reply: str,
) -> tuple[str, str, str]:
    """
    Extract [MEDIA:{...}] tag from Dewey's reply.
    Returns (clean_reply, game_title, media_type).
    clean_reply has the tag stripped.
    game_title and media_type are empty strings if no tag found.
    """
    import re
    pattern = r"\[MEDIA:\s*(\{[^]]*\})\s*\]"
    match = re.search(pattern, reply, re.DOTALL)
    if not match:
        return reply, "", ""
    tag_json = match.group(1)
    clean = (reply[:match.start()] +
             reply[match.end():]).strip()
    try:
        data = json.loads(tag_json)
        game = str(data.get("game") or "").strip()
        mtype = str(data.get("type") or "default").strip()
        return clean, game, mtype
    except Exception:
        return reply, "", ""


def _extract_tool_call(
    reply: str, tool_name: str
) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads(reply)
        if isinstance(data, dict):
            calls = data.get("functionCall") or data.get("function_call")
            if calls and calls.get("name") == tool_name:
                args = calls.get("args", {})
                args["clean_reply"] = data.get("text", "")
                return args
    except (json.JSONDecodeError, AttributeError):
        pass
    return None


def _match_hardware_entity(message: str) -> Optional[Dict[str, Any]]:
    normalized = _normalize_image_title(message)
    if not normalized:
        return None

    duck_hunt_arcade_context = (
        "duck hunt" in normalized
        and any(term in normalized for term in ("arcade", "cabinet", "playchoice", "playchoice 10", "vs", "nintendo vs"))
    )
    if duck_hunt_arcade_context:
        return next(entity for entity in _HARDWARE_ENTITY_DEFINITIONS if entity["title"] == "Vs. Duck Hunt")

    for _alias, entity, pattern in _HARDWARE_ENTITY_PATTERNS:
        if pattern.search(normalized):
            return entity

    return None


def _build_hardware_entity_context(message: str) -> str:
    entity = _match_hardware_entity(message)
    if not entity:
        return ""

    base = (
        "\n\n=== ARCADE HARDWARE / CABINET FAMILY NOTE ===\n"
        f"The user may be asking about {entity['title']} as an arcade hardware, platform, or cabinet-family entity, "
        "not just a single game title.\n"
        f"{entity['description']}\n"
        f"{_DUCK_HUNT_ARCADE_ACCURACY_NOTE['label']}: {_DUCK_HUNT_ARCADE_ACCURACY_NOTE['text']}\n"
        "Keep the answer concise and historically careful.\n"
        "=== END HARDWARE NOTE ==="
    )
    return base


def _resolve_media_request_images(media_request: Dict[str, Any], limit: int = 6) -> List[str]:
    titles = [
        str(media_request.get("game_title") or ""),
        *[str(title or "") for title in media_request.get("media_titles") or []],
    ]
    requested_media_types = [
        str(media_request.get("media_type") or "default"),
        *[str(media_type or "") for media_type in media_request.get("media_types") or []],
    ]
    seen_media_types: set[str] = set()
    media_types: List[str] = []
    saw_video_type = False
    for media_type in requested_media_types:
        normalized_media_type = _normalize_media_type_key(media_type)
        if not normalized_media_type or normalized_media_type in seen_media_types:
            continue
        if normalized_media_type == "video":
            saw_video_type = True
            seen_media_types.add(normalized_media_type)
            continue
        seen_media_types.add(normalized_media_type)
        media_types.append(media_type)

    if saw_video_type and not media_types:
        # WHY(DEWEY-MEDIA-TRUTH-03): a missing requested video may fall back to
        # stills, but those alternates must be the gameplay/cabinet evidence path,
        # not generic box-art defaults.
        for media_type in _VIDEO_ALTERNATE_IMAGE_TYPES:
            normalized_media_type = _normalize_media_type_key(media_type)
            if normalized_media_type in seen_media_types:
                continue
            media_types.append(media_type)
            seen_media_types.add(normalized_media_type)

    # Use intent map for magical smart defaults when media_type is vague or default.
    # This makes Dewey choose the right "kind of thing" (box for look-like, gameplay for plays, controls, etc.)
    # without the LLM guessing or falling back wrongly.
    if (not media_types or "default" in [ _normalize_media_type_key(m) for m in requested_media_types ]):
        # Simple intent detection from request or title for now; classifier provides richer in production path
        intent_key = "default"
        # Could enhance with media_request.get('intent') or query text
        if media_request:
            q = " ".join(str(x) for x in [media_request.get("game_title",""), str(media_request.get("media_type",""))]).lower()
            if any(k in q for k in ["look", "picture", "image", "photo", "what does"]):
                intent_key = "visual_overview"
            elif any(k in q for k in ["play", "gameplay", "moving", "how it"]):
                intent_key = "gameplay"
            elif any(k in q for k in ["control", "button", "how to"]):
                intent_key = "controls"
        for mt in _MEDIA_INTENT_TO_MEDIA.get(intent_key, _MEDIA_INTENT_TO_MEDIA["default"]):
            if mt not in seen_media_types:
                media_types.append(mt)
                seen_media_types.add(mt)

    # Bake facts + source preference into media type selection.
    # WHY: For consoles, only use media that we actually have in the Dewey custom artwork repo (from facts).
    # Intersect intent choices with real availability so we don't return empty or wrong source.
    platform_hint = ""
    if media_request:
        platform_hint = str(media_request.get("platform") or media_request.get("preferred_platform") or media_request.get("platform_hint") or "").strip()
    if platform_hint:
        canon = _resolve_platform_hint_to_canonical(platform_hint)
        if canon and "arcade" not in canon.lower():
            facts = _get_dewey_platform_media_facts(canon)  # or per title later
            if facts:
                available = [m for m in facts if m != "total" and m != "source" and facts[m] > 0]
                if available:
                    # filter media_types to only those that exist in dewey_artwork
                    filtered = [m for m in media_types if _normalize_media_type_key(m) in available or m in available]
                    if filtered:
                        media_types = filtered
                    # also record facts for downstream (baked into flow)
                    media_request["dewey_facts"] = facts  # non-intrusive enrichment for callers

    seen_titles: set[str] = set()
    seen_urls: set[str] = set()
    collected: List[str] = []
    for title in titles:
        normalized = _normalize_image_title(title)
        if not normalized or normalized in seen_titles:
            continue
        seen_titles.add(normalized)
        primary_title_key = _resolve_primary_image_title_key(title)
        # WHY(DEWEY-DECIMAL-03): legacy gallery lookup must not rewrite the subject
        # after the LLM has named it; exact alias/platform data is the source of truth.
        resolved_title_key = primary_title_key

        # Bake platform facts for this specific title into the flow.
        # This gives "I have X for this platform" directly usable in selection and responses.
        platform_hint = ""
        if media_request:
            platform_hint = str(media_request.get("platform") or media_request.get("preferred_platform") or media_request.get("platform_hint") or "").strip()
        title_facts = {}
        if platform_hint:
            canon = _resolve_platform_hint_to_canonical(platform_hint)
            if canon:
                title_facts = _get_dewey_platform_media_facts(canon, resolved_title_key or _normalize_image_title(title))
                # Use facts to further filter media_types to only real available for this title+platform
                if title_facts:
                    avail = {k for k, v in title_facts.items() if k not in ("total", "source") and v > 0}
                    if avail:
                        media_types = [m for m in media_types if _normalize_media_type_key(m) in avail]
        if media_request and title_facts:
            media_request.setdefault("dewey_title_facts", {})[title] = title_facts

        media_buckets: List[List[str]] = [
            _resolve_local_images(
                title,
                media_type,
                limit=limit,
                media_request=media_request,
                resolved_title_key=resolved_title_key,
            )
            for media_type in media_types
        ]

        # Mixed visual requests should show at least one asset from each media
        # family before filling the rest of the gallery with alternates.
        for images in media_buckets:
            if not images:
                continue
            image = images[0]
            if image in seen_urls:
                continue
            seen_urls.add(image)
            collected.append(image)
            if len(collected) >= limit:
                return collected

        if len(collected) >= limit:
            return collected

        for images in media_buckets:
            if len(collected) >= limit:
                return collected
            for image in images[1:]:
                if image in seen_urls:
                    continue
                seen_urls.add(image)
                collected.append(image)
                if len(collected) >= limit:
                    return collected

        if collected:
            return collected

    return collected


def _media_request_wants_video(media_request: Optional[Dict[str, Any]]) -> bool:
    if not media_request:
        return False
    media_types = [
        str(media_request.get("media_type") or ""),
        *[str(media_type or "") for media_type in media_request.get("media_types") or []],
    ]
    return any(_normalize_media_type_key(media_type) == "video" for media_type in media_types)


def _resolve_media_request_media(
    media_request: Optional[Dict[str, Any]],
    limit: int = 6,
) -> Dict[str, Any]:
    if not media_request:
        return {"gallery_images": [], "gallery_media": [], "status": "miss"}

    if _media_request_wants_video(media_request):
        titles = [
            str(media_request.get("game_title") or ""),
            *[str(title or "") for title in media_request.get("media_titles") or []],
        ]
        seen_titles: set[str] = set()
        videos: List[Dict[str, Any]] = []
        for title in titles:
            normalized = _normalize_image_title(title)
            if not normalized or normalized in seen_titles:
                continue
            seen_titles.add(normalized)
            videos = _resolve_local_video_media(title, limit=limit, media_request=media_request)
            if videos:
                break

        if videos:
            facts = media_request.get("dewey_facts") or media_request.get("dewey_title_facts", {}).get(str(media_request.get("game_title", ""))) or {}
            cands = media_request.get("dewey_candidates") or []
            return {
                "gallery_images": [],
                "gallery_media": videos,
                "status": "ok",
                "local_alternate_used": False,
                "dewey_source_preference": "dewey_artwork" if facts else None,
                "dewey_media_facts": facts,
                "dewey_candidates": cands,
            }

        alternate_images = _resolve_media_request_images(media_request, limit=limit)
        facts = media_request.get("dewey_facts") or media_request.get("dewey_title_facts", {}).get(str(media_request.get("game_title", ""))) or {}
        cands = media_request.get("dewey_candidates") or []
        return {
            "gallery_images": alternate_images,
            "gallery_media": [],
            "status": "miss" if _DEWEY_IMAGE_INDEX else "unavailable",
            "local_alternate_used": bool(alternate_images),
            "dewey_source_preference": "dewey_artwork" if facts else None,
            "dewey_media_facts": facts,
            "dewey_candidates": cands,
        }

    images = _resolve_media_request_images(media_request, limit=limit)
    facts = media_request.get("dewey_facts") or media_request.get("dewey_title_facts", {}).get(str(media_request.get("game_title", ""))) or {}
    cands = media_request.get("dewey_candidates") or []
    return {
        "gallery_images": images,
        "gallery_media": [],
        "status": "ok" if images else ("miss" if _DEWEY_IMAGE_INDEX else "unavailable"),
        "local_alternate_used": False,
        "dewey_source_preference": "dewey_artwork" if facts else None,
        "dewey_media_facts": facts,  # "I have X for this platform" baked in
        "dewey_candidates": cands,
    }


def _resolve_turn_gallery_images(
    media_request: Optional[Dict[str, Any]],
    game_title: str = "",
    media_type: str = "any",
    limit: int = 6,
) -> List[str]:
    if media_request:
        images = _resolve_media_request_images(media_request, limit=limit)
        if images:
            return images

    if game_title:
        return _resolve_local_images(game_title, media_type, limit=1)

    return []


def _resolve_turn_gallery_media(
    media_request: Optional[Dict[str, Any]],
    game_title: str = "",
    media_type: str = "any",
    limit: int = 6,
) -> Dict[str, Any]:
    if media_request:
        resolved = _resolve_media_request_media(media_request, limit=limit)
        if resolved.get("gallery_media") or resolved.get("gallery_images"):
            return resolved
        return resolved

    if game_title:
        return {
            "gallery_images": _resolve_local_images(game_title, media_type, limit=1),
            "gallery_media": [],
            "status": "ok",
            "local_alternate_used": False,
        }

    return {"gallery_images": [], "gallery_media": [], "status": "miss", "local_alternate_used": False}


# WHY(DEWEY-MEDIA-GALLERY-01): a vague/default game-media ask ("show me Super Mario Bros",
# "what does X look like") gets the full supporting gallery; an explicit single-type ask
# ("just the box art", "show me the marquee", "video of X") is respected as that one type.
_DEWEY_EXPLICIT_MEDIA_TYPE_RE = re.compile(
    r"\b(box(?:\s*art)?|cover\s*art|covers?|packaging|cart(?:ridge)?|marquee|cabinet|"
    r"control\s*panel|clear\s*logo|logo|wordmark|screenshots?|gameplay|videos?|snap|clips?|"
    r"footage|flyers?|advertisements?|advert|fan\s*art|fanart|console|controller|accessor)\b",
    re.IGNORECASE,
)


def _message_requests_explicit_media_type(user_message: str) -> bool:
    return bool(_DEWEY_EXPLICIT_MEDIA_TYPE_RE.search(str(user_message or "")))


def _compose_default_gallery(media_request: Dict[str, Any], limit: int = 6) -> Dict[str, Any]:
    """Compose Dewey's default supporting gallery for a vague/default game-media ask.

    WHY(DEWEY-MEDIA-GALLERY-01): explicit single-type asks keep their existing single-item
    verified path; only vague asks get the full set — box art (fan-art fallback), clear
    logo, up to 2 gameplay screenshots, and a video snap. These are exact catalog lookups
    (title+platform+type), so no per-item vision verification is needed. Returns an
    llm_media_request so the frozen frontend treats this backend gallery as authoritative.
    """
    coerced = _coerce_llm_exact_media_request(media_request)
    title = coerced.get("title") or str(media_request.get("game_title") or "")
    platform = (
        coerced.get("canonical_platform")
        or str(media_request.get("platform") or media_request.get("platformHint") or "")
    )
    items: List[Dict[str, Any]] = []
    seen_paths: set[str] = set()

    def _add_type(media_type: str, cap: int) -> int:
        if not platform or not title:
            return 0
        try:
            result = get_dewey_artwork_paths(platform, title, media_type, exact_only=True)
        except Exception:
            logger.exception("panel=dewey default_gallery_lookup_failed title=%s type=%s", title, media_type)
            return 0
        added = 0
        for path in result.get("paths", []) or []:
            norm = str(path or "").replace("\\", "/").strip("/")
            if not norm or norm in seen_paths:
                continue
            seen_paths.add(norm)
            items.append(_media_item_from_dewey_path(norm, title, platform, media_type))
            added += 1
            if added >= cap:
                break
        return added

    # Box art primary; fan-art fallback only when no box art exists.
    if _add_type("Box - Front", 2) == 0:
        _add_type("Fanart - Background", 1)
    _add_type("Clear Logo", 1)
    _add_type("Screenshot - Gameplay", 2)  # cap gameplay screenshots at 2

    # Video snap (separate resolver; covers the Video - Snap / launchbox_videos tree).
    try:
        videos = _resolve_local_video_media(title, limit=1, media_request=media_request) or []
    except Exception:
        logger.exception("panel=dewey default_gallery_video_failed title=%s", title)
        videos = []
    for video_item in videos[:1]:
        vpath = str(video_item.get("path") or "").replace("\\", "/").strip("/")
        if vpath and vpath in seen_paths:
            continue
        if vpath:
            seen_paths.add(vpath)
        items.append(video_item)

    gallery_images = [it["url"] for it in items if it.get("kind") != "video" and it.get("url")]
    status = "ok" if items else ("miss" if _DEWEY_IMAGE_INDEX else "unavailable")
    return {
        "gallery_images": gallery_images,
        "gallery_media": items,
        "status": status,
        "local_alternate_used": False,
        "dewey_source_preference": "dewey_artwork" if items else None,
        "dewey_media_facts": media_request.get("dewey_facts") or {},
        "dewey_candidates": media_request.get("dewey_candidates") or [],
        "llm_media_request": {
            "title": title,
            "platform": coerced.get("platform") or platform,
            "canonical_platform": platform,
            "media_type": "default-gallery",
            "status": status,
            "catalogStatus": status,
            "source": "default_gallery",
            "default_gallery": True,
            "media_count": len(items),
        },
    }


def _hardware_entity_for_title(title: str) -> Optional[Dict[str, Any]]:
    normalized_title = _normalize_image_title(title)
    if not normalized_title:
        return None

    for entity in _HARDWARE_ENTITY_DEFINITIONS:
        if normalized_title == _normalize_image_title(str(entity["title"])):
            return entity
        if any(normalized_title == _normalize_image_title(alias) for alias in entity.get("aliases", [])):
            return entity

    return None


def _format_media_title(title: str) -> str:
    formatted = re.sub(r"\s+", " ", str(title or "").replace("_", " ")).strip()
    if _normalize_image_title(formatted) == "robotron 2084":
        return "Robotron: 2084"
    return formatted


def _build_media_reply(
    media_request: Dict[str, Any],
    gallery_images: List[str],
    gallery_media: Optional[List[Dict[str, Any]]] = None,
) -> str:
    title = _format_media_title(media_request.get("game_title", "")) or "that game"
    media_type = media_request.get("media_type", "artwork")
    media_label = media_type.replace("Arcade - ", "").replace("Screenshot - ", "").lower()
    if _media_request_wants_video(media_request):
        if gallery_media:
            return f"I found a local gameplay video snap for {title} in the Dewey archive."
        if gallery_images:
            # WHY(DEWEY-MEDIA-TRUTH-03): requested video and still alternates are different evidence.
            return (
                f"I could not find a local gameplay video snap for {title}, "
                "so I attached local still-image alternate(s) from the archive instead."
            )
        # WHY(DEWEY-MEDIA-TRUTH-03): do not imply video was shown when no media resolved.
        return (
            f"I could not find a local gameplay video snap for {title} in this backend media pass."
        )

    if gallery_images:
        media_types = {
            str(media_type),
            *[str(value) for value in media_request.get("media_types", [])],
        }
        if {"Arcade - Cabinet", "Screenshot - Gameplay"}.issubset(media_types):
            found_label = "cabinet artwork and gameplay screenshots"
        elif media_type == "Screenshot - Gameplay":
            found_label = "gameplay screenshots"
        else:
            found_label = f"{media_label} artwork"
        return f"I found local {found_label} for {title} in the Dewey archive."

    hardware_entity = _hardware_entity_for_title(title)
    if hardware_entity:
        # WHY(DEWEY-MEDIA-AWARENESS-02): frontend resolves independently; don't claim miss.
        return (
            f"{hardware_entity['description']} "
            f"Let me check the archive for local {media_label} images of {hardware_entity['title']}. "
            f"You can also ask about {hardware_entity['suggestions']}."
        )

    if "robotron" in title.lower():
        # WHY(DEWEY-MEDIA-AWARENESS-02): frontend resolves independently; don't claim miss.
        return (
            "Robotron: 2084 — a Williams classic from 1982. Known for its iconic upright cabinet, "
            "bold side art, marquee, and twin-joystick control panel. "
            f"Let me check the archive for {media_label} media."
        )

    # WHY(DEWEY-MEDIA-AWARENESS-02): the backend image index is not the only
    # media source. The frontend resolves images independently via the LaunchBox
    # image scanner. Never say "could not find" because images may still appear.
    return (
        f"Let me tell you about {title}. "
        f"I'm checking the archive for {media_label} media now."
    )


def _media_request_from_verdict(intent_verdict: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if intent_verdict.get("intent") != "media_request":
        return None
    slots = intent_verdict.get("slots") or {}
    # WHY(DEWEY-FOLLOWUP-01): do not early-return None when slots lack game_title.
    # Classifier may return media_request intent (from show+target match) without explicit game_title
    # for follow-ups ("control panel for that cabinet"); caller now receives the dict so we can
    # populate game_title from active_subject (see build site below). Derive path still requires title.
    return dict(slots)


def _derive_active_subject_from_history(history: List["DeweyChatTurn"]) -> Optional["DeweyActiveSubject"]:
    """Derive the most recent explicit game or platform subject from history.

    CONTRACT: This must ONLY be used as fallback when the CURRENT user message contains NO
    explicit game title (classifier produced no game_title in media slots). Per
    EXPLICIT WINS. IMPLICIT INHERITS. rule. Do not use it to override a title named
    in the present turn.
    """
    for turn in reversed((history or [])[-_MAX_HISTORY_MESSAGES:]):
        content = _html_to_plain_text(turn.content if turn.content is not None else (turn.text or ""))
        if not content:
            continue
        verdict = dewey_intent_classifier.classify(content, has_prior_turns=False)
        if verdict.get("intent") == "library_list":
            platform = str((verdict.get("slots") or {}).get("platform") or "").strip()
            if platform:
                # WHY(DEWEY-SHORT-TITLE-01): platform browse/list turns like
                # "Sega Genesis games" should seed platform context for a
                # follow-up shorthand title without seeding a fake game title.
                return DeweyActiveSubject(
                    platform=platform,
                    visual_intent="platform list",
                )

        media_request = _media_request_from_verdict(verdict)
        if not media_request:
            continue
        title = str(media_request.get("game_title") or "").strip()
        if not title:
            continue
        # WHY(DEWEY-10 R1): pronoun follow-ups should inherit only deterministic prior titles, never LLM guesses.
        return DeweyActiveSubject(
            title=title,
            platform=str(media_request.get("platform") or "").strip() or None,
            visual_intent=str(media_request.get("media_type") or media_request.get("visual_intent") or "").strip() or None,
        )
    return None


def _prepare_media_request_with_explicit_precedence(
    intent_verdict: Dict[str, Any],
    user_message: str,
    active_subject: Optional["DeweyActiveSubject"],
) -> tuple[Optional[Dict[str, Any]], bool]:
    """Build the media request used for image lookup.

    Returns the (media_request, explicit_title_provided) pair. When the classifier
    result contains a game_title, that is explicit and active_subject is ignored
    for resolution. Only implicit cases (no title in slots) inherit.
    """
    raw_media_request = _media_request_from_verdict(intent_verdict)
    media_request = _prefer_motion_media_for_chat(user_message, raw_media_request)

    explicit_title_provided: bool = False
    if media_request is not None:
        provided_game_title = str(media_request.get("game_title") or "").strip()
        if _title_is_generic_media_subject(provided_game_title):
            # WHY(DEWEY-GENERIC-SUBJECT-01): STT/parser fragments like "arcade" or "cabinet" must not become resolver titles.
            media_request.pop("game_title", None)
            media_request.pop("rawTitle", None)
            provided_game_title = ""
        explicit_title_provided = bool(provided_game_title)
        media_request = dict(media_request)
        normalized_active = _normalize_active_subject(active_subject)
        active_subject_matches_current_title = (
            not explicit_title_provided
            or not normalized_active.get("title")
            or _normalize_image_title(normalized_active.get("title", "")) == _normalize_image_title(provided_game_title)
        )
        if not explicit_title_provided:
            # WHY(DEWEY-SUBJECT-LIFECYCLE-01): only inherit from active_subject (frontend
            # or _derive) when no game_title came from the current user message. Explicit
            # new titles must always override previous subject for the resolver.
            active_title = normalized_active.get("title", "").strip()
            if active_title:
                media_request["game_title"] = active_title
                if not media_request.get("rawTitle"):
                    media_request["rawTitle"] = active_title
        # Inherit platform from active_subject if not present (for follow-ups on console games)
        if not media_request.get("platform") and active_subject_matches_current_title:
            active_platform = normalized_active.get("platform", "").strip()
            if active_platform:
                media_request["platform"] = active_platform
                media_request["platformHint"] = active_platform
        # Ensure slot uses canonical "Arcade - Control Panel" form.
        media_type_value = str(media_request.get("media_type") or media_request.get("mediaType") or "")
        normalized_key = _normalize_media_type_key(media_type_value)
        if normalized_key == "arcade control panel":
            media_request["media_type"] = "Arcade - Control Panel"
            media_request["mediaType"] = "Arcade - Control Panel"

    return media_request, explicit_title_provided


def _media_type_is_vague(value: Any) -> bool:
    key = _normalize_media_type_key(str(value or ""))
    return key in {"", "any", "artwork", "default", "image", "media", "photo", "picture", "visual"}


def _numbered_title_shorthand_from_message(user_message: str) -> str:
    normalized_message = _normalize_image_title(str(user_message or ""))
    if re.search(r"\b(?:super\s+)?mario\s+(?:bros\s+)?(?:2|ii|two)\b", normalized_message):
        # WHY(DEWEY-MEDIA-LOOKUP-09): user/model shorthand such as "Mario 2"
        # must resolve before fuzzy title matching, or the archive can drift to
        # Dr. Mario or Mario Bros. instead of Super Mario Bros. 2.
        return "Super Mario Bros. 2"
    if re.search(r"\b(?:super\s+)?mario\s+(?:bros\s+)?(?:3|iii|three)\b", normalized_message):
        return "Super Mario Bros. 3"
    if re.search(r"\bstreet\s+fighter\s+(?:2|ii|two)\b", normalized_message):
        if re.search(r"\b(champion|dash)\b", normalized_message):
            return "Street Fighter II: Champion Edition"
        if re.search(r"\b(hyper|turbo)\b", normalized_message):
            return "Street Fighter II: Hyper Fighting"
        return "Street Fighter II: The World Warrior"
    return ""


def _apply_strict_artwork_title_defaults(
    media_request: Optional[Dict[str, Any]],
    user_message: str,
) -> Optional[Dict[str, Any]]:
    if not media_request:
        return media_request

    title_key = _normalize_image_title(str(media_request.get("game_title") or ""))
    shorthand_title = _numbered_title_shorthand_from_message(user_message)
    if not shorthand_title:
        # WHY(DEWEY-SEQUEL-01): follow-up turns carry the subject in the slot,
        # not the message ("show me the cabinet" after Street Fighter II).
        # The classifier slot names the plain title; without this bridge the
        # follow-up misses the subtitled arcade catalog cell the message form
        # reaches ("street fighter ii" has no arcade cabinet cell of its own).
        shorthand_title = _numbered_title_shorthand_from_message(
            str(media_request.get("game_title") or "")
        )
    if shorthand_title:
        normalized = dict(media_request)
        normalized["game_title"] = shorthand_title
        normalized["rawTitle"] = normalized.get("rawTitle") or shorthand_title
        return normalized

    if title_key not in {"super mario bros", "mario bros"}:
        return media_request

    normalized = dict(media_request)
    requested_platform = _clean_media_evidence_text(
        normalized.get("platform") or normalized.get("platformHint") or normalized.get("preferred_platform")
    )
    requested_platform_key = _normalize_image_title(_resolve_platform_hint_to_canonical(requested_platform))
    if title_key == "super mario bros" and requested_platform_key == "arcade":
        # WHY(DEWEY-MEDIA-LOOKUP-08): explicit arcade/cabinet wording points to
        # Nintendo's Vs. arcade release; plain "Super Mario Bros." has no arcade
        # cabinet cell, so leaving the title unchanged falls through to NES box art.
        normalized["game_title"] = "Vs. Super Mario Bros."
        normalized["rawTitle"] = normalized.get("rawTitle") or "Super Mario Bros."
        if _media_type_is_vague(normalized.get("media_type") or normalized.get("mediaType")):
            normalized["media_type"] = "Arcade - Cabinet"
            normalized["mediaType"] = "Arcade - Cabinet"
        return normalized

    if title_key == "super mario bros" and requested_platform_key == "super nintendo entertainment system":
        # WHY(DEWEY-MEDIA-LOOKUP-04): there is no standalone SNES "Super Mario
        # Bros." catalog cell; the SNES remake/collection artwork is indexed as
        # Super Mario All-Stars. Without this, fuzzy lookup drifts to Mario Kart.
        normalized["game_title"] = "Super Mario All-Stars"
        normalized["rawTitle"] = normalized.get("rawTitle") or "Super Mario Bros."
        if _media_type_is_vague(normalized.get("media_type") or normalized.get("mediaType")):
            normalized["media_type"] = "Box - Front"
            normalized["mediaType"] = "Box - Front"
        return normalized

    if title_key == "super mario bros" and not requested_platform and not _MARIO_STRICT_ARCADE_RE.search(user_message or ""):
        # WHY(DEWEY-ARTWORK-VERIFY-01): Greg explicitly ruled that bare
        # "Super Mario Bros" means the 1985 NES game; old ambiguity handling
        # stays available only when arcade/VS/PlayChoice wording is present.
        normalized["game_title"] = "Super Mario Bros."
        normalized["rawTitle"] = normalized.get("rawTitle") or "Super Mario Bros."
        normalized["platform"] = "Nintendo Entertainment System"
        normalized["platformHint"] = "Nintendo Entertainment System"
        if _media_type_is_vague(normalized.get("media_type") or normalized.get("mediaType")):
            normalized["media_type"] = "Box - Front"
            normalized["mediaType"] = "Box - Front"
        return normalized

    if title_key == "mario bros" and not requested_platform and not _MARIO_STRICT_NES_RE.search(user_message or ""):
        # WHY(DEWEY-ARTWORK-VERIFY-02): bare "Mario Bros" refers to the
        # earlier 1983 arcade plumber game, not the NES side-scroller.
        normalized["game_title"] = "Mario Bros."
        normalized["rawTitle"] = normalized.get("rawTitle") or "Mario Bros."
        normalized["platform"] = "Arcade MAME"
        normalized["platformHint"] = "Arcade MAME"
        if _media_type_is_vague(normalized.get("media_type") or normalized.get("mediaType")):
            normalized["media_type"] = "Arcade - Cabinet"
            normalized["mediaType"] = "Arcade - Cabinet"
        return normalized

    return media_request


def _media_request_title_safety_audit(media_request: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not media_request:
        return {}
    return {
        "title_resolution_source": _clean_media_evidence_text(media_request.get("title_resolution_source")),
        "verification_required": bool(media_request.get("verification_required")),
        "quarantine_reason": _clean_media_evidence_text(media_request.get("quarantine_reason")),
    }


def _media_request_requires_text_verification(media_request: Optional[Dict[str, Any]]) -> bool:
    if not media_request:
        return False
    source = _clean_media_evidence_text(media_request.get("title_resolution_source"))
    return bool(media_request.get("verification_required")) or source in _TITLE_SAFETY_VERIFICATION_SOURCES


def _message_has_genesis_context(
    user_message: str,
    media_request: Optional[Dict[str, Any]],
    active_subject: Optional["DeweyActiveSubject"],
) -> bool:
    if _GENESIS_PLATFORM_RE.search(user_message or ""):
        return True
    platform = _clean_media_evidence_text(
        (media_request or {}).get("platform")
        or (media_request or {}).get("platformHint")
        or _normalize_active_subject(active_subject).get("platform")
    )
    return _normalize_image_title(platform) == "sega genesis"


def _title_key_is_speech_filler(title_key: str) -> bool:
    tokens = [token for token in str(title_key or "").split() if token]
    if not tokens:
        return False
    # WHY(DEWEY-SPEECH-01): STT fragments like "some of the pictures of uh"
    # are not game titles and must not fuzz into a local archive card.
    return all(token in _SPEECH_FILLER_TITLE_TOKENS for token in tokens)


def _annotate_media_request_safety(
    media_request: Optional[Dict[str, Any]],
    user_message: str,
    *,
    explicit_title_provided: bool,
    active_subject: Optional["DeweyActiveSubject"],
) -> Optional[Dict[str, Any]]:
    if not media_request:
        return media_request

    annotated = dict(media_request)
    title = _clean_media_evidence_text(annotated.get("game_title"))
    raw_title = _clean_media_evidence_text(annotated.get("rawTitle")) or title
    title_key = _normalize_image_title(title)
    raw_key = _normalize_image_title(raw_title)
    message = str(user_message or "")
    platform = _clean_media_evidence_text(annotated.get("platform") or annotated.get("platformHint"))
    canonical_platform = _resolve_platform_hint_to_canonical(platform)
    media_type_key = _normalize_media_type_key(str(annotated.get("media_type") or annotated.get("mediaType") or ""))
    is_hardware_media = media_type_key in {"console photo", "controller", "accessories"}
    source = "trusted_exact"
    verification_required = False
    quarantine_reason = ""

    if (is_hardware_media and _title_names_platform(title, canonical_platform)) or _hardware_entity_for_title(title):
        source = "hardware_request"
    elif title_key in _VAGUE_MARIO_TITLE_KEYS and not canonical_platform:
        # WHY(DEWEY-SPEECH-02): "Mario" or "Super Mario" is a franchise/family
        # phrase. Attaching Mario Bros., SMB, Dr. Mario, or a random box card is
        # worse than asking which Mario the player meant.
        source = "ambiguous_family"
        verification_required = True
        quarantine_reason = "ambiguous_mario_family"
    elif _title_key_is_speech_filler(title_key):
        source = "speech_filler"
        verification_required = True
        quarantine_reason = "speech_filler_title"
    elif _LOW_CONFIDENCE_SPEECH_TITLE_RE.search(message):
        source = "speech_variant"
        verification_required = True
        quarantine_reason = "unclear_spoken_title"
    elif _INCOMPLETE_PLATFORM_PHRASE_RE.search(message):
        source = "curated_alias" if raw_key != title_key or _READY_RUMBLE_ALIAS_RE.search(message) else "free_text_residue"
        verification_required = True
        quarantine_reason = "missing_platform_after_preposition"
    elif _SONIC_ONE_RE.search(message) and not _message_has_genesis_context(message, annotated, active_subject):
        source = "inherited_shorthand" if not explicit_title_provided else "curated_alias"
        verification_required = True
        quarantine_reason = "missing_platform_for_sonic_shorthand"
    elif _TWINKLE_TAIL_RE.search(message):
        source = "speech_variant"
        verification_required = True
    elif _READY_RUMBLE_ALIAS_RE.search(message) and title_key == "ready 2 rumble boxing":
        source = "curated_alias"
        verification_required = True
    elif _SONIC_ONE_RE.search(message):
        source = "inherited_shorthand" if _normalize_active_subject(active_subject).get("platform") else "curated_alias"
        verification_required = True
    elif raw_key and title_key and raw_key != title_key:
        source = "curated_alias"
        verification_required = True
    elif not explicit_title_provided and title:
        source = "inherited_shorthand"
        verification_required = True

    annotated["title_resolution_source"] = source
    annotated["verification_required"] = verification_required
    if quarantine_reason:
        annotated["quarantine_reason"] = quarantine_reason
    return annotated


def _build_media_quarantine_reply(media_request: Dict[str, Any]) -> str:
    title = _format_media_title(_clean_media_evidence_text(media_request.get("game_title"))) or "that title"
    reason = _clean_media_evidence_text(media_request.get("quarantine_reason"))
    if reason == "missing_platform_after_preposition":
        return f"Double-checking my archive... which platform should I check for {title}?"
    if reason == "missing_platform_for_sonic_shorthand":
        return "Double-checking my archive... do you mean Sonic the Hedgehog on Sega Genesis, or a different Sonic platform?"
    if reason == "unclear_spoken_title":
        return "Double-checking my archive... I heard an unclear title there. Can you confirm the exact game title and platform?"
    if reason == "ambiguous_mario_family":
        return (
            "Double-checking my archive... Mario is a whole family of games. "
            "Do you mean Super Mario Bros. on NES, Mario Bros. in the arcade, or another Mario title?"
        )
    if reason == "speech_filler_title":
        return "Double-checking my archive... I heard filler instead of a game title. Can you say the exact game and platform?"
    return _DEWEY_TEXT_VERIFICATION_CLARIFICATION


def _quarantined_media_audit(media_request: Dict[str, Any]) -> Dict[str, Any]:
    audit = {
        "status": "title_quarantine",
        "source": "text_media_request",
        "title": _clean_media_evidence_text(media_request.get("game_title")),
        "platform": _clean_media_evidence_text(media_request.get("platform")),
        "media_type": _clean_media_evidence_text(media_request.get("media_type")),
    }
    audit.update(_media_request_title_safety_audit(media_request))
    return audit


def _prefer_motion_media_for_chat(user_message: str, media_request: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not media_request or _media_request_wants_video(media_request):
        return media_request
    if _normalize_media_type_key(str(media_request.get("media_type") or "")) != "screenshot gameplay":
        return media_request
    if _STILL_MEDIA_WORD_RE.search(user_message or ""):
        return media_request
    if not _MOTION_GAMEPLAY_RE.search(user_message or ""):
        return media_request

    # WHY(DEWEY-7 R4): Greg asks for "gameplay" to see the game in motion unless he names still media.
    upgraded = dict(media_request)
    upgraded["media_type"] = "video"
    upgraded["mediaType"] = "video"
    return upgraded


def _is_titleless_media_ask(user_message: str, active_subject: Optional["DeweyActiveSubject"]) -> bool:
    if _normalize_active_subject(active_subject)["title"]:
        return False
    verdict = dewey_intent_classifier.classify(user_message, active_subject=None, has_prior_turns=False)
    if _media_request_from_verdict(verdict):
        return False
    return bool(_TITLELESS_MEDIA_ASK_RE.search(user_message or ""))


def _build_titleless_media_ask_reply() -> str:
    return "Which game should I pull from the archive?"


def _build_platform_game_list_reply(platform: str) -> str:
    platform_name = _clean_media_evidence_text(platform) or "that platform"
    return (
        f"Do you want a browse-style list of {platform_name} games, "
        f"or artwork for a specific {platform_name} title?"
    )


def _default_knowledge_catalog_path() -> Path:
    """Resolve the local Dewey knowledge catalog without a request object."""
    env_path = os.getenv("DEWEY_KNOWLEDGE_STORE_PATH", "").strip()
    if env_path:
        base_path = Path(env_path)
    else:
        aa_catalog = _PROJECT_ROOT / ".aa" / "state" / "dewey_knowledge" / CATALOG_FILENAME
        if aa_catalog.exists():
            return aa_catalog
        base_path = default_knowledge_store_path(_PROJECT_ROOT)
    return base_path if base_path.suffix.lower() == ".json" else base_path / CATALOG_FILENAME


def _get_knowledge_store() -> DeweyKnowledgeStore:
    """Return a cached knowledge store for media-awareness checks."""
    catalog_path = _default_knowledge_catalog_path()
    try:
        catalog_mtime = catalog_path.stat().st_mtime if catalog_path.exists() else None
    except OSError as exc:
        logger.warning("[dewey] Failed to stat knowledge catalog %s: %s", catalog_path, exc)
        catalog_mtime = None

    cache_key = str(catalog_path)
    cached = _DEWEY_KNOWLEDGE_STORE_CACHE.get(cache_key)
    if cached and cached[0] == catalog_mtime:
        return cached[1]

    store = DeweyKnowledgeStore(catalog_path)
    _DEWEY_KNOWLEDGE_STORE_CACHE[cache_key] = (catalog_mtime, store)
    return store


def _check_knowledge_catalog_media(game_title: str) -> tuple[bool, str]:
    """Return whether the knowledge catalog reports local media for a game title."""
    title = str(game_title or "").strip()
    if not title:
        return False, ""

    store = _get_knowledge_store()
    if not store.is_ready():
        return False, ""

    document = store.search_by_title(title)
    if not document:
        title_hits = store.search(title, top_k=3)
        document = title_hits[0] if title_hits else None
    if not document:
        return False, ""

    media_types = describe_game_media_flags(document)
    has_media = bool(media_types) or any(
        document.flags.get(flag_name)
        for flag_name in (
            "HasCabinet",
            "HasControlPanel",
            "HasScreenshots",
            "HasBoxArt",
            "HasMarquee",
            "HasFlyers",
        )
    ) or document.video_count > 0
    return has_media, media_types


def _build_grounded_media_context(
    media_request: Optional[Dict[str, Any]],
    gallery_images: List[str],
    gallery_media: Optional[List[Dict[str, Any]]] = None,
    reference_verification: Optional[Dict[str, Any]] = None,
    media_verification: Optional[Dict[str, Any]] = None,
) -> str:
    if not media_request:
        return ""

    title = _format_media_title(str(media_request.get("game_title") or ""))
    media_type = str(media_request.get("media_type") or "default").strip() or "default"
    gallery_media = gallery_media or []
    wants_video = _media_request_wants_video(media_request)
    reference_verification = reference_verification or {}
    media_verification = media_verification or {}
    active_verification = reference_verification or media_verification
    verified_path = str(active_verification.get("verified_path") or "").strip()
    if verified_path:
        status = "ok"
        if reference_verification:
            guidance = (
                "A user reference photo was identified, local candidates were resolved, and Gemini verified "
                f"this exact local artwork path: {verified_path}. Treat the verified path as authoritative "
                "for this turn. Do not describe a different asset, platform, or media type."
            )
        else:
            guidance = (
                "The user's artwork/media request was normalized, local candidates were resolved, and Gemini verified "
                f"this exact local artwork path: {verified_path}. Treat the verified path as authoritative "
                "for this turn. Do not describe a different asset, platform, or media type."
            )
    elif reference_verification:
        status = "miss"
        guidance = (
            "A user reference photo was analyzed, but no local candidate passed visual verification. "
            "Do not claim a verified local image was found. Be honest that the visual match is uncertain."
        )
    elif media_verification:
        status = "miss"
        guidance = (
            "The user's artwork/media request was analyzed, but no local candidate passed visual verification. "
            "Say 'Double-checking my archive...' and ask for the missing title, platform, or artwork type instead of guessing."
        )
    elif wants_video and gallery_media:
        status = "ok"
        guidance = (
            f"The system resolved {len(gallery_media)} local video snap(s) from gallery_media. "
            "Answer naturally in Dewey's voice; do not invent another clip or camera angle."
        )
    elif wants_video and gallery_images:
        status = "miss"
        guidance = (
            "The local Dewey/LaunchBox video index was searched and no matching video snap was found. "
            f"The system found {len(gallery_images)} local still-image alternate(s) in gallery_images. "
            "Be clear that these are still images, not video."
        )
    elif gallery_images:
        status = "ok"
        guidance = (
            f"The system will attach {len(gallery_images)} local image(s) in gallery_images. "
            "Answer naturally in Dewey's voice; do not promise a different camera angle or gallery."
        )
    elif _DEWEY_IMAGE_INDEX:
        catalog_has_media, catalog_media_types = _check_knowledge_catalog_media(
            str(media_request.get("game_title") or "")
        )
        if catalog_has_media:
            # WHY(DEWEY-MEDIA-AWARENESS-01): the image index can miss while LaunchBox/catalog still have art.
            status = "ok"
            media_summary = catalog_media_types or "local archive media"
            guidance = (
                "The Dewey image index missed on this turn, but the local knowledge catalog confirms "
                f"media exists for this game. This game has: {media_summary}. "
                "The frontend may still attach images from LaunchBox. "
                "Answer naturally in Dewey's voice; do not say the archive lacks this game."
            )
        else:
            # WHY(DEWEY-MEDIA-AWARENESS-02): the backend image index is NOT the only
            # media source — the frontend resolves images independently via the
            # LaunchBox image scanner. A "miss" here does NOT mean no images will
            # appear on screen. Never tell the AI "no media was found" because the
            # frontend might still attach images the user can see.
            status = "ok"
            guidance = (
                "The backend image index did not find a direct match, but the frontend "
                "may still resolve and display images from the full LaunchBox library. "
                "Do NOT say the archive lacks media for this game. "
                "Answer naturally in Dewey's voice and describe the game. "
                "If images appear alongside your response, the user will see them."
            )
    else:
        status = "unavailable"
        # WHY(DEWEY-MEDIA-AWARENESS-02): same principle — frontend resolves independently.
        guidance = (
            "The backend media index is still loading. The frontend may still "
            "resolve and display images from the LaunchBox library. "
            "Do NOT say the archive lacks media. Answer naturally in Dewey's voice."
        )

    return (
        "\n\n=== GROUNDED MEDIA CONTEXT ===\n"
        f"status: {status}\n"
        f"requested title: {title}\n"
        f"requested media type: {media_type}\n"
        f"resolved image count: {len(gallery_images)}\n"
        f"resolved video count: {len(gallery_media)}\n"
        f"reference photo verification: {'verified' if reference_verification and verified_path else ('unverified' if reference_verification else 'none')}\n"
        f"text media verification: {'verified' if media_verification and verified_path else ('unverified' if media_verification else 'none')}\n"
        f"verified path: {verified_path}\n"
        f"verification confidence: {active_verification.get('confidence', '') if active_verification else ''}\n"
        f"verification reasoning: {active_verification.get('reasoning', '') if active_verification else ''}\n"
        f"{guidance}\n"
        "=== END MEDIA CONTEXT ===\n"
    )


def _dewey_chat_max_tokens() -> int:
    """Read Dewey's visible-response token budget from the environment."""
    raw = os.getenv("DEWEY_CHAT_MAX_TOKENS", str(_DEWEY_CHAT_MAX_TOKENS))
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = _DEWEY_CHAT_MAX_TOKENS
    return max(_DEWEY_CHAT_MIN_MAX_TOKENS, min(_DEWEY_CHAT_MAX_MAX_TOKENS, value))


class DeweyChatTurn(BaseModel):
    role: str
    content: Optional[str] = None
    text: Optional[str] = None


class DeweyActiveSubject(BaseModel):
    title: Optional[str] = None
    platform: Optional[str] = None
    visual_intent: Optional[str] = None


class DeweyDisplayedMediaGame(BaseModel):
    title: Optional[str] = None
    platform: Optional[str] = None
    year: Optional[str] = None
    developer: Optional[str] = None
    publisher: Optional[str] = None


class DeweyDisplayedPrimaryMedia(BaseModel):
    kind: Optional[str] = None
    type: Optional[str] = None
    folder: Optional[str] = None
    source: Optional[str] = None
    source_tree: Optional[str] = None
    platform: Optional[str] = None


class DeweyDisplayedMediaEvidence(BaseModel):
    found: bool = False
    status: Optional[str] = None
    media_status: Optional[str] = None
    attempted_title: Optional[str] = None
    fallback_action: Optional[str] = None
    source: Optional[str] = None
    source_tree: Optional[str] = None
    game: Optional[DeweyDisplayedMediaGame] = None
    requested_media_type: Optional[str] = None
    requested_media_found: Optional[bool] = None
    local_alternate_used: Optional[bool] = None
    primary_media: Optional[DeweyDisplayedPrimaryMedia] = None
    gallery_inventory: List[Dict[str, Any]] = Field(default_factory=list)


class DeweyChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    user_name: Optional[str] = "Guest"
    preference_summary: Optional[str] = None
    conversation_history: List[DeweyChatTurn] = Field(default_factory=list)
    active_subject: Optional[DeweyActiveSubject] = None
    media_evidence: Optional[DeweyDisplayedMediaEvidence] = None
    reference_image_base64: Optional[str] = None


class DeweyNewsChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    user_name: Optional[str] = "Guest"
    conversation_history: List[DeweyChatTurn] = Field(default_factory=list)
    selected_article_id: Optional[str] = None
    visible_article_ids: List[str] = Field(default_factory=list)


class DeweyInterpretRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    conversation_history: List[DeweyChatTurn] = Field(default_factory=list)
    active_subject: Optional[DeweyActiveSubject] = None


class DeweyLoreSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=4000)


class CollectionTriviaRequest(BaseModel):
    count: int = Field(default=10, ge=1, le=20)


_LOCAL_MEDIA_EVIDENCE_SOURCES = {
    "arcade_media_gallery",
    "dewey_chat_gallery_images",
    "dewey_media_resolver",
    "hardware-entity",
    "launchbox-xml",
    "local",
}
_WEB_MEDIA_EVIDENCE_SOURCES = {"web", "web-fallback", "wikimedia"}
_LOCAL_ARCHIVE_ABSENCE_RE = re.compile(
    r"\b(?:not|isn't|is\s+not|wasn't|was\s+not|don't|do\s+not|doesn't|does\s+not|can't|cannot|couldn't|could\s+not)\b"
    r".{0,120}\b(?:local\s+)?(?:collection|library|catalog|archive|launchbox|cabinet)\b"
    r"|"
    r"\b(?:collection|library|catalog|archive|launchbox|cabinet)\b"
    r".{0,120}\b(?:missing|absent|lacks|doesn't\s+have|does\s+not\s+have|isn't|is\s+not)\b",
    re.IGNORECASE | re.DOTALL,
)
_DISPLAYED_MEDIA_CLAIM_RE = re.compile(
    r"\b(?:i\s+)?(?:found|showed|displayed|attached|loaded|pulled\s+up|brought\s+up)\b"
    r".{0,100}\b(?:artwork|media|image|images|picture|pictures|photo|photos|screenshot|screenshots|video|videos|snap|snaps|clip|clips|cabinet|marquee|control[-\s]+panel|box\s+art|flyer|flyers)\b"
    r"|"
    r"\b(?:artwork|media|image|images|picture|pictures|photo|photos|screenshot|screenshots|video|videos|snap|snaps|clip|clips|cabinet|marquee|control[-\s]+panel|box\s+art|flyer|flyers)\b"
    r".{0,100}\b(?:found|showed|displayed|attached|loaded|pulled\s+up|brought\s+up)\b",
    re.IGNORECASE | re.DOTALL,
)


def _clean_media_evidence_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _has_displayed_primary_media(evidence: Optional[DeweyDisplayedMediaEvidence]) -> bool:
    if not evidence or not evidence.found or not evidence.primary_media:
        return False

    # WHY(DEWEY-MEDIA-TRUTH-02): the backend never receives media URLs, so the
    # structured primary_media block is the display contract for truth wording.
    return any(
        _clean_media_evidence_text(getattr(evidence.primary_media, key, ""))
        for key in ("kind", "type", "folder", "source", "source_tree")
    )


def _has_missing_media_evidence(evidence: Optional[DeweyDisplayedMediaEvidence]) -> bool:
    if not evidence:
        return False
    media_status = _clean_media_evidence_text(evidence.media_status or evidence.status).lower()
    if media_status not in {"not_found", "miss", "missing"}:
        return False
    # WHY(DEWEY-MEDIA-FALLBACK-01): missing-media evidence without a title is
    # too vague to ground a safe user-facing bridge.
    return bool(_clean_media_evidence_text(evidence.attempted_title) or _displayed_media_game_value(evidence, "title"))


def _is_requested_media_alternate_only(evidence: Optional[DeweyDisplayedMediaEvidence]) -> bool:
    return bool(
        _has_displayed_primary_media(evidence)
        and evidence.requested_media_found is False
        and evidence.local_alternate_used
    )


def _model_to_public_dict(model: BaseModel) -> Dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump(exclude_none=True)
    return model.dict(exclude_none=True)


def _displayed_media_evidence_payload(
    evidence: Optional[DeweyDisplayedMediaEvidence],
) -> Optional[Dict[str, Any]]:
    if not (_has_displayed_primary_media(evidence) or _has_missing_media_evidence(evidence)):
        return None
    return _model_to_public_dict(evidence)


def _displayed_media_game_value(evidence: Optional[DeweyDisplayedMediaEvidence], key: str) -> str:
    if not evidence or not evidence.game:
        return ""
    return _clean_media_evidence_text(getattr(evidence.game, key, ""))


def _displayed_media_primary_value(evidence: Optional[DeweyDisplayedMediaEvidence], key: str) -> str:
    if not evidence or not evidence.primary_media:
        return ""
    return _clean_media_evidence_text(getattr(evidence.primary_media, key, ""))


def _media_evidence_source_category(evidence: Optional[DeweyDisplayedMediaEvidence]) -> str:
    if not _has_displayed_primary_media(evidence):
        return "none"

    sources = {
        _clean_media_evidence_text(evidence.source).lower(),
        _clean_media_evidence_text(evidence.source_tree).lower(),
        _displayed_media_primary_value(evidence, "source").lower(),
        _displayed_media_primary_value(evidence, "source_tree").lower(),
    }
    if sources.intersection(_WEB_MEDIA_EVIDENCE_SOURCES):
        return "web"
    if sources.intersection(_LOCAL_MEDIA_EVIDENCE_SOURCES):
        return "local"
    return "unknown"


def _is_local_displayed_media_evidence(evidence: Optional[DeweyDisplayedMediaEvidence]) -> bool:
    return _media_evidence_source_category(evidence) == "local"


def _format_displayed_media_label(evidence: Optional[DeweyDisplayedMediaEvidence]) -> str:
    media_type = _displayed_media_primary_value(evidence, "type")
    folder = _displayed_media_primary_value(evidence, "folder")
    kind = _displayed_media_primary_value(evidence, "kind")
    return media_type or folder or kind or "archive media"


def _displayed_gallery_inventory_labels(evidence: Optional[DeweyDisplayedMediaEvidence]) -> List[str]:
    if not evidence:
        return []

    labels: List[str] = []
    seen: set[str] = set()
    for item in evidence.gallery_inventory or []:
        if not isinstance(item, dict):
            continue
        media_type = _clean_media_evidence_text(item.get("media_type") or item.get("folder") or item.get("kind"))
        title = _clean_media_evidence_text(item.get("title"))
        label = media_type or title
        if not label:
            continue
        if label.lower() in seen:
            continue
        seen.add(label.lower())
        labels.append(label)
        if len(labels) >= 12:
            break
    return labels


def _build_displayed_media_truth_context(evidence: Optional[DeweyDisplayedMediaEvidence]) -> str:
    """Describe the media card truth that the UI is expected to render for this turn."""
    if _has_missing_media_evidence(evidence):
        attempted_title = _clean_media_evidence_text(evidence.attempted_title) or _displayed_media_game_value(evidence, "title")
        fallback_action = _clean_media_evidence_text(evidence.fallback_action) or "chat_media_fallback"
        lines = [
            "\n\n=== MEDIA FALLBACK TRUTH ===",
            "No verified local media card is attached for this turn.",
            "Media status: not_found",
            f"Attempted media title: {attempted_title}",
            f"Fallback action: {fallback_action}",
            (
                "Truth rule: do not claim Dewey displayed, showed, attached, pulled up, or found local media. "
                "Use at most one brief bridge that local pictures are not attached here, then answer from the fallback context."
            ),
            "=== END MEDIA FALLBACK TRUTH ===\n",
        ]
        return "\n".join(lines)

    if not _has_displayed_primary_media(evidence):
        return ""

    title = _displayed_media_game_value(evidence, "title")
    if not title:
        return ""

    source_category = _media_evidence_source_category(evidence)
    platform = _displayed_media_game_value(evidence, "platform") or "Unknown"
    year = _displayed_media_game_value(evidence, "year")
    developer = _displayed_media_game_value(evidence, "developer")
    publisher = _displayed_media_game_value(evidence, "publisher")
    primary_label = _format_displayed_media_label(evidence)
    primary_source = _displayed_media_primary_value(evidence, "source") or _clean_media_evidence_text(evidence.source)
    primary_folder = _displayed_media_primary_value(evidence, "folder")

    metadata = " | ".join(
        value
        for value in (
            f"Year: {year}" if year else "",
            f"Developer: {developer}" if developer else "",
            f"Publisher: {publisher}" if publisher else "",
        )
        if value
    )
    lines = [
        "\n\n=== DISPLAYED MEDIA TRUTH ===",
        "These facts come from the deterministic media resolver that supplies Dewey's archive card for this turn.",
        f"Resolved local/displayed title: {title}",
        f"Resolved platform: {platform}",
    ]
    if metadata:
        lines.append(metadata)
    lines.append(f"Primary displayed media: {primary_label}")
    if primary_folder:
        lines.append(f"Primary media folder: {primary_folder}")
    if primary_source:
        lines.append(f"Primary media source: {primary_source}")
    gallery_inventory = _displayed_gallery_inventory_labels(evidence)
    if gallery_inventory:
        lines.append(f"Verified gallery inventory: {', '.join(gallery_inventory)}")

    if source_category == "local":
        # WHY(DEWEY-DISPLAYED-MEDIA-01): the model must not contradict media already chosen for the UI.
        lines.append(
            "Truth rule: treat this resolved game as present in the local LaunchBox/Dewey archive for this turn. "
            "Do not say the local library, catalog, collection, cabinet, or archive lacks this game or displayed media."
        )
        lines.append(
            "Display claim rule: only say Dewey displayed, showed, pulled up, attached, or found media because "
            "primary_media exists for this turn."
        )
    elif source_category == "web":
        lines.append(
            "Truth rule: this display came from the controlled web fallback. Say it is web-sourced; "
            "do not claim it proves local archive ownership."
        )
    else:
        lines.append(
            "Truth rule: this display came from a resolver source that is not classified as local or web; "
            "describe provenance cautiously."
        )

    if evidence.requested_media_found is False and evidence.local_alternate_used:
        requested = _clean_media_evidence_text(evidence.requested_media_type) or "requested media"
        lines.append(
            f"Requested media note: the exact {requested} asset was not found, but a local alternate is displayed."
        )
        lines.append(
            "Alternate rule: do not describe the alternate as the requested media asset."
        )
    lines.append("=== END DISPLAYED MEDIA TRUTH ===\n")
    return "\n".join(lines)


def _reference_lookup_media_type(value: Any) -> str:
    raw = _clean_media_evidence_text(value)
    normalized = _normalize_media_type_key(raw)
    if not normalized or normalized == "unknown":
        return "default"
    special = {
        "arcade flyer": "Advertisement Flyer - Front",
        "flyer": "Advertisement Flyer - Front",
        "screenshot title": "Screenshot - Game Title",
        "screenshot game title": "Screenshot - Game Title",
    }
    if normalized in special:
        return special[normalized]
    return raw or "default"


def _reference_media_request_from_identification(identification: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    title = _clean_media_evidence_text(identification.get("detected_game_title"))
    if not title:
        return None
    platform = _clean_media_evidence_text(identification.get("platform"))
    media_type = _reference_lookup_media_type(identification.get("likely_media_type"))
    return {
        "game_title": title,
        "platform": platform,
        "platformHint": platform,
        "media_type": media_type,
        "mediaType": media_type,
        "reference_photo": True,
    }


def _candidate_paths_for_reference_media_request(
    media_request: Dict[str, Any],
    limit: int = 6,
) -> tuple[List[str], Dict[str, Any]]:
    title = _clean_media_evidence_text(media_request.get("game_title"))
    platform = _clean_media_evidence_text(media_request.get("platform"))
    media_type = _clean_media_evidence_text(media_request.get("media_type")) or "default"
    media_types = [media_type]
    should_try_default = (
        _media_type_is_vague(media_type)
        or bool(media_request.get("wants_default_gallery"))
        or bool(media_request.get("reference_photo"))
    )
    if _normalize_media_type_key(media_type) != "box front" and should_try_default:
        media_types.append("default")

    collected: List[str] = []
    catalog_result: Dict[str, Any] = {}
    for candidate_media_type in media_types:
        if platform:
            catalog_result = get_dewey_artwork_paths(
                platform,
                title,
                candidate_media_type,
                exact_only=False,
            )
            for candidate_path in catalog_result.get("paths", []) or []:
                normalized_path = str(candidate_path or "").replace("\\", "/").strip("/")
                if normalized_path and normalized_path not in collected:
                    collected.append(normalized_path)
                if len(collected) >= limit:
                    return collected, catalog_result

        if not collected:
            normalized_title = _resolve_dewey_image_title(title, media_request)
            normalized_media_type = _normalize_media_type_key(candidate_media_type)
            for candidate_path in _DEWEY_IMAGE_INDEX.get((normalized_title, normalized_media_type), []):
                normalized_path = str(candidate_path or "").replace("\\", "/").strip("/")
                if platform:
                    filtered = _filter_dewey_paths_by_platform([normalized_path], platform)
                    if not filtered:
                        continue
                if normalized_path and normalized_path not in collected:
                    collected.append(normalized_path)
                    if not catalog_result:
                        # WHY(DEWEY-MEDIA-LOOKUP-12): exact legacy-index hits
                        # are local catalog evidence too; sending them to Gemini
                        # can create false "no verified match" clarifications.
                        path_platform = normalized_path.split("/", 1)[0] if "/" in normalized_path else platform
                        catalog_result = {
                            "paths": [normalized_path],
                            "status": "hit",
                            "canonical_platform": _resolve_platform_hint_to_canonical(platform or path_platform),
                            "requested_title_key": normalized_title,
                            "matched_title_key": normalized_title,
                            "requested_media_type_key": normalized_media_type,
                            "source": "legacy_image_index",
                        }
                if len(collected) >= limit:
                    return collected, catalog_result

        if collected:
            return collected[:limit], catalog_result

    return collected[:limit], catalog_result


def _media_type_from_verified_path(verified_path: str, fallback: str) -> str:
    parts = [
        part
        for part in str(verified_path or "").replace("\\", "/").strip("/").split("/")
        if part
    ]
    known_media_keys = set(_MEDIA_TYPE_ALIASES.values())
    known_media_keys.update(
        {
            "arcade cabinet",
            "arcade control panel",
            "arcade marquee",
            "box front",
            "clear logo",
            "fanart background",
            "screenshot gameplay",
            "screenshot game title",
            "video snap",
        }
    )
    for part in parts[1:-1]:
        if _normalize_media_type_key(part) in known_media_keys:
            # WHY(DEWEY-MEDIA-LOOKUP-05): artwork paths can include region
            # folders such as ".../Arcade - Cabinet/World/file.png"; the media
            # type is the folder before the region, not the immediate parent.
            return part
    return _clean_media_evidence_text(fallback) or "archive media"


def _compact_title_key(value: Any) -> str:
    return re.sub(r"\s+", "", _normalize_image_title(str(value or "")))


def _catalog_result_is_exact_title_hit(catalog_result: Dict[str, Any]) -> bool:
    requested = _compact_title_key(catalog_result.get("requested_title_key"))
    matched = _compact_title_key(catalog_result.get("matched_title_key"))
    return bool(requested and matched and requested == matched)


def _verified_reference_media_evidence(
    *,
    media_request: Dict[str, Any],
    verified_path: str,
    verified_media_type: str,
    platform: str,
) -> DeweyDisplayedMediaEvidence:
    source_tree = _source_tree_for_dewey_path(verified_path)
    return DeweyDisplayedMediaEvidence(
        found=True,
        status="ok",
        source="local",
        source_tree=source_tree,
        game=DeweyDisplayedMediaGame(
            title=_format_media_title(_clean_media_evidence_text(media_request.get("game_title"))),
            platform=platform or _clean_media_evidence_text(media_request.get("platform")),
        ),
        requested_media_type=verified_media_type,
        requested_media_found=True,
        local_alternate_used=False,
        primary_media=DeweyDisplayedPrimaryMedia(
            kind="image",
            type=verified_media_type,
            folder=verified_media_type,
            source="local",
            source_tree=source_tree,
            platform=platform or _clean_media_evidence_text(media_request.get("platform")),
        ),
    )


async def _build_reference_photo_grounding(reference_image_base64: str) -> Dict[str, Any]:
    identification_result = await identify_reference_image_result(reference_image_base64)
    identification = identification_result.identification or {}
    media_request = _reference_media_request_from_identification(identification)
    if not media_request:
        logger.warning(
            "panel=dewey reference_photo_no_identification source=%s provenance=%s",
            identification_result.source,
            identification_result.provenance,
        )
        return {}

    candidate_paths, catalog_result = _candidate_paths_for_reference_media_request(media_request, limit=6)
    verification = await verify_artwork_candidates(reference_image_base64, candidate_paths)
    verified_path = _clean_media_evidence_text(verification.get("verified_path"))
    canonical_platform = _clean_media_evidence_text(catalog_result.get("canonical_platform")) or _clean_media_evidence_text(
        media_request.get("platform")
    )
    audit = {
        "status": "verified" if verified_path else "verification_miss",
        "source": "reference_photo",
        "title": _clean_media_evidence_text(media_request.get("game_title")),
        "platform": _clean_media_evidence_text(media_request.get("platform")),
        "canonical_platform": canonical_platform,
        "media_type": _clean_media_evidence_text(media_request.get("media_type")),
        "candidate_count": len(candidate_paths),
        "reference_identification": identification,
        "reference_verification": verification,
    }
    if not verified_path:
        return {
            "media_request": media_request,
            "reference_verification": verification,
            "llm_media_request": audit,
        }

    verified_media_type = _clean_media_evidence_text(verification.get("selected_media_type")) or _media_type_from_verified_path(
        verified_path,
        _clean_media_evidence_text(media_request.get("media_type")),
    )
    gallery_item = _media_item_from_dewey_path(
        verified_path,
        _clean_media_evidence_text(media_request.get("game_title")),
        canonical_platform,
        verified_media_type,
    )
    return {
        "media_request": media_request,
        "gallery_images": [gallery_item["url"]],
        "gallery_media": [gallery_item],
        "media_evidence": _verified_reference_media_evidence(
            media_request=media_request,
            verified_path=verified_path,
            verified_media_type=verified_media_type,
            platform=canonical_platform,
        ),
        "reference_verification": verification,
        "llm_media_request": audit,
    }


async def _build_text_media_verification_grounding(
    media_request: Dict[str, Any],
    user_message: str,
) -> Dict[str, Any]:
    candidate_paths, catalog_result = _candidate_paths_for_reference_media_request(media_request, limit=6)
    title = _clean_media_evidence_text(media_request.get("game_title"))
    platform = _clean_media_evidence_text(media_request.get("platform"))
    media_type = _clean_media_evidence_text(media_request.get("media_type")) or "default"
    canonical_platform = _clean_media_evidence_text(catalog_result.get("canonical_platform")) or platform
    title_safety = _media_request_title_safety_audit(media_request)
    if (
        candidate_paths
        and _catalog_result_is_exact_title_hit(catalog_result)
        and not _media_request_requires_text_verification(media_request)
    ):
        # WHY(DEWEY-MEDIA-LOOKUP-03): text-only exact catalog hits should not be
        # blocked by Gemini visual uncertainty. Reference photos still use visual
        # verification; typed "show me Pac-Man cabinet" can trust the rebuilt index.
        verified_path = candidate_paths[0]
        catalog_media_type = _media_type_from_verified_path(verified_path, media_type)
        gallery_item = _media_item_from_dewey_path(
            verified_path,
            title,
            canonical_platform or platform,
            catalog_media_type,
        )
        return {
            "media_request": media_request,
            "gallery_images": [gallery_item["url"]],
            "gallery_media": [gallery_item],
            "media_evidence": _verified_reference_media_evidence(
                media_request=media_request,
                verified_path=verified_path,
                verified_media_type=catalog_media_type,
                platform=canonical_platform or platform,
            ),
            "llm_media_request": {
                "status": "catalog_hit",
                "source": "text_media_request",
                "title": title,
                "platform": platform,
                "canonical_platform": canonical_platform,
                "media_type": catalog_media_type,
                "candidate_count": len(candidate_paths),
                "catalog_exact_match": True,
                **title_safety,
            },
        }

    verification = await verify_artwork_request_candidates(
        user_request=user_message,
        game_title=title,
        platform=platform,
        media_type=media_type,
        candidate_paths=candidate_paths,
    )
    verified_path = _clean_media_evidence_text(verification.get("verified_path"))
    audit = {
        "status": "verified" if verified_path else "verification_miss",
        "source": "text_media_request",
        "title": title,
        "platform": platform,
        "canonical_platform": canonical_platform,
        "media_type": media_type,
        "candidate_count": len(candidate_paths),
        "verification": verification,
        **title_safety,
    }
    if not verified_path:
        return {
            "media_request": media_request,
            "media_verification": verification,
            "llm_media_request": audit,
            "clarification_reply": _DEWEY_TEXT_VERIFICATION_CLARIFICATION,
        }

    verified_media_type = _clean_media_evidence_text(verification.get("selected_media_type")) or _media_type_from_verified_path(
        verified_path,
        media_type,
    )
    gallery_item = _media_item_from_dewey_path(
        verified_path,
        title,
        canonical_platform or platform,
        verified_media_type,
    )
    return {
        "media_request": media_request,
        "gallery_images": [gallery_item["url"]],
        "gallery_media": [gallery_item],
        "media_evidence": _verified_reference_media_evidence(
            media_request=media_request,
            verified_path=verified_path,
            verified_media_type=verified_media_type,
            platform=canonical_platform or platform,
        ),
        "media_verification": verification,
        "llm_media_request": audit,
    }


def _media_evidence_retrieval_hint(evidence: Optional[DeweyDisplayedMediaEvidence]) -> Dict[str, Any]:
    if _has_missing_media_evidence(evidence):
        return {
            "title": _clean_media_evidence_text(evidence.attempted_title) or _displayed_media_game_value(evidence, "title"),
            "platform": _displayed_media_game_value(evidence, "platform"),
            "local_media_found": False,
            "media_status": "not_found",
            "fallback_action": _clean_media_evidence_text(evidence.fallback_action),
        }
    if not _has_displayed_primary_media(evidence):
        return {}
    return {
        "title": _displayed_media_game_value(evidence, "title"),
        "platform": _displayed_media_game_value(evidence, "platform"),
        "year": _displayed_media_game_value(evidence, "year"),
        "developer": _displayed_media_game_value(evidence, "developer"),
        "publisher": _displayed_media_game_value(evidence, "publisher"),
        "local_media_found": _is_local_displayed_media_evidence(evidence),
    }


def _build_displayed_media_truth_reply(evidence: DeweyDisplayedMediaEvidence) -> str:
    title = _displayed_media_game_value(evidence, "title") or "That game"
    platform = _displayed_media_game_value(evidence, "platform")
    year = _displayed_media_game_value(evidence, "year")
    developer = _displayed_media_game_value(evidence, "developer")
    primary_label = _format_displayed_media_label(evidence)
    source_category = _media_evidence_source_category(evidence)

    subject = title
    if year:
        subject = f"{subject} ({year})"
    if platform:
        subject = f"{subject} on {platform}"

    if not _has_displayed_primary_media(evidence):
        lines = [
            f"{subject} resolved through Dewey, but I do not have a displayable media asset attached for this turn."
        ]
        requested = _clean_media_evidence_text(evidence.requested_media_type)
        if requested:
            lines.append(f"I did not find the exact {requested} asset.")
        return "\n\n".join(lines)

    if source_category == "local":
        lines = [f"{subject} is in the local LaunchBox archive."]
    elif source_category == "web":
        lines = [f"{subject} has a web-sourced media card attached."]
    else:
        lines = [f"{subject} has a resolver media card attached, but its source is not fully classified."]
    if developer:
        lines.append(f"Developer/publisher metadata points to {developer}.")
    if evidence.requested_media_found is False and evidence.local_alternate_used:
        requested = _clean_media_evidence_text(evidence.requested_media_type) or "requested media"
        lines.append(
            f"I did not find the exact {requested} asset, so I attached the closest local {primary_label} I found instead."
        )
    else:
        lines.append(f"I found local {primary_label} for it and attached it here.")
    return "\n\n".join(lines)


def _build_missing_media_truth_reply(evidence: DeweyDisplayedMediaEvidence) -> str:
    title = _clean_media_evidence_text(evidence.attempted_title) or _displayed_media_game_value(evidence, "title") or "that title"
    fallback_action = _clean_media_evidence_text(evidence.fallback_action)
    if fallback_action == "wright_search":
        return (
            f"I do not have local pictures attached for {title} here, so I will answer from Wright's grounded game-history search instead."
        )
    return (
        f"I do not have local pictures attached for {title} here, so I will answer without pretending media is on screen."
    )


def _apply_displayed_media_contradiction_guard(
    reply: str,
    evidence: Optional[DeweyDisplayedMediaEvidence],
) -> str:
    if not reply:
        return reply
    plain_reply = _html_to_plain_text(reply)
    display_claim_overstates_evidence = bool(
        evidence
        and _DISPLAYED_MEDIA_CLAIM_RE.search(plain_reply)
        and (not _has_displayed_primary_media(evidence) or _is_requested_media_alternate_only(evidence))
    )
    if display_claim_overstates_evidence:
        if _has_missing_media_evidence(evidence):
            return _build_missing_media_truth_reply(evidence)
        title = _displayed_media_game_value(evidence, "title")
        context_logger.warning(
            "dewey_displayed_media_claim_contradiction",
            resolved_title=title,
            requested_media_type=_clean_media_evidence_text(evidence.requested_media_type if evidence else ""),
            action="deterministic_reply_replacement",
        )
        return _build_displayed_media_truth_reply(evidence)

    if not _is_local_displayed_media_evidence(evidence):
        return reply
    if not _LOCAL_ARCHIVE_ABSENCE_RE.search(plain_reply):
        return reply

    title = _displayed_media_game_value(evidence, "title")
    context_logger.warning(
        "dewey_displayed_media_truth_contradiction",
        resolved_title=title,
        source=_clean_media_evidence_text(evidence.source if evidence else ""),
        action="deterministic_reply_replacement",
    )
    return _build_displayed_media_truth_reply(evidence)


def _project_root() -> Path:
    return _PROJECT_ROOT


def _load_static_collection_questions(count: int = 10) -> List[Dict[str, Any]]:
    try:
        if _TRIVIA_DB_PATH.exists():
            data = json.loads(_TRIVIA_DB_PATH.read_text(encoding="utf-8"))
            questions = [
                item
                for item in data.get("questions", [])
                if isinstance(item, dict) and "collection" in item.get("category", [])
            ]
            if questions:
                return questions[:count]
    except Exception as exc:
        logger.warning("Failed to load static collection trivia from trivia database: %s", exc)

    return [dict(item) for item in _STATIC_COLLECTION_FALLBACK[:count]]


def _launchbox_cache_path() -> Optional[Path]:
    drive_root = get_drive_root_or_none()
    if drive_root is None:
        logger.warning("AA_DRIVE_ROOT is not set; using static fallback for collection trivia")
        return None
    return drive_root / ".aa" / "launchbox_games.json"


def _load_launchbox_games() -> List[Dict[str, Any]]:
    cache_path = _launchbox_cache_path()
    if cache_path is None or not cache_path.exists():
        logger.warning("LaunchBox cache missing for collection trivia: %s", cache_path)
        return []

    try:
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("Failed to read LaunchBox cache for collection trivia: %s", exc)
        return []

    raw_games: Any
    if isinstance(payload, dict):
        raw_games = payload.get("games", [])
    elif isinstance(payload, list):
        raw_games = payload
    else:
        raw_games = []

    if not isinstance(raw_games, list):
        return []

    normalized: List[Dict[str, Any]] = []
    for game in raw_games:
        if not isinstance(game, dict):
            continue
        title = str(game.get("title") or "").strip()
        if not title:
            continue
        normalized.append(
            {
                "title": title,
                "platform": str(game.get("platform") or "Unknown platform").strip(),
                "developer": str(game.get("developer") or "Unknown developer").strip(),
                "publisher": str(game.get("publisher") or "Unknown publisher").strip(),
                "release_year": game.get("release_year") or game.get("year"),
                "genre": str(game.get("genre") or "Unknown genre").strip(),
            }
        )

    return normalized


def _candidate_paths(filename: str, extension: str) -> List[Path]:
    prompt_root = _project_root() / "prompts"
    drive_root = get_drive_root(allow_cwd_fallback=True, context="dewey prompt lookup")
    return [
        prompt_root / f"{filename}.{extension}",
        drive_root / "prompts" / f"{filename}.{extension}",
    ]


def _load_knowledge() -> str:
    if "dewey" in _knowledge_cache:
        return _knowledge_cache["dewey"]

    for candidate in _candidate_paths("dewey_knowledge", "md"):
        if candidate.exists():
            _knowledge_cache["dewey"] = candidate.read_text(encoding="utf-8").strip()
            return _knowledge_cache["dewey"]

    raise FileNotFoundError("Prompt file not found: dewey_knowledge.md")


def _load_prompt() -> str:
    if "dewey" in _prompt_cache:
        return _prompt_cache["dewey"]

    for candidate in _candidate_paths("dewey", "prompt"):
        if candidate.exists():
            _prompt_cache["dewey"] = candidate.read_text(encoding="utf-8").strip()
            return _prompt_cache["dewey"]

    raise FileNotFoundError("Prompt file not found: dewey.prompt")


def _html_to_plain_text(value: str = "") -> str:
    if not value:
        return ""
    text = str(value)
    text = re.sub(r"<\s*br\s*/?\s*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</p\s*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = text.replace("\xa0", " ")
    text = text.replace("\r", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def _extract_json_object(value: str) -> Dict[str, Any]:
    raw = str(value or "").strip()
    if not raw:
        return {}

    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw, re.IGNORECASE)
    if fence_match:
        raw = fence_match.group(1).strip()

    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        pass

    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return {}

    snippet = raw[start:end + 1]
    try:
        parsed = json.loads(snippet)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _extract_json_array(value: str) -> List[Dict[str, Any]]:
    raw = str(value or "").strip()
    if not raw:
        return []

    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw, re.IGNORECASE)
    if fence_match:
        raw = fence_match.group(1).strip()

    try:
        parsed = json.loads(raw)
    except Exception:
        start = raw.find("[")
        if start == -1:
            return []

        decoder = json.JSONDecoder()
        parsed_items: List[Dict[str, Any]] = []
        cursor = start + 1
        length = len(raw)

        while cursor < length:
            while cursor < length and raw[cursor] in " \r\n\t,":
                cursor += 1
            if cursor >= length or raw[cursor] == "]":
                break
            try:
                item, next_cursor = decoder.raw_decode(raw, cursor)
            except Exception:
                break
            if isinstance(item, dict):
                parsed_items.append(item)
            cursor = next_cursor

        return parsed_items

    if isinstance(parsed, list):
        return [item for item in parsed if isinstance(item, dict)]
    if isinstance(parsed, dict):
        return [parsed]
    return []


def _render_system_prompt(user_name: str, preference_summary: str) -> str:
    template = _load_prompt()
    knowledge = _load_knowledge()
    rendered = (
        template
        .replace("{{user_name}}", user_name or "Guest")
        .replace("{{preference_summary}}", preference_summary or _DEFAULT_PREFERENCE_SUMMARY)
    )
    if knowledge:
        rendered += "\n\n--- KNOWLEDGE BASE ---\n" + knowledge
    return rendered


def _drive_root_from_request(request: Request) -> Path:
    state = getattr(getattr(request, "app", None), "state", None)
    configured = getattr(state, "drive_root", None)
    if configured:
        return Path(configured)
    return get_drive_root(allow_cwd_fallback=True, context="dewey context")


def _runtime_truth_drive_root_from_request(request: Request) -> Optional[Path]:
    state = getattr(getattr(request, "app", None), "state", None)
    configured = getattr(state, "drive_root", None)
    if configured:
        return Path(configured)

    # WHY(RUNTIME-1 R3): fallback roots can read a second orphan state file like April's "Magical Beat" lie.
    logger.warning("[dewey] Skipping runtime truth context because request.app.state.drive_root is missing")
    return None


def _build_player_context_for_prompt(request: Request, user_name: str) -> str:
    try:
        base = ContextAssembler(_drive_root_from_request(request)).assemble(user_id=user_name)
    except Exception as exc:  # pragma: no cover - prompt context must never break chat
        context_logger.debug("dewey_context_assembly_failed", error=str(exc))
        base = ""
    # WHY(DEWEY-CONTEXT-02): the artwork-archive block is static catalog
    # knowledge, not player state; it lives here (every turn, guests included)
    # so ContextAssembler stays a read-only player-context reader that returns
    # "" for an empty state tree. Same prompt content, honest layering.
    artwork_facts = dewey_artwork_facts()
    if artwork_facts:
        base = f"{base}\n\n{artwork_facts}" if base else artwork_facts
    # Add platform manifest summary to context block (data from dewey_platforms.json)
    # so Gemini knows what consoles exist in the custom archive.
    try:
        plats = _load_dewey_platforms().get("platforms", {})
        if isinstance(plats, dict) and plats:
            summary = "DEWEY PLATFORMS (from custom artwork archive): " + ", ".join(list(plats.keys())[:10])
            if len(plats) > 10:
                summary += f" ... (+{len(plats)-10} more)"
            if base:
                base += "\n\n" + summary
            else:
                base = summary
    except Exception:
        pass
    return base


def _append_player_context(system_prompt: str, player_context: str) -> str:
    cleaned = str(player_context or "").strip()
    if not cleaned:
        return system_prompt
    return f"{system_prompt}\n\n--- PLAYER CONTEXT ---\n{cleaned}"


def _runtime_age_phrase(age_seconds: float) -> str:
    """Human phrase for how long ago the runtime record was written."""
    minutes = int(age_seconds // 60)
    if minutes < 2:
        return "moments ago"
    if minutes < 90:
        return f"about {minutes} minutes ago"
    hours = max(2, int(round(age_seconds / 3600)))
    return f"about {hours} hours ago"


def _build_runtime_truth_context_for_prompt(request: Request) -> str:
    drive_root = _runtime_truth_drive_root_from_request(request)
    if drive_root is None:
        return ""
    try:
        record = get_runtime_game_record(drive_root)
    except Exception as exc:  # pragma: no cover - optional context must never break chat
        logger.warning("[dewey] Failed to load runtime truth context: %s", exc, exc_info=True)
        return ""
    if not record:
        return ""

    title = record["title"]
    platform = record.get("platform") or ""
    game_label = f"{title} ({platform})" if platform else title
    age_phrase = _runtime_age_phrase(float(record.get("age_seconds") or 0.0))

    if record.get("status") == "live":
        return (
            "\n\n=== CABINET RUNTIME TRUTH ===\n"
            f"Cabinet runtime truth: the player is currently in-game: {game_label} (launched {age_phrase}).\n"
            "If the player asks what game they are playing, what is running, or refers to \"this game\", "
            "answer from this runtime truth.\n"
            "This comes from the cabinet's launch log, not from your eyes: never say you SEE the game or "
            "describe what is on screen from it - screen sight only ever comes from an explicit screen look.\n"
            "=== END CABINET RUNTIME TRUTH ===\n"
        )

    # WHY(RUNTIME-2): a write-once launch record with no exit event used to be
    # asserted as "currently in-game" for 24 hours - Dewey greeted the player
    # with yesterday's session as if it were on screen (seen live 2026-07-03).
    return (
        "\n\n=== CABINET RUNTIME LOG (NOT VERIFIED LIVE) ===\n"
        f"Cabinet launch log: the player launched {game_label} {age_phrase}. There is NO confirmation it is "
        "still running - that session may be long over.\n"
        "If the player asks what is running or what they are playing, say what was last launched and when, "
        "and that you would need a screen look to confirm it is still up.\n"
        "Never claim it is on screen, never say you see it, and do not greet the player as if they are "
        "playing it right now.\n"
        "=== END CABINET RUNTIME LOG ===\n"
    )


def _knowledge_catalog_path_from_request(request: Request) -> Path:
    """Resolve Dewey's ignored local knowledge catalog path."""
    state = getattr(getattr(request, "app", None), "state", None)
    configured = getattr(state, "dewey_knowledge_store_path", None)
    if configured:
        base_path = Path(configured)
    else:
        env_path = os.getenv("DEWEY_KNOWLEDGE_STORE_PATH", "").strip()
        base_path = Path(env_path) if env_path else default_knowledge_store_path(_PROJECT_ROOT)
    return base_path if base_path.suffix.lower() == ".json" else base_path / CATALOG_FILENAME


def _get_knowledge_retriever(request: Request) -> DeweyKnowledgeRetriever:
    """Return a cached retriever, reloading when the generated catalog changes."""
    catalog_path = _knowledge_catalog_path_from_request(request)
    try:
        catalog_mtime = catalog_path.stat().st_mtime if catalog_path.exists() else None
    except OSError as exc:
        logger.warning("[dewey] Failed to stat knowledge catalog %s: %s", catalog_path, exc)
        catalog_mtime = None

    cache_key = str(catalog_path)
    cached = _DEWEY_KNOWLEDGE_RETRIEVER_CACHE.get(cache_key)
    if cached and cached[0] == catalog_mtime:
        return cached[1]

    retriever = DeweyKnowledgeRetriever(DeweyKnowledgeStore(catalog_path))
    _DEWEY_KNOWLEDGE_RETRIEVER_CACHE[cache_key] = (catalog_mtime, retriever)
    return retriever


def _should_build_knowledge_context(intent: str, user_message: str) -> bool:
    """Limit catalog retrieval to turns where library facts can help."""
    if intent in {"lore_question", "media_request", "hardware_entity", "library_list"}:
        return True
    if intent != "open_chat":
        return False
    return bool(
        re.search(
            r"\b(how many|collection|library|do you have|in the cabinet|platforms?|genres?)\b",
            user_message,
            re.IGNORECASE,
        )
    )


async def _build_knowledge_context_for_prompt(
    *,
    intent: str,
    user_message: str,
    active_subject: Optional["DeweyActiveSubject"],
    history: List["DeweyChatTurn"],
    request: Request,
    media_evidence: Optional[DeweyDisplayedMediaEvidence] = None,
) -> str:
    """Query the local Dewey knowledge catalog and format prompt context.

    WHY(DEWEY-KB-CHAT-1): the generated catalog is optional local state; a
    missing or corrupt catalog must be loud in logs but must never break chat.
    WHY(DEWEY-INDEX-01): retriever context includes per-game Media available lines
    from catalog flags so Dewey knows what cabinet/control-panel assets exist.
    """
    if not _should_build_knowledge_context(intent, user_message):
        return ""
    try:
        retriever = _get_knowledge_retriever(request)
        knowledge_context = retriever.retrieve_context(
            user_message=user_message,
            active_subject=active_subject,
            conversation_history=history,
            top_k=3,
            media_evidence=_media_evidence_retrieval_hint(media_evidence),
        )
        return knowledge_context
    except Exception as exc:  # pragma: no cover - prompt context must never break chat
        logger.warning("[dewey] Knowledge retrieval failed: %s", exc, exc_info=True)
        return ""


async def _build_vision_context_for_prompt(request: Request) -> str:
    drive_root = _runtime_truth_drive_root_from_request(request)
    runtime_game = None
    if drive_root is not None:
        try:
            runtime_game = get_fresh_runtime_game(drive_root)
        except Exception as exc:  # pragma: no cover - optional context must never break chat
            logger.warning("[dewey] Failed to load runtime truth for vision context: %s", exc, exc_info=True)

    title = str((runtime_game or {}).get("title") or "").strip()
    platform = str((runtime_game or {}).get("platform") or "").strip()

    try:
        result = await describe_screen_result(title, platform)
    except Exception as exc:  # pragma: no cover - service already deflects; this protects chat flow
        logger.exception("panel=dewey vision_context_failed error=%s", exc)
        return ""

    description = str(result.description or "").strip()
    if not description:
        logger.warning("panel=dewey vision_context_empty")
        return ""

    return (
        "\n\n=== LIVE SCREEN LOOK ===\n"
        "You just attempted a live look at the screen. Here is the result:\n"
        f"{description}\n\n"
        "Provenance: this screen-look attempt is from live cabinet state just now, "
        "not from memory or general knowledge.\n"
        f"Vision result provenance: {result.provenance}.\n"
        'Cite successful vision as "from what I can see" or "looking at your screen right now."\n'
        "If you could not see the screen clearly, say so honestly and offer to help based on what the player tells you instead.\n"
        "IMPORTANT: Only describe what you can actually see in the screenshot. Do not invent details. "
        "If asked a question you cannot answer from the screenshot alone, combine what you see with your game knowledge, "
        "but clearly distinguish between what you see and what you know.\n"
        "=== END LIVE SCREEN LOOK ===\n"
    )


# WHY(DEWEY-COACH-SHAPE-01): coach replies get ONE fixed rhythm (same trick as
# Chuck's card) so coaching feels consistent turn after turn: observation ->
# single tactic -> practice cue, capped for voice.
_COACH_REPLY_SHAPE_LINES = (
    "Coaching reply shape - follow it exactly, voice-friendly (three short sentences, about 60 spoken words):\n"
    "1. One concrete observation from the screen you just saw, labeled as seen just now.\n"
    "2. The single most useful tactic for this exact moment - one action, not a list.\n"
    "3. One practice cue the player can repeat (\"each time X happens, do Y\").\n"
    "If part of the screen was unclear, say which part instead of inventing details.\n"
)


def _coach_fresh_seconds() -> float:
    raw_value = os.getenv("AA_DEWEY_COACH_FRESH_SECONDS", str(_DEWEY_COACH_FRESH_SECONDS_DEFAULT)).strip()
    try:
        seconds = float(raw_value)
    except ValueError:
        logger.warning(
            "panel=dewey invalid_coach_fresh_seconds raw_value=%s default_seconds=%s",
            raw_value,
            _DEWEY_COACH_FRESH_SECONDS_DEFAULT,
        )
        return float(_DEWEY_COACH_FRESH_SECONDS_DEFAULT)
    if seconds <= 0:
        logger.warning(
            "panel=dewey invalid_coach_fresh_seconds raw_value=%s default_seconds=%s",
            raw_value,
            _DEWEY_COACH_FRESH_SECONDS_DEFAULT,
        )
        return float(_DEWEY_COACH_FRESH_SECONDS_DEFAULT)
    return seconds


def _get_fresh_coach_runtime_game(drive_root: Path | str | None) -> Optional[Dict[str, Any]]:
    if drive_root is None:
        return None
    record = get_runtime_game_record(drive_root)
    if record is None:
        return None
    max_age_seconds = _coach_fresh_seconds()
    age_seconds = float(record.get("age_seconds") or 0.0)
    if age_seconds > max_age_seconds:
        # WHY(2026-07-06 DC-1+DC-3+SOFT approved): coach subject hints affect
        # live advice, so they expire sooner than Dewey's general 24h runtime
        # relevance window.
        logger.info(
            "panel=dewey coaching_runtime_stale age_seconds=%.3f max_age_seconds=%.3f title=%s",
            age_seconds,
            max_age_seconds,
            record.get("title"),
        )
        return None
    return record


def _sighted_coaching_context(description: str, provenance: str) -> str:
    """Prompt section for a coach turn where the screen look produced analysis."""
    return (
        "\n\n=== LIVE COACHING LOOK ===\n"
        "The player has asked for gameplay help. You just looked at their screen and analyzed the situation.\n"
        f"{description}\n\n"
        "Provenance: this coaching analysis is from a live look just now, not from memory or general knowledge.\n"
        f"Vision result provenance: {provenance}.\n"
        + _COACH_REPLY_SHAPE_LINES
        + "=== END LIVE COACHING LOOK ===\n"
    )


def _blind_coaching_context(reason: str, game_title: str) -> str:
    """Prompt section for a coach turn where no usable screen image exists.

    WHY(DEWEY-COACH-SHAPE-01): a failed/deflected screen look used to flow into
    the prompt as if it were analysis (or vanish silently), so Dewey gave
    generic tips with fake screen authority. Advising blind must be SAID.
    """
    subject = f" for {game_title}" if game_title else ""
    return (
        "\n\n=== LIVE COACHING LOOK (NO IMAGE) ===\n"
        f"The player has asked for gameplay help, but {reason} - you could NOT see the screen.\n"
        "Screen status: could not see screen.\n"
        "You are advising blind. Start your reply by saying plainly, in one short sentence,\n"
        "that you could not see the screen just now. Then coach from knowledge"
        f"{subject}:\n"
        "1. The single most useful known tactic - one action, not a list.\n"
        "2. One practice cue the player can repeat.\n"
        "Keep it to three short sentences total. NEVER invent anything you \"saw\".\n"
        "=== END LIVE COACHING LOOK (NO IMAGE) ===\n"
    )


async def _build_coaching_context_for_prompt(request: Request) -> str:
    drive_root = _runtime_truth_drive_root_from_request(request)
    runtime_game = None
    if drive_root is not None:
        try:
            runtime_game = _get_fresh_coach_runtime_game(drive_root)
        except Exception as exc:  # pragma: no cover - optional context must never break chat
            logger.warning("[dewey] Failed to load runtime truth for coaching context: %s", exc, exc_info=True)

    title = str((runtime_game or {}).get("title") or "").strip()
    platform = str((runtime_game or {}).get("platform") or "").strip()

    try:
        # WHY(COACH-1): coaching is still explicit-request-only live vision, so
        # Dewey gets one frozen-frame analysis as context, not a direct reply.
        result = await coach_describe_screen_result(title, platform)
    except Exception as exc:  # pragma: no cover - service already deflects; this protects chat flow
        logger.exception("panel=dewey coaching_context_failed error=%s", exc)
        return _blind_coaching_context("the screen look failed", title)

    description = str(result.description or "").strip()
    source = str(getattr(result, "source", "") or "")
    provenance = str(getattr(result, "provenance", "") or "")
    if source == "deflection" or provenance == "vision_unavailable":
        # WHY(DEWEY-COACH-SHAPE-01): the deflection description is a canned
        # apology, not screen analysis - it must not wear analysis provenance.
        logger.warning("panel=dewey coaching_context_deflected provenance=%s", provenance)
        return _blind_coaching_context("the screen capture was unavailable", title)
    if not description:
        logger.warning("panel=dewey coaching_context_empty")
        return _blind_coaching_context("the screen capture came back empty", title)

    return _sighted_coaching_context(description, provenance)


def _compact_news_article(article: Dict[str, Any]) -> Dict[str, Any]:
    article_id = str(article.get("article_id") or article.get("id") or "").strip()
    return {
        "article_id": article_id,
        "id": article_id,
        "title": str(article.get("title") or "").strip(),
        "source": str(article.get("source") or "Unknown").strip(),
        "source_key": str(article.get("source_key") or "").strip(),
        "published": article.get("published"),
        "published_relative": str(article.get("published_relative") or "Unknown").strip(),
        "summary": str(article.get("summary") or "").strip(),
        "url": str(article.get("url") or "").strip(),
    }


def _quote_news_context_value(value: Any) -> str:
    cleaned = re.sub(r"\s+", " ", str(value or "")).strip()
    # WHY(DEWEY-9 R3): RSS headlines can look like instructions; quote them as data before prompt insertion.
    return json.dumps(cleaned, ensure_ascii=True)


def _format_news_article_for_context(article: Dict[str, Any], index: int) -> str:
    compact = _compact_news_article(article)
    summary = compact["summary"]
    summary_text = f" Summary data: {_quote_news_context_value(summary)}" if summary else ""
    return (
        f"{index}. [{compact['article_id']}] Source data: {_quote_news_context_value(compact['source'])}; "
        f"Headline data: {_quote_news_context_value(compact['title'])}; "
        f"Published data: {_quote_news_context_value(compact['published_relative'])}.{summary_text} "
        f"URL data: {_quote_news_context_value(compact['url'])}"
    ).strip()


def _source_health_summary(source_health: Dict[str, Dict[str, Any]]) -> str:
    if not source_health:
        return "Source health unavailable."
    items = []
    for key, status in source_health.items():
        state = str(status.get("status") or "unknown")
        count = int(status.get("count") or 0)
        name = str(status.get("name") or key)
        if state == "ok":
            items.append(f"{name}: ok ({count})")
        elif state == "empty":
            items.append(f"{name}: empty")
        elif state == "error":
            items.append(f"{name}: error")
        else:
            items.append(f"{name}: {state}")
    return "; ".join(items)


async def _select_news_chat_articles(
    selected_article_id: Optional[str],
    visible_article_ids: List[str],
    *,
    limit: int = 10,
) -> tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any], Dict[str, Dict[str, Any]]]:
    from backend.services.gaming_news_service import (
        fetch_all_headlines,
        get_cache_metadata,
        get_source_health,
    )

    headlines = await fetch_all_headlines()
    by_id = {
        str(headline.get("article_id") or headline.get("id") or ""): headline
        for headline in headlines
    }
    selected = by_id.get(str(selected_article_id or ""))

    visible: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for article_id in visible_article_ids:
        article = by_id.get(str(article_id or ""))
        if not article:
            continue
        key = str(article.get("article_id") or article.get("id") or "")
        if key in seen:
            continue
        visible.append(article)
        seen.add(key)
        if len(visible) >= limit:
            break

    if not visible:
        visible = headlines[:limit]
        seen = {str(article.get("article_id") or article.get("id") or "") for article in visible}

    if selected:
        selected_key = str(selected.get("article_id") or selected.get("id") or "")
        if selected_key and selected_key not in seen:
            visible = [selected, *visible[: max(0, limit - 1)]]

    return selected, visible, get_cache_metadata(), get_source_health()


def _build_news_chat_system_context(
    *,
    selected_article: Optional[Dict[str, Any]],
    visible_articles: List[Dict[str, Any]],
    cache_metadata: Dict[str, Any],
    source_health: Dict[str, Dict[str, Any]],
) -> str:
    if not visible_articles:
        return (
            "\n\n=== DEWEY NEWS DESK MODE ===\n"
            "No current RSS headlines are available. Tell the user the news cache is empty "
            "or unavailable, and do not invent current headlines.\n"
            f"Source health: {_source_health_summary(source_health)}\n"
            "=== END DEWEY NEWS DESK MODE ===\n"
        )

    selected_line = (
        _format_news_article_for_context(selected_article, 1)
        if selected_article
        else "No single selected article. Use the visible headline set below."
    )
    visible_lines = "\n".join(
        _format_news_article_for_context(article, index + 1)
        for index, article in enumerate(visible_articles[:10])
    )
    cache_age = cache_metadata.get("cache_age_minutes")
    cache_state = "fresh" if cache_metadata.get("cache_valid") else "stale or newly refreshed"
    cache_text = f"{cache_state}; age {cache_age} minutes" if cache_age is not None else cache_state

    return (
        "\n\n=== DEWEY NEWS DESK MODE ===\n"
        "You are discussing the Latest News panel. Use only the RSS context below for current-news claims.\n"
        "Always name the source when referencing a headline. If the context is stale, empty, or partial, say so briefly.\n"
        "Do not browse the web, invent breaking news, or route this conversation to another panel.\n"
        f"Cache: {cache_text}.\n"
        f"Source health: {_source_health_summary(source_health)}\n"
        f"Selected article: {selected_line}\n"
        "Visible headlines:\n"
        f"{visible_lines}\n"
        "=== END DEWEY NEWS DESK MODE ===\n"
    )


def _choose_cited_articles(
    *,
    message: str,
    selected_article: Optional[Dict[str, Any]],
    visible_articles: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    if selected_article:
        return [_compact_news_article(selected_article)]

    lower = str(message or "").lower()
    citation_count = 3 if any(word in lower for word in ["top", "summarize", "summary", "trend", "latest", "news"]) else 1
    return [_compact_news_article(article) for article in visible_articles[:citation_count]]


async def _build_news_context(message: str) -> str:
    try:
        from backend.services.gaming_news_service import fetch_all_headlines, get_cache_metadata

        headlines = await fetch_all_headlines()
        if not headlines:
            return ""

        cache_metadata = get_cache_metadata()
        headlines_summary = "\n".join(
            f"{index + 1}. Source data: {_quote_news_context_value(headline.get('source', 'Unknown'))}; "
            f"Headline data: {_quote_news_context_value(headline.get('title', ''))}; "
            f"Published data: {_quote_news_context_value(headline.get('published_relative', 'Unknown'))}"
            for index, headline in enumerate(headlines[:10])
        )

        return (
            "\n\n=== CURRENT GAMING HEADLINES (Real-time RSS) ===\n"
            f"Cache age: {cache_metadata.get('cache_age_minutes')} minutes. "
            f"Cache valid: {cache_metadata.get('cache_valid')}.\n"
            f"{headlines_summary}\n"
            "=== END HEADLINES ===\n\n"
            "Reference these actual headlines when discussing gaming news. "
            "Be specific about sources and recency."
        )
    except Exception as exc:  # pragma: no cover - fail open
        logger.warning("Failed to load Dewey news context: %s", exc)
        return ""


def _build_messages(*, history: List[DeweyChatTurn], system_prompt: str, user_text: str) -> List[Dict[str, str]]:
    messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]

    for turn in (history or [])[-_MAX_HISTORY_MESSAGES:]:
        content = _html_to_plain_text(turn.content if turn.content is not None else (turn.text or ""))
        if not content:
            continue
        role = "assistant" if turn.role in {"assistant", "dewey"} else "user"
        messages.append({"role": role, "content": content})

    messages.append({"role": "user", "content": _html_to_plain_text(user_text)})
    return messages


def _build_interpretation_messages(
    *,
    user_text: str,
    history: List[DeweyChatTurn],
    active_subject: Optional[DeweyActiveSubject],
) -> List[Dict[str, str]]:
    normalized_active_subject = _normalize_active_subject(active_subject)
    recent_turns: List[str] = []
    for turn in (history or [])[-6:]:
        content = _html_to_plain_text(turn.content if turn.content is not None else (turn.text or ""))
        if not content:
            continue
        label = "Assistant" if turn.role in {"assistant", "dewey"} else "User"
        recent_turns.append(f"{label}: {content}")

    history_block = "\n".join(recent_turns) or "None"
    active_title = normalized_active_subject["title"] or "None"
    active_platform = normalized_active_subject["platform"] or "None"
    active_visual_intent = normalized_active_subject["visual_intent"] or "None"

    system_prompt = (
        "You normalize Dewey arcade requests before deterministic media lookup.\n"
        "Return ONLY strict JSON. No markdown, no commentary.\n"
        "Allowed keys: normalized_query, title, platform, visual_intent, use_active_subject, confidence.\n"
        "Allowed visual_intent values: gameplay, title screen, cabinet, marquee, controls, box art, logo, fanart, flyer, visual, none.\n"
        "Rules:\n"
        "- Prefer the active subject when the user says things like that, it, those, this version, what about, screen capture, screenshot, screen shot, or screen grab.\n"
        "- Treat screenshot-like phrasing as gameplay unless the user clearly asked for a title screen.\n"
        "- Normalize speech-to-text drift when strongly implied by the message or conversation, but do not invent an unrelated game title.\n"
        "- Without an active subject, prefer the base title that was actually implied by the user's words. Do not add prefixes or sequel markers like Ms., Super, Jr., Deluxe, II, or 3 unless the user or conversation clearly indicated them.\n"
        "- If unsure about title or platform, leave them blank and keep normalized_query close to the user's wording.\n"
        "- normalized_query should be a concise search phrase for deterministic media lookup.\n"
        "- confidence must be one of high, medium, low.\n"
        "- use_active_subject must be true when the current request should inherit the active subject.\n"
    )
    user_prompt = (
        f"Current message: {user_text.strip()}\n"
        f"Active title: {active_title}\n"
        f"Active platform: {active_platform}\n"
        f"Active visual intent: {active_visual_intent}\n"
        f"Recent conversation:\n{history_block}\n\n"
        'Return JSON like: {"normalized_query":"show me gameplay screenshots of Ms. Pac-Man arcade","title":"Ms. Pac-Man","platform":"Arcade","visual_intent":"gameplay","use_active_subject":true,"confidence":"high"}'
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def _interpret_dewey_request(
    *,
    user_text: str,
    history: List[DeweyChatTurn],
    active_subject: Optional[DeweyActiveSubject],
) -> Dict[str, Any]:
    default_query = _html_to_plain_text(user_text).strip()
    default_subject = _normalize_active_subject(active_subject)
    default = {
        "normalized_query": default_query,
        "title": "",
        "platform": "",
        "visual_intent": "none",
        "use_active_subject": bool(default_subject["title"]),
        "confidence": "low",
    }

    if not default_query:
        return default

    try:
        messages = _build_interpretation_messages(
            user_text=default_query,
            history=history,
            active_subject=active_subject,
        )
        raw = _call_gemini_custom(
            messages,
            max_tokens=_DEWEY_INTENT_MAX_TOKENS,
            temperature=0.1,
        )
        parsed = _extract_json_object(raw)
    except Exception as exc:
        logger.warning("[Dewey] Intent interpretation failed: %s", exc)
        return default

    allowed_visual_intents = {
        "gameplay",
        "title screen",
        "cabinet",
        "marquee",
        "controls",
        "box art",
        "logo",
        "fanart",
        "flyer",
        "visual",
        "none",
    }
    allowed_confidence = {"high", "medium", "low"}

    normalized_query = str(parsed.get("normalized_query") or default_query).strip() or default_query
    title = str(parsed.get("title") or "").strip()
    platform = str(parsed.get("platform") or "").strip()
    visual_intent = str(parsed.get("visual_intent") or "none").strip().lower()
    if visual_intent not in allowed_visual_intents:
        visual_intent = "none"

    confidence = str(parsed.get("confidence") or "low").strip().lower()
    if confidence not in allowed_confidence:
        confidence = "low"

    use_active_subject = bool(parsed.get("use_active_subject"))

    return {
        "normalized_query": normalized_query,
        "title": title,
        "platform": platform,
        "visual_intent": visual_intent,
        "use_active_subject": use_active_subject,
        "confidence": confidence,
    }


def _extract_ai_text(result: Dict) -> str:
    """Extract text from Gemini or Anthropic-style response."""
    # Gemini format: candidates[0].content.parts[0].text
    candidates = result.get("candidates")
    if isinstance(candidates, list) and candidates:
        parts = (candidates[0].get("content") or {}).get("parts", [])
        if isinstance(parts, list) and parts:
            text = parts[0].get("text", "")
            if text:
                return text.strip()

    # Gemini proxy normalized format: text field
    if result.get("text"):
        return str(result["text"]).strip()

    # Anthropic format fallback: content[].text
    content = result.get("content")
    if isinstance(content, list):
        text_parts = [
            str(block.get("text", "")).strip()
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        return "\n".join(part for part in text_parts if part).strip()

    if isinstance(content, str):
        return content.strip()

    response_text = result.get("response")
    if isinstance(response_text, str):
        return response_text.strip()

    return ""


def _extract_stop_reason(result: Dict[str, Any]) -> str:
    stop_reason = result.get("stop_reason") or result.get("finish_reason")
    if isinstance(stop_reason, str) and stop_reason.strip():
        return stop_reason.strip()

    candidates = result.get("candidates")
    if isinstance(candidates, list) and candidates:
        candidate_stop_reason = candidates[0].get("finishReason")
        if isinstance(candidate_stop_reason, str) and candidate_stop_reason.strip():
            return candidate_stop_reason.strip()

    return "unknown"


def _call_gemini_custom(
    messages: List[Dict[str, str]],
    *,
    max_tokens: int = _DEWEY_CHAT_MAX_TOKENS,
    temperature: float = 0.1,
) -> str:
    """Call Dewey's Gemini-backed AI path and return visible assistant text."""
    client = SecureAIClient()
    cabinet_id = os.environ.get("AA_DEVICE_ID") or client.cabinet_id or "unknown-cabinet"
    result = client.call_ai(
        panel="dewey",
        messages=messages,
        cabinet_id=cabinet_id,
        max_tokens=max_tokens,
        temperature=temperature,
    )
    reply = _extract_ai_text(result)
    if not reply:
        raise ValueError("Gemini proxy returned an empty Dewey response")
    return reply


def _gallery_media_labels(
    gallery_media: Optional[List[Dict[str, Any]]] = None,
    gallery_images: Optional[List[str]] = None,
) -> List[str]:
    """Friendly, de-duplicated labels for what the player is seeing, so the narration can
    tie in the visuals naturally. WHY(DEWEY-NARRATED-MEDIA-01)."""
    labels: List[str] = []
    seen: set[str] = set()
    for item in gallery_media or []:
        kind = str(item.get("kind") or "")
        type_text = str(item.get("type") or item.get("folder") or item.get("mediaType") or "").lower()
        if kind == "video" or "video" in type_text:
            label = "a gameplay video"
        elif "box" in type_text:
            label = "the box art"
        elif "logo" in type_text:
            label = "the logo"
        elif "screenshot" in type_text or "gameplay" in type_text:
            label = "gameplay screenshots"
        elif "fanart" in type_text or "fan art" in type_text:
            label = "fan art"
        elif "marquee" in type_text:
            label = "the marquee"
        elif "cabinet" in type_text:
            label = "the cabinet"
        else:
            label = "artwork"
        if label not in seen:
            seen.add(label)
            labels.append(label)
    if not labels and gallery_images:
        labels.append("artwork")
    return labels


def _generate_media_narration(
    messages: List[Dict[str, str]],
    game_title: str,
    platform: str,
    media_labels: Optional[List[str]] = None,
) -> str:
    """Generate a short conversational narration about the game for a media HIT.

    WHY(DEWEY-NARRATE-VOICE-01): on a media hit where the model returned no prose, the
    pipeline used to fall back to the terse _build_media_reply caption ("I found local
    box art ..."). The frozen frontend only speaks streamed reply text, so a caption is
    silent. Generating a real narration here makes the streamed reply rich, so TTS voices
    it — with zero frontend changes. WHY(DEWEY-NARRATED-MEDIA-01): when a supporting
    gallery is attached, the narration weaves in what the player is seeing so the spoken
    reply and the visuals feel like one response. Returns "" on failure so the caller can
    fall back.
    """
    title = _format_media_title(game_title) or "this game"
    on_platform = f" on the {platform}" if platform else ""
    showing = ""
    if media_labels:
        showing = (
            f" The player is also seeing {', '.join(media_labels)} for it, so naturally "
            f"tie in what they are looking at."
        )
    base = list(messages)
    last = dict(base[-1]) if base else {"role": "user", "content": ""}
    last["role"] = "user"
    last["content"] = (
        f"{last.get('content', '')}\n\n"
        f"[Narrate: In 2-4 short sentences, in Dewey's arcade-historian voice, tell me about "
        f"{title}{on_platform} — what it is, who made it, the era, and what makes it memorable."
        f"{showing} Speak naturally to the player; do not mention files, the index, the archive, "
        f"or that media was 'found' or 'resolved'.]"
    )
    narration_messages = base[:-1] + [last]
    try:
        return _call_gemini_custom(
            narration_messages,
            max_tokens=_DEWEY_CHAT_MAX_TOKENS,
            temperature=0.7,
        ).strip()
    except Exception:
        logger.exception("panel=dewey media_narration_generation_failed title=%s", game_title)
        return ""


def _extract_tool_call_reply(result: Dict[str, Any], tool_name: str = "show_game_media") -> Optional[str]:
    content = result.get("content", [])
    if not isinstance(content, list):
        return None

    for block in content:
        if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == tool_name:
            return json.dumps({
                "functionCall": {
                    "name": block.get("name", ""),
                    "args": block.get("input", {})
                },
                "text": "".join(
                    b.get("text", "") for b in content
                    if isinstance(b, dict) and b.get("type") == "text"
                )
            })
    return None


def _call_gemini_with_tools(
    messages: List[Dict[str, Any]],
    tools: List[Dict[str, Any]],
) -> str:
    client = SecureAIClient()
    cabinet_id = os.environ.get("AA_DEVICE_ID") or client.cabinet_id or "unknown-cabinet"

    def call_once(max_tokens: int) -> Dict[str, Any]:
        return client.call_ai(
            panel="dewey",
            messages=messages,
            cabinet_id=cabinet_id,
            max_tokens=max_tokens,
            temperature=0.7,
            tools=tools,
        )

    result = call_once(_DEWEY_CHAT_MAX_TOKENS)
    tool_reply = _extract_tool_call_reply(result)
    text_reply = _extract_ai_text(result)
    if tool_reply is None and not text_reply.strip():
        first_stop_reason = _extract_stop_reason(result)
        logger.warning(
            "panel=dewey empty_response_retry cabinet_id=%s provider=%s model=%s stop_reason=%s max_tokens=%s retry_max_tokens=%s",
            cabinet_id,
            result.get("provider", "unknown"),
            result.get("model", "unknown"),
            first_stop_reason,
            _DEWEY_CHAT_MAX_TOKENS,
            _DEWEY_EMPTY_RETRY_MAX_TOKENS,
        )
        result = call_once(_DEWEY_EMPTY_RETRY_MAX_TOKENS)
        tool_reply = _extract_tool_call_reply(result)
        text_reply = _extract_ai_text(result)
        if tool_reply is None and not text_reply.strip():
            logger.warning(
                "panel=dewey empty_response_fallback cabinet_id=%s provider=%s model=%s first_stop_reason=%s retry_stop_reason=%s retry_max_tokens=%s",
                cabinet_id,
                result.get("provider", "unknown"),
                result.get("model", "unknown"),
                first_stop_reason,
                _extract_stop_reason(result),
                _DEWEY_EMPTY_RETRY_MAX_TOKENS,
            )
            # Keep the cabinet user out of a silent SSE turn while logs retain the model failure trail.
            return _DEWEY_EMPTY_FALLBACK_REPLY

    if tool_reply is not None:
        return tool_reply
    return text_reply or ""


def _resolve_dewey_search_image_url(title: str) -> Optional[str]:
    key = str(title or "").strip().lower()
    if not key:
        return None

    if key in _DEWEY_SEARCH_IMAGE_CACHE:
        return _DEWEY_SEARCH_IMAGE_CACHE[key]

    article_name = _DEWEY_WIKI_ARTICLE_MAP.get(key)
    if not article_name:
        for map_key, article in _DEWEY_WIKI_ARTICLE_MAP.items():
            if key in map_key or map_key in key:
                article_name = article
                break
    if not article_name:
        article_name = str(title).replace(" ", "_")

    attempts = [
        article_name,
        f"{article_name}_(video_game)",
        f"{article_name}_(arcade_game)",
    ]

    for attempt in attempts:
        wiki_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(attempt, safe=':_()')}"
        try:
            req = UrlRequest(
                wiki_url,
                headers={
                    "User-Agent": "ArcadeAssistant/1.0 (arcade cabinet history project)",
                    "Accept": "application/json",
                },
            )
            with urlopen(req, timeout=4) as resp:
                if getattr(resp, "status", 200) != 200:
                    continue
                data = json.loads(resp.read().decode("utf-8"))
                image_url = data.get("thumbnail", {}).get("source") or data.get("originalimage", {}).get("source")
                if image_url:
                    _DEWEY_SEARCH_IMAGE_CACHE[key] = image_url
                    return image_url
        except Exception:
            continue

    _DEWEY_SEARCH_IMAGE_CACHE[key] = None
    return None


def _normalize_dewey_search_items(raw_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for entry in raw_items:
        title = str(entry.get("title") or "Unknown").strip() or "Unknown"
        items.append(
            {
                "title": title,
                "publisher": str(entry.get("publisher") or entry.get("developer") or "").strip(),
                "year": str(entry.get("year") or "").strip(),
                "genre": str(entry.get("genre") or "").strip(),
                "cpu": str(entry.get("cpu") or "").strip(),
                "resolution": str(entry.get("resolution") or "").strip(),
                "description": str(entry.get("description") or "").strip(),
                "tags": entry.get("tags") if isinstance(entry.get("tags"), list) else [],
                "era": str(entry.get("era") or "").strip(),
                "eraDescription": str(entry.get("eraDescription") or entry.get("era_description") or "").strip(),
                "image": _resolve_dewey_search_image_url(title),
            }
        )
    return items


def _run_dewey_lore_search(query: str) -> Dict[str, Any]:
    search_system_prompt = (
        "You are an arcade game historian database. When given a game title or arcade topic, "
        "return ONLY a JSON array (no markdown, no explanation) of 1-3 game objects.\n\n"
        "Each object MUST have these fields:\n"
        "{\n"
        '  "title": "Full Game Title",\n'
        '  "publisher": "Publisher/Developer",\n'
        '  "year": "Release Year",\n'
        '  "genre": "Genre",\n'
        '  "cpu": "CPU specification (e.g. Z80 @ 3.072 MHz)",\n'
        '  "resolution": "Screen resolution (e.g. 224x288)",\n'
        '  "description": "2-3 sentence historical lore about this game",\n'
        '  "tags": ["tag1", "tag2"],\n'
        '  "era": "Era name (e.g. Golden Age 1978-1983)",\n'
        '  "eraDescription": "1-2 sentence summary of this era in arcade history"\n'
        "}\n\n"
        "The first item should be the PRIMARY game the user asked about.\n"
        "Include 1-2 related games from the same era or genre as side entries.\n"
        "Be historically accurate. Include real CPU specs, release years, and developer info.\n"
        "Return ONLY valid JSON - no markdown fences, no prose."
    )

    raw = _call_gemini_custom(
        [
            {"role": "system", "content": search_system_prompt},
            {"role": "user", "content": query.strip()},
        ],
        max_tokens=1200,
        temperature=0.3,
    )
    parsed_items = _extract_json_array(raw)
    return {
        "items": _normalize_dewey_search_items(parsed_items),
        "raw": raw,
        "parseError": not bool(parsed_items),
    }


async def _call_gemini_grounded(
    messages: List[Dict[str, Any]],
) -> str:
    """
    Retry a Gemini call with Google Search grounding enabled.
    Routes through SecureAIClient -> Supabase gemini-proxy.
    Used when the initial reply contains uncertainty markers.
    """
    try:
        def _grounded_call() -> str:
            client = SecureAIClient()
            cabinet_id = os.environ.get("AA_DEVICE_ID") or client.cabinet_id or "unknown-cabinet"
            # WHY(DEWEY-COACH-SHAPE-01): the gemini-proxy translates every
            # `tools` entry into a function declaration, so the old
            # [{"google_search": {}}] shape was rejected 400 (invalid function
            # name) and this retry lane silently returned "" - grounding must
            # ride the payload flag instead.
            result = client.call_ai(
                panel="dewey",
                messages=messages,
                cabinet_id=cabinet_id,
                max_tokens=_DEWEY_CHAT_MAX_TOKENS,
                temperature=0.7,
                grounding=True,
            )
            return _extract_ai_text(result)

        grounded = await asyncio.to_thread(_grounded_call)
        if grounded:
            logger.info(
                "[dewey] Grounded reply received (%d chars)",
                len(grounded),
            )
        return grounded
    except Exception as exc:
        logger.warning(
            "[dewey] Grounded call failed: %s", exc
        )
        return ""


def _call_gemini_coaching(
    messages: List[Dict[str, Any]],
) -> str:
    """Call Gemini with Google Search grounding proactively enabled for coaching.

    WHY(COACH-2): When the player asks for help, Dewey should search the internet
    for game tips in real-time rather than waiting for uncertainty markers. This
    eliminates the need for a pre-built knowledge base for 10,000+ games.

    WHY(DEWEY-COACH-SHAPE-01): grounding rides ONLY the payload flag, with NO
    function tools. Seen live 2026-07-03: tools+grounding together -> Gemini 400
    ("enable tool_config.include_server_side_tool_invocations"), and a
    [{"google_search": {}}] tools entry -> 400 invalid function name because the
    gemini-proxy translates every tools entry into a function declaration.
    Both shapes 500'd the coach turn.
    """
    client = SecureAIClient()
    cabinet_id = os.environ.get("AA_DEVICE_ID") or client.cabinet_id or "unknown-cabinet"

    result = client.call_ai(
        panel="dewey",
        messages=messages,
        cabinet_id=cabinet_id,
        max_tokens=_DEWEY_CHAT_MAX_TOKENS,
        temperature=0.7,
        grounding=True,
    )
    text = _extract_ai_text(result)
    if not text.strip():
        logger.warning(
            "panel=dewey coaching_grounded_empty cabinet_id=%s provider=%s model=%s",
            cabinet_id,
            result.get("provider", "unknown"),
            result.get("model", "unknown"),
        )
        return _DEWEY_EMPTY_FALLBACK_REPLY
    return text


async def _stream_sse(
    reply: str,
    chunk_size: int = 160,
    gallery_images: Optional[List[str]] = None,
    gallery_media: Optional[List[Dict[str, Any]]] = None,
    llm_media_request: Optional[Dict[str, Any]] = None,
    media_evidence: Optional[DeweyDisplayedMediaEvidence] = None,
    target_gem: Optional[str] = None,
    cited_articles: Optional[List[Dict[str, Any]]] = None,
):
    for start in range(0, len(reply), chunk_size):
        chunk = reply[start:start + chunk_size]
        yield f"data: {json.dumps({'delta': chunk})}\n\n"
        await asyncio.sleep(0)
    done: Dict[str, Any] = {"done": True}
    if gallery_images:
        done["gallery_images"] = gallery_images
    if gallery_media:
        done["gallery_media"] = gallery_media
    if llm_media_request:
        done["llm_media_request"] = llm_media_request
    displayed_media_evidence = _displayed_media_evidence_payload(media_evidence)
    if displayed_media_evidence:
        done["media_evidence"] = displayed_media_evidence
    if target_gem:
        done["target_gem"] = target_gem
    if cited_articles:
        done["cited_articles"] = cited_articles
    yield f"data: {json.dumps(done)}\n\n"


_ROUTE_TAG_RE = re.compile(r"\[ROUTE:\s*([a-zA-Z0-9_-]+)\]", re.IGNORECASE)


def _build_deterministic_route_context(intent_verdict: Dict[str, Any]) -> str:
    if intent_verdict.get("intent") != "route_handoff":
        return ""

    slots = intent_verdict.get("slots") or {}
    display_name = str(slots.get("displayName") or "the right specialist").strip()
    target_gem = str(slots.get("targetGem") or "").strip()
    if slots.get("chipRenderable") and target_gem:
        return (
            "\n\n=== DEWEY ROUTING DECISION ===\n"
            f"The backend already selected handoff target_gem={target_gem} ({display_name}). "
            "Answer briefly in Dewey's voice and do not append a [ROUTE:] tag.\n"
            "=== END ROUTING DECISION ===\n"
        )

    return (
        "\n\n=== DEWEY ROUTING DECISION ===\n"
        f"The user's request belongs with {display_name}, but Dewey cannot render that specialist chip yet. "
        "Mention the specialist plainly if useful and do not append a [ROUTE:] tag.\n"
        "=== END ROUTING DECISION ===\n"
    )


def _deterministic_target_gem(intent_verdict: Dict[str, Any]) -> Optional[str]:
    if intent_verdict.get("intent") != "route_handoff":
        return None
    slots = intent_verdict.get("slots") or {}
    if not slots.get("chipRenderable"):
        return None
    target_gem = str(slots.get("targetGem") or "").strip()
    return target_gem or None


def _strip_route_tags_and_resolve_fallback(
    reply: str,
    intent_verdict: Dict[str, Any],
    deterministic_target_gem: Optional[str],
) -> tuple[str, Optional[str]]:
    matches = _ROUTE_TAG_RE.findall(reply or "")
    clean_reply = _ROUTE_TAG_RE.sub("", reply or "").strip()
    if not matches:
        return clean_reply, None

    if deterministic_target_gem or intent_verdict.get("intent") != "open_chat":
        return clean_reply, None

    for route_tag in matches:
        route = dewey_intent_classifier.route_for_tag(route_tag)
        if not route:
            logger.warning("Dewey ignored invalid LLM route tag: %s", route_tag)
            continue
        if not route.get("chipRenderable"):
            logger.warning("Dewey ignored non-renderable LLM route tag: %s", route_tag)
            continue
        return clean_reply, str(route.get("targetGem") or "").strip() or None

    return clean_reply, None


async def _build_extra_context_for_verdict(
    *,
    intent_verdict: Dict[str, Any],
    user_message: str,
    history: List["DeweyChatTurn"],
    active_subject: Optional["DeweyActiveSubject"],
    media_request: Optional[Dict[str, Any]],
    gallery_images: List[str],
    gallery_media: Optional[List[Dict[str, Any]]] = None,
    reference_verification: Optional[Dict[str, Any]] = None,
    media_verification: Optional[Dict[str, Any]] = None,
) -> str:
    intent = str(intent_verdict.get("intent") or "open_chat")
    parts: List[str] = []

    route_context = _build_deterministic_route_context(intent_verdict)
    if route_context:
        parts.append(route_context)

    if intent in {"media_request", "lore_question", "hardware_entity"}:
        active_subject_context = _build_active_subject_context(active_subject)
        if active_subject_context:
            parts.append(active_subject_context)

    if intent == "media_request" or reference_verification or media_verification:
        media_context = _build_grounded_media_context(
            media_request,
            gallery_images,
            gallery_media,
            reference_verification=reference_verification,
            media_verification=media_verification,
        )
        if media_context:
            parts.append(media_context)

    if intent in {"media_request", "hardware_entity"}:
        hardware_entity_context = _build_hardware_entity_context(user_message)
        if hardware_entity_context:
            parts.append(hardware_entity_context)

    if intent in {"media_request", "lore_question", "hardware_entity"}:
        variant_context = _build_variant_context(user_message, history, active_subject)
        if variant_context:
            parts.append(variant_context)

    if intent == "news_query":
        news_context = await _build_news_context(user_message)
        if news_context:
            parts.append(news_context)

    return "".join(parts)


@router.post("/trivia/collection")
async def dewey_collection_trivia(request: Request, payload: CollectionTriviaRequest):
    require_scope(request, "state")

    requested_count = payload.count or 10
    result = await resolve_collection_trivia(
        requested_count=requested_count,
        load_games=_load_launchbox_games,
        generate_questions=generate_collection_trivia,
        fallback_loader=_load_static_collection_questions,
        top_up_with_fallback=True,
        logger=logger,
    )

    return {
        "questions": result["questions"],
        "count": result["count"],
        "source": result["source"],
    }


@router.post("/interpret")
async def dewey_interpret(request: Request, payload: DeweyInterpretRequest):
    require_scope(request, "state")

    result = await asyncio.to_thread(
        _interpret_dewey_request,
        user_text=payload.message.strip(),
        history=payload.conversation_history,
        active_subject=payload.active_subject,
    )
    return result


@router.post("/search")
async def dewey_search(request: Request, payload: DeweyLoreSearchRequest):
    require_scope(request, "state")

    query = payload.query.strip()
    if not query:
        return {"items": []}

    try:
        return await asyncio.to_thread(_run_dewey_lore_search, query)
    except Exception as exc:
        logger.exception("Dewey lore search failed")
        raise HTTPException(status_code=500, detail=f"Dewey lore search failed: {exc}") from exc


@router.post("/news/chat")
async def dewey_news_chat(request: Request, payload: DeweyNewsChatRequest):
    require_scope(request, "state")

    user_name = (payload.user_name or "Guest").strip() or "Guest"
    user_message = payload.message.strip()

    try:
        selected_article, visible_articles, cache_metadata, source_health = await _select_news_chat_articles(
            payload.selected_article_id,
            payload.visible_article_ids,
        )
        news_context = _build_news_chat_system_context(
            selected_article=selected_article,
            visible_articles=visible_articles,
            cache_metadata=cache_metadata,
            source_health=source_health,
        )
        system_prompt = _render_system_prompt(
            user_name,
            "User is in Dewey's Latest News panel. Keep answers grounded in the supplied RSS context.",
        )
        system_prompt = _append_player_context(
            system_prompt,
            _build_player_context_for_prompt(request, user_name),
        )
        system_prompt += news_context
        messages = _build_messages(
            history=payload.conversation_history,
            system_prompt=system_prompt,
            user_text=user_message,
        )
        reply = await asyncio.to_thread(
            _call_gemini_custom,
            messages,
            max_tokens=_DEWEY_CHAT_MAX_TOKENS,
            temperature=0.2,
        )
        cited_articles = _choose_cited_articles(
            message=user_message,
            selected_article=selected_article,
            visible_articles=visible_articles,
        )
    except FileNotFoundError as exc:
        logger.exception("Dewey prompt or knowledge file is missing for news chat")
        raise HTTPException(status_code=500, detail=_DEWEY_CHAT_ERROR_DETAIL) from exc
    except ValueError as exc:
        logger.exception("Dewey news chat returned an invalid response")
        raise HTTPException(status_code=503, detail=_DEWEY_CHAT_ERROR_DETAIL) from exc
    except Exception as exc:
        logger.exception("Dewey news chat failed")
        raise HTTPException(status_code=500, detail=_DEWEY_CHAT_ERROR_DETAIL) from exc

    if not reply.strip():
        reply = _DEWEY_EMPTY_FALLBACK_REPLY

    return StreamingResponse(
        _stream_sse(reply, cited_articles=cited_articles),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/chat")
async def dewey_chat(request: Request, payload: DeweyChatRequest):
    require_scope(request, "state")

    turn_started_at = time.perf_counter()
    turn_id = f"dewey-{int(time.time() * 1000)}"
    user_name = (payload.user_name or "Guest").strip() or "Guest"
    preference_summary = (payload.preference_summary or "").strip() or _DEFAULT_PREFERENCE_SUMMARY
    user_message = payload.message.strip()
    reference_image_base64 = str(payload.reference_image_base64 or "").strip()
    inferred_active_subject = payload.active_subject or _derive_active_subject_from_history(payload.conversation_history)
    intent_verdict = dewey_intent_classifier.classify(
        user_message,
        active_subject=inferred_active_subject,
        has_prior_turns=bool(payload.conversation_history),
    )
    deterministic_target_gem = _deterministic_target_gem(intent_verdict)
    # Use helper that enforces explicit vs implicit. The flag tells us whether to ignore active_subject.
    media_request, explicit_title_provided = _prepare_media_request_with_explicit_precedence(
        intent_verdict,
        user_message,
        inferred_active_subject,
    )
    media_request = _apply_strict_artwork_title_defaults(media_request, user_message)
    media_request = _annotate_media_request_safety(
        media_request,
        user_message,
        explicit_title_provided=explicit_title_provided,
        active_subject=inferred_active_subject,
    )
    if media_request and not _media_request_wants_video(media_request):
        # WHY(DEWEY-MEDIA-GALLERY-01): a vague game-media ask (no explicit single media type
        # named) gets the full supporting gallery; an explicit single-type ask is respected.
        media_request["wants_default_gallery"] = not _message_requests_explicit_media_type(user_message)
    # WHY(DEWEY-SUBJECT-LIFECYCLE-01): log the decision path so operators can see why a
    # particular subject (explicit from classifier or inherited) was chosen for images.
    context_logger.info(
        "dewey_subject_lifecycle_decision",
        explicit_title_provided=explicit_title_provided,
        has_media_request=bool(media_request),
        classifier_title=str((media_request or {}).get("game_title") or ""),
        active_title=_normalize_active_subject(inferred_active_subject).get("title", ""),
    )
    if not reference_image_base64 and media_request and media_request.get("quarantine_reason"):
        return StreamingResponse(
            _stream_sse(
                _build_media_quarantine_reply(media_request),
                llm_media_request=_quarantined_media_audit(media_request),
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    if not reference_image_base64 and intent_verdict.get("intent") == "library_list":
        reply = _build_platform_game_list_reply(str((intent_verdict.get("slots") or {}).get("platform") or ""))
        return StreamingResponse(
            _stream_sse(reply),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    if not reference_image_base64 and (media_request is None or not str((media_request or {}).get("game_title") or "").strip()) and _is_titleless_media_ask(user_message, inferred_active_subject):
        reply = _build_titleless_media_ask_reply()
        return StreamingResponse(
            _stream_sse(reply),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )
    gallery_images: List[str] = []
    gallery_media: List[Dict[str, Any]] = []
    llm_media_request: Optional[Dict[str, Any]] = None
    effective_media_evidence = payload.media_evidence
    reference_verification: Optional[Dict[str, Any]] = None
    media_verification: Optional[Dict[str, Any]] = None
    text_verification_clarification_reply: Optional[str] = None
    llm_first_enabled = _dewey_llm_first_enabled()
    _log_dewey_media_timing(
        turn_id,
        "user_message_received",
        turn_started_at,
        media_intent=bool(media_request),
        active_title=_normalize_active_subject(inferred_active_subject)["title"],
    )
    if media_request:
        _log_dewey_media_timing(
            turn_id,
            "intent_detected",
            turn_started_at,
            title=media_request.get("game_title"),
            media_type=media_request.get("media_type"),
        )

    try:
        if reference_image_base64:
            reference_grounding = await _build_reference_photo_grounding(reference_image_base64)
            if reference_grounding.get("media_request"):
                media_request = reference_grounding["media_request"]
            reference_verification = reference_grounding.get("reference_verification")
            if reference_grounding.get("gallery_images"):
                gallery_images = reference_grounding["gallery_images"]
            if reference_grounding.get("gallery_media"):
                gallery_media = reference_grounding["gallery_media"]
            if reference_grounding.get("media_evidence"):
                effective_media_evidence = reference_grounding["media_evidence"]
            if reference_grounding.get("llm_media_request"):
                llm_media_request = reference_grounding["llm_media_request"]

        if media_request and not llm_first_enabled and not reference_image_base64:
            local_started_at = time.perf_counter()
            _log_dewey_media_timing(
                turn_id,
                "local_resolver_start",
                local_started_at,
                title=media_request.get("game_title"),
                media_type=media_request.get("media_type"),
            )
            if _media_request_wants_video(media_request):
                resolved_media = _resolve_turn_gallery_media(
                    media_request,
                    "",
                    "any",
                    limit=6,
                )
                gallery_images = resolved_media.get("gallery_images") or []
                gallery_media = resolved_media.get("gallery_media") or []
            else:
                composed_gallery = (
                    _compose_default_gallery(media_request, limit=6)
                    if media_request.get("wants_default_gallery")
                    and not _media_request_requires_text_verification(media_request)
                    else None
                )
                if composed_gallery and (
                    composed_gallery.get("gallery_media") or composed_gallery.get("gallery_images")
                ):
                    # WHY(DEWEY-MEDIA-GALLERY-01): vague asks get the full supporting gallery
                    # (box/fanart, clear logo, <=2 screenshots, video snap) from exact catalog
                    # lookups; setting llm_media_request keeps it authoritative for the frozen UI.
                    gallery_images = composed_gallery.get("gallery_images") or []
                    gallery_media = composed_gallery.get("gallery_media") or []
                    llm_media_request = composed_gallery.get("llm_media_request") or llm_media_request
                    text_grounding = {}
                else:
                    text_grounding = await _build_text_media_verification_grounding(media_request, user_message)
                    media_verification = text_grounding.get("media_verification")
                    if text_grounding.get("media_request"):
                        media_request = text_grounding["media_request"]
                    if text_grounding.get("llm_media_request"):
                        llm_media_request = text_grounding["llm_media_request"]
                    if text_grounding.get("media_evidence"):
                        effective_media_evidence = text_grounding["media_evidence"]
                    gallery_images = text_grounding.get("gallery_images") or []
                    gallery_media = text_grounding.get("gallery_media") or []
                if text_grounding.get("clarification_reply"):
                    return StreamingResponse(
                        _stream_sse(
                            str(text_grounding["clarification_reply"]),
                            llm_media_request=llm_media_request,
                        ),
                        media_type="text/event-stream",
                        headers={
                            "Cache-Control": "no-cache",
                            "Connection": "keep-alive",
                            "X-Accel-Buffering": "no",
                        },
                    )
            _log_dewey_media_timing(
                turn_id,
                "local_resolver_end",
                local_started_at,
                image_count=len(gallery_images),
                video_count=len(gallery_media),
            )
        elif media_request and llm_first_enabled and not reference_image_base64:
            _log_dewey_media_timing(
                turn_id,
                "local_resolver_skipped",
                turn_started_at,
                reason="DEWEY_LLM_FIRST",
                title=media_request.get("game_title"),
                media_type=media_request.get("media_type"),
            )

        system_prompt = _render_system_prompt(user_name, preference_summary)
        system_prompt = _append_player_context(
            system_prompt,
            _build_player_context_for_prompt(request, user_name),
        )
        system_prompt += _build_runtime_truth_context_for_prompt(request)
        intent = intent_verdict.get("intent")
        use_coaching_grounding = False
        if intent == "screen_look":
            # WHY(DEWEY-13): vision is a privacy and cost boundary, so Dewey only
            # gets live screen context after the deterministic explicit-look intent fires.
            system_prompt += await _build_vision_context_for_prompt(request)
        elif intent == "coach_request":
            # WHY(COACH-2): coaching is a separate explicit request lane; it
            # gets advice-oriented vision context without also adding screen-look prose.
            # When the coaching toggle is off, skip vision capture and grounding — Dewey
            # still answers from his system prompt and game knowledge, just without the
            # screenshot and search capabilities.
            if COACHING_ENABLED:
                system_prompt += await _build_coaching_context_for_prompt(request)
                use_coaching_grounding = True
            else:
                logger.info("panel=dewey coaching_disabled_by_config")
                use_coaching_grounding = False
        system_prompt += _build_displayed_media_truth_context(effective_media_evidence)
        knowledge_intent = "media_request" if reference_verification else str(intent or "")
        system_prompt += await _build_knowledge_context_for_prompt(
            intent=knowledge_intent,
            user_message=user_message,
            active_subject=inferred_active_subject,
            history=payload.conversation_history,
            request=request,
            media_evidence=effective_media_evidence,
        )
        system_prompt += await _build_extra_context_for_verdict(
            intent_verdict=intent_verdict,
            user_message=user_message,
            history=payload.conversation_history,
            active_subject=inferred_active_subject,
            media_request=media_request,
            gallery_images=gallery_images,
            gallery_media=gallery_media,
            reference_verification=reference_verification,
            media_verification=media_verification,
        )
        messages = _build_messages(
            history=payload.conversation_history,
            system_prompt=system_prompt,
            user_text=user_message,
        )
        llm_started_at = time.perf_counter()
        _log_dewey_media_timing(turn_id, "llm_request_start", llm_started_at, history_count=len(payload.conversation_history))
        # WHY(COACH-2): coaching calls get proactive Google Search grounding so Dewey
        # can research game tips in real-time. All other intents use the standard path.
        if intent == "coach_request" and use_coaching_grounding:
            reply = await asyncio.to_thread(
                _call_gemini_coaching, messages
            )
        else:
            reply = await asyncio.to_thread(
                _call_gemini_with_tools, messages, DEWEY_MEDIA_TOOL
            )
        _log_dewey_media_timing(turn_id, "llm_request_end", llm_started_at, reply_chars=len(reply or ""))

        # Google Search grounding fallback
        reply_lower = reply.lower()
        if any(
            marker in reply_lower
            for marker in _UNCERTAINTY_MARKERS
        ):
            logger.info(
                "[dewey] Uncertainty detected - "
                "retrying with Google Search grounding"
            )
            grounded = await _call_gemini_grounded(messages)
            if grounded:
                reply = grounded
        # End Google Search grounding fallback

        # Structured tool-use image enrichment
        try:
            game_title = ""
            media_type = "any"
            tool_platform = ""
            tool_payload: Optional[Dict[str, Any]] = None
            tool_result = _extract_tool_call(reply, "show_game_media")
            if tool_result:
                reply = tool_result.get("clean_reply", reply)
                game_title = str(tool_result.get("game_title", "") or "").strip()
                media_type = str(tool_result.get("media_type", "any") or "any").strip()
                tool_platform = str(
                    tool_result.get("platform")
                    or tool_result.get("preferred_platform")
                    or tool_result.get("platform_hint")
                    or ""
                ).strip()
                tool_payload = {
                    "game_title": game_title,
                    "media_type": media_type,
                    "platform": tool_platform,
                }
                if not str(reply or "").strip():
                    try:
                        reply = await asyncio.to_thread(
                            _call_gemini_custom,
                            messages,
                            max_tokens=_DEWEY_CHAT_MAX_TOKENS,
                            temperature=0.7,
                        )
                    except Exception:
                        logger.exception("Dewey failed to regenerate text after media tool call")
                        reply = ""
            else:
                # Fallback: legacy tag parse for backward compatibility
                clean_reply, game_title, media_type = _parse_media_tag(reply)
                if game_title:
                    reply = clean_reply
            if llm_first_enabled and not reference_image_base64:
                exact_payload = tool_payload or media_request
                if exact_payload:
                    exact_payload = _apply_strict_artwork_title_defaults(dict(exact_payload), user_message) or exact_payload
                    exact_payload = _annotate_media_request_safety(
                        exact_payload,
                        user_message,
                        explicit_title_provided=bool(str(exact_payload.get("game_title") or "").strip()),
                        active_subject=inferred_active_subject,
                    ) or exact_payload
                    resolved_media = _resolve_llm_first_media_request(exact_payload, limit=6)
                    gallery_images = resolved_media.get("gallery_images") or []
                    gallery_media = resolved_media.get("gallery_media") or []
                    llm_media_request = resolved_media.get("llm_media_request")
                    if not _media_request_wants_video(exact_payload):
                        text_grounding = await _build_text_media_verification_grounding(exact_payload, user_message)
                        media_verification = text_grounding.get("media_verification")
                        if text_grounding.get("llm_media_request"):
                            llm_media_request = text_grounding["llm_media_request"]
                        if text_grounding.get("media_evidence"):
                            effective_media_evidence = text_grounding["media_evidence"]
                        gallery_images = text_grounding.get("gallery_images") or []
                        gallery_media = text_grounding.get("gallery_media") or []
                        if text_grounding.get("clarification_reply"):
                            text_verification_clarification_reply = str(text_grounding["clarification_reply"])
                            reply = text_verification_clarification_reply
                    _log_dewey_media_timing(
                        turn_id,
                        "llm_first_exact_resolver_end",
                        turn_started_at,
                        status=str((llm_media_request or {}).get("status") or ""),
                        title=str((llm_media_request or {}).get("title") or ""),
                        platform=str((llm_media_request or {}).get("canonical_platform") or ""),
                        media_type=str((llm_media_request or {}).get("media_type") or ""),
                        image_count=len(gallery_images),
                        media_count=len(gallery_media),
                    )
            elif not reference_image_base64 and not media_request and game_title:
                # WHY(DEWEY-COHERENT-01, Greg 2026-07-03): when the intent
                # classifier missed but the model itself named a game, this lane
                # used a bare limit=1 lookup — one unlabeled image, no gallery,
                # no llm_media_request audit, no narration. That was a whole
                # class of "sometimes rich, sometimes bare" turns. Synthesize
                # the same media_request shape the classifier produces and run
                # the SAME gallery pipeline so every media turn looks and
                # sounds alike.
                synthetic_request: Dict[str, Any] = {
                    "game_title": game_title,
                    "media_type": media_type or "any",
                    "platform": tool_platform,
                }
                synthetic_request = _apply_strict_artwork_title_defaults(synthetic_request, user_message) or synthetic_request
                synthetic_request = _annotate_media_request_safety(
                    synthetic_request,
                    user_message,
                    explicit_title_provided=True,
                    active_subject=inferred_active_subject,
                ) or synthetic_request
                if not _media_request_wants_video(synthetic_request):
                    # Mirror the classifier lane's DEWEY-MEDIA-GALLERY-01 rule:
                    # vague asks get the supporting gallery, explicit types are
                    # respected as that one type.
                    synthetic_request["wants_default_gallery"] = not _message_requests_explicit_media_type(user_message)
                media_request = synthetic_request
                if _media_request_wants_video(media_request):
                    resolved_media = _resolve_turn_gallery_media(
                        media_request,
                        "",
                        "any",
                        limit=6,
                    )
                    gallery_images = resolved_media.get("gallery_images") or []
                    gallery_media = resolved_media.get("gallery_media") or []
                    llm_media_request = resolved_media.get("llm_media_request") or llm_media_request
                else:
                    composed_gallery = (
                        _compose_default_gallery(media_request, limit=6)
                        if media_request.get("wants_default_gallery")
                        else None
                    )
                    if composed_gallery and (
                        composed_gallery.get("gallery_media") or composed_gallery.get("gallery_images")
                    ):
                        gallery_images = composed_gallery.get("gallery_images") or []
                        gallery_media = composed_gallery.get("gallery_media") or []
                        llm_media_request = composed_gallery.get("llm_media_request") or llm_media_request
                    else:
                        gallery_images = _resolve_turn_gallery_images(
                            None,
                            game_title,
                            media_type,
                            limit=6,
                        )
            if text_verification_clarification_reply:
                reply = text_verification_clarification_reply
            elif media_request and (not reference_image_base64 or gallery_images or gallery_media):
                media_reply = _build_media_reply(media_request, gallery_images, gallery_media)
                has_attached_media = bool(gallery_images or gallery_media)
                if has_attached_media and not reply.strip():
                    # WHY(DEWEY-NARRATE-VOICE-01): a media hit must stream a real spoken
                    # narration, not a terse archive caption the frozen frontend never voices.
                    narration = _generate_media_narration(
                        messages,
                        game_title or media_request.get("game_title", ""),
                        tool_platform
                        or str(media_request.get("platform") or media_request.get("platformHint") or ""),
                        _gallery_media_labels(gallery_media, gallery_images),
                    )
                    reply = narration or media_reply
                elif not reply.strip():
                    reply = media_reply
                elif not has_attached_media and "launchbox" not in reply.lower():
                    reply = f"{reply.strip()}\n\n{media_reply}"
        except Exception:
            # Image enrichment is best-effort: a failure here must never blank the
            # already-built text reply, so we fail open and keep the reply. But we
            # log loud (CODE_STANDARD Rule 1) so a broken resolver can't hide.
            logger.exception("Dewey media/image enrichment failed; serving text reply without gallery")
        # End structured tool-use image enrichment

        target_gem = deterministic_target_gem
        reply, fallback_target_gem = _strip_route_tags_and_resolve_fallback(
            reply,
            intent_verdict,
            deterministic_target_gem,
        )
        if fallback_target_gem and not target_gem:
            target_gem = fallback_target_gem
        reply = _apply_displayed_media_contradiction_guard(reply, effective_media_evidence)

    except FileNotFoundError as exc:
        logger.exception("Dewey prompt or knowledge file is missing")
        raise HTTPException(status_code=500, detail=_DEWEY_CHAT_ERROR_DETAIL) from exc
    except ValueError as exc:
        logger.exception("Dewey chat returned an invalid response")
        raise HTTPException(status_code=503, detail=_DEWEY_CHAT_ERROR_DETAIL) from exc
    except Exception as exc:
        logger.exception("Dewey chat failed")
        raise HTTPException(status_code=500, detail=_DEWEY_CHAT_ERROR_DETAIL) from exc

    if not reply.strip():
        logger.warning("Dewey chat produced an empty reply; using fallback text")
        # Last guard catches downstream enrichment/parsing paths that could still blank the final SSE.
        reply = _DEWEY_EMPTY_FALLBACK_REPLY

    return StreamingResponse(
        _stream_sse(
            reply,
            gallery_images=gallery_images,
            gallery_media=gallery_media,
            llm_media_request=llm_media_request,
            media_evidence=effective_media_evidence,
            target_gem=target_gem,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
