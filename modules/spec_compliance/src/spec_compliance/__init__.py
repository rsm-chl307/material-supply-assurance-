"""Spec Compliance module (PROJECT_SCOPE.md §5): deterministic unit normalization, value
parsing, rule engine and requirement approval workflow.

LLMs may propose requirements or measurements elsewhere; nothing here calls an LLM, and no
numeric pass/fail is decided outside this deterministic code.
"""

__version__ = "0.1.0"
MODULE_NAME = "msa-spec-compliance"
RULE_ENGINE_VERSION = f"spec-rules-{__version__}"
