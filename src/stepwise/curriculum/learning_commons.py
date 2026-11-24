"""Import a slice of the Learning Commons Knowledge Graph (real, open data).

Source: Learning Commons Knowledge Graph full export (nodes.jsonl and
relationships.jsonl), CC BY 4.0; the Math Coherence Map progressions
(buildsTowards) were received by Learning Commons under CC0 from Student
Achievement Partners.

We keep the multi-state Common Core mathematics standards that cover
multi-digit subtraction, multiplication and division, plus every standard
directly linked to them by ``buildsTowards``, and the ``buildsTowards`` edges
among the kept standards. ``buildsTowards`` means "proficiency in one supports
the likelihood of success in another", not a strict prerequisite: we import it
as BUILDS_TOWARDS and never use it for root-cause tracing.

For the core standards we also keep, from the same export and licence:
- the Achievement Network learning components that ``support`` each core standard;
- the Illustrative Mathematics 360 lessons aligned to a core standard as ``addressing`` it, with their unit;
- the Eedi misconceptions named in ``curriculum/misconceptions.py`` (matched by hand to our error patterns).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Tuple

from .misconceptions import prefixes as misconception_prefixes

ROOT = Path(__file__).resolve().parents[3]
CURRICULUM_DIR = ROOT / "data" / "curriculum"
SLICE_PATH = CURRICULUM_DIR / "slice.jsonl"
VERSION = "v1.17.0"
SOURCE_URL = f"https://cdn.learningcommons.org/knowledge-graph/{VERSION}/exports/"

CORE_CODES = [
    "3.OA.C.7", "3.NBT.A.2", "4.NBT.A.1", "4.NBT.B.4", "4.NBT.B.5",
    "4.NBT.B.6", "5.NBT.B.5", "5.NBT.B.6", "6.NS.B.2",
    # added with column addition, decimals and fractions
    "2.NBT.B.5", "4.NF.A.1", "4.NF.B.3", "5.NF.A.1", "5.NF.B.4", "5.NBT.B.7",
]


def _is_cc_math(d: dict) -> bool:
    p = d.get("properties", {})
    return (
        "StandardsFrameworkItem" in d.get("labels", [])
        and p.get("jurisdiction") == "Multi-State"
        and p.get("academicSubject") == "Mathematics"
        and bool(p.get("statementCode"))
    )


def build_slice(raw_dir: Path, out_dir: Path = CURRICULUM_DIR) -> Dict[str, int]:
    """Filter the full export to the slice; write slice.jsonl and ATTRIBUTION.md."""
    raw_dir = Path(raw_dir)
    cc: Dict[str, dict] = {}
    with open(raw_dir / "nodes.jsonl", encoding="utf-8") as fh:
        for line in fh:
            if '"StandardsFrameworkItem"' not in line or '"Multi-State"' not in line:
                continue
            d = json.loads(line)
            if _is_cc_math(d):
                cc[d["identifier"]] = d
    by_code = {d["properties"]["statementCode"]: ident for ident, d in cc.items()}
    missing = [c for c in CORE_CODES if c not in by_code]
    if missing:
        raise RuntimeError(f"standards not found in export: {missing}")
    core_ids = {by_code[c] for c in CORE_CODES}
    edges: List[Tuple[str, str, dict]] = []
    supports: List[Tuple[str, str]] = []          # (learning component, core standard)
    lessons: List[Tuple[str, str]] = []           # (lesson, core standard), addressing only
    unit_of: Dict[str, str] = {}                  # lesson -> lesson grouping (unit)
    with open(raw_dir / "relationships.jsonl", encoding="utf-8") as fh:
        for line in fh:
            if '"buildsTowards"' in line:
                d = json.loads(line)
                s, t = d.get("source_identifier"), d.get("target_identifier")
                if s in cc and t in cc:
                    edges.append((s, t, d))
            elif '"supports"' in line or '"hasEducationalAlignment"' in line:
                d = json.loads(line)
                p, t = d.get("properties", {}), d.get("target_identifier")
                if t not in core_ids:
                    continue
                if d.get("label") == "supports" and p.get("sourceEntity") == "LearningComponent":
                    supports.append((d["source_identifier"], t))
                elif p.get("sourceEntity") == "Lesson" and p.get("curriculumAlignmentType") == "addressing":
                    lessons.append((d["source_identifier"], t))
            elif '"hasPart"' in line and '"LessonGrouping"' in line:
                d = json.loads(line)
                if d.get("properties", {}).get("sourceEntity") == "LessonGrouping":  # unit > section > lesson
                    unit_of.setdefault(d["target_identifier"], d["source_identifier"])
    keep = set(core_ids)
    for s, t, _ in edges:
        if s in core_ids or t in core_ids:
            keep.update((s, t))
    kept_edges = [(s, t, d) for s, t, d in edges if s in keep and t in keep]
    extra = _extra_nodes(raw_dir, {lc for lc, _ in supports},
                         {ls for ls, _ in lessons} | {unit_of[ls] for ls, _ in lessons if ls in unit_of}
                         | {unit_of.get(unit_of.get(ls, ""), "") for ls, _ in lessons})
    code_of = {i: cc[i]["properties"]["statementCode"] for i in core_ids}
    out_dir.mkdir(parents=True, exist_ok=True)
    attributions = set()
    with open(out_dir / "slice.jsonl", "w", encoding="utf-8") as out:
        for ident in sorted(keep, key=lambda i: cc[i]["properties"]["statementCode"]):
            p = cc[ident]["properties"]
            attributions.add(p.get("attributionStatement", ""))
            rec = {
                "type": "standard",
                "identifier": ident,
                "code": p["statementCode"],
                "description": p.get("description", ""),
                "grade": p.get("gradeLevel"),
                "jurisdiction": p.get("jurisdiction"),
                "author": p.get("author"),
                "license": p.get("license"),
                "core": ident in core_ids,
            }
            out.write(json.dumps(rec, sort_keys=True) + "\n")
        for s, t, d in sorted(kept_edges, key=lambda e: (cc[e[0]]["properties"]["statementCode"], cc[e[1]]["properties"]["statementCode"])):
            p = d.get("properties", {})
            attributions.add(p.get("attributionStatement", ""))
            rec = {
                "type": "buildsTowards",
                "identifier": d.get("identifier"),
                "source": cc[s]["properties"]["statementCode"],
                "target": cc[t]["properties"]["statementCode"],
                "author": p.get("author"),
                "license": p.get("license"),
                "description": p.get("description"),
            }
            out.write(json.dumps(rec, sort_keys=True) + "\n")
        n_extra = _write_extra(out, extra, supports, lessons, unit_of, code_of, attributions)
    lines = [
        "# Attribution: curriculum data",
        "",
        "`slice.jsonl` is a filtered slice of the **Learning Commons Knowledge Graph**.",
        "",
        f"- Source: Learning Commons Knowledge Graph full export, {VERSION} ({SOURCE_URL}nodes.jsonl and relationships.jsonl)",
        f"- Retrieved and filtered: {date.today().isoformat()} by `python -m stepwise build-curriculum`",
        "- Licence: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The learning progressions (`buildsTowards`) were received by Learning Commons under CC0 from Student Achievement Partners.",
        f"- Kept: {len(keep)} multi-state Common Core mathematics standards ({len(core_ids)} core, the rest their direct `buildsTowards` neighbours) and {len(kept_edges)} `buildsTowards` relationships among them.",
        f"- Also kept, for the {len(core_ids)} core standards: {n_extra['learningComponent']} learning components (Achievement Network) that support them, {n_extra['lesson']} lessons of the Illustrative Mathematics 360 curriculum aligned as addressing them, and {n_extra['misconception']} misconceptions from the Eedi Misconceptions Graph v1.0 that this project matched by hand to its error patterns (`src/stepwise/curriculum/misconceptions.py`). All CC BY 4.0.",
        "- Not from Learning Commons: the sub-skills, their REQUIRES edges, error types, the misconception matches and all student data, which are authored or synthetic for this project.",
        "",
        "Attribution statements carried in the data:",
        "",
    ]
    for a in sorted(x for x in attributions if x):
        lines.append(f"> {a}")
        lines.append("")
    (out_dir / "ATTRIBUTION.md").write_text("\n".join(lines), encoding="utf-8")
    return {"standards": len(keep), "core": len(core_ids), "builds_towards": len(kept_edges), **n_extra}


def _extra_nodes(raw_dir: Path, lc_ids: set, lesson_ids: set) -> Dict[str, Dict[str, dict]]:
    """Learning components, lessons, units and the hand-matched misconceptions, by identifier."""
    want_prefix = misconception_prefixes()
    found: Dict[str, Dict[str, dict]] = {"lc": {}, "lesson": {}, "misconception": {}}
    hits: Dict[str, List[str]] = {p: [] for p in want_prefix}
    with open(raw_dir / "nodes.jsonl", encoding="utf-8") as fh:
        for line in fh:
            head = line[:300]
            if '"Misconception"' in head:
                d = json.loads(line)
                for p in want_prefix:
                    if d["identifier"].startswith(p):
                        hits[p].append(d["identifier"])
                        found["misconception"][d["identifier"]] = d["properties"]
            elif '"LearningComponent"' in head or '"Lesson"' in head or '"LessonGrouping"' in head:
                d = json.loads(line)
                if d["identifier"] in lc_ids:
                    found["lc"][d["identifier"]] = d["properties"]
                elif d["identifier"] in lesson_ids:
                    found["lesson"][d["identifier"]] = d["properties"]
    bad = {p: h for p, h in hits.items() if len(h) != 1}
    if bad:
        raise RuntimeError(f"misconception prefixes not found exactly once: {bad}")
    found["prefix"] = {p: h[0] for p, h in hits.items()}  # type: ignore[assignment]
    return found


def _write_extra(out, extra, supports, lessons, unit_of, code_of, attributions) -> Dict[str, int]:
    n = {"learningComponent": 0, "lesson": 0, "misconception": 0}
    seen = set()
    for lc, std in sorted(supports, key=lambda x: (code_of[x[1]], x[0])):
        p = extra["lc"].get(lc)
        if not p or (lc, std) in seen:
            continue
        seen.add((lc, std))
        attributions.add(p.get("attributionStatement", ""))
        out.write(json.dumps({"type": "learningComponent", "identifier": lc, "standard": code_of[std],
                              "description": p.get("description", ""), "author": p.get("author"),
                              "license": p.get("license")}, sort_keys=True) + "\n")
        n["learningComponent"] += 1
    rows: List[Dict[str, Any]] = []
    for ls, std in lessons:
        p = extra["lesson"].get(ls)
        if not p or (ls, std) in seen:
            continue
        seen.add((ls, std))
        u = extra["lesson"].get(unit_of.get(ls, ""), {})                       # section
        uu = extra["lesson"].get(unit_of.get(unit_of.get(ls, ""), ""), {})    # unit
        attributions.add(p.get("attributionStatement", ""))
        rows.append({"type": "lesson", "identifier": ls, "standard": code_of[std], "name": p.get("name"),
                     "ordinal": p.get("ordinalName"), "position": int(p.get("position") or 0),
                     "course": p.get("courseCode"), "grade": json.loads(p.get("gradeLevel") or "[]"),
                     "section": u.get("name"), "section_ordinal": u.get("ordinalName"),
                     "unit": uu.get("name"), "unit_ordinal": uu.get("ordinalName"),
                     "unit_position": int(uu.get("position") or 0) * 100 + int(u.get("position") or 0),
                     "author": p.get("author"),
                     "license": p.get("license")})
    for r in sorted(rows, key=lambda r: (r["standard"], r["course"] or "", r["unit_position"], r["position"], r["identifier"])):
        out.write(json.dumps(r, sort_keys=True) + "\n")
        n["lesson"] += 1
    for prefix, ident in extra["prefix"].items():
        p = extra["misconception"][ident]
        attributions.add(p.get("attributionStatement", ""))
        out.write(json.dumps({"type": "misconception", "identifier": ident, "prefix": prefix,
                              "publisher_id": p.get("publisherIdentifier"), "description": p.get("description", ""),
                              "author": p.get("author"), "license": p.get("license")}, sort_keys=True) + "\n")
        n["misconception"] += 1
    return n


def load_slice(path: Path = SLICE_PATH) -> Tuple[List[dict], List[dict]]:
    """(standards rows, buildsTowards rows) for loading into a store."""
    if not Path(path).exists():
        return [], []
    standards, builds = [], []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        if rec["type"] == "standard":
            standards.append({
                "id": rec["code"], "code": rec["code"], "name": rec["code"],
                "description": rec["description"], "identifier": rec["identifier"],
            })
        elif rec["type"] == "buildsTowards":
            builds.append({"src": rec["source"], "dst": rec["target"]})
    return standards, builds


def load_extras(path: Path = SLICE_PATH) -> Dict[str, List[dict]]:
    """Learning components, lessons and misconceptions from the slice, by record type."""
    out: Dict[str, List[dict]] = {"learningComponent": [], "lesson": [], "misconception": []}
    if Path(path).exists():
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            if rec["type"] in out:
                out[rec["type"]].append(rec)
    return out
