"""Experiment 4: inject random behaviour into synthetic sessions (docs/briefs/STEPWISE_EXPERIMENTS_PROMPT.md, section 4).

Adds format 2 events to a format 1 session without touching any existing field: a session_start, a focus and
keys before every entry (random think time, 10% long pauses up to 90 s), edits before commit on 15% of entries,
hidden-tab spells (up to 2 minutes) on 8%, feedback_shown events, and `t` on entries and attempt ends. Values,
wall-clock times and `ms_since_prev` stay exactly as they were, so any change in a mastery status, diagnosis or
evaluation table would mean behaviour leaked into a judgement.
"""

from __future__ import annotations

import copy
import random
from typing import Dict, List


def inject(events: List[dict], seed: int) -> List[dict]:
    alias = next((e.get("student") for e in events if e.get("type") == "attempt_start"), "x")
    rng = random.Random(f"{seed}:{alias}")
    out: List[dict] = [{"type": "session_start", "format": 2, "session_id": f"inject-{seed}-{alias}", "student": alias,
                        "at": next((e["at"] for e in events if e.get("at")), "2026-11-01T09:00:00.000Z"), "t": 0,
                        "input": rng.choice(["keyboard", "touch"]), "viewport": "1180x860", "feedback": "end"}]
    t = 0
    box: Dict[tuple, str] = {}
    feedback: Dict[str, str] = {}
    for ev in events:
        ev = copy.deepcopy(ev)
        typ = ev.get("type")
        if typ == "attempt_start":
            feedback[ev["attempt_id"]] = ev.get("feedback", "end")
        elif typ == "entry":
            aid, i, value = ev["attempt_id"], ev["step_index"], str(ev.get("value", ""))
            t += rng.randint(50, 400)
            out.append({"type": "focus", "attempt_id": aid, "step_index": i, "t": t})
            think = int(rng.lognormvariate(7.0, 0.8))                  # median about 1.1 s
            if rng.random() < 0.10:
                think += rng.randint(10_000, 90_000)                    # a long pause
            if rng.random() < 0.08:                                     # the tab is hidden for a while
                h0 = t + rng.randint(0, max(1, think))
                h1 = h0 + rng.randint(2_000, 120_000)
                out += [{"type": "visibility", "state": "hidden", "t": h0}, {"type": "visibility", "state": "visible", "t": h1}]
                think += h1 - h0
            t += think
            keys = [("delete", None)] * len(box.get((aid, i), ""))      # clear an earlier value on this step
            if rng.random() < 0.15:                                     # edits before the commit
                for _ in range(rng.randint(1, 3)):
                    keys += [("digit", str(rng.randint(0, 9))), ("delete", None)]
            keys += [("digit", c) for c in value]
            for kind, v in keys:
                out.append({"type": "key", "attempt_id": aid, "step_index": i, "kind": kind,
                            **({"value": v} if v is not None else {}), "t": t})
                t += rng.randint(40, 900)
            ev["t"] = t
            box[(aid, i)] = value
            out.append(ev)
            if feedback.get(aid) == "step":
                out.append({"type": "feedback_shown", "attempt_id": aid, "step_index": i, "correct": rng.random() < 0.8,
                            "t": t + 5})
            continue
        elif typ == "attempt_end":
            t += rng.randint(100, 2000)
            out.append({"type": "feedback_shown", "attempt_id": ev["attempt_id"], "step_index": None,
                        "correct": rng.random() < 0.7, "t": t})
            ev["t"] = t
        out.append(ev)
    return out
