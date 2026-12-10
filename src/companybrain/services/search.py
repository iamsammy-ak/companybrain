"""Global search (the top bar) and the Knowledge Explorer (faceted browse over every kind of record).

Both read through the caller's :class:`~companybrain.knowledge.view.Records` and the permission-scoped search
index, so a hit, a snippet or a facet count can only come from records the caller may see.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..access import Principal
from ..knowledge.memory import CATEGORIES
from ..knowledge.view import Records
from ..pipeline.classify import DOC_TYPES
from ..retrieval.index import SearchIndex
from ..textproc.text import content_terms, sentence_spans, tokenize

if TYPE_CHECKING:
    from ..runtime import Brain

TYPE_LABELS = {"document": "Documents", "meeting": "Meetings", "decision": "Decisions", "memory": "Memories",
               "action_item": "Action items", "project": "Projects", "person": "People", "supplier": "Suppliers",
               "customer": "Customers", "contract": "Contracts", "process": "Processes"}


def _snippet(text: str, terms: set[str], max_chars: int = 220) -> str:
    """The sentence of ``text`` that shares the most terms with the query, trimmed."""
    best, best_score = "", -1
    for start, end in sentence_spans(text):
        sentence = text[start:end]
        if sentence.lstrip().startswith("#"):
            continue
        score = len(terms & content_terms(sentence))
        if score > best_score:
            best, best_score = sentence, score
    best = " ".join(best.split())
    return best if len(best) <= max_chars else best[: max_chars - 1].rsplit(" ", 1)[0] + "…"


def _document_hits(index: SearchIndex, q: str, limit: int) -> list[tuple[float, str, str]]:
    """``(score, document id, snippet)`` for the best-matching visible documents."""
    if not index.n:
        return []
    terms = content_terms(q)
    scores = index.score(tokenize(q))
    best: dict[str, tuple[float, int]] = {}
    for position in scores.argsort()[::-1][:80]:
        score = float(scores[position])
        if score <= 0:
            break
        doc_id = index.chunks[int(position)]["document_id"]
        if doc_id not in best:
            best[doc_id] = (score, int(position))
    needle = q.strip().lower()
    for doc_id, doc in index.docs.items():
        if needle and needle in doc["title"].lower():
            positions = index.by_document.get(doc_id, [])
            previous = best.get(doc_id, (0.0, positions[0] if positions else -1))
            best[doc_id] = (previous[0] + 100.0, previous[1])
    ranked = sorted(best.items(), key=lambda kv: -kv[1][0])[:limit]
    out = []
    for doc_id, (score, position) in ranked:
        text = index.chunks[position]["text"] if position >= 0 else ""
        out.append((score, doc_id, _snippet(text, terms)))
    return out


def _match(q_terms: set[str], needle: str, title: str, body: str = "") -> float:
    score = 0.0
    lowered = title.lower()
    if needle and needle in lowered:
        score += 3.0 if lowered.startswith(needle) else 2.0
    elif needle and needle in body.lower():
        score += 1.0
    if q_terms:
        score += len(q_terms & content_terms(f"{title} {body}")) / len(q_terms)
    return score


def global_search(brain: Brain, principal: Principal, q: str, per_group: int = 5) -> dict[str, Any]:
    """Documents, people, projects, decisions, meetings, memories and organisations matching ``q``."""
    q = (q or "").strip()
    if len(q) < 2:
        return {"query": q, "total": 0, "groups": []}
    records = Records(brain, principal)
    index = brain.index.scope(principal)
    terms = content_terms(q)
    needle = q.lower()
    groups: list[dict[str, Any]] = []

    def add(kind: str, items: list[tuple[float, dict[str, Any]]]) -> None:
        items = [i for i in items if i[0] > 0.34]
        items.sort(key=lambda i: -i[0])
        if items:
            groups.append({"type": kind, "label": TYPE_LABELS[kind], "count": len(items),
                           "items": [item for _, item in items[:per_group]]})

    documents = []
    for score, doc_id, snippet in _document_hits(index, q, per_group * 2):
        doc = index.docs[doc_id]
        documents.append((score, {"type": "document", "id": doc_id, "title": doc["title"],
                                  "subtitle": f"{DOC_TYPES.get(doc['doc_type'], 'Document')} · "
                                              f"{doc.get('department') or 'No department'}",
                                  "snippet": snippet, "url": f"/documents/{doc_id}"}))
    add("document", documents)
    add("person", [(_match(terms, needle, p["name"], f"{p['title']} {' '.join(p.get('expertise') or [])}"),
                    {"type": "person", "id": p["id"], "title": p["name"],
                     "subtitle": f"{p['title']} · {p['department']}", "snippet": p.get("responsibilities") or "",
                     "url": f"/people/{p['id']}"}) for p in records.employees.values() if p["active"]])
    add("project", [(_match(terms, needle, p["name"], f"{p['summary']} {' '.join(p.get('aliases') or [])}"),
                     {"type": "project", "id": p["id"], "title": p["name"],
                      "subtitle": f"{p['department']} · {p['status'].replace('_', ' ')}", "snippet": p["summary"],
                      "url": f"/projects/{p['id']}"}) for p in records.projects.values()])
    add("decision", [(_match(terms, needle, d["title"], d["description"]),
                      {"type": "decision", "id": d["id"], "title": d["title"],
                       "subtitle": f"Decision · {d['date'] or ''}", "snippet": d["description"][:220],
                       "url": f"/decisions/{d['id']}"}) for d in records.decisions])
    add("meeting", [(_match(terms, needle, m["title"], " ".join(t["title"] for t in m.get("topics") or [])),
                     {"type": "meeting", "id": m["id"], "title": m["title"],
                      "subtitle": f"Meeting · {m['date'] or ''} · {m['department']}",
                      "snippet": (m.get("summary") or "")[:220], "url": f"/meetings/{m['id']}"})
                    for m in records.meetings])
    add("memory", [(_match(terms, needle, m["title"], m["description"]),
                    {"type": "memory", "id": m["id"], "title": m["title"],
                     "subtitle": f"{CATEGORIES.get(m['category'], 'Memory')} · {m['date'] or ''}",
                     "snippet": m["description"][:220], "url": f"/memory/{m['id']}"})
                   for m in records.memories if not m["archived"]])
    add("supplier", [(_match(terms, needle, s["name"], f"{s['supplies']} {' '.join(s.get('aliases') or [])}"),
                      {"type": "supplier", "id": s["id"], "title": s["name"],
                       "subtitle": f"Supplier · {s['supplies']}", "snippet": s["notes"],
                       "url": f"/graph?focus=supplier:{s['id']}"}) for s in records.suppliers.values()])
    add("customer", [(_match(terms, needle, c["name"], f"{c['segment']} {' '.join(c.get('aliases') or [])}"),
                      {"type": "customer", "id": c["id"], "title": c["name"],
                       "subtitle": f"Customer · {c['segment']}", "snippet": c["notes"],
                       "url": f"/graph?focus=customer:{c['id']}"}) for c in records.customers.values()])
    return {"query": q, "total": sum(g["count"] for g in groups), "groups": groups}


# ---------------------------------------------------------------------------------------------- explorer
def _all_items(brain: Brain, records: Records) -> list[dict[str, Any]]:
    today = brain.today().isoformat()
    items: list[dict[str, Any]] = []

    def add(kind: str, record_id: str, title: str, text: str, *, department: str = "", date: str | None = None,
            source: str = "", people: list[str | None] | None = None, projects: list[str | None] | None = None,
            url: str | None = None, badge: str = "", simulated: bool = False) -> None:
        items.append({"type": kind, "type_label": TYPE_LABELS[kind], "id": record_id, "title": title, "text": text,
                      "department": department or "", "date": date, "source": source,
                      "people": [p for p in (people or []) if p], "project_ids": [p for p in (projects or []) if p],
                      "url": url, "badge": badge, "simulated": simulated})

    for doc in records.documents.values():
        add("document", doc["id"], doc["title"], f"{doc.get('summary') or ''} {' '.join(doc.get('keywords') or [])}",
            department=doc["department"], date=doc.get("doc_date"), source=doc["source"],
            people=[doc.get("owner_id")] + [p["id"] for p in doc.get("people") or []],
            projects=[doc.get("project_id")], url=f"/documents/{doc['id']}",
            badge="Superseded" if doc.get("superseded_by") else DOC_TYPES.get(doc["doc_type"], "Document"),
            simulated=bool(doc.get("simulated")))
    for meeting in records.meetings:
        add("meeting", meeting["id"], meeting["title"],
            f"{meeting.get('summary') or ''} {' '.join(t['title'] for t in meeting.get('topics') or [])}",
            department=meeting["department"], date=meeting["date"], source="meeting",
            people=[p.get("employee_id") for p in meeting.get("participants") or []],
            projects=list(meeting.get("project_ids") or []), url=f"/meetings/{meeting['id']}", badge="Meeting")
    for decision in records.decisions:
        add("decision", decision["id"], decision["title"], f"{decision['description']} {decision['rationale']}",
            department=decision["department"], date=decision["date"], source=decision["origin"],
            people=[decision.get("owner_id"), *(decision.get("decided_by") or [])],
            projects=[decision.get("project_id")], url=f"/decisions/{decision['id']}",
            badge="No owner" if not decision.get("owner_id") else "Decision")
    for memory in records.memories:
        if memory["archived"]:
            continue
        add("memory", memory["id"], memory["title"], memory["description"], department=memory["department"],
            date=memory["date"], source=memory["origin"], people=list(memory.get("employee_ids") or []),
            projects=list(memory.get("project_ids") or []), url=f"/memory/{memory['id']}",
            badge=CATEGORIES.get(memory["category"], "Memory"))
    for item in records.action_items:
        overdue = item["status"] == "open" and item["deadline"] and item["deadline"] < today
        add("action_item", item["id"], item["text"], item.get("excerpt") or "", date=item["deadline"],
            source=item["origin"], people=[item.get("owner_id")], projects=[item.get("project_id")],
            url=f"/meetings/{item['meeting_id']}" if item.get("meeting_id") else None,
            badge="Overdue" if overdue else item["status"].capitalize())
    for project in records.projects.values():
        add("project", project["id"], project["name"], f"{project['summary']} {project['description']}",
            department=project["department"], date=project.get("last_update"), source=project["source"],
            people=[project.get("lead_id"), project.get("sponsor_id")], projects=[project["id"]],
            url=f"/projects/{project['id']}", badge=project["health"].replace("_", " ").capitalize())
    for person in records.employees.values():
        if person["active"]:
            add("person", person["id"], person["name"],
                f"{person['title']} {person.get('responsibilities') or ''} {' '.join(person.get('expertise') or [])}",
                department=person["department"], source=person["source"], people=[person["id"]],
                url=f"/people/{person['id']}", badge=person["title"])
    for supplier in records.suppliers.values():
        add("supplier", supplier["id"], supplier["name"], f"{supplier['supplies']} {supplier['notes']}",
            source=supplier["source"], url=f"/graph?focus=supplier:{supplier['id']}", badge=supplier["country"])
    for customer in records.customers.values():
        add("customer", customer["id"], customer["name"], f"{customer['segment']} {customer['notes']}",
            source=customer["source"], people=[customer.get("account_manager_id")],
            url=f"/graph?focus=customer:{customer['id']}", badge=customer["country"])
    for contract in records.contracts:
        add("contract", contract["id"], contract["title"], f"{contract.get('payment_terms') or ''}",
            department="Procurement", date=contract.get("end_date"), source="record",
            people=[contract.get("owner_id")],
            url=f"/documents/{contract['document_id']}" if contract.get("document_id") else None, badge="Contract")
    for process in records.processes.values():
        add("process", process["id"], process["name"], process["description"], department=process["department"],
            source="record", people=[process.get("owner_id")],
            url=f"/documents/{process['document_id']}" if process.get("document_id") in records.documents else None,
            badge="Process")
    return items


def explore(brain: Brain, principal: Principal, *, q: str | None = None, types: list[str] | None = None,
            department: str | None = None, project_id: str | None = None, person_id: str | None = None,
            date_from: str | None = None, date_to: str | None = None, source: str | None = None,
            sort: str = "relevance", page: int = 1, page_size: int = 25) -> dict[str, Any]:
    """Faceted browse with full-text search and snippets over all knowledge records and documents."""
    records = Records(brain, principal)
    items = _all_items(brain, records)
    query = (q or "").strip()
    terms = content_terms(query)
    needle = query.lower()
    if query:
        hits = {doc_id: (score, snippet) for score, doc_id, snippet in
                _document_hits(brain.index.scope(principal), query, 200)}
        top = max((score for score, _ in hits.values()), default=1.0) or 1.0
        matched = []
        for item in items:
            if item["type"] == "document":
                if item["id"] not in hits:
                    continue
                item["score"] = min(3.0, 3.0 * hits[item["id"]][0] / top)
                item["snippet"] = hits[item["id"]][1]
            else:
                item["score"] = _match(terms, needle, item["title"], item["text"])
                if item["score"] <= 0.34:
                    continue
                item["snippet"] = _snippet(item["text"], terms) or item["text"][:220]
            matched.append(item)
        items = matched
    else:
        for item in items:
            item["score"] = 0.0
            item["snippet"] = " ".join(item["text"].split())[:220]

    if project_id:
        items = [i for i in items if project_id in i["project_ids"]]
    if person_id:
        items = [i for i in items if person_id in i["people"]]
    if date_from:
        items = [i for i in items if i["date"] and i["date"] >= date_from]
    if date_to:
        items = [i for i in items if i["date"] and i["date"] <= date_to]
    if source:
        items = [i for i in items if (i["simulated"] if source == "simulated" else i["source"] == source)]

    def facet(key: str, pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
        counts: dict[str, int] = {}
        for item in pool:
            value = item[key]
            if value:
                counts[value] = counts.get(value, 0) + 1
        return [{"value": v, "count": n} for v, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]

    wanted = [t for t in (types or []) if t in TYPE_LABELS]
    by_department = [i for i in items if not wanted or i["type"] in wanted]
    by_type = [i for i in items if not department or i["department"] == department]
    facets = {"type": [{**f, "label": TYPE_LABELS[f["value"]]} for f in facet("type", by_type)],
              "department": facet("department", by_department),
              "source": facet("source", [i for i in by_department if not department
                                         or i["department"] == department])}
    if wanted:
        items = [i for i in items if i["type"] in wanted]
    if department:
        items = [i for i in items if i["department"] == department]
    if sort == "date" or not query:
        items.sort(key=lambda i: (i["date"] or "", i["title"]), reverse=True)
    elif sort == "title":
        items.sort(key=lambda i: i["title"].lower())
    else:
        items.sort(key=lambda i: (-i["score"], i["title"]))
    page, page_size = max(1, page), max(1, min(page_size, 100))
    total = len(items)
    window = items[(page - 1) * page_size: page * page_size]
    people = records.employees
    projects = records.projects
    return {
        "query": query, "total": total, "page": page, "page_size": page_size, "facets": facets,
        "items": [{"type": i["type"], "type_label": i["type_label"], "id": i["id"], "title": i["title"],
                   "snippet": i["snippet"], "department": i["department"], "date": i["date"],
                   "source": i["source"], "simulated": i["simulated"], "badge": i["badge"], "url": i["url"],
                   "people": [{"id": p, "name": people[p]["name"]} for p in dict.fromkeys(i["people"])
                              if p in people][:4],
                   "projects": [{"id": p, "name": projects[p]["name"]} for p in dict.fromkeys(i["project_ids"])
                                if p in projects][:3]} for i in window],
    }
