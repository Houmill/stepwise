"""Draw the graph model for the README from stepwise.graph.schema (review item E2).

    python scripts/schema_figure.py        # writes docs/media/schema.dot and, if Graphviz `dot` is installed, schema.svg

tests/test_schema_figure.py checks that schema.RELATIONSHIPS matches what the stores hold and that schema.dot is
current, so the figure cannot drift from the code.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from stepwise.graph.schema import LAYERS, RELATIONSHIPS  # noqa: E402

DOT = ROOT / "docs" / "media" / "schema.dot"
SVG = DOT.with_suffix(".svg")
FILL = ["#e8f0fb", "#fdf3e1", "#e9f6ec"]


def dot_source() -> str:
    out = ["digraph stepwise {",
           '  graph [rankdir=LR, fontname="Helvetica", fontsize=11, nodesep=0.4, ranksep=0.9, labeljust=l, pad=0.2];',
           '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11, color="#555555"];',
           '  edge [fontname="Helvetica", fontsize=9, color="#666666", fontcolor="#333333", arrowsize=0.7];']
    for i, (title, labels) in enumerate(LAYERS.items()):
        out.append(f'  subgraph cluster_{i} {{ label="{title}"; margin=14; style="rounded"; color="#bbbbbb"; fontsize=11;')
        out += [f'    {l} [fillcolor="{FILL[i]}"];' for l in labels]
        out.append("  }")
    pairs: dict = {}
    for a, t, b in RELATIONSHIPS:  # parallel relationships share one arrow that lists every type
        pairs.setdefault((a, b), []).append(t)
    for (a, b), types in pairs.items():
        label = "\\n".join(types)
        out.append(f'  {a} -> {b} [label="{label}"];')
    out.append("}")
    return "\n".join(out) + "\n"


def main() -> int:
    DOT.write_bytes(dot_source().encode("utf-8"))
    print(f"wrote {DOT.relative_to(ROOT)}")
    dot = shutil.which("dot")
    if not dot:
        print("Graphviz `dot` not found; schema.svg not redrawn")
        return 0
    subprocess.run([dot, "-Tsvg", str(DOT), "-o", str(SVG)], check=True)
    print(f"wrote {SVG.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
