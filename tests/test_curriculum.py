"""Curriculum slice (real Learning Commons data) and authored sub-skills."""

import json

from stepwise.curriculum import skills
from stepwise.curriculum.learning_commons import load_slice

from conftest import ROOT

def test_slice_has_attribution_and_core_codes():
    standards, builds = load_slice()
    codes = {s["code"] for s in standards}
    assert (ROOT / "data" / "curriculum" / "ATTRIBUTION.md").exists()
    assert "Learning Commons" in (ROOT / "data" / "curriculum" / "ATTRIBUTION.md").read_text()
    assert {"4.NBT.B.4", "4.NBT.B.6"} <= codes
    assert builds and all(b["src"] in codes and b["dst"] in codes for b in builds)


def test_every_subskill_is_part_of_a_real_standard():
    codes = {s["code"] for s in load_slice()[0]}
    for sid, (_, std) in skills.SUBSKILLS.items():
        assert std in codes, (sid, std)


def test_requires_is_acyclic_and_known():
    for a, b in skills.REQUIRES:
        assert a in skills.SUBSKILLS and b in skills.SUBSKILLS
    for s in skills.SUBSKILLS:
        # no path from a prerequisite back to s
        for p in skills.prerequisites(s):
            assert s not in skills.closure(p)


def test_long_division_needs_subtraction_with_regrouping():
    assert "sub_regroup" in skills.closure("long_division")
    assert "mult_facts_high" in skills.closure("long_division")
