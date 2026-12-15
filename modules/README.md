# modules/

Product business capabilities (PROJECT_SCOPE.md §1.2). **No module code exists yet (2026-12-15).** Sub-directories will be created when each module's implementation is authorized.

| Module | Path (reserved, not created) | Scope reference |
|---|---|---|
| Spec Compliance | `modules/spec_compliance/` | PROJECT_SCOPE.md §5 |
| ETA Prediction | `modules/eta_prediction/` | §6 |
| Event Intelligence | `modules/event_intelligence/` | §8 |
| Shortage Risk | `modules/shortage_risk/` | §7 |
| Action Recommendation | `modules/action_recommendation/` | §9 |

Rules:

- Modules contain deterministic domain logic (rules, ETA calculations, Monte Carlo, shortage calculations) and module-level workflows. They do **not** fetch data from external logistics providers — that is `services/logistics-collector`.
- Cross-module data shapes come from `packages/`; a module must not import another module's internal code without a documented interface.
- Final directory names may change when the first module is implemented; record the change in AGENTS.md §12.
