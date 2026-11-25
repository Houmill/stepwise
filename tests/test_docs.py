"""README and docs: required sections (docs/BUILD_BRIEF.md section 18) and a runnable quick start."""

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


def quickstart():
    """The README quick-start blocks, extracted exactly as scripts/quickstart.py (and CI) runs them."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("quickstart", ROOT / "scripts" / "quickstart.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_quick_start_blocks_have_the_expected_shape():
    qs = quickstart()
    bash, ps = qs.quickstart_block("bash", README), qs.quickstart_block("powershell", README)
    assert bash[0] == f"git clone {qs.REPO_URL} && cd stepwise"
    assert bash[1] == "python3 -m venv .venv && source .venv/bin/activate"
    assert bash[2] == "python -m pip install -U pip && pip install -e ."
    assert bash[-2:] == ["cp stores/student_single_gap.rl work.rl", "python -m stepwise diagnose --store work.rl"]
    assert ps[0] == f"git clone {qs.REPO_URL}" and ps[1] == "cd stepwise"
    assert ps[-2:] == ["copy stores\\student_single_gap.rl work.rl",
                       ".\\.venv\\Scripts\\python -m stepwise diagnose --store work.rl"]
    assert len(bash) <= 6, "the quick start is at most six commands (docs/BUILD_BRIEF.md section 18)"
    assert "Python 3.9+" in README
    # The package must accept every Python the README promises.
    assert 'requires-python = ">=3.9"' in (ROOT / "pyproject.toml").read_text()


def test_quick_start_runner_substitutes_only_the_clone_source(tmp_path):
    qs = quickstart()
    for shell in ("bash", "powershell"):
        lines = qs.quickstart_block(shell, README)
        script = qs.script_for(shell, lines, clone_from=str(tmp_path))
        assert qs.REPO_URL not in script and tmp_path.resolve().as_posix() in script
        for line in lines[1:]:
            assert line in script


def test_quick_start_last_commands_run(tmp_path):
    """The copy + diagnose lines of the bash quick start, run in a clean temp directory with this interpreter.
    (The CI workflow, started by hand, also runs the whole block, from a fresh clone, on macOS, Linux and Windows:
    scripts/quickstart.py.)"""
    block = quickstart().quickstart_block("bash", README)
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
