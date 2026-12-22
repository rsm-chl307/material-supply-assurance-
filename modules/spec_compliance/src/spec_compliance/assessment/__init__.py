"""SPEC MVP step 6: extracted CTQ values wired to the deterministic rule engine (ADR-034).

Everything here is deterministic and calls no LLM. A value reaches the rule engine only when
the extraction is unambiguous (``STATED``), plausible and expressible in the shared contract;
everything else is withheld and reported as NEEDS_REVIEW or UNKNOWN, never as PASS.
"""

ASSESSMENT_VERSION = "spec-assessment-0.1.1"
