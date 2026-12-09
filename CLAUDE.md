# CLAUDE.md

Read docs/BUILD_BRIEF.md in full before any work. It is the source of truth. Section 3 rules override everything else.

Also read docs/RELATE_NOTES.md at the start of each session (Relate findings, so nothing is rediscovered twice).

- Python: `.venv/bin/python`, tests with `.venv/bin/pytest -q` (skips tests marked slow; `--slow` runs them too).
- Never open one store from two connections or processes; tests use temp copies.
- Never load `data/truth/` into any store.

CI (GitHub Actions minutes are limited):
- `.github/workflows/ci.yml` runs only on `workflow_dispatch`. Do not add `push` or `pull_request` triggers back.
- Before every push, run the tests locally: `.venv/bin/pytest -q --slow`, and when anything under `web/` changed, the web tests too (`cd web && npm test`, plus `npm run e2e` when the page or the e2e specs changed).
- Never start the CI workflow (`gh workflow run` or any other way) unless the author explicitly asks for it in that session.
- Do not watch CI with `/loop` or repeated `gh run list` checks.
- Leave `.github/workflows/pages.yml` as it is.
