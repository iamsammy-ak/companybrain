"""The audit log: an append-only record of sign-ins, queries, document access, uploads, deletions, reprocessing,
permission changes, administration and API calls. SQLite triggers reject UPDATE and DELETE on the table."""

from __future__ import annotations

import csv
import io
from typing import Any

from .access import Principal
from .store import Store, Tx
from .timeutil import now_iso


def record(store: Store | Tx, principal: Principal | None, action: str, *, target_type: str = "",
           target_id: str = "", detail: dict[str, Any] | None = None, outcome: str = "ok",
           company_id: str | None = None, via: str | None = None) -> None:
    """Append one audit entry. ``principal`` may be ``None`` for failed sign-ins and unauthenticated API calls."""
    store.insert("audit_log", {
        "company_id": company_id or (principal.company_id if principal else ""),
        "at": now_iso(),
        "actor_id": principal.user_id if principal else None,
        "actor_name": principal.name if principal else "",
        "actor_role": principal.role if principal else "",
        "via": via or (principal.via if principal else "session"),
        "action": action,
        "target_type": target_type,
        "target_id": target_id or "",
        "outcome": outcome,
        "detail": detail or {},
    })


def query(store: Store, company_id: str, *, action: str | None = None, actor_id: str | None = None,
          outcome: str | None = None, q: str | None = None, date_from: str | None = None,
          date_to: str | None = None, limit: int = 100, offset: int = 0) -> tuple[list[dict[str, Any]], int]:
    where = ["company_id = ?"]
    params: list[Any] = [company_id]
    if action:
        where.append("(action = ? OR action LIKE ?)")
        params += [action, action + ".%"]
    if actor_id:
        where.append("actor_id = ?")
        params.append(actor_id)
    if outcome:
        where.append("outcome = ?")
        params.append(outcome)
    if q:
        where.append("(action LIKE ? OR actor_name LIKE ? OR target_id LIKE ? OR detail LIKE ?)")
        params += [f"%{q}%"] * 4
    if date_from:
        where.append("at >= ?")
        params.append(date_from)
    if date_to:
        where.append("at <= ?")
        params.append(date_to + "T23:59:59Z" if len(date_to) == 10 else date_to)
    clause = " AND ".join(where)
    total = store.scalar(f"SELECT COUNT(*) FROM audit_log WHERE {clause}", params)
    rows = store.all(f"SELECT * FROM audit_log WHERE {clause} ORDER BY id DESC LIMIT ? OFFSET ?",
                     [*params, limit, offset])
    return rows, int(total or 0)


def export_csv(rows: list[dict[str, Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["id", "at", "actor", "role", "via", "action", "target_type", "target_id", "outcome", "detail"])
    for row in rows:
        detail = row.get("detail") or {}
        text = "; ".join(f"{k}={v}" for k, v in detail.items()) if isinstance(detail, dict) else str(detail)
        writer.writerow([row["id"], row["at"], row["actor_name"], row["actor_role"], row["via"], row["action"],
                         row["target_type"], row["target_id"], row["outcome"], text])
    return buffer.getvalue()
