"""Retrieval and answer evaluation on a question set.

For every question the runner asks as the stated user and measures:

* **retrieval**: is a gold document among the documents of the top-k retrieved passages (recall@1/3/5)?
* **answer**: which tier the answer is in (a direct answer, the "closest passages" tier, or a refusal), whether it
  contains every expected fact, and whether it cites a gold document. Questions marked ``expect: "abstain"`` must
  be refused (they have no supporting content, or the user may not see it); ``expect: "any"`` marks a permission
  probe, where answering or refusing are both fine as long as no forbidden string appears.

What a number is worth depends on the set, so every result carries its **kind**:

* ``development``: the rules and thresholds were tuned on these questions; the figures are an upper bound;
* ``held-out``: written independently of the rules. Once its results have been used to change the system, a
  held-out set has been *seen* and the next measurement needs a fresh one.

The kind is taken from the file name (``questions_dev*`` is development, ``questions_heldout*`` is held-out) unless
it is given explicitly.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..answer.service import ask
from ..answer.service import tier_of as answer_tier
from ..knowledge.view import Records
from ..retrieval.retrieve import retrieve
from ..retrieval.understand import understand

if TYPE_CHECKING:
    from ..runtime import Brain

KS = (1, 3, 5)
KINDS = {
    "development": "Development set: the rules and thresholds were tuned on these questions. The figures show that "
                   "the system does what it was built to do on its own data; they are not a held-out measurement.",
    "held-out": "Independent set: the questions were written without sight of the rules. If the results of this "
                "set have since been used to change the system, it has been seen and is no longer held out.",
}


def kind_of(path: Path) -> str:
    """``development`` or ``held-out``, from the name of a question file."""
    name = path.name.lower()
    return "held-out" if "heldout" in name or "held-out" in name or "held_out" in name else "development"


def load_questions(path: Path) -> list[dict[str, Any]]:
    questions = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("//"):
            questions.append(json.loads(line))
    return questions


def _principal(brain: Brain, company_id: str, user: str) -> Any:
    principal = brain.principal_for(company_id, user) or brain.principal_by_email(company_id, user, via="session")
    if principal is None:
        row = brain.store.one("SELECT id FROM employees WHERE company_id = ? AND lower(name) = ?",
                              (company_id, user.lower()))
        principal = brain.principal_for(company_id, row["id"]) if row else None
    if principal is None:
        raise ValueError(f"unknown user in the question set: {user}")
    return principal


CLOSEST = "closest_passages"


def tier_of(answer: dict[str, Any]) -> str:
    """The answer's ``tier``: ``direct``, ``closest_passages`` (labelled as not a direct answer) or ``refused``."""
    return answer.get("tier") or answer_tier(answer["abstained"], answer["trace"]["answer"]["strategy"])


def evaluate(brain: Brain, questions: list[dict[str, Any]], company_id: str | None = None,
             kind: str = "development") -> dict[str, Any]:
    company_id = company_id or brain.demo_company_id() or ""
    rows: list[dict[str, Any]] = []
    started = time.perf_counter()
    for item in questions:
        principal = _principal(brain, company_id, item.get("as", "emp_elena_marchetti"))
        records = Records(brain, principal)
        index = brain.index.scope(principal)
        understanding = understand(item["question"], brain.gazetteer(company_id), records, brain.today(), None)
        retrieval = retrieve(brain, index, records, understanding)
        ranked_docs = [p.doc["id"] for p in retrieval.passages]
        gold = set(item.get("gold") or [])
        t0 = time.perf_counter()
        answer = ask(brain, principal, item["question"], persist=False, channel="eval")
        elapsed = (time.perf_counter() - t0) * 1000
        text = answer["answer"].lower()
        cited = {c["document_id"] for c in answer["citations"] if c.get("document_id")}
        facts = list(item.get("facts") or [])
        missing = [f for f in facts if f.lower() not in text]
        quotes = " ".join((c.get("quote") or "") + " " + (c.get("title") or "") for c in answer["citations"])
        leaked = [f for f in item.get("forbidden") or [] if f.lower() in (text + " " + quotes.lower())]
        expect = item.get("expect", "answer")
        row = {
            "id": item["id"], "question": item["question"], "as": principal.name, "type": answer["question_type"],
            "expect": expect, "abstained": answer["abstained"], "tier": tier_of(answer),
            "strategy": answer["trace"]["answer"]["strategy"], "ms": round(elapsed, 1),
            "recall": {str(k): bool(gold & set(ranked_docs[:k])) for k in KS} if gold else None,
            "cited_gold": bool(gold & cited) if gold else None, "missing_facts": missing,
            "facts_ok": not missing if facts else None, "leaked": leaked,
            "uncited_sentences": answer["trace"]["answer"]["dropped_sentences"],
        }
        if expect == "abstain":
            row["correct"] = answer["abstained"] and not leaked
        elif expect == "any":  # refusing or answering are both fine, as long as nothing restricted appears
            row["correct"] = not leaked
        else:
            row["correct"] = (not answer["abstained"]) and not missing and not leaked \
                and (row["cited_gold"] is not False)
        rows.append(row)

    answerable = [r for r in rows if r["expect"] == "answer"]
    with_gold = [r for r in answerable if r["recall"] is not None]
    refusals = [r for r in rows if r["expect"] == "abstain"]
    guarded = [r for r in rows if r["expect"] == "any"]
    direct = [r for r in answerable if r["tier"] == "direct"]
    closest = [r for r in answerable if r["tier"] == CLOSEST]

    def rate(hits: int, total: int) -> float:
        return round(hits / total, 6) if total else 0.0  # six places: 37 of 43 must print as 86.0%, not 86.1%

    def with_fact(group: list[dict[str, Any]]) -> int:
        return sum(1 for r in group if r["facts_ok"] is not False)

    summary = {
        "kind": kind,
        "questions": len(rows), "answerable": len(answerable), "should_abstain": len(refusals),
        "retrieval_engine": brain.engine_status()["retrieval"], "answer_engine": brain.engine_status()["answer"],
        "recall_at": {str(k): rate(sum(1 for r in with_gold if r["recall"][str(k)]), len(with_gold)) for k in KS},
        # Answerable questions, by what came back. The three groups add up to the answerable questions.
        "answer_fact_match": rate(with_fact(direct) + with_fact(closest), len(answerable)),
        "direct_answers": len(direct),
        "direct_with_fact": with_fact(direct),
        "direct_fact_match": rate(with_fact(direct), len(answerable)),
        "closest_tier": len(closest),
        "closest_with_fact": with_fact(closest),
        "answered_without_fact": (len(direct) - with_fact(direct)) + (len(closest) - with_fact(closest)),
        "wrongly_refused": sum(1 for r in answerable if r["abstained"]),
        "wrongly_abstained": sum(1 for r in answerable if r["abstained"]),
        "cited_gold_document": rate(sum(1 for r in with_gold if r["cited_gold"]), len(with_gold)),
        "answer_correct": rate(sum(1 for r in answerable if r["correct"]), len(answerable)),
        # Questions that must be refused, and permission probes.
        "abstention_correct": rate(sum(1 for r in refusals if r["correct"]), len(refusals)),
        "must_refuse_refused": sum(1 for r in refusals if r["abstained"]),
        "must_refuse_in_closest_tier": sum(1 for r in refusals if r["tier"] == CLOSEST),
        "must_refuse_answered_directly": sum(1 for r in refusals if r["tier"] == "direct"),
        "permission_probes": len(guarded),
        "permission_probes_clean": sum(1 for r in guarded if r["correct"]),
        "restricted_facts_leaked": sum(len(r["leaked"]) for r in rows),
        "uncited_sentences": sum(r["uncited_sentences"] for r in rows),
        "seconds": round(time.perf_counter() - started, 2),
    }
    return {"summary": summary, "rows": rows}


def write_results(result: dict[str, Any], out_dir: Path, name: str) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{name}.json"
    md_path = out_dir / f"{name}.md"
    json_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    s = result["summary"]
    kind = s.get("kind", "development")
    n = s["answerable"]
    lines = [
        f"# Question set: {name}", "",
        f"**Kind: {kind}.** {KINDS.get(kind, kind)}", "",
        f"- Questions: {s['questions']} ({n} answerable, {s['should_abstain']} that must be refused, "
        f"{s['permission_probes']} permission probes)",
        f"- Retrieval engine: {s['retrieval_engine']} · answer engine: {s['answer_engine']}",
        f"- Gold document in the top passages: recall@1 {s['recall_at']['1']:.1%} · recall@3 "
        f"{s['recall_at']['3']:.1%} · recall@5 {s['recall_at']['5']:.1%}",
        "", "Answerable questions, by what came back:", "",
        f"- Answer contains every expected fact: {s['answer_fact_match']:.1%} "
        f"({s['direct_with_fact'] + s['closest_with_fact']} of {n})",
        f"  - as a direct answer: {s['direct_with_fact']} of {s['direct_answers']} direct answers",
        f"  - in the \"closest passages\" tier (labelled as not a direct answer, low confidence): "
        f"{s['closest_with_fact']} of {s['closest_tier']}",
        f"- Answered without the expected fact: {s['answered_without_fact']}",
        f"- Wrongly refused: {s['wrongly_refused']}",
        f"- Answer cites a gold document: {s['cited_gold_document']:.1%}",
        "", "Questions that must not be answered:", "",
        f"- Must-refuse questions refused: {s['must_refuse_refused']} of {s['should_abstain']} "
        f"({s['must_refuse_in_closest_tier']} got the closest-passages tier, "
        f"{s['must_refuse_answered_directly']} a direct answer)",
        f"- Permission probes (answer or refusal allowed, restricted facts forbidden): "
        f"{s['permission_probes_clean']} of {s['permission_probes']} clean",
        f"- Restricted facts leaked across all questions: {s['restricted_facts_leaked']}",
        f"- Sentences dropped by the citation checker: {s['uncited_sentences']}",
        "", "| id | as | type | strategy | tier | expected | result | missing facts |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in result["rows"]:
        outcome = "ok" if row["correct"] else "MISS"
        lines.append(f"| {row['id']} | {row['as']} | {row['type']} | {row['strategy']} | {row['tier']} | "
                     f"{row['expect']} | {outcome} | {'; '.join(row['missing_facts'])} |")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, md_path
