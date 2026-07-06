"""Deterministic front-door intent classifier for Dewey."""

from __future__ import annotations

import json
import logging
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.services.sam_title_resolution import (
    apply_title_alias,
    load_title_aliases,
    normalize_game_name,
)

logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_DEWEY_IMAGE_INDEX_PATH = _PROJECT_ROOT / "backend" / "data" / "dewey_image_index.json"

_NEWS_KEYWORDS = (
    "news",
    "headlines",
    "announcement",
    "latest",
    "recent",
    "gaming news",
    "whats new",
    "what's new",
    "happening in gaming",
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
    "video": "video",
}

_MEDIA_SHOW_RE = re.compile(
    r"\b(show(?:\s+me)?|need\s+to\s+see|can\s+(?:you|i)\s+(?:show|see)|(?:i\s+)?(?:would\s+like|want|wanna|like)\s+to\s+see|i'?d\s+like\s+to\s+see|let\s+me\s+see|display|pull\s+up|bring\s+up|pictures?|images?|photos?|screenshots?|visuals?|gallery|look(?:ed)?\s+like|what\s+(?:did|does)|play(?:\s+the|\s+a|\s+this|\s+that)?\s+video|show(?:\s+me)?\s+(?:it|the\s+game)?\s*moving)\b",
    re.IGNORECASE,
)
_MEDIA_STT_SHOW_RE = re.compile(r"\b(?:(?:he|it|she|they)\s+)?showed\s+me\b", re.IGNORECASE)
_MEDIA_TARGET_RE = re.compile(
    r"\b(cabinet|machine|upright|cocktail|red\s+tent|console|system|controller|gamepad|control\s+pad|accessor(?:y|ies)|zapper|light\s*gun|r\.?\s*o\.?\s*b\.?|power\s+pad|box|packaging|came\s+in|marquee|signage|arcade\s+panel|control\s+panel|controls?\s+panel|side\s+art|sideart|side\s+panel|bezel|flyers?|advertisements?|promo(?:tional)?\s+art|clear\s+logo|logo|title\s+screen|gameplay|video(?:\s*snap)?|snap|clip|footage|playing|game\s+playing|moving|look(?:ed)?\s+like|screenshots?|pictures?|images?|photos?)\b",
    re.IGNORECASE,
)
_RUNTIME_GAME_STATUS_RE = re.compile(r"\bwhat\s+game\s+am\s+i\s+playing\b", re.IGNORECASE)
_PLATFORM_GAME_LIST_RE = re.compile(r"\b(games|titles|library|collection)\b", re.IGNORECASE)
_GENERIC_TITLE_RESIDUE = {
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
    "title",
    "titles",
    "art",
    "artwork",
    "media",
    "visual",
    "visuals",
}
_SPEECH_TITLE_ALIASES = {
    "twinkle tail": "Twinkle Tale",
}
_VISUAL_OVERVIEW_RE = re.compile(
    r"\b(look(?:ed)?\s+like|what\s+(?:does|did).{0,80}\s+look\s+like|pictures?|images?|photos?)\b",
    re.IGNORECASE,
)
_EXPLICIT_GAMEPLAY_VISUAL_RE = re.compile(
    r"\b(gameplay|screen\s*shot|screenshots?|how\s+(?:it|the\s+game)\s+plays?|video(?:\s*snap)?|snap|clip|footage|playing|game\s+playing|show(?:\s+me)?\s+(?:it|the\s+game)?\s*moving)\b",
    re.IGNORECASE,
)
_ACTIVE_SUBJECT_MEDIA_SUFFIX_RE = re.compile(
    r"\s+(cabinet|console|console photo|controller|gamepad|control pad|accessory|accessories|zapper|light gun|r o b|box|packaging|screenshots?|gameplay screenshots?|gameplay screenshot|title screen|arcade panel|control panel|controls information|marquee|logo|box art|advertisement flyer|flyer|fanart)$",
    re.IGNORECASE,
)
_SCREEN_LOOK_RE = re.compile(
    r"\b("
    r"look\s+at\s+(?:the\s+)?screen|"
    r"what\s+(?:do|can)\s+you\s+see|"
    r"what'?s\s+on\s+(?:the\s+)?screen|"
    r"what'?s\s+happening\s+on\s+(?:the\s+)?screen|"
    r"what\s+am\s+i\s+looking\s+at|"
    r"describe\s+what\s+you\s+see|"
    r"check\s+(?:the\s+)?screen|"
    r"look\s+at\s+this|"
    r"take\s+a\s+look"
    r")\b",
    re.IGNORECASE,
)
# WHY(DEWEY-COACH-SHAPE-01): coaching costs a screenshot + Gemini Vision call,
# so every alternation must be an EXPLICIT first-person gameplay-help ask.
# Patterns run on normalize() text: apostrophes become spaces ("can't" -> "can t").
_COACH_REQUEST_RE = re.compile(
    r"\b("
    r"help\s+me|"
    r"what\s+should\s+i\s+do|"
    r"what\s+do\s+i\s+do\s+here|"
    r"what\s+now|"
    r"tell\s+me\s+what\s+to\s+do|"
    r"where\s+do\s+i\s+go|"
    r"walk\s+me\s+through\s+this|"
    r"get\s+me\s+through\s+this|"
    r"how\s+do\s+i\s+(?:beat|win|survive|clear|get\s+past)\s+(?:this|it|the\s+\w+)|"
    r"how\s+do\s+i\s+(?:dodge|avoid|escape|handle|fight|kill|defeat)\s+(?:this|it|the\s+\w+)|"
    r"when\s+should\s+i\s+(?:jump|shoot|move|attack|dodge|block)|"
    r"give\s+me\s+(?:a\s+)?(?:tip|tips|advice|strategy)|"
    r"any\s+(?:tips|advice|strategy)|"
    r"coach\s+me|"
    r"i\s*m\s+stuck|"
    r"what\s*s\s+the\s+(?:strategy|trick|move)|"
    r"how\s+do\s+i\s+play\s+this|"
    r"i\s+keep\s+dying|"
    r"i\s+can\s*t\s+(?:beat|get\s+past|win|clear|survive)|"
    r"what\s+am\s+i\s+doing\s+wrong|"
    r"(?:this|the)\s+(?:boss|level|stage|game)\s+is\s+(?:too\s+hard|killing\s+me|impossible)"
    r")\b",
    re.IGNORECASE,
)
_COACH_SOFT_TRUE_VALUES = {"1", "true", "yes", "on"}
# WHY(2026-07-06 DC-1+DC-3+SOFT approved): natural frustration phrases are
# useful in live play, but they are fuzzier than explicit asks; the env gate
# keeps the paid/privacy-sensitive screenshot lane opt-in.
_COACH_SOFT_REQUEST_RE = re.compile(
    r"\b("
    r"i\s+(?:am|m)\s+(?:lost|confused|getting\s+(?:destroyed|wrecked|crushed|owned|smoked)|"
    r"getting\s+my\s+(?:butt|tail)\s+kicked)|"
    r"i\s+(?:have\s+)?(?:no\s+idea|don\s*t\s+know)\s+(?:what\s+to\s+do|where\s+to\s+go|how\s+to\s+survive)|"
    r"i\s+can\s*t\s+(?:do\s+this|figure\s+this\s+out|handle\s+this|keep\s+up)|"
    r"i\s+(?:keep\s+getting|am\s+getting|m\s+getting)\s+(?:hit|killed|destroyed|wrecked|crushed|smoked|owned)|"
    r"this\s+(?:part|section|room|wave|fight|boss|level|stage|game)\s+(?:is|feels)\s+"
    r"(?:impossible|brutal|rough|hard|unfair)|"
    r"this\s+(?:part|section|room|wave|fight|boss|level|stage)\s+(?:keeps\s+)?"
    r"(?:wrecking|destroying|crushing|killing)\s+me|"
    r"this\s+is\s+(?:impossible|brutal)"
    r")\b",
    re.IGNORECASE,
)
_COACH_SOFT_NEGATIVE_GUARD_RE = re.compile(
    r"\b("
    r"tell\s+me\s+about|history|who\s+made|who\s+created|compare|"
    r"players|people|kids|everyone|they|speedrunners?|"
    r"controller|joystick|buttons?|wiring|encoder|microphone|leds?|launchbox|leaderboard|tournament"
    r")\b",
    re.IGNORECASE,
)

_ROUTE_ACTION_RE = re.compile(
    r"\b(help|fix|repair|configure|setup|set\s*up|map|remap|bind|calibrate|calibration|wire|troubleshoot|not\s+working|broken|wrong|issue|problem|need)\b",
    re.IGNORECASE,
)

ROUTE_REGISTRY: Dict[str, Dict[str, Any]] = {
    "controller_chuck": {
        "targetGem": "controller_chuck",
        "displayName": "Control-a-Chuck",
        "chipRenderable": True,
        "directAliases": ("chuck", "control a chuck", "control-a-chuck", "controller chuck"),
        "topicAliases": (
            "arcade controls",
            "control panel",
            "joystick",
            "joysticks",
            "buttons",
            "button mapping",
            "pin mapping",
            "encoder",
            "wiring",
        ),
    },
    "console_wizard": {
        "targetGem": "console_wizard",
        "displayName": "Control-a-Wizard",
        "chipRenderable": True,
        "directAliases": ("wizard", "control a wizard", "control-a-wizard", "console wizard"),
        "topicAliases": (
            "gamepad",
            "controller",
            "xbox",
            "playstation",
            "8bitdo",
            "xinput",
            "dinput",
            "profile",
            "profiles",
        ),
    },
    "gunner": {
        "targetGem": "gunner",
        "displayName": "Gunner",
        "chipRenderable": True,
        "directAliases": ("gunner",),
        "topicAliases": (
            "light gun",
            "lightgun",
            "retro shooter",
            "zapper",
            "gun calibration",
            "calibration",
        ),
    },
    "led_blinky": {
        "targetGem": "led_blinky",
        "displayName": "LED Blinky",
        "chipRenderable": True,
        "directAliases": ("led blinky", "blinky"),
        "topicAliases": ("led", "leds", "lighting", "cabinet lights", "light scenes", "attract lights"),
    },
    "launchbox": {
        "targetGem": "launchbox",
        "displayName": "LoRa",
        "chipRenderable": True,
        "directAliases": ("lora", "launchbox"),
        "topicAliases": ("launchbox", "launch box", "launch a game", "launch game", "rom import", "import rom", "platform wheel", "library"),
    },
    "voice": {
        "targetGem": "voice",
        "displayName": "Vicky",
        "chipRenderable": True,
        "directAliases": ("vicky", "voice"),
        "topicAliases": ("voice command", "voice commands", "microphone", "speech recognition", "voice macro", "voice macros"),
    },
    "doc": {
        "targetGem": "doc",
        "displayName": "Doc",
        "chipRenderable": True,
        "directAliases": ("doc", "system health"),
        "topicAliases": ("diagnostic", "diagnostics", "logs", "health check", "system health", "crash report"),
    },
    "sam": {
        "targetGem": "sam",
        "displayName": "Scorekeeper Sam",
        # WHY(DEWEY-9 R3): the May audit found Sam was the last non-renderable specialist chip.
        "chipRenderable": True,
        "directAliases": ("sam", "scorekeeper", "scorekeeper sam"),
        "topicAliases": ("high score", "high scores", "leaderboard", "leaderboards", "scoreboard", "tournament", "bracket", "match result"),
    },
}

_HARDWARE_ENTITY_DEFINITIONS = [
    {
        "title": "PlayChoice-10",
        "kind": "hardware",
        "aliases": (
            "playchoice",
            "playchoice 10",
            "playchoice10",
            "nintendo playchoice",
            "nintendo playchoice 10",
        ),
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
        "aliases": (
            "nintendo vs",
            "nintendo vs system",
            "nintendo versus system",
            "vs system",
            "vs. system",
            "red tent",
            "nintendo red tent",
        ),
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
        "aliases": (
            "vs duck hunt",
            "vs. duck hunt",
            "duck hunt arcade",
            "arcade duck hunt",
            "nintendo arcade duck hunt",
            "nintendo duck hunt arcade",
        ),
        "media_titles": ["Vs. Duck Hunt"],
        "description": (
            "Duck Hunt is famous as an NES Zapper title, but Vs. Duck Hunt existed as "
            "a Nintendo VS. System arcade release and Duck Hunt was also associated "
            "with PlayChoice-10."
        ),
        "suggestions": "Vs. Duck Hunt, Nintendo VS. System, or PlayChoice-10",
    },
]


def normalize(text: str) -> str:
    """Return Dewey's punctuation-insensitive classifier text."""
    cleaned = re.sub(r"[^a-z0-9\s]", " ", str(text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _normalize_media_type_key(media_type: str) -> str:
    return _MEDIA_TYPE_ALIASES.get(normalize(media_type), normalize(media_type))


_NES_ACCESSORY_ALIASES = {
    "zapper": "Nintendo Entertainment System Zapper",
    "nes zapper": "Nintendo Entertainment System Zapper",
    "nintendo zapper": "Nintendo Entertainment System Zapper",
    "light gun": "Nintendo Entertainment System Zapper",
    "lightgun": "Nintendo Entertainment System Zapper",
    "nes light gun": "Nintendo Entertainment System Zapper",
    "rob": "Nintendo Entertainment System R.O.B.",
    "r o b": "Nintendo Entertainment System R.O.B.",
    "nes rob": "Nintendo Entertainment System R.O.B.",
    "nes r o b": "Nintendo Entertainment System R.O.B.",
    "nintendo rob": "Nintendo Entertainment System R.O.B.",
    "nintendo r o b": "Nintendo Entertainment System R.O.B.",
    "power pad": "Nintendo Entertainment System Power Pad",
    "nes power pad": "Nintendo Entertainment System Power Pad",
    "nintendo power pad": "Nintendo Entertainment System Power Pad",
}
_HARDWARE_PLATFORM_ALIASES = {
    "arcade mame": "Arcade",
    "mame": "Arcade",
    "arcade": "Arcade",
    "nintendo entertainment system": "Nintendo Entertainment System",
    "nes": "Nintendo Entertainment System",
    "super nintendo entertainment system": "Super Nintendo Entertainment System",
    "super nintendo": "Super Nintendo Entertainment System",
    "snes": "Super Nintendo Entertainment System",
    "sega genesis": "Sega Genesis",
    "genesis": "Sega Genesis",
    "mega drive": "Sega Genesis",
    "sega dreamcast": "Sega Dreamcast",
    "dreamcast": "Sega Dreamcast",
    "nintendo game boy": "Nintendo Game Boy",
    "game boy": "Nintendo Game Boy",
}


def _extract_known_accessory_title(message: str) -> str:
    normalized = normalize(message)
    if not normalized:
        return ""
    for alias, title in sorted(_NES_ACCESSORY_ALIASES.items(), key=lambda item: len(item[0]), reverse=True):
        if re.search(rf"(?:^|\b){re.escape(alias)}(?:\b|$)", normalized):
            return title
    return ""


def _extract_hardware_platform_title(message: str) -> str:
    normalized = normalize(message)
    if not normalized:
        return ""
    for alias, platform in sorted(_HARDWARE_PLATFORM_ALIASES.items(), key=lambda item: len(item[0]), reverse=True):
        if re.search(rf"(?:^|\b){re.escape(alias)}(?:\b|$)", normalized):
            return platform
    return ""


def _platform_alias_pattern(alias: str) -> str:
    escaped = re.escape(alias).replace(r"\ ", r"\s+")
    return rf"(?:^|\b){escaped}(?:\b|$)"


def _strip_platform_words(value: str) -> str:
    cleaned = str(value or "")
    for alias in sorted(_HARDWARE_PLATFORM_ALIASES, key=len, reverse=True):
        cleaned = re.sub(_platform_alias_pattern(alias), " ", cleaned, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", cleaned).strip()


def _is_platform_game_list_request(message: str) -> bool:
    if not _extract_hardware_platform_title(message):
        return False
    return bool(_PLATFORM_GAME_LIST_RE.search(message or ""))


def _strip_media_request_words(value: str) -> str:
    cleaned = str(value or "")
    cleaned = re.sub(
        r"\b(box\s*art|cover\s*art|box|cover|packaging|artwork|images?|photos?|pictures?|visuals?|gallery|"
        r"cabinet|machine|marquee|control\s+panel|gameplay|screenshots?|video(?:\s*snap)?|snap|clip|"
        r"console|system|controller|gamepad|accessor(?:y|ies))\b",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    return re.sub(r"\s+", " ", cleaned).strip(" .!?")


def _clean_title_phrase_candidate(value: str) -> str:
    cleaned = re.sub(r"[,;:]+", " ", str(value or ""))
    cleaned = re.sub(r"\b(?:please|thanks|thank\s+you)\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .!?")
    previous = None
    while cleaned and cleaned != previous:
        previous = cleaned
        cleaned = re.sub(r"^(?:the|a|an|of|for|from|on|in)\s+", "", cleaned, flags=re.IGNORECASE).strip()
        cleaned = re.sub(r"\s+(?:of|for|from|on|in)\s*$", "", cleaned, flags=re.IGNORECASE).strip()
    return re.sub(r"\s+", " ", cleaned).strip(" .!?")


def _apply_speech_title_alias(value: str) -> str:
    normalized = normalize(value)
    numbered_shorthand = _resolve_numbered_title_shorthand(normalized)
    if numbered_shorthand:
        return numbered_shorthand
    if normalized in _SPEECH_TITLE_ALIASES:
        return _SPEECH_TITLE_ALIASES[normalized]
    return apply_title_alias(value)


def _title_phrase_is_generic(value: str) -> bool:
    normalized = normalize(value)
    if not normalized or normalized in _GENERIC_TITLE_RESIDUE:
        return True
    tokens = [token for token in normalized.split() if token]
    return bool(tokens) and all(token in _GENERIC_TITLE_RESIDUE for token in tokens)


def _extract_title_phrase_with_platform_context(user_message: str) -> str:
    """Return the game-title residue after show/media/platform words are removed."""
    if not user_message or not _extract_hardware_platform_title(user_message):
        return ""
    candidate = _extract_candidate_title_after_show_verb(user_message)
    candidate = _strip_platform_words(candidate)
    candidate = _strip_media_request_words(candidate)
    candidate = _clean_title_phrase_candidate(candidate)
    if _title_phrase_is_generic(candidate):
        return ""
    # WHY(DEWEY-MEDIA-LOOKUP-12): for "Ready 2 Rumble Dreamcast", the title
    # phrase must beat the platform word; otherwise Dreamcast becomes console photo.
    return _apply_speech_title_alias(candidate)


def _extract_explicit_media_candidate_title(user_message: str, *, require_show_prefix: bool = False) -> str:
    candidate = _extract_candidate_title_after_show_verb(user_message, require_show_prefix=require_show_prefix)
    if _extract_hardware_platform_title(user_message):
        candidate = _strip_platform_words(candidate)
    candidate = _strip_media_request_words(candidate)
    candidate = _clean_title_phrase_candidate(candidate)
    if _title_phrase_is_generic(candidate):
        return ""
    return _apply_speech_title_alias(candidate)


def _has_rejected_generic_explicit_title_fragment(user_message: str) -> bool:
    candidate = _extract_candidate_title_after_show_verb(user_message)
    if not candidate:
        return False
    if _extract_hardware_platform_title(user_message):
        candidate = _strip_platform_words(candidate)
    candidate = _strip_media_request_words(candidate)
    candidate = _clean_title_phrase_candidate(candidate)
    return _title_phrase_is_generic(candidate)


def _is_platform_hardware_only_request(message: str) -> bool:
    if not _extract_hardware_platform_title(message):
        return False
    candidate = _extract_candidate_title_after_show_verb(message)
    candidate = _strip_platform_words(candidate)
    candidate = _strip_media_request_words(candidate)
    candidate = _clean_title_phrase_candidate(candidate)
    # WHY(DEWEY-MEDIA-LOOKUP-14): platform hardware asks like "Sega Genesis console"
    # should resolve to hardware photos, while "Twinkle Tale from Sega Genesis" must
    # leave a non-platform game-title residue and use the game lookup path.
    return _title_phrase_is_generic(candidate)


def _is_arcade_platform_title(platform: str) -> bool:
    return normalize(platform) == "arcade"


def _title_is_hardware(title: str) -> bool:
    # WHY(DEWEY-MEDIA-INTENT-01): distinguish a genuine console-hardware request
    # ("show me the NES") from a game request that merely names a platform
    # ("show me Super Mario Bros. from the NES"). The resolved title is hardware only
    # when it is itself a platform name or a known accessory (Zapper, R.O.B., etc.).
    if not title:
        return False
    return bool(_extract_hardware_platform_title(title) or _extract_known_accessory_title(title))


def _contains_alias(normalized_text: str, alias: str) -> bool:
    normalized_alias = normalize(alias)
    return bool(normalized_alias and re.search(rf"(?:^|\b){re.escape(normalized_alias)}(?:\b|$)", normalized_text))


def _strip_active_subject_media_suffix(title: str) -> str:
    cleaned = re.sub(r"\s+", " ", str(title or "")).strip()
    if not cleaned:
        return ""
    return _ACTIVE_SUBJECT_MEDIA_SUFFIX_RE.sub("", cleaned).strip() or cleaned


def _normalize_active_subject(active_subject: Optional[Any]) -> Dict[str, str]:
    if active_subject is None:
        return {"title": "", "platform": "", "visual_intent": ""}
    if isinstance(active_subject, dict):
        title = _strip_active_subject_media_suffix(str(active_subject.get("title") or ""))
        return {
            "title": "" if _title_phrase_is_generic(title) else title,
            "platform": str(active_subject.get("platform") or "").strip(),
            "visual_intent": str(active_subject.get("visual_intent") or active_subject.get("visualIntent") or "").strip(),
        }
    title = _strip_active_subject_media_suffix(str(getattr(active_subject, "title", "") or ""))
    return {
        "title": "" if _title_phrase_is_generic(title) else title,
        "platform": str(getattr(active_subject, "platform", "") or "").strip(),
        "visual_intent": str(getattr(active_subject, "visual_intent", "") or "").strip(),
    }


def _parse_dewey_image_index(raw_index: Any) -> Dict[tuple[str, str], List[str]]:
    if isinstance(raw_index, list):
        entries = raw_index
    elif isinstance(raw_index, dict) and isinstance(raw_index.get("entries"), list):
        entries = raw_index["entries"]
    else:
        return {}

    index: Dict[tuple[str, str], List[str]] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        title_key = str(entry.get("title_key") or "").strip() or normalize(str(entry.get("game_title") or ""))
        media_key = str(entry.get("image_type_key") or "").strip() or _normalize_media_type_key(str(entry.get("image_type") or ""))
        if not title_key or not media_key:
            continue
        index.setdefault((title_key, media_key), [])
    return index


def _image_title_aliases(normalized_title: str) -> List[str]:
    aliases: List[str] = []
    without_trailing_number = re.sub(r"\s+\d{4}$", "", normalized_title or "").strip()
    if without_trailing_number and len(without_trailing_number) >= 4 and without_trailing_number != normalized_title:
        aliases.append(without_trailing_number)
    compact = re.sub(r"\s+", "", normalized_title or "").strip()
    if compact and compact != normalized_title:
        aliases.append(compact)
    pacman_spaced = re.sub(r"\bpacman\b", "pac man", normalized_title or "").strip()
    if pacman_spaced and pacman_spaced != normalized_title:
        # WHY(DEWEY-MEDIA-LOOKUP-01): the rebuilt artwork index uses keys like
        # "pacman"/"ms pacman", while users and aliases often say "Pac-Man".
        aliases.append(pacman_spaced)
    pacman_compact = re.sub(r"\bpac\s+man\b", "pacman", normalized_title or "").strip()
    if pacman_compact and pacman_compact != normalized_title:
        aliases.append(pacman_compact)
    return aliases


# Sequel numbering 2-13 covers every real franchise on the cabinet; 1 is left
# out because a bare "i" token almost never means "one" in a title.
_ROMAN_NUMERAL_TOKENS = {
    "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7",
    "viii": "8", "ix": "9", "x": "10", "xi": "11", "xii": "12", "xiii": "13",
}
_ARABIC_NUMERAL_TOKENS = {arabic: roman for roman, arabic in _ROMAN_NUMERAL_TOKENS.items()}


def numeral_title_variants(normalized_title: str) -> List[str]:
    """Sequel-number respellings of a normalized title key (arabic<->roman, whole tokens).

    WHY(DEWEY-SEQUEL-01): users say "street fighter 2" while the artwork catalog
    labels the title "street fighter ii" (and the reverse: the catalog label is
    "fatal fury 2" for the game people call Fatal Fury II). Callers MUST treat
    these as gap-fillers only - added after every real catalog title has claimed
    its own name - because cross-numbered REAL pairs are different games
    (mega man x vs mega man 10) and must never hijack each other.
    """
    tokens = str(normalized_title or "").split()
    if not tokens:
        return []
    variants: List[str] = []
    for token_map in (_ROMAN_NUMERAL_TOKENS, _ARABIC_NUMERAL_TOKENS):
        swapped = [token_map.get(token, token) for token in tokens]
        if swapped != tokens:
            variants.append(" ".join(swapped))
    return variants


@lru_cache(maxsize=1)
def _image_title_patterns() -> List[tuple[str, str, re.Pattern[str]]]:
    try:
        raw_index = json.loads(_DEWEY_IMAGE_INDEX_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("panel=dewey image_index_load_failed path=%s error=%s", _DEWEY_IMAGE_INDEX_PATH, exc)
        raw_index = {}

    index = _parse_dewey_image_index(raw_index)
    titles = sorted({title for title, _media_type in index.keys()}, key=len, reverse=True)
    seen: set[str] = set()
    patterns: List[tuple[str, str, re.Pattern[str]]] = []
    for title in titles:
        for alias in (title, *_image_title_aliases(title)):
            if not alias or alias in seen:
                continue
            seen.add(alias)
            patterns.append((alias, title, re.compile(rf"(?:^|\b){re.escape(alias)}(?:\b|$)")))
    # WHY(DEWEY-SEQUEL-01): numeral respellings run as a second pass so they
    # only fill spellings no real catalog title owns; "mega man 10" and
    # "mega man x" are different games and both already claimed their own
    # names above.
    for title in titles:
        for alias in numeral_title_variants(title):
            if not alias or alias in seen:
                continue
            seen.add(alias)
            patterns.append((alias, title, re.compile(rf"(?:^|\b){re.escape(alias)}(?:\b|$)")))
    patterns.sort(key=lambda item: len(item[0]), reverse=True)
    return patterns


@lru_cache(maxsize=1)
def _title_alias_patterns() -> List[tuple[str, str, re.Pattern[str]]]:
    aliases = load_title_aliases()
    patterns: List[tuple[str, str, re.Pattern[str]]] = []
    for alias, canonical in aliases.items():
        normalized_alias = normalize(alias)
        if normalized_alias:
            patterns.append((normalized_alias, canonical, re.compile(rf"(?:^|\b){re.escape(normalized_alias)}(?:\b|$)")))
    patterns.sort(key=lambda item: len(item[0]), reverse=True)
    return patterns


@lru_cache(maxsize=1)
def _hardware_entity_patterns() -> List[tuple[str, Dict[str, Any], re.Pattern[str]]]:
    patterns: List[tuple[str, Dict[str, Any], re.Pattern[str]]] = []
    for entity in _HARDWARE_ENTITY_DEFINITIONS:
        for alias in entity["aliases"]:
            normalized_alias = normalize(alias)
            if normalized_alias:
                patterns.append((normalized_alias, entity, re.compile(rf"(?:^|\b){re.escape(normalized_alias)}(?:\b|$)")))
    patterns.sort(key=lambda item: len(item[0]), reverse=True)
    return patterns


def _match_hardware_entity(message: str) -> Optional[Dict[str, Any]]:
    normalized = normalize(message)
    if not normalized:
        return None
    duck_hunt_arcade_context = "duck hunt" in normalized and any(
        term in normalized for term in ("arcade", "cabinet", "playchoice", "playchoice 10", "vs", "nintendo vs")
    )
    if duck_hunt_arcade_context:
        return next(entity for entity in _HARDWARE_ENTITY_DEFINITIONS if entity["title"] == "Vs. Duck Hunt")
    for _alias, entity, pattern in _hardware_entity_patterns():
        if pattern.search(normalized):
            return entity
    return None


def _has_original_star_wars_arcade_hint(message: str) -> bool:
    """Return True when wording points to the 1983 Atari/Midway Star Wars arcade game."""
    normalized = normalize(message)
    if not normalized or not re.search(r"(?:^|\b)star wars(?:\b|$)", normalized):
        return False
    if not re.search(r"\b(arcade|cabinet|machine|upright)\b", normalized):
        return False
    return bool(re.search(r"\b(first|original|vector|atari)\b", normalized))


def _detect_media_type_from_message(message: str) -> str:
    text = str(message or "").lower()
    if re.search(r"\b(controller|gamepad|control\s+pad)\b", text):
        return "Controller"
    if re.search(r"\b(accessor(?:y|ies)|zapper|light\s*gun|r\.?\s*o\.?\s*b\.?|power\s+pad)\b", text):
        return "Accessories"
    hardware_platform = _extract_hardware_platform_title(message)
    if hardware_platform and not _is_arcade_platform_title(hardware_platform) and re.search(
        r"\b(show(?:\s+me)?|display|photo|picture|image|look(?:ed)?\s+like|what\s+(?:does|did))\b",
        text,
    ):
        return "Console Photo"
    if (
        hardware_platform
        and not _is_arcade_platform_title(hardware_platform)
        and _is_platform_hardware_only_request(message)
    ):
        return "Console Photo"
    if re.search(r"\b(console|system)\b", text) and re.search(r"\b(look(?:ed)?\s+like|what\s+(?:does|did)|show|display|photo|picture|image)\b", text):
        return "Console Photo"
    if re.search(r"\b(box|packaging|came\s+in)\b", text):
        return "Box - Front"
    if re.search(r"\b(arcade\s+panel|control\s+panel|controls?\s+panel)\b", text):
        return "Arcade - Control Panel"
    if re.search(r"\b(marquee|signage|top\s+sign(?:age)?)\b", text):
        return "Arcade - Marquee"
    if _has_original_star_wars_arcade_hint(message):
        # WHY(DEWEY-STARWARS-01): vector/original Star Wars arcade asks are about
        # the Atari cabinet presentation, not generic console-style box art.
        return "Arcade - Cabinet"
    if _is_arcade_platform_title(hardware_platform) and re.search(r"\barcade\s+game\b", text):
        # WHY(DEWEY-MEDIA-LOOKUP-13): "original Mario Bros. arcade game" asks
        # for the coin-op identity unless the user names box/cover art earlier.
        return "Arcade - Cabinet"
    if re.search(r"\b(cabinet|machine|upright|cocktail|red\s+tent|side\s+art|sideart|side\s+panel|side\s+artwork)\b", text):
        return "Arcade - Cabinet"
    if re.search(r"\b(title\s+screen|attract\s+screen|start\s+screen)\b", text):
        return "Screenshot - Game Title"
    if re.search(r"\b(video(?:\s*snap)?|snap|clip|footage|show(?:\s+me)?\s+(?:it|the\s+game)?\s*moving)\b", text):
        return "video"
    if re.search(r"\b(gameplay|screen\s*shot|screenshots?|playing|game\s+playing|how\s+(?:it|the\s+game)\s+plays?|look(?:ed)?\s+like|what\s+(?:does|did).{0,80}\s+look\s+like)\b", text):
        return "Screenshot - Gameplay"
    if re.search(r"\b(clear\s+logo|logo|title\s+logo)\b", text):
        return "Clear Logo"
    if re.search(r"\b(flyers?|advertisements?|promo(?:tional)?\s+art)\b", text):
        return "Advertisement Flyer - Front"
    if re.search(r"\b(controls?\s+information|controls?|buttons?|joysticks?|how\s+to\s+play)\b", text):
        return "Arcade - Controls Information"
    if re.search(r"\b(artwork|box\s*art|cover|cartridge|cart)\b", text):
        return "Box - Front"
    if re.search(r"\b(art|visuals?)\b", text):
        return "Box - Front"
    return "Box - Front"


def _is_visual_overview_request(message: str) -> bool:
    text = str(message or "")
    return bool(_VISUAL_OVERVIEW_RE.search(text) and not _EXPLICIT_GAMEPLAY_VISUAL_RE.search(text))


def _resolve_numbered_title_shorthand(normalized_message: str) -> str:
    """Map common sequel shorthand to the exact artwork catalog title."""
    if not normalized_message:
        return ""
    if re.search(r"\b(?:super\s+)?mario\s+(?:bros\s+)?(?:2|ii|two)\b", normalized_message):
        # WHY(DEWEY-MEDIA-LOOKUP-09): "Mario 2" and "Super Mario 2" otherwise
        # extract as bare "mario" and fuzz into Dr. Mario box art.
        return "Super Mario Bros. 2"
    if re.search(r"\b(?:super\s+)?mario\s+(?:bros\s+)?(?:3|iii|three)\b", normalized_message):
        return "Super Mario Bros. 3"
    if re.search(r"\bstreet\s+fighter\s+(?:2|ii|two)\b", normalized_message):
        if re.search(r"\b(champion|dash)\b", normalized_message):
            return "Street Fighter II: Champion Edition"
        if re.search(r"\b(hyper|turbo)\b", normalized_message):
            return "Street Fighter II: Hyper Fighting"
        # WHY(DEWEY-SEQUEL-01): the slot names the game the user asked for;
        # mapping to the subtitled arcade catalog cell ("...: The World
        # Warrior") is the media-lookup layer's job (dewey_chat
        # _numbered_title_shorthand_from_message), not the intent slot's.
        return "Street Fighter II"
    return ""


def _extract_media_game_title(message: str, active_subject: Optional[Any]) -> str:
    hardware_entity = _match_hardware_entity(message)
    if hardware_entity:
        return str(hardware_entity["title"])

    if _has_original_star_wars_arcade_hint(message):
        # WHY(DEWEY-STARWARS-01): "first/vector Star Wars arcade" is the 1983 Atari/Midway title,
        # not Sega's longer "Star Wars Arcade" record.
        return "Star Wars"

    normalized_message = normalize(message)
    if re.search(r"\b(?:ms|miss)\s+pac\s+man\b", normalized_message):
        # WHY(DEWEY-MEDIA-LOOKUP-01): without this guard the shorter alias
        # "pac man" matches inside "ms pac man" and routes Ms. Pac-Man cabinet
        # asks to the wrong title before the artwork index can correct it.
        return "Ms. Pac-Man"
    numbered_shorthand = _resolve_numbered_title_shorthand(normalized_message)
    if numbered_shorthand:
        return numbered_shorthand
    for _alias, canonical, pattern in _title_alias_patterns():
        if pattern.search(normalized_message):
            return canonical
    for _alias, title, pattern in _image_title_patterns():
        if pattern.search(normalized_message):
            return title

    normalized_active = _normalize_active_subject(active_subject)
    if normalized_active["title"]:
        return apply_title_alias(normalized_active["title"])

    return ""


def _extract_candidate_title_after_show_verb(user_message: str, *, require_show_prefix: bool = False) -> str:
    """Extract raw text after a show-verb phrase to use as explicit game title candidate.

    Used for garbled or unknown titles from speech-to-text so they are treated as explicit
    rather than inheriting previous active subject. Full words, no abbreviations.

    require_show_prefix=True returns "" when no show-verb phrase anchors the
    extraction instead of falling back to the whole message.
    WHY(DEWEY-FRONTDOOR-02): the whole-message fallback turned casual mentions
    ("The cabinet looks great tonight.") into fake titles like "looks great
    tonight", hijacking open chat into a media request.
    """
    if not user_message:
        return ""
    lower_text = user_message.lower().strip()
    # Common show prefixes; take everything after for candidate title.
    show_prefixes: List[str] = [
        "show me the ",
        "show me ",
        "show ",
        "i would love to see ",
        "i would like to see ",
        "i want to see ",
        "i need to see ",
        "i'd like to see ",
        "let me see ",
        "can you show me ",
        "can i see ",
        "can i see the ",
        "he showed me ",
        "she showed me ",
        "they showed me ",
        "it showed me ",
        "showed me ",
    ]
    for prefix in show_prefixes:
        if prefix in lower_text:
            start_index = lower_text.find(prefix)
            raw_candidate = user_message[start_index + len(prefix):].strip()
            # Strip leading visual reference words so "the control panel for that" does not
            # become a fake game title, but "shredders revenge" does.
            cleaned = re.sub(
                r"^(?:the |a |an |for |that |it |this |cabinet|console|system|box|packaging|arcade panel|control panel|marquee|gameplay|screenshots?|images?|artwork|visuals?|art|visual)\s*",
                "",
                raw_candidate,
                flags=re.IGNORECASE,
            ).strip()
            # If after stripping visual words, only pronoun/referent left, treat as titleless so we inherit active subject
            if re.match(r'^(from |of |for |that |it |this |the game|artwork)\b', cleaned, re.IGNORECASE) or cleaned.lower() in ['it', 'this', 'that', 'the game', 'artwork']:
                return ""
            return cleaned
    if require_show_prefix:
        return ""
    return user_message.strip()


def _resolve_game_title_for_media_request(user_message: str, active_subject: Optional[Any]) -> str:
    """Return explicit game title from current message if present, else inherit only for implicit.

    Follows EXPLICIT WINS. IMPLICIT INHERITS. rule strictly. Never lets previous subject
    override a named title in the current turn.
    """
    if _is_platform_hardware_only_request(user_message) and not _is_arcade_platform_title(_extract_hardware_platform_title(user_message)):
        return _extract_hardware_platform_title(user_message)

    generic_explicit_title_rejected = _has_rejected_generic_explicit_title_fragment(user_message)
    hardware_platform = _extract_hardware_platform_title(user_message)
    # WHY(DEWEY-MEDIA-LOOKUP-14): when a platform is present, extract the game
    # residue first so "Twinkle Tail from Sega Genesis" cannot be swallowed by
    # the Sega Genesis console-photo catalog title.
    game_title = ""
    if hardware_platform and not _is_arcade_platform_title(hardware_platform):
        game_title = _extract_title_phrase_with_platform_context(user_message)
    if game_title:
        return game_title

    # Try patterns first without active so explicit wins.
    game_title = _extract_media_game_title(user_message, None)
    if not game_title:
        game_title = _extract_known_accessory_title(user_message)
    if not game_title:
        game_title = _extract_title_phrase_with_platform_context(user_message)
    if not game_title:
        game_title = _extract_explicit_media_candidate_title(user_message)
    if not game_title and hardware_platform and not generic_explicit_title_rejected:
        game_title = hardware_platform
    if not game_title:
        # WHY(DEWEY-SUBJECT-LIFECYCLE-01): target regex too narrow for show + raw title phrases; use after-verb candidate for explicit unknown titles.
        if not _MEDIA_TARGET_RE.search(user_message or ""):
            candidate_title = _extract_candidate_title_after_show_verb(user_message)
            title_words = [word for word in candidate_title.split() if word]
            if _title_phrase_is_generic(candidate_title):
                generic_explicit_title_rejected = True
            elif candidate_title and len(title_words) >= 1:
                game_title = candidate_title
    if not game_title and generic_explicit_title_rejected:
        normalized_active = _normalize_active_subject(active_subject)
        if normalized_active["title"] and _MEDIA_TARGET_RE.search(user_message or ""):
            # WHY(DEWEY-SUBJECT-LIFECYCLE-02): media-only follow-ups like
            # "I would like to see the cabinet" should inherit the active
            # game; the generic-title guard only blocks stale inheritance when
            # the current turn appears to name a different vague subject.
            return apply_title_alias(normalized_active["title"])
        # WHY(DEWEY-GENERIC-SUBJECT-01): a rejected explicit fragment must not fall through and resurrect a stale active title.
        return ""
    if not game_title:
        # WHY(DEWEY-SUBJECT-LIFECYCLE-01): inherit active only for messages without any explicit title phrase (pure implicit case).
        game_title = _extract_media_game_title(user_message, active_subject)
    return "" if _title_phrase_is_generic(game_title) else game_title


def _build_base_media_slots(game_title: str, media_type: str) -> Dict[str, Any]:
    """Build common media slots. Extracted so _classify_media stays under 40 lines."""
    canonical = apply_title_alias(game_title)
    return {
        "game_title": canonical,
        "media_type": media_type,
        "rawTitle": game_title,
        "normalizedTitle": normalize_game_name(canonical),
        "mediaType": media_type,
    }


def _route_slots(target_key: str, *, reason: str) -> Dict[str, Any]:
    entry = ROUTE_REGISTRY[target_key]
    return {
        "targetGem": entry["targetGem"],
        "target_gem": entry["targetGem"],
        "displayName": entry["displayName"],
        "chipRenderable": bool(entry["chipRenderable"]),
        "reason": reason,
    }


def route_for_tag(target: str) -> Optional[Dict[str, Any]]:
    normalized_target = normalize(target).replace(" ", "_")
    for key, entry in ROUTE_REGISTRY.items():
        aliases = {
            key,
            str(entry["targetGem"]).replace("-", "_"),
            str(entry["targetGem"]).replace("_", " "),
            normalize(str(entry["displayName"])).replace(" ", "_"),
        }
        aliases.update(normalize(alias).replace(" ", "_") for alias in entry["directAliases"])
        if normalized_target in aliases:
            return _route_slots(key, reason="validated_llm_route_tag")
    return None


def _classify_route(normalized_text: str) -> Optional[Dict[str, Any]]:
    for key, entry in ROUTE_REGISTRY.items():
        for alias in entry["directAliases"]:
            if _contains_alias(normalized_text, alias):
                return {"intent": "route_handoff", "slots": _route_slots(key, reason=f"direct:{alias}")}

    has_action = bool(_ROUTE_ACTION_RE.search(normalized_text))
    for key, entry in ROUTE_REGISTRY.items():
        for alias in entry["topicAliases"]:
            if not _contains_alias(normalized_text, alias):
                continue
            if has_action or key in {"launchbox", "sam"}:
                return {"intent": "route_handoff", "slots": _route_slots(key, reason=f"topic:{alias}")}
    return None


_RELEASE_YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2})\b")
# WHY(DEWEY-DISAMBIG-01): duplicate game titles (Star Wars vs Star Wars Arcade) need studio hints.
_STUDIO_HINTS = (
    "data east",
    "electro mechanical",
    "nintendo",
    "cinematronics",
    "midway",
    "williams",
    "namco",
    "konami",
    "capcom",
    "sega",
    "atari",
    "taito",
    "bally",
    "stern",
    "irem",
    "exidy",
    "gottlieb",
    "snk",
    "technos",
    "toaplan",
    "cave",
    "banpresto",
)
_FROM_BY_STUDIO_RE = re.compile(
    r"\b(?:from|by)\s+([a-z][a-z0-9\s]{1,24}?)(?:\s+(?:in|from)\s+(?:19|20)\d{2}|\s+(?:cabinet|arcade|version|game)\b|\s*$)",
    re.IGNORECASE,
)


def _extract_release_year(message: str) -> str:
    """Return a four-digit release year when the user names one explicitly."""
    match = _RELEASE_YEAR_RE.search(str(message or ""))
    return match.group(1) if match else ""


def _extract_developer_mention(message: str) -> str:
    """Return a developer/publisher hint from the user message, if any."""
    normalized = normalize(message)
    if not normalized:
        return ""
    if _extract_hardware_platform_title(message):
        platform_stripped = _strip_platform_words(message)
        if not re.search(r"\b(?:by|from\s+(?!the\s*$))\b", normalize(platform_stripped)):
            # WHY(DEWEY-MEDIA-LOOKUP-14): "from Sega Genesis" is platform
            # scope, not a Sega developer hint; keeping both can over-filter
            # the artwork candidates before visual verification runs.
            return ""

    for hint in sorted(_STUDIO_HINTS, key=len, reverse=True):
        if re.search(rf"(?:^|\b){re.escape(hint)}(?:\b|$)", normalized):
            return " ".join(part.capitalize() for part in hint.split())

    match = _FROM_BY_STUDIO_RE.search(normalized)
    if match:
        studio = re.sub(r"\s+", " ", match.group(1)).strip()
        studio = re.sub(r"^(?:the|a|an)\s+", "", studio).strip()
        if studio and studio not in {"the", "a", "an"}:
            if _extract_hardware_platform_title(studio):
                # WHY(DEWEY-MEDIA-LOOKUP-11): "from the NES" is a platform
                # constraint, not a developer hint; treating it as publisher
                # metadata can block otherwise-correct title disambiguation.
                return ""
            return " ".join(part.capitalize() for part in studio.split())
    return ""


def _classify_media(message: str, active_subject: Optional[Any]) -> Optional[Dict[str, Any]]:
    """Determine if this is a show-media request and extract title using explicit-wins rule."""
    has_show_intent = bool(_MEDIA_SHOW_RE.search(message or "") or _MEDIA_STT_SHOW_RE.search(message or ""))
    if not message or not has_show_intent:
        return None
    if _is_platform_game_list_request(message):
        return None

    # WHY(DEWEY-SUBJECT-LIFECYCLE-01): delegate to resolver helper that implements explicit-wins so old active_subject cannot stick.
    game_title = _resolve_game_title_for_media_request(message, active_subject)
    if not game_title:
        return None

    media_type = _detect_media_type_from_message(message)
    # WHY(DEWEY-MEDIA-INTENT-01): a bare platform mention ("...from the NES") plus a "show"
    # verb must not turn a specific game request into a console-hardware lookup. When a real
    # game title is present (the resolved title is not itself a platform/hardware accessory),
    # default console-hardware media types back to game box art so "show me <game> from the
    # NES" returns the game's box art, not the console photo.
    if media_type in {"Console Photo", "Controller"} and not _title_is_hardware(game_title):
        media_type = "Box - Front"
    slots = _build_base_media_slots(game_title, media_type)
    hardware_platform = _extract_hardware_platform_title(message)
    if media_type in {"Console Photo", "Controller"} and hardware_platform:
        # WHY(DEWEY-HARDWARE-01): platform hardware is indexed by platform,
        # so "show me the Dreamcast" must not be treated as a game title.
        slots["platform"] = hardware_platform
        slots["platformHint"] = hardware_platform
    elif hardware_platform and not _title_is_hardware(game_title) and not slots.get("platform"):
        # WHY(DEWEY-MEDIA-INTENT-01): a game request that names a platform ("...from the NES")
        # scopes the game-art lookup to that platform instead of fuzzing across consoles.
        slots["platform"] = hardware_platform
        slots["platformHint"] = hardware_platform
    if media_type == "Accessories" and _extract_known_accessory_title(message):
        # WHY(DEWEY-HARDWARE-01): known NES accessories have exact catalog cells;
        # pinning the platform here avoids any fuzzy cross-platform substitute.
        slots["platform"] = "Nintendo Entertainment System"
        slots["platformHint"] = "Nintendo Entertainment System"
    # Inherit platform from active_subject for follow-up media requests on console games
    # (e.g. "can I see artwork from it?" after naming an NES game). This ensures
    # console artwork is pulled from the correct Dewey archive subfolder, not defaulted to arcade cabinet.
    if active_subject:
        normalized_active = _normalize_active_subject(active_subject)
        active_p = normalized_active.get("platform") or ""
        active_title = normalized_active.get("title") or ""
        active_title_matches = not active_title or normalize(active_title) == normalize(game_title)
        if active_p and not slots.get("platform") and active_title_matches:
            slots["platform"] = active_p
            slots["platformHint"] = active_p
    if media_type == "Screenshot - Gameplay" and _is_visual_overview_request(message):
        slots["media_type"] = "Arcade - Cabinet"
        slots["mediaType"] = "Arcade - Cabinet"
        slots["media_types"] = ["Arcade - Cabinet", "Screenshot - Gameplay"]
        slots["mediaTypes"] = ["Arcade - Cabinet", "Screenshot - Gameplay"]

    hardware_entity = _match_hardware_entity(message)
    if hardware_entity:
        slots["entity_kind"] = str(hardware_entity.get("kind") or "hardware")
        slots["entityKind"] = slots["entity_kind"]
        slots["media_titles"] = list(hardware_entity.get("media_titles") or [])
        slots["mediaTitles"] = slots["media_titles"]

    release_year = _extract_release_year(message)
    if not release_year and _has_original_star_wars_arcade_hint(message):
        release_year = "1983"
    if release_year:
        # WHY(DEWEY-DISAMBIG-01): year hints let the image resolver pick the 1983 Atari Star Wars cabinet.
        slots["requested_year"] = release_year
        slots["release_year"] = release_year
        slots["releaseYear"] = release_year

    developer = _extract_developer_mention(message)
    if developer:
        slots["requested_developer"] = developer
        slots["developer"] = developer
        slots["publisher"] = developer

    return {"intent": "media_request", "slots": slots}


def _classify_catalog_lookup(message: str, normalized_text: str) -> Optional[Dict[str, Any]]:
    """Treat title+platform or title+media phrases as deterministic archive lookups."""
    if not message or _is_lore_question(normalized_text):
        return None
    if _RUNTIME_GAME_STATUS_RE.search(message or ""):
        return None
    if _is_platform_game_list_request(message):
        return None

    game_title = ""
    hardware_platform = _extract_hardware_platform_title(message)
    if _is_platform_hardware_only_request(message) and not _is_arcade_platform_title(hardware_platform):
        game_title = hardware_platform
    if not game_title and hardware_platform and not _is_arcade_platform_title(hardware_platform):
        game_title = _extract_title_phrase_with_platform_context(message)
    if not game_title:
        game_title = _extract_media_game_title(message, active_subject=None)
    if not game_title:
        # WHY(DEWEY-FRONTDOOR-02): without a show-verb anchor, this fallback
        # invented titles out of casual sentences ("The cabinet looks great
        # tonight." -> "looks great tonight") and a bare media noun then
        # hijacked open chat into a media request. A catalog lookup needs a
        # real title, a platform, or an anchored explicit phrase.
        game_title = _extract_explicit_media_candidate_title(message, require_show_prefix=True)
    if _title_phrase_is_generic(game_title):
        return None
    if not game_title:
        return None

    has_media_target = bool(_MEDIA_TARGET_RE.search(message or ""))
    if not hardware_platform and not has_media_target:
        return None

    media_type = _detect_media_type_from_message(message)
    if media_type in {"Console Photo", "Controller"} and not _title_is_hardware(game_title):
        media_type = "Box - Front"

    slots = _build_base_media_slots(game_title, media_type)
    if hardware_platform and _title_is_hardware(game_title):
        slots["platform"] = hardware_platform
        slots["platformHint"] = hardware_platform
    elif hardware_platform and not _title_is_hardware(game_title):
        # WHY(DEWEY-MEDIA-LOOKUP-06): a terse "Super Mario Bros. SNES" is still
        # an archive lookup in Dewey's workflow; pinning the platform lets the
        # backend resolver attach verified local media instead of hoping the LLM
        # emits a show_game_media tool call.
        slots["platform"] = hardware_platform
        slots["platformHint"] = hardware_platform
    return {"intent": "media_request", "slots": slots}


def _classify_platform_game_list(message: str) -> Optional[Dict[str, Any]]:
    platform = _extract_hardware_platform_title(message)
    if not platform or not _is_platform_game_list_request(message):
        return None
    return {
        "intent": "library_list",
        "slots": {
            "platform": platform,
            "platformHint": platform,
        },
    }


def _classify_contextual_title_lookup(message: str, active_subject: Optional[Any]) -> Optional[Dict[str, Any]]:
    platform = _normalize_active_subject(active_subject).get("platform", "")
    if not platform or _is_lore_question(normalize(message)):
        return None

    game_title = _extract_media_game_title(message, active_subject=None)
    if not game_title or _title_phrase_is_generic(game_title) or _title_is_hardware(game_title):
        return None

    slots = _build_base_media_slots(game_title, _detect_media_type_from_message(message))
    slots["platform"] = platform
    slots["platformHint"] = platform
    # WHY(DEWEY-SHORT-TITLE-01): terse follow-ups like "Sonic 1" after
    # "Sega Genesis games" need the recent platform but must not invent one.
    return {"intent": "media_request", "slots": slots}


def _is_news_query(normalized_text: str) -> bool:
    return any(keyword in normalized_text for keyword in _NEWS_KEYWORDS)


def _is_screen_look_request(normalized_text: str) -> bool:
    # WHY(DEWEY-13): screen vision is a paid/privacy-sensitive call, so it is
    # only opened by deterministic explicit look phrases and never ambient chat.
    return bool(_SCREEN_LOOK_RE.search(normalized_text))


def _coach_soft_enabled() -> bool:
    return os.getenv("AA_DEWEY_COACH_SOFT", "").strip().lower() in _COACH_SOFT_TRUE_VALUES


def _is_coach_request(normalized_text: str) -> bool:
    # WHY(COACH-1): live coaching also costs a screenshot plus Gemini Vision call,
    # so it needs an explicit gameplay-help phrase after route/media/look priority.
    if _COACH_REQUEST_RE.search(normalized_text):
        return True
    if not _coach_soft_enabled():
        return False
    if _COACH_SOFT_NEGATIVE_GUARD_RE.search(normalized_text):
        return False
    return bool(_COACH_SOFT_REQUEST_RE.search(normalized_text))


def _is_trivia_request(normalized_text: str) -> bool:
    return bool(re.search(r"\b(trivia|quiz|question|questions|test me)\b", normalized_text))


def _extract_known_title(message: str) -> str:
    normalized_message = normalize(message)
    for _alias, canonical, pattern in _title_alias_patterns():
        if pattern.search(normalized_message):
            return canonical
    for _alias, title, pattern in _image_title_patterns():
        if pattern.search(normalized_message):
            return title
    return ""


def _is_lore_question(normalized_text: str) -> bool:
    return bool(
        re.search(
            r"\b(tell me about|who made|who created|history|historian|why did|what is|what was|when did|compare|arcade version|home version)\b",
            normalized_text,
        )
    )


def classify(text: str, active_subject: Optional[Any] = None, has_prior_turns: bool = False) -> Dict[str, Any]:
    """Classify a Dewey turn without calling the model."""
    raw_text = str(text or "")
    normalized_text = normalize(raw_text)
    if not normalized_text:
        return {"intent": "open_chat", "slots": {}}

    route_verdict = _classify_route(normalized_text)
    if route_verdict:
        return route_verdict

    media_verdict = _classify_media(raw_text, active_subject)
    if media_verdict:
        return media_verdict

    if _is_screen_look_request(normalized_text):
        return {"intent": "screen_look", "slots": {}}

    if _is_coach_request(normalized_text):
        return {"intent": "coach_request", "slots": {}}

    if _is_news_query(normalized_text):
        return {"intent": "news_query", "slots": {}}

    list_verdict = _classify_platform_game_list(raw_text)
    if list_verdict:
        return list_verdict

    if _is_trivia_request(normalized_text):
        title = _extract_known_title(raw_text)
        return {"intent": "trivia_request", "slots": {"rawTitle": title, "normalizedTitle": normalize_game_name(title)} if title else {}}

    hardware_entity = _match_hardware_entity(raw_text)
    if hardware_entity:
        return {
            "intent": "hardware_entity",
            "slots": {
                "title": hardware_entity["title"],
                "entityKind": hardware_entity.get("kind", "hardware"),
                "mediaTitles": list(hardware_entity.get("media_titles") or []),
            },
        }

    title = _extract_known_title(raw_text)
    if title and _is_lore_question(normalized_text):
        canonical_title = apply_title_alias(title)
        return {
            "intent": "lore_question",
            "slots": {
                "rawTitle": title,
                "normalizedTitle": normalize_game_name(canonical_title),
                "game_title": canonical_title,
            },
        }

    catalog_verdict = _classify_catalog_lookup(raw_text, normalized_text)
    if catalog_verdict:
        return catalog_verdict

    contextual_media_verdict = _classify_contextual_title_lookup(raw_text, active_subject)
    if contextual_media_verdict:
        return contextual_media_verdict

    if has_prior_turns and _is_lore_question(normalized_text):
        return {"intent": "lore_question", "slots": {}}

    return {"intent": "open_chat", "slots": {}}
