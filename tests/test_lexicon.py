"""Question terms and their variants: the wording of a question should not decide whether it is answered.

These are properties of the matching itself (inflection, derivation, general synonyms, expressions, numbers), tested
on small vocabularies and on the seeded index, independent of any particular question set.
"""

from __future__ import annotations

import pytest

from companybrain.knowledge.view import Records
from companybrain.retrieval import lexicon
from companybrain.retrieval.retrieve import (
    UNKNOWN_AMOUNT_WEIGHT,
    analyse_query,
    coverage_of,
    present_terms,
    retrieve,
)
from companybrain.retrieval.understand import understand
from companybrain.runtime import Brain
from companybrain.textproc.text import content_terms, light_stem

from .conftest import CFO, COMPANY, EMPLOYEE, who


def forms(word: str, vocabulary: set[str]) -> frozenset[str]:
    return lexicon.variants(light_stem(word), vocabulary.__contains__)


# ---------------------------------------------------------------------------------------------- word forms
@pytest.mark.parametrize(("a", "b"), [
    ("expanding", "expansion"), ("approve", "approval"), ("quotes", "quotations"), ("nightly", "night"),
    ("travelling", "travel"), ("manage", "management"), ("renew", "renewal"), ("decide", "decision"),
])
def test_inflections_and_derivations_are_one_word(a: str, b: str) -> None:
    assert lexicon.related(light_stem(a), light_stem(b)), (a, b)
    assert lexicon.same_word(light_stem(a), light_stem(b))


@pytest.mark.parametrize(("a", "b"), [
    ("police", "policy"), ("organisation", "organ"), ("vendor", "supplier"), ("party", "partner"),
    ("contract", "contact"), ("invoice", "invite"),
])
def test_words_that_only_look_alike_are_not_one_word(a: str, b: str) -> None:
    """Suffix stripping has false friends (a "station" and a "state" share a root); the common ones do not match."""
    assert not lexicon.related(light_stem(a), light_stem(b)), (a, b)


def test_irregular_verbs_match_their_other_forms() -> None:
    assert light_stem("bought") in forms("buy", {"bought"})
    assert light_stem("chose") in forms("choose", {light_stem("chose")})
    assert lexicon.same_word("buy", "bought") and not lexicon.same_word("buy", "purchas")


# ---------------------------------------------------------------------------------------------- synonyms
@pytest.mark.parametrize(("asked", "written"), [
    ("vendor", "supplier"), ("quote", "quotation"), ("food", "meal"), ("buy", "purchase"),
    ("agreement", "contract"), ("reimburse", "refund"),
])
def test_general_synonyms_count_as_the_same_term(asked: str, written: str) -> None:
    vocabulary = {light_stem(written)}
    assert light_stem(written) in forms(asked, vocabulary)
    assert light_stem(asked) in forms(written, {light_stem(asked)}), "the table is symmetric"


def test_variants_are_limited_to_the_vocabulary_of_the_index() -> None:
    assert forms("vendor", set()) == {"vendor"}, "a synonym no permitted document contains has no effect"
    assert forms("vendor", {"supplier", "provider", "bicycl"}) == {"vendor", "supplier", "provider"}
    assert forms("bicycle", {"supplier"}) == {light_stem("bicycle")}


def test_a_country_stands_for_abroad() -> None:
    assert forms("spain", {"abroad", "country"}) >= {"abroad", "country"}
    assert lexicon.place_variants("turin") == frozenset()


# ---------------------------------------------------------------------------------------------- expressions
@pytest.mark.parametrize(("question", "means"), [
    ("Do I need a sign-off first?", "approval"),
    ("Is two-factor login required?", "authentication"),
    ("How much was set aside for training?", "budget"),
    ("Does the contract renew by itself?", "automatically"),
    ("Can I work from home on Mondays?", "remote"),
])
def test_multi_word_expressions_are_one_term(question: str, means: str) -> None:
    found = lexicon.phrase_variants(question)
    assert len(found) == 1
    (start, end), stems = found[0]
    assert light_stem(means) in stems
    assert 0 <= start < end <= len(question)


# ---------------------------------------------------------------------------------------------- numbers
@pytest.mark.parametrize(("text", "tokens"), [
    ("five thousand euros", ["5", "000"]), ("over 5000 euros", ["5", "000"]), ("two quotes", ["2"]),
    ("twenty five days", ["25"]), ("ninety days", ["90"]), ("one hundred thousand", ["100", "000"]),
    ("in 2026", []), ("no numbers here", []),
])
def test_numbers_are_matched_the_way_documents_write_them(text: str, tokens: list[str]) -> None:
    assert lexicon.number_tokens(text) == tokens


def test_years_are_not_amounts() -> None:
    assert lexicon.is_year("2026") and lexicon.is_number("2026")
    assert lexicon.is_number("700") and not lexicon.is_year("700") and not lexicon.is_number("seven")


# ---------------------------------------------------------------------------------------------- query analysis
def test_question_terms_carry_their_variants_and_rare_terms_weigh_most(shared_brain: Brain) -> None:
    index = shared_brain.index.scope(who(shared_brain, EMPLOYEE))
    weights, variants, unknown = analyse_query(
        index, "How many quotes does a vendor purchase over five thousand euros need?")
    assert unknown == []
    assert set(weights) == {"quot", "vendor", "purchas", "euro", "5", "000"}, "grammar words are not terms"
    assert "quotation" in variants["quot"] and "supplier" in variants["vendor"] and "eur" in variants["euro"]
    assert all(form in index.df for term, forms_ in variants.items() for form in forms_ if form != term)
    assert weights["quot"] > weights["vendor"] > weights["euro"], "the rarer the word, the more it weighs"
    # A term weighs what its most common form weighs: "vendor" is as common as "supplier" is in the documents.
    assert weights["vendor"] == pytest.approx(index.idf_of(index.df["supplier"]))


def test_terms_no_permitted_document_contains_are_reported_as_unknown(shared_brain: Brain) -> None:
    index = shared_brain.index.scope(who(shared_brain, EMPLOYEE))
    weights, _, unknown = analyse_query(index, "Where can I park my bicycle in 2031?")
    assert unknown == ["park", "bicycl", "2031"]
    assert all(weights[term] == pytest.approx(index.idf_of(0)) for term in unknown), "an unknown year keeps its weight"
    # An amount in the question is an example to hold against a rule, not a fact the documents must state.
    weights, _, unknown = analyse_query(index, "Can I put 700 euros on my expenses already?")
    assert unknown == ["700"] and set(weights) == {"700", "euro", "expens"}, "'put' and 'already' are not topics"
    assert weights["700"] == pytest.approx(UNKNOWN_AMOUNT_WEIGHT * index.idf_of(0))
    assert weights["700"] < weights["expens"]


def test_words_inside_an_expression_are_not_counted_twice(shared_brain: Brain) -> None:
    index = shared_brain.index.scope(who(shared_brain, EMPLOYEE))
    weights, variants, _ = analyse_query(index, "Is two-factor login required?")
    assert set(weights) == {"two factor", "login"}, "'two' inside 'two-factor' is not the number 2"
    assert {"multi", "factor", "authentication"} <= variants["two factor"]


def test_unknown_terms_depend_on_what_the_caller_may_see(shared_brain: Brain) -> None:
    """Statistics come from the caller's own index: a word that only restricted documents use is unknown."""
    question = "What was the total gross payroll?"
    _, _, for_employee = analyse_query(shared_brain.index.scope(who(shared_brain, EMPLOYEE)), question)
    _, _, for_hr = analyse_query(shared_brain.index.scope(who(shared_brain, "emp_hannah_vogel")), question)
    assert "gross" in for_employee and for_hr == []


def test_coverage_counts_a_term_in_any_of_its_forms() -> None:
    weights = {"vendor": 2.0, "quot": 2.0, "bicycl": 4.0}
    variants = {"vendor": frozenset({"vendor", "supplier"}), "quot": frozenset({"quot", "quotation"}),
                "bicycl": frozenset({"bicycl"})}
    sentence = content_terms("The buyer must obtain three quotations from each supplier.")
    present = present_terms(variants, sentence)
    assert present == {"vendor", "quot"}
    assert coverage_of(weights, present) == pytest.approx(0.5), "the absent rare term holds half of the weight"
    assert coverage_of({}, present) == 0.0


@pytest.mark.parametrize(("question", "user", "gold"), [
    ("Which vendor do we prefer for laptops and other IT hardware?", EMPLOYEE, "doc_procurement_policy"),
    ("How many quotations are needed for a purchase above five thousand euros?", EMPLOYEE,
     "doc_procurement_policy"),
    ("What is the maximum hotel cost per night on a work trip?", EMPLOYEE, "doc_expense_policy"),
    ("Is multi-factor login mandatory for remote access?", EMPLOYEE, "doc_information_security_policy"),
    ("How much is provisioned for the Alpine debt?", CFO, "doc_alpine_receivables_credit_risk_memo"),
])
def test_paraphrases_rank_the_document_that_uses_other_words(shared_brain: Brain, question: str, user: str,
                                                            gold: str) -> None:
    principal = who(shared_brain, user)
    records = Records(shared_brain, principal)
    understanding = understand(question, shared_brain.gazetteer(COMPANY), records, shared_brain.today(), None)
    result = retrieve(shared_brain, shared_brain.index.scope(principal), records, understanding)
    assert gold in [p.doc["id"] for p in result.passages[:3]], [p.doc["id"] for p in result.passages[:3]]
    assert result.coverage >= 0.6 and result.best_position is not None
    assert result.dense_agrees is False and result.dense_similarity is None, "no dense signal in keyword mode"
    assert result.as_trace()["unknown_terms"] == result.unknown_terms
