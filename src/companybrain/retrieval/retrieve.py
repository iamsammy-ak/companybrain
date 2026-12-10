"""Passage retrieval: candidates, knowledge-graph expansion, metadata-aware ranking and diversity.

The index handed to this module is already restricted to the documents the caller may see (see
:mod:`companybrain.retrieval.index`), so every number computed here (scores, term statistics, candidate counts) is
derived from permitted content only.

Ranking: BM25 over ``title + section + passage`` (fused with dense cosine similarity when local embeddings are
active), then multiplicative boosts that are recorded per passage so the answer's trace can show them:

* documents linked in the knowledge graph to an entity named in the question;
* the document type the question asks for ("agreement", "policy", "report");
* the department named in the question;
* documents dated inside the period the question names;
* recency, when the question says "latest" or "current";
* superseded versions are demoted and flagged, unless the question asks about an older version.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import numpy as np

from ..knowledge.view import Records
from ..textproc.text import STOPWORDS, fold, light_stem, tokenize
from . import fusion, lexicon
from .index import SearchIndex
from .understand import _NOISE, Understanding

if TYPE_CHECKING:
    from ..runtime import Brain

TOP_K = 8
PER_DOCUMENT = 2
CANDIDATES = 60
SYNONYM_WEIGHT = 0.5    # share of a synonym's score that counts in ranking (it counts in full as evidence)
DENSE_SUPPORT = 0.7     # cosine similarity from which the nearest passage in meaning supports answering
EVIDENCE_PASSAGES = 5  # how many top passages are examined for evidence that the question is covered
ALPHA = 0.5  # weight of the dense score in hybrid fusion
OLD_VERSION = re.compile(r"\b(?:v1|version 1|old(?:er)? version|previous version|first version|superseded)\b",
                          re.IGNORECASE)
_NOISE_STEMS = frozenset(light_stem(w) for w in _NOISE)
_QUESTION_WORDS = frozenset({"what", "when", "where", "which", "who", "whom", "whose", "why", "how", "did", "do",
                             "does", "is", "are", "was", "were", "our", "we", "us", "have", "has", "had"})


@dataclass
class Passage:
    position: int
    chunk: dict[str, Any]
    doc: dict[str, Any]
    score: float
    base: float
    reasons: list[str] = field(default_factory=list)

    @property
    def superseded(self) -> bool:
        return self.doc.get("superseded_by") is not None


@dataclass
class Retrieval:
    index: SearchIndex
    engine: str
    passages: list[Passage] = field(default_factory=list)
    query_terms: dict[str, float] = field(default_factory=dict)  # question term -> weight (idf in this index)
    variants: dict[str, frozenset[str]] = field(default_factory=dict)  # question term -> stems that count as it
    unknown_terms: list[str] = field(default_factory=list)  # terms no permitted passage contains in any form
    best_position: int | None = None  # the passage that covers the question best
    dense_similarity: float | None = None  # hybrid only: cosine similarity of that passage to the question
    dense_agrees: bool = False  # hybrid only: that passage is also the closest one in meaning, and close enough
    _canonical: dict[str, str] | None = field(default=None, repr=False)
    candidates: int = 0
    coverage: float = 0.0
    matched_terms: list[str] = field(default_factory=list)
    missing_terms: list[str] = field(default_factory=list)
    graph_documents: dict[str, list[str]] = field(default_factory=dict)  # document id -> entity names
    boosts: list[str] = field(default_factory=list)
    document_scores: dict[str, float] = field(default_factory=dict)
    phrase_hits: list[str] = field(default_factory=list)

    def present(self, terms: frozenset[str] | set[str]) -> frozenset[str]:
        """The question terms found in ``terms`` (stems of a passage or sentence), in any of their forms."""
        return present_terms(self.variants, terms)

    def cover(self, terms: frozenset[str] | set[str]) -> float:
        """Weighted share of the question's terms that ``terms`` contain."""
        return coverage_of(self.query_terms, self.present(terms))

    @property
    def canonical(self) -> dict[str, str]:
        """Form -> question term, for the forms of single-word question terms."""
        if self._canonical is None:
            mapping: dict[str, str] = {}
            for term, forms in self.variants.items():
                if " " in term:
                    continue
                for form in forms:
                    mapping.setdefault(form, term)
            self._canonical = mapping
        return self._canonical

    def as_trace(self) -> dict[str, Any]:
        return {"engine": self.engine, "searchable_documents": len(self.index.docs),
                "searchable_passages": self.index.n, "candidates": self.candidates,
                "passages_kept": len(self.passages), "documents_kept": len({p.doc["id"] for p in self.passages}),
                "evidence_coverage": round(self.coverage, 3), "matched_terms": self.matched_terms,
                "unknown_terms": self.unknown_terms,
                "missing_terms": self.missing_terms, "phrase_matches": self.phrase_hits, "boosts": self.boosts,
                "graph_expansion": [{"document_id": doc_id, "linked_to": names}
                                    for doc_id, names in list(self.graph_documents.items())[:12]]}


#: Weight of an amount in the question that no document contains ("spending 700 euros" is an example to hold
#: against a rule, not a fact the documents should state). A year that no document contains keeps its full weight.
UNKNOWN_AMOUNT_WEIGHT = 0.25


def analyse_query(index: SearchIndex, question: str, extra: list[str] | None = None) \
        -> tuple[dict[str, float], dict[str, frozenset[str]], list[str]]:
    """The question's informative terms: ``(weights, variants, unknown)``.

    A term is a stemmed content word, a number, or a multi-word expression that means one thing. Its *variants*
    are the stems that count as the same term in a document (inflections, derivations, general synonyms; see
    :mod:`companybrain.retrieval.lexicon`), limited to stems that occur in the caller's index. Its *weight* is
    the inverse passage frequency of its most common variant, so rare, topic-carrying words weigh most and a
    word the documents use on every page weighs little. *Unknown* terms occur in no permitted passage in any
    form: they are what the documents the caller may see do not talk about."""
    def known(stem: str) -> bool:
        return stem in index.df

    folded = fold(question)
    weights: dict[str, float] = {}
    variants: dict[str, frozenset[str]] = {}
    consumed: set[str] = set()
    rest = folded  # the question without its multi-word expressions ("two-factor" is not the number two)
    for (start, end), stems in lexicon.phrase_variants(question):
        words = tokenize(folded[start:end], stopwords=False)
        consumed.update(words)
        key = " ".join(words)
        variants[key] = frozenset(s for s in stems | set(words) if known(s)) or frozenset({key})
        rest = rest[:start] + " " * (end - start) + rest[end:]
    numbers = lexicon.number_tokens(rest)
    if numbers:
        consumed.update(light_stem(word) for word in lexicon.number_words(rest))
    tokens = [t for t in tokenize(question) if t not in consumed] + numbers \
        + [light_stem(t) for t in (extra or [])]
    for token in tokens:
        if token in _NOISE_STEMS or token in _QUESTION_WORDS or token in STOPWORDS or token in lexicon.LIGHT_STEMS:
            continue
        if len(token) < 2 and not token.isdigit():  # "wave 2" and "version 1" need their number
            continue
        if token not in variants:
            variants[token] = lexicon.variants(token, known) | index.derived(token)
    unknown: list[str] = []
    for term, forms in variants.items():
        frequency = max((index.df.get(form, 0) for form in forms), default=0)
        weight = index.idf_of(frequency)
        if frequency == 0:
            unknown.append(term)
            if lexicon.is_number(term) and not lexicon.is_year(term):
                weight *= UNKNOWN_AMOUNT_WEIGHT
        weights[term] = weight
    return weights, variants, unknown


def query_terms(index: SearchIndex, question: str, extra: list[str] | None = None) -> dict[str, float]:
    """The question's informative terms with their weights (see :func:`analyse_query`)."""
    return analyse_query(index, question, extra)[0]


def present_terms(variants: dict[str, frozenset[str]], terms: frozenset[str] | set[str]) -> frozenset[str]:
    """The question terms that ``terms`` (the stems of a passage or a sentence) contain in one of their forms."""
    return frozenset(term for term, forms in variants.items() if not forms.isdisjoint(terms))


def coverage_of(terms: dict[str, float], present: frozenset[str] | set[str]) -> float:
    """Share of the question's term weight found in ``present`` (0 when the question has no content terms)."""
    total = sum(terms.values())
    if total <= 0:
        return 0.0
    return sum(weight for term, weight in terms.items() if term in present) / total


def question_pairs(question: str, terms: dict[str, float]) -> set[tuple[str, str]]:
    """Neighbouring informative terms of a question: its phrases ("cloud migration", "salary review").

    A generic time phrase ("next year", "last quarter") is left out: it occurs in documents on any subject, so
    finding it says nothing about whether the question is covered."""
    sequence = [t for t in tokenize(question) if t in terms]
    time = lexicon.time_terms(question)
    return {(a, b) for a, b in zip(sequence, sequence[1:], strict=False)
            if a != b and a not in time and b not in time}


def graph_documents(records: Records, understanding: Understanding) -> dict[str, list[str]]:
    """Visible documents linked in the knowledge graph to the entities named in the question."""
    wanted = {e["id"]: e["name"] for e in understanding.entities}
    if not wanted:
        return {}
    meeting_docs = {f"meeting:{m['id']}": m["document_id"] for m in records.meetings if m.get("document_id")}
    decision_docs = {f"decision:{d['id']}": d["document_id"] for d in records.decisions if d.get("document_id")}
    out: dict[str, list[str]] = {}

    def link(document_id: str | None, name: str) -> None:
        if document_id and document_id in records.documents and name not in out.setdefault(document_id, []):
            out[document_id].append(name)

    for relation in records.relations:
        for this, other in ((relation["source_id"], relation["target_id"]),
                            (relation["target_id"], relation["source_id"])):
            if this not in wanted:
                continue
            name = wanted[this]
            if other.startswith("document:"):
                link(other.split(":", 1)[1], name)
            elif other in meeting_docs:
                link(meeting_docs[other], name)
            elif other in decision_docs:
                link(decision_docs[other], name)
            elif relation["evidence_document_id"]:
                link(relation["evidence_document_id"], name)
    for doc_id, doc in records.documents.items():
        for entity in understanding.entities:
            if entity["type"] == "project" and doc.get("project_id") == entity["ref_id"]:
                link(doc_id, entity["name"])
    return out


def retrieve(brain: Brain, index: SearchIndex, records: Records, understanding: Understanding,
             *, top_k: int = TOP_K) -> Retrieval:
    engine = "hybrid" if brain.semantic.active and index.vectors is not None else "keyword"
    result = Retrieval(index=index, engine=engine)
    question = understanding.question
    expansion = [word for e in understanding.entities for word in re.findall(r"\w+", e["name"])]
    expansion += understanding.context_keywords
    result.query_terms, result.variants, result.unknown_terms = analyse_query(
        index, question, understanding.context_keywords)
    result.graph_documents = graph_documents(records, understanding)
    if not index.n:
        return result

    tokens = [t for t in tokenize(question) if t not in _NOISE_STEMS] + tokenize(" ".join(expansion))
    sparse_scores = index.score(tokens)
    # A term counts once, by its best form: a passage that says "expansion" scores for "expanding" in the
    # question. Another form of the same word counts in full; a synonym ("supplier" for "vendor") counts for
    # less, so that the wording of the question still decides between passages that both fit.
    for term, forms in result.variants.items():
        others = [form for form in forms if form != term]
        if not others:
            continue
        own = index.score([term]) if term in index.df else np.zeros(index.n)
        same_word, synonym = own, own
        for form in others:
            if " " not in term and lexicon.same_word(term, form):
                same_word = np.maximum(same_word, index.score([form]))
            else:
                synonym = np.maximum(synonym, index.score([form]))
        sparse_scores = sparse_scores + (same_word - own) + SYNONYM_WEIGHT * np.maximum(synonym - same_word, 0.0)
    candidates = np.flatnonzero(sparse_scores > 0)
    base = np.zeros(index.n)
    dense_scores: np.ndarray | None = None
    if engine == "hybrid":
        dense_scores = index.dense(brain.semantic.embed_query(question))
        sparse_top = fusion.top_k(sparse_scores, CANDIDATES, min_score=0.0)
        dense_top = fusion.top_k(dense_scores, CANDIDATES) if dense_scores is not None else fusion.empty()
        positions, fused = fusion.convex(sparse_top, dense_top, alpha=ALPHA)
        base[positions] = fused
        candidates = positions
    elif candidates.size:
        top = float(sparse_scores[candidates].max())
        base[candidates] = sparse_scores[candidates] / top if top > 0 else 0.0
    result.candidates = int(candidates.size)
    if not candidates.size:
        return result

    wants_old = bool(OLD_VERSION.search(question))
    dates = sorted({index.docs[index.chunks[int(p)]["document_id"]].get("doc_date") or "" for p in candidates})
    newest_rank = {d: i for i, d in enumerate(dates)}
    time_span = understanding.time
    boosts_used: set[str] = set()
    scored: list[Passage] = []
    for position in candidates:
        position = int(position)
        chunk = index.chunks[position]
        doc = index.docs[chunk["document_id"]]
        score = float(base[position])
        reasons: list[str] = []
        if doc["id"] in result.graph_documents:
            score *= 1.25
            reasons.append("linked in the knowledge graph to " + ", ".join(result.graph_documents[doc["id"]][:2]))
            boosts_used.add("knowledge-graph link to a named entity")
        if understanding.doc_types and doc["doc_type"] in understanding.doc_types:
            score *= 1.3
            reasons.append(f"document type matches ({doc['doc_type'].replace('_', ' ')})")
            boosts_used.add("document type asked for")
        if understanding.departments and doc.get("department") in understanding.departments:
            score *= 1.15
            reasons.append(f"department matches ({doc['department']})")
            boosts_used.add("department named in the question")
        day = doc.get("doc_date") or ""
        if time_span and day and time_span["start"] <= day <= time_span["end"]:
            score *= 1.5
            reasons.append(f"dated in {time_span['label']}")
            boosts_used.add(f"dated in {time_span['label']}")
        if (understanding.wants_latest or understanding.wants_current) and len(dates) > 1:
            score *= 1.0 + 0.3 * newest_rank[day] / (len(dates) - 1)
            boosts_used.add("recency (the question asks for the latest or current)")
        if doc.get("superseded_by") and not wants_old:
            score *= 0.45
            reasons.append("superseded version, demoted")
            boosts_used.add("superseded versions demoted")
        scored.append(Passage(position=position, chunk=chunk, doc=doc, score=score, base=float(base[position]),
                              reasons=reasons))
    scored.sort(key=lambda p: (-p.score, p.doc["id"], p.chunk["ord"]))
    counted: dict[str, int] = {}
    for passage in scored:  # a document's score is the sum of its two best passages
        seen = counted.get(passage.doc["id"], 0)
        if seen < 2:
            result.document_scores[passage.doc["id"]] = result.document_scores.get(passage.doc["id"], 0.0) \
                + passage.score
        counted[passage.doc["id"]] = seen + 1

    per_document: dict[str, int] = {}
    for passage in scored:
        if per_document.get(passage.doc["id"], 0) >= PER_DOCUMENT:
            continue
        per_document[passage.doc["id"]] = per_document.get(passage.doc["id"], 0) + 1
        result.passages.append(passage)
        if len(result.passages) >= top_k:
            break
    result.boosts = sorted(boosts_used)

    # Evidence coverage: how much of the question's term weight the best passages contain.
    best: frozenset[str] = frozenset()
    for passage in result.passages[:EVIDENCE_PASSAGES]:
        present = result.present(index.term_sets[passage.position])
        cover = coverage_of(result.query_terms, present)
        if cover > result.coverage:
            result.coverage, best, result.best_position = cover, present, passage.position
    result.matched_terms = sorted(t for t in result.query_terms if t in best)
    result.missing_terms = sorted(t for t in result.query_terms if t not in best)
    if dense_scores is not None and result.best_position is not None:
        # A second opinion that can only support answering: the passage that shares the question's informative
        # words is also the nearest passage in meaning. It is never used to refuse.
        result.dense_similarity = float(dense_scores[result.best_position])
        result.dense_agrees = int(np.argmax(dense_scores)) == result.best_position \
            and result.dense_similarity >= DENSE_SUPPORT

    # Phrase evidence: do two neighbouring content words of the question also stand next to each other in a top
    # passage ("salary review", "cloud migration")? Scattered single words are much weaker evidence than a phrase.
    pairs = question_pairs(question, result.query_terms)
    hits = set()
    for passage in result.passages:
        canonical = [result.canonical.get(token, token) for token in index.tokens[passage.position]]
        adjacent = set(zip(canonical, canonical[1:], strict=False))
        hits |= pairs & adjacent
    result.phrase_hits = sorted(" ".join(pair) for pair in hits)
    return result
