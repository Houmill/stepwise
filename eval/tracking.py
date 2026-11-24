"""How well is mastery tracked? Candidate trackers on every simulator variant.

    python -m eval.tracking                      # all tuning splits (variant-a), all trackers
    python -m eval.tracking --splits base-b ...  # held-out splits: run once, at the end

Each simulated student is imported into an in-memory Relate store; the opportunities per skill come from
the same query the product uses (``collect_opportunities``). At checkpoints (after every 5th problem and
after the last) every candidate tracker judges every sub-skill with evidence, and that judgement is
compared with the simulator's true state at that moment (learning students change during the data):

    true success rate < 0.6   -> gap         >= 0.75 -> fine         in between -> not scored

    detect         share of gap judgements that say struggling
    false alarm    share of fine judgements that say struggling
    false mastery  share of gap judgements that say mastered   (the worst error: a teacher stops looking)
    coverage       share of scored judgements that are not unknown
    precision      share of struggling judgements (gap or fine) that are gaps: how far a teacher can trust a flag
    score          detect - false alarm - 2 x false mastery   (the tuning target)

Opportunities are cached per split in .cache/tracking/ (truth is never written to a store).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from stepwise.graph.importer import import_events, read_events  # noqa: E402
from stepwise.graph.store import open_store  # noqa: E402
from stepwise.procedures import default_registry  # noqa: E402
from stepwise.rules.mastery import Opportunity, collect_opportunities  # noqa: E402
from stepwise.synth.generator import SYNTH_DIR, load_truths  # noqa: E402
from stepwise.synth.variants import SPLITS, registry_for  # noqa: E402

from eval.trackers import TRACKERS  # noqa: E402

CACHE = ROOT / ".cache" / "tracking"
RESULTS = ROOT / "eval" / "tracking_results.md"
TUNING = [s for s in SPLITS if s.endswith("-a")]
GAP, FINE = 0.6, 0.75
EVERY = 5
WHOLE = {p.whole_skill for p in default_registry().values()}


def _end_times(events: List[dict]) -> List[str]:
    return [e["at"] for e in events if e["type"] == "attempt_end"]


def extract(split: str) -> List[Dict[str, Any]]:
    """Per student: opportunities per sub-skill and the checkpoints with the true p of each skill."""
    h = hashlib.sha256()
    for f in sorted((SYNTH_DIR / split).glob("*.jsonl")):
        h.update(f.name.encode() + f.read_bytes())
    path = CACHE / f"{split}-{h.hexdigest()[:12]}.json"  # a regenerated split gets a new cache file
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    reg = registry_for(SPLITS[split][0])
    out = []
    for truth in load_truths(split):
        events = read_events(SYNTH_DIR / split / f"{truth.alias}.jsonl")
        with open_store(":memory:") as c:
            import_events(c, events, reg, recompute=False)
            opps = collect_opportunities(c, truth.alias, "9999-12-31T00:00:00.000Z")
        ends = _end_times(events)
        idx = sorted({k for k in range(EVERY, len(ends) + 1, EVERY)} | {len(ends)})
        checkpoints = [{"after": k, "as_of": ends[k - 1],
                        "p": {s: round(truth.p_right(s, min(k, max(len(truth.trace) - 1, 0))), 4)
                              for s in opps if s not in WHOLE}} for k in idx if k > 0]
        out.append({"alias": truth.alias, "archetype": truth.archetype, "checkpoints": checkpoints,
                    "opps": {s: [[o.at, o.ok, list(o.errors), o.attempt] for o in v]
                             for s, v in opps.items() if s not in WHOLE}})
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out), encoding="utf-8")
    return out


def score_split(students: List[Dict[str, Any]], tracker) -> Dict[str, float]:
    n = {"gap": 0, "fine": 0, "detect": 0, "false_alarm": 0, "false_mastery": 0, "judged": 0}
    for st in students:
        opps = {s: [Opportunity(a, ok, tuple(err), (), att) for a, ok, err, att in v] for s, v in st["opps"].items()}
        for cp in st["checkpoints"]:
            for s, p in cp["p"].items():
                label = "gap" if p < GAP else ("fine" if p >= FINE else None)
                seen = [o for o in opps[s] if o.at <= cp["as_of"]]
                if label is None or not seen:
                    continue
                status = tracker(seen, cp["as_of"])
                n[label] += 1
                n["judged"] += status != "unknown"
                if label == "gap":
                    n["detect"] += status == "struggling"
                    n["false_mastery"] += status == "mastered"
                else:
                    n["false_alarm"] += status == "struggling"
    d = n["detect"] / max(n["gap"], 1)
    fa = n["false_alarm"] / max(n["fine"], 1)
    fm = n["false_mastery"] / max(n["gap"], 1)
    flags = n["detect"] + n["false_alarm"]
    return {"detect": d, "false_alarm": fa, "false_mastery": fm, "precision": n["detect"] / max(flags, 1),
            "coverage": n["judged"] / max(n["gap"] + n["fine"], 1), "score": d - fa - 2 * fm,
            "n_gap": n["gap"], "n_fine": n["fine"]}


def run(splits: List[str], trackers: Optional[Dict[str, Any]] = None) -> Dict[str, Dict[str, Dict[str, float]]]:
    trackers = trackers or TRACKERS
    data = {s: extract(s) for s in splits}
    return {name: {s: score_split(data[s], fn) for s in splits} for name, fn in trackers.items()}


def render(res: Dict[str, Dict[str, Dict[str, float]]], splits: List[str]) -> str:
    pct = lambda x: f"{100 * x:.0f}%"  # noqa: E731
    lines = ["| tracker | " + " | ".join(f"{s} score" for s in splits) + " | mean score |",
             "|---|" + "---|" * (len(splits) + 1)]
    for name, by in res.items():
        mean = sum(by[s]["score"] for s in splits) / len(splits)
        lines.append(f"| {name} | " + " | ".join(f"{by[s]['score']:+.2f}" for s in splits) + f" | **{mean:+.3f}** |")
    lines += ["", "Components (detect / false alarm / false mastery / coverage / precision):", "",
              "| tracker | " + " | ".join(splits) + " |", "|---|" + "---|" * len(splits)]
    for name, by in res.items():
        lines.append(f"| {name} | " + " | ".join(
            f"{pct(by[s]['detect'])} / {pct(by[s]['false_alarm'])} / {pct(by[s]['false_mastery'])} / {pct(by[s]['coverage'])} / {pct(by[s]['precision'])}"
            for s in splits) + " |")
    first = next(iter(res.values()))
    lines += ["", "Scored judgements per split (gap / fine): " + ", ".join(
        f"{s} {first[s]['n_gap']}/{first[s]['n_fine']}" for s in splits)]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m eval.tracking")
    ap.add_argument("--splits", nargs="+", default=TUNING)
    ap.add_argument("--only", nargs="+", help="tracker names to run (default: all)")
    a = ap.parse_args(argv)
    t0 = time.time()
    trackers = {k: v for k, v in TRACKERS.items() if not a.only or k in a.only}
    res = run(a.splits, trackers)
    print(render(res, a.splits))
    print(f"\n({time.time() - t0:.1f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
