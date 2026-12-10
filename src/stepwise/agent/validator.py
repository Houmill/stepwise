"""Validator for agent proposals. Deterministic; the agent only proposes.

Checks, in order:
  1. the procedure exists
  2. every constraint is in that procedure's closed list, with an allowed value
  3. the target skill exists in the graph and is one the procedure exercises
     (or its whole-procedure skill)
  4. the generator can produce a problem the student has not attempted
  5. the difficulty step is allowed: at most one level above the hardest problem
     already attempted in that procedure, or above its entry level, whichever is higher
     (so with nothing attempted yet, entry level + 1)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..graph.store import rows
from .hypotheses import TRAIT_WORDS, _words
from ..procedures import Problem, Procedure, default_registry
from ..procedures.base import ConstraintError


@dataclass
class Decision:
    procedure: str
    constraints: Dict[str, Any]
    target_skill: Optional[str]
    rationale: str
    agent: str = ""
    meta: Dict[str, Any] = field(default_factory=dict)
    basis: Optional[List[str]] = None  # a probe (Experiment 5a): the entry ids the suspicion rests on


@dataclass
class Verdict:
    accepted: bool
    reason: Optional[str]
    problem: Optional[Problem] = None


def attempted(conn, alias: str) -> List[Dict[str, Any]]:
    return rows(conn, "MATCH (:Student {alias: $alias})-[:MADE]->(:Attempt)-[:ON]->(p:Problem) "
                      "RETURN p.id AS id, p.procedure AS procedure, p.operands AS operands", {"alias": alias})


def validate(conn, alias: str, d: Decision, seed: Any = 0,
             registry: Optional[Dict[str, Procedure]] = None, tries: int = 40) -> Verdict:
    reg = registry if registry is not None else default_registry()
    if d.procedure not in reg:
        return Verdict(False, f"unknown procedure '{d.procedure}'")
    proc = reg[d.procedure]
    if not isinstance(d.constraints, dict):
        return Verdict(False, "constraints must be an object")
    try:
        proc.check_constraints(d.constraints)
    except ConstraintError as e:
        return Verdict(False, str(e))
    if d.target_skill is not None and not isinstance(d.target_skill, str):
        return Verdict(False, "target_skill must be a skill id (a string)")
    if d.target_skill is not None:
        found = rows(conn, "MATCH (k:Skill {id: $id}) RETURN k.id AS id", {"id": d.target_skill})
        if not found:
            return Verdict(False, f"unknown skill '{d.target_skill}'")
        if d.target_skill not in proc.skills_used and d.target_skill != proc.whole_skill:
            return Verdict(False, f"{proc.id} does not exercise '{d.target_skill}'")
    done = attempted(conn, alias)
    seen = [r["id"] for r in done]
    levels = [proc.difficulty(proc.problem(r["operands"])) for r in done if r["procedure"] == proc.id]
    cap = max(levels + [proc.entry_difficulty]) + 1
    too_hard = 0
    for k in range(tries):
        try:
            p = proc.generate_problem(d.constraints, seed=f"{seed}:{k}", exclude=seen)
        except (ConstraintError, TypeError, ValueError) as e:
            return Verdict(False, f"no new problem satisfies the constraints ({e})")
        if proc.difficulty(p) <= cap:
            return Verdict(True, None, p)
        too_hard += 1
        seen = seen + [p.id]
    return Verdict(False, f"difficulty jump: every candidate is above level {cap}")


def validate_probe(conn, alias: str, d: Decision, seed: Any = 0,
                   registry: Optional[Dict[str, Procedure]] = None, tries: int = 40) -> Verdict:
    """A probe (propose_probe): the suspected skill exists, every cited entry exists and is this student's, then
    every check of an ordinary proposal (closed constraint list, a skill the procedure exercises, a new problem,
    the difficulty step)."""
    if not d.target_skill or not isinstance(d.target_skill, str):
        return Verdict(False, "a probe names the skill it suspects")
    if not rows(conn, "MATCH (k:Skill {id: $id}) RETURN k.id AS id", {"id": d.target_skill}):
        return Verdict(False, f"unknown skill '{d.target_skill}'")
    basis = d.basis or []
    if not basis or not all(isinstance(x, str) for x in basis):
        return Verdict(False, "a probe cites at least one entry id it rests on")
    found = {r["id"]: set(r["steps"]) | set(r["errors"]) for r in rows(
        conn, "MATCH (:Student {alias: $alias})-[:MADE]->(:Attempt)-[:HAS_STEP]->(s:Step)-[:HAS_ENTRY]->(e:Entry) "
              "WHERE e.id IN $ids "
              "OPTIONAL MATCH (s)-[:EXERCISES]->(k:Skill) "
              "OPTIONAL MATCH (e)-[:SHOWS]->(:ErrorType)-[:POINTS_TO]->(k2:Skill) "
              "RETURN e.id AS id, collect(DISTINCT k.id) AS steps, collect(DISTINCT k2.id) AS errors",
        {"alias": alias, "ids": list(basis)})}
    missing = [x for x in basis if x not in found]
    if missing:
        return Verdict(False, f"cited entries not found for this student: {', '.join(missing[:5])}")
    off = [x for x in basis if d.target_skill not in found[x]]
    if off:
        return Verdict(False, f"cited entries are not evidence on {d.target_skill} (their step exercises another "
                              f"skill and no error on them points to it): {', '.join(off[:5])}")
    traits = sorted(set(_words(d.rationale or "")) & TRAIT_WORDS)
    if traits:  # the rationale is stored on the Hypothesis: describe what was done, not the child
        return Verdict(False, f"describe behaviour, not the child: remove {', '.join(traits)}")
    return validate(conn, alias, d, seed=seed, registry=registry, tries=tries)
