"""The hypothesis loop (docs/briefs/STEPWISE_EXPERIMENTS_PROMPT.md, Experiment 5a): suspect, test, remember.

An agent proposes a *probe*: the sub-skill it suspects, the entries its suspicion rests on, and a problem that
would test it. The validator checks the probe (validator.py). After the student has worked the probe problem,
deterministic code here writes

    (Hypothesis)-[:ABOUT]->(Skill), (Hypothesis)-[:RESTS_ON]->(Entry), (Hypothesis)-[:TESTED_BY]->(Attempt)

and sets the outcome by a fixed rule, never by a model:
- confirmed: first-entry accuracy on the target skill in the probe at or below the struggling threshold, or an
  entry of the probe shows an error type that points to the target skill;
- refuted: every first entry on the target skill in the probe right (and no such error);
- inconclusive: otherwise, including a probe with no first entry on the target skill.

Nothing here reads or writes a Mastery node: writing or resolving a hypothesis changes no status (tested).
The behaviour summary uses behavioural words only, never words about character, motivation or emotion.
"""

from __future__ import annotations

import re
import statistics
from typing import Any, Dict, List, Optional

from ..graph.store import rows, run_query
from ..rules.mastery import load_config


def write_hypothesis(conn, alias: str, hid: str, skill: str, basis: List[str], attempt_id: str, at: str,
                     agent: str, rationale: str) -> None:
    conn.execute("MERGE (h:Hypothesis {id: $id}) SET h.student = $alias, h.at = $at, h.agent = $agent, "
                 "h.rationale = $why, h.outcome = 'open'",
                 {"id": hid, "alias": alias, "at": at, "agent": agent, "why": rationale})
    conn.execute("MATCH (h:Hypothesis {id: $id}), (k:Skill {id: $k}) MERGE (h)-[:ABOUT]->(k)", {"id": hid, "k": skill})
    conn.execute("MATCH (h:Hypothesis {id: $id}) UNWIND $ids AS eid MATCH (e:Entry {id: eid}) MERGE (h)-[:RESTS_ON]->(e)",
                 {"id": hid, "ids": list(basis)})
    conn.execute("MATCH (h:Hypothesis {id: $id}), (a:Attempt {id: $a}) MERGE (h)-[:TESTED_BY]->(a)",
                 {"id": hid, "a": attempt_id})


def outcome_rule(opportunities: int, right: int, matching_error: bool, struggling_max: float) -> str:
    """The fixed rule; see the module docstring."""
    if matching_error or (opportunities and right / opportunities <= struggling_max):
        return "confirmed"
    if opportunities and right == opportunities:
        return "refuted"
    return "inconclusive"


def resolve_hypothesis(conn, hid: str) -> Dict[str, Any]:
    """Set the outcome of one hypothesis from its probe attempt. Returns what was set."""
    (r,) = rows(conn, """
        MATCH (h:Hypothesis {id: $id})-[:ABOUT]->(k:Skill), (h)-[:TESTED_BY]->(a:Attempt)
        OPTIONAL MATCH (a)-[:HAS_STEP]->(s:Step)-[:EXERCISES]->(k)
        OPTIONAL MATCH (s)-[:HAS_ENTRY]->(e:Entry {is_first: true}) WHERE e.correct_given_prior IS NOT NULL
        WITH h, k, a, count(e) AS n, sum(CASE WHEN e.correct_given_prior THEN 1 ELSE 0 END) AS right
        OPTIONAL MATCH (a)-[:HAS_STEP]->(:Step)-[:HAS_ENTRY]->(x:Entry)-[:SHOWS]->(:ErrorType)-[:POINTS_TO]->(k)
        RETURN n, right, count(x) AS errors
    """, {"id": hid})
    cfg = load_config()
    out = {"opportunities": r["n"], "right": r["right"] or 0, "matching_errors": r["errors"],
           "outcome": outcome_rule(r["n"], r["right"] or 0, r["errors"] > 0, cfg["struggling_max_accuracy"])}
    conn.execute("MATCH (h:Hypothesis {id: $id}) SET h.outcome = $outcome, h.probe_opportunities = $opportunities, "
                 "h.probe_right = $right, h.probe_matching_errors = $matching_errors", {"id": hid, **out})
    return out


# ---- behaviour summary (read-only tool) ------------------------------------------------------------------------

ALLOWED_WORDS = set("""
first entries entry on steps step with timing no behaviour recorded for median pause before the key s seconds
against this person's own typical same kind edited committing committed value differed from one typed of right
after wrong feedback rapid runs or more each within a z than shorter longer three ms
""".split())
TRAIT_WORDS = {"careless", "lazy", "anxious", "nervous", "confident", "confused", "frustrated", "bored", "smart",
               "bright", "clever", "stupid", "slow-witted", "motivated", "unmotivated", "attentive", "inattentive",
               "sloppy", "impulsive", "rushed", "rushing", "hesitant", "unsure", "insecure", "panicked", "guessing",
               "guess", "guessed", "struggles", "weak", "strong", "gifted", "distracted", "focused", "tired",
               "effort", "trying", "gave", "upset", "happy", "stressed"}


def _words(text: str) -> List[str]:
    return [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z'-]*", text)]


def behaviour_summary(conn, alias: str, skill: str) -> Dict[str, Any]:
    """Derived measures on the first entries of steps that exercise ``skill``, in behavioural wording. Entries with
    hidden-tab time or the idle flag are left out."""
    es = [e for e in run_query(conn, "behaviour_summary", {"alias": alias, "skill": skill})
          if not (e["away"] or 0) > 0 and not e["idle"]]
    timed = [e for e in es if e["latency"] is not None]
    if not timed:
        return {"skill": skill, "entries": 0, "summary": f"No behaviour recorded for {skill}."}
    n = len(timed)
    lat = statistics.median(e["latency"] for e in timed)
    zs = [e["z"] for e in timed if e["z"] is not None]
    z = statistics.median(zs) if zs else None
    edited = sum((e["edits"] or 0) > 0 for e in timed)
    changed = sum(bool(e["changed"]) for e in timed)
    after_wrong = sum(e["after"] == "wrong" for e in timed)
    text = (f"{n} first entries on {skill} steps with timing. Median pause before the first key: {lat / 1000:.1f} s"
            + (f" ({z:+.1f} z against this person's own typical pause for the same step kind)" if z is not None else "")
            + f". Edited before committing: {edited} of {n}; the committed value differed from the first one typed: "
            f"{changed} of {n}. Entries right after wrong feedback: {after_wrong} of {n}.")
    return {"skill": skill, "entries": n, "median_pause_ms": int(lat), "median_pause_z": None if z is None else round(z, 2),
            "edited_before_commit": edited, "changed_before_commit": changed, "after_wrong_feedback": after_wrong,
            "summary": text}


def wording_ok(summary: Dict[str, Any]) -> bool:
    """Every word of the summary is from the allowed behavioural vocabulary (or the skill id); none is a trait word."""
    words = [w for w in _words(summary["summary"]) if w not in _words(summary["skill"])]
    return all(w in ALLOWED_WORDS for w in words) and not any(w in TRAIT_WORDS for w in words)
