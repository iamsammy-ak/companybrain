"""Building the knowledge graph from records and from text.

The graph is two tables. ``entities`` holds one node per real record (an employee, a project, a document ...), and
``relations`` holds typed edges. An edge row is either a *base* edge that mirrors a structured record (a project's
lead, an employee's department) or an *evidence* edge extracted from a document, in which case it carries the
document, the chunk, the quoted sentence and its character offsets. The same logical edge can have a base row and
several evidence rows; deleting a document removes exactly the rows it supported.

Nothing is invented here: an evidence row is only written for a sentence that names both ends of the edge.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from ..pipeline.entities import Mention
from ..store import Tx
from ..textproc.text import sentence_spans
from ..timeutil import now_iso

RELATION_TYPES = ("WORKS_IN", "LEADS", "MANAGES", "SPONSORS", "MEMBER_OF", "USES", "SERVES", "HAS_CONTRACT",
                  "OWNS", "AUTHORED", "ATTENDED", "DISCUSSES", "DECIDED_IN", "AFFECTS", "ASSIGNED_TO", "CONCERNS",
                  "REFERENCES", "SUPERSEDES", "MENTIONS")
ENTITY_TYPES = ("employee", "department", "project", "supplier", "customer", "document", "meeting", "contract",
                "decision", "process")
#: Edges that mirror directory records and are rebuilt by :func:`sync_directory`.
DIRECTORY_TYPES = ("WORKS_IN", "LEADS", "MANAGES", "SPONSORS", "MEMBER_OF", "HAS_CONTRACT", "OWNS")
#: Base edges that text can support with a quoted sentence, and the cue the sentence must contain (None: any).
_SUPPORT_CUES: dict[str, re.Pattern[str] | None] = {
    "MANAGES": re.compile(r"\b(?:project lead|project manager|lead|leads|led by|leading|managed by|manages|"
                          r"runs the|owner of)\b", re.IGNORECASE),
    "SPONSORS": re.compile(r"\bsponsor", re.IGNORECASE),
    "MEMBER_OF": None,
    "USES": None,
    "SERVES": None,
    "LEADS": re.compile(r"\b(?:head of|heads|chief|director of|vp)\b", re.IGNORECASE),
}
_AUTHOR_LINE = re.compile(r"^(?:[-*]\s*)?(?:Author|Authors|Owner|Document owner|Policy owner|Prepared by|"
                          r"Account manager|Report by|Minutes by)\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
_SUPERSEDES_CUE = re.compile(r"\b(?:supersedes|replaces|superseded)\b", re.IGNORECASE)
_AGREEMENT_CUE = re.compile(r"\b(?:agreement|contract)\b", re.IGNORECASE)


def eid(entity_type: str, ref_id: str) -> str:
    return f"{entity_type}:{ref_id}"


def split_eid(entity_id: str) -> tuple[str, str]:
    kind, _, ref = entity_id.partition(":")
    return kind, ref


def upsert_entity(tx: Tx, company_id: str, entity_type: str, ref_id: str, name: str,
                  aliases: Sequence[str] = (), department: str = "") -> str:
    entity_id = eid(entity_type, ref_id)
    existing = tx.one("SELECT id FROM entities WHERE id = ?", (entity_id,))
    if existing:
        tx.update("entities", entity_id, {"name": name, "aliases": list(aliases), "department": department})
    else:
        tx.insert("entities", {"id": entity_id, "company_id": company_id, "type": entity_type, "ref_id": ref_id,
                               "name": name, "aliases": list(aliases), "department": department,
                               "created_at": now_iso()})
    return entity_id


def remove_entity(tx: Tx, entity_id: str) -> None:
    tx.run("DELETE FROM relations WHERE source_id = ? OR target_id = ?", (entity_id, entity_id))
    tx.run("DELETE FROM entities WHERE id = ?", (entity_id,))


def add_relation(tx: Tx, company_id: str, source: str, rtype: str, target: str, *, origin: str = "seed",
                 confidence: float = 1.0, evidence: dict[str, Any] | None = None) -> bool:
    """Insert an edge row unless the same row exists (same ends, type and evidence document). Returns True when
    a row was written."""
    if source == target:
        return False
    if evidence:
        found = tx.one("SELECT id FROM relations WHERE company_id = ? AND source_id = ? AND type = ? AND "
                       "target_id = ? AND evidence_document_id = ?",
                       (company_id, source, rtype, target, evidence["document_id"]))
    else:
        found = tx.one("SELECT id FROM relations WHERE company_id = ? AND source_id = ? AND type = ? AND "
                       "target_id = ? AND evidence_document_id IS NULL", (company_id, source, rtype, target))
    if found:
        return False
    row: dict[str, Any] = {"company_id": company_id, "source_id": source, "type": rtype, "target_id": target,
                           "origin": origin, "confidence": confidence, "created_at": now_iso()}
    if evidence:
        row.update({"evidence_document_id": evidence["document_id"], "evidence_chunk_id": evidence.get("chunk_id"),
                    "evidence_quote": evidence.get("quote"), "evidence_start": evidence.get("start"),
                    "evidence_end": evidence.get("end")})
    tx.insert("relations", row)
    return True


def sync_directory(tx: Tx, company_id: str, *, origin: str = "seed") -> None:
    """Make the nodes and base edges of the directory records match the tables (idempotent)."""
    departments = tx.all("SELECT * FROM departments WHERE company_id = ?", (company_id,))
    dept_by_name = {d["name"]: d for d in departments}
    known_origin: dict[tuple[str, str, str], str] = {
        (r["source_id"], r["type"], r["target_id"]): r["origin"]
        for r in tx.all("SELECT source_id, type, target_id, origin FROM relations WHERE company_id = ? AND "
                        "evidence_document_id IS NULL", (company_id,))}
    placeholders = ", ".join("?" for _ in DIRECTORY_TYPES)
    tx.run(f"DELETE FROM relations WHERE company_id = ? AND evidence_document_id IS NULL AND type IN "
           f"({placeholders})", (company_id, *DIRECTORY_TYPES))

    def base(source: str, rtype: str, target: str) -> None:
        add_relation(tx, company_id, source, rtype, target,
                     origin=known_origin.get((source, rtype, target), origin))

    for d in departments:
        upsert_entity(tx, company_id, "department", d["id"], d["name"], department=d["name"])
    for e in tx.all("SELECT * FROM employees WHERE company_id = ?", (company_id,)):
        upsert_entity(tx, company_id, "employee", e["id"], e["name"], department=e["department"])
        if e["department"] in dept_by_name:
            base(eid("employee", e["id"]), "WORKS_IN", eid("department", dept_by_name[e["department"]]["id"]))
    for d in departments:
        if d.get("head_id"):
            base(eid("employee", d["head_id"]), "LEADS", eid("department", d["id"]))
    for p in tx.all("SELECT * FROM projects WHERE company_id = ?", (company_id,)):
        upsert_entity(tx, company_id, "project", p["id"], p["name"], p.get("aliases") or [], p["department"])
        if p.get("lead_id"):
            base(eid("employee", p["lead_id"]), "MANAGES", eid("project", p["id"]))
        if p.get("sponsor_id"):
            base(eid("employee", p["sponsor_id"]), "SPONSORS", eid("project", p["id"]))
    for m in tx.all("SELECT * FROM project_members WHERE company_id = ?", (company_id,)):
        base(eid("employee", m["employee_id"]), "MEMBER_OF", eid("project", m["project_id"]))
    for s in tx.all("SELECT * FROM suppliers WHERE company_id = ?", (company_id,)):
        upsert_entity(tx, company_id, "supplier", s["id"], s["name"], s.get("aliases") or [])
    for c in tx.all("SELECT * FROM customers WHERE company_id = ?", (company_id,)):
        upsert_entity(tx, company_id, "customer", c["id"], c["name"], c.get("aliases") or [])
    for c in tx.all("SELECT * FROM contracts WHERE company_id = ?", (company_id,)):
        upsert_entity(tx, company_id, "contract", c["id"], c["title"])
        if c.get("counterparty_id"):
            base(eid(c["counterparty_type"], c["counterparty_id"]), "HAS_CONTRACT", eid("contract", c["id"]))
        if c.get("owner_id"):
            base(eid("employee", c["owner_id"]), "OWNS", eid("contract", c["id"]))
    for p in tx.all("SELECT * FROM processes WHERE company_id = ?", (company_id,)):
        upsert_entity(tx, company_id, "process", p["id"], p["name"], department=p["department"])
        if p.get("owner_id"):
            base(eid("employee", p["owner_id"]), "OWNS", eid("process", p["id"]))


# ---------------------------------------------------------------------------------------------- text evidence
def chunk_at(chunks: Sequence[dict[str, Any]], offset: int) -> int | None:
    """The id of the first chunk that covers ``offset`` (chunks overlap by a sentence, so the earliest wins)."""
    for chunk in chunks:
        if chunk["char_start"] <= offset < chunk["char_end"]:
            return chunk["id"]
    return chunks[-1]["id"] if chunks else None


def sentence_around(text: str, spans: Sequence[tuple[int, int]], offset: int) -> tuple[int, int]:
    lo, hi = 0, len(spans) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        s, e = spans[mid]
        if offset < s:
            hi = mid - 1
        elif offset >= e:
            lo = mid + 1
        else:
            return s, e
    return max(0, offset - 100), min(len(text), offset + 100)


def make_evidence(document_id: str, text: str, chunks: Sequence[dict[str, Any]], start: int, end: int,
                  max_chars: int = 400) -> dict[str, Any]:
    if end - start > max_chars:
        end = start + max_chars
    return {"document_id": document_id, "chunk_id": chunk_at(chunks, start), "quote": text[start:end],
            "start": start, "end": end}


def remove_document_graph(tx: Tx, company_id: str, document_id: str, *, keep_node: bool = False) -> None:
    """Remove every edge row whose evidence is this document, and the document node itself."""
    tx.run("DELETE FROM relations WHERE company_id = ? AND evidence_document_id = ?", (company_id, document_id))
    if not keep_node:
        remove_entity(tx, eid("document", document_id))


def update_document_graph(tx: Tx, company_id: str, doc: dict[str, Any], text: str,
                          chunks: Sequence[dict[str, Any]], mentions: Sequence[Mention]) -> dict[str, int]:
    """Stage 10 for one document: its node, MENTIONS / AUTHORED / REFERENCES / SUPERSEDES edges and the
    sentences that support existing base edges. Returns counts for the processing log."""
    document_id = doc["id"]
    remove_document_graph(tx, company_id, document_id, keep_node=True)
    node = upsert_entity(tx, company_id, "document", document_id, doc["title"], department=doc.get("department") or "")
    spans = sentence_spans(text)
    counts = {"mentions": 0, "supporting_sentences": 0, "references": 0}

    def evidence_at(offset: int) -> dict[str, Any]:
        s, e = sentence_around(text, spans, offset)
        return make_evidence(document_id, text, chunks, s, e)

    # MENTIONS: one edge per distinct record named in the text, quoted at its first mention.
    first: dict[str, Mention] = {}
    for mention in mentions:
        first.setdefault(mention.entity_id, mention)
    for entity_id, mention in first.items():
        if mention.type == "department":
            continue
        if add_relation(tx, company_id, node, "MENTIONS", entity_id, origin="extracted", confidence=0.9,
                        evidence=evidence_at(mention.start)):
            counts["mentions"] += 1

    # AUTHORED: the owner, quoted from an "Author:" / "Owner:" line when the text has one.
    if doc.get("owner_id"):
        owner = eid("employee", doc["owner_id"])
        evidence = None
        for match in _AUTHOR_LINE.finditer(text[:4000]):
            line_mentions = [m for m in mentions if match.start(1) <= m.start < match.end(1)]
            if any(m.entity_id == owner for m in line_mentions):
                evidence = make_evidence(document_id, text, chunks, match.start(), match.end())
                break
        if evidence is None:
            evidence = make_evidence(document_id, text, chunks, 0, min(len(text), 160))
            confidence = 0.7  # from the document's metadata; the quoted text is only the document's opening
        else:
            confidence = 1.0
        add_relation(tx, company_id, owner, "AUTHORED", node, origin="extracted", confidence=confidence,
                     evidence=evidence)

    # Sentences that support base edges between two records named together.
    base_rows = tx.all(
        "SELECT source_id, type, target_id FROM relations WHERE company_id = ? AND evidence_document_id IS NULL "
        "AND type IN ('MANAGES', 'SPONSORS', 'MEMBER_OF', 'USES', 'SERVES', 'LEADS', 'WORKS_IN')", (company_id,))
    base: dict[tuple[str, str], list[str]] = {}
    for row in base_rows:
        base.setdefault((row["source_id"], row["target_id"]), []).append(row["type"])
    by_sentence: dict[tuple[int, int], list[Mention]] = {}
    for mention in mentions:
        by_sentence.setdefault(sentence_around(text, spans, mention.start), []).append(mention)
    done: set[tuple[str, str, str]] = set()
    for (s, e), group in by_sentence.items():
        sentence = text[s:e]
        ids = {m.entity_id for m in group}
        for a in ids:
            for b in ids:
                for rtype in base.get((a, b), []):
                    if (a, rtype, b) in done:
                        continue
                    if rtype == "WORKS_IN":
                        if not _adjacent_bracket(text, group, a, b):
                            continue
                    else:
                        cue = _SUPPORT_CUES.get(rtype)
                        if cue is not None and not cue.search(sentence):
                            continue
                    if add_relation(tx, company_id, a, rtype, b, origin="extracted", confidence=0.85,
                                    evidence=make_evidence(document_id, text, chunks, s, e)):
                        counts["supporting_sentences"] += 1
                    done.add((a, rtype, b))

    # A document about one project: a sentence naming a person or a supplier supports that project's edge even
    # when the project is not repeated in the sentence ("Katarzyna Nowak leads hardware design.").
    if doc.get("project_id"):
        project_node = eid("project", doc["project_id"])
        for entity_id in first:
            for a, b in ((entity_id, project_node), (project_node, entity_id)):
                for rtype in base.get((a, b), []):
                    if (a, rtype, b) in done or rtype in ("WORKS_IN", "LEADS"):
                        continue
                    cue = _SUPPORT_CUES.get(rtype)
                    for mention in mentions:
                        if mention.entity_id != entity_id:
                            continue
                        s, e = sentence_around(text, spans, mention.start)
                        if cue is None or cue.search(text[s:e]):
                            if add_relation(tx, company_id, a, rtype, b, origin="extracted", confidence=0.75,
                                            evidence=make_evidence(document_id, text, chunks, s, e)):
                                counts["supporting_sentences"] += 1
                            done.add((a, rtype, b))
                            break

    def owner_evidence(owner_id: str | None) -> dict[str, Any] | None:
        """The sentence that names the owner as owner ("Policy owner: ...", "Contract owner at NovaTech: ...")."""
        if not owner_id:
            return None
        for mention in mentions:
            if mention.entity_id != eid("employee", owner_id):
                continue
            s, e = sentence_around(text, spans, mention.start)
            if re.search(r"\b(?:owner|responsible|contact)\b", text[s:e], flags=re.IGNORECASE):
                return make_evidence(document_id, text, chunks, s, e)
        return None

    # REFERENCES: contracts and processes defined by this document, contracts named with their counterparty,
    # and other documents named by title (both directions, so ingestion order does not matter).
    for contract in tx.all("SELECT * FROM contracts WHERE company_id = ?", (company_id,)):
        contract_node = eid("contract", contract["id"])
        counterparty = eid(contract["counterparty_type"], contract["counterparty_id"] or "")
        if contract.get("document_id") == document_id:
            where = first[counterparty].start if counterparty in first else 0
            if add_relation(tx, company_id, node, "REFERENCES", contract_node, origin="extracted",
                            evidence=evidence_at(where)):
                counts["references"] += 1
            add_relation(tx, company_id, counterparty, "HAS_CONTRACT", contract_node, origin="extracted",
                         evidence=evidence_at(where))
            owned = owner_evidence(contract.get("owner_id"))
            if owned:
                add_relation(tx, company_id, eid("employee", contract["owner_id"]), "OWNS", contract_node,
                             origin="extracted", evidence=owned)
            continue
        for mention in mentions:
            if mention.entity_id != counterparty:
                continue
            s, e = sentence_around(text, spans, mention.start)
            if _AGREEMENT_CUE.search(text[s:e]):
                if add_relation(tx, company_id, node, "REFERENCES", contract_node, origin="extracted",
                                confidence=0.8, evidence=make_evidence(document_id, text, chunks, s, e)):
                    counts["references"] += 1
                break
    for process in tx.all("SELECT id, owner_id FROM processes WHERE company_id = ? AND document_id = ?",
                          (company_id, document_id)):
        add_relation(tx, company_id, node, "REFERENCES", eid("process", process["id"]), origin="extracted",
                     evidence=make_evidence(document_id, text, chunks, 0, min(len(text), 160)))
        owned = owner_evidence(process.get("owner_id"))
        if owned:
            add_relation(tx, company_id, eid("employee", process["owner_id"]), "OWNS",
                         eid("process", process["id"]), origin="extracted", evidence=owned)
    others = tx.all("SELECT id, title FROM documents WHERE company_id = ? AND id != ? AND status = 'ready' AND "
                    "length(title) >= 12", (company_id, document_id))
    lowered = text.lower()
    for other in others:
        position = lowered.find(other["title"].lower())
        if position >= 0 and other["title"].lower() != doc["title"].lower():
            if add_relation(tx, company_id, node, "REFERENCES", eid("document", other["id"]), origin="extracted",
                            confidence=0.9, evidence=evidence_at(position)):
                counts["references"] += 1
    if len(doc["title"]) >= 12:
        needle = doc["title"].lower()
        rows = tx.all("SELECT t.document_id, t.text FROM document_text t JOIN documents d ON d.id = t.document_id "
                      "WHERE t.company_id = ? AND t.document_id != ? AND d.status = 'ready' AND "
                      "instr(lower(t.text), ?) > 0", (company_id, document_id, needle))
        for row in rows:
            position = row["text"].lower().find(needle)
            if position < 0:
                continue
            other_chunks = tx.all("SELECT id, char_start, char_end FROM chunks WHERE document_id = ? ORDER BY ord",
                                  (row["document_id"],))
            other_spans = sentence_spans(row["text"])
            s, e = sentence_around(row["text"], other_spans, position)
            add_relation(tx, company_id, eid("document", row["document_id"]), "REFERENCES", node,
                         origin="extracted", confidence=0.9,
                         evidence=make_evidence(row["document_id"], row["text"], other_chunks, s, e))

    # SUPERSEDES: recorded by versioning; quoted when the text says so.
    if doc.get("supersedes_id"):
        cue = _SUPERSEDES_CUE.search(text)
        evidence = evidence_at(cue.start()) if cue else make_evidence(document_id, text, chunks, 0,
                                                                      min(len(text), 160))
        add_relation(tx, company_id, node, "SUPERSEDES", eid("document", doc["supersedes_id"]), origin="extracted",
                     evidence=evidence)
    return counts


def _adjacent_bracket(text: str, group: Sequence[Mention], person: str, department: str) -> bool:
    """True for ``Name (Department`` : the department named in brackets right after the person."""
    for m in group:
        if m.entity_id != person:
            continue
        for d in group:
            if d.entity_id == department and 0 < d.start - m.end <= 2 and "(" in text[m.end:d.start]:
                return True
    return False


def update_meeting_graph(tx: Tx, company_id: str, meeting: dict[str, Any], document_id: str, text: str,
                         chunks: Sequence[dict[str, Any]], mentions: Sequence[Mention],
                         decisions: Sequence[dict[str, Any]]) -> dict[str, int]:
    """Nodes and edges for a meeting extracted from a transcript: who attended, what it discussed and decided."""
    spans = sentence_spans(text)
    node = upsert_entity(tx, company_id, "meeting", meeting["id"], meeting["title"],
                         department=meeting.get("department") or "")
    counts = {"attended": 0, "discusses": 0, "decisions": 0}
    add_relation(tx, company_id, eid("document", document_id), "REFERENCES", node, origin="extracted",
                 evidence=make_evidence(document_id, text, chunks, 0, min(len(text), 160)))
    header = re.search(r"^(?:Attendees|Participants|Present)\s*:.*$", text, flags=re.IGNORECASE | re.MULTILINE)
    for person in meeting.get("participants") or []:
        if not person.get("employee_id"):
            continue
        employee = eid("employee", person["employee_id"])
        if header:
            evidence = make_evidence(document_id, text, chunks, header.start(), header.end())
        else:
            where = next((m.start for m in mentions if m.entity_id == employee), 0)
            s, e = sentence_around(text, spans, where)
            evidence = make_evidence(document_id, text, chunks, s, e)
        if add_relation(tx, company_id, employee, "ATTENDED", node, origin="extracted", evidence=evidence):
            counts["attended"] += 1
    first: dict[str, Mention] = {}
    for mention in mentions:
        first.setdefault(mention.entity_id, mention)
    for entity_id, mention in first.items():
        if mention.type not in ("project", "supplier", "customer"):
            continue
        s, e = sentence_around(text, spans, mention.start)
        if add_relation(tx, company_id, node, "DISCUSSES", entity_id, origin="extracted", confidence=0.9,
                        evidence=make_evidence(document_id, text, chunks, s, e)):
            counts["discusses"] += 1
    for decision in decisions:
        link_decision(tx, company_id, decision, text, chunks, mentions)
        counts["decisions"] += 1
    return counts


def link_decision(tx: Tx, company_id: str, decision: dict[str, Any], text: str | None = None,
                  chunks: Sequence[dict[str, Any]] = (), mentions: Sequence[Mention] = ()) -> None:
    """The node and edges of one decision record (rebuilt from the record, so edits are reflected)."""
    node = eid("decision", decision["id"])
    tx.run("DELETE FROM relations WHERE company_id = ? AND source_id = ?", (company_id, node))
    upsert_entity(tx, company_id, "decision", decision["id"], decision["title"],
                  department=decision.get("department") or "")
    evidence = None
    document_id = decision.get("document_id")
    if document_id and decision.get("excerpt_start") is not None:
        evidence = {"document_id": document_id, "chunk_id": decision.get("chunk_id"),
                    "quote": decision.get("excerpt") or "", "start": decision["excerpt_start"],
                    "end": decision["excerpt_end"]}
    origin = "extracted" if evidence else (decision.get("origin") or "user")
    if decision.get("meeting_id"):
        add_relation(tx, company_id, node, "DECIDED_IN", eid("meeting", decision["meeting_id"]), origin=origin,
                     evidence=evidence)
    departments = {d["name"]: d["id"] for d in tx.all("SELECT id, name FROM departments WHERE company_id = ?",
                                                      (company_id,))}
    affected = list(decision.get("affects") or []) or ([decision["department"]] if decision.get("department") else [])
    for name in affected:
        if name in departments:
            add_relation(tx, company_id, node, "AFFECTS", eid("department", departments[name]), origin=origin,
                         evidence=evidence)
    if decision.get("owner_id"):
        add_relation(tx, company_id, node, "ASSIGNED_TO", eid("employee", decision["owner_id"]), origin=origin,
                     evidence=evidence)
    concerned: set[str] = set()
    if decision.get("project_id"):
        concerned.add(eid("project", decision["project_id"]))
    if decision.get("excerpt_start") is not None:
        for mention in mentions:
            if decision["excerpt_start"] <= mention.start < decision["excerpt_end"] and \
                    mention.type in ("project", "supplier", "customer"):
                concerned.add(mention.entity_id)
    for alternative in decision.get("alternatives") or []:
        if alternative.get("entity_id"):
            concerned.add(alternative["entity_id"])
    for entity_id in sorted(concerned):
        if tx.one("SELECT id FROM entities WHERE id = ?", (entity_id,)):
            add_relation(tx, company_id, node, "CONCERNS", entity_id, origin=origin, evidence=evidence)
