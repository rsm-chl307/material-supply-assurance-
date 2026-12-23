# Website integration inventory (SPEC feature)

**Date:** 2026-12-22. **Method:** read-only. The website repository was not changed.
**Purpose:** facts needed to add the SPEC review feature (`PROJECT_SCOPE.md` §5.4, steps 9–11) to the
Owner's website after the Owner confirms the local version.

## 1. Verified facts

| Topic | Finding | Checked in |
|---|---|---|
| Repository | `/workspace/SupplyChain_Control_Tower_DataCo`; `origin/main` is `2ffe1d5` (2026-12-21) | `git ls-remote` |
| Local folder | on `43015f6`, five commits behind `origin/main`, with 36 modified files and more untracked ones | `git status` |
| Other work copies | the released portal was built in `/tmp/operations-portal-redesign` (clean); `/tmp/control-tower-ui-release` holds 10 uncommitted changes, including a new `PlatformPage.tsx` | `git worktree list` |
| Public sites | `operations-intelligence.pages.dev` (portal) and `supplychain-control-tower-dataco.pages.dev` serve different front-end builds and report the same API commit `6d5b25c` | HTTP |
| Portal | three products: Supply Chain Control Tower (available), **SpecGuard** (material specification compliance, "In Development") and Material Risk Monitor ("In Development") | `web.zh-TW.json` on `origin/main` |
| Front end | React 19, TypeScript, Vite, MUI 9, react-query, i18next (zh-TW / en), Cloudflare Pages | `web/package.json` |
| API path | browser → `/api/*` on the same address → Pages Function → Cloud Run | `web/functions/api/[[path]].ts` |
| Back end | FastAPI, Python 3.12, Cloud Run `control-tower-api`, asia-east1, 1 vCPU, 2 GiB, 0–1 instances, 300 s timeout | `api/cloudbuild.yaml` |
| Release | a push to `main` that touches the API paths deploys the API automatically | website docs |
| Login | none. An anonymous signed session cookie (4 h), a CSRF header and an Origin check | `api/` |
| Storage | none. Sessions, uploads and jobs live in memory and are lost on a restart | `api/` |
| Paid AI | real provider switched off | `api/cloudbuild.yaml` |

SpecGuard is therefore the reserved place for our feature.

## 2. What has to change before a merge

| # | Issue | Consequence | Proposed handling |
|---|---|---|---|
| 1 | No user accounts | a reviewer name is only typed in; the second-person check cannot be trusted | step 10 before any real use |
| 2 | No permanent storage | files and review history in our local store would disappear on a restart | database plus object storage; needs Owner approval (cost, gate) |
| 3 | Our routes are `/spec/...`, loopback only | not reachable through the site | mount under `/api/spec/...` with the site's session, CSRF and Origin checks |
| 4 | Our page is plain HTML / JavaScript | does not match the site | port to React / MUI with both languages; keep the wording and states |
| 5 | Our packages live in another repository | the site's image cannot install them | separate Cloud Run service for SPEC (recommended) or versioned wheels |
| 6 | One instance with 2 GiB | reading a large PDF could slow down the planning tool | another reason for a separate service |
| 7 | A push to `main` deploys | an unfinished merge would go live | feature branch; Owner approves the merge |
| 8 | Local folder differs from `origin/main` | work could start from the wrong version or overwrite drafts | start from a fresh copy of `origin/main`; the Owner decides about the drafts |
| 9 | The website's approved scope has no SPEC function | its own rules forbid adding one | record an Owner decision in that repository first |

## 3. Portal wording to check

The portal says that SpecGuard uses "RAG document retrieval". The current SPEC version locates values
with rules; vector retrieval was measured (CA-063) but is not used for the verdict. Adjust the wording,
or the scope, before SpecGuard is marked as available.

## 4. Not verified

- Cloudflare and Google Cloud console settings, cost and quotas (no access used).
- Which Pages project builds from which branch. Inferred only from the differing builds.
- Whether the uncommitted drafts are still wanted.

## 5. Update 2026-12-23 (CA-077)

Built locally on the website branch `feat/specguard` (from `2ffe1d5`) with a separate SPEC service: issues 3, 4, 5 and 6 are handled, and the portal wording of section 3 is corrected. Issue 2 is avoided for the demo by temporary workspaces. Open: 1 (accounts), 7 (publishing needs approval). See `docs/development/28_SPEC_WEB_P9.md`.
