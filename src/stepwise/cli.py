"""python -m stepwise <command> ... (see --help)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parents[2]
STORES = ROOT / "stores"


def _parse_value(v: str):
    try:
        return json.loads(v)
    except json.JSONDecodeError:
        return v


def cmd_show_steps(a) -> int:
    from .procedures import get
    from .procedures.base import ConstraintError
    proc = get(a.procedure)
    try:
        ops = [int(x) for x in a.operands]
    except ValueError:  # e.g. "1/2": fractions are written as whole numbers too
        example = " ".join(str(x) for x in proc.generate_problem({}, seed=0).operands)
        raise ConstraintError(f"{a.procedure} takes whole numbers as operands, e.g. {example}") from None
    problem = proc.problem(ops)
    print(f"{proc.name} {problem.operands}  features: {', '.join(problem.features)}")
    if proc.experimental:
        print("  (experimental procedure: not in the evaluated splits, so no accuracy numbers back it)")
    print(f"{'#':>3}  {'kind':<16} {'skill':<18} expected")
    for s in proc.expected_steps(problem):
        print(f"{s.index:>3}  {s.kind:<16} {s.skill:<18} {s.expected}")
    return 0


def cmd_generate(a) -> int:
    from .synth.variants import SPLITS, generate_split
    if a.seed is not None:
        from .synth import generator
        truths = generator.generate_split(a.split, n=a.n, seed=a.seed)
    else:
        truths = generate_split(a.split, n=a.n)
    from collections import Counter
    print(f"generated {len(truths)} students for split '{a.split}': {dict(Counter(t.archetype for t in truths))}")
    return 0


def cmd_build_curriculum(a) -> int:
    from .curriculum.learning_commons import build_slice
    print(build_slice(Path(a.raw)))
    return 0


def _not_committed(store: str) -> None:
    if Path(store).resolve().parent == STORES.resolve():
        raise SystemExit(f"{store} is a committed example store (rebuilt by build-stores); "
                         "import into a copy or a new file instead")


def cmd_import_session(a) -> int:
    from .graph.importer import import_session_file
    from .graph.store import open_store, totals
    _not_committed(a.store)
    skipped: List[dict] = []
    with open_store(a.store) as conn:
        judged = import_session_file(conn, Path(a.file), skipped=skipped)
        t = totals(conn)
    wrong = sum(1 for j in judged for e in j.entries if e.correct_given_prior is False)
    print(f"imported {len(judged)} attempts, {sum(len(j.entries) for j in judged)} entries "
          f"({wrong} wrong given prior) into {a.store}: {t['nodes']} nodes, {t['relationships']} relationships")
    if skipped:
        ids = sorted({str(e.get("attempt_id")) for e in skipped})
        print(f"warning: skipped {len(skipped)} entries whose attempt has no attempt_start in the file "
              f"(the session was probably cleared mid-problem): {', '.join(ids)}", file=sys.stderr)
    return 0


def _single_alias(conn, alias: Optional[str]) -> str:
    from .diagnosis import student_aliases
    aliases = student_aliases(conn)
    if alias:
        if alias not in aliases:
            raise SystemExit(f"no student '{alias}' in this store (it holds: {', '.join(aliases[:10]) or 'no students'})")
        return alias
    if len(aliases) != 1:
        raise SystemExit(f"store holds {len(aliases)} students; pass --alias ({', '.join(aliases[:10])})")
    return aliases[0]


def next_problem(conn, alias: str, live: bool):
    """The next problem: (label, Decision, problem or reason), from the graph policy or the language-model agent.

    A live agent decision is recorded with a digest of what the agent saw. Without --live it is replayed
    only when the store still shows the agent the same thing; otherwise the rule-based policy decides."""
    from .agent.llm import RECORDED, LLMAgent, digest
    from .agent.policies import GraphRulesPolicy
    from .agent.tools import GraphView
    from .agent.validator import Decision, validate
    view = GraphView(conn, alias)
    rec = RECORDED / "diagnose" / f"{alias}.json"
    seen = digest(view.observation())
    r = json.loads(rec.read_text(encoding="utf-8")) if (rec.exists() and not live) else None
    if live:
        agent = LLMAgent("graph")
        d = agent.decide(view)
        rec.parent.mkdir(parents=True, exist_ok=True)
        rec.write_text(json.dumps({"label": agent.label, "observation": seen, "procedure": d.procedure,
                                   "constraints": d.constraints, "target_skill": d.target_skill,
                                   "rationale": d.rationale}, indent=1) + "\n", encoding="utf-8")
        label = agent.label
    elif r is not None and r.get("observation") == seen:
        d = Decision(r["procedure"], r["constraints"], r["target_skill"], r["rationale"], "recorded")
        label = f"{r['label']}, RECORDED decision"
    else:
        d = GraphRulesPolicy().decide(view)
        label = GraphRulesPolicy.label
        if r is not None:
            label += f"; the recorded decision in {rec.name} was made on different data, so it is not replayed"
    v = validate(conn, alias, d, seed="diagnose")
    return label, d, v


def cmd_diagnose(a) -> int:
    from .diagnosis import curriculum_notes, data_modes, diagnose, format_diagnosis, format_notes, source_sentence
    from .graph.store import open_store
    with open_store(a.store, read_only=True) as conn:
        alias = _single_alias(conn, a.alias)
        d = diagnose(conn, alias)
        source = source_sentence(data_modes(conn, alias))
        if a.json:
            print(json.dumps(d.to_dict(), indent=1, default=str))
            return 0
        print(format_diagnosis(d))
        if d.causes:
            notes = format_notes(curriculum_notes(conn, alias, d.causes[0].skill), d.causes[0].skill)
            if notes:
                print(notes)
        if not a.no_agent:
            label, dec, v = next_problem(conn, alias, a.live)
            print(f"\n  Next problem, chosen by the {label}:")
            print(f"    target {dec.target_skill}: {dec.procedure} with {json.dumps(dec.constraints, sort_keys=True)}")
            print(f"    why: {dec.rationale}")
            if v.accepted:
                print(f"    validator: accepted -> {v.problem.procedure} {list(v.problem.operands)}")
            else:
                print(f"    validator: rejected ({v.reason})")
    print(f"\n  ({source} The store was opened read-only.)")
    return 0


def cmd_query(a) -> int:
    from .graph.store import open_store, run_query
    params = {}
    for kv in a.param or []:
        k, _, v = kv.partition("=")
        params[k] = _parse_value(v)
    with open_store(a.store, read_only=True) as conn:
        out = run_query(conn, a.name, params)
    print(json.dumps(out, indent=1, default=str))
    return 0


def cmd_export_summary(a) -> int:
    from .graph.store import open_store
    from .report.summary import export_summary, write_summary
    with open_store(a.store, read_only=True) as conn:
        alias = _single_alias(conn, a.alias)
        s = export_summary(conn, alias, source=os.path.basename(a.store))
    write_summary(s, Path(a.output))
    print(f"wrote {a.output}: {len(s['mastery'])} mastery versions, {len(s['entries'])} evidence entries for {alias}")
    return 0


def cmd_import_summary(a) -> int:
    from .graph.store import counts, open_store
    from .report.summary import import_summary, read_summary
    _not_committed(a.store)
    with open_store(a.store) as conn:
        for f in a.files:
            try:
                import_summary(conn, read_summary(Path(f)))
            except ValueError as e:  # a conflict, a stale or malformed summary, or a student store
                raise SystemExit(f"{f}: not imported: {e}") from None
        c = counts(conn)
    keys = ["Student", "Mastery", "Entry", "[:BASED_ON]", "[:SUPERSEDES]"]
    print(f"{a.store}: " + ", ".join(f"{k} {c.get(k, 0)}" for k in keys))
    return 0


def cmd_teacher_report(a) -> int:
    from .graph.store import open_store
    from .report.teacher import build_report
    with open_store(a.store, read_only=True) as conn:
        html = build_report(conn, a.title)
    Path(a.output).write_text(html, encoding="utf-8")
    print(f"wrote {a.output}")
    return 0


def cmd_build_stores(a) -> int:
    """Build the committed stores: two example students and the class store."""
    import tempfile
    from .diagnosis import diagnose
    from .graph.importer import import_session_file
    from .graph.store import counts, open_store, remove_store, totals
    from .report.summary import export_summary, import_summary
    from .synth.generator import SYNTH_DIR, load_truths
    truths = load_truths(a.split)
    if not truths:
        raise SystemExit(f"no synthetic data for '{a.split}'; run: python -m stepwise generate --split {a.split}")
    STORES.mkdir(exist_ok=True)
    out = Path(a.out) if a.out else STORES

    def pick(pred, want):
        for t in truths:
            if not pred(t):
                continue
            with open_store(":memory:") as conn:
                from .graph.importer import read_events, import_events
                import_events(conn, read_events(SYNTH_DIR / a.split / f"{t.alias}.jsonl"))
                if want(diagnose(conn, t.alias)):
                    return t
        raise SystemExit("no suitable student found")

    single = pick(lambda t: t.archetype == "single_gap" and t.gaps == ["sub_regroup"],
                  lambda d: d.top[:1] == ["sub_regroup"] and "long_division" in d.causes[0].explains)
    thin = pick(lambda t: t.archetype == "thin", lambda d: not d.causes)
    summaries = []
    for name, t in (("student_single_gap.rl", single), ("student_thin_data.rl", thin)):
        path = out / name
        remove_store(str(path))
        with open_store(str(path)) as conn:
            import_session_file(conn, SYNTH_DIR / a.split / f"{t.alias}.jsonl")
            tt = totals(conn)
        print(f"{path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}: student {t.alias} "
              f"({t.archetype}), {tt['nodes']} nodes, {tt['relationships']} relationships")
    cls = out / "class.rl"
    remove_store(str(cls))
    with tempfile.TemporaryDirectory() as tmp:
        for t in truths:
            sp = Path(tmp) / f"{t.alias}.rl"
            with open_store(str(sp)) as conn:
                import_session_file(conn, SYNTH_DIR / a.split / f"{t.alias}.jsonl")
            with open_store(str(sp), read_only=True) as conn:
                summaries.append(export_summary(conn, t.alias, source=f"{t.alias}.rl"))
    with open_store(str(cls)) as conn:
        for s in summaries:
            import_summary(conn, s)
        tt = totals(conn)
        c = counts(conn)
    print(f"{cls.relative_to(ROOT) if cls.is_relative_to(ROOT) else cls}: {len(summaries)} students merged, "
          f"{tt['nodes']} nodes, {tt['relationships']} relationships "
          f"(Mastery {c.get('Mastery', 0)}, Entry {c.get('Entry', 0)})")
    return 0


def cmd_export_web_fixtures(a) -> int:
    from .webfixtures import export
    print(export(Path(a.out)))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m stepwise", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    from .procedures import procedure_list
    p = sub.add_parser("show-steps", help="print the expected steps of a problem")
    p.add_argument("procedure", help="one of: " + procedure_list()); p.add_argument("operands", nargs="+"); p.set_defaults(fn=cmd_show_steps)

    p = sub.add_parser("generate", help="generate synthetic students and truth files")
    p.add_argument("--split", default="dev", choices=sorted(__import__("stepwise.synth.variants", fromlist=["SPLITS"]).SPLITS))
    p.add_argument("--n", type=int); p.add_argument("--seed", type=int); p.set_defaults(fn=cmd_generate)

    p = sub.add_parser("build-curriculum", help="filter the Learning Commons export to data/curriculum/slice.jsonl")
    p.add_argument("--raw", default=str(ROOT / "data" / "curriculum" / "raw")); p.set_defaults(fn=cmd_build_curriculum)

    p = sub.add_parser("import-session", help="import a session JSONL into a student store")
    p.add_argument("file"); p.add_argument("--store", required=True); p.set_defaults(fn=cmd_import_session)

    p = sub.add_parser("build-stores", help="build the committed stores under stores/")
    p.add_argument("--split", default="dev"); p.add_argument("--out"); p.set_defaults(fn=cmd_build_stores)

    p = sub.add_parser("diagnose", help="print root cause, evidence and the next problem (graph policy, or the recorded language-model agent)")
    p.add_argument("--store", required=True); p.add_argument("--alias")
    p.add_argument("--recorded", action="store_true", help="replay a recorded language-model agent decision when the data match (default; no key)")
    p.add_argument("--live", action="store_true", help="ask the model (needs ANTHROPIC_API_KEY)")
    p.add_argument("--no-next", "--no-agent", dest="no_agent", action="store_true", help="skip the next problem"); p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_diagnose)

    p = sub.add_parser("query", help="run a named query from queries/ (read-only)")
    p.add_argument("name"); p.add_argument("--store", required=True)
    p.add_argument("--param", action="append", help="key=value (JSON values allowed)"); p.set_defaults(fn=cmd_query)

    p = sub.add_parser("export-summary", help="export a student's mastery summary for the teacher")
    p.add_argument("--store", required=True); p.add_argument("--alias"); p.add_argument("-o", "--output", required=True)
    p.set_defaults(fn=cmd_export_summary)

    p = sub.add_parser("import-summary", help="merge student summaries into a class store")
    p.add_argument("files", nargs="+"); p.add_argument("--store", required=True); p.set_defaults(fn=cmd_import_summary)

    p = sub.add_parser("teacher-report", help="write the teacher report HTML from a class store")
    p.add_argument("--store", default=str(STORES / "class.rl")); p.add_argument("-o", "--output", default="report.html")
    p.add_argument("--title", help="page title (default says whether the students are synthetic)"); p.set_defaults(fn=cmd_teacher_report)

    p = sub.add_parser("export-web-fixtures", help="write shared step-engine fixtures for the TypeScript tests")
    p.add_argument("--out", default=str(ROOT / "web" / "src" / "fixtures")); p.set_defaults(fn=cmd_export_web_fixtures)

    a = ap.parse_args(argv)
    from .graph.importer import ImportError_
    from .procedures.base import ConstraintError
    try:
        return a.fn(a)
    except (ImportError_, ConstraintError, FileNotFoundError, json.JSONDecodeError) as e:
        # bad input, not a bug: one line instead of a traceback
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
