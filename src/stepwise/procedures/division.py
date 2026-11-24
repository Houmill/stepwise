"""Long division with a one-digit divisor (dividends of 2 to 4 digits).

Steps, for each quotient digit (left to right):
    estimate   the quotient digit                 -> quotient_estimate (zero_in_quotient when it is 0)
    multiply   digit x divisor                    -> mult_facts_low (2-5) / mult_facts_high (6-9)
    subtract   partial dividend - product         -> sub_regroup / sub_no_regroup
    bring_down the next dividend digit (if any)   -> place_value
then
    remainder  the final difference               -> remainder

The first partial dividend is the shortest leading part of the dividend that is
at least the divisor, so the quotient has no leading zero.

Classifier rule order (exactly one error type per wrong entry):
    estimate:   E_ZERO_OMITTED (expected 0, wrote non-zero) > E_EST_HIGH > E_EST_LOW > E_UNCLASSIFIED
    multiply:   E_MULT_FACT (a neighbouring fact or near miss) > E_UNCLASSIFIED
    subtract:   E_SUB_REGROUP (regroup needed; see _arith.classify_subtraction) > E_SUB_BASIC > E_UNCLASSIFIED
    bring_down: E_BRING_DOWN (any wrong digit or digits) > E_UNCLASSIFIED (not a number)
    remainder:  E_REMAINDER (any wrong number) > E_UNCLASSIFIED
"""

from __future__ import annotations

import random
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ._arith import (
    borrow_no_decrement,
    classify_subtraction,
    needs_regroup,
    plausible_products,
    smaller_from_larger,
)
from .base import (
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
)


def _facts_skill(d: int) -> str:
    return "mult_facts_low" if d <= 5 else "mult_facts_high"


def _plan(dividend: int, divisor: int) -> Tuple[int, int]:
    """(start position, first partial dividend)."""
    s = str(dividend)
    for pos in range(len(s)):
        partial = int(s[: pos + 1])
        if partial >= divisor:
            return pos, partial
    raise ValueError("dividend smaller than divisor")


def _bug_mult_fact(problem: Problem, step: Step, gp: str, prior: Dict[int, str], rng: random.Random) -> Optional[str]:
    d = problem.operands[1]
    q = step.meta.get("_q_prior")
    if q is None:
        return None
    options = sorted(plausible_products(q, d) - {q * d})
    # prefer true neighbouring facts
    facts = [v for v in options if v in {(q - 1) * d, (q + 1) * d, q * (d - 1), q * (d + 1)} and v >= 0]
    pool = facts if facts and rng.random() < 0.7 else options
    return str(rng.choice(pool)) if pool else None


def _bug_sfl(problem, step, gp, prior, rng):
    a, b = step.meta.get("_a_prior"), step.meta.get("_b_prior")
    if a is None or b is None or a < b or not needs_regroup(a, b):
        return None
    v = smaller_from_larger(a, b)
    return str(v) if v != a - b else None


def _bug_no_decrement(problem, step, gp, prior, rng):
    a, b = step.meta.get("_a_prior"), step.meta.get("_b_prior")
    if a is None or b is None or a < b or not needs_regroup(a, b):
        return None
    v = borrow_no_decrement(a, b)
    return str(v) if v != a - b else None


def _bug_sub_slip(problem, step, gp, prior, rng):
    v = as_int(gp)
    if v is None:
        return None
    delta = rng.choice([-1, 1]) * (10 if v >= 10 and rng.random() < 0.4 else 1)
    w = v + delta
    return str(w) if w >= 0 else str(v + 1)


def _bug_est_high(problem, step, gp, prior, rng):
    v = as_int(gp)
    return str(v + 1) if v is not None and v < 9 else None


def _bug_est_low(problem, step, gp, prior, rng):
    v = as_int(gp)
    return str(v - 1) if v is not None and v > 0 else None


def _bug_zero_omitted(problem, step, gp, prior, rng):
    """Skips the zero: writes the digit obtained by bringing down the next digit too."""
    if gp != "0":
        return None
    nxt = step.meta.get("next_quotient_digit")
    if nxt:
        return str(nxt)
    return str(rng.randint(1, 9))


def _bug_bring_down(problem, step, gp, prior, rng):
    s = str(problem.operands[0])
    i = step.meta["pos"]  # position of the digit being brought down
    choices = []
    if i - 1 >= 0 and s[i - 1] != gp:
        choices.append(s[i - 1])  # same digit again
    if i + 1 < len(s) and s[i + 1] != gp:
        choices.append(s[i + 1])  # skipped one
    if i + 1 < len(s):
        choices.append(s[i] + s[i + 1])  # brought down two at once
    return rng.choice(choices) if choices else None


def _bug_remainder(problem, step, gp, prior, rng):
    v = as_int(gp)
    if v is None:
        return None
    opts = [str(v + 1)]
    if v > 0:
        opts.append("0")
    opts.append(str(problem.operands[1] - v) if problem.operands[1] - v != v else str(v + 2))
    return rng.choice(opts)


def _bug_random(problem, step, gp, prior, rng):
    return str(rng.randint(100, 999))


class LongDivision(Procedure):
    id = "long_division"
    name = "Long division"
    whole_skill = "long_division"
    step_kinds = ("estimate", "multiply", "subtract", "bring_down", "remainder")
    skills_used = (
        "quotient_estimate",
        "mult_facts_low",
        "mult_facts_high",
        "sub_no_regroup",
        "sub_regroup",
        "place_value",
        "zero_in_quotient",
        "remainder",
    )
    error_types = (
        ErrorTypeDef("E_MULT_FACT", "Multiplication fact", "A product is not the factor times the other factor (a neighbouring fact or near miss).", ("mult_facts_low", "mult_facts_high")),
        ErrorTypeDef("E_SUB_REGROUP", "Regrouping missed", "A subtraction that needs regrouping is wrong, including the smaller-from-larger pattern.", ("sub_regroup",)),
        ErrorTypeDef("E_SUB_BASIC", "Subtraction slip", "A subtraction that needs no regrouping is wrong.", ("sub_no_regroup",)),
        ErrorTypeDef("E_EST_HIGH", "Quotient digit too high", "The chosen digit makes the product larger than the partial dividend.", ("quotient_estimate",)),
        ErrorTypeDef("E_EST_LOW", "Quotient digit too low", "The chosen digit leaves a difference at least as large as the divisor.", ("quotient_estimate",)),
        ErrorTypeDef("E_ZERO_OMITTED", "Zero in quotient skipped", "The partial dividend is smaller than the divisor but no zero was written.", ("zero_in_quotient",)),
        ErrorTypeDef("E_BRING_DOWN", "Wrong digit brought down", "The wrong digit was brought down, or two digits at once.", ("place_value",)),
        ErrorTypeDef("E_REMAINDER", "Remainder wrong", "The stated remainder is not the final difference.", ("remainder",)),
        ErrorTypeDef(E_UNCLASSIFIED, "Unclassified", "Wrong, but no rule matches.", ()),
    )
    features = (
        FeatureSpec("needs_regroup", (True, False), description="at least one subtract step needs regrouping"),
        FeatureSpec("tables", (2, 3, 4, 5, 6, 7, 8, 9), multi=True, description="divisor is one of these"),
        FeatureSpec("zero_in_quotient", (True, False), description="the quotient contains an internal zero"),
        FeatureSpec("has_remainder", (True, False), description="the final remainder is non-zero"),
        FeatureSpec("quotient_digits", (1, 2, 3, 4), description="number of quotient digits"),
        FeatureSpec("dividend_digits", (2, 3, 4), description="number of dividend digits"),
    )
    entry_difficulty = 3

    # --- problems -------------------------------------------------------------
    def valid_operands(self, operands: Sequence[int]) -> bool:
        if len(operands) != 2:
            return False
        n, d = operands
        return 10 <= n <= 9999 and 2 <= d <= 9 and n >= d

    def random_operands(self, rng: random.Random, constraints: Dict[str, Any]) -> Tuple[int, ...]:
        nd = constraints.get("dividend_digits") or rng.choice([2, 3, 3, 4])
        tables = constraints.get("tables") or list(range(2, 10))
        d = rng.choice(list(tables))
        n = rng.randint(10 ** (nd - 1), 10 ** nd - 1)
        return (n, d)

    def describe(self, operands: Sequence[int]) -> Dict[str, Any]:
        n, d = operands
        q, r = divmod(n, d)
        steps = self.expected_steps(Problem(self.id, (n, d)))
        regroup = any(s.kind == "subtract" and s.skill == "sub_regroup" for s in steps)
        qs = str(q)
        return {
            "needs_regroup": regroup,
            "tables": d,
            "zero_in_quotient": "0" in qs[1:],
            "has_remainder": r != 0,
            "quotient_digits": len(qs),
            "dividend_digits": len(str(n)),
        }

    def difficulty(self, problem: Problem) -> int:
        return len(str(problem.operands[0]))

    # --- steps ----------------------------------------------------------------
    def expected_steps(self, problem: Problem, prior_entries: Optional[Dict[int, str]] = None) -> List[Step]:
        n, d = problem.operands
        s = str(n)
        pos0, partial = _plan(n, d)
        qdigits = str(n // d)
        steps: List[Step] = []
        gp = prior_entries is not None
        prior = prior_entries or {}
        partial_gp: Optional[int] = partial
        last_sub_val: Optional[int] = None
        k = 0
        for pos in range(pos0, len(s)):
            q = partial // d
            prod = q * d
            diff = partial - prod
            # --- estimate
            idx = len(steps)
            if gp:
                if partial_gp is None:
                    e_est = None
                else:
                    e_est = partial_gp // d
                    if e_est > 9:
                        e_est = None
            else:
                e_est = q
            nxt = qdigits[k + 1] if (q == 0 and k + 1 < len(qdigits)) else None
            steps.append(Step(idx, "estimate", "zero_in_quotient" if q == 0 else "quotient_estimate",
                              None if e_est is None else str(e_est),
                              {"k": k, "pos": pos, "partial": partial, "partial_prior": partial_gp,
                               "next_quotient_digit": nxt}))
            q_val = as_int(prior.get(idx)) if gp else q
            if q_val is None:
                q_val = e_est
            # --- multiply
            idx = len(steps)
            e_mul = None if q_val is None else q_val * d
            steps.append(Step(idx, "multiply", _facts_skill(d), None if e_mul is None else str(e_mul),
                              {"k": k, "pos": pos, "_q_prior": q_val, "width": len(str(partial))}))
            m_val = as_int(prior.get(idx)) if gp else prod
            if m_val is None:
                m_val = e_mul
            # --- subtract
            idx = len(steps)
            if partial_gp is None or m_val is None or m_val > partial_gp:
                e_sub = None
            else:
                e_sub = partial_gp - m_val
            sub_skill = "sub_regroup" if needs_regroup(partial, prod) else "sub_no_regroup"
            steps.append(Step(idx, "subtract", sub_skill, None if e_sub is None else str(e_sub),
                              {"k": k, "pos": pos, "_a_prior": partial_gp, "_b_prior": m_val,
                               "width": len(str(partial))}))
            sv = as_int(prior.get(idx)) if gp else diff
            if sv is None:
                sv = e_sub
            last_sub_val = sv
            # --- bring down
            if pos + 1 < len(s):
                idx = len(steps)
                digit = s[pos + 1]
                steps.append(Step(idx, "bring_down", "place_value", digit, {"k": k, "pos": pos + 1}))
                bv = as_int(prior.get(idx)) if gp else int(digit)
                if bv is None or bv > 9:
                    bv = int(digit)
                partial_gp = None if sv is None else sv * 10 + bv
                partial = diff * 10 + int(digit)
            k += 1
        idx = len(steps)
        steps.append(Step(idx, "remainder", "remainder",
                          None if last_sub_val is None else str(last_sub_val), {"k": k}))
        return steps

    # --- classification -------------------------------------------------------
    def classify(self, step: Step, value: str, context: Context) -> str:
        n, d = context.problem.operands
        v = as_int(value)
        gp_steps = self.expected_steps(context.problem, context.prior)
        g = gp_steps[step.index]
        if step.kind == "estimate":
            partial = g.meta["partial_prior"]
            if v is None or v > 9 or partial is None:
                return E_UNCLASSIFIED
            if g.expected == "0" and v != 0:
                return "E_ZERO_OMITTED"
            if v * d > partial:
                return "E_EST_HIGH"
            if partial - v * d >= d:
                return "E_EST_LOW"
            return E_UNCLASSIFIED
        if step.kind == "multiply":
            q = g.meta["_q_prior"]
            if v is None or q is None:
                return E_UNCLASSIFIED
            return "E_MULT_FACT" if v in plausible_products(q, d) else E_UNCLASSIFIED
        if step.kind == "subtract":
            a, b = g.meta["_a_prior"], g.meta["_b_prior"]
            if v is None or a is None or b is None:
                return E_UNCLASSIFIED
            kind = classify_subtraction(a, b, v)
            if kind == "regroup":
                return "E_SUB_REGROUP"
            if kind == "basic":
                return "E_SUB_BASIC"
            return E_UNCLASSIFIED
        if step.kind == "bring_down":
            return "E_BRING_DOWN" if v is not None else E_UNCLASSIFIED
        if step.kind == "remainder":
            return "E_REMAINDER" if v is not None else E_UNCLASSIFIED
        return E_UNCLASSIFIED

    def final_correct(self, problem: Problem, final_values: Dict[int, str]) -> bool:
        steps = self.expected_steps(problem)
        quotient = joined_digits([final_values.get(s.index) for s in steps if s.kind == "estimate"])
        rem = [s for s in steps if s.kind == "remainder"][0]
        n, d = problem.operands
        return quotient == str(n // d) and as_int(final_values.get(rem.index)) == n % d

    # --- layout ---------------------------------------------------------------
    def layout(self, problem: Problem) -> Dict[str, Any]:
        n, d = problem.operands
        s = str(n)
        steps = self.expected_steps(problem)
        off = len(str(d)) + 1  # divisor columns, then the bracket column
        col = lambda pos: off + pos  # noqa: E731
        cells: List[Dict[str, Any]] = []
        lines: List[Dict[str, Any]] = []
        for i, ch in enumerate(str(d)):
            cells.append({"r": 1, "c": i, "text": ch})
        cells.append({"r": 1, "c": off - 1, "text": ")", "role": "bracket"})
        for i, ch in enumerate(s):
            cells.append({"r": 1, "c": col(i), "text": ch})
        lines.append({"type": "h", "r": 1, "c0": off, "c1": off + len(s)})
        row = 2
        for st in steps:
            if st.kind == "estimate":
                cells.append({"r": 0, "c": col(st.meta["pos"]), "step": st.index, "w": 1})
            elif st.kind == "multiply":
                w = st.meta["width"]
                cells.append({"r": row, "c": col(st.meta["pos"]) - w + 1, "step": st.index, "w": w, "prefix": "−"})
            elif st.kind == "subtract":
                w = st.meta["width"]
                lines.append({"type": "h", "r": row + 1, "c0": col(st.meta["pos"]) - w + 1, "c1": col(st.meta["pos"]) + 1})
                cells.append({"r": row + 1, "c": col(st.meta["pos"]) - w + 1, "step": st.index, "w": w})
            elif st.kind == "bring_down":
                cells.append({"r": row + 1, "c": col(st.meta["pos"]), "step": st.index, "w": 1, "role": "bring_down"})
                row += 2
            elif st.kind == "remainder":
                cells.append({"r": 0, "c": off + len(s), "text": "R", "role": "label"})
                cells.append({"r": 0, "c": off + len(s) + 1, "step": st.index, "w": 1})
        return {"rows": row + 2, "cols": off + len(s) + 2, "cells": cells, "lines": lines}

    bug_models = (
        BugModel("adjacent_fact", ("multiply",), _bug_mult_fact, 1.0),
        BugModel("smaller_from_larger", ("subtract",), _bug_sfl, 1.5),
        BugModel("borrow_no_decrement", ("subtract",), _bug_no_decrement, 1.0),
        BugModel("subtraction_slip", ("subtract",), _bug_sub_slip, 0.5),
        BugModel("quotient_one_high", ("estimate",), _bug_est_high, 1.0),
        BugModel("quotient_one_low", ("estimate",), _bug_est_low, 1.0),
        BugModel("skipped_zero", ("estimate",), _bug_zero_omitted, 3.0),
        BugModel("wrong_digit_brought_down", ("bring_down",), _bug_bring_down, 1.0),
        BugModel("remainder_wrong", ("remainder",), _bug_remainder, 1.0),
        BugModel("random", ("estimate", "multiply", "subtract", "bring_down", "remainder"), _bug_random, 0.0),
    )
