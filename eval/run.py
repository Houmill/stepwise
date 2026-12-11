"""Evaluation harness: python -m eval.run --split dev|test|test2|final|classroom [--policies] [--recorded]

Diagnosis: every synthetic student's session is imported into a fresh in-memory
store, then diagnosed; results are compared with the truth files (which never
enter a store). Next-problem policies (and the optional language-model agent): see eval/agents.py.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from stepwise.diagnosis import diagnose
from stepwise.graph.importer import import_events, read_events
from stepwise.graph.store import open_store, rows
from stepwise.rules.mastery import load_config
from stepwise.synth.generator import GAP_ARCHETYPES, NO_GAP_ARCHETYPES, SYNTH_DIR, load_truths
from stepwise.synth.variants import SPLITS

from .ablations import baseline_a_thresholded, no_paths
from .baselines import baseline_a, baseline_b

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "eval" / "results.md"
ARCH_ORDER = ["single_gap", "two_gaps", "late_gap", "careless", "clean", "slow", "thin"]


def judge_names(names: List[str], truth) -> Dict[str, Any]:
    gaps = set(truth.gaps)
    if truth.archetype in GAP_ARCHETYPES:
        return {"top1": bool(names[:1]) and names[0] in gaps, "top2": any(n in gaps for n in names[:2])}
    if truth.archetype in NO_GAP_ARCHETYPES:
        return {"fp": bool(names)}
    return {"abstain": not names}


def eval_student(truth, synth_dir: Path, inject_seed: Optional[int] = None,
                 keep_mastery: bool = False) -> Dict[str, Any]:
    events = read_events(Path(synth_dir) / truth.split / f"{truth.alias}.jsonl")
    if inject_seed is not None:  # Experiment 4: random behaviour events, existing fields untouched
        from .inject_behaviour import inject
        events = inject(events, inject_seed)
    mastery = None
    with open_store(":memory:") as conn:
        import_events(conn, events)
        if keep_mastery:
            mastery = rows(conn, "MATCH (:Student {alias: $a})-[:HAS]->(m:Mastery)-[:OF]->(k:Skill) "
                                 "RETURN k.id AS skill, m.seq AS seq, m.status AS status, m.as_of AS as_of, "
                                 "m.first_entry_accuracy AS acc, m.opportunities AS opp, m.current AS current "
                                 "ORDER BY skill, seq", {"a": truth.alias})
        d = diagnose(conn, truth.alias)
        a = baseline_a(conn, truth.alias)
        b = baseline_b(conn, truth.alias)
        np_ = no_paths(conn, truth.alias)
        at = baseline_a_thresholded(conn, truth.alias)
        err = rows(conn, """
            MATCH (:Student {alias: $alias})-[:MADE]->(:Attempt)-[:HAS_STEP]->(:Step)-[:HAS_ENTRY]->(e:Entry {correct_given_prior: false})
            OPTIONAL MATCH (e)-[:SHOWS]->(t:ErrorType)
            RETURN count(e) AS wrong, sum(CASE WHEN t.id = 'E_UNCLASSIFIED' THEN 1 ELSE 0 END) AS uncl
        """, {"alias": truth.alias})[0]
    return {
        "alias": truth.alias, "archetype": truth.archetype, "gaps": truth.gaps,
        "graph": d.top, "graph_judged": judge_names(d.top, truth),
        "not_enough_evidence": [c.skill for c in d.not_enough_evidence],
        "A": a, "A_judged": judge_names(a, truth),
        "B": b, "B_judged": judge_names(b, truth),
        "NP": np_, "NP_judged": judge_names(np_, truth),
        "At": at, "At_judged": judge_names(at, truth),
        "wrong": err["wrong"], "unclassified": err["uncl"],
        **({"mastery": mastery} if keep_mastery else {}),
    }


def rate(xs: List[bool]) -> str:
    return "–" if not xs else f"{sum(xs) / len(xs):.0%} ({sum(xs)}/{len(xs)})"


def summarise(results: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in results:
        groups[r["archetype"]].append(r)
    table = []
    for arch in ARCH_ORDER + ["overall"]:
        rs = results if arch == "overall" else groups.get(arch, [])
        if not rs:
            continue
        row = {"archetype": arch, "n": str(len(rs))}
        for m in METHODS:
            j = [r[f"{m}_judged"] for r in rs]
            row[f"{m}_top1"] = rate([x["top1"] for x in j if "top1" in x])
            row[f"{m}_top2"] = rate([x["top2"] for x in j if "top2" in x])
            row[f"{m}_fp"] = rate([x["fp"] for x in j if "fp" in x])
            row[f"{m}_abstain"] = rate([x["abstain"] for x in j if "abstain" in x])
        wrong = sum(r["wrong"] for r in rs)
        uncl = sum(r["unclassified"] for r in rs)
        row["unclassified"] = "–" if not wrong else f"{uncl / wrong:.1%} ({uncl}/{wrong})"
        table.append(row)
    return table


METHODS = ("graph", "NP", "At", "A", "B")
METHOD_LABELS = {
    "graph": "graph: `root_cause` (statuses + REQUIRES paths)",
    "NP": "no-paths ablation: same statuses, weakest struggling sub-skill, no REQUIRES",
    "At": "Baseline A thresholded: all-time step accuracy, >= 6 first entries and <= 60%",
    "A": "Baseline A: names any skill below mastered (85%), no evidence minimum",
    "B": "Baseline B: final answers only",
}


def render_comparison(table: List[Dict[str, str]]) -> str:
    """Overall top-1 / top-2 / FP / abstain for every method, the graph first (review item C1)."""
    overall = next(r for r in table if r["archetype"] == "overall")
    lines = ["| method | top-1 (gap students) | top-2 | FP (no-gap students) | abstain (thin data) |", "|---|---|---|---|---|"]
    for m in METHODS:
        lines.append(f"| {METHOD_LABELS[m]} | {overall[f'{m}_top1']} | {overall[f'{m}_top2']} | "
                     f"{overall[f'{m}_fp']} | {overall[f'{m}_abstain']} |")
    return "\n".join(lines)


def disagreements(results: List[Dict[str, Any]], a: str = "graph", b: str = "NP") -> List[str]:
    """Students where two methods name a different first or second skill."""
    return [f"- `{r['alias']}` ({r['archetype']}, truth {r['gaps'] or 'none'}): {a} {r[a][:2] or 'nothing'}, "
            f"{b} {r[b][:2] or 'nothing'}" for r in results if r[a][:2] != r[b][:2]]


def wilson(k: int, n: int, z: float = 1.96) -> str:
    """k of n as a percentage with its 95% Wilson score interval (review item C4)."""
    if not n:
        return "–"
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return f"{p:.0%} ({k}/{n}; 95% CI {max(0.0, centre - half):.0%}–{min(1.0, centre + half):.0%})"


def gap_place(gaps: List[str]) -> str:
    """Where a student's planted gaps sit: sub-skills of the fraction procedures, of the original three, or both."""
    frac = [g.startswith("frac_") for g in gaps]
    return "fraction" if all(frac) else "original" if not any(frac) else "both"


def render_intervals(results: List[Dict[str, Any]]) -> str:
    """Headline rates with 95% Wilson intervals, and top-1 by where the gap sits (review item C4)."""
    lines = ["| method | top-1 (gap students) | FP (no-gap students) | abstain (thin data) |", "|---|---|---|---|"]
    for m in METHODS:
        j = [r[f"{m}_judged"] for r in results]
        cell = lambda key: wilson(sum(x[key] for x in j if key in x), sum(1 for x in j if key in x))  # noqa: E731
        lines.append(f"| {METHOD_LABELS[m]} | {cell('top1')} | {cell('fp')} | {cell('abstain')} |")
    gap = [r for r in results if r["archetype"] in GAP_ARCHETYPES]
    places = [p for p in ("original", "fraction", "both") if any(gap_place(r["gaps"]) == p for r in gap)]
    lines += ["", "Top-1 by where the planted gap sits (gap students):", "",
              "| method | " + " | ".join(f"{p} sub-skills" if p != "both" else "both kinds" for p in places) + " |",
              "|---|" + "---|" * len(places)]
    for m in METHODS:
        cells = []
        for p in places:
            rs = [r for r in gap if gap_place(r["gaps"]) == p]
            cells.append(wilson(sum(r[f"{m}_judged"]["top1"] for r in rs), len(rs)))
        lines.append(f"| {METHOD_LABELS[m]} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def render_table(table: List[Dict[str, str]]) -> str:
    cols = [("archetype", "archetype"), ("n", "n"),
            ("graph_top1", "graph top-1"), ("graph_top2", "graph top-2"), ("graph_fp", "graph FP"), ("graph_abstain", "graph abstain"),
            ("A_top1", "A top-1"), ("A_top2", "A top-2"), ("A_fp", "A FP"), ("A_abstain", "A abstain"),
            ("B_top1", "B top-1"), ("B_fp", "B FP"), ("B_abstain", "B abstain"),
            ("unclassified", "unclassified")]
    lines = ["| " + " | ".join(h for _, h in cols) + " |", "|" + "---|" * len(cols)]
    for row in table:
        lines.append("| " + " | ".join(row.get(k, "–") for k, _ in cols) + " |")
    return "\n".join(lines)


def failures(results: List[Dict[str, Any]]) -> List[str]:
    out = []
    for r in results:
        j = r["graph_judged"]
        bad = ("top1" in j and not j["top1"]) or j.get("fp") or ("abstain" in j and not j["abstain"])
        if bad:
            out.append(f"- `{r['alias']}` ({r['archetype']}): truth gaps {r['gaps'] or 'none'}; graph named "
                       f"{r['graph'][:3] or 'nothing'}; not enough evidence on {r['not_enough_evidence'] or 'nothing'}")
    return out


def run_diagnosis(split: str, synth_dir: Path = SYNTH_DIR, inject_seed: Optional[int] = None,
                  keep_mastery: bool = False) -> Dict[str, Any]:
    truths = load_truths(split)
    if not truths:
        raise SystemExit(f"no truth files for split '{split}'. Run: make data (regenerates the held-out splits and "
                         "checks them against data/MANIFEST.sha256)")
    if len(truths) != SPLITS[split][2]:
        raise SystemExit(f"split '{split}' has {len(truths)} of its {SPLITS[split][2]} students (only samples are "
                         "committed). Run: make data")
    t0 = time.time()
    results = [eval_student(t, synth_dir, inject_seed, keep_mastery) for t in truths]
    table = summarise(results)
    return {"split": split, "seed": SPLITS[split][1], "results": results, "table": table,
            "seconds": round(time.time() - t0, 1)}


def read_sections(path: Path = RESULTS) -> Dict[str, str]:
    sections: Dict[str, str] = {}
    if path.exists():
        cur = None
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("<!-- section:"):
                cur = line.split(":", 1)[1].strip(" ->")
                sections[cur] = ""
            elif cur:
                sections[cur] += line + "\n"
    return sections


def write_section(key: str, body: str, path: Path = RESULTS) -> None:
    """Replace (or add) one section of eval/results.md, keeping the others."""
    sections = read_sections(path)
    sections[key] = body.rstrip("\n") + "\n"
    _write_sections(sections, path)


def diagnosis_section(split: str, diag: Dict[str, Any]) -> str:
    cfg = load_config()
    body = [
            f"## Diagnosis, split `{split}` (seed {diag['seed']}, rules {cfg['rules_version']})",
            "",
            f"Command: `python -m eval.run --split {split}`. Students are synthetic; see the README.",
            "",
            "graph = `root_cause` on the Relate store (prerequisite paths + evidence). "
            "A = lowest step accuracy, ignoring prerequisites. B = final answers only. "
            "top-1/top-2 on gap archetypes; FP = a cause named for a student with no gap; "
            "abstain = nothing named for a thin-data student; unclassified = share of wrong entries left `E_UNCLASSIFIED`.",
            "",
            render_table(diag["table"]),
            "",
            "What the prerequisite path adds (review item C1; definitions in docs/IMPROVEMENT_LOG.md):",
            "",
            render_comparison(diag["table"]),
            "",
            "The same rates with 95% Wilson score intervals:",
            "",
            render_intervals(diag["results"]),
            "",
            "Students where the graph and the no-paths ablation name different skills (first two):",
            "",
        ] + (disagreements(diag["results"]) or ["- none"]) + [
            "",
            "Failures of the graph diagnosis:",
            "",
        ] + (failures(diag["results"]) or ["- none"])
    return "\n".join(body) + "\n"


def write_results(split: str, diag: Dict[str, Any], agents: Dict[str, Any] = None, path: Path = RESULTS) -> None:
    sections = read_sections(path)
    if diag:
        sections[f"diagnosis-{split}"] = diagnosis_section(split, diag)
    if agents:
        sections[f"agents-{split}"] = agents["markdown"] + "\n"
    _write_sections(sections, path)


def _write_sections(sections: Dict[str, str], path: Path) -> None:
    order = [k for k in ("diagnosis-final", "silos-final", "agents-final", "diagnosis-dev", "silos-dev", "agents-dev", "diagnosis-test", "agents-test", "diagnosis-test2", "agents-test2", "diagnosis-classroom", "agents-classroom") if k in sections]
    order += [k for k in sections if k not in order]
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    head = old.split("<!-- section:", 1)[0].rstrip("\n") if "<!-- section:" in old else ""
    # Keep the hand-written notes above the first section; only the sections are regenerated.
    text = (head.split("\n") if head else ["# Evaluation results", "",
            "Generated by `eval/run.py`. Each section is rewritten when its command is rerun."]) + [""]
    for k in order:
        text.append(f"<!-- section: {k} -->")
        text.append(sections[k].rstrip("\n"))
        text.append("")
    path.write_text("\n".join(text), encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m eval.run")
    ap.add_argument("--split", default="dev", choices=["dev", "test", "test2", "final", "classroom", "final2"])
    ap.add_argument("--policies", "--agents", dest="agents", action="store_true",
                    help="also compare the next-problem policies (--agents is the old name)")
    ap.add_argument("--recorded", action="store_true", help="also replay the recorded language-model agent decisions (no API key)")
    ap.add_argument("--no-diagnosis", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--inject-behaviour", type=int, metavar="SEED",
                    help="Experiment 4: inject random behaviour events into every session, then check that the "
                         "diagnosis section is identical to eval/results.md (writes nothing; exit 1 if not)")
    args = ap.parse_args(argv)
    if args.inject_behaviour is not None:
        diag = run_diagnosis(args.split, inject_seed=args.inject_behaviour)
        print(f"Diagnosis on split '{args.split}' with injected behaviour (seed {args.inject_behaviour}, "
              f"{len(diag['results'])} students, {diag['seconds']}s)")
        print(render_table(diag["table"]))
        # sections are compared without trailing newlines (the file separates sections with a blank line)
        same = diagnosis_section(args.split, diag).rstrip("\n") == read_sections().get(f"diagnosis-{args.split}", "").rstrip("\n")
        print(f"\nIdentical to the diagnosis-{args.split} section of {RESULTS.relative_to(ROOT)}: {'yes' if same else 'NO'}")
        return 0 if same else 1
    diag = None
    if not args.no_diagnosis:
        diag = run_diagnosis(args.split)
        print(f"Diagnosis on split '{args.split}' (seed {diag['seed']}, {len(diag['results'])} students, {diag['seconds']}s)")
        print(render_table(diag["table"]))
        print("\nWhat the prerequisite path adds (C1):")
        print(render_comparison(diag["table"]))
        print("\nWith 95% Wilson intervals:")
        print(render_intervals(diag["results"]))
        dis = disagreements(diag["results"])
        print(f"\nGraph vs no-paths, different first two skills: {len(dis)} students")
        for x in dis:
            print(x)
        fl = failures(diag["results"])
        print(f"\nGraph diagnosis failures: {len(fl)}")
        for f in fl:
            print(f)
    agents = None
    if args.agents:
        from .agents import run_agents
        agents = run_agents(args.split, recorded=args.recorded)
        print()
        print(agents["markdown"])
    write_results(args.split, diag, agents)
    if args.json and diag:
        print(json.dumps(diag["results"], indent=1))
    print(f"\nwrote {RESULTS.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
