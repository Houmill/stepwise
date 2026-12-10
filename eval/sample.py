"""Experiment 6: a small recorded sample of the language-model agents (docs/briefs/STEPWISE_EXPERIMENTS_PROMPT.md section 4).

    python -m eval.sample --live --students dev-18      # first live run; then STOP for the author's approval
    python -m eval.sample --live                        # the rest of the sample, after approval
    python -m eval.sample --recorded                    # replay: no key, no network

The graph agent and the final-answers agent get the same prompt and model and differ only in tools. Each runs
24 problems on a simulated dev student, as in the evaluation; every decision, with the token usage of every
response, is written to data/recorded/sample/<model>/llm-<kind>/<alias>.jsonl. The rule-based graph policy is run
alongside for comparison. Six students are an illustration, not a measurement: no table row, no medians.

Rails: a live run refuses to overwrite a recording; until dev-18 is recorded, only dev-18 may run live; before each
live student the spending recorded so far is compared with --limit (default 30 US dollars). Printed totals are
recomputed from the recordings and checked against what the responses reported.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from stepwise.agent.cost import fmt, load_prices, recorded_usages, totals
from stepwise.agent.llm import RECORDED, CostLimit, LLMAgent, Recorder, RecordedAgent
from stepwise.agent.policies import GraphRulesPolicy
from stepwise.agent.session import RunResult, problems_to_stable, run_session
from stepwise.graph.store import open_store
from stepwise.synth.generator import load_truths

BUDGET = 24
SAMPLE = [  # (alias, why it is in the sample); where the brief named no alias, the first of the archetype by alias
    ("dev-18", "single gap (sub_regroup); the demo recording"),
    ("dev-28", "single gap (mult_facts_high); the student the rule policy lost"),
    ("dev-08", "two gaps; first two-gap student in alias order"),
    ("dev-06", "careless, no gap"),
    ("dev-05", "clean; first clean student in alias order"),
    ("dev-09", "thin data"),
]
KINDS = ("graph", "baseline")
OUT = RECORDED / "sample"


def rec_path(model: str, alias: str, kind: str, root: Path = OUT) -> Path:
    return root / model / f"llm-{kind}" / f"{alias}.jsonl"


def spent(model: str, root: Path = OUT) -> Dict[str, Any]:
    us: List[Dict[str, Any]] = []
    for p in sorted((root / model).glob("llm-*/*.jsonl")):
        us += recorded_usages(p)
    return totals(us)


def describe(r: RunResult, gaps: List[str]) -> str:
    # the skill a proposal targeted; the final-answers agent names none, so its procedure is shown in brackets
    targets = [s.target_skill or f"[{s.problem.split(':')[0]}]" for s in r.steps[1:]]
    runs, prev = [], None
    for t in targets:  # compress repeats: sub_regroup x5
        if t == prev:
            runs[-1][1] += 1
        else:
            runs.append([t, 1])
        prev = t
    seq = ", ".join(f"{t} x{n}" if n > 1 else t for t, n in runs)
    stable = problems_to_stable(r) if gaps else None
    final = r.steps[-1].top[:1] if r.steps else []
    return (f"targets: {seq}\n      rejections {r.rejections}, session fallbacks {r.fallbacks}; final top: "
            f"{final[0] if final else 'none'}" + (f"; top-1 right and stable from problem {stable}" if gaps else ""))


def run_student(alias: str, mode: str, model: str, budget: int = BUDGET, root: Path = OUT,
                client: Any = None, limit: Optional[float] = None) -> Dict[str, Any]:
    truth = next(t for t in load_truths("dev") if t.alias == alias)
    out: Dict[str, Any] = {"alias": alias, "gaps": truth.gaps, "agents": {}}
    for kind in KINDS:
        path = rec_path(model, alias, kind, root)
        recorder = None
        if mode == "live":
            agent = LLMAgent(kind, model=model, client=client, stop_at_usd=limit,
                             spent_before_usd=spent(model, root)["cost_usd"])
            recorder = Recorder(path, agent.label)
        else:
            agent = RecordedAgent(path, kind, f"llm-{kind}")
        with open_store(":memory:") as conn:
            r = run_session(conn, truth, agent, budget=budget, recorder=recorder)
        t = totals(recorded_usages(path))
        key = os.environ.get("ANTHROPIC_API_KEY")
        if mode == "live" and key and key in path.read_text(encoding="utf-8"):
            path.unlink()
            raise RuntimeError(f"the API key appeared in {path}; the file was deleted. Revoke the key.")
        if mode == "live":
            reported = totals(agent.usage_log)
            if reported != t:
                raise RuntimeError(f"token accounting mismatch for {path}: {reported} vs {t}")
        agent_fallbacks = sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
                              and ('"turn_cap": true' in line or '"refusal": true' in line))
        out["agents"][kind] = {"result": r, "totals": t, "agent_fallbacks": agent_fallbacks,
                               "diverged": getattr(agent, "diverged", 0), "label": agent.label}
    with open_store(":memory:") as conn:
        out["rules"] = run_session(conn, truth, GraphRulesPolicy(), budget=budget)
    return out


def report(o: Dict[str, Any]) -> str:
    lines = [f"{o['alias']} (gaps: {', '.join(o['gaps']) or 'none'})"]
    for kind in KINDS:
        a = o["agents"][kind]
        lines.append(f"  {a['label']}")
        lines.append(f"      {describe(a['result'], o['gaps'])}")
        lines.append(f"      model-turn fallbacks {a['agent_fallbacks']}; replay divergences {a['diverged']}")
        lines.append(f"      {fmt(a['totals'])}")
    g = [s.target_skill for s in o["agents"]["graph"]["result"].steps[1:]]
    rr = [s.target_skill for s in o["rules"].steps[1:]]
    same = sum(x == y for x, y in zip(g, rr))
    lines.append(f"  rule-based graph policy: {describe(o['rules'], o['gaps'])}")
    lines.append(f"  graph agent and rule policy targeted the same skill on {same} of {len(rr)} problems")
    return "\n".join(lines)


def compare(model_a: str, model_b: str, root: Path = OUT) -> List[str]:
    """Per student and agent: on how many accepted problems the two models' recordings chose the same target
    (graph agent: the skill; final-answers agent: the procedure). Read from the recordings; no model call."""
    import json
    lines = [f"Same choice, {model_a} vs {model_b} (accepted proposals, problem by problem):"]
    for alias, _ in SAMPLE:
        parts = []
        for kind in KINDS:
            pa, pb = rec_path(model_a, alias, kind, root), rec_path(model_b, alias, kind, root)
            if not (pa.exists() and pb.exists()):
                continue
            def chosen(p):
                recs = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
                last = {}
                for r in recs:  # the last attempt of each problem is the one the session used (or its fallback)
                    last[r["step"]] = r["target_skill"] if kind == "graph" else r["procedure"]
                return [last[k] for k in sorted(last)]
            ca, cb = chosen(pa), chosen(pb)
            parts.append(f"{kind} {sum(x == y for x, y in zip(ca, cb))} of {min(len(ca), len(cb))}")
        if parts:
            lines.append(f"  {alias}: " + ", ".join(parts))
    return lines


def main(argv=None, client: Any = None, root: Path = OUT) -> int:
    ap = argparse.ArgumentParser(prog="python -m eval.sample")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true", help="ask the model (needs ANTHROPIC_API_KEY); records")
    mode.add_argument("--recorded", action="store_true", help="replay the recordings (no key, no network)")
    ap.add_argument("--students", nargs="*", help="aliases (default: the whole sample)")
    ap.add_argument("--model", help="model id (default $ANTHROPIC_MODEL, else claude-sonnet-5-5)")
    ap.add_argument("--limit", type=float, default=30.0, help="stop before a live student once this much is spent (USD)")
    ap.add_argument("--budget", type=int, default=BUDGET)
    ap.add_argument("--compare", metavar="MODEL", help="with --recorded: also compare choices with MODEL's recordings")
    a = ap.parse_args(argv)
    if a.live:
        from stepwise.env import load_env
        load_env()
    model = a.model or os.environ.get("ANTHROPIC_MODEL") or "claude-sonnet-5-5"
    students = a.students or [s for s, _ in SAMPLE]
    known = {s for s, _ in SAMPLE}
    if set(students) - known:
        print(f"not in the sample: {sorted(set(students) - known)}", file=sys.stderr)
        return 2
    prices = load_prices()
    print(f"Model {model}. Prices read {prices['read_on']} ({prices['unit']}); check them against the current "
          f"pricing page. Illustration on simulated dev students, not a measurement.")
    if a.live:
        existing = [s for s in students if any(rec_path(model, s, k, root).exists() for k in KINDS)]
        if existing:
            print(f"refusing to overwrite recordings for {existing}; move them away first", file=sys.stderr)
            return 2
        if not rec_path(model, "dev-18", "graph", root).exists() and students != ["dev-18"]:
            print("dev-18 runs alone first (then stop for the author's approval): --students dev-18", file=sys.stderr)
            return 2
    for alias in students:
        if a.live:
            before = spent(model, root)
            if before["cost_usd"] >= a.limit:
                print(f"STOP: ${before['cost_usd']:.2f} spent, limit ${a.limit:.2f}; continue only with approval")
                return 3
        try:
            o = run_student(alias, "live" if a.live else "recorded", model, a.budget, root, client,
                            a.limit if a.live else None)
        except CostLimit as e:  # checked before every request, not only between students
            print(f"STOP during {alias}: {e}; its recording is partial; continue only with approval")
            return 3
        print(report(o))
        print(f"  student total: {fmt(_sum(o))}")
        print(f"  cumulative (all recordings for {model}): {fmt(spent(model, root))}")
    if a.recorded and a.compare:
        print("\n".join(compare(model, a.compare, root)))
    if a.live:
        done = [s for s, _ in SAMPLE if rec_path(model, s, "graph", root).exists()]
        left = [s for s, _ in SAMPLE if s not in done]
        cum = spent(model, root)
        if left:
            per = cum["cost_usd"] / len(done)
            print(f"Extrapolation: {len(left)} students left ({', '.join(left)}) at ${per:.2f} each "
                  f"(the mean so far) = about ${per * len(left):.2f} more, ${cum['cost_usd'] + per * len(left):.2f} "
                  f"in all. Students differ, so this is a rough guide.")
    return 0


def _sum(o: Dict[str, Any]) -> Dict[str, Any]:
    ts = [o["agents"][k]["totals"] for k in KINDS]
    out = {k: sum(t[k] for t in ts) for k in ts[0] if k != "cost_usd"}
    out["cost_usd"] = round(sum(t["cost_usd"] for t in ts), 6)
    return out


if __name__ == "__main__":
    raise SystemExit(main())
