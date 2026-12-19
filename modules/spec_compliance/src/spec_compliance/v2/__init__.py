"""Synthetic SPEC v2 parsing, structured interpretation, evaluation and COA benchmark.

Module-local and versioned (Owner decision 2026-12-19, option 1A): the structured control-plan
shapes here are *not* shared contracts yet. Numeric and categorical rows reuse the shared
``SpecRequirement`` / ``SpecMeasurement`` / ``ComplianceCheck`` contracts and the existing
deterministic rule engine. Nothing here calls an LLM. Everything evaluated with this code is
SYNTHETIC and ``DRAFT_SYNTHETIC_NOT_APPROVED``; QA keeps final authority.
"""

V2_ENGINE_VERSION = "spec-v2-0.1.0"
