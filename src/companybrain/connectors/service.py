"""The data source hub: connection state, simulators, sync runs and removal of simulated data.

Honesty rules enforced here:

* a connector is ``connected`` only after a real check against the real system succeeded (in this version that can
  only happen for the REST connector); ``built_in`` marks the paths that need no connection (CSV import);
* a stub's ``connect`` never changes its status: it returns what is missing for a live connection;
* a simulator sets the status ``simulated``, ingests bundled sample items through the real pipeline, tags them
  ``simulated:<connector>``, and can be removed again in one call;
* the prototype syncs on demand only. The sync frequency is stored and shown, and the API says so.
"""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING, Any

from .. import audit
from ..access import Principal
from ..errors import Conflict, Invalid, NotFound, PermissionDenied
from ..seed import render
from ..seed.seeder import Calendar
from ..services import feed
from ..store import new_id
from ..timeutil import now_iso
from . import rest_pull
from .base import CATEGORIES, FREQUENCIES, PERMISSION_MODES, STATUSES
from .fixtures import FIXTURES
from .registry import SPEC_BY_KEY, SPECS, connector_for
from .state import get_row, upsert_row

if TYPE_CHECKING:
    from ..runtime import Brain

SYNC_NOTE = "This prototype syncs on demand only. The frequency is stored for a scheduled sync in production."


def _status(spec_kind: str, row: dict[str, Any] | None) -> str:
    stored = (row or {}).get("status") or "not_connected"
    if spec_kind == "built_in":
        return "built_in"
    if stored == "connected" and spec_kind != "real":
        return "not_connected"  # only a connector with a live check may ever be connected
    return stored


def _require_manager(principal: Principal, action: str, key: str) -> None:
    if not principal.can_manage_sources:
        raise PermissionDenied("Only administrators and department heads can manage data sources.",
                               action=action, target=key)


def _spec(key: str) -> Any:
    spec = SPEC_BY_KEY.get(key)
    if spec is None:
        raise NotFound("Data source")
    return spec


def card(brain: Brain, principal: Principal, key: str) -> dict[str, Any]:
    spec = _spec(key)
    company_id = principal.company_id
    row = get_row(brain.store, company_id, key)
    status = _status(spec.kind, row)
    simulated_documents = int(brain.store.scalar(
        "SELECT COUNT(*) FROM documents WHERE company_id = ? AND source = ? AND status != 'duplicate'",
        (company_id, f"simulated:{key}")) or 0)
    last_run = brain.store.one("SELECT * FROM sync_runs WHERE company_id = ? AND source_key = ? ORDER BY started_at "
                               "DESC, rowid DESC LIMIT 1", (company_id, key))
    config = dict((row or {}).get("config") or {})
    return {
        "key": key, "name": spec.name, "category": spec.category, "category_label": CATEGORIES[spec.category],
        "description": spec.description, "lettermark": spec.lettermark, "colour": spec.colour,
        "status": status, "status_label": STATUSES[status],
        "kind": spec.kind, "real_available": spec.kind in ("real", "built_in"),
        "simulator_available": key in FIXTURES, "simulated": status == "simulated",
        "auth": spec.auth, "requirements": list(spec.requirements), "production_path": spec.production_path,
        "sync_frequency": (row or {}).get("sync_frequency") or "manual", "sync_note": SYNC_NOTE,
        "last_sync_at": (row or {}).get("last_sync_at"),
        "data_categories": list((row or {}).get("categories") or spec.data_categories),
        "available_categories": list(spec.data_categories),
        "permission_mode": (row or {}).get("permission_mode") or "company",
        "permission_modes": [{"value": k, "label": v} for k, v in PERMISSION_MODES.items()],
        "settings": {"url": config.get("url"), "target": config.get("target")} if key == "rest_api" else {},
        "simulated_documents": simulated_documents,
        "last_run": _run_out(last_run) if last_run else None,
        "can_manage": principal.can_manage_sources,
    }


def list_sources(brain: Brain, principal: Principal) -> dict[str, Any]:
    cards = [card(brain, principal, spec.key) for spec in SPECS]
    counts = {status: sum(1 for c in cards if c["status"] == status) for status in STATUSES}
    return {"items": cards, "counts": counts, "sync_note": SYNC_NOTE,
            "categories": [{"key": key, "label": label} for key, label in CATEGORIES.items()],
            "frequencies": list(FREQUENCIES)}


def source_counts(brain: Brain, company_id: str) -> dict[str, int]:
    rows = {r["key"]: r for r in brain.store.all("SELECT * FROM data_sources WHERE company_id = ?", (company_id,))}
    counts = {"connected": 0, "simulated": 0, "built_in": 0, "not_connected": 0, "error": 0}
    for spec in SPECS:
        counts[_status(spec.kind, rows.get(spec.key))] += 1
    return counts


def _run_out(run: dict[str, Any]) -> dict[str, Any]:
    return {"id": run["id"], "source_key": run["source_key"], "simulated": bool(run["simulated"]),
            "status": run["status"], "items_found": run["items_found"], "items_ingested": run["items_ingested"],
            "message": run["message"], "details": run.get("details") or {}, "started_at": run["started_at"],
            "finished_at": run.get("finished_at")}


def runs(brain: Brain, principal: Principal, key: str, limit: int = 20) -> list[dict[str, Any]]:
    _spec(key)
    rows = brain.store.all("SELECT * FROM sync_runs WHERE company_id = ? AND source_key = ? ORDER BY started_at "
                           "DESC, rowid DESC LIMIT ?", (principal.company_id, key, limit))
    return [_run_out(r) for r in rows]


def connect(brain: Brain, principal: Principal, key: str, config: dict[str, Any] | None = None) -> dict[str, Any]:
    """Try a real connection. Stubs report what is missing and stay ``not_connected``."""
    spec = _spec(key)
    _require_manager(principal, "data_source.connect", key)
    config = config or {}
    if spec.kind == "built_in":
        return {"connected": False, "status": "built_in", "message": f"{spec.name} is built in and needs no "
                                                                     "connection: use the import form.",
                "missing": [], "source": card(brain, principal, key)}
    if key == "rest_api":
        url = str(config.get("url") or "")
        if not url:
            raise Invalid("Enter the URL of a JSON endpoint.")
        result = rest_pull.check(brain, principal, url)
        if result.ok:
            previous = dict((get_row(brain.store, principal.company_id, key) or {}).get("config") or {})
            upsert_row(brain.store, principal.company_id, key, principal.user_id, status="connected",
                       config={**previous, "url": url})
        audit.record(brain.store, principal, "data_source.connect", target_type="data_source", target_id=key,
                     outcome="ok" if result.ok else "error", detail={"message": result.message})
        return {"connected": result.ok, "status": "connected" if result.ok else
                _status(spec.kind, get_row(brain.store, principal.company_id, key)),
                "message": result.message, "missing": [], "source": card(brain, principal, key)}
    result = connector_for(key).check(config)
    audit.record(brain.store, principal, "data_source.connect", target_type="data_source", target_id=key,
                 outcome="not_available", detail={"missing": result.missing})
    return {"connected": False, "status": _status(spec.kind, get_row(brain.store, principal.company_id, key)),
            "message": result.message + " Use the simulator to see how its content would be processed.",
            "missing": result.missing, "source": card(brain, principal, key)}


def simulate(brain: Brain, principal: Principal, key: str) -> dict[str, Any]:
    """Switch a connector to its demo simulator (status ``simulated``). Nothing is ingested until a sync."""
    spec = _spec(key)
    _require_manager(principal, "data_source.simulate", key)
    if key not in FIXTURES:
        raise Conflict(f"{spec.name} works for real in this version and has no simulator.", code="no_simulator")
    upsert_row(brain.store, principal.company_id, key, principal.user_id, status="simulated")
    audit.record(brain.store, principal, "data_source.simulate", target_type="data_source", target_id=key,
                 detail={"name": spec.name})
    return card(brain, principal, key)


def update_settings(brain: Brain, principal: Principal, key: str, changes: dict[str, Any]) -> dict[str, Any]:
    spec = _spec(key)
    _require_manager(principal, "data_source.update", key)
    fields: dict[str, Any] = {}
    if changes.get("sync_frequency") is not None:
        if changes["sync_frequency"] not in FREQUENCIES:
            raise Invalid("Unknown sync frequency.")
        fields["sync_frequency"] = changes["sync_frequency"]
    if changes.get("permission_mode") is not None:
        if changes["permission_mode"] not in PERMISSION_MODES:
            raise Invalid("Unknown permission setting.")
        fields["permission_mode"] = changes["permission_mode"]
    if changes.get("categories") is not None:
        unknown = [c for c in changes["categories"] if c not in spec.data_categories]
        if unknown:
            raise Invalid(f"Unknown data category: {unknown[0]}.")
        fields["categories"] = list(changes["categories"])
    if fields:
        upsert_row(brain.store, principal.company_id, key, principal.user_id, **fields)
        audit.record(brain.store, principal, "data_source.update", target_type="data_source", target_id=key,
                     detail=fields)
    return card(brain, principal, key)


def _access_for(mode: str, department: str | None) -> dict[str, Any]:
    if mode == "department" and department:
        return {"visibility": "department", "departments": [department]}
    if mode == "restricted":
        return {"visibility": "restricted"}
    return {"visibility": "company"}


def sync(brain: Brain, principal: Principal, key: str) -> dict[str, Any]:
    """Run a sync now. Simulated connectors ingest their bundled items through the real pipeline; the REST
    connector repeats its configured pull; anything else has nothing to sync."""
    from ..documents.service import create_document

    spec = _spec(key)
    _require_manager(principal, "data_source.sync", key)
    company_id = principal.company_id
    row = get_row(brain.store, company_id, key)
    status = _status(spec.kind, row)
    if key == "rest_api" and status == "connected":
        config = dict((row or {}).get("config") or {})
        result = rest_pull.pull(brain, principal, config.get("url") or "", target=config.get("target") or "documents",
                                items_path=config.get("items_path"), title_field=config.get("title_field"),
                                text_field=config.get("text_field"))
        return {"run": runs(brain, principal, key, 1)[0], "documents": result["documents"],
                "source": card(brain, principal, key)}
    if status != "simulated":
        raise Conflict(f"{spec.name} is not connected. Connect it, or enable its simulator, before syncing.",
                       code="not_connected")
    started = now_iso()
    calendar = Calendar(brain.today())
    mode = (row or {}).get("permission_mode") or "company"
    documents: list[dict[str, Any]] = []
    already = 0
    for item in FIXTURES[key]:
        fmt = item["format"]
        content = item["content"]
        if fmt == "xlsx":
            content = [(name, calendar.fill(rows)) for name, rows in content]
        else:
            content = calendar.fill(content)
        title = calendar.fill(item["title"])
        data = render.render(fmt, content, title)
        digest = hashlib.sha256(data).hexdigest()
        if brain.store.one("SELECT id FROM documents WHERE company_id = ? AND source = ? AND "
                           "(sha256 = ? OR filename = ?) AND status != 'duplicate'",
                           (company_id, f"simulated:{key}", digest, item["filename"])):
            already += 1
            continue
        access = _access_for(mode, item.get("department"))
        doc = create_document(brain, company_id, data=data, filename=item["filename"], title=title,
                              uploaded_by=principal.user_id, source=f"simulated:{key}", simulated=True,
                              visibility=access["visibility"], departments=access.get("departments"))
        documents.append({"document_id": doc["id"], "job_id": doc["job_id"], "title": title})
    run_id = new_id("run")
    message = (f"Simulated sync: {len(documents)} sample item{'s' if len(documents) != 1 else ''} sent to the "
               f"pipeline" + (f", {already} already present." if already else "."))
    with brain.store.tx() as tx:
        tx.insert("sync_runs", {"id": run_id, "company_id": company_id, "source_key": key, "simulated": 1,
                                "status": "done", "items_found": len(FIXTURES[key]),
                                "items_ingested": len(documents), "message": message,
                                "details": {"documents": [d["document_id"] for d in documents],
                                            "note": "Bundled sample content, not from a live system."},
                                "triggered_by": principal.user_id, "started_at": started, "finished_at": now_iso()})
        upsert_row(tx, company_id, key, principal.user_id, last_sync_at=now_iso())
        audit.record(tx, principal, "data_source.sync", target_type="data_source", target_id=key,
                     detail={"simulated": True, "items": len(documents)})
        feed.add_activity(tx, company_id, "source.synced", f"Simulated sync of {spec.name}", summary=message,
                          actor_id=principal.user_id, record_type="data_source", record_id=key, simulated=True)
    return {"run": runs(brain, principal, key, 1)[0], "documents": documents, "source": card(brain, principal, key)}


def remove_simulated_data(brain: Brain, principal: Principal, key: str) -> dict[str, Any]:
    """Delete everything a simulator ingested for this connector (documents and what was derived from them)."""
    from ..documents.service import delete_document_rows

    spec = _spec(key)
    _require_manager(principal, "data_source.remove_data", key)
    company_id = principal.company_id
    docs = brain.store.all("SELECT * FROM documents WHERE company_id = ? AND source = ?",
                           (company_id, f"simulated:{key}"))
    if any(d["status"] in ("queued", "processing") for d in docs):
        raise Conflict("Some simulated items are still being processed. Try again in a moment.", code="processing")
    with brain.store.tx() as tx:
        for doc in docs:
            delete_document_rows(brain, tx, doc)
        tx.run("DELETE FROM activity WHERE company_id = ? AND record_type = 'data_source' AND record_id = ?",
               (company_id, key))
        audit.record(tx, principal, "data_source.remove_data", target_type="data_source", target_id=key,
                     detail={"documents_removed": len(docs), "name": spec.name})
    for doc in docs:
        brain.files.delete(company_id, doc["id"], doc["ext"])
    brain.index.bump(company_id)
    brain.refresh_insights(company_id)
    return {"removed_documents": len(docs), "source": card(brain, principal, key)}


def disconnect(brain: Brain, principal: Principal, key: str, remove_data: bool = False) -> dict[str, Any]:
    spec = _spec(key)
    _require_manager(principal, "data_source.disconnect", key)
    if spec.kind == "built_in":
        raise Conflict(f"{spec.name} is built in and cannot be disconnected.", code="built_in")
    removed = 0
    if remove_data:
        removed = remove_simulated_data(brain, principal, key)["removed_documents"]
    upsert_row(brain.store, principal.company_id, key, principal.user_id, status="not_connected")
    audit.record(brain.store, principal, "data_source.disconnect", target_type="data_source", target_id=key,
                 detail={"name": spec.name, "documents_removed": removed})
    return {"removed_documents": removed, "source": card(brain, principal, key)}
