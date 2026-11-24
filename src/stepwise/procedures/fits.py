"""Which known error patterns reproduce a wrong entry exactly?

For an entry that is wrong given the student's earlier entries, every bug model of the procedure that applies
to the step is replayed with the same step, expected value and prior entries the simulator would use. A bug
model *fits* when one of the values it can produce equals what was written (after normalising). Bug models that
choose between options are replayed for every option: the random-number generator is replaced by one that
enumerates each choice (and both sides of a weighted coin, ``rng.random() < p``), so the answer does not
depend on luck.

``random`` (an arbitrary wrong value) never fits. Several bug models can fit the same entry; that is reported
as it is. This is deterministic code: no model is consulted.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Set

from .base import Problem, Procedure, Step, norm

NOT_A_PATTERN = {"random"}
MAX_RUNS = 256


class _NotEnumerable(Exception):
    pass


class _EnumRng:
    """Stands in for random.Random: each choice follows a fixed path of option indices (0 beyond it)."""

    def __init__(self, path: List[int]):
        self.path, self.i, self.sizes = path, 0, []

    def _pick(self, n: int) -> int:
        if n <= 0:
            raise _NotEnumerable
        k = self.path[self.i] if self.i < len(self.path) else 0
        self.sizes.append(n)
        self.i += 1
        return min(k, n - 1)

    def choice(self, seq):
        seq = list(seq)
        return seq[self._pick(len(seq))]

    def randint(self, a: int, b: int) -> int:
        if b - a > 50:
            raise _NotEnumerable
        return a + self._pick(b - a + 1)

    def random(self) -> float:
        """Bug models use random() only as a weighted coin (``rng.random() < p``): try both sides."""
        return (0.0, 0.999999)[self._pick(2)]

    def _continuous(self, *a, **k):
        raise _NotEnumerable

    uniform = gauss = sample = shuffle = _continuous


def possible_values(fn, problem: Problem, step: Step, gp: str, prior: Dict[int, str]) -> Optional[Set[str]]:
    """Every value the bug model can write here (normalised), or None if it cannot be enumerated."""
    out: Set[str] = set()
    stack: List[List[int]] = [[]]
    runs = 0
    while stack:
        runs += 1
        if runs > MAX_RUNS:
            return None
        path = stack.pop()
        rng = _EnumRng(path)
        try:
            v = fn(problem, step, gp, dict(prior), rng)
        except _NotEnumerable:
            return None
        if v is not None:
            out.add(norm(str(v)))
        for d in range(len(path), len(rng.sizes)):
            for k in range(1, rng.sizes[d]):
                stack.append(path + [0] * (d - len(path)) + [k])
    return out


def fitting_bugs(proc: Procedure, problem: Problem, step_gp: Step, value: str, gp: Optional[str],
                 prior: Dict[int, str]) -> List[str]:
    """Names of the bug models that reproduce ``value`` on this step, in declaration order."""
    if gp is None:
        return []
    want = norm(str(value))
    out: List[str] = []
    for b in proc.bug_models_for(step_gp.kind):
        if b.name in NOT_A_PATTERN or b.name in out:
            continue
        vals = possible_values(b.fn, problem, step_gp, gp, prior)
        if vals and want in vals and not proc.accepts(step_gp, value, gp):
            out.append(b.name)
    return out
