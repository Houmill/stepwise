"""The agent's view of a student: read-only tools over the graph.

The agent never receives a connection or a way to run its own Cypher. Each
tool runs one fixed, named read query (queries/*.cypher); none of those files
contains a write clause (tests assert it). Writes (Proposal nodes) are done by
the session loop's deterministic code, never by a tool.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..diagnosis import diagnose
from ..graph.store import run_query
from ..procedures import Procedure, all_procedures


def catalog(registry: Optional[Dict[str, Procedure]] = None, with_skills: bool = True) -> List[Dict[str, Any]]:
    out = []
    for p in all_procedures(registry):
        item = {
            "procedure": p.id,
            "name": p.name,
            "constraints": {f.name: {"values": list(f.values), "list": f.multi, "meaning": f.description}
                            for f in p.features},
        }
        if with_skills:
            item["skills_used"] = list(p.skills_used)
        out.append(item)
    return out


class GraphView:
    """Tools of the graph agent."""

    kind = "graph"

    def __init__(self, conn, alias: str, registry: Optional[Dict[str, Procedure]] = None):
        self._conn = conn
        self.alias = alias
        self.registry = registry

    def get_mastery_summary(self) -> List[Dict[str, Any]]:
        return run_query(self._conn, "mastery_summary", {"alias": self.alias})

    def get_root_cause(self) -> Dict[str, Any]:
        d = diagnose(self._conn, self.alias)
        def c(x):
            return {"skill": x.skill, "status": x.status, "path": x.path, "explains": x.explains,
                    "accuracy": x.accuracy, "opportunities": x.opportunities,
                    "unresolved_below": x.unresolved_below,
                    "evidence": [{k: e[k] for k in ("step_kind", "value", "expected", "error")} for e in x.evidence[:4]]}
        return {"struggling": d.struggling, "causes": [c(x) for x in d.causes],
                "not_enough_evidence": [x.skill for x in d.not_enough_evidence],
                "developing_beneath": [x.skill for x in d.possible]}

    def get_recent_evidence(self, skill: str, limit: int = 8) -> List[Dict[str, Any]]:
        return run_query(self._conn, "recent_evidence", {"alias": self.alias, "skill": skill, "limit": int(limit)})

    def get_catalog(self) -> List[Dict[str, Any]]:
        return catalog(self.registry, with_skills=True)

    def observation(self) -> Dict[str, Any]:
        return {"root_cause": self.get_root_cause(), "mastery": self.get_mastery_summary()}


class HypothesisView(GraphView):
    """Tools of the hypothesis loop (Experiment 5a): the graph agent's tools, plus the behaviour summary of one
    sub-skill in behavioural wording. Proposals may be probes that cite the entries a suspicion rests on."""

    kind = "hypothesis"

    def get_behaviour_summary(self, skill: str) -> Dict[str, Any]:
        from .hypotheses import behaviour_summary
        return behaviour_summary(self._conn, self.alias, skill)


class BaselineView:
    """Tools of the baseline agent: final answers only. No graph, no steps."""

    kind = "baseline"

    def __init__(self, conn, alias: str, registry: Optional[Dict[str, Procedure]] = None, n: int = 10):
        self._conn = conn
        self.alias = alias
        self.registry = registry
        self.n = n

    def get_recent_attempts(self) -> List[Dict[str, Any]]:
        return run_query(self._conn, "recent_attempts", {"alias": self.alias, "limit": self.n})

    def get_catalog(self) -> List[Dict[str, Any]]:
        return catalog(self.registry, with_skills=False)

    def observation(self) -> Dict[str, Any]:
        return {"recent_attempts": self.get_recent_attempts()}
