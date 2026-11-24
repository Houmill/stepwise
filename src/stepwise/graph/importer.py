"""Import practice sessions (JSONL events) into a student store.

The same importer loads browser-captured and synthetic sessions. Correctness and
error types are *not* taken from the events: they are computed here by the
procedure's step engine and classifier, so both sources are judged identically.
Only this deterministic code writes facts to the graph.

Event format (one JSON object per line):
  {"type":"attempt_start","attempt_id":..,"student":alias,"problem":{"procedure":..,"operands":[..]},
   "at":iso,"mode":"captured"|"synthetic","feedback":"end"|"step"}
  {"type":"entry","attempt_id":..,"entry_id":..,"step_index":i,"step_kind":k,"value":"35",
   "at":iso,"ms_since_prev":4200,"replaces":null|entry_id}
  {"type":"attempt_end","attempt_id":..,"at":iso}
"""

from __future__ import annotations

import json
from functools import lru_cache
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from ..procedures import Procedure, default_registry, get
from ..procedures.base import Context, as_int, norm, same
from ..procedures.fits import fitting_bugs
from ..rules.mastery import load_config, recompute_mastery
from .schema import load_vocabulary
from .store import transaction


class ImportError_(ValueError):
    pass


@dataclass
class JudgedEntry:
    id: str
    step_index: int
    value: str
    at: str
    ms_since_prev: Optional[int]
    replaces: Optional[str]
    is_first: bool
    correct_abs: bool
    correct_given_prior: Optional[bool]
    expected_given_prior: Optional[str]
    error_type: Optional[str]
    idle_flag: bool
    fits: List[str] = field(default_factory=list)  # bug models that reproduce the value exactly


@dataclass
class JudgedAttempt:
    id: str
    student: str
    procedure: str
    problem_id: str
    operands: List[int]
    features: List[str]
    started_at: str
    ended_at: str
    mode: str
    feedback: str
    final_correct: bool
    steps: List[Dict[str, Any]] = field(default_factory=list)
    entries: List[JudgedEntry] = field(default_factory=list)


def read_events(path: Path) -> List[dict]:
    out = []
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError as e:
            raise ImportError_(f"{path}:{n}: not JSON ({e})") from None
    return out


def group_attempts(events: Iterable[dict], skipped: Optional[List[dict]] = None) -> List[Dict[str, Any]]:
    """Events grouped per attempt, in start order.

    An entry whose attempt has no ``attempt_start`` earlier in the file is an error, unless
    ``skipped`` is given: then it is left out and appended there. (A browser session cleared in
    the middle of a problem, before that was fixed, holds such entries.)"""
    attempts: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for ev in events:
        t = ev.get("type")
        aid = ev.get("attempt_id")
        if t == "attempt_start":
            if aid in attempts:
                continue
            attempts[aid] = {"start": ev, "entries": [], "end": None}
            order.append(aid)
        elif t == "entry":
            if aid not in attempts:
                if skipped is None:
                    raise ImportError_(f"entry for unknown attempt {aid}")
                skipped.append(ev)
                continue
            attempts[aid]["entries"].append(ev)
        elif t == "attempt_end":
            if aid in attempts:
                attempts[aid]["end"] = ev
        else:
            raise ImportError_(f"unknown event type {t!r}")
    return [attempts[a] for a in order]


def judge_attempt(raw: Dict[str, Any], registry: Optional[Dict[str, Procedure]] = None,
                  idle_cap_ms: int = 120000) -> JudgedAttempt:
    start = raw["start"]
    prob = start["problem"]
    proc = get(prob["procedure"], registry)
    problem = proc.problem(prob["operands"])
    steps_abs = proc.expected_steps(problem)
    aid = start["attempt_id"]
    entries = sorted(raw["entries"], key=lambda e: (e["at"], e.get("seq", 0)))
    latest: Dict[int, str] = {}
    seen_steps: set = set()
    judged: List[JudgedEntry] = []
    first_gp: Dict[int, Optional[str]] = {}
    for n, ev in enumerate(entries):
        i = int(ev["step_index"])
        if i < 0 or i >= len(steps_abs):
            raise ImportError_(f"{aid}: step_index {i} out of range")
        step = steps_abs[i]
        if ev.get("step_kind") and ev["step_kind"] != step.kind:
            raise ImportError_(f"{aid}: step {i} is '{step.kind}', event says '{ev['step_kind']}'")
        value = str(ev.get("value", "")).strip()
        prior = dict(latest)
        gp_steps = proc.expected_steps(problem, prior)
        gp = gp_steps[i].expected
        correct_abs = proc.accepts(step, value, step.expected)
        correct_gp: Optional[bool] = None if gp is None else proc.accepts(gp_steps[step.index], value, gp)
        err = None
        fits: List[str] = []
        if correct_gp is False:
            err = proc.classify(step, value, Context(problem, steps_abs, prior, gp))
            fits = fitting_bugs(proc, problem, gp_steps[i], value, gp, prior)
        is_first = i not in seen_steps
        if is_first:
            first_gp[i] = gp
        seen_steps.add(i)
        ms = ev.get("ms_since_prev")
        judged.append(JudgedEntry(
            id=ev.get("entry_id") or f"{aid}:e{n}",
            step_index=i,
            value=value,
            at=ev["at"],
            ms_since_prev=None if ms is None else int(ms),
            replaces=ev.get("replaces"),
            is_first=is_first,
            correct_abs=correct_abs,
            correct_given_prior=correct_gp,
            expected_given_prior=gp,
            error_type=err,
            idle_flag=ms is not None and int(ms) > idle_cap_ms,
            fits=fits,
        ))
        latest[i] = value
    end = raw.get("end") or {}
    ended_at = end.get("at") or (judged[-1].at if judged else start["at"])
    return JudgedAttempt(
        id=aid,
        student=start["student"],
        procedure=proc.id,
        problem_id=problem.id,
        operands=list(problem.operands),
        features=list(problem.features),
        started_at=start["at"],
        ended_at=ended_at,
        mode=start.get("mode", "captured"),
        feedback=start.get("feedback", "end"),
        final_correct=proc.final_correct(problem, latest),
        steps=[{
            "id": f"{aid}:s{s.index}", "index": s.index, "kind": s.kind, "skill": s.skill,
            "expected_abs": s.expected, "expected_given_prior": first_gp.get(s.index),
        } for s in steps_abs],
        entries=judged,
    )


@lru_cache(maxsize=None)
def _misconception_index() -> Dict[tuple, List[str]]:
    from ..curriculum.learning_commons import load_extras
    from ..curriculum.misconceptions import MATCHES
    ident = {m["prefix"]: m["identifier"] for m in load_extras()["misconception"]}
    out: Dict[tuple, List[str]] = {}
    for _et, procs, bug, prefix, _ in MATCHES:
        for p in procs:
            if prefix in ident and ident[prefix] not in out.setdefault((p, bug), []):
                out[(p, bug)].append(ident[prefix])
    return out


def misconceptions_for(procedure: str, bug: str) -> List[str]:
    """Published misconceptions matched to this bug model of this procedure."""
    return _misconception_index().get((procedure, bug), [])


def write_attempt(conn, ja: JudgedAttempt) -> None:
    """MERGE one judged attempt. Idempotent."""
    p = {
        "alias": ja.student, "aid": ja.id, "pid": ja.problem_id, "proc": ja.procedure,
        "operands": ja.operands, "features": ja.features, "started": ja.started_at,
        "ended": ja.ended_at, "final": ja.final_correct, "mode": ja.mode, "feedback": ja.feedback,
    }
    conn.execute(
        "MERGE (st:Student {alias: $alias}) "
        "MERGE (pr:Problem {id: $pid}) SET pr.procedure = $proc, pr.operands = $operands, pr.features = $features "
        "WITH st, pr MATCH (proc:Procedure {id: $proc}) MERGE (pr)-[:OF]->(proc) "
        "MERGE (a:Attempt {id: $aid}) SET a.started_at = $started, a.ended_at = $ended, "
        "a.final_correct = $final, a.mode = $mode, a.feedback = $feedback "
        "MERGE (st)-[:MADE]->(a) MERGE (a)-[:ON]->(pr)",
        p,
    )
    conn.execute(
        "MATCH (a:Attempt {id: $aid}) UNWIND $steps AS s "
        "MERGE (x:Step {id: s.id}) SET x.index = s.index, x.kind = s.kind, "
        "x.expected_abs = s.expected_abs, x.expected_given_prior = s.expected_given_prior "
        "MERGE (a)-[:HAS_STEP]->(x) WITH x, s MATCH (k:Skill {id: s.skill}) MERGE (x)-[:EXERCISES]->(k)",
        {"aid": ja.id, "steps": ja.steps},
    )
    erows = [{
        "sid": f"{ja.id}:s{e.step_index}", "id": e.id, "value": e.value, "at": e.at,
        "ms": e.ms_since_prev, "abs": e.correct_abs, "gp": e.correct_given_prior,
        "egp": e.expected_given_prior, "first": e.is_first, "idle": e.idle_flag, "fits": e.fits,
    } for e in ja.entries]
    if erows:
        conn.execute(
            "UNWIND $rows AS r MATCH (s:Step {id: r.sid}) "
            "MERGE (e:Entry {id: r.id}) SET e.value = r.value, e.at = r.at, e.ms_since_prev = r.ms, "
            "e.correct_abs = r.abs, e.correct_given_prior = r.gp, e.expected_given_prior = r.egp, "
            "e.is_first = r.first, e.idle_flag = r.idle, e.fits = r.fits "
            "MERGE (s)-[:HAS_ENTRY]->(e)",
            {"rows": erows},
        )
    reps = [{"old": e.replaces, "new": e.id} for e in ja.entries if e.replaces]
    if reps:
        conn.execute(
            "UNWIND $rows AS r MATCH (o:Entry {id: r.old}), (n:Entry {id: r.new}) MERGE (o)-[:REPLACED_BY]->(n)",
            {"rows": reps},
        )
    # SHOWS and FITS come from the classifier, so they are rewritten, not merged: after a
    # classifier change, a re-import must not leave an entry linked to its old error type too.
    for rel in ("SHOWS", "FITS"):
        conn.execute(
            f"MATCH (:Attempt {{id: $aid}})-[:HAS_STEP]->(:Step)-[:HAS_ENTRY]->(:Entry)-[r:{rel}]->() DELETE r",
            {"aid": ja.id},
        )
    errs = [{"id": e.id, "et": e.error_type} for e in ja.entries if e.error_type]
    if errs:
        conn.execute(
            "UNWIND $rows AS r MATCH (e:Entry {id: r.id}), (t:ErrorType {id: r.et}) MERGE (e)-[:SHOWS]->(t)",
            {"rows": errs},
        )
    fit_rows = [{"id": e.id, "m": m, "bug": b} for e in ja.entries for b in e.fits
                for m in misconceptions_for(ja.procedure, b)]
    if fit_rows:
        conn.execute(
            "UNWIND $rows AS r MATCH (e:Entry {id: r.id}), (m:Misconception {id: r.m}) "
            "MERGE (e)-[:FITS {bug_model: r.bug}]->(m)",
            {"rows": fit_rows},
        )


def link_timeline(conn, alias: str) -> None:
    """(Attempt)-[:NEXT]->(Attempt) in start order. Derived, so it is rebuilt."""
    conn.execute(
        "MATCH (:Student {alias: $alias})-[:MADE]->(:Attempt)-[r:NEXT]->() DELETE r", {"alias": alias}
    )
    conn.execute(
        "MATCH (:Student {alias: $alias})-[:MADE]->(a:Attempt) WITH a ORDER BY a.started_at, a.id "
        "WITH collect(a) AS xs UNWIND range(0, size(xs) - 2) AS i "
        "WITH xs[i] AS x, xs[i + 1] AS y MERGE (x)-[:NEXT]->(y)",
        {"alias": alias},
    )


def import_events(conn, events: List[dict], registry: Optional[Dict[str, Procedure]] = None,
                  recompute: bool = True, vocabulary: bool = True,
                  skipped: Optional[List[dict]] = None) -> List[JudgedAttempt]:
    """Judge and write every attempt; recompute mastery after each one (history).
    ``skipped``: see :func:`group_attempts`."""
    cfg = load_config()
    if vocabulary:
        load_vocabulary(conn, registry)
    raws = group_attempts(events, skipped)
    judged = [judge_attempt(r, registry, cfg["idle_cap_ms"]) for r in raws]
    judged.sort(key=lambda j: (j.started_at, j.id))
    aliases = sorted({j.student for j in judged})
    existing = {r["id"] for r in conn.execute(
        "UNWIND $ids AS i MATCH (a:Attempt {id: i}) RETURN a.id AS id", {"ids": [j.id for j in judged]})}
    for ja in judged:
        with transaction(conn):
            write_attempt(conn, ja)
            # mastery is recomputed only for attempts new to this store, so a
            # re-import never rewrites history
            if recompute and ja.id not in existing:
                recompute_mastery(conn, ja.student, ja.ended_at, cfg, registry)
    for alias in aliases:
        link_timeline(conn, alias)
    return judged


def import_session_file(conn, path: Path, registry: Optional[Dict[str, Procedure]] = None,
                        skipped: Optional[List[dict]] = None) -> List[JudgedAttempt]:
    return import_events(conn, read_events(path), registry, skipped=skipped)
