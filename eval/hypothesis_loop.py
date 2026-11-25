"""Run the hypothesis loop (Experiment 5a) on one simulated dev student and save the store.

    python -m eval.hypothesis_loop --alias dev-18 --budget 12 --store loop.rl
    python -m stepwise query hypothesis_audit --store loop.rl

The policy is the deterministic HypothesisRulesPolicy (no language model, no key). Every probe becomes a Hypothesis
node whose outcome is set by the fixed rule in src/stepwise/agent/hypotheses.py. Dev split only.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from stepwise.agent.policies import HypothesisRulesPolicy
from stepwise.agent.session import run_session
from stepwise.graph.store import open_store
from stepwise.synth.generator import load_truths


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m eval.hypothesis_loop")
    ap.add_argument("--alias", default="dev-18")
    ap.add_argument("--budget", type=int, default=12)
    ap.add_argument("--store", required=True, help="new store file to write (must not exist)")
    a = ap.parse_args(argv)
    if Path(a.store).exists():
        print(f"{a.store} exists; give a new path", file=sys.stderr)
        return 2
    truth = next((t for t in load_truths("dev") if t.alias == a.alias), None)
    if truth is None:
        print(f"no dev student {a.alias}", file=sys.stderr)
        return 2
    with open_store(a.store) as conn:
        r = run_session(conn, truth, HypothesisRulesPolicy(), budget=a.budget)
    counts = Counter(h["outcome"] for h in r.hypotheses)
    print(f"{a.alias} (gaps: {', '.join(truth.gaps) or 'none'}): {a.budget} problems, {len(r.hypotheses)} probes; "
          + ", ".join(f"{k} {counts[k]}" for k in ("confirmed", "refuted", "inconclusive")))
    for h in r.hypotheses:
        print(f"  {h['hypothesis']}: {h['skill']} -> {h['outcome']} ({h['right']} of {h['opportunities']} first entries "
              f"right, {h['matching_errors']} matching errors)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
