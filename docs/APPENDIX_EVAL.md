# Appendix: numbers that are weak evidence

These results are real outputs of the code, but each is high or low largely by construction. They were moved
out of the README's main results (review item D3) so that they are not read as findings. Every student here is
synthetic.

## 1. Misconception fits (`python -m eval.fits`)

*Why it is weak evidence:* the per-entry check replays the same error patterns that the simulator used to make the
wrong entries, so a high score mostly shows that the code agrees with itself, not that it would explain a real
child's errors.

For every wrong entry, the importer replays each known error pattern of that step and links
`(Entry)-[:FITS]->(Misconception)` when a pattern reproduces the written value exactly. Recall = the simulator's
true pattern is among the fitting ones; unique = exactly one pattern fits; false fit = a randomly generated wrong
value that some pattern happens to reproduce; misconception precision = a named misconception is the true one.

| split | wrong entries | recall | unique | mean fits | false fit (random wrong values) | misconception precision | misconception recall |
|---|---|---|---|---|---|---|---|
| dev | 1396 | 100% | 89% | 1.11 | 0% of 142 | 95% of 414 | 100% |
| base-a | 1805 | 100% | 87% | 1.13 | 0% of 288 | 97% of 831 | 100% |
| learning-a | 1911 | 100% | 88% | 1.13 | 2% of 319 | 97% of 859 | 100% |
| offgraph-a | 1721 | 100% | 89% | 1.11 | 1% of 264 | 98% of 771 | 100% |
| noisy-a | 1786 | 100% | 90% | 1.11 | 1% of 1019 | 97% of 770 | 100% |
| irregular-a | 727 | 100% | 85% | 1.15 | 2% of 122 | 96% of 335 | 100% |

Real children make errors that no pattern reproduces; those entries keep only "possible" matches by error type.
9 of 24 error types have no published misconception to match.

## 2. Baseline B: final answers only

*Why it is weak evidence:* a method that sees only whether the final answer was right has no step information, so
it cannot name a sub-skill at all; every step-level method beats it by construction. It shows only that step data
is needed, which is the premise of the project.

Baseline B computes, per procedure, the share of right final answers and names the whole-procedure skill of
every procedure below the mastered threshold (85%), weakest first. Scored like the other
methods (top-1 = the first named cause is a true gap):

| split | top-1 (gap students) | false alarms (no-gap students) | abstains on thin data |
|---|---|---|---|
| final (240 students, run once) | 0% (0/144) | 100% (72/72) | 12% (3/24) |
| dev (30 students, tuning) | 0% (0/18) | 100% (9/9) | 0% (0/3) |

Full rows per archetype: [eval/results.md](../eval/results.md).

## 3. Tracking rules compared (code removed)

*Why it is weak evidence:* the simulator variants, the scoring weights and the rules were all written by the same
author, and every variant shares the same simulator core.

Fourteen plain-rule changes were scored against the true state of five simulator variants (students who learn and
forget, gaps off the graph, noisy students, irregular practice). Held-out mean scores: shipped r4 +0.517, deciding
from 4 opportunities +0.610, flagging after 3 wrong +0.612, BKT as a reference +0.130. The two better rules decide on
less evidence; on `dev` they made the diagnosis abstain less on thin data (67% → 33%) and the graph policy slower, so
the shipped statuses stayed. Students who learn are tracked worst: on the held-out learning split the shipped rule
detects 33% of the moments a skill is truly a gap. Decisions: [IMPROVEMENT_LOG.md](IMPROVEMENT_LOG.md) (iterations
T1 to T3). The trial code (`eval/tracking.py`, `eval/trackers.py`) was removed once the decision was made, to keep the
repository small; it is in git history at commit `79e735f`.
