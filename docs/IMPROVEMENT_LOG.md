# Improvement log

Rules (BUILD_BRIEF section 21): one change per iteration, hypothesis first, measured on `dev` only
(seed 1101, 30 students), accept only if the target metric improves and no test regresses and no other
reported metric gets clearly worse. `test` is never looked at while iterating.

## Before the loops: design fixes (not tuning)

These were bugs found while building, fixed before any Loop B iteration and before thresholds were touched.

| Date | Problem | Fix | dev graph top-1 / FP |
|---|---|---|---|
| 2026-11-24 | Re-importing a session recomputed mastery at historical times (history rewritten) | Recompute only for attempts new to the store | n/a |
| 2026-11-24 | `root_cause` named the deepest *non-mastered* prerequisite, so a developing `mult_facts_low` (truth "ok") beat the struggling skill above it | Cause = deepest *struggling* sub-skill on the path; developing/unknown below are reported as "possible" / "not enough evidence" | 67% / 89% → 89% / 78% |

## Loop B: diagnosis quality

Metric: graph root-cause top-1 on dev (gap students, n=18). Guard: false-positive rate on no-gap students (n=9).

### Iteration 1 — `repeat_error_count` 3 → 4 — REVERTED
- Hypothesis: the five clean/careless/slow false positives all have 9/12 right (75%, "developing" by accuracy)
  but one error type 3 times in the window; slip noise trips the repeat rule. Raising it to 4 removes them.
- Before (r1): top-1 89% (16/18), top-2 89%, FP 78% (7/9), abstain 67% (2/3), unclassified 8.2%.
- After: top-1 89% (16/18), FP 22% (2/9), abstain 67%, unclassified 8.2%.
- Decision: reverted. The target metric (top-1) did not improve, so the protocol does not allow accepting it,
  even though FP fell sharply. **Flagged for the author** (see "Open decisions").

### Iteration 2 — root cause = lowest-accuracy struggling sub-skill on the path — ACCEPTED (r2)
- Hypothesis: dev-15 (truth `quotient_estimate`) has the path `long_division → quotient_estimate (43%) →
  mult_facts_low (67%, struggling only through the repeat rule)`; "deepest struggling" names the skill with the
  weaker evidence. Choosing the struggling node with the lowest first-entry accuracy (deeper on a tie) names
  the skill the errors concentrate on.
- Change: one clause of `queries/root_cause.cypher` (`reduce` over the struggling indices by accuracy).
- Before: top-1 89% (16/18), FP 78% (7/9), abstain 67%, unclassified 8.2%.
- After: top-1 **94% (17/18)**, top-2 94%, FP 78% (7/9, not higher), abstain 67%, unclassified 8.2%; 198 tests pass.
- Kept; `rules_version` r1 → r2; stores rebuilt.

### Iteration 3 — `repeat_error_count` 3 → 4 on top of r2 — REVERTED
- Hypothesis: as iteration 1; re-measured so the author has numbers on the current rules.
- Before (r2): top-1 94% (17/18), FP 78% (7/9).
- After: top-1 94% (17/18), FP 22% (2/9), abstain 67%; dev-24 moves from a wrong name to "nothing named".
- Decision: reverted (top-1 unchanged). Loop stopped after 3 iterations to report to the author.

### Author decision (2026-11-24) — `repeat_error_count` 3 → 4 — ACCEPTED (r3)
- The author reviewed iterations 1 and 3 and accepted the change outside the Loop B rule (which only lets a
  change in when top-1 improves): it cuts false positives sharply at equal top-1.
- Before (r2): top-1 94% (17/18), FP 78% (7/9), abstain 67%, unclassified 8.2%.
- After (r3): top-1 94% (17/18), top-2 94%, FP **22% (2/9)**, abstain 67%, unclassified 8.2%; 204 tests pass.
- `rules_version` r2 → r3; stores rebuilt. The example single-gap store is now dev-18 (dev-11's long division is
  no longer judged struggling under r3; `build-stores` picks the first single-gap `sub_regroup` student whose
  diagnosis traces long division to `sub_regroup`). The repeated-error test now reads the threshold from the
  config and checks the boundary (n repeats struggling, n−1 not).
- Remaining failures: dev-06, dev-17 (careless, false positives), dev-24 (`zero_in_quotient`, too little
  evidence, nothing named), dev-26 (thin student with a real gap, named rather than abstaining).

## Agent runs (no loop yet)

`python -m eval.run --split dev --agents` on r3 (18 gap students, budget 24, stable = 3 in a row), deterministic
policies only (no API key available): graph-rules median 3.5 problems to stable (final top-1 15/18), baseline-rules 5.0 (17/18),
random 8.5, fixed sequence 9.0. Loop C (LLM prompt changes) needs live runs and has not started.

## Test split — run once (2026-11-24, rules r3)

`python -m eval.run --split test --agents`, run once at the author's request after tuning ended; no change was
made in response and none will be tuned against it.
- Diagnosis: top-1 94% (17/18), top-2 100%, FP 11% (1/9), abstain 100% (3/3), unclassified 9.8%. Baseline A:
  top-1 100%, FP 100%. Failures: test-05 (careless, false positive), test-13 (truth `mult_facts_high`, ranked second
  behind `quotient_estimate`).
- Agents: median problems to stable 6.0 for all four policies; graph-rules and baseline-rules end correct for
  18/18, random and fixed for 15/18. The dev advantage (3.5 vs 5.0) did not generalise.

## Fixing false negatives (2026-11-24, author's request, measured on dev only)

Diagnosis of the misses (dev agent runs, r3): dev-02 and dev-10 (gap `mult_carry`) never stabilised because the
graph policy sorted sub-skills with no data last, so it never offered multiplication; dev-18 (gap `sub_regroup`)
lost a correct diagnosis at problem 22 because the 12-opportunity window rested on 2–3 problems (≈5 opportunities
each) and one fully correct problem lifted it to 10/12. dev-24 (`zero_in_quotient`, seen once in the log) is
"not enough evidence" by design; the graph agent already finds it by probing. test-13 was not used (test is spent).

### Agent iteration A — probe untested sub-skills first — REJECTED
- Change: with no root cause, probe the sub-skill with the fewest opportunities before the weakest one.
- Before: graph-rules stable 16/18, median 3.5, final top-1 15/18. After: stable 18/18, final 16/18, median
  **5.5** (worse than the final-answers baseline's 5.0). Rejected: the median got clearly worse.

### Agent iteration B — probe untested sub-skills only when nothing seen is clearly weak — ACCEPTED
- Change (`GraphRulesPolicy`): as A, but only while the weakest known sub-skill is above
  `struggling_max_accuracy`; otherwise practise the weakest as before.
- After: stable **18/18**, median 3.5 (unchanged), final top-1 **17/18**; mean when found 4.2 → 4.7 only because
  the two runs that never stabilised now do. Remaining miss: dev-18. 206 tests pass (2 new policy tests).

### Loop B iteration 4 — window spans at least the last 4 attempts — ACCEPTED (r4)
- Hypothesis: a window of the last 12 opportunities can rest on 2–3 problems; widening it to every opportunity
  of the last `min_window_attempts` = 4 attempts (when that is more) stops one lucky or unlucky problem from
  flipping a status, in either direction. The value 4 was fixed before measuring; no other value was tried.
- After: diagnosis on dev unchanged (top-1 94%, top-2 94%, FP 22%, abstain 67%, unclassified 8.2%); graph agent
  final top-1 17/18 → **18/18**, stable 18/18, median 3.5. 207 tests pass (1 new window test). Stores rebuilt.

## Held-out split `test2` — run once (2026-11-24, rules r4)

Seed 3303, generated after both fixes and run once with `python -m eval.run --split test2 --agents`.
- Diagnosis: top-1 100% (18/18), top-2 100%, FP 11% (1/9: test2-01, careless), abstain 100% (3/3), unclassified
  7.3%. Baseline A: top-1 100%, FP 100%.
- Agents: graph-rules stable 18/18, median 4.5, final 18/18; baseline-rules 17/18, 5.5, 17/18; random 18/18,
  9.0, 18/18; fixed 17/18, 10.0, 17/18.

## New subjects (2026-11-24, author's request)

Four procedures added in Python and TypeScript with shared fixtures: column addition, decimals add/subtract,
fractions add/subtract, multiply fractions. 12 new sub-skills, 6 new Common Core codes (slice: 52 standards, 91
buildsTowards). New `Procedure.accepts` hook: a step may accept more than one value (any common denominator up to
144; decimals compared after normalising `2.50` = `2.5`). A mutation check showed the shared fixtures never compare
trailing-zero decimals; `web/test/base.test.ts` closes that gap. The classic splits (dev, test, test2) are generated
with the original three procedures and reproduce the committed files byte for byte (tested).

## Tracking mastery: simulator variants and rule trials (2026-11-24, author's request)

**Question.** How well does the mastery rule follow the true state of a student, and does a different plain rule
do better? The author chose plain rules only (rule 3); BKT runs as a reference to beat, never in the product.

**Data.** Five simulator variants (`src/stepwise/synth/variants.py`), each with a tuning split (`-a`) and a
held-out split (`-b`), 40 students, all seven procedures, 60–90 problems per student:
`base`; `learning` (gaps close with practice, fade after breaks: the true state changes); `offgraph` (gaps
anywhere, no propagation, two hidden links the graph does not have); `noisy` (more slips, partial gaps 0.35–0.65,
a third of wrong values random); `irregular` (2–8 problems per session, breaks up to 60 days, two favourite
procedures). Splits are regenerated deterministically (`make variants`), not committed.

**Metric (fixed before any trial).** Every 5th problem, every tracker judges every sub-skill with evidence; the
judgement is compared with the simulator's true success rate at that moment (< 0.6 gap, ≥ 0.75 fine, between not
scored). Score = detect − false alarm − 2 × false mastery, averaged over the five tuning splits. Coverage and, added
after the first run as a stricter extra check, flag precision (share of struggling flags that are real gaps) are
reported. Acceptance as in the loop protocol, plus: the classic dev diagnosis and agent results must not get
clearly worse.

**Baseline r4 (tuning).** Mean score +0.511: detect 70% on base, 40% learning, 70% offgraph, 63% noisy, 28%
irregular; false alarm 1–4%; false mastery ≤ 1%; precision 22–57%. BKT reference: +0.188 (precise flags but false
mastery up to 23% on noisy students). Diagnosis of the misses: 98–115 gap judgements per split are `unknown`
(fewer than 6 opportunities); 54 noisy-split gaps are `developing` (partial gaps near 0.6); 19 irregular-split gaps
are stale. Of the false flags, about two thirds come from accuracy noise on skills truly near 0.8 and about a
third from the repeat-error rule, mostly on `add_carry` (it is exercised many times per problem, so four identical errors is easy to reach).

### Iteration T1 — decide earlier — T1c chosen on tracking, then REJECTED on the product evals
- Candidates, one change each from r4: min_opportunities 4 (T1a, +0.643); struggling ≤ 0.65 (+0.515); flag
  struggling once 3 first entries are wrong, before 6 opportunities (T1c, +0.621); same with 4 (+0.549); stale
  after 60 days (+0.515); window 8 (+0.482); recovery after 4 right (+0.508); repeat error 3 (+0.491).
- T1a has the best score but lowers precision on four of five splits (base 57% → 51%); T1c raises score and
  precision, so T1c was tried in the real rule.
- Dev product evals with T1c: diagnosis top-1 94% → 100%, FP 22% unchanged, **abstain on thin data 67% → 33%**,
  graph agent **median 3.5 → 5.5** problems. Rejected: two product metrics clearly worse. Reverted; results restored.

### Iteration T2 — fewer false flags — REJECTED
- T2a: a repeated error must also be on ≥ 25% of the window: precision +1–3 points, score +0.000. T2b: cap the
  widened window at 24: no change at all (the cap never binds). The target did not improve.

### Iteration T3 — follow students who learn — REJECTED
- T3a window spans 3 attempts (+0.513), T3b struggling with the newer half of the window at mastery → developing
  (+0.512), T3c window 8 spanning 3 attempts (+0.470). Gains of 0.002 are noise.

### Held-out splits — run once
- r4 +0.517 (tuning +0.511): the measurement transfers. T1c +0.612, T1a +0.610, BKT +0.130; no other candidate
  moves. The hardest case stays students who learn: detect 33%, precision 20%, false mastery 4% (learning-b).

**Conclusion.** r4 stays. Among plain rules the only lever with a real effect is how much evidence a status needs,
and spending less evidence buys detection at the cost of abstention and agent speed. A rule cannot both wait for
6 opportunities and follow a student whose state changes within those 6; that limit is stated in the README.

## Curriculum links: misconceptions, lessons, learning components (2026-11-24, author's request)

**Question.** Can the real curriculum say what students should learn, how it is taught and what goes wrong?
The Learning Commons export already on disk holds, under the same CC BY 4.0 licence: 8,117 Eedi misconceptions,
6,454 Achievement Network learning components, the Illustrative Mathematics 360 scope and sequence and 1,022
New Meridian mastery thresholds.

**Used.**
- Misconceptions: 29 matched by hand to 20 of our bug models (15 of 23 classified error types), `same` or
  `close`; 11 bug models have no published match (three slips, two fact-recall errors, random values, and five procedural errors) and say why.
  A test runs each procedure's bug models on 250 problems and checks that every matched bug model is classified
  as the error type it is matched under (it holds for all matches, at ≥ 60% of its wrong values).
- Lessons: 258 IM 360 lessons aligned as *addressing* a core standard, with unit and section. Many aligned
  lessons are off topic for a sub-skill (perimeter, angles), so each sub-skill has an authored hint; every
  sub-skill's top suggestion is on topic (tested).
- Learning components: 59 behind the core standards, each classified by hand: Stepwise checks 7, partly 25,
  not 27.

**Not used.** The mastery thresholds are cut scores on an IRT ability scale for assessments; they do not
translate into accuracy thresholds for the window rules.

**Findings.** IM teaches grade 4–5 division with partial quotients and reaches the standard long-division layout
in grade 6 (6.NS.B.2), while our long-division sub-skills sit under 4.NBT.B.6. Judgements are unchanged: the
links are read-only context for the diagnosis output and the teacher report. Dev diagnosis and agent results
are unaffected (no rule or simulator change); stores rebuilt; CLI/MCP parity holds for the two new queries.

## Per-entry misconception check (2026-11-24, author's request)

**Question.** The classifier names an error type, which can match several misconceptions. Can each wrong entry
say which known pattern produced it?

**Method.** For each wrong-given-prior entry the importer replays every bug model of the procedure on that step
(same step, expected value and prior entries as the simulator) and records those that reproduce the written
value exactly. Bug models that choose between options are enumerated: a stand-in random generator walks every
`choice`, small `randint` and both sides of each weighted coin. `random` never fits. Fits matched to a
misconception become `(Entry)-[:FITS]->(Misconception)`, also in teacher summaries.

**First run.** `adjacent_fact` (1,002 entries) was never recognised: it decides with `rng.random() < 0.7`,
which the enumerator first refused. Treating `random()` as a two-sided coin fixed it.

**Result** (`python -m eval.fits`, truth bug log as reference; nothing was tuned on these numbers):

| split | wrong entries | recall | unique | mean fits | false fit (random) | misconception precision | misconception recall |
|---|---|---|---|---|---|---|---|
| dev | 1396 | 100% | 89% | 1.11 | 0% of 142 | 95% of 414 | 100% |
| base-a | 1805 | 100% | 87% | 1.13 | 0% of 288 | 97% of 831 | 100% |
| learning-a | 1911 | 100% | 88% | 1.13 | 2% of 319 | 97% of 859 | 100% |
| offgraph-a | 1721 | 100% | 89% | 1.11 | 1% of 264 | 98% of 771 | 100% |
| noisy-a | 1786 | 100% | 90% | 1.11 | 1% of 1019 | 97% of 770 | 100% |
| irregular-a | 727 | 100% | 85% | 1.15 | 2% of 122 | 96% of 335 | 100% |

Recall is 100% partly by construction (the check replays the patterns that made the data); the informative
numbers are ambiguity (one pattern fits 85–90% of entries, 1.11–1.15 on average) and misconception precision
(2–5% of named misconceptions come from a slip or fact error that happens to look the same). On real children,
values no pattern reproduces fall back to the error-type match. Judgements are unchanged; 411 tests pass
(6 new); stores rebuilt; CLI/MCP parity holds.

## Loop C: agent efficiency, rule-based graph policy (2026-11-24, author's request, dev only)

**Finding first.** `eval/results.md` and the README still show the graph policy's dev median as 3.5. The code has
given 7.0 since `b09514d` (checked at `b09514d`, `2a0ca69`, `de5c610`), against 5.0 for the final-answers
baseline. With only subtraction, long division and multiplication registered, the same code gives 3.5 again, so
the cause is the four procedures added in `b09514d`. When nothing is clearly weak, the policy probes the untested
sub-skill with the fewest opportunities. The first problem (long division 756 ÷ 4) never touches the nine new
sub-skills (`add_*`, `dec_*`, `frac_*`), so they are probed first. The simulator never plants a gap in them, so
those problems cannot find a dev gap: about 65 problems went to them before the diagnosis became stable.
Random selection fell 16/18 → 9/18 for the same reason (seven procedures, 85% not long division). The test and
test2 agent numbers in the README predate the new procedures too. Both splits are spent, so they were not rerun.

### Iteration C1 — probe beneath the practised procedures first — REJECTED
- Hypothesis: if coverage probes look first at untested sub-skills reachable along REQUIRES from the procedures
  the student attempted (new named query `practice_scope`), and at the rest of the graph only when none are left
  there, the median falls back toward 3.5. Risk named in advance: a `mult_carry` gap is not beneath long division.
- Before (dev, budget 24): graph-rules stable **18/18**, median **7.0**, mean when found 8, final top-1 **18/18**,
  rejections 0, 38% not long division.
- After: stable **16/18**, median **4.0**, mean when found 4.2, final top-1 **16/18**, rejections 0, 23% not long
  division. Other policies unchanged (they do not use this code).
- The two failures are the `mult_carry` students (dev-02, dev-10). Once the long-division scope was resolved, the
  fallback took the rest of the graph in alphabetical order (`add_*`, `dec_*`, `frac_*` before `mult_carry`), and the
  budget ran out.
- Rejected: the target improved, but stable-within-budget and final top-1 both got clearly worse. Reverted; no
  results file changed.

### Iteration C2 — then widen to the closest untried procedure — REJECTED; loop stopped
- Hypothesis (from C1): when nothing beneath the practised procedures is left unresolved, probe the sub-skills of
  the untried procedure sharing the most sub-skills with them (USES; new query `nearby_procedures`, ties by id)
  before the rest of the graph. C1's note expected that procedure to be multiplication. Counting before the run
  showed **decimals** shares 3 sub-skills with long division (`place_value`, `sub_no_regroup`, `sub_regroup`),
  multiplication 2; along REQUIRES chains they tie at 3. Nothing in the graph ranks multiplication first, only the
  simulator's choice of where gaps are planted, so the rule was run as logged rather than adjusted to fit.
- After: stable **16/18**, median **4.0**, mean when found 4.2, final top-1 **17/18**, rejections 0, 23% not long
  division. Other policies unchanged.
- dev-02 and dev-10 (`mult_carry`) again: the decimals ring took 11–12 problems (`add_*` probes go to addition
  problems; `dec_align` needs about six decimals problems), so dev-10 reached multiplication at problem 22 and was
  right only on the last problem; dev-02 never got there.
- Rejected: stable-within-budget and final top-1 clearly worse. Reverted. Two iterations in a row without an
  accepted gain, so the loop stops here (section 21).

**Where this leaves the claim.** With seven procedures, the graph policy is faster when the gap lies beneath the
procedure being worked (median 4.0 in both iterations), but any breadth-first coverage spends problems on
sub-skills the simulator never makes weak. The current committed policy (r4) is unchanged: dev median 7.0,
18/18 stable, against 5.0, 17/18 for the final-answers baseline.

## Repository review fixes (2026-11-24, author's request; not tuning)

Bugs and gaps found by reading the whole repository, fuzzing the seven procedure modules (400 problems each,
garbage and random entries) and trying edge cases through the CLI. No threshold, rule or policy changed: the dev
diagnosis and agent tables are identical before and after, and rebuilt stores have the same counts per label.

| Problem | Fix |
|---|---|
| A value such as `²` passes `str.isdigit` but `int` rejects it, so one entry aborted a whole session import; `٣` counted as 3 in Python but not in the browser engine | Digits are ASCII 0–9 only (`procedures/base.py::is_digits`); such values are wrong entries |
| A browser session downloaded mid-problem and again later left mastery stale: the attempt was known, so its new entries never triggered a recompute (2026-11-24 fix above, "recompute only for attempts new to the store", was too narrow) | Recompute also when a known attempt has more entries or a later end; an unchanged re-import still writes nothing |
| Two students with the same pseudonym were merged silently in the class store (the browser defaulted everyone to `me-01`) | `import-summary` refuses a summary whose mastery versions differ from those held under the alias; each browser gets its own random pseudonym. Not caught: two students under one alias with no skill in common |
| `diagnose` and the teacher report always said the data is synthetic, also for a captured session | Both state the source from `Attempt.mode`; summary entries carry `mode`, and `stores/class.rl` was rebuilt with it (7,001 nodes, 14,310 relationships, as before) |
| `diagnose --alias` with an unknown alias printed a diagnosis for nobody | Error naming the students in the store |
| Malformed events, a missing store or an unknown query printed a traceback | One `error:` line, exit code 2 |
| `replaces` was not checked; times were compared as strings whatever their form; the session fallback was not checked for rejection | `replaces` must be an earlier entry on the same step; times are stored as UTC `…sssZ`; a rejected fallback raises |
| `anthropic>=0.40` predates the parameters the live agent sends | `anthropic>=2.13` (parameters checked in that release; the live agent is still unrun) |
| README did not say that the agent policies choose among different numbers of procedures, or that the diagnosis tables cover three procedures only | Stated above the agent table and under Limits |

429 tests pass (9 new), 763 web unit tests, 6 browser tests, `scripts/verify_relate_cli.py` ALL OK.

## Classifier pass (2026-11-24, author's request)

A rule-by-rule read of the classifiers in the seven procedure modules, with each doubtful rule measured before
anything changed. Measures: the bug model that produced each wrong entry against the error type given
(`dev` and `base-a`, from the truth files' bug logs, read by a script and never loaded into a store); the label
given to each of the nine wrong digits on a step (300–600 generated problems); the dev diagnosis and agent
tables; the tracking score. No test split was read.

Two bugs, fixed outside the loop (the simulator never writes these values, so no table moves):

| Problem | Fix |
|---|---|
| A digit typed as `07` was judged right on its step, but the final answer was read from the raw text, so a fully correct attempt counted as a wrong final answer (subtraction, addition, multiplication, long division; Python and browser) | The final answer reads each box as the step check does (`base.joined_digits`, `joinedDigits`) |
| The decimals `align` step accepted the number unchanged (2.5 for 2.50, equal after stripping zeros), and the grid already showed both numbers padded, so `dec_align` was credited for nothing | `align` needs the number written out to the places (`2.500` is fine); unpadded is `E_DEC_ALIGN`, and the columns can still be worked since the value is right; the grid shows each number as given, points lined up |

Loop A, one change per iteration:

| Iter | Change | Bug model → label (dev, base-a) | Arbitrary wrong digit | Dev tables, tracking | Kept |
|---|---|---|---|---|---|
| A1 | Multiplication row sum: off by 1 or 2 in a column with no carry in or out is `E_ADD_BASIC`, not `E_ADD_CARRY`; one too many stays `E_ADD_CARRY` (a carry that was not there, which is what the `add_rows_carry` pattern writes) | unchanged | −1, ±2 in such a column: carrying error → addition slip | identical, +0.511 | yes |
| A2 | Subtraction and addition, columns without regrouping: off by one checked before place value | slips called place value 3 → 0 (dev), 10 → 0 (base-a), but true misalignments called a slip 0 → 5 of 18 (dev), 0 → 13 of 46 (base-a) | ±1 slip called place value 13% → 0% | identical, +0.511 | **no**: more true labels lost than gained; stated under Limits |
| A3 | Multiplication, single-digit step: "wrong carry added" matches only the carry one off, not any carry 0–8 (on the last, whole-number step any carry still matches) | unchanged | unclassified 1% → 26%; carry error with no carry in 26% → 0%; fact error still 71% | identical, +0.511 (+0.512 measured alone) | yes |

A first form of A3 also cut the fact set to the four neighbouring facts: dev unclassified rose from 8.2% to
10.4% and 34 of 114 true fact errors lost their label, so it was dropped. The fact set is the one the simulator
draws from, so its width cannot be judged on synthetic data; that needs children's entries.

Not changed, stated under Limits in the README: "regrouping missed" for any wrong digit in a regrouping
column; one skill per step; trivial steps counted as opportunities.

The parity fixtures now also hold probe attempts (three problems per procedure, every step answered with each
digit 0–9 and then corrected, and one attempt typed loosely): 607 problems, 5,203 entries. The browser engine
agrees with Python on all of them.

437 tests pass (8 new), 1,225 web unit tests, 6 browser tests.

## Judgements cite newer practice: rules r5 (2026-11-24, author's request; not tuning)

Found in a browser walkthrough: a student failed regrouping in five divisions, then in six subtraction
problems. `sub_regroup` became `struggling` during the fifth division and, because a Mastery node was written
only on a status change, the judgement kept citing those five divisions; the six subtraction problems (about 20
more regrouping errors) appeared nowhere as evidence, while `diagnose` said "on its last 7 opportunities".

- Change: a new Mastery version is written when the status changes **or** the window's evidence differs; it
  SUPERSEDES the previous one. Unchanged evidence still writes nothing. Statuses are computed as before.
  `rules_version` r4 → r5; stores rebuilt. The report timeline collapses renewals into one run per status.
- Dev diagnosis table: identical (top-1 94%, FP 22%, abstain 67%).
- Dev agents (rule policies): graph stable 18/18 → 17/18, median 7.0 → 7.0, final correct 18 → 17; final-answers
  17/18, median 5.0 (mean when found 6.8 → 6.6); fixed sequence median 9.0 → 8.0; random unchanged.
- The lost student, dev-28 (gap `mult_facts_high`): ends on `quotient_estimate`. The first explanation given
  here (the r2 lowest-accuracy clause ranking on fresher numbers) was wrong; see the correction below.
- Cost: the dev class store grows from 1,224 to 5,528 Mastery nodes and 14,310 to 77,581 relationships
  (`class.rl` 18 MB → 31 MB).

### Correction, and iteration B4 on r5 (2026-11-24, author's request, dev only)

**Correction.** The explanation above for dev-28 was wrong. At the end of its run `mult_facts_high` is `unknown`
(3 opportunities), not outranked on accuracy: under r5 the graph agent spent problems 11–20 on subtraction because
`sub_regroup` (true level "ok", 0.84) stayed `struggling` through the repeat-error rule alone while its accuracy
rose to 0.79 (4 `E_SUB_REGROUP` among 20–24 opportunities in a window widened to the last 4 attempts). Under r4
the agent's earlier choices differed (it read the older counts) and it never entered that run. The root-cause
ranking is not involved, so the ranking iteration that was proposed would not address it.

- Hypothesis (stated before the change): a repeated error type counts toward `struggling` only when it is also on at
  least 25% of the window's opportunities. Skills exercised many times per problem then stop being flagged by a
  handful of slips, and the graph agent stops chasing them. This is tracking trial T2a, rejected there because the
  tracking score did not move; it was never measured on the agent.
- Change: `repeat_error_min_share: 0.25` in `rules/config.json` (the key already exists).
- Accept only if, on dev: the graph agent's stable count or median improves; diagnosis top-1 does not fall,
  false positives do not rise, abstention does not fall; `pytest -q` passes; no other reported number gets
  clearly worse. Otherwise revert.
- Result: diagnosis table identical (top-1 94%, FP 22%, abstain 67%). Graph agent **stable 17/18 → 16/18**, median
  7.0 → 7.0, final correct 17 → 16. dev-28 still does not stabilise; dev-22 (gap `mult_facts_low`) now never does.
  Final-answers, random and fixed-sequence unchanged.
- **REVERTED** (the agent got worse, the target case did not recover). r5 stays. One iteration so far in this loop.

## Review fixes on r5 (2026-11-25, author's request; not tuning)

From a code review of 21ef038. `rules_version` stays r5: no status is computed differently.

- A judgement whose numbers changed on the same evidence entries (e.g. a session downloaded mid-problem and
  imported again once finished: the final answer is now right) was not renewed, so the current node could state
  an old accuracy or repeated error. The renewal check now also compares `opportunities`, `first_entry_accuracy`
  and `repeated_error`.
- Mastery nodes carry `seq`; `skill_timeline` and the summary export order versions by it. They ordered by
  `as_of, id`, and ids sort as text (`…:10` before `…:9`), which mattered once a skill has ten or more versions
  sharing an `as_of` (the class store has 256 skills with ten or more versions). Stores without `seq` fall back
  to the number at the end of the id.
- Teacher summaries carry entries only for the current versions (the author's choice): r5 had made them carry
  339 of dev-18's 352 first entries, against rule 10. Superseded versions keep their numbers and
  `evidence_count`. Importing a newer summary removes the links and entries no current version cites. dev-18 in
  the class store: 339 → 168 entries; class store 8,878 → 3,967 entries, 77,581 → 22,879 relationships.
- A summary's `rules_version` now comes from the current judgements (it came from the oldest version of the first
  skill).
- The class report test checks the judgement sentence ("N of the last M first attempts … (up to …)") and the
  collapsed timeline again.
- Stores rebuilt. Every diagnosis in the three stores is identical before and after (including the procedures
  counted as practised). Dev diagnosis and agent tables unchanged. CLI/MCP parity check: ALL OK.


## Review Phase C: what the graph contributes (2026-11-25, STEPWISE_REVIEW_PROMPT.md; dev only)

Measurements, not tuning: no rule, query, classifier or simulator changes. Both methods were defined and written
here **before** any of their numbers were looked at. All code is in `eval/`.

**C1 definitions** (`eval/ablations.py`, reported by `python -m eval.run --split dev`):
- *no-paths*: the identical current Mastery statuses; candidate causes are all sub-skills (not whole-procedure
  skills) currently `struggling`, ranked by first-entry accuracy (lower first, then skill id). No REQUIRES
  traversal. Scored exactly like the graph method (top-1, top-2, FP, abstain).
- *A, thresholded*: Baseline A's all-time first-entry accuracy per skill, but a skill is named only with at least
  `min_opportunities` (6) first entries and accuracy at most `struggling_max_accuracy` (0.60), lowest first. The
  original Baseline A is kept and relabelled "names any skill below mastered".
- Expectation stated before running: since r2 the graph names the lowest-accuracy struggling node on each path,
  and the globally weakest struggling sub-skill is always the weakest node of its own path, so graph and
  no-paths should agree on top-1, FP and abstention; they can differ only in which skills appear after the first.

**C2 definitions** (`eval/silos.py`, `python -m eval.silos --split dev`):
- Same problem sequences: each dev student's committed session, imported one attempt at a time.
- *shared* (the product): one store; every procedure's steps feed the same sub-skill judgements.
- *siloed*: one store per procedure, each holding only that procedure's attempts, so a `subtract` step in long
  division and a regrouping column in subtraction never count toward the same `sub_regroup` judgement. Mastery
  rules, root cause and ranking are the product's, run unchanged in each silo store. The siloed diagnosis merges
  the silos' causes, ranked as the product ranks them (accuracy, then skills explained, depth, id).
- Metrics after each problem k, on the 18 gap students: (1) problems until a true gap skill first leaves `unknown`
  (shared: its judgement in the one store; siloed: in any silo); (2) problems until the diagnosis is correct and
  stable (top-1 a true gap on 3 consecutive problems, as in the agent table); (3) final top-1 correct. Also, at the
  end of the session for all 30 students: top-1, FP and abstention, as in the diagnosis table.

**C1 result** (dev, rules r5; `python -m eval.run --split dev`):

| method | top-1 | top-2 | FP | abstain |
|---|---|---|---|---|
| graph (`root_cause`) | 94% (17/18) | 94% (17/18) | 22% (2/9) | 67% (2/3) |
| no-paths ablation | 94% (17/18) | 94% (17/18) | 22% (2/9) | 67% (2/3) |
| Baseline A thresholded | 94% (17/18) | 94% (17/18) | 11% (1/9) | 67% (2/3) |
| Baseline A (names any skill below mastered) | 100% (18/18) | 100% (18/18) | 78% (7/9) | 0% (0/3) |

As expected before running: the path changes no headline number. The graph and the no-paths ablation differ for
2 students, both two-gap students (dev-23, dev-30), only in the second skill: the path removes the other true gap
from the list because it lies on the same path. The thresholded Baseline A matches the graph's top-1 with one false
positive fewer. So on these data the accuracy, false-positive and abstention numbers come from the evidence rules
(window, 6-opportunity minimum, struggling threshold), not from REQUIRES traversal. What the path does add is not
measured by these columns: the explanation (`long_division -> sub_regroup`, which struggling skills a cause
explains) and the unresolved prerequisites beneath a cause, which the graph policy probes.

**C2 result** (dev, `python -m eval.silos --split dev`, committed sessions, 3–50 problems):

| evidence | gap leaves unknown: found / median | correct and stable: found / median | final correct | FP (end) | abstain (end) |
|---|---|---|---|---|---|
| shared (product) | 17/18 / 8 | 17/18 / 8 | 17/18 | 22% (2/9) | 67% (2/3) |
| siloed per procedure | 17/18 / 8 | 17/18 / 10 | 17/18 | 33% (3/9) | 100% (3/3) |

A small effect, in both directions. Shared evidence makes the diagnosis stable sooner for dev-16 (5 vs 11 problems)
and dev-23 (7 vs 8), later for dev-22 (17 vs 11); one careless student fewer gets a false alarm (dev-12). Siloed
abstains on all three thin-data students, because no single procedure reaches 6 opportunities; shared names
dev-26's true `sub_regroup` gap from 6 problems, which the abstention metric counts against it. The committed
sessions are about half long division, so most gaps already gather enough evidence inside one procedure.

Not run, and stated as such: C2 over the agent policies' sequences, where switching procedure is the point. It
was not in the definitions above, so it is not added after seeing these numbers without the author's decision.

**C5 definitions** (written before any C5 number was computed; `eval/agents.py`):
- *Practice on the true gap* (every policy, dev gap students, the existing agent runs: same students, first
  problem and seeds, budget 24): over problems 2–24 (the ones the policy chose), the first-entry opportunities on
  steps that EXERCISE a true gap skill, divided by all first-entry opportunities on sub-skill steps. Opportunity as
  in the mastery rules (first entry, `correct_given_prior` set). Pooled over students and reported as a count and
  a share; the per-student median share is reported too.
- *Learning gain* (every rule policy, the `learning` simulator variant's tuning split `learning-a`, its gap
  students only, budget 24): for each student, the mean over its true gap skills of (hidden proficiency after the
  last problem − hidden proficiency at the start). Reported as median and mean over students, with n. The
  `learning` variant learns from practice by design (each opportunity closes 3–15% of the distance to 0.85), so a
  gain shows that targeting has an effect *in the model*, not that real children learn faster. The held-out
  `learning-b` split is not used. Known before running: the final-answers policy cycles through three procedures
  only, so it cannot practise a gap that lives only in the four later procedures.
- Product change needed for the measurement: `run_session` takes an optional simulator object so the evaluation
  can read its proficiency afterwards. No behaviour changes; the dev agent table must stay identical.

**C5 result** (dev agent table and `learning-a`; the existing agent columns are identical to before):

| policy | practice on true gap, pooled (dev) | median student (dev) | learning gain, median / mean (learning-a, n=24) | gain > 0.05 |
|---|---|---|---|---|
| graph-rules | 1081/4385 (25%) | 22% | +0.415 / +0.370 | 24/24 |
| baseline-rules (final answers) | 655/3257 (20%) | 20% | +0.389 / +0.288 | 17/24 |
| random | 175/2462 (7%) | 5% | +0.242 / +0.248 | 24/24 |
| fixed-sequence | 367/2706 (14%) | 12% | +0.323 / +0.263 | 17/24 |

Breakdown added **after** seeing the table above (not part of the definitions), by where the gap lies:

| gaps | graph-rules median / mean | baseline-rules median / mean |
|---|---|---|
| only in the three classic procedures' sub-skills (n=17) | +0.447 / +0.418 | +0.464 / +0.393 |
| in a later procedure's sub-skill (n=7) | +0.296 / +0.254 | +0.000 / +0.034 |

So the graph policy's learning-gain lead comes from reaching gaps in procedures the final-answers policy never
offers (known before running, see the definitions). Where both can reach the gap, they are about equal. On dev
the graph policy puts 25% of practice on the true gap against 20%: a small lead, while the final-answers policy
reaches a correct stable diagnosis sooner (median 5.0 against 7.0 problems).

**C3 (author's decisions, 2026-11-25; no rule changes).** A5 found the multi-hop case already in dev: dev-22's
cause `mult_facts_low` lies three hops below `long_division` (`→ quotient_estimate → mult_facts_high →`), through
two prerequisites the student is not struggling with; on dev 9 of the 18 correctly named causes lie two or more
hops deep. dev-22 is the README's second worked example; the teacher report already prints its full path. The
simulator is not independent per skill (a gap weakens the skills that require it by a quarter of its shortfall,
`PROPAGATION = 0.25`); the README's limits say so. Procedures: the two fraction procedures join the final split
(C4); column addition and decimals are labelled *experimental* (`Procedure.experimental`, CLI help and output,
browser menu; `tests/test_experimental.py`) and stay out of headline claims.

**C4 definitions and freeze** (written before the final split was generated; author's decision to freeze r5 as is).
- Frozen at commit 24bd5b6: rules r5 (`src/stepwise/rules/config.json`), classifier and importer, procedures,
  diagnosis, agent policies and validator (git tree `src/stepwise` = `8098cbcefa23`), named queries (`queries` =
  `1289754de856`). Nothing under those paths changes before the final numbers are written down.
- Split `final`: the `base` simulator restricted to the five evaluated procedures (subtraction, multiplication,
  long division, fraction add/subtract, fraction multiply), seed 5501, 240 students, archetype shares as every
  split (single gap 40%, two gaps 15%, careless 15%, clean 10%, thin 10%, slow 5%, late gap 5%), 60–75 problems
  (thin: 4–8), gaps drawn from the sub-skills of those procedures. Generated once with
  `python -m stepwise generate --split final` and committed.
- Run exactly once, in this order: `python -m eval.run --split final --agents` (diagnosis with the C1 ablations,
  per archetype, 95% Wilson intervals on top-1 / FP / abstain, top-1 by whether the gap is in a fraction sub-skill;
  agent table with the C5 practice-on-gap columns) and `python -m eval.silos --split final`. Whatever comes out
  replaces the test and test2 numbers in the README; test and test2 stay described as run under r3 and r4.
- Seen before the freeze, on the tuning split base-a (all seven procedures, 60–75 problems): graph top-1 23/24,
  FP 5/12 (dev: 2/9), abstain 4/4; thresholded Baseline A FP 2/12. Expectation: the final FP rate is higher than
  dev's, because longer sessions give slips more chances to cluster. Not tuned (author's decision).

**C4 result** (split `final`, run once at commit eb3335d with the frozen code; full tables in eval/results.md):

| method | top-1 (144 gap) | FP (72 no-gap) | abstain (24 thin) |
|---|---|---|---|
| graph (`root_cause`) | 90% (129/144; 95% CI 84–94%) | 36% (26/72; 26–48%) | 83% (20/24; 64–93%) |
| no-paths ablation | 90% (130/144; 84–94%) | 36% (26/72; 26–48%) | 83% (20/24; 64–93%) |
| Baseline A thresholded | 91% (131/144; 85–95%) | 15% (11/72; 9–25%) | 83% (20/24; 64–93%) |
| Baseline A (any skill below mastered) | 99% (142/144) | 92% (66/72) | 0% (0/24) |
| Baseline B (final answers) | 0% (0/144) | 100% (72/72) | 12% (3/24) |

Worse than dev on false positives (36% against 22%), as the base-a check predicted; reported as is. FP by
archetype: careless 23/36, clean 2/24, slow 1/12. Top-1 by gap place: original sub-skills 81/96, fraction
sub-skills 37/37, both 11/11. Misses: `zero_in_quotient` 10 of 18 (little evidence), `add_carry` 4 of 13,
two true gaps ranked second.

Shared versus siloed (`eval.silos --split final`): gap leaves unknown 131/144 both, median 12 against 14 problems;
correct and stable 131/144 both, median 14 against 16; final top-1 129 against 131; FP 26 against 28; abstain 20
against 21. Paired count, made after the run from the listed differences: shared evidence judged the gap sooner
for 28 students and later for none; stable sooner for 28, later for 3.

Agents (144 gap students, budget 24): graph-rules stable 122/144, median 7.0, ends correct 117/144, practice on
gap 21% (6625/31291); baseline-rules 84/144, 13.0, 82/144, 11% (2873/26351); random 89/144, 18.0, 91/144, 7%;
fixed-sequence 83/144, 17.0, 83/144, 9%. Breakdown by gap place, made **after** the run (a deterministic
recomputation of the same runs, not written to results.md):

| policy | original sub-skills (n=96): stable / median / ends correct | fraction (n=37) | both (n=11) |
|---|---|---|---|
| graph-rules | 84/96 / 6.0 / 83/96 | 27/37 / 9 / 24/37 | 11/11 / 3 / 10/11 |
| baseline-rules | 76/96 / 7.0 / 74/96 | 0/37 / 25 / 0/37 | 8/11 / 6 / 8/11 |
| random | 59/96 / 18.5 / 58/96 | 20/37 / 21 / 23/37 | 10/11 / 15 / 10/11 |
| fixed-sequence | 75/96 / 10.0 / 75/96 | 0/37 / 25 / 0/37 | 8/11 / 10 / 8/11 |

The final-answers and fixed policies cannot offer fraction problems, so the fraction column is out of their reach
by construction. Where every policy can reach the gap the graph policy leads by less (84 against 76 stable,
median 6 against 7); on dev it was slower (7.0 against 5.0). Not reliably faster.

**C7 headline** (written from the tables above): *On 240 held-out synthetic students Stepwise names the true gap
as often as a careful per-skill rule (90% against 91%), with more false alarms on careless students (36% against
15%); what the graph adds is the prerequisite path with its evidence, earlier judgements because every procedure
feeds the same skills (sooner for 28 of 144 students, later for none), and practice that follows the gap into other
procedures (a stable diagnosis for 122 of 144 against 84).*

## Review Phase D: cleanup (2026-11-25, STEPWISE_REVIEW_PROMPT.md; no rule, query, classifier or simulator changes)

- D1 naming: *policy* = a deterministic chooser, *agent* = only the language-model agent, in the README, DESIGN,
  ADDING_A_PROCEDURE, CLI help (`diagnose --no-next`, old `--no-agent` kept) and evaluation output
  (`eval.run --policies`, old `--agents` kept; `make policies`). Module paths unchanged. Dev tables identical.
- D2: the build brief moved to docs/BUILD_BRIEF.md without the scoring table and the remark about earlier winners;
  RELATE_BUILD_PROMPT.md, a byte-identical copy of the old brief, removed. CLAUDE.md and the AI-use disclosure
  updated.
- D3: misconception fits, final-answers-only and the fourteen tracking rules moved to docs/APPENDIX_EVAL.md, each
  with why it is weak evidence; one pointer line in the README.
- D4: the `test` and `test2` agent sections (three procedures) deleted from eval/results.md; the README had none
  left after C4.
- D5 (author's decision): `test`, `test2` and `final` sessions and truth files are no longer tracked except five
  sample students each. data/MANIFEST.sha256 holds the SHA-256 of all 660 evaluated files, taken from the committed
  blobs; `make data` (scripts/make_data.py) regenerates them in about 2 s and fails on any difference;
  tests/test_data.py regenerates into a temporary directory and checks every file (a corrupted manifest line makes
  it fail). Evaluations refuse a split that has only its samples. Git history still holds the files, so the
  clone is not smaller; the checkout is about 33 MB smaller.
- D6: Learning Commons' licence page, Knowledge Graph terms and learningcommons.org terms of use read on
  2026-11-25. ATTRIBUTION.md now has a per-source table (each source keeps its own licence; the Coherence Map is
  CC0), Learning Commons' credit lines, the row-level standards statement (all 52 rows CC BY 4.0, Common Good
  Learning Tools), the changes made, IM 360 scope and sequence only, no endorsement, not for high-stakes decisions.
  The README data section and the teacher report footer carry the same credits (tested). Open point for the author,
  not resolved here: learningcommons.org terms s.4.2(a) forbid reproducing or modifying "Services", defined to
  include data, while s.3.3 puts Content under its own open licences; the two read against each other for
  redistributed export files.
- D5 follow-up: on Windows CI the generator wrote CRLF and git checked data out with CRLF, so the byte check
  failed there. The generator now writes LF bytes on every OS (output on macOS and Linux unchanged: `make data`
  still matches all 660 hashes) and `.gitattributes` keeps data files byte-exact on checkout. This touches
  `src/stepwise/synth/` after the final run; it changes no byte of the evaluated data.

## Review Phase E (2026-11-25)

- E1: README "Explore it yourself": three `relate` CLI commands on a copy of the demo store (root-cause paths, one
  attempt with its replaced entries, one skill's judgement history over `SUPERSEDES`); `make verify-cli` runs the
  block as written in bash and checks each output.
- E2: `schema.RELATIONSHIPS` lists all 25 (from, type, to) relationships in three layers;
  `scripts/schema_figure.py` draws docs/media/schema.svg with Graphviz. A test checks that the list equals the
  relationships in the three committed stores plus a policy run (removing one entry fails it) and that the
  committed .dot is current.
- E4, prepared, not published: the repository is private, and the brief says to publish once it is public.
  The built page's only requests are its own files (Vite preload, the wasm); the wasm imports no network function
  (only crypto, clock, timezone and storage slots). The notice now says nothing is sent and the page makes no
  requests once loaded; the e2e test asserts no request to another origin and none at all after loading (an
  injected `fetch` fails it). `.github/workflows/pages.yml` builds and deploys `web/dist` and is skipped while
  the repository is private. Left for the author: make the repository public, set Pages source to "GitHub
  Actions", then the README and Devpost link get added once the page is live (no dead link before that).
- E3: deferred by the author ("skip for now, I will do it later"); every student stays synthetic until then.
- E5: declined by the author (keep r5): no rule change after the final run, and each version keeps the exact
  window it was judged on (design rule 6). Recounted on the current class.rl: 4,304 of 5,128 later versions
  repeat their predecessor's status; the README limits say so.
- E6: not started ("only if everything else is finished"; first in the cut order).
- docs/REVIEW_OUTCOME.md: the final report of the review (section 10 of the brief).

## Classroom simulator variant (2026-12-09)

Asked by the author: make the synthetic students closer to real ones, still labelled synthetic. Not a tuning loop:
no rule, threshold, classifier or query changed, and `dev`, `test`, `test2` and `final` are byte-identical (the
manifest only gained the new split's 480 lines).

- Change: `src/stepwise/synth/classroom.py`, a new variant `classroom` (own bug per student and step kind,
  weight ×6, switching between sessions; instance difficulty on facts, borrowing across zero and common
  denominators; fast slips and slow skill errors; classes of 30 practising in lessons on school days with a weekly
  topic and slips growing within a session). The agent comparison simulates these students too (`student_for`).
  Abandoned problems and skipped steps were left out on purpose (author's choice).
- Constants were set on a scratch seed (9901, 60 students) from behaviour statistics only, no diagnosis run:
  sessions 10–20 → 8–15 minutes (about 15 problems a lesson looked too many) and bug switching 0.15 → 0.08,
  limited to bugs the student has shown (6 switches per student, mostly on step kinds never got wrong, was not
  plausible). Then: own bug in 76% of a student's errors on a weak step kind (median), slips 2.3 s against 5.5 s
  for skill errors, error rate on the weak skill 0.37 / 0.59 / 0.92 on easy / typical / hard instances.
- Split `classroom` (seed 6601, 240 students) generated once with the frozen constants, run once
  (`python -m eval.run --split classroom --policies`): graph top-1 81% (117/144), FP 28% (20/72), abstain 83%
  (20/24); thresholded per-skill rule 80% / 11% / 88%; no-paths 78%. Policies: graph rules stable 131/144 (median 8),
  final-answers rules 88/144 (median 13). Unclassified 12.7% (final 12.4%).
- Read after the run, nothing changed: of 27 misses, 17 had fewer than 6 first entries on the gap skill (weekly
  topics: each student covers 2–3 procedures in 2–3 weeks, e.g. `zero_in_quotient` with two long divisions),
  3 saw the gap mostly on easy instances (×2 conversions read as "developing"), 6 ranked the gap second, and
  `classroom-109` was judged "developing" on its last 12 fraction entries (8 right) from a week before.
- "Bug migration" (Brown & VanLehn's repair theory) could not be checked: the copy found is a scanned PDF with no
  text. The docs call switching between sessions a design assumption and cite only Brown & Burton (1978).

## Rules r6: name a cause only when all-time accuracy agrees (2026-12-10)

Asked by the author after the final split showed the graph's false alarms at 39% (28/72) against 17% for the
thresholded per-skill rule. This reverses the earlier "freeze r5, no FP tuning" decision (E5), at the author's
request. Tuned on `dev` and the six `-a` tuning splits only; `final` and `classroom` were not looked at to choose.

- Cause, read from the r5 write-up: careless students on 60–75 problems sometimes get four slips of one error type
  inside a skill's 12-opportunity window (the repeat-error clause), so the skill is "struggling"; an all-time
  average smooths the cluster out. 25 of the 28 final false alarms were careless students.
- Change: every Mastery version also states all-time first-entry accuracy and count; `diagnose()` names a
  struggling cause only with >= 6 all-time opportunities and all-time accuracy <= `cause_max_alltime_accuracy`.
  Otherwise the skill is listed as "struggling recently, not overall (watch)". Mastery statuses are unchanged.
- Tuning pool: dev, base-a, noisy-a, irregular-a, learning-a, offgraph-a (138 gap, 69 no-gap, 23 thin students).

| gate | top-1 | false alarms | abstain |
|---|---|---|---|
| off (r5) | 98/138 (71%) | 29/69 (42%) | 20/23 |
| 0.60 (chosen) | 97/138 (70%) | 8/69 (12%) | 20/23 |
| 0.70 | 98/138 (71%) | 18/69 (26%) | 20/23 |
| thresholded per-skill rule | 101/138 (73%) | 12/69 (17%) | 20/23 |

- dev with 0.60: diagnosis top-1 17/18, FP 2/9 → 1/9, abstain 2/3; graph policy stable 17/18, median 7.0
  (unchanged), practice on true gap 25%.
- Frozen at commit `fd67619`; split `final2` (variant final, seed 7701, 240 students) generated after the freeze
  and run once. `final` and `classroom` were re-run under r6 as well; they were seen before, so they are not an
  independent check.
