# SPEC AI version: open value basis and fault injection (CA-117, 2026-12-25)

**Result.** Values whose worth the document does not state are now shown and a person decides. On the documents of CA-116 this shows the right value for 26 items instead of 5. **This is a development figure, not a blind result:** the change was made because of these documents. No broken answer of the new fault-injection test was used without a person or shown without a warning or a question. Not deployed. Cost US$0.

## 1. What changed (ADR-049)

| Before | Now |
|---|---|
| The model does not call the value a guarantee: refused | shown as `BASIS_OPEN`; the person chooses supplier specification, reference value or not applicable |
| A bare number: refused (`NOT_A_LIMIT`) | shown as `BASIS_OPEN`. As a specification only if the requirement is a minimum or a maximum |
| The document calls the value typical: refused | shown as `REFERENCE` (not guaranteed). It can only be recorded as a reference value; the supplier is asked |
| A remark elsewhere ("the values above are typical test results") was not seen | open values become `REFERENCE`; promised values get the warning `TYPICAL_NOTE` |
| Two PDFs with a table beyond the page counted as unreadable | read |

The prompt is unchanged. All other checks stay. The choice is enforced in the service: without it there is no acceptance (409), and the normal review route cannot make this declaration.

## 2. Free replay of stored replies

| Set | Answerable | Right value shown, before | Now | Wrong value shown, before | Now |
|---|---:|---:|---:|---:|---:|
| Public documents (CA-116), development only | 89 → 93 | 5 | 26 | 1 | 3 |
| Synthetic blind set (CA-083), seen since | 472 | 400 | 438 | 1 | 1 |

- Public: 93 answerable, because two more PDFs can be read. They have no stored reply, so their four values count as not shown.
- Worst case on the public set, a person calls every open value a specification without reading: 20 right decisions instead of 6, **2 false PASS instead of 1** (both an efficiency from a headline). The change moves work and responsibility to the person.
- Next obstacles, stated items: a quoted value with other text (`VALUE_HAS_OTHER_TEXT`), several values in one answer, values that stand twice. Not changed; they are outside the approved scope.

## 3. Regression of the rules version

- 4,954 synthetic documents, 56,146 checks against 0.5.0: **0 better, 0 worse.** The script ends with status 1 because of two scan items that decide on a wrong value (one gives a false FAIL). Both were in the baseline already.
- 700 of 11,866 corpus PDFs (seed 1) and 24 public PDFs read before and after the reader fix: 722 identical; the two others are the unreadable ones.

## 4. Fault injection

`scripts/spec_fault_injection.py` takes the stored replies, breaks every answer in one of eight ways and sends it through the real checks. No model is called. A fault counts only if the broken value is wrong according to the answer key.

| Fault | Synthetic: wrong | refused | shown with warning or question | Public: wrong | refused | shown with warning or question |
|---|---:|---:|---:|---:|---:|---:|
| digit changed in value and quote | 459 | 459 | 0 | 101 | 101 | 0 |
| decimal point moved | 459 | 459 | 0 | 101 | 101 | 0 |
| minimum and maximum swapped | 180 | 180 | 0 | 30 | 30 | 0 |
| limit sign left out | 456 | 456 | 0 | 98 | 98 | 0 |
| right text, wrong row | 470 | 470 | 0 | 107 | 107 | 0 |
| answer of another item | 462 | 426 | 36 | 106 | 106 | 0 |
| another complete value in the same quote | 233 | 111 | 122 | 28 | 26 | 2 |
| another complete value with the same unit elsewhere | 471 | 391 | 80 | 115 | 100 | 15 |
| **All** | **3,190** | **2,952** | **238** | **686** | **669** | **17** |

- **Shown without any warning or question: 0. Used without a person: 0.**
- If a person accepts every shown value unread: 6 false PASS (synthetic) and 9 (public), all from the last fault.
- **Reading:** invented or altered text is stopped, because the quote must stand in the document. A real value of the wrong item cannot always be told apart by a program. The person's check is a necessary step.
- A first version of two faults cut values in the middle and was refused almost always (3,387 of 3,454). It was too easy and was replaced before this table.

## 5. Limits

- The faults are chosen by us. The table says how the checks behave, not how often a model errs.
- High refusal on public documents is partly strictness: right answers are refused there too (section 2).
- Synthetic: 50 of the 64 documents have a stored value to break; items of one document are not independent.
- Labels were made and checked by AI (CA-115).
- A real result for the changed version needs unseen real documents and an approved paid run.

## 6. Reproduce (free)

```bash
cd modules/spec_compliance
export MSA_LLM_KILL_SWITCH=1
uv run --no-sync python ../../scripts/spec_fault_injection.py --public LABELS REPLIES
uv run --no-sync python ../../scripts/score_labelled_ai.py LABELS --out DIR --stored
uv run --no-sync python ../../scripts/spec_llm_pilot.py pilot --set blind --stored   # overwrites pilot-blind.json
uv run --no-sync python ../../scripts/score_spec_dev.py --against v050
```

`LABELS` is the locked folder outside Git, `REPLIES` the stored replies of CA-116.
