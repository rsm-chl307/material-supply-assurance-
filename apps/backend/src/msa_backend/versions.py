"""Installed versions of the components this backend imports."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from domain_contracts import SCHEMA_VERSION

COMPONENT_DISTRIBUTIONS = ("msa-backend", "msa-domain-contracts", "fastapi", "pydantic")


def component_versions() -> dict[str, str]:
    result: dict[str, str] = {}
    for dist in COMPONENT_DISTRIBUTIONS:
        try:
            result[dist] = version(dist)
        except PackageNotFoundError:
            result[dist] = "not-installed"
    return result


def contracts_schema_version() -> str:
    return SCHEMA_VERSION
