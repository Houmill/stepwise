"""Diagnosis: aggregate and rank what the `root_cause` query returns.

Each `root_cause` row is one REQUIRES path from a struggling skill down to a
deepest non-mastered prerequisite. The path's *cause* is its deepest sub-skill
that is itself struggling. Causes are ranked, most likely first, by:
  1. lower first-entry accuracy (the strongest evidence of failure)
  2. how many struggling skills it explains (a real gap breaks many things)
  3. depth below the struggling skill (deeper is more fundamental)
  4. skill id (deterministic)
Deepest prerequisites that are `unknown` are reported as "not enough evidence";
ones that are `developing` as possible contributors. Neither is named as a cause.

Gate (rules r6, ``cause_max_alltime_accuracy``): a struggling cause is named only when its all-time
first-entry accuracy agrees (at least ``min_opportunities`` and at most that value). Otherwise it is
listed as struggling recently, not overall: a short cluster of slips, not yet a gap.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from .graph.store import rows, run_query
from .rules.mastery import load_config


@dataclass
class Candidate:
    skill: str
    name: str
    status: str
    explains: List[str]
    path: List[str]
    depth: int
    accuracy: Optional[float]
    opportunities: Optional[int]
    mastery: Optional[str]
    evidence: List[Dict[str, Any]]
    as_of: Optional[str] = None
    unresolved_below: List[str] = field(default_factory=list)

    @property
    def kind(self) -> str:
        return {"struggling": "cause", "developing": "possible contributor"}.get(self.status, "not enough evidence")


@dataclass
class Diagnosis:
    alias: str
    struggling: List[str]
    causes: List[Candidate] = field(default_factory=list)
    not_enough_evidence: List[Candidate] = field(default_factory=list)
    possible: List[Candidate] = field(default_factory=list)
    unexplained: List[str] = field(default_factory=list)  # struggling, nothing non-mastered beneath
    recent_only: List[Candidate] = field(default_factory=list)  # struggling in the window, not all-time (gate)
    unknown: List[str] = field(default_factory=list)  # sub-skills of practised procedures without enough evidence
    practised: List[str] = field(default_factory=list)  # procedures the student has attempted
    as_of: Optional[str] = None  # newest judgement time: the newest practice in the store, never the wall clock

    @property
    def top(self) -> List[str]:
        return [c.skill for c in self.causes]

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["top"] = self.top
        return d


def diagnose(conn, alias: str) -> Diagnosis:
    struggling = [r["skill"] for r in rows(conn,
        "MATCH (:Student {alias: $alias})-[:HAS]->(:Mastery {current: true, status: 'struggling'})-[:OF]->(k:Skill) "
        "RETURN k.id AS skill ORDER BY skill", {"alias": alias})]
    causes: Dict[str, Candidate] = {}
    deep: Dict[str, Candidate] = {}
    with_path = set()
    for r in run_query(conn, "root_cause", {"alias": alias}):
        with_path.add(r["struggling"])
        if r["cause"]:
            k = r["cause_depth"]
            c = causes.get(r["cause"])
            if c is None:
                c = Candidate(r["cause"], r["cause_name"], "struggling", [], r["path"][: k + 1], k,
                              r["accuracy"], r["opportunities"], r["mastery"], [e for e in r["evidence"] if e],
                              r.get("as_of"))
                causes[r["cause"]] = c
            if r["struggling"] not in c.explains:
                c.explains.append(r["struggling"])
            if k > c.depth:
                c.depth, c.path = k, r["path"][: k + 1]
            if r["deepest"] != r["cause"] and r["deepest"] not in c.unresolved_below:
                c.unresolved_below.append(r["deepest"])
        if r["deep_status"] in ("unknown", "developing") and r["deepest"] != r["cause"]:
            d = deep.get(r["deepest"])
            if d is None:
                d = Candidate(r["deepest"], r["deepest_name"], r["deep_status"], [], r["path"],
                              len(r["path"]) - 1, None, None, None, [])
                deep[r["deepest"]] = d
            if r["struggling"] not in d.explains:
                d.explains.append(r["struggling"])
    ranked = sorted(causes.values(), key=lambda c: (
        c.accuracy if c.accuracy is not None else 1.0, -len(c.explains), -c.depth, c.skill))
    d = Diagnosis(alias, struggling)
    d.causes, d.recent_only = gate(conn, alias, ranked)
    d.not_enough_evidence = sorted((c for c in deep.values() if c.status == "unknown"), key=lambda c: c.skill)
    d.possible = sorted((c for c in deep.values() if c.status == "developing"), key=lambda c: c.skill)
    d.unexplained = [s for s in struggling if s not in with_path]
    d.practised = practised_procedures(conn, alias)
    d.as_of = rows(conn, "MATCH (:Student {alias: $alias})-[:HAS]->(m:Mastery {current: true}) "
                         "RETURN max(m.as_of) AS t", {"alias": alias})[0]["t"]
    # Sub-skills of the procedures the student worked; a procedure never practised says nothing about them.
    # (With nothing practised at all, every sub-skill is unknown.)
    d.unknown = [r["skill"] for r in rows(conn,
        "MATCH (k:Skill {kind: 'subskill'}) WHERE coalesce(k.whole_procedure, false) = false "
        "AND (size($procs) = 0 OR EXISTS { MATCH (p:Procedure)-[:USES]->(k) WHERE p.id IN $procs }) "
        "OPTIONAL MATCH (:Student {alias: $alias})-[:HAS]->(m:Mastery {current: true})-[:OF]->(k) "
        "WITH k, m WHERE m IS NULL OR m.status = 'unknown' RETURN k.id AS skill ORDER BY skill",
        {"alias": alias, "procs": d.practised})]
    return d


def gate(conn, alias: str, ranked: List[Candidate], cfg: Optional[Dict[str, Any]] = None):
    """(named, recent_only): split causes by whether all-time accuracy agrees (see module docstring).
    A judgement written before r6 carries no all-time numbers and passes, as it did then."""
    cfg = cfg or load_config()
    limit = cfg.get("cause_max_alltime_accuracy")
    if limit is None or not ranked:
        return ranked, []
    at = {r["skill"]: r for r in rows(conn,
        "MATCH (:Student {alias: $alias})-[:HAS]->(m:Mastery {current: true})-[:OF]->(k:Skill) WHERE k.id IN $ids "
        "RETURN k.id AS skill, m.alltime_opportunities AS n, m.alltime_accuracy AS acc",
        {"alias": alias, "ids": [c.skill for c in ranked]})}

    def agrees(c: Candidate) -> bool:
        r = at.get(c.skill) or {}
        if r.get("acc") is None:
            return True
        return (r.get("n") or 0) >= cfg["min_opportunities"] and r["acc"] <= limit

    return [c for c in ranked if agrees(c)], [c for c in ranked if not agrees(c)]


def practised_procedures(conn, alias: str) -> List[str]:
    """Procedures the student has attempted: from Attempt nodes in a student store, from the
    evidence entries' procedure in a teacher store (which holds no attempts)."""
    found = {r["p"] for r in rows(conn,
        "MATCH (:Student {alias: $alias})-[:MADE]->(:Attempt)-[:ON]->(pr:Problem) RETURN DISTINCT pr.procedure AS p",
        {"alias": alias})}
    found |= {r["p"] for r in rows(conn,
        "MATCH (:Student {alias: $alias})-[:HAS]->(:Mastery)-[:BASED_ON]->(e:Entry) WHERE e.procedure IS NOT NULL "
        "RETURN DISTINCT e.procedure AS p", {"alias": alias})}
    return sorted(found)


def data_modes(conn, alias: Optional[str] = None) -> List[str]:
    """How the practice data behind a student (or every student) was produced: ``synthetic`` and/or
    ``captured``, from Attempt.mode in a student store and from the evidence entries' mode in a teacher
    store. ``unknown`` stands for data that does not say (a class store built before entries carried it)."""
    who = "{alias: $alias}" if alias else ""
    found = {r["mode"] for r in rows(conn,
        f"MATCH (:Student {who})-[:MADE]->(a:Attempt) RETURN DISTINCT coalesce(a.mode, 'unknown') AS mode",
        {"alias": alias})}
    found |= {r["mode"] for r in rows(conn,
        f"MATCH (:Student {who})-[:HAS]->(:Mastery)-[:BASED_ON]->(e:Entry) WHERE e.procedure IS NOT NULL "
        "RETURN DISTINCT coalesce(e.mode, 'unknown') AS mode", {"alias": alias})}
    return sorted(found)


def source_sentence(modes: List[str], who: str = "Student data") -> str:
    """One honest sentence about where the data came from."""
    if modes == ["synthetic"]:
        return f"{who} is synthetic."
    if modes == ["captured"]:
        return f"{who} was captured in the practice tool."
    if "captured" in modes:
        return f"{who} is partly captured in the practice tool and partly synthetic or of unrecorded origin."
    if not modes:
        return f"{who}: none in this store."
    return f"{who}: this store does not record whether it is synthetic or captured."


def student_aliases(conn) -> List[str]:
    return [r["alias"] for r in rows(conn, "MATCH (s:Student) RETURN s.alias AS alias ORDER BY alias")]


def judged_at(as_of: str) -> str:
    """'2026-11-24T12:27:20.433Z' -> '2026-11-24 12:27' (date alone when there is no time)."""
    date, _, time = as_of.partition("T")
    return f"{date} {time[:5]}" if len(time) >= 5 else date


def format_diagnosis(d: Diagnosis, max_evidence: int = 4) -> str:
    out: List[str] = [f"Student {d.alias}"]
    if d.as_of:
        # Judgements are dated by the practice they rest on, so the output is the same on any day it is read.
        out.append(f"  As of {judged_at(d.as_of)} UTC, the time of the newest practice in this store (not of this run)")
    out.append(f"  Struggling skills: {', '.join(d.struggling) if d.struggling else 'none'}")
    if not d.causes:
        if d.not_enough_evidence:
            out.append("  Root cause: not enough evidence yet (unresolved: "
                       f"{', '.join(c.skill for c in d.not_enough_evidence)})")
        elif d.recent_only:
            out.append("  Root cause: none named yet. Recent errors cluster on "
                       f"{', '.join(c.skill for c in d.recent_only)}, but not across all practice so far.")
        elif d.struggling:
            out.append("  Root cause: none named. No struggling sub-skill: errors are spread across steps.")
        elif d.unknown:
            worked = f" of the procedures practised ({', '.join(d.practised)})" if d.practised else ""
            out.append(f"  Root cause: not enough evidence. {len(d.unknown)} sub-skills{worked} have too few "
                       f"recent opportunities to judge: {', '.join(d.unknown)}")
        else:
            out.append("  Root cause: none. No skill is struggling.")
    for i, c in enumerate(d.causes[:3], 1):
        label = "Root cause" if i == 1 else f"Also ({i})"
        acc = "n/a" if c.accuracy is None else f"{c.accuracy:.0%}"
        out.append(f"  {label}: {c.skill} ({c.name})")
        out.append(f"    path: {' -> '.join(c.path)}   (REQUIRES, depth {c.depth})")
        # The judgement is renewed whenever newer practice reaches its window, so "last N" holds up to as_of.
        when = f" (up to {judged_at(c.as_of)})" if c.as_of else ""
        out.append(f"    first-entry accuracy {acc} on its last {c.opportunities} opportunities{when}")
        out.append(f"    explains struggling {', '.join(c.explains)}")
        if c.unresolved_below:
            out.append(f"    beneath it, not yet resolved: {', '.join(c.unresolved_below)}")
        for e in c.evidence[:max_evidence]:
            out.append(f"    evidence {e['entry']}: {e['step_kind']} step, wrote {e['value']!r}, "
                       f"expected {e['expected']!r} -> {e['error']}")
    if d.causes and d.not_enough_evidence:
        out.append(f"  Not enough evidence yet: {', '.join(c.skill for c in d.not_enough_evidence)}")
    if d.recent_only:
        out.append("  Struggling recently, not overall (watch): " + ", ".join(c.skill for c in d.recent_only))
    if d.possible:
        out.append(f"  Developing (watch): {', '.join(c.skill for c in d.possible)}")
    return "\n".join(out)


def curriculum_notes(conn, alias: str, skill: str, limit: int = 3) -> Dict[str, List[Dict[str, Any]]]:
    """Published misconceptions matching the errors behind the student's judgement of ``skill``, and the
    on-topic lessons that teach its standard (named queries known_misconceptions and lessons_for)."""
    from .graph.store import run_query
    mis = run_query(conn, "known_misconceptions", {"alias": alias, "skill": skill})
    lessons = [r for r in run_query(conn, "lessons_for", {"skill": skill, "limit": limit}) if r["on_topic"]]
    return {"misconceptions": mis, "lessons": lessons}


def lesson_label(r: Dict[str, Any]) -> str:
    grade = (r.get("course") or "").split(":")[-1]
    where = ", ".join(x for x in (f"Grade {grade}" if grade.isdigit() else grade, r.get("unit_number"),
                                  r.get("section_letter"), r.get("lesson")) if x)
    return f"{where}: {r['name']}"


def format_notes(notes: Dict[str, List[Dict[str, Any]]], skill: str, max_items: int = 3, width: int = 112) -> str:
    import textwrap
    out: List[str] = []
    for m in notes["misconceptions"][:max_items]:
        how = (f"reproduces {m['fitting_entries']} of {m['wrong_entries']} wrong entries exactly"
               if m["fitting_entries"] else
               f"possible: matches the error type of {m['matched_entries']} of {m['wrong_entries']} wrong entries")
        out += textwrap.wrap(f"misconception (Eedi), {how}: \"{m['misconception']}\"", width,
                             initial_indent="    ", subsequent_indent="      ")
    for r in notes["lessons"][:max_items]:
        out += textwrap.wrap(f"taught in Illustrative Mathematics 360, {lesson_label(r)} ({r['standard']})", width,
                             initial_indent="    ", subsequent_indent="      ")
    if not out:
        return ""
    return f"  From the curriculum, for {skill}:\n" + "\n".join(out)
