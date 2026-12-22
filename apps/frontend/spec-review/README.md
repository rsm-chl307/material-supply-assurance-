# spec-review: local SPEC compliance page (MVP steps 7-8)

## Use it

`scripts/run_spec_review.sh`, then open `http://localhost:8765/spec-review/`. You can upload a document, confirm
the material, review items and close the review. Data stays in git-ignored `data/processed/spec-review/`.

## Read-only demo

A static page that shows real pipeline output for SYNTHETIC documents: material confirmation, results per
CTQ, cited source with the passage highlighted, and a human review form. Style tokens follow the Owner's
website so the page can be moved there later.

```bash
cd modules/spec_compliance
uv run msa-spec v3-review-export --corpus ../../data/synthetic/spec-corpus-v3-small-3.2.0 \
    --docs V3-JB-COA-02-S02 V3-GL-CAT-01-S01 V3-CE-CAT-02-S02 V3-EN-COA-02-S02 V3-GL-QS-03-S03 V3-CE-DS-01-S01 \
    --out ../../apps/frontend/spec-review/demo-data
```

Then open `index.html` in a browser; no server or build is needed. `demo-data/` is git-ignored.

Limits: this computer only; the reviewer name is not authenticated (step 10); a closed review is not a QA
verdict; real supplier documents are refused (step 12); nothing is deployed or connected to the live website.
The website uses React and MUI, so a port is expected.
