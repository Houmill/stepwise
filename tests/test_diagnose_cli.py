"""`diagnose`: which sub-skills it calls unknown, and when a recorded agent decision is replayed."""

import json

from stepwise import cli
from stepwise.agent import llm
from stepwise.agent.tools import GraphView
from stepwise.diagnosis import diagnose
from stepwise.graph.store import open_store


def test_unknown_lists_only_skills_of_practised_procedures(store_copy):
    with open_store(store_copy("student_thin_data.rl"), read_only=True) as c:
        d = diagnose(c, "dev-09")
    assert d.practised == ["long_division", "subtraction"]
    assert "sub_regroup" in d.unknown and "remainder" in d.unknown
    assert not [s for s in d.unknown if s.startswith(("dec_", "frac_", "add_"))]


def test_teacher_store_finds_the_same_practised_procedures(store_copy):
    with open_store(store_copy("student_thin_data.rl"), read_only=True) as c:
        student = diagnose(c, "dev-09")
    with open_store(store_copy("class.rl"), read_only=True) as c:
        teacher = diagnose(c, "dev-09")
    assert teacher.practised == student.practised and teacher.unknown == student.unknown


def _recording(tmp_path, monkeypatch, observation):
    monkeypatch.setattr(llm, "RECORDED", tmp_path)
    (tmp_path / "diagnose").mkdir()
    (tmp_path / "diagnose" / "dev-18.json").write_text(json.dumps({
        "label": "LLM graph agent (test, live)", "observation": observation, "procedure": "subtraction",
        "constraints": {"needs_regroup": "one"}, "target_skill": "sub_regroup", "rationale": "recorded"}),
        encoding="utf-8")


def test_recorded_decision_is_replayed_on_the_data_it_was_made_on(store_copy, tmp_path, monkeypatch):
    with open_store(store_copy("student_single_gap.rl"), read_only=True) as c:
        _recording(tmp_path, monkeypatch, llm.digest(GraphView(c, "dev-18").observation()))
        label, d, v = cli.next_problem(c, "dev-18", live=False)
    assert "RECORDED decision" in label and d.rationale == "recorded" and v.accepted


def test_recorded_decision_for_other_data_is_not_replayed(store_copy, tmp_path, monkeypatch):
    _recording(tmp_path, monkeypatch, "0000000000000000")
    with open_store(store_copy("student_single_gap.rl"), read_only=True) as c:
        label, d, v = cli.next_problem(c, "dev-18", live=False)
    assert "RECORDED" not in label and "made on different data" in label and d.rationale != "recorded"


def test_unknown_alias_is_an_error(store_copy):
    import pytest
    with pytest.raises(SystemExit, match="no student 'nobody'"):
        cli.main(["diagnose", "--store", store_copy("student_single_gap.rl"), "--alias", "nobody"])


def test_captured_data_is_not_called_synthetic(tmp_path, capsys):
    from stepwise.graph.importer import import_events, read_events
    from stepwise.synth.generator import SYNTH_DIR
    events = read_events(SYNTH_DIR / "dev" / "dev-18.jsonl")[:120]
    for e in events:
        if e["type"] == "attempt_start":
            e["mode"] = "captured"
    store = str(tmp_path / "mine.rl")
    with open_store(store) as c:
        import_events(c, events)
    cli.main(["diagnose", "--store", store, "--no-agent"])
    out = capsys.readouterr().out
    assert "captured in the practice tool" in out and "synthetic" not in out


def test_bad_input_gives_one_line_not_a_traceback(tmp_path, capsys):
    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"type": "attempt_start", "attempt_id": "a1", "student": "x-01", '
                   '"problem": {"procedure": "subtraction", "operands": [52, 17]}}\n', encoding="utf-8")
    assert cli.main(["import-session", str(bad), "--store", str(tmp_path / "s.rl")]) == 2
    assert cli.main(["diagnose", "--store", str(tmp_path / "missing.rl")]) == 2
    assert cli.main(["show-steps", "subtraction", "5", "900000000"]) == 2
    assert cli.main(["show-steps", "fraction_addsub", "1/2", "1/3"]) == 2
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 4 and all(line.startswith("error: ") for line in err)
    assert "whole numbers" in err[3]
    assert "missing 'at'" in err[0] and "store not found" in err[1]
