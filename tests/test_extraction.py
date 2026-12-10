"""Extraction: classification, entities, document intelligence and meeting intelligence."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from companybrain.pipeline import intelligence
from companybrain.pipeline.classify import classify_department, classify_type, meeting_type
from companybrain.pipeline.entities import extract_patterns, unlinked_mentions
from companybrain.pipeline.meetings import extract_meeting
from companybrain.runtime import Brain
from companybrain.seed.content_documents import DOCUMENTS
from companybrain.seed.content_meetings import MEETINGS
from companybrain.timeutil import find_dates

from .conftest import COMPANY, EMPLOYEE, client_for

NOTES = """# Facilities Sync

Date: 16 March 2026

Attendees: Paolo Conti (Operations), Marco Bellini (Operations), Ingrid Larsen (Operations), Renate Holzer (Bauwerk Service GmbH)

Paolo Conti: The meeting room booking system is replaced next month. We agreed to keep the old system running in parallel for two weeks.

Marco Bellini: I am worried about the risk that badge readers lose their connection during the switch.

Ingrid Larsen: The warehouse needs its own schedule. Ingrid Larsen will send the warehouse shift plan to Marco Bellini by 23 March 2026.

Renate Holzer: Bauwerk Service GmbH can install the new readers in one weekend. We should follow up on the quotation next week.

Paolo Conti: Good. It was decided that Bauwerk Service GmbH installs the readers on the first weekend of April. Is that fine for everyone?
"""  # noqa: E501


# ---------------------------------------------------------------------------------------------- classification
def test_seeded_documents_are_classified_by_the_rules(shared_brain: Brain) -> None:
    rows = {r["id"]: r for r in shared_brain.store.all(
        "SELECT id, doc_type, department, methods FROM documents WHERE company_id = ? AND source = 'seed'",
        (COMPANY,))}
    wrong = []
    for spec in DOCUMENTS:
        row = rows[f"doc_{spec['slug']}"]
        if row["doc_type"] != spec["expect_type"]:
            wrong.append((spec["slug"], "type", row["doc_type"], spec["expect_type"]))
        if row["department"] != spec["expect_department"]:
            wrong.append((spec["slug"], "department", row["department"], spec["expect_department"]))
        assert row["methods"]["doc_type"] == "rules", "the type must come from the classifier, not from the seed"
    assert wrong == []
    for spec in MEETINGS:
        assert rows[f"doc_{spec['slug']}"]["doc_type"] == "meeting_transcript", spec["slug"]


def test_classifier_rules() -> None:
    assert classify_type("Remote Working Policy", "policy.docx", ".docx", "This policy applies to all staff.")[0] \
        == "policy"
    assert classify_type("Notes", "notes.txt", ".txt", NOTES)[0] == "meeting_transcript"
    assert classify_type("Prices", "prices.xlsx", ".xlsx", "# Sheet: Prices\n\n- Item: A; Price: 2")[0] \
        == "spreadsheet"
    assert classify_type("x", "x.txt", ".txt", "hello world")[0] == "other"
    assert classify_department("Month-end close", "close.txt", "Accruals, invoices and the budget.")[0] == "Finance"
    assert classify_department("Untitled", "x.txt", "Nothing in particular.", fallback="Sales") == ("Sales", 0.0)
    assert meeting_type("Monthly Finance Review - March") == "finance_review"
    assert meeting_type("Project Alpha Review") == "project_review"
    assert meeting_type("Team lunch") == "meeting"


# ---------------------------------------------------------------------------------------------- entities
def test_gazetteer_prefers_the_longest_name_and_links_partial_names_only_in_context(shared_brain: Brain) -> None:
    gazetteer = shared_brain.gazetteer(COMPANY)

    def found(text: str, query: bool = False) -> list[tuple[str, str]]:
        return [(m.text, m.entity_id) for m in gazetteer.find(text, query=query)]

    assert found("The Alpine Retail Rollout for Alpine Retail Group is late.") == [
        ("Alpine Retail Rollout", "project:prj_alpine_rollout"), ("Alpine Retail Group", "customer:cus_alpine")]
    assert found("Baltic Harbor Offices and Baltic Circuit Works OÜ") == [
        ("Baltic Harbor Offices", "customer:cus_baltic_harbor"), ("Baltic Circuit Works OÜ", "supplier:sup_baltic")]
    assert found("Novak called.") == [], "a surname alone is not linked without the full name in the text"
    assert found("Stefan Novak called. Later Novak wrote.") == [
        ("Stefan Novak", "employee:emp_stefan_novak"), ("Novak", "employee:emp_stefan_novak")]
    assert found("Katarzyna Nowak and Stefan Novak")[0][1] == "employee:emp_katarzyna_nowak"
    assert found("Amelie Laurent paid it.") == [("Amelie Laurent", "employee:emp_amelie_laurent")]
    assert found("the cloud migration budget") == [("cloud migration", "project:prj_cloud_migration")]
    assert found("our sales and operations teams") == [], "lower-case department words are not names"
    assert ("Finance", "department:dep_finance") in found("Finance approved it.")
    assert found("what did novak say about helvetia", query=True) == [
        ("novak", "employee:emp_stefan_novak"), ("helvetia", "supplier:sup_helvetia")]


def test_patterns_and_unlinked_mentions(shared_brain: Brain) -> None:
    text = ("On 12 March 2026 Dr Renate Holzer of Bauwerk Service GmbH quoted EUR 12,500 (a 7% discount), valid "
            "until 2026-04-30. Write to renate@bauwerk.example or ask Helvetia Components AG.")
    patterns = extract_patterns(text)
    assert [d["date"] for d in patterns["dates"]] == ["2026-03-12", "2026-04-30"]
    assert [m["text"] for m in patterns["money"]] == ["EUR 12,500"]
    assert [p["text"] for p in patterns["percentages"]] == ["7%"]
    assert [e["text"] for e in patterns["emails"]] == ["renate@bauwerk.example"]
    linked = shared_brain.gazetteer(COMPANY).find(text)
    assert [m.entity_id for m in linked] == ["supplier:sup_helvetia"]
    unlinked = {(u["kind"], u["text"]) for u in unlinked_mentions(text, linked)}
    assert ("organisation", "Bauwerk Service GmbH") in unlinked and ("person", "Renate Holzer") in unlinked
    assert not any("Helvetia" in name for _, name in unlinked)
    assert [d.isoformat() for _, _, d in find_dates("due 3 April 2026, signed April 5, 2026 and 07/04/2026")] == [
        "2026-04-03", "2026-04-05", "2026-04-07"]


def test_documents_carry_their_linked_entities(shared_brain: Brain) -> None:
    doc = shared_brain.store.one("SELECT * FROM documents WHERE id = 'doc_supplier_evaluation_report_sensor_pcb'")
    assert {p["name"] for p in doc["people"]} == {"Luca Ferraro", "Katarzyna Nowak", "Sofia Ricci", "Giulia Fontana"}
    assert {o["name"] for o in doc["organisations"]} == {"Helvetia Components AG", "Baltic Circuit Works OÜ"}
    assert doc["project_id"] is None and doc["owner_id"] == "emp_luca_ferraro"
    charter = shared_brain.store.one("SELECT project_id, unlinked FROM documents WHERE id = ?",
                                     ("doc_project_alpha_charter",))
    assert charter["project_id"] == "prj_alpha"
    agreement = shared_brain.store.one("SELECT * FROM documents WHERE id = ?",
                                       ("doc_meridian_logistics_framework_agreement",))
    assert agreement["effective_date"] == "2025-04-27" and agreement["expiry_date"] == "2026-04-27"
    assert all("NovaTech" not in u["text"] for u in agreement["unlinked"]), "the company itself is not an unknown"


# ---------------------------------------------------------------------------------------------- document intelligence
def test_summary_is_extractive_and_skips_the_title_block() -> None:
    text = ("# Travel Policy\n\n- Date: 2 March 2026\n- Owner: Sofia Ricci\n\n## Rules\n\n"
            "Train travel is preferred for "
            "journeys of up to four hours inside Europe. Flights are booked in economy class for every employee. "
            "Hotels are booked through the travel tool up to a fixed rate per night.\n\n## Review\n\nFinance reviews "
            "the travel policy once a year together with the travel desk.")
    summary = intelligence.summarise(text, "Travel Policy")
    assert summary["method"] == "extractive" and "Owner" not in summary["text"] and "Date" not in summary["text"]
    assert summary["text"].startswith("Train travel is preferred")
    for sentence in summary["sentences"]:
        assert text[sentence["start"]:sentence["end"]] == sentence["text"]
    table = intelligence.summarise("# Sheet: Rates\n\nColumns: City, Rate. Rows: 2.\n\n## Rows 1-2\n\n- City: Munich; "
                                   "Rate: 150\n- City: Lisbon; Rate: 120", "Rates")
    assert table["method"] == "rules" and table["text"] == 'Sheet "Rates": 2 rows with columns City, Rate.'


def test_keywords_decisions_and_dates() -> None:
    text = ("The steering committee approved the lease for the Lisbon office on 9 March 2026. The lease runs for "
            "three years. Is the lease signed? This agreement is effective from 1 April 2026 and expires on "
            "31 March 2029. The fit-out of the Lisbon office must be finished by 20 March 2026.")
    words = intelligence.keywords(text, "Lisbon office lease")
    assert words[:3] == ["lease", "lisbon", "office"] or set(words[:3]) == {"lease", "lisbon", "office"}
    decisions = intelligence.decision_sentences(text)
    assert [d["text"] for d in decisions] == ["The steering committee approved the lease for the Lisbon office on "
                                              "9 March 2026."]
    dates = {(d["date"], d["label"]) for d in intelligence.important_dates(text)}
    assert {("2026-04-01", "effective"), ("2029-03-31", "expiry"), ("2026-03-20", "deadline")} <= dates
    assert intelligence.key_dates("Date: 5 March 2026\n\n" + text) == {
        "doc_date": "2026-03-05", "effective_date": "2026-04-01", "expiry_date": "2029-03-31"}


def test_seeded_summaries_keywords_and_dates(shared_brain: Brain) -> None:
    rows = shared_brain.store.all("SELECT id, summary, keywords, methods, important_dates FROM documents WHERE "
                                  "company_id = ? AND status = 'ready'", (COMPANY,))
    for row in rows:
        assert row["summary"].strip() and row["keywords"], row["id"]
        assert row["methods"]["summary"] in ("extractive", "rules") and row["methods"]["keywords"] == "tf-idf"
    policy = next(r for r in rows if r["id"] == "doc_remote_working_policy_v2")
    assert "remote" in policy["keywords"] and "supersedes Remote Working Policy v1" in policy["summary"]


# ---------------------------------------------------------------------------------------------- meetings
def test_seeded_finance_review_is_structured_from_its_transcript(shared_brain: Brain) -> None:
    store = shared_brain.store
    meeting = store.one("SELECT * FROM meetings WHERE id = 'mtg_monthly_finance_review'")
    text = store.scalar("SELECT text FROM document_text WHERE document_id = ?", (meeting["document_id"],))
    assert meeting["title"] == "Monthly Finance Review - February 2026" and meeting["date"] == "2026-02-20"
    assert meeting["department"] == "Finance" and meeting["meeting_type"] == "finance_review"
    assert meeting["chair_id"] == "emp_sofia_ricci" and meeting["origin"] == "extracted"
    names = [p["name"] for p in meeting["participants"]]
    assert names == ["Sofia Ricci", "Matteo Greco", "Jonas Keller", "Amélie Laurent", "Camille Dubois",
                     "Hannah Vogel", "Alessandro Russo"]
    assert all(p["matched"] and p["employee_id"] for p in meeting["participants"])
    assert [t["title"] for t in meeting["topics"]] == [
        "Alpine Retail Group overdue receivables", "Recruitment costs over budget", "Month-end close duration",
        "Classification of Cloud Migration costs (capex vs opex)"]
    for item in meeting["topics"] + meeting["risks"] + meeting["follow_ups"]:
        assert text[item["start"]:item["end"]].strip(), "every item points at transcript text"
    assert len(meeting["risks"]) == 1 and "weak position" in meeting["risks"][0]["text"]
    decisions = store.all("SELECT * FROM decisions WHERE meeting_id = ? ORDER BY excerpt_start", (meeting["id"],))
    assert [d["owner_id"] for d in decisions] == ["emp_camille_dubois", "emp_hannah_vogel", "emp_matteo_greco"]
    for decision in decisions:
        assert text[decision["excerpt_start"]:decision["excerpt_end"]] == decision["excerpt"]
        assert decision["document_id"] == meeting["document_id"] and decision["date"] == "2026-02-20"
    actions = store.all("SELECT * FROM action_items WHERE meeting_id = ? ORDER BY excerpt_start", (meeting["id"],))
    assert [(a["owner_id"], a["deadline"]) for a in actions] == [
        ("emp_camille_dubois", "2026-03-15"), ("emp_hannah_vogel", "2026-03-26"),
        ("emp_matteo_greco", "2026-03-30"), ("emp_jonas_keller", "2026-03-17")]
    assert actions[0]["text"] == "Agree the payment plan with the finance director of Alpine Retail Group"
    assert all(text[a["excerpt_start"]:a["excerpt_end"]] == a["excerpt"] for a in actions)


def test_every_seeded_meeting_has_participants_topics_and_decisions(shared_brain: Brain) -> None:
    store = shared_brain.store
    meetings = store.all("SELECT * FROM meetings WHERE company_id = ?", (COMPANY,))
    assert len(meetings) == 10
    for meeting in meetings:
        assert len(meeting["participants"]) >= 5 and all(p["matched"] for p in meeting["participants"])
        assert len(meeting["topics"]) >= 3 and meeting["chair_id"] and meeting["date"]
        assert store.scalar("SELECT COUNT(*) FROM decisions WHERE meeting_id = ?", (meeting["id"],)) >= 1
    assert store.scalar("SELECT COUNT(*) FROM decisions WHERE company_id = ?", (COMPANY,)) == 15
    assert store.scalar("SELECT COUNT(*) FROM decisions WHERE company_id = ? AND owner_id IS NULL", (COMPANY,)) == 1
    assert 24 <= store.scalar("SELECT COUNT(*) FROM action_items WHERE company_id = ?", (COMPANY,)) <= 30
    assert store.scalar("SELECT COUNT(*) FROM memories WHERE company_id = ?", (COMPANY,)) >= 20


def test_notes_without_markers_are_extracted_from_phrases(shared_brain: Brain) -> None:
    extraction = extract_meeting(NOTES, shared_brain.gazetteer(COMPANY))
    assert extraction.title == "Facilities Sync" and extraction.date == "2026-03-16"
    people = {p["name"]: p for p in extraction.participants}
    assert people["Paolo Conti"]["matched"] and people["Ingrid Larsen"]["employee_id"] == "emp_ingrid_larsen"
    assert people["Renate Holzer"]["matched"] is False and people["Renate Holzer"]["note"] == "Bauwerk Service GmbH"
    assert extraction.methods["decisions"] == "rules: decision phrases in sentences"
    decisions = [d["text"] for d in extraction.decisions]
    assert decisions == ["We agreed to keep the old system running in parallel for two weeks.",
                         "It was decided that Bauwerk Service GmbH installs the readers on the first weekend of "
                         "April."]
    assert extraction.decisions[1]["title"].startswith("Bauwerk Service GmbH installs the readers")
    action = extraction.action_items[0]
    assert (action["owner_id"], action["deadline"]) == ("emp_ingrid_larsen", "2026-03-23")
    assert action["text"].startswith("Send the warehouse shift plan")
    assert any("badge readers lose their connection" in r["text"] for r in extraction.risks)
    assert any("follow up on the quotation" in f["text"] for f in extraction.follow_ups)
    for item in extraction.decisions + extraction.action_items + extraction.risks:
        assert item["text"].split()[0] in NOTES[item["start"]:item["end"]] or item["text"][:20].lower() in \
            NOTES[item["start"]:item["end"]].lower()


def test_uploaded_transcript_becomes_a_meeting_with_linked_items(brain: Brain) -> None:
    employee = client_for(brain, EMPLOYEE)
    response = employee.post("/api/meetings/upload", files=[("files", ("facilities-sync.txt", NOTES.encode("utf-8"),
                                                                       "text/plain"))])
    assert response.status_code == 202
    result = response.json()["results"][0]
    assert result["status"] == "ready"
    meetings = employee.get("/api/meetings", params={"q": "Facilities"}).json()["items"]
    assert len(meetings) == 1 and meetings[0]["counts"]["decisions"] == 2
    report = employee.get(f"/api/meetings/{meetings[0]['id']}").json()
    assert report["transcript"]["id"] == result["document_id"] and report["date"] == "2026-03-16"
    assert [p["name"] for p in report["participants"]][:3] == ["Paolo Conti", "Marco Bellini", "Ingrid Larsen"]
    assert report["participants"][0]["title"] == "Facilities & Quality Lead"
    assert report["decisions"][0]["source"]["url"].startswith(f"/documents/{result['document_id']}?start=")
    assert report["action_items"][0]["owner"]["name"] == "Ingrid Larsen" and report["action_items"][0]["source"]
    assert report["methods"]["action_items"].startswith("rules")
    document = employee.get(f"/api/documents/{result['document_id']}").json()
    assert document["meeting"]["id"] == report["id"] and len(document["decisions"]) == 2
    assert any(u["text"] == "Bauwerk Service GmbH" for u in document["unlinked_mentions"])
    timeline = employee.get("/api/decisions", params={"q": "readers"}).json()
    assert timeline["total"] == 1 and timeline["items"][0]["meeting"]["id"] == report["id"]


def test_pasted_notes_are_processed_like_an_upload(brain: Brain) -> None:
    employee = client_for(brain, EMPLOYEE)
    response = employee.post("/api/meetings/text", json={"title": "Facilities Sync", "text": NOTES})
    assert response.status_code == 202 and response.json()["results"][0]["status"] == "ready"
    assert employee.get("/api/meetings", params={"q": "Facilities"}).json()["total"] == 1
    assert employee.post("/api/meetings/text", json={"title": "x", "text": "too short"}).status_code == 422


def test_corrections_are_stored_as_user_origin_and_survive_reprocessing(brain: Brain, client: TestClient) -> None:
    decisions = client.get("/api/decisions", params={"has_owner": False}).json()
    assert decisions["total"] == 1 and "Laptop refresh" in decisions["items"][0]["title"]
    decision_id = decisions["items"][0]["id"]
    fixed = client.patch(f"/api/decisions/{decision_id}", json={"owner_id": "emp_marco_bellini",
                                                                "status": "in_progress"}).json()
    assert fixed["owner"]["name"] == "Marco Bellini" and fixed["origin"] == "user" and fixed["has_owner"]
    edge = brain.store.one("SELECT * FROM relations WHERE source_id = ? AND type = 'ASSIGNED_TO'",
                           (f"decision:{decision_id}",))
    assert edge["target_id"] == "employee:emp_marco_bellini"
    action = client.get("/api/action-items", params={"overdue": True}).json()["items"][0]
    changed = client.patch(f"/api/action-items/{action['id']}", json={"deadline": "2026-04-30",
                                                                      "text": "Get a fix date in writing"}).json()
    assert changed["deadline"] == "2026-04-30" and changed["origin"] == "user" and not changed["overdue"]
    assert client.patch(f"/api/decisions/{decision_id}", json={"status": "nonsense"}).status_code == 422
    assert client.patch(f"/api/action-items/{action['id']}", json={"owner_id": "nobody"}).status_code == 422
    document_id = brain.store.scalar("SELECT document_id FROM decisions WHERE id = ?", (decision_id,))
    assert client.post(f"/api/documents/{document_id}/reprocess").status_code == 202
    again = client.get(f"/api/decisions/{decision_id}").json()
    assert again["owner"]["name"] == "Marco Bellini" and again["status"] == "in_progress"
    audit = client.get("/api/admin/audit", params={"action": "decision.update"}).json()["items"]
    assert audit[0]["detail"]["before"] == {"owner_id": None, "status": "decided"}
    insights = client.get("/api/insights").json()["items"]
    assert not any(i["type"] == "decision_no_owner" for i in insights), "the insight disappears with its cause"


@pytest.mark.parametrize("slug,decisions,actions", [(m["slug"], m["body"].count("\nDecision:"),
                                                     m["body"].count("\nAction:")) for m in MEETINGS])
def test_explicit_markers_are_all_extracted(shared_brain: Brain, slug: str, decisions: int, actions: int) -> None:
    store = shared_brain.store
    assert store.scalar("SELECT COUNT(*) FROM decisions WHERE document_id = ?", (f"doc_{slug}",)) == decisions
    assert store.scalar("SELECT COUNT(*) FROM action_items WHERE document_id = ?", (f"doc_{slug}",)) == actions
