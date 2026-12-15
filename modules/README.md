# modules/

Product business capabilities (PROJECT_SCOPE.md §1.2). Sub-directories are created when each module's implementation is authorized. Status 2026-12-15: `eta_prediction`, `shortage_risk` and `spec_compliance` (rule engine part) implemented (offline, synthetic evaluation).

| Module | Path | Scope reference |
|---|---|---|
| Spec Compliance | `modules/spec_compliance/` — **rule engine implemented** | PROJECT_SCOPE.md §5 |
| ETA Prediction | `modules/eta_prediction/` — **implemented** | §6 |
| Event Intelligence | `modules/event_intelligence/` | §8 |
| Shortage Risk | `modules/shortage_risk/` — **implemented** | §7 |
| Action Recommendation | `modules/action_recommendation/` | §9 |

Rules:

- Modules contain deterministic domain logic (rules, ETA calculations, Monte Carlo, shortage calculations) and module-level workflows. They do **not** fetch data from external logistics providers — that is `services/logistics-collector`.
- Cross-module data shapes come from `packages/`; a module must not import another module's internal code without a documented interface.
- Final directory names may change when the first module is implemented; record the change in AGENTS.md §12.
