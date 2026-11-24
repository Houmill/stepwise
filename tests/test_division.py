"""Long division step engine and classifier (hand-checked)."""

import pytest

from stepwise.procedures import get

from helpers import error_at, judged, kinds_values

E, M, S, B, R = "estimate", "multiply", "subtract", "bring_down", "remainder"


def seq(*vals):
    """Expand quotient-digit groups: (est, mul, sub[, bd]) ..., rem."""
    out = []
    *groups, rem = vals
    for g in groups:
        out += [(E, str(g[0])), (M, str(g[1])), (S, str(g[2]))]
        if len(g) == 4:
            out.append((B, str(g[3])))
    out.append((R, str(rem)))
    return out


HAND = {
    (756, 4): seq((1, 4, 3, 5), (8, 32, 3, 6), (9, 36, 0), 0),
    (816, 4): seq((2, 8, 0, 1), (0, 0, 1, 6), (4, 16, 0), 0),
    (97, 4): seq((2, 8, 1, 7), (4, 16, 1), 1),
    (125, 5): seq((2, 10, 2, 5), (5, 25, 0), 0),
    (1000, 8): seq((1, 8, 2, 0), (2, 16, 4, 0), (5, 40, 0), 0),
    (4012, 4): seq((1, 4, 0, 0), (0, 0, 0, 1), (0, 0, 1, 2), (3, 12, 0), 0),
    (53, 7): seq((7, 49, 4), 4),
    (9999, 9): seq((1, 9, 0, 9), (1, 9, 0, 9), (1, 9, 0, 9), (1, 9, 0), 0),
    (631, 3): seq((2, 6, 0, 3), (1, 3, 0, 1), (0, 0, 1), 1),
    (85, 6): seq((1, 6, 2, 5), (4, 24, 1), 1),
    (702, 3): seq((2, 6, 1, 0), (3, 9, 1, 2), (4, 12, 0), 0),
    (5432, 8): seq((6, 48, 6, 3), (7, 56, 7, 2), (9, 72, 0), 0),
    (84, 4): seq((2, 8, 0, 4), (1, 4, 0), 0),
    (91, 7): seq((1, 7, 2, 1), (3, 21, 0), 0),
    (100, 3): seq((3, 9, 1, 0), (3, 9, 1), 1),
    (64, 8): seq((8, 64, 0), 0),
    (305, 5): seq((6, 30, 0, 5), (1, 5, 0), 0),
    (412, 4): seq((1, 4, 0, 1), (0, 0, 1, 2), (3, 12, 0), 0),
    (729, 9): seq((8, 72, 0, 9), (1, 9, 0), 0),
    (847, 7): seq((1, 7, 1, 4), (2, 14, 0, 7), (1, 7, 0), 0),
    (2018, 2): seq((1, 2, 0, 0), (0, 0, 0, 1), (0, 0, 1, 8), (9, 18, 0), 0),
    (3507, 7): seq((5, 35, 0, 0), (0, 0, 0, 7), (1, 7, 0), 0),
    (999, 4): seq((2, 8, 1, 9), (4, 16, 3, 9), (9, 36, 3), 3),
    (1234, 5): seq((2, 10, 2, 3), (4, 20, 3, 4), (6, 30, 4), 4),
    (6000, 7): seq((8, 56, 4, 0), (5, 35, 5, 0), (7, 49, 1), 1),
    (450, 9): seq((5, 45, 0, 0), (0, 0, 0), 0),
    (77, 2): seq((3, 6, 1, 7), (8, 16, 1), 1),
    (3333, 3): seq((1, 3, 0, 3), (1, 3, 0, 3), (1, 3, 0, 3), (1, 3, 0), 0),
    (8064, 9): seq((8, 72, 8, 6), (9, 81, 5, 4), (6, 54, 0), 0),
    (5050, 6): seq((8, 48, 2, 5), (4, 24, 1, 0), (1, 6, 4), 4),
    (19, 2): seq((9, 18, 1), 1),
}


@pytest.mark.parametrize("ops", list(HAND))
def test_hand_checked_steps(ops):
    assert kinds_values("long_division", ops) == HAND[ops]


@pytest.mark.parametrize("seed", range(18))
def test_generated_problems_match_divmod(seed):
    proc = get("long_division")
    p = proc.generate_problem({}, seed=seed)
    n, d = p.operands
    steps = proc.expected_steps(p)
    quotient = "".join(s.expected for s in steps if s.kind == "estimate")
    assert int(quotient) == n // d and steps[-1].expected == str(n % d)
    for s in steps:
        if s.kind == "multiply":
            q = int(steps[s.index - 1].expected)
            assert s.expected == str(q * d)
    assert proc.final_correct(p, {s.index: s.expected for s in steps})


def test_skills_follow_the_numbers():
    steps = get("long_division").expected_steps(get("long_division").problem((5432, 8)))
    assert [s.skill for s in steps if s.kind == "subtract"] == ["sub_regroup", "sub_regroup", "sub_no_regroup"]
    assert {s.skill for s in steps if s.kind == "multiply"} == {"mult_facts_high"}
    zero = get("long_division").expected_steps(get("long_division").problem((816, 4)))
    assert zero[4].skill == "zero_in_quotient" and zero[0].skill == "quotient_estimate"


def test_features():
    f = get("long_division").problem((4012, 4)).feature_dict()
    assert f["zero_in_quotient"] and not f["has_remainder"] and f["quotient_digits"] == 4
    assert get("long_division").problem((5432, 8)).feature_dict()["needs_regroup"] is True


def test_constraints_are_satisfied():
    proc = get("long_division")
    for seed in range(5):
        p = proc.generate_problem({"tables": [7, 8, 9], "zero_in_quotient": True, "has_remainder": True}, seed)
        f = p.feature_dict()
        assert f["tables"] in (7, 8, 9) and f["zero_in_quotient"] and f["has_remainder"]


def test_follow_through_is_not_a_second_error():
    # 756 / 4: the first subtraction is wrong (2 instead of 3); every later step is
    # right *given* that, so only one entry is an error.
    proc = get("long_division")
    p = proc.problem((756, 4))
    prior = {0: "1", 1: "4", 2: "2", 3: "5"}
    gp = proc.expected_steps(p, prior)
    assert gp[4].expected == "6"  # 25 / 4 given the student's own partial dividend
    entries, ja = judged("long_division", (756, 4), {2: "2"})
    wrong = [e for e in entries.values() if e.correct_given_prior is False]
    assert [e.step_index for e in wrong] == [2]
    assert entries[4].value == "6" and entries[4].correct_given_prior and not entries[4].correct_abs
    assert entries[2].error_type == "E_SUB_BASIC"
    assert not ja.final_correct


def test_follow_through_after_estimate_error():
    # estimate 9 for 35 (too high) -> product 36 is right given prior -> no fact error
    entries, _ = judged("long_division", (756, 4), {4: "9", 5: "36"})
    assert entries[4].error_type == "E_EST_HIGH"
    assert entries[5].correct_given_prior is True and entries[5].error_type is None
    # 35 - 36 has no sensible value: not an opportunity
    assert entries[6].correct_given_prior is None


CASES = [
    ("E_MULT_FACT", (756, 4), 5, "28"),
    ("E_MULT_FACT", (5432, 8), 1, "42"),
    ("E_SUB_REGROUP", (5432, 8), 2, "14"),
    ("E_SUB_REGROUP", (702, 3), 6, "19"),
    ("E_SUB_BASIC", (756, 4), 2, "2"),
    ("E_SUB_BASIC", (9999, 9), 2, "1"),
    ("E_EST_HIGH", (756, 4), 4, "9"),
    ("E_EST_HIGH", (97, 4), 0, "3"),
    ("E_EST_LOW", (756, 4), 4, "7"),
    ("E_EST_LOW", (53, 7), 0, "6"),
    ("E_ZERO_OMITTED", (816, 4), 4, "4"),
    ("E_ZERO_OMITTED", (631, 3), 8, "3"),
    ("E_BRING_DOWN", (756, 4), 3, "6"),
    ("E_BRING_DOWN", (756, 4), 3, "56"),
    ("E_REMAINDER", (97, 4), 7, "0"),
    ("E_REMAINDER", (53, 7), 3, "3"),
    ("E_UNCLASSIFIED", (756, 4), 1, "999"),
    ("E_UNCLASSIFIED", (756, 4), 0, "x"),
    # ambiguous: expected 0 and the digit is also too high -> rule order says zero omitted
    ("E_ZERO_OMITTED", (816, 4), 4, "9"),
]


@pytest.mark.parametrize("expected,ops,step,value", CASES)
def test_classifier(expected, ops, step, value):
    assert error_at("long_division", ops, step, value) == expected


def test_layout_has_one_box_per_step():
    proc = get("long_division")
    p = proc.problem((4012, 4))
    lay = proc.layout(p)
    boxes = sorted(c["step"] for c in lay["cells"] if "step" in c)
    assert boxes == list(range(len(proc.expected_steps(p))))


def test_a_digit_typed_with_a_leading_zero_does_not_make_the_answer_wrong():
    """'07' in a digit box is judged as 7 on the step, so the final answer must read it as 7 too."""
    from stepwise.procedures import get
    for pid, ops in (("subtraction", (58, 21)), ("long_division", (756, 4)), ("addition", (52, 17)),
                     ("multiplication", (23, 3)), ("multiplication", (47, 36))):
        proc = get(pid)
        problem = proc.problem(ops)
        values = {s.index: s.expected for s in proc.expected_steps(problem)}
        assert proc.final_correct(problem, values)
        padded = {i: ("0" + v if len(v) == 1 else v) for i, v in values.items()}
        assert proc.final_correct(problem, padded), pid
        blank = dict(padded)
        blank[max(blank)] = ""
        assert not proc.final_correct(problem, blank), pid
