"""Synthetic students (BUILD_BRIEF section 11).

Each student has a hidden proficiency per sub-skill (strong 0.97, ok 0.85,
gap 0.35): the probability that a first entry on a step exercising that skill
is right. A global slip rate adds careless errors. Wrong values come from each
procedure's bug models (plausible, not random), with a small share of random
values. Sessions mix all procedures, drawn from one shared set of proficiencies,
so a gap shows up wherever the skill is used.

Modelling assumption (stated in the README): a weak prerequisite also lowers
the effective proficiency of the skills that REQUIRE it, by a factor
``1 - PROPAGATION * (1 - p_prereq)``. The diagnosis looks for exactly this kind
of structure, which is the circularity the README warns about.

Output, per student: a session JSONL in the same event format the browser
produces (data/synth/<split>/<alias>.jsonl) and a truth file
(data/truth/<split>/<alias>.json). Truth is never loaded into a store.
"""

from __future__ import annotations

import json
import math
import random
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..curriculum import skills as authored
from ..procedures import Procedure, all_procedures, default_registry
from ..procedures.base import Problem, Step, same

ROOT = Path(__file__).resolve().parents[3]
SYNTH_DIR = ROOT / "data" / "synth"
TRUTH_DIR = ROOT / "data" / "truth"

LEVELS = {"strong": 0.97, "ok": 0.85, "gap": 0.35}
SELF_CORRECT = {"strong": 0.5, "ok": 0.3, "gap": 0.1}
PROPAGATION = 0.25
RANDOM_BUG_SHARE = 0.08
SPLIT_SEEDS = {"dev": 1101, "test": 2202, "test2": 3303}  # test2: generated after r4, run once
SPLIT_SIZES = {"dev": 30, "test": 30, "test2": 30}
START = datetime(2026, 11, 2, 8, 30, tzinfo=timezone.utc)

ARCHETYPES: List[Tuple[str, float]] = [
    ("single_gap", 0.40),
    ("two_gaps", 0.15),
    ("careless", 0.15),
    ("clean", 0.10),
    ("thin", 0.10),
    ("slow", 0.05),
    ("late_gap", 0.05),
]
GAP_ARCHETYPES = ("single_gap", "two_gaps", "late_gap")
NO_GAP_ARCHETYPES = ("careless", "clean", "slow")

# Prerequisite sub-skills a planted gap may sit in (remainder is the "late" skill)
GAP_CANDIDATES = [
    "sub_regroup", "sub_regroup", "mult_facts_high", "mult_facts_low", "quotient_estimate",
    "place_value", "sub_no_regroup", "zero_in_quotient", "mult_carry",
]
PROCEDURE_MIX = {"long_division": 0.5, "subtraction": 0.3, "multiplication": 0.2}
STEP_SECONDS = {  # median seconds per step kind
    "estimate": 6.0, "multiply": 5.0, "subtract": 5.0, "bring_down": 2.5, "remainder": 3.0,
    "regroup": 3.5, "subtract_column": 3.5, "result_digit": 2.0,
    "multiply_digit": 4.0, "carry": 2.0, "shift": 2.0, "add_column": 3.0,
}


def iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def step_skills(registry=None) -> List[str]:
    out: List[str] = []
    for p in all_procedures(registry):
        for s in p.skills_used:
            if s not in out:
                out.append(s)
    return out


def effective(levels: Dict[str, str]) -> Dict[str, float]:
    """Effective per-skill probabilities with prerequisite propagation."""
    memo: Dict[str, float] = {}

    def p(s: str) -> float:
        if s in memo:
            return memo[s]
        base = LEVELS[levels.get(s, "strong")]
        for pre in authored.prerequisites(s):
            if pre in levels:
                base *= 1 - PROPAGATION * (1 - p(pre))
        memo[s] = round(base, 4)
        return memo[s]

    return {s: p(s) for s in levels}


@dataclass
class Truth:
    alias: str
    split: str
    seed: int
    archetype: str
    gaps: List[str]
    levels: Dict[str, str]
    effective: Dict[str, float]
    slip: float
    speed: float
    n_problems: int
    bug_log: List[Dict[str, Any]] = field(default_factory=list)
    # variant fields (absent from classic truth files)
    variant: str = "classic"
    hidden_links: List[List[str]] = field(default_factory=list)  # [source, target]: a gap weakens target, off the graph
    learning: Dict[str, float] = field(default_factory=dict)      # skill -> share of the distance to `learn_to` per opportunity
    learn_to: float = 0.0
    forget_half_life_days: float = 0.0
    trace: List[Dict[str, Any]] = field(default_factory=list)     # per attempt: the learning skills' p at its start
    # classroom variant (synth/classroom.py)
    own_bugs: Dict[str, str] = field(default_factory=dict)        # "procedure:step_kind" -> the student's own bug
    bug_switches: List[Dict[str, Any]] = field(default_factory=list)  # own bug changed at the start of a session
    school_class: Optional[int] = None

    def to_json(self) -> str:
        d = asdict(self)
        for k, default in _VARIANT_DEFAULTS.items():
            if d.get(k) == default:
                d.pop(k)
        return json.dumps(d, indent=1, sort_keys=True)

    def p_right(self, skill: str, attempt_index: Optional[int] = None) -> float:
        """True probability of a right first entry on the skill (before attempt ``attempt_index``)."""
        p = self.effective.get(skill, LEVELS["strong"])
        if attempt_index is not None and self.trace and skill in self.learning:
            p = self.trace[min(attempt_index, len(self.trace) - 1)]["p"][skill]
        return p * (1 - self.slip)

    @staticmethod
    def from_json(text: str) -> "Truth":
        return Truth(**json.loads(text))


_VARIANT_DEFAULTS = {"variant": "classic", "hidden_links": [], "learning": {}, "learn_to": 0.0,
                     "forget_half_life_days": 0.0, "trace": [], "own_bugs": {}, "bug_switches": [],
                     "school_class": None}


def make_truth(alias: str, split: str, seed: int, archetype: str, registry=None) -> Truth:
    rng = random.Random(f"truth|{split}|{seed}|{alias}")
    skills = step_skills(registry)
    levels = {s: ("strong" if rng.random() < 0.75 else "ok") for s in skills}
    gaps: List[str] = []
    slip = round(rng.uniform(0.02, 0.06), 3)
    speed = 1.0
    n = rng.randint(40, 50)
    if archetype == "single_gap":
        gaps = [rng.choice(GAP_CANDIDATES)]
    elif archetype == "two_gaps":
        first = rng.choice(GAP_CANDIDATES)
        second = rng.choice([g for g in GAP_CANDIDATES if g != first])
        gaps = [first, second]
    elif archetype == "late_gap":
        gaps = ["remainder"]
    elif archetype == "careless":
        slip = round(rng.uniform(0.07, 0.10), 3)
    elif archetype == "clean":
        levels = {s: "strong" for s in skills}
    elif archetype == "slow":
        levels = {s: "strong" for s in skills}
        speed = 3.0
    elif archetype == "thin":
        n = rng.randint(3, 6)
        if rng.random() < 0.5:
            gaps = [rng.choice(GAP_CANDIDATES)]
    for g in gaps:
        levels[g] = "gap"
    return Truth(alias, split, seed, archetype, gaps, levels, effective(levels), slip, speed, n)


class SimStudent:
    """Simulates one student working problems step by step."""

    def __init__(self, truth: Truth, registry=None):
        self.truth = truth
        self.registry = registry if registry is not None else default_registry()
        self.p = dict(truth.effective)      # current proficiency (changes only for learning students)
        self.p0 = dict(truth.effective)
        self.last_practice: Dict[str, datetime] = {}

    def _p_right(self, skill: str) -> float:
        return self.p.get(skill, LEVELS["strong"]) * (1 - self.truth.slip)

    def begin_attempt(self, at: datetime) -> Dict[str, float]:
        """Forgetting since the last practice; returns the learning skills' p at the start of the attempt."""
        hl = self.truth.forget_half_life_days
        for s in self.truth.learning:
            if hl and s in self.last_practice:
                days = (at - self.last_practice[s]).total_seconds() / 86400
                if days > 1:
                    self.p[s] = self.p0[s] + (self.p[s] - self.p0[s]) * 0.5 ** (days / hl)
        return {s: round(self.p[s], 4) for s in sorted(self.truth.learning)}

    def _practised(self, skill: str, at: datetime) -> None:
        rate = self.truth.learning.get(skill)
        if rate:
            self.p[skill] += rate * (self.truth.learn_to - self.p[skill])
            self.last_practice[skill] = at

    def _wrong_value(self, proc: Procedure, problem: Problem, step: Step, gp: str,
                     prior: Dict[int, str], rng: random.Random) -> Tuple[str, str]:
        if rng.random() >= RANDOM_BUG_SHARE:
            options = []
            for b in proc.bug_models_for(step.kind):
                if b.weight <= 0:
                    continue
                v = b.fn(problem, step, gp, prior, rng)
                if v is not None and not proc.accepts(step, v, gp):
                    options.append((b.weight, b.name, v))
            if options:
                total = sum(w for w, _, _ in options)
                x = rng.random() * total
                for w, name, v in options:
                    x -= w
                    if x <= 0:
                        return v, name
                return options[-1][2], options[-1][1]
        for b in proc.bug_models_for(step.kind):
            if b.name == "random":
                v = b.fn(problem, step, gp, prior, rng)
                if v is not None and not proc.accepts(step, v, gp):
                    return v, "random"
        return str(int(gp) + 11) if gp and gp.isdigit() else "99", "random"

    def attempt(self, problem: Problem, attempt_id: str, start: datetime, rng: random.Random,
                mode: str = "synthetic") -> Tuple[List[dict], datetime, List[Dict[str, Any]]]:
        proc = self.registry[problem.procedure]
        steps = proc.expected_steps(problem)
        t = start
        events = [{
            "type": "attempt_start", "attempt_id": attempt_id, "student": self.truth.alias,
            "problem": {"procedure": problem.procedure, "operands": list(problem.operands)},
            "at": iso(t), "mode": mode, "feedback": "end",
        }]
        prior: Dict[int, str] = {}
        bugs: List[Dict[str, Any]] = []
        n = 0
        for step in steps:
            gp_steps = proc.expected_steps(problem, prior)
            gp = gp_steps[step.index].expected
            level = self.truth.levels.get(step.skill, "strong")
            secs = STEP_SECONDS.get(step.kind, 3.0) * self.truth.speed
            if level == "gap":
                secs *= 1.6
            secs *= math.exp(rng.gauss(0, 0.35))
            if rng.random() < 0.012:
                secs += rng.uniform(150, 600)  # idle gap
            ms = int(secs * 1000)
            t = t + timedelta(milliseconds=ms)
            if gp is None:
                # no sensible value given the student's own work: they write the correct one
                value, bug = step.expected or "0", None
                right = True
            else:
                right = rng.random() < self._p_right(step.skill)
                if right:
                    value, bug = gp, None
                else:
                    value, bug = self._wrong_value(proc, problem, gp_steps[step.index], gp, prior, rng)
            eid = f"{attempt_id}:e{n}"
            n += 1
            events.append({
                "type": "entry", "attempt_id": attempt_id, "entry_id": eid, "step_index": step.index,
                "step_kind": step.kind, "value": value, "at": iso(t), "ms_since_prev": ms, "replaces": None,
            })
            if bug:
                bugs.append({"entry_id": eid, "bug": bug, "skill": step.skill, "step_kind": step.kind})
            prior[step.index] = value
            if gp is not None:
                self._practised(step.skill, t)
            if bug and rng.random() < SELF_CORRECT[level]:
                ms2 = int(rng.uniform(1500, 6000) * self.truth.speed)
                t = t + timedelta(milliseconds=ms2)
                eid2 = f"{attempt_id}:e{n}"
                n += 1
                events.append({
                    "type": "entry", "attempt_id": attempt_id, "entry_id": eid2, "step_index": step.index,
                    "step_kind": step.kind, "value": gp, "at": iso(t), "ms_since_prev": ms2, "replaces": eid,
                })
                prior[step.index] = gp
        t = t + timedelta(milliseconds=int(rng.uniform(1000, 3000)))
        events.append({"type": "attempt_end", "attempt_id": attempt_id, "at": iso(t)})
        return events, t, bugs


def random_problem(rng: random.Random, registry=None, mix: Dict[str, float] = PROCEDURE_MIX) -> Problem:
    reg = registry if registry is not None else default_registry()
    pids = [p for p in mix if p in reg]
    x = rng.random() * sum(mix[p] for p in pids)
    pid = pids[-1]
    for p in pids:
        x -= mix[p]
        if x <= 0:
            pid = p
            break
    return reg[pid].generate_problem({}, seed=rng.randint(0, 10 ** 9))


def generate_student(truth: Truth, registry=None) -> Tuple[List[dict], Truth]:
    rng = random.Random(f"session|{truth.split}|{truth.seed}|{truth.alias}")
    sim = SimStudent(truth, registry)
    events: List[dict] = []
    day = 0
    t = START
    per_day = rng.randint(8, 12)
    seen: set = set()
    for i in range(truth.n_problems):
        if i and i % per_day == 0:
            day += 1
            t = START + timedelta(days=day, minutes=rng.randint(0, 90))
        for _ in range(20):
            problem = random_problem(rng, registry)
            if problem.id not in seen:
                break
        seen.add(problem.id)
        aid = f"{truth.alias}-a{i + 1:03d}"
        evs, t, bugs = sim.attempt(problem, aid, t, rng)
        events.extend(evs)
        truth.bug_log.extend(bugs)
        t = t + timedelta(seconds=rng.uniform(5, 40))
    return events, truth


def archetype_plan(n: int) -> List[str]:
    raw = [(a, share * n) for a, share in ARCHETYPES]
    counts = {a: int(math.floor(x)) for a, x in raw}
    rest = n - sum(counts.values())
    for a, x in sorted(raw, key=lambda ax: -(ax[1] - math.floor(ax[1])))[:rest]:
        counts[a] += 1
    plan: List[str] = []
    for a, _ in ARCHETYPES:
        plan += [a] * counts[a]
    return plan


def generate_split(split: str, n: Optional[int] = None, seed: Optional[int] = None,
                   synth_dir: Path = SYNTH_DIR, truth_dir: Path = TRUTH_DIR, registry=None) -> List[Truth]:
    n = n if n is not None else SPLIT_SIZES[split]
    seed = seed if seed is not None else SPLIT_SEEDS[split]
    rng = random.Random(f"split|{split}|{seed}")
    plan = archetype_plan(n)
    rng.shuffle(plan)
    out_s = Path(synth_dir) / split
    out_t = Path(truth_dir) / split
    out_s.mkdir(parents=True, exist_ok=True)
    out_t.mkdir(parents=True, exist_ok=True)
    truths = []
    for i, arch in enumerate(plan, 1):
        alias = f"{split}-{i:02d}"
        truth = make_truth(alias, split, seed, arch, registry)
        events, truth = generate_student(truth, registry)
        (out_s / f"{alias}.jsonl").write_bytes("".join(json.dumps(e, sort_keys=True) + "\n" for e in events).encode("utf-8"))  # LF on every OS
        (out_t / f"{alias}.json").write_bytes((truth.to_json() + "\n").encode("utf-8"))
        truths.append(truth)
    return truths


def load_truths(split: str, truth_dir: Path = TRUTH_DIR) -> List[Truth]:
    return [Truth.from_json(p.read_text(encoding="utf-8")) for p in sorted((Path(truth_dir) / split).glob("*.json"))]
