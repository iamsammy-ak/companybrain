"""Ask CompanyBrain: the question-answering service and conversations.

The flow is always the same, and each step is reported in the answer's trace:

1. **understand** the question (type, entities, period) against records the caller may see;
2. **retrieve** from an index built only over documents the caller may open;
3. **compose** a deterministic, fully cited draft (structured facts, then quoted sentences) or abstain;
4. with a model connected, **generate** from the same evidence and keep the result only if every sentence is cited;
5. **check** citations, number them in order of use, and attach the engine labels.

The same function serves the web app, the CLI and the external ``/api/v1/ask`` endpoint.
"""

from __future__ import annotations

import re
import time
from typing import TYPE_CHECKING, Any

from .. import audit
from ..access import ROLE_LABELS, Principal, can_view
from ..errors import Invalid, NotFound
from ..knowledge.view import Records
from ..retrieval.retrieve import Retrieval, retrieve
from ..retrieval.understand import Understanding, understand
from ..store import new_id
from ..timeutil import now_iso
from .citations import ABSTAIN, CitationBook, check, cited_numbers
from .compose import CLOSEST_STRATEGY, MIN_COVERAGE, Composer, Draft
from .generate import generate

if TYPE_CHECKING:
    from ..runtime import Brain

MAX_QUESTION = 1000
SUGGESTED_QUESTIONS = [
    "Find our latest supplier agreement.",
    "What did management decide about the cloud migration?",
    "Who is responsible for the European expansion project?",
    "What is our current remote working policy?",
    "Summarize all documents related to Project Alpha.",
    "What were the main issues discussed in last month's finance meeting?",
    "Find previous discussions about our biggest customer.",
    "Why did we choose Supplier A instead of Supplier B?",
    "What was decided during the previous project review?",
    "Who has experience with SAP procurement implementation?",
]
_MARKER = re.compile(r"\[(\d{1,3})\](?!\()")


def tier_of(abstained: bool, strategy: str) -> str:
    """What kind of reply an answer is: ``direct`` (statements that answer the question), ``closest_passages``
    (no direct statement was found; the nearest passages are quoted, labelled as such, with low confidence) or
    ``refused`` (the fixed refusal sentence)."""
    if abstained:
        return "refused"
    return CLOSEST_STRATEGY if strategy == CLOSEST_STRATEGY else "direct"


def confidence_label(score: float) -> str:
    if score <= 0:
        return "none"
    return "high" if score >= 0.75 else "medium" if score >= 0.5 else "low"


def _renumber(text: str, items: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    """Keep only the citations the answer uses, numbered in order of first appearance."""
    order = [n for n in cited_numbers(text) if 1 <= n <= len(items)]
    mapping = {old: new for new, old in enumerate(order, start=1)}
    text = _MARKER.sub(lambda m: f"[{mapping[int(m.group(1))]}]" if int(m.group(1)) in mapping else "", text)
    citations = []
    for old in order:
        item = dict(items[old - 1])
        item["n"] = mapping[old]
        citations.append(item)
    return text, citations


def _follow_ups(understanding: Understanding, draft: Draft) -> list[str]:
    name = understanding.entities[0]["name"] if understanding.entities else ""
    kind = understanding.entities[0]["type"] if understanding.entities else ""
    if draft.abstained:
        return []
    if understanding.qtype == "decision":
        out = ["What alternatives were considered?", "Who owns this decision?"]
        if name:
            out.append(f"What else has been decided about {name}?")
        return out
    if understanding.qtype == "who" and kind == "project":
        return [f"What is the latest status of {name}?", f"Summarize all documents related to {name}.",
                f"What has been decided about {name}?"]
    if understanding.qtype == "policy":
        return ["What changed compared with the previous version?", "Who owns this policy?"]
    if understanding.qtype == "meeting":
        return ["What was decided in that meeting?", "Which action items from that meeting are still open?"]
    if understanding.qtype in ("history", "summarise") and name:
        return [f"What has been decided about {name}?", f"Who is responsible for {name}?"]
    if understanding.qtype == "find_document":
        return ["Who owns this document?", "Summarize this document."]
    if name:
        return [f"Find previous discussions about {name}.", f"Summarize all documents related to {name}."]
    return []


def _related(brain: Brain, records: Records, understanding: Understanding, draft: Draft,
             citations: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    gazetteer = brain.gazetteer(records.company_id)
    people = list(draft.people)
    projects = list(draft.projects)
    organisations: list[str] = []
    for entity in understanding.entities:
        if entity["type"] == "employee":
            people.append(entity["ref_id"])
        elif entity["type"] == "project":
            projects.append(entity["ref_id"])
        elif entity["type"] in ("supplier", "customer"):
            organisations.append(entity["id"])
    for citation in citations:
        for mention in gazetteer.find(citation.get("quote") or ""):
            ref = mention.entity_id.split(":", 1)[1]
            if mention.type == "employee":
                people.append(ref)
            elif mention.type == "project":
                projects.append(ref)
            elif mention.type in ("supplier", "customer"):
                organisations.append(mention.entity_id)
    decisions = {d["id"]: d for d in records.decisions}
    meetings = {m["id"]: m for m in records.meetings}
    documents: dict[str, str] = {}
    for citation in citations:
        if citation.get("document_id"):
            documents.setdefault(citation["document_id"], citation["title"])
    nodes = records.visible_nodes
    return {
        "people": [p for p in (records.person(pid) for pid in dict.fromkeys(people)) if p][:6],
        "projects": [{"id": pid, "name": records.projects[pid]["name"]} for pid in dict.fromkeys(projects)
                     if pid in records.projects][:5],
        "decisions": [{"id": did, "title": decisions[did]["title"], "date": decisions[did]["date"]}
                      for did in dict.fromkeys(draft.decisions) if did in decisions][:5],
        "meetings": [{"id": mid, "title": meetings[mid]["title"], "date": meetings[mid]["date"]}
                     for mid in dict.fromkeys(draft.meetings) if mid in meetings][:5],
        "organisations": [{"id": nodes[oid]["ref_id"], "type": nodes[oid]["type"], "name": nodes[oid]["name"]}
                          for oid in dict.fromkeys(organisations) if oid in nodes][:5],
        "documents": [{"id": doc_id, "title": title} for doc_id, title in documents.items()][:8],
    }


def _context(brain: Brain, records: Records, understanding: Understanding,
             citations: list[dict[str, Any]]) -> dict[str, Any]:
    """What this turn was about, kept for resolving "this problem" or "that project" in the next question."""
    gazetteer = brain.gazetteer(records.company_id)
    nodes = records.visible_nodes
    entities: dict[str, dict[str, Any]] = {e["id"]: {"id": e["id"], "name": e["name"], "type": e["type"]}
                                           for e in understanding.entities}
    counts: dict[str, int] = {}
    for citation in citations:
        for mention in gazetteer.find(citation.get("quote") or ""):
            if mention.type in ("supplier", "customer", "project"):
                counts[mention.entity_id] = counts.get(mention.entity_id, 0) + 1
    for entity_id, _n in sorted(counts.items(), key=lambda kv: -kv[1])[:3]:
        if entity_id in nodes and entity_id not in entities:
            entities[entity_id] = {"id": entity_id, "name": nodes[entity_id]["name"], "type": nodes[entity_id]["type"]}
    return {"entities": list(entities.values())[:6], "keywords": understanding.keywords[:8]}


def _trace(principal: Principal, understanding: Understanding, retrieval: Retrieval, draft: Draft,
           checked: dict[str, Any], engine: dict[str, Any], answer_engine: str, model_note: str,
           citations: list[dict[str, Any]], elapsed_ms: int, evidence: dict[str, Any]) -> dict[str, Any]:
    cited_docs = {c["document_id"] for c in citations if c.get("document_id")}
    top = [{"document_id": p.doc["id"], "title": p.doc["title"], "section": p.chunk.get("section"),
            "score": round(p.score, 4), "reasons": p.reasons, "superseded": p.superseded,
            "cited": p.doc["id"] in cited_docs} for p in retrieval.passages]
    entity_names = ", ".join(e["name"] for e in understanding.entities) or "none"
    trace_u = understanding.as_trace()
    trace_r = retrieval.as_trace()
    strategy = "abstain" if draft.abstained else draft.strategy
    steps = [
        {"key": "understanding", "title": "Understood the question",
         "detail": f"{trace_u['question_type_label']}; entities: {entity_names}"
                   + (f"; period: {understanding.time['label']}" if understanding.time else ""),
         "count": len(understanding.entities)},
        {"key": "retrieval", "title": "Searched the index",
         "detail": f"{engine['retrieval_label']}: {trace_r['candidates']} candidate passages from "
                   f"{trace_r['searchable_passages']} searchable passages",
         "count": trace_r["candidates"]},
        {"key": "permission", "title": "Applied your permissions",
         "detail": f"Searched only the {trace_r['searchable_documents']} documents {principal.name} may open "
                   f"({ROLE_LABELS.get(principal.role, principal.role)}"
                   + (f", {principal.department}" if principal.department else "") + ")",
         "count": trace_r["searchable_documents"]},
        {"key": "answer", "title": "Composed the answer",
         "detail": (draft.abstain_reason or "Not enough evidence.") if draft.abstained else
                   f"{draft.basis} {len(citations)} citation{'s' if len(citations) != 1 else ''} checked.",
         "count": len(citations)},
    ]
    return {
        "understanding": trace_u,
        "retrieval": {**trace_r, "top_passages": top},
        "permission": {"applied": True, "user": principal.name, "role": principal.role,
                       "role_label": ROLE_LABELS.get(principal.role, principal.role),
                       "department": principal.department, "searchable_documents": trace_r["searchable_documents"],
                       "note": "The index for this question was built only from documents this user may open. "
                               "Other documents were not searched, counted or scored."},
        "answer": {"strategy": strategy, "engine": answer_engine, "sentences": checked["sentences"],
                   "cited_sentences": checked["cited"], "dropped_sentences": len(checked["dropped"]),
                   "citations": len(citations), "abstained": draft.abstained,
                   "abstain_reason": draft.abstain_reason, "abstain_threshold": MIN_COVERAGE,
                   "model_note": model_note, "notes": draft.notes, "evidence": evidence},
        "steps": steps,
        "timing_ms": elapsed_ms,
    }


def ask(brain: Brain, principal: Principal, question: str, conversation_id: str | None = None,
        *, persist: bool = True, channel: str = "app") -> dict[str, Any]:
    """Answer ``question`` for ``principal``. Returns the full answer payload (see docs/API.md)."""
    question = (question or "").strip()
    if not question:
        raise Invalid("Ask a question.")
    if len(question) > MAX_QUESTION:
        raise Invalid(f"The question is longer than {MAX_QUESTION} characters.")
    started = time.perf_counter()
    store = brain.store
    conversation = None
    history: list[tuple[str, str]] = []
    context: dict[str, Any] | None = None
    if conversation_id:
        conversation = store.one("SELECT * FROM conversations WHERE id = ? AND company_id = ? AND user_id = ?",
                                 (conversation_id, principal.company_id, principal.user_id))
        if conversation is None:
            raise NotFound("Conversation")
        rows = store.all("SELECT role, content, payload FROM messages WHERE conversation_id = ? ORDER BY created_at, "
                         "rowid", (conversation_id,))
        asked = ""
        for row in rows:
            if row["role"] == "user":
                asked = row["content"]
            else:
                history.append((asked, row["content"]))
                context = (row.get("payload") or {}).get("context") or context

    records = Records(brain, principal)
    index = brain.index.scope(principal)
    understanding = understand(question, brain.gazetteer(principal.company_id), records, brain.today(), context)
    retrieval = retrieve(brain, index, records, understanding)
    book = CitationBook(records, index)
    composer = Composer(brain, records, understanding, retrieval, book)
    draft = composer.compose()

    engine = brain.engine_status()
    answer_engine = "extractive"
    model_note = ""
    text = draft.text()
    model = brain.model()
    if model is not None and not draft.abstained:
        for passage in retrieval.passages[:6]:
            book.passage(passage.chunk)
        result = generate(model, question, book.items, history)
        if result["ok"] and not result.get("abstained"):
            text, answer_engine = result["text"], "model"
        elif result["ok"]:
            model_note = "The model found no answer in the evidence; the extractive answer is shown instead."
        else:
            model_note = f"{result['reason']} The extractive answer is shown instead."
    checked = check(text, len(book.items)) if not draft.abstained else \
        {"text": ABSTAIN, "sentences": 0, "cited": 0, "dropped": [], "numbers_used": []}
    if not draft.abstained and not checked["text"].strip():
        draft = Draft(strategy="abstain", abstain_reason="No sentence of the answer could be cited.")
        checked = {"text": ABSTAIN, "sentences": 0, "cited": 0, "dropped": checked["dropped"], "numbers_used": []}
    answer_text, citations = _renumber(checked["text"], book.items) if not draft.abstained else (ABSTAIN, [])

    score = 0.0 if draft.abstained else round(max(0.05, min(0.99, draft.confidence)), 2)
    if answer_engine == "model":
        answer_label = engine["answer_label"]
    else:
        answer_label = "Extractive answer: no language model connected" if model is None else \
            "Extractive answer (the connected model's answer was not used)"
    elapsed = int((time.perf_counter() - started) * 1000)
    payload: dict[str, Any] = {
        "question": question,
        "answer": answer_text,
        "abstained": draft.abstained,
        "tier": tier_of(draft.abstained, draft.strategy),
        "question_type": understanding.qtype,
        "confidence": {"score": score, "label": confidence_label(score),
                       "basis": draft.abstain_reason or "No supporting evidence." if draft.abstained
                       else draft.basis},
        "citations": citations,
        "related": _related(brain, records, understanding, draft, citations),
        "engine": {"answer": answer_engine, "answer_label": answer_label, "retrieval": retrieval.engine,
                   "retrieval_label": engine["retrieval_label"], "model": engine["model"]},
        "trace": _trace(principal, understanding, retrieval, draft, checked, engine, answer_engine, model_note,
                        citations, elapsed, composer.evidence),
        "follow_ups": _follow_ups(understanding, draft),
        "conversation_id": conversation_id,
        "message_id": None,
        "asked_by": {"id": principal.user_id, "name": principal.name, "role": principal.role},
        "created_at": now_iso(),
    }
    context_out = _context(brain, records, understanding, citations)

    cited_documents = sorted({c["document_id"] for c in citations if c.get("document_id")})
    detail: dict[str, Any] = {"question": question[:300], "question_type": understanding.qtype,
                              "abstained": draft.abstained, "engine": answer_engine, "channel": channel,
                              "cited_documents": cited_documents}
    with store.tx() as tx:
        if persist:
            now = now_iso()
            if conversation is None:
                conversation_id = new_id("cnv")
                tx.insert("conversations", {"id": conversation_id, "company_id": principal.company_id,
                                            "user_id": principal.user_id, "title": question[:90],
                                            "created_at": now, "updated_at": now})
            else:
                tx.update("conversations", conversation_id, {"updated_at": now})
            message_id = new_id("msg")
            payload["conversation_id"], payload["message_id"] = conversation_id, message_id
            tx.insert("messages", {"id": new_id("msg"), "company_id": principal.company_id,
                                   "conversation_id": conversation_id, "role": "user", "content": question,
                                   "payload": None, "created_at": now})
            tx.insert("messages", {"id": message_id, "company_id": principal.company_id,
                                   "conversation_id": conversation_id, "role": "assistant", "content": answer_text,
                                   "payload": {**payload, "context": context_out}, "created_at": now})
        audit.record(tx, principal, "ask.query", target_type="conversation", target_id=conversation_id or "",
                     detail=detail)
        if principal.is_admin and cited_documents:
            plain = principal.without_admin()
            privileged = []
            for document_id in cited_documents:
                doc = tx.one("SELECT * FROM documents WHERE id = ?", (document_id,))
                acl = tx.all("SELECT kind, value FROM document_acl WHERE document_id = ?", (document_id,))
                if doc and not can_view(plain, doc, acl):
                    privileged.append(document_id)
            if privileged:
                audit.record(tx, principal, "admin.privileged_read", target_type="document",
                             target_id=privileged[0], detail={"via": "ask", "documents": privileged,
                                                              "question": question[:300]})
    return payload


# ---------------------------------------------------------------------------------------------- conversations
def list_conversations(brain: Brain, principal: Principal, limit: int = 50) -> list[dict[str, Any]]:
    rows = brain.store.all(
        "SELECT c.id, c.title, c.created_at, c.updated_at, (SELECT COUNT(*) FROM messages m WHERE "
        "m.conversation_id = c.id AND m.role = 'user') AS questions FROM conversations c WHERE c.company_id = ? AND "
        "c.user_id = ? ORDER BY c.updated_at DESC LIMIT ?", (principal.company_id, principal.user_id, limit))
    return rows


def get_conversation(brain: Brain, principal: Principal, conversation_id: str) -> dict[str, Any]:
    conversation = brain.store.one("SELECT * FROM conversations WHERE id = ? AND company_id = ? AND user_id = ?",
                                   (conversation_id, principal.company_id, principal.user_id))
    if conversation is None:
        raise NotFound("Conversation")
    rows = brain.store.all("SELECT id, role, content, payload, created_at FROM messages WHERE conversation_id = ? "
                           "ORDER BY created_at, rowid", (conversation_id,))
    messages = []
    for row in rows:
        payload = row.get("payload")
        if isinstance(payload, dict):
            payload = {k: v for k, v in payload.items() if k != "context"}
            if "tier" not in payload:  # an answer stored before the field existed
                payload["tier"] = tier_of(bool(payload.get("abstained")),
                                          ((payload.get("trace") or {}).get("answer") or {}).get("strategy", ""))
        messages.append({"id": row["id"], "role": row["role"], "content": row["content"], "answer": payload,
                         "created_at": row["created_at"]})
    return {"id": conversation["id"], "title": conversation["title"], "created_at": conversation["created_at"],
            "updated_at": conversation["updated_at"], "messages": messages}


def delete_conversation(brain: Brain, principal: Principal, conversation_id: str) -> None:
    get_conversation(brain, principal, conversation_id)
    with brain.store.tx() as tx:
        tx.run("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
        tx.run("DELETE FROM conversations WHERE id = ?", (conversation_id,))
