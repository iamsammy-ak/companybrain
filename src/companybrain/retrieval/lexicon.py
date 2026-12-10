"""A small general lexicon for matching a question against documents that use other words.

People rarely ask in the words of the document: "nightly limit" for "per night", "vendor" for "supplier", "five
thousand" for "5,000", "bought" for "buy", "expanding" for "expansion". Exact stem overlap treats each of these as
a missing term. This module gives every question term a set of *variants* that count as the same term:

* inflection the light stemmer does not cover: ``-ly`` adverbs, comparatives, common irregular verbs;
* derivation: ``expand`` / ``expansion``, ``approve`` / ``approval``, ``quote`` / ``quotation``;
* a table of general workplace synonyms (not specific to any company or document set);
* multi-word expressions that mean one thing ("sign off" is an approval, "set aside" is a budget);
* numbers written as words or without separators.

Variants are generated generously and then filtered by the vocabulary of the caller's index, so a variant that no
permitted document contains has no effect. Nothing here is learned from the documents; it is plain English.

The module also names the words that shape a question without being its subject (:data:`LIGHT_WORDS`), so that
"put", "already" or "anyone" in a question are not treated as topics the documents fail to mention.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable

from ..textproc.text import fold, light_stem

#: Words that carry a question's grammar or tone, not its topic. They never count for or against the evidence.
LIGHT_WORDS: frozenset[str] = frozenset(
    """
    anyone anybody someone somebody everyone everybody nobody one ones else whoever whatever instead
    quickly quick fast soon far near
    away already yet still really actually exactly currently usually normally generally typically again
    put puts get gets got go goes going gone went come comes came coming make makes made let lets
    able allowed possible necessary required require requires need needs needed supposed okay ok
    big bigger biggest large larger small smaller high higher highest low lower lowest
    kind sort type way thing things stuff lot lots bit amount number
    please thanks hello hi hey
    want wants wanted like know knows give gives gave take takes took taken
    look looks looking ask asks asked wonder according regarding
    happen happens happened occur occurs occurred
    there here ever never always often sometimes
    us we our ours i me my mine you your
    """.split()
)

_GROUPS: tuple[str, ...] = (
    # purchasing and suppliers
    "vendor supplier provider",
    "quote quotation bid offer tender",
    "buy purchase procure acquire",
    "order requisition",
    "request requisition",
    "contract agreement deal",
    "renew renewal extend extension prolong",
    "terminate termination cancel cancellation",
    "invoice bill",
    "discount rebate reduction",
    "deliver delivery shipment shipping ship freight",
    "stock inventory",
    "warehouse depot",
    # money
    "money budget fund funding allocation allocate",
    "euro eur", "dollar usd", "pound gbp",
    "value worth amount",
    "cost expense spend spending expenditure charge",
    "price pricing fee",
    "salary pay wage compensation remuneration payroll",
    "refund reimburse reimbursement repay claim",
    "revenue turnover sales income",
    "overspend overrun",
    "profit margin earnings",
    "receivable debt",
    "unpaid outstanding overdue",
    "settle pay payment",
    "forecast estimate projection outlook",
    # approval and rules
    "approve approval authorise authorize authorisation authorization permission consent signoff",
    "rule policy guideline regulation",
    "limit cap maximum ceiling threshold",
    "mandatory compulsory obligatory",
    "forbidden prohibited banned",
    "permitted allowed",
    "deadline due",
    "exception exemption waiver",
    "avoid dodge bypass circumvent evade",
    "split divide break",
    "criterion criteria basis factor",
    "requirement condition prerequisite",
    "breach violation infringement",
    # people and roles
    "manager supervisor boss",
    "employee staff worker colleague personnel people",
    "customer client",
    "lead manage run head oversee responsible",
    "owner own responsible accountable",
    "hire recruit recruitment hiring",
    "newcomer joiner starter recruit hire",
    "leaver quit resign resignation departure leave",
    "team group unit",
    "contact ask reach",
    "refer referral recommend recommendation",
    "sponsor backer",
    "job role position vacancy",
    "train training course learn learning",
    "feedback opinion comment",
    "objective goal target aim",
    # work and travel
    "trip travel journey",
    "food meal lunch dinner",
    "hotel accommodation lodging",
    "holiday vacation leave",
    "remote home telework",
    "office site premises location",
    "car vehicle",
    "flight fly plane",
    "abroad overseas foreign",
    # projects and work
    "start begin commence launch kickoff",
    "finish complete completion conclude end",
    "late delay delayed behind slip overdue",
    "problem issue trouble difficulty challenge concern wrong",
    "worry concern risk fear",
    "status progress state",
    "plan schedule timeline roadmap",
    "redesign revamp overhaul rework rewrite restructure rewritten",
    "programme program scheme initiative",
    "stage phase wave step",
    "first initial earliest",
    "test trial pilot",
    "fail failure defect fault error mistake",
    "fix repair resolve solve remedy",
    "decide decision agree choose select selection chosen",
    "reject decline refuse dismiss",
    "reason cause why because",
    "result outcome finding",
    "risk danger threat exposure",
    "advice recommendation recommend suggestion tip",
    "lesson retrospective learned",
    "improve improvement better enhance",
    "tell report inform notify",
    "use adopt adoption usage",
    "exclude except",
    "list register log record",
    "keep maintain hold",
    "prepare ready",
    "review check verify audit inspect",
    "meeting session call",
    "aim goal purpose objective",
    "side parallel alongside",
    # IT and security
    "login logon signin authentication",
    "password passphrase credential",
    "laptop notebook computer",
    "phone mobile smartphone",
    "personal own private",
    "mail email",
    "monitor screen display",
    "rights permission privilege access",
    "database db",
    "outage downtime incident",
    "backup copy",
    "move migrate migration relocate transfer",
    "automatic automatically automated itself",
    "manual manually hand",
    "lost lose stolen missing",
    "lock locked",
    "disable deactivate block remove revoke",
    "data information",
    "region area zone",
    # time and quantity
    "daily day",
    "yearly annual annually year",
    "sum total",
    "share percentage proportion percent",
    "increase raise rise grow growth",
    "decrease reduce cut drop decline fall lower",
    "frequency often regularly",
    "duration long",
)

#: Expressions of several words that mean one thing; the listed words are added as variants of the expression.
_PHRASES: tuple[tuple[str, str], ...] = (
    (r"sign[ -]?offs?", "approval approve"),
    (r"two[ -]factor|2fa|mfa", "multi factor authentication"),
    (r"set aside|ear[ -]?marked", "budget allocate"),
    (r"by itself|on its own|by themselves", "automatically automatic"),
    (r"(?:work(?:ing)?|works) from home|home office", "remote"),
    (r"time off|days off", "leave vacation holiday"),
    (r"in charge", "responsible lead"),
    (r"kick(?:ed|s)?[ -]off", "kickoff start"),
    (r"go(?:es|ing)? live|went live", "live launch"),
    (r"up to date", "current"),
    (r"day to day", "daily operational"),
    (r"run(?:s|ning)? late|behind schedule", "late delay behind"),
    (r"wen[td] wrong|go(?:es|ing)? wrong", "problem issue"),
    (r"c[ao]me up", "raised discussed"),
    (r"log(?:s|ged|ging)? (?:in|on)|sign(?:s|ed|ing)? in", "login authentication"),
    (r"take[ns]? away|took away", "remove revoke"),
    (r"turn(?:ed|s)? down", "reject rejected"),
    (r"wav(?:e|ed|es) through|let through", "approved automatically"),
    (r"look(?:s|ed|ing)? after|tak(?:e|es|ing) care of", "responsible manage"),
    (r"side by side|at the same time", "parallel"),
    (r"new (?:hires?|starters?|joiners?|employees?|colleagues?)|newcomers?", "new joiner onboarding"),
    (r"find out|figure out", "learn"),
    (r"lessons? learn(?:ed|t)|post[ -]?mortem|retrospectives?", "lesson learned"),
    (r"get(?:s|ting)? rid of|phas(?:e|ed|ing) out", "decommission remove"),
    (r"in place|in force", "current valid"),
    (r"(?:with)?in (?:its |the |our |their )?budget|o(?:n|ver) budget|under budget", "budget overrun forecast exceed"),
)

_IRREGULAR: tuple[str, ...] = (
    "buy bought", "go went gone", "come came", "lead led", "pay paid", "send sent", "choose chose chosen",
    "hold held", "build built", "sell sold", "spend spent", "take took taken", "give gave given", "make made",
    "run ran", "write wrote written", "grow grew grown", "lose lost", "meet met", "keep kept", "leave left",
    "find found", "tell told", "get got", "begin began begun", "know knew known", "bring brought",
    "fall fell fallen", "rise rose risen", "draw drew drawn", "say said", "see saw seen", "do did done",
    "break broke broken", "freeze froze frozen", "speak spoke spoken", "teach taught", "think thought",
    "win won", "set set", "cut cut", "cost cost", "mean meant", "stand stood", "understand understood",
)

_SUFFIXES = ("ation", "ition", "ication", "ion", "ment", "ance", "ence", "ancy", "ency", "al", "ally", "ly", "er",
             "or", "est", "ity", "ive", "able", "ible", "ness", "ful", "ous", "ic", "ical", "ise", "ize", "ed", "ing")
_NUMBER_WORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                 "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
                 "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30,
                 "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_MULTIPLIERS = {"hundred": 100, "thousand": 1000, "million": 1_000_000, "k": 1000}
_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_YEAR = re.compile(r"(?:19|20)\d\d")


def _stems(words: str) -> frozenset[str]:
    return frozenset(light_stem(w) for w in words.split())


def _table(groups: Iterable[str]) -> dict[str, frozenset[str]]:
    table: dict[str, set[str]] = {}
    for group in groups:
        stems = _stems(group)
        for stem in stems:
            table.setdefault(stem, set()).update(stems)
    return {stem: frozenset(members) for stem, members in table.items()}


SYNONYMS: dict[str, frozenset[str]] = _table(_GROUPS)
IRREGULAR: dict[str, frozenset[str]] = _table(_IRREGULAR)
PHRASES: tuple[tuple[re.Pattern[str], frozenset[str]], ...] = tuple(
    (re.compile(rf"\b(?:{pattern})\b"), _stems(words)) for pattern, words in _PHRASES)
LIGHT_STEMS: frozenset[str] = frozenset(light_stem(w) for w in LIGHT_WORDS) | LIGHT_WORDS


#: Words of time. They place a question or a document in time without naming its subject.
TIME_WORDS: frozenset[str] = _stems(
    """next last this previous prior past coming upcoming following current recent every each first second third
    fourth year quarter month week day annual annually yearly quarterly monthly weekly daily fiscal financial
    period today tomorrow yesterday""")


#: A generic time phrase: a word that points at a period and the period ("next year", "last quarter", "this
#: month", "the first week", "per year", "year to date"). Such a phrase stands in documents on every subject.
_TIME_PHRASE = re.compile(
    r"\b(?:(?:next|last|this|previous|prior|past|coming|upcoming|following|current|first|second|third|fourth|"
    r"every|each|per)\s+(?:(?:fiscal|financial|calendar|business)\s+)?"
    r"(?:year|quarter|month|week)s?|(?:year|quarter|month|week)\s+to\s+date|"
    r"(?:annual|year|quarter|month|week)ly|today|tomorrow|yesterday|nowadays)\b")


def time_terms(question: str) -> frozenset[str]:
    """Stems of the question that belong to a generic time phrase ("next year": ``next`` and ``year``).

    They are matched and ranked like any other term, but they do not say what the question is about: a
    statement is not an answer because it shares "next year" with the question."""
    return frozenset(light_stem(word) for match in _TIME_PHRASE.finditer(fold(question))
                     for word in match.group(0).split())


def roots(stem: str) -> set[str]:
    """Candidate roots of a stem after removing one derivational suffix (``quotation`` gives ``quot``)."""
    found = {stem}
    if not stem.isalpha() or len(stem) < 5:
        return found
    for suffix in _SUFFIXES:
        if stem.endswith(suffix) and len(stem) - len(suffix) >= 4:
            root = stem[: -len(suffix)]
            found.add(root)
            found.add(light_stem(root))
            found.add(light_stem(root + "e"))
            if suffix in ("ion", "ive") and root.endswith("s"):  # expansion -> expand, decision -> decid(e)
                found.add(root[:-1] + "d")
                found.add(light_stem(root[:-1] + "de"))
            if root.endswith("i"):  # reliance -> rely, easily -> easy
                found.add(root[:-1] + "y")
            if len(root) > 4 and root[-1] == root[-2]:  # running -> run is handled by the stemmer; planner -> plan
                found.add(root[:-1])
    if len(stem) > 4 and stem[-1] == stem[-2]:  # "travell" (from travelling) -> "travel"
        found.add(stem[:-1])
    return {r for r in found if len(r) >= 4 or r == stem}


def related(a: str, b: str) -> bool:
    """Whether two stems are forms of one word: equal roots after inflection and one derivational suffix."""
    if a == b:
        return True
    if not (a.isalpha() and b.isalpha()) or a[:3] != b[:3]:
        return False
    return bool(roots(a) & roots(b))


def same_word(a: str, b: str) -> bool:
    """Whether two stems are inflections or derivations of one word (as opposed to synonyms)."""
    return related(a, b) or b in IRREGULAR.get(a, ())


def variants(stem: str, known: Callable[[str], bool]) -> frozenset[str]:
    """Stems that count as ``stem`` and that ``known`` says occur in the documents (always includes ``stem``).

    ``known`` is the vocabulary test of the caller's index; ``prefix_matches`` is not needed because candidate
    words come from the synonym table, the irregular forms and :func:`roots`."""
    out = {stem}
    for member in SYNONYMS.get(stem, frozenset()) | IRREGULAR.get(stem, frozenset()):
        if known(member):
            out.add(member)
    for member in place_variants(stem):
        if known(member):
            out.add(member)
    for root in roots(stem):
        # Another form of the same word. Its synonyms are not followed: an "auditor" is not a "review".
        if root != stem and known(root):
            out.add(root)
    return frozenset(out)


def derived_in(stem: str, vocabulary: Iterable[str]) -> frozenset[str]:
    """Vocabulary stems that are another form of ``stem`` (``expand`` finds ``expansion``). The vocabulary of one
    permission scope is a few thousand stems, so a scan restricted to the same first letters is cheap."""
    if not stem.isalpha() or len(stem) < 4:
        return frozenset()
    head = stem[:3]
    return frozenset(v for v in vocabulary if v[:3] == head and v != stem and related(stem, v))


def phrase_variants(question: str) -> list[tuple[tuple[int, int], frozenset[str]]]:
    """Multi-word expressions found in a question: ``((start, end), stems that mean the same)``."""
    folded = fold(question)
    found = []
    for pattern, stems in PHRASES:
        for match in pattern.finditer(folded):
            found.append((match.span(), stems))
    return found


def number_tokens(question: str) -> list[str]:
    """Digit tokens for the numbers of a question, written the way the tokenizer splits them in documents.

    "five thousand" and "5000" both give ``["5", "000"]`` (a document writes "5,000"); "two" gives ``["2"]``."""
    words = _WORD.findall(fold(question))
    out: list[str] = []
    i = 0
    while i < len(words):
        word = words[i]
        value: int | None = None
        if word in _NUMBER_WORDS:
            value = _NUMBER_WORDS[word]
            i += 1
            if value >= 20 and i < len(words) and words[i] in _NUMBER_WORDS and _NUMBER_WORDS[words[i]] < 10:
                value += _NUMBER_WORDS[words[i]]
                i += 1
        elif word.isdigit() and len(word) >= 4 and not _YEAR.fullmatch(word):
            value = int(word)
            i += 1
        else:
            i += 1
            continue
        while i < len(words) and words[i] in _MULTIPLIERS:
            value *= _MULTIPLIERS[words[i]]
            i += 1
        out += f"{value:,}".split(",")
    return out


#: A named country in a question stands for "another country" in a rule ("work from Spain" / "work abroad").
COUNTRIES: frozenset[str] = frozenset(
    """
    austria belgium bulgaria croatia cyprus czechia denmark estonia finland france germany greece hungary ireland
    italy latvia lithuania luxembourg malta netherlands norway poland portugal romania slovakia slovenia spain
    sweden switzerland turkey ukraine britain england scotland uk usa america canada mexico brazil argentina china
    japan india korea australia singapore thailand vietnam indonesia egypt morocco israel dubai
    """.split()
)
_ABROAD = _stems("abroad country foreign international overseas")


def place_variants(stem: str) -> frozenset[str]:
    """For a country name: the general words a rule would use instead ("abroad", "another country")."""
    return _ABROAD if stem in COUNTRIES else frozenset()


def number_words(question: str) -> list[str]:
    """The words of a question that spell a number ("five", "thousand")."""
    return [w for w in _WORD.findall(fold(question)) if w in _NUMBER_WORDS or w in _MULTIPLIERS]


def is_year(token: str) -> bool:
    return bool(_YEAR.fullmatch(token))


def is_number(token: str) -> bool:
    return token.isdigit()
