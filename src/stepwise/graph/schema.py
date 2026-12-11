"""Graph schema: constraints, and the closed vocabularies loaded into every store.

Vocabulary = curriculum standards (Learning Commons slice), authored sub-skills,
REQUIRES / PART_OF / BUILDS_TOWARDS, procedures with USES, and error types with
POINTS_TO. From the same slice: learning components (SUPPORTS a standard), lessons
(TEACHES a standard) and published misconceptions, which error types MATCHES.
All loads use MERGE on keys, so they are idempotent.
"""

from __future__ import annotations

from typing import Dict, Optional

from ..curriculum import skills as authored
from ..curriculum.learning_commons import load_extras, load_slice
from ..curriculum.coverage import COVERAGE
from ..curriculum.misconceptions import MATCHES as MISCONCEPTION_MATCHES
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
    ("hypothesis_id", "Hypothesis", "id"),
    ("misconception_id", "Misconception", "id"),
    ("learning_component_id", "LearningComponent", "id"),
    ("lesson_id", "Lesson", "id"),
]

# Every relationship any store can hold, as (from label, type, to label). The README figure is drawn from this
# list (scripts/schema_figure.py) and tests/test_schema_figure.py checks it against the stores, so neither drifts.
RELATIONSHIPS = [
    # curriculum and vocabulary (every store)
    ("Skill", "PART_OF", "Skill"),            # sub-skill -> real standard
    ("Skill", "REQUIRES", "Skill"),           # sub-skill -> prerequisite sub-skill (authored)
    ("Skill", "BUILDS_TOWARDS", "Skill"),     # standard -> standard (Learning Commons)
    ("Procedure", "USES", "Skill"),
    ("Procedure", "PRACTISES", "LearningComponent"),
    ("LearningComponent", "SUPPORTS", "Skill"),
    ("Lesson", "TEACHES", "Skill"),
    ("ErrorType", "POINTS_TO", "Skill"),
    ("ErrorType", "MATCHES", "Misconception"),
    # evidence (student stores)
    ("Student", "MADE", "Attempt"),
    ("Attempt", "ON", "Problem"),
    ("Problem", "OF", "Procedure"),
    ("Attempt", "NEXT", "Attempt"),
    ("Attempt", "HAS_STEP", "Step"),
    ("Step", "EXERCISES", "Skill"),
    ("Step", "HAS_ENTRY", "Entry"),
    ("Entry", "REPLACED_BY", "Entry"),
    ("Entry", "SHOWS", "ErrorType"),
    ("Entry", "FITS", "Misconception"),
    # judgements (student and teacher stores)
    ("Student", "HAS", "Mastery"),
    ("Mastery", "OF", "Skill"),
    ("Mastery", "BASED_ON", "Entry"),
    ("Mastery", "SUPERSEDES", "Mastery"),
    ("Proposal", "FOR", "Skill"),             # next-problem decisions (policy and agent runs)
    ("Proposal", "LED_TO", "Attempt"),
    ("Hypothesis", "ABOUT", "Skill"),         # the agent's suspicions and how they were tested (Experiment 5a)
    ("Hypothesis", "RESTS_ON", "Entry"),
    ("Hypothesis", "TESTED_BY", "Attempt"),
]
LAYERS = {
    "curriculum (Learning Commons + authored)": ["Skill", "Procedure", "LearningComponent", "Lesson", "ErrorType", "Misconception"],
    "evidence (one student's steps)": ["Student", "Attempt", "Problem", "Step", "Entry"],
    "judgements (rules and policies)": ["Mastery", "Proposal", "Hypothesis"],
}


# Range indexes on the properties the named queries filter by (Relate suggests each one in its query notices).
INDEXES = [
    ("mastery_current", "Mastery", "current"),
    ("mastery_status", "Mastery", "status"),
    ("entry_correct_given_prior", "Entry", "correct_given_prior"),
]


def ensure_schema(conn) -> None:
    for name, label, prop in CONSTRAINTS:
        conn.execute(f"CREATE CONSTRAINT {name} IF NOT EXISTS FOR (n:{label}) REQUIRE n.{prop} IS UNIQUE")
    for name, label, prop in INDEXES:
        conn.execute(f"CREATE INDEX {name} IF NOT EXISTS FOR (n:{label}) ON (n.{prop})")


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
    load_curriculum_extras(conn, errs)


def load_curriculum_extras(conn, errs) -> None:
    """Learning components, lessons, misconceptions, and the authored MATCHES and lesson hints."""
    ex = load_extras()
    lcs = []
    for r in ex["learningComponent"]:
        level, proc, note = COVERAGE.get(r["identifier"][:8], ("not", None, "not classified"))
        lcs.append({**r, "coverage": level, "coverage_note": note, "procedure": proc})
    conn.execute(
        "UNWIND $rows AS r MERGE (c:LearningComponent {id: r.identifier}) "
        "SET c.description = r.description, c.source = r.author, "
        "c.stepwise_coverage = r.coverage, c.coverage_note = r.coverage_note "
        "WITH c, r MATCH (s:Skill {id: r.standard}) MERGE (c)-[:SUPPORTS]->(s)",
        {"rows": lcs},
    )
    conn.execute(
        "UNWIND $rows AS r MATCH (p:Procedure {id: r.procedure}), (c:LearningComponent {id: r.identifier}) "
        "MERGE (p)-[:PRACTISES {coverage: r.coverage}]->(c)",
        {"rows": [r for r in lcs if r["procedure"]]},
    )
    conn.execute(
        "UNWIND $rows AS r MERGE (l:Lesson {id: r.identifier}) "
        "SET l.name = r.name, l.lesson = r.ordinal, l.course = r.course, l.unit = r.unit, "
        "l.unit_number = r.unit_ordinal, l.section = r.section, l.section_letter = r.section_ordinal, "
        "l.order = r.unit_position * 100 + r.position, l.source = r.author "
        "WITH l, r MATCH (s:Skill {id: r.standard}) MERGE (l)-[:TEACHES]->(s)",
        {"rows": ex["lesson"]},
    )
    by_prefix = {m["prefix"]: m for m in ex["misconception"]}
    conn.execute(
        "UNWIND $rows AS r MERGE (m:Misconception {id: r.identifier}) "
        "SET m.description = r.description, m.source = r.author, m.publisher_id = r.publisher_id",
        {"rows": ex["misconception"]},
    )
    links: Dict[tuple, dict] = {}
    for et, _procs, bug, prefix, strength in MISCONCEPTION_MATCHES:
        if et not in errs or prefix not in by_prefix:
            continue
        r = links.setdefault((et, prefix), {"e": et, "m": by_prefix[prefix]["identifier"], "bugs": [], "strength": "close"})
        if bug not in r["bugs"]:
            r["bugs"].append(bug)
        if strength == "same":
            r["strength"] = "same"
    conn.execute(
        "UNWIND $rows AS r MATCH (e:ErrorType {id: r.e}), (m:Misconception {id: r.m}) "
        "MERGE (e)-[x:MATCHES]->(m) SET x.bug_models = r.bugs, x.strength = r.strength",
        {"rows": list(links.values())},
    )
    conn.execute(
        "UNWIND $rows AS r MATCH (s:Skill {id: r.id}) SET s.lesson_hint = r.hint",
        {"rows": [{"id": k, "hint": "(?i).*(" + v + ").*"} for k, v in authored.LESSON_HINTS.items()]},
    )
