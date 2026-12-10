"""Knowledge graph queries.

The graph shown to a caller is built from rows they are allowed to see: a node is included only when its record is
visible to them, and an edge only when both ends are visible and its evidence document (if it has one) is too. A
restricted document therefore leaves no trace, not as a node, not as an edge, not in a degree count.

Edge rows with the same ends and type are merged into one edge that knows how many evidence sentences support it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..access import Principal
from ..errors import NotFound
from ..knowledge.view import Records
from ..pipeline.classify import DOC_TYPES
from .build import ENTITY_TYPES, RELATION_TYPES

if TYPE_CHECKING:
    from ..runtime import Brain

TYPE_LABELS = {"employee": "Employee", "department": "Department", "project": "Project", "supplier": "Supplier",
               "customer": "Customer", "document": "Document", "meeting": "Meeting", "contract": "Contract",
               "decision": "Decision", "process": "Business process"}
RELATION_LABELS = {
    "WORKS_IN": "works in", "LEADS": "leads", "MANAGES": "manages", "SPONSORS": "sponsors",
    "MEMBER_OF": "member of", "USES": "uses", "SERVES": "serves", "HAS_CONTRACT": "has contract", "OWNS": "owns",
    "AUTHORED": "authored", "ATTENDED": "attended", "DISCUSSES": "discusses", "DECIDED_IN": "decided in",
    "AFFECTS": "affects", "ASSIGNED_TO": "assigned to", "CONCERNS": "concerns", "REFERENCES": "references",
    "SUPERSEDES": "supersedes", "MENTIONS": "mentions",
}


def _subtitle(records: Records, node: dict[str, Any]) -> str:
    kind, ref = node["type"], node["ref_id"]
    if kind == "employee":
        person = records.employees.get(ref)
        return person["title"] if person else ""
    if kind == "project":
        project = records.projects.get(ref)
        return project["status"].replace("_", " ") if project else ""
    if kind == "document":
        doc = records.documents.get(ref)
        return DOC_TYPES.get(doc["doc_type"], "Document") if doc else ""
    if kind == "supplier":
        supplier = records.suppliers.get(ref)
        return supplier["supplies"] if supplier else ""
    if kind == "customer":
        customer = records.customers.get(ref)
        return customer["segment"] if customer else ""
    if kind == "meeting":
        meeting = next((m for m in records.meetings if m["id"] == ref), None)
        return meeting["date"] or "" if meeting else ""
    if kind == "decision":
        decision = next((d for d in records.decisions if d["id"] == ref), None)
        return decision["date"] or "" if decision else ""
    if kind == "contract":
        contract = next((c for c in records.contracts if c["id"] == ref), None)
        return f"ends {contract['end_date']}" if contract and contract.get("end_date") else ""
    if kind == "process":
        return node.get("department") or ""
    return ""


def _merged_edges(records: Records) -> dict[tuple[str, str, str], dict[str, Any]]:
    edges: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in records.relations:
        key = (row["source_id"], row["type"], row["target_id"])
        edge = edges.setdefault(key, {
            "id": f"{row['source_id']}|{row['type']}|{row['target_id']}", "source": row["source_id"],
            "target": row["target_id"], "type": row["type"], "label": RELATION_LABELS.get(row["type"], row["type"]),
            "evidence_count": 0, "origins": set(), "confidence": 0.0})
        if row["evidence_document_id"]:
            edge["evidence_count"] += 1
        edge["origins"].add(row["origin"])
        edge["confidence"] = max(edge["confidence"], row["confidence"] or 0.0)
    return edges


def _edge_out(edge: dict[str, Any]) -> dict[str, Any]:
    origins = edge["origins"]
    origin = "seed" if "seed" in origins else "user" if "user" in origins else "extracted"
    return {"id": edge["id"], "source": edge["source"], "target": edge["target"], "type": edge["type"],
            "label": edge["label"], "evidence_count": edge["evidence_count"],
            "has_evidence": edge["evidence_count"] > 0, "origin": origin,
            "confidence": round(edge["confidence"], 2)}


def graph(brain: Brain, principal: Principal, *, types: list[str] | None = None,
          relation_types: list[str] | None = None, department: str | None = None, q: str | None = None,
          focus: str | None = None, depth: int = 1, limit: int = 400) -> dict[str, Any]:
    """Nodes and edges for the canvas, filtered by entity type, relation type, department, search or focus."""
    records = Records(brain, principal)
    nodes = records.visible_nodes
    edges = _merged_edges(records)
    wanted_types = {t for t in (types or []) if t in ENTITY_TYPES} or set(ENTITY_TYPES)
    wanted_relations = {r for r in (relation_types or []) if r in RELATION_TYPES} or set(RELATION_TYPES)
    kept_nodes = {node_id for node_id, node in nodes.items() if node["type"] in wanted_types}
    kept_edges = [e for e in edges.values() if e["type"] in wanted_relations and e["source"] in kept_nodes
                  and e["target"] in kept_nodes]
    adjacency: dict[str, set[str]] = {}
    for edge in kept_edges:
        adjacency.setdefault(edge["source"], set()).add(edge["target"])
        adjacency.setdefault(edge["target"], set()).add(edge["source"])

    matches: list[str] = []
    selection: set[str] | None = None
    if focus:
        if focus not in nodes:
            raise NotFound("Graph node")
        depth = max(1, min(int(depth), 3))
        selection = {focus}
        frontier = {focus}
        for _ in range(depth):
            frontier = {n for f in frontier for n in adjacency.get(f, set())} - selection
            selection |= frontier
        selection &= kept_nodes | {focus}
    if q and q.strip():
        needle = q.strip().lower()
        matches = [node_id for node_id in kept_nodes
                   if needle in nodes[node_id]["name"].lower()
                   or any(needle in alias.lower() for alias in nodes[node_id].get("aliases") or [])]
        found = set(matches)
        for node_id in matches:
            found |= adjacency.get(node_id, set())
        selection = found if selection is None else selection & found
    if department:
        core = {node_id for node_id in kept_nodes if nodes[node_id].get("department") == department}
        around = set(core)
        for node_id in core:
            around |= adjacency.get(node_id, set())
        selection = around if selection is None else selection & around
    if selection is not None:
        kept_nodes &= selection
        kept_edges = [e for e in kept_edges if e["source"] in kept_nodes and e["target"] in kept_nodes]

    degree: dict[str, int] = {}
    for edge in kept_edges:
        degree[edge["source"]] = degree.get(edge["source"], 0) + 1
        degree[edge["target"]] = degree.get(edge["target"], 0) + 1
    ordered = sorted(kept_nodes, key=lambda n: (-degree.get(n, 0), nodes[n]["name"]))
    truncated = len(ordered) > limit
    if truncated:
        keep = set(ordered[:limit]) | ({focus} if focus else set())
        ordered = [n for n in ordered if n in keep]
        kept_edges = [e for e in kept_edges if e["source"] in keep and e["target"] in keep]
    node_out = [{"id": n, "type": nodes[n]["type"], "type_label": TYPE_LABELS[nodes[n]["type"]],
                 "ref_id": nodes[n]["ref_id"], "label": nodes[n]["name"],
                 "department": nodes[n].get("department") or "", "subtitle": _subtitle(records, nodes[n]),
                 "degree": degree.get(n, 0)} for n in ordered]
    by_type: dict[str, int] = {}
    for node in node_out:
        by_type[node["type"]] = by_type.get(node["type"], 0) + 1
    by_relation: dict[str, int] = {}
    for edge in kept_edges:
        by_relation[edge["type"]] = by_relation.get(edge["type"], 0) + 1
    return {
        "nodes": node_out, "edges": [_edge_out(e) for e in kept_edges],
        "stats": {"nodes": len(node_out), "edges": len(kept_edges),
                  "evidence_backed_edges": sum(1 for e in kept_edges if e["evidence_count"] > 0),
                  "by_type": [{"type": t, "label": TYPE_LABELS[t], "count": by_type.get(t, 0)} for t in ENTITY_TYPES],
                  "by_relation": [{"type": r, "label": RELATION_LABELS[r], "count": by_relation[r]}
                                  for r in RELATION_TYPES if r in by_relation]},
        "focus": focus, "depth": depth if focus else None, "matches": matches, "truncated": truncated,
    }


def _record_summary(brain: Brain, records: Records, node: dict[str, Any]) -> dict[str, Any]:
    """The facts shown at the top of the detail panel, by node type."""
    kind, ref = node["type"], node["ref_id"]
    if kind == "employee":
        person = records.employees.get(ref) or {}
        return {"title": person.get("title", ""), "department": person.get("department", ""),
                "email": person.get("email", ""), "responsibilities": person.get("responsibilities", ""),
                "expertise": person.get("expertise") or [], "url": f"/people/{ref}"}
    if kind == "department":
        department = next((d for d in records.departments if d["id"] == ref), {})
        return {"headcount": department.get("headcount"), "head": records.person(department.get("head_id")),
                "description": department.get("description", ""), "url": f"/people?department={node['name']}"}
    if kind == "project":
        project = records.projects.get(ref) or {}
        return {"status": project.get("status", ""), "health": project.get("health", ""),
                "summary": project.get("summary", ""), "lead": records.person(project.get("lead_id")),
                "sponsor": records.person(project.get("sponsor_id")), "last_update": project.get("last_update"),
                "url": f"/projects/{ref}"}
    if kind == "supplier":
        supplier = records.suppliers.get(ref) or {}
        return {"country": supplier.get("country", ""), "supplies": supplier.get("supplies", ""),
                "status": supplier.get("status", ""), "notes": supplier.get("notes", ""), "url": None}
    if kind == "customer":
        customer = records.customers.get(ref) or {}
        return {"city": customer.get("city", ""), "country": customer.get("country", ""),
                "segment": customer.get("segment", ""), "revenue_share": customer.get("revenue_share"),
                "account_manager": records.person(customer.get("account_manager_id")), "url": None}
    if kind == "document":
        doc = records.documents.get(ref) or {}
        return {"doc_type": doc.get("doc_type", ""), "doc_type_label": DOC_TYPES.get(doc.get("doc_type", ""), ""),
                "department": doc.get("department", ""), "date": doc.get("doc_date"),
                "owner": records.person(doc.get("owner_id")), "summary": doc.get("summary", ""),
                "superseded": doc.get("superseded_by") is not None, "url": f"/documents/{ref}"}
    if kind == "meeting":
        meeting = next((m for m in records.meetings if m["id"] == ref), {})
        return {"date": meeting.get("date"), "department": meeting.get("department", ""),
                "chair": records.person(meeting.get("chair_id")), "summary": meeting.get("summary", ""),
                "url": f"/meetings/{ref}"}
    if kind == "decision":
        decision = next((d for d in records.decisions if d["id"] == ref), {})
        return {"date": decision.get("date"), "status": decision.get("status", ""),
                "description": decision.get("description", ""), "owner": records.person(decision.get("owner_id")),
                "rationale": decision.get("rationale", ""), "url": f"/decisions/{ref}"}
    if kind == "contract":
        contract = next((c for c in records.contracts if c["id"] == ref), {})
        return {"contract_type": contract.get("contract_type", ""), "start_date": contract.get("start_date"),
                "end_date": contract.get("end_date"), "payment_terms": contract.get("payment_terms"),
                "owner": records.person(contract.get("owner_id")), "document_id": contract.get("document_id"),
                "url": f"/documents/{contract.get('document_id')}" if contract.get("document_id") else None}
    process = records.processes.get(ref) or {}
    return {"department": process.get("department", ""), "description": process.get("description", ""),
            "owner": records.person(process.get("owner_id")), "document_id": process.get("document_id"),
            "url": f"/documents/{process.get('document_id')}" if process.get("document_id") else None}


def node_detail(brain: Brain, principal: Principal, node_id: str) -> dict[str, Any]:
    """One node with its record, its neighbours grouped by type and every edge with its evidence sentences."""
    records = Records(brain, principal)
    nodes = records.visible_nodes
    node = nodes.get(node_id)
    if node is None:
        raise NotFound("Graph node")
    groups: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for row in records.relations:
        if row["source_id"] == node_id:
            other, direction = row["target_id"], "out"
        elif row["target_id"] == node_id:
            other, direction = row["source_id"], "in"
        else:
            continue
        if other not in nodes:
            continue
        key = (row["source_id"], row["type"], row["target_id"], direction)
        edge = groups.setdefault(key, {
            "id": f"{row['source_id']}|{row['type']}|{row['target_id']}", "type": row["type"],
            "label": RELATION_LABELS.get(row["type"], row["type"]), "direction": direction,
            "other": {"id": other, "type": nodes[other]["type"], "label": nodes[other]["name"],
                      "ref_id": nodes[other]["ref_id"]},
            "origins": set(), "evidence": []})
        edge["origins"].add(row["origin"])
        if row["evidence_document_id"]:
            doc = records.documents.get(row["evidence_document_id"])
            if doc:
                edge["evidence"].append({
                    "document_id": doc["id"], "document_title": doc["title"], "quote": row["evidence_quote"] or "",
                    "start": row["evidence_start"], "end": row["evidence_end"], "chunk_id": row["evidence_chunk_id"],
                    "confidence": row["confidence"],
                    "url": f"/documents/{doc['id']}?start={row['evidence_start']}&end={row['evidence_end']}"})
    edges = []
    for edge in groups.values():
        origins = edge.pop("origins")
        edge["origin"] = "seed" if "seed" in origins else "user" if "user" in origins else "extracted"
        edge["evidence_count"] = len(edge["evidence"])
        edge["evidence"] = edge["evidence"][:5]
        edges.append(edge)
    edges.sort(key=lambda e: (e["type"] == "MENTIONS", e["type"], e["other"]["label"]))
    neighbours: dict[str, list[dict[str, Any]]] = {}
    seen: set[str] = set()
    for edge in edges:
        other = edge["other"]
        if other["id"] in seen:
            continue
        seen.add(other["id"])
        neighbours.setdefault(other["type"], []).append({**other, "relation": edge["label"],
                                                         "direction": edge["direction"]})
    return {
        "node": {"id": node_id, "type": node["type"], "type_label": TYPE_LABELS[node["type"]],
                 "ref_id": node["ref_id"], "label": node["name"], "department": node.get("department") or "",
                 "subtitle": _subtitle(records, node), "degree": len(seen)},
        "record": _record_summary(brain, records, node),
        "related": {"documents": neighbours.get("document", []), "people": neighbours.get("employee", []),
                    "projects": neighbours.get("project", []), "decisions": neighbours.get("decision", []),
                    "meetings": neighbours.get("meeting", []), "suppliers": neighbours.get("supplier", []),
                    "customers": neighbours.get("customer", []), "contracts": neighbours.get("contract", []),
                    "departments": neighbours.get("department", []), "processes": neighbours.get("process", [])},
        "edges": edges,
    }


def search_nodes(brain: Brain, principal: Principal, q: str, limit: int = 15) -> list[dict[str, Any]]:
    records = Records(brain, principal)
    needle = q.strip().lower()
    if not needle:
        return []
    found = []
    for node_id, node in records.visible_nodes.items():
        name = node["name"].lower()
        aliases = [a.lower() for a in node.get("aliases") or []]
        if needle in name or any(needle in alias for alias in aliases):
            rank = 0 if name.startswith(needle) else 1 if needle in name else 2
            found.append((rank, node["name"], {"id": node_id, "type": node["type"],
                                               "type_label": TYPE_LABELS[node["type"]], "label": node["name"],
                                               "ref_id": node["ref_id"]}))
    found.sort(key=lambda f: (f[0], f[1]))
    return [f[2] for f in found[:limit]]
