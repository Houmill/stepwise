"""The procedure interface.

Every written procedure (subtraction, long division, multiplication, ...) is one
module implementing :class:`Procedure`. Nothing outside ``stepwise.procedures``
may contain procedure-specific logic: the importer, mastery rules, queries,
synthetic generator, agent and evaluation all work through this interface.

Values are always strings (what a student types). ``as_int`` parses them.
"""

from __future__ import annotations

import json
import random
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

E_UNCLASSIFIED = "E_UNCLASSIFIED"


class ConstraintError(ValueError):
    """Constraints are unknown, malformed, or cannot be satisfied."""


@dataclass(frozen=True)
class ErrorTypeDef:
    id: str
    name: str
    description: str
    points_to: Tuple[str, ...]  # skill ids; empty for E_UNCLASSIFIED


@dataclass(frozen=True)
class FeatureSpec:
    """A constraint the problem generator accepts.

    ``values`` is the closed set of allowed values. When ``multi`` is true the
    constraint value is a list (a subset of ``values``)."""

    name: str
    values: Tuple[Any, ...]
    multi: bool = False
    description: str = ""


@dataclass(frozen=True)
class Problem:
    procedure: str
    operands: Tuple[int, ...]
    features: Tuple[str, ...] = ()

    @property
    def id(self) -> str:
        return f"{self.procedure}:{'-'.join(str(o) for o in self.operands)}"

    def feature_dict(self) -> Dict[str, Any]:
        out = {}
        for f in self.features:
            k, _, v = f.partition("=")
            out[k] = json.loads(v)
        return out


@dataclass
class Step:
    index: int
    kind: str
    skill: str
    expected: Optional[str]  # absolute value, or given-prior value (None = unanswerable)
    meta: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Context:
    """What the classifier sees for one wrong entry."""

    problem: Problem
    steps_abs: List[Step]
    prior: Dict[int, str]  # latest committed value per step index *before* this entry
    expected_given_prior: Optional[str]


# A bug model returns a plausible wrong value, or None when it does not apply.
BugFn = Callable[[Problem, Step, str, Dict[int, str], random.Random], Optional[str]]


@dataclass(frozen=True)
class BugModel:
    name: str
    step_kinds: Tuple[str, ...]
    fn: BugFn
    weight: float = 1.0


def is_digits(value: Optional[str]) -> bool:
    """Only the ASCII digits 0-9, at least one. ``str.isdigit`` alone also accepts characters such as
    '²' (which ``int`` rejects) and digits of other scripts (which the browser engine rejects)."""
    return bool(value) and value.isascii() and value.isdigit()


def as_int(value: Optional[str]) -> Optional[int]:
    """Parse a typed value as a non-negative integer, else None."""
    if value is None:
        return None
    v = str(value).strip()
    if not is_digits(v) or len(v) > 9:
        return None
    return int(v)


def digits_of(n: int) -> List[int]:
    """Digits of n, ones first."""
    return [int(c) for c in reversed(str(n))]


def feature_strings(feats: Dict[str, Any]) -> Tuple[str, ...]:
    return tuple(f"{k}={json.dumps(v, sort_keys=True)}" for k, v in sorted(feats.items()))


class Procedure(ABC):
    """Interface every procedure module implements (see docs/ADDING_A_PROCEDURE.md)."""

    id: str
    name: str
    whole_skill: Optional[str] = None  # skill judged from whole attempts (final answer)
    step_kinds: Tuple[str, ...] = ()
    skills_used: Tuple[str, ...] = ()
    error_types: Tuple[ErrorTypeDef, ...] = ()
    features: Tuple[FeatureSpec, ...] = ()
    bug_models: Tuple[BugModel, ...] = ()
    entry_difficulty: int = 1
    # Experimental: unit-tested and offered, but outside the evaluated splits, so no accuracy numbers back it
    # and it is kept out of headline claims (README, CLI help and browser menu say so).
    experimental: bool = False

    # --- problems -------------------------------------------------------------
    @abstractmethod
    def describe(self, operands: Sequence[int]) -> Dict[str, Any]:
        """Feature values of a concrete problem (deterministic from operands)."""

    @abstractmethod
    def random_operands(self, rng: random.Random, constraints: Dict[str, Any]) -> Tuple[int, ...]:
        """One random candidate; ``generate_problem`` filters by constraints."""

    @abstractmethod
    def valid_operands(self, operands: Sequence[int]) -> bool:
        """Whether operands are in this procedure's supported range."""

    def difficulty(self, problem: Problem) -> int:
        return 1

    def problem(self, operands: Sequence[int]) -> Problem:
        ops = tuple(int(o) for o in operands)
        if not self.valid_operands(ops):
            raise ConstraintError(f"{self.id}: operands {ops} out of supported range")
        return Problem(self.id, ops, feature_strings(self.describe(ops)))

    def check_constraints(self, constraints: Dict[str, Any]) -> None:
        """Raise ConstraintError unless every constraint is in the closed list."""
        specs = {f.name: f for f in self.features}

        def allowed(x, values) -> bool:  # same type too: True == 1 and 2.0 == 2 in Python
            return any(type(x) is type(y) and x == y for y in values)

        for k, v in (constraints or {}).items():
            if k not in specs:
                raise ConstraintError(f"{self.id}: unknown constraint '{k}'")
            spec = specs[k]
            if spec.multi:
                if not isinstance(v, (list, tuple)) or not v:
                    raise ConstraintError(f"{self.id}: '{k}' must be a non-empty list")
                bad = [x for x in v if not allowed(x, spec.values)]
                if bad:
                    raise ConstraintError(f"{self.id}: '{k}' has values outside {list(spec.values)}: {bad}")
            elif not allowed(v, spec.values):
                raise ConstraintError(f"{self.id}: '{k}'={v!r} not in {list(spec.values)}")

    def satisfies(self, feats: Dict[str, Any], constraints: Dict[str, Any]) -> bool:
        specs = {f.name: f for f in self.features}
        for k, want in (constraints or {}).items():
            have = feats.get(k)
            if specs[k].multi:
                have_list = have if isinstance(have, list) else [have]
                if not set(have_list) <= set(want):
                    return False
            elif have != want:
                return False
        return True

    def generate_problem(
        self,
        constraints: Optional[Dict[str, Any]] = None,
        seed: Any = 0,
        exclude: Sequence[str] = (),
        max_tries: int = 20000,
    ) -> Problem:
        """A problem satisfying the constraints, deterministic from (constraints, seed)."""
        constraints = dict(constraints or {})
        self.check_constraints(constraints)
        rng = random.Random(f"{self.id}|{json.dumps(constraints, sort_keys=True)}|{seed}")
        excluded = set(exclude)
        for _ in range(max_tries):
            ops = self.random_operands(rng, constraints)
            if not self.valid_operands(ops):
                continue
            feats = self.describe(ops)
            if self.satisfies(feats, constraints):
                p = Problem(self.id, tuple(ops), feature_strings(feats))
                if p.id not in excluded:
                    return p
        raise ConstraintError(f"{self.id}: no problem satisfies {constraints}")

    # --- steps ----------------------------------------------------------------
    @abstractmethod
    def expected_steps(self, problem: Problem, prior_entries: Optional[Dict[int, str]] = None) -> List[Step]:
        """Ordered steps. Without ``prior_entries`` each step's ``expected`` is the
        value in the fully correct solution. With ``prior_entries`` (latest value
        per step index) it is the value expected *given what the student already
        wrote upstream*, or None when no sensible value exists. The list of steps
        (indices, kinds, skills) never depends on ``prior_entries``."""

    def accepts(self, step: Step, value: Optional[str], expected: Optional[str]) -> bool:
        """Whether a typed value is right for a step whose expected value is ``expected``.
        Default: the same value. A procedure overrides this where several answers are right
        (e.g. any common denominator, not only the least)."""
        return same(value, expected)

    @abstractmethod
    def classify(self, step: Step, value: str, context: Context) -> str:
        """Exactly one error type id for an entry that is wrong given prior."""

    @abstractmethod
    def final_correct(self, problem: Problem, final_values: Dict[int, str]) -> bool:
        """Whether the final answer (as finally written) is correct."""

    @abstractmethod
    def layout(self, problem: Problem) -> Dict[str, Any]:
        """Grid description the browser renders: rows, cols, cells, lines."""

    # --- helpers --------------------------------------------------------------
    def error_type(self, eid: str) -> ErrorTypeDef:
        for e in self.error_types:
            if e.id == eid:
                return e
        raise KeyError(eid)

    def bug_models_for(self, kind: str) -> List[BugModel]:
        return [b for b in self.bug_models if kind in b.step_kinds]


_DECIMAL = re.compile(r"^([0-9]*)\.([0-9]*)$")


def norm(value: Optional[str]) -> str:
    """Canonical comparison form of a typed value: strip spaces and leading zeros; a decimal
    also loses trailing zeros after the point ("03.50" -> "3.5", "4.0" -> "4", ".5" -> "0.5")."""
    if value is None:
        return ""
    v = str(value).strip()
    if is_digits(v):
        return str(int(v))
    m = _DECIMAL.match(v)
    if m and (m.group(1) or m.group(2)):
        whole = str(int(m.group(1) or "0"))
        frac = m.group(2).rstrip("0")
        return f"{whole}.{frac}" if frac else whole
    return v


def joined_digits(values: Sequence[Optional[str]]) -> str:
    """The number a row of boxes spells, each box read as the importer reads it ('07' is 7); a box that is
    empty or holds no number makes the result a non-number ('?')."""
    return "".join(norm(v) if as_int(v) is not None else "?" for v in values)


def same(a: Optional[str], b: Optional[str]) -> bool:
    return a is not None and b is not None and norm(a) == norm(b)
