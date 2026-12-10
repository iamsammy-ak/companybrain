"""The activity feed and notifications.

Both inherit document access: an entry that refers to a document (or, for insights, to several) is only returned to
callers who can see every one of them, so a feed line never reveals the title of something restricted.
"""

from __future__ import annotations

from typing import Any

from ..access import Principal, visible_ids_sql
from ..store import Store, Tx, new_id
from ..timeutil import now_iso


def add_activity(store: Store | Tx, company_id: str, kind: str, title: str, *, summary: str = "",
                 actor_id: str | None = None, record_type: str | None = None, record_id: str | None = None,
                 document_id: str | None = None, department: str = "", audience: str = "all",
                 simulated: bool = False, created_at: str | None = None) -> None:
    store.insert("activity", {
        "company_id": company_id, "kind": kind, "title": title, "summary": summary, "actor_id": actor_id,
        "record_type": record_type, "record_id": record_id, "document_id": document_id, "department": department,
        "audience": audience, "simulated": 1 if simulated else 0, "created_at": created_at or now_iso()})


def notify(store: Store | Tx, company_id: str, kind: str, title: str, *, body: str = "", link: str = "",
           user_id: str | None = None, document_id: str | None = None, document_ids: list[str] | None = None,
           created_at: str | None = None) -> None:
    store.insert("notifications", {
        "id": new_id("ntf"), "company_id": company_id, "user_id": user_id, "kind": kind, "title": title,
        "body": body, "link": link, "document_id": document_id, "document_ids": document_ids or [],
        "created_at": created_at or now_iso()})


def _visible_ids(store: Store, principal: Principal) -> set[str] | None:
    """Ids of the documents the caller can see, or ``None`` for administrators (everything)."""
    if principal.is_admin:
        return None
    sql, params = visible_ids_sql(principal)
    return {r["id"] for r in store.all(sql, params)}


def list_activity(store: Store, principal: Principal, *, limit: int = 30, since: str | None = None,
                  kinds: list[str] | None = None) -> list[dict[str, Any]]:
    where = ["a.company_id = ?"]
    params: list[Any] = [principal.company_id]
    if since:
        where.append("a.created_at >= ?")
        params.append(since)
    if kinds:
        where.append(f"a.kind IN ({', '.join('?' for _ in kinds)})")
        params += kinds
    rows = store.all(
        "SELECT a.*, e.name AS actor_name FROM activity a LEFT JOIN employees e ON e.id = a.actor_id "
        f"WHERE {' AND '.join(where)} ORDER BY a.created_at DESC, a.id DESC LIMIT ?", [*params, limit * 4 + 20])
    visible = _visible_ids(store, principal)
    out = []
    for row in rows:
        if row["audience"] == "admins" and not principal.is_admin and row["actor_id"] != principal.user_id:
            continue
        if visible is not None and row["document_id"] and row["document_id"] not in visible:
            continue
        row["simulated"] = bool(row["simulated"])
        out.append(row)
        if len(out) >= limit:
            break
    return out


def list_notifications(store: Store, principal: Principal, *, limit: int = 30,
                       unread_only: bool = False) -> dict[str, Any]:
    rows = store.all(
        "SELECT n.*, r.read_at FROM notifications n LEFT JOIN notification_reads r "
        "ON r.notification_id = n.id AND r.user_id = ? WHERE n.company_id = ? AND (n.user_id IS NULL OR "
        "n.user_id = ?) ORDER BY n.created_at DESC LIMIT 300", (principal.user_id, principal.company_id,
                                                               principal.user_id))
    visible = _visible_ids(store, principal)
    items = []
    for row in rows:
        refs = [row["document_id"]] if row["document_id"] else []
        refs += row.get("document_ids") or []
        if visible is not None and any(ref not in visible for ref in refs):
            continue
        row["read"] = row.pop("read_at") is not None
        items.append(row)
    unread = sum(1 for item in items if not item["read"])
    if unread_only:
        items = [item for item in items if not item["read"]]
    return {"items": items[:limit], "unread": unread}


def mark_read(store: Store, principal: Principal, notification_id: str | None = None) -> int:
    """Mark one notification (or all visible ones) as read for the caller. Returns how many changed."""
    listing = list_notifications(store, principal, limit=300, unread_only=True)
    targets = [n["id"] for n in listing["items"] if notification_id is None or n["id"] == notification_id]
    now = now_iso()
    with store.tx() as tx:
        for target in targets:
            tx.insert("notification_reads", {"company_id": principal.company_id, "notification_id": target,
                                             "user_id": principal.user_id, "read_at": now}, replace=True)
    return len(targets)
