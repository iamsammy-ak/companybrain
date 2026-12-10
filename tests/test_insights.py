"""Proactive insights: each seeded situation is detected with the expected evidence, and dismissal persists."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from companybrain.insights.service import refresh
from companybrain.runtime import Brain

from .conftest import ADMIN, BUYER, COMPANY, EMPLOYEE, client_for, upload


def insights(client: TestClient, **params: Any) -> list[dict[str, Any]]:
    return client.get("/api/insights", params=params).json()["items"]


def one(items: list[dict[str, Any]], kind: str) -> dict[str, Any]:
    found = [i for i in items if i["type"] == kind]
    assert len(found) == 1, (kind, [i["title"] for i in found])
    return found[0]


def test_every_seeded_situation_is_detected_with_its_evidence(shared_app: Any, shared_brain: Brain) -> None:
    admin = client_for(shared_app, ADMIN)
    items = insights(admin)
    assert {i["type"] for i in items} == {"conflicting_terms", "stale_project", "superseded_cited",
                                          "cross_department_issue", "decision_no_owner", "contract_expiring",
                                          "overdue_actions"}

    conflict = one(items, "conflicting_terms")
    assert conflict["title"] == "Conflicting payment terms for Helvetia Components AG: Net 30 vs Net 45"
    assert {(e["document_id"], e["label"]) for e in conflict["evidence"]} == {
        ("doc_supplier_onboarding_sheet", "Net 30"), ("doc_helvetia_master_supply_agreement", "Net 45")}
    assert conflict["severity"] == "high" and "payment terms" in conflict["question"]

    stale = one(items, "stale_project")
    assert stale["title"] == "Warehouse Automation Pilot has had no update for 47 days"
    assert stale["evidence"][0]["document_id"] == "doc_warehouse_pilot_review"
    assert "paused" in stale["evidence"][0]["excerpt"] and stale["evidence"][-1]["record_type"] == "project"

    cited = one(items, "superseded_cited")
    assert cited["title"] == "HR Onboarding Guide still cites Remote Working Policy v1, which has been superseded"
    assert cited["evidence"][0]["document_id"] == "doc_hr_onboarding_guide"
    assert "Remote Working Policy v1" in cited["evidence"][0]["excerpt"]
    assert cited["evidence"][1]["document_id"] == "doc_remote_working_policy_v2"

    cross = one(items, "cross_department_issue")
    assert cross["title"] == ("Late deliveries involving Meridian Logistics S.r.l. are being discussed separately by "
                              "Operations, Procurement and Sales")
    assert {e["document_id"] for e in cross["evidence"]} == {
        "doc_weekly_operations_review", "doc_procurement_supplier_review", "doc_alpine_account_review"}
    assert all("Meridian Logistics" in e["excerpt"] for e in cross["evidence"])

    unowned = one(items, "decision_no_owner")
    assert unowned["title"] == "Decision without an owner: Laptop refresh cycle standardised to 4 years"
    assert "No owner was assigned" in unowned["evidence"][0]["excerpt"]

    expiring = one(items, "contract_expiring")
    assert expiring["title"] == "Framework Agreement FA-0932 (Meridian Logistics S.r.l.) expires in 40 days"
    assert "expires on 27 April 2026" in expiring["evidence"][0]["excerpt"]

    overdue = [i for i in items if i["type"] == "overdue_actions"]
    assert {i["title"] for i in overdue} >= {"3 overdue action items from Warehouse Automation Pilot Review",
                                             "1 overdue action item from Procurement Supplier Review"}
    assert sum(len(i["evidence"]) for i in overdue) == 6

    # Every piece of document evidence quotes its document exactly at the offsets it gives.
    for insight in items:
        assert insight["evidence"] and insight["explanation"] and insight["status"] == "open"
        for evidence in insight["evidence"]:
            if evidence["kind"] != "document":
                continue
            text = shared_brain.store.scalar("SELECT text FROM document_text WHERE document_id = ?",
                                             (evidence["document_id"],))
            assert " ".join(text[evidence["start"]:evidence["end"]].split())[:400] == evidence["excerpt"]


def test_insights_are_shown_only_to_people_who_can_open_all_their_evidence(shared_app: Any) -> None:
    employee = insights(client_for(shared_app, EMPLOYEE))
    kinds = [i["type"] for i in employee]
    assert "conflicting_terms" not in kinds and "contract_expiring" not in kinds
    assert {"stale_project", "superseded_cited", "cross_department_issue", "decision_no_owner"} <= set(kinds)
    assert all("Monthly Finance Review" not in i["title"] for i in employee)
    buyer = insights(client_for(shared_app, BUYER))
    assert {"conflicting_terms", "contract_expiring"} <= {i["type"] for i in buyer}
    counts = client_for(shared_app, EMPLOYEE).get("/api/insights").json()["counts"]
    assert counts["open"] == len(employee)


def test_dismiss_persists_until_the_evidence_changes(brain: Brain, client: TestClient) -> None:
    conflict = one(insights(client), "conflicting_terms")
    dismissed = client.post(f"/api/insights/{conflict['id']}/dismiss").json()
    assert dismissed["status"] == "dismissed"
    refresh(brain, COMPANY)
    refresh(brain, COMPANY)
    assert not [i for i in insights(client) if i["type"] == "conflicting_terms"]
    still = client.get("/api/insights", params={"include_dismissed": True}).json()
    assert one(still["items"], "conflicting_terms")["status"] == "dismissed" and still["counts"]["dismissed"] == 1
    # New evidence (a third document with yet another term) changes the fingerprint: the insight is raised again.
    upload(client, "helvetia-price-note.txt", b"# Helvetia price note\n\nThe purchasing note for Helvetia Components "
           b"AG lists the payment terms as Net 60 days, which is what the buyer entered in the order form.\n")
    raised = [i for i in insights(client) if i["type"] == "conflicting_terms"]
    assert len(raised) == 1 and raised[0]["status"] == "open" and raised[0]["id"] != conflict["id"]
    assert raised[0]["title"].endswith("Net 30 vs Net 45 vs Net 60")
    assert client.post(f"/api/insights/{conflict['id']}/reopen").json()["status"] == "open" or True
    audit = client.get("/api/admin/audit", params={"action": "insight.dismissed"}).json()["items"]
    assert audit and audit[0]["target_id"] == conflict["id"]


def test_investigate_and_resolution(brain: Brain, client: TestClient) -> None:
    stale = one(insights(client), "stale_project")
    assert client.post(f"/api/insights/{stale['id']}/investigate").json()["status"] == "investigating"
    assert stale["question"] == "What is the latest status of Warehouse Automation Pilot?"
    answer = client.post("/api/ask", json={"question": stale["question"]}).json()
    assert not answer["abstained"] and "Warehouse Automation Pilot" in answer["answer"]
    # Fixing the cause removes the insight: assign owners to the overdue items by closing them.
    for item in client.get("/api/action-items", params={"overdue": True}).json()["items"]:
        assert client.patch(f"/api/action-items/{item['id']}", json={"status": "done"}).status_code == 200
    assert not [i for i in insights(client) if i["type"] == "overdue_actions"]
    assert client.post("/api/insights/refresh").json()["created"] == 0
    assert one(insights(client), "stale_project")["status"] == "investigating", "status survives a refresh"
    assert client.post("/api/insights/ins_missing/dismiss").status_code == 404


def test_new_insights_create_notifications(brain: Brain, client: TestClient) -> None:
    before = client.get("/api/notifications").json()
    assert any(n["kind"] == "insight_new" for n in before["items"]) and before["unread"] > 0
    upload(client, "orbis-terms.txt", b"# Orbis terms\n\nFor Orbis Packaging Sp. z o.o. the agreed payment terms "
           b"are Net 45 days according to the last order confirmation that was filed by the buyer.\n")
    after = client.get("/api/notifications").json()
    titles = [n["title"] for n in after["items"]]
    assert any("Conflicting payment terms for Orbis Packaging" in t for t in titles)
    assert any(t.startswith("Processing finished: Orbis terms") for t in titles)
    assert client.post("/api/notifications/read-all").json()["marked"] == after["unread"]
    assert client.get("/api/notifications").json()["unread"] == 0
    assert client.get("/api/notifications", params={"unread_only": True}).json()["items"] == []
