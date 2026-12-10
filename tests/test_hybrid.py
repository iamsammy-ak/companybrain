"""Hybrid retrieval (optional ``semantic`` extra).

These tests need fastembed and the embedding model in the local cache; they never download anything. Without
either, they are skipped and the suite still proves the default keyword engine.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

from companybrain.answer.service import ask
from companybrain.config import Settings
from companybrain.knowledge.view import Records
from companybrain.pipeline.stages import SKIP_EMBEDDING
from companybrain.retrieval.embeddings import SemanticEngine, fastembed_installed, from_blob, to_blob
from companybrain.retrieval.retrieve import DENSE_SUPPORT, retrieve
from companybrain.retrieval.understand import understand
from companybrain.runtime import Brain

from .conftest import COMPANY, EMPLOYEE, TODAY, leaks, settings_for, who

pytestmark = pytest.mark.models


def test_engine_states_are_reported_honestly() -> None:
    keyword = SemanticEngine("keyword", "BAAI/bge-small-en-v1.5")
    assert keyword.active is False and keyword.reason == "Keyword retrieval was selected in the configuration."
    assert keyword.embed_documents(["anything"]).shape == (0, 0)
    vector = np.array([0.25, -1.5, 3.0], dtype=np.float32)
    assert np.array_equal(from_blob(to_blob(vector)), vector)
    missing = SemanticEngine("auto", "not-a-real/model-name")
    assert missing.active is False and missing.reason, "an unavailable model leaves keyword retrieval, with a reason"


@pytest.fixture(scope="module")
def hybrid_brain(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Brain]:
    if not fastembed_installed():
        pytest.skip("the semantic extra is not installed")
    probe = SemanticEngine("auto", Settings(home=Path("unused")).embed_model)
    if not probe.active:
        pytest.skip(f"the embedding model is not in the local cache: {probe.reason}")
    brain = Brain(settings_for(tmp_path_factory.mktemp("hybrid") / "home", retrieval="auto"))
    yield brain
    brain.close()


def test_hybrid_engine_embeds_every_passage(hybrid_brain: Brain) -> None:
    status = hybrid_brain.engine_status()
    assert status["retrieval"] == "hybrid" and status["semantic"]["active"]
    assert "bge-small-en-v1.5" in status["retrieval_label"] and "local embeddings" in status["retrieval_label"]
    store = hybrid_brain.store
    chunks = store.scalar("SELECT COUNT(*) FROM chunks")
    assert store.scalar("SELECT COUNT(*) FROM embeddings") == chunks > 100
    row = store.one("SELECT * FROM embeddings LIMIT 1")
    vector = from_blob(row["vector"])
    assert vector.shape == (hybrid_brain.semantic.dim,) and abs(float(np.linalg.norm(vector)) - 1.0) < 1e-3
    stages = store.all("SELECT status, message FROM processing_stages WHERE key = 'embedding'")
    assert stages and all(s["status"] == "done" and s["message"] != SKIP_EMBEDDING for s in stages)
    assert hybrid_brain.reference_date() == TODAY


@pytest.mark.parametrize("question,gold", [
    ("How many days a week may staff work from home?", {"doc_remote_working_policy_v2", "doc_hr_policy_review"}),
    ("Which vendor makes our circuit boards and why them?", {"doc_supplier_evaluation_report_sensor_pcb",
                                                              "doc_procurement_supplier_review"}),
    ("How long does it take accounting to finish the books each month?", {"doc_month_end_close_procedure",
                                                                         "doc_finance_close_automation_brief"}),
])
def test_paraphrased_questions_rank_the_right_source(hybrid_brain: Brain, question: str, gold: set[str]) -> None:
    """Dense similarity changes the ranking. The answer gate stays lexical: a paraphrase that shares too few
    informative terms with its source is still refused rather than guessed at."""
    answer = ask(hybrid_brain, who(hybrid_brain, EMPLOYEE), question, persist=False)
    trace = answer["trace"]["retrieval"]
    assert answer["engine"]["retrieval"] == "hybrid" and trace["engine"] == "hybrid"
    assert gold & {p["document_id"] for p in trace["top_passages"][:3]}, trace["top_passages"][:3]
    assert not leaks({k: v for k, v in answer.items() if k != "question"})


def test_answers_in_hybrid_mode_are_cited_and_labelled(hybrid_brain: Brain) -> None:
    answer = ask(hybrid_brain, who(hybrid_brain, EMPLOYEE), "What is our current remote working policy?",
                 persist=False)
    assert not answer["abstained"] and "up to 3 remote days per week" in answer["answer"]
    assert answer["engine"]["retrieval"] == "hybrid" and "local embeddings" in answer["engine"]["retrieval_label"]
    assert answer["engine"]["answer"] == "extractive" and answer["citations"]
    nothing = ask(hybrid_brain, who(hybrid_brain, EMPLOYEE), "Who won the football world cup?", persist=False)
    assert nothing["abstained"], "dense similarity alone never produces an answer"


def test_hybrid_retrieval_is_still_filtered_by_permissions(hybrid_brain: Brain) -> None:
    for question in ("How much is being set aside for the unpaid Alpine invoices?",
                     "What pay rise budget is planned for next year?",
                     "What are the payment terms in the Helvetia supply contract?"):
        answer = ask(hybrid_brain, who(hybrid_brain, EMPLOYEE), question, persist=False)
        assert not leaks({k: v for k, v in answer.items() if k != "question"}), question


def test_dense_similarity_is_a_second_opinion_that_only_supports_answering(hybrid_brain: Brain) -> None:
    principal = who(hybrid_brain, EMPLOYEE)
    records = Records(hybrid_brain, principal)
    index = hybrid_brain.index.scope(principal)
    question = "How many remote days per week are allowed?"
    understanding = understand(question, hybrid_brain.gazetteer(COMPANY), records, hybrid_brain.today(), None)
    result = retrieve(hybrid_brain, index, records, understanding)
    assert result.engine == "hybrid" and result.best_position is not None
    assert result.dense_similarity is not None and 0.0 < result.dense_similarity <= 1.0001
    assert not result.dense_agrees or result.dense_similarity >= DENSE_SUPPORT
    # What the keyword engine answers is answered with embeddings too, and an absent topic stays refused.
    for asked, fact in (("How many quotations are needed for a purchase above five thousand euros?",
                         "three quotations"),
                        ("Is multi-factor login mandatory for remote access?", "Multi-factor authentication"),
                        (question, "3 remote days")):
        answer = ask(hybrid_brain, principal, asked, persist=False)
        assert not answer["abstained"] and fact in answer["answer"], asked
    for asked in ("Where can I park my bicycle at the office?", "What is the canteen menu on Fridays?"):
        assert ask(hybrid_brain, principal, asked, persist=False)["abstained"], asked
