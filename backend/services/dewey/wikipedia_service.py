"""Cached Wikipedia fallback for Dewey game knowledge misses."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from hashlib import sha1
import json
from pathlib import Path
import re
from typing import Any, Optional

import requests
import structlog

logger = structlog.get_logger(__name__)

WIKIPEDIA_API_URL = "https://en.wikipedia.org/w/api.php"
DEFAULT_CACHE_TTL_DAYS = 30
DEFAULT_TIMEOUT_SECONDS = 5


@dataclass(frozen=True)
class WikipediaSummary:
    """Compact external summary used only after local catalog misses."""

    query: str
    title: str
    page_url: str
    summary: str
    thumbnail_url: str = ""
    from_cache: bool = False


class WikipediaFallbackService:
    """Look up and cache short Wikipedia summaries for non-library games."""

    def __init__(
        self,
        cache_dir: Path,
        *,
        session: Optional[Any] = None,
        cache_ttl_days: int = DEFAULT_CACHE_TTL_DAYS,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.session = session or requests.Session()
        self.cache_ttl = timedelta(days=max(1, int(cache_ttl_days)))
        self.timeout_seconds = max(1, int(timeout_seconds))

    def lookup(self, title: str) -> Optional[WikipediaSummary]:
        """Return a cached or freshly fetched summary for ``title``.

        The caller is responsible for checking the local Dewey catalog first.
        Any network, cache, or parse failure is logged and returned as ``None``.
        """
        query = _normalize_query(title)
        if not query:
            return None

        cached = self._read_cache(query)
        if cached:
            return cached

        try:
            payload = self._fetch_summary(query)
            summary = _summary_from_payload(query, payload)
        except (OSError, ValueError, requests.RequestException) as exc:
            logger.warning(
                "dewey_wikipedia_lookup_failed",
                query=query,
                error=str(exc),
                action="chat_continues_without_external_grounding",
            )
            return None

        if not summary:
            logger.info("dewey_wikipedia_lookup_no_summary", query=query)
            return None

        self._write_cache(query, summary)
        return summary

    def _fetch_summary(self, query: str) -> dict:
        """Fetch a summary from Wikipedia's public MediaWiki API."""
        response = self.session.get(
            WIKIPEDIA_API_URL,
            params={
                "action": "query",
                "format": "json",
                "formatversion": "2",
                "redirects": "1",
                "prop": "extracts|pageimages|info",
                "inprop": "url",
                "exintro": "1",
                "explaintext": "1",
                "piprop": "thumbnail",
                "pithumbsize": "400",
                "titles": query,
            },
            headers={"User-Agent": "ArcadeAssistantDewey/1.0 (local knowledge fallback)"},
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("Wikipedia response root was not an object")
        return payload

    def _read_cache(self, query: str) -> Optional[WikipediaSummary]:
        cache_path = self._cache_path(query)
        if not cache_path.exists():
            return None

        try:
            payload = json.loads(cache_path.read_text(encoding="utf-8"))
            cached_at = _parse_cached_at(payload.get("cachedAt"))
            if cached_at is None or datetime.now(timezone.utc) - cached_at > self.cache_ttl:
                return None
            summary = _summary_from_cache_payload(payload)
            return replace(summary, from_cache=True) if summary else None
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            logger.warning(
                "dewey_wikipedia_cache_read_failed",
                cache_path=str(cache_path),
                error=str(exc),
            )
            return None

    def _write_cache(self, query: str, summary: WikipediaSummary) -> None:
        cache_path = self._cache_path(query)
        payload = {
            "cachedAt": datetime.now(timezone.utc).isoformat(),
            "query": summary.query,
            "title": summary.title,
            "pageUrl": summary.page_url,
            "summary": summary.summary,
            "thumbnailUrl": summary.thumbnail_url,
        }
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as exc:
            logger.warning(
                "dewey_wikipedia_cache_write_failed",
                cache_path=str(cache_path),
                error=str(exc),
            )

    def _cache_path(self, query: str) -> Path:
        """Return a stable cache path for a query.

        WHY(DEWEY-WIKI-1): the short hash prevents title-slug collisions without
        making cache filenames unreadable during cabinet troubleshooting.
        """
        slug = re.sub(r"[^a-z0-9]+", "-", query.lower()).strip("-")[:80] or "title"
        digest = sha1(query.lower().encode("utf-8")).hexdigest()[:10]
        return self.cache_dir / f"{slug}-{digest}.json"


def default_wikipedia_cache_path(project_root: Optional[Path] = None) -> Path:
    """Return Dewey's ignored cache directory for external summaries."""
    root = Path(project_root) if project_root else Path(__file__).resolve().parents[3]
    return root / ".aa" / "state" / "dewey_wiki_cache"


def _summary_from_payload(query: str, payload: dict) -> Optional[WikipediaSummary]:
    pages = (((payload.get("query") or {}).get("pages")) if isinstance(payload, dict) else None)
    if not isinstance(pages, list) or not pages:
        return None
    page = pages[0]
    if not isinstance(page, dict) or page.get("missing"):
        return None

    summary = str(page.get("extract") or "").strip()
    title = str(page.get("title") or query).strip()
    if not summary or not title:
        return None
    thumbnail = page.get("thumbnail") if isinstance(page.get("thumbnail"), dict) else {}
    page_url = str(page.get("fullurl") or f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}").strip()
    return WikipediaSummary(
        query=query,
        title=title,
        page_url=page_url,
        summary=summary,
        thumbnail_url=str(thumbnail.get("source") or "").strip(),
    )


def _summary_from_cache_payload(payload: dict) -> Optional[WikipediaSummary]:
    summary = str(payload.get("summary") or "").strip()
    title = str(payload.get("title") or "").strip()
    page_url = str(payload.get("pageUrl") or "").strip()
    query = str(payload.get("query") or title).strip()
    if not summary or not title or not page_url:
        return None
    return WikipediaSummary(
        query=query,
        title=title,
        page_url=page_url,
        summary=summary,
        thumbnail_url=str(payload.get("thumbnailUrl") or "").strip(),
    )


def _parse_cached_at(value: Any) -> Optional[datetime]:
    if not value:
        return None
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _normalize_query(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip())
