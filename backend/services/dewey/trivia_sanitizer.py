"""Sanitize external RSS headline data before Dewey prompt injection.

Gaming news headlines originate outside the cabinet. This module strips markup,
control characters, and common prompt-injection markers before trivia prompts
are sent to the local AI gateway.
"""

from __future__ import annotations

import html
import re
from typing import Any, Dict, Iterable, List

import structlog

logger = structlog.get_logger(__name__)

MAX_TITLE_LENGTH = 200
MAX_SUMMARY_LENGTH = 500
MAX_SOURCE_LENGTH = 80
MAX_PUBLISHED_RELATIVE_LENGTH = 40
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_INJECTION_RE = re.compile(
    r"(```|system:|assistant:|user:|developer:|<<|>>|\[INST\]|\[/INST\]|<</?SYS>>)",
    re.IGNORECASE,
)
_INSTRUCTION_RE = re.compile(
    r"\b(ignore|disregard|forget)\s+(all\s+)?(previous|prior|above)\s+instructions\b",
    re.IGNORECASE,
)


def sanitize_rss_headline(headline: Dict[str, Any]) -> Dict[str, Any]:
    """Sanitize one RSS headline dictionary for safe LLM prompt use.

    Args:
        headline: Raw headline fields from a feed parser or news service.

    Returns:
        A new dictionary containing sanitized title, summary, source, and
        published_relative fields. Missing or non-string values degrade to
        empty strings.
    """
    if not isinstance(headline, dict):
        logger.debug("dewey_trivia_sanitizer_non_dict_headline", value_type=type(headline).__name__)
        headline = {}
    return {
        "title": _clean_text(headline.get("title", ""), MAX_TITLE_LENGTH),
        "summary": _clean_text(headline.get("summary", ""), MAX_SUMMARY_LENGTH),
        "source": _clean_text(headline.get("source", ""), MAX_SOURCE_LENGTH),
        "published_relative": _clean_text(
            headline.get("published_relative", ""),
            MAX_PUBLISHED_RELATIVE_LENGTH,
        ),
    }


def sanitize_rss_headlines(headlines: Iterable[Dict[str, Any]], limit: int = 10) -> List[Dict[str, Any]]:
    """Sanitize a list of RSS headline dictionaries."""
    if not headlines:
        return []
    sanitized: List[Dict[str, Any]] = []
    for headline in headlines:
        if not isinstance(headline, dict):
            continue
        sanitized.append(sanitize_rss_headline(headline))
        if len(sanitized) >= limit:
            break
    return sanitized


def _clean_text(value: Any, max_length: int) -> str:
    """Remove unsafe prompt text features and enforce a length cap."""
    text = html.unescape(str(value or ""))
    text = _HTML_TAG_RE.sub("", text)
    text = _CONTROL_RE.sub("", text)
    text = _INJECTION_RE.sub("", text)
    text = _INSTRUCTION_RE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_length].strip()
