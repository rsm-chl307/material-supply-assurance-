"""The deployment files of the SPEC website agree with the code; offline."""

from __future__ import annotations

import re
from pathlib import Path

from msa_backend.spec_ai import AiSettings
from msa_backend.spec_web import WebSettings

HERE = Path(__file__).parents[1] / "deploy/spec_web"
BUILD = (HERE / "cloudbuild.yaml").read_text("utf-8")
DOCKER = (HERE / "Dockerfile").read_text("utf-8")
KNOWN = {f"MSA_SPEC_WEB_{n.upper()}" for n in WebSettings.model_fields} | {
    f"MSA_SPEC_AI_{n.upper()}" for n in AiSettings.model_fields
}


def test_every_setting_exists_in_the_code() -> None:
    used = set(re.findall(r"\b(MSA_SPEC_\w+)=", BUILD + DOCKER))
    assert len(used) >= 9
    assert used <= KNOWN


def test_secrets_are_named_never_written() -> None:
    (secrets,) = re.findall(r"--set-secrets=(\S+)", BUILD)
    names = {pair.split("=")[0] for pair in secrets.split(",")}
    assert names == {
        "MSA_SPEC_WEB_PROXY_KEY",
        "MSA_SPEC_AI_PASSWORD_SALT_HEX",
        "MSA_SPEC_AI_PASSWORD_SCRYPT_HEX",
    }
    (plain,) = re.findall(r"--set-env-vars=(\S+)", BUILD)
    assert not any(n in plain for n in names)
    assert not re.search(r"[0-9a-f]{32}|sk-", BUILD + DOCKER)


def test_no_paid_call_and_one_small_instance() -> None:
    settings = "".join(line for line in BUILD.splitlines() if not line.strip().startswith("#"))
    assert "OPENAI_API_KEY" not in settings
    assert "MSA_LLM_KILL_SWITCH=1" in DOCKER
    for flag in ("--max-instances=1", "--min-instances=0", "--cpu-throttling", "--memory=2Gi"):
        assert f"- {flag}\n" in BUILD


def test_all_local_packages_are_staged() -> None:
    stage = (HERE / "stage.sh").read_text("utf-8")
    project = (HERE.parents[1] / "pyproject.toml").read_text("utf-8")
    runtime = project.split("[dependency-groups]")[0]
    paths = dict(re.findall(r'^(msa-[\w-]+) = \{ path = "../../([^"]+)"', project, re.M))
    for name in set(re.findall(r'"(msa-[\w-]+)"', runtime)) - {"msa-backend"}:
        assert paths[name] in stage, name
