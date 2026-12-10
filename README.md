<p align="center"><img src="assets/banner.svg" alt="CompanyBrain" width="100%"></p>

<h1 align="center">CompanyBrain</h1>

<p align="center">
  <b>Your organisation's knowledge, connected and cited.</b><br>
  Ask a question about your company and get an answer where every sentence points to its source,<br>
  limited to what the person asking is allowed to see.
</p>

<p align="center">
  <a href="https://github.com/iamsammy-ak/companybrain/actions/workflows/ci.yml"><img src="https://github.com/iamsammy-ak/companybrain/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/React_18-20232A?logo=react&logoColor=61DAFB" alt="React 18">
  <img src="https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white" alt="TypeScript">
  <img src="https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white" alt="SQLite">
  <img src="https://img.shields.io/badge/API_key-not_needed-6366F1" alt="No API key needed">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT license">
</p>

<p align="center">
  <a href="#what-it-does">What it does</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#a-tour-in-pictures">Tour</a> ·
  <a href="#how-an-answer-is-made">How an answer is made</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#measured-not-claimed">Measurements</a> ·
  <a href="#honest-status">Honest status</a>
</p>

<p align="center"><img src="assets/screenshots/ask.png" alt="A cited answer in Ask CompanyBrain" width="92%"></p>

## What it does

CompanyBrain reads a company's documents and meeting notes, works out what they are, who and what they mention and
what was decided, links everything in a knowledge graph, and answers questions with citations to the exact
sentence in the source.

Ask **"What is our current remote working policy?"** and you get the rules of version 2, each sentence with a
numbered citation, and a note that version 1 is superseded. Click a citation and the document opens with that
sentence highlighted.

Ask **"What were the main issues in last month's finance meeting?"** as the CFO and you get a cited report. Ask the
same thing as an engineer and you get "I couldn't find this in the company knowledge you have access to." The
wording does not reveal whether the meeting exists.

| What sets it apart | How |
|---|---|
| **It runs on a laptop with no API key** | Without a language model, answers are extractive: they quote the source and say so. A model can be connected later; its answers go through the same citation check. |
| **Permissions are applied before the search, not after it** | The index a question runs against is built only from documents the caller may view, so a hidden document cannot influence an answer, a count, the graph or an insight. |
| **It says what is real** | The interface names the engine that produced each result and labels every connector as connected, simulated or not connected. |

### At a glance

| 11-stage pipeline | 7 file formats | 144 graph records | 7 insight detectors | 100 API operations | 443 + 115 tests |
|:---:|:---:|:---:|:---:|:---:|:---:|
| every stage recorded and visible | PDF, DOCX, XLSX, CSV, TXT, MD, PPTX | 595 relationships, each with its evidence | conflicts, stale projects, expiring contracts | documented in [`docs/API.md`](docs/API.md) | backend + web app, run in CI |

The demo company, **NovaTech Solutions**, and everything in it (30 people, 40 documents, 10 meetings) is
fictional.

## Quick start

Python 3.10 or newer.

```bash
git clone https://github.com/iamsammy-ak/companybrain.git
cd companybrain
pip install -e .
companybrain serve                                  # http://127.0.0.1:8810
```

The first start builds the demo company (a few seconds). The web app is already built into the package, so Node.js
is not needed. Data lives in `~/.companybrain`, or in the folder named by `COMPANYBRAIN_HOME`.

```bash
companybrain demo                                   # a walk-through in the terminal, no browser
companybrain ask "What is our current remote working policy?" --as emp_tom_becker
companybrain eval retrieval                         # the development question set
companybrain reset-demo                             # rebuild the demo company as of today
```

<p align="center"><img src="assets/demo.svg" alt="companybrain demo in a terminal" width="90%"></p>

### Things to try

| Sign in as | Ask | What happens |
|---|---|---|
| Tom Becker, Employee | "What is our current remote working policy?" | Version 2 of the policy, every sentence cited. |
| Luca Ferraro, Procurement | "Why did we choose Supplier A instead of Supplier B?" | The defect-rate and lead-time reasons, cited to the evaluation report. |
| Luca Ferraro | "What payment terms did we agree with Helvetia Components?" | Both sources are quoted side by side: Net 45 in the agreement, Net 30 in the onboarding sheet. The conflict is also raised as an insight. |
| Sofia Ricci, CFO | "What were the main issues discussed in last month's finance meeting?" | A cited report: overdue receivables, recruitment costs over budget, the month-end close. |
| Tom Becker | the same finance-meeting question | "I couldn't find this in the company knowledge you have access to." |
| Anyone | "Who has experience with SAP procurement implementation?" | People ranked by documented evidence: project roles and authored documents. |

More questions the demo company answers precisely: "Find our latest supplier agreement." · "What did management
decide about the cloud migration?" · "Who is responsible for the European expansion project?" · "What was decided
during the previous project review?"

<details>
<summary><b>All nine demo users and what each is good for showing</b></summary>

<br>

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

</details>

<details>
<summary><b>Try the pipeline with your own files</b></summary>

<br>

The folder `examples/` has six files that are not part of the demo company: a supplier contract (PDF), meeting
notes without explicit markers (TXT), a new version of the expense policy (DOCX), a deck (PPTX), a budget sheet
(XLSX) and a supplier list for the CSV import. Drop them on the Documents page and watch each one move through the
eleven stages. `python scripts/build_examples.py` regenerates them with dates relative to today.

Optional semantic retrieval:

```bash
pip install -e ".[semantic]"
COMPANYBRAIN_RETRIEVAL=hybrid companybrain serve    # allows the one-time download of the embedding model
```

</details>

## A tour in pictures

All screenshots are from the bundled demo company with no language model connected.

<table>
  <tr>
    <td width="50%"><img src="assets/screenshots/citation.png" alt="Cited passage highlighted in the document"><br><sub><b>A citation opens the source.</b> The document viewer scrolls to the cited sentence and highlights it.</sub></td>
    <td width="50%"><img src="assets/screenshots/graph.png" alt="Knowledge graph"><br><sub><b>Knowledge graph.</b> People, projects, suppliers, documents, meetings and decisions, with the sentence behind every relationship.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/screenshots/home.png" alt="Intelligence Home"><br><sub><b>Intelligence Home, as an Employee sees it.</b> Counts, changes and insights cover only records that role may open.</sub></td>
    <td width="50%"><img src="assets/screenshots/meetings.png" alt="Decisions and meetings"><br><sub><b>Meetings become reports.</b> Participants, decisions and action items with owners, each linked to the lines it came from.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/screenshots/insights.png" alt="Insights"><br><sub><b>Insights.</b> Conflicting terms, stale projects, decisions without an owner, contracts about to expire.</sub></td>
    <td width="50%"><img src="assets/screenshots/sources.png" alt="Data sources"><br><sub><b>Data sources.</b> Each connector states plainly whether it is connected, simulated or not connected.</sub></td>
  </tr>
</table>

### The twelve destinations

| Destination | What is in it |
|---|---|
| **Intelligence Home** | Counters computed from records the viewer may see, recent decisions, what changed in the last week and month, open insights. Simulated sources are counted separately from connected ones. |
| **Ask CompanyBrain** | Cited answers with a confidence statement, related people, projects and decisions, and a trace of how the question was understood, how many documents were searched for this user, and which passages were kept and why. Follow-up questions use the conversation. |
| **Knowledge Explorer** | One search over documents, people, projects, suppliers, customers, decisions, meetings and memories, grouped by kind, with filters. |
| **Knowledge Graph** | Filter by entity type, search for a record, read its relationships and their excerpts, or focus on its neighbourhood up to three steps out. Each type has its own colour and shape. |
| **Documents** | Upload several files at once and watch each move through the eleven stages. Summary, key facts, linked entities, versions, access, the processing log, and the text with any citation highlighted. |
| **Company Memory** | Decisions, lessons learned and history as records with sources and an edit history. |
| **People & Teams** | Who has worked on what, from documented evidence only: project roles, authorship, meetings attended. No personal characteristics are inferred. |
| **Projects** | Status, health, team, linked documents, meetings and decisions of each project. |
| **Decisions & Meetings** | Upload or paste a transcript; get participants, topics, decisions, action items with owners and deadlines, risks and follow-ups. Extracted items can be corrected. |
| **Insights** | Seven detectors: conflicting terms between documents, stale projects, documents that cite a superseded version, the same issue raised separately by several departments, decisions without an owner, contracts about to expire, overdue action items. |
| **Data Sources** | Eighteen connector cards with honest status, simulators, CSV import with column mapping, REST pull. |
| **Administration** | Users and roles, default access per document type, API tokens, the audit log with export, model settings, re-index, demo reset. |

A company selector, a global search (Ctrl K), notifications and an account menu for switching demo users sit above
every page. The app works from a 1440 pixel desktop down to a phone, where the sidebar becomes a drawer.

## How an answer is made

```mermaid
flowchart LR
    Q[Question] --> F[Keep only documents<br/>this person may open]
    F --> R[Rank passages<br/>BM25, metadata, graph]
    R --> C[Compose from<br/>quoted sentences]
    C --> K{Enough evidence?<br/>Every sentence cited?}
    K -->|yes| A[Direct answer<br/>with citations]
    K -->|partly| P[Closest passages<br/>low confidence]
    K -->|no| X[Fixed refusal]
```

An answer is one of three things:

| Reply | When | What you see |
|---|---|---|
| **Direct answer** | Statements in documents you may open cover the question. | Quoted sentences, each with a citation, and a confidence statement. |
| **Closest passages** | No statement covers it, but a passage you may open is about the subject. | Up to three quoted sentences under "I couldn't find a direct statement of this; these are the closest passages you have access to", with low confidence. |
| **Refusal** | The informative words of the question occur in nothing you may open. | "I couldn't find this in the company knowledge you have access to." |

Scattered mentions are not an answer: words of time ("next year") do not count towards covering a question, a
question that names a document ("the payroll summary") is answered directly only from a document the person may
open that carries that name, and a single shared common word never gives a direct or high-confidence answer.

Before any of that, every file goes through the same eleven recorded stages:

`source connection → ingestion → text extraction → cleaning → classification → entity extraction → chunking →
embedding (optional) → indexing → knowledge graph → search availability`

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

One FastAPI process serves the API and the built web app. The code is layered as store, domain services and thin
API routers; routers contain no business rule and no permission check, so the web app, the command line and the
external API all pass through the same checks.

| Layer | Built with |
|---|---|
| Backend | Python, FastAPI, SQLite (WAL) and a folder of files, BM25 retrieval, optional local embeddings |
| Web app | React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, a force-directed graph on a canvas |
| Docs | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) describes each part and what a production deployment would use instead (PostgreSQL with pgvector, a graph database, hosted embeddings, single sign-on). [docs/API.md](docs/API.md) lists every endpoint with its request, response and access rule. |

### Connecting a model (optional)

Sign in as the administrator and open **Administration, AI model**: choose a provider (OpenAI, Anthropic, Google
Gemini, OpenRouter or Ollama), enter a model id and a key. Keys are stored in `credentials.json` in the data
folder, never in the repository, and the API never returns them. The environment works too:

```bash
COMPANYBRAIN_MODEL=openai:<model id> OPENAI_API_KEY=... companybrain serve
```

With a model connected, the model writes the answer from the passages retrieved for the person asking, and the
answer is used only if every sentence cites one of those passages. Otherwise the extractive answer is shown, with
a note saying why.

> [!NOTE]
> The model path is tested with scripted stand-in providers only. It has not been evaluated against a live model in
> this repository.

### The execution layer

CompanyBrain knows how the company works. Its sister project,
[EnterpriseOS](https://github.com/iamsammy-ak/enterpriseos), knows how to execute company operations: an ERP with
an agent bound by permissions and approvals. EnterpriseOS can ask CompanyBrain through the external API
(`POST /api/v1/ask` with a bearer token), and the answer is filtered by the permissions of the person it is asked
on behalf of.

## Measured, not claimed

`companybrain eval retrieval` asks a question set as different users over a freshly built demo company and checks
the retrieved documents, the facts in the answer, the citations and the refusals.

| Question set (keyword engine) | Answer has the expected fact | Wrongly refused | Unanswerable questions refused | Restricted facts leaked |
|---|---|---|---|---|
| Development set, 87 questions | 100% (70 of 70) | 0 | 14 of 14 | 0 |
| First independent set, 52 questions written without sight of the rules, **first run** | 41.9% (18 of 43) | 20 | 5 of 5 | 0 |
| The same set after the answer gate was rebuilt (now a seen set) | 97.7% (42 of 43) | 0 | 5 of 5 | 0 |
| **Second independent set, 51 questions, never tuned on** | **76.2% (32 of 42)** | **4** | **5 of 5** | **0** |

How to read it:

- The development figures show that the system does what it was built to do on this data. The rules were tuned on
  those questions, so they are not a measurement of unseen questions.
- The first independent run scored 41.9%: the answer gate had been fitted to the wording of the development
  questions and refused 20 documented facts that were asked in other words. The gate was rebuilt (word forms,
  general synonyms, numbers as words, a middle tier). Because that set's results were used to change the system, its
  97.7% no longer counts.
- **76.2% is the figure to quote** for wording the rules have never seen: 27 direct answers and 5 in the
  closest-passages tier contained the expected fact, 6 answers quoted related passages without it, and 4 documented
  facts were wrongly refused. Nothing confidential leaked in any run.

<details>
<summary><b>Details of each run</b></summary>

<br>

Every result states whether its set is a development set or an independent one, and counts separately: direct
answers with the expected fact, answers in the closest-passages tier, answers without the expected fact, and wrong
refusals.

**Development set** (`evals/questions_dev.jsonl`: 70 answerable, 14 that must be refused, 3 permission probes).

| Engine | Gold document in top 1 / 3 / 5 | Answer has every expected fact | Wrongly refused | Must-refuse questions refused | Restricted facts leaked |
|---|---|---|---|---|---|
| Keyword (default) | 94.3% / 98.6% / 100% | 100% (70 direct, 0 closest passages) | 0 | 14 of 14 | 0 |
| Hybrid (semantic extra) | 92.9% / 98.6% / 100% | 100% (70 direct, 0 closest passages) | 0 | 14 of 14 | 0 |

**First independent set** (`evals/questions_heldout1.jsonl`: 43 answerable, 5 that must be refused, 4 permission
probes; keyword engine).

| | Before the fixes | After the fixes |
|---|---|---|
| Gold document in top 1 / 3 / 5 | 79.1% / 95.3% / 95.3% | 86.0% / 95.3% / 100% |
| Answer has every expected fact | 41.9% (18 of 43) | 97.7% (42 of 43: 38 direct, 4 closest passages) |
| Answered without the expected fact | 5 | 1 |
| Wrongly refused | 20 | 0 |
| Must-refuse questions refused | 5 of 5 | 5 of 5 |
| Restricted facts leaked | 0 | 0 |

**Second independent set** (`evals/questions_heldout2.jsonl`, written before the fixes were finished and kept out
of the repository until they were; keyword engine). The gold document is in the top 3 for 95.2% of the 42
answerable questions. All 5 unanswerable questions were refused and the 4 permission probes leaked nothing. The set
was scored once; the scattered-mentions rule was then added because of a different question found while testing
the app in a browser, not because of this set's results, and a second run gave the same figures.

Results are in `evals/results/` (`questions_heldout1_keyword_initial` is the run before the fixes,
`questions_heldout1_keyword_after` the run after them, `questions_heldout2_keyword` the second set).

</details>

## Honest status

> [!IMPORTANT]
> This is a single-machine prototype with demo sign-in and no passwords. The port must not be exposed.

<details open>
<summary><b>What is real and what is simulated</b></summary>

<br>

| Area | State |
|---|---|
| Document pipeline (PDF, DOCX, XLSX, CSV, TXT, MD, PPTX) | **Real.** Eleven stages, each recorded with status, duration and counts. The demo files are created at first start and go through the same pipeline as uploads. |
| Duplicates, versions, reprocess, delete | **Real.** A new version supersedes the old one; deleting a document removes everything derived from it. |
| Permissions | **Real.** One rule decides who may view a document; passages, graph edges, meetings, decisions, memories and insights inherit it. Retrieval searches only what the caller may view. |
| Question answering | **Real.** Rule-based question understanding, BM25 retrieval with metadata and graph expansion, extractive and structured answers, citation check, abstention. |
| Semantic retrieval | **Optional.** Off by default; `pip install "companybrain[semantic]"` adds local embeddings and hybrid ranking. The interface shows which engine is active. |
| Language model | **Optional.** None is connected by default and none is needed. Supported over plain HTTP: OpenAI, Anthropic, Google Gemini, OpenRouter, Ollama. |
| Classification, entities, summaries, meeting extraction | **Real, rule based** (keyword rules, a gazetteer of the directory, patterns). Labelled as rules in the API. |
| Knowledge graph | **Real.** Every node is a record and every extracted edge carries the quote it came from. |
| Insights | **Real.** Seven detectors over the documents and records, each with evidence. |
| CSV import, REST pull | **Real.** |
| The other sixteen connectors (SharePoint, Google Drive, Slack, SAP, Salesforce and so on) | **Simulated.** No live connection exists. A simulator ingests bundled sample items through the real pipeline, marked as simulated; "connect" reports what a live connection would need. |
| Scheduled sync | **Not implemented.** Sync runs on demand; a stored frequency is shown as a setting, not as a running schedule. |
| Sign-in | Demo sign-in **without passwords**: pick a user. Single sign-on (OIDC or SAML) is the production path. |
| External API | **Real.** `/api/v1/ask` with a bearer token, answering with the permissions of the user it is asked on behalf of. |

</details>

<details>
<summary><b>Security model</b></summary>

<br>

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

</details>

<details>
<summary><b>Limitations</b></summary>

<br>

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
- With the semantic extra, ranking uses meaning as well as words, but it did not score better than the keyword
  engine on the development set. For the decision to answer, similarity in meaning only lowers the bar for the
  closest-passages tier when it agrees with the words; it never produces an answer on its own and is never a
  reason to refuse.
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

</details>

<details>
<summary><b>Roadmap</b></summary>

<br>

- PostgreSQL with pgvector, with the access filter inside the vector query.
- Single sign-on and group mapping.
- A first live connector (SharePoint or Google Drive) that maps source permissions to document access.
- A larger independent evaluation set, replaced by a fresh one after every change to the answer rules.
- Model-assisted extraction with a review queue.

</details>

## Development

```bash
pip install -e ".[dev]"
ruff check .
pytest -q
```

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

## Notes

Product names such as SharePoint, Google Drive, Slack, SAP and Salesforce are trademarks of their owners. They are
used here only to say which system a connector is meant for. This project is not affiliated with or endorsed by
any of them, and it uses no logos: connector cards show lettermark tiles.

NovaTech Solutions, its people, suppliers and customers are fictional.

---

<p align="center">MIT © 2026 Abhishek Kumar</p>
