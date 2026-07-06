"""Gaming news routes for Dewey's Latest News panel."""

from __future__ import annotations

from collections import Counter
from typing import Dict, Optional

from fastapi import APIRouter, Query, Request

from backend.services.gaming_news_service import (
    CACHE_DURATION_HOURS,
    RSS_FEEDS,
    build_source_breakdown,
    fetch_all_headlines,
    filter_headlines,
    get_cache_metadata,
    get_source_health,
    refresh_headlines_cache,
    reset_news_cache,
)
from backend.services.policies import require_scope

router = APIRouter()


@router.get("/headlines")
async def get_headlines(
    limit: int = Query(20, ge=1, le=100),
    source: Optional[str] = Query(None, description="Filter by source key"),
    search: Optional[str] = Query(None, description="Search in title or summary"),
    hours: Optional[int] = Query(None, description="Only show news from last N hours"),
) -> Dict:
    """Return latest gaming headlines with cache and source-health metadata."""

    headlines = await fetch_all_headlines()
    total_available = len(headlines)
    filtered = filter_headlines(headlines, source=source, search=search, hours=hours)
    limited = filtered[:limit]
    metadata = get_cache_metadata()

    return {
        "headlines": limited,
        "count": len(limited),
        "sources": sorted({headline["source"] for headline in limited}),
        "cached": metadata["cache_valid"],
        "cache_age_minutes": metadata["cache_age_minutes"] or 0,
        "cache_timestamp": metadata["cache_timestamp"],
        "fetched_at": metadata["fetched_at"],
        "total_available": total_available,
        "total_filtered": len(filtered),
        "source_health": get_source_health(),
    }


@router.get("/sources")
async def get_sources() -> Dict:
    """Return configured RSS sources."""

    return {
        "sources": [
            {
                "key": key,
                "name": info["name"],
                "url": info["url"],
            }
            for key, info in RSS_FEEDS.items()
        ],
        "count": len(RSS_FEEDS),
    }


@router.get("/trending")
async def get_trending(
    hours: int = Query(24, ge=1, le=168),
    limit: int = Query(10, ge=1, le=50),
) -> Dict:
    """Return simple trend signals from recent headline titles."""

    headlines = await fetch_all_headlines()
    recent = filter_headlines(headlines, hours=hours)
    stop_words = {
        "the",
        "a",
        "an",
        "and",
        "or",
        "but",
        "in",
        "on",
        "at",
        "to",
        "for",
        "of",
        "with",
        "is",
        "are",
        "was",
        "be",
        "has",
        "have",
        "had",
        "this",
        "that",
        "from",
        "as",
        "it",
        "its",
    }

    words = []
    for headline in recent:
        title_words = str(headline.get("title") or "").lower().split()
        words.extend(
            word.strip(".,!?;:()[]{}")
            for word in title_words
            if len(word.strip(".,!?;:()[]{}")) > 3
            and word.strip(".,!?;:()[]{}") not in stop_words
        )

    return {
        "timeframe_hours": hours,
        "articles_analyzed": len(recent),
        "trending_keywords": [
            {"word": word, "mentions": count}
            for word, count in Counter(words).most_common(20)
        ],
        "top_headlines": recent[:limit],
        "source_health": get_source_health(),
        "cache": get_cache_metadata(),
    }


@router.post("/refresh")
async def refresh_cache(request: Request) -> Dict:
    """Force-refresh the RSS cache. This mutates local state, so scope is required."""

    require_scope(request, "state")
    headlines = await refresh_headlines_cache()
    metadata = get_cache_metadata()

    return {
        "success": True,
        "headlines_count": len(headlines),
        "sources_count": len(RSS_FEEDS),
        "timestamp": metadata["cache_timestamp"],
        "source_health": get_source_health(),
    }


@router.get("/stats")
async def get_stats() -> Dict:
    """Return cache and feed statistics."""

    metadata = get_cache_metadata()
    return {
        "cache_valid": metadata["cache_valid"],
        "cached_count": metadata["cached_count"],
        "cache_timestamp": metadata["cache_timestamp"],
        "cache_age_minutes": metadata["cache_age_minutes"],
        "cache_duration_hours": CACHE_DURATION_HOURS,
        "rss_sources": len(RSS_FEEDS),
        "sources": list(RSS_FEEDS.keys()),
        "source_breakdown": build_source_breakdown(),
        "source_health": get_source_health(),
    }


def _test_reset_news_cache() -> None:
    """Compatibility hook for tests that need a clean in-memory cache."""

    reset_news_cache()
