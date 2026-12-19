# 26 — SPEC corpus v3: CTQ register, public document benchmark, realistic corpus

## 1. Status and scope

- **Source:** Owner answers 1a–4a and 5 (2026-12-19) to `docs/research/REALISTIC_SPEC_CORPUS_RESEARCH.md` §7 (CA-052); plan P3 Spec Compliance.
- **Decisions applied:** 1a CTQ register defines "what the company cares most about" (target-list extraction); 2a nine genres, 1–60 pages, `small` (~135 documents) first, `standard` (~600) after validation; 3a scan/OCR realism approved in principle, exact packages and licences to be listed before installation (Phase C, not started); 4a keep public PDFs locally, git-ignored, with a committed ledger; 5 NY DPS document not needed, other relevant documents found instead.
- **Phase status:** A (CTQ register) done — CA-053. E (Public Document Benchmark, storage + ledger) done — CA-053. B (world model, genre renderers, nuisances, truth, `small` preset) next. C gated on a package/licence list. D after B.
- Everything is `SYNTHETIC` / `DRAFT_SYNTHETIC_NOT_APPROVED` except the public documents, which are `PUBLIC_PROXY`. Nothing is expert-reviewed.

## 2. What was built

| Item | Path | Notes |
|---|---|---|
| CTQ register data | `packages/synthetic-data/src/synthetic_data/spec_v3/ctq_register.json` | 5 families, 58 CTQs (12/12/12/10/12), version 3.0.0 |
| Loader / validator | `packages/synthetic-data/src/synthetic_data/spec_v3/ctq.py` | `load_register`, `validate_register` (fail closed) |
| Package marker | `packages/synthetic-data/src/synthetic_data/spec_v3/__init__.py` | `CORPUS_VERSION = "3.0.0"` |
| Public document ledger | `docs/data/public_spec_document_ledger.json` | 22 documents, sha256, URL, access date, genre, text layer, terms, observed nuisances |
| Local benchmark copy | `data/public/spec_documents/` (git-ignored) | `PDB-*.pdf` plus `ledger.json`; never committed |
| Tests | `packages/synthetic-data/tests/test_spec_v3_ctq.py` | 6 tests |

Each CTQ carries: id (`GL.TRANSMITTANCE`), English and Chinese aliases (the names real documents use), criticality (CRITICAL / MAJOR / MINOR), kind and comparator (MIN, MAX, RANGE, NOMINAL_TOL, CATEGORICAL, ATTESTATION), canonical unit, the synthetic buyer requirement, per-variant overrides or `null` = not applicable (AR durability does not apply to rear glass), a plausible supplier range for generating values, required context (band, condition, state, method), expected evidence type (COA, IQC, TYPE_TEST, CERT, MILL_CERT, DRAWING) and a public anchor pointing to ledger ids.

## 3. Methods and design decisions

- **Register as authored data, not code.** The CTQ list is what QA would own and review; JSON keeps it diffable and reviewable without reading Python.
- **Strings for numbers.** Limits keep their authored precision ("91.5", "1.0E15"); `Decimal` is used only for checks.
- **Fail-closed validation.** Status must stay draft, evidence class SYNTHETIC, ids unique and prefixed, every family has a CRITICAL CTQ, every applicable variant requirement fits its comparator. A broken register cannot produce a corpus.
- **Public anchors, not public values.** Anchors record which public document motivated a plausible range; the buyer limits themselves are assumptions. Tests check every anchor resolves to a ledger id.
- **Ledger in `docs/data/`, files in `data/public/`.** The ledger (URLs, hashes, terms) is metadata and safe to commit; the PDFs have unverified reuse rights (BHEL carries a confidentiality notice) and stay local.
- **Aluminium proxies.** No public frame specification with real limits was found; MIL-A-8625F (anodic coating, public release), the Hydro EN AW-6063 datasheet and utility aluminium standards serve as structural and range proxies and are labelled `ALUMINUM_FRAME_PROXY` / `ALUMINUM_PROXY`.

## 4. How to run and verify

```bash
cd packages/synthetic-data
uv run pytest -q tests/test_spec_v3_ctq.py
uv run python -c "from synthetic_data.spec_v3.ctq import load_register; print(load_register().count)"
scripts/check_all.sh   # from the repository root
```

Rebuilding the local benchmark copy: download each ledger URL into an isolated directory, verify the sha256 against the ledger, and copy it to `data/public/spec_documents/<document_id>.pdf`.

## 5. Results and evidence

- Register: 58 CTQs, all validated (SYNTHETIC).
- Public Document Benchmark: 22 PDFs, 1–69 pages; text layer FULL 18, PARTIAL 3, NONE 1 (Jolywood catalogue needs OCR). Languages: English 19, Chinese+English 2, Traditional Chinese 1. Evidence: `PUBLIC_PROXY`, agent-annotated.

## 6. Limitations and open items

- Buyer limits are assumptions, not QA-approved; anchors come from supplier claims and tender texts, not standards (standard full texts are paywalled).
- The ledger's terms field mostly reads "unverified"; the documents are for local structural analysis only.
- Observed-nuisance tags are one agent's reading, not a second-annotator or expert review.
- Phase B–D not yet built.

## 7. Handover notes

- Change the register only through `ctq_register.json`, then run the tests; the B generator will draw from it.
- Keep `data/public/spec_documents/` out of Git; public documents must never enter `msa_dev` (synthetic-only).
- Phase C needs the Owner to approve an exact package and licence list before anything is installed.

## 8. Commits

- CA-053 (Phase A + E): this commit.
