"""Multi-digit column addition (2 to 4 digits), with and without carrying.

Columns are processed right to left. In each column the student writes the result digit, then, when the
column sum is ten or more, the carry above the next column. A carry out of the leftmost column is written
directly as the leading result digit.

Step kinds
    add_column    result digit of a column      -> add_carry if the column takes or gives a carry,
                                                    else add_no_carry
    carry         carry written above the next column           -> add_carry
    lead_digit    leading result digit (the final carry)        -> add_carry

Given prior: a column uses the carry the student actually wrote above it (an empty or unreadable carry box
counts as the correct carry); a carry and the leading digit follow from the column sum the student's own
carries give. So one dropped carry is one error, not two.

Classifier rule order
    carry, lead_digit:   E_ADD_CARRY
    add_column:          if the column takes or gives a carry:
                             E_ADD_CARRY (any wrong digit; includes ignoring the carry in and
                                          writing the whole two-digit sum)
                         else:
                             E_PLACE_VALUE (top digit plus a neighbouring column's bottom digit)
                             > E_ADD_BASIC (off by 1 or 2) > E_UNCLASSIFIED
"""

from __future__ import annotations

import random
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .base import (
    is_digits,
    joined_digits,
    E_UNCLASSIFIED,
    BugModel,
    Context,
    ErrorTypeDef,
    FeatureSpec,
    Problem,
    Procedure,
    Step,
    as_int,
    digits_of,
)


def _bug_ignore_carry(problem, step, gp, prior, rng):
    """Adds the column without the carry it received."""
    if step.kind != "add_column" or not step.meta.get("carry_in_used"):
        return None
    v = (step.meta["top"] + step.meta["bottom"]) % 10
    return str(v) if str(v) != gp else None


def _bug_whole_sum(problem, step, gp, prior, rng):
    """Writes the whole column sum (e.g. 13) in the result box."""
    if step.kind != "add_column" or not step.meta.get("carry_out"):
        return None
    return str(step.meta["column_sum"])


def _bug_no_carry(problem, step, gp, prior, rng):
    if step.kind in ("carry", "lead_digit"):
        return "0"
    return None


def _bug_misalign(problem, step, gp, prior, rng):
    if step.kind != "add_column":
        return None
    t = step.meta["top"]
    opts = [str((t + b + step.meta.get("carry_in_used", 0)) % 10) for b in step.meta["neighbour_bottoms"]]
    opts = [o for o in opts if o != gp]
    return rng.choice(opts) if opts else None


def _bug_slip(problem, step, gp, prior, rng):
    v = as_int(gp)
    if v is None or step.kind != "add_column":
        return None
    w = v + rng.choice([-1, 1])
    if w < 0 or w > 9:
        w = v + 1 if v < 9 else v - 1
    return str(w)


def _bug_random(problem, step, gp, prior, rng):
    return str(rng.randint(10, 99))


class Addition(Procedure):
    id = "addition"
    name = "Column addition"
    experimental = True
    whole_skill = "multi_addition"
    step_kinds = ("add_column", "carry", "lead_digit")
    skills_used = ("add_no_carry", "add_carry")
    error_types = (
        ErrorTypeDef("E_ADD_BASIC", "Addition slip", "A column addition without carrying is wrong.", ("add_no_carry",)),
        ErrorTypeDef("E_ADD_CARRY", "Carrying error", "A column addition that takes or gives a carry is wrong (including adding the rows of a multiplication).", ("add_carry",)),
        ErrorTypeDef("E_PLACE_VALUE", "Digits misaligned", "A digit was taken from the wrong column, or copied down wrongly.", ("place_value",)),
        ErrorTypeDef(E_UNCLASSIFIED, "Unclassified", "Wrong, but no rule matches.", ()),
    )
    features = (
        FeatureSpec("carries", ("none", "one", "several"), description="how many columns carry"),
        FeatureSpec("digits", (2, 3, 4), description="digits in the longer number"),
        FeatureSpec("same_length", (True, False), description="both numbers have the same number of digits"),
    )
    entry_difficulty = 3

    def valid_operands(self, operands: Sequence[int]) -> bool:
        if len(operands) != 2:
            return False
        a, b = operands
        return 10 <= a <= 9999 and 1 <= b and len(str(b)) <= len(str(a))  # the longer number on top

    def random_operands(self, rng: random.Random, constraints: Dict[str, Any]) -> Tuple[int, ...]:
        n = constraints.get("digits") or rng.choice([2, 3, 3, 4])
        a = rng.randint(10 ** (n - 1), 10 ** n - 1)
        nb = n if constraints.get("same_length", rng.random() < 0.6) else max(1, n - 1)
        b = rng.randint(10 ** (nb - 1) if nb > 1 else 1, 10 ** nb - 1)
        return (a, b)

    def _carries(self, a: int, b: int) -> List[int]:
        """Carry out of each column (ones = 0) in the correct solution."""
        da, db = digits_of(a), digits_of(b)
        out, c = [], 0
        for i in range(len(da)):
            s = da[i] + (db[i] if i < len(db) else 0) + c
            c = s // 10
            out.append(c)
        return out

    def describe(self, operands: Sequence[int]) -> Dict[str, Any]:
        a, b = operands
        n = sum(self._carries(a, b))
        return {"carries": "none" if n == 0 else ("one" if n == 1 else "several"),
                "digits": len(str(a)), "same_length": len(str(a)) == len(str(b))}

    def difficulty(self, problem: Problem) -> int:
        f = problem.feature_dict()
        return f["digits"] + (0 if f["carries"] == "none" else 1)

    def expected_steps(self, problem: Problem, prior_entries: Optional[Dict[int, str]] = None) -> List[Step]:
        a, b = problem.operands
        da, db = digits_of(a), digits_of(b)
        carries = self._carries(a, b)
        n = len(da)
        steps: List[Step] = []
        carry_box: Dict[int, int] = {}  # column receiving the carry -> step index of its carry box
        for c in range(n):
            top, bot = da[c], (db[c] if c < len(db) else 0)
            cin_correct = carries[c - 1] if c > 0 else 0
            cin = cin_correct  # no carry box: nothing written, nothing carried
            if prior_entries is not None and c in carry_box:
                w = as_int(prior_entries.get(carry_box[c]))
                cin = w if w is not None and w <= 9 else cin_correct
            col_sum = top + bot + cin
            involved = cin_correct > 0 or carries[c] > 0
            neighbours = [db[x] for x in (c - 1, c + 1) if 0 <= x < len(db)]
            steps.append(Step(len(steps), "add_column", "add_carry" if involved else "add_no_carry", str(col_sum % 10), {
                "col": c, "top": top, "bottom": bot, "carry_in_used": cin, "carry_out": carries[c] > 0,
                "column_sum": col_sum, "involved": involved, "neighbour_bottoms": neighbours,
            }))
            if carries[c] > 0:
                if c < n - 1:
                    carry_box[c + 1] = len(steps)
                    steps.append(Step(len(steps), "carry", "add_carry", str(col_sum // 10), {"col": c + 1}))
                else:
                    steps.append(Step(len(steps), "lead_digit", "add_carry", str(col_sum // 10), {"col": n}))
        if prior_entries is None:
            return steps
        # given prior: a carry that the student's own column sum does not produce has no sensible value of 0
        for s in steps:
            if s.kind in ("carry", "lead_digit") and s.expected == "0":
                s.expected = None
        return steps

    def classify(self, step: Step, value: str, context: Context) -> str:
        if step.kind in ("carry", "lead_digit"):
            return "E_ADD_CARRY"
        v = as_int(value)
        g = self.expected_steps(context.problem, context.prior)[step.index]
        m = g.meta
        if m["involved"]:
            return "E_ADD_CARRY" if v is not None else E_UNCLASSIFIED
        if v is None or v > 9:
            return E_UNCLASSIFIED
        if any((m["top"] + nb + m["carry_in_used"]) % 10 == v for nb in m["neighbour_bottoms"]):
            return "E_PLACE_VALUE"
        exp = as_int(g.expected)
        if exp is not None and abs(v - exp) <= 2:
            return "E_ADD_BASIC"
        return E_UNCLASSIFIED

    def final_correct(self, problem: Problem, final_values: Dict[int, str]) -> bool:
        steps = self.expected_steps(problem)
        cols = sorted((s for s in steps if s.kind in ("add_column", "lead_digit")), key=lambda s: -s.meta["col"])
        written = joined_digits([final_values.get(s.index) for s in cols])
        a, b = problem.operands
        return is_digits(written) and int(written) == a + b

    def layout(self, problem: Problem) -> Dict[str, Any]:
        a, b = problem.operands
        sa, sb = str(a), str(b)
        n = len(sa)
        cols = n + 2  # operator column, a possible leading digit, then n digits
        col = lambda c: cols - 1 - c  # noqa: E731
        cells: List[Dict[str, Any]] = []
        for i, ch in enumerate(sa):
            cells.append({"r": 1, "c": cols - n + i, "text": ch})
        cells.append({"r": 2, "c": 0, "text": "+", "role": "op"})
        for i, ch in enumerate(sb):
            cells.append({"r": 2, "c": cols - len(sb) + i, "text": ch})
        for st in self.expected_steps(problem):
            if st.kind == "carry":
                cells.append({"r": 0, "c": col(st.meta["col"]), "step": st.index, "w": 1, "role": "carry"})
            else:
                cells.append({"r": 3, "c": col(st.meta["col"]), "step": st.index, "w": 1})
        return {"rows": 4, "cols": cols, "cells": cells, "lines": [{"type": "h", "r": 3, "c0": 0, "c1": cols}]}

    bug_models = (
        BugModel("ignore_carry_in", ("add_column",), _bug_ignore_carry, 2.0),
        BugModel("whole_column_sum", ("add_column",), _bug_whole_sum, 1.0),
        BugModel("carry_not_written", ("carry", "lead_digit"), _bug_no_carry, 1.0),
        BugModel("misaligned_column", ("add_column",), _bug_misalign, 0.6),
        BugModel("addition_slip", ("add_column",), _bug_slip, 0.5),
        BugModel("random", ("add_column", "carry", "lead_digit"), _bug_random, 0.0),
    )
