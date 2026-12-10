"""The practice loop (BUILD_BRIEF section 13).

1. the agent reads the student's graph through read-only tools
2. it proposes a problem; the validator checks it
3. deterministic code writes the Proposal node (accepted or rejected)
4. the generator builds the problem; the student (simulated here) attempts it
5. importer, classifier and mastery rules update the graph
6. repeat until the budget is spent

Only steps 3 and 5 write, and both are deterministic code.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, Dict, List, Optional

from ..diagnosis import diagnose
from ..graph.importer import import_events
from ..graph.schema import load_vocabulary
from ..procedures import default_registry
from ..synth.generator import START, SimStudent, Truth, iso
from ..synth.variants import student_for
from .llm import Recorder, digest
from .hypotheses import resolve_hypothesis, write_hypothesis
from .tools import BaselineView, GraphView, HypothesisView
from .validator import Decision, validate, validate_probe

FIRST_PROBLEM = ("long_division", (756, 4))  # every run starts from the same problem


@dataclass
class StepLog:
    step: int
    problem: str
    target_skill: Optional[str]
    rationale: str
    rejected: List[str]
    top: List[str]
    correct: Optional[bool]


@dataclass
class RunResult:
    alias: str
    policy: str
    label: str
    steps: List[StepLog] = field(default_factory=list)
    rejections: int = 0
    fallbacks: int = 0
    hypotheses: List[Dict[str, Any]] = field(default_factory=list)  # outcomes of the probes (Experiment 5a)


def write_proposal(conn, alias: str, n: int, at: str, d: Decision, accepted: bool,
                   reason: Optional[str], attempt_id: Optional[str]) -> None:
    pid = f"p:{alias}:{n}"
    conn.execute(
        "MERGE (p:Proposal {id: $id}) SET p.student = $alias, p.at = $at, p.agent = $agent, "
        "p.procedure = $proc, p.constraints = $cons, p.rationale = $why, p.accepted = $ok, p.reject_reason = $reason",
        {"id": pid, "alias": alias, "at": at, "agent": d.agent, "proc": d.procedure,
         "cons": json.dumps(d.constraints, sort_keys=True), "why": d.rationale, "ok": accepted, "reason": reason},
    )
    if d.target_skill:
        conn.execute("MATCH (p:Proposal {id: $id}), (k:Skill {id: $k}) MERGE (p)-[:FOR]->(k)",
                     {"id": pid, "k": d.target_skill})
    if attempt_id:
        conn.execute("MATCH (p:Proposal {id: $id}), (a:Attempt {id: $a}) MERGE (p)-[:LED_TO]->(a)",
                     {"id": pid, "a": attempt_id})


def run_session(conn, truth: Truth, policy, budget: int = 24, recorder: Optional[Recorder] = None,
                max_tries: int = 3, sim: Optional[SimStudent] = None) -> RunResult:
    """Run one policy on one simulated student in an (empty) store ``conn``.
    ``sim``: the simulated student to use (default: a new one from ``truth``); passing one lets the
    evaluation read its hidden proficiency afterwards. It never reaches the store."""
    reg = default_registry()
    load_vocabulary(conn)
    sim = sim if sim is not None else student_for(truth, reg)
    alias = truth.alias
    view = {"graph": GraphView, "hypothesis": HypothesisView}.get(policy.view_kind, BaselineView)(conn, alias)
    result = RunResult(alias, policy.name, getattr(policy, "label", policy.name))
    t = START
    proposals = 0
    gaps = set(truth.gaps)
    for step in range(1, budget + 1):
        rejected: List[str] = []
        problem = None
        d: Optional[Decision] = None
        if step == 1:
            problem = reg[FIRST_PROBLEM[0]].problem(FIRST_PROBLEM[1])
            d = Decision(FIRST_PROBLEM[0], {}, None, "fixed first problem for every run", "session")
        else:
            feedback = None
            for k in range(max_tries):
                obs = digest(view.observation())
                d = policy.decide(view, feedback, attempt=k)
                if recorder:
                    recorder.write(step, k, obs, d, feedback)
                check = validate_probe if d.basis is not None else validate
                v = check(conn, alias, d, seed=f"{alias}:{step}:{k}", registry=reg)
                proposals += 1
                if v.accepted:
                    problem = v.problem
                    break
                rejected.append(v.reason)
                result.rejections += 1
                write_proposal(conn, alias, proposals, iso(t), d, False, v.reason, None)
                feedback = v.reason
            if problem is None:  # deterministic fallback after repeated rejection
                result.fallbacks += 1
                d = Decision("long_division", {}, None, "fallback after rejected proposals", "session")
                fb = validate(conn, alias, d, seed=f"{alias}:{step}:fb", registry=reg)
                if not fb.accepted:
                    raise RuntimeError(f"{alias}, problem {step}: no fallback problem either ({fb.reason})")
                problem = fb.problem
        aid = f"{alias}-{policy.name}-a{step:03d}"
        rng = random.Random(f"agent-eval|{alias}|{problem.id}")
        events, t_end, _ = sim.attempt(problem, aid, t, rng)
        import_events(conn, events, reg, vocabulary=False)
        if d.agent != "session":
            write_proposal(conn, alias, proposals, iso(t), d, True, None, aid)
        if d.basis is not None:  # deterministic code writes the hypothesis and sets its outcome by the fixed rule
            hid = f"h:{alias}:{proposals}"
            write_hypothesis(conn, alias, hid, d.target_skill, d.basis, aid, iso(t), d.agent, d.rationale)
            result.hypotheses.append({"hypothesis": hid, "skill": d.target_skill, **resolve_hypothesis(conn, hid)})
        t = t_end + timedelta(seconds=30)
        top = diagnose(conn, alias).top
        correct = (bool(top) and top[0] in gaps) if gaps else None
        result.steps.append(StepLog(step, problem.id, d.target_skill, d.rationale, rejected, top[:3], correct))
    return result


def first_stable(flags: List[Optional[bool]], n_stable: int = 3) -> Optional[int]:
    """First problem count from which ``flags`` is true for n_stable consecutive problems."""
    for i in range(len(flags) - n_stable + 1):
        if all(flags[i:i + n_stable]):
            return i + 1
    return None


def problems_to_stable(result: RunResult, n_stable: int = 3) -> Optional[int]:
    """First problem count after which top-1 is correct for n_stable consecutive problems."""
    return first_stable([s.correct for s in result.steps], n_stable)
