"""Deterministic answer composition: structured facts first, then extractive synthesis, or abstention.

Nothing here writes free text about the company. An answer is assembled from two kinds of material, both limited to
what the caller may see:

* **records** (who leads a project, a decision with its alternatives, a meeting's topics, the current version of a
  policy), each cited to the passage the record came from, or to the record itself when no passage exists;
* **quoted sentences** from the retrieved passages, chosen by how much of the question they cover.

Every statement carries at least one citation; a statement that cannot be cited is not emitted. The extractive path
ends in one of three replies: a direct answer, the labelled "closest passages" (a passage is about the subject but no
statement answers the question), or the refusal sentence when the question's informative terms do not occur together
in anything the caller may see.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..knowledge.people import expertise_search
from ..knowledge.view import Records
from ..pipeline import intelligence
from ..pipeline.classify import DOC_TYPES
from ..retrieval import lexicon
from ..retrieval.retrieve import OLD_VERSION, Retrieval, coverage_of, question_pairs
from ..retrieval.understand import Understanding
from ..textproc.text import (
    content_terms,
    fold,
    is_near_duplicate,
    light_stem,
    sentence_spans,
    shingles,
    tokenize,
)
from ..timeutil import long_date, parse_day
from .citations import ABSTAIN, CitationBook

if TYPE_CHECKING:
    from ..runtime import Brain

# The thresholds below were tuned on the development question set (evals/questions_dev.jsonl) and adjusted against
# the first independent set (evals/questions_heldout1.jsonl); both sets have been seen. "Share" is the idf-weighted
# share of the question's informative terms, each counted in any of its forms (see retrieval/lexicon.py).
#: Minimum share that the best passage must contain for a structured handler to answer from it.
MIN_COVERAGE = 0.55
#: Minimum share that the best single sentence must contain, counting its section heading in full and its
#: document's title for half, when a phrase of the question also occurs in the evidence.
MIN_ANSWER_COVERAGE = 0.5
#: Share at which the best single sentence is enough on its own, phrase or not.
STRONG_SENTENCE_COVERAGE = 0.65
#: Minimum share for a single sentence to be quoted.
MIN_SENTENCE_COVERAGE = 0.2
#: The other way into the "closest passages" tier, for questions asked in words the documents do not use: at
#: least this many of the question's terms stand together in one place, and together they weigh at least
#: MIN_TOGETHER_MASS times a word that occurs in no passage at all.
MIN_TOGETHER_TERMS = 3
MIN_TOGETHER_MASS = 1.25
#: Minimum share that the best passage, and within a passage three neighbouring sentences read with their
#: heading and title, must contain for the "closest passages" tier: the question's terms stand together in one
#: place, but no sentence states the answer.
MIN_CLOSEST_COVERAGE = 0.6
#: A third way into that tier: at least this share of the question's term weight stands in the title or heading
#: of one passage and again in its text, so the passage is about the subject of the question.
MIN_ABOUT_COVERAGE = 0.5
#: With local embeddings active, how much lower that share may be when the same passage is also the nearest one
#: in meaning. Dense similarity only ever supports answering; it is never a reason to refuse.
DENSE_RELIEF = 0.1
#: Added to the score of a sentence that can hold the kind of answer asked for (a figure, a person, a rule).
ANSWER_TYPE_BONUS = 0.25
#: Selection of several sentences: weight of question terms a sentence covers first, and the mark-down for a
#: sentence that covers nothing new.
NOVELTY_WEIGHT = 1.0
REPEAT_PENALTY = 0.15
CLOSEST_CONFIDENCE = 0.3
#: A question of one informative term that no passage has as its subject is offered as the closest passages only
#: when at most this many documents mention the term; mentions scattered over more documents are refused.
MAX_MENTION_DOCUMENTS = 2
#: A statement that covers this share of the question covers all of it.
FULL_COVERAGE = 0.999
#: Least information, in units of one rare word (a word no passage contains), that a statement must share with
#: the question to answer it directly when no phrase, heading or title ties it to the question.
MIN_SHARED_INFORMATION = 1.0
#: Ceiling of the confidence (below "high") of a direct answer whose best sentence shares a single term with the
#: question and stands in no document that is about the subject.
MAX_THIN_CONFIDENCE = 0.7
CLOSEST_STRATEGY = "closest_passages"
#: A list item of up to this many words is one statement, even when it holds several short sentences.
MAX_ITEM_WORDS = 45
CLOSEST_LEAD = "I couldn't find a direct statement of this; these are the closest passages you have access to:"
MAX_QUOTES = 4
MAX_CLOSEST = 3
MAX_ROWS = 6
_RULE_CUE = re.compile(r"\b(?:may|must|need|needs|limited|allowed|not permitted|required|requires|are|is)\b",
                       re.IGNORECASE)
_SKIP_SECTION = re.compile(r"purpose|review|introduction|scope|what changed|background|definitions|welcome|"
                           r"compliance", re.IGNORECASE)
_HISTORY_CUE = re.compile(r"\bbefore\b|last year|previous|again|same pattern|in the past|happened|faced|"
                          r"what solved|solved it|then was", re.IGNORECASE)
_LINE_LABEL = re.compile(r"^(?:-\s*)?(?:Action|Follow-up|Risk|Decision|Date|Chair|Attendees|Agenda|Subject|To|From|"
                         r"Classification|Parties|Speaker notes)\s*:", re.IGNORECASE)
_LIST_ITEM = re.compile(r"\s*(?:[-*•]|\d{1,2}[.)])\s+\S")
#: Words that ask who holds a role, and the nouns that stand for a project: a "who" question made only of these
#: and the project's name asks for the lead and the sponsor; anything else asks about a part of the project.
_ROLE_TERMS = frozenset("""lead led manag run ran head responsibl sponsor owner own charg project contact person
                           team rollout implementation programm initiativ effort work accountabl overse""".split())
#: A document named in a question: a determiner, one to five words, and a word for a kind of document that ends
#: the phrase ("the payroll summary", "our Helvetia master supply agreement says"). "The salary review budget"
#: names no document: the kind word is followed by the noun the question is about.
_DOCUMENT_KINDS = (r"summary|summaries|workbook|spreadsheet|sheet|report|agreement|contract|memo|memorandum|deck|"
                   r"presentation|slides|policy|guide|guideline|handbook|manual|procedure|charter|checklist|"
                   r"register|record|records|log|minutes|transcript|brief|briefing|note|notes|quotation|document|"
                   r"file|paper|business case")
_NAMED_DOCUMENT = re.compile(
    r"\b(?:the|our|this|that|its|their)\s+((?:[\w&'/.-]+\s+){1,5}?)(" + _DOCUMENT_KINDS + r")\b"
    r"(?=\s*(?:[?.!,;:]|$|(?:says?|said|states?|stated|shows?|showed|lists?|mentions?|contains?|includes?|covers?|"
    r"recommends?|concludes?|proposes?|describes?|explains?|about|on|for|of|from|in|regarding|is|was|are|were|"
    r"do|does|did|has|have|had|and|or)\b))")
#: Kinds that say nothing a title would repeat, and kinds that are a type of document and not a title word.
_GENERIC_KINDS = frozenset({"document", "file", "paper", "note", "notes", "record", "records"})
_KIND_TYPES = {"workbook": "spreadsheet", "spreadsheet": "spreadsheet", "sheet": "spreadsheet",
               "deck": "presentation", "presentation": "presentation", "slides": "presentation",
               "minutes": "meeting_transcript", "transcript": "meeting_transcript"}
#: Words that can stand inside such a phrase without being part of the name.
_NAME_FILLERS = frozenset(light_stem(w) for w in """latest newest current previous last recent new old first
    final draft full whole entire own same company novatech internal official signed approved main""".split())
_CAUSAL_CUE = re.compile(r"\b(?:because|cause[sd]?|due to|reason|meant that|led to|so that|as a result|"
                         r"result(?:s|ed)? (?:in|from)|until)\b", re.IGNORECASE)
_QUANTITY = (r"amount|percentage|share|budget|price|cost|rate|limit|date|deadline|number|size|forecast|level|"
             r"value|discount|fee|total|sum|target|threshold|maximum|minimum|cap|duration|period|term|terms|"
             r"allowance|salary|balance|volume|count|quota")
_EXPECTS_NUMBER = re.compile(r"\bhow (?:much|many|long|often|quickly|soon|far|old|big|large|high|late|frequently)\b|"
                             r"\bwhen\b|\b(?:what|which)\b(?: \w+){0,4}? (?:" + _QUANTITY + r")\b")
_NUMBER_WORD = (r"one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|sixty|"
                r"ninety|hundred|thousand|million|half|twice|double|quarter|third|once|daily|weekly|monthly|"
                r"quarterly|annually|yearly")
_FIGURE = re.compile(r"\d|\b(?:" + _NUMBER_WORD + r")\b", re.IGNORECASE)
_PERSON_LIKE = re.compile(r"\b[A-Z][a-zà-ÿ]+ [A-Z][a-zà-ÿ]+ (?:leads?|owns?|is responsible|manages?|runs?|"
                          r"approves?|chairs?|heads?)\b|\b(?:by|with|to|from) [A-Z][a-zà-ÿ]+ [A-Z][a-zà-ÿ]+\b")
_ORGANISATION_LIKE = re.compile(r"\b[A-Z][\w&.-]+(?: [A-Z][\w&.-]+)* (?:AG|GmbH|Ltd|Inc|S\.p\.A\.|S\.r\.l\.|B\.V\.|"
                                r"OÜ|AB|AS|Lda|LLC|plc|SA|Group|Partners)\b")
_RULE_WORDS = re.compile(r"\b(?:may|must|need(?:s|ed)?|require[sd]?|only|not|never|cannot|can|allowed|permitted|"
                         r"without|unless|no|always|every|automatically|mandatory|optional)\b", re.IGNORECASE)


@dataclass
class Segment:
    text: str
    cites: list[int]


@dataclass
class Statement:
    segments: list[Segment]
    bullet: bool = True

    def render(self) -> str:
        parts = [f"{s.text} {''.join(f'[{n}]' for n in s.cites)}" for s in self.segments if s.cites]
        return ("- " if self.bullet else "") + " ".join(parts)


@dataclass
class Draft:
    strategy: str
    statements: list[Statement] = field(default_factory=list)
    confidence: float = 0.0
    basis: str = ""
    people: list[str] = field(default_factory=list)
    projects: list[str] = field(default_factory=list)
    decisions: list[str] = field(default_factory=list)
    meetings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    abstain_reason: str | None = None

    @property
    def abstained(self) -> bool:
        return not self.statements

    def text(self) -> str:
        return "\n".join(s.render() for s in self.statements) if self.statements else ABSTAIN


def statement_spans(text: str) -> list[tuple[int, int]]:
    """Sentence spans of a passage, with the sentences of one short list item kept together.

    "- Working day 6: trial balance and variance analysis. Responsible: Jonas Keller." is one statement: the
    second sentence means nothing without the first. Headings are left out."""
    spans: list[tuple[int, int]] = []
    for start, end in sentence_spans(text):
        if text[start:end].lstrip().startswith("#"):
            continue
        if spans:
            previous_start, previous_end = spans[-1]
            line_start = text.rfind("\n", 0, previous_start) + 1
            same_item = "\n" not in text[previous_end:start] and _LIST_ITEM.match(text[line_start:previous_end])
            if same_item and len(text[previous_start:end].split()) <= MAX_ITEM_WORDS:
                spans[-1] = (previous_start, end)
                continue
        spans.append((start, end))
    return spans


def _clean(sentence: str) -> str:
    return re.sub(r"^(?:[-*•]\s+|\d{1,2}[.)]\s+)", "", " ".join(sentence.split()))


def _date(value: str | None) -> str:
    day = parse_day(value)
    return long_date(day) if day else ""


def _end(text: str) -> str:
    """Make a composed clause end like a sentence (one full stop, none doubled)."""
    text = text.rstrip()
    return text if text.endswith((".", "!", "?", "”", '"')) else text + "."


class Composer:
    def __init__(self, brain: Brain, records: Records, understanding: Understanding, retrieval: Retrieval,
                 book: CitationBook) -> None:
        self.brain = brain
        self.records = records
        self.u = understanding
        self.r = retrieval
        self.book = book
        self._sentences: dict[str, list[tuple[int, int, frozenset[str]]]] = {}
        self.q_terms = set(retrieval.query_terms)
        self.weak = ""
        self.evidence: dict[str, Any] = {}
        self._name_lists: tuple[list[str], list[str]] | None = None
        self._heads: list[tuple[set[str], str, str]] | None = None
        self._named: tuple[set[str] | None] | None = None

    # ------------------------------------------------------------------ evidence helpers
    def sentences(self, document_id: str) -> list[tuple[int, int, frozenset[str]]]:
        """Body sentences of a visible document as ``(start, end, terms)`` (headings and the title block excluded)."""
        if document_id not in self._sentences:
            text = self.records.text(document_id)
            body = intelligence.header_end(text)
            out = []
            for start, end in sentence_spans(text):
                sentence = text[start:end]
                if start < body or sentence.lstrip().startswith("#") or len(sentence.split()) < 4:
                    continue
                out.append((start, end, frozenset(content_terms(sentence))))
            self._sentences[document_id] = out
        return self._sentences[document_id]

    def support(self, claim: str, document_ids: list[str | None], min_overlap: float = 0.34) \
            -> tuple[str, int, int] | None:
        """The sentence, among the given visible documents, that best supports ``claim`` (by shared terms)."""
        terms = content_terms(claim)
        if not terms:
            return None
        best: tuple[float, str, int, int] | None = None
        for document_id in dict.fromkeys(d for d in document_ids if d):
            if document_id not in self.records.documents:
                continue
            for start, end, sentence_terms in self.sentences(document_id):
                overlap = len(terms & sentence_terms) / len(terms)
                if overlap >= min_overlap and (best is None or overlap > best[0]):
                    best = (overlap, document_id, start, end)
        return (best[1], best[2], best[3]) if best else None

    def quote(self, document_id: str, start: int, end: int) -> list[Segment]:
        """The sentences of a document range as cited segments (each sentence keeps its own citation)."""
        text = self.records.text(document_id)
        segments = []
        for s, e in sentence_spans(text, start, end):
            n = self.book.span(document_id, s, e)
            if n is not None and text[s:e].strip():
                segments.append(Segment(_clean(text[s:e]), [n]))
        return segments

    def cited(self, claim: str, document_ids: list[str | None], record: tuple[str, str, str] | None = None,
              min_overlap: float = 0.34) -> list[int]:
        """Citations for a composed claim: the best supporting sentence, else the record it comes from."""
        found = self.support(claim, document_ids, min_overlap)
        if found:
            n = self.book.span(*found)
            if n is not None:
                return [n]
        if record:
            return [self.book.record(record[0], record[1], record[2], claim)]
        return []

    def relation_evidence(self, source: str, rtypes: tuple[str, ...], target: str,
                          prefer: str = "") -> tuple[str, int, int] | None:
        """A visible evidence sentence for an edge, preferring one that contains ``prefer``."""
        rows = [r for r in self.records.relations if r["source_id"] == source and r["target_id"] == target
                and r["type"] in rtypes and r["evidence_document_id"] and r["evidence_start"] is not None]
        if not rows:
            return None
        rows.sort(key=lambda r: (0 if prefer and re.search(prefer, r["evidence_quote"] or "", re.IGNORECASE) else 1,
                                 -(r["confidence"] or 0), r["id"]))
        row = rows[0]
        return row["evidence_document_id"], row["evidence_start"], row["evidence_end"]

    def person_label(self, employee_id: str | None) -> str:
        person = self.records.employees.get(employee_id or "")
        return f"**{person['name']}** ({person['title']})" if person else ""

    # ------------------------------------------------------------------ entry point
    def compose(self) -> Draft:
        handlers = {"who": self.who, "expert": self.expert, "policy": self.policy, "decision": self.decision,
                    "meeting": self.meeting, "history": self.history, "summarise": self.summarise,
                    "find_document": self.find_document}
        handler = handlers.get(self.u.qtype)
        draft = handler() if handler else None
        if draft is None:
            draft = self.extractive()
        if draft is None or draft.abstained:
            reason = draft.abstain_reason if draft is not None and draft.abstain_reason else self._why_not()
            return Draft(strategy="abstain", abstain_reason=reason, basis="No sufficiently supported evidence.")
        draft.statements = [s for s in draft.statements if any(seg.cites for seg in s.segments)]
        if not draft.statements:
            return Draft(strategy="abstain", abstain_reason="No citable evidence was found.")
        if draft.strategy in ("extractive", CLOSEST_STRATEGY, "structured:current_policy"):
            self.conflict_note(draft)
        return draft

    def _why_not(self) -> str:
        if not self.r.index.n:
            return "There are no documents you can access in this company yet."
        if not self.r.passages:
            return "No passage you can access matches the question."
        if self.weak:
            return self.weak
        missing = ", ".join(self.r.missing_terms[:4])
        return (f"The best passage covers {self.r.coverage:.0%} of the question's terms, below the "
                f"{MIN_COVERAGE:.0%} needed to answer" + (f" (not found: {missing})." if missing else "."))

    # ------------------------------------------------------------------ extractive synthesis
    def answer_type(self) -> str:
        """What kind of thing the question asks for: ``number``, ``person``, ``organisation``, ``yes_no``,
        ``reason``, ``definition`` or ``""``. Used to prefer sentences that can contain the answer."""
        q = fold(self.u.question).strip()
        if _EXPECTS_NUMBER.search(q):
            return "number"
        if re.search(r"\bwhy\b|\bwhat (?:is|was|were|are) (?:the )?(?:reasons?|causes?)\b|\bwhat caus", q):
            return "reason"
        if re.search(r"^(?:and |so |but )?who(?:m|se)?\b|\bby whom\b|\bwhich (?:person|employee|colleague|"
                     r"manager|engineer)\b", q):
            return "person"
        if re.search(r"\bwhich (?:\w+ )?(?:supplier|vendor|firm|company|provider|customer|client|carrier|agency|"
                     r"partner)\b|\bwho supplies\b", q):
            return "organisation"
        if re.search(r"^what (?:is|are) an? \w+|\bwhat does .{2,40} mean\b|^define\b", q):
            return "definition"
        if re.search(r"^(?:can|may|could|is|are|am|do|does|did|should|must|will|would|have|has|was|were)\b", q):
            return "yes_no"
        return ""

    def _names(self) -> tuple[list[str], list[str]]:
        if self._name_lists is None:
            people = [e["name"] for e in self.records.employees.values()]
            organisations = [s["name"] for s in self.records.suppliers.values()] \
                + [c["name"] for c in self.records.customers.values()]
            for record in list(self.records.suppliers.values()) + list(self.records.customers.values()):
                organisations += [alias for alias in record.get("aliases") or [] if len(alias) > 5]
            self._name_lists = (people, organisations)
        return self._name_lists

    def has_answer_type(self, kind: str, sentence: str) -> bool:
        """Whether ``sentence`` can contain an answer of ``kind`` (a figure, a person, a rule, a reason)."""
        if kind == "number":
            return bool(_FIGURE.search(sentence))
        if kind == "person":
            people, _ = self._names()
            return any(name in sentence for name in people) or bool(_PERSON_LIKE.search(sentence))
        if kind == "organisation":
            _, organisations = self._names()
            return any(name in sentence for name in organisations) or bool(_ORGANISATION_LIKE.search(sentence))
        if kind == "yes_no":
            return bool(_RULE_WORDS.search(sentence))
        if kind == "reason":
            return bool(_CAUSAL_CUE.search(sentence))
        if kind == "definition":
            return bool(re.search(r"\b(?:is|are|means|refers to|stands for)\b", sentence))
        return False

    def specific_terms(self, name: str) -> list[str]:
        """The question's terms that are neither part of ``name`` nor a generic word for a role or a project."""
        named = self.r.present(content_terms(name)) | content_terms(name)
        out = []
        for term, forms in self.r.variants.items():
            if term in named or term in _ROLE_TERMS or not forms.isdisjoint(_ROLE_TERMS):
                continue
            out.append(term)
        return out

    def topic_terms(self) -> dict[str, float]:
        """The question's terms that say what it is about: all of them but those of a generic time phrase."""
        time = lexicon.time_terms(self.u.question)
        time = time | {self.r.canonical.get(term, term) for term in time}
        return {term: weight for term, weight in self.r.query_terms.items() if term not in time}

    def titled_documents(self, terms: set[str], kinds: set[str] | None = None,
                         types: set[str] | None = None) -> set[str]:
        """Documents in the caller's own index with a title, or a title and heading, that contain every one of
        ``terms`` in one of its forms: the documents that are *about* those terms, not the ones that mention them.

        With ``kinds`` (the stems of "agreement", "business case") the title and heading must also say what kind
        of document it is, unless the document's type is one of ``types``."""
        index = self.r.index
        if self._heads is None:
            heads: dict[tuple[str, str], tuple[set[str], str, str]] = {}
            for chunk in index.chunks:
                document = index.docs[chunk["document_id"]]
                key = (document["id"], chunk.get("section") or "")
                if key not in heads:
                    heads[key] = (content_terms(document["title"]) | content_terms(key[1]), document["id"],
                                  document.get("doc_type") or "")
            self._heads = list(heads.values())

        def forms(term: str) -> frozenset[str]:
            known = self.r.variants.get(term) or lexicon.variants(term, lambda stem: stem in index.df)
            return frozenset(known) | index.derived(term) | {term}

        wanted = [forms(term) for term in terms]
        kind_forms = [forms(term) for term in kinds or ()]
        found: set[str] = set()
        for words, document_id, doc_type in self._heads:
            if not wanted or any(form.isdisjoint(words) for form in wanted):
                continue
            if not kind_forms or doc_type in (types or ()) or all(not form.isdisjoint(words) for form in kind_forms):
                found.add(document_id)
        return found

    def named_documents(self) -> set[str] | None:
        """Documents the question names, among those the caller may open.

        ``None`` when the question names no document. Otherwise the ids of the documents in the caller's own
        index whose title, or title and one heading, contain every word of the name and say what kind of document
        it is ("the payroll summary": a title with "payroll" and "summary"). The set is empty when there is
        none; whether a document of that name exists outside the caller's index plays no part, so the result
        cannot reveal one."""
        if self._named is None:
            found: set[str] | None = None
            for match in _NAMED_DOCUMENT.finditer(fold(self.u.question)):
                name = {term for term in content_terms(match.group(1))
                        if term not in _NAME_FILLERS and term not in lexicon.TIME_WORDS and not term.isdigit()}
                if not name:
                    continue  # "the policy on pets", "our latest report": a kind of document, not a name
                kind = match.group(2)
                kinds = set() if kind in _GENERIC_KINDS else content_terms(kind)
                types = set(self.u.doc_types) | ({_KIND_TYPES[kind]} if kind in _KIND_TYPES else set())
                found = (found or set()) | self.titled_documents(name, kinds, types)
            self._named = (found,)
        return self._named[0]

    def thin_subject(self) -> bool:
        """Whether the question gives a document-centred answer nothing to stand on: it names a document the
        caller can open none of, or a single informative term is left of it and no document is about that term.
        Mentions of one word, however many, do not make a document the answer."""
        named = self.named_documents()
        if named is not None:
            return not named
        topic = set(self.topic_terms())
        return len(topic) < 2 and not 0 < len(self.titled_documents(topic)) <= MAX_MENTION_DOCUMENTS

    def mention_documents(self, term: str) -> set[str]:
        """The documents in the caller's index that contain ``term`` in any of its forms."""
        index = self.r.index
        forms = self.r.variants.get(term, frozenset({term}))
        return {index.chunks[position]["document_id"] for position, terms in enumerate(index.term_sets)
                if not forms.isdisjoint(terms)}

    def conflict_note(self, draft: Draft) -> None:
        """When documents the caller may open are known to disagree on a value the answer states, say so.

        The disagreement comes from the insight detectors (for example two payment terms for one supplier); an
        insight is only visible when all of its evidence is, so nothing restricted can enter here."""
        from ..insights.service import list_insights

        text = draft.text()
        cited_docs = {item.get("document_id") for item in self.book.items}
        for insight in list_insights(self.brain, self.records.principal, insight_type="conflicting_terms")["items"]:
            evidence = [e for e in insight.get("evidence") or [] if e.get("kind") == "document" and e.get("label")]
            values = {e["label"] for e in evidence}
            if len(values) < 2 or not any(e["document_id"] in cited_docs for e in evidence):
                continue
            if not any(re.search(rf"\b{re.escape(value)}\b", text) for value in values):
                continue
            segments = []
            for item in evidence:
                document = self.records.documents.get(item["document_id"])
                n = self.book.span(item["document_id"], item["start"], item["end"]) if document else None
                if n is None:
                    continue
                lead = "Documents you can open disagree on this: " if not segments else "and "
                segments.append(Segment(f"{lead}**{document['title']}** states {item['label']}", [n]))
            if len(segments) >= 2:
                segments[-1].text += "."
                draft.statements.append(Statement(segments))
                draft.notes.append("A known conflict between documents was added to the answer.")
                return

    def extractive(self, *, document_ids: set[str] | None = None, limit: int = MAX_QUOTES) -> Draft | None:
        """Quote the sentences that answer the question, in one of two tiers.

        *Direct*: one statement, read with its heading and its document's title, covers the question.
        *Closest passages*: no single statement does, but the question's informative terms stand close together
        in a passage the caller may see; the nearest sentences are quoted under a sentence that says exactly
        that, with low confidence. With neither, the method returns ``None`` and the answer is the refusal."""
        r = self.r
        passages = [p for p in r.passages if document_ids is None or p.doc["id"] in document_ids]
        if not OLD_VERSION.search(self.u.question):
            # A superseded version is not quoted when the caller can open the version that replaced it; it stays
            # in the trace as "superseded version, demoted". Asking for the old version by name lifts this.
            passages = [p for p in passages
                        if not (p.superseded and p.doc["superseded_by"] in self.records.documents)]
        if not passages or not r.query_terms:
            return None
        # A question that names a document ("the payroll summary", "the Helvetia agreement") is about that
        # document: it is answered from the documents the caller may open whose title or heading carries the
        # name. With no such document it is not answered directly, whatever other documents happen to mention.
        named = self.named_documents() if document_ids is None else None
        if named:
            passages = [p for p in passages if p.doc["id"] in named] or passages
            if passages[0].doc["id"] not in named:
                named = set()  # the document was not retrieved for this question: no direct answer from others
        top = passages[0].score or 1.0
        kind = self.answer_type()
        pairs = question_pairs(self.u.question, r.query_terms)
        # The terms that say what the question is about. Words of time ("next year", "this quarter") are
        # matched and ranked like any other, but they do not make a statement cover the question: every
        # document has a "year" in it.
        topic = self.topic_terms()
        n_terms = len(topic)
        candidates: list[tuple[float, float, int, int, int, Any, frozenset[str]]] = []
        best_anchored = 0.0  # best single sentence: its own terms, its heading, and half credit for the title
        best_info = 0.0      # information that sentence shares with the question, in "rare words" (see unit)
        best_window = 0.0    # best run of three sentences, read with its heading and title
        best_window_doc = ""
        best_mass = 0.0      # most information of the question found together in one such run (see below)
        best_mass_doc = ""
        best_about = 0.0     # largest share of the question that a passage's title and heading say it is about
        best_about_doc = ""
        about_docs: set[str] = set()  # documents with a passage whose title or heading is about the question
        support: dict[tuple[str, int], int] = {}  # per sentence: question terms in it, its heading and its title
        unit =r.index.idf_of(0) or 1.0  # the weight of a word that occurs in no passage: one "rare word"
        for rank, passage in enumerate(passages):
            chunk = passage.chunk
            title_terms = content_terms(passage.doc["title"])
            section_terms = content_terms(re.sub(r"Rows \d+-\d+|Sheet:|Slide \d+:", " ", chunk.get("section") or ""))
            spans = statement_spans(chunk["text"])
            term_sets = [content_terms(chunk["text"][s:e]) for s, e in spans]
            context = r.present(section_terms | title_terms)
            # What a passage is about is in its title and heading. Terms of the question that stand there and
            # in the text below make the passage topical, even when the question says the rest in other words.
            headed = context & r.present(frozenset().union(*term_sets))
            about = coverage_of(r.query_terms, headed)
            if about > best_about:
                best_about, best_about_doc = about, passage.doc["id"]
            if topic and coverage_of(topic, headed & topic.keys()) >= MIN_ABOUT_COVERAGE:
                about_docs.add(passage.doc["id"])
            for i, (start, end) in enumerate(spans):
                sentence = chunk["text"][start:end].strip()
                words = len(sentence.split())
                if words < 5 or sentence.startswith("Columns: "):
                    continue
                if words < 8 and sentence[-1] not in ".!?" and ":" not in sentence:
                    continue  # an agenda line or a label, not a statement
                # Answerability: a sentence speaks for itself and for the heading it stands under (a table row
                # under "Onboarding checklist" is about the checklist), and for half for its document's title.
                # Ranking: the sentence's own words count in full; heading, title and the neighbouring sentences
                # count for half ("Alpha" need not be repeated in every sentence of its report, and an answer
                # often follows the sentence that names its subject).
                own_terms = r.present(term_sets[i])
                own = coverage_of(r.query_terms, own_terms)
                local_terms = own_terms | r.present(section_terms)
                local = coverage_of(r.query_terms, local_terms)
                titled = local_terms | context
                window = own_terms | (r.present(term_sets[i - 1]) if i else frozenset()) \
                    | (r.present(term_sets[i + 1]) if i + 1 < len(spans) else frozenset())
                if own_terms and len((window | context) & topic.keys()) >= min(2, n_terms):
                    together = coverage_of(r.query_terms, window | context)
                    if together > best_window:
                        best_window, best_window_doc = together, passage.doc["id"]
                    if len((window | context) & topic.keys()) >= MIN_TOGETHER_TERMS:
                        mass = sum(topic[t] for t in (window | context) & topic.keys()) / unit
                        if mass > best_mass:
                            best_mass, best_mass_doc = mass, passage.doc["id"]
                if local <= 0:
                    continue
                cover = own + 0.5 * (coverage_of(r.query_terms, window | titled) - own)
                if len(titled & topic.keys()) >= max(1, min(2, n_terms)):
                    anchored = local + 0.5 * (coverage_of(r.query_terms, titled) - local)
                    if anchored > best_anchored:
                        best_anchored = anchored
                        best_info = sum(topic[t] for t in titled & topic.keys()) / unit
                fits = bool(kind) and self.has_answer_type(kind, sentence)
                if cover < MIN_SENTENCE_COVERAGE and not (fits and own > 0):
                    continue
                score = cover + 0.25 * (passage.score / top) - 0.02 * rank
                if _LINE_LABEL.match(sentence) and not sentence.lower().startswith("decision"):
                    score -= 0.15
                if fits:
                    score += ANSWER_TYPE_BONUS  # the sentence can hold what was asked for: a figure, a name, a rule
                opening = [r.canonical.get(token, token) for token in tokenize(sentence)[:3]]
                if pairs & set(zip(opening, opening[1:], strict=False)):
                    score += 0.2  # the sentence opens with a phrase of the question: it is about that subject
                candidates.append((score, cover, rank, chunk["char_start"] + start, chunk["char_start"] + end,
                                   passage, own_terms))
                support[(passage.doc["id"], chunk["char_start"] + start)] = len(titled & topic.keys())
        if not candidates:
            return None
        self.evidence = {"best_sentence_coverage": round(best_anchored, 3), "phrase_matches": r.phrase_hits,
                         "window_coverage": round(best_window, 3), "passage_coverage": round(r.coverage, 3),
                         "terms_together": round(best_mass, 2), "heading_coverage": round(best_about, 3),
                         "answer_type": kind}
        tier = "direct"
        scope: set[str] = set()
        if document_ids is None:
            # Direct when one statement clearly covers the question, or covers a fair share of it and a phrase
            # of the question ("cloud migration", "salary review") occurs in the evidence. Words that are merely
            # scattered over a passage are not an answer; terms that stand together in one place, without a
            # sentence that states the answer, are offered as the closest passages.
            #
            # Two cases are never direct, because no statement can be said to cover the question:
            # the question names a document and the caller can open none with that name; or one informative
            # term is all that is left of the question ("what is in the payroll summary" is the word "payroll")
            # and no passage has it as its subject, in its title or heading.
            # In the second case one or two such documents make the term a subject; a word that heads many
            # ("budget") does not say which is meant.
            #
            # Whatever share it covers, the statement must have something specific in common with the
            # question: a phrase of it, a heading or title about it, at least one rare word's worth of
            # information, or all of a question of three or more terms. Two common words in a sentence on
            # another subject ("salary" and "budget" in a business case) are not a statement about "the
            # salary review budget".
            single = n_terms < 2
            subject = bool(named) or 0 < len(about_docs) <= MAX_MENTION_DOCUMENTS
            may_be_direct = (named is None or bool(named)) and (subject or not single)
            phrase_ok = bool(r.phrase_hits)
            specific = (phrase_ok or bool(named) or bool(about_docs) or best_info >= MIN_SHARED_INFORMATION
                        or (best_anchored >= FULL_COVERAGE and n_terms >= MIN_TOGETHER_TERMS))
            covered = (best_anchored >= STRONG_SENTENCE_COVERAGE and specific) \
                or (best_anchored >= MIN_ANSWER_COVERAGE and phrase_ok)
            if may_be_direct and covered:
                tier = "direct"
                if single and not named:
                    scope = about_docs  # one word: quote the documents that are about it, not every mention
            elif single and about_docs and named is None:
                tier, best_window_doc = "closest", best_about_doc  # the subject of several documents
            elif single:
                # One word that is nobody's subject. Mentions in one or two documents are offered as the
                # closest passages; a word that many documents mention in passing is not evidence of anything.
                mentions = self.mention_documents(next(iter(topic))) if topic else set()
                if not 0 < len(mentions) <= MAX_MENTION_DOCUMENTS:
                    self.weak = (f"The question comes down to one term, which {len(mentions)} documents mention "
                                 "and none has as its subject.")
                    return None
                tier = "closest"
            elif min(best_window, r.coverage) >= MIN_CLOSEST_COVERAGE - (DENSE_RELIEF if r.dense_agrees else 0.0):
                tier = "closest"
            elif best_mass >= MIN_TOGETHER_MASS:
                # The question used words the documents do not, so its share is low; but three or more of its
                # informative terms stand together in one place, which a passage on another subject would not.
                tier, best_window_doc = "closest", best_mass_doc
            elif best_about >= MIN_ABOUT_COVERAGE:
                # A short question whose subject is the subject of a passage ("where is a bicycle kept" against
                # a section headed "Bicycle storage"), with the rest said in words the passage does not use.
                tier, best_window_doc = "closest", best_about_doc
            else:
                self.weak = (f"No statement covers the question: the best sentence covers {best_anchored:.0%} of "
                             f"its informative terms and the best passage {r.coverage:.0%}.")
                return None
        self.evidence["tier"] = CLOSEST_STRATEGY if tier == "closest" else tier
        if scope:
            candidates = [c for c in candidates if c[5].doc["id"] in scope] or candidates
        candidates.sort(key=lambda c: (-c[0], c[2], c[3]))
        best_score, best_cover = candidates[0][0], candidates[0][1]
        first = candidates[0]
        first_text = first[5].chunk["text"][first[3] - first[5].chunk["char_start"]:
                                            first[4] - first[5].chunk["char_start"]]
        if limit == MAX_QUOTES and first_text.lstrip().startswith("- ") and first_text.count(": ") >= 2:
            limit = MAX_ROWS  # the answer is a table: show more of its rows
        if tier == "closest":
            # The closest passages come from the one document in which the question's terms stand together.
            limit = min(limit, MAX_CLOSEST)
            candidates = [c for c in candidates if c[5].doc["id"] == best_window_doc] or candidates
        total_weight = sum(r.query_terms.values()) or 1.0
        picked: list[tuple[float, float, int, int, int, Any, frozenset[str]]] = []
        seen: list[frozenset[Any]] = []
        covered: set[str] = set()
        remaining = list(candidates)

        def gain(candidate: tuple[float, float, int, int, int, Any, frozenset[str]]) -> float:
            new = sum(r.query_terms[t] for t in candidate[6] - covered) / total_weight
            return candidate[0] + NOVELTY_WEIGHT * new - (REPEAT_PENALTY if picked and new == 0 else 0.0)

        while remaining and len(picked) < limit:
            # Greedy with novelty: a sentence that covers a question term nothing else has covered yet (the
            # "cause" in "what is causing the delay") is preferred over one more sentence about the same terms,
            # and a sentence that only repeats terms already covered (often the document's own title) is marked
            # down.
            remaining.sort(key=lambda c: (-gain(c), c[2], c[3]))
            candidate = remaining.pop(0)
            if picked and candidate[0] < 0.5 * best_score and not (candidate[6] - covered):
                break
            passage = candidate[5]
            text = passage.chunk["text"][candidate[3] - passage.chunk["char_start"]:
                                         candidate[4] - passage.chunk["char_start"]]
            grams = shingles(text)
            if any(is_near_duplicate(grams, other) for other in seen):
                continue
            seen.append(grams)
            if tier == "direct" and picked and passage.doc["id"] != picked[0][5].doc["id"] \
                    and support.get((passage.doc["id"], candidate[3]), 0) < min(2, n_terms):
                continue  # a sentence of another document that shares one word with the question adds nothing
            covered |= candidate[6]
            picked.append(candidate)
        statements = []
        superseded = False
        for _score, _cover, _rank, start, end, passage, _terms in picked:
            n = self.book.span(passage.doc["id"], start, end)
            if n is None:
                continue
            text = passage.chunk["text"][start - passage.chunk["char_start"]:end - passage.chunk["char_start"]]
            # A list item of several sentences is one citation; each of its sentences carries the marker.
            parts = [text[s:e] for s, e in sentence_spans(text) if text[s:e].strip()] or [text]
            statements.append(Statement([Segment(_clean(part), [n]) for part in parts]))
            superseded = superseded or passage.superseded
        if not statements:
            return None
        if tier == "closest":
            cites = [n for statement in statements for segment in statement.segments for n in segment.cites]
            statements.insert(0, Statement([Segment(CLOSEST_LEAD, cites)], bullet=False))
            return Draft(strategy=CLOSEST_STRATEGY, statements=statements, confidence=CLOSEST_CONFIDENCE,
                         basis=f"No sentence states the answer directly. The quoted passages are the closest ones "
                               f"you have access to: together with their headings they contain "
                               f"{max(best_window, best_about):.0%} "
                               "of the question's informative terms.",
                         notes=["Closest passages, not a direct answer."])
        confidence = min(0.85, 0.3 + 0.55 * min(1.0, best_cover))
        if superseded:
            confidence -= 0.1
        # High confidence needs more than one word in common: two or more of the question's terms in the best
        # sentence with its heading and title, or a document that is about the subject or carries the name asked.
        lead = picked[0]
        if support.get((lead[5].doc["id"], lead[3]), 0) < 2 and not named and lead[5].doc["id"] not in about_docs:
            confidence = min(confidence, MAX_THIN_CONFIDENCE)
        return Draft(strategy="extractive", statements=statements, confidence=confidence,
                     basis=f"Quoted from the {len(statements)} best-matching sentence"
                           f"{'s' if len(statements) != 1 else ''}; the best sentence and its context cover "
                           f"{min(1.0, best_cover):.0%} of the question's terms.")

    # ------------------------------------------------------------------ who is responsible
    def who(self) -> Draft | None:
        u, records = self.u, self.records
        q = fold(u.question)
        project_entity = next((e for e in u.entities if e["type"] == "project"), None)
        if project_entity:
            project = records.projects.get(project_entity["ref_id"])
            if not project:
                return None
            specific = self.specific_terms(project["name"] + " " + project_entity.get("matched", ""))
            if specific:
                # "Who designs the hardware for Project Alpha?" is not the lead-and-sponsor question.
                quoted = self.extractive()
                if quoted is not None and quoted.strategy == "extractive" and any(
                        self.has_answer_type("person", segment.text) for statement in quoted.statements
                        for segment in statement.segments):
                    quoted.projects = [project["id"]]
                    return quoted
            node = f"project:{project['id']}"
            record = ("project", project["id"], project["name"])
            statements = []
            documented = False
            prefer = "responsible|project lead|project manager" if "responsible" in q else "lead|manager"
            for person_id, role, rtypes, cue in ((project.get("lead_id"), "project lead", ("MANAGES",), prefer),
                                                 (project.get("sponsor_id"), "executive sponsor", ("SPONSORS",),
                                                  "sponsor")):
                if not person_id or person_id not in records.employees:
                    continue
                claim = f"{self.person_label(person_id)} is the {role} of {project['name']}"
                evidence = self.relation_evidence(f"employee:{person_id}", rtypes, node, cue)
                n = self.book.span(*evidence) if evidence else None
                if n is None:
                    n = self.book.record(*record, f"{project['name']}: {role} {records.name(person_id)}.")
                else:
                    documented = True
                statements.append(Statement([Segment(_end(claim), [n])]))
            if not statements:
                return None
            status = f"{project['name']} is {project['status'].replace('_', ' ')}: {project['summary']}"
            cites = self.cited(project["summary"], [d for d, doc in records.documents.items()
                                                    if doc.get("project_id") == project["id"]], record, 0.5)
            if cites:
                statements.append(Statement([Segment(_end(status), cites)]))
            return Draft(strategy="structured:project_roles", statements=statements,
                         confidence=0.92 if documented else 0.75,
                         basis="Project record, with the sentences in project documents that name the roles."
                         if documented else "Project record (no document passage names the roles).",
                         people=[p for p in (project.get("lead_id"), project.get("sponsor_id")) if p],
                         projects=[project["id"]])

        if re.search(r"\bheads?\b|head of|\bleads?\b|in charge|responsible|manages?\b|runs?\b", q) and u.departments \
                and not u.entities:
            statements = []
            people = []
            for department in records.departments:
                if department["name"] not in u.departments or not department.get("head_id"):
                    continue
                claim = f"{self.person_label(department['head_id'])} heads {department['name']}"
                evidence = self.relation_evidence(f"employee:{department['head_id']}", ("LEADS", "WORKS_IN"),
                                                  f"department:{department['id']}")
                n = self.book.span(*evidence) if evidence else None
                if n is None:
                    n = self.book.record("department", department["id"], department["name"],
                                         f"{department['name']}: head {records.name(department['head_id'])}.")
                statements.append(Statement([Segment(_end(claim), [n])]))
                people.append(department["head_id"])
            if statements:
                return Draft(strategy="structured:department_head", statements=statements, confidence=0.8,
                             basis="Department record.", people=people)

        employee = next((e for e in u.entities if e["type"] == "employee"), None)
        if employee and re.search(r"^\s*who is\b|what does\b|\brole\b|\bjob\b|\btitle\b", q):
            person = records.employees.get(employee["ref_id"])
            if person:
                claim = f"**{person['name']}** is {person['title']} in {person['department']}"
                manager = records.name(person.get("manager_id"))
                if manager:
                    claim += f" and reports to {manager}"
                n = self.book.record("employee", person["id"], person["name"],
                                     f"{person['name']}: {person['title']}, {person['department']}.")
                statements = [Statement([Segment(_end(claim), [n])])]
                if person.get("responsibilities"):
                    cites = self.cited(person["responsibilities"], list(self.r.graph_documents),
                                       ("employee", person["id"], person["name"]), 0.5)
                    statements.append(Statement([Segment(_end(person["responsibilities"]), cites)]))
                return Draft(strategy="structured:person", statements=statements, confidence=0.75,
                             basis="Directory record.", people=[person["id"]])

        # The owner of a document answers "who owns / wrote / maintains X", not "which step is X responsible for".
        if re.search(r"\bown(?:s|er|ed)?\b|\bauthor\b|\bwrote\b|\bwritten\b|responsible for\b|maintains?\b", q) \
                and self.answer_type() == "person" and self.r.passages and self.r.coverage >= MIN_COVERAGE \
                and not self.thin_subject():
            named = self.named_documents()
            doc = next((p.doc for p in self.r.passages if not named or p.doc["id"] in named), None)
            if doc is None:
                return None
            if doc.get("owner_id") in records.employees:
                claim = f"{self.person_label(doc['owner_id'])} is the owner of **{doc['title']}**"
                evidence = self.relation_evidence(f"employee:{doc['owner_id']}", ("AUTHORED",),
                                                  f"document:{doc['id']}")
                n = self.book.span(*evidence) if evidence else None
                if n is not None:
                    return Draft(strategy="structured:document_owner",
                                 statements=[Statement([Segment(_end(claim), [n])])], confidence=0.8,
                                 basis="Document metadata and the owner line in the document.",
                                 people=[doc["owner_id"]])
        return None

    # ------------------------------------------------------------------ expertise
    def expert(self) -> Draft | None:
        results = expertise_search(self.brain, self.records, self.u.question, limit=5)
        if not results:
            return None
        best = results[0]["score"]
        statements = []
        people = []
        projects = []
        for result in results:
            if result["score"] < 0.2 * best or len(statements) >= 3:
                break
            person = result["person"]
            segments = []
            for i, item in enumerate(result["evidence"][:4]):
                evidence = item.get("evidence")
                n = self.book.span(evidence["document_id"], evidence["start"], evidence["end"]) if evidence else None
                if n is None:
                    record = item["record"]
                    n = self.book.record(record["type"], record["id"], record["title"], f"{item['label']}: "
                                                                                       f"{item['text']}")
                lead = f"**{person['name']}** ({person['title']}, {person['department']}): " if i == 0 else ""
                text = item["text"] if item["kind"] != "directory" else f"Documented expertise in {item['text']}"
                segments.append(Segment(_end(lead + text[:1].lower() + text[1:] if lead else text), [n]))
                if item["record"]["type"] == "project" and item["record"]["id"] not in projects:
                    projects.append(item["record"]["id"])
            statements.append(Statement(segments))
            people.append(person["id"])
        return Draft(strategy="structured:expertise", statements=statements, confidence=min(0.9, 0.5 + best / 15),
                     basis="Ranked by documented evidence only: project roles, authorship, meetings, memory "
                           "records and directory entries.", people=people, projects=projects)

    # ------------------------------------------------------------------ current policy
    def _rule_sentences(self, document_id: str, limit: int = 5) -> list[tuple[int, int]]:
        text = self.records.text(document_id)
        headings = [(m.start(), m.group(1).strip()) for m in re.finditer(r"^#{1,6}\s+(.+)$", text, re.MULTILINE)]
        scored: list[tuple[float, int, int, int]] = []  # score, section index, start, end
        any_rule_section = any(not _SKIP_SECTION.search(title) for _, title in headings[1:])
        for start, end, terms in self.sentences(document_id):
            index = max((i for i, (pos, _) in enumerate(headings) if pos <= start), default=-1)
            title = headings[index][1] if index >= 0 else ""
            if any_rule_section and _SKIP_SECTION.search(title):
                continue
            sentence = text[start:end]
            score = (2.0 if re.search(r"\d", sentence) else 0.0) + (1.0 if _RULE_CUE.search(sentence) else 0.0)
            score += 2.0 * coverage_of(self.r.query_terms, terms)
            first_in_section = not any(s[1] == index for s in scored)
            score += 0.5 if first_in_section else 0.0
            scored.append((score, index, start, end))
        chosen: list[tuple[float, int, int, int]] = []
        runners_up: list[tuple[float, int, int, int]] = []
        for index in dict.fromkeys(s[1] for s in scored):
            section = sorted((s for s in scored if s[1] == index), key=lambda s: (-s[0], s[2]))
            chosen.append(section[0])
            if len(section) > 1:
                runners_up.append(section[1])
        chosen.sort(key=lambda s: (-s[0], s[2]))
        chosen = chosen[:limit]
        # The section that matches the question best contributes a second rule ("3 remote days" and the anchor day).
        if chosen:
            best_section = chosen[0][1]
            second = next((s for s in runners_up if s[1] == best_section and s[0] >= 1.0), None)
            if second:
                chosen = chosen[: limit - 1] + [second] if len(chosen) >= limit else chosen + [second]
        extras = sorted((s for s in scored if s not in chosen and s[0] >= 3.0), key=lambda s: (-s[0], s[2]))
        chosen += extras[: max(0, limit - len(chosen))]
        return [(s[2], s[3]) for s in sorted(chosen, key=lambda s: s[2])]

    def policy(self) -> Draft | None:
        records, r = self.records, self.r
        if OLD_VERSION.search(self.u.question):
            return None  # the question is about an earlier version: quote it, flagged as superseded
        if r.coverage < MIN_COVERAGE:
            return None
        gate = self.extractive()
        if gate is None or gate.strategy == CLOSEST_STRATEGY:
            return gate  # the same evidence test as for a quoted answer: no policy "about something else"
        policy_types = ("policy", "procedure", "guide")
        ranked = sorted(((score, doc_id) for doc_id, score in r.document_scores.items()
                         if records.documents.get(doc_id, {}).get("doc_type") in policy_types), reverse=True)
        if not ranked:
            return None
        best_overall = max(r.document_scores.values())
        if ranked[0][0] < 0.5 * best_overall:
            return None
        doc = records.documents[ranked[0][1]]
        while doc.get("superseded_by") and doc["superseded_by"] in records.documents:
            doc = records.documents[doc["superseded_by"]]
        text = records.text(doc["id"])
        statements: list[Statement] = []
        owner = records.name(doc.get("owner_id"))
        details = [f"version {doc['version']}"]
        if doc.get("effective_date"):
            details.append(f"effective {_date(doc['effective_date'])}")
        if owner:
            details.append(f"owner {owner}")
        versioned = bool(doc.get("supersedes_id") or doc.get("superseded_by"))
        lead = f"The current {'version' if versioned else 'document'} is **{doc['title']}** ({', '.join(details)})"
        effective = re.search(r"[^.\n]*\beffective\b[^.\n]*\.", text)
        if effective:
            leading = len(effective.group(0)) - len(effective.group(0).lstrip())
            n = self.book.span(doc["id"], effective.start() + leading, effective.end())
        else:
            body = self.sentences(doc["id"])
            n = self.book.span(doc["id"], body[0][0], body[0][1]) if body else None
        if n is not None:
            statements.append(Statement([Segment(_end(lead), [n])], bullet=False))
        for start, end in self._rule_sentences(doc["id"]):
            statements += [Statement(self.quote(doc["id"], start, end))]
        old = records.documents.get(doc.get("supersedes_id") or "")
        if old:
            evidence = self.relation_evidence(f"document:{doc['id']}", ("SUPERSEDES",), f"document:{old['id']}")
            n = self.book.span(*evidence) if evidence else None
            if n is not None:
                statements.append(Statement([Segment(_end(f"It supersedes **{old['title']}**, which is no longer "
                                                          "in force"), [n])], bullet=False))
        if len(statements) < 2:
            return None
        return Draft(strategy="structured:current_policy", statements=statements, confidence=0.9,
                     basis="The current version of the best-matching policy document; superseded versions are "
                           "not quoted.", people=[doc["owner_id"]] if doc.get("owner_id") else [])

    # ------------------------------------------------------------------ meetings
    def resolve_meeting(self) -> dict[str, Any] | None:
        u, records = self.u, self.records
        q_terms = set(u.keywords)
        scored = []
        discussed: dict[str, set[str]] = {}
        for relation in records.relations:
            if relation["type"] == "DISCUSSES":
                discussed.setdefault(relation["source_id"], set()).add(relation["target_id"])
        for meeting in records.meetings:
            score = 0.0
            if meeting["meeting_type"] in u.meeting_types:
                score += 3.0
            if meeting["department"] in u.departments:
                score += 2.0
            title_terms = content_terms(meeting["title"])
            if q_terms:
                score += 2.0 * len(q_terms & title_terms) / len(q_terms)
            node = f"meeting:{meeting['id']}"
            for entity in u.entities:
                if entity["id"] in discussed.get(node, set()) or entity["ref_id"] in (meeting.get("project_ids") or []):
                    score += 1.5
                    break
            if u.time and meeting.get("date"):
                score += 3.0 if u.time["start"] <= meeting["date"] <= u.time["end"] else -2.0
            # When the question names a kind of meeting or a department, another meeting from the same period is
            # not an answer ("last month's finance meeting" is not last month's supplier review).
            named = bool(u.meeting_types or u.departments)
            matches = meeting["meeting_type"] in u.meeting_types or meeting["department"] in u.departments
            if score >= 2.5 and (matches or not named):
                scored.append((score, meeting.get("date") or "", meeting))
        if not scored:
            return None
        best = max(s[0] for s in scored)
        close = [s for s in scored if s[0] >= best - 1.0] if (u.wants_previous or u.wants_latest) else \
            [s for s in scored if s[0] >= best - 0.01]
        close.sort(key=lambda s: (s[1], s[0]), reverse=True)
        return close[0][2]

    def _topic_sentence(self, document_id: str, topic: dict[str, Any], text: str,
                        sections: list[tuple[int, int, str]]) -> tuple[int, int] | None:
        key = fold(topic["title"])
        bounds = None
        for i, (start, _end, heading) in enumerate(sections):
            lowered = fold(heading)
            if key in lowered or lowered in key:
                bounds = (start, sections[i + 1][0] if i + 1 < len(sections) else len(text))
                break
        if bounds is None:
            return None
        terms = content_terms(topic["title"])
        scored: list[tuple[float, int, int]] = []
        for start, end, sentence_terms in self.sentences(document_id):
            if not (bounds[0] <= start < bounds[1]) or _LINE_LABEL.match(text[start:end].strip()):
                continue
            scored.append((len(terms & sentence_terms) / max(1, len(terms)), start, end))
        if not scored:
            return None
        best = max(s[0] for s in scored)
        # The first sentence that is clearly about the topic (not necessarily the one with the most shared words).
        first = next(s for s in scored if s[0] >= 0.6 * best)
        return first[1], first[2]

    def _no_meeting(self) -> Draft | None:
        """Abstain when the question names a kind of meeting, a department or a period and no such meeting is
        among the caller's records (quoting some other document would not answer it)."""
        if self.u.meeting_types or self.u.departments or self.u.time:
            return Draft(strategy="abstain", abstain_reason="No meeting matching the question is among the records "
                                                            "you can access.")
        return None

    def meeting(self) -> Draft | None:
        meeting = self.resolve_meeting()
        if meeting is None or not meeting.get("document_id"):
            return self._no_meeting()
        return self._meeting_report(meeting, decisions_only=False)

    def _meeting_report(self, meeting: dict[str, Any], *, decisions_only: bool) -> Draft | None:
        records = self.records
        document_id = meeting["document_id"]
        text = records.text(document_id)
        if not text:
            return None
        statements: list[Statement] = []
        chair = records.name(meeting.get("chair_id"))
        lead = f"**{meeting['title']}** took place on {_date(meeting['date'])}" + (f", chaired by {chair}" if chair
                                                                                   else "")
        header = re.search(r"^Date\s*:.*$", text, flags=re.MULTILINE) or re.search(r"^Attendees\s*:.*$", text,
                                                                                   flags=re.MULTILINE)
        n = self.book.span(document_id, header.start(), header.end()) if header else None
        if n is not None:
            statements.append(Statement([Segment(_end(lead), [n])], bullet=False))
        decisions = sorted((d for d in records.decisions if d.get("meeting_id") == meeting["id"]),
                           key=lambda d: d.get("excerpt_start") or 0)
        if not decisions_only:
            sections = [(m.start(), m.end(), m.group(1).strip())
                        for m in re.finditer(r"^#{2,4}\s+(?:\d{1,2}[.)]\s*)?(.+)$", text, re.MULTILINE)]
            for topic in (meeting.get("topics") or [])[:7]:
                found = self._topic_sentence(document_id, topic, text, sections)
                if found:
                    segments = self.quote(document_id, found[0], found[1])
                    if segments:
                        segments[0].text = f"**{topic['title']}**: {segments[0].text}"
                        statements.append(Statement(segments))
                elif topic.get("start") is not None:
                    n = self.book.span(document_id, topic["start"], topic["end"])
                    if n is not None:
                        statements.append(Statement([Segment(_end(f"**{topic['title']}**"), [n])]))
        for decision in decisions:
            if decision.get("excerpt_start") is None:
                continue
            segments = self.quote(document_id, decision["excerpt_start"], decision["excerpt_end"])
            if segments:
                segments[0].text = f"**Decision**: {segments[0].text}"
                statements.append(Statement(segments))
        if "action" in fold(self.u.question):
            for item in records.action_items:
                if item.get("meeting_id") == meeting["id"] and item.get("excerpt_start") is not None:
                    segments = self.quote(document_id, item["excerpt_start"], item["excerpt_end"])
                    if segments:
                        segments[0].text = f"**Action**: {segments[0].text}"
                        statements.append(Statement(segments))
        if len(statements) < 2:
            return None
        people = [p["employee_id"] for p in meeting.get("participants") or [] if p.get("employee_id")][:6]
        return Draft(strategy="structured:meeting_decisions" if decisions_only else "structured:meeting_report",
                     statements=statements, confidence=0.9,
                     basis="Meeting record extracted from the transcript; each line quotes the transcript.",
                     people=people, projects=list(meeting.get("project_ids") or [])[:4],
                     decisions=[d["id"] for d in decisions], meetings=[meeting["id"]])

    # ------------------------------------------------------------------ decisions
    def decision(self) -> Draft | None:
        u, records = self.u, self.records
        q = fold(u.question)
        meetings = {m["id"]: m for m in records.meetings}
        asks_meeting = bool(u.meeting_types) or bool(re.search(r"\b(?:meeting|review|steering|kick-?off)\b", q))
        if asks_meeting and not u.decision_ids and (u.wants_previous or u.wants_latest or u.time or u.meeting_types):
            meeting = self.resolve_meeting()
            if meeting is not None and any(d.get("meeting_id") == meeting["id"] for d in records.decisions):
                return self._meeting_report(meeting, decisions_only=True)
            if meeting is None and (u.meeting_types or u.departments):
                return self._no_meeting()

        concerns: dict[str, set[str]] = {}
        for relation in records.relations:
            if relation["type"] == "CONCERNS":
                concerns.setdefault(relation["source_id"], set()).add(relation["target_id"])
        q_terms = set(u.keywords) | set(u.context_keywords)
        scored: list[tuple[float, dict[str, Any]]] = []
        for decision in records.decisions:
            if decision["id"] in u.decision_ids:
                scored.append((10.0, decision))
                continue
            if u.decision_ids:
                continue
            score = 0.0
            body = " ".join([decision["title"], decision["description"], decision["rationale"],
                             " ".join(a.get("name", "") + " " + a.get("reason", "")
                                      for a in decision.get("alternatives") or [])])
            lowered = fold(body)
            for entity in u.entities:
                if entity["type"] == "project" and decision.get("project_id") == entity["ref_id"]:
                    score += 3.0
                elif entity["id"] in concerns.get(f"decision:{decision['id']}", set()):
                    score += 3.0
                elif entity["type"] == "employee" and (decision.get("owner_id") == entity["ref_id"]
                                                       or entity["ref_id"] in (decision.get("decided_by") or [])):
                    score += 2.0
                elif fold(entity["name"]) in lowered:
                    score += 2.0
            if q_terms:
                score += 3.0 * len(q_terms & content_terms(body)) / len(q_terms)
            meeting = meetings.get(decision.get("meeting_id") or "")
            if meeting and "management" in q and meeting["meeting_type"] == "management":
                score += 3.0  # the question names the deciding body
            if decision.get("department") in u.departments:
                score += 1.0
            if u.time and decision.get("date"):
                score += 2.0 if u.time["start"] <= decision["date"] <= u.time["end"] else -1.0
            if score >= 2.5:
                scored.append((score, decision))
        if not scored:
            return None
        scored.sort(key=lambda s: (-s[0], s[1].get("date") or ""))
        best = scored[0][0]
        chosen = [d for s, d in scored if s >= 0.7 * best][:3]
        detailed = len(chosen) <= 2
        statements: list[Statement] = []
        people: list[str] = []
        projects: list[str] = []
        documented = True
        for decision in chosen:
            document_id = decision.get("document_id")
            meeting = meetings.get(decision.get("meeting_id") or "")
            where = meeting["title"] if meeting else records.documents.get(document_id or "", {}).get("title", "")
            record = ("decision", decision["id"], decision["title"])
            context = f"**{decision['title']}**" + (f" ({where}, {_date(decision['date'])})" if where
                                                    else f" ({_date(decision['date'])})")
            segments = self.quote(document_id, decision["excerpt_start"], decision["excerpt_end"]) \
                if document_id and decision.get("excerpt_start") is not None else []
            if segments:
                segments[0].text = f"{context}: {segments[0].text}"
            else:
                documented = False
                segments = [Segment(_end(f"{context}: {decision['description'] or decision['title']}"),
                                    [self.book.record(*record, decision["description"] or decision["title"])])]
            statements.append(Statement(segments, bullet=False))
            related_docs = [document_id] + [d for d, doc in records.documents.items()
                                            if decision.get("project_id") and doc.get("project_id")
                                            == decision["project_id"]]
            if detailed:
                for sentence_start, sentence_end in sentence_spans(decision.get("rationale") or ""):
                    sentence = decision["rationale"][sentence_start:sentence_end]
                    cites = self.cited(sentence, related_docs, record)
                    statements.append(Statement([Segment(_end(f"**Why**: {sentence}"), cites)]))
                for alternative in decision.get("alternatives") or []:
                    label = f"{alternative['label']} ({alternative['name']})" if alternative.get("label") \
                        else alternative.get("name", "")
                    outcome = (alternative.get("outcome") or "considered").capitalize()
                    reason = (alternative.get("reason") or "").strip()
                    claim = f"**{outcome}**: {label}" + (f": {reason[:1].lower() + reason[1:]}" if reason else "")
                    cites = self.cited(f"{alternative.get('name', '')} {reason}", related_docs, record, 0.3)
                    statements.append(Statement([Segment(_end(claim), cites)]))
                who = []
                if decision.get("owner_id") in records.employees:
                    who.append(f"owner {records.name(decision['owner_id'])}")
                deciders = [records.name(p) for p in decision.get("decided_by") or [] if records.name(p)]
                if deciders:
                    who.append("decided by " + ", ".join(deciders))
                if not decision.get("owner_id"):
                    who.append("no owner assigned")
                if who:
                    n = self.book.record(*record, "; ".join(who).capitalize() + ".")
                    statements.append(Statement([Segment(_end("**Accountability**: " + "; ".join(who)), [n])]))
            people += [p for p in [decision.get("owner_id"), *(decision.get("decided_by") or [])]
                       if p and p not in people]
            if decision.get("project_id") and decision["project_id"] not in projects:
                projects.append(decision["project_id"])
        return Draft(strategy="structured:decision", statements=statements,
                     confidence=0.92 if documented else 0.75,
                     basis="Decision record linked to the sentence that states the decision; reasons and "
                           "alternatives are cited to supporting sentences where they exist.",
                     people=people[:6], projects=projects, decisions=[d["id"] for d in chosen],
                     meetings=[d["meeting_id"] for d in chosen if d.get("meeting_id")])

    # ------------------------------------------------------------------ history
    def _mention_sentence(self, document_id: str, entity_ids: set[str], q_terms: set[str],
                          favour_history: bool) -> tuple[float, int, int] | None:
        """The best body sentence of a document that names one of the entities (resolved like in ingestion, so
        "Alpine Retail Rollout" is the project and never the customer "Alpine Retail Group")."""
        text = self.records.text(document_id)
        offsets = [m.start for m in self.brain.gazetteer(self.records.company_id).find(text)
                   if m.entity_id in entity_ids]
        best: tuple[float, int, int] | None = None
        for start, end, terms in self.sentences(document_id):
            sentence = text[start:end]
            if not any(start <= offset < end for offset in offsets):
                continue
            score = (len(q_terms & terms) / len(q_terms)) if q_terms else 0.0
            if favour_history and _HISTORY_CUE.search(sentence):
                score += 2.0
            if _LINE_LABEL.match(sentence.strip()):
                score -= 0.3
            if best is None or score > best[0] + 1e-9:
                best = (score, start, end)
        return best

    def history(self) -> Draft | None:
        u, records = self.u, self.records
        q = fold(u.question)
        faced = bool(re.search(r"faced|happened|encountered|dealt with|\bbefore\b|in the past|seen this|had this", q))
        q_terms = (set(u.keywords) | set(u.context_keywords)) - {"problem", "issue", "face", "faced", "befor"}
        statements: list[Statement] = []
        memories_used: list[dict[str, Any]] = []

        def memory_statement(memory: dict[str, Any]) -> None:
            first = sentence_spans(memory["description"])
            lead = memory["description"][first[0][0]:first[0][1]] if first else memory["title"]
            cites = self.cited(memory["description"], list(memory.get("document_ids") or []),
                               ("memory", memory["id"], memory["title"]), 0.3)
            statements.append(Statement([Segment(_end(f"**On record: {memory['title']}** ({_date(memory['date'])}): "
                                                      f"{lead.rstrip('.')}"), cites)]))
            memories_used.append(memory)

        if not u.entities:
            lessons = [m for m in records.memories if not m["archived"] and m["category"] == "lesson_learned"]
            if faced and (u.unresolved_reference or not q_terms):
                for memory in lessons[:4]:
                    memory_statement(memory)
                if not statements:
                    return None
                return Draft(strategy="structured:lessons_on_record", statements=statements, confidence=0.55,
                             basis="No specific problem was named, so these are the recurring problems and lessons "
                                   "on record that you can access.",
                             notes=["No specific problem was named; listing recorded lessons."],
                             projects=[p for m in memories_used for p in m.get("project_ids") or []][:4])
            return None

        patterns = {entity["id"] for entity in u.entities}
        meetings_by_doc = {m["document_id"]: m for m in records.meetings if m.get("document_id")}
        items: list[tuple[float, str, str, str, int, int]] = []
        for document_id in self.r.graph_documents:
            doc = records.documents.get(document_id)
            if doc is None or doc.get("superseded_by") or doc["doc_type"] == "spreadsheet":
                continue  # a table row is a record, not a discussion
            found = self._mention_sentence(document_id, patterns, q_terms, faced)
            if found is None:
                continue
            meeting = meetings_by_doc.get(document_id)
            day = (meeting or {}).get("date") or doc.get("doc_date") or ""
            score = found[0] + (0.5 if meeting else 0.0)
            items.append((score, ("1" if meeting else "0") + day, document_id,
                          meeting["title"] if meeting else doc["title"], found[1], found[2]))
        entity_ids = {e["ref_id"] for e in u.entities}
        entity_names = [fold(e["name"]) for e in u.entities]
        for memory in records.memories:
            if memory["archived"]:
                continue
            body = fold(memory["title"] + " " + memory["description"])
            linked = any(name in body for name in entity_names) or bool(entity_ids & set(memory.get("project_ids")
                                                                                         or []))
            if not linked:
                continue
            relevant = memory["category"] in ("lesson_learned", "project_history") if faced else \
                any(name in body for name in entity_names)
            overlap = len(q_terms & content_terms(body)) / len(q_terms) if q_terms else 0.0
            if relevant and (not faced or overlap >= 0.3 or _HISTORY_CUE.search(body)):
                memories_used.append(memory)
        if faced:
            memories_used.sort(key=lambda m: (-(len(q_terms & content_terms(m["title"] + " " + m["description"]))),
                                              m["date"] or ""))
            chosen_memories, memories_used = memories_used[:2], []
            for memory in chosen_memories:
                memory_statement(memory)
            items.sort(key=lambda i: (-i[0], i[1]))
            items = [i for i in items if i[0] >= 1.5][:3]
        else:
            items.sort(key=lambda i: (i[1], i[0]), reverse=True)
            items = items[:6]
        for _score, day, document_id, title, start, end in items:
            segments = self.quote(document_id, start, end)
            if segments:
                segments[0].text = f"**{title}** ({_date(day[1:])}): {segments[0].text}"
                statements.append(Statement(segments))
        if not faced:
            for memory in memories_used[:2]:
                memory_statement(memory)
        if not statements:
            return None
        return Draft(strategy="structured:history", statements=statements, confidence=0.85 if items else 0.7,
                     basis="Meetings, documents and memory records linked in the knowledge graph to the entity in "
                           "the question, newest first." if not faced else
                           "Lessons and earlier occurrences on record for the entity carried over from the "
                           "conversation.",
                     meetings=[meetings_by_doc[i[2]]["id"] for i in items if i[2] in meetings_by_doc],
                     projects=[e["ref_id"] for e in u.entities if e["type"] == "project"])

    # ------------------------------------------------------------------ summarise a topic
    def _document_line(self, doc: dict[str, Any], max_sentences: int = 2) -> Statement | None:
        text = self.records.text(doc["id"])
        summary = intelligence.summarise(text, doc["title"])
        label = f"**{doc['title']}** ({DOC_TYPES.get(doc['doc_type'], 'Document')}, {_date(doc.get('doc_date'))})"
        segments: list[Segment] = []
        words = 0
        for sentence in summary["sentences"][:max_sentences]:
            words += len(sentence["text"].split())
            if segments and words > 60:
                break
            segments += self.quote(doc["id"], sentence["start"], sentence["end"])
        if segments:
            segments[0].text = f"{label}: {segments[0].text}"
            return Statement(segments)
        positions = self.r.index.by_document.get(doc["id"], [])
        if not positions:
            return None
        n = self.book.passage(self.r.index.chunks[positions[0]])
        return Statement([Segment(_end(f"{label}: {summary['text'].rstrip('.')}"), [n])]) if n else None

    def summarise(self) -> Draft | None:
        u, records = self.u, self.records
        entity = next((e for e in u.entities if e["type"] in ("project", "supplier", "customer", "employee")), None)
        statements: list[Statement] = []
        projects: list[str] = []
        if entity:
            counts = {row["document_id"]: row["n"] for row in self.brain.store.all(
                "SELECT document_id, n FROM document_mentions WHERE company_id = ? AND entity_id = ?",
                (records.company_id, entity["id"]))}
            docs = []
            for document_id in self.r.graph_documents:
                doc = records.documents.get(document_id)
                if doc is None or doc.get("superseded_by"):
                    continue
                primary = entity["type"] == "project" and doc.get("project_id") == entity["ref_id"]
                mentions = counts.get(document_id, 0)
                if primary or mentions >= 2:
                    docs.append((0 if primary else 1, -mentions, doc.get("doc_date") or "", doc))
            docs.sort(key=lambda d: (d[0], d[1], d[2]))
            if entity["type"] == "project":
                project = records.projects.get(entity["ref_id"])
                if project:
                    projects.append(project["id"])
                    intro = (f"**{project['name']}** ({project['status'].replace('_', ' ')}; lead "
                             f"{records.name(project.get('lead_id'))}, sponsor "
                             f"{records.name(project.get('sponsor_id'))}): {project['summary']}")
                    n = self.book.record("project", project["id"], project["name"], project["summary"])
                    statements.append(Statement([Segment(_end(intro.rstrip(".")), [n])], bullet=False))
            for _primary, _mentions, _day, doc in docs[:8]:
                line = self._document_line(doc)
                if line:
                    statements.append(line)
        else:
            if self.r.coverage < MIN_COVERAGE or self.thin_subject():
                return None
            named = self.named_documents()
            ranked = sorted(((d, s) for d, s in self.r.document_scores.items() if not named or d in named),
                            key=lambda kv: -kv[1])
            best = ranked[0][1] if ranked else 0.0
            for document_id, score in ranked[:5]:
                doc = records.documents.get(document_id)
                if doc is None or score < 0.4 * best or doc.get("superseded_by"):
                    continue
                line = self._document_line(doc)
                if line:
                    statements.append(line)
        if len(statements) < 1 or (entity and len(statements) < 2):
            return None
        return Draft(strategy="structured:topic_summary", statements=statements, confidence=0.85,
                     basis="One line per related document, quoted from each document's extractive summary; "
                           "documents are those linked to the entity in the knowledge graph.", projects=projects)

    # ------------------------------------------------------------------ find a document
    def find_document(self) -> Draft | None:
        u, records, r = self.u, self.records, self.r
        scores = {doc_id: score for doc_id, score in r.document_scores.items() if doc_id in records.documents}
        if not scores:
            return None
        wants_old = bool(re.search(r"\b(?:v1|version 1|old(?:er)? version|previous version)\b", fold(u.question)))
        pool = {doc_id: score for doc_id, score in scores.items()
                if wants_old or not records.documents[doc_id].get("superseded_by")}
        if u.doc_types:
            typed = {doc_id: score for doc_id, score in pool.items()
                     if records.documents[doc_id]["doc_type"] in u.doc_types}
            if not typed:
                wanted = " or ".join(DOC_TYPES.get(t, t).lower() for t in u.doc_types[:2])
                return Draft(strategy="abstain", abstain_reason=f"No {wanted} matching the question is among the "
                                                                "documents you can access.")
            pool = typed
        elif r.coverage < MIN_COVERAGE:
            return None
        named = self.named_documents()
        if self.thin_subject() or (named and not named & set(pool)):
            return None  # no document the caller may open carries the name that was asked for
        if named and not u.doc_types:
            pool = {doc_id: score for doc_id, score in pool.items() if doc_id in named}
        if not pool:
            return None
        best = max(pool.values())
        close = [doc_id for doc_id, score in pool.items() if score >= 0.4 * best]
        if u.wants_latest or u.wants_current:
            close.sort(key=lambda d: (records.documents[d].get("doc_date") or "", pool[d]), reverse=True)
        else:
            close.sort(key=lambda d: pool[d], reverse=True)
        statements: list[Statement] = []
        people: list[str] = []
        for position, document_id in enumerate(close[:3]):
            doc = records.documents[document_id]
            owner = records.name(doc.get("owner_id"))
            details = [DOC_TYPES.get(doc["doc_type"], "Document").lower()]
            if doc.get("doc_date"):
                details.append(f"dated {_date(doc['doc_date'])}")
            if owner:
                details.append(f"owner {owner}")
            if doc.get("department"):
                details.append(doc["department"])
            if position == 0:
                adjective = "latest" if (u.wants_latest or u.wants_current) else "best"
                lead = f"The {adjective} match is **{doc['title']}** ({', '.join(details)})"
            else:
                lead = f"Also found: **{doc['title']}** ({', '.join(details)})"
            body = self.sentences(document_id)
            found = self.support(" ".join(r.query_terms), [document_id], 0.2)
            target = (found[1], found[2]) if found else ((body[0][0], body[0][1]) if body else None)
            n = self.book.span(document_id, *target) if target else None
            if n is None:
                positions = r.index.by_document.get(document_id, [])
                n = self.book.passage(r.index.chunks[positions[0]]) if positions else None
            if n is None:
                continue
            statements.append(Statement([Segment(_end(lead), [n])], bullet=position > 0))
            if position == 0:
                summary = intelligence.summarise(records.text(document_id), doc["title"])
                for sentence in summary["sentences"][:2]:
                    statements.append(Statement(self.quote(document_id, sentence["start"], sentence["end"])))
                if doc.get("owner_id"):
                    people.append(doc["owner_id"])
        if not statements:
            return None
        return Draft(strategy="structured:find_document", statements=statements, confidence=0.88,
                     basis="Documents ranked by relevance" + (", newest first among the close matches."
                                                              if (u.wants_latest or u.wants_current) else "."),
                     people=people)
