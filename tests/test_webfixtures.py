"""The committed browser fixtures are what the Python engines produce now (else the TS tests check stale data)."""

import json

from stepwise.webfixtures import build

from conftest import ROOT


def test_committed_fixtures_match_python_engines():
    committed = json.loads((ROOT / "web" / "src" / "fixtures" / "engine_fixtures.json").read_text(encoding="utf-8"))
    assert committed == json.loads(json.dumps(build(), sort_keys=True)), "run `make fixtures`"
