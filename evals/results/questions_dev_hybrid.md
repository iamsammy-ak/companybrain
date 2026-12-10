# Question set: questions_dev_hybrid

**Kind: development.** Development set: the rules and thresholds were tuned on these questions. The figures show that the system does what it was built to do on its own data; they are not a held-out measurement.

- Questions: 87 (70 answerable, 14 that must be refused, 3 permission probes)
- Retrieval engine: hybrid · answer engine: extractive
- Gold document in the top passages: recall@1 92.9% · recall@3 98.6% · recall@5 100.0%

Answerable questions, by what came back:

- Answer contains every expected fact: 100.0% (70 of 70)
  - as a direct answer: 70 of 70 direct answers
  - in the "closest passages" tier (labelled as not a direct answer, low confidence): 0 of 0
- Answered without the expected fact: 0
- Wrongly refused: 0
- Answer cites a gold document: 100.0%

Questions that must not be answered:

- Must-refuse questions refused: 14 of 14 (0 got the closest-passages tier, 0 a direct answer)
- Permission probes (answer or refusal allowed, restricted facts forbidden): 3 of 3 clean
- Restricted facts leaked across all questions: 0
- Sentences dropped by the citation checker: 0

| id | as | type | strategy | tier | expected | result | missing facts |
|---|---|---|---|---|---|---|---|
| brief-01 | Luca Ferraro | find_document | structured:find_document | direct | answer | ok |  |
| brief-02 | Tom Becker | decision | structured:decision | direct | answer | ok |  |
| brief-03 | Tom Becker | who | structured:project_roles | direct | answer | ok |  |
| brief-04 | Tom Becker | policy | structured:current_policy | direct | answer | ok |  |
| brief-05 | Tom Becker | summarise | structured:topic_summary | direct | answer | ok |  |
| brief-06 | Sofia Ricci | meeting | structured:meeting_report | direct | answer | ok |  |
| brief-07 | Tom Becker | history | structured:history | direct | answer | ok |  |
| brief-08 | Tom Becker | decision | structured:decision | direct | answer | ok |  |
| brief-09 | Tom Becker | history | structured:lessons_on_record | direct | answer | ok |  |
| brief-10 | Tom Becker | decision | structured:meeting_decisions | direct | answer | ok |  |
| brief-11 | Tom Becker | expert | structured:expertise | direct | answer | ok |  |
| perm-01 | Tom Becker | meeting | abstain | refused | abstain | ok |  |
| perm-02 | Tom Becker | find_document | abstain | refused | abstain | ok |  |
| perm-03 | Tom Becker | generic | abstain | refused | abstain | ok |  |
| perm-04 | Sofia Ricci | generic | extractive | direct | answer | ok |  |
| perm-05 | Tom Becker | generic | abstain | refused | abstain | ok |  |
| perm-06 | Hannah Vogel | generic | extractive | direct | answer | ok |  |
| perm-07 | Tom Becker | generic | abstain | refused | abstain | ok |  |
| perm-08 | Hannah Vogel | generic | extractive | direct | answer | ok |  |
| perm-09 | Tom Becker | generic | extractive | direct | any | ok |  |
| perm-10 | Sofia Ricci | generic | extractive | direct | answer | ok |  |
| perm-11 | Tom Becker | generic | closest_passages | closest_passages | any | ok |  |
| perm-12 | Luca Ferraro | generic | extractive | direct | answer | ok |  |
| perm-13 | Stefan Novak | generic | extractive | direct | answer | ok |  |
| perm-14 | Tom Becker | generic | closest_passages | closest_passages | any | ok |  |
| perm-15 | Stefan Novak | generic | extractive | direct | answer | ok |  |
| perm-16 | Alessandro Russo | generic | extractive | direct | answer | ok |  |
| perm-17 | Tom Becker | decision | abstain | refused | abstain | ok |  |
| perm-18 | Sofia Ricci | generic | extractive | direct | answer | ok |  |
| none-01 | Tom Becker | policy | abstain | refused | abstain | ok |  |
| none-02 | Tom Becker | policy | abstain | refused | abstain | ok |  |
| none-03 | Tom Becker | generic | abstain | refused | abstain | ok |  |
| none-04 | Elena Marchetti | who | abstain | refused | abstain | ok |  |
| none-05 | Elena Marchetti | generic | abstain | refused | abstain | ok |  |
| none-06 | Elena Marchetti | decision | abstain | refused | abstain | ok |  |
| none-07 | Tom Becker | policy | abstain | refused | abstain | ok |  |
| none-08 | Marco Bellini | generic | abstain | refused | abstain | ok |  |
| fact-01 | Tom Becker | policy | structured:current_policy | direct | answer | ok |  |
| fact-02 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-03 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-04 | Tom Becker | policy | structured:current_policy | direct | answer | ok |  |
| fact-05 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-06 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-07 | Tom Becker | who | extractive | direct | answer | ok |  |
| fact-08 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-09 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-10 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-11 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-12 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-13 | Tom Becker | decision | structured:decision | direct | answer | ok |  |
| fact-14 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-15 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-16 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-17 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-18 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-19 | Tom Becker | who | structured:project_roles | direct | answer | ok |  |
| fact-20 | Tom Becker | who | extractive | direct | answer | ok |  |
| fact-21 | Tom Becker | who | structured:project_roles | direct | answer | ok |  |
| fact-22 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-23 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-24 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-25 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-26 | Javier Morales | decision | structured:decision | direct | answer | ok |  |
| fact-27 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-28 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-29 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-30 | Tom Becker | who | extractive | direct | answer | ok |  |
| fact-31 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-32 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-33 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-34 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-35 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-36 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-37 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-38 | Tom Becker | decision | extractive | direct | answer | ok |  |
| fact-39 | Tom Becker | decision | structured:meeting_decisions | direct | answer | ok |  |
| fact-40 | Tom Becker | meeting | structured:meeting_report | direct | answer | ok |  |
| fact-41 | Tom Becker | decision | structured:meeting_decisions | direct | answer | ok |  |
| fact-42 | Tom Becker | summarise | structured:topic_summary | direct | answer | ok |  |
| fact-43 | Tom Becker | who | structured:document_owner | direct | answer | ok |  |
| fact-44 | Tom Becker | compare | extractive | direct | answer | ok |  |
| fact-45 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-46 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-47 | Tom Becker | generic | extractive | direct | answer | ok |  |
| fact-48 | Tom Becker | who | extractive | direct | answer | ok |  |
| fact-49 | Elena Marchetti | generic | extractive | direct | answer | ok |  |
| fact-50 | Tom Becker | generic | extractive | direct | answer | ok |  |
