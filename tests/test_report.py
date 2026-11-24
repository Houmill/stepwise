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
