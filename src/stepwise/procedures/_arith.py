"""Arithmetic helpers shared by procedure modules (bug patterns, plausibility)."""

from __future__ import annotations

from typing import List, Optional, Set

from .base import digits_of


def needs_regroup(a: int, b: int) -> bool:
    """Whether column subtraction a - b (a >= b) needs any borrow."""
    da, db = digits_of(a), digits_of(b)
    borrow = 0
    for i in range(len(da)):
        top = da[i] - borrow
        bot = db[i] if i < len(db) else 0
        if top < bot:
            return True
        borrow = 0
    return False


def borrow_columns(a: int, b: int) -> Set[int]:
    """Columns (ones = 0) that receive or lend in a - b."""
    da, db = digits_of(a), digits_of(b)
    eff = list(da)
    involved: Set[int] = set()
    for c in range(len(da)):
        bot = db[c] if c < len(db) else 0
        if eff[c] < bot:
            j = c + 1
            while j < len(eff) and eff[j] == 0:
                j += 1
            if j >= len(eff):
                break
            eff[j] -= 1
            for k in range(j - 1, c, -1):
                eff[k] = 9
            involved.update(range(c, j + 1))
            eff[c] += 10
    return involved


def smaller_from_larger(a: int, b: int) -> int:
    """The classic bug: in each column subtract the smaller digit from the larger."""
    da, db = digits_of(a), digits_of(b)
    out = []
    for i in range(len(da)):
        bot = db[i] if i < len(db) else 0
        out.append(abs(da[i] - bot))
    return int("".join(str(d) for d in reversed(out)))


def borrow_no_decrement(a: int, b: int) -> int:
    """Bug: add ten where needed but never decrement the lending column."""
    da, db = digits_of(a), digits_of(b)
    out = []
    for i in range(len(da)):
        bot = db[i] if i < len(db) else 0
        top = da[i]
        if top < bot:
            top += 10
        out.append(top - bot)
    return int("".join(str(d % 10) for d in reversed(out)))


def digit_diff_columns(x: int, y: int) -> Optional[List[int]]:
    """Columns where x and y differ, or None when their lengths differ by >1."""
    dx, dy = digits_of(x), digits_of(y)
    if abs(len(dx) - len(dy)) > 1:
        return None
    n = max(len(dx), len(dy))
    dx += [0] * (n - len(dx))
    dy += [0] * (n - len(dy))
    return [i for i in range(n) if dx[i] != dy[i]]


def classify_subtraction(a: int, b: int, value: int) -> Optional[str]:
    """Classify a wrong whole-number difference for a - b.

    Returns 'regroup', 'basic' or None (no rule matches). Rule order:
      1. regrouping needed and value is a known regrouping bug
         (smaller-from-larger, borrow without decrement)        -> regroup
      2. regrouping needed and the wrong digits are all in
         columns that take part in the regrouping                -> regroup
      3. the value differs from a - b in one column by 1 or 2     -> basic
      4. otherwise                                                -> None
    """
    expected = a - b
    if a < b:
        return None
    regroup = needs_regroup(a, b)
    if regroup:
        if value in (smaller_from_larger(a, b), borrow_no_decrement(a, b)):
            return "regroup"
        cols = digit_diff_columns(value, expected)
        involved = borrow_columns(a, b)
        if cols and set(cols) <= involved:
            return "regroup"
    cols = digit_diff_columns(value, expected)
    if cols is not None and len(cols) == 1:
        c = cols[0]
        dv = digits_of(value) + [0] * 10
        de = digits_of(expected) + [0] * 10
        if abs(dv[c] - de[c]) <= 2:
            return "basic"
    return None


def plausible_products(q: int, d: int) -> Set[int]:
    """Values a child plausibly writes for q x d: neighbouring facts and near misses."""
    true = q * d
    out: Set[int] = set()
    for a in (q - 1, q, q + 1):
        for b in (d - 1, d, d + 1):
            if a >= 0 and b >= 0:
                out.add(a * b)
    for delta in (1, 2, 10):
        out.add(true + delta)
        if true - delta >= 0:
            out.add(true - delta)
    if true >= 10:
        s = str(true)
        out.add(int(s[::-1]))
    out.discard(true)
    return out
