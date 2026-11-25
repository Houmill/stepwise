"""Experiment 0: how well does the browser capture time? (STEPWISE_EXPERIMENTS_PROMPT.md, section 4)

    cd web && npm run instrument        # scripted runs, keyboard and emulated touch
    python -m eval.instrumentation      # compares captured times with the driver's clock; prints markdown

The reference is the Playwright driver's clock, read just before each action is sent, so an "error" here is
captured interval minus driver interval and includes the driver's own dispatch time: an upper bound on the
capture error, not the capture error alone.
"""

from __future__ import annotations

import json
import os
import statistics
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from stepwise.graph import behaviour as bh  # noqa: E402
from stepwise.graph.importer import import_events, read_events  # noqa: E402
from stepwise.graph.store import open_store  # noqa: E402

RESULTS = ROOT / "web" / "test-results"


def summary(errors):
    a = sorted(abs(e) for e in errors)
    p95 = a[min(len(a) - 1, int(round(0.95 * (len(a) - 1))))]
    return f"{len(a)} | {statistics.median(a):.0f} | {p95:.0f} | {a[-1]:.0f} | {statistics.mean(errors):+.0f}"


def store_bytes(events) -> int:
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "s.rl")
        with open_store(path) as c:
            import_events(c, events)
        return sum(f.stat().st_size for f in Path(d).rglob("*") if f.is_file())


def strip(events):
    out = []
    for e in events:
        if e["type"] in bh.ATTEMPT_EVENTS + bh.SESSION_EVENTS:
            continue
        out.append({k: v for k, v in e.items() if k != "t"})
    return out


def main() -> int:
    lines = []
    timing_rows, check_rows, size_rows = [], [], []
    per_problem = defaultdict(list)
    for inp in ("keyboard", "touch"):
        session, rec_file = RESULTS / f"instrument-{inp}.jsonl", RESULTS / f"instrument-{inp}.json"
        if not session.exists():
            print(f"missing {session}; run `cd web && npm run instrument` first", file=sys.stderr)
            return 1
        events = read_events(session)
        records = json.loads(rec_file.read_text(encoding="utf-8"))["records"]
        start = events[0]
        with open_store(":memory:") as c:
            judged = sorted(import_events(c, [dict(e) for e in events]), key=lambda j: j.started_at)
        keys = defaultdict(list)
        for e in events:
            if e["type"] == "key":
                keys[(e["attempt_id"], e["step_index"])].append(e["t"])
        lat, typ, gap, away_err, lat_away = [], [], [], [], []
        edits_ok = changed_ok = 0
        for r in records:
            ja = judged[r["problem"]]
            (m,) = [e.measures for e in ja.entries if e.step_index == r["step"]]
            driver_lat = r["keys"][0] - r["focus"] - r["away"]
            (lat_away if r["away"] else lat).append(m["latency_first_key_ms"] - driver_lat)
            typ.append(m["typing_ms"] - (r["commit"] - r["keys"][0]))
            ks = keys[(ja.id, r["step"])]
            gap += [(b - a) - (y - x) for a, b, x, y in zip(ks, ks[1:], r["keys"], r["keys"][1:])]
            if r["away"]:
                away_err.append(m["away_ms"] - r["away"])
            edits_ok += m["edits_before_commit"] == (1 if r["edited"] else 0)
            changed_ok += m["changed_before_commit"] == r["edited"]
        timing_rows += [f"| {inp} | focus to first key | {summary(lat)} |",
                        f"| {inp} | first key to commit | {summary(typ)} |",
                        f"| {inp} | between keys | {summary(gap)} |",
                        f"| {inp} | hidden-tab time (`away_ms`) | {summary(away_err)} |",
                        f"| {inp} | focus to first key, with a hidden tab | {summary(lat_away)} |"]
        check_rows.append(f"| {inp} | `{start.get('input')}` | {edits_ok}/{len(records)} | {changed_ok}/{len(records)} |")
        by_attempt = defaultdict(Counter)
        for e in events:
            if e.get("attempt_id"):
                by_attempt[e["attempt_id"]][e["type"]] += 1
        for ja in judged:
            per_problem[(ja.procedure, ja.feedback)].append((len(ja.entries), sum(by_attempt[ja.id].values())))
        with_b, without_b = store_bytes([dict(e) for e in events]), store_bytes(strip(events))
        n_entries = sum(len(j.entries) for j in judged)
        size_rows.append(f"| {inp} | {len(judged)} | {n_entries} | {without_b:,} | {with_b:,} | "
                         f"{(with_b - without_b) / n_entries:,.0f} |")
    lines += ["Timing error = captured interval − driver interval, in ms (driver clock read before each action):", "",
              "| input | interval | n | median abs | 95th pct abs | max abs | mean (bias) |", "|---|---|---|---|---|---|---|",
              *timing_rows, "",
              "| input | `session_start.input` | edits counted right | changed-before-commit right |", "|---|---|---|---|",
              *check_rows, "",
              "Events per problem (all events of the attempt, behaviour included; mean over problems):", "",
              "| procedure | feedback | problems | entries per problem | events per problem |", "|---|---|---|---|---|"]
    for (proc, fb), xs in sorted(per_problem.items()):
        lines.append(f"| {proc} | {fb} | {len(xs)} | {statistics.mean(x[0] for x in xs):.1f} | "
                     f"{statistics.mean(x[1] for x in xs):.1f} |")
    lines += ["", "Store size, the same session imported without (format 1) and with behaviour:", "",
              "| input | attempts | entries | bytes without | bytes with | extra bytes per entry |", "|---|---|---|---|---|---|",
              *size_rows]
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
