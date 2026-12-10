"""Text analysis shared by BM25, entity extraction, the citation checker and extractive answers.

* :func:`tokenize`: NFKD accent folding, lower-casing, split on non-alphanumerics, English stopword removal and
  a conservative *light* stemmer (plurals, ``-ed``/``-ing``, trailing ``e``), so ``cells``/``cell`` and
  ``increased``/``increase`` meet while ``activation``/``activate`` stay apart.
* :func:`sentence_spans`: sentence boundaries with exact character offsets.
* :func:`shingles` / :func:`jaccard` / :func:`containment`: near-duplicate detection on word 3-grams.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from functools import lru_cache

STOPWORDS: frozenset[str] = frozenset(
    """
    a about above after again against all am an and any are as at be because been before being below between both
    but by can could did do does doing down during each few for from further had has have having he her here hers
    herself him himself his how i if in into is it its itself just me more most my myself no nor not of off on once
    only or other our ours ourselves out over own same she should so some such than that the their theirs them
    themselves then there these they this those through to too under until up very was we were what when where which
    while who whom why will with would you your yours yourself yourselves also may might must shall
    """.split()
)
QUESTION_WORDS = frozenset({"what", "when", "where", "which", "who", "whom", "whose", "why", "how"})

_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
_VOWELS = frozenset("aeiouy")
_NO_UNDOUBLE = frozenset("lsz")


def _has_vowel(stem: str) -> bool:
    return any(ch in _VOWELS for ch in stem)


def _undouble(stem: str) -> str:
    if len(stem) >= 2 and stem[-1] == stem[-2] and stem[-1] not in _VOWELS and stem[-1] not in _NO_UNDOUBLE:
        return stem[:-1]
    return stem


@lru_cache(maxsize=200_000)
def light_stem(word: str) -> str:
    """Conservative English suffix stripping; short words and words with digits are returned unchanged."""
    if len(word) <= 3 or not word.isalpha() or not word.isascii():
        return word
    if word.endswith("ies") and len(word) > 4 and word[-4] not in "ae":
        word = word[:-3] + "y"
    elif word.endswith("sses"):
        word = word[:-2]
    elif word.endswith(("ches", "shes", "xes", "zes")):
        word = word[:-2]
    elif word.endswith("s") and not word.endswith(("ss", "us", "is")):
        word = word[:-1]
    if word.endswith("ied") and len(word) > 4:
        word = word[:-3] + "y"
    elif word.endswith("eed"):
        pass
    elif word.endswith("ing") and len(word) - 3 >= 3 and _has_vowel(word[:-3]):
        word = _undouble(word[:-3])
    elif word.endswith("ed") and len(word) - 2 >= 3 and _has_vowel(word[:-2]):
        word = _undouble(word[:-2])
    if word.endswith("e") and len(word) > 4:
        word = word[:-1]
    return word


def fold(text: str) -> str:
    """Accent folding (NFKD without combining marks) and lower-casing."""
    if text.isascii():
        return text.lower()
    return "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch)).lower()


def tokenize(text: str, *, stem: bool = True, stopwords: bool = True) -> list[str]:
    """Search tokens of ``text`` (the analysis BM25 uses for both documents and queries)."""
    tokens = _TOKEN.findall(fold(text))
    if stopwords:
        tokens = [t for t in tokens if t not in STOPWORDS]
    if stem:
        tokens = [light_stem(t) for t in tokens]
    return tokens


def content_terms(text: str) -> set[str]:
    """Distinct stemmed content words (no stopwords, no question words, no single characters)."""
    return {light_stem(t) for t in _TOKEN.findall(fold(text))
            if t not in STOPWORDS and t not in QUESTION_WORDS and (len(t) > 1 or t.isdigit())}


def overlap(query_terms: Iterable[str], text_terms: Iterable[str]) -> float:
    """Share of distinct ``query_terms`` present in ``text_terms`` (0 when there are no query terms)."""
    query = set(query_terms)
    if not query:
        return 0.0
    return len(query & set(text_terms)) / len(query)


# A boundary is terminal punctuation (plus any closing quotes/brackets, which stay with the sentence) and
# whitespace, before an upper-case letter, digit, opening quote/bracket or list marker. Abbreviations are protected.
_BOUNDARY = re.compile(r"(?<=[.!?。！？])([\"'”’)\]]*)(\s+)(?=[\"'“‘(\[A-Z0-9•*#-]|[^\x00-\x7F])")
_ABBREV = re.compile(
    r"\b(?:e\.g|i\.e|etc|vs|approx|no|fig|figs|eq|al|dr|mr|mrs|ms|prof|st|jr|sr|inc|ltd|co|corp|sec|ch|vol|pp|cf|"
    r"s\.p\.a|s\.r\.l|b\.v|o\.o|sp|incl|excl|ref|nr)\.$",
    re.IGNORECASE,
)
_BLOCK_START = re.compile(r"[ \t]*(?:[-*•]|\d+[.)]|#{1,6})\s")
_HEADING_LINE = re.compile(r"[ \t]*#{1,6}\s")


def _blocks(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """Line groups that sentences never cross: split at blank lines, list items and Markdown headings."""
    blocks: list[tuple[int, int]] = []
    b_start: int | None = None
    prev_heading = False
    pos = start
    while pos < end:
        nl = text.find("\n", pos, end)
        line_end = end if nl == -1 else nl
        line = text[pos:line_end]
        if not line.strip():
            if b_start is not None:
                blocks.append((b_start, pos))
                b_start = None
        else:
            if b_start is not None and (prev_heading or _BLOCK_START.match(line)):
                blocks.append((b_start, pos))
                b_start = None
            if b_start is None:
                b_start = pos
            prev_heading = bool(_HEADING_LINE.match(line))
        pos = line_end + 1
    if b_start is not None:
        blocks.append((b_start, end))
    return blocks


def sentence_spans(text: str, start: int = 0, end: int | None = None) -> list[tuple[int, int]]:
    """``(start, end)`` offsets of the sentences in ``text[start:end]``, trimmed of surrounding whitespace.

    Blank lines, list items and Markdown headings also end a sentence. A heading line is one span, numbering
    included ("## 2. Payment terms" is not split after "2.").
    """
    end = len(text) if end is None else end
    spans: list[tuple[int, int]] = []
    for b_start, b_end in _blocks(text, start, end):
        piece = text[b_start:b_end]
        if _HEADING_LINE.match(piece):
            spans.append((b_start, b_end))
            continue
        cursor = 0
        for match in _BOUNDARY.finditer(piece):
            candidate = piece[cursor:match.start(2)]
            if _ABBREV.search(candidate.rstrip("\"'”’)]")):
                continue
            spans.append((b_start + cursor, b_start + match.start(2)))
            cursor = match.end()
        spans.append((b_start + cursor, b_end))
    out = []
    for s, e in spans:
        while s < e and text[s].isspace():
            s += 1
        while e > s and text[e - 1].isspace():
            e -= 1
        if e > s:
            out.append((s, e))
    return out


def split_sentences(text: str) -> list[str]:
    """Sentences of ``text`` (see :func:`sentence_spans`)."""
    return [text[s:e] for s, e in sentence_spans(text)]


def words(text: str) -> list[str]:
    """Lower-case word tokens with stopwords kept (for shingles)."""
    return _TOKEN.findall(fold(text))


def shingles(text: str, size: int = 3) -> frozenset[tuple[str, ...]]:
    """Word ``size``-grams of ``text``; a text shorter than ``size`` words is one shingle."""
    tokens = words(text)
    if not tokens:
        return frozenset()
    if len(tokens) < size:
        return frozenset({tuple(tokens)})
    return frozenset(zip(*(tokens[i:] for i in range(size)), strict=False))


def jaccard(a: frozenset, b: frozenset) -> float:
    """|A ∩ B| / |A ∪ B|; two empty sets count as identical."""
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    shared = len(a & b)
    return shared / (len(a) + len(b) - shared)


def containment(part: frozenset, whole: frozenset) -> float:
    """|part ∩ whole| / |part|: how much of ``part`` is already covered by ``whole``."""
    if not part:
        return 1.0
    return len(part & whole) / len(part)


def is_near_duplicate(a: frozenset, b: frozenset, threshold: float = 0.8, contained: float = 0.9) -> bool:
    """Near-duplicate test used when packing a context: high Jaccard, or one text mostly inside the other."""
    if not a or not b:
        return False
    return jaccard(a, b) >= threshold or containment(a, b) >= contained or containment(b, a) >= contained
