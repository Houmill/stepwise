"""eval/behaviour.py recovers planted effects from synthetic sessions and reports no effect when none is planted
(STEPWISE_EXPERIMENTS_PROMPT.md, section 10)."""

import pytest

from eval.behaviour import analyse, from_stores, prepare, render, runs, synthetic
from eval.behaviour_synth import participant
from stepwise.graph.importer import import_events
from stepwise.graph.store import open_store
from stepwise.study import protocol


def test_planted_effects_are_recovered():
    res = analyse(synthetic(True, 8, 0))
    for r in res["rows"]:
        assert r["found"], r
        assert r["direction"] >= r["n"] - 1 and r["n"] >= 6, r
    assert res["h0_appeared"] and res["runs"]["step"] > 20 and res["runs"]["end"] == 0
    assert "Exploratory" in render(res, "x")


def test_no_effect_is_reported_when_none_is_planted():
    res = analyse(synthetic(False, 8, 0))
    assert not any(r["found"] for r in res["rows"]), [r for r in res["rows"] if r["found"]]
    assert "did **not** appear" in render(res, "x")


def e(attempt, step, t, right, first=False, started="2026-12-01T10:00:00.000Z", block=None, feedback="step"):
    return {"alias": "p", "attempt": attempt, "started": started, "feedback": feedback, "block": block, "step": step,
            "kind": "k", "skill": "s", "id": f"{attempt}:{step}:{t}", "t": t, "first": first, "right": right,
            "lat": 500, "z": 0.0, "edits": 0, "away": 0, "idle": False, "after": "none"}


def test_rapid_runs_need_three_entries_each_within_five_seconds():
    p = {"entries": [e("a", 0, 0, False, True), e("a", 0, 4000, False), e("a", 0, 8999, True),   # a run of 3
                     e("a", 1, 0, False, True), e("a", 1, 1000, True),                            # only 2
                     e("a", 2, 0, False, True), e("a", 2, 6000, False), e("a", 2, 7000, True)]}   # gap > 5 s
    assert [[x["t"] for x in r] for r in runs(p, "step")] == [[0, 4000, 8999]]
    assert runs(p, "end") == []


def test_warm_up_is_the_marked_block_or_else_the_first_three_attempts_and_exclusions_apply():
    days = [f"2026-12-01T10:0{i}:00.000Z" for i in range(6)]
    unmarked = [e(f"a{i}", 0, 0, True, True, started=d) for i, d in enumerate(days)]
    p = prepare(unmarked)
    assert {x["attempt"] for x in p["entries"]} == {"a3", "a4", "a5"} and p["attempts"] == 3
    marked = [e(f"a{i}", 0, 0, True, True, started=d, block="warmup" if i == 0 else "main") for i, d in enumerate(days)]
    assert len(prepare(marked)["entries"]) == 5
    away = [dict(x, away=10) if x["attempt"] == "a1" else x for x in marked]
    idle = [dict(x, idle=True) if x["attempt"] == "a2" else x for x in away]
    assert {x["attempt"] for x in prepare(idle)["entries"]} == {"a3", "a4", "a5"}


def test_reads_participant_stores_and_refuses_a_participant_in_two(tmp_path):
    for k in (1, 2):
        with open_store(str(tmp_path / f"p{k}.rl")) as c:
            import_events(c, participant(k, True, 0))
    assert sorted(from_stores(tmp_path)) == ["syn01", "syn02"]
    with open_store(str(tmp_path / "dup.rl")) as c:
        import_events(c, participant(1, True, 0))
    with pytest.raises(SystemExit, match="syn01"):
        from_stores(tmp_path)


def test_the_protocol_matches_the_brief_and_the_browser_fixture():
    import json
    from conftest import ROOT
    p = protocol()
    assert [x["procedure"] for x in p["warmup"]] == ["subtraction", "multiplication", "long_division"]
    assert [x["procedure"] for x in p["main"]].count("subtraction") == 8 and len(p["main"]) == 24
    assert all(len(str(x["operands"][0])) == 4 for x in p["main"] if x["procedure"] == "long_division")
    assert all(len(str(a)) == 3 and len(str(b)) == 2 for x in p["main"] if x["procedure"] == "multiplication"
               for a, b in [x["operands"]])
    assert json.loads((ROOT / "web" / "src" / "fixtures" / "study.json").read_text(encoding="utf-8")) == p
