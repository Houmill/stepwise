# Stepwise

**A practice tool that watches *how* a student works through written arithmetic, step by step, stores it as a
graph on the student's own device, traces repeated errors to the earliest missing prerequisite skill, and gives
the teacher a short, evidence-backed list of who needs help with what.**

> **Result.** On 240 held-out synthetic students, Stepwise names the true gap as often as a careful per-skill rule
> (92% against 92%) with no more false alarms (4% against 6%); what the graph adds is the prerequisite path with its
> evidence, earlier judgements because every procedure feeds the same skills (sooner for 42 of 144 students, later
> for none), and practice that follows the gap into other procedures (a stable diagnosis for 131 of 144 students
> against 87).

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
A policy then picks the next problem from the graph: deterministic rules by default, or optionally a
language-model agent with the same read-only tools. For the student above it switches from division to
subtraction problems that need regrouping, and a deterministic validator checks every proposal.

Diagnoses link to published curriculum data, all from the same Learning Commons export. Each error type
`MATCHES` the published misconceptions that describe it: 29 from the Eedi Misconceptions Graph, matched by hand
and tested against the simulator (`queries/known_misconceptions.cypher`). Each standard is linked to the
Illustrative Mathematics 360 lessons that teach it (`queries/lessons_for.cypher`). The importer also replays
every known error pattern on each wrong entry; when one reproduces the written value exactly, the entry gets
`(Entry)-[:FITS]->(Misconception)`. For the student above, *"borrowing only affects the digit being subtracted
from"* reproduces 2 of 5 wrong entries exactly; the lesson is Grade 4, Unit 4, Lesson 18.

A deeper case: for dev-22 (planted gap `mult_facts_low`) the path runs three hops, `long_division → quotient_estimate
→ mult_facts_high → mult_facts_low`, through two prerequisites the student is *not* struggling with, down to the
small times tables (6 of the last 12 first entries wrong). On dev, 9 of the 18 correct causes lie two or more hops deep.

## How it uses Relate

| Where | Relate mode | Why that mode |
|---|---|---|
| Student store (`stores/student_*.rl`) | embedded Python (`relate-db` 1.2.0), single-file `.rl` | one file per student, on the student's device; easy to copy and inspect |
| Teacher store (`stores/class.rl`) | single-file `.rl`, built by merging student summaries | a statement cannot read two stores, and the teacher gets judgements and cited evidence only, never raw steps |
| Evaluation and policy runs | in-memory (`:memory:`) | each simulated student gets a fresh, isolated store |
| Browser practice tool (`web/`) | WebAssembly (`@relate/relate-wasm` 1.2.0), in memory | live graph of the attempt as the student types |
| External agents | MCP (`relate serve --mcp stdio --read-only`), optional | inspect any store with your own agent ([below](#explore-it-yourself-relate-cli-or-mcp-optional)) |

![Graph model: curriculum, one student's evidence, and the judgements, with every relationship type](docs/media/schema.svg)

Drawn from `graph/schema.py` (`scripts/schema_figure.py`; a test checks it against the stores); `Skill` holds 52
standards and 26 sub-skills ([docs/DESIGN.md](docs/DESIGN.md)). Every write is deterministic code (importer, mastery
rules, session loop); policies and the agent only read, through named read-only queries in `queries/`.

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
python -m stepwise query root_cause --store work.rl --param alias=dev-18                 # the raw path query
python -m stepwise import-session data/synth/dev/dev-22.jsonl --store d22.rl && python -m stepwise diagnose --store d22.rl
python -m stepwise show-steps long_division 756 4                                         # one problem's steps
cp stores/class.rl class.rl && python -m stepwise teacher-report --store class.rl -o report.html
python -m eval.run --split dev                     # diagnosis vs baselines  (≈10 s)
python -m eval.run --split dev --policies          # next-problem policies   (≈20 s)
pip install -e ".[dev]" && pytest -q               # the test suite
```

### Practise in the browser

```
cd web && npm ci && npm run dev        # needs Node 20.19+ or 22.12+; open the printed URL
```

Pick a procedure, fill the boxes (Enter or Tab commits a box; changing one is recorded as a replacement), and watch
the attempt's graph grow: steps, entries, replacements, error types, skills. **Download session** saves the events:
`python -m stepwise import-session stepwise-session-*.jsonl --store mine.rl`, then `diagnose --store mine.rl`.

![Browser practice tool: a long division with one replaced entry and the live graph](docs/media/practice.png)

`npm test` checks that the TypeScript step engines agree with the Python ones on 607 shared problems and 5,200
judged entries. `npm run e2e` drives a real browser through a division with one replaced entry.

### Explore it yourself (Relate CLI or MCP, optional)

With the Relate CLI installed ([install page](https://relatedb.ai/docs/get-started/install)), on a copy of a store:

```bash
cp stores/student_single_gap.rl explore.rl
relate --database explore.rl --read-only --param alias=dev-18 "$(cat queries/root_cause.cypher)"   # the root-cause paths
relate --database explore.rl --read-only "MATCH (:Attempt {id: 'dev-18-a007'})-[:HAS_STEP]->(s:Step)-[:HAS_ENTRY]->(e:Entry)
  OPTIONAL MATCH (e)-[:SHOWS]->(t:ErrorType) OPTIONAL MATCH (e)-[:REPLACED_BY]->(n:Entry)
  RETURN s.index AS step, s.kind AS kind, e.value AS wrote, e.expected_given_prior AS expected, t.id AS error,
         n.value AS replaced_by ORDER BY e.at"                                                  # one attempt, with corrections
relate --database explore.rl --read-only "MATCH (:Student {alias: 'dev-18'})-[:HAS]->(m:Mastery)-[:OF]->(:Skill {id: 'sub_regroup'})
  OPTIONAL MATCH (m)-[:SUPERSEDES]->(old:Mastery) RETURN m.seq AS version, m.as_of AS as_of, m.status AS status,
         m.first_entry_accuracy AS accuracy, old.seq AS supersedes ORDER BY version"            # one skill's judgement history
```

Any MCP client can query a store the same way through `read_cypher` and `get_schema`, for example in Claude Code:
`claude mcp add stepwise-class -- relate serve --mcp stdio --database "$PWD/class.rl" --read-only` (on a copy of
`stores/class.rl`), then ask *"Which sub-skills block the most students, and what evidence supports each?"*
`make verify-cli` runs the commands above and checks that CLI and MCP server return exactly the Python rows for every
named query on every store. The CLI sends anonymous usage metrics unless `DO_NOT_TRACK=1` (the script sets it).

## Where the data lives

| Path | What | Mode in the README examples |
|---|---|---|
| `stores/student_single_gap.rl` | one synthetic student (dev-18, gap `sub_regroup`): 1,474 nodes, 5,015 relationships | copied to `work.rl`, opened read-only by `diagnose` |
| `stores/student_thin_data.rl` | a student with 4 problems (dev-09): 504 nodes, 728 relationships | copied, read-only |
| `stores/class.rl` | teacher store for the 30 dev students: 9,968 nodes, 22,879 relationships; every Mastery version, but entries only for the current ones | copied, read-only |
| `data/curriculum/slice.jsonl` | from Learning Commons v1.17.0: 52 Common Core standards, 91 `BUILDS_TOWARDS` edges, 59 learning components, 258 lessons, 29 misconceptions | loaded into every store |
| `data/synth/{dev,test,test2,final,classroom}/*.jsonl` | synthetic sessions, the same event format as the browser; `dev` complete, the held-out splits as five samples each: `make data` regenerates the rest and checks every file against `data/MANIFEST.sha256` | input to `build-stores` and the evaluation |
| `data/synth/*-{a,b}/` (not committed) | simulator variants (`learning-a` for the learning-gain check): `make variants` | `eval/agents.py --learning-gain` only |
| `data/truth/` | the generator's ground truth (archetype, gaps) | **never loaded into a store**; `tests/test_synth.py` asserts it |
| `data/recorded/` | recorded language-model agent decisions for no-key replay | read by `--recorded` |
| `queries/*.cypher` | the fourteen named queries | read-only; a test asserts no write clause |

Rebuild the stores with `python -m stepwise build-stores --split dev` (deterministic from seed 1101). Summaries for the teacher use the schema `stepwise.summary/v1` (see `src/stepwise/report/summary.py`):
`python -m stepwise export-summary --store work.rl -o s.json` and `import-summary s.json --store class.rl`.

## Results

Rules r6 name a cause only when its all-time accuracy agrees with the recent window. They were made after the r5 headline split `final` (seed 5501) showed more false alarms than a per-skill rule, and tuned on `dev` and the `-a` tuning splits only ([log](docs/IMPROVEMENT_LOG.md)).
The headline split `final2` (240 synthetic students, seed 7701, the same mix as `final`) was generated after r6, classifier and queries were frozen, and run once. Reproduce: `make data`, then `python -m eval.run --split final2 --policies`
(≈6 min), `python -m eval.silos --split final2` (≈10 min). Intervals are 95% Wilson intervals.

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
changes no result. No person has taken part yet, so what they mean is untested. Also built: a hypothesis loop whose suspicions,
probes and rule-set outcomes are graph nodes, and a recorded agent sample on six simulated students. Details: [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md).

## Limits (read these)

- **Synthetic students.** The simulator and the diagnosis share the same prerequisite graph (a gap also
  weakens the skills that require it, by a quarter of its shortfall), so these numbers are an upper bound for real children. A per-skill accuracy rule names the gap as often as the graph,
  because a simulated gap lowers that skill's step accuracy directly. The graph's gains are the *path and
  evidence* (why division fails), earlier judgements through shared skills, and practice that follows the gap. The `classroom` split's own bugs, harder instances and timetables are assumptions too, not fitted to real logs.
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
- The browser cannot export its Relate store as a `.rl` file (WASM stores are in-memory or OPFS), so the browser
  hands over a JSONL session that Python imports (see [docs/RELATE_NOTES.md](docs/RELATE_NOTES.md)).

## Adding a procedure

A procedure is one module that declares its steps, skills, error types, constraints and layout. Nothing else
changes. `tests/test_framework.py` runs a toy procedure, defined only inside the test, end to end. Guide:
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

- **Relate 1.2.0**: embedded Python library (`relate-db`), single-file `.rl` stores, in-memory stores,
  WebAssembly build (`@relate/relate-wasm`), Cypher path queries (bounded variable-length `REQUIRES*0..8`,
  `EXISTS {}` subqueries, pattern comprehensions, `reduce`), uniqueness constraints, the `relate` CLI and its
  MCP server for external agents (optional; cross-checked against the Python results).
- **Libraries**: Python standard library and pytest; TypeScript, Vite, Vitest and Playwright for the browser tool;
  the Anthropic Python SDK (optional, live agent mode only).
- **AI use**: Claude Code (Anthropic) was used to design, write and test this project under the author's direction,
  from written briefs: [docs/BUILD_BRIEF.md](docs/BUILD_BRIEF.md), then [review](docs/briefs/STEPWISE_REVIEW_PROMPT.md) and [experiments](docs/briefs/STEPWISE_EXPERIMENTS_PROMPT.md) briefs. At **runtime**, a language model makes exactly one kind of decision:
  it *proposes* the next problem (procedure, constraints, target skill, rationale), and a deterministic validator
  accepts or rejects it. A language model **never** judges mastery, classifies errors, writes evidence or writes
  any fact about a student. The default demo uses no model at all.

## Licence

MIT, see [LICENSE](LICENSE). Learning Commons data keeps its own licence (see the attribution file).
