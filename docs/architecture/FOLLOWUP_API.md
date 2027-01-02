# Supplier follow-up: components and API (ADR-071)

Local only. Data types: `packages/followup-contracts` (JSON names equal the field names; decimals are strings, dates ISO).

| Part | Path | Owner |
|---|---|---|
| Calculation of the chase list, import of files | `modules/order_followup/src/order_followup/chase/` | Control Tower agent |
| Reading and comparing messages, report, draft | `modules/order_followup/src/order_followup/replies/` | Buyer platform agent |
| App, store | `apps/backend/src/msa_backend/followup/app.py`, `store.py` | main agent |
| Routes | `followup/chase_routes.py`, `followup/reply_routes.py` in the same folder | the two agents |
| Pages | website `web/src/pages/`, `web/src/components/followup/`, `web/src/api/followup.ts` | Frontend agent |

Start: `scripts/run_followup.sh [port]` (default 8780; 127.0.0.1 only; refuses to start on Cloud Run). The data stay in one folder on this computer. The two modules do not import each other; they meet in the store and the contracts.

Every change needs the header `X-Followup: 1` and an allowed `Origin`. Errors: `{"error": {"code": "...", "message": "..."}}`. The website translates the code.

All paths begin with `/api/followup`.

**Source (ADR-072).** With `MSA_ERP_DEMO_MART_URL` the mornings come from the ERP pipeline (`docs/architecture/ERP_PIPELINE.md`) and the first ones are loaded when the service starts; without it from the example files. Both give the same shortage list (`tests/test_followup_erp.py`). If the database does not answer: 503 `erp_unreachable`, and nothing is deleted. The import of files stays as a fallback.

The example folder (`MSA_FOLLOWUP_DEMO`, SYNTHETIC, made by `msa-synthetic followup`): `manifest.json` (`days`, `start_day`), `days/<date>/{needs.csv,orders.xlsx,stock.csv}`, `messages/<date>.json`, `parts.json`, `contacts.json`.

### Rules shared by both flows

- History: the ERP date counts again as soon as the ERP itself changes the date or quantity of that delivery; an unchanged ERP does not undo an accepted date.
- History: for one delivery schedule the newest entry counts. Entries by a person (`SUPPLIER_REPLY`, `MANUAL`) with the same `known_on`, source and `reply_id` as the newest one belong together: a split delivery with its quantities. If quantities are given, only these count; a remainder does not.
- The backend sets `app.state.followup_stop_date`, a function `(material_id, extra: list[PromisedDate]) -> date | None`: the stop date as if the replied dates were accepted. Flow B uses it for `LineResult.stop_date` and works without it (`None`).
- A reply is stored under `replies/<reply_id>` with at least `reply_id` and `status`.

## State and demo

| Call | Answer |
|---|---|
| `GET /state` | `{as_of, days: [date], files: [SourceFile], open_replies, waiting_replies, stop_count, undetermined_count, demo: bool, demo_days: [date], demo_days_left}`; `demo_days` are all days of the example, also those not yet imported; `as_of` null: nothing imported |
| `POST /demo` | loads the SYNTHETIC example, first day and the days before it; answer as `/state` |
| `GET /source` | `{kind: "FILES"}` or `{kind: "ERP", reachable, last_run, rows_with_problems}`: last good run of the ERP pipeline (`mart.freshness`) and its rows with problems |
| `POST /source/refresh` | ERP source only (ADR-074/075): rereads the latest day already shown from `mart`, replaces its stored snapshot with `save_day`, and returns `/state` fields plus `refreshed_day` (ISO date) and `changed` (whether that day's ERP snapshot differs from the previously stored snapshot). A failed read leaves the stored morning unchanged (`503 erp_unreachable`); files or a missing ERP morning return `409`. Repeating the call is idempotent and returns `changed: false` when the snapshot is equal. Existing replies, manual counts, phone dates and settings remain. Requires `X-Followup: 1` and an allowed Origin. The current pipeline run day need not match the displayed day: the example has later days preloaded. |
| `GET /meeting?day=` | data of the meeting mode, see `MEETING_MODE.md` |
| `POST /demo/next-day` | imports the next example day |
| `POST /demo/day` `{day}` | imports the example days up to this one, in order; an earlier day changes nothing (look at it with `GET /chase?day=`); 404 `day_unknown`, 409 `demo_not_loaded` |
| `GET /demo/messages` | example messages `[{id, title, subject, body, received_at, supplier_id, attachments}]` of the present day |
| `DELETE /data` | deletes everything |

## Chase list (flow A)

| Call | Body / answer |
|---|---|
| `POST /imports/{kind}?filename=` | raw CSV or XLSX, `kind` = `needs`, `orders`, `stock`. Answer `ImportPreview`: `{kind, name, columns: [str], sample: [[str]], fields: [{name, required, column}], warehouses: {name: "USABLE"\|"INSPECTION"\|"IGNORE"}, rows, exported_at, problems: [ImportProblem]}`; `column` is the proposed or remembered mapping. Nothing is used yet |
| `POST /imports/commit` | `{as_of, files: {kind: {mapping: {field: column}, exported_at, warehouses?}}}`, `warehouses` as in the preview; answer `ChaseList`. Same day again replaces that day |
| `GET /chase?day=` | `ChaseList`, default the latest day. Since contracts 0.8.0 each item has a `recommendation` (action, latest arrival, approved suppliers, quantity to buy; since 0.9.0 also the minimum order quantity, and the supplier of every delivery) and the list has `below_safety`; `near_end` and `horizon_end` are 7 and 30 calendar days ahead (`near_days`, `horizon_days`) |
| `GET /chase/history` | `[{as_of, stop_count, undetermined_count}]` |
| `PUT /counts` | `ManualCount` without the time; answer `ChaseList` |
| `GET /counts` | `[ManualCount]` in force today |
| `DELETE /counts/{material_id}` | answer `ChaseList` |
| `POST /promises` | `{po_id, line_no, schedule_no, promised_date, quantity?, by}`, a date told by phone; answer `ChaseList` |
| `GET /settings`, `PUT /settings` | `ChaseSettings`; PUT answers with the `ChaseList` |
| `GET /chase/export?format=xlsx\|csv` | the meeting list by expected stop date, with the recommended action and the quantity to buy |

Notes: an undecided warehouse is `null` in the preview (`WAREHOUSE_UNKNOWN`); a commit without the decision answers 422 `warehouses_undecided` with the names in `details`. A commit needs all three files; a file without rows answers 422 `no_rows`, an empty orders file is accepted with `files.orders.confirm_empty: true`. Not blocking: `DELIVERY_NOT_MATCHED`, `OTHER_SHEET`, `NO_ROWS` (preview), `SAME_FILE_AS_BEFORE`, `NUMBER_DOUBTFUL`. `ImportProblem.file` is the kind, not the file name. Rows without a readable material number appear only in `problems`, so the page shows `problems` too. The example and own files never mix: 409 `demo_loaded` / `data_present`. A stop date of `null` from the backend also covers "cannot be calculated"; flow B must not word it as "no effect".

## Supplier replies (flow B)

| Call | Body / answer |
|---|---|
| `POST /replies` | `{body, subject?, received_on, supplier_id?, attachments: [name]}`; answer `Reply` |
| `GET /replies` | `[{reply_id, supplier_name, received_on, status, changed, not_mentioned, unclear, warnings, earliest_stop_date}]`, status `OPEN`, `WAITING`, `DONE` |
| `GET /replies/{id}` | `Reply`: `{reply_id, status, supplier_id, supplier_name, received_on, comparison: ReplyComparison, orders: [OpenPoLine], candidates: [{index, lines: [{po_id, line_no}]}], materials: {material_id: name}, not_calculated: [material_id]}` |
| `POST /replies/{id}/supplier` | `{supplier_id}` if it could not be recognised |
| `POST /replies/{id}/assign` | `{index, po_id, line_no}` for `not_assigned[index]`; or `{index, ignore: true}` |
| `POST /replies/{id}/lines` | `{po_id, line_no, deliveries, unit_price?}`: a person corrects or completes the reading |
| `POST /replies/{id}/decisions` | `{decisions: [{po_id, line_no, field, decision}], by}` |
| `GET /replies/{id}/draft?language=` | `SupplierDraft`; allowed at any time |
| `POST /replies/{id}/done` | `{by}`; answer `{report: InternalReport, draft: SupplierDraft\|null, changes: [{po_id, line_no, schedule_no, material_id, field, before, after}]}`. Accepted dates are added to the promise history; refused, asked and internal ones are not. `WAITING` if something was asked back or internally, is unclear, not mentioned, or an attachment is missing; else `DONE`. The draft asks about all of these. Every difference needs a decision and every sentence of `not_assigned` must be assigned or ignored first |
| | A waiting reply can be decided again; `done` then replaces the dates this reply gave before |
| `GET /replies/{id}/result` | the same body as `done`; 409 `not_done` before |
| `POST /replies/{id}/close` | a waiting reply is closed by hand; answer `Reply` |
| `GET /replies/{id}/report` | `InternalReport` |
| `GET /suppliers` | `[{supplier_id, supplier_name, open_lines}]` |

The message text is not stored: only quotes of differences, unclear words and other sentences stay (point 18).

`Difference.ordered` / `replied`: DATE is an ISO date; QUANTITY and PRICE a plain number; CURRENCY a code; SPLIT is `YYYY-MM-DD quantity` parts joined by `; `. In `changes` a split gives one DATE and one QUANTITY row per delivery. `stop_date` null: no stop in sight, unless the material is in `not_calculated`. The order values are those known today: an accepted date counts although the ERP still shows the old one. `ChaseItem.next_delivery` can come before the stop and be too small; `days_late` belongs to the delivery that ends the stop.

Unknown supplier: `supplier_id` is null, `comparison.supplier_id` is `UNKNOWN`; the text stays in the memory of the program only until `/supplier`. `old_text` comes only in the answer that reads the message.

Codes. Warnings: BANK_ACCOUNT_CHANGED, INSTRUCTION_IN_MESSAGE, SPECIFICATION_MESSAGE, TEXT_IN_QUOTED_MAIL, OLDER_MESSAGE (quote `PO / line: day`), SAME_DAY_REPLY (quote `PO / line`: another reply of the same day was accepted). Other sentences: MINIMUM_ORDER, PAYMENT_TERMS, SURCHARGE, CONDITION, PRICE, PERCENT, DATE, QUESTION, CONFIRMATION_WITHOUT_ORDER, NOT_READ. Next steps: CHECK_BANK_ACCOUNT, CHECK_SENDER, CHECK_SPECIFICATION, READ_OTHER_SENTENCES, UPDATE_ERP, ASK_INTERNAL, WAIT_FOR_SUPPLIER, SEND_REFUSAL, ASK_FOR_ATTACHMENT. Errors: top of `reply_routes.py`. `unclear` holds words of the message, no codes.

## Round 3 (contracts 0.4.0), after the walk of the two roles

| Call | Body / answer |
|---|---|
| `POST /promises` | a quantity below the open one needs `rest`: `"ERP_DATE"`, `"UNKNOWN"` or `{"promised_date"}`; without it 422 `rest_missing` with the remaining quantity in `details`. All entries of one call share a `T-` id |
| `DELETE /imports/{kind}` | takes back an uploaded file; answers `{"kinds": [...]}`, the files that are left |
| `DELETE /counts/{material_id}` | also ends a conflict: the ERP counts. `PUT /counts` ends it the other way |
| `POST /replies/{id}/answer` | material control: `{po_id, line_no, field, acceptable, note, by}`; answer `ChaseList`. The buyer still decides |
| `POST /replies/{id}/sentences` | `{index, decision: "ASK_BACK"\|"NOTED"}` for `other_sentences[index]`. PRICE, PERCENT, SURCHARGE and CANCEL need it before `done` (409 `sentence_undecided`) |
| `POST /replies/{id}/confirm` | `{lines: [{po_id, line_no}]}`: the suggested deliveries of these unclear lines are right and are arrival days |

- `Reply` and the list of replies carry `waiting_for`: any of `SUPPLIER`, `MATERIAL_CONTROL`; the list also `orders: [po_id]`.
- `stop_date` of a line is given for every line, also unchanged and not mentioned ones.
- `confirmed_on`: a line not mentioned today whose present values an earlier reply confirmed is not asked again. An older waiting reply is closed (`closed_by`: reply id) when newer replies answered all it waited for.
- `NOT_THIS_ORDER` leaves the order as it is and appears in the report.
- Stock counts: while a count and a newer export disagree, the smaller quantity counts and `count_conflicts` lists it; the state is then never BETTER or SOLVED because of the stock.
- `FILE_INCOMPLETE`: a file with less than half the rows of the day before; nothing is then called solved for another reason.
- `ended_by` is the delivery on the first day that closes without a lack; a stop that opens again later is separate. Supplier, buyer and the number of moved dates follow this delivery.
- WORSE is a larger lack, also at a stop that already began; a day that passes is no change.
- A suggested date is never given for shipment days, "about", conditions, samples or cancellations. `/lines` takes an optional `by`.
- An answered question stays in `questions`, with its answer, until the buyer decides; `waiting_for` is then without `MATERIAL_CONTROL`: it is the buyer's turn.
- A line that is decided again counts as the newest word, also after a date told by phone. A line that nobody touched keeps its place in the history.
- A new date without a quantity is for the quantity known so far; pieces without a date stay without one.
- An older reply closes only if the same question was answered: a new date does not answer a question about the price.
- An older reply that waits for an attachment or a general sentence is never closed automatically.
- Further error codes: `not_asked`, `nothing_suggested`.

## Round 4 (contracts 0.5.0), after the second walk of the buyer

- `mentioned_days` of an unclear line: days in its words whose meaning is not certain. The page asks "the message says 1/12: arrival day / not", one line at a time, beside the full words; nothing is preselected, and no form is filled in beforehand. Empty if the words contain a refusal, an impossibility or a question. The answer "arrival day" is an ordinary `POST /lines` with this day.
- After "not", the line stays unclear and the letter asks.
- REFUSE waits for the supplier like ASK_BACK (`waiting_for: ["SUPPLIER"]`): nobody has agreed yet, and the stop remains. The buyer can close the reply by hand.
- `done` gives a letter whenever something was refused, asked, is being checked internally, or was called NOT_THIS_ORDER; the letter says each of these.

Contracts 0.7.0: `ChaseList.without_stop` names the checked materials that do not stop within the horizon (meeting list).

Contracts 0.6.0, after the second walk of the material controller:

- `ChaseList.entered_dates`: the typed dates that still count, also for materials that left the list. `DELETE /promises/{call_id}` takes one call back; what was known before counts again. Answer: `ChaseList`.
- A typed date that is corrected on the same day is no further postponement (`times_*` of the item).
- `InternalQuestion.material_name` is filled.
- `POST /replies/{id}/reopen` puts a finished reply back to OPEN with its decisions; dates change only at `done`.
- `waiting_for` can also contain `ATTACHMENT`.
- Sentence code `NOT_UNDERSTOOD`: words not understood; `NOT_READ` means only too long or too much.
- An uncertain price blocks `done` with 409 `price_undecided`. It is typed with `/lines`, or asked with `/decisions` (field PRICE, ASK_BACK; any other decision gives 409 `price_not_known`). `Reply.price_asked` lists the lines asked this way.
- `/reopen` gives 409 `reply_not_done` unless the reply is finished; the old result stays readable until the next `done`.

## Mails (ADR-076, contracts 0.10.0)

Rules: `MAIL_FLOW.md`. Writes need the header `X-Followup: 1`.

- `GET /mail`: `{connected, mails}`; each row has `next`, the one step for a person, and `record` (null: not read yet).
- `POST /mail/fetch`: reads the next new mail, `{read, left}`.
- `GET /mail/{id}`; `GET /mail/{id}/drafts?ask=0:CTQ-ID,...`: drafts and the items not found. `ask` lists the items a person checked.
- `POST /mail/{id}/send`: to the local outbox; 4xx `recipient_not_allowed` if the text must not go to this person. `GET /mail/outbox`.
- `POST /mail/{id}/order`: the mail is also about an order. `POST /mail/{id}/done` with `{by}`; `by: null` opens it again.
- `/spec/config`, `/spec/cases/...`: the routes of SpecGuard for the documents of the mails.

## Goods in inspection (ADR-077, contracts 0.11.0)

`ChaseItem.lots` lists the goods in inspection with the day they are expected and whether they count. `ChaseList.waiting_release` names materials that last only if quality releases goods in time: `release_by`, and `stop_date_if_not`.

## Production trial (ADR-076)

All take `?day=` (default: the latest day) and need the ERP source (409 `erp_not_connected`).

- `GET /trial/options`: open order lines and production lines.
- `POST /trial` with one change: `{kind: "STOP", line, first_day, last_day}`, `{kind: "MORE", so_no, line_no, pieces}` or `{kind: "EARLIER", so_no, line_no, new_date}`. Answer: `late` (with `new`, `ready`, `days_late`, `days_late_before`, `new_materials`), `relieved`, `materials`, `added`, `moved_work_orders`. Nothing is stored.
- `POST /trial/meeting`: the same, and keeps the change for the meeting of that day. `GET`: `{kept}` (null: none). `DELETE`: removes it.
- Refused: `customer_order_unknown`, `line_unknown`, `date_not_earlier`, `days_not_possible`, `calendar_too_short`, `no_work_order_to_copy`.

## Copilot and case (ADR-076)

Read only; nothing is stored. ERP source needed for customer orders and other suppliers.

- `GET /assistant`: `{ai}`, whether a model is available.
- `POST /assistant/ask` `{question, material_id?, day?}`: `{read_by: AI|RULES, query, findings, candidates, topic, screen}`. A finding is `{code, values, screen}`; the page writes the sentence. Several matching names: `candidates`.
- `POST /assistant/case` `{material_id, day?}`: `{as_of, material_id, material_name, chosen_by, looks, findings (with id), important}`. Unknown material: 404 `material_unknown`.
