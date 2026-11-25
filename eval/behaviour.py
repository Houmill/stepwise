"""Behaviour analysis, hypotheses H0-H5 (STEPWISE_EXPERIMENTS_PROMPT.md section 6; definitions in
docs/EXPERIMENTS.md, "Operational definitions", fixed before any pilot data).

    python -m eval.behaviour --stores data/pilot/stores        # one .rl per participant -> eval/behaviour_results.md
    python -m eval.behaviour --synthetic planted               # synthetic participants with every effect planted
    python -m eval.behaviour --synthetic null                  # ... and with none (prints; writes nothing)
    python -m eval.behaviour --synthetic both --replications 20   # how often each effect is found, at this n

Reads Relate stores built by the importer. Every comparison is within a participant; the reported effect is the
mean of the participants' own effects with a bootstrap interval over participants. With a handful of people
everything is exploratory. H6 is scored in Experiment 5b.
"""

from __future__ import annotations

import argparse
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from stepwise.graph.importer import import_events  # noqa: E402
from stepwise.graph.store import open_store, rows  # noqa: E402

RESULTS = ROOT / "eval" / "behaviour_results.md"
BOOT_SEED, BOOT_N = 20261212, 2000
RUN_GAP_MS, RUN_MIN = 5000, 3
WARMUP_DEFAULT = 3

ENTRIES = """
MATCH (st:Student)-[:MADE]->(a:Attempt)-[:HAS_STEP]->(s:Step)-[:HAS_ENTRY]->(e:Entry)
OPTIONAL MATCH (s)-[:EXERCISES]->(k:Skill)
RETURN st.alias AS alias, a.id AS attempt, a.started_at AS started, a.feedback AS feedback, a.block AS block,
       a.study_index AS study_index,
       s.index AS step, s.kind AS kind, k.id AS skill, e.id AS id, e.t AS t, e.is_first AS first,
       e.correct_given_prior AS right, e.latency_first_key_ms AS lat, e.z_latency AS z,
       e.edits_before_commit AS edits, e.away_ms AS away, e.idle_flag AS idle, e.after_feedback AS after
"""


# ---- per participant ---------------------------------------------------------------------------------------

def prepare(entries: List[dict]) -> Dict[str, Any]:
    """One participant's entries with warm-up removed, exclusions applied and the main-block half attached."""
    attempts = sorted({(e["started"], e["attempt"], e["block"], e.get("study_index")) for e in entries})
    marked = any(b is not None for _, _, b, _ in attempts)
    warm = {a for i, (_, a, b, _) in enumerate(attempts) if (b == "warmup" if marked else i < WARMUP_DEFAULT)}
    main = [(a, k) for _, a, _, k in attempts if a not in warm]
    # the half is the problem's place in the protocol when the study mode wrote it (a problem restarted after a
    # reload keeps its place), otherwise the attempt's place in time
    half = {a: (0 if (k if k is not None else i) < 12 else 1) for i, (a, k) in enumerate(main)}
    kept = [dict(e, half=half[e["attempt"]]) for e in entries
            if e["attempt"] not in warm and not (e["away"] or 0) > 0 and not e["idle"]]
    return {"entries": kept, "attempts": len(main)}


def _mean(xs: Sequence[float]) -> Optional[float]:
    return statistics.mean(xs) if xs else None


def _err(es: Sequence[dict]) -> Optional[float]:
    xs = [e for e in es if e["right"] is not None]
    return 100.0 * sum(not e["right"] for e in xs) / len(xs) if xs else None


def h0(p) -> Optional[float]:
    first = [e for e in p["entries"] if e["first"] and e["lat"] is not None]
    hi = [e["lat"] for e in first if e["skill"] == "mult_facts_high"]
    lo = [e["lat"] for e in first if e["skill"] == "mult_facts_low"]
    return statistics.median(hi) - statistics.median(lo) if hi and lo else None


def _h1_sides(p):
    xs = [e for e in p["entries"] if e["first"] and e["z"] is not None and e["right"] is not None]
    return [e["z"] for e in xs if not e["right"]], [e["z"] for e in xs if e["right"]]


def h1(p) -> Optional[float]:
    wrong, right = _h1_sides(p)
    return statistics.mean(wrong) - statistics.mean(right) if wrong and right else None


def h1_auc(p) -> Optional[float]:
    wrong, right = _h1_sides(p)
    if not wrong or not right:
        return None
    wins = sum((w > r) + 0.5 * (w == r) for w in wrong for r in right)
    return wins / (len(wrong) * len(right))


def h2(p) -> Optional[float]:
    xs = [e for e in p["entries"] if e["first"] and e["edits"] is not None]
    a, b = _err([e for e in xs if e["edits"] > 0]), _err([e for e in xs if e["edits"] == 0])
    return a - b if a is not None and b is not None else None


def h3(p) -> Optional[float]:
    xs = [e for e in p["entries"] if e["feedback"] == "step" and e["z"] is not None]
    w = [e["z"] for e in xs if e["after"] == "wrong"]
    r = [e["z"] for e in xs if e["after"] == "right"]
    return statistics.mean(w) - statistics.mean(r) if w and r else None


def runs(p, mode: str) -> List[List[dict]]:
    """Rapid runs: three or more entries on one step, each within RUN_GAP_MS of the one before."""
    by_step = defaultdict(list)
    for e in p["entries"]:
        if e["feedback"] == mode and e["t"] is not None:
            by_step[(e["attempt"], e["step"])].append(e)
    out = []
    for es in by_step.values():
        es.sort(key=lambda e: e["t"])
        cur = [es[0]]
        for e in es[1:]:
            if e["t"] - cur[-1]["t"] <= RUN_GAP_MS:
                cur.append(e)
            else:
                if len(cur) >= RUN_MIN:
                    out.append(cur)
                cur = [e]
        if len(cur) >= RUN_MIN:
            out.append(cur)
    return out


def h4(p) -> Optional[float]:
    rs = [r for r in runs(p, "step") if r[-1]["right"] is not None]
    first = [e for e in p["entries"] if e["feedback"] == "step" and e["first"] and e["right"] is not None]
    if not rs or not first:
        return None
    return 100.0 * sum(r[-1]["right"] for r in rs) / len(rs) - 100.0 * sum(e["right"] for e in first) / len(first)


def h5(p) -> Optional[float]:
    first = [e for e in p["entries"] if e["first"] and e["skill"] and e["right"] is not None]
    groups: Dict[str, List[str]] = {"slow": [], "fast": []}
    for skill in {e["skill"] for e in first}:
        a = [e for e in first if e["skill"] == skill and e["half"] == 0]
        zs = [e["z"] for e in a if e["z"] is not None]
        if len(a) >= 3 and all(e["right"] for e in a) and zs:
            groups["slow" if statistics.median(zs) > 0 else "fast"].append(skill)
    slow = _err([e for e in first if e["half"] == 1 and e["skill"] in groups["slow"]])
    fast = _err([e for e in first if e["half"] == 1 and e["skill"] in groups["fast"]])
    return slow - fast if slow is not None and fast is not None else None


HYPOTHESES: List[tuple] = [
    # (id, measure, unit, function, null value; predicted direction is "greater than the null value")
    ("H0", "median latency, tables 6-9 minus 2-5 (first entries)", "ms", h0, 0.0),
    ("H1", "mean z_latency, wrong minus right first entries", "z", h1, 0.0),
    ("H1 AUC", "AUC of z_latency for wrong versus right first entries", "", h1_auc, 0.5),
    ("H2", "error rate, first entries with edits minus without", "pp", h2, 0.0),
    ("H3", "mean z_latency after wrong minus after right feedback (step mode)", "z", h3, 0.0),
    ("H4", "rapid runs ending right minus first-entry correct rate (step mode)", "pp", h4, 0.0),
    ("H5", "second-half error rate, slow-correct minus fast-correct sub-skills", "pp", h5, 0.0),
]


# ---- across participants -----------------------------------------------------------------------------------

def bootstrap(xs: Sequence[float], seed: int = BOOT_SEED, n: int = BOOT_N) -> tuple:
    rng = random.Random(seed)
    means = sorted(statistics.mean(rng.choices(xs, k=len(xs))) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def analyse(participants: Dict[str, List[dict]]) -> Dict[str, Any]:
    prepared = {a: prepare(es) for a, es in sorted(participants.items())}
    out = {"n": len(prepared), "rows": [], "runs": {}}
    for hid, measure, unit, fn, null in HYPOTHESES:
        effects = {a: fn(p) for a, p in prepared.items()}
        xs = [v for v in effects.values() if v is not None]
        row = {"id": hid, "measure": measure, "unit": unit, "n": len(xs), "null": null,
               "effect": _mean(xs), "ci": bootstrap(xs) if len(xs) >= 2 else None,
               "direction": sum(v > null for v in xs)}
        row["found"] = row["ci"] is not None and row["ci"][0] > null
        out["rows"].append(row)
    for mode in ("step", "end"):
        out["runs"][mode] = sum(len(runs(p, mode)) for p in prepared.values())
    h0row = out["rows"][0]
    out["h0_appeared"] = h0row["found"]
    return out


def render(res: Dict[str, Any], title: str) -> str:
    fmt = lambda v: "–" if v is None else f"{v:+.2f}" if abs(v) < 10 else f"{v:+.0f}"  # noqa: E731
    lines = [f"## {title}", "",
             f"{res['n']} participants. **Exploratory**: with this few people no result is a finding; every "
             "comparison is within a participant, the interval is a 95% bootstrap over participants, and "
             "\"direction\" counts participants whose own effect is in the predicted direction.", "",
             "| hypothesis | measure | n | effect | 95% CI | direction | interval excludes the null |",
             "|---|---|---|---|---|---|---|"]
    for r in res["rows"]:
        ci = "–" if r["ci"] is None else f"{fmt(r['ci'][0])} to {fmt(r['ci'][1])}"
        unit = f" {r['unit']}" if r["unit"] and r["effect"] is not None else ""
        lines.append(f"| {r['id']} | {r['measure']} | {r['n']} | {fmt(r['effect'])}{unit} | {ci} | "
                     f"{r['direction']} of {r['n']} | {'yes' if r['found'] else 'no'} |")
    lines += ["", f"Rapid runs (3+ entries on one step, each within {RUN_GAP_MS} ms): {res['runs']['step']} in "
              f"step-feedback attempts, {res['runs']['end']} in end-feedback attempts.",
              "H0 (positive control) " + ("appeared: timing results H1, H3 and H5 may be interpreted."
                                          if res["h0_appeared"] else
                                          "did **not** appear: timing results H1, H3 and H5 are not interpreted."),
              "H6 is scored in Experiment 5b."]
    return "\n".join(lines) + "\n"


# ---- inputs ------------------------------------------------------------------------------------------------

def from_conn(conn) -> Dict[str, List[dict]]:
    out: Dict[str, List[dict]] = defaultdict(list)
    for r in rows(conn, ENTRIES):
        out[r["alias"]].append(r)
    return out


def from_stores(directory: Path) -> Dict[str, List[dict]]:
    out: Dict[str, List[dict]] = {}
    for path in sorted(Path(directory).glob("*.rl")):
        with open_store(str(path), read_only=True) as c:
            for alias, es in from_conn(c).items():
                if alias in out:
                    raise SystemExit(f"participant {alias} appears in two stores")
                out[alias] = es
    return out


def synthetic(planted: bool, n: int = 8, seed: int = 0) -> Dict[str, List[dict]]:
    from .behaviour_synth import participant
    out: Dict[str, List[dict]] = {}
    for k in range(1, n + 1):
        with open_store(":memory:") as c:
            import_events(c, participant(k, planted, seed))
            out.update(from_conn(c))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m eval.behaviour", description=__doc__.splitlines()[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--stores", type=Path, help="directory of student stores, one per participant")
    src.add_argument("--synthetic", choices=["planted", "null", "both"])
    ap.add_argument("--participants", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--replications", type=int, default=1)
    ap.add_argument("--out", type=Path, help=f"output file (default with --stores: {RESULTS.relative_to(ROOT)})")
    a = ap.parse_args(argv)
    if a.stores:
        res = analyse(from_stores(a.stores))
        text = "# Behaviour analysis (pilot)\n\n" + render(res, f"Participants in {a.stores}")
        out = a.out or RESULTS
        out.write_bytes(text.encode("utf-8"))
        print(text + f"\nwrote {out}")
        return 0
    worlds = ["planted", "null"] if a.synthetic == "both" else [a.synthetic]
    for world in worlds:
        if a.replications == 1:
            res = analyse(synthetic(world == "planted", a.participants, a.seed))
            print(render(res, f"Synthetic participants, effects {'planted' if world == 'planted' else 'not planted'} "
                              f"(seed {a.seed})"))
            continue
        found: Dict[str, int] = defaultdict(int)
        for r in range(a.replications):
            for row in analyse(synthetic(world == "planted", a.participants, a.seed + r))["rows"]:
                found[row["id"]] += row["found"]
        print(f"## {world}: interval excludes the null in how many of {a.replications} replications "
              f"({a.participants} participants each)\n")
        print("| hypothesis | found |\n|---|---|")
        for hid, *_ in HYPOTHESES:
            print(f"| {hid} | {found[hid]} of {a.replications} |")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
