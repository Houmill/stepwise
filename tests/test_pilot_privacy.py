"""Raw pilot sessions live in data/pilot/, which is git-ignored and never committed (experiments brief, section 8)."""

import subprocess

from conftest import ROOT


def test_no_file_under_data_pilot_is_tracked():
    out = subprocess.run(["git", "ls-files", "data/pilot"], cwd=ROOT, capture_output=True, text=True, check=True)
    assert out.stdout == ""


def test_data_pilot_is_ignored():
    out = subprocess.run(["git", "check-ignore", "-q", "data/pilot/p01.jsonl"], cwd=ROOT)
    assert out.returncode == 0
