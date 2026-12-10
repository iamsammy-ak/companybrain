"""Entity extraction without a model: a gazetteer built from the company's own records, plus patterns.

* **Gazetteer**: people, departments, projects, suppliers and customers are matched by name and alias. The longest
  match wins ("Alpine Retail Rollout" is the project, not the customer "Alpine Retail Group"). A first name or a
  surname on its own is linked only when it is unique in the directory and the full name also occurs in the same
  text, so "Novak" in a transcript resolves to Stefan Novak once he has been introduced.
* **Patterns**: calendar dates, money amounts, percentages and e-mail addresses.
* **Unlinked mentions**: capitalised phrases with a company suffix ("Hofer Transporte GmbH") and titled or
  speaker-label names that are not in the directory are kept as mentions without a record.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from typing import Any

from ..store import Store, Tx
from ..textproc.text import fold
from ..timeutil import find_dates

DEPARTMENT_SYNONYMS = {
    "Finance": ["finance", "accounting", "controlling"],
    "HR": ["hr", "human resources", "people team", "people & culture"],
    "Procurement": ["procurement", "purchasing", "sourcing"],
    "Engineering": ["engineering", "r&d", "development team"],
    "Sales": ["sales", "commercial team"],
    "Operations": ["operations", "ops", "logistics"],
}

_MONEY = re.compile(
    r"(?:(?:EUR|€)\s?\d[\d,.]*\d?(?:\s?(?:k|K|M|m|million|thousand|bn))?)|(?:\d[\d,.]*\d?\s?(?:k|K|M|million)?\s?"
    r"(?:EUR|euros?)\b)")
_PERCENT = re.compile(r"\b\d+(?:[.,]\d+)?\s?(?:%|percent\b|per cent\b)")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
_ORG_SUFFIX = (r"AG|GmbH|S\.p\.A\.|S\.r\.l\.|Ltd|Limited|B\.V\.|Lda|OÜ|Inc\.?|LLC|plc|AB|Sp\. z o\.o\.|Group|"
               r"Foundation|Partners|Network|Cooperative|Holdings|Associates")
_UNLINKED_ORG = re.compile(r"\b((?:[A-Z][\w&'’-]+\s+){1,4}(?:" + _ORG_SUFFIX + r"))(?=[\s,.;:)]|$)")
_TITLED_PERSON = re.compile(r"\b(?:Mr|Ms|Mrs|Dr|Prof)\.?\s+([A-Z][a-zà-ÿ'’-]+(?:\s+[A-Z][a-zà-ÿ'’-]+){0,2})")
_SPEAKER = re.compile(r"^([A-Z][a-zà-ÿ'’-]+(?: [A-Z][a-zà-ÿ'’-]+){1,2})(?: \([^)\n]{1,60}\))?:\s", re.MULTILINE)
NOT_A_SPEAKER = {"date", "time", "location", "chair", "attendees", "agenda", "decision", "action", "risk",
                 "follow-up", "participants", "present", "apologies", "note", "notes", "summary", "subject",
                 "next meeting", "owner", "topic", "purpose", "scope", "author", "prepared by", "status",
                 "action item", "speaker notes", "minutes by", "project lead", "executive sponsor", "version"}


@dataclass(frozen=True)
class Mention:
    start: int
    end: int
    text: str
    entity_id: str
    type: str


@dataclass
class _Entry:
    surface: str
    entity_id: str
    type: str
    exact_case: bool
    partial: bool = False  # a first name or surname on its own


def _variants(name: str) -> list[str]:
    out = [name]
    folded = "".join(ch for ch in unicodedata.normalize("NFKD", name) if not unicodedata.combining(ch))
    if folded != name:
        out.append(folded)
    return out


class Gazetteer:
    """Names and aliases of one company's records, compiled for matching in documents and questions."""

    def __init__(self, entries: list[_Entry]) -> None:
        self.entries = entries
        self._doc = self._compile(entries, query=False)
        self._query = self._compile(entries, query=True)

    @staticmethod
    def _compile(entries: list[_Entry], *, query: bool) -> list[tuple[re.Pattern[str], dict[str, list[_Entry]], bool]]:
        """Two patterns: case-sensitive surfaces and case-insensitive ones (everything, for questions)."""
        groups: dict[bool, dict[str, list[_Entry]]] = {True: {}, False: {}}
        for entry in entries:
            sensitive = entry.exact_case and not query
            key = entry.surface if sensitive else fold(entry.surface)
            groups[sensitive].setdefault(key, []).append(entry)
        compiled: list[tuple[re.Pattern[str], dict[str, list[_Entry]], bool]] = []
        for sensitive, table in groups.items():
            if not table:
                continue
            surfaces = sorted(table, key=len, reverse=True)
            pattern = re.compile(r"(?<![\w])(?:" + "|".join(re.escape(s) for s in surfaces) + r")(?![\w])",
                                 0 if sensitive else re.IGNORECASE)
            compiled.append((pattern, table, sensitive))
        return compiled

    def find(self, text: str, *, query: bool = False) -> list[Mention]:
        """Non-overlapping mentions in text order; the longest surface wins an overlap."""
        candidates: list[tuple[int, int, _Entry]] = []
        folded = fold(text)
        haystack_folded = folded if len(folded) == len(text) else None
        for pattern, table, sensitive in (self._query if query else self._doc):
            source = text if sensitive or haystack_folded is None else haystack_folded
            for match in pattern.finditer(source):
                key = match.group(0) if sensitive else fold(match.group(0))
                for entry in table.get(key, []):
                    candidates.append((match.start(), match.end(), entry))
        full_seen = {c[2].entity_id for c in candidates if not c[2].partial}
        owners: dict[tuple[int, int], set[str]] = {}
        for start, end, entry in candidates:
            owners.setdefault((start, end), set()).add(entry.entity_id)
        kept: list[tuple[int, int, _Entry]] = []
        seen_spans: set[tuple[int, int]] = set()
        for start, end, entry in candidates:
            if len(owners[(start, end)]) > 1 or (start, end) in seen_spans:
                continue  # ambiguous (the same words name two records) or already taken by a variant
            if entry.partial and not query and entry.entity_id not in full_seen:
                continue
            seen_spans.add((start, end))
            kept.append((start, end, entry))
        kept.sort(key=lambda c: (-(c[1] - c[0]), c[0], c[2].partial))
        taken: list[tuple[int, int]] = []
        out: list[Mention] = []
        for start, end, entry in kept:
            if any(start < e and end > s for s, e in taken):
                continue
            taken.append((start, end))
            out.append(Mention(start, end, text[start:end], entry.entity_id, entry.type))
        out.sort(key=lambda m: m.start)
        return out


def build_gazetteer(store: Store | Tx, company_id: str) -> Gazetteer:
    entries: list[_Entry] = []
    people = store.all("SELECT id, name FROM employees WHERE company_id = ? AND active = 1", (company_id,))
    firsts = Counter(p["name"].split()[0] for p in people if p["name"].split())
    lasts = Counter(p["name"].split()[-1] for p in people if len(p["name"].split()) > 1)
    for person in people:
        eid = f"employee:{person['id']}"
        for variant in _variants(person["name"]):
            entries.append(_Entry(variant, eid, "employee", exact_case=False))
        parts = person["name"].split()
        if len(parts) > 1:
            if firsts[parts[0]] == 1 and len(parts[0]) >= 3:
                for variant in _variants(parts[0]):
                    entries.append(_Entry(variant, eid, "employee", exact_case=True, partial=True))
            if lasts[parts[-1]] == 1 and len(parts[-1]) >= 4:
                for variant in _variants(parts[-1]):
                    entries.append(_Entry(variant, eid, "employee", exact_case=True, partial=True))
    for dept in store.all("SELECT id, name FROM departments WHERE company_id = ?", (company_id,)):
        eid = f"department:{dept['id']}"
        entries.append(_Entry(dept["name"], eid, "department", exact_case=True))
        for synonym in DEPARTMENT_SYNONYMS.get(dept["name"], []):
            if " " in synonym:
                entries.append(_Entry(synonym, eid, "department", exact_case=False))
    for table, kind in (("projects", "project"), ("suppliers", "supplier"), ("customers", "customer")):
        for row in store.all(f"SELECT id, name, aliases FROM {table} WHERE company_id = ?", (company_id,)):
            eid = f"{kind}:{row['id']}"
            for name in [row["name"], *(row.get("aliases") or [])]:
                for variant in _variants(name):
                    entries.append(_Entry(variant, eid, kind, exact_case=" " not in variant.strip()))
    return Gazetteer(entries)


def query_departments(question: str) -> list[str]:
    """Department names referred to in a question (names and everyday synonyms, case-insensitive)."""
    lowered = " " + fold(question) + " "
    found = []
    for name, synonyms in DEPARTMENT_SYNONYMS.items():
        if any(re.search(r"(?<![\w])" + re.escape(s) + r"(?![\w])", lowered) for s in [name.lower(), *synonyms]):
            found.append(name)
    return found


def extract_patterns(text: str) -> dict[str, list[dict[str, Any]]]:
    """Dates, money amounts, percentages and e-mail addresses with their offsets."""
    dates = [{"start": s, "end": e, "text": text[s:e], "date": d.isoformat()} for s, e, d in find_dates(text)]
    money = [{"start": m.start(), "end": m.end(), "text": m.group(0).strip()} for m in _MONEY.finditer(text)]
    percents = [{"start": m.start(), "end": m.end(), "text": m.group(0)} for m in _PERCENT.finditer(text)]
    emails = [{"start": m.start(), "end": m.end(), "text": m.group(0)} for m in _EMAIL.finditer(text)]
    return {"dates": dates, "money": money, "percentages": percents, "emails": emails}


def unlinked_mentions(text: str, linked: list[Mention]) -> list[dict[str, Any]]:
    """Organisations and people named in the text that match no record."""
    spans = [(m.start, m.end) for m in linked]

    def free(start: int, end: int) -> bool:
        return not any(start < e and end > s for s, e in spans)

    counts: Counter[tuple[str, str]] = Counter()
    for match in _UNLINKED_ORG.finditer(text):
        name = " ".join(match.group(1).split())
        if free(match.start(1), match.end(1)) and len(name) <= 60:
            counts[("organisation", name)] += 1
    for pattern in (_TITLED_PERSON, _SPEAKER):
        for match in pattern.finditer(text):
            name = " ".join(match.group(1).split())
            if name.lower() in NOT_A_SPEAKER or name.split()[0].lower() in NOT_A_SPEAKER:
                continue
            if free(match.start(1), match.end(1)):
                counts[("person", name)] += 1
    return [{"kind": kind, "text": name, "n": n} for (kind, name), n in counts.most_common(20)]
