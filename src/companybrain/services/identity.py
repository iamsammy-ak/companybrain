"""Demo sign-in and the "who am I" payload.

Demo sign-in has no passwords: it exists so that each role can be shown. In production this module would verify an
OIDC token from the company's identity provider and look the user up by e-mail; everything behind it (the signed
session, the principal read from the database, the access model) would stay the same.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .. import audit
from ..access import ROLE_LABELS, Principal
from ..errors import Unauthenticated
from . import companies

if TYPE_CHECKING:
    from ..runtime import Brain

_ORDER = ["administrator", "department_head", "manager", "employee"]
_DESCRIPTIONS = {
    "administrator": "Sees and manages everything; reads of restricted documents are audited as privileged.",
    "department_head": "Sees company-wide documents, the department's documents and its confidential ones.",
    "manager": "Sees company-wide documents and the department's documents; can manage the department's files.",
    "employee": "Sees company-wide documents and the documents shared with the department.",
}


def demo_users(brain: Brain) -> list[dict[str, Any]]:
    demo_id = brain.demo_company_id()
    rows = brain.store.all("SELECT * FROM employees WHERE company_id = ? AND can_sign_in = 1 AND active = 1",
                           (demo_id,)) if demo_id else []
    rows.sort(key=lambda r: (_ORDER.index(r["role"]) if r["role"] in _ORDER else 9, not r["is_executive"],
                             r["department"], r["name"]))
    out = []
    for row in rows:
        description = _DESCRIPTIONS.get(row["role"], "")
        if row["is_executive"]:
            description = "Executive: also sees every department's department-level documents. " + description
        out.append({"id": row["id"], "name": row["name"], "email": row["email"], "title": row["title"],
                    "department": row["department"], "role": row["role"],
                    "role_label": ROLE_LABELS.get(row["role"], row["role"]),
                    "is_executive": bool(row["is_executive"]), "description": description})
    return out


def sign_in(brain: Brain, user_id: str) -> Principal:
    """The principal for a demo user (audited). Only users flagged for demo sign-in are accepted."""
    demo_id = brain.demo_company_id() or ""
    row = brain.store.one("SELECT * FROM employees WHERE id = ? AND company_id = ? AND can_sign_in = 1 AND "
                          "active = 1", (user_id, demo_id))
    principal = brain.principal_for(demo_id, row["id"]) if row else None
    if principal is None:
        audit.record(brain.store, None, "auth.sign_in", outcome="denied", company_id=demo_id,
                     detail={"user_id": user_id[:80], "reason": "not a demo sign-in user"})
        raise Unauthenticated("This user cannot sign in.")
    audit.record(brain.store, principal, "auth.sign_in", target_type="employee", target_id=principal.user_id,
                 detail={"method": "demo sign-in (no password)"})
    return principal


def sign_out(brain: Brain, principal: Principal | None) -> None:
    if principal is not None:
        audit.record(brain.store, principal, "auth.sign_out", target_type="employee", target_id=principal.user_id)


def switch_company(brain: Brain, principal: Principal, company_id: str) -> Principal:
    companies.membership(brain, principal.account_id, company_id)
    switched = brain.session_principal(principal.account_id, company_id)
    if switched is None:
        raise Unauthenticated("You are not a member of this company.")
    audit.record(brain.store, switched, "company.switch", target_type="company", target_id=company_id)
    return switched


def me(brain: Brain, principal: Principal) -> dict[str, Any]:
    listed = companies.list_companies(brain, principal.account_id, principal.company_id)
    active = next((c for c in listed if c["active"]), None) or {
        "id": principal.company_id, "name": "", "description": "", "is_demo": False, "role": principal.role,
        "active": True, "created_at": None}
    return {
        "user": {"id": principal.user_id, "account_id": principal.account_id, "name": principal.name,
                 "email": principal.email, "title": principal.title, "department": principal.department,
                 "role": principal.role, "role_label": ROLE_LABELS.get(principal.role, principal.role),
                 "is_executive": principal.is_executive},
        "company": active, "companies": listed,
        "permissions": {"is_admin": principal.is_admin, "can_manage_sources": principal.can_manage_sources,
                        "can_upload": True, "can_import_records": principal.can_manage_sources,
                        "can_edit_memories": True},
        "engine": brain.engine_status(),
    }


def system_status(brain: Brain, principal: Principal) -> dict[str, Any]:
    """Which engines are really active, what the pipeline is doing and how much the caller can see."""
    from ..knowledge.view import Records

    records = Records(brain, principal)
    store = brain.store
    jobs = store.one("SELECT SUM(status = 'queued') AS queued, SUM(status = 'running') AS running FROM "
                     "processing_jobs WHERE company_id = ?", (principal.company_id,)) or {}
    return {
        "status": "ok", "version": brain.engine_status()["version"], "engine": brain.engine_status(),
        "pipeline": {"mode": "inline" if brain.settings.inline_pipeline else "background worker",
                     "queued": int(jobs.get("queued") or 0), "running": int(jobs.get("running") or 0),
                     "stages": 11},
        "counts": {"documents": len(records.documents),
                   "passages": sum(d.get("n_chunks") or 0 for d in records.documents.values()),
                   "graph_nodes": len(records.visible_nodes), "graph_edges": len(records.relations),
                   "meetings": len(records.meetings), "decisions": len(records.decisions),
                   "memories": sum(1 for m in records.memories if not m["archived"])},
        "reference_date": brain.reference_date().isoformat(), "today": brain.today().isoformat(),
        "demo_notice": "NovaTech Solutions and everything in it is fictional demo data.",
    }
