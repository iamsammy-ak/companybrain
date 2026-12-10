"""The data source hub: honest status, simulators through the real pipeline, CSV import and REST pull."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from companybrain.connectors.fixtures import FIXTURES
from companybrain.connectors.registry import SPECS
from companybrain.runtime import Brain

from .conftest import ADMIN, COMPANY, EMPLOYEE, PROCUREMENT_HEAD, client_for

SUPPLIERS_CSV = (b"Vendor,Country code,Category,Comment\n"
                 b"Tessera Displays S.r.l.,IT,Display panels,Second source for hub displays\n"
                 b"Helvetia Components AG,CH,Sensor PCB assemblies and test fixtures,\n"
                 b",DE,Nothing,row without a name\n")


def test_eighteen_sources_and_none_is_connected_without_a_real_check(shared_app: Any) -> None:
    body = client_for(shared_app, ADMIN).get("/api/data-sources").json()
    assert len(body["items"]) == 18 == len(SPECS)
    assert {c["key"] for c in body["items"]} == {
        "google_drive", "onedrive", "sharepoint", "dropbox", "outlook", "gmail", "microsoft_teams", "slack", "sap",
        "salesforce", "workday", "microsoft_dynamics", "microsoft_excel", "google_sheets", "postgresql", "mysql",
        "csv", "rest_api"}
    assert body["counts"]["connected"] == 0, "nothing is connected on a fresh demo"
    by_key = {c["key"]: c for c in body["items"]}
    assert by_key["csv"]["status"] == "built_in" and by_key["csv"]["real_available"]
    assert by_key["rest_api"]["kind"] == "real" and by_key["rest_api"]["status"] == "not_connected"
    stubs = [c for c in body["items"] if c["kind"] == "stub"]
    assert len(stubs) == 16 and {c["key"] for c in stubs} == set(FIXTURES)
    for card in stubs:
        assert card["status"] == "not_connected" and not card["real_available"] and card["simulator_available"]
        assert card["requirements"] and card["production_path"] and len(card["lettermark"]) == 2
    assert "on demand" in body["sync_note"]
    assert {c["key"] for c in body["categories"]} == {"documents", "communication", "business_systems", "data"}


@pytest.mark.parametrize("key", ["google_drive", "sap", "postgresql", "slack"])
def test_a_stub_reports_what_is_missing_and_never_becomes_connected(brain: Brain, client: TestClient,
                                                                   key: str) -> None:
    result = client.post(f"/api/data-sources/{key}/connect", json={}).json()
    assert result["connected"] is False and result["status"] == "not_connected"
    assert "not implemented in this version" in result["message"] and len(result["missing"]) >= 3
    assert result["source"]["status"] == "not_connected"
    # Even a row forced to "connected" in the database is not reported as connected for a stub.
    brain.store.run("INSERT INTO data_sources (company_id, key, status, updated_at) VALUES (?, ?, 'connected', "
                    "'2026-03-18T00:00:00Z') ON CONFLICT(company_id, key) DO UPDATE SET status = 'connected'",
                    (COMPANY, key))
    assert client.get(f"/api/data-sources/{key}").json()["status"] == "not_connected"
    audit = client.get("/api/admin/audit", params={"action": "data_source.connect"}).json()["items"]
    assert audit[0]["outcome"] == "not_available" and audit[0]["detail"]["missing"]


def test_simulator_ingests_through_the_real_pipeline_and_is_labelled(brain: Brain, client: TestClient) -> None:
    assert client.post("/api/data-sources/sharepoint/sync").status_code == 409  # not connected, not simulated
    card = client.post("/api/data-sources/sharepoint/simulate").json()
    assert card["status"] == "simulated" and card["simulated"] and card["status_label"].lower().startswith("simulated")
    assert card["simulated_documents"] == 0
    response = client.post("/api/data-sources/sharepoint/sync")
    assert response.status_code == 202
    result = response.json()
    assert result["run"]["simulated"] is True and result["run"]["items_ingested"] == len(FIXTURES["sharepoint"]) == 2
    assert "Simulated sync" in result["run"]["message"] and result["source"]["simulated_documents"] == 2
    for queued in result["documents"]:
        doc = client.get(f"/api/documents/{queued['document_id']}").json()
        assert doc["status"] == "ready" and doc["simulated"] is True and doc["source"] == "simulated:sharepoint"
        assert doc["source_label"] == "SharePoint (simulated sample content)"
        stages = doc["processing"]["stages"]
        assert len(stages) == 11 and stages[10]["status"] == "done" and doc["n_chunks"] >= 1
    # The content is searchable and citable, and the citation says it is simulated.
    title = result["documents"][0]["title"]
    hits = client.get("/api/search", params={"q": title}).json()
    assert any(i["id"] == result["documents"][0]["document_id"] for g in hits["groups"] for i in g["items"])
    again = client.post("/api/data-sources/sharepoint/sync").json()
    assert again["run"]["items_ingested"] == 0 and "already present" in again["run"]["message"]
    runs = client.get("/api/data-sources/sharepoint/runs").json()
    assert len(runs) == 2 and all(r["simulated"] for r in runs)
    assert client.get("/api/data-sources").json()["counts"]["connected"] == 0
    activity = client.get("/api/activity").json()
    assert any(a["simulated"] and "Simulated sync of SharePoint" in a["title"] for a in activity)


def test_removing_simulated_data_deletes_documents_and_everything_derived(brain: Brain, client: TestClient) -> None:
    before = {t: brain.store.scalar(f"SELECT COUNT(*) FROM {t}") for t in ("documents", "chunks", "relations",
                                                                           "entities", "meetings")}
    for key in ("microsoft_teams", "slack"):
        client.post(f"/api/data-sources/{key}/simulate")
        assert client.post(f"/api/data-sources/{key}/sync").status_code == 202
    assert brain.store.scalar("SELECT COUNT(*) FROM documents") == before["documents"] + 4
    removed = client.delete("/api/data-sources/microsoft_teams/data").json()
    assert removed["removed_documents"] == 2 and removed["source"]["simulated_documents"] == 0
    assert removed["source"]["status"] == "simulated", "removing data keeps the simulator switched on"
    gone = client.post("/api/data-sources/slack/disconnect", params={"remove_data": True}).json()
    assert gone["removed_documents"] == 2 and gone["source"]["status"] == "not_connected"
    after = {t: brain.store.scalar(f"SELECT COUNT(*) FROM {t}") for t in before}
    assert after == before, "nothing derived from the simulated items is left behind"
    assert brain.store.scalar("SELECT COUNT(*) FROM documents WHERE source LIKE 'simulated:%'") == 0
    assert client.post("/api/data-sources/csv/disconnect").status_code == 409


@pytest.mark.parametrize("key", sorted(FIXTURES))
def test_every_simulator_fixture_is_processed_without_error(make_brain: Callable[..., Brain], key: str) -> None:
    brain = make_brain()
    client = client_for(brain, ADMIN)
    client.post(f"/api/data-sources/{key}/simulate")
    result = client.post(f"/api/data-sources/{key}/sync").json()
    assert len(result["documents"]) == len(FIXTURES[key])
    rows = brain.store.all("SELECT status, simulated, n_chunks, error FROM documents WHERE source = ?",
                           (f"simulated:{key}",))
    assert rows and all(r["status"] == "ready" and r["simulated"] == 1 and r["n_chunks"] >= 1 for r in rows), rows


def test_source_settings_are_stored_and_validated(brain: Brain, client: TestClient) -> None:
    card = client.patch("/api/data-sources/google_drive", json={"sync_frequency": "daily",
                                                                "permission_mode": "department",
                                                                "categories": ["Documents"]}).json()
    assert (card["sync_frequency"], card["permission_mode"], card["data_categories"]) == ("daily", "department",
                                                                                         ["Documents"])
    assert "on demand only" in card["sync_note"], "a stored frequency is not presented as a running schedule"
    assert client.patch("/api/data-sources/google_drive", json={"sync_frequency": "every second"}).status_code == 422
    assert client.patch("/api/data-sources/google_drive", json={"categories": ["Invoices"]}).status_code == 422
    assert client.get("/api/data-sources/unknown").status_code == 404
    # With the department setting, simulated items are visible to their department only.
    client.post("/api/data-sources/google_drive/simulate")
    result = client.post("/api/data-sources/google_drive/sync").json()
    docs = [client.get(f"/api/documents/{d['document_id']}").json() for d in result["documents"]]
    assert all(d["visibility"] == "department" for d in docs)


def test_only_admins_and_department_heads_manage_sources(brain: Brain) -> None:
    employee = client_for(brain, EMPLOYEE)
    assert employee.get("/api/data-sources").status_code == 200
    assert employee.get("/api/data-sources/slack").json()["can_manage"] is False
    for method, path in (("post", "/api/data-sources/slack/simulate"), ("post", "/api/data-sources/slack/sync"),
                         ("post", "/api/data-sources/slack/connect"), ("delete", "/api/data-sources/slack/data"),
                         ("patch", "/api/data-sources/slack")):
        response = getattr(employee, method)(path, **({"json": {}} if method in ("post", "patch") else {}))
        assert response.status_code == 403, path
    denied = employee.post("/api/data-sources/csv/import", data={"target": "suppliers"},
                           files={"file": ("suppliers.csv", SUPPLIERS_CSV, "text/csv")})
    assert denied.status_code == 403
    head = client_for(brain, PROCUREMENT_HEAD)
    assert head.post("/api/data-sources/slack/simulate").json()["status"] == "simulated"


# ---------------------------------------------------------------------------------------------- CSV import
def test_csv_preview_suggests_a_mapping(brain: Brain, client: TestClient) -> None:
    preview = client.post("/api/data-sources/csv/preview", data={"target": "suppliers"},
                          files={"file": ("suppliers.csv", SUPPLIERS_CSV, "text/csv")}).json()
    assert preview["columns"] == ["Vendor", "Country code", "Category", "Comment"] and preview["row_count"] == 3
    assert preview["suggested_mapping"] == {"name": "Vendor", "country": "Country code", "supplies": "Category",
                                            "status": None, "notes": "Comment"}
    assert preview["sample_rows"][0]["Vendor"] == "Tessera Displays S.r.l."
    assert [f["name"] for f in preview["fields"] if f["required"]] == ["name"]
    assert client.post("/api/data-sources/csv/preview", data={"target": "invoices"},
                       files={"file": ("x.csv", SUPPLIERS_CSV, "text/csv")}).status_code == 422
    assert client.post("/api/data-sources/csv/preview", data={"target": "suppliers"},
                       files={"file": ("x.txt", SUPPLIERS_CSV, "text/plain")}).status_code == 422


def test_csv_import_creates_and_updates_records_with_a_mapping(brain: Brain, client: TestClient) -> None:
    mapping = {"name": "Vendor", "country": "Country code", "supplies": "Category", "notes": "Comment"}
    result = client.post("/api/data-sources/csv/import", data={"target": "suppliers", "mapping": json.dumps(mapping)},
                         files={"file": ("suppliers.csv", SUPPLIERS_CSV, "text/csv")}).json()
    assert (result["created"], result["updated"], result["skipped"]) == (1, 1, 1)
    assert result["errors"] == [{"row": 4, "error": "The name is empty."}]
    new = brain.store.one("SELECT * FROM suppliers WHERE name = 'Tessera Displays S.r.l.'")
    assert new["country"] == "IT" and new["supplies"] == "Display panels" and new["source"] == "import"
    assert brain.store.scalar("SELECT supplies FROM suppliers WHERE id = 'sup_helvetia'") == \
        "Sensor PCB assemblies and test fixtures"
    assert brain.store.scalar("SELECT COUNT(*) FROM suppliers WHERE name LIKE 'Helvetia%'") == 1
    # The new record is a graph node, is found by search and is recognised in questions and new documents.
    assert brain.store.one("SELECT * FROM entities WHERE id = ?", (f"supplier:{new['id']}",))["name"] == new["name"]
    hits = client.get("/api/search", params={"q": "Tessera"}).json()
    assert any(i["id"] == new["id"] for g in hits["groups"] for i in g["items"])
    assert any(m.entity_id == f"supplier:{new['id']}" for m in brain.gazetteer(COMPANY).find(
        "Tessera Displays S.r.l. sent a quotation."))
    runs = client.get("/api/data-sources/csv/runs").json()
    assert runs[0]["message"] == "1 created, 1 updated, 1 skipped" and runs[0]["simulated"] is False
    audit = client.get("/api/admin/audit", params={"action": "import.records"}).json()["items"]
    assert audit[0]["detail"]["created"] == 1
    bad = client.post("/api/data-sources/csv/import", data={"target": "suppliers",
                                                            "mapping": json.dumps({"name": "Nope"})},
                      files={"file": ("suppliers.csv", SUPPLIERS_CSV, "text/csv")})
    assert bad.status_code == 422 and "not in the file" in bad.json()["error"]["message"]


def test_csv_import_of_people_and_projects(brain: Brain, client: TestClient) -> None:
    people = (b"Full name,E-mail,Job title,Department,Reports to,Role\n"
              b"Greta Holm,greta.holm@novatech.example,Data Analyst,Finance,Sofia Ricci,employee\n"
              b"Ivo Brandt,not-an-email,Intern,Finance,,employee\n"
              b"Rita Sanna,rita.sanna@novatech.example,Controller,Finance,,emperor\n")
    result = client.post("/api/data-sources/csv/import", data={"target": "people"},
                         files={"file": ("people.csv", people, "text/csv")}).json()
    assert (result["created"], result["skipped"]) == (1, 2)
    assert {e["error"] for e in result["errors"]} == {"The e-mail address is not valid.",
                                                      "Unknown access role 'emperor'."}
    greta = brain.store.one("SELECT * FROM employees WHERE email = 'greta.holm@novatech.example'")
    assert greta["department"] == "Finance" and greta["manager_id"] == "emp_sofia_ricci" and greta["role"] == "employee"
    projects = (b"Project,Team,Project lead,Budget,Deadline,Status\n"
                b"Billing Portal Refresh,Engineering,Priya Nair,\"120,000\",2026-09-30,planned\n"
                b"Broken Dates,Engineering,Priya Nair,10,30/09/2026,planned\n")
    result = client.post("/api/data-sources/csv/import", data={"target": "projects"},
                         files={"file": ("projects.csv", projects, "text/csv")}).json()
    assert (result["created"], result["skipped"]) == (1, 1) and "YYYY-MM-DD" in result["errors"][0]["error"]
    project = brain.store.one("SELECT * FROM projects WHERE name = 'Billing Portal Refresh'")
    assert project["lead_id"] == "emp_priya_nair" and project["budget_eur"] == 120000 and project["status"] == "planned"
    assert brain.store.one("SELECT * FROM relations WHERE source_id = 'employee:emp_priya_nair' AND type = 'MANAGES' "
                           "AND target_id = ?", (f"project:{project['id']}",))["origin"] == "user"


# ---------------------------------------------------------------------------------------------- REST pull
def rest_brain(make_brain: Callable[..., Brain], handler: Callable[[httpx.Request], httpx.Response],
               **overrides: Any) -> tuple[Brain, TestClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    brain = make_brain(transport=httpx.MockTransport(record), **overrides)
    return brain, client_for(brain, ADMIN), seen


def test_rest_pull_turns_json_items_into_documents(make_brain: Callable[..., Brain]) -> None:
    payload = {"data": [
        {"id": 7, "subject": "Carrier scorecard for the first quarter", "body": "Meridian Logistics delivered 81% "
         "of shipments on time in the quarter. The service credit clause applies for January and February.",
         "tags": ["logistics", "carrier"]},
        {"id": 8, "subject": "Packaging change notice", "body": "Orbis Packaging switches the hub cartons to "
         "recycled board from the next order. The carton dimensions and the unit price stay the same."}]}
    brain, client, seen = rest_brain(make_brain, lambda request: httpx.Response(200, json=payload))
    response = client.post("/api/data-sources/rest/pull", json={
        "url": "https://ops.example.test/api/notices?limit=2", "items_path": "data", "title_field": "subject",
        "text_field": "body"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert (result["items_found"], result["created"]) == (2, 2) and "ops.example.test" in result["message"]
    assert len(seen) == 1 and seen[0].method == "GET" and seen[0].url.host == "ops.example.test"
    assert seen[0].headers["accept"] == "application/json" and "authorization" not in seen[0].headers
    doc = client.get(f"/api/documents/{result['documents'][0]['document_id']}").json()
    assert doc["title"] == "Carrier scorecard for the first quarter" and doc["status"] == "ready"
    assert doc["source"] == "rest" and doc["simulated"] is False
    assert any(o["name"].startswith("Meridian Logistics") for o in doc["organisations"])
    text = client.get(f"/api/documents/{doc['id']}/text").json()["text"]
    assert "Source: REST endpoint at ops.example.test" in text and "- Tags: logistics, carrier" in text
    card = client.get("/api/data-sources/rest_api").json()
    assert card["status"] == "connected" and card["settings"]["url"].startswith("https://ops.example.test/")
    assert card["last_run"]["simulated"] is False and card["last_run"]["items_ingested"] == 2
    audit = client.get("/api/admin/audit", params={"action": "connector"}).json()["items"]
    http_get = next(a for a in audit if a["action"] == "connector.http_get")
    assert http_get["detail"]["host"] == "ops.example.test" and http_get["detail"]["status"] == 200
    assert "limit=2" not in json.dumps(http_get["detail"]), "the query string is not written to the audit log"
    # "Sync now" repeats the configured pull; unchanged items are recognised as duplicates.
    assert client.post("/api/data-sources/rest_api/sync").status_code == 202 and len(seen) == 2
    assert brain.store.scalar("SELECT COUNT(*) FROM documents WHERE source = 'rest' AND status = 'ready'") == 2


def test_rest_pull_into_records_and_connect_check(make_brain: Callable[..., Brain]) -> None:
    items = [{"name": "Kestrel Robotics GmbH", "country": "DE", "category": "Warehouse robots"},
             {"name": "Meridian Logistics S.r.l.", "country": "IT", "category": "Freight, warehousing and returns"}]
    brain, client, seen = rest_brain(make_brain, lambda request: httpx.Response(200, json=items))
    check = client.post("/api/data-sources/rest_api/connect", json={"url": "http://erp.example.test/suppliers"}).json()
    assert check["connected"] is True and check["status"] == "connected" and "2 items" in check["message"]
    result = client.post("/api/data-sources/rest/pull", json={"url": "http://erp.example.test/suppliers",
                                                               "target": "suppliers"}).json()
    assert (result["created"], result["updated"], result["documents"]) == (1, 1, [])
    assert brain.store.scalar("SELECT supplies FROM suppliers WHERE id = 'sup_meridian'") == \
        "Freight, warehousing and returns"
    assert brain.store.one("SELECT source FROM suppliers WHERE name = 'Kestrel Robotics GmbH'")["source"] == "import"
    assert client.post("/api/data-sources/rest/pull", json={"url": "http://erp.example.test/suppliers",
                                                            "target": "invoices"}).status_code == 422


@pytest.mark.parametrize("url,code", [
    ("ftp://files.example.test/export.json", "invalid_url"),
    ("file:///etc/passwd", "invalid_url"),
    ("https://user:secret@api.example.test/items", "invalid_url"),
    ("javascript:alert(1)", "invalid_url"),
])
def test_rest_pull_accepts_only_plain_http_urls(make_brain: Callable[..., Brain], url: str, code: str) -> None:
    brain, client, seen = rest_brain(make_brain, lambda request: httpx.Response(200, json=[]))
    response = client.post("/api/data-sources/rest/pull", json={"url": url})
    assert response.status_code == 422 and response.json()["error"]["code"] == code
    assert seen == [], "no request leaves the process for a rejected URL"


def test_rest_pull_limits_size_time_redirects_and_bad_content(make_brain: Callable[..., Brain]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/big":
            return httpx.Response(200, content=b"[" + b"1," * 400_000 + b"1]",
                                  headers={"content-type": "application/json"})
        if path == "/slow":
            raise httpx.ReadTimeout("slow", request=request)
        if path == "/moved":
            return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data"})
        if path == "/html":
            return httpx.Response(200, text="<html>not json</html>")
        if path == "/down":
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(500, text="error")

    brain, client, seen = rest_brain(make_brain, handler, outbound_max_bytes=64 * 1024)
    expected = {"/big": "larger than the 64 KB limit", "/slow": "did not respond within", "/moved": "HTTP 302",
                "/html": "not valid JSON", "/down": "could not be reached", "/error": "HTTP 500"}
    for path, message in expected.items():
        response = client.post("/api/data-sources/rest/pull", json={"url": f"http://api.example.test{path}"})
        assert response.status_code == 502 and response.json()["error"]["code"] == "fetch_failed", path
        assert message in response.json()["error"]["message"], path
    assert [r.url.path for r in seen] == list(expected), "a redirect is reported, never followed"
    assert brain.store.scalar("SELECT COUNT(*) FROM documents WHERE source = 'rest'") == 0
    assert client.get("/api/data-sources/rest_api").json()["status"] == "not_connected"
    failed = client.post("/api/data-sources/rest_api/connect", json={"url": "http://api.example.test/html"}).json()
    assert failed["connected"] is False and failed["status"] == "not_connected"
    errors = brain.store.scalar("SELECT COUNT(*) FROM audit_log WHERE action = 'connector.http_get' AND "
                                "outcome = 'error'")
    assert errors == len(expected) + 1
