"""CSV import of structured records (suppliers, customers, projects, people) with column mapping.

This is a real import path: the file is parsed, the caller maps its columns to the fields of the target record,
and rows create or update records (matched by name, people by e-mail). Imported records are marked
``source = "import"``, become graph nodes and can be found by search like any other record.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from .. import audit
from ..access import ROLES, Principal
from ..errors import Invalid, PermissionDenied
from ..graph import build as graph
from ..ingest.parsers import read_csv_rows
from ..services import feed
from ..store import Tx, new_id
from ..timeutil import now_iso, parse_day
from .state import upsert_row

if TYPE_CHECKING:
    from ..runtime import Brain

MAX_ROWS = 2000
# target -> (table, id prefix, fields: name -> (label, required, header synonyms))
TARGETS: dict[str, dict[str, Any]] = {
    "suppliers": {"table": "suppliers", "prefix": "sup", "label": "Suppliers", "fields": {
        "name": ("Supplier name", True, ["name", "supplier", "supplier name", "company", "vendor"]),
        "country": ("Country", False, ["country", "country code"]),
        "supplies": ("What they supply", False, ["supplies", "category", "products", "goods", "services"]),
        "status": ("Status", False, ["status", "state"]),
        "notes": ("Notes", False, ["notes", "comment", "comments", "remarks"]),
    }},
    "customers": {"table": "customers", "prefix": "cus", "label": "Customers", "fields": {
        "name": ("Customer name", True, ["name", "customer", "customer name", "account", "company"]),
        "city": ("City", False, ["city", "town"]),
        "country": ("Country", False, ["country", "country code"]),
        "segment": ("Segment", False, ["segment", "industry", "sector"]),
        "revenue_share": ("Revenue share (0-1 or %)", False, ["revenue share", "share of revenue", "revenue %"]),
        "notes": ("Notes", False, ["notes", "comment", "comments"]),
    }},
    "projects": {"table": "projects", "prefix": "prj", "label": "Projects", "fields": {
        "name": ("Project name", True, ["name", "project", "project name", "title"]),
        "department": ("Department", False, ["department", "dept", "team"]),
        "lead": ("Project lead (name or e-mail)", False, ["lead", "project lead", "project manager", "owner"]),
        "sponsor": ("Sponsor (name or e-mail)", False, ["sponsor", "executive sponsor"]),
        "status": ("Status", False, ["status", "state"]),
        "summary": ("Summary", False, ["summary", "description", "goal"]),
        "budget_eur": ("Budget (EUR)", False, ["budget", "budget eur", "budget (eur)"]),
        "start_date": ("Start date", False, ["start", "start date"]),
        "target_date": ("Target date", False, ["target date", "end date", "due date", "deadline"]),
    }},
    "people": {"table": "employees", "prefix": "emp", "label": "People", "fields": {
        "name": ("Full name", True, ["name", "full name", "employee", "employee name"]),
        "email": ("E-mail", True, ["email", "e-mail", "mail", "email address"]),
        "title": ("Job title", False, ["title", "job title", "position", "role title"]),
        "department": ("Department", False, ["department", "dept", "team"]),
        "manager": ("Manager (name or e-mail)", False, ["manager", "reports to", "line manager"]),
        "role": ("Access role", False, ["role", "access role", "permission role"]),
    }},
}
PROJECT_STATUSES = {"in progress": "in_progress", "in_progress": "in_progress", "active": "in_progress",
                    "completed": "completed", "done": "completed", "planned": "planned", "on hold": "on_hold"}


def _norm(header: str) -> str:
    return " ".join(re.sub(r"[_\-]+", " ", header.strip().lower()).split())


def suggest_mapping(target: str, columns: list[str]) -> dict[str, str | None]:
    """For each field of the target, the column whose header looks like it (or ``None``)."""
    spec = TARGETS[target]
    normalised = {_norm(c): c for c in columns}
    mapping: dict[str, str | None] = {}
    for name, (_label, _required, synonyms) in spec["fields"].items():
        mapping[name] = next((normalised[_norm(s)] for s in synonyms if _norm(s) in normalised), None)
    return mapping


def preview(data: bytes, target: str) -> dict[str, Any]:
    if target not in TARGETS:
        raise Invalid("Unknown import target. Use suppliers, customers, projects or people.")
    rows = read_csv_rows(data)
    if len(rows) < 2:
        raise Invalid("The CSV file needs a header row and at least one data row.")
    columns = [c.strip() or f"column {i + 1}" for i, c in enumerate(rows[0])]
    spec = TARGETS[target]
    return {"target": target, "target_label": spec["label"], "columns": columns, "row_count": len(rows) - 1,
            "sample_rows": [dict(zip(columns, row, strict=False)) for row in rows[1:6]],
            "fields": [{"name": name, "label": label, "required": required}
                       for name, (label, required, _syn) in spec["fields"].items()],
            "suggested_mapping": suggest_mapping(target, columns)}


def _slug(text: str) -> str:
    return "_".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())[:40] or "item"


def _unique_id(tx: Tx, table: str, prefix: str, name: str) -> str:
    candidate = f"{prefix}_{_slug(name)}"
    if tx.one(f"SELECT id FROM {table} WHERE id = ?", (candidate,)) is None:
        return candidate
    return f"{candidate}_{new_id('x').split('_')[1][:5]}"


def _number(value: str) -> float | None:
    cleaned = re.sub(r"[^\d.,\-]", "", value or "")
    if not cleaned:
        return None
    if "," in cleaned and "." in cleaned:
        cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".") if re.search(r",\d{1,2}$", cleaned) else cleaned.replace(",", "")
    try:
        return float(cleaned)
    except ValueError:
        return None


def import_rows(brain: Brain, principal: Principal, target: str, columns: list[str], rows: list[list[str]],
                mapping: dict[str, str | None], *, origin: str = "import", source_key: str = "csv") -> dict[str, Any]:
    """Create or update records from tabular rows. Returns counts and per-row errors (the import never half-fails:
    valid rows are imported, invalid rows are reported)."""
    if not principal.can_manage_sources:
        raise PermissionDenied("Only administrators and department heads can import records.",
                               action="import.records", target=target)
    if target not in TARGETS:
        raise Invalid("Unknown import target. Use suppliers, customers, projects or people.")
    spec = TARGETS[target]
    fields = spec["fields"]
    unknown = [c for c in mapping.values() if c and c not in columns]
    if unknown:
        raise Invalid(f"The mapping names a column that is not in the file: {unknown[0]}.")
    missing = [fields[f][0] for f, (_l, required, _s) in fields.items() if required and not mapping.get(f)]
    if missing:
        raise Invalid(f"Map a column to: {', '.join(missing)}.")
    if len(rows) > MAX_ROWS:
        raise Invalid(f"The file has more than {MAX_ROWS} rows.")
    position = {c: i for i, c in enumerate(columns)}
    created = updated = 0
    errors: list[dict[str, Any]] = []
    now = now_iso()
    company_id = principal.company_id
    with brain.store.tx() as tx:
        people = tx.all("SELECT id, name, email FROM employees WHERE company_id = ?", (company_id,))
        by_name = {p["name"].lower(): p["id"] for p in people}
        by_email = {p["email"].lower(): p["id"] for p in people}
        departments = {d["name"].lower(): d["name"] for d in tx.all(
            "SELECT name FROM departments WHERE company_id = ?", (company_id,))}

        def person_id(value: str) -> str | None:
            key = value.strip().lower()
            return by_email.get(key) or by_name.get(key)

        for line, row in enumerate(rows, start=2):
            values = {f: (row[position[c]].strip() if c and position[c] < len(row) else "")
                      for f, c in mapping.items() if f in fields}
            name = values.get("name", "")
            if not name:
                errors.append({"row": line, "error": "The name is empty."})
                continue
            record: dict[str, Any] = {}
            if target == "suppliers":
                record = {"name": name, "country": values.get("country", ""), "supplies": values.get("supplies", ""),
                          "status": values.get("status", "").lower() or "active", "notes": values.get("notes", "")}
                existing = tx.one("SELECT id FROM suppliers WHERE company_id = ? AND lower(name) = ?",
                                  (company_id, name.lower()))
            elif target == "customers":
                share = _number(values.get("revenue_share", ""))
                if share is not None and share > 1:
                    share = share / 100.0
                record = {"name": name, "city": values.get("city", ""), "country": values.get("country", ""),
                          "segment": values.get("segment", ""), "revenue_share": share,
                          "notes": values.get("notes", "")}
                existing = tx.one("SELECT id FROM customers WHERE company_id = ? AND lower(name) = ?",
                                  (company_id, name.lower()))
            elif target == "projects":
                for key in ("start_date", "target_date"):
                    if values.get(key) and parse_day(values[key]) is None:
                        errors.append({"row": line, "error": f"{fields[key][0]} must be YYYY-MM-DD."})
                        record = {}
                        break
                else:
                    record = {"name": name,
                              "department": departments.get(values.get("department", "").lower(), ""),
                              "lead_id": person_id(values.get("lead", "")),
                              "sponsor_id": person_id(values.get("sponsor", "")),
                              "status": PROJECT_STATUSES.get(values.get("status", "").lower(), "in_progress"),
                              "summary": values.get("summary", ""), "description": values.get("summary", ""),
                              "budget_eur": _number(values.get("budget_eur", "")),
                              "start_date": values.get("start_date") or None,
                              "target_date": values.get("target_date") or None, "updated_at": now}
                if not record:
                    continue
                existing = tx.one("SELECT id FROM projects WHERE company_id = ? AND lower(name) = ?",
                                  (company_id, name.lower()))
            else:
                email = values.get("email", "").lower()
                if not re.fullmatch(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", email):
                    errors.append({"row": line, "error": "The e-mail address is not valid."})
                    continue
                role = values.get("role", "").lower().replace(" ", "_") or "employee"
                if role not in ROLES:
                    errors.append({"row": line, "error": f"Unknown access role '{values.get('role')}'."})
                    continue
                if role == "administrator" and not principal.is_admin:
                    errors.append({"row": line, "error": "Only an administrator can import administrators."})
                    continue
                record = {"name": name, "email": email, "title": values.get("title", ""),
                          "department": departments.get(values.get("department", "").lower(), ""),
                          "manager_id": person_id(values.get("manager", "")), "role": role}
                existing = tx.one("SELECT id FROM employees WHERE company_id = ? AND lower(email) = ?",
                                  (company_id, email))
            if existing:
                changes = {k: v for k, v in record.items() if v not in ("", None)}
                tx.update(spec["table"], existing["id"], changes)
                updated += 1
                continue
            record_id = _unique_id(tx, spec["table"], spec["prefix"], name)
            record.update({"id": record_id, "company_id": company_id, "source": origin, "created_at": now})
            if target == "people":
                record["account_id"] = record_id
                by_name[name.lower()] = record_id
                by_email[record["email"]] = record_id
            if target in ("suppliers", "customers"):
                record["aliases"] = []
            tx.insert(spec["table"], record)
            created += 1
        graph.sync_directory(tx, company_id, origin="user")
        run_id = new_id("run")
        message = f"{created} created, {updated} updated, {len(errors)} skipped"
        tx.insert("sync_runs", {"id": run_id, "company_id": company_id, "source_key": source_key, "simulated": 0,
                                "status": "done" if created + updated else "error",
                                "items_found": len(rows), "items_ingested": created + updated, "message": message,
                                "details": {"target": target, "errors": errors[:20]},
                                "triggered_by": principal.user_id, "started_at": now, "finished_at": now_iso()})
        upsert_row(tx, company_id, source_key, principal.user_id, last_sync_at=now)
        audit.record(tx, principal, "import.records", target_type=target, target_id=run_id,
                     detail={"created": created, "updated": updated, "skipped": len(errors),
                             "source": source_key})
        if created + updated:
            feed.add_activity(tx, company_id, "records.imported",
                              f"{created + updated} {spec['label'].lower()} imported"
                              + (" from CSV" if source_key == "csv" else " from a REST endpoint"),
                              summary=message, actor_id=principal.user_id, record_type=target)
    brain.directory_changed(company_id)
    return {"target": target, "created": created, "updated": updated, "skipped": len(errors), "errors": errors,
            "run_id": run_id}


def import_csv(brain: Brain, principal: Principal, data: bytes, target: str,
               mapping: dict[str, str | None] | None = None) -> dict[str, Any]:
    if target not in TARGETS:
        raise Invalid("Unknown import target. Use suppliers, customers, projects or people.")
    rows = read_csv_rows(data)
    if len(rows) < 2:
        raise Invalid("The CSV file needs a header row and at least one data row.")
    columns = [c.strip() or f"column {i + 1}" for i, c in enumerate(rows[0])]
    return import_rows(brain, principal, target, columns, rows[1:], mapping or suggest_mapping(target, columns))
