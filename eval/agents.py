"""Next-problem policy comparison: problems needed until the diagnosis is correct and stable.

Each policy runs on each simulated gap student (same students, same first
problem, same seeds: a given problem draws the same simulated behaviour under
every policy) for a fixed budget, in its own in-memory store. "Stable" = the
root-cause top-1 is a true gap on 3 consecutive problems; the metric is the
problem count at which that run of 3 starts. Censored runs (never stable within
the budget) are counted as failures and reported.

Language-model agents are replayed with --recorded when recordings exist under
data/recorded/eval-<split>/; a replay that sees a different graph than was recorded
stops. Live runs go through eval.sample (cost limit, no overwrite, key check).
"""

from __future__ import annotations

import statistics
from pathlib import Path
from typing import Any, Dict, List

from stepwise.agent.llm import RECORDED, RecordedAgent
from stepwise.agent.policies import BaselineRulesPolicy, FixedSequencePolicy, GraphRulesPolicy, RandomPolicy
from stepwise.agent.session import problems_to_stable, run_session
from stepwise.graph.store import open_store, rows
from stepwise.synth.generator import GAP_ARCHETYPES, load_truths

BUDGET = 24
N_STABLE = 3

OPPORTUNITIES = """
MATCH (a:Attempt)-[:HAS_STEP]->(s:Step)-[:EXERCISES]->(k:Skill)
WHERE a.id <> $first AND coalesce(k.whole_procedure, false) = false
MATCH (s)-[:HAS_ENTRY]->(e:Entry {is_first: true})
WHERE e.correct_given_prior IS NOT NULL
RETURN k.id AS skill, count(e) AS n
"""


def practice_on_gap(conn, first_attempt: str, gaps) -> Dict[str, int]:
    """First-entry opportunities on the policy-chosen problems (all but the fixed first one): on a true gap
    skill, and in all (review item C5; definition in docs/IMPROVEMENT_LOG.md)."""
    counts = {r["skill"]: r["n"] for r in rows(conn, OPPORTUNITIES, {"first": first_attempt})}
    return {"gap": sum(n for k, n in counts.items() if k in gaps), "all": sum(counts.values())}


def _policies(split: str, alias: str, recorded: bool):
    """The rule policies, plus recorded language-model agents when asked. Live runs go through eval.sample,
    which has the cost limit, the overwrite refusal and the key check."""
    pols = [GraphRulesPolicy(), BaselineRulesPolicy(), RandomPolicy(seed=alias), FixedSequencePolicy()]
    for kind in ("graph", "baseline"):
        path = RECORDED / f"eval-{split}" / f"llm-{kind}" / f"{alias}.jsonl"
        if recorded and path.exists():
            pols.append(RecordedAgent(path, kind, f"llm-{kind}"))
    return pols


def run_agents(split: str, recorded: bool = False, budget: int = BUDGET) -> Dict[str, Any]:
    all_truths = load_truths(split)
    from stepwise.synth.variants import SPLITS
    if split in SPLITS and len(all_truths) != SPLITS[split][2]:
        raise SystemExit(f"split '{split}' has {len(all_truths)} of its {SPLITS[split][2]} students. Run: make data")
    truths = [t for t in all_truths if t.archetype in GAP_ARCHETYPES]
    runs: Dict[str, List[Dict[str, Any]]] = {}
    labels: Dict[str, str] = {}
    for truth in truths:
        for p in _policies(split, truth.alias, recorded):
            with open_store(":memory:") as conn:
                res = run_session(conn, truth, p, budget=budget)
                if getattr(p, "diverged", 0):
                    raise SystemExit(f"{p.path}: {p.diverged} recorded decisions were made on a different graph "
                                     "than this replay sees; the recording is stale, re-record it")
                target = practice_on_gap(conn, f"{truth.alias}-{p.name}-a001", set(truth.gaps))
            labels[p.name] = res.label
            runs.setdefault(p.name, []).append({
                "alias": truth.alias, "archetype": truth.archetype, "gaps": truth.gaps,
                "stable_at": problems_to_stable(res, N_STABLE), "rejections": res.rejections,
                "fallbacks": res.fallbacks, "final_top": res.steps[-1].top,
                "switched": sum(1 for s in res.steps[1:] if not s.problem.startswith("long_division")),
                "trace": [(s.problem, s.target_skill) for s in res.steps],
                "gap_opps": target["gap"], "all_opps": target["all"],
            })
    table = []
    for name, rs in runs.items():
        hits = [r["stable_at"] for r in rs if r["stable_at"] is not None]
        censored = [r["stable_at"] if r["stable_at"] is not None else budget + 1 for r in rs]
        table.append({
            "policy": name, "label": labels[name], "n": len(rs),
            "stable": f"{len(hits)}/{len(rs)}",
            "median": statistics.median(censored),
            "mean_found": round(statistics.mean(hits), 1) if hits else None,
            "final_correct": sum(1 for r in rs if r["final_top"][:1] and r["final_top"][0] in r["gaps"]),
            "rejections": sum(r["rejections"] for r in rs),
            "non_division": round(statistics.mean(r["switched"] for r in rs) / (budget - 1), 2),
            "fallbacks": sum(r["fallbacks"] for r in rs),
            "gap_opps": sum(r["gap_opps"] for r in rs), "all_opps": sum(r["all_opps"] for r in rs),
            "gap_share_median": statistics.median(r["gap_opps"] / r["all_opps"] if r["all_opps"] else 0.0 for r in rs),
        })
    order = ["graph-rules", "llm-graph", "baseline-rules", "llm-baseline", "random", "fixed-sequence"]
    table.sort(key=lambda r: order.index(r["policy"]) if r["policy"] in order else 99)
    md = render(split, table, budget, len(truths), recorded)
    return {"table": table, "runs": runs, "markdown": md}


def render(split, table, budget, n, recorded) -> str:
    lines = [
        f"## Next-problem policies, split `{split}` ({n} gap students, budget {budget} problems, stable = top-1 correct on {N_STABLE} in a row)",
        "",
        f"Command: `python -m eval.run --split {split} --policies{' --recorded' if recorded else ''}`.",
        "Median counts a run that never stabilises as budget + 1. Every policy is scored by the same graph diagnosis; "
        "policies differ only in which problems they choose. Practice on true gap = first-entry opportunities on a true "
        "gap skill among all first-entry opportunities on problems 2 onwards (review item C5).",
        "",
        "| policy | what it is | stable within budget | median problems to stable | mean when found | final top-1 correct | practice on true gap (pooled) | practice on true gap (median student) | validator rejections / fallbacks | share of problems not long division |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in table:
        lines.append(f"| {r['policy']} | {r['label']} | {r['stable']} | {r['median']} | {r['mean_found'] if r['mean_found'] is not None else '–'} "
                     f"| {r['final_correct']}/{r['n']} | {r['gap_opps']}/{r['all_opps']} ({r['gap_opps'] / max(r['all_opps'], 1):.0%}) "
                     f"| {r['gap_share_median']:.0%} | {r['rejections']} / {r['fallbacks']} | {r['non_division']:.0%} |")
    if not any(r["policy"].startswith("llm-") for r in table):
        lines += ["", "Language-model agent: no recorded runs for this split yet; the recorded illustration is `python -m eval.sample --recorded`."]
    return "\n".join(lines)


def learning_gain(split: str = "learning-a", budget: int = BUDGET) -> Dict[str, Any]:
    """Review item C5: change in the hidden proficiency of the true gap skills after the budget, per rule policy,
    on a `learning` simulator split (definition in docs/IMPROVEMENT_LOG.md). The simulator learns from practice by
    design, so this shows that targeting has an effect in the model, not that real children learn faster."""
    from stepwise.synth.generator import SimStudent
    from stepwise.procedures import default_registry
    truths = [t for t in load_truths(split) if t.archetype in GAP_ARCHETYPES and t.learning]
    if not truths:
        raise SystemExit(f"no learning gap students in split '{split}'. Run: make variants")
    out: Dict[str, List[float]] = {}
    for truth in truths:
        for p in _policies(split, truth.alias, recorded=False):
            sim = SimStudent(truth, default_registry())
            with open_store(":memory:") as conn:
                run_session(conn, truth, p, budget=budget, sim=sim)
            gain = statistics.mean(sim.p[g] - truth.effective[g] for g in truth.gaps)
            out.setdefault(p.name, []).append(gain)
    lines = [f"## Learning gain, split `{split}` ({len(truths)} gap students of the `learning` simulator, budget {budget})", "",
             f"Command: `python -m eval.agents --learning-gain {split}`. Gain = hidden proficiency of the true gap skills "
             "after the last problem minus at the start, averaged over a student's gaps. The simulator learns from "
             "practice by design, so this shows that targeting has an effect in the model, not that real children "
             "learn faster.", "",
             "| policy | n | median gain | mean gain | students with gain > 0.05 |", "|---|---|---|---|---|"]
    for name, gains in out.items():
        lines.append(f"| {name} | {len(gains)} | {statistics.median(gains):+.3f} | {statistics.mean(gains):+.3f} | "
                     f"{sum(1 for x in gains if x > 0.05)}/{len(gains)} |")
    return {"gains": out, "markdown": "\n".join(lines)}


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m eval.agents")
    ap.add_argument("--learning-gain", metavar="SPLIT", default="learning-a")
    a = ap.parse_args(argv)
    res = learning_gain(a.learning_gain)
    print(res["markdown"])
    from .run import RESULTS, ROOT, write_section
    write_section(f"learning-{a.learning_gain}", res["markdown"])
    print(f"\nwrote {RESULTS.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
