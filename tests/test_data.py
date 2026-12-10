"""D5: held-out splits are regenerated from their seeds and must match the evaluated files byte for byte."""

import hashlib
import subprocess

from conftest import ROOT

from stepwise.synth.variants import generate_split

MANIFEST = ROOT / "data" / "MANIFEST.sha256"


def manifest():
    return dict(reversed(line.split("  ", 1)) for line in MANIFEST.read_text(encoding="utf-8").splitlines())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_manifest_covers_every_student_of_the_six_splits():
    m = manifest()
    assert len(m) == 2 * (30 + 30 + 30 + 240 + 240 + 240)


def test_regenerated_held_out_splits_match_the_evaluated_files(tmp_path):
    m = manifest()
    for split in ("test", "test2", "final", "classroom", "final2"):
        generate_split(split, synth_dir=tmp_path / "synth", truth_dir=tmp_path / "truth")
        for kind in ("synth", "truth"):
            made = sorted((tmp_path / kind / split).iterdir())
            assert len(made) == (240 if split in ("final", "classroom", "final2") else 30)
            for p in made:
                assert sha(p) == m[f"data/{kind}/{split}/{p.name}"], p.name


def test_committed_files_match_the_manifest_and_only_samples_of_held_out_splits_are_tracked():
    m = manifest()
    tracked = subprocess.run(["git", "ls-files", "data/synth", "data/truth"], cwd=ROOT, capture_output=True,
                             text=True, check=True).stdout.split()
    held_out = [n for n in tracked if n.split("/")[2] in ("test", "test2", "final", "classroom", "final2")]
    assert len(held_out) == 5 * 2 * 5
    for n in tracked:
        if n.split("/")[2] in ("dev", "test", "test2", "final", "classroom", "final2"):
            assert sha(ROOT / n) == m[n], n
