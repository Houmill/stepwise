"""Diagnosis baselines (BUILD_BRIEF section 16).

A: the skill with the lowest first-entry step accuracy, ignoring prerequisites
   (names skills below the mastery threshold, lowest first; no evidence minimum).
B: final answers only, no steps: the whole-procedure skill of the procedure with
   the lowest final-answer accuracy. It cannot point below a procedure.
"""

from __future__ import annotations

from typing import List

from stepwise.graph.store import rows
from stepwise.rules.mastery import load_config


def baseline_a(conn, alias: str) -> List[str]:
    cfg = load_config()
    rs = rows(conn, """
        MATCH (:Student {alias: $alias})-[:MADE]->(:Attempt)-[:HAS_STEP]->(s:Step)-[:EXERCISES]->(k:Skill)
        MATCH (s)-[:HAS_ENTRY]->(e:Entry {is_first: true})
        WHERE e.correct_given_prior IS NOT NULL
        WITH k, count(e) AS n, sum(CASE WHEN e.correct_given_prior THEN 1 ELSE 0 END) AS ok
        RETURN k.id AS skill, n, toFloat(ok) / n AS acc ORDER BY acc, skill
    """, {"alias": alias})
    return [r["skill"] for r in rs if r["acc"] < cfg["mastered_min_accuracy"]]


def baseline_b(conn, alias: str) -> List[str]:
    cfg = load_config()
    rs = rows(conn, """
        MATCH (:Student {alias: $alias})-[:MADE]->(a:Attempt)-[:ON]->(:Problem)-[:OF]->(p:Procedure)
        WITH p, count(a) AS n, sum(CASE WHEN a.final_correct THEN 1 ELSE 0 END) AS ok
        RETURN p.whole_skill AS skill, n, toFloat(ok) / n AS acc ORDER BY acc, skill
    """, {"alias": alias})
    return [r["skill"] for r in rs if r["acc"] < cfg["mastered_min_accuracy"]]
