# apps/

User-facing applications. **No application exists yet (2026-12-15).**

| Planned app | Path (reserved, not created) | Direction (from PROJECT_SCOPE.md / DECISION_LOG.md) |
|---|---|---|
| Backend API | `apps/backend/` | FastAPI (PROJECT_SCOPE.md §10.4 — "intended"; no Decision ID yet), Docker, Cloud Run `asia-east1` (A2) |
| Frontend | `apps/frontend/` | Cloudflare Pages primary, Cloud Run fallback (A2, B5 Q2); framework not yet selected |

Rules: each app keeps its own dependency file, tests, and container/deploy configuration. Apps call business modules in `modules/` and read shared contracts from `packages/`; they do not embed data-collection logic from `services/`.
