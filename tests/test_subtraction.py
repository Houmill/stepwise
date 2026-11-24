"""Column subtraction step engine and classifier (hand-checked)."""

import pytest

from stepwise.procedures import get

from helpers import error_at, judged, kinds_values

RG, SC, RD = "regroup", "subtract_column", "result_digit"

HAND = {
    (503, 178): [(RG, "4"), (RG, "9"), (SC, "5"), (SC, "2"), (SC, "3")],
    (512, 178): [(RG, "0"), (SC, "4"), (RG, "4"), (SC, "3"), (SC, "3")],
    (87, 23): [(SC, "4"), (SC, "6")],
    (52, 17): [(RG, "4"), (SC, "5"), (SC, "3")],
    (400, 123): [(RG, "3"), (RG, "9"), (SC, "7"), (SC, "7"), (SC, "2")],
    (2005, 7): [(RG, "1"), (RG, "9"), (RG, "9"), (SC, "8"), (RD, "9"), (RD, "9"), (RD, "1")],
    (345, 21): [(SC, "4"), (SC, "2"), (RD, "3")],
    (61, 8): [(RG, "5"), (SC, "3"), (RD, "5")],
    (9876, 1234): [(SC, "2"), (SC, "4"), (SC, "6"), (SC, "8")],
    (4321, 1234): [(RG, "1"), (SC, "7"), (RG, "2"), (SC, "8"), (SC, "0"), (SC, "3")],
    (70, 25): [(RG, "6"), (SC, "5"), (SC, "4")],
    (302, 45): [(RG, "2"), (RG, "9"), (SC, "7"), (SC, "5"), (RD, "2")],
    (99, 10): [(SC, "9"), (SC, "8")],
    (730, 246): [(RG, "2"), (SC, "4"), (RG, "6"), (SC, "8"), (SC, "4")],
    (2500, 750): [(SC, "0"), (RG, "4"), (SC, "5"), (RG, "1"), (SC, "7"), (RD, "1")],
}


@pytest.mark.parametrize("ops", list(HAND))
def test_hand_checked_steps(ops):
    assert kinds_values("subtraction", ops) == HAND[ops]


@pytest.mark.parametrize("seed", range(10))
def test_generated_problems_give_the_difference(seed):
    proc = get("subtraction")
    p = proc.generate_problem({}, seed=seed)
    steps = proc.expected_steps(p)
    assert proc.final_correct(p, {s.index: s.expected for s in steps})


def test_features_and_constraints():
    proc = get("subtraction")
    assert proc.problem((503, 178)).feature_dict() == {"needs_regroup": "one", "regroup_across_zero": True, "digits": 3}
    assert proc.problem((512, 178)).feature_dict()["needs_regroup"] == "several"
    p = proc.generate_problem({"needs_regroup": "several", "digits": 3}, seed=1)
    assert p.feature_dict()["needs_regroup"] == "several"


def test_skills():
    steps = get("subtraction").expected_steps(get("subtraction").problem((345, 21)))
    assert [s.skill for s in steps] == ["sub_no_regroup", "sub_no_regroup", "place_value"]
    steps = get("subtraction").expected_steps(get("subtraction").problem((503, 178)))
    assert {s.skill for s in steps} == {"sub_regroup"}


def test_follow_through_after_missed_decrement():
    # 503 - 178: the hundreds digit is not decremented (5 instead of 4). The
    # hundreds column is then 5 - 1 = 4, right given prior: one error, not two.
    entries, _ = judged("subtraction", (503, 178), {0: "5", 4: "4"})
    assert entries[0].error_type == "E_SUB_REGROUP"
    assert entries[4].correct_given_prior and not entries[4].correct_abs
    assert [i for i, e in entries.items() if e.correct_given_prior is False] == [0]


CASES = [
    ("E_SUB_REGROUP", (61, 8), 1, "7"),  # smaller from larger
    ("E_SUB_REGROUP", (61, 8), 0, "6"),  # borrow without decrement
    ("E_REGROUP_ZERO", (503, 178), 1, "10"),
    ("E_REGROUP_ZERO", (503, 178), 3, "3"),
    ("E_PLACE_VALUE", (345, 21), 2, "1"),
    ("E_PLACE_VALUE", (345, 21), 1, "3"),
    ("E_SUB_BASIC", (87, 23), 0, "3"),
    ("E_SUB_BASIC", (9876, 1234), 3, "6"),
    ("E_UNCLASSIFIED", (87, 23), 0, "15"),
    ("E_UNCLASSIFIED", (52, 17), 0, "x"),
    # ambiguous: 9 - 2 = 7 is both a slip of 1 and the misaligned hundreds digit -> place value first
    ("E_PLACE_VALUE", (9876, 1234), 3, "7"),
]


@pytest.mark.parametrize("expected,ops,step,value", CASES)
def test_classifier(expected, ops, step, value):
    assert error_at("subtraction", ops, step, value) == expected
