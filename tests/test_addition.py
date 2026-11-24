"""Column addition step engine and classifier (hand-checked)."""

import pytest

from stepwise.procedures import get

from helpers import error_at, judged, kinds_values

AD, CA, LD = "add_column", "carry", "lead_digit"

HAND = {
    (47, 36): [(AD, "3"), (CA, "1"), (AD, "8")],
    (25, 14): [(AD, "9"), (AD, "3")],
    (99, 1): [(AD, "0"), (CA, "1"), (AD, "0"), (LD, "1")],
    (358, 267): [(AD, "5"), (CA, "1"), (AD, "2"), (CA, "1"), (AD, "6")],
    (4096, 905): [(AD, "1"), (CA, "1"), (AD, "0"), (CA, "1"), (AD, "0"), (CA, "1"), (AD, "5")],
    (123, 456): [(AD, "9"), (AD, "7"), (AD, "5")],
    (999, 999): [(AD, "8"), (CA, "1"), (AD, "9"), (CA, "1"), (AD, "9"), (LD, "1")],
    (50, 50): [(AD, "0"), (AD, "0"), (LD, "1")],
    (1234, 4321): [(AD, "5"), (AD, "5"), (AD, "5"), (AD, "5")],
    (4321, 1234): [(AD, "5"), (AD, "5"), (AD, "5"), (AD, "5")],
    (678, 45): [(AD, "3"), (CA, "1"), (AD, "2"), (CA, "1"), (AD, "7")],
    (805, 95): [(AD, "0"), (CA, "1"), (AD, "0"), (CA, "1"), (AD, "9")],
    (64, 8): [(AD, "2"), (CA, "1"), (AD, "7")],
    (2818, 2718): [(AD, "6"), (CA, "1"), (AD, "3"), (AD, "5"), (CA, "1"), (AD, "5")],
    (500, 499): [(AD, "9"), (AD, "9"), (AD, "9")],
    (89, 76): [(AD, "5"), (CA, "1"), (AD, "6"), (LD, "1")],
}


@pytest.mark.parametrize("ops", list(HAND))
def test_hand_checked_steps(ops):
    assert kinds_values("addition", ops) == HAND[ops]


def test_unsupported_order_is_rejected():
    assert not get("addition").valid_operands((12, 345))  # the longer number goes on top


@pytest.mark.parametrize("seed", range(10))
def test_generated_problems_give_the_sum(seed):
    proc = get("addition")
    p = proc.generate_problem({}, seed=seed)
    assert proc.final_correct(p, {s.index: s.expected for s in proc.expected_steps(p)})


def test_features_and_skills():
    proc = get("addition")
    assert proc.problem((47, 36)).feature_dict() == {"carries": "one", "digits": 2, "same_length": True}
    assert proc.problem((999, 999)).feature_dict()["carries"] == "several"
    assert [s.skill for s in proc.expected_steps(proc.problem((25, 14)))] == ["add_no_carry", "add_no_carry"]
    # 2818 + 2718: ones carries out, tens takes it in, hundreds carries out, thousands takes it in
    assert [s.skill for s in proc.expected_steps(proc.problem((2818, 2718)))] == ["add_carry"] * 6
    assert [s.skill for s in proc.expected_steps(proc.problem((4321, 1234)))] == ["add_no_carry"] * 4
    p = proc.generate_problem({"carries": "several", "digits": 3}, seed=2)
    assert p.feature_dict()["carries"] == "several"


def test_follow_through_after_dropped_carry():
    # 47 + 36: carry written as 0; the tens column is then 4 + 3 + 0 = 7, right given prior.
    entries, _ = judged("addition", (47, 36), {1: "0", 2: "7"})
    assert entries[1].error_type == "E_ADD_CARRY"
    assert entries[2].correct_given_prior and not entries[2].correct_abs
    assert [i for i, e in entries.items() if e.correct_given_prior is False] == [1]


def test_ignoring_the_carry_is_one_error():
    entries, ja = judged("addition", (47, 36), {2: "7"})
    assert entries[2].error_type == "E_ADD_CARRY" and not ja.final_correct


CASES = [
    ("E_ADD_CARRY", (47, 36), 2, "7"),    # carry written but not added
    ("E_ADD_CARRY", (47, 36), 0, "13"),   # whole column sum in one box
    ("E_ADD_CARRY", (47, 36), 1, "0"),    # carry not written
    ("E_ADD_CARRY", (99, 1), 3, "0"),     # leading digit dropped
    ("E_ADD_BASIC", (25, 14), 0, "8"),
    ("E_ADD_BASIC", (4321, 1234), 0, "3"),
    ("E_PLACE_VALUE", (25, 14), 0, "6"),  # 5 + 1 (the tens digit of 14)
    ("E_PLACE_VALUE", (4321, 1234), 0, "4"),  # 1 + 3 (the tens digit of 1234)
    ("E_UNCLASSIFIED", (25, 14), 1, "9"),
    ("E_UNCLASSIFIED", (25, 14), 0, "15"),
    ("E_UNCLASSIFIED", (25, 14), 1, "x"),
    # 4321 + 1234, ones: 1 + 4 = 5. 7 is off by 2 and no neighbouring digit gives 7 -> basic
    ("E_ADD_BASIC", (4321, 1234), 0, "7"),
]


@pytest.mark.parametrize("expected,ops,step,value", CASES)
def test_classifier(expected, ops, step, value):
    assert error_at("addition", ops, step, value) == expected
