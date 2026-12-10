"""Projects and the directory records around them (suppliers, customers, contracts, processes).

Project and directory records are company-wide. What hangs off them (documents, meetings, decisions, contracts) is
filtered by the caller's access, so two users can see different timelines for the same project.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..access import Principal
from ..errors import NotFound
from ..pipeline.classify import DOC_TYPES
from ..timeutil import parse_day
from .view import Records

if TYPE_CHECKING:
    from ..runtime import Brain

STATUS_LABELS = {"in_progress": "In progress", "completed": "Completed", "planned": "Planned", "on_hold": "On hold"}
HEALTH_LABELS = {"on_track": "On track", "delayed": "Delayed", "behind": "Behind schedule",
                 "over_budget": "Over budget", "at_risk": "At risk", "completed": "Completed"}


def _project_documents(records: Records, project_id: str) -> list[dict[str, Any]]:
    node = f"project:{project_id}"
    linked = {r["source_id"].split(":", 1)[1] for r in records.relations
              if r["type"] == "MENTIONS" and r["target_id"] == node and r["source_id"].startswith("document:")}
    out = []
    for doc in records.documents.values():
        primary = doc.get("project_id") == project_id
        if primary or doc["id"] in linked:
            out.append({"id": doc["id"], "title": doc["title"], "doc_type": doc["doc_type"],
                        "doc_type_label": DOC_TYPES.get(doc["doc_type"], "Other"), "date": doc.get("doc_date"),
                        "department": doc["department"], "primary": primary,
                        "superseded": doc.get("superseded_by") is not None})
    out.sort(key=lambda d: (not d["primary"], d["date"] or ""), reverse=False)
    out.sort(key=lambda d: (d["primary"], d["date"] or ""), reverse=True)
    return out


def _project_meetings(records: Records, project_id: str) -> list[dict[str, Any]]:
    return [{"id": m["id"], "title": m["title"], "date": m["date"], "department": m["department"],
             "meeting_type": m["meeting_type"]}
            for m in records.meetings if project_id in (m.get("project_ids") or [])]


def _last_activity(project: dict[str, Any], documents: list[dict[str, Any]], meetings: list[dict[str, Any]],
                   decisions: list[dict[str, Any]]) -> str | None:
    dates = [project.get("last_update")]
    dates += [d["date"] for d in documents if d["primary"]]
    dates += [m["date"] for m in meetings]
    dates += [d["date"] for d in decisions]
    known = sorted(d for d in dates if d)
    return known[-1] if known else None


def public_project(brain: Brain, records: Records, project: dict[str, Any], *, detail: bool = False) -> dict[str, Any]:
    documents = _project_documents(records, project["id"])
    meetings = _project_meetings(records, project["id"])
    decisions = [d for d in records.decisions if d.get("project_id") == project["id"]]
    last = _last_activity(project, documents, meetings, decisions)
    today = brain.today()
    last_day = parse_day(last)
    days = (today - last_day).days if last_day else None
    out = {
        "id": project["id"], "name": project["name"], "department": project["department"],
        "lead": records.person(project.get("lead_id")), "sponsor": records.person(project.get("sponsor_id")),
        "status": project["status"], "status_label": STATUS_LABELS.get(project["status"], project["status"]),
        "health": project["health"], "health_label": HEALTH_LABELS.get(project["health"], project["health"]),
        "summary": project["summary"], "description": project["description"], "budget_eur": project["budget_eur"],
        "start_date": project.get("start_date"), "target_date": project.get("target_date"),
        "last_update": last, "days_since_update": days,
        "stale": bool(project["status"] == "in_progress" and days is not None and days > 30),
        "source": project["source"],
        "counts": {"documents": len(documents), "meetings": len(meetings), "decisions": len(decisions)},
    }
    if not detail:
        return out
    members = [records.person(r["employee_id"]) for r in brain.store.all(
        "SELECT employee_id FROM project_members WHERE company_id = ? AND project_id = ?",
        (records.company_id, project["id"]))]
    node = f"project:{project['id']}"
    suppliers, customers = [], []
    for relation in records.relations:
        if relation["source_id"] != node or relation["evidence_document_id"]:
            continue
        ref = relation["target_id"].split(":", 1)[1]
        if relation["type"] == "USES" and ref in records.suppliers:
            suppliers.append({"id": ref, "name": records.suppliers[ref]["name"]})
        if relation["type"] == "SERVES" and ref in records.customers:
            customers.append({"id": ref, "name": records.customers[ref]["name"]})
    actions = [{"id": a["id"], "text": a["text"], "owner": records.person(a.get("owner_id")),
                "deadline": a["deadline"], "status": a["status"], "meeting_id": a.get("meeting_id"),
                "overdue": bool(a["status"] == "open" and a["deadline"] and a["deadline"] < today.isoformat())}
               for a in records.action_items if a.get("project_id") == project["id"]]
    memories = [{"id": m["id"], "title": m["title"], "category": m["category"], "date": m["date"]}
                for m in records.memories if not m["archived"] and project["id"] in (m.get("project_ids") or [])]
    timeline: list[dict[str, Any]] = []
    for doc in documents:
        if doc["primary"]:
            timeline.append({"date": doc["date"], "kind": "document", "id": doc["id"], "title": doc["title"],
                             "detail": doc["doc_type_label"]})
    for meeting in meetings:
        timeline.append({"date": meeting["date"], "kind": "meeting", "id": meeting["id"], "title": meeting["title"],
                         "detail": "Meeting"})
    for decision in decisions:
        timeline.append({"date": decision["date"], "kind": "decision", "id": decision["id"],
                         "title": decision["title"], "detail": "Decision"})
    for memory in memories:
        timeline.append({"date": memory["date"], "kind": "memory", "id": memory["id"], "title": memory["title"],
                         "detail": "Memory"})
    timeline.sort(key=lambda e: e["date"] or "", reverse=True)
    out.update({
        "members": [m for m in members if m], "suppliers": suppliers, "customers": customers,
        "documents": documents, "meetings": meetings,
        "decisions": [{"id": d["id"], "title": d["title"], "date": d["date"], "status": d["status"],
                       "owner": records.person(d.get("owner_id"))} for d in decisions],
        "action_items": actions, "memories": memories, "timeline": timeline,
    })
    return out


def list_projects(brain: Brain, principal: Principal, *, q: str | None = None, department: str | None = None,
                  status: str | None = None) -> dict[str, Any]:
    records = Records(brain, principal)
    items = []
    needle = (q or "").strip().lower()
    for project in records.projects.values():
        if department and project["department"] != department:
            continue
        if status and project["status"] != status:
            continue
        if needle and needle not in f"{project['name']} {project['summary']} {project['description']}".lower():
            continue
        items.append(public_project(brain, records, project))
    return {"items": items, "total": len(items),
            "active": sum(1 for p in items if p["status"] == "in_progress")}


def get_project(brain: Brain, principal: Principal, project_id: str) -> dict[str, Any]:
    records = Records(brain, principal)
    project = records.projects.get(project_id)
    if project is None:
        raise NotFound("Project")
    return public_project(brain, records, project, detail=True)


# ---------------------------------------------------------------------------------------------- directory
def _linked_documents(records: Records, node: str) -> list[dict[str, Any]]:
    linked = {r["source_id"].split(":", 1)[1] for r in records.relations
              if r["type"] in ("MENTIONS", "REFERENCES") and r["target_id"] == node
              and r["source_id"].startswith("document:")}
    docs = [records.documents[d] for d in linked if d in records.documents]
    docs.sort(key=lambda d: d.get("doc_date") or "", reverse=True)
    return [{"id": d["id"], "title": d["title"], "doc_type": d["doc_type"], "date": d.get("doc_date")} for d in docs]


def _linked_projects(records: Records, node: str, rtype: str) -> list[dict[str, Any]]:
    """Projects with a ``rtype`` edge to ``node`` (USES for suppliers, SERVES for customers)."""
    ids = [r["source_id"].split(":", 1)[1] for r in records.relations
           if r["type"] == rtype and r["target_id"] == node and not r["evidence_document_id"]]
    return [{"id": i, "name": records.projects[i]["name"]} for i in ids if i in records.projects]


def list_suppliers(brain: Brain, principal: Principal) -> list[dict[str, Any]]:
    records = Records(brain, principal)
    contracts: dict[str, list[dict[str, Any]]] = {}
    for contract in records.contracts:
        if contract["counterparty_type"] == "supplier" and contract.get("counterparty_id"):
            contracts.setdefault(contract["counterparty_id"], []).append(public_contract(brain, records, contract))
    return [{"id": s["id"], "name": s["name"], "country": s["country"], "supplies": s["supplies"],
             "status": s["status"], "notes": s["notes"], "source": s["source"],
             "contracts": contracts.get(s["id"], []),
             "projects": _linked_projects(records, f"supplier:{s['id']}", "USES"),
             "documents": len(_linked_documents(records, f"supplier:{s['id']}"))}
            for s in records.suppliers.values()]


def get_supplier(brain: Brain, principal: Principal, supplier_id: str) -> dict[str, Any]:
    records = Records(brain, principal)
    supplier = records.suppliers.get(supplier_id)
    if supplier is None:
        raise NotFound("Supplier")
    node = f"supplier:{supplier_id}"
    projects = _linked_projects(records, node, "USES")
    return {"id": supplier["id"], "name": supplier["name"], "country": supplier["country"],
            "supplies": supplier["supplies"], "status": supplier["status"], "notes": supplier["notes"],
            "source": supplier["source"],
            "contracts": [public_contract(brain, records, c) for c in records.contracts
                          if c["counterparty_type"] == "supplier" and c.get("counterparty_id") == supplier_id],
            "projects": projects, "documents": _linked_documents(records, node)}


def list_customers(brain: Brain, principal: Principal) -> list[dict[str, Any]]:
    records = Records(brain, principal)
    return [{"id": c["id"], "name": c["name"], "city": c["city"], "country": c["country"], "segment": c["segment"],
             "revenue_share": c.get("revenue_share"), "account_manager": records.person(c.get("account_manager_id")),
             "notes": c["notes"], "source": c["source"],
             "projects": _linked_projects(records, f"customer:{c['id']}", "SERVES"),
             "documents": len(_linked_documents(records, f"customer:{c['id']}"))}
            for c in sorted(records.customers.values(), key=lambda c: -(c.get("revenue_share") or 0))]


def get_customer(brain: Brain, principal: Principal, customer_id: str) -> dict[str, Any]:
    records = Records(brain, principal)
    customer = records.customers.get(customer_id)
    if customer is None:
        raise NotFound("Customer")
    node = f"customer:{customer_id}"
    projects = _linked_projects(records, node, "SERVES")
    return {"id": customer["id"], "name": customer["name"], "city": customer["city"],
            "country": customer["country"], "segment": customer["segment"],
            "revenue_share": customer.get("revenue_share"),
            "account_manager": records.person(customer.get("account_manager_id")), "notes": customer["notes"],
            "source": customer["source"], "projects": projects, "documents": _linked_documents(records, node)}


def public_contract(brain: Brain, records: Records, contract: dict[str, Any]) -> dict[str, Any]:
    end = parse_day(contract.get("end_date"))
    days = (end - brain.today()).days if end else None
    party = None
    if contract["counterparty_type"] == "supplier" and contract.get("counterparty_id") in records.suppliers:
        party = {"type": "supplier", "id": contract["counterparty_id"],
                 "name": records.suppliers[contract["counterparty_id"]]["name"]}
    elif contract["counterparty_type"] == "customer" and contract.get("counterparty_id") in records.customers:
        party = {"type": "customer", "id": contract["counterparty_id"],
                 "name": records.customers[contract["counterparty_id"]]["name"]}
    return {"id": contract["id"], "title": contract["title"], "contract_type": contract["contract_type"],
            "counterparty": party, "document_id": contract.get("document_id"),
            "owner": records.person(contract.get("owner_id")), "start_date": contract.get("start_date"),
            "end_date": contract.get("end_date"), "days_to_expiry": days,
            "expiring_soon": bool(days is not None and 0 <= days <= 60), "payment_terms": contract.get("payment_terms"),
            "notice_days": contract.get("notice_days"), "status": contract["status"]}


def list_contracts(brain: Brain, principal: Principal) -> list[dict[str, Any]]:
    records = Records(brain, principal)
    return [public_contract(brain, records, c) for c in records.contracts]


def list_processes(brain: Brain, principal: Principal) -> list[dict[str, Any]]:
    records = Records(brain, principal)
    out = []
    for process in records.processes.values():
        doc = records.documents.get(process.get("document_id") or "")
        out.append({"id": process["id"], "name": process["name"], "department": process["department"],
                    "owner": records.person(process.get("owner_id")), "description": process["description"],
                    "document": {"id": doc["id"], "title": doc["title"]} if doc else None})
    return out
