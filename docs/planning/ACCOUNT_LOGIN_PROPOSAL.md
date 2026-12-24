# Proposal: sign-in with Google and saved settings (SpecGuard, stage M4)

- **Status:** APPROVED for local development on 2026-12-24 (ADR-047), with the button for the examples. Built locally in CA-107 (`docs/development/34_ACCOUNTS_P9.md`). Going live is a separate decision.
- **Owner request:** after signing in, the site remembers the materials and limits. Without signing in, every visit starts blank. Only the Owner can register. Free of extra cost if possible.

## 1. Behaviour

| | Not signed in | Signed in (Owner only) |
|---|---|---|
| Materials and limits | blank; entered by the visitor, or one click loads the example materials | the saved ones, with their versions |
| Kept | in the temporary workspace, deleted after 4 hours without use | durable |
| Uploaded documents | deleted after 4 hours | the same: documents are not stored |
| AI proposals | no | yes, within the present limits |
| Another Google account | - | refused; nothing about it is stored |

The administrator password disappears; signing in replaces it.

## 2. What must be built

| Part | Work |
|---|---|
| Google sign-in | button on the page; the service verifies signature, `aud`, `iss` and `exp` of the ID token |
| One allowed account | the service compares the verified address at the first sign-in and then keeps `sub`, the only identifier Google recommends. The address is a setting of the service, never in the repository |
| Own session | secure cookie, sign-out, expiry; existing CSRF and origin checks stay |
| Settings per user | today one set for the whole service: every workspace needs its own set. The version logic of M1 stays, with another store behind it |
| Durable store | Firestore: materials with versions, trial progress, open questions. No documents and no quotes from them |
| Blank start | visitors begin without materials; "load examples" fills in the five existing ones |
| Data rights | export and "delete all my settings" |
| Tests | other account refused, forged and expired tokens, no access to another user's settings, restart keeps the data |

## 3. Resources and cost

| Resource | Free limit | Need of one user |
|---|---|---|
| Sign in with Google | the setup guide states no charge or billing requirement ([guide](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid)) | a client ID |
| Firestore | 1 GiB; 50,000 reads, 20,000 writes, 20,000 deletes a day per project ([free tier](https://docs.cloud.google.com/free/docs/free-cloud-features)) | well below 1 MB and a few hundred operations a day (estimate) |
| Cloud Run, Cloudflare Pages | as now (stage 30 §6) | no new service |

Pages read on 2026-12-24. **No extra cost is expected.** The project already has billing switched on, so exceeding a free limit would cost money instead of stopping. Google can change the free limits with 30 days' notice. The free limit applies to one database per project ([quotas](https://docs.cloud.google.com/firestore/quotas)). VERIFY before creating it: whether the project already has one.

Alternatives: PostgreSQL on Cloud SQL runs all the time and costs a fixed amount every month. A file in Cloud Storage is simple, but the free limit covers US regions only and the service runs in Taiwan (a few cents at most).

An app that only asks for name, address and profile needs no list of test users, and its sign-ins do not expire after 7 days ([Google help](https://support.google.com/cloud/answer/15549945)). So Google does not keep others out: the refusal must be in our service.

## 4. Who does what

1. Agent: build and test locally with a fake Google key and a local store.
2. Owner, Google Cloud console: create the OAuth client ID and the Firestore database (new database: Owner approval).
3. Owner, Cloud Shell: deploy the new service version.
4. Agent, after approval: publish the website and run the acceptance checks.

M1 and M2 took the agent about one hour each; this is of similar size.

## 5. Limits

- One account. More users would need a privacy notice, terms, support for deletion and a review of the data location.
- The cloud service must not hold real company specifications while this is a demonstration.

## 6. Decisions for the Owner

1. Build it as described (recommended), or keep the password.
2. Visitors: blank with a button for the examples (recommended), or strictly blank. Without examples a visitor without documents cannot see what the product does.
