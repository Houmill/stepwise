"""Adding and subtracting decimals to hundredths, in columns.

Operands ``(a_int, a_places, b_int, b_places, op)`` stand for ``a_int / 10**a_places`` and
``b_int / 10**b_places``; ``op`` is 0 for +, 1 for -. With ``m`` the larger number of decimal places:

1. ``align`` (only when the places differ): rewrite the number with fewer decimal places to ``m`` places
   (2.5 -> 2.50). The classic error lines up the right-hand digits instead of the points (2.5 read as 0.25).
2. The column work on the aligned whole numbers, exactly as in column addition or column subtraction
   (same step kinds, skills, carries, borrows and error types).
3. ``point``: the answer written with its decimal point.

Given prior: when the student's ``align`` entry is a different number, the columns rest on a misread number, so the
column steps and the point step have no sensible expected value (not opportunities: one misalignment is
one error, not five). Otherwise columns follow the inner procedure, and ``point`` expects the digits the
student actually wrote in the columns with the point ``m`` places from the right.

Classifier rule order
    align:   E_DEC_ALIGN (the same digits, the point elsewhere; or the right value not written out
             to ``m`` places, which ``accepts`` does not take as done) > E_UNCLASSIFIED
    columns: the inner procedure's rule order
    point:   E_DEC_POINT (the column digits, the point missing or misplaced) > E_UNCLASSIFIED
"""

from __future__ import annotations

import random
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .addition import Addition
from .base import (
    as_int,
    is_digits,
    norm,
    same,
    E_UNCLASSIFIED,
    BugModel,
    Context,
    ErrorTypeDef,
    FeatureSpec,
    Problem,
    Procedure,
    Step,
    norm,
)
from .subtraction import Subtraction

_ADD, _SUB = Addition(), Subtraction()


def fmt(n: int, places: int) -> str:
    """The decimal string of n / 10**places with exactly ``places`` decimals."""
    if places == 0:
        return str(n)
    s = str(n).rjust(places + 1, "0")
    return f"{s[:-places]}.{s[-places:]}"


def digits_only(value: Optional[str]) -> Optional[str]:
    """The digit sequence of a typed number, without point and leading zeros ('03.50' -> '35')."""
    if value is None:
        return None
    v = str(value).strip()
    if v.count(".") > 1 or not is_digits(v.replace(".", "")):
        return None
    return v.replace(".", "").lstrip("0").rstrip("0") or "0"


def _bug_right_align(problem, step, gp, prior, rng):
    if step.kind != "align":
        return None
    return step.meta["right_aligned"]


def _bug_point_shift(problem, step, gp, prior, rng):
    if step.kind != "point" or gp is None:
        return None
    ds, m = step.meta["digits"], step.meta["places"]
    options = [fmt(int(ds), p) for p in range(0, len(ds) + 1) if p != m and int(ds) > 0]
    options = [o for o in options if norm(o) != norm(gp)]
    return rng.choice(options) if options else None


def _wrap(bug: BugModel) -> BugModel:
    """An inner column bug model, called with the inner step."""
    def fn(problem, step, gp, prior, rng, _f=bug.fn):
        return _f(problem, step, gp, prior, rng) if "inner" in step.meta else None
    return BugModel(f"{bug.name}", bug.step_kinds, fn, bug.weight)


class Decimals(Procedure):
    id = "decimals"
    name = "Adding and subtracting decimals"
    experimental = True
    whole_skill = "dec_addsub"
    step_kinds = ("align", "point") + _ADD.step_kinds + _SUB.step_kinds
    skills_used = ("dec_align", "dec_point") + _ADD.skills_used + _SUB.skills_used
    error_types = (
        ErrorTypeDef("E_DEC_ALIGN", "Decimal points not lined up", "The number was rewritten with its digits in the wrong places (right edges lined up instead of the points).", ("dec_align",)),
        ErrorTypeDef("E_DEC_POINT", "Decimal point misplaced", "The answer's digits are right but the decimal point is missing or in the wrong place.", ("dec_point",)),
    ) + tuple({e.id: e for e in _ADD.error_types + _SUB.error_types if e.id != E_UNCLASSIFIED}.values()) + (
        ErrorTypeDef(E_UNCLASSIFIED, "Unclassified", "Wrong, but no rule matches.", ()),
    )
    features = (
        FeatureSpec("op", ("add", "sub"), description="addition or subtraction"),
        FeatureSpec("places_differ", (True, False), description="the two numbers have different numbers of decimal places"),
        FeatureSpec("places", (1, 2), description="decimal places of the answer"),
    )
    entry_difficulty = 4

    # --- operands -------------------------------------------------------------
    @staticmethod
    def _scaled(operands: Sequence[int]) -> Tuple[int, int, int]:
        a, pa, b, pb, _ = operands
        m = max(pa, pb)
        return a * 10 ** (m - pa), b * 10 ** (m - pb), m

    def _inner(self, operands: Sequence[int]) -> Tuple[Procedure, Problem]:
        A, B, _ = self._scaled(operands)
        inner = _ADD if operands[4] == 0 else _SUB
        return inner, inner.problem((A, B))

    def valid_operands(self, operands: Sequence[int]) -> bool:
        if len(operands) != 5:
            return False
        a, pa, b, pb, op = operands
        if op not in (0, 1) or pa not in (0, 1, 2) or pb not in (0, 1, 2) or max(pa, pb) == 0:
            return False
        if a < 1 or b < 1 or a % 10 == 0 and pa > 0 or b % 10 == 0 and pb > 0:
            return False  # no trailing zeros after the point in the problem as given
        A, B, _ = self._scaled(operands)
        inner = _ADD if op == 0 else _SUB
        return A < 100000 and inner.valid_operands((A, B))

    def random_operands(self, rng: random.Random, constraints: Dict[str, Any]) -> Tuple[int, ...]:
        op = {"add": 0, "sub": 1}.get(constraints.get("op"), rng.randint(0, 1))
        m = constraints.get("places") or rng.choice([1, 2, 2])
        pa = m
        pb = rng.randint(0, m - 1) if constraints.get("places_differ", rng.random() < 0.6) else m
        if rng.random() < 0.5:
            pa, pb = pb, pa
        a = rng.randint(10 ** pa, 10 ** (pa + rng.choice([1, 2])) - 1)
        lo = 1 if pb == 0 else 10 ** (pb - 1)
        b = rng.randint(lo, max(lo, 10 ** (pb + rng.choice([0, 1, 1])) - 1))
        if Decimal(a) / 10 ** pa < Decimal(b) / 10 ** pb:
            a, pa, b, pb = b, pb, a, pa
        return (a, pa, b, pb, op)

    def describe(self, operands: Sequence[int]) -> Dict[str, Any]:
        _, pa, _, pb, op = operands
        return {"op": "add" if op == 0 else "sub", "places_differ": pa != pb, "places": max(pa, pb)}

    def difficulty(self, problem: Problem) -> int:
        f = problem.feature_dict()
        return 3 + int(f["places_differ"]) + int(f["op"] == "sub")

    def value(self, operands: Sequence[int]) -> Decimal:
        a, pa, b, pb, op = operands
        x, y = Decimal(a) / 10 ** pa, Decimal(b) / 10 ** pb
        return x + y if op == 0 else x - y

    # --- steps ----------------------------------------------------------------
    def accepts(self, step: Step, value: Optional[str], expected: Optional[str]) -> bool:
        """``align`` asks for the number written out to ``m`` places, so the same value with fewer places
        (2.5 for 2.50) is not yet right; more places (2.500) are. Everywhere else, the same value."""
        if step.kind == "align" and value is not None and expected is not None:
            _, _, frac = str(value).strip().partition(".")
            return same(value, expected) and len(frac) >= step.meta["places"]
        return same(value, expected)

    def expected_steps(self, problem: Problem, prior_entries: Optional[Dict[int, str]] = None) -> List[Step]:
        a, pa, b, pb, op = problem.operands
        A, B, m = self._scaled(problem.operands)
        inner, ip = self._inner(problem.operands)
        steps: List[Step] = []
        misaligned = False
        if pa != pb:
            short, short_places = (a, pa) if pa < pb else (b, pb)
            steps.append(Step(0, "align", "dec_align", fmt(short * 10 ** (m - short_places), m), {
                "number": fmt(short, short_places), "places": m, "right_aligned": fmt(short, m),
                "which": "top" if pa < pb else "bottom",
            }))
            if prior_entries is not None and 0 in prior_entries:
                # a different value: the columns rest on a misread number. (The right value left
                # unpadded is a wrong align entry, but the columns can still be worked.)
                misaligned = not same(prior_entries[0], steps[0].expected)
        off = len(steps)
        inner_prior = None
        if prior_entries is not None:
            inner_prior = {i - off: v for i, v in prior_entries.items() if i >= off}
        for s in inner.expected_steps(ip, inner_prior):
            meta = dict(s.meta, inner=s.index)
            steps.append(Step(s.index + off, s.kind, s.skill, None if misaligned else s.expected, meta))
        # the point step: the column digits (as written, when given prior) with the point m places in
        cols = sorted((s for s in steps[off:] if s.kind not in ("carry", "regroup")), key=lambda s: -s.meta["col"])
        digits = str(self.value(problem.operands) * 10 ** m).split(".")[0]
        expected: Optional[str] = fmt(int(digits), m)
        if prior_entries is not None:
            written = []
            for s in cols:
                v = prior_entries.get(s.index)
                ok_digit = as_int(v) is not None and len(norm(v)) == 1  # '07' is the digit 7
                written.append(norm(v) if ok_digit else None)
            if misaligned or any(w is None for w in written):
                expected = None
            else:
                digits = str(int("".join(written)))
                expected = fmt(int(digits), m)
        steps.append(Step(len(steps), "point", "dec_point", expected, {"places": m, "digits": digits}))
        return steps

    def classify(self, step: Step, value: str, context: Context) -> str:
        if step.kind == "align":
            return "E_DEC_ALIGN" if digits_only(value) == digits_only(step.expected) else E_UNCLASSIFIED
        if step.kind == "point":
            want = digits_only(context.expected_given_prior)
            return "E_DEC_POINT" if want is not None and digits_only(value) == want else E_UNCLASSIFIED
        inner, ip = self._inner(context.problem.operands)
        off = step.index - step.meta["inner"]
        inner_steps = inner.expected_steps(ip)
        inner_prior = {i - off: v for i, v in context.prior.items() if i >= off}
        return inner.classify(inner_steps[step.meta["inner"]], value,
                              Context(ip, inner_steps, inner_prior, context.expected_given_prior))

    def final_correct(self, problem: Problem, final_values: Dict[int, str]) -> bool:
        last = len(self.expected_steps(problem)) - 1
        v = (final_values.get(last) or "").strip()
        if digits_only(v) is None:
            return False
        return Decimal(v if v[0] != "." else "0" + v) == self.value(problem.operands)

    def layout(self, problem: Problem) -> Dict[str, Any]:
        a, pa, b, pb, op = problem.operands
        A, B, m = self._scaled(problem.operands)
        steps = self.expected_steps(problem)
        n = max(len(str(A)), len(str(B))) + 1  # +1 for a carry out of the left column
        cols = n + 2  # operator column, digits, the point column
        point_c = cols - 1 - m

        def gc(c: int) -> int:  # digit column (ones = 0 of the scaled number) to grid column
            return cols - 1 - c if c < m else cols - 2 - c

        cells: List[Dict[str, Any]] = []
        r0 = 0
        if steps[0].kind == "align":  # "2.5 =" then a box for 2.50
            cells.append({"r": 0, "c": 0, "text": f"{steps[0].meta['number']} =", "w": max(2, cols - 4), "role": "label"})
            cells.append({"r": 0, "c": max(2, cols - 4), "step": 0, "w": min(4, cols - 2)})
            r0 = 1
        # each number as the problem gives it (2.5, not 2.50): the grid lines up the points but does not
        # fill in the missing places, which is what the align step asks for
        for row, num, places in ((r0 + 1, A, pa), (r0 + 2, B, pb)):
            s = str(num).rjust(m + 1, "0")
            for k, ch in enumerate(reversed(s)):
                if k >= m - places:
                    cells.append({"r": row, "c": gc(k), "text": ch})
            if places:
                cells.append({"r": row, "c": point_c, "text": "."})
        cells.append({"r": r0 + 2, "c": 0, "text": "+" if op == 0 else "−", "role": "op"})
        for s in steps:
            if "inner" not in s.meta:
                continue
            if s.kind in ("carry", "regroup"):
                cells.append({"r": r0, "c": gc(s.meta["col"]), "step": s.index, "w": 1, "role": "carry" if s.kind == "carry" else "borrow"})
            else:
                cells.append({"r": r0 + 3, "c": gc(s.meta["col"]), "step": s.index, "w": 1})
        cells.append({"r": r0 + 3, "c": point_c, "text": "."})
        cells.append({"r": r0 + 4, "c": 0, "text": "=", "role": "op"})
        cells.append({"r": r0 + 4, "c": 1, "step": steps[-1].index, "w": cols - 1})
        lines = [{"type": "h", "r": r0 + 3, "c0": 0, "c1": cols}]
        return {"rows": r0 + 5, "cols": cols, "cells": cells, "lines": lines}

    bug_models = (
        BugModel("right_edges_aligned", ("align",), _bug_right_align, 2.0),
        BugModel("point_misplaced", ("point",), _bug_point_shift, 2.0),
    ) + tuple(_wrap(b) for b in _ADD.bug_models + _SUB.bug_models if b.name != "random") + (
        BugModel("random", ("align", "point") + _ADD.step_kinds + _SUB.step_kinds,
                 lambda p, s, gp, pr, rng: str(rng.randint(10, 99)), 0.0),
    )
