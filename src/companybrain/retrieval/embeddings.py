"""Optional local embeddings (the ``semantic`` extra).

The default install has no embedding model and retrieval is keyword based (BM25 + metadata + graph expansion). With
``pip install "companybrain[semantic]"`` the engine loads ``BAAI/bge-small-en-v1.5`` through fastembed's ONNX
runtime (CPU, no key) and retrieval becomes hybrid. The import is guarded, and the engine reports exactly which
state it is in; nothing in the product claims semantic search unless :attr:`SemanticEngine.active` is true.

``auto`` mode never downloads anything: it uses the model only when it is already in the local cache (set
``FASTEMBED_CACHE_PATH`` to choose the cache folder). Setting ``COMPANYBRAIN_RETRIEVAL=hybrid`` allows the first
download.
"""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Sequence
from typing import Any

import numpy as np

log = logging.getLogger(__name__)

BGE_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


def l2_normalise(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=-1, keepdims=True)
    return (matrix / np.where(norms == 0.0, 1.0, norms)).astype(np.float32)


def fastembed_installed() -> bool:
    try:
        import fastembed  # noqa: F401
    except ImportError:
        return False
    return True


class SemanticEngine:
    """Loads the local embedding model if it can, and says why not when it cannot."""

    def __init__(self, mode: str, model_name: str) -> None:
        self.mode = mode
        self.model_name = model_name
        self.active = False
        self.reason = ""
        self.dim = 0
        self._model: Any = None
        self._lock = threading.Lock()
        self._load()

    def _load(self) -> None:
        if self.mode == "keyword":
            self.reason = "Keyword retrieval was selected in the configuration."
            return
        if not fastembed_installed():
            self.reason = 'Semantic embeddings are not installed. Install with: pip install "companybrain[semantic]"'
            return
        from fastembed import TextEmbedding

        cache = os.environ.get("FASTEMBED_CACHE_PATH") or None
        attempts = [True] if self.mode == "auto" else [True, False]
        error = ""
        for local_only in attempts:
            try:
                kwargs: dict[str, Any] = {"cache_dir": cache}
                if local_only:
                    kwargs["local_files_only"] = True
                self._model = TextEmbedding(self.model_name, **kwargs)
                self.dim = int(self._model.embedding_size)
                self.active = True
                self.reason = ""
                return
            except Exception as exc:  # any load failure leaves keyword retrieval in place
                error = f"{type(exc).__name__}: {str(exc)[:160]}"
        self.reason = (f"The embedding model {self.model_name} is not available locally ({error}). Set "
                       "COMPANYBRAIN_RETRIEVAL=hybrid to allow downloading it, or FASTEMBED_CACHE_PATH to point at "
                       "an existing cache.")
        log.info("semantic retrieval inactive: %s", self.reason)

    @property
    def query_prefix(self) -> str:
        return BGE_QUERY_INSTRUCTION if "bge" in self.model_name.lower() else ""

    def embed_documents(self, texts: Sequence[str], batch_size: int = 32) -> np.ndarray:
        """``(len(texts), dim)`` float32 unit vectors, embedded in batches of similar length."""
        if not self.active or len(texts) == 0:
            return np.zeros((0, self.dim), dtype=np.float32)
        order = np.argsort([len(t) for t in texts], kind="stable")
        out = np.empty((len(texts), self.dim), dtype=np.float32)
        with self._lock:
            for start in range(0, len(texts), batch_size):
                batch = order[start : start + batch_size]
                out[batch] = np.vstack(list(self._model.embed([texts[i] for i in batch], batch_size=batch_size)))
        return l2_normalise(out)

    def embed_query(self, text: str) -> np.ndarray:
        with self._lock:
            vec = next(iter(self._model.embed([self.query_prefix + text], batch_size=1)))
        return l2_normalise(np.asarray(vec, dtype=np.float32)[None, :])[0]


def to_blob(vector: np.ndarray) -> bytes:
    return np.asarray(vector, dtype=np.float32).tobytes()


def from_blob(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32)
