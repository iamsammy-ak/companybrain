"""Meeting intelligence: turn a transcript or a set of notes into a structured meeting report.

Rule-based, so every item points at the exact text it came from (``start``/``end`` offsets into the document):

* **participants**: the ``Attendees:`` / ``Participants:`` / ``Present:`` line and the speaker labels
  (``Name:`` or ``Name (Dept):`` at the start of a line), matched against the directory;
* **topics**: the numbered ``Agenda`` list, else the section headings;
* **decisions**: explicit ``Decision:`` lines when the notes use them, otherwise sentences that state a decision
  ("we agreed", "approved", "will proceed with");
* **action items**: ``Action:`` lines and ``- [ ]`` checkboxes, otherwise "X will ... by <date>" sentences, with
  the owner and the deadline when they can be read;
* **risks** and **follow-ups**: explicit ``Risk:`` / ``Follow-up:`` lines, otherwise cue-word sentences.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from ..textproc.text import sentence_spans
from ..timeutil import find_dates
from .entities import NOT_A_SPEAKER, Gazetteer
from .intelligence import DECISION_PATTERN

_HEADER = re.compile(r"^(Date|Time|Location|Chair|Chaired by|Attendees|Participants|Present|Apologies|"
                     r"Minutes by|Next meeting)\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
_TITLE = re.compile(r"^#\s+(.+)$", re.MULTILINE)
_SECTION = re.compile(r"^#{2,4}\s+(?:\d{1,2}[.)]\s*)?(.+)$", re.MULTILINE)
_AGENDA_ITEM = re.compile(r"^\s*(?:\d{1,2}[.)]|[-*•])\s+(.+)$")
_SPEAKER_LINE = re.compile(r"^([A-Z][a-zà-ÿ'’-]+(?: [A-Z][a-zà-ÿ'’-]+){0,2})(?: \(([^)\n]{1,60})\))?:\s+(\S.*)$",
                           re.MULTILINE)
_DECISION_LINE = re.compile(r"^\s*(?:[-*]\s*)?(?:Decision|Decided|Resolution|Agreed)\s*(?:\d{1,2})?\s*[:\-–]\s+(.+)$",
                            re.IGNORECASE | re.MULTILINE)
_ACTION_LINE = re.compile(r"^\s*(?:[-*]\s*)?(?:Action item|Action|AI)\s*(?:\d{1,2})?\s*[:\-–]\s+(.+)$|"
                          r"^\s*[-*]\s*\[ \]\s+(.+)$", re.IGNORECASE | re.MULTILINE)
_RISK_LINE = re.compile(r"^\s*(?:[-*]\s*)?Risks?\s*[:\-–]\s+(.+)$", re.IGNORECASE | re.MULTILINE)
_FOLLOW_LINE = re.compile(r"^\s*(?:[-*]\s*)?(?:Follow-up|Follow up|Next steps?)\s*[:\-–]\s+(.+)$",
                          re.IGNORECASE | re.MULTILINE)
_OWNER_TAG = re.compile(r"\(?\b[Oo]wner\s*:\s*([A-Z][\w'’-]+(?: [A-Z][\w'’-]+){0,2})\)?")
_NO_OWNER = re.compile(r"no owner|owner (?:to be|still to be|not yet) (?:assigned|agreed|named)|without an owner|"
                       r"owner\s*:\s*(?:tbd|none|unassigned|open)", re.IGNORECASE)
_OWNER_VERB = re.compile(r"^([A-Z][a-zà-ÿ'’-]+(?: [A-Z][a-zà-ÿ'’-]+){0,2})(?: and [A-Z][a-zà-ÿ'’-]+"
                         r"(?: [A-Z][a-zà-ÿ'’-]+){0,2})? (?:to|will|shall|should|must)\s+(.+)$")
_WILL_BY = re.compile(r"\b([A-Z][a-zà-ÿ'’-]+(?: [A-Z][a-zà-ÿ'’-]+)?) will\b.{5,160}?\bby\b", re.DOTALL)
_RISK_CUE = re.compile(r"\b(?:risk|at risk|exposure|concern(?:ed)?|jeopard\w+|threat)\b", re.IGNORECASE)
_FOLLOW_CUE = re.compile(r"\b(?:follow[- ]up|revisit|come back to|next meeting|report back)\b", re.IGNORECASE)


@dataclass
class MeetingExtraction:
    title: str = ""
    date: str | None = None
    chair: dict[str, Any] | None = None
    participants: list[dict[str, Any]] = field(default_factory=list)
    topics: list[dict[str, Any]] = field(default_factory=list)
    decisions: list[dict[str, Any]] = field(default_factory=list)
    action_items: list[dict[str, Any]] = field(default_factory=list)
    risks: list[dict[str, Any]] = field(default_factory=list)
    follow_ups: list[dict[str, Any]] = field(default_factory=list)
    methods: dict[str, str] = field(default_factory=dict)


def _employee_id(entity_id: str | None) -> str | None:
    return entity_id.split(":", 1)[1] if entity_id and entity_id.startswith("employee:") else None


def _resolve_person(name: str, gazetteer: Gazetteer) -> str | None:
    """The employee id for a name as written in the notes (full name, or a unique first name or surname)."""
    for mention in gazetteer.find(name, query=True):
        if mention.type == "employee":
            return _employee_id(mention.entity_id)
    return None


def _strip_label(sentence: str) -> str:
    """Drop a leading speaker label or list marker from a quoted line."""
    sentence = re.sub(r"^\s*(?:[-*•]\s+|\d{1,2}[.)]\s+)", "", sentence.strip())
    match = _SPEAKER_LINE.match(sentence)
    if match and match.group(1).lower() not in NOT_A_SPEAKER:
        return match.group(3).strip()
    return sentence


def _deadline(text: str, base: int) -> tuple[str | None, int | None]:
    dates = find_dates(text)
    if not dates:
        return None, None
    start, _end, value = dates[-1]
    return value.isoformat(), base + start


def _parse_action(body: str, start: int, end: int, gazetteer: Gazetteer) -> dict[str, Any]:
    text = body.strip().rstrip(".").strip()
    owner_name, task = "", text
    tag = _OWNER_TAG.search(text)
    verb = _OWNER_VERB.match(text)
    if tag:
        owner_name = tag.group(1)
        task = (text[:tag.start()] + text[tag.end():]).strip(" ;,()-")
    elif verb:
        owner_name, task = verb.group(1), verb.group(2)
    deadline, _ = _deadline(text, start)
    task = re.sub(r"\s*\(?(?:due|by|deadline)[:\s]+(?:\d{1,2}\s+\w+\s+\d{4}|\d{4}-\d{2}-\d{2})\)?\s*$", "", task,
                  flags=re.IGNORECASE).strip(" ;,.-")
    owner_id = _resolve_person(owner_name, gazetteer) if owner_name else None
    if task:
        task = task[0].upper() + task[1:]
    return {"text": task or text, "owner_id": owner_id, "owner_name": owner_name, "deadline": deadline,
            "excerpt": body.strip(), "start": start, "end": end}


def _decision_title(text: str) -> str:
    """A short title for a decision: its first clause, without a trailing owner remark."""
    clause = re.split(r"(?<=[a-z0-9)])[.;](?:\s|$)", text.strip(), maxsplit=1)[0]
    clause = re.sub(r"^(?:the (?:meeting|committee|group|team) |we |it was )?(?:has |have )?"
                    r"(?:decided|agreed|approved|resolved)(?: that| to)?\s+", "", clause, flags=re.IGNORECASE)
    clause = clause.strip(" .;:")
    if len(clause) > 110:
        clause = clause[:107].rsplit(" ", 1)[0] + "..."
    return clause[:1].upper() + clause[1:] if clause else text[:80]


def extract_meeting(text: str, gazetteer: Gazetteer, *, fallback_title: str = "",
                    fallback_date: date | None = None) -> MeetingExtraction:
    """Structure a transcript or notes. Offsets index into ``text``."""
    out = MeetingExtraction()
    title = _TITLE.search(text)
    out.title = title.group(1).strip() if title else fallback_title

    headers: dict[str, tuple[str, int]] = {}
    for match in _HEADER.finditer(text[:3000]):
        headers.setdefault(match.group(1).lower(), (match.group(2).strip(), match.start(2)))
    if "date" in headers:
        found = find_dates(headers["date"][0])
        if found:
            out.date = found[0][2].isoformat()
    if out.date is None:
        early = find_dates(text[:600])
        out.date = early[0][2].isoformat() if early else (fallback_date.isoformat() if fallback_date else None)

    # ------------------------------------------------------------------ participants
    people: dict[str, dict[str, Any]] = {}

    def add_person(name: str, source: str, offset: int, note: str = "") -> None:
        name = " ".join(name.split())
        if not name or name.lower() in NOT_A_SPEAKER:
            return
        employee_id = _resolve_person(name, gazetteer)
        key = employee_id or name.lower()
        entry = people.setdefault(key, {"employee_id": employee_id, "name": name, "sources": [], "note": note,
                                        "start": offset})
        if source not in entry["sources"]:
            entry["sources"].append(source)
        if note and not entry["note"]:
            entry["note"] = note

    for label in ("attendees", "participants", "present"):
        if label in headers:
            value, offset = headers[label]
            cursor = 0
            for part in re.split(r",(?![^(]*\))|;", value):
                name = re.sub(r"\([^)]*\)", "", part).strip(" .")
                bracket = re.search(r"\(([^)]*)\)", part)
                add_person(name, "attendee list", offset + max(0, value.find(part.strip(), cursor)),
                           bracket.group(1) if bracket else "")
                cursor += len(part)
    for label in ("chair", "chaired by"):
        if label in headers:
            name = re.sub(r"\([^)]*\)", "", headers[label][0]).strip(" .")
            add_person(name, "chair", headers[label][1])
            out.chair = {"employee_id": _resolve_person(name, gazetteer), "name": name}
    for match in _SPEAKER_LINE.finditer(text):
        speaker = match.group(1)
        if speaker.lower() in NOT_A_SPEAKER or speaker.split()[0].lower() in NOT_A_SPEAKER:
            continue
        if " " not in speaker and _resolve_person(speaker, gazetteer) is None:
            continue  # a single capitalised word before a colon is a label, not a person, unless the directory knows it
        add_person(speaker, "speaker", match.start(1), match.group(2) or "")
    if out.chair is None:
        for person in people.values():
            if "chair" in (person.get("note") or "").lower():
                out.chair = {"employee_id": person["employee_id"], "name": person["name"]}
                break
    out.participants = [{"employee_id": p["employee_id"], "name": p["name"], "matched": p["employee_id"] is not None,
                         "sources": p["sources"], "note": p["note"]} for p in people.values()]
    out.methods["participants"] = "rules: attendee line and speaker labels matched to the directory"

    # ------------------------------------------------------------------ topics
    agenda = re.search(r"^Agenda\s*:?\s*$", text, flags=re.IGNORECASE | re.MULTILINE)
    if agenda:
        pos = agenda.end() + 1
        for line in text[pos:pos + 2000].split("\n"):
            item = _AGENDA_ITEM.match(line)
            if item:
                start = pos + line.find(item.group(1))
                out.topics.append({"title": item.group(1).strip(" ."), "start": start,
                                   "end": start + len(item.group(1))})
            elif line.strip() and out.topics:
                break
            pos += len(line) + 1
        out.methods["topics"] = "rules: agenda list"
    if not out.topics:
        for match in _SECTION.finditer(text):
            out.topics.append({"title": match.group(1).strip(), "start": match.start(1), "end": match.end(1)})
        out.methods["topics"] = "rules: section headings"

    # ------------------------------------------------------------------ decisions
    explicit = list(_DECISION_LINE.finditer(text))
    if explicit:
        for match in explicit:
            body = match.group(1).strip()
            owner_tag = _OWNER_TAG.search(body)
            owner_name = owner_tag.group(1) if owner_tag and not _NO_OWNER.search(body) else ""
            out.decisions.append({
                "title": _decision_title(body), "text": body, "start": match.start(1), "end": match.end(1),
                "owner_id": _resolve_person(owner_name, gazetteer) if owner_name else None,
                "owner_name": owner_name, "no_owner_stated": bool(_NO_OWNER.search(body))})
        out.methods["decisions"] = "rules: explicit Decision lines"
    else:
        for start, end in sentence_spans(text):
            sentence = text[start:end]
            body = _strip_label(sentence)
            if len(body.split()) < 5 or body.rstrip().endswith("?") or sentence.lstrip().startswith("#"):
                continue
            if _ACTION_LINE.match(sentence) or not DECISION_PATTERN.search(body):
                continue
            out.decisions.append({"title": _decision_title(body), "text": body, "start": start, "end": end,
                                  "owner_id": None, "owner_name": "", "no_owner_stated": False})
        out.methods["decisions"] = "rules: decision phrases in sentences"

    # ------------------------------------------------------------------ action items
    explicit_actions = list(_ACTION_LINE.finditer(text))
    if explicit_actions:
        for match in explicit_actions:
            group = 1 if match.group(1) else 2
            out.action_items.append(_parse_action(match.group(group), match.start(group), match.end(group),
                                                  gazetteer))
        out.methods["action_items"] = "rules: explicit Action lines"
    else:
        for start, end in sentence_spans(text):
            body = _strip_label(text[start:end])
            match = _WILL_BY.search(body)
            if not match or not find_dates(body):
                continue
            owner_id = _resolve_person(match.group(1), gazetteer)
            if owner_id is None:
                continue
            deadline, _ = _deadline(body, start)
            task = body[match.end(1):].strip()
            task = re.sub(r"^will\s+", "", task)
            out.action_items.append({"text": task[:1].upper() + task[1:], "owner_id": owner_id,
                                     "owner_name": match.group(1), "deadline": deadline, "excerpt": body,
                                     "start": start, "end": end})
        out.methods["action_items"] = "rules: \"<person> will ... by <date>\" sentences"

    # ------------------------------------------------------------------ risks and follow-ups
    for pattern, cue, target, name in ((_RISK_LINE, _RISK_CUE, out.risks, "risks"),
                                       (_FOLLOW_LINE, _FOLLOW_CUE, out.follow_ups, "follow_ups")):
        lines = list(pattern.finditer(text))
        if lines:
            for match in lines:
                target.append({"text": match.group(1).strip(), "start": match.start(1), "end": match.end(1)})
            out.methods[name] = "rules: explicit lines"
        else:
            for start, end in sentence_spans(text):
                body = _strip_label(text[start:end])
                if len(body.split()) >= 6 and cue.search(body) and not text[start:end].lstrip().startswith("#"):
                    target.append({"text": body, "start": start, "end": end})
            del target[8:]
            out.methods[name] = "rules: cue words in sentences"
    if "next meeting" in headers:
        value, offset = headers["next meeting"]
        out.follow_ups.append({"text": f"Next meeting: {value}", "start": offset, "end": offset + len(value)})
    return out


def topic_excerpts(text: str, topics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """For each topic, the heading of its section in the body (when the notes have one), so a topic links to the
    discussion and not only to the agenda line."""
    sections = [(m.start(), m.end(), m.group(1).strip()) for m in _SECTION.finditer(text)]
    out = []
    for topic in topics:
        best = None
        key = topic["title"].lower()
        for i, (s, _e, heading) in enumerate(sections):
            lowered = heading.lower()
            if key in lowered or lowered in key:
                stop = sections[i + 1][0] if i + 1 < len(sections) else len(text)
                best = (s, stop)
                break
        out.append({**topic, "section_start": best[0] if best else None, "section_end": best[1] if best else None})
    return out
