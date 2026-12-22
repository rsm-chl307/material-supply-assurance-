# spec-review: local design of the SPEC compliance page (MVP step 9, design only)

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

Limits: upload is not connected (MVP step 8); reviews stay in the tab and change no result (step 7); the
reviewer name is not authenticated (step 10); nothing is deployed or connected to the live website.
Plain HTML / CSS / JS was chosen for design review; the website uses React and MUI, so a port is expected.
The data shape is a draft for the backend API, not a contract.
