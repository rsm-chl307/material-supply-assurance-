"""The deployment files of the SPEC website agree with the code; offline."""

from __future__ import annotations

import re
import shutil
import subprocess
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
    (plain,) = re.findall(r"--update-env-vars=(\S+)", BUILD)
    assert not any(n in plain for n in names)
    assert not re.search(r"[0-9a-f]{32}|sk-", BUILD + DOCKER)


def test_paid_calls_need_a_deliberate_word_and_one_small_instance() -> None:
    settings = "".join(line for line in BUILD.splitlines() if not line.strip().startswith("#"))
    assert "OPENAI_API_KEY" not in settings
    assert "_KILL_SWITCH: '1'" in BUILD and "_LIVE_SECRETS: ''" in BUILD
    assert "MSA_LLM_KILL_SWITCH=1" in DOCKER
    for flag in ("--max-instances=1", "--min-instances=0", "--cpu-throttling", "--memory=2Gi"):
        assert f"- {flag}\n" in BUILD


def _deploy(tmp_path: Path, *args: str) -> tuple[int, str]:
    """Run deploy.sh with a stand-in for gcloud that only writes down its arguments."""
    for name in ("deploy.sh", "cloudbuild.yaml"):
        shutil.copy(HERE / name, tmp_path / name)
    (tmp_path / "context").mkdir()
    (tmp_path / "context/COMMIT").write_text("abc")
    log = tmp_path / "log"
    fake = tmp_path / "gcloud"
    fake.write_text(f'#!/bin/sh\necho "$@" >> {log}\n')
    fake.chmod(0o755)
    env = {"PATH": f"{tmp_path}:/usr/bin:/bin"}
    done = subprocess.run(["bash", str(tmp_path / "deploy.sh"), *args], env=env, check=False)
    return done.returncode, log.read_text() if log.exists() else ""


def test_live_is_switched_on_only_by_the_word_live(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "c").mkdir()
    code, log = _deploy(tmp_path / "a", "p")
    assert code == 0 and "--substitutions=^|^_COMMIT=abc|_AI_DESIGN=fields|_KILL_SWITCH=1\n" in log
    code, log = _deploy(tmp_path / "b", "p", "live")
    assert code == 0 and "|_KILL_SWITCH=0|_LIVE_SECRETS=,OPENAI_API_KEY=spec-web-openai-key" in log
    assert _deploy(tmp_path / "c", "p", "Live") == (2, "")


def test_the_first_design_can_be_kept_until_the_website_is_new(tmp_path: Path) -> None:
    for n, (args, want) in enumerate(
        {
            ("p", "text"): "_AI_DESIGN=text|_KILL_SWITCH=1\n",
            ("p", "live", "text"): "_AI_DESIGN=text|_KILL_SWITCH=0|",
            ("p", "live"): "_AI_DESIGN=fields|_KILL_SWITCH=0|",
        }.items()
    ):
        (tmp_path / str(n)).mkdir()
        code, log = _deploy(tmp_path / str(n), *args)
        assert code == 0 and want in log
    for n, args in enumerate((("p", "text", "live"), ("p", "live", "Text"))):
        (tmp_path / f"bad{n}").mkdir()
        assert _deploy(tmp_path / f"bad{n}", *args) == (2, "")
    assert "MSA_SPEC_AI_DESIGN=${_AI_DESIGN}@" in BUILD


def test_all_local_packages_are_staged() -> None:
    stage = (HERE / "stage.sh").read_text("utf-8")
    project = (HERE.parents[1] / "pyproject.toml").read_text("utf-8")
    runtime = project.split("[dependency-groups]")[0]
    paths = dict(re.findall(r'^(msa-[\w-]+) = \{ path = "../../([^"]+)"', project, re.M))
    for name in set(re.findall(r'"(msa-[\w-]+)"', runtime)) - {"msa-backend"}:
        assert paths[name] in stage, name


CLIENT = "123-abc.apps.googleusercontent.com"


def _accounts(
    tmp_path: Path, answers: str, databases: str = "", *more: str, failures: int = 0
) -> tuple[int, str]:
    """Run setup_accounts.sh with a stand-in for gcloud."""
    log = tmp_path / "log"
    log.write_text("")
    (tmp_path / "databases").write_text(databases)
    fake = tmp_path / "gcloud"
    fake.write_text(
        f'#!/bin/sh\necho "$@" >> {log}\n'
        f'case "$*" in *"databases list"*) cat {tmp_path}/databases;;\n'
        f"*add-iam*) [ $(grep -c add-iam {log}) -gt {failures} ] || exit 1;; esac\n"
    )
    fake.chmod(0o755)
    done = subprocess.run(
        ["bash", str(HERE / "setup_accounts.sh"), "proj-1", *more],
        env={"PATH": f"{tmp_path}:/usr/bin:/bin", "RETRY_S": "0"},
        input=answers,
        text=True,
        check=False,
    )
    return done.returncode, log.read_text()


def test_accounts_make_one_database_and_set_the_three_settings(tmp_path: Path) -> None:
    code, log = _accounts(tmp_path, f" {CLIENT} \na@example.com, b@example.com\ny\n")
    assert code == 0
    assert "databases create --database=(default) --location=asia-east1" in log
    assert "--role=roles/datastore.user" in log
    assert (
        f"--update-env-vars=^|^MSA_SPEC_WEB_GOOGLE_CLIENT_ID={CLIENT}"
        "|MSA_SPEC_WEB_ACCOUNT_EMAILS=a@example.com,b@example.com"
        "|MSA_SPEC_WEB_ACCOUNT_STORE=firestore:proj-1\n"
    ) in log
    assert set(re.findall(r"MSA_SPEC_WEB_\w+", log)) <= KNOWN


def test_accounts_change_nothing_without_a_clear_yes(tmp_path: Path) -> None:
    changes = ("enable", "create", "add-iam", "services update")
    for answers in (
        f"{CLIENT}\na@example.com\nn\n",
        "wrong\na@example.com\ny\n",
        f"{CLIENT}\nnobody\ny\n",
        f"{CLIENT}\na@example.com|X=1\ny\n",
    ):
        code, log = _accounts(tmp_path, answers)
        assert code == 1 and not any(c in log for c in changes), answers


def test_accounts_never_pass_over_an_existing_database(tmp_path: Path) -> None:
    ask = f"{CLIENT}\na@example.com\ny\n"
    native = "(default),FIRESTORE_NATIVE,asia-east1\n"
    code, log = _accounts(tmp_path, ask + "y\n", native)
    assert code == 0 and "databases create" not in log and "services update" in log
    for answers, found in (
        (ask + "n\n", native),
        (ask + "y\n", "(default),DATASTORE_MODE,asia-east1\n"),
        (ask + "y\n", "other,FIRESTORE_NATIVE,asia-east1\n"),
    ):
        code, log = _accounts(tmp_path, answers, found)
        assert code == 1 and "databases create" not in log and "services update" not in log


def test_accounts_try_again_when_the_policy_was_changed_meanwhile(tmp_path: Path) -> None:
    ask = f"{CLIENT}\na@example.com\ny\n"
    for failures, code in ((2, 0), (9, 1)):
        got, log = _accounts(tmp_path, ask, failures=failures)
        assert got == code and ("services update" in log) == (code == 0)
        assert log.count("add-iam-policy-binding") == min(failures + 1, 5)


def test_accounts_off_and_a_later_deployment_keep_the_rest(tmp_path: Path) -> None:
    code, log = _accounts(tmp_path, "", "", "off")
    assert code == 0 and "--remove-env-vars=MSA_SPEC_WEB_GOOGLE_CLIENT_ID," in log
    assert len(log.splitlines()) == 1
    assert "--set-env-vars" not in BUILD  # it would remove the account settings
