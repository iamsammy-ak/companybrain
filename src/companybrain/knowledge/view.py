"""A permission-filtered view of the knowledge records for one caller.

Structured records inherit the access of their source: a meeting is visible when its transcript is, a decision or an
action item when its source document is, a contract when its contract document is, and a memory when *all* of its
source documents are. Directory records (people, departments, projects, suppliers, customers, processes) are
company-wide. Everything the answer composer, search, the explorer, people and projects read comes through here, so
the rule lives in one place.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..access import Principal, visible_clause

if TYPE_CHECKING:
    from ..runtime import Brain


class Records:
    def __init__(self, brain: Brain, principal: Principal) -> None:
        self.brain = brain
        self.principal = principal
        self.company_id = principal.company_id
        self._cache: dict[str, Any] = {}

    def _once(self, key: str, loader: Any) -> Any:
        if key not in self._cache:
            self._cache[key] = loader()
        return self._cache[key]

    def _all(self, table: str, order: str = "") -> list[dict[str, Any]]:
        return self.brain.store.all(f"SELECT * FROM {table} WHERE company_id = ? {order}", (self.company_id,))

    # ------------------------------------------------------------------ documents
    @property
    def documents(self) -> dict[str, dict[str, Any]]:
        """Ready documents the caller may see, by id (metadata only)."""
        def load() -> dict[str, dict[str, Any]]:
            clause, params = visible_clause(self.principal, "d")
            rows = self.brain.store.all(
                "SELECT d.id, d.title, d.filename, d.ext, d.doc_type, d.department, d.owner_id, d.visibility, "
                "d.version, d.version_group, d.supersedes_id, d.superseded_by, d.source, d.simulated, d.project_id, "
                "d.doc_date, d.effective_date, d.expiry_date, d.created_at, d.updated_at, d.summary, d.keywords, "
                "d.people, d.organisations, d.n_chunks, d.status FROM documents d WHERE d.company_id = ? AND "
                f"d.status = 'ready' AND {clause}", (self.company_id, *params))
            return {r["id"]: r for r in rows}
        return self._once("documents", load)

    def can_see(self, document_id: str | None) -> bool:
        return document_id is None or document_id in self.documents

    def text(self, document_id: str) -> str:
        """Full text of a visible document (empty when the caller cannot see it)."""
        if document_id not in self.documents:
            return ""
        return self._once(f"text:{document_id}", lambda: self.brain.store.scalar(
            "SELECT text FROM document_text WHERE document_id = ?", (document_id,)) or "")

    # ------------------------------------------------------------------ directory
    @property
    def employees(self) -> dict[str, dict[str, Any]]:
        return self._once("employees", lambda: {r["id"]: r for r in self._all("employees", "ORDER BY name")})

    @property
    def departments(self) -> list[dict[str, Any]]:
        return self._once("departments", lambda: self._all("departments", "ORDER BY name"))

    @property
    def projects(self) -> dict[str, dict[str, Any]]:
        return self._once("projects", lambda: {r["id"]: r for r in self._all("projects", "ORDER BY name")})

    @property
    def suppliers(self) -> dict[str, dict[str, Any]]:
        return self._once("suppliers", lambda: {r["id"]: r for r in self._all("suppliers", "ORDER BY name")})

    @property
    def customers(self) -> dict[str, dict[str, Any]]:
        return self._once("customers", lambda: {r["id"]: r for r in self._all("customers", "ORDER BY name")})

    @property
    def processes(self) -> dict[str, dict[str, Any]]:
        return self._once("processes", lambda: {r["id"]: r for r in self._all("processes", "ORDER BY name")})

    def name(self, employee_id: str | None) -> str:
        person = self.employees.get(employee_id or "")
        return person["name"] if person else ""

    def person(self, employee_id: str | None) -> dict[str, Any] | None:
        person = self.employees.get(employee_id or "")
        if not person:
            return None
        return {"id": person["id"], "name": person["name"], "title": person["title"],
                "department": person["department"]}

    # ------------------------------------------------------------------ records that inherit access
    @property
    def meetings(self) -> list[dict[str, Any]]:
        return self._once("meetings", lambda: [m for m in self._all("meetings", "ORDER BY date DESC")
                                               if self.can_see(m.get("document_id"))])

    @property
    def decisions(self) -> list[dict[str, Any]]:
        return self._once("decisions", lambda: [d for d in self._all("decisions", "ORDER BY date DESC")
                                                if self.can_see(d.get("document_id"))])

    @property
    def action_items(self) -> list[dict[str, Any]]:
        return self._once("action_items", lambda: [a for a in self._all("action_items", "ORDER BY deadline")
                                                   if self.can_see(a.get("document_id"))])

    @property
    def contracts(self) -> list[dict[str, Any]]:
        return self._once("contracts", lambda: [c for c in self._all("contracts", "ORDER BY end_date")
                                                if self.can_see(c.get("document_id"))])

    def memory_visible(self, memory: dict[str, Any]) -> bool:
        if not all(doc_id in self.documents for doc_id in memory.get("document_ids") or []):
            return False
        if memory.get("visibility") == "department" and not self.principal.is_admin:
            return self.principal.is_executive or self.principal.department == memory.get("department") \
                or memory.get("created_by") == self.principal.user_id
        return True

    @property
    def memories(self) -> list[dict[str, Any]]:
        """Visible memory records, archived ones included (callers filter)."""
        return self._once("memories", lambda: [m for m in self._all("memories", "ORDER BY date DESC")
                                               if self.memory_visible(m)])

    # ------------------------------------------------------------------ graph
    @property
    def relations(self) -> list[dict[str, Any]]:
        """Edge rows the caller may see: evidence document visible (or none) and both ends visible."""
        def load() -> list[dict[str, Any]]:
            nodes = self.visible_nodes
            rows = self.brain.store.all("SELECT * FROM relations WHERE company_id = ?", (self.company_id,))
            return [r for r in rows if self.can_see(r["evidence_document_id"]) and r["source_id"] in nodes
                    and r["target_id"] in nodes]
        return self._once("relations", load)

    @property
    def visible_nodes(self) -> dict[str, dict[str, Any]]:
        """Graph nodes whose underlying record the caller may see, by entity id."""
        def load() -> dict[str, dict[str, Any]]:
            meetings = {m["id"] for m in self.meetings}
            decisions = {d["id"] for d in self.decisions}
            contracts = {c["id"] for c in self.contracts}
            out = {}
            for entity in self.brain.store.all("SELECT * FROM entities WHERE company_id = ?", (self.company_id,)):
                kind, ref = entity["type"], entity["ref_id"]
                if kind == "document" and ref not in self.documents:
                    continue
                if kind == "meeting" and ref not in meetings:
                    continue
                if kind == "decision" and ref not in decisions:
                    continue
                if kind == "contract" and ref not in contracts:
                    continue
                out[entity["id"]] = entity
            return out
        return self._once("nodes", load)
