# apps/

User-facing applications.

| Planned app | Path (reserved, not created) | Direction (from PROJECT_SCOPE.md / DECISION_LOG.md) |
|---|---|---|
| Backend API | `apps/backend/` (**skeleton exists**, CA-014) | FastAPI (ADR-023 D3), Docker, Cloud Run `asia-east1` (A2); persistence design in `apps/backend/docs/PERSISTENCE_PROPOSAL.md` (PROPOSAL, needs Owner approval) |
| Frontend | `apps/frontend/` (local design page `spec-review/`, CA-065) | Cloudflare Pages primary, Cloud Run fallback (A2, B5 Q2); framework not yet selected |

Rules: each app keeps its own dependency file, tests, and container/deploy configuration. Apps call business modules in `modules/` and read shared contracts from `packages/`; they do not embed data-collection logic from `services/`.
