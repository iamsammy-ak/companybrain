"""Insights: running the detectors, keeping their findings, and showing them with access control.

Findings are stored by fingerprint (a hash of the evidence that produced them). Re-running the detectors updates
existing rows and removes open findings whose situation no longer exists. A dismissed finding stays dismissed for as
long as its evidence is unchanged; when the evidence changes, the fingerprint changes and it is raised again.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .. import audit
from ..access import Principal, visible_ids_sql
from ..errors import Invalid, NotFound
from ..services import feed
from ..store import new_id
from ..timeutil import now_iso
from .detectors import detect_all

if TYPE_CHECKING:
    from ..runtime import Brain

TYPES = {
    "conflicting_terms": "Conflicting terms between documents",
    "stale_project": "Project without a recent update",
    "superseded_cited": "Superseded document still cited",
    "cross_department_issue": "Same issue in several departments",
    "decision_no_owner": "Decision without an owner",
    "contract_expiring": "Contract approaching expiry",
    "overdue_actions": "Overdue action items",
}
STATUSES = ("open", "investigating", "dismissed")
_SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def refresh(brain: Brain, company_id: str, notify: bool = False) -> dict[str, int]:
    """Run every detector and bring the stored insights in line with the findings."""
    findings = detect_all(brain, company_id, brain.today())
    now = now_iso()
    created = updated = removed = 0
    with brain.store.tx() as tx:
        existing = {row["fingerprint"]: row for row in tx.all("SELECT * FROM insights WHERE company_id = ?",
                                                              (company_id,))}
        seen: set[str] = set()
        for finding in findings:
            seen.add(finding["fingerprint"])
            fields = {"type": finding["type"], "title": finding["title"], "explanation": finding["explanation"],
                      "severity": finding["severity"], "evidence": finding["evidence"],
                      "document_ids": finding["document_ids"], "record_refs": finding["record_refs"],
                      "question": finding["question"], "updated_at": now}
            row = existing.get(finding["fingerprint"])
            if row:
                tx.update("insights", row["id"], fields)
                updated += 1
                continue
            insight_id = new_id("ins")
            tx.insert("insights", {"id": insight_id, "company_id": company_id, "status": "open",
                                   "fingerprint": finding["fingerprint"], "created_at": now, **fields})
            created += 1
            if notify or not brain.quiet:
                feed.notify(tx, company_id, "insight_new", f"New insight: {finding['title']}",
                            body=finding["explanation"], link=f"/insights/{insight_id}",
                            document_ids=finding["document_ids"])
        for fingerprint, row in existing.items():
            if fingerprint not in seen and row["status"] != "dismissed":
                tx.run("DELETE FROM insights WHERE id = ?", (row["id"],))
                removed += 1
    return {"created": created, "updated": updated, "removed": removed, "total": len(findings)}


def _visible_ids(brain: Brain, principal: Principal) -> set[str] | None:
    if principal.is_admin:
        return None
    sql, params = visible_ids_sql(principal)
    return {row["id"] for row in brain.store.all(sql, params)}


def _allowed(row: dict[str, Any], visible: set[str] | None) -> bool:
    return visible is None or all(doc_id in visible for doc_id in row.get("document_ids") or [])


def _public(row: dict[str, Any]) -> dict[str, Any]:
    return {"id": row["id"], "type": row["type"], "type_label": TYPES.get(row["type"], row["type"]),
            "title": row["title"], "explanation": row["explanation"], "severity": row["severity"],
            "status": row["status"], "evidence": row.get("evidence") or [],
            "record_refs": row.get("record_refs") or [], "question": row["question"],
            "created_at": row["created_at"], "updated_at": row["updated_at"]}


def list_insights(brain: Brain, principal: Principal, *, status: str | None = None,
                  insight_type: str | None = None, include_dismissed: bool = False) -> dict[str, Any]:
    rows = brain.store.all("SELECT * FROM insights WHERE company_id = ?", (principal.company_id,))
    visible = _visible_ids(brain, principal)
    rows = [r for r in rows if _allowed(r, visible)]
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in STATUSES}
    by_type = {t: sum(1 for r in rows if r["type"] == t and r["status"] != "dismissed") for t in TYPES}
    if status:
        rows = [r for r in rows if r["status"] == status]
    elif not include_dismissed:
        rows = [r for r in rows if r["status"] != "dismissed"]
    if insight_type:
        rows = [r for r in rows if r["type"] == insight_type]
    rows.sort(key=lambda r: (_SEVERITY_ORDER.get(r["severity"], 3), r["type"], r["title"]))
    return {"items": [_public(r) for r in rows], "counts": counts,
            "types": [{"type": t, "label": label, "count": by_type[t]} for t, label in TYPES.items()]}


def get_insight(brain: Brain, principal: Principal, insight_id: str) -> dict[str, Any]:
    row = brain.store.one("SELECT * FROM insights WHERE id = ? AND company_id = ?",
                          (insight_id, principal.company_id))
    if row is None or not _allowed(row, _visible_ids(brain, principal)):
        raise NotFound("Insight")
    return _public(row)


def set_status(brain: Brain, principal: Principal, insight_id: str, status: str) -> dict[str, Any]:
    if status not in STATUSES:
        raise Invalid("Unknown insight status.")
    current = get_insight(brain, principal, insight_id)
    with brain.store.tx() as tx:
        tx.update("insights", insight_id, {"status": status, "status_by": principal.user_id,
                                           "updated_at": now_iso()})
        audit.record(tx, principal, f"insight.{status}", target_type="insight", target_id=insight_id,
                     detail={"title": current["title"], "from": current["status"]})
    return get_insight(brain, principal, insight_id)
