"""On-demand screen vision for Dewey."""

from __future__ import annotations

import base64
import binascii
import json
import logging
import mimetypes
import os
import tempfile
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from backend.constants.drive_root import get_drive_root_or_none
from backend.services.ai_config import GEMINI_ENDPOINT, GEMINI_MODEL
from backend.services.supabase_proxy_auth import build_supabase_proxy_headers

try:
    import mss
    import mss.tools

    MSS_AVAILABLE = True
except ImportError:
    mss = None
    MSS_AVAILABLE = False

try:
    import httpx

    HTTPX_AVAILABLE = True
except ImportError:
    httpx = None
    HTTPX_AVAILABLE = False

logger = logging.getLogger(__name__)

DEWEY_VISION_SCREENSHOT_DIR = Path(tempfile.gettempdir()) / "arcade-assistant" / "dewey-vision"
DEWEY_VISION_TIMEOUT_S = 15.0
DEWEY_VISION_MAX_TOKENS = 512
DEWEY_VISION_TEMPERATURE = 0.3
DEWEY_COACHING_MAX_TOKENS = 768
DEWEY_COACHING_TEMPERATURE = 0.4
DEWEY_REFERENCE_VISION_MAX_TOKENS = 768
DEWEY_REFERENCE_VISION_TEMPERATURE = 0.1
DEWEY_ARTWORK_VERIFICATION_MAX_TOKENS = 8192  # WHY(DEWEY-VERIFY-TOKENS-01): gemini-2.5-pro thinking tokens draw from maxOutputTokens; 512 truncated the verification JSON, causing _parse_artwork_verification to fail on valid catalog hits and forcing the "no verified visual match" fallback.
DEWEY_ARTWORK_VERIFICATION_TEMPERATURE = 0.0
DEWEY_ARTWORK_VERIFICATION_CANDIDATE_LIMIT = 6
DEWEY_ARTWORK_VERIFICATION_MIN_CONFIDENCE = 0.55
DEWEY_VISION_DEFLECTION = (
    "I tried to look, but my optics couldn't grab the frame right now. "
    "Tell me what you see and I'll try to help."
)
DEWEY_REFERENCE_IMAGE_DEFLECTION = (
    "I tried to inspect that reference image, but I couldn't identify it reliably right now. "
    "Try another clear photo and I'll take another look."
)
PromptBuilder = Callable[[str, str], str]

REFERENCE_IDENTIFICATION_FIELDS = (
    "detected_game_title",
    "platform",
    "likely_media_type",
    "condition_style_notes",
    "confidence",
    "visual_description",
)
ARTWORK_VERIFICATION_FIELDS = (
    "selected_media_type",
    "verified_path",
    "confidence",
    "reasoning",
)
DEWEY_ARTWORK_LIBRARY_ROOT = "Dewey Images Artwork for Arcade Assistant General Questions"


@dataclass(frozen=True)
class DeweyVisionResult:
    description: str
    source: str
    captured_at: Optional[str]
    provenance: str

    def as_response(self) -> Dict[str, Optional[str]]:
        return {
            "description": self.description,
            "source": self.source,
            "captured_at": self.captured_at,
            "provenance": self.provenance,
        }


@dataclass(frozen=True)
class DeweyReferenceImageResult:
    description: str
    source: str
    captured_at: Optional[str]
    provenance: str
    image_base64: Optional[str] = None
    identification: Optional[Dict[str, Any]] = None

    def as_response(self) -> Dict[str, Any]:
        response: Dict[str, Any] = {
            "description": self.description,
            "source": self.source,
            "captured_at": self.captured_at,
            "provenance": self.provenance,
        }
        if self.image_base64 and self.identification:
            response["reference_image"] = {
                "image_base64": self.image_base64,
                "identification": self.identification,
            }
        return response


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _deflection_result() -> DeweyVisionResult:
    return DeweyVisionResult(
        description=DEWEY_VISION_DEFLECTION,
        source="deflection",
        captured_at=None,
        provenance="vision_unavailable",
    )


def _reference_image_deflection_result() -> DeweyReferenceImageResult:
    return DeweyReferenceImageResult(
        description=DEWEY_REFERENCE_IMAGE_DEFLECTION,
        source="deflection",
        captured_at=None,
        provenance="vision_unavailable",
    )


def _gemini_api_key() -> str:
    return (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()


def _gemini_proxy_url() -> str:
    supabase_url = (os.getenv("SUPABASE_URL") or "").strip().rstrip("/")
    return f"{supabase_url}/functions/v1/gemini-proxy" if supabase_url else ""


def _gemini_proxy_available() -> bool:
    if not _gemini_proxy_url():
        return False
    try:
        build_supabase_proxy_headers()
        return True
    except RuntimeError:
        return False


def capture_game_screen(screenshot_dir: Optional[Path] = None) -> Optional[Path]:
    """Capture the cabinet game display for a single Dewey look request."""
    if not MSS_AVAILABLE:
        logger.error("panel=dewey vision_capture_unavailable reason=mss_missing")
        return None

    target_dir = screenshot_dir or DEWEY_VISION_SCREENSHOT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    filepath = target_dir / f"dewey_live_screen_{timestamp}_{uuid.uuid4().hex}.png"

    try:
        with mss.mss() as sct:
            # WHY(DEWEY-13): Sam's proven capture path prefers the secondary monitor,
            # where the cabinet normally runs fullscreen games, then falls back to all displays.
            if len(sct.monitors) > 2:
                monitor = sct.monitors[2]
                logger.info("panel=dewey vision_capture_monitor selected=secondary monitor=%s", monitor)
            else:
                monitor = sct.monitors[0]
                logger.info("panel=dewey vision_capture_monitor selected=all_displays")

            # WHY(DEWEY-13): PAUSE-1 places Dewey over the game on single-monitor rigs.
            # R1 captures the full stable frame; cropping the overlay region is a v2 field fix.
            screenshot = sct.grab(monitor)
            mss.tools.to_png(screenshot.rgb, screenshot.size, output=str(filepath))
    except Exception as exc:
        logger.exception("panel=dewey vision_capture_failed error=%s", exc)
        return None

    logger.info("panel=dewey vision_capture_created path=%s", filepath)
    return filepath


def _build_historian_prompt(game_title: str, platform: str) -> str:
    title = (game_title or "Unknown").strip() or "Unknown"
    system = (platform or "Unknown").strip() or "Unknown"
    return f"""You are Dewey, the friendly and knowledgeable arcade historian assistant at a home arcade cabinet. You are looking at a live screenshot of the game currently being played.

Game title: {title}
Platform: {system}

Describe what you see on the screen in a conversational, helpful way. Focus on:
- What is happening in the game, such as gameplay state, score, or level
- Any notable visual elements, such as characters, enemies, or items
- Context that would help the player, such as the stage or challenge

Keep your response concise, 2-4 sentences. Speak naturally as Dewey - you are a friend looking over their shoulder, not a technical analyzer. If you can't tell what's on screen or the image is unclear, say so honestly.

IMPORTANT: Do not make up details you can't see. If you're unsure about something, say "it looks like" rather than stating it as fact."""


def _build_coaching_prompt(game_title: str, platform: str) -> str:
    title = (game_title or "Unknown").strip() or "Unknown"
    system = (platform or "Unknown").strip() or "Unknown"
    # WHY(COACH-2): coaching prompt now assumes Google Search grounding may provide
    # additional game-specific tips alongside the screenshot analysis. The model should
    # combine what it sees with what it finds online.
    return f"""You are Dewey, the friendly live gameplay coach at a home arcade cabinet. The player has explicitly asked for help, and you are looking at one frozen screenshot from the game they are playing right now.

Game title: {title}
Platform: {system}

Give brief, specific, actionable gameplay advice based on:
- What you can see in the screenshot right now
- What you know about this game, genre, enemies, hazards, routes, timing, or scoring
- Any tips or strategies from your search results for this specific game
- The next move the player can try immediately

Keep the response encouraging and practical, 4-6 sentences. Start with what the situation looks like, then give the best next action, then one small strategy tip. Use phrases like "I can see" only for visible details, and phrases like "In this game" for general knowledge or search results. If the screenshot is unclear, say that clearly and give a safe general tip instead of inventing screen details."""


def _build_reference_image_identification_prompt(game_title: str = "", platform: str = "") -> str:
    title_hint = (game_title or "").strip()
    platform_hint = (platform or "").strip()
    hints = []
    if title_hint:
        hints.append(f"User-provided title hint: {title_hint}")
    if platform_hint:
        hints.append(f"User-provided platform hint: {platform_hint}")
    hint_block = "\n".join(hints) if hints else "No user-provided title or platform hint."

    return f"""You are Dewey's visual artwork identifier for a home arcade assistant. The user provided a reference photo that may show video game artwork, a cabinet, a console, media packaging, a disc, a cartridge, a marquee, a flyer, a title screen, or related game hardware.

{hint_block}

Identify what is visible without checking the local archive yet. This is Task 1 only: describe and identify the reference image so a later verification step can compare it to candidate archive artwork.

Return ONLY a valid JSON object with exactly these keys:
{{
  "detected_game_title": "string or null",
  "platform": "string or null",
  "likely_media_type": "Box - Front, Box - Back, Cart - Front, Disc, Arcade - Cabinet, Arcade - Marquee, Arcade - Control Panel, Arcade - Flyer, Screenshot - Gameplay, Screenshot - Title, Console Photo, or Unknown",
  "condition_style_notes": "short string with visible condition, crop, angle, region, style, or uncertainty notes",
  "confidence": 0.0,
  "visual_description": "one concise sentence describing what is visible"
}}

Use a confidence number from 0.0 to 1.0. If the image is unclear, use null for uncertain title/platform, "Unknown" for media type, and a low confidence. Do not wrap the JSON in Markdown."""


def _parse_gemini_description(response: Dict[str, Any]) -> str:
    # Supabase gemini-proxy normalizes responses to Claude-compatible content.
    proxy_content = response.get("content") if isinstance(response, dict) else None
    if isinstance(proxy_content, list):
        for part in proxy_content:
            if isinstance(part, dict):
                text = str(part.get("text") or "").strip()
                if text:
                    return text

    candidates = response.get("candidates") if isinstance(response, dict) else None
    if not candidates:
        logger.warning("panel=dewey vision_gemini_empty_candidates")
        return ""

    first = candidates[0] if isinstance(candidates[0], dict) else {}
    content = first.get("content") if isinstance(first, dict) else {}
    parts = content.get("parts") if isinstance(content, dict) else None
    if not parts:
        logger.warning("panel=dewey vision_gemini_empty_parts")
        return ""

    for part in parts:
        if isinstance(part, dict):
            text = str(part.get("text") or "").strip()
            if text:
                return text

    logger.warning("panel=dewey vision_gemini_no_text_part")
    return ""


def _proxy_payload_from_gemini_request(request_body: Dict[str, Any]) -> Dict[str, Any]:
    messages = []
    for content in request_body.get("contents") or []:
        if not isinstance(content, dict):
            continue
        blocks = []
        for part in content.get("parts") or []:
            if not isinstance(part, dict):
                continue
            if part.get("text"):
                blocks.append({"type": "text", "text": str(part["text"])})
                continue
            inline_data = part.get("inline_data") or part.get("inlineData")
            if isinstance(inline_data, dict) and inline_data.get("data"):
                blocks.append(
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": str(
                                inline_data.get("mime_type")
                                or inline_data.get("mimeType")
                                or "image/png"
                            ),
                            "data": str(inline_data["data"]),
                        },
                    }
                )
        if blocks:
            role = "assistant" if content.get("role") == "model" else "user"
            messages.append({"role": role, "content": blocks})

    generation_config = request_body.get("generationConfig") or {}
    payload: Dict[str, Any] = {
        "messages": messages,
        "model": GEMINI_MODEL,
        "max_tokens": generation_config.get("maxOutputTokens", DEWEY_VISION_MAX_TOKENS),
        "temperature": generation_config.get("temperature", DEWEY_VISION_TEMPERATURE),
    }
    response_mime_type = generation_config.get("responseMimeType")
    if response_mime_type:
        payload["response_mime_type"] = response_mime_type
    return payload


async def _post_gemini_vision_request(
    request_body: Dict[str, Any],
    api_key: str,
) -> Dict[str, Any]:
    async with httpx.AsyncClient(timeout=DEWEY_VISION_TIMEOUT_S) as client:
        if api_key:
            response = await client.post(
                f"{GEMINI_ENDPOINT}?key={api_key}",
                json=request_body,
                headers={"Content-Type": "application/json"},
            )
        else:
            response = await client.post(
                _gemini_proxy_url(),
                json=_proxy_payload_from_gemini_request(request_body),
                headers=build_supabase_proxy_headers({"Content-Type": "application/json"}),
            )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("Gemini vision returned a non-object response")
        return payload


def _strip_json_fence(text: str) -> str:
    cleaned = text.strip()
    if not cleaned.startswith("```"):
        return cleaned

    lines = cleaned.splitlines()
    if lines and lines[0].strip().startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip().startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines).strip()


def _clean_reference_text(value: Any) -> Optional[str]:
    cleaned = str(value or "").strip()
    return cleaned or None


def _parse_reference_confidence(value: Any) -> float:
    if isinstance(value, str):
        raw = value.strip()
        is_percent = raw.endswith("%")
        raw = raw[:-1].strip() if is_percent else raw
        parsed = float(raw)
        if is_percent:
            parsed = parsed / 100.0
    else:
        parsed = float(value)

    if parsed > 1.0 and parsed <= 100.0:
        parsed = parsed / 100.0
    if parsed < 0.0 or parsed > 1.0:
        raise ValueError(f"reference confidence out of range: {parsed}")
    return parsed


def _parse_reference_identification(text: str) -> Dict[str, Any]:
    raw = _strip_json_fence(text)
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Gemini reference identification was not valid JSON: {exc}") from exc

    if not isinstance(payload, dict):
        raise ValueError("Gemini reference identification was not a JSON object")

    missing = [field for field in REFERENCE_IDENTIFICATION_FIELDS if field not in payload]
    if missing:
        raise ValueError(f"Gemini reference identification omitted fields: {missing}")

    return {
        "detected_game_title": _clean_reference_text(payload.get("detected_game_title")),
        "platform": _clean_reference_text(payload.get("platform")),
        "likely_media_type": _clean_reference_text(payload.get("likely_media_type")) or "Unknown",
        "condition_style_notes": _clean_reference_text(payload.get("condition_style_notes")),
        "confidence": _parse_reference_confidence(payload.get("confidence")),
        "visual_description": _clean_reference_text(payload.get("visual_description")),
    }


def _reference_image_description(identification: Dict[str, Any]) -> str:
    visual_description = _clean_reference_text(identification.get("visual_description"))
    if visual_description:
        return visual_description

    title = _clean_reference_text(identification.get("detected_game_title"))
    platform = _clean_reference_text(identification.get("platform"))
    media_type = _clean_reference_text(identification.get("likely_media_type"))
    if title:
        platform_part = f" on {platform}" if platform else ""
        media_part = f" as {media_type}" if media_type and media_type != "Unknown" else ""
        return f"The reference image appears to show {title}{platform_part}{media_part}."

    return "I inspected the reference image, but I could not identify a specific game from it."


def _artwork_verification_no_match(reasoning: str) -> Dict[str, Any]:
    return {
        "selected_media_type": None,
        "verified_path": None,
        "confidence": 0.0,
        "reasoning": str(reasoning or "No reliable artwork candidate was verified.").strip(),
    }


def _media_type_from_candidate_path(candidate_path: str) -> str:
    parts = [
        part
        for part in str(candidate_path or "").replace("\\", "/").strip("/").split("/")
        if part
    ]
    if len(parts) >= 2:
        return parts[-2]
    return "Unknown"


def _candidate_path_options(candidate_path: str) -> list[Path]:
    raw = str(candidate_path or "").strip()
    if not raw:
        return []

    normalized = raw.replace("\\", "/").strip("/")
    path = Path(raw)
    if path.is_absolute():
        return [path]

    drive_root = get_drive_root_or_none()
    if not drive_root:
        return [Path(normalized)]

    root = Path(drive_root)
    options = [root / normalized]
    lower = normalized.lower()
    if not lower.startswith("launchbox/images/"):
        options.append(root / "LaunchBox" / "Images" / normalized)
    if not lower.startswith(DEWEY_ARTWORK_LIBRARY_ROOT.lower()):
        options.append(root / DEWEY_ARTWORK_LIBRARY_ROOT / normalized)
    return options


def _resolve_candidate_image_path(candidate_path: str) -> Optional[Path]:
    for option in _candidate_path_options(candidate_path):
        try:
            if option.is_file():
                return option
        except OSError as exc:
            logger.warning(
                "panel=dewey artwork_candidate_stat_failed candidate_path=%s resolved_path=%s error=%s",
                candidate_path,
                option,
                exc,
            )
    return None


def _image_mime_type_for_path(image_path: Path) -> str:
    mime_type, _encoding = mimetypes.guess_type(str(image_path))
    if not mime_type or not mime_type.startswith("image/"):
        raise ValueError(f"candidate is not a supported image type: {image_path}")
    return mime_type


def _load_artwork_candidate_parts(candidate_paths: list[Any]) -> list[Dict[str, Any]]:
    loaded: list[Dict[str, Any]] = []
    seen: set[str] = set()
    for candidate in candidate_paths or []:
        candidate_label = str(candidate or "").replace("\\", "/").strip("/")
        if not candidate_label or candidate_label in seen:
            continue
        seen.add(candidate_label)

        resolved_path = _resolve_candidate_image_path(candidate_label)
        if not resolved_path:
            logger.warning("panel=dewey artwork_candidate_missing candidate_path=%s", candidate_label)
            continue

        try:
            mime_type = _image_mime_type_for_path(resolved_path)
            image_data = base64.b64encode(resolved_path.read_bytes()).decode("utf-8")
        except (OSError, ValueError) as exc:
            logger.warning(
                "panel=dewey artwork_candidate_load_failed candidate_path=%s resolved_path=%s error=%s",
                candidate_label,
                resolved_path,
                exc,
            )
            continue

        loaded.append(
            {
                "candidate_path": candidate_label,
                "media_type": _media_type_from_candidate_path(candidate_label),
                "mime_type": mime_type,
                "image_base64": image_data,
            }
        )
        if len(loaded) >= DEWEY_ARTWORK_VERIFICATION_CANDIDATE_LIMIT:
            break

    return loaded


def _build_artwork_verification_prompt(candidates: list[Dict[str, Any]]) -> str:
    candidate_lines = "\n".join(
        (
            f"- Candidate {index}: path={candidate['candidate_path']} "
            f"media_type={candidate['media_type']}"
        )
        for index, candidate in enumerate(candidates, start=1)
    )
    return f"""You are Dewey's visual artwork verifier. Compare the user's reference photo to the local candidate artwork images and choose only a candidate that visually matches the same game/artwork object.

Candidates:
{candidate_lines}

Return ONLY a valid JSON object with exactly these keys:
{{
  "selected_media_type": "string or null",
  "verified_path": "exact candidate path string or null",
  "confidence": 0.0,
  "reasoning": "brief visual reason for the decision"
}}

Use confidence from 0.0 to 1.0. If none of the candidates reliably match the reference image, set verified_path to null, selected_media_type to null, confidence to 0.0, and explain why. Do not wrap the JSON in Markdown."""


def _build_text_artwork_verification_prompt(
    *,
    user_request: str,
    game_title: str,
    platform: str,
    media_type: str,
    candidates: list[Dict[str, Any]],
) -> str:
    candidate_lines = "\n".join(
        (
            f"- Candidate {index}: path={candidate['candidate_path']} "
            f"media_type={candidate['media_type']}"
        )
        for index, candidate in enumerate(candidates, start=1)
    )
    return f"""You are Dewey's visual artwork verifier. The user asked for local video game artwork or media, and the backend normalized the request before lookup.

User request:
{user_request or "(not supplied)"}

Normalized target:
- title: {game_title or "Unknown"}
- platform: {platform or "Unknown"}
- requested_media_type: {media_type or "Unknown"}

Compare the local candidate artwork images to that normalized target. Choose only a candidate that visually matches the same title/platform/media object. Do not choose a candidate just because it is the nearest available image.

Candidates:
{candidate_lines}

Return ONLY a valid JSON object with exactly these keys:
{{
  "selected_media_type": "string or null",
  "verified_path": "exact candidate path string or null",
  "confidence": 0.0,
  "reasoning": "brief visual reason for the decision"
}}

Use confidence from 0.0 to 1.0. If none of the candidates reliably match the request, set verified_path to null, selected_media_type to null, confidence to 0.0, and explain why. Do not wrap the JSON in Markdown."""


def _parse_artwork_verification(text: str, candidates: list[Dict[str, Any]]) -> Dict[str, Any]:
    raw = _strip_json_fence(text)
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Gemini artwork verification was not valid JSON: {exc}") from exc

    if not isinstance(payload, dict):
        raise ValueError("Gemini artwork verification was not a JSON object")

    missing = [field for field in ARTWORK_VERIFICATION_FIELDS if field not in payload]
    if missing:
        raise ValueError(f"Gemini artwork verification omitted fields: {missing}")

    valid_by_key = {
        str(candidate["candidate_path"]).replace("\\", "/").strip("/"): candidate
        for candidate in candidates
    }
    raw_path = _clean_reference_text(payload.get("verified_path"))
    verified_path = None
    if raw_path and raw_path.lower() not in {"null", "none", "no match", "no_match"}:
        normalized_path = raw_path.replace("\\", "/").strip("/")
        if normalized_path not in valid_by_key:
            raise ValueError(f"Gemini selected a path outside the candidate set: {normalized_path}")
        verified_path = normalized_path

    confidence = _parse_reference_confidence(payload.get("confidence"))
    if verified_path and confidence < DEWEY_ARTWORK_VERIFICATION_MIN_CONFIDENCE:
        logger.warning(
            "panel=dewey artwork_verification_low_confidence verified_path=%s confidence=%s",
            verified_path,
            confidence,
        )
        verified_path = None
        confidence = 0.0

    selected_media_type = _clean_reference_text(payload.get("selected_media_type"))
    if verified_path and not selected_media_type:
        selected_media_type = str(valid_by_key[verified_path].get("media_type") or "Unknown")

    return {
        "selected_media_type": selected_media_type if verified_path else None,
        "verified_path": verified_path,
        "confidence": confidence if verified_path else 0.0,
        "reasoning": _clean_reference_text(payload.get("reasoning")) or "No reasoning returned.",
    }


def _prepare_reference_image_payload(reference_image_base64: str) -> tuple[str, str]:
    raw = str(reference_image_base64 or "").strip()
    if not raw:
        raise ValueError("reference_image_base64 was empty")

    mime_type = "image/png"
    payload = raw
    if raw.lower().startswith("data:"):
        header, separator, data = raw.partition(",")
        if not separator:
            raise ValueError("reference image data URL was missing a comma separator")
        if ";base64" not in header.lower():
            raise ValueError("reference image data URL was not base64 encoded")
        declared_mime = header[5:].split(";", 1)[0].strip().lower()
        if declared_mime:
            if not declared_mime.startswith("image/"):
                raise ValueError(f"reference image data URL had non-image MIME type: {declared_mime}")
            mime_type = declared_mime
        payload = data

    compact_payload = "".join(payload.split())
    if not compact_payload:
        raise ValueError("reference_image_base64 contained no image data")

    try:
        # WHY(REFERENCE-VISION-1): validate=True catches malformed uploads before
        # a paid Gemini call and keeps the failure visible in backend logs.
        base64.b64decode(compact_payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"reference_image_base64 was not valid base64: {exc}") from exc

    return compact_payload, mime_type


async def _call_gemini_vision(
    image_path: Path,
    game_title: str,
    platform: str,
    api_key: str,
    *,
    prompt_builder: PromptBuilder = _build_historian_prompt,
    max_tokens: int = DEWEY_VISION_MAX_TOKENS,
    temperature: float = DEWEY_VISION_TEMPERATURE,
) -> str:
    image_data = base64.b64encode(image_path.read_bytes()).decode("utf-8")
    request_body = {
        "contents": [
            {
                "parts": [
                    {"text": prompt_builder(game_title, platform)},
                    {
                        "inline_data": {
                            "mime_type": "image/png",
                            "data": image_data,
                        }
                    },
                ]
            }
        ],
        "generationConfig": {
            # WHY(DEWEY-13): live screen answers need a little conversational warmth
            # while staying grounded in the screenshot.
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
        },
    }

    return _parse_gemini_description(await _post_gemini_vision_request(request_body, api_key))


async def _call_gemini_reference_vision(
    image_base64: str,
    mime_type: str,
    api_key: str,
    *,
    game_title: str = "",
    platform: str = "",
) -> Dict[str, Any]:
    request_body = {
        "contents": [
            {
                "parts": [
                    {"text": _build_reference_image_identification_prompt(game_title, platform)},
                    {
                        "inline_data": {
                            "mime_type": mime_type,
                            "data": image_base64,
                        }
                    },
                ]
            }
        ],
        "generationConfig": {
            # WHY(REFERENCE-VISION-1): this path feeds a later verifier, so it
            # should be deterministic structured identification, not prose.
            "temperature": DEWEY_REFERENCE_VISION_TEMPERATURE,
            "maxOutputTokens": DEWEY_REFERENCE_VISION_MAX_TOKENS,
            "responseMimeType": "application/json",
        },
    }

    text = _parse_gemini_description(await _post_gemini_vision_request(request_body, api_key))
    if not text:
        raise ValueError("Gemini reference identification returned no text")
    return _parse_reference_identification(text)


async def _call_gemini_artwork_verification(
    reference_image_base64: str,
    reference_mime_type: str,
    candidates: list[Dict[str, Any]],
    api_key: str,
) -> Dict[str, Any]:
    parts: list[Dict[str, Any]] = [
        {"text": _build_artwork_verification_prompt(candidates)},
        {"text": "Reference photo:"},
        {
            "inline_data": {
                "mime_type": reference_mime_type,
                "data": reference_image_base64,
            }
        },
    ]
    for index, candidate in enumerate(candidates, start=1):
        parts.extend(
            [
                {
                    "text": (
                        f"Candidate {index}: path={candidate['candidate_path']} "
                        f"media_type={candidate['media_type']}"
                    )
                },
                {
                    "inline_data": {
                        "mime_type": candidate["mime_type"],
                        "data": candidate["image_base64"],
                    }
                },
            ]
        )

    request_body = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            # WHY(REFERENCE-VISION-2): verification should select among concrete
            # local files deterministically, not invent a better-looking candidate.
            "temperature": DEWEY_ARTWORK_VERIFICATION_TEMPERATURE,
            "maxOutputTokens": DEWEY_ARTWORK_VERIFICATION_MAX_TOKENS,
            "responseMimeType": "application/json",
        },
    }

    text = _parse_gemini_description(await _post_gemini_vision_request(request_body, api_key))
    if not text:
        raise ValueError("Gemini artwork verification returned no text")
    return _parse_artwork_verification(text, candidates)


async def _call_gemini_text_artwork_verification(
    *,
    user_request: str,
    game_title: str,
    platform: str,
    media_type: str,
    candidates: list[Dict[str, Any]],
    api_key: str,
) -> Dict[str, Any]:
    parts: list[Dict[str, Any]] = [
        {
            "text": _build_text_artwork_verification_prompt(
                user_request=user_request,
                game_title=game_title,
                platform=platform,
                media_type=media_type,
                candidates=candidates,
            )
        }
    ]
    for index, candidate in enumerate(candidates, start=1):
        parts.extend(
            [
                {
                    "text": (
                        f"Candidate {index}: path={candidate['candidate_path']} "
                        f"media_type={candidate['media_type']}"
                    )
                },
                {
                    "inline_data": {
                        "mime_type": candidate["mime_type"],
                        "data": candidate["image_base64"],
                    }
                },
            ]
        )

    request_body = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            # WHY(REFERENCE-VISION-3): text media requests need the same
            # deterministic local-file selection as photo matching.
            "temperature": DEWEY_ARTWORK_VERIFICATION_TEMPERATURE,
            "maxOutputTokens": DEWEY_ARTWORK_VERIFICATION_MAX_TOKENS,
            "responseMimeType": "application/json",
        },
    }

    text = _parse_gemini_description(await _post_gemini_vision_request(request_body, api_key))
    if not text:
        raise ValueError("Gemini text artwork verification returned no text")
    return _parse_artwork_verification(text, candidates)


def _delete_ephemeral_capture(image_path: Optional[Path]) -> None:
    if not image_path:
        return
    try:
        image_path.unlink(missing_ok=True)
        logger.info("panel=dewey vision_capture_deleted path=%s", image_path)
    except OSError as exc:
        logger.warning("panel=dewey vision_capture_delete_failed path=%s error=%s", image_path, exc)


async def _vision_pipeline(
    game_title: str,
    platform: str,
    prompt_builder: PromptBuilder,
    max_tokens: int,
    temperature: float,
    provenance_label: str,
) -> DeweyVisionResult:
    if not HTTPX_AVAILABLE:
        logger.error("panel=dewey vision_unavailable reason=httpx_missing")
        return _deflection_result()

    api_key = _gemini_api_key()
    if not api_key and not _gemini_proxy_available():
        logger.error("panel=dewey vision_unavailable reason=gemini_proxy_auth_missing")
        return _deflection_result()

    captured_path = capture_game_screen()
    if not captured_path:
        return _deflection_result()

    try:
        # WHY(DEWEY-13): every explicit look request costs one Gemini Vision call;
        # this service is intentionally on-demand and never ambient.
        description = (
            await _call_gemini_vision(
                captured_path,
                game_title,
                platform,
                api_key,
                prompt_builder=prompt_builder,
                max_tokens=max_tokens,
                temperature=temperature,
            )
        ).strip()
        if not description:
            logger.warning(
                "panel=dewey vision_empty_description game_title=%s platform=%s",
                game_title,
                platform,
            )
            return _deflection_result()
        return DeweyVisionResult(
            description=description,
            source="gemini_vision",
            captured_at=_utc_now_iso(),
            provenance=provenance_label,
        )
    except Exception as exc:
        logger.exception(
            "panel=dewey vision_describe_failed game_title=%s platform=%s error=%s",
            game_title,
            platform,
            exc,
        )
        return _deflection_result()
    finally:
        # WHY(DEWEY-13): screenshots are private live-cabinet state and must not persist.
        _delete_ephemeral_capture(captured_path)


async def describe_screen_result(game_title: str = "", platform: str = "") -> DeweyVisionResult:
    """Describe the current screen for a single explicit Dewey look request."""
    return await _vision_pipeline(
        game_title,
        platform,
        _build_historian_prompt,
        DEWEY_VISION_MAX_TOKENS,
        DEWEY_VISION_TEMPERATURE,
        "from a live look just now",
    )


async def describe_screen(game_title: str = "", platform: str = "") -> str:
    result = await describe_screen_result(game_title, platform)
    return result.description


async def identify_reference_image_result(
    reference_image_base64: str,
    game_title: str = "",
    platform: str = "",
) -> DeweyReferenceImageResult:
    """Identify a user-provided artwork/photo reference without touching live capture."""
    if not HTTPX_AVAILABLE:
        logger.error("panel=dewey reference_image_unavailable reason=httpx_missing")
        return _reference_image_deflection_result()

    api_key = _gemini_api_key()
    if not api_key and not _gemini_proxy_available():
        logger.error("panel=dewey reference_image_unavailable reason=gemini_proxy_auth_missing")
        return _reference_image_deflection_result()

    try:
        image_base64, mime_type = _prepare_reference_image_payload(reference_image_base64)
    except ValueError as exc:
        logger.warning("panel=dewey reference_image_invalid error=%s", exc)
        return _reference_image_deflection_result()

    try:
        identification = await _call_gemini_reference_vision(
            image_base64,
            mime_type,
            api_key,
            game_title=game_title,
            platform=platform,
        )
    except Exception as exc:
        logger.exception(
            "panel=dewey reference_image_identification_failed game_title=%s platform=%s error=%s",
            game_title,
            platform,
            exc,
        )
        return _reference_image_deflection_result()

    return DeweyReferenceImageResult(
        description=_reference_image_description(identification),
        source="gemini_reference_vision",
        captured_at=_utc_now_iso(),
        provenance="from a user-provided reference image",
        image_base64=image_base64,
        identification=identification,
    )


async def verify_artwork_candidates(reference_image_base64: str, candidate_paths: list[Any]) -> Dict[str, Any]:
    """Verify a user reference photo against concrete local artwork candidates."""
    if not HTTPX_AVAILABLE:
        logger.error("panel=dewey artwork_verification_unavailable reason=httpx_missing")
        return _artwork_verification_no_match("Vision verification is unavailable because httpx is missing.")

    api_key = _gemini_api_key()
    if not api_key and not _gemini_proxy_available():
        logger.error("panel=dewey artwork_verification_unavailable reason=gemini_proxy_auth_missing")
        return _artwork_verification_no_match("Vision verification is unavailable because scoped Gemini proxy authentication is missing.")

    try:
        reference_image, reference_mime_type = _prepare_reference_image_payload(reference_image_base64)
    except ValueError as exc:
        logger.warning("panel=dewey artwork_verification_invalid_reference error=%s", exc)
        return _artwork_verification_no_match("The reference image was not valid base64 image data.")

    candidates = _load_artwork_candidate_parts(candidate_paths)
    if not candidates:
        logger.warning(
            "panel=dewey artwork_verification_no_candidates requested_count=%s",
            len(candidate_paths or []),
        )
        return _artwork_verification_no_match("No local candidate images could be loaded for verification.")

    try:
        result = await _call_gemini_artwork_verification(
            reference_image,
            reference_mime_type,
            candidates,
            api_key,
        )
    except Exception as exc:
        logger.exception(
            "panel=dewey artwork_verification_failed candidate_count=%s error=%s",
            len(candidates),
            exc,
        )
        return _artwork_verification_no_match("Gemini could not verify a local artwork candidate.")

    if not result.get("verified_path"):
        logger.warning(
            "panel=dewey artwork_verification_no_match candidate_count=%s reasoning=%s",
            len(candidates),
            result.get("reasoning"),
        )
    return result


async def verify_artwork_request_candidates(
    *,
    user_request: str,
    game_title: str,
    platform: str,
    media_type: str,
    candidate_paths: list[Any],
) -> Dict[str, Any]:
    """Verify a text artwork/media request against concrete local artwork candidates."""
    if not HTTPX_AVAILABLE:
        logger.error("panel=dewey text_artwork_verification_unavailable reason=httpx_missing")
        return _artwork_verification_no_match("Vision verification is unavailable because httpx is missing.")

    api_key = _gemini_api_key()
    if not api_key and not _gemini_proxy_available():
        logger.error("panel=dewey text_artwork_verification_unavailable reason=gemini_proxy_auth_missing")
        return _artwork_verification_no_match("Vision verification is unavailable because scoped Gemini proxy authentication is missing.")

    candidates = _load_artwork_candidate_parts(candidate_paths)
    if not candidates:
        logger.warning(
            "panel=dewey text_artwork_verification_no_candidates title=%s platform=%s media_type=%s requested_count=%s",
            game_title,
            platform,
            media_type,
            len(candidate_paths or []),
        )
        return _artwork_verification_no_match("No local candidate images could be loaded for text-request verification.")

    try:
        result = await _call_gemini_text_artwork_verification(
            user_request=user_request,
            game_title=game_title,
            platform=platform,
            media_type=media_type,
            candidates=candidates,
            api_key=api_key,
        )
    except Exception as exc:
        logger.exception(
            "panel=dewey text_artwork_verification_failed title=%s platform=%s media_type=%s candidate_count=%s error=%s",
            game_title,
            platform,
            media_type,
            len(candidates),
            exc,
        )
        return _artwork_verification_no_match("Gemini could not verify a local artwork candidate for that request.")

    if not result.get("verified_path"):
        logger.warning(
            "panel=dewey text_artwork_verification_no_match title=%s platform=%s media_type=%s candidate_count=%s reasoning=%s",
            game_title,
            platform,
            media_type,
            len(candidates),
            result.get("reasoning"),
        )
    return result


async def coach_describe_screen_result(game_title: str = "", platform: str = "") -> DeweyVisionResult:
    """Advise from the current screen for a single explicit coaching request."""
    # WHY(COACH-1): coaching reuses the same privacy/cost-gated screenshot pipeline
    # but asks Gemini for advice instead of a neutral historical description.
    return await _vision_pipeline(
        game_title,
        platform,
        _build_coaching_prompt,
        DEWEY_COACHING_MAX_TOKENS,
        DEWEY_COACHING_TEMPERATURE,
        "from a coaching look at your screen just now",
    )


async def coach_describe_screen(game_title: str = "", platform: str = "") -> str:
    result = await coach_describe_screen_result(game_title, platform)
    return result.description
