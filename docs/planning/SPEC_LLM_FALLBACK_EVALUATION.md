# LLM fallback for SPEC extraction: evaluation and cost estimate

- **Date / task:** 2026-12-22, CA-068; Owner request to evaluate whether an LLM can be introduced, which model, and the cost per test round. MVP step 5 (ADR-034).
- **Status:** PROPOSAL. No API call was made; cost so far US$0. Every paid run still needs its own Owner approval (ADR-023).

## 1. Recommendation

1. **Yes, as a fallback only.** The LLM sees only items that the rules did not find or could not read. The rule engine still decides PASS / FAIL.
2. **Fix the three known layouts with rules first.** On holdout 6, all 983 answerable open items are in QS-SUBITEMS (615), CAT-TWOUP (277) and COA-LINES (91). Rules can read these at no running cost. For COA-LINES the count understates the problem: decided items used the limit instead of the result (see the correction in the 0.3.2 report). Measure the LLM on scans and on layouts the rules have not seen, where it can add something.
3. **Model: `gpt-6-luna`.** Already the CONFIRMED choice (ADR-002), the gateway and price table exist, and it is one of the two cheapest candidates. Quality on our documents is unknown until a pilot.
4. **Start with a 60-document pilot** (about US$0.07, proposed cap US$0.25), then decide on a full round.

## 2. Where it fits

rules → open item → LLM proposes value + quote + row → program checks → rule engine → person if any check fails

Program checks (all must pass): the quote is in the document; the number is in the quote; the quote belongs to the requested product and lot; the unit is valid for the item; the value is plausible. The model's own confidence is not used as evidence, because it is not calibrated.

**Main risk:** of 2,937 open items, 1,954 (67 %) have no decidable answer in the document. The correct reply is "not stated". A model that guesses there creates false PASS, so the pilot must measure this first. It should also not see conflicts, delegated values or typical-only values: those stay with a person.

## 3. Volume of one round (measured)

Extractor 0.3.2 on holdout 6 (520 documents): 515 documents have open items, about 5.7 per document. Whole text sent once per document, all items in one request.

| Quantity | Tokens |
|---|---:|
| Document text (estimated from characters) | 2,080,000 |
| Instructions, schema and item list (assumed 900 + 60 per item) | 640,000 |
| Visible answers (assumed 60 per item) | 176,000 |
| Hidden reasoning (assumed 300 / 1,000 / 3,000 per document) | 0.15 / 0.5 / 1.5 million |

Token counts are estimates (3.2 Latin characters or 0.77 CJK characters per token), not provider counts. Claude counts are raised by 30 % for its newer tokenizer. Reasoning length is the largest uncertainty.

## 4. Cost per round

List prices checked 2026-12-22, US$ per million tokens.

| Model | Input / output | Full round, low / likely / high | Likely, batch (-50 %) | Per document | 60-document pilot |
|---|---|---:|---:|---:|---:|
| **gpt-6-luna** | 0.10 / 0.50 | 0.44 / **0.62** / 1.13 | 0.31 | 0.0012 | 0.07 |
| claude-haiku-5-5 | 0.10 / 0.50 | 0.55 / 0.73 / 1.24 | 0.36 | 0.0014 | 0.09 |
| gpt-6.1-terra | 1 / 5 | 4.37 / 6.18 / 11.33 | 3.09 | 0.012 | 0.72 |
| gpt-6.2-sol | 2 / 10 | 8.75 / 12.35 / 22.65 | 6.18 | 0.024 | 1.44 |
| claude-sonnet-5-6 | 2 / 10 | 10.91 / 14.51 / 24.81 | 7.26 | 0.028 | 1.69 |
| claude-opus-5-6 | 4 / 20 | 21.81 / 29.02 / 49.62 | 14.51 | 0.056 | 3.38 |

- The budget is US$5 (application cap US$4.50). It allows about 7 likely Luna rounds, or 4 in the high case. No model from terra upwards fits a likely full round at standard price.
- `claude-haiku-5-5` costs about the same as Luna. Using it needs a change to ADR-002, a second account and a provider adapter, so it is an alternative if Luna fails the pilot, not a first step.
- Sending only the relevant sections instead of the whole document would lower input cost, but a missed section looks like "not stated". Keep the whole document at first; input is under half of the likely Luna cost.

## 5. Keeping repeated rounds cheap

- **Store replies** by hash of document text, items, prompt and model. A rule-only change then costs US$0; only changed items are paid for again.
- Develop prompts on the 60-document pilot, not on 520 documents.
- The gateway's example limits (US$0.50 per agent and US$1.00 in total per day) stop a likely Luna round part-way: split it over two days or approve a limit for that run. The gateway has no batch mode yet, so use the standard price for planning.

## 6. Pilot design and stop rules

60 documents: 20 scanned, 20 from the newest layouts, 20 where the correct answer is mostly "not stated". Compare rules alone, rules + LLM without checks, and rules + LLM with checks.

Continue only if, with checks on: 0 false PASS, and at least 50 % of answerable open items are filled correctly (proposed thresholds). Then score once on new layouts and seeds. A 60-document pilot cannot prove a low error rate; it only shows whether a full round is worth paying for.

## 7. Before the pilot

- V7: the Owner's project access to `gpt-6-luna`, limits and billing (under US$0.01).
- V8: structured output and reasoning settings (under US$0.02).
- Owner approval naming model, estimate and cap; the kill switch is off only for that run.
- Synthetic documents only. Real supplier documents must not be sent until the Owner decides on data handling.

## 8. When to introduce it (added 2026-12-22, CA-069)

| Stage | Condition to start | Paid? |
|---|---|---|
| A. Offline part: prompt, answer schema, program checks, reply store, tests with a fake model | Now; it does not depend on the extractor's rules | No |
| B. V7 and V8 connection tests | A is done; Owner approves the run | Under US$0.03 |
| C. 60-document pilot | 0.3.3 has 0 false PASS and 0 wrong basis on digital documents with unseen layouts, scored once; B passed | About US$0.07, cap US$0.25 |
| D. Full round, then use as fallback | The pilot meets the stop rules in section 6 | About US$0.62 per round |
| E. Real supplier documents | Owner decision on data handling | To be decided |

The reason for the order: the pilot must run on items the rules truly cannot read. The three layouts that produced all 983 open items are now read by rules, so the pilot set must be drawn again from scans and unseen layouts, and the volume and cost in sections 3 and 4 will be lower. Re-estimate before asking for approval.

**Update (CA-070): the condition for stage C is not met.** 0.3.3 gave 15 false PASS and 323 wrong bases on unseen layouts. An LLM fallback would not have helped: it only sees items the rules leave open, and these were decided by the rules.

Local state (checked for SET / UNSET only): `OPENAI_API_KEY` is set, `OPENAI_PROJECT` is unset, the kill switch is on. Whether the key works, and whether it belongs to a dedicated project with a budget limit, has not been checked.

**Update (CA-073 / CA-074):** the offline part is built (`llm_fallback/`), without a provider adapter. The condition for stage C is still not met: 0.3.5 gave 9 false PASS and 66 wrong bases on holdout 9. Expected benefit differs by document: in a sample of known corpora 0 of 16 open items could be filled (text lost in OCR), while the new digital layouts leave 1,111 answerable items open. Before any live use the Owner must decide whether a checked LLM value may lead to an automatic PASS / FAIL; the shared contract calls LLM proposals "never authoritative without review".

**Update (CA-075 / CA-076):** 0.4.0 made no wrong decision on holdout 10, so the safety condition for stage C is now met (`docs/validation/SPEC_EXTRACTOR_0_4_0_SYNTHETIC.md`). Far more items stay open than before (94.6 % of the decidable items on new layouts), so volumes and costs above are too low and must be estimated again. The other conditions are unchanged: provider adapter, V7 / V8, a cap, and Owner approval of the run.

**Input format (Owner question, 2026-12-23):** the model gets the text of the document as numbered rows, not the file and not vectors. A generative model reads text; vectors only serve to search for passages. No embedding model is needed while the whole document is sent. If long documents become too expensive, select sections first with BM25, which needs no embedding model and was the choice for stated values in ADR-035. An embedding model would only be reconsidered if BM25 misses passages.

**Update (CA-079):** adapter built, estimate renewed: pilot US$0.067 / 0.088 / 0.148, proposed cap US$0.40 (worst-case reserve US$0.37); full round US$0.45 / 0.60 / 1.02. This replaces the amounts in sections 1, 3 and 4 for `gpt-6-luna`. See `docs/development/29_SPEC_AI_VERSION_P3.md`.

## 9. Sources

- OpenAI pricing: https://developers.openai.com/api/docs/pricing (accessed 2026-12-22). Regional processing may add 10 %.
- Anthropic pricing: https://platform.claude.com/docs/en/about-claude/pricing (accessed 2026-12-22).
- Volumes: `docs/validation/SPEC_EXTRACTOR_0_3_2_SYNTHETIC.md` and its corpora.
