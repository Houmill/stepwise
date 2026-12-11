# Design

Stepwise records every step of a student's written arithmetic in a Relate graph, judges each skill with plain
rules, and traces struggling skills along prerequisite edges to the earliest gap. A policy uses that graph to
pick the next problem. In this document *policy* means a deterministic chooser (`agent/policies.py`) and *agent*
means only the optional language-model agent (`agent/llm.py`); both get the same read-only tools. The curriculum is real (Learning Commons Knowledge Graph); the students are synthetic.

## Who writes what

| Writer | Writes | Never writes |
|---|---|---|
| Importer (`graph/importer.py`) | Attempt, Step, Entry, `correct_abs`, `correct_given_prior`, `SHOWS` error type | Mastery |
| Mastery rules (`rules/mastery.py`) | Mastery nodes, `BASED_ON`, `SUPERSEDES` | anything else |
| Session loop (`agent/session.py`) | Proposal nodes (accepted and rejected), `FOR`, `LED_TO` | facts about the student |
| Policy or language-model agent | nothing; it returns a proposal | — |
| Summary import (`report/summary.py`) | teacher store: Student, Mastery, cited Entries | raw steps |

Policies and the agent read through fixed, named, read-only queries (`queries/*.cypher`; `tests/test_queries.py` asserts
none contains a write clause). It never receives a connection.

## Graph

Student store (one per student): `Student`, `Skill` (52 Common Core standards from Learning Commons v1.17.0 plus
26 authored sub-skills), `Procedure`, `Problem`, `Attempt`, `Step`, `Entry`, `ErrorType`, `Mastery`, `Proposal`.
Relationships as in [BUILD_BRIEF](BUILD_BRIEF.md) section 7. Sub-skills are `PART_OF` real standards; `REQUIRES` between sub-skills
is authored; `BUILDS_TOWARDS` between standards is imported.

Curriculum context, loaded into every store from the same slice (CC BY 4.0, via Learning Commons):
`(LearningComponent)-[:SUPPORTS]->(Skill)` (Achievement Network; each carries the authored `stepwise_coverage`
checked / partly / not, and `(Procedure)-[:PRACTISES]->(LearningComponent)` where Stepwise observes it),
`(Lesson)-[:TEACHES]->(Skill)` (Illustrative Mathematics 360 lessons aligned as addressing a core standard;
sub-skills carry an authored `lesson_hint` to pick on-topic ones), and
`(ErrorType)-[:MATCHES {strength, bug_models}]->(Misconception)` (Eedi Misconceptions Graph v1.0). Matches are
made per bug model in `curriculum/misconceptions.py`: `same` when the published wording describes exactly what
the bug model writes, `close` when it is a broader statement; bug models with no match are listed with the
reason. `tests/test_curriculum_links.py` checks that every matched bug model is classified as the error type it
is matched under. Per wrong entry, the importer replays every bug model of the procedure for that step with the same step,
expected value and prior entries the simulator uses (`procedures/fits.py`; choices and weighted coins are
enumerated, so the result does not depend on a seed). Matching bug models are stored on `Entry.fits`, and
`(Entry)-[:FITS {bug_model}]->(Misconception)` is written for those matched to a misconception; teacher
summaries carry both. `known_misconceptions` ranks misconceptions by how many of a judgement's wrong entries
they reproduce exactly, then by error-type match. None of this changes a judgement: it is read by
`known_misconceptions` and `lessons_for` for the diagnosis output and the teacher report.

Teacher store (one per class): Students, skills, all Mastery versions, and only the Entries the *current* versions
are `BASED_ON`. A superseded version keeps its numbers and `evidence_count` but no entries: since r5 a version is
written for each new window, so the old windows together cover nearly all of a student's practice (rule 10;
the author's decision of 2026-11-25). Importing a newer summary drops the entries no current version cites.

## Two correctness notions

`correct_abs` compares with the fully correct solution. `correct_given_prior` recomputes each step's expected
value from the student's own upstream entries (`expected_steps(problem, prior_entries)`). One wrong subtraction
in a long division is one error, not five. A step whose given-prior value does not exist (e.g. 35 − 36) is
`None` and is not an opportunity. Mastery and classification use `correct_given_prior` on **first** entries;
replacements are kept (`REPLACED_BY`) but do not count.

## Mastery (rules_version r6, `rules/config.json`)

Per skill, window of the last 12 opportunities, widened to all opportunities of the last 4 attempts when
those are more (one problem can hold five opportunities of a skill): `unknown` below 6 or older than 30 days; `struggling` at
accuracy ≤ 0.60 or the same error type (not `E_UNCLASSIFIED`) on ≥ 4 opportunities; `mastered` ≥ 0.85;
otherwise `developing`. Whole-procedure skills (`long_division`, `multi_subtraction`, `multi_multiplication`)
count one opportunity per attempt, judged by the final answer.

A Mastery node is written when a status changes **or the window holds different evidence** (r5; up to r4 only
on a status change, so a judgement could keep citing old attempts while newer practice piled up), or when the
numbers computed from the same evidence change (`opportunities`, `first_entry_accuracy`, `repeated_error`; e.g.
an attempt imported again once finished). It is `BASED_ON` the window at that moment, its numbers describe it,
and `seq` (1, 2, 3 … per student and skill) gives the version order: versions can share an `as_of`, and ids sort
as text. The current node therefore always cites the newest practice ("last N … up to <time>"). An unchanged
judgement writes nothing,
so recomputation is idempotent, and history is a `SUPERSEDES` chain; the report collapses renewals of one
status into a single run. Statuses are computed exactly as in r4. Since r6 each version also states the skill's
all-time first-entry accuracy and count (`alltime_accuracy`, `alltime_opportunities`), for the cause check below.

## Root cause (`queries/root_cause.cypher`)

For each struggling skill, follow `REQUIRES*0..8` to every *deepest* prerequisite (not mastered, nothing
non-mastered beneath). On each such path the cause is the struggling sub-skill with the lowest first-entry
accuracy (deeper on a tie); whole-procedure skills are never causes. If the deepest node is `unknown` it is
reported as "not enough evidence"; if `developing`, as "possible". Causes are ranked by accuracy, then by how
many struggling skills they explain, then depth. A student whose sub-skills are all `unknown` gets "not
enough evidence", not "no problem". Since r6 a cause is named only when its all-time accuracy agrees (≥ 6
opportunities, ≤ `cause_max_alltime_accuracy` 0.60); otherwise it is listed as "struggling recently, not overall"
(a short cluster of slips, which cost r5 its false alarms on careless students).

## Next-problem policies and the language-model agent

Loop (`agent/session.py`): read tools → propose (procedure, constraints from a closed list, target skill,
rationale) → validator (procedure exists, constraints allowed, skill exists and is exercised, a new problem
exists, difficulty at most one level above the hardest attempted) → Proposal node → generator → attempt →
import → mastery. Up to three proposals per problem; after three rejections a deterministic fallback. The rule-based graph
policy practises the root cause; with none, it probes an untested sub-skill while nothing seen is clearly weak,
else the weakest one.

Policies compared over the same simulated students and seeds:
- graph: tools = mastery summary, root cause with evidence, recent evidence per skill, catalog with skills.
- final answers (baseline): tools = the last 10 final answers (right/wrong) and the catalog without skills.
- random, fixed sequence.

Each of the first two exists as a deterministic rule policy (`agent/policies.py`) and as a language-model agent
(`agent/llm.py`, identical prompt and model, tools differ). Without an API key only the rule policies and recorded LLM
decisions run; outputs label which is which.

## Synthetic students

`synth/generator.py`: per skill a level (strong 0.97, ok 0.85, gap 0.35), weakened by 25% of the gap of each
prerequisite, plus a slip rate; wrong values come from the procedure's bug models (8% random). Archetypes:
single gap, two gaps, late gap, careless, clean, slow, thin. Truth (archetype, gaps, levels, bug log) goes to
`data/truth/` only; `tests/test_synth.py` asserts no truth field or archetype name is in any store.

`synth/variants.py` adds five variants with all seven procedures, for testing how well mastery is *tracked*:
`base`, `learning` (gaps close with practice, fade after breaks; the truth file records the true proficiency at
the start of every attempt), `offgraph` (gaps anywhere, no propagation, two hidden links), `noisy` (more slips,
partial gaps, a third of wrong values random) and `irregular` (short sessions, breaks up to 60 days). Each has a
tuning split (`-a`) and a held-out split (`-b`). They were used to compare tracking rules (r4 was kept;
`docs/APPENDIX_EVAL.md` section 3, `docs/IMPROVEMENT_LOG.md` iterations T1–T3) and now serve the learning-gain
check (`python -m eval.agents --learning-gain`).

## Known limits

- The simulator and the diagnosis share the prerequisite graph, so results on synthetic students are an upper
  bound; baseline A (lowest step accuracy) is strong here because a gap directly lowers step accuracy.
- False positives on no-gap students (careless students whose slips cluster on one skill): 22% on dev at r4, down to 11% on dev and 4% on the held-out `final2` at r6 (see the README's Results).
  See `docs/IMPROVEMENT_LOG.md`.
- Classification covers the documented bug patterns; about 12% of wrong entries stay `E_UNCLASSIFIED` on `final` (12.4%) and `classroom` (12.7%), 8% on `dev`.
- Students who learn are tracked worst (held out: 33% of true-gap moments detected, 20% flag precision): a status
  needs 6 opportunities, and the state changes within them.
