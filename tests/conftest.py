import shutil
from pathlib import Path

import pytest

from stepwise.graph.store import open_store

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def mem():
    """A fresh in-memory store."""
    with open_store(":memory:") as conn:
        yield conn


@pytest.fixture
def store_copy(tmp_path):
    """Return a function that copies a committed store to a temp path (never open the original)."""
    def _copy(name: str) -> str:
        dst = tmp_path / name
        shutil.copyfile(ROOT / "stores" / name, dst)
        return str(dst)
    return _copy


def ev_start(aid, student, procedure, operands, at):
    return {"type": "attempt_start", "attempt_id": aid, "student": student,
            "problem": {"procedure": procedure, "operands": list(operands)}, "at": at,
            "mode": "captured", "feedback": "end"}


def ev_entry(aid, n, step, kind, value, at, replaces=None, ms=3000):
    return {"type": "entry", "attempt_id": aid, "entry_id": f"{aid}:e{n}", "step_index": step,
            "step_kind": kind, "value": str(value), "at": at, "ms_since_prev": ms, "replaces": replaces}


def ev_end(aid, at):
    return {"type": "attempt_end", "attempt_id": aid, "at": at}


def solve_events(proc, problem, aid, student, day=2, minute=0, wrong=None):
    """Events for a student who writes every step right, except ``wrong`` = {step_index: value}."""
    wrong = wrong or {}
    t = f"2026-11-{day:02d}T09:{minute:02d}:00.000Z"
    evs = [ev_start(aid, student, problem.procedure, problem.operands, t)]
    prior = {}
    for i, s in enumerate(proc.expected_steps(problem)):
        gp = proc.expected_steps(problem, prior)[s.index].expected
        v = wrong.get(s.index, gp if gp is not None else s.expected)
        at = f"2026-11-{day:02d}T09:{minute:02d}:{i + 1:02d}.000Z"
        evs.append(ev_entry(aid, i, s.index, s.kind, v, at))
        prior[s.index] = str(v)
    evs.append(ev_end(aid, f"2026-11-{day:02d}T09:{minute:02d}:59.000Z"))
    return evs


def alias_of(conn) -> str:
    """The single student in a student store (the committed example is chosen by build-stores)."""
    (row,) = conn.execute("MATCH (s:Student) RETURN s.alias AS a").fetchall()
    return row["a"]


# ---- slow tests: skipped by `pytest -q`, run with `pytest -q --slow` (CI and before every push) ----

def pytest_addoption(parser):
    parser.addoption("--slow", action="store_true", help="also run tests marked slow (whole-split evaluations)")


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: takes over a minute; run with --slow")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--slow"):
        return
    skip = pytest.mark.skip(reason="slow: run with --slow")
    for item in items:
        if "slow" in item.keywords:
            item.add_marker(skip)
