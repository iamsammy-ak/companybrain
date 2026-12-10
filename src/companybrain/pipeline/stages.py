"""The knowledge processing engine: eleven stages, run per document and recorded per stage.

1. source connection   2. document ingestion   3. text extraction   4. data cleaning   5. classification
6. entity extraction   7. chunking   8. embedding generation   9. indexing   10. knowledge graph creation
11. search availability

Each stage writes its status, duration, counts and message to ``processing_stages`` as it runs, so the UI can show
live progress and the exact stage a document failed at. A document only becomes searchable after stage 11.

* **Duplicates** (stage 2): a file whose SHA-256 equals an existing document the uploader can see is linked to that
  document and not indexed again.
* **Versions** (stages 2 and 5): the same file name or title with different content is a new version; the older one
  is marked superseded once the new one is searchable.
* **Reprocess** re-runs from stage 3 on the stored file. Records edited by users (or seeded) survive it.
"""

from __future__ import annotations

import re
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .. import audit
from ..access import Principal, can_view, system_principal
from ..config import ALLOWED_EXTENSIONS
from ..graph import build as graph
from ..ingest import parsers
from ..ingest.chunker import chunk_text
from ..store import Tx, new_id
from ..store.files import sha256_file
from ..timeutil import now_iso
from . import intelligence
from .classify import classify_department, classify_type, meeting_type
from .entities import Mention, extract_patterns, unlinked_mentions
from .meetings import MeetingExtraction, extract_meeting

if TYPE_CHECKING:
    from ..runtime import Brain

STAGES: list[tuple[int, str, str, str]] = [
    (1, "source", "Source connection", "The file is received from its source and checked."),
    (2, "ingestion", "Document ingestion", "Stored by id, hashed, checked for duplicates and versions."),
    (3, "extraction", "Text extraction", "Text is read from the PDF, Word, Excel, CSV, text or PowerPoint file."),
    (4, "cleaning", "Data cleaning", "Headers, footers, broken lines and stray characters are removed."),
    (5, "classification", "Classification", "Document type and department are identified."),
    (6, "entities", "Entity extraction", "People, projects, suppliers, customers, dates and amounts are found."),
    (7, "chunking", "Chunking", "The text is split into passages with exact offsets."),
    (8, "embedding", "Embedding generation", "Passages are embedded when semantic retrieval is enabled."),
    (9, "indexing", "Indexing", "Passages are added to the search index."),
    (10, "graph", "Knowledge graph creation", "Summary, decisions, dates and graph relations are extracted."),
    (11, "available", "Search availability", "The document can be found and cited."),
]
STAGE_KEYS = {number: key for number, key, _, _ in STAGES}
SKIP_EMBEDDING = "Skipped: semantic embeddings not enabled"

_VERSION_TOKEN = re.compile(r"\b(?:v(?:ersion)?[ ._-]?(\d+)(?:\.\d+)*|rev(?:ision)?[ ._-]?\d+|rev(?:ision)?[ ._-][a-z]|"
                            r"final|draft|copy)\b|\(\d+\)", re.IGNORECASE)
_VERSION_NUMBER = re.compile(r"\bv(?:ersion)?[ ._-]?(\d+)\b", re.IGNORECASE)
_OWNER_LINE = re.compile(r"^(?:[-*]\s*)?(?:Author|Owner|Document owner|Policy owner|Prepared by|Account manager|"
                         r"Report by)\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE)


class StageSkipped(Exception):
    """Raised by a stage to record itself as skipped (with a message) and continue."""


class StopPipeline(Exception):
    """Raised to end the job early without an error (a duplicate)."""


@dataclass
class JobContext:
    brain: Brain
    job: dict[str, Any]
    doc: dict[str, Any]
    raw: parsers.RawDoc | None = None
    text: str = ""
    pages: list[dict[str, int]] = field(default_factory=list)
    mentions: list[Mention] = field(default_factory=list)
    chunks: list[dict[str, Any]] = field(default_factory=list)
    patterns: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    @property
    def company_id(self) -> str:
        return self.doc["company_id"]

    @property
    def path(self) -> Path:
        return self.brain.files.path(self.company_id, self.doc["id"], self.doc["ext"])

    def refresh(self) -> None:
        self.doc = self.brain.store.one("SELECT * FROM documents WHERE id = ?", (self.doc["id"],)) or self.doc

    def set_doc(self, tx: Tx, **fields: Any) -> None:
        fields["updated_at"] = fields.get("updated_at") or now_iso()
        tx.update("documents", self.doc["id"], fields)
        self.doc.update(fields)


def version_key(name: str) -> str:
    """A title or file name reduced to what identifies the document across versions."""
    stem = re.sub(r"\.(pdf|docx|xlsx|csv|txt|md|pptx)$", "", name.strip(), flags=re.IGNORECASE)
    stem = _VERSION_TOKEN.sub(" ", stem)
    return " ".join(re.sub(r"[^\w]+", " ", stem.lower()).split())


def stated_version(*names: str) -> int | None:
    for name in names:
        match = _VERSION_NUMBER.search(name or "")
        if match:
            return int(match.group(1))
    return None


def create_job(tx: Tx, doc: dict[str, Any], *, kind: str = "ingest", from_stage: int = 1,
               requested_by: str | None = None) -> dict[str, Any]:
    job = {"id": new_id("job"), "company_id": doc["company_id"], "document_id": doc["id"], "kind": kind,
           "status": "queued", "from_stage": from_stage, "requested_by": requested_by, "created_at": now_iso()}
    tx.insert("processing_jobs", job)
    for number, key, _, _ in STAGES:
        skipped = number < from_stage
        tx.insert("processing_stages", {
            "company_id": doc["company_id"], "job_id": job["id"], "document_id": doc["id"], "stage": number,
            "key": key, "status": "skipped" if skipped else "pending",
            "message": "Not re-run: the stored file is reused." if skipped else None})
    return job


# ------------------------------------------------------------------------------------------------- the stages
def stage_source(ctx: JobContext) -> tuple[dict[str, Any], str]:
    doc = ctx.doc
    if doc["ext"] not in ALLOWED_EXTENSIONS:
        raise parsers.IngestError(f"Files of type {doc['ext']} are not supported.")
    if not ctx.path.is_file():
        raise parsers.IngestError("The stored file is missing.")
    size = ctx.path.stat().st_size
    if size > ctx.brain.settings.max_upload_bytes:
        raise parsers.IngestError(f"The file is larger than the {ctx.brain.settings.max_upload_mb} MB limit.")
    source = doc["source"]
    label = {"upload": "Uploaded in the app", "seed": "Demo data generated at first start", "import": "File import",
             "rest": "Pulled from a REST endpoint"}.get(source)
    if label is None and source.startswith("simulated:"):
        label = f"Simulated connector ({source.split(':', 1)[1]}): bundled sample content, not a live system"
    return {"bytes": size, "source": source}, label or source


def _viewer(ctx: JobContext) -> Principal | None:
    """The uploader as a principal (None for system sources, which see everything)."""
    uploader = ctx.doc.get("uploaded_by")
    if not uploader:
        return None
    return ctx.brain.principal_for(ctx.company_id, uploader)


def _visible_to_uploader(ctx: JobContext, tx: Tx, other: dict[str, Any]) -> bool:
    viewer = _viewer(ctx)
    if viewer is None:
        return True
    acl = tx.all("SELECT kind, value FROM document_acl WHERE document_id = ?", (other["id"],))
    return can_view(viewer, other, acl)


def detect_version(ctx: JobContext, tx: Tx) -> dict[str, Any] | None:
    """Link ``ctx.doc`` to the current version of the same document, if there is one. Returns that older row."""
    doc = ctx.doc
    if doc.get("supersedes_id"):
        return None
    keys = {version_key(doc["title"]), version_key(doc["filename"])} - {""}
    candidates = tx.all("SELECT * FROM documents WHERE company_id = ? AND id != ? AND status = 'ready' AND "
                        "superseded_by IS NULL AND sha256 IS NOT NULL AND sha256 != ?",
                        (ctx.company_id, doc["id"], doc.get("sha256") or ""))
    for other in candidates:
        if not ({version_key(other["title"]), version_key(other["filename"])} & keys):
            continue
        if not _visible_to_uploader(ctx, tx, other):
            continue
        stated = stated_version(doc["title"], doc["filename"])
        if stated is not None and stated < other["version"]:
            continue  # an older version uploaded after a newer one stays a separate document
        version = stated if stated is not None and stated > other["version"] else other["version"] + 1
        fields: dict[str, Any] = {"version": version, "version_group": other["version_group"] or other["id"],
                                  "supersedes_id": other["id"]}
        methods = dict(doc.get("methods") or {})
        if methods.get("access") == "default":
            fields["visibility"] = other["visibility"]
            tx.run("DELETE FROM document_acl WHERE document_id = ?", (doc["id"],))
            for entry in tx.all("SELECT kind, value FROM document_acl WHERE document_id = ?", (other["id"],)):
                tx.insert("document_acl", {"company_id": ctx.company_id, "document_id": doc["id"],
                                           "kind": entry["kind"], "value": entry["value"]})
            methods["access"] = f"inherited from version {other['version']}"
            fields["methods"] = methods
        if not other["version_group"]:
            tx.update("documents", other["id"], {"version_group": other["id"]})
        ctx.set_doc(tx, **fields)
        return other
    return None


def stage_ingestion(ctx: JobContext) -> tuple[dict[str, Any], str]:
    digest = sha256_file(ctx.path)
    duplicate: dict[str, Any] | None = None
    older: dict[str, Any] | None = None
    with ctx.brain.store.tx() as tx:
        ctx.set_doc(tx, sha256=digest, size=ctx.path.stat().st_size)
        twins = tx.all("SELECT * FROM documents WHERE company_id = ? AND sha256 = ? AND id != ? AND "
                       "status IN ('ready', 'processing', 'queued') ORDER BY created_at",
                       (ctx.company_id, digest, ctx.doc["id"]))
        duplicate = next((twin for twin in twins if _visible_to_uploader(ctx, tx, twin)), None)
        if duplicate:
            ctx.set_doc(tx, status="duplicate", duplicate_of=duplicate["id"])
        else:
            older = detect_version(ctx, tx)
    if duplicate:
        ctx.brain.files.delete(ctx.company_id, ctx.doc["id"], ctx.doc["ext"])
        raise StopPipeline(f"Duplicate of \"{duplicate['title']}\": the identical file is already in the "
                           "knowledge base, so it was not indexed again.")
    counts = {"sha256": digest[:16], "version": ctx.doc["version"]}
    if older:
        return counts, f"New version {ctx.doc['version']} of \"{older['title']}\" (version {older['version']})."
    return counts, "Stored and hashed; no duplicate found."


def stage_extraction(ctx: JobContext) -> tuple[dict[str, Any], str]:
    ctx.raw = parsers.extract(ctx.path, ctx.doc["ext"])
    chars = sum(len(p) for p in ctx.raw.parts)
    unit = {"pdf": "pages", "pptx": "slides", "xlsx": "sheets"}.get(ctx.raw.kind, "parts")
    return {unit: len(ctx.raw.parts), "characters": chars}, f"Read {chars:,} characters from the {ctx.raw.kind} file."


def stage_cleaning(ctx: JobContext) -> tuple[dict[str, Any], str]:
    assert ctx.raw is not None
    before = sum(len(p) for p in ctx.raw.parts)
    parsed = parsers.clean(ctx.raw)
    ctx.text, ctx.pages = parsed.text, parsed.pages
    with ctx.brain.store.tx() as tx:
        tx.run("DELETE FROM document_text WHERE document_id = ?", (ctx.doc["id"],))
        tx.run("DELETE FROM document_pages WHERE document_id = ?", (ctx.doc["id"],))
        tx.insert("document_text", {"document_id": ctx.doc["id"], "company_id": ctx.company_id, "text": ctx.text})
        tx.insert_many("document_pages", [
            {"company_id": ctx.company_id, "document_id": ctx.doc["id"], "page": p["page"], "char_start": p["start"],
             "char_end": p["end"]} for p in ctx.pages])
        ctx.set_doc(tx, n_chars=len(ctx.text), n_pages=len(ctx.pages))
    removed = max(0, before - len(ctx.text))
    return {"characters": len(ctx.text), "removed": removed, "pages": len(ctx.pages)}, \
        f"{len(ctx.text):,} characters of clean text."


def _first_heading(text: str) -> str | None:
    """The document's own title: its first heading, or a short title line that opens the text (a PDF has no
    heading markup, so its title is the plain first line above the numbered sections)."""
    opening = next((line.strip() for line in text[:400].splitlines() if line.strip()), "")
    if opening and not opening.startswith(("#", "-", "*", "|")) and ":" not in opening \
            and 2 <= len(opening.split()) <= 14 and len(opening) <= 100 and opening[-1] not in ".!?;,":
        return opening
    match = re.search(r"^#\s+(.+)$", text[:1500], flags=re.MULTILINE)
    if match and not re.match(r"(?:Sheet|Slide)\b", match.group(1)):
        return match.group(1).strip()
    return None


def stage_classification(ctx: JobContext) -> tuple[dict[str, Any], str]:
    doc = ctx.doc
    methods = dict(doc.get("methods") or {})
    fields: dict[str, Any] = {}
    gazetteer = ctx.brain.gazetteer(ctx.company_id)
    ctx.mentions = gazetteer.find(ctx.text)
    employees = {e["id"]: e for e in ctx.brain.store.all(
        "SELECT id, name, department FROM employees WHERE company_id = ?", (ctx.company_id,))}

    if methods.get("title") == "file name":
        heading = _first_heading(ctx.text)
        if heading:
            fields["title"] = heading
            methods["title"] = "first heading"
    title = fields.get("title", doc["title"])

    if methods.get("doc_type") != "user":
        label, confidence = classify_type(title, doc["filename"], doc["ext"], ctx.text)
        fields["doc_type"] = label
        methods["doc_type"] = "rules"
        methods["doc_type_confidence"] = confidence
    if methods.get("owner") != "user":
        for match in _OWNER_LINE.finditer(ctx.text[:4000]):
            named = [m for m in ctx.mentions if match.start(1) <= m.start < match.end(1) and m.type == "employee"]
            if named:
                fields["owner_id"] = graph.split_eid(named[0].entity_id)[1]
                methods["owner"] = "rules: owner line in the text"
                break
    if methods.get("department") != "user":
        people_departments = [employees[graph.split_eid(m.entity_id)[1]]["department"] for m in ctx.mentions
                              if m.type == "employee" and graph.split_eid(m.entity_id)[1] in employees]
        owner = employees.get(fields.get("owner_id") or doc.get("owner_id") or "")
        bias: dict[str, float] = {}
        doc_type = fields.get("doc_type", doc["doc_type"])
        if doc_type in ("contract", "quotation") and any(m.type == "supplier" for m in ctx.mentions):
            bias["Procurement"] = 6.0  # an agreement with a supplier is a procurement document, whatever it covers
        if owner and owner["department"]:
            bias[owner["department"]] = bias.get(owner["department"], 0.0) + 1.5
        department, confidence = classify_department(title, doc["filename"], ctx.text, people_departments,
                                                     fallback=owner["department"] if owner else "", bias=bias)
        fields["department"] = department
        methods["department"] = "rules"
        methods["department_confidence"] = confidence

    dates = intelligence.key_dates(ctx.text)
    if dates["doc_date"] and methods.get("doc_date") != "seed":
        fields["doc_date"] = dates["doc_date"]
    elif not doc.get("doc_date"):
        fields["doc_date"] = doc["created_at"][:10]
    # A transcript may quote the expiry of some contract; only the document's own terms count.
    own_terms = fields.get("doc_type", doc["doc_type"]) != "meeting_transcript"
    fields["effective_date"] = dates["effective_date"] if own_terms else None
    fields["expiry_date"] = dates["expiry_date"] if own_terms else None

    with ctx.brain.store.tx() as tx:
        fields["methods"] = methods
        ctx.set_doc(tx, **fields)
        older = detect_version(ctx, tx)
        methods = dict(ctx.doc.get("methods") or {})
        if methods.get("access") == "default":
            policy = ctx.brain.store_setting(tx, ctx.company_id, "access_policies", {}).get(ctx.doc["doc_type"])
            if policy:
                apply_access(tx, ctx.doc, policy.get("visibility", "company"), policy.get("departments") or [],
                             policy.get("users") or [], policy.get("roles") or [])
                methods["access"] = f"policy for {ctx.doc['doc_type']}"
            else:
                methods["access"] = "company-wide (no policy for this type)"
            ctx.set_doc(tx, methods=methods)
    message = f"{ctx.doc['doc_type']} · {ctx.doc['department'] or 'no department'} (keyword rules)"
    if older:
        message += f"; new version of \"{older['title']}\""
    return {"doc_type": ctx.doc["doc_type"], "department": ctx.doc["department"], "method": "rules"}, message


def apply_access(tx: Tx, doc: dict[str, Any], visibility: str, departments: list[str], users: list[str],
                 roles: list[str]) -> None:
    """Replace a document's visibility and access-control entries."""
    if visibility == "department" and not departments and doc.get("department"):
        departments = [doc["department"]]
    tx.update("documents", doc["id"], {"visibility": visibility})
    doc["visibility"] = visibility
    tx.run("DELETE FROM document_acl WHERE document_id = ?", (doc["id"],))
    entries = [("department", d) for d in departments] + [("user", u) for u in users] + [("role", r) for r in roles]
    for kind, value in dict.fromkeys(entries):
        tx.insert("document_acl", {"company_id": doc["company_id"], "document_id": doc["id"], "kind": kind,
                                   "value": value})


def stage_entities(ctx: JobContext) -> tuple[dict[str, Any], str]:
    store = ctx.brain.store
    if not ctx.mentions:
        ctx.mentions = ctx.brain.gazetteer(ctx.company_id).find(ctx.text)
    ctx.patterns = extract_patterns(ctx.text)
    company_name = (store.scalar("SELECT name FROM companies WHERE id = ?", (ctx.company_id,)) or "").lower()
    unlinked = [u for u in unlinked_mentions(ctx.text, ctx.mentions)
                if not (company_name and u["text"].lower().startswith(company_name))]
    names ={e["id"]: e["name"] for e in store.all("SELECT id, name FROM entities WHERE company_id = ?",
                                                   (ctx.company_id,))}
    grouped: dict[str, dict[str, Any]] = {}
    for mention in ctx.mentions:
        entry = grouped.setdefault(mention.entity_id, {"entity_id": mention.entity_id, "kind": mention.type,
                                                       "text": names.get(mention.entity_id, mention.text), "n": 0,
                                                       "first_offset": mention.start})
        entry["n"] += 1
    people = [{"id": graph.split_eid(g["entity_id"])[1], "name": g["text"], "n": g["n"]}
              for g in grouped.values() if g["kind"] == "employee"]
    organisations = [{"entity_id": g["entity_id"], "type": g["kind"], "name": g["text"], "n": g["n"]}
                     for g in grouped.values() if g["kind"] in ("supplier", "customer")]
    projects = sorted((g for g in grouped.values() if g["kind"] == "project"), key=lambda g: -g["n"])
    project_id = None
    title_hits = [m for m in ctx.brain.gazetteer(ctx.company_id).find(ctx.doc["title"]) if m.type == "project"]
    if title_hits:
        project_id = graph.split_eid(title_hits[0].entity_id)[1]
    elif projects and projects[0]["n"] >= 3 and projects[0]["n"] >= 0.5 * sum(p["n"] for p in projects):
        project_id = graph.split_eid(projects[0]["entity_id"])[1]
    money = list(dict.fromkeys(m["text"] for m in ctx.patterns["money"]))[:20]
    with store.tx() as tx:
        tx.run("DELETE FROM document_mentions WHERE document_id = ?", (ctx.doc["id"],))
        tx.insert_many("document_mentions", [
            {"company_id": ctx.company_id, "document_id": ctx.doc["id"], "entity_id": g["entity_id"],
             "kind": g["kind"], "text": g["text"], "n": g["n"], "first_offset": g["first_offset"]}
            for g in grouped.values()])
        tx.insert_many("document_mentions", [
            {"company_id": ctx.company_id, "document_id": ctx.doc["id"], "entity_id": None,
             "kind": f"unlinked_{u['kind']}", "text": u["text"], "n": u["n"], "first_offset": 0} for u in unlinked])
        ctx.set_doc(tx, people=sorted(people, key=lambda p: -p["n"]),
                    organisations=sorted(organisations, key=lambda o: -o["n"]), unlinked=unlinked, money=money,
                    project_id=project_id)
    counts = {"linked": len(grouped), "people": len(people), "organisations": len(organisations),
              "projects": len(projects), "unlinked": len(unlinked), "dates": len(ctx.patterns["dates"]),
              "amounts": len(ctx.patterns["money"]), "percentages": len(ctx.patterns["percentages"])}
    return counts, f"{len(grouped)} records linked, {len(unlinked)} unlinked mentions."


def stage_chunking(ctx: JobContext) -> tuple[dict[str, Any], str]:
    chunks = chunk_text(ctx.text, ctx.pages)
    with ctx.brain.store.tx() as tx:
        tx.run("DELETE FROM embeddings WHERE document_id = ?", (ctx.doc["id"],))
        tx.run("DELETE FROM chunks WHERE document_id = ?", (ctx.doc["id"],))
        for chunk in chunks:
            tx.insert("chunks", {"company_id": ctx.company_id, "document_id": ctx.doc["id"], "ord": chunk.ord,
                                 "text": chunk.text, "char_start": chunk.start, "char_end": chunk.end,
                                 "page": chunk.page, "section": chunk.section, "n_tokens": chunk.n_tokens})
        ctx.chunks = tx.all("SELECT id, ord, text, char_start, char_end, page, section, n_tokens FROM chunks "
                            "WHERE document_id = ? ORDER BY ord", (ctx.doc["id"],))
        ctx.set_doc(tx, n_chunks=len(chunks))
    if not chunks:
        raise parsers.IngestError("No passages could be made from this file.")
    average = round(sum(c.n_tokens for c in chunks) / len(chunks))
    return {"passages": len(chunks), "average_tokens": average}, f"{len(chunks)} passages, about {average} tokens each."


def stage_embedding(ctx: JobContext) -> tuple[dict[str, Any], str]:
    semantic = ctx.brain.semantic
    if not semantic.active:
        raise StageSkipped(SKIP_EMBEDDING)
    texts = [f"{ctx.doc['title']} › {c['section']}\n{c['text']}" if c["section"] else
             f"{ctx.doc['title']}\n{c['text']}" for c in ctx.chunks]
    vectors = semantic.embed_documents(texts)
    from ..retrieval.embeddings import to_blob

    with ctx.brain.store.tx() as tx:
        tx.run("DELETE FROM embeddings WHERE document_id = ?", (ctx.doc["id"],))
        for chunk, vector in zip(ctx.chunks, vectors, strict=True):
            tx.insert("embeddings", {"chunk_id": chunk["id"], "company_id": ctx.company_id,
                                     "document_id": ctx.doc["id"], "model": semantic.model_name,
                                     "dim": semantic.dim, "vector": to_blob(vector)})
    return {"vectors": len(texts), "model": semantic.model_name, "dimensions": semantic.dim}, \
        f"{len(texts)} vectors from {semantic.model_name} (local)."


def stage_indexing(ctx: JobContext) -> tuple[dict[str, Any], str]:
    engine = "hybrid" if ctx.brain.semantic.active else "keyword"
    return {"passages": len(ctx.chunks), "engine": engine}, \
        f"{len(ctx.chunks)} passages prepared for the {engine} index."


def stage_graph(ctx: JobContext) -> tuple[dict[str, Any], str]:
    brain, doc = ctx.brain, ctx.doc
    store = brain.store
    methods = dict(doc.get("methods") or {})
    summary = intelligence.summarise(ctx.text, doc["title"])
    methods["summary"] = summary["method"]
    decisions_found = intelligence.decision_sentences(ctx.text)
    methods["decisions"] = "rules"
    model_note = brain.model_document_intelligence(doc, ctx.text)
    if model_note:
        summary["text"] = model_note["summary"]
        methods["summary"] = model_note["engine"]
        if model_note.get("decisions") is not None:
            decisions_found = model_note["decisions"]
            methods["decisions"] = model_note["engine"]
    dates = intelligence.important_dates(ctx.text)
    methods["dates"] = "rules"
    methods["keywords"] = "tf-idf"
    methods["entities"] = "gazetteer + patterns"
    people_tokens = frozenset(part.lower() for p in (doc.get("people") or []) for part in p["name"].split())

    meeting_extraction: MeetingExtraction | None = None
    if doc["doc_type"] == "meeting_transcript" or methods.get("as_meeting"):
        meeting_extraction = extract_meeting(ctx.text, brain.gazetteer(ctx.company_id), fallback_title=doc["title"])

    with store.tx() as tx:
        ctx.set_doc(tx, summary=summary["text"], decision_sentences=decisions_found, important_dates=dates,
                    methods=methods, keywords=[])
        counts = graph.update_document_graph(tx, ctx.company_id, doc, ctx.text, ctx.chunks, ctx.mentions)
        if meeting_extraction is not None:
            meeting, decisions = save_meeting(ctx, tx, meeting_extraction, summary["text"])
            meeting_counts = graph.update_meeting_graph(tx, ctx.company_id, meeting, doc["id"], ctx.text,
                                                        ctx.chunks, ctx.mentions, decisions)
            counts.update({"meeting": 1, "attendees": meeting_counts["attended"],
                           "decisions": meeting_counts["decisions"],
                           "action_items": len(meeting_extraction.action_items)})
        else:
            # Decisions recorded against this document by hand or by the seed keep their edges after a re-run.
            for decision in tx.all("SELECT * FROM decisions WHERE company_id = ? AND document_id = ?",
                                   (ctx.company_id, doc["id"])):
                relocate_excerpt(tx, "decisions", decision, ctx.text, ctx.chunks)
                graph.link_decision(tx, ctx.company_id, decision, ctx.text, ctx.chunks, ctx.mentions)
    brain.index.bump(ctx.company_id)
    index = brain.index.company(ctx.company_id)
    words = intelligence.keywords(ctx.text, doc["title"], idf=index.idf, exclude=people_tokens)
    with store.tx() as tx:
        ctx.set_doc(tx, keywords=words)
    counts.update({"summary_sentences": len(summary["sentences"]), "decision_sentences": len(decisions_found),
                   "dates": len(dates), "keywords": len(words)})
    return counts, (f"{counts['mentions']} mentions, {counts['supporting_sentences']} supporting sentences, "
                    f"{counts['references']} references added to the graph.")


def relocate_excerpt(tx: Tx, table: str, record: dict[str, Any], text: str,
                     chunks: list[dict[str, Any]]) -> None:
    """After a re-run the text may have shifted: find the stored excerpt again and refresh its offsets."""
    excerpt = record.get("excerpt") or ""
    if not excerpt:
        return
    position = text.find(excerpt)
    if position < 0:
        return
    fields: dict[str, Any] = {"excerpt_start": position, "excerpt_end": position + len(excerpt)}
    if table == "decisions":
        fields["chunk_id"] = graph.chunk_at(chunks, position)
    tx.update(table, record["id"], fields)
    record.update(fields)


def _overlaps(a_start: int | None, a_end: int | None, b_start: int, b_end: int) -> bool:
    return a_start is not None and a_end is not None and a_start < b_end and b_start < a_end


def save_meeting(ctx: JobContext, tx: Tx, extraction: MeetingExtraction,
                 summary: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Create or refresh the meeting record of a transcript, its decisions and its action items."""
    doc = ctx.doc
    company_id = ctx.company_id
    now = now_iso()
    employees = {e["id"]: e for e in tx.all("SELECT id, name, department FROM employees WHERE company_id = ?",
                                            (company_id,))}
    chair_id = extraction.chair["employee_id"] if extraction.chair else None
    department = employees[chair_id]["department"] if chair_id in employees else ""
    if not department:
        votes: dict[str, int] = {}
        for person in extraction.participants:
            if person["employee_id"] in employees:
                name = employees[person["employee_id"]]["department"]
                votes[name] = votes.get(name, 0) + 1
        department = max(votes, key=lambda k: votes[k]) if votes else (doc.get("department") or "")
    project_counts: dict[str, int] = {}
    for mention in ctx.mentions:
        if mention.type == "project":
            pid = graph.split_eid(mention.entity_id)[1]
            project_counts[pid] = project_counts.get(pid, 0) + 1
    project_ids = sorted(project_counts, key=lambda p: -project_counts[p])
    title = extraction.title or doc["title"]
    # A meeting named after a project ("Project Alpha Review") is about that project; items inherit it.
    titled = [m for m in ctx.brain.gazetteer(company_id).find(title) if m.type == "project"]
    sole_project = graph.split_eid(titled[0].entity_id)[1] if titled else None
    fields = {"participants": extraction.participants, "topics": extraction.topics, "summary": summary,
              "risks": extraction.risks, "follow_ups": extraction.follow_ups, "project_ids": project_ids,
              "methods": extraction.methods, "updated_at": now}
    meeting = tx.one("SELECT * FROM meetings WHERE company_id = ? AND document_id = ?", (company_id, doc["id"]))
    if meeting is None:
        meeting = {"id": new_id("mtg") if doc["source"] != "seed" else "mtg_" + doc["id"].split("_", 1)[1],
                   "company_id": company_id, "title": title, "date": extraction.date or doc.get("doc_date"),
                   "department": department, "meeting_type": meeting_type(title), "chair_id": chair_id,
                   "document_id": doc["id"], "origin": "extracted", "created_at": doc["created_at"], **fields}
        tx.insert("meetings", meeting)
    else:
        if meeting["origin"] != "user":
            fields.update({"title": title, "date": extraction.date or meeting["date"], "department": department,
                           "meeting_type": meeting_type(title), "chair_id": chair_id})
        tx.update("meetings", meeting["id"], fields)
        meeting.update(fields)

    def project_for(start: int, end: int) -> str | None:
        for mention in ctx.mentions:
            if mention.type == "project" and start <= mention.start < end:
                return graph.split_eid(mention.entity_id)[1]
        return sole_project

    department_names = {d["id"]: d["name"] for d in tx.all("SELECT id, name FROM departments WHERE company_id = ?",
                                                             (company_id,))}

    def departments_in(start: int, end: int) -> list[str]:
        found: list[str] = []
        for mention in ctx.mentions:
            if mention.type == "department" and start <= mention.start < end:
                name = department_names.get(graph.split_eid(mention.entity_id)[1], "")
                if name and name not in found:
                    found.append(name)
        return found

    # Decisions: keep records that users or the seed have enriched, refresh their offsets, add new ones.
    existing = tx.all("SELECT * FROM decisions WHERE company_id = ? AND document_id = ?", (company_id, doc["id"]))
    for record in existing:
        relocate_excerpt(tx, "decisions", record, ctx.text, ctx.chunks)
    kept: set[str] = set()
    decisions: list[dict[str, Any]] = []
    for n, item in enumerate(extraction.decisions, start=1):
        match = next((r for r in existing if r["id"] not in kept
                      and _overlaps(r["excerpt_start"], r["excerpt_end"], item["start"], item["end"])), None)
        if match:
            kept.add(match["id"])
            if match["origin"] == "extracted":
                update = {"title": item["title"], "description": item["text"], "excerpt": item["text"],
                          "excerpt_start": item["start"], "excerpt_end": item["end"],
                          "chunk_id": graph.chunk_at(ctx.chunks, item["start"]), "updated_at": now}
                tx.update("decisions", match["id"], update)
                match.update(update)
            decisions.append(match)
            continue
        record = {
            "id": new_id("dec") if doc["source"] != "seed" else f"dec_{doc['id'].split('_', 1)[1]}_{n}",
            "company_id": company_id, "title": item["title"], "description": item["text"],
            "date": meeting["date"], "department": department,
            "decided_by": [chair_id] if chair_id else [], "owner_id": item["owner_id"], "status": "decided",
            "rationale": "", "alternatives": [], "affects": departments_in(item["start"], item["end"]),
            "project_id": project_for(item["start"], item["end"]), "meeting_id": meeting["id"],
            "document_id": doc["id"], "chunk_id": graph.chunk_at(ctx.chunks, item["start"]),
            "excerpt": item["text"], "excerpt_start": item["start"], "excerpt_end": item["end"],
            "origin": "extracted", "created_at": doc["created_at"], "updated_at": now}
        tx.insert("decisions", record)
        decisions.append(record)
    for record in existing:
        if record["id"] in kept:
            continue
        if record["origin"] == "extracted":
            graph.remove_entity(tx, graph.eid("decision", record["id"]))
            tx.run("DELETE FROM decisions WHERE id = ?", (record["id"],))
        else:
            decisions.append(record)

    existing_actions = tx.all("SELECT * FROM action_items WHERE company_id = ? AND document_id = ?",
                              (company_id, doc["id"]))
    for record in existing_actions:
        relocate_excerpt(tx, "action_items", record, ctx.text, ctx.chunks)
    kept_actions: set[str] = set()
    for n, item in enumerate(extraction.action_items, start=1):
        match = next((r for r in existing_actions if r["id"] not in kept_actions
                      and _overlaps(r["excerpt_start"], r["excerpt_end"], item["start"], item["end"])), None)
        if match:
            kept_actions.add(match["id"])
            if match["origin"] == "extracted":
                tx.update("action_items", match["id"], {
                    "text": item["text"], "owner_id": item["owner_id"], "owner_name": item["owner_name"],
                    "deadline": item["deadline"], "excerpt": item["excerpt"], "excerpt_start": item["start"],
                    "excerpt_end": item["end"], "updated_at": now})
            continue
        tx.insert("action_items", {
            "id": new_id("act") if doc["source"] != "seed" else f"act_{doc['id'].split('_', 1)[1]}_{n}",
            "company_id": company_id, "text": item["text"], "owner_id": item["owner_id"],
            "owner_name": item["owner_name"], "deadline": item["deadline"], "status": "open",
            "project_id": project_for(item["start"], item["end"]), "meeting_id": meeting["id"],
            "document_id": doc["id"], "excerpt": item["excerpt"], "excerpt_start": item["start"],
            "excerpt_end": item["end"], "origin": "extracted", "created_at": doc["created_at"], "updated_at": now})
    for record in existing_actions:
        if record["id"] not in kept_actions and record["origin"] == "extracted":
            tx.run("DELETE FROM action_items WHERE id = ?", (record["id"],))
    return meeting, decisions


def stage_available(ctx: JobContext) -> tuple[dict[str, Any], str]:
    brain, doc = ctx.brain, ctx.doc
    now = now_iso()
    with brain.store.tx() as tx:
        ctx.set_doc(tx, status="ready", error=None, error_stage=None, indexed_at=now)
        if doc.get("supersedes_id"):
            tx.update("documents", doc["supersedes_id"], {"superseded_by": doc["id"], "updated_at": now})
    brain.index.bump(ctx.company_id)
    brain.after_document_ready(ctx.doc, ctx.job)
    return {"searchable": True}, "Searchable and citable."


RUNNERS = {1: stage_source, 2: stage_ingestion, 3: stage_extraction, 4: stage_cleaning, 5: stage_classification,
           6: stage_entities, 7: stage_chunking, 8: stage_embedding, 9: stage_indexing, 10: stage_graph,
           11: stage_available}


def _set_stage(brain: Brain, job_id: str, stage: int, **fields: Any) -> None:
    assignments = ", ".join(f"{k} = ?" for k in fields)
    with brain.store.tx() as tx:
        tx.run(f"UPDATE processing_stages SET {assignments} WHERE job_id = ? AND stage = ?",
               (*fields.values(), job_id, stage))


def run_job(brain: Brain, job_id: str) -> str:
    """Run a job's stages in order. Returns the final job status (``done``, ``duplicate`` or ``error``)."""
    store = brain.store
    job = store.one("SELECT * FROM processing_jobs WHERE id = ?", (job_id,))
    if job is None or job["status"] not in ("queued", "running"):
        return job["status"] if job else "missing"
    doc = store.one("SELECT * FROM documents WHERE id = ?", (job["document_id"],))
    if doc is None:
        store.update("processing_jobs", job_id, {"status": "error", "error": "The document no longer exists.",
                                                 "finished_at": now_iso()})
        return "error"
    ctx = JobContext(brain=brain, job=job, doc=doc)
    if job["from_stage"] > 4:  # a re-index starts after cleaning: the stored text is the input
        ctx.text = store.scalar("SELECT text FROM document_text WHERE document_id = ?", (doc["id"],)) or ""
        ctx.pages = [{"page": p["page"], "start": p["char_start"], "end": p["char_end"]} for p in store.all(
            "SELECT page, char_start, char_end FROM document_pages WHERE document_id = ? ORDER BY page",
            (doc["id"],))]
        ctx.mentions = brain.gazetteer(doc["company_id"]).find(ctx.text)
    store.update("processing_jobs", job_id, {"status": "running", "started_at": now_iso()})
    store.update("documents", doc["id"], {"status": "processing", "error": None, "error_stage": None})
    ctx.doc["status"] = "processing"
    for number, key, name, _ in STAGES:
        if number < job["from_stage"]:
            continue
        _set_stage(brain, job_id, number, status="running", started_at=now_iso())
        started = time.perf_counter()
        try:
            counts, message = RUNNERS[number](ctx)
            status = "done"
        except StageSkipped as skip:
            counts, message, status = {}, str(skip), "skipped"
        except StopPipeline as stop:
            elapsed = int((time.perf_counter() - started) * 1000)
            _set_stage(brain, job_id, number, status="done", duration_ms=elapsed, message=str(stop),
                       counts={"duplicate_of": ctx.doc.get("duplicate_of")})
            with store.tx() as tx:
                tx.run("UPDATE processing_stages SET status = 'skipped', message = ? WHERE job_id = ? AND stage > ?",
                       ("Not run: the file is a duplicate.", job_id, number))
                tx.update("processing_jobs", job_id, {"status": "duplicate", "finished_at": now_iso()})
            brain.after_document_duplicate(ctx.doc, job)
            return "duplicate"
        except Exception as exc:  # recorded on the document with the failing stage; never crashes the worker
            elapsed = int((time.perf_counter() - started) * 1000)
            friendly = str(exc) if isinstance(exc, parsers.IngestError) else \
                f"Unexpected error during {name.lower()} ({type(exc).__name__}: {str(exc)[:200]})"
            if not isinstance(exc, parsers.IngestError):
                brain.log.error("pipeline stage %s failed for %s\n%s", key, doc["id"], traceback.format_exc())
            _set_stage(brain, job_id, number, status="error", duration_ms=elapsed, message=friendly)
            with store.tx() as tx:
                tx.update("processing_jobs", job_id, {"status": "error", "error": friendly,
                                                      "finished_at": now_iso()})
                tx.update("documents", doc["id"], {"status": "error", "error": friendly, "error_stage": key,
                                                   "updated_at": now_iso()})
                audit.record(tx, system_principal(doc["company_id"]), "document.processing_failed",
                             target_type="document", target_id=doc["id"], outcome="error",
                             detail={"stage": key, "error": friendly})
            brain.after_document_failed(ctx.doc, job, key, friendly)
            return "error"
        elapsed = int((time.perf_counter() - started) * 1000)
        _set_stage(brain, job_id, number, status=status, duration_ms=elapsed, message=message, counts=counts)
    store.update("processing_jobs", job_id, {"status": "done", "finished_at": now_iso()})
    return "done"
