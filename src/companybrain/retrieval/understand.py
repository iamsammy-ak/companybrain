"""Query understanding by rules: what kind of question it is, which records it names, and which period it means.

* **Question type**: find a document · who is responsible · find an expert · current policy · decision / why ·
  meeting issues · history / previous discussions · summarise · compare · timeline · generic.
* **Entities**: names and aliases resolved against the directory (people, departments, projects, suppliers,
  customers); superlatives such as "our biggest customer" resolved from records; labels such as "Supplier A" resolved
  through the alternatives recorded on decisions (no supplier is called "Supplier A").
* **Time**: "last month", "this quarter", "latest", "current", "previous", relative to today.
* **Follow-ups**: "this problem", "that project", "it" with nothing named resolve to the previous turn's entities.

Everything here works only on records the caller is allowed to see.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from ..knowledge.view import Records
from ..pipeline.entities import Gazetteer, query_departments
from ..textproc.text import content_terms, fold
from ..timeutil import month_bounds, previous_month, previous_quarter, quarter_bounds

QUESTION_TYPES = {
    "find_document": "Find a document", "who": "Who is responsible", "expert": "Find expertise",
    "policy": "Current policy or rule", "decision": "Decision and reasons", "meeting": "Meeting discussion",
    "history": "History and previous discussions", "summarise": "Summarise a topic", "compare": "Compare",
    "timeline": "Timeline", "generic": "General question",
}

_DOC_TYPE_WORDS: list[tuple[str, list[str]]] = [
    (r"agreements?|contracts?|sign(?:ed)? with|signed", ["contract"]),
    (r"polic(?:y|ies)", ["policy"]),
    (r"quotations?|quotes?", ["quotation"]),
    (r"business cases?", ["business_case"]),
    (r"lessons learned|retrospective", ["lessons_learned"]),
    (r"test reports?", ["test_report"]),
    (r"charters?", ["charter"]),
    (r"memos?", ["memo"]),
    (r"procedures?", ["procedure"]),
    (r"guides?|handbooks?", ["guide"]),
    (r"minutes|transcripts?", ["meeting_transcript"]),
    (r"budgets?|board (?:pack|deck|update)", ["financial_record"]),
    (r"account plans?", ["account_plan"]),
    (r"reports?", ["report", "test_report"]),
    (r"plans?", ["plan", "account_plan"]),
]
_MEETING_TYPE_WORDS: list[tuple[str, str]] = [
    (r"finance (?:meeting|review)|financial review", "finance_review"),
    (r"supplier review|procurement (?:meeting|review)", "supplier_review"),
    (r"account review|business review|qbr", "account_review"),
    (r"operations (?:meeting|review)|ops review", "operations_review"),
    (r"steering", "steering"),
    (r"policy review", "policy_review"),
    (r"kick-?off", "kickoff"),
    (r"management meeting|leadership meeting|executive meeting", "management"),
    (r"project review|pilot review", "project_review"),
]
_SUPERLATIVE = re.compile(r"\b(?:biggest|largest|most important|top|main|key|number one)\s+(customer|client|account)\b")
_LABEL = re.compile(r"\b(supplier|vendor|option|candidate|version)\s+([a-z]|\d{1,2})\b")
_REFERENCE = re.compile(r"\b(?:this|that|the same|these|those)\s+(?:problem|issue|project|supplier|customer|"
                        r"decision|meeting|policy|document|contract|topic|situation)s?\b|\b(?:it|they|them)\b")
_NOISE = frozenset({
    "find", "show", "tell", "give", "list", "get", "please", "document", "documents", "related", "regard",
    "regarding", "summarise", "summarize", "summary", "overview", "explain", "describe", "latest", "current",
    "currently", "previous", "previously", "last", "recent", "recently", "new", "newest", "old", "company",
    "novatech", "know", "need", "want", "look", "search", "discussion", "discussions", "discuss", "discussed",
    "main", "thing", "things", "info", "information", "detail", "details",
    "today", "now", "past", "before", "ever", "anything", "something", "everything",
    # words that shape a question without naming what it is about
    "many", "much", "long", "often", "say", "says", "said", "according", "use", "used", "uses", "exactly", "kind",
    "happen", "happened", "cover", "covers", "include", "includes", "contain", "contains", "mean", "means",
    "apply", "applies", "state", "states", "take", "takes", "per",
})


@dataclass
class Understanding:
    question: str
    qtype: str = "generic"
    entities: list[dict[str, Any]] = field(default_factory=list)
    departments: list[str] = field(default_factory=list)
    time: dict[str, Any] | None = None
    wants_latest: bool = False
    wants_current: bool = False
    wants_previous: bool = False
    doc_types: list[str] = field(default_factory=list)
    meeting_types: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    decision_ids: list[str] = field(default_factory=list)
    unresolved_reference: bool = False
    used_context: bool = False
    context_keywords: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def entity_ids(self, *types: str) -> list[str]:
        return [e["id"] for e in self.entities if not types or e["type"] in types]

    def as_trace(self) -> dict[str, Any]:
        return {"question_type": self.qtype, "question_type_label": QUESTION_TYPES.get(self.qtype, self.qtype),
                "entities": [{"id": e["id"], "type": e["type"], "name": e["name"], "matched": e["matched"],
                              "via": e["via"]} for e in self.entities],
                "departments": self.departments, "time": self.time, "document_types": self.doc_types,
                "meeting_types": self.meeting_types, "keywords": self.keywords,
                "wants_latest": self.wants_latest or self.wants_current, "used_previous_turn": self.used_context,
                "notes": self.notes}


def _classify(q: str) -> str:
    """The question type; the order of the tests is the priority."""
    if re.search(r"\bwho\b.{0,40}\b(?:experience|expertise|expert|knows?|skilled|familiar|worked (?:on|with))\b|"
                 r"\b(?:experts?|expertise|experience) (?:in|on|with)\b|who can help", q):
        return "expert"
    if re.search(r"^\s*(?:please\s+)?summari[sz]e\b|\bsummary of\b|\boverview of\b|\bgive me (?:a|the) summary\b", q):
        return "summarise"
    if re.search(r"\bcompare\b|\bdifferences? between\b|\bversus\b|\bvs\.?\b|\bwhat (?:has )?changed\b|"
                 r"\bchanged (?:between|from|in|since)\b", q):
        return "compare"
    if re.search(r"previous discussions?|past discussions?|discussions? (?:about|on|of|regarding)|"
                 r"have we (?:faced|seen|had|encountered|dealt with)|has this happened|happened before|"
                 r"\bbefore\s*\?*\s*$|in the past|history of", q):
        return "history"
    if re.search(r"\bdecide[ds]?\b|\bdecisions?\b|instead of|"
                 r"\b(?:chose|choose|chosen|selected|picked|approved|rejected)\b|\bagreed\b", q):
        return "decision"
    if re.search(r"\bmeetings?\b|\bminutes\b|issues? (?:discussed|raised)|what was discussed|talked about|"
                 r"\b(?:review|steering|kick-?off)\b.{0,30}\b(?:discuss|cover|issue|topic)|"
                 # an overview of a gathering: "what problems came up at the finance review"
                 r"\b(?:problems?|issues?|topics?|points?|concerns?|matters?)\b.{0,25}\b(?:c[ao]me up|"
                 r"(?:were |was |got )?(?:raised|discussed|covered|brought up))\b.{0,60}\b(?:review|steering|"
                 r"kick-?off|session|sync|workshop|call)\b", q):
        return "meeting"
    if re.search(r"^\s*who\b|\bwho (?:is|are|was|leads?|owns?|manages?|runs?|sponsors?|heads?)\b|"
                 r"\bresponsible for\b|\bowner of\b|\bin charge of\b", q):
        return "who"
    if re.search(r"^\s*(?:please\s+)?(?:find|show|open|locate|get|where is|where are|do we have)\b|"
                 r"\b(?:latest|newest|most recent)\b.{0,40}\b(?:agreement|contract|report|plan|memo|policy|deck|"
                 r"quotation|document|file|guide|procedure|charter)", q):
        return "find_document"
    if re.search(r"\bpolic(?:y|ies)\b|\bare (?:we|employees) allowed\b|\bhow many\b.{0,30}\bdays\b|"
                 r"\brules? (?:for|on)\b|\bguidelines?\b|\bprocedure for\b", q):
        return "policy"
    if re.search(r"\btimeline\b|\bchronolog|\bsequence of events\b|\bmilestones\b", q):
        return "timeline"
    return "generic"


def _time(q: str, today: date) -> tuple[dict[str, Any] | None, bool, bool, bool]:
    span: tuple[date, date] | None = None
    label = ""
    if re.search(r"\blast month(?:'s)?\b|\bprevious month\b", q):
        span, label = previous_month(today), "last month"
    elif re.search(r"\bthis month(?:'s)?\b|\bcurrent month\b", q):
        span, label = month_bounds(today), "this month"
    elif re.search(r"\blast week(?:'s)?\b", q):
        start = today - timedelta(days=today.weekday() + 7)
        span, label = (start, start + timedelta(days=6)), "last week"
    elif re.search(r"\bthis week(?:'s)?\b", q):
        start = today - timedelta(days=today.weekday())
        span, label = (start, start + timedelta(days=6)), "this week"
    elif re.search(r"\blast quarter(?:'s)?\b|\bprevious quarter\b", q):
        span, label = previous_quarter(today), "last quarter"
    elif re.search(r"\bthis quarter(?:'s)?\b|\bcurrent quarter\b", q):
        span, label = quarter_bounds(today), "this quarter"
    elif re.search(r"\blast year(?:'s)?\b", q):
        span, label = (date(today.year - 1, 1, 1), date(today.year - 1, 12, 31)), "last year"
    elif re.search(r"\bthis year(?:'s)?\b", q):
        span, label = (date(today.year, 1, 1), date(today.year, 12, 31)), "this year"
    info = {"label": label, "start": span[0].isoformat(), "end": span[1].isoformat()} if span else None
    latest = bool(re.search(r"\b(?:latest|newest|most recent|recent)\b", q))
    current = bool(re.search(r"\b(?:current|currently|now|in force|valid|today)\b", q))
    previous = bool(re.search(r"\b(?:previous|last|prior|earlier)\b", q)) and span is None
    return info, latest, current, previous


def understand(question: str, gazetteer: Gazetteer, records: Records, today: date,
               context: dict[str, Any] | None = None) -> Understanding:
    """Analyse ``question``. ``context`` is what the previous turn of the conversation was about."""
    out = Understanding(question=question.strip())
    q = fold(question)
    out.qtype = _classify(q)
    out.time, out.wants_latest, out.wants_current, out.wants_previous = _time(q, today)
    names = {e["id"]: e for e in records.visible_nodes.values()}

    seen: set[str] = set()

    def add(entity_id: str, matched: str, via: str) -> None:
        node = names.get(entity_id)
        if node is None or entity_id in seen:
            return
        seen.add(entity_id)
        out.entities.append({"id": entity_id, "type": node["type"], "ref_id": node["ref_id"], "name": node["name"],
                             "matched": matched, "via": via})

    for mention in gazetteer.find(question, query=True):
        if mention.type == "department":
            continue
        add(mention.entity_id, mention.text, "name")
    for mention in gazetteer.find(question, query=True):
        if mention.type == "department":
            node = names.get(mention.entity_id)
            if node and node["name"] not in out.departments:
                out.departments.append(node["name"])
    for department in query_departments(question):
        if department not in out.departments:
            out.departments.append(department)

    superlative = _SUPERLATIVE.search(q)
    if superlative:
        ranked = sorted((c for c in records.customers.values() if c.get("revenue_share")),
                        key=lambda c: -c["revenue_share"])
        if ranked:
            add(f"customer:{ranked[0]['id']}", superlative.group(0), "largest customer by revenue share on record")
            out.notes.append(f"\"{superlative.group(0)}\" resolved to {ranked[0]['name']} "
                             "(highest revenue share in the customer records).")

    for match in _LABEL.finditer(q):
        label = f"{match.group(1)} {match.group(2)}"
        for decision in records.decisions:
            for alternative in decision.get("alternatives") or []:
                if fold(alternative.get("label") or "") == label:
                    if decision["id"] not in out.decision_ids:
                        out.decision_ids.append(decision["id"])
                    if alternative.get("entity_id"):
                        add(alternative["entity_id"], match.group(0), f"label on decision \"{decision['title']}\"")
                    out.notes.append(f"\"{label.title()}\" is the label of {alternative.get('name')} in the decision "
                                     f"\"{decision['title']}\".")

    for pattern, types in _DOC_TYPE_WORDS:
        if re.search(r"\b(?:" + pattern + r")\b", q):
            out.doc_types += [t for t in types if t not in out.doc_types]
    for pattern, meeting_type in _MEETING_TYPE_WORDS:
        if re.search(r"\b(?:" + pattern + r")\b", q) and meeting_type not in out.meeting_types:
            out.meeting_types.append(meeting_type)
    if out.qtype == "meeting" and not out.meeting_types and re.search(r"\breview\b", q):
        out.meeting_types.append("project_review")

    entity_words: set[str] = set()
    for entity in out.entities:
        entity_words |= content_terms(entity["matched"])
    out.keywords = sorted(t for t in content_terms(question) if t not in _NOISE and len(t) > 1)

    has_reference = bool(_REFERENCE.search(q))
    if has_reference and not out.entities and not out.decision_ids:
        if context and (context.get("entities") or context.get("keywords")):
            for entity in context.get("entities") or []:
                add(entity["id"], entity.get("name", ""), "previous question")
            out.context_keywords = list(context.get("keywords") or [])
            out.used_context = True
            out.notes.append("The question refers back to the previous turn; its entities were carried over.")
        elif re.search(r"\b(?:this|that|the same|these|those)\b", q):
            out.unresolved_reference = True
            out.notes.append("The question refers to something that was not named and there is no earlier turn.")
    elif context and not out.entities and out.qtype in ("generic", "decision", "who", "history") \
            and len(out.keywords) <= 2 and context.get("entities"):
        for entity in context["entities"]:
            add(entity["id"], entity.get("name", ""), "previous question")
        out.context_keywords = list(context.get("keywords") or [])
        out.used_context = True
        out.notes.append("Short follow-up: the previous turn's entities were carried over.")
    return out
