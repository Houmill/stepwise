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

Format 2 (browser, behaviour capture) adds session_start, focus, blur, key, feedback_shown and visibility events
and a ``t`` on entries; see graph/behaviour.py. They give derived measures on Entry and a compact log on Attempt,
which no rule reads. A format 1 file (no session_start) imports exactly as before.
"""

from __future__ import annotations

import json
from functools import lru_cache
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from ..procedures import Procedure, default_registry, get
from ..procedures.base import ConstraintError, Context, as_int, norm, same
from ..procedures.fits import fitting_bugs
from ..rules.mastery import load_config, recompute_mastery
from . import behaviour as bh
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
    measures: Optional[Dict[str, Any]] = None  # behaviour measures (format 2 only); recorded, never judged on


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
    session: Optional[Dict[str, Any]] = None  # format 2: session_id, input, viewport, behaviour_log


def canon_time(value: Any, where: str) -> str:
    """Any ISO 8601 time as UTC ``YYYY-MM-DDTHH:MM:SS.mmmZ`` (a time without a zone is read as UTC).

    Times are compared as strings in the store, so every one must have this one form. The browser and the
    synthetic generator already write it; a file from elsewhere ('+01:00', no milliseconds) is converted."""
    try:
        t = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        raise ImportError_(f"{where}: {value!r} is not an ISO 8601 time") from None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    t = t.astimezone(timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def _need(ev: dict, key: str, where: str) -> Any:
    if not isinstance(ev, dict) or ev.get(key) is None:
        raise ImportError_(f"{where}: missing '{key}'")
    return ev[key]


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
    sessions: List[Dict[str, Any]] = [{"start": None, "visibility": []}]  # index 0: before any session_start
    for ev in events:
        if not isinstance(ev, dict):
            raise ImportError_(f"an event must be a JSON object, got {ev!r}")
        t = ev.get("type")
        aid = ev.get("attempt_id")
        if t in ("attempt_start", "entry") + bh.ATTEMPT_EVENTS and not aid:
            raise ImportError_(f"{t} event without attempt_id")
        if t == "session_start":
            fmt = ev.get("format", bh.FORMAT)
            if not isinstance(fmt, int) or fmt > bh.FORMAT:
                raise ImportError_(f"event format {fmt!r} is newer than this importer reads ({bh.FORMAT})")
            sessions.append({"start": ev, "visibility": []})
        elif t == "visibility":
            if ev.get("t") is not None:
                sessions[-1]["visibility"].append(ev)
        elif t in bh.ATTEMPT_EVENTS:
            if aid not in attempts:
                if skipped is None:
                    raise ImportError_(f"{t} event for unknown attempt {aid}")
                skipped.append(ev)
                continue
            attempts[aid]["behaviour"].append(ev)
        elif t == "attempt_start":
            if aid in attempts:
                continue
            attempts[aid] = {"start": ev, "entries": [], "end": None, "behaviour": [], "session": sessions[-1]}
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
    aid = start["attempt_id"]
    prob = _need(start, "problem", aid)
    try:
        proc = get(_need(prob, "procedure", f"{aid}: problem"), registry)
        problem = proc.problem(_need(prob, "operands", f"{aid}: problem"))
    except KeyError as e:  # unknown procedure
        raise ImportError_(f"{aid}: {e.args[0]}") from None
    except (ConstraintError, TypeError, ValueError) as e:
        raise ImportError_(f"{aid}: bad problem {prob!r} ({e})") from None
    _need(start, "student", aid)
    started_at = canon_time(_need(start, "at", aid), aid)
    steps_abs = proc.expected_steps(problem)
    for ev in raw["entries"]:
        _need(ev, "step_index", f"{aid}: entry")
        ev["at"] = canon_time(_need(ev, "at", f"{aid}: entry"), f"{aid}: entry")
    entries = sorted(raw["entries"], key=lambda e: (e["at"], e.get("seq", 0)))
    timed: List[dict] = []  # format 2: entries with their session time, for the behaviour measures
    ids_on_step: Dict[int, List[str]] = {}
    latest: Dict[int, str] = {}
    seen_steps: set = set()
    judged: List[JudgedEntry] = []
    first_gp: Dict[int, Optional[str]] = {}
    seen_ids: Dict[str, tuple] = {}
    for n, ev in enumerate(entries):
        eid = ev.get("entry_id") or f"{aid}:e{n}"
        same = (ev.get("step_index"), ev.get("value"), ev.get("replaces"))
        if eid in seen_ids:  # the same line twice (e.g. two downloads joined) is one entry
            if seen_ids[eid] != same:
                raise ImportError_(f"{aid}: entry id {eid} is used twice with different content")
            continue
        seen_ids[eid] = same
        try:
            i = int(ev["step_index"])
        except (TypeError, ValueError):
            raise ImportError_(f"{aid}: step_index {ev['step_index']!r} is not a number") from None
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
        if ms is not None:
            try:
                ms = int(ms)
            except (TypeError, ValueError):
                raise ImportError_(f"{aid}: entry {eid}: ms_since_prev {ms!r} is not a number") from None
        # a replacement can only replace an earlier entry on the same step of this attempt
        if ev.get("replaces") and ev["replaces"] not in ids_on_step.get(i, []):
            raise ImportError_(f"{aid}: entry {eid} replaces {ev['replaces']!r}, which is not an earlier entry on step {i}")
        ids_on_step.setdefault(i, []).append(eid)
        if ev.get("t") is not None:
            timed.append({"entry_id": eid, "t": ev["t"], "step_index": i, "value": value})
        judged.append(JudgedEntry(
            id=eid,
            step_index=i,
            value=value,
            at=ev["at"],
            ms_since_prev=ms,
            replaces=ev.get("replaces"),
            is_first=is_first,
            correct_abs=correct_abs,
            correct_given_prior=correct_gp,
            expected_given_prior=gp,
            error_type=err,
            idle_flag=ms is not None and ms > idle_cap_ms,
            fits=fits,
        ))
        latest[i] = value
    end = raw.get("end") or {}
    ended_at = canon_time(end["at"], aid) if end.get("at") else (judged[-1].at if judged else started_at)
    session = None
    sess = raw.get("session") or {}
    if sess.get("start") is not None or raw.get("behaviour") or timed:
        vis = sess.get("visibility", [])
        measures = bh.entry_measures(timed, raw.get("behaviour", []), vis)
        for j in judged:
            j.measures = measures.get(j.id)
        ts = [e["t"] for e in timed] + [e["t"] for e in raw.get("behaviour", []) if e.get("t") is not None]
        if end.get("t") is not None:
            ts.append(end["t"])
        start_ev = sess.get("start") or {}
        session = {"session_id": start_ev.get("session_id"), "input": start_ev.get("input"),
                   "viewport": start_ev.get("viewport"),
                   "behaviour_log": bh.compact_log(raw.get("behaviour", []), vis, (min(ts), max(ts)) if ts else None)}
    return JudgedAttempt(
        id=aid,
        student=start["student"],
        procedure=proc.id,
        problem_id=problem.id,
        operands=list(problem.operands),
        features=list(problem.features),
        started_at=started_at,
        ended_at=ended_at,
        mode=start.get("mode", "captured"),
        feedback=start.get("feedback", "end"),
        final_correct=proc.final_correct(problem, latest),
        steps=[{
            "id": f"{aid}:s{s.index}", "index": s.index, "kind": s.kind, "skill": s.skill,
            "expected_abs": s.expected, "expected_given_prior": first_gp.get(s.index),
        } for s in steps_abs],
        entries=judged,
        session=session,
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
    if ja.session is not None:  # format 2 only, so a format 1 file writes exactly the graph it always did
        conn.execute("MATCH (a:Attempt {id: $aid}) SET a.session_id = $s.session_id, a.input = $s.input, "
                     "a.viewport = $s.viewport, a.behaviour_log = $s.behaviour_log", {"aid": ja.id, "s": ja.session})
        mrows = [{"id": e.id, **e.measures} for e in ja.entries if e.measures]
        if mrows:
            conn.execute(
                "UNWIND $rows AS r MATCH (e:Entry {id: r.id}) SET e.t = r.t, "
                "e.latency_first_key_ms = r.latency_first_key_ms, e.typing_ms = r.typing_ms, "
                "e.edits_before_commit = r.edits_before_commit, e.changed_before_commit = r.changed_before_commit, "
                "e.away_ms = r.away_ms, e.after_feedback = r.after_feedback",
                {"rows": mrows},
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
    owner: Dict[str, str] = {}  # Entry nodes are keyed by id alone: one id in two attempts would merge them
    for ja in judged:
        for e in ja.entries:
            if owner.setdefault(e.id, ja.id) != ja.id:
                raise ImportError_(f"entry id {e.id} is used in two attempts ({owner[e.id]}, {ja.id})")
    for r in conn.execute(
            "UNWIND $rows AS r MATCH (a:Attempt)-[:HAS_STEP]->(:Step)-[:HAS_ENTRY]->(:Entry {id: r.e}) "
            "WHERE a.id <> r.a RETURN r.e AS e, a.id AS a LIMIT 1",
            {"rows": [{"e": e, "a": a} for e, a in owner.items()]}):
        raise ImportError_(f"entry id {r['e']} already belongs to attempt {r['a']} in this store")
    aliases = sorted({j.student for j in judged})
    existing = {r["id"]: (r["entries"], r["ended"]) for r in conn.execute(
        "UNWIND $ids AS i MATCH (a:Attempt {id: i}) "
        "OPTIONAL MATCH (a)-[:HAS_STEP]->(:Step)-[:HAS_ENTRY]->(e:Entry) "
        "RETURN a.id AS id, count(e) AS entries, a.ended_at AS ended", {"ids": [j.id for j in judged]})}
    for ja in judged:
        with transaction(conn):
            write_attempt(conn, ja)
            # Mastery is recomputed for attempts that are new to this store or hold more than the
            # store did (a browser session downloaded mid-problem, then again later). An unchanged
            # attempt is skipped, so a plain re-import never rewrites history.
            if recompute and existing.get(ja.id) != (len(ja.entries), ja.ended_at):
                recompute_mastery(conn, ja.student, ja.ended_at, cfg, registry)
    for alias in aliases:
        link_timeline(conn, alias)
        if any(j.session is not None and j.student == alias for j in judged):
            bh.update_z_latency(conn, alias)
    return judged


def import_session_file(conn, path: Path, registry: Optional[Dict[str, Procedure]] = None,
                        skipped: Optional[List[dict]] = None) -> List[JudgedAttempt]:
    return import_events(conn, read_events(path), registry, skipped=skipped)
