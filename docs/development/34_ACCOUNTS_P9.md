# Stage 34: sign in with Google, settings per person (M4)

## 1. Status and scope

Built and tested **on this computer only** (CA-107, 2026-12-24; ADR-047, `docs/planning/ACCOUNT_LOGIN_PROPOSAL.md`). **Public since 2026-12-24 (CA-112)** at `operations-intelligence.pages.dev/specguard`: service from commit `274dd7c`, website `main` at `6ffd6ef`, Firestore `(default)` in `asia-east1` (free tier, delete protection). Saving with a real account on the public site is still to be confirmed by the Owner.

## 2. What was built

| Part | Where |
|---|---|
| ID token check, list of accounts, sign-in per workspace, whose settings apply | `apps/backend/src/msa_backend/spec_accounts.py` |
| Stores: folder and Firestore (REST, no SDK) | `apps/backend/src/msa_backend/spec_store.py` |
| Blank start, examples, export, delete everything | `spec_admin.py` (`/examples`, `/export`, `DELETE /materials`) |
| Button in the page header, account menu, blank start, dialog with Cancel / Try / Done | website `feat/specguard`: `AccountMenu.tsx`, `BlankStart.tsx`, `EditItem.tsx` |
| Three demos on the start page, one click to the results (CA-161, website `3b83fba` and `2d5ff73`, public since 2026-12-30), beside the page and on a phone above it. They were never deleted: since ADR-047 they were behind "load example materials" and a closed list. On a blank workspace a demo first loads the five example materials; it uses the prepared choice of material. | website: `Demos.tsx`, `Workspace.tsx` |

## 3. Methods and design decisions

- **Google identifies, the service decides.** Google does not keep other accounts out. The address must be on the list (`MSA_SPEC_WEB_ACCOUNT_EMAILS`) and vouched for by Google (gmail.com or a Workspace domain). At the first sign-in it is bound to `sub`; the same address with another `sub` is refused. Only hashes of both are stored. Nothing is stored about refused accounts.
- **Nonce.** The token must carry a value derived from the workspace cookie, so a copied token is useless elsewhere. PyJWT checks the signature.
- **A sign-in lasts 8 hours** and ends with the workspace. It is kept in memory: after a restart the person signs in again, the settings are still there.
- **Everybody has own settings.** A visitor's are in the temporary workspace; an account's are durable. Drafts and their files are always temporary. For an account, open name questions are kept without the quote and file name.
- **Signing out starts afresh** (Owner, 2026-12-24, CA-111). The page returns to `/specguard`; visitor settings, visitor drafts and the AI unlock of this browser are cleared. Drafts and reviews of an account are stored apart in the workspace (`setups-<account>`, `cases-<account>`): not reachable after signing out, back if the account signs in again before the workspace expires (4 hours idle). Signing in takes the visitor's drafts and reviews along, not the visitor's settings.
- **Pinned reviews.** The settings file in use is copied to the workspace, so a review keeps its settings after signing in or out.
- **AI proposals only after signing in**, within the existing limits. No further password (Owner, 2026-12-24): only listed accounts can sign in. The password of the AI version of a review is separate and unchanged. A deployment needs `live`; locally `SPEC_LIVE_USD=0.05 scripts/run_spec_web.sh 8771` (paid).
- **Trial results** hold a hash of the supplier name; the name is only counted.
- **Two modes.** With a client ID the administrator password is not used, and the service refuses to start with both. Without a client ID everything is as before (public site unchanged). On Cloud Run accounts need Firestore.
- **Header button.** Google draws the button; theme and shape follow the page (pill, on small screens a circle).

## 4. How to run and verify

```
cd apps/backend && uv run --no-sync pytest -q tests/test_spec_accounts.py
```

With a real account: put `SPEC_GOOGLE_CLIENT_ID` and `SPEC_ACCOUNT_EMAILS` in the local secrets file, then `scripts/run_spec_web.sh`. The client needs the JavaScript origins `http://localhost` and `http://localhost:<port>`.

## 5. Results and evidence

18 tests of accounts and stores (forged, expired, copied, unsigned tokens; other accounts; restart; Firestore against a fake). Browser walk at 1440 px with a test key: blank start, examples, change with Done, refused account, sign-in, sign-out. Real Google sign-in: the Owner signed in on 2026-12-24 (first attempt refused with 403, second accepted); no setting was saved in that session, so saving with a real account is still to be tried. AI proposal after a sign-in with a test key: one paid call with three invented documents, 8 items in 6 s, US$0.000745 (CA-110). Real Firestore: not run. The acceptance script passes 22 of 22 checks against a local service with and without accounts, also with the Cloud Run and Firestore settings (without reaching Firestore).

## 6. Limitations and open items

- One account. More need a privacy notice and a review.
- A single material cannot be deleted, only everything.
- The browser loads a script from Google on SpecGuard pages when accounts are on.

## 7. Handover notes: how it went live (a new deployment needs Owner approval)

1. Owner, web console only: OAuth client of type "Web application" ([guide](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid)). No command for it was found.
   Its consent screen must be "External" (Testing, with the Owner as test user); "Internal" refuses gmail.com accounts with `org_internal`. JavaScript origin of the site: `https://operations-intelligence.pages.dev`.
2. Cloud Shell: `./deploy.sh PROJECT live`, `./check.sh PROJECT live`. The new code runs without accounts, so the published website works as before.
3. Cloud Shell: `./setup_accounts.sh PROJECT` (enables Firestore, creates the `(default)` database in `asia-east1` with delete protection, gives the runtime account `roles/datastore.user`, sets the three variables), then `./check.sh PROJECT live`. It asks before changing anything and stops if another database exists: [one free database per project](https://cloud.google.com/firestore/pricing) (read 2026-12-24).
4. Publish the website **right after step 3**: with accounts on, visitors start without samples, and the older website has no button to load them. Undo of step 3: `./setup_accounts.sh PROJECT off`.
5. The Owner signs in on the site, changes a setting, signs out and in again. Only this proves access to Firestore.

`cloudbuild.yaml` uses `--update-env-vars`, so a later deployment keeps the account settings; a variable deleted from that file must be removed from the service by hand.

## 8. Commits

CA-107 and CA-109 to CA-112 on `dev/foundation`; website branch `feat/specguard`, local commits only.
