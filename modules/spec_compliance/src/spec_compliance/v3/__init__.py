"""SPEC corpus v3 Phase D: CTQ-targeted extraction baseline (ADR-032, ADR-033).

Deterministic and rule-based: no LLM, no OCR engine, no network. Given a document and the
buyer CTQ register, it reports for every applicable CTQ whether a value is stated, not
stated, delegated to another document, conflicting, an unfilled placeholder, or unreadable
(``NEEDS_REVIEW``); for stated values it returns the parsed requirement and citations (page or
cell, section path, anchor label, quoted text span and the reference chain that led there).

Module-local and versioned: these shapes are not shared contracts (a section field on the
shared ``EvidenceRef`` needs Owner contract review, ADR-032). Everything evaluated with this
code is SYNTHETIC and ``DRAFT_SYNTHETIC_NOT_APPROVED``; QA keeps final authority.
"""

V3_EXTRACTOR_VERSION = "spec-v3-extract-0.12.0"
