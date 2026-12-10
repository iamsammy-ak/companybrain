"""The HTTP surface: sessions, error shape, memory, administration, the audit log, tokens and the external API."""

from __future__ import annotations

import csv
import io
import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from companybrain import __version__
from companybrain.app import create_app
from companybrain.runtime import Brain
from companybrain.security import SESSION_COOKIE, hash_token

from .conftest import ADMIN, BASE_URL, CEO, COMPANY, EMPLOYEE, HR_HEAD, client_for, leaks, upload


# ---------------------------------------------------------------------------------------------- sessions
def test_demo_users_and_sign_in(shared_app: Any) -> None:
    anonymous = client_for(shared_app)
    users = anonymous.get("/api/auth/users").json()
    assert {u["id"] for u in users} >= {ADMIN, CEO, EMPLOYEE, HR_HEAD}
    assert users[0]["role"] == "administrator" and all(u["description"] and u["role_label"] for u in users)
    assert {u["role"] for u in users} == {"administrator", "department_head", "manager", "employee"}
    for path in ("/api/auth/me", "/api/home", "/api/documents", "/api/graph", "/api/insights", "/api/people",
                 "/api/admin/audit", "/api/data-sources", "/api/search?q=alpha"):
        response = anonymous.get(path)
        assert response.status_code == 401, path
        assert response.json() == {"error": {"code": "unauthenticated", "message": response.json()["error"]["message"]}}
    assert anonymous.post("/api/ask", json={"question": "What is the remote working policy?"}).status_code == 401
    assert anonymous.post("/api/auth/login", json={"user_id": "emp_nobody"}).status_code == 401
    assert anonymous.post("/api/auth/login", json={"user_id": "emp_stefan_novak'--"}).status_code == 401

    response = anonymous.post("/api/auth/login", json={"user_id": EMPLOYEE})
    cookie = response.headers["set-cookie"]
    assert SESSION_COOKIE in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie and "Path=/" in cookie
    me = response.json()
    assert me["user"] == {"id": EMPLOYEE, "account_id": EMPLOYEE, "name": "Tom Becker",
                          "email": "tom.becker@novatech.example", "title": "Software Engineer",
                          "department": "Engineering", "role": "employee", "role_label": "Employee",
                          "is_executive": False}
    assert me["company"]["id"] == COMPANY and me["company"]["is_demo"] and me["company"]["name"] == "NovaTech Solutions"
    assert me["permissions"] == {"is_admin": False, "can_manage_sources": False, "can_upload": True,
                                 "can_import_records": False, "can_edit_memories": True}
    assert me["engine"]["retrieval"] == "keyword" and me["engine"]["answer"] == "extractive"
    assert me["engine"]["version"] == __version__
    assert anonymous.get("/api/auth/me").json()["user"]["id"] == EMPLOYEE
    assert anonymous.post("/api/auth/logout").json() == {"ok": True}
    assert anonymous.get("/api/auth/me").status_code == 401


def test_a_tampered_or_foreign_session_cookie_is_rejected(brain: Brain, tmp_path: Path) -> None:
    client = client_for(brain, EMPLOYEE)
    value = client.cookies.get(SESSION_COOKIE)
    assert value and EMPLOYEE not in value.split(".")[-1]
    forged = client_for(brain)
    for bad in (value[:-2] + ("aa" if not value.endswith("aa") else "bb"), value.replace(".", "x", 1), "nonsense",
                value.split(".")[0], ""):
        forged.cookies.set(SESSION_COOKIE, bad)
        assert forged.get("/api/auth/me").status_code == 401, bad
        forged.cookies.clear()
    # A cookie signed by another installation (a different secret) is not accepted either.
    other = Brain(brain.settings.__class__(home=tmp_path / "other", retrieval="keyword", inline_pipeline=True,
                                           seed_demo=False, today=brain.settings.today))
    try:
        from companybrain.security import sign_session

        forged.cookies.set(SESSION_COOKIE, sign_session(other.secret, ADMIN, COMPANY))
        assert forged.get("/api/auth/me").status_code == 401
    finally:
        other.close()
    # The role is read from the directory on every request: demoting a user takes effect at once.
    admin = client_for(brain, ADMIN)
    head = client_for(brain, HR_HEAD)
    assert head.get("/api/documents/doc_payroll_summary_and_salary_review").status_code == 200
    demoted = admin.patch(f"/api/admin/users/{HR_HEAD}", json={"role": "employee", "department": "Sales"})
    assert demoted.status_code == 200
    assert head.get("/api/documents/doc_payroll_summary_and_salary_review").status_code == 404
    assert admin.patch(f"/api/admin/users/{HR_HEAD}", json={"active": False}).status_code == 200
    assert head.get("/api/auth/me").status_code == 401


def test_error_shape_and_request_validation(shared_app: Any) -> None:
    client = client_for(shared_app, EMPLOYEE)
    for response, status, code in (
        (client.get("/api/documents/doc_missing"), 404, "not_found"),
        (client.get("/api/nothing/here"), 404, "not_found"),
        (client.post("/api/ask", json={}), 422, "validation_error"),
        (client.post("/api/ask", json={"question": "x" * 5000}), 422, "validation_error"),
        (client.get("/api/documents", params={"page_size": 100000}), 422, "validation_error"),
        (client.get("/api/admin/users"), 403, "permission_denied"),
        (client.delete("/api/auth/me"), 405, "method_not_allowed"),
        (client.post("/api/memories", json={"title": "x", "category": "gossip"}), 422, "validation_error"),
    ):
        assert response.status_code == status, response.text
        error = response.json()["error"]
        assert set(response.json()) == {"error"} and error["code"] == code and error["message"]
        assert "Traceback" not in response.text and "sqlite" not in response.text.lower()
    assert client.get("/api/home").headers["x-content-type-options"] == "nosniff"
    assert "access-control-allow-origin" not in client.get("/api/home", headers={"Origin": "http://evil.test"}).headers


def test_only_loopback_host_names_are_served(shared_brain: Brain) -> None:
    app = create_app(brain=shared_brain)
    assert TestClient(app, base_url="http://evil.example.test").get("/api/v1/health").status_code == 400
    assert TestClient(app, base_url="http://localhost:8810").get("/api/v1/health").status_code == 200
    allowed = create_app(brain=shared_brain, extra_hosts=["brain.internal.test"])
    assert TestClient(allowed, base_url="http://brain.internal.test").get("/api/v1/health").status_code == 200


def test_web_app_fallback_and_openapi(shared_brain: Brain, tmp_path: Path) -> None:
    web = tmp_path / "web"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text("<!doctype html><title>CompanyBrain</title><div id=root></div>", encoding="utf-8")
    (web / "assets" / "app.js").write_text("console.log('ok')", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("outside the web folder", encoding="utf-8")
    client = TestClient(create_app(brain=shared_brain, web_dir=web), base_url=BASE_URL)
    for path in ("/", "/graph", "/documents/doc_expense_policy", "/administration/audit"):
        response = client.get(path)
        assert response.status_code == 200 and "id=root" in response.text, path
        assert response.headers["cache-control"] == "no-cache"
    asset = client.get("/assets/app.js")
    assert asset.text == "console.log('ok')" and "immutable" in asset.headers["cache-control"]
    assert "outside the web folder" not in client.get("/..%2Fsecret.txt").text
    assert client.get("/api/unknown").status_code == 404 and client.get("/api/unknown").json()["error"]["code"]
    missing = TestClient(create_app(brain=shared_brain, web_dir=tmp_path / "nope"), base_url=BASE_URL).get("/")
    assert missing.status_code == 200 and "has not been built" in missing.text

    schema = client.get("/openapi.json").json()
    assert schema["info"]["title"] == "CompanyBrain" and schema["info"]["version"] == __version__
    operations = [(method, path) for path, item in schema["paths"].items() for method in item]
    assert len(operations) >= 100
    for path, item in schema["paths"].items():
        for method, operation in item.items():
            assert operation.get("summary"), f"{method} {path} has no summary"
            if path not in ("/api/documents/{document_id}/file", "/api/admin/audit/export"):
                ok = operation["responses"].get("200") or operation["responses"].get("201") or \
                    operation["responses"].get("202")
                assert ok and "application/json" in ok.get("content", {}), f"{method} {path} has no response model"
    assert client.get("/docs").status_code == 200


def test_response_models_do_not_drop_fields(shared_app: Any, shared_brain: Brain) -> None:
    """Routers return what the services built: a response model that silently removed a key would show here."""
    from companybrain.answer.service import ask
    from companybrain.documents import service as documents
    from companybrain.graph import service as graph
    from companybrain.knowledge import meetings, people, projects
    from companybrain.services import home

    from .conftest import who

    principal = who(shared_brain, CEO)
    client = client_for(shared_app, CEO)

    def missing(served: Any, built: Any, where: str) -> list[str]:
        """Keys or values of ``built`` that ``served`` lost (a model may add optional keys, never remove one)."""
        if isinstance(built, dict):
            if not isinstance(served, dict):
                return [where]
            lost = [f"{where}.{k}" for k in built if k not in served]
            return lost + [m for k in built if k in served for m in missing(served[k], built[k], f"{where}.{k}")]
        if isinstance(built, list):
            if not isinstance(served, list) or len(served) != len(built):
                return [where]
            return [m for i, (s, b) in enumerate(zip(served, built, strict=True))
                    for m in missing(s, b, f"{where}[{i}]")]
        return [] if served == built else [where]

    def same(path: str, built: Any) -> None:
        served = client.get(path).json()
        assert missing(served, json.loads(json.dumps(built, default=str)), "") == [], path

    same("/api/documents/doc_remote_working_policy_v2",
         documents.detail(shared_brain, principal, "doc_remote_working_policy_v2"))
    same("/api/graph?limit=1000", graph.graph(shared_brain, principal, limit=1000))
    same("/api/graph/nodes/project:prj_alpha", graph.node_detail(shared_brain, principal, "project:prj_alpha"))
    same("/api/people/emp_stefan_novak", people.profile(shared_brain, principal, "emp_stefan_novak"))
    same("/api/projects/prj_alpha", projects.get_project(shared_brain, principal, "prj_alpha"))
    same("/api/suppliers/sup_helvetia", projects.get_supplier(shared_brain, principal, "sup_helvetia"))
    same("/api/meetings/mtg_monthly_finance_review",
         meetings.get_meeting(shared_brain, principal, "mtg_monthly_finance_review"))
    same("/api/decisions/dec_supplier_selection_sensor_pcb",
         meetings.get_decision(shared_brain, principal, "dec_supplier_selection_sensor_pcb"))
    same("/api/home", home.home(shared_brain, principal))
    built = ask(shared_brain, principal, "Why did we choose Supplier A instead of Supplier B?", persist=False)
    served = client.post("/api/ask", json={"question": "Why did we choose Supplier A instead of Supplier B?",
                                           "save": False}).json()
    for key in ("answer", "citations", "related", "confidence", "engine", "question_type", "abstained"):
        assert served[key] == json.loads(json.dumps(built[key], default=str)), key
    assert set(served["trace"]) == set(built["trace"])
    assert served["trace"]["answer"] == json.loads(json.dumps(built["trace"]["answer"], default=str))
    assert served["trace"]["understanding"] == json.loads(json.dumps(built["trace"]["understanding"], default=str))


# ---------------------------------------------------------------------------------------------- home and feeds
def test_home_counters_are_per_user_and_real(shared_app: Any, shared_brain: Brain) -> None:
    admin = client_for(shared_app, ADMIN).get("/api/home").json()
    employee_client = client_for(shared_app, EMPLOYEE)
    employee = employee_client.get("/api/home").json()
    assert admin["counters"]["indexed_documents"] == 40 and employee["counters"]["indexed_documents"] == 31
    # One "connected" source on a fresh demo: the built-in CSV import. Stubs and simulators are never counted.
    assert admin["counters"]["connected_data_sources"] == 1 and admin["counters"]["simulated_data_sources"] == 0
    assert "Simulated connectors are counted separately" in admin["counter_notes"]["connected_data_sources"]
    assert set(admin["counters"]) == {"connected_data_sources", "simulated_data_sources", "indexed_documents",
                                      "knowledge_records", "active_projects", "recent_decisions",
                                      "recent_knowledge_updates", "open_insights", "graph_nodes"}
    assert admin["counters"]["active_projects"] == 9 and admin["counters"]["graph_nodes"] == 144
    assert employee["counters"]["graph_nodes"] == 129 < admin["counters"]["graph_nodes"]
    assert employee["counters"]["knowledge_records"] < admin["counters"]["knowledge_records"]
    assert employee["recent_decisions"] and employee["activity"] and employee["insights"]
    assert employee["what_changed"]["engine"] == "computed" and employee["what_changed"]["week"]["lines"]
    assert employee["what_changed"]["engine_label"] == "Computed from records: no language model connected"
    assert not leaks(employee), leaks(employee)
    assert admin["reference_date"] == admin["today"] == "2026-03-18"
    status = employee_client.get("/api/system/status").json()
    assert status["counts"]["documents"] == 31 and status["pipeline"]["stages"] == 11
    assert status["engine"]["retrieval_label"].startswith("Keyword retrieval") and "fictional" in status["demo_notice"]
    assert status["engine"]["semantic"]["how_to_enable"] == 'pip install "companybrain[semantic]"'
    options = employee_client.get("/api/meta/options").json()
    assert {"doc_types", "departments", "visibilities", "roles"} <= set(options)


def test_search_groups_and_explorer_filters(shared_app: Any) -> None:
    client = client_for(shared_app, EMPLOYEE)
    hits = client.get("/api/search", params={"q": "Helvetia"}).json()
    groups = {g["type"]: g for g in hits["groups"]}
    assert {"supplier", "document", "decision"} <= set(groups) and hits["total"] >= 4
    assert groups["supplier"]["items"][0]["title"] == "Helvetia Components AG"
    assert all(item["url"].startswith("/") and item["title"] for g in hits["groups"] for item in g["items"])
    assert not leaks(hits)
    assert client.get("/api/search", params={"q": ""}).json()["total"] == 0
    explorer = client.get("/api/explorer", params={"types": "document", "department": "HR", "page_size": 50}).json()
    assert explorer["total"] >= 4 and {i["type"] for i in explorer["items"]} == {"document"}
    assert all(i["department"] == "HR" for i in explorer["items"])
    assert set(explorer["facets"]) == {"type", "department", "source"}
    everything = client.get("/api/explorer", params={"page_size": 5, "page": 2}).json()
    assert len(everything["items"]) == 5 and everything["page"] == 2 and everything["total"] > 150
    types = {f["value"]: f["count"] for f in everything["facets"]["type"]}
    assert types["document"] == 31 and types["person"] == 30 and sum(types.values()) == everything["total"]
    assert not leaks(client.get("/api/explorer", params={"page_size": 100}).json())
    found = client.get("/api/explorer", params={"q": "lessons learned SAP", "types": "document"}).json()
    assert found["items"][0]["id"] == "doc_sap_procurement_lessons_learned"


# ---------------------------------------------------------------------------------------------- memory
def test_memory_create_edit_archive_and_history(brain: Brain) -> None:
    employee = client_for(brain, EMPLOYEE)
    created = employee.post("/api/memories", json={
        "title": "Rev C needs the new bootloader", "description": "Boards from Rev C onwards only start with "
        "bootloader 2.3 or later.", "category": "lesson_learned", "project_ids": ["prj_alpha"],
        "employee_ids": ["emp_katarzyna_nowak"], "document_ids": ["doc_project_alpha_status_report"]})
    assert created.status_code == 201
    memory = created.json()
    assert memory["origin"] == "user" and memory["created_by"]["name"] == "Tom Becker" and memory["can_edit"]
    assert memory["department"] == "Engineering" and memory["date"] == "2026-03-18" and memory["confidence"] == "medium"
    assert memory["sources"][0]["title"] == "Project Alpha Status Report" and memory["projects"][0]["id"] == "prj_alpha"
    edited = employee.patch(f"/api/memories/{memory['id']}", json={"confidence": "high",
                                                                    "description": "Rev C boards need bootloader "
                                                                    "2.3 or later."}).json()
    assert edited["confidence"] == "high" and edited["last_updated"] >= memory["last_updated"]
    assert employee.post(f"/api/memories/{memory['id']}/archive").json()["archived"] is True
    listed = employee.get("/api/memories", params={"q": "bootloader"}).json()
    assert listed["total"] == 0 and listed["archived_count"] == 1
    assert employee.get("/api/memories", params={"q": "bootloader", "archived": True}).json()["total"] == 1
    assert employee.post(f"/api/memories/{memory['id']}/restore").json()["archived"] is False
    history = employee.get(f"/api/memories/{memory['id']}/history").json()
    assert [h["action"] for h in history] == ["restored", "archived", "edited", "created"]
    assert history[2]["before"]["confidence"] == "medium" and history[2]["after"]["confidence"] == "high"
    assert history[0]["changed_by"]["name"] == "Tom Becker"
    # The memory is found by search and used by answers.
    assert any(i["id"] == memory["id"] for g in employee.get("/api/search", params={"q": "bootloader"}).json()["groups"]
               for i in g["items"])
    # Validation and permissions.
    assert employee.post("/api/memories", json={"title": "x", "document_ids": ["doc_board_update_deck"]}
                         ).status_code == 422, "a memory cannot point at a document its author cannot open"
    assert employee.post("/api/memories", json={"title": "x", "employee_ids": ["emp_nobody"]}).status_code == 422
    assert employee.patch("/api/memories/mem_01", json={"title": "Changed"}).status_code == 403
    assert employee.post("/api/memories/mem_01/archive").status_code == 403
    assert employee.get("/api/memories/mem_missing").status_code == 404
    other = client_for(brain, "emp_alessandro_russo")  # Engineering manager: may edit the department's memories
    assert other.patch(f"/api/memories/{memory['id']}", json={"title": "Rev C needs bootloader 2.3"}).status_code == 200
    actions = [r["action"] for r in brain.store.all("SELECT action FROM audit_log WHERE target_id = ?",
                                                    (memory["id"],))]
    assert actions.count("memory.update") == 2 and {"memory.create", "memory.archive", "memory.restore"} <= set(actions)


def test_memory_list_filters_and_inherited_access(shared_app: Any) -> None:
    admin = client_for(shared_app, ADMIN).get("/api/memories").json()
    employee_client = client_for(shared_app, EMPLOYEE)
    employee = employee_client.get("/api/memories").json()
    assert admin["total"] == 21 and employee["total"] == 20 and not leaks(employee)
    assert {m["category"] for m in admin["items"]} >= {"decision", "lesson_learned", "meeting_outcome", "policy",
                                                       "project_history"}
    assert sum(c["count"] for c in admin["categories"]) == 21
    decisions = employee_client.get("/api/memories", params={"category": "decision"}).json()
    assert decisions["items"] and all(m["category"] == "decision" for m in decisions["items"])
    finance = employee_client.get("/api/memories", params={"department": "Procurement"}).json()
    assert all(m["department"] == "Procurement" for m in finance["items"])
    found = employee_client.get("/api/memories", params={"q": "Helvetia Baltic"}).json()
    assert found["items"][0]["title"] == "Why Helvetia was chosen over Baltic for sensor PCBs"


# ---------------------------------------------------------------------------------------------- administration
def test_users_roles_and_the_last_administrator(brain: Brain, client: TestClient) -> None:
    users = client.get("/api/admin/users").json()
    assert len(users["items"]) == 30 and len(users["roles"]) == 4 and len(users["departments"]) == 6
    changed = client.patch(f"/api/admin/users/{EMPLOYEE}", json={"role": "manager"}).json()
    assert changed["role"] == "manager" and changed["role_label"] == "Manager"
    assert client_for(brain, EMPLOYEE).get("/api/auth/me").json()["user"]["role"] == "manager"
    assert client.patch(f"/api/admin/users/{EMPLOYEE}", json={"role": "emperor"}).status_code == 422
    assert client.patch(f"/api/admin/users/{EMPLOYEE}", json={"department": "Astrology"}).status_code == 422
    assert client.patch("/api/admin/users/emp_nobody", json={"role": "manager"}).status_code == 404
    last = client.patch(f"/api/admin/users/{ADMIN}", json={"role": "employee"})
    assert last.status_code == 409 and last.json()["error"]["code"] == "last_administrator"
    entry = client.get("/api/admin/audit", params={"action": "permission.user_changed"}).json()["items"][0]
    assert entry["detail"]["before"] == {"role": "employee"} and entry["detail"]["after"] == {"role": "manager"}
    assert entry["actor_name"] == "Marco Bellini" and entry["target_id"] == EMPLOYEE


def test_access_policies_apply_to_new_uploads(brain: Brain, client: TestClient) -> None:
    policies = client.get("/api/admin/access-policies").json()
    assert [level["visibility"] for level in policies["levels"]] == ["company", "department", "restricted",
                                                                     "confidential"]
    assert sum(level["documents"] for level in policies["levels"]) == 40 and len(policies["rules"]) == 4
    contract = next(p for p in policies["default_policies"] if p["doc_type"] == "contract")
    assert contract["visibility"] == "department" and contract["departments"] == ["Procurement", "Finance"]
    updated = client.put("/api/admin/access-policies/procedure", json={"visibility": "department",
                                                                        "departments": ["Finance"]}).json()
    procedure = next(p for p in updated["default_policies"] if p["doc_type"] == "procedure")
    assert procedure == {"doc_type": "procedure", "doc_type_label": procedure["doc_type_label"],
                         "visibility": "department", "departments": ["Finance"], "is_default": False}
    assert client.put("/api/admin/access-policies/poem", json={"visibility": "company"}).status_code == 422
    assert client.put("/api/admin/access-policies/procedure", json={"visibility": "secret"}).status_code == 422
    result = upload(client, "invoice-approval-procedure.txt", b"# Invoice Approval Procedure\n\nThis procedure "
                    b"describes the steps of invoice approval. Step 1: the accounts payable clerk checks the "
                    b"invoice against the purchase order. Step 2: the cost centre owner approves it.\n")
    doc = client.get(f"/api/documents/{result['document_id']}").json()
    assert doc["doc_type"] == "procedure" and doc["visibility"] == "department"
    assert doc["access"]["departments"] == ["Finance"] and doc["access"]["method"] == "policy for procedure"
    assert client_for(brain, EMPLOYEE).get(f"/api/documents/{doc['id']}").status_code == 404
    # The owner can change the access afterwards; the change is audited and takes effect in retrieval at once.
    changed = client.put(f"/api/documents/{doc['id']}/access", json={"visibility": "company"}).json()
    assert changed["visibility"] == "company"
    assert client_for(brain, EMPLOYEE).get(f"/api/documents/{doc['id']}").status_code == 200
    entry = client.get("/api/admin/audit", params={"action": "document.access_changed"}).json()["items"][0]
    assert entry["detail"]["before"]["visibility"] == "department"
    assert entry["detail"]["after"]["visibility"] == "company"


def test_audit_log_filters_export_and_append_only(brain: Brain, client: TestClient) -> None:
    client.post("/api/ask", json={"question": "What is our current remote working policy?"})
    client.get("/api/documents/doc_expense_policy")
    client_for(brain, EMPLOYEE).get("/api/documents/doc_board_update_deck")
    log = client.get("/api/admin/audit").json()
    assert {"auth.sign_in", "ask.query", "document.view"} <= set(log["actions"])
    entry = next(e for e in log["items"] if e["action"] == "ask.query")
    assert entry["actor_id"] == ADMIN and entry["actor_role"] == "administrator" and entry["outcome"] == "ok"
    assert entry["detail"]["question"].startswith("What is our current remote") and entry["at"]
    assert entry["via"] == "session" and entry["detail"]["cited_documents"] == ["doc_remote_working_policy_v2"]
    denied = client.get("/api/admin/audit", params={"outcome": "denied"}).json()["items"]
    assert denied and denied[0]["actor_id"] == EMPLOYEE and denied[0]["target_id"] == "doc_board_update_deck"
    by_actor = client.get("/api/admin/audit", params={"actor_id": EMPLOYEE}).json()
    assert by_actor["total"] >= 2 and all(e["actor_id"] == EMPLOYEE for e in by_actor["items"])
    assert client.get("/api/admin/audit", params={"q": "remote working"}).json()["total"] >= 1
    assert len(client.get("/api/admin/audit", params={"limit": 2}).json()["items"]) == 2
    export = client.get("/api/admin/audit/export")
    assert export.headers["content-type"].startswith("text/csv") and "attachment" in export.headers[
        "content-disposition"]
    rows = list(csv.DictReader(io.StringIO(export.text)))
    assert rows and list(rows[0]) == ["id", "at", "actor", "role", "via", "action", "target_type", "target_id",
                                      "outcome", "detail"]
    assert client.get("/api/admin/audit", params={"action": "audit.export"}).json()["total"] == 1
    # The table refuses UPDATE and DELETE (database triggers).
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        brain.store.run("UPDATE audit_log SET outcome = 'ok' WHERE outcome = 'denied'")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        brain.store.run("DELETE FROM audit_log")
    assert client_for(brain, EMPLOYEE).get("/api/admin/audit/export").status_code == 403


def test_reindex_and_reset_demo(brain: Brain, client: TestClient) -> None:
    upload(client, "note.txt", b"# Temporary note\n\nThis temporary note about the canteen menu is uploaded and "
           b"then removed again by resetting the demonstration data of the company.\n")
    client.post("/api/data-sources/slack/simulate")
    chunks = brain.store.scalar("SELECT COUNT(*) FROM chunks")
    response = client.post("/api/admin/reindex")
    assert response.status_code == 202
    body = response.json()
    assert body["documents"] == body["jobs"] == 41 and body["engine"] == "keyword"
    assert brain.store.scalar("SELECT COUNT(*) FROM processing_jobs WHERE kind = 'reindex' AND status = 'done'") == 41
    assert brain.store.scalar("SELECT COUNT(*) FROM chunks") == chunks
    answer = client.post("/api/ask", json={"question": "Who is responsible for the European expansion project?"}).json()
    assert "Sara Lindholm" in answer["answer"]
    audit_rows = brain.store.scalar("SELECT COUNT(*) FROM audit_log")

    reset = client.post("/api/admin/reset-demo").json()
    assert reset["reset"] is True and reset["documents"] == 40 and reset["reference_date"] == "2026-03-18"
    assert brain.store.scalar("SELECT COUNT(*) FROM documents") == 40
    assert brain.store.scalar("SELECT COUNT(*) FROM documents WHERE title = 'Temporary note'") == 0
    assert client.get("/api/data-sources/slack").json()["status"] == "not_connected"
    assert brain.store.scalar("SELECT COUNT(*) FROM audit_log") > audit_rows, "the audit log survives a reset"
    assert client.get("/api/auth/me").status_code == 200, "the session survives a reset"
    assert client.get("/api/graph").json()["stats"]["nodes"] == 144
    assert client_for(brain, EMPLOYEE).post("/api/admin/reset-demo").status_code == 403
    assert client_for(brain, EMPLOYEE).post("/api/admin/reindex").status_code == 403


def test_companies_can_be_created_and_switched(brain: Brain, client: TestClient) -> None:
    created = client.post("/api/companies", json={"name": "Acme Robotics"})
    assert created.status_code == 201 and created.json()["role"] == "administrator"
    assert client.post("/api/companies", json={"name": "acme robotics"}).status_code == 422
    listed = client.get("/api/companies").json()
    assert [c["name"] for c in listed] == ["NovaTech Solutions", "Acme Robotics"] and listed[0]["active"]
    me = client.post("/api/companies/switch", json={"company_id": created.json()["id"]}).json()
    assert me["company"]["name"] == "Acme Robotics" and me["user"]["role"] == "administrator"
    assert client.get("/api/home").json()["counters"]["indexed_documents"] == 0
    assert client.post("/api/admin/reset-demo").status_code == 409
    back = client.post("/api/companies/switch", json={"company_id": COMPANY}).json()
    assert back["company"]["id"] == COMPANY
    stranger = client_for(brain, EMPLOYEE)
    assert stranger.post("/api/companies/switch", json={"company_id": created.json()["id"]}).status_code == 404
    assert [c["id"] for c in stranger.get("/api/companies").json()] == [COMPANY]


# ---------------------------------------------------------------------------------------------- external API
def test_api_tokens_are_shown_once_stored_hashed_and_can_be_revoked(brain: Brain, client: TestClient) -> None:
    created = client.post("/api/admin/tokens", json={"name": "EnterpriseOS"})
    assert created.status_code == 201
    token = created.json()
    secret = token["token"]
    assert secret.startswith("cb_") and len(secret) >= 40 and token["prefix"] == secret[:10] and token["active"]
    row = brain.store.one("SELECT * FROM api_tokens WHERE id = ?", (token["id"],))
    assert row["token_hash"] == hash_token(secret) and secret not in json.dumps(row)
    listed = client.get("/api/admin/tokens").json()
    assert listed[0]["id"] == token["id"] and "token" not in listed[0] and listed[0]["last_used_at"] is None
    assert secret not in client.get("/api/admin/audit").text

    outside = TestClient(client.app, base_url=BASE_URL)  # no session cookie: only the bearer token
    health = outside.get("/api/v1/health").json()
    assert health == {"status": "ok", "version": __version__, "engine": {
        "retrieval": "keyword", "retrieval_label": health["engine"]["retrieval_label"], "answer": "extractive",
        "answer_label": "Extractive answer: no language model connected"}}
    question = {"question": "What is our current remote working policy?",
                "on_behalf_of": "tom.becker@novatech.example"}
    for headers in ({}, {"Authorization": "Bearer cb_wrong"}, {"Authorization": secret},
                    {"Authorization": f"Basic {secret}"}):
        response = outside.post("/api/v1/ask", json=question, headers=headers)
        assert response.status_code == 401 and response.json()["error"]["code"] == "unauthenticated"
    answer = outside.post("/api/v1/ask", json=question, headers={"Authorization": f"Bearer {secret}"})
    assert answer.status_code == 200
    body = answer.json()
    assert "up to 3 remote days per week" in body["answer"] and body["citations"][0]["url"].startswith("/documents/")
    assert body["on_behalf_of"] == {"email": "tom.becker@novatech.example", "known_user": True, "role": "employee",
                                    "scope": "this user's permissions"}
    assert body["conversation_id"] is None and body["engine"]["answer"] == "extractive"
    assert brain.store.scalar("SELECT COUNT(*) FROM conversations") == 0, "API questions are not stored as chats"
    assert client.get("/api/admin/tokens").json()[0]["last_used_at"] is not None
    entries = client.get("/api/admin/audit", params={"action": "api.ask"}).json()["items"]
    assert entries[0]["via"] == "api_token" and entries[0]["detail"]["token"] == "EnterpriseOS"
    assert entries[0]["detail"]["on_behalf_of"] == "tom.becker@novatech.example"
    assert sum(1 for e in entries if e["outcome"] == "denied") == 4

    revoked = client.delete(f"/api/admin/tokens/{token['id']}").json()
    assert revoked["active"] is False and revoked["revoked_at"]
    assert outside.post("/api/v1/ask", json=question, headers={"Authorization": f"Bearer {secret}"}).status_code == 401
    assert client_for(brain, EMPLOYEE).post("/api/admin/tokens", json={"name": "x"}).status_code == 403
    assert client.post("/api/admin/tokens", json={"name": "  "}).status_code == 422


def test_external_api_uses_the_permissions_of_the_named_user(brain: Brain, client: TestClient) -> None:
    secret = client.post("/api/admin/tokens", json={"name": "EnterpriseOS"}).json()["token"]
    outside = TestClient(client.app, base_url=BASE_URL)
    headers = {"Authorization": f"Bearer {secret}"}
    question = "What provision is proposed for the Alpine receivables?"

    def ask_as(email: str) -> dict[str, Any]:
        response = outside.post("/api/v1/ask", json={"question": question, "on_behalf_of": email}, headers=headers)
        assert response.status_code == 200, response.text
        return response.json()

    cfo = ask_as("sofia.ricci@novatech.example")
    assert "46,000" in cfo["answer"] and cfo["on_behalf_of"]["known_user"]
    for email in ("tom.becker@novatech.example", "someone@elsewhere.example", ""):
        body = ask_as(email)
        assert body["abstained"] and not leaks({k: v for k, v in body.items() if k != "on_behalf_of"}), email
    unknown = ask_as("someone@elsewhere.example")
    assert unknown["on_behalf_of"] == {"email": "someone@elsewhere.example", "known_user": False, "role": "external",
                                       "scope": "company-wide documents only"}
    public = outside.post("/api/v1/ask", json={"question": "What is our current remote working policy?",
                                               "on_behalf_of": "someone@elsewhere.example"}, headers=headers).json()
    assert "3 remote days" in public["answer"], "an unknown e-mail still gets company-wide documents"
    # Without on_behalf_of the least-privileged scope applies, never the token owner's.
    nobody = outside.post("/api/v1/ask", json={"question": question}, headers=headers).json()
    assert nobody["abstained"] and nobody["on_behalf_of"]["scope"] == "company-wide documents only"
    assert outside.post("/api/v1/ask", json={"on_behalf_of": "x@y.example"}, headers=headers).status_code == 422
    assert outside.get("/api/documents", headers=headers).status_code == 401, "a token opens /api/v1 only"


# ---------------------------------------------------------------------------------------------- conversations
def test_conversations_are_private_and_can_be_deleted(brain: Brain) -> None:
    employee = client_for(brain, EMPLOYEE)
    first = employee.post("/api/ask", json={
        "question": "What is causing the delay of the Alpine Retail Rollout?"}).json()
    second = employee.post("/api/ask", json={"question": "Have we faced this problem before?",
                                             "conversation_id": first["conversation_id"]}).json()
    assert second["conversation_id"] == first["conversation_id"] and second["trace"]["understanding"][
        "used_previous_turn"]
    listed = employee.get("/api/conversations").json()
    assert len(listed) == 1 and listed[0]["title"].startswith("What is causing the delay")
    assert listed[0]["questions"] == 2
    detail = employee.get(f"/api/conversations/{first['conversation_id']}").json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant", "user", "assistant"]
    assert detail["messages"][1]["answer"]["citations"] == first["citations"]
    other = client_for(brain, ADMIN)
    assert other.get(f"/api/conversations/{first['conversation_id']}").status_code == 404
    assert other.get("/api/conversations").json() == []
    assert other.post("/api/ask", json={"question": "And then?", "conversation_id": first["conversation_id"]}
                      ).status_code == 404
    assert employee.delete(f"/api/conversations/{first['conversation_id']}").json() == {"ok": True}
    assert employee.get("/api/conversations").json() == []
    suggestions = employee.get("/api/ask/suggestions").json()
    assert len(suggestions["questions"]) >= 10 and "Why did we choose Supplier A instead of Supplier B?" in suggestions[
        "questions"]


def test_people_expertise_and_profiles(shared_app: Any) -> None:
    client = client_for(shared_app, EMPLOYEE)
    people = client.get("/api/people").json()
    assert people["total"] == 30 and len(people["departments"]) == 6
    assert len(client.get("/api/people", params={"department": "Finance"}).json()["items"]) == 4
    found = client.get("/api/people/expertise", params={"q": "SAP procurement implementation"}).json()
    top = found["results"][0]
    assert top["person"]["name"] == "Stefan Novak" and top["score"] > found["results"][1]["score"] > 0
    assert top["evidence_count"] == len(top["evidence"]) >= 3
    assert "Documented evidence only" in found["method"]
    assert "No personal characteristics are inferred" in found["method"]
    assert client.get("/api/people/expertise", params={"q": "zzzz qqqq"}).json()["results"] == []
    profile = client.get("/api/people/emp_stefan_novak").json()
    assert profile["manager"]["name"] == "Luca Ferraro" and profile["department"] == "Procurement"
    assert any(p["name"] == "SAP Procurement Implementation" and p["role"] == "Project lead"
               for p in profile["projects"])
    assert any(d["title"] == "SAP Procurement Implementation - Lessons Learned" for d in profile["documents"])
    assert not leaks(profile), "a profile lists only documents the viewer can open"
    assert client.get("/api/people/emp_nobody").status_code == 404
    def keys(value: Any) -> set[str]:
        if isinstance(value, dict):
            return set(value) | {k for v in value.values() for k in keys(v)}
        return {k for v in value for k in keys(v)} if isinstance(value, list) else set()

    assert not keys(profile) & {"salary", "age", "gender", "nationality", "performance", "rating", "personality"}


def test_projects_suppliers_and_customers(shared_app: Any) -> None:
    client = client_for(shared_app, EMPLOYEE)
    projects = client.get("/api/projects").json()
    assert projects["total"] == 10
    alpha = client.get("/api/projects/prj_alpha").json()
    assert alpha["lead"]["name"] == "Emma Lindqvist" and alpha["sponsor"]["name"] == "Priya Nair"
    assert {s["name"] for s in alpha["suppliers"]} >= {"Helvetia Components AG"}
    assert {d["title"] for d in alpha["documents"]} >= {"Project Alpha Charter", "Project Alpha Status Report"}
    assert alpha["decisions"] and alpha["meetings"] and alpha["members"] and alpha["timeline"]
    assert alpha["counts"] == {"documents": len(alpha["documents"]), "meetings": 3, "decisions": 3}
    suppliers = client.get("/api/suppliers").json()
    assert len(suppliers) == 10
    assert next(s for s in suppliers if s["id"] == "sup_helvetia")["projects"] == [{"id": "prj_alpha",
                                                                                   "name": "Project Alpha"}]
    helvetia = client.get("/api/suppliers/sup_helvetia").json()
    assert helvetia["contracts"] == [] and not leaks(helvetia), "the contract is not visible to an employee"
    buyer = client_for(shared_app, "emp_stefan_novak").get("/api/suppliers/sup_helvetia").json()
    assert buyer["contracts"][0]["payment_terms"] == "Net 45" and buyer["contracts"][0]["id"] == "ctr_helvetia_msa"
    customers = client.get("/api/customers").json()
    assert len(customers) == 14 and customers[0]["name"] == "Alpine Retail Group"
    assert customers[0]["revenue_share"] == pytest.approx(0.18)
    assert customers[0]["projects"] == [{"id": "prj_alpine_rollout", "name": "Alpine Retail Rollout"}]
    assert client.get("/api/customers/cus_alpine").json()["projects"][0]["name"] == "Alpine Retail Rollout"
    assert len(client.get("/api/processes").json()) == 7
    assert client.get("/api/projects/prj_missing").status_code == 404


def test_settings_and_environment_are_read_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from companybrain.config import Settings

    monkeypatch.setenv("COMPANYBRAIN_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("COMPANYBRAIN_TODAY", "2026-03-18")
    monkeypatch.setenv("COMPANYBRAIN_RETRIEVAL", "keyword")
    settings = Settings.from_env()
    assert settings.home == tmp_path / "data" and settings.port == 8810 and settings.host == "127.0.0.1"
    assert settings.today.isoformat() == "2026-03-18" and settings.retrieval == "keyword"
    assert settings.db_path.parent == settings.home and settings.max_upload_mb == 25


def test_api_reference_lists_every_route(shared_app: Any) -> None:
    """docs/API.md is generated from the schema; this fails when a route was added without regenerating it."""
    from .conftest import REPO

    text = (REPO / "docs" / "API.md").read_text(encoding="utf-8")
    spec = shared_app.openapi()
    operations = [(method.upper(), path) for path, item in spec["paths"].items() for method in item]
    assert len(operations) == 100
    missing = [f"{method} {path}" for method, path in operations if f"#### `{method} {path}`" not in text]
    assert missing == [], "run: python scripts/build_api_doc.py"
    assert text.count("- **Access:**") == len(operations)
