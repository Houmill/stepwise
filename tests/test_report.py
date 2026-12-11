"""Teacher report: every judgement listed links to evidence."""

import re

from conftest import alias_of
from stepwise.diagnosis import diagnose
from stepwise.graph.store import open_store
from stepwise.report.teacher import build_report, gather, judgements, render


def test_every_judgement_has_evidence(store_copy):
    with open_store(store_copy("class.rl"), read_only=True) as c:
        data = gather(c)
        html = render(data, "Class report (synthetic students)")
    js = judgements(data)
    assert len(js) > 50
    missing = [j for j in js if not j["evidence"]]
    assert missing == []
    anchors = set(re.findall(r"id=['\"]([^'\"]+)['\"]", html))
    links = set(re.findall(r"href=['\"]#([^'\"]+)['\"]", html))
    assert any(l.startswith("ev-") for l in links)
    assert links <= anchors, sorted(links - anchors)[:5]


def test_report_sections_and_wording(store_copy):
    with open_store(store_copy("student_single_gap.rl"), read_only=True) as c:
        example = alias_of(c)
    with open_store(store_copy("class.rl"), read_only=True) as c:
        html = build_report(c, "Class report (synthetic students)")
        d = diagnose(c, example)
    assert "Who needs help" in html and "blocking the class" in html
    assert "synthetic" in html.lower()
    assert d.top and d.top[0] == "sub_regroup"
    assert "sub_regroup" in html
    # The judgement sentence: how many of the last N first attempts were wrong, up to when.
    said = re.findall(r"(\d+) of the last (\d+) first attempts on [^<]+? steps were wrong"
                      r"(?:, most often E_[A-Z_]+)? \(up to \d{4}-\d\d-\d\d \d\d:\d\d\)\.", html)
    assert len(said) > 10 and all(0 < int(w) <= int(n) for w, n in said)
    # Timelines collapse renewals into one run per status, each with the entry count of its latest version.
    assert re.search(r"Timeline of [a-z_]+: .*renewed \d+ times?, latest on [1-9]\d* entr", html)
    assert "latest on 0 entries" not in html


def test_in_brief_groups_follow_each_students_next_step(store_copy):
    """The summary groups every student with a named gap by the skill their next step practises, exactly once;
    the long per-student part is folded and still reachable from every link."""
    from stepwise.report.teacher import next_step_groups
    with open_store(store_copy("class.rl"), read_only=True) as c:
        data = gather(c)
        html = render(data, "t")
    groups = next_step_groups(data)
    first = {s["help"]["alias"]: s["diagnosis"].causes[0].skill
             for s in data["students"] if not s.get("stale") and s["diagnosis"].causes}
    grouped = [(a, g["skill"]) for g in groups for a in g["students"]]
    assert sorted(grouped) == sorted(first.items())
    assert [len(g["students"]) for g in groups] == sorted((len(g["students"]) for g in groups), reverse=True)
    assert html.index("Today in brief") < html.index("Who needs help") < html.index("<details id='per-student'>")
    assert f"{len(first)} of " in html.split("Who needs help")[0]


def test_judgement_wording_and_timeline(store_copy):
    """Judgements are renewed with newer practice, so "last N ... (up to <time>)" is true; the timeline
    collapses renewals of one status into a single run."""
    from stepwise.diagnosis import format_diagnosis, judged_at
    from stepwise.report.teacher import status_runs

    with open_store(store_copy("student_single_gap.rl"), read_only=True) as c:
        d = diagnose(c, alias_of(c))
        text = format_diagnosis(d)
    stamp = judged_at(d.causes[0].as_of)
    assert re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", stamp)
    assert f"on its last {d.causes[0].opportunities} opportunities (up to {stamp})" in text
    assert judged_at("2026-11-02") == "2026-11-02"
    tl = [{"status": "unknown", "as_of": "2026-11-01T10:00:00Z", "evidence": 1},
          {"status": "struggling", "as_of": "2026-11-02T10:00:00Z", "evidence": 7},
          {"status": "struggling", "as_of": "2026-11-03T10:00:00Z", "evidence": 9},
          {"status": "struggling", "as_of": "2026-11-04T10:00:00Z", "evidence": 12}]
    assert status_runs(tl) == [
        {"status": "unknown", "text": "2026-11-01, latest on 1 entry"},
        {"status": "struggling", "text": "2026-11-02 to 2026-11-04, renewed 2 times, latest on 12 entries"}]


def test_a_student_who_stopped_practising_is_not_enough_evidence(tmp_path):
    """Rule 4 in the class: judgements far older than the class's newest practice are not shown as today's."""
    import json
    from stepwise.graph.importer import import_events, read_events
    from stepwise.report.summary import export_summary, import_summary
    from stepwise.synth.generator import SYNTH_DIR
    sums = []
    for alias in ("dev-11", "dev-18"):
        with open_store(":memory:") as c:
            import_events(c, read_events(SYNTH_DIR / "dev" / f"{alias}.jsonl"))
            sums.append(export_summary(c, alias))
    # dev-18 practised a year earlier
    sums[1] = json.loads(json.dumps(sums[1]).replace('"2026-', '"2025-'))
    with open_store(str(tmp_path / "class.rl")) as t:
        for s in sums:
            import_summary(t, s)
        data = gather(t)
        html = render(data, "t")
    assert all("dev-18" not in b["students"] for b in data["blockers"])
    assert "dev-18</a></td>" not in html  # not in "who needs help today"
    assert "no practice since 2025-" in html


def test_report_counts_only_what_the_diagnosis_names(store_copy):
    """Rules r6: a skill the diagnosis holds back (recent errors, not across all practice) is watched, not listed as a
    struggling prerequisite or a class blocker. dev-17 is careless with no gap; its place_value cluster is held back."""
    with open_store(store_copy("class.rl"), read_only=True) as c:
        data = gather(c)
        html = render(data, "Class report (synthetic students)")
    students = {s["help"]["alias"]: s for s in data["students"]}
    held = {a: {k.skill for k in s["diagnosis"].recent_only} for a, s in students.items()}
    assert "place_value" in held["dev-17"] and students["dev-17"]["help"]["prerequisites"] == []
    help_table = html.split("<h2>What is blocking")[0]
    assert "href='#st-dev-17'>dev-17</a>" not in help_table
    for b in data["blockers"]:
        assert not [a for a in b["students"] if b["skill"] in held.get(a, ())], b["skill"]
    for a, s in students.items():
        assert not set(s["help"]["prerequisites"]) & held.get(a, set()), a
    assert "Watch place_value: recent errors cluster there" in html
