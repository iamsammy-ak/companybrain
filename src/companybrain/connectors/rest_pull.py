"""REST pull: a real HTTP GET of a JSON endpoint, turned into documents or records.

Outbound requests are constrained: http or https only, a timeout, a response size cap, no redirects followed, and
every request is written to the audit log with its status and size. The connector is only marked *connected* after
a request really returned JSON.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

import httpx

from .. import audit
from ..access import Principal
from ..errors import AppError, Invalid, PermissionDenied
from ..store import new_id
from ..timeutil import now_iso
from .base import CheckResult
from .csv_import import TARGETS, import_rows, suggest_mapping
from .state import upsert_row

if TYPE_CHECKING:
    from ..runtime import Brain

MAX_ITEMS = 25
RECORD_TARGETS = tuple(TARGETS)


class FetchFailed(AppError):
    status = 502
    code = "fetch_failed"


def validate_url(url: str) -> str:
    url = (url or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise Invalid("Only http:// and https:// URLs with a host can be pulled.", code="invalid_url")
    if parsed.username or parsed.password:
        raise Invalid("Credentials inside the URL are not accepted.", code="invalid_url")
    return url


def fetch_json(brain: Brain, principal: Principal, url: str) -> Any:
    """GET ``url`` and decode JSON, with the outbound limits applied and the request audited."""
    url = validate_url(url)
    limit = brain.settings.outbound_max_bytes
    status: int | None = None
    size = 0
    error = ""
    try:
        with brain.http.client(brain.settings.outbound_timeout_s, follow_redirects=False) as client, \
                client.stream("GET", url, headers={"Accept": "application/json"}) as response:
            status = response.status_code
            body = bytearray()
            for piece in response.iter_bytes():
                body.extend(piece)
                if len(body) > limit:
                    error = f"The response is larger than the {limit // 1024} KB limit."
                    break
            size = len(body)
    except httpx.TimeoutException:
        error = f"The endpoint did not respond within {brain.settings.outbound_timeout_s:.0f} seconds."
    except httpx.HTTPError as exc:
        error = f"The endpoint could not be reached ({type(exc).__name__})."
    if not error and status is not None and not 200 <= status < 300:
        error = f"The endpoint returned HTTP {status}."
    payload: Any = None
    if not error:
        try:
            payload = json.loads(bytes(body).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            error = "The response is not valid JSON."
    parsed = urlparse(url)
    audit.record(brain.store, principal, "connector.http_get", target_type="data_source", target_id="rest_api",
                 outcome="error" if error else "ok",
                 detail={"host": parsed.hostname, "path": parsed.path[:200], "status": status, "bytes": size,
                         "error": error})
    if error:
        raise FetchFailed(error)
    return payload


def check(brain: Brain, principal: Principal, url: str) -> CheckResult:
    try:
        payload = fetch_json(brain, principal, url)
    except AppError as exc:
        return CheckResult(ok=False, message=exc.message)
    items = extract_items(payload, None)
    return CheckResult(ok=True, message=f"The endpoint returned JSON with {len(items)} item"
                                        f"{'s' if len(items) != 1 else ''}.", details={"items": len(items)})


def extract_items(payload: Any, items_path: str | None) -> list[dict[str, Any]]:
    """The list of objects in a JSON payload: at ``items_path`` (dotted), else the payload itself if it is a list,
    else the first list of objects found at the top level, else the payload as a single item."""
    node = payload
    if items_path:
        for key in items_path.split("."):
            if isinstance(node, dict) and key in node:
                node = node[key]
            else:
                raise Invalid(f"The path '{items_path}' does not exist in the response.")
    elif isinstance(node, dict):
        lists = [v for v in node.values() if isinstance(v, list) and v and all(isinstance(i, dict) for i in v)]
        node = lists[0] if lists else [node]
    if isinstance(node, dict):
        node = [node]
    if not isinstance(node, list):
        raise Invalid("The response does not contain a list of objects.")
    return [item for item in node if isinstance(item, dict)]


def _flatten(item: dict[str, Any], prefix: str = "") -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for key, value in item.items():
        label = f"{prefix}{key}".replace("_", " ")
        if isinstance(value, dict):
            pairs += _flatten(value, f"{label} ")
        elif isinstance(value, list):
            pairs.append((label, ", ".join(str(v) for v in value if not isinstance(v, (dict, list)))))
        elif value is not None and str(value).strip():
            pairs.append((label, str(value)))
    return pairs


def _item_document(item: dict[str, Any], n: int, title_field: str | None, text_field: str | None,
                   host: str) -> tuple[str, str, bytes]:
    title = str(item.get(title_field) or "") if title_field else ""
    if not title:
        title = next((str(item[k]) for k in ("title", "name", "subject", "id") if item.get(k)), f"Item {n}")
    title = " ".join(title.split())[:160]
    lines = [f"# {title}", "", f"Source: REST endpoint at {host}", ""]
    if text_field and item.get(text_field):
        lines.append(str(item[text_field]))
        lines.append("")
        rest = {k: v for k, v in item.items() if k not in (text_field, title_field)}
    else:
        rest = {k: v for k, v in item.items() if k != title_field}
    lines += [f"- {label.capitalize()}: {value}" for label, value in _flatten(rest)]
    slug = "-".join(re.sub(r"[^a-z0-9]+", " ", title.lower()).split())[:60] or f"item-{n}"
    return f"rest-{slug}.txt", title, ("\n".join(lines) + "\n").encode("utf-8")


def pull(brain: Brain, principal: Principal, url: str, *, target: str = "documents",
         items_path: str | None = None, title_field: str | None = None, text_field: str | None = None,
         mapping: dict[str, str | None] | None = None) -> dict[str, Any]:
    """Pull a JSON endpoint into documents (each item becomes a text document) or into records."""
    from ..documents.service import create_document

    if not principal.can_manage_sources:
        raise PermissionDenied("Only administrators and department heads can pull from REST endpoints.",
                               action="connector.rest_pull", target=url)
    if target != "documents" and target not in RECORD_TARGETS:
        raise Invalid("Unknown target. Use documents, suppliers, customers, projects or people.")
    started = now_iso()
    payload = fetch_json(brain, principal, url)
    items = extract_items(payload, items_path)
    if not items:
        raise Invalid("The response contains no items.")
    host = urlparse(url).hostname or ""
    company_id = principal.company_id
    run_id = new_id("run")
    result: dict[str, Any] = {"target": target, "items_found": len(items), "run_id": run_id, "documents": [],
                              "created": 0, "updated": 0, "skipped": 0, "errors": []}
    if target == "documents":
        mode = (brain.store.one("SELECT permission_mode FROM data_sources WHERE company_id = ? AND key = 'rest_api'",
                                (company_id,)) or {}).get("permission_mode") or "company"
        visibility = "restricted" if mode == "restricted" else "company"
        for n, item in enumerate(items[:MAX_ITEMS], start=1):
            filename, title, data = _item_document(item, n, title_field, text_field, host)
            doc = create_document(brain, company_id, data=data, filename=filename, title=title,
                                  uploaded_by=principal.user_id, source="rest", visibility=visibility)
            result["documents"].append({"document_id": doc["id"], "job_id": doc["job_id"], "title": title})
        result["created"] = len(result["documents"])
        result["skipped"] = max(0, len(items) - MAX_ITEMS)
        message = f"{result['created']} documents queued from {host}"
    else:
        columns = list(dict.fromkeys(key for item in items for key in item))
        rows = [[("" if item.get(c) is None else str(item.get(c))) for c in columns] for item in items]
        imported = import_rows(brain, principal, target, columns, rows, mapping or suggest_mapping(target, columns),
                               origin="import", source_key="rest_api")
        result.update({k: imported[k] for k in ("created", "updated", "skipped", "errors")})
        message = f"{imported['created']} created, {imported['updated']} updated from {host}"
    with brain.store.tx() as tx:
        tx.insert("sync_runs", {"id": run_id, "company_id": company_id, "source_key": "rest_api", "simulated": 0,
                                "status": "done", "items_found": len(items),
                                "items_ingested": result["created"] + result["updated"], "message": message,
                                "details": {"host": host, "target": target}, "triggered_by": principal.user_id,
                                "started_at": started, "finished_at": now_iso()})
        upsert_row(tx, company_id, "rest_api", principal.user_id, status="connected", last_sync_at=now_iso(),
                   config={"url": url, "target": target, "items_path": items_path, "title_field": title_field,
                           "text_field": text_field})
        audit.record(tx, principal, "connector.rest_pull", target_type="data_source", target_id="rest_api",
                     detail={"host": host, "target": target, "items": len(items)})
    result["message"] = message
    return result
