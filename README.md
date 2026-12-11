# Stepwise

**A practice tool that watches *how* a student works through written arithmetic, step by step, stores it as a
graph on the student's own device, traces repeated errors to the earliest missing prerequisite skill, and gives
the teacher a short, evidence-backed list of who needs help with what.** ▶ [2-minute video](https://youtu.be/cH8N7litA7A)

> **Result.** On 240 held-out synthetic students, Stepwise names the true gap as often as a careful per-skill rule
> (92% against 92%) with no more false alarms (4% against 6%); what the graph adds is the prerequisite path with its
> evidence, earlier judgements because every procedure feeds the same skills (sooner for 42 of 144 students, later
> for none), and practice that follows the gap into other procedures (a stable diagnosis for 131 of 144 students
> against 87).

![Diagnosis of a synthetic student: long division traced to subtraction with regrouping, with evidence entries](docs/media/diagnose.png)

> The curriculum is real open data (Learning Commons Knowledge Graph, Common Core math). **Every student and every
> attempt in this repository is synthetic.** The 26 sub-skills, their prerequisite edges and the error patterns are authored.

## Use case

Maths results are falling: across the EU almost 3 in 10 fifteen-year-olds fall below the basic level, and in Denmark one in four fourth graders now perform low (EU Education and Training Monitor 2025). A teacher marks a long division wrong. The final answer does not say *why*: a wrong times-table fact, a quotient
digit misjudged, or a subtraction that needed regrouping. The same child may be fine at division and stuck on
subtraction, and more division practice will not help. Long division is only the running example in this README: every written method feeds the same skill graph, and adding one is mostly a single module ([how](docs/ADDING_A_PROCEDURE.md)).

Stepwise records every box the student fills in (column subtraction, multiplication, long division, adding and
multiplying fractions; column addition and decimals are offered as *experimental*, outside the evaluated splits),
judges each step, and asks the graph where the errors lead. Three things here are relationships, not rows:

- **Skills depend on skills.** `long_division -[:REQUIRES]-> sub_regroup`, each sub-skill `PART_OF` a real
  Common Core standard, standards linked by `BUILDS_TOWARDS` from Learning Commons.
- **Each step exercises one sub-skill.** `(Attempt)-[:HAS_STEP]->(Step)-[:EXERCISES]->(Skill)`, so evidence
  from a *subtraction* problem changes the `sub_regroup` judgement that a *division* diagnosis reads.
- **Each judgement points at its evidence.** `(Mastery)-[:BASED_ON]->(Entry)-[:SHOWS]->(ErrorType)-[:POINTS_TO]->(Skill)`,
  and judgements are never overwritten: `(Mastery)-[:SUPERSEDES]->(Mastery)`.

A bounded path query finds the root cause, and a policy picks the next problem from the graph: deterministic
rules by default, or optionally a language-model agent with the same read-only tools. For the student above it
switches from division to subtraction problems that need regrouping; a deterministic validator checks every proposal.

## How it uses Relate

- **Mode: single file**, plus in memory. Each student has one `.rl` store (`stores/student_*.rl`, embedded Python,
  `relate-db` 1.2.0); the teacher has one built from student summaries (`stores/class.rl`). Evaluation runs and the
  browser (WebAssembly) use in-memory stores; outside agents use the Relate CLI or MCP server ([try
  it](#explore-it-yourself-relate-cli-or-mcp-optional)).
- **Why this mode:** a student's file stays on the student's device and is easy to copy, inspect and commit; the
  teacher gets judgements and the entries they cite, never raw steps; in memory gives every simulated student a fresh
  store; the browser cannot save a `.rl`, so it hands Python a session file.
- **What the graph models:** the curriculum (from the Learning Commons Knowledge Graph: 52 Common Core standards with their `BUILDS_TOWARDS` progressions, 258 Illustrative Mathematics lesson rows, 29 Eedi misconceptions; authored here: 26 sub-skills and their `REQUIRES`
  prerequisites, and the error types; [sources](#data-and-attribution)), each student's attempts, steps and entries as evidence, and
  judgements that point at that evidence. Deterministic code writes; everything else reads through 14 named queries.

What the graph does, each with a query to run on the [Setup](#setup-and-run) copy (dev-22: the `d22.rl` command under [Setup](#setup-and-run)): `stepwise query <name> --store work.rl`

- **Root cause at any depth** (`root_cause --param alias=dev-18`). From each struggling skill, follow
  `REQUIRES*0..8`, read the student's status on every node, return the weakest struggling prerequisite and the wrong
  entries behind it. For dev-22 the path is `long_division → quotient_estimate → mult_facts_high → mult_facts_low`,
  through two skills the student is fine at; on `dev`, 9 of 18 correct causes are two or more hops deep.
- **One skill node, fed by every procedure.** dev-18's `sub_regroup` judgement rests on 12 first tries: 6 from
  subtraction problems (5 wrong), 6 from long division. Against evidence kept per procedure, this judges the true gap
  sooner for 42 of 144 students and later for none ([Results](#results)).
- **Evidence through to the curriculum** (`known_misconceptions --param alias=dev-18 --param skill=sub_regroup`,
  `lessons_for --param skill=sub_regroup --param limit=3`).
  `(Mastery)-[:BASED_ON]->(Entry)-[:SHOWS]->(ErrorType)-[:POINTS_TO]->(Skill)-[:PART_OF]->(standard)<-[:TEACHES]-(Lesson)`.
  Error types `MATCHES` 29 published Eedi misconceptions; an entry `FITS` one when replaying its bug reproduces it.
  For dev-18, *"borrowing only affects the digit being subtracted from"* fits 2 of 5 wrong entries; the lesson is Grade 4, Unit 4, Lesson 18.
- **History, never overwrites** (`skill_timeline --param alias=dev-18 --param skill=sub_regroup`). A changed
  judgement is a new `Mastery` that `SUPERSEDES` the old one: 214 versions in dev-18's store, 14 current.
- **The agent's decisions as nodes** (`proposal_audit --param alias=dev-18`, `hypothesis_audit --param alias=dev-18`; empty until an agent has run on the store). A `Proposal` is `FOR` a skill and
  `LED_TO` an attempt; a `Hypothesis` `RESTS_ON` entries and is `TESTED_BY` a probe attempt.

**Why a graph and not tables.** Much of this would be as easy in SQL: the mastery rules run in Python on returned
rows, most queries are one or two hops, and a per-skill rule finds the gap as often as the path query (92% against
92%). The graph earns its place where the model is a chain: the root cause is one bounded path pattern that reads
each node's status (in SQL, a recursive CTE joined back per node); a judgement reaches its lesson in one
five-relationship pattern; new curriculum sources arrived as new labels; and an MCP agent can call `get_schema` and
ask its own questions of the file the app writes.

![Graph model: curriculum, one student's evidence, and the judgements, with every relationship type](docs/media/schema.svg)

Drawn from `graph/schema.py` by `scripts/schema_figure.py`; a test checks it against the stores ([design](docs/DESIGN.md)).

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

The CI workflow (started by hand) runs both blocks as written from a fresh clone on all three systems (`scripts/quickstart.py`). The last command
prints the screenshot above. Only the optional live language-model mode needs Python 3.10+ and a key: run
`cp .env.example .env`, then fill in `ANTHROPIC_API_KEY` (`.env` is git-ignored; the shell's variables win).

More to try (each on a **copy**, because a store opened by one process is locked for all others):

```
cp stores/student_thin_data.rl thin.rl && python -m stepwise diagnose --store thin.rl    # "not enough evidence"
python -m stepwise import-session data/synth/dev/dev-22.jsonl --store d22.rl && python -m stepwise diagnose --store d22.rl
python -m stepwise show-steps long_division 756 4                                         # one problem's steps
cp stores/class.rl class.rl && python -m stepwise teacher-report --store class.rl -o report.html   # summary and practice groups first
python -m eval.run --split dev                     # diagnosis vs baselines  (≈10 s)
python -m eval.run --split dev --policies          # next-problem policies   (≈45 s)
pip install -e ".[dev]" && pytest -q               # the test suite
```

### Practise in the browser

```
cd web && npm ci && npm run dev        # needs Node 20.19+ or 22.12+; open the printed URL
```

Pick a procedure, fill the boxes (Enter or Tab commits a box; a change is kept as a replacement), and watch the graph
grow: steps, entries, replacements, error types, skills (teacher view; `?view=student` hides it, still recording).
**Download session** saves the events: `python -m stepwise import-session stepwise-session-*.jsonl --store mine.rl`, then `diagnose --store mine.rl`.

![Browser practice tool: a long division with one replaced entry and the live graph](docs/media/practice.png)

`npm test` checks that the TypeScript step engines agree with the Python ones on 607 shared problems and 5,200
judged entries. `npm run e2e` (first `npx playwright install chromium`, or `PW_CHANNEL=chrome` to use your Chrome) drives a real browser through a division with one replaced entry.

### Explore it yourself (Relate CLI or MCP, optional)

With the Relate CLI ([install](https://relatedb.ai/docs/get-started/install); 1.2.0 or 1.6.0), on a copy and `--read-only` (a 1.6.0 write saves a format 1.2.0 can't open):

```bash
cp stores/student_single_gap.rl explore.rl
relate --database explore.rl --read-only --param alias=dev-18 "$(cat queries/root_cause.cypher)"   # the root-cause paths
relate --database explore.rl --read-only --param attempt=dev-18-a007 "$(cat queries/attempt_replay.cypher)"   # one attempt, with corrections
relate --database explore.rl --read-only --param alias=dev-18 --param skill=sub_regroup "$(cat queries/skill_timeline.cypher)"   # judgement history
```

Any MCP client can query a copy of `stores/class.rl` through `read_cypher` and `get_schema`, e.g. in Claude Code:
`claude mcp add stepwise-class -- relate serve --mcp stdio --database "$PWD/class.rl" --read-only`, then ask *"Which
sub-skills block the most students, and what evidence supports each?"* `make verify-cli` checks all of this against
the Python rows, with `DO_NOT_TRACK=1` (otherwise the CLI sends anonymous usage metrics).

## Where the data lives

| Path | What | Mode in the README examples |
|---|---|---|
| `stores/student_single_gap.rl` | one synthetic student (dev-18, gap `sub_regroup`): 1,475 nodes, 5,016 relationships | copied to `work.rl`, opened read-only by `diagnose` |
| `stores/student_thin_data.rl` | a student with 4 problems (dev-09): 505 nodes, 729 relationships | copied, read-only |
| `stores/class.rl` | teacher store for the 30 dev students: 9,969 nodes, 22,880 relationships; every Mastery version, but entries only for the current ones | copied, read-only |
| `data/curriculum/slice.jsonl` | from Learning Commons v1.17.0: 52 Common Core standards, 91 `BUILDS_TOWARDS` edges, 59 learning components, 258 lessons, 29 misconceptions | loaded into every store |
| `data/synth/{dev,test,test2,final,classroom,final2}/*.jsonl` | synthetic sessions, the same event format as the browser; `dev` complete, the held-out splits as five samples each: `make data` regenerates the rest and checks every file against `data/MANIFEST.sha256` | input to `build-stores` and the evaluation |
| `data/synth/*-{a,b}/` (not committed) | simulator variants (`learning-a` for the learning-gain check): `make variants` | `eval/agents.py --learning-gain` only |
| `data/truth/` | the generator's ground truth (archetype, gaps) | **never loaded into a store**; `tests/test_synth.py` asserts it |
| `data/recorded/` | recorded language-model agent decisions for no-key replay | read by `--recorded` |
| `queries/*.cypher` | the fourteen named queries | read-only; a test asserts no write clause |

Rebuild the stores with `python -m stepwise build-stores --split dev` (deterministic from seed 1101). Summaries for the teacher use the schema `stepwise.summary/v1` (see `src/stepwise/report/summary.py`):
`python -m stepwise export-summary --store work.rl -o s.json` and `import-summary s.json --store class.rl`.

## Results

Rules r6 name a cause only when its all-time accuracy agrees with the recent window. They were made after the r5 headline split `final` (seed 5501) showed more false alarms than a per-skill rule, and tuned on `dev` and on extra tuning splits only, never on a test split ([log](docs/IMPROVEMENT_LOG.md)).
The headline split `final2` (240 synthetic students, seed 7701, the same mix as `final`) was generated after r6, classifier and queries were frozen, and run once. Reproduce: `make data`, then `python -m eval.run --split final2 --policies`
(≈8 min), `python -m eval.silos --split final2` (≈11 min). Intervals are 95% Wilson intervals.

**Diagnosis**: top-1 means the first named cause is a true gap (144 gap students):

| method | top-1 | false alarms (72 no-gap) | abstains on thin data (24) |
|---|---|---|---|
| graph root cause (`root_cause`, r6) | 92% (133/144; 87–96%) | **4% (3/72; 1–12%)** | 83% (20/24; 64–93%) |
| same statuses, no paths, no all-time check | 92% (132/144) | 31% (22/72) | 83% (20/24) |
| per-skill rule: all-time step accuracy, ≥ 6 entries, ≤ 60% | 92% (133/144; 87–96%) | 6% (4/72; 2–13%) | 83% (20/24) |
| lowest step accuracy, any skill below 85% | 97% (139/144) | 89% (64/72) | 0% (0/24) |

The prerequisite path does not find gaps more often (132 without it). False alarms fall because of the all-time check: careless students' slips sometimes cluster on one skill inside the 12-opportunity window, which an all-time average smooths out (without the check: 31%). Fraction gaps were found for 31
of 31. All 11 misses name nothing: gaps with too little evidence in the log (`zero_in_quotient` 6 of 12, `add_carry` 5 of 12). `final2` came out easier than `final`. On `final` (seen before r6, so not an independent check) r6 scores 91% (131/144), 14% (10/72, all careless) and 83%, against r5's 90%, 39% and 83% and the per-skill rule's 91%, 17% and 83%. On `dev`: 94% (17/18), 11% (1/9), 67% (2/3).

**Shared evidence**: the same sessions, with evidence kept per procedure instead of one `Skill` node per sub-skill that every procedure exercises. Shared evidence judged the true gap sooner for 42 of the 144 gap students and later for
none (median 11 against 14 problems); the diagnosis became correct and stable sooner for 44 and later for none (median 11 against 15). By the end of the session the two are about equal (top-1 133 against 133, false alarms 3 against 6).

**Next-problem policies**: problems until the diagnosis is correct and stays correct for 3 problems (budget 24), the same
students, first problem and simulated behaviour for every policy:

| policy | stable within budget | median problems | ends correct | practice on the true gap |
|---|---|---|---|---|
| graph rules (reads mastery, root cause, evidence) | **131/144** | **8.0** | **130/144** | **23%** (7,193/31,248) |
| final-answers rules (sees only right/wrong) | 87/144 | 11.0 | 90/144 | 12% (3,145/25,508) |
| random | 102/144 | 14.5 | 105/144 | 8% |
| fixed easy-to-hard sequence | 93/144 | 13.0 | 94/144 | 9% |

The choices are not equal: the graph and random policies pick among all seven procedures, including addition and decimals that these students never practise (so some of their problems are spent outside the evaluated set), the other two among the original three, so a gap in a fraction sub-skill is out of their reach. On `final` under r5, over the 96 gaps all policies can reach
(a breakdown made after the run), the graph policy still led, but by less: stable for 84 against 76. On `dev` the final-answers policy was faster (median 5.5 against 7.0),
so it is not reliably faster; its gain is that practice follows the gap into other procedures. In a simulator that learns from practice (`learning-a`) its learning gain leads only for gaps outside those three.

**Closer-to-classroom students** (split `classroom`, 240 students, seed 6601, generated once and run once with `python -m eval.run --split classroom --policies`): each student repeats a bug of their own, which can change between sessions; hard instances (7 × 8, borrowing across a zero) fail more; slips are fast and skill errors slow; classes practise in 8–15 minute lessons on school days with a weekly topic ([`synth/classroom.py`](src/stepwise/synth/classroom.py)). These are assumptions, not fitted to real children.
Re-run under r6 (this split was seen before r6, so not independent): top-1 falls to 81% (117/144; 74–87%), false alarms are 10% (7/72; r5: 28%), abstention 88%; the per-skill rule gets 81%, 10% and 88%. Of the 27 misses, 21 name nothing (mostly gaps the class's topics did not reach often enough to judge), 4 rank the gap second, 2 name another skill. The graph policy, which probes, became stable for 132 of 144 (median 8.5 problems) against 87 for final-answers rules.
Numbers that are high or low by construction (misconception fits, final answers only, tracking rules) are in [docs/APPENDIX_EVAL.md](docs/APPENDIX_EVAL.md), each with the reason it is weak evidence.
Full tables, per archetype, every failure listed: [eval/results.md](eval/results.md); iterations: [docs/IMPROVEMENT_LOG.md](docs/IMPROVEMENT_LOG.md).

## Behaviour and agent experiments

The browser also records *how* each step is typed (pause before the first key, digits deleted, time away from the tab).
These are **captured, not used**: no rule, diagnosis or policy reads them, and random behaviour injected into the dev sessions
changes no result. No person has taken part yet, so what they mean is untested. Also built: hypotheses tested by probe problems (the `Hypothesis` nodes above)
and a recorded agent sample on six simulated students ([docs/EXPERIMENTS.md](docs/EXPERIMENTS.md)).

## Limits (read these)

- **Synthetic students.** The simulator and the diagnosis share the same prerequisite graph (a gap also
  weakens the skills that require it, by a quarter of its shortfall), so these numbers are an upper bound for real
  children; a simulated gap lowers that skill's own accuracy, which is why a per-skill rule finds it as often. The
  `classroom` split's own bugs, harder instances and timetables are assumptions too, not fitted to real logs.
- **Experimental procedures.** Column addition and decimals are unit-tested and the graph policy may
  choose them, but no evaluated split plants gaps in them, so they have no diagnosis numbers (marked in the CLI and browser).
- **How much of the curriculum it sees.** Of the 59 Achievement Network learning components behind its 15
  core standards, Stepwise checks 7 step by step, 25 partly (one written method, or fewer numbers) and 27 not at
  all: models, explanations, other operations (`curriculum/coverage.py`, `LearningComponent.stepwise_coverage`). Illustrative
  Mathematics teaches grade 4–5 division with partial quotients; Stepwise checks the standard long-division
  layout, which that curriculum reaches in grade 6.
- **Misconception fits are checked against our own patterns** (appendix). Real children make errors no pattern
  reproduces; those stay "possible" matches by error type. 9 of 24 error types have no published match.
- **Error labels are a best guess from one written value.** A single digit often fits several explanations,
  and the first matching rule wins: any wrong digit in a column that regroups is "regrouping missed", even
  after a correct borrow; a slip of one that equals a neighbouring column's result is called place value
  (about 1 in 8); a wrong digit in a multiplication column fits some neighbouring fact about 7 times in 10.
  A step also counts for one skill only (a multiplication step with a carry counts for carrying, whatever
  went wrong), and trivial steps (0 × the divisor, subtracting 0) count. 12% of wrong entries on `final` are `E_UNCLASSIFIED` (8% on `dev`).
- **Remaining failures** (final2, all listed in [eval/results.md](eval/results.md)): false alarms on 3 of 72 no-gap
  students (careless); gaps with too little evidence to name from the log (`zero_in_quotient`, `add_carry`; the graph
  policy finds them by probing). r6 was made after seeing r5 fail on `final`; `final2` is the one independent check.
- The policies compared above are **deterministic rules**. The language-model agents (`agent/llm.py`, `--live`) were
  recorded on six dev students only, as an illustration; the recordings replay with no key ([docs/EXPERIMENTS.md](docs/EXPERIMENTS.md)).
- **Most judgement versions repeat the status.** Every version keeps the exact window it was judged on, so in
  `class.rl` 4,304 of 5,128 later Mastery versions (84%) change only the evidence and its numbers, not the status.
- **Students who learn are tracked worst**: 6 opportunities lag a changing state (appendix, section 3).

## Adding a procedure

A procedure is one module that declares its steps, skills, error types, constraints and layout, plus a registry line,
its new sub-skills and a browser port (the guide lists each). `tests/test_framework.py` runs a toy procedure, defined only inside the test, end to end. Guide:
[docs/ADDING_A_PROCEDURE.md](docs/ADDING_A_PROCEDURE.md).

## Data and attribution

- Curriculum: a filtered, reduced slice of the **Learning Commons Knowledge Graph** v1.17.0 (Open export). Each
  source keeps its own licence; per-source table, credit lines and the exact filter in
  [data/curriculum/ATTRIBUTION.md](data/curriculum/ATTRIBUTION.md). Rebuild: export to `data/curriculum/raw/`, then `python -m stepwise build-curriculum`.
  - Common Core State Standards for Mathematics (52), provided by Common Good Learning Tools, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  - Math Coherence Map progressions (91 edges), Student Achievement Partners, CC0 (credited as a courtesy).
  - Math learning components (59), Achievement Network, CC BY 4.0.
  - Illustrative Mathematics 360 scope and sequence only (258 lesson rows, no lesson content), Illustrative Mathematics, CC BY 4.0.
  - Eedi Misconceptions Graph v1.0 (c) 2026 Eedi Ltd., CC BY 4.0, [eedi.com](https://www.eedi.com) (29 misconceptions).
  - None of these sources endorses Stepwise. Like the Knowledge Graph, Stepwise is not for high-stakes decisions
    such as grading or placement.
- Sub-skills, `REQUIRES` edges, error types, bug models, the misconception matches, lesson hints and coverage
  levels are authored for this project.
- Students, sessions and truth files are generated by `src/stepwise/synth/`. No real person's data is used.
  Aliases are pseudonyms such as `dev-18`.

## Tools and AI use

- **Relate 1.2.0** (pinned; all tests, named queries, CLI and MCP checks also pass on 1.6.0): embedded Python, single-file
  and in-memory stores, WebAssembly, Cypher path queries, `EXISTS {}`, uniqueness constraints, the CLI and MCP server.
- **Libraries**: Python standard library and pytest; TypeScript, Vite, Vitest and Playwright for the browser tool;
  the Anthropic Python SDK (optional, live agent mode only).
- **AI use**: Claude Code (Anthropic) was used to design, write and test this project under the author's direction,
  from written briefs: [docs/BUILD_BRIEF.md](docs/BUILD_BRIEF.md), then [review](docs/briefs/STEPWISE_REVIEW_PROMPT.md) and [experiments](docs/briefs/STEPWISE_EXPERIMENTS_PROMPT.md) briefs. At **runtime**, a language model makes exactly one kind of decision:
  it *proposes* the next problem (procedure, constraints, target skill, rationale), and a deterministic validator
  accepts or rejects it. A language model **never** judges mastery, classifies errors, writes evidence or writes
  any fact about a student. The default demo uses no model at all.

## Licence

MIT, see [LICENSE](LICENSE). Learning Commons data keeps its own licence (see the attribution file).
