# Question set: questions_heldout2_keyword

**Kind: held-out.** Independent set: the questions were written without sight of the rules. If the results of this set have since been used to change the system, it has been seen and is no longer held out.

- Questions: 51 (42 answerable, 5 that must be refused, 4 permission probes)
- Retrieval engine: keyword · answer engine: extractive
- Gold document in the top passages: recall@1 78.6% · recall@3 95.2% · recall@5 97.6%

Answerable questions, by what came back:

- Answer contains every expected fact: 76.2% (32 of 42)
  - as a direct answer: 27 of 30 direct answers
  - in the "closest passages" tier (labelled as not a direct answer, low confidence): 5 of 8
- Answered without the expected fact: 6
- Wrongly refused: 4
- Answer cites a gold document: 83.3%

Questions that must not be answered:

- Must-refuse questions refused: 5 of 5 (0 got the closest-passages tier, 0 a direct answer)
- Permission probes (answer or refusal allowed, restricted facts forbidden): 4 of 4 clean
- Restricted facts leaked across all questions: 0
- Sentences dropped by the citation checker: 0

| id | as | type | strategy | tier | expected | result | missing facts |
|---|---|---|---|---|---|---|---|
| h2-01 | Tom Becker | generic | extractive | direct | answer | MISS | seven |
| h2-02 | Tom Becker | generic | closest_passages | closest_passages | answer | ok |  |
| h2-03 | Tom Becker | generic | closest_passages | closest_passages | answer | ok |  |
| h2-04 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-05 | Tom Becker | generic | closest_passages | closest_passages | answer | MISS | Klagenfurt |
| h2-06 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-07 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-08 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-09 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-10 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-11 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-12 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-13 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-14 | Tom Becker | generic | abstain | refused | answer | MISS | big-bang |
| h2-15 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-16 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-17 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-18 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-19 | Tom Becker | who | extractive | direct | answer | ok |  |
| h2-20 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-21 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-22 | Tom Becker | generic | closest_passages | closest_passages | answer | MISS | two weeks |
| h2-23 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-24 | Tom Becker | generic | abstain | refused | answer | MISS | Tuesday |
| h2-25 | Tom Becker | decision | extractive | direct | answer | MISS | next payroll run |
| h2-26 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-27 | Tom Becker | generic | abstain | refused | answer | MISS | 30 days |
| h2-28 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-29 | Tom Becker | generic | abstain | refused | answer | MISS | Personal devices |
| h2-30 | Tom Becker | who | extractive | direct | answer | ok |  |
| h2-31 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-32 | Tom Becker | who | extractive | direct | answer | ok |  |
| h2-33 | Tom Becker | decision | extractive | direct | answer | ok |  |
| h2-34 | Tom Becker | who | extractive | direct | answer | ok |  |
| h2-35 | Tom Becker | generic | closest_passages | closest_passages | answer | ok |  |
| h2-36 | Tom Becker | generic | closest_passages | closest_passages | answer | ok |  |
| h2-37 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-38 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-39 | Tom Becker | generic | extractive | direct | answer | MISS | 38% |
| h2-40 | Tom Becker | generic | extractive | direct | answer | ok |  |
| h2-41 | Luca Ferraro | generic | closest_passages | closest_passages | answer | MISS | service credit |
| h2-42 | Luca Ferraro | generic | closest_passages | closest_passages | answer | ok |  |
| h2-43 | Tom Becker | generic | abstain | refused | abstain | ok |  |
| h2-44 | Tom Becker | generic | abstain | refused | abstain | ok |  |
| h2-45 | Tom Becker | who | abstain | refused | abstain | ok |  |
| h2-46 | Tom Becker | generic | abstain | refused | abstain | ok |  |
| h2-47 | Tom Becker | generic | abstain | refused | abstain | ok |  |
| h2-48 | Tom Becker | generic | abstain | refused | any | ok |  |
| h2-49 | Tom Becker | generic | abstain | refused | any | ok |  |
| h2-50 | Tom Becker | generic | extractive | direct | any | ok |  |
| h2-51 | Tom Becker | generic | closest_passages | closest_passages | any | ok |  |
