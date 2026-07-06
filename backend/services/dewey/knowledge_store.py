"""Local Dewey game-knowledge store.

This module loads the generated Dewey knowledge catalog from ignored local
state and exposes a small read-only API for prompt grounding. It deliberately
reuses the repo's BM25 implementation instead of adding ChromaDB or remote
embedding dependencies in the first Option C pass.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
import json
from pathlib import Path
import re
from typing import Any, Dict, Iterable, List, Optional

import structlog

from backend.services.launchbox_search import BM25Index

logger = structlog.get_logger(__name__)

CATALOG_FILENAME = "dewey_knowledge_index.json"
EXPECTED_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class GameDocument:
    """Prompt-ready metadata for one game/platform record."""

    document_id: str
    title: str
    platform: str
    developer: str = ""
    publisher: str = ""
    genre: str = ""
    release_year: str = ""
    series: str = ""
    max_players: str = ""
    play_mode: str = ""
    community_rating: str = ""
    community_votes: str = ""
    wikipedia_url: str = ""
    notes: str = ""
    has_artwork: bool = False
    flags: Dict[str, bool] = field(default_factory=dict)
    image_count: int = 0
    video_count: int = 0
    relevance_score: float = 0.0


@dataclass(frozen=True)
class CollectionStats:
    """Small collection summary for Dewey prompt grounding."""

    total_games: int
    games_with_artwork: int
    total_images: int
    total_videos: int
    total_platforms: int
    platforms: List[Dict[str, Any]]
    genres: List[Dict[str, Any]]
    top_platforms: List[Dict[str, Any]]
    top_genres: List[Dict[str, Any]]


class DeweyKnowledgeStore:
    """Read-only wrapper around Dewey's generated local knowledge catalog."""

    def __init__(self, store_path: Path) -> None:
        """Create the store and load the catalog if it is present.

        Args:
            store_path: Either a directory containing ``dewey_knowledge_index.json``
                or the JSON file itself.

        WHY(DEWEY-KB-STORE-1): callers should be able to pass the configured
        state directory without knowing the exact filename, while tests can pass
        a temporary JSON path directly.
        """
        self.store_path = Path(store_path)
        self.catalog_path = self._resolve_catalog_path(self.store_path)
        self._index = BM25Index()
        # WHY(DEWEY-KB-STORE-4): BM25Index defaults to LoRa's LaunchBox cache
        # path; Dewey knowledge indexing must not overwrite another panel's cache.
        self._index.SEARCH_CACHE_FILE = self.catalog_path.with_name("dewey_knowledge_search_cache.json")
        self._index.PARSER_CACHE_FILE = self.catalog_path
        self._documents_by_id: Dict[str, GameDocument] = {}
        self._documents_by_title: Dict[str, List[GameDocument]] = {}
        self._stats = CollectionStats(0, 0, 0, 0, 0, [], [], [], [])
        self._ready = False
        self._load_catalog()

    def is_ready(self) -> bool:
        """Return whether a valid catalog was loaded and indexed."""
        return self._ready

    def game_count(self) -> int:
        """Return the number of indexed game/platform records."""
        return len(self._documents_by_id) if self._ready else 0

    def search(self, query: str, top_k: int = 5) -> List[GameDocument]:
        """Return ranked local game records for a user query.

        WHY(DEWEY-KB-STORE-2): search returning an empty list on missing catalog
        lets chat degrade to normal Dewey behavior without claiming the local
        library was checked.
        """
        if not self._ready:
            return []
        cleaned_query = str(query or "").strip()
        if not cleaned_query:
            return []
        candidate_count = max(int(top_k) * 4, 12)
        results = self._index.search(cleaned_query, top_k=candidate_count)
        ranked: List[tuple[GameDocument, float]] = []
        for document_id, score in results:
            document = self._documents_by_id.get(document_id)
            if not document:
                continue
            boosted_score = float(score) + _metadata_match_boost(document, cleaned_query)
            ranked.append((document, boosted_score))
        ranked.sort(key=lambda item: item[1], reverse=True)
        return [
            replace(document, relevance_score=boosted_score)
            for document, boosted_score in ranked[: max(1, int(top_k))]
        ]

    def search_by_title(self, title: str, platform: str = "") -> Optional[GameDocument]:
        """Find the best local record for an exact title and optional platform."""
        if not self._ready:
            return None
        normalized_title = _normalize_lookup(title)
        if not normalized_title:
            return None
        candidates = list(self._documents_by_title.get(normalized_title, []))
        if not candidates:
            title_hits = self.search(title, top_k=10)
            candidates = [
                hit for hit in title_hits
                if _normalize_lookup(hit.title) == normalized_title
            ]
        if not candidates:
            return None

        normalized_platform = _normalize_lookup(platform)
        if normalized_platform:
            platform_matches = [
                item for item in candidates
                if normalized_platform in _normalize_lookup(item.platform)
                or _normalize_lookup(item.platform) in normalized_platform
            ]
            if platform_matches:
                candidates = platform_matches

        return sorted(candidates, key=_document_priority)[0]

    def get_collection_stats(self) -> CollectionStats:
        """Return aggregate collection facts from the generated catalog."""
        return self._stats

    def _load_catalog(self) -> None:
        """Load, validate, and index the local knowledge catalog."""
        if not self.catalog_path.exists():
            logger.warning(
                "dewey_knowledge_catalog_missing",
                catalog_path=str(self.catalog_path),
                action="chat_continues_without_library_grounding",
            )
            return

        try:
            payload = json.loads(self.catalog_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            logger.warning(
                "dewey_knowledge_catalog_invalid_json",
                catalog_path=str(self.catalog_path),
                error=str(exc),
            )
            return
        except OSError as exc:
            logger.warning(
                "dewey_knowledge_catalog_read_failed",
                catalog_path=str(self.catalog_path),
                error=str(exc),
            )
            return

        try:
            documents = self._parse_payload(payload)
        except ValueError as exc:
            logger.warning(
                "dewey_knowledge_catalog_schema_invalid",
                catalog_path=str(self.catalog_path),
                error=str(exc),
            )
            return

        if not documents:
            logger.warning(
                "dewey_knowledge_catalog_empty",
                catalog_path=str(self.catalog_path),
            )
            return

        self._documents_by_id = {document.document_id: document for document in documents}
        self._documents_by_title = _group_documents_by_title(documents)
        self._index.build({
            document.document_id: _build_search_text(document)
            for document in documents
        })
        self._stats = _build_stats(payload)
        self._ready = True
        logger.info(
            "dewey_knowledge_catalog_loaded",
            catalog_path=str(self.catalog_path),
            game_count=len(documents),
            total_platforms=self._stats.total_platforms,
        )

    def _parse_payload(self, payload: Dict[str, Any]) -> List[GameDocument]:
        """Validate catalog shape and return normalized documents."""
        if not isinstance(payload, dict):
            raise ValueError("catalog root must be an object")
        if payload.get("schemaVersion") != EXPECTED_SCHEMA_VERSION:
            raise ValueError(
                f"schemaVersion must be {EXPECTED_SCHEMA_VERSION}, got {payload.get('schemaVersion')!r}"
            )
        games = payload.get("games")
        if not isinstance(games, list):
            raise ValueError("games must be a list")
        summary = payload.get("summary")
        if not isinstance(summary, dict):
            raise ValueError("summary must be an object")
        expected_count = _safe_int(summary.get("totalGames"))
        if expected_count != len(games):
            raise ValueError(f"summary totalGames {expected_count} does not match games length {len(games)}")

        documents: List[GameDocument] = []
        seen_ids: set[str] = set()
        for index, raw_game in enumerate(games):
            if not isinstance(raw_game, dict):
                continue
            document = _document_from_raw(raw_game, index)
            if not document.title:
                continue
            document_id = document.document_id
            if document_id in seen_ids:
                # WHY(DEWEY-KB-STORE-3): artwork-only titles can collide; keep
                # all rows addressable instead of silently dropping variants.
                document = replace(document, document_id=f"{document_id}::{index}")
            seen_ids.add(document.document_id)
            documents.append(document)
        return documents

    @staticmethod
    def _resolve_catalog_path(store_path: Path) -> Path:
        if store_path.suffix.lower() == ".json":
            return store_path
        return store_path / CATALOG_FILENAME


def default_knowledge_store_path(project_root: Optional[Path] = None) -> Path:
    """Return the default catalog directory for this repo.

    WHY(DEWEY-KB-STORE-5): ``build-dewey-knowledge.cjs`` writes the catalog to
    ``backend/data/``.  The ``.aa/state/`` path was aspirational; pointing here
    ensures Dewey finds the catalog without env-var overrides on first boot.
    """
    root = Path(project_root) if project_root else Path(__file__).resolve().parents[3]
    return root / "backend" / "data"


def _document_from_raw(raw_game: Dict[str, Any], index: int) -> GameDocument:
    title = _clean_text(raw_game.get("title"))
    platform = _clean_text(raw_game.get("platform"))
    document_id = _clean_text(raw_game.get("launchboxId")) or _clean_text(raw_game.get("databaseId"))
    if not document_id:
        document_id = f"{_normalize_lookup(platform) or 'unknown'}::{_normalize_lookup(title) or index}"

    flags = raw_game.get("flags") if isinstance(raw_game.get("flags"), dict) else {}
    return GameDocument(
        document_id=document_id,
        title=title,
        platform=platform,
        developer=_clean_text(raw_game.get("developer")),
        publisher=_clean_text(raw_game.get("publisher")),
        genre=_clean_text(raw_game.get("genre")),
        release_year=_clean_text(raw_game.get("releaseYear")),
        series=_clean_text(raw_game.get("series")),
        max_players=_clean_text(raw_game.get("maxPlayers")),
        play_mode=_clean_text(raw_game.get("playMode")),
        community_rating=_clean_text(raw_game.get("communityRating")),
        community_votes=_clean_text(raw_game.get("communityVotes")),
        wikipedia_url=_clean_text(raw_game.get("wikipediaUrl")),
        notes=_clean_text(raw_game.get("notes")),
        has_artwork=bool(raw_game.get("hasArtwork")),
        flags={str(key): bool(value) for key, value in flags.items()},
        image_count=_safe_int(raw_game.get("imageCount")),
        video_count=_safe_int(raw_game.get("videoCount")),
    )


def _build_search_text(document: GameDocument) -> str:
    """Build the BM25 document text for one Dewey knowledge row."""
    # WHY(DEWEY-INDEX-01): index developer/publisher/year tokens so duplicate titles can disambiguate.
    parts = [
        document.title,
        document.developer,
        document.publisher,
        document.genre,
        document.series,
        document.release_year,
        document.platform,
        document.max_players,
        document.play_mode,
        document.community_rating,
        document.notes,
    ]
    media_labels = _media_flag_labels(document)
    if media_labels:
        parts.append(" ".join(media_labels))
    return " ".join(part for part in parts if part)


def describe_game_media_flags(document: GameDocument) -> str:
    """Return prompt-ready media availability labels for one catalog row."""
    labels = []
    for key, label in (
        ("HasCabinet", "cabinet photos"),
        ("HasMarquee", "marquee"),
        ("HasControlPanel", "control panel"),
        ("HasScreenshots", "screenshots"),
        ("HasFlyers", "flyers"),
        ("HasBoxArt", "box art"),
    ):
        if document.flags.get(key):
            labels.append(label)
    if document.video_count:
        labels.append("video snap")
    return ", ".join(labels)


def _metadata_match_boost(document: GameDocument, query: str) -> float:
    """Boost BM25 hits when developer/publisher/year terms appear in the query."""
    normalized_query = _normalize_lookup(query)
    if not normalized_query:
        return 0.0

    query_tokens = set(normalized_query.split())
    boost = 0.0
    for field_name, field_value in (
        ("developer", document.developer),
        ("publisher", document.publisher),
        ("year", document.release_year),
        ("series", document.series),
        ("genre", document.genre),
    ):
        normalized_field = _normalize_lookup(field_value)
        if not normalized_field:
            continue
        if normalized_field in normalized_query or normalized_query in normalized_field:
            boost += 3.0 if field_name in {"developer", "publisher"} else 2.0
            continue
        overlap = query_tokens.intersection(normalized_field.split())
        if overlap:
            weight = 1.5 if field_name in {"developer", "publisher"} else 1.0
            boost += weight * len(overlap)
    return boost


def _media_flag_labels(document: GameDocument) -> List[str]:
    labels = []
    for key, label in (
        ("HasCabinet", "cabinet"),
        ("HasMarquee", "marquee"),
        ("HasControlPanel", "control panel"),
        ("HasScreenshots", "screenshots"),
        ("HasFlyers", "flyers"),
        ("HasBoxArt", "box art"),
    ):
        if document.flags.get(key):
            labels.append(label)
    if document.video_count:
        labels.append("video snaps")
    return labels


def _build_stats(payload: Dict[str, Any]) -> CollectionStats:
    summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
    platforms = payload.get("platforms") if isinstance(payload.get("platforms"), list) else []
    genres = payload.get("genres") if isinstance(payload.get("genres"), list) else []
    return CollectionStats(
        total_games=_safe_int(summary.get("totalGames")),
        games_with_artwork=_safe_int(summary.get("gamesWithArtwork")),
        total_images=_safe_int(summary.get("totalImages")),
        total_videos=_safe_int(summary.get("totalVideos")),
        total_platforms=_safe_int(summary.get("totalPlatforms")),
        platforms=[item for item in platforms if isinstance(item, dict)],
        genres=[item for item in genres if isinstance(item, dict)],
        top_platforms=[item for item in platforms[:8] if isinstance(item, dict)],
        top_genres=[item for item in genres[:8] if isinstance(item, dict)],
    )


def _group_documents_by_title(documents: Iterable[GameDocument]) -> Dict[str, List[GameDocument]]:
    grouped: Dict[str, List[GameDocument]] = {}
    for document in documents:
        grouped.setdefault(_normalize_lookup(document.title), []).append(document)
    return grouped


def _document_priority(document: GameDocument) -> tuple[int, str]:
    platform = _normalize_lookup(document.platform)
    if platform == "arcade":
        return (0, document.title)
    if platform == "arcade mame":
        return (1, document.title)
    if "arcade" in platform or "mame" in platform:
        return (2, document.title)
    return (3, document.title)


def _normalize_lookup(value: Any) -> str:
    cleaned = _clean_text(value).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", cleaned)).strip()


def _clean_text(value: Any) -> str:
    return str(value or "").replace("\r", " ").replace("\n", " ").strip()


def _safe_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0
