"""Experiment 4: random behaviour injected into the dev sessions changes no mastery status, no diagnosis and no
line of the dev evaluation table (docs/briefs/STEPWISE_EXPERIMENTS_PROMPT.md, sections 1 and 4). Runs in CI."""

import pytest
from conftest import ROOT

from eval.inject_behaviour import inject
from eval.run import diagnosis_section, read_sections, run_diagnosis
from stepwise.graph import behaviour as bh
from stepwise.graph.importer import import_events, read_events
from stepwise.graph.store import open_store, rows

SEED = 7


def test_injection_adds_behaviour_and_leaves_every_existing_field_as_it_was():
    events = read_events(ROOT / "data" / "synth" / "dev" / "dev-18.jsonl")
    injected = inject(events, SEED)
    kept = [{k: v for k, v in e.items() if k != "t"} for e in injected
            if e["type"] not in bh.ATTEMPT_EVENTS + bh.SESSION_EVENTS]
    assert kept == events
    with open_store(":memory:") as c:
        import_events(c, injected)
        n = rows(c, "MATCH (e:Entry) RETURN count(e.latency_first_key_ms) AS lat, "
                    "sum(CASE WHEN e.away_ms > 0 THEN 1 ELSE 0 END) AS away, "
                    "sum(CASE WHEN e.edits_before_commit > 0 THEN 1 ELSE 0 END) AS edits, "
                    "sum(CASE WHEN e.latency_first_key_ms > 10000 THEN 1 ELSE 0 END) AS long, "
                    "count(e.z_latency) AS z, count(e) AS all")[0]
    assert n["lat"] == n["all"] and n["away"] > 5 and n["edits"] > 20 and n["long"] > 10 and n["z"] > 100, n


@pytest.mark.slow  # the whole dev evaluation twice (about 90 s); CI runs it with --slow
def test_injected_dev_split_changes_no_status_no_diagnosis_and_no_table_line():
    plain = run_diagnosis("dev", keep_mastery=True)
    injected = run_diagnosis("dev", inject_seed=SEED, keep_mastery=True)
    for a, b in zip(plain["results"], injected["results"]):
        assert a["alias"] == b["alias"]
        assert a["mastery"] == b["mastery"], a["alias"]
        assert {k: v for k, v in a.items() if k != "mastery"} == {k: v for k, v in b.items() if k != "mastery"}, a["alias"]
    assert sum(len(r["mastery"]) for r in injected["results"]) > 1000
    committed = read_sections()["diagnosis-dev"].rstrip("\n")
    assert diagnosis_section("dev", injected).rstrip("\n") == committed


def test_rewriting_a_section_keeps_the_notes_above_the_first_section(tmp_path):
    from eval.run import write_section
    path = tmp_path / "results.md"
    path.write_text((ROOT / "eval" / "results.md").read_text(encoding="utf-8"), encoding="utf-8")
    write_section("diagnosis-dev", read_sections(path)["diagnosis-dev"], path)
    assert path.read_text(encoding="utf-8") == (ROOT / "eval" / "results.md").read_text(encoding="utf-8")
