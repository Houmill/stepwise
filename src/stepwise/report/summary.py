"""Student summary export and teacher-store import (BUILD_BRIEF section 15).

A summary carries only what a teacher needs to justify each judgement: mastery
(all versions, with SUPERSEDES), the BASED_ON links of the *current* versions, and
*only* the entries those link to, each with its step kind, the skill the step
exercises and its error type. A superseded version keeps its numbers and how many
entries it was based on (``evidence_count``), but not the entries: a version is
written for each new window, so the old windows together cover nearly all of a
student's practice (BUILD_BRIEF rule 10). Raw step data, other entries and timing
stay in the student store.

Schema (``stepwise.summary/v1``)::

  {"schema": "stepwise.summary/v1", "student": alias, "rules_version": "r6",
   "exported_from": "<store path>",
   "mastery": [{"id", "seq", "skill", "status", "as_of", "opportunities",
                "first_entry_accuracy", "current", "rules_version",
                "repeated_error", "alltime_opportunities", "alltime_accuracy" (r6; null before),
                "supersedes": id|null,
                "based_on": [entry ids] (empty unless current), "evidence_count"}],
   "entries": [{"id", "value", "at", "expected_given_prior", "correct_given_prior",
                "is_first", "step_kind", "step_skill", "procedure", "attempt",
                "mode", "error_type"}]}

``mode`` is the attempt's ``synthetic`` or ``captured`` (optional: older summaries lack it, and
also ``seq`` and ``evidence_count``). ``rules_version`` is the rules version of the current
judgements; if they were made under different versions, all of them, comma-separated ("r5,r6").
Mastery versions are listed per skill in version order (``seq``).

A summary older than what the class store holds for that student is refused (it would bring back
judgements that were superseded), and so is a store holding attempts (a student store).

Importing a newer summary of a student removes the BASED_ON links of versions that are no
longer current, and the entries no judgement is based on any more.

An alias must name one student. Mastery versions never change once written, so a summary whose
version ids already exist in the class store with a different status or date comes from another
student store using the same alias (or from a store rebuilt since); it is refused, not merged.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from ..graph.schema import load_vocabulary
from ..graph.store import rows, transaction

SCHEMA = "stepwise.summary/v1"


class SummaryConflict(ValueError):
    """The class store already holds a different mastery history under this alias."""


def export_summary(conn, alias: str, source: str = "") -> Dict[str, Any]:
    mastery = rows(conn, """
        MATCH (:Student {alias: $alias})-[:HAS]->(m:Mastery)-[:OF]->(k:Skill)
        OPTIONAL MATCH (m)-[:SUPERSEDES]->(old:Mastery)
        OPTIONAL MATCH (m)-[:BASED_ON]->(e:Entry)
        WITH m, k, old, e ORDER BY e.at, e.id
        WITH m, k, old, collect(e.id) AS ids
        RETURN m.id AS id, coalesce(m.seq, toInteger(last(split(m.id, ':')))) AS seq, k.id AS skill,
               m.status AS status, m.as_of AS as_of,
               m.opportunities AS opportunities, m.first_entry_accuracy AS first_entry_accuracy,
               m.current AS current, m.rules_version AS rules_version, m.repeated_error AS repeated_error,
               m.alltime_opportunities AS alltime_opportunities, m.alltime_accuracy AS alltime_accuracy,
               old.id AS supersedes, CASE WHEN m.current THEN ids ELSE [] END AS based_on,
               coalesce(m.evidence_count, size(ids)) AS evidence_count
        ORDER BY skill, seq
    """, {"alias": alias})
    entries = rows(conn, """
        MATCH (:Student {alias: $alias})-[:HAS]->(:Mastery {current: true})-[:BASED_ON]->(e:Entry)
        WITH DISTINCT e
        MATCH (a:Attempt)-[:HAS_STEP]->(s:Step)-[:HAS_ENTRY]->(e)
        MATCH (s)-[:EXERCISES]->(k:Skill)
        MATCH (a)-[:ON]->(p:Problem)
        OPTIONAL MATCH (e)-[:SHOWS]->(t:ErrorType)
        RETURN e.id AS id, e.value AS value, e.at AS at, e.expected_given_prior AS expected_given_prior,
               e.correct_given_prior AS correct_given_prior, e.is_first AS is_first,
               s.kind AS step_kind, k.id AS step_skill, p.procedure AS procedure, a.id AS attempt,
               a.mode AS mode, t.id AS error_type, coalesce(e.fits, []) AS fits,
               [(e)-[f:FITS]->(mc:Misconception) | {misconception: mc.id, bug_model: f.bug_model}] AS fits_misconceptions
        ORDER BY at, id
    """, {"alias": alias})
    versions = sorted({m["rules_version"] for m in mastery if m["current"] and m["rules_version"]})
    rv = ",".join(versions) or None
    return {"schema": SCHEMA, "student": alias, "rules_version": rv, "exported_from": source,
            "mastery": mastery, "entries": entries}


STATUSES = ("mastered", "developing", "struggling", "unknown")


def _check(summary: Dict[str, Any]) -> None:
    """A summary comes from a student's device: refuse anything outside the schema before it is stored."""
    def num(v, kinds):
        return isinstance(v, kinds) and not isinstance(v, bool)
    if not isinstance(summary.get("student"), str) or not summary["student"]:
        raise ValueError("summary has no student alias")
    for m in summary.get("mastery", []):
        ok = (isinstance(m.get("id"), str) and isinstance(m.get("skill"), str) and m.get("status") in STATUSES
              and num(m.get("opportunities"), int) and isinstance(m.get("current"), bool)
              and (m.get("first_entry_accuracy") is None or num(m["first_entry_accuracy"], (int, float)))
              and (m.get("seq") is None or num(m["seq"], int))
              and ((m.get("alltime_opportunities") is None and m.get("alltime_accuracy") is None)  # both or neither
                   or (num(m.get("alltime_opportunities"), int) and num(m.get("alltime_accuracy"), (int, float)))))
        if not ok:
            raise ValueError(f"summary mastery entry {m.get('id')!r} does not match {SCHEMA}")


def import_summary(conn, summary: Dict[str, Any]) -> None:
    """MERGE a summary into a teacher (class) store under the student's alias. Idempotent."""
    if summary.get("schema") != SCHEMA:
        raise ValueError(f"not a {SCHEMA} file")
    _check(summary)
    if rows(conn, "MATCH (a:Attempt) RETURN a.id AS id LIMIT 1"):
        # importing would prune every entry no judgement cites: a student store would lose its raw data
        raise ValueError("this store holds attempts, so it is a student store; import summaries into a class store")
    load_vocabulary(conn)
    alias = summary["student"]
    held = {r["id"]: (r["skill"], r["status"], r["as_of"]) for r in rows(
        conn, "MATCH (:Student {alias: $alias})-[:HAS]->(m:Mastery)-[:OF]->(k:Skill) "
              "RETURN m.id AS id, k.id AS skill, m.status AS status, m.as_of AS as_of", {"alias": alias})}
    newest = {r["skill"]: r["seq"] for r in rows(
        conn, "MATCH (:Student {alias: $alias})-[:HAS]->(m:Mastery)-[:OF]->(k:Skill) "
              "RETURN k.id AS skill, max(coalesce(m.seq, toInteger(last(split(m.id, ':'))))) AS seq", {"alias": alias})}
    theirs: Dict[str, int] = {}
    for m in summary["mastery"]:
        seq = m["seq"] if m.get("seq") is not None else int(m["id"].rsplit(":", 1)[-1])
        theirs[m["skill"]] = max(theirs.get(m["skill"], seq), seq)
    older = sorted(k for k, seq in theirs.items() if newest.get(k) is not None and newest[k] > seq)
    if older:
        raise SummaryConflict(
            f"this summary of '{alias}' is older than what the class store holds (e.g. {older[0]}); "
            "import the student's newest summary instead.")
    clash = [m["id"] for m in summary["mastery"]
             if m["id"] in held and held[m["id"]] != (m["skill"], m["status"], m["as_of"])]
    if clash:
        raise SummaryConflict(
            f"alias '{alias}' is already in this class store with a different history "
            f"({len(clash)} mastery versions differ, e.g. {clash[0]}). Two students may share the pseudonym, "
            "or the student store was rebuilt. Give each student their own pseudonym, or start a new class store.")
    with transaction(conn):
        conn.execute("MERGE (:Student {alias: $alias})", {"alias": alias})
        conn.execute(
            "UNWIND $rows AS r MERGE (e:Entry {id: r.id}) SET e.value = r.value, e.at = r.at, "
            "e.expected_given_prior = r.expected_given_prior, e.correct_given_prior = r.correct_given_prior, "
            "e.is_first = r.is_first, e.step_kind = r.step_kind, e.step_skill = r.step_skill, "
            "e.procedure = r.procedure, e.attempt = r.attempt, e.mode = r.mode, e.fits = coalesce(r.fits, []) "
            "WITH e, r WHERE r.error_type IS NOT NULL MATCH (t:ErrorType {id: r.error_type}) MERGE (e)-[:SHOWS]->(t)",
            {"rows": summary["entries"]},
        )
        fits = [{"id": e["id"], "m": f["misconception"], "bug": f["bug_model"]}
                for e in summary["entries"] for f in (e.get("fits_misconceptions") or [])]
        if fits:  # optional in stepwise.summary/v1: older summaries have no fits
            conn.execute(
                "UNWIND $rows AS r MATCH (e:Entry {id: r.id}), (m:Misconception {id: r.m}) "
                "MERGE (e)-[:FITS {bug_model: r.bug}]->(m)",
                {"rows": fits},
            )
        conn.execute(
            "MATCH (st:Student {alias: $alias}) UNWIND $rows AS r MATCH (k:Skill {id: r.skill}) "
            "MERGE (m:Mastery {id: r.id}) SET m.seq = r.seq, m.status = r.status, m.as_of = r.as_of, "
            "m.opportunities = r.opportunities, m.first_entry_accuracy = r.first_entry_accuracy, "
            "m.current = r.current, m.rules_version = r.rules_version, m.repeated_error = r.repeated_error, "
            "m.evidence_count = r.evidence_count, m.alltime_opportunities = r.alltime_opportunities, "
            "m.alltime_accuracy = r.alltime_accuracy "
            "MERGE (st)-[:HAS]->(m) MERGE (m)-[:OF]->(k)",
            {"alias": alias, "rows": [{"alltime_opportunities": None, "alltime_accuracy": None, **m}
                                      for m in summary["mastery"]]},
        )
        conn.execute(
            "UNWIND $rows AS r MATCH (m:Mastery {id: r.id}) UNWIND r.based_on AS eid "
            "MATCH (e:Entry {id: eid}) MERGE (m)-[:BASED_ON]->(e)",
            {"rows": summary["mastery"]},
        )
        conn.execute(
            "UNWIND $rows AS r MATCH (m:Mastery {id: r.id}), (o:Mastery {id: r.supersedes}) MERGE (m)-[:SUPERSEDES]->(o)",
            {"rows": [m for m in summary["mastery"] if m["supersedes"]]},
        )
        # A version superseded since the last import keeps no entries (only current judgements cite them),
        # and an entry no judgement is based on any more leaves the class store.
        conn.execute(
            "UNWIND $ids AS mid MATCH (:Mastery {id: mid})-[b:BASED_ON]->(:Entry) DELETE b",
            {"ids": [m["id"] for m in summary["mastery"] if not m["current"]]},
        )
        conn.execute("MATCH (e:Entry) WHERE NOT EXISTS { MATCH (:Mastery)-[:BASED_ON]->(e) } DETACH DELETE e")


def write_summary(summary: Dict[str, Any], path: Path) -> None:
    Path(path).write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def read_summary(path: Path) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))
