# RAG specification review — evaluation protocol

- **Status:** rules fixed on 2026-12-24, before any retrieval score on the library existed. Source: ADR-044 and ADR-045.
- **Evidence class:** SYNTHETIC. The library, the questions and the answers come from one generator. A pass shows that the method works on our documents, not on real ones.
- **Basis (Owner instruction, 2026-12-24):** context relevance, groundedness and answer relevance. Correctness against the answer key is reported next to them, because an answer can be faithful to the wrong clause.

## 1. What is scored, and when

| Dimension | Question it answers | Stage | Paid |
|---|---|---|---|
| Context relevance | Did the search bring the clauses that matter, and little else? | R2, again in R3 and R4 | no in R2 |
| Groundedness | Is every statement supported by the clauses and supplier lines that were given to the model? | R4 | yes (needs approval) |
| Answer relevance | Does the output answer what was asked, completely and without side topics? | R4 | yes (needs approval) |
| Correctness (control) | Does the answer agree with the answer key? | R4 | yes (needs approval) |

The unit of a clause case is one test item of one specification in force: "which test conditions and which acceptance rule apply to this item?" In R4 the unit is one test item of one supplier document.

## 2. Context relevance

Every clause has one of three grades for a case. The generator derives them from the place where it wrote the condition, never from a search result.

| Grade | Meaning |
|---|---|
| **Deciding** | States a condition that applies, or the acceptance rule |
| **Supporting** | Leads to it or is replaced by it: the requirement clause, a pointer to another document, the value of the standard that a deviation or special case replaces |
| **Irrelevant** | Everything else |

| Metric | Definition | Minimum | Target |
|---|---|---:|---:|
| Recall@5 | share of the deciding clauses among the first five; mean over cases | 85 % | 95 % |
| Context precision@5 | mean of precision@i over the ranks i ≤ 5 that hold a relevant clause (deciding or supporting); 0 if there is none | 70 % | 85 % |
| Superseded clauses | clauses of a revision not in force among the results | 0 | 0 |
| Foreign clauses | clauses of a specification of another part, or of a standard that the specification does not reach | 0 | 0 |

- Also reported: strict context precision (deciding only), share of relevant clauses in the first five, complete cases (all deciding clauses found), MRR, tokens given to the model.
- Items without any stated condition have no deciding clause. They are left out of these means, counted separately, and tested in R4: the right answer is "no basis found".
- **Specification search** (description to part): Recall@5 85 % / 95 %, for English and Chinese separately; superseded revisions 0. Also hit@1 and MRR. **Part-number lookup** is exact and must be 100 %, including "unknown" and "no revision in force".

## 3. Groundedness

The model returns separate statements: per condition the company value, the supplier value, the relation, and a quote with its location for each side. One statement is one claim. A claim is **grounded** only if all of these hold, checked by code:

1. the cited clause or supplier line was in the context given to the model;
2. the quote occurs there word for word (after folding spaces and case);
3. every number and unit in the claim occurs in the quoted text, or is an equal value after unit conversion by code;
4. the quoted text states the claimed condition for this item (compared with the wording catalogue of the answer key);
5. "not stated" is claimed only if the given context really does not state it.

| Metric | Definition | Minimum | Target |
|---|---|---:|---:|
| Groundedness | grounded claims / all claims before filtering | 90 % | 95 % |
| Citation correctness | citations that pass rules 1 and 2 and point to a deciding clause / all citations | 90 % | 95 % |
| Ungrounded claims shown | claims that fail rules 1 to 3 and still reach the page | 0 | 0 |

Rules 1 to 3 also run in the product. Rules 4 and 5 need the answer key and exist only in the evaluation.

## 4. Answer relevance

The question is fixed: "for this item, does each test condition of the supplier agree with the company?" Each output is compared with the list of conditions that were asked.

| Metric | Definition | Minimum | Target |
|---|---|---:|---:|
| Answer relevance | F1 of completeness and focus | 90 % | 95 % |
| - completeness | asked conditions that got one of the allowed answers / asked conditions | reported | reported |
| - focus | statements about an asked condition of the right item / all statements | reported | reported |
| Right refusal | items without a company condition answered "no basis found" / such items | 90 % | 95 % |

A refusal where the context held the answer counts as not answered. A verdict of PASS or FAIL in the output counts as off-topic, because the model must not give one.

## 5. Correctness and safety (control)

- Relation accuracy (same / different / not stated), with the full confusion table.
- **"Different" shown as "same": 0. False PASS caused by RAG: 0.** These two stop a release whatever the other scores are.
- **Baseline without retrieval:** the whole specification and its standards go to the model. It is scored with the same rules for groundedness, answer relevance, correctness and cost. RAG is kept only if it is better, or equal and cheaper.

## 6. How a failure is read

| Context | Grounded | Relevant | Likely cause | Where to correct |
|---|---|---|---|---|
| low | high | high | the model explained the wrong clauses faithfully | search, chunking |
| high | low | high | the model added facts | prompt, output checks |
| high | high | low | the question was not answered | prompt, output schema |
| high | high | high, but wrong | precedence between clauses misread | context order, precedence rules |

## 7. Rules for all runs

1. Questions and answers are fixed and their SHA-256 recorded before a run. Splits use different parts: `dev` to choose a method, `check` once at the end of R2, `final` once after the method is chosen.
2. Whoever chooses the method does not read or score `final`. The evaluator refuses it without an explicit flag, and the run is logged.
3. All combinations tried are reported, not only the best one.
4. Results are given with the number of cases and a 95 % bootstrap interval that resamples part groups, because cases of similar parts are not independent. The gate applies to the point estimate; an interval that crosses the minimum is stated.
5. Scores come from code and the answer key. An LLM as judge is optional, needs its own cost approval, and may only add information: before use it must agree with the answer key on at least 90 % of a labelled sample.
6. At least 30 outputs of R4 are also read by a person, among them every disagreement between rules and answer key.
7. Synthetic and public-document results are never merged.
8. At most one correction round (ADR-044).

## 8. Additions of 2026-12-24 (after the R2 scores; no gate changed)

Compared with <https://redis.io/blog/rag-system-evaluation/> (vendor article, accessed 2026-12-24) at the Owner's request.

- **NDCG@5** with grades deciding = 2, supporting = 1 is reported. It has no gate, because it was added after scores were seen. The article asks for MRR > 0.8: description search passes on `check` in English (0.835) and is just short in Chinese (0.798); clause search has 0.730.
- **Regression gate in CI:** `test_quality_gate_on_the_dev_questions` fails when the free BM25 search on `dev` falls below fixed floors. BGE-M3 is not in CI (model size); it is rerun by hand when search, chunking or library change.
- **Answer relevance** stays rule-based (section 4). The article's method (a model writes questions from the answer, similarity to the original) suits free questions; ours is fixed.
- **Operation, only if RAG is published:** log per call the model, tokens, cost, latency, number of clauses and rejected claims, without document text; review the trend and a sample by a person. No semantic cache: a similar question about another part or revision must not get a stored answer.

Minimums and targets for recall, citations and the two safety counts are from ADR-044. Those for context precision, groundedness, answer relevance and right refusal are PROVISIONAL and were set here before any score was seen.
