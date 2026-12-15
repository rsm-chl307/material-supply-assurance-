from __future__ import annotations

import pytest
from pydantic import ValidationError

from conftest import FAKE_DB_URL, SECRET_PASSWORD
from msa_backend.settings import Environment, Settings, mask_database_url, parse_kill_switch


@pytest.mark.parametrize("raw", [None, "", "  ", "1", "true", "ON", "yes", "garbage", "2", "-1"])
def test_kill_switch_fail_closed(raw: str | None) -> None:
    assert parse_kill_switch(raw) is True


@pytest.mark.parametrize("raw", ["0", "false", "FALSE", " off ", "no"])
def test_kill_switch_explicit_off(raw: str) -> None:
    assert parse_kill_switch(raw) is False


def test_kill_switch_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Settings().llm_kill_switch_active is True  # unset -> ON
    monkeypatch.setenv("MSA_LLM_KILL_SWITCH", "garbage")
    assert Settings().llm_kill_switch_active is True
    monkeypatch.setenv("MSA_LLM_KILL_SWITCH", "0")
    assert Settings().llm_kill_switch_active is False
    monkeypatch.setenv("MSA_LLM_KILL_SWITCH", "1")
    assert Settings().llm_kill_switch_active is True


def test_defaults() -> None:
    s = Settings()
    assert s.env is Environment.DEV
    assert s.four_eyes is True
    assert s.database_url is None
    assert s.database_configured is False


def test_env_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MSA_ENV", "demo")
    monkeypatch.setenv("MSA_FOUR_EYES", "false")
    monkeypatch.setenv("MSA_DATABASE_URL", FAKE_DB_URL)
    s = Settings()
    assert s.env is Environment.DEMO
    assert s.four_eyes is False
    assert s.database_configured is True


def test_empty_database_url_is_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MSA_DATABASE_URL", "")
    assert Settings().database_url is None


def test_invalid_env_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MSA_ENV", "prod")
    with pytest.raises(ValidationError):
        Settings()


def test_invalid_four_eyes_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MSA_FOUR_EYES", "maybe")
    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.parametrize("env", ["dev", "test"])
def test_four_eyes_off_only_in_demo(monkeypatch: pytest.MonkeyPatch, env: str) -> None:
    monkeypatch.setenv("MSA_ENV", env)
    monkeypatch.setenv("MSA_FOUR_EYES", "false")
    with pytest.raises(ValidationError, match="ADR-021"):
        Settings()


def test_invalid_log_level_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MSA_LOG_LEVEL", "LOUD")
    with pytest.raises(ValidationError):
        Settings()


def test_invalid_timeout_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MSA_DB_CONNECT_TIMEOUT_S", "0")
    with pytest.raises(ValidationError):
        Settings()


def test_non_postgres_url_rejected_without_leaking_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MSA_DATABASE_URL", f"mysql://u:{SECRET_PASSWORD}@h/db")
    with pytest.raises(ValidationError) as info:
        Settings()
    assert SECRET_PASSWORD not in str(info.value)
    assert SECRET_PASSWORD not in repr(info.value)


def test_settings_repr_hides_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MSA_DATABASE_URL", FAKE_DB_URL)
    s = Settings()
    assert SECRET_PASSWORD not in repr(s)
    assert SECRET_PASSWORD not in str(s)
    assert SECRET_PASSWORD not in s.model_dump_json()


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            "postgresql://msa_app:pw@localhost:5432/msa_dev",
            "postgresql://msa_app:***@localhost:5432/msa_dev",
        ),
        ("postgresql://msa_app@localhost/msa_dev", "postgresql://msa_app@localhost/msa_dev"),
        ("postgresql://localhost/msa_dev", "postgresql://localhost/msa_dev"),
        (
            "postgresql://:pw@localhost/db?sslmode=require",
            "postgresql://:***@localhost/db?sslmode=require",
        ),
        ("postgresql://u:p%40ss@h:99999/db", "<unparseable>"),
        (None, None),
    ],
)
def test_mask_database_url(url: str | None, expected: str | None) -> None:
    assert mask_database_url(url) == expected


def test_masked_url_property(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MSA_DATABASE_URL", FAKE_DB_URL)
    masked = Settings().masked_database_url
    assert masked is not None
    assert SECRET_PASSWORD not in masked
    assert ":***@db.invalid:5432" in masked
