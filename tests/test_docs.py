"""README and docs: required sections (BUILD_BRIEF section 18) and a runnable quick start."""

import re
import shutil
import subprocess
import sys

from conftest import ROOT

README = (ROOT / "README.md").read_text()


def headings():
    return [h.strip() for h in re.findall(r"^## (.+)$", README, re.M)]


def test_organisers_order_then_the_rest():
    h = headings()
    order = ["Use case", "How it uses Relate", "Setup and run", "Where the data lives"]
    idx = [h.index(x) for x in order]
    assert idx == sorted(idx)
    for later in ["Results", "Limits", "Data and attribution", "Tools and AI use", "Licence"]:
        assert any(x.startswith(later) for x in h), later
        assert h.index(next(x for x in h if x.startswith(later))) > idx[-1]
    assert README.startswith("# Stepwise\n")


def test_length_and_screenshot():
    n = len(README.splitlines())
    assert 200 <= n <= 300, n
    for img in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", README):
        assert (ROOT / img).exists(), img


def test_disclosure_and_honesty():
    for needle in ["Relate 1.2.0", "embedded Python", "single-file", "WebAssembly", "MCP", "Cypher path",
                   "Learning Commons", "Claude Code", "never", "synthetic"]:
        assert needle in README, needle
    assert "1.2.0" in (ROOT / "pyproject.toml").read_text()
    assert '"@relate/relate-wasm": "1.2.0"' in (ROOT / "web" / "package.json").read_text()


def test_every_store_in_the_table_exists():
    for path in re.findall(r"`(stores/[^`]+\.rl)`", README):
        assert list(ROOT.glob(path)), path  # a pattern must match at least one store


def test_docs_exist():
    for d in ["DESIGN.md", "RELATE_NOTES.md", "IMPROVEMENT_LOG.md", "ADDING_A_PROCEDURE.md"]:
        assert (ROOT / "docs" / d).stat().st_size > 500, d


def test_quick_start_last_commands_run(tmp_path):
    """The copy + diagnose lines of the quick start, run in a clean temp directory."""
    block = re.search(r"## Setup and run.*?```\n(.*?)```", README, re.S).group(1).splitlines()
    assert block[1].startswith("python3 -m venv") and block[2] == "python -m pip install -U pip && pip install -e ."
    assert "Python 3.10+" in README and "uv run python -m stepwise diagnose" in README
    assert block[-2] == "cp stores/student_single_gap.rl work.rl"
    assert block[-1] == "python -m stepwise diagnose --store work.rl"
    (tmp_path / "stores").mkdir()
    shutil.copyfile(ROOT / "stores" / "student_single_gap.rl", tmp_path / "stores" / "student_single_gap.rl")
    shutil.copyfile(tmp_path / "stores" / "student_single_gap.rl", tmp_path / "work.rl")
    out = subprocess.run([sys.executable, "-m", "stepwise", "diagnose", "--store", "work.rl"], cwd=tmp_path,
                         capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stderr
    assert "Root cause: sub_regroup" in out.stdout and "long_division -> sub_regroup" in out.stdout
    assert "evidence" in out.stdout and "Next problem" in out.stdout
