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


def test_judgement_wording_says_when_not_last_n(store_copy):
    """A judgement is renewed only when its status changes, so its evidence can predate newer practice:
    the wording must give the time it was judged, never claim to be "the last N" opportunities."""
    from stepwise.diagnosis import format_diagnosis, judged_at

    with open_store(store_copy("student_single_gap.rl"), read_only=True) as c:
        d = diagnose(c, alias_of(c))
        text = format_diagnosis(d)
    with open_store(store_copy("class.rl"), read_only=True) as c:
        html = build_report(c, "Class report (synthetic students)")
    stamp = judged_at(d.causes[0].as_of)
    assert re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", stamp)
    assert f"judged {stamp} (renewed only when the status changes)" in text
    assert "its last" not in text
    assert "of the last" not in html and "(judged " in html
    assert judged_at("2026-11-02") == "2026-11-02"
