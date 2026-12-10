"""Okapi BM25 on NumPy posting lists (no SciPy).

    score(q, d) = sum over query terms t of qtf(t) * idf(t) * tf(t, d) * (k1 + 1) / (tf(t, d) + k1 * L(d))
    L(d)        = 1 - b + b * |d| / avgdl
    idf(t)      = ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5))        (the Lucene variant, never negative)

The query-independent part of each (term, document) pair is precomputed once. Postings are stored sorted by term, so
the postings of term ``t`` are the slice ``indptr[t]:indptr[t + 1]`` and scoring a query only touches documents that
contain one of its terms.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

import numpy as np

from ..textproc.text import tokenize


class BM25:
    """A BM25 index over a fixed list of token lists (one per document)."""

    def __init__(self, docs: Sequence[Sequence[str]], k1: float = 0.9, b: float = 0.4) -> None:
        self.k1, self.b = k1, b
        self.n_docs = len(docs)
        vocab: dict[str, int] = {}
        term_ids: list[int] = []
        doc_ids: list[int] = []
        tfs: list[int] = []
        doc_len = np.zeros(self.n_docs, dtype=np.float64)
        for d, tokens in enumerate(docs):
            doc_len[d] = len(tokens)
            for term, count in Counter(tokens).items():
                term_ids.append(vocab.setdefault(term, len(vocab)))
                doc_ids.append(d)
                tfs.append(count)
        self.vocab = vocab
        terms = np.asarray(term_ids, dtype=np.int64)
        order = np.argsort(terms, kind="stable")
        terms = terms[order]
        self.postings = np.asarray(doc_ids, dtype=np.int64)[order]
        tf = np.asarray(tfs, dtype=np.float64)[order]
        counts = np.bincount(terms, minlength=len(vocab))
        self.indptr = np.concatenate([[0], np.cumsum(counts)]).astype(np.int64)
        idf = np.log1p((self.n_docs - counts + 0.5) / (counts + 0.5))
        avgdl = float(doc_len.mean()) if self.n_docs and doc_len.mean() > 0 else 1.0
        norm = k1 * (1.0 - b + b * doc_len[self.postings] / avgdl)
        self.weights = (idf[terms] * tf * (k1 + 1.0) / (tf + norm)).astype(np.float32)

    @classmethod
    def from_texts(cls, texts: Sequence[str], k1: float = 0.9, b: float = 0.4) -> BM25:
        return cls([tokenize(t) for t in texts], k1=k1, b=b)

    def score_tokens(self, tokens: Sequence[str]) -> np.ndarray:
        """BM25 score of every document (zeros where no query term occurs)."""
        scores = np.zeros(self.n_docs, dtype=np.float64)
        for term, count in Counter(tokens).items():
            tid = self.vocab.get(term)
            if tid is None:
                continue
            lo, hi = self.indptr[tid], self.indptr[tid + 1]
            # A document appears at most once in a term's postings, so fancy-index addition is safe.
            scores[self.postings[lo:hi]] += count * self.weights[lo:hi]
        return scores

    def score(self, query: str) -> np.ndarray:
        return self.score_tokens(tokenize(query))
