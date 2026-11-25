"""Synthetic participants for testing the behaviour analysis (STEPWISE_EXPERIMENTS_PROMPT.md, section 6: "build and
test the whole pipeline on synthetic sessions with planted effects ... before opening the volunteers' data").

Each participant works the real study protocol (src/stepwise/study.py) in event format 2. With ``planted=True``
every hypothesis H0-H5 is true by construction; with ``planted=False`` none is (timing, edits, accuracy and runs are
independent of tables, correctness, feedback and sub-skill). These are test fixtures for the analysis code, not
data about people.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from stepwise.procedures import get
from stepwise.study import feedback_for, protocol

START = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


def _wall(t: int) -> str:
    x = START + timedelta(milliseconds=t)
    return x.strftime("%Y-%m-%dT%H:%M:%S.") + f"{x.microsecond // 1000:03d}Z"


def _wrong(gp: str, rng: random.Random) -> str:
    if len(gp) == 1:
        return str((int(gp) + rng.randint(1, 8)) % 10)
    return str(int(gp) + rng.choice([1, 10, 2]))


def participant(k: int, planted: bool, seed: int = 0) -> List[Dict[str, Any]]:
    rng = random.Random(f"{seed}:{k}:{planted}")
    alias = f"syn{k:02d}"
    order = "A" if k % 2 else "B"
    proto = protocol()
    speed = rng.lognormvariate(0, 0.3)
    fragile = set(rng.sample(proto["skills"], 3))
    out: List[Dict[str, Any]] = [{"type": "session_start", "format": 2, "session_id": f"{alias}-s", "student": alias,
                                  "at": _wall(0), "t": 0, "input": "keyboard", "viewport": "1180x860",
                                  "feedback": feedback_for(order, "warmup", 0)}]
    t = 1000
    work = [("warmup", i, p) for i, p in enumerate(proto["warmup"])] + [("main", i, p) for i, p in enumerate(proto["main"])]
    for block, idx, prob in work:
        half = 0 if block == "warmup" or idx < 12 else 1
        fb = feedback_for(order, block, idx)
        aid = f"{alias}-{block[0]}{idx:02d}"
        out.append({"type": "attempt_start", "attempt_id": aid, "student": alias, "problem": dict(prob), "at": _wall(t),
                    "mode": "captured", "feedback": fb, "block": block, "study_index": idx})
        proc = get(prob["procedure"])
        problem = proc.problem(prob["operands"])
        prior: Dict[int, str] = {}
        last_commit, last_fb, n = t, None, 0

        def commit(i: int, value: str, latency: float, edit: bool, replaces=None) -> str:
            nonlocal t, last_commit, n
            t += 200
            out.append({"type": "focus", "attempt_id": aid, "step_index": i, "t": t})
            t += int(latency)
            keys = [("delete", None)] * len(prior.get(i, "")) if replaces else []
            if edit:
                keys += [("digit", str(rng.randint(0, 9))), ("delete", None)]
            keys += [("digit", c) for c in value]
            for kind, v in keys:
                out.append({"type": "key", "attempt_id": aid, "step_index": i, "kind": kind,
                            **({"value": v} if v else {}), "t": t})
                t += rng.randint(120, 300)
            eid = f"{aid}:e{n}"
            n += 1
            out.append({"type": "entry", "attempt_id": aid, "entry_id": eid, "step_index": i, "value": value,
                        "at": _wall(t), "ms_since_prev": t - last_commit, "replaces": replaces, "t": t})
            last_commit = t
            prior[i] = value
            return eid

        for step in proc.expected_steps(problem):
            i, skill = step.index, step.skill
            gp = proc.expected_steps(problem, prior)[i].expected or step.expected
            p_right = 0.9
            if planted and skill in fragile:
                p_right = 1.0 if half == 0 else 0.55                                  # H5
            right = rng.random() < p_right
            lat = 700 * speed * rng.lognormvariate(0, 0.35)
            if planted:
                lat *= 1.5 if skill == "mult_facts_high" else 1.0                     # H0
                lat *= 1.6 if not right else 1.0                                      # H1
                lat *= 1.5 if last_fb == "wrong" else 1.0                             # H3
                lat *= 1.8 if skill in fragile and half == 0 else 1.0                 # H5
            edit = rng.random() < ((0.35 if not right else 0.06) if planted else 0.12)  # H2
            eid = commit(i, gp if right else _wrong(gp, rng), lat, edit)
            if fb != "step":
                continue
            out.append({"type": "feedback_shown", "attempt_id": aid, "step_index": i, "correct": right, "t": t + 5})
            last_fb = "right" if right else "wrong"
            if right:
                continue
            # every retry is an entry after wrong feedback: planted, it is slower (H3), as other entries are
            retry = lambda: 700 * speed * rng.lognormvariate(0, 0.35) * (1.5 if planted else 1.0)  # noqa: E731
            if rng.random() < 0.6:                                                     # a rapid run: two retries
                for r in range(2):
                    ok = (r == 1) if planted else rng.random() < 0.9                     # H4: planted runs end right
                    t += rng.randint(100, 400)
                    eid = commit(i, gp if ok else _wrong(gp, rng), retry(), False, eid)
                    out.append({"type": "feedback_shown", "attempt_id": aid, "step_index": i, "correct": ok, "t": t + 5})
                    last_fb = "right" if ok else "wrong"
            else:
                ok = rng.random() < 0.9
                t += rng.randint(3000, 8000)                                           # a slower, single retry
                eid = commit(i, gp if ok else _wrong(gp, rng), retry(), False, eid)
                out.append({"type": "feedback_shown", "attempt_id": aid, "step_index": i, "correct": ok, "t": t + 5})
                last_fb = "right" if ok else "wrong"
        t += 500
        out.append({"type": "feedback_shown", "attempt_id": aid, "step_index": None, "correct": True, "t": t})
        out.append({"type": "attempt_end", "attempt_id": aid, "at": _wall(t), "t": t})
        t += 3000
    return out
