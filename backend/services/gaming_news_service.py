"""Gaming news aggregation helpers for Dewey.

This module keeps RSS fetching, cache state, and headline normalization out of
the FastAPI router so the behavior can be tested without a running app.
"""

from __future__ import annotations

import asyncio
import hashlib
import html
import logging
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional, Tuple

import feedparser
import httpx

logger = logging.getLogger(__name__)

RSS_FEEDS: Dict[str, Dict[str, str]] = {
    "ign": {
        "url": "https://feeds.ign.com/ign/all",
        "name": "IGN",
    },
    "gamespot": {
        "url": "https://www.gamespot.com/feeds/mashup/",
        "name": "GameSpot",
    },
    "polygon": {
        "url": "https://www.polygon.com/rss/index.xml",
        "name": "Polygon",
    },
    "pcgamer": {
        "url": "https://www.pcgamer.com/rss/",
        "name": "PC Gamer",
    },
    "kotaku": {
        "url": "https://kotaku.com/rss",
        "name": "Kotaku",
    },
    "eurogamer": {
        "url": "https://www.eurogamer.net/?format=rss",
        "name": "Eurogamer",
    },
    "destructoid": {
        "url": "https://www.destructoid.com/feed/",
        "name": "Destructoid",
    },
}

CACHE_DURATION_HOURS = 12
_SUMMARY_LIMIT = 500
_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_STYLE_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_WHITESPACE_RE = re.compile(r"\s+")

_headlines_cache: Optional[List[Dict[str, Any]]] = None
_cache_timestamp: Optional[datetime] = None
_source_status_cache: Dict[str, Dict[str, Any]] = {}


def reset_news_cache() -> None:
    """Clear module cache. Intended for tests and explicit refreshes."""

    global _headlines_cache, _cache_timestamp, _source_status_cache
    _headlines_cache = None
    _cache_timestamp = None
    _source_status_cache = {}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def is_cache_valid() -> bool:
    """Return true when cached headlines are present and still fresh."""

    if _headlines_cache is None or _cache_timestamp is None:
        return False
    return utc_now() - _cache_timestamp < timedelta(hours=CACHE_DURATION_HOURS)


def cache_age_minutes() -> Optional[int]:
    if _cache_timestamp is None:
        return None
    return int((utc_now() - _cache_timestamp).total_seconds() / 60)


def parse_rss_date(date_string: str) -> Optional[datetime]:
    """Parse common RSS date formats into timezone-aware datetimes."""

    if not date_string:
        return None

    try:
        parsed = parsedate_to_datetime(date_string)
    except Exception:
        try:
            parsed = datetime.fromisoformat(str(date_string).replace("Z", "+00:00"))
        except Exception:
            return None

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def get_relative_time(value: Optional[datetime]) -> str:
    """Convert a datetime to a short cabinet-friendly relative string."""

    if value is None:
        return "Unknown"

    dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    diff = utc_now() - dt.astimezone(timezone.utc)
    seconds = max(0, diff.total_seconds())

    if seconds < 60:
        return "Just now"
    if seconds < 3600:
        minutes = int(seconds / 60)
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    if seconds < 86400:
        hours = int(seconds / 3600)
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    if seconds < 604800:
        days = int(seconds / 86400)
        return f"{days} day{'s' if days != 1 else ''} ago"

    weeks = int(seconds / 604800)
    return f"{weeks} week{'s' if weeks != 1 else ''} ago"


def sanitize_summary(value: str) -> str:
    """Strip RSS markup while preserving readable summary text."""

    if not value:
        return ""

    no_scripts = _SCRIPT_STYLE_RE.sub(" ", str(value))
    no_tags = _TAG_RE.sub(" ", no_scripts)
    plain = html.unescape(no_tags)
    plain = _WHITESPACE_RE.sub(" ", plain).strip()
    plain = re.sub(r"\s+([.,!?;:])", r"\1", plain)
    if len(plain) <= _SUMMARY_LIMIT:
        return plain
    return plain[: _SUMMARY_LIMIT - 1].rstrip() + "..."


def make_article_id(source_key: str, title: str, url: str, published: str = "") -> str:
    """Build a stable ID from RSS fields that survive cache refreshes."""

    seed = "|".join(
        [
            str(source_key or "").strip().lower(),
            str(title or "").strip().lower(),
            str(url or "").strip().lower(),
            str(published or "").strip(),
        ]
    )
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:16]
    safe_source = re.sub(r"[^a-z0-9_-]+", "-", str(source_key or "news").lower()).strip("-")
    return f"{safe_source or 'news'}-{digest}"


def source_status_defaults() -> Dict[str, Dict[str, Any]]:
    return {
        key: {
            "key": key,
            "name": info["name"],
            "url": info["url"],
            "status": "not_fetched",
            "count": 0,
            "error": None,
            "fetched_at": None,
        }
        for key, info in RSS_FEEDS.items()
    }


def _entry_value(entry: Any, key: str, default: str = "") -> str:
    try:
        value = entry.get(key, default)
    except Exception:
        value = getattr(entry, key, default)
    return str(value or "").strip()


def normalize_feed_entry(source_key: str, feed_info: Dict[str, str], entry: Any) -> Optional[Dict[str, Any]]:
    title = _entry_value(entry, "title")
    url = _entry_value(entry, "link")
    if not title or not url:
        return None

    date_text = _entry_value(entry, "published") or _entry_value(entry, "updated")
    published_dt = parse_rss_date(date_text)
    published = published_dt.isoformat() if published_dt else None
    summary = sanitize_summary(_entry_value(entry, "summary") or _entry_value(entry, "description"))
    author = _entry_value(entry, "author")

    categories: List[str] = []
    tags = getattr(entry, "tags", None)
    if isinstance(tags, list):
        categories = [
            str(tag.get("term", "")).strip()
            for tag in tags
            if isinstance(tag, dict) and str(tag.get("term", "")).strip()
        ]

    article_id = make_article_id(source_key, title, url, published or "")
    return {
        "article_id": article_id,
        "id": article_id,
        "source": feed_info["name"],
        "source_key": source_key,
        "title": title,
        "url": url,
        "published": published,
        "published_relative": get_relative_time(published_dt),
        "author": author,
        "summary": summary,
        "categories": categories,
    }


async def fetch_feed(
    source_key: str,
    feed_info: Dict[str, str],
    client: httpx.AsyncClient,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Fetch one RSS feed and return normalized headlines plus source health."""

    status = {
        "key": source_key,
        "name": feed_info["name"],
        "url": feed_info["url"],
        "status": "ok",
        "count": 0,
        "error": None,
        "fetched_at": utc_now().isoformat(),
    }

    try:
        logger.info("[gaming_news] Fetching %s from %s", feed_info["name"], feed_info["url"])
        response = await client.get(feed_info["url"])
        response.raise_for_status()
        feed = feedparser.parse(response.text)

        headlines = [
            headline
            for entry in feed.entries
            if (headline := normalize_feed_entry(source_key, feed_info, entry)) is not None
        ]
        status["count"] = len(headlines)
        status["status"] = "ok" if headlines else "empty"
        if not headlines:
            logger.warning("[gaming_news] %s returned no usable entries", feed_info["name"])
        return headlines, status
    except Exception as exc:
        logger.warning("[gaming_news] Failed to fetch %s: %s", feed_info["name"], exc)
        status["status"] = "error"
        status["error"] = str(exc)
        return [], status


def _sort_key(headline: Dict[str, Any]) -> datetime:
    published = headline.get("published")
    if not published:
        return datetime(1970, 1, 1, tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(published))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except Exception:
        return datetime(1970, 1, 1, tzinfo=timezone.utc)


async def fetch_all_headlines(force_refresh: bool = False) -> List[Dict[str, Any]]:
    """Fetch all RSS feeds in parallel and update the shared cache."""

    global _headlines_cache, _cache_timestamp, _source_status_cache

    if not force_refresh and is_cache_valid():
        return _headlines_cache or []

    all_headlines: List[Dict[str, Any]] = []
    source_status = source_status_defaults()

    async with httpx.AsyncClient(timeout=15.0) as client:
        results = await asyncio.gather(
            *[
                fetch_feed(source_key, feed_info, client)
                for source_key, feed_info in RSS_FEEDS.items()
            ],
            return_exceptions=True,
        )

    for source_key, result in zip(RSS_FEEDS.keys(), results):
        if isinstance(result, Exception):
            info = RSS_FEEDS[source_key]
            source_status[source_key] = {
                "key": source_key,
                "name": info["name"],
                "url": info["url"],
                "status": "error",
                "count": 0,
                "error": str(result),
                "fetched_at": utc_now().isoformat(),
            }
            continue

        headlines, status = result
        all_headlines.extend(headlines)
        source_status[source_key] = status

    all_headlines.sort(key=_sort_key, reverse=True)
    _headlines_cache = all_headlines
    _cache_timestamp = utc_now()
    _source_status_cache = source_status

    logger.info(
        "[gaming_news] Fetched %s headlines from %s sources",
        len(all_headlines),
        len(RSS_FEEDS),
    )
    return all_headlines


def get_cache_metadata() -> Dict[str, Any]:
    age = cache_age_minutes()
    return {
        "cache_valid": is_cache_valid(),
        "cached_count": len(_headlines_cache) if _headlines_cache else 0,
        "cache_timestamp": _cache_timestamp.isoformat() if _cache_timestamp else None,
        "cache_age_minutes": age,
        "cache_duration_hours": CACHE_DURATION_HOURS,
        "fetched_at": _cache_timestamp.isoformat() if _cache_timestamp else None,
    }


def get_source_health() -> Dict[str, Dict[str, Any]]:
    defaults = source_status_defaults()
    defaults.update(_source_status_cache or {})
    return defaults


def filter_headlines(
    headlines: List[Dict[str, Any]],
    *,
    source: Optional[str] = None,
    search: Optional[str] = None,
    hours: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Apply route query filters to a headline list."""

    filtered = list(headlines)

    if source:
        source_lower = source.lower()
        filtered = [
            headline
            for headline in filtered
            if str(headline.get("source_key", "")).lower() == source_lower
        ]

    if hours:
        cutoff = utc_now() - timedelta(hours=hours)
        recent: List[Dict[str, Any]] = []
        for headline in filtered:
            published = headline.get("published")
            if not published:
                continue
            try:
                pub_dt = datetime.fromisoformat(str(published))
                pub_dt = pub_dt if pub_dt.tzinfo else pub_dt.replace(tzinfo=timezone.utc)
            except Exception:
                continue
            if pub_dt.astimezone(timezone.utc) > cutoff:
                recent.append(headline)
        filtered = recent

    if search:
        search_lower = search.lower()
        filtered = [
            headline
            for headline in filtered
            if search_lower in str(headline.get("title", "")).lower()
            or search_lower in str(headline.get("summary", "")).lower()
        ]

    return filtered


def build_source_breakdown() -> Dict[str, Dict[str, Any]]:
    health = get_source_health()
    return {
        key: {
            "name": item["name"],
            "count": item["count"],
            "url": item["url"],
            "status": item["status"],
            "error": item.get("error"),
            "fetched_at": item.get("fetched_at"),
        }
        for key, item in health.items()
    }


async def refresh_headlines_cache() -> List[Dict[str, Any]]:
    reset_news_cache()
    return await fetch_all_headlines(force_refresh=True)
