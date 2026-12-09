"""Behaviour capture: derived per-entry measures (docs/briefs/STEPWISE_EXPERIMENTS_PROMPT.md, section 3).

Event format 2 adds optional events to a session (format 1 files have none and import exactly as before):

  {"type":"session_start","format":2,"session_id":..,"student":..,"at":iso,"t":0,"input":"keyboard"|"touch",
   "viewport":"1180x860","feedback":"end"|"step"}
  {"type":"focus"|"blur","attempt_id":..,"step_index":i,"t":ms}
  {"type":"key","attempt_id":..,"step_index":i,"kind":"digit"|"delete","value":"7" (digit only),"t":ms}
  {"type":"feedback_shown","attempt_id":..,"step_index":i|null,"correct":true|false,"t":ms}
  {"type":"visibility","state":"hidden"|"visible","t":ms}
  entry and attempt_end events also carry "t".

``t`` is monotonic milliseconds since that session's ``session_start`` (one per page load), so ``t`` values are
compared only within one session. A decimal point typed in a decimal box counts as a ``digit`` key.

These measures are **recorded and analysed only**: no mastery rule, diagnosis or policy reads them.
"""

from __future__ import annotations

import json
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

FORMAT = 2
ATTEMPT_EVENTS = ("focus", "blur", "key", "feedback_shown")
SESSION_EVENTS = ("session_start", "visibility")
STUDY_EVENTS = ("consent", "closing")  # study mode; kept in the file only, never imported
ENTRY_MEASURES = ("t", "latency_first_key_ms", "typing_ms", "edits_before_commit", "changed_before_commit",
                  "away_ms", "after_feedback")
Z_MIN_ENTRIES = 3  # z_latency needs at least this many usable latencies for the person and step kind


def hidden_intervals(visibility: Sequence[dict]) -> List[Tuple[float, float]]:
    """[start, end) intervals in which the tab was hidden; one still open at the end runs to infinity."""
    out: List[Tuple[float, float]] = []
    since: Optional[float] = None
    for ev in sorted(visibility, key=lambda e: e["t"]):
        if ev.get("state") == "hidden" and since is None:
            since = ev["t"]
        elif ev.get("state") == "visible" and since is not None:
            out.append((since, ev["t"]))
            since = None
    if since is not None:
        out.append((since, math.inf))
    return out


def away(a: float, b: float, hidden: Sequence[Tuple[float, float]]) -> int:
    """Milliseconds of [a, b] during which the tab was hidden."""
    return int(sum(max(0.0, min(b, h1) - max(a, h0)) for h0, h1 in hidden))


def entry_measures(entries: Sequence[dict], behaviour: Sequence[dict],
                   visibility: Sequence[dict] = ()) -> Dict[str, Dict[str, Any]]:
    """Derived measures per entry id, for the entries of one attempt that carry ``t``.

    For an entry on step i committed at t_E, its *typing episode* is the key events on step i after the previous
    commit on that step (or the start) and at or before t_E.
    - latency_first_key_ms: the last focus on step i at or before the episode's first key, to that key, less any
      hidden time in between. None without a key or without such a focus.
    - typing_ms: first key to commit, less hidden time.
    - edits_before_commit: delete keys in the episode after its first digit. Deletes before the first digit clear
      a value committed earlier, which the graph already records as a replacement.
    - changed_before_commit: the box content just before the first such edit (replaying digits and deletes from
      the previously committed value, with the cursor at the end) differs from the committed value.
    - away_ms: hidden time from that focus (or the first key) to the commit.
    - after_feedback: "right" or "wrong" for the latest feedback_shown of this attempt before the commit, else
      "none".
    """
    hidden = hidden_intervals(visibility)
    keys: Dict[int, List[dict]] = {}
    focus: Dict[int, List[float]] = {}
    feedback: List[dict] = []
    for ev in behaviour:
        if ev.get("t") is None:
            continue
        if ev["type"] == "key":
            keys.setdefault(int(ev["step_index"]), []).append(ev)
        elif ev["type"] == "focus":
            focus.setdefault(int(ev["step_index"]), []).append(ev["t"])
        elif ev["type"] == "feedback_shown":
            feedback.append(ev)
    for v in keys.values():
        v.sort(key=lambda e: e["t"])
    feedback.sort(key=lambda e: e["t"])
    out: Dict[str, Dict[str, Any]] = {}
    last_commit: Dict[int, float] = {}
    last_value: Dict[int, str] = {}
    for e in sorted((e for e in entries if e.get("t") is not None), key=lambda e: e["t"]):
        i, t_e, value = int(e["step_index"]), e["t"], str(e.get("value", "")).strip()
        t_prev = last_commit.get(i, -math.inf)
        episode = [k for k in keys.get(i, []) if t_prev < k["t"] <= t_e]
        m: Dict[str, Any] = {"t": t_e, "latency_first_key_ms": None, "typing_ms": None, "edits_before_commit": None,
                             "changed_before_commit": None, "away_ms": None, "after_feedback": "none"}
        seen = [f for f in feedback if f["t"] < t_e]
        if seen:
            m["after_feedback"] = "right" if seen[-1].get("correct") else "wrong"
        if episode:
            first = episode[0]["t"]
            f_at = max((f for f in focus.get(i, []) if f <= first), default=None)
            if f_at is not None:
                m["latency_first_key_ms"] = int(first - f_at - away(f_at, first, hidden))
            m["typing_ms"] = int(t_e - first - away(first, t_e, hidden))
            m["away_ms"] = away(f_at if f_at is not None else first, t_e, hidden)
            box, typed_digit, edits, first_value = last_value.get(i, ""), False, 0, None
            for k in episode:
                if k.get("kind") == "delete":
                    if typed_digit:
                        edits += 1
                        if first_value is None:
                            first_value = box
                    box = box[:-1]
                else:
                    typed_digit = True
                    box += str(k.get("value", ""))
            m["edits_before_commit"] = edits
            m["changed_before_commit"] = first_value is not None and first_value.strip() != value
        out[e["entry_id"]] = m
        last_commit[i] = t_e
        last_value[i] = value
    return out


_CODES = {"focus": "f", "blur": "b"}


def compact_log(behaviour: Sequence[dict], visibility: Sequence[dict] = (),
                span: Optional[Tuple[float, float]] = None) -> Optional[str]:
    """The attempt's raw stream as compact JSON: [t, code, step, value] with codes f focus, b blur, k digit key,
    d delete key, F feedback (value 1 right, 0 wrong; step -1 for the whole problem), h hidden, v visible.
    Visibility changes are included when they fall inside ``span`` (the attempt's first to last t)."""
    rows: List[list] = []
    for ev in behaviour:
        if ev.get("t") is None:
            continue
        typ = ev["type"]
        step = ev.get("step_index")
        if typ == "key":
            rows.append([ev["t"], "d" if ev.get("kind") == "delete" else "k", step,
                         None if ev.get("kind") == "delete" else ev.get("value")])
        elif typ == "feedback_shown":
            rows.append([ev["t"], "F", -1 if step is None else step, 1 if ev.get("correct") else 0])
        elif typ in _CODES:
            rows.append([ev["t"], _CODES[typ], step, None])
    if span is not None:
        for ev in visibility:
            if span[0] <= ev["t"] <= span[1]:
                rows.append([ev["t"], "h" if ev.get("state") == "hidden" else "v", None, None])
    if not rows:
        return None
    rows.sort(key=lambda r: r[0])
    return json.dumps(rows, separators=(",", ":"))


def z_scores(rows: Sequence[dict]) -> Dict[str, Optional[float]]:
    """z_latency per entry id from rows {id, kind, latency, away, idle}: latency standardised within the same step
    kind (rows are one person's). Only entries with a latency, no hidden time and no idle flag are used and get a
    value; a kind with fewer than Z_MIN_ENTRIES of them, or no spread, gives None."""
    by_kind: Dict[str, List[dict]] = {}
    out: Dict[str, Optional[float]] = {}
    for r in rows:
        out[r["id"]] = None
        if r.get("latency") is not None and not r.get("away") and not r.get("idle"):
            by_kind.setdefault(r["kind"], []).append(r)
    for rs in by_kind.values():
        if len(rs) < Z_MIN_ENTRIES:
            continue
        xs = [float(r["latency"]) for r in rs]
        mean = sum(xs) / len(xs)
        sd = math.sqrt(sum((x - mean) ** 2 for x in xs) / (len(xs) - 1))
        if sd > 0:
            for r, x in zip(rs, xs):
                out[r["id"]] = round((x - mean) / sd, 4)
    return out


def update_z_latency(conn, alias: str) -> int:
    """Recompute z_latency for every entry of one student that has a latency. Returns how many got a value."""
    rows = [{"id": r["id"], "kind": r["kind"], "latency": r["lat"], "away": r["away"], "idle": r["idle"]}
            for r in conn.execute(
                "MATCH (:Student {alias: $alias})-[:MADE]->(:Attempt)-[:HAS_STEP]->(s:Step)-[:HAS_ENTRY]->(e:Entry) "
                "WHERE e.latency_first_key_ms IS NOT NULL "
                "RETURN e.id AS id, s.kind AS kind, e.latency_first_key_ms AS lat, e.away_ms AS away, "
                "e.idle_flag AS idle", {"alias": alias})]
    if not rows:
        return 0
    z = z_scores(rows)
    conn.execute("UNWIND $rows AS r MATCH (e:Entry {id: r.id}) SET e.z_latency = r.z",
                 {"rows": [{"id": k, "z": v} for k, v in z.items()]})
    return sum(v is not None for v in z.values())
