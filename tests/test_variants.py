"""Simulator variants (src/stepwise/synth/variants.py)."""

import filecmp
import json

import pytest

from stepwise.synth import variants as v
from stepwise.synth.generator import Truth

SMALL = 4


def _gen(tmp_path, split, sub="x"):
    return v.generate_split(split, synth_dir=tmp_path / sub / "s", truth_dir=tmp_path / sub / "t", n=SMALL)


def test_classic_split_reproduces_the_committed_dev_files(tmp_path):
    v.generate_split("dev", synth_dir=tmp_path / "s", truth_dir=tmp_path / "t")
    for i in range(1, 31):
        name = f"dev-{i:02d}"
        assert filecmp.cmp(tmp_path / "s" / "dev" / f"{name}.jsonl", f"data/synth/dev/{name}.jsonl", shallow=False)
        assert filecmp.cmp(tmp_path / "t" / "dev" / f"{name}.json", f"data/truth/dev/{name}.json", shallow=False)


@pytest.mark.parametrize("split", ["base-a", "learning-a", "offgraph-a", "noisy-a", "irregular-a", "classroom"])
def test_variants_are_deterministic_and_hold_no_truth(tmp_path, split):
    a, b = _gen(tmp_path, split, "a"), _gen(tmp_path, split, "b")
    assert [t.to_json() for t in a] == [t.to_json() for t in b]
    for f in (tmp_path / "a" / "s" / split).iterdir():
        assert f.read_bytes() == (tmp_path / "b" / "s" / split / f.name).read_bytes()
        for line in f.read_text().splitlines():
            assert not {"gaps", "levels", "effective", "trace", "learning", "hidden_links", "own_bugs", "bug_switches",
                        "school_class"} & set(json.loads(line))
    assert all(t.variant == v.SPLITS[split][0] for t in a)
    assert Truth.from_json(a[0].to_json()).to_json() == a[0].to_json()


def test_tuning_and_held_out_splits_use_different_seeds():
    seeds = [seed for _, seed, _ in v.SPLITS.values()]
    assert len(seeds) == len(set(seeds))
    for name, (variant, _, _) in v.SPLITS.items():
        if name.endswith("-a"):
            assert v.SPLITS[name[:-2] + "-b"][0] == variant


def test_learning_students_close_their_gaps_with_practice(tmp_path):
    truths = v.generate_split("learning-a", synth_dir=tmp_path / "s", truth_dir=tmp_path / "t", n=12)
    learners = [t for t in truths if t.learning and len(t.trace) > 20]
    assert learners
    for t in learners:
        for s in t.learning:
            first, last = t.trace[0]["p"][s], max(x["p"][s] for x in t.trace)
            assert first == t.effective[s] and last > first
            assert t.p_right(s, 0) == pytest.approx(first * (1 - t.slip))


def test_offgraph_hidden_links_are_not_graph_edges(tmp_path):
    from stepwise.curriculum import skills as authored
    edges = set(authored.REQUIRES) | {(b, a) for a, b in authored.REQUIRES}
    for t in _gen(tmp_path, "offgraph-a"):
        assert len(t.hidden_links) == 2
        assert all(tuple(link) not in edges for link in t.hidden_links)


def test_irregular_students_have_long_breaks(tmp_path):
    from datetime import datetime
    truths = v.generate_split("irregular-a", synth_dir=tmp_path / "s", truth_dir=tmp_path / "t", n=12)
    longest = []
    for t in truths:
        days = sorted({json.loads(l)["at"][:10] for l in (tmp_path / "s" / "irregular-a" / f"{t.alias}.jsonl").open()})
        gaps = [(datetime.fromisoformat(b) - datetime.fromisoformat(a)).days for a, b in zip(days, days[1:])]
        longest.append(max(gaps, default=0))
    assert max(longest) > 7
