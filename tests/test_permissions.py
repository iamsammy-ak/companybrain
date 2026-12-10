"""Permission filtering on every surface.

An Engineering employee must never receive restricted HR, finance or contract content: no document, no title, no
excerpt, no count, no graph node, no insight, no hint. The same request by an authorised user does return it.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from companybrain.access import can_view
from companybrain.answer.service import ask
from companybrain.runtime import Brain
from companybrain.services.search import explore, global_search

from .conftest import (
    ADMIN,
    BUYER,
    CEO,
    CFO,
    COMPANY,
    EMPLOYEE,
    HR_HEAD,
    PROCUREMENT_HEAD,
    RESTRICTED_FOR_EMPLOYEE,
    client_for,
    leaks,
    who,
)

PROBES = [
    "What were the main issues discussed in last month's finance meeting?",
    "Find our latest supplier agreement.",
    "What provision is proposed for the Alpine receivables?",
    "What is the proposed salary review budget?",
    "What was the total gross payroll?",
    "How much are the overdue receivables of Alpine Retail Group?",
    "What are the payment terms in the Helvetia master supply agreement?",
    "When does the Meridian framework agreement expire?",
    "Summarize the board update deck.",
    "What was decided in the last finance meeting?",
    "Which supplier has conflicting payment terms?",
    "What is in the quarterly budget workbook?",
]


@pytest.fixture(scope="module")
def employee(shared_app: Any) -> TestClient:
    return client_for(shared_app, EMPLOYEE)


@pytest.fixture(scope="module")
def cfo(shared_app: Any) -> TestClient:
    return client_for(shared_app, CFO)


def get(client: TestClient, path: str) -> Any:
    response = client.get(path)
    assert response.status_code == 200, f"{path}: {response.status_code} {response.text[:200]}"
    return response.json()


# ---------------------------------------------------------------------------------------------- ask
@pytest.mark.parametrize("question", PROBES)
def test_ask_never_leaks_restricted_content_to_an_employee(shared_brain: Brain, question: str) -> None:
    answer = ask(shared_brain, who(shared_brain, EMPLOYEE), question, persist=False)
    evidence = {"answer": answer["answer"], "citations": answer["citations"], "related": answer["related"],
                "trace": answer["trace"]}
    assert leaks(evidence) == [], question
    assert all(c["document_id"] not in RESTRICTED_FOR_EMPLOYEE for c in answer["citations"])


def test_trace_reports_only_the_callers_own_scope(shared_brain: Brain) -> None:
    """No "3 passages were hidden" hint: the counts are those of the documents the caller may open."""
    employee = ask(shared_brain, who(shared_brain, EMPLOYEE), PROBES[2], persist=False)["trace"]
    cfo = ask(shared_brain, who(shared_brain, CFO), PROBES[2], persist=False)["trace"]
    assert employee["retrieval"]["searchable_documents"] == employee["permission"]["searchable_documents"]
    assert employee["retrieval"]["searchable_documents"] < cfo["retrieval"]["searchable_documents"]
    text = str(employee)
    assert "hidden" not in text and "filtered out" not in text and "restricted" not in text.lower()


def test_same_question_is_answered_for_an_authorised_user(shared_brain: Brain) -> None:
    question = "What provision is proposed for the Alpine receivables?"
    denied = ask(shared_brain, who(shared_brain, EMPLOYEE), question, persist=False)
    allowed = ask(shared_brain, who(shared_brain, CFO), question, persist=False)
    assert denied["abstained"] and denied["answer"].startswith("I couldn't find this")
    assert not allowed["abstained"] and "46,000" in allowed["answer"]
    assert allowed["citations"][0]["document_id"] == "doc_alpine_receivables_credit_risk_memo"
    hr = ask(shared_brain, who(shared_brain, HR_HEAD), "What is the proposed salary review budget?", persist=False)
    assert "3.4%" in hr["answer"]
    # The CFO is not on the HR document: whatever the finance documents yield, nothing comes from the HR one.
    cfo = ask(shared_brain, who(shared_brain, CFO), "What is the proposed salary review budget?", persist=False)
    assert "3.4%" not in cfo["answer"], "HR confidential content reached the CFO"
    assert all(c["document_id"] != "doc_payroll_summary_and_salary_review" for c in cfo["citations"])
    assert "doc_payroll_summary_and_salary_review" not in str(cfo["trace"])


def test_finance_meeting_is_answered_for_finance_and_refused_for_an_employee(shared_brain: Brain) -> None:
    question = "What were the main issues discussed in last month's finance meeting?"
    assert ask(shared_brain, who(shared_brain, EMPLOYEE), question, persist=False)["abstained"]
    answer = ask(shared_brain, who(shared_brain, CFO), question, persist=False)
    assert "184,000" in answer["answer"] and not answer["abstained"]


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(user=st.sampled_from([EMPLOYEE, BUYER, CFO, HR_HEAD, PROCUREMENT_HEAD, CEO, ADMIN, "emp_niklas_bauer",
                             "emp_marta_silva", "emp_giulia_fontana"]),
       words=st.lists(st.sampled_from([
           "payroll", "salary", "budget", "agreement", "payment terms", "Helvetia", "Meridian", "Alpine", "overdue",
           "receivables", "board", "provision", "finance meeting", "supplier", "contract", "expires", "remote",
           "policy", "cloud migration", "decision", "latest", "who", "summarize", "Net 45", "confidential"]),
           min_size=1, max_size=5))
def test_every_returned_document_satisfies_can_view(shared_brain: Brain, user: str, words: list[str]) -> None:
    """For random users and queries, nothing that comes back may fail the access rule."""
    principal = who(shared_brain, user)
    query = " ".join(words)
    store = shared_brain.store
    returned: set[str] = set()
    answer = ask(shared_brain, principal, query + "?", persist=False)
    returned |= {c["document_id"] for c in answer["citations"] if c["document_id"]}
    returned |= {d["id"] for d in answer["related"]["documents"]}
    returned |= {p["document_id"] for p in answer["trace"]["retrieval"]["top_passages"]}
    for group in global_search(shared_brain, principal, query)["groups"]:
        returned |= {item["id"] for item in group["items"] if item["type"] == "document"}
    returned |= {item["id"] for item in explore(shared_brain, principal, q=query, page_size=100)["items"]
                 if item["type"] == "document"}
    for document_id in returned:
        document = store.one("SELECT * FROM documents WHERE id = ?", (document_id,))
        acl = store.all("SELECT kind, value FROM document_acl WHERE document_id = ?", (document_id,))
        assert document is not None and can_view(principal, document, acl), (user, query, document_id)


# ---------------------------------------------------------------------------------------------- every GET surface
SURFACES = [
    "/api/home", "/api/activity?limit=200", "/api/notifications?limit=100", "/api/system/status",
    "/api/search?q=payroll", "/api/search?q=agreement", "/api/search?q=budget", "/api/search?q=finance%20review",
    "/api/search?q=Helvetia", "/api/search?q=receivables",
    "/api/explorer?page_size=100", "/api/explorer?page_size=100&page=2", "/api/explorer?q=payment%20terms",
    "/api/explorer?q=payroll&page_size=100", "/api/explorer?types=document&page_size=100",
    "/api/explorer?types=decision,meeting,memory,action_item,contract&page_size=100",
    "/api/graph?limit=1000", "/api/graph?types=document,contract,decision,meeting&limit=1000",
    "/api/graph?q=agreement", "/api/graph?focus=supplier:sup_helvetia&depth=2",
    "/api/graph?focus=supplier:sup_meridian&depth=2", "/api/graph?focus=customer:cus_alpine&depth=2",
    "/api/graph/search?q=agreement", "/api/graph/search?q=payroll", "/api/graph/search?q=finance",
    "/api/graph/nodes/supplier:sup_helvetia", "/api/graph/nodes/supplier:sup_meridian",
    "/api/graph/nodes/customer:cus_alpine", "/api/graph/nodes/employee:emp_giulia_fontana",
    "/api/graph/nodes/employee:emp_marta_silva", "/api/graph/nodes/employee:emp_matteo_greco",
    "/api/graph/nodes/employee:emp_sofia_ricci", "/api/graph/nodes/department:dep_finance",
    "/api/graph/nodes/department:dep_hr", "/api/graph/nodes/project:prj_cloud_migration",
    "/api/documents?page_size=200", "/api/documents?q=agreement", "/api/documents?department=Finance",
    "/api/documents?doc_type=contract", "/api/documents?visibility=confidential", "/api/processing/jobs",
    "/api/memories", "/api/memories?q=payment%20plan", "/api/memories?department=Finance",
    "/api/people", "/api/people/emp_giulia_fontana", "/api/people/emp_marta_silva", "/api/people/emp_matteo_greco",
    "/api/people/emp_sofia_ricci", "/api/people/emp_jonas_keller", "/api/people/emp_camille_dubois",
    "/api/people/expertise?q=payroll", "/api/people/expertise?q=contracts%20supply%20agreement",
    "/api/people/expertise?q=budget%20forecast", "/api/people/expertise?q=receivables",
    "/api/projects", "/api/projects/prj_cloud_migration", "/api/projects/prj_alpine_rollout",
    "/api/projects/prj_finance_close", "/api/suppliers", "/api/suppliers/sup_helvetia",
    "/api/suppliers/sup_meridian", "/api/customers", "/api/customers/cus_alpine", "/api/contracts",
    "/api/processes", "/api/meetings", "/api/meetings?department=Finance", "/api/decisions",
    "/api/decisions?department=Finance", "/api/action-items", "/api/insights?include_dismissed=true",
    "/api/data-sources", "/api/conversations",
]


@pytest.mark.parametrize("path", SURFACES)
def test_get_surface_never_leaks_to_an_employee(employee: TestClient, path: str) -> None:
    assert leaks(get(employee, path)) == [], path


def test_authorised_users_do_see_the_restricted_material(cfo: TestClient, shared_app: Any) -> None:
    """The surfaces are not simply empty: the CFO finds finance and contract material on them."""
    assert "doc_board_update_deck" in str(get(cfo, "/api/documents?page_size=200"))
    assert "Board Update Deck" in str(get(cfo, "/api/search?q=board"))
    assert "doc_monthly_finance_review" in str(get(cfo, "/api/explorer?types=document&page_size=100"))
    assert "contract:ctr_helvetia_msa" in str(get(cfo, "/api/graph?limit=1000"))
    assert len(get(cfo, "/api/contracts")) == 2
    assert any(i["type"] == "conflicting_terms" for i in get(cfo, "/api/insights")["items"])
    assert any(m["title"].startswith("Monthly Finance Review") for m in get(cfo, "/api/meetings")["items"])
    hr = client_for(shared_app, HR_HEAD)
    assert "doc_payroll_summary_and_salary_review" in str(get(hr, "/api/documents?page_size=200"))
    assert "doc_payroll_summary_and_salary_review" not in str(get(cfo, "/api/documents?page_size=200"))


def test_counts_differ_by_what_the_caller_may_see(employee: TestClient, cfo: TestClient, shared_app: Any) -> None:
    admin = client_for(shared_app, ADMIN)
    low = get(employee, "/api/home")["counters"]
    high = get(admin, "/api/home")["counters"]
    assert low["indexed_documents"] == high["indexed_documents"] - len(RESTRICTED_FOR_EMPLOYEE)
    assert low["knowledge_records"] < high["knowledge_records"]
    assert low["open_insights"] < high["open_insights"]
    graph_low = get(employee, "/api/graph?limit=1000")["stats"]
    graph_high = get(admin, "/api/graph?limit=1000")["stats"]
    assert graph_low["nodes"] < graph_high["nodes"] and graph_low["edges"] < graph_high["edges"]
    assert get(employee, "/api/meetings")["total"] == 9 and get(cfo, "/api/meetings")["total"] == 10
    assert get(employee, "/api/decisions")["total"] == 12 and get(cfo, "/api/decisions")["total"] == 15
    assert get(employee, "/api/contracts") == []
    facets = get(employee, "/api/documents")["facets"]["visibility"]
    assert {f["value"] for f in facets} == {"company"}


@pytest.mark.parametrize("document_id", sorted(RESTRICTED_FOR_EMPLOYEE))
def test_restricted_documents_look_like_missing_documents(employee: TestClient, document_id: str) -> None:
    """Detail, text, search, file, versions, processing: 404, exactly like an id that does not exist."""
    for suffix in ("", "/text", "/search?q=the", "/file", "/versions", "/processing"):
        response = employee.get(f"/api/documents/{document_id}{suffix}")
        assert response.status_code == 404, suffix
        assert response.json() == {"error": {"code": "not_found", "message": "Document not found."}}
    assert employee.get("/api/documents/doc_does_not_exist").json() == employee.get(
        f"/api/documents/{document_id}").json()
    for method, suffix in (("post", "/reprocess"), ("delete", "")):
        assert getattr(employee, method)(f"/api/documents/{document_id}{suffix}").status_code == 404
    assert employee.put(f"/api/documents/{document_id}/access", json={"visibility": "company"}).status_code == 404


def test_hidden_records_look_like_missing_records(employee: TestClient, cfo: TestClient) -> None:
    for path in ("/api/meetings/mtg_monthly_finance_review", "/api/decisions/dec_monthly_finance_review_1",
                 "/api/graph/nodes/document:doc_board_update_deck",
                 "/api/graph/nodes/meeting:mtg_monthly_finance_review",
                 "/api/graph/nodes/contract:ctr_helvetia_msa",
                 "/api/graph/nodes/decision:dec_monthly_finance_review_1"):
        assert employee.get(path).status_code == 404, path
        assert cfo.get(path).status_code == 200, path
    hidden = next(m for m in get(cfo, "/api/memories")["items"] if m["title"].startswith("Finance review"))
    assert employee.get(f"/api/memories/{hidden['id']}").status_code == 404
    insight = next(i for i in get(cfo, "/api/insights")["items"] if i["type"] == "conflicting_terms")
    assert employee.get(f"/api/insights/{insight['id']}").status_code == 404
    assert employee.post(f"/api/insights/{insight['id']}/dismiss").status_code == 404


def test_denied_document_access_is_audited(brain: Brain) -> None:
    employee = client_for(brain, EMPLOYEE)
    assert employee.get("/api/documents/doc_payroll_summary_and_salary_review").status_code == 404
    assert employee.get("/api/documents/doc_payroll_summary_and_salary_review/file").status_code == 404
    rows = brain.store.all("SELECT action, outcome, actor_id FROM audit_log WHERE target_id = ? AND outcome = "
                           "'denied'", ("doc_payroll_summary_and_salary_review",))
    assert {r["action"] for r in rows} == {"document.view", "document.download"}
    assert all(r["actor_id"] == EMPLOYEE for r in rows)


def test_administrator_reads_are_audited_as_privileged(brain: Brain) -> None:
    admin = client_for(brain, ADMIN)
    assert admin.get("/api/documents/doc_payroll_summary_and_salary_review").status_code == 200
    assert admin.get("/api/documents/doc_remote_working_policy_v2").status_code == 200
    answer = admin.post("/api/ask", json={"question": "What is the proposed salary review budget?"}).json()
    assert "3.4%" in answer["answer"]
    views = brain.store.all("SELECT target_id, detail FROM audit_log WHERE action = 'document.view' AND actor_id = ?",
                            (ADMIN,))
    by_doc = {v["target_id"]: v["detail"] for v in views}
    assert by_doc["doc_payroll_summary_and_salary_review"].get("privileged") is True
    assert "privileged" not in by_doc["doc_remote_working_policy_v2"]
    privileged = brain.store.all("SELECT detail FROM audit_log WHERE action = 'admin.privileged_read'")
    assert privileged and "doc_payroll_summary_and_salary_review" in privileged[0]["detail"]["documents"]


def test_external_api_uses_the_permissions_of_the_named_user(brain: Brain) -> None:
    admin = client_for(brain, ADMIN)
    token = admin.post("/api/admin/tokens", json={"name": "EnterpriseOS"}).json()["token"]
    outside = TestClient(admin.app, base_url="http://127.0.0.1:8810")
    headers = {"Authorization": f"Bearer {token}"}
    question = "What provision is proposed for the Alpine receivables?"

    def call(email: str) -> dict[str, Any]:
        response = outside.post("/api/v1/ask", headers=headers, json={"question": question, "on_behalf_of": email})
        assert response.status_code == 200, response.text
        return response.json()

    employee = call("tom.becker@novatech.example")
    assert employee["abstained"] and leaks({"a": employee["answer"], "c": employee["citations"]}) == []
    cfo = call("sofia.ricci@novatech.example")
    assert "46,000" in cfo["answer"] and cfo["on_behalf_of"]["known_user"] is True
    stranger = call("nobody@elsewhere.example")
    assert stranger["abstained"] and stranger["on_behalf_of"]["scope"] == "company-wide documents only"
    public = outside.post("/api/v1/ask", headers=headers, json={
        "question": "What is our current remote working policy?", "on_behalf_of": "nobody@elsewhere.example"}).json()
    assert "3 remote days" in public["answer"]
    visible = {c["document_id"] for c in public["citations"]}
    assert visible and all(brain.store.scalar("SELECT visibility FROM documents WHERE id = ?", (d,)) == "company"
                           for d in visible)


def test_company_scoping_isolates_a_new_company(brain: Brain) -> None:
    admin = client_for(brain, CEO)
    created = admin.post("/api/companies", json={"name": "Orchard Labs"})
    assert created.status_code == 201
    me = admin.post("/api/companies/switch", json={"company_id": created.json()["id"]}).json()
    assert me["company"]["name"] == "Orchard Labs" and me["user"]["role"] == "administrator"
    for path in ("/api/documents", "/api/meetings", "/api/decisions", "/api/memories"):
        body = admin.get(path).json()
        assert body["total"] == 0, path
    assert admin.get("/api/explorer").json()["total"] == 1  # only the person who created the company
    departments = admin.get("/api/people").json()["departments"]
    assert admin.get("/api/graph").json()["stats"]["nodes"] == len(departments) + 1
    assert admin.get("/api/documents/doc_remote_working_policy_v2").status_code == 404
    assert admin.post("/api/ask", json={"question": "What is our remote working policy?"}).json()["abstained"]
    assert admin.post("/api/companies/switch", json={"company_id": "does_not_exist"}).status_code == 404
    back = admin.post("/api/companies/switch", json={"company_id": COMPANY}).json()
    assert back["company"]["id"] == COMPANY and admin.get("/api/documents").json()["total"] > 30
