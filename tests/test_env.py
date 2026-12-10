"""Configuration: one root `.env` (never committed), documented by `.env.example`."""

import os
import re
import shutil
import subprocess

import pytest

from conftest import ROOT
from stepwise.env import load_env, parse_env

EXAMPLE = (ROOT / ".env.example").read_text(encoding="utf-8")


def test_parse_env_syntax():
    text = ('# comment\n\nexport A=1\nB = "two words"\nC=\'x=y\'\nD=plain # note\nE=\nnot a line\n'
            'F="quoted" # note\nG=\'a # b\'\n')
    assert parse_env(text) == {"A": "1", "B": "two words", "C": "x=y", "D": "plain", "E": "",
                               "F": "quoted", "G": "a # b"}


def test_load_env_never_overrides_the_shell_and_skips_blanks(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("STEPWISE_T1=file\nSTEPWISE_T2=file\nSTEPWISE_T3=\n", encoding="utf-8")
    monkeypatch.setenv("STEPWISE_T1", "shell")
    for k in ("STEPWISE_T2", "STEPWISE_T3"):
        monkeypatch.delenv(k, raising=False)
    assert load_env(env) == {"STEPWISE_T2": "file"}
    assert os.environ["STEPWISE_T1"] == "shell" and os.environ["STEPWISE_T2"] == "file"
    assert "STEPWISE_T3" not in os.environ
    assert load_env(tmp_path / "missing.env") == {}


def test_example_lists_every_variable_the_code_reads_with_no_secret_values():
    read = set()
    for path in [*(ROOT / "src").rglob("*.py"), ROOT / "web" / "playwright.config.ts", *(ROOT / "web" / "e2e").glob("*.ts")]:
        text = path.read_text(encoding="utf-8")
        read |= set(re.findall(r"os\.environ\.get\(\"([A-Z_]+)\"", text))
        read |= set(re.findall(r"process\.env\.([A-Z_]+)", text))
    read.add("ANTHROPIC_API_KEY")  # read by the Anthropic SDK itself
    listed = parse_env(EXAMPLE)
    assert read <= set(listed), read - set(listed)
    assert all(v == "" for v in listed.values()), "the template holds placeholders only"


@pytest.mark.skipif(shutil.which("git") is None or not (ROOT / ".git").exists(), reason="needs a git checkout")
def test_only_the_template_is_tracked():
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
    envs = [f for f in tracked if re.search(r"(^|/)\.env", f)]
    assert envs == [".env.example"], envs
    ignored = subprocess.run(["git", "check-ignore", ".env", "web/.env"], cwd=ROOT, capture_output=True, text=True)
    assert ignored.stdout.split() == [".env", "web/.env"]
