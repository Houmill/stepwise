from stepwise.graph.importer import group_attempts, judge_attempt
from stepwise.procedures import get

from conftest import solve_events


def kinds_values(pid, operands):
    proc = get(pid)
    return [(s.kind, s.expected) for s in proc.expected_steps(proc.problem(operands))]


def judged(pid, operands, wrong):
    """Judge an attempt that is right everywhere except ``wrong``; return entries by step index."""
    proc = get(pid)
    problem = proc.problem(operands)
    raw = group_attempts(solve_events(proc, problem, "t-a1", "t"  , wrong=wrong))[0]
    ja = judge_attempt(raw)
    return {e.step_index: e for e in ja.entries}, ja


def error_at(pid, operands, step, value):
    entries, _ = judged(pid, operands, {step: value})
    return entries[step].error_type


def dump(conn):
    """The whole graph as sorted, comparable lists (nodes with properties, relationships)."""
    nodes = sorted(
        (",".join(sorted(r["l"])), sorted((k, repr(v)) for k, v in r["p"].items()))
        for r in conn.execute("MATCH (n) RETURN labels(n) AS l, properties(n) AS p")
    )
    rels = sorted(
        (r["a"], r["t"], r["b"]) for r in conn.execute(
            "MATCH (a)-[r]->(b) RETURN coalesce(a.id, a.alias) AS a, type(r) AS t, coalesce(b.id, b.alias) AS b")
    )
    return nodes, rels
