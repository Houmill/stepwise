"""Simulator variants: different kinds of synthetic students, for testing how well mastery is tracked.

Each variant changes what the simulator assumes, so a tracking rule cannot win by matching one set of
assumptions. Every variant has a tuning split (``-a``) and a held-out split (``-b``, run once).

    classic    the original three procedures and students (splits dev, test, test2)
    base       all seven procedures; otherwise as classic
    learning   gaps close with practice (each opportunity closes part of the distance to 0.85) and
               fade back after breaks (half-life in days); the true state changes during the data
    offgraph   gaps anywhere, no prerequisite propagation, plus two hidden links per student
               (a gap in one skill weakens another that the graph does not connect to it)
    noisy      more slips, partial gaps (0.35 to 0.65), a third of wrong values random
    irregular  short sessions with long breaks (some longer than the 30-day stale limit) and two
               favourite procedures per student
    classroom  closer to what a teacher sees (synth/classroom.py): own bugs per student that can change between
               sessions, harder instances fail more, fast slips and slow skill errors, classes practising in
               lessons on school days with a weekly topic and tiring within a session. Evaluated procedures,
               240 students, one held-out split, generated once and run once (no tuning split).
    final      the held-out split behind the headline (review item C4): base, restricted to the evaluated
               procedures (the original three and the two fraction procedures; addition and decimals are
               experimental). 240 students, new seed, generated once after the rules were frozen, run once.

Truth files of non-classic variants record the variant, any hidden links, the learning rates and, for
learning students, the true proficiency of each learning skill at the start of every attempt (``trace``).
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..curriculum import skills as authored
from ..procedures import default_registry
from . import generator as g

CLASSIC_PROCEDURES = ("subtraction", "long_division", "multiplication")
ALL_PROCEDURES = CLASSIC_PROCEDURES + ("addition", "decimals", "fraction_addsub", "fraction_multiply")
EVALUATED_PROCEDURES = CLASSIC_PROCEDURES + ("fraction_addsub", "fraction_multiply")

MIX_ALL = {"long_division": 0.22, "subtraction": 0.13, "multiplication": 0.13, "addition": 0.13,
           "decimals": 0.13, "fraction_addsub": 0.13, "fraction_multiply": 0.13}

GAP_CANDIDATES_ALL = g.GAP_CANDIDATES + [
    "add_carry", "add_no_carry", "dec_align", "dec_point", "frac_common_den", "frac_equiv",
    "frac_simplify", "frac_mul", "frac_addsub_like",
]


@dataclass(frozen=True)
class Variant:
    name: str
    procedures: Tuple[str, ...] = ALL_PROCEDURES
    n_problems: Tuple[int, int] = (60, 75)
    thin_problems: Tuple[int, int] = (4, 8)
    slip: Tuple[float, float] = (0.02, 0.06)
    careless_slip: Tuple[float, float] = (0.07, 0.10)
    gap_level: Tuple[float, float] = (0.35, 0.35)
    random_bug_share: float = g.RANDOM_BUG_SHARE
    propagation: float = g.PROPAGATION
    gap_candidates: Tuple[str, ...] = tuple(GAP_CANDIDATES_ALL)
    hidden_links: int = 0
    learning: Tuple[float, float] = (0.0, 0.0)   # per-opportunity rate range for gap skills (0 = no learning)
    learn_to: float = 0.85
    forget_half_life_days: float = 0.0
    schedule: str = "daily"                      # daily | irregular | classroom
    focus: bool = False                          # two favourite procedures take 80% of problems


VARIANTS: Dict[str, Variant] = {
    "classic": Variant("classic", procedures=CLASSIC_PROCEDURES),
    "base": Variant("base"),
    "final": Variant("final", procedures=EVALUATED_PROCEDURES),
    "learning": Variant("learning", learning=(0.03, 0.15), forget_half_life_days=40.0, n_problems=(70, 90)),
    "offgraph": Variant("offgraph", propagation=0.0, hidden_links=2,
                        gap_candidates=tuple(s for s in authored.SUBSKILLS if not s.startswith("multi_")
                                             and s not in ("long_division", "dec_addsub", "frac_addsub", "frac_multiplication"))),
    "noisy": Variant("noisy", slip=(0.05, 0.12), careless_slip=(0.10, 0.16), gap_level=(0.35, 0.65), random_bug_share=0.33),
    "irregular": Variant("irregular", schedule="irregular", focus=True, n_problems=(20, 45), thin_problems=(3, 6)),
    "classroom": Variant("classroom", procedures=EVALUATED_PROCEDURES, schedule="classroom"),
}

# split -> (variant, seed, students)
SPLITS: Dict[str, Tuple[str, int, int]] = {
    "dev": ("classic", 1101, 30), "test": ("classic", 2202, 30), "test2": ("classic", 3303, 30),
}
for _v, _seed in [("base", 4100), ("learning", 4200), ("offgraph", 4300), ("noisy", 4400), ("irregular", 4500)]:
    SPLITS[f"{_v}-a"] = (_v, _seed + 1, 40)   # tuning
    SPLITS[f"{_v}-b"] = (_v, _seed + 2, 40)   # held out, run once
SPLITS["final"] = ("final", 5501, 240)        # headline split (C4): generated after the freeze, run once
SPLITS["classroom"] = ("classroom", 6601, 240)  # closer-to-classroom students: held out, run once
SPLITS["final2"] = ("final", 7701, 240)         # rules r6 confirmation: same mix as final, generated after r6, run once


def student_for(truth: g.Truth, registry=None) -> g.SimStudent:
    """The simulated student that matches the truth file's variant."""
    if truth.variant == "classroom":
        from .classroom import ClassroomStudent
        return ClassroomStudent(truth, registry)
    return g.SimStudent(truth, registry)


def registry_for(variant: str):
    procs = VARIANTS[variant].procedures
    return {k: v for k, v in default_registry().items() if k in procs}


def make_truth(alias: str, split: str, seed: int, archetype: str, variant: Variant, registry) -> g.Truth:
    rng = random.Random(f"truth|{split}|{seed}|{alias}|{variant.name}")
    skills = g.step_skills(registry)
    levels = {s: ("strong" if rng.random() < 0.75 else "ok") for s in skills}
    cands = [c for c in variant.gap_candidates if c in skills]
    gaps: List[str] = []
    slip = round(rng.uniform(*variant.slip), 3)
    speed = 1.0
    n = rng.randint(*variant.n_problems)
    if archetype == "single_gap":
        gaps = [rng.choice(cands)]
    elif archetype == "two_gaps":
        gaps = rng.sample(cands, 2)
    elif archetype == "late_gap":
        gaps = ["remainder"]
    elif archetype == "careless":
        slip = round(rng.uniform(*variant.careless_slip), 3)
    elif archetype in ("clean", "slow"):
        levels = {s: "strong" for s in skills}
        speed = 3.0 if archetype == "slow" else 1.0
    elif archetype == "thin":
        n = rng.randint(*variant.thin_problems)
        if rng.random() < 0.5:
            gaps = [rng.choice(cands)]
    for s in gaps:
        levels[s] = "gap"
    gap_p = {s: round(rng.uniform(*variant.gap_level), 3) for s in gaps}
    links: List[List[str]] = []
    if variant.hidden_links:
        prereqs = {(a, b) for a, b in authored.REQUIRES}
        while len(links) < variant.hidden_links:
            a, b = rng.sample(skills, 2)
            if (b, a) not in prereqs and (a, b) not in prereqs and [a, b] not in links:
                links.append([a, b])
    eff = _effective(levels, gap_p, variant.propagation, links)
    learning = {}
    if variant.learning[1] > 0:
        learning = {s: round(rng.uniform(*variant.learning), 3) for s in gaps}
    return g.Truth(alias, split, seed, archetype, gaps, levels, eff, slip, speed, n,
                   variant=variant.name, hidden_links=links, learning=learning,
                   learn_to=variant.learn_to if learning else 0.0,
                   forget_half_life_days=variant.forget_half_life_days if learning else 0.0)


def _effective(levels: Dict[str, str], gap_p: Dict[str, float], propagation: float,
               links: List[List[str]]) -> Dict[str, float]:
    memo: Dict[str, float] = {}

    def p(s: str) -> float:
        if s in memo:
            return memo[s]
        base = gap_p.get(s, g.LEVELS[levels.get(s, "strong")])
        if propagation:
            for pre in authored.prerequisites(s):
                if pre in levels:
                    base *= 1 - propagation * (1 - p(pre))
        memo[s] = base
        return base

    eff = {s: p(s) for s in levels}
    for a, b in links:  # off the graph: half the source's gap carries over
        if levels.get(a) == "gap":
            eff[b] = eff[b] * (1 - 0.5 * (1 - eff[a]))
    return {s: round(v, 4) for s, v in eff.items()}


def _pick(rng: random.Random, mix: Dict[str, float]) -> str:
    x = rng.random() * sum(mix.values())
    for k, w in mix.items():
        x -= w
        if x <= 0:
            return k
    return k


def generate_student(truth: g.Truth, variant: Variant, registry) -> Tuple[List[dict], g.Truth]:
    rng = random.Random(f"session|{truth.split}|{truth.seed}|{truth.alias}|{variant.name}")
    sim = g.SimStudent(truth, registry)
    old_share = g.RANDOM_BUG_SHARE
    g.RANDOM_BUG_SHARE = variant.random_bug_share
    try:
        mix = {k: w for k, w in MIX_ALL.items() if k in registry}
        if variant.focus:
            fav = rng.sample(sorted(mix), 2)
            rest = 0.2 / (len(mix) - 2)
            mix = {k: (0.4 if k in fav else rest) for k in mix}
        events: List[dict] = []
        t = g.START
        seen: set = set()
        left_in_session = rng.randint(8, 12) if variant.schedule == "daily" else rng.randint(2, 8)
        for i in range(truth.n_problems):
            if i and left_in_session == 0:
                if variant.schedule == "daily":
                    days, left_in_session = 1, rng.randint(8, 12)
                else:
                    days = min(60, max(1, int(rng.expovariate(1 / 12.0)) + 1))
                    left_in_session = rng.randint(2, 8)
                t = (t + timedelta(days=days)).replace(hour=8, minute=30) + timedelta(minutes=rng.randint(0, 90))
            left_in_session -= 1
            for _ in range(20):
                pid = _pick(rng, mix)
                problem = registry[pid].generate_problem({}, seed=rng.randint(0, 10 ** 9))
                if problem.id not in seen:
                    break
            seen.add(problem.id)
            aid = f"{truth.alias}-a{i + 1:03d}"
            snap = sim.begin_attempt(t)
            if truth.learning:
                truth.trace.append({"attempt": aid, "at": g.iso(t), "p": snap})
            evs, t, bugs = sim.attempt(problem, aid, t, rng)
            events.extend(evs)
            truth.bug_log.extend(bugs)
            t = t + timedelta(seconds=rng.uniform(5, 40))
    finally:
        g.RANDOM_BUG_SHARE = old_share
    return events, truth


def generate_split(split: str, synth_dir: Path = g.SYNTH_DIR, truth_dir: Path = g.TRUTH_DIR,
                   n: Optional[int] = None) -> List[g.Truth]:
    vname, seed, size = SPLITS[split]
    if vname == "classic":
        return g.generate_split(split, n=n, seed=seed, synth_dir=synth_dir, truth_dir=truth_dir,
                                registry=registry_for("classic"))
    variant, registry = VARIANTS[vname], registry_for(vname)
    n = n if n is not None else size
    rng = random.Random(f"split|{split}|{seed}")
    plan = g.archetype_plan(n)
    rng.shuffle(plan)
    out_s, out_t = Path(synth_dir) / split, Path(truth_dir) / split
    out_s.mkdir(parents=True, exist_ok=True)
    out_t.mkdir(parents=True, exist_ok=True)
    truths = []
    for i, arch in enumerate(plan, 1):
        alias = f"{split}-{i:02d}"
        if variant.schedule == "classroom":
            from . import classroom
            truth = classroom.make_truth(alias, split, seed, arch, variant, registry, i)
            events, truth = classroom.generate_student(truth, variant, registry)
        else:
            truth = make_truth(alias, split, seed, arch, variant, registry)
            events, truth = generate_student(truth, variant, registry)
        (out_s / f"{alias}.jsonl").write_bytes("".join(json.dumps(e, sort_keys=True) + "\n" for e in events).encode("utf-8"))  # LF on every OS
        (out_t / f"{alias}.json").write_bytes((truth.to_json() + "\n").encode("utf-8"))
        truths.append(truth)
    return truths
