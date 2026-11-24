"""Graph schema: constraints, and the closed vocabularies loaded into every store.

Vocabulary = curriculum standards (Learning Commons slice), authored sub-skills,
REQUIRES / PART_OF / BUILDS_TOWARDS, procedures with USES, and error types with
POINTS_TO. All loads use MERGE on keys, so they are idempotent.
"""

from __future__ import annotations

from typing import Dict, Optional

from ..curriculum import skills as authored
from ..curriculum.learning_commons import load_slice
from ..procedures import Procedure, all_procedures, error_vocabulary

CONSTRAINTS = [
    ("student_alias", "Student", "alias"),
    ("skill_id", "Skill", "id"),
    ("error_type_id", "ErrorType", "id"),
    ("procedure_id", "Procedure", "id"),
    ("problem_id", "Problem", "id"),
    ("attempt_id", "Attempt", "id"),
    ("step_id", "Step", "id"),
    ("entry_id", "Entry", "id"),
    ("mastery_id", "Mastery", "id"),
    ("proposal_id", "Proposal", "id"),
]


def ensure_schema(conn) -> None:
    for name, label, prop in CONSTRAINTS:
        conn.execute(f"CREATE CONSTRAINT {name} IF NOT EXISTS FOR (n:{label}) REQUIRE n.{prop} IS UNIQUE")


def load_vocabulary(conn, registry: Optional[Dict[str, Procedure]] = None) -> None:
    ensure_schema(conn)
    procs = all_procedures(registry)
    standards, builds = load_slice()
    conn.execute(
        "UNWIND $rows AS r MERGE (s:Skill {id: r.id}) "
        "SET s.name = r.name, s.kind = 'standard', s.source = 'learning_commons', "
        "s.code = r.code, s.description = r.description, s.lc_identifier = r.identifier",
        {"rows": standards},
    )
    conn.execute(
        "UNWIND $rows AS r MATCH (a:Skill {id: r.src}), (b:Skill {id: r.dst}) MERGE (a)-[:BUILDS_TOWARDS]->(b)",
        {"rows": builds},
    )
    whole = {p.whole_skill for p in procs if p.whole_skill}
    sub_rows = [
        {"id": sid, "name": name, "part_of": std, "whole": sid in whole}
        for sid, (name, std) in authored.SUBSKILLS.items()
    ]
    # skills a test-only procedure may add (not in the authored list)
    known = set(authored.SUBSKILLS)
    for p in procs:
        for s in list(p.skills_used) + ([p.whole_skill] if p.whole_skill else []):
            if s not in known:
                sub_rows.append({"id": s, "name": s, "part_of": None, "whole": s in whole})
                known.add(s)
    conn.execute(
        "UNWIND $rows AS r MERGE (s:Skill {id: r.id}) "
        "SET s.name = r.name, s.kind = 'subskill', s.source = 'authored', s.whole_procedure = r.whole",
        {"rows": sub_rows},
    )
    conn.execute(
        "UNWIND $rows AS r MATCH (a:Skill {id: r.id}), (b:Skill {code: r.part_of}) MERGE (a)-[:PART_OF]->(b)",
        {"rows": [r for r in sub_rows if r["part_of"]]},
    )
    conn.execute(
        "UNWIND $rows AS r MATCH (a:Skill {id: r.a}), (b:Skill {id: r.b}) MERGE (a)-[:REQUIRES]->(b)",
        {"rows": [{"a": a, "b": b} for a, b in authored.REQUIRES]},
    )
    conn.execute(
        "UNWIND $rows AS r MERGE (p:Procedure {id: r.id}) SET p.name = r.name, p.whole_skill = r.whole",
        {"rows": [{"id": p.id, "name": p.name, "whole": p.whole_skill} for p in procs]},
    )
    conn.execute(
        "UNWIND $rows AS r MATCH (p:Procedure {id: r.p}), (s:Skill {id: r.s}) MERGE (p)-[:USES]->(s)",
        {"rows": [{"p": p.id, "s": s} for p in procs for s in p.skills_used]},
    )
    errs = error_vocabulary(procs)
    conn.execute(
        "UNWIND $rows AS r MERGE (e:ErrorType {id: r.id}) SET e.name = r.name, e.description = r.description",
        {"rows": [{"id": e.id, "name": e.name, "description": e.description} for e in errs.values()]},
    )
    conn.execute(
        "UNWIND $rows AS r MATCH (e:ErrorType {id: r.e}), (s:Skill {id: r.s}) MERGE (e)-[:POINTS_TO]->(s)",
        {"rows": [{"e": e.id, "s": s} for e in errs.values() for s in e.points_to]},
    )
