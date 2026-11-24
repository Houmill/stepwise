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
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Dict, List, Tuple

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
    with open(raw_dir / "nodes.jsonl") as fh:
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
    with open(raw_dir / "relationships.jsonl") as fh:
        for line in fh:
            if '"buildsTowards"' not in line:
                continue
            d = json.loads(line)
            s, t = d.get("source_identifier"), d.get("target_identifier")
            if s in cc and t in cc:
                edges.append((s, t, d))
    keep = set(core_ids)
    for s, t, _ in edges:
        if s in core_ids or t in core_ids:
            keep.update((s, t))
    kept_edges = [(s, t, d) for s, t, d in edges if s in keep and t in keep]
    out_dir.mkdir(parents=True, exist_ok=True)
    attributions = set()
    with open(out_dir / "slice.jsonl", "w") as out:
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
    lines = [
        "# Attribution: curriculum data",
        "",
        "`slice.jsonl` is a filtered slice of the **Learning Commons Knowledge Graph**.",
        "",
        f"- Source: Learning Commons Knowledge Graph full export, {VERSION} ({SOURCE_URL}nodes.jsonl and relationships.jsonl)",
        f"- Retrieved and filtered: {date.today().isoformat()} by `python -m stepwise build-curriculum`",
        "- Licence: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The learning progressions (`buildsTowards`) were received by Learning Commons under CC0 from Student Achievement Partners.",
        f"- Kept: {len(keep)} multi-state Common Core mathematics standards ({len(core_ids)} core, the rest their direct `buildsTowards` neighbours) and {len(kept_edges)} `buildsTowards` relationships among them.",
        "- Not from Learning Commons: the sub-skills, their REQUIRES edges, error types and all student data, which are authored or synthetic for this project.",
        "",
        "Attribution statements carried in the data:",
        "",
    ]
    for a in sorted(x for x in attributions if x):
        lines.append(f"> {a}")
        lines.append("")
    (out_dir / "ATTRIBUTION.md").write_text("\n".join(lines))
    return {"standards": len(keep), "core": len(core_ids), "builds_towards": len(kept_edges)}


def load_slice(path: Path = SLICE_PATH) -> Tuple[List[dict], List[dict]]:
    """(standards rows, buildsTowards rows) for loading into a store."""
    if not Path(path).exists():
        return [], []
    standards, builds = [], []
    for line in Path(path).read_text().splitlines():
        rec = json.loads(line)
        if rec["type"] == "standard":
            standards.append({
                "id": rec["code"], "code": rec["code"], "name": rec["code"],
                "description": rec["description"], "identifier": rec["identifier"],
            })
        else:
            builds.append({"src": rec["source"], "dst": rec["target"]})
    return standards, builds
