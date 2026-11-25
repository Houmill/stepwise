"""Language-model agents (live mode) and recorded replay (no key).

The graph agent and the baseline agent get the identical system prompt
(prompts/system.md) and model; they differ only in their tools: the graph agent
reads mastery, root cause and step evidence from the graph, the baseline agent
sees only the last problems with the final answer right or wrong.

Model: $ANTHROPIC_MODEL (default claude-opus-5-5). Key: $ANTHROPIC_API_KEY (or
any credential the Anthropic SDK resolves). Never commit a key.

Every live decision is appended to a recording (data/recorded/...), and
RecordedAgent replays those decisions with no network.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from .cost import usage_of
from .validator import Decision

PROMPTS = Path(__file__).with_name("prompts")
ROOT = Path(__file__).resolve().parents[3]
RECORDED = ROOT / "data" / "recorded"
DEFAULT_MODEL = "claude-opus-5-5"


def digest(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


PROPOSE = {
    "name": "propose_problem",
    "description": "Propose the next problem. A deterministic validator checks it and a deterministic generator "
                   "builds the problem. Returns accepted or the rejection reason.",
    "input_schema": {
        "type": "object",
        "properties": {
            "procedure": {"type": "string", "description": "procedure id from get_catalog"},
            "constraints": {"type": "object", "description": "constraint name -> allowed value, from get_catalog"},
            "target_skill": {"type": "string", "description": "the skill this problem is meant to probe or practise"},
            "rationale": {"type": "string", "description": "one or two sentences citing what you saw"},
        },
        "required": ["procedure", "constraints", "rationale"],
    },
}

GRAPH_TOOLS = [
    {"name": "get_catalog", "description": "Procedures, the skills each exercises, and their allowed constraints.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_mastery_summary", "description": "Current judgement per skill: status (mastered, developing, "
     "struggling, unknown), first-entry accuracy and number of opportunities.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_root_cause", "description": "Struggling skills traced along REQUIRES to their deepest gap, with "
     "evidence entries, and skills with not enough evidence.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_recent_evidence", "description": "The student's most recent first entries on steps exercising one skill.",
     "input_schema": {"type": "object", "properties": {"skill": {"type": "string"}}, "required": ["skill"]}},
    PROPOSE,
]

PROBE = {
    "name": "propose_probe",
    "description": "Propose a problem that tests a suspicion: the sub-skill you suspect, the entry ids (from "
                   "get_recent_evidence) your suspicion rests on, and the problem. The validator checks the skill, the "
                   "entries and the constraints. After the student works it, a fixed rule (not you) records the "
                   "suspicion as confirmed, refuted or inconclusive.",
    "input_schema": {
        "type": "object",
        "properties": {
            "skill": {"type": "string", "description": "the sub-skill you suspect"},
            "basis": {"type": "array", "items": {"type": "string"}, "description": "entry ids the suspicion rests on"},
            "procedure": {"type": "string", "description": "procedure id from get_catalog"},
            "constraints": {"type": "object", "description": "constraint name -> allowed value, from get_catalog"},
            "rationale": {"type": "string", "description": "one or two sentences citing what you saw"},
        },
        "required": ["skill", "basis", "procedure", "constraints", "rationale"],
    },
}

BEHAVIOUR = {"name": "get_behaviour_summary", "description": "For one sub-skill: how the student's first entries on it "
             "were made (pause before the first key, edits before committing, entries after wrong feedback), "
             "counted over entries without time away from the tab.",
             "input_schema": {"type": "object", "properties": {"skill": {"type": "string"}}, "required": ["skill"]}}

# The hypothesis loop (Experiment 5a/5b): the graph tools and probes, with or without the behaviour summary.
HYPOTHESIS_TOOLS = GRAPH_TOOLS[:-1] + [BEHAVIOUR, PROPOSE, PROBE]
HYPOTHESIS_ACCURACY_TOOLS = GRAPH_TOOLS[:-1] + [PROPOSE, PROBE]
TOOLS = {"graph": GRAPH_TOOLS, "hypothesis": HYPOTHESIS_TOOLS, "hypothesis-accuracy": HYPOTHESIS_ACCURACY_TOOLS}

# The final-answers agent never sees skill ids, so its proposal has no target_skill field (with one, a model writes
# free text there and the validator rejects it as an unknown skill: found on the first live run, 2026-11-25).
PROPOSE_NO_SKILL = {**PROPOSE, "input_schema": {
    **PROPOSE["input_schema"],
    "properties": {k: v for k, v in PROPOSE["input_schema"]["properties"].items() if k != "target_skill"}}}

BASELINE_TOOLS = [
    {"name": "get_catalog", "description": "Procedures and their allowed constraints.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_recent_attempts", "description": "The last 10 problems: procedure, operands, final answer right or wrong.",
     "input_schema": {"type": "object", "properties": {}}},
    PROPOSE_NO_SKILL,
]


class LLMAgent:
    view_kind = "graph"

    def __init__(self, kind: str = "graph", model: Optional[str] = None, max_turns: int = 8, client: Any = None):
        from ..env import load_env
        load_env()  # ANTHROPIC_API_KEY / ANTHROPIC_MODEL from the root .env; the shell wins
        if client is None:
            import anthropic  # optional dependency: pip install -e ".[live]"
            client = anthropic.Anthropic()
        self.client = client
        self.kind = kind
        self.view_kind = "hypothesis" if kind.startswith("hypothesis") else kind
        self.name = f"llm-{kind}"
        self.model = model or os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL
        self.label = f"LLM {kind} agent ({self.model}, live)"
        self.max_turns = max_turns
        self.system = (PROMPTS / "system.md").read_text(encoding="utf-8")
        self.usage_log: List[Dict[str, Any]] = []  # every response's usage, across decisions

    def _run_tool(self, view, name: str, args: Dict[str, Any]) -> Any:
        if name == "get_catalog":
            return view.get_catalog()
        graph = self.kind != "baseline"
        if graph and name == "get_mastery_summary":
            return view.get_mastery_summary()
        if graph and name == "get_root_cause":
            return view.get_root_cause()
        if graph and name == "get_recent_evidence":
            return view.get_recent_evidence(str(args.get("skill", "")))
        if self.kind == "hypothesis" and name == "get_behaviour_summary":
            return view.get_behaviour_summary(str(args.get("skill", "")))
        if self.kind == "baseline" and name == "get_recent_attempts":
            return view.get_recent_attempts()
        raise ValueError(f"unknown tool {name}")

    def decide(self, view, feedback: Optional[str] = None, attempt: int = 0) -> Decision:
        tools = TOOLS.get(self.kind, BASELINE_TOOLS)
        text = f"Student {view.alias}: choose the next problem."
        if feedback:
            text += f"\nYour previous proposal was rejected: {feedback}"
        messages: List[Dict[str, Any]] = [{"role": "user", "content": text}]
        calls: List[Dict[str, Any]] = []
        usage: List[Dict[str, Any]] = []  # one entry per response, stored with the decision (cost accounting)

        def meta(**extra):
            return {"model": self.model, "tool_calls": calls, "usage": usage, **extra}

        for _ in range(self.max_turns):
            resp = self.client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                # prompt caching: the system prompt and the tools before it are the same on every request; the
                # top-level marker caches the growing conversation of one decision
                system=[{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}],
                cache_control={"type": "ephemeral"},
                tools=tools,
                messages=messages,
                output_config={"effort": "medium"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
            usage.append(usage_of(resp.usage, getattr(resp, "model", None) or self.model))
            self.usage_log.append(usage[-1])
            if resp.stop_reason == "refusal":
                return self._fallback("the model declined the request", meta(refusal=True))
            messages.append({"role": "assistant", "content": resp.content})
            uses = [b for b in resp.content if b.type == "tool_use"]
            if not uses:
                messages.append({"role": "user", "content": "Call propose_problem now." if self.kind in ("graph", "baseline")
                                 else "Call propose_problem or propose_probe now."})
                continue
            results = []
            for b in uses:
                args = b.input if isinstance(b.input, dict) else json.loads(b.input)
                calls.append({"tool": b.name, "input": args})
                if b.name == "propose_problem":
                    return Decision(
                        procedure=str(args.get("procedure", "")),
                        constraints=args.get("constraints") or {},
                        target_skill=args.get("target_skill") if self.kind != "baseline" else None,
                        rationale=str(args.get("rationale", "")),
                        agent=self.name,
                        meta=meta(),
                    )
                if b.name == "propose_probe":
                    basis = args.get("basis")
                    return Decision(
                        procedure=str(args.get("procedure", "")),
                        constraints=args.get("constraints") or {},
                        target_skill=args.get("skill"),
                        rationale=str(args.get("rationale", "")),
                        agent=self.name,
                        meta=meta(),
                        basis=list(basis) if isinstance(basis, list) else [],
                    )
                try:
                    out = self._run_tool(view, b.name, args)
                    results.append({"type": "tool_result", "tool_use_id": b.id,
                                    "content": json.dumps(out, default=str, separators=(",", ":"))})
                except Exception as e:  # report tool errors to the model
                    results.append({"type": "tool_result", "tool_use_id": b.id, "content": str(e), "is_error": True})
            messages.append({"role": "user", "content": results})
        return self._fallback(f"no proposal within {self.max_turns} model turns", meta(turn_cap=True))

    def _fallback(self, why: str, meta: Dict[str, Any]) -> Decision:
        """Deterministic fallback (the session's own fallback problem); recorded with the reason."""
        return Decision("long_division", {}, None, f"fallback: {why}", self.name, meta)


class Recorder:
    """Appends every decision of a policy to a JSONL recording."""

    def __init__(self, path: Path, label: str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.label = label
        self.path.write_text("", encoding="utf-8")

    def write(self, step: int, attempt: int, obs_digest: str, d: Decision, feedback: Optional[str]) -> None:
        rec = {"step": step, "attempt": attempt, "observation": obs_digest, "feedback": feedback,
               "label": self.label, "agent": d.agent, "procedure": d.procedure, "constraints": d.constraints,
               "target_skill": d.target_skill, "rationale": d.rationale, "meta": d.meta}
        if d.basis is not None:
            rec["basis"] = d.basis
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, sort_keys=True, default=str) + "\n")


class RecordedAgent:
    """Replays recorded decisions in order. No network, no key."""

    def __init__(self, path: Path, view_kind: str, name: str):
        self.path = Path(path)
        self.records = [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]
        self.i = 0
        self.view_kind = view_kind
        self.name = name
        src = self.records[0]["label"] if self.records else "empty recording"
        self.label = f"{src}, RECORDED replay"
        self.diverged = 0

    def decide(self, view, feedback: Optional[str] = None, attempt: int = 0) -> Decision:
        if self.i >= len(self.records):
            raise RuntimeError(f"recording {self.path} exhausted")
        r = self.records[self.i]
        self.i += 1
        if r["observation"] != digest(view.observation()):
            self.diverged += 1
        return Decision(r["procedure"], r["constraints"], r["target_skill"], r["rationale"], self.name,
                        {"recorded": True}, r.get("basis"))
