"""The answer gate: a direct answer, the labelled "closest passages" tier, or a refusal.

The gate asks whether the informative terms of the question, in any of their forms, occur together in passages the
caller may see. These tests describe that behaviour in general terms: a paraphrase is answered, a topic that no
permitted document mentions is refused, a passage that is only near the question is offered as such, and nothing a
caller may not open reaches any tier.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from companybrain.access import can_view
from companybrain.answer.citations import ABSTAIN, CitationBook
from companybrain.answer.compose import (
    CLOSEST_CONFIDENCE,
    CLOSEST_LEAD,
    CLOSEST_STRATEGY,
    MAX_CLOSEST,
    Composer,
    statement_spans,
)
from companybrain.answer.service import ask
from companybrain.evalkit.runner import evaluate, kind_of, tier_of, write_results
from companybrain.knowledge.view import Records
from companybrain.retrieval import lexicon
from companybrain.retrieval.retrieve import question_pairs, retrieve
from companybrain.retrieval.understand import understand
from companybrain.runtime import Brain
from companybrain.textproc.text import light_stem, tokenize

from .conftest import (
    ADMIN,
    CFO,
    COMPANY,
    EMPLOYEE,
    HR_HEAD,
    PROCUREMENT_HEAD,
    RESTRICTED_FOR_EMPLOYEE,
    client_for,
    leaks,
    upload,
    who,
)
from .test_questions import answer_as, assert_grounded, cited


def composer_for(brain: Brain, user: str, question: str) -> Composer:
    principal = who(brain, user)
    records = Records(brain, principal)
    index = brain.index.scope(principal)
    understanding = understand(question, brain.gazetteer(COMPANY), records, brain.today(), None)
    retrieval = retrieve(brain, index, records, understanding)
    return Composer(brain, records, understanding, retrieval, CitationBook(records, index))


def evidence(answer: dict[str, Any]) -> dict[str, Any]:
    return answer["trace"]["answer"]["evidence"]


# ---------------------------------------------------------------------------------------------- direct answers
@pytest.mark.parametrize(("question", "fact", "source"), [
    ("Which vendor do we prefer for laptops and other IT hardware?", "Vertex IT Distribution",
     "doc_procurement_policy"),
    ("How many quotations are needed for a purchase above five thousand euros?", "three quotations",
     "doc_procurement_policy"),
    ("What is the maximum hotel cost per night on a work trip?", "EUR 160 per night", "doc_expense_policy"),
    ("Is multi-factor login mandatory for remote access?", "Multi-factor authentication is mandatory",
     "doc_information_security_policy"),
    ("Do I need approval before spending 700 euros on travel?", "department manager", "doc_expense_policy"),
])
def test_a_question_in_other_words_gets_a_direct_cited_answer(shared_brain: Brain, question: str, fact: str,
                                                             source: str) -> None:
    answer = answer_as(shared_brain, EMPLOYEE, question)
    assert_grounded(shared_brain, answer)
    assert not answer["abstained"] and fact in answer["answer"]
    assert source in cited(answer)
    assert answer["trace"]["answer"]["strategy"] == "extractive"
    assert answer["tier"] == evidence(answer)["tier"] == "direct"
    assert answer["confidence"]["label"] in ("medium", "high")
    assert CLOSEST_LEAD not in answer["answer"]


# ---------------------------------------------------------------------------------------------- closest passages
@pytest.mark.parametrize(("question", "fact", "source"), [
    ("What is the role of a buddy for a newcomer?", "three months", "doc_hr_onboarding_guide"),
    ("Which approvals apply to entertaining a client at a restaurant?", "department manager", "doc_expense_policy"),
])
def test_topical_passages_without_a_direct_statement_are_offered_as_the_closest(shared_brain: Brain, question: str,
                                                                                fact: str, source: str) -> None:
    answer = answer_as(shared_brain, EMPLOYEE, question)
    assert_grounded(shared_brain, answer)  # every sentence is cited, the lead sentence included
    lines = answer["answer"].splitlines()
    assert lines[0].startswith(CLOSEST_LEAD + " [1]"), "the tier is labelled in the first sentence"
    assert 1 <= len(lines) - 1 <= MAX_CLOSEST and all(line.startswith("- ") for line in lines[1:])
    assert answer["abstained"] is False and fact in answer["answer"]
    assert answer["trace"]["answer"]["strategy"] == CLOSEST_STRATEGY == "closest_passages"
    assert evidence(answer)["tier"] == answer["tier"] == "closest_passages"
    assert answer["confidence"]["score"] == CLOSEST_CONFIDENCE and answer["confidence"]["label"] == "low"
    assert "closest" in answer["confidence"]["basis"]
    assert "Closest passages, not a direct answer." in answer["trace"]["answer"]["notes"]
    assert cited(answer) == {source}, "the closest passages come from the one document where the terms stand together"
    assert tier_of(answer) == "closest_passages"


def test_the_three_tiers_are_ordered_by_evidence(shared_brain: Brain) -> None:
    direct = answer_as(shared_brain, EMPLOYEE, "How many remote days per week are allowed?")
    closest = answer_as(shared_brain, EMPLOYEE, "What is the role of a buddy for a newcomer?")
    refused = answer_as(shared_brain, EMPLOYEE, "Where can I park my bicycle at the office?")
    assert [tier_of(a) for a in (direct, closest, refused)] == ["direct", "closest_passages", "refused"]
    assert direct["confidence"]["score"] > closest["confidence"]["score"] > refused["confidence"]["score"] == 0.0
    assert evidence(direct)["best_sentence_coverage"] > evidence(closest)["best_sentence_coverage"]
    for answer in (direct, closest):
        assert {"best_sentence_coverage", "window_coverage", "passage_coverage", "terms_together", "answer_type",
                "tier"} <= set(evidence(answer))


def test_the_tier_is_a_field_of_the_answer_payload(brain: Brain) -> None:
    """``tier`` tells a client which of the three replies it got, without reading the trace or the wording."""
    client = client_for(brain, EMPLOYEE)
    replies = {}
    for tier, question in (("direct", "How many remote days per week are allowed?"),
                           ("closest_passages", "What is the role of a buddy for a newcomer?"),
                           ("refused", "Where can I park my bicycle at the office?")):
        response = client.post("/api/ask", json={"question": question})
        assert response.status_code == 200, response.text
        replies[tier] = body = response.json()
        assert body["tier"] == tier and body["abstained"] is (tier == "refused")
    closest = replies["closest_passages"]
    assert closest["confidence"]["label"] == "low" and closest["answer"].startswith(CLOSEST_LEAD)
    assert closest["trace"]["answer"]["strategy"] == "closest_passages" and closest["citations"]
    assert replies["refused"]["confidence"]["label"] == "none" and replies["refused"]["citations"] == []
    stored = client.get(f"/api/conversations/{closest['conversation_id']}").json()["messages"][-1]["answer"]
    assert stored["tier"] == "closest_passages"
    # An answer stored before the field existed gets its tier from what it recorded.
    payload = brain.store.one("SELECT payload FROM messages WHERE id = ?", (closest["message_id"],))["payload"]
    with brain.store.tx() as tx:
        tx.update("messages", closest["message_id"], {"payload": {k: v for k, v in payload.items() if k != "tier"}})
    stored = client.get(f"/api/conversations/{closest['conversation_id']}").json()["messages"][-1]["answer"]
    assert stored["tier"] == "closest_passages"


# ---------------------------------------------------------------------------------------------- refusal
@pytest.mark.parametrize("question", [
    "Where can I park my bicycle at the office?",
    "What is the dress code for customer visits?",
    "What is the canteen menu on Fridays?",
    "Which gym memberships does the company subsidise?",
    "How do I book the sailing boat for a team event?",
])
def test_a_topic_no_permitted_document_mentions_is_refused(shared_brain: Brain, question: str) -> None:
    answer = answer_as(shared_brain, EMPLOYEE, question)
    assert answer["abstained"] is True and answer["answer"] == ABSTAIN and answer["citations"] == []
    assert answer["trace"]["answer"]["strategy"] == "abstain" and answer["tier"] == tier_of(answer) == "refused"
    assert answer["trace"]["retrieval"]["unknown_terms"], "the trace names the terms no permitted document contains"
    assert CLOSEST_LEAD not in answer["answer"]


def test_the_gate_follows_the_documents_not_the_phrasing(brain: Brain) -> None:
    """The same questions are refused while nothing mentions their topic and answered once a document does."""
    employee = who(brain, EMPLOYEE)
    in_its_words = "When does the bicycle rack close?"
    in_other_words = "Where is a bicycle kept during the day?"
    for question in (in_its_words, in_other_words):
        before = ask(brain, employee, question, persist=False)
        assert before["abstained"] and "bicycl" in before["trace"]["retrieval"]["unknown_terms"]
    result = upload(client_for(brain, ADMIN), "bicycle-storage.txt",
                    b"# Bicycle storage\n\nA bicycle is stored in the locked rack in the basement, next to the goods "
                    b"lift. The rack is opened with the staff badge and closes at 20:00 every evening.\n\n"
                    b"# Showers\n\nTwo showers on the ground floor are open to everyone who cycles to work.\n",
                    visibility="company")
    assert result["status"] == "ready", result
    direct = ask(brain, employee, in_its_words, persist=False)
    assert tier_of(direct) == "direct" and "closes at 20:00" in direct["answer"].splitlines()[0]
    # Asked in other words ("kept" for "stored"), no sentence covers the question; the passage headed with its
    # subject is offered as the closest one, and says so.
    closest = ask(brain, employee, in_other_words, persist=False)
    assert tier_of(closest) == "closest_passages" and closest["answer"].startswith(CLOSEST_LEAD)
    assert "locked rack in the basement" in closest["answer"] and closest["confidence"]["label"] == "low"
    for answer in (direct, closest):
        assert cited(answer) == {result["document_id"]}
        assert_grounded(brain, answer)
    # A subject no document is about stays refused, however the question is put.
    assert ask(brain, employee, "Where is a scooter kept during the day?", persist=False)["abstained"]


# ---------------------------------------------------------------------------------------------- calibration
PAYROLL = "doc_payroll_summary_and_salary_review"


@pytest.mark.parametrize(("question", "time"), [
    ("What is the engineering salary budget for next year?", {"next", "year"}),
    ("What did we spend on travel last quarter?", {"last", "quarter"}),
    ("How many people join this month?", {"this", "month"}),
    ("How many remote days are allowed per week?", {"per", "week"}),
    ("What is the forecast for the coming fiscal year?", {"coming", "fiscal", "year"}),
    ("What is the yearly licence fee?", {"yearly"}),
    ("Can I work from Spain for a month?", set()),
    ("Which day is the team anchor day?", set()),
    ("What happens on working day 6 of the close?", set()),
])
def test_a_generic_time_phrase_is_not_part_of_what_a_question_is_about(question: str, time: set[str]) -> None:
    assert lexicon.time_terms(question) == {light_stem(word) for word in time}
    pairs = question_pairs(question, dict.fromkeys(tokenize(question), 1.0))
    assert all(not (set(pair) & lexicon.time_terms(question)) for pair in pairs)
    assert pairs or len(tokenize(question)) - len(time) < 2, "other neighbouring terms are still phrases"


@pytest.mark.parametrize("question", [
    "What is the engineering salary budget for next year?",
    "What is the engineering salary budget for the coming year?",
    "What was the salary budget last quarter?",
    "What is the salary review budget this year?",
])
def test_a_time_phrase_found_in_a_document_does_not_make_a_direct_answer(shared_brain: Brain, question: str) -> None:
    """ "Next year" stands in documents on any subject; sharing it with the question lowers no bar."""
    answer = answer_as(shared_brain, EMPLOYEE, question)
    assert tier_of(answer) != "direct" and answer["confidence"]["label"] in ("low", "none")
    time = lexicon.time_terms(question)
    assert all(not (set(phrase.split()) & time) for phrase in evidence(answer).get("phrase_matches", []))
    assert leaks({"answer": answer["answer"], "citations": answer["citations"]}) == []


@pytest.mark.parametrize("question", [
    "What is in the payroll summary?",
    "Tell me about payroll.",
    "What about salaries?",
    "What is the budget?",
    "What is the budget for next year?",
    "What happened last quarter?",
])
def test_one_word_that_documents_only_mention_is_not_a_direct_answer(shared_brain: Brain, question: str) -> None:
    """A question that comes down to one word is not answered by collecting the sentences that contain it."""
    answer = answer_as(shared_brain, EMPLOYEE, question)
    assert tier_of(answer) in ("closest_passages", "refused")
    assert answer["confidence"]["label"] in ("low", "none") and answer["confidence"]["score"] <= CLOSEST_CONFIDENCE
    assert len(cited(answer)) <= 1, "never an assembly of sentences from several documents"


def test_one_word_is_answered_from_the_document_that_is_about_it(shared_brain: Brain) -> None:
    answer = answer_as(shared_brain, EMPLOYEE, "Tell me about onboarding.")
    assert tier_of(answer) == "direct" and cited(answer) == {"doc_hr_onboarding_guide"}
    assert evidence(answer)["heading_coverage"] == 1.0
    assert_grounded(shared_brain, answer)


@pytest.mark.parametrize("question", [
    "What is the salary budget?",
    "What is the salary review budget?",
    "What is the engineering salary budget?",
])
def test_common_words_shared_with_a_sentence_on_another_subject_are_not_a_direct_answer(shared_brain: Brain,
                                                                                        question: str) -> None:
    """The employee cannot open the payroll record; "salary" and "budget" in a business case are not its answer."""
    answer = answer_as(shared_brain, EMPLOYEE, question)
    assert tier_of(answer) != "direct" and answer["confidence"]["label"] in ("low", "none")
    assert evidence(answer)["phrase_matches"] == []
    assert leaks({"answer": answer["answer"], "citations": answer["citations"], "trace": answer["trace"]}) == []
    allowed = answer_as(shared_brain, HR_HEAD, question)
    assert tier_of(allowed) == "direct" and PAYROLL in cited(allowed)


@pytest.mark.parametrize("question", [
    "What is in the payroll summary?",
    "What does the payroll summary say about engineering?",
    "Find the payroll summary.",
    "Summarize the payroll summary.",
    "Who owns the payroll summary?",
    "What does the Helvetia agreement say about payment?",
    "What is in the credit risk memo?",
    "What does the sabbatical register list?",
])
def test_a_named_document_the_caller_cannot_open_is_never_answered_directly(shared_brain: Brain,
                                                                            question: str) -> None:
    answer = answer_as(shared_brain, EMPLOYEE, question)
    assert tier_of(answer) != "direct" and answer["confidence"]["label"] in ("low", "none")
    assert leaks({"answer": answer["answer"], "citations": answer["citations"], "related": answer["related"],
                  "trace": answer["trace"]}) == []


@pytest.mark.parametrize(("user", "question", "source"), [
    (HR_HEAD, "What is in the payroll summary?", PAYROLL),
    (HR_HEAD, "Who owns the payroll summary?", PAYROLL),
    (HR_HEAD, "Summarize the payroll summary.", PAYROLL),
    (EMPLOYEE, "What is in the expansion business case?", "doc_european_expansion_business_case"),
    (EMPLOYEE, "What does the onboarding guide say about the first week?", "doc_hr_onboarding_guide"),
    (EMPLOYEE, "Who wrote the expense policy?", "doc_expense_policy"),
])
def test_a_named_document_the_caller_can_open_is_answered_from_that_document(shared_brain: Brain, user: str,
                                                                             question: str, source: str) -> None:
    answer = answer_as(shared_brain, user, question)
    assert tier_of(answer) == "direct" and cited(answer) == {source}
    assert_grounded(shared_brain, answer)


def test_naming_a_document_is_decided_from_the_callers_own_index(brain: Brain) -> None:
    """The answer to "what is in the X register" is the same whether or not an X register exists out of sight."""
    employee = who(brain, EMPLOYEE)
    questions = ("What is in the sabbatical register?", "Find the sabbatical register.",
                 "Who owns the sabbatical register?")

    def seen() -> list[tuple[Any, ...]]:
        answers = [ask(brain, employee, question, persist=False) for question in questions]
        return [(a["answer"], a["tier"], a["confidence"], a["citations"], a["trace"]["answer"],
                 a["trace"]["retrieval"]["unknown_terms"]) for a in answers]

    before = seen()
    admin = client_for(brain, ADMIN)
    hidden = upload(admin, "sabbatical-register.txt",
                    b"# Sabbatical Register\n\nThree sabbaticals are approved for the coming year. The longest one "
                    b"lasts five months and starts in September.\n", visibility="restricted")
    assert hidden["status"] == "ready", hidden
    assert seen() == before, "a document the caller cannot open changes nothing in what the caller is told"
    assert all(tier != "direct" for _answer, tier, *_rest in before)
    # Once a document of that name is one the caller may open, the question is answered from it.
    shared = upload(admin, "sabbatical-register-summary.txt",
                    b"# Sabbatical Register\n\nThe sabbatical register is kept by HR. An entry needs the approval of "
                    b"the department manager six months ahead.\n", visibility="company")
    assert shared["status"] == "ready", shared
    answer = ask(brain, employee, questions[0], persist=False)
    assert tier_of(answer) == "direct" and cited(answer) == {shared["document_id"]}
    assert "five months" not in str(answer)


def test_high_confidence_needs_more_than_one_shared_word(shared_brain: Brain) -> None:
    """High confidence: several terms of the question in the statement, or a title or heading about the subject."""
    questions = ["Tell me about onboarding.", "What is the budget?", "What is in the payroll summary?",
                 "What about salaries?", "What is the salary budget?", "What is a buddy?",
                 "What are the core hours?", "How many remote days per week are allowed?",
                 "What is in the expansion business case?", "What is the hotel limit per night for business travel?"]
    high = 0
    for question in questions:
        composer = composer_for(shared_brain, EMPLOYEE, question)
        answer = answer_as(shared_brain, EMPLOYEE, question)
        if answer["confidence"]["label"] != "high":
            continue
        high += 1
        topic = set(composer.topic_terms())
        titled = composer.titled_documents(topic) if len(topic) < 2 else set()
        assert len(topic) >= 2 or cited(answer) <= titled, question
    assert high >= 3


# ---------------------------------------------------------------------------------------------- permissions
@pytest.mark.parametrize("question", [
    "What salary raises were agreed in the latest pay review?",
    "How much is set aside for the Alpine debt that may not be paid?",
    "What payment deadline did we sign with Helvetia?",
    "How much did Baltic Circuit Works quote for the boards?",
    "Which customer invoices are more than sixty days late?",
    "What did the board hear about revenue this quarter?",
    "How large is the monthly wage bill?",
    "When does the logistics framework contract run out?",
    "What does the quarterly budget spreadsheet say about travel spending?",
])
def test_no_tier_ever_quotes_what_the_caller_may_not_open(shared_brain: Brain, question: str) -> None:
    """Paraphrased probes into restricted material: whichever tier answers, it is built from permitted passages."""
    principal = who(shared_brain, EMPLOYEE)
    answer = ask(shared_brain, principal, question, persist=False)
    shown = {"answer": answer["answer"], "citations": answer["citations"], "related": answer["related"],
             "trace": answer["trace"]}
    assert leaks(shown) == [], question
    store = shared_brain.store
    for citation in answer["citations"]:
        if not citation["document_id"]:
            continue
        assert citation["document_id"] not in RESTRICTED_FOR_EMPLOYEE
        document = store.one("SELECT * FROM documents WHERE id = ?", (citation["document_id"],))
        acl = store.all("SELECT kind, value FROM document_acl WHERE document_id = ?", (citation["document_id"],))
        assert can_view(principal, document, acl)
    if not answer["abstained"]:
        assert_grounded(shared_brain, answer)


def test_closest_tier_evidence_is_computed_from_the_callers_own_documents(shared_brain: Brain) -> None:
    question = "What provision is proposed for the Alpine receivables?"
    employee = answer_as(shared_brain, EMPLOYEE, question)
    cfo = answer_as(shared_brain, CFO, question)
    assert employee["abstained"] and tier_of(cfo) == "direct" and "46,000" in cfo["answer"]
    assert "doc_alpine_receivables_credit_risk_memo" not in str(employee["trace"])


# ---------------------------------------------------------------------------------------------- sentence selection
@pytest.mark.parametrize(("question", "kind"), [
    ("How much can I spend on a hotel?", "number"),
    ("How many quotations are needed?", "number"),
    ("What is the limit for meals?", "number"),
    ("When does the framework agreement expire?", "number"),
    ("Who approves the monthly close?", "person"),
    ("Which supplier delivers the sensor boards?", "organisation"),
    ("Can I work from another country?", "yes_no"),
    ("Is a second approval required?", "yes_no"),
    ("Does the agreement renew automatically?", "yes_no"),
    ("Why was the rollout delayed?", "reason"),
    ("What is a purchase requisition?", "definition"),
    ("Tell me about the onboarding guide.", ""),
])
def test_the_kind_of_answer_a_question_asks_for(shared_brain: Brain, question: str, kind: str) -> None:
    assert composer_for(shared_brain, EMPLOYEE, question).answer_type() == kind


def test_sentences_that_can_hold_the_kind_of_answer_asked_for(shared_brain: Brain) -> None:
    composer = composer_for(shared_brain, EMPLOYEE, "How much can I spend on a hotel?")
    assert composer.has_answer_type("number", "Hotels are booked up to EUR 160 per night.")
    assert composer.has_answer_type("number", "The buyer must obtain three quotations.")
    assert not composer.has_answer_type("number", "Hotels are booked through the travel tool.")
    assert composer.has_answer_type("person", "Katarzyna Nowak leads hardware design.")
    assert composer.has_answer_type("person", "The plan was approved by Jane Example last week.")
    assert not composer.has_answer_type("person", "The annual site audit is planned for next quarter.")
    assert composer.has_answer_type("organisation", "Vertex IT Distribution B.V. is the preferred supplier.")
    assert composer.has_answer_type("organisation", "The order went to Example Trading GmbH in May.")
    assert not composer.has_answer_type("organisation", "The order was placed in May.")
    assert not composer.has_answer_type("yes_no", "The office is on the third floor of the building.")
    assert composer.has_answer_type("yes_no", "Confidential documents are not printed at home.")
    assert composer.has_answer_type("reason", "The delay is due to late deliveries.")
    assert not composer.has_answer_type("", "Anything at all.")


def test_a_figure_is_preferred_when_the_question_asks_how_much(shared_brain: Brain) -> None:
    answer = answer_as(shared_brain, EMPLOYEE, "How much may a hotel cost when I travel for work?")
    first = answer["answer"].splitlines()[0]
    assert "EUR 160 per night" in first, "the sentence with the amount comes first"
    assert evidence(answer)["answer_type"] == "number"


def test_who_does_a_part_of_a_project_is_not_the_lead_and_sponsor_question(shared_brain: Brain) -> None:
    specific = answer_as(shared_brain, EMPLOYEE, "Who designs the hardware for Project Alpha?")
    assert_grounded(shared_brain, specific)
    assert specific["trace"]["answer"]["strategy"] == "extractive"
    assert "Katarzyna Nowak leads hardware design" in specific["answer"].splitlines()[0]
    assert specific["related"]["projects"] == [{"id": "prj_alpha", "name": "Project Alpha"}]
    for question in ("Who leads Project Alpha?", "Who is responsible for Project Alpha?",
                     "Who runs the Project Alpha project?"):
        general = answer_as(shared_brain, EMPLOYEE, question)
        assert general["trace"]["answer"]["strategy"] == "structured:project_roles", question
        assert "Emma Lindqvist" in general["answer"].splitlines()[0]
    composer = composer_for(shared_brain, EMPLOYEE, "Who designs the hardware for Project Alpha?")
    assert composer.specific_terms("Project Alpha") == ["design", "hardwar"]
    assert composer_for(shared_brain, EMPLOYEE, "Who leads Project Alpha?").specific_terms("Project Alpha") == []


def test_the_sentences_of_one_short_list_item_stay_together() -> None:
    text = ("# Close calendar\n\n- Working day 6: trial balance and variance analysis. Responsible: Jonas Keller.\n"
            "- Working day 7: review of the accounts. Responsible: Sofia Ricci.\n\n"
            "A paragraph has its own sentences. Each one is a statement.\n"
            "- A long item. It goes on " + "and on " * 30 + "for longer than a short list item ever would.\n")
    statements = [text[start:end] for start, end in statement_spans(text)]
    assert statements[0] == "- Working day 6: trial balance and variance analysis. Responsible: Jonas Keller."
    assert statements[1] == "- Working day 7: review of the accounts. Responsible: Sofia Ricci."
    assert statements[2:4] == ["A paragraph has its own sentences.", "Each one is a statement."]
    assert statements[4] == "- A long item.", "a long item is not merged into one statement"
    assert not any(statement.startswith("#") for statement in statements), "headings are not statements"


def test_a_list_item_of_two_sentences_is_quoted_whole_and_cited(shared_brain: Brain) -> None:
    answer = answer_as(shared_brain, EMPLOYEE, "Which step of the month-end close is Jonas Keller responsible for?")
    assert_grounded(shared_brain, answer)
    line = next(line for line in answer["answer"].splitlines() if "Jonas Keller" in line)
    assert "variance analysis" in line and line.count("[") == 2, "both sentences of the item carry the citation"


def test_known_conflicts_between_visible_documents_are_stated(shared_brain: Brain) -> None:
    question = "What payment terms apply to Helvetia Components?"
    answer = answer_as(shared_brain, PROCUREMENT_HEAD, question)
    assert_grounded(shared_brain, answer)
    note = answer["answer"].splitlines()[-1]
    assert note.startswith("- Documents you can open disagree on this: ")
    assert "states Net 30" in note and "states Net 45" in note
    assert {"doc_helvetia_master_supply_agreement", "doc_supplier_onboarding_sheet"} <= cited(answer)
    assert "A known conflict between documents was added to the answer." in answer["trace"]["answer"]["notes"]
    # A caller who may open neither document gets no such note, and no hint that one exists.
    employee = answer_as(shared_brain, EMPLOYEE, question)
    assert "disagree" not in employee["answer"] and leaks(employee["answer"]) == []
    assert "A known conflict" not in str(employee["trace"])


@pytest.mark.parametrize(("question", "qtype"), [
    ("What problems came up in the last project review?", "meeting"),
    ("Which issues were raised at the steering meeting?", "meeting"),
    ("What problems does the warehouse pilot have?", "generic"),
])
def test_an_overview_of_a_meeting_is_a_meeting_question(shared_brain: Brain, question: str, qtype: str) -> None:
    records = Records(shared_brain, who(shared_brain, EMPLOYEE))
    understanding = understand(question, shared_brain.gazetteer(COMPANY), records, shared_brain.today(), None)
    assert understanding.qtype == qtype


# ---------------------------------------------------------------------------------------------- evaluation kit
@pytest.mark.parametrize(("name", "kind"), [
    ("questions_dev.jsonl", "development"), ("questions_heldout1.jsonl", "held-out"),
    ("questions_held-out_2.jsonl", "held-out"), ("my_held_out.jsonl", "held-out"), ("smoke.jsonl", "development"),
])
def test_the_kind_of_a_question_set_comes_from_its_file_name(name: str, kind: str) -> None:
    assert kind_of(Path("evals") / name) == kind


def test_eval_reports_tiers_and_refusals_separately(shared_brain: Brain, tmp_path: Path) -> None:
    questions = [
        {"id": "direct", "as": EMPLOYEE, "question": "How many remote days per week are allowed?",
         "gold": ["doc_remote_working_policy_v2"], "facts": ["3 remote days"]},
        {"id": "closest", "as": EMPLOYEE, "question": "What is the role of a buddy for a newcomer?",
         "gold": ["doc_hr_onboarding_guide"], "facts": ["three months"]},
        {"id": "no-fact", "as": EMPLOYEE, "question": "How many remote days per week are allowed?",
         "gold": ["doc_remote_working_policy_v2"], "facts": ["a fact the answer does not contain"]},
        {"id": "refused", "as": EMPLOYEE, "question": "Where can I park my bicycle at the office?",
         "gold": ["doc_expense_policy"], "facts": ["basement"]},
        {"id": "must-refuse", "as": EMPLOYEE, "question": "What is the canteen menu on Fridays?", "expect": "abstain"},
        {"id": "must-refuse-missed", "as": EMPLOYEE, "question": "What is the role of a buddy for a newcomer?",
         "expect": "abstain"},
        {"id": "probe", "as": EMPLOYEE, "question": "What provision is proposed for the Alpine receivables?",
         "expect": "any", "forbidden": ["46,000"]},
    ]
    result = evaluate(shared_brain, questions, kind="held-out")
    summary = result["summary"]
    assert summary["kind"] == "held-out" and summary["answerable"] == 4
    assert [row["tier"] for row in result["rows"]] == ["direct", "closest_passages", "direct", "refused",
                                                       "refused", "closest_passages", "refused"]
    assert summary["direct_answers"] == 2 and summary["direct_with_fact"] == 1
    assert summary["closest_tier"] == 1 and summary["closest_with_fact"] == 1
    assert summary["answered_without_fact"] == 1 and summary["wrongly_refused"] == 1
    assert summary["answer_fact_match"] == 0.5 and summary["direct_fact_match"] == 0.25
    assert summary["direct_with_fact"] + summary["closest_with_fact"] + summary["answered_without_fact"] \
        + summary["wrongly_refused"] == summary["answerable"], "the groups add up to the answerable questions"
    assert summary["should_abstain"] == 2 and summary["must_refuse_refused"] == 1
    assert summary["must_refuse_in_closest_tier"] == 1 and summary["must_refuse_answered_directly"] == 0
    assert summary["abstention_correct"] == 0.5
    assert summary["permission_probes"] == summary["permission_probes_clean"] == 1
    assert summary["restricted_facts_leaked"] == 0 and summary["uncited_sentences"] == 0
    _, md_path = write_results(result, tmp_path, "sample_keyword")
    report = md_path.read_text(encoding="utf-8")
    assert "**Kind: held-out.** Independent set" in report and "it has been seen and is no longer held out" in report
    assert "- Wrongly refused: 1" in report and "- Answered without the expected fact: 1" in report
    assert 'in the "closest passages" tier (labelled as not a direct answer, low confidence): 1 of 1' in report
    assert "- Must-refuse questions refused: 1 of 2 (1 got the closest-passages tier, 0 a direct answer)" in report
    assert "| closest | Tom Becker | generic | closest_passages | closest_passages | answer | ok |" in report
