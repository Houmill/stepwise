"""Classroom variant: synthetic students whose behaviour is closer to what a teacher sees.

The hidden proficiencies, archetypes and prerequisite propagation are those of the ``final`` variant (the
evaluated procedures). What changes is how the student behaves while working:

1. **Own bugs.** Each student has one bug of their own per step kind, drawn once from the procedure's
   systematic bug models (not slips, not random values). When they get a step wrong because of a weak skill, that
   bug is ``OWN_WEIGHT`` times as likely as each of the others, so their errors repeat in a recognisable way
   (systematic bugs: Brown & Burton, 1978). At the start of each new session, the own bug of a step kind the
   student has already got wrong changes with probability ``MIGRATION``: a design assumption, not a measured rate.
2. **Harder instances fail more.** A weak skill does not fail at one flat rate: the chance of a skill error is
   scaled by the instance (``difficulty``): facts with both factors 6 or more are harder, facts with 0, 1, 2, 5 or 10
   easier; borrowing across a zero is harder; a common denominator that is not one of the two is harder, one that
   is (3 and 6) easier.
3. **Careless errors are fast, skill errors slow.** A slip is written faster than a right entry; an error on a
   weak skill more slowly. Slips are noticed and fixed more often than skill errors.
4. **School-shaped sessions.** Students belong to classes of ``CLASS_SIZE``. A class practises on school days only
   (no weekends, no Christmas break), on about ``PRACTICE_DAY`` of them, in a lesson slot; a student misses a
   session with probability ``ABSENT``. A session lasts 8 to 15 minutes, so slow students do fewer problems.
   Slips grow with minutes into the session (``FATIGUE_PER_MIN``). The teacher sets a topic per week (a procedure,
   ``TOPIC_SHARE`` of the problems; the rest is review of the others); classes start the plan at different topics.

None of these numbers is fitted to real student data. They are stated assumptions, chosen before the split was
generated and not changed after it was evaluated.

Brown, J. S., & Burton, R. R. (1978). Diagnostic models for procedural bugs in basic mathematical skills.
Cognitive Science, 2(2), 155-192.
"""

from __future__ import annotations

import math
import random
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..procedures import Procedure
from ..procedures.base import BugModel, Problem, Step
from . import generator as g

OWN_WEIGHT = 6.0
MIGRATION = 0.08
EASY_FACTORS = {0, 1, 2, 5, 10}
EASY_FACT, HARD_FACT, ACROSS_ZERO = 0.5, 1.5, 1.6
DEN_ONE_OF_TWO, DEN_NEW = 0.7, 1.4
MAX_SKILL_ERROR = 0.95
SLIP_SECONDS, SKILL_ERROR_SECONDS = 0.6, 1.3
SLIP_SELF_CORRECT = 0.4
FATIGUE_PER_MIN, FATIGUE_CAP_MIN = 0.03, 30.0
SESSION_BREAK = timedelta(hours=2)            # a longer pause starts a new session

CLASS_SIZE = 30
PRACTICE_DAY = 0.6
ABSENT = 0.05
SESSION_MINUTES = (8.0, 15.0)
TOPIC_SHARE = 0.7
TOPIC_ORDER = ("subtraction", "multiplication", "long_division", "fraction_addsub", "fraction_multiply")
LESSON_SLOTS = ((8, 10), (9, 5), (10, 15), (11, 10), (12, 45), (13, 40))
HOLIDAYS = (date(2026, 12, 21), date(2027, 1, 1))  # inclusive
SCHOOL_WEEKS = 26


def systematic_bugs(proc: Procedure, kind: str) -> List[BugModel]:
    """Bug models that stand for a faulty procedure (not a slip, not a random value)."""
    return [b for b in proc.bug_models_for(kind) if b.weight > 0 and b.name != "random" and "slip" not in b.name]


def _weighted(rng: random.Random, items: Sequence[Tuple[float, Any]]) -> Any:
    x = rng.random() * sum(w for w, _ in items)
    for w, item in items:
        x -= w
        if x <= 0:
            return item
    return items[-1][1]


def _fact_factors(problem: Problem, step: Step) -> Tuple[Optional[int], Optional[int]]:
    m = step.meta
    if step.kind == "multiply_digit":
        return m.get("x"), m.get("y")
    if step.kind == "multiply" and problem.procedure == "long_division":
        return m.get("_q_prior"), problem.operands[1]
    if step.kind in ("convert_num1", "convert_num2", "mul_num", "mul_den") and m.get("factors"):
        a, b = m["factors"]
        return a, b
    return None, None


def difficulty(problem: Problem, step: Step) -> float:
    """Factor on the chance of a skill error for this instance of the step (1 = typical)."""
    a, b = _fact_factors(problem, step)
    if a is not None and b is not None:
        if a in EASY_FACTORS or b in EASY_FACTORS:
            return EASY_FACT
        if a >= 6 and b >= 6:
            return HARD_FACT
        return 1.0
    if step.kind == "regroup" and step.meta.get("orig_top") == 0:
        return ACROSS_ZERO
    if step.kind in ("subtract_column", "result_digit") and step.meta.get("chain_zero"):
        return ACROSS_ZERO
    if step.kind == "common_den" and step.meta.get("dens"):
        d1, d2 = step.meta["dens"]
        if max(d1, d2) % min(d1, d2) == 0:
            return DEN_ONE_OF_TWO
        if math.gcd(d1, d2) > 1:
            return DEN_NEW
    return 1.0


class ClassroomStudent(g.SimStudent):
    """A simulated student with own bugs, instance difficulty, outcome-dependent timing and fatigue."""

    def __init__(self, truth: g.Truth, registry=None):
        super().__init__(truth, registry)
        self.own = dict(truth.own_bugs)
        self.session_start: Optional[datetime] = None
        self.last_end: Optional[datetime] = None
        self.shown: set = set()  # step kinds ("procedure:kind") where the student has made a skill error

    def _new_session(self, at: datetime, rng: random.Random) -> None:
        if self.last_end is not None:  # a bug the student has shown may change between sessions, never within one
            for key in sorted(self.shown & set(self.own)):
                if rng.random() >= MIGRATION:
                    continue
                pid, kind = key.split(":", 1)
                proc = self.registry.get(pid)
                options = [b for b in systematic_bugs(proc, kind) if b.name != self.own[key]] if proc else []
                if options:
                    new = _weighted(rng, [(b.weight, b.name) for b in options])
                    self.truth.bug_switches.append({"at": g.iso(at), "key": key, "from": self.own[key], "to": new})
                    self.own[key] = new
        self.session_start = at

    def _skill_error_value(self, proc: Procedure, problem: Problem, step: Step, gp: str,
                           prior: Dict[int, str], rng: random.Random) -> Tuple[str, str]:
        if rng.random() >= g.RANDOM_BUG_SHARE:
            own = self.own.get(f"{proc.id}:{step.kind}")
            options = []
            for b in proc.bug_models_for(step.kind):
                if b.weight <= 0:
                    continue
                v = b.fn(problem, step, gp, prior, rng)
                if v is not None and not proc.accepts(step, v, gp):
                    options.append((b.weight * (OWN_WEIGHT if b.name == own else 1.0), (v, b.name)))
            if options:
                return _weighted(rng, options)
        for b in proc.bug_models_for(step.kind):
            if b.name == "random":
                v = b.fn(problem, step, gp, prior, rng)
                if v is not None and not proc.accepts(step, v, gp):
                    return v, "random"
        return str(int(gp) + 11) if gp and gp.isdigit() else "99", "random"

    def attempt(self, problem: Problem, attempt_id: str, start: datetime, rng: random.Random,
                mode: str = "synthetic") -> Tuple[List[dict], datetime, List[Dict[str, Any]]]:
        if self.last_end is None or start - self.last_end > SESSION_BREAK:
            self._new_session(start, rng)
        proc = self.registry[problem.procedure]
        steps = proc.expected_steps(problem)
        t = start
        events = [{
            "type": "attempt_start", "attempt_id": attempt_id, "student": self.truth.alias,
            "problem": {"procedure": problem.procedure, "operands": list(problem.operands)},
            "at": g.iso(t), "mode": mode, "feedback": "end",
        }]
        prior: Dict[int, str] = {}
        bugs: List[Dict[str, Any]] = []
        n = 0
        for step in steps:
            gstep = proc.expected_steps(problem, prior)[step.index]
            gp = gstep.expected
            level = self.truth.levels.get(step.skill, "strong")
            if gp is None:
                outcome = "none"  # no sensible value given the student's own work: they write the correct one
            else:
                minutes = (t - self.session_start).total_seconds() / 60
                slip = self.truth.slip * (1 + FATIGUE_PER_MIN * min(minutes, FATIGUE_CAP_MIN))
                if rng.random() < slip:
                    outcome = "slip"
                else:
                    q = (1 - self.p.get(step.skill, g.LEVELS["strong"])) * difficulty(problem, gstep)
                    outcome = "skill" if rng.random() < min(MAX_SKILL_ERROR, q) else "right"
            secs = g.STEP_SECONDS.get(step.kind, 3.0) * self.truth.speed
            if level == "gap":
                secs *= 1.6
            secs *= {"slip": SLIP_SECONDS, "skill": SKILL_ERROR_SECONDS}.get(outcome, 1.0)
            secs *= math.exp(rng.gauss(0, 0.35))
            if rng.random() < 0.012:
                secs += rng.uniform(30, 120)  # interrupted in class
            ms = int(secs * 1000)
            t = t + timedelta(milliseconds=ms)
            bug = None
            if outcome == "none":
                value = step.expected or "0"
            elif outcome == "right":
                value = gp
            elif outcome == "slip":
                value, bug = self._wrong_value(proc, problem, gstep, gp, prior, rng)
            else:
                value, bug = self._skill_error_value(proc, problem, gstep, gp, prior, rng)
                self.shown.add(f"{proc.id}:{step.kind}")
            eid = f"{attempt_id}:e{n}"
            n += 1
            events.append({
                "type": "entry", "attempt_id": attempt_id, "entry_id": eid, "step_index": step.index,
                "step_kind": step.kind, "value": value, "at": g.iso(t), "ms_since_prev": ms, "replaces": None,
            })
            if bug:
                bugs.append({"entry_id": eid, "bug": bug, "skill": step.skill, "step_kind": step.kind,
                             "cause": outcome})
            prior[step.index] = value
            if gp is not None:
                self._practised(step.skill, t)
            fix = SLIP_SELF_CORRECT if outcome == "slip" else g.SELF_CORRECT[level]
            if bug and rng.random() < fix:
                ms2 = int(rng.uniform(1500, 6000) * self.truth.speed)
                t = t + timedelta(milliseconds=ms2)
                eid2 = f"{attempt_id}:e{n}"
                n += 1
                events.append({
                    "type": "entry", "attempt_id": attempt_id, "entry_id": eid2, "step_index": step.index,
                    "step_kind": step.kind, "value": gp, "at": g.iso(t), "ms_since_prev": ms2, "replaces": eid,
                })
                prior[step.index] = gp
        t = t + timedelta(milliseconds=int(rng.uniform(1000, 3000)))
        events.append({"type": "attempt_end", "attempt_id": attempt_id, "at": g.iso(t)})
        self.last_end = t
        return events, t, bugs


def own_bugs_for(rng: random.Random, registry) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for pid in sorted(registry):
        proc = registry[pid]
        for kind in proc.step_kinds:
            options = systematic_bugs(proc, kind)
            if options:
                out[f"{pid}:{kind}"] = _weighted(rng, [(b.weight, b.name) for b in options])
    return out


def make_truth(alias: str, split: str, seed: int, archetype: str, variant, registry, index: int) -> g.Truth:
    from .variants import make_truth as variant_truth
    truth = variant_truth(alias, split, seed, archetype, variant, registry)
    truth.school_class = (index - 1) // CLASS_SIZE
    truth.own_bugs = own_bugs_for(random.Random(f"own-bugs|{split}|{seed}|{alias}"), registry)
    return truth


def practice_days(split: str, seed: int, school_class: int) -> List[datetime]:
    """The lessons in which a class practises: school days only, about PRACTICE_DAY of them, in a lesson slot."""
    rng = random.Random(f"class|{split}|{seed}|{school_class}")
    out = []
    for d in range(SCHOOL_WEEKS * 7):
        day = g.START + timedelta(days=d)
        if day.weekday() >= 5 or HOLIDAYS[0] <= day.date() <= HOLIDAYS[1]:
            continue
        if rng.random() < PRACTICE_DAY:
            h, m = rng.choice(LESSON_SLOTS)
            out.append(day.replace(hour=h, minute=m))
    return out


def generate_student(truth: g.Truth, variant, registry) -> Tuple[List[dict], g.Truth]:
    rng = random.Random(f"session|{truth.split}|{truth.seed}|{truth.alias}|{variant.name}")
    sim = ClassroomStudent(truth, registry)
    topics = [p for p in TOPIC_ORDER if p in registry]
    events: List[dict] = []
    seen: set = set()
    i = 0
    for lesson in practice_days(truth.split, truth.seed, truth.school_class):
        if i >= truth.n_problems:
            break
        if rng.random() < ABSENT:
            continue
        week = (lesson.date() - g.START.date()).days // 7
        topic = topics[(week + truth.school_class) % len(topics)]
        t = lesson + timedelta(minutes=rng.uniform(2, 6))
        end_by = t + timedelta(minutes=rng.uniform(*SESSION_MINUTES))
        while i < truth.n_problems and t < end_by:
            pid = topic if rng.random() < TOPIC_SHARE else rng.choice([p for p in topics if p != topic])
            for _ in range(20):
                problem = registry[pid].generate_problem({}, seed=rng.randint(0, 10 ** 9))
                if problem.id not in seen:
                    break
            seen.add(problem.id)
            i += 1
            evs, t, bugs = sim.attempt(problem, f"{truth.alias}-a{i:03d}", t, rng)
            events.extend(evs)
            truth.bug_log.extend(bugs)
            t = t + timedelta(seconds=rng.uniform(5, 40))
    if i < truth.n_problems:
        raise RuntimeError(f"{truth.alias}: the school calendar ran out after {i} of {truth.n_problems} problems")
    return events, truth
