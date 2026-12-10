"""The search index, built per access scope.

Permissions are applied *inside* retrieval. An index is never built over "all documents and filtered afterwards":
:meth:`IndexManager.scope` first asks the database which documents the caller may see (the SQL form of
``can_view``) and builds the BM25 statistics, the passage list and the optional vector matrix from those documents
only. A document the caller cannot open therefore contributes nothing, not a passage, not a title, not even a term
frequency. Scopes are cached by the set of visible documents, so users with the same access share one index.

The index lives in memory and is rebuilt when the company's ``index_version`` changes (a document was indexed,
deleted, re-versioned or had its access changed).
"""

from __future__ import annotations

import hashlib
import math
import threading
from collections import Counter, OrderedDict
from typing import Any

import numpy as np

from ..access import Principal, system_principal, visible_clause
from ..store import Store
from ..textproc.text import tokenize
from . import lexicon
from .bm25 import BM25
from .embeddings import SemanticEngine, from_blob

_DOC_COLUMNS = ("id, title, filename, ext, doc_type, department, owner_id, visibility, version, version_group, "
                "supersedes_id, superseded_by, source, simulated, project_id, doc_date, effective_date, "
                "expiry_date, created_at, updated_at, summary")
MAX_SCOPES = 48


class SearchIndex:
    """BM25 (and optionally dense vectors) over the passages of one set of documents."""

    def __init__(self, chunks: list[dict[str, Any]], tokens: list[list[str]], docs: dict[str, dict[str, Any]],
                 vectors: np.ndarray | None) -> None:
        self.chunks = chunks
        self.tokens = tokens
        self.docs = docs
        self.vectors = vectors
        self.bm25 = BM25(tokens, k1=1.2, b=0.6)
        self.term_sets = [frozenset(t) for t in tokens]
        df: Counter[str] = Counter()
        for terms in self.term_sets:
            df.update(terms)
        self.df = df
        self.n = len(chunks)
        self.by_document: dict[str, list[int]] = {}
        for position, chunk in enumerate(chunks):
            self.by_document.setdefault(chunk["document_id"], []).append(position)
        self.position_of = {chunk["id"]: i for i, chunk in enumerate(chunks)}
        self._heads: dict[str, list[str]] | None = None
        self._derived: dict[str, frozenset[str]] = {}

    def idf(self, term: str) -> float:
        """Inverse passage frequency of a stemmed term (the BM25 form, never negative)."""
        return self.idf_of(self.df.get(term, 0))

    def idf_of(self, frequency: int) -> float:
        return math.log1p((self.n - frequency + 0.5) / (frequency + 0.5))

    def derived(self, stem: str) -> frozenset[str]:
        """Stems of this index that are another form of ``stem`` ("expand" finds "expansion")."""
        if self._heads is None:
            heads: dict[str, list[str]] = {}
            for known in self.df:
                if known.isalpha() and len(known) >= 4:
                    heads.setdefault(known[:3], []).append(known)
            self._heads = heads
        if stem not in self._derived:
            self._derived[stem] = lexicon.derived_in(stem, self._heads.get(stem[:3], ()))
        return self._derived[stem]

    def score(self, query_tokens: list[str]) -> np.ndarray:
        if not self.n:
            return np.zeros(0)
        return self.bm25.score_tokens(query_tokens)

    def dense(self, query_vector: np.ndarray) -> np.ndarray | None:
        if self.vectors is None or not self.n:
            return None
        return self.vectors @ query_vector


class IndexManager:
    def __init__(self, store: Store, semantic: SemanticEngine) -> None:
        self.store = store
        self.semantic = semantic
        self._lock = threading.Lock()
        self._base: dict[str, tuple[int, dict[str, Any]]] = {}
        self._scopes: OrderedDict[tuple[str, int, str], SearchIndex] = OrderedDict()
        self._tokens: dict[tuple[int, str], list[str]] = {}

    # ------------------------------------------------------------------ versioning
    def version(self, company_id: str) -> int:
        return int(self.store.get_setting(company_id, "index_version", 0) or 0)

    def bump(self, company_id: str) -> None:
        """Mark the company's index as changed; the next query rebuilds it."""
        self.store.set_setting(company_id, "index_version", self.version(company_id) + 1)

    # ------------------------------------------------------------------ building
    def _load_base(self, company_id: str, version: int) -> dict[str, Any]:
        cached = self._base.get(company_id)
        if cached and cached[0] == version:
            return cached[1]
        docs = {d["id"]: d for d in self.store.all(
            f"SELECT {_DOC_COLUMNS} FROM documents WHERE company_id = ? AND status = 'ready'", (company_id,))}
        chunks = [c for c in self.store.all(
            "SELECT id, document_id, ord, text, char_start, char_end, page, section FROM chunks "
            "WHERE company_id = ? ORDER BY document_id, ord", (company_id,)) if c["document_id"] in docs]
        tokens = []
        for chunk in chunks:
            title = docs[chunk["document_id"]]["title"]
            key = (chunk["id"], title)
            cached_tokens = self._tokens.get(key)
            if cached_tokens is None:
                cached_tokens = tokenize(f"{title}. {chunk['section'] or ''}. {chunk['text']}")
                self._tokens[key] = cached_tokens
            tokens.append(cached_tokens)
        if len(self._tokens) > 4 * len(chunks) + 2000:  # drop tokens of chunks that no longer exist
            live = {(c["id"], docs[c["document_id"]]["title"]) for c in chunks}
            self._tokens = {k: v for k, v in self._tokens.items() if k in live}
        vectors: dict[int, np.ndarray] = {}
        if self.semantic.active:
            for row in self.store.all("SELECT chunk_id, vector FROM embeddings WHERE company_id = ? AND model = ?",
                                      (company_id, self.semantic.model_name)):
                vectors[row["chunk_id"]] = from_blob(row["vector"])
        base = {"docs": docs, "chunks": chunks, "tokens": tokens, "vectors": vectors}
        self._base[company_id] = (version, base)
        return base

    def visible_document_ids(self, principal: Principal) -> list[str]:
        clause, params = visible_clause(principal, "d")
        rows = self.store.all(f"SELECT d.id FROM documents d WHERE d.company_id = ? AND d.status = 'ready' AND "
                              f"{clause} ORDER BY d.id", (principal.company_id, *params))
        return [r["id"] for r in rows]

    def scope(self, principal: Principal) -> SearchIndex:
        """The index over exactly the documents ``principal`` may see."""
        company_id = principal.company_id
        visible = self.visible_document_ids(principal)
        signature = hashlib.sha1("\n".join(visible).encode("utf-8")).hexdigest()
        with self._lock:
            version = self.version(company_id)
            key = (company_id, version, signature)
            if key in self._scopes:
                self._scopes.move_to_end(key)
                return self._scopes[key]
            base = self._load_base(company_id, version)
            allowed = set(visible)
            positions = [i for i, c in enumerate(base["chunks"]) if c["document_id"] in allowed]
            chunks = [base["chunks"][i] for i in positions]
            tokens = [base["tokens"][i] for i in positions]
            docs = {doc_id: base["docs"][doc_id] for doc_id in visible if doc_id in base["docs"]}
            matrix = None
            if self.semantic.active and chunks:
                dim = self.semantic.dim
                matrix = np.zeros((len(chunks), dim), dtype=np.float32)
                for row, chunk in enumerate(chunks):
                    vector = base["vectors"].get(chunk["id"])
                    if vector is not None and vector.shape[0] == dim:
                        matrix[row] = vector
            index = SearchIndex(chunks, tokens, docs, matrix)
            self._scopes[key] = index
            while len(self._scopes) > MAX_SCOPES:
                self._scopes.popitem(last=False)
            return index

    def company(self, company_id: str) -> SearchIndex:
        """The index over every ready document (internal jobs only: keyword statistics, detectors)."""
        return self.scope(system_principal(company_id))

    def clear(self) -> None:
        with self._lock:
            self._base.clear()
            self._scopes.clear()
            self._tokens.clear()
