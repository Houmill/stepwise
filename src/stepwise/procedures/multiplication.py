"""Multi-digit multiplication: 2 or 3 digits by 1 or 2 digits (standard algorithm).

For each multiplier digit (ones first) one partial-product row is written right
to left. In row 2 the student first writes the placeholder zero (``shift``).
Each ``multiply_digit`` writes one digit of the row (the leftmost writes the full
remaining number); when a product carries, the carry digit is written above the
next column (``carry``). With a 2-digit multiplier the rows are then summed column
by column (``add_column``).

Step kinds and skills
    multiply_digit  -> mult_carry when a carry is added in, else
                       mult_facts_high (a factor >= 6) / mult_facts_low
    carry           -> mult_carry
    shift           -> partial_products
    add_column      -> add_carry when the column carries in or out, else partial_products

Classifier rule order
    multiply_digit: E_MULT_CARRY (carry dropped) > E_MULT_FACT (a neighbouring fact, carry
                    added correctly) > E_MULT_CARRY (wrong carry added: any carry on the last, whole-number
                    step; only the carry one off on a single digit) > E_UNCLASSIFIED
    carry:          E_MULT_CARRY > E_UNCLASSIFIED
    shift:          E_SHIFT (anything but 0)
    add_column:     E_ADD_CARRY (carry ignored; off by 1 or 2 in a column that takes or gives a carry;
                    one too many in a column without a carry) > E_ADD_ROWS (otherwise off by 1 or 2
                    in a column without a carry; that column counts for partial_products) > E_UNCLASSIFIED
"""

from __future__ import annotations

import random
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ._arith import plausible_products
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


def _facts(x: int, y: int) -> str:
    return "mult_facts_high" if max(x, y) >= 6 else "mult_facts_low"


def _infer_product(raw: int, cin: int, written: Optional[int], last: bool) -> int:
    """The product a student most plausibly computed, given the digit they wrote."""
    true = raw + cin
    if written is None:
        return true
    if last:
        return written
    if written == true % 10:
        return true
    cands = sorted(plausible_products_with_carry(raw, cin), key=lambda p: (abs(p - true), p))
    for p in cands:
        if p % 10 == written:
            return p
    return true


def plausible_products_with_carry(raw: int, cin: int) -> List[int]:
    out = set()
    # raw = x*y; recover factors is not needed: neighbours of raw by +-1 of either factor
    for v in _neighbours_of(raw):
        out.add(v + cin)
    return sorted(out)


def _neighbours_of(raw: int) -> List[int]:
    # all products a*b near raw for single digits a, b
    res = set()
    for a in range(0, 10):
        for b in range(0, 10):
            if a * b == raw:
                res |= plausible_products(a, b)
    return sorted(res)


class Multiplication(Procedure):
    id = "multiplication"
    name = "Multi-digit multiplication"
    whole_skill = "multi_multiplication"
    step_kinds = ("multiply_digit", "carry", "shift", "add_column")
    skills_used = ("mult_facts_low", "mult_facts_high", "mult_carry", "partial_products", "add_carry")
    error_types = (
        ErrorTypeDef("E_MULT_FACT", "Multiplication fact", "A product is not the factor times the other factor (a neighbouring fact or near miss).", ("mult_facts_low", "mult_facts_high")),
        ErrorTypeDef("E_MULT_CARRY", "Carry dropped or wrong", "A carry was not added, or the wrong carry was added or written.", ("mult_carry",)),
        ErrorTypeDef("E_SHIFT", "Partial product not shifted", "The placeholder zero of the second row is missing or wrong.", ("partial_products",)),
        ErrorTypeDef("E_ADD_CARRY", "Carrying error", "A column addition that takes or gives a carry is wrong (including adding the rows of a multiplication).", ("add_carry",)),
        ErrorTypeDef("E_ADD_ROWS", "Rows added wrongly", "A column of the partial-product sum, with no carry, is wrong.", ("partial_products",)),
        ErrorTypeDef(E_UNCLASSIFIED, "Unclassified", "Wrong, but no rule matches.", ()),
    )
    features = (
        FeatureSpec("tables", (0, 1, 2, 3, 4, 5, 6, 7, 8, 9), multi=True, description="every multiplier digit is in this set"),
        FeatureSpec("needs_carry", (True, False), description="some row product carries"),
        FeatureSpec("multiplier_digits", (1, 2), description="digits in the multiplier"),
        FeatureSpec("multiplicand_digits", (2, 3), description="digits in the multiplicand"),
        FeatureSpec("zero_in_factor", (True, False), description="a factor contains a zero digit"),
    )
    entry_difficulty = 3

    def valid_operands(self, operands: Sequence[int]) -> bool:
        if len(operands) != 2:
            return False
        a, b = operands
        return 10 <= a <= 999 and 2 <= b <= 99

    def random_operands(self, rng: random.Random, constraints: Dict[str, Any]) -> Tuple[int, ...]:
        na = constraints.get("multiplicand_digits") or rng.choice([2, 3])
        nb = constraints.get("multiplier_digits") or rng.choice([1, 1, 2])
        tables = constraints.get("tables")
        a = rng.randint(10 ** (na - 1), 10 ** na - 1)
        if tables:
            ds = [rng.choice([t for t in tables if t > 0] or [2])] + [rng.choice(list(tables)) for _ in range(nb - 1)]
            b = int("".join(str(x) for x in ds))
        else:
            b = rng.randint(2 if nb == 1 else 10, 9 if nb == 1 else 99)
        return (a, b)

    def describe(self, operands: Sequence[int]) -> Dict[str, Any]:
        a, b = operands
        carry = False
        for y in digits_of(b):
            c = 0
            for x in digits_of(a)[:-1]:
                p = x * y + c
                c = p // 10
                if c:
                    carry = True
        return {
            "tables": sorted(set(digits_of(b))),
            "needs_carry": carry,
            "multiplier_digits": len(str(b)),
            "multiplicand_digits": len(str(a)),
            "zero_in_factor": "0" in str(a) + str(b),
        }

    def difficulty(self, problem: Problem) -> int:
        a, b = problem.operands
        return len(str(a)) + len(str(b))

    def expected_steps(self, problem: Problem, prior_entries: Optional[Dict[int, str]] = None) -> List[Step]:
        a, b = problem.operands
        da, db = digits_of(a), digits_of(b)
        gp = prior_entries is not None
        prior = prior_entries or {}
        steps: List[Step] = []
        rows_gp: List[Dict[int, int]] = []  # per row: grid column -> digit value (student's)
        rows_abs: List[Dict[int, int]] = []
        for j, y in enumerate(db):
            row_gp: Dict[int, int] = {}
            row_abs: Dict[int, int] = {}
            if j > 0:
                for z in range(j):
                    idx = len(steps)
                    steps.append(Step(idx, "shift", "partial_products", "0", {"row": j, "col": z}))
                    v = as_int(prior.get(idx)) if gp else 0
                    row_gp[z] = 0 if v is None else v
                    row_abs[z] = 0
            c_abs = 0
            c_gp: Optional[int] = 0
            for i, x in enumerate(da):
                last = i == len(da) - 1
                raw = x * y
                p_abs = raw + c_abs
                cin_gp = c_gp if c_gp is not None else c_abs
                p_gp = raw + cin_gp
                skill = "mult_carry" if c_abs > 0 else _facts(x, y)
                idx = len(steps)
                exp_abs = str(p_abs) if last else str(p_abs % 10)
                exp_gp = str(p_gp) if last else str(p_gp % 10)
                steps.append(Step(idx, "multiply_digit", skill, exp_gp if gp else exp_abs,
                                  {"row": j, "i": i, "col": i + j, "x": x, "y": y, "raw": raw,
                                   "cin": cin_gp if gp else c_abs, "last": last}))
                w = as_int(prior.get(idx)) if gp else None
                student_p = _infer_product(raw, cin_gp, w, last) if gp else p_abs
                if last:
                    val = w if (gp and w is not None) else (p_gp if gp else p_abs)
                    for k, dgt in enumerate(digits_of(val)):
                        row_gp[i + j + k] = dgt
                    for k, dgt in enumerate(digits_of(p_abs)):
                        row_abs[i + j + k] = dgt
                else:
                    row_gp[i + j] = (w if (gp and w is not None) else student_p % 10)
                    row_abs[i + j] = p_abs % 10
                    carry_abs = p_abs // 10
                    carry_gp_exp = student_p // 10
                    if carry_abs > 0:
                        idx = len(steps)
                        steps.append(Step(idx, "carry", "mult_carry", str(carry_gp_exp) if gp else str(carry_abs),
                                          {"row": j, "i": i, "col": i + j + 1}))
                        cw = as_int(prior.get(idx)) if gp else None
                        c_gp = cw if cw is not None else carry_gp_exp
                    else:
                        c_gp = 0  # no carry box: nothing written, nothing carried (as in addition)
                    c_abs = carry_abs
            rows_gp.append(row_gp)
            rows_abs.append(row_abs)
        if len(db) > 1:
            total = a * b
            ncols = len(str(total))
            carry_abs = 0
            carry_gp = 0
            for c in range(ncols):
                s_abs = sum(r.get(c, 0) for r in rows_abs) + carry_abs
                last = c == ncols - 1
                # the last column takes everything left, also digits of a student's row longer than the answer
                s_gp = sum(d * 10 ** (k - c) for r in rows_gp for k, d in r.items()
                           if k == c or (last and k > c)) + carry_gp
                skill = "add_carry" if (carry_abs > 0 or s_abs >= 10) else "partial_products"
                idx = len(steps)
                e_abs = str(s_abs) if last else str(s_abs % 10)
                e_gp = str(s_gp) if last else str(s_gp % 10)
                steps.append(Step(idx, "add_column", skill, e_gp if gp else e_abs,
                                  {"col": c, "carry_in": carry_gp if gp else carry_abs,
                                   "col_sum": (s_gp - carry_gp) if gp else (s_abs - carry_abs), "last": last}))
                carry_abs = s_abs // 10
                carry_gp = s_gp // 10
        return steps

    def classify(self, step: Step, value: str, context: Context) -> str:
        v = as_int(value)
        g = self.expected_steps(context.problem, context.prior)[step.index]
        m = g.meta
        if step.kind == "shift":
            return "E_SHIFT"
        if v is None:
            return E_UNCLASSIFIED
        if step.kind == "carry":
            return "E_MULT_CARRY" if v <= 9 else E_UNCLASSIFIED
        if step.kind == "multiply_digit":
            raw, cin, last = m["raw"], m["cin"], m["last"]
            shape = (lambda p: p) if last else (lambda p: p % 10)
            if cin > 0 and v == shape(raw):
                return "E_MULT_CARRY"
            for p in plausible_products(m["x"], m["y"]):
                if shape(p + cin) == v:
                    return "E_MULT_FACT"
            # a wrong carry added: any carry when the whole number is written, but one digit says too
            # little for that (nine carries reach every digit), so there only the carry one off
            for c2 in (range(0, 9) if last else (cin - 1, cin + 1)):
                if c2 >= 0 and c2 != cin and shape(raw + c2) == v:
                    return "E_MULT_CARRY"
            return E_UNCLASSIFIED
        if step.kind == "add_column":
            exp = as_int(g.expected)
            shape = (lambda s: s) if m["last"] else (lambda s: s % 10)
            if m["carry_in"] > 0 and v == shape(m["col_sum"]):
                return "E_ADD_CARRY"
            if exp is not None and abs(v - exp) <= 2:
                # no carry comes in or goes out: one too many may be a carry that was not there,
                # anything else off by 1 or 2 is a plain addition slip
                carries = m["carry_in"] > 0 or (not m["last"] and m["col_sum"] + m["carry_in"] >= 10)
                return "E_ADD_CARRY" if carries or v - exp == 1 else "E_ADD_ROWS"
            return E_UNCLASSIFIED
        return E_UNCLASSIFIED

    def final_correct(self, problem: Problem, final_values: Dict[int, str]) -> bool:
        a, b = problem.operands
        steps = self.expected_steps(problem)
        if len(str(b)) > 1:
            cols = sorted((s for s in steps if s.kind == "add_column"), key=lambda s: -s.meta["col"])
        else:
            cols = sorted((s for s in steps if s.kind == "multiply_digit"), key=lambda s: -s.meta["col"])
        written = joined_digits([final_values.get(s.index) for s in cols])
        return is_digits(written) and int(written) == a * b

    def layout(self, problem: Problem) -> Dict[str, Any]:
        a, b = problem.operands
        nb = len(str(b))
        total = a * b
        width = max(len(str(total)), len(str(a)) + nb) + 1
        col = lambda c: width - 1 - c  # noqa: E731
        carry_rows = nb  # one carry row per multiplier digit (row for digit j at index nb-1-j)
        r_a = carry_rows
        r_b = r_a + 1
        r_p0 = r_b + 1
        cells: List[Dict[str, Any]] = []
        for i, ch in enumerate(reversed(str(a))):
            cells.append({"r": r_a, "c": col(i), "text": ch})
        cells.append({"r": r_b, "c": 0, "text": "×", "role": "op"})
        for i, ch in enumerate(reversed(str(b))):
            cells.append({"r": r_b, "c": col(i), "text": ch})
        lines = [{"type": "h", "r": r_p0, "c0": 0, "c1": width}]
        steps = self.expected_steps(problem)
        for st in steps:
            m = st.meta
            if st.kind == "carry":
                cells.append({"r": nb - 1 - m["row"], "c": col(m["col"]), "step": st.index, "w": 1, "role": "carry"})
            elif st.kind == "shift":
                cells.append({"r": r_p0 + m["row"], "c": col(m["col"]), "step": st.index, "w": 1})
            elif st.kind == "multiply_digit":
                w = len(st.expected or "0") if m["last"] else 1
                c = m["col"] + w - 1
                cells.append({"r": r_p0 + m["row"], "c": col(c), "step": st.index, "w": w})
        rows = r_p0 + nb
        if nb > 1:
            lines.append({"type": "h", "r": rows, "c0": 0, "c1": width})
            cells.append({"r": r_p0 + nb - 1, "c": 0, "text": "+", "role": "op"})
            for st in steps:
                if st.kind == "add_column":
                    w = len(st.expected or "0") if st.meta["last"] else 1
                    c = st.meta["col"] + w - 1
                    cells.append({"r": rows, "c": col(c), "step": st.index, "w": w})
            rows += 1
        return {"rows": rows, "cols": width, "cells": cells, "lines": lines}

    bug_models = ()  # set below (functions need the class defined first)


def _bug_fact(problem, step, gp, prior, rng):
    m = step.meta
    if step.kind != "multiply_digit":
        return None
    opts = sorted(plausible_products(m["x"], m["y"]))
    if not opts:
        return None
    p = rng.choice(opts) + m["cin"]
    v = str(p) if m["last"] else str(p % 10)
    return v if v != gp else None


def _bug_drop_carry(problem, step, gp, prior, rng):
    m = step.meta
    if step.kind == "multiply_digit" and m["cin"] > 0:
        v = str(m["raw"]) if m["last"] else str(m["raw"] % 10)
        return v if v != gp else None
    if step.kind == "carry":
        return rng.choice(["0", str((as_int(gp) or 0) + 1)])
    return None


def _bug_no_shift(problem, step, gp, prior, rng):
    if step.kind != "shift":
        return None
    a, b = problem.operands
    return str((digits_of(a)[0] * digits_of(b)[step.meta["row"]]) % 10 or 1)


def _bug_add(problem, step, gp, prior, rng):
    if step.kind != "add_column":
        return None
    m = step.meta
    if m["carry_in"] > 0:
        s = m["col_sum"]
        v = str(s) if m["last"] else str(s % 10)
        if v != gp:
            return v
    v = as_int(gp)
    return str(v + 1) if v is not None else None


def _bug_random(problem, step, gp, prior, rng):
    return str(rng.randint(100, 999))


Multiplication.bug_models = (
    BugModel("adjacent_fact", ("multiply_digit",), _bug_fact, 1.0),
    BugModel("carry_dropped", ("multiply_digit", "carry"), _bug_drop_carry, 1.5),
    BugModel("partial_not_shifted", ("shift",), _bug_no_shift, 1.0),
    BugModel("add_rows_carry", ("add_column",), _bug_add, 1.0),
    BugModel("random", ("multiply_digit", "carry", "shift", "add_column"), _bug_random, 0.0),
)
