"""The deterministic demo seeder.

Builds the fictional company NovaTech Solutions relative to a reference date (the day the data folder is first
created): the directory records are inserted directly, while every document and meeting transcript is rendered into
a real file and pushed through the same eleven-stage pipeline as an upload. Nothing here is random.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

from .. import audit
from ..access import system_principal
from ..documents.service import create_document
from ..graph import build as graph
from ..pipeline import intelligence
from ..services import feed
from ..store import Tx
from ..timeutil import at, long_date, month_name, now_iso, previous_month, quarter_bounds, weekday_on_or_before
from . import canon, records, render
from .content_documents import DOCUMENTS
from .content_meetings import MEETINGS

if TYPE_CHECKING:
    from ..runtime import Brain

_TOKEN = re.compile(r"\[\[(d|iso|my|q):([a-z_]+|-?\d+)\]\]")
FORMAT_EXT = {"pdf": ".pdf", "docx": ".docx", "xlsx": ".xlsx", "csv": ".csv", "txt": ".txt", "md": ".md",
              "pptx": ".pptx"}


def anchors(reference: date) -> dict[str, date]:
    """Named meeting dates. The finance review always falls in the previous calendar month."""
    out = {"fin": weekday_on_or_before(previous_month(reference)[0].replace(day=20))}
    for meeting in MEETINGS:
        if meeting["offset"] is not None:
            out[meeting["anchor"]] = weekday_on_or_before(reference + timedelta(days=meeting["offset"]))
    return out


class Calendar:
    """Replaces the ``[[d:..]]`` date tokens of the content templates."""

    def __init__(self, reference: date) -> None:
        self.reference = reference
        self.anchors = anchors(reference)

    def day(self, key: str) -> date:
        if key in self.anchors:
            return self.anchors[key]
        return self.reference + timedelta(days=int(key))

    def fill(self, value: Any) -> Any:
        if isinstance(value, str):
            return _TOKEN.sub(self._replace, value)
        if isinstance(value, list):
            return [self.fill(v) for v in value]
        if isinstance(value, tuple):
            return tuple(self.fill(v) for v in value)
        return value

    def _replace(self, match: re.Match[str]) -> str:
        kind, key = match.group(1), match.group(2)
        day = self.day(key)
        if kind == "d":
            return long_date(day)
        if kind == "iso":
            return day.isoformat()
        if kind == "my":
            return month_name(day)
        start, _ = quarter_bounds(day)
        return f"Q{(start.month - 1) // 3 + 1} {day.year}"


def _insert_directory(tx: Tx, company_id: str, reference: date, now: str) -> dict[str, str]:
    """Departments, people, projects, suppliers and customers. Returns ``name -> employee id``."""
    ids = {person[0]: canon.employee_id(person[0]) for person in canon.PEOPLE}
    for dep_id, name, headcount, head, description in canon.DEPARTMENTS:
        tx.insert("departments", {"id": dep_id, "company_id": company_id, "name": name, "head_id": ids[head],
                                  "headcount": headcount, "description": description})
    for name, title, department, manager, role, executive, sign_in, expertise, responsibilities in canon.PEOPLE:
        tx.insert("employees", {
            "id": ids[name], "company_id": company_id, "account_id": ids[name], "name": name,
            "email": canon.email_of(name), "title": title, "department": department,
            "manager_id": ids[manager] if manager else None, "role": role, "is_executive": executive,
            "can_sign_in": sign_in, "expertise": expertise, "responsibilities": responsibilities,
            "location": "Turin", "source": "seed", "created_at": now})
    for (pid, name, department, lead, sponsor, status, health, summary, description, budget, start, target,
         last_update, aliases) in canon.PROJECTS:
        tx.insert("projects", {
            "id": pid, "company_id": company_id, "name": name, "department": department, "lead_id": ids[lead],
            "sponsor_id": ids[sponsor], "status": status, "health": health, "summary": summary,
            "description": description, "budget_eur": budget,
            "start_date": (reference + timedelta(days=start)).isoformat(),
            "target_date": (reference + timedelta(days=target)).isoformat(),
            "last_update": (reference + timedelta(days=last_update)).isoformat(), "aliases": aliases,
            "source": "seed", "created_at": now, "updated_at": now})
    for pid, members in canon.PROJECT_MEMBERS.items():
        for member in members:
            tx.insert("project_members", {"company_id": company_id, "project_id": pid, "employee_id": ids[member],
                                          "role": "member"})
    for sid, name, country, supplies, status, notes, aliases in canon.SUPPLIERS:
        tx.insert("suppliers", {"id": sid, "company_id": company_id, "name": name, "country": country,
                                "supplies": supplies, "status": status, "notes": notes, "aliases": aliases,
                                "source": "seed", "created_at": now})
    for cid, name, city, country, segment, share, manager, notes, aliases in canon.CUSTOMERS:
        tx.insert("customers", {"id": cid, "company_id": company_id, "name": name, "city": city, "country": country,
                                "segment": segment, "revenue_share": share, "account_manager_id": ids[manager],
                                "notes": notes, "aliases": aliases, "source": "seed", "created_at": now})
    return ids


def _doc_id(slug: str) -> str:
    return f"doc_{slug}"


def seed_demo(brain: Brain, reference: date | None = None) -> dict[str, Any]:
    """Create the demo company. Returns a small report (counts and timings are for logs and tests)."""
    reference = reference or brain.today()
    calendar = Calendar(reference)
    company_id = canon.COMPANY_ID
    store = brain.store
    now = now_iso()
    previous_quiet, previous_inline = brain.quiet, brain.settings.inline_pipeline
    brain.quiet, brain.settings.inline_pipeline = True, True
    try:
        store.set_meta("reference_date", reference.isoformat())
        with store.tx() as tx:
            tx.insert("companies", {"id": company_id, "name": canon.COMPANY_NAME,
                                    "description": canon.COMPANY_DESCRIPTION, "is_demo": 1, "created_at": now})
            ids = _insert_directory(tx, company_id, reference, now)
            for cid, title, ctype, supplier, slug, owner, start, end, terms, notice in records.CONTRACTS:
                tx.insert("contracts", {
                    "id": cid, "company_id": company_id, "title": title, "contract_type": ctype,
                    "counterparty_type": "supplier", "counterparty_id": supplier, "document_id": _doc_id(slug),
                    "owner_id": ids[owner], "start_date": (reference + timedelta(days=start)).isoformat(),
                    "end_date": (reference + timedelta(days=end)).isoformat(), "payment_terms": terms,
                    "notice_days": notice, "status": "active", "created_at": now})
            for pid, name, department, owner, description, slug in canon.PROCESSES:
                tx.insert("processes", {"id": pid, "company_id": company_id, "name": name, "department": department,
                                        "owner_id": ids[owner], "description": description,
                                        "document_id": _doc_id(slug), "created_at": now})
            graph.sync_directory(tx, company_id)
            for project, supplier in canon.PROJECT_SUPPLIERS:
                graph.add_relation(tx, company_id, graph.eid("project", project), "USES",
                                   graph.eid("supplier", supplier))
            for project, customer in canon.PROJECT_CUSTOMERS:
                graph.add_relation(tx, company_id, graph.eid("project", project), "SERVES",
                                   graph.eid("customer", customer))
        store.set_setting(company_id, "access_policies", records.DEFAULT_ACCESS_POLICIES)
        brain.directory_changed(company_id)

        # Documents and transcripts, oldest first, through the real pipeline.
        specs: list[dict[str, Any]] = []
        for spec in DOCUMENTS:
            specs.append({**spec, "day": reference + timedelta(days=spec["offset"]), "meeting": False})
        for spec in MEETINGS:
            specs.append({**spec, "day": calendar.anchors[spec["anchor"]], "meeting": True})
        specs.sort(key=lambda s: (s["day"], s["slug"]))
        statuses: dict[str, str] = {}
        for n, spec in enumerate(specs):
            fmt = spec["format"]
            title = calendar.fill(spec["title"])
            if fmt == "xlsx":
                content: Any = [(name, calendar.fill(rows)) for name, rows in spec["sheets"]]
            elif fmt == "csv":
                content = calendar.fill(spec["rows"])
            else:
                content = calendar.fill(spec["body"])
            data = render.render(fmt, content, title, spec["owner"])
            visibility, departments, users = spec["access"]
            doc = create_document(
                brain, company_id, data=data, filename=spec["filename"], uploaded_by=ids[spec["owner"]],
                owner_id=ids[spec["owner"]], title=title, visibility=visibility, departments=list(departments),
                users=[ids[u] for u in users], department=spec.get("department"), source="seed",
                created_at=at(spec["day"], 8 + n % 9, (n * 7) % 60), document_id=_doc_id(spec["slug"]),
                doc_date=spec["day"].isoformat())
            statuses[spec["slug"]] = store.scalar("SELECT status FROM documents WHERE id = ?", (doc["id"],))

        _curate(brain, company_id, calendar, ids)
        _backdate(brain, company_id)
        _refresh_keywords(brain, company_id)
        brain.index.bump(company_id)
        from ..insights.service import refresh

        refresh(brain, company_id, notify=True)
        feed.notify(store, company_id, "welcome", "Welcome to CompanyBrain",
                    body="The demo company NovaTech Solutions is fictional. Ask a question, open the knowledge "
                         "graph or upload a file from the examples folder.", link="/ask")
        audit.record(store, system_principal(company_id), "demo.seeded", target_type="company",
                     target_id=company_id, detail={"reference_date": reference.isoformat(),
                                                   "documents": len(specs)}, via="system")
    finally:
        brain.quiet, brain.settings.inline_pipeline = previous_quiet, previous_inline
    failed = {slug: status for slug, status in statuses.items() if status != "ready"}
    if failed:
        brain.log.error("demo documents not ready after seeding: %s", failed)
    return {"company_id": company_id, "reference_date": reference.isoformat(), "documents": len(specs),
            "not_ready": failed}


def _curate(brain: Brain, company_id: str, calendar: Calendar, ids: dict[str, str]) -> None:
    """Add the curated context: decision rationale and alternatives, document-sourced decisions, memories and the
    status of completed action items."""
    store = brain.store
    reference = calendar.reference
    gazetteer = brain.gazetteer(company_id)
    now = now_iso()
    with store.tx() as tx:
        def doc_context(slug: str) -> tuple[str, list[dict[str, Any]], list[Any]]:
            text = tx.scalar("SELECT text FROM document_text WHERE document_id = ?", (_doc_id(slug),)) or ""
            chunks = tx.all("SELECT id, char_start, char_end FROM chunks WHERE document_id = ? ORDER BY ord",
                            (_doc_id(slug),))
            return text, chunks, gazetteer.find(text)

        for (slug, position), context in records.DECISION_CONTEXT.items():
            rows = tx.all("SELECT * FROM decisions WHERE company_id = ? AND document_id = ? ORDER BY excerpt_start",
                          (company_id, _doc_id(slug)))
            if position > len(rows):
                raise RuntimeError(f"seed: decision {position} not extracted from {slug}")
            decision = rows[position - 1]
            fields: dict[str, Any] = {"title": context["title"], "rationale": context.get("rationale", ""),
                                      "alternatives": context.get("alternatives", []),
                                      "affects": context.get("affects", []), "origin": "seed", "updated_at": now}
            fields["project_id"] = context.get("project")
            if context.get("decided_by"):
                fields["decided_by"] = [ids[name] for name in context["decided_by"]]
            tx.update("decisions", decision["id"], fields)
            decision.update(fields)
            text, chunks, mentions = doc_context(slug)
            graph.link_decision(tx, company_id, decision, text, chunks, mentions)

        for spec in records.DOCUMENT_DECISIONS:
            text, chunks, mentions = doc_context(spec["document"])
            start = text.find(spec["quote"])
            if start < 0:
                raise RuntimeError(f"seed: decision quote not found in {spec['document']}")
            day = reference + timedelta(days=spec["date_offset"])
            decision = {
                "id": spec["id"], "company_id": company_id, "title": spec["title"], "description": spec["quote"],
                "date": day.isoformat(), "department": spec["department"],
                "decided_by": [ids[n] for n in spec["decided_by"]], "owner_id": ids[spec["owner"]],
                "status": "decided", "rationale": spec["rationale"], "alternatives": spec["alternatives"],
                "affects": spec["affects"], "project_id": spec.get("project"), "meeting_id": None,
                "document_id": _doc_id(spec["document"]), "chunk_id": graph.chunk_at(chunks, start),
                "excerpt": spec["quote"], "excerpt_start": start, "excerpt_end": start + len(spec["quote"]),
                "origin": "seed", "created_at": at(day), "updated_at": now}
            tx.insert("decisions", decision)
            graph.link_decision(tx, company_id, decision, text, chunks, mentions)

        for slug, position in records.ACTIONS_DONE:
            rows = tx.all("SELECT id FROM action_items WHERE company_id = ? AND document_id = ? "
                          "ORDER BY excerpt_start", (company_id, _doc_id(slug)))
            if position > len(rows):
                raise RuntimeError(f"seed: action item {position} not extracted from {slug}")
            tx.update("action_items", rows[position - 1]["id"], {"status": "done", "updated_at": now})

        meeting_days = {m["slug"]: calendar.anchors[m["anchor"]] for m in MEETINGS}
        for n, (title, description, category, offset, department, people, projects, sources,
                confidence) in enumerate(records.MEMORIES, start=1):
            day = reference + timedelta(days=offset)
            if category == "meeting_outcome" and sources[0] in meeting_days:
                day = meeting_days[sources[0]]
            stamp = at(day, 16)
            tx.insert("memories", {
                "id": f"mem_{n:02d}", "company_id": company_id, "title": title, "description": description,
                "category": category, "date": day.isoformat(), "department": department,
                "employee_ids": [ids[p] for p in people], "project_ids": projects,
                "document_ids": [_doc_id(s) for s in sources], "confidence": confidence, "visibility": "company",
                "archived": 0, "origin": "seed", "created_by": ids[people[0]] if people else None,
                "created_at": stamp, "last_updated": stamp})
            tx.insert("memory_history", {"company_id": company_id, "memory_id": f"mem_{n:02d}", "action": "created",
                                         "changed_by": ids[people[0]] if people else None, "changed_at": stamp,
                                         "before_state": None, "after_state": {"title": title}})


def _backdate(brain: Brain, company_id: str) -> None:
    """Seeded documents look as if they were added on the day they are dated."""
    with brain.store.tx() as tx:
        tx.run("UPDATE documents SET indexed_at = created_at, updated_at = created_at WHERE company_id = ? AND "
               "source = 'seed'", (company_id,))
        for row in tx.all("SELECT old.id AS id, new.created_at AS at FROM documents old JOIN documents new "
                          "ON new.id = old.superseded_by WHERE old.company_id = ?", (company_id,)):
            tx.update("documents", row["id"], {"updated_at": row["at"]})
        tx.run("UPDATE meetings SET updated_at = created_at WHERE company_id = ?", (company_id,))
        tx.run("UPDATE decisions SET updated_at = created_at WHERE company_id = ?", (company_id,))
        tx.run("UPDATE action_items SET updated_at = created_at WHERE company_id = ? AND status = 'open'",
               (company_id,))


def _refresh_keywords(brain: Brain, company_id: str) -> None:
    """Recompute TF-IDF keywords once the whole corpus is indexed (early documents saw a tiny corpus)."""
    brain.index.bump(company_id)
    index = brain.index.company(company_id)
    with brain.store.tx() as tx:
        for doc in tx.all("SELECT d.id, d.title, d.people, t.text FROM documents d JOIN document_text t "
                          "ON t.document_id = d.id WHERE d.company_id = ? AND d.status = 'ready'", (company_id,)):
            people_tokens = frozenset(part.lower() for p in (doc.get("people") or []) for part in p["name"].split())
            words = intelligence.keywords(doc["text"], doc["title"], idf=index.idf, exclude=people_tokens)
            tx.update("documents", doc["id"], {"keywords": words})


def reset_demo(brain: Brain) -> dict[str, Any]:
    """Remove the demo company's data (the audit log is kept: it is append-only) and seed it again as of today."""
    company_id = brain.demo_company_id() or canon.COMPANY_ID
    brain.worker.wait_idle(30.0)
    brain.store.delete_company_rows(company_id)
    brain.store.run("DELETE FROM companies WHERE id = ?", (company_id,))
    brain.files.delete_company(company_id)
    brain.index.clear()
    report = seed_demo(brain)
    brain.index.clear()
    return report
