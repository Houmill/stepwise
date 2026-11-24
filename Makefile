PY ?= .venv/bin/python

.PHONY: test eval agents stores fixtures web e2e report verify verify-cli

test:            ## Python tests
	$(PY) -m pytest -q
eval:            ## diagnosis evaluation on dev
	$(PY) -m eval.run --split dev
agents:          ## agent comparison on dev
	$(PY) -m eval.run --split dev --agents --no-diagnosis
stores:          ## rebuild the committed stores
	$(PY) -m stepwise build-stores --split dev
fixtures:        ## TypeScript/Python shared engine fixtures
	$(PY) -m stepwise export-web-fixtures
web:             ## build and test the browser tool
	cd web && npm ci && npm run build && npm test
e2e:             ## scripted browser test (PW_CHANNEL=chrome to use installed Chrome)
	cd web && npm run e2e
report:          ## teacher report from a copy of the class store
	cp stores/class.rl class.tmp.rl && $(PY) -m stepwise teacher-report --store class.tmp.rl -o report.html; rm -f class.tmp.rl
verify:          ## Relate VERIFY evidence
	$(PY) scripts/verify_relate.py
verify-cli:      ## CLI and MCP server give the same rows as Python (needs the relate CLI)
	$(PY) scripts/verify_relate_cli.py
