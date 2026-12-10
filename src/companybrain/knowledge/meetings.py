"""Meetings, decisions and action items: lists, the structured meeting report, the decision timeline and the
corrections users make to extracted items.

Every extracted item keeps a link to the transcript excerpt it came from (document, character range). A correction
(owner, deadline, wording, status) is stored on the record with ``origin = "user"`` and written to the audit log; a
later reprocess of the transcript keeps it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .. import audit
from ..access import Principal
from ..errors import Invalid, NotFound
from ..graph import build as graph
from ..pipeline.classify import meeting_type
from ..timeutil import now_iso, parse_day
from .view import Records

if TYPE_CHECKING:
    from ..runtime import Brain

MEETING_TYPES = {
    "finance_review": "Finance review", "supplier_review": "Supplier review", "account_review": "Account review",
    "operations_review": "Operations review", "steering": "Steering committee", "policy_review": "Policy review",
    "kickoff": "Kickoff", "management": "Management meeting", "project_review": "Project review",
    "meeting": "Meeting",
}
DECISION_STATUSES = ("decided", "in_progress", "done", "superseded", "cancelled")
ACTION_STATUSES = ("open", "done", "cancelled")


def _source(records: Records, document_id: str | None, excerpt: str, start: int | None,
            end: int | None) -> dict[str, Any] | None:
    doc = records.documents.get(document_id or "")
    if doc is None:
        return None
    return {"document_id": doc["id"], "document_title": doc["title"], "excerpt": excerpt, "start": start,
            "end": end, "url": f"/documents/{doc['id']}?start={start}&end={end}" if start is not None else
            f"/documents/{doc['id']}"}


def public_decision(records: Records, decision: dict[str, Any], *, detail: bool = False) -> dict[str, Any]:
    meeting = next((m for m in records.meetings if m["id"] == decision.get("meeting_id")), None)
    project = records.projects.get(decision.get("project_id") or "")
    out = {
        "id": decision["id"], "title": decision["title"], "description": decision["description"],
        "date": decision["date"], "department": decision["department"], "status": decision["status"],
        "owner": records.person(decision.get("owner_id")), "has_owner": decision.get("owner_id") is not None,
        "decided_by": [p for p in (records.person(e) for e in decision.get("decided_by") or []) if p],
        "project": {"id": project["id"], "name": project["name"]} if project else None,
        "meeting": {"id": meeting["id"], "title": meeting["title"], "date": meeting["date"]} if meeting else None,
        "affects": decision.get("affects") or [], "origin": decision["origin"],
        "source": _source(records, decision.get("document_id"), decision.get("excerpt") or "",
                          decision.get("excerpt_start"), decision.get("excerpt_end")),
        "updated_at": decision["updated_at"],
    }
    if detail:
        out["rationale"] = decision.get("rationale") or ""
        out["alternatives"] = [{"label": a.get("label") or "", "name": a.get("name") or "",
                                "outcome": a.get("outcome") or "considered", "reason": a.get("reason") or "",
                                "entity_id": a.get("entity_id")} for a in decision.get("alternatives") or []]
    return out


def public_action(brain: Brain, records: Records, item: dict[str, Any]) -> dict[str, Any]:
    meeting = next((m for m in records.meetings if m["id"] == item.get("meeting_id")), None)
    project = records.projects.get(item.get("project_id") or "")
    today = brain.today().isoformat()
    return {
        "id": item["id"], "text": item["text"], "owner": records.person(item.get("owner_id")),
        "owner_name": item.get("owner_name") or records.name(item.get("owner_id")), "deadline": item["deadline"],
        "status": item["status"],
        "overdue": bool(item["status"] == "open" and item["deadline"] and item["deadline"] < today),
        "project": {"id": project["id"], "name": project["name"]} if project else None,
        "meeting": {"id": meeting["id"], "title": meeting["title"], "date": meeting["date"]} if meeting else None,
        "origin": item["origin"],
        "source": _source(records, item.get("document_id"), item.get("excerpt") or "", item.get("excerpt_start"),
                          item.get("excerpt_end")),
        "updated_at": item["updated_at"],
    }


def public_meeting(brain: Brain, records: Records, meeting: dict[str, Any], *, detail: bool = False) -> dict[str, Any]:
    decisions = [d for d in records.decisions if d.get("meeting_id") == meeting["id"]]
    actions = [a for a in records.action_items if a.get("meeting_id") == meeting["id"]]
    today = brain.today().isoformat()
    out = {
        "id": meeting["id"], "title": meeting["title"], "date": meeting["date"],
        "department": meeting["department"], "meeting_type": meeting["meeting_type"],
        "meeting_type_label": MEETING_TYPES.get(meeting["meeting_type"], "Meeting"),
        "chair": records.person(meeting.get("chair_id")), "document_id": meeting.get("document_id"),
        "summary": meeting.get("summary") or "", "origin": meeting["origin"],
        "counts": {"participants": len(meeting.get("participants") or []),
                   "topics": len(meeting.get("topics") or []), "decisions": len(decisions),
                   "action_items": len(actions),
                   "open_action_items": sum(1 for a in actions if a["status"] == "open"),
                   "overdue_action_items": sum(1 for a in actions if a["status"] == "open" and a["deadline"]
                                               and a["deadline"] < today),
                   "risks": len(meeting.get("risks") or [])},
        "projects": [{"id": p, "name": records.projects[p]["name"]} for p in meeting.get("project_ids") or []
                     if p in records.projects],
    }
    if not detail:
        return out
    document_id = meeting.get("document_id")
    doc = records.documents.get(document_id or "")

    def excerpt(item: dict[str, Any]) -> dict[str, Any]:
        return {"text": item.get("text") or item.get("title") or "", "start": item.get("start"),
                "end": item.get("end"),
                "url": f"/documents/{document_id}?start={item.get('start')}&end={item.get('end')}"
                if document_id and item.get("start") is not None else None}

    participants = []
    for person in meeting.get("participants") or []:
        known = records.person(person.get("employee_id"))
        participants.append({"employee_id": person.get("employee_id"), "name": person["name"],
                             "title": known["title"] if known else "",
                             "department": known["department"] if known else "",
                             "matched": bool(person.get("matched")), "note": person.get("note") or "",
                             "sources": person.get("sources") or []})
    out.update({
        "transcript": {"id": doc["id"], "title": doc["title"], "filename": doc["filename"]} if doc else None,
        "participants": participants,
        "topics": [{"title": t["title"], "start": t.get("start"), "end": t.get("end"),
                    "url": f"/documents/{document_id}?start={t.get('start')}&end={t.get('end')}"
                    if document_id and t.get("start") is not None else None} for t in meeting.get("topics") or []],
        "decisions": [public_decision(records, d, detail=True)
                      for d in sorted(decisions, key=lambda d: d.get("excerpt_start") or 0)],
        "action_items": [public_action(brain, records, a)
                         for a in sorted(actions, key=lambda a: a.get("excerpt_start") or 0)],
        "risks": [excerpt(r) for r in meeting.get("risks") or []],
        "follow_ups": [excerpt(f) for f in meeting.get("follow_ups") or []],
        "methods": {k: str(v) for k, v in (meeting.get("methods") or {}).items()},
        "summary_engine": (meeting.get("methods") or {}).get("summary", "extractive"),
    })
    return out


def list_meetings(brain: Brain, principal: Principal, *, q: str | None = None, department: str | None = None,
                  meeting_kind: str | None = None, project_id: str | None = None, date_from: str | None = None,
                  date_to: str | None = None) -> dict[str, Any]:
    records = Records(brain, principal)
    rows = records.meetings
    if department:
        rows = [m for m in rows if m["department"] == department]
    if meeting_kind:
        rows = [m for m in rows if m["meeting_type"] == meeting_kind]
    if project_id:
        rows = [m for m in rows if project_id in (m.get("project_ids") or [])]
    if date_from:
        rows = [m for m in rows if (m["date"] or "") >= date_from]
    if date_to:
        rows = [m for m in rows if (m["date"] or "") <= date_to]
    if q and q.strip():
        needle = q.strip().lower()
        rows = [m for m in rows if needle in m["title"].lower() or needle in (m.get("summary") or "").lower()
                or any(needle in t["title"].lower() for t in m.get("topics") or [])]
    return {"items": [public_meeting(brain, records, m) for m in rows], "total": len(rows)}


def _meeting(records: Records, meeting_id: str) -> dict[str, Any]:
    meeting = next((m for m in records.meetings if m["id"] == meeting_id), None)
    if meeting is None:
        raise NotFound("Meeting")
    return meeting


def get_meeting(brain: Brain, principal: Principal, meeting_id: str) -> dict[str, Any]:
    records = Records(brain, principal)
    return public_meeting(brain, records, _meeting(records, meeting_id), detail=True)


def update_meeting(brain: Brain, principal: Principal, meeting_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    records = Records(brain, principal)
    meeting = _meeting(records, meeting_id)
    fields: dict[str, Any] = {}
    if changes.get("title"):
        fields["title"] = str(changes["title"]).strip()[:200]
        fields["meeting_type"] = meeting_type(fields["title"])
    if "date" in changes and changes["date"]:
        if parse_day(changes["date"]) is None:
            raise Invalid("The date must be YYYY-MM-DD.")
        fields["date"] = changes["date"]
    if "department" in changes and changes["department"] is not None:
        if changes["department"] and changes["department"] not in {d["name"] for d in records.departments}:
            raise Invalid("Unknown department.")
        fields["department"] = changes["department"]
    if fields:
        fields.update({"origin": "user", "updated_at": now_iso()})
        with brain.store.tx() as tx:
            tx.update("meetings", meeting_id, fields)
            graph.upsert_entity(tx, principal.company_id, "meeting", meeting_id, fields.get("title", meeting["title"]),
                                department=fields.get("department", meeting["department"]))
            audit.record(tx, principal, "meeting.update", target_type="meeting", target_id=meeting_id,
                         detail={k: v for k, v in fields.items() if k not in ("origin", "updated_at")})
    return get_meeting(brain, principal, meeting_id)


# ---------------------------------------------------------------------------------------------- decisions
def list_decisions(brain: Brain, principal: Principal, *, q: str | None = None, department: str | None = None,
                   project_id: str | None = None, owner_id: str | None = None, status: str | None = None,
                   has_owner: bool | None = None, date_from: str | None = None,
                   date_to: str | None = None) -> dict[str, Any]:
    records = Records(brain, principal)
    rows = records.decisions
    if department:
        rows = [d for d in rows if d["department"] == department or department in (d.get("affects") or [])]
    if project_id:
        rows = [d for d in rows if d.get("project_id") == project_id]
    if owner_id:
        rows = [d for d in rows if d.get("owner_id") == owner_id]
    if status:
        rows = [d for d in rows if d["status"] == status]
    if has_owner is not None:
        rows = [d for d in rows if (d.get("owner_id") is not None) == has_owner]
    if date_from:
        rows = [d for d in rows if (d["date"] or "") >= date_from]
    if date_to:
        rows = [d for d in rows if (d["date"] or "") <= date_to]
    if q and q.strip():
        needle = q.strip().lower()
        rows = [d for d in rows if needle in f"{d['title']} {d['description']} {d['rationale']}".lower()]
    rows = sorted(rows, key=lambda d: d["date"] or "", reverse=True)
    months: dict[str, int] = {}
    for decision in rows:
        key = (decision["date"] or "")[:7]
        months[key] = months.get(key, 0) + 1
    return {"items": [public_decision(records, d) for d in rows], "total": len(rows),
            "without_owner": sum(1 for d in rows if d.get("owner_id") is None),
            "by_month": [{"month": m, "count": n} for m, n in sorted(months.items(), reverse=True) if m]}


def _decision(records: Records, decision_id: str) -> dict[str, Any]:
    decision = next((d for d in records.decisions if d["id"] == decision_id), None)
    if decision is None:
        raise NotFound("Decision")
    return decision


def get_decision(brain: Brain, principal: Principal, decision_id: str) -> dict[str, Any]:
    records = Records(brain, principal)
    return public_decision(records, _decision(records, decision_id), detail=True)


def update_decision(brain: Brain, principal: Principal, decision_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    records = Records(brain, principal)
    decision = _decision(records, decision_id)
    fields: dict[str, Any] = {}
    for key in ("title", "description", "rationale"):
        if key in changes and changes[key] is not None:
            value = str(changes[key]).strip()
            if key == "title" and not value:
                raise Invalid("A decision needs a title.")
            fields[key] = value[:4000]
    if "owner_id" in changes:
        if changes["owner_id"] and changes["owner_id"] not in records.employees:
            raise Invalid("Unknown owner.")
        fields["owner_id"] = changes["owner_id"] or None
    if "status" in changes and changes["status"] is not None:
        if changes["status"] not in DECISION_STATUSES:
            raise Invalid("Unknown decision status.")
        fields["status"] = changes["status"]
    if "date" in changes and changes["date"]:
        if parse_day(changes["date"]) is None:
            raise Invalid("The date must be YYYY-MM-DD.")
        fields["date"] = changes["date"]
    if "project_id" in changes:
        if changes["project_id"] and changes["project_id"] not in records.projects:
            raise Invalid("Unknown project.")
        fields["project_id"] = changes["project_id"] or None
    fields = {k: v for k, v in fields.items() if decision.get(k) != v}
    if fields:
        before = {k: decision.get(k) for k in fields}
        fields.update({"origin": "user", "updated_at": now_iso()})
        text = records.text(decision["document_id"]) if decision.get("document_id") else ""
        mentions = brain.gazetteer(principal.company_id).find(text) if text else []
        with brain.store.tx() as tx:
            tx.update("decisions", decision_id, fields)
            decision.update(fields)
            chunks = tx.all("SELECT id, char_start, char_end FROM chunks WHERE document_id = ? ORDER BY ord",
                            (decision.get("document_id"),)) if text else []
            graph.link_decision(tx, principal.company_id, decision, text, chunks, mentions)
            audit.record(tx, principal, "decision.update", target_type="decision", target_id=decision_id,
                         detail={"title": decision["title"], "before": before,
                                 "after": {k: fields[k] for k in before}})
        brain.refresh_insights(principal.company_id)
    return get_decision(brain, principal, decision_id)


# ---------------------------------------------------------------------------------------------- action items
def list_action_items(brain: Brain, principal: Principal, *, status: str | None = None,
                      owner_id: str | None = None, meeting_id: str | None = None, project_id: str | None = None,
                      overdue: bool | None = None) -> dict[str, Any]:
    records = Records(brain, principal)
    items = [public_action(brain, records, a) for a in records.action_items]
    counts = {"open": sum(1 for a in items if a["status"] == "open"),
              "done": sum(1 for a in items if a["status"] == "done"),
              "overdue": sum(1 for a in items if a["overdue"])}
    if status:
        items = [a for a in items if a["status"] == status]
    if owner_id:
        items = [a for a in items if a["owner"] and a["owner"]["id"] == owner_id]
    if meeting_id:
        items = [a for a in items if a["meeting"] and a["meeting"]["id"] == meeting_id]
    if project_id:
        items = [a for a in items if a["project"] and a["project"]["id"] == project_id]
    if overdue is not None:
        items = [a for a in items if a["overdue"] == overdue]
    items.sort(key=lambda a: (a["status"] != "open", a["deadline"] or "9999"))
    return {"items": items, "total": len(items), "counts": counts}


def update_action_item(brain: Brain, principal: Principal, action_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    records = Records(brain, principal)
    item = next((a for a in records.action_items if a["id"] == action_id), None)
    if item is None:
        raise NotFound("Action item")
    fields: dict[str, Any] = {}
    if "text" in changes and changes["text"] is not None:
        text = str(changes["text"]).strip()
        if not text:
            raise Invalid("An action item needs a description.")
        fields["text"] = text[:1000]
    if "owner_id" in changes:
        if changes["owner_id"] and changes["owner_id"] not in records.employees:
            raise Invalid("Unknown owner.")
        fields["owner_id"] = changes["owner_id"] or None
        fields["owner_name"] = records.name(changes["owner_id"]) if changes["owner_id"] else ""
    if "deadline" in changes:
        if changes["deadline"] and parse_day(changes["deadline"]) is None:
            raise Invalid("The deadline must be YYYY-MM-DD.")
        fields["deadline"] = changes["deadline"] or None
    if "status" in changes and changes["status"] is not None:
        if changes["status"] not in ACTION_STATUSES:
            raise Invalid("Unknown action item status.")
        fields["status"] = changes["status"]
    fields = {k: v for k, v in fields.items() if item.get(k) != v}
    if fields:
        before = {k: item.get(k) for k in fields}
        fields.update({"origin": "user", "updated_at": now_iso()})
        with brain.store.tx() as tx:
            tx.update("action_items", action_id, fields)
            audit.record(tx, principal, "action_item.update", target_type="action_item", target_id=action_id,
                         detail={"before": before, "after": {k: fields[k] for k in before}})
        brain.refresh_insights(principal.company_id)
    records = Records(brain, principal)
    updated = next(a for a in records.action_items if a["id"] == action_id)
    return public_action(brain, records, updated)
