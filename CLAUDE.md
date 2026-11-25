# CLAUDE.md

Read docs/BUILD_BRIEF.md in full before any work. It is the source of truth. Section 3 rules override everything else.

Also read docs/RELATE_NOTES.md at the start of each session (Relate findings, so nothing is rediscovered twice).

- Python: `.venv/bin/python`, tests with `.venv/bin/pytest -q`.
- Never open one store from two connections or processes; tests use temp copies.
- Never load `data/truth/` into any store.
