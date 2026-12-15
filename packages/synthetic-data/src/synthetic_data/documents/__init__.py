"""Synthetic SPEC / COA documents with injected defects and ground truth (ADR-006, P4-WP2).

Implements the interface brief ``docs/data/SYNTHETIC_SPEC_DOCUMENTS.md`` (v1). Everything here
is SYNTHETIC: specification limits are generator assumptions, and expected outcomes are an
independent oracle derived from how each document was built (``modules/`` is never imported).
"""

from synthetic_data.documents.build import DocumentConfigError, DocumentSet, build_document_set
from synthetic_data.documents.config import (
    DEFAULT_PRESET,
    PRESETS,
    DefectType,
    DocFormat,
    DocType,
    DocumentConfig,
)
from synthetic_data.documents.writer import DocumentsInvalidError, write_documents

__all__ = [
    "DEFAULT_PRESET",
    "PRESETS",
    "DefectType",
    "DocFormat",
    "DocType",
    "DocumentConfig",
    "DocumentConfigError",
    "DocumentSet",
    "DocumentsInvalidError",
    "build_document_set",
    "write_documents",
]
