"""Application settings, loaded from environment variables (names in ``.env.example``).

Secrets are held as ``SecretStr`` and never logged or returned; use :func:`mask_database_url`
for any human-readable form of the database URL.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Self
from urllib.parse import urlsplit, urlunsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

KILL_SWITCH_ENV = "MSA_LLM_KILL_SWITCH"

# Only an explicit, recognised "off" value disables the kill switch. Anything else -- unset,
# empty, unknown, garbage -- counts as ON (fail-closed, same semantics as packages/llm-gateway).
_KILL_SWITCH_OFF = frozenset({"0", "false", "no", "off"})

_ALLOWED_DB_SCHEMES = frozenset({"postgresql", "postgres", "postgresql+psycopg"})


class Environment(StrEnum):
    DEV = "dev"
    TEST = "test"
    DEMO = "demo"


def parse_kill_switch(raw: str | None) -> bool:
    """Return True when the live-LLM kill switch is ON. Fail-closed."""
    if raw is None:
        return True
    return raw.strip().lower() not in _KILL_SWITCH_OFF


def mask_database_url(url: str | None) -> str | None:
    """Return the URL with any password replaced by ``***``; never echoes an unparseable URL."""
    if url is None:
        return None
    try:
        parts = urlsplit(url)
        host = parts.hostname
        port = parts.port
    except ValueError:
        return "<unparseable>"
    if parts.username is None and parts.password is None:
        return urlunsplit(parts)
    userinfo = parts.username or ""
    if parts.password is not None:
        userinfo += ":***"
    netloc = f"{userinfo}@{host or ''}"
    if port is not None:
        netloc += f":{port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


class Settings(BaseSettings):
    """Backend settings. Every field maps to an ``MSA_*`` environment variable."""

    model_config = SettingsConfigDict(
        env_prefix="MSA_",
        case_sensitive=False,
        extra="ignore",
        hide_input_in_errors=True,
        frozen=True,
    )

    env: Environment = Environment.DEV
    database_url: SecretStr | None = None
    # Kept raw on purpose: parsing must never fail, so garbage cannot crash startup or turn the
    # switch off. Interpret it only through ``llm_kill_switch_active``.
    llm_kill_switch: str | None = None
    four_eyes: bool = True
    db_connect_timeout_s: float = Field(default=2.0, gt=0, le=10)
    log_level: str = "INFO"
    # Local SPEC review (MVP steps 7-8). Off unless both the data directory and register are set.
    spec_data_dir: Path | None = None
    spec_register: Path | None = None
    spec_page_dir: Path | None = None

    @field_validator("database_url", mode="before")
    @classmethod
    def _empty_url_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("database_url")
    @classmethod
    def _check_scheme(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        scheme = value.get_secret_value().split("://", 1)[0].lower()
        if scheme not in _ALLOWED_DB_SCHEMES:
            raise ValueError("MSA_DATABASE_URL must be a PostgreSQL URL (postgresql://...)")
        return value

    @field_validator("log_level")
    @classmethod
    def _check_log_level(cls, value: str) -> str:
        level = value.strip().upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("MSA_LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR or CRITICAL")
        return level

    @model_validator(mode="after")
    def _four_eyes_only_off_in_demo(self) -> Self:
        # ADR-021: only the single-operator demo profile may turn four-eyes approval off.
        if not self.four_eyes and self.env is not Environment.DEMO:
            raise ValueError("MSA_FOUR_EYES=false is allowed only when MSA_ENV=demo (ADR-021)")
        return self

    @property
    def llm_kill_switch_active(self) -> bool:
        return parse_kill_switch(self.llm_kill_switch)

    @property
    def database_configured(self) -> bool:
        return self.database_url is not None

    @property
    def masked_database_url(self) -> str | None:
        if self.database_url is None:
            return None
        return mask_database_url(self.database_url.get_secret_value())
