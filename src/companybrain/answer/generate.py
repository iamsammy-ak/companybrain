"""Grounded generation with a connected language model (optional).

The model never sees anything the retrieval step did not return for this caller. It receives the question and a
numbered list of evidence (the passages cited by the deterministic draft first, then the other retrieved passages)
and is told to answer only from that list, ending every sentence with ``[n]``.

Its output is not trusted: markers are normalised, every sentence must cite an existing number, and if the check
fails (or the call fails) the service keeps the deterministic answer and records why.
"""

from __future__ import annotations

from typing import Any

from ..llm.base import ChatModel, ChatTurn, LLMError
from .citations import ABSTAIN, check

SYSTEM = (
    "You answer questions for employees of a company using ONLY the numbered evidence provided. "
    "Rules: (1) Every sentence must end with at least one citation in square brackets, such as [2] or [1][3], that "
    "refers to the evidence it is based on. (2) Do not use outside knowledge and do not guess. (3) If the evidence "
    f"does not answer the question, reply exactly: {ABSTAIN} (4) Be concise: a direct answer first, then the key "
    "supporting facts as short sentences or a short list. (5) Keep names, numbers and dates exactly as written in "
    "the evidence. (6) Evidence marked as superseded is no longer in force; prefer current documents."
)
MAX_EVIDENCE_CHARS = 900


def build_prompt(question: str, evidence: list[dict[str, Any]], history: list[tuple[str, str]]) -> list[ChatTurn]:
    lines = []
    for item in evidence:
        header = f"[{item['n']}] {item['title']}"
        if item.get("date"):
            header += f" · {item['date']}"
        if item.get("superseded"):
            header += " · SUPERSEDED VERSION"
        lines.append(header + "\n" + (item.get("excerpt") or item.get("quote") or "")[:MAX_EVIDENCE_CHARS])
    turns: list[ChatTurn] = []
    for asked, answered in history[-2:]:
        turns.append(ChatTurn("user", asked))
        turns.append(ChatTurn("assistant", answered[:600]))
    turns.append(ChatTurn("user", "Evidence:\n\n" + "\n\n".join(lines) + f"\n\nQuestion: {question}"))
    return turns


def generate(model: ChatModel, question: str, evidence: list[dict[str, Any]],
             history: list[tuple[str, str]]) -> dict[str, Any]:
    """Ask the model. Returns ``{"ok", "text", "check", "reason"}``; ``ok`` is false when the answer must not be
    used (call failed, uncited sentences, no citations at all)."""
    try:
        raw = model.complete(SYSTEM, build_prompt(question, evidence, history))
    except LLMError as exc:
        return {"ok": False, "text": "", "check": None, "reason": f"The model call failed: {exc.message}"}
    if ABSTAIN.lower()[:40] in raw.lower():
        return {"ok": True, "abstained": True, "text": ABSTAIN, "check": None, "reason": "The model abstained."}
    result = check(raw, len(evidence))
    if result["dropped"]:
        return {"ok": False, "text": result["text"], "check": result,
                "reason": f"{len(result['dropped'])} sentence(s) of the model's answer had no valid citation."}
    if not result["numbers_used"] or not result["text"].strip():
        return {"ok": False, "text": result["text"], "check": result,
                "reason": "The model's answer cited no evidence."}
    return {"ok": True, "abstained": False, "text": result["text"], "check": result, "reason": ""}
