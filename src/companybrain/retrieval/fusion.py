"""Combine a sparse (BM25) and a dense ranked list into one.

* **Convex combination**: ``score(d) = alpha * dense'(d) + (1 - alpha) * sparse'(d)`` where ``'`` is a per-query
  min-max normalisation to [0, 1]. A document missing from one list gets 0 from it (that list's worst hit).
* **Reciprocal Rank Fusion (RRF)**: ``score(d) = sum_i 1 / (k + rank_i(d))`` with 1-based ranks; it uses positions
  only, so the two retrievers' incompatible score scales never meet.

Ranked lists are ``(positions, scores)`` pairs of NumPy arrays sorted by descending score. Ties are broken by
position so every result is deterministic.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

Ranked = tuple[np.ndarray, np.ndarray]


def empty() -> Ranked:
    return np.empty(0, dtype=np.int64), np.empty(0, dtype=np.float64)


def sort_ranked(positions: np.ndarray, scores: np.ndarray) -> Ranked:
    """Sort by descending score, then ascending position."""
    order = np.lexsort((positions, -scores))
    return positions[order].astype(np.int64), scores[order].astype(np.float64)


def top_k(scores: np.ndarray, k: int, allowed: np.ndarray | None = None, min_score: float | None = None) -> Ranked:
    """The ``k`` best positions of a full score vector, optionally restricted to a boolean ``allowed`` mask."""
    scores = np.asarray(scores, dtype=np.float64)
    candidates = np.arange(scores.size) if allowed is None else np.flatnonzero(allowed)
    if min_score is not None:
        candidates = candidates[scores[candidates] > min_score]
    if candidates.size == 0 or k <= 0:
        return empty()
    if candidates.size > k:
        part = np.argpartition(-scores[candidates], k - 1)[:k]
        candidates = candidates[part]
    return sort_ranked(candidates, scores[candidates])


def minmax(scores: np.ndarray) -> np.ndarray:
    """Min-max normalise to [0, 1]; a constant list maps to 1.0."""
    scores = np.asarray(scores, dtype=np.float64)
    if scores.size == 0:
        return scores
    lo, hi = float(scores.min()), float(scores.max())
    return np.ones_like(scores) if hi == lo else (scores - lo) / (hi - lo)


def convex(sparse: Ranked, dense: Ranked, alpha: float = 0.5) -> Ranked:
    """Convex combination of min-max-normalised scores; ``alpha`` is the weight on the dense list."""
    if not 0.0 <= alpha <= 1.0:
        raise ValueError("alpha must be in [0, 1]")
    union = np.union1d(sparse[0], dense[0])
    if union.size == 0:
        return empty()

    def aligned(ranked: Ranked) -> np.ndarray:
        out = np.zeros(union.size)
        if ranked[0].size:
            out[np.searchsorted(union, ranked[0])] = minmax(ranked[1])
        return out

    return sort_ranked(union, alpha * aligned(dense) + (1.0 - alpha) * aligned(sparse))


def rrf(rankings: Sequence[Ranked], k: float = 60.0) -> Ranked:
    """Reciprocal Rank Fusion of any number of ranked lists."""
    if k <= 0:
        raise ValueError("RRF k must be positive")
    parts = [r for r in rankings if r[0].size]
    if not parts:
        return empty()
    positions = np.concatenate([r[0] for r in parts])
    contrib = np.concatenate([1.0 / (k + np.arange(1, r[0].size + 1, dtype=np.float64)) for r in parts])
    unique, inverse = np.unique(positions, return_inverse=True)
    return sort_ranked(unique, np.bincount(inverse, weights=contrib, minlength=unique.size))


def combine_max(rankings: Sequence[Ranked]) -> Ranked:
    """Union of several ranked lists keeping each position's best score (used across query rewrites)."""
    parts = [r for r in rankings if r[0].size]
    if not parts:
        return empty()
    if len(parts) == 1:
        return parts[0]
    positions = np.concatenate([r[0] for r in parts])
    scores = np.concatenate([r[1] for r in parts])
    unique, inverse = np.unique(positions, return_inverse=True)
    best = np.full(unique.size, -np.inf)
    np.maximum.at(best, inverse, scores)
    return sort_ranked(unique, best)
