"""Stored state of a data source (status, sync frequency, last sync, categories, permission mode, settings)."""

from __future__ import annotations

from typing import Any

from ..store import Store, Tx
from ..timeutil import now_iso


def get_row(store: Store | Tx, company_id: str, key: str) -> dict[str, Any] | None:
    return store.one("SELECT * FROM data_sources WHERE company_id = ? AND key = ?", (company_id, key))


def upsert_row(store: Store | Tx, company_id: str, key: str, user_id: str | None, **fields: Any) -> None:
    """Create the row for a data source if needed and set ``fields`` on it."""
    now = now_iso()
    if get_row(store, company_id, key) is None:
        store.insert("data_sources", {"company_id": company_id, "key": key, "updated_at": now,
                                      "updated_by": user_id})
    values = {**fields, "updated_at": now, "updated_by": user_id}
    assignments = ", ".join(f"{column} = ?" for column in values)
    store.run(f"UPDATE data_sources SET {assignments} WHERE company_id = ? AND key = ?",
              (*values.values(), company_id, key))
