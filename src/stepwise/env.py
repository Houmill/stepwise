"""Configuration from the repository's root `.env` file (the one place secrets live; never committed).

Copy `.env.example` to `.env` and fill it in. Only the optional live language-model mode needs anything
from it: the core demo, the evaluation and the tests run with no `.env` at all.

Variables already set in the shell win over the file. Supported syntax: `KEY=value`, optional `export `,
single or double quotes around the value, blank lines and `#` comment lines. Standard library only, so
the core install keeps its single dependency.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, Optional

ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / ".env"


def parse_env(text: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif " #" in value:  # trailing comment on an unquoted value
            value = value.split(" #", 1)[0].rstrip()
        if key:
            out[key] = value
    return out


def load_env(path: Optional[Path] = None) -> Dict[str, str]:
    """Put the root `.env` values into ``os.environ`` without overriding the shell. Returns what was set.
    Empty values are skipped, so a blank placeholder never hides a variable set elsewhere."""
    path = Path(path) if path is not None else ENV_FILE
    if not path.is_file():
        return {}
    added = {}
    for key, value in parse_env(path.read_text(encoding="utf-8")).items():
        if value and key not in os.environ:
            os.environ[key] = value
            added[key] = value
    return added
