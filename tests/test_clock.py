"""B1: the committed demo gives the same diagnosis on any date.

Judging runs 12 to 16 December 2026; the committed practice is dated early November 2026. Each run below
pins every Python clock (datetime.now/utcnow/today, date.today, time.time) before stepwise is imported,
in a fresh process, so a stray wall-clock read anywhere in the diagnose path would change the output.
"""

import subprocess
import sys
import textwrap

import pytest

from conftest import ROOT

RUNNER = textwrap.dedent('''
    import datetime as _dt, sys, time
    fake = _dt.datetime.fromisoformat(sys.argv[1]).replace(tzinfo=_dt.timezone.utc)

    class FakeDateTime(_dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return fake.astimezone(tz) if tz else fake.replace(tzinfo=None)

        @classmethod
        def utcnow(cls):
            return fake.replace(tzinfo=None)

        @classmethod
        def today(cls):
            return fake.replace(tzinfo=None)

    class FakeDate(_dt.date):
        @classmethod
        def today(cls):
            return fake.date()

    _dt.datetime, _dt.date = FakeDateTime, FakeDate
    time.time = lambda: fake.timestamp()
    assert _dt.datetime.now().date() == fake.date()
    from stepwise.cli import main
    sys.exit(main(sys.argv[2:]))
''')


def diagnose_at(tmp_path, store_copy, when):
    runner = tmp_path / "pinned_clock.py"
    runner.write_text(RUNNER, encoding="utf-8")
    store = store_copy("student_single_gap.rl")
    args = [sys.executable, str(runner), when] if when else [sys.executable, "-m", "stepwise"]
    out = subprocess.run(args + ["diagnose", "--store", store], cwd=ROOT, capture_output=True, text=True,
                         encoding="utf-8", timeout=300)
    assert out.returncode == 0, out.stderr
    return out.stdout.replace(store, "<store>")


@pytest.fixture(scope="module")
def unpinned(tmp_path_factory):
    import shutil
    tmp = tmp_path_factory.mktemp("unpinned")
    shutil.copyfile(ROOT / "stores" / "student_single_gap.rl", tmp / "student_single_gap.rl")
    return diagnose_at(tmp, lambda name: str(tmp / name), None)


@pytest.mark.parametrize("when", ["2026-12-16", "2027-06-01"])
def test_headline_diagnosis_does_not_depend_on_the_date(tmp_path, store_copy, unpinned, when):
    out = diagnose_at(tmp_path, store_copy, when)
    assert "Root cause: sub_regroup" in out
    assert "path: long_division -> sub_regroup" in out
    assert "evidence dev-18-a038:e0" in out
    assert "As of 2026-11-0" in out and "(not today's date)" in out
    assert out == unpinned
