"""Heading-aware chunking with exact character offsets and a one-sentence overlap.

The cleaned document text is split into *segments*: Markdown heading lines and paragraphs (runs of non-blank lines).
Segments are packed into chunks of about :data:`TARGET_WORDS` words (roughly 180-260 tokens), never more than
:data:`HARD_MAX_WORDS`:

* a paragraph longer than the hard maximum is split on sentence boundaries;
* a heading starts a new chunk when the current chunk already has :data:`HEADING_BREAK_WORDS` words, so chunks
  rarely mix two sections, while short sections are not left as fragments;
* a chunk shorter than :data:`MIN_WORDS` is merged into the previous one when the result stays under the maximum;
* a chunk that continues the same section starts one sentence early (the last sentence of the previous chunk, when
  it is short enough), so a statement cut by a chunk boundary is still found whole.

Invariants (property-tested): chunks are in order, ``text[chunk.start:chunk.end] == chunk.text``, every character
that is not whitespace belongs to at least one chunk, and no chunk exceeds the hard maximum plus the overlap.
"""

from __future__ import annotations

import bisect
import re
from collections.abc import Sequence
from dataclasses import dataclass

from ..textproc.text import sentence_spans
from ..textproc.tokens import estimate_tokens

TARGET_WORDS = 165
HARD_MAX_WORDS = 230
HEADING_BREAK_WORDS = 70
MIN_WORDS = 35
MAX_HEADING_WORDS = 30
OVERLAP_MAX_WORDS = 40

_HEADING = re.compile(r"(#{1,6})[ \t]+(\S.*?)[ \t]*#*[ \t]*$")
_WORD = re.compile(r"\S+")


@dataclass(frozen=True)
class Chunk:
    """One passage of a document, located by exact character offsets into the cleaned text."""

    ord: int
    start: int
    end: int
    text: str
    page: int | None
    section: str | None
    n_words: int
    n_tokens: int


@dataclass
class _Segment:
    start: int
    end: int
    words: int
    level: int = 0  # heading level, 0 for body text
    title: str = ""


def _clean_title(title: str) -> str:
    return re.sub(r"[*_`]+", "", title).strip()


def _segments(text: str) -> list[_Segment]:
    """Heading lines and paragraphs, trimmed of surrounding whitespace."""
    segments: list[_Segment] = []
    para_start: int | None = None
    para_end = 0
    pos = 0
    n = len(text)

    def close_paragraph() -> None:
        nonlocal para_start
        if para_start is not None:
            segments.append(_Segment(para_start, para_end, len(text[para_start:para_end].split())))
            para_start = None

    while pos <= n:
        nl = text.find("\n", pos)
        line_end = n if nl == -1 else nl
        line = text[pos:line_end]
        stripped = line.strip()
        if not stripped:
            close_paragraph()
        else:
            lead = len(line) - len(line.lstrip())
            s, e = pos + lead, pos + len(line.rstrip())
            match = _HEADING.match(stripped)
            if match and len(match.group(2).split()) <= MAX_HEADING_WORDS:
                close_paragraph()
                segments.append(_Segment(s, e, len(stripped.split()), len(match.group(1)),
                                         _clean_title(match.group(2))))
            else:
                if para_start is None:
                    para_start = s
                para_end = e
        if nl == -1:
            break
        pos = nl + 1
    close_paragraph()
    return segments


def _word_windows(text: str, start: int, end: int, size: int) -> list[_Segment]:
    words = [(start + m.start(), start + m.end()) for m in _WORD.finditer(text[start:end])]
    groups = (words[i : i + size] for i in range(0, len(words), size))
    return [_Segment(group[0][0], group[-1][1], len(group)) for group in groups]


def _split_long(text: str, seg: _Segment) -> list[_Segment]:
    """Split an over-long paragraph into sentence groups of at most :data:`TARGET_WORDS` words."""
    pieces: list[_Segment] = []
    for s, e in sentence_spans(text, seg.start, seg.end):
        w = len(text[s:e].split())
        if w > TARGET_WORDS:
            pieces.extend(_word_windows(text, s, e, TARGET_WORDS))
        else:
            pieces.append(_Segment(s, e, w))
    groups: list[_Segment] = []
    for piece in pieces:
        if groups and groups[-1].words + piece.words <= TARGET_WORDS:
            groups[-1] = _Segment(groups[-1].start, piece.end, groups[-1].words + piece.words)
        else:
            groups.append(piece)
    return groups


def chunk_text(text: str, pages: Sequence[dict[str, int]] | None = None, *, overlap: bool = True) -> list[Chunk]:
    """Chunk cleaned ``text``; ``pages`` (``{"page", "start", "end"}``) assigns each chunk its first page."""
    segments: list[_Segment] = []
    for seg in _segments(text):
        if seg.level == 0 and seg.words > HARD_MAX_WORDS:
            segments.extend(_split_long(text, seg))
        else:
            segments.append(seg)

    page_starts = [p["start"] for p in pages] if pages else []
    page_numbers = [p["page"] for p in pages] if pages else []

    def page_of(offset: int) -> int | None:
        if not page_starts:
            return None
        i = bisect.bisect_right(page_starts, offset) - 1
        return page_numbers[max(i, 0)]

    spans: list[list[object]] = []  # [start, end, words, section, starts_with_heading]
    path: list[tuple[int, str]] = []
    cur: list[object] | None = None

    def section() -> str | None:
        return " › ".join(t for _, t in path) or None

    for seg in segments:
        if seg.level:
            if cur is not None and (int(cur[2]) >= HEADING_BREAK_WORDS or int(cur[2]) + seg.words > HARD_MAX_WORDS):
                spans.append(cur)
                cur = None
            while path and path[-1][0] >= seg.level:
                path.pop()
            path.append((seg.level, seg.title))
            if cur is None:
                cur = [seg.start, seg.end, seg.words, section(), True]
            else:
                cur[1], cur[2] = seg.end, int(cur[2]) + seg.words
            continue
        if cur is not None:
            words = int(cur[2])
            fits_target = words + seg.words <= TARGET_WORDS
            small_and_fits = words < TARGET_WORDS // 2 and words + seg.words <= HARD_MAX_WORDS
            if not (fits_target or small_and_fits):
                spans.append(cur)
                cur = None
        if cur is None:
            cur = [seg.start, seg.end, seg.words, section(), False]
        else:
            cur[1], cur[2] = seg.end, int(cur[2]) + seg.words
    if cur is not None:
        spans.append(cur)

    merged: list[list[object]] = []
    for span in spans:
        if merged and int(span[2]) < MIN_WORDS and int(merged[-1][2]) + int(span[2]) <= HARD_MAX_WORDS:
            merged[-1][1], merged[-1][2] = span[1], int(merged[-1][2]) + int(span[2])
        else:
            merged.append(span)
    if len(merged) >= 2 and int(merged[0][2]) < MIN_WORDS and int(merged[0][2]) + int(merged[1][2]) <= HARD_MAX_WORDS:
        first, second = merged[0], merged[1]
        merged[0:2] = [[first[0], second[1], int(first[2]) + int(second[2]), first[3], first[4]]]

    chunks: list[Chunk] = []
    previous_end: int | None = None
    previous_start = 0
    for i, (start, end, _words, sec, heading_start) in enumerate(merged):
        s, e = int(start), int(end)  # type: ignore[call-overload]
        if overlap and previous_end is not None and not heading_start:
            sentences = sentence_spans(text, previous_start, previous_end)
            if sentences:
                last_start, last_end = sentences[-1]
                last = text[last_start:last_end]
                if len(last.split()) <= OVERLAP_MAX_WORDS and not last.lstrip().startswith("#"):
                    s = last_start
        body = text[s:e]
        chunks.append(Chunk(ord=i, start=s, end=e, text=body, page=page_of(int(start)),  # type: ignore[call-overload]
                            section=sec if isinstance(sec, str) else None, n_words=len(body.split()),
                            n_tokens=estimate_tokens(body)))
        previous_start, previous_end = int(start), e  # type: ignore[call-overload]
    return chunks
