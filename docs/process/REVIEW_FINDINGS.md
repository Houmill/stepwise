# Review findings (Phase A of STEPWISE_REVIEW_PROMPT.md)

Investigation only, 2026-11-25, at commit `f4d6eca`. No file under `src/`, `web/` or `queries/` was changed. Every
check ran on copies of the committed stores (scratch directory) or on in-memory stores built from `data/synth/dev`.
Truth files were read only by the investigation scripts, never loaded into a store. No test split was run.

## A1. Staleness clock — wall clock NOT used (suspicion refuted)

**What `stale_days` compares against.** The newest opportunity in the window is compared with the `as_of` passed to
`judge()` (`src/stepwise/rules/mastery.py:103-106`). That `as_of` is the `ended_at` of the attempt just imported
(`src/stepwise/graph/importer.py:353`: `recompute_mastery(conn, ja.student, ja.ended_at, ...)`), raised to the newest
`as_of` already held by the student's judgements (`mastery.py`, `latest = max([as_of] + ...)`). So staleness is
measured against **the student's newest event at the time of import**, and the result is stored in the Mastery node.
`diagnose`, `query` and `teacher-report` only read stored Mastery nodes and never recompute.

No product code reads the wall clock for a judgement:
`grep -rnE "stale|utcnow|datetime\.now|time\.time|now\(|today" src/stepwise queries eval` finds only
`date.today()` in the curriculum builder (the "retrieved" date in ATTRIBUTION.md) and `time.time()` for run timings
in `eval/`. No query uses a Cypher clock function (`datetime()`, `date()`, `timestamp()`).

**Simulated clock.** A wrapper that pins `datetime.now/utcnow/today`, `date.today` and `time.time` to a fixed date,
then calls `stepwise.cli.main` (scratch `a1/fakeclock.py`), was run on three copies of
`stores/student_single_gap.rl`:

```
== real exit=0
== 2026-12-16 exit=0
== 2027-06-01 exit=0
[clock pinned: datetime.now() = 2026-12-16T00:00:00, time.time() = 1797379200.0]
== diff real vs 2026-12-16:
IDENTICAL
== diff real vs 2027-06-01:
IDENTICAL
```

The headline survives unchanged: `Root cause: sub_regroup`, `path: long_division -> sub_regroup`, `first-entry
accuracy 58% on its last 12 opportunities (up to 2026-11-05 10:04)`, same evidence entries, same next problem.

**Related observations (not what the reviewer suspected).**
- The opposite effect exists: a judgement never ages on the wall clock. A teacher opening the store in June 2027
  sees the November 2026 judgement as current. The output already dates each cause ("up to 2026-11-05 10:04"), but
  there is no single "as of" line for the whole diagnosis.
- Staleness never fires in the classic dev data: all dev practice falls within 2026-11-02 to 2026-11-08, and the
  class store holds 0 `unknown` versions with 6 or more opportunities. The rule is covered by
  `tests/test_rules.py::test_stale_evidence_is_unknown` and exercised by the `irregular` simulator variant (tracking
  trials), not by the headline tables.

## A2. Python version — relate-db supports 3.9; our package refuses it (suspicion confirmed, with a twist)

- `relate-db` 1.2.0 ships `cp39-abi3` wheels; metadata `Requires-Python: >=3.9`, classifiers 3.9 to 3.12
  (`pip download relate-db==1.2.0 --python-version 3.9` succeeded; for 3.8: `No matching distribution found`).
- Stock macOS here: `/usr/bin/python3` is Python 3.9.6.
- README quick start, run verbatim from a fresh clone with only the system Python on `PATH`:
  - line 1 (`git clone`) works; line 2 (`python3 -m venv .venv && source .venv/bin/activate`) works, venv is 3.9.6;
    `python -m pip install -U pip` works;
  - **fails at line 3, `pip install -e .`:**
    `ERROR: Package 'stepwise' requires a different Python: 3.9.6 not in '>=3.10'`;
  - line 4 (`cp ...`) works; line 5 (`python -m stepwise diagnose --store work.rl`) fails with
    `.../.venv/bin/python: No module named stepwise`, exit 1.
  - The README paragraph under the block does warn that macOS's 3.9 is too old and gives the `python3.11` and `uv`
    alternatives, but only after the block a judge will paste.
- **The code itself runs on 3.9.** In a clean 3.9.6 venv (`pip install pytest relate-db==1.2.0`, then
  `pip install --no-deps --ignore-requires-python -e .`): `diagnose` prints the same headline, and the whole suite
  passes: `444 passed in 36.36s`. (A first attempt with `--ignore-requires-python` on all dependencies pulled
  pytest 9.2 / pluggy 1.7 / iniconfig, which need 3.10 and failed at import; that was an install artefact, not our code.)
- The optional `live` extra needs 3.10: `anthropic` 2.14.0 has `Requires-Python: >=3.10`, and no `anthropic>=2.13`
  exists for 3.9.
- CI tests only Python 3.11 (`.github/workflows/ci.yml`). `tests/test_docs.py` asserts the README says "Python 3.10+"
  and checks only the last two quick-start lines, run with the test's own interpreter, not the block from a clean clone.

## A3. Baseline A — does not *always* name a skill, but names almost anything (suspicion largely confirmed)

`eval/baselines.py::baseline_a` names every skill whose all-time first-entry accuracy is below
`mastered_min_accuracy` (0.85), lowest first, with no minimum number of opportunities and no window. On the 12 dev
students without a planted gap (careless, clean, slow, thin):

```
dev-05  clean     A names 0: []
dev-06  careless  A names 7: ['add_carry 3/6', 'mult_facts_high 25/37', 'sub_no_regroup 41/58']
dev-07  careless  A names 5: ['quotient_estimate 30/41', 'place_value 25/34', 'sub_no_regroup 46/57']
dev-09  thin      A names 3: ['sub_regroup 1/4', 'mult_facts_high 1/2', 'sub_no_regroup 2/3']
dev-12  careless  A names 6: ['zero_in_quotient 1/3', 'add_carry 1/2', 'quotient_estimate 34/52']
dev-13  thin      A names 3: ['sub_regroup 0/1', 'remainder 2/3', 'mult_facts_low 5/6']
dev-17  careless  A names 2: ['place_value 25/31', 'mult_facts_high 30/36']
dev-19  careless  A names 3: ['partial_products 17/21', 'sub_regroup 41/49', 'quotient_estimate 48/57']
dev-21  clean     A names 1: ['zero_in_quotient 5/6']
dev-26  thin      A names 2: ['sub_regroup 1/6', 'sub_no_regroup 8/10']
dev-27  clean     A names 0: []
dev-29  slow      A names 1: ['place_value 26/33']
Baseline A names at least one skill for 10 of 12 no-gap/thin dev students
```

So Baseline A's FP (78%, 7 of 9 on dev) and abstention (0 of 3) follow from its definition: its threshold is the
*mastered* cutoff rather than the *struggling* one, and one wrong entry out of one counts (`sub_regroup 0/1`). The
graph method differs from it in three ways at once (statuses with a 6-opportunity minimum and window, the
struggling threshold, and the REQUIRES path), so the current comparison does not isolate the path.

## A4. What the agent metric measures — same graph diagnosis for every policy (suspicion confirmed)

`src/stepwise/agent/session.py::run_session`, after every problem and for every policy:
`top = diagnose(conn, alias).top` and `correct = top[0] in gaps`. The policy's only output is the next problem
(`policy.decide(view, ...)`). `eval/agents.py::run_agents` scores `problems_to_stable` on those flags. So
graph-rules, baseline-rules, random and fixed-sequence are all judged by the graph `root_cause`; the baseline policy
is a different *problem chooser*, not a no-graph diagnosis. "Problems to stable diagnosis" therefore measures how
fast a problem sequence feeds the graph diagnosis enough evidence. Two more asymmetries:
`BaselineRulesPolicy.order` cycles over 3 procedures, while `RandomPolicy` draws from all 7, and the simulator never
plants a gap in the 4 later procedures' sub-skills (`GAP_CANDIDATES`, `synth/generator.py:58`), which is why random
falls to 9/18 (see IMPROVEMENT_LOG, Loop C).

## A5. Path depth — not mostly one hop; the simulator propagates gaps (suspicion refuted)

Over dev (30 students, rules r5), depth = hops from the struggling skill where the path starts (often a
whole-procedure skill such as `long_division`) to the named cause:

```
REQUIRES graph: longest path 3 ; full root-to-leaf path lengths: [(1, 6), (2, 10), (3, 7)]
dev top-1 cause depth: [(0, 2), (1, 8), (2, 8), (3, 2)]
dev all named causes depth: [(0, 2), (1, 17), (2, 11), (3, 2)]
dev root_cause rows with a cause, by cause depth: [(0, 32), (1, 33), (2, 20), (3, 2)]
```

10 of 20 top-1 causes are two or more hops; 2 are three hops, both correct and already in dev:
`dev-22` (gap `mult_facts_low`): `long_division -> quotient_estimate -> mult_facts_high -> mult_facts_low`;
`dev-23` (gaps `quotient_estimate`, `mult_facts_low`): the same path. The three-hop chain is the longest the
authored graph has. Depth 0 means the struggling skill is itself the cause (no prerequisite weaker).

The simulator is not independent per skill: `synth/generator.py::effective` multiplies each skill's level by
`1 - PROPAGATION * (1 - p_prereq)` for each prerequisite, `PROPAGATION = 0.25`. For dev-22's truth file:
`mult_facts_low` gap 0.35 → `mult_facts_high` (level strong, 0.97) effective 0.8124, `mult_carry` 0.8124,
`quotient_estimate` 0.9245. This is the circularity the README already states: the generator assumes weak
prerequisites cause errors above them, and the diagnosis looks for exactly that.

## A6. Mastery version count — 84% repeat the same status; caused by r5 (suspicion confirmed)

On a copy of `stores/class.rl`:

```
students 30; Mastery nodes 5528 (rules_version ['r5'])
first versions (no SUPERSEDES) 400; later versions 5128
  later versions with the SAME status as predecessor: 4304 (83.9%)
  later versions with a CHANGED status:               824 (16.1%)
  same-status renewals by status: [('mastered', 1705), ('developing', 968), ('struggling', 902), ('unknown', 729)]
```

400 first versions + 824 status changes = **1,224**, exactly the class-store Mastery count logged under r4, before
r5 (IMPROVEMENT_LOG, "Judgements cite newer practice: rules r5": "1,224 to 5,528 Mastery nodes"). So all 4,304
same-status versions come from the r5 renewal rule (`mastery.py::unchanged`: a new version when status, evidence
set, opportunities, accuracy or repeated error changes). They differ from their predecessor in window evidence and
the numbers computed from it, not in status.

## A7. Data licences — every row is from Open data and carries CC BY 4.0 (no gated rows)

**Download.** All five row types were filtered from one download, the Knowledge Graph full export v1.17.0
(`data/curriculum/raw/nodes.jsonl`, 367 MB, and `relationships.jsonl`, 626 MB; git-ignored), named in
ATTRIBUTION.md. Learning Commons' local-files page says the export holds "all open datasets" and "These files don't
include gated datasets" (docs.learningcommons.org/knowledge-graph/using-knowledge-graph/local-files). Gated data is
only obtainable by an organisation request in the Dataset catalog, which was never made.

**Per row type** (slice rows; licence and attribution looked up for every row in the raw export):

| Row type | Rows | Dataset (catalog label) | `author` | Licence on row | Attribution statement on row |
|---|---|---|---|---|---|
| standard | 52 | US academic standards (Open) | Common Good Learning Tools | CC BY 4.0 | "Knowledge Graph is provided by Learning Commons under the CC BY-4.0 license. Common Core Mathematics standards provided by Common Good Learning Tools available at https://corestandards.org/wp-content/uploads/2023/09/Math_Standards1.pdf." (all 52 identical) |
| buildsTowards | 91 | Math Coherence Map, Student Achievement Partners (Open) | Student Achievement Partners | CC BY 4.0 (Learning Commons' licence) | "... Learning Commons received learning progressions under CC0 from Student Achievement Partners." |
| learningComponent | 59 | Math learning components, Achievement Network (Open) | Achievement Network | CC BY 4.0 | "... Learning Commons received learning components under CC BY-4.0 from Achievement Network." |
| lesson | 258 rows, 246 lessons (12 aligned to two standards) | IM v.360 (Mixed: scope and sequence Open; instructional and assessment materials Gated) | Illustrative Mathematics | CC BY 4.0 | "... Learning Commons received the scope and sequence of the Illustrative Mathematics 360 curriculum under CC BY-4.0 from Illustrative Mathematics." |
| misconception | 29 | Eedi Misconceptions Graph (Open) | Eedi Ltd. | CC BY 4.0 | "... \"Eedi Misconceptions Graph v1.0\" (c) 2026 Eedi Ltd., licensed under CC BY 4.0 and available at https://www.eedi.com." |

Every lesson row is IM 360 scope and sequence: `courseCode` `im360:2/3/4/5/6/Acc6/Alg1+`, and the slice keeps only
name, ordinal, unit, section and position, no lesson content. Every lesson row carries the scope-and-sequence
attribution. Nothing from gated material is present; nothing needs removing.

**ATTRIBUTION.md against D6.**

| D6 requirement | Status now |
|---|---|
| Knowledge Graph: CC BY 4.0, licence link, version, note that data was filtered | Met (link, v1.17.0, "filtered slice", retrieval date 2026-11-24) |
| Coherence Map: CC0, credited as courtesy | Met in the licence bullet and the carried statement; could name the Math Coherence Map by name |
| ANet learning components: CC BY 4.0 | Met |
| Eedi: "Eedi Misconceptions Graph v1.0 (c) 2026 Eedi Ltd." with link to eedi.com | Met in the carried statement (the exact string is in the data). Learning Commons' Eedi page words it "Licensed under CC BY 4.0. Copyright © 2026 Eedi Ltd."; quoting both is safest |
| IM: only Open rows | Met; not yet stated explicitly that only the Open scope and sequence is used |
| Standards: licence and attribution of the rows used | Carried statement listed; a per-type table (as above) is not in the file yet |
| README data section | Not checked line by line yet (D6) |

Not read: Learning Commons' licence and terms-of-use pages (docs.learningcommons.org/knowledge-graph/resources/license
and /terms-of-use). D6 should read them before final wording.

## Summary

| Item | Suspicion | Result | Evidence | Proposed action |
|---|---|---|---|---|
| A1 | Staleness uses the wall clock; on 16 Dec everything becomes unknown | **Refuted** | `importer.py:353` passes the attempt's `ended_at`; no clock read in product code; diagnose identical at 2026-12-16 and 2027-06-01 | B1 mostly moot. Keep the cheap part: the frozen-clock regression test (never-cut item). Drop `--now` and the default change. Ask the author whether to add one "as of <date>" line to diagnose/report, since judgements never age on the wall clock |
| A2 | Quick start fails on stock macOS Python 3.9 | **Confirmed**, but only our own `requires-python` blocks it | `pip install -e .` → `requires a different Python: 3.9.6 not in '>=3.10'`; relate-db needs ≥3.9; full suite passes on 3.9.6 (444 passed) | B2 first branch: lower `requires-python` to `>=3.9`, add 3.9 to the CI matrix, keep `live` extra noted as 3.10+; README says 3.9+; add the fresh-clone quick-start CI job with commands extracted from the README |
| A3 | Baseline A always names a skill, so its FP is high by construction | **Largely confirmed** (10 of 12 no-gap/thin dev students; 2 clean students get nothing) | `baselines.py`: threshold 0.85, no evidence minimum | C1: add "same statuses, no paths" ablation and a thresholded Baseline A; relabel the original "names any skill below mastered" |
| A4 | Agent metric scores every policy with the same graph diagnosis | **Confirmed** | `session.py`: `top = diagnose(conn, alias).top` for all policies | C5 as planned (targeting, learning gain); state in README that policies differ only in problem choice |
| A5 | Paths are nearly all one hop; simulator treats skills independently | **Refuted** on both | 10 of 20 dev top-1 causes ≥2 hops, 2 are 3 hops (dev-22, dev-23); `PROPAGATION = 0.25` | C3 multi-hop part: no construction needed; use dev-22 as the second worked example. Keep the circularity statement. The procedure-inclusion decision in C3 is still needed |
| A6 | Most Mastery versions repeat the same status | **Confirmed**, 4,304 of 5,128 (83.9%) | 400 + 824 = 1,224 = r4 count | E5 stays a candidate (ask first; touches rule 6 and rule 5's "evidence" meaning) |
| A7 | Some rows may come from gated or unlicensed downloads | **Refuted**: all from the Open-only full export, all CC BY 4.0, lessons are IM 360 scope and sequence only | raw lookup of all 5 row types; Learning Commons local-files page | D6: add a per-source table to ATTRIBUTION.md and the README, name the Coherence Map and the Open IM scope and sequence explicitly, quote Eedi's catalog wording too, read the LC licence and terms pages |
