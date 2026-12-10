"""The company selector: listing the companies an account belongs to, creating a workspace and switching.

Every business table carries ``company_id`` and every query is scoped by the session's active company. A new
company starts empty; the person who creates it becomes its Administrator.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from .. import audit
from ..access import Principal
from ..errors import Invalid, NotFound
from ..graph import build as graph
from ..store import new_id
from ..timeutil import now_iso

if TYPE_CHECKING:
    from ..runtime import Brain

DEFAULT_DEPARTMENTS = ["Operations", "Finance", "HR", "Procurement", "Engineering", "Sales"]


def list_companies(brain: Brain, account_id: str, active_company_id: str) -> list[dict[str, Any]]:
    rows = brain.store.all(
        "SELECT c.id, c.name, c.description, c.is_demo, c.created_at, e.role FROM companies c JOIN employees e "
        "ON e.company_id = c.id WHERE e.account_id = ? AND e.active = 1 ORDER BY c.is_demo DESC, c.created_at",
        (account_id,))
    return [{"id": r["id"], "name": r["name"], "description": r["description"], "is_demo": bool(r["is_demo"]),
             "role": r["role"], "active": r["id"] == active_company_id, "created_at": r["created_at"]} for r in rows]


def create_company(brain: Brain, principal: Principal, name: str) -> dict[str, Any]:
    """Create an empty company. The caller becomes its Administrator (same account, new membership row)."""
    name = " ".join((name or "").split())
    if len(name) < 2:
        raise Invalid("Give the company a name.")
    if brain.store.one("SELECT id FROM companies WHERE lower(name) = ?", (name.lower(),)):
        raise Invalid("A company with this name already exists.")
    slug = "_".join(re.sub(r"[^a-z0-9]+", " ", name.lower()).split())[:30] or "company"
    company_id = f"{slug}_{new_id('c').split('_')[1][:6]}"
    now = now_iso()
    me = brain.store.one("SELECT * FROM employees WHERE id = ?", (principal.user_id,)) or {}
    with brain.store.tx() as tx:
        tx.insert("companies", {"id": company_id, "name": name[:120], "description": "", "is_demo": 0,
                                "created_by": principal.account_id, "created_at": now})
        for department in DEFAULT_DEPARTMENTS:
            tx.insert("departments", {"id": f"{new_id('dep')}", "company_id": company_id, "name": department,
                                      "head_id": None, "headcount": 0, "description": ""})
        tx.insert("employees", {
            "id": new_id("emp"), "company_id": company_id, "account_id": principal.account_id,
            "name": principal.name, "email": principal.email, "title": me.get("title", ""), "department": "",
            "manager_id": None, "role": "administrator", "is_executive": 0, "can_sign_in": 0, "active": 1,
            "expertise": [], "responsibilities": "", "location": "", "source": "user", "created_at": now})
        graph.sync_directory(tx, company_id, origin="user")
        audit.record(tx, principal, "company.create", target_type="company", target_id=company_id,
                     detail={"name": name}, company_id=company_id)
    return {"id": company_id, "name": name, "description": "", "is_demo": False, "role": "administrator",
            "active": False, "created_at": now}


def membership(brain: Brain, account_id: str, company_id: str) -> dict[str, Any]:
    """The account's employee row in ``company_id`` (NotFound when the account is not a member)."""
    row = brain.store.one("SELECT * FROM employees WHERE company_id = ? AND account_id = ? AND active = 1",
                          (company_id, account_id))
    if row is None:
        raise NotFound("Company")
    return row
