"""Adding and subtracting decimals (hand-checked). Operands: (a, a_places, b, b_places, op 0=+ 1=-)."""

import pytest

from stepwise.procedures import get
from stepwise.procedures.base import norm, same

from helpers import error_at, judged, kinds_values

AL, PT = "align", "point"
AD, CA, LD = "add_column", "carry", "lead_digit"
RG, SC, RD = "regroup", "subtract_column", "result_digit"

HAND = {
    (125, 1, 375, 2, 0): [(AL, "12.50"), (AD, "5"), (AD, "2"), (CA, "1"), (AD, "6"), (AD, "1"), (PT, "16.25")],  # 12.5 + 3.75
    (42, 1, 13, 1, 0): [(AD, "5"), (AD, "5"), (PT, "5.5")],                                                    # 4.2 + 1.3
    (7, 0, 235, 2, 1): [(AL, "7.00"), (RG, "6"), (RG, "9"), (SC, "5"), (SC, "6"), (SC, "4"), (PT, "4.65")],    # 7 - 2.35
    (5, 1, 25, 2, 0): [(AL, "0.50"), (AD, "5"), (AD, "7"), (PT, "0.75")],                                      # 0.5 + 0.25
    (36, 1, 18, 1, 1): [(RG, "2"), (SC, "8"), (SC, "1"), (PT, "1.8")],                                         # 3.6 - 1.8
    (1507, 2, 26, 1, 0): [(AL, "2.60"), (AD, "7"), (AD, "6"), (AD, "7"), (AD, "1"), (PT, "17.67")],           # 15.07 + 2.6
    (999, 2, 1, 2, 0): [(AD, "0"), (CA, "1"), (AD, "0"), (CA, "1"), (AD, "0"), (LD, "1"), (PT, "10.00")],     # 9.99 + 0.01
    (54, 1, 2, 0, 1): [(AL, "2.0"), (SC, "4"), (SC, "3"), (PT, "3.4")],                                        # 5.4 - 2
    (825, 2, 35, 1, 1): [(AL, "3.50"), (SC, "5"), (RG, "7"), (SC, "7"), (SC, "4"), (PT, "4.75")],             # 8.25 - 3.5
    (345, 2, 12, 1, 0): [(AL, "1.20"), (AD, "5"), (AD, "6"), (AD, "4"), (PT, "4.65")],                        # 3.45 + 1.2
    (63, 1, 29, 1, 0): [(AD, "2"), (CA, "1"), (AD, "9"), (PT, "9.2")],                                         # 6.3 + 2.9
    (205, 1, 75, 2, 1): [(AL, "20.50"), (RG, "4"), (SC, "5"), (RG, "1"), (RG, "9"), (SC, "7"), (RD, "9"), (RD, "1"), (PT, "19.75")],  # 20.5 - 0.75
    (26, 1, 7, 1, 0): [(AD, "3"), (CA, "1"), (AD, "3"), (PT, "3.3")],                                          # 2.6 + 0.7
    (4, 0, 8, 2, 0): [(AL, "4.00"), (AD, "8"), (AD, "0"), (AD, "4"), (PT, "4.08")],                           # 4 + 0.08
    (6234, 2, 567, 2, 1): [(RG, "2"), (SC, "7"), (RG, "1"), (SC, "6"), (RG, "5"), (SC, "6"), (RD, "5"), (PT, "56.67")],  # 62.34 - 5.67
}


@pytest.mark.parametrize("ops", list(HAND))
def test_hand_checked_steps(ops):
    assert kinds_values("decimals", ops) == HAND[ops]


def test_unsupported():
    proc = get("decimals")
    assert not proc.valid_operands((105, 1, 75, 2, 1))  # 10.5 - 0.75 = 9.75: leading zero column
    assert not proc.valid_operands((42, 0, 13, 0, 0))   # no decimals at all
    assert not proc.valid_operands((420, 2, 13, 1, 0))  # 4.20 written with a trailing zero


def test_norm_of_decimals():
    assert norm("03.50") == "3.5" and norm("4.0") == "4" and norm(".5") == "0.5" and norm("7.") == "7"
    assert same("2.50", "2.5") and not same("2.5", "0.25") and norm("1.2.3") == "1.2.3"


@pytest.mark.parametrize("seed", range(15))
def test_generated_problems_are_solved(seed):
    proc = get("decimals")
    p = proc.generate_problem({}, seed=seed)
    assert proc.final_correct(p, {s.index: s.expected for s in proc.expected_steps(p)})


def test_features_and_skills():
    proc = get("decimals")
    assert proc.problem((7, 0, 235, 2, 1)).feature_dict() == {"op": "sub", "places_differ": True, "places": 2}
    skills = [s.skill for s in proc.expected_steps(proc.problem((125, 1, 375, 2, 0)))]
    assert skills == ["dec_align", "add_no_carry", "add_carry", "add_carry", "add_carry", "add_no_carry", "dec_point"]
    p = proc.generate_problem({"op": "sub", "places_differ": True}, seed=3)
    assert p.feature_dict()["op"] == "sub" and p.feature_dict()["places_differ"]


def test_misaligned_number_is_one_error():
    # 12.5 + 3.75 with 12.5 rewritten as 1.25 (right edges lined up): the columns rest on a misread
    # number, so they are not opportunities; the point step neither.
    entries, ja = judged("decimals", (125, 1, 375, 2, 0), {0: "1.25"})
    assert entries[0].error_type == "E_DEC_ALIGN"
    assert all(entries[i].correct_given_prior is None for i in range(1, 7))
    assert [i for i, e in entries.items() if e.correct_given_prior is False] == [0]


def test_point_follows_the_written_digits():
    # 4.2 + 1.3 with the ones column written as 6: the point step expects 5.6, given prior
    entries, ja = judged("decimals", (42, 1, 13, 1, 0), {0: "6", 2: "5.6"})
    assert entries[0].error_type == "E_ADD_BASIC"
    assert entries[2].correct_given_prior and not entries[2].correct_abs and not ja.final_correct


def test_trailing_zeros_are_fine():
    entries, ja = judged("decimals", (999, 2, 1, 2, 0), {6: "10"})
    assert entries[6].correct_given_prior and ja.final_correct


CASES = [
    ("E_DEC_ALIGN", (125, 1, 375, 2, 0), 0, "1.25"),
    ("E_DEC_ALIGN", (4, 0, 8, 2, 0), 0, "0.04"),
    ("E_UNCLASSIFIED", (125, 1, 375, 2, 0), 0, "12.05"),
    ("E_DEC_POINT", (42, 1, 13, 1, 0), 2, "55"),
    ("E_DEC_POINT", (42, 1, 13, 1, 0), 2, "0.55"),
    ("E_DEC_POINT", (125, 1, 375, 2, 0), 6, "162.5"),
    ("E_UNCLASSIFIED", (42, 1, 13, 1, 0), 2, "5.4"),
    ("E_ADD_CARRY", (125, 1, 375, 2, 0), 2, "12"),  # whole column sum, inside the column work
    ("E_SUB_REGROUP", (36, 1, 18, 1, 1), 1, "2"),   # smaller from larger: |6 - 8|
    ("E_REGROUP_ZERO", (7, 0, 235, 2, 1), 2, "10"),
]


@pytest.mark.parametrize("expected,ops,step,value", CASES)
def test_classifier(expected, ops, step, value):
    assert error_at("decimals", ops, step, value) == expected


def test_align_needs_the_number_written_out_to_the_places():
    """2.5 for 2.50 is the same value but not the step: it must not earn credit for aligning."""
    from stepwise.procedures import get
    from stepwise.procedures.base import Context
    d = get("decimals")
    p = d.problem((25, 1, 375, 2, 0))  # 2.5 + 3.75
    steps = d.expected_steps(p)
    align = steps[0]
    assert align.kind == "align" and align.expected == "2.50"
    assert [d.accepts(align, v, align.expected) for v in ("2.50", "02.50", "2.500", "2.5", "0.25")] == \
        [True, True, True, False, False]
    assert d.classify(align, "2.5", Context(p, steps, {}, align.expected)) == "E_DEC_ALIGN"
    # the value is right, so the columns can still be worked; a different value makes them unanswerable
    assert d.expected_steps(p, {0: "2.5"})[1].expected == steps[1].expected
    assert d.expected_steps(p, {0: "0.25"})[1].expected is None


def test_the_grid_does_not_show_the_aligned_number():
    from stepwise.procedures import get
    d = get("decimals")
    lay = d.layout(d.problem((25, 1, 375, 2, 0)))
    row = lambda r: "".join(c["text"] for c in sorted((c for c in lay["cells"] if c["r"] == r and "text" in c and c.get("role") is None), key=lambda c: c["c"]))
    assert row(2) == "2.5" and row(3) == "3.75"
    lay = d.layout(d.problem((7, 0, 235, 2, 1)))  # 7 - 2.35: a whole number has no point
    assert "".join(c["text"] for c in lay["cells"] if c["r"] == 2 and "text" in c) == "7"
