"""
BM25 search engine for LaunchBox game library.

Phase 1 started with dependency-free BM25. Phase 2 adds optional hybrid fusion
helpers while keeping the BM25 index intact.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
import threading
from typing import Any, DefaultDict, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


def tokenize(text: str) -> List[str]:
    """Lowercase tokenizer that splits on punctuation and whitespace."""
    if not text:
        return []
    return [
        token
        for token in re.split(r"[^a-z0-9]+", text.lower())
        if token and len(token) > 1
    ]


class BM25Index:
    """In-memory BM25 index for relevance-ranked LaunchBox game search."""

    CACHE_DIR = Path(__file__).parent.parent / "cache"
    SEARCH_CACHE_FILE = CACHE_DIR / "launchbox_search_cache.json"
    PARSER_CACHE_FILE = CACHE_DIR / "launchbox_parser_cache.json"
    CACHE_VERSION = "1.0"
    _cache_lock = threading.Lock()

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.doc_count = 0
        self.avg_dl = 0.0
        self.doc_lengths: Dict[str, int] = {}
        self.df: Dict[str, int] = {}
        self.postings: DefaultDict[str, Dict[str, int]] = defaultdict(dict)
        self._built = False

    def build(self, documents: Dict[str, str]) -> None:
        """Build or load the index from a mapping of game id to search text.

        Args:
            documents: Mapping of LaunchBox game IDs to already-normalized search text.

        Returns:
            None. The instance is updated in-place.

        Failure modes:
            Corrupt, stale, or incompatible disk caches are logged and ignored so
            BM25 search stays available by rebuilding from the supplied documents.
        """
        document_fingerprint = self._document_fingerprint(documents)
        if documents and self._load_cache_from_disk(documents, document_fingerprint):
            return

        self._build_in_memory(documents)
        if documents:
            self._save_cache_to_disk(document_fingerprint)

    def _build_in_memory(self, documents: Dict[str, str]) -> None:
        """Tokenize documents and rebuild the BM25 structures in memory.

        Args:
            documents: Mapping of LaunchBox game IDs to search text.

        Returns:
            None. Internal BM25 fields are replaced atomically from locals.
        """
        self.doc_lengths = {}
        self.df = {}
        self.postings = defaultdict(dict)

        total_length = 0
        for game_id, text in documents.items():
            tokens = tokenize(text)
            doc_len = len(tokens)
            self.doc_lengths[game_id] = doc_len
            total_length += doc_len

            term_counts = Counter(tokens)
            for term, tf in term_counts.items():
                self.postings[term][game_id] = tf

        self.doc_count = len(self.doc_lengths)
        self.avg_dl = total_length / self.doc_count if self.doc_count else 0.0
        self.df = {term: len(doc_ids) for term, doc_ids in self.postings.items()}
        self._built = True

        logger.info(
            "BM25 index built: %s documents, %s unique terms, avg doc length %.1f tokens",
            self.doc_count,
            len(self.df),
            self.avg_dl,
        )

    def _document_fingerprint(self, documents: Dict[str, str]) -> str:
        """Return a stable fingerprint for the current BM25 input documents.

        Args:
            documents: Mapping of game IDs to search text.

        Returns:
            SHA-256 hex digest of IDs and text in sorted ID order.

        Edge cases:
            Empty documents produce a valid digest, but empty indexes are not
            written to disk because they do not speed real startup.
        """
        digest = hashlib.sha256()
        for game_id, text in sorted(documents.items()):
            digest.update(str(game_id).encode("utf-8"))
            digest.update(b"\0")
            digest.update((text or "").encode("utf-8"))
            digest.update(b"\0")
        return digest.hexdigest()

    def _parser_cache_mtime(self) -> Optional[float]:
        """Return parser-cache mtime when the parser cache exists.

        Args:
            None.

        Returns:
            The parser cache modification timestamp, or None if it is absent.

        Failure modes:
            OSError is logged by callers when it matters; absence is not an
            error because plugin-snapshot startup can still build a search cache.
        """
        if not self.PARSER_CACHE_FILE.exists():
            return None
        return self.PARSER_CACHE_FILE.stat().st_mtime

    def _search_cache_is_stale(self) -> bool:
        """Check whether parser cache data is newer than the BM25 cache.

        Args:
            None.

        Returns:
            True when parser-cache mtime proves the BM25 cache is stale.

        Failure modes:
            Missing parser cache returns False because external plugin/cache
            sources are validated by document fingerprint instead.
        """
        if not self.SEARCH_CACHE_FILE.exists() or not self.PARSER_CACHE_FILE.exists():
            return False
        return self.PARSER_CACHE_FILE.stat().st_mtime > self.SEARCH_CACHE_FILE.stat().st_mtime

    def _load_cache_from_disk(self, documents: Dict[str, str], document_fingerprint: str) -> bool:
        """Load a valid BM25 cache from disk into this index.

        Args:
            documents: Current source documents, used for count validation.
            document_fingerprint: Fingerprint of current source documents.

        Returns:
            True when a compatible cache was loaded, otherwise False.

        Failure modes:
            JSON, schema, and filesystem failures are logged and return False
            so startup falls back to an in-process rebuild.
        """
        with self._cache_lock:
            try:
                if not self.SEARCH_CACHE_FILE.exists():
                    logger.info("No BM25 search cache found; rebuilding index")
                    return False
                if self._search_cache_is_stale():
                    logger.info(
                        "BM25 search cache stale because parser cache is newer; rebuilding index",
                        extra={
                            "search_cache_file": str(self.SEARCH_CACHE_FILE),
                            "parser_cache_file": str(self.PARSER_CACHE_FILE),
                        },
                    )
                    return False
                with self.SEARCH_CACHE_FILE.open("r", encoding="utf-8") as cache_handle:
                    cache_data = json.load(cache_handle)
            except json.JSONDecodeError as exc:
                logger.warning("BM25 search cache is corrupt; rebuilding index: %s", exc)
                return False
            except OSError as exc:
                logger.warning("BM25 search cache could not be read; rebuilding index: %s", exc)
                return False

            if not self._cache_payload_is_valid(cache_data, documents, document_fingerprint):
                return False

            try:
                self.doc_lengths = {
                    str(game_id): int(length)
                    for game_id, length in cache_data["doc_lengths"].items()
                }
                self.df = {
                    str(term): int(count)
                    for term, count in cache_data["df"].items()
                }
                self.postings = defaultdict(
                    dict,
                    {
                        str(term): {
                            str(game_id): int(term_frequency)
                            for game_id, term_frequency in posting.items()
                        }
                        for term, posting in cache_data["postings"].items()
                    },
                )
                self.doc_count = int(cache_data["doc_count"])
                self.avg_dl = float(cache_data["avg_dl"])
                self._built = True
            except (AttributeError, KeyError, TypeError, ValueError) as exc:
                logger.warning("BM25 search cache schema invalid; rebuilding index: %s", exc)
                return False

        logger.info(
            "BM25 search cache loaded from disk: %s documents, %s unique terms",
            self.doc_count,
            len(self.df),
        )
        return True

    def _cache_payload_is_valid(
        self,
        cache_data: Dict[str, Any],
        documents: Dict[str, str],
        document_fingerprint: str,
    ) -> bool:
        """Validate cache metadata before trusting serialized BM25 data.

        Args:
            cache_data: Parsed cache JSON payload.
            documents: Current source documents.
            document_fingerprint: Fingerprint of current source documents.

        Returns:
            True when metadata matches the current build inputs.

        Edge cases:
            Parser-cache mtime is optional because plugin bridge snapshots do
            not necessarily update the parser JSON cache.
        """
        if cache_data.get("version") != self.CACHE_VERSION:
            logger.info(
                "BM25 search cache version mismatch; rebuilding index",
                extra={"cache_version": cache_data.get("version"), "expected": self.CACHE_VERSION},
            )
            return False
        try:
            cache_k1 = float(cache_data.get("k1", -1.0))
            cache_b = float(cache_data.get("b", -1.0))
            cached_document_count = int(cache_data.get("document_count", -1))
        except (TypeError, ValueError) as exc:
            logger.warning("BM25 search cache metadata invalid; rebuilding index: %s", exc)
            return False
        if cache_k1 != float(self.k1) or cache_b != float(self.b):
            logger.info("BM25 search cache parameters changed; rebuilding index")
            return False
        if cached_document_count != len(documents):
            logger.info(
                "BM25 search cache document count mismatch; rebuilding index",
                extra={"cached": cache_data.get("document_count"), "current": len(documents)},
            )
            return False
        if cache_data.get("document_fingerprint") != document_fingerprint:
            logger.info("BM25 search cache fingerprint mismatch; rebuilding index")
            return False
        parser_mtime = self._parser_cache_mtime()
        cached_parser_mtime = cache_data.get("parser_cache_mtime")
        if parser_mtime is not None and cached_parser_mtime is not None:
            try:
                parser_cache_is_newer = float(cached_parser_mtime) < float(parser_mtime)
            except (TypeError, ValueError) as exc:
                logger.warning("BM25 search cache parser timestamp invalid; rebuilding index: %s", exc)
                return False
            if parser_cache_is_newer:
                logger.info("BM25 search cache parser timestamp mismatch; rebuilding index")
                return False
        required_keys = {"doc_lengths", "df", "postings", "doc_count", "avg_dl"}
        if not required_keys.issubset(cache_data):
            logger.warning("BM25 search cache missing required keys; rebuilding index")
            return False
        return True

    def _save_cache_to_disk(self, document_fingerprint: str) -> None:
        """Persist the current BM25 structures with an atomic JSON replace.

        Args:
            document_fingerprint: Fingerprint of the source documents that
                produced this index.

        Returns:
            None.

        Failure modes:
            Cache write failures are logged and ignored because the in-memory
            index is already built and should continue serving searches.
        """
        with self._cache_lock:
            try:
                self.CACHE_DIR.mkdir(parents=True, exist_ok=True)
                cache_payload = {
                    "version": self.CACHE_VERSION,
                    "created_at": datetime.now().isoformat(),
                    "parser_cache_mtime": self._parser_cache_mtime(),
                    "document_count": self.doc_count,
                    "document_fingerprint": document_fingerprint,
                    "k1": self.k1,
                    "b": self.b,
                    "doc_lengths": self.doc_lengths,
                    "df": self.df,
                    "postings": {term: dict(posting) for term, posting in self.postings.items()},
                    "doc_count": self.doc_count,
                    "avg_dl": self.avg_dl,
                }
                temp_path = self.SEARCH_CACHE_FILE.with_suffix(".json.tmp")
                with temp_path.open("w", encoding="utf-8") as cache_handle:
                    json.dump(cache_payload, cache_handle, separators=(",", ":"))
                os.replace(temp_path, self.SEARCH_CACHE_FILE)
            except OSError as exc:
                logger.warning("BM25 search cache could not be saved: %s", exc, exc_info=True)
                return
            except TypeError as exc:
                logger.warning("BM25 search cache serialization failed: %s", exc, exc_info=True)
                return

        try:
            file_size_mb = os.path.getsize(self.SEARCH_CACHE_FILE) / (1024 * 1024)
        except OSError:
            file_size_mb = 0.0
        logger.info(
            "BM25 search cache saved to disk: %s documents, %.1fMB",
            self.doc_count,
            file_size_mb,
        )

    def search(self, query: str, top_k: Optional[int] = None) -> List[Tuple[str, float]]:
        """
        Return `(game_id, score)` matches sorted by relevance descending.

        `top_k=None` returns all positive-scoring documents, which keeps
        endpoint totals accurate before pagination.
        """
        if not self._built or not self.doc_lengths or self.avg_dl <= 0:
            return []

        query_terms = tokenize(query)
        if not query_terms:
            return []

        scores: Dict[str, float] = {}
        for term in query_terms:
            postings = self.postings.get(term)
            if not postings:
                continue

            df = self.df.get(term, 0)
            idf = math.log((self.doc_count - df + 0.5) / (df + 0.5) + 1)

            for game_id, tf in postings.items():
                dl = self.doc_lengths.get(game_id, 0)
                if dl <= 0:
                    continue
                denominator = tf + self.k1 * (1 - self.b + self.b * dl / self.avg_dl)
                if denominator <= 0:
                    continue
                tf_norm = (tf * (self.k1 + 1)) / denominator
                scores[game_id] = scores.get(game_id, 0.0) + idf * tf_norm

        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        if top_k is not None:
            return ranked[:max(0, int(top_k))]
        return ranked

    @property
    def is_built(self) -> bool:
        return self._built


search_index = BM25Index()


def reciprocal_rank_fusion(
    bm25_results: List[Tuple[str, float]],
    dense_results: List[Tuple[str, float]],
    k: int = 60,
    top_n: int = 20,
) -> List[Tuple[str, float]]:
    """Merge ranked BM25 and dense result lists by reciprocal rank."""
    rrf_scores: Dict[str, float] = {}

    for rank, (game_id, _score) in enumerate(bm25_results, start=1):
        rrf_scores[game_id] = rrf_scores.get(game_id, 0.0) + 1.0 / (k + rank)

    for rank, (game_id, _score) in enumerate(dense_results, start=1):
        rrf_scores[game_id] = rrf_scores.get(game_id, 0.0) + 1.0 / (k + rank)

    ranked = sorted(rrf_scores.items(), key=lambda item: item[1], reverse=True)
    return ranked[:max(0, int(top_n))]


def hybrid_search(query: str, top_k: int = 20) -> List[Tuple[str, float]]:
    """
    Search with BM25 and optional dense vectors, returning fused ranked IDs.

    The dense layer is optional and must never prevent BM25 from serving results.
    """
    bm25_results = search_index.search(query, top_k=100) if search_index.is_built else []

    dense_results: List[Tuple[str, float]] = []
    try:
        from backend.services.embedding_engine import embedding_engine

        if embedding_engine.has_vectors:
            dense_results = embedding_engine.search_similar(query, top_k=100)
    except Exception as exc:
        logger.debug("Dense search skipped: %s", exc)

    if bm25_results and dense_results:
        return reciprocal_rank_fusion(bm25_results, dense_results, top_n=top_k)
    if bm25_results:
        return bm25_results[:max(0, int(top_k))]
    if dense_results:
        return dense_results[:max(0, int(top_k))]
    return []
