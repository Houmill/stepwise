"""Fractions: adding and subtracting with unlike denominators, and multiplying.

Every box holds a whole number (a numerator or a denominator), so fractions use the same framework as the
column methods. Operands are ``(n1, d1, n2, d2, op)`` for add/subtract (op 0 = +, 1 = -) and
``(n1, d1, n2, d2)`` for multiply; both fractions are proper, denominators 2 to 12.

Add / subtract (``fraction_addsub``)
    common_den     a common denominator D            -> frac_common_den  (any common multiple up to
                                                         144 is right, not only the least)
    convert_num1   n1 * D/d1                          -> frac_equiv
    convert_num2   n2 * D/d2                          -> frac_equiv
    combine_num    the converted numerators added or subtracted     -> frac_addsub_like
    result_den     the denominator of the result (D)                -> frac_addsub_like
    simplify_num   numerator in lowest terms                        -> frac_simplify
    simplify_den   denominator in lowest terms                      -> frac_simplify

Multiply (``fraction_multiply``)
    mul_num        n1 * n2                           -> frac_mul
    mul_den        d1 * d2                           -> frac_mul
    simplify_num, simplify_den                       -> frac_simplify

Given prior: conversions use the student's own denominator (none when it is not a common multiple);
the combined numerator uses their converted numerators; simplifying uses their unsimplified result.
A result that is already in lowest terms is copied (the step still exists, so the steps never depend on
what was written).

Classifier rule order
    common_den:    E_FRAC_ADD_DEN (d1 + d2) > E_FRAC_COMMON_DEN (any other whole number) > E_UNCLASSIFIED
    convert_num:   E_FRAC_EQUIV (numerator left unchanged, or the denominator's change added to it)
                   > E_MULT_FACT (a neighbouring product) > E_UNCLASSIFIED
    combine_num:   E_FRAC_COMBINE (off by 1 or 2, or the other operation) > E_UNCLASSIFIED
    result_den:    E_FRAC_ADD_DEN (denominators added: 2D or d1 + d2) > E_UNCLASSIFIED
    mul_num/den:   E_FRAC_MUL_ADD (added instead of multiplied) > E_FRAC_MUL_DEN (kept a common
                   denominator, mul_den only) > E_MULT_FACT > E_UNCLASSIFIED
    simplify_*:    E_FRAC_SIMPLIFY (left unsimplified, partly simplified, or numerator and denominator
                   divided by different numbers) > E_UNCLASSIFIED
"""

from __future__ import annotations

import random
from fractions import Fraction
from math import gcd
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ._arith import plausible_products
from .base import (
    E_UNCLASSIFIED,
    BugModel,
    Context,
    ErrorTypeDef,
    FeatureSpec,
    Problem,
    Procedure,
    Step,
    as_int,
)


def lcm(a: int, b: int) -> int:
    return a * b // gcd(a, b)


E_SIMPLIFY = ErrorTypeDef("E_FRAC_SIMPLIFY", "Not in lowest terms", "The result was left unsimplified, only partly simplified, or its numerator and denominator were divided by different numbers.", ("frac_simplify",))
E_FACT = ErrorTypeDef("E_MULT_FACT", "Multiplication fact", "A product is not the factor times the other factor (a neighbouring fact or near miss).", ("mult_facts_low", "mult_facts_high"))
E_UNCL = ErrorTypeDef(E_UNCLASSIFIED, "Unclassified", "Wrong, but no rule matches.", ())


def _simplify_steps(steps: List[Step], num: Optional[int], den: Optional[int],
                    prior: Optional[Dict[int, str]] = None) -> None:
    """Append simplify_num / simplify_den for num/den (None when there is nothing sensible to simplify).
    Given prior, the denominator is expected divided by the same factor the student's numerator was."""
    ok = num is not None and den is not None and num > 0 and den > 0
    g = gcd(num, den) if ok else 1
    meta = {"num": num, "den": den, "g": g}
    exp_den = den // g if ok else None
    wrote = as_int(prior.get(len(steps))) if prior is not None else None
    if ok and wrote and num % wrote == 0 and den % (num // wrote) == 0:
        exp_den = den // (num // wrote)
    steps.append(Step(len(steps), "simplify_num", "frac_simplify", str(num // g) if ok else None, dict(meta)))
    steps.append(Step(len(steps), "simplify_den", "frac_simplify", None if exp_den is None else str(exp_den), dict(meta)))


def _classify_simplify(step: Step, v: Optional[int], context: Context) -> str:
    m = step.meta
    if v is None or m["num"] is None or m["den"] is None:
        return E_UNCLASSIFIED
    whole = m["num"] if step.kind == "simplify_num" else m["den"]
    if v > 0 and whole % v == 0:
        return "E_FRAC_SIMPLIFY"  # unsimplified, or divided by some factor (not the greatest, or a different one)
    return E_UNCLASSIFIED


def _bug_not_simplified(problem, step, gp, prior, rng):
    m = step.meta
    if not step.kind.startswith("simplify") or m["num"] is None or m["g"] == 1:
        return None
    return str(m["num"] if step.kind == "simplify_num" else m["den"])


def _bug_partly(problem, step, gp, prior, rng):
    m = step.meta
    if not step.kind.startswith("simplify") or m["num"] is None:
        return None
    small = [k for k in range(2, m["g"]) if m["g"] % k == 0]
    if not small:
        return None
    k = small[0]
    return str((m["num"] if step.kind == "simplify_num" else m["den"]) // k)


def _bug_fact(problem, step, gp, prior, rng):
    f = step.meta.get("factors")
    if not f:
        return None
    opts = sorted(plausible_products(*f) - {f[0] * f[1]})
    opts = [o for o in opts if o > 0]
    return str(rng.choice(opts)) if opts else None


def _bug_random(problem, step, gp, prior, rng):
    return str(rng.randint(1, 99))


def _proper(rng: random.Random, d_max: int = 12) -> Tuple[int, int]:
    d = rng.randint(2, d_max)
    return rng.randint(1, d - 1), d


class FractionAddSub(Procedure):
    id = "fraction_addsub"
    name = "Adding and subtracting fractions"
    whole_skill = "frac_addsub"
    step_kinds = ("common_den", "convert_num1", "convert_num2", "combine_num", "result_den", "simplify_num", "simplify_den")
    skills_used = ("frac_common_den", "frac_equiv", "frac_addsub_like", "frac_simplify")
    error_types = (
        ErrorTypeDef("E_FRAC_COMMON_DEN", "Not a common denominator", "The chosen denominator is not a multiple of both denominators.", ("frac_common_den",)),
        ErrorTypeDef("E_FRAC_ADD_DEN", "Denominators added", "The denominators were added (as if they were numerators).", ("frac_common_den",)),
        ErrorTypeDef("E_FRAC_EQUIV", "Equivalent fraction wrong", "The numerator was not multiplied by the same number as the denominator.", ("frac_equiv",)),
        ErrorTypeDef("E_FRAC_COMBINE", "Numerators combined wrongly", "The converted numerators were added or subtracted wrongly.", ("frac_addsub_like",)),
        E_SIMPLIFY, E_FACT, E_UNCL,
    )
    features = (
        FeatureSpec("op", ("add", "sub"), description="addition or subtraction"),
        FeatureSpec("like_denominators", (True, False), description="both fractions already share a denominator"),
        FeatureSpec("needs_simplifying", (True, False), description="the result is not in lowest terms"),
        FeatureSpec("improper_result", (True, False), description="the result is greater than one"),
    )
    entry_difficulty = 5

    def valid_operands(self, operands: Sequence[int]) -> bool:
        if len(operands) != 5:
            return False
        n1, d1, n2, d2, op = operands
        if op not in (0, 1) or not (2 <= d1 <= 12 and 2 <= d2 <= 12 and 1 <= n1 < d1 and 1 <= n2 < d2):
            return False
        return op == 0 or Fraction(n1, d1) > Fraction(n2, d2)

    def random_operands(self, rng: random.Random, constraints: Dict[str, Any]) -> Tuple[int, ...]:
        op = {"add": 0, "sub": 1}.get(constraints.get("op"), rng.randint(0, 1))
        (n1, d1), (n2, d2) = _proper(rng), _proper(rng)
        if constraints.get("like_denominators"):
            d2 = d1
            n2 = rng.randint(1, d1 - 1)
        if op == 1 and Fraction(n1, d1) < Fraction(n2, d2):
            n1, d1, n2, d2 = n2, d2, n1, d1
        return (n1, d1, n2, d2, op)

    def value(self, operands: Sequence[int]) -> Fraction:
        n1, d1, n2, d2, op = operands
        return Fraction(n1, d1) + Fraction(n2, d2) if op == 0 else Fraction(n1, d1) - Fraction(n2, d2)

    def describe(self, operands: Sequence[int]) -> Dict[str, Any]:
        n1, d1, n2, d2, op = operands
        D = lcm(d1, d2)
        N = n1 * D // d1 + (n2 * D // d2 if op == 0 else -(n2 * D // d2))
        return {"op": "add" if op == 0 else "sub", "like_denominators": d1 == d2,
                "needs_simplifying": gcd(N, D) > 1, "improper_result": N > D}

    def difficulty(self, problem: Problem) -> int:
        f = problem.feature_dict()
        return 4 + int(not f["like_denominators"]) + int(f["needs_simplifying"])

    def accepts(self, step: Step, value: Optional[str], expected: Optional[str]) -> bool:
        if step.kind == "common_den" and expected is not None:
            v = as_int(value)
            d1, d2 = step.meta["dens"]
            return v is not None and 0 < v <= 144 and v % d1 == 0 and v % d2 == 0
        return super().accepts(step, value, expected)

    def expected_steps(self, problem: Problem, prior_entries: Optional[Dict[int, str]] = None) -> List[Step]:
        n1, d1, n2, d2, op = problem.operands
        prior = prior_entries
        D: Optional[int] = lcm(d1, d2)
        steps = [Step(0, "common_den", "frac_common_den", str(D), {"dens": (d1, d2)})]
        if prior is not None:
            w = as_int(prior.get(0))
            if w is None:
                D = lcm(d1, d2)  # nothing written yet: the least common denominator
            elif self.accepts(steps[0], prior.get(0), str(D)):
                D = w
            else:
                D = None
        c1 = n1 * D // d1 if D else None
        c2 = n2 * D // d2 if D else None
        steps.append(Step(1, "convert_num1", "frac_equiv", None if c1 is None else str(c1),
                          {"n": n1, "d": d1, "D": D, "factors": (n1, D // d1) if D else None}))
        steps.append(Step(2, "convert_num2", "frac_equiv", None if c2 is None else str(c2),
                          {"n": n2, "d": d2, "D": D, "factors": (n2, D // d2) if D else None}))
        u1, u2 = c1, c2
        if prior is not None:
            u1 = as_int(prior.get(1)) if as_int(prior.get(1)) is not None else c1
            u2 = as_int(prior.get(2)) if as_int(prior.get(2)) is not None else c2
        N = None
        if u1 is not None and u2 is not None:
            N = u1 + u2 if op == 0 else u1 - u2
            if N <= 0:
                N = None
        steps.append(Step(3, "combine_num", "frac_addsub_like", None if N is None else str(N),
                          {"u": (u1, u2), "op": op}))
        steps.append(Step(4, "result_den", "frac_addsub_like", None if D is None else str(D), {"D": D, "dens": (d1, d2)}))
        num, den = N, D
        if prior is not None:
            num = as_int(prior.get(3)) if as_int(prior.get(3)) is not None else N
            den = as_int(prior.get(4)) if as_int(prior.get(4)) is not None else D
        _simplify_steps(steps, num, den, prior_entries)
        return steps

    def classify(self, step: Step, value: str, context: Context) -> str:
        v = as_int(value)
        g = self.expected_steps(context.problem, context.prior)[step.index]
        m = g.meta
        n1, d1, n2, d2, op = context.problem.operands
        if v is None:
            return E_UNCLASSIFIED
        if step.kind == "common_den":
            return "E_FRAC_ADD_DEN" if v == d1 + d2 else "E_FRAC_COMMON_DEN"
        if step.kind in ("convert_num1", "convert_num2"):
            if m["D"] is None:
                return E_UNCLASSIFIED
            if v == m["n"] or v == m["n"] + (m["D"] - m["d"]):
                return "E_FRAC_EQUIV"
            if v in plausible_products(*m["factors"]):
                return "E_MULT_FACT"
            return E_UNCLASSIFIED
        if step.kind == "combine_num":
            u1, u2 = m["u"]
            exp = as_int(g.expected)
            other = None if u1 is None or u2 is None else (u1 - u2 if op == 0 else u1 + u2)
            if (exp is not None and abs(v - exp) <= 2) or (other is not None and v == other):
                return "E_FRAC_COMBINE"
            return E_UNCLASSIFIED
        if step.kind == "result_den":
            if m["D"] is not None and v in (2 * m["D"], d1 + d2):
                return "E_FRAC_ADD_DEN"
            return E_UNCLASSIFIED
        return _classify_simplify(g, v, context)

    def final_correct(self, problem: Problem, final_values: Dict[int, str]) -> bool:
        a, b = as_int(final_values.get(5)), as_int(final_values.get(6))
        return a is not None and b is not None and b > 0 and gcd(a, b) == 1 and Fraction(a, b) == self.value(problem.operands)

    def layout(self, problem: Problem) -> Dict[str, Any]:
        n1, d1, n2, d2, op = problem.operands
        sign = "+" if op == 0 else "−"
        # row 0: numerators, row 1: fraction bars (lines), row 2: denominators
        cells = [
            {"r": 0, "c": 0, "text": str(n1)}, {"r": 2, "c": 0, "text": str(d1)},
            {"r": 1, "c": 1, "text": sign, "role": "op"},
            {"r": 0, "c": 2, "text": str(n2)}, {"r": 2, "c": 2, "text": str(d2)},
            {"r": 1, "c": 3, "text": "=", "role": "op"},
            {"r": 0, "c": 4, "step": 1, "w": 1}, {"r": 2, "c": 4, "step": 0, "w": 1},
            {"r": 1, "c": 5, "text": sign, "role": "op"},
            {"r": 0, "c": 6, "step": 2, "w": 1}, {"r": 2, "c": 6, "text": "″", "role": "label"},
            {"r": 1, "c": 7, "text": "=", "role": "op"},
            {"r": 0, "c": 8, "step": 3, "w": 1}, {"r": 2, "c": 8, "step": 4, "w": 1},
            {"r": 1, "c": 9, "text": "=", "role": "op"},
            {"r": 0, "c": 10, "step": 5, "w": 1}, {"r": 2, "c": 10, "step": 6, "w": 1},
        ]
        lines = [{"type": "h", "r": 1, "c0": c, "c1": c + 1} for c in (0, 2, 4, 6, 8, 10)]
        return {"rows": 3, "cols": 11, "cells": cells, "lines": lines}

    bug_models = (
        BugModel("add_denominators", ("common_den", "result_den"),
                 lambda p, s, gp, pr, rng: str(sum(s.meta["dens"])) if s.kind == "common_den" else
                 (str(2 * s.meta["D"]) if s.meta.get("D") else None), 2.0),
        BugModel("one_denominator", ("common_den",),
                 lambda p, s, gp, pr, rng: str(max(s.meta["dens"])) if max(s.meta["dens"]) % min(s.meta["dens"]) else None, 1.0),
        BugModel("numerator_unchanged", ("convert_num1", "convert_num2"),
                 lambda p, s, gp, pr, rng: str(s.meta["n"]) if s.meta.get("D") and s.meta["D"] != s.meta["d"] else None, 2.0),
        BugModel("added_not_multiplied", ("convert_num1", "convert_num2"),
                 lambda p, s, gp, pr, rng: str(s.meta["n"] + s.meta["D"] - s.meta["d"]) if s.meta.get("D") and s.meta["D"] != s.meta["d"] else None, 1.0),
        BugModel("fact_error", ("convert_num1", "convert_num2"), _bug_fact, 0.6),
        BugModel("combine_slip", ("combine_num",),
                 lambda p, s, gp, pr, rng: str(int(gp) + rng.choice([-1, 1])) if gp and int(gp) > 1 else None, 0.6),
        BugModel("not_simplified", ("simplify_num", "simplify_den"), _bug_not_simplified, 2.0),
        BugModel("partly_simplified", ("simplify_num", "simplify_den"), _bug_partly, 1.0),
        BugModel("random", step_kinds, _bug_random, 0.0),
    )


class FractionMultiply(Procedure):
    id = "fraction_multiply"
    name = "Multiplying fractions"
    whole_skill = "frac_multiplication"
    step_kinds = ("mul_num", "mul_den", "simplify_num", "simplify_den")
    skills_used = ("frac_mul", "frac_simplify")
    error_types = (
        ErrorTypeDef("E_FRAC_MUL_ADD", "Added instead of multiplied", "Numerators or denominators were added instead of multiplied.", ("frac_mul",)),
        ErrorTypeDef("E_FRAC_MUL_DEN", "Kept a common denominator", "A common denominator was used, as when adding, instead of multiplying the denominators.", ("frac_mul",)),
        E_SIMPLIFY, E_FACT, E_UNCL,
    )
    features = (
        FeatureSpec("needs_simplifying", (True, False), description="the product is not in lowest terms"),
        FeatureSpec("large_factors", (True, False), description="a numerator or denominator is 6 or more"),
    )
    entry_difficulty = 4

    def valid_operands(self, operands: Sequence[int]) -> bool:
        if len(operands) != 4:
            return False
        n1, d1, n2, d2 = operands
        return 2 <= d1 <= 12 and 2 <= d2 <= 12 and 1 <= n1 < d1 and 1 <= n2 < d2

    def random_operands(self, rng: random.Random, constraints: Dict[str, Any]) -> Tuple[int, ...]:
        (n1, d1), (n2, d2) = _proper(rng, 10), _proper(rng, 10)
        return (n1, d1, n2, d2)

    def value(self, operands: Sequence[int]) -> Fraction:
        n1, d1, n2, d2 = operands
        return Fraction(n1, d1) * Fraction(n2, d2)

    def describe(self, operands: Sequence[int]) -> Dict[str, Any]:
        n1, d1, n2, d2 = operands
        return {"needs_simplifying": gcd(n1 * n2, d1 * d2) > 1, "large_factors": max(operands) >= 6}

    def difficulty(self, problem: Problem) -> int:
        f = problem.feature_dict()
        return 3 + int(f["needs_simplifying"]) + int(f["large_factors"])

    def expected_steps(self, problem: Problem, prior_entries: Optional[Dict[int, str]] = None) -> List[Step]:
        n1, d1, n2, d2 = problem.operands
        steps = [
            Step(0, "mul_num", "frac_mul", str(n1 * n2), {"factors": (n1, n2), "pair": (n1, n2)}),
            Step(1, "mul_den", "frac_mul", str(d1 * d2), {"factors": (d1, d2), "pair": (d1, d2)}),
        ]
        num, den = n1 * n2, d1 * d2
        if prior_entries is not None:
            num = as_int(prior_entries.get(0)) if as_int(prior_entries.get(0)) is not None else num
            den = as_int(prior_entries.get(1)) if as_int(prior_entries.get(1)) is not None else den
        _simplify_steps(steps, num, den, prior_entries)
        return steps

    def classify(self, step: Step, value: str, context: Context) -> str:
        v = as_int(value)
        if v is None:
            return E_UNCLASSIFIED
        if step.kind in ("mul_num", "mul_den"):
            a, b = step.meta["pair"]
            if v == a + b:
                return "E_FRAC_MUL_ADD"
            if step.kind == "mul_den" and v in (lcm(a, b), a, b) and v != a * b:
                return "E_FRAC_MUL_DEN"
            if v in plausible_products(a, b):
                return "E_MULT_FACT"
            return E_UNCLASSIFIED
        g = self.expected_steps(context.problem, context.prior)[step.index]
        return _classify_simplify(g, v, context)

    def final_correct(self, problem: Problem, final_values: Dict[int, str]) -> bool:
        a, b = as_int(final_values.get(2)), as_int(final_values.get(3))
        return a is not None and b is not None and b > 0 and gcd(a, b) == 1 and Fraction(a, b) == self.value(problem.operands)

    def layout(self, problem: Problem) -> Dict[str, Any]:
        n1, d1, n2, d2 = problem.operands
        cells = [
            {"r": 0, "c": 0, "text": str(n1)}, {"r": 2, "c": 0, "text": str(d1)},
            {"r": 1, "c": 1, "text": "×", "role": "op"},
            {"r": 0, "c": 2, "text": str(n2)}, {"r": 2, "c": 2, "text": str(d2)},
            {"r": 1, "c": 3, "text": "=", "role": "op"},
            {"r": 0, "c": 4, "step": 0, "w": 1}, {"r": 2, "c": 4, "step": 1, "w": 1},
            {"r": 1, "c": 5, "text": "=", "role": "op"},
            {"r": 0, "c": 6, "step": 2, "w": 1}, {"r": 2, "c": 6, "step": 3, "w": 1},
        ]
        lines = [{"type": "h", "r": 1, "c0": c, "c1": c + 1} for c in (0, 2, 4, 6)]
        return {"rows": 3, "cols": 7, "cells": cells, "lines": lines}

    bug_models = (
        BugModel("added_not_multiplied", ("mul_num", "mul_den"),
                 lambda p, s, gp, pr, rng: str(sum(s.meta["pair"])), 1.5),
        BugModel("kept_common_denominator", ("mul_den",),
                 lambda p, s, gp, pr, rng: str(lcm(*s.meta["pair"])) if lcm(*s.meta["pair"]) != s.meta["pair"][0] * s.meta["pair"][1] else None, 1.0),
        BugModel("fact_error", ("mul_num", "mul_den"), _bug_fact, 1.0),
        BugModel("not_simplified", ("simplify_num", "simplify_den"), _bug_not_simplified, 2.0),
        BugModel("partly_simplified", ("simplify_num", "simplify_den"), _bug_partly, 1.0),
        BugModel("random", step_kinds, _bug_random, 0.0),
    )
