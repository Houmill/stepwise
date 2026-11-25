"""C3: addition and decimals are experimental (outside the evaluated splits), and every surface says so."""

import re

from conftest import ROOT

from stepwise.cli import main
from stepwise.procedures import all_procedures, procedure_list
from stepwise.synth.variants import EVALUATED_PROCEDURES, SPLITS, registry_for

EXPERIMENTAL = {"addition", "decimals"}


def test_flag_matches_the_decision():
    assert {p.id for p in all_procedures() if p.experimental} == EXPERIMENTAL


def test_evaluated_splits_hold_no_experimental_procedure():
    for split in ("dev", "test", "test2", "final"):
        assert not EXPERIMENTAL & set(registry_for(SPLITS[split][0])), split
    assert set(EVALUATED_PROCEDURES) == {p.id for p in all_procedures()} - EXPERIMENTAL


def test_browser_menu_marks_exactly_the_experimental_procedures():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    options = dict(re.findall(r'<option value="([a-z_]+)">([^<]+)</option>', html.split('id="procedure"')[1].split("</select>")[0]))
    assert set(options) == {p.id for p in all_procedures()}
    assert {pid for pid, label in options.items() if "(experimental)" in label} == EXPERIMENTAL


def test_cli_marks_them(capsys):
    assert procedure_list().count("(experimental)") == 2
    main(["show-steps", "addition", "456", "278"])
    assert "experimental procedure" in capsys.readouterr().out
    main(["show-steps", "subtraction", "503", "178"])
    assert "experimental" not in capsys.readouterr().out


def _flat(text: str) -> str:
    return " ".join(text.replace("> ", " ").replace("**Result.**", "").split())


def test_headline_is_the_same_sentence_in_readme_and_report():
    from stepwise.headline import HEADLINE
    from stepwise.report.teacher import render
    assert HEADLINE in _flat((ROOT / "README.md").read_text(encoding="utf-8"))
    html = render({"students": [], "blockers": [], "as_of": None, "lessons": {}})
    assert HEADLINE in html


def test_report_footer_credits_every_source():
    from stepwise.report.teacher import render
    html = render({"students": [], "blockers": [], "as_of": None, "lessons": {}})
    for credit in ("Learning Commons Knowledge Graph v1.17.0", "Common Good Learning Tools", "Achievement Network",
                   "Illustrative Mathematics 360", "Eedi Misconceptions Graph v1.0", "(c) 2026 Eedi Ltd.",
                   "https://www.eedi.com", "creativecommons.org/licenses/by/4.0", "Student Achievement Partners (CC0)"):
        assert credit in html, credit
