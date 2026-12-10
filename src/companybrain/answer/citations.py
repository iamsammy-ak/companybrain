"""Citations: numbering, the citation payload, and the checker that enforces "every sentence has a source".

A citation points at an exact character range of a document the caller can open (``char_start``/``char_end`` into
the document text, plus the passage it sits in), or, for facts that only exist as a structured record, at that
record. :class:`CitationBook` hands out the ``[n]`` numbers in order of first use and never numbers the same range
twice.

:func:`check` is applied to every answer, whoever composed it: each sentence must carry at least one ``[n]`` and
every ``[n]`` must exist. Uncited sentences are dropped (and counted); for model-written answers a failed check
makes the service fall back to the extractive answer.
"""

from __future__ import annotations

import re
from typing import Any

from ..documents.service import source_label
from ..knowledge.view import Records
from ..pipeline.classify import DOC_TYPES
from ..retrieval.index import SearchIndex
from ..textproc.text import sentence_spans

ABSTAIN = "I couldn't find this in the company knowledge you have access to."
EXCERPT_CHARS = 420
_MARKER = re.compile(r"\[(\d{1,3})\](?!\()")
_NUM_LIST = re.compile(r"\[\s*(\d{1,3}(?:\s*(?:,|;|&|and|-|–)\s*\d{1,3})+)\s*\]")
_LENTICULAR = re.compile(r"【\s*(\d+)[^】]*】")
PAGE_UNITS = {".pdf": "page", ".pptx": "slide", ".xlsx": "sheet"}


class CitationBook:
    def __init__(self, records: Records, index: SearchIndex) -> None:
        self.records = records
        self.index = index
        self.items: list[dict[str, Any]] = []
        self._keys: dict[tuple[Any, ...], int] = {}

    def _number(self, key: tuple[Any, ...], build: Any) -> int:
        if key in self._keys:
            return self._keys[key]
        item = build()
        item["n"] = len(self.items) + 1
        self.items.append(item)
        self._keys[key] = item["n"]
        return item["n"]

    def _chunk_for(self, document_id: str, start: int) -> dict[str, Any] | None:
        positions = self.index.by_document.get(document_id, [])
        for position in positions:
            chunk = self.index.chunks[position]
            if chunk["char_start"] <= start < chunk["char_end"]:
                return chunk
        return self.index.chunks[positions[-1]] if positions else None

    def span(self, document_id: str | None, start: int | None, end: int | None) -> int | None:
        """Cite ``[start, end)`` of a document. Returns ``None`` when the caller cannot see the document."""
        if not document_id or start is None or end is None or document_id not in self.index.docs:
            return None
        return self._number(("span", document_id, start, end), lambda: self._document_item(document_id, start, end))

    def passage(self, chunk: dict[str, Any], start: int | None = None, end: int | None = None) -> int | None:
        """Cite a passage, or a range inside it given as offsets into the document text."""
        s = chunk["char_start"] if start is None else start
        e = chunk["char_end"] if end is None else end
        return self.span(chunk["document_id"], s, e)

    def record(self, record_type: str, record_id: str, title: str, excerpt: str) -> int:
        """Cite a structured record (used when a fact has no document passage behind it)."""
        return self._number(("record", record_type, record_id, excerpt), lambda: {
            "kind": "record", "document_id": None, "title": title, "doc_type": record_type,
            "doc_type_label": record_type.replace("_", " ").capitalize() + " record", "department": "",
            "owner": None, "date": None, "version": None, "superseded": False, "superseded_by": None,
            "source": "record", "source_label": "Structured record", "simulated": False, "chunk_id": None,
            "page": None, "page_unit": None, "section": None, "excerpt": excerpt, "highlights": [],
            "quote": excerpt, "char_start": None, "char_end": None,
            "url": None, "record": {"type": record_type, "id": record_id, "title": title}})

    def _document_item(self, document_id: str, start: int, end: int) -> dict[str, Any]:
        doc = self.index.docs[document_id]
        chunk = self._chunk_for(document_id, start)
        text = chunk["text"] if chunk else ""
        offset = chunk["char_start"] if chunk else start
        local_start = max(0, min(len(text), start - offset))
        local_end = max(local_start, min(len(text), end - offset))
        quote = text[local_start:local_end] if text else ""
        if len(text) <= EXCERPT_CHARS:
            window_start, window_end = 0, len(text)
        else:
            pad = max(0, (EXCERPT_CHARS - (local_end - local_start)) // 2)
            window_start = max(0, local_start - pad)
            window_end = min(len(text), max(local_end + pad, window_start + EXCERPT_CHARS))
            while window_start > 0 and not text[window_start - 1].isspace():
                window_start -= 1
            while window_end < len(text) and not text[window_end].isspace():
                window_end += 1
        excerpt = text[window_start:window_end]
        highlights = [[local_start - window_start, min(local_end, window_end) - window_start]] \
            if local_end > local_start and local_start >= window_start else []
        if window_start > 0:
            excerpt = "…" + excerpt
            highlights = [[a + 1, b + 1] for a, b in highlights]
        if window_end < len(text):
            excerpt += "…"
        owner = self.records.person(doc.get("owner_id"))
        newer = self.index.docs.get(doc.get("superseded_by") or "")
        return {
            "kind": "document", "document_id": document_id, "title": doc["title"], "doc_type": doc["doc_type"],
            "doc_type_label": DOC_TYPES.get(doc["doc_type"], "Other"), "department": doc.get("department") or "",
            "owner": {"id": owner["id"], "name": owner["name"]} if owner else None,
            "date": doc.get("doc_date") or (doc.get("created_at") or "")[:10], "version": doc["version"],
            "superseded": doc.get("superseded_by") is not None,
            "superseded_by": {"id": newer["id"], "title": newer["title"]} if newer else None,
            "source": doc["source"], "source_label": source_label(doc["source"]),
            "simulated": bool(doc.get("simulated")), "chunk_id": chunk["id"] if chunk else None,
            "page": chunk.get("page") if chunk else None, "page_unit": PAGE_UNITS.get(doc.get("ext") or ""),
            "section": chunk.get("section") if chunk else None, "excerpt": excerpt, "highlights": highlights,
            "quote": quote, "char_start": start, "char_end": end,
            "url": f"/documents/{document_id}?start={start}&end={end}", "record": None}


def normalise_markers(text: str, n_max: int) -> str:
    """Rewrite ``[1, 2]``, ``[1-3]`` and ``【1】`` to ``[1][2]...`` and drop numbers outside ``1..n_max``."""
    text = _LENTICULAR.sub(lambda m: f"[{m.group(1)}]", text)

    def expand(match: re.Match[str]) -> str:
        numbers: list[int] = []
        for part in re.split(r"\s*(?:,|;|&|\band\b)\s*", match.group(1)):
            rng = re.fullmatch(r"(\d+)\s*[-–]\s*(\d+)", part)
            if rng and int(rng.group(1)) <= int(rng.group(2)) <= int(rng.group(1)) + 20:
                numbers.extend(range(int(rng.group(1)), int(rng.group(2)) + 1))
            elif part.isdigit():
                numbers.append(int(part))
        return "".join(f"[{n}]" for n in numbers)

    text = _NUM_LIST.sub(expand, text)
    return re.sub(r"[ \t]*\[(\d{1,3})\](?!\()", lambda m: m.group(0) if 1 <= int(m.group(1)) <= n_max else "", text)


def cited_numbers(text: str) -> list[int]:
    seen: dict[int, None] = {}
    for match in _MARKER.finditer(text):
        seen.setdefault(int(match.group(1)), None)
    return list(seen)


_LINE_PREFIX = re.compile(r"^\s*(?:[-*•]\s+|\d{1,2}[.)]\s+)?")
_CITED_PIECE = re.compile(r"(.*?)((?:[ \t]*\[\d{1,3}\](?!\())+)([.!?;,]?)", re.DOTALL)


def _check_line(line: str) -> tuple[str, int, list[str]]:
    """One line of an answer: ``(rebuilt line, cited sentences, dropped sentences)``.

    A group of markers cites the sentence that ends at it. Any sentence before that one in the same piece, and any
    text after the last marker, has no citation and is dropped."""
    if not line.strip() or line.lstrip().startswith("#"):
        return line, 0, []
    prefix = _LINE_PREFIX.match(line).group(0)  # type: ignore[union-attr]
    body = line[len(prefix):]
    kept: list[str] = []
    dropped: list[str] = []
    position = 0
    for match in _CITED_PIECE.finditer(body):
        piece, markers, stop = match.group(1), match.group(2).replace(" ", "").strip(), match.group(3)
        position = match.end()
        sentences = [piece[s:e] for s, e in sentence_spans(piece) if re.search(r"\w", piece[s:e])]
        if not sentences:
            if kept:  # markers that follow other markers ("[1] [2]") belong to the sentence already kept
                kept[-1] += markers + stop
            continue
        dropped += [s.strip() for s in sentences[:-1]]
        kept.append(f"{sentences[-1].strip()} {markers}{stop}")  # "... days [1]." keeps its full stop
    tail = body[position:]
    dropped += [tail[s:e].strip() for s, e in sentence_spans(tail) if re.search(r"\w", tail[s:e])]
    return (prefix + " ".join(kept)) if kept else "", len(kept), dropped


def check(text: str, n_citations: int) -> dict[str, Any]:
    """Enforce "every sentence has a citation". Returns the cleaned text and what was found.

    ``sentences`` counts the sentences of the answer, ``cited`` those that carry a valid ``[n]``; the texts of the
    others are listed in ``dropped`` and removed from ``text``."""
    text = normalise_markers(text, n_citations)
    lines: list[str] = []
    cited = 0
    dropped: list[str] = []
    for line in text.split("\n"):
        rebuilt, n, lost = _check_line(line)
        cited += n
        dropped += lost
        if rebuilt.strip() or not line.strip():
            lines.append(rebuilt)
    cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return {"text": cleaned, "sentences": cited + len(dropped), "cited": cited, "dropped": dropped,
            "numbers_used": cited_numbers(cleaned)}


