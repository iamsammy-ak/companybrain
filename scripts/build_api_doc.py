"""Regenerate ``docs/API.md`` from the running application's OpenAPI schema.

The route list, parameters, request bodies and response models are read from the application, so the reference
cannot drift from the code. The introduction (conventions and the main payloads) and the access rule of every
endpoint are written here by hand; a test fails when a route has no access rule or is missing from the document.

Run from the repository root::

    python scripts/build_api_doc.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

SIGNED_IN = "Any signed-in user."
VISIBLE = "Any signed-in user; only records and documents the caller may view are returned."
ADMIN = "Administrator only (403 otherwise; the refusal is audited)."
MANAGER_OF_DOC = ("The document's owner or uploader, the head of its department, a manager of its department "
                  "(not for confidential documents) or an administrator. 404 if the caller cannot view it.")
SOURCES = "Administrators and department heads (403 otherwise; the refusal is audited)."
VISIBLE_ONE = "Any signed-in user who may view the record; otherwise 404 (same answer as for a missing id)."

ACCESS: dict[str, str] = {
    "GET /api/auth/users": "Public. Lists the demo users that can sign in (no password in this demo).",
    "POST /api/auth/login": "Public. Only users flagged for demo sign-in are accepted. Sets the session cookie.",
    "POST /api/auth/logout": "Public. Clears the session cookie.",
    "GET /api/auth/me": SIGNED_IN,
    "GET /api/companies": "Any signed-in user; lists the companies the account is a member of.",
    "POST /api/companies": "Any signed-in user; the caller becomes Administrator of the new, empty company.",
    "POST /api/companies/switch": "Any signed-in user who is a member of the target company (404 otherwise).",
    "GET /api/system/status": "Any signed-in user; counts cover only what the caller may view.",
    "GET /api/meta/options": SIGNED_IN,
    "GET /api/home": "Any signed-in user; every counter, list and insight is computed from what the caller may view.",
    "GET /api/activity": VISIBLE,
    "GET /api/notifications": "Any signed-in user; own notifications (insights and documents the caller may view).",
    "POST /api/notifications/read-all": SIGNED_IN,
    "POST /api/notifications/{notification_id}/read": SIGNED_IN,
    "GET /api/search": VISIBLE,
    "GET /api/explorer": VISIBLE,
    "POST /api/ask": ("Any signed-in user. Retrieval runs on an index built only from documents the caller may "
                      "view; a conversation belongs to the user who started it (404 for anyone else)."),
    "GET /api/ask/suggestions": SIGNED_IN,
    "GET /api/conversations": "Any signed-in user; own conversations only.",
    "GET /api/conversations/{conversation_id}": "The user who owns the conversation (404 otherwise).",
    "DELETE /api/conversations/{conversation_id}": "The user who owns the conversation (404 otherwise).",
    "GET /api/graph": ("Any signed-in user. Nodes of documents, meetings, decisions and contracts the caller may "
                       "not view are left out, and an edge is shown only when both ends are visible; evidence "
                       "counts cover visible documents only."),
    "GET /api/graph/search": VISIBLE,
    "GET /api/graph/nodes/{node_id}": VISIBLE_ONE,
    "GET /api/documents": VISIBLE,
    "POST /api/documents/upload": ("Any signed-in user. The uploader may set the access; otherwise the default "
                                   "policy of the document type applies. Bad files are rejected one by one."),
    "GET /api/processing/jobs": "Any signed-in user; jobs of documents the caller may view.",
    "GET /api/documents/{document_id}": ("Any signed-in user who may view the document; otherwise 404, audited as "
                                         "denied. An administrator's read of a document they could not otherwise "
                                         "open is audited as a privileged read."),
    "PATCH /api/documents/{document_id}": MANAGER_OF_DOC,
    "DELETE /api/documents/{document_id}": MANAGER_OF_DOC,
    "GET /api/documents/{document_id}/text": VISIBLE_ONE,
    "GET /api/documents/{document_id}/search": VISIBLE_ONE,
    "GET /api/documents/{document_id}/processing": VISIBLE_ONE,
    "GET /api/documents/{document_id}/versions": "Any signed-in user who may view the document; versions the "
                                                 "caller may not view are left out.",
    "GET /api/documents/{document_id}/file": VISIBLE_ONE + " The download is audited.",
    "POST /api/documents/{document_id}/reprocess": MANAGER_OF_DOC,
    "PUT /api/documents/{document_id}/access": MANAGER_OF_DOC + " The change is audited with before and after.",
    "GET /api/memories": "Any signed-in user; a memory is listed only when every source document is visible to "
                         "the caller (and, for department memories, the caller is in the department).",
    "POST /api/memories": "Any signed-in user; source documents must be documents the author may view.",
    "GET /api/memories/{memory_id}": VISIBLE_ONE,
    "PATCH /api/memories/{memory_id}": "The author, a manager or head of the memory's department, or an "
                                       "administrator (403 otherwise).",
    "POST /api/memories/{memory_id}/archive": "Same as editing the memory.",
    "POST /api/memories/{memory_id}/restore": "Same as editing the memory.",
    "GET /api/memories/{memory_id}/history": VISIBLE_ONE,
    "GET /api/people": "Any signed-in user. Directory data only.",
    "GET /api/people/expertise": "Any signed-in user; evidence comes only from records and documents the caller "
                                 "may view.",
    "GET /api/people/{employee_id}": "Any signed-in user; documents, meetings and decisions on the profile are "
                                     "limited to what the caller may view.",
    "GET /api/projects": VISIBLE,
    "GET /api/projects/{project_id}": VISIBLE,
    "GET /api/suppliers": "Any signed-in user; contracts appear only when their source document is visible.",
    "GET /api/suppliers/{supplier_id}": "Any signed-in user; contracts and documents are limited to visible ones.",
    "GET /api/customers": VISIBLE,
    "GET /api/customers/{customer_id}": VISIBLE,
    "GET /api/contracts": "Any signed-in user; a contract is listed only when its source document is visible.",
    "GET /api/processes": SIGNED_IN,
    "GET /api/meetings": "Any signed-in user; a meeting is listed only when its transcript is visible.",
    "POST /api/meetings/upload": "Any signed-in user (same rules as a document upload).",
    "POST /api/meetings/text": "Any signed-in user (same rules as a document upload).",
    "GET /api/meetings/{meeting_id}": VISIBLE_ONE,
    "PATCH /api/meetings/{meeting_id}": "Any signed-in user who may view the meeting; the correction is audited.",
    "GET /api/decisions": "Any signed-in user; a decision is listed only when its source document is visible.",
    "GET /api/decisions/{decision_id}": VISIBLE_ONE,
    "PATCH /api/decisions/{decision_id}": "Any signed-in user who may view the decision; the correction is "
                                          "audited with before and after.",
    "GET /api/action-items": "Any signed-in user; items of meetings the caller may view.",
    "PATCH /api/action-items/{action_id}": "Any signed-in user who may view the item; the correction is audited.",
    "GET /api/insights": "Any signed-in user; an insight is shown only when every evidence document is visible.",
    "POST /api/insights/refresh": SIGNED_IN,
    "GET /api/insights/{insight_id}": VISIBLE_ONE,
    "POST /api/insights/{insight_id}/dismiss": "Any signed-in user who may view the insight; audited.",
    "POST /api/insights/{insight_id}/investigate": "Any signed-in user who may view the insight; audited.",
    "POST /api/insights/{insight_id}/reopen": "Any signed-in user who may view the insight; audited.",
    "GET /api/data-sources": SIGNED_IN,
    "POST /api/data-sources/csv/preview": SIGNED_IN,
    "POST /api/data-sources/csv/import": SOURCES + " Only an administrator can import administrators.",
    "POST /api/data-sources/rest/pull": SOURCES + " Every outbound request is audited.",
    "GET /api/data-sources/{key}": SIGNED_IN,
    "PATCH /api/data-sources/{key}": SOURCES,
    "POST /api/data-sources/{key}/connect": SOURCES,
    "POST /api/data-sources/{key}/simulate": SOURCES,
    "POST /api/data-sources/{key}/sync": SOURCES,
    "POST /api/data-sources/{key}/disconnect": SOURCES,
    "DELETE /api/data-sources/{key}/data": SOURCES,
    "GET /api/data-sources/{key}/runs": SIGNED_IN,
    "GET /api/admin/users": ADMIN,
    "PATCH /api/admin/users/{user_id}": ADMIN + " The last administrator cannot demote or deactivate themselves.",
    "GET /api/admin/access-policies": ADMIN,
    "PUT /api/admin/access-policies/{doc_type}": ADMIN,
    "GET /api/admin/tokens": ADMIN + " The token itself is never returned here.",
    "POST /api/admin/tokens": ADMIN + " The token is returned once; only its SHA-256 hash is stored.",
    "DELETE /api/admin/tokens/{token_id}": ADMIN,
    "GET /api/admin/audit": ADMIN,
    "GET /api/admin/audit/export": ADMIN + " The export itself is audited.",
    "GET /api/settings/model": "Any signed-in user. Never returns a key, only whether one is set and a masked tail.",
    "PUT /api/settings/model": ADMIN,
    "DELETE /api/settings/model": ADMIN,
    "POST /api/settings/model/test": ADMIN + " This is the only call that contacts the model provider on request.",
    "POST /api/admin/reindex": ADMIN,
    "POST /api/admin/reset-demo": ADMIN + " Only from the demo company (409 otherwise).",
    "GET /api/v1/health": "Public.",
    "POST /api/v1/ask": ("API token (`Authorization: Bearer <token>`, created in Administration). The answer uses "
                         "the permissions of `on_behalf_of` (an e-mail address of a directory user); an unknown or "
                         "missing address gets company-wide documents only. Every call is audited."),
}

TAG_TITLES = {
    "auth": "Sign-in, session and companies", "system": "System", "home": "Intelligence Home",
    "notifications": "Notifications", "search": "Search and Knowledge Explorer", "ask": "Ask CompanyBrain",
    "graph": "Knowledge graph", "documents": "Documents and the processing pipeline", "memory": "Company Memory",
    "people": "People and expertise", "projects": "Projects", "directory": "Suppliers, customers, contracts and "
    "processes", "meetings": "Meetings", "decisions": "Decisions and action items", "insights": "Insights",
    "data-sources": "Data sources", "administration": "Administration", "external-api": "External API (/api/v1)",
}

INTRO = '''# CompanyBrain API

Base URL: `http://127.0.0.1:8810`. Interactive documentation: `/docs`. Machine-readable schema: `/openapi.json`.
This file is generated by `scripts/build_api_doc.py` from the application's own schema; the introduction and the
access rule of each endpoint are written by hand.

## Conventions

- **Session.** `POST /api/auth/login` with `{"user_id": "emp_tom_becker"}` sets an HttpOnly cookie `cb_session`
  (HMAC-signed; SameSite=Lax). Every other `/api` call needs it, except `/api/auth/users`, `/api/auth/login`,
  `/api/auth/logout`, `/api/v1/health` and `/api/v1/ask` (bearer token). The role, department and company are read
  from the database on every request, never from the cookie.
- **Errors.** Always `{"error": {"code": "...", "message": "..."}}`. Codes: `unauthenticated` (401),
  `permission_denied` (403), `not_found` (404), `method_not_allowed` (405), `conflict` and specific conflict codes
  such as `last_administrator`, `not_connected`, `no_simulator` (409), `too_large` (413), `validation_error` and
  `invalid_url` (422), `llm_required` (400), `fetch_failed`, `provider_error`, `llm_error` (502), `server_error`
  (500). A record the caller may not view answers **404**, exactly like a record that does not exist.
- **Permissions.** Filtering happens in the service layer and inside retrieval, not in the client. Lists, counts,
  facets, graph nodes, insights and answers are computed only from what the caller may view.
- **Dates** are ISO strings (`YYYY-MM-DD`; timestamps `YYYY-MM-DDTHH:MM:SSZ`). **Ids** are strings; seeded ids are
  stable (`doc_<slug>`, `mtg_<slug>`, `dec_<slug>_<n>`, `emp_<first>_<last>`, `prj_<slug>`, `sup_<slug>`,
  `cus_<slug>`); graph node ids are `<type>:<record id>`, for example `project:prj_alpha`.
- **Links.** Fields named `url` or `link` are paths for the web app, for example
  `/documents/doc_expense_policy?start=211&end=296` (open the document and highlight characters 211 to 296 of its
  text as returned by `GET /api/documents/{id}/text`).
- **Honest labels.** `engine.retrieval` is `keyword` or `hybrid`; `engine.answer` is `extractive` or `model`; the
  `*_label` fields are the sentences to show. Data source `status` is `connected` only after a real check
  succeeded; simulators report `simulated`, built-in paths `built_in`. Documents ingested by a simulator have
  `simulated: true` and `source: "simulated:<connector>"`.

## Demo users

`GET /api/auth/users` returns them. The ones used most in the demo:

| id | Name | Role | Department | Sees |
|---|---|---|---|---|
| `emp_marco_bellini` | Marco Bellini | administrator | Operations | everything (privileged reads audited) |
| `emp_elena_marchetti` | Elena Marchetti | department_head, executive | Operations (CEO) | every department-level document |
| `emp_sofia_ricci` | Sofia Ricci | department_head, executive | Finance (CFO) | Finance confidential documents |
| `emp_hannah_vogel` | Hannah Vogel | department_head | HR | HR confidential documents |
| `emp_luca_ferraro` | Luca Ferraro | department_head | Procurement | contracts and supplier files |
| `emp_alessandro_russo` | Alessandro Russo | manager | Engineering | company-wide and Engineering documents |
| `emp_stefan_novak` | Stefan Novak | employee | Procurement | company-wide and Procurement documents |
| `emp_tom_becker` | Tom Becker | employee | Engineering | company-wide documents only (31 of 40) |

## The answer payload (`POST /api/ask`, `POST /api/v1/ask`)

```json
{
  "question": "What is our current remote working policy?",
  "answer": "The current version is **Remote Working Policy v2** (version 2, effective ...). [1]\\n- Employees may work remotely for up to 3 remote days per week, agreed with their manager. [2]\\n...",
  "abstained": false,
  "tier": "direct",
  "question_type": "policy",
  "confidence": {"score": 0.9, "label": "high", "basis": "The current version of the best-matching policy document; superseded versions are not quoted."},
  "citations": [
    {
      "n": 2, "kind": "document",
      "document_id": "doc_remote_working_policy_v2", "title": "Remote Working Policy v2",
      "doc_type": "policy", "doc_type_label": "Policy", "department": "HR",
      "owner": {"id": "emp_hannah_vogel", "name": "Hannah Vogel"},
      "date": "2025-11-14", "version": 2, "superseded": false, "superseded_by": null,
      "source": "seed", "source_label": "Demo data", "simulated": false,
      "chunk_id": 48, "page": null, "page_unit": null, "section": "Remote Working Policy v2",
      "excerpt": "…explains how employees of NovaTech Solutions may work remotely. ... Employees may work remotely for up to 3 remote days per week, agreed with their manager. ...",
      "highlights": [[168, 256]],
      "quote": "Employees may work remotely for up to 3 remote days per week, agreed with their manager.",
      "char_start": 314, "char_end": 402,
      "url": "/documents/doc_remote_working_policy_v2?start=314&end=402",
      "record": null
    }
  ],
  "related": {"people": [], "projects": [], "decisions": [], "meetings": [], "organisations": [], "documents": []},
  "engine": {
    "answer": "extractive", "answer_label": "Extractive answer: no language model connected",
    "retrieval": "keyword", "retrieval_label": "Keyword retrieval (BM25 + metadata + knowledge-graph expansion)",
    "model": {"connected": false, "provider": null, "model": null, "label": "Deterministic engine: no language model connected"}
  },
  "trace": {
    "understanding": {"question_type": "policy", "question_type_label": "Current policy or rule", "entities": [], "departments": [], "time": null, "document_types": ["policy"], "meeting_types": [], "keywords": ["policy", "remot", "work"], "wants_latest": true, "used_previous_turn": false, "notes": []},
    "retrieval": {"engine": "keyword", "searchable_documents": 31, "searchable_passages": 94, "candidates": 32, "passages_kept": 8, "documents_kept": 5, "evidence_coverage": 1.0, "matched_terms": [], "missing_terms": [], "phrase_matches": [], "boosts": [], "graph_expansion": [],
      "top_passages": [{"document_id": "doc_remote_working_policy_v2", "title": "Remote Working Policy v2", "section": "Remote Working Policy v2", "score": 1.495, "reasons": ["document type matches (policy)"], "superseded": false, "cited": true}]},
    "permission": {"applied": true, "user": "Tom Becker", "role": "employee", "role_label": "Employee", "department": "Engineering", "searchable_documents": 31, "note": "The index for this question was built only from documents this user may open. Other documents were not searched, counted or scored."},
    "answer": {"strategy": "structured:current_policy", "engine": "extractive", "sentences": 7, "cited_sentences": 7, "dropped_sentences": 0, "citations": 6, "abstained": false, "abstain_reason": null, "abstain_threshold": 0.55, "model_note": "", "notes": [], "evidence": {"best_sentence_coverage": 1.0, "phrase_matches": []}},
    "steps": [{"key": "understanding", "title": "Understood the question", "detail": "Current policy or rule; entities: none", "count": 0}],
    "timing_ms": 125
  },
  "follow_ups": ["What changed compared with the previous version?", "Who owns this policy?"],
  "conversation_id": "cnv_9a7b16f62132", "message_id": "msg_56c5d2de6ae1",
  "asked_by": {"id": "emp_tom_becker", "name": "Tom Becker", "role": "employee"},
  "created_at": "2026-11-26T17:41:55Z"
}
```

- `answer` is Markdown-light: `**bold**`, lines starting with `- ` are list items, `[n]` are citation markers
  that match `citations[].n` (numbered from 1 in order of first use). Every sentence carries at least one marker.
- A citation has `kind: "document"` (a span of a document: `quote` is exactly
  `text[char_start:char_end]` of `GET /api/documents/{id}/text`; `excerpt` is the surrounding passage and
  `highlights` are offsets of the quote inside `excerpt`) or `kind: "record"` (a structured record such as a
  project, a person or a decision: `record` is `{type, id, name, url}` and the document fields are null).
- `tier` says which of three replies this is. `direct`: the statements answer the question. `closest_passages`:
  no statement that answers it directly was found, but passages the caller may view are about its subject; up to
  three of their sentences are quoted under the first line `I couldn't find a direct statement of this; these are
  the closest passages you have access to:`, `confidence.label` is `low` (score 0.3),
  `trace.answer.strategy` is `closest_passages` and `abstained` is false. Show such an answer as related reading,
  not as the answer. `refused`: see the next point.
- When nothing the caller may view supports an answer: `tier: "refused"`, `abstained: true`, `answer` is exactly
  `I couldn't find this in the company knowledge you have access to.`, `citations` is empty,
  `confidence.label` is `none` and `trace.answer.abstain_reason` says why. The wording is the same whether the
  information does not exist or the caller may not see it.
- `trace.permission.searchable_documents` is the number of documents in the caller's index. Nothing in the trace
  refers to documents outside it.
- With a model connected, `engine.answer` is `model` only when the model's answer passed the citation check;
  otherwise the extractive answer is returned and `trace.answer.model_note` says why.
- `POST /api/ask` body: `{"question": "...", "conversation_id": null}`. Send the `conversation_id` of the previous
  answer to ask a follow-up ("Have we faced this problem before?").
- `POST /api/v1/ask` returns the same payload plus
  `on_behalf_of: {"email", "known_user", "role", "scope"}`; `conversation_id` is null (nothing is stored).

## The graph payload (`GET /api/graph`)

```json
{
  "nodes": [{"id": "project:prj_alpha", "type": "project", "type_label": "Project", "ref_id": "prj_alpha", "label": "Project Alpha", "department": "Engineering", "subtitle": "in progress", "degree": 20}],
  "edges": [{"id": "employee:emp_emma_lindqvist|AUTHORED|document:doc_project_alpha_charter", "source": "employee:emp_emma_lindqvist", "target": "document:doc_project_alpha_charter", "type": "AUTHORED", "label": "authored", "evidence_count": 1, "has_evidence": true, "origin": "extracted", "confidence": 1.0}],
  "stats": {"nodes": 21, "edges": 66, "evidence_backed_edges": 66, "by_type": [{"type": "employee", "label": "Employee", "count": 5}], "by_relation": [{"type": "MANAGES", "label": "manages", "count": 1}]},
  "focus": "project:prj_alpha", "depth": 1, "matches": [], "truncated": false
}
```

Query parameters: `types` and `relations` (comma-separated), `department`, `q` (name search; matching ids in
`matches`), `focus` (a node id) with `depth` 1 to 3, `limit`. Node types: employee, department, project, supplier,
customer, document, meeting, contract, decision, process. `GET /api/graph/nodes/{node_id}` returns the node, its
record fields, `related` (grouped neighbours) and `edges[]` with `evidence[]`
(`document_id`, `document_title`, `quote`, `start`, `end`, `url`). An edge with `has_evidence: false` comes from
the directory (for example a reporting line) and has no document behind it.

## Pipeline progress (`GET /api/documents/{id}/processing`, `GET /api/processing/jobs`)

```json
{
  "job_id": "job_c31298ec3f0d", "document_id": "doc_expense_policy", "kind": "ingest",
  "status": "done", "error": null, "progress": 1.0, "current_stage": null,
  "created_at": "2026-11-23T02:56:52Z", "started_at": "2026-11-23T02:56:52Z", "finished_at": "2026-11-23T02:56:52Z",
  "stages": [
    {"stage": 1, "key": "source", "name": "Source connection", "description": "The file is received from its source and checked.", "status": "done", "started_at": "2026-11-23T02:56:52Z", "duration_ms": 0, "counts": {"bytes": 37229, "source": "seed"}, "message": "Demo data generated at first start"},
    {"stage": 8, "key": "embedding", "name": "Embedding generation", "description": "...", "status": "skipped", "started_at": null, "duration_ms": null, "counts": {}, "message": "Skipped: semantic embeddings not enabled"}
  ],
  "title": "Expense Policy", "filename": "expense-policy.docx", "document_status": "ready", "duplicate_of": null
}
```

- Stage keys in order: `source`, `ingestion`, `extraction`, `cleaning`, `classification`, `entities`, `chunking`,
  `embedding`, `indexing`, `graph`, `available`. Stage `status`: `pending`, `running`, `done`, `skipped`, `error`.
- Job `status`: `queued`, `running`, `done`, `duplicate`, `error`. Job `kind`: `ingest`, `reprocess` (from stage
  3), `reindex` (from stage 7). Document `status`: `queued`, `processing`, `ready`, `duplicate`, `error`.
- `POST /api/documents/upload` (multipart, field `files` repeated; optional form fields `visibility`,
  `departments`, `users`, `roles` as comma-separated lists, `department`, `doc_type`, `as_meeting`) answers `202`
  with `{"results": [{"filename", "accepted", "document_id", "job_id", "status", "error", "duplicate_of"}],
  "accepted", "rejected"}`. Poll `GET /api/processing/jobs?document_ids=<id>,<id>` until every job is `done`,
  `duplicate` or `error` (without `document_ids` it returns the caller's own recent uploads). `title`, `filename`
  and `document_status` are filled in the job list.
- A failed document keeps `status: "error"`, `error` and `error_stage`; the failing stage has `status: "error"`
  and the later stages stay `pending`.
'''


def type_of(schema: dict[str, Any], schemas: dict[str, Any]) -> str:
    """A short type expression for an OpenAPI schema node."""
    if "$ref" in schema:
        return schema["$ref"].split("/")[-1]
    if "anyOf" in schema:
        parts = [type_of(s, schemas) for s in schema["anyOf"]]
        return " | ".join(dict.fromkeys(parts))
    if "allOf" in schema:
        return " & ".join(type_of(s, schemas) for s in schema["allOf"])
    kind = schema.get("type")
    if kind == "array":
        items = schema.get("items") or {}
        if "prefixItems" in schema:
            return "[" + ", ".join(type_of(s, schemas) for s in schema["prefixItems"]) + "]"
        return f"{type_of(items, schemas)}[]" if items else "any[]"
    if kind == "object":
        extra = schema.get("additionalProperties")
        if isinstance(extra, dict) and extra:
            return f"{{[key]: {type_of(extra, schemas)}}}"
        return "object"
    if kind == "null":
        return "null"
    if "enum" in schema:
        return " | ".join(repr(v) for v in schema["enum"])
    if kind == "string" and schema.get("format") == "binary":
        return "file"
    return kind or "any"


def fields_of(name: str, schemas: dict[str, Any]) -> list[str]:
    schema = schemas[name]
    required = set(schema.get("required") or [])
    lines = []
    for key, prop in (schema.get("properties") or {}).items():
        mark = "" if key in required else "?"
        lines.append(f"{key}{mark}: {type_of(prop, schemas)}")
    return lines


def build() -> str:
    from companybrain.app import create_app
    from companybrain.config import Settings

    with tempfile.TemporaryDirectory(prefix="companybrain-doc-") as tmp:
        app = create_app(Settings(home=Path(tmp), seed_demo=False, retrieval="keyword"))
        try:
            spec = app.openapi()
        finally:
            app.state.brain.close()
    schemas = spec["components"]["schemas"]
    by_tag: dict[str, list[tuple[str, str, dict[str, Any]]]] = {}
    for path, item in spec["paths"].items():
        for method, operation in item.items():
            by_tag.setdefault(operation["tags"][0], []).append((method.upper(), path, operation))
    out = [INTRO.rstrip(), "", "## Endpoints", ""]
    total = sum(len(v) for v in by_tag.values())
    out.append(f"{total} operations. `?` after a field name means optional. Types refer to the schemas at the "
               "end of this file.")
    out.append("")
    used: set[str] = set()
    for tag, operations in by_tag.items():
        out += [f"### {TAG_TITLES.get(tag, tag)}", ""]
        for method, path, operation in operations:
            key = f"{method} {path}"
            if key not in ACCESS:
                raise SystemExit(f"No access rule written for {key}")
            used.add(key)
            out.append(f"#### `{method} {path}`")
            out.append("")
            out.append(operation.get("summary", "").rstrip(".") + ".")
            description = " ".join((operation.get("description") or "").split())
            if description:
                out.append(description.replace("``", "`"))
            out.append("")
            out.append(f"- **Access:** {ACCESS[key]}")
            query = [p for p in operation.get("parameters", []) if p["in"] == "query"]
            if query:
                parts = []
                for parameter in query:
                    schema = parameter.get("schema", {})
                    text = f"`{parameter['name']}` ({type_of(schema, schemas)}"
                    if "default" in schema and schema["default"] is not None:
                        text += f", default {schema['default']!r}".replace("'", '"')
                    parts.append(text + ")")
                out.append("- **Query:** " + ", ".join(parts))
            body = (operation.get("requestBody") or {}).get("content") or {}
            for content_type, content in body.items():
                schema = content["schema"]
                if "$ref" in schema:
                    name = schema["$ref"].split("/")[-1]
                    label = "multipart form" if "multipart" in content_type else f"`{name}`"
                    out.append(f"- **Body ({content_type}):** {label} `{{" + ", ".join(fields_of(name, schemas))
                               + "}`")
                else:
                    out.append(f"- **Body ({content_type}):** `{type_of(schema, schemas)}`")
            for code, response in operation["responses"].items():
                if not code.startswith("2"):
                    continue
                content = response.get("content") or {}
                if "application/json" in content and content["application/json"].get("schema"):
                    out.append(f"- **Response {code}:** `{type_of(content['application/json']['schema'], schemas)}`")
                elif "text/plain" in content or path.endswith("/export"):
                    out.append(f"- **Response {code}:** CSV text (`text/csv`, as a download)")
                else:
                    out.append(f"- **Response {code}:** the stored file, with its media type, as a download")
            out.append("")
    unused = set(ACCESS) - used
    if unused:
        raise SystemExit(f"Access rules for routes that no longer exist: {sorted(unused)}")
    out += ["## Schemas", "", "Every model used above, in alphabetical order.", ""]
    for name in sorted(schemas):
        if name.startswith("Body_") or name in ("HTTPValidationError", "ValidationError"):
            continue
        lines = fields_of(name, schemas)
        out.append(f"### {name}")
        out.append("")
        out.append("```")
        out += lines or ["(no fields)"]
        out.append("```")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def main() -> None:
    target = ROOT / "docs" / "API.md"
    target.parent.mkdir(exist_ok=True)
    text = build()
    target.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote docs/API.md ({len(text.splitlines())} lines)")


if __name__ == "__main__":
    main()
