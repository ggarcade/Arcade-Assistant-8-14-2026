"""Dewey prompt-context retrieval over the local game knowledge catalog."""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional

import structlog

from backend.services.dewey.knowledge_store import (
    CollectionStats,
    DeweyKnowledgeStore,
    GameDocument,
    describe_game_media_flags,
)
from backend.services.dewey.wikipedia_service import (
    WikipediaFallbackService,
    WikipediaSummary,
    default_wikipedia_cache_path,
)

logger = structlog.get_logger(__name__)

DEFAULT_TOP_K = 3
SERIES_TOP_K = 6
MAX_NOTES_CHARS = 620


class DeweyKnowledgeRetriever:
    """Formats local game-library evidence for Dewey's system prompt."""

    def __init__(
        self,
        store: DeweyKnowledgeStore,
        wikipedia_service: Optional[WikipediaFallbackService] = None,
    ) -> None:
        """Create a retriever over an already-loaded store.

        WHY(DEWEY-KB-RET-1): loading the large JSON catalog belongs to the
        store/cache layer; prompt formatting should stay small and testable.
        """
        self.store = store
        self.wikipedia_service = wikipedia_service or WikipediaFallbackService(default_wikipedia_cache_path())

    def retrieve_context(
        self,
        user_message: str,
        active_subject: Optional[Any] = None,
        conversation_history: Optional[list] = None,
        top_k: int = DEFAULT_TOP_K,
        media_evidence: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Return prompt-ready local library context for a Dewey turn.

        Returns an empty string when the local catalog is not ready or no useful
        match is found. Missing local knowledge must not block chat.
        """
        if not self.store.is_ready():
            logger.warning(
                "dewey_knowledge_retriever_not_ready",
                action="chat_continues_without_library_grounding",
            )
            return ""

        message = str(user_message or "").strip()
        if not message:
            return ""

        parts: List[str] = []
        if _is_collection_query(message):
            collection_context = _format_collection_context(self.store.get_collection_stats(), message)
            if collection_context:
                parts.append(collection_context)

        media_evidence = media_evidence or {}
        documents = self._find_documents(message, active_subject, top_k=top_k, media_evidence=media_evidence)
        if documents:
            parts.append(_format_game_context(documents))
        elif _has_local_media_evidence(media_evidence):
            parts.append(_format_media_evidence_catalog_mismatch(media_evidence))
        else:
            external_context = self._external_fallback_context(message, active_subject)
            if external_context:
                parts.append(external_context)

        return "".join(parts)

    def _find_documents(
        self,
        user_message: str,
        active_subject: Optional[Any],
        top_k: int,
        media_evidence: Optional[Dict[str, Any]] = None,
    ) -> List[GameDocument]:
        """Find and dedupe relevant game records for this turn."""
        platform = _detect_platform(user_message)
        requested_top_k = SERIES_TOP_K if _looks_like_series_query(user_message) else top_k
        found: List[GameDocument] = []
        media_evidence = media_evidence or {}

        pinned_document = _find_media_evidence_document(self.store, media_evidence)
        if pinned_document:
            found.append(pinned_document)
        elif _has_local_media_evidence(media_evidence):
            # WHY(DEWEY-DISPLAYED-MEDIA-01): local displayed media is stronger than a fuzzy BM25 miss.
            return []

        active_title = _active_subject_value(active_subject, "title")
        active_platform = _active_subject_value(active_subject, "platform") or platform
        if active_title and _can_use_active_subject(user_message):
            active_document = self.store.search_by_title(active_title, platform=active_platform)
            if active_document:
                found.append(active_document)

        found.extend(self.store.search(user_message, top_k=max(1, int(requested_top_k))))
        if platform:
            platform_filtered = [
                document for document in found
                if _normalize_text(platform) in _normalize_text(document.platform)
                or _normalize_text(document.platform) in _normalize_text(platform)
            ]
            if platform_filtered:
                found = platform_filtered

        deduped = _dedupe_documents(found)
        if pinned_document:
            pinned_key = _document_dedupe_key(pinned_document)
            rest = [
                document for document in deduped
                if _document_dedupe_key(document) != pinned_key
            ]
            rest.sort(key=lambda document: document.relevance_score, reverse=True)
            return [pinned_document, *rest[: max(0, int(requested_top_k) - 1)]]

        deduped.sort(key=lambda document: document.relevance_score, reverse=True)
        return deduped[:max(1, int(requested_top_k))]

    def _external_fallback_context(self, user_message: str, active_subject: Optional[Any]) -> str:
        """Return Wikipedia context only after the local catalog misses."""
        candidate = _external_title_candidate(user_message, active_subject)
        if not candidate:
            return ""

        summary = self.wikipedia_service.lookup(candidate)
        if not summary:
            return ""
        return _format_external_context(summary)


def _format_collection_context(stats: CollectionStats, message: str) -> str:
    if stats.total_games <= 0:
        return ""

    lines = [
        "\n\n=== DEWEY COLLECTION AWARENESS ===",
        f"Local catalog total games: {stats.total_games}",
        f"Platforms: {stats.total_platforms}",
        f"Images indexed: {stats.total_images}",
        f"Videos indexed: {stats.total_videos}",
    ]
    platform_matches = _matching_named_counts(stats.platforms, message)
    genre_matches = _matching_named_counts(stats.genres, message)
    if platform_matches:
        lines.append("Relevant platform counts: " + "; ".join(platform_matches[:6]))
    else:
        lines.append("Top platform counts: " + "; ".join(_format_named_counts(stats.top_platforms[:5])))
    if genre_matches:
        lines.append("Relevant genre counts: " + "; ".join(genre_matches[:6]))
    lines.append("Use these local numbers for collection-size and platform-availability questions.")
    lines.append("=== END DEWEY COLLECTION AWARENESS ===\n")
    return "\n".join(lines)


def _format_game_context(documents: Iterable[GameDocument]) -> str:
    lines = [
        "\n\n=== DEWEY LIBRARY KNOWLEDGE ===",
        "These records come from the cabinet's local Dewey knowledge catalog.",
        "Use them as primary truth for game/library facts. They do not decide attached media; GROUNDED MEDIA CONTEXT controls gallery_images and gallery_media.",
    ]
    for index, document in enumerate(documents, start=1):
        metadata = _metadata_line(document)
        media = _media_line(document)
        lines.append(f"GAME {index}: {document.title}")
        lines.append(f"  Platform: {document.platform or 'Unknown'}")
        if metadata:
            lines.append(f"  {metadata}")
        if document.series:
            lines.append(f"  Series: {document.series}")
        if document.max_players or document.play_mode:
            lines.append(
                "  Play: "
                + " | ".join(value for value in (document.max_players, document.play_mode) if value)
            )
        if document.community_rating:
            votes = f" ({document.community_votes} votes)" if document.community_votes else ""
            lines.append(f"  Community rating: {document.community_rating}/5{votes}")
        if document.wikipedia_url:
            lines.append(f"  Wikipedia: {document.wikipedia_url}")
        media_available = describe_game_media_flags(document)
        if media_available:
            # WHY(DEWEY-INDEX-01): tell Dewey which local assets exist before promising a gallery.
            lines.append(f"  Media available: {media_available}")
        if media:
            lines.append(f"  Local media inventory: {media}")
        if document.notes:
            lines.append(f"  Description: {_truncate(document.notes, MAX_NOTES_CHARS)}")
    lines.append("=== END DEWEY LIBRARY KNOWLEDGE ===\n")
    return "\n".join(lines)


def _format_external_context(summary: WikipediaSummary) -> str:
    lines = [
        "\n\n=== DEWEY EXTERNAL KNOWLEDGE ===",
        f'Local catalog status: no matching Dewey library record was found for "{summary.query}".',
        "Use this only after saying the game is not confirmed in the cabinet library.",
        "Source type: Wikipedia summary, not local cabinet metadata.",
        f"Title: {summary.title}",
        f"URL: {summary.page_url}",
        f"Summary: {_truncate(summary.summary, MAX_NOTES_CHARS)}",
    ]
    if summary.thumbnail_url:
        lines.append(f"Thumbnail: {summary.thumbnail_url}")
    lines.append("=== END DEWEY EXTERNAL KNOWLEDGE ===\n")
    return "\n".join(lines)


def _format_media_evidence_catalog_mismatch(media_evidence: Dict[str, Any]) -> str:
    title = _media_evidence_value(media_evidence, "title") or "the displayed game"
    platform = _media_evidence_value(media_evidence, "platform")
    year = _media_evidence_value(media_evidence, "year")
    lines = [
        "\n\n=== DEWEY LIBRARY KNOWLEDGE ===",
        "LaunchBox media resolver found local archive media, but Dewey knowledge metadata did not match cleanly.",
        f"Resolved title from displayed media: {title}",
    ]
    if platform:
        lines.append(f"Resolved platform from displayed media: {platform}")
    if year:
        lines.append(f"Resolved year from displayed media: {year}")
    lines.append(
        "Use DISPLAYED MEDIA TRUTH as the primary local evidence for this turn. "
        "Do not use Wikipedia or say the local library lacks this game."
    )
    lines.append("=== END DEWEY LIBRARY KNOWLEDGE ===\n")
    return "\n".join(lines)


def _metadata_line(document: GameDocument) -> str:
    return " | ".join(
        value for value in (
            f"Developer: {document.developer}" if document.developer else "",
            f"Publisher: {document.publisher}" if document.publisher else "",
            f"Year: {document.release_year}" if document.release_year else "",
            f"Genre: {document.genre}" if document.genre else "",
        )
        if value
    )


def _media_line(document: GameDocument) -> str:
    parts = []
    for key, label in (
        ("HasCabinet", "cabinet"),
        ("HasMarquee", "marquee"),
        ("HasControlPanel", "control panel"),
        ("HasScreenshots", "screenshots"),
        ("HasFlyers", "flyers"),
        ("HasBoxArt", "box art"),
    ):
        if document.flags.get(key):
            parts.append(label)
    if document.video_count:
        parts.append(f"{document.video_count} video snap(s)")
    if document.image_count:
        parts.append(f"{document.image_count} image(s)")
    return ", ".join(parts)


def _matching_named_counts(items: List[Dict[str, Any]], message: str) -> List[str]:
    normalized_message = _normalize_text(message)
    matches = []
    for item in items:
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        normalized_name = _normalize_text(name)
        if normalized_name and (
            normalized_name in normalized_message
            or any(token and token in normalized_message for token in normalized_name.split())
        ):
            matches.append(_format_named_count(item))
    return matches


def _format_named_counts(items: List[Dict[str, Any]]) -> List[str]:
    return [_format_named_count(item) for item in items if item.get("name")]


def _format_named_count(item: Dict[str, Any]) -> str:
    return f"{item.get('name')}: {item.get('gameCount', 0)}"


def _document_dedupe_key(document: GameDocument) -> tuple[str, str]:
    return (_normalize_text(document.title), _normalize_text(document.platform))


def _media_evidence_value(media_evidence: Dict[str, Any], key: str) -> str:
    return str((media_evidence or {}).get(key) or "").strip()


def _has_local_media_evidence(media_evidence: Dict[str, Any]) -> bool:
    return bool(_media_evidence_value(media_evidence, "title") and media_evidence.get("local_media_found"))


def _platform_matches_media_evidence(document: GameDocument, platform_hint: str) -> bool:
    if not platform_hint:
        return True
    document_platform = _normalize_text(document.platform)
    normalized_hint = _normalize_text(platform_hint)
    if not document_platform or not normalized_hint:
        return True
    if document_platform == normalized_hint:
        return True
    if document_platform in normalized_hint or normalized_hint in document_platform:
        return True
    return document_platform.startswith("arcade") and normalized_hint.startswith("arcade")


def _title_matches_media_evidence(document: GameDocument, title_hint: str) -> bool:
    return bool(title_hint and _normalize_text(document.title) == _normalize_text(title_hint))


def _score_media_evidence_document(document: GameDocument, media_evidence: Dict[str, Any]) -> tuple[int, float]:
    score = 0
    title = _media_evidence_value(media_evidence, "title")
    platform = _media_evidence_value(media_evidence, "platform")
    year = _media_evidence_value(media_evidence, "year")
    developer = _media_evidence_value(media_evidence, "developer")
    publisher = _media_evidence_value(media_evidence, "publisher")

    if _title_matches_media_evidence(document, title):
        score += 50
    if year and str(document.release_year or "").strip() == year:
        score += 20
    if _platform_matches_media_evidence(document, platform):
        score += 10

    studio_blob = _normalize_text(" ".join([document.developer or "", document.publisher or ""]))
    for studio in (developer, publisher):
        normalized_studio = _normalize_text(studio)
        if normalized_studio and normalized_studio in studio_blob:
            score += 5

    return score, float(document.relevance_score)


def _find_media_evidence_document(
    store: DeweyKnowledgeStore,
    media_evidence: Dict[str, Any],
) -> Optional[GameDocument]:
    """Return the exact local catalog row for media already selected for display."""
    title = _media_evidence_value(media_evidence, "title")
    if not title:
        return None

    platform = _media_evidence_value(media_evidence, "platform")
    platform_candidates = [platform]
    if _normalize_text(platform).startswith("arcade"):
        platform_candidates.append("Arcade")
    platform_candidates.append("")

    candidates: List[GameDocument] = []
    seen_ids: set[str] = set()
    for platform_candidate in platform_candidates:
        document = store.search_by_title(title, platform=platform_candidate or None)
        if not document or document.document_id in seen_ids:
            continue
        if not _title_matches_media_evidence(document, title):
            continue
        seen_ids.add(document.document_id)
        candidates.append(document)

    if not candidates:
        query = " ".join(
            value
            for value in (
                title,
                _media_evidence_value(media_evidence, "year"),
                _media_evidence_value(media_evidence, "developer"),
                _media_evidence_value(media_evidence, "publisher"),
                platform,
            )
            if value
        )
        for document in store.search(query, top_k=12):
            if document.document_id in seen_ids:
                continue
            if not _title_matches_media_evidence(document, title):
                continue
            seen_ids.add(document.document_id)
            candidates.append(document)

    if not candidates:
        return None
    return max(candidates, key=lambda document: _score_media_evidence_document(document, media_evidence))


def _dedupe_documents(documents: Iterable[GameDocument]) -> List[GameDocument]:
    best_by_key: Dict[tuple[str, str], GameDocument] = {}
    for document in documents:
        key = _document_dedupe_key(document)
        existing = best_by_key.get(key)
        if not existing or document.relevance_score > existing.relevance_score:
            best_by_key[key] = document
    return list(best_by_key.values())


def _active_subject_value(active_subject: Optional[Any], key: str) -> str:
    if not active_subject:
        return ""
    if isinstance(active_subject, dict):
        return str(active_subject.get(key) or "").strip()
    return str(getattr(active_subject, key, "") or "").strip()


def _can_use_active_subject(message: str) -> bool:
    normalized = _normalize_text(message)
    return bool(
        re.search(r"\b(it|that|this|its|the game|gameplay|cabinet|marquee|control panel|more|version)\b", normalized)
    )


def _detect_platform(message: str) -> str:
    normalized = _normalize_text(message)
    platform_aliases = {
        "genesis": "Sega Genesis",
        "sega genesis": "Sega Genesis",
        "dreamcast": "Sega Dreamcast",
        "sega dreamcast": "Sega Dreamcast",
        "arcade": "Arcade",
        "mame": "Arcade MAME",
        "nes": "Nintendo Entertainment System",
        "nintendo entertainment system": "Nintendo Entertainment System",
        "snes": "Super Nintendo Entertainment System",
        "super nintendo": "Super Nintendo Entertainment System",
        "playstation": "Sony Playstation",
        "ps1": "Sony Playstation",
        "ps2": "Sony Playstation 2",
        "playstation 2": "Sony Playstation 2",
        "game boy": "Nintendo Game Boy",
        "gameboy": "Nintendo Game Boy",
    }
    for alias, platform in platform_aliases.items():
        if alias in normalized:
            return platform
    return ""


def _is_collection_query(message: str) -> bool:
    normalized = _normalize_text(message)
    if _detect_platform(message) and re.search(r"\b(games|titles)\b", normalized):
        # WHY(DEWEY-LIST-INTENT-01): "Show me Sega Genesis games" is a
        # platform/library browse request, not failed artwork for "Sega Genesis".
        return True
    return bool(
        re.search(r"\b(how many|collection|library|do you have|in the cabinet|platforms?|genres?)\b", normalized)
    )


def _looks_like_series_query(message: str) -> bool:
    normalized = _normalize_text(message)
    return bool(re.search(r"\b(series|other|which|what).{0,40}\b(games|versions|entries|titles)\b", normalized))


def _external_title_candidate(message: str, active_subject: Optional[Any]) -> str:
    active_title = _active_subject_value(active_subject, "title")
    if active_title and _can_use_active_subject(message):
        return active_title

    cleaned = str(message or "").strip()
    cleaned = re.sub(r"[\s\?!.]+$", "", cleaned)
    for pattern in (
        r"(?i)^(?:please\s+)?tell me about\s+(?P<title>.+)$",
        r"(?i)^(?:what is|what's|who made|who developed|who published)\s+(?P<title>.+)$",
        r"(?i)^(?:give me|show me)\s+(?:the\s+)?(?:history|lore|story)\s+(?:of|for|about)\s+(?P<title>.+)$",
        r"(?i)^(?:history|lore|story)\s+(?:of|for|about)\s+(?P<title>.+)$",
        r"(?i)^(?:do you have|have you got|is there)\s+(?P<title>.+?)(?:\s+in\s+(?:the\s+)?(?:cabinet|collection|library))?$",
    ):
        match = re.search(pattern, cleaned)
        if match:
            return _clean_external_title(match.group("title"))
    return ""


def _clean_external_title(value: str) -> str:
    cleaned = re.sub(r"(?i)^(?:the|a|an)\s+", "", str(value or "").strip())
    version_match = re.match(
        r"(?i)^(?:(?:sega\s+)?genesis|arcade|mame|nes|snes|playstation|ps1|ps2)\s+version\s+of\s+(.+)$",
        cleaned,
    )
    if version_match:
        cleaned = version_match.group(1)
    return cleaned.strip()


def _normalize_text(value: Any) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", str(value or "").lower())).strip()


def _truncate(value: str, max_chars: int) -> str:
    text = str(value or "").strip()
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3].rstrip() + "..."
