"""Opening, closing and copying Relate stores.

Relate allows one open handle per store (a writer *or* a reader blocks every
other open, even in the same process), so every function here opens, works and
closes. Never keep two connections to one store.
"""

from __future__ import annotations

import os
import shutil
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

import relate

ROOT = Path(__file__).resolve().parents[3]
QUERIES_DIR = ROOT / "queries"


def connect(path: str, read_only: bool = False) -> "relate.Connection":
    if read_only and path != ":memory:" and not os.path.exists(path):
        raise FileNotFoundError(f"store not found: {path}")
    return relate.connect(path, read_only=read_only)


@contextmanager
def open_store(path: str, read_only: bool = False) -> Iterator["relate.Connection"]:
    conn = connect(path, read_only=read_only)
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction(conn: "relate.Connection") -> Iterator["relate.Connection"]:
    """Group statements into one commit; roll back on error."""
    prev = conn.autocommit
    conn.autocommit = False
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.autocommit = prev


def copy_store(src: str, dst: str) -> None:
    """Copy a closed single-file store. (A store must not be open while copied.)"""
    if os.path.isdir(src):
        shutil.copytree(src, dst, dirs_exist_ok=False)
    else:
        shutil.copyfile(src, dst)


def remove_store(path: str) -> None:
    if os.path.isdir(path):
        shutil.rmtree(path)
    elif os.path.exists(path):
        os.remove(path)


def rows(conn: "relate.Connection", query: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    return [r.data() for r in conn.execute(query, params or {})]


def load_query(name: str) -> str:
    """A named query from queries/<name>.cypher (comment header stripped)."""
    path = QUERIES_DIR / f"{name}.cypher"
    if not path.exists():
        if not QUERIES_DIR.is_dir():
            raise FileNotFoundError(f"named queries not found at {QUERIES_DIR}: Stepwise reads queries/ and data/ from "
                                    "the repository, so install it from a clone with `pip install -e .`")
        names = ", ".join(sorted(p.stem for p in QUERIES_DIR.glob("*.cypher")))
        raise FileNotFoundError(f"no named query '{name}' (available: {names})")
    text = path.read_text(encoding="utf-8")
    body = [ln for ln in text.splitlines() if not ln.strip().startswith("//")]
    return "\n".join(body).strip()


def run_query(conn: "relate.Connection", name: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    return rows(conn, load_query(name), params)


def counts(conn: "relate.Connection") -> Dict[str, int]:
    out: Dict[str, int] = {}
    for r in rows(conn, "MATCH (n) UNWIND labels(n) AS l RETURN l AS label, count(*) AS n ORDER BY label"):
        out[r["label"]] = r["n"]
    for r in rows(conn, "MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS n ORDER BY t"):
        out[f"[:{r['t']}]"] = r["n"]
    return out


def totals(conn: "relate.Connection") -> Dict[str, int]:
    n = conn.execute("MATCH (n) RETURN count(n) AS n").single().n
    r = conn.execute("MATCH ()-[r]->() RETURN count(r) AS n").single().n
    return {"nodes": n, "relationships": r}
