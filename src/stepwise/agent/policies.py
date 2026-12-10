"""Deterministic problem-choosing policies (no language model).

- GraphRulesPolicy: reads the same graph tools as the LLM graph agent and
  applies a fixed rule: probe the deepest unresolved skill, else practise the
  top root cause, else explore where errors appeared. It picks the procedure
  and constraints that put the most steps on the target skill, measured from
  the procedures' own step engines (so it works for any procedure module).
- BaselineRulesPolicy: final answers only. Repeats the procedure the student
  got wrong, moves on after three right in a row ("drill the symptom").
- RandomPolicy and FixedSequencePolicy: the non-agent baselines.
"""

from __future__ import annotations

import random
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from ..procedures import Procedure, default_registry
from ..procedures.base import ConstraintError
from ..rules.mastery import load_config
from .validator import Decision


def _constraint_options(proc: Procedure) -> List[Dict[str, Any]]:
    opts: List[Dict[str, Any]] = [{}]
    for f in proc.features:
        if f.multi:
            continue
        for v in f.values:
            opts.append({f.name: v})
    return opts


@lru_cache(maxsize=None)
def probe_table(skill: str) -> List[Tuple[float, str, Tuple[Tuple[str, Any], ...]]]:
    """(mean steps exercising skill per problem, procedure, constraints), best first."""
    reg = default_registry()
    out = []
    for proc in reg.values():
        if skill not in proc.skills_used:
            continue
        for cons in _constraint_options(proc):
            counts = []
            for s in range(12):
                try:
                    p = proc.generate_problem(cons, seed=f"probe:{s}")
                except ConstraintError:
                    break
                if proc.difficulty(p) > proc.entry_difficulty + 1:
                    continue
                counts.append(sum(1 for st in proc.expected_steps(p) if st.skill == skill))
            if len(counts) >= 6:
                out.append((round(sum(counts) / len(counts), 3), proc.id, tuple(sorted(cons.items()))))
    out.sort(key=lambda x: (-x[0], x[1], x[2]))
    return out


def best_probe(skill: str, avoid: int = 0) -> Optional[Tuple[str, Dict[str, Any]]]:
    table = probe_table(skill)
    if not table:
        return None
    _, pid, cons = table[min(avoid, len(table) - 1)]
    return pid, dict(cons)


class GraphRulesPolicy:
    name = "graph-rules"
    view_kind = "graph"
    label = "rule-based graph policy (deterministic, no LLM)"

    def decide(self, view, feedback: Optional[str] = None, attempt: int = 0) -> Decision:
        cfg = load_config()
        rc = view.get_root_cause()
        mastery = {m["skill"]: m for m in view.get_mastery_summary()}
        sub = {k: m for k, m in mastery.items() if not m["whole_procedure"]}

        def unresolved(skill: str) -> bool:
            m = sub.get(skill)
            return m is None or m["status"] == "unknown" or m["opportunities"] < cfg["min_opportunities"]

        target, why = None, ""
        if rc["causes"]:
            top = rc["causes"][0]
            below = [s for s in top["unresolved_below"] if unresolved(s)]
            if below:
                target = below[0]
                why = (f"Root cause so far is {top['skill']} (path {' -> '.join(top['path'])}), but {target} "
                       f"beneath it has too little evidence; probe {target} to confirm or rule it out.")
            else:
                target = top["skill"]
                why = (f"Root cause {top['skill']} ({top['accuracy']:.0%} first-entry accuracy, explains "
                       f"{', '.join(top['explains'])}); practise it in isolation.")
        elif rc["not_enough_evidence"]:
            target = rc["not_enough_evidence"][0]
            why = f"{', '.join(rc['struggling'])} struggling but {target} is unresolved; gather evidence on it."
        else:
            cands = [m for m in sub.values() if m["status"] != "mastered"] or list(sub.values())
            cands.sort(key=lambda m: (m["accuracy"] if m["accuracy"] is not None else 2.0,
                                      m["opportunities"], m["skill"]))
            weakest = cands[0]["accuracy"]
            # Coverage: when nothing seen so far is clearly weak, a sub-skill nobody has seen enough of is the
            # likeliest hiding place for a gap; probe the one with the fewest opportunities.
            untested = sorted((m for m in sub.values() if unresolved(m["skill"]) and best_probe(m["skill"])),
                              key=lambda m: (m["opportunities"], m["skill"]))
            if untested and (weakest is None or weakest > cfg["struggling_max_accuracy"]):
                target, n_opp = untested[0]["skill"], untested[0]["opportunities"]
                why = (f"No root cause yet and nothing seen so far is below the struggling threshold. {target} has too little "
                       f"evidence to judge ({n_opp} opportunities, {cfg['min_opportunities']} needed); probe it.")
            else:
                target = cands[0]["skill"]
                acc, n_opp = cands[0]["accuracy"], cands[0]["opportunities"]
                seen = "no data" if acc is None else f"{acc:.0%} right on {n_opp} opportunities"
                why = f"No root cause yet. {target} has the weakest evidence ({seen}); probe it."
        probe = best_probe(target, avoid=attempt)
        if probe is None:
            return Decision("long_division", {}, None, why + " (no procedure isolates it)", self.name)
        pid, cons = probe
        return Decision(pid, cons, target, why, self.name)


class HypothesisRulesPolicy(GraphRulesPolicy):
    """The rule-based graph policy run as a hypothesis loop: when the recent first entries on the skill it would
    probe include wrong ones, the proposal becomes a probe that cites them. Deterministic, no LLM; it does not read
    the behaviour summary, so its choices are the graph policy's."""

    name = "hypothesis-rules"
    view_kind = "hypothesis"
    label = "rule-based hypothesis loop (deterministic, no LLM)"

    def decide(self, view, feedback: Optional[str] = None, attempt: int = 0) -> Decision:
        d = super().decide(view, feedback, attempt)
        d.agent = self.name
        if d.target_skill is None:
            return d
        ev = view.get_recent_evidence(d.target_skill)
        wrong = [e["entry"] for e in ev if e["correct"] is False]
        if wrong:
            d.basis = wrong[:4]
            d.rationale = (f"Suspect {d.target_skill}: {len(wrong)} of the last {len(ev)} first entries on it were "
                           f"wrong. " + d.rationale)
        return d


class BaselineRulesPolicy:
    name = "baseline-rules"
    view_kind = "baseline"
    label = "rule-based final-answers policy (deterministic, no LLM)"
    order = ["long_division", "subtraction", "multiplication"]

    def decide(self, view, feedback: Optional[str] = None, attempt: int = 0) -> Decision:
        recent = view.get_recent_attempts()
        if not recent:
            return Decision("long_division", {}, None, "Start with the target procedure.", self.name)
        last = recent[0]
        pid = last["procedure"]
        streak = 0
        for r in recent:
            if r["procedure"] == pid and r["final_correct"]:
                streak += 1
            else:
                break
        if streak >= 3:
            nxt = self.order[(self.order.index(pid) + 1) % len(self.order)] if pid in self.order else self.order[0]
            return Decision(nxt, {}, None, f"Three {pid} answers right in a row; move on to {nxt}.", self.name)
        why = f"The last {pid} answer was {'right' if last['final_correct'] else 'wrong'}; give another {pid} problem."
        return Decision(pid, {}, None, why, self.name)


class RandomPolicy:
    name = "random"
    view_kind = "baseline"
    label = "random problem selection"

    def __init__(self, seed: Any = 0):
        self.rng = random.Random(f"random-policy|{seed}")

    def decide(self, view, feedback: Optional[str] = None, attempt: int = 0) -> Decision:
        reg = default_registry()
        pid = self.rng.choice(sorted(reg))
        opts = _constraint_options(reg[pid])
        return Decision(pid, self.rng.choice(opts), None, "random", self.name)


FIXED_SEQUENCE: List[Tuple[str, Dict[str, Any]]] = [
    ("subtraction", {"needs_regroup": "none", "digits": 2}),
    ("subtraction", {"needs_regroup": "one", "digits": 3}),
    ("multiplication", {"multiplier_digits": 1, "multiplicand_digits": 2}),
    ("long_division", {"dividend_digits": 2}),
    ("subtraction", {"needs_regroup": "several", "digits": 3}),
    ("multiplication", {"multiplier_digits": 1, "multiplicand_digits": 3}),
    ("long_division", {"dividend_digits": 3}),
    ("subtraction", {"regroup_across_zero": True, "digits": 3}),
    ("long_division", {"dividend_digits": 3, "zero_in_quotient": True}),
    ("multiplication", {"multiplier_digits": 2, "multiplicand_digits": 2}),
    ("long_division", {"dividend_digits": 4}),
    ("subtraction", {"digits": 4}),
]


class FixedSequencePolicy:
    name = "fixed-sequence"
    view_kind = "baseline"
    label = "fixed easy-to-hard sequence"

    def __init__(self):
        self.i = 0

    def decide(self, view, feedback: Optional[str] = None, attempt: int = 0) -> Decision:
        pid, cons = FIXED_SEQUENCE[self.i % len(FIXED_SEQUENCE)]
        if attempt == 0:
            self.i += 1
        else:
            cons = {}
        return Decision(pid, dict(cons), None, f"step {self.i} of the fixed sequence", self.name)
