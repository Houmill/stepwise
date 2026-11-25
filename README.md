# Stepwise

**A practice agent that watches *how* a student works through written arithmetic, step by step, stores it as a
graph on the student's own device, traces repeated errors to the earliest missing prerequisite skill, and gives
the teacher a short, evidence-backed list of who needs help with what.**

![Diagnosis of a synthetic student: long division traced to subtraction with regrouping, with evidence entries](docs/media/diagnose.png)

> The curriculum is real open data (Learning Commons Knowledge Graph, Common Core math). **Every student and every
> attempt in this repository is synthetic.** The 26 sub-skills, their prerequisite edges and the error patterns are authored.

## Use case

A teacher marks a long division wrong. The final answer does not say *why*: a wrong times-table fact, a quotient
digit misjudged, or a subtraction that needed regrouping. The same child may be fine at division and stuck on
subtraction, and more division practice will not help.

Stepwise records every box the student fills in (column subtraction, multiplication, long division, adding and
multiplying fractions; column addition and decimals are offered as *experimental*, outside the evaluated splits),
judges each step, and asks the graph where the errors lead. Three things here are relationships, not rows:

- **Skills depend on skills.** `long_division -[:REQUIRES]-> sub_regroup`, each sub-skill `PART_OF` a real
  Common Core standard, standards linked by `BUILDS_TOWARDS` from Learning Commons.
- **Each step exercises one sub-skill.** `(Attempt)-[:HAS_STEP]->(Step)-[:EXERCISES]->(Skill)`, so evidence
  from a *subtraction* problem changes the `sub_regroup` judgement that a *division* diagnosis reads.
- **Each judgement points at its evidence.** `(Mastery)-[:BASED_ON]->(Entry)-[:SHOWS]->(ErrorType)-[:POINTS_TO]->(Skill)`,
  and judgements are never overwritten: `(Mastery)-[:SUPERSEDES]->(Mastery)`.

The root cause is a bounded path query (`queries/root_cause.cypher`): from each struggling skill follow
`REQUIRES*0..8` to the weakest struggling prerequisite, and return the path with the wrong entries behind it.
An agent then picks the next problem from the graph. For the student above it switches from division to
subtraction problems that need regrouping, and a deterministic validator checks every proposal.

Diagnoses link to published curriculum data, all from the same Learning Commons export. Each error type
`MATCHES` the published misconceptions that describe it: 29 from the Eedi Misconceptions Graph, matched by hand
and tested against the simulator (`queries/known_misconceptions.cypher`). Each standard is linked to the
Illustrative Mathematics 360 lessons that teach it (`queries/lessons_for.cypher`). The importer also replays
every known error pattern on each wrong entry; when one reproduces the written value exactly, the entry gets
`(Entry)-[:FITS]->(Misconception)`. For the student above, *"borrowing only affects the digit being subtracted
from"* reproduces 2 of 6 wrong entries exactly; the lesson is Grade 4, Unit 4, Lesson 18.

A deeper case: for dev-22 (planted gap `mult_facts_low`) the path runs three hops, `long_division → quotient_estimate
→ mult_facts_high → mult_facts_low`, through two prerequisites the student is *not* struggling with, down to the
small times tables (6 of the last 12 first entries wrong). On dev, 9 of the 18 correct causes lie two or more hops deep.

## How it uses Relate

| Where | Relate mode | Why that mode |
|---|---|---|
| Student store (`stores/student_*.rl`) | embedded Python (`relate-db` 1.2.0), single-file `.rl` | one file per student, on the student's device; easy to copy and inspect |
| Teacher store (`stores/class.rl`) | single-file `.rl`, built by merging student summaries | a statement cannot read two stores, and the teacher gets judgements and cited evidence only, never raw steps |
| Evaluation and agent runs | in-memory (`:memory:`) | each simulated student gets a fresh, isolated store |
| Browser practice tool (`web/`) | WebAssembly (`@relate/relate-wasm` 1.2.0), in memory | live graph of the attempt as the student types |
| External agents | MCP (`relate serve --mcp stdio --read-only`), optional | inspect any store with your own agent ([below](#explore-with-an-agent-mcp-optional)) |

What the graph models (full table in [docs/DESIGN.md](docs/DESIGN.md)): `Student`, `Skill` (52 standards and 26
sub-skills), `LearningComponent`, `Lesson`, `Misconception`, `Procedure`, `Problem`, `Attempt`, `Step`, `Entry`, `ErrorType`, `Mastery`, `Proposal`. Every write is
deterministic code: the importer writes steps, entries and error types; the mastery rules write judgements; the
session loop writes the agent's proposals. The agent only reads, through named read-only queries in `queries/`.

### The core query, abridged

```cypher
MATCH (st:Student {alias: $alias})-[:HAS]->(:Mastery {current: true, status: 'struggling'})-[:OF]->(s:Skill)
MATCH path = (s)-[:REQUIRES*0..8]->(deep:Skill)            // bounded prerequisite paths
WITH st, s, path,
     [n IN nodes(path) | coalesce(head([(st)-[:HAS]->(m:Mastery {current: true})-[:OF]->(n) | m.status]),
                                  'unknown')] AS statuses   // the student's judgement on every node
...                                                         // cause = weakest struggling node on the path
OPTIONAL MATCH (st)-[:HAS]->(cm:Mastery {current: true})-[:OF]->(cause)
OPTIONAL MATCH (cm)-[:BASED_ON]->(e:Entry {correct_given_prior: false})-[:SHOWS]->(et:ErrorType)
RETURN s.id AS struggling, cause.id AS cause, [n IN nodes(path) | n.id] AS path, collect(e) AS evidence
```

A path whose deepest prerequisite is `unknown` is reported as "not enough evidence" rather than as a cause.
Full query with comments: [queries/root_cause.cypher](queries/root_cause.cypher).

## Setup and run

Needs git and Python 3.9+ (macOS's own `python3` works); no API key, server or network after install. macOS, Linux:

```bash
git clone https://github.com/Houmill/stepwise && cd stepwise
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -U pip && pip install -e .
cp stores/student_single_gap.rl work.rl
python -m stepwise diagnose --store work.rl
```

Windows (PowerShell, no activation needed; below, write `.\.venv\Scripts\python` where it says `python`):
```powershell
git clone https://github.com/Houmill/stepwise
cd stepwise
py -m venv .venv
.\.venv\Scripts\python -m pip install -U pip
.\.venv\Scripts\python -m pip install -e .
copy stores\student_single_gap.rl work.rl
.\.venv\Scripts\python -m stepwise diagnose --store work.rl
```

CI runs both blocks as written from a fresh clone on all three systems (`scripts/quickstart.py`). The last command
prints the screenshot above. Only the optional live language-model mode needs Python 3.10+ and a key: run
`cp .env.example .env`, then fill in `ANTHROPIC_API_KEY` (`.env` is git-ignored; the shell's variables win).

More to try (each on a **copy**, because a store opened by one process is locked for all others):

```
cp stores/student_thin_data.rl thin.rl && python -m stepwise diagnose --store thin.rl    # "not enough evidence"
python -m stepwise query root_cause --store work.rl --param alias=dev-18                 # the raw path query
python -m stepwise import-session data/synth/dev/dev-22.jsonl --store d22.rl && python -m stepwise diagnose --store d22.rl
python -m stepwise show-steps long_division 756 4                                         # one problem's steps
cp stores/class.rl class.rl && python -m stepwise teacher-report --store class.rl -o report.html
python -m eval.run --split dev                     # diagnosis vs baselines  (≈10 s)
python -m eval.run --split dev --agents            # agent comparison        (≈20 s)
pip install -e ".[dev]" && pytest -q               # the test suite
```

### Practise in the browser

```
cd web && npm ci && npm run dev        # open the printed URL
```

Pick a procedure, fill the boxes (Enter or Tab commits a box, and going back to change one is recorded as a
replacement), and watch the attempt's graph grow on the right: steps, entries, replacements, error types and
skills. **Download session** saves the events as JSONL, which then becomes a student store:

```
python -m stepwise import-session stepwise-session-*.jsonl --store mine.rl
python -m stepwise diagnose --store mine.rl
```

![Browser practice tool: a long division with one replaced entry and the live graph](docs/media/practice.png)

`npm test` checks that the TypeScript step engines agree with the Python ones on 165 shared problems and 1,219
judged entries. `npm run e2e` drives a real browser through a division with one replaced entry.

### Explore with an agent (MCP, optional)

With the Relate CLI installed ([install page](https://relatedb.ai/docs/get-started/install)), any MCP client can
query a store read-only through two tools, `read_cypher` and `get_schema`. For example, in Claude Code:

```
cp stores/class.rl class.rl
claude mcp add stepwise-class -- relate serve --mcp stdio --database "$PWD/class.rl" --read-only
```

Then ask, for example: *"Which sub-skills block the most students, and what evidence supports each?"* The
named queries in `queries/` are good starting points. Stepwise itself does not need the CLI.
`python scripts/verify_relate_cli.py` checks that the CLI and the MCP server return exactly the Python rows for
every named query on every committed store. The CLI sends anonymous usage metrics unless you set
`DO_NOT_TRACK=1` or run `relate telemetry off`; the script sets `DO_NOT_TRACK=1`.

## Where the data lives

| Path | What | Mode in the README examples |
|---|---|---|
| `stores/student_single_gap.rl` | one synthetic student (dev-18, gap `sub_regroup`): 1,474 nodes, 5,015 relationships | copied to `work.rl`, opened read-only by `diagnose` |
| `stores/student_thin_data.rl` | a student with 4 problems (dev-09): 504 nodes, 728 relationships | copied, read-only |
| `stores/class.rl` | teacher store for the 30 dev students: 9,968 nodes, 22,879 relationships; every Mastery version, but entries only for the current ones | copied, read-only |
| `data/curriculum/slice.jsonl` | from Learning Commons v1.17.0: 52 Common Core standards, 91 `BUILDS_TOWARDS` edges, 59 learning components, 258 lessons, 29 misconceptions | loaded into every store |
| `data/synth/{dev,test,test2}/*.jsonl` | synthetic sessions, the same event format as the browser | input to `build-stores` and the evaluation |
| `data/synth/*-{a,b}/` (not committed) | simulator variants for the tracking trials: `make variants` | `eval/tracking.py` only |
| `data/truth/` | the generator's ground truth (archetype, gaps) | **never loaded into a store**; `tests/test_synth.py` asserts it |
| `data/recorded/` | recorded agent decisions for no-key replay | read by `--recorded` |
| `queries/*.cypher` | the twelve named queries | read-only; a test asserts no write clause |

Rebuild the stores with `python -m stepwise build-stores --split dev` (deterministic from seed 1101). Summaries for the teacher use the schema `stepwise.summary/v1` (see `src/stepwise/report/summary.py`):
`python -m stepwise export-summary --store work.rl -o s.json` and `import-summary s.json --store class.rl`.

## Results

30 synthetic students per split, working the three original procedures (the classic splits reproduce byte for
byte). Everything was tuned on `dev` (seed 1101). `test` (seed 2202) was run once,
under rules r3. Two fixes followed, both measured on `dev` only (see [Improvement log](docs/IMPROVEMENT_LOG.md)).
`test2` (seed 3303) was generated after those fixes and run once, under r4. Reproduce a column with
`python -m eval.run --split dev|test|test2 --agents` (for the agent table's `test` columns, see the note below it).

**Diagnosis**: top-1 means the first named cause is a true gap (18 gap students per split):

| method | top-1 dev / test / test2 | false positives (9 no-gap) | abstains on thin data (3) |
|---|---|---|---|
| graph root cause (`root_cause`) | **94% / 94% / 100%** | **22% / 11% / 11%** | 67% / 100% / 100% |
| baseline A: lowest step accuracy, no prerequisites | 100% / 100% / 100% | 78% / 100% / 100% | 0% / 0% / 0% |
| baseline B: final answers only | 0% / 0% / 0% | 100% / 100% / 100% | 0% / 0% / 0% |

**Agent**: problems until the diagnosis is correct and stays correct for 3 problems (median, budget 24), and
how many of the 18 gap students end with a correct diagnosis. Every policy gets the same students, the same
first problem and the same simulated behaviour per problem. The choices are not equal: the graph and random
policies pick among all seven procedures, the final-answers and fixed-sequence policies among the original three:

| policy | median dev / test* / test2* | final correct dev / test* / test2* |
|---|---|---|
| graph rules (reads mastery, root cause, evidence) | 7.0 / 6.0 / 4.5 | **17** / **18** / **18** |
| final-answers rules (sees only right/wrong) | **5.0** / 6.0 / 5.5 | 17 / 18 / 17 |
| random | 21.5 / 6.0 / 9.0 | 9 / 15 / 18 |
| fixed easy-to-hard sequence | 8.0 / 6.0 / 10.0 | 15 / 15 / 17 |

`dev` is the current code. \*`test` and `test2` were each run once, when the agents could choose only the three
original procedures (`test` also before both fixes). They have not been rerun since the four new procedures were
added, so `--split test|test2 --agents` now gives different numbers.

**What held and what did not.** On both held-out splits, the diagnosis kept its top-1 and its low
false-positive rate, and it abstained on every thin-data student. The graph agent ended correct for all 18 gap
students on both held-out splits; on `dev` it now ends correct for 17. Since rules r5 a judgement is renewed
with each newer practice instead of keeping the numbers it had when its status last changed. The policy reads
those numbers, so its choices changed: for one student (dev-28, gap `mult_facts_high`) it spent ten problems on
subtraction, because a handful of slips kept `sub_regroup` flagged through the repeat-error rule, and ran out of
budget before multiplication facts had enough evidence. Requiring the repeated error on a quarter of the window
did not fix it and lost another student (reverted; [Improvement log](docs/IMPROVEMENT_LOG.md)).
It is **not** faster. With three procedures it was one problem faster than the
final-answers policy on `test2` and no faster on `test`. Since the four new procedures were added, it is slower
on `dev` (median 7.0 against 5.0). When long division does not reveal the gap, it probes sub-skills of
procedures the student has not tried, and the simulator never plants gaps there. Two attempts to search outward
along the graph instead were faster on the median (4.0) but left two students without a stable diagnosis, so
both were rejected ([Improvement log](docs/IMPROVEMENT_LOG.md), Loop C).

**Tracking over time.** Five simulator variants (all seven procedures; students who learn and forget, gaps
off the graph, noisy students, irregular practice) each have a tuning and a held-out split of 40. Every 5th
problem, the rule's status for each skill is compared with the simulator's true state. Fourteen plain-rule
changes were tried (`eval/trackers.py`). Only deciding on less evidence scored better (held out: +0.61 vs
+0.52 for r4), and on `dev` it made the diagnosis abstain less on thin data (67% → 33%) and the agent slower, so
r4's statuses stay (r5 changes only when judgements are rewritten, not what they say). BKT, run only as a reference, scored +0.13: it calls real gaps mastered too often. Results:
[eval/tracking_results.md](eval/tracking_results.md).

Full tables, per archetype, every failure listed: [eval/results.md](eval/results.md); iterations: [docs/IMPROVEMENT_LOG.md](docs/IMPROVEMENT_LOG.md).

## Limits (read these)

- **Synthetic students.** The simulator and the diagnosis share the same prerequisite graph (a gap also
  weakens the skills that require it, by a quarter of its shortfall), so these numbers are an upper bound for real children. Baseline A names the gap as often as the graph here,
  because a simulated gap lowers that skill's step accuracy directly; it also names a "gap" for 7 of 9 fluent
  students on dev and 9 of 9 on both test splits, where the graph's rules name one for 2, 1 and 1. The graph's other gains
  are the *path and evidence* (why division fails) and "not enough evidence" as an answer.
- **Experimental procedures.** Column addition and decimals are unit-tested and appear in the tracking variants,
  but no evaluated split plants gaps in them, so they have no diagnosis numbers (marked in the CLI and browser).
- **How much of the curriculum it sees.** Of the 59 Achievement Network learning components behind its 15
  core standards, Stepwise checks 7 step by step, 25 partly (one written method where any strategy counts,
  or a smaller range of numbers) and 27 not at all: models, explanations, recognising, and operations it does
  not offer (`src/stepwise/curriculum/coverage.py`, on `LearningComponent.stepwise_coverage`). Illustrative
  Mathematics teaches grade 4–5 division with partial quotients; Stepwise checks the standard long-division
  layout, which that curriculum reaches in grade 6.
- **Misconception fits are checked against our own patterns.** On simulated students the per-entry check
  finds the true pattern for 100% of wrong entries (one pattern fits 85–90% of them), and a named misconception
  is the true one 95–98% of the time (`python -m eval.fits`). That is partly by construction: it replays the
  same patterns that made the data. Real children make errors no pattern reproduces; those stay "possible"
  matches by error type. 8 of 23 error types have no published match.
- **Error labels are a best guess from one written value.** A single digit often fits several explanations,
  and the first matching rule wins: any wrong digit in a column that regroups is "regrouping missed", even
  after a correct borrow; a slip of one that equals a neighbouring column's result is called place value
  (about 1 in 8); a wrong digit in a multiplication column fits some neighbouring fact about 7 times in 10.
  A step also counts for one skill only (a multiplication step with a carry counts for carrying, whatever
  went wrong), and trivial steps (0 × the divisor, subtracting 0) count. 8% of wrong entries are `E_UNCLASSIFIED`.
- **Remaining failures**: careless students whose slips cluster on one skill (2 on dev, 1 on each test split);
  a gap with too little evidence to name from the log (dev, `zero_in_quotient`; the agent finds it by probing);
  a true gap ranked second (test, `mult_facts_high`).
- The agents compared above are **deterministic rule policies**. The language-model agent (`agent/llm.py`, `--live`)
  records its decisions for keyless replay; no recorded runs are committed yet.
- **Students who learn are tracked worst**: on the held-out learning split the rule detects 33% of the moments a
  skill is truly a gap and only 20% of its flags there are real, because 6 opportunities lag a changing state.
- The browser cannot export its Relate store as a `.rl` file (WASM stores are in-memory or OPFS), so the browser
  hands over a JSONL session that Python imports (see [docs/RELATE_NOTES.md](docs/RELATE_NOTES.md)).

## Adding a procedure

A procedure is one module that declares its steps, skills, error types, constraints and layout. Nothing else
changes. `tests/test_framework.py` runs a toy procedure, defined only inside the test, end to end. Guide:
[docs/ADDING_A_PROCEDURE.md](docs/ADDING_A_PROCEDURE.md).

## Data and attribution

- **Learning Commons Knowledge Graph** v1.17.0 (Common Good Learning Tools), Common Core State Standards for
  Mathematics, filtered to 52 standards. See [data/curriculum/ATTRIBUTION.md](data/curriculum/ATTRIBUTION.md)
  for source, licence and the exact filter. Rebuild with `python -m stepwise build-curriculum` after downloading
  the export to `data/curriculum/raw/`.
- From the same export, under CC BY 4.0: learning components (Achievement Network), the Illustrative
  Mathematics 360 scope and sequence (lessons aligned to the core standards), and 29 misconceptions from the
  Eedi Misconceptions Graph v1.0 (© 2026 Eedi Ltd.).
- Sub-skills, `REQUIRES` edges, error types, bug models, the misconception matches, lesson hints and coverage
  levels are authored for this project.
- Students, sessions and truth files are generated by `src/stepwise/synth/`. No real person's data is used.
  Aliases are pseudonyms such as `dev-18`.

## Tools and AI use

- **Relate 1.2.0**: embedded Python library (`relate-db`), single-file `.rl` stores, in-memory stores,
  WebAssembly build (`@relate/relate-wasm`), Cypher path queries (bounded variable-length `REQUIRES*0..8`,
  `EXISTS {}` subqueries, pattern comprehensions, `reduce`), uniqueness constraints, the `relate` CLI and its
  MCP server for external agents (optional; cross-checked against the Python results).
- **Libraries**: Python standard library and pytest; TypeScript, Vite, Vitest and Playwright for the browser tool;
  the Anthropic Python SDK (optional, live agent mode only).
- **AI use**: Claude Code (Anthropic) was used to design, write and test this project under the author's direction,
  from a written brief (`BUILD_BRIEF.md`). At **runtime**, a language model makes exactly one kind of decision:
  it *proposes* the next problem (procedure, constraints, target skill, rationale), and a deterministic validator
  accepts or rejects it. A language model **never** judges mastery, classifies errors, writes evidence or writes
  any fact about a student. The default demo uses no model at all.

## Licence

MIT, see [LICENSE](LICENSE). Learning Commons data keeps its own licence (see the attribution file).
