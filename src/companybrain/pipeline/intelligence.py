"""Document intelligence without a model: summary, keywords, decision sentences and important dates.

Everything here is extractive or rule-based, and every result carries offsets into the document text so the UI can
show where it came from:

* **Summary**: the lead sentence plus the highest-scoring sentences (term weight, title overlap, position), in
  document order. Sentences are quoted, never rewritten.
* **Keywords**: TF-IDF over stemmed terms against the company's indexed passages, shown in their most frequent
  surface form.
* **Decision sentences**: sentences that state a decision ("decided", "agreed", "approved", "will proceed with").
* **Important dates**: every explicit date with the sentence it appears in and a label from the nearby cue words
  (effective, expires, deadline, signed).

When a model is connected the pipeline may replace the summary with a generated one; the method used for each field
is stored next to it.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable
from datetime import date
from typing import Any

from ..textproc.text import STOPWORDS, content_terms, fold, light_stem, sentence_spans
from ..timeutil import find_dates

SUMMARY_SENTENCES = 3
SUMMARY_MAX_WORDS = 95
KEYWORD_COUNT = 10

DECISION_PATTERN = re.compile(
    r"\b(?:decided|decision(?:\s+was)?(?:\s+taken)?|agreed|approved|resolved|will proceed with|signed off|"
    r"has been selected|was selected|is selected|chosen|chose|go-ahead|is standardi[sz]ed|was rejected|"
    r"were rejected|rejected)\b", re.IGNORECASE)
_NOT_DECISION = re.compile(r"^\s*(?:#|-\s*\w[\w ]{0,30}:\s*[^;]*;)|\?\s*$")
_GENERIC = frozenset({
    "company", "document", "page", "section", "also", "new", "one", "two", "three", "use", "used", "using", "per",
    "within", "following", "including", "based", "must", "will", "can", "need", "make", "made", "work", "row",
    "rows", "column", "columns", "sheet", "slide", "date", "day", "days", "week", "month", "year", "eur", "team",
    "novatech", "solutions", "item", "items", "note", "notes", "yes", "total", "number", "first", "second",
    "january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
    "december", "said", "present", "makes", "place", "placed", "received", "yet", "part", "read", "live", "remains",
    "asked", "needs", "take", "takes", "given", "set", "sent", "send", "keep", "kept", "ready", "open", "still",
    "next", "last", "current", "currently", "already", "without", "every", "several", "least", "much", "many",
    "well", "speaker", "another", "about", "four", "five", "six", "seven", "eight", "nine", "ten",
    "want", "wants", "ask", "asks", "say", "says", "get", "gets", "put", "come", "comes", "goes", "done",
})
_WORD = re.compile(r"[^\W\d_][\w'’-]*", re.UNICODE)

_EFFECTIVE = re.compile(r"effective(?:\s+date)?(?:\s+(?:from|as of|on))?\s*:?\s*$|"
                        r"comes? into (?:force|effect)(?:\s+on)?\s*$|valid from\s*:?\s*$|"
                        r"commenc\w+(?:\s+(?:date|on))?\s*:?\s*$|in force (?:from|since)\s*$", re.IGNORECASE)
_EXPIRY = re.compile(r"(?:expir\w+|valid until|ends? on|terminat\w+ on|term ends|end date|runs? until|until)"
                     r"(?:\s+(?:date|on))?\s*:?\s*$", re.IGNORECASE)
_DATE_LABELS = [
    ("expiry", re.compile(r"(?:expir\w+|valid until|term ends|end date|runs until|ends)(?: on)?\s*:?\s*$",
                          re.IGNORECASE)),
    ("effective", re.compile(r"(?:effective(?: date)?(?: from| as of| on)?|into force on|takes effect on|valid from|"
                             r"commenc\w+ on)\s*:?\s*$", re.IGNORECASE)),
    ("deadline", re.compile(r"(?:\bby|due(?: on)?|deadline(?: of| is)?|no later than|until)\s*:?\s*$", re.IGNORECASE)),
    ("signed", re.compile(r"(?:signed on|dated|executed on|approved by [\w ]{3,40} on)\s*:?\s*$", re.IGNORECASE)),
    ("planned", re.compile(r"(?:scheduled for|planned for|takes place on|meeting on|starts? on|complete(?:d)?(?: on)?|"
                           r"go-live on)\s*:?\s*$", re.IGNORECASE)),
]
_HEADING_LINE = re.compile(r"^#{1,6}\s", re.MULTILINE)
_STRUCTURE_LINE = re.compile(r"^(?:Columns: |Speaker notes: )")


def header_end(text: str) -> int:
    """Where the body starts: after the title block (title, date, owner, attendees, agenda lines).

    The header is everything before the first section heading; when the text opens with its title as a heading,
    it is everything before the second heading. Texts without headings have no header."""
    headings = [m.start() for m in _HEADING_LINE.finditer(text)]
    if not headings:
        return 0
    if headings[0] <= 2:
        return headings[1] if len(headings) > 1 else 0
    return headings[0]


def _is_prose(sentence: str) -> bool:
    stripped = sentence.strip()
    if not stripped or stripped.startswith(("#", "|")) or _STRUCTURE_LINE.match(stripped):
        return False
    words = stripped.split()
    if len(words) < 6 or len(words) > 60:
        return False
    return not re.match(r"^(?:-\s*)?[\w /&().-]{1,40}:\s", stripped) or stripped.count(";") < 2


def _clean(sentence: str) -> str:
    return re.sub(r"^(?:[-*•]\s+|\d{1,2}[.)]\s+)", "", " ".join(sentence.split()))


def sentences_with_offsets(text: str) -> list[tuple[int, int, str]]:
    return [(s, e, text[s:e]) for s, e in sentence_spans(text)]


def summarise(text: str, title: str = "") -> dict[str, Any]:
    """An extractive summary: ``{"text", "sentences": [{"text", "start", "end"}], "method": "extractive"}``.

    Table-like documents with no prose get a structural description instead (method ``rules``).
    """
    body_start = header_end(text)
    sentences = [(s, e, t) for s, e, t in sentences_with_offsets(text) if s >= body_start and _is_prose(t)]
    if not sentences:
        return _structural_summary(text)
    term_counts: Counter[str] = Counter()
    per_sentence = []
    for _, _, sentence in sentences:
        terms = content_terms(sentence)
        per_sentence.append(terms)
        term_counts.update(terms)
    title_terms = content_terms(title)
    n = len(sentences)
    scored = []
    for i, terms in enumerate(per_sentence):
        if not terms:
            continue
        weight = sum(math.log1p(term_counts[t]) for t in terms) / math.sqrt(len(terms))
        overlap = len(terms & title_terms) / max(1, len(title_terms))
        position = 1.0 - (i / n) * 0.5
        scored.append((weight * position * (1.0 + overlap), i))
    lead = 0
    chosen = {lead}
    budget = SUMMARY_MAX_WORDS - len(sentences[lead][2].split())
    for _, i in sorted(scored, reverse=True):
        if len(chosen) >= SUMMARY_SENTENCES:
            break
        words = len(sentences[i][2].split())
        if i in chosen or words > budget:
            continue
        chosen.add(i)
        budget -= words
    picked = [sentences[i] for i in sorted(chosen)]
    return {"text": " ".join(_clean(t) for _, _, t in picked),
            "sentences": [{"text": _clean(t), "start": s, "end": e} for s, e, t in picked],
            "method": "extractive"}


def _structural_summary(text: str) -> dict[str, Any]:
    sheets = re.findall(r"^# Sheet: (.+)$", text, flags=re.MULTILINE)
    columns = re.findall(r"^Columns: (.+?)\. Rows: (\d+)\.$", text, flags=re.MULTILINE)
    slides = re.findall(r"^# Slide \d+: (.+)$", text, flags=re.MULTILINE)
    if columns:
        parts = []
        for i, (cols, rows) in enumerate(columns):
            label = f'Sheet "{sheets[i]}"' if i < len(sheets) else "Table"
            parts.append(f"{label}: {rows} rows with columns {cols}.")
        return {"text": " ".join(parts), "sentences": [], "method": "rules"}
    if slides:
        return {"text": "Slides: " + "; ".join(slides[:8]) + ".", "sentences": [], "method": "rules"}
    first = " ".join(text.split())[:240]
    return {"text": first, "sentences": [], "method": "rules"}


def keywords(text: str, title: str = "", *, idf: Callable[[str], float] | None = None,
             exclude: frozenset[str] = frozenset(), k: int = KEYWORD_COUNT) -> list[str]:
    """TF-IDF keywords in their most common surface form. ``idf`` maps a stemmed term to its inverse document
    frequency in the company index (omitted: plain term frequency)."""
    surface: dict[str, Counter[str]] = {}
    counts: Counter[str] = Counter()
    for match in _WORD.finditer(text):
        word = re.sub(r"['’]s$", "", match.group(0))
        lowered = fold(word)
        if lowered in STOPWORDS or lowered in _GENERIC or len(lowered) < 3 or lowered in exclude:
            continue
        stem = light_stem(lowered)
        counts[stem] += 1
        surface.setdefault(stem, Counter())[word if word.isupper() else word.lower()] += 1
    if not counts:
        return []
    title_stems = content_terms(title)
    scored = []
    for stem, tf in counts.items():
        if tf < 2 and stem not in title_stems:
            continue
        weight = (1.0 + math.log(tf)) * (idf(stem) if idf else 1.0)
        if stem in title_stems:
            weight *= 1.5
        scored.append((weight, stem))
    scored.sort(reverse=True)
    return [surface[stem].most_common(1)[0][0] for _, stem in scored[:k]]


def decision_sentences(text: str, limit: int = 12) -> list[dict[str, Any]]:
    """Sentences that state a decision, with offsets."""
    out = []
    for start, end, sentence in sentences_with_offsets(text):
        if len(sentence.split()) < 5 or _NOT_DECISION.search(sentence):
            continue
        if DECISION_PATTERN.search(sentence):
            out.append({"text": _clean(sentence), "start": start, "end": end})
            if len(out) >= limit:
                break
    return out


def _sentence_at(text: str, spans: list[tuple[int, int]], offset: int) -> tuple[int, int]:
    for s, e in spans:
        if s <= offset < e:
            return s, e
    return max(0, offset - 80), min(len(text), offset + 80)


def important_dates(text: str, limit: int = 14) -> list[dict[str, Any]]:
    """Explicit dates with the sentence around them and a label from nearby cue words."""
    spans = sentence_spans(text)
    seen: set[tuple[str, str]] = set()
    out = []
    for start, end, value in find_dates(text):
        s, e = _sentence_at(text, spans, start)
        sentence = _clean(text[s:e])
        before = text[max(s, start - 45):start]
        label = "date"
        for name, pattern in _DATE_LABELS:
            if pattern.search(before):
                label = name
                break
        key = (value.isoformat(), label)
        if key in seen:
            continue
        seen.add(key)
        out.append({"date": value.isoformat(), "label": label, "sentence": sentence[:300], "start": start,
                    "end": end})
        if len(out) >= limit:
            break
    return out


def key_dates(text: str) -> dict[str, str | None]:
    """The document's own date, effective date and expiry date, when the text states them."""
    doc_date: date | None = None
    effective: date | None = None
    expiry: date | None = None
    for start, _end, value in find_dates(text):
        before = text[max(0, start - 70):start]
        line_start = text.rfind("\n", 0, start) + 1
        prefix = text[line_start:start]
        if effective is None and _EFFECTIVE.search(before):
            effective = value
        elif expiry is None and _EXPIRY.search(before):
            expiry = value
        elif doc_date is None and start < 600 and re.match(r"^\s*(?:[-*]\s*)?(?:date|dated|issued|issue date|"
                                                         r"version date|last updated|prepared on)\s*:?\s*$",
                                                         prefix, flags=re.IGNORECASE):
            doc_date = value
    return {"doc_date": doc_date.isoformat() if doc_date else None,
            "effective_date": effective.isoformat() if effective else None,
            "expiry_date": expiry.isoformat() if expiry else None}
