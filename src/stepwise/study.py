"""The pilot session protocol (STEPWISE_EXPERIMENTS_PROMPT.md, section 5): the same problems in the same order for
every participant, from a fixed seed.

Warm-up: 3 problems (one per procedure, not analysed). Main block: 24 problems, 8 column subtraction (all
regrouping, 3 across a zero), 8 multiplication (3 digits by 2 digits), 8 long division (4-digit dividend), in the
order subtraction, multiplication, division repeated, chosen so that each half of the main block exercises every
sub-skill the whole block exercises. Feedback: order A gives end feedback for main problems 1-12 and step feedback
for 13-24; order B the reverse (odd participant numbers A, even B). Warm-up uses the first half's feedback.

    python -m stepwise.study     # writes web/src/fixtures/study.json, which the browser's study mode reads
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Set

from .procedures import get

SEED = 20261212
ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "web" / "src" / "fixtures" / "study.json"
ORDER = ("subtraction", "multiplication", "long_division")
ORDERS = {"A": ["end", "step"], "B": ["step", "end"]}  # feedback for main problems 1-12, then 13-24


def _operands(pid: str, rng: random.Random, across_zero: bool = False) -> List[int]:
    if pid == "subtraction":
        while True:
            a = rng.randint(2100, 9999)
            if across_zero:
                s = list(str(a))
                s[rng.choice([1, 2])] = "0"
                a = int("".join(s))
            b = rng.randint(100, a - 1000)
            if not get(pid).valid_operands([a, b]):
                continue
            p = get(pid).problem([a, b])
            if 'needs_regroup="none"' not in p.features and ("regroup_across_zero=true" in p.features) == across_zero:
                return [a, b]
    if pid == "multiplication":
        return [rng.randint(100, 999), rng.choice([d for d in range(12, 100) if d % 10])]
    return [rng.randint(1000, 9999), rng.randint(3, 9)]


def skills_of(problem: Dict[str, Any]) -> Set[str]:
    proc = get(problem["procedure"])
    return {s.skill for s in proc.expected_steps(proc.problem(problem["operands"]))}


def protocol(seed: int = SEED) -> Dict[str, Any]:
    rng = random.Random(seed)
    warmup = [{"procedure": pid, "operands": _operands(pid, rng)} for pid in ORDER]
    for tries in range(10_000):
        zeros = set(rng.sample(range(8), 3))
        main = []
        for k in range(8):
            for pid in ORDER:
                main.append({"procedure": pid, "operands": _operands(pid, rng, pid == "subtraction" and k in zeros)})
        first = set().union(*(skills_of(p) for p in main[:12]))
        second = set().union(*(skills_of(p) for p in main[12:]))
        if first == second:
            return {"seed": seed, "tries": tries + 1, "warmup": warmup, "main": main,
                    "skills": sorted(first), "orders": ORDERS}
    raise RuntimeError("no protocol found")


def feedback_for(order: str, block: str, index: int) -> str:
    """Feedback mode of main problem ``index`` (0-23) or of a warm-up problem, for order A or B."""
    first, second = ORDERS[order]
    return first if block == "warmup" or index < 12 else second


def main() -> int:
    FIXTURE.write_bytes((json.dumps(protocol(), indent=1) + "\n").encode("utf-8"))
    print(f"wrote {FIXTURE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
