"""Documents: upload, listing, detail, text, versions, access, reprocess and delete.

Every read goes through the access rule (``visible_clause`` in SQL, ``can_view`` for a single row). A document the
caller may not see is reported as *not found*, never as *forbidden*, so its existence is not revealed; the attempt
is still written to the audit log.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .. import audit
from ..access import VISIBILITIES, Principal, can_manage_document, can_view, visible_clause
from ..config import ALLOWED_EXTENSIONS
from ..connectors.registry import SPEC_BY_KEY
from ..errors import Conflict, Invalid, NotFound, PermissionDenied, TooLarge
from ..graph import build as graph
from ..pipeline.classify import DOC_TYPES
from ..pipeline.stages import STAGES, apply_access, create_job
from ..services import feed
from ..store import Tx, new_id
from ..store.files import MIME_TYPES
from ..timeutil import now_iso

if TYPE_CHECKING:
    from ..runtime import Brain

SOURCE_LABELS = {"upload": "Uploaded", "seed": "Demo data", "import": "File import", "rest": "REST API pull"}
SORTS = {"updated": "d.updated_at DESC", "created": "d.created_at DESC", "title": "d.title COLLATE NOCASE ASC",
         "date": "COALESCE(d.doc_date, d.created_at) DESC", "type": "d.doc_type ASC, d.title COLLATE NOCASE ASC",
         "department": "d.department ASC, d.title COLLATE NOCASE ASC"}


def prettify(filename: str) -> str:
    """A readable title from a file name: ``q3_budget-review.xlsx`` -> ``Q3 budget review``."""
    stem = Path(filename).stem
    text = " ".join(re.sub(r"[_\-]+", " ", stem).split())
    return (text[:1].upper() + text[1:]) if text else "Untitled document"


def safe_filename(filename: str) -> str:
    """The base name of what the client sent, with anything unusual replaced (it is only ever displayed)."""
    name = re.split(r"[\\/]", filename or "")[-1].strip()
    name = re.sub(r"[^\w .()\-]+", "_", name)[:180]
    return name or "upload"


def source_label(source: str) -> str:
    if source.startswith("simulated:"):
        key = source.split(":", 1)[1]
        spec = SPEC_BY_KEY.get(key)
        return f"{spec.name if spec else key} (simulated sample content)"
    return SOURCE_LABELS.get(source, source)


# ------------------------------------------------------------------------------------------------ creation
def create_document(brain: Brain, company_id: str, *, data: bytes, filename: str, uploaded_by: str | None,
                    title: str | None = None, owner_id: str | None = None, visibility: str | None = None,
                    departments: list[str] | None = None, users: list[str] | None = None,
                    roles: list[str] | None = None, department: str | None = None, doc_type: str | None = None,
                    source: str = "upload", simulated: bool = False, created_at: str | None = None,
                    document_id: str | None = None, as_meeting: bool = False, doc_date: str | None = None,
                    submit: bool = True) -> dict[str, Any]:
    """Store a file, create its document row and pipeline job, and hand the job to the worker."""
    filename = safe_filename(filename)
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise Invalid(f"{ext or 'This file type'} is not supported. Allowed: PDF, DOCX, XLSX, CSV, TXT, MD, PPTX.",
                      code="unsupported_type")
    if not data:
        raise Invalid("The file is empty.", code="empty_file")
    if len(data) > brain.settings.max_upload_bytes:
        raise TooLarge(f"The file is larger than the {brain.settings.max_upload_mb} MB limit.")
    if visibility is not None and visibility not in VISIBILITIES:
        raise Invalid(f"Unknown visibility '{visibility}'.")
    if doc_type is not None and doc_type not in DOC_TYPES:
        raise Invalid(f"Unknown document type '{doc_type}'.")
    now = created_at or now_iso()
    doc_id = document_id or new_id("doc")
    methods = {"title": "user" if title else "file name", "access": "uploader" if visibility else "default",
               "owner": "user" if owner_id else "uploader"}
    if doc_type:
        methods["doc_type"] = "user"
    if department:
        methods["department"] = "user"
    if as_meeting:
        methods["as_meeting"] = True
    if doc_date:
        methods["doc_date"] = "seed" if source == "seed" else "user"
    doc = {
        "id": doc_id, "company_id": company_id, "title": (title or prettify(filename)).strip()[:300],
        "filename": filename, "ext": ext, "mime": MIME_TYPES.get(ext, "application/octet-stream"), "size": len(data),
        "doc_type": doc_type or "other", "department": department or "", "owner_id": owner_id or uploaded_by,
        "uploaded_by": uploaded_by, "visibility": visibility or "company", "status": "queued", "version": 1,
        "source": source, "simulated": 1 if simulated else 0, "methods": methods, "doc_date": doc_date,
        "created_at": now, "updated_at": now,
    }
    brain.files.write(company_id, doc_id, ext, data)
    with brain.store.tx() as tx:
        tx.insert("documents", doc)
        if visibility:
            apply_access(tx, doc, visibility, departments or [], users or [], roles or [])
        job = create_job(tx, doc, requested_by=uploaded_by)
    doc["job_id"] = job["id"]
    if submit:
        brain.worker.submit(job["id"])
    return doc


def upload_documents(brain: Brain, principal: Principal, files: list[tuple[str, bytes]], *,
                     visibility: str | None = None, departments: list[str] | None = None,
                     users: list[str] | None = None, roles: list[str] | None = None,
                     department: str | None = None, doc_type: str | None = None,
                     as_meeting: bool = False) -> list[dict[str, Any]]:
    """Upload several files. Each gets its own result so one bad file does not fail the others."""
    if not files:
        raise Invalid("No files were sent.")
    results = []
    for filename, data in files:
        try:
            doc = create_document(brain, principal.company_id, data=data, filename=filename,
                                  uploaded_by=principal.user_id, visibility=visibility, departments=departments,
                                  users=users, roles=roles, department=department, doc_type=doc_type,
                                  as_meeting=as_meeting)
        except (Invalid, TooLarge) as exc:
            results.append({"filename": safe_filename(filename), "accepted": False, "document_id": None,
                            "job_id": None, "status": "rejected", "error": exc.message})
            audit.record(brain.store, principal, "document.upload", target_type="document", outcome="rejected",
                         detail={"filename": safe_filename(filename), "error": exc.message})
            continue
        audit.record(brain.store, principal, "document.upload", target_type="document", target_id=doc["id"],
                     detail={"filename": doc["filename"], "bytes": doc["size"], "visibility": doc["visibility"]})
        current = brain.store.one("SELECT status, duplicate_of FROM documents WHERE id = ?", (doc["id"],)) or {}
        results.append({"filename": doc["filename"], "accepted": True, "document_id": doc["id"],
                        "job_id": doc["job_id"], "status": current.get("status", "queued"), "error": None,
                        "duplicate_of": current.get("duplicate_of")})
    return results


# ------------------------------------------------------------------------------------------------ shaping
def _names(brain: Brain, company_id: str) -> dict[str, str]:
    return {r["id"]: r["name"] for r in brain.store.all("SELECT id, name FROM employees WHERE company_id = ?",
                                                        (company_id,))}


def public(doc: dict[str, Any], names: dict[str, str], titles: dict[str, str] | None = None) -> dict[str, Any]:
    """The list/detail shape of a document row."""
    def person(pid: str | None) -> dict[str, str] | None:
        return {"id": pid, "name": names.get(pid, "Unknown")} if pid else None

    methods = doc.get("methods") or {}
    return {
        "id": doc["id"], "title": doc["title"], "filename": doc["filename"], "ext": doc["ext"], "mime": doc["mime"],
        "size": doc["size"], "doc_type": doc["doc_type"], "doc_type_label": DOC_TYPES.get(doc["doc_type"], "Other"),
        "department": doc["department"], "owner": person(doc.get("owner_id")),
        "uploaded_by": person(doc.get("uploaded_by")), "visibility": doc["visibility"], "status": doc["status"],
        "error": doc.get("error"), "error_stage": doc.get("error_stage"), "version": doc["version"],
        "version_group": doc.get("version_group"), "supersedes_id": doc.get("supersedes_id"),
        "superseded_by": doc.get("superseded_by"),
        "superseded_by_title": (titles or {}).get(doc.get("superseded_by") or ""),
        "is_current": doc.get("superseded_by") is None, "duplicate_of": doc.get("duplicate_of"),
        "source": doc["source"], "source_label": source_label(doc["source"]), "simulated": bool(doc["simulated"]),
        "project_id": doc.get("project_id"), "summary": doc.get("summary") or "",
        "summary_engine": methods.get("summary", ""), "keywords": doc.get("keywords") or [],
        "n_chars": doc["n_chars"], "n_chunks": doc["n_chunks"], "n_pages": doc["n_pages"],
        "doc_date": doc.get("doc_date"), "effective_date": doc.get("effective_date"),
        "expiry_date": doc.get("expiry_date"), "created_at": doc["created_at"], "updated_at": doc["updated_at"],
        "indexed_at": doc.get("indexed_at"),
    }


def _row_filter(principal: Principal) -> tuple[str, list[Any]]:
    """Visible documents; unfinished ones only for their uploader, their owner and administrators."""
    clause, params = visible_clause(principal, "d")
    if principal.is_admin:
        return clause, params
    return f"({clause} AND (d.status = 'ready' OR d.uploaded_by = ? OR d.owner_id = ?))", \
        [*params, principal.user_id, principal.user_id]


def list_documents(brain: Brain, principal: Principal, *, q: str | None = None, doc_type: str | None = None,
                   department: str | None = None, status: str | None = None, source: str | None = None,
                   owner_id: str | None = None, project_id: str | None = None, visibility: str | None = None,
                   current_only: bool = False, include_duplicates: bool = False, sort: str = "updated",
                   page: int = 1, page_size: int = 25) -> dict[str, Any]:
    clause, params = _row_filter(principal)
    where = ["d.company_id = ?", clause]
    args: list[Any] = [principal.company_id, *params]
    if not include_duplicates and status != "duplicate":
        where.append("d.status != 'duplicate'")
    for column, value in (("doc_type", doc_type), ("department", department), ("status", status),
                          ("owner_id", owner_id), ("project_id", project_id), ("visibility", visibility)):
        if value:
            where.append(f"d.{column} = ?")
            args.append(value)
    if source:
        if source == "simulated":
            where.append("d.simulated = 1")
        else:
            where.append("d.source = ?")
            args.append(source)
    if current_only:
        where.append("d.superseded_by IS NULL")
    if q:
        where.append("(d.title LIKE ? OR d.filename LIKE ? OR d.summary LIKE ? OR d.keywords LIKE ?)")
        args += [f"%{q}%"] * 4
    sql_where = " AND ".join(where)
    total = int(brain.store.scalar(f"SELECT COUNT(*) FROM documents d WHERE {sql_where}", args) or 0)
    order = SORTS.get(sort, SORTS["updated"])
    page, page_size = max(1, page), max(1, min(page_size, 200))
    rows = brain.store.all(f"SELECT d.* FROM documents d WHERE {sql_where} ORDER BY {order}, d.id LIMIT ? OFFSET ?",
                           [*args, page_size, (page - 1) * page_size])
    names = _names(brain, principal.company_id)
    titles = visible_titles(brain, principal)
    facets = {}
    for column in ("doc_type", "department", "status", "visibility"):
        facets[column] = [{"value": r["v"], "count": r["n"]} for r in brain.store.all(
            f"SELECT d.{column} AS v, COUNT(*) AS n FROM documents d WHERE d.company_id = ? AND {clause} AND "
            f"d.status != 'duplicate' GROUP BY d.{column} ORDER BY n DESC", [principal.company_id, *params])]
    return {"items": [public(r, names, titles) for r in rows], "total": total, "page": page,
            "page_size": page_size, "facets": facets}


def visible_titles(brain: Brain, principal: Principal) -> dict[str, str]:
    clause, params = visible_clause(principal, "d")
    return {r["id"]: r["title"] for r in brain.store.all(
        f"SELECT d.id, d.title FROM documents d WHERE d.company_id = ? AND {clause}",
        [principal.company_id, *params])}


def acl_of(brain: Brain | Tx, document_id: str) -> list[dict[str, Any]]:
    store = brain.store if hasattr(brain, "store") else brain
    return store.all("SELECT kind, value FROM document_acl WHERE document_id = ?", (document_id,))  # type: ignore[union-attr]


def get_visible(brain: Brain, principal: Principal, document_id: str, *, action: str = "document.view",
                require_ready: bool = False) -> dict[str, Any]:
    """The document row if the caller may see it; otherwise NotFound (and an audit entry for the attempt)."""
    doc = brain.store.one("SELECT * FROM documents WHERE id = ? AND company_id = ?",
                          (document_id, principal.company_id))
    if doc is None:
        raise NotFound("Document")
    allowed = can_view(principal, doc, acl_of(brain, document_id))
    if allowed and doc["status"] != "ready" and not principal.is_admin and \
            principal.user_id not in (doc.get("uploaded_by"), doc.get("owner_id")):
        allowed = False
    if not allowed:
        audit.record(brain.store, principal, action, target_type="document", target_id=document_id,
                     outcome="denied", detail={"reason": "not authorised to see this document"})
        raise NotFound("Document")
    if require_ready and doc["status"] != "ready":
        raise Conflict("This document has not finished processing.", code="not_ready")
    return doc


def _audit_read(brain: Brain, principal: Principal, doc: dict[str, Any], action: str) -> None:
    detail: dict[str, Any] = {"title": doc["title"], "visibility": doc["visibility"]}
    if principal.is_admin and not can_view(principal.without_admin(), doc, acl_of(brain, doc["id"])):
        detail["privileged"] = True  # opened only because of the administrator role
    audit.record(brain.store, principal, action, target_type="document", target_id=doc["id"], detail=detail)


def processing_view(brain: Brain, document_id: str) -> dict[str, Any] | None:
    """The latest pipeline job of a document with its eleven stages."""
    job = brain.store.one("SELECT * FROM processing_jobs WHERE document_id = ? ORDER BY created_at DESC, "
                          "rowid DESC LIMIT 1", (document_id,))
    if job is None:
        return None
    return job_view(brain, job)


def job_view(brain: Brain, job: dict[str, Any]) -> dict[str, Any]:
    rows = {r["stage"]: r for r in brain.store.all("SELECT * FROM processing_stages WHERE job_id = ?", (job["id"],))}
    stages = []
    done = 0
    for number, key, name, description in STAGES:
        row = rows.get(number, {})
        status = row.get("status", "pending")
        if status in ("done", "skipped"):
            done += 1
        stages.append({"stage": number, "key": key, "name": name, "description": description, "status": status,
                       "started_at": row.get("started_at"), "duration_ms": row.get("duration_ms"),
                       "counts": row.get("counts") or {}, "message": row.get("message")})
    current = next((s for s in stages if s["status"] in ("running", "error")), None)
    return {"job_id": job["id"], "document_id": job["document_id"], "kind": job["kind"], "status": job["status"],
            "error": job.get("error"), "created_at": job["created_at"], "started_at": job.get("started_at"),
            "finished_at": job.get("finished_at"), "progress": round(done / len(STAGES), 3),
            "current_stage": current["stage"] if current else None, "stages": stages}


def versions_of(brain: Brain, principal: Principal, doc: dict[str, Any]) -> list[dict[str, Any]]:
    group = doc.get("version_group")
    if not group:
        return [{"id": doc["id"], "title": doc["title"], "version": doc["version"], "is_current": True,
                 "created_at": doc["created_at"], "status": doc["status"], "current": True}]
    clause, params = visible_clause(principal, "d")
    rows = brain.store.all(
        f"SELECT d.id, d.title, d.version, d.superseded_by, d.created_at, d.status FROM documents d "
        f"WHERE d.company_id = ? AND d.version_group = ? AND d.status != 'duplicate' AND {clause} "
        f"ORDER BY d.version DESC", [principal.company_id, group, *params])
    return [{"id": r["id"], "title": r["title"], "version": r["version"], "is_current": r["superseded_by"] is None,
             "created_at": r["created_at"], "status": r["status"], "current": r["id"] == doc["id"]} for r in rows]


def detail(brain: Brain, principal: Principal, document_id: str, *, log_view: bool = True) -> dict[str, Any]:
    doc = get_visible(brain, principal, document_id)
    if log_view:
        _audit_read(brain, principal, doc, "document.view")
    names = _names(brain, principal.company_id)
    titles = visible_titles(brain, principal)
    out = public(doc, names, titles)
    acl = acl_of(brain, document_id)
    out["access"] = {
        "visibility": doc["visibility"],
        "departments": [e["value"] for e in acl if e["kind"] == "department"],
        "users": [{"id": e["value"], "name": names.get(e["value"], "Unknown")} for e in acl if e["kind"] == "user"],
        "roles": [e["value"] for e in acl if e["kind"] == "role"],
        "can_manage": can_manage_document(principal, doc),
        "method": (doc.get("methods") or {}).get("access", ""),
    }
    out["important_dates"] = doc.get("important_dates") or []
    out["people"] = doc.get("people") or []
    out["organisations"] = doc.get("organisations") or []
    out["unlinked_mentions"] = doc.get("unlinked") or []
    out["amounts"] = doc.get("money") or []
    out["decision_sentences"] = doc.get("decision_sentences") or []
    out["methods"] = {k: str(v) for k, v in (doc.get("methods") or {}).items()}
    out["versions"] = versions_of(brain, principal, doc)
    out["processing"] = processing_view(brain, document_id)
    project = brain.store.one("SELECT id, name FROM projects WHERE id = ?", (doc.get("project_id"),)) \
        if doc.get("project_id") else None
    out["project"] = project
    meeting = brain.store.one("SELECT id, title, date FROM meetings WHERE company_id = ? AND document_id = ?",
                              (principal.company_id, document_id))
    out["meeting"] = meeting
    out["decisions"] = brain.store.all(
        "SELECT id, title, date, status, owner_id, excerpt, excerpt_start, excerpt_end FROM decisions "
        "WHERE company_id = ? AND document_id = ? ORDER BY excerpt_start", (principal.company_id, document_id))
    duplicate_title = titles.get(doc.get("duplicate_of") or "")
    out["duplicate_of_title"] = duplicate_title
    return out


def text_view(brain: Brain, principal: Principal, document_id: str) -> dict[str, Any]:
    doc = get_visible(brain, principal, document_id)
    row = brain.store.one("SELECT text FROM document_text WHERE document_id = ?", (document_id,))
    pages = brain.store.all("SELECT page, char_start AS start, char_end AS end FROM document_pages "
                            "WHERE document_id = ? ORDER BY page", (document_id,))
    chunks = brain.store.all("SELECT id, ord, char_start AS start, char_end AS end, page, section FROM chunks "
                             "WHERE document_id = ? ORDER BY ord", (document_id,))
    unit = {".pdf": "page", ".pptx": "slide", ".xlsx": "sheet"}.get(doc["ext"], "page")
    return {"document_id": document_id, "title": doc["title"], "text": row["text"] if row else "", "pages": pages,
            "page_unit": unit, "chunks": chunks}


def search_in_document(brain: Brain, principal: Principal, document_id: str, q: str,
                       limit: int = 50) -> dict[str, Any]:
    get_visible(brain, principal, document_id)
    row = brain.store.one("SELECT text FROM document_text WHERE document_id = ?", (document_id,))
    text = row["text"] if row else ""
    query = q.strip()
    matches: list[dict[str, Any]] = []
    if query and text:
        pages = brain.store.all("SELECT page, char_start, char_end FROM document_pages WHERE document_id = ? "
                                "ORDER BY page", (document_id,))
        pattern = re.compile(re.escape(query), re.IGNORECASE)
        found = list(pattern.finditer(text))
        if not found and " " in query:  # no exact phrase: fall back to the individual words
            words = [w for w in re.findall(r"\w{3,}", query)]
            if words:
                found = list(re.finditer("|".join(re.escape(w) for w in words), text, flags=re.IGNORECASE))
        for match in found[:limit]:
            start, end = match.start(), match.end()
            lo, hi = max(0, start - 70), min(len(text), end + 70)
            page = next((p["page"] for p in pages if p["char_start"] <= start < p["char_end"]), None)
            matches.append({"start": start, "end": end, "page": page,
                            "snippet": " ".join(text[lo:hi].split()),
                            "snippet_offset": len(" ".join(text[lo:start].split())) + (1 if lo < start else 0)})
        total = len(found)
    else:
        total = 0
    return {"document_id": document_id, "query": query, "total": total, "matches": matches}


def file_for_download(brain: Brain, principal: Principal, document_id: str) -> tuple[Path, dict[str, Any]]:
    doc = get_visible(brain, principal, document_id, action="document.download")
    path = brain.files.path(principal.company_id, doc["id"], doc["ext"])
    if not path.is_file():
        raise NotFound("The stored file")
    _audit_read(brain, principal, doc, "document.download")
    return path, doc


# ------------------------------------------------------------------------------------------------ changes
def _manageable(brain: Brain, principal: Principal, document_id: str, action: str) -> dict[str, Any]:
    doc = get_visible(brain, principal, document_id, action=action)
    if not can_manage_document(principal, doc):
        raise PermissionDenied("Only the owner, the department's managers or an administrator can do this.",
                               action=action, target=document_id)
    return doc


def update_metadata(brain: Brain, principal: Principal, document_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    doc = _manageable(brain, principal, document_id, "document.update")
    fields: dict[str, Any] = {}
    methods = dict(doc.get("methods") or {})
    if changes.get("title"):
        fields["title"] = str(changes["title"]).strip()[:300]
        methods["title"] = "user"
    if changes.get("doc_type"):
        if changes["doc_type"] not in DOC_TYPES:
            raise Invalid("Unknown document type.")
        fields["doc_type"] = changes["doc_type"]
        methods["doc_type"] = "user"
    if "department" in changes and changes["department"] is not None:
        fields["department"] = changes["department"]
        methods["department"] = "user"
    if "owner_id" in changes and changes["owner_id"]:
        if not brain.store.one("SELECT id FROM employees WHERE id = ? AND company_id = ?",
                               (changes["owner_id"], principal.company_id)):
            raise Invalid("Unknown owner.")
        fields["owner_id"] = changes["owner_id"]
        methods["owner"] = "user"
    if fields:
        fields["methods"] = methods
        fields["updated_at"] = now_iso()
        with brain.store.tx() as tx:
            tx.update("documents", document_id, fields)
            if "title" in fields:
                tx.update("entities", graph.eid("document", document_id), {"name": fields["title"]})
        brain.index.bump(principal.company_id)
        audit.record(brain.store, principal, "document.update", target_type="document", target_id=document_id,
                     detail={k: v for k, v in fields.items() if k not in ("methods", "updated_at")})
    return detail(brain, principal, document_id, log_view=False)


def set_access(brain: Brain, principal: Principal, document_id: str, visibility: str,
               departments: list[str], users: list[str], roles: list[str]) -> dict[str, Any]:
    doc = _manageable(brain, principal, document_id, "document.access_changed")
    if visibility not in VISIBILITIES:
        raise Invalid(f"Unknown visibility '{visibility}'.")
    known_departments = {d["name"] for d in brain.store.all("SELECT name FROM departments WHERE company_id = ?",
                                                            (principal.company_id,))}
    if any(d not in known_departments for d in departments):
        raise Invalid("Unknown department in the access list.")
    known_users = {u["id"] for u in brain.store.all("SELECT id FROM employees WHERE company_id = ?",
                                                    (principal.company_id,))}
    if any(u not in known_users for u in users):
        raise Invalid("Unknown user in the access list.")
    before = {"visibility": doc["visibility"], "acl": acl_of(brain, document_id)}
    with brain.store.tx() as tx:
        apply_access(tx, doc, visibility, departments, users, roles)
        methods = dict(doc.get("methods") or {})
        methods["access"] = f"set by {principal.name}"
        tx.update("documents", document_id, {"methods": methods, "updated_at": now_iso()})
        audit.record(tx, principal, "document.access_changed", target_type="document", target_id=document_id,
                     detail={"title": doc["title"], "before": before,
                             "after": {"visibility": visibility, "departments": departments, "users": users,
                                       "roles": roles}})
    brain.index.bump(principal.company_id)
    brain.refresh_insights(principal.company_id)
    return detail(brain, principal, document_id, log_view=False)


def reprocess(brain: Brain, principal: Principal, document_id: str) -> dict[str, Any]:
    doc = _manageable(brain, principal, document_id, "document.reprocess")
    if doc["status"] in ("queued", "processing"):
        raise Conflict("This document is already being processed.", code="already_processing")
    if doc["status"] == "duplicate":
        raise Conflict("A duplicate has no stored file to reprocess.", code="duplicate")
    if not brain.files.path(principal.company_id, doc["id"], doc["ext"]).is_file():
        raise Conflict("The stored file is missing, so the document cannot be reprocessed.", code="file_missing")
    with brain.store.tx() as tx:
        job = create_job(tx, doc, kind="reprocess", from_stage=3, requested_by=principal.user_id)
        tx.update("documents", document_id, {"status": "queued", "error": None, "error_stage": None})
        audit.record(tx, principal, "document.reprocess", target_type="document", target_id=document_id,
                     detail={"title": doc["title"], "job_id": job["id"]})
    brain.index.bump(principal.company_id)
    brain.worker.submit(job["id"])
    return job_view(brain, brain.store.one("SELECT * FROM processing_jobs WHERE id = ?", (job["id"],)) or job)


def delete_document_rows(brain: Brain, tx: Tx, doc: dict[str, Any]) -> None:
    """Remove a document and everything derived only from it (inside one transaction)."""
    company_id, document_id = doc["company_id"], doc["id"]
    for meeting in tx.all("SELECT id FROM meetings WHERE company_id = ? AND document_id = ?",
                          (company_id, document_id)):
        graph.remove_entity(tx, graph.eid("meeting", meeting["id"]))
    for decision in tx.all("SELECT id FROM decisions WHERE company_id = ? AND document_id = ?",
                           (company_id, document_id)):
        graph.remove_entity(tx, graph.eid("decision", decision["id"]))
    for table in ("meetings", "decisions", "action_items"):
        tx.run(f"DELETE FROM {table} WHERE company_id = ? AND document_id = ?", (company_id, document_id))
    graph.remove_document_graph(tx, company_id, document_id)
    for table in ("chunks", "embeddings", "document_pages", "document_mentions", "document_acl",
                  "processing_stages", "processing_jobs"):
        tx.run(f"DELETE FROM {table} WHERE document_id = ?", (document_id,))
    tx.run("DELETE FROM document_text WHERE document_id = ?", (document_id,))
    tx.run("UPDATE contracts SET document_id = NULL WHERE document_id = ?", (document_id,))
    tx.run("UPDATE processes SET document_id = NULL WHERE document_id = ?", (document_id,))
    for memory in tx.all("SELECT id, document_ids FROM memories WHERE company_id = ?", (company_id,)):
        if document_id in (memory.get("document_ids") or []):
            tx.update("memories", memory["id"],
                      {"document_ids": [d for d in memory["document_ids"] if d != document_id]})
    # Repair the version chain: the previous version becomes current again, or the next one skips this one.
    if doc.get("superseded_by"):
        tx.update("documents", doc["superseded_by"], {"supersedes_id": doc.get("supersedes_id")})
        if doc.get("supersedes_id"):
            tx.update("documents", doc["supersedes_id"], {"superseded_by": doc["superseded_by"]})
    elif doc.get("supersedes_id"):
        tx.update("documents", doc["supersedes_id"], {"superseded_by": None})
    tx.run("UPDATE documents SET duplicate_of = NULL WHERE duplicate_of = ?", (document_id,))
    tx.run("DELETE FROM activity WHERE company_id = ? AND document_id = ?", (company_id, document_id))
    tx.run("DELETE FROM notifications WHERE company_id = ? AND document_id = ?", (company_id, document_id))
    tx.run("DELETE FROM documents WHERE id = ?", (document_id,))


def delete(brain: Brain, principal: Principal, document_id: str) -> dict[str, Any]:
    doc = _manageable(brain, principal, document_id, "document.delete")
    if doc["status"] == "processing":
        raise Conflict("Wait until processing has finished before deleting this document.", code="processing")
    with brain.store.tx() as tx:
        delete_document_rows(brain, tx, doc)
        feed.add_activity(tx, principal.company_id, "document.deleted", "A document was deleted and removed "
                          "from the index", summary=doc["title"], actor_id=principal.user_id, audience="admins")
        audit.record(tx, principal, "document.delete", target_type="document", target_id=document_id,
                     detail={"title": doc["title"], "passages_removed": doc["n_chunks"]})
    brain.files.delete(principal.company_id, doc["id"], doc["ext"])
    brain.index.bump(principal.company_id)
    brain.refresh_insights(principal.company_id)
    return {"deleted": True, "document_id": document_id, "reindexed": True}


def active_jobs(brain: Brain, principal: Principal, document_ids: list[str] | None = None,
                limit: int = 50) -> list[dict[str, Any]]:
    """Pipeline progress for the caller's recent uploads (or the given documents)."""
    clause, params = _row_filter(principal)
    if document_ids:
        marks = ", ".join("?" for _ in document_ids)
        docs = brain.store.all(f"SELECT d.id, d.title, d.filename, d.status, d.duplicate_of FROM documents d "
                               f"WHERE d.company_id = ? AND {clause} AND d.id IN ({marks})",
                               [principal.company_id, *params, *document_ids])
    else:
        docs = brain.store.all(
            f"SELECT d.id, d.title, d.filename, d.status, d.duplicate_of FROM documents d WHERE d.company_id = ? "
            f"AND {clause} AND (d.status IN ('queued', 'processing') OR d.uploaded_by = ?) "
            f"ORDER BY d.created_at DESC LIMIT ?", [principal.company_id, *params, principal.user_id, limit])
    out = []
    for doc in docs:
        view = processing_view(brain, doc["id"])
        if view:
            view.update({"title": doc["title"], "filename": doc["filename"], "document_status": doc["status"],
                         "duplicate_of": doc["duplicate_of"]})
            out.append(view)
    return out
