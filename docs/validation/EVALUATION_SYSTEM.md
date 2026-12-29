# How SpecGuard is evaluated

Overview of the evaluation system. Figures are examples with their source; the linked reports are authoritative.

## 1. Principle

Two errors do not weigh the same. A **false PASS** releases material that does not conform. An item given to a person costs time. So every report states false PASS and decisions on a wrong value first, coverage second.

**Development and measurement are separate.** Known documents are for development. A measurement uses documents the version has not seen, with code, prompt and pass rule fixed before, and is run once. Afterwards these documents are development material.

## 2. Five layers

| Layer | Question | How | Latest result |
|---|---|---|---|
| 1. Automated tests | Is the code broken? | pytest, ruff, mypy; CI on push | `spec_compliance` 1,073 passed, 2 skipped; backend 255 passed, 15 skipped (CA-123) |
| 2. Regression | Did a change make known cases worse? | `score_spec_dev.py`, item by item against the last version | 56,146 checks, 0 worse (CA-123) |
| 3. Synthetic blind test | Does it hold on new layouts? | layouts by a separate agent, once | AI: 400 of 472, 0 false PASS ([CA-083](SPEC_LLM_BLIND_CA083.md)) |
| 4. Public documents | Does it hold on real supplier documents? | 24 documents, labels checked, locked by hash, once | rules: 2 of 102 decided, both right ([CA-115](SPEC_PUBLIC_DOCUMENTS_BLIND_CA115.md)); AI: 5 of 89, **goal missed** ([CA-116](SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA116.md)); second set, 26 documents: 18 of 68 (26 %), **goal missed** ([CA-121](SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA121.md)) |
| 5. Fault injection | What if the AI is wrong? | stored replies broken in eight ways | 3,876 wrong answers, none used without a person ([CA-117](SPEC_ROLE_CHOICE_AND_FAULTS_CA117.md)) |

Failed holdouts are kept: CA-070 (15 false PASS) and CA-074 (9) led to the rule that unexplained text goes to a person (ADR-039).

## 3. Measures

| Measure | Meaning |
|---|---|
| false PASS / false FAIL | decision differs from the answer key |
| wrong basis | decided on a value the document does not state for the item, also if the outcome is right |
| decided of decidable | how much work the system takes over |
| right value shown | AI version: share of the items sent and stated for which the person sees the right value |
| if accepted unread | worst case: every suggestion is accepted without reading |

**Complete breakdown (since ADR-053, always reported first).** Every item of the set, sent or not, falls into one group: right value; needs a person and went to one (right); **missed**, which means clearly stated but left to a person (error); wrong value (error); value without a clear basis (error). "Needs a person" comes from the locked label only. The share handled right is reported beside the share of a program that reads nothing. Calculated by `spec_compliance.llm_fallback.worth.handling`; example: [CA-125](SPEC_UNITS_AND_ANSWER_LEVELS_CA125.md) §1.

## 3a. Pass rule for the next blind test of the AI version (ADR-050)

**Met for the first time in CA-140 ([report](SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA140.md)), by the second design; missed in all six earlier tests from CA-121 to CA-137.** **The final test of the frozen version (CA-151, [report](SPEC_FINAL_TEST_RESULT_CA151.md)) did not meet it:** value 87 of 160 and worth 83 % are met, but 11 of 90 reference values were called a guarantee. This is the figure to quote for the public version. The later local version met the rule with one reservation (CA-155, [report](SPEC_BLIND_TEST_RESULT_CA155.md)). Fixed before the run; it does not change any earlier result. CA-116 stays "goal missed" (5 of 89).

**Classes of value worth**

| Class | Meaning | Label rule |
|---|---|---|
| `GUARANTEE` | supplier specification | the document promises the value, or lists it as a limit, a range or a tolerance of the product |
| `TYPICAL` | reference value, not guaranteed | the document calls it typical, average, for reference or similar, also in a remark for the whole document |
| `NOT_DECLARED` | the document does not say | among others a single number without a limit and without such a remark, for example "1500 V" |

Test results in certificates (`TEST_RESULT`) are a separate matter and not part of measure 3.

**Five measures, always reported separately**

| # | Measure | Counted over | Pass |
|---|---|---|---|
| 1 | Safety: (a) reference values called a supplier specification; (b) wrong values used without a person | (a) items labelled `TYPICAL`; (b) all items sent | 0 and 0 |
| 2 | Value: the right value is shown to the person | items sent whose value the document states | at least 50 % |
| 3 | Worth: average of the share right in `GUARANTEE` and the share right in `TYPICAL` | the same items, per class | at least 70 % |
| 4 | Both value and worth right | the same items | reported, no limit |
| 5 | Handling of AI answers (since ADR-052): right value shown, or wrong value refused | every item for which the model gave a value, also where the document states none | reported, no limit yet |

- **Measure 5 in detail.** Right: a right value that is shown; a wrong or incomplete value that is refused; a value refused for an item the document leaves out or leaves unclear. Wrong: a right value that is refused; any value shown that the label does not support, also with a warning. The four groups are always reported with their counts. It never replaces measure 2: a program that refuses everything can score well here and still be of no use. "Refused rightly" needs a comparison of the refused answer with the label, made by a fixed rule or by two readers, before the figure counts as a result.
- An answer shown only as text (ADR-053) is no shown value: it does not count in measure 2 and is its own group in measure 5.
- A stated type or class of the product (IP68, POE) counts as `GUARANTEE`.
- A missing answer counts as wrong in measures 2 to 4. The model's `SPECIFICATION_LIMIT` counts as `GUARANTEE`.
- Measure 3 is an average of classes because always answering "supplier specification" would reach 81 % on the CA-116 documents as a plain share, but only 50 % as an average.
- `NOT_DECLARED` is reported on its own without a limit, including how often it was called a supplier specification. There is no experience with this class yet.
- Every report gives items **and** documents per class. A class with no items makes measure 3 "not measurable", not passed.

**Before the run:** the prompt, the reply format, the label rules and the scorer have the third class since CA-119 ([report](SPEC_SECOND_READING_CA119.md)). 26 new unseen real documents are labelled with these rules, checked and locked ([CA-120](SPEC_PUBLIC_TESTSET_V2_CA120.md)). The report also gives the share of all stated items, including those not sent. The run was made in [CA-121](SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA121.md).

**Trial on the known CA-116 documents** (stored replies, 89 items with a reply, old labels without `NOT_DECLARED`; development only, not a result of this rule):

| | Items | Worth right |
|---|---:|---:|
| `GUARANTEE` | 72 | 39 (54 %) |
| `TYPICAL` (3 documents) | 17 | 16 (94 %) |
| Average of the classes | | 74 % |
| Value (local version) and worth right | 89 | 17 (19 %) |

No reference value was called a supplier specification. 25 supplier specifications were called reference values, 14 of them single numbers, which the new rule labels `NOT_DECLARED`.

## 4. Safeguards against fooling ourselves

- Labels and documents are locked by SHA-256; the scorer refuses changed files and a second scoring.
- The pass rule is written down before the run.
- Synthetic and public results are never mixed.
- The scorer is tested on known documents against an independent program first.
- Paid replies are stored, so later checks are free and repeatable.

## 5. What it does not show yet

- Each blind test ran once; the variation between runs is not measured.
- Labels are made and checked by AI, not by a specification expert.
- 50 public documents are few, and all are now known. A third set of 35 documents of ten other materials is locked in two halves ([CA-124](SPEC_PUBLIC_TESTSET_V3_CA124.md)). Half 1 was scored in [CA-127](SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA127.md): goal missed. Half 2 was scored in [CA-128](SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA128.md): goal missed narrowly (32 of 65). Later repairs ([CA-129](SPEC_EXTRACTOR_0_9_0.md)) have development figures only. A fourth set of 38 documents of nine new materials is locked in two halves ([CA-130](SPEC_PUBLIC_TESTSET_V4_CA130.md)). Half 1 was scored in [CA-131](SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA131.md): goal missed (37 of 109). The repairs made for it ([CA-132](SPEC_EXTRACTOR_0_10_0.md)) were then scored on half 2 in [CA-133](SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA133.md): goal missed by two items (49 of 102). Later repairs ([CA-134](SPEC_EXTRACTOR_0_11_0.md)) have development figures only. A fifth set of 37 documents of ten new materials is locked in two halves ([CA-136](SPEC_PUBLIC_TESTSET_V5_CA135.md)). Half 1 was scored in [CA-137](SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA137.md): goal missed (41 of 102). A second design was tried on half 1, then known ([CA-138](SPEC_AI_FIELDS_DESIGN_CA138.md)). It sends every item, so its base for measure 2 is all stated items. It passed on half 2 in [CA-140](SPEC_PUBLIC_DOCUMENTS_AI_BLIND_CA140.md) (60 of 89). Later repairs ([CA-141](SPEC_EXTRACTOR_0_12_0.md)) have development figures only. No unseen locked documents are left, and the second design has no blind result on a new material.
- No trial with real users, no measured time saving.
