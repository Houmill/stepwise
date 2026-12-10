"""Fractions: add/subtract with unlike denominators, and multiply (hand-checked).

Add/subtract operands (n1, d1, n2, d2, op 0=+ 1=-); steps: common denominator, the two converted
numerators, combined numerator, result denominator, simplified numerator and denominator.
Multiply operands (n1, d1, n2, d2); steps: product of numerators, of denominators, simplified result.
"""

import pytest

from stepwise.procedures import get

from helpers import error_at, judged

ADDSUB = {
    (1, 3, 1, 4, 0): [12, 4, 3, 7, 12, 7, 12],
    (1, 2, 1, 3, 0): [6, 3, 2, 5, 6, 5, 6],
    (3, 4, 1, 6, 1): [12, 9, 2, 7, 12, 7, 12],
    (1, 6, 1, 3, 0): [6, 1, 2, 3, 6, 1, 2],
    (5, 6, 3, 4, 0): [12, 10, 9, 19, 12, 19, 12],
    (2, 5, 1, 5, 0): [5, 2, 1, 3, 5, 3, 5],
    (7, 8, 3, 8, 1): [8, 7, 3, 4, 8, 1, 2],
    (2, 3, 3, 4, 0): [12, 8, 9, 17, 12, 17, 12],
    (5, 12, 1, 4, 0): [12, 5, 3, 8, 12, 2, 3],
    (9, 10, 2, 5, 1): [10, 9, 4, 5, 10, 1, 2],
    (1, 2, 1, 3, 1): [6, 3, 2, 1, 6, 1, 6],
    (3, 8, 1, 6, 0): [24, 9, 4, 13, 24, 13, 24],
    (4, 9, 1, 6, 0): [18, 8, 3, 11, 18, 11, 18],
    (5, 6, 1, 2, 1): [6, 5, 3, 2, 6, 1, 3],
    (7, 10, 1, 4, 0): [20, 14, 5, 19, 20, 19, 20],
    (3, 4, 3, 4, 0): [4, 3, 3, 6, 4, 3, 2],
}

MULTIPLY = {
    (1, 2, 1, 3): [1, 6, 1, 6],
    (2, 3, 3, 4): [6, 12, 1, 2],
    (3, 5, 2, 7): [6, 35, 6, 35],
    (4, 9, 3, 8): [12, 72, 1, 6],
    (5, 6, 2, 5): [10, 30, 1, 3],
    (7, 8, 1, 2): [7, 16, 7, 16],
    (2, 9, 3, 4): [6, 36, 1, 6],
    (3, 4, 3, 4): [9, 16, 9, 16],
    (6, 7, 7, 9): [42, 63, 2, 3],
    (1, 4, 2, 5): [2, 20, 1, 10],
    (5, 8, 4, 5): [20, 40, 1, 2],
    (2, 3, 1, 2): [2, 6, 1, 3],
    (9, 10, 5, 6): [45, 60, 3, 4],
    (3, 7, 1, 3): [3, 21, 1, 7],
    (4, 5, 5, 8): [20, 40, 1, 2],
}


def values(pid, ops):
    proc = get(pid)
    return [int(s.expected) for s in proc.expected_steps(proc.problem(ops))]


@pytest.mark.parametrize("ops", list(ADDSUB))
def test_addsub_hand_checked(ops):
    assert values("fraction_addsub", ops) == ADDSUB[ops]


@pytest.mark.parametrize("ops", list(MULTIPLY))
def test_multiply_hand_checked(ops):
    assert values("fraction_multiply", ops) == MULTIPLY[ops]


def test_step_kinds_and_skills():
    p = get("fraction_addsub")
    steps = p.expected_steps(p.problem((1, 3, 1, 4, 0)))
    assert [(s.kind, s.skill) for s in steps] == [
        ("common_den", "frac_common_den"), ("convert_num1", "frac_equiv"), ("convert_num2", "frac_equiv"),
        ("combine_num", "frac_addsub_like"), ("result_den", "frac_addsub_like"),
        ("simplify_num", "frac_simplify"), ("simplify_den", "frac_simplify")]
    m = get("fraction_multiply")
    assert [s.skill for s in m.expected_steps(m.problem((2, 3, 3, 4)))] == ["frac_mul", "frac_mul", "frac_simplify", "frac_simplify"]


@pytest.mark.parametrize("pid,seed", [(p, s) for p in ("fraction_addsub", "fraction_multiply") for s in range(10)])
def test_generated_problems_are_solved(pid, seed):
    proc = get(pid)
    p = proc.generate_problem({}, seed=seed)
    assert proc.final_correct(p, {s.index: s.expected for s in proc.expected_steps(p)})


def test_unsupported_and_features():
    p = get("fraction_addsub")
    assert not p.valid_operands((1, 4, 1, 3, 1))   # 1/4 - 1/3 is negative
    assert not p.valid_operands((3, 3, 1, 4, 0))   # not a proper fraction
    assert p.problem((1, 6, 1, 3, 0)).feature_dict() == {
        "op": "add", "like_denominators": False, "needs_simplifying": True, "improper_result": False}
    assert p.problem((5, 6, 3, 4, 0)).feature_dict()["improper_result"]
    q = p.generate_problem({"like_denominators": True, "op": "sub"}, seed=4)
    assert q.operands[1] == q.operands[3] and q.operands[4] == 1


def test_any_common_denominator_is_right_and_followed_through():
    # 1/6 + 1/3 over 18 instead of 6: 3/18 + 6/18 = 9/18 = 1/2. All right given prior.
    entries, ja = judged("fraction_addsub", (1, 6, 1, 3, 0), {0: "18", 1: "3", 2: "6", 3: "9", 4: "18"})
    assert all(e.correct_given_prior for e in entries.values()) and ja.final_correct
    assert entries[0].correct_abs and not entries[1].correct_abs


def test_added_denominators_is_one_error():
    # 1/3 + 1/4 with 7 as the "common denominator": the conversions have no sensible value.
    entries, ja = judged("fraction_addsub", (1, 3, 1, 4, 0), {0: "7"})
    assert entries[0].error_type == "E_FRAC_ADD_DEN"
    assert entries[1].correct_given_prior is None and entries[2].correct_given_prior is None
    assert [i for i, e in entries.items() if e.correct_given_prior is False] == [0]


def test_simplifying_follows_the_written_product():
    # 2/3 x 3/4 with the denominators added (7): 6/7 is already in lowest terms, so copying it is right
    entries, ja = judged("fraction_multiply", (2, 3, 3, 4), {1: "7", 2: "6", 3: "7"})
    assert entries[1].error_type == "E_FRAC_MUL_ADD"
    assert entries[2].correct_given_prior and entries[3].correct_given_prior and not ja.final_correct


@pytest.mark.parametrize("pid,ops,wrong", [
    ("fraction_addsub", (1, 6, 1, 3, 0), {5: "3", 6: "6"}),   # 3/6 left as it is
    ("fraction_multiply", (2, 3, 3, 4), {2: "6", 3: "12"}),   # 6/12 left as it is
    ("fraction_multiply", (2, 3, 3, 4), {2: "3", 3: "6"}),    # divided by 2 only
])
def test_unsimplified_is_one_error(pid, ops, wrong):
    entries, _ = judged(pid, ops, wrong)
    num, den = sorted(wrong)
    assert entries[num].error_type == "E_FRAC_SIMPLIFY"
    assert entries[den].correct_given_prior and entries[den].error_type is None


ADDSUB_CASES = [
    ("E_FRAC_ADD_DEN", (1, 3, 1, 4, 0), 0, "7"),
    ("E_FRAC_COMMON_DEN", (1, 3, 1, 4, 0), 0, "4"),
    ("E_FRAC_EQUIV", (1, 3, 1, 4, 0), 1, "1"),    # numerator left unchanged
    ("E_FRAC_EQUIV", (1, 3, 1, 4, 0), 1, "10"),   # 1 + (12 - 3): the change added, not multiplied
    ("E_MULT_FACT", (5, 6, 3, 4, 0), 1, "8"),     # 5 x 2 written as 4 x 2
    ("E_FRAC_EQUIV", (2, 3, 3, 4, 0), 2, "11"),   # ambiguous: 3 + (12 - 4) and 9 + 2 -> equivalence first
    ("E_FRAC_COMBINE", (1, 3, 1, 4, 0), 3, "8"),
    ("E_FRAC_COMBINE", (1, 3, 1, 4, 0), 3, "1"),  # 4 - 3: the other operation
    ("E_UNCLASSIFIED", (1, 3, 1, 4, 0), 3, "12"),
    ("E_FRAC_ADD_DEN", (1, 3, 1, 4, 0), 4, "24"),
    ("E_FRAC_ADD_DEN", (1, 3, 1, 4, 0), 4, "7"),
    ("E_UNCLASSIFIED", (1, 3, 1, 4, 0), 4, "13"),
    ("E_FRAC_SIMPLIFY", (1, 6, 1, 3, 0), 5, "3"),  # 3/6 left unsimplified
    ("E_FRAC_SIMPLIFY", (1, 6, 1, 3, 0), 6, "6"),
    ("E_FRAC_SIMPLIFY", (5, 12, 1, 4, 0), 5, "4"),  # 8/12 only halved: 4/6
    ("E_UNCLASSIFIED", (1, 6, 1, 3, 0), 5, "5"),
    ("E_UNCLASSIFIED", (1, 3, 1, 4, 0), 0, "x"),
]

MULTIPLY_CASES = [
    ("E_FRAC_MUL_ADD", (2, 3, 3, 4), 0, "5"),
    ("E_FRAC_MUL_ADD", (2, 3, 3, 4), 1, "7"),
    ("E_FRAC_MUL_DEN", (3, 4, 1, 6), 1, "12"),   # the common denominator of 4 and 6
    ("E_FRAC_MUL_DEN", (3, 4, 3, 4), 1, "4"),    # kept the shared denominator
    ("E_FRAC_MUL_ADD", (3, 4, 1, 6), 1, "10"),
    ("E_MULT_FACT", (3, 4, 1, 6), 1, "25"),
    ("E_MULT_FACT", (6, 7, 7, 9), 0, "49"),      # 7 x 7 for 6 x 7
    ("E_FRAC_SIMPLIFY", (2, 3, 3, 4), 2, "6"),
    ("E_FRAC_SIMPLIFY", (2, 3, 3, 4), 2, "3"),   # 6/12 only halved
    ("E_UNCLASSIFIED", (2, 3, 3, 4), 2, "5"),
    ("E_UNCLASSIFIED", (2, 3, 3, 4), 0, "17"),
]


@pytest.mark.parametrize("expected,ops,step,value", ADDSUB_CASES)
def test_addsub_classifier(expected, ops, step, value):
    assert error_at("fraction_addsub", ops, step, value) == expected


@pytest.mark.parametrize("expected,ops,step,value", MULTIPLY_CASES)
def test_multiply_classifier(expected, ops, step, value):
    assert error_at("fraction_multiply", ops, step, value) == expected
