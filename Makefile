PY ?= .venv/bin/python

.PHONY: test test-all data eval policies stores fixtures web e2e variants report verify verify-cli

test:            ## Python tests (the fast ones; `make test-all` before a push)
	$(PY) -m pytest -q
test-all:        ## every Python test, including the slow whole-split checks
	$(PY) -m pytest -q --slow
data:            ## regenerate test, test2, final and classroom from their seeds; check against data/MANIFEST.sha256
	$(PY) scripts/make_data.py
eval:            ## diagnosis evaluation on dev
	$(PY) -m eval.run --split dev
policies:        ## next-problem policy comparison on dev
	$(PY) -m eval.run --split dev --policies --no-diagnosis
stores:          ## rebuild the committed stores
	$(PY) -m stepwise build-stores --split dev
fixtures:        ## TypeScript/Python shared engine fixtures
	$(PY) -m stepwise export-web-fixtures
web:             ## build and test the browser tool
	cd web && npm ci && npm run build && npm test
e2e:             ## scripted browser test (PW_CHANNEL=chrome to use installed Chrome)
	cd web && npm run e2e
variants:        ## regenerate the simulator-variant splits (tuning -a, held-out -b; used by eval.agents --learning-gain)
	for s in base learning offgraph noisy irregular; do for h in a b; do $(PY) -m stepwise generate --split $$s-$$h; done; done
report:          ## teacher report from a copy of the class store
	cp stores/class.rl class.tmp.rl && $(PY) -m stepwise teacher-report --store class.tmp.rl -o report.html; rm -f class.tmp.rl
verify:          ## Relate VERIFY evidence
	$(PY) scripts/verify_relate.py
verify-cli:      ## CLI and MCP server give the same rows as Python (needs the relate CLI)
	$(PY) scripts/verify_relate_cli.py
