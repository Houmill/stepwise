"""Ablations of the diagnosis (review item C1; definitions logged in docs/IMPROVEMENT_LOG.md first).

no_paths: the product's current Mastery statuses, no REQUIRES traversal. Every sub-skill currently
          `struggling` is a candidate cause, ranked by first-entry accuracy (lower first, then id).
          The only difference from the graph method is the prerequisite path.
baseline_a_thresholded: Baseline A (all-time first-entry accuracy per skill, no window, no paths) with the
          product's evidence minimum and struggling threshold, so it can abstain like the graph method.
"""

from __future__ import annotations

from typing import List

from stepwise.graph.store import rows
from stepwise.rules.mastery import load_config


def no_paths(conn, alias: str) -> List[str]:
    rs = rows(conn, """
        MATCH (:Student {alias: $alias})-[:HAS]->(m:Mastery {current: true, status: 'struggling'})-[:OF]->(k:Skill)
        WHERE k.kind = 'subskill' AND coalesce(k.whole_procedure, false) = false
        RETURN k.id AS skill, coalesce(m.first_entry_accuracy, 1.0) AS acc ORDER BY acc, skill
    """, {"alias": alias})
    return [r["skill"] for r in rs]


def baseline_a_thresholded(conn, alias: str) -> List[str]:
    cfg = load_config()
    rs = rows(conn, """
        MATCH (:Student {alias: $alias})-[:MADE]->(:Attempt)-[:HAS_STEP]->(s:Step)-[:EXERCISES]->(k:Skill)
        MATCH (s)-[:HAS_ENTRY]->(e:Entry {is_first: true})
        WHERE e.correct_given_prior IS NOT NULL
        WITH k, count(e) AS n, sum(CASE WHEN e.correct_given_prior THEN 1 ELSE 0 END) AS ok
        RETURN k.id AS skill, n, toFloat(ok) / n AS acc ORDER BY acc, skill
    """, {"alias": alias})
    return [r["skill"] for r in rs
            if r["n"] >= cfg["min_opportunities"] and r["acc"] <= cfg["struggling_max_accuracy"]]
