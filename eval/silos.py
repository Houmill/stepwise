"""Shared versus siloed evidence (review item C2; definitions logged in docs/IMPROVEMENT_LOG.md first).

    python -m eval.silos --split dev

Same problem sequences: each student's committed session, imported one attempt at a time.
- shared (the product): one store; steps of every procedure feed the same sub-skill judgements, because a
  Step EXERCISES a Skill node that all procedures share.
- siloed: one store per procedure, each holding only that procedure's attempts. The product's importer,
  mastery rules, root_cause query and diagnosis run unchanged in each silo; the siloed diagnosis merges the
  silos' causes, ranked as the product ranks them.
Truth files are read here only to score; they never enter a store.
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from typing import Any, Dict, List, Optional

from stepwise.diagnosis import diagnose
from stepwise.graph.importer import import_events, read_events
from stepwise.graph.schema import load_vocabulary
from stepwise.graph.store import open_store, rows
from stepwise.synth.generator import GAP_ARCHETYPES, NO_GAP_ARCHETYPES, SYNTH_DIR, load_truths

N_STABLE = 3
RANK = lambda c: (c.accuracy if c.accuracy is not None else 1.0, -len(c.explains), -c.depth, c.skill)  # noqa: E731


def attempts_in_order(events: List[dict]) -> List[List[dict]]:
    """The session's events split per attempt, in the order the student started them."""
    by: Dict[str, List[dict]] = {}
    seq: List[str] = []
    for e in events:
        aid = e["attempt_id"]
        if aid not in by:
            by[aid] = []
            seq.append(aid)
        by[aid].append(e)
    return [by[a] for a in seq]


def procedure_of(attempt: List[dict]) -> str:
    return next(e["problem"]["procedure"] for e in attempt if e["type"] == "attempt_start")


def status_of(conn, alias: str, skill: str) -> Optional[str]:
    r = rows(conn, "MATCH (:Student {alias: $alias})-[:HAS]->(m:Mastery {current: true})-[:OF]->(:Skill {id: $k}) "
                   "RETURN m.status AS s", {"alias": alias, "k": skill})
    return r[0]["s"] if r else None


def siloed_top(silos: Dict[str, Any], alias: str) -> List[str]:
    causes = {}
    for conn in silos.values():
        for c in diagnose(conn, alias).causes:
            if c.skill not in causes or RANK(c) < RANK(causes[c.skill]):
                causes[c.skill] = c
    return [c.skill for c in sorted(causes.values(), key=RANK)]


def first_stable(flags: List[Optional[bool]], n: int = N_STABLE) -> Optional[int]:
    for i in range(len(flags) - n + 1):
        if all(flags[i:i + n]):
            return i + 1
    return None


def run_student(truth, synth_dir: Path) -> Dict[str, Any]:
    alias, gaps = truth.alias, set(truth.gaps)
    attempts = attempts_in_order(read_events(Path(synth_dir) / truth.split / f"{alias}.jsonl"))
    out: Dict[str, Any] = {"alias": alias, "archetype": truth.archetype, "gaps": truth.gaps,
                           "n": len(attempts), "procedures": sorted({procedure_of(a) for a in attempts})}
    with ExitStack() as stack:
        shared = stack.enter_context(open_store(":memory:"))
        load_vocabulary(shared)
        silos: Dict[str, Any] = {}
        flags = {"shared": [], "siloed": []}
        known = {"shared": None, "siloed": None}
        for k, att in enumerate(attempts, 1):
            proc = procedure_of(att)
            if proc not in silos:
                silos[proc] = stack.enter_context(open_store(":memory:"))
                load_vocabulary(silos[proc])
            import_events(shared, att, vocabulary=False)
            import_events(silos[proc], att, vocabulary=False)
            tops = {"shared": diagnose(shared, alias).top, "siloed": siloed_top(silos, alias)}
            for mode in ("shared", "siloed"):
                flags[mode].append(bool(tops[mode]) and tops[mode][0] in gaps if gaps else None)
            if gaps:
                stores = {"shared": [shared], "siloed": list(silos.values())}
                for mode in ("shared", "siloed"):
                    if known[mode] is None and any(
                            status_of(c, alias, g) not in (None, "unknown") for c in stores[mode] for g in gaps):
                        known[mode] = k
        for mode in ("shared", "siloed"):
            out[mode] = {"top": tops[mode], "stable_at": first_stable(flags[mode]) if gaps else None,
                         "known_at": known[mode], "final_correct": flags[mode][-1] if gaps else None}
    return out


def judge(top: List[str], r: Dict[str, Any]) -> Dict[str, bool]:
    if r["archetype"] in GAP_ARCHETYPES:
        return {"top1": bool(top) and top[0] in r["gaps"]}
    if r["archetype"] in NO_GAP_ARCHETYPES:
        return {"fp": bool(top)}
    return {"abstain": not top}


def rate(xs: List[bool]) -> str:
    return "–" if not xs else f"{sum(xs) / len(xs):.0%} ({sum(xs)}/{len(xs)})"


def summarise(results: List[Dict[str, Any]], budget_note: str) -> str:
    gap = [r for r in results if r["archetype"] in GAP_ARCHETYPES]
    lines = [
        "| evidence | gap skill leaves unknown: found / median problems | correct and stable (3 in a row): found / median problems | final top-1 correct | top-1 (all gap students, end) | FP (no-gap, end) | abstain (thin, end) |",
        "|---|---|---|---|---|---|---|",
    ]
    for mode, label in (("shared", "shared (product): one Skill node per sub-skill"),
                        ("siloed", "siloed: evidence kept per procedure")):
        known = [r[mode]["known_at"] for r in gap if r[mode]["known_at"] is not None]
        stable = [r[mode]["stable_at"] for r in gap if r[mode]["stable_at"] is not None]
        med = lambda xs: statistics.median(xs) if xs else "–"  # noqa: E731
        j = [judge(r[mode]["top"], r) for r in results]
        lines.append(
            f"| {label} | {len(known)}/{len(gap)} / {med(known)} | {len(stable)}/{len(gap)} / {med(stable)} | "
            f"{sum(1 for r in gap if r[mode]['final_correct'])}/{len(gap)} | "
            f"{rate([x['top1'] for x in j if 'top1' in x])} | {rate([x['fp'] for x in j if 'fp' in x])} | "
            f"{rate([x['abstain'] for x in j if 'abstain' in x])} |")
    lines += ["", budget_note]
    return "\n".join(lines)


def differences(results: List[Dict[str, Any]]) -> List[str]:
    out = []
    for r in results:
        s, o = r["shared"], r["siloed"]
        if (s["top"][:1], s["stable_at"], s["known_at"]) != (o["top"][:1], o["stable_at"], o["known_at"]):
            out.append(f"- `{r['alias']}` ({r['archetype']}, truth {r['gaps'] or 'none'}, {r['n']} problems, "
                       f"{', '.join(r['procedures'])}): shared names {s['top'][:2] or 'nothing'}, known at "
                       f"{s['known_at']}, stable at {s['stable_at']}; siloed names {o['top'][:2] or 'nothing'}, "
                       f"known at {o['known_at']}, stable at {o['stable_at']}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m eval.silos")
    ap.add_argument("--split", default="dev")
    a = ap.parse_args(argv)
    truths = load_truths(a.split)
    from stepwise.synth.variants import SPLITS
    if a.split in SPLITS and len(truths) != SPLITS[a.split][2]:
        raise SystemExit(f"split '{a.split}' has {len(truths)} of its {SPLITS[a.split][2]} students. Run: make data")
    t0 = time.time()
    results = [run_student(t, SYNTH_DIR) for t in truths]
    note = (f"Split `{a.split}`, {len(results)} students ({sum(r['archetype'] in GAP_ARCHETYPES for r in results)} "
            f"with a gap), each student's committed session in its own order ({min(r['n'] for r in results)}–"
            f"{max(r['n'] for r in results)} problems). Medians are over the students where the event happened. "
            f"({time.time() - t0:.0f}s)")
    md = summarise(results, note)
    print(md)
    diff = differences(results)
    print(f"\nStudents where shared and siloed differ: {len(diff)}")
    print("\n".join(diff))
    from .run import RESULTS, ROOT, write_section
    write_section(f"silos-{a.split}", "\n".join([
        f"## Shared versus siloed evidence, split `{a.split}` (review item C2)", "",
        f"Command: `python -m eval.silos --split {a.split}`. Definitions in docs/IMPROVEMENT_LOG.md.", "",
        md, "", f"Students where shared and siloed differ ({len(diff)}):", ""] + (diff or ["- none"])))
    print(f"\nwrote {RESULTS.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
