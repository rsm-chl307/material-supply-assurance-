# Proposal: material setup by an administrator (SpecGuard)

- **Status:** APPROVED on 2026-12-24 (ADR-046): stages M1 to M3 locally, sixth material backsheet. M1 and M2 are done (`docs/development/33_MATERIAL_SETTINGS_P3.md`); M3 was tried on real sheets (`docs/validation/SPEC_MATERIAL_SETUP_BACKSHEET_M3.md`): setup works, reading does not yet. M4: ADR-047, stage 34.
- **Source:** Owner request of 2026-12-24. The administrator is not an engineer and does not know the system; the work should feel like filling in settings; everything that can run in the background does; few example documents must be enough.

## 1. What the administrator does

| Step | On the page | In the background |
|---|---|---|
| 1 Material | Types the name, for example "backsheet". Drops in what exists: the company specification, a supplier document, or nothing | Reads the files; the AI lists likely items, units and names, each with its source |
| 2 Requirements | One line per item in plain words: "Thickness: at least [ ] mm". Keeps, removes or adds lines; types the limits | Chooses the comparison type; checks units, contradictory limits and implausible numbers |
| 3 Names | One question per name: "Does 'overall thickness' mean Thickness?" Yes / No / Not sure, with the sentence it comes from | Finds clashes with other items; never adds a name by itself |
| 4 Check and switch on | Sees up to five sample readings and answers right / wrong; presses "Start trial" | Generates test layouts, runs the regression of all materials, stores a version |

Not shown: register, alias, regular expression, JSON, comparator, threshold.

**Limits are typed by a person.** If a company specification was uploaded, the value is offered with its source and must be confirmed. The AI never proposes a limit from its own knowledge.

## 2. With few or no examples

1. **Zero documents is allowed.** The AI proposes names from general knowledge, marked "no source yet".
2. **Trial mode.** Every new material starts in it: each value, also one the rules read, needs a person's confirmation. Nothing can become PASS by itself.
3. **Names are learned in use.** When a reviewer accepts an AI value, the wording in the document becomes a question in the administrator's inbox ("Is this another name for Thickness?"). One Yes, and the rules know it next time.
4. **Leaving trial mode** is offered, never automatic: at least 10 documents from at least 3 suppliers reviewed, no wrong value among the last 50 read by the rules, every critical item read at least 5 times. These numbers are PROVISIONAL. Zero errors in 50 only shows an error rate below about 6 % (95 % confidence), so this is a floor, not a proof.

## 3. Safeguards

- Two roles: administrator (settings) and reviewer (documents). Password for the demo; personal accounts before real use.
- Every change is a new version with who, when and why; a finished review keeps the version it used; one click returns to the version before.
- A name that belongs to two items is blocked until the administrator chooses.
- A change of a name or a limit reruns the stored tests; a worse result blocks switching on.
- Text sent to the AI: only the uploaded setup documents, after consent. Budget and kill switch as in ADR-043.

## 4. What must be built

| Part | Now | Needed |
|---|---|---|
| Items, names, limits | one JSON file, the same for all | tables with versions; existing draft / approval tables (migration 0004) may be reused |
| Material list | fixed list of five in `domain_contracts` (`MaterialFamily`) | open list: contract change with all consumers |
| Units | 18 units can be read | a unit outside the list is reported at step 2 and needs an engineer |
| Plausible ranges | JSON file | proposed from the limit, very wide, only sends a value to a person |
| Storage on the website | temporary workspaces | durable database; for the public site a cost and deployment decision |
| Inbox of names | - | new |

## 5. Stages

| Stage | Content | Agent time (estimate) | Paid |
|---|---|---|---|
| M1 | tables, versions, open material list, settings page for the five existing materials (local) | 3 to 4 h | no |
| M2 | setup in four steps, AI proposals, name questions, trial mode, inbox | 3 to 4 h | about US$0.05 |
| M3 | trial with a sixth material: backsheet; setup time, questions asked, accuracy | 1 to 2 h | about US$0.10 |
| M4 | public site: database, accounts | after M3 | separate decision |

The estimate is scaled from earlier stages and excludes waiting for the Owner. Costs are guesses from US$0.0011 per document (CA-083); a cap is asked for before each stage.

## 6. Acceptance

- A person who does not know the system finishes a new material without help, in at most 30 minutes, from one or no document.
- Trial mode: 0 PASS without a person. The five existing materials: results unchanged.
- M3 reports accuracy with the first names only, and again after 10 reviewed documents, on documents not used for the setup.

## 7. Decisions for the Owner

1. Stages M1 to M3 locally (recommended), or M1 only.
2. Sixth material: backsheet (recommended), or another one.
3. Limits only by a person (recommended), or also as AI suggestions.
