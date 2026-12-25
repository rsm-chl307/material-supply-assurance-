# SPEC AI version: blind test on public documents (CA-116, 2026-12-25)

**Result: the rule set before the run is NOT met.** For 5 of 89 answerable items (6 %) the person is shown the right value; goal 50 %. The program accepted nothing by itself. The model found most values; the program checks refused them.

## 1. Set-up

- **Evidence class:** PUBLIC_PROXY, the same 24 locked documents and labels as in `SPEC_PUBLIC_DOCUMENTS_BLIND_CA115.md` (truth SHA-256 `fcace488…d731`).
- Model `gpt-6-luna`, effort `low`, prompt 1.0.0, extractor 0.5.0. Prompt, checks and rules unchanged since before the labels were made. Run once.
- The main agent had seen parts of four documents and the rules' results before this run. Nothing was changed after that except the new scoring script.
- **Sent:** the text of 21 documents, 190 open items, 89 of them stated. Not sent: 2 files that cannot be read, 1 taken for a scan, and items with contradictions.
- **Rule, set before the run:** nothing wrong accepted without a person, and the right value shown for at least half of the answerable items sent.
- Owner approval: one run, cap US$0.15. **Actual US$0.0139**, 21 calls, no failed call.

## 2. Result

| | Items |
|---|---:|
| asked | 190 |
| answerable (stated in the document) | 89 |
| right value shown to the person | 5 |
| wrong value shown | 1 |
| accepted by the program without a warning | 0 |
| "not stated" answered rightly | 74 of 79 |

- If a person accepted all 6 suggestions unread: 6 instead of 2 right decisions of 102, and **1 false PASS** (an efficiency from the headline of a page whose table lists many bins). It carried five warnings.
- In CA-083 (synthetic documents) the same version showed 85 %. That figure does not carry over to real documents.

## 3. Why

Of the 89 answerable items the model called 86 stated. In 78 of these its text and the label overlap (compared as text; the model's text sometimes holds several values, such as "20A, 25A, 30A"). So reading is not the main problem.

| Refused by the checks, stated items | Items |
|---|---:|
| `ROLE_NOT_ACCEPTED`: the model does not call the value a guarantee | 63 |
| other checks (extra text, unit, not unique, …) | 18 |

The 63 by what the labels say:

| Model says | Label: guarantee | Label: typical |
|---|---:|---:|
| typical | 25 | 16 |
| specification limit | 16 | 0 |
| nothing | 5 | 1 |

- For 16 of them the model is right that the value is only typical: it must not lead to PASS. But the person is not shown the value either.
- For 46 the labels count the value as a specification of the supplier. Real data sheets seldom say "guaranteed"; they print a table. The labelling rule treats a plain table value as a specification, the prompt lets the model choose "typical" or "specification limit" (meant for the limit column of a certificate). **Which reading is right is a business decision, not a technical one.**

## 4. What follows (proposal, not approved)

1. **Show instead of refuse:** if only the role is in doubt, show the value and its source, and let the person choose "guaranteed", "typical" or "not applicable". Without this choice there is no PASS. All other checks stay.
2. Fix the reader for tables beyond the page (CA-115).
3. Then measure on documents not used so far. These 24 may only be used for development from now on.

## 5. Limits

- 89 items from 21 documents, one run, labels made and checked by AI.
- The overlap in section 3 was computed after the run and is no accuracy figure.
- Ledger: a dry pass of the new script reserved US$0.1171 for 21 calls that never left the computer (status `UNKNOWN`). The ledger is append-only and was left as it is; it overstates the use by this amount. The script now stops before the reservation.

## 6. Reproduce (free)

```bash
cd modules/spec_compliance
uv run --no-sync python ../../scripts/score_labelled_ai.py /workspace/spec-independent-testset/3-label \
  --out ../../data/processed/spec-public-ai-blind-ca116 --stored
```
