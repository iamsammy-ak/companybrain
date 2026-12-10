<p align="center"><img src="assets/banner.svg" alt="CompanyBrain" width="100%"></p>

[![CI](https://github.com/iamsammy-ak/companybrain/actions/workflows/ci.yml/badge.svg)](https://github.com/iamsammy-ak/companybrain/actions/workflows/ci.yml)

# CompanyBrain

CompanyBrain is an enterprise knowledge and intelligence platform. It reads a company's documents and meeting
notes, works out what they are, who and what they mention and what was decided, links everything in a knowledge
graph, and answers questions with citations to the exact sentence in the source. Every answer, search result,
graph node and insight is limited to what the person asking is allowed to see.

I built it to show how such a system is put together end to end: an ingestion pipeline whose eleven stages are
recorded and visible, an access model that is enforced inside retrieval instead of after it, answers that are
checked sentence by sentence for a citation, and an interface that says plainly which parts are real, which are
simulated, and which engine produced a result.

It runs on a laptop with no API key. Without a language model, answers are extractive: they quote the source and
say so. A model can be connected later; its answers go through the same citation check.

The demo company, **NovaTech Solutions**, and everything in it (30 people, 40 documents, 10 meetings) is
fictional.

## Screenshots

All screenshots are from the bundled demo company with no language model connected.

| Ask, with every sentence cited | A citation opens the document at the cited passage |
|---|---|
| ![Ask CompanyBrain](assets/screenshots/ask.png) | ![Cited passage highlighted in the document](assets/screenshots/citation.png) |

| Intelligence Home, as an Employee sees it | Knowledge graph |
|---|---|
| ![Intelligence Home](assets/screenshots/home.png) | ![Knowledge graph](assets/screenshots/graph.png) |

| Meetings turned into reports | Insights |
|---|---|
| ![Decisions and meetings](assets/screenshots/meetings.png) | ![Insights](assets/screenshots/insights.png) |

Data sources state plainly what is connected, simulated or not connected:

![Data sources](assets/screenshots/sources.png)

## What is real and what is simulated

| Area | State |
|---|---|
| Document pipeline (PDF, DOCX, XLSX, CSV, TXT, MD, PPTX) | Real. Eleven stages, each recorded with status, duration and counts. The demo files are generated at first start and go through the same pipeline as uploads. |
| Duplicates, versions, reprocess, delete | Real. A new version supersedes the old one; deleting a document removes everything derived from it. |
| Permissions | Real. One rule decides who may view a document; passages, graph edges, meetings, decisions, memories and insights inherit it. Retrieval searches only what the caller may view. |
| Question answering | Real. Rule-based question understanding, BM25 retrieval with metadata and graph expansion, extractive and structured answers, citation check, abstention. |
| Semantic retrieval | Optional. Off by default; `pip install "companybrain[semantic]"` adds local embeddings and hybrid ranking. The interface shows which engine is active. |
| Language model | Optional. None is connected by default and none is needed. Supported over plain HTTP: OpenAI, Anthropic, Google Gemini, OpenRouter, Ollama. |
| Classification, entities, summaries, meeting extraction | Real, rule based (keyword rules, a gazetteer of the directory, patterns). Labelled as rules in the API. |
| Knowledge graph | Real. Every node is a record and every extracted edge carries the quote it came from. |
| Insights | Real. Seven detectors over the documents and records, each with evidence. |
| CSV import, REST pull | Real. |
| The other sixteen connectors (SharePoint, Google Drive, Slack, SAP, Salesforce and so on) | **Simulated.** No live connection exists. A simulator ingests bundled sample items through the real pipeline, marked as simulated; "connect" reports what a live connection would need. |
| Scheduled sync | Not implemented. Sync runs on demand; a stored frequency is shown as a setting, not as a running schedule. |
| Sign-in | Demo sign-in **without passwords**: pick a user. Single sign-on (OIDC or SAML) is the production path. |
| External API | Real. `/api/v1/ask` with a bearer token, answering with the permissions of the user it is asked on behalf of. |

## Quick start

Python 3.10 or newer.

```bash
git clone https://github.com/iamsammy-ak/companybrain.git
cd companybrain
pip install -e .
companybrain serve
```

Open http://127.0.0.1:8810. The first start builds the demo company (a few seconds). Data lives in
`~/.companybrain`, or in the folder named by `COMPANYBRAIN_HOME`.

The web app (React, TypeScript, Vite, Tailwind) lives in `frontend/`. Its production build is committed in
`src/companybrain/web`, so `companybrain serve` needs no Node.js. To work on it:

```bash
cd frontend
npm ci
npm run dev          # development server on http://127.0.0.1:5184, proxying /api to 8810
npm run typecheck
npm test             # Vitest and Testing Library, with the API stubbed
npm run build        # type-checks, then writes to src/companybrain/web
npm run gen:api      # regenerates the API types from frontend/openapi.json
```

Other commands:

```bash
companybrain demo                                   # a walk-through in the terminal, no browser
companybrain ask "What is our current remote working policy?" --as emp_tom_becker
companybrain eval retrieval                         # the development question set
companybrain eval retrieval --file evals/questions_heldout1.jsonl   # an independent set, labelled as such
companybrain reset-demo                             # rebuild the demo company as of today
```

<p align="center"><img src="assets/demo.svg" alt="companybrain demo in a terminal" width="90%"></p>

Optional semantic retrieval:

```bash
pip install -e ".[semantic]"
COMPANYBRAIN_RETRIEVAL=hybrid companybrain serve    # allows the one-time download of the embedding model
```

Tests and lint:

```bash
pip install -e ".[dev]"
ruff check .
pytest -q
```

## Demo users

Sign-in has no passwords: choose a user on the sign-in page, and switch at any time to see the same screen with
another person's permissions.

| User | Role | Department | Good for showing |
|---|---|---|---|
| Marco Bellini | Administrator | Operations | administration, audit log, data sources; sees everything, and reads of restricted documents are audited |
| Elena Marchetti | Department head, executive | Operations (CEO) | every department-level document |
| Sofia Ricci | Department head, executive | Finance (CFO) | the confidential finance memo and the finance meeting |
| Hannah Vogel | Department head | HR | the confidential HR document |
| Luca Ferraro | Department head | Procurement | contracts and supplier files |
| Javier Morales | Department head | Sales | account plans and the European Expansion |
| Alessandro Russo | Manager | Engineering | managing the department's documents |
| Stefan Novak | Employee | Procurement | supplier files without any management rights |
| Tom Becker | Employee | Engineering | company-wide documents only: 31 of the 40 |

Ask "What were the main issues discussed in last month's finance meeting?" as Sofia Ricci and then as Tom Becker.
The first gets a cited report; the second gets "I couldn't find this in the company knowledge you have access to."
The wording does not reveal whether the meeting exists.

## Feature tour

The web app has twelve destinations in the sidebar, a company selector, a global search (Ctrl K), notifications
and an account menu for switching between the demo users. It works from a 1440 pixel desktop down to a phone,
where the sidebar becomes a drawer. Every number, label and answer on screen comes from the API; the engine and
retrieval labels are the ones the backend reports.

- **Intelligence Home.** Counters computed from records the viewer may see, recent decisions, what changed in the
  last week and month, open insights, activity. Simulated sources are counted separately from connected ones.
- **Ask CompanyBrain.** Cited answers with a confidence statement, related people, projects and decisions, and a
  trace that shows how the question was understood, how many documents were searched for this user, which
  passages were kept and why. Each citation is a numbered chip: pointing at it highlights its source, clicking it
  opens the document at the highlighted passage. A reply that only quotes the closest passages is shown under
  that name as related reading, not as the answer. Follow-up questions use the conversation.
- **Knowledge Explorer.** One search over documents, people, projects, suppliers, customers, decisions, meetings
  and memories, grouped by kind, with filters for project, person and date.
- **Documents.** Upload several files at once and watch each of them move through the eleven stages. Document
  page with summary, key facts, linked entities, versions, access, the processing log, and the text with any
  citation highlighted and a search inside the document.
- **Decisions & Meetings.** Upload or paste a transcript; get participants, topics, decisions, action items with
  owners and deadlines, risks and follow-ups, each linked to the lines it came from. Extracted items can be
  corrected. A decision timeline and a list of action items sit beside the meeting reports.
- **Knowledge graph.** People, departments, projects, suppliers, customers, documents, meetings, contracts,
  decisions and processes, with the sentence behind every extracted relationship. Filter by entity type, search
  for a record, select it to read its relationships and their excerpts, or focus on its neighbourhood up to three
  steps out. Each type has its own colour and its own shape.
- **Company Memory.** Decisions, lessons learned and history as records with sources and an edit history.
- **People & Teams.** Who has worked on what, from documented evidence only: project roles, authorship,
  meetings attended. No personal characteristics are inferred.
- **Projects.** Status, health, team, linked documents, meetings and decisions of each project.
- **Insights.** Conflicting terms between documents, stale projects, documents that cite a superseded version, the
  same issue raised separately by several departments, decisions without an owner, contracts about to expire,
  overdue action items.
- **Data sources.** Eighteen connector cards with honest status, simulators, CSV import with column mapping, REST
  pull.
- **Administration.** Users and roles, default access per document type, API tokens, the audit log with export,
  model settings, re-index, demo reset.

Some questions the demo company answers precisely:

- Find our latest supplier agreement.
- What did management decide about the cloud migration?
- Who is responsible for the European expansion project?
- What is our current remote working policy?
- Why did we choose Supplier A instead of Supplier B?
- What was decided during the previous project review?
- Who has experience with SAP procurement implementation?

The folder `examples/` has six files that are not part of the demo company, for trying the pipeline by hand: a
supplier contract (PDF), meeting notes without explicit markers (TXT), a new version of the expense policy (DOCX),
a deck (PPTX), a budget sheet (XLSX) and a supplier list for the CSV import. `python scripts/build_examples.py`
regenerates them with dates relative to today.

## Architecture

```mermaid
flowchart LR
  subgraph Sources
    U[Upload] --> P
    S[Simulated connector] --> P
    R[REST pull] --> P
    C[CSV import] --> D
  end
  P[11-stage pipeline] --> T[(Text, passages, mentions)]
  P --> G[(Knowledge graph with evidence)]
  P --> M[(Meetings, decisions, action items)]
  D[(Directory)] --> G
  T --> I{{Index built only from documents the caller may view}}
  Q[Question] --> QU[Understanding] --> I --> RT[Retrieval] --> CO[Composer] --> CH[Citation check] --> A[Cited answer or refusal]
  G --> RT
  M --> CO
  T --> IN[Insight detectors]
  M --> IN
```

One FastAPI process serves the API and the built web app. Data is in SQLite (WAL) and a folder of files. The code
is layered as store, domain services and thin API routers; routers contain no business rule and no permission
check, so the web app, the command line and the external API all pass through the same checks.

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) describes each part and has a table of what is implemented now
against what a production deployment would use (PostgreSQL with pgvector, a graph database, hosted embeddings,
single sign-on). [docs/API.md](docs/API.md) lists every endpoint with its request, response and access rule.

### Measured accuracy

`companybrain eval retrieval` asks a question set as different users over a freshly built demo company and checks
the retrieved documents, the facts in the answer, the citations and the refusals. Every result states whether its
set is a development set or an independent one, and counts separately: direct answers with the expected fact,
answers in the "closest passages" tier, answers without the expected fact, and wrong refusals.

An answer is one of three things. A **direct answer** quotes statements that cover the question. When no statement
does but a passage the person may open is about the subject, the reply is the **closest passages**: up to three
quoted sentences under the line "I couldn't find a direct statement of this; these are the closest passages you
have access to", with low confidence. When the informative words of the question occur in nothing the person may
open, the reply is the fixed **refusal**. Scattered mentions are not an answer: words of time ("next year") do
not count towards covering a question, a question that names a document ("the payroll summary") is answered
directly only from a document the person may open that carries that name, and a single shared common word never
gives a direct or high-confidence answer.

**Development set** (`evals/questions_dev.jsonl`, 87 questions: 70 answerable, 14 that must be refused, 3
permission probes). These are development-set figures: the rules and thresholds were tuned on these questions,
which I wrote for this demo company, so they show that the system does what it was built to do on this data and
are not a measurement of how it does on questions it has not seen.

| Engine | Gold document in top 1 / 3 / 5 | Answer has every expected fact | Wrongly refused | Must-refuse questions refused | Restricted facts leaked |
|---|---|---|---|---|---|
| Keyword (default) | 94.3% / 98.6% / 100% | 100% (70 direct, 0 closest passages) | 0 | 14 of 14 | 0 |
| Hybrid (semantic extra) | 92.9% / 98.6% / 100% | 100% (70 direct, 0 closest passages) | 0 | 14 of 14 | 0 |

**First independent set** (`evals/questions_heldout1.jsonl`, 52 questions written without sight of the rules: 43
answerable, 5 that must be refused, 4 permission probes; keyword engine).

| | Before the fixes | After the fixes |
|---|---|---|
| Gold document in top 1 / 3 / 5 | 79.1% / 95.3% / 95.3% | 86.0% / 95.3% / 100% |
| Answer has every expected fact | 41.9% (18 of 43) | 97.7% (42 of 43: 38 direct, 4 closest passages) |
| Answered without the expected fact | 5 | 1 |
| Wrongly refused | 20 | 0 |
| Must-refuse questions refused | 5 of 5 | 5 of 5 |
| Restricted facts leaked | 0 | 0 |

The first run on this set scored 41.9% fact match: the answer gate had been fitted to the wording of the
development questions and refused 20 documented facts that were asked in other words. The gate was rebuilt (word
forms, general synonyms, numbers as words, a middle tier) and the same set now scores 97.7%. This set has now been
seen: its results were used to change the system, so the 97.7% is no longer an independent measurement and a fresh
set should be expected to score lower.

Second independent set (`evals/questions_heldout2.jsonl`, 51 questions, written before the fixes were finished
and kept out of the repository until they were), keyword engine:
the gold document is in the top 3 for 95.2% of the 42 answerable questions, and the answer contains the expected
fact for 32 of 42 (76.2%: 27 direct answers and 5 in the closest-passages tier). Six answers quoted related
passages without the fact and 4 documented facts were wrongly refused. All 5 unanswerable questions were refused
and the 4 permission probes leaked nothing. The set was scored once; the scattered-mentions rule above was then
added because of a different question found while testing the app in a browser, not because of this set's
results, and a second run gave the same figures. This is the figure to quote for wording the rules have never
seen; results are in `evals/results/questions_heldout2_keyword.md`.

Results are in `evals/results/` (`questions_heldout1_keyword_initial` is the run before the fixes,
`questions_heldout1_keyword_after` the run after them).

## Connecting a model

No model is needed. To connect one, sign in as the administrator and open Administration, AI model: choose a
provider, enter a model id and a key (Ollama needs only its address). Keys are stored in `credentials.json` in the
data folder, never in the repository, and the API never returns them. The environment works too:

```bash
COMPANYBRAIN_MODEL=openai:<model id> OPENAI_API_KEY=... companybrain serve
```

With a model connected, the model writes the answer from the passages retrieved for the person asking, and the
answer is used only if every sentence cites one of those passages. Otherwise the extractive answer is shown, with
a note saying why. Document summaries are written by the model; decision sentences it proposes are kept only if
they are verbatim quotes.

## Security model

- The server listens on 127.0.0.1 and rejects requests whose `Host` header is not a loopback name. There are no
  CORS headers. Because sign-in has no passwords, the port must not be exposed.
- The session cookie is HttpOnly and signed with a secret created in the data folder. It carries an account id and
  a company id; the role and department are read from the database on every request.
- A document the caller may not view answers 404, as if it did not exist, and the attempt is written to the audit
  log. Refusals to answer use one fixed sentence.
- The audit log is append-only (database triggers refuse changes) and records sign-ins, questions, document
  views and downloads, uploads, access changes, denied requests, administrator reads of restricted documents,
  token use and every outbound connector request.
- API tokens are shown once and stored as hashes. Model keys stay in the data folder.
- Uploads are limited by type and size and are stored under generated ids.

## Limitations

- Extraction is rule based and written for English business documents. It works well on the demo corpus because
  the rules were developed against it; unfamiliar layouts will be classified and summarised less well.
- Extractive answers quote the best-matching sentences. When no single passage states the answer, the quotes can
  be related to the question without answering it.
- The decision whether to answer rests on the informative words of the question, matched through word forms, a
  small table of general synonyms and numbers written as words. A question that shares no informative word with
  its source ("where can cyclists leave their bikes" against a section on bicycle storage) is still refused.
- The gate also errs the other way. A question about something the documents do not cover, asked in words they
  use for something else ("who is our auditor" against "the annual site audit"), can get quoted sentences that
  are related and do not answer it. Each of them is a cited quote from a document the person may open; nothing
  is written freely.
- With the semantic extra, ranking uses meaning as well as words. For the decision to answer, similarity in
  meaning only lowers the bar for the closest-passages tier when it agrees with the words; it never produces an
  answer on its own and is never a reason to refuse.
- People and organisations that are not in the directory are listed as unlinked mentions and do not become graph
  nodes.
- Sixteen of the eighteen connectors are simulators. Sync is on demand only.
- In the web app, the graph is drawn on a canvas: it can be searched, filtered and read through the detail panel
  with a keyboard, but individual nodes cannot be stepped through with the arrow keys. Ten entity types are more
  than a colour palette can keep apart for every form of colour blindness, which is why each type also has its
  own shape and the larger nodes carry their names. The document viewer shows the extracted text; a PDF original
  can also be opened in the page, other formats are offered as a download.
- One process, one worker thread, SQLite: this is a single-machine design. The production path is in the
  architecture document.
- Answers kept in a person's conversation history are not rewritten if that person later loses access to a
  document.

## Roadmap

- PostgreSQL with pgvector, with the access filter inside the vector query.
- Single sign-on and group mapping.
- A first live connector (SharePoint or Google Drive) that maps source permissions to document access.
- A larger independent evaluation set, replaced by a fresh one after every change to the answer rules.
- Model-assisted extraction with a review queue.

## Notes

Product names such as SharePoint, Google Drive, Slack, SAP and Salesforce are trademarks of their owners. They are
used here only to say which system a connector is meant for. This project is not affiliated with or endorsed by
any of them, and it uses no logos: connector cards show lettermark tiles.

NovaTech Solutions, its people, suppliers and customers are fictional.

MIT © 2026 Abhishek Kumar
