"""Multi-digit column subtraction (2 to 4 digits), with and without regrouping.

Columns are processed right to left. When a column needs to borrow, the student
first writes the new value of each lending digit in the borrow row (one
``regroup`` step per changed digit, leftmost first; a zero that is borrowed
across becomes 9), then the column's result digit.

Step kinds
    regroup          new top digit after lending        -> sub_regroup
    subtract_column  result digit where both rows have a digit
                     (sub_regroup if the column lends or borrows, else sub_no_regroup)
    result_digit     result digit where only the top row has a digit
                     (sub_regroup if the column lends, else place_value)

Classifier rule order
    regroup step:   E_REGROUP_ZERO (the lending digit was a 0) > E_SUB_REGROUP > E_UNCLASSIFIED
    column step:    if the column takes part in regrouping:
                        E_REGROUP_ZERO (column inside a borrow-across-zero chain) > E_SUB_REGROUP
                    else:
                        E_PLACE_VALUE (top digit minus a neighbouring column's bottom digit,
                                       or any wrong digit in a result_digit column)
                        > E_SUB_BASIC (off by 1 or 2) > E_UNCLASSIFIED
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


def _bug_no_decrement(problem, step, gp, prior, rng):
    if step.kind == "regroup":
        orig = step.meta["orig_top"]
        return str(orig) if str(orig) != gp else None
    return None


def _bug_regroup_zero(problem, step, gp, prior, rng):
    if step.kind == "regroup" and step.meta["orig_top"] == 0:
        return rng.choice(["10", "0"])
    return None


def _bug_sfl(problem, step, gp, prior, rng):
    if step.kind not in ("subtract_column",) or not step.meta.get("borrowed"):
        return None
    v = abs(step.meta["orig_top"] - step.meta["bottom"])
    return str(v) if str(v) != gp else None


def _bug_forgot_lent(problem, step, gp, prior, rng):
    """Uses the original top digit although this column lent."""
    if not step.meta.get("lent") or step.meta.get("chain_zero"):
        return None
    v = step.meta["orig_top"] - (step.meta["bottom"] or 0) + (10 if step.meta.get("borrowed") else 0)
    return str(v) if 0 <= v <= 9 and str(v) != gp else None


def _bug_slip(problem, step, gp, prior, rng):
    v = as_int(gp)
    if v is None:
        return None
    w = v + rng.choice([-1, 1])
    if w < 0 or w > 9:
        w = v + 1 if v < 9 else v - 1
    return str(w)


def _bug_misalign(problem, step, gp, prior, rng):
    nb = step.meta.get("neighbour_bottoms") or []
    t = step.meta.get("top_used")
    if t is None:
        return None
    opts = [str(t - b) for b in nb if 0 <= t - b <= 9 and str(t - b) != gp]
    return rng.choice(opts) if opts else None


def _bug_random(problem, step, gp, prior, rng):
    return str(rng.randint(10, 99))


class Subtraction(Procedure):
    id = "subtraction"
    name = "Multi-digit subtraction"
    whole_skill = "multi_subtraction"
    step_kinds = ("regroup", "subtract_column", "result_digit")
    skills_used = ("sub_no_regroup", "sub_regroup", "place_value")
    error_types = (
        ErrorTypeDef("E_SUB_BASIC", "Subtraction slip", "A subtraction that needs no regrouping is wrong.", ("sub_no_regroup",)),
        ErrorTypeDef("E_SUB_REGROUP", "Regrouping missed", "A subtraction that needs regrouping is wrong, including the smaller-from-larger pattern.", ("sub_regroup",)),
        ErrorTypeDef("E_REGROUP_ZERO", "Borrow across zero", "A borrow across a zero digit is wrong.", ("sub_regroup",)),
        ErrorTypeDef("E_PLACE_VALUE", "Digits misaligned", "A digit was taken from the wrong column, or copied down wrongly.", ("place_value",)),
        ErrorTypeDef(E_UNCLASSIFIED, "Unclassified", "Wrong, but no rule matches.", ()),
    )
    features = (
        FeatureSpec("needs_regroup", ("none", "one", "several"), description="how many columns borrow"),
        FeatureSpec("regroup_across_zero", (True, False), description="a borrow crosses a zero digit"),
        FeatureSpec("digits", (2, 3, 4), description="digits in the top number"),
    )
    entry_difficulty = 3

    def valid_operands(self, operands: Sequence[int]) -> bool:
        if len(operands) != 2:
            return False
        a, b = operands
        if not (10 <= a <= 9999 and 1 <= b < a):
            return False
        n = len(str(a))
        return a - b >= 10 ** (n - 1)

    def random_operands(self, rng: random.Random, constraints: Dict[str, Any]) -> Tuple[int, ...]:
        n = constraints.get("digits") or rng.choice([2, 3, 3, 4])
        a = rng.randint(10 ** (n - 1), 10 ** n - 1)
        if constraints.get("regroup_across_zero") and n >= 3 and rng.random() < 0.6:
            s = list(str(a))
            s[rng.randint(1, n - 2)] = "0"
            a = int("".join(s))
        nb = rng.choice([n, n, n - 1]) if n > 2 else n
        nb = max(1, nb)
        b = rng.randint(10 ** (nb - 1) if nb > 1 else 1, 10 ** nb - 1)
        return (a, b)

    def _columns(self, a: int, b: int):
        da, db = digits_of(a), digits_of(b)
        n = len(da)
        eff = list(da)
        boxes: Dict[int, Dict[str, Any]] = {}
        order: List[Tuple[str, int]] = []
        borrowed = [False] * n
        lent = [False] * n
        chain_zero = [False] * n
        for c in range(n):
            bot = db[c] if c < len(db) else None
            if bot is not None and eff[c] < bot:
                j = c + 1
                while eff[j] == 0:
                    j += 1
                eff[j] -= 1
                lent[j] = True
                for k in range(j - 1, c, -1):
                    eff[k] = 9
                    lent[k] = True
                    borrowed[k] = True
                    chain_zero[k] = True
                for k in range(j, c, -1):
                    boxes[k] = {"value": eff[k], "orig_top": da[k], "zero": da[k] == 0}
                    order.append(("regroup", k))
                eff[c] += 10
                borrowed[c] = True
            order.append(("column", c))
        return da, db, eff, boxes, order, borrowed, lent, chain_zero

    def describe(self, operands: Sequence[int]) -> Dict[str, Any]:
        a, b = operands
        da, db, eff, boxes, order, borrowed, lent, chain_zero = self._columns(a, b)
        nb = sum(1 for c in range(len(da)) if borrowed[c] and not chain_zero[c])
        return {
            "needs_regroup": "none" if nb == 0 else ("one" if nb == 1 else "several"),
            "regroup_across_zero": any(chain_zero),
            "digits": len(da),
        }

    def difficulty(self, problem: Problem) -> int:
        f = problem.feature_dict()
        return f["digits"] + (0 if f["needs_regroup"] == "none" else 1)

    def expected_steps(self, problem: Problem, prior_entries: Optional[Dict[int, str]] = None) -> List[Step]:
        a, b = problem.operands
        da, db, eff, boxes, order, borrowed, lent, chain_zero = self._columns(a, b)
        prior = prior_entries
        steps: List[Step] = []
        box_index: Dict[int, int] = {}
        for kind, c in order:
            idx = len(steps)
            if kind == "regroup":
                bx = boxes[c]
                box_index[c] = idx
                steps.append(Step(idx, "regroup", "sub_regroup", str(bx["value"]),
                                  {"col": c, "orig_top": bx["orig_top"]}))
                continue
            bot = db[c] if c < len(db) else None
            involved = borrowed[c] or lent[c]
            if bot is None:
                skind = "result_digit"
                skill = "sub_regroup" if involved else "place_value"
            else:
                skind = "subtract_column"
                skill = "sub_regroup" if involved else "sub_no_regroup"
            # top digit as the student has it: their borrow-row entry if any, else the original
            # (or the correct borrowed value when they left the box empty)
            if c in box_index:
                t = None
                if prior is not None:
                    t = as_int(prior.get(box_index[c]))
                if t is None:
                    t = boxes[c]["value"]
            else:
                t = da[c]
            plus = 10 if (borrowed[c] and not chain_zero[c]) else 0
            top_used = t + plus
            val = top_used - (bot or 0)
            expected = str(val) if 0 <= val <= 9 else None
            if prior is None:
                expected = str(eff[c] - (bot or 0))
            neighbours = [db[x] for x in (c - 1, c + 1) if 0 <= x < len(db) and x != c]
            steps.append(Step(idx, skind, skill, expected, {
                "col": c, "orig_top": da[c], "bottom": bot, "borrowed": borrowed[c], "lent": lent[c],
                "chain_zero": chain_zero[c], "top_used": top_used, "neighbour_bottoms": neighbours,
            }))
        return steps

    def classify(self, step: Step, value: str, context: Context) -> str:
        v = as_int(value)
        if step.kind == "regroup":
            if v is None or v > 10:
                return E_UNCLASSIFIED
            return "E_REGROUP_ZERO" if step.meta["orig_top"] == 0 else "E_SUB_REGROUP"
        if v is None or v > 9:
            return E_UNCLASSIFIED
        g = self.expected_steps(context.problem, context.prior)[step.index]
        m = g.meta
        if m["borrowed"] or m["lent"]:
            return "E_REGROUP_ZERO" if m["chain_zero"] else "E_SUB_REGROUP"
        if step.kind == "result_digit":
            return "E_PLACE_VALUE"
        t = m["top_used"]
        if any(t - nb == v for nb in m["neighbour_bottoms"]):
            return "E_PLACE_VALUE"
        exp = as_int(g.expected)
        if exp is not None and abs(v - exp) <= 2:
            return "E_SUB_BASIC"
        return E_UNCLASSIFIED

    def final_correct(self, problem: Problem, final_values: Dict[int, str]) -> bool:
        steps = self.expected_steps(problem)
        cols = sorted((s for s in steps if s.kind != "regroup"), key=lambda s: -s.meta["col"])
        written = joined_digits([final_values.get(s.index) for s in cols])
        a, b = problem.operands
        return is_digits(written) and int(written) == a - b

    def layout(self, problem: Problem) -> Dict[str, Any]:
        a, b = problem.operands
        sa, sb = str(a), str(b)
        n = len(sa)
        cols = n + 1
        col = lambda c: cols - 1 - c  # noqa: E731  (column c, ones = 0, to grid column)
        cells: List[Dict[str, Any]] = []
        for i, ch in enumerate(sa):
            cells.append({"r": 1, "c": 1 + i, "text": ch})
        cells.append({"r": 2, "c": 0, "text": "−", "role": "op"})
        for i, ch in enumerate(sb):
            cells.append({"r": 2, "c": cols - len(sb) + i, "text": ch})
        for st in self.expected_steps(problem):
            if st.kind == "regroup":
                cells.append({"r": 0, "c": col(st.meta["col"]), "step": st.index, "w": 1, "role": "borrow"})
            else:
                cells.append({"r": 3, "c": col(st.meta["col"]), "step": st.index, "w": 1})
        lines = [{"type": "h", "r": 3, "c0": 0, "c1": cols}]
        return {"rows": 4, "cols": cols, "cells": cells, "lines": lines}

    bug_models = (
        BugModel("borrow_no_decrement", ("regroup",), _bug_no_decrement, 1.0),
        BugModel("borrow_across_zero", ("regroup",), _bug_regroup_zero, 2.0),
        BugModel("smaller_from_larger", ("subtract_column",), _bug_sfl, 2.0),
        BugModel("forgot_lent_digit", ("subtract_column", "result_digit"), _bug_forgot_lent, 1.0),
        BugModel("misaligned_column", ("subtract_column", "result_digit"), _bug_misalign, 0.6),
        BugModel("subtraction_slip", ("subtract_column", "regroup", "result_digit"), _bug_slip, 0.5),
        BugModel("random", ("regroup", "subtract_column", "result_digit"), _bug_random, 0.0),
    )
