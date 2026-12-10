"""Document classification by weighted keyword rules (no model).

The document type and the owning department are scored from three places with different weights: the title and
file name (strongest), the headings, and the body (each cue counted at most a few times so one long section cannot
decide alone). The method is recorded with the result as ``rules`` so the UI can say how a label was produced.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from functools import lru_cache

DOC_TYPES: dict[str, str] = {
    "policy": "Policy",
    "contract": "Contract",
    "quotation": "Quotation",
    "report": "Report",
    "memo": "Memo",
    "plan": "Plan",
    "business_case": "Business case",
    "charter": "Project charter",
    "meeting_transcript": "Meeting transcript",
    "procedure": "Procedure",
    "guide": "Guide",
    "spreadsheet": "Spreadsheet",
    "presentation": "Presentation",
    "account_plan": "Account plan",
    "lessons_learned": "Lessons learned",
    "test_report": "Test report",
    "hr_record": "HR record",
    "financial_record": "Financial record",
    "communication": "Message export",
    "other": "Other",
}

# (pattern, weight). Patterns are matched case-insensitively on word boundaries.
_TYPE_RULES: dict[str, list[tuple[str, float]]] = {
    "policy": [(r"policy", 3.0), (r"policies", 1.5), (r"must", 0.3), (r"is not permitted", 0.6),
               (r"policy owner", 1.5), (r"applies to all", 0.8), (r"compliance", 0.3)],
    "contract": [(r"agreement", 3.0), (r"contract", 2.0), (r"the parties", 1.5), (r"hereinafter", 1.5),
                 (r"governing law", 1.5), (r"termination", 0.8), (r"payment terms", 0.8), (r"liability", 0.8),
                 (r"signed for and on behalf", 1.5)],
    "quotation": [(r"quotation", 3.5), (r"quote", 1.5), (r"unit price", 1.2), (r"validity of (?:this )?offer", 1.5),
                  (r"we are pleased to offer", 1.5)],
    "report": [(r"report", 2.0), (r"findings", 0.8), (r"status", 0.6), (r"evaluation", 1.2), (r"results", 0.4)],
    "memo": [(r"memo", 3.0), (r"memorandum", 3.0), (r"to:", 0.4), (r"from:", 0.4), (r"subject:", 0.6)],
    "plan": [(r"plan", 2.0), (r"roadmap", 1.2), (r"milestones?", 0.8), (r"timeline", 0.6), (r"cutover", 1.0),
             (r"architecture", 0.8), (r"wave \d", 0.5)],
    "business_case": [(r"business case", 4.0), (r"return on investment", 1.0), (r"payback", 1.0),
                      (r"investment", 0.5), (r"market opportunity", 1.0)],
    "charter": [(r"charter", 4.0), (r"project objectives?", 1.0), (r"success criteria", 1.0), (r"in scope", 0.6)],
    "meeting_transcript": [(r"attendees", 2.0), (r"agenda", 1.5), (r"transcript", 3.0), (r"minutes", 2.0),
                           (r"meeting", 1.2), (r"action:", 0.8), (r"decision:", 0.8), (r"chair", 0.6)],
    "procedure": [(r"procedure", 3.5), (r"step \d", 0.8), (r"working day \d", 1.0), (r"checklist", 1.0),
                  (r"responsible:", 0.6)],
    "guide": [(r"guide", 3.0), (r"handbook", 3.0), (r"how to", 1.0), (r"welcome", 0.8), (r"your first", 1.0)],
    "account_plan": [(r"account plan", 4.5), (r"account review", 2.0), (r"qbr", 3.0),
                     (r"quarterly business review", 3.0), (r"renewal", 0.6), (r"key account", 1.0)],
    "lessons_learned": [(r"lessons learned", 5.0), (r"what went well", 1.5), (r"what we would do differently", 1.5),
                        (r"retrospective", 2.0), (r"post-implementation", 1.5)],
    "test_report": [(r"test report", 4.5), (r"validation", 1.0), (r"test results?", 1.5), (r"pass(?:ed)?", 0.3),
                    (r"defect rate", 0.6), (r"test cases?", 1.0)],
    "hr_record": [(r"payroll", 3.0), (r"salary", 1.5), (r"compensation", 1.5), (r"employee relations", 3.0),
                  (r"disciplinary", 2.0), (r"case file", 2.0)],
    "financial_record": [(r"budget", 2.0), (r"board update", 2.5), (r"board pack", 3.0), (r"forecast", 1.0),
                         (r"receivables", 1.2), (r"provision", 1.0), (r"actuals?", 0.8), (r"variance", 0.8)],
    "communication": [(r"channel export", 4.0), (r"#[a-z][a-z0-9-]+", 1.0), (r"mailbox", 2.0), (r"subject:", 0.8),
                      (r"thread", 0.8), (r"message export", 4.0)],
}

_DEPARTMENT_RULES: dict[str, list[tuple[str, float]]] = {
    "Finance": [(r"finance", 2.5), (r"budget", 1.5), (r"invoice", 1.0), (r"receivables", 1.5),
                (r"month-end", 2.0), (r"close", 0.4), (r"accounts payable", 1.5), (r"forecast", 0.8),
                (r"capex", 1.0), (r"opex", 1.0), (r"expense", 1.5), (r"board", 0.8)],
    "HR": [(r"\bhr\b", 2.5), (r"human resources", 2.5), (r"remote working", 2.0), (r"onboarding", 2.0),
           (r"recruit\w*", 1.0), (r"payroll", 2.0), (r"employees?", 0.5), (r"people team", 2.0),
           (r"new joiners?", 1.5), (r"anchor day", 1.5), (r"salary", 1.5)],
    "Procurement": [(r"procurement", 2.5), (r"supplier", 1.5), (r"purchase orders?", 1.5), (r"sourcing", 1.5),
                    (r"quotation", 1.2), (r"supply agreement", 2.0), (r"buyer", 1.0), (r"requisition", 1.5),
                    (r"tender", 1.0), (r"supplier master", 1.5)],
    "Engineering": [(r"engineering", 2.5), (r"firmware", 1.5), (r"hardware", 1.2), (r"architecture", 1.2),
                    (r"cloud", 1.0), (r"migration", 0.8), (r"sensor", 1.0), (r"pcb", 1.0), (r"platform", 0.6),
                    (r"validation", 0.8), (r"devops", 1.5), (r"data platform", 1.5)],
    "Sales": [(r"sales", 2.5), (r"customer", 1.0), (r"account", 0.8), (r"renewal", 1.2), (r"pipeline", 1.0),
              (r"expansion", 1.0), (r"market", 0.8), (r"discount", 1.0), (r"revenue", 0.6), (r"rollout", 0.6)],
    "Operations": [(r"operations", 2.5), (r"warehouse", 1.5), (r"logistics", 1.5), (r"deliver(?:y|ies)", 1.0),
                   (r"iso 27001", 1.5), (r"facilities", 1.2), (r"fulfilment", 1.5), (r"information security", 1.5),
                   (r"quality audit", 1.2), (r"shipments?", 1.0)],
}

_SPEAKER_LINE = re.compile(r"^[A-Z][a-zà-ÿ'’-]+(?: [A-Z][a-zà-ÿ'’-]+){1,2}(?: \([^)\n]{1,60}\))?: \S", re.MULTILINE)
_ATTENDEES_LINE = re.compile(r"^(?:Attendees|Participants|Present)\s*:", re.IGNORECASE | re.MULTILINE)
_HEADING_LINE = re.compile(r"^#{1,6}\s+(.+)$", re.MULTILINE)
_BODY_CAP = 4


@lru_cache(maxsize=512)
def _compiled(pattern: str) -> re.Pattern[str]:
    return re.compile(r"(?<![\w])" + pattern + r"(?![\w])", re.IGNORECASE)


def _count(pattern: str, text: str) -> int:
    return len(_compiled(pattern).findall(text)) if text else 0


def _score(rules: dict[str, list[tuple[str, float]]], title: str, headings: str, body: str) -> Counter[str]:
    scores: Counter[str] = Counter()
    for label, patterns in rules.items():
        total = 0.0
        for pattern, weight in patterns:
            if _count(pattern, title):
                total += 3.0 * weight
            total += 1.5 * weight * min(_count(pattern, headings), 2)
            total += 0.5 * weight * min(_count(pattern, body), _BODY_CAP)
        if total:
            scores[label] = total
    return scores


def _confidence(scores: Counter[str]) -> float:
    ranked = scores.most_common(2)
    if not ranked:
        return 0.0
    top = ranked[0][1]
    second = ranked[1][1] if len(ranked) > 1 else 0.0
    return round(top / (top + second + 1.0), 2)


def classify_type(title: str, filename: str, ext: str, text: str) -> tuple[str, float]:
    """``(doc_type, confidence)`` from keyword rules; falls back to the format for sheets and decks."""
    name = re.sub(r"[_\-.]+", " ", filename)
    headings = "\n".join(_HEADING_LINE.findall(text))
    scores = _score(_TYPE_RULES, f"{title}\n{name}", headings, text[:20000])
    speaker_lines = len(_SPEAKER_LINE.findall(text))
    has_attendees = bool(_ATTENDEES_LINE.search(text[:3000]))
    if speaker_lines >= 4 and has_attendees:
        # Structure beats vocabulary: an attendee list followed by speaker turns is a meeting record, whatever
        # the meeting was about ("HR Policy Review", "Account Review").
        return "meeting_transcript", 0.95
    if speaker_lines >= 5:
        scores["meeting_transcript"] += 4.0 + min(speaker_lines, 20) * 0.6
    if ext in (".xlsx", ".csv"):
        scores["spreadsheet"] += 8.0
    if ext == ".pptx":
        scores["presentation"] += 5.0
    if not scores:
        return "other", 0.0
    label, top = scores.most_common(1)[0]
    if top < 2.0:
        return "other", 0.0
    return label, _confidence(scores)


def classify_department(title: str, filename: str, text: str, people_departments: Iterable[str] = (),
                        fallback: str = "", bias: dict[str, float] | None = None) -> tuple[str, float]:
    """``(department, confidence)``: keyword rules plus the departments of the people named in the text.

    ``bias`` adds weight from what is already known about the document (a supplier contract belongs to
    Procurement even when it is about logistics)."""
    name = re.sub(r"[_\-.]+", " ", filename)
    headings = "\n".join(_HEADING_LINE.findall(text))
    scores = _score(_DEPARTMENT_RULES, f"{title}\n{name}", headings, text[:20000])
    mentioned = Counter(d for d in people_departments if d)
    total = sum(mentioned.values())
    for department, n in mentioned.items():
        scores[department] += 3.0 * n / total
    for department, weight in (bias or {}).items():
        scores[department] += weight
    if not scores:
        return fallback, 0.0
    label, top = scores.most_common(1)[0]
    if top < 1.5:
        return fallback, 0.0
    return label, _confidence(scores)


def meeting_type(title: str) -> str:
    """A coarse meeting type from the title (used to answer "the previous project review")."""
    lowered = title.lower()
    rules = [
        ("finance_review", ("finance review", "financial review", "finance meeting")),
        ("supplier_review", ("supplier review", "sourcing review", "vendor review")),
        ("account_review", ("account review", "qbr", "business review")),
        ("operations_review", ("operations review", "ops review")),
        ("steering", ("steering",)),
        ("policy_review", ("policy review",)),
        ("kickoff", ("kickoff", "kick-off")),
        ("management", ("management meeting", "leadership", "executive", "board")),
        ("project_review", ("project review", "pilot review", "review")),
    ]
    for label, cues in rules:
        if any(cue in lowered for cue in cues):
            return label
    return "meeting"
