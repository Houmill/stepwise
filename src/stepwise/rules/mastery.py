"""Deterministic mastery rules (BUILD_BRIEF section 10).

Per skill, from the student's most recent opportunities: the last ``window``
opportunities, widened to every opportunity of the last ``min_window_attempts``
attempts when those hold more (one problem can exercise a skill five times, so
a window of 12 could otherwise rest on two or three problems). An opportunity is the
*first* entry on a step that exercises the skill (and has a sensible expected
value given the student's own earlier entries). For a whole-procedure skill
(e.g. ``long_division``) an opportunity is one attempt of that procedure,
judged by its final answer; its evidence is the attempt's wrong first entries,
or its last entry when there were none.

Status, in this order:
  unknown     fewer than ``min_opportunities`` in the window, or the newest is stale
  struggling  accuracy <= ``struggling_max_accuracy``, or one error type (not
              E_UNCLASSIFIED) on >= ``repeat_error_count`` opportunities in the window
  mastered    accuracy >= ``mastered_min_accuracy``
  developing  everything else

A new Mastery node is written when a skill's judgement changes: its status, its window's
evidence (newer practice came in), or the numbers computed from that evidence (opportunities,
first-entry accuracy, repeated error, and since r6 the all-time accuracy and count; these can change
with the same entries, e.g. when an attempt's final answer is completed by a later import). A store judged
before r6 therefore gets one new version per judged skill the first time it is recomputed, with the same
status; history is kept. It is ``current``, SUPERSEDES the
previous one (set ``current: false``), is BASED_ON every entry of the window, and carries
``seq`` (1, 2, 3 ... per student and skill), the order of the versions. So the current
judgement always states the newest practice, and history is kept as a chain of versions.
An unchanged judgement creates nothing. Time never decides a status.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

CONFIG_PATH = Path(__file__).with_name("config.json")
UNCLASSIFIED = "E_UNCLASSIFIED"


def load_config(path: Path = CONFIG_PATH) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def parse_time(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


@dataclass
class Opportunity:
    at: str
    ok: bool
    errors: Tuple[str, ...]
    evidence: Tuple[str, ...]
    attempt: str = ""  # empty: the opportunity counts as its own attempt


@dataclass
class Judgement:
    skill: str
    status: str
    opportunities: int
    accuracy: Optional[float]
    evidence: List[str]
    repeated_error: Optional[str]
    alltime_opportunities: int = 0  # every opportunity so far, not only the window (diagnosis gate, r6)
    alltime_accuracy: Optional[float] = None


def judge(skill: str, opps: List[Opportunity], as_of: str, cfg: Dict[str, Any]) -> Judgement:
    """Pure function: the status for one skill from its opportunities (oldest first)."""
    start = max(0, len(opps) - cfg["window"])
    k = cfg.get("min_window_attempts", 0)
    if k:
        seen: List[str] = []
        for i in range(len(opps) - 1, -1, -1):
            key = opps[i].attempt or f"#{i}"
            if key not in seen:
                if len(seen) == k:
                    break
                seen.append(key)
            start = min(start, i)
    window = opps[start:]
    n = len(window)
    evidence: List[str] = []
    for o in window:
        for e in o.evidence:
            if e not in evidence:
                evidence.append(e)
    acc = None if n == 0 else round(sum(1 for o in window if o.ok) / n, 4)
    counts = Counter(e for o in window for e in set(o.errors) if e != UNCLASSIFIED)
    rep = None
    if counts:
        et, c = max(sorted(counts.items()), key=lambda kv: kv[1])
        if c >= cfg["repeat_error_count"]:
            rep = et
    stale = False
    if window:
        age = (parse_time(as_of) - parse_time(window[-1].at)).total_seconds() / 86400
        stale = age > cfg["stale_days"]
    if n < cfg["min_opportunities"] or stale:
        status = "unknown"
    elif acc <= cfg["struggling_max_accuracy"] or rep:
        status = "struggling"
    elif acc >= cfg["mastered_min_accuracy"]:
        status = "mastered"
    else:
        status = "developing"
    n_all = len(opps)
    acc_all = None if n_all == 0 else round(sum(1 for o in opps if o.ok) / n_all, 4)
    return Judgement(skill, status, n, acc, evidence, rep, n_all, acc_all)


STEP_OPPS = """
MATCH (:Student {alias: $alias})-[:MADE]->(a:Attempt)-[:HAS_STEP]->(s:Step)-[:EXERCISES]->(k:Skill)
MATCH (s)-[:HAS_ENTRY]->(e:Entry {is_first: true})
WHERE e.correct_given_prior IS NOT NULL AND e.at <= $as_of
OPTIONAL MATCH (e)-[:SHOWS]->(t:ErrorType)
RETURN k.id AS skill, a.id AS attempt, e.id AS entry, e.at AS at, e.correct_given_prior AS ok, t.id AS error
ORDER BY skill, at, entry
"""

WHOLE_OPPS = """
MATCH (:Student {alias: $alias})-[:MADE]->(a:Attempt)-[:ON]->(:Problem)-[:OF]->(p:Procedure)
WHERE p.whole_skill IS NOT NULL AND a.ended_at <= $as_of
MATCH (a)-[:HAS_STEP]->(:Step)-[:HAS_ENTRY]->(e:Entry)
OPTIONAL MATCH (e)-[:SHOWS]->(t:ErrorType)
RETURN p.whole_skill AS skill, a.id AS attempt, a.ended_at AS at, a.final_correct AS ok,
       collect({id: e.id, at: e.at, first: e.is_first, ok: e.correct_given_prior, error: t.id}) AS entries
ORDER BY skill, at, attempt
"""

CURRENT = """
MATCH (:Student {alias: $alias})-[:HAS]->(m:Mastery {current: true})-[:OF]->(k:Skill)
OPTIONAL MATCH (m)-[:BASED_ON]->(e:Entry)
RETURN k.id AS skill, m.id AS id, m.status AS status, m.as_of AS as_of, m.opportunities AS opportunities,
       m.first_entry_accuracy AS accuracy, m.repeated_error AS repeated_error,
       m.alltime_opportunities AS alltime_opportunities, m.alltime_accuracy AS alltime_accuracy,
       collect(e.id) AS evidence
"""

MASTERY_COUNT = """
MATCH (:Student {alias: $alias})-[:HAS]->(m:Mastery)-[:OF]->(k:Skill)
RETURN k.id AS skill, count(m) AS n
"""


def collect_opportunities(conn, alias: str, as_of: str) -> Dict[str, List[Opportunity]]:
    out: Dict[str, List[Opportunity]] = {}
    for r in conn.execute(STEP_OPPS, {"alias": alias, "as_of": as_of}):
        err = (r["error"],) if r["error"] else ()
        out.setdefault(r["skill"], []).append(Opportunity(r["at"], bool(r["ok"]), err, (r["entry"],), r["attempt"]))
    for r in conn.execute(WHOLE_OPPS, {"alias": alias, "as_of": as_of}):
        ents = sorted(r["entries"], key=lambda e: (e["at"], e["id"]))
        wrong = [e for e in ents if e["first"] and e["ok"] is False]
        evidence = tuple(e["id"] for e in wrong) or ((ents[-1]["id"],) if ents else ())
        errors = tuple(sorted({e["error"] for e in wrong if e["error"]}))
        if not evidence:
            continue
        out.setdefault(r["skill"], []).append(Opportunity(r["at"], bool(r["ok"]), errors, evidence, r["attempt"]))
    for k in out:
        out[k].sort(key=lambda o: o.at)
    return out


def unchanged(cur: Optional[Dict[str, Any]], j: Judgement) -> bool:
    """True when the current Mastery node already states judgement ``j``: same status, same evidence
    entries and the same numbers computed from them."""
    return bool(cur) and (cur["status"], cur["opportunities"], cur["accuracy"], cur["repeated_error"],
                          cur["alltime_opportunities"], cur["alltime_accuracy"]) == (
        j.status, j.opportunities, j.accuracy, j.repeated_error, j.alltime_opportunities, j.alltime_accuracy
    ) and set(cur["evidence"]) == set(j.evidence)


def recompute_mastery(conn, alias: str, as_of: str, cfg: Optional[Dict[str, Any]] = None,
                      registry=None) -> List[Judgement]:
    """Recompute every skill with evidence; write a Mastery node when its judgement changes.

    Returns the judgements that produced a new Mastery node."""
    cfg = cfg or load_config()
    current = {r["skill"]: r for r in conn.execute(CURRENT, {"alias": alias})}
    latest = max([as_of] + [r["as_of"] for r in current.values() if r["as_of"]])
    opps = collect_opportunities(conn, alias, latest)
    seq = {r["skill"]: r["n"] for r in conn.execute(MASTERY_COUNT, {"alias": alias})}
    changed: List[Judgement] = []
    for skill in sorted(opps):
        j = judge(skill, opps[skill], latest, cfg)
        cur = current.get(skill)
        if unchanged(cur, j):
            continue
        version = seq.get(skill, 0) + 1
        mid = f"m:{alias}:{skill}:{version}"
        conn.execute(
            "MATCH (st:Student {alias: $alias}), (k:Skill {id: $skill}) "
            "CREATE (m:Mastery {id: $mid, seq: $seq, status: $status, as_of: $as_of, opportunities: $n, "
            "first_entry_accuracy: $acc, current: true, rules_version: $rv, repeated_error: $rep, "
            "alltime_opportunities: $n_all, alltime_accuracy: $acc_all}) "
            "CREATE (st)-[:HAS]->(m) CREATE (m)-[:OF]->(k) "
            "WITH m UNWIND $evidence AS eid MATCH (e:Entry {id: eid}) CREATE (m)-[:BASED_ON]->(e)",
            {"alias": alias, "skill": skill, "mid": mid, "seq": version, "status": j.status, "as_of": latest,
             "n": j.opportunities, "acc": j.accuracy, "rv": cfg["rules_version"],
             "rep": j.repeated_error, "evidence": j.evidence, "n_all": j.alltime_opportunities,
             "acc_all": j.alltime_accuracy},
        )
        if cur:
            conn.execute(
                "MATCH (old:Mastery {id: $old}), (m:Mastery {id: $mid}) "
                "SET old.current = false CREATE (m)-[:SUPERSEDES]->(old)",
                {"old": cur["id"], "mid": mid},
            )
        changed.append(j)
    return changed
