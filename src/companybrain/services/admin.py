"""Administration: users and roles, access policies, API tokens, the audit log, demo reset and re-indexing.

Every function here requires the Administrator role (checked in this layer, not in the routers) and writes an audit
entry.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .. import audit
from ..access import ROLE_LABELS, ROLES, VISIBILITIES, Principal
from ..errors import Conflict, Invalid, NotFound, PermissionDenied
from ..graph import build as graph
from ..pipeline.classify import DOC_TYPES
from ..pipeline.stages import create_job
from ..security import hash_token, new_api_token
from ..store import new_id
from ..timeutil import now_iso

if TYPE_CHECKING:
    from ..runtime import Brain

VISIBILITY_HELP = {
    "company": "Every employee of the company.",
    "department": "Members of the listed departments (the owning department when none is listed) and executives.",
    "restricted": "Only the listed users and roles.",
    "confidential": "The department head of the owning department and explicitly listed users.",
}


def require_admin(principal: Principal, action: str) -> None:
    if not principal.is_admin:
        raise PermissionDenied("Only an administrator can do this.", action=action)


# ---------------------------------------------------------------------------------------------- users and roles
def _user_out(row: dict[str, Any]) -> dict[str, Any]:
    return {"id": row["id"], "name": row["name"], "email": row["email"], "title": row["title"],
            "department": row["department"], "role": row["role"], "role_label": ROLE_LABELS.get(row["role"], ""),
            "is_executive": bool(row["is_executive"]), "can_sign_in": bool(row["can_sign_in"]),
            "active": bool(row["active"]), "source": row["source"]}


def list_users(brain: Brain, principal: Principal) -> dict[str, Any]:
    require_admin(principal, "admin.users")
    rows = brain.store.all("SELECT * FROM employees WHERE company_id = ? ORDER BY department, name",
                           (principal.company_id,))
    return {"items": [_user_out(r) for r in rows],
            "roles": [{"value": r, "label": ROLE_LABELS[r]} for r in ROLES],
            "departments": [d["name"] for d in brain.store.all(
                "SELECT name FROM departments WHERE company_id = ? ORDER BY name", (principal.company_id,))]}


def update_user(brain: Brain, principal: Principal, user_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    require_admin(principal, "admin.user_update")
    row = brain.store.one("SELECT * FROM employees WHERE id = ? AND company_id = ?", (user_id, principal.company_id))
    if row is None:
        raise NotFound("User")
    fields: dict[str, Any] = {}
    if changes.get("role") is not None:
        if changes["role"] not in ROLES:
            raise Invalid("Unknown role.")
        fields["role"] = changes["role"]
    if changes.get("department") is not None:
        names = {d["name"] for d in brain.store.all("SELECT name FROM departments WHERE company_id = ?",
                                                    (principal.company_id,))}
        if changes["department"] and changes["department"] not in names:
            raise Invalid("Unknown department.")
        fields["department"] = changes["department"]
    for flag in ("is_executive", "can_sign_in", "active"):
        if changes.get(flag) is not None:
            fields[flag] = 1 if changes[flag] else 0
    if user_id == principal.user_id and (fields.get("role", "administrator") != "administrator"
                                         or fields.get("active", 1) == 0):
        admins = brain.store.scalar("SELECT COUNT(*) FROM employees WHERE company_id = ? AND role = "
                                    "'administrator' AND active = 1", (principal.company_id,))
        if int(admins or 0) <= 1:
            raise Conflict("You are the only administrator; assign another one before changing your own role.",
                           code="last_administrator")
    fields = {k: v for k, v in fields.items() if row.get(k) != v}
    if fields:
        with brain.store.tx() as tx:
            tx.update("employees", user_id, fields)
            if "department" in fields:
                graph.sync_directory(tx, principal.company_id, origin="user")
            audit.record(tx, principal, "permission.user_changed", target_type="employee", target_id=user_id,
                         detail={"name": row["name"], "before": {k: row.get(k) for k in fields}, "after": fields})
        brain.directory_changed(principal.company_id)
        brain.index.bump(principal.company_id)
    return _user_out(brain.store.one("SELECT * FROM employees WHERE id = ?", (user_id,)) or row)


# ---------------------------------------------------------------------------------------------- access policies
def access_policies(brain: Brain, principal: Principal) -> dict[str, Any]:
    require_admin(principal, "admin.access_policies")
    policies = brain.store.get_setting(principal.company_id, "access_policies", {}) or {}
    counts = {r["visibility"]: r["n"] for r in brain.store.all(
        "SELECT visibility, COUNT(*) AS n FROM documents WHERE company_id = ? AND status = 'ready' GROUP BY "
        "visibility", (principal.company_id,))}
    return {
        "levels": [{"visibility": v, "description": VISIBILITY_HELP[v], "documents": counts.get(v, 0)}
                   for v in VISIBILITIES],
        "rules": ["The owner and the uploader of a document can always open it.",
                  "Administrators can open everything; reads they could not otherwise make are audited as "
                  "privileged reads.",
                  "Meetings, decisions, action items, contracts, memories, graph edges and insights inherit the "
                  "access of the documents they come from.",
                  "A new version inherits the access of the version it replaces unless the uploader sets it."],
        "default_policies": [{"doc_type": t, "doc_type_label": DOC_TYPES[t],
                              "visibility": (policies.get(t) or {}).get("visibility", "company"),
                              "departments": (policies.get(t) or {}).get("departments", []),
                              "is_default": t not in policies} for t in DOC_TYPES],
        "note": "A default policy applies to new uploads of that document type when the uploader does not choose "
                "the access.",
    }


def set_access_policy(brain: Brain, principal: Principal, doc_type: str, visibility: str,
                      departments: list[str]) -> dict[str, Any]:
    require_admin(principal, "admin.access_policy_update")
    if doc_type not in DOC_TYPES:
        raise Invalid("Unknown document type.")
    if visibility not in VISIBILITIES:
        raise Invalid("Unknown visibility.")
    names = {d["name"] for d in brain.store.all("SELECT name FROM departments WHERE company_id = ?",
                                                (principal.company_id,))}
    if any(d not in names for d in departments):
        raise Invalid("Unknown department.")
    policies = dict(brain.store.get_setting(principal.company_id, "access_policies", {}) or {})
    before = policies.get(doc_type)
    if visibility == "company" and not departments:
        policies.pop(doc_type, None)
    else:
        policies[doc_type] = {"visibility": visibility, "departments": departments}
    brain.store.set_setting(principal.company_id, "access_policies", policies)
    audit.record(brain.store, principal, "permission.policy_changed", target_type="doc_type", target_id=doc_type,
                 detail={"before": before, "after": policies.get(doc_type)})
    return access_policies(brain, principal)


# ---------------------------------------------------------------------------------------------- API tokens
def _token_out(row: dict[str, Any]) -> dict[str, Any]:
    return {"id": row["id"], "name": row["name"], "prefix": row["prefix"], "created_at": row["created_at"],
            "last_used_at": row.get("last_used_at"), "revoked_at": row.get("revoked_at"),
            "active": row.get("revoked_at") is None}


def list_tokens(brain: Brain, principal: Principal) -> list[dict[str, Any]]:
    require_admin(principal, "admin.tokens")
    rows = brain.store.all("SELECT * FROM api_tokens WHERE company_id = ? ORDER BY created_at DESC",
                           (principal.company_id,))
    return [_token_out(r) for r in rows]


def create_token(brain: Brain, principal: Principal, name: str) -> dict[str, Any]:
    """Create an API token. The token itself is returned once and only its SHA-256 hash is stored."""
    require_admin(principal, "admin.token_create")
    name = (name or "").strip()
    if not name:
        raise Invalid("Give the token a name, such as the system that will use it.")
    token = new_api_token()
    row = {"id": new_id("tok"), "company_id": principal.company_id, "name": name[:80],
           "token_hash": hash_token(token), "prefix": token[:10], "created_by": principal.user_id,
           "created_at": now_iso()}
    with brain.store.tx() as tx:
        tx.insert("api_tokens", row)
        audit.record(tx, principal, "api_token.create", target_type="api_token", target_id=row["id"],
                     detail={"name": row["name"], "prefix": row["prefix"]})
    return {**_token_out(row), "token": token,
            "note": "Copy the token now. It is stored only as a hash and cannot be shown again."}


def revoke_token(brain: Brain, principal: Principal, token_id: str) -> dict[str, Any]:
    require_admin(principal, "admin.token_revoke")
    row = brain.store.one("SELECT * FROM api_tokens WHERE id = ? AND company_id = ?",
                          (token_id, principal.company_id))
    if row is None:
        raise NotFound("API token")
    if row.get("revoked_at") is None:
        with brain.store.tx() as tx:
            tx.update("api_tokens", token_id, {"revoked_at": now_iso()})
            audit.record(tx, principal, "api_token.revoke", target_type="api_token", target_id=token_id,
                         detail={"name": row["name"]})
    return _token_out(brain.store.one("SELECT * FROM api_tokens WHERE id = ?", (token_id,)) or row)


def token_company(brain: Brain, token: str) -> dict[str, Any] | None:
    """The active token row for a bearer token (and its last-used time refreshed), or ``None``."""
    if not token:
        return None
    row = brain.store.one("SELECT * FROM api_tokens WHERE token_hash = ? AND revoked_at IS NULL",
                          (hash_token(token),))
    if row is not None:
        brain.store.update("api_tokens", row["id"], {"last_used_at": now_iso()})
    return row


# ---------------------------------------------------------------------------------------------- audit
def audit_log(brain: Brain, principal: Principal, **filters: Any) -> dict[str, Any]:
    require_admin(principal, "admin.audit")
    limit = max(1, min(int(filters.pop("limit", 100) or 100), 500))
    page = max(1, int(filters.pop("page", 1) or 1))
    rows, total = audit.query(brain.store, principal.company_id, limit=limit, offset=(page - 1) * limit, **filters)
    actions = [r["action"] for r in brain.store.all(
        "SELECT DISTINCT action FROM audit_log WHERE company_id = ? ORDER BY action", (principal.company_id,))]
    return {"items": rows, "total": total, "page": page, "page_size": limit, "actions": actions}


def audit_export(brain: Brain, principal: Principal, **filters: Any) -> str:
    require_admin(principal, "admin.audit_export")
    rows, _total = audit.query(brain.store, principal.company_id, limit=20000, offset=0, **filters)
    audit.record(brain.store, principal, "audit.export", target_type="audit_log", detail={"rows": len(rows)})
    return audit.export_csv(rows)


# ---------------------------------------------------------------------------------------------- AI model
MODEL_NOTE = ("Keys are stored in the data folder, outside the application, and are never returned by the API. "
              "With no model connected, answers are extractive and say so.")


def model_settings(brain: Brain) -> dict[str, Any]:
    """Provider status for the settings page. Never contains a key, only a masked tail."""
    info = brain.llm.info()
    info["note"] = MODEL_NOTE
    if brain.model_override is not None:
        info.update(brain.model_info())
    return info


def set_model(brain: Brain, principal: Principal, provider: str, model: str, api_key: str | None,
              base_url: str | None) -> dict[str, Any]:
    require_admin(principal, "admin.model_update")
    brain.llm.save(provider, model, api_key=api_key, base_url=base_url)
    audit.record(brain.store, principal, "settings.model_changed", target_type="model", target_id=provider,
                 detail={"provider": provider, "model": model, "key_changed": bool(api_key)})
    return model_settings(brain)


def disconnect_model(brain: Brain, principal: Principal, forget_keys: bool = False) -> dict[str, Any]:
    require_admin(principal, "admin.model_disconnect")
    brain.llm.disconnect(forget_keys=forget_keys)
    audit.record(brain.store, principal, "settings.model_disconnected", target_type="model",
                 detail={"forget_keys": forget_keys})
    return model_settings(brain)


def test_model(brain: Brain, principal: Principal) -> dict[str, Any]:
    """Send a one-line prompt to the connected model (only when an administrator asks for it)."""
    require_admin(principal, "admin.model_test")
    result = brain.llm.test()
    audit.record(brain.store, principal, "settings.model_tested", target_type="model",
                 outcome="ok" if result["ok"] else "error", detail={"message": result["message"][:200]})
    return result


# ---------------------------------------------------------------------------------------------- maintenance
def reindex_all(brain: Brain, principal: Principal) -> dict[str, Any]:
    """Re-chunk, re-embed (when enabled), re-index and rebuild the graph of every ready document."""
    require_admin(principal, "admin.reindex")
    docs = brain.store.all("SELECT * FROM documents WHERE company_id = ? AND status = 'ready'",
                           (principal.company_id,))
    jobs = []
    with brain.store.tx() as tx:
        for doc in docs:
            jobs.append(create_job(tx, doc, kind="reindex", from_stage=7, requested_by=principal.user_id))
        audit.record(tx, principal, "admin.reindex", target_type="company", target_id=principal.company_id,
                     detail={"documents": len(docs)})
    brain.index.bump(principal.company_id)
    for job in jobs:
        brain.worker.submit(job["id"])
    return {"documents": len(docs), "jobs": len(jobs), "engine": brain.engine_status()["retrieval"],
            "message": f"{len(jobs)} documents queued for re-indexing."}


def reset_demo(brain: Brain, principal: Principal) -> dict[str, Any]:
    from ..seed.seeder import reset_demo as run_reset

    require_admin(principal, "admin.reset_demo")
    demo_id = brain.demo_company_id()
    if principal.company_id != demo_id:
        raise Conflict("Demo data can only be reset from the demo company.", code="not_demo_company")
    report = run_reset(brain)
    audit.record(brain.store, principal, "admin.reset_demo", target_type="company", target_id=principal.company_id,
                 detail=report)
    return {"reset": True, "reference_date": report["reference_date"], "documents": report["documents"],
            "message": "The demo company was rebuilt as of today. The audit log was kept."}
