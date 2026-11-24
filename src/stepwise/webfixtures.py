"""Shared fixtures for the TypeScript step engines (web/test/engines.test.ts).

For each procedure: problems with their absolute steps and layout, and simulated
attempts (with errors and replacements) with the Python judge's verdict on every
entry. The TypeScript port must reproduce all of it.

The simulator only writes what its bug models produce, so each procedure also gets probe attempts on a
few problems: every step answered first with each digit 0-9, then corrected (so the classifier sees every
digit with right earlier entries), and one attempt of right answers typed loosely ('07' for 7, a decimal
with its trailing zeros left off).
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from .graph.importer import group_attempts, judge_attempt
from .procedures import default_registry
from .synth.generator import START, SimStudent, Truth, effective, step_skills

PER_PROCEDURE = 40
# hand-checked problems with zeros (borrow across zero, zero in quotient), simulated 3 times each
EXTRA = {
    "subtraction": [(503, 178), (2005, 7), (400, 123), (302, 45), (2500, 750)],
    "long_division": [(816, 4), (4012, 4), (631, 3), (2018, 2), (3507, 7), (450, 9)],
    "multiplication": [(305, 6), (60, 7), (205, 3), (47, 36)],
    "addition": [(99, 1), (999, 999), (4096, 905), (50, 50)],
    "decimals": [(7, 0, 235, 2, 1), (205, 1, 75, 2, 1), (999, 2, 1, 2, 0), (4, 0, 8, 2, 0), (125, 1, 375, 2, 0)],
    "fraction_addsub": [(1, 6, 1, 3, 0), (5, 12, 1, 4, 0), (3, 4, 3, 4, 0), (7, 8, 3, 8, 1)],
    "fraction_multiply": [(6, 7, 7, 9), (3, 4, 1, 6), (3, 4, 3, 4), (9, 10, 5, 6)],
}


def _truth() -> Truth:
    levels = {s: "gap" for s in step_skills()}
    return Truth("fixture", "dev", 0, "fixture", list(levels), levels, effective(levels), 0.05, 1.0, 1)


PROBE_PROBLEMS = 3


def _probe_events(proc, problem, aid: str, write) -> list:
    """An attempt where each step is first answered with ``write(step)`` and, when that is not the
    expected text, corrected."""
    at = [0]

    def stamp() -> str:
        at[0] += 1
        return f"2026-11-02T09:{at[0] // 60:02d}:{at[0] % 60:02d}.000Z"

    events = [{"type": "attempt_start", "attempt_id": aid, "student": "fixture", "mode": "synthetic", "feedback": "end",
               "problem": {"procedure": problem.procedure, "operands": list(problem.operands)}, "at": stamp()}]
    n = 0
    for s in proc.expected_steps(problem):
        first = f"{aid}:e{n}"
        value = write(s)
        events.append({"type": "entry", "attempt_id": aid, "entry_id": first, "step_index": s.index,
                       "step_kind": s.kind, "value": value, "replaces": None, "ms_since_prev": 1000, "at": stamp()})
        n += 1
        if value != s.expected:
            events.append({"type": "entry", "attempt_id": aid, "entry_id": f"{aid}:e{n}", "step_index": s.index,
                           "step_kind": s.kind, "value": s.expected, "replaces": first, "ms_since_prev": 1000,
                           "at": stamp()})
            n += 1
    events.append({"type": "attempt_end", "attempt_id": aid, "at": stamp()})
    return events


def _loose(step) -> str:
    v = step.expected
    if "." in v:
        return v.rstrip("0").rstrip(".")
    return "0" + v if len(v) == 1 and v.isdigit() else v


def build() -> dict:
    reg = default_registry()
    sim = SimStudent(_truth(), reg)
    out = {"schema": "stepwise.webfixtures/v1", "procedures": {}}
    for pid, proc in sorted(reg.items()):
        items = []
        problems = [proc.generate_problem({}, seed=f"web:{k}") for k in range(PER_PROCEDURE)]
        problems += [proc.problem(ops) for ops in EXTRA.get(pid, []) for _ in range(3)]
        attempts = [(p, sim.attempt(p, f"fx-{pid}-{k}", START, random.Random(f"web|{pid}|{k}"))[0])
                    for k, p in enumerate(problems)]
        for j, p in enumerate(problems[:PROBE_PROBLEMS]):
            for d in "0123456789":
                attempts.append((p, _probe_events(proc, p, f"fx-{pid}-probe{j}-{d}", lambda s, d=d: d)))
            attempts.append((p, _probe_events(proc, p, f"fx-{pid}-probe{j}-loose", _loose)))
        for p, events in attempts:
            ja = judge_attempt(group_attempts(events)[0], reg)
            items.append({
                "operands": list(p.operands),
                "steps": [{"kind": s.kind, "skill": s.skill, "expected": s.expected} for s in proc.expected_steps(p)],
                "layout": proc.layout(p),
                "entries": [{"entry_id": e.id, "step_index": e.step_index, "value": e.value, "at": e.at,
                             "is_first": e.is_first, "correct_abs": e.correct_abs,
                             "correct_given_prior": e.correct_given_prior,
                             "expected_given_prior": e.expected_given_prior, "error_type": e.error_type}
                            for e in ja.entries],
                "final_correct": ja.final_correct,
            })
        out["procedures"][pid] = items
    return out


def export(out_dir: Path) -> str:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "engine_fixtures.json"
    data = build()
    path.write_text(json.dumps(data, sort_keys=True) + "\n", encoding="utf-8")
    n = sum(len(v) for v in data["procedures"].values())
    e = sum(len(i["entries"]) for v in data["procedures"].values() for i in v)
    wrong = sum(1 for v in data["procedures"].values() for i in v for x in i["entries"] if x["error_type"])
    return f"wrote {path}: {n} problems, {e} entries ({wrong} classified errors)"
