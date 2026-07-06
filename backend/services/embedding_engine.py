"""
Local ONNX embedding engine for semantic LaunchBox game search.

The engine is optional by design. Missing model files, missing Python packages,
or ONNX initialization failures disable semantic search while BM25 continues to
serve normal results.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
import threading
from typing import Any, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

MODEL_DIR = Path(__file__).parent.parent / "models" / "onnx" / "all-MiniLM-L6-v2"
VECTOR_CACHE_DIR = Path(__file__).parent.parent / "cache"
VECTOR_CACHE_FILE = VECTOR_CACHE_DIR / "launchbox_vectors.npy"
VECTOR_IDS_FILE = VECTOR_CACHE_DIR / "launchbox_vector_ids.npy"


class EmbeddingEngine:
    """Lazy local embedding engine backed by all-MiniLM-L6-v2 ONNX."""

    _cache_lock = threading.Lock()

    def __init__(self) -> None:
        self._session: Any = None
        self._tokenizer: Any = None
        self._available: Optional[bool] = None
        self._model_files_available: Optional[bool] = None
        self._np: Any = None
        self._vectors: Any = None
        self._vector_ids: Optional[List[str]] = None

    def _ensure_numpy(self) -> bool:
        if self._np is not None:
            return True
        try:
            import numpy as np
        except ImportError as exc:
            logger.info("Embedding dependency not installed (%s) - semantic search disabled", exc)
            return False
        self._np = np
        return True

    def _model_files_exist(self) -> bool:
        """Return whether the local ONNX model and tokenizer files exist.

        Args:
            None.

        Returns:
            True when both files are present, otherwise False.

        Failure modes:
            Filesystem errors are logged and treated as unavailable so BM25 can
            keep serving without semantic search.
        """
        if self._model_files_available is not None:
            return self._model_files_available
        try:
            model_path = MODEL_DIR / "model.onnx"
            tokenizer_path = MODEL_DIR / "tokenizer.json"
            self._model_files_available = model_path.exists() and tokenizer_path.exists()
        except OSError as exc:
            logger.warning("Embedding model file check failed; semantic search disabled: %s", exc)
            self._model_files_available = False
        return self._model_files_available

    def _ensure_initialized(self) -> bool:
        """Initialize ONNX runtime and tokenizer once, returning availability."""
        if self._available is not None:
            return self._available

        if not self._model_files_exist():
            logger.info(
                "Embedding model not found at %s - semantic search disabled (BM25 only)",
                MODEL_DIR,
            )
            self._available = False
            return False

        if not self._ensure_numpy():
            self._available = False
            return False

        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer

            model_path = MODEL_DIR / "model.onnx"
            tokenizer_path = MODEL_DIR / "tokenizer.json"
            self._session = ort.InferenceSession(
                str(model_path),
                providers=["CPUExecutionProvider"],
            )
            self._tokenizer = Tokenizer.from_file(str(tokenizer_path))
            self._tokenizer.enable_truncation(max_length=128)
            self._tokenizer.enable_padding(length=128)
            self._available = True
            logger.info("Embedding engine initialized (all-MiniLM-L6-v2 ONNX, CPU)")
            return True
        except ImportError as exc:
            logger.info("Embedding dependency not installed (%s) - semantic search disabled", exc)
            self._available = False
            return False
        except Exception as exc:
            logger.warning("Embedding engine initialization failed: %s", exc)
            self._available = False
            return False

    @property
    def is_available(self) -> bool:
        return self._model_files_exist()

    @property
    def has_vectors(self) -> bool:
        return self._vectors is not None and self._vector_ids is not None

    def _mean_pool_and_normalize(self, token_embeddings: Any, attention_mask: Any) -> Any:
        np = self._np
        mask_expanded = attention_mask[:, :, np.newaxis].astype(np.float32)
        summed = np.sum(token_embeddings * mask_expanded, axis=1)
        counts = np.sum(mask_expanded, axis=1)
        mean_pooled = summed / np.maximum(counts, 1e-9)
        norm = np.linalg.norm(mean_pooled, axis=1, keepdims=True)
        return mean_pooled / np.maximum(norm, 1e-9)

    def embed_single(self, text: str) -> Optional[Any]:
        """Embed one text string, returning a normalized vector or None."""
        if not self._ensure_initialized():
            return None

        np = self._np
        encoded = self._tokenizer.encode(text or "")
        input_ids = np.array([encoded.ids], dtype=np.int64)
        attention_mask = np.array([encoded.attention_mask], dtype=np.int64)
        token_type_ids = np.zeros_like(input_ids, dtype=np.int64)

        outputs = self._session.run(
            None,
            {
                "input_ids": input_ids,
                "attention_mask": attention_mask,
                "token_type_ids": token_type_ids,
            },
        )
        return self._mean_pool_and_normalize(outputs[0], attention_mask)[0]

    def embed_batch(self, texts: Sequence[str], batch_size: int = 64) -> Any:
        """Embed text in batches, returning an `(N, dim)` normalized array."""
        if not self._ensure_initialized():
            return self._empty_vectors()

        np = self._np
        all_vectors = []
        for i in range(0, len(texts), batch_size):
            batch = [text or "" for text in texts[i:i + batch_size]]
            encoded_batch = self._tokenizer.encode_batch(batch)

            input_ids = np.array([encoded.ids for encoded in encoded_batch], dtype=np.int64)
            attention_mask = np.array([encoded.attention_mask for encoded in encoded_batch], dtype=np.int64)
            token_type_ids = np.zeros_like(input_ids, dtype=np.int64)

            outputs = self._session.run(
                None,
                {
                    "input_ids": input_ids,
                    "attention_mask": attention_mask,
                    "token_type_ids": token_type_ids,
                },
            )
            all_vectors.append(self._mean_pool_and_normalize(outputs[0], attention_mask))

            completed = min(i + batch_size, len(texts))
            if completed % 1000 == 0 or completed == len(texts):
                logger.info("Embedded %s/%s LaunchBox search documents", completed, len(texts))

        return np.vstack(all_vectors) if all_vectors else self._empty_vectors()

    def _empty_vectors(self) -> Any:
        if self._np is None and not self._ensure_numpy():
            return []
        return self._np.array([])

    def build_library_vectors(self, game_ids: Sequence[str], search_texts: Sequence[str]) -> bool:
        """Precompute and cache vectors aligned with `game_ids`."""
        if not game_ids or not search_texts:
            return False
        if len(game_ids) != len(search_texts):
            logger.warning("Vector build skipped: ids/texts length mismatch")
            return False
        if self.load_library_vectors(expected_ids=game_ids):
            return True
        if not self._ensure_initialized():
            logger.info("Skipping semantic vector build - embedding engine unavailable")
            return False

        logger.info("Building semantic vectors for %s LaunchBox games", len(search_texts))
        vectors = self.embed_batch(search_texts)
        if getattr(vectors, "size", 0) == 0:
            logger.warning("Semantic vector build produced empty results")
            return False

        if not self._save_vectors_to_disk(vectors, list(game_ids)):
            return False

        self._vectors = vectors
        self._vector_ids = list(game_ids)
        logger.info(
            "Semantic vectors cached: %s games, %s dimensions, %.1fMB",
            vectors.shape[0],
            vectors.shape[1],
            os.path.getsize(VECTOR_CACHE_FILE) / (1024 * 1024),
        )
        return True

    def _save_vectors_to_disk(self, vectors: Any, game_ids: Sequence[str]) -> bool:
        """Write semantic vector cache files atomically.

        Args:
            vectors: Numpy array containing normalized semantic vectors.
            game_ids: Game IDs aligned by row with `vectors`.

        Returns:
            True when both cache files are replaced, otherwise False.

        Failure modes:
            Filesystem and serialization failures are logged and leave the
            in-memory vectors available for this process without trusting a
            partial disk write.
        """
        if self._np is None and not self._ensure_numpy():
            return False
        with self._cache_lock:
            vector_tmp = VECTOR_CACHE_FILE.with_suffix(".npy.tmp")
            ids_tmp = VECTOR_IDS_FILE.with_suffix(".npy.tmp")
            try:
                VECTOR_CACHE_DIR.mkdir(parents=True, exist_ok=True)
                with vector_tmp.open("wb") as vector_handle:
                    self._np.save(vector_handle, vectors)
                with ids_tmp.open("wb") as ids_handle:
                    self._np.save(ids_handle, self._np.array(list(game_ids), dtype=object))
                os.replace(vector_tmp, VECTOR_CACHE_FILE)
                os.replace(ids_tmp, VECTOR_IDS_FILE)
            except (OSError, ValueError) as exc:
                logger.warning("Failed to save semantic vector cache atomically: %s", exc, exc_info=True)
                for temp_path in (vector_tmp, ids_tmp):
                    try:
                        if temp_path.exists():
                            temp_path.unlink()
                    except OSError:
                        logger.debug("Failed to remove temporary vector cache file: %s", temp_path)
                return False
        return True

    def load_library_vectors(self, expected_ids: Optional[Sequence[str]] = None) -> bool:
        """Load cached vectors, optionally requiring exact ID alignment."""
        if not VECTOR_CACHE_FILE.exists() or not VECTOR_IDS_FILE.exists():
            return False
        if not self._ensure_numpy():
            return False

        with self._cache_lock:
            try:
                vectors = self._np.load(str(VECTOR_CACHE_FILE))
                vector_ids = list(self._np.load(str(VECTOR_IDS_FILE), allow_pickle=True))
            except (OSError, ValueError) as exc:
                logger.warning("Failed to load semantic vector cache: %s", exc)
                return False

        if expected_ids is not None and vector_ids != list(expected_ids):
            logger.info("Semantic vector cache is stale; rebuilding when possible")
            return False
        if getattr(vectors, "shape", (0,))[0] != len(vector_ids):
            logger.warning("Semantic vector cache ignored: vector/id count mismatch")
            return False

        self._vectors = vectors
        self._vector_ids = vector_ids
        logger.info("Loaded %s semantic vectors from cache", len(vector_ids))
        return True

    def search_similar(self, query: str, top_k: int = 100) -> List[Tuple[str, float]]:
        """Return dense semantic matches as `(game_id, cosine_score)` tuples."""
        if not self.has_vectors:
            return []

        query_vec = self.embed_single(query)
        if query_vec is None:
            return []

        scores = self._vectors @ query_vec
        limit = max(0, int(top_k))
        top_indices = self._np.argsort(scores)[::-1][:limit]

        results: List[Tuple[str, float]] = []
        for idx in top_indices:
            score = float(scores[idx])
            if score > 0.1:
                results.append((self._vector_ids[idx], score))
        return results


embedding_engine = EmbeddingEngine()
