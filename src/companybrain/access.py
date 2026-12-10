"""The access model: who may see which document.

One rule, in two equivalent forms that are tested against each other:

* :func:`can_view` decides for one principal and one document (with its access-control entries);
* :func:`visible_clause` is the same rule as a SQL fragment, so lists, search, retrieval, the graph, insights and
  exports filter in the database and never load a document the caller may not see.

Visibility levels of a document:

``company``
    every employee of the company;
``department``
    members of the listed departments (the owning department when none is listed) and executives;
``restricted``
    only the listed users and the listed roles;
``confidential``
    the department head of the owning department and explicitly listed users.

The owner and the uploader of a document can always see it, and administrators see everything (their reads of
documents they could not otherwise open are audited). Knowledge records (meetings, decisions, action items,
contracts, memories, graph edges, insights) inherit the access of the documents they come from.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any

ROLES = ("administrator", "department_head", "manager", "employee")
ROLE_LABELS = {"administrator": "Administrator", "department_head": "Department Head", "manager": "Manager",
               "employee": "Employee", "external": "External caller"}
VISIBILITIES = ("company", "department", "restricted", "confidential")


@dataclass(frozen=True)
class Principal:
    """The caller, as derived from the session (or from an API token and its ``on_behalf_of`` user)."""

    user_id: str
    account_id: str
    company_id: str
    name: str
    email: str
    role: str
    department: str
    title: str = ""
    is_executive: bool = False
    via: str = "session"

    @property
    def is_admin(self) -> bool:
        return self.role == "administrator"

    @property
    def is_department_head(self) -> bool:
        return self.role == "department_head"

    @property
    def can_manage_sources(self) -> bool:
        return self.role in ("administrator", "department_head")

    def without_admin(self) -> Principal:
        """The same person with the administrator override removed (to tell privileged reads apart)."""
        return replace(self, role="manager") if self.is_admin else self


def external_principal(company_id: str, email: str) -> Principal:
    """A caller that is not in the directory: sees company-wide documents only."""
    return Principal(user_id=f"external:{email.lower()}", account_id="", company_id=company_id,
                     name=email or "External caller", email=email, role="external", department="",
                     via="api_token")


def system_principal(company_id: str) -> Principal:
    """Internal jobs (seeding, detectors) run with full visibility."""
    return Principal(user_id="system", account_id="system", company_id=company_id, name="System", email="",
                     role="administrator", department="", via="system")


def can_view(principal: Principal, document: dict[str, Any], acl: Iterable[dict[str, Any]] = ()) -> bool:
    """Whether ``principal`` may see ``document``. ``acl`` holds its ``{"kind", "value"}`` entries."""
    if document.get("company_id") != principal.company_id:
        return False
    if principal.is_admin:
        return True
    visibility = document.get("visibility") or "company"
    if visibility == "company":
        return True
    uid = principal.user_id
    if uid and uid in (document.get("owner_id"), document.get("uploaded_by")):
        return True
    entries = [(e["kind"], e["value"]) for e in acl]
    if ("user", uid) in entries:
        return True
    if visibility == "department":
        if principal.is_executive:
            return True
        return bool(principal.department) and ("department", principal.department) in entries
    if visibility == "restricted":
        return ("role", principal.role) in entries
    if visibility == "confidential":
        return principal.is_department_head and bool(principal.department) \
            and principal.department == document.get("department")
    return False


def visible_clause(principal: Principal, alias: str = "d") -> tuple[str, list[Any]]:
    """The access rule as SQL over the ``documents`` table aliased ``alias`` (positional parameters).

    The company scope is not part of the fragment: callers always add ``alias.company_id = ?`` themselves.
    """
    if principal.is_admin:
        return "1 = 1", []
    a = alias
    acl = f"SELECT 1 FROM document_acl x WHERE x.document_id = {a}.id"
    sql = f"""(
        {a}.visibility = 'company'
        OR {a}.owner_id = ? OR {a}.uploaded_by = ?
        OR EXISTS ({acl} AND x.kind = 'user' AND x.value = ?)
        OR ({a}.visibility = 'department' AND (? = 1 OR EXISTS ({acl} AND x.kind = 'department' AND x.value = ?)))
        OR ({a}.visibility = 'restricted' AND EXISTS ({acl} AND x.kind = 'role' AND x.value = ?))
        OR ({a}.visibility = 'confidential' AND ? = 'department_head' AND ? != '' AND {a}.department = ?)
    )"""
    uid = principal.user_id or "-"
    department = principal.department or ""
    return sql, [uid, uid, uid, 1 if principal.is_executive else 0, department or "-", principal.role,
                 principal.role, department, department]


def visible_ids_sql(principal: Principal) -> tuple[str, list[Any]]:
    """A sub-select of the ids of the documents ``principal`` may see (any status)."""
    clause, params = visible_clause(principal, "vd")
    return f"SELECT vd.id FROM documents vd WHERE vd.company_id = ? AND {clause}", [principal.company_id, *params]


def record_clause(principal: Principal, column: str) -> tuple[str, list[Any]]:
    """SQL for records that inherit access from one source document: no source, or a visible one."""
    if principal.is_admin:
        return "1 = 1", []
    sub, params = visible_ids_sql(principal)
    return f"({column} IS NULL OR {column} IN ({sub}))", params


def can_manage_document(principal: Principal, document: dict[str, Any]) -> bool:
    """Who may reprocess, delete or change the access of a document."""
    if principal.is_admin:
        return True
    if principal.user_id in (document.get("owner_id"), document.get("uploaded_by")):
        return True
    same_department = bool(principal.department) and principal.department == document.get("department")
    if principal.is_department_head and same_department:
        return True
    return principal.role == "manager" and same_department and document.get("visibility") != "confidential"
