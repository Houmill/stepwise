"""Candidate ways of tracking mastery, for eval/tracking.py.

Every tracker is a plain function ``(opportunities, as_of) -> status`` over one skill's opportunities
(oldest first, all at or before ``as_of``), returning unknown / struggling / developing / mastered.
All except ``bkt`` are plain rules a teacher can read (BUILD_BRIEF rule 3); ``bkt`` (Bayesian Knowledge
Tracing with textbook parameters) is only a reference to beat and is never used in the product.

``production`` is exactly ``stepwise.rules.mastery.judge`` with the current config.
"""

from __future__ import annotations

from collections import Counter
from typing import Callable, Dict, List

from stepwise.rules.mastery import UNCLASSIFIED, Opportunity, judge, load_config, parse_time

Tracker = Callable[[List[Opportunity], str], str]
CFG = load_config()


def production(opps: List[Opportunity], as_of: str, cfg=None) -> str:
    return judge("k", opps, as_of, cfg or CFG).status


def with_config(**changes) -> Tracker:
    cfg = {**CFG, **changes}
    return lambda opps, as_of: judge("k", opps, as_of, cfg).status


def bkt(opps: List[Opportunity], as_of: str, p0=0.3, learn=0.1, slip=0.1, guess=0.2) -> str:
    """Reference only (not a plain rule): probability the skill is known after the evidence."""
    if len(opps) < CFG["min_opportunities"] or _stale(opps, as_of, CFG["stale_days"]):
        return "unknown"
    L = p0
    for o in opps:
        if o.ok:
            post = L * (1 - slip) / (L * (1 - slip) + (1 - L) * guess)
        else:
            post = L * slip / (L * slip + (1 - L) * (1 - guess))
        L = post + (1 - post) * learn
    return "mastered" if L >= 0.95 else ("struggling" if L < 0.5 else "developing")


def _stale(opps: List[Opportunity], as_of: str, days: float) -> bool:
    return bool(opps) and (parse_time(as_of) - parse_time(opps[-1].at)).total_seconds() / 86400 > days


def _repeat(window: List[Opportunity]) -> int:
    c = Counter(e for o in window for e in set(o.errors) if e != UNCLASSIFIED)
    return max(c.values()) if c else 0


def early_wrong(k: int, base: Tracker = production) -> Tracker:
    """Before min_opportunities: flag struggling once ``k`` first entries in the window are wrong."""
    def f(opps: List[Opportunity], as_of: str) -> str:
        st = base(opps, as_of)
        if st == "unknown" and not _stale(opps, as_of, CFG["stale_days"]):
            if sum(not o.ok for o in opps[-CFG["window"]:]) >= k:
                return "struggling"
        return st
    return f


def recent_recovery(k: int, base: Tracker = production) -> Tracker:
    """A struggling skill whose last ``k`` opportunities are all right is developing (it is being learnt)."""
    def f(opps: List[Opportunity], as_of: str) -> str:
        st = base(opps, as_of)
        if st == "struggling" and len(opps) >= k and all(o.ok for o in opps[-k:]):
            return "developing"
        return st
    return f


def recovering(min_half: int = 4, base: Tracker = production, cfg=None) -> Tracker:
    """Struggling, but the newer half of the window is at mastery level: developing (it is being learnt)."""
    cfg = cfg or CFG
    def f(opps: List[Opportunity], as_of: str) -> str:
        st = base(opps, as_of)
        if st == "struggling":
            w = opps[-max(cfg["window"], 1):]
            newer = w[len(w) // 2:]
            if len(newer) >= min_half and sum(o.ok for o in newer) / len(newer) >= cfg["mastered_min_accuracy"]:
                return "developing"
        return st
    return f


TRACKERS: Dict[str, Tracker] = {
    "r4 (production)": production,
    "r3 (window of 12 only)": with_config(min_window_attempts=0),
    "bkt (reference, not a rule)": bkt,
    # T1: decide earlier (T1c accepted on tracking, then REJECTED on the dev product evals)
    "T1a min_opportunities 4": with_config(min_opportunities=4),
    "T1b struggling <= 0.65": with_config(struggling_max_accuracy=0.65),
    "T1c early: 3 wrong flags": early_wrong(3),
    "T1d early: 4 wrong flags": early_wrong(4),
    "T1e stale after 60 days": with_config(stale_days=60),
    "T1f window 8": with_config(window=8),
    "T1g recovery: last 4 right": recent_recovery(4),
    "T1h repeat error 3": with_config(repeat_error_count=3),
    # T2: fewer false flags (rejected: score unchanged)
    "T2a repeat error on >= 25% of window": with_config(repeat_error_min_share=0.25),
    "T2b window widened to at most 24": with_config(max_window=24),
    # T3: follow students who learn (rejected: no gain)
    "T3a window spans 3 attempts": with_config(min_window_attempts=3),
    "T3b newer half at mastery: developing": recovering(),
    "T3c window 8, spans 3 attempts": with_config(window=8, min_window_attempts=3),
}
