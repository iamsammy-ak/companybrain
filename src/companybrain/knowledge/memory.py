"""Company Memory: institutional knowledge records that people add, edit, search and archive.

A memory keeps its source documents and timestamps, and every change is written to an edit history. A memory is
visible to a caller only when all of its source documents are (so a memory cannot leak what a restricted document
says), and a caller can only attach sources they can open themselves.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .. import audit
from ..access import Principal
from ..errors import Invalid, NotFound, PermissionDenied
from ..services import feed
from ..store import new_id
from ..textproc.text import content_terms
from ..timeutil import now_iso, parse_day
from .view import Records

if TYPE_CHECKING:
    from ..runtime import Brain

CATEGORIES = {
    "decision": "Business decision", "meeting_outcome": "Meeting outcome", "policy": "Company policy",
    "project_history": "Project history", "lesson_learned": "Lesson learned", "process": "Operational process",
    "event": "Important event", "institutional_knowledge": "Institutional knowledge",
}
CONFIDENCE = ("high", "medium", "low")
EDITABLE = ("title", "description", "category", "date", "department", "employee_ids", "project_ids",
            "document_ids", "confidence", "visibility")


def public(memory: dict[str, Any], records: Records) -> dict[str, Any]:
    documents = records.documents
    return {
        "id": memory["id"], "title": memory["title"], "description": memory["description"],
        "category": memory["category"], "category_label": CATEGORIES.get(memory["category"], memory["category"]),
        "date": memory["date"], "department": memory["department"],
        "employees": [p for p in (records.person(e) for e in memory.get("employee_ids") or []) if p],
        "projects": [{"id": p, "name": records.projects[p]["name"]} for p in memory.get("project_ids") or []
                     if p in records.projects],
        "sources": [{"id": d, "title": documents[d]["title"], "doc_type": documents[d]["doc_type"],
                     "superseded": documents[d].get("superseded_by") is not None}
                    for d in memory.get("document_ids") or [] if d in documents],
        "confidence": memory["confidence"], "visibility": memory["visibility"], "archived": bool(memory["archived"]),
        "origin": memory["origin"], "created_by": records.person(memory.get("created_by")),
        "created_at": memory["created_at"], "last_updated": memory["last_updated"],
        "can_edit": can_edit(records.principal, memory),
    }


def can_edit(principal: Principal, memory: dict[str, Any]) -> bool:
    if principal.is_admin or memory.get("created_by") == principal.user_id:
        return True
    return principal.role in ("department_head", "manager") and bool(principal.department) \
        and principal.department == memory.get("department")


def list_memories(brain: Brain, principal: Principal, *, q: str | None = None, category: str | None = None,
                  department: str | None = None, project_id: str | None = None, person_id: str | None = None,
                  archived: bool = False, limit: int = 200) -> dict[str, Any]:
    records = Records(brain, principal)
    rows = [m for m in records.memories if bool(m["archived"]) == archived]
    counts = {c: sum(1 for m in rows if m["category"] == c) for c in CATEGORIES}
    if category:
        rows = [m for m in rows if m["category"] == category]
    if department:
        rows = [m for m in rows if m["department"] == department]
    if project_id:
        rows = [m for m in rows if project_id in (m.get("project_ids") or [])]
    if person_id:
        rows = [m for m in rows if person_id in (m.get("employee_ids") or []) or m.get("created_by") == person_id]
    if q and q.strip():
        terms = content_terms(q)
        needle = q.strip().lower()
        scored = []
        for memory in rows:
            body = f"{memory['title']} {memory['description']}"
            overlap = len(terms & content_terms(body)) / len(terms) if terms else 0.0
            if needle in body.lower():
                overlap += 1.0
            if overlap > 0:
                scored.append((overlap, memory))
        scored.sort(key=lambda s: (-s[0], s[1]["date"] or ""), reverse=False)
        rows = [m for _, m in scored]
    else:
        rows = sorted(rows, key=lambda m: m["date"] or "", reverse=True)
    return {"items": [public(m, records) for m in rows[:limit]], "total": len(rows),
            "categories": [{"category": c, "label": label, "count": counts[c]} for c, label in CATEGORIES.items()],
            "archived_count": sum(1 for m in records.memories if m["archived"])}


def _get(brain: Brain, records: Records, memory_id: str) -> dict[str, Any]:
    memory = next((m for m in records.memories if m["id"] == memory_id), None)
    if memory is None:
        raise NotFound("Memory")
    return memory


def get_memory(brain: Brain, principal: Principal, memory_id: str) -> dict[str, Any]:
    records = Records(brain, principal)
    return public(_get(brain, records, memory_id), records)


def _validate(brain: Brain, records: Records, data: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if "title" in data:
        title = str(data["title"] or "").strip()
        if not title:
            raise Invalid("A memory needs a title.")
        out["title"] = title[:200]
    if "description" in data:
        out["description"] = str(data["description"] or "").strip()[:6000]
    if "category" in data:
        if data["category"] not in CATEGORIES:
            raise Invalid("Unknown memory category.")
        out["category"] = data["category"]
    if "date" in data:
        if data["date"] and parse_day(data["date"]) is None:
            raise Invalid("The date must be YYYY-MM-DD.")
        out["date"] = data["date"] or None
    if "department" in data:
        names = {d["name"] for d in records.departments}
        if data["department"] and data["department"] not in names:
            raise Invalid("Unknown department.")
        out["department"] = data["department"] or ""
    if "employee_ids" in data:
        unknown = [e for e in data["employee_ids"] or [] if e not in records.employees]
        if unknown:
            raise Invalid("Unknown employee in the list of related people.")
        out["employee_ids"] = list(dict.fromkeys(data["employee_ids"] or []))
    if "project_ids" in data:
        unknown = [p for p in data["project_ids"] or [] if p not in records.projects]
        if unknown:
            raise Invalid("Unknown project in the list of related projects.")
        out["project_ids"] = list(dict.fromkeys(data["project_ids"] or []))
    if "document_ids" in data:
        hidden = [d for d in data["document_ids"] or [] if d not in records.documents]
        if hidden:
            raise Invalid("A source document was not found among the documents you can open.")
        out["document_ids"] = list(dict.fromkeys(data["document_ids"] or []))
    if "confidence" in data:
        if data["confidence"] not in CONFIDENCE:
            raise Invalid("Confidence must be high, medium or low.")
        out["confidence"] = data["confidence"]
    if "visibility" in data:
        if data["visibility"] not in ("company", "department"):
            raise Invalid("Visibility must be company or department.")
        out["visibility"] = data["visibility"]
    return out


def create_memory(brain: Brain, principal: Principal, data: dict[str, Any]) -> dict[str, Any]:
    records = Records(brain, principal)
    fields = _validate(brain, records, data)
    if "title" not in fields:
        raise Invalid("A memory needs a title.")
    now = now_iso()
    memory = {"id": new_id("mem"), "company_id": principal.company_id, "title": fields["title"],
              "description": fields.get("description", ""),
              "category": fields.get("category", "institutional_knowledge"),
              "date": fields.get("date") or brain.today().isoformat(),
              "department": fields.get("department", principal.department),
              "employee_ids": fields.get("employee_ids", []), "project_ids": fields.get("project_ids", []),
              "document_ids": fields.get("document_ids", []), "confidence": fields.get("confidence", "medium"),
              "visibility": fields.get("visibility", "company"), "archived": 0, "origin": "user",
              "created_by": principal.user_id, "created_at": now, "last_updated": now}
    with brain.store.tx() as tx:
        tx.insert("memories", memory)
        tx.insert("memory_history", {"company_id": principal.company_id, "memory_id": memory["id"],
                                     "action": "created", "changed_by": principal.user_id, "changed_at": now,
                                     "before_state": None, "after_state": {k: memory[k] for k in EDITABLE}})
        audit.record(tx, principal, "memory.create", target_type="memory", target_id=memory["id"],
                     detail={"title": memory["title"], "category": memory["category"]})
        first_source = memory["document_ids"][0] if len(memory["document_ids"]) == 1 else None
        if len(memory["document_ids"]) <= 1 and memory["visibility"] == "company":
            feed.add_activity(tx, principal.company_id, "memory.added", f"Memory added: {memory['title']}",
                              summary=memory["description"][:240], actor_id=principal.user_id,
                              record_type="memory", record_id=memory["id"], document_id=first_source,
                              department=memory["department"])
    return get_memory(brain, principal, memory["id"])


def _editable(brain: Brain, principal: Principal, memory_id: str, action: str) -> tuple[Records, dict[str, Any]]:
    records = Records(brain, principal)
    memory = _get(brain, records, memory_id)
    if not can_edit(principal, memory):
        raise PermissionDenied("Only the author, the department's managers or an administrator can change this "
                               "memory.", action=action, target=memory_id)
    return records, memory


def update_memory(brain: Brain, principal: Principal, memory_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    records, memory = _editable(brain, principal, memory_id, "memory.update")
    fields = {k: v for k, v in _validate(brain, records, changes).items() if memory.get(k) != v}
    if not fields:
        return public(memory, records)
    now = now_iso()
    with brain.store.tx() as tx:
        tx.update("memories", memory_id, {**fields, "last_updated": now})
        tx.insert("memory_history", {"company_id": principal.company_id, "memory_id": memory_id, "action": "edited",
                                     "changed_by": principal.user_id, "changed_at": now,
                                     "before_state": {k: memory.get(k) for k in fields}, "after_state": fields})
        audit.record(tx, principal, "memory.update", target_type="memory", target_id=memory_id,
                     detail={"title": memory["title"], "fields": sorted(fields)})
    return get_memory(brain, principal, memory_id)


def set_archived(brain: Brain, principal: Principal, memory_id: str, archived: bool) -> dict[str, Any]:
    _records, memory = _editable(brain, principal, memory_id, "memory.archive")
    now = now_iso()
    with brain.store.tx() as tx:
        tx.update("memories", memory_id, {"archived": 1 if archived else 0, "last_updated": now})
        tx.insert("memory_history", {"company_id": principal.company_id, "memory_id": memory_id,
                                     "action": "archived" if archived else "restored",
                                     "changed_by": principal.user_id, "changed_at": now,
                                     "before_state": {"archived": bool(memory["archived"])},
                                     "after_state": {"archived": archived}})
        audit.record(tx, principal, "memory.archive" if archived else "memory.restore", target_type="memory",
                     target_id=memory_id, detail={"title": memory["title"]})
    return get_memory(brain, principal, memory_id)


def history(brain: Brain, principal: Principal, memory_id: str) -> list[dict[str, Any]]:
    records = Records(brain, principal)
    _get(brain, records, memory_id)
    rows = brain.store.all("SELECT * FROM memory_history WHERE memory_id = ? ORDER BY changed_at DESC, id DESC",
                           (memory_id,))
    return [{"id": r["id"], "action": r["action"], "changed_by": records.person(r.get("changed_by")),
             "changed_at": r["changed_at"], "before": r.get("before_state"), "after": r.get("after_state")}
            for r in rows]
