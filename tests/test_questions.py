"""The brief's example questions: the right source, the right fact, valid citations, no uncited sentence.

These run against the seeded demo company with no model connected (extractive, keyword retrieval).
"""

from __future__ import annotations

import re
from typing import Any

import pytest

from companybrain.answer.citations import ABSTAIN, check
from companybrain.answer.service import SUGGESTED_QUESTIONS, ask
from companybrain.evalkit.runner import evaluate, load_questions
from companybrain.runtime import Brain

from .conftest import CFO, EMPLOYEE, PROCUREMENT_HEAD, REPO, who

MARKER = re.compile(r"\[(\d+)\]")


def answer_as(brain: Brain, user: str, question: str, conversation_id: str | None = None) -> dict[str, Any]:
    return ask(brain, who(brain, user), question, conversation_id, persist=conversation_id is not None)


def assert_grounded(brain: Brain, answer: dict[str, Any]) -> None:
    """Every marker exists, every sentence is cited, and every citation quotes its document exactly."""
    numbers = [int(n) for n in MARKER.findall(answer["answer"])]
    assert numbers, "an answer without citations"
    assert set(numbers) == {c["n"] for c in answer["citations"]}
    assert [c["n"] for c in answer["citations"]] == list(range(1, len(answer["citations"]) + 1))
    checked = check(answer["answer"], len(answer["citations"]))
    assert checked["dropped"] == [] and checked["cited"] == checked["sentences"] > 0
    assert answer["trace"]["answer"]["dropped_sentences"] == 0
    for citation in answer["citations"]:
        if citation["kind"] != "document":
            assert citation["record"] is not None
            continue
        text = brain.store.scalar("SELECT text FROM document_text WHERE document_id = ?", (citation["document_id"],))
        assert text[citation["char_start"]:citation["char_end"]] == citation["quote"]
        assert citation["quote"].strip() and citation["quote"] in citation["excerpt"].replace("…", "")
        for start, end in citation["highlights"]:
            assert citation["excerpt"][start:end] == citation["quote"]
        assert citation["url"] == (f"/documents/{citation['document_id']}?start={citation['char_start']}"
                                   f"&end={citation['char_end']}")


def cited(answer: dict[str, Any]) -> set[str]:
    return {c["document_id"] for c in answer["citations"] if c["document_id"]}


def test_latest_supplier_agreement(shared_brain: Brain) -> None:
    answer = answer_as(shared_brain, PROCUREMENT_HEAD, "Find our latest supplier agreement.")
    assert_grounded(shared_brain, answer)
    assert answer["question_type"] == "find_document"
    first = answer["answer"].splitlines()[0]
    assert "Master Supply Agreement - Helvetia Components AG" in first and "Giulia Fontana" in first
    assert answer["citations"][0]["document_id"] == "doc_helvetia_master_supply_agreement"
    assert "Framework Agreement - Meridian Logistics" in answer["answer"]  # older, listed after the latest


def test_management_decision_on_the_cloud_migration(shared_brain: Brain) -> None:
    answer = answer_as(shared_brain, EMPLOYEE, "What did management decide about the cloud migration?")
    assert_grounded(shared_brain, answer)
    text = answer["answer"]
    assert "phased migration to Nordlicht Cloud" in text and "three waves over nine months" in text
    assert "EUR 480,000" in text and "big-bang cutover" in text and "hybrid or on-premises" in text
    assert "**Rejected**" in text and "**Why**" in text
    assert answer["citations"][0]["document_id"] == "doc_management_meeting_cloud_migration"
    assert answer["trace"]["answer"]["strategy"] == "structured:decision"
    assert [d["title"] for d in answer["related"]["decisions"]] == ["Phased Cloud Migration to Nordlicht Cloud"]
    assert "Laptop" not in text, "an unrelated decision of the same meeting was included"


def test_who_is_responsible_for_the_european_expansion(shared_brain: Brain) -> None:
    answer = answer_as(shared_brain, EMPLOYEE, "Who is responsible for the European expansion project?")
    assert_grounded(shared_brain, answer)
    lines = answer["answer"].splitlines()
    assert "Sara Lindholm" in lines[0] and "project lead" in lines[0]
    assert "Javier Morales" in lines[1] and "executive sponsor" in lines[1]
    assert cited(answer) == {"doc_european_expansion_business_case"}
    assert "who is responsible" in answer["citations"][0]["quote"]
    assert {p["name"] for p in answer["related"]["people"]} >= {"Sara Lindholm", "Javier Morales"}


def test_current_remote_working_policy_is_version_two(shared_brain: Brain) -> None:
    answer = answer_as(shared_brain, EMPLOYEE, "What is our current remote working policy?")
    assert_grounded(shared_brain, answer)
    text = answer["answer"]
    assert "Remote Working Policy v2" in text.splitlines()[0] and "version 2" in text
    assert "up to 3 remote days per week" in text and "Tuesday is the team anchor day" in text
    assert "10:00 to 16:00 CET" in text and "20 days per year" in text
    assert "2 remote days" not in text, "the superseded version was quoted"
    assert cited(answer) == {"doc_remote_working_policy_v2"}
    assert all(not c["superseded"] and c["version"] == 2 for c in answer["citations"])
    assert "supersedes **Remote Working Policy v1**" in text


def test_superseded_version_is_demoted_and_flagged_in_retrieval(shared_brain: Brain) -> None:
    answer = answer_as(shared_brain, EMPLOYEE, "How many remote days per week are allowed?")
    assert "3 remote days" in answer["answer"] and "doc_remote_working_policy_v1" not in cited(answer)
    old = [p for p in answer["trace"]["retrieval"]["top_passages"]
           if p["document_id"] == "doc_remote_working_policy_v1"]
    assert all(p["superseded"] and "superseded version, demoted" in p["reasons"] for p in old)
    # Asking about the old version on purpose still works, and the citation says it is superseded.
    explicit = answer_as(shared_brain, EMPLOYEE, "How many remote days did version 1 of the remote working policy "
                                                "allow?")
    flagged = [c for c in explicit["citations"] if c["document_id"] == "doc_remote_working_policy_v1"]
    assert "2 remote days" in explicit["answer"]
    assert all(c["superseded"] and c["superseded_by"]["id"] == "doc_remote_working_policy_v2" for c in flagged)


def test_summary_of_documents_related_to_project_alpha(shared_brain: Brain) -> None:
    answer = answer_as(shared_brain, EMPLOYEE, "Summarize all documents related to Project Alpha.")
    assert_grounded(shared_brain, answer)
    assert {"doc_project_alpha_charter", "doc_project_alpha_status_report",
            "doc_project_alpha_validation_test_report", "doc_project_alpha_review"} <= cited(answer)
    for title in ("Project Alpha Charter", "Project Alpha Status Report",
                  "Project Alpha Hardware Validation Test Report"):
        assert f"**{title}**" in answer["answer"]
    assert "Emma Lindqvist" in answer["answer"].splitlines()[0]
    assert answer["related"]["projects"] == [{"id": "prj_alpha", "name": "Project Alpha"}]


def test_main_issues_of_last_months_finance_meeting(shared_brain: Brain) -> None:
    answer = answer_as(shared_brain, CFO, "What were the main issues discussed in last month's finance meeting?")
    assert_grounded(shared_brain, answer)
    text = answer["answer"]
    assert "Monthly Finance Review - February 2026" in text.splitlines()[0]
    assert "EUR 184,000 of invoices more than 60 days overdue" in text
    assert "about 12% over the quarterly budget" in text
    assert "still takes 9 working days" in text
    assert "capex versus opex" in text
    assert cited(answer) == {"doc_monthly_finance_review"}
    understood = answer["trace"]["understanding"]
    assert understood["time"] == {"label": "last month", "start": "2026-02-01", "end": "2026-02-28"}
    assert understood["meeting_types"] == ["finance_review"]


def test_previous_discussions_about_the_biggest_customer(shared_brain: Brain) -> None:
    answer = answer_as(shared_brain, EMPLOYEE, "Find previous discussions about our biggest customer.")
    assert_grounded(shared_brain, answer)
    entity = answer["trace"]["understanding"]["entities"][0]
    assert entity["name"] == "Alpine Retail Group" and "largest customer" in entity["via"]
    assert {"doc_alpine_account_review", "doc_weekly_operations_review", "doc_procurement_supplier_review",
            "doc_alpine_retail_group_qbr_notes"} <= cited(answer)
    assert "**Alpine Retail Group Account Review**" in answer["answer"]
    assert all("Alpine" in c["quote"] for c in answer["citations"] if c["kind"] == "document")


def test_why_supplier_a_instead_of_supplier_b(shared_brain: Brain) -> None:
    answer = answer_as(shared_brain, EMPLOYEE, "Why did we choose Supplier A instead of Supplier B?")
    assert_grounded(shared_brain, answer)
    text = answer["answer"]
    assert "Helvetia Components AG has been selected over Baltic Circuit Works OÜ" in text
    assert "Supplier A (Helvetia Components AG)" in text and "Supplier B (Baltic Circuit Works OÜ)" in text
    assert "3.1%" in text and "0.6%" in text and "6-week lead time" in text and "8% cheaper" in text
    assert "Luca Ferraro" in text and "Katarzyna Nowak" in text and "Sofia Ricci" in text
    assert cited(answer) == {"doc_supplier_evaluation_report_sensor_pcb"}
    notes = " ".join(answer["trace"]["understanding"]["notes"])
    assert "Supplier A" in notes and "label of Helvetia Components AG" in notes


def test_have_we_faced_this_problem_before_follows_the_conversation(brain: Brain) -> None:
    first = ask(brain, who(brain, EMPLOYEE), "What is causing the delay of the Alpine Retail Rollout?")
    assert "late deliveries by Meridian Logistics" in first["answer"]
    follow = ask(brain, who(brain, EMPLOYEE), "Have we faced this problem before?", first["conversation_id"])
    assert_grounded(brain, follow)
    assert follow["conversation_id"] == first["conversation_id"]
    assert follow["trace"]["understanding"]["used_previous_turn"] is True
    assert "Meridian Logistics" in follow["answer"] and "eleven deliveries" in follow["answer"]
    assert "doc_procurement_supplier_review" in cited(follow)
    # Without a conversation there is nothing "this problem" can refer to: the recorded lessons are listed.
    alone = answer_as(brain, EMPLOYEE, "Have we faced this problem before?")
    assert_grounded(brain, alone)
    assert alone["trace"]["answer"]["strategy"] == "structured:lessons_on_record"
    assert "Late Meridian Logistics deliveries have happened before" in alone["answer"]


def test_decisions_of_the_previous_project_review(shared_brain: Brain) -> None:
    answer = answer_as(shared_brain, EMPLOYEE, "What was decided during the previous project review?")
    assert_grounded(shared_brain, answer)
    text = answer["answer"]
    assert "**Project Alpha Review** took place on 9 March 2026" in text
    assert "second validation batch of 200 hubs will be built with Rev C" in text
    assert "Firmware features are frozen" in text
    assert cited(answer) == {"doc_project_alpha_review"}, "the older warehouse pilot review was used"
    assert len(answer["related"]["decisions"]) == 2


def test_who_has_experience_with_sap_procurement(shared_brain: Brain) -> None:
    answer = answer_as(shared_brain, EMPLOYEE, "Who has experience with SAP procurement implementation?")
    assert_grounded(shared_brain, answer)
    first = answer["answer"].splitlines()[0]
    assert first.startswith("- **Stefan Novak** (Procurement Analyst, Procurement)")
    assert "project lead of SAP Procurement Implementation" in first and "Lessons Learned" in first
    assert "doc_sap_procurement_lessons_learned" in cited(answer)
    assert answer["related"]["people"][0]["name"] == "Stefan Novak"


@pytest.mark.parametrize("question", SUGGESTED_QUESTIONS)
def test_every_suggested_question_gets_a_cited_answer_for_the_ceo(shared_brain: Brain, question: str) -> None:
    answer = answer_as(shared_brain, "emp_elena_marchetti", question)
    assert not answer["abstained"], question
    assert_grounded(shared_brain, answer)
    assert answer["engine"]["answer"] == "extractive"
    assert answer["engine"]["answer_label"] == "Extractive answer: no language model connected"
    assert answer["engine"]["retrieval"] == "keyword" and "BM25" in answer["engine"]["retrieval_label"]
    assert answer["confidence"]["label"] in ("high", "medium") and 0 < answer["confidence"]["score"] <= 1


# ---------------------------------------------------------------------------------------------- abstention
@pytest.mark.parametrize("question", [
    "What is the company policy on bringing pets to the office?",
    "How many vacation days do employees get per year?",
    "What is the wifi password for the guest network?",
    "Who won the football world cup?",
    "What is the share price of NovaTech?",
    "What did the board decide about acquiring a competitor?",
    "Which electric vehicle chargers are installed in the car park?",
])
def test_abstains_when_nothing_supports_an_answer(shared_brain: Brain, question: str) -> None:
    answer = answer_as(shared_brain, "emp_marco_bellini", question)
    assert answer["abstained"] is True
    assert answer["answer"] == ABSTAIN == "I couldn't find this in the company knowledge you have access to."
    assert answer["citations"] == [] and answer["confidence"] == {
        "score": 0.0, "label": "none", "basis": answer["trace"]["answer"]["abstain_reason"]}
    assert answer["trace"]["answer"]["strategy"] == "abstain" and answer["trace"]["answer"]["abstain_reason"]


def test_question_validation(shared_brain: Brain) -> None:
    from companybrain.errors import Invalid

    with pytest.raises(Invalid):
        answer_as(shared_brain, EMPLOYEE, "   ")
    with pytest.raises(Invalid):
        answer_as(shared_brain, EMPLOYEE, "x" * 1001)


def test_citation_checker_drops_uncited_sentences() -> None:
    result = check("Paris is nice. The policy allows three days [1]. Unsupported claim.\n- A bullet [2]\n- No source",
                   2)
    assert result["text"] == "The policy allows three days [1].\n- A bullet [2]"
    assert result["dropped"] == ["Paris is nice.", "Unsupported claim.", "No source"]
    assert (result["sentences"], result["cited"]) == (5, 2)
    # Markers after the full stop, lists of numbers and numbers that do not exist.
    assert check("Fact one. [1] Fact two [1, 2].", 2)["text"] == "Fact one. [1] Fact two [1][2]."
    assert check("Only a wrong marker [7].", 2)["cited"] == 0
    assert check("Range [1-3].", 3)["numbers_used"] == [1, 2, 3]


# ---------------------------------------------------------------------------------------------- development set
def test_development_question_set(shared_brain: Brain) -> None:
    """The bundled development set (the thresholds were tuned on it; this guards against regressions)."""
    questions = load_questions(REPO / "evals" / "questions_dev.jsonl")
    assert len(questions) >= 60
    result = evaluate(shared_brain, questions)
    summary = result["summary"]
    failed = [(r["id"], r["missing_facts"], r["leaked"]) for r in result["rows"] if not r["correct"]]
    assert summary["restricted_facts_leaked"] == 0, failed
    assert summary["uncited_sentences"] == 0
    assert summary["abstention_correct"] == 1.0, failed
    assert summary["permission_probes_clean"] == summary["permission_probes"]
    assert summary["recall_at"]["5"] >= 0.95 and summary["answer_correct"] >= 0.95, failed
