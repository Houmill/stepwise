"""Does the per-entry check name the error pattern that was actually made?

    python -m eval.fits [--splits dev base-a ...]

For every wrong entry the simulator produced, the truth file records the bug model behind it. The importer's
``fitting_bugs`` sees only the entry (never the truth). Reported per split:

    recall          the true bug model is among the fitting ones
    unique          exactly one bug model fits, and it is the true one
    mean fits       average number of fitting bug models
    false fit       an entry made by `random` (an arbitrary value) that some pattern fits
    misconception   for entries with a fitting published misconception: share whose true bug model is one
                    matched to that misconception (precision), and of entries made by a matched bug model,
                    share where its misconception is among the fitting ones (recall)
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from stepwise.graph.importer import group_attempts, judge_attempt, misconceptions_for, read_events  # noqa: E402
from stepwise.synth.generator import SYNTH_DIR, load_truths  # noqa: E402
from stepwise.synth.variants import SPLITS, registry_for  # noqa: E402

DEFAULT = ["dev"] + [s for s in SPLITS if s.endswith("-a")]


def measure(split: str) -> dict:
    reg = registry_for(SPLITS[split][0])
    c = Counter()
    per_bug = Counter()
    for truth in load_truths(split):
        bug_of = {b["entry_id"]: b["bug"] for b in truth.bug_log}
        for raw in group_attempts(read_events(SYNTH_DIR / split / f"{truth.alias}.jsonl")):
            ja = judge_attempt(raw, reg)
            for e in ja.entries:
                bug = bug_of.get(e.id)
                if not bug or e.correct_given_prior is not False:
                    continue
                if bug == "random":
                    c["random"] += 1
                    c["false_fit"] += bool(e.fits)
                    continue
                c["n"] += 1
                c["recall"] += bug in e.fits
                c["unique"] += e.fits == [bug]
                c["fits"] += len(e.fits)
                per_bug[(bug, bug in e.fits)] += 1
                true_m = set(misconceptions_for(ja.procedure, bug))
                fit_m = {m for b in e.fits for m in misconceptions_for(ja.procedure, b)}
                if fit_m:
                    c["m_flagged"] += 1
                    c["m_right"] += bool(fit_m & true_m)
                if true_m:
                    c["m_true"] += 1
                    c["m_found"] += bool(fit_m & true_m)
    n = max(c["n"], 1)
    return {"n": c["n"], "recall": c["recall"] / n, "unique": c["unique"] / n, "mean_fits": c["fits"] / n,
            "false_fit": c["false_fit"] / max(c["random"], 1), "random": c["random"],
            "m_precision": c["m_right"] / max(c["m_flagged"], 1), "m_recall": c["m_found"] / max(c["m_true"], 1),
            "m_flagged": c["m_flagged"], "missed": sorted(((b, k) for (b, ok), k in per_bug.items() if not ok),
                                                          key=lambda x: -x[1])[:5]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m eval.fits")
    ap.add_argument("--splits", nargs="+", default=DEFAULT)
    a = ap.parse_args(argv)
    print("| split | wrong entries | recall | unique | mean fits | false fit (random) | misconception precision | misconception recall |")
    print("|---|---|---|---|---|---|---|---|")
    missed = Counter()
    for s in a.splits:
        r = measure(s)
        print(f"| {s} | {r['n']} | {r['recall']:.0%} | {r['unique']:.0%} | {r['mean_fits']:.2f} | "
              f"{r['false_fit']:.0%} of {r['random']} | {r['m_precision']:.0%} of {r['m_flagged']} | {r['m_recall']:.0%} |")
        for b, k in r["missed"]:
            missed[b] += k
    print("\nTrue bug model not among the fitting ones (all splits):", dict(missed.most_common(8)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
