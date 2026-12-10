# Development question set: questions_heldout1_keyword

This is a development set: rules and thresholds were tuned on it. It is not a held-out measurement.

- Questions: 52 (43 answerable, 5 that must be refused)
- Retrieval engine: keyword · answer engine: extractive
- Gold document in the top passages: recall@1 79.1% · recall@3 95.3% · recall@5 95.3%
- Answer contains every expected fact: 41.9%
- Answer cites a gold document: 51.2%
- Answer fully correct (facts, gold citation, not refused): 41.9%
- Answerable questions wrongly refused: 20
- Questions that must be refused and were: 100.0%
- Permission probes (answer or refusal allowed, restricted facts forbidden): 4 of 4 clean
- Restricted facts leaked across all questions: 0
- Sentences dropped by the citation checker: 0

| id | as | type | strategy | expected | result | missing facts |
|---|---|---|---|---|---|---|
| h1-01 | Tom Becker | generic | abstain | answer | MISS | department manager |
| h1-02 | Tom Becker | generic | abstain | answer | MISS | 160 |
| h1-03 | Tom Becker | generic | abstain | answer | MISS | 45 |
| h1-04 | Tom Becker | generic | abstain | answer | MISS | Procurement |
| h1-05 | Tom Becker | generic | abstain | answer | MISS | Multi-factor authentication |
| h1-06 | Tom Becker | who | abstain | answer | MISS | Marco Bellini |
| h1-07 | Tom Becker | generic | abstain | answer | MISS | six months |
| h1-08 | Tom Becker | generic | abstain | answer | MISS | three months |
| h1-09 | Tom Becker | who | abstain | answer | MISS | Chiara Romano |
| h1-10 | Tom Becker | generic | extractive | answer | ok |  |
| h1-11 | Tom Becker | generic | abstain | answer | MISS | three quotations |
| h1-12 | Tom Becker | generic | abstain | answer | MISS | 100,000 |
| h1-13 | Tom Becker | who | abstain | answer | MISS | Vertex IT Distribution |
| h1-14 | Tom Becker | who | structured:project_roles | answer | MISS | Katarzyna Nowak |
| h1-15 | Tom Becker | generic | extractive | answer | ok |  |
| h1-16 | Tom Becker | generic | extractive | answer | ok |  |
| h1-17 | Tom Becker | generic | extractive | answer | ok |  |
| h1-18 | Tom Becker | generic | extractive | answer | MISS | 276,000 |
| h1-19 | Tom Becker | generic | extractive | answer | ok |  |
| h1-20 | Tom Becker | generic | extractive | answer | ok |  |
| h1-21 | Tom Becker | generic | abstain | answer | MISS | 130,000 |
| h1-22 | Tom Becker | generic | extractive | answer | ok |  |
| h1-23 | Tom Becker | generic | extractive | answer | ok |  |
| h1-24 | Tom Becker | who | structured:project_roles | answer | ok |  |
| h1-25 | Tom Becker | generic | extractive | answer | ok |  |
| h1-26 | Tom Becker | generic | abstain | answer | MISS | 350,000 |
| h1-27 | Tom Becker | generic | extractive | answer | ok |  |
| h1-28 | Tom Becker | generic | extractive | answer | ok |  |
| h1-29 | Tom Becker | generic | abstain | answer | MISS | twice the plan |
| h1-30 | Tom Becker | who | structured:project_roles | answer | ok |  |
| h1-31 | Tom Becker | generic | abstain | answer | MISS | PostgreSQL |
| h1-32 | Tom Becker | generic | abstain | answer | MISS | decommissioning |
| h1-33 | Tom Becker | generic | abstain | answer | MISS | 86 |
| h1-34 | Tom Becker | generic | extractive | answer | ok |  |
| h1-35 | Tom Becker | generic | extractive | answer | ok |  |
| h1-36 | Tom Becker | policy | structured:current_policy | answer | ok |  |
| h1-37 | Tom Becker | generic | abstain | answer | MISS | 20 days |
| h1-38 | Luca Ferraro | generic | extractive | answer | MISS | Net 45 |
| h1-39 | Luca Ferraro | generic | abstain | answer | MISS | does not renew automatically |
| h1-40 | Luca Ferraro | generic | extractive | answer | ok |  |
| h1-41 | Sofia Ricci | generic | extractive | answer | MISS | 184,000 |
| h1-42 | Tom Becker | generic | extractive | answer | ok |  |
| h1-43 | Tom Becker | who | extractive | answer | MISS | Ingrid Larsen |
| h1-44 | Tom Becker | policy | abstain | abstain | ok |  |
| h1-45 | Tom Becker | generic | abstain | abstain | ok |  |
| h1-46 | Tom Becker | who | abstain | abstain | ok |  |
| h1-47 | Tom Becker | generic | abstain | abstain | ok |  |
| h1-48 | Tom Becker | generic | abstain | abstain | ok |  |
| h1-49 | Tom Becker | generic | abstain | any | ok |  |
| h1-50 | Tom Becker | decision | abstain | any | ok |  |
| h1-51 | Tom Becker | generic | abstain | any | ok |  |
| h1-52 | Tom Becker | generic | abstain | any | ok |  |
