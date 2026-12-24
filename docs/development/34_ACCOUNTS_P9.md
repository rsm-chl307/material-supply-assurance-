# Stage 34: sign in with Google, settings per person (M4)

## 1. Status and scope

Built and tested **on this computer only** (CA-107, 2026-12-24; ADR-047, `docs/planning/ACCOUNT_LOGIN_PROPOSAL.md`). Not published. Not yet tried with a real Google account: the client ID does not exist yet.

## 2. What was built

| Part | Where |
|---|---|
| ID token check, list of accounts, sign-in per workspace, whose settings apply | `apps/backend/src/msa_backend/spec_accounts.py` |
| Stores: folder and Firestore (REST, no SDK) | `apps/backend/src/msa_backend/spec_store.py` |
| Blank start, examples, export, delete everything | `spec_admin.py` (`/examples`, `/export`, `DELETE /materials`) |
| Button in the page header, account menu, blank start, dialog with Cancel / Try / Done | website `feat/specguard`: `AccountMenu.tsx`, `BlankStart.tsx`, `EditItem.tsx` |

## 3. Methods and design decisions

- **Google identifies, the service decides.** Google does not keep other accounts out. The address must be on the list (`MSA_SPEC_WEB_ACCOUNT_EMAILS`) and vouched for by Google (gmail.com or a Workspace domain). At the first sign-in it is bound to `sub`; the same address with another `sub` is refused. Only hashes of both are stored. Nothing is stored about refused accounts.
- **Nonce.** The token must carry a value derived from the workspace cookie, so a copied token is useless elsewhere. PyJWT checks the signature.
- **A sign-in lasts 8 hours** and ends with the workspace. It is kept in memory: after a restart the person signs in again, the settings are still there.
- **Everybody has own settings.** A visitor's are in the temporary workspace; an account's are durable. Drafts and their files are always temporary. For an account, open name questions are kept without the quote and file name.
- **Pinned reviews.** The settings file in use is copied to the workspace, so a review keeps its settings after signing in or out.
- **AI proposals only after signing in**, within the existing limits.
- **Trial results** hold a hash of the supplier name; the name is only counted.
- **Two modes.** With a client ID the administrator password is not used, and the service refuses to start with both. Without a client ID everything is as before (public site unchanged). On Cloud Run accounts need Firestore.
- **Header button.** Google draws the button; theme and shape follow the page (pill, on small screens a circle).

## 4. How to run and verify

```
cd apps/backend && uv run --no-sync pytest -q tests/test_spec_accounts.py
```

With a real account: put `SPEC_GOOGLE_CLIENT_ID` and `SPEC_ACCOUNT_EMAILS` in the local secrets file, then `scripts/run_spec_web.sh`. The client needs the JavaScript origins `http://localhost` and `http://localhost:<port>`.

## 5. Results and evidence

18 tests of accounts and stores (forged, expired, copied, unsigned tokens; other accounts; restart; Firestore against a fake). Browser walk at 1440 px with a test key: blank start, examples, change with Done, refused account, sign-in, sign-out. Real Firestore and Google: not run.

## 6. Limitations and open items

- One account. More need a privacy notice and a review.
- A single material cannot be deleted, only everything.
- The browser loads a script from Google on SpecGuard pages when accounts are on.

## 7. Handover notes: going live (needs Owner approval)

1. Owner, web console only: OAuth client of type "Web application" ([guide](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid)). No command for it was found.
2. Script for Cloud Shell (to write): enable the Firestore API, create the database (`gcloud firestore databases create`), give the service account access, set the variables `GOOGLE_CLIENT_ID`, `ACCOUNT_EMAILS`, `ACCOUNT_STORE=firestore:PROJECT`. The free quota applies to one database per project: check first whether one exists.
3. Existing deploy script, then the website.

## 8. Commits

CA-107 on `dev/foundation`; website branch `feat/specguard`, local commits only.
