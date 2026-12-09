"""Classroom simulator variant (src/stepwise/synth/classroom.py): behaviour checks, no diagnosis."""

import json
import statistics
from collections import Counter, defaultdict
from datetime import datetime

import pytest

from stepwise.procedures import default_registry
from stepwise.synth import classroom as c
from stepwise.synth import variants as v

REG = default_registry()


@pytest.fixture(scope="module")
def split(tmp_path_factory):
    d = tmp_path_factory.mktemp("classroom")
    truths = v.generate_split("classroom", synth_dir=d / "s", truth_dir=d / "t", n=24)
    events = {t.alias: [json.loads(l) for l in (d / "s" / "classroom" / f"{t.alias}.jsonl").open()] for t in truths}
    return truths, events


def _at(e):
    return datetime.fromisoformat(e["at"].replace("Z", "+00:00"))


def _step(problem, index):
    proc = REG[problem["procedure"]]
    p = proc.problem(problem["operands"])
    return p, proc.expected_steps(p)[index]


def test_difficulty_of_instances():
    mult = REG["multiplication"]
    p = mult.problem((327, 8))
    fact = {(s.meta["x"], s.meta["y"]): c.difficulty(p, s) for s in mult.expected_steps(p) if s.kind == "multiply_digit"}
    assert (fact[(7, 8)], fact[(2, 8)], fact[(3, 8)]) == (c.HARD_FACT, c.EASY_FACT, 1.0)
    p, first = _step({"procedure": "subtraction", "operands": [503, 178]}, 0)
    zero = [s for s in REG["subtraction"].expected_steps(p) if s.kind == "regroup" and s.meta["orig_top"] == 0]
    assert zero and c.difficulty(p, zero[0]) == c.ACROSS_ZERO
    den = lambda a, b: c.difficulty(*_step({"procedure": "fraction_addsub", "operands": [1, a, 1, b, 1]}, 0))
    assert (den(3, 6), den(4, 6), den(3, 5)) == (c.DEN_ONE_OF_TWO, c.DEN_NEW, 1.0)


def test_students_practise_in_lessons_on_school_days(split):
    truths, events = split
    for t in truths:
        assert t.variant == "classroom" and t.school_class == 0 and t.own_bugs
        for e in events[t.alias]:
            at = _at(e)
            assert at.weekday() < 5 and 8 <= at.hour < 15
            assert not c.HOLIDAYS[0] <= at.date() <= c.HOLIDAYS[1]
        assert sum(e["type"] == "attempt_start" for e in events[t.alias]) == t.n_problems


def test_slips_are_fast_and_skill_errors_slow(split):
    truths, events = split
    ms = defaultdict(list)
    for t in truths:
        cause = {b["entry_id"]: b["cause"] for b in t.bug_log}
        for e in events[t.alias]:
            if e["type"] == "entry" and e["replaces"] is None:
                ms[cause.get(e["entry_id"], "right")].append(e["ms_since_prev"])
    assert statistics.median(ms["slip"]) < statistics.median(ms["right"]) < statistics.median(ms["skill"])


def test_a_student_repeats_their_own_bug(split):
    truths, _ = split
    shares = []
    for t in truths:
        by_kind = defaultdict(Counter)
        for b in t.bug_log:
            if b["cause"] == "skill" and t.levels.get(b["skill"]) == "gap":
                by_kind[b["step_kind"]][b["bug"]] += 1
        shares += [n.most_common(1)[0][1] / sum(n.values()) for n in by_kind.values() if sum(n.values()) >= 5]
    assert shares and statistics.median(shares) >= 0.6
    for t in truths:  # a switch is always away from the bug the student had
        for s in t.bug_switches:
            assert s["from"] != s["to"] and s["key"] in t.own_bugs


def test_agent_sessions_use_the_classroom_student(split):
    from stepwise.synth.generator import SimStudent, Truth
    truths, _ = split
    assert isinstance(v.student_for(truths[0], REG), c.ClassroomStudent)
    assert type(v.student_for(Truth.from_json(truths[0].to_json().replace('"classroom"', '"final"')), REG)) is SimStudent
