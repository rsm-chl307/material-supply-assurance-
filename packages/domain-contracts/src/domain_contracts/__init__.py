"""Core business data contracts for the Material Supply Assurance Platform.

Pydantic v2 models are the source of truth (ADR-018). Every persisted record carries
``Provenance`` (UNVERIFIED / REAL_OBSERVED / PUBLIC_PROXY / SYNTHETIC).
"""

from domain_contracts.base import SCHEMA_VERSION, ContractModel, Quantity, Record, Unit
from domain_contracts.provenance import DataOrigin, FieldLineage, Provenance

__all__ = [
    "SCHEMA_VERSION",
    "ContractModel",
    "DataOrigin",
    "FieldLineage",
    "Provenance",
    "Quantity",
    "Record",
    "Unit",
]
