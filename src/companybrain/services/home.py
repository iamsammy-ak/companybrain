"""Intelligence Home: counters, the activity feed and "What changed in your company?".

Every number is counted from records the caller may see, and "what changed" is computed from dated records (new and
updated documents, decisions, superseded versions, project activity, open insights), never written freehand. Each
line links to the records it counts.
"""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

from ..access import Principal
from ..insights import service as insights
from ..knowledge.view import Records
from ..pipeline.classify import DOC_TYPES
from . import feed

if TYPE_CHECKING:
    from ..runtime import Brain


def _changes(brain: Brain, records: Records, days: int) -> dict[str, Any]:
    today = brain.today()
    since = (today - timedelta(days=days)).isoformat()
    until = today.isoformat() + "T23:59:59Z"
    lines: list[dict[str, Any]] = []

    def ref(kind: str, record_id: str, title: str) -> dict[str, str]:
        return {"type": kind, "id": record_id, "title": title}

    documents = list(records.documents.values())
    new_docs = [d for d in documents if since <= d["created_at"] <= until and not d.get("supersedes_id")
                and d["doc_type"] != "meeting_transcript"]
    new_versions = [d for d in documents if since <= d["created_at"] <= until and d.get("supersedes_id")]
    transcripts = [d for d in documents if since <= d["created_at"] <= until and d["doc_type"] == "meeting_transcript"]
    if new_docs:
        by_type: dict[str, int] = {}
        for doc in new_docs:
            label = DOC_TYPES.get(doc["doc_type"], "Document").lower()
            by_type[label] = by_type.get(label, 0) + 1
        breakdown = ", ".join(f"{n} {label}{'s' if n != 1 and not label.endswith('s') else ''}"
                              for label, n in sorted(by_type.items(), key=lambda kv: -kv[1])[:4])
        lines.append({"kind": "documents_added", "count": len(new_docs),
                      "text": f"{len(new_docs)} new document{'s' if len(new_docs) != 1 else ''} indexed "
                              f"({breakdown}).",
                      "items": [ref("document", d["id"], d["title"]) for d in
                                sorted(new_docs, key=lambda d: d["created_at"], reverse=True)[:6]],
                      "link": "/documents?sort=created"})
    if new_versions:
        for doc in new_versions[:3]:
            old = records.documents.get(doc["supersedes_id"] or "")
            lines.append({"kind": "document_superseded", "count": 1,
                          "text": f"{doc['title']} (version {doc['version']}) supersedes "
                                  f"{old['title'] if old else 'an earlier version'}.",
                          "items": [ref("document", doc["id"], doc["title"])]
                          + ([ref("document", old["id"], old["title"])] if old else []),
                          "link": f"/documents/{doc['id']}"})
    if transcripts:
        lines.append({"kind": "meetings_processed", "count": len(transcripts),
                      "text": f"{len(transcripts)} meeting transcript{'s' if len(transcripts) != 1 else ''} "
                              "processed.",
                      "items": [ref("document", d["id"], d["title"]) for d in
                                sorted(transcripts, key=lambda d: d["created_at"], reverse=True)[:6]],
                      "link": "/meetings"})
    decisions = [d for d in records.decisions if since <= (d["date"] or "") <= today.isoformat()]
    if decisions:
        unowned = sum(1 for d in decisions if not d.get("owner_id"))
        lines.append({"kind": "decisions", "count": len(decisions),
                      "text": f"{len(decisions)} decision{'s' if len(decisions) != 1 else ''} recorded"
                              + (f", {unowned} without an owner." if unowned else "."),
                      "items": [ref("decision", d["id"], d["title"]) for d in decisions[:6]],
                      "link": "/decisions"})
    active: dict[str, int] = {}
    for doc in documents:
        if doc.get("project_id") and since <= (doc.get("doc_date") or "") <= today.isoformat():
            active[doc["project_id"]] = active.get(doc["project_id"], 0) + 1
    for decision in decisions:
        if decision.get("project_id"):
            active[decision["project_id"]] = active.get(decision["project_id"], 0) + 1
    for meeting in records.meetings:
        if since <= (meeting["date"] or "") <= today.isoformat():
            for project_id in (meeting.get("project_ids") or [])[:1]:
                active[project_id] = active.get(project_id, 0) + 1
    projects = [records.projects[p] for p in sorted(active, key=lambda p: -active[p]) if p in records.projects]
    if projects:
        lines.append({"kind": "projects_active", "count": len(projects),
                      "text": f"{len(projects)} project{'s' if len(projects) != 1 else ''} had new documents, "
                              "meetings or decisions: " + ", ".join(p["name"] for p in projects[:5])
                              + ("." if len(projects) <= 5 else " and others."),
                      "items": [ref("project", p["id"], p["name"]) for p in projects[:6]], "link": "/projects"})
    memories = [m for m in records.memories if not m["archived"] and since <= m["last_updated"] <= until]
    if memories:
        lines.append({"kind": "memories", "count": len(memories),
                      "text": f"{len(memories)} memory record{'s' if len(memories) != 1 else ''} added or updated.",
                      "items": [ref("memory", m["id"], m["title"]) for m in memories[:6]], "link": "/memory"})
    overdue = [a for a in records.action_items if a["status"] == "open" and a["deadline"]
               and since <= a["deadline"] < today.isoformat()]
    if overdue:
        lines.append({"kind": "actions_overdue", "count": len(overdue),
                      "text": f"{len(overdue)} action item{'s' if len(overdue) != 1 else ''} passed "
                              f"{'their' if len(overdue) != 1 else 'its'} deadline and "
                              f"{'are' if len(overdue) != 1 else 'is'} still open.",
                      "items": [ref("action_item", a["id"], a["text"]) for a in overdue[:6]],
                      "link": "/decisions?tab=actions&overdue=true"})
    return {"days": days, "since": since, "lines": lines}


def home(brain: Brain, principal: Principal) -> dict[str, Any]:
    from ..connectors.service import source_counts

    records = Records(brain, principal)
    today = brain.today()
    documents = records.documents
    week = (today - timedelta(days=7)).isoformat()
    month = (today - timedelta(days=30)).isoformat()
    knowledge_records = (len(records.decisions) + len(records.meetings) + len(records.action_items)
                         + sum(1 for m in records.memories if not m["archived"]) + len(records.contracts)
                         + len(records.processes))
    recent_decisions = [d for d in records.decisions if (d["date"] or "") >= month]
    updates = sum(1 for d in documents.values() if d["updated_at"][:10] >= week) \
        + sum(1 for m in records.memories if m["last_updated"][:10] >= week and not m["archived"]) \
        + sum(1 for d in records.decisions if (d["date"] or "") >= week)
    sources = source_counts(brain, principal.company_id)
    open_insights = insights.list_insights(brain, principal)
    model = brain.model_info()
    return {
        "company": brain.store.one("SELECT id, name, description, is_demo FROM companies WHERE id = ?",
                                   (principal.company_id,)),
        "counters": {
            "connected_data_sources": sources["connected"] + sources["built_in"],
            "simulated_data_sources": sources["simulated"],
            "indexed_documents": len(documents),
            "knowledge_records": knowledge_records,
            "active_projects": sum(1 for p in records.projects.values() if p["status"] == "in_progress"),
            "recent_decisions": len(recent_decisions),
            "recent_knowledge_updates": updates,
            "open_insights": sum(1 for i in open_insights["items"] if i["status"] == "open"),
            "graph_nodes": len(records.visible_nodes),
        },
        "counter_notes": {
            "connected_data_sources": "Built-in sources (file upload, CSV import) and connectors whose real "
                                      "connection check succeeded. Simulated connectors are counted separately.",
            "recent_decisions": "Decisions dated in the last 30 days.",
            "recent_knowledge_updates": "Documents, memories and decisions added or changed in the last 7 days.",
        },
        "recent_decisions": [{"id": d["id"], "title": d["title"], "date": d["date"], "department": d["department"],
                              "owner": records.person(d.get("owner_id"))} for d in recent_decisions[:6]],
        "activity": [_activity_out(a) for a in feed.list_activity(brain.store, principal, limit=14)],
        "what_changed": {
            "engine": "computed",
            "engine_label": "Computed from records" + ("" if model["connected"] else
                                                       ": no language model connected"),
            "week": _changes(brain, records, 7), "month": _changes(brain, records, 30),
        },
        "insights": open_insights["items"][:4],
        "reference_date": brain.reference_date().isoformat(), "today": today.isoformat(),
    }


def _activity_out(row: dict[str, Any]) -> dict[str, Any]:
    link = None
    if row.get("record_type") == "document" and row.get("record_id"):
        link = f"/documents/{row['record_id']}"
    elif row.get("record_type") == "memory":
        link = f"/memory/{row['record_id']}"
    elif row.get("record_type") == "insight":
        link = f"/insights/{row['record_id']}"
    return {"id": row["id"], "kind": row["kind"], "title": row["title"], "summary": row["summary"],
            "actor": {"id": row["actor_id"], "name": row.get("actor_name") or ""} if row.get("actor_id") else None,
            "record_type": row.get("record_type"), "record_id": row.get("record_id"),
            "department": row.get("department") or "", "simulated": bool(row["simulated"]),
            "created_at": row["created_at"], "link": link}


def activity(brain: Brain, principal: Principal, limit: int = 50, since: str | None = None) -> list[dict[str, Any]]:
    return [_activity_out(a) for a in feed.list_activity(brain.store, principal, limit=limit, since=since)]
