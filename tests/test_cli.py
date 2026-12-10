"""The command line: ask, version, eval retrieval and the terminal walk-through."""

from __future__ import annotations

import html
import json
import re
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from companybrain import __version__
from companybrain.cli import app
from companybrain.evalkit.runner import load_questions

from .conftest import REPO

runner = CliRunner()


@pytest.fixture
def home(template_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    target = tmp_path / "cli-home"
    shutil.copytree(template_home, target)
    monkeypatch.setenv("COMPANYBRAIN_TODAY", "2026-03-18")
    monkeypatch.setenv("COLUMNS", "200")
    return target


def test_version_and_help() -> None:
    assert runner.invoke(app, ["version"]).output.strip() == __version__
    listing = runner.invoke(app, ["--help"]).output
    for command in ("serve", "reset-demo", "demo", "ask", "eval", "version"):
        assert command in listing
    assert "retrieval" in runner.invoke(app, ["eval", "--help"]).output


def test_ask_prints_a_cited_answer_for_the_chosen_user(home: Path) -> None:
    result = runner.invoke(app, ["ask", "What is our current remote working policy?", "--as", "emp_tom_becker",
                                 "--home", str(home)])
    assert result.exit_code == 0, result.output
    text = " ".join(result.output.split())
    assert "up to 3 remote days per week" in text and "[1] Remote Working Policy v2" in text
    assert "asked as Tom Becker (employee, Engineering)" in text
    assert "Extractive answer: no language model connected" in text and "Keyword retrieval" in text


def test_ask_respects_the_permissions_of_the_user(home: Path) -> None:
    question = "What provision is proposed for the Alpine receivables?"
    denied = runner.invoke(app, ["ask", question, "--as", "tom.becker@novatech.example", "--home", str(home), "--json"])
    payload = json.loads(denied.output)
    assert payload["abstained"] is True and payload["citations"] == []
    allowed = runner.invoke(app, ["ask", question, "--as", "Sofia Ricci", "--home", str(home), "--json"])
    payload = json.loads(allowed.output)
    assert "46,000" in payload["answer"] and payload["conversation_id"] is None
    unknown = runner.invoke(app, ["ask", question, "--as", "nobody", "--home", str(home)])
    assert unknown.exit_code == 2 and "nobody" in unknown.output


def test_eval_retrieval_writes_results(home: Path, tmp_path: Path) -> None:
    questions = tmp_path / "small.jsonl"
    questions.write_text("\n".join(json.dumps(q) for q in [
        {"id": "s1", "as": "emp_tom_becker", "question": "What is our current remote working policy?",
         "gold": ["doc_remote_working_policy_v2"], "facts": ["3 remote days"]},
        {"id": "s2", "as": "emp_tom_becker", "question": "What provision is proposed for the Alpine receivables?",
         "expect": "abstain", "forbidden": ["46,000"]},
        {"id": "s3", "as": "emp_sofia_ricci", "question": "What provision is proposed for the Alpine receivables?",
         "gold": ["doc_alpine_receivables_credit_risk_memo"], "facts": ["46,000"]},
    ]) + "\n", encoding="utf-8")
    out = tmp_path / "results"
    result = runner.invoke(app, ["eval", "retrieval", "--file", str(questions), "--out", str(out), "--home",
                                 str(home), "--today", "2026-03-18"])
    assert result.exit_code == 0, result.output
    output = " ".join(result.output.split())
    assert "3 questions · engine keyword · development set" in output and "recall@5 100.0%" in output
    assert "answer has the expected fact 100.0% (2 direct, 0 in the closest-passages tier)" in output
    assert "answered without the fact 0 · wrongly refused 0" in output
    assert "must-refuse refused 1 of 1 · permission probes clean 0 of 0 · restricted facts leaked 0" in output
    data = json.loads((out / "small_keyword.json").read_text(encoding="utf-8"))
    summary = data["summary"]
    assert summary["kind"] == "development", "a file that is not named held-out is a development set"
    assert summary["questions"] == 3 and summary["retrieval_engine"] == "keyword"
    assert summary["answer_engine"] == "extractive"
    assert summary["recall_at"] == {"1": 1.0, "3": 1.0, "5": 1.0} and summary["answer_correct"] == 1.0
    assert summary["abstention_correct"] == 1.0 and summary["restricted_facts_leaked"] == 0
    assert (summary["direct_with_fact"], summary["closest_tier"], summary["wrongly_refused"]) == (2, 0, 0)
    assert [row["id"] for row in data["rows"]] == ["s1", "s2", "s3"] and all(row["correct"] for row in data["rows"])
    assert [row["tier"] for row in data["rows"]] == ["direct", "refused", "direct"]
    report = (out / "small_keyword.md").read_text(encoding="utf-8")
    assert "recall@1 100.0%" in report and "Retrieval engine: keyword" in report
    assert "**Kind: development.**" in report and "they are not a held-out measurement." in report
    # The kind can be stated, and a label keeps a second run of the same set apart from the first.
    labelled = runner.invoke(app, ["eval", "retrieval", "--file", str(questions), "--out", str(out), "--home",
                                   str(home), "--today", "2026-03-18", "--kind", "held-out", "--label", "after"])
    assert labelled.exit_code == 0, labelled.output
    assert "held-out set" in labelled.output and (out / "small_keyword.json").is_file()
    again = json.loads((out / "small_keyword_after.json").read_text(encoding="utf-8"))
    assert again["summary"]["kind"] == "held-out"
    assert "**Kind: held-out.** Independent set" in (out / "small_keyword_after.md").read_text(encoding="utf-8")
    unknown = runner.invoke(app, ["eval", "retrieval", "--file", str(questions), "--kind", "secret"])
    assert unknown.exit_code == 2 and "Unknown kind" in unknown.output
    missing = runner.invoke(app, ["eval", "retrieval", "--file", str(tmp_path / "none.jsonl")])
    assert missing.exit_code == 2 and "not found" in missing.output


def test_bundled_question_set_is_well_formed(shared_brain: object) -> None:
    questions = load_questions(REPO / "evals" / "questions_dev.jsonl")
    ids = [q["id"] for q in questions]
    assert len(ids) == len(set(ids)) >= 60
    documents = {r["id"] for r in shared_brain.store.all("SELECT id FROM documents")}  # type: ignore[attr-defined]
    people = {r["id"] for r in shared_brain.store.all("SELECT id FROM employees")}  # type: ignore[attr-defined]
    for question in questions:
        assert question["as"] in people, question["id"]
        assert set(question.get("gold", [])) <= documents, question["id"]
        assert question.get("expect", "answer") in ("answer", "abstain", "any"), question["id"]
        if question.get("expect", "answer") == "answer":
            assert question.get("gold") and question.get("facts"), question["id"]
    assert sum(1 for q in questions if q.get("expect") == "abstain") >= 12


def test_demo_walk_through_runs_offline_and_can_be_recorded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COMPANYBRAIN_TODAY", "2026-03-18")
    target = tmp_path / "demo.svg"
    result = runner.invoke(app, ["demo", "--record", str(target)])
    assert result.exit_code == 0, result.output
    svg = target.read_text(encoding="utf-8")
    assert svg.startswith("<svg") and "Generated" not in svg, "the recording carries no tool signature"
    shown = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", svg)).split())
    assert "Remote Working Policy v2" in shown and "phased migration to Nordlicht Cloud" in shown
    assert "I couldn't find this in the company knowledge you have access to." in shown
    assert "Conflicting payment terms for Helvetia Components AG" in shown
