"""People and organisational intelligence: the directory, profiles and expertise search.

Expertise is never inferred from personal characteristics. A person is returned for a topic only because of
professional, documented evidence the caller is allowed to see: a role on a project, a document they wrote, a
meeting they attended, a decision they own, a memory record that names them, or the expertise recorded in the
directory. Each result lists that evidence.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..access import ROLE_LABELS, Principal
from ..errors import NotFound
from ..textproc.text import content_terms
from .view import Records

if TYPE_CHECKING:
    from ..runtime import Brain

_NOISE = frozenset({"experience", "expert", "expertise", "know", "knows", "knowledge", "help", "familiar", "skill",
                    "skilled", "worked", "work", "person", "people", "someone", "anyone", "colleague", "team"})
WEIGHTS = {"project_lead": 3.0, "project_sponsor": 1.5, "project_member": 1.0, "author": 2.0, "directory": 2.0,
           "meeting": 0.75, "memory": 1.0, "decision": 1.0}
MIN_OVERLAP = 0.5


def _overlap(query: set[str], text: str) -> float:
    if not query:
        return 0.0
    return len(query & content_terms(text)) / len(query)


def _relation_evidence(records: Records, source: str, rtypes: tuple[str, ...], target: str) -> dict[str, Any] | None:
    for relation in records.relations:
        if relation["source_id"] == source and relation["target_id"] == target and relation["type"] in rtypes \
                and relation["evidence_document_id"]:
            doc = records.documents.get(relation["evidence_document_id"])
            if doc:
                return {"document_id": doc["id"], "document_title": doc["title"],
                        "quote": relation["evidence_quote"], "start": relation["evidence_start"],
                        "end": relation["evidence_end"]}
    return None


def expertise_search(brain: Brain, records: Records, query: str, limit: int = 8) -> list[dict[str, Any]]:
    """People with documented evidence for ``query``, best first, each with the evidence that put them there."""
    terms = {t for t in content_terms(query) if t not in _NOISE}
    if not terms:
        return []
    found: dict[str, list[dict[str, Any]]] = {}

    def add(employee_id: str | None, kind: str, overlap: float, label: str, text: str, *, record: dict[str, str],
            evidence: dict[str, Any] | None = None, date: str | None = None) -> None:
        if not employee_id or employee_id not in records.employees or overlap < MIN_OVERLAP:
            return
        found.setdefault(employee_id, []).append({
            "kind": kind, "label": label, "text": text, "weight": round(WEIGHTS[kind] * overlap, 3),
            "record": record, "evidence": evidence, "date": date})

    for person in records.employees.values():
        for skill in person.get("expertise") or []:
            add(person["id"], "directory", _overlap(terms, skill), "Documented expertise", skill,
                record={"type": "employee", "id": person["id"], "title": person["name"]})

    members: dict[str, list[str]] = {}
    for row in brain.store.all("SELECT project_id, employee_id FROM project_members WHERE company_id = ?",
                               (records.company_id,)):
        members.setdefault(row["project_id"], []).append(row["employee_id"])
    for project in records.projects.values():
        overlap = _overlap(terms, f"{project['name']} {' '.join(project.get('aliases') or [])} "
                                  f"{project['description']}")
        if overlap < MIN_OVERLAP:
            continue
        record = {"type": "project", "id": project["id"], "title": project["name"]}
        node = f"project:{project['id']}"
        roles = [(project.get("lead_id"), "project_lead", "Project lead", ("MANAGES",)),
                 (project.get("sponsor_id"), "project_sponsor", "Executive sponsor", ("SPONSORS",))]
        roles += [(m, "project_member", "Project team member", ("MEMBER_OF",)) for m in members.get(project["id"], [])]
        for employee_id, kind, label, rtypes in roles:
            if not employee_id:
                continue
            add(employee_id, kind, overlap, label, f"{label} of {project['name']}", record=record,
                evidence=_relation_evidence(records, f"employee:{employee_id}", rtypes, node),
                date=project.get("last_update"))

    for doc in records.documents.values():
        if not doc.get("owner_id"):
            continue
        overlap = _overlap(terms, f"{doc['title']} {' '.join(doc.get('keywords') or [])}")
        add(doc["owner_id"], "author", overlap, "Author", f"Author of \"{doc['title']}\"",
            record={"type": "document", "id": doc["id"], "title": doc["title"]},
            evidence=_relation_evidence(records, f"employee:{doc['owner_id']}", ("AUTHORED",),
                                        f"document:{doc['id']}"), date=doc.get("doc_date"))

    for meeting in records.meetings:
        topics = " ".join(t["title"] for t in meeting.get("topics") or [])
        overlap = _overlap(terms, f"{meeting['title']} {topics}")
        if overlap < MIN_OVERLAP:
            continue
        for person in meeting.get("participants") or []:
            add(person.get("employee_id"), "meeting", overlap, "Meeting participant",
                f"Attended \"{meeting['title']}\"",
                record={"type": "meeting", "id": meeting["id"], "title": meeting["title"]},
                evidence=_relation_evidence(records, f"employee:{person.get('employee_id')}", ("ATTENDED",),
                                            f"meeting:{meeting['id']}"), date=meeting.get("date"))

    for memory in records.memories:
        if memory["archived"]:
            continue
        overlap = _overlap(terms, f"{memory['title']} {memory['description']}")
        for employee_id in memory.get("employee_ids") or []:
            add(employee_id, "memory", overlap, "Named in a memory record", memory["title"],
                record={"type": "memory", "id": memory["id"], "title": memory["title"]}, date=memory.get("date"))

    for decision in records.decisions:
        overlap = _overlap(terms, f"{decision['title']} {decision['description']}")
        add(decision.get("owner_id"), "decision", overlap, "Decision owner", decision["title"],
            record={"type": "decision", "id": decision["id"], "title": decision["title"]}, date=decision.get("date"))

    results = []
    for employee_id, evidence in found.items():
        evidence.sort(key=lambda e: -e["weight"])
        person = records.employees[employee_id]
        score = sum(e["weight"] for e in evidence[:6])
        results.append({"person": public_person(person), "score": round(score, 3), "evidence": evidence[:6],
                        "evidence_count": len(evidence)})
    results.sort(key=lambda r: (-r["score"], r["person"]["name"]))
    return results[:limit]


def public_person(person: dict[str, Any]) -> dict[str, Any]:
    return {"id": person["id"], "name": person["name"], "email": person["email"], "title": person["title"],
            "department": person["department"], "role": person["role"],
            "role_label": ROLE_LABELS.get(person["role"], person["role"]), "manager_id": person.get("manager_id"),
            "is_executive": bool(person["is_executive"]), "expertise": person.get("expertise") or [],
            "responsibilities": person.get("responsibilities") or "", "location": person.get("location") or "",
            "active": bool(person["active"]), "can_sign_in": bool(person["can_sign_in"])}


def list_people(brain: Brain, principal: Principal, *, q: str | None = None,
                department: str | None = None) -> dict[str, Any]:
    records = Records(brain, principal)
    projects_of: dict[str, list[dict[str, str]]] = {}
    for project in records.projects.values():
        for employee_id, role in ((project.get("lead_id"), "lead"), (project.get("sponsor_id"), "sponsor")):
            if employee_id:
                projects_of.setdefault(employee_id, []).append({"id": project["id"], "name": project["name"],
                                                                "role": role})
    for row in brain.store.all("SELECT project_id, employee_id FROM project_members WHERE company_id = ?",
                               (principal.company_id,)):
        project = records.projects.get(row["project_id"])
        if project:
            projects_of.setdefault(row["employee_id"], []).append({"id": project["id"], "name": project["name"],
                                                                   "role": "member"})
    authored: dict[str, int] = {}
    for doc in records.documents.values():
        if doc.get("owner_id"):
            authored[doc["owner_id"]] = authored.get(doc["owner_id"], 0) + 1
    items = []
    needle = (q or "").strip().lower()
    for person in records.employees.values():
        if not person["active"]:
            continue
        if department and person["department"] != department:
            continue
        haystack = " ".join([person["name"], person["title"], person["department"], person["email"],
                             " ".join(person.get("expertise") or []), person.get("responsibilities") or ""]).lower()
        if needle and needle not in haystack:
            continue
        item = public_person(person)
        item["projects"] = projects_of.get(person["id"], [])
        item["documents_authored"] = authored.get(person["id"], 0)
        items.append(item)
    departments = [{"id": d["id"], "name": d["name"], "head_id": d.get("head_id"),
                    "head_name": records.name(d.get("head_id")), "headcount": d["headcount"],
                    "description": d["description"],
                    "listed": sum(1 for p in records.employees.values() if p["department"] == d["name"])}
                   for d in records.departments]
    return {"items": items, "total": len(items), "departments": departments}


def profile(brain: Brain, principal: Principal, employee_id: str) -> dict[str, Any]:
    records = Records(brain, principal)
    person = records.employees.get(employee_id)
    if person is None:
        raise NotFound("Person")
    out = public_person(person)
    manager = records.employees.get(person.get("manager_id") or "")
    out["manager"] = {"id": manager["id"], "name": manager["name"], "title": manager["title"]} if manager else None
    out["reports"] = [{"id": p["id"], "name": p["name"], "title": p["title"]}
                      for p in records.employees.values() if p.get("manager_id") == employee_id]
    projects = []
    for project in records.projects.values():
        for pid, role in ((project.get("lead_id"), "Project lead"), (project.get("sponsor_id"), "Executive sponsor")):
            if pid == employee_id:
                projects.append({"id": project["id"], "name": project["name"], "role": role,
                                 "status": project["status"], "health": project["health"]})
    for row in brain.store.all("SELECT project_id FROM project_members WHERE company_id = ? AND employee_id = ?",
                               (principal.company_id, employee_id)):
        project = records.projects.get(row["project_id"])
        if project:
            projects.append({"id": project["id"], "name": project["name"], "role": "Team member",
                             "status": project["status"], "health": project["health"]})
    out["projects"] = projects
    out["documents"] = [{"id": d["id"], "title": d["title"], "doc_type": d["doc_type"], "date": d.get("doc_date"),
                         "department": d["department"]}
                        for d in sorted(records.documents.values(), key=lambda d: d.get("doc_date") or "",
                                        reverse=True) if d.get("owner_id") == employee_id]
    out["meetings"] = [{"id": m["id"], "title": m["title"], "date": m["date"], "department": m["department"],
                        "chaired": m.get("chair_id") == employee_id}
                       for m in records.meetings
                       if any(p.get("employee_id") == employee_id for p in m.get("participants") or [])]
    out["decisions"] = [{"id": d["id"], "title": d["title"], "date": d["date"],
                         "role": "owner" if d.get("owner_id") == employee_id else "decided"}
                        for d in records.decisions
                        if d.get("owner_id") == employee_id or employee_id in (d.get("decided_by") or [])]
    out["action_items"] = [{"id": a["id"], "text": a["text"], "deadline": a["deadline"], "status": a["status"],
                            "meeting_id": a.get("meeting_id")}
                           for a in records.action_items if a.get("owner_id") == employee_id]
    out["knowledge_contributions"] = [
        {"id": m["id"], "title": m["title"], "category": m["category"], "date": m["date"],
         "role": "author" if m.get("created_by") == employee_id else "named"}
        for m in records.memories if not m["archived"]
        and (m.get("created_by") == employee_id or employee_id in (m.get("employee_ids") or []))]
    out["counts"] = {"projects": len(projects), "documents": len(out["documents"]), "meetings": len(out["meetings"]),
                     "decisions": len(out["decisions"]), "knowledge_contributions": len(out["knowledge_contributions"])}
    return out
