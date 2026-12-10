"""Insight detectors.

Each detector reads actual records and returns findings with the evidence that produced them: the documents, the
quoted sentences with their offsets, and the records involved. Nothing is inferred beyond what the evidence shows,
and a finding without evidence is never emitted.

A finding's ``document_ids`` lists every document its evidence comes from; the service only shows a finding to
users who can open all of them.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

from ..textproc.text import sentence_spans
from ..timeutil import long_date, parse_day

if TYPE_CHECKING:
    from ..runtime import Brain

STALE_DAYS = 30
EXPIRY_DAYS = 60
CROSS_DEPARTMENT_WINDOW = 60
_NET_TERMS = re.compile(r"\bNet\s?(\d{1,3})\b")
_PAYMENT_CUE = re.compile(r"payment\s+terms?", re.IGNORECASE)
_EXPIRY_CUE = re.compile(r"expir|ends on|valid until|term ends", re.IGNORECASE)
ISSUE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("late deliveries", re.compile(r"late deliver|deliver\w*\b.{0,60}\blate\b|shipments?\b.{0,40}\b(?:overdue|late)\b|"
                                   r"missed\b.{0,20}\bdeliver", re.IGNORECASE)),
    ("quality problems", re.compile(r"defect rate (?:is|was) (?:too|above)|quality problem|field failure",
                                    re.IGNORECASE)),
    ("overdue payments", re.compile(r"overdue invoices?|overdue receivables?|unpaid invoices?", re.IGNORECASE)),
]


def fingerprint(kind: str, *parts: Any) -> str:
    raw = kind + "|" + "|".join(str(p) for p in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


def _doc_evidence(doc: dict[str, Any], text: str, chunks: list[dict[str, Any]], start: int, end: int,
                  label: str = "") -> dict[str, Any]:
    chunk_id = next((c["id"] for c in chunks if c["char_start"] <= start < c["char_end"]), None)
    return {"kind": "document", "document_id": doc["id"], "document_title": doc["title"],
            "doc_type": doc["doc_type"], "date": doc.get("doc_date"), "chunk_id": chunk_id,
            "excerpt": " ".join(text[start:end].split())[:400], "start": start, "end": end, "label": label}


class Corpus:
    """Ready documents with their text and chunks, loaded once per detector run."""

    def __init__(self, brain: Brain, company_id: str) -> None:
        store = brain.store
        self.docs = {d["id"]: d for d in store.all(
            "SELECT id, title, doc_type, department, doc_date, superseded_by, supersedes_id, version_group, version, "
            "organisations, project_id, source FROM documents WHERE company_id = ? AND status = 'ready'",
            (company_id,))}
        self.text = {r["document_id"]: r["text"] for r in store.all(
            "SELECT document_id, text FROM document_text WHERE company_id = ?", (company_id,))
            if r["document_id"] in self.docs}
        self.chunks: dict[str, list[dict[str, Any]]] = {}
        for chunk in store.all("SELECT id, document_id, char_start, char_end FROM chunks WHERE company_id = ? "
                               "ORDER BY document_id, ord", (company_id,)):
            self.chunks.setdefault(chunk["document_id"], []).append(chunk)
        self._spans: dict[str, list[tuple[int, int]]] = {}

    def spans(self, document_id: str) -> list[tuple[int, int]]:
        if document_id not in self._spans:
            self._spans[document_id] = sentence_spans(self.text.get(document_id, ""))
        return self._spans[document_id]

    def evidence(self, document_id: str, start: int, end: int, label: str = "") -> dict[str, Any]:
        return _doc_evidence(self.docs[document_id], self.text[document_id], self.chunks.get(document_id, []),
                             start, end, label)


def conflicting_terms(brain: Brain, company_id: str, corpus: Corpus) -> list[dict[str, Any]]:
    """Two current documents state different payment terms for the same supplier."""
    gazetteer = brain.gazetteer(company_id)
    suppliers = {f"supplier:{s['id']}": s["name"] for s in brain.store.all(
        "SELECT id, name FROM suppliers WHERE company_id = ?", (company_id,))}
    found: dict[str, dict[str, dict[str, Any]]] = {}  # supplier -> value -> evidence (first per document+value)
    for doc_id, doc in corpus.docs.items():
        if doc.get("superseded_by"):
            continue
        text = corpus.text.get(doc_id, "")
        if not _PAYMENT_CUE.search(text):
            continue
        in_title = [m.entity_id for m in gazetteer.find(doc["title"]) if m.type == "supplier"]
        named = [o for o in (doc.get("organisations") or []) if o["type"] == "supplier"]
        dominant = in_title[0] if in_title else None
        if dominant is None and named and doc["doc_type"] in ("contract", "quotation"):
            total = sum(o["n"] for o in named)
            if named[0]["n"] >= 0.6 * total:
                dominant = named[0]["entity_id"]
        for start, end in corpus.spans(doc_id):
            sentence = text[start:end]
            terms = _NET_TERMS.search(sentence)
            if not terms or not _PAYMENT_CUE.search(sentence):
                continue
            here = [m.entity_id for m in gazetteer.find(sentence) if m.type == "supplier"]
            supplier = here[0] if len(set(here)) == 1 else (dominant if not here else None)
            if supplier is None or supplier not in suppliers:
                continue
            value = f"Net {terms.group(1)}"
            per_value = found.setdefault(supplier, {})
            key = f"{value}|{doc_id}"
            if key not in per_value:
                per_value[key] = {"value": value, **corpus.evidence(doc_id, start, end, label=value)}
    out = []
    for supplier, items in found.items():
        values = sorted({item["value"] for item in items.values()}, key=lambda v: int(v.split()[1]))
        if len(values) < 2:
            continue
        evidence = sorted(items.values(), key=lambda e: (e["value"], e["document_id"]))
        name = suppliers[supplier]
        documents = sorted({e["document_id"] for e in evidence})
        out.append({
            "type": "conflicting_terms", "severity": "high",
            "title": f"Conflicting payment terms for {name}: {' vs '.join(values)}",
            "explanation": f"{len(documents)} current documents state different payment terms for {name} "
                           f"({', '.join(values)}). Check which one is the agreed term and correct the other.",
            "evidence": evidence, "document_ids": documents,
            "record_refs": [{"type": "supplier", "id": supplier.split(":", 1)[1], "name": name}],
            "question": f"What are the payment terms for {name}?",
            "fingerprint": fingerprint("conflicting_terms", supplier, *[f"{e['document_id']}:{e['value']}"
                                                                         for e in evidence]),
        })
    return out


def stale_projects(brain: Brain, company_id: str, corpus: Corpus, today: date) -> list[dict[str, Any]]:
    """A project in progress whose most recent update is more than 30 days old."""
    store = brain.store
    gazetteer = brain.gazetteer(company_id)
    meetings = store.all("SELECT id, title, date, document_id FROM meetings WHERE company_id = ?", (company_id,))
    meeting_projects: dict[str, list[dict[str, Any]]] = {}
    for meeting in meetings:
        for mention in gazetteer.find(meeting["title"]):
            if mention.type == "project":
                meeting_projects.setdefault(mention.entity_id.split(":", 1)[1], []).append(meeting)
    out = []
    for project in store.all("SELECT * FROM projects WHERE company_id = ? AND status = 'in_progress'",
                             (company_id,)):
        updates: list[tuple[date, str, dict[str, Any]]] = []
        recorded = parse_day(project.get("last_update"))
        if recorded:
            updates.append((recorded, "record", {}))
        for meeting in meeting_projects.get(project["id"], []):
            day = parse_day(meeting["date"])
            if day:
                updates.append((day, "meeting", meeting))
        for decision in store.all("SELECT id, title, date, document_id, excerpt, excerpt_start, excerpt_end FROM "
                                  "decisions WHERE company_id = ? AND project_id = ?", (company_id, project["id"])):
            day = parse_day(decision["date"])
            if day:
                updates.append((day, "decision", decision))
        for doc in corpus.docs.values():
            day = parse_day(doc.get("doc_date"))
            if doc.get("project_id") == project["id"] and day:
                updates.append((day, "document", doc))
        updates = [u for u in updates if u[0] <= today]
        if not updates:
            continue
        latest_day = max(u[0] for u in updates)
        age = (today - latest_day).days
        if age <= STALE_DAYS:
            continue
        evidence: list[dict[str, Any]] = []
        documents: list[str] = []
        order = {"decision": 0, "meeting": 1, "document": 2, "record": 3}
        for _day, kind, record in sorted((u for u in updates if u[0] == latest_day), key=lambda u: order[u[1]]):
            if kind == "decision" and record.get("document_id") in corpus.docs \
                    and record.get("excerpt_start") is not None:
                evidence.append(corpus.evidence(record["document_id"], record["excerpt_start"],
                                                record["excerpt_end"], label="Last recorded decision"))
                documents.append(record["document_id"])
            elif kind == "meeting" and record.get("document_id") in corpus.docs and not evidence:
                doc_id = record["document_id"]
                first = corpus.spans(doc_id)[0] if corpus.spans(doc_id) else (0, 0)
                evidence.append(corpus.evidence(doc_id, first[0], first[1], label="Last meeting"))
                documents.append(doc_id)
            elif kind == "document" and record["id"] in corpus.text and not evidence:
                first = corpus.spans(record["id"])[0] if corpus.spans(record["id"]) else (0, 0)
                evidence.append(corpus.evidence(record["id"], first[0], first[1], label="Last document"))
                documents.append(record["id"])
        evidence.append({"kind": "record", "record_type": "project", "record_id": project["id"],
                         "label": "Project record", "date": latest_day.isoformat(),
                         "excerpt": f"{project['name']}: last update recorded on {long_date(latest_day)}; "
                                    f"status {project['status'].replace('_', ' ')}, "
                                    f"health {project['health'].replace('_', ' ')}."})
        out.append({
            "type": "stale_project", "severity": "high" if age > 45 else "medium",
            "title": f"{project['name']} has had no update for {age} days",
            "explanation": f"The last recorded update of {project['name']} is from {long_date(latest_day)}. "
                           f"Projects in progress are flagged after {STALE_DAYS} days without a meeting, "
                           "decision, document or status update.",
            "evidence": evidence, "document_ids": sorted(set(documents)),
            "record_refs": [{"type": "project", "id": project["id"], "name": project["name"]}],
            "question": f"What is the latest status of {project['name']}?",
            "fingerprint": fingerprint("stale_project", project["id"], latest_day.isoformat()),
        })
    return out


def superseded_still_cited(brain: Brain, company_id: str, corpus: Corpus) -> list[dict[str, Any]]:
    """A current document or a memory record still cites a document that a newer version has superseded."""
    store = brain.store
    out = []
    for old_id, old in corpus.docs.items():
        new_id = old.get("superseded_by")
        if not new_id or new_id not in corpus.docs:
            continue
        new = corpus.docs[new_id]
        citing = store.all(
            "SELECT source_id, evidence_document_id, evidence_start, evidence_end FROM relations "
            "WHERE company_id = ? AND type = 'REFERENCES' AND target_id = ? AND evidence_document_id IS NOT NULL",
            (company_id, f"document:{old_id}"))
        for row in citing:
            citing_id = row["evidence_document_id"]
            source = corpus.docs.get(citing_id)
            if source is None or source.get("superseded_by") or citing_id in (old_id, new_id):
                continue
            if old.get("version_group") and source.get("version_group") == old.get("version_group"):
                continue
            evidence = [corpus.evidence(citing_id, row["evidence_start"], row["evidence_end"],
                                        label="Cites the superseded version")]
            supersedes = store.one(
                "SELECT evidence_start, evidence_end FROM relations WHERE company_id = ? AND type = 'SUPERSEDES' "
                "AND source_id = ? AND target_id = ?", (company_id, f"document:{new_id}", f"document:{old_id}"))
            if supersedes and supersedes["evidence_start"] is not None:
                evidence.append(corpus.evidence(new_id, supersedes["evidence_start"], supersedes["evidence_end"],
                                                label="Current version"))
            out.append({
                "type": "superseded_cited", "severity": "medium",
                "title": f"{source['title']} still cites {old['title']}, which has been superseded",
                "explanation": f"{old['title']} was superseded by {new['title']} (version {new['version']}), but "
                               f"{source['title']} still refers to the old version.",
                "evidence": evidence, "document_ids": sorted({citing_id, old_id, new_id}),
                "record_refs": [{"type": "document", "id": old_id, "name": old["title"]},
                                {"type": "document", "id": new_id, "name": new["title"]}],
                "question": f"What changed between {old['title']} and {new['title']}?",
                "fingerprint": fingerprint("superseded_cited", citing_id, old_id, new_id),
            })
        for memory in store.all("SELECT id, title, document_ids FROM memories WHERE company_id = ? AND archived = 0",
                                (company_id,)):
            sources = memory.get("document_ids") or []
            if old_id in sources and new_id not in sources:
                out.append({
                    "type": "superseded_cited", "severity": "low",
                    "title": f"Memory \"{memory['title']}\" cites {old['title']}, which has been superseded",
                    "explanation": f"The memory record lists {old['title']} as a source, but {new['title']} has "
                                   "replaced it.",
                    "evidence": [{"kind": "record", "record_type": "memory", "record_id": memory["id"],
                                  "label": "Memory record", "excerpt": memory["title"]}],
                    "document_ids": sorted({old_id, new_id}),
                    "record_refs": [{"type": "memory", "id": memory["id"], "name": memory["title"]}],
                    "question": f"What does {new['title']} say?",
                    "fingerprint": fingerprint("superseded_cited_memory", memory["id"], old_id, new_id),
                })
    return out


def cross_department_issues(brain: Brain, company_id: str, corpus: Corpus, today: date) -> list[dict[str, Any]]:
    """The same issue about the same supplier, customer or project raised in meetings of three or more
    departments within the window."""
    store = brain.store
    gazetteer = brain.gazetteer(company_id)
    since = (today - timedelta(days=CROSS_DEPARTMENT_WINDOW)).isoformat()
    names = {e["id"]: e["name"] for e in store.all(
        "SELECT id, name FROM entities WHERE company_id = ? AND type IN ('supplier', 'customer', 'project')",
        (company_id,))}
    hits: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}  # (entity, issue) -> department -> evidence
    for meeting in store.all("SELECT id, title, date, department, document_id FROM meetings WHERE company_id = ? "
                             "AND date >= ? AND date <= ?", (company_id, since, today.isoformat())):
        doc_id = meeting["document_id"]
        if doc_id not in corpus.text or not meeting["department"]:
            continue
        text = corpus.text[doc_id]
        for start, end in corpus.spans(doc_id):
            sentence = text[start:end]
            if sentence.lstrip().startswith("#"):
                continue
            issues = [label for label, pattern in ISSUE_PATTERNS if pattern.search(sentence)]
            if not issues:
                continue
            for mention in gazetteer.find(sentence):
                if mention.entity_id not in names:
                    continue
                for label in issues:
                    per_department = hits.setdefault((mention.entity_id, label), {})
                    if meeting["department"] not in per_department:
                        evidence = corpus.evidence(doc_id, start, end,
                                                   label=f"{meeting['department']}: {meeting['title']}")
                        evidence["date"] = meeting["date"]
                        per_department[meeting["department"]] = evidence
    out = []
    for (entity_id, label), per_department in hits.items():
        if len(per_department) < 3:
            continue
        departments = sorted(per_department)
        name = names[entity_id]
        evidence = [per_department[d] for d in departments]
        listed = ", ".join(departments[:-1]) + " and " + departments[-1]
        out.append({
            "type": "cross_department_issue", "severity": "high",
            "title": f"{label.capitalize()} involving {name} are being discussed separately by {listed}",
            "explanation": f"In the last {CROSS_DEPARTMENT_WINDOW} days, meetings of {len(departments)} departments "
                           f"raised {label} in connection with {name}. A joint owner may resolve it faster.",
            "evidence": evidence, "document_ids": sorted({e["document_id"] for e in evidence}),
            "record_refs": [{"type": entity_id.split(":", 1)[0], "id": entity_id.split(":", 1)[1], "name": name}],
            "question": f"What has been discussed about {name} and {label}?",
            "fingerprint": fingerprint("cross_department_issue", entity_id, label, *departments),
        })
    return out


def decisions_without_owner(brain: Brain, company_id: str, corpus: Corpus) -> list[dict[str, Any]]:
    out = []
    for decision in brain.store.all("SELECT * FROM decisions WHERE company_id = ? AND owner_id IS NULL AND "
                                    "status NOT IN ('superseded', 'cancelled')", (company_id,)):
        evidence: list[dict[str, Any]] = []
        documents: list[str] = []
        doc_id = decision.get("document_id")
        if doc_id in corpus.docs and decision.get("excerpt_start") is not None:
            evidence.append(corpus.evidence(doc_id, decision["excerpt_start"], decision["excerpt_end"],
                                            label="Decision as recorded"))
            documents.append(doc_id)
        else:
            evidence.append({"kind": "record", "record_type": "decision", "record_id": decision["id"],
                             "label": "Decision record", "excerpt": decision["description"] or decision["title"]})
        out.append({
            "type": "decision_no_owner", "severity": "medium",
            "title": f"Decision without an owner: {decision['title']}",
            "explanation": "This decision was recorded without an assigned owner, so nobody is accountable for "
                           "carrying it out.",
            "evidence": evidence, "document_ids": documents,
            "record_refs": [{"type": "decision", "id": decision["id"], "name": decision["title"]}],
            "question": f"What was decided about: {decision['title']}?",
            "fingerprint": fingerprint("decision_no_owner", decision["id"]),
        })
    return out


def contracts_expiring(brain: Brain, company_id: str, corpus: Corpus, today: date) -> list[dict[str, Any]]:
    out = []
    for contract in brain.store.all("SELECT * FROM contracts WHERE company_id = ? AND status = 'active' AND "
                                    "end_date IS NOT NULL", (company_id,)):
        end = parse_day(contract["end_date"])
        if end is None or not (today <= end <= today + timedelta(days=EXPIRY_DAYS)):
            continue
        days = (end - today).days
        evidence: list[dict[str, Any]] = []
        documents: list[str] = []
        doc_id = contract.get("document_id")
        if doc_id in corpus.text:
            text = corpus.text[doc_id]
            for start, stop in corpus.spans(doc_id):
                if _EXPIRY_CUE.search(text[start:stop]) and long_date(end) in text[start:stop]:
                    evidence.append(corpus.evidence(doc_id, start, stop, label="Expiry clause"))
                    documents.append(doc_id)
                    break
        evidence.append({"kind": "record", "record_type": "contract", "record_id": contract["id"],
                         "label": "Contract record", "date": contract["end_date"],
                         "excerpt": f"{contract['title']}: end date {long_date(end)}."})
        out.append({
            "type": "contract_expiring", "severity": "high" if days <= 45 else "medium",
            "title": f"{contract['title']} expires in {days} days",
            "explanation": f"The contract ends on {long_date(end)}. Contracts are flagged {EXPIRY_DAYS} days before "
                           "their end date.",
            "evidence": evidence, "document_ids": documents,
            "record_refs": [{"type": "contract", "id": contract["id"], "name": contract["title"]}],
            "question": f"When does {contract['title']} expire and how is it renewed?",
            "fingerprint": fingerprint("contract_expiring", contract["id"], contract["end_date"]),
        })
    return out


def overdue_actions(brain: Brain, company_id: str, corpus: Corpus, today: date) -> list[dict[str, Any]]:
    """Open action items past their deadline, grouped by the meeting they come from."""
    store = brain.store
    rows = store.all("SELECT * FROM action_items WHERE company_id = ? AND status = 'open' AND deadline IS NOT NULL "
                     "AND deadline < ? ORDER BY deadline", (company_id, today.isoformat()))
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(row.get("meeting_id") or row.get("document_id") or row["id"], []).append(row)
    out = []
    for key, items in groups.items():
        meeting = store.one("SELECT id, title FROM meetings WHERE id = ?", (key,))
        source = meeting["title"] if meeting else "a document"
        evidence: list[dict[str, Any]] = []
        documents: set[str] = set()
        for item in items:
            doc_id = item.get("document_id")
            if doc_id in corpus.docs and item.get("excerpt_start") is not None:
                piece = corpus.evidence(doc_id, item["excerpt_start"], item["excerpt_end"],
                                        label=f"Due {item['deadline']}")
                piece["date"] = item["deadline"]
                evidence.append(piece)
                documents.add(doc_id)
            else:
                evidence.append({"kind": "record", "record_type": "action_item", "record_id": item["id"],
                                 "label": f"Due {item['deadline']}", "excerpt": item["text"]})
        oldest = parse_day(items[0]["deadline"]) or today
        count = len(items)
        out.append({
            "type": "overdue_actions", "severity": "high" if (today - oldest).days > 14 else "medium",
            "title": f"{count} overdue action item{'s' if count != 1 else ''} from {source}",
            "explanation": f"{count} open action item{'s' if count != 1 else ''} from {source} "
                           f"{'are' if count != 1 else 'is'} past the deadline; the oldest was due on "
                           f"{long_date(oldest)}.",
            "evidence": evidence, "document_ids": sorted(documents),
            "record_refs": [{"type": "action_item", "id": i["id"], "name": i["text"]} for i in items]
            + ([{"type": "meeting", "id": meeting["id"], "name": meeting["title"]}] if meeting else []),
            "question": f"Which action items from {source} are still open?",
            "fingerprint": fingerprint("overdue_actions", key, *sorted(i["id"] for i in items)),
        })
    return out


def detect_all(brain: Brain, company_id: str, today: date) -> list[dict[str, Any]]:
    corpus = Corpus(brain, company_id)
    findings: list[dict[str, Any]] = []
    findings += conflicting_terms(brain, company_id, corpus)
    findings += stale_projects(brain, company_id, corpus, today)
    findings += superseded_still_cited(brain, company_id, corpus)
    findings += cross_department_issues(brain, company_id, corpus, today)
    findings += decisions_without_owner(brain, company_id, corpus)
    findings += contracts_expiring(brain, company_id, corpus, today)
    findings += overdue_actions(brain, company_id, corpus, today)
    return findings
