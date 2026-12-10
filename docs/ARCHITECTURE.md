# Architecture

CompanyBrain is one Python process: a FastAPI application that serves a JSON API and the built web app, with a
SQLite database and a folder of stored files. This document explains how it is put together, what is real, what is
simulated, and what a production deployment would replace.

## Layers

```
api/         thin routers: parse the request, call one service function, return its result
services/    home, search, administration, identity, companies, feeds, the external API
documents/   upload, listing, detail, access changes, reprocess, delete
knowledge/   people and expertise, projects, meetings, decisions, memory (all permission-filtered views)
answer/      question understanding -> retrieval -> composition -> citation check
retrieval/   BM25, optional dense vectors, the per-caller index, query understanding
pipeline/    the eleven processing stages, the background worker
graph/       entities and relations with evidence
insights/    detectors over the corpus and the records
connectors/  the data source hub: specifications, simulators, CSV import, REST pull
ingest/      parsers (PDF, DOCX, PPTX, XLSX, CSV, TXT/MD), cleaning, chunking
llm/         optional language-model providers over plain HTTP
seed/        the fictional demo company and the generator of its files
store/       SQLite (WAL) and the file store; no ORM
```

Rules that hold everywhere:

- Routers never touch the database and contain no business rule. Every permission check is in a service or domain
  function, so the command line, the external API and the tests go through the same checks as the web app.
- One function decides visibility: `access.can_view(principal, document, acl)`. One SQL fragment built from the
  same rules (`access.visible_clause`) is used wherever rows are selected. A test compares the two for every person
  and every document of the demo company.
- Everything derived from a document (passages, graph edges, meetings, decisions, action items, memories that cite
  it, insights that use it as evidence) inherits the document's access.

```mermaid
flowchart LR
  subgraph Sources
    U[Upload] --> P
    S[Simulated connector] --> P
    R[REST pull] --> P
    C[CSV import] --> D
  end
  P[11-stage pipeline] --> T[(Text, passages, mentions)]
  P --> G[(Graph: entities and relations with evidence)]
  P --> M[(Meetings, decisions, action items)]
  D[(Directory: people, projects, suppliers, customers)] --> G
  T --> I{{Per-caller index: only documents the caller may view}}
  Q[Question] --> QU[Understanding] --> I --> RT[Retrieval] --> CO[Composer] --> CH[Citation check] --> A[Cited answer or refusal]
  G --> RT
  M --> CO
  T --> IN[Insight detectors]
  M --> IN
```

## Access model

A document has a visibility and an access list:

| Visibility | Who may view |
|---|---|
| `company` | every employee of the company |
| `department` | members of the listed departments (the owning department when none is listed) and executives |
| `restricted` | only the listed users and roles |
| `confidential` | the head of the owning department and explicitly listed users |

The owner and the uploader of a document can always view it. Administrators can view everything; when an
administrator opens or cites a document they could not otherwise view, the read is written to the audit log as a
privileged read. A document the caller may not view answers 404, the same as a document that does not exist, and
the attempt is audited as denied.

The session cookie carries only the account id and the company id, signed with a secret that lives in the data
folder. Role, department and executive flag are read from the directory on every request, so a role change takes
effect immediately.

### Permission filtering inside retrieval

`IndexManager.scope(principal)` builds the index for a question from the documents the caller may view and from
nothing else: BM25 statistics, the passage list and (when enabled) the vector matrix. Scopes are cached by the set
of visible document ids and an index version that changes whenever documents or access change. Filtering after
ranking would leak through scores, counts and "there was a result I cannot show you"; here a restricted passage is
never scored, so nothing about it can appear in an answer, a trace, a facet or a count. With a model connected,
the prompt contains only evidence from that same index.

The same holds for the other surfaces: the graph shows a node only if its record is visible and an edge only if
both ends are; an insight is shown only if every evidence document is visible; search facets and home counters are
computed after filtering.

## The processing pipeline

Every file, whether uploaded, seeded, pulled or simulated, goes through the same eleven recorded stages. Each
stage stores its status, start time, duration, counts and a message, and a failure is kept with the failing stage.

| # | Stage | What really happens |
|---|---|---|
| 1 | Source connection | the file is received and checked (type, size, not empty) |
| 2 | Document ingestion | stored by id, SHA-256, duplicate check, version detection |
| 3 | Text extraction | PDF (pypdfium2), DOCX, PPTX, XLSX, CSV, TXT/MD; spreadsheet rows become `- column: value` lines |
| 4 | Data cleaning | repeated page headers and footers, broken lines, hyphenation, stray characters |
| 5 | Classification | document type and department from weighted keyword rules (and a structural rule for transcripts) |
| 6 | Entity extraction | gazetteer of the directory (longest match, accent-insensitive) plus dates, amounts, percentages, e-mails |
| 7 | Chunking | passages of about 165 words on section and sentence boundaries, with exact character offsets |
| 8 | Embedding generation | only with the semantic extra; otherwise recorded as "Skipped: semantic embeddings not enabled" |
| 9 | Indexing | the index version changes; scopes are rebuilt on the next question |
| 10 | Knowledge graph creation | summary, decision sentences, important dates, meeting extraction, graph edges with evidence |
| 11 | Search availability | the document becomes `ready`; a new version supersedes the previous one here |

- **Duplicates** are found by content hash, but only against documents the uploader may view (a duplicate notice
  must not reveal a restricted document). A duplicate is not indexed again.
- **Versions**: a file whose title or file name matches an existing document after removing version words
  ("v2", "final", "(1)") becomes the next version. It inherits the access of the version it replaces. Superseded
  versions stay searchable but are demoted, flagged in citations, and not quoted while the current version is
  visible to the caller.
- **Reprocess** runs again from stage 3; **re-index** from stage 7. Records that a person corrected are kept.
- **Delete** removes the file, the text, the passages, the vectors, every graph edge whose evidence is that
  document, the meeting, decisions and action items extracted from it, and its citations in memories.
- The **background worker** is one thread with a persisted queue: jobs that were queued or running when the
  process stopped are picked up at the next start. Tests and the command line run the same code inline.

## Document and meeting intelligence

Without a language model everything is rule based and labelled as such in the API (`methods` on a document,
`summary_engine`): extractive summaries (sentences chosen by position and term weight, each with its offsets),
TF-IDF keywords, decision sentences and dates found by patterns, owner lines, and for transcripts the attendee
line, speaker labels, agenda and explicit `Decision:` / `Action:` / `Risk:` / `Follow-up:` lines, with a pattern
fallback for notes that have no markers ("we agreed to ...", "X will ... by <date>"). Every extracted item keeps
the offsets of the text it came from. People can correct an extracted decision, action item or meeting; the
correction is marked `origin: "user"`, audited, and survives reprocessing.

With a model connected, the model writes the document summary and proposes decision sentences; a decision sentence
is kept only if it is a verbatim quote of the document.

## Knowledge graph

Nodes are records: employee, department, project, supplier, customer, document, meeting, contract, decision,
process. An edge is `(source, type, target)` with any number of evidence rows, each a quote with offsets in a
document. Directory facts (who works where, who leads which project) exist as base edges without evidence; when a
document states the same fact in one sentence, that sentence is attached as evidence. The demo company has 144
nodes and about 730 edge rows (about 580 distinct edges backed by a quote).

The graph is stored in two SQLite tables. That is enough for neighbourhood queries on a graph of this size, and
the API (focus node, depth, type filters) is written so that a graph database could sit behind it.

## Answering a question

1. **Understanding** (rules): question type, named entities from the directory, department, document and meeting
   types, time expressions ("last month" becomes a date range), superlatives ("our biggest customer" becomes the
   customer with the largest revenue share), labels ("Supplier A" is resolved through the alternatives of a
   recorded decision), and follow-ups that rely on the previous turn of the conversation.
2. **Question terms**: the informative terms of the question are its content words, numbers and multi-word
   expressions, without the words that only carry grammar or tone ("put", "already", "anyone"). Each term has
   variants that count as the same term in a document: inflections and derivations ("expanding" and "expansion"),
   irregular verbs, a small table of general workplace synonyms ("vendor" and "supplier"), expressions ("sign-off"
   is an approval), numbers written as words ("five thousand" and "5,000") and country names ("Spain" for
   "another country"). Variants are limited to words that occur in the caller's own index. A term weighs the
   inverse passage frequency of its most common variant, so rare, topic-carrying words count most. Terms with no
   variant in any document the caller may view are reported as unknown.
3. **Retrieval**: BM25 over title, section and passage (k1 = 1.2, b = 0.6), where another form of a word counts
   in full and a synonym for half; fused with dense similarity when embeddings are on; then metadata boosts
   (knowledge-graph link to a named entity, document type, department, date range, recency), demotion of
   superseded versions, at most two passages per document, eight passages kept.
4. **Composition**: structured handlers answer from records when the question is about a role, an expert, a
   current policy, a decision, a meeting, a history or a set of documents; otherwise sentences are selected from
   the retrieved passages. A handler does not take a question that is more specific than its template: "who
   designs the hardware for Project Alpha" is answered from the passages, not with the lead and the sponsor.
   Sentences that can hold the kind of answer asked for (a figure for "how much", a name for "who", a rule for
   "can I") are preferred, and a sentence that covers a term nothing else has covered is preferred over one more
   sentence about the same terms. Each statement is tied to the span or record it came from.
5. **The answer gate** decides between three replies, from evidence in the caller's own documents only:
   - **direct**: one statement, read with its heading and its document's title, holds at least 65% of the
     question's term weight, or at least 50% when two neighbouring words of the question also stand together
     in a passage;
   - **closest passages**: no statement does, but the terms stand together in one place: the best passage and a
     run of three sentences in it both hold at least 60% of the term weight; or three or more terms that
     together weigh at least 1.25 times a word no document contains stand in one such run; or half of the term
     weight is in a passage's title or heading and again in its text. The reply quotes up to three sentences
     of that one document under a sentence that says they are the closest passages, with confidence 0.3;
   - **refusal**: otherwise, the fixed sentence "I couldn't find this in the company knowledge you have access
     to."
   Three limits keep scattered mentions from passing as an answer. Words of a generic time phrase ("next year",
   "this quarter") are ranked like any other word but do not count towards covering the question. A question that
   names a document ("the payroll summary", "the Helvetia agreement") is answered directly only from documents
   in the caller's own index whose title or heading carries that name; hidden documents are never consulted, so
   the reply is the same whether or not one exists. And when one informative term is all that is left of a
   question, it is answered only if some passage has that term as its subject; mentions in one or two documents
   are offered as closest passages, mentions scattered over more are refused. A direct answer whose best sentence
   shares a single term with the question is capped below "high" confidence.
   With embeddings on, the 60% becomes 50% when the passage that shares the question's words is also the nearest
   one in meaning (cosine similarity of 0.7 or more). Dense similarity is never a reason to refuse.
6. **Citation check**: every sentence must end with a marker that points at an existing citation; sentences
   without one are dropped, and an answer with none left becomes a refusal. The same check is applied to a
   model's answer, and a model answer that fails it is replaced by the extractive one.

The thresholds are constants in `answer/compose.py` and `retrieval/retrieve.py`. They were tuned on the
development question set and then adjusted against the first independent set (`evals/questions_heldout1.jsonl`),
which showed that the earlier gate, built on exact word overlap, refused 20 of 43 documented facts asked in other
words. Both sets have therefore been seen; the README reports them as such. Several margins are thin: a
development question that must be refused reaches 58% passage coverage against the 60% bar.

## Insights

Seven detectors run after every change to the corpus: conflicting terms between documents about the same
supplier, a project in progress with no update for 30 days, a current document or memory that cites a superseded
version, the same issue raised in meetings of three or more departments within 60 days, a decision without an
owner, a contract that expires within 60 days, and overdue action items. Each insight lists its evidence with
offsets. An insight has a fingerprint of its evidence: a dismissed insight stays dismissed until the evidence
changes.

## Data sources

Eighteen connectors are listed. Their state is reported honestly:

| Kind | Connectors | Behaviour |
|---|---|---|
| Built in | CSV | real: upload, column mapping, import of suppliers, customers, projects or people |
| Real | REST APIs | real HTTP GET of a JSON endpoint (http and https only, timeout, size cap, redirects not followed, every request audited); `connected` only after a request returned JSON |
| Stub with simulator | the other sixteen | `connect` reports what a live connection needs and never changes the status; the simulator ingests bundled sample items through the real pipeline, marked as simulated, removable in one call |

Sync runs on demand. A sync frequency can be stored, and the API says that it is not a running schedule.

## Implemented now and the production path

| Concern | Implemented in this repository | Production path |
|---|---|---|
| Database | SQLite in WAL mode, standard library driver, one file | PostgreSQL with row-level security per company |
| Keyword retrieval | BM25 built in memory per permission scope | PostgreSQL full-text search or OpenSearch with a per-document access filter |
| Semantic retrieval | optional local embeddings (`BAAI/bge-small-en-v1.5`, CPU), vectors in SQLite, exact search | pgvector (or a vector service) with the access filter inside the query; a hosted embedding model |
| Knowledge graph | two tables (`entities`, `relations`) with evidence rows | Neo4j or another graph database, fed by the same extraction |
| Extraction | rules, gazetteer and patterns; a model only for summaries and decision sentences | model-assisted extraction with human review queues; rules kept as a baseline |
| Answer composition | extractive and structured, or a connected model checked sentence by sentence | the same check, with a stronger model and a held-out evaluation set |
| Identity | demo sign-in without passwords, signed session cookie | single sign-on (OIDC or SAML), groups mapped to departments and roles |
| Connectors | CSV and REST real; sixteen simulated | OAuth applications and change feeds per system, source permissions mapped to document access |
| Background work | one worker thread, persisted queue | a job queue with several workers and retries |
| Files | a folder on disk | object storage with encryption at rest |
| Audit log | append-only table (database triggers refuse UPDATE and DELETE) | write-once storage, exported to the security monitoring system |
| Deployment | one process bound to 127.0.0.1 | containers behind a reverse proxy with TLS |

## Security notes

- The server binds to 127.0.0.1 and refuses requests whose `Host` header is not a loopback name (protection
  against DNS rebinding). There are no CORS headers. Demo sign-in has no passwords: do not expose the port.
- No key is stored in the repository or returned by the API. Model keys live in `credentials.json` in the data
  folder; the API returns only whether a key is set and a masked tail.
- API tokens for `/api/v1` are shown once and stored as SHA-256 hashes.
- Uploads: allowed extensions only, a size cap, the base name of the file only, files stored by document id.
- The REST connector does not block private or loopback addresses, because pulling from an internal system is
  its purpose. Only administrators and department heads can use it, and every request is audited.

## Known limits

- Extractive answers quote the sentences that match the question best. For a question whose answer is not stated
  in one place, the quoted sentences can be related without answering it.
- The decision to answer is lexical. Word forms, the synonym table and number spellings cover common rewordings;
  a question that shares no informative word with its source is refused, and the synonym table is general
  English, so the vocabulary of a particular trade is not in it.
- The same matching can go wrong in the other direction: a question about something the documents do not cover,
  asked in words they use for something else, can get quoted sentences that are related and do not answer it.
  Suffix stripping has false friends ("station" and "state").
- With local embeddings on, the ranking uses meaning as well as words. Dense similarity did not separate
  answerable from unanswerable questions well enough to decide on its own, so it only lowers the bar for the
  closest-passages tier when it agrees with the words.
- Entity linking covers the directory. A person or organisation that is not in the directory is listed as an
  unlinked mention and does not become a graph node.
- Conversations store the answers as given. If someone later loses access to a document, earlier answers in
  their own history are not rewritten.
- Classification, extraction and the question rules are written for English business documents.
