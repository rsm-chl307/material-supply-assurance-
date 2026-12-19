"""SPEC corpus v3: realistic multi-genre synthetic specification documents (CA-053).

Owner decisions 2026-12-19 (answers 1a-4a to docs/research/REALISTIC_SPEC_CORPUS_RESEARCH.md
§7): a buyer CTQ register defines the indicators the company cares about most; a seeded world
model holds the truth; genre renderers write that truth in many realistic forms with
individually recorded nuisances; ground truth comes from the world model, never from the
evaluator's rules. Digital PDF and XLSX only in this phase (image/OCR realism is Phase C and
needs a separate dependency approval).

Everything is SYNTHETIC and ``DRAFT_SYNTHETIC_NOT_APPROVED``.
"""

CORPUS_VERSION = "3.0.0"
STATUS = "DRAFT_SYNTHETIC_NOT_APPROVED"
DATASET_TYPE = "spec_corpus_v3"
