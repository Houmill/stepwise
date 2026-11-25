"""Run the README quick start exactly as written, from a fresh clone.

    python scripts/quickstart.py [--shell bash|powershell] [--clone-from PATH] [--workdir DIR]

The commands are read from the README's "Setup and run" section: the ```bash block (macOS, Linux) or the
```powershell block (Windows). Nothing is retyped here, so the README and this check cannot drift apart
(tests/test_docs.py uses the same extraction). The one substitution: with --clone-from, the repository URL
on the clone line is replaced by a local path, so CI can test the commit it checked out (and a private repo
needs no credentials). Every command must exit 0, and the last output must contain the headline diagnosis.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parents[1]
REPO_URL = "https://github.com/Houmill/stepwise"
HEADLINE = ["Root cause: sub_regroup", "long_division -> sub_regroup", "Next problem"]


def quickstart_block(shell: str, readme: str = None) -> List[str]:
    """The command lines of the README quick-start block for ``shell`` ('bash' or 'powershell')."""
    readme = readme if readme is not None else (ROOT / "README.md").read_text(encoding="utf-8")
    section = re.search(r"^## Setup and run\n(.*?)(?=^## )", readme, re.S | re.M)
    if not section:
        raise SystemExit("README has no '## Setup and run' section")
    block = re.search(rf"^```{shell}\n(.*?)^```", section.group(1), re.S | re.M)
    if not block:
        raise SystemExit(f"README 'Setup and run' has no ```{shell} block")
    return [line for line in block.group(1).splitlines() if line.strip()]


def script_for(shell: str, lines: List[str], clone_from: str = None) -> str:
    if clone_from:
        src = Path(clone_from).resolve().as_posix()
        lines = [line.replace(REPO_URL, f'"{src}" stepwise') if line.startswith("git clone") else line
                 for line in lines]
    if shell == "bash":
        # `set -e` ignores a failure in the first half of `a && b`, so each line checks its own status.
        # Braces (not a subshell) keep `cd` and `source` in effect for the next line.
        return "\n".join(f"echo '+ {line}'\n{{ {line}; }} || exit $?" for line in lines) + "\n"
    # Windows PowerShell 5.1 does not stop on a failing native command: check each exit code.
    out = ["$ErrorActionPreference = 'Stop'"]
    for line in lines:
        out += [f"Write-Host '+ {line}'", line, "if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }"]
    return "\n".join(out) + "\n"


def run(shell: str, clone_from: str = None, workdir: str = None) -> int:
    lines = quickstart_block(shell)
    work = Path(workdir or tempfile.mkdtemp(prefix="stepwise-quickstart-"))
    work.mkdir(parents=True, exist_ok=True)
    if shell == "bash":
        path = work / "quickstart.sh"
        cmd = ["bash", str(path)]
    else:
        path = work / "quickstart.ps1"
        cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(path)]
    path.write_text(script_for(shell, lines, clone_from), encoding="utf-8")
    print(f"running the README ```{shell} block in {work}:\n" + "\n".join(f"  {line}" for line in lines), flush=True)
    proc = subprocess.run(cmd, cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(proc.stdout)
    print(proc.stderr, file=sys.stderr)
    if proc.returncode != 0:
        print(f"FAIL: the quick start exited {proc.returncode}", file=sys.stderr)
        return 1
    missing = [h for h in HEADLINE if h not in proc.stdout]
    if missing:
        print(f"FAIL: headline not printed (missing {missing})", file=sys.stderr)
        return 1
    print("OK: the README quick start ran from a fresh clone and printed the headline diagnosis")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--shell", choices=["bash", "powershell"],
                    default="powershell" if sys.platform == "win32" else "bash")
    ap.add_argument("--clone-from", help="clone this local repository instead of the README's URL")
    ap.add_argument("--workdir", help="directory to clone into (default: a new temporary directory)")
    a = ap.parse_args()
    return run(a.shell, a.clone_from, a.workdir)


if __name__ == "__main__":
    sys.exit(main())
