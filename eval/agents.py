"""Agent comparison: problems needed until the diagnosis is correct and stable.

Each policy runs on each simulated gap student (same students, same first
problem, same seeds: a given problem draws the same simulated behaviour under
every policy) for a fixed budget, in its own in-memory store. "Stable" = the
root-cause top-1 is a true gap on 3 consecutive problems; the metric is the
problem count at which that run of 3 starts. Censored runs (never stable within
the budget) are counted as failures and reported.

LLM agents run only with --live (needs a key; each decision is recorded under
data/recorded/eval-<split>/) or with --recorded when such recordings exist.
"""

from __future__ import annotations

import os
import statistics
import time
from pathlib import Path
from typing import Any, Dict, List

from stepwise.agent.llm import RECORDED, Recorder, RecordedAgent
from stepwise.agent.policies import BaselineRulesPolicy, FixedSequencePolicy, GraphRulesPolicy, RandomPolicy
from stepwise.agent.session import problems_to_stable, run_session
from stepwise.graph.store import open_store
from stepwise.synth.generator import GAP_ARCHETYPES, load_truths

BUDGET = 24
N_STABLE = 3


def _policies(split: str, alias: str, recorded: bool, live: bool):
    pols = [GraphRulesPolicy(), BaselineRulesPolicy(), RandomPolicy(seed=alias), FixedSequencePolicy()]
    rec_dir = RECORDED / f"eval-{split}"
    for kind in ("graph", "baseline"):
        path = rec_dir / f"llm-{kind}" / f"{alias}.jsonl"
        if live:
            from stepwise.agent.llm import LLMAgent
            a = LLMAgent(kind)
            pols.append((a, Recorder(path, a.label)))
        elif recorded and path.exists():
            pols.append(RecordedAgent(path, kind, f"llm-{kind}"))
    return pols


def run_agents(split: str, recorded: bool = False, live: bool = False, budget: int = BUDGET) -> Dict[str, Any]:
    truths = [t for t in load_truths(split) if t.archetype in GAP_ARCHETYPES]
    t0 = time.time()
    runs: Dict[str, List[Dict[str, Any]]] = {}
    labels: Dict[str, str] = {}
    for truth in truths:
        for p in _policies(split, truth.alias, recorded, live):
            recorder = None
            if isinstance(p, tuple):
                p, recorder = p
            with open_store(":memory:") as conn:
                res = run_session(conn, truth, p, budget=budget, recorder=recorder)
            labels[p.name] = res.label
            runs.setdefault(p.name, []).append({
                "alias": truth.alias, "archetype": truth.archetype, "gaps": truth.gaps,
                "stable_at": problems_to_stable(res, N_STABLE), "rejections": res.rejections,
                "fallbacks": res.fallbacks, "final_top": res.steps[-1].top,
                "switched": sum(1 for s in res.steps[1:] if not s.problem.startswith("long_division")),
                "trace": [(s.problem, s.target_skill) for s in res.steps],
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
        })
    order = ["graph-rules", "llm-graph", "baseline-rules", "llm-baseline", "random", "fixed-sequence"]
    table.sort(key=lambda r: order.index(r["policy"]) if r["policy"] in order else 99)
    md = render(split, table, budget, len(truths), round(time.time() - t0, 1), recorded, live)
    return {"table": table, "runs": runs, "markdown": md}


def render(split, table, budget, n, secs, recorded, live) -> str:
    lines = [
        f"## Agents, split `{split}` ({n} gap students, budget {budget} problems, stable = top-1 correct on {N_STABLE} in a row)",
        "",
        f"Command: `python -m eval.run --split {split} --agents{' --recorded' if recorded else ''}{' --live' if live else ''}` ({secs}s).",
        "Median counts a run that never stabilises as budget + 1.",
        "",
        "| policy | what it is | stable within budget | median problems to stable | mean when found | final top-1 correct | validator rejections | share of problems not long division |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in table:
        lines.append(f"| {r['policy']} | {r['label']} | {r['stable']} | {r['median']} | {r['mean_found'] if r['mean_found'] is not None else '–'} "
                     f"| {r['final_correct']}/{r['n']} | {r['rejections']} | {r['non_division']:.0%} |")
    if not any(r["policy"].startswith("llm-") for r in table):
        lines += ["", "LLM agents: no recorded LLM runs for this split yet; run with `--live` and an API key to record them."]
    return "\n".join(lines)
