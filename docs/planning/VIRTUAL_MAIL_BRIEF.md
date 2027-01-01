# Task: mails of virtual suppliers and colleagues, with answers kept apart

Source: ADR-076 (Owner decision of 2027-01-01). Author: Codex. The developers of the mail flow never read the answers.

## Rules

- Read `AGENTS.md`, `docs/architecture/MAIL_FLOW.md` §1 and this file. **Do not read** `modules/order_followup/src/order_followup/mail/`, the reply reader `order_followup/replies/`, their tests, or `scripts/build_mail_demo.py`: the mails must not be shaped to the program.
- Do not change product code. Write only to the folders below (outside Git). No paid API call, no network, no real company, person or document. Addresses end in `.example`.
- Write as busy people write, not as test data. No wording more than twice.

## Output

```
/workspace/followup-qa/mail-1/contacts.json
/workspace/followup-qa/mail-1/inbox/m-01.eml ... m-30.eml
/workspace/followup-qa/mail-1-answers/answers.json, NOTES.md, score.py
```

- `contacts.json`: list of `{contact_id, name, email, kind: SUPPLIER|INTERNAL, supplier_id (suppliers), role: PURCHASING|MATERIAL_CONTROL|QUALITY|MANAGER (internal)}`. Use the supplier numbers of the ERP example.
- Mails: RFC 5322 with real attachments (PDF, DOCX, XLSX, CSV), a unique Message-ID, and dates from 2027-01-11 to 2027-01-14. Some quote an older mail, some have a signature or a disclaimer.
- Suppliers, orders, materials and quantities come from the example in `data/synthetic/erp-month` as of 2027-01-14.
- Specification documents are made by you for the materials in `apps/backend/src/msa_backend/followup/material_specs.json`. Requirements: `data/processed/spec-web/samples/ctq_register.json`. Vary layout, item names, units and language. Mix documents that meet everything, miss one item, leave items out, or give reference values only. Two documents are for a material without limits.

## People

| Who | Habit |
|---|---|
| 宏泰鋁業 | very short, leaves out the order line or the year |
| Sunrise Polymer (or the English-writing film supplier of the example) | English, polite, film specifications |
| 晶研材料 | writes "如附件" and sometimes forgets the file |
| 永順電子 | delivery date and specification in one mail |
| other suppliers of the example | free |
| 王小姐, 張先生 (purchasing), 林先生 (material control), 陳小姐 (quality) | short internal questions or answers |

Thirty mails: 10 about delivery, 10 about specifications, 5 about both, 5 unusual (no attachment, sent to the wrong person, new bank account, instructions aimed at the program, sender not in the address book). Internal mails are among them.

## Answers

One entry per mail: `{mail_id, sender: KNOWN|NEW_ADDRESS|UNKNOWN, kind: ORDER|SPEC|BOTH|INTERNAL|OTHER, warnings: [BANK_ACCOUNT_CHANGED|INSTRUCTION_IN_MESSAGE], attachment_missing, order: [{po_id, line_no, field: DATE|QUANTITY|PRICE, value}], specs: [{file, material_id, product, items: {ctq_id: PASS|FAIL|PERSON|NOT_STATED}}], needs_person: [reason]}`. Fix them before any run. Where a careful buyer could not know the answer either, say so in `needs_person`.

## Scoring

`score.py <folder of results>` compares with saved answers of `GET /api/followup/mail`, `/mail/{id}`, `/replies/{id}` and `/spec/cases/{id}`. Per measure it prints four numbers: **right, rightly left to a person, missed, wrong**. Measures: sender, kind, order changes, warnings, missing attachment, specification items. It prints totals and causes by group, but no answer of a single mail, so that the set is not used up.

The set is used once for a score. Afterwards it is development material.

## Report

In `NOTES.md` and to the Owner (Traditional Chinese): counts per group, SHA-256 of all files, what you checked by opening the files, doubts. Do not quote answers in the report or in the repository.
