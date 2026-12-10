"""Multi-digit multiplication step engine and classifier (hand-checked)."""

import pytest

from stepwise.procedures import get

from helpers import error_at, judged, kinds_values

MD, C, SH, A = "multiply_digit", "carry", "shift", "add_column"


def k(*pairs):
    return [(kind, str(v)) for kind, v in pairs]


HAND = {
    (234, 7): k((MD, 8), (C, 2), (MD, 3), (C, 2), (MD, 16)),
    (47, 36): k((MD, 2), (C, 4), (MD, 28), (SH, 0), (MD, 1), (C, 2), (MD, 14), (A, 2), (A, 9), (A, 6), (A, 1)),
    (12, 3): k((MD, 6), (MD, 3)),
    (25, 4): k((MD, 0), (C, 2), (MD, 10)),
    (99, 9): k((MD, 1), (C, 8), (MD, 89)),
    (305, 6): k((MD, 0), (C, 3), (MD, 3), (MD, 18)),
    (21, 12): k((MD, 2), (MD, 4), (SH, 0), (MD, 1), (MD, 2), (A, 2), (A, 5), (A, 2)),
    (56, 23): k((MD, 8), (C, 1), (MD, 16), (SH, 0), (MD, 2), (C, 1), (MD, 11), (A, 8), (A, 8), (A, 2), (A, 1)),
    (111, 5): k((MD, 5), (MD, 5), (MD, 5)),
    (48, 5): k((MD, 0), (C, 4), (MD, 24)),
    (123, 4): k((MD, 2), (C, 1), (MD, 9), (MD, 4)),
    (60, 7): k((MD, 0), (MD, 42)),
    (19, 11): k((MD, 9), (MD, 1), (SH, 0), (MD, 9), (MD, 1), (A, 9), (A, 0), (A, 2)),
    (77, 8): k((MD, 6), (C, 5), (MD, 61)),
    (205, 3): k((MD, 5), (C, 1), (MD, 1), (MD, 6)),
}


@pytest.mark.parametrize("ops", list(HAND))
def test_hand_checked_steps(ops):
    assert kinds_values("multiplication", ops) == HAND[ops]


@pytest.mark.parametrize("seed", range(10))
def test_generated_problems_give_the_product(seed):
    proc = get("multiplication")
    p = proc.generate_problem({}, seed=seed)
    steps = proc.expected_steps(p)
    assert proc.final_correct(p, {s.index: s.expected for s in steps})


def test_follow_through_after_wrong_carry():
    # 234 x 7: carry written as 3 instead of 2; 3 x 7 + 3 = 24 -> 4 is right given prior
    entries, _ = judged("multiplication", (234, 7), {1: "3", 2: "4"})
    assert entries[1].error_type == "E_MULT_CARRY"
    assert entries[2].correct_given_prior and not entries[2].correct_abs


def test_no_carry_box_means_nothing_carried():
    # 13 x 3: "2" for 3 x 3 is one fact error; with no carry box nothing is carried, so 1 x 3 = 3 is right
    entries, _ = judged("multiplication", (13, 3), {0: "2"})
    assert entries[0].error_type == "E_MULT_FACT"
    assert entries[1].correct_given_prior and entries[1].error_type is None


def test_last_add_column_takes_a_longer_student_row():
    # 25 x 34 with the carry 4 instead of 1: the student's second row is 1050, so 100 + 1050 ends in "11"
    entries, ja = judged("multiplication", (25, 34), {5: "4", 6: "10", 9: "11"})
    assert entries[5].error_type == "E_MULT_CARRY"
    assert entries[6].correct_given_prior and entries[9].correct_given_prior and not ja.final_correct


CASES = [
    ("E_MULT_FACT", (234, 7), 0, "4"),
    ("E_MULT_FACT", (77, 8), 0, "3"),
    ("E_MULT_CARRY", (234, 7), 1, "3"),
    ("E_SHIFT", (47, 36), 3, "1"),
    ("E_SHIFT", (56, 23), 3, "2"),
    ("E_ADD_CARRY", (19, 11), 7, "1"),
    ("E_UNCLASSIFIED", (234, 7), 0, "999"),
    ("E_ADD_BASIC", (47, 36), 9, "5"),    # 2 + 4 with no carry in or out, written one too few: a slip
    ("E_ADD_BASIC", (47, 36), 9, "8"),
    ("E_ADD_CARRY", (47, 36), 9, "7"),    # one too many where nothing is carried: a carry that was not there
    ("E_MULT_CARRY", (234, 7), 2, "1"),   # 3 x 7 = 21 plus a carry of 0 instead of 2
    ("E_UNCLASSIFIED", (234, 7), 0, "3"), # 4 x 7 = 28, no carry in: fits no fact, and no carry is invented
]


@pytest.mark.parametrize("expected,ops,step,value", CASES)
def test_classifier(expected, ops, step, value):
    assert error_at("multiplication", ops, step, value) == expected
