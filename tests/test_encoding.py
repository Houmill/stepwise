"""Text files are read and written as UTF-8 on every OS.

Without an explicit encoding Python uses the locale's (cp1252 on most Windows machines), which cannot
write characters the teacher report uses, such as "→" and "✗".
"""

import ast
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = sorted(p for d in ("src", "eval", "scripts") for p in (ROOT / d).rglob("*.py"))


def _text_io_without_encoding(path: Path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
        if name not in ("read_text", "write_text", "open") or (name == "open" and isinstance(f, ast.Attribute)):
            continue
        if any(k.arg == "encoding" for k in node.keywords):
            continue
        mode = node.args[1] if name == "open" and len(node.args) > 1 else None
        if isinstance(mode, ast.Constant) and "b" in str(mode.value):
            continue
        yield f"{path.relative_to(ROOT)}:{node.lineno} {name}()"


def test_every_text_read_and_write_names_utf8():
    missing = [m for p in SOURCES for m in _text_io_without_encoding(p)]
    assert not missing, missing


def test_teacher_report_writes_utf8_under_a_non_utf8_locale(store_copy, tmp_path):
    """Latin-1 cannot hold "→" or "✗", like cp1252 on Windows. (Where that locale is missing,
    Python falls back to UTF-8 and the check still runs, without the stress.)"""
    store = store_copy("class.rl")
    out = tmp_path / "report.html"
    env = {**os.environ, "PYTHONUTF8": "0", "LC_ALL": "en_US.ISO8859-1"}
    r = subprocess.run([sys.executable, "-m", "stepwise", "teacher-report", "--store", store, "-o", str(out)],
                       cwd=tmp_path, env=env, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    html = out.read_bytes().decode("utf-8")
    assert "→" in html and "✗" in html
